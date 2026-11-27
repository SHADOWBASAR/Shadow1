"""Offline arithmetic models only. Solver processes and state are isolated."""
import hashlib
import json
import subprocess
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from scripts import movy_dual_solver_sync_orchestrator as audit
from src.sui_audit_workflow.anti_fp_gate import AntiFpGate
from src.sui_audit_workflow.combinatorics_engine import build_defensive_invariant_verification_suite as suite
from src.sui_audit_workflow.defensive_math_and_antifp_guard import (
    AntiFalsePositiveAndDuplicateGate,
    FindingInputCandidate,
    NonVacuityStatus,
    compute_canonical_finding_key_sha256,
)
from src.sui_audit_workflow.nonlinear_graph_engine import analyze_synthetic_dependency_amplification as analyze


def test_synthetic_walk_and_inverse():
    matrix = [[0, .5, 0], [0, 0, .25], [0, 0, 0]]
    labels = ['pool_a', 'oracle_b', 'vault_c']
    report = analyze(matrix, labels)
    np.testing.assert_allclose(report['leontief_matrix'], [[1, .5, .125], [0, 1, .25], [0, 0, 1]])
    assert report['paths'] == [{'nodes': labels, 'weight': .125}]
    assert analyze(matrix, labels, 1)['paths'] == []
    assert report['spectral_radius'] == 0 and report['condition_number'] >= 1
    cycle = analyze([[.5]], ['a'])
    assert cycle['leontief_matrix'] == [[2.0]]
    assert [p['weight'] for p in cycle['paths']] == [.25, .125]


@pytest.mark.parametrize('matrix,labels', [([[1]], ['a']), ([[1.1]], ['a']),
    ([[-.2]], ['a']), ([[np.nan]], ['a']), ([[np.inf]], ['a']),
    ([[0, 1e8], [0, 0]], ['a', 'b']), ([[0, 0]], ['a']), ([[0, 0], [0, 0]], ['a', 'a'])])
def test_invalid_system(matrix, labels):
    with pytest.raises(ValueError):
        analyze(matrix, labels)


def test_suite_identity_and_digest():
    specs = [{'kind': k} for k in ('overflow_protection', 'monotonicity', 'conservation')]
    rows = suite(specs)
    assert rows == suite(reversed(specs))
    assert len({r['sha256'] for r in rows}) == len(rows) == 3
    for row in rows:
        assert row['sha256'] == hashlib.sha256(row['smt2'].encode('ascii')).hexdigest()
        assert row['smt2'].startswith('(set-logic QF_BV)\n')
        assert '(_ BitVec 256)' in row['smt2'] and row['smt2'].endswith('(check-sat)\n')


@pytest.mark.parametrize('specs', [[{'kind': 'monotonicity', 'invariant_id': 'x)\n(exit)'}],
    [{'kind': 'monotonicity', 'smt2': '(exit)'}], [{'kind': 'other'}], [{'kind': 'conservation'}] * 2])
def test_reject_unsafe_spec(specs):
    with pytest.raises(ValueError):
        suite(specs)


def test_same_formula_parallel_and_sat_is_review_only(monkeypatch, tmp_path):
    row, = suite([{'kind': 'overflow_protection'}])
    seen = {}
    gate = threading.Barrier(2)

    def run(argv, **kwargs):
        seen[argv[0]] = kwargs['input']
        assert kwargs['timeout'] == 2
        gate.wait(timeout=3)
        return SimpleNamespace(returncode=0, stdout='sat\n')

    monkeypatch.setattr(audit.subprocess, 'run', run)
    path = tmp_path / 'state.json'
    state = audit.run_parallel_defensive_invariant_crosscheck([row], timeout_s=2, state_path=path)
    assert seen == dict.fromkeys(('z3', 'cvc5'), row['smt2'])
    assert state['checks'][row['invariant_id']] == dict(sha256=row['sha256'], results={'z3': 'SAT', 'cvc5': 'SAT'},
        coverage_complete=True, status='MODEL_COUNTEREXAMPLE_REQUIRES_REVIEW', reward=0.0)
    assert audit.schedule_pending_second_solver_checks([row], path) == []


@pytest.mark.parametrize('reply,status', [(FileNotFoundError(), 'UNAVAILABLE'),
    (subprocess.TimeoutExpired('z3', 1), 'TIMEOUT'), (OSError(), 'ERROR'),
    (SimpleNamespace(returncode=1, stdout='unsat'), 'ERROR'),
    (SimpleNamespace(returncode=0, stdout='unknown'), 'ERROR')])
def test_fail_closed(monkeypatch, tmp_path, reply, status):
    def run(*args, **kwargs):
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(audit.subprocess, 'run', run)
    rows = suite([{'kind': 'monotonicity'}])
    path = tmp_path / 'checks'
    check = audit.run_parallel_defensive_invariant_crosscheck(rows, state_path=path)['checks']['monotonicity']
    assert check['results'] == dict.fromkeys(('z3', 'cvc5'), status)
    assert check['reward'] == 0 and check['status'] == 'INCOMPLETE' and not check['coverage_complete']
    assert not audit.schedule_pending_second_solver_checks(rows, path)


