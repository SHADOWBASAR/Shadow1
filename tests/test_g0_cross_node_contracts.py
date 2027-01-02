"""G0 interface contract tests (Python side) - E1 OFFLINE UNIT/CONTRACT ONLY.

HONEST SCOPE:
  * No live VM1/VM2 input is consumed here. Every test NAMES the real
    interface/schema it exercises and is explicitly a unit/contract test.
  * No mock is ever reported as live evidence. `monkeypatch` is used ONLY to
    simulate an ABSENT dependency so the fail-closed / honest-MISSING contract
    can be asserted (a negative contract), never to fabricate a live pass.
  * tmp_path only; zero production stores touched (F-28). e2 = 0, e3 = 0,
    full_loop_accepted = false.
  * Tests that must run against real VM2 graphs/readers are listed in
    `docs/reports/2026-12-30-g0-interface-contract-tests.json`.

Coverage:
  (1) cross-node ipc_framework_observations + ipc_closed_loop_receipts idempotency
      (no duplicate rows / no double reward on VM1->VM2 re-delivery)
  (2) Jetson/Basis generation mismatch fail-closed, exact match allowed
  (3) canonical /srv/shadow/prod/data/memory + /srv/shadow/prod/ipc vs legacy split
  (5) T8 false-promotion contract linked (not duplicated)
  (+) Kuzu/Ladybug L2 W1..W11 vocabulary + W2/W9 real provenance (no name heuristic)
  (+) Kuzu->Ladybug migration parity (additive, no resets)
  (+) Rust decompile/v7-IR -> Python normalization -> Ladybug/Neo4j ->
      Leontief/UCB -> assignment chain (generation-bound)
  (+) Neo4j L3 effect needs nodes/edges/reader rows, not container health
  (+) external framework/crate readers report honest MISSING, not silent parity
"""

from __future__ import annotations

import hashlib
import inspect
import json
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

SCHEMA_FILE = REPO_ROOT / "schemas" / "sqlite_ipc_bus_8tables.sql"
PROD = "/srv/shadow/prod"
MEMORY = f"{PROD}/data/memory"
IPC = f"{PROD}/ipc"


def _schema_body() -> str:
    """The mirrored DDL only (header comment stripped) from the version-bound schema file."""
    text = SCHEMA_FILE.read_text(encoding="utf-8")
    return text.split("-- ============================================================================\n", 2)[-1]


def _bus(tmp_path: Path) -> Path:
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(str(bus))
    try:
        con.executescript(_schema_body())
        con.commit()
    finally:
        con.close()
    return bus


def _w_block(text: str, start_key: str, end_key: str) -> str:
    i = text.index(f'"{start_key}": (')
    j = text.index(f'"{end_key}": (', i)
    return text[i:j]


# ---------------------------------------------------------------------------
# (1) cross-node idempotency: no duplicate rows / no double reward
# ---------------------------------------------------------------------------
def test_g0_bus_idempotency_anchors_are_run_id_primary_keys() -> None:
    body = _schema_body()
    obs = body[body.index("CREATE TABLE IF NOT EXISTS ipc_framework_observations ("):]
    obs = " ".join(obs[: obs.index(") STRICT;")].split())
    rec = body[body.index("CREATE TABLE IF NOT EXISTS ipc_closed_loop_receipts ("):]
    rec = " ".join(rec[: rec.index(") STRICT;")].split())
    # the idempotency anchor for both cross-node lanes is run_id (PRIMARY KEY)
    assert "run_id TEXT PRIMARY KEY" in obs
    assert "run_id TEXT PRIMARY KEY" in rec
    # the productive writer is idempotent by construction
    main_rs = (REPO_ROOT / "rust_controller" / "src" / "main.rs").read_text(encoding="utf-8")
    assert "INSERT OR IGNORE INTO ipc_framework_observations" in main_rs


