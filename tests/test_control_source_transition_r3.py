"""CR-CONTROL-SOURCE-R3: source-transition receipt contract tests.

CodeRabbit finding (round 3): 'run_once' publishes a strictly newer source
generation S2 into 'ipc_movy_control' while the assignment provenance still
records the S1 control hash; re-applying the SAME plan on that published S2
source was rejected as 'REPLAY_CONFLICT' although the S1 -> S2 switch is
the bridge's own legitimate source publish.  The fix records a verifiable
source-transition receipt for exactly that publish and accepts the same plan
re-application only on exactly the published source generation; every other
state keeps the strict REPLAY_CONFLICT.

Scope (task CR-CONTROL-SOURCE-R3): scripts/ops/shadow_control_channel_bridge.py
plus this new suite.  Only tmp_path SQLite/Arrow fixtures are used; real
bridge code and SQL run, never a mock writer, service, network or project DB.
E1 only; no E2/E3 claim (e2_evidence=UNCHECKED, e3_count=0,
full_loop_accepted=false); F-27/F-28: zero resets/deletes.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from research.quality_atlas.release_learning import (
    LEONTIEF_UCB1_BUS_DDL,
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from scripts.ops.sync_jetson_leontief_cross_node import (
    export_evidence_lanes,
    import_evidence_lanes,
)
from scripts.ops import shadow_control_channel_bridge as control

REPO_ROOT = Path(__file__).resolve().parents[1]
CP = 341_905_794
PACKAGE = "0x" + "1" * 64
SNAPSHOT = hashlib.sha256(b"cr-control-source-r3").hexdigest()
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


def _canonical(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    rows = []
    for function in ("liquidate", "swap"):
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
            "checkpoint_seq": CP,
            "generation_id": GENERATION["generation_id"],
            "imported_at": "2026-12-31T00:00:00+00:00",
            "imported_at_unix": 1_800_000_000,
        })
    path = root / "canonical_vm_leontief_atlas_priors.arrow"
    write_canonical_leontief_sbf_and_arrow(
        rows, arrow_path=path, sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=CP, snapshot_sha256=SNAPSHOT,
        generation_id=GENERATION["generation_id"],
        imported_at="2026-12-31T00:00:00+00:00",
    )
    return path


def _generation_with_assignments(bus: Path) -> None:
    keys = ["Scallop::pool::swap", "Scallop::pool::liquidate"]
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


def _control_document(
    ipc: Path, *, updated_at_ms: int, freshness: int = 0,
    feed_ids: list[str] | None = None, privilege: list[str] | None = None,
) -> dict:
    ipc.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": "scallop",
        "package_digest": PACKAGE,
        "checkpoint": CP,
        "privilege_functions": privilege if privilege is not None else ["pool::liquidate", "pool::swap"],
        "include_modules": ["pool"],
        "include_functions": privilege if privilege is not None else ["pool::liquidate", "pool::swap"],
        "pyth_feed_status": "UNAVAILABLE",
        "pyth_freshness_epoch_ms": freshness,
        "pyth_vaa_verified": False,
        "pyth_feed_ids": feed_ids or [],
        "updated_at_ms": updated_at_ms,
    }
    (ipc / "movy_control_scallop.json").write_text(json.dumps(document), encoding="utf-8")
    return document


def _applied_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Import one plan and apply it once on source generation S1."""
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
    _control_document(ipc, updated_at_ms=1_000)
    applied = control.run_assignment_control_once(
        ipc, canonical_export=canonical, now_ms=5_000,
    )
    assert applied["status"] == "EFFECT_APPLIED", applied
    return canonical, ipc, bus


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


def _full_row(bus: Path) -> tuple:
    con = sqlite3.connect(str(bus))
    try:
        return con.execute(
            """SELECT target_name, checkpoint, package_digest, privilege_fns_csv,
                      include_modules_csv, include_functions_csv, pyth_status,
                      pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,
                      mutation_policy_bcs, updated_at_ms
               FROM ipc_movy_control WHERE target_name='scallop'"""
        ).fetchone()
    finally:
        con.close()


