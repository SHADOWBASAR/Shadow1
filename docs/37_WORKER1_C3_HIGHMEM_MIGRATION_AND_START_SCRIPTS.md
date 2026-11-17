# 37-WORKER1-C3-HIGHMEM-MIGRATION: Kanonische Startskripte & 64 GB VM-Setup
**Project SHADOW — Sui Autonomous Bug Bounty Engine**  
**Datum:** 2026-10-31  
**Status:** **AKTIV (Worker 1 migriert auf stabile 64 GB Non-Spot VM)**  
**Hardware:** `c3-highmem-8` (8 vCPU, 64 GB RAM, 100 GB Hyperdisk SSD)  
**Zone:** `us-central1-c` | **Projekt:** `project-c3b3d2b0-8271-4b4d-839`  
**VM-Name:** `instance-20261031-113732` | **IP:** `34.58.47.181`  

---

## 1. Speicher & Festplatten-Konfiguration

Die neue VM wurde von 10 GB Boot-Speicher auf die dedizierte **100 GB Hyperdisk SSD** erweitert:
- **Gerät:** `/dev/nvme0n2` (100 GB Hyperdisk-Balanced)
- **Mountpoint:** `/mnt/disks/shadow-data`
- **Dateisystem:** `ext4`
- **Permanenter Eintrag (`/etc/fstab`):**
  ```bash
  UUID=2bbfacc0-3e3e-4f9a-a0fd-d6caeeba422b /mnt/disks/shadow-data ext4 discard,defaults,nofail 0 2
  ```

---

## 2. Kanonische Startskripte (Persistent Dokumentiert)

### A. Belobog Heavy Fuzzer (`/mnt/disks/shadow-data/start_heavy_tri.sh`)
```bash
#!/bin/bash
set -x

RUN_DIR="/mnt/disks/shadow-data/belobog_runs/heavy_multitarget"
LOG_FILE="/mnt/disks/shadow-data/logs/belobog_heavy_multitarget.log"

pkill -9 -f "belobog fuzz" || true
sleep 1

mkdir -p "$RUN_DIR"
date > "$LOG_FILE"

exec /usr/local/bin/belobog fuzz \
    --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
    --output "$RUN_DIR" \
    --rpc http://127.0.0.1:9000 \
    --debug-code-coverage 65536 \
    --debug-eval-metrics \
    --debug-eval-metrics-cycles 10 \
    --time-limit 86400 \
    source \
    --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_mock \
    --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_defensive_audit \
    --folder /mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/x_oracle \
    >> "$LOG_FILE" 2>&1
```

### B. Sui JSON-RPC Shim (`/etc/systemd/system/sui-rpc-shim.service`)
```ini
[Unit]
Description=Sui JSON-RPC Compatibility Shim on Port 9000
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /usr/local/bin/sui_rpc_shim.py
Restart=always
User=root

[Install]
WantedBy=multi-user.target
```

### C. Sui-Fork Daemon (`/etc/systemd/system/sui-fork.service`)
```ini
[Unit]
Description=Sui Fork Network on Port 9002 (Checkpoint 339738000)
After=network.target

[Service]
Type=simple
User=User
WorkingDirectory=/mnt/disks/shadow-data
ExecStart=/usr/local/bin/sui-fork start --checkpoint 339738000 --data-dir /mnt/disks/shadow-data/sui_fork_data --rpc-addr 127.0.0.1:9002
Restart=always
RestartSec=5
StandardOutput=append:/mnt/disks/shadow-data/logs/sui_fork.log
StandardError=append:/mnt/disks/shadow-data/logs/sui_fork.log

[Install]
WantedBy=multi-user.target
```

### D. Belobog Systemd Service (`/etc/systemd/system/belobog-fuzzer.service`)
```ini
[Unit]
Description=Project SHADOW Belobog Heavy Multi-Target DeFi Fuzzer
After=network.target sui-rpc-shim.service sui-fork.service
Wants=sui-rpc-shim.service

[Service]
Type=simple
User=User
WorkingDirectory=/mnt/disks/shadow-data
ExecStart=/mnt/disks/shadow-data/start_heavy_tri.sh
Restart=always
RestartSec=5
StandardOutput=append:/mnt/disks/shadow-data/logs/belobog_heavy_multitarget.log
StandardError=append:/mnt/disks/shadow-data/logs/belobog_heavy_multitarget.log
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
```



