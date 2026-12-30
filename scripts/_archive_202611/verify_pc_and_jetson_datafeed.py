import json
import sqlite3
import paramiko
from neo4j import GraphDatabase
import os

def _shadow_required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


print("=================================================================")
print("PROJECT SHADOW: LIVE DATA FEED VERIFICATION")
print("Target 1: Ubuntu PC (192.168.178.41) - Neo4j 5.26+ & Filesystem")
print("Target 2: Jetson Orin Nano (192.168.178.36) - Edge Supervisor & Memory")
print("Target 3: Local Windows Host - Local Stores & Synthesized Findings")
print("=================================================================\n")

# -------------------------------------------------------------
# 1. UBUNTU PC NEO4J DETAILED QUERY
# -------------------------------------------------------------
print("[1] Querying Neo4j on Ubuntu PC (bolt://192.168.178.41:7687)...")
try:
    driver = GraphDatabase.driver("bolt://192.168.178.41:7687", auth=("neo4j", _shadow_required_env('SHADOW_LAN_PASSWORD')), connection_timeout=5)
    with driver.session() as s:
        # Node labels count
        lbl_res = s.run("CALL db.labels() YIELD label RETURN label ORDER BY label").values()
        labels = [r[0] for r in lbl_res]
        print(f"[*] Total Labels ({len(labels)}): {labels}")
        
        counts = {}
        for l in labels:
            c = s.run(f"MATCH (n:`{l}`) RETURN count(n) as c").single()["c"]
            counts[l] = c
            print(f"    - :{l} = {c} nodes")
            
        # Sample FindingCandidateNode
        print("\n[*] Sample FindingCandidateNode (Detailed & Structured):")
        findings = s.run("MATCH (f:FindingCandidateNode) RETURN f LIMIT 5").data()
        for i, row in enumerate(findings):
            node = row["f"]
            print(f"    Finding #{i+1}:")
            for k, v in node.items():
                print(f"      {k}: {v}")
                
        # Sample DualGraphNode
        print("\n[*] Sample DualGraphNode:")
        dual_sample = s.run("MATCH (d:DualGraphNode) RETURN d LIMIT 2").data()
        for i, row in enumerate(dual_sample):
            print(f"    DualGraph #{i+1}: {dict(row['d'])}")
            
        # Relationships
        rels = s.run("MATCH ()-[r]->() RETURN type(r) as t, count(r) as c").data()
        print(f"\n[*] Relationships in Neo4j:")
        for r in rels:
            print(f"    - [:{r['t']}] = {r['c']}")
            
    driver.close()
    print("[+] Neo4j on Ubuntu PC successfully verified & data is readable!\n")
except Exception as e:
    print(f"[-] Neo4j Error: {e}\n")

# -------------------------------------------------------------
# 2. UBUNTU PC SSH FILESYSTEM CHECK
# -------------------------------------------------------------
print("[2] Connecting via SSH to Ubuntu PC (ff@192.168.178.41)...")
try:
    ssh_pc = paramiko.SSHClient()
    ssh_pc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh_pc.connect("192.168.178.41", port=22, username="ff", password=_shadow_required_env('SHADOW_LAN_PASSWORD'), timeout=10)
    
    cmd_pc = "ls -la /home/ff && uname -a && uptime && free -h"
    stdin, stdout, stderr = ssh_pc.exec_command(cmd_pc)
    out = stdout.read().decode()
    print("[*] Output from ff@192.168.178.41:")
    print(out)
    
    # Check if latest_pc_verified_bounties.json exists
    stdin, stdout, stderr = ssh_pc.exec_command("cat /home/ff/latest_pc_verified_bounties.json 2>/dev/null | head -n 30")
    bounties_pc = stdout.read().decode()
    if bounties_pc:
        print("[*] Preview of /home/ff/latest_pc_verified_bounties.json on Ubuntu PC:")
        print(bounties_pc[:500] + "...")
    else:
        print("[*] /home/ff/latest_pc_verified_bounties.json not present directly in /home/ff.")
        
    ssh_pc.close()
    print("[+] Ubuntu PC SSH check completed.\n")
except Exception as e:
    print(f"[-] Ubuntu PC SSH Error: {e}\n")

# -------------------------------------------------------------
# 3. JETSON ORIN NANO SSH CHECK
# -------------------------------------------------------------
print("[3] Connecting via SSH to Jetson Orin Nano (or@192.168.178.36)...")
try:
    ssh_jetson = paramiko.SSHClient()
    ssh_jetson.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh_jetson.connect("192.168.178.36", port=22, username="or", password=_shadow_required_env('SHADOW_JETSON_PASSWORD'), timeout=10)
    
    cmd_jetson = "ls -la /home/or && uname -a && uptime && free -h"
    stdin, stdout, stderr = ssh_jetson.exec_command(cmd_jetson)
    out_j = stdout.read().decode()
    print("[*] Output from or@192.168.178.36:")
    print(out_j)
    
    # Check for shadow1 directory or SQLite files on Jetson
    cmd_find = "find /home/or -maxdepth 3 -name '*.sqlite' -o -name '*.db' -o -name '*.json' 2>/dev/null"
    stdin, stdout, stderr = ssh_jetson.exec_command(cmd_find)
    find_out = stdout.read().decode()
    print("[*] Databases/JSON files on Jetson:")
    print(find_out)
    
    # Check running processes on Jetson
    cmd_ps = "ps aux | grep -E 'python|rust|shadow|sophia' | grep -v grep"
    stdin, stdout, stderr = ssh_jetson.exec_command(cmd_ps)
    ps_out = stdout.read().decode()
    print("[*] Active relevant processes on Jetson:")
    print(ps_out if ps_out.strip() else "    (No active shadow/sophia daemon process currently running)")
    
    ssh_jetson.close()
    print("[+] Jetson Orin Nano SSH check completed.\n")
except Exception as e:
    print(f"[-] Jetson SSH Error: {e}\n")

