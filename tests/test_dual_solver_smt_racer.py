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

    def test_prune_smt_queue_makes_room_and_respects_protected(self) -> None:
        racer = _load_racer_module()
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            paths = []
            for i in range(5):
                p = tdir / f"q_{i}.smt2"
                p.write_text("(check-sat)\n", encoding="utf-8")
                paths.append(p)
            removed = racer.prune_smt_queue_if_needed(
                str(tdir),
                max_files=3,
                protected_paths={str(paths[0]), str(paths[1])},
            )
            self.assertEqual(removed, 2)
            self.assertTrue(paths[0].exists())
            self.assertTrue(paths[1].exists())
            remaining = list(tdir.glob("*.smt2"))
            self.assertEqual(len(remaining), 3)

    def test_round_robin_balancing_prevents_suilend_flood_and_stamps_checkpoint(self) -> None:
        racer = _load_racer_module()
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            seeds: list[str] = []
            # Simulate 40 suilend seeds flooding against 2 deepbook, 2 w10, 2 cetus, 2 w9 seeds
            for i in range(40):
                p = tdir / "suilend" / "output_latest" / "queue" / f"s_{i}.json"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('{"value": 1}', encoding="utf-8")
                seeds.append(str(p))
            for tgt in ("deepbook", "w10_orderbook_hydrated", "cetus_clmm", "w9_clmm_hydrated"):
                for i in range(2):
                    p = tdir / tgt / "output_latest" / "queue" / f"{tgt}_{i}.json"
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text('{"value": 2}', encoding="utf-8")
                    seeds.append(str(p))

            orig_runs = racer.MOVY_RUNS_DIR
            try:
                racer.MOVY_RUNS_DIR = str(tdir)
                interleaved = racer.interleave_seeds_round_robin(seeds)
                first_five_targets = {racer._derive_target_hint(p) for p in interleaved[:5]}
                self.assertEqual(
                    first_five_targets,
                    {"suilend", "deepbook", "w10_orderbook_hydrated", "cetus_clmm", "w9_clmm_hydrated"},
                )

                batch = racer.select_racer_batch(interleaved, {}, now_ts=1000.0, max_batch=10, max_per_target=2)
                counts: dict[str, int] = {}
                for sp, _ in batch:
                    t = racer._derive_target_hint(sp)
                    counts[t] = counts.get(t, 0) + 1
                self.assertEqual(counts["suilend"], 2)
                self.assertEqual(counts["deepbook"], 2)
                self.assertEqual(counts["w10_orderbook_hydrated"], 2)
                self.assertEqual(counts["cetus_clmm"], 2)
                self.assertEqual(counts["w9_clmm_hydrated"], 2)

                # smt_queue filenames derive real target instead of "smt_queue"
                smt_q = tdir / "smt_queue" / "w10_orderbook_hydrated_P4_deadbeef.smt2"
                smt_q.parent.mkdir(parents=True, exist_ok=True)
                smt_q.write_text("(check-sat)\n", encoding="utf-8")
                self.assertEqual(racer._derive_target_hint(str(smt_q)), "w10_orderbook_hydrated")
            finally:
                racer.MOVY_RUNS_DIR = orig_runs

        # Witness balancing caps per-target entries and stamps non-None checkpoint
        recent = [
            {"target": "suilend", "witness_hex": [f"#x{i:064x}"], "witness_u64": [i]}
            for i in range(15)
        ] + [
            {"target": "deepbook", "witness_hex": ["#x0000000000000000000000000000000000000000000000000000000000000111"], "witness_u64": [273]},
            {"target": "w10_orderbook_hydrated", "witness_hex": ["#x0000000000000000000000000000000000000000000000000000000000000222"], "witness_u64": [546]},
            {"target": "cetus_clmm", "witness_hex": ["#x0000000000000000000000000000000000000000000000000000000000000333"], "witness_u64": [819]},
        ]
        balanced = racer.build_balanced_shm_witnesses(recent, max_per_target=2, max_total=10, default_checkpoint=341905794)
        tgt_counts: dict[str, int] = {}
        for item in balanced:
            self.assertEqual(item["checkpoint"], 341905794)
            tgt_counts[item["target"]] = tgt_counts.get(item["target"], 0) + 1
        self.assertLessEqual(tgt_counts["suilend"], 2)
        self.assertEqual(tgt_counts["deepbook"], 1)
        self.assertEqual(tgt_counts["w10_orderbook_hydrated"], 1)
        self.assertEqual(tgt_counts["cetus_clmm"], 1)


if __name__ == "__main__":
    unittest.main()
