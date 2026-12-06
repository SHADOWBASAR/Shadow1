"""Freeze local Quality Atlas Python import dependencies from an immutable Git tree.

Review coverage only. Edges are static imports, not observed regressions.
No scanner targets, network input, scheduler or external knowledge store.
"""
import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = 'research/quality_atlas/'
MODULES = ('atlas', 'effort_leontief', 'evidence_cube', 'release_learning',
           'test_effort_leontief', 'test_evidence_cube', 'test_release_learning')


def snapshot(revision):
    def git(*args):
        return subprocess.check_output(['git', *args])

    rev = git('rev-parse', '--verify', '--end-of-options', revision + '^{commit}').decode().strip()
    edges, sources = [], {}
    for dst in MODULES:
        raw = git('show', f'{rev}:{ROOT}{dst}.py')
        sources[dst] = hashlib.sha256(raw).hexdigest()
        for stmt in ast.walk(ast.parse(raw)):
            if isinstance(stmt, ast.ImportFrom) and stmt.module in MODULES:
                edges.append((stmt.module, dst))
            elif isinstance(stmt, ast.Import):
                edges.extend((n.name, dst) for n in stmt.names if n.name in MODULES)
    return dict(schema='atlas-review-imports/v1', revision=rev,
                committed_at=git('show', '-s', '--format=%cI', rev).decode().strip(),
                nodes=list(MODULES), source_sha256=sources, edges=sorted(set(edges)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--revision', default='HEAD')
    args = p.parse_args()
    with args.output.open('x', encoding='utf8') as f:
        json.dump(snapshot(args.revision), f, sort_keys=True)
