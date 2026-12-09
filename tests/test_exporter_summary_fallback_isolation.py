"""A rejected monitoring snapshot must not contaminate its fallback."""
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer
import json
import sqlite3
import struct
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from scripts.monitoring import shadow_prometheus_exporter as exporter
from scripts.monitoring.shadow_dataflow_analytics import build_live_dataflow_snapshot
from scripts.monitoring.shadow_prometheus_exporter import get_gate_rejection_metrics


def _build_sbf_bytes(snapshot_sha_hex: str, rows: list[tuple[str, str, str, float, float, float]]) -> bytes:
    header = (
        b"SHADOW_SBF_V1\x00\x00\x00"
        + bytes.fromhex(snapshot_sha_hex)
        + struct.pack("<QQI", 341905794, 1795000000000000000, len(rows))
    )
    chunks = [header]
    for doc_key, move_pkg, mod_fn, sx, ay, bonus in rows:
        dk_b = doc_key.encode("utf-8")
        mp_b = move_pkg.encode("utf-8")
        mf_b = mod_fn.encode("utf-8")
        chunks.append(struct.pack("<H", len(dk_b)) + dk_b)
        chunks.append(struct.pack("<H", len(mp_b)) + mp_b)
        chunks.append(struct.pack("<H", len(mf_b)) + mf_b)
        chunks.append(struct.pack("<dddddB", sx, ay, bonus, 0.68, 4.5, 0))
    return b"".join(chunks)


