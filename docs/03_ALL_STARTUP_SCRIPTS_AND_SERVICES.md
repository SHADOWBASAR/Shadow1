# 03: ALL STARTUP SCRIPTS, DAEMONS & SERVICES

**Project SHADOW — Vollständige Startskripte, Dämonen-Konfigurationen & Systemd-Units**  
**Stand:** 05.11.2026

---

## 🧭 EINLEITUNG (ZWECK, KONTEXT & ZUSAMMENFASSUNG)

Dieses Dokument enthält die vollständigen Produktiv-Startskripte, Systemd-Service-Units und Hintergrund-Daemons (`sui_rpc_shim`, `sui-fork-real`, `real_dual_solver_smt_racer.py`, `movy_dual_solver_sync_orchestrator.py`, `treetracer_belobog_bridge.py`, 5x Belobog, 8x Movy).
Verknüpft mit der Master-Synthese in [`00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/`](./00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) und [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md).

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `view_file` (StartLine/EndLine) in das gesuchte Kapitel:
>
> - **1. Systemd-Dienst: `sui-rpc-shim.service`** (Zeilen 39–42)
>   - **Unit-Datei: `/etc/systemd/system/sui-rpc-shim.service`** (Zeilen 43–59)
>   - **Befehle zur Dienstverwaltung:** (Zeilen 60–69)
> - **2. Start der beiden `sui-fork-real` Instanzen (:9002 & :9005)** (Zeilen 70–71)
>   - **Port 9002: Gold Multi-Protocol Checkpoint 339738000 (Eingefrorener Stand vor Fixes)** (Zeilen 72–80)
>   - **Port 9005: Dynamic Live Checkpoint 341905794 (Neuester Mainnet-Stand für V1->V2 Diffing)** (Zeilen 81–91)
> - **3. Dual-Solver SMT-Racer (`real_dual_solver_smt_racer.py`)** (Zeilen 92–95)
>   - **Startbefehl:** (Zeilen 96–101)
>   - **Kern-Architektur des Racers:** (Zeilen 102–109)
> - **4. Autonomer 60s Synchronisations-Dämon (`movy_dual_solver_sync_orchestrator.py`)** (Zeilen 110–113)
>   - **Startbefehl:** (Zeilen 114–121)
> - **5. TreeTracer to Belobog Bridge (`treetracer_belobog_bridge.py`)** (Zeilen 122–125)
>   - **Startbefehl:** (Zeilen 126–134)
> - **6. Belobog Start-Skripte (5 Produktive Instanzen)** (Zeilen 135–136)
>   - **Master-Startskript: `/tmp/fix_and_launch_all_5.py`** (Zeilen 137–257)
> - **7. Movy Start-Skript (Die 8 Produktiven Instanzen)** (Zeilen 258–334)
> - **8. Start des nativen Rust-Controllers (`shadow-rust-controller`)** (Zeilen 335–341)

---

## 1. Systemd-Dienst: `sui-rpc-shim.service`

Der RPC-Shim fängt alle lokalen JSON-RPC Anfragen auf Port 9000 und 9001 ab und injiziert konsistente Bytecode v6-Systempakete (`0x1` 22 Module, `0x2` 67 Module mit `url`, `0x3` 11 Module), um Deserialisierungsfehler (`MISSING_DEPENDENCY`) zu verhindern.

### Unit-Datei: `/etc/systemd/system/sui-rpc-shim.service`
```ini
[Unit]
Description=Sui RPC Shim
After=network.target

[Service]
Type=simple
User=root
ExecStart=/usr/bin/python3 -u /mnt/disks/shadow-data/bin/sui_rpc_shim.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

### Befehle zur Dienstverwaltung:
```bash
sudo systemctl daemon-reload
sudo systemctl enable sui-rpc-shim.service
sudo systemctl start sui-rpc-shim.service
sudo systemctl status sui-rpc-shim.service
```

---

## 2. Start der beiden `sui-fork-real` Instanzen (:9002 & :9005)

### Port 9002: Gold Multi-Protocol Checkpoint 339738000 (Eingefrorener Stand vor Fixes)
```bash
nohup /usr/local/bin/sui-fork-real start \
  --checkpoint 339738000 \
  --data-dir /mnt/disks/shadow-data/sui_fork_data \
  --rpc-addr 127.0.0.1:9002 \
  > /mnt/disks/shadow-data/logs/sui_fork_9002.log 2>&1 &
