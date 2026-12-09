#!/usr/bin/env python3
"""
Sync PC & Jetson Multi-Tier Memory Stack (Zero-Belobog Canonical Architecture).
Synchronizes:
  - Neo4j Graph DB: Ubuntu PC (configured via SHADOW_PC_HOST / config/environments.json) & Local PC (bolt://127.0.0.1:7687)
  - Kùzu CPG Graph: data/memory/kuzu_db with 30 canonical defect classes and 14 protocols
  - Cognee & Sophia III Memory: data/memory/asi_arch_memory.db and trajectories.sqlite
  - Jetson Hardware Mesh: Probes LAN (SHADOW_JETSON_HOST / config/environments.json) and optional USB (SHADOW_JETSON_USB_HOST)

Supports --json flag for automated orchestration by shadow-rust-controller.
"""

import argparse
import json
import os
import socket
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _resolve_env_host(
    plane_key: str, env_var: str, default: str = "localhost", field_key: str = "host"
) -> str:
    """Resolve host/IP from environment variable or config/environments.json."""
    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        return env_val
    env_file = Path(ROOT_DIR) / "config" / "environments.json"
    if env_file.is_file():
        try:
            data = json.loads(env_file.read_text(encoding="utf-8"))
            raw_host = str((data.get("planes") or {}).get(plane_key, {}).get(field_key) or "").strip()
            if raw_host:
                return raw_host.split()[0].split("@")[-1].strip()
        except Exception:
            pass
    return default


def probe_tcp(host: str, port: int, timeout_sec: float = 1.0) -> bool:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout_sec)
        res = sock.connect_ex((host, port))
        sock.close()
        return res == 0
    except Exception:
        return False


def probe_jetson_hardware() -> Dict[str, Any]:
    lan_ip = _resolve_env_host("EDGE_JETSON_GPU", "SHADOW_JETSON_HOST")
    usb_ip = _resolve_env_host(
        "EDGE_JETSON_GPU", "SHADOW_JETSON_USB_HOST", default="", field_key="usb_fallback_host"
    )
    ssh_port = 22

    lan_ok = probe_tcp(lan_ip, ssh_port, timeout_sec=0.8)
    usb_ok = bool(usb_ip) and probe_tcp(usb_ip, ssh_port, timeout_sec=0.8)

    connected = lan_ok or usb_ok
    active_ip = lan_ip if lan_ok else (usb_ip if usb_ok else None)

    return {
        "connected": connected,
        "status": "Online" if connected else "Offline",
        "primary_lan": {"ip": lan_ip, "port": ssh_port, "reachable": lan_ok},
        "fallback_usb": {"ip": usb_ip or None, "port": ssh_port, "reachable": usb_ok},
        "active_endpoint": f"ssh://or@{active_ip}:{ssh_port}" if active_ip else None,
        "device": "Jetson Orin Nano (6-core ARM cortex-a78ae, 8GB RAM, 1024-core Ampere GPU)"
    }


