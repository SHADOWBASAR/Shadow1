"""Restore the SHADOW portable export additively into an existing free instance.

Only two uniquely named databases owned by this restore journal may be written.
Existing shadow_state_db, source databases, instance settings and billing are untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import time
import urllib.error
import urllib.request

API = "https://spanner.googleapis.com/v1/"
PROJECT = "project-6edb9a2f-24f9-4dec-a8c"
INSTANCE = "shadow-spanner-free"
ACCOUNT = "silaeren2018@protonmail.com"
DATABASES = {"cymbal": "cymbal_from_513712", "shadow_unified_graph": "shadow_graph_from_513712"}


def dump(path: pathlib.Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quoted(name: str) -> str:
    return "`" + name.replace("`", "\\`") + "`"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", required=True, type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, default=pathlib.Path("artifacts/cutover-2026-11-13"))
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    source = json.loads((args.export / "manifest.json").read_text(encoding="utf-8"))
    if not source["complete"] or source["source_project"] != "project-6edb9a2f-24f9-4dec-a8c-513712":
        raise SystemExit("Source export is incomplete or belongs to another project")
    if source["destination_project"] != PROJECT:
        raise SystemExit("Source export destination does not match explicitly selected project")
    if not args.execute:
        print(json.dumps({"destination": PROJECT, "instance": INSTANCE, "databases": DATABASES, "execute": False}))
        return 0
    args.output.mkdir(parents=True, exist_ok=True)
    journal_path = args.output / "spanner-restore-journal.json"
    if journal_path.exists():
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        if journal["source_manifest_sha256"] != sha(args.export / "manifest.json"):
            raise SystemExit("Journal belongs to another source export")
    else:
        journal = {"source_project": source["source_project"], "target_project": PROJECT, "target_instance": INSTANCE,
                   "source_manifest_sha256": sha(args.export / "manifest.json"), "source_export": str(args.export),
                   "created_at": dt.datetime.now(dt.timezone.utc).isoformat(), "complete": False, "databases": {}}
    token = subprocess.run(["gcloud.cmd", "auth", "print-access-token", "--account=" + ACCOUNT],
                           capture_output=True, text=True, check=True).stdout.strip()

    def save() -> None:
        dump(journal_path, journal)

    def request(path: str, body: dict | None = None, method: str | None = None) -> dict:
        req = urllib.request.Request(API + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                                     method=method or ("GET" if body is None else "POST"))
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            message = json.loads(error.read()).get("error", {}).get("message", "")
            raise RuntimeError(f"Spanner HTTP {error.code}: {message}") from None

    def wait(operation: dict) -> dict:
        deadline = time.monotonic() + 900
        while not operation.get("done"):
            if time.monotonic() > deadline:
                raise TimeoutError("Spanner DDL operation still pending: " + operation["name"])
            time.sleep(5)
            operation = request(operation["name"])
        if operation.get("error"):
            raise RuntimeError("Spanner operation failed: " + json.dumps(operation["error"]))
        return operation

    instance = f"projects/{PROJECT}/instances/{INSTANCE}"
    current = request(instance)
    if current.get("instanceType") != "FREE_INSTANCE":
        raise SystemExit("Target is not the explicitly selected free instance; refusing to continue")
    journal["free_instance_metadata"] = current.get("freeInstanceMetadata")
    present = {item["name"].rsplit("/", 1)[-1] for item in request(instance + "/databases").get("databases", [])}
    journal["preexisting_databases"] = journal.get("preexisting_databases", sorted(present))
    if len(present | set(DATABASES.values())) > 5:
        raise SystemExit("Restore would exceed free-instance database limit")
    save()
    try:
        for exported in source["databases"]:
            source_name = exported["name"]
            target_name = DATABASES[source_name]
            database = instance + "/databases/" + target_name
            entry = journal["databases"].setdefault(source_name, {"target": database, "tables": {}, "phases": {}})
            if target_name in present and not entry.get("owned_created"):
                raise RuntimeError("Existing target database is not owned by this journal: " + target_name)
            if not entry.get("owned_created"):
                operation = request(instance + "/databases", {"createStatement": "CREATE DATABASE " + quoted(target_name),
                                                               "databaseDialect": "GOOGLE_STANDARD_SQL"})
                entry["create_operation"] = operation["name"]
                save()
                wait(operation)
                entry["owned_created"] = True
                present.add(target_name)
                save()
                print(json.dumps({"database": target_name, "phase": "created"}), flush=True)
            ddl = json.loads((args.export / source_name / "ddl.json").read_text(encoding="utf-8"))["statements"]
            table_ddl = [statement for statement in ddl if statement.lstrip().upper().startswith("CREATE TABLE ")]
            remaining = [statement for statement in ddl if statement not in table_ddl]
            # Keep original dependency order for interleaved tables and inline foreign keys.
            create_order = [re.match(r"CREATE TABLE\s+`?([A-Za-z0-9_]+)", statement, re.I).group(1) for statement in table_ddl]

            def apply_ddl(phase: str, statements: list[str]) -> None:
                if entry["phases"].get(phase) == "done":
                    return
                operation_name = entry["phases"].get(phase + "_operation")
                if operation_name:
                    operation = request(operation_name)
                else:
                    operation = request(database + "/ddl", {"statements": statements}, method="PATCH")
                    entry["phases"][phase + "_operation"] = operation["name"]
                    save()
                wait(operation)
                entry["phases"][phase] = "done"
                save()
                print(json.dumps({"database": target_name, "phase": phase, "statements": len(statements)}), flush=True)

            apply_ddl("tables_created", table_ddl)
            session = request(database + "/sessions", {"session": {}})["name"]
            try:
                exported_tables = {table["name"]: table for table in exported["tables"]}
                for table_name in create_order:
                    table = exported_tables[table_name]
                    if entry["tables"].get(table_name, {}).get("loaded"):
                        continue
                    data_file = args.export / table["data_file"]
                    schema_file = args.export / table["schema_file"]
                    if sha(data_file) != table["sha256"] or sha(schema_file) != table["schema_sha256"]:
                        raise RuntimeError("Export checksum mismatch: " + table_name)
                    schema = json.loads(schema_file.read_text(encoding="utf-8"))
                    columns = [field["name"] for field in schema["rowType"]["fields"]]
                    values = [json.loads(line) for line in data_file.read_text(encoding="utf-8").splitlines()]
                    if len(values) != table["expected_rows"]:
                        raise RuntimeError("Export row-count mismatch: " + table_name)
                    # REST read values use the same typed Value encoding as mutations.
                    # Small batches keep the free instance below mutation/request limits.
                    for offset in range(0, len(values), 50):
                        request(session + ":commit", {"singleUseTransaction": {"readWrite": {}}, "mutations": [
                            {"insertOrUpdate": {"table": table_name, "columns": columns, "values": values[offset:offset + 50]}}
                        ]})
                    entry["tables"][table_name] = {"loaded": True, "rows": len(values), "source_sha256": table["sha256"]}
                    save()
                    print(json.dumps({"database": target_name, "table": table_name, "loaded_rows": len(values)}), flush=True)
                # Source DDL order retains FK/index dependencies, property graphs come last.
                graph_ddl = [statement for statement in remaining if statement.lstrip().upper().startswith("CREATE PROPERTY GRAPH ")]
                other_ddl = [statement for statement in remaining if statement not in graph_ddl]
                if other_ddl:
                    apply_ddl("indexes_and_constraints", other_ddl)
                if graph_ddl:
                    apply_ddl("property_graphs", graph_ddl)
                transaction = request(session + ":beginTransaction", {"options": {"readOnly": {"strong": True, "returnReadTimestamp": True}}})
                entry["verification_read_timestamp"] = transaction.get("readTimestamp")

                def sql(query: str) -> dict:
                    return request(session + ":executeSql", {"sql": query, "transaction": {"id": transaction["id"]}})

                for table in exported["tables"]:
                    schema = json.loads((args.export / table["schema_file"]).read_text(encoding="utf-8"))
                    columns = [field["name"] for field in schema["rowType"]["fields"]]
                    order = ",".join(quoted(key) for key in schema["primary_key"])
                    offset = 0
                    hasher = hashlib.sha256()
                    while True:
                        result = sql("SELECT " + ",".join(map(quoted, columns)) + " FROM " + quoted(table["name"]) +
                                     " ORDER BY " + order + f" LIMIT 1000 OFFSET {offset}")
                        rows = result.get("rows", [])
                        for row in rows:
                            hasher.update((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
                        offset += len(rows)
                        if len(rows) < 1000:
                            break
                    verified = entry["tables"][table["name"]]
                    verified.update({"verified_rows": offset, "target_sha256": hasher.hexdigest(),
                                     "content_equal": offset == table["rows"] and hasher.hexdigest() == table["sha256"]})
                    save()
                    if not verified["content_equal"]:
                        raise RuntimeError("Target content differs from source export: " + table["name"])
                graph_name = "ECommerceGraph" if source_name == "cymbal" else "ShadowUnifiedGraph"
                entry["graph_query"] = sql("GRAPH " + graph_name + " MATCH (n) RETURN COUNT(n) AS node_count")
                restored_ddl = request(database + "/ddl")["statements"]
                dump(args.output / ("spanner-restored-ddl-" + target_name + ".json"), {"statements": restored_ddl})
                entry["ddl_statement_count"] = len(restored_ddl)
                entry["source_ddl_statement_count"] = len(ddl)
                entry["ddl_exact_equal"] = restored_ddl == ddl
                entry["complete"] = True
                save()
                print(json.dumps({"database": target_name, "verified_tables": len(exported["tables"]),
                                  "verified_rows": sum(table["rows"] for table in exported["tables"]),
                                  "ddl_equal": entry["ddl_exact_equal"], "graph_query_rows": entry["graph_query"].get("rows")}), flush=True)
            finally:
                request(session, method="DELETE")
        journal["complete"] = all(entry.get("complete") for entry in journal["databases"].values())
        journal.pop("error", None)
        save()
    except Exception as error:
        journal["error"] = str(error)
        save()
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
