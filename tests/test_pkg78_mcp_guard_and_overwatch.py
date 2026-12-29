"""PKG-78C unit tests: suiAuditLocal read-only default guard, watchdog path resolution, and Overwatch CLI."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sqlite3
from typing import Any

import pytest

from scripts.ops import shadow_ops_auto_error_watchdog as watchdog
from scripts.ops import shadow_overwatch_status as overwatch
from scripts.monitoring import shadow_overwatch_status as monitoring_overwatch
from sui_audit_workflow import mcp_server

REPO_ROOT = Path(__file__).resolve().parents[1]


def _call_mcp_tool_json(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Invoke a registered FastMCP tool and decode its JSON text response."""
    res = asyncio.run(mcp_server.mcp.call_tool(tool_name, arguments or {}))
    # FastMCP returns either (content_list, structured_dict) or [TextContent(...)] depending on version
    if isinstance(res, tuple) and len(res) >= 1:
        content = res[0]
    else:
        content = res
    assert content, f"Empty MCP response for {tool_name}"
    text = getattr(content[0], "text", "")
    return json.loads(text)


# ---------------------------------------------------------------------------
# 1. suiAuditLocal Read-Only Default Guard
# ---------------------------------------------------------------------------


def test_require_mcp_opt_in_helper_blocks_by_default_and_allows_on_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SHADOW_MCP_ALLOW_MUTATIONS", raising=False)
    blocked = mcp_server._require_mcp_mutation_or_network_opt_in("cognee_feedback_update")
    assert blocked is not None
    assert blocked["ok"] is False
    assert blocked["blocked_by"] == "SHADOW_MCP_READONLY_DEFAULT"
    assert blocked["tool"] == "cognee_feedback_update"

    monkeypatch.setenv("SHADOW_MCP_ALLOW_MUTATIONS", "0")
    blocked_zero = mcp_server._require_mcp_mutation_or_network_opt_in("dispatch_cloud_worker_and_search")
    assert blocked_zero is not None
    assert blocked_zero["blocked_by"] == "SHADOW_MCP_READONLY_DEFAULT"

    monkeypatch.setenv("SHADOW_MCP_ALLOW_MUTATIONS", "1")
    assert mcp_server._require_mcp_mutation_or_network_opt_in("cognee_feedback_update") is None


def test_mcp_readonly_tools_work_by_default_while_mutating_tools_are_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SHADOW_MCP_ALLOW_MUTATIONS", raising=False)

    # Pure local read-only schema tool works by default
    schema_res = _call_mcp_tool_json("check_schemas", {})
    assert schema_res.get("all_valid") is True

    # Every mutating / network / pipeline tool is fail-closed blocked via MCP dispatch
    gated_calls: list[tuple[str, dict[str, Any]]] = [
        (
            "cognee_feedback_update",
            {
                "pattern_or_module_id": "Test::mod::fn",
                "verdict": "CONTRADICTED",
                "failure_reason": "guard check",
            },
        ),
        ("dispatch_cloud_worker_and_search", {"task_prompt": "test"}),
        ("steer_cloud_code_assist_and_router", {"task": "rust_kernel", "prompt": "test"}),
        ("query_bigquery_nonlinear_graph_and_ai", {"protocol_focus": "NAVI_Prime"}),
        ("run_heavy_verification_pipeline", {"pipeline_mode": "z3_formal_proofs"}),
        ("get_live_vm_and_belobog_telemetry", {"include_graph_storage_status": False}),
        ("analyze_move_modules_asi_arch", {"move_files_json": "[]"}),
    ]
    for tool_name, args in gated_calls:
        payload = _call_mcp_tool_json(tool_name, args)
        assert payload["ok"] is False, f"{tool_name} must be blocked by default"
        assert payload["blocked_by"] == "SHADOW_MCP_READONLY_DEFAULT"
        assert payload["tool"] == tool_name


def test_mcp_cognee_feedback_allowed_when_opted_in_and_direct_helper_works_without_opt_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "asi_arch_memory.db"
    json_path = tmp_path / "cognee_feedback.json"
    monkeypatch.setenv("SHADOW_SOPHIA_DB_PATH", str(db_path))
    monkeypatch.setenv("SHADOW_COGNEE_FEEDBACK_PATH", str(json_path))
    monkeypatch.setenv("SHADOW_ISOLATED", "true")
    monkeypatch.setenv("SHADOW_DISABLE_NEO4J", "true")

    # Direct Python helper works even with default read-only MCP setting
    monkeypatch.delenv("SHADOW_MCP_ALLOW_MUTATIONS", raising=False)
    direct_res = mcp_server.record_cognee_feedback(
        pattern_or_module_id="DirectHelper::pool::swap",
        verdict="CONTRADICTED",
        failure_reason="direct CLI path",
    )
    assert direct_res["status"] == "success"
    assert db_path.is_file()
    assert json_path.is_file()

    # Opt-in allows MCP tool wrapper execution too
    monkeypatch.setenv("SHADOW_MCP_ALLOW_MUTATIONS", "1")
    mcp_res = _call_mcp_tool_json(
        "cognee_feedback_update",
        {
            "pattern_or_module_id": "McpOptIn::pool::swap",
            "verdict": "CONTRADICTED",
            "failure_reason": "opt-in MCP path",
        },
    )
    assert mcp_res["status"] == "success"
    assert mcp_res["sqlite_synced"] is True
    assert mcp_res["cognee_json_synced"] is True


