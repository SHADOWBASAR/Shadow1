"""Capture actual Prometheus samples and rates; missing samples remain unknown."""
import argparse
import json
import math
import re
import time
import urllib.request
from pathlib import Path


def parse_samples(body):
    result = {}
    for line in body.splitlines():
        if not line or line.startswith('#'):
            continue
        match = re.match(r'^(\w+(?:\{.*\})?)\s+([^\s]+)', line)
        if match:
            try:
                value = float(match[2])
                if math.isfinite(value):
                    result[match[1]] = value
            except ValueError:
                pass
    return result


def capture(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return {'reachable': True, 'samples': parse_samples(response.read().decode())}
    except Exception as error:
        return {'reachable': False, 'samples': {}, 'error_type': type(error).__name__}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--interval', type=float, default=3)
    args = parser.parse_args()
    if not 1 <= args.interval <= 30:
        parser.error('interval must be 1..30 seconds')
    urls = ['http://127.0.0.1:9090/metrics', 'http://127.0.0.1:9101/metrics']
    start = time.monotonic()
    first = {url: capture(url) for url in urls}
    time.sleep(args.interval)
    second = {url: capture(url) for url in urls}
    elapsed = max(time.monotonic() - start, 1e-6)
    rates = {}
    for url, snapshot in second.items():
        for name, value in snapshot['samples'].items():
            if '_total' not in name or name not in first[url]['samples']:
                continue
            delta = value - first[url]['samples'][name]
            rates[url + ' ' + name] = {'per_second': delta / elapsed if delta >= 0 else None,
                                      'counter_reset': delta < 0}
    frameworks = {}
    for name, needles in {'movy': ['movy'], 'z3': ['z3'], 'cvc5': ['cvc5'],
                          'prover': ['prover'], 'certora': ['certora', 'cvlm'],
                          'revela': ['revela'], 'movescan': ['scanner', 'movescan'],
                          'skry': ['skry'], 'knowdit': ['knowdit'],
                          'parallax': ['parallax', 'fork'],
                          'sophia': ['sophia'], 'kuzu': ['kuzu'],
                          'ucb1': ['ucb1'], 'gate': ['gate_rejections', 'rejected_fps'],
                          'pyth': ['pyth'], 'hydration': ['hydration']}.items():
        samples = {url + ' ' + key: value for url, snap in second.items()
                   for key, value in snap['samples'].items() if any(n in key.lower() for n in needles)}
        frameworks[name] = {'samples': samples, 'status': 'samples_observed' if samples else 'not_observed',
                            'execution_verified': False}
    report = {'schema_version': 1, 'sampled_at_unix': time.time(), 'interval_seconds': elapsed,
              'endpoints': second, 'counter_rates': rates, 'frameworks': frameworks,
              'limits': 'Exporter values do not establish tool execution or findings; rates cover this sample window only.'}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({'output': str(output), 'framework_status': {k: v['status'] for k, v in frameworks.items()}}))


if __name__ == '__main__':
    main()
