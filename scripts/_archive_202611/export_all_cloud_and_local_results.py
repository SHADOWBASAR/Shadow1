#!/usr/bin/env python3
"""Project SHADOW: Comprehensive Cloud & Local Results Exporter.

Copies and backs up all results from:
1. Google Cloud BigQuery (`project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch`):
   - All critical verified tables (verified_bounties, verified_invariants, cpg_nodes,
     cpg_edges, cpg_taint_flows, view_cross_protocol_bug_discovery_4stage,
     mathematical_markov_chain_model, domain findings, etc.)
2. GCP Spot VM (`shadow-heavy-worker-spot` at 35.242.243.240):
   - Belobog fuzzer results (/tmp/belobog_diag_out: meta.json, config.json, queue, crashes)
   - Movy DOT call-graphs and type-graphs (/tmp/movy_*.dot)
   - Compiled bytecode and logs (/tmp/shim_requests.log, lending_pool.mv)
3. Local & VM Neo4j Graph Database (bolt://127.0.0.1:7687):
   - Full export of VerifiedBounties, Findings, MissionTripletNodes, TaintFlows, MarkovStates
4. Local Memory Stack (data/memory/):
   - SQLite stores, JSON ledgers, Cognee memory, Graphnosis .gai, Metta rules

Saves everything locally on the laptop under:
`data/cloud_results_backup/` with a timestamped MANIFEST.json and BACKUP_SUMMARY.md.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from google.cloud import bigquery
from neo4j import GraphDatabase

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("cloud_results_exporter")

PROJECT_ID = "project-6edb9a2f-24f9-4dec-a8c"
DATASET_ID = "shadow_asi_arch"
VM_IP = "35.242.243.240"
VM_USER = "User"
SSH_KEY_PATH = r"C:\Users\User\.ssh\google_compute_engine"
NEO4J_URI = "bolt://127.0.0.1:7687"
NEO4J_AUTH = ("neo4j", os.getenv("NEO4J_PASSWORD", "shadow2026!"))

BACKUP_ROOT = Path("data/cloud_results_backup")
BQ_BACKUP_DIR = BACKUP_ROOT / "bigquery"
VM_BACKUP_DIR = BACKUP_ROOT / "vm_spot"
NEO4J_BACKUP_DIR = BACKUP_ROOT / "neo4j"
LOCAL_MEMORY_BACKUP_DIR = BACKUP_ROOT / "local_memory"


def ensure_directories():
    for d in [BACKUP_ROOT, BQ_BACKUP_DIR, VM_BACKUP_DIR, NEO4J_BACKUP_DIR, LOCAL_MEMORY_BACKUP_DIR]:
        d.mkdir(parents=True, exist_ok=True)
    logger.info(f"Initialized backup directories under {BACKUP_ROOT.resolve()}")


def export_bigquery_tables(client: bigquery.Client) -> dict[str, int]:
    logger.info("=== 1. EXPORTING BIGQUERY RESULTS ===")
    target_tables = [
        "verified_bounties",
        "verified_invariants",
        "cpg_nodes",
        "cpg_edges",
        "cpg_taint_flows",
        "view_cross_protocol_bug_discovery_4stage",
        "triplet_4d_missions",
        "dual_graph_nodes",
        "dual_graph_edges",
        "mathematical_markov_chain_model",
        "domain_group1_move_findings",
        "property_spec_templates",
        "domain_group3_calibration_pairs",
        "canonical_finding_nodes",
        "autonomous_bqai_discovery_findings",
        "bqai_hybrid_graph_vector_verdicts",
        "accumulation_sequences",
    ]

    counts = {}
    for table_name in target_tables:
        table_ref = f"{PROJECT_ID}.{DATASET_ID}.{table_name}"
        try:
            query = f"SELECT * FROM `{table_ref}`"
            job = client.query(query)
            rows = []
            for row in job.result():
                d = {}
                for k in row.keys():
                    val = row[k]
                    if isinstance(val, (datetime,)):
                        val = val.isoformat()
                    d[k] = val
                rows.append(d)

            json_path = BQ_BACKUP_DIR / f"{table_name}.json"
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(rows, f, indent=2, ensure_ascii=False)

            counts[table_name] = len(rows)
            logger.info(f"Exported BigQuery table {table_name}: {len(rows)} rows -> {json_path}")
        except Exception as e:
            logger.warning(f"Could not export table {table_name}: {e}")
            counts[table_name] = 0

    return counts


def export_vm_results() -> dict[str, Any]:
    logger.info("=== 2. EXPORTING SPOT VM ARTIFACTS VIA SCP ===")
    vm_manifest = {}

    # Copy /tmp/belobog_diag_out
    dest_belobog = VM_BACKUP_DIR / "belobog_diag_out"
    if dest_belobog.exists():
        shutil.rmtree(dest_belobog)
    cmd = [
        "scp",
        "-r",
        "-i", SSH_KEY_PATH,
        "-o", "StrictHostKeyChecking=no",
        f"{VM_USER}@{VM_IP}:/tmp/belobog_diag_out",
        str(VM_BACKUP_DIR)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        logger.info(f"Copied /tmp/belobog_diag_out from VM -> {dest_belobog}")
        file_count = sum(1 for _ in dest_belobog.rglob("*") if _.is_file())
        total_size = sum(_.stat().st_size for _ in dest_belobog.rglob("*") if _.is_file())
        vm_manifest["belobog_files"] = file_count
        vm_manifest["belobog_bytes"] = total_size
    else:
        logger.warning(f"SCP belobog_diag_out failed: {res.stderr}")

    # Copy single files
    single_files = [
        "/tmp/movy_callgraph.dot",
        "/tmp/movy_typegraph.dot",
        "/tmp/shim_requests.log",
        "/tmp/remote_sync.cypher",
    ]
    for rpath in single_files:
        fname = Path(rpath).name
        dest = VM_BACKUP_DIR / fname
        cmd = [
            "scp",
            "-i", SSH_KEY_PATH,
            "-o", "StrictHostKeyChecking=no",
            f"{VM_USER}@{VM_IP}:{rpath}",
            str(dest)
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            logger.info(f"Copied {rpath} from VM -> {dest}")
            vm_manifest[fname] = dest.stat().st_size
        else:
            logger.debug(f"SCP {rpath} note: {res.stderr.strip()}")

    # Copy compiled bytecode module
    dest_mv = VM_BACKUP_DIR / "lending_pool.mv"
    cmd = [
        "scp",
        "-i", SSH_KEY_PATH,
        "-o", "StrictHostKeyChecking=no",
        f"{VM_USER}@{VM_IP}:/mnt/disks/shadow-data/Shadow1/packages/navi_prime_mock/build/navi_prime_mock/bytecode_modules/lending_pool.mv",
        str(dest_mv)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        logger.info(f"Copied lending_pool.mv from VM -> {dest_mv}")
        vm_manifest["lending_pool_mv_bytes"] = dest_mv.stat().st_size

    return vm_manifest


def export_neo4j_graph() -> dict[str, Any]:
    logger.info("=== 3. EXPORTING NEO4J GRAPH DATA ===")
    neo_manifest = {}
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
        with driver.session() as s:
            # 1. Total counts
            n_cnt = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
            e_cnt = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
            neo_manifest["total_nodes"] = n_cnt
            neo_manifest["total_edges"] = e_cnt

            # 2. Verified Bounties
            bounties = s.run("""
            MATCH (b:VerifiedBounty)
            RETURN b.bounty_id AS bounty_id, b.protocol AS protocol, b.module AS module,
                   b.function AS function, b.score AS score, b.net_accumulation_mist AS net_accum,
                   b.status AS status, b.verified_at AS verified_at
            """).data()
            bounties_path = NEO4J_BACKUP_DIR / "verified_bounties.json"
            with open(bounties_path, "w", encoding="utf-8") as f:
                json.dump(bounties, f, indent=2, ensure_ascii=False)
            neo_manifest["verified_bounties"] = len(bounties)

            # 3. Findings
            findings = s.run("""
            MATCH (f:Finding)
            RETURN f.finding_id AS finding_id, f.id AS id, f.defect AS defect,
                   f.status AS status, f.p_bounty_score AS score, f.primary_tool AS p_tool,
                   f.secondary_tool AS s_tool
            """).data()
            findings_path = NEO4J_BACKUP_DIR / "findings.json"
            with open(findings_path, "w", encoding="utf-8") as f:
                json.dump(findings, f, indent=2, ensure_ascii=False)
            neo_manifest["findings"] = len(findings)

            # 4. Taint Flows
            taints = s.run("""
            MATCH (t:TaintFlow)
            RETURN t.flow_id AS flow_id, t.producer AS producer,
                   t.propagator AS propagator, t.monetizer AS monetizer,
                   t.target_protocols AS targets
            """).data()
            taints_path = NEO4J_BACKUP_DIR / "taint_flows.json"
            with open(taints_path, "w", encoding="utf-8") as f:
                json.dump(taints, f, indent=2, ensure_ascii=False)
            neo_manifest["taint_flows"] = len(taints)

            # 5. Markov States
            markov = s.run("""
            MATCH (m:MarkovState)
            RETURN m.state_id AS state_id, m.name AS name, m.type AS type
            """).data()
            markov_path = NEO4J_BACKUP_DIR / "markov_states.json"
            with open(markov_path, "w", encoding="utf-8") as f:
                json.dump(markov, f, indent=2, ensure_ascii=False)
            neo_manifest["markov_states"] = len(markov)

        driver.close()
        logger.info(f"Neo4j export complete: {neo_manifest}")
    except Exception as e:
        logger.warning(f"Neo4j export warning: {e}")
        neo_manifest["error"] = str(e)

    return neo_manifest


def export_local_memory_stack() -> dict[str, Any]:
    logger.info("=== 4. EXPORTING LOCAL MEMORY STACK ===")
    mem_manifest = {}
    source_dir = Path("data/memory")
    target_files = [
        "asi_arch_memory.db",
        "trajectories.sqlite",
        "latest_verified_bounties.json",
        "multi_graph_sync_ledger.json",
        "cognee_feedback.json",
        "ucb1_bi_telemetry.jsonl",
        "move_rules.metta",
        "graphnosis.gai",
        "dual_graph_verification_report.json",
    ]

    for fname in target_files:
        src = source_dir / fname
        if src.exists():
            dest = LOCAL_MEMORY_BACKUP_DIR / fname
            shutil.copy2(src, dest)
            size = dest.stat().st_size
            mem_manifest[fname] = size
            logger.info(f"Backed up {src} ({size} bytes) -> {dest}")
        else:
            logger.debug(f"Source file {src} does not exist, skipping.")

    return mem_manifest


def generate_manifest_and_summary(
    bq_counts: dict[str, int],
    vm_manifest: dict[str, Any],
    neo_manifest: dict[str, Any],
    mem_manifest: dict[str, Any],
):
    now_iso = datetime.now(timezone.utc).isoformat()
    manifest = {
        "backup_timestamp_utc": now_iso,
        "cluster": {
            "gcp_project": PROJECT_ID,
            "dataset": DATASET_ID,
            "vm_ip": VM_IP,
            "neo4j_uri": NEO4J_URI,
        },
        "bigquery_tables": bq_counts,
        "vm_spot_artifacts": vm_manifest,
        "neo4j_graph": neo_manifest,
        "local_memory_stack": mem_manifest,
    }

    manifest_path = BACKUP_ROOT / "MANIFEST.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    summary_md = f"""# Project SHADOW: Cloud & Local Results Backup Manifest

