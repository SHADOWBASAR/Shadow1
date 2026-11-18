"""Real procfs-shaped files exercise exporter liveness without starting workers."""
import importlib.util
import math
from pathlib import Path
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
        self.assertEqual(exporter.fmt_val(value), "NaN")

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
        self.assertIn("shadow_dual_solver_racer_up NaN\n", text)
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


if __name__ == "__main__":
    unittest.main()
