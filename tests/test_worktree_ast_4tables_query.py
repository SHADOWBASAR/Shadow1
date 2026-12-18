"""Regression tests for PKG-29 Hygiene & PKG-37/38 4-Table AST/Wiring Index + Query CLI."""

from __future__ import annotations

import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = REPO_ROOT / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ast_idx = _load_module("build_worktree_ast_and_wiring_index", "scripts/indexing/build_worktree_ast_and_wiring_index.py")
gitops_guard = _load_module("gitops_guard", "scripts/release/gitops_guard.py")


@pytest.fixture(scope="module")
def loaded_index() -> dict:
    assert INDEX_PATH.is_file(), f"Missing generated index at {INDEX_PATH}"
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def test_four_tables_present_and_counts_match_worktree(loaded_index: dict) -> None:
    for table in ("symbols_catalog", "call_edges", "dataflow_and_schemas", "blast_radius_view"):
        assert table in loaded_index, f"missing required table: {table}"
        assert isinstance(loaded_index[table], list) and len(loaded_index[table]) > 0

    counts = loaded_index["counts"]
    assert counts["rust_controller_src_modules"] >= 28
    manifests = {row["manifest"] for row in loaded_index["bound_local_crates"]}
    assert counts["bound_local_crates"] == len(manifests)
    assert all((REPO_ROOT / manifest).is_file() for manifest in manifests)
    # The historical 36th manifest was adapters/belobog; do not recreate it.
    assert "adapters/belobog/Cargo.toml" not in manifests
    assert counts["bound_in_rust_controller_crates"] == 28
    assert counts["movy_workspace_crates"] == 10
    assert counts["movy_pub_fns"] >= 488
    assert counts["sui_prover_workspace_crates"] == 5
    assert counts["sui_prover_pub_fns"] == 1495
    assert counts["python_research_pilot_dirs"] == 4


def test_all_four_research_pilot_dirs_indexed_as_pilots(loaded_index: dict) -> None:
    pilot_dirs = {
        row["crate_or_pkg"]
        for row in loaded_index["symbols_catalog"]
        if row.get("layer") == "research_pilot"
    }
    expected_dirs = {
        "research/quality_atlas",
        "research/atlas_batch_pilot",
        "research/version_map_pilot",
        "research/telemetry_presence_check",
    }
    assert expected_dirs.issubset(pilot_dirs)
    for row in loaded_index["symbols_catalog"]:
        if row.get("layer") == "research_pilot":
            assert row["status"] == "[PILOT]"


def test_reports_scripts_not_quarantined(loaded_index: dict) -> None:
    active_paths = {m["path"] for m in loaded_index["active_scripts"]}
    quarantine_paths = set(loaded_index["unreferenced_auxiliary_scripts_quarantine_candidates"])
    for req in (
        "scripts/reports/audit_snapshot_timestamps.py",
        "scripts/reports/check_bq_consumer_readback.py",
        "scripts/reports/check_bq_export_subset.py",
    ):
        assert req in active_paths, f"{req} must be in active_scripts"
        assert req not in quarantine_paths, f"{req} must NOT be quarantined"


def test_honest_stub_pilot_and_native_markers(loaded_index: dict) -> None:
    crates_by_manifest = {c["manifest"]: c for c in loaded_index["bound_local_crates"]}
    assert crates_by_manifest["adapters/rust-fuzz/Cargo.toml"]["status"] == "[? STUB]"
    assert crates_by_manifest["crates/graph-model/Cargo.toml"]["status"] == "[? STUB]"
    assert crates_by_manifest["crates/scheduler/Cargo.toml"]["status"] == "[NATIV-KERN]"

    edge_mem_by_path = {m["path"]: m for m in loaded_index["python_edge_memory"]}
    assert edge_mem_by_path["edge_memory/offline_timeseries_parity.py"]["status"] == "[PILOT]"
    assert edge_mem_by_path["edge_memory/kuzu_cpg_engine.py"]["status"] == "[NATIV-KERN]"


