"""ERSIN5-CROSS-NODE-CONTROL-P0 isolated production-wiring contracts.

Only tmp_path SQLite/Arrow fixtures are used. No VM, project DB/graph, network,
service, transaction, E2 or E3 claim is made.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3

import pytest

from research.quality_atlas.release_learning import (
    LEONTIEF_UCB1_BUS_DDL,
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
    write_leontief_ucb1_generation_bus,
)
from scripts.ops.run_jetson_cuda_leontief_worker import read_canonical_leontief_generation
from scripts.ops.sync_jetson_leontief_cross_node import (
    DEFAULT_AZURE_HEAVY_HOST,
    DEFAULT_AZURE_HOST,
    PROD_HOST_ROLES,
    _resolve_allowed_azure_host,
    export_evidence_lanes,
    import_evidence_lanes,
    read_cross_node_bus,
    run_evidence_transport,
    verify_production_host_role,
)
from scripts.ops import shadow_control_channel_bridge as control
from scripts.ops import sync_jetson_leontief_cross_node as cross_node

REPO_ROOT = Path(__file__).resolve().parents[1]
CP = 341_905_794
PACKAGE = "0x" + "1" * 64
OTHER_PACKAGE = "0x" + "2" * 64
SNAPSHOT = hashlib.sha256(b"ersin5-production-wiring").hexdigest()
GENERATION = {
    "generation_id": compute_leontief_generation_id(SNAPSHOT, CP),
    "snapshot_sha256": SNAPSHOT,
    "checkpoint_seq": CP,
}


def _schema() -> str:
    text = (REPO_ROOT / "schemas" / "sqlite_ipc_bus_8tables.sql").read_text(encoding="utf-8")
    return text.split("-- ============================================================================\n", 2)[-1]


def _bus(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.executescript(_schema())
        con.commit()
    finally:
        con.close()
    return path


def _canonical(
    root: Path, *, snapshot_sha256: str = SNAPSHOT, checkpoint_seq: int = CP,
    functions: tuple[str, ...] = ("liquidate", "swap"),
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    generation_id = compute_leontief_generation_id(snapshot_sha256, checkpoint_seq)
    rows = []
    for function in functions:
        rows.append({
            "target_key": f"Scallop::pool::{function}",
            "doc_package_key": "Scallop",
            "move_package_digest": PACKAGE,
            "module_fn": f"pool::{function}",
            "primal_effort": 1.0,
            "adjoint_leverage": 2.0,
            "e1_prior_raw": 0.1,
            "spectral_radius_hat": 0.5,
            "kappa_cond": 2.0,
            "checkpoint_seq": checkpoint_seq,
            "generation_id": generation_id,
            "imported_at": "2026-12-31T00:00:00+00:00",
            "imported_at_unix": 1_800_000_000,
        })
    path = root / "canonical_vm_leontief_atlas_priors.arrow"
    write_canonical_leontief_sbf_and_arrow(
        rows, arrow_path=path, sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=checkpoint_seq, snapshot_sha256=snapshot_sha256,
        generation_id=generation_id,
        imported_at="2026-12-31T00:00:00+00:00",
    )
    assert read_canonical_leontief_generation(path)["generation_id"] == generation_id
    return path


def _observation(bus: Path) -> None:
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("vm1-run-1", "Movy_Concolic", "scallop", "pool::swap", "oracle_lag",
             "CLASS2_COVERAGE", 0.25, "a" * 64, 1_000),
        )
        con.commit()
    finally:
        con.close()


def _generation_with_assignments(bus: Path, target_keys: list[str] | None = None) -> None:
    keys = target_keys or ["Scallop::pool::swap", "Scallop::pool::liquidate"]
    con = sqlite3.connect(str(bus))
    try:
        for ddl in LEONTIEF_UCB1_BUS_DDL:
            con.execute(ddl)
        con.execute(
            """INSERT INTO leontief_ucb1_generation (
                generation_id,write_seq,checkpoint_seq,status,reward_policy,gamma,
                exploration_reserve_ratio,primal_rel_l1,primal_rel_linf,
                adjoint_rel_l1,adjoint_rel_linf,receipts_verified,
                effect_sequences_differ,effect_improved_boosted_targets,
                effect_boosted_target_count,effect_mean_boosted_rank_delta,
                effect_exploitation_selections,effect_distinct_exploitation_targets,
                source_priors_sha256,source_edges_sha256,updated_at,schema_version
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (SNAPSHOT, 1, CP, "SUCCESS", "zero", 0.95, 0.15, 0.0, 0.0,
             0.0, 0.0, 1, 1, 1, len(keys), 1.0, len(keys), len(keys),
             "b" * 64, "c" * 64, datetime.now(timezone.utc).isoformat(), 1),
        )
        for rank, key in enumerate(keys, 1):
            con.execute(
                "INSERT INTO leontief_ucb1_assignment VALUES (?,?,?,?,?,?)",
                (SNAPSHOT, rank, rank, key, 0, "exploitation"),
            )
        con.execute(
            "INSERT INTO leontief_ucb1_receipt VALUES (?,?,?,?,?)",
            (SNAPSHOT, "vm2-reader", len(keys), 0, 1),
        )
        con.commit()
    finally:
        con.close()


