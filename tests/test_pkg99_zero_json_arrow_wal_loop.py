"""PKG-99 local real-output -> STRICT WAL -> Arrow file -> readback effect.

This is a measured local observation, not a production finding or E2/E3 claim.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

from edge_memory.sync_unified_multi_graph import project_framework_observation_arrow_wal


def _real_output(tmp_path: Path) -> tuple[Path, dict]:
    """Use the checked-in PKG-95 measured GCP framework replay receipt as source."""
    src = Path(__file__).resolve().parents[1] / "artifacts/pkg90_95_receipts/pkg95_verification.json"
    raw = src.read_bytes()
    receipt = json.loads(raw)
    gcp = receipt["gcp_shadow_spot_control"]
    assert gcp["parallax_replay_status"].startswith("Completed (bcs_len=")
    assert gcp["proc_exe_match"] is True
    assert receipt["honest_evidence_verdict"]["E2"] == 0
    observation = {
        "run_id": "pkg95-gcp-parallax-local-readback",
        "framework_id": "PARALLAX_Fork_Replay",
        "target_slug": "gcp_shadow_spot_control",
        "module_fn": "fork::replay",
        "defect_class": "UNCLASSIFIED",
        "reward_class": "UNPROVEN",
        "observed_delta": 0.0,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "observed_at_ms": 1796649205000,
    }
    return src, observation


def test_real_framework_output_sqlite_strict_wal_arrow_readback_changes_reader(tmp_path: Path) -> None:
    src, observation = _real_output(tmp_path)
    root = tmp_path / "ipc"
    root.mkdir()
    before = 0
    result = project_framework_observation_arrow_wal(root, observation, source_path=src)
    bus = root / "shadow_ipc_bus.sqlite3"
    assert result["sqlite_rows"] == before + 1
    assert result["arrow_rows"] == before + 1
    assert result["readback"]["reward_class"] == "UNPROVEN"
    assert result["readback"]["observed_delta"] == 0.0
    assert result["evidence_tier"] == "E1_OBSERVATION_ONLY"
    ro = sqlite3.connect(f"file:{bus.as_posix()}?mode=ro", uri=True)
    try:
        ro.execute("PRAGMA query_only=ON")
        assert ro.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert ro.execute("SELECT strict FROM pragma_table_list WHERE name='ipc_framework_observations'").fetchone()[0] == 1
        assert ro.execute("SELECT COUNT(*) FROM ipc_framework_observations").fetchone()[0] == 1
    finally:
        ro.close()
    with pa.memory_map(result["arrow_path"], "r") as reader:
        assert ipc.open_file(reader).read_all()["source_sha256"][0].as_py() == observation["source_sha256"]
    assert Path(result["arrow_path"]).read_bytes()[:6] == b"ARROW1"
    again = project_framework_observation_arrow_wal(root, observation, source_path=src)
    assert again["sqlite_rows"] == 1
    assert again["arrow_rows"] == 1


def test_reject_conflicting_run_and_unverified_delta(tmp_path: Path) -> None:
    src, obs = _real_output(tmp_path)
    root = tmp_path / "ipc"
    project_framework_observation_arrow_wal(root, obs, source_path=src)
    with pytest.raises(ValueError, match="Non-evidence"):
        project_framework_observation_arrow_wal(root, {**obs, "observed_delta": 1.0}, source_path=src)
    with pytest.raises(ValueError, match="digest mismatch"):
        project_framework_observation_arrow_wal(root, {**obs, "source_sha256": "0" * 64}, source_path=src)
    with pytest.raises(ValueError, match="Conflicting immutable"):
        project_framework_observation_arrow_wal(root, {**obs, "module_fn": "fork::different"}, source_path=src)
    assert not (root / "kuzu_cpg_projection.arrow").exists()
    assert not (root / "leontief_atlas_priors.arrow").exists()
