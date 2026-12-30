from __future__ import annotations

import math
from pathlib import Path

import duckdb

from scripts.cloud.ingest_spanner_bq_to_azure_iq import (
    REPO_ROOT,
    build_duckpgq_lake,
    deterministic_1536d_vector,
    parse_bq_exports,
    parse_spanner_export,
)


def test_parse_spanner_export() -> None:
    data = parse_spanner_export(REPO_ROOT / "artifacts" / "spanner_export_9cd16")
    assert len(data["tables"]) == 7
    products = data["tables"]["Products"]
    assert len(products) > 0
    assert len(products[0]["ProductEmbedding"]) == 768
    assert len(data["edges"]) > 0


def test_parse_bq_exports() -> None:
    data = parse_bq_exports(
        REPO_ROOT / "artifacts" / "staging" / "bq_exports",
        REPO_ROOT / "artifacts" / "bigquery_ddl_9cd16",
    )
    assert data["file_count"] == 98
    assert len(data["views"]) == 4
    assert len(data["tables"]) > 0


def test_build_duckpgq_lake(tmp_path: Path) -> None:
    spanner_data = parse_spanner_export(REPO_ROOT / "artifacts" / "spanner_export_9cd16")
    bq_data = parse_bq_exports(
        REPO_ROOT / "artifacts" / "staging" / "bq_exports",
        REPO_ROOT / "artifacts" / "bigquery_ddl_9cd16",
    )
    db_file = tmp_path / "test_lake.duckdb"
    res = build_duckpgq_lake(db_file, spanner_data, bq_data)
    assert res["counts"]["spanner_tables"] == 7
    assert res["counts"]["bq_views"] == 4

    con = duckdb.connect(str(db_file))
    edge_cnt = con.execute("SELECT COUNT(*) FROM spanner_ecommerce_graph_edges").fetchone()[0]
    view_cnt = con.execute("SELECT COUNT(*) FROM anti_fp_5stage_7rule_gate_view").fetchone()[0]
    con.close()
    assert edge_cnt == len(spanner_data["edges"])
    assert view_cnt == 1


def test_deterministic_1536d_vector() -> None:
    vec = deterministic_1536d_vector("shadow_asi_arch")
    assert len(vec) == 1536
    norm = math.sqrt(sum(v * v for v in vec))
    assert abs(norm - 1.0) < 1e-3