def _copy_lanes(files: list[str], destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for raw in files:
        shutil.copy2(raw, destination / Path(raw).name)


def _legacy_control(ipc: Path, *, package: str = PACKAGE, updated_at_ms: int = 1_000) -> dict:
    ipc.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": "scallop",
        "package_digest": package,
        "checkpoint": CP,
        "privilege_functions": ["pool::liquidate", "pool::swap"],
        "include_modules": ["pool"],
        "include_functions": ["pool::liquidate", "pool::swap"],
        "pyth_feed_status": "UNAVAILABLE",
        "pyth_freshness_epoch_ms": 0,
        "pyth_vaa_verified": False,
        "pyth_feed_ids": [],
        "updated_at_ms": updated_at_ms,
    }
    (ipc / "movy_control_scallop.json").write_text(json.dumps(document), encoding="utf-8")
    return document


def _count(bus: Path, table: str) -> int:
    con = sqlite3.connect(str(bus))
    try:
        exists = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,),
        ).fetchone()
        if exists is None:
            return 0
        return int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    finally:
        con.close()


def _alias_control_fixture(ipc: Path) -> None:
    legacy = _legacy_control(ipc)
    legacy["target_name"] = "scallop_protocol"
    (ipc / "movy_control_scallop_protocol.json").write_text(json.dumps(legacy), encoding="utf-8")
    (ipc / "movy_control_scallop.json").unlink()


def test_ersin5_assignment_target_protocol_alias_preserves_exact_move_binding(
    tmp_path: Path,
) -> None:
    ipc = tmp_path / "ipc"
    _alias_control_fixture(ipc)
    assignments = [{
        "rank": 1,
        "target_key": "Scallop_Protocol::pool::swap",
        "assignment_id": "assignment-alias-1",
    }]
    canonical_rows = [{
        "target_key": "scallop-protocol::pool::swap",
        "doc_package_key": "scallop-protocol",
        "move_package_digest": PACKAGE,
        "module_fn": "pool::swap",
        "checkpoint_seq": CP,
    }]
    documents, skipped = control.build_assignment_control_documents(
        ipc, assignments, canonical_rows, GENERATION, PACKAGE, now_ms=1_000,
    )
    assert skipped == []
    assert len(documents) == 1
    assert documents[0]["privilege_functions"] == ["pool::swap", "pool::liquidate"]
    assert documents[0]["include_functions"] == ["pool::swap", "pool::liquidate"]


@pytest.mark.parametrize("has_exact_key", [True, False])
def test_ersin5_alias_collision_prefers_exact_or_fails_closed(
    tmp_path: Path, has_exact_key: bool,
) -> None:
    ipc = tmp_path / "ipc"
    _alias_control_fixture(ipc)
    assignment_key = "Scallop_Protocol::pool::swap"
    canonical_rows = [
        {
            "target_key": (assignment_key if has_exact_key else "scallop_protocol::pool::swap"),
            "doc_package_key": "scallop-protocol",
            "move_package_digest": PACKAGE,
            "module_fn": "pool::swap",
            "checkpoint_seq": CP,
        },
        {
            "target_key": "scallop-protocol::pool::swap",
            "doc_package_key": "scallop-protocol",
            "move_package_digest": PACKAGE,
            "module_fn": "pool::mint",
            "checkpoint_seq": CP,
        },
    ]
    documents, skipped = control.build_assignment_control_documents(
        ipc, [{"rank": 1, "target_key": assignment_key, "assignment_id": "collision"}],
        canonical_rows, GENERATION, PACKAGE, now_ms=1_000,
    )
    if has_exact_key:
        assert skipped == []
        assert len(documents) == 1
        assert documents[0]["privilege_functions"][0] == "pool::swap"
        assert "pool::mint" not in documents[0]["include_functions"]
    else:
        assert documents == []
        assert skipped == [{"target_name": "scallop_protocol", "status": "NO_CANONICAL_ASSIGNMENT"}]


@pytest.mark.parametrize(
    "target_key",
    [
        "Scallop_Protocol::pool::liquidate",
        "Bucket_Protocol::pool::swap",
        "scallop-protocol",
        "",
    ],
)
def test_ersin5_assignment_target_alias_never_relaxes_module_protocol_or_shape(
    tmp_path: Path, target_key: str,
) -> None:
    ipc = tmp_path / "ipc"
    _alias_control_fixture(ipc)
    assignments = [{"rank": 1, "target_key": target_key, "assignment_id": "assignment-negative"}]
    canonical_rows = [{
        "target_key": "scallop-protocol::pool::swap",
        "doc_package_key": "scallop-protocol",
        "move_package_digest": PACKAGE,
        "module_fn": "pool::swap",
        "checkpoint_seq": CP,
    }]
    documents, skipped = control.build_assignment_control_documents(
        ipc, assignments, canonical_rows, GENERATION, PACKAGE, now_ms=1_000,
    )
    assert documents == []
    assert skipped == [{"target_name": "scallop_protocol", "status": "NO_CANONICAL_ASSIGNMENT"}]