# ---------------------------------------------------------------------------
# 2. Watchdog Azure / GCP Auto-Detection & Env Overrides
# ---------------------------------------------------------------------------


def test_watchdog_env_overrides_and_azure_default_resolution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom_runs = tmp_path / "custom_movy_runs"
    custom_db = tmp_path / "custom_asi.db"
    custom_shm = tmp_path / "custom_shm"
    monkeypatch.setenv("SHADOW_MOVY_RUNS", str(custom_runs))
    monkeypatch.setenv("SHADOW_ASI_MEMORY_DB", str(custom_db))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(custom_shm))

    assert watchdog.resolve_movy_runs_dir() == str(custom_runs)
    assert watchdog.resolve_asi_memory_db_path() == str(custom_db)
    assert watchdog.resolve_shm_ipc_dir() == str(custom_shm)

    # Without env overrides and when Azure/GCP paths do not exist, falls back cleanly
    monkeypatch.delenv("SHADOW_MOVY_RUNS", raising=False)
    monkeypatch.delenv("SHADOW_ASI_MEMORY_DB", raising=False)
    monkeypatch.delenv("SHADOW_SOPHIA_DB_PATH", raising=False)
    monkeypatch.setattr(watchdog.os.path, "exists", lambda _p: False)
    assert watchdog.resolve_movy_runs_dir() == "/srv/shadow/prod/movy_runs"
    assert watchdog.resolve_asi_memory_db_path() == "/opt/shadow/current/data/memory/asi_arch_memory.db"


def test_watchdog_sqlite_ro_check_and_atomic_iteration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "asi_arch_memory.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    assert watchdog.inspect_sqlite(str(db_path), force=True) == []
    missing_alerts = watchdog.inspect_sqlite(str(tmp_path / "missing.db"), force=True)
    assert len(missing_alerts) == 1
    assert missing_alerts[0]["severity"] == "CRITICAL"

    shm_dir = tmp_path / "shm"
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(watchdog, "SHM_IPC", str(shm_dir))
    monkeypatch.setattr(watchdog, "ALERTS_JSON", str(shm_dir / "ops_watchdog_alerts.json"))
    monkeypatch.setattr(watchdog, "METRICS_PROM", str(shm_dir / "ops_watchdog.prom"))
    monkeypatch.setattr(watchdog, "MOVY_RUNS", str(runs_dir))
    monkeypatch.setattr(watchdog, "SQLITE_DB", str(db_path))
    monkeypatch.setattr(watchdog, "_LAST_SQLITE_CHECK_TS", 0.0)
    monkeypatch.setattr(watchdog, "check_port", lambda _h, _p, timeout=1.0: True)

    doc = watchdog.run_watchdog_iteration()
    assert doc["total_alerts"] == 0
    assert doc["resolved_paths"]["sqlite_db"] == str(db_path)
    assert (shm_dir / "ops_watchdog_alerts.json").is_file()
    assert (shm_dir / "ops_watchdog.prom").is_file()


# ---------------------------------------------------------------------------
# 3. Cross-Node & CI Overwatch Sensor
# ---------------------------------------------------------------------------