def test_g0_cross_node_observations_and_receipts_are_idempotent(tmp_path: Path) -> None:
    from scripts.ops import shadow_control_channel_bridge as bridge

    bus = _bus(tmp_path)
    con = sqlite3.connect(str(bus))
    try:
        obs = ("run-1", "Movy_Concolic", "cetus_clmm", "pool::swap", "oracle_lag",
               "CLASS2_COVERAGE", 0.5, "a" * 64, 1000)
        # VM1 write + VM2 re-delivery of the SAME run_id -> idempotent
        con.execute("INSERT OR IGNORE INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)", obs)
        con.execute("INSERT OR IGNORE INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)", obs)
        con.commit()
        assert con.execute("SELECT count(*) FROM ipc_framework_observations").fetchone()[0] == 1

        rec = ("run-1", "cetus_clmm", "PROP-1", 0.1, "movy", "z3", "UNPROVEN",
               "NOT_RUN", "CONTINUE", "b" * 64, 1, "gen-x", "f" * 64, 341905794)
        con.execute("INSERT OR IGNORE INTO ipc_closed_loop_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rec)
        con.execute("INSERT OR IGNORE INTO ipc_closed_loop_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rec)
        con.commit()
        assert con.execute("SELECT count(*) FROM ipc_closed_loop_receipts").fetchone()[0] == 1

        # a genuinely distinct run is a new row (not conflated with run-1)
        con.execute(
            "INSERT OR IGNORE INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("run-2", "Movy_Concolic", "cetus_clmm", "pool::swap", "oracle_lag",
             "CLASS2_COVERAGE", 0.25, "c" * 64, 2000),
        )
        con.commit()
        assert con.execute("SELECT count(*) FROM ipc_framework_observations").fetchone()[0] == 2
    finally:
        con.close()

    # real RO reader sees exactly the two distinct observations
    rows = bridge.read_framework_observations(bus)
    assert {r["run_id"] for r in rows} == {"run-1", "run-2"}


def test_g0_observation_normalization_is_reward_idempotent_and_honest() -> None:
    from edge_memory.sync_unified_multi_graph import normalize_framework_observation

    row = {
        "run_id": "run-1", "framework_id": "Movy_Concolic", "target_slug": "cetus_clmm",
        "module_fn": "pool::swap", "defect_class": "oracle_lag", "reward_class": "CLASS2_COVERAGE",
        "observed_delta": 0.5, "source_sha256": "a" * 64, "observed_at_ms": 1000,
    }
    f1 = normalize_framework_observation(row)
    f2 = normalize_framework_observation(dict(row))
    # same identity -> same finding_id: a re-delivery can never mint a second reward
    assert f1["finding_id"] == f2["finding_id"]
    assert f1["verdict"] == "E1_CANDIDATE" and f1["observed_delta"] == 0.5
    # non-evidence outcome classes carry NO reward (anti-fabrication)
    for rc in ("TIMEOUT", "ERROR", "UNPROVEN", "CALIBRATION_ONLY"):
        f = normalize_framework_observation({**row, "reward_class": rc, "observed_delta": 0.9})
        assert f["observed_delta"] == 0.0, rc
    # fail-closed on unknown reward class and on broken identity
    with pytest.raises(ValueError):
        normalize_framework_observation({**row, "reward_class": "CLASS9_UNKNOWN"})
    with pytest.raises(ValueError):
        normalize_framework_observation({**row, "source_sha256": "short"})


def test_g0_cross_node_evidence_lanes_are_additive_and_idempotent(tmp_path: Path) -> None:
    from scripts.ops.sync_jetson_leontief_cross_node import export_evidence_lanes

    bus = _bus(tmp_path)
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "CREATE TABLE leontief_ucb1_assignment (generation_id TEXT NOT NULL,"
            " rank INTEGER NOT NULL, target_key TEXT NOT NULL, is_exploration INTEGER"
            " NOT NULL, channel TEXT NOT NULL) STRICT"
        )
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("run-1", "Movy_Concolic", "cetus_clmm", "pool::swap", "oracle_lag",
             "CLASS2_COVERAGE", 0.5, "a" * 64, 1000),
        )
        con.execute(
            "INSERT INTO leontief_ucb1_assignment VALUES (?,?,?,?,?)",
            ("gen-x", 1, "NAVI_Prime::incentive_v2::entry_borrow", 0, "head"),
        )
        con.execute(
            "INSERT INTO ipc_closed_loop_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("run-1", "cetus_clmm", "PROP-1", 0.1, "movy", "z3", "UNPROVEN",
             "NOT_RUN", "CONTINUE", "b" * 64, 1, "gen-x", "f" * 64, 341905794),
        )
        con.commit()
    finally:
        con.close()

    gen = {"generation_id": "gen-pkg161-test", "snapshot_sha256": "f" * 64, "checkpoint_seq": 341905794}
    out = tmp_path / "lanes"
    r1 = export_evidence_lanes(bus, out, gen)
    files1 = sorted(p.name for p in out.glob("evidence_*.json"))
    assert r1["lanes"]["observations"]["row_count"] == 1
    assert r1["lanes"]["effect_receipts"]["row_count"] == 1

    # re-delivery -> UNCHANGED, and NO new/duplicate lane files (no double reward)
    r2 = export_evidence_lanes(bus, out, gen)
    for name, info in r2["lanes"].items():
        if info["status"] != "MISSING":
            assert info["status"] == "UNCHANGED", (name, info)
    assert sorted(p.name for p in out.glob("evidence_*.json")) == files1