def test_ersin5_directional_transport_to_one_control_row_and_t_plus_one(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    vm1_ipc = tmp_path / "vm1" / "ipc"
    vm2_ipc = tmp_path / "vm2" / "ipc"
    vm1_bus = _bus(vm1_ipc / "shadow_ipc_bus.sqlite3")
    vm2_bus = _bus(vm2_ipc / "shadow_ipc_bus.sqlite3")
    _observation(vm1_bus)
    _generation_with_assignments(vm2_bus)
    vm1_wire = tmp_path / "wire-vm1"
    vm2_wire = tmp_path / "wire-vm2"

    # VM1 has observations but no leontief generation table. The explicit
    # canonical source identity binds the read-only observation export.
    first = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=canonical, evidence_root=vm1_wire,
        transfer=False, enforce_production=False,
    )
    assert first["export"]["lane_allowlist"] == ["observations"]
    assert first["export"]["generation_check"]["status"] == "BOUND"
    assert first["import"]["status"] == "MISSING_LANES"
    observation_lane = first["outgoing_files"]
    assert len(observation_lane) == 1
    payload = json.loads(Path(observation_lane[0]).read_text(encoding="utf-8"))
    assert payload["rows"][0]["generation_id"] == GENERATION["generation_id"]
    assert payload["rows"][0]["package_digest"] == PACKAGE

    _copy_lanes(observation_lane, vm2_wire / "incoming" / "from_vm1")
    second = run_evidence_transport(
        "vm2", ipc_dir=vm2_ipc, canonical_export=canonical, evidence_root=vm2_wire,
        transfer=False, enforce_production=False,
    )
    assert second["import"]["status"] == "IMPORTED"
    assert second["import"]["reader"]["observation_count"] == 1
    assert second["export"]["lane_allowlist"] == ["assignments"]
    assert second["export"]["lanes"]["assignments"]["row_count"] == 2
    assignment_lane = second["outgoing_files"]
    assignment_payload = json.loads(Path(assignment_lane[0]).read_text(encoding="utf-8"))
    assert {row["source_generation_id"] for row in assignment_payload["rows"]} == {SNAPSHOT}
    assert {row["generation_id"] for row in assignment_payload["rows"]} == {GENERATION["generation_id"]}

    _copy_lanes(assignment_lane, vm1_wire / "incoming" / "from_vm2")
    third = run_evidence_transport(
        "vm1", ipc_dir=vm1_ipc, canonical_export=canonical, evidence_root=vm1_wire,
        transfer=False, enforce_production=False,
    )
    assert third["import"]["status"] == "IMPORTED"
    assert third["import"]["imported"] == 2
    assert third["import"]["reader"]["assignment_count"] == 2
    assert _count(vm1_bus, "cross_node_leontief_assignments") == 2
    replay = import_evidence_lanes(
        vm1_wire / "incoming" / "from_vm2", vm1_bus, GENERATION, PACKAGE,
        lane_allowlist=("assignments",),
    )
    assert replay["status"] == "REPLAYED"
    assert replay["duplicates"] == 2
    assert _count(vm1_bus, "cross_node_leontief_assignments") == 2

    baseline = _legacy_control(vm1_ipc)
    # t: no SQLite control row, so main.rs would retain the legacy fallback.
    assert control.read_rust_compatible_control(vm1_bus, "scallop", PACKAGE, CP) is None
    applied = control.run_assignment_control_once(
        vm1_ipc, canonical_export=canonical, now_ms=5_000,
    )
    assert applied["status"] == "EFFECT_APPLIED", applied
    assert applied["control_rows_inserted"] == 1
    assert applied["control_rows_written"] == 1
    assert applied["selector_changes"] == 1
    assert _count(vm1_bus, "ipc_movy_control") == 1
    assert _count(vm1_bus, "ipc_movy_control_assignment_provenance") == 1
    row_t1 = control.read_rust_compatible_control(vm1_bus, "scallop", PACKAGE, CP)
    assert row_t1 is not None
    assert row_t1["privilege_functions"] == ["pool::swap", "pool::liquidate"]
    assert row_t1["include_functions"] == ["pool::swap", "pool::liquidate"]
    assert row_t1["include_functions"] != baseline["include_functions"]
    assert applied["reader_effect"] is True

    # Identical evidence is a no-op even with a later writer clock.
    replayed = control.run_assignment_control_once(
        vm1_ipc, canonical_export=canonical, now_ms=6_000,
    )
    assert replayed["status"] == "REPLAYED", replayed
    assert replayed["control_rows_written"] == 0
    assert replayed["duplicates"] == 1
    assert _count(vm1_bus, "ipc_movy_control") == 1
    assert _count(vm1_bus, "ipc_movy_control_assignment_provenance") == 1