```

### Port 9005: Dynamic Live Checkpoint 341905794 (Neuester Mainnet-Stand für V1->V2 Diffing)
```bash
nohup /usr/local/bin/sui-fork-real start \
  --checkpoint 341905794 \
  --data-dir /mnt/disks/shadow-data/sui_mainnet_latest_fork \
  --rpc-addr 127.0.0.1:9005 \
  > /mnt/disks/shadow-data/logs/sui_fork_9005.log 2>&1 &
```

---

## 3. Dual-Solver SMT-Racer (`real_dual_solver_smt_racer.py`)

Löst kontinuierlich 256-Bit `QF_BV` SMT2-Formeln aus `/mnt/disks/shadow-data/movy_runs/smt_queue/` durch paralleles Racing zwischen `cvc5 1.4.2` und `Z3 4.11.2`.

### Startbefehl:
```bash
nohup python3 /mnt/disks/shadow-data/real_dual_solver_smt_racer.py \
  > /mnt/disks/shadow-data/real_dual_solver_racer.out 2>&1 &
```

### Kern-Architektur des Racers:
- **Solver 1:** `/mnt/disks/shadow-data/bin/cvc5 --lang=smt2 --tlimit=5000`
- **Solver 2:** `/mnt/disks/shadow-data/bin/z3 -smt2 -T 5`
- **Timeout:** 5.000 ms pro Formel.
- **Konsens-Ergebnis:** Bei `SAT` wird das Modell sofort nach `/dev/shm/shadow_ipc/movy_seed_witness_<id>.json` geschrieben und direkt in die Fuzzer-Queues rückinjiziert!

---

## 4. Autonomer 60s Synchronisations-Dämon (`movy_dual_solver_sync_orchestrator.py`)

Überwacht alle 8 Movy-Instanzen, konsolidiert neue Crashes/Objectives append-only in `all_preserved_pocs_and_validated_findings.json` (23,7 MB) und spiegelt CPG-Kanten nach Neo4j und Kùzu.

### Startbefehl:
```bash
nohup python3 /mnt/disks/shadow-data/movy_dual_solver_sync_orchestrator.py --daemon \
  > /mnt/disks/shadow-data/logs/movy_sync_orchestrator.log 2>&1 &
```

---

## 5. TreeTracer to Belobog Bridge (`treetracer_belobog_bridge.py`)

Liest alle 15 Sekunden die 64-KiB LCOV-Bitmaps und Trace-Maps aus Movy und transferiert interessante Branch-Transitionen in die Queue-Verzeichnisse von Belobog.

### Startbefehl:
```bash
nohup /usr/bin/python3 /mnt/disks/shadow-data/Shadow1/scripts/treetracer_belobog_bridge.py \
  --daemon --interval 15 \
  > /mnt/disks/shadow-data/bridge.log 2>&1 &
```

---

## 6. Belobog Start-Skripte (5 Produktive Instanzen)

### Master-Startskript: `/tmp/fix_and_launch_all_5.py`
```python
import os
import glob
import json
import time
import shutil
import subprocess
import urllib.request
import urllib.error

def run_cmd(cmd):
    print(f"[CMD] {cmd}")
    res = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    return res