# ---------------------------------------------------------------------------
# (2) Jetson/Basis generation mismatch fail-closed, exact match allowed
# ---------------------------------------------------------------------------
def test_g0_generation_identity_deterministic_and_mismatch_distinct() -> None:
    from research.quality_atlas.release_learning import compute_leontief_generation_id

    snapshot = hashlib.sha256(b"g0-generation-fixture").hexdigest()
    other = hashlib.sha256(b"g0-generation-other").hexdigest()
    g1 = compute_leontief_generation_id(snapshot, 341905794)
    assert g1 == compute_leontief_generation_id(snapshot, 341905794)  # exact match allowed
    assert g1 != compute_leontief_generation_id(other, 341905794)      # snapshot skew
    assert g1 != compute_leontief_generation_id(snapshot, 341905795)   # checkpoint skew


def test_g0_jetson_canonical_generation_tamper_fails_closed(tmp_path: Path) -> None:
    pa = pytest.importorskip("pyarrow")
    pa_ipc = pytest.importorskip("pyarrow.ipc")
    from research.quality_atlas.release_learning import (
        compute_leontief_generation_id,
        write_canonical_leontief_sbf_and_arrow,
    )
    from scripts.ops.run_jetson_cuda_leontief_worker import read_canonical_leontief_generation

    checkpoint = 341_905_794
    snapshot = hashlib.sha256(b"g0-jetson-canonical-fixture").hexdigest()
    generation_id = compute_leontief_generation_id(snapshot, checkpoint)
    root = tmp_path / "canonical"
    root.mkdir()
    row = {
        "target_key": "navi-prime::pool::swap", "doc_package_key": "navi-prime",
        "move_package_digest": "0x" + "1" * 64, "module_fn": "pool::swap",
        "primal_effort": 1.0, "adjoint_leverage": 2.0, "e1_prior_raw": 0.2,
        "spectral_radius_hat": 0.5, "kappa_cond": 2.0, "checkpoint_seq": checkpoint,
        "generation_id": generation_id, "imported_at": "2026-12-26T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    arrow_path = root / "leontief_atlas_priors.arrow"
    write_canonical_leontief_sbf_and_arrow(
        [row], arrow_path=arrow_path, sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json", checkpoint_seq=checkpoint,
        snapshot_sha256=snapshot, generation_id=generation_id,
        imported_at="2026-12-26T00:00:00+00:00",
    )
    # exact match allowed: the untampered canonical export reads back its identity
    ident = read_canonical_leontief_generation(arrow_path)
    assert ident["generation_id"] == generation_id
    assert ident["snapshot_sha256"] == snapshot
    # tampered generation_id -> fail-closed (never silently accepted)
    with arrow_path.open("rb") as stream:
        table = pa_ipc.open_file(stream).read_all()
    metadata = dict(table.schema.metadata or {})
    metadata[b"generation_id"] = b"gen-invalid"
    bad_path = root / "invalid-canonical.arrow"
    with pa_ipc.new_file(str(bad_path), table.replace_schema_metadata(metadata).schema) as writer:
        writer.write_table(table.replace_schema_metadata(metadata))
    with pytest.raises(ValueError, match="generation_id does not match"):
        read_canonical_leontief_generation(bad_path)


def test_g0_cross_node_generation_mismatch_is_fail_closed(tmp_path: Path) -> None:
    from scripts.ops.sync_jetson_leontief_cross_node import export_evidence_lanes

    bus = _bus(tmp_path)
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "CREATE TABLE leontief_ucb1_generation (generation_id TEXT NOT NULL,"
            " snapshot_sha256 TEXT NOT NULL, checkpoint_seq INTEGER NOT NULL,"
            " write_seq INTEGER NOT NULL) STRICT"
        )
        con.execute(
            "INSERT INTO leontief_ucb1_generation VALUES (?,?,?,?)",
            ("g1", "f" * 64, 341905794, 1),
        )
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("run-1", "Movy_Concolic", "cetus_clmm", "pool::swap", "oracle_lag",
             "CLASS2_COVERAGE", 0.5, "a" * 64, 1000),
        )
        con.commit()
    finally:
        con.close()

    exact = {"generation_id": "g1", "snapshot_sha256": "f" * 64, "checkpoint_seq": 341905794}
    assert export_evidence_lanes(bus, tmp_path / "b", exact)["generation_check"]["status"] == "BOUND"
    other = {"generation_id": "g2", "snapshot_sha256": "e" * 64, "checkpoint_seq": 341905795}
    mism = export_evidence_lanes(bus, tmp_path / "m", other)
    assert mism["generation_check"]["status"] == "GENERATION_MISMATCH"


