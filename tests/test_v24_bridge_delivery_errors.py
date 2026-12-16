"""Scratch-only bridge write tests: no production generator, DBs or services."""
import errno
import json
from pathlib import Path

import pytest

from scripts import inject_kuzu_neo4j_smt_seeds_into_movy_corpus as bridge


def seed(target="cetus_clmm"):
    return {"target": target, "seed_id": "isolated-fixture", "sequence": {"inputs": []}}


def test_success_counts_actual_writes_and_preserves_existing_files(tmp_path):
    runs, ipc = tmp_path / "runs", tmp_path / "ipc"
    runs.mkdir()
    sentinel = runs / "existing_evidence.bin"
    sentinel.write_bytes(b"preserve")
    result = bridge.inject_seeds_into_directories([seed()], str(runs), str(ipc))
    assert result["success"] is True
    assert result["total_files_written"] == 2
    assert result["write_error_count"] == 0
    assert sentinel.read_bytes() == b"preserve"
    assert json.loads((ipc / "isolated-fixture.json").read_text()) == seed()


@pytest.mark.parametrize("blocked", ["queue", "corpus", "ipc", "cetus_clmm"])
def test_permission_failure_reported_without_aborting_other_destinations(tmp_path, monkeypatch, blocked):
    runs, ipc = tmp_path / "runs", tmp_path / "ipc"
    real_makedirs = bridge.os.makedirs
    def fail_one(path, *args, **kwargs):
        if Path(path).name == blocked:
            raise PermissionError(errno.EACCES, "read-only test target", str(path))
        return real_makedirs(path, *args, **kwargs)
    monkeypatch.setattr(bridge.os, "makedirs", fail_one)
    result = bridge.inject_seeds_into_directories([seed(), seed("deepbook")], str(runs), str(ipc))
    assert result["success"] is False
    assert result["write_error_count"] > 0
    assert all(error["errno"] == errno.EACCES for error in result["write_errors"])
    assert result["write_error_count"] == sum(error["count"] for error in result["write_errors"])
    if blocked != "ipc":
        assert (ipc / "ptb_seeds_deepbook.json").is_file()


def test_cli_failure_returns_nonzero_without_claiming_complete(monkeypatch, capsys):
    monkeypatch.setattr(bridge, "load_solver_witnesses", lambda: [])
    monkeypatch.setattr(bridge, "generate_multi_hop_ptb_seeds", lambda witnesses: [])
    monkeypatch.setattr(bridge, "inject_seeds_into_directories", lambda seeds: {
        "success": False, "write_error_count": 1,
    })
    assert bridge.main() == 1
    assert "Injection incomplete" in capsys.readouterr().out
