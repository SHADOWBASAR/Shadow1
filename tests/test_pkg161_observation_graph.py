"""PKG-161 Stage C: ipc_framework_observations as a real event trigger.

Real fixtures: tiny framework source files (digest-bound), the REAL repo
move_rules.metta (PUMA reader), a real-schema Helix SQLite, tmp event/Ladybug
stores.  Ladybug work runs in isolated worker subprocesses (pybind11).  No
timer loops: every processing step in these tests is an explicit trigger.
Honesty: MISSING sources stay MISSING (never measured_zero); rewards only for
CLASS2_COVERAGE (E1 observation tier only).  F-28: tmp_path only.
E2=0, E3=0, full_loop_accepted=false.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

import pytest


def _require_working_ladybug_native() -> None:
    """Honest native prerequisite guard (no assertion is weakened or removed).

    LadybugDB loads its bundled native extension per interpreter.  A green,
    reproducible run requires the WORKTREE venv interpreter
    (C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv, Python 3.12, bundled
    _lbug.cp312-win_amd64.pyd) -- e.g.:

        C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv/Scripts/python.exe \
            -m pytest test_pkg161_observation_graph.py -q

    No LBUG_C_API_LIB_PATH is needed there.  On an interpreter whose bundled
    _lbug cannot load (e.g. system Python 3.13), the real Database open fails
    with 'Could not find lbug C API shared library'; such runs SKIP here with
    this exact remedy instead of failing confusingly mid-suite.  Alternatively
    set LBUG_C_API_LIB_PATH to a shared lbug library built for that
    interpreter (LBUG_LIB_KIND=shared scripts/download_lbug.sh).
    """
    import tempfile
    from pathlib import Path

    try:
        import ladybug

        probe = Path(tempfile.mkdtemp(prefix="pkg_lbug_probe_")) / "probe.lbug"
        db = ladybug.Database(str(probe))
        db.close()
    except Exception as exc:  # pragma: no cover - environment prerequisite
        pytest.skip(
            "LadybugDB native prerequisite unavailable in this interpreter "
            f"({type(exc).__name__}: {exc}). Reproducible green run: "
            "C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv/Scripts/python.exe "
            "-m pytest test_pkg161_observation_graph.py -q (Python 3.12 worktree venv, "
            "bundled _lbug; or set LBUG_C_API_LIB_PATH to a valid lbug shared "
            "library for this interpreter).  NOTE: on such a skip pytest exits "
            "with code 5 (NO_TESTS_RAN) -- the expected, clearly distinguishable "
            "prerequisite signal, never a silent green.",
            allow_module_level=True,
        )


_require_working_ladybug_native()

REPO_ROOT = Path(__file__).resolve().parents[1]

from edge_memory.sync_unified_multi_graph import (
    _pkg161_helix_novelty_probe,
    process_framework_observation_event,
    process_pending_framework_observation_events,
    project_framework_observation_arrow_wal,
)
from src.sui_audit_workflow.scheduler import (
    EventResetUcbBandit,
    load_persistent_bandit_state,
    persistent_bandit_state_summary,
)
from src.sui_audit_workflow.unified_math_prob_core import (
    resolve_thompson_worker_mode,
    select_persistent_worker_arms,
)

UCB_STATE_NAME = "persistent_bandit_state.json"


def _ucb_summary(ipc: Path) -> dict:
    payload = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    return persistent_bandit_state_summary(payload)

BUS_NAME = "shadow_ipc_bus.sqlite3"


def _write_observation(ipc_dir: Path, source: Path, *, run_id: str, reward: str,
                       delta: float, target: str = "cetus_clmm",
                       module_fn: str = "pool::swap") -> None:
    import hashlib

    res = project_framework_observation_arrow_wal(
        ipc_dir,
        {
            "run_id": run_id,
            "framework_id": "Movy_Concolic",
            "target_slug": target,
            "module_fn": module_fn,
            "defect_class": "oracle_lag",
            "reward_class": reward,
            "observed_delta": delta,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "observed_at_ms": int(time.time() * 1000),
        },
        source_path=source,
    )
    assert res["status"] == "OBSERVATION_PROJECTED", res


def _events(bus: Path) -> list[tuple]:
    con = sqlite3.connect("file:" + str(bus) + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        return con.execute(
            "SELECT event_id, run_id, parent_event_id, event_kind FROM ipc_observation_events"
            " ORDER BY created_at_ms, event_id"
        ).fetchall()
    finally:
        con.close()


def _depth_counts(memory_dir: Path) -> dict:
    env = dict(os.environ)
    env.pop("SHADOW_LADYBUG_CPG_DB_PATH", None)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    code = (
        "import json, sys\n"
        "sys.path.insert(0, r'" + str(REPO_ROOT) + "')\n"
        "from edge_memory.ladybug_graph_engine import LadybugGraphEngine\n"
        "eng = LadybugGraphEngine(r'" + str(memory_dir / "ladybug_cpg_depth_v1.lbug") + "', read_only=True, max_num_threads=1)\n"
        "try:\n"
        "    state = eng.read_cpg_depth_state()\n"
        "    episodes = eng._exec('MATCH (e:SophiaEpisode) RETURN e.episode_id, e.verdict, e.is_stale, e.source_revision ORDER BY e.episode_id')\n"
        "finally:\n"
        "    eng.close()\n"
        "print(json.dumps({'counts': state['counts'], 'episodes': episodes}))\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], env=env, cwd=str(REPO_ROOT),
                          capture_output=True, text=True, timeout=240)
    assert proc.returncode == 0, proc.stderr[-1500:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _make_helix(db: Path, node_id: str) -> None:
    con = sqlite3.connect(str(db))
    try:
        con.execute("CREATE TABLE IF NOT EXISTS helix_nodes (node_id TEXT PRIMARY KEY, node_kind TEXT NOT NULL, protocol TEXT NOT NULL, channel TEXT NOT NULL, hdc_hv64 BLOB NOT NULL, updated_at_ms INTEGER NOT NULL) STRICT")
        con.execute("INSERT OR IGNORE INTO helix_nodes VALUES (?,?,?,?,?,?)",
                    (node_id, "DualGraphNode", "cetus_clmm", "DualGraph", b"\x00" * 8, int(time.time() * 1000)))
        con.commit()
    finally:
        con.close()


# ---------------------------------------------------------------------------
# 1. full event chain: Observation -> GRAPH_COMMIT -> REWARD_COMMITTED + dedup
# ---------------------------------------------------------------------------
def test_observation_event_chain_and_idempotent_dedup(tmp_path, monkeypatch):
    # Pin the Neo4j probe to a guaranteed-unreachable endpoint so the honest
    # MISSING assertion is environment-independent (a parallel track may run
    # a local Neo4j on :17687 -- the probe must then report PRESENT, which
    # this test deliberately does not depend on).
    monkeypatch.setenv("SHADOW_NEO4J_BOLT_URI", "bolt://127.0.0.1:1")
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "framework_v1.py"
    source.write_text("# movy concolic run output\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-161-a", reward="CLASS2_COVERAGE", delta=0.5)
    bus = ipc / BUS_NAME

    res = process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-161-a")
    assert res["status"] == "PROCESSED", res
    assert res["finding"]["verdict"] == "E1_CANDIDATE"
    assert res["finding"]["observed_delta"] == 0.5
    assert res["reward_kind"] == "REWARD_COMMITTED"
    assert res["evidence_tier"] == "E1_OBSERVATION_ONLY"

    events = _events(bus)
    kinds = [e[3] for e in events]
    assert kinds.count("OBSERVATION_INGESTED") == 1
    assert kinds.count("GRAPH_COMMIT") == 1
    assert kinds.count("REWARD_COMMITTED") == 1
    ingress = [e for e in events if e[3] == "OBSERVATION_INGESTED"][0]
    graph_commit = [e for e in events if e[3] == "GRAPH_COMMIT"][0]
    assert graph_commit[2] == ingress[0]  # parent_event_id chain
    assert graph_commit[1] == "run-161-a"

    commit = res["ladybug_commit"]
    assert commit["ok"] is True and commit["committed_generation"] >= 1
    assert commit["receipt_id"].startswith("DEPTH-")
    state = _depth_counts(mem)
    assert state["counts"]["sophia_episodes"] == 1
    assert state["episodes"][0][1] == "E1_CANDIDATE"

    # Reader effects: graphnosis engram updated, PUMA real rule set loaded,
    # helix/neo4j honestly MISSING (no measured_zero claims).
    assert res["store_effects"]["graphnosis"]["status"] == "UPDATED"
    assert res["store_effects"]["graphnosis_reader"]["status"] == "PRESENT"
    assert res["store_effects"]["graphnosis_reader"]["nodes"] >= 1
    assert res["store_effects"]["puma_reader"]["status"] == "PRESENT"
    assert res["store_effects"]["puma_reader"]["metta_rules"] > 0
    assert res["store_effects"]["helix_novelty"]["status"] == "MISSING"
    assert res["store_effects"]["neo4j"]["status"] == "MISSING"
    assert res["store_effects"]["sophia_productive_store"]["status"] == "UNTOUCHED"

    # PKG161-REREVIEW (2): real forwarding into the persistent Event-Reset UCB
    # via the canonical consumer -- verified outcome => real pull + posterior.
    assert res["assignment_id"] == "OBS-run-161-a"
    # PKG161-CODERABBIT-TRIAGE (package digest): the bandit package digest
    # is the STABLE framework identity key, NOT the per-run output digest
    # (source_sha256) -- a per-run digest reset the arm generation on every
    # event and failed closed on the second verified commit.
    import hashlib as _hl
    assert res["package_digest"] == _hl.sha256(
        b"pkg161-observation-arm|Movy_Concolic"
    ).hexdigest()
    assert res["package_digest"] != res["finding"]["source_sha256"]
    assert res["outcome_verified"] is True
    fwd = res["reward_forwarding"]
    assert fwd["events_total"] == 1
    assert fwd["tallies"]["committed"] == 1
    assert fwd["arms"]["Movy_Concolic"]["pulls"] >= 1.0
    summary = _ucb_summary(ipc)
    assert summary["valid"] is True
    assert summary["pulls_total"] >= 1.0
    assert summary["verified_pulls_total"] >= 1
    assert summary["thompson_posterior_mass"] > 0.0
    state_path = ipc / UCB_STATE_NAME
    arm = load_persistent_bandit_state(state_path)["arms"]["Movy_Concolic"]
    assert arm["pulls"] >= 1.0 and arm["thompson_alpha"] == 0.5

    # Cross-component SSOT proof: the exact Observation reward state opens the
    # production Thompson gate and drives persistent worker selection.
    thompson_env = {"SHADOW_ENABLE_THOMPSON_WORKERS": "1"}
    gate = resolve_thompson_worker_mode(str(state_path), env=thompson_env)
    assert gate["thompson_workers_enabled"] is True
    bandit = EventResetUcbBandit(state_path=str(state_path))
    selected = select_persistent_worker_arms(
        bandit, 1, rng_seed=7, env=thompson_env, state_path=str(state_path)
    )
    assert selected["selection"][0]["arm_id"] == "Movy_Concolic"

    # Idempotent dedup: replaying the consumed event writes NOTHING new --
    # neither events, nor episodes, NOR a second persistent reward (the
    # canonical assignment-idempotency guarantees no double pull).
    before_events = len(events)
    before_summary = _ucb_summary(ipc)
    again = process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-161-a")
    assert again["status"] == "DUPLICATE"
    assert "ladybug_commit" not in again
    assert len(_events(bus)) == before_events
    state2 = _depth_counts(mem)
    assert state2["counts"]["sophia_episodes"] == 1
    after_summary = _ucb_summary(ipc)
    assert after_summary == before_summary  # replay: no double reward/pull


# ---------------------------------------------------------------------------
# 2. anti-fabrication: non-evidence outcomes withhold the reward
# ---------------------------------------------------------------------------
def test_reward_withheld_for_timeout(tmp_path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "framework_timeout.py"
    source.write_text("# timed out movy run\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-161-t", reward="TIMEOUT", delta=0.0)
    res = process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-161-t"
    )
    assert res["status"] == "PROCESSED"
    assert res["finding"]["verdict"] == "UNPROVEN"
    assert res["finding"]["observed_delta"] == 0.0
    assert res["reward_kind"] == "REWARD_WITHHELD"
    kinds = [e[3] for e in _events(ipc / BUS_NAME)]
    assert "REWARD_COMMITTED" not in kinds and "REWARD_WITHHELD" in kinds
    # Canonical persistent state records the ungrounded outcome WITHOUT any
    # pull, reward or posterior (nothing fabricated).
    payload = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    summary = persistent_bandit_state_summary(payload)
    assert summary["valid"] is False
    assert summary["pulls_total"] == 0.0 and summary["verified_pulls_total"] == 0
    assert payload["committed_assignments"]["OBS-run-161-t"]["status"] == "ungrounded_no_reward"


# ---------------------------------------------------------------------------
# 3. V1->V2 upgrade invalidation (same target, new source revision)
# ---------------------------------------------------------------------------
def test_graph_commit_failure_fail_closed_and_retryable(tmp_path, monkeypatch):
    """PKG161-REREVIEW (1): a failed worker commit must write no follow-up
    events, no PROCESSED state and no reward; an explicit retry then succeeds
    exactly once (no reward from the failed first attempt)."""
    import edge_memory.sync_unified_multi_graph as sumg

    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "framework_flaky.py"
    source.write_text("# flaky worker fixture\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-flaky", reward="CLASS2_COVERAGE", delta=0.5)
    bus = ipc / BUS_NAME

    calls = {"n": 0}
    real_worker = sumg._run_pkg160_depth_worker

    def flaky_worker(op, payload):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"ok": False, "status": "SUBPROC_EXIT_1", "error": "simulated worker crash"}
        return real_worker(op, payload)

    monkeypatch.setattr(sumg, "_run_pkg160_depth_worker", flaky_worker)

    first = process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-flaky")
    assert first["ok"] is False
    assert first["status"] == "GRAPH_COMMIT_FAILED"
    assert first["ladybug_commit"]["status"] == "SUBPROC_EXIT_1"
    kinds = [e[3] for e in _events(bus)]
    assert kinds == ["OBSERVATION_INGESTED"]  # no GRAPH_COMMIT, no reward event
    # No PROCESSED state and no persistent reward from the failed attempt.
    assert not (ipc / UCB_STATE_NAME).exists()

    second = process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-flaky")
    assert second["status"] in ("PROCESSED", "REPROCESSED")
    assert second["reward_kind"] == "REWARD_COMMITTED"
    summary = _ucb_summary(ipc)
    assert summary["pulls_total"] == 1.0  # exactly one pull: from the retry only
    assert summary["verified_pulls_total"] == 1
    kinds2 = [e[3] for e in _events(bus)]
    assert kinds2.count("GRAPH_COMMIT") == 1 and kinds2.count("REWARD_COMMITTED") == 1


def test_v1v2_upgrade_invalidates_prior_episode(tmp_path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    v1 = tmp_path / "framework_v1.py"
    v1.write_text("# v1 output\n", encoding="utf-8")
    v2 = tmp_path / "framework_v2.py"
    v2.write_text("# v2 output (upgraded package)\n", encoding="utf-8")
    _write_observation(ipc, v1, run_id="run-161-v1", reward="CLASS2_COVERAGE", delta=0.25)
    _write_observation(ipc, v2, run_id="run-161-v2", reward="CLASS2_COVERAGE", delta=0.75)

    first = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-161-v1")
    assert first["status"] == "PROCESSED"
    assert first["ladybug_commit"]["ok"] is True, first["ladybug_commit"]
    assert first["ladybug_commit"]["episodes_invalidated_v1v2"] == 0
    second = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-161-v2")
    assert second["status"] == "PROCESSED"
    assert second["ladybug_commit"]["ok"] is True, second["ladybug_commit"]
    assert second["ladybug_commit"]["episodes_invalidated_v1v2"] == 1

    state = _depth_counts(mem)
    assert state["counts"]["sophia_episodes"] == 2
    stale = {e[0]: e[2] for e in state["episodes"]}
    assert all(bool(v) for v in stale.values()) is False  # not everything stale
    # The V1 episode (older source revision) is invalidated, V2 stays live.
    v1_rev = first["finding"]["source_revision"]
    v2_rev = second["finding"]["source_revision"]
    by_rev = {e[3]: e[2] for e in state["episodes"]}
    assert by_rev[v1_rev] in (True, 1)
    assert by_rev[v2_rev] in (False, 0, None)


# ---------------------------------------------------------------------------
# 4. Helix novelty reader effect (real schema) + honest MISSING
# ---------------------------------------------------------------------------
def test_helix_novelty_probe(tmp_path):
    db = tmp_path / "helix_graph_vector.sqlite3"
    assert _pkg161_helix_novelty_probe(db, "cetus_clmm", "OBS-X")["status"] == "MISSING"
    _make_helix(db, "OBS-SEEN")
    seen = _pkg161_helix_novelty_probe(db, "cetus_clmm", "OBS-SEEN")
    assert seen["status"] == "PRESENT" and seen["prior_matches"] == 1 and seen["novel"] is False
    novel = _pkg161_helix_novelty_probe(db, "cetus_clmm", "OBS-NEW")
    assert novel["status"] == "PRESENT" and novel["prior_matches"] == 0 and novel["novel"] is True


# ---------------------------------------------------------------------------
# 5. missing observation stays MISSING; bounded drain is idempotent
# ---------------------------------------------------------------------------
def test_missing_observation_and_bounded_drain(tmp_path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    bus = ipc / BUS_NAME

    missing = process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-none")
    assert missing["status"] == "MISSING" and missing["ok"] is False

    source = tmp_path / "f.py"
    source.write_text("# drain fixture\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-d1", reward="UNPROVEN", delta=0.0)
    source2 = tmp_path / "f2.py"
    source2.write_text("# drain fixture 2\n", encoding="utf-8")
    _write_observation(ipc, source2, run_id="run-d2", reward="CLASS3_REFUTED", delta=0.0)

    drain1 = process_pending_framework_observation_events(bus, mem, ipc_dir=ipc, limit=8)
    assert drain1["status"] == "DRAINED" and drain1["processed"] == 2
    drain2 = process_pending_framework_observation_events(bus, mem, ipc_dir=ipc, limit=8)
    assert drain2["processed"] == 0  # every event consumed exactly once
    kinds = [e[3] for e in _events(bus)]
    assert kinds.count("OBSERVATION_INGESTED") == 2
    assert kinds.count("GRAPH_COMMIT") == 2
    assert kinds.count("REWARD_WITHHELD") == 2  # UNPROVEN + REFUTED withhold rewards
    state = _depth_counts(mem)
    assert state["counts"]["sophia_episodes"] == 2
    # Drain forwarded both ungrounded outcomes canonically: recorded, zero pulls.
    summary = _ucb_summary(ipc)
    assert summary["pulls_total"] == 0.0 and summary["verified_pulls_total"] == 0
    payload = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert payload["committed_assignments"]["OBS-run-d1"]["status"] == "ungrounded_no_reward"
    assert payload["committed_assignments"]["OBS-run-d2"]["status"] == "ungrounded_no_reward"

# ---------------------------------------------------------------------------
# PKG161-CODERABBIT-TRIAGE: V1/V2 ordering, stable package digest,
# store-effects-before-PROCESSED
# ---------------------------------------------------------------------------
def _project_observation_explicit(ipc_dir: Path, source: Path, *, run_id: str, reward: str,
                                  delta: float, observed_at_ms: int) -> None:
    import hashlib

    res = project_framework_observation_arrow_wal(
        ipc_dir,
        {
            "run_id": run_id,
            "framework_id": "Movy_Concolic",
            "target_slug": "cetus_clmm",
            "module_fn": "pool::swap",
            "defect_class": "oracle_lag",
            "reward_class": reward,
            "observed_delta": delta,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "observed_at_ms": observed_at_ms,
        },
        source_path=source,
    )
    assert res["status"] == "OBSERVATION_PROJECTED", res


def test_late_processed_older_v1_does_not_invalidate_newer_v2(tmp_path):
    """PKG161-CODERABBIT-TRIAGE (v1/v2 ordering): episodes are ordered by the
    OBSERVATION time, so a later-processed older V1 event must never mark a
    newer V2 episode of the same target as stale."""
    import time as _time

    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    base_ms = int(_time.time() * 1000)
    v1 = tmp_path / "late_v1.py"
    v1.write_text("# late processed older output\n", encoding="utf-8")
    v2 = tmp_path / "late_v2.py"
    v2.write_text("# newer output processed first\n", encoding="utf-8")
    _project_observation_explicit(
        ipc, v1, run_id="run-late-v1", reward="CLASS2_COVERAGE", delta=0.25,
        observed_at_ms=base_ms - 10_000,
    )
    _project_observation_explicit(
        ipc, v2, run_id="run-late-v2", reward="CLASS2_COVERAGE", delta=0.75,
        observed_at_ms=base_ms,
    )

    # process the NEWER observation first
    second = process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-late-v2"
    )
    assert second["status"] == "PROCESSED"
    assert second["ladybug_commit"]["episodes_invalidated_v1v2"] == 0

    # the OLDER V1 event is processed late; under the old revision-only
    # invalidation it marked the newer V2 episode stale (negative case).
    first = process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-late-v1"
    )
    assert first["status"] == "PROCESSED"
    assert first["ladybug_commit"]["ok"] is True
    assert first["ladybug_commit"]["episodes_invalidated_v1v2"] == 0

    # PKG161-CROSS-TRACK (late-V1 withhold): the late older V1 event neither
    # registers nor rewards -- it stays REWARD_WITHHELD/stale behind the
    # committed newer V2 observation (exactly one pull in total, from V2).
    assert first["reward_kind"] == "REWARD_WITHHELD"
    assert first["stale_observation"] is True
    assert first["reward_forwarding"]["status"] == "withheld_stale_observation"
    summary = _ucb_summary(ipc)
    assert summary["pulls_total"] == 1.0
    assert summary["verified_pulls_total"] == 1

    state = _depth_counts(mem)
    v1_rev = first["finding"]["source_revision"]
    v2_rev = second["finding"]["source_revision"]
    by_rev = {e[3]: e[2] for e in state["episodes"]}
    assert by_rev[v1_rev] in (False, 0, None)
    assert by_rev[v2_rev] in (False, 0, None)


def test_second_verified_commit_same_framework_accumulates_without_reset(tmp_path):
    """PKG161-CODERABBIT-TRIAGE (package digest): a second verified event of
    the SAME framework with a different per-run output digest must
    accumulate in the bandit instead of failing closed as a stale digest."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    src_a = tmp_path / "digest_a.py"
    src_a.write_text("# output a\n", encoding="utf-8")
    src_b = tmp_path / "digest_b.py"
    src_b.write_text("# output b (different run digest)\n", encoding="utf-8")
    _write_observation(ipc, src_a, run_id="run-acc-1", reward="CLASS2_COVERAGE", delta=0.5)
    _write_observation(ipc, src_b, run_id="run-acc-2", reward="CLASS2_COVERAGE", delta=0.5)

    first = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-acc-1")
    assert first["status"] == "PROCESSED"
    # NEGATIVE vs old behaviour: the per-run output digest made this second
    # commit raise ValueError (stale package digest) or reset the arm.
    second = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-acc-2")
    assert second["status"] == "PROCESSED"
    assert second["reward_forwarding"]["tallies"]["committed"] == 1
    assert second["package_digest"] == first["package_digest"]
    state_path = ipc / UCB_STATE_NAME
    arm = load_persistent_bandit_state(state_path)["arms"]["Movy_Concolic"]
    assert arm["pulls"] == 2.0
    assert arm["reset_count"] == 0