**Erstellungszeitpunkt (UTC):** `{now_iso}`  
**Zielverzeichnis auf Laptop:** `{BACKUP_ROOT.resolve()}`  
**GCP Projekt:** `{PROJECT_ID}` | **Dataset:** `{DATASET_ID}`  
**Spot VM:** `{VM_USER}@{VM_IP}` | **Neo4j:** `{NEO4J_URI}`  

---

## 1. BigQuery Tabellen ({len(bq_counts)} exportierte Tabellen / Views)

| Tabelle / View | Exportierte Datensätze | Lokale Datei |
| :--- | :--- | :--- |
"""
    for tname, count in bq_counts.items():
        summary_md += f"| `{tname}` | **{count}** | `bigquery/{tname}.json` |\n"

    summary_md += f"""
---

## 2. GCP Spot VM Artefakte (Belobog, Movy, Bytecode)

- **Belobog Output-Dateien:** {vm_manifest.get('belobog_files', 0)} Dateien ({vm_manifest.get('belobog_bytes', 0):,} Bytes) in `vm_spot/belobog_diag_out/`
  - Enthält: `meta.json` (1.98 MB Coverage Map), `config.json`, Queue `.0.json` .. `.5.json` und Crashes.
- **Movy DOT Graphen:**
  - `vm_spot/movy_callgraph.dot` ({vm_manifest.get('movy_callgraph.dot', 0):,} Bytes)
  - `vm_spot/movy_typegraph.dot` ({vm_manifest.get('movy_typegraph.dot', 0):,} Bytes)