def test_overwatch_offline_ci_report_and_honest_graph_verdicts(tmp_path: Path) -> None:
    json_out = tmp_path / "overwatch.json"
    md_out = tmp_path / "overwatch.md"

    rc = overwatch.main(
        [
            "--offline-ci",
            "--repo-root",
            str(REPO_ROOT),
            "--json-out",
            str(json_out),
            "--md-out",
            str(md_out),
        ]
    )
    assert rc == 0
    assert json_out.is_file()
    assert md_out.is_file()

    report = json.loads(json_out.read_text(encoding="utf-8"))
    assert report["mode"] == "offline-ci"
    assert report["overall_ok"] is True
    assert report["network_calls_executed"] == 0
    assert report["checks"]["gitops_protection_f27_f28"]["ok"] is True
    assert report["checks"]["gitops_protection_f27_f28"]["expected_bound_local_crates"] == 28
    assert report["checks"]["mcp_sui_audit_local_guard"]["readonly_default_enforced"] is True

    by_id = {e["id"]: e for e in report["graph_and_memory_summary"]["entries"]}
    assert by_id["sophia_iii"]["tier"] == "Tier-A"
    assert by_id["sophia_iii"]["changes_next_decision"] is True
    assert by_id["cognee_ecl"]["tier"] == "Tier-A"
    assert by_id["cognee_ecl"]["changes_next_decision"] is True
    assert by_id["graphnosis"]["tier"] == "Tier-B"
    assert by_id["graphnosis"]["changes_next_decision"] is False
    assert by_id["helixdb"]["tier"] == "Tier-A"
    assert by_id["helixdb"]["changes_next_decision"] is True
    assert by_id["puma"]["tier"] == "Tier-A"
    assert by_id["puma"]["changes_next_decision"] is True
    assert any(
        label in report["node_roles"]["lan_pc_worker"]["recommended_primary_role"]
        for label in ("Heavy Prover/Witness Worker", "Dedicated Linux Network PC")
    )

    md_text = md_out.read_text(encoding="utf-8")
    assert "SHADOW Overwatch Status" in md_text
    assert "192.168.178.61" in md_text


def test_overwatch_technical_e2_without_patched_control_never_accepts_full_loop(tmp_path: Path) -> None:
    memory = tmp_path / "data" / "memory"
    memory.mkdir(parents=True)
    (memory / "verified_findings_ledger.jsonl").write_text(
        json.dumps({"evidence_tier": "E2_TECHNICAL", "patched_control_verified": False}) + "\n",
        encoding="utf-8",
    )
    (memory / "dual_graph_verification_report.json").write_text(
        json.dumps({"status": "SUCCESS"}), encoding="utf-8"
    )

    result = overwatch._check_evidence_ledger_and_closed_loop(tmp_path)
    assert result["core_loop_accepted"] is True
    assert result["evidence_ledger"]["e2_full_patched_verified"] == 0
    assert result["evidence_ledger"]["e3_bounty_eligible"] == 0
    assert result["full_loop_accepted"] is False


@pytest.mark.parametrize(
    "e3_claim",
    [
        {"net_extraction_usd": 1000},
        {"requires_100_usd_gate": True},
        {"evidence_tier": "E3", "net_extraction_usd": 1000},
    ],
)
def test_overwatch_claimed_e3_without_independent_receipt_is_not_full_loop(
    tmp_path: Path, e3_claim: dict[str, Any]
) -> None:
    memory = tmp_path / "data" / "memory"
    memory.mkdir(parents=True)
    record = {"evidence_tier": "E2_TECHNICAL", "patched_control_verified": True, **e3_claim}
    (memory / "verified_findings_ledger.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    (memory / "dual_graph_verification_report.json").write_text(
        json.dumps({"status": "SUCCESS"}), encoding="utf-8"
    )

    result = overwatch._check_evidence_ledger_and_closed_loop(tmp_path)
    assert result["core_loop_accepted"] is (record["evidence_tier"] == "E2_TECHNICAL")
    assert result["evidence_ledger"]["e2_full_patched_verified"] == (1 if result["core_loop_accepted"] else 0)
    assert result["full_loop_accepted"] is False


def test_overwatch_capsule_disagreement_fails_offline_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    original = overwatch._check_evidence_ledger_and_closed_loop

    def _contradictory_report(root: Path) -> dict[str, Any]:
        result = original(root)
        result["full_loop_accepted"] = True
        return result

    monkeypatch.setattr(overwatch, "_check_evidence_ledger_and_closed_loop", _contradictory_report)
    report = overwatch.collect_offline_ci_report(REPO_ROOT)
    assert report["checks"]["swarm_memory_capsule_json"]["full_loop_accepted"] is False
    assert report["checks"]["closed_loop_and_evidence_ledger"]["ok"] is False
    assert report["overall_ok"] is False