# ---------------------------------------------------------------------------
# (3) canonical paths vs legacy split
# ---------------------------------------------------------------------------
def test_g0_canonical_paths_vs_legacy_split(monkeypatch: pytest.MonkeyPatch) -> None:
    azure = json.loads((REPO_ROOT / "config" / "azure-targets.json").read_text(encoding="utf-8"))
    layers = azure["isolation_layers"]
    assert layers["data_root"] == PROD
    assert layers["memory_root"] == MEMORY
    assert layers["ipc_root"] == IPC

    storage = (REPO_ROOT / "rust_controller" / "src" / "storage_router" / "mod.rs").read_text(encoding="utf-8")
    assert 'pub const SHADOW_PROD_ROOT: &str = "/srv/shadow/prod";' in storage
    assert 'pub const SHADOW_IPC_ROOT: &str = "/srv/shadow/prod/ipc";' in storage

    import sui_audit_workflow.azure_paths as paths

    for key in ("SHADOW_IPC_ROOT", "SHADOW_IPC_DIR", "SHADOW_DATA_ROOT", "SHADOW_BASE_DIR", "SHADOW_TMP_ROOT"):
        monkeypatch.delenv(key, raising=False)
    assert paths.AZURE_PROD_ROOT == PROD
    assert paths.AZURE_MEMORY_ROOT == MEMORY
    assert paths.resolve_ipc_root() == IPC

    # NEGATIVE: the legacy split must not be an active default in the canonical sources
    legacy = "/opt/shadow/current/data/memory"
    for rel in ("rust_controller/src/storage_router/mod.rs", "src/sui_audit_workflow/azure_paths.py"):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for line in src.splitlines():
            if legacy in line:
                assert "historical" in line.lower(), (rel, line)


