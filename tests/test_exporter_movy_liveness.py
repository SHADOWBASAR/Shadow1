"""Real procfs-shaped files exercise exporter liveness without starting workers."""
import importlib.util
import json
import math
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "scripts/monitoring/shadow_prometheus_exporter.py"
spec = importlib.util.spec_from_file_location("exporter_liveness_under_test", MODULE)
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)


class MovyLivenessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def process(self, pid, argv, comm="movy", state="S"):
        path = self.root / str(pid)
        path.mkdir()
        (path / "comm").write_text(comm + "\n", encoding="utf-8")
        (path / "status").write_text("State:\t" + state + " (fixture)\n", encoding="utf-8")
        (path / "cmdline").write_bytes(b"\0".join(arg.encode() for arg in argv) + b"\0")
        return path

    def test_no_workers_even_with_old_nonprocess_files(self):
        (self.root / "old_metrics.json").write_text('{"workers":12}')
        self.assertEqual(exporter.get_movy_process_snapshot(self.root), {})

    def test_wrappers_grep_and_fuzz_one_are_not_workers(self):
        argv = ["/usr/local/bin/movy", "sui", "fuzz", "-o", "/runs/a/output_latest"]
        self.process(10, ["/bin/sh", "-c", " ".join(argv)], comm="sh")
        self.process(11, ["grep", " ".join(argv)], comm="grep")
        self.process(12, ["/usr/local/bin/movy", "sui", "fuzz-one"])
        self.process(13, argv)
        self.assertEqual(exporter.get_movy_process_snapshot(self.root), {13: "/runs/a/output_latest"})

    def test_exact_output_mapping_with_spaces_and_prefix_collision(self):
        self.process(20, ["/custom/movy", "sui", "fuzz", "-o", "/runs with space/ab/output_latest"])
        self.process(21, ["/custom/movy", "sui", "fuzz", "--lcov", "/runs with space/a/output_latest"])
        snap = exporter.get_movy_process_snapshot(self.root)
        self.assertEqual(exporter.get_movy_target_liveness(snap, "/runs with space", ["a", "ab"]), {"a": 0, "ab": 1})
        self.assertEqual(len(snap), 2)  # Unassociated real workers still count.

    def test_duplicate_target_pids_count_separately(self):
        for pid in [30, 31]:
            self.process(pid, ["/custom/movy", "sui", "fuzz", "-o", "/runs/a/output_latest"])
        snap = exporter.get_movy_process_snapshot(self.root)
        self.assertEqual(len(snap), 2)
        self.assertEqual(exporter.get_movy_target_liveness(snap, "/runs", ["a"]), {"a": 1})

    def test_zombie_and_exited_process_are_excluded(self):
        self.process(40, ["movy", "sui", "fuzz"], state="Z")
        self.process(41, ["movy", "sui", "fuzz"]).joinpath("cmdline").unlink()
        self.assertEqual(exporter.get_movy_process_snapshot(self.root), {})

    def test_missing_procfs_is_unknown_not_zero(self):
        snap = exporter.get_movy_process_snapshot(self.root / "missing")
        self.assertIsNone(snap)
        value = exporter.get_movy_target_liveness(snap, "/runs", ["a"])["a"]
        self.assertTrue(math.isnan(value))
        self.assertEqual(exporter.fmt_val(value), "")

    def test_permission_denial_is_unknown(self):
        with patch.object(Path, "iterdir", side_effect=PermissionError("denied")):
            self.assertIsNone(exporter.get_movy_process_snapshot(self.root))

    def full_scrape(self, ps_result=None, ps_error=None):
        from contextlib import ExitStack
        stats = {target: dict(executions=0, instructions_sum=0, coverage_hits=0,
                             abort_seeds=0, objectives=0, queue=0, lcov_lines=0,
                             eval_fresh=False) for target in exporter.MOVY_TARGETS}
        with ExitStack() as stack:
            for name, value in [("get_movy_stats", stats), ("get_movy_process_snapshot", {}),
                                ("get_ram_used_bytes", 0), ("check_socket", 0),
                                ("get_dir_size_cached", 0), ("probe_cli_ok", 0),
                                ("probe_cvlm_available", 0), ("probe_neo4j_metrics", (None, None, None)),
                                ("_resolve_bin", None)]:
                stack.enter_context(patch.object(exporter, name, return_value=value))
            stack.enter_context(patch.object(exporter, "cached_call", side_effect=lambda key, ttl, fn, default: default))
            stack.enter_context(patch.object(exporter.os.path, "exists", return_value=False))
            stack.enter_context(patch.object(exporter.os.path, "isdir", return_value=False))
            stack.enter_context(patch.object(exporter.urllib.request, "urlopen", side_effect=OSError("isolated test")))
            stack.enter_context(patch.object(exporter.subprocess, "check_output", return_value=ps_result, side_effect=ps_error))
            return exporter.get_metrics_text()

    def test_full_metrics_scrape_includes_solver_after_movy_probe(self):
        text = self.full_scrape(ps_result="python3 real_dual_solver_smt_racer.py\n")
        self.assertIn("shadow_movy_active_processes 0\n", text)
        self.assertIn("shadow_dual_solver_racer_up 1\n", text)
        self.assertIn("shadow_sophia_episodes_total", text)

    def test_full_metrics_scrape_solver_probe_failure_is_unknown(self):
        text = self.full_scrape(ps_error=OSError("ps unavailable"))
        self.assertNotIn("shadow_dual_solver_racer_up NaN\n", text)
        self.assertNotIn(" NaN\n", text)
        self.assertIn("shadow_movy_active_processes 0\n", text)

    def test_relative_output_uses_worker_cwd(self):
        self.process(45, ["movy", "sui", "fuzz", "-o", "a/output_latest"])
        with patch.object(exporter.os, "readlink", return_value="/runs"):
            snap = exporter.get_movy_process_snapshot(self.root)
        self.assertEqual(exporter.get_movy_target_liveness(snap, "/runs", ["a"]), {"a": 1})

    def test_unreadable_worker_cwd_is_unknown(self):
        self.process(46, ["movy", "sui", "fuzz", "-o", "a/output_latest"])
        with patch.object(exporter.os, "readlink", side_effect=PermissionError("denied")):
            self.assertIsNone(exporter.get_movy_process_snapshot(self.root))

    def test_output_equals_form(self):
        self.process(50, ["movy", "sui", "fuzz", "--output=/runs/a/output_latest/"])
        snap = exporter.get_movy_process_snapshot(self.root)
        self.assertEqual(exporter.get_movy_target_liveness(snap, "/runs", ["a"]), {"a": 1})


class ExporterTelemetryMetricsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def _create_bandit_db(self, db_path: Path):
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE strategy_bandit_state (state_id TEXT PRIMARY KEY, state_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE cognee_fp_penalties (strategy_arm TEXT PRIMARY KEY, cumulative_penalty REAL, consecutive_contradictions INTEGER, updated_at REAL, ucb1_penalty REAL)"
        )
        rust_state = {
            "schema_version": 3,
            "arms": {
                "Z3_DualSolver": {
                    "pulls": 12,
                    "discounted_pulls": 9.5,
                    "empirical_mean": 0.75,
                    "cognee_penalty_offset": 0.0,
                },
                "Certora_cvlm": {
                    "pulls": 2,
                    "discounted_pulls": 1.8,
                    "empirical_mean": 0.10,
                    "cognee_penalty_offset": -0.22,
                },
            },
        }
        conn.execute(
            "INSERT INTO strategy_bandit_state (state_id, state_json, updated_at) VALUES (?, ?, ?)",
            ("rust_ucb1_bandit", json.dumps(rust_state), "2026-11-21T00:00:00Z"),
        )
        conn.execute(
            "INSERT INTO cognee_fp_penalties (strategy_arm, cumulative_penalty, consecutive_contradictions, updated_at, ucb1_penalty) VALUES (?, ?, ?, ?, ?)",
            ("MoveScanner_Templates", -0.16, 1, 1794885283.0, -0.16),
        )
        conn.commit()
        conn.close()

    def test_ucb1_metrics_from_jsonl_and_sqlite_fallback(self):
        jsonl_path = self.root / "ucb1_bi_telemetry.jsonl"
        jsonl_path.write_text(
            "\n".join([
                json.dumps({
                    "arm_name": "Knowdit_Semantics",
                    "discounted_pulls": 10.0,
                    "empirical_mean": 0.50,
                    "cognee_penalty": -0.10,
                    "timestamp_utc": "2026-11-21T01:00:00+00:00",
                }),
                "{corrupt-json-line",
                json.dumps({
                    "arm_name": "Knowdit_Semantics",
                    "discounted_pulls": 25.5,
                    "empirical_mean": 0.625,
                    "cognee_penalty": -0.1425,
                    "timestamp_utc": "2026-11-21T02:00:00+00:00",
                }),
            ]) + "\n",
            encoding="utf-8",
        )
        db_path = self.root / "asi_arch_memory.db"
        self._create_bandit_db(db_path)

        with patch.object(exporter, "UCB1_TELEMETRY_JSONL_PATHS", [str(jsonl_path)]), \
             patch.object(exporter, "SOPHIA_DB", str(db_path)):
            metrics = exporter.get_ucb1_arm_metrics()
            self.assertAlmostEqual(metrics["Knowdit_Semantics"]["pulls"], 25.5)
            self.assertAlmostEqual(metrics["Knowdit_Semantics"]["reward_ema"], 0.625)
            self.assertAlmostEqual(metrics["Knowdit_Semantics"]["penalty"], -0.1425)
            self.assertAlmostEqual(metrics["Z3_DualSolver"]["pulls"], 9.5)
            self.assertAlmostEqual(metrics["Z3_DualSolver"]["reward_ema"], 0.75)
            self.assertAlmostEqual(metrics["Certora_cvlm"]["penalty"], -0.22)
            self.assertAlmostEqual(metrics["MoveScanner_Templates"]["penalty"], -0.16)

        # Missing files must fall back cleanly without crashing
        with patch.object(exporter, "UCB1_TELEMETRY_JSONL_PATHS", [str(self.root / "missing.jsonl")]), \
             patch.object(exporter, "SOPHIA_DB", str(self.root / "missing.db")):
            self.assertEqual(exporter.get_ucb1_arm_metrics(), {})

    def test_movy_code_fb_edges_hit_from_eval_json_and_eval_jsonl(self):
        runs_dir = self.root / "movy_runs"
        cetus_out = runs_dir / "cetus_clmm" / "output_latest"
        deepbook_out = runs_dir / "deepbook" / "output_latest"
        cetus_out.mkdir(parents=True)
        deepbook_out.mkdir(parents=True)

        (cetus_out / "eval.json").write_text(
            json.dumps({
                "executions_total": 1200,
                "instructions_sum": 90000,
                "coverage_hits": 400,
                "code_fb_edges_hit": 380,
                "abort_seeds": 15,
                "crashes_count": 1,
            }),
            encoding="utf-8",
        )
        (deepbook_out / "eval.jsonl").write_text(
            "\n".join([
                json.dumps({"executions_total": 500, "code_fb_edges_hit": 210}),
                json.dumps({"executions_total": 900, "coverage_hits": 520, "code_fb_edges_hit": 512}),
            ]) + "\n",
            encoding="utf-8",
        )

        with patch.object(exporter, "MOVY_DIR", str(runs_dir)):
            stats = exporter.get_movy_stats()
            self.assertEqual(stats["cetus_clmm"]["code_fb_edges_hit"], 380)
            self.assertEqual(stats["deepbook"]["code_fb_edges_hit"], 512)
            self.assertEqual(stats["deepbook"]["executions"], 900)

    def test_gate_rejections_from_summary_and_orchestrator_status(self):
        summary_path = self.root / "live_findings_summary.json"
        status_path = self.root / "movy_l0_l9_status.json"
        summary_path.write_text(
            json.dumps({
                "rejected_fps_total": 7,
                "rejected_by_rule": {
                    "REJECTED_GATE_A_QUARANTINE": 2,
                    "REJECTED_GATE_B_POSTERIOR_LOW": 4,
                    "TECHNICAL_WITNESS_SUB_THRESHOLD (GATE_C_NET_EXTRACTION_LOW)": 1,
                },
            }),
            encoding="utf-8",
        )
        status_path.write_text(
            json.dumps({
                "gate_d_status": "Tripped",
                "circuit_breaker_tripped": True,
            }),
            encoding="utf-8",
        )

        with patch.object(exporter, "LIVE_FINDINGS_SUMMARY_PATHS", [str(summary_path)]), \
             patch.object(exporter, "MOVY_L0_L9_STATUS_JSON", str(status_path)):
            rejs = exporter.get_gate_rejection_metrics()
            self.assertEqual(rejs[("gate_a", "REJECTED_GATE_A_QUARANTINE")], 2)
            self.assertEqual(rejs[("gate_b", "REJECTED_GATE_B_POSTERIOR_LOW")], 4)
            self.assertEqual(rejs[("gate_c", "TECHNICAL_WITNESS_SUB_THRESHOLD (GATE_C_NET_EXTRACTION_LOW)")], 1)
            self.assertEqual(rejs[("gate_d", "circuit_breaker_tripped")], 1)

        with patch.object(exporter, "LIVE_FINDINGS_SUMMARY_PATHS", [str(self.root / "missing.json")]), \
             patch.object(exporter, "MOVY_L0_L9_STATUS_JSON", str(self.root / "missing_status.json")):
            self.assertEqual(exporter.get_gate_rejection_metrics(), {})

    def test_full_metrics_text_exports_new_ucb1_code_fb_and_gate_series(self):
        from contextlib import ExitStack

        runs_dir = self.root / "movy_runs"
        cetus_out = runs_dir / "cetus_clmm" / "output_latest"
        cetus_out.mkdir(parents=True)
        (cetus_out / "eval.json").write_text(
            json.dumps({"executions_total": 42, "code_fb_edges_hit": 123}),
            encoding="utf-8",
        )
        jsonl_path = self.root / "ucb1_bi_telemetry.jsonl"
        jsonl_path.write_text(
            json.dumps({
                "arm_name": "Movy_Fuzz",
                "discounted_pulls": 14.0,
                "empirical_mean": 0.81,
                "cognee_penalty": -0.05,
            }) + "\n",
            encoding="utf-8",
        )
        summary_path = self.root / "live_findings_summary.json"
        summary_path.write_text(
            json.dumps({"rejected_by_rule": {"REJECTED_GATE_B_POSTERIOR_LOW": 3}}),
            encoding="utf-8",
        )

        with ExitStack() as stack:
            stack.enter_context(patch.object(exporter, "MOVY_DIR", str(runs_dir)))
            stack.enter_context(patch.object(exporter, "UCB1_TELEMETRY_JSONL_PATHS", [str(jsonl_path)]))
            stack.enter_context(patch.object(exporter, "LIVE_FINDINGS_SUMMARY_PATHS", [str(summary_path)]))
            stack.enter_context(patch.object(exporter, "MOVY_L0_L9_STATUS_JSON", str(self.root / "none.json")))
            stack.enter_context(patch.object(exporter, "SOPHIA_DB", str(self.root / "none.db")))
            stack.enter_context(patch.object(exporter, "SHADOW_UNIFIED_SQLITE", str(self.root / "none2.db")))
            stack.enter_context(patch.object(exporter, "get_movy_process_snapshot", return_value={}))
            stack.enter_context(patch.object(exporter, "get_ram_used_bytes", return_value=0))
            stack.enter_context(patch.object(exporter, "check_socket", return_value=0))
            stack.enter_context(patch.object(exporter, "get_dir_size_cached", return_value=0))
            stack.enter_context(patch.object(exporter, "probe_cli_ok", return_value=0))
            stack.enter_context(patch.object(exporter, "probe_cvlm_available", return_value=0))
            stack.enter_context(patch.object(exporter, "probe_neo4j_metrics", return_value=(None, None, None)))
            stack.enter_context(patch.object(exporter, "_resolve_bin", return_value=None))
            stack.enter_context(patch.object(exporter, "cached_call", side_effect=lambda k, t, fn, d: d))
            stack.enter_context(patch.object(exporter.urllib.request, "urlopen", side_effect=OSError("isolated")))
            stack.enter_context(patch.object(exporter.subprocess, "check_output", return_value=""))
            text = exporter.get_metrics_text()

        self.assertIn('shadow_movy_code_fb_edges_hit{target="cetus_clmm"} 123\n', text)
        self.assertIn('shadow_ucb1_arm_pulls{arm="Movy_Fuzz"} 14.0\n', text)
        self.assertIn('shadow_ucb1_arm_reward_ema{arm="Movy_Fuzz"} 0.81\n', text)
        self.assertIn('shadow_ucb1_arm_penalty{arm="Movy_Fuzz"} -0.05\n', text)
        self.assertIn('shadow_gate_rejections_total{gate="gate_b",reason="REJECTED_GATE_B_POSTERIOR_LOW"} 3\n', text)


if __name__ == "__main__":
    unittest.main()
