"""PKG-21B regression tests:
1. OpenClaw Blindreview #2: `read_lockfree_kuzu_summary_and_dual_graph` checks `movy_l0_l9_status.json` /
   `kuzu_index_complete` / `index_status` strictly fail-closed (`WITHDRAWN_FAIL_CLOSED` -> `fresh=False`).
2. BigQuery mirror + Move security corpus defect signatures wired into 64-dim Kùzu vector query bank
   (`query_similar_cpg_functions`) to match & boost live Move functions in `movy_control_<target>.json`.
3. `config/cloud-ops-agent-config.yaml` valid YAML without expensive per-line regex severity pipelines
   on `syslog` / `kern.log` / `shadow-rust-controller.log`, while preserving `shadow-*` error logs & metrics.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def test_pkg21_blindreview2_lockfree_summary_reader_withdrawn_fail_closed(tmp_path: Path) -> None:
    from scripts.movy_dual_solver_sync_orchestrator import read_lockfree_kuzu_summary_and_dual_graph

    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    summary_path = ipc_dir / "kuzu_l2_summary.json"
    status_path = ipc_dir / "movy_l0_l9_status.json"

    # Case 1: summary has schema_valid=True BUT kuzu_index_complete=False / WITHDRAWN_FAIL_CLOSED
    summary_path.write_text(
        json.dumps(
            {
                "kuzu_nodes": 512,
                "kuzu_edges": 1024,
                "kuzu_schema_valid": True,
                "kuzu_index_complete": False,
                "index_status": "WITHDRAWN_FAIL_CLOSED",
            }
        ),
        encoding="utf-8",
    )
    res1 = read_lockfree_kuzu_summary_and_dual_graph(ipc_dir=str(ipc_dir), workspace_dir=tmp_path)
    assert res1["fresh"] is False
    assert res1["index_complete"] is False
    assert res1["index_status"] == "WITHDRAWN_FAIL_CLOSED"

    # Case 2: summary claims complete=True, BUT movy_l0_l9_status.json says WITHDRAWN_FAIL_CLOSED / DEGRADED
    summary_path.write_text(
        json.dumps(
            {
                "kuzu_nodes": 512,
                "kuzu_edges": 1024,
                "kuzu_schema_valid": True,
                "kuzu_index_complete": True,
                "index_status": "COMPLETE",
            }
        ),
        encoding="utf-8",
    )
    status_path.write_text(
        json.dumps(
            {
                "status": "DEGRADED",
                "kuzu_index_complete": False,
                "index_status": "WITHDRAWN_FAIL_CLOSED",
            }
        ),
        encoding="utf-8",
    )
    res2 = read_lockfree_kuzu_summary_and_dual_graph(ipc_dir=str(ipc_dir), workspace_dir=tmp_path)
    assert res2["fresh"] is False
    assert res2["index_complete"] is False
    assert res2["index_status"] == "WITHDRAWN_FAIL_CLOSED"

    # Case 3: Both agree index is COMPLETE and schema_valid=True
    status_path.write_text(
        json.dumps(
            {
                "status": "ONLINE",
                "kuzu_index_complete": True,
                "index_status": "COMPLETE",
            }
        ),
        encoding="utf-8",
    )
    res3 = read_lockfree_kuzu_summary_and_dual_graph(ipc_dir=str(ipc_dir), workspace_dir=tmp_path)
    assert res3["fresh"] is True
    assert res3["index_complete"] is True
    assert res3["index_status"] == "COMPLETE"


def test_pkg21_bq_and_corpus_vector_bank_matches_and_boosts_live_functions(tmp_path: Path) -> None:
    from scripts.movy_dual_solver_sync_orchestrator import load_bq_and_corpus_defect_signatures
    from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine

    sigs = load_bq_and_corpus_defect_signatures(workspace_dir=REPO_ROOT)
    assert sigs["bq_count"] >= 20
    assert sigs["corpus_count"] >= 20
    assert len(sigs["defect_classes"]) >= 4

    # Create a Move package containing oracle, liquidation, and flash-loan patterns
    pkg_dir = tmp_path / "suilend"
    (pkg_dir / "sources").mkdir(parents=True, exist_ok=True)
    (pkg_dir / "Move.toml").write_text(
        '[package]\nname = "suilend"\nversion = "0.0.1"\nedition = "2024.beta"\n',
        encoding="utf-8",
    )
    (pkg_dir / "sources" / "lending_market.move").write_text(
        """
