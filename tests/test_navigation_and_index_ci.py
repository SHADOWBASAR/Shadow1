"""
Regression tests for SHADOW Unified Navigation and Index CI Gate.

Verifies:
1. Positive verification: run_navigation_and_index_checks.py passes on the clean commit (Exit 0).
2. Negative regression test: A deliberately deleted target key in progress.json MUST fail (Exit != 0).
3. Negative regression test: An absolute desktop file:/// link MUST be detected and fail (Exit != 0).
4. Negative regression test: Mermaid diagram with forbidden HTML tags (<br>) or unbalanced fences MUST fail.
5. Plane separation contract: All 4 planes (Entwicklung, CI/Staging, Deployment, Produktion) are explicitly evaluated.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.ci.run_navigation_and_index_checks import (
    check_json_validity_and_schemas,
    check_markdown_navigation_links,
    check_mermaid_syntax,
    check_reverse_pointers,
    run_all_checks,
)


class NavigationAndIndexCiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = PROJECT_ROOT

    def test_01_positive_run_passes_on_current_checkout(self) -> None:
        report = run_all_checks(self.root)
        self.assertTrue(
            report["overall_ok"],
            f"Expected positive run to succeed, but got errors: {report['all_errors']}",
        )
        self.assertIn("Entwicklung", report["planes"])
        self.assertIn("CI/Staging", report["planes"])
        self.assertIn("Deployment", report["planes"])
        self.assertIn("Produktion", report["planes"])
        self.assertTrue(report["planes"]["Entwicklung"]["ok"])
        self.assertTrue(report["planes"]["CI/Staging"]["ok"])
        self.assertTrue(report["planes"]["Deployment"]["ok"])
        self.assertTrue(report["planes"]["Produktion"]["ok"])

    def test_02_cli_execution_returns_zero(self) -> None:
        result = subprocess.run(
            [sys.executable, str(self.root / "scripts/ci/run_navigation_and_index_checks.py")],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"CLI exited with {result.returncode}.\nSTDOUT: {result.stdout}\nSTDERR: {result.stderr}",
        )
        self.assertIn("Overall Result: SUCCESS (Exit 0)", result.stdout)

    def test_03_negative_deleted_progress_key_fails(self) -> None:
        """
        Reverse Pointer Dependency:
        Deleting a target key in progress.json MUST fail the check even if coordination.json is unchanged!
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            orig_progress = self.root / "docs/progress.json"
            prog_data = json.loads(orig_progress.read_text(encoding="utf-8"))

            orig_coord = self.root / "docs/coordination.json"
            coord_data = json.loads(orig_coord.read_text(encoding="utf-8"))
            state_ptr = coord_data["current_execution"]["state_pointer"]
            target_key = state_ptr.split("#/", 1)[1].split("/", 1)[0]
            self.assertIn(target_key, prog_data, f"Sanity check: {target_key} should exist in progress.json")

            # Deliberately delete the target key
            del prog_data[target_key]
            corrupted_progress = tmp_path / "progress.json"
            corrupted_progress.write_text(json.dumps(prog_data), encoding="utf-8")

            res = check_reverse_pointers(
                root=self.root,
                coordination_path=self.root / "docs/coordination.json",
                progress_path=corrupted_progress,
            )
            self.assertFalse(res["ok"], "Check should FAIL when a target key in progress.json is deleted")
            self.assertTrue(
                any(target_key in err for err in res["errors"]),
                f"Expected error mentioning '{target_key}', but got: {res['errors']}",
            )

    def test_04_negative_absolute_desktop_link_fails(self) -> None:
        """
        Detects forbidden absolute file:///C:/Users/... or Desktop/Shadow1 paths.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            test_doc = tmp_path / "test_doc.md"
            test_doc.write_text(
                "# Test Nav\n\n[Forbidden Link](file:///C:/Users/User/Desktop/Shadow1/docs/something.md)\n",
                encoding="utf-8",
            )

            res = check_markdown_navigation_links(
                root=tmp_path,
                docs_to_check=["test_doc.md"],
            )
            self.assertFalse(res["ok"], "Check should FAIL on forbidden absolute desktop link")
            self.assertTrue(
                any("forbidden_absolute_desktop_link" in err for err in res["errors"]),
                f"Expected forbidden_absolute_desktop_link error, got: {res['errors']}",
            )

    def test_05_negative_mermaid_forbidden_html_tags_fail(self) -> None:
        """
        Mermaid block with forbidden <br> or <b> tags must be rejected.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            test_doc = tmp_path / "test_mermaid.md"
            test_doc.write_text(
                "```mermaid\nflowchart TD\n  A[Line 1<br>Line 2] --> B[Done]\n```\n",
                encoding="utf-8",
            )

            res = check_mermaid_syntax(
                root=tmp_path,
                docs_to_check=["test_mermaid.md"],
            )
            self.assertFalse(res["ok"], "Check should FAIL when mermaid contains <br> tag")
            self.assertTrue(
                any("mermaid_forbidden_html_tags" in err for err in res["errors"]),
                f"Expected mermaid_forbidden_html_tags error, got: {res['errors']}",
            )

    def test_06_negative_unbalanced_mermaid_fences_fail(self) -> None:
        """
        Markdown file with unbalanced ``` fences must be rejected.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            test_doc = tmp_path / "test_fences.md"
            test_doc.write_text(
                "```mermaid\nflowchart TD\n  A --> B\n",  # Missing closing fence
                encoding="utf-8",
            )

            res = check_mermaid_syntax(
                root=tmp_path,
                docs_to_check=["test_fences.md"],
            )
            self.assertFalse(res["ok"], "Check should FAIL on unbalanced code fences")
            self.assertTrue(
                any("unbalanced_code_fences" in err for err in res["errors"]),
                f"Expected unbalanced_code_fences error, got: {res['errors']}",
            )

    def test_07_plane_separation_contract(self) -> None:
        """
        Verifies that all 4 planes are present, non-empty, and explicitly separated.
        """
        report = run_all_checks(self.root)
        planes = report["planes"]
        for p in ("Entwicklung", "CI/Staging", "Deployment", "Produktion"):
            self.assertIn(p, planes)
            self.assertIn("role", planes[p])
            self.assertIn("ok", planes[p])
            self.assertIn("errors", planes[p])


if __name__ == "__main__":
    unittest.main()
