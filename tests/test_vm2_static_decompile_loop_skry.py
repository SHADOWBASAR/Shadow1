from __future__ import annotations

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "ops"))
import vm2_static_decompile_loop as loop  # noqa: E402
from scripts import knowdit_rex_ityfuzz_graph_engine as graph_engine  # noqa: E402


def _use_fake_knowdit_script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    script = tmp_path / "import_to_neo4j.py"
    script.write_text("# offline unit-test placeholder\n", encoding="utf-8")
    monkeypatch.setattr(loop, "KNOWDIT_SCRIPT", script)
    return script


def _install_fake_neo4j_driver(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, object]]:
    calls: list[tuple[str, object]] = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class FakeDriver:
        def session(self):
            return FakeSession()

        def close(self):
            return None

    def fake_driver(uri, auth):
        calls.append((uri, auth))
        return FakeDriver()

    monkeypatch.setitem(
        sys.modules,
        "neo4j",
        SimpleNamespace(GraphDatabase=SimpleNamespace(driver=fake_driver)),
    )
    return calls


def test_rule_inventory_load_failure_is_zero_and_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        # PKG171: the loader appends ["-r", SKRY_RULES_DIR] whenever the rules dir
        # exists (true on the VM2 host); the contract is the skry list-rules head.
        assert cmd[:2] == [loop.SKRY_BIN, "--list-rules"]
        return {
            "rc": 1,
            "stdout": "",
            "stderr": "too many values to unpack (expected 1); token=do-not-export",
            "out_len": 0,
            "err_tail": "too many values to unpack (expected 1); token=do-not-export",
        }

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    result = loop.load_skry_rule_inventory()
    assert result["rule_count"] == 0
    assert result["rules_status"] == "LOAD_FAILED"
    assert result["gate_status"] == "RULES_LOAD_FAILED"
    assert result["list_rules_rc"] == 1
    assert "too many values" in result["rules_error"]
    assert "do-not-export" not in result["rules_error"]


def test_error_sanitizer_covers_json_and_quoted_spaces() -> None:
    raw = r'{"api_key":"json-secret value", "password":"part1\"part2 wert", "token":unquoted-secret}'
    cleaned = loop._bounded_skry_error(raw)
    assert "json-secret value" not in cleaned
    assert "part1" not in cleaned
    assert "part2 wert" not in cleaned
    assert "unquoted-secret" not in cleaned
    assert "<redacted>" in cleaned


def test_run_safe_preserves_early_revela_markers_and_redacts_before_tail(monkeypatch: pytest.MonkeyPatch) -> None:
    long_stderr = "x" * 13000 + r' UNKNOWN_VERSION {"password":"part1\"part2 wert"}'
    completed = SimpleNamespace(returncode=0, stdout="module 0x1::demo { }", stderr=long_stderr)
    monkeypatch.setattr(loop.subprocess, "run", lambda *args, **kwargs: completed)
    result = loop.run_safe([loop.REVELA_BIN, "-b", "demo.mv"])
    assert "UNKNOWN_VERSION" in result["stderr"]
    assert "part2 wert" not in result["stderr"]
    assert "UNKNOWN_VERSION" not in result["err_tail"] or "part2 wert" not in result["err_tail"]


def test_rule_inventory_success_and_empty_are_distinct(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = iter([
        {"rc": 0, "stdout": "- access-control\n- oracle-stale\n", "stderr": "", "out_len": 30, "err_tail": ""},
        {"rc": 0, "stdout": "", "stderr": "", "out_len": 0, "err_tail": ""},
        {"rc": 0, "stdout": "Available rules (2):\n\n  admin-bypasses-pause [INFO]\n  oracle-stale [HIGH]\n", "stderr": "", "out_len": 80, "err_tail": ""},
    ])
    monkeypatch.setattr(loop, "run_safe", lambda *args, **kwargs: next(responses))
    ok = loop.load_skry_rule_inventory()
    empty = loop.load_skry_rule_inventory()
    native_format = loop.load_skry_rule_inventory()
    assert (ok["rule_count"], ok["rules_status"], ok["list_rules_rc"]) == (2, "OK", 0)
    assert ok["gate_status"] == "OK"
    assert (empty["rule_count"], empty["rules_status"], empty["list_rules_rc"]) == (0, "EMPTY", 0)
    assert empty["gate_status"] == "RULES_EMPTY"
    assert (native_format["rule_count"], native_format["rules_status"], native_format["gate_status"]) == (2, "OK", "OK")


def test_skry_rc1_findings_remain_findings_and_do_not_touch_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "demo"
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "demo.move").write_text("module 0x1::demo {}", encoding="utf-8")
    payload = json.dumps({"violations": [{"rule": "oracle-stale", "severity": "high", "function": "demo::price"}]})
    environments = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        environments.append(env)
        return {"rc": 1, "stdout": payload, "stderr": "", "out_len": len(payload), "err_tail": ""}

    def forbidden_db(*args, **kwargs):
        raise AssertionError("Skry parsing must not open a database")

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    monkeypatch.setattr(loop.sqlite3, "connect", forbidden_db)
    result = loop.run_skry_target(target)
    assert result["rc"] == 1
    assert len(result["findings"]) == 1
    assert result["findings"][0]["rule"] == "oracle-stale"
    assert result["scanned_dirs"] == ["sources"]
    assert environments[0]["SKRY_LLM_MODE"] == "manual"