def test_canonical_zero_json_dataflow_channels_present(loaded_index: dict) -> None:
    endpoints = {d["path_or_endpoint"] for d in loaded_index["dataflow_and_schemas"]}
    for required in (
        "/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3",
        "/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow",
        "/dev/shm/shadow_ipc/kuzu_cpg_projection.arrow",
        "/dev/shm/shadow_ipc/leontief_atlas_priors.arrow",
        "/dev/shm/shadow_ipc/movy_objects_<target>.arrow",
        "/dev/shm/shadow_ipc/tree_traces_<target>.arrow",
        "/dev/shm/shadow_ipc/fuzz_meta_<target>.arrow",
        "127.0.0.1:9002",
        "127.0.0.1:9005",
        "data/memory/kuzu_db",
        "movy_engine/kuzu_l2_db",
        "movy_engine/kuzu_cpg.db",
    ):
        assert required in endpoints, f"Missing canonical dataflow channel: {required}"


@pytest.mark.parametrize(
    "term",
    [
        "parallax",
        "effort_leontief",
        "shadow_ipc_bus.sqlite3",
        "rust-fuzz",
        "sui-prover",
    ],
)
def test_fast_query_under_50ms_and_under_300_tokens(term: str) -> None:
    # Cold load from JSON on disk must stay < 50 ms
    res = ast_idx.query_index(term, index_path=INDEX_PATH)
    assert res["total_hits"] > 0
    assert res["elapsed_ms"] < 50.0, f"Query {term!r} took {res['elapsed_ms']} ms (>= 50 ms)"

    compact = ast_idx.format_compact_query_output(res)
    approx_tokens = len(compact.split())
    assert len(compact) <= 1050
    assert approx_tokens < 240, f"Compact output too large: {approx_tokens} words"


def test_cli_query_text_and_json_modes() -> None:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ast_idx.main(["--query", "parallax", "--index", str(INDEX_PATH)])
    assert rc == 0
    out = buf.getvalue()
    assert "SHADOW-AST query='parallax'" in out
    assert "[symbols]" in out
    assert "[dataflow]" in out

    buf_json = io.StringIO()
    with redirect_stdout(buf_json):
        rc_json = ast_idx.main(["--query", "effort_leontief", "--json", "--index", str(INDEX_PATH)])
    assert rc_json == 0
    parsed = json.loads(buf_json.getvalue())
    assert parsed["total_hits"] > 0
    assert parsed["elapsed_ms"] < 50.0


def test_gitops_guard_blocks_sqlite3_and_arrow_suffixes() -> None:
    for rel_path, expected_suffix in (
        ("dev_shm/shadow_ipc_bus.sqlite3", ".sqlite3"),
        ("dev_shm/shadow_ipc_bus.sqlite3-wal", ".sqlite3-wal"),
        ("dev_shm/shadow_ipc_bus.sqlite3-shm", ".sqlite3-shm"),
        ("artifacts/leontief_atlas_priors.arrow", ".arrow"),
    ):
        reason = gitops_guard.is_forbidden_staged_path(rel_path, "A")
        assert reason == f"forbidden_suffix:{expected_suffix}:{rel_path}"

    prot = gitops_guard.check_protection(REPO_ROOT)
    assert prot["ok"] is True, prot
    assert prot["expected_bound_local_crates"] == 28


def test_shadow_coordinator_skill_updated_to_f27_f28_and_5_triads() -> None:
    skill_path = REPO_ROOT / "skills" / "shadow-coordinator" / "SKILL.md"
    if not skill_path.exists():
        # `skills/` is intentionally excluded from Git by `gitops_guard.FORBIDDEN_STAGED_PREFIXES`;
        # on clean CI checkouts, verify the canonical tracked contract in AGENTS.md instead.
        agents_text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for required_marker in (
            "F-27",
            "F-28",
            "bound_local_crates_count() == 28",
            "pub mod monitor;",
        ):
            assert required_marker in agents_text, f"Missing marker in AGENTS.md: {required_marker}"
        return
    skill_text = skill_path.read_text(encoding="utf-8")
    for required_marker in (
        "AGENTS.md",
        "F-27",
        "F-28",
        "bound_local_crates_count() == 28",
        "pub mod monitor;",
        "@fw-planer",
        "@rust-planer",
        "@graph-planer",
        "@math-planer",
        "@cloud-planer",
        "40.90.237.97",
    ):
        assert required_marker in skill_text, f"Missing marker in SKILL.md: {required_marker}"
    assert "bd411f84" not in skill_text
    assert "2026-11-20" not in skill_text
