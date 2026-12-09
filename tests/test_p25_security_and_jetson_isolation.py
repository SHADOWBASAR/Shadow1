"""Phase P2.5 security, Zero-Mock, and Jetson benchmark isolation regressions."""

import importlib.util
import json
from pathlib import Path
import sqlite3
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sync_to_jetson_has_no_hardcoded_password_or_auto_add_policy(monkeypatch):
    src = (REPO_ROOT / "scripts" / "sync_to_jetson.py").read_text(encoding="utf-8")
    assert "Sila2018" not in src
    assert "AutoAddPolicy" not in src
    assert "RejectPolicy" in src

    mod = _load_module("sync_to_jetson_p25", "scripts/sync_to_jetson.py")
    monkeypatch.delenv("SHADOW_JETSON_SSH_KEY", raising=False)
    monkeypatch.delenv("SHADOW_JETSON_PASSWORD", raising=False)
    monkeypatch.setattr(mod.Path, "home", classmethod(lambda cls: Path("/nonexistent_shadow_home_dir")))
    with pytest.raises(RuntimeError, match="Refusing to connect to Jetson"):
        mod._resolve_jetson_ssh_auth()


def test_sync_pc_jetson_memory_fail_closed_neo4j_and_zero_mock_cognee(tmp_path, monkeypatch):
    src = (REPO_ROOT / "scripts" / "sync_pc_jetson_memory.py").read_text(encoding="utf-8")
    assert "shadow2026!" not in src
    assert "82.5" not in src
    assert "91.4" not in src
    assert "ACCEPTED_GROUND_TRUTH" not in src

    mod = _load_module("sync_pc_jetson_memory_p25", "scripts/sync_pc_jetson_memory.py")
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    neo = mod.sync_neo4j()
    assert neo["success"] is False
    assert neo["status"] == "CredentialsMissing"

    # Prepare an isolated memory directory with 1 legacy fake trajectory and 2 real Sophia rows
    traj_db = tmp_path / "trajectories.sqlite"
    with sqlite3.connect(str(traj_db)) as conn:
        conn.execute(
            "CREATE TABLE trajectories (id TEXT PRIMARY KEY, mission_id TEXT, target_protocol TEXT, "
            "tool_backend TEXT, counterexample_witness TEXT, bounty_score REAL, feedback_status TEXT)"
        )
        conn.execute(
            "INSERT INTO trajectories VALUES ('TRAJ-MOVY-NAVI-001', 'M1', 'NAVI', 'Movy', '{}', 0.945, 'ACCEPTED_GROUND_TRUTH')"
        )
        conn.commit()

    asi_db = tmp_path / "asi_arch_memory.db"
    with sqlite3.connect(str(asi_db)) as conn:
        conn.execute("CREATE TABLE sophia_episodes (episode_id TEXT PRIMARY KEY, verdict TEXT)")
        conn.execute("INSERT INTO sophia_episodes VALUES ('EP-1', 'dead_end_refuted')")
        conn.execute("INSERT INTO sophia_episodes VALUES ('EP-2', 'inconclusive')")
        conn.commit()

    res = mod.sync_cognee_and_sophia(mem_dir=str(tmp_path))
    assert res["success"] is True
    assert res["trajectories_count"] == 0, "Synthetic TRAJ-MOVY-NAVI-001 must be removed, never injected"
    assert res["sophia_episodes"] == 2
    assert res["negative_cache_entries"] == 1

    status_doc = json.loads((tmp_path / "cognee_sync_status.json").read_text(encoding="utf-8"))
    assert status_doc["negative_cache_entries"] == 1
    assert status_doc["reasoning_step_reduction_pct"] is None
    assert status_doc["retrieval_accuracy_pct"] is None


def test_jetson_daemon_benchmark_is_strictly_isolated_from_live_dbs(tmp_path):
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from edge_memory.jetson_shadow_daemon import JetsonShadowDaemon
    from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory
    from edge_memory.graphnosis_engine import GraphnosisEngine
    from edge_memory.puma_symbolic_engine import PumaSymbolicEngine

    live_mem = tmp_path / "data" / "memory"
    live_mem.mkdir(parents=True)
    live_sophia_path = live_mem / "asi_arch_memory.db"
    live_gai_path = live_mem / "graphnosis.gai"

    daemon = object.__new__(JetsonShadowDaemon)
    daemon.base_dir = tmp_path
    daemon.memory_dir = live_mem
    daemon.sophia = SophiaEpisodicMemory(db_path=str(live_sophia_path))
    daemon.graphnosis = GraphnosisEngine(file_path=str(live_gai_path))
    daemon.puma = PumaSymbolicEngine(metta_file_path=str(live_mem / "move_rules.metta"))

    class _StubKuzu:
        def benchmark_latency(self):
            return {"overall_passed": True, "stub": {"elapsed_ms": 0.1, "row_count": 0}}

    daemon.kuzu = _StubKuzu()

    try:
        before_ep = daemon.sophia.get_statistics()["total_episodes"]
        before_gn = daemon.graphnosis.get_summary()["total_nodes"]

        bench = daemon.run_full_benchmark()
        assert bench["isolated"] is True
        assert bench["sophia_stats"]["total_episodes"] == 1
        assert bench["graphnosis"]["total_assertions"] >= 1

        # Live Sophia DB and live Graphnosis .gai must remain 100% untouched!
        assert daemon.sophia.get_statistics()["total_episodes"] == before_ep
        assert daemon.graphnosis.get_summary()["total_nodes"] == before_gn
        assert not live_gai_path.exists()
    finally:
        daemon.sophia.close()
