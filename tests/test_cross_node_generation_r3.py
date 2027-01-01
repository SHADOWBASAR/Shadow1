"""CR-CROSSNODE-R3: paginated/ack-bound delivery + fail-closed generation
revocation/expiry for the Jetson/Leontief cross-node bridge.

E1 OFFLINE UNIT/CONTRACT ONLY: every store is an isolated tmp_path canary;
no production store is touched (F-28); no row is ever deleted (revocation
is additive registry state); e2 = 0, e3 = 0, full_loop_accepted = False.

Covered CodeRabbit findings (verified against the current code):
  (1) evidence-lane delivery: bounded, continuation-carrying PAGES with an
      ack ledger (a plain LIMIT window would permanently drop additive
      observations); a partial delivery stays PENDING_PAGES fail-closed.
      Includes the sidecar-provenance re-export round trip (legacy target
      schemas keep the package binding via cross_node_evidence_provenance).
  (2) imported generations do not stay effective after an ERROR or a newer
      confirmed generation: revocation closes the reader and the importer
      (GENERATION_REVOKED_SKIPPED / STALE_GENERATION_SKIPPED), a TTL closes
      unconfirmed heartbeats (GENERATION_EXPIRED), and the canary runner
      revokes after writer errors and binds success to the writer's own
      generation (no stale-run effect attribution).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from research.quality_atlas.release_learning import (  # noqa: E402
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from scripts.ops import sync_jetson_leontief_cross_node as sync  # noqa: E402
from scripts.ops.run_jetson_cuda_leontief_worker import (  # noqa: E402
    read_canonical_leontief_generation,
)
from scripts.ops.sync_jetson_leontief_cross_node import (  # noqa: E402
    _cross_node_generation_expired,
    _lane_digest,
    _validate_evidence_page_size,
    evidence_delivery_status,
    export_evidence_lanes,
    import_evidence_lanes,
    read_cross_node_bus,
    revoke_evidence_generation,
    run_generation_bound_ucb_effect,
    sha256_file,
)

CP = 341_905_794
PACKAGE = "0x" + "1" * 64
EVIDENCE_PACKAGE = "0x" + "2" * 64
SNAPSHOT_E1 = hashlib.sha256(b"r3-evidence-generation-1").hexdigest()
SNAPSHOT_E2 = hashlib.sha256(b"r3-evidence-generation-2").hexdigest()
EVIDENCE_GENERATION = {
    "generation_id": compute_leontief_generation_id(SNAPSHOT_E1, CP),
    "snapshot_sha256": SNAPSHOT_E1,
    "checkpoint_seq": CP,
}
EVIDENCE_GENERATION_NEXT = {
    "generation_id": compute_leontief_generation_id(SNAPSHOT_E2, CP + 1),
    "snapshot_sha256": SNAPSHOT_E2,
    "checkpoint_seq": CP + 1,
}
SNAPSHOT = hashlib.sha256(b"cross-node-canonical-r3").hexdigest()


def _schema() -> str:
    text = (REPO_ROOT / "schemas" / "sqlite_ipc_bus_8tables.sql").read_text(encoding="utf-8")
    return text.split("-- ============================================================================\n", 2)[-1]


def _bus(path: Path, *, package_column: bool = False) -> Path:
    con = sqlite3.connect(str(path))
    try:
        con.executescript(_schema())
        if package_column:
            con.execute("ALTER TABLE ipc_closed_loop_receipts ADD COLUMN package_digest TEXT")
        con.commit()
    finally:
        con.close()
    return path


def _runs(count: int, prefix: str = "run-r3") -> list[str]:
    return [f"{prefix}-{index:03d}" for index in range(1, count + 1)]


def _source(path: Path, *, runs: int = 5, generation: dict | None = None,
            package: str = EVIDENCE_PACKAGE, snapshot: str | None = None,
            run_prefix: str = "run-r3") -> Path:
    """A VM1-style source bus: native package column plus bound receipts."""
    gen = generation or EVIDENCE_GENERATION
    snap = snapshot or (gen["snapshot_sha256"])
    _bus(path, package_column=True)
    con = sqlite3.connect(str(path))
    try:
        for run_id in _runs(runs, run_prefix):
            con.execute(
                "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
                (run_id, "Z3_cvc5_SMT", "cetus_clmm", "pool::swap", "oracle_lag",
                 "UNPROVEN", 0.0, "a" * 64, 1000),
            )
            con.execute(
                "INSERT INTO ipc_closed_loop_receipts (run_id,target,invariant_id,leontief_prior,"
                "ucb_arm,verifier_family,verdict,patched_control,next_decision,payload_sha256,"
                "recorded_at_ms,generation_id,snapshot_sha256,checkpoint_seq,package_digest)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, "Cetus::pool::swap", "PROP-1", 0.1, "Z3_cvc5_SMT",
                 "SMT_QF_BV256_Z3_CVC5", "UNPROVEN", "NOT_RUN", "CONTINUE",
                 hashlib.sha256(run_id.encode("utf-8")).hexdigest(), 1000,
                 gen["generation_id"], snap, gen["checkpoint_seq"], package),
            )
        con.commit()
    finally:
        con.close()
    return path


def _count(bus: Path, table: str) -> int:
    con = sqlite3.connect(str(bus))
    try:
        return int(con.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    finally:
        con.close()


# ---------------------------------------------------------------------------
# finding 1: paginated, ack-bound delivery (no additive observation dropped)
# ---------------------------------------------------------------------------
def test_paged_export_covers_every_additive_row_and_is_idempotent(tmp_path: Path) -> None:
    source = _source(tmp_path / "vm1.sqlite3", runs=5)
    out = tmp_path / "lanes"

    first = export_evidence_lanes(source, out, EVIDENCE_GENERATION,
                                  package_digest=EVIDENCE_PACKAGE, page_size=2)
    obs = first["lanes"]["observations"]
    assert obs["status"] == "EXPORTED"
    assert obs["page_count"] == 3 and obs["row_count"] == 5
    page_files = [str(entry["file"]) for entry in obs["pages"]]
    assert len(page_files) == 3
    covered: list[str] = []
    for page_index, fname in enumerate(page_files, start=1):
        payload = json.loads((out / fname).read_text(encoding="utf-8"))
        paging = payload["paging"]
        assert paging["page_size"] == 2 and paging["page_count"] == 3
        assert paging["page_index"] == page_index
        assert paging["complete"] is (page_index == 3)
        assert payload["row_count"] == len(payload["rows"])
        covered.extend(str(row["run_id"]) for row in payload["rows"])
    # every additive row is covered exactly once -- the anti-LIMIT contract
    assert sorted(covered) == sorted(_runs(5))
    assert len(set(covered)) == 5
    # the receipt lane keeps its native binding on every page
    receipt_files = [str(entry["file"]) for entry in first["lanes"]["effect_receipts"]["pages"]]
    receipt_payload = json.loads((out / receipt_files[0]).read_text(encoding="utf-8"))
    assert receipt_payload["rows"][0]["package_digest"] == EVIDENCE_PACKAGE

    # idempotent re-export: UNCHANGED, byte-identical, no new file
    before = sorted(p.name for p in out.glob("evidence_*.json"))
    second = export_evidence_lanes(source, out, EVIDENCE_GENERATION,
                                   package_digest=EVIDENCE_PACKAGE, page_size=2)
    assert second["lanes"]["observations"]["status"] == "UNCHANGED"
    assert sorted(p.name for p in out.glob("evidence_*.json")) == before

    # additive observations extend the page set; old pages stay untouched
    con = sqlite3.connect(str(source))
    try:
        for run_id in ("run-r3-006", "run-r3-007"):
            con.execute(
                "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
                (run_id, "Z3_cvc5_SMT", "cetus_clmm", "pool::swap", "oracle_lag",
                 "UNPROVEN", 0.0, "b" * 64, 2000),
            )
            con.execute(
                "INSERT INTO ipc_closed_loop_receipts (run_id,target,invariant_id,leontief_prior,"
                "ucb_arm,verifier_family,verdict,patched_control,next_decision,payload_sha256,"
                "recorded_at_ms,generation_id,snapshot_sha256,checkpoint_seq,package_digest)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, "Cetus::pool::swap", "PROP-1", 0.1, "Z3_cvc5_SMT",
                 "SMT_QF_BV256_Z3_CVC5", "UNPROVEN", "NOT_RUN", "CONTINUE",
                 hashlib.sha256(run_id.encode("utf-8")).hexdigest(), 2000,
                 EVIDENCE_GENERATION["generation_id"], SNAPSHOT_E1, CP, EVIDENCE_PACKAGE),
            )
        con.commit()
    finally:
        con.close()
    old_files = {p.name: p.read_bytes() for p in out.glob("evidence_*.json")}
    third = export_evidence_lanes(source, out, EVIDENCE_GENERATION,
                                  package_digest=EVIDENCE_PACKAGE, page_size=2)
    grown = third["lanes"]["observations"]
    assert grown["page_count"] == 4 and grown["row_count"] == 7
    grown_files = [str(entry["file"]) for entry in grown["pages"]]
    assert len(grown_files) == 4
    covered7: list[str] = []
    for fname in grown_files:
        covered7.extend(
            str(row["run_id"])
            for row in json.loads((out / fname).read_text(encoding="utf-8"))["rows"]
        )
    assert sorted(covered7) == sorted(_runs(5) + ["run-r3-006", "run-r3-007"])
    for name, blob in old_files.items():
        assert (out / name).read_bytes() == blob  # never overwritten (additive)


def test_page_size_validation_is_fail_closed_no_silent_clamping(tmp_path: Path) -> None:
    source = _source(tmp_path / "vm1.sqlite3", runs=1)
    for bad in (0, -1, 5001, True, "8", 2.0):
        with pytest.raises(ValueError, match="page_size"):
            export_evidence_lanes(source, tmp_path / "lanes", EVIDENCE_GENERATION,
                                  package_digest=EVIDENCE_PACKAGE, page_size=bad)
    assert _validate_evidence_page_size(1) == 1
    assert _validate_evidence_page_size(5000) == 5000


def test_lane_digest_binds_the_paging_position(tmp_path: Path) -> None:
    rows = [{"run_id": "run-r3-001"}]
    check = {"status": "BOUND"}
    page_one = {"page_size": 2, "page_index": 1, "page_count": 2, "complete": False}
    page_two = {"page_size": 2, "page_index": 2, "page_count": 2, "complete": True}
    digest_one = _lane_digest(EVIDENCE_GENERATION, check, rows, EVIDENCE_PACKAGE, page_one)
    digest_two = _lane_digest(EVIDENCE_GENERATION, check, rows, EVIDENCE_PACKAGE, page_two)
    digest_legacy = _lane_digest(EVIDENCE_GENERATION, check, rows, EVIDENCE_PACKAGE)
    assert digest_one != digest_two  # a page can never pose as another page
    assert digest_one != digest_legacy and digest_two != digest_legacy
    assert digest_one == _lane_digest(EVIDENCE_GENERATION, check, rows, EVIDENCE_PACKAGE, dict(page_one))


def test_ack_bound_import_confirms_pages_and_partial_delivery_stays_pending(tmp_path: Path) -> None:
    source = _source(tmp_path / "vm1.sqlite3", runs=5)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(source, lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE, page_size=2)
    target = _bus(tmp_path / "vm2.sqlite3")

    # PARTIAL delivery: only page 1 of each lane reaches the consumer
    partial = tmp_path / "partial"
    partial.mkdir()
    for lane in ("observations", "effect_receipts"):
        matches = sorted(lanes.glob(f"evidence_{lane}_*_p0001_*.json"))
        assert len(matches) == 1
        (partial / matches[0].name).write_bytes(matches[0].read_bytes())
    first = import_evidence_lanes(partial, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert first["status"] == "IMPORTED"
    delivery = first["delivery"]
    assert delivery["status"] == "PENDING_PAGES" and delivery["complete"] is False
    for lane in ("observations", "effect_receipts"):
        assert delivery["lanes"][lane]["pending_pages"] == [2, 3]
        assert delivery["lanes"][lane]["page_count"] == 3

    # confirmed continuation: the remaining pages arrive and complete the set
    rest = tmp_path / "rest"
    rest.mkdir()
    for path in sorted(lanes.glob("evidence_*.json")):
        if "_p0001_" not in path.name:
            (rest / path.name).write_bytes(path.read_bytes())
    second = import_evidence_lanes(rest, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert second["status"] == "IMPORTED"
    assert second["delivery"]["status"] == "COMPLETE"
    assert second["delivery"]["complete"] is True
    # nothing was dropped by the bounded pages: all five rows arrived
    assert _count(target, "ipc_framework_observations") == 5
    assert _count(target, "ipc_closed_loop_receipts") == 5

    # replay of the complete set stays idempotent and COMPLETE
    third = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert third["status"] == "REPLAYED"
    assert third["delivery"]["complete"] is True
    assert _count(target, "ipc_framework_observations") == 5


def test_legacy_whole_file_import_records_a_single_page_ack(tmp_path: Path) -> None:
    source = _source(tmp_path / "vm1.sqlite3", runs=2)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(source, lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    target = _bus(tmp_path / "vm2.sqlite3")
    result = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert result["status"] == "IMPORTED"
    assert result["delivery"]["status"] == "COMPLETE"
    for lane in ("observations", "effect_receipts"):
        assert result["delivery"]["lanes"][lane]["page_count"] == 1
        assert result["delivery"]["lanes"][lane]["pending_pages"] == []


def test_tampered_paging_blocks_fail_closed(tmp_path: Path) -> None:
    source = _source(tmp_path / "vm1.sqlite3", runs=5)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(source, lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE, page_size=2)
    target = _bus(tmp_path / "vm2.sqlite3")

    def _import_dir(dirname: str, target_files, mutate) -> None:
        mutated = tmp_path / dirname
        mutated.mkdir()
        for path in sorted(lanes.glob("evidence_*.json")):
            if target_files(path):
                payload = json.loads(path.read_text(encoding="utf-8"))
                mutate(payload)
                (mutated / path.name).write_text(
                    json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8"
                )
            else:
                (mutated / path.name).write_bytes(path.read_bytes())
        result = import_evidence_lanes(mutated, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
        assert result["status"] == "INVALID_LANE", (dirname, result)
        assert result["imported"] == 0
        assert _count(target, "ipc_framework_observations") == 0

    _import_dir(
        "wrong_index",
        lambda path: "_p0002_" in path.name,
        lambda payload: payload["paging"].update(page_index=1),
    )
    _import_dir(
        "wrong_complete",
        lambda path: "_p0001_" in path.name and "observations" in path.name,
        lambda payload: payload["paging"].update(complete=True),
    )
    _import_dir(
        "wrong_count",
        lambda path: "_p0003_" in path.name,
        lambda payload: payload["paging"].update(page_count=2),
    )
    _import_dir(
        "swapped_rows",
        lambda path: "_p0002_" in path.name and "observations" in path.name,
        lambda payload: payload.update(rows=[{"run_id": "run-r3-999"}], row_count=1),
    )


def test_reexport_preserves_sidecar_provenance_for_legacy_targets(tmp_path: Path) -> None:
    """CodeRabbit major: the stored sidecar binding survives a re-export.

    A legacy target schema (8-table core DDL: no native package column on
    receipts, no observation provenance columns) receives a bound import;
    the re-export from THAT bus must carry the stored package binding so a
    follow-up import keeps the rows instead of dropping them permanently
    with PACKAGE_MISSING.
    """
    source = _source(tmp_path / "vm1.sqlite3", runs=2)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(source, lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    legacy_target = _bus(tmp_path / "legacy.sqlite3")  # no package column
    first = import_evidence_lanes(lanes, legacy_target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert first["status"] == "IMPORTED"
    # two runs x two importable lanes carry their sidecar provenance rows
    assert _count(legacy_target, "cross_node_evidence_provenance") == 4

    relanes = tmp_path / "relanes"
    export_evidence_lanes(legacy_target, relanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    observation = json.loads(
        sorted(relanes.glob("evidence_observations_*.json"))[0].read_text(encoding="utf-8")
    )
    assert observation["rows"][0]["package_digest"] == EVIDENCE_PACKAGE
    assert observation["rows"][0]["snapshot_sha256"] == SNAPSHOT_E1
    receipts = json.loads(sorted(relanes.glob("evidence_effect_receipts_*.json"))[0].read_text(encoding="utf-8"))
    assert receipts["rows"][0]["package_digest"] == EVIDENCE_PACKAGE

    second_target = _bus(tmp_path / "legacy2.sqlite3")
    round_trip = import_evidence_lanes(relanes, second_target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert round_trip["status"] == "IMPORTED"
    assert round_trip["imported"] == 4
    assert _count(second_target, "ipc_framework_observations") == 2
    assert _count(second_target, "ipc_closed_loop_receipts") == 2

    # NEGATIVE: a sidecar row tampered into divergence never silently
    # rebinds a row -- the divergent binding is refused fail-closed.
    con = sqlite3.connect(str(legacy_target))
    try:
        con.execute(
            "UPDATE cross_node_evidence_provenance SET package_digest=? WHERE lane='effect_receipts'",
            ("0x" + "9" * 64,),
        )
        con.commit()
    finally:
        con.close()
    tampered_lanes = tmp_path / "tampered_lanes"
    export_evidence_lanes(legacy_target, tampered_lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    third_target = _bus(tmp_path / "legacy3.sqlite3")
    refused = import_evidence_lanes(tampered_lanes, third_target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert refused["imported"] == 0
    assert refused["status"] in {"GENERATION_MISMATCH_SKIPPED", "PACKAGE_MISMATCH_SKIPPED"}
    assert _count(third_target, "ipc_framework_observations") == 0


# ---------------------------------------------------------------------------
# finding 2: fail-closed generation revocation / expiry
# ---------------------------------------------------------------------------
def test_revoked_generation_loses_effect_and_cannot_be_resurrected(tmp_path: Path) -> None:
    source = _source(tmp_path / "vm1.sqlite3", runs=3)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(source, lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    target = _bus(tmp_path / "vm2.sqlite3")
    imported = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert imported["reader_effect"] is True
    live = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                               package_digest=EVIDENCE_PACKAGE)
    assert live["status"] == "OK" and live["observation_count"] == 3

    revoked = revoke_evidence_generation(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
                                         reason="writer-chain-error", now_ms=1_800_000_000_000)
    assert revoked["status"] == "REVOKED" and revoked["revoked"] is True
    assert revoked["rows_deleted"] == 0  # F-28: revocation is additive state

    closed = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                 package_digest=EVIDENCE_PACKAGE)
    assert closed["status"] == "GENERATION_REVOKED"
    assert closed["observation_count"] == 0 and closed["receipt_count"] == 0
    assert closed["reader_effect"] is False
    assert closed["revoke_reason"] == "writer-chain-error"
    # the evidence itself stays auditable in the tables (no reset, F-28)
    assert _count(target, "ipc_framework_observations") == 3

    resurrection = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert resurrection["status"] == "GENERATION_REVOKED_SKIPPED"
    assert resurrection["imported"] == 0
    assert _count(target, "ipc_framework_observations") == 3


def test_newer_confirmed_generation_supersedes_and_revokes_the_older(tmp_path: Path) -> None:
    old_source = _source(tmp_path / "vm1-old.sqlite3", runs=3)
    old_lanes = tmp_path / "old_lanes"
    export_evidence_lanes(old_source, old_lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    target = _bus(tmp_path / "vm2.sqlite3")
    assert import_evidence_lanes(old_lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)["status"] == "IMPORTED"

    next_source = _source(tmp_path / "vm1-next.sqlite3", runs=2,
                          generation=EVIDENCE_GENERATION_NEXT, run_prefix="run-next")
    next_lanes = tmp_path / "next_lanes"
    export_evidence_lanes(next_source, next_lanes, EVIDENCE_GENERATION_NEXT,
                          package_digest=EVIDENCE_PACKAGE)
    promoted = import_evidence_lanes(next_lanes, target, EVIDENCE_GENERATION_NEXT, EVIDENCE_PACKAGE)
    assert promoted["status"] == "IMPORTED"
    assert promoted["generation_state"]["revoked_older_generations"] == 1

    stale = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                package_digest=EVIDENCE_PACKAGE)
    assert stale["status"] == "GENERATION_REVOKED"
    assert stale["reader_effect"] is False
    current = read_cross_node_bus(target, generation=EVIDENCE_GENERATION_NEXT,
                                  package_digest=EVIDENCE_PACKAGE)
    assert current["status"] == "OK" and current["observation_count"] == 2

    # an old-generation delivery can never become effective again: the
    # superseded generation is revoked (auto-revocation) and refused
    replay_old = import_evidence_lanes(old_lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert replay_old["status"] == "GENERATION_REVOKED_SKIPPED"
    assert replay_old["imported"] == 0

    # a never-imported OLD-checkpoint generation of the same package is
    # refused by the stale gate as well (no resurrection by age)
    other_snapshot = hashlib.sha256(b"r3-evidence-generation-other").hexdigest()
    generation_other = {
        "generation_id": compute_leontief_generation_id(other_snapshot, CP - 1),
        "snapshot_sha256": other_snapshot,
        "checkpoint_seq": CP - 1,
    }
    other_source = _source(tmp_path / "vm1-other.sqlite3", runs=1,
                           generation=generation_other, run_prefix="run-other")
    other_lanes = tmp_path / "other_lanes"
    export_evidence_lanes(other_source, other_lanes, generation_other,
                          package_digest=EVIDENCE_PACKAGE)
    stale_other = import_evidence_lanes(other_lanes, target, generation_other, EVIDENCE_PACKAGE)
    assert stale_other["status"] == "STALE_GENERATION_SKIPPED"
    assert stale_other["imported"] == 0
    # both confirmed generations' rows stay auditable (additive, no deletes)
    assert _count(target, "ipc_framework_observations") == 5


def test_generation_expiry_is_fail_closed(tmp_path: Path) -> None:
    source = _source(tmp_path / "vm1.sqlite3", runs=2)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(source, lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    target = _bus(tmp_path / "vm2.sqlite3")
    import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)

    fresh = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                package_digest=EVIDENCE_PACKAGE, max_age_seconds=3600)
    assert fresh["status"] == "OK" and fresh["observation_count"] == 2

    now_ms = int(time.time() * 1000)
    con = sqlite3.connect(str(target))
    try:
        con.execute(
            "UPDATE cross_node_generation_state SET last_confirmed_at_ms=?"
            " WHERE generation_id=? AND package_digest=?",
            (now_ms - 120_000, EVIDENCE_GENERATION["generation_id"], EVIDENCE_PACKAGE),
        )
        con.commit()
    finally:
        con.close()
    expired = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                  package_digest=EVIDENCE_PACKAGE, max_age_seconds=60)
    assert expired["status"] == "GENERATION_EXPIRED"
    assert expired["observation_count"] == 0 and expired["reader_effect"] is False

    # a heartbeat far ahead of the reader clock is expired fail-closed too
    con = sqlite3.connect(str(target))
    try:
        con.execute(
            "UPDATE cross_node_generation_state SET last_confirmed_at_ms=?"
            " WHERE generation_id=? AND package_digest=?",
            (now_ms + 60_000, EVIDENCE_GENERATION["generation_id"], EVIDENCE_PACKAGE),
        )
        con.commit()
    finally:
        con.close()
    future = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                 package_digest=EVIDENCE_PACKAGE, max_age_seconds=60)
    assert future["status"] == "GENERATION_EXPIRED"

    # unconfirmable freshness (no registry at all) is expired, never live
    unregistered = _bus(tmp_path / "unregistered.sqlite3")
    con = sqlite3.connect(str(unregistered))
    try:
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("run-legacy", "Z3_cvc5_SMT", "cetus_clmm", "pool::swap", "oracle_lag",
             "UNPROVEN", 0.0, "c" * 64, 1000),
        )
        con.commit()
    finally:
        con.close()
    unconfirmed = read_cross_node_bus(unregistered, generation=EVIDENCE_GENERATION,
                                      package_digest=EVIDENCE_PACKAGE, max_age_seconds=60)
    assert unconfirmed["status"] == "GENERATION_EXPIRED"
    assert unconfirmed["reader_effect"] is False

    # invalid reader configuration is refused, never silently treated as live
    for bad in (-1, "60", True):
        with pytest.raises(ValueError):
            read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                package_digest=EVIDENCE_PACKAGE, max_age_seconds=bad)


def test_expiry_helper_matrix() -> None:
    now_ms = 1_800_000_000_000
    assert _cross_node_generation_expired(None, 60, now_ms=now_ms) is True
    assert _cross_node_generation_expired(0, 60, now_ms=now_ms) is True
    assert _cross_node_generation_expired(True, 60, now_ms=now_ms) is True
    assert _cross_node_generation_expired("soon", 60, now_ms=now_ms) is True
    assert _cross_node_generation_expired(now_ms - 1_000, 60, now_ms=now_ms) is False
    assert _cross_node_generation_expired(now_ms - 120_000, 60, now_ms=now_ms) is True
    assert _cross_node_generation_expired(now_ms + 10_000, 60, now_ms=now_ms) is False
    assert _cross_node_generation_expired(now_ms + 31_000, 60, now_ms=now_ms) is True


def test_revoke_rejects_production_and_default_bus_paths(tmp_path: Path) -> None:
    from scripts.ops.sync_jetson_leontief_cross_node import _legacy_shm_ipc_root

    for forbidden in (
        Path("/", "srv", "shadow", "prod", "ipc", "shadow_ipc_bus.sqlite3"),
        REPO_ROOT / "ipc" / "shadow_ipc_bus.sqlite3",
        REPO_ROOT / "data" / "memory" / "shadow_ipc_bus.sqlite3",
        _legacy_shm_ipc_root() / "shadow_ipc_bus.sqlite3",
    ):
        with pytest.raises(ValueError, match="production/default bus path rejected"):
            revoke_evidence_generation(forbidden, EVIDENCE_GENERATION,
                                       EVIDENCE_PACKAGE, reason="must-not-write")
    # isolated canary buses stay writable (the happy path is covered above)
    canary = _bus(tmp_path / "canary.sqlite3")
    ok = revoke_evidence_generation(canary, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
                                    reason="canary-test")
    assert ok["status"] == "REVOKED"


def test_delivery_status_is_honest_for_missing_bus_and_no_acks(tmp_path: Path) -> None:
    missing = evidence_delivery_status(tmp_path / "nope.sqlite3", EVIDENCE_GENERATION,
                                       EVIDENCE_PACKAGE)
    assert missing["status"] == "MISSING_BUS" and missing["complete"] is False
    empty = _bus(tmp_path / "empty.sqlite3")
    no_acks = evidence_delivery_status(empty, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert no_acks["status"] == "NO_ACKS" and no_acks["complete"] is False


# ---------------------------------------------------------------------------
# the canary runner: error revocation + generation-bound success attribution
# ---------------------------------------------------------------------------
def _canonical(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    generation_id = compute_leontief_generation_id(SNAPSHOT, CP)
    row = {
        "target_key": "Scallop::pool::swap",
        "doc_package_key": "Scallop",
        "move_package_digest": PACKAGE,
        "module_fn": "pool::swap",
        "primal_effort": 1.0,
        "adjoint_leverage": 2.0,
        "e1_prior_raw": 0.2,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CP,
        "generation_id": generation_id,
        "imported_at": "2026-12-31T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=root / "leontief_atlas_priors.arrow",
        sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=CP,
        snapshot_sha256=SNAPSHOT,
        generation_id=generation_id,
        imported_at="2026-12-31T00:00:00+00:00",
    )
    return read_canonical_leontief_generation(root / "leontief_atlas_priors.arrow")


def _dual_graph(path: Path) -> None:
    state = {
        "protocol_nodes": {
            "Scallop::pool::swap": {
                "id": "Scallop::pool::swap", "label": "FunctionNode",
                "graph_plane": "PROTOCOL_GRAPH", "assertion_status": "Extracted",
                "source_ref": "canary", "properties": {
                    "module": "pool", "function": "swap", "protocol": "Scallop",
                },
            },
        },
        "execution_nodes": {
            "EXEC::Revela_Decompiler::Scallop::pool::swap": {
                "id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
                "label": "FrameworkExecutionNode", "graph_plane": "EXECUTION_GRAPH",
                "assertion_status": "Tested", "source_ref": "canary",
                "properties": {
                    "arm": "Revela_Decompiler", "module": "pool", "function": "swap",
                    "protocol": "Scallop",
                },
            },
        },
        "protocol_edges": [{
            "id": "entry", "source_id": "Scallop::pool",
            "target_id": "Scallop::pool::swap", "relation": "HAS_ENTRYPOINT",
            "assertion_status": "Extracted", "created_at": 0,
        }],
        "execution_edges": [{
            "id": "coverage", "source_id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
            "target_id": "Scallop::pool::swap", "relation": "COVERAGE_FRONTIER_EXTENDED_ON",
            "assertion_status": "Tested", "created_at": 1,
        }],
    }
    path.write_text(json.dumps(state), encoding="utf-8")


def _canary_layout(tmp_path: Path) -> tuple[Path, Path, Path]:
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    jetson = ipc / "jetson"
    memory.mkdir()
    jetson.mkdir(parents=True)
    for name in ("leontief_atlas_priors.arrow", "leontief_atlas_priors.json"):
        (jetson / name).write_bytes((canonical_root / name).read_bytes())
    (jetson / "jetson_delivery_receipt.json").write_text(json.dumps({
        "canonical_generation_bound": True,
        "generation_id": canonical["generation_id"],
        "snapshot_sha256": canonical["snapshot_sha256"],
        "checkpoint_seq": CP,
        "canonical_export_sha256": canonical["canonical_export_sha256"],
        "arrow_sha256": sha256_file(jetson / "leontief_atlas_priors.arrow"),
        "priors_json_sha256": sha256_file(jetson / "leontief_atlas_priors.json"),
    }))
    _dual_graph(memory / "dual_graph_state.json")
    source = _source(tmp_path / "vm1.sqlite3", runs=2)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(source, lanes, EVIDENCE_GENERATION,
                          package_digest=EVIDENCE_PACKAGE)
    target = _bus(ipc / "shadow_ipc_bus.sqlite3")
    return canonical, lanes, target


def _run_canary(tmp_path: Path, **overrides):
    canonical, lanes, target = _canary_layout(tmp_path)
    kwargs = dict(
        ipc_dir=tmp_path / "ipc", memory_dir=tmp_path / "memory",
        canonical_export=Path(str(canonical["canonical_export_path"])),
        evidence_dir=lanes, evidence_generation=EVIDENCE_GENERATION,
        evidence_package_digest=EVIDENCE_PACKAGE, target_bus=target,
        reader_id="r3-canary", steps=4,
    )
    kwargs.update(overrides)
    return run_generation_bound_ucb_effect(**kwargs), target


def test_runner_revokes_imported_generation_after_writer_error(tmp_path: Path,
                                                               monkeypatch) -> None:
    import research.quality_atlas.release_learning as release_learning

    def _planner_down(**kwargs):
        raise RuntimeError("planner-down")

    monkeypatch.setattr(release_learning, "plan_next_audit_assignments", _planner_down)
    result, target = _run_canary(tmp_path)
    assert result["status"] == "ERROR"
    assert result["exit_code"] == 2
    assert result["E2"] == 0 and result["E3"] == 0
    assert result["full_loop_accepted"] is False
    revocation = result["generation_revocation"]
    assert revocation["status"] == "REVOKED" and revocation["revoked"] is True
    assert revocation["rows_deleted"] == 0

    # the imported generation has NO live effect after the error
    closed = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                 package_digest=EVIDENCE_PACKAGE)
    assert closed["status"] == "GENERATION_REVOKED"
    assert closed["observation_count"] == 0 and closed["reader_effect"] is False
    # the rows themselves remain auditable (F-28, no reset/delete)
    assert _count(target, "ipc_framework_observations") == 2


def test_runner_binds_success_to_the_writer_generation_not_a_stale_run(tmp_path: Path,
                                                                       monkeypatch) -> None:
    import research.quality_atlas.release_learning as release_learning

    other_snapshot = hashlib.sha256(b"r3-other-generation").hexdigest()
    fake_writer = {
        "status": "SUCCESS",
        "inputs": {"generation": {"snapshot_sha256": other_snapshot, "checkpoint_seq": CP}},
        "receipts": [{"run_id": "run-r3-001", "verified": 1}],
        "leontief_effect": {},
    }
    # without the binding check this stale reader would fake READER_EFFECT_OK
    fake_reader = {
        "assignments": [{"rank": 1, "step": 0, "target_key": "Scallop::pool::swap",
                         "is_exploration": 0, "channel": "head"}],
        "receipts": [{"run_id": "run-r3-001", "verified": 1}],
        "checkpoint_seq": CP,
    }
    monkeypatch.setattr(release_learning, "plan_next_audit_assignments",
                        lambda **kwargs: json.loads(json.dumps(fake_writer)))
    monkeypatch.setattr(release_learning, "load_verified_leontief_ucb1_next_assignments_from_bus",
                        lambda *args, **kwargs: json.loads(json.dumps(fake_reader)))
    result, target = _run_canary(tmp_path)
    assert result["status"] == "ERROR"
    assert "writer generation differs" in result["error"]
    assert result["generation_revocation"]["status"] == "REVOKED"
    closed = read_cross_node_bus(target, generation=EVIDENCE_GENERATION,
                                 package_digest=EVIDENCE_PACKAGE)
    assert closed["status"] == "GENERATION_REVOKED"
    assert closed["reader_effect"] is False


# ---------------------------------------------------------------------------
# CR-R4 cross-node review regressions (isolated E1 canaries only)
# ---------------------------------------------------------------------------
def _bound_observation(
    run_id: str, *, generation: dict | None = None,
    package_digest: str = EVIDENCE_PACKAGE,
) -> dict:
    bound_generation = generation or EVIDENCE_GENERATION
    return {
        "run_id": run_id,
        "framework_id": "Z3_cvc5_SMT",
        "target_slug": "cetus_clmm",
        "module_fn": "pool::swap",
        "defect_class": "oracle_lag",
        "reward_class": "UNPROVEN",
        "observed_delta": 0.0,
        "source_sha256": "a" * 64,
        "observed_at_ms": 1000,
        "generation_id": bound_generation["generation_id"],
        "snapshot_sha256": bound_generation["snapshot_sha256"],
        "checkpoint_seq": bound_generation["checkpoint_seq"],
        "package_digest": package_digest,
    }


def _write_observation_page(
    directory: Path,
    *,
    export_snapshot_id: str | None,
    page_index: int,
    page_count: int,
    run_id: str,
    generation: dict | None = None,
    package_digest: str = EVIDENCE_PACKAGE,
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    bound_generation = generation or EVIDENCE_GENERATION
    row = _bound_observation(
        run_id, generation=bound_generation, package_digest=package_digest,
    )
    paging = {
        "page_size": 1,
        "page_index": page_index,
        "page_count": page_count,
        "complete": page_index == page_count,
    }
    if export_snapshot_id is not None:
        paging["export_snapshot_id"] = export_snapshot_id
    check = {"status": "BOUND"}
    digest = _lane_digest(
        bound_generation, check, [row], package_digest, paging,
    )
    payload = {
        "lane": "observations",
        "generation": dict(bound_generation),
        "generation_check": check,
        "row_count": 1,
        "digest": digest,
        "rows": [row],
        "package_digest": package_digest,
        "paging": paging,
    }
    name = (
        f"evidence_observations_{bound_generation['snapshot_sha256'][:8]}_p{page_index:04d}_"
        f"{digest[:16]}.json"
    )
    path = directory / name
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _write_observation_whole_file(
    directory: Path, *, run_id: str,
    generation: dict | None = None,
    package_digest: str = EVIDENCE_PACKAGE,
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    bound_generation = generation or EVIDENCE_GENERATION
    row = _bound_observation(
        run_id, generation=bound_generation, package_digest=package_digest,
    )
    check = {"status": "BOUND"}
    digest = _lane_digest(bound_generation, check, [row], package_digest)
    payload = {
        "lane": "observations",
        "generation": dict(bound_generation),
        "generation_check": check,
        "row_count": 1,
        "digest": digest,
        "rows": [row],
        "package_digest": package_digest,
    }
    path = directory / (
        f"evidence_observations_{bound_generation['snapshot_sha256'][:8]}_{digest[:16]}.json"
    )
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _create_pre_export_pk_ack_table(bus: Path, *, with_export_id: bool) -> None:
    export_column = "export_snapshot_id TEXT NOT NULL," if with_export_id else ""
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "CREATE TABLE cross_node_evidence_page_ack ("
            "generation_id TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,"
            "checkpoint_seq INTEGER NOT NULL,package_digest TEXT NOT NULL,"
            f"lane TEXT NOT NULL,{export_column}"
            "page_index INTEGER NOT NULL,page_count INTEGER NOT NULL,"
            "digest TEXT NOT NULL,row_count INTEGER NOT NULL,acked_at_ms INTEGER NOT NULL,"
            "PRIMARY KEY(generation_id,snapshot_sha256,checkpoint_seq,package_digest,"
            "lane,page_index,digest)) STRICT"
        )
        con.commit()
    finally:
        con.close()


def _insert_ack_row(
    con: sqlite3.Connection, *, export_snapshot_id: str | None,
    page_index: int, page_count: int, digest: str, acked_at_ms: int,
) -> None:
    values = (
        EVIDENCE_GENERATION["generation_id"], SNAPSHOT_E1, CP, EVIDENCE_PACKAGE,
        "observations", export_snapshot_id, page_index, page_count, digest, 1, acked_at_ms,
    )
    if export_snapshot_id is None:
        con.execute(
            "INSERT OR IGNORE INTO cross_node_evidence_page_ack "
            "(generation_id,snapshot_sha256,checkpoint_seq,package_digest,lane,"
            "page_index,page_count,digest,row_count,acked_at_ms) VALUES (?,?,?,?,?,?,?,?,?,?)",
            tuple(value for value in values if value is not None),
        )
        return
    con.execute(
        "INSERT OR IGNORE INTO cross_node_evidence_page_ack "
        "(generation_id,snapshot_sha256,checkpoint_seq,package_digest,lane,"
        "export_snapshot_id,page_index,page_count,digest,row_count,acked_at_ms) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        values,
    )


def test_assignment_only_reader_filters_and_never_falls_back_past_revocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts.ops import shadow_control_channel_bridge as control

    source = _source(tmp_path / "source.sqlite3", runs=1)
    lanes = tmp_path / "lanes"
    export_evidence_lanes(
        source, lanes, EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE,
    )
    target = _bus(tmp_path / "target.sqlite3")
    assert import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
    )["status"] == "IMPORTED"

    assignment = {
        "source_generation_id": "source-plan-r4",
        "rank": 1,
        "step": 1,
        "target_key": "Scallop::pool::swap",
        "is_exploration": 0,
        "channel": "head",
        "source_write_seq": 1,
        "generation_id": EVIDENCE_GENERATION["generation_id"],
        "snapshot_sha256": SNAPSHOT_E1,
        "checkpoint_seq": CP,
        "package_digest": EVIDENCE_PACKAGE,
    }
    assignment_id = sync._assignment_evidence_id(
        assignment, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
    )
    row_sha256 = hashlib.sha256(
        sync._evidence_canonical_json(assignment).encode("utf-8")
    ).hexdigest()
    con = sqlite3.connect(str(target))
    try:
        con.execute(sync.CROSS_NODE_ASSIGNMENT_DDL)
        con.execute(
            "INSERT INTO cross_node_leontief_assignments "
            "(assignment_id,source_generation_id,rank,step,target_key,is_exploration,channel) "
            "VALUES (?,?,?,?,?,?,?)",
            (assignment_id, "source-plan-r4", 1, 1,
             "Scallop::pool::swap", 0, "head"),
        )
        con.execute(
            "INSERT INTO cross_node_evidence_provenance "
            "(lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest,row_sha256) "
            "VALUES (?,?,?,?,?,?,?)",
            ("assignments", assignment_id, EVIDENCE_GENERATION["generation_id"],
             SNAPSHOT_E1, CP, EVIDENCE_PACKAGE, row_sha256),
        )
        con.commit()
    finally:
        con.close()

    def _legacy_must_not_run(*args, **kwargs):
        pytest.fail("assignment reader TypeError-fell back to the legacy lane")

    monkeypatch.setattr(control, "_read_assignment_lane_legacy", _legacy_must_not_run)
    filtered = control._read_assignment_lane(
        sync.read_cross_node_bus, target,
        generation=EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE,
    )
    assert filtered["status"] == "OK"
    assert filtered["assignment_count"] == 1
    assert filtered["observation_count"] == 0
    assert filtered["receipt_count"] == 0
    assert filtered["observations"] == [] and filtered["effect_receipts"] == []
    assert filtered["assignments"][0]["assignment_id"] == assignment_id

    revoke_evidence_generation(
        target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        reason="assignment-reader-r4", now_ms=1_800_000_000_000,
    )
    closed = control._read_assignment_lane(
        sync.read_cross_node_bus, target,
        generation=EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE,
    )
    assert closed["status"] == "GENERATION_REVOKED"
    assert closed["assignment_count"] == 0 and closed["reader_effect"] is False
    # The legacy no-allowlist call style is generation-closed as well.
    legacy_style = read_cross_node_bus(
        target, generation=EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE,
    )
    assert legacy_style["status"] == "GENERATION_REVOKED"
    assert legacy_style["reader_effect"] is False


def test_page_names_accept_five_digit_indices_without_dropping_the_page(
    tmp_path: Path,
) -> None:
    lanes = tmp_path / "wide-pages"
    export_id = "a" * 64
    _write_observation_page(
        lanes, export_snapshot_id=export_id, page_index=9999,
        page_count=10000, run_id="run-page-9999",
    )
    _write_observation_page(
        lanes, export_snapshot_id=export_id, page_index=10000,
        page_count=10000, run_id="run-page-10000",
    )
    target = _bus(tmp_path / "wide-target.sqlite3")
    result = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert result["status"] == "IMPORTED", result
    assert result["imported"] == 2
    ack = result["delivery"]["lanes"]["observations"]
    assert ack["export_snapshot_id"] == export_id
    assert ack["acked_pages"] == [9999, 10000]
    assert ack["acked_row_count"] == 2
    assert ack["complete"] is False


def test_page_ack_completeness_and_row_count_use_one_export_snapshot(
    tmp_path: Path,
) -> None:
    target = _bus(tmp_path / "ack-target.sqlite3")
    old_lanes = tmp_path / "old-export"
    old_id = "1" * 64
    _write_observation_page(
        old_lanes, export_snapshot_id=old_id, page_index=1,
        page_count=2, run_id="run-old-1",
    )
    assert import_evidence_lanes(
        old_lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )["status"] == "IMPORTED"

    new_lanes = tmp_path / "new-export"
    new_id = "2" * 64
    _write_observation_page(
        new_lanes, export_snapshot_id=new_id, page_index=2,
        page_count=2, run_id="run-new-2",
    )
    assert import_evidence_lanes(
        new_lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )["status"] == "IMPORTED"

    # Old page 1 + new page 2 must not complete a synthetic mixed export.
    pending = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    lane = pending["lanes"]["observations"]
    assert pending["status"] == "PENDING_PAGES" and pending["complete"] is False
    assert lane["export_snapshot_id"] == new_id
    assert lane["acked_pages"] == [2] and lane["pending_pages"] == [1]
    assert lane["acked_row_count"] == 1

    _write_observation_page(
        new_lanes, export_snapshot_id=new_id, page_index=1,
        page_count=2, run_id="run-new-1",
    )
    assert import_evidence_lanes(
        new_lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )["status"] == "IMPORTED"
    complete = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    lane = complete["lanes"]["observations"]
    # The observation export is complete; the unexported receipt lane keeps
    # the aggregate delivery honestly pending.
    assert complete["status"] == "PENDING_PAGES" and complete["complete"] is False
    assert lane["status"] == "COMPLETE" and lane["complete"] is True
    assert lane["export_snapshot_id"] == new_id
    assert lane["acked_pages"] == [1, 2] and lane["pending_pages"] == []
    # The historical export's page-1 row is not counted a second time.
    assert lane["acked_row_count"] == 2


def test_ack_pk_separates_identical_page_digest_across_export_snapshots(
    tmp_path: Path,
) -> None:
    target = _bus(tmp_path / "ack-pk-target.sqlite3")
    _create_pre_export_pk_ack_table(target, with_export_id=True)
    old_id, new_id, trigger_id = "1" * 64, "2" * 64, "3" * 64
    shared_digest = "d" * 64
    con = sqlite3.connect(str(target))
    try:
        _insert_ack_row(
            con, export_snapshot_id=old_id, page_index=1, page_count=2,
            digest=shared_digest, acked_at_ms=100,
        )
        con.commit()
    finally:
        con.close()

    # A real import performs the additive old-PK -> export-aware-PK migration.
    lanes = tmp_path / "ack-pk-trigger"
    _write_observation_page(
        lanes, export_snapshot_id=trigger_id, page_index=2,
        page_count=2, run_id="ack-pk-trigger-row",
    )
    migrated = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert migrated["status"] == "IMPORTED", migrated

    con = sqlite3.connect(str(target))
    try:
        primary_key = {
            str(row[1]) for row in con.execute(
                "PRAGMA table_info(cross_node_evidence_page_ack)"
            ) if int(row[5]) > 0
        }
        assert "export_snapshot_id" in primary_key
        assert con.execute(
            "SELECT count(*) FROM cross_node_evidence_page_ack_pre_export_pk"
        ).fetchone()[0] == 1
        assert con.execute(
            "SELECT export_snapshot_id FROM cross_node_evidence_page_ack WHERE digest=?",
            (shared_digest,),
        ).fetchone()[0] == old_id

        # Same generation/lane/page/digest, but a different complete export.
        # The old PK silently ignores this row; the export-aware PK must not.
        _insert_ack_row(
            con, export_snapshot_id=new_id, page_index=1, page_count=2,
            digest=shared_digest, acked_at_ms=2_000_000_000_000,
        )
        con.commit()
        saved_ids = {
            str(row[0]) for row in con.execute(
                "SELECT export_snapshot_id FROM cross_node_evidence_page_ack WHERE digest=?",
                (shared_digest,),
            )
        }
        assert saved_ids == {old_id, new_id}
    finally:
        con.close()

    pending = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    lane = pending["lanes"]["observations"]
    assert lane["export_snapshot_id"] == new_id
    assert lane["acked_pages"] == [1] and lane["pending_pages"] == [2]
    assert lane["acked_row_count"] == 1 and lane["complete"] is False

    con = sqlite3.connect(str(target))
    try:
        _insert_ack_row(
            con, export_snapshot_id=new_id, page_index=2, page_count=2,
            digest="e" * 64, acked_at_ms=2_000_000_000_001,
        )
        con.commit()
        assert con.execute(
            "SELECT count(*) FROM cross_node_evidence_page_ack_pre_export_pk"
        ).fetchone()[0] == 1
    finally:
        con.close()
    complete = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    lane = complete["lanes"]["observations"]
    assert lane["export_snapshot_id"] == new_id
    assert lane["status"] == "COMPLETE" and lane["complete"] is True
    assert lane["acked_pages"] == [1, 2] and lane["pending_pages"] == []
    assert lane["acked_row_count"] == 2


def test_legacy_ack_without_export_id_stays_fail_closed_after_migration(
    tmp_path: Path,
) -> None:
    target = _bus(tmp_path / "legacy-ack-target.sqlite3")
    _create_pre_export_pk_ack_table(target, with_export_id=False)
    legacy_digest = "f" * 64
    con = sqlite3.connect(str(target))
    try:
        _insert_ack_row(
            con, export_snapshot_id=None, page_index=1, page_count=2,
            digest=legacy_digest, acked_at_ms=2_000_000_000_000,
        )
        con.commit()
    finally:
        con.close()

    before = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    before_lane = before["lanes"]["observations"]
    assert before_lane["export_snapshot_id"] == "legacy:" + legacy_digest
    assert before_lane["pending_pages"] == [2] and before_lane["complete"] is False

    lanes = tmp_path / "legacy-ack-trigger"
    _write_observation_page(
        lanes, export_snapshot_id="4" * 64, page_index=2,
        page_count=2, run_id="legacy-ack-trigger-row",
    )
    migrated = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert migrated["status"] == "IMPORTED", migrated
    con = sqlite3.connect(str(target))
    try:
        assert con.execute(
            "SELECT export_snapshot_id FROM cross_node_evidence_page_ack WHERE digest=?",
            (legacy_digest,),
        ).fetchone()[0] == "legacy:" + legacy_digest
        assert con.execute(
            "SELECT count(*) FROM cross_node_evidence_page_ack_pre_export_pk"
        ).fetchone()[0] == 1
    finally:
        con.close()

    # The migrated legacy page 1 and the new export's page 2 must not combine.
    after = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    after_lane = after["lanes"]["observations"]
    assert after_lane["export_snapshot_id"] == "legacy:" + legacy_digest
    assert after_lane["acked_pages"] == [1] and after_lane["pending_pages"] == [2]
    assert after_lane["complete"] is False and after_lane["acked_row_count"] == 1


def test_legacy_paged_archive_replay_is_exact_but_active_legacy_is_refused(
    tmp_path: Path,
) -> None:
    legacy_lanes = tmp_path / "legacy-paged-active"
    legacy_path = _write_observation_page(
        legacy_lanes, export_snapshot_id=None, page_index=1,
        page_count=1, run_id="legacy-archive-row",
    )
    active_target = _bus(tmp_path / "legacy-active-target.sqlite3")
    active = import_evidence_lanes(
        legacy_lanes, active_target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert active["status"] == "INVALID_LANE"
    assert active["imported"] == 0
    assert _count(active_target, "ipc_framework_observations") == 0

    # Seed the trusted committed state through the current active contract.
    # The processed replay then presents the SAME row in its historical
    # no-export-id paging envelope, with the old digest formula intact.
    seed_lanes = tmp_path / "legacy-archive-seed"
    _write_observation_page(
        seed_lanes, export_snapshot_id="5" * 64, page_index=1,
        page_count=1, run_id="legacy-archive-row",
    )
    target = _bus(tmp_path / "legacy-archive-target.sqlite3")
    seeded = import_evidence_lanes(
        seed_lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert seeded["status"] == "IMPORTED"

    replay_root = tmp_path / "legacy-archive-replay"
    processed = replay_root / "processed"
    processed.mkdir(parents=True)
    (processed / legacy_path.name).write_bytes(legacy_path.read_bytes())
    replayed = import_evidence_lanes(
        replay_root, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert replayed["status"] == "REPLAYED", replayed
    assert replayed["archived_replay"] is True
    assert replayed["imported"] == 0 and replayed["duplicates"] == 1
    assert replayed["reader_effect"] is True
    assert _count(target, "ipc_framework_observations") == 1

    # Even a digest-valid changed row must fail against the exact saved
    # provenance; legacy archive tolerance never weakens row authentication.
    tampered_root = tmp_path / "legacy-archive-tampered"
    tampered_processed = tampered_root / "processed"
    tampered_processed.mkdir(parents=True)
    payload = json.loads(legacy_path.read_text(encoding="utf-8"))
    payload["rows"][0]["observed_delta"] = 1.0
    digest = _lane_digest(
        EVIDENCE_GENERATION, payload["generation_check"], payload["rows"],
        EVIDENCE_PACKAGE, payload["paging"],
    )
    payload["digest"] = digest
    tampered_name = (
        f"evidence_observations_{SNAPSHOT_E1[:8]}_p0001_{digest[:16]}.json"
    )
    (tampered_processed / tampered_name).write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    conflict = import_evidence_lanes(
        tampered_root, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert conflict["status"] == "REPLAY_CONFLICT", conflict
    assert conflict["imported"] == 0
    assert _count(target, "ipc_framework_observations") == 1


def test_competing_paged_export_groups_select_newest_without_mixed_acks(
    tmp_path: Path,
) -> None:
    lanes = tmp_path / "competing-exports"
    old_id, new_id = "1" * 64, "2" * 64
    old_paths = [
        _write_observation_page(
            lanes, export_snapshot_id=old_id, page_index=index,
            page_count=2, run_id=f"competing-old-{index}",
        )
        for index in (1, 2)
    ]
    new_paths = [
        _write_observation_page(
            lanes, export_snapshot_id=new_id, page_index=index,
            page_count=2, run_id=f"competing-new-{index}",
        )
        for index in (1, 2)
    ]
    for path in old_paths:
        os.utime(path, (1_700_000_000, 1_700_000_000))
    for path in new_paths:
        os.utime(path, (1_700_000_100, 1_700_000_100))

    target = _bus(tmp_path / "competing-target.sqlite3")
    result = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert result["status"] == "IMPORTED", result
    assert result["imported"] == 2
    assert {
        row["run_id"] for row in result["reader"]["observations"]
    } == {"competing-new-1", "competing-new-2"}
    assert len(result["archived_files"]) == 2
    assert len(result["archived_superseded_files"]) == 2
    assert list(lanes.glob("evidence_*.json")) == []
    assert len(list((lanes / "processed").glob("evidence_*.json"))) == 4

    delivery = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    lane = delivery["lanes"]["observations"]
    assert lane["export_snapshot_id"] == new_id
    assert lane["status"] == "COMPLETE" and lane["complete"] is True
    assert lane["acked_pages"] == [1, 2] and lane["acked_row_count"] == 2
    con = sqlite3.connect(str(target))
    try:
        assert con.execute(
            "SELECT DISTINCT export_snapshot_id FROM cross_node_evidence_page_ack"
        ).fetchall() == [(new_id,)]
        assert con.execute(
            "SELECT run_id FROM ipc_framework_observations ORDER BY run_id"
        ).fetchall() == [("competing-new-1",), ("competing-new-2",)]
    finally:
        con.close()


def test_archive_replay_runs_with_only_foreign_active_pages(
    tmp_path: Path,
) -> None:
    lanes = tmp_path / "archive-with-foreign-active"
    archived_path = _write_observation_page(
        lanes, export_snapshot_id="8" * 64, page_index=1,
        page_count=1, run_id="archive-generation-a",
    )
    target = _bus(tmp_path / "archive-foreign-target.sqlite3")
    imported = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert imported["status"] == "IMPORTED"

    foreign_path = _write_observation_page(
        lanes, export_snapshot_id="9" * 64, page_index=1,
        page_count=1, run_id="active-generation-b",
        generation=EVIDENCE_GENERATION_NEXT,
    )
    replayed = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert replayed["status"] == "REPLAYED", replayed
    assert replayed["archived_replay"] is True
    assert replayed["duplicates"] == 1 and replayed["reader_effect"] is True
    # Foreign active evidence stays in the inbox; the matching archive is
    # checked read-only and no files are moved during replay.
    assert {path.name for path in lanes.glob("evidence_*.json")} == {foreign_path.name}
    assert {
        path.name for path in (lanes / "processed").glob("evidence_*.json")
    } == {archived_path.name}
    assert _count(target, "ipc_framework_observations") == 1


def test_matching_unpaged_file_imports_despite_foreign_paged_files(
    tmp_path: Path,
) -> None:
    lanes = tmp_path / "unpaged-with-foreign-paging"
    foreign_path = _write_observation_page(
        lanes, export_snapshot_id="a" * 64, page_index=1,
        page_count=1, run_id="foreign-paged-row",
        generation=EVIDENCE_GENERATION_NEXT,
    )
    whole_path = _write_observation_whole_file(
        lanes, run_id="matching-unpaged-row",
    )
    target = _bus(tmp_path / "unpaged-fallback-target.sqlite3")
    result = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert result["status"] == "IMPORTED", result
    assert result["imported"] == 1
    assert [row["run_id"] for row in result["reader"]["observations"]] == [
        "matching-unpaged-row"
    ]
    assert result["archived_files"] == [whole_path.name]
    assert result["archived_superseded_files"] == []
    assert {path.name for path in lanes.glob("evidence_*.json")} == {foreign_path.name}
    assert {
        path.name for path in (lanes / "processed").glob("evidence_*.json")
    } == {whole_path.name}
    assert {
        item["status"] for item in result["skipped_files"]
        if item["file"] == foreign_path.name
    } == {"GENERATION_MISMATCH"}

    payload = json.loads(whole_path.read_text(encoding="utf-8")) if whole_path.exists() else json.loads(
        (lanes / "processed" / whole_path.name).read_text(encoding="utf-8")
    )
    delivery = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    lane = delivery["lanes"]["observations"]
    assert lane["export_snapshot_id"] == "legacy:" + payload["digest"]
    assert lane["complete"] is True and lane["acked_row_count"] == 1
    assert _count(target, "ipc_framework_observations") == 1


def test_paged_group_selection_filters_generation_before_recency(
    tmp_path: Path,
) -> None:
    lanes = tmp_path / "generation-filtered-exports"
    historical_id, current_id = "6" * 64, "7" * 64
    historical_paths = [
        _write_observation_page(
            lanes, export_snapshot_id=historical_id, page_index=index,
            page_count=2, run_id=f"historical-generation-{index}",
            generation=EVIDENCE_GENERATION_NEXT,
        )
        for index in (1, 2)
    ]
    current_paths = [
        _write_observation_page(
            lanes, export_snapshot_id=current_id, page_index=index,
            page_count=2, run_id=f"current-generation-{index}",
        )
        for index in (1, 2)
    ]
    # The complete historical group is NEWER. Recency alone must never let
    # it displace the group bound to the requested generation/package.
    for path in current_paths:
        os.utime(path, (1_700_000_000, 1_700_000_000))
    for path in historical_paths:
        os.utime(path, (1_700_000_100, 1_700_000_100))
    forged_payload = json.loads(historical_paths[0].read_text(encoding="utf-8"))

    target = _bus(tmp_path / "generation-filter-target.sqlite3")
    result = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert result["status"] == "IMPORTED", result
    assert result["imported"] == 2
    assert {
        row["run_id"] for row in result["reader"]["observations"]
    } == {"current-generation-1", "current-generation-2"}
    historical_names = {path.name for path in historical_paths}
    assert {
        item["status"] for item in result["skipped_files"]
        if item["file"] in historical_names
    } == {"GENERATION_MISMATCH"}
    assert result["archived_superseded_files"] == []
    assert set(result["archived_files"]) == {path.name for path in current_paths}
    # G2 is not superseded evidence: it remains in the inbox for a later
    # binding change. Only the actually imported G1 files enter processed/.
    assert {path.name for path in lanes.glob("evidence_*.json")} == historical_names
    assert {
        path.name for path in (lanes / "processed").glob("evidence_*.json")
    } == {path.name for path in current_paths}

    delivery = evidence_delivery_status(target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    lane = delivery["lanes"]["observations"]
    assert lane["export_snapshot_id"] == current_id
    assert lane["complete"] is True and lane["acked_row_count"] == 2
    con = sqlite3.connect(str(target))
    try:
        assert con.execute(
            "SELECT DISTINCT export_snapshot_id FROM cross_node_evidence_page_ack"
        ).fetchall() == [(current_id,)]
        assert con.execute(
            "SELECT run_id FROM ipc_framework_observations ORDER BY run_id"
        ).fetchall() == [("current-generation-1",), ("current-generation-2",)]
    finally:
        con.close()

    # No manual redelivery or file move: the same G2 files become the
    # matching group when called with their own generation binding.
    second = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION_NEXT, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert second["status"] == "IMPORTED", second
    assert second["imported"] == 2
    assert {
        row["run_id"] for row in second["reader"]["observations"]
    } == {"historical-generation-1", "historical-generation-2"}
    assert second["archived_superseded_files"] == []
    assert list(lanes.glob("evidence_*.json")) == []
    assert len(list((lanes / "processed").glob("evidence_*.json"))) == 4
    second_delivery = evidence_delivery_status(
        target, EVIDENCE_GENERATION_NEXT, EVIDENCE_PACKAGE,
    )
    second_lane = second_delivery["lanes"]["observations"]
    assert second_lane["export_snapshot_id"] == historical_id
    assert second_lane["complete"] is True and second_lane["acked_row_count"] == 2
    con = sqlite3.connect(str(target))
    try:
        assert con.execute(
            "SELECT DISTINCT export_snapshot_id FROM cross_node_evidence_page_ack"
            " WHERE generation_id=?",
            (EVIDENCE_GENERATION_NEXT["generation_id"],),
        ).fetchall() == [(historical_id,)]
        assert con.execute(
            "SELECT count(*) FROM ipc_framework_observations"
        ).fetchone()[0] == 4
    finally:
        con.close()

    # Metadata is only a grouping hint. A historical payload whose envelope
    # is forged to the requested generation still fails the later digest check.
    forged_root = tmp_path / "forged-generation-metadata"
    forged_root.mkdir()
    forged_payload["generation"] = dict(EVIDENCE_GENERATION)
    (forged_root / historical_paths[0].name).write_text(
        json.dumps(forged_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    forged_target = _bus(tmp_path / "forged-metadata-target.sqlite3")
    forged = import_evidence_lanes(
        forged_root, forged_target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
        lane_allowlist=("observations",),
    )
    assert forged["status"] == "INVALID_LANE", forged
    assert forged["imported"] == 0
    assert _count(forged_target, "ipc_framework_observations") == 0


def test_import_rechecks_revocation_after_write_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _check_import_race_after_write_lock(
        tmp_path, monkeypatch, "revoke", "GENERATION_REVOKED_SKIPPED",
    )


def test_import_rechecks_newer_checkpoint_after_write_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _check_import_race_after_write_lock(
        tmp_path, monkeypatch, "newer", "STALE_GENERATION_SKIPPED",
    )


def _check_import_race_after_write_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    race: str, expected_status: str,
) -> None:
    source = _source(tmp_path / f"{race}-source.sqlite3", runs=1)
    lanes = tmp_path / f"{race}-lanes"
    export_evidence_lanes(
        source, lanes, EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE,
    )
    target = _bus(tmp_path / f"{race}-target.sqlite3")
    real_connect = sync.sqlite3.connect
    injected = False

    def _race_before_rw_connect(database, *args, **kwargs):
        nonlocal injected
        is_target_rw = (
            str(database) == str(target)
            and not kwargs.get("uri", False)
            and kwargs.get("isolation_level") is None
        )
        if not injected and is_target_rw:
            injected = True
            admin = real_connect(str(target))
            try:
                admin.execute(sync.CROSS_NODE_GENERATION_STATE_DDL)
                generation = (
                    EVIDENCE_GENERATION if race == "revoke"
                    else EVIDENCE_GENERATION_NEXT
                )
                admin.execute(
                    "INSERT INTO cross_node_generation_state "
                    "(generation_id,snapshot_sha256,checkpoint_seq,package_digest,"
                    "first_seen_at_ms,last_confirmed_at_ms,revoked_at_ms,revoke_reason) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (generation["generation_id"], generation["snapshot_sha256"],
                     generation["checkpoint_seq"], EVIDENCE_PACKAGE, 1000, 1000,
                     1234 if race == "revoke" else None,
                     "race-revoke" if race == "revoke" else None),
                )
                admin.commit()
            finally:
                admin.close()
        return real_connect(database, *args, **kwargs)

    monkeypatch.setattr(sync.sqlite3, "connect", _race_before_rw_connect)
    result = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
    )
    assert result["status"] == expected_status, result
    assert result["imported"] == 0
    assert _count(target, "ipc_framework_observations") == 0
    con = real_connect(str(target))
    try:
        if race == "revoke":
            saved = con.execute(
                "SELECT last_confirmed_at_ms,revoked_at_ms,revoke_reason "
                "FROM cross_node_generation_state WHERE generation_id=?",
                (EVIDENCE_GENERATION["generation_id"],),
            ).fetchone()
            assert saved == (1000, 1234, "race-revoke")
        else:
            assert con.execute(
                "SELECT count(*) FROM cross_node_generation_state WHERE generation_id=?",
                (EVIDENCE_GENERATION["generation_id"],),
            ).fetchone()[0] == 0
            assert con.execute(
                "SELECT revoked_at_ms FROM cross_node_generation_state WHERE generation_id=?",
                (EVIDENCE_GENERATION_NEXT["generation_id"],),
            ).fetchone()[0] is None
    finally:
        con.close()


def test_unrelated_historical_sidecar_does_not_poison_current_export(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path / "sidecar-source.sqlite3", runs=1)
    con = sqlite3.connect(str(source))
    try:
        con.execute(sync.CROSS_NODE_PROVENANCE_DDL)
        con.execute(
            "INSERT INTO cross_node_evidence_provenance "
            "(lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest,row_sha256) "
            "VALUES (?,?,?,?,?,?,?)",
            ("observations", "historical-only-not-exported",
             EVIDENCE_GENERATION_NEXT["generation_id"], SNAPSHOT_E2, CP + 1,
             "0x" + "9" * 64, "f" * 64),
        )
        con.commit()
    finally:
        con.close()

    lanes = tmp_path / "current-lanes"
    export_evidence_lanes(
        source, lanes, EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE,
    )
    payloads = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in lanes.glob("evidence_*.json")
    ]
    assert len(payloads) == 2
    assert all("provenance_conflict" not in payload for payload in payloads)
    target = _bus(tmp_path / "sidecar-target.sqlite3")
    imported = import_evidence_lanes(
        lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE,
    )
    assert imported["status"] == "IMPORTED", imported
    assert imported["imported"] == 2
    assert _count(target, "ipc_framework_observations") == 1
    assert _count(target, "ipc_closed_loop_receipts") == 1