def test_ersin5_generation_package_empty_and_missing_control_fail_closed(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    _legacy_control(ipc)
    empty = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert empty["status"] == "NO_ASSIGNMENTS"
    assert empty["reader_effect"] is False
    assert control.read_rust_compatible_control(bus, "scallop", PACKAGE, CP) is None

    source = _bus(tmp_path / "vm2.sqlite3")
    _generation_with_assignments(source)
    with pytest.raises(ValueError, match="GENERATION_MISMATCH"):
        export_evidence_lanes(
            source, tmp_path / "bad-generation",
            dict(GENERATION, generation_id="other", snapshot_sha256="f" * 64),
            source_generation=dict(GENERATION, generation_id="other", snapshot_sha256="f" * 64),
            package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
        )
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    wrong_generation = import_evidence_lanes(
        lanes, bus, dict(GENERATION, generation_id="other"), PACKAGE,
        lane_allowlist=("assignments",),
    )
    assert wrong_generation["status"] == "GENERATION_MISMATCH_SKIPPED"
    wrong_package = import_evidence_lanes(
        lanes, bus, GENERATION, OTHER_PACKAGE, lane_allowlist=("assignments",),
    )
    assert wrong_package["status"] == "PACKAGE_MISMATCH_SKIPPED"
    assert _count(bus, "cross_node_evidence_provenance") == 0

    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    wrong_control = _legacy_control(ipc, package=OTHER_PACKAGE)
    assert wrong_control["package_digest"] == OTHER_PACKAGE
    rejected = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert rejected["status"] == "NO_SELECTOR_EFFECT"
    assert rejected["reader_effect"] is False
    assert _count(bus, "ipc_movy_control") == 0


def test_ersin5_assignment_replay_conflict_never_overwrites(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    source = _bus(tmp_path / "source.sqlite3")
    target = _bus(tmp_path / "target.sqlite3")
    _generation_with_assignments(source)
    first_dir = tmp_path / "first"
    export_evidence_lanes(
        source, first_dir, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        first_dir, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    before = read_cross_node_bus(target, generation=GENERATION, package_digest=PACKAGE)
    con = sqlite3.connect(str(source))
    try:
        con.execute(
            "UPDATE leontief_ucb1_assignment SET target_key=? WHERE generation_id=? AND rank=1",
            ("Scallop::pool::liquidate", SNAPSHOT),
        )
        con.commit()
    finally:
        con.close()
    changed_dir = tmp_path / "changed"
    export_evidence_lanes(
        source, changed_dir, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    conflict = import_evidence_lanes(
        changed_dir, target, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )
    assert conflict["status"] == "REPLAY_CONFLICT"
    after = read_cross_node_bus(target, generation=GENERATION, package_digest=PACKAGE)
    assert [row["target_key"] for row in after["assignments"]] == [
        row["target_key"] for row in before["assignments"]
    ]
    assert _count(target, "cross_node_leontief_assignments") == 2


def test_ersin5_defaults_legacy_aliases_and_imds_roles_are_explicit() -> None:
    assert DEFAULT_AZURE_HOST == "azureuser@20.7.147.218"
    assert DEFAULT_AZURE_HEAVY_HOST == "azureuser@20.84.49.17"
    assert _resolve_allowed_azure_host("prod") == DEFAULT_AZURE_HOST
    assert _resolve_allowed_azure_host("vm2") == DEFAULT_AZURE_HEAVY_HOST
    assert _resolve_allowed_azure_host("legacy-ersin3-vm1") == "azureuser@57.162.26.130"
    assert _resolve_allowed_azure_host("legacy-ersin3-vm2") == "azureuser@135.222.208.253"
    for retired in (
        "azureuser@57.162.26.130", "azureuser@135.222.208.253",
        "azureuser@172.191.172.47", "azureuser@20.121.136.17",
    ):
        with pytest.raises(ValueError, match="Unsupported Azure host"):
            _resolve_allowed_azure_host(retired)
    metadata = {
        "vm1": {
            "name": "shadow-vm1", "location": "eastus2",
            "subscriptionId": "f0378b3f-2882-43e9-97ee-c07cd45d0ae6",
            "resourceGroupName": "rg-shadow-prod",
        },
        "vm2": {
            "name": "shadow-vm2", "location": "eastus",
            "subscriptionId": "f0378b3f-2882-43e9-97ee-c07cd45d0ae6",
            "resourceGroupName": "rg-shadow-prod",
        },
    }
    for role, document in metadata.items():
        verified = verify_production_host_role(role, metadata=document)
        assert verified["host"] == PROD_HOST_ROLES[role]["host"]
    with pytest.raises(ValueError, match="host role mismatch"):
        verify_production_host_role("vm1", metadata=metadata["vm2"])
    with pytest.raises(ValueError, match="host role mismatch"):
        verify_production_host_role(
            "vm1", metadata={**metadata["vm1"], "subscriptionId": "legacy-subscription"},
        )


def test_ersin5_control_replay_detects_non_selector_tamper_without_write(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    _legacy_control(ipc)
    applied = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert applied["status"] == "EFFECT_APPLIED"

    con = sqlite3.connect(str(bus))
    try:
        con.execute("UPDATE ipc_movy_control SET pyth_feed_count=99 WHERE target_name='scallop'")
        con.commit()
        tampered = con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone()
    finally:
        con.close()
    assert tampered is not None

    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)

    con = sqlite3.connect(str(bus))
    try:
        current = con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone()
    finally:
        con.close()
    assert current == tampered
    assert control.read_rust_compatible_control(bus, "scallop", PACKAGE, CP)["pyth_feed_count"] == 99
    assert _count(bus, "ipc_movy_control") == 1
    assert _count(bus, "ipc_movy_control_assignment_provenance") == 1


def test_ersin5_assignment_time_does_not_fence_new_source_generation(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"

    _legacy_control(ipc, updated_at_ms=100)
    applied = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=1_000)
    assert applied["status"] == "EFFECT_APPLIED"
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT updated_at_ms FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()[0] == 100
        assert con.execute(
            "SELECT updated_at_ms FROM ipc_movy_control_assignment_provenance "
            "WHERE target_name='scallop'"
        ).fetchone()[0] == 1_000
    finally:
        con.close()

    # A genuinely newer source generation is newer by its own source clock,
    # even though its timestamp is below the earlier assignment wall clock.
    _legacy_control(ipc, updated_at_ms=200)
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        assert control.publish_control_documents(con, control.load_control_documents(ipc)) == 1
    finally:
        con.close()
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT updated_at_ms FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()[0] == 200
    finally:
        con.close()


def test_ersin5_selector_effect_compares_existing_bus_row(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    _legacy_control(ipc, updated_at_ms=100)
    documents, skipped = control.build_assignment_control_documents(
        ipc, read_cross_node_bus(bus, generation=GENERATION, package_digest=PACKAGE)["assignments"],
        cross_node.canonical_leontief_rows(canonical), GENERATION, PACKAGE, now_ms=1_000,
    )
    assert not skipped and len(documents) == 1

    # The BUS already contains the desired selector order, while legacy JSON
    # still has the old order. Only provenance/source maintenance remains.
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        control.publish_control_documents(con, documents)
    finally:
        con.close()
    result = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=2_000)
    assert result["status"] == "NO_SELECTOR_EFFECT", result
    assert result["selector_changes"] == 0
    assert result["reader_effect"] is False
    assert result["readback"]["scallop"]["privilege_functions"] == [
        "pool::swap", "pool::liquidate",
    ]


def test_ersin5_merged_selector_limit_fails_closed_and_repeats(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    legacy = _legacy_control(ipc)
    # 128 existing entries plus the new swap selector would exceed Rust's
    # fixed read bound after the merge.
    merged_base = [f"pool::existing_{index}" for index in range(127)] + ["pool::liquidate"]
    legacy["privilege_functions"] = merged_base
    legacy["include_functions"] = list(merged_base)
    source_path = ipc / "movy_control_scallop.json"
    source_path.write_text(json.dumps(legacy), encoding="utf-8")
    source_bytes = source_path.read_bytes()

    for _ in range(2):
        with pytest.raises(ValueError, match="exceeds 128 selectors"):
            control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
        assert _count(bus, "ipc_movy_control") == 0
        assert _count(bus, "ipc_movy_control_assignment_provenance") == 0
        assert source_path.read_bytes() == source_bytes


def test_ersin5_canonical_export_switch_between_reads_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    canonical = _canonical(tmp_path / "canonical")
    replacement = _canonical(
        tmp_path / "replacement", snapshot_sha256=hashlib.sha256(b"replacement").hexdigest(),
    )
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    _legacy_control(ipc)
    original_package_binding = cross_node.canonical_package_binding

    def replace_after_package_read(path: Path) -> str:
        package = original_package_binding(path)
        shutil.copyfile(replacement, path)
        return package

    monkeypatch.setattr(cross_node, "canonical_package_binding", replace_after_package_read)
    with pytest.raises(ValueError, match="canonical export changed"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert _count(bus, "ipc_movy_control") == 0
    assert _count(bus, "ipc_movy_control_assignment_provenance") == 0


def test_ersin5_assignment_reapplies_only_receipt_bound_feedback(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    _legacy_control(ipc)
    first = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert first["status"] == "EFFECT_APPLIED"

    # The same selector delta without a feedback receipt remains tamper.
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "UPDATE ipc_movy_control SET privilege_fns_csv=?,include_functions_csv=? WHERE target_name='scallop'",
            ("pool::liquidate,pool::swap", "pool::liquidate,pool::swap"),
        )
        con.commit()
        manual_selector_tamper = con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()
    finally:
        con.close()
    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_500)
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone() == manual_selector_tamper
        # Restore the assignment state only as isolated fixture setup for the
        # following legitimate observation-feedback transition.
        con.execute(
            "UPDATE ipc_movy_control SET privilege_fns_csv=?,include_functions_csv=? WHERE target_name='scallop'",
            ("pool::swap,pool::liquidate", "pool::swap,pool::liquidate"),
        )
        con.commit()
    finally:
        con.close()

    observation = {
        "run_id": "feedback-liquidate", "framework_id": "Movy_Concolic",
        "target_slug": "scallop", "module_fn": "pool::liquidate",
        "defect_class": "oracle_lag", "reward_class": "CLASS2_COVERAGE",
        "observed_delta": 1.0, "source_sha256": "d" * 64, "observed_at_ms": 5_500,
    }
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        feedback = control.apply_observation_feedback(con, [observation])
    finally:
        con.close()
    assert feedback["controls_reordered"] == 1
    assert feedback["feedback_receipts"] == 1
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT privilege_fns_csv,updated_at_ms FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone() == ("pool::liquidate,pool::swap", 1_000)
        assert con.execute(
            "SELECT assignment_digest <> '' FROM ipc_movy_control_feedback_provenance"
        ).fetchone()[0] == 1
    finally:
        con.close()

    # An older assignment application is skipped independently; legitimate
    # feedback is not rolled back and no batch-wide conflict is raised.
    stale = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=4_000)
    assert stale["status"] == "STALE_APPLICATION"
    assert stale["stale_applications"] == 1
    assert stale["control_rows_written"] == 0

    reapplied = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)
    assert reapplied["status"] == "EFFECT_APPLIED", reapplied
    assert reapplied["feedback_reapplications"] == 1
    assert reapplied["selector_changes"] == 1
    assert _count(bus, "ipc_movy_control_assignment_provenance") == 1
    replay = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=7_000)
    assert replay["status"] == "REPLAYED"

    # Reorder once more, then tamper with a non-selector field. The receipt
    # must not whitelist this row; the write and its timestamp stay untouched.
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        control.apply_observation_feedback(con, [{**observation, "run_id": "feedback-liquidate-2", "observed_at_ms": 8_000}])
        con.execute("UPDATE ipc_movy_control SET pyth_feed_count=99 WHERE target_name='scallop'")
        tampered = con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone()
    finally:
        con.close()
    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=9_000)
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone() == tampered
    finally:
        con.close()

    # Restore only the fixture's non-selector field, then change the source
    # timestamp. Even a matching selector receipt cannot authorize that row.
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "UPDATE ipc_movy_control SET pyth_feed_count=0,updated_at_ms=999 WHERE target_name='scallop'"
        )
        con.commit()
        timestamp_tampered = con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone()
    finally:
        con.close()
    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=10_000)
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute("SELECT * FROM ipc_movy_control WHERE target_name='scallop'").fetchone() == timestamp_tampered
    finally:
        con.close()

