"""PKG163 scripts/config review fixes: focused negative regressions (isolated fixtures).

Covers the five verified review findings (each untrusted review claim was
verified against current source first; tmp_path only; no production store,
network, service start or Mainnet transaction):

1. scripts/movy_dual_solver_sync_orchestrator.py: a command WITHOUT an output
   option is EXPLICITLY not warm -- the warm-snapshot probe must never fall
   back to the current working directory (PKG163-CR).
2. scripts/movy_dual_solver_sync_orchestrator.py: a CONFIGURED nested SHM
   cache dir (SHADOW_MASTER_ENV_SHM_DIR) is created on first use; only the
   DEFAULT /dev/shm target still requires the OS-provided parent (PKG163-CR).
3. scripts/ops/cross_framework_orchestration_bridge.py: invalid Petri inputs
   fail CLOSED inside the queue step -- no publication, an INVALID_INPUT-style
   status with enqueued 0, and the bridge run continues (PKG163-CR).
4. scripts/ops/sync_jetson_leontief_cross_node.py: the source-bus snapshot
   identity follows the canonical Rust CR4 reader
   (rust_controller/src/mission_filter/mod.rs::load_verified_leontief_ucb1_next_assignments):
   generation_id == the loaded priors' snapshot_sha256 (case-insensitive)
   plus checkpoint_seq -- NEVER source_priors_sha256 (the source priors
   export FILE hash; PKG-148 CR4 writer: SUCCESS rows carry the envelope
   snapshot in generation_id, ERROR/SKIPPED rows carry synthetic
   pkg148-cp<cp>-ws<seq> ids).
5. config/azure-targets.json: the VM1 graph-restore proof states the verified
   REDUCED 8-file set exactly as measured in
   docs/reports/2026-12-29-ersin5-graph-restore.json (VM2 full 75-file set),
   while the active Ersin5 IPs and all historical blocks stay preserved.

E1 only; e2=0, e3=0; no production store touched.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import scripts.movy_dual_solver_sync_orchestrator as orch  # noqa: E402
from scripts.ops.cross_framework_orchestration_bridge import (  # noqa: E402
    _run_petri_closure_queue_step,
    run_cross_framework_bridge,
)
from scripts.ops.sync_jetson_leontief_cross_node import export_evidence_lanes  # noqa: E402


# ---------------------------------------------------------------------------
# 1) missing output option is explicitly NOT warm (no CWD probe)
# ---------------------------------------------------------------------------


def _write_warm_snapshot_dir(base: Path) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    (base / "env.bin").write_bytes(b"W" * 65_537)
    (base / "fuzz_meta.json").write_text(
        json.dumps({"checkpoint": int(orch.MAINNET_LATEST_CHECKPOINT)}),
        encoding="utf-8",
    )
    return base


def test_missing_output_option_is_explicitly_not_warm(monkeypatch, tmp_path):
    """A command without -o/--output must be treated as NOT warm even when the
    CURRENT WORKING DIRECTORY itself looks like a complete warm snapshot."""
    warm_cwd = _write_warm_snapshot_dir(tmp_path / "looks_like_warm_snapshot")
    monkeypatch.chdir(warm_cwd)
    monkeypatch.setenv("SHADOW_MOVY_OFFLINE_WARM_MODE", "1")
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    monkeypatch.delenv("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", raising=False)
    empty_ipc = tmp_path / "ipc"
    empty_ipc.mkdir()
    monkeypatch.setattr(orch, "SHM_IPC", str(empty_ipc))

    argv = orch.build_worker_launch_argv(
        "cetus_clmm",
        "movy sui test --machine-output report.json",
        ipc_dir=str(empty_ipc),
    )
    assert "--graphql-deployment" in argv

    # control: the same subcommand WITH a real warm output dir stays un-injected
    # (as_posix: shlex.split would eat Windows backslashes as escapes)
    warm_out = _write_warm_snapshot_dir(tmp_path / "warm_out")
    argv_warm = orch.build_worker_launch_argv(
        "cetus_clmm",
        f"movy sui test -o {warm_out.as_posix()} --machine-output report.json",
        ipc_dir=str(empty_ipc),
    )
    assert "--graphql-deployment" not in argv_warm


# ---------------------------------------------------------------------------
# 2) configured nested SHM cache dirs are created on first use
# ---------------------------------------------------------------------------


def test_configured_nested_shm_cache_dir_is_created_on_first_use(monkeypatch, tmp_path):
    ipc_root = tmp_path / "ipc"
    ipc_root.mkdir()
    nested = ipc_root / "cache" / "shadow"  # 'cache' does not exist yet
    monkeypatch.setattr(orch, "SHM_SHADOW_DIR", str(nested))

    verified_env = tmp_path / "verified_master_env.bin"
    verified_env.write_bytes(b"M" * 4096)
    abi_src = tmp_path / "canonical_defi_oracle_abis.json"
    abi_src.write_text('{"pkg163": {}}', encoding="utf-8")

    res = orch.stage_persistent_shm_cache(
        shm_shadow=None,
        persistent_abis=str(abi_src),
        master_env_candidates=[str(verified_env)],
        min_master_bytes=1024,
    )
    assert res["abis_staged"] is True
    assert res["master_env_staged"] is True
    assert res["master_env_source"] == str(verified_env)
    assert res["master_env_bytes"] == 4096
    assert (nested / "master_env.bin").read_bytes() == b"M" * 4096
    assert (nested / "hydrated_master_snapshot" / "env.bin").is_file()


def test_default_shm_target_still_requires_the_os_provided_parent(monkeypatch, tmp_path):
    missing_parent_default = tmp_path / "no" / "dev" / "shm" / "shadow"
    monkeypatch.setattr(orch, "SHM_SHADOW_DIR", str(missing_parent_default))
    monkeypatch.setattr(orch, "_DEFAULT_SHM_SHADOW_DIR", str(missing_parent_default))

    res = orch.stage_persistent_shm_cache(
        shm_shadow=None, persistent_abis=None, master_env_candidates=[]
    )
    assert res == {
        "abis_staged": False,
        "master_env_staged": False,
        "master_env_source": None,
        "master_env_bytes": 0,
        "hydrated_snapshot_staged": False,
    }
    assert not missing_parent_default.exists()


# ---------------------------------------------------------------------------
# 3) invalid Petri inputs fail closed inside the bridge queue step
# ---------------------------------------------------------------------------


def _petri_bus(ipc_dir: Path) -> Path:
    bus = ipc_dir / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(str(bus))
    con.execute(
        "CREATE TABLE ipc_validation_queue ("
        " job_id TEXT PRIMARY KEY, property_id TEXT, target_protocol TEXT,"
        " target_module TEXT, target_function TEXT, package_digest TEXT,"
        " checkpoint INTEGER, primary_tool TEXT, primary_family TEXT,"
        " status TEXT, evidence_tier TEXT, bayes_confidence REAL,"
        " created_at_ms INTEGER, updated_at_ms INTEGER)"
    )
    con.execute(
        "CREATE TABLE ipc_smt_witnesses ("
        " witness_id TEXT PRIMARY KEY, target TEXT, verdict TEXT)"
    )
    con.commit()
    con.close()
    return bus


def _write_invalid_petri_signatures(path: Path, variant: str) -> None:
    if variant == "unsupported_schema":
        document = {"schema_version": "pkg163-petri-closure-input-v0", "signature_sets": [{}]}
    elif variant == "missing_signature_field":
        document = {
            "schema_version": "pkg163-petri-closure-input-v1",
            "signature_sets": [
                {
                    "signature_id": "sig-pkg163-negative",
                    # package_digest / checkpoint / target_* intentionally missing
                    "functions": [
                        {
                            "name": "withdraw",
                            "entry_public": True,
                            "effects": [{"type": "0xpkg::vault::Coin", "delta": 1}],
                            "required_caps": [],
                            "hot_potato_types": [],
                        }
                    ],
                }
            ],
        }
    else:  # pragma: no cover - parametrization guard
        raise AssertionError(variant)
    path.write_text(json.dumps(document), encoding="utf-8")


@pytest.mark.parametrize("variant", ["unsupported_schema", "missing_signature_field"])
def test_invalid_petri_inputs_fail_closed_in_the_queue_step(tmp_path, variant):
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    bus = _petri_bus(ipc_dir)
    signatures = ipc_dir / "petri_closure_signatures.json"
    _write_invalid_petri_signatures(signatures, variant)

    bus_bytes_before = bus.read_bytes()
    res = _run_petri_closure_queue_step(ipc_dir)

    assert res["status"] == "INVALID_INPUT"
    assert res["enqueued"] == 0
    assert res["input_path"] == str(signatures)
    assert res["productive_activation"] is False
    assert res["mainnet_tx_count"] == 0
    assert res["evidence_tier"] == "E1"
    assert res["error"]
    # fail-closed: nothing was published and the bus file is untouched
    assert bus.read_bytes() == bus_bytes_before
    con = sqlite3.connect(f"file:{bus}?mode=ro", uri=True)
    try:
        tables = {
            row[0]
            for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "ipc_petri_closure_results" not in tables
        assert (
            con.execute(
                "SELECT count(*) FROM ipc_validation_queue WHERE job_id LIKE 'PETRI-%'"
            ).fetchone()[0]
            == 0
        )
    finally:
        con.close()


def test_invalid_petri_input_does_not_abort_the_bridge_run(tmp_path):
    ipc_dir = tmp_path / "ipc"
    mem_dir = tmp_path / "memory"
    ipc_dir.mkdir()
    mem_dir.mkdir()
    _petri_bus(ipc_dir)
    _write_invalid_petri_signatures(
        ipc_dir / "petri_closure_signatures.json", "missing_signature_field"
    )

    status = run_cross_framework_bridge(
        node_id="vm2",
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        max_enqueue=0,
    )
    assert status["status"] == "OK"
    assert status["mainnet_tx_count"] == 0
    assert status["petri_closure"]["status"] == "INVALID_INPUT"
    assert status["petri_closure"]["enqueued"] == 0
    # the remaining bridge steps still ran and wrote the status report
    assert (ipc_dir / "cross_framework_bridge_status.json").is_file()


# ---------------------------------------------------------------------------
# 4) snapshot identity follows the canonical Rust CR4 reader
# ---------------------------------------------------------------------------

GENERATION = {
    # canonical display id (compute_leontief_generation_id format)
    "generation_id": "gen-341905794-" + "a" * 16,
    "snapshot_sha256": "a" * 64,
    "checkpoint_seq": 341905794,
}


def _make_canonical_generation_bus(path: Path, rows: list) -> None:
    """Mirror the REAL PKG-148 CR3 STRICT writer schema
    (research/quality_atlas/release_learning.py LEONTIEF_UCB1_BUS_DDL):
    no snapshot_sha256 column; the envelope snapshot travels in generation_id
    (SUCCESS rows) and the source priors export FILE hash in
    source_priors_sha256."""
    con = sqlite3.connect(str(path))
    con.execute(
        "CREATE TABLE leontief_ucb1_generation ("
        " generation_id TEXT PRIMARY KEY, write_seq INTEGER NOT NULL UNIQUE,"
        " checkpoint_seq INTEGER NOT NULL, status TEXT NOT NULL,"
        " source_priors_sha256 TEXT NOT NULL, updated_at TEXT NOT NULL"
        " ) STRICT"
    )
    con.execute(
        "CREATE TABLE ipc_framework_observations ("
        " run_id TEXT PRIMARY KEY, framework_id TEXT NOT NULL,"
        " target_slug TEXT NOT NULL, module_fn TEXT NOT NULL,"
        " defect_class TEXT NOT NULL, reward_class TEXT NOT NULL,"
        " observed_delta REAL NOT NULL, source_sha256 TEXT NOT NULL,"
        " observed_at_ms INTEGER NOT NULL) STRICT"
    )
    con.execute(
        "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
        (
            "run-pkg163",
            "Movy_Concolic",
            "cetus_clmm",
            "pool::swap",
            "oracle_lag",
            "UNPROVEN",
            0.0,
            "b" * 64,
            1000,
        ),
    )
    con.executemany(
        "INSERT INTO leontief_ucb1_generation"
        " (generation_id, write_seq, checkpoint_seq, status, source_priors_sha256,"
        " updated_at) VALUES (?,?,?,?,?,?)",
        rows,
    )
    con.commit()
    con.close()


def test_canonical_schema_success_generation_binds_via_generation_id(tmp_path):
    """CR4: a correctly bound SUCCESS generation carries the envelope snapshot
    in generation_id while source_priors_sha256 holds the DIFFERENT source
    export file hash. The superseded source_priors_sha256 comparison marked
    exactly this row GENERATION_MISMATCH."""
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _make_canonical_generation_bus(
        bus,
        [
            (
                GENERATION["snapshot_sha256"],
                7,
                GENERATION["checkpoint_seq"],
                "SUCCESS",
                "f" * 64,  # source priors export FILE hash != snapshot
                "2026-12-29T20:00:00+00:00",
            )
        ],
    )
    res = export_evidence_lanes(bus, tmp_path / "lanes", GENERATION)
    assert res["generation_check"]["status"] == "BOUND"
    assert (
        res["generation_check"]["source_generation"]["snapshot_sha256"]
        == GENERATION["snapshot_sha256"]
    )
    info = res["lanes"]["observations"]
    assert info["status"] == "EXPORTED"
    payload = json.loads((tmp_path / "lanes" / info["file"]).read_text(encoding="utf-8"))
    assert payload["generation_check"]["status"] == "BOUND"
    assert payload["generation"]["snapshot_sha256"] == GENERATION["snapshot_sha256"]


def test_source_priors_sha256_is_never_the_snapshot_identity(tmp_path):
    """Negative inversion: a row whose source_priors_sha256 EQUALS the
    canonical snapshot but whose generation_id is a different 64-hex value
    must mismatch -- the file-hash column must never satisfy the binding."""
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _make_canonical_generation_bus(
        bus,
        [
            (
                "c" * 64,
                7,
                GENERATION["checkpoint_seq"],
                "SUCCESS",
                GENERATION["snapshot_sha256"],
                "2026-12-29T20:00:00+00:00",
            )
        ],
    )
    res = export_evidence_lanes(bus, tmp_path / "lanes", GENERATION)
    assert res["generation_check"]["status"] == "GENERATION_MISMATCH"
    payload = json.loads(
        (tmp_path / "lanes" / res["lanes"]["observations"]["file"]).read_text(
            encoding="utf-8"
        )
    )
    assert payload["generation_check"]["status"] == "GENERATION_MISMATCH"


def test_fail_closed_error_row_keeps_honest_mismatch_and_exports(tmp_path):
    """ERROR/SKIPPED rows carry synthetic non-attributable generation ids
    (pkg148-cp<cp>-ws<seq>): the mismatch is intended (fail-closed writer) and
    the lanes are still exported as observed, honestly marked."""
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _make_canonical_generation_bus(
        bus,
        [
            (
                GENERATION["snapshot_sha256"],
                7,
                GENERATION["checkpoint_seq"],
                "SUCCESS",
                "f" * 64,
                "2026-12-29T19:59:00+00:00",
            ),
            (
                f"pkg148-cp{GENERATION['checkpoint_seq']}-ws00000008",
                8,
                GENERATION["checkpoint_seq"],
                "ERROR",
                "f" * 64,
                "2026-12-29T20:00:00+00:00",
            ),
        ],
    )
    res = export_evidence_lanes(bus, tmp_path / "lanes", GENERATION)
    assert res["generation_check"]["status"] == "GENERATION_MISMATCH"
    assert res["lanes"]["observations"]["status"] == "EXPORTED"


def test_cr4_binding_is_case_insensitive_and_checkpoint_exact(tmp_path):
    bus1 = tmp_path / "bus_cp.sqlite3"
    _make_canonical_generation_bus(
        bus1,
        [
            (
                "A" * 64,
                7,
                GENERATION["checkpoint_seq"] + 1,
                "SUCCESS",
                "f" * 64,
                "2026-12-29T20:00:00+00:00",
            )
        ],
    )
    # uppercase snapshot binds case-insensitively, but a different
    # checkpoint_seq still closes the binding (exact checkpoint match)
    mismatched = export_evidence_lanes(bus1, tmp_path / "lanes_cp", GENERATION)
    assert mismatched["generation_check"]["status"] == "GENERATION_MISMATCH"

    bus2 = tmp_path / "bus_ci.sqlite3"
    _make_canonical_generation_bus(
        bus2,
        [
            (
                "A" * 64,
                7,
                GENERATION["checkpoint_seq"],
                "SUCCESS",
                "f" * 64,
                "2026-12-29T20:00:00+00:00",
            )
        ],
    )
    bound = export_evidence_lanes(bus2, tmp_path / "lanes_ci", GENERATION)
    assert bound["generation_check"]["status"] == "BOUND"


# ---------------------------------------------------------------------------
# 5) azure-targets.json restore proof matches the verified report
# ---------------------------------------------------------------------------


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_azure_targets_vm1_restore_proof_matches_the_verified_report():
    config = _load_json(REPO_ROOT / "config" / "azure-targets.json")
    report = _load_json(
        REPO_ROOT / "docs" / "reports" / "2026-12-29-ersin5-graph-restore.json"
    )
    vm1_files = int(report["targets"]["vm1"]["files_manifest"])
    vm2_files = int(report["targets"]["vm2"]["files_manifest"])
    assert (vm1_files, vm2_files) == (8, 75)

    vm1_evidence = config["vm"]["measured_state_2026_12_29"]["measured_evidence"]
    vm2_evidence = config["heavy_verifier_vm"]["measured_state_2026_12_29"][
        "measured_evidence"
    ]
    # VM1 states the verified REDUCED set and no longer claims the full set
    assert f"{vm1_files} files" in vm1_evidence
    assert "75 files" not in vm1_evidence
    assert "graph-restore-20261229" in vm1_evidence
    # VM2 keeps the verified full-set proof
    assert f"{vm2_files} files" in vm2_evidence
    # the other two in-file statements agree with the same verified stand
    restore_note = config["isolation_layers"]["graph_restore_staging_2026_12_29"]
    graph_health = config["runtime_health"]["graph_and_feedback"]
    for statement in (restore_note, graph_health):
        assert f"VM2 full {vm2_files} files" in statement
        assert f"VM1 reduced {vm1_files} files" in statement


def test_azure_targets_preserves_active_ersin5_ips_and_historical_blocks():
    config = _load_json(REPO_ROOT / "config" / "azure-targets.json")
    # active Ersin5 topology (2026-12-29): VM1 20.7.147.218 / VM2 20.84.49.17
    assert config["vm"]["public_ip"] == "20.7.147.218"
    assert config["vm"]["private_ip"] == "10.41.1.4"
    assert config["heavy_verifier_vm"]["public_ip"] == "20.84.49.17"
    assert config["heavy_verifier_vm"]["private_ip"] == "10.40.1.4"
    assert "20.7.147.218" in config["active_note"]
    assert "20.84.49.17" in config["active_note"]
    # historical blocks stay preserved: stopped ersin3 migration sources,
    # rollback origins, historical archive nodes
    historical = "\n".join(config["historical_archive_nodes"])
    for ip in ("57.162.26.130", "135.222.208.253", "172.191.172.47", "20.121.136.17"):
        assert ip in historical
    assert config["vm"]["rollback_origin"].startswith("vm2 172.191.172.47")
    assert config["heavy_verifier_vm"]["rollback_origin"].startswith(
        "shadowvm2 20.121.136.17"
    )
    # the stopped ersin3 sources are explicitly NOT active targets
    assert "not active deploy/SSH/bridge/Jetson/CI target" in config["active_note"]
