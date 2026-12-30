#!/usr/bin/env python3
"""
Project SHADOW: Full 5-Node Cluster & Reverse SSH Tunnel Health Check
Verifies connectivity, latency, and database queryability across:
1. Ubuntu PC (192.168.178.41:7687 Neo4j, 22 SSH)
2. GCP Spot VM 1 (35.242.243.240:22 SSH, localhost:7687 tunnel to PC)
3. GCP Spot VM 2 (34.159.159.59:22 SSH, localhost:7687 tunnel to PC)
4. Jetson Orin Nano (192.168.178.36:22 SSH)
5. Local Windows Host (192.168.178.69)
"""

import sys
import time
import socket
import paramiko
from neo4j import GraphDatabase
import os

def _shadow_required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def test_tcp_port(host, port, timeout=3.0):
    start = time.time()
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        latency_ms = (time.time() - start) * 1000.0
        return True, latency_ms
    except Exception as e:
        return False, str(e)

def test_neo4j_direct(host="192.168.178.41", port=7687, password=_shadow_required_env('SHADOW_LAN_PASSWORD')):
    uri = f"bolt://{host}:{port}"
    try:
        driver = GraphDatabase.driver(uri, auth=("neo4j", password))
        with driver.session() as s:
            rec = s.run("MATCH (n) RETURN count(n) AS node_count").single()
            node_count = rec["node_count"]
            labels = s.run("CALL db.labels() YIELD label RETURN collect(label) AS labels").single()["labels"]
        driver.close()
        return True, node_count, labels
    except Exception as e:
        return False, str(e), []

def test_vm_via_ssh(vm_ip, gcp_key_path, name):
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        key = paramiko.RSAKey.from_private_key_file(gcp_key_path)
        ssh.connect(vm_ip, username="User", pkey=key, timeout=6.0)
        
        # Test tunnel to PC Neo4j
        stdin, stdout, stderr = ssh.exec_command("python3 -c \"import socket; s = socket.create_connection(('127.0.0.1', 7687), timeout=3); s.close(); print('TUNNEL_OK')\"")
        res = stdout.read().decode().strip()
        
        # Check frameworks
        stdin, stdout, stderr = ssh.exec_command("which sui sui-prover z3 cvc5 belobog 2>/dev/null")
        installed = stdout.read().decode().strip().split("\n")
        
        ssh.close()
        return True, res == "TUNNEL_OK", [x.split('/')[-1] for x in installed if x]
    except Exception as e:
        return False, False, str(e)

def test_ubuntu_pc_ssh(host="192.168.178.41", user="ff", password=_shadow_required_env('SHADOW_LAN_PASSWORD')):
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(host, username=user, password=password, timeout=5.0)
        stdin, stdout, stderr = ssh.exec_command("pgrep -f neo4j; pgrep -f ssh")
        pids = stdout.read().decode().strip().split("\n")
        ssh.close()
        return True, [p for p in pids if p]
    except Exception as e:
        return False, str(e)

def main():
    print("=" * 70)
    print("PROJECT SHADOW: 5-NODE HARDWARE TOPOLOGY & TUNNEL HEALTH VERIFIER")
    print("=" * 70)
    
    # 1. Direct Neo4j check on Ubuntu PC
    ok, count, labels = test_neo4j_direct()
    if ok:
        print(f"[OK] Ubuntu PC Neo4j (192.168.178.41:7687): {count} nodes, labels={labels}")
    else:
        print(f"[FAIL] Ubuntu PC Neo4j: {count}")
        
    # 2. Ubuntu PC SSH and processes
    ok_pc, pids = test_ubuntu_pc_ssh()
    print(f"[{'OK' if ok_pc else 'FAIL'}] Ubuntu PC SSH (ff@192.168.178.41): Active Neo4j/Tunnel PIDs = {pids}")

    # 3. GCP Spot VM 1
    gcp_key = "C:\\Users\\User\\.ssh\\google_compute_engine"
    ok1, tun1, tools1 = test_vm_via_ssh("35.242.243.240", gcp_key, "VM 1 (Heavy Fuzzer)")
    print(f"[{'OK' if ok1 else 'FAIL'}] GCP VM 1 (35.242.243.240): SSH={'OK' if ok1 else 'FAIL'}, Tunnel to PC Neo4j={'OK' if tun1 else 'FAIL'}, Binaries={tools1}")
    
    # 4. GCP Spot VM 2
    ok2, tun2, tools2 = test_vm_via_ssh("34.159.159.59", gcp_key, "VM 2 (Prover Cluster)")
    print(f"[{'OK' if ok2 else 'FAIL'}] GCP VM 2 (34.159.159.59): SSH={'OK' if ok2 else 'FAIL'}, Tunnel to PC Neo4j={'OK' if tun2 else 'FAIL'}, Binaries={tools2}")
    
    # Verify Belobog isolation axiom
    has_belobog_on_vm2 = any("belobog" in t for t in tools2)
    print(f"[{'OK' if not has_belobog_on_vm2 else 'VIOLATION'}] Axiom Check: Belobog is strictly excluded from VM 2: {not has_belobog_on_vm2}")

    # 5. Jetson Orin Nano
    ok_jetson, lat_jetson = test_tcp_port("192.168.178.36", 22)
    print(f"[{'OK' if ok_jetson else 'FAIL'}] Jetson Orin Nano (192.168.178.36:22): Latency={lat_jetson if ok_jetson else 'ERR'}")

    print("=" * 70)
    all_healthy = ok and ok_pc and ok1 and tun1 and ok2 and tun2 and (not has_belobog_on_vm2) and ok_jetson
    print(f"OVERALL CLUSTER STATUS: {'ALL 5 NODES HEALTHY & SYNCHRONIZED' if all_healthy else 'ATTENTION NEEDED'}")
    print("=" * 70)

if __name__ == "__main__":
    main()