---

## 3. High-Capacity 4-Instanzen Fuzzing Cluster (`/mnt/disks/shadow-data/launch_high_capacity_cluster.sh`)

Das kanonische Produktionsskript für 4-fach paralleles Fuzzing (Onchain PTB + 3x Source Invarianten Multi-Seed):

```bash
#!/bin/bash
set -e

RUNS_DIR="/mnt/disks/shadow-data/belobog_runs"
LOGS_DIR="/mnt/disks/shadow-data/logs"
DATA_DIR="/mnt/disks/shadow-data/sui_fork_data"

mkdir -p "$RUNS_DIR/onchain_defi_ptb" "$RUNS_DIR/source_invariants_1" "$RUNS_DIR/source_invariants_2" "$RUNS_DIR/source_invariants_3" "$LOGS_DIR" "$DATA_DIR" "/mnt/disks/shadow-data/tmp"

# 1. sui-fork Daemon
if ! pgrep -f "sui-fork start" > /dev/null; then
    nohup /usr/local/bin/sui-fork start --checkpoint 339738000 --data-dir "$DATA_DIR" --rpc-addr 127.0.0.1:9002 > "$LOGS_DIR/sui_fork.log" 2>&1 &
    sleep 3
fi

# 2. Cleanup old instances
pkill -9 -f "belobog fuzz" 2>/dev/null || true
sleep 2

ATTACKER="0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb"
RPC_URL="http://127.0.0.1:9000"

# 3. Instance 1: On-Chain PTB Superposition
nohup /usr/local/bin/belobog fuzz --attacker "$ATTACKER" --output "$RUNS_DIR/onchain_defi_ptb" --rpc "$RPC_URL" --debug-code-coverage 65536 --debug-eval-metrics --debug-eval-metrics-cycles 10 --time-limit 86400 --seed 771122334455667788 onchain --ptb-objects --checkpoint 339738000 --address 0xee0041239b89564ce870a7dec5ddc5d114367ab94a1137e90aa0633cb76518e0 --address 0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf --address 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb --address 0x000000000000000000000000000000000000000000000000000000000000dee9 > "$LOGS_DIR/belobog_onchain_ptb.log" 2>&1 &
PID_ONCHAIN=$!

# 4. Instance 2: Source Invariant Fuzzer (Seed 1)
nohup /usr/local/bin/belobog fuzz --attacker "$ATTACKER" --output "$RUNS_DIR/source_invariants_1" --rpc "$RPC_URL" --debug-code-coverage 65536 --debug-eval-metrics --debug-eval-metrics-cycles 10 --time-limit 86400 --seed 5111012836229849256 source --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_mock --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_defensive_audit --folder /mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/x_oracle > "$LOGS_DIR/belobog_source_1.log" 2>&1 &
PID_SRC1=$!

# 5. Instance 3: Source Invariant Fuzzer (Seed 2)
nohup /usr/local/bin/belobog fuzz --attacker "$ATTACKER" --output "$RUNS_DIR/source_invariants_2" --rpc "$RPC_URL" --debug-code-coverage 65536 --debug-eval-metrics --debug-eval-metrics-cycles 10 --time-limit 86400 --seed 9876543210123456789 source --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_mock --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_defensive_audit --folder /mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/x_oracle > "$LOGS_DIR/belobog_source_2.log" 2>&1 &
PID_SRC2=$!

# 6. Instance 4: Source Invariant Fuzzer (Seed 3)
nohup /usr/local/bin/belobog fuzz --attacker "$ATTACKER" --output "$RUNS_DIR/source_invariants_3" --rpc "$RPC_URL" --debug-code-coverage 65536 --debug-eval-metrics --debug-eval-metrics-cycles 10 --time-limit 86400 --seed 1337420690071122334 source --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_mock --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_defensive_audit --folder /mnt/disks/shadow-data/Shadow1/external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/x_oracle > "$LOGS_DIR/belobog_source_3.log" 2>&1 &
PID_SRC3=$!

wait $PID_ONCHAIN $PID_SRC1 $PID_SRC2 $PID_SRC3
```