def _assert_ersin5_assignment_effect_uses_bus_when_json_already_desired(
    tmp_path: Path, bus_state: str,
) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    legacy = _legacy_control(ipc)
    legacy["privilege_functions"] = ["pool::swap", "pool::liquidate"]
    legacy["include_functions"] = ["pool::swap", "pool::liquidate"]
    (ipc / "movy_control_scallop.json").write_text(json.dumps(legacy), encoding="utf-8")
    if bus_state == "stale":
        documents, _ = control.build_assignment_control_documents(
            ipc, read_cross_node_bus(bus, generation=GENERATION, package_digest=PACKAGE)["assignments"],
            cross_node.canonical_leontief_rows(canonical), GENERATION, PACKAGE, now_ms=1_000,
        )
        con = sqlite3.connect(str(bus), isolation_level=None)
        try:
            control._configure_rw(con)
            control.publish_control_documents(con, documents)
            con.execute(
                "UPDATE ipc_movy_control SET privilege_fns_csv=?,include_functions_csv=? WHERE target_name='scallop'",
                ("pool::liquidate,pool::swap", "pool::liquidate,pool::swap"),
            )
        finally:
            con.close()
    result = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=2_000)
    assert result["status"] == "EFFECT_APPLIED", result
    assert result["selector_changes"] == 1
    assert result["reader_effect"] is True
    assert result["control_rows_inserted"] == int(bus_state == "missing")
    assert result["readback"]["scallop"]["privilege_functions"] == ["pool::swap", "pool::liquidate"]


