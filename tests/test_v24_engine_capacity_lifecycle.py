from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture
def l0l9_module(monkeypatch):
    import scripts.shadow_movy_l0_l9_engine as module

    monkeypatch.setattr(module, "KUZU_CPG_MIN_FREE_BYTES", 1000)
    return module


@pytest.fixture
def orchestrator_module(monkeypatch):
    script = REPO_ROOT / "scripts" / "movy_dual_solver_sync_orchestrator.py"
    spec = importlib.util.spec_from_file_location("v24_orchestrator_under_test", script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "SHM_IPC", str(REPO_ROOT / "__unused_v24_ipc__"))
    return module


class _Usage:
    def __init__(self, free: int):
        self.total = 10_000
        self.used = 10_000 - free
        self.free = free


class _CloseTrackingL2:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class _FakeCpgEngine:
    created: list[str] = []
    closed = 0

    def __init__(self, db_path: str, reset_existing: bool = False, read_only: bool = False):
        type(self).created.append(db_path)
        self.db_path = db_path
        self.conn = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def close(self):
        type(self).closed += 1

    def ensure_cpg_vector_table(self):
        return {"ok": True}

    def populate_ast_cfg_cpg_from_sources(self, pkg_paths, movy_analysis_json=None, treetrace_json=None):
        return {"nodes": 1, "taint_flows": [{"source": "a", "sink": "b"}]}

    def run_w1_to_w10_multihop_queries(self, iterations=1):
        return {"queries": ["W1"]}

    def export_cpg_projection_arrow(self, **kwargs):
        return {"ok": True}


class _FailingPopulateCpgEngine(_FakeCpgEngine):
    def populate_ast_cfg_cpg_from_sources(self, *args, **kwargs):
        return {"error": "injected-populate-failure"}


def _install_fake_edge_memory(monkeypatch, engine_cls):
    fake = types.ModuleType("edge_memory.kuzu_cpg_engine")
    fake.KuzuCpgEngine = engine_cls
    fake.compute_move_cpg_feature_vector = lambda **_kw: [0.0] * 64
    monkeypatch.setitem(sys.modules, "edge_memory.kuzu_cpg_engine", fake)
    return fake


def test_l0l9_low_space_blocks_before_writable_cpg_open_and_closes_l2(tmp_path, monkeypatch, l0l9_module):
    _install_fake_edge_memory(monkeypatch, _FakeCpgEngine)
    monkeypatch.setattr(l0l9_module.shutil, "disk_usage", lambda _path: _Usage(free=999))
    _FakeCpgEngine.created.clear()

    engine = l0l9_module.MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_cpg_db_path=str(tmp_path / "memory" / "kuzu_cpg.db"),
        shm_dir=str(tmp_path / "ipc"),
        run_movy_campaigns=False,
    )
    l2 = _CloseTrackingL2()
    engine.kuzu_graph = l2

    out = engine.sync_kuzu_cpg_and_extract_taint_flows([str(tmp_path / "pkg")], [])

    assert out["populated"] is False
    assert out["capacity_preflight"]["status"] == "LOW_DISK_SPACE_FAIL_CLOSED"
    assert out["error"].startswith("Kùzu CPG writable open blocked")
    assert _FakeCpgEngine.created == []
    assert l2.closed is True


def test_l0l9_enough_space_opens_populates_and_closes_cpg(tmp_path, monkeypatch, l0l9_module):
    _install_fake_edge_memory(monkeypatch, _FakeCpgEngine)
    monkeypatch.setattr(l0l9_module.shutil, "disk_usage", lambda _path: _Usage(free=1000))
    _FakeCpgEngine.created.clear()
    _FakeCpgEngine.closed = 0

    engine = l0l9_module.MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_cpg_db_path=str(tmp_path / "memory" / "kuzu_cpg.db"),
        shm_dir=str(tmp_path / "ipc"),
        run_movy_campaigns=False,
    )

    out = engine.sync_kuzu_cpg_and_extract_taint_flows([str(tmp_path / "pkg")], [])

    assert out["capacity_preflight"]["status"] == "OK"
    assert out["populated"] is True
    assert out["stats"]["nodes"] == 1
    assert _FakeCpgEngine.created == [str((tmp_path / "memory" / "kuzu_cpg.db"))]
    assert _FakeCpgEngine.closed == 1


def test_l0l9_populate_error_does_not_mark_populated_and_closes(tmp_path, monkeypatch, l0l9_module):
    _install_fake_edge_memory(monkeypatch, _FailingPopulateCpgEngine)
    monkeypatch.setattr(l0l9_module.shutil, "disk_usage", lambda _path: _Usage(free=1000))
    _FailingPopulateCpgEngine.closed = 0

    engine = l0l9_module.MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_cpg_db_path=str(tmp_path / "memory" / "kuzu_cpg.db"),
        shm_dir=str(tmp_path / "ipc"),
        run_movy_campaigns=False,
    )

    out = engine.sync_kuzu_cpg_and_extract_taint_flows([str(tmp_path / "pkg")], [])

    assert out["populated"] is False
    assert "injected-populate-failure" in out["error"]
    assert _FailingPopulateCpgEngine.closed == 1


def test_orchestrator_low_space_blocks_revela_ingest_before_cpg_open(tmp_path, monkeypatch, orchestrator_module, l0l9_module):
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")
    _install_fake_edge_memory(monkeypatch, _FakeCpgEngine)
    monkeypatch.setattr(l0l9_module.shutil, "disk_usage", lambda _path: _Usage(free=999))
    _FakeCpgEngine.created.clear()
    rev = tmp_path / "revela"
    rev.mkdir()
    (rev / "sample.move").write_text("module sample::m { fun f() {} }", encoding="utf-8")

    out = orchestrator_module.ingest_revela_decompiled_into_kuzu_cpg(
        rev,
        memory_dir=tmp_path / "memory",
        ipc_dir=tmp_path / "ipc",
    )

    assert out["ok"] is False
    assert out["status"] == "LOW_DISK_SPACE_FAIL_CLOSED"
    assert out["move_files"] == 1
    assert _FakeCpgEngine.created == []


def test_orchestrator_enough_space_keeps_normal_revela_ingest_path(tmp_path, monkeypatch, orchestrator_module, l0l9_module):
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")
    _install_fake_edge_memory(monkeypatch, _FakeCpgEngine)
    monkeypatch.setattr(l0l9_module.shutil, "disk_usage", lambda _path: _Usage(free=1000))
    _FakeCpgEngine.created.clear()
    _FakeCpgEngine.closed = 0
    rev = tmp_path / "revela"
    rev.mkdir()
    (rev / "sample.move").write_text("module sample::m { fun f() {} }", encoding="utf-8")

    out = orchestrator_module.ingest_revela_decompiled_into_kuzu_cpg(
        rev,
        memory_dir=tmp_path / "memory",
        ipc_dir=tmp_path / "ipc",
    )

    assert out["ok"] is True
    assert out["status"] == "REVELA_CPG_INGESTED"
    assert out["move_files"] == 1
    assert out["capacity_preflight"]["status"] == "OK" if "capacity_preflight" in out else True
    assert _FakeCpgEngine.created == [str((tmp_path / "memory" / "kuzu_cpg.db").resolve())]
    assert _FakeCpgEngine.closed == 1
