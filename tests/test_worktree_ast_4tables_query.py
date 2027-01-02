"""Regression tests for PKG-29 Hygiene & PKG-37/38 4-Table AST/Wiring Index + Query CLI."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import subprocess
import sys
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
        "/dev/shm/shadow_ipc/movy_objects_<target>.json",
        "/dev/shm/shadow_ipc/tree_traces/<target>_<cycle>.tree.json",
        "/dev/shm/shadow_ipc/ipc_ucb_combination_feedback.csv",
        "/dev/shm/shadow_ipc/ucb_combination_feedback.arrow",
        "127.0.0.1:9002",
        "127.0.0.1:9005",
        "data/memory/kuzu_db",
        "movy_engine/kuzu_l2_db",
        "movy_engine/kuzu_cpg.db",
    ):
        assert required in endpoints, f"Missing canonical dataflow channel: {required}"
    # PKG-159 anti-FP correction: the Movy runtime artifacts are JSON/CSV,
    # not native Arrow channels. fuzz_meta.json lives in the Movy output
    # directory (no fixed endpoint string), so it is matched by substring.
    assert any("fuzz_meta.json" in endpoint for endpoint in endpoints), (
        "Missing canonical dataflow channel: <movy output dir>/fuzz_meta.json"
    )
    superseded = {
        "/dev/shm/shadow_ipc/movy_objects_<target>.arrow",
        "/dev/shm/shadow_ipc/tree_traces_<target>.arrow",
        "/dev/shm/shadow_ipc/fuzz_meta_<target>.arrow",
    }
    assert not (superseded & endpoints), (
        f"Superseded native Arrow endpoints must not stay active: {superseded & endpoints}"
    )
    # The superseded spellings stay documented on the corrected channels.
    by_channel = {
        d["channel_id"]: d for d in loaded_index["dataflow_and_schemas"]
    }
    for channel_id, superseded_endpoint in (
        ("ipc_json_movy_objects", "/dev/shm/shadow_ipc/movy_objects_<target>.arrow"),
        ("ipc_json_tree_traces", "/dev/shm/shadow_ipc/tree_traces_<target>.arrow"),
        ("ipc_json_fuzz_meta", "/dev/shm/shadow_ipc/fuzz_meta_<target>.arrow"),
    ):
        channel = by_channel[channel_id]
        assert superseded_endpoint in channel["superseded_endpoint"]
        assert channel["kind"] == "ipc_json_atomic"
    # UCB feedback chain: Rust appends the CSV, Python validates one complete
    # generation and atomically publishes the Arrow projection.
    csv_channel = by_channel["ipc_csv_ucb_combination_feedback"]
    assert csv_channel["writer"].startswith("rust_controller/src/main.rs")
    arrow_channel = by_channel["arrow_ucb_combination_feedback"]
    assert arrow_channel["writer"].startswith("edge_memory/sync_unified_multi_graph.py")
    assert "source_generation_sha256" in arrow_channel["writer"]
    # Dual-listener/config drift: both gateway ports observed LISTEN with the
    # same owning PID; the canonical assignment stays OFFEN (no port is
    # claimed inactive or uniquely active).
    gateway = by_channel["openclaw_gateway_18789_18790"]
    assert "18789" in gateway["path_or_endpoint"]
    assert "18790" in gateway["path_or_endpoint"]
    note = gateway["port_drift_note"]
    assert "23568" in note
    assert "OFFEN" in note
    assert "06:39" in note and "06:48" in note
    gateway_blob = json.dumps(gateway, ensure_ascii=False).lower()
    assert "legacy" not in gateway_blob
    assert "active clean" not in gateway_blob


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


def test_revision_queries_use_the_observed_head(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, ...]] = []

    def fake_git_text(repo_root: Path, *args: str, timeout: int = 15) -> str:
        calls.append(args)
        if args[:2] == ("rev-parse", "--verify"):
            return "a1full\n"
        if args[:2] == ("rev-parse", "--abbrev-ref"):
            return "feat/test\n"
        if args[:3] == ("log", "-1", "--pretty=format:%s"):
            assert args[-1] == "h1full"
            return "observed head subject"
        if args[:3] == ("log", "-1", "--pretty=format:%cI"):
            assert args[-1] == "h1full"
            return "2026-12-28T00:00:00+00:00"
        if args[:2] == ("log", "--pretty=format:%h\x1f%s"):
            assert args[-1] == "anchor..h1full"
            return "h1\x1fobserved head subject"
        if args[:2] == ("log", "--date=iso-strict"):
            assert args[-1] == "a1full..h1full"
            return "h1\x1fobserved head subject\x1f2026-12-28T00:00:00+00:00"
        if args[:2] == ("diff", "--name-only"):
            assert args[-1] == "a1full..h1full"
            return "scripts/example.py\n"
        if args[:2] == ("diff", "--shortstat"):
            assert args[-1] == "a1full..h1full"
            return " 1 file changed, 1 insertion(+)\n"
        raise AssertionError(f"unexpected git query: {args}")

    monkeypatch.setattr(ast_idx, "_git_text", fake_git_text)
    monkeypatch.setattr(ast_idx, "_git_merge_base_is_ancestor", lambda *args: True)
    binding = ast_idx._collect_revision_binding(Path("/repo"), "h1full", "anchor", "a1full")
    changed = ast_idx._collect_changed_since_anchor(Path("/repo"), "a1full", "h1full")

    assert binding["bound_to_observed_head"] == "h1full"
    assert binding["head_subject"] == "observed head subject"
    assert binding["commits_after_requested_anchor"] == [
        {"commit": "h1", "subject": "observed head subject"}
    ]
    assert changed["comparison_available"] is True
    assert changed["commits_count"] == 1
    assert changed["files_changed"] == ["scripts/example.py"]
    assert all("HEAD" not in call for call in calls if call[0] in {"log", "diff", "show"})


def test_previous_index_blob_uses_the_observed_head(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output_path = tmp_path / "docs" / "memory" / "index.json"

    def fake_git_text(repo_root: Path, *args: str, timeout: int = 15) -> str:
        assert args == ("show", "h1full:docs/memory/index.json")
        return json.dumps({"source_revision": {"commit": "previous"}, "counts": {"symbols": 7}})

    monkeypatch.setattr(ast_idx, "_git_text", fake_git_text)
    commit, counts, source = ast_idx._load_previous_index_state(tmp_path, output_path, "h1full")
    assert commit == "previous"
    assert counts == {"symbols": 7}
    assert source == "git_head_blob"


def test_changed_since_anchor_git_failure_is_unknown_not_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ast_idx, "_git_text", lambda *args, **kwargs: None)
    monkeypatch.setattr(ast_idx, "_git_merge_base_is_ancestor", lambda *args: None)

    changed = ast_idx._collect_changed_since_anchor(Path("/repo"), "missing-anchor", "h1full")
    assert changed["comparison_available"] is False
    assert changed["anchor_is_ancestor_of_head"] is None
    assert changed["commits_count"] is None
    assert changed["files_changed_count"] is None
    assert set(changed["unavailable_queries"]) == {
        "git_log", "git_diff_names", "git_diff_shortstat", "git_merge_base"
    }

    parity = ast_idx._collect_revision_parity(
        {}, {}, "missing-anchor", "h1full", changed["commits_count"], changed["comparison_available"]
    )
    assert parity["commits_between"] is None
    assert parity["comparison_available"] is False


def test_changed_since_anchor_empty_success_is_not_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ast_idx, "_git_text", lambda *args, **kwargs: "")
    monkeypatch.setattr(ast_idx, "_git_merge_base_is_ancestor", lambda *args: False)

    changed = ast_idx._collect_changed_since_anchor(Path("/repo"), "other-branch", "h1full")
    assert changed["comparison_available"] is True
    assert changed["anchor_is_ancestor_of_head"] is False
    assert changed["commits_count"] == 0
    assert changed["files_changed_count"] == 0


def test_pkg161_162_modules_channels_and_master_anchors(loaded_index: dict) -> None:
    core_paths = {row["path"] for row in loaded_index["python_core_workflow"]}
    assert "src/sui_audit_workflow/framework_observation_ranker.py" in core_paths
    symbol_names = {row.get("sym") for row in loaded_index["symbols_catalog"]}
    assert "apply_observation_reward" in symbol_names

    channels = {row["channel_id"]: row for row in loaded_index["dataflow_and_schemas"]}
    observation = channels["sqlite_ipc_framework_observations"]
    assert "rust_controller/src/main.rs" in observation["writer"]
    assert "sole productive row writer" in observation["writer"]
    assert any("read_framework_observations" in reader for reader in observation["readers"])
    assert any("framework_observation_ranker.py" in reader for reader in observation["readers"])
    assert "default OFF" in observation["protection_rule"] or "default OFF" in json.dumps(observation)

    lanes = channels["cross_node_evidence_lanes"]
    assert "export_evidence_lanes" in lanes["writer"]
    assert "mode=ro" in lanes["writer"]
    assert "evidence_{observations,assignments,rewards,effect_receipts}" in lanes["path_or_endpoint"]
    assert any("build_atomic_bundle_tar" in reader for reader in lanes["readers"])
    assert any("_remote_install_script" in reader for reader in lanes["readers"])

    petri = channels["petri_closure_gateb_design"]
    assert petri["status"] == "[? STUB]"
    assert "NO PRODUCTIVE WRITER" in petri["writer"]
    assert "DESIGN ONLY" in petri["protection_rule"]

    edge_ids = {row["id"] for row in loaded_index["call_edges"]}
    assert {
        "edge_rust_observations_to_python_bridge",
        "edge_observation_event_to_ranker",
        "edge_cross_node_evidence_lanes",
    } <= edge_ids

    master = json.loads((REPO_ROOT / "docs" / "00-MASTER-INDEX.json").read_text(encoding="utf-8"))
    # PKG174-SSOT-REANCHOR (2026-12-31): the coordinated SSOT update moved
    # from the PKG165/T8 0625aec3 head to the published 0622ae90 integration.
    assert master["verified_commit"] == "0622ae90493d29e77ac46e36d9c897db163707ab"
    # The same coordinated reanchor advanced active_pkg from PKG-165 to PKG-174.
    assert master["active_pkg"] == "PKG-174"
    assert master["worktree_dirty"] is True
    for anchor in (
        "pkg160_p0a_p1a2_execution_2026_12_28",
        "pkg161_162_observation_triage_and_ranker_2026_12_29",
        "pkg162_petri_closure_design_2026_12_29",
        "pkg162_ersin5_ssot_sync_2026_12_29",
    ):
        assert anchor in master


def test_render_ai_ignores_is_crlf_stable_and_always_denies_git(tmp_path: Path) -> None:
    root = tmp_path
    (root / "src").mkdir()
    (root / "out").mkdir()
    (root / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    config_path = root / "config" / "index_allowlist.json"
    config_path.parent.mkdir()
    config = {
        "schema_version": 1,
        "include_root_files": True,
        "include_dirs": ["src"],
        "outputs": [".aiexclude"],
    }
    lf_config = (json.dumps(config, indent=2) + "\n").encode("utf-8")
    config_path.write_bytes(lf_config.replace(b"\n", b"\r\n"))
    script = REPO_ROOT / "scripts" / "indexing" / "render_ai_ignores.py"

    def run(*args: str):
        return subprocess.run(
            [sys.executable, str(script), "--root", str(root), *args],
            capture_output=True,
        )

    written = run("--write")
    assert written.returncode == 0, written.stderr.decode("utf-8", errors="replace")
    first = (root / ".aiexclude").read_bytes()
    text = first.decode("utf-8")
    expected_hash = hashlib.sha256(lf_config).hexdigest()[:16]
    assert f"allowlist sha256 {expected_hash}" in text
    assert "/.git/" in text.splitlines()
    assert "/out/" in text.splitlines()

    # LF and CRLF allowlist bytes must render and check identically.
    config_path.write_bytes(lf_config)
    checked = run("--check")
    assert checked.returncode == 0, checked.stderr.decode("utf-8", errors="replace")
    written = run("--write")
    assert written.returncode == 0, written.stderr.decode("utf-8", errors="replace")
    assert (root / ".aiexclude").read_bytes() == first

    # A real CI .git directory must not change the generated output either.
    (root / ".git").unlink()
    (root / ".git").mkdir()
    checked = run("--check")
    assert checked.returncode == 0, checked.stderr.decode("utf-8", errors="replace")
    written = run("--write")
    assert written.returncode == 0, written.stderr.decode("utf-8", errors="replace")
    assert (root / ".aiexclude").read_bytes() == first
