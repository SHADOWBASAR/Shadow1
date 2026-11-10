import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.ci_stage_summary import build_summary, main


class StageSummaryTests(unittest.TestCase):
    def setUp(self):
        self.environment = {
            "BUILD_ID": "42",
            "BUILD_COMMIT": "abc123",
            "RUST_RESULT": "Failed",
            "PYTHON_RESULT": "Succeeded",
            "INFRA_RESULT": "Skipped",
        }

    def test_records_each_stage_instead_of_report_job_status(self):
        summary = build_summary(self.environment)
        self.assertEqual(summary["build_id"], "42")
        self.assertEqual(summary["commit"], "abc123")
        self.assertEqual(
            summary["stages"],
            {"rust": "Failed", "python": "Succeeded", "infra": "Skipped"},
        )

    def test_rejects_missing_or_invalid_results(self):
        for value in ("", "unknown", "succeeded"):
            with self.subTest(value=value):
                environment = {**self.environment, "RUST_RESULT": value}
                with self.assertRaises(ValueError):
                    build_summary(environment)

    def test_main_writes_stage_summary_without_cloud_access(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "output" / "summary.json"
            environment = {**self.environment, "SUMMARY_PATH": str(path)}
            with patch.dict(os.environ, environment, clear=True):
                main()
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), build_summary(environment))

    def test_main_requires_output_path(self):
        with patch.dict(os.environ, self.environment, clear=True):
            with self.assertRaisesRegex(ValueError, "SUMMARY_PATH"):
                main()


if __name__ == "__main__":
    unittest.main()
