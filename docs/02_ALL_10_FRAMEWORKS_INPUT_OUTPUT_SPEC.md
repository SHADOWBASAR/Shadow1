# 02: ALL 10 FRAMEWORKS INPUT / OUTPUT SPECIFICATION

**Project SHADOW — Vollständige I/O-, CLI- und Pfad-Spezifikation aller 10 Frameworks**  
**Stand:** 05.11.2026

---

## 🧭 EINLEITUNG (ZWECK, KONTEXT & ZUSAMMENFASSUNG)

Dieses Dokument definiert die verbindliche Ein-/Ausgabe-Spezifikation, Binärpfade, CLI-Flags, Seed-Verzeichnisse und Prozess-Topologie aller 10 Verifikations-Frameworks (inklusive der 8 Movy- und 5 Belobog-Instanzen) auf der 96-GB-Master-VM.
Verknüpft mit der Master-Synthese in [`00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/`](./00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) und [`Shadow1/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md).

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `view_file` (StartLine/EndLine) in das gesuchte Kapitel:
>
> - **Übersicht der 10 Frameworks** (Zeilen 35–51)
> - **Framework 1: Belobog (`/usr/local/bin/belobog`)** (Zeilen 52–64)
>   - **Exakte CLI-Aufrufe (Produktiv):** (Zeilen 65–113)
> - **Framework 2: Movy v0.0.4 (`/usr/local/bin/movy`)** (Zeilen 114–118)
>   - **Exakte CLI-Aufrufe (Die 8 Produktiv-Instanzen):** (Zeilen 119–158)
> - **Framework 3: Asymptotic Sui-Prover & Boogie** (Zeilen 159–170)
> - **Framework 4: Certora CVLM** (Zeilen 171–178)
> - **Framework 5: Dual-Solver Racer (`cvc5 1.4.2` + `Z3 4.11.2`)** (Zeilen 179–194)
> - **Framework 6: Revela Bytecode-Decompiler (`/usr/local/bin/revela`)** (Zeilen 195–203)
> - **Framework 7: Skry Datalog & MoveScanner** (Zeilen 204–212)
> - **Framework 8: Knowdit (movy-analysis)** (Zeilen 213–220)
> - **Framework 9: PARALLAX & `sui-fork-real` (:9002 & :9005)** (Zeilen 221–233)
> - **Framework 10: `shadow-rust-controller` (`/usr/local/bin/shadow-rust-controller`)** (Zeilen 234–239)

---

## Übersicht der 10 Frameworks

```
[F1]  Belobog (sota-fullspeed + 7 Crates)     ──► Concolic MoveVM Bytecode Fuzzer
[F2]  Movy v0.0.4 (BitsLabSec Custom L0-L9)   ──► In-Memory Cartesian Engine & TreeTracer
[F3]  Asymptotic Sui-Prover 1.5.3 + Boogie   ──► Formale Spezifikations-Verifikation
[F4]  Certora CVLM Spec Rules                 ──► Erhaltungssatz- & Invarianten-Prüfer
[F5]  Dual-Solver Racer (cvc5 1.4.2 + Z3)     ──► 256-Bit QF_BV SMT Solver Racing
[F6]  Revela Decompiler (sui-revela)          ──► Stackless-CFG & Semantisches Diffing (V1->V2)
[F7]  Skry Datalog & MoveScanner              ──► Capability Taint-Analyse & Call-Graph
[F8]  Knowdit (movy-analysis SQLite)          ──► Statischer CPG & Typ-Graph Extraktor
[F9]  PARALLAX / sui-fork-real (:9002/:9005)  ──► Reales Mainnet-Ledger Replay & Netto-Extraktion
[F10] shadow-rust-controller                  ──► Zero-Copy IPC & Gesamt-Orchestrator
```

---

## Framework 1: Belobog (`/usr/local/bin/belobog`)

- **Rolle:** Concolic Execution Engine für MoveVM-Bytecode mit Multi-Step PTB Mutationen, Dynamic Field Table Harvester und Flash-Loan Wrapper.
- **Binärpfad:** `/usr/local/bin/belobog` (Größe: 103 MB, kompiliert aus `upstream_frameworks/belobog/`).
- **Verwendete Crates (unsere 7 Spezial-Erweiterungen):**
  1. `object_sampler.rs`: DOF/Table Harvester
  2. `flash.rs`: DeepBook v3 & Cetus Flash-Loan Wrapper + 10 DeFi-Oracles (ohne `-n`)
  3. `sequence.rs`: Multi-Step PTB Mutator mit Result-Forwarding
  4. `solver.rs`: 16 GB Z3 Arena Bounds
  5. `concolic.rs`: Strikte 256-Bit `QF_BV` Shift-Masken
  6. `meta.rs`: Systempaket-Sync (Bytecode v6) & Hot-Potato-Matrix
  7. `metrics.rs`: Atomarer Dual-Flush (`eval.json` + `eval.jsonl`) ohne Bytecode-Bloat.

### Exakte CLI-Aufrufe (Produktiv):

#### Instanz 1: `source_cetus_clmm` (PID 1838832, 97 % CPU)
```bash
/usr/local/bin/belobog fuzz \
  --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
  --output /mnt/disks/shadow-data/belobog_runs/source_cetus_clmm \
  --cache-db /mnt/disks/shadow-data/belobog_cache_src1 \
  --rpc http://127.0.0.1:9000 \
  --debug-code-coverage 131072 \
  --debug-eval-metrics --debug-eval-metrics-cycles 10 \
  --time-limit 86400 \
  --seed 5111012836229849256 \
  source \
  --folder /mnt/disks/shadow-data/move_targets/cetus_clmm
```

#### Instanz 2: `onchain_defi_ptb` (PID 3639731, 93 % CPU, 77.310 Seeds)
```bash
/usr/local/bin/belobog fuzz \
  --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
  --output /mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb \
  --cache-db /dev/shm/belobog_cache_onchain_v2 \
  --rpc http://127.0.0.1:9000 \
  --debug-code-coverage 131072 \
  --debug-eval-metrics --debug-eval-metrics-cycles 10 \
  --time-limit 86400 \
  --seed 771122334455667788 \
  onchain \
  -a 0xee0041239b89564ce870a7dec5ddc5d114367ab94a1137e90aa0633cb76518e0 \
  -a 0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf \
  -a 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb \
  -a 0x000000000000000000000000000000000000000000000000000000000000dee9 \
  -p -c 339738000 -s 0x2::sui::SUI
```

- **Eingaben:**
  - Move-Bytecode-Pakete in `/mnt/disks/shadow-data/move_targets/` (ohne Mocks!)
  - Systempakete `0x1`, `0x2`, `0x3` in Bytecode v6 aus `/mnt/disks/shadow-data/upstream_frameworks/movy/crates/movy-sui-stds/`
  - RPC-Zustand über `http://127.0.0.1:9000`
- **Ausgaben:**
  - `/mnt/disks/shadow-data/belobog_runs/<target>/queue/` (Queue-Seeds, z. B. 50.612 Seeds in `heavy_multitarget`)
  - `/mnt/disks/shadow-data/belobog_runs/<target>/crashes/` (JSON-Artefakte verletzter Pfadbedingungen)
  - `/mnt/disks/shadow-data/belobog_runs/<target>/eval.json` (Aktueller Schnappschuss)
  - `/mnt/disks/shadow-data/belobog_runs/<target>/eval.jsonl` (Append-only Zyklus-Historie über 38 Mrd. Instruktionen)
  - `/mnt/disks/shadow-data/belobog_runs/<target>/meta.json` (Hypergraph $G_T = (V_{\text{types}}, E_{\text{funcs}})$)

---

## Framework 2: Movy v0.0.4 (`/usr/local/bin/movy`)

- **Rolle:** Primäre Offline Cartesian Engine mit `revm`-inspirierter In-Memory-Datenbank (`vm.store`, `vm.deal`, `vm.prank`), `TreeTracer` Opcode-Tracing (64-KiB LCOV Shared-Memory Bitmap `TraceMap<HitCount>`), native Move-Orakel (`movy_pre_*`, `movy_post_*`) und vendored Z3 im Hot Path.
- **Binärpfad:** `/usr/local/bin/movy` (Custom L0–L9 Build aus `upstream_frameworks/movy/`).

### Exakte CLI-Aufrufe (Die 8 Produktiv-Instanzen):

```bash
# 1. Cetus CLMM (PID 3201569)
/usr/local/bin/movy sui fuzz --onchains 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f -o /mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest --time-limit 86400

# 2. x_oracle (PID 4052985)
/usr/local/bin/movy sui fuzz -l /mnt/disks/shadow-data/movy_targets/x_oracle --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f -o /mnt/disks/shadow-data/movy_runs/x_oracle/output_latest --time-limit 86400

# 3. NAVI Prime (PID 3201570)
/usr/local/bin/movy sui fuzz -l /mnt/disks/shadow-data/movy_targets/navi_prime_defensive_audit --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f -o /mnt/disks/shadow-data/movy_runs/navi_prime/output_latest --time-limit 86400

# 4. Scallop Protocol (PID 1130684)
/usr/local/bin/movy sui fuzz -l /mnt/disks/shadow-data/movy_targets/scallop_protocol --deploy-at ScallopProtocol:0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f --install-dir /tmp/movy_build_scallop -o /mnt/disks/shadow-data/movy_runs/scallop_protocol/output_latest --time-limit 86400

# 5. Triplet 2 (Scallop x Suilend x x_oracle) (PID 1130685)
/usr/local/bin/movy sui fuzz -l /mnt/disks/shadow-data/movy_targets/scallop_protocol -l /mnt/disks/shadow-data/movy_targets/suilend_defensive_audit -l /mnt/disks/shadow-data/movy_targets/x_oracle --deploy-at ScallopProtocol:0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f --install-dir /tmp/movy_build_triplet2 -o /mnt/disks/shadow-data/movy_runs/triplet2_scallop_suilend_xoracle/output_latest --time-limit 86400

# 6. Suilend (PID 1130708)
/usr/local/bin/movy sui fuzz -l /mnt/disks/shadow-data/movy_targets/suilend_defensive_audit --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f --install-dir /tmp/movy_build_suilend -o /mnt/disks/shadow-data/movy_runs/suilend/output_latest --time-limit 86400

# 7. DeepBook v3 (PID 4089663)
/usr/local/bin/movy sui fuzz --onchains 0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809 --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f -o /mnt/disks/shadow-data/movy_runs/deepbook/output_latest --time-limit 86400

# 8. Triplet 1 (Cetus x NAVI x DeepBook) (PID 216557)
/usr/local/bin/movy sui fuzz --onchains 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb,0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809 -l /mnt/disks/shadow-data/movy_targets/navi_prime_defensive_audit --checkpoint 341905794 -r http://127.0.0.1:9000 -g -f -o /mnt/disks/shadow-data/movy_runs/triplet1_cetus_navi_deepbook/output_latest --time-limit 86400
```

- **Eingaben:**
  - On-Chain Paket-Objekt-IDs (`--onchains`)
  - Lokale Move-Targets (`-l /mnt/disks/shadow-data/movy_targets/...`)
  - Mainnet Checkpoint `341905794` via RPC `:9000`
- **Ausgaben:**
  - `/mnt/disks/shadow-data/movy_runs/<target>/output_latest/crashes/*.json` (**2.273 Crash-Artefakte**)
  - `/mnt/disks/shadow-data/movy_runs/<target>/output_latest/queue/*` (Korpus-Seeds)
  - `/mnt/disks/shadow-data/movy_runs/smt_queue/*.smt2` (256-Bit SMT2-Instanzen)
  - `/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3` (964 KB CPG-Graph)

---

## Framework 3: Asymptotic Sui-Prover & Boogie

- **Rolle:** Formale mathematische Verifikation von Move-Spezifikationen (`spec`-Blöcke, Invarianten, Pre-/Post-Conditions).
- **Binärpfade:**
  - `/usr/local/bin/sui-prover` (Version: 1.5.3)
  - `/usr/local/bin/boogie` (Version: 3.5.8.0 Microsoft Boogie Program Verifier)
- **Eingaben:** Move-Spezifikations-Dateien (z. B. `/mnt/disks/shadow-data/move_targets/*/sources/*.move`)
- **Ausgaben:** Formale Verifikations-Bedingungen (VCs), Boogie-Beweise, Gegenbeispiele (`counterexample`) bei Invarianz-Verletzung.
- **Log-Datei:** `/mnt/disks/shadow-data/Shadow1/rust_controller/sui-prover.log.2026-11-05` (Beweis für 263 Module mit 7 VCs).

---

## Framework 4: Certora CVLM

- **Rolle:** Rule-based Invarianten-Checker und ACL-Erhaltungssatz-Verifikation (`cvlm_assert!`).
- **Pfade:** `/mnt/disks/shadow-data/upstream_frameworks/*cvlm*` und integriert in Move-Spezifikationen (`sources/acl.move`).
- **Eingaben:** Move-AST und symbolische Zustandstransitionen.

---

## Framework 5: Dual-Solver Racer (`cvc5 1.4.2` + `Z3 4.11.2`)

- **Rolle:** Race-Bedingungs-Solver für 256-Bit `QF_BV` Bitvektoren und Fixed-Point Arithmetik ($Q64.64$, $Q128.128$).
- **Binärpfade:**
  - `/mnt/disks/shadow-data/bin/cvc5` (v1.4.2 [git 282d5e0 on branch HEAD])
  - `/mnt/disks/shadow-data/bin/z3` (v4.11.2 - 64 bit)
- **Skript / Prozess:** `python3 /mnt/disks/shadow-data/real_dual_solver_smt_racer.py` (PID 1130682)
- **Eingaben:**
  - `/mnt/disks/shadow-data/movy_runs/smt_queue/*.smt2` (kontinuierlich aus Movy/Belobog extrahiert)
- **Ausgaben:**
  - `/dev/shm/shadow_ipc/solver_witnesses.json` (SAT-Modelle)
  - `/mnt/disks/shadow-data/movy_runs/solver_racing_metrics.json` (**5.948 Rennen, 5.936 SAT**)
  - Direkte Seed-Rückinjektion in `/dev/shm/shadow_ipc/movy_seed_witness_*.json`.

---

## Framework 6: Revela Bytecode-Decompiler (`/usr/local/bin/revela`)

- **Rolle:** Rekonstruktion von Stackless CFGs aus on-chain Bytecode und semantisches Diffing ($V_1$ vs. $V_2$) zur Erkennung fehlender Authentifizierungs- oder Versionsprüfungen.
- **Binärpfad:** `/usr/local/bin/revela`
- **Eingaben:** Kompilierter Move-Bytecode (`.mv` Dateien)
- **Ausgaben:** Lesbarer Move-Pseudocode / dekompilierte AST-Strukturen.

---

## Framework 7: Skry Datalog & MoveScanner

- **Rolle:** Datalog-basierte Capability-Taint-Analyse (`AdminCap`, `TradeCap`) und Aufrufgraph-Extraktion.
- **Pfade:** `/mnt/disks/shadow-data/upstream_frameworks/skry/src/analysis/` (`call_graph.py`, `cap_graph.py`).
- **Eingaben:** Move-Bytecode und Disassembly-Daten.
- **Ausgaben:** Strukturelle Fakten für Kùzu L2 und Neo4j L3.

---

## Framework 8: Knowdit (movy-analysis)

- **Rolle:** Statische CPG- und Type-Graph-Extraktion (`M-1`).
- **Binärpfad:** Integriert in `/usr/local/bin/movy analysis`.
- **Ausgaben:** `/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3` (179 Verträge, 1.824 Funktionen, 3.253 Calls, 308 Structs).

---

## Framework 9: PARALLAX & `sui-fork-real` (:9002 & :9005)

- **Rolle:** Reales Ledger-Replay synthetisierter PTBs gegen eingefrorene oder dynamische Mainnet-Zustände.
- **Binärpfad:** `/usr/local/bin/sui-fork-real`
- **Pfade & Ports:**
  - **Port 9002:** Checkpoint `339738000` (PID 9581, `--data-dir /mnt/disks/shadow-data/sui_fork_data`)
  - **Port 9005:** Checkpoint `341905794` (PID 2828916)
- **Eingaben:** Echte PTBs im BCS-Format über JSON-RPC / gRPC.
- **Ausgaben:** Ausführungs-Ergebnis, Gas-Verbrauch und Netto-Kapitalextraktion:
  $$E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \$100$$

---

## Framework 10: `shadow-rust-controller` (`/usr/local/bin/shadow-rust-controller`)

- **Rolle:** Nativer Rust-Gesamtorchestrator, der alle 10 Frameworks und 5 Speicherschichten latenzfrei über `/dev/shm` und `libmdbx` synchronisiert.
- **Binärpfad:** `/usr/local/bin/shadow-rust-controller` (PID 4004101).
- **Konfiguration:** `rust_controller/Cargo.toml` (21 Module in `rust_controller/src/`).

