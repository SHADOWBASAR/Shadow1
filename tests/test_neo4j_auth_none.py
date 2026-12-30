"""Mock-only contract tests for explicit loopback-only Neo4j auth-none."""

from __future__ import annotations

import importlib
import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from scripts.monitoring import shadow_prometheus_exporter as exporter
from src.sui_audit_workflow.memory_graph import Neo4jMirrorBridge
from src.sui_audit_workflow.neo4j_auth import neo4j_driver_auth


@pytest.mark.parametrize("scheme", ["bolt", "http", "https"])
@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_auth_none_accepts_only_supported_loopback_endpoints(
    monkeypatch: pytest.MonkeyPatch, scheme: str, host: str
) -> None:
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    uri = f"{scheme}://{host}:7687"
    assert neo4j_driver_auth(uri, ("unused-user", "unused-password")) is None


@pytest.mark.parametrize(
    "uri",
    [
        "bolt://192.168.178.41:7687",
        "https://example.com:7473",
        "neo4j://localhost:7687",
        "bolt://[::1]:7687",
    ],
)
def test_auth_none_rejects_non_loopback_or_unsupported_uri(
    monkeypatch: pytest.MonkeyPatch, uri: str
) -> None:
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    with pytest.raises(ValueError, match="127.0.0.1 or localhost"):
        neo4j_driver_auth(uri, ("unused-user", "unused-password"))


@pytest.mark.parametrize("flag", [None, "0", "true"])
def test_auth_none_disabled_preserves_legacy_auth(
    monkeypatch: pytest.MonkeyPatch, flag: str | None
) -> None:
    if flag is None:
        monkeypatch.delenv("NEO4J_AUTH_NONE", raising=False)
    else:
        monkeypatch.setenv("NEO4J_AUTH_NONE", flag)
    legacy_auth = ("existing-user", "existing-password")
    assert neo4j_driver_auth("bolt://192.168.178.41:7687", legacy_auth) is legacy_auth


def test_explicit_alice_secret_without_auth_none_is_preserved_exactly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NEO4J_AUTH_NONE", raising=False)
    credentials = ("alice", "secret")
    assert neo4j_driver_auth("bolt://192.168.178.41:7687", credentials) is credentials


