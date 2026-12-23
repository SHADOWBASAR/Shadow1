from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "ops"))
import vm2_static_decompile_loop as loop  # noqa: E402


def test_rule_inventory_load_failure_is_zero_and_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        assert cmd == [loop.SKRY_BIN, "--list-rules"]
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
    assert result["list_rules_rc"] == 1
    assert "too many values" in result["rules_error"]
    assert "do-not-export" not in result["rules_error"]


def test_error_sanitizer_covers_json_and_quoted_spaces() -> None:
    raw = '{"api_key":"json-secret value", "password":"full secret value"} token=plain-secret'
    cleaned = loop._bounded_skry_error(raw)
    assert "json-secret value" not in cleaned
    assert "full secret value" not in cleaned
    assert "plain-secret" not in cleaned
    assert "<redacted>" in cleaned


def test_rule_inventory_success_and_empty_are_distinct(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = iter([
        {"rc": 0, "stdout": "- access-control\n- oracle-stale\n", "stderr": "", "out_len": 30, "err_tail": ""},
        {"rc": 0, "stdout": "", "stderr": "", "out_len": 0, "err_tail": ""},
    ])
    monkeypatch.setattr(loop, "run_safe", lambda *args, **kwargs: next(responses))
    ok = loop.load_skry_rule_inventory()
    empty = loop.load_skry_rule_inventory()
    assert (ok["rule_count"], ok["rules_status"], ok["list_rules_rc"]) == (2, "OK", 0)
    assert (empty["rule_count"], empty["rules_status"], empty["list_rules_rc"]) == (0, "EMPTY", 0)


def test_skry_rc1_findings_remain_findings_and_do_not_touch_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "demo"
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "demo.move").write_text("module 0x1::demo {}", encoding="utf-8")
    payload = json.dumps({"violations": [{"rule": "oracle-stale", "severity": "high", "function": "demo::price"}]})

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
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
