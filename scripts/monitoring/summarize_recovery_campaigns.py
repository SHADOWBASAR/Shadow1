"""Summarize native Movy/prover logs; preserve run identity and measurement scope."""
import argparse
import hashlib
import json
import re
import time
from pathlib import Path


def summarize(batch):
    campaigns = []
    for target in ('navi_prime_defensive_audit', 'scallop_protocol'):
        log = batch / target / 'run.log'
        text = log.read_text(encoding='utf-8', errors='replace')
        beats = re.findall(r'corpus: (\d+), objectives: (\d+), executions: (\d+), exec/sec: ([\d.]+)', text)
        row = {'target': target, 'log': str(log), 'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest(),
               'last_heartbeat': None, 'finding_verified': False}
        if beats:
            corpus, objectives, executions, rate = beats[-1]
            row['last_heartbeat'] = dict(corpus=int(corpus), objectives=int(objectives),
                                         executions=int(executions), executions_per_second=float(rate))
        row['whitelist_aborts_observed'] = text.count('assert_whitelist_access')
        campaigns.append(row)
    prover = batch / 'prover' / 'run.log'
    text = prover.read_text(encoding='utf-8', errors='replace')
    verdicts = {}
    for status, name in re.findall(r'(✅|❌)\s+([\w:]+_Check)\b', text):
        verdicts[name] = 'passed' if status == '✅' else 'failed'
    return {'run_id': batch.name, 'sampled_at_unix': time.time(), 'campaigns': campaigns,
            'prover': {'log': str(prover), 'checks': verdicts, 'classification': 'historical_mock_calibration'},
            'limits': 'Last-heartbeat rate is historical, not current throughput. Objectives are not verified findings.'}


def prometheus(report):
    rows = []
    for campaign in report['campaigns']:
        beat = campaign['last_heartbeat']
        if beat:
            labels = f'run_id="{report["run_id"]}",target="{campaign["target"]}"'
            rows.append(f'shadow_recovery_executions_total{{{labels}}} {beat["executions"]}')
            rows.append(f'shadow_recovery_last_heartbeat_exec_per_sec{{{labels}}} {beat["executions_per_second"]}')
            rows.append(f'shadow_recovery_objectives_total{{{labels}}} {beat["objectives"]}')
    rows.append(f'shadow_recovery_evidence_sample_timestamp_seconds {report["sampled_at_unix"]}')
    return '\n'.join(rows) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--prom-file', type=Path, required=True)
    args = parser.parse_args()
    report = summarize(args.batch)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    temporary = args.prom_file.with_suffix('.prom.tmp')
    temporary.write_text(prometheus(report), encoding='utf-8')
    temporary.replace(args.prom_file)
    print(json.dumps(report))