# ---------------------------------------------------------------------------
# (5) T8 false-promotion contract linked (not duplicated)
# ---------------------------------------------------------------------------
def test_g0_t8_false_promotion_contract_is_linked_not_duplicated() -> None:
    t8 = (REPO_ROOT / "rust_controller" / "tests" / "pkg175_t8_false_promotion_fix.rs").read_text(encoding="utf-8")
    for case in (
        "pkg175_t8_gate_blocks_the_real_9006_calibration_attestation",
        "pkg175_t8_gate_fails_closed_on_each_missing_condition",
        "pkg175_t8_gate_accepts_a_real_target_bound_control",
        "pkg175_t8_only_concrete_effects_are_positive",
    ):
        assert case in t8
    fa = (REPO_ROOT / "rust_controller" / "src" / "framework_adapters.rs").read_text(encoding="utf-8")
    assert "pub fn evaluate_patched_control_gate" in fa
    assert "pub fn fork_status_is_concrete_effect" in fa
    # the G0 Rust test LINKS the existing regression instead of re-asserting it
    g0 = (REPO_ROOT / "rust_controller" / "tests" / "g0_interface_contracts.rs").read_text(encoding="utf-8")
    assert 'include_str!("pkg175_t8_false_promotion_fix.rs")' in g0


# ---------------------------------------------------------------------------
# Kuzu/Ladybug L2 W1..W11 vocabulary + W2/W9 real provenance
# ---------------------------------------------------------------------------
def test_g0_l2_w1_w10_canonical_keys_and_w11_separate() -> None:
    from scripts.ops.generate_rich_kuzu_l2_arrow_and_index import CANONICAL_W1_TO_W10_KEYS

    assert CANONICAL_W1_TO_W10_KEYS == (
        "W1_UNCHECKED_SHARED_OBJECT",
        "W2_VERSION_GUARD",
        "W3_ORACLE_BOUNDARY",
        "W4_LAG_WINDOW_BREAKER",
        "W5_CAPABILITY_OWNERSHIP",
        "W6_CAPABILITY_LEAK",
        "W7_PRECISION_ARITHMETIC",
        "W8_REENTRANCY_HOT_POTATO",
        "W9_STALE_TAINT_FLOW",
        "W10_UPGRADE_STORAGE_MISMATCH",
    )
    assert len(CANONICAL_W1_TO_W10_KEYS) == 10
    # W11 is a SEPARATE entry-visibility hint, never part of the W1..W10 Arrow contract
    assert all("W11" not in key for key in CANONICAL_W1_TO_W10_KEYS)
    engine = (REPO_ROOT / "scripts" / "shadow_movy_l0_l9_engine.py").read_text(encoding="utf-8")
    assert "W11_PUBLIC_PACKAGE_ENTRY" in engine


def test_g0_l2_w2_and_w9_require_real_provenance_not_name_heuristic() -> None:
    engine = (REPO_ROOT / "scripts" / "shadow_movy_l0_l9_engine.py").read_text(encoding="utf-8")
    w2 = _w_block(engine, "W2_VERSION_SKEW", "W3_ROUNDING_FARM")
    w9 = _w_block(engine, "W9_DYNAMIC_FIELD_COLLISION", "W10_OBJECT_WRAPPING_UNVERIFIED")
    # W2 is grounded in the real Package->Package upgraded_from relation
    assert "upgraded_from" in w2 and "p_new:Package" in w2 and "p_old:Package" in w2
    # W9 is grounded in the real writes_shared edge attributes (taint/data-dep)
    assert "writes_shared" in w9 and "user_controlled_key" in w9 and "has_domain_prefix" in w9
    # NEGATIVE: neither may be produced by a name substring heuristic
    for block in (w2, w9):
        assert "toLower(" not in block
        assert "name CONTAINS" not in block
    # the engine documents the anti-heuristic stance and the relation provenance map
    assert "instead of fabricating a name-based fallback" in engine
    assert '"W2_VERSION_SKEW": "upgraded_from"' in engine


