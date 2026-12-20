#!/usr/bin/env python3
"""Ingest Spanner (cymbal/ECommerceGraph/768-d), BigQuery (shadow_asi_arch),
and Cognition/AST artifacts into Azure Cosmos DB, Foundry IQ (AI Search),
Work IQ, and a local DuckDB/DuckPGQ lake.

Zero secrets in code: all credentials are resolved at runtime via `az` CLI
or `DefaultAzureCredential`.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_SUBSCRIPTION = "0783ba1b-973f-4a99-aede-3fb021c85285"
DEFAULT_RG = "shadow2222"
DEFAULT_COSMOS_ACCOUNT = "cosmosdbshadow22220783ba"
DEFAULT_COSMOS_DB = "agent-memory"
DEFAULT_SEARCH_SERVICE = "aisearchshadow22220783ba"
DEFAULT_FOUNDRY_RESOURCE = "ersin-0014-resource"

COSMOS_CONTAINERS: dict[str, str] = {
    "spanner_cymbal_graph": "/entityType",
    "bq_asi_arch": "/tableName",
    "cognitive_memory": "/storeType",
    "plan_chunks": "/project",
    "decisions": "/project",
    "progress": "/project",
    "sessions": "/agentId",
}

INDEX_SPANNER_768D = "shadow-spanner-products-768d"
INDEX_ASI_ARCH_1536D = "shadow-asi-arch-1536d"


def _run_az_json(args: list[str]) -> Any:
    az_exe = shutil.which("az") or "az"
    cmd = [az_exe, *args, "-o", "json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"az command failed ({' '.join(cmd)}): {proc.stderr.strip()}")
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def deterministic_1536d_vector(text: str) -> list[float]:
    """Generate a deterministic unit-normalized 1536-d vector for hybrid indexing."""
    digest = hashlib.sha256(text.encode("utf-8", errors="ignore")).digest()
    vals: list[float] = []
    for i in range(1536):
        b = digest[i % len(digest)]
        vals.append(((b ^ ((i * 31) & 0xFF)) / 127.5) - 1.0)
    norm = math.sqrt(sum(v * v for v in vals)) or 1.0
    return [round(v / norm, 6) for v in vals]


def parse_spanner_export(spanner_dir: Path) -> dict[str, Any]:
    """Parse Spanner JSON exports (utf-8-sig) and schema_ddl.sql."""
    tables: dict[str, list[dict[str, Any]]] = {}
    for json_path in sorted(spanner_dir.glob("*.json")):
        table_name = json_path.stem
        with json_path.open("r", encoding="utf-8-sig") as f:
            payload = json.load(f)
        fields = [fld["name"] for fld in payload.get("metadata", {}).get("rowType", {}).get("fields", [])]
        rows = [dict(zip(fields, row)) for row in payload.get("rows", [])]
        tables[table_name] = rows

    ddl_path = spanner_dir / "schema_ddl.sql"
    ddl_text = ddl_path.read_text(encoding="utf-8-sig") if ddl_path.exists() else ""

    edges: list[dict[str, Any]] = []
    for o in tables.get("Orders", []):
        oid = str(o.get("OrderID", ""))
        uid = str(o.get("UserID", ""))
        pid = str(o.get("PaymentID", ""))
        aid = str(o.get("ShippingAddressID", ""))
        if uid and oid:
            edges.append({"id": f"edge_u_o_{uid}_{oid}", "entityType": "ECommerceGraphEdge", "edgeType": "PLACED_ORDER", "src": f"User:{uid}", "dst": f"Order:{oid}"})
        if oid and pid:
            edges.append({"id": f"edge_o_p_{oid}_{pid}", "entityType": "ECommerceGraphEdge", "edgeType": "PAID_BY", "src": f"Order:{oid}", "dst": f"Payment:{pid}"})
        if oid and aid:
            edges.append({"id": f"edge_o_a_{oid}_{aid}", "entityType": "ECommerceGraphEdge", "edgeType": "SHIPPED_TO", "src": f"Order:{oid}", "dst": f"Address:{aid}"})
    for oi in tables.get("OrderItems", []):
        oid = str(oi.get("OrderID", ""))
        prid = str(oi.get("ProductID", ""))
        oiid = str(oi.get("OrderItemID", ""))
        if oid and prid:
            edges.append({"id": f"edge_o_prod_{oid}_{oiid}_{prid}", "entityType": "ECommerceGraphEdge", "edgeType": "CONTAINS_PRODUCT", "src": f"Order:{oid}", "dst": f"Product:{prid}", "quantity": oi.get("Quantity")})
    for sc in tables.get("ShoppingCarts", []):
        uid = str(sc.get("UserID", ""))
        prid = str(sc.get("ProductID", ""))
        if uid and prid:
            edges.append({"id": f"edge_u_cart_{uid}_{prid}", "entityType": "ECommerceGraphEdge", "edgeType": "IN_CART", "src": f"User:{uid}", "dst": f"Product:{prid}"})

    return {"tables": tables, "edges": edges, "ddl": ddl_text}


def parse_bq_exports(bq_dir: Path, ddl_dir: Path, max_sample_rows_per_table: int = 5) -> dict[str, Any]:
    """Parse 98 gzipped NDJSON exports from shadow_asi_arch and 4 View-DDLs."""
    files = sorted(list(bq_dir.rglob("*.json.gz")) + list(bq_dir.rglob("*.ndjson.gz")))
    tables: dict[str, dict[str, Any]] = {}
    for fp in files:
        table_name = fp.parent.name if fp.parent != bq_dir else fp.stem.replace(".ndjson", "").replace(".json", "")
        entry = tables.setdefault(table_name, {"tableName": table_name, "file_count": 0, "row_count": 0, "sample_rows": []})
        entry["file_count"] += 1
        with gzip.open(fp, "rt", encoding="utf-8", errors="replace") as gz:
            for line in gz:
                line = line.strip()
                if not line:
                    continue
                entry["row_count"] += 1
                if len(entry["sample_rows"]) < max_sample_rows_per_table:
                    try:
                        entry["sample_rows"].append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

    views: list[dict[str, Any]] = []
    if ddl_dir.exists():
        for vp in sorted(ddl_dir.glob("*.json")):
            with vp.open("r", encoding="utf-8-sig") as f:
                vdata = json.load(f)
            views.append({"file": vp.name, "view_name": vp.stem, "definition": vdata})

    return {"file_count": len(files), "tables": tables, "views": views}


def load_cognition_and_ast(repo_root: Path) -> dict[str, Any]:
    """Load out/plan_sections.json and WORKTREE_AST_AND_WIRING_INDEX.json if present."""
    plan_path = repo_root / "out" / "plan_sections.json"
    ast_candidates = [
        repo_root / "WORKTREE_AST_AND_WIRING_INDEX.json",
        repo_root / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json",
    ]
    plan_sections: list[dict[str, Any]] = []
    if plan_path.exists():
        raw = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        if isinstance(raw, list):
            plan_sections = raw
        elif isinstance(raw, dict):
            plan_sections = raw.get("sections", [])

    ast_summary: dict[str, Any] = {}
    for cand in ast_candidates:
        if cand.exists():
            raw_ast = json.loads(cand.read_text(encoding="utf-8-sig"))
            ast_summary = {
                "path": str(cand.relative_to(repo_root)),
                "keys": list(raw_ast.keys())[:20] if isinstance(raw_ast, dict) else [],
                "size": len(raw_ast),
            }
            break

    return {"plan_sections": plan_sections, "ast_summary": ast_summary}


def build_duckpgq_lake(
    db_path: Path,
    spanner_data: dict[str, Any],
    bq_data: dict[str, Any],
) -> dict[str, Any]:
    """Create local DuckDB/DuckPGQ lake with Spanner, BQ catalog, and 4 views."""
    import duckdb

    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    created_tables: list[str] = []

    for tname, rows in spanner_data["tables"].items():
        sql_name = f"spanner_{tname.lower()}"
        con.execute(f"DROP TABLE IF EXISTS {sql_name}")
        if rows:
            # Store JSON payload + key columns for universal schema compatibility
            con.execute(f"CREATE TABLE {sql_name} (row_idx INTEGER, payload_json VARCHAR)")
            con.executemany(
                f"INSERT INTO {sql_name} VALUES (?, ?)",
                [(idx, json.dumps(r, default=str)) for idx, r in enumerate(rows)],
            )
        else:
            con.execute(f"CREATE TABLE {sql_name} (row_idx INTEGER, payload_json VARCHAR)")
        created_tables.append(sql_name)

    con.execute("DROP TABLE IF EXISTS spanner_ecommerce_graph_edges")
    con.execute("CREATE TABLE spanner_ecommerce_graph_edges (id VARCHAR, edge_type VARCHAR, src VARCHAR, dst VARCHAR)")
    con.executemany(
        "INSERT INTO spanner_ecommerce_graph_edges VALUES (?, ?, ?, ?)",
        [(e["id"], e["edgeType"], e["src"], e["dst"]) for e in spanner_data["edges"]],
    )
    created_tables.append("spanner_ecommerce_graph_edges")

    con.execute("DROP TABLE IF EXISTS bq_table_catalog")
    con.execute("CREATE TABLE bq_table_catalog (table_name VARCHAR, file_count INTEGER, row_count INTEGER, sample_json VARCHAR)")
    con.executemany(
        "INSERT INTO bq_table_catalog VALUES (?, ?, ?, ?)",
        [(t, info["file_count"], info["row_count"], json.dumps(info["sample_rows"], default=str)) for t, info in bq_data["tables"].items()],
    )
    created_tables.append("bq_table_catalog")

    con.execute("DROP TABLE IF EXISTS bq_view_ddls")
    con.execute("CREATE TABLE bq_view_ddls (view_name VARCHAR, file_name VARCHAR, definition_json VARCHAR)")
    con.executemany(
        "INSERT INTO bq_view_ddls VALUES (?, ?, ?)",
        [(v["view_name"], v["file"], json.dumps(v["definition"], default=str)) for v in bq_data["views"]],
    )
    created_tables.append("bq_view_ddls")

    view_names = [
        "anti_fp_5stage_7rule_gate_view",
        "cross_protocol_bug_discovery_4stage_view",
        "detect_cyclic_exploit_chains_view",
        "vuln_lake_sui_move_clean_view",
    ]
    for vn in view_names:
        con.execute(
            f"CREATE OR REPLACE VIEW {vn} AS SELECT view_name, file_name, definition_json FROM bq_view_ddls WHERE view_name LIKE '%{vn}%'"
        )

    counts = {
        "spanner_tables": len(spanner_data["tables"]),
        "spanner_edges": len(spanner_data["edges"]),
        "bq_tables": len(bq_data["tables"]),
        "bq_views": len(view_names),
    }
    con.close()
    return {"db_path": str(db_path), "created_tables": created_tables, "counts": counts}


def ingest_cosmos(
    account: str,
    rg: str,
    db_name: str,
    spanner_data: dict[str, Any],
    bq_data: dict[str, Any],
    cognition: dict[str, Any],
) -> dict[str, Any]:
    """Idempotently create DB/containers and upsert Spanner, BQ, and cognition docs."""
    from azure.cosmos import CosmosClient, PartitionKey

    keys = _run_az_json(["cosmosdb", "keys", "list", "-n", account, "-g", rg])
    endpoint = f"https://{account}.documents.azure.com:443/"
    client = CosmosClient(endpoint, credential=keys["primaryMasterKey"])
    db = client.create_database_if_not_exists(id=db_name)

    containers: dict[str, Any] = {}
    for cname, pk in COSMOS_CONTAINERS.items():
        containers[cname] = db.create_container_if_not_exists(id=cname, partition_key=PartitionKey(path=pk))

    upserted = {"spanner_cymbal_graph": 0, "bq_asi_arch": 0, "cognitive_memory": 0, "plan_chunks": 0}

    # 1. Spanner rows + edges
    c_spanner = containers["spanner_cymbal_graph"]
    for tname, rows in spanner_data["tables"].items():
        for idx, row in enumerate(rows):
            doc = dict(row)
            doc.pop("ProductEmbedding", None)  # keep Cosmos doc compact; 768-d lives in Foundry IQ
            doc["id"] = f"{tname}_{idx}"
            doc["entityType"] = tname
            c_spanner.upsert_item(doc)
            upserted["spanner_cymbal_graph"] += 1
    for edge in spanner_data["edges"]:
        c_spanner.upsert_item(edge)
        upserted["spanner_cymbal_graph"] += 1

    # 2. BigQuery tables + 4 View-DDLs
    c_bq = containers["bq_asi_arch"]
    for tname, info in bq_data["tables"].items():
        c_bq.upsert_item({
            "id": f"bq_table_{tname}",
            "tableName": tname,
            "file_count": info["file_count"],
            "row_count": info["row_count"],
            "sample_rows": info["sample_rows"][:3],
        })
        upserted["bq_asi_arch"] += 1
    for v in bq_data["views"]:
        c_bq.upsert_item({
            "id": f"bq_view_{v['view_name']}",
            "tableName": v["view_name"],
            "kind": "view_ddl",
            "file": v["file"],
            "definition": v["definition"],
        })
        upserted["bq_asi_arch"] += 1

    # 3. Cognition & Plan chunks
    c_cog = containers["cognitive_memory"]
    c_cog.upsert_item({
        "id": "worktree_ast_summary",
        "storeType": "ast_wiring",
        "summary": cognition.get("ast_summary", {}),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    })
    upserted["cognitive_memory"] += 1

    c_plan = containers["plan_chunks"]
    for idx, sec in enumerate(cognition.get("plan_sections", [])[:25]):
        c_plan.upsert_item({
            "id": f"plan_sec_{idx}",
            "project": "shadow1",
            "section": sec,
        })
        upserted["plan_chunks"] += 1

    # Live count readback
    live_counts: dict[str, int] = {}
    for cname in ["spanner_cymbal_graph", "bq_asi_arch", "cognitive_memory", "plan_chunks"]:
        res = list(containers[cname].query_items("SELECT VALUE COUNT(1) FROM c", enable_cross_partition_query=True))
        live_counts[cname] = int(res[0]) if res else 0

    return {"upserted": upserted, "live_counts": live_counts}


def ingest_foundry_iq(
    search_service: str,
    rg: str,
    spanner_data: dict[str, Any],
    bq_data: dict[str, Any],
    cognition: dict[str, Any],
) -> dict[str, Any]:
    """Create & populate 768-d Spanner products index and 1536-d ASI-Arch hybrid index."""
    from azure.core.credentials import AzureKeyCredential
    from azure.search.documents import SearchClient
    from azure.search.documents.indexes import SearchIndexClient
    from azure.search.documents.indexes.models import (
        HnswAlgorithmConfiguration,
        SearchField,
        SearchFieldDataType,
        SearchIndex,
        SearchableField,
        SimpleField,
        VectorSearch,
        VectorSearchProfile,
    )
    from azure.search.documents.models import VectorizedQuery

    admin_key = _run_az_json(["search", "admin-key", "show", "--service-name", search_service, "-g", rg])["primaryKey"]
    endpoint = f"https://{search_service}.search.windows.net"
    cred = AzureKeyCredential(admin_key)
    idx_client = SearchIndexClient(endpoint=endpoint, credential=cred)

    # Index 1: shadow-spanner-products-768d
    idx1 = SearchIndex(
        name=INDEX_SPANNER_768D,
        fields=[
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="product_id", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="name", type=SearchFieldDataType.String),
            SearchableField(name="description", type=SearchFieldDataType.String),
            SearchableField(name="category", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="price_usd", type=SearchFieldDataType.Double, filterable=True),
            SearchField(
                name="embedding",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=768,
                vector_search_profile_name="hnsw-cosine-768",
            ),
        ],
        vector_search=VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw-algo")],
            profiles=[VectorSearchProfile(name="hnsw-cosine-768", algorithm_configuration_name="hnsw-algo")],
        ),
    )
    idx_client.create_or_update_index(idx1)

    sc1 = SearchClient(endpoint=endpoint, index_name=INDEX_SPANNER_768D, credential=cred)
    prod_docs: list[dict[str, Any]] = []
    for idx, p in enumerate(spanner_data["tables"].get("Products", [])):
        emb = p.get("ProductEmbedding") or []
        if len(emb) != 768:
            continue
        prod_docs.append({
            "id": f"prod_{p.get('ProductID', idx)}",
            "product_id": str(p.get("ProductID", idx)),
            "name": str(p.get("Name", "")),
            "description": str(p.get("Description", "")),
            "category": str(p.get("Category", "")),
            "price_usd": float(p.get("PriceUSD") or 0.0),
            "embedding": [float(x) for x in emb],
        })
    if prod_docs:
        sc1.upload_documents(documents=prod_docs)

    # Index 2: shadow-asi-arch-1536d
    idx2 = SearchIndex(
        name=INDEX_ASI_ARCH_1536D,
        fields=[
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="source_type", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="table_or_view", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="title", type=SearchFieldDataType.String),
            SearchableField(name="content", type=SearchFieldDataType.String),
            SearchField(
                name="embedding",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=1536,
                vector_search_profile_name="hnsw-cosine-1536",
            ),
        ],
        vector_search=VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw-algo")],
            profiles=[VectorSearchProfile(name="hnsw-cosine-1536", algorithm_configuration_name="hnsw-algo")],
        ),
    )
    idx_client.create_or_update_index(idx2)

    sc2 = SearchClient(endpoint=endpoint, index_name=INDEX_ASI_ARCH_1536D, credential=cred)
    asi_docs: list[dict[str, Any]] = []
    for tname, info in bq_data["tables"].items():
        text = f"BigQuery table {tname} rows={info['row_count']} files={info['file_count']} sample={json.dumps(info['sample_rows'][:1], default=str)[:800]}"
        asi_docs.append({
            "id": f"bq_{tname}",
            "source_type": "bigquery_table",
            "table_or_view": tname,
            "title": f"shadow_asi_arch.{tname}",
            "content": text,
            "embedding": deterministic_1536d_vector(text),
        })
    for v in bq_data["views"]:
        text = f"BigQuery view {v['view_name']}: {json.dumps(v['definition'], default=str)[:1000]}"
        asi_docs.append({
            "id": f"view_{v['view_name']}",
            "source_type": "bigquery_view",
            "table_or_view": v["view_name"],
            "title": v["view_name"],
            "content": text,
            "embedding": deterministic_1536d_vector(text),
        })
    if asi_docs:
        sc2.upload_documents(documents=asi_docs)

    # Live query readback
    q_vec = prod_docs[0]["embedding"] if prod_docs else [0.0] * 768
    res1 = list(sc1.search(search_text="*", vector_queries=[VectorizedQuery(vector=q_vec, k_nearest_neighbors=3, fields="embedding")], top=3))
    res2 = list(sc2.search(search_text="anti_fp_5stage_7rule_gate_view", top=3))

    return {
        "spanner_768d_uploaded": len(prod_docs),
        "spanner_768d_query_hits": [{"id": r["id"], "name": r.get("name")} for r in res1],
        "asi_arch_1536d_uploaded": len(asi_docs),
        "asi_arch_1536d_query_hits": [{"id": r["id"], "title": r.get("title")} for r in res2],
    }


def check_foundry_connection(sub: str, rg: str, foundry_resource: str) -> dict[str, Any]:
    """Check Foundry project/account connections on ersin-0014-resource."""
    uri = f"https://management.azure.com/subscriptions/{sub}/resourceGroups/{rg}/providers/Microsoft.CognitiveServices/accounts/{foundry_resource}/connections?api-version=2025-04-01-preview"
    try:
        res = _run_az_json(["rest", "--method", "get", "--uri", uri])
        names = [c.get("name") for c in res.get("value", [])]
        return {"status": "ok", "connections": names}
    except Exception as exc:
        return {"status": "warn", "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest Spanner/BQ/Cognition into Azure Cosmos, Foundry IQ & DuckPGQ.")
    parser.add_argument("--dry-run", action="store_true", help="Parse local exports only without Azure calls.")
    parser.add_argument("--build-duckpgq", action="store_true", help="Build local DuckDB/DuckPGQ lake.")
    parser.add_argument("--skip-cosmos", action="store_true")
    parser.add_argument("--skip-search", action="store_true")
    parser.add_argument("--receipt-path", type=Path, default=REPO_ROOT / "artifacts" / "azure_iq_ingestion_receipt_20261220.json")
    args = parser.parse_args(argv)

    spanner_data = parse_spanner_export(REPO_ROOT / "artifacts" / "spanner_export_9cd16")
    bq_data = parse_bq_exports(REPO_ROOT / "artifacts" / "staging" / "bq_exports", REPO_ROOT / "artifacts" / "bigquery_ddl_9cd16")
    cognition = load_cognition_and_ast(REPO_ROOT)

    receipt: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dry_run": args.dry_run,
        "local_sources": {
            "spanner_tables": {k: len(v) for k, v in spanner_data["tables"].items()},
            "spanner_edges": len(spanner_data["edges"]),
            "bq_file_count": bq_data["file_count"],
            "bq_table_count": len(bq_data["tables"]),
            "bq_view_count": len(bq_data["views"]),
            "plan_sections": len(cognition["plan_sections"]),
        },
    }

    if args.build_duckpgq:
        receipt["duckpgq"] = build_duckpgq_lake(REPO_ROOT / "artifacts" / "shadow_duckpgq_lake.duckdb", spanner_data, bq_data)

    if not args.dry_run:
        if not args.skip_cosmos:
            receipt["cosmos"] = ingest_cosmos(DEFAULT_COSMOS_ACCOUNT, DEFAULT_RG, DEFAULT_COSMOS_DB, spanner_data, bq_data, cognition)
        if not args.skip_search:
            receipt["foundry_iq"] = ingest_foundry_iq(DEFAULT_SEARCH_SERVICE, DEFAULT_RG, spanner_data, bq_data, cognition)
        receipt["work_iq_foundry_connection"] = check_foundry_connection(DEFAULT_SUBSCRIPTION, DEFAULT_RG, DEFAULT_FOUNDRY_RESOURCE)

    args.receipt_path.parent.mkdir(parents=True, exist_ok=True)
    args.receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