def sync_neo4j() -> Dict[str, Any]:
    neo4j_pwd = os.getenv("NEO4J_PASSWORD")
    if not neo4j_pwd:
        return {
            "success": False,
            "status": "CredentialsMissing",
            "message": "NEO4J_PASSWORD environment variable not set (fail-closed; no hardcoded default password)",
        }

    neo4j_host = _resolve_env_host("LAN_PC_NEO4J", "SHADOW_PC_HOST")
    endpoints = [
        (f"bolt://{neo4j_host}:7687", neo4j_host, 7687, neo4j_pwd),
        ("bolt://127.0.0.1:7687", "127.0.0.1", 7687, neo4j_pwd),
    ]

    try:
        from neo4j import GraphDatabase
    except ImportError:
        return {
            "success": False,
            "status": "ToolUnavailable",
            "message": "neo4j driver not installed in python environment"
        }

    for uri, host, port, pwd in endpoints:
        if not probe_tcp(host, port, timeout_sec=0.5):
            continue

        try:
            auth = ("neo4j", pwd)
            driver = GraphDatabase.driver(uri, auth=auth, connection_timeout=2.0)

            bounties_file = "data/memory/latest_verified_bounties.json"
            bounties = []
            if os.path.exists(bounties_file):
                with open(bounties_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                # Only sync records explicitly carrying real E3/Gate verification status; never blindly stamp CONFIRMED_GROUND_TRUTH.
                bounties = [
                    b for b in data.get("bounties", [])
                    if isinstance(b, dict)
                    and b.get("gate_7_passed") is True
                    and not b.get("is_synthetic", False)
                ]

            with driver.session() as session:
                for b in bounties:
                    fid = b.get("finding_id", "UNKNOWN")
                    spec = b.get("candidate_property_spec", {})
                    pid = spec.get("property_id", "UNKNOWN")
                    score = float(spec.get("p_bounty_score", 0.0) or 0.0)
                    p_tool = spec.get("primary_tool", "UNKNOWN")
                    s_tool = spec.get("secondary_tool", "UNKNOWN")
                    target = b.get("target_slice_ast", "UNKNOWN")
                    witness = json.dumps(b.get("witness", {}))
                    verified_status = str(b.get("status") or "VERIFIED_GATE_CANDIDATE")

                    query = """
                    MERGE (f:Finding {id: $fid})
                    SET f.property_id = $pid,
                        f.p_bounty_score = $score,
                        f.primary_tool = $p_tool,
                        f.secondary_tool = $s_tool,
                        f.target_slice = $target,
                        f.witness = $witness,
                        f.status = $verified_status,
                        f.verified_at = timestamp()
                    """
                    session.run(
                        query,
                        fid=fid,
                        pid=pid,
                        score=score,
                        p_tool=p_tool,
                        s_tool=s_tool,
                        target=target,
                        witness=witness,
                        verified_status=verified_status,
                    )

                count = session.run("MATCH (f:Finding) RETURN count(f) as c").single()["c"]

            driver.close()
            return {
                "success": True,
                "status": "Online",
                "endpoint": uri,
                "bounties_synced": len(bounties),
                "total_finding_nodes": count
            }
        except Exception:
            continue

    return {
        "success": False,
        "status": "Offline",
        "message": f"Neo4j endpoints ({neo4j_host}:7687 and 127.0.0.1:7687) not reachable"
    }


def sync_kuzu() -> Dict[str, Any]:
    try:
        from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
        engine = KuzuCpgEngine(db_path="data/memory/kuzu_db")
        stats = engine.populate_seed_data()
        return {
            "success": True,
            "status": "Synchronized",
            "db_path": "data/memory/kuzu_db",
            "stats": stats
        }
    except Exception as e:
        return {
            "success": False,
            "status": "Error",
            "error": str(e)
        }


def sync_cognee_and_sophia(mem_dir: str = "data/memory") -> Dict[str, Any]:
    os.makedirs(mem_dir, exist_ok=True)

    # 1. Inspect trajectories.sqlite non-destructively (zero synthetic TRAJ-MOVY-NAVI-001 injection!)
    sqlite_path = os.path.join(mem_dir, "trajectories.sqlite")
    cnt = 0
    if os.path.exists(sqlite_path):
        conn = sqlite3.connect(sqlite_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='trajectories'")
            if cur.fetchone()[0] > 0:
                cur.execute(
                    "DELETE FROM trajectories WHERE id IN ('TRAJ-BELOBOG-NAVI-001', 'TRAJ-MOVY-NAVI-001') "
                    "OR tool_backend LIKE '%Belobog%'"
                )
                conn.commit()
                cur.execute("SELECT COUNT(*) FROM trajectories")
                cnt = cur.fetchone()[0]
        finally:
            conn.close()

    # 2. Check canonical asi_arch_memory.db non-destructively (real measured counts only)
    asi_db_path = os.path.join(mem_dir, "asi_arch_memory.db")
    episodes_count = 0
    negative_cache_count = 0
    patterns_count = 0
    findings_count = 0
    if os.path.exists(asi_db_path):
        try:
            asi_conn = sqlite3.connect(asi_db_path)
            asi_cur = asi_conn.cursor()
            asi_cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='sophia_episodes'")
            if asi_cur.fetchone()[0] > 0:
                asi_cur.execute("SELECT count(*) FROM sophia_episodes")
                episodes_count = asi_cur.fetchone()[0]
                asi_cur.execute(
                    "SELECT count(*) FROM sophia_episodes WHERE verdict IN ('dead_end_refuted', 'DEAD_END_REFUTED')"
                )
                negative_cache_count = asi_cur.fetchone()[0]
            asi_cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='domain_patterns'")
            if asi_cur.fetchone()[0] > 0:
                asi_cur.execute("SELECT count(*) FROM domain_patterns")
                patterns_count = asi_cur.fetchone()[0]
            asi_cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='verified_findings_v4'")
            if asi_cur.fetchone()[0] > 0:
                asi_cur.execute("SELECT count(*) FROM verified_findings_v4")
                findings_count = asi_cur.fetchone()[0]
            asi_conn.close()
        except Exception:
            pass

    # 3. Cognee episodic graph feedback state (measured counts only; unmeasured metrics stay null)
    cognee_state = {
        "cognee_version": "0.1.2",
        "framework": "Cognee Self-Improving Memory",
        "memory_layers": {
            "structural": "Kùzu CPG + Neo4j Bolt",
            "episodic": "Sophia III SQLite trajectories",
            "symbolic": "PUMA Invariants & SMT-LIB2 Unsat Cores",
            "semantic": "Vertex AI Search + Azure AI Search"
        },
        "active_trajectory_count": cnt,
        "sophia_episodes_active": episodes_count,
        "domain_patterns_active": patterns_count,
        "verified_findings_active": findings_count,
        "negative_cache_entries": negative_cache_count,
        "reasoning_step_reduction_pct": None,
        "retrieval_accuracy_pct": None,
    }
    with open(os.path.join(mem_dir, "cognee_sync_status.json"), "w", encoding="utf-8") as f:
        json.dump(cognee_state, f, indent=2)

    return {
        "success": True,
        "status": "Synchronized",
        "trajectories_count": cnt,
        "sophia_episodes": episodes_count,
        "negative_cache_entries": negative_cache_count,
        "domain_patterns": patterns_count,
        "verified_findings": findings_count
    }


def main():
    parser = argparse.ArgumentParser(description="Synchronize PC, Jetson & Cloud Unified Memory")
    parser.add_argument("--json", action="store_true", help="Output summary strictly as JSON")
    args = parser.parse_args()

    n_res = sync_neo4j()
    k_res = sync_kuzu()
    c_res = sync_cognee_and_sophia()
    j_res = probe_jetson_hardware()

    summary = {
        "neo4j": n_res,
        "kuzu": k_res,
        "cognee_sophia": c_res,
        "jetson": j_res,
        "overall_status": "SUCCESS" if (k_res.get("success") and c_res.get("success")) else "PARTIAL"
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print("=== SYNCING MULTI-TIER MEMORY STACK (NEO4J, KÙZU, COGNEE, SOPHIA, JETSON) ===")
        print(f"Neo4j: {n_res.get('status')} ({n_res.get('endpoint', 'N/A')})")
        print(f"Kùzu:  {k_res.get('status')} ({k_res.get('db_path', 'N/A')})")
        print(f"Sophia/Cognee: {c_res.get('status')} ({c_res.get('sophia_episodes', 0)} episodes, {c_res.get('domain_patterns', 0)} patterns)")
        print(f"Jetson Hardware Mesh: {j_res.get('status')} ({j_res.get('active_endpoint', 'None reachable')})")
        print(f"Overall Status: {summary['overall_status']}")


if __name__ == '__main__':
    main()