def test_store_effect_failure_leaves_event_unprocessed_and_retryable(tmp_path, monkeypatch):
    """PKG161-CODERABBIT-TRIAGE (store effects before PROCESSED): a failing
    required store effect must leave the event WITHOUT the PROCESSED marker
    so an explicit retry can complete the full chain exactly once."""
    import edge_memory.sync_unified_multi_graph as sumg

    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "fx.py"
    source.write_text("# store effect fixture\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-fx", reward="CLASS2_COVERAGE", delta=0.5)
    bus = ipc / BUS_NAME

    def failing_update(memory_dir, finding):
        raise RuntimeError("simulated graphnosis store failure")

    monkeypatch.setattr(sumg, "_pkg161_graphnosis_update", failing_update)
    # NEGATIVE vs old behaviour: the PROCESSED marker (and the follow-up
    # events) were committed BEFORE the store effects ran.
    with pytest.raises(RuntimeError, match="simulated graphnosis"):
        process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-fx")

    con = sqlite3.connect("file:" + str(bus) + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        state = con.execute(
            "SELECT status FROM ipc_observation_event_state"
        ).fetchall()
    finally:
        con.close()
    assert state == []  # no PROCESSED marker from the failed attempt
    kinds = [e[3] for e in _events(bus)]
    assert "GRAPH_COMMIT" not in kinds

    monkeypatch.undo()
    retry = process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-fx")
    assert retry["status"] in ("PROCESSED", "REPROCESSED")
    assert retry["store_effects"]["graphnosis"]["status"] == "UPDATED"
    summary = _ucb_summary(ipc)
    assert summary["pulls_total"] == 1.0  # exactly one pull from the retry

def test_superseded_generation_is_withheld_not_crashing(tmp_path):
    """PKG161-CROSS-TRACK (generation safety): if the arm was already moved to
    a NEWER package generation by its owner (planner), a result commit from a
    superseded digest is withheld honestly instead of crashing the chain or
    rolling the generation back via re-registration."""
    from src.sui_audit_workflow.scheduler import EventResetUcbBandit

    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "gen.py"
    source.write_text("# superseded generation output\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-superseded", reward="CLASS2_COVERAGE", delta=0.5)

    # the planner already moved the arm to a different (newer) generation
    state_path = ipc / UCB_STATE_NAME
    bandit = EventResetUcbBandit(state_path=str(state_path))
    bandit.register_arm("Movy_Concolic", package_digest="f" * 64)
    bandit.save_state(str(state_path))

    res = process_framework_observation_event(ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-superseded")
    assert res["status"] == "PROCESSED"
    assert res["reward_kind"] == "REWARD_WITHHELD"
    assert res["reward_forwarding"]["status"] == "withheld_stale_generation"
    assert res["reward_forwarding"]["arm_registration"]["status"] == "generation_mismatch"
    # the arm keeps its planner-set generation; no pull was added
    arm = load_persistent_bandit_state(state_path)["arms"]["Movy_Concolic"]
    assert arm["package_digest"] == "f" * 64
    assert arm["pulls"] == 0.0

# ---------------------------------------------------------------------------
# PKG161-ASTRA-FINAL: crash between reward persistence and completion
# ---------------------------------------------------------------------------
def test_crash_between_reward_persistence_and_completion_retries_clean(tmp_path, monkeypatch):
    """A crash AFTER the bandit replay (reward persisted) but BEFORE the
    REWARD_APPLIED/PROCESSED completion phase must leave the event clearly
    retryable (no PROCESSED marker, honest pending_apply intent in the
    outbox) and the retry must complete WITHOUT a double pull."""
    import edge_memory.sync_unified_multi_graph as sumg

    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "crash.py"
    source.write_text("# crash window fixture\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-crash", reward="CLASS2_COVERAGE", delta=0.5)
    bus = ipc / BUS_NAME

    calls = {"n": 0}
    real_finalize = sumg._pkg161_observation_reward_finalize

    def crashing_finalize(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            # simulated crash exactly between reward persistence (replay)
            # and the completion phase (REWARD_APPLIED + PROCESSED)
            raise RuntimeError("simulated crash after reward persistence")
        real_finalize(**kwargs)

    monkeypatch.setattr(sumg, "_pkg161_observation_reward_finalize", crashing_finalize)
    with pytest.raises(RuntimeError, match="simulated crash after reward persistence"):
        process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-crash")

    # crash window: NO PROCESSED marker -> the event stays retryable
    con = sqlite3.connect("file:" + str(bus) + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        states = con.execute("SELECT status FROM ipc_observation_event_state").fetchall()
        reward_payload = con.execute(
            "SELECT payload_json FROM ipc_observation_events WHERE event_kind='REWARD_COMMITTED'"
        ).fetchone()[0]
    finally:
        con.close()
    assert states == []
    # the outbox intent is honest: pending_apply, not a claimed completion
    assert "pending_apply" in reward_payload
    # the reward itself IS already persisted (exactly one pull so far)
    summary_mid = _ucb_summary(ipc)
    assert summary_mid["pulls_total"] == 1.0

    # retry completes the chain; the idempotent replay never double-pulls
    monkeypatch.undo()
    retry = process_framework_observation_event(bus, mem, ipc_dir=ipc, run_id="run-crash")
    assert retry["status"] in ("PROCESSED", "REPROCESSED")
    summary_after = _ucb_summary(ipc)
    assert summary_after["pulls_total"] == 1.0  # NEGATIVE: no double pull
    assert summary_after["verified_pulls_total"] == 1
    kinds = [e[3] for e in _events(bus)]
    assert kinds.count("REWARD_COMMITTED") == 1
    # the completion evidence lives in the PROCESSED state detail (the events
    # table enforces a fixed event_kind CHECK -- no new kind is invented)
    con_fin = sqlite3.connect("file:" + str(bus) + "?mode=ro", uri=True)
    try:
        con_fin.execute("PRAGMA query_only=ON")
        status_row, detail_json = con_fin.execute(
            "SELECT status, detail FROM ipc_observation_event_state"
            " WHERE status='PROCESSED'"
        ).fetchone()
    finally:
        con_fin.close()
    assert status_row == "PROCESSED"
    final = json.loads(detail_json)
    assert final["reward_applied"] is True
    # the retry's replay is the canonical duplicate: counted, never re-applied
    tallies = final["reward_forward"]["tallies"]
    assert tallies.get("duplicate_no_double_count", 0) >= 1 or tallies.get("committed", 0) >= 1


# ---------------------------------------------------------------------------
# PKG161-FINAL-RACE: atomic reward decision under exactly ONE lock
# ---------------------------------------------------------------------------
def _race_setup(tmp_path, *, run_old: str, run_new: str, base_ms: int):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem_old = tmp_path / "mem_old"
    mem_old.mkdir()
    mem_new = tmp_path / "mem_new"
    mem_new.mkdir()
    v_old = tmp_path / "race_old.py"
    v_old.write_text("# older observation output\n", encoding="utf-8")
    v_new = tmp_path / "race_new.py"
    v_new.write_text("# newer observation output\n", encoding="utf-8")
    _project_observation_explicit(
        ipc, v_old, run_id=run_old, reward="CLASS2_COVERAGE", delta=0.25,
        observed_at_ms=base_ms - 10_000,
    )
    _project_observation_explicit(
        ipc, v_new, run_id=run_new, reward="CLASS2_COVERAGE", delta=0.75,
        observed_at_ms=base_ms,
    )
    return ipc, mem_old, mem_new


def _run_with_head_start(monkeypatch, ipc, mem_first, run_first, mem_second, run_second):
    """Force the exact pre-fix interleaving: the first event is INSIDE the
    reward decision (lock held) while the second event starts and must block
    on the same lock instead of reading the staleness state concurrently."""
    import threading
    import time as _time

    import edge_memory.sync_unified_multi_graph as sumg

    real_read = sumg._pkg161_newer_committed_observation_ms
    first_inside = threading.Event()
    release = threading.Event()

    def patched_read(bus_path, framework_id):
        if not first_inside.is_set():
            first_inside.set()
            # hold the decision lock until the parallel second event has
            # started and blocked on the very same lock
            release.wait(timeout=30)
        return real_read(bus_path, framework_id)

    monkeypatch.setattr(sumg, "_pkg161_newer_committed_observation_ms", patched_read)

    results: dict = {}

    def _first():
        results["first"] = process_framework_observation_event(
            ipc / BUS_NAME, mem_first, ipc_dir=ipc, run_id=run_first
        )

    def _second():
        results["second"] = process_framework_observation_event(
            ipc / BUS_NAME, mem_second, ipc_dir=ipc, run_id=run_second
        )

    t_first = threading.Thread(target=_first)
    t_first.start()
    assert first_inside.wait(timeout=60), "first event never entered the reward decision"
    t_second = threading.Thread(target=_second)
    t_second.start()
    _time.sleep(1.0)  # second event is now blocked on the reward lock
    release.set()
    t_first.join(timeout=240)
    t_second.join(timeout=240)
    assert not t_first.is_alive() and not t_second.is_alive()
    return results


def test_parallel_v1_v2_only_newer_is_rewarded(tmp_path, monkeypatch):
    """PKG161-FINAL-RACE (V1/V2 barrier): with the decision+outbox phase
    atomic under ONE lock, a parallel older V1 can never slip past the
    staleness gate while V2 is committing -- only the newer V2 rewards."""
    import time as _time

    ipc, mem_old, mem_new = _race_setup(
        tmp_path, run_old="race-v1", run_new="race-v2", base_ms=int(_time.time() * 1000)
    )
    # head start for the NEWER event: it enters the decision first
    results = _run_with_head_start(
        monkeypatch, ipc, mem_new, "race-v2", mem_old, "race-v1"
    )
    assert results["first"]["status"] == "PROCESSED"
    assert results["first"]["reward_kind"] == "REWARD_COMMITTED"
    assert results["second"]["status"] == "PROCESSED"
    # NEGATIVE vs pre-lock behaviour: the older V1 used to pass the staleness
    # check concurrently and was rewarded too (double reward).
    assert results["second"]["reward_kind"] == "REWARD_WITHHELD"
    assert results["second"]["reward_forwarding"]["status"] == "withheld_stale_observation"
    summary = _ucb_summary(ipc)
    assert summary["pulls_total"] == 1.0
    assert summary["verified_pulls_total"] == 1


def test_parallel_registration_and_replay_no_lost_update(tmp_path, monkeypatch):
    """PKG161-FINAL-RACE (registration/replay): two concurrent FIRST
    observations of the same framework serialize on the same lock -- exactly
    one canonical registration, both rewards accumulate, no reset, no lost
    update."""
    import time as _time

    ipc, mem_old, mem_new = _race_setup(
        tmp_path, run_old="reg-r1", run_new="reg-r2", base_ms=int(_time.time() * 1000)
    )
    results = _run_with_head_start(
        monkeypatch, ipc, mem_old, "reg-r1", mem_new, "reg-r2"
    )
    assert results["first"]["status"] == "PROCESSED"
    assert results["second"]["status"] == "PROCESSED"
    # the older r1 decided first (legitimate sequential order), the newer r2
    # follows: BOTH rewards are legitimate here -- the invariant is that they
    # were applied SERIALLY (one registration, accumulated pulls, no reset).
    assert results["first"]["reward_kind"] == "REWARD_COMMITTED"
    assert results["second"]["reward_kind"] == "REWARD_COMMITTED"
    registrations = {
        results["first"]["reward_forwarding"]["arm_registration"]["status"],
        results["second"]["reward_forwarding"]["arm_registration"]["status"],
    }
    # NEGATIVE vs pre-lock behaviour: both concurrent first events registered
    # (and their saves could drop each other's committed assignment).
    assert registrations == {"registered", "already_registered"}
    state_path = ipc / UCB_STATE_NAME
    arm = load_persistent_bandit_state(state_path)["arms"]["Movy_Concolic"]
    assert arm["pulls"] == 2.0
    assert arm["reset_count"] == 0
    assert arm["thompson_alpha"] == 1.0  # 0.25 + 0.75, nothing lost
    payload = load_persistent_bandit_state(state_path)
    assert "OBS-reg-r1" in payload["committed_assignments"]
    assert "OBS-reg-r2" in payload["committed_assignments"]



