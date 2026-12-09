"""Portable, non-destructive Spanner export for the corrected SHADOW migration.

No destination database is created. Each database is read at one strong read-only
transaction timestamp. Rows retain REST type metadata and are paged in primary-key
order. The final archive is complete only if every exported count matches COUNT(*).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import tarfile
import urllib.error
import urllib.request

SOURCE = "project-6edb9a2f-24f9-4dec-a8c-513712"
DESTINATION = "project-6edb9a2f-24f9-4dec-a8c"
ACCOUNT = "fatmabasar001@gmail.com"
API = "https://spanner.googleapis.com/v1/"


def dump(path: pathlib.Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identifier(value: str) -> str:
    return "`" + value.replace("\\", "\\\\").replace("`", "\\`") + "`"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path, default=pathlib.Path("artifacts/reverse-migration-2026-11-13"))
    parser.add_argument("--instance", default="shadow1")
    parser.add_argument("--destination-project", default=DESTINATION)
    parser.add_argument("--page-size", type=int, default=1000)
    parser.add_argument("--max-rows-per-table", type=int, default=1_000_000)
    args = parser.parse_args()
    token = subprocess.run(
        ["gcloud.cmd", "auth", "print-access-token", "--account=" + ACCOUNT],
        check=True, capture_output=True, text=True,
    ).stdout.strip()

    def request(path: str, body: dict | None = None, method: str | None = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(API + path, data=data, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json",
        }, method=method or ("GET" if data is None else "POST"))
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            message = json.loads(error.read()).get("error", {}).get("message", "")
            raise RuntimeError(f"Spanner HTTP {error.code}: {message}") from None

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.output / ("spanner-export-" + stamp)
    directory.mkdir(parents=True, exist_ok=False)
    instance = f"projects/{SOURCE}/instances/{args.instance}"
    databases = request(instance + "/databases").get("databases", [])
    manifest = {
        "schema_version": 1, "created_at_utc": stamp, "source_project": SOURCE,
        "destination_project": args.destination_project, "instance": args.instance,
        "kind": "portable_export_not_live_restore", "complete": False,
        "consistency": "one strong read-only transaction per database; no cross-database atomic snapshot",
        "databases": [], "restore_notes": [
            "Provision or select a compatible destination instance before restoring.",
            "Never replace existing target databases; use a new uniquely named database.",
            "Replay table/sequence DDL first, convert REST values using rowType metadata and generated-column schema.",
            "Load rows respecting interleaved/foreign-key dependencies; replay indexes and property graphs after data.",
            "Rebind external data/connection resource names explicitly; IAM and service identities are not copied.",
            "Compare all table counts and archive hashes before declaring a live restore complete.",
        ],
    }
    try:
        for database in databases:
            name = database["name"]
            short = name.rsplit("/", 1)[-1]
            target = directory / short
            target.mkdir()
            dump(target / "database.json", database)
            ddl = request(name + "/ddl")
            dump(target / "ddl.json", ddl)
            session = request(name + "/sessions", {"session": {}})["name"]
            entry = {"name": short, "source": name, "tables": [], "ddl_sha256": digest(target / "ddl.json")}
            manifest["databases"].append(entry)
            try:
                transaction = request(session + ":beginTransaction", {"options": {"readOnly": {"strong": True, "returnReadTimestamp": True}}})
                entry["read_timestamp"] = transaction.get("readTimestamp")

                def sql(query: str) -> dict:
                    return request(session + ":executeSql", {"sql": query, "transaction": {"id": transaction["id"]}})

                catalog = sql("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA='' AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
                dump(target / "catalog.json", catalog)
                columns = sql("SELECT * FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='' ORDER BY TABLE_NAME, ORDINAL_POSITION")
                dump(target / "columns.json", columns)
                for table_row in catalog.get("rows", []):
                    table = table_row[0]
                    expected = int(sql(f"SELECT COUNT(*) AS total FROM {identifier(table)}")["rows"][0][0])
                    if expected > args.max_rows_per_table:
                        raise RuntimeError(f"{short}.{table}: {expected} rows exceeds explicit export bound")
                    literal = table.replace("'", "''")
                    pk = sql("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.INDEX_COLUMNS "
                             "WHERE TABLE_SCHEMA='' AND INDEX_NAME='PRIMARY_KEY' AND TABLE_NAME='" + literal + "' ORDER BY ORDINAL_POSITION")
                    keys = [row[0] for row in pk.get("rows", []) if row[0] is not None]
                    if not keys:
                        raise RuntimeError(f"{short}.{table}: no primary key; refusing unstable pagination")
                    path = target / (table + ".jsonl")
                    offset = 0
                    row_type = None
                    with path.open("x", encoding="utf-8", newline="\n") as stream:
                        while True:
                            result = sql(f"SELECT * FROM {identifier(table)} ORDER BY " + ",".join(map(identifier, keys)) +
                                         f" LIMIT {args.page_size} OFFSET {offset}")
                            row_type = result.get("metadata", {}).get("rowType", row_type)
                            rows = result.get("rows", [])
                            for row in rows:
                                stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                            offset += len(rows)
                            if len(rows) < args.page_size:
                                break
                    if offset != expected:
                        raise RuntimeError(f"{short}.{table}: expected {expected}, exported {offset}")
                    schema_path = target / (table + ".schema.json")
                    dump(schema_path, {"rowType": row_type, "primary_key": keys})
                    entry["tables"].append({"name": table, "rows": offset, "expected_rows": expected,
                        "data_file": str(path.relative_to(directory)), "sha256": digest(path),
                        "schema_file": str(schema_path.relative_to(directory)), "schema_sha256": digest(schema_path)})
                    print(json.dumps({"database": short, "table": table, "rows": offset}), flush=True)
            finally:
                request(session, method="DELETE")
        manifest["complete"] = True
    except Exception as error:
        manifest["error"] = str(error)
        dump(directory / "manifest.json", manifest)
        raise
    dump(directory / "manifest.json", manifest)
    archive = directory.with_suffix(".tar.gz")
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(directory, arcname=directory.name)
    summary = {"source_project": SOURCE, "destination_project": args.destination_project, "kind": manifest["kind"],
               "complete": manifest["complete"], "directory": str(directory), "archive": str(archive),
               "archive_bytes": archive.stat().st_size, "archive_sha256": digest(archive),
               "databases": [{"name": d["name"], "read_timestamp": d["read_timestamp"],
                               "tables": len(d["tables"]), "rows": sum(t["rows"] for t in d["tables"])} for d in manifest["databases"]]}
    dump(args.output / "spanner-export-summary.json", summary)
    print(json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
