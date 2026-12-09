#!/usr/bin/env python3
"""
Full Verification & Health Check of All VMs, Frameworks, Hardware (RAM/CPU), and Data Flow Pipelines.
Project SHADOW — Autonomous Bug Bounty & Verification Engine
"""
import subprocess
import json
import os
import sys
import paramiko
from neo4j import GraphDatabase
from google.cloud import bigquery

GCP_KEY = r"C:\Users\User\.ssh\google_compute_engine"
VM1_IP = "35.242.243.240"
VM2_IP = "35.246.204.23"
JETSON_IP = "192.168.178.36"
JETSON_USER = "or"
JETSON_PASS = "Sila2018"
UBUNTU_IP = "192.168.178.41"
UBUNTU_USER = "ff"
UBUNTU_PASS = "123"
NEO4J_URI = "bolt://192.168.178.41:7687"
NEO4J_AUTH = ("neo4j", "shadow2026!")

def check_ssh_node(ip, user, auth_val, name, is_key=True):
    print(f"\n==========================================")
    print(f"[*] CHECKING NODE: {name} ({ip})")
    print(f"==========================================")
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        if is_key:
            key = paramiko.RSAKey.from_private_key_file(auth_val)
            ssh.connect(ip, username=user, pkey=key, timeout=8.0)
        else:
            ssh.connect(ip, username=user, password=auth_val, timeout=8.0)
        
        # 1. RAM & Uptime & CPU
        stdin, stdout, stderr = ssh.exec_command("free -h && uptime && lscpu | grep -E 'Model name|CPU\\(s\\):'")
        sys_info = stdout.read().decode().strip()
        print(f"--- CPU / RAM / UPTIME ---")
        print(sys_info)
        
        # 2. Check active framework processes
        stdin, stdout, stderr = ssh.exec_command("ps aux | grep -E 'belobog|sui|movy|cargo|rustc|z3|boogie|neo4j' | grep -v grep | head -n 15")
        procs = stdout.read().decode().strip()
        print(f"--- FRAMEWORK PROCESSES ---")
        print(procs if procs else "No heavy framework processes currently active (idle state).")
        
        ssh.close()
        return True
    except Exception as e:
        print(f"[!] Connection to {name} failed: {e}")
        return False

def check_neo4j():
    print(f"\n==========================================")
    print(f"[*] CHECKING NEO4J GRAPH MASTER ({NEO4J_URI})")
    print(f"==========================================")
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
        with driver.session() as session:
            r = session.run("MATCH (n) RETURN count(n) AS total_nodes")
            total = r.single()["total_nodes"]
            r2 = session.run("MATCH (f:Finding) RETURN count(f) AS findings")
            findings = r2.single()["findings"]
            r3 = session.run("MATCH (f:Finding) RETURN sum(coalesce(f.tvl_usd, 0.0)) AS total_tvl")
            tvl = r3.single()["total_tvl"]
            print(f"[+] Neo4j Master Status: ONLINE & HEALTHY")
            print(f"    Total Nodes: {total}")
            print(f"    Verified Findings: {findings}")
            print(f"    Total TVL Risk: ${tvl:,.2f} USD")
        driver.close()
        return True
    except Exception as e:
        print(f"[!] Neo4j check failed: {e}")
        return False

def check_bigquery():
    print(f"\n==========================================")
    print(f"[*] CHECKING GOOGLE CLOUD BIGQUERY (project-6edb9a2f-24f9-4dec-a8c)")
    print(f"==========================================")
    try:
        client = bigquery.Client(project="project-6edb9a2f-24f9-4dec-a8c")
        query = "SELECT count(*) as cnt FROM `project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch.autonomous_bqai_discovery_findings`"
        query_job = client.query(query)
        res = list(query_job.result())
        cnt = res[0]["cnt"]
        print(f"[+] BigQuery Status: ONLINE & HEALTHY")
        print(f"    Rows in autonomous_bqai_discovery_findings: {cnt}")
        return True
    except Exception as e:
        print(f"[!] BigQuery check failed: {e}")
        return False

def main():
    print("==================================================")
    print("SHADOW CLUSTER: HARDWARE & FRAMEWORK HEALTH AUDIT")
    print("==================================================")
    
    # Check VM 1 (Fuzzing)
    check_ssh_node(VM1_IP, "User", GCP_KEY, "GCP Spot VM 1 (Belobog / Fuzzing)", is_key=True)
    
    # Check VM 2 (Prover)
    check_ssh_node(VM2_IP, "User", GCP_KEY, "GCP Spot VM 2 (Move Prover / Z3)", is_key=True)
    
    # Check Ubuntu PC
    check_ssh_node(UBUNTU_IP, UBUNTU_USER, UBUNTU_PASS, "Ubuntu PC (Master Neo4j Host)", is_key=False)

    # Check Jetson Orin Nano
    check_ssh_node(JETSON_IP, JETSON_USER, JETSON_PASS, "Physical Jetson Orin Nano Edge Node", is_key=False)
    
    # Check Graph DBs
    check_neo4j()
    check_bigquery()

if __name__ == "__main__":
    main()