def test_readback_only_one_answer_atomic_replace(monkeypatch, tmp_path):
    path = tmp_path / 'checks'
    rows = suite([{'kind': 'conservation'}, {'kind': 'monotonicity'}])
    monkeypatch.setattr(audit, '_run_audit_solver', lambda name, *_: 'SAT' if name == 'z3' else 'TIMEOUT')
    audit.run_parallel_defensive_invariant_crosscheck(rows, state_path=path)
    monkeypatch.setattr(audit, '_run_audit_solver', lambda *_: 'UNSAT')
    updated = audit.run_parallel_defensive_invariant_crosscheck(rows[:1], ('cvc5',), state_path=path)
    assert updated == json.loads(path.read_text())
    assert audit.schedule_pending_second_solver_checks(rows, path) == [
        dict(invariant_id='monotonicity', solver='cvc5', sha256=rows[1]['sha256'])]
    assert not audit.schedule_pending_second_solver_checks(suite([{'kind': 'conservation', 'invariant_id': 'monotonicity'}]), path)
    before = path.read_bytes()

    def interrupt(src, dst):
        assert src.parent == dst.parent and src != dst and json.loads(src.read_text()) != updated
        raise OSError('interrupted before replace')

    monkeypatch.setattr(audit.os, 'replace', interrupt)
    with pytest.raises(OSError, match='interrupted'):
        audit.run_parallel_defensive_invariant_crosscheck(rows, state_path=path)
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [path]


def test_tampered_formula_rejected_before_execution(tmp_path):
    row, = suite([{'kind': 'monotonicity'}])
    row['smt2'] += '(get-model)'
    row['sha256'] = hashlib.sha256(row['smt2'].encode()).hexdigest()
    with pytest.raises(ValueError, match='predefined'):
        audit.run_parallel_defensive_invariant_crosscheck([row], state_path=tmp_path / 'unused')
    assert not list(tmp_path.iterdir())


def test_gate_c_fail_closed_without_non_vacuity_proof_and_digest_only_finding_key():
    afp = AntiFpGate()
    missing_nv = afp.evaluate_candidate({
        'finding_id': 'NO-NV-PROOF',
        'target_module': 'cetus::pool',
        'target_function': 'swap',
        'root_cause_ast_sink': 'checked_shlw',
        'primary_solver_family': 'Z3',
        'secondary_solver_family': 'cvc5',
        'delta_accum_net': 500.0,
        'fork_reproducibility': 1.0,
        'concrete_witness': True,
    })
    assert missing_nv.passed is False
    assert missing_nv.is_true_positive is False
    assert missing_nv.gate_stage_failed == 'Gate_C'
    assert missing_nv.bounty_score == 0.0
    assert missing_nv.details['non_vacuity_status'] == NonVacuityStatus.UNCHECKED.value

    smt_spec = '(declare-const x Int)\n(assert (> x 10))'
    smt_sha = hashlib.sha256(smt_spec.encode('utf-8')).hexdigest()
    pkg_digest = '0x' + 'a1' * 32
    confirmed = afp.evaluate_candidate({
        'finding_id': 'WITH-NV-PROOF',
        'defect_class': 'A1',
        'package_norm': 'cetus_clmm',
        'package_digest': pkg_digest,
        'property_id': 'PROP-A1',
        'target_module': 'cetus::pool',
        'target_function': 'swap',
        'root_cause_ast_sink': 'checked_shlw',
        'primary_solver_family': 'Z3',
        'secondary_solver_family': 'cvc5',
        'requires_spec_smt': smt_spec,
        'primary_formula_sha256': smt_sha,
        'secondary_formula_sha256': smt_sha,
        'delta_accum_net': 500.0,
        'fork_reproducibility': 1.0,
        'concrete_witness': True,
    })
    assert confirmed.passed is True
    assert confirmed.details['non_vacuity_status'] == NonVacuityStatus.CONFIRMED_NON_VACUOUS.value
    assert confirmed.canonical_finding_key == compute_canonical_finding_key_sha256(
        'A1', pkg_digest, 'PROP-A1', 'swap', 'cetus::pool'
    )

    guard = AntiFalsePositiveAndDuplicateGate()
    no_digest_verdict = guard.evaluate_candidate(
        FindingInputCandidate(
            finding_id='NO-DIGEST',
            target_protocol='Cetus',
            target_module='cetus::pool',
            target_function='swap',
            defect_class='A1',
            root_cause_ast_sink='sink_no_digest',
            package_norm='cetus_clmm',
            package_digest='',
            property_id='PROP-A1',
            function_cfg_fingerprint='cfg_no_digest',
            primary_tool='z3',
            primary_solver_family='Z3',
            secondary_tool='cvc5',
            secondary_solver_family='cvc5',
            requires_spec_smt=smt_spec,
            primary_formula_sha256=smt_sha,
            secondary_formula_sha256=smt_sha,
            fork_reproducibility=1.0,
            delta_accum_net=500.0,
        )
    )
    assert no_digest_verdict.canonical_finding_key == compute_canonical_finding_key_sha256(
        'A1', '', 'PROP-A1', 'swap', 'cetus::pool'
    )
    assert no_digest_verdict.canonical_finding_key != compute_canonical_finding_key_sha256(
        'A1', 'cetus_clmm', 'PROP-A1', 'swap', 'cetus::pool'
    )

    real_digest_verdict = guard.evaluate_candidate(
        FindingInputCandidate(
            finding_id='REAL-DIGEST',
            target_protocol='Cetus',
            target_module='cetus::pool',
            target_function='swap',
            defect_class='A1',
            root_cause_ast_sink='sink_real_digest',
            package_norm='cetus_clmm',
            package_digest=pkg_digest,
            property_id='PROP-A1',
            function_cfg_fingerprint='cfg_real_digest',
            primary_tool='z3',
            primary_solver_family='Z3',
            secondary_tool='cvc5',
            secondary_solver_family='cvc5',
            requires_spec_smt=smt_spec,
            primary_formula_sha256=smt_sha,
            secondary_formula_sha256=smt_sha,
            fork_reproducibility=1.0,
            delta_accum_net=500.0,
        )
    )
    assert real_digest_verdict.canonical_finding_key == compute_canonical_finding_key_sha256(
        'A1', pkg_digest, 'PROP-A1', 'swap', 'cetus::pool'
    )