# ---------------------------------------------------------------------------
# Kuzu -> Ladybug migration parity (additive, no resets)
# ---------------------------------------------------------------------------
def test_g0_kuzu_to_ladybug_migration_is_additive_and_f28_safe(tmp_path: Path) -> None:
    from scripts.ops.migrate_kuzu_to_ladybug_parquet import migrate_kuzu_to_ladybug

    src = tmp_path / "kuzu_db"
    src.write_bytes(b"kuzu-offline-fixture")
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    receipt = migrate_kuzu_to_ladybug(src, tmp_path / "lbug", tmp_path / "staging", dry_run=True)
    assert receipt["status"] == "DRY_RUN_READY"
    assert receipt["source_sha256_before"] == sha
    # additive: a dry-run creates no target / staging (no reset of any store)
    assert not (tmp_path / "lbug").exists()
    assert not (tmp_path / "staging").exists()

    text = (REPO_ROOT / "scripts" / "ops" / "migrate_kuzu_to_ladybug_parquet.py").read_text(encoding="utf-8")
    assert "read_only=True" in text                       # Kuzu source is opened read-only
    assert "target_exists_refusing_overwrite" in text     # additive, never overwrites
    assert "f28_source_unchanged" in text and "MIGRATED_PARITY_OK" in text
    assert "node_parity" in text and "rel_parity" in text
    for bad in ("DROP TABLE", "DELETE FROM", "CREATE OR REPLACE", "DETACH DELETE"):
        assert bad not in text, f"destructive DDL found in migrator: {bad}"

    with pytest.raises(FileNotFoundError):
        migrate_kuzu_to_ladybug(tmp_path / "missing", tmp_path / "l2", tmp_path / "s2", dry_run=True)


# ---------------------------------------------------------------------------
# decompile/v7-IR -> normalize -> graph -> Leontief/UCB -> assignment chain
# ---------------------------------------------------------------------------
def test_g0_decompile_ir_to_assignment_chain_is_generation_bound() -> None:
    from scripts.ops.vm2_static_decompile_loop import normalize_finding

    norm = normalize_finding(
        {"rule": "SKRY-04", "severity": "high", "function": "pool::swap",
         "message": "m", "location": {"file": "/x/pool.move", "line": 12}},
        target_name="cetus_clmm", source_dir_label="sources",
    )
    assert norm["target"] == "cetus_clmm"
    assert norm["module"] == "pool" and norm["function"] == "swap"
    assert norm["rule"] == "SKRY-04" and norm["severity"] == "HIGH"
    assert norm["source_dir"] == "sources"
    # no fabricated rule: an unknown finding keeps an explicit default, never a guessed rule
    unknown = normalize_finding({}, target_name="t")
    assert unknown["rule"] == "static_finding" and unknown["function"] == "unknown"

    # chain markers: Rust decompile/v7-IR artifacts -> Python normalize -> graph ->
    # Leontief/UCB -> generation-bound assignment
    loop = (REPO_ROOT / "scripts" / "ops" / "vm2_static_decompile_loop.py").read_text(encoding="utf-8")
    assert "disassembled_v7" in loop and "static_kuzu_facts.jsonl" in loop
    daemon = (REPO_ROOT / "scripts" / "ops" / "shadow_multi_graph_feedback_daemon.py").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS leontief_ucb1_assignment" in daemon
    assert "PRIMARY KEY(generation_id,rank)" in daemon
    assert "FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation" in daemon


