"""Focused regression tests for `scripts/real_dual_solver_smt_racer.py`."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load_racer_module():
    mod_path = Path(__file__).resolve().parents[1] / "scripts" / "real_dual_solver_smt_racer.py"
    spec = importlib.util.spec_from_file_location("real_dual_solver_smt_racer", mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestDualSolverSmtRacer(unittest.TestCase):
    def test_idempotent_smt_path_and_cooldown_batching(self) -> None:
        racer = _load_racer_module()
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            seed = tdir / "seed_0.json"
            seed.write_text('{"value": 123456}', encoding="utf-8")

            p1 = racer.build_idempotent_smt_path(str(tdir), "cetus_clmm", "P1", "(check-sat)\n")
            p2 = racer.build_idempotent_smt_path(str(tdir), "cetus_clmm", "P1", "(check-sat)\n")
            self.assertEqual(p1, p2)

            seen: dict[str, tuple[float, float]] = {}
            now = 1000.0
            batch1 = racer.select_racer_batch([str(seed)], seen, now, cooldown_secs=180.0)
            self.assertEqual(len(batch1), 1)
            seen[str(seed)] = (batch1[0][1], now)

            # Within cooldown on unchanged seed: must NOT flood smt_queue
            batch2 = racer.select_racer_batch([str(seed)], seen, now + 5.0, cooldown_secs=180.0)
            self.assertEqual(batch2, [])

            # After cooldown expires: allowed once
            batch3 = racer.select_racer_batch([str(seed)], seen, now + 181.0, cooldown_secs=180.0)
            self.assertEqual(len(batch3), 1)


if __name__ == "__main__":
    unittest.main()