def main():
    # 1. Sicherstellen, dass RPC Shim aktiv ist
    run_cmd("sudo systemctl restart sui-rpc-shim.service")
    time.sleep(2)

    # 2. Ports 9002 und 9005 verifizieren (HTTP 404 Header-Handling)
    for port, label in [(9002, "Gold Baseline 339738000"), (9005, "Dynamic Live 341905794+")]:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}", data=b'{"jsonrpc":"2.0","id":1,"method":"sui_getChainIdentifier","params":[]}', headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(req, timeout=3) as resp:
                pass
        except urllib.error.HTTPError as e:
            print(f"Port {port} ({label}) verified via headers: checkpoint={e.headers.get('x-sui-checkpoint-height')}")

    # 3. Belobog Instanzen definieren
    cmds = {
        "source_cetus_clmm": (
            "nohup /usr/local/bin/belobog fuzz "
            "--attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb "
            "--output /mnt/disks/shadow-data/belobog_runs/source_cetus_clmm "
            "--cache-db /mnt/disks/shadow-data/belobog_cache_src1 "
            "--rpc http://127.0.0.1:9000 "
            "--debug-code-coverage 131072 "
            "--debug-eval-metrics --debug-eval-metrics-cycles 10 "
            "--time-limit 86400 --seed 5111012836229849256 "
            "source --folder /mnt/disks/shadow-data/move_targets/cetus_clmm "
            "> /mnt/disks/shadow-data/belobog_runs/source_cetus_clmm/fuzz_stdout.log 2>&1 &"
        ),
        "onchain_defi_ptb": (
            "nohup /usr/local/bin/belobog fuzz "
            "--attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb "
            "--output /mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb "
            "--cache-db /dev/shm/belobog_cache_onchain_v2 "
            "--rpc http://127.0.0.1:9000 "
            "--debug-code-coverage 131072 "
            "--debug-eval-metrics --debug-eval-metrics-cycles 10 "
            "--time-limit 86400 --seed 771122334455667788 "
            "onchain "
            "-a 0xee0041239b89564ce870a7dec5ddc5d114367ab94a1137e90aa0633cb76518e0 "
            "-a 0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf "
            "-a 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb "
            "-a 0x000000000000000000000000000000000000000000000000000000000000dee9 "
            "-p -c 339738000 -s 0x2::sui::SUI "
            "> /mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb/fuzz_stdout.log 2>&1 &"
        ),
        "heavy_multitarget": (
            "nohup /usr/local/bin/belobog fuzz "
            "--attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb "
            "--output /mnt/disks/shadow-data/belobog_runs/heavy_multitarget "
            "--cache-db /dev/shm/belobog_cache_src1 "
            "--rpc http://127.0.0.1:9000 "
            "--debug-code-coverage 131072 "
            "--debug-eval-metrics --debug-eval-metrics-cycles 10 "
            "--time-limit 86400 --seed 10252189615267424877 "
            "source "
            "--folder /mnt/disks/shadow-data/belobog_targets/cetus_clmm "
            "--folder /mnt/disks/shadow-data/belobog_targets/navi_prime_defensive_audit "
            "--folder /mnt/disks/shadow-data/belobog_targets/suilend_defensive_audit "
            "--folder /mnt/disks/shadow-data/belobog_targets/x_oracle "
            "> /mnt/disks/shadow-data/belobog_runs/heavy_multitarget/fuzz_stdout.log 2>&1 &"
        ),
        "source_navi": (
            "nohup /usr/local/bin/belobog fuzz "
            "--attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb "
            "--output /mnt/disks/shadow-data/belobog_runs/source_navi "
            "--cache-db /mnt/disks/shadow-data/belobog_cache_src3 "
            "--rpc http://127.0.0.1:9000 "
            "--debug-code-coverage 131072 "
            "--debug-eval-metrics --debug-eval-metrics-cycles 10 "
            "--time-limit 86400 --seed 1337420690071122334 "
            "source --folder /mnt/disks/shadow-data/move_targets/navi_prime_defensive_audit "
            "> /mnt/disks/shadow-data/belobog_runs/source_navi/fuzz_stdout.log 2>&1 &"
        ),
        "real_suilend": (
            "nohup /usr/local/bin/belobog fuzz "
            "--attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb "
            "--output /mnt/disks/shadow-data/belobog_runs/real_suilend "
            "--cache-db /mnt/disks/shadow-data/belobog_cache_src2 "
            "--rpc http://127.0.0.1:9000 "
            "--debug-code-coverage 131072 "
            "--debug-eval-metrics --debug-eval-metrics-cycles 10 "
            "--time-limit 86400 --seed 9876543210123456789 "
            "source "
            "--folder /mnt/disks/shadow-data/belobog_targets/suilend_defensive_audit "
            "--folder /mnt/disks/shadow-data/belobog_targets/x_oracle "
            "> /mnt/disks/shadow-data/belobog_runs/real_suilend/fuzz_stdout.log 2>&1 &"
        ),
    }

    # Nur nicht-laufende Instanzen starten!
    ps_out = run_cmd("ps aux | grep '/usr/local/bin/belobog fuzz' | grep -v grep").stdout
    for name, cmd in cmds.items():
        if name not in ps_out:
            os.makedirs(f"/mnt/disks/shadow-data/belobog_runs/{name}", exist_ok=True)
            print(f"Launching {name}...")
            subprocess.Popen(cmd, shell=True)
        else:
            print(f"Preserving running instance: {name}")

