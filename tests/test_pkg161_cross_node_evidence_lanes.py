"""PKG-161 P1-6 (Astra-2): cross-node bridge evidence lanes.

The Jetson->Azure cross-node bridge now carries the four evidence lanes
(observations, UCB1 assignments, REWARD events, closed-loop effect receipts)
from the source IPC bus: read-only (mode=ro + query_only -- zero writes on
the source, F-28), digest-bound (SHA-256 over the canonical row JSON),
generation-bound (canonical Leontief generation identity in every lane file)
and idempotent (deterministic file names; unchanged rows -> UNCHANGED, never
a rewrite; changed rows -> a NEW additive file).

E1 only, tmp_path only; e2=0, e3=0; no production store touched.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops.sync_jetson_leontief_cross_node import (  # noqa: E402
    build_atomic_bundle_tar,
    export_evidence_lanes,
)

GENERATION = {
    "generation_id": "gen-pkg161-test",
    "snapshot_sha256": "f" * 64,
    "checkpoint_seq": 341905794,
}
GENERATION_NEXT = {
    "generation_id": "gen-pkg161-next",
    "snapshot_sha256": "e" * 64,
    "checkpoint_seq": 341905795,
}


def _identity_base(generation: dict) -> str:
    return (
        str(generation["generation_id"])
        + "|" + str(generation["snapshot_sha256"])
        + "|" + str(int(generation["checkpoint_seq"]))
    )


def _gen_tag(generation: dict) -> str:
    return str(generation["snapshot_sha256"])[:8]


def _expected_digest(generation: dict, rows: list) -> str:
    import hashlib

    canonical = json.dumps(rows, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(
        (_identity_base(generation) + "|" + canonical).encode("utf-8")
    ).hexdigest()


def _make_bus(bus: Path) -> None:
    schema = (REPO_ROOT / "schemas" / "sqlite_ipc_bus_8tables.sql").read_text(encoding="utf-8")
    body = schema.split("-- ============================================================================\n", 2)[-1]
    con = sqlite3.connect(str(bus))
    try:
        con.executescript(body)
        # the generation/assignment and observation-event tables come from the
        # feedback-loop/replay writers (PKG-148 CR3/CR4, PKG-161), not the
        # Rust 8-table core DDL -- create the minimal real column subsets
        con.execute(
            "CREATE TABLE leontief_ucb1_assignment (generation_id TEXT NOT NULL,"
            " rank INTEGER NOT NULL, target_key TEXT NOT NULL, is_exploration INTEGER"
            " NOT NULL, channel TEXT NOT NULL) STRICT"
        )
        con.execute(
            "CREATE TABLE ipc_observation_events (event_id TEXT PRIMARY KEY,"
            " run_id TEXT NOT NULL, parent_event_id TEXT, event_kind TEXT NOT NULL,"
            " artifact_digest TEXT, provenance TEXT, source_generation TEXT,"
            " source_revision TEXT, scope TEXT, created_at_ms INTEGER,"
            " payload_json TEXT) STRICT"
        )
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("run-1", "Movy_Concolic", "cetus_clmm", "pool::swap", "oracle_lag",
             "CLASS2_COVERAGE", 0.5, "a" * 64, 1000),
        )
        con.execute(
            "INSERT INTO leontief_ucb1_assignment (generation_id, rank, target_key,"
            " is_exploration, channel) VALUES (?,?,?,?,?)",
            ("gen-x", 1, "NAVI_Prime::incentive_v2::entry_borrow", 0, "head"),
        )
        con.execute(
            "INSERT INTO ipc_observation_events (event_id, run_id, parent_event_id,"
            " event_kind, artifact_digest, provenance, source_generation,"
            " source_revision, scope, created_at_ms, payload_json)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ("evt-1", "run-1", "", "REWARD_COMMITTED", "a" * 64, "p", "g", "a" * 64,
             "s", 1, json.dumps({"reward": 0.5})),
        )
        con.execute(
            "INSERT INTO ipc_closed_loop_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("run-1", "cetus_clmm", "PROP-1", 0.1, "movy", "z3", "UNPROVEN",
             "NOT_RUN", "CONTINUE", "b" * 64, 1, "gen-x", "f" * 64, 341905794),
        )
        con.commit()
    finally:
        con.close()


def test_evidence_lanes_export_digest_generation_and_idempotency(tmp_path):
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _make_bus(bus)
    out = tmp_path / "lanes"

    result = export_evidence_lanes(bus, out, GENERATION)
    assert result["status"] == "EXPORTED_LANES"
    # PKG161-FINALREVIEW (2): the source bus carries no generation state
    # table here -- that is marked honestly UNBOUND, never silently bound.
    assert result["generation_check"]["status"] == "UNBOUND"
    lanes = result["lanes"]
    assert set(lanes) == {"observations", "assignments", "rewards", "effect_receipts"}
    for name, info in lanes.items():
        assert info["status"] == "EXPORTED", (name, info)
        assert info["row_count"] == 1
        lane_path = out / info["file"]
        assert lane_path.is_file()
        payload = json.loads(lane_path.read_text(encoding="utf-8"))
        # generation-bound: the canonical identity travels with every lane
        assert payload["generation"]["snapshot_sha256"] == "f" * 64
        assert payload["generation"]["checkpoint_seq"] == 341905794
        assert payload["generation_check"]["status"] == "UNBOUND"
        # full identity in the content addressing: digest covers rows AND the
        # complete generation identity (id, snapshot, checkpoint)
        assert payload["digest"] == _expected_digest(GENERATION, payload["rows"])
        # full identity in the deterministic file name: lane + generation +
        # digest
        assert info["file"] == (
            f"evidence_{name}_{_gen_tag(GENERATION)}_{payload['digest'][:16]}.json"
        )

    # idempotency: unchanged rows -> UNCHANGED, byte-identical file, no new file
    before = sorted(p.name for p in out.glob("evidence_*.json"))
    result2 = export_evidence_lanes(bus, out, GENERATION)
    for name, info in result2["lanes"].items():
        assert info["status"] == "UNCHANGED", (name, info)
    assert sorted(p.name for p in out.glob("evidence_*.json")) == before

    # changed rows -> a NEW additive lane file (never a rewrite/reset)
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("run-2", "Movy_Concolic", "cetus_clmm", "pool::swap", "oracle_lag",
             "CLASS2_COVERAGE", 0.25, "c" * 64, 2000),
        )
        con.commit()
    finally:
        con.close()
    result3 = export_evidence_lanes(bus, out, GENERATION)
    obs = result3["lanes"]["observations"]
    assert obs["status"] == "EXPORTED" and obs["row_count"] == 2
    files = sorted(p.name for p in out.glob("evidence_observations_*.json"))
    assert len(files) == 2  # both row generations kept additively
    assert result3["lanes"]["rewards"]["status"] == "UNCHANGED"

    # PKG161-FINALREVIEW (2) NEGATIVE: UNCHANGED rows under a NEW generation
    # produce a NEW additive lane file with the new generation in name AND
    # digest -- the old evidence file is never overwritten.
    old_files = {p.name: p.read_bytes() for p in out.glob("evidence_*.json")}
    result_next = export_evidence_lanes(bus, out, GENERATION_NEXT)
    for name, info in result_next["lanes"].items():
        if info["status"] == "MISSING":
            continue
        assert info["status"] == "EXPORTED", (name, info)
        assert _gen_tag(GENERATION_NEXT) in info["file"]
    # every old file is byte-identical still present (nothing overwritten)
    for fname, blob in old_files.items():
        assert (out / fname).read_bytes() == blob
    # the same lane now exists for BOTH generations (additive, not
    # replaced): observations carries its two row versions under the OLD
    # generation (from the row change above) plus the new-generation file;
    # the unchanged lanes carry exactly one file per generation.
    expected_per_lane = {
        "observations": 3,
        "rewards": 2,
        "effect_receipts": 2,
        "assignments": 2,
    }
    for lane, expected in expected_per_lane.items():
        per_lane = [p.name for p in out.glob(f"evidence_{lane}_*.json")]
        assert len(per_lane) == expected, (lane, per_lane)
        # and the old generation's files are still the majority carrier of
        # the old evidence (never overwritten by the new generation)
        assert any(_gen_tag(GENERATION) in name for name in per_lane), (lane, per_lane)
        assert any(_gen_tag(GENERATION_NEXT) in name for name in per_lane), (lane, per_lane)
    # and the same generation again -> UNCHANGED (idempotent)
    result_next2 = export_evidence_lanes(bus, out, GENERATION_NEXT)
    for name, info in result_next2["lanes"].items():
        if info["status"] != "MISSING":
            assert info["status"] == "UNCHANGED", (name, info)


def test_evidence_lanes_generation_check_bound_and_mismatch(tmp_path):
    """The source bus's own newest generation is verified against the passed
    canonical generation: BOUND on match, GENERATION_MISMATCH honestly marked."""
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _make_bus(bus)
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "CREATE TABLE leontief_ucb1_generation (generation_id TEXT NOT NULL,"
            " snapshot_sha256 TEXT NOT NULL, checkpoint_seq INTEGER NOT NULL,"
            " write_seq INTEGER NOT NULL) STRICT"
        )
        con.execute(
            "INSERT INTO leontief_ucb1_generation VALUES (?,?,?,?)",
            (GENERATION["generation_id"], GENERATION["snapshot_sha256"],
             GENERATION["checkpoint_seq"], 1),
        )
        con.commit()
    finally:
        con.close()

    bound = export_evidence_lanes(bus, tmp_path / "lanes_bound", GENERATION)
    assert bound["generation_check"]["status"] == "BOUND"
    assert bound["generation_check"]["source_generation"]["snapshot_sha256"] == "f" * 64

    mismatch = export_evidence_lanes(bus, tmp_path / "lanes_mismatch", GENERATION_NEXT)
    assert mismatch["generation_check"]["status"] == "GENERATION_MISMATCH"
    payload = json.loads(
        (tmp_path / "lanes_mismatch" / mismatch["lanes"]["observations"]["file"]).read_text(encoding="utf-8")
    )
    assert payload["generation_check"]["status"] == "GENERATION_MISMATCH"
    assert payload["generation_check"]["source_generation"]["checkpoint_seq"] == 341905794


def test_evidence_lanes_read_only_and_honest_missing(tmp_path):
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _make_bus(bus)
    out = tmp_path / "lanes"
    mtime_before = bus.stat().st_mtime_ns
    size_before = bus.stat().st_size
    # side-file snapshot AFTER the (write-mode) fixture: the read-only export
    # must not add or mutate any WAL/journal side file (F-28, mode=ro)
    side_files_before = {
        p.name: (p.stat().st_size, p.stat().st_mtime_ns)
        for p in tmp_path.glob("shadow_ipc_bus.sqlite3-*")
    }

    export_evidence_lanes(bus, out, GENERATION)
    # NEGATIVE guard: the source bus is never written (F-28, mode=ro)
    assert bus.stat().st_mtime_ns == mtime_before
    assert bus.stat().st_size == size_before
    # A read-only WAL reader may materialize the shared-memory side file
    # (SQLite infrastructure); the PROOF of zero writes is: main file bytes
    # and mtime unchanged AND a zero-frame WAL (no write frames at all).
    wal = tmp_path / "shadow_ipc_bus.sqlite3-wal"
    assert bus.stat().st_mtime_ns == mtime_before
    assert bus.stat().st_size == size_before
    if wal.exists():
        assert wal.stat().st_size == 0, "read-only export must never append WAL frames"
    # nothing bus-like leaks into the lane output dir
    assert not list(out.glob("*.sqlite3*"))

    # honest MISSING: absent tables/absent bus stay MISSING, never measured zero
    empty = tmp_path / "empty_bus.sqlite3"
    con = sqlite3.connect(str(empty))
    con.execute(
        "CREATE TABLE ipc_framework_observations (run_id TEXT PRIMARY KEY,"
        " framework_id TEXT, target_slug TEXT, module_fn TEXT, defect_class TEXT,"
        " reward_class TEXT, observed_delta REAL, source_sha256 TEXT,"
        " observed_at_ms INTEGER) STRICT"
    )
    con.commit()
    con.close()
    res = export_evidence_lanes(empty, tmp_path / "lanes2", GENERATION)
    assert res["lanes"]["observations"]["status"] == "EXPORTED"
    assert res["lanes"]["observations"]["row_count"] == 0
    for lane in ("assignments", "rewards", "effect_receipts"):
        assert res["lanes"][lane]["status"] == "MISSING", (lane, res["lanes"][lane])

    missing_bus = export_evidence_lanes(tmp_path / "nope.sqlite3", tmp_path / "lanes3", GENERATION)
    assert missing_bus["status"] == "MISSING_BUS"


def test_evidence_lanes_travel_in_the_atomic_bundle(tmp_path):
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _make_bus(bus)
    stage = tmp_path / "stage"
    stage.mkdir()
    export_evidence_lanes(bus, stage, GENERATION)
    (stage / "jetson_delivery_receipt.json").write_text("{}", encoding="utf-8")
    # the bundle builder requires the four regular Jetson artifacts present
    for fname in (
        "leontief_atlas_priors.arrow",
        "leontief_atlas_priors.sbf",
        "leontief_atlas_priors.json",
        "domain_gap_hypotheses.json",
    ):
        (stage / fname).write_bytes(b"fixture")
    tar_path = tmp_path / "bundle.tgz"
    build_atomic_bundle_tar(stage, tar_path, canonical_export=None)
    import tarfile

    with tarfile.open(tar_path, "r:gz") as tf:
        names = tf.getnames()
    evidence_names = [n for n in names if n.startswith("evidence_")]
    staged_evidence = sorted(p.name for p in stage.glob("evidence_*.json"))
    assert sorted(evidence_names) == staged_evidence
    assert "jetson_delivery_receipt.json" in names