class SummaryFallbackIsolation(unittest.TestCase):
    def test_unreadable_count_discards_entire_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            bad, good = (Path(directory) / name for name in ('primary.json', 'fallback.json'))
            bad.write_text(json.dumps({'rejected_by_rule': {'TEST_REASON': 4, 'INVALID': 'n/a'}}), encoding='utf-8')
            good.write_text(json.dumps({'rejected_by_rule': {'TEST_REASON': 2}}), encoding='utf-8')
            expected = get_gate_rejection_metrics([good], [])
            self.assertEqual(sum(expected.values()), 2)
            self.assertEqual(get_gate_rejection_metrics([bad, good], []), expected)

    def test_live_dataflow_endpoint_and_prometheus_gauges_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ipc_dir = root / "ipc"
            mem_dir = root / "memory"
            ipc_dir.mkdir()
            mem_dir.mkdir()

            snap_sha = "ab" * 32
            (ipc_dir / "leontief_atlas_priors.sbf").write_bytes(
                _build_sbf_bytes(
                    snap_sha,
                    [
                        ("doc::low", "0x" + "1" * 64, "cetus::pool::low", 1.1, 0.2, 0.04),
                        ("doc::high<script>", "0x" + "2" * 64, "cetus::pool::high", 1.8, 0.9, 0.19),
                    ],
                )
            )
            (ipc_dir / "kuzu_l2_summary.json").write_text(
                json.dumps({"nodes": 42, "edges": 84, "schema_valid": True, "kuzu_index_complete": True}),
                encoding="utf-8",
            )
            (mem_dir / "shadow_pgq.duckdb").write_bytes(b"DUCK")
            (mem_dir / "ladybug_cpg_db").mkdir()
            (mem_dir / "helix_graph_vector.sqlite3").write_bytes(b"")

            bus_db = ipc_dir / "shadow_ipc_bus.sqlite3"
            bconn = sqlite3.connect(str(bus_db))
            bconn.execute(
                "CREATE TABLE ipc_stream_telemetry (stream_id TEXT, channel_name TEXT, producer_fw TEXT, "
                "consumer_fw TEXT, rows_transferred INTEGER, bytes_transferred INTEGER, rows_per_sec REAL, "
                "p50_us REAL, p99_us REAL, recorded_at_ms INTEGER, bytes_per_sec REAL DEFAULT 0)"
            )
            bconn.execute(
                "INSERT INTO ipc_stream_telemetry VALUES ('s1','ch1','T1','T2',100,4096,250.0,12.0,45.0,1000,10240)"
            )
            bconn.execute(
                "INSERT INTO ipc_stream_telemetry VALUES ('controller_to_ipc_bus','sqlite_wal_zero_json','T2','T3',50,2048,125.0,25284500,50063310,1001,5120)"
            )
            bconn.execute("CREATE TABLE ipc_validation_queue (status TEXT, evidence_tier TEXT)")
            bconn.executemany(
                "INSERT INTO ipc_validation_queue VALUES (?, ?)",
                [("QUEUED", "E1"), ("VERIFIED", "E2"), ("VERIFIED", "E2"), ("REPLAYED", "E3")],
            )
            bconn.commit()
            bconn.close()

            now = datetime.now(timezone.utc)
            recent_iso = (now - timedelta(hours=1)).isoformat()
            stale_iso = (now - timedelta(hours=48)).isoformat()
            mem_db = mem_dir / "asi_arch_memory.db"
            mconn = sqlite3.connect(str(mem_db))
            mconn.execute(
                "CREATE TABLE cognee_telemetry_events (tool_name TEXT, is_false_positive INTEGER, created_at TEXT)"
            )
            mconn.executemany(
                "INSERT INTO cognee_telemetry_events VALUES (?, ?, ?)",
                [("Movy", 0, recent_iso), ("Z3", 1, recent_iso), ("OldTool", 0, stale_iso)],
            )
            mconn.execute("CREATE TABLE sophia_episodes (verdict TEXT, created_at TEXT)")
            mconn.executemany(
                "INSERT INTO sophia_episodes VALUES (?, ?)",
                [("verified_pattern", recent_iso), ("false_positive", stale_iso)],
            )
            mconn.execute(
                "CREATE TABLE strategy_bandit_history (arm_id TEXT, raw_reward REAL, clipped_reward REAL, created_at REAL)"
            )
            mconn.execute(
                "INSERT INTO strategy_bandit_history VALUES ('Movy_Concolic', 0.8, 0.75, ?)",
                (now.timestamp(),),
            )
            mconn.commit()
            mconn.close()

            snap = build_live_dataflow_snapshot(ipc_dir, mem_dir)
            self.assertTrue(snap["read_only"])
            self.assertTrue(snap["sbf"]["magic_valid"])
            self.assertEqual(snap["sbf"]["snapshot_sha256"], snap_sha)
            self.assertEqual(snap["sbf"]["row_count"], 2)
            self.assertEqual(snap["top_5_priors"][0]["module_fn"], "cetus::pool::high")
            self.assertEqual(snap["ipc_bus"]["streams_count"], 2)
            self.assertEqual(snap["asi_arch_memory"]["cognee_events_24h_total"], 2)
            self.assertEqual(snap["asi_arch_memory"]["sophia_episodes_24h_total"], 1)
            self.assertEqual(snap["asi_arch_memory"]["strategy_bandit_24h"]["pulls_24h"], 1)
            self.assertEqual(snap["evidence_counters"], {"e1_hints_total": 3, "e2_verified_total": 2, "e3_replayed_total": 1})
            self.assertEqual(snap["kuzu_l2_summary"]["nodes"], 42)
            self.assertTrue(snap["graph_engines_presence"]["duckdb_pgq"]["present"])
            self.assertTrue(snap["graph_engines_presence"]["ladybug"]["present"])
            self.assertTrue(snap["graph_engines_presence"]["helix"]["present"])
            self.assertEqual(
                [st["stage"] for st in snap["pipeline_stages"]],
                ["T0_Static", "T1_Graph_Leontief", "T2_Movy_Concolic", "T3_SMT_Prover", "PARALLAX_9002_9005", "Sophia_Cognee"],
            )
            self.assertGreater(snap["ig_per_sec"]["latest"], 0.0)
            self.assertFalse((ipc_dir / "shadow_ipc_bus.sqlite3-wal").exists())
            self.assertFalse((mem_dir / "asi_arch_memory.db-wal").exists())

            orig_ipc = exporter.IPC_DIR
            orig_sophia = exporter.SOPHIA_DB
            orig_cached = exporter._CACHED_METRICS_TEXT
            server = None
            try:
                exporter.IPC_DIR = str(ipc_dir)
                exporter.SOPHIA_DB = str(mem_db)
                exporter._CACHED_METRICS_TEXT = ""
                server = HTTPServer(("127.0.0.1", 0), exporter.MetricsHandler)
                port = server.server_address[1]
                t = threading.Thread(target=server.serve_forever, daemon=True)
                t.start()

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/dataflow", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(resp.headers.get("Content-Type"), "application/json; charset=utf-8")
                    self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                    raw_body = resp.read().decode("utf-8")
                    self.assertNotIn("<script>", raw_body)
                    self.assertIn("\\u003cscript\\u003e", raw_body)
                    parsed = json.loads(raw_body)
                    self.assertEqual(parsed["evidence_counters"]["e3_replayed_total"], 1)
                    streams = {s['stream_id']: s for s in parsed['ipc_bus']['streams']}
                    self.assertEqual(set(streams), {'s1', 'controller_to_ipc_bus'})
                    self.assertEqual(streams['controller_to_ipc_bus']['channel_name'], 'sqlite_wal_zero_json')
                    self.assertEqual(streams['controller_to_ipc_bus']['rows_transferred'], 50)
                    self.assertEqual(streams['controller_to_ipc_bus']['bytes_transferred'], 2048)
                    for key, value in [('p50_us', 12.0), ('p99_us', 45.0)]:
                        self.assertIsNone(streams['controller_to_ipc_bus'][key])
                        self.assertEqual(streams['s1'][key], value)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=30) as mresp:
                    self.assertEqual(mresp.status, 200)
                    metrics_txt = mresp.read().decode("utf-8")
                    metric_lines = metrics_txt.splitlines()
                    for metric in ('shadow_ipc_stream_p50_us', 'shadow_ipc_stream_p99_us'):
                        samples = [line for line in metric_lines if line.startswith(metric + '{')]
                        self.assertEqual(samples, [metric + '{stream="s1",channel="ch1"} ' +
                                                   ('12.0' if metric.endswith('p50_us') else '45.0')])
                    self.assertIn('shadow_ipc_stream_rows_per_sec{stream="controller_to_ipc_bus",channel="sqlite_wal_zero_json"} 125', metrics_txt)
                    self.assertIn('shadow_ipc_stream_bytes_per_sec{stream="controller_to_ipc_bus",channel="sqlite_wal_zero_json"} 5120', metrics_txt)
                    self.assertIn("shadow_dataflow_sbf_valid 1", metrics_txt)
                    self.assertIn("shadow_dataflow_sbf_rows 2", metrics_txt)
                    self.assertIn("shadow_dataflow_ipc_streams_count 2", metrics_txt)
                    self.assertIn("shadow_dataflow_e1_hints_total 3", metrics_txt)
                    self.assertIn("shadow_dataflow_e2_verified_total 2", metrics_txt)
                    self.assertIn("shadow_dataflow_e3_replayed_total 1", metrics_txt)
                    self.assertIn("shadow_dataflow_ig_per_sec_latest ", metrics_txt)
            finally:
                if server is not None:
                    server.shutdown()
                    server.server_close()
                exporter.IPC_DIR = orig_ipc
                exporter.SOPHIA_DB = orig_sophia
                exporter._CACHED_METRICS_TEXT = orig_cached
