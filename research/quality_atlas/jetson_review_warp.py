"""Jetson GPU-only independent regression-impact check. No production IPC writes."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import warp as wp


@wp.kernel
def step(offset: wp.array(dtype=wp.int32), col: wp.array(dtype=wp.int32),
         rhs: wp.array(dtype=wp.float64), x: wp.array(dtype=wp.float64),
         out: wp.array(dtype=wp.float64)):
    i = wp.tid()
    total = wp.float64(0.0)
    degree = offset[i + 1] - offset[i]
    for j in range(offset[i], offset[i + 1]):
        total += x[col[j]]
    out[i] = rhs[i] + wp.float64(0.5) * total / wp.float64(wp.max(1, degree))


def check(snapshot):
    raw = snapshot.read_bytes()
    doc = json.loads(raw)
    nodes = doc['nodes']
    if doc['schema'] != 'atlas-review-imports/v1' or not 1 <= len(nodes) <= 64 or len(set(nodes)) != len(nodes):
        raise ValueError('invalid review schema or node set')
    a = np.zeros((len(nodes), len(nodes)))  # tiny independent reference only
    for source, target in doc['edges']:
        a[nodes.index(target), nodes.index(source)] = 1
    degree = a.sum(axis=1).astype(np.int32)
    offsets = np.r_[0, degree.cumsum()].astype(np.int32)
    cols = np.nonzero(a)[1].astype(np.int32)
    a *= (0.5 / np.maximum(1, degree))[:, None]  # scenario weight, not fitted likelihood
    d = np.array([float(n == 'atlas') for n in nodes])
    dev = 'cuda:0'
    off, col = (wp.array(v, dtype=wp.int32, device=dev) for v in (offsets, cols))
    b, x, y = (wp.array(v, dtype=wp.float64, device=dev) for v in (d, d, np.zeros_like(d)))
    for _ in range(48):
        wp.launch(step, len(d), inputs=[off, col, b, x, y], device=dev)
        x, y = y, x
    wp.synchronize_device(dev)
    got = x.numpy()
    ref = np.linalg.solve(np.eye(len(nodes)) - a, d)
    err = float(np.max(np.abs(got - ref)))
    residual = float(np.max(np.abs(got - a @ got - d)))
    if not (err <= 1e-10 and residual <= 1e-10 and any(n.startswith('test_') and v > 0 for n, v in zip(nodes, got))):
        raise ValueError('invalid numerical or coverage result')
    return dict(kind='review_scenario_not_a_finding', revision=doc['revision'],
                snapshot_sha256=hashlib.sha256(raw).hexdigest(), nodes=len(nodes), edges=len(cols),
                warp=wp.__version__, device=dev, cpu_ref_error=err, residual=residual,
                regression_modules=[n for n, v in zip(nodes, got) if n.startswith('test_') and v > 0])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot', type=Path)
    print(json.dumps(check(p.parse_args().snapshot), sort_keys=True))
