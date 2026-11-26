"""Offline GAP-M1 contract for the existing BigQuery graph SQL (no cloud calls)."""
from pathlib import Path
import re

SQL = Path(__file__).resolve().parents[1] / "cloud_platform/advanced_graph_functions.sql"
EXPECTED = {
    "tvf_multi_hop_flash_loan_paths",
    "tvf_derive_cross_protocol_4d_missions",
    "tvf_detect_cyclic_exploit_chains",
    "tvf_shortest_path_to_capability",
    "tvf_shared_object_contention_ranking",
    "tvf_hybrid_vector_and_graph_search",
}


def test_all_six_project_scoped_table_functions_and_no_legacy_project_ids():
    sql = SQL.read_text(encoding="utf-8")
    declarations = re.findall(
        r"CREATE\s+OR\s+REPLACE\s+TABLE\s+FUNCTION\s+`([^`]+)`\s*\(",
        sql, flags=re.IGNORECASE,
    )
    assert len(declarations) == 6
    assert set(declarations) == {f"shadow-511912.shadow_asi_arch.{name}" for name in EXPECTED}
    project_ids = set(re.findall(r"`([a-z][a-z0-9-]*\d{4,})\.[^`]+`", sql))
    assert project_ids == {"shadow-511912"}
    assert "shadow_nonlinear_4map_graph" in sql
    assert "VECTOR_SEARCH(" in sql
    assert "GRAPH_TABLE(" in sql


def test_graph_specific_tvf_contracts():
    sql = SQL.read_text(encoding="utf-8")
    for name, argument, evidence in (
        ("tvf_detect_cyclic_exploit_chains", "min_weight FLOAT64", "e.is_feedback_cycle = TRUE"),
        ("tvf_shortest_path_to_capability", "target_type_pattern STRING", "StateMutation"),
        ("tvf_shared_object_contention_ranking", "min_centrality INT64", "st.is_consensus_shared = TRUE"),
        ("tvf_hybrid_vector_and_graph_search", "seed_pattern STRING", "VECTOR_SEARCH("),
    ):
        match = re.search(
            rf"CREATE OR REPLACE TABLE FUNCTION `shadow-511912\.shadow_asi_arch\.{name}`\s*\((.*?)\) AS \((.*?)(?=\n\);)",
            sql, flags=re.DOTALL,
        )
        assert match, name
        assert argument in match.group(1), name
        assert evidence in match.group(2), name
