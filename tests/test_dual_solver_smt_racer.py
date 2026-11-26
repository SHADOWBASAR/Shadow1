"""Focused regression tests for `scripts/real_dual_solver_smt_racer.py`."""

from __future__ import annotations

import importlib.util
import json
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

    def test_refuses_ungrounded_templates_and_fallback_params(self) -> None:
        racer = _load_racer_module()
        with self.assertRaises(ValueError) as ctx1:
            racer.build_p1_to_p8_smt2("seed_0", "cetus_clmm", [1, 2, 3, 4], 0)
        self.assertIn("MODEL_TEMPLATE_UNGROUNDED", str(ctx1.exception))

        with self.assertRaises(ValueError) as ctx2:
            racer.build_dynamic_movy_crash_smt2("crash_0", "cetus_clmm", "/tmp/crashes/0.json", [1, 2, 3, 4], 0)
        self.assertIn("MODEL_TEMPLATE_UNGROUNDED", str(ctx2.exception))

        # Missing seed file must return [] (never synthetic fallback params [1000000, u64::MAX, ...])
        self.assertEqual(racer.extract_u64_params_from_seed("/nonexistent_seed_v13.json"), [])

        ok_bad, _ = racer.is_grounded_smt2_text("(set-logic QF_BV)\n(check-sat)\n")
        self.assertFalse(ok_bad)
        ok_good, _ = racer.is_grounded_smt2_text(";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm\n(check-sat)\n")
        self.assertTrue(ok_good)

    def test_grounded_race_cycle_empty_and_bytecode_grounded_queue_only(self) -> None:
        import json
        racer = _load_racer_module()
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            q_dir = tdir / "grounded_smt_queue"
            shm_dir = tdir / "shm_ipc"
            legacy_smt = tdir / "smt_queue"
            runs_dir = tdir / "movy_runs"
            for d in (q_dir, shm_dir, legacy_smt, runs_dir / "cetus_clmm" / "output_latest"):
                d.mkdir(parents=True, exist_ok=True)
            metrics_path = runs_dir / "solver_racing_metrics.json"
            shm_wit_path = shm_dir / "solver_witnesses.json"

            # 1. Ungrounded template in queue -> refused, 0 raced, 0 witnesses written
            (q_dir / "cetus_clmm_ungrounded.smt2").write_text(
                "(set-logic QF_BV)\n(declare-const x (_ BitVec 64))\n(check-sat)\n",
                encoding="utf-8",
            )
            metrics = racer._empty_grounded_metrics("cvc5-test", "z3-test")
            seen: dict = {}
            res_empty = racer.run_grounded_race_cycle(
                metrics,
                seen,
                grounded_queue_dir=str(q_dir),
                shm_dir=str(shm_dir),
                smt_dir=str(legacy_smt),
                metrics_path=str(metrics_path),
                shm_witness_path=str(shm_wit_path),
                movy_runs_dir=str(runs_dir),
                now_ts=1000.0,
            )
            self.assertEqual(res_empty["raced"], 0)
            self.assertEqual(res_empty["ungrounded_rejected"], 1)
            self.assertEqual(res_empty["witnesses_written"], 0)
            empty_wit = json.loads(shm_wit_path.read_text(encoding="utf-8"))
            self.assertIs(empty_wit["grounded_only"], True)
            self.assertEqual(empty_wit["grounded_sat_count"], 0)
            self.assertEqual(empty_wit["witnesses"], [])

            # 2. Add a genuine ;; [BYTECODE_GROUNDED_SMT2] Cetus checked_shlw theorem (witness x = 2^192)
            hex_2_192 = "#x" + f"{(1 << 192):064x}"
            (q_dir / "cetus_clmm_grounded_shlw.smt2").write_text(
                ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=clmm_math function=checked_shlw archetype=A1_Q64_64_SHLW_OVERFLOW\n"
                "(set-logic QF_BV)\n"
                "(declare-const x (_ BitVec 256))\n"
                "(assert (= x #x0000000000000001000000000000000000000000000000000000000000000000))\n"
                "(check-sat)\n"
                "(get-value (x))\n",
                encoding="utf-8",
            )
            orig_race = racer.race_smt2
            raced_paths: list[str] = []

            def _fake_race(p: str):
                raced_paths.append(p)
                return (
                    {"solver": "cvc5-1.4.2", "status": "SAT", "elapsed_ms": 4.2, "returncode": 0, "witness_hex": [hex_2_192], "raw_output": f"sat\n((x {hex_2_192}))"},
                    {"solver": "z3-4.11.2", "status": "SAT", "elapsed_ms": 6.1, "returncode": 0, "witness_hex": [hex_2_192], "raw_output": f"sat\n((x {hex_2_192}))"},
                )

            try:
                racer.race_smt2 = _fake_race
                res_run = racer.run_grounded_race_cycle(
                    metrics,
                    seen,
                    grounded_queue_dir=str(q_dir),
                    shm_dir=str(shm_dir),
                    smt_dir=str(legacy_smt),
                    metrics_path=str(metrics_path),
                    shm_witness_path=str(shm_wit_path),
                    movy_runs_dir=str(runs_dir),
                    now_ts=1005.0,
                )
            finally:
                racer.race_smt2 = orig_race

            self.assertEqual(res_run["raced"], 1)
            self.assertEqual(res_run["sat_added"], 1)
            self.assertEqual(res_run["ungrounded_rejected"], 1)
            self.assertEqual(len(raced_paths), 1)
            self.assertTrue(raced_paths[0].endswith("cetus_clmm_grounded_shlw.smt2"))

            saved_metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            self.assertTrue(saved_metrics["grounded_only"])
            self.assertEqual(saved_metrics["z3_grounded_sat_count"], 1)
            self.assertEqual(saved_metrics["cvc5_grounded_sat_count"], 1)
            self.assertTrue(all(r["grounded"] is True for r in saved_metrics["recent_races"]))

            saved_wit = json.loads(shm_wit_path.read_text(encoding="utf-8"))
            self.assertIs(saved_wit["grounded_only"], True)
            self.assertEqual(saved_wit["grounded_sat_count"], 1)
            self.assertEqual(len(saved_wit["witnesses"]), 1)
            wit_row = saved_wit["witnesses"][0]
            self.assertIs(wit_row["grounded"], True)
            self.assertEqual(wit_row["target"], "cetus_clmm")
            self.assertEqual(wit_row["target_module"], "clmm_math")
            self.assertEqual(wit_row["target_function"], "checked_shlw")
            self.assertEqual(wit_row["witness_hex"], [hex_2_192])
            self.assertIn(str(1 << 192), wit_row["witness_u256"])

    def test_grounded_queue_priority_and_bv_witness_extraction(self) -> None:
        racer = _load_racer_module()
        expected_hex = "#x" + f"{(1 << 192):064x}"
        bin_2_192 = "#b" + f"{(1 << 192):0256b}"
        dec_2_192 = f"(_ bv{1 << 192} 256)"
        self.assertEqual(racer._extract_bv_witnesses_hex(f"sat\n((x {bin_2_192}))"), [expected_hex])
        self.assertEqual(racer._extract_bv_witnesses_hex(f"sat\n((x {dec_2_192}))"), [expected_hex])

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            q_dir = tdir / "grounded_smt_queue"
            shm_dir = tdir / "shm_ipc"
            legacy_smt = tdir / "smt_queue"
            runs_dir = tdir / "movy_runs"
            for d in (q_dir, shm_dir, legacy_smt, runs_dir):
                d.mkdir(parents=True, exist_ok=True)
            metrics_path = runs_dir / "solver_racing_metrics.json"
            shm_wit_path = shm_dir / "solver_witnesses.json"

            (legacy_smt / "deepbook_legacy.smt2").write_text(
                ";; [BYTECODE_GROUNDED_SMT2] target=deepbook\n(set-logic QF_BV)\n(check-sat)\n",
                encoding="utf-8",
            )
            (q_dir / "cetus_clmm_primary.smt2").write_text(
                ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm\n(set-logic QF_BV)\n(check-sat)\n",
                encoding="utf-8",
            )

            raced_order: list[str] = []
            orig_race = racer.race_smt2

            def _fake_race(p: str):
                raced_order.append(Path(p).name)
                return (
                    {"solver": "cvc5-1.4.2", "status": "SAT", "elapsed_ms": 2.0, "returncode": 0, "witness_hex": [expected_hex], "raw_output": "sat"},
                    {"solver": "z3-4.11.2", "status": "SAT", "elapsed_ms": 3.0, "returncode": 0, "witness_hex": [expected_hex], "raw_output": "sat"},
                )

            try:
                racer.race_smt2 = _fake_race
                res = racer.run_grounded_race_cycle(
                    racer._empty_grounded_metrics("cvc5-test", "z3-test"),
                    {},
                    grounded_queue_dir=str(q_dir),
                    shm_dir=str(shm_dir),
                    smt_dir=str(legacy_smt),
                    metrics_path=str(metrics_path),
                    shm_witness_path=str(shm_wit_path),
                    movy_runs_dir=str(runs_dir),
                    now_ts=2000.0,
                )
            finally:
                racer.race_smt2 = orig_race

            self.assertEqual(res["raced"], 2)
            self.assertEqual(set(raced_order), {"cetus_clmm_primary.smt2", "deepbook_legacy.smt2"})
            saved = json.loads(metrics_path.read_text(encoding="utf-8"))
            recorded_order = [Path(r["seed_path"]).name for r in saved["recent_races"]]
            self.assertEqual(recorded_order[0], "cetus_clmm_primary.smt2")
            self.assertEqual(recorded_order[1], "deepbook_legacy.smt2")


if __name__ == "__main__":
    unittest.main()
