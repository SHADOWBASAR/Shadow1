#!/usr/bin/env python3
"""
Full Cluster Data Reader:
Performs a live structured read-out of all data feeds across:
1. Ubuntu PC Neo4j (192.168.178.41)
2. Jetson Orin Nano (192.168.178.36)
3. Local PC (Windows Laptop)
"""
import json
import paramiko
from neo4j import GraphDatabase
import os

def _shadow_required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value

def read_ubuntu_pc_neo4j():
    uri = "bolt://192.168.178.41:7687"
    print("\n" + "="*80)
    print(f"1. UBUNTU PC NEO4J 5.26+ DATA FEED (bolt://192.168.178.41:7687)")
    print("="*80)
    driver = GraphDatabase.driver(uri, auth=("neo4j", _shadow_required_env('SHADOW_LAN_PASSWORD')), connection_timeout=5)
    with driver.session() as s:
        # Overview
        total_nodes = s.run("MATCH (n) RETURN count(n) as c").single()["c"]
        total_rels = s.run("MATCH ()-[r]->() RETURN count(r) as c").single()["c"]
        print(f"[*] Total Nodes: {total_nodes} | Total Relationships: {total_rels}")
        
        # Labels
        labels = [r[0] for r in s.run("CALL db.labels() YIELD label RETURN label ORDER BY label").values()]
        print(f"[*] Node Labels ({len(labels)}):")
        for l in labels:
            cnt = s.run(f"MATCH (n:`{l}`) RETURN count(n) as c").single()["c"]
            print(f"    - :{l:<25} = {cnt:>5} nodes")
            
        # Detailed Findings
        print(f"\n[*] All Structured Findings in Neo4j (:FindingCandidateNode):")
        findings = s.run("MATCH (f:FindingCandidateNode) RETURN f ORDER BY f.p_bounty_score DESC").data()
        for i, row in enumerate(findings):
            f = row["f"]
            fid = f.get("finding_id") or f.get("job_id")
            score = f.get("p_bounty_score") or f.get("bounty_score")
            primary = f.get("primary_protocol") or f.get("target_protocol")
            sec = f.get("secondary_protocol", "N/A")
            tool1 = f.get("evaluated_tool")
            tool2 = f.get("secondary_tool")
            rule8 = f.get("rule8_linear_guard", "N/A")
            delta = f.get("delta_accum_usd", "N/A")
            witness = f.get("counterexample_witness")
            print(f"  [{i+1:02d}] {fid} (Score: {score})")
            print(f"       Protocols: {primary} x {sec}")
            print(f"       Tools: {tool1} [Primary] x {tool2} [Secondary] (Dual-Confirmed: {f.get('dual_tool_confirmation')})")
            print(f"       Rule 8 Linear Guard: {rule8} | Delta Net Extraction: ${delta} USD")
            print(f"       Witness: {str(witness)[:110]}...")
            print(f"       Reproduction Ref: {f.get('reproduction_ref')}")
    driver.close()

def read_jetson_orin():
    print("\n" + "="*80)
    print("2. JETSON ORIN NANO EDGE DATA FEED (192.168.178.36)")
    print("="*80)
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect("192.168.178.36", port=22, username="or", password=_shadow_required_env('SHADOW_JETSON_PASSWORD'), timeout=10)
    
    # Process
    stdin, stdout, stderr = ssh.exec_command("ps aux | grep shadow-rust-controller | grep -v grep")
    proc = stdout.read().decode().strip()
    print(f"[*] Edge Daemon Process:\n    {proc}")
    
    # Memory files
    stdin, stdout, stderr = ssh.exec_command("ls -lh /home/or/shadow1/data/memory")
    print(f"\n[*] Memory Directory on Jetson (/home/or/shadow1/data/memory):\n{stdout.read().decode()}")
    
    # Bounties file
    stdin, stdout, stderr = ssh.exec_command("cat /home/or/shadow1/data/memory/latest_verified_bounties.json")
    bdata = json.loads(stdout.read().decode())
    b_items = bdata.get("bounties", [])
    print(f"[*] Latest Verified Bounties on Jetson ({len(b_items)} structured entries, synced at {bdata.get('cluster_sync_timestamp')}):")
    for i, b in enumerate(b_items):
        spec = b.get("candidate_property_spec", {})
        print(f"  [{i+1:02d}] {b.get('finding_id')}")
        print(f"       Target: {b.get('target_slice_ast')} | p_bounty: {spec.get('p_bounty_score')}")
        print(f"       Tool Pair: {spec.get('primary_tool')} x {spec.get('secondary_tool')}")
        print(f"       Witness: {json.dumps(b.get('witness'))[:100]}...")
        
    # SQLite tables
    py_sql = """python3 - << 'EOF'
import sqlite3

con = sqlite3.connect('/home/or/shadow1/data/memory/asi_arch_memory.db')
cur = con.cursor()
tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
for t in tables:
    cnt = cur.execute(f"SELECT count(*) FROM {t};").fetchone()[0]
    print(f"    - Table {t:<26} = {cnt:>4} rows")
EOF
"""
    stdin, stdout, stderr = ssh.exec_command(py_sql)
    print(f"\n[*] Jetson Sophia III SQLite Tables (/home/or/shadow1/data/memory/asi_arch_memory.db):\n{stdout.read().decode()}")
    
    # Sync Delta Log
    stdin, stdout, stderr = ssh.exec_command("tail -n 3 /home/or/shadow1/data/memory/sync_delta_log.jsonl")
    print(f"[*] Sample Live Sync Delta Log Stream (last 3 JSONL records):\n{stdout.read().decode()}")
    
    ssh.close()

def read_local_pc():
    print("\n" + "="*80)
    print("3. LOCAL PC (WINDOWS LAPTOP) STORAGE & FINDINGS")
    print("="*80)
    with open("data/findings/synthesized_cross_protocol_defect_missions.json", "r", encoding="utf-8") as f:
        synth = json.load(f)
    print(f"[*] Synthesized Missions File: data/findings/synthesized_cross_protocol_defect_missions.json")
    print(f"    - Missions Count: {len(synth['synthesized_cross_protocol_missions'])}")
    print(f"    - Rule 8 Demonstrated Cases: {len(synth['anti_fp_gate_rule8_demonstration'])}")
    for i, m in enumerate(synth["synthesized_cross_protocol_missions"]):
        print(f"    [{i+1:02d}] {m['mission_id']}: {m['title'][:70]}...")
        print(f"         Protocols: {m['target_protocols']} | Channels: {m['primary_channel']} | Defect Classes: {m['defect_classes']}")
        print(f"         Pareto Score: {m['map_elites_pareto_score']['scalarized_pareto_score']} | Loss USD: ${m['economics']['expected_net_loss_usd']}")

if __name__ == "__main__":
    read_ubuntu_pc_neo4j()
    read_jetson_orin()
    read_local_pc()
    print("\n" + "="*80)
    print("ALL CLUSTER DATA FEEDS ARE LIVE, STRUCTURED, AND READABLE!")
    print("="*80)