def test_ersin5_assignment_initialpublish_when_json_already_desired(tmp_path: Path) -> None:
    _assert_ersin5_assignment_effect_uses_bus_when_json_already_desired(tmp_path, "missing")


def test_ersin5_assignment_reorders_stale_bus_when_json_already_desired(tmp_path: Path) -> None:
    _assert_ersin5_assignment_effect_uses_bus_when_json_already_desired(tmp_path, "stale")


def test_ersin5_assignment_reader_requests_only_assignments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    _bus(ipc / "shadow_ipc_bus.sqlite3")
    captured: dict[str, object] = {}

    def reader(path: Path, **kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"assignments": []}

    monkeypatch.setattr(cross_node, "read_cross_node_bus", reader)
    result = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=1_000)
    assert result["status"] == "NO_ASSIGNMENTS"
    assert captured["lane_allowlist"] == ("assignments",)


def test_ersin5_stale_plan_is_rejected_under_writer_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes_a = tmp_path / "lanes-a"
    export_evidence_lanes(
        source, lanes_a, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes_a, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    _legacy_control(ipc)
    con = sqlite3.connect(str(bus))
    try:
        plan_a_ids = {row[0] for row in con.execute(
            "SELECT assignment_id FROM cross_node_leontief_assignments"
        )}
    finally:
        con.close()

    # Build a real same-generation Plan B (write_seq=2) but apply it only
    # after the assignment read and document construction have captured Plan A.
    write_leontief_ucb1_generation_bus(
        source, status="SUCCESS", reward_policy="zero", gamma=0.95,
        exploration_reserve_ratio=0.15, checkpoint_seq=CP,
        primal_rel_l1=0.0, primal_rel_linf=0.0, adjoint_rel_l1=0.0,
        adjoint_rel_linf=0.0, receipts_verified=1, effect_sequences_differ=1,
        effect_improved_boosted_targets=1, effect_boosted_target_count=2,
        effect_mean_boosted_rank_delta=1.0, effect_exploitation_selections=2,
        effect_distinct_exploitation_targets=2, source_priors_sha256="b" * 64,
        source_edges_sha256="c" * 64,
        assignments=[
            {"rank": 1, "step": 1, "target_key": "Scallop::pool::liquidate", "is_exploration": 0, "channel": "exploitation"},
            {"rank": 2, "step": 2, "target_key": "Scallop::pool::swap", "is_exploration": 0, "channel": "exploitation"},
        ],
        receipts=[{"reader_id": "vm2-reader", "total_steps": 2, "exploration_pulls": 0, "verified": 1}],
        generation_id=SNAPSHOT,
    )
    lanes_b = tmp_path / "lanes-b"
    export_evidence_lanes(
        source, lanes_b, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    original_build = control.build_assignment_control_documents

    def build_then_apply_plan_b(*args: object, **kwargs: object) -> object:
        documents, skipped = original_build(*args, **kwargs)
        assert import_evidence_lanes(
            lanes_b, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
        )["status"] == "IMPORTED"
        return documents, skipped

    monkeypatch.setattr(control, "build_assignment_control_documents", build_then_apply_plan_b)
    stale = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert stale["status"] == "STALE_PLAN", stale
    assert stale["stale_plan"] is True
    assert stale["control_rows_written"] == 0
    assert stale["skipped_targets"] == ["scallop"]
    assert _count(bus, "ipc_movy_control") == 0
    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT source_write_seq FROM cross_node_assignment_plan_state"
        ).fetchone()[0] == 2
        assert {row[0] for row in con.execute(
            "SELECT assignment_id FROM cross_node_leontief_assignments"
        )} != plan_a_ids
    finally:
        con.close()

    # A fresh run reads Plan B and may publish it; the stale Plan A never did.
    monkeypatch.setattr(control, "build_assignment_control_documents", original_build)
    applied_b = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)
    assert applied_b["status"] == "EFFECT_APPLIED", applied_b
    assert applied_b["readback"]["scallop"]["privilege_functions"] == [
        "pool::liquidate", "pool::swap",
    ]