def test_overwatch_live_mode_with_mocked_probes_and_path_traversal_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fake_probe(host: str, port: int, timeout_s: float = 1.5) -> dict[str, Any]:
        # config/azure-targets.json (SSOT) keeps shadow-vm1 57.162.26.130
        # (active primary) and shadow-vm2 135.222.208.253 (active heavy
        # verifier) as the only active Azure VMs; the LAN-PC is
        # 192.168.178.61 (legacy .41 retired on 2026-12-26). The pre-migration
        # rollback originals 172.191.172.47 / 20.121.136.17 (F-28, preserved)
        # and former PKG-78 Azure/GCP addresses (40.90.237.97, 20.55.83.42,
        # 20.91.202.61, 48.217.232.252, 20.83.33.78) are historical and must
        # stay unreachable in this mocked probe.
        is_azure = host in ("57.162.26.130", "135.222.208.253")
        return {
            "host": host,
            "port": port,
            "reachable": is_azure,
            "latency_ms": 12.5,
            "error": None if is_azure else "TimeoutError",
        }

    monkeypatch.setattr(overwatch, "_probe_tcp", _fake_probe)
    monkeypatch.setattr(
        overwatch,
        "_probe_gcp_live_telemetry",
        lambda *, instance, zone, project, timeout_s: {
            "instance": instance,
            "ok": False,
            "status": "UNREACHABLE_OR_COMMAND_FAILED",
        },
    )
    json_out = tmp_path / "live_overwatch.json"
    rc = monitoring_overwatch.main(
        ["--live", "--no-skip-gcp-telemetry", "--repo-root", str(REPO_ROOT), "--json-out", str(json_out)]
    )
    assert rc == 0
    report = json.loads(json_out.read_text(encoding="utf-8"))
    assert report["mode"] == "live"
    assert report["live_probes"]["tcp"]["azure_ssh_22"]["host"] == "57.162.26.130"
    assert report["live_probes"]["tcp"]["azure_ssh_22"]["reachable"] is True
    assert report["live_probes"]["tcp"]["pc_neo4j_bolt_7687"]["reachable"] is False
    assert report["live_probes"]["gcp_telemetry"]["node2_heavy"]["ok"] is False

    with pytest.raises(ValueError):
        monitoring_overwatch._validate_output_path("../escape.json")


def test_overwatch_gcp_roles_are_probed_independently_and_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, str]] = []

    def _fake_gcp_probe(*, instance: str, zone: str, project: str, timeout_s: float) -> dict[str, Any]:
        calls.append((instance, project, zone))
        if instance == "shadow-spot-recovery":
            return {"instance": instance, "ok": True, "status": "ONLINE", "metrics_sample_count": 1}
        return {"instance": instance, "ok": False, "status": "UNREACHABLE_OR_COMMAND_FAILED"}

    monkeypatch.setattr(monitoring_overwatch, "_probe_tcp", lambda host, port, timeout_s: {"reachable": False})
    monkeypatch.setattr(monitoring_overwatch, "_probe_gcp_live_telemetry", _fake_gcp_probe)
    probes = monitoring_overwatch.collect_live_probes(skip_gcp_telemetry=False)

    assert calls == [
        ("shadow-spot-recovery", "cs-poc-ztew0bop6s0tpsplajemt7d", "europe-west3-a"),
        ("shadow-gcp-worker", "groovy-camera-517513-i1", "europe-west3-b"),
    ]
    spot = probes["gcp_telemetry"]["node1_spot"]
    heavy = probes["gcp_telemetry"]["node2_heavy"]
    assert spot["ok"] is True and spot["status"] == "ONLINE"
    assert spot["project"] == "cs-poc-ztew0bop6s0tpsplajemt7d" and spot["zone"] == "europe-west3-a"
    assert heavy["instance"] == "shadow-gcp-worker"
    assert heavy["project"] == "groovy-camera-517513-i1" and heavy["zone"] == "europe-west3-b"
    assert heavy["ok"] is False and heavy["status"] == "UNREACHABLE_OR_COMMAND_FAILED"


def test_protocol1_policy_validation_and_missing_config(tmp_path: Path) -> None:
    import shutil
    config = tmp_path / "config"
    config.mkdir()
    assert overwatch._check_protocol1_policy(tmp_path)["status"] == "not_configured"
    source = REPO_ROOT / "config" / "shadow_protocol1_policy.json"
    target = config / source.name
    shutil.copyfile(source, target)
    valid = overwatch._check_protocol1_policy(tmp_path)
    assert valid["ok"] and valid["enabled"] is True
    assert valid["activation_state"] == "unverified"
    assert valid["forecast_status"] == "not_evaluated" and valid["full_loop_accepted"] is False
    data = json.loads(target.read_text(encoding="utf-8"))
    data["permissions"]["gateway_acl_changes"] = True
    target.write_text(json.dumps(data), encoding="utf-8")
    invalid = overwatch._check_protocol1_policy(tmp_path)
    assert invalid["ok"] is False and invalid["enabled"] is False


def test_protocol1_policy_rejects_executable_payload(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    data = json.loads((REPO_ROOT / "config" / "shadow_protocol1_policy.json").read_text(encoding="utf-8"))
    data["shell"] = "echo unsafe"
    (config / "shadow_protocol1_policy.json").write_text(json.dumps(data), encoding="utf-8")
    assert overwatch._check_protocol1_policy(tmp_path)["status"] == "invalid"