def test_sync_ssh_uses_explicit_existing_vm2_key_without_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import scripts.movy_dual_solver_sync_orchestrator as orchestrator

    queue_dir = tmp_path / "grounded_smt_queue"
    queue_dir.mkdir()
    (queue_dir / "witness.json").write_text("{}", encoding="utf-8")
    commands = []

    def fake_run(cmd, **kwargs):
        commands.append(cmd)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(orchestrator, "IS_VM", True)
    monkeypatch.setattr(orchestrator.os.path, "isfile", lambda path: True)
    monkeypatch.setattr(orchestrator.subprocess, "run", fake_run)
    monkeypatch.setenv("SHADOW_SSH_KEY_PATH", "/home/azureuser/.ssh/vm2_key.pem")
    result = orchestrator.sync_smt_and_validation_queues_to_node2(node2_host="20.83.33.78", ipc_dir=str(tmp_path))
    assert result["status"] == "SYNCED_OK"
    assert result["ssh_identity"] == "SHADOW_SSH_KEY_PATH"
    assert len(commands) == 1
    ssh_command = commands[0][commands[0].index("-e") + 1]
    assert "-i /home/azureuser/.ssh/vm2_key.pem" in ssh_command
    assert "IdentitiesOnly=yes" in ssh_command


def test_knowdit_default_without_password_keeps_exact_skip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_fake_knowdit_script(tmp_path, monkeypatch)
    monkeypatch.delenv("NEO4J_AUTH_NONE", raising=False)
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("password-less default must not probe or invoke Knowdit")

    monkeypatch.setattr(loop.socket, "create_connection", forbidden)
    monkeypatch.setattr(loop, "run_safe", forbidden)
    assert loop.maybe_run_knowdit_neo4j(tmp_path) == "SKIPPED_NO_NEO4J_PASSWORD"


@pytest.mark.parametrize("neo_uri", ["bolt://127.0.0.1:7687", "bolt://localhost:7687"])
def test_knowdit_auth_none_loopback_invokes_without_secret(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    neo_uri: str,
) -> None:
    script = _use_fake_knowdit_script(tmp_path, monkeypatch)
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    monkeypatch.setenv("NEO4J_URI", neo_uri)
    monkeypatch.setenv("NEO4J_PASSWORD", "unit-test-neo4j-secret")
    monkeypatch.setenv("NEO4J_PASS", "unit-test-neo4j-pass-secret")
    monkeypatch.setenv("SHADOW_NEO4J_PASSWORD", "unit-test-shadow-password-secret")
    monkeypatch.setenv("SHADOW_NEO4J_PASS", "unit-test-shadow-pass-secret")
    monkeypatch.setattr(loop.socket, "create_connection", lambda address, timeout: nullcontext())
    calls = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        calls.append((cmd, timeout, env, cwd))
        return {"rc": 0, "stdout": "", "stderr": "", "out_len": 0, "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    assert loop.maybe_run_knowdit_neo4j(tmp_path) == "OK"
    assert len(calls) == 1
    cmd, timeout, env, cwd = calls[0]
    assert timeout == 45
    assert cwd == str(script.parent)
    assert "--neo4j-pass" not in cmd
    assert env["NEO4J_AUTH_NONE"] == "1"
    for key in ("NEO4J_PASSWORD", "NEO4J_PASS", "SHADOW_NEO4J_PASSWORD", "SHADOW_NEO4J_PASS"):
        assert key not in env
    for secret in (
        "unit-test-neo4j-secret",
        "unit-test-neo4j-pass-secret",
        "unit-test-shadow-password-secret",
        "unit-test-shadow-pass-secret",
    ):
        assert secret not in cmd
        assert secret not in env.values()


@pytest.mark.parametrize("neo_uri", ["bolt://10.0.0.8:7687", "neo4j://127.0.0.1:7687"])
def test_knowdit_auth_none_non_loopback_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    neo_uri: str,
) -> None:
    monkeypatch.setattr(loop, "KNOWDIT_SCRIPT", tmp_path / "missing" / "import_to_neo4j.py")
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    monkeypatch.setenv("NEO4J_URI", neo_uri)
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("non-loopback AUTH_NONE must fail before probe or invocation")

    monkeypatch.setattr(loop.socket, "create_connection", forbidden)
    monkeypatch.setattr(loop, "run_safe", forbidden)
    assert loop.maybe_run_knowdit_neo4j(tmp_path) == "REJECTED_NEO4J_AUTH_NONE_NON_LOOPBACK"


def test_graph_driver_uses_auth_none_for_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install_fake_neo4j_driver(monkeypatch)
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    monkeypatch.setattr(graph_engine, "NEO4J_URI", "bolt://localhost:7687")
    monkeypatch.setattr(graph_engine, "NEO4J_PASS", "unit-test-secret-must-not-be-used")
    analysis = {"protocol": "demo", "defi_shared_objects": []}
    assert graph_engine.step_neo4j_sync(analysis) is True
    assert calls == [("bolt://localhost:7687", None)]


def test_graph_driver_rejects_auth_none_for_non_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install_fake_neo4j_driver(monkeypatch)
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    monkeypatch.setattr(graph_engine, "NEO4J_URI", "bolt://10.0.0.8:7687")
    analysis = {"protocol": "demo", "defi_shared_objects": []}
    assert graph_engine.step_neo4j_sync(analysis) is False
    assert calls == []


def test_graph_driver_preserves_credentials_without_auth_none(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install_fake_neo4j_driver(monkeypatch)
    monkeypatch.delenv("NEO4J_AUTH_NONE", raising=False)
    monkeypatch.setattr(graph_engine, "NEO4J_URI", "bolt://10.0.0.8:7687")
    monkeypatch.setattr(graph_engine, "NEO4J_USER", "neo4j")
    monkeypatch.setattr(graph_engine, "NEO4J_PASS", "unit-test-secret")
    analysis = {"protocol": "demo", "defi_shared_objects": []}
    assert graph_engine.step_neo4j_sync(analysis) is True
    assert calls == [("bolt://10.0.0.8:7687", ("neo4j", "unit-test-secret"))]
