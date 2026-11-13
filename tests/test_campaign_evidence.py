"""Check reporting against preserved native VM evidence, not generated findings."""
import json
from pathlib import Path

from scripts.monitoring.summarize_recovery_campaigns import prometheus


def test_native_campaign_evidence_is_labeled_as_observation():
    root = Path(__file__).resolve().parents[1]
    report = json.loads((root / 'docs/reports/live-framework-batch-2026-11-13/summary.json').read_text())
    assert len(report['campaigns']) == 2
    assert all(c['last_heartbeat']['executions'] > 0 for c in report['campaigns'])
    assert all(c['finding_verified'] is False for c in report['campaigns'])
    text = prometheus(report)
    assert 'shadow_recovery_last_heartbeat_exec_per_sec' in text
    assert 'verified_findings' not in text
    assert report['prover']['checks']['lending_pool_specs::checked_shlw_safe_spec_Check'] == 'passed'
    assert report['prover']['checks']['lending_pool_specs::checked_shlw_cetus_edge_case_spec_Check'] == 'failed'
