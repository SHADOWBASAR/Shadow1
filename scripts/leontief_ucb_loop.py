#!/usr/bin/env python3
"""Canonical entrypoint for SHADOW Leontief, UCB1 & Multi-Graph Feedback Loop.

Delegates directly to `scripts/ops/shadow_multi_graph_feedback_daemon.py`.
No dummy loops; writes real HelixDB, DuckPGQ, Graphnosis `.gai`, PUMA `.metta`,
and verified Apache Arrow IPC v2 priors.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "scripts" / "ops"), str(REPO_ROOT / "edge_memory"), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts.ops.shadow_multi_graph_feedback_daemon import main

if __name__ == "__main__":
    raise SystemExit(main())