def test_ersin5_equal_selectors_still_update_all_control_fields(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    legacy = _legacy_control(ipc)
    legacy["privilege_functions"] = ["pool::swap", "pool::liquidate"]
    legacy["include_functions"] = ["pool::swap", "pool::liquidate"]
    (ipc / "movy_control_scallop.json").write_text(json.dumps(legacy), encoding="utf-8")
    documents, _ = control.build_assignment_control_documents(
        ipc, read_cross_node_bus(bus, generation=GENERATION, package_digest=PACKAGE)["assignments"],
        cross_node.canonical_leontief_rows(canonical), GENERATION, PACKAGE, now_ms=1_000,
    )
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        control.publish_control_documents(con, documents)
        con.execute(
            """UPDATE ipc_movy_control
               SET checkpoint=?,package_digest=?,pyth_feed_count=?,mutation_policy_bcs=?,updated_at_ms=?
               WHERE target_name='scallop'""",
            (CP - 1, OTHER_PACKAGE, 99, b"\x00", 999),
        )
    finally:
        con.close()
    result = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=2_000)
    assert result["control_rows_updated"] == 1
    assert result["selector_changes"] == 0
    assert result["reader_effect"] is False
    row = result["readback"]["scallop"]
    assert row["checkpoint"] == CP and row["package_digest"] == PACKAGE
    assert row["pyth_feed_count"] == 0 and row["mutation_policy_bcs"] is None
    assert row["updated_at_ms"] == 1_000


def test_ersin5_stale_target_readback_uses_current_binding(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical")
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    _generation_with_assignments(source)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    _legacy_control(ipc)
    con = sqlite3.connect(str(bus), isolation_level=None)
    try:
        control._configure_rw(con)
        control.publish_control_documents(con, control.load_control_documents(ipc))
        con.execute(
            "UPDATE ipc_movy_control SET package_digest=?,checkpoint=?,updated_at_ms=? WHERE target_name='scallop'",
            (OTHER_PACKAGE, CP + 1, 2_000),
        )
    finally:
        con.close()
    result = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)
    assert result["status"] == "STALE_APPLICATION", result
    assert result["skipped_targets"] == ["scallop"]
    assert result["control_rows_written"] == 0
    assert result["readback"]["scallop"]["package_digest"] == OTHER_PACKAGE
    assert result["readback"]["scallop"]["checkpoint"] == CP + 1