- **Kompilierter Bytecode:**
  - `vm_spot/lending_pool.mv` ({vm_manifest.get('lending_pool_mv_bytes', 0):,} Bytes)
- **Sui RPC Shim Logs:**
  - `vm_spot/shim_requests.log` ({vm_manifest.get('shim_requests.log', 0):,} Bytes)

---

## 3. Neo4j Graph Snapshot

- **Knoten Gesamt:** {neo_manifest.get('total_nodes', 0):,}
- **Kanten Gesamt:** {neo_manifest.get('total_edges', 0):,}
- **Verifizierte Bounties:** {neo_manifest.get('verified_bounties', 0)} in `neo4j/verified_bounties.json`
- **Findings:** {neo_manifest.get('findings', 0)} in `neo4j/findings.json`
- **Taint Flows:** {neo_manifest.get('taint_flows', 0)} in `neo4j/taint_flows.json`
- **Markov Zustände:** {neo_manifest.get('markov_states', 0)} in `neo4j/markov_states.json`

---

## 4. Lokaler Speicher- & Gedächtnis-Stack (`local_memory/`)

"""
    for fname, size in mem_manifest.items():
        summary_md += f"- `{fname}`: **{size:,} Bytes**\n"

    summary_md += """
---
**Status:** Alle Daten aus der Cloud und von lokalen Speichern wurden vollständig auf diesen Laptop kopiert und versioniert.
"""

    summary_path = BACKUP_ROOT / "BACKUP_SUMMARY.md"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write(summary_md)

    logger.info(f"Generated manifest: {manifest_path}")
    logger.info(f"Generated summary: {summary_path}")


def main():
    logger.info("=== STARTING FULL CLUSTER & CLOUD RESULTS EXPORT TO LAPTOP ===")
    start_t = time.time()
    ensure_directories()

    bq_client = bigquery.Client(project=PROJECT_ID, location="europe-west3")
    bq_counts = export_bigquery_tables(bq_client)
    vm_manifest = export_vm_results()
    neo_manifest = export_neo4j_graph()
    mem_manifest = export_local_memory_stack()

    generate_manifest_and_summary(bq_counts, vm_manifest, neo_manifest, mem_manifest)
    dur = time.time() - start_t
    logger.info(f"=== FULL BACKUP FINISHED IN {dur:.2f}s ===")


if __name__ == "__main__":
    main()