@pytest.mark.parametrize("mode", ["regular_src", "regular_root", "direct_src", "direct_root"])
def test_memory_graph_imports_in_clean_src_and_root_contexts(mode: str, tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    src = root / "src"
    selected = src if mode.endswith("src") else root
    excluded = root if mode.endswith("src") else src
    if mode.startswith("regular"):
        module_name = "sui_audit_workflow.memory_graph" if mode.endswith("src") else "src.sui_audit_workflow.memory_graph"
        load_code = f"module = importlib.import_module({module_name!r})"
    else:
        load_code = (
            f"spec = importlib.util.spec_from_file_location('isolated_memory_graph_{mode}', {str(root / 'src/sui_audit_workflow/memory_graph.py')!r})\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "sys.modules[spec.name] = module\n"
            "spec.loader.exec_module(module)"
        )
    code = (
        "import importlib, importlib.util, sys\n"
        f"sys.path.insert(0, {str(selected)!r})\n"
        f"assert {str(selected)!r} in sys.path\n"
        f"assert {str(excluded)!r} not in sys.path\n"
        f"{load_code}\n"
        "assert callable(module.neo4j_driver_auth)\n"
        "print(module.__name__)"
    )
    proc = subprocess.run(
        [sys.executable, "-E", "-c", code],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr


def test_sync_all_stores_remote_auth_none_continues_independent_stores(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from edge_memory import sync_unified_multi_graph as sync_module

    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    continued: list[str] = []

    def _stub(name: str):
        def _run(*args: object, **kwargs: object) -> dict[str, str]:
            continued.append(name)
            return {"status": "FIXTURE_CONTINUED"}

        return _run

    for name in (
        "sync_arcadedb_store",
        "sync_ladybug_store",
        "sync_helixdb_store",
        "sync_duckdb_pgq_store",
        "load_native_bq_offline_tables_into_duckpgq_and_neo4j",
        "publish_kuzu_shm_fresh_index_and_status",
        "publish_arrow_ipc_streams_and_telemetry",
        "recompute_leontief_priors_from_graph",
        "publish_ipc_cognitive_and_atlas_artifacts",
        "heal_shm_from_memory_mirror",
    ):
        monkeypatch.setattr(sync_module, name, _stub(name))
    route_factory = Mock(side_effect=AssertionError("remote route resolution must be skipped"))
    monkeypatch.setattr(sync_module, "resolve_standalone_bolt_endpoint", route_factory)
    driver_factory = Mock()
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))

    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        result = sync_module.sync_all_stores(
            memory_dir=tmp_path / "memory",
            catalog_path=Path(__file__).resolve().parents[1] / "data/knowledge/advanced_domain_catalog.json",
            neo4j_uri="bolt://192.168.178.41:7687",
            enable_parity_stores=True,
        )

    assert result["neo4j"]["status"].startswith("SKIPPED_AUTH_NONE_NON_LOOPBACK:")
    assert result["kuzu_db"]["counts"]["missions_4d"] == 796
    assert "sync_ladybug_store" in continued
    assert "sync_helixdb_store" in continued
    assert "publish_arrow_ipc_streams_and_telemetry" in continued
    route_factory.assert_not_called()
    driver_factory.assert_not_called()


def test_movy_sync_remote_auth_none_continues_kuzu_and_ladybug(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from scripts import movy_dual_solver_sync_orchestrator as orchestrator
    from tests.test_movy_repo_info_reader_wiring import _isolated, _writer_repo

    _isolated(monkeypatch, tmp_path)
    _writer_repo(tmp_path)
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")
    monkeypatch.setattr(orchestrator, "NEO4J_URI", "bolt://192.168.178.41:7687")
    monkeypatch.setattr(orchestrator, "LADYBUG_DB_PATH", str(tmp_path / "isolated.lbug"))
    monkeypatch.setattr(orchestrator, "SHM_IPC", str(tmp_path / "ipc"))
    continued: list[str] = []

    def _kuzu(operation: str, payload: dict, timeout_secs: float) -> dict:
        continued.append("kuzu")
        return {"ok": True, "ingest_stats": {"mode": "fixture_sync"}}

    def _ladybug(operation: str, payload: dict, timeout_secs: float) -> dict:
        continued.append("ladybug")
        return {
            "ok": True,
            "mode": "fixture_sync",
            "arrow_stats": {"status": "PUBLISHED", "l2_backend": "ladybug"},
        }

    monkeypatch.setattr(orchestrator, "_run_kuzu_isolated_subprocess", _kuzu)
    monkeypatch.setattr(orchestrator, "_run_ladybug_isolated_subprocess", _ladybug)
    driver_factory = Mock()
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))

    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        result = orchestrator.sync_movy_graphs_to_neo4j_and_kuzu()

    assert continued == ["kuzu", "ladybug"]
    assert result["neo4j_synced"] is False
    assert result["neo4j_status"] == "SKIPPED_AUTH_NONE_NON_LOOPBACK"
    assert "127.0.0.1 or localhost" in result["neo4j_error"]
    assert result["kuzu_synced"] is True
    assert result["ladybug_synced"] is True
    driver_factory.assert_not_called()


class _FakeSession:
    def __init__(self, counts: tuple[int, int, int]) -> None:
        self.counts = counts

    def __enter__(self) -> "_FakeSession":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def run(self, query: str) -> SimpleNamespace:
        if "DualGraphNode" in query:
            count = self.counts[2]
        elif "MATCH (n)" in query:
            count = self.counts[0]
        else:
            count = self.counts[1]
        return SimpleNamespace(single=lambda: {"cnt": count})


class _FakeExporterDriver:
    def __init__(self, counts: tuple[int, int, int]) -> None:
        self.counts = counts
        self.closed = False

    def get_server_info(self) -> SimpleNamespace:
        return SimpleNamespace(agent="Neo4j")

    def session(self) -> _FakeSession:
        return _FakeSession(self.counts)

    def close(self) -> None:
        self.closed = True


