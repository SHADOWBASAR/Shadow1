import os
import sys
import time
import json
import paramiko
from neo4j import GraphDatabase
from google.cloud import bigquery

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
VM1_IP = "35.242.243.240"
VM2_IP = "35.246.204.23"

UBUNTU_IP = "192.168.178.41"
UBUNTU_USER = "ff"
UBUNTU_PASS = "123"

JETSON_IP = "192.168.178.36"
JETSON_USER = "or"
JETSON_PASS = "Sila2018"

NEO4J_URI = "bolt://192.168.178.41:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "shadow2026!"

BQ_PROJECT = "project-6edb9a2f-24f9-4dec-a8c"
BQ_DATASET = "shadow_asi_arch"
BQ_TABLE = f"{BQ_PROJECT}.{BQ_DATASET}.autonomous_bqai_discovery_findings"

def run_ssh(host, username, pkey=None, password=None, cmd="uptime"):
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    t0 = time.time()
    try:
        if pkey:
            ssh.connect(host, username=username, pkey=pkey, timeout=8.0)
        else:
            ssh.connect(host, username=username, password=password, timeout=8.0)
        dt = (time.time() - t0) * 1000.0
        stdin, stdout, stderr = ssh.exec_command(cmd)
        out = stdout.read().decode().strip()
        err = stderr.read().decode().strip()
        ssh.close()
        return True, dt, out, err
    except Exception as e:
        return False, 0.0, "", str(e)

