#!/usr/bin/env bash
echo "=== 1. DIAGNOSTICS FROM UBUNTU PC (192.168.178.41) ==="
hostname
uname -a
free -h

echo "=== 2. NETWORK CONNECTIVITY TO LOCAL WINDOWS PC (192.168.178.69) ==="
python3 - << 'EOF'
import socket
for target, port, name in [
    ("192.168.178.69", 7687, "Neo4j Bolt (:7687) on Windows PC"),
    ("192.168.178.69", 7474, "Neo4j HTTP (:7474) on Windows PC"),
    ("192.168.178.36", 22,   "Jetson Orin Nano SSH (:22)"),
    ("8.8.8.8",        53,   "Internet DNS (Google)")
]:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(2.0)
    res = s.connect_ex((target, port))
    status = "REACHABLE (OPEN)" if res == 0 else f"UNREACHABLE (code {res})"
    print(f"  -> {name} [{target}:{port}]: {status}")
    s.close()
EOF

echo "=== 3. PYTHON ENVIRONMENT & GRAPH CAPABILITIES ==="
python3 --version
python3 -c "
for pkg in ['neo4j', 'kuzu', 'sqlite3', 'requests']:
    try:
        __import__(pkg)
        print(f'  -> {pkg}: INSTALLED')
    except ImportError:
        print(f'  -> {pkg}: NOT INSTALLED')
"