def test_sync_all_stores_rejects_remote_fallback_and_continues_stores(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from edge_memory import sync_unified_multi_graph as sync_module

    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    continued: list[str] = []

    def _stub(name: str):
        def _run(*args: object, **kwargs: object) -> dict[str, str]:
            continued.append(name)
            return {"status": "FIXTURE_CONTINUED"}

        return _run

    for name in (
        "sync_arcadedb_store",
        "sync_ladybug_store",
        "sync_helixdb_store",
        "sync_duckdb_pgq_store",
        "load_native_bq_offline_tables_into_duckpgq_and_neo4j",
        "publish_kuzu_shm_fresh_index_and_status",
        "publish_arrow_ipc_streams_and_telemetry",
        "recompute_leontief_priors_from_graph",
        "publish_ipc_cognitive_and_atlas_artifacts",
        "heal_shm_from_memory_mirror",
    ):
        monkeypatch.setattr(sync_module, name, _stub(name))
    monkeypatch.setattr(
        sync_module,
        "resolve_standalone_bolt_endpoint",
        lambda *args, **kwargs: {
            "reachable": True,
            "uri": "bolt://192.168.178.41:7687",
            "backend": "remote_bolt",
        },
    )
    driver_factory = Mock()
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))

    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        result = sync_module.sync_all_stores(
            memory_dir=tmp_path / "memory",
            catalog_path=Path(__file__).resolve().parents[1] / "data/knowledge/advanced_domain_catalog.json",
            neo4j_uri="bolt://127.0.0.1:7687",
            enable_parity_stores=True,
        )

    assert result["neo4j"]["status"].startswith("OFFLINE_OR_UNAVAILABLE:")
    assert result["kuzu_db"]["counts"]["missions_4d"] == 796
    assert "sync_ladybug_store" in continued
    assert "sync_helixdb_store" in continued
    driver_factory.assert_not_called()


def test_exporter_probe_uses_auth_none_and_returns_real_mock_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    monkeypatch.setattr(exporter, "check_socket", lambda host, port: 1)
    driver = _FakeExporterDriver((19, 23, 7))
    driver_factory = Mock(return_value=driver)
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))

    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        assert exporter.probe_neo4j_metrics() == (19, 23, 7)

    driver_factory.assert_called_once_with("bolt://127.0.0.1:7687", auth=None)
    assert driver.closed is True


@pytest.mark.parametrize(
    ("flag", "expected_auth"),
    [
        ("1", None),
        (None, ("existing-user", "existing-password")),
    ],
)
def test_memory_bridge_driver_auth_contract(
    monkeypatch: pytest.MonkeyPatch,
    flag: str | None,
    expected_auth: tuple[str, str] | None,
) -> None:
    if flag is None:
        monkeypatch.delenv("NEO4J_AUTH_NONE", raising=False)
    else:
        monkeypatch.setenv("NEO4J_AUTH_NONE", flag)
    monkeypatch.setenv("NEO4J_USER", "existing-user")
    monkeypatch.setenv("NEO4J_PASSWORD", "existing-password")
    driver = Mock()
    driver_factory = Mock(return_value=driver)
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))
    uri = "bolt://127.0.0.1:7687"

    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        bridge = Neo4jMirrorBridge(bolt_uri=uri, memory=Mock())

    driver_factory.assert_called_once_with(
        uri,
        auth=expected_auth,
        connection_timeout=2.0,
        max_connection_lifetime=3600,
    )
    driver.verify_connectivity.assert_called_once_with()
    assert bridge.failover_active is False
    bridge.close()


def test_memory_bridge_rejects_remote_auth_none_before_driver_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    driver_factory = Mock()
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))

    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        with pytest.raises(ValueError, match="127.0.0.1 or localhost"):
            Neo4jMirrorBridge(bolt_uri="bolt://192.168.178.41:7687", memory=Mock())

    driver_factory.assert_not_called()


def test_memory_bridge_explicit_alice_secret_reaches_driver_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NEO4J_AUTH_NONE", raising=False)
    credentials = ("alice", "secret")
    driver = Mock()
    driver_factory = Mock(return_value=driver)
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))
    uri = "bolt://127.0.0.1:7687"

    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        bridge = Neo4jMirrorBridge(bolt_uri=uri, auth=credentials, memory=Mock())

    assert bridge.auth is credentials
    driver_factory.assert_called_once_with(
        uri,
        auth=credentials,
        connection_timeout=2.0,
        max_connection_lifetime=3600,
    )
    bridge.close()
