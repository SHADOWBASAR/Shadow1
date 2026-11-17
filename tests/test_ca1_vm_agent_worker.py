"""Targeted regression tests for CA1 (`cloud_platform/vm_agent_worker.py`).

Verifies end-to-end WP-CA1-MISSION requirements:
- Real loaded missions -> enrichment across all 5 isolated knowledge stores
- Concrete mission routing to ExecutorAgent / RealFrameworkRunner / Z3FormalProver
  (no hardcoded Cetus/integer_mate replacement)
- Normalized persistence (BigQuery schema + isolated local delta/Cognee feedback)
- Two distinct loaded missions produce demonstrably distinct contexts, runner calls,
  and persisted outputs
- Honest reporting when BigQuery, Cloud Run Swarm, Azure Foundry key, external CLIs,
  or theorem models are unavailable
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cloud_platform import vm_agent_worker as vmw  # noqa: E402
from edge_memory.cognee_ecl_feedback import CogneeEclFeedbackEngine  # noqa: E402
from src.sui_audit_workflow.adk_canonical_pipeline import SourceClass  # noqa: E402

BQ_CANONICAL_PROVER_COLUMNS = {
    "result_id",
    "protocol_name",
    "package_id",
    "module_name",
    "function_name",
    "invariant_name",
    "property_holds",
    "counterexample_found",
    "proof_timeout",
    "spec_coverage",
    "solver_engine",
    "execution_duration_ms",
    "verification_timestamp",
    "counterexample_trace",
}


class _FakeQueryJob:
    def __init__(self, rows: List[Dict[str, Any]]) -> None:
        self._rows = rows

    def result(self) -> List[Dict[str, Any]]:
        return self._rows


class _FakeBigQueryClient:
    def __init__(self, mission_rows: List[Dict[str, Any]] | None = None) -> None:
        self.mission_rows = mission_rows or []
        self.queries: List[str] = []
        self.inserted_batches: List[Dict[str, Any]] = []

    def query(self, sql: str) -> _FakeQueryJob:
        self.queries.append(sql)
        return _FakeQueryJob(self.mission_rows)

    def insert_rows_json(
        self, table_ref: str, rows: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        self.inserted_batches.append({"table_ref": table_ref, "rows": rows})
        return []


def test_ca1_two_distinct_missions_differ_across_stores_runner_and_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)

    mission_cetus = {
        "mission_id": "MISSION-CA1-CETUS-001",
        "pattern_code": "DOM-CETUS-SHLW-001",
        "severity": "CRITICAL",
        "protocol": "Cetus",
        "module_name": "clmm_math",
        "function_name": "checked_shlw",
        "title": "Cetus checked_shlw Bitmask Inversion Overflow",
        "description": "Faulty bitmask 0xFF..FF << 192 causes u256 wrap",
        "assigned_verifier": "movy_v0.0.4_sovereign_core",
    }
    mission_suilend = {
        "mission_id": "MISSION-CA1-SUILEND-003",
        "pattern_code": "DOM-HOTPOTATO-SUBST-003",
        "severity": "CRITICAL",
        "protocol": "Suilend",
        "module_name": "lending_market",
        "function_name": "repay_flash_loan",
        "title": "Flash Loan Receipt Cross-Pool Substitution",
        "description": "repay_flash_loan must verify receipt.pool_id == pool.id",
        "assigned_verifier": "sui_move_prover",
    }

    def _run_with_spies(
        mission: Dict[str, Any], fb_dir: Path
    ) -> Dict[str, Any]:
        worker = vmw.ShadowVmAgentWorker(
            local_feedback_dir=fb_dir,
            isolated_mode=True,
            allow_bigquery=False,
            allow_network=False,
            max_eval_scan=50,
        )
        route_calls: List[Tuple[SourceClass, Dict[str, Any]]] = []
        orig_route = worker.knowledge_manager.route_query

        def _spy_route(
            store_type: SourceClass, query_payload: Dict[str, Any], caller_role: str
        ) -> Any:
            route_calls.append((store_type, dict(query_payload)))
            return orig_route(store_type, query_payload, caller_role)

        monkeypatch.setattr(worker.knowledge_manager, "route_query", _spy_route)

        exec_inputs: List[Dict[str, Any]] = []
        orig_exec = worker.canonical_pipeline.executor.run_movy_concolic

        def _spy_exec(module_info: Dict[str, Any], max_eval_scan: int = 10000) -> Dict[str, Any]:
            exec_inputs.append(dict(module_info))
            return orig_exec(module_info, max_eval_scan=max_eval_scan)

        monkeypatch.setattr(
            worker.canonical_pipeline.executor, "run_movy_concolic", _spy_exec
        )

        ast_dirs: List[Path] = []
        orig_parse = worker.framework_runner.parse_package_directory

        def _spy_parse(package_dir: Path) -> Any:
            ast_dirs.append(package_dir)
            return orig_parse(package_dir)

        monkeypatch.setattr(
            worker.framework_runner, "parse_package_directory", _spy_parse
        )

        report = worker.run_single_cycle(missions=[mission])
        return {
            "report": report,
            "route_calls": route_calls,
            "exec_inputs": exec_inputs,
            "ast_dirs": ast_dirs,
            "fb_dir": fb_dir,
        }

    run_a = _run_with_spies(mission_cetus, tmp_path / "fb_a")
    run_b = _run_with_spies(mission_suilend, tmp_path / "fb_b")

    rep_a = run_a["report"]
    rep_b = run_b["report"]

    # 1. All 5 knowledge stores queried per mission with mission-specific arguments
    assert [s for s, _ in run_a["route_calls"]] == [
        SourceClass.DOKUWISSEN,
        SourceClass.CODEWISSEN,
        SourceClass.LAUFZEITWISSEN,
        SourceClass.VERIFIKATIONSWISSEN,
        SourceClass.GRAPHWISSEN,
    ]
    assert [s for s, _ in run_b["route_calls"]] == [
        SourceClass.DOKUWISSEN,
        SourceClass.CODEWISSEN,
        SourceClass.LAUFZEITWISSEN,
        SourceClass.VERIFIKATIONSWISSEN,
        SourceClass.GRAPHWISSEN,
    ]

    # Suilend mission must NOT receive hardcoded Cetus/integer_mate/belobog arguments
    suilend_route_payloads = {s: p for s, p in run_b["route_calls"]}
    assert "Suilend" in suilend_route_payloads[SourceClass.DOKUWISSEN]["query"]
    assert suilend_route_payloads[SourceClass.CODEWISSEN] == {
        "protocol": "Suilend",
        "module": "lending_market",
    }
    assert suilend_route_payloads[SourceClass.LAUFZEITWISSEN] == {
        "tool_name": "sui_move_prover"
    }
    assert "belobog" not in json.dumps(suilend_route_payloads, default=str).lower()
    assert suilend_route_payloads[SourceClass.GRAPHWISSEN]["protocol"] == "Suilend"

    ctx_a = rep_a["five_knowledge_stores_context"]["per_mission"]["MISSION-CA1-CETUS-001"]
    ctx_b = rep_b["five_knowledge_stores_context"]["per_mission"]["MISSION-CA1-SUILEND-003"]
    assert ctx_a["dokuwissen"]["matched_patterns"][0] == "DOM-CETUS-SHLW-001"
    assert ctx_b["dokuwissen"]["matched_patterns"][0] == "DOM-HOTPOTATO-SUBST-003"
    assert ctx_a["codewissen"]["package_id"] != ctx_b["codewissen"]["package_id"]
    assert ctx_a["codewissen"]["module_name"] == "clmm_math"
    assert ctx_b["codewissen"]["module_name"] == "lending_market"
    assert ctx_a["laufzeitwissen"]["tool_name"] == "movy_v0.0.4_sovereign_core"
    assert ctx_b["laufzeitwissen"]["tool_name"] == "sui_move_prover"
    assert ctx_a["laufzeitwissen"]["matched_registry_package"]["protocol"] == "Cetus"
    assert ctx_b["laufzeitwissen"]["matched_registry_package"] is None
    assert (
        ctx_a["verifikationswissen"]["matched_invariant_ids"][0]
        != ctx_b["verifikationswissen"]["matched_invariant_ids"][0]
    )
    assert ctx_a["graphwissen"]["causal_chain_mapping"] != ctx_b["graphwissen"]["causal_chain_mapping"]

    # 2. Concrete mission passed to ExecutorAgent, AST inspection, and distinct Z3 theorem
    assert len(run_a["exec_inputs"]) == 1
    assert len(run_b["exec_inputs"]) == 1
    assert run_a["exec_inputs"][0]["protocol"] == "Cetus"
    assert run_a["exec_inputs"][0]["module_name"] == "clmm_math"
    assert run_b["exec_inputs"][0]["protocol"] == "Suilend"
    assert run_b["exec_inputs"][0]["module_name"] == "lending_market"
    assert any(p.name == "suilend_defensive_audit" for p in run_b["ast_dirs"])

    exec_a = rep_a["mission_executions"][0]
    exec_b = rep_b["mission_executions"][0]
    assert exec_a["theorem_dispatched"] == "prove_cetus_checked_shlw_overflow"
    assert exec_b["theorem_dispatched"] == "prove_hotpotato_cross_pool_receipt_substitution"
    assert exec_a["verification_status"] == "COUNTEREXAMPLE_FOUND"
    assert exec_b["verification_status"] == "COUNTEREXAMPLE_FOUND"
    assert exec_b["ast_inspection"]["parsed"] is True
    assert exec_b["ast_inspection"]["modules_count"] >= 1

    # 3. Distinct ProofResults matching BigQuery schema
    proof_a = rep_a["canonical_prover_results"][0]
    proof_b = rep_b["canonical_prover_results"][0]
    assert set(proof_a.keys()) == BQ_CANONICAL_PROVER_COLUMNS
    assert set(proof_b.keys()) == BQ_CANONICAL_PROVER_COLUMNS
    assert proof_a["result_id"] != proof_b["result_id"]
    assert proof_a["protocol_name"] == "Cetus"
    assert proof_b["protocol_name"] == "Suilend"
    assert proof_a["function_name"] == "checked_shlw"
    assert proof_b["function_name"] == "repay_flash_loan"
    assert proof_a["solver_engine"] != proof_b["solver_engine"]
    assert proof_a["counterexample_trace"] != proof_b["counterexample_trace"]

    # 4. Distinct persisted local normalized outputs in isolated tmp_path
    delta_a = [
        json.loads(line)
        for line in (run_a["fb_dir"] / "sync_delta_log.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    delta_b = [
        json.loads(line)
        for line in (run_b["fb_dir"] / "sync_delta_log.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(delta_a) == 1 and len(delta_b) == 1
    assert delta_a[0]["mission_id"] == "MISSION-CA1-CETUS-001"
    assert delta_b[0]["mission_id"] == "MISSION-CA1-SUILEND-003"
    assert delta_a[0]["protocol_name"] == "Cetus"
    assert delta_b[0]["protocol_name"] == "Suilend"
    assert delta_a[0]["proof_result"]["package_id"] != delta_b[0]["proof_result"]["package_id"]
    assert delta_a[0]["bigquery_persisted"] is False
    assert delta_b[0]["bigquery_persisted"] is False

    cognee_a = json.loads((run_a["fb_dir"] / "cognee_feedback.json").read_text(encoding="utf-8"))
    cognee_b = json.loads((run_b["fb_dir"] / "cognee_feedback.json").read_text(encoding="utf-8"))
    assert "MISSION-CA1-CETUS-001" in cognee_a["mission_verdicts"]
    assert "MISSION-CA1-SUILEND-003" in cognee_b["mission_verdicts"]
    reloaded_a = CogneeEclFeedbackEngine(storage_path=str(run_a["fb_dir"] / "cognee_feedback.json"))
    reloaded_b = CogneeEclFeedbackEngine(storage_path=str(run_b["fb_dir"] / "cognee_feedback.json"))
    assert len(reloaded_a.insights) == 1
    assert len(reloaded_b.insights) == 1
    assert reloaded_a.insights[0].run_id == "MISSION-CA1-CETUS-001"
    assert reloaded_b.insights[0].run_id == "MISSION-CA1-SUILEND-003"
    assert not list(run_a["fb_dir"].glob("*.tmp*"))
    assert not list(run_b["fb_dir"].glob("*.tmp*"))


def test_ca1_bigquery_fetch_zero_belobog_remapping_and_mocked_bq_insert(
    tmp_path: Path,
) -> None:
    fake_bq = _FakeBigQueryClient(
        mission_rows=[
            {
                "mission_id": "FIND_CETUS_SHLW",
                "pattern_code": "DOM-CETUS-SHLW-001",
                "severity": "CRITICAL",
                "title": "Cetus checked_shlw Bitmask Inversion Overflow",
                "description": "Faulty bitmask 0xFF..FF << 192 causes u256 wrap",
                "assigned_verifier": "belobog_concolic_fuzzer",
            },
            {
                "mission_id": "FIND_TURBOS_TICK",
                "pattern_code": "DOM-TURBOS-SQRT-PRICE-013",
                "severity": "HIGH",
                "title": "Turbos CLMM get_sqrt_price_at_tick Underflow",
                "description": "Tick math shift underflow in tick_math::get_sqrt_price_at_tick",
                "assigned_verifier": "z3_formal_prover",
            },
        ]
    )
    worker = vmw.ShadowVmAgentWorker(
        local_feedback_dir=tmp_path,
        bq_client=fake_bq,
        isolated_mode=True,
        allow_network=False,
        max_eval_scan=50,
    )

    report = worker.run_single_cycle(limit=2)

    assert report["mission_fetch_status"]["source"] == "bigquery"
    assert report["missions_pulled"] == 2
    assert len(fake_bq.queries) == 1
    assert "canonical_finding_nodes" in fake_bq.queries[0]

    # Zero-Belobog enforcement: legacy assigned_verifier remapped cleanly to Movy
    norm_cetus, norm_turbos = report["normalized_missions"]
    assert norm_cetus["requested_verifier"] == "belobog_concolic_fuzzer"
    assert norm_cetus["active_verifier"] == "movy_v0.0.4_sovereign_core"
    assert norm_cetus["zero_belobog_remapped"] is True
    assert norm_turbos["protocol"] == "Turbos"
    assert norm_turbos["module"] == "tick_math"
    assert norm_turbos["function"] == "get_sqrt_price_at_tick"
    assert norm_turbos["zero_belobog_remapped"] is False

    # BigQuery canonical_prover_results received two distinct 14-column ProofResults
    assert report["bigquery_persistence"]["persisted_to_bigquery"] is True
    assert report["bigquery_persistence"]["rows_inserted"] == 2
    assert len(fake_bq.inserted_batches) == 1
    inserted_rows = fake_bq.inserted_batches[0]["rows"]
    assert len(inserted_rows) == 2
    assert {r["protocol_name"] for r in inserted_rows} == {"Cetus", "Turbos"}
    for row in inserted_rows:
        assert set(row.keys()) == BQ_CANONICAL_PROVER_COLUMNS

    delta_lines = (tmp_path / "sync_delta_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(delta_lines) == 2
    assert json.loads(delta_lines[0])["bigquery_persisted"] is True
    assert json.loads(delta_lines[1])["protocol_name"] == "Turbos"


def test_ca1_honest_unavailability_and_prior_feedback_reload_via_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHADOW_ISOLATED", "true")
    monkeypatch.setenv("SHADOW_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)

    worker = vmw.ShadowVmAgentWorker(max_eval_scan=50)
    custom_mission = {
        "mission_id": "MISSION-UNMODELED-999",
        "pattern_code": "DOM-CUSTOM-UNMODELED-999",
        "protocol": "CustomVault",
        "module_name": "vault_core",
        "function_name": "unmodeled_withdraw",
        "assigned_verifier": "sui_move_prover",
        "title": "CustomVault unmodeled withdraw check",
        "description": "Custom mission without Z3 theorem or local sui-prover binary",
    }

    report = worker.run_single_cycle(missions=[custom_mission])

    assert report["cloud_run_swarm_bridge"]["health"] == "skipped_isolated"
    assert report["azure_foundry_model_router"]["status"] in {
        "UNCONFIGURED_NO_API_KEY",
        "CONFIGURED_NOT_PROBED",
    }
    assert report["azure_foundry_model_router"]["status"] != "READY"
    assert report["bigquery_persistence"]["persisted_to_bigquery"] is False
    assert (
        report["bigquery_persistence"]["reason"] == "bigquery_disabled_isolated_mode"
    )

    exec_item = report["mission_executions"][0]
    assert exec_item["theorem_dispatched"] is None
    assert exec_item["external_cli_status"]["executed"] is False
    assert exec_item["verification_status"] == "UNVERIFIED_TOOL_OR_MODEL_UNAVAILABLE"

    proof = report["canonical_prover_results"][0]
    assert proof["protocol_name"] == "CustomVault"
    assert proof["module_name"] == "vault_core"
    assert proof["function_name"] == "unmodeled_withdraw"
    assert proof["property_holds"] is False
    assert proof["counterexample_found"] is False
    assert proof["solver_engine"].startswith("unverified:")

    # Local feedback persisted under SHADOW_DATA_DIR/memory/
    mem_dir = tmp_path / "memory"
    assert (mem_dir / "sync_delta_log.jsonl").is_file()
    cognee_data = json.loads((mem_dir / "cognee_feedback.json").read_text(encoding="utf-8"))
    assert (
        cognee_data["mission_verdicts"]["MISSION-UNMODELED-999"]["verification_status"]
        == "UNVERIFIED_TOOL_OR_MODEL_UNAVAILABLE"
    )
    assert cognee_data["strategy_penalties"]

    # Subsequent enrichment loads persisted prior Cognee feedback into Verifikationswissen
    second_ctx = worker.enrich_with_5_knowledge_stores(
        "CustomVault", "vault_core", mission=custom_mission
    )
    assert any(
        str(inv_id).startswith("PRIOR-FEEDBACK-MISSION-UNMODELED-999")
        for inv_id in second_ctx["verifikationswissen"]["matched_invariant_ids"]
    )


def test_ca1_cli_once_reads_missions_file_and_writes_isolated_feedback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missions_file = tmp_path / "missions.jsonl"
    missions = [
        {
            "mission_id": "CLI-NAVI-001",
            "pattern_code": "DOM-NAVI-PRIME-006",
            "protocol": "NAVI_Prime",
            "module_name": "lending",
            "function_name": "liquidate",
            "assigned_verifier": "z3_formal_prover",
        },
        {
            "mission_id": "CLI-SUILEND-030",
            "pattern_code": "DOM-SUILEND-CTOKEN-REDEMPTION-030",
            "protocol": "Suilend",
            "module_name": "reserve",
            "function_name": "redeem_ctokens",
            "assigned_verifier": "movy_v0.0.4_sovereign_core",
        },
    ]
    missions_file.write_text(
        "\n".join(json.dumps(m) for m in missions) + "\n", encoding="utf-8"
    )
    fb_dir = tmp_path / "cli_feedback"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "vm_agent_worker.py",
            "--once",
            "--isolated",
            "--feedback-dir",
            str(fb_dir),
            "--missions-file",
            str(missions_file),
        ],
    )

    vmw.main()
    stdout_payload = json.loads(capsys.readouterr().out)

    assert stdout_payload["worker_status"] == "CYCLE_COMPLETED"
    assert stdout_payload["mission_fetch_status"]["source"] == "local_file"
    assert stdout_payload["verification_summary"]["total_proofs"] == 2
    assert stdout_payload["verification_summary"]["protocols_covered"] == 2
    assert (fb_dir / "sync_delta_log.jsonl").is_file()
    assert (fb_dir / "cognee_feedback.json").is_file()