module suilend::lending_market {
    public entry fun borrow_with_pyth_oracle(
        reserve: &mut Reserve,
        price_info: &PriceInfoObject,
        amount: u64,
    ) {
        let _rate = util_rate(reserve);
        assert!(amount > 0, 1);
    }

    public fun liquidate_obligation(
        reserve: &mut Reserve,
        collateral_amount: u64,
        debt_amount: u64,
    ): u64 {
        (collateral_amount * 105) / (debt_amount + 1)
    }

    public fun flash_loan_repay(pool: &mut Pool, receipt: u64): u64 {
        receipt + 1
    }
}
""",
        encoding="utf-8",
    )

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_db_path=str(tmp_path / "l2_db"),
        kuzu_cpg_db_path=str(tmp_path / "cpg.db"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[str(tmp_path)],
        run_movy_campaigns=False,
    )
    engine.discover_packages()
    report = engine.execute_full_cycle()
    cpg_sync = report["autonomous_non_triplet"]["kuzu_cpg_sync"]
    assert cpg_sync["bq_defect_signatures_count"] >= 20
    assert cpg_sync["corpus_defect_signatures_count"] >= 20
    assert cpg_sync["bq_corpus_vector_matches_count"] > 0
    assert len(cpg_sync["matched_bq_corpus_defect_classes"]) >= 2

    ctrl = json.loads((Path(engine.shm_dir) / "movy_control_suilend.json").read_text(encoding="utf-8"))
    assert ctrl["bq_corpus_vector_matches_count"] > 0
    assert len(ctrl["bq_corpus_defect_classes_matched"]) >= 2
    assert ctrl["cpg_vector_boost_factor"] > 1.0
    assert any(
        h.get("matched_source") in ("bigquery_mirror", "move_security_corpus")
        for h in ctrl["kuzu_vector_similarity_matches"]
    )


def test_pkg21_cloud_ops_agent_config_valid_yaml_and_low_cpu_pipelines() -> None:
    cfg_path = REPO_ROOT / "config" / "cloud-ops-agent-config.yaml"
    raw_text = cfg_path.read_text(encoding="utf-8")
    cfg = yaml.safe_load(raw_text)
    assert isinstance(cfg, dict)

    logging_sec = cfg["logging"]
    receivers = logging_sec["receivers"]
    processors = logging_sec["processors"]
    pipelines = logging_sec["service"]["pipelines"]

    # High-CPU regex severity scan / double-copy / (?s).* omit_if stages must be removed
    for heavy_proc in (
        "stage_severity_scan",
        "extract_warning_severity",
        "extract_error_severity",
        "map_extracted_severity",
    ):
        assert heavy_proc not in processors
    active_lines = [ln for ln in raw_text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    assert "(?s).*" not in "\n".join(active_lines)

    # Critical shadow-* error logs, journald, structured JSONL, and Prometheus metrics remain active
    assert "shadow_journald_pipeline" in pipelines
    assert "structured_json_pipeline" in pipelines
    assert "shadow_controller_pipeline" in pipelines
    assert "/mnt/disks/shadow-data/shadow-rust-controller.log" in receivers["shadow_controller_logs"]["include_paths"]
    assert "/mnt/disks/shadow-data/movy_runs/*/output_latest/eval.jsonl" in receivers["ucb1_and_execution_jsonl"]["include_paths"]
    assert "/mnt/disks/shadow-data/movy_runs/*.log" not in receivers["movy_logs"]["include_paths"]

    scrape_jobs = cfg["metrics"]["receivers"]["prometheus_metrics"]["config"]["scrape_configs"]
    targets = [t for job in scrape_jobs for sc in job["static_configs"] for t in sc["targets"]]
    assert "127.0.0.1:9101" in targets
    assert "127.0.0.1:9090" in targets