# ---------------------------------------------------------------------------
# Neo4j L3 effect needs nodes/edges/reader rows, not container health
# ---------------------------------------------------------------------------
def test_g0_neo4j_l3_effect_requires_rows_not_container_health() -> None:
    from sui_audit_workflow.memory_graph import Neo4jMirrorBridge, SophiaEpisodicMemory

    class _OfflineBridge(Neo4jMirrorBridge):
        """Forces the REAL failover path (no live Neo4j here): a container
        'healthy' flag alone must never be reported as an L3 effect."""

        def _init_driver(self) -> None:
            self._driver = None
            self.failover_active = True

    bridge = _OfflineBridge(memory=SophiaEpisodicMemory(":memory:"))
    assert bridge.verification_source_status == "offline_withheld"
    # fail-closed: no Cypher ran -> ZERO fabricated candidate rows
    assert bridge.get_verified_bounties() == []
    assert bridge._failover_query("MATCH (n) RETURN n") == []

    # the real reader effect is a Cypher gate over nodes/edges returning
    # checkpoint/delta effect fields (not a container-health boolean)
    gate_src = inspect.getsource(Neo4jMirrorBridge.execute_anti_fp_cypher_gate)
    for rel in ("CONTAINS_FN", "TARGETS_SLICE", "COMPILES_TO", "EXECUTED_BY",
                "PRODUCES_CANDIDATE", "CORROBORATED_BY", "REPLAYED_ON_SNAPSHOT", "CALIBRATED_AGAINST"):
        assert rel in gate_src, rel
    assert "checkpoint_seq" in gate_src and "delta_accum_net" in gate_src
    assert "reproducibility_score >= 0.95" in gate_src and "delta_accum_net > 0" in gate_src


# ---------------------------------------------------------------------------
# external framework/crate readers: honest MISSING, not silent parity
# ---------------------------------------------------------------------------
def test_g0_external_framework_readers_report_honest_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil as _shutil
    from pathlib import Path as _Path
    from sui_audit_workflow.real_framework_runner import RealFrameworkRunner

    # Simulate ABSENT external binaries (negative contract, NOT a live claim).
    # `shutil.which=None` alone is not hermetic: inspect_all_frameworks also probes
    # absolute fallback prefixes such as /usr/local/bin. On VM2 a real sui-prover
    # installation therefore correctly appeared available despite the mocked PATH.
    # Patch the file probe as well so the fixture actually represents total absence;
    # production code and the assertions remain unchanged.
    monkeypatch.setattr(_shutil, "which", lambda _name: None)
    monkeypatch.setattr(_Path, "is_file", lambda _self: False)
    for env in ("SHADOW_MOVY_BIN", "SHADOW_SUI_PROVER_BIN", "SHADOW_CERTORA_BIN",
                "SHADOW_REVELA_BIN", "SHADOW_SKRY_BIN", "SHADOW_KNOWDIT_BIN",
                "SHADOW_MOVESCANNER_BIN", "SHADOW_BOOGIE_BIN", "BOOGIE_EXE", "CERTORAKEY"):
        monkeypatch.delenv(env, raising=False)

    runner = RealFrameworkRunner()
    inventory = runner.inspect_all_frameworks()
    for name in ("movy", "sui-prover", "boogie", "cvlm", "revela", "move-scanner", "skry", "knowdit-parser"):
        assert name in inventory, name
        # honest absence: never a fabricated 'Available' (silent parity)
        assert inventory[name]["binary_available"] is False, name
        assert inventory[name]["status"] == "ToolUnavailable", name
    # the cvlm honest wrapper is never 'backend_ready' without the upstream prover+key
    assert inventory["cvlm"]["backend_ready"] is False

    health = runner.check_native_cli_health()
    assert health["movy"]["status"] == "ToolUnavailable"
    assert health["cvlm"]["status"] == "ToolUnavailable"
