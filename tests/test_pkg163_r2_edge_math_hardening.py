"""PKG163-SDOA-R2 edge/math hardening focused regression tests (2026-12-29).

Covers the six open R2 findings closed by task PKG163-SDOA-R2-EDGE-MATH-HARDENING:

4.  the CONFIGURED durable outbox directory (SHADOW_DURABLE_OUTBOX_ROOT) is
    validated by the shared realpath/allowed-root rules BEFORE mkdir/sqlite
    connect; a traversal or an outside-root path is rejected fail-closed and
    nothing is created.
6.  the verified-findings ledger append lock is owner/token/fence bound: a
    lock held by a LIVE same-host owner is never stolen by age; a stale lock
    is reclaimed only after the owner is verified dead; release is owner
    bound (a non-owner never deletes a reclaimed/replaced lock).
30. the Poisson duration branch honors the measured t_start and integrates
    [t_start, t_start + duration] instead of silently dropping t_start.
36. the assembled sheaf Laplacian data/symmetry values are checked finite
    BEFORE the missing/measured_zero shortcuts.
38. sparse (SparseCsrMatrix / scipy) incidence inputs are validated for a
    non-empty shape and finite data before being returned.
39. measured tiny-nonzero vectors are not erased into measured_zero by a
    dot(x, x) underflow (Hodge flow and sheaf section/targets).

Honest scope notes:
- All stores are isolated tmp_path fixtures; no production service, database
  or graph store is opened, no deployment/commit/push is performed.
- These tests are static/unit only (the coordinator runs the single final VM
  matrix). E2=0 and E3=0 remain untouched; no tier is claimed or promoted.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import time
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import edge_memory.sync_unified_multi_graph as sumg  # noqa: E402
import src.sui_audit_workflow.unified_math_prob_core as core  # noqa: E402
from src.sui_audit_workflow.nonlinear_graph_engine import SparseCsrMatrix  # noqa: E402
from tests.test_pkg163_algebra_ac_live_wiring import _explicit_math_fixture  # noqa: E402


@pytest.fixture(autouse=True)
def _bounded_outbox_test_env(monkeypatch):
    """Isolated, bounded outbox caps for every test in this module."""
    monkeypatch.setenv("SHADOW_OUTBOX_DISK_RESERVE_BYTES", "1048576")
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_ROWS", raising=False)
    monkeypatch.delenv("SHADOW_OUTBOX_MAX_BYTES", raising=False)
    monkeypatch.delenv("SHADOW_DURABLE_OUTBOX_ROOT", raising=False)


def _append(outbox: Path, assignment_id: str, **overrides):
    kwargs = {
        "assignment_id": assignment_id,
        "run_id": "run-" + assignment_id,
        "reward_kind": "REWARD_WITHHELD",
        "reward_value": 0.0,
        "package_digest": "d" * 64,
        "payload": {"phase": "intent", "commit_reward": False, "replay_event": None},
        "fencing_token": "fence-" + assignment_id,
        "event_class": "OBSERVATION",
    }
    kwargs.update(overrides)
    return sumg._pkg161_durable_outbox_append(outbox, **kwargs)


# ---------------------------------------------------------------------------
# (4) configured durable outbox directory validated before any write
# ---------------------------------------------------------------------------
def test_outbox_override_traversal_rejected(tmp_path, monkeypatch):
    traversal = tmp_path / "a" / ".." / "b"
    monkeypatch.setenv("SHADOW_DURABLE_OUTBOX_ROOT", str(traversal))
    with pytest.raises(ValueError, match="traversal"):
        sumg._pkg161_durable_outbox_path(tmp_path / "ipc")
    with pytest.raises(ValueError, match="traversal"):
        sumg._pkg161_validate_durable_outbox_dir(
            traversal / "pkg161_observation_outbox.sqlite3"
        )


def test_outbox_override_outside_allowed_roots_rejected_before_mkdir(tmp_path, monkeypatch):
    outside = Path(os.sep) / "shadow_r2_not_allowed_root" / "outbox"
    monkeypatch.setenv("SHADOW_DURABLE_OUTBOX_ROOT", str(outside))
    with pytest.raises(ValueError, match="outside allowed local roots"):
        sumg._pkg161_durable_outbox_path(tmp_path / "ipc")
    with pytest.raises(ValueError, match="outside allowed local roots"):
        sumg._pkg161_validate_durable_outbox_dir(
            outside / "pkg161_observation_outbox.sqlite3"
        )
    # the real write path rejects before mkdir/sqlite3.connect
    with pytest.raises(ValueError, match="outside allowed local roots"):
        _append(outside / "pkg161_observation_outbox.sqlite3", "OBS-outside")
    # nothing was created by any of the failed attempts
    assert not outside.exists()
    assert not (Path(os.sep) / "shadow_r2_not_allowed_root").exists()


def test_outbox_override_valid_tmp_root_accepted(tmp_path, monkeypatch):
    root = tmp_path / "ok_root"
    monkeypatch.setenv("SHADOW_DURABLE_OUTBOX_ROOT", str(root))
    outbox = sumg._pkg161_durable_outbox_path(tmp_path / "ipc")
    assert outbox.parent == root
    res = _append(outbox, "OBS-ok-root")
    assert res["status"] == "APPENDED"
    assert (root / "pkg161_observation_outbox.sqlite3").is_file()


# ---------------------------------------------------------------------------
# (6) ledger append lock: owner/token/fence bound, never stolen by age
# ---------------------------------------------------------------------------
def _lock_path_for(ledger: Path) -> Path:
    return ledger.with_name(ledger.name + ".append.lock")


def test_ledger_lock_live_owner_not_stolen_by_age(tmp_path, monkeypatch):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    lock_path = _lock_path_for(ledger)
    live_owner = {
        "schema": sumg.PKG163_LEDGER_LOCK_OWNER_SCHEMA,
        "token": "live-owner-token",
        "fence": 7,
        "pid": os.getpid(),
        "host": socket.gethostname(),
        "acquired_at": time.time() - 3600.0,
    }
    lock_path.write_text(json.dumps(live_owner), encoding="utf-8")
    old = time.time() - 3600.0
    os.utime(str(lock_path), (old, old))
    monkeypatch.setattr(sumg, "PKG163_LEDGER_LOCK_TIMEOUT_SECONDS", 0.4)
    with pytest.raises(RuntimeError, match="ledger append lock"):
        with sumg._verified_findings_ledger_lock(ledger):
            raise AssertionError("must never steal a live owner's lock")
    # the live owner's lock survived untouched (no age-based steal)
    assert lock_path.exists()
    assert json.loads(lock_path.read_text(encoding="utf-8"))["token"] == "live-owner-token"


def test_ledger_lock_release_is_owner_bound(tmp_path):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    lock_path = _lock_path_for(ledger)
    with sumg._verified_findings_ledger_lock(ledger) as info:
        token = info["token"]
        assert isinstance(token, str) and token
        assert isinstance(info["fence"], int) and info["fence"] >= 1
        # simulate a lock that was reclaimed/replaced by another owner
        foreign = {
            "schema": sumg.PKG163_LEDGER_LOCK_OWNER_SCHEMA,
            "token": "someone-else",
            "fence": 99,
            "pid": os.getpid(),
            "host": socket.gethostname(),
        }
        lock_path.write_text(json.dumps(foreign), encoding="utf-8")
    # a non-owner release must NOT delete the foreign lock
    assert lock_path.exists()
    assert json.loads(lock_path.read_text(encoding="utf-8"))["token"] == "someone-else"
    assert token != "someone-else"


def test_ledger_lock_dead_owner_record_reclaimed(tmp_path):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    lock_path = _lock_path_for(ledger)
    dead_owner = {
        "schema": sumg.PKG163_LEDGER_LOCK_OWNER_SCHEMA,
        "token": "dead-owner",
        "fence": 3,
        "pid": 0,
        "host": socket.gethostname(),
        "acquired_at": 0.0,
    }
    lock_path.write_text(json.dumps(dead_owner), encoding="utf-8")
    with sumg._verified_findings_ledger_lock(ledger) as info:
        assert lock_path.exists()
        assert info["fence"] >= 4  # fence bumped past the reclaimed owner
    assert not lock_path.exists()


def test_ledger_lock_unparseable_fresh_not_stolen(tmp_path, monkeypatch):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    lock_path = _lock_path_for(ledger)
    lock_path.write_text("not-a-valid-lock-record", encoding="utf-8")
    monkeypatch.setattr(sumg, "PKG163_LEDGER_LOCK_TIMEOUT_SECONDS", 0.4)
    with pytest.raises(RuntimeError, match="ledger append lock"):
        with sumg._verified_findings_ledger_lock(ledger):
            raise AssertionError("must not steal a fresh unparseable lock")
    assert lock_path.exists()
    assert lock_path.read_text(encoding="utf-8") == "not-a-valid-lock-record"


def test_ledger_lock_unparseable_old_reclaimed_as_crashed_writer(tmp_path):
    ledger = tmp_path / "verified_findings_ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    lock_path = _lock_path_for(ledger)
    lock_path.write_text("", encoding="utf-8")  # crash between create and write
    old = time.time() - 3600.0
    os.utime(str(lock_path), (old, old))
    with sumg._verified_findings_ledger_lock(ledger):
        assert lock_path.exists()
    assert not lock_path.exists()


# ---------------------------------------------------------------------------
# (30) Poisson duration branch honors t_start
# ---------------------------------------------------------------------------
def test_poisson_duration_branch_reports_t_start_interval():
    cfg = _explicit_math_fixture()
    cfg["poisson"] = {"rate": 0.05, "t_start": 5.0, "duration": 10.0}
    result = core.run_unified_math_prob_cycle(cfg)
    assert result["status"] == "SUCCESS"
    assert result["poisson"]["t_start"] == pytest.approx(5.0)
    assert result["poisson"]["t_end"] == pytest.approx(15.0)


def test_poisson_duration_branch_integral_uses_t_start():
    cfg = _explicit_math_fixture()
    cfg["poisson"] = {"intensity": (lambda t: t), "t_start": 5.0, "duration": 10.0}
    result = core.run_unified_math_prob_cycle(cfg)
    assert result["status"] == "SUCCESS"
    # integral over [5, 15] of t dt = 100; the buggy [0, 10] branch gives 50
    assert result["poisson"]["integrated_intensity"] == pytest.approx(100.0, rel=1e-9)
    assert result["poisson"]["t_start"] == pytest.approx(5.0)
    assert result["poisson"]["t_end"] == pytest.approx(15.0)


# ---------------------------------------------------------------------------
# (36) assembled Laplacian finiteness before shortcuts
# ---------------------------------------------------------------------------
def test_sheaf_nonfinite_laplacian_raises_before_missing_shortcut():
    huge = 1e200
    with pytest.raises(ValueError, match="non-finite"):
        core.compute_cellular_sheaf_laplacian([1, 1], [(0, 1)], [([[huge]], [[huge]])])


def test_sheaf_nonfinite_laplacian_raises_before_measured_zero_shortcut():
    huge = 1e200
    with pytest.raises(ValueError, match="non-finite"):
        core.compute_cellular_sheaf_laplacian(
            [1, 1], [(0, 1)], [([[huge]], [[huge]])], section_values=[0.0, 0.0]
        )


# ---------------------------------------------------------------------------
# (38) sparse incidence input validation
# ---------------------------------------------------------------------------
def test_sparse_incidence_rejects_empty_shape_and_nonfinite_data():
    empty_container = SparseCsrMatrix(
        (0, 3), np.zeros(1, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0)
    )
    with pytest.raises(ValueError, match="non-empty"):
        core._sparse_incidence_operator(empty_container, "B1")
    scipy_empty = sp.csr_matrix((0, 3))
    with pytest.raises(ValueError, match="non-empty"):
        core._sparse_incidence_operator(scipy_empty, "B1")
    nan_csr = sp.csr_matrix(np.array([[1.0, float("nan")], [0.0, 1.0]]))
    with pytest.raises(ValueError, match="finite"):
        core._sparse_incidence_operator(nan_csr, "B1")
    nan_container = SparseCsrMatrix(
        (1, 2),
        np.array([0, 2], dtype=np.int64),
        np.array([0, 1], dtype=np.int64),
        np.array([1.0, float("nan")]),
    )
    with pytest.raises(ValueError, match="finite"):
        core._sparse_incidence_operator(nan_container, "B1")
    # positive control: a valid sparse CSR passes through
    ok = core._sparse_incidence_operator(sp.csr_matrix(np.array([[1.0, -1.0]])), "B1")
    assert tuple(ok.shape) == (1, 2)


# ---------------------------------------------------------------------------
# (39) measured tiny nonzero vectors are not erased by dot(x, x) underflow
# ---------------------------------------------------------------------------
def test_hodge_tiny_nonzero_flow_not_measured_zero():
    b1 = np.array([[-1.0, 0.0, -1.0], [1.0, -1.0, 0.0], [0.0, 1.0, 1.0]])
    result = core.compute_hodge_1_flow_decomposition(
        b1, np.array([1e-200, 2e-200, -1e-200])
    )
    assert result["status"] == "ok"
    # an exact zero flow is still an honest measured_zero
    zero = core.compute_hodge_1_flow_decomposition(b1, np.zeros(3))
    assert zero["status"] == "measured_zero"


def test_sheaf_tiny_nonzero_section_not_measured_zero():
    dims = [1, 1, 1]
    edges = [(0, 1), (1, 2), (0, 2)]
    maps = [([[1.0]], [[1.0]])] * 3
    result = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, section_values=[1e-200, 2e-200, -1e-200]
    )
    assert result["status"] == "ok"
    zero = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, section_values=[0.0, 0.0, 0.0]
    )
    assert zero["status"] == "measured_zero"
