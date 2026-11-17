"""Focused regression tests for `sui_audit_workflow.mcp_server` & CLI `record-feedback`."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sui_audit_workflow import cli, mcp_server


class TestMcpCogneeFeedbackPersistence(unittest.TestCase):
    def test_record_cognee_feedback_persists_sqlite_and_json_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mem_dir = root / "data" / "memory"
            mem_dir.mkdir(parents=True, exist_ok=True)
            db_path = mem_dir / "asi_arch_memory.db"
            json_path = mem_dir / "cognee_feedback.json"
            json_path.write_text(
                json.dumps(
                    {
                        "format": "Cognee-ECL-v1",
                        "strategy_penalties": {"Existing_Arm": -0.2},
                        "target_penalties": {"Existing_Target": -0.15},
                        "consecutive_contradictions": {"Existing_Arm": 2},
                        "insights": [{"insight_id": "EXISTING-1"}],
                    }
                ),
                encoding="utf-8",
            )

            with (
                mock.patch.object(mcp_server, "ROOT_DIR", root),
                mock.patch.object(mcp_server, "_resolve_active_sophia_sqlite_path", return_value=db_path),
            ):
                rc = cli.main(
                    [
                        "record-feedback",
                        "Cetus::pool::swap",
                        "--verdict",
                        "CONTRADICTED",
                        "--reason",
                        "Paused pool guard",
                        "--hint",
                        "requires !pool::is_paused(pool)",
                        "--penalty",
                        "-0.85",
                    ]
                )

            self.assertEqual(rc, 0)
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["strategy_penalties"]["Existing_Arm"], -0.2)
            self.assertEqual(payload["strategy_penalties"]["Cetus::pool::swap"], -0.4)
            self.assertEqual(payload["target_penalties"]["Cetus::pool::swap"], -0.4)
            self.assertEqual(payload["consecutive_contradictions"]["Existing_Arm"], 2)
            self.assertEqual(len(payload["insights"]), 2)
            self.assertFalse(list(mem_dir.glob("*.tmp*")))

            conn = sqlite3.connect(str(db_path))
            try:
                ep_cnt = conn.execute(
                    "SELECT COUNT(*) FROM sophia_episodes WHERE invariant_id = ?",
                    ("Cetus::pool::swap",),
                ).fetchone()[0]
                ev_cnt = conn.execute(
                    "SELECT COUNT(*) FROM cognee_telemetry_events WHERE pattern_code = ?",
                    ("Cetus::pool::swap",),
                ).fetchone()[0]
            finally:
                conn.close()

            self.assertEqual(ep_cnt, 1)
            self.assertGreaterEqual(ev_cnt, 1)

    def test_cognee_feedback_update_reports_sqlite_and_json_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mem_dir = root / "data" / "memory"
            mem_dir.mkdir(parents=True, exist_ok=True)
            db_path = mem_dir / "asi_arch_memory.db"

            with (
                mock.patch.object(mcp_server, "ROOT_DIR", root),
                mock.patch.object(mcp_server, "_resolve_active_sophia_sqlite_path", return_value=db_path),
            ):
                res = mcp_server.cognee_feedback_update(
                    pattern_or_module_id="Movy_Fuzzer",
                    verdict="HARNESS_TYPE_BLOCK",
                    failure_reason="Missing PTB gas budget",
                    harness_repair_hint="inject gas coin argument",
                    ucb1_penalty_delta=-0.05,
                )

            self.assertEqual(res["status"], "success")
            self.assertTrue(res["sqlite_synced"])
            self.assertTrue(res["cognee_json_synced"])
            self.assertIsNone(res["sqlite_error"])
            self.assertIsNone(res["cognee_json_error"])
            self.assertEqual(res["ucb1_penalty_applied"], -0.15)
            self.assertTrue((mem_dir / "cognee_feedback.json").is_file())

    def test_cognee_feedback_update_honors_isolated_env_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            iso = Path(tmp) / "iso_store"
            iso.mkdir(parents=True, exist_ok=True)
            db_path = iso / "asi_arch_memory.db"
            json_path = iso / "cognee_feedback.json"
            with mock.patch.dict(
                "os.environ",
                {
                    "SHADOW_SOPHIA_DB_PATH": str(db_path),
                    "SHADOW_COGNEE_FEEDBACK_PATH": str(json_path),
                    "SHADOW_ISOLATED": "true",
                    "SHADOW_DISABLE_NEO4J": "true",
                },
                clear=False,
            ):
                res = mcp_server.cognee_feedback_update(
                    pattern_or_module_id="IsolatedTest::Pool::swap",
                    verdict="CONTRADICTED",
                    failure_reason="Isolated env override verification",
                    harness_repair_hint="none",
                    ucb1_penalty_delta=-0.25,
                )

            self.assertEqual(res["status"], "success")
            self.assertEqual(Path(res["sqlite_db_path"]).resolve(), db_path.resolve())
            self.assertEqual(Path(res["cognee_json_path"]).resolve(), json_path.resolve())
            self.assertTrue(db_path.is_file())
            self.assertTrue(json_path.is_file())


if __name__ == "__main__":
    unittest.main()