def _provenance(bus: Path) -> tuple:
    con = sqlite3.connect(str(bus))
    try:
        return con.execute(
            "SELECT control_sha256, updated_at_ms FROM"
            " ipc_movy_control_assignment_provenance WHERE target_name='scallop'"
        ).fetchone()
    finally:
        con.close()


def _receipt(bus: Path) -> tuple:
    con = sqlite3.connect(str(bus))
    try:
        return con.execute(
            """SELECT from_control_sha256, to_control_sha256, from_selectors_json,
                      to_selectors_json, from_updated_at_ms, to_updated_at_ms,
                      transition_id
               FROM ipc_movy_control_source_transition_provenance
               WHERE target_name='scallop'"""
        ).fetchone()
    finally:
        con.close()


def _publish_s2(ipc: Path) -> dict:
    """The legitimate S1 -> S2 source switch published by run_once."""
    _control_document(ipc, updated_at_ms=2_000, freshness=500, feed_ids=["feed-1"])
    return control.run_once(ipc)


# ---------------------------------------------------------------------------
# POSITIVE (the R3 finding): the same plan re-applies on the published S2.
# ---------------------------------------------------------------------------
def test_r3_published_source_switch_same_plan_reapplies_via_receipt(
    tmp_path: Path,
) -> None:
    canonical, ipc, bus = _applied_fixture(tmp_path)

    # Premise of the finding: the provenance records the S1 assignment state.
    s1_row = _full_row(bus)
    saved = _provenance(bus)
    assert saved[0] == control._control_sha256(control._control_material_from_row(s1_row))

    published = _publish_s2(ipc)
    assert published["status"] == "PUBLISHED"
    assert published["control_rows_written"] == 1
    assert published["database_resets"] == 0
    assert published["e3_count"] == 0
    assert published["full_loop_accepted"] is False

    # run_once published S2 while the assignment provenance stayed at S1.
    s2_row = _full_row(bus)
    assert control._control_sha256(control._control_material_from_row(s2_row)) != saved[0]
    assert _provenance(bus) == saved

    # The verifiable receipt pins both exact row states and is hash-bound.
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 1
    receipt = _receipt(bus)
    assert receipt[0] == saved[0]
    assert receipt[1] == control._control_sha256(control._control_material_from_row(s2_row))
    assert receipt[2] == json.dumps([s1_row[3], s1_row[4], s1_row[5]], separators=(",", ":"))
    assert receipt[3] == json.dumps([s2_row[3], s2_row[4], s2_row[5]], separators=(",", ":"))
    assert (receipt[4], receipt[5]) == (1_000, 2_000)
    material = {
        "target": "scallop",
        "from_control_sha256": receipt[0],
        "to_control_sha256": receipt[1],
        "from_selectors": [s1_row[3], s1_row[4], s1_row[5]],
        "to_selectors": [s2_row[3], s2_row[4], s2_row[5]],
        "from_updated_at_ms": receipt[4],
        "to_updated_at_ms": receipt[5],
    }
    assert receipt[6] == hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    # POSITIVE: the SAME plan re-applies on exactly the published S2 source.
    reapplied = control.run_assignment_control_once(
        ipc, canonical_export=canonical, now_ms=6_000,
    )
    assert reapplied["status"] == "EFFECT_APPLIED", reapplied
    assert reapplied["source_transition_reapplications"] == 1
    assert reapplied["feedback_reapplications"] == 0
    assert reapplied["selector_changes"] == 1
    assert reapplied["control_rows_inserted"] == 0
    assert reapplied["control_rows_updated"] == 1
    assert reapplied["E2"] == 0 and reapplied["E3"] == 0
    assert reapplied["e2_evidence"] == "UNCHECKED"
    assert reapplied["e3_count"] == 0
    assert reapplied["full_loop_accepted"] is False
    readback = reapplied["readback"]["scallop"]
    assert readback["pyth_freshness_ms"] == 500
    assert readback["pyth_feed_count"] == 1
    assert readback["updated_at_ms"] == 2_000
    assert readback["privilege_functions"] == ["pool::swap", "pool::liquidate"]
    assert readback["include_functions"] == ["pool::swap", "pool::liquidate"]

    # The provenance row was updated in place to the S2 assignment state.
    final_row = _full_row(bus)
    updated = _provenance(bus)
    assert _count(bus, "ipc_movy_control_assignment_provenance") == 1
    assert updated[0] == control._control_sha256(control._control_material_from_row(final_row))
    assert updated[1] == 6_000

    # A byte-identical replay of the same plan stays a duplicate.
    replay = control.run_assignment_control_once(
        ipc, canonical_export=canonical, now_ms=7_000,
    )
    assert replay["status"] == "REPLAYED"
    assert replay["duplicates"] == 1
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 1


