"""PKG163 CodeRabbit crosscut regressions (isolated tmp_path fixtures only).

Covers structural Sheaf-header rejection, digest-before-matvec authentication,
full CSR validation, the canonical leontief_ucb1_generation column names and
additive generation_check-bound evidence-lane addressing.  No production DB,
network, verifier activation, reward synthesis or Mainnet transaction.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import edge_memory.live_graph_analytics_and_sheaf_mutator as sheaf  # noqa: E402
from scripts.ops.sync_jetson_leontief_cross_node import export_evidence_lanes  # noqa: E402


GENERATION = {
    "generation_id": "gen-pkg163-real-schema",
    "snapshot_sha256": "a" * 64,
    "checkpoint_seq": 341905794,
}


def _artifact() -> dict:
    laplacian = sp.csr_matrix(
        np.asarray([[0.0, 1.0, 0.0], [1.0, 0.0, 2.0], [0.0, 2.0, 0.0]])
    )
    return sheaf.build_jetson_cusparse_sheaf_artifact(
        {"laplacian_operator": laplacian},
        generation_id="pkg163-sheaf-negative",
        provenance="isolated-synthetic-fixture",
        sample_rhs=[0.25, -0.5, 0.75],
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "missing_cusparse",
        "missing_reference",
        "short_shape",
        "negative_shape",
        "negative_nnz",
        "float_nnz",
        "rhs_shape_mismatch",
    ],
)
def test_sheaf_structural_header_errors_return_invalid(mutation: str) -> None:
    artifact = copy.deepcopy(_artifact())
    header = artifact["header"]
    if mutation == "missing_cusparse":
        header.pop("cusparse")
    elif mutation == "missing_reference":
        header.pop("reference")
    elif mutation == "short_shape":
        header["shape"] = [3]
    elif mutation == "negative_shape":
        header["shape"] = [-1, 3]
    elif mutation == "negative_nnz":
        header["nnz"] = -1
    elif mutation == "float_nnz":
        header["nnz"] = float(header["nnz"])
    elif mutation == "rhs_shape_mismatch":
        header["reference"]["rhs_len"] = 99

    result = sheaf.verify_jetson_cusparse_sheaf_artifact(
        sheaf.serialize_jetson_sheaf_artifact(artifact)
    )
    assert result["valid"] is False
    assert result["matvec_matches"] is False
    assert result["reconstructed_laplacian"] is None
    assert result["parse_error"]
    assert result["productive_activation"] is False


def test_sheaf_non_object_header_returns_invalid() -> None:
    result = sheaf.verify_jetson_cusparse_sheaf_artifact(b"[]\n")
    assert result["valid"] is False
    assert result["parse_error"]
    assert result["reconstructed_laplacian"] is None


def test_sheaf_digest_mismatch_never_constructs_csr_or_runs_matvec(monkeypatch) -> None:
    artifact = _artifact()

    def forbidden(*args, **kwargs):
        raise AssertionError("CSR construction/matvec forbidden after digest mismatch")

    monkeypatch.setattr(sp, "csr_matrix", forbidden)
    result = sheaf.verify_jetson_cusparse_sheaf_artifact(
        artifact["serialized"], "0" * 64
    )
    assert result["digest_matches"] is False
    assert result["valid"] is False
    assert result["matvec_matches"] is False
    assert result["reconstructed_laplacian"] is None
    assert "digest mismatch" in result["parse_error"]


def test_sheaf_full_csr_check_precedes_matvec(monkeypatch) -> None:
    artifact = _artifact()
    events: list[tuple[str, bool | None]] = []
    original_check = sp.csr_matrix.check_format
    original_matmul = sp.csr_matrix.__matmul__

    def checked(self, full_check=True):
        events.append(("check_format", bool(full_check)))
        return original_check(self, full_check=full_check)

    def matmul(self, other):
        events.append(("matvec", None))
        return original_matmul(self, other)

    monkeypatch.setattr(sp.csr_matrix, "check_format", checked)
    monkeypatch.setattr(sp.csr_matrix, "__matmul__", matmul)
    result = sheaf.verify_jetson_cusparse_sheaf_artifact(
        artifact["serialized"], artifact["digest"]
    )
    assert result["valid"] is True
    full_check_idx = events.index(("check_format", True))
    matvec_idx = events.index(("matvec", None))
    assert full_check_idx < matvec_idx


def test_sheaf_invalid_csr_offsets_fail_before_matvec() -> None:
    artifact = copy.deepcopy(_artifact())
    offsets = bytearray(artifact["row_offsets"])
    offsets[-4:] = (32767).to_bytes(4, "little", signed=True)
    artifact["row_offsets"] = bytes(offsets)
    result = sheaf.verify_jetson_cusparse_sheaf_artifact(
        sheaf.serialize_jetson_sheaf_artifact(artifact)
    )
    assert result["valid"] is False
    assert result["matvec_matches"] is False
    assert result["reconstructed_laplacian"] is None
    assert result["parse_error"]


def _make_real_generation_bus(path: Path) -> None:
    con = sqlite3.connect(str(path))
    try:
        # Exact canonical PKG-148 CR4 identity semantics (canonical Rust
        # reader rust_controller/src/mission_filter/mod.rs::
        # load_verified_leontief_ucb1_next_assignments): the on-bus
        # generation_id IS the 64-hex envelope snapshot sha -- the identity
        # binds via generation_id == the loaded priors' snapshot_sha256 plus
        # checkpoint_seq, NEVER via source_priors_sha256.  The
        # source_priors_sha256 column carries the SEPARATE source priors
        # export FILE hash and is never the snapshot identity.
        con.execute(
            "CREATE TABLE leontief_ucb1_generation ("
            " generation_id TEXT PRIMARY KEY, write_seq INTEGER NOT NULL UNIQUE,"
            " checkpoint_seq INTEGER NOT NULL, source_priors_sha256 TEXT NOT NULL"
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
            "INSERT INTO leontief_ucb1_generation VALUES (?,?,?,?)",
            (
                # CR4: the bus generation_id plays the SNAPSHOT role (a
                # distinct identity domain from the canonical display
                # generation_id); source_priors_sha256 stays a separate
                # source priors export FILE hash.
                GENERATION["snapshot_sha256"],
                7,
                GENERATION["checkpoint_seq"],
                "e" * 64,
            ),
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
        con.commit()
    finally:
        con.close()


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def test_real_generation_schema_and_generation_check_are_digest_bound(tmp_path) -> None:
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    out = tmp_path / "lanes"
    _make_real_generation_bus(bus)

    bound = export_evidence_lanes(bus, out, GENERATION)
    assert bound["generation_check"]["status"] == "BOUND"
    # CR4 binding: the bus generation_id equals the canonical snapshot_sha256
    # (the bus column plays the snapshot role); the separate
    # source_priors_sha256 file hash is never part of the binding.
    assert bound["generation_check"]["source_generation"] == {
        "generation_id": GENERATION["snapshot_sha256"],
        "snapshot_sha256": GENERATION["snapshot_sha256"],
        "checkpoint_seq": GENERATION["checkpoint_seq"],
    }
    info = bound["lanes"]["observations"]
    lane_path = out / info["file"]
    payload = json.loads(lane_path.read_text(encoding="utf-8"))
    identity_base = (
        f"{GENERATION['generation_id']}|{GENERATION['snapshot_sha256']}|"
        f"{GENERATION['checkpoint_seq']}"
    )
    expected_material = (
        identity_base
        + "|"
        + _canonical(payload["generation_check"])
        + "|"
        + _canonical(payload["rows"])
    )
    assert payload["digest"] == hashlib.sha256(expected_material.encode("utf-8")).hexdigest()
    old_bytes = lane_path.read_bytes()

    # Same caller generation and same lane rows, but a different source
    # generation: the status flip MUST produce a new additive artifact.
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "UPDATE leontief_ucb1_generation SET generation_id=?, source_priors_sha256=?",
            ("gen-source-changed", "c" * 64),
        )
        con.commit()
    finally:
        con.close()
    mismatch = export_evidence_lanes(bus, out, GENERATION)
    assert mismatch["generation_check"]["status"] == "GENERATION_MISMATCH"
    mismatch_info = mismatch["lanes"]["observations"]
    assert mismatch_info["digest"] != info["digest"]
    assert mismatch_info["file"] != info["file"]
    assert lane_path.read_bytes() == old_bytes
    mismatch_payload = json.loads((out / mismatch_info["file"]).read_text(encoding="utf-8"))
    assert mismatch_payload["rows"] == payload["rows"]
    assert mismatch_payload["generation"] == payload["generation"]
    assert mismatch_payload["generation_check"] != payload["generation_check"]
    assert len(list(out.glob("evidence_observations_*.json"))) == 2


def test_generation_binding_rejects_source_priors_confusion(tmp_path) -> None:
    """NEGATIVE (PKG163-EDGE-REVIEW-FIX follow-up): a bus encoding the retired
    assumption -- the snapshot identity riding in source_priors_sha256 and
    the canonical DISPLAY generation id in the bus generation_id column --
    must NEVER bind.  The canonical Rust CR4 reader binds via generation_id
    == snapshot_sha256 plus checkpoint_seq only; source_priors_sha256
    equality cannot rescue the binding (fail-closed GENERATION_MISMATCH,
    lanes exported as observed and marked, never dropped)."""
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    out = tmp_path / "lanes"
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            "CREATE TABLE leontief_ucb1_generation ("
            " generation_id TEXT PRIMARY KEY, write_seq INTEGER NOT NULL UNIQUE,"
            " checkpoint_seq INTEGER NOT NULL, source_priors_sha256 TEXT NOT NULL"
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
        # the CONFUSED encoding: display generation id in the bus
        # generation_id column, snapshot sha in source_priors_sha256 (the
        # retired assumption -- never a binding column)
        con.execute(
            "INSERT INTO leontief_ucb1_generation VALUES (?,?,?,?)",
            (
                GENERATION["generation_id"],
                7,
                GENERATION["checkpoint_seq"],
                GENERATION["snapshot_sha256"],
            ),
        )
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            (
                "run-confused",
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
        con.commit()
    finally:
        con.close()

    confused = export_evidence_lanes(bus, out, GENERATION)
    assert confused["generation_check"]["status"] == "GENERATION_MISMATCH"
    source_generation = confused["generation_check"]["source_generation"]
    # honest visibility of the confusion: the display id leaked into the
    # snapshot role and does not equal the canonical snapshot; the equal
    # source_priors_sha256 did NOT rescue the binding
    assert source_generation["snapshot_sha256"] == GENERATION["generation_id"]
    assert source_generation["snapshot_sha256"] != GENERATION["snapshot_sha256"]
    assert source_generation["checkpoint_seq"] == GENERATION["checkpoint_seq"]
    # lanes are still exported as observed and marked (never dropped)
    obs = confused["lanes"]["observations"]
    assert obs["row_count"] == 1
    payload = json.loads((out / obs["file"]).read_text(encoding="utf-8"))
    assert payload["generation_check"]["status"] == "GENERATION_MISMATCH"
    assert payload["rows"][0]["run_id"] == "run-confused"


def test_embedded_sqlite_worker_honors_remaining_busy_budget(tmp_path) -> None:
    source = (REPO_ROOT / "rust_controller/src/storage_router/sqlite_bus.rs").read_text(
        encoding="utf-8"
    )
    marker = 'const PERSISTENT_SQLITE_WORKER_PY: &str = r#"'
    start = source.index(marker) + len(marker)
    worker_source = source[start : source.index('"#;', start)]
    bus = tmp_path / "locked_bus.sqlite3"
    held = sqlite3.connect(str(bus), isolation_level=None)
    proc = None
    try:
        held.execute("PRAGMA journal_mode=WAL")
        held.execute("CREATE TABLE locked_probe (value INTEGER NOT NULL) STRICT")
        held.execute("BEGIN IMMEDIATE")
        held.execute("INSERT INTO locked_probe VALUES (1)")
        proc = subprocess.Popen(
            [sys.executable, "-u", "-c", worker_source],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        request = {
            "db_path": str(bus),
            "op": "exec",
            "sql": "INSERT INTO locked_probe VALUES (2)",
            "params": [],
            "busy_timeout_ms": 100,
        }
        started = time.monotonic()
        stdout, stderr = proc.communicate(json.dumps(request) + "\n", timeout=3.0)
        elapsed = time.monotonic() - started
        assert proc.returncode == 0, stderr
        response = json.loads(stdout.strip())
        assert response["ok"] is False
        assert "locked" in response["error"].lower()
        assert elapsed < 2.0, f"100ms SQLite budget was not honored: {elapsed:.3f}s"
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)
        held.rollback()
        held.close()
