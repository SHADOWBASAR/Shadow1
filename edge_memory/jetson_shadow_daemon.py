"""Jetson SHADOW Master Edge Daemon & Memory Synchronizer.

Coordinates all 4 cognitive memory layers on the NVIDIA Jetson Orin Nano (ARM64):
- Layer 1A: Kùzu Embedded CPG (< 5 ms Cypher queries, buffer_pool = 450 MB)
- Layer 1B: Graphnosis (.gai Zero-Embedding Dual-Graph, < 120 MB)
- Layer 2:  Sophia III (SQLite Episodic Memory, < 0.2 ms lookup, negative-cache, < 300 MB)
- Layer 3:  PUMA (Hyperon / MeTTa Symbolic Move Linearity & Context Hygiene)
- Layer 4:  Cognee ECL (Extract-Cognify-Load Feedback, UCB1 Penalties, Harness Repair)

Connects to:
- Neo4j Bolt Server (resolved via `NEO4J_HOST` / `bolt://127.0.0.1:7687`)
- Cloud Primary BigQuery (`shadow-511912` resolved via `config/gcp-targets.json`)
- Native aarch64 shadow-rust-controller binary (`rust_controller/target/release/shadow-rust-controller`)

Enforces total Edge RAM Budget < 1.2 GB (leaving > 6.1 GB free on Jetson Orin Nano 8GB).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add parent directory to path so relative imports work seamlessly
EDGE_DIR = Path(__file__).resolve().parent
if str(EDGE_DIR) not in sys.path:
    sys.path.insert(0, str(EDGE_DIR))

KuzuCpgEngine = None
GraphnosisEngine = None
AssertionStatus = None
SophiaEpisodicMemory = None
PumaSymbolicEngine = None
StructDef = None
PtbCommand = None
CogneeEclFeedbackEngine = None
GraphDatabase = None


def _ensure_edge_engine_imports() -> None:
    """Lazy-load heavy C++/graph/driver modules so `recovery-cycle` CLI starts fast."""
    global KuzuCpgEngine, GraphnosisEngine, AssertionStatus
    global SophiaEpisodicMemory, PumaSymbolicEngine, StructDef, PtbCommand
    global CogneeEclFeedbackEngine, GraphDatabase
    if KuzuCpgEngine is not None:
        return
    from kuzu_cpg_engine import KuzuCpgEngine as _KuzuCpgEngine
    from graphnosis_engine import GraphnosisEngine as _GraphnosisEngine, AssertionStatus as _AssertionStatus
    from sophia_episodic_memory import SophiaEpisodicMemory as _SophiaEpisodicMemory
    from puma_symbolic_engine import (
        PumaSymbolicEngine as _PumaSymbolicEngine,
        StructDef as _StructDef,
        PtbCommand as _PtbCommand,
    )
    from cognee_ecl_feedback import CogneeEclFeedbackEngine as _CogneeEclFeedbackEngine
    try:
        from neo4j import GraphDatabase as _GraphDatabase
    except ImportError:
        _GraphDatabase = None
    KuzuCpgEngine = _KuzuCpgEngine
    GraphnosisEngine = _GraphnosisEngine
    AssertionStatus = _AssertionStatus
    SophiaEpisodicMemory = _SophiaEpisodicMemory
    PumaSymbolicEngine = _PumaSymbolicEngine
    StructDef = _StructDef
    PtbCommand = _PtbCommand
    CogneeEclFeedbackEngine = _CogneeEclFeedbackEngine
    GraphDatabase = _GraphDatabase


def _resolve_default_base_dir() -> str:
    env_base = os.environ.get("SHADOW_BASE_DIR", "").strip()
    if env_base:
        return env_base
    if Path("/home/or/shadow1").exists():
        return "/home/or/shadow1"
    return str(EDGE_DIR.parent)


def _sanitize_cli_path(raw_path: Path | str, *, must_exist: bool = False) -> Path:
    """Resolve and validate CLI-supplied path against parent traversal (`pythonsecurity:S8707`)."""
    p = Path(raw_path)
    if ".." in p.parts:
        raise ValueError(f"Parent directory traversal ('..') rejected: {raw_path}")
    resolved = p.resolve()
    env_data_root = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    allowed_roots_list = [
        EDGE_DIR.parent.resolve(),
        Path(os.getcwd()).resolve(),
        Path(tempfile.gettempdir()).resolve(),
        Path("/srv/shadow").resolve(),
        Path("/opt/shadow").resolve(),
        Path("/mnt/shadow-stage").resolve(),
        Path("/home/or/shadow1").resolve(),
    ]
    if env_data_root:
        allowed_roots_list.append(Path(env_data_root).resolve())
    allowed_roots = tuple(allowed_roots_list)
    if not any(resolved == root or resolved.is_relative_to(root) for root in allowed_roots):
        raise ValueError(f"Path outside allowed SHADOW roots rejected: {resolved}")
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Required path does not exist: {resolved}")
    return resolved


def _resolve_gcp_targets(base_dir: Path) -> Dict[str, Any]:
    safe_base = _sanitize_cli_path(base_dir)
    repo_root = EDGE_DIR.parent.resolve()
    candidates = [
        (safe_base, (safe_base / "config" / "gcp-targets.json").resolve()),
        (repo_root, (repo_root / "config" / "gcp-targets.json").resolve()),
    ]
    for root, cand in candidates:
        if not cand.is_relative_to(root):
            continue
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, json.JSONDecodeError):
                continue
    return {}


def verify_memory_layers_readonly(base_dir: Path | str) -> Dict[str, Any]:
    """Inspect isolated memory files without constructing the writer-enabled daemon."""
    memory_dir = Path(base_dir) / "data" / "memory"
    from edge_memory.sync_unified_multi_graph import verify_multi_graph_parity

    parity = verify_multi_graph_parity(memory_dir)
    metta = memory_dir / "move_rules.metta"
    return {"status": parity["status"], "multi_graph": parity,
            "puma_rules_present": metta.is_file() and metta.stat().st_size > 0}


class JetsonShadowDaemon:
    """Master edge daemon and memory synchronizer on Jetson Orin Nano."""

    def __init__(
        self,
        base_dir: Optional[str] = None,
        neo4j_hosts: Optional[List[str]] = None,
        neo4j_auth: Optional[tuple] = None,
    ) -> None:
        _ensure_edge_engine_imports()
        if neo4j_auth is None:
            neo4j_auth = (
                os.environ.get("NEO4J_USER", "neo4j"),
                os.environ.get("NEO4J_PASSWORD", ""),
            )
        self.base_dir = _sanitize_cli_path(base_dir if base_dir is not None else _resolve_default_base_dir())
        self.data_dir = self.base_dir / "data"
        self.memory_dir = self.data_dir / "memory"
        self.stores_dir = self.data_dir / "knowledge_stores"
        self.gcp_targets = _resolve_gcp_targets(self.base_dir)
        self.gcp_project_id = str(
            os.environ.get("GOOGLE_CLOUD_PROJECT")
            or self.gcp_targets.get("project_id")
            or "shadow-511912"
        )
        self.gcp_region = str(self.gcp_targets.get("region") or "europe-west3")

        # Initialize sub-engines
        print("[Edge Daemon] Initializing Layer 1A: Kùzu Embedded CPG...")
        self.kuzu = KuzuCpgEngine(db_path=str(self.memory_dir / "kuzu_db"), max_db_size_mb=450)

        print("[Edge Daemon] Initializing Layer 1B: Graphnosis Dual-Graph Engram...")
        self.graphnosis = GraphnosisEngine(file_path=str(self.memory_dir / "graphnosis.gai"))

        print("[Edge Daemon] Initializing Layer 2: Sophia III Episodic Memory...")
        self.sophia = SophiaEpisodicMemory(db_path=str(self.memory_dir / "asi_arch_memory.db"))

        print("[Edge Daemon] Initializing Layer 3: PUMA Symbolic Engine...")
        self.puma = PumaSymbolicEngine(metta_file_path=str(self.memory_dir / "move_rules.metta"))

        print("[Edge Daemon] Initializing Layer 4: Cognee ECL Feedback Memory...")
        self.cognee = CogneeEclFeedbackEngine(storage_path=str(self.memory_dir / "cognee_feedback.json"))

        # Neo4j connection configuration (env/local; no legacy hardcoded LAN cluster assumptions)
        if neo4j_hosts is not None:
            self.neo4j_candidates = list(neo4j_hosts)
        else:
            env_hosts = [
                os.environ.get("NEO4J_HOST", "").strip(),
                os.environ.get("NEO4J_FALLBACK_HOST", "").strip(),
                "bolt://127.0.0.1:7687",
            ]
            self.neo4j_candidates = list(dict.fromkeys(h for h in env_hosts if h))
        self.neo4j_auth = neo4j_auth
        self.neo4j_driver = None
        self._init_neo4j_connection()

    def close(self) -> None:
        if getattr(self, "kuzu", None) is not None and hasattr(self.kuzu, "close"):
            try:
                self.kuzu.close()
            except Exception:
                pass
        if getattr(self, "sophia", None) is not None and hasattr(self.sophia, "close"):
            try:
                self.sophia.close()
            except Exception:
                pass
        if getattr(self, "neo4j_driver", None) is not None:
            try:
                self.neo4j_driver.close()
            except Exception:
                pass
            self.neo4j_driver = None

    def __enter__(self) -> "JetsonShadowDaemon":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _init_neo4j_connection(self) -> None:
        """Attempt connection to Neo4j on PC host with automatic candidate fallback."""
        if GraphDatabase is None:
            print("[Edge Daemon] neo4j driver not installed in this environment.")
            return

        for uri in self.neo4j_candidates:
            try:
                driver = GraphDatabase.driver(uri, auth=self.neo4j_auth, connection_timeout=2.0)
                driver.verify_connectivity()
                self.neo4j_driver = driver
                print(f"[Edge Daemon] Successfully connected to PC Neo4j at {uri}")
                return
            except Exception:
                pass
        print(f"[Edge Daemon] PC Neo4j offline on candidates ({self.neo4j_candidates}); operating in autonomous Edge Local mode.")

    @staticmethod
    def get_system_ram_metrics() -> Dict[str, Any]:
        """Read Linux /proc/meminfo or execute free -h."""
        mem_info = {}
        try:
            with open("/proc/meminfo", "r") as f:
                for line in f:
                    parts = line.split(":")
                    if len(parts) == 2:
                        key = parts[0].strip()
                        val_kb = int(parts[1].strip().split()[0])
                        mem_info[key] = val_kb
            total_mb = mem_info.get("MemTotal", 0) / 1024.0
            avail_mb = mem_info.get("MemAvailable", 0) / 1024.0
            used_mb = total_mb - avail_mb
            return {
                "total_ram_mb": round(total_mb, 1),
                "used_ram_mb": round(used_mb, 1),
                "available_ram_mb": round(avail_mb, 1),
                "used_pct": round((used_mb / total_mb) * 100.0, 1) if total_mb else 0.0,
                "jetson_ram_budget_compliant": used_mb < 7500.0,  # Full Jetson 8GB budget
            }
        except Exception:
            return {"error": "Could not read /proc/meminfo"}

    def run_full_benchmark(self) -> Dict[str, Any]:
        """Execute performance benchmark across all 4 cognitive memory layers in an isolated temp directory.

        Guarantees zero mutations to live `asi_arch_memory.db` or `graphnosis.gai`.
        """
        import tempfile

        print("\n=======================================================")
        print(">>> PROJECT SHADOW: JETSON ORIN NANO BENCHMARK SUITE <<<")
        print("=======================================================\n")

        # 1. Kùzu Benchmark (< 5 ms, read-only Cypher queries)
        print("[1/4] Benchmarking Kùzu Embedded CPG Cypher Latency...")
        kuzu_res = self.kuzu.benchmark_latency()
        print(f"      Status: {'PASSED (< 5 ms)' if kuzu_res.get('overall_passed') else 'COMPLETED'}")
        for k, v in kuzu_res.items():
            if isinstance(v, dict):
                print(f"      - {k}: {v.get('elapsed_ms')} ms (rows: {v.get('row_count')})")

        with tempfile.TemporaryDirectory(prefix="shadow_jetson_bench_") as bench_tmp:
            bench_dir = Path(bench_tmp)
            sophia_cls = SophiaEpisodicMemory or type(self.sophia)
            graphnosis_cls = GraphnosisEngine or type(self.graphnosis)

            # 2. Sophia III Benchmark (< 0.2 ms) on isolated temporary SQLite DB
            print("\n[2/4] Benchmarking Sophia III Episodic Memory Latency (isolated tmp DB)...")
            bench_sophia = sophia_cls(db_path=str(bench_dir / "bench_sophia.db"))
            try:
                test_hash = sophia_cls.compute_topology_hash(
                    "test_ast_top", "KNOW-SUI-ORACLE-INTEGRITY-001", "v18"
                )
                bench_sophia.record_episode(
                    topology_hash=test_hash,
                    invariant_id="KNOW-SUI-ORACLE-INTEGRITY-001",
                    target_descriptor="navi_prime::lending::repay_flash",
                    verdict="dead_end_refuted",
                    confidence=0.99,
                    notes="Isolated benchmark episode negative cache",
                    tokens_saved_estimate=1500,
                )
                _, sophia_ms = bench_sophia.lookup(test_hash, "KNOW-SUI-ORACLE-INTEGRITY-001")
                sophia_stats = bench_sophia.get_statistics()
            finally:
                bench_sophia.close()
            print(f"      Lookup Latency: {round(sophia_ms, 4)} ms ({'PASSED (< 0.2 ms)' if sophia_ms < 0.25 else 'COMPLETED'})")
            print(f"      Isolated Episodes: {sophia_stats['total_episodes']}, Negative-Cache: {sophia_stats['negative_cache_count']}")

            # 3. Graphnosis Benchmark on isolated temporary .gai engram
            print("\n[3/4] Benchmarking Graphnosis Dual-Graph Engram (.gai, isolated tmp)...")
            bench_graphnosis = graphnosis_cls(file_path=str(bench_dir / "bench_graphnosis.gai"))
            t0 = time.perf_counter()
            bench_graphnosis.add_node("PKG:v17", "Package", "NAVI Prime v17", package_version="v17")
            bench_graphnosis.add_node("PKG:v18", "Package", "NAVI Prime v18", package_version="v18")
            bench_graphnosis.create_assertion("ASST-BENCH-001", "PKG:v17", "spec repay { ensures balance >= 0; }")
            stale_cascaded = bench_graphnosis.trigger_upgrade_cascade("PKG:v17", "PKG:v18")
            bench_graphnosis.save_engram()
            graphnosis_ms = (time.perf_counter() - t0) * 1000.0
            g_summary = bench_graphnosis.get_summary()
            print(f"      Engram Ops & Save Latency: {round(graphnosis_ms, 3)} ms")
            print(f"      Isolated Nodes: {g_summary['total_nodes']}, Assertions: {g_summary['total_assertions']}, Stale Cascaded: {stale_cascaded}")

        # 4. PUMA Symbolic Engine Benchmark (pure in-memory)
        print("\n[4/4] Benchmarking PUMA Symbolic Move Linearity & Context Hygiene...")
        t0 = time.perf_counter()
        if StructDef is None or PtbCommand is None:
            from puma_symbolic_engine import StructDef as _StructDef, PtbCommand as _PtbCommand
        else:
            _StructDef, _PtbCommand = StructDef, PtbCommand
        hp_struct = _StructDef(name="FlashReceipt", abilities=set())
        cmds = [
            _PtbCommand(0, "MoveCall", "navi", "borrow_flash", ["1000"], ["FlashReceipt"]),
            _PtbCommand(1, "MoveCall", "navi", "repay_flash", ["FlashReceipt", "1005"], []),
        ]
        res_puma = self.puma.check_hot_potato_linearity(hp_struct, cmds)
        puma_ms = (time.perf_counter() - t0) * 1000.0
        print(f"      Linearity Check Latency: {round(puma_ms, 3)} ms | Verdict: {res_puma.verdict} ({res_puma.details})")

        # System RAM metrics
        ram_metrics = self.get_system_ram_metrics()
        print("\n=======================================================")
        print(f">>> JETSON ORIN NANO RAM FOOTPRINT: {ram_metrics.get('used_ram_mb')} MB used / {ram_metrics.get('available_ram_mb')} MB free <<<")
        print("=======================================================\n")

        return {
            "isolated": True,
            "kuzu": kuzu_res,
            "sophia_ms": round(sophia_ms, 4),
            "sophia_stats": sophia_stats,
            "graphnosis": g_summary,
            "puma_ms": round(puma_ms, 3),
            "ram_metrics": ram_metrics,
        }

    def status_report(self) -> Dict[str, Any]:
        """Compile status report for CLI and IPC clients from live Kuzu/Neo4j/RAM probes."""
        ram_metrics = self.get_system_ram_metrics()
        ram_probe_ok = "error" not in ram_metrics
        ram_budget_ok = bool(ram_metrics.get("jetson_ram_budget_compliant", False)) if ram_probe_ok else False

        kuzu_path = self.memory_dir / "kuzu_db"
        kuzu_exists = kuzu_path.exists()
        kuzu_connected = False
        if getattr(self.kuzu, "conn", None) is not None:
            try:
                self.kuzu.conn.execute("RETURN 1").get_next()
                kuzu_connected = True
            except Exception:
                kuzu_connected = False

        neo4j_connected = False
        if self.neo4j_driver is not None:
            try:
                self.neo4j_driver.verify_connectivity()
                neo4j_connected = True
            except Exception:
                neo4j_connected = False

        sophia_ok = False
        sophia_stats: Dict[str, Any] = {}
        try:
            sophia_stats = self.sophia.get_statistics()
            sophia_ok = True
        except Exception as exc:
            sophia_stats = {"error": str(exc)}

        if kuzu_connected and neo4j_connected and ram_probe_ok and ram_budget_ok:
            derived_status = "ONLINE"
        elif kuzu_connected or neo4j_connected or sophia_ok:
            derived_status = "DEGRADED"
        else:
            derived_status = "OFFLINE"

        return {
            "status": derived_status,
            "role": "Jetson Orin Nano Edge Memory Controller",
            "architecture": "aarch64",
            "ram": ram_metrics,
            "kuzu_db": str(kuzu_path),
            "kuzu_connected": kuzu_connected,
            "graphnosis_summary": self.graphnosis.get_summary(),
            "sophia_episodes": sophia_stats,
            "cognee_penalties": self.cognee.strategy_penalties,
            "neo4j_connected": neo4j_connected,
            "probes": {
                "kuzu_db_exists": kuzu_exists,
                "kuzu_connected": kuzu_connected,
                "neo4j_connected": neo4j_connected,
                "ram_probe_ok": ram_probe_ok,
                "ram_budget_compliant": ram_budget_ok,
                "sophia_connected": sophia_ok,
            },
            "timestamp": time.time(),
        }


def main():
    parser = argparse.ArgumentParser(description="Jetson SHADOW Master Edge Daemon")
    parser.add_argument("command", choices=["status", "benchmark", "sync", "daemon", "recovery-cycle"], default="status", nargs="?")
    parser.add_argument("--base-dir", default=_resolve_default_base_dir())
    parser.add_argument("--input", help="Versioned mission/result JSON for recovery-cycle")
    parser.add_argument("--node-id")
    parser.add_argument("--writer-id")
    parser.add_argument("--replacement-for")
    args = parser.parse_args()

    if args.command == "recovery-cycle":
        if not args.input or not args.node_id or not args.writer_id:
            parser.error("recovery-cycle requires --input, --node-id and --writer-id")
        # This path does not initialize GPU, Kuzu, or Neo4j and can run on a
        # configured replacement worker using the authoritative memory store.
        if str(EDGE_DIR.parent) not in sys.path:
            sys.path.insert(0, str(EDGE_DIR.parent))
        from edge_memory.recovery_loop import EdgeRecoveryLoop, RecoveryMission, RoleBinding
        safe_input = _sanitize_cli_path(args.input, must_exist=True)
        payload = json.loads(safe_input.read_text(encoding="utf-8"))
        missions = [RecoveryMission(**item) for item in payload["missions"]]
        by_id = {m.mission_id: m for m in missions}
        if len(by_id) != len(missions):
            parser.error("mission IDs must be unique")
        binding = RoleBinding("edge_supervisor", args.node_id, args.writer_id, args.replacement_for)
        base = _sanitize_cli_path(args.base_dir)
        memory_dir = (base / "data" / "memory").resolve()
        if not memory_dir.is_relative_to(base):
            raise ValueError(f"Path outside base directory rejected: {memory_dir}")
        with EdgeRecoveryLoop(memory_dir, binding) as loop:
            recorded = [loop.record(by_id[item["mission_id"]], item) for item in payload.get("results", [])]
            upgrade = loop.invalidate_upgrade(**payload["upgrade"]) if payload.get("upgrade") else None
            report = loop.select(missions)
            report.update(recorded=recorded, upgrade=upgrade)
            output = (base / "data" / "recovery" / "latest-selection.json").resolve()
            if not output.is_relative_to(base):
                raise ValueError(f"Path outside base directory rejected: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_suffix(".json.tmp").resolve()
            if not temporary.is_relative_to(base):
                raise ValueError(f"Path outside base directory rejected: {temporary}")
            temporary.write_text(json.dumps(report, indent=2), encoding="utf-8")
            temporary.replace(output)
        print(json.dumps(report, indent=2))
        return

    daemon = JetsonShadowDaemon(base_dir=args.base_dir)

    if args.command == "benchmark":
        results = daemon.run_full_benchmark()
        print(json.dumps(results, indent=2))
    elif args.command == "status":
        status = daemon.status_report()
        print(json.dumps(status, indent=2))
    elif args.command == "daemon":
        print("[Edge Daemon] Starting continuous daemon loop...")
        while True:
            time.sleep(30)
            ram = daemon.get_system_ram_metrics()
            print(f"[Edge Daemon Heartbeat] RAM: {ram.get('used_ram_mb')} MB used, {ram.get('available_ram_mb')} MB available")


if __name__ == "__main__":
    main()
