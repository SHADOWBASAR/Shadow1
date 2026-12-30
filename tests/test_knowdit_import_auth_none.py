"""Mock-only Knowdit importer tests for loopback-only Neo4j auth-none."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest


class _FakeSession:
    def __enter__(self) -> "_FakeSession":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute_write(self, work, data: dict) -> None:
        work(self, data)

    def run(self, *args: object, **kwargs: object) -> None:
        return None


class _FakeDriver:
    def __init__(self) -> None:
        self.closed = False

    def session(self) -> _FakeSession:
        return _FakeSession()

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def knowdit_importer():
    path = Path(__file__).resolve().parents[1] / "external_frameworks/knowdit/import_to_neo4j.py"
    spec = importlib.util.spec_from_file_location("knowdit_import_auth_none_under_test", path)
    module = importlib.util.module_from_spec(spec)
    driver_factory = Mock(return_value=_FakeDriver())
    neo4j_module = SimpleNamespace(GraphDatabase=SimpleNamespace(driver=driver_factory))
    with patch.dict(sys.modules, {"neo4j": neo4j_module}):
        spec.loader.exec_module(module)
    return module, driver_factory


@pytest.mark.parametrize("scheme", ["bolt", "http", "https"])
@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_knowdit_auth_none_uses_no_credentials_only_on_loopback(
    knowdit_importer, monkeypatch: pytest.MonkeyPatch, scheme: str, host: str
) -> None:
    module, driver_factory = knowdit_importer
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    uri = f"{scheme}://{host}:7687"

    module.import_to_neo4j(uri, "alice", "secret", "project", {"nodes": [], "edges": []})

    driver_factory.assert_called_once_with(uri, auth=None)
    assert driver_factory.return_value.closed is True


@pytest.mark.parametrize(
    "uri",
    [
        "bolt://192.168.178.41:7687",
        "https://example.com:7473",
        "neo4j://localhost:7687",
        "bolt://[::1]:7687",
    ],
)
def test_knowdit_auth_none_rejects_remote_or_unsupported_uri_before_driver(
    knowdit_importer, monkeypatch: pytest.MonkeyPatch, uri: str
) -> None:
    module, driver_factory = knowdit_importer
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")

    with pytest.raises(ValueError, match="127.0.0.1 or localhost"):
        module.import_to_neo4j(uri, "alice", "secret", "project", {"nodes": [], "edges": []})

    driver_factory.assert_not_called()


def test_knowdit_cli_auth_none_without_password_or_secret_env(
    knowdit_importer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module, driver_factory = knowdit_importer
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    for key in ("NEO4J_PASSWORD", "NEO4J_PASS", "SHADOW_NEO4J_PASSWORD", "SHADOW_NEO4J_PASS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KNOWDIT_WORKSPACE_ROOT", str(tmp_path))
    project = tmp_path / "project"
    output = tmp_path / "res"
    project.mkdir()
    output.mkdir()
    (output / "output_graph.json").write_text('{"nodes": [], "edges": []}', encoding="utf-8")
    monkeypatch.setattr(module, "build_move_project", Mock())
    monkeypatch.setattr(module, "run_command", Mock())
    monkeypatch.setattr(
        sys,
        "argv",
        ["import_to_neo4j.py", "project", "--project-name", "project"],
    )

    module.main()

    driver_factory.assert_called_once_with("bolt://localhost:7687", auth=None)
    assert driver_factory.return_value.closed is True


def test_knowdit_cli_default_credentials_remain_compatible(
    knowdit_importer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module, driver_factory = knowdit_importer
    monkeypatch.delenv("NEO4J_AUTH_NONE", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KNOWDIT_WORKSPACE_ROOT", str(tmp_path))
    project = tmp_path / "project"
    output = tmp_path / "res"
    project.mkdir()
    output.mkdir()
    (output / "output_graph.json").write_text('{"nodes": [], "edges": []}', encoding="utf-8")
    monkeypatch.setattr(module, "build_move_project", Mock())
    monkeypatch.setattr(module, "run_command", Mock())
    monkeypatch.setattr(
        sys,
        "argv",
        ["import_to_neo4j.py", "project", "--project-name", "project"],
    )

    module.main()

    driver_factory.assert_called_once_with(
        "bolt://localhost:7687",
        auth=("neo4j", "password"),
    )
    assert driver_factory.return_value.closed is True