# ---------------------------------------------------------------------------
# NEGATIVE: every unexplained bus state after the publish stays strict.
# ---------------------------------------------------------------------------
def test_r3_non_selector_tamper_after_publish_stays_replay_conflict(
    tmp_path: Path,
) -> None:
    canonical, ipc, bus = _applied_fixture(tmp_path)
    _publish_s2(ipc)
    con = sqlite3.connect(str(bus))
    try:
        con.execute("UPDATE ipc_movy_control SET pyth_feed_count=99 WHERE target_name='scallop'")
        con.commit()
        tampered = con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()
    finally:
        con.close()

    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)

    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone() == tampered
    finally:
        con.close()
    assert _count(bus, "ipc_movy_control_assignment_provenance") == 1
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 1


def test_r3_selector_tamper_after_publish_stays_replay_conflict(
    tmp_path: Path,
) -> None:
    canonical, ipc, bus = _applied_fixture(tmp_path)
    _publish_s2(ipc)
    # Even a "correct-looking" selector state written without a receipt is
    # unexplainable; the receipt is the only accepted explanation.
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "UPDATE ipc_movy_control SET privilege_fns_csv=?,include_functions_csv=?"
            " WHERE target_name='scallop'",
            ("pool::swap,pool::liquidate", "pool::swap,pool::liquidate"),
        )
        con.commit()
        tampered = con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()
    finally:
        con.close()

    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)

    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone() == tampered
    finally:
        con.close()


def test_r3_timestamp_tamper_after_publish_stays_replay_conflict(
    tmp_path: Path,
) -> None:
    canonical, ipc, bus = _applied_fixture(tmp_path)
    _publish_s2(ipc)
    con = sqlite3.connect(str(bus))
    try:
        # SQL numeric literals do not accept Python-style underscores.
        con.execute(
            "UPDATE ipc_movy_control SET updated_at_ms=1999 WHERE target_name='scallop'"
        )
        con.commit()
        tampered = con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone()
    finally:
        con.close()

    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)

    con = sqlite3.connect(str(bus))
    try:
        assert con.execute(
            "SELECT * FROM ipc_movy_control WHERE target_name='scallop'"
        ).fetchone() == tampered
    finally:
        con.close()


def test_r3_unpublished_or_older_source_stays_replay_conflict(
    tmp_path: Path,
) -> None:
    canonical, ipc, bus = _applied_fixture(tmp_path)
    _publish_s2(ipc)
    baseline = _full_row(bus)

    # A NEWER source document the bus never published cannot bypass the
    # publish: the plan may only re-apply on a published generation.
    _control_document(ipc, updated_at_ms=3_000, freshness=900, feed_ids=["feed-3"])
    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_000)
    assert _full_row(bus) == baseline

    # An OLDER source generation is equally unexplainable.
    _control_document(ipc, updated_at_ms=500)
    with pytest.raises(ValueError, match="REPLAY_CONFLICT"):
        control.run_assignment_control_once(ipc, canonical_export=canonical, now_ms=6_500)
    assert _full_row(bus) == baseline


