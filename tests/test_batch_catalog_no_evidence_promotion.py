import hashlib
import json

import pytest

from scripts.ops.batch_verify_100plus_catalog import run_batch_verification


def inventory(tmp_path, findings, seeds=None):
    catalog = tmp_path / 'catalog.json'
    seed_file = tmp_path / 'seeds.json'
    output = tmp_path / 'inventory.json'
    catalog.write_text(json.dumps({'findings': findings}), encoding='utf-8')
    if seeds is not None:
        seed_file.write_text(json.dumps(seeds), encoding='utf-8')
    summary = run_batch_verification(catalog, seed_file, output)
    return summary, json.loads(output.read_text(encoding='utf-8'))


@pytest.mark.parametrize('tvl', [0, 1_000_000, None])
def test_catalog_claims_and_seeds_never_become_execution_evidence(tmp_path, tvl):
    summary, payload = inventory(tmp_path, [{
        'finding_id': 'claim-1', 'protocol': 'cetus_clmm',
        'affected_target': 'module::function', 'tvl_risk_usd': tvl,
        'gate_evaluation': {key: {'passed': True} for key in ('gate_a', 'gate_b_bayes', 'gate_c_replay')},
        'primary_solver_status': 'SAT', 'secondary_solver_status': 'SAT',
        'evidence_tier': 'E3',
    }], [{'target': 'cetus_clmm', 'seed_id': 'seed-1'}])
    assert summary['solver_executions'] == summary['gate_evaluations'] == 0
    assert summary['verified_e2_technical'] == summary['verified_e3'] == 0
    assert summary['full_loop_accepted'] is False
    assert payload['verified_findings'] == payload['rejected_findings'] == []
    row = payload['unverified_catalog_entries'][0]
    assert row['evidence_tier'] == 'NONE'
    assert row['canonical_finding_key'] is None
    assert row['matched_ptb_seeds'] == 1
    assert 'primary_solver_status' not in row
    assert 'NO_PATCHED_CONTROL_REPLAY' in row['verification_blockers']


def test_unknown_protocol_does_not_borrow_unrelated_seeds(tmp_path):
    _, payload = inventory(tmp_path, [{'protocol': 'unknown'}], [
        {'target': 'triplet1_cetus_navi_deepbook', 'seed_id': 'unrelated'}])
    assert payload['unverified_catalog_entries'][0]['matched_ptb_seeds'] == 0


def test_hash_covers_every_row_not_only_first_ten(tmp_path):
    findings = [{'finding_id': str(i)} for i in range(11)]
    summary, payload = inventory(tmp_path, findings)
    assert summary['inventory_sha256'] == hashlib.sha256(
        json.dumps(payload['unverified_catalog_entries'], sort_keys=True).encode()).hexdigest()
    findings[-1]['finding_id'] = 'changed-last-row'
    changed, _ = inventory(tmp_path, findings)
    assert summary['inventory_sha256'] != changed['inventory_sha256']


def test_input_files_cannot_be_overwritten(tmp_path):
    catalog = tmp_path / 'catalog.json'
    catalog.write_text('{"findings": []}', encoding='utf-8')
    original = catalog.read_bytes()
    with pytest.raises(ValueError, match='overwrite'):
        run_batch_verification(catalog, tmp_path / 'missing-seeds.json', catalog)
    assert catalog.read_bytes() == original


def test_invalid_catalog_fails_without_output(tmp_path):
    catalog = tmp_path / 'catalog.json'
    catalog.write_text('{"findings": {}}', encoding='utf-8')
    output = tmp_path / 'inventory.json'
    with pytest.raises(ValueError, match='findings list'):
        run_batch_verification(catalog, tmp_path / 'missing.json', output)
    assert not output.exists()
