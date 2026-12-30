#!/usr/bin/env python3
"""Build and optionally ingest the SHADOW project index into Azure Data Explorer.

Default mode is a local dry-run with counts only. JSONL export requires --out-dir.
Live ingestion requires --push and uses queued ingestion with DefaultAzureCredential.
No management commands are executed by this script; schema rendering is a separate local operation.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

DATA_TABLES = (
    "ProjectDocuments",
    "ProjectSymbols",
    "ProjectCallEdges",
    "ProjectDataflows",
    "ProjectBlastRadius",
)
ALL_TABLES = (*DATA_TABLES, "IndexRuns")

DOCUMENT_FIELD_MAP = {
    "_id": "DocumentId",
    "doc_type": "DocType",
    "commit": "CommitSha",
    "path": "Path",
    "anchor": "Anchor",
    "title": "Title",
    "heading": "Heading",
    "heading_level": "HeadingLevel",
    "chunk_index": "ChunkIndex",
    "char_count": "CharCount",
    "crate_name": "CrateName",
    "crate_version": "CrateVersion",
    "module_path": "ModulePath",
    "symbol_name": "SymbolName",
    "symbol_kind": "SymbolKind",
    "visibility": "Visibility",
    "line": "Line",
    "signature": "Signature",
    "symbol_count": "SymbolCount",
    "symbol_names": "SymbolNames",
    "protocol": "Protocol",
    "evidence_tier": "EvidenceTier",
    "text": "Text",
    "embedding": "Embedding",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load_contract(repo_root: Path) -> dict[str, Any]:
    path = repo_root / "schemas" / "adx_project_index.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def table_columns(contract: dict[str, Any], table: str) -> list[dict[str, str]]:
    return [*contract["common_columns"], *contract["tables"][table]["columns"]]


def render_management_script(contract: dict[str, Any]) -> str:
    """Render an idempotent schema for an authorized ADX admin; never execute it here."""
    lines = [
        "// SHADOW ADX project index schema. MANAGEMENT SCRIPT FOR AN AUTHORIZED ADMIN.",
        "// The read-only shadow-db-kusto role must not execute these commands.",
        f"// Target database: {contract['database']}",
        "",
    ]
    for table in ALL_TABLES:
        columns = table_columns(contract, table)
        column_text = ", ".join(f"{c['name']}:{c['type']}" for c in columns)
        mapping_name = contract["tables"][table]["mapping"]
        mapping = [
            {
                "column": c["name"],
                "datatype": c["type"],
                "Properties": {"path": f"$.{c['name']}"},
            }
            for c in columns
        ]
        mapping_json = json.dumps(mapping, ensure_ascii=False, separators=(",", ":"))
        kql_string = json.dumps(mapping_json, ensure_ascii=False)
        lines.extend(
            [
                f".create-merge table {table} ({column_text})",
                "",
                f".create-or-alter table {table} ingestion json mapping '{mapping_name}' {kql_string}",
                "",
            ]
        )
    return "\n".join(lines)


def _load_elastic_indexer() -> Any:
    path = Path(__file__).with_name("index_shadow_to_elasticsearch.py")
    spec = importlib.util.spec_from_file_location("shadow_elastic_indexer", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load existing indexer: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def get_source_state(repo_root: Path) -> tuple[str, bool]:
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
        status = subprocess.check_output(
            ["git", "-C", str(repo_root), "status", "--porcelain"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        return commit or "unknown", bool(status.strip())
    except (subprocess.SubprocessError, OSError):
        return "unknown", True


def _source_uri(doc: dict[str, Any]) -> str:
    path = str(doc.get("path") or "")
    if doc.get("anchor"):
        return f"{path}#{doc['anchor']}"
    if doc.get("line") is not None:
        return f"{path}#L{doc['line']}"
    return path


def map_document(doc: dict[str, Any], repository: str, source_dirty: bool) -> dict[str, Any]:
    row: dict[str, Any] = {}
    extra: dict[str, Any] = {}
    for key, value in doc.items():
        target = DOCUMENT_FIELD_MAP.get(key)
        if target:
            row[target] = value
        else:
            extra[key] = value
    row["SourceUri"] = _source_uri(doc)
    row["Repository"] = repository
    row["SourceDirty"] = source_dirty
    if extra:
        row["Extra"] = extra
    return row


def build_document_rows(repo_root: Path, dims: int) -> list[dict[str, Any]]:
    indexer = _load_elastic_indexer()
    docs, _ = indexer.build_all_documents(repo_root, dims=dims)
    commit, dirty = get_source_state(repo_root)
    rows = [map_document(doc, repo_root.name, dirty) for doc in docs]
    for row in rows:
        row.setdefault("CommitSha", commit)
    return rows


def _dynamic_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if value is None or value == "":
        return []
    return [value]


def _stable_id(prefix: str, *parts: Any) -> str:
    raw = ":".join(str(p) for p in parts)
    return hashlib.sha256(f"{prefix}:{raw}".encode("utf-8")).hexdigest()[:24]


def build_ast_rows(
    ast_path: Path,
    repository: str,
    fallback_commit: str,
    fallback_dirty: bool,
) -> dict[str, list[dict[str, Any]]]:
    rows: dict[str, list[dict[str, Any]]] = {name: [] for name in DATA_TABLES if name != "ProjectDocuments"}
    if not ast_path.is_file():
        return rows
    data = json.loads(ast_path.read_text(encoding="utf-8"))
    revision = data.get("source_revision") or {}
    commit = str(revision.get("commit") or fallback_commit)
    dirty = bool(revision.get("worktree_dirty", fallback_dirty))

    def base() -> dict[str, Any]:
        return {"CommitSha": commit, "SourceDirty": dirty, "Repository": repository}

    for item in data.get("symbols_catalog") or []:
        row = base()
        row.update(
            {
                "SymbolId": _stable_id("sym", item.get("path"), item.get("line"), item.get("kind"), item.get("sym")),
                "Symbol": item.get("sym") or "",
                "Kind": item.get("kind") or "",
                "Layer": item.get("layer") or "",
                "CrateOrPackage": item.get("crate_or_pkg") or "",
                "Path": item.get("path") or "",
                "Line": item.get("line"),
                "Status": item.get("status") or "",
            }
        )
        rows["ProjectSymbols"].append(row)

    for item in data.get("call_edges") or []:
        row = base()
        row.update(
            {
                "EdgeId": item.get("id") or _stable_id("edge", item.get("caller"), item.get("callee"), item.get("edge_type")),
                "Caller": item.get("caller") or "",
                "Callee": item.get("callee") or "",
                "EdgeType": item.get("edge_type") or "",
                "Mechanism": item.get("mechanism") or "",
                "Status": item.get("status") or "",
                "Notes": item.get("notes") or "",
            }
        )
        rows["ProjectCallEdges"].append(row)

    for item in data.get("dataflow_and_schemas") or []:
        row = base()
        row.update(
            {
                "ChannelId": item.get("channel_id") or "",
                "Kind": item.get("kind") or "",
                "PathOrEndpoint": item.get("path_or_endpoint") or "",
                "Writer": item.get("writer") or "",
                "Readers": _dynamic_list(item.get("readers")),
                "SchemaContract": item.get("schema_contract") or "",
                "Status": item.get("status") or "",
                "ProtectionRule": item.get("protection_rule") or "",
            }
        )
        rows["ProjectDataflows"].append(row)

    for item in data.get("blast_radius_view") or []:
        row = base()
        row.update(
            {
                "Target": item.get("target") or "",
                "Layer": item.get("layer") or "",
                "DirectCallers": _dynamic_list(item.get("direct_callers")),
                "DownstreamConsumers": _dynamic_list(item.get("downstream_consumers")),
                "ProtectedInvariants": _dynamic_list(item.get("protected_invariants")),
                "AcceptanceTests": _dynamic_list(item.get("acceptance_tests")),
                "Status": item.get("status") or "",
            }
        )
        rows["ProjectBlastRadius"].append(row)

    return rows


def build_all_rows(repo_root: Path, ast_path: Path, dims: int) -> dict[str, list[dict[str, Any]]]:
    commit, dirty = get_source_state(repo_root)
    rows = {"ProjectDocuments": build_document_rows(repo_root, dims)}
    rows.update(build_ast_rows(ast_path, repo_root.name, commit, dirty))
    return rows


def add_run_metadata(
    rows_by_table: dict[str, list[dict[str, Any]]],
    run_id: str,
    ingested_utc: str,
    fallback_commit: str,
    source_dirty: bool,
    repository: str,
) -> str:
    digest = hashlib.sha256()
    for table in DATA_TABLES:
        for row in rows_by_table.get(table, []):
            digest.update(table.encode("utf-8"))
            digest.update(
                json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
            )
            digest.update(b"\n")
    content_digest = digest.hexdigest()
    for table in DATA_TABLES:
        for original in rows_by_table.get(table, []):
            original.setdefault("CommitSha", fallback_commit)
            original.setdefault("SourceDirty", source_dirty)
            original.setdefault("Repository", repository)
            original["RunId"] = run_id
            original["ContentDigest"] = content_digest
            original["IngestedUtc"] = ingested_utc
    return content_digest


def make_run_row(
    run_id: str,
    commit: str,
    source_dirty: bool,
    repository: str,
    content_digest: str,
    started_utc: str,
    completed_utc: str,
    status: str,
    dry_run: bool,
    counts: dict[str, int],
    error: str = "",
) -> dict[str, Any]:
    return {
        "RunId": run_id,
        "CommitSha": commit,
        "SourceDirty": source_dirty,
        "Repository": repository,
        "ContentDigest": content_digest,
        "IngestedUtc": completed_utc,
        "Status": status,
        "DryRun": dry_run,
        "StartedUtc": started_utc,
        "CompletedUtc": completed_utc,
        "DocumentCount": counts.get("ProjectDocuments", 0),
        "CountsByTable": counts,
        "Error": error,
    }


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    count = 0
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            line = json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
            handle.write(line)
            digest.update(line.encode("utf-8"))
            count += 1
    return {"path": str(path), "rows": count, "sha256": digest.hexdigest(), "bytes": path.stat().st_size}


def write_all(out_dir: Path, rows_by_table: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    return {table: write_jsonl(out_dir / f"{table}.jsonl", rows_by_table.get(table, [])) for table in ALL_TABLES}


def queue_files(
    client: Any,
    database: str,
    out_dir: Path,
    contract: dict[str, Any],
    properties_factory: Callable[[str, str, str], Any],
    tables: Iterable[str] = ALL_TABLES,
) -> list[dict[str, str]]:
    queued = []
    for table in tables:
        path = out_dir / f"{table}.jsonl"
        if not path.is_file():
            raise FileNotFoundError(f"Missing JSONL input for {table}: {path}")
        if path.stat().st_size == 0:
            queued.append({"table": table, "status": "EMPTY_SKIPPED", "file": path.name})
            continue
        mapping = contract["tables"][table]["mapping"]
        properties = properties_factory(database, table, mapping)
        client.ingest_from_file(str(path), properties)
        queued.append({"table": table, "status": "QUEUED", "file": path.name})
    return queued


def push_to_adx(
    ingest_uri: str,
    database: str,
    out_dir: Path,
    contract: dict[str, Any],
) -> list[dict[str, str]]:
    from azure.identity import DefaultAzureCredential
    from azure.kusto.data import DataFormat, KustoConnectionStringBuilder
    from azure.kusto.ingest import IngestionProperties, QueuedIngestClient

    credential = DefaultAzureCredential()
    kcsb = KustoConnectionStringBuilder.with_azure_token_credential(ingest_uri, credential)

    def properties_factory(db: str, table: str, mapping: str) -> Any:
        return IngestionProperties(
            database=db,
            table=table,
            dataFormat=DataFormat.JSON,
            ingestion_mapping_reference=mapping,
        )

    client = QueuedIngestClient(kcsb)
    try:
        return queue_files(client, database, out_dir, contract, properties_factory)
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()


def _query_count(client: Any, database: str, table: str, run_id: str) -> int:
    safe_run_id = run_id.replace("'", "''")
    query = (
        f"{table} | where RunId == '{safe_run_id}' "
        "| summarize Count=count() | project Count | take 1"
    )
    response = client.execute_query(database, query)
    result = response.primary_results[0]
    if not result.rows:
        return 0
    return int(result.rows[0][0])


def verify_counts(
    client: Any,
    database: str,
    run_id: str,
    expected_counts: dict[str, int],
    timeout_seconds: int,
    interval_seconds: int,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    deadline = monotonic() + timeout_seconds
    while True:
        observed = {table: _query_count(client, database, table, run_id) for table in expected_counts}
        mismatches = {
            table: {"expected": expected_counts[table], "observed": observed[table]}
            for table in expected_counts
            if observed[table] != expected_counts[table]
        }
        if not mismatches:
            return {"status": "VERIFIED", "counts": observed, "mismatches": {}}
        if monotonic() >= deadline:
            return {"status": "TIMEOUT", "counts": observed, "mismatches": mismatches}
        sleep(interval_seconds)


def create_query_client(cluster_uri: str) -> Any:
    from azure.identity import DefaultAzureCredential
    from azure.kusto.data import KustoClient, KustoConnectionStringBuilder

    credential = DefaultAzureCredential()
    kcsb = KustoConnectionStringBuilder.with_azure_token_credential(cluster_uri, credential)
    return KustoClient(kcsb)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--ast-index", type=Path, default=None)
    parser.add_argument("--dims", type=int, default=384)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--push", action="store_true")
    parser.add_argument("--ingest-uri", default=None)
    parser.add_argument("--cluster-uri", default=None)
    parser.add_argument("--database", default="shadow_project_index")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--verify-timeout-seconds", type=int, default=600)
    parser.add_argument("--verify-interval-seconds", type=int, default=15)
    parser.add_argument("--schema-only", action="store_true")
    parser.add_argument("--schema-out", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = args.repo_root.resolve()

    if args.push and args.dry_run:
        raise SystemExit("--push and --dry-run are mutually exclusive")
    if args.push and not args.ingest_uri:
        raise SystemExit("--ingest-uri is required for --push")
    if args.verify and (not args.push or not args.cluster_uri):
        raise SystemExit("--verify requires --push and --cluster-uri")

    contract = load_contract(repo_root)
    if args.schema_only:
        schema_out = args.schema_out or repo_root / "config" / "kusto" / "adx_project_index_schema.kql"
        schema_out.parent.mkdir(parents=True, exist_ok=True)
        schema_out.write_text(render_management_script(contract), encoding="utf-8")
        print(json.dumps({"status": "SCHEMA_RENDERED", "path": str(schema_out), "tables": list(ALL_TABLES)}, indent=2))
        return 0

    started = utc_now()
    run_id = args.run_id or f"adx-{uuid.uuid4().hex[:20]}"
    commit, dirty = get_source_state(repo_root)
    ast_path = args.ast_index or repo_root / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    rows = build_all_rows(repo_root, ast_path, args.dims)
    content_digest = add_run_metadata(rows, run_id, started, commit, dirty, repo_root.name)
    counts = {table: len(rows.get(table, [])) for table in DATA_TABLES}
    run_row = make_run_row(
        run_id, commit, dirty, repo_root.name, content_digest, started, started,
        "DRY_RUN" if not args.push else "PREPARED", not args.push, counts,
    )
    rows["IndexRuns"] = [run_row]

    temporary: tempfile.TemporaryDirectory[str] | None = None
    if args.push and args.out_dir is None:
        temporary = tempfile.TemporaryDirectory(prefix="shadow-adx-")
        out_dir = Path(temporary.name)
    else:
        out_dir = args.out_dir

    try:
        files = write_all(out_dir, rows) if out_dir is not None else {}
        result: dict[str, Any] = {
            "status": "DRY_RUN" if not args.push else "PREPARED",
            "dry_run": not args.push,
            "run_id": run_id,
            "commit": commit,
            "source_dirty": dirty,
            "content_digest": content_digest,
            "counts": counts,
            "files": files,
        }

        if args.push:
            run_row["Status"] = "QUEUED"
            run_row["DryRun"] = False
            run_row["CompletedUtc"] = utc_now()
            run_row["IngestedUtc"] = run_row["CompletedUtc"]
            files["IndexRuns"] = write_jsonl(out_dir / "IndexRuns.jsonl", [run_row])
            result["queued"] = push_to_adx(args.ingest_uri, args.database, out_dir, contract)
            result["status"] = "QUEUED"
            result["dry_run"] = False
            if args.verify:
                client = create_query_client(args.cluster_uri)
                try:
                    expected = {table: len(rows.get(table, [])) for table in ALL_TABLES}
                    result["readback"] = verify_counts(
                        client,
                        args.database,
                        run_id,
                        expected,
                        args.verify_timeout_seconds,
                        args.verify_interval_seconds,
                    )
                finally:
                    close = getattr(client, "close", None)
                    if callable(close):
                        close()
                if result["readback"]["status"] != "VERIFIED":
                    result["status"] = "PARTIAL_READBACK"
                    print(json.dumps(result, indent=2, ensure_ascii=False))
                    return 2
                result["status"] = "VERIFIED"

        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        run_row["Status"] = "FAILED"
        run_row["CompletedUtc"] = utc_now()
        run_row["Error"] = f"{type(exc).__name__}: {exc}"[:1000]
        if out_dir is not None:
            write_jsonl(out_dir / "IndexRuns.jsonl", [run_row])
        print(json.dumps({"status": "FAILED", "run_id": run_id, "error": run_row["Error"]}, indent=2))
        return 1
    finally:
        if temporary is not None:
            temporary.cleanup()


if __name__ == "__main__":
    sys.exit(main())