# ---------------------------------------------------------------------------
# Receipt writer bounds: receipts are minted only for real overwrites.
# ---------------------------------------------------------------------------
def test_r3_receipt_only_minted_for_real_newer_source_overwrites(
    tmp_path: Path,
) -> None:
    _unused, ipc, bus = _applied_fixture(tmp_path)

    # Same source generation again: no overwrite, no receipt.
    same = control.run_once(ipc)
    assert same["control_rows_written"] == 0
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 0

    # Older source: fenced by the upsert guard, no receipt.
    _control_document(ipc, updated_at_ms=500)
    older = control.run_once(ipc)
    assert older["control_rows_written"] == 0
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 0

    # Newer source: exactly one overwrite and one idempotent receipt.
    _control_document(ipc, updated_at_ms=2_000, freshness=500, feed_ids=["feed-1"])
    newer = control.run_once(ipc)
    assert newer["control_rows_written"] == 1
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 1
    repeat = control.run_once(ipc)
    assert repeat["control_rows_written"] == 0
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 1


# ---------------------------------------------------------------------------
# POSITIVE chain: recorded feedback may precede the source publish.
# ---------------------------------------------------------------------------
def test_r3_receipt_chain_survives_feedback_before_publish(
    tmp_path: Path,
) -> None:
    canonical, ipc, bus = _applied_fixture(tmp_path)
    observation = {
        "run_id": "r3-feedback-1", "framework_id": "Movy_Concolic",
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
    assert _count(bus, "ipc_movy_control_feedback_provenance") == 1

    published = _publish_s2(ipc)
    assert published["control_rows_written"] == 1
    assert _count(bus, "ipc_movy_control_source_transition_provenance") == 1

    # The receipt's from-state is the feedback after-state; the chain
    # assignment -> feedback -> source publish -> current row is provable.
    reapplied = control.run_assignment_control_once(
        ipc, canonical_export=canonical, now_ms=6_000,
    )
    assert reapplied["status"] == "EFFECT_APPLIED", reapplied
    assert reapplied["source_transition_reapplications"] == 1
    assert reapplied["feedback_reapplications"] == 0
    assert reapplied["readback"]["scallop"]["privilege_functions"] == [
        "pool::swap", "pool::liquidate",
    ]


# ---------------------------------------------------------------------------
# Exact CLI exit codes: publish 0, legitimate re-application 0, conflict 1.
# ---------------------------------------------------------------------------
def test_r3_cli_exit_codes_publish_reapply_and_conflict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    canonical, ipc, bus = _applied_fixture(tmp_path)

    # run_once publishes S2: exit 0.
    _control_document(ipc, updated_at_ms=2_000, freshness=500, feed_ids=["feed-1"])
    assert control.main(["--ipc-dir", str(ipc), "--once"]) == 0
    published = json.loads(capsys.readouterr().out)
    assert published["status"] == "PUBLISHED"
    assert published["control_rows_written"] == 1

    # The legitimate same-plan re-application: exit 0.
    assert control.main([
        "--ipc-dir", str(ipc), "--assignment-control",
        "--canonical-export", str(canonical),
    ]) == 0
    reapplied = json.loads(capsys.readouterr().out)
    assert reapplied["status"] == "EFFECT_APPLIED"
    assert reapplied["source_transition_reapplications"] == 1
    assert reapplied["e3_count"] == 0
    assert reapplied["full_loop_accepted"] is False

    # Tampered bus state: strict REPLAY_CONFLICT, exit exactly 1.
    con = sqlite3.connect(str(bus))
    try:
        con.execute("UPDATE ipc_movy_control SET pyth_feed_count=99 WHERE target_name='scallop'")
        con.commit()
    finally:
        con.close()
    assert control.main([
        "--ipc-dir", str(ipc), "--assignment-control",
        "--canonical-export", str(canonical),
    ]) == 1
    error = json.loads(capsys.readouterr().out)
    assert error["status"] == "ERROR"
    assert error["error_type"] == "ValueError"
    assert error["error"].startswith(
        "REPLAY_CONFLICT: assignment control replay for scallop"
    )
    assert error["e3_count"] == 0
    assert error["full_loop_accepted"] is False