def test_ersin5_feedback_chain_reapplies_after_multiple_transitions(tmp_path: Path) -> None:
    canonical = _canonical(tmp_path / "canonical", functions=("liquidate", "swap", "mint"))
    ipc = tmp_path / "ipc"
    bus = _bus(ipc / "shadow_ipc_bus.sqlite3")
    source = _bus(tmp_path / "source.sqlite3")
    keys = ["Scallop::pool::liquidate", "Scallop::pool::swap", "Scallop::pool::mint"]
    _generation_with_assignments(source, target_keys=keys)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, GENERATION, source_generation=GENERATION,
        package_digest=PACKAGE, lane_allowlist=("assignments",), require_bound=True,
    )
    assert import_evidence_lanes(
        lanes, bus, GENERATION, PACKAGE, lane_allowlist=("assignments",),
    )["status"] == "IMPORTED"
    legacy = _legacy_control(ipc)
    legacy["privilege_functions"] = ["pool::swap", "pool::liquidate", "pool::mint"]
    legacy["include_functions"] = list(legacy["privilege_functions"])
    (ipc / "movy_control_scallop.json").write_text(json.dumps(legacy), encoding="utf-8")
    assert control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=5_000)["status"] == "EFFECT_APPLIED"

    def feedback(module_fn: str, run_id: str, observed_at_ms: int) -> None:
        observation = {
            "run_id": run_id, "framework_id": "Movy_Concolic", "target_slug": "scallop",
            "module_fn": module_fn, "defect_class": "oracle_lag", "reward_class": "CLASS2_COVERAGE",
            "observed_delta": 1.0, "source_sha256": "e" * 64, "observed_at_ms": observed_at_ms,
        }
        con = sqlite3.connect(str(bus), isolation_level=None)
        try:
            control._configure_rw(con)
            assert control.apply_observation_feedback(con, [observation])["controls_reordered"] == 1
        finally:
            con.close()

    feedback("pool::swap", "feedback-b", 5_500)  # [b,a,c]
    feedback("pool::mint", "feedback-c", 5_600)   # [c,b,a]
    assert _count(bus, "ipc_movy_control_feedback_provenance") == 2
    result = control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)
    assert result["status"] == "EFFECT_APPLIED", result
    assert result["feedback_reapplications"] == 1
    assert result["readback"]["scallop"]["privilege_functions"] == [
        "pool::liquidate", "pool::swap", "pool::mint",
    ]


def test_ersin5_productive_units_have_exact_callers_paths_and_no_activation() -> None:
    root = REPO_ROOT / "scripts" / "monitoring" / "systemd"
    vm1 = (root / "shadow-vm1-cross-node-evidence-transport.service").read_text(encoding="utf-8")
    vm2 = (root / "shadow-vm2-cross-node-evidence-transport.service").read_text(encoding="utf-8")
    bridge = (root / "shadow-vm1-cross-node-control-bridge.service").read_text(encoding="utf-8")
    assert "sync_jetson_leontief_cross_node.py --production-evidence-transport vm1" in vm1
    assert "sync_jetson_leontief_cross_node.py --production-evidence-transport vm2" in vm2
    assert "azureuser@10.40.1.4" in vm1 and "azureuser@10.41.1.4" in vm2
    identity = "SHADOW_AZURE_SSH_KEY=/home/azureuser/.ssh/shadow_cross_node_ed25519"
    assert identity in vm1 and identity in vm2
    assert "shadow_control_channel_bridge.py --drain-observation-events" in vm2
    assert "--observation-memory-dir /srv/shadow/prod/data/memory" in vm2
    assert "shadow_control_channel_bridge.py --assignment-control" in bridge
    assert "--require-production-role vm1" in bridge
    for text in (vm1, vm2, bridge):
        assert "/srv/shadow/prod/repo" in text
        assert "/srv/shadow/prod/ipc" in text
        assert "57.162.26.130" not in text and "135.222.208.253" not in text
        assert "20.84.49.17" not in text and "20.7.147.218" not in text
        assert "systemctl enable" not in text and "systemctl start" not in text
    for name in (
        "shadow-vm1-cross-node-evidence-transport.timer",
        "shadow-vm2-cross-node-evidence-transport.timer",
        "shadow-vm1-cross-node-control-bridge.timer",
    ):
        timer = (root / name).read_text(encoding="utf-8")
        assert "Persistent=false" in timer and "WantedBy=timers.target" in timer


def test_vm2_observation_drain_uses_existing_bounded_graph_caller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    from edge_memory import sync_unified_multi_graph as graph

    called = {}

    def drain(bus, memory, *, ipc_dir, limit):
        called.update({"bus": bus, "memory": memory, "ipc_dir": ipc_dir, "limit": limit})
        return {"ok": True, "status": "DRAINED", "processed": 1}

    monkeypatch.setattr(graph, "process_pending_framework_observation_events", drain)
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    rc = control.main([
        "--drain-observation-events", "--ipc-dir", str(ipc),
        "--observation-memory-dir", str(memory),
    ])
    assert rc == 0
    assert called == {"bus": ipc / "shadow_ipc_bus.sqlite3", "memory": memory, "ipc_dir": ipc, "limit": 32}
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "OBSERVATION_EVENTS_DRAINED"
    assert receipt["drain"]["processed"] == 1 and receipt["full_loop_accepted"] is False