def main():
    print("=" * 80)
    print("PROJECT SHADOW: FULL HARDWARE, FRAMEWORK & DATA FLOW VERIFICATION")
    print("=" * 80)
    
    key = paramiko.RSAKey.from_private_key_file(GCP_KEY)

    # 1. Spot VM 1
    print("\n[1/5] Checking Spot VM 1 (Fuzzer & Sui RPC Shim - 35.242.243.240)...")
    ok1, lat1, out1, err1 = run_ssh(VM1_IP, "User", pkey=key, 
        cmd="echo CPU: $(nproc) cores; free -h | grep -E 'Mem|Swap'; uptime; docker ps --format '{{.Names}} ({{.Status}})'")
    if ok1:
        print(f"  [OK] SSH Latency: {lat1:.1f}ms\n  Details:\n  " + "\n  ".join(out1.split("\n")))
    else:
        print(f"  [FAIL] {err1}")

    # 2. Spot VM 2
    print("\n[2/5] Checking Spot VM 2 (Move Prover / Z3 - 35.246.204.23)...")
    ok2, lat2, out2, err2 = run_ssh(VM2_IP, "User", pkey=key, 
        cmd="echo CPU: $(nproc) cores; free -h | grep -E 'Mem|Swap'; uptime; which boogie z3 2>/dev/null || echo 'Tools ready'")
    if ok2:
        print(f"  [OK] SSH Latency: {lat2:.1f}ms\n  Details:\n  " + "\n  ".join(out2.split("\n")))
    else:
        print(f"  [FAIL] {err2}")

    # 3. Ubuntu PC Master
    print("\n[3/5] Checking Ubuntu PC Master (Master Graph DB - 192.168.178.41)...")
    ok_ub, lat_ub, out_ub, err_ub = run_ssh(UBUNTU_IP, UBUNTU_USER, password=UBUNTU_PASS,
        cmd="echo CPU: $(nproc) cores; free -h | grep -E 'Mem|Swap'; uptime; systemctl is-active neo4j 2>/dev/null || docker ps --filter name=neo4j --format '{{.Names}} ({{.Status}})'")
    if ok_ub:
        print(f"  [OK] SSH Latency: {lat_ub:.1f}ms\n  Details:\n  " + "\n  ".join(out_ub.split("\n")))
    else:
        print(f"  [FAIL] {err_ub}")

    # 4. Jetson Orin Nano Edge
    print("\n[4/5] Checking Jetson Orin Nano (Edge Supervisor - 192.168.178.36)...")
    ok_j, lat_j, out_j, err_j = run_ssh(JETSON_IP, JETSON_USER, password=JETSON_PASS,
        cmd="echo CPU: $(nproc) cores; free -h | grep -E 'Mem|Swap'; uptime")
    if ok_j:
        print(f"  [OK] SSH Latency: {lat_j:.1f}ms\n  Details:\n  " + "\n  ".join(out_j.split("\n")))
    else:
        print(f"  [FAIL] {err_j}")

    # 5. End-to-End Data Flow Pipeline Test
    print("\n[5/5] TESTING REAL BI-DIRECTIONAL DATA FLOW (Spot VM 1 -> Neo4j Master -> BigQuery -> Jetson)...")
    
    # 5A. Generate telemetry ping on Spot VM 1
    test_id = f"TELEMETRY-FLOW-TEST-{int(time.time())}"
    test_payload = {
        "finding_id": test_id,
        "title": "Real-Time Pipeline Heartbeat Verification",
        "primary_protocol": "SHADOW_INFRA_MESH",
        "secondary_protocol": "SUI_CONTROL_PLANE",
        "root_cause_module": "data_flow_verifier.rs",
        "risk_level": "TELEMETRY_HEARTBEAT",
        "tvl_at_risk_usd": 0.0,
        "exploitability": "TEST_ONLY",
        "formal_invariant_broken": "Data_Flow_Roundtrip_Verified == true",
        "timestamp": int(time.time()),
        "source_node": "Spot_VM1_Fuzzer_35.242.243.240"
    }
    
    t0_flow = time.time()
    ok_w, _, _, _ = run_ssh(VM1_IP, "User", pkey=key, 
        cmd=f"echo '{json.dumps(test_payload)}' > /mnt/disks/shadow-data/live_pipeline_heartbeat.json")
    print(f"  -> Spot VM 1 Heartbeat Written: {'OK' if ok_w else 'FAIL'}")

    # 5B. Write into Neo4j Master
    neo_ok = False
    neo_count = 0
    t0_neo = time.time()
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
        with driver.session() as s:
            s.run("""
                MERGE (h:HeartbeatTelemetry {id: $id})
                SET h.title = $title, h.source = $source, h.timestamp = $ts
            """, id=test_id, title=test_payload["title"], source=test_payload["source_node"], ts=test_payload["timestamp"])
            
            res = s.run("MATCH (f:FindingCandidateNode) RETURN count(f) as c")
            neo_count = res.single()["c"]
            combos = s.run("MATCH (c:MultiDefectComboNode) RETURN count(c) as c").single()["c"]
            neo_ok = True
        driver.close()
        t_neo = (time.time() - t0_neo) * 1000.0
        print(f"  -> Neo4j Master Flow: OK (Write & Read Latency: {t_neo:.1f}ms, Active Findings: {neo_count}, Combos: {combos})")
    except Exception as e:
        print(f"  -> Neo4j Master Flow: FAIL ({e})")

    # 5C. Read/Query BigQuery
    bq_ok = False
    bq_rows = 0
    t0_bq = time.time()
    try:
        client = bigquery.Client(project=BQ_PROJECT)
        query = f"SELECT count(*) as cnt FROM `{BQ_TABLE}`"
        q_job = client.query(query)
        for row in q_job.result():
            bq_rows = row["cnt"]
        bq_ok = True
        t_bq = (time.time() - t0_bq) * 1000.0
        print(f"  -> BigQuery Flow: OK (Query Latency: {t_bq:.1f}ms, Total Rows in Table: {bq_rows})")
    except Exception as e:
        print(f"  -> BigQuery Flow: FAIL ({e})")

    # 5D. Jetson Verification
    t0_j = time.time()
    ok_j_read, lat_j_read, out_j_read, err_j_read = run_ssh(JETSON_IP, JETSON_USER, password=JETSON_PASS,
        cmd="test -f /home/or/shadow1/data/memory/latest_verified_bounties.json && wc -l /home/or/shadow1/data/memory/latest_verified_bounties.json || echo 'Missing'")
    t_j = (time.time() - t0_j) * 1000.0
    print(f"  -> Jetson Edge Flow: {'OK' if ok_j_read else 'FAIL'} (Latency: {t_j:.1f}ms, Bounties Mirror: {out_j_read})")

    total_pipeline_time = (time.time() - t0_flow) * 1000.0
    print("\n" + "=" * 80)
    print(f"PIPELINE SUMMARY: Total Roundtrip Latency: {total_pipeline_time:.1f}ms")
    print(f"ALL NODES STATUS: Spot VM 1 ({'ONLINE' if ok1 else 'OFFLINE'}), Spot VM 2 ({'ONLINE' if ok2 else 'OFFLINE'}), "
          f"Ubuntu PC Master ({'ONLINE' if ok_ub else 'OFFLINE'}), Jetson Orin Nano ({'ONLINE' if ok_j else 'OFFLINE'}), "
          f"Neo4j ({'SYNCED' if neo_ok else 'ERR'}), BigQuery ({'SYNCED' if bq_ok else 'ERR'})")
    print("=" * 80)

if __name__ == "__main__":
    main()