if __name__ == "__main__":
    main()
```

---

## 7. Movy Start-Skript (Die 8 Produktiven Instanzen)

```bash
#!/usr/bin/env bash
# launch_all_8_movy_instances.sh

set -e

# 1. Cetus CLMM
nohup /usr/local/bin/movy sui fuzz \
  --onchains 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  -o /mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_cetus.log 2>&1 &

# 2. x_oracle
nohup /usr/local/bin/movy sui fuzz \
  -l /mnt/disks/shadow-data/movy_targets/x_oracle \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  -o /mnt/disks/shadow-data/movy_runs/x_oracle/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_xoracle.log 2>&1 &

# 3. NAVI Prime
nohup /usr/local/bin/movy sui fuzz \
  -l /mnt/disks/shadow-data/movy_targets/navi_prime_defensive_audit \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  -o /mnt/disks/shadow-data/movy_runs/navi_prime/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_navi.log 2>&1 &

# 4. Scallop Protocol
nohup /usr/local/bin/movy sui fuzz \
  -l /mnt/disks/shadow-data/movy_targets/scallop_protocol \
  --deploy-at ScallopProtocol:0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  --install-dir /tmp/movy_build_scallop \
  -o /mnt/disks/shadow-data/movy_runs/scallop_protocol/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_scallop.log 2>&1 &

# 5. Triplet 2 (Scallop x Suilend x x_oracle)
nohup /usr/local/bin/movy sui fuzz \
  -l /mnt/disks/shadow-data/movy_targets/scallop_protocol \
  -l /mnt/disks/shadow-data/movy_targets/suilend_defensive_audit \
  -l /mnt/disks/shadow-data/movy_targets/x_oracle \
  --deploy-at ScallopProtocol:0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  --install-dir /tmp/movy_build_triplet2 \
  -o /mnt/disks/shadow-data/movy_runs/triplet2_scallop_suilend_xoracle/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_triplet2.log 2>&1 &

# 6. Suilend
nohup /usr/local/bin/movy sui fuzz \
  -l /mnt/disks/shadow-data/movy_targets/suilend_defensive_audit \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  --install-dir /tmp/movy_build_suilend \
  -o /mnt/disks/shadow-data/movy_runs/suilend/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_suilend.log 2>&1 &

# 7. DeepBook v3
nohup /usr/local/bin/movy sui fuzz \
  --onchains 0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809 \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  -o /mnt/disks/shadow-data/movy_runs/deepbook/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_deepbook.log 2>&1 &

# 8. Triplet 1 (Cetus x NAVI x DeepBook)
nohup /usr/local/bin/movy sui fuzz \
  --onchains 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb,0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809 \
  -l /mnt/disks/shadow-data/movy_targets/navi_prime_defensive_audit \
  --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f \
  -o /mnt/disks/shadow-data/movy_runs/triplet1_cetus_navi_deepbook/output_latest --time-limit 86400 \
  > /mnt/disks/shadow-data/logs/movy_triplet1.log 2>&1 &

echo "All 8 Movy instances successfully launched!"
```

---

## 8. Start des nativen Rust-Controllers (`shadow-rust-controller`)

```bash
nohup /usr/local/bin/shadow-rust-controller daemon \
  > /mnt/disks/shadow-data/shadow-rust-controller.log 2>&1 &
```

