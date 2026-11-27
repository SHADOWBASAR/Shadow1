# 4-Node-Topologie, RAM-Wahrheit & Graph-/Framework-Konsolidierung (Stand 28.11.2026)

> **Zweck:** Verbindliche Betriebs- und Lastverteilung auf Basis realer VM-/Edge-Messungen ([`environments.json`](file:///C:/Users/User/Desktop/Shadow1/config/environments.json), [`00-AGENT-COMMUNICATION.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md#L1813-L1852), [`2026-11-24-graph-atlas-rust-verification.md`](file:///C:/Users/User/Desktop/Shadow1/docs/reports/2026-11-24-graph-atlas-rust-verification.md#L116-L140)). Trennt strikt **gemessenen Ist-Zustand (28.11.2026)** von **Ziel-/Betriebsvorgaben (Soll)**.

---

## 1. 4-Node-Rollenverteilung (GCP vs. Azure vs. Jetson Orin vs. Windows-PC)

| Node / Host | Hardware & Ist-Last (28.11.) | Dienste & RAM-/CPU-Budget (Soll) | Bus & Schnittstellen |
| :--- | :--- | :--- | :--- |
| **GCP `shadow-control`** (`shadow-511912`, `europe-west3-a`) | `12 vCPU`, `96.550 MiB` RAM; Ist: `39.648 MiB` RAM, `8.294 MiB` Swap, `99–100 %` CPU, Root `73 %` | **Primäre Fuzz- & Replay-Node:** `shadow-rust-controller` (`<= 8 GiB`), `movy`-Pool (Soll `SHADOW_MAX_MOVY_WORKERS=6`, `<= 18 GiB`), `PARALLAX` `:9002/:9005`, `Neo4j :7687` (`<= 4 GiB`), Exporter `:9101` | `/dev/shm/shadow_ipc` (`.sbf`/`.arrow` + `shadow_ipc_bus.sqlite3` WAL), HTTP `:9101/metrics`, `:9002/:9005` gRPC |
| **Azure `40.90.237.97`** (`Standard_E8ds_v4`, `eastus`) | `8 vCPU`, `64.244 MiB` RAM; Ist: `2.380 MiB` RAM (`~61 GiB` frei), `0 %` CPU, Root `90 %` (`3 GiB` frei; `/srv/shadow` `465 GiB`, `/mnt` `197 GiB`) | **Verifier-, Graph- & Staging-Node:** `/mnt/shadow-stage` Build, `shadow-rust-controller` (`29 MiB` idle, Budget `<= 4 GiB`), `ArcadeDB :2480/:7687` (`637 MiB`, Budget `<= 6 GiB`), `PARALLAX :9005` On-Demand-Replay, Exporter `:9101`; **kein** Dauer-Movy-Orchestrierungssturm parallel zu GCP | `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` (WAL), `/srv/shadow/prod/data/memory` (`.arrow`), HTTP `:9101` / `:2480` |
| **Jetson Orin** (`edge-jetson`, `192.168.178.36`) | `MAXN_SUPER`, `7.485 MiB` RAM (`6.351 MiB` frei), CUDA `13.2` (CuPy `12.x` NVRTC inkompatibel) | **Optionaler Batch-Co-Prozessor:** Nativer CUDA-13.2-/cuSPARSE-FP64-Kernel für Sparse-Leontief (`131.072` Knoten / `393.216` Kanten: `8,480 ms` GPU resident vs. `26,885 ms` CPU = `3,17x` Speedup, Residuum `4,00e-14`); Budget `<= 4 GiB` | Batch-Transfer via `.arrow` / `.sbf` (Offload nur ab `>= 100k` Kanten; Transferkosten `9,938 ms` beachten) |
| **Windows-PC** (`windows-desktop`, `Shadow1`) | Intel Iris Xe (keine GPU-Benchmarks); `DEVELOPMENT` + `GATE_AND_CI` | **Entwicklung & CI-Gate:** Code-Edits, `pytest`/`cargo test` (T0–T2), Kùzu `0.11.3` lokal, `gitops_guard.py`, GitHub PR `#2`/`#3`, GitLab MR `!2`, SonarQube, CodeRabbit | Git-Bundles + Manifest (`verify-sync`); **nie** rohe Dirty-Tarballs per SCP auf Prod-VMs |

---

## 2. RAM-/CPU-Wahrheit (Warum `20,6 GiB` auf GCP, aber nur `29 MiB` auf Azure)

| Prozess / Hebel | GCP Ist (28.11. 00:27 CET) | Azure Ist (28.11. 00:27 CET) | Ursache & operative Steuerung (Soll) |
| :--- | :--- | :--- | :--- |
| **`shadow-rust-controller`** | `6,57 GiB` cgroup (`4,91 GiB` RSS + `1` `movy`-Kind `1,23 GiB` RSS) | `29 MiB` cgroup (`0` `movy`-Kinder) | Auf GCP hält der Controller aktive Verifikations-/Queue-State-Caches (`ipc_validation_queue`) und spawnt `movy`; auf Azure wartet er ohne aktiven Movy-Loop nahezu ohne RAM. |
| **`movy`-Kindprozesse** (`Orchestrator` + `Engine`) | Orchestrator `20,63 GiB` (`17,45 GiB` anon, `2,50 GiB` file; `9` Kinder à `1,8–2,46 GiB` RSS + `0,84 GiB` Python) + Engine `6,47 GiB` (`12` `movy`-Prozesse gesamt) | Orchestrator & Engine `LoadState=not-found` (`0` `movy`-Prozesse) | Jeder `movy`-Worker allokiert ~`1,8–2,5 GiB` für RocksDB-Checkpoint-State + LibAFL-Korpus; `12` parallele Prozesse treiben GCP auf `99–100 %` CPU + `8,29 GiB` Swap. |
| **`ArcadeDB` vs. `Neo4j`** | `Neo4j` als GCP-Target konfiguriert; im Snapshot kein aktiver Neo4j-Prozess/Zähler | `shadow-arcadedb` (Java `:2480/:7687`): `637 MiB` cgroup | Java-Heap von ArcadeDB liegt bei `~0,4–0,6 GiB` (sehr sparsam gegenüber `movy`); **strikt 1 L3-Graph-Engine pro VM** (nie Neo4j + ArcadeDB gleichzeitig). |
| **`SHADOW_MAX_MOVY_WORKERS=6` & `RamGuard (8192 MiB)`** | Ist: `12` `movy`-Prozesse (`~27 GiB` Orchestrator+Engine) -> `8,29 GiB` Swap | Nicht belastet (kein `movy` aktiv) | Soll-Cap auf **`6` `movy`-Worker** (`6 × ~2,2 GiB ≈ 13,2 GiB`) + **`RamGuard (8192 MiB)`** Free-RAM-Untergrenze verhindert Swap-Thrashing auf GCP und schützt Azure (`64 GiB`) bei On-Demand-Runs. |
| **Zero-JSON `.sbf` / `.arrow` + SQLite-WAL** | Ist: `/dev/shm/shadow_ipc` ohne `.arrow`/`.sbf`/`.sqlite3`; Desktop `6a729823` nutzt teils JSON-Fallback | Ist: `shadow_ipc_bus.sqlite3` (WAL) im SHM, `.arrow` unter `/srv/shadow/prod/data/memory`; SHM-`.sbf`/`.arrow` fehlen | Neutraler Benchmark (`131.072` Kanten): **Arrow `3,070 ms` (`2,10 MB`) vs. JSON `395,754 ms` (`2,27 MB`)** (`~129x` schneller). Soll: Python schreibt direkt nach `/dev/shm/shadow_ipc/*.{sbf,arrow}` + WAL; Rust liest ohne JSON-stdout-Wrapper. |

---

## 3. Graph-Konsolidierungs-Matrix (Pflicht vs. Optional / Mirror)

| Graph / Speicher | Ebene | Ziel-Host(s) (strikt getrennt) | Rolle, Ist-Befund (28.11.) & Betriebsregel |
| :--- | :--- | :--- | :--- |
| **Kùzu L2 (`W1..W10`)** | L2 (Pflicht) | Lokal embedded auf GCP, Azure, Windows-PC | Schneller CPG-/Fakten-Graph. **Offener Blocker:** Exporter meldet `0` gesunde Kùzu-Ziele (GCP `12`, Azure `1` eingeschränkt; Azure Kernel-Segfault in `_kuzu` am `27.11. 21:46`). Vor Last-Steigerung read-only/WAL-Zugriff fixen. |
| **Neo4j L3 (`:7687`)** | L3 (Pflicht auf GCP) | **Nur GCP** (`shadow-control`) | Zentraler Persistenz- & Multi-Hop-Graph auf der `96-GiB`-Node. Auf Azure deaktiviert lassen (`Neo4j-Zähler NaN` erwartet, solange ArcadeDB dort führt). |
| **ArcadeDB L3 (`:2480`)** | L3 (Pflicht auf Azure) | **Nur Azure** (`40.90.237.97`) | Sparsamer L3-Mirror (`637 MiB`) für `101` Patterns & `796` Missions. **Harte Regel:** Nie `Neo4j` und `ArcadeDB` auf derselben VM betreiben. |
| **DuckPGQ CSR (Leontief)** | Rechen-Engine | Python-Kognition (GCP/Azure) + Jetson (Batch-Offload) | Sparse-Leontief / Supra-DIIM / Eisenberg-Noe auf CSR-Matrizen; Export als `.arrow`/`.sbf` statt JSON. Offload auf Jetson cuSPARSE nur für große Batches (`>= 100k` Kanten). |
| **Graphnosis `.gai`** | Optional / Read-Only | Release-Artefakt auf GCP & Azure | Statisches Read-Only-Graph-Artefakt zur Struktur-Referenz; kein aktiver Daemon, kein RAM-Budget nötig. |
| **Cosmos DB / Foundry IQ / BigQuery** | Cloud-Langzeitwissen | Azure (`shadow-memory-cosmos`, `shadow-memory-search`) & GCP (`layer4_domain_knowledge_catalog`, `68` Zeilen) | Asynchroner Langzeit-/Vektor-Mirror außerhalb des Hot-Paths; blockiert weder `movy` noch den `ipc_validation_queue`-Drainer. |

---

## 4. Framework-Staffelung (`E1 -> E2 -> E3` ohne blinde CPU-Loops)

| Evidenz-Stufe | Frameworks / Tools | Ausführungsort & Trigger | Output & Gate-Bedingung |
| :--- | :--- | :--- | :--- |
| **E1 (Dauerbetrieb / Breite)** | **Movy v0.0.4** (gedeckelt auf `<= 6` Worker) + **Skry Datalog / Knowdit** + `sui-move-lint` | **GCP dauerhaft** (gedeckelt über `SHADOW_MAX_MOVY_WORKERS=6` & `RamGuard`); Statik-Scans pro Package-Revision (kein Endlos-Loop) | Erzeugt `PENDING`-/`E1`-Kandidaten in `shadow_ipc_bus.sqlite3` (`ipc_validation_queue`); kein direkter Exploit-Anspruch. |
| **E2 (On-Demand Zeugen & Formal)** | **Z3 + cvc5** (Dual-Solver `QF_BV256`), **sui-prover / Boogie**, **Revela** (Bytecode-Decompiler) | **On-Demand** (GCP/Azure-Controller bei `E1`-Kandidat oder V1->V2-Upgrade-Analyse); im Prozess-Snapshot `28.11.` sauber `0` blinde Dauerprozesse | Mindestens `>= 2` unabhängige Zeugen-Familien + **Patched-Negative-Control** -> Queue-Status `VERIFIED_E2` oder `FALSIFIED`. |
| **E3 (On-Demand Full-Fork & Defensiv)** | **PARALLAX `:9005` / `:9002`** (`FullForkPtbVerifier` mit realem `149B` Pyth BCS) + `@verifier` | **Strikt On-Demand** durch `ipc_validation_queue`-Drainer nur für verifizierte `E2`-Crash-Kandidaten | Ungepatchter Mainnet-Checkpoint-Replay (`> $100` Impact) + Patched-Control; `0` Mainnet-Transaktionen, Meldung nur über Owner. |

---

## Sofortmaßnahmen für sauberen Dual-VM-Betrieb

1. **GCP entlasten:** `movy`-Pool von `12` auf `SHADOW_MAX_MOVY_WORKERS=6` + `RamGuard=8192 MiB` deckeln (eliminiert `8,29 GiB` Swap bei `~99 %` CPU).
2. **Azure aktiv halten, nicht überladen:** Azure bleibt schlanke Verifier-/ArcadeDB-Node (`~2,4 GiB` Ist -> Platz für On-Demand-`:9005`-Replays & `E2`-Solver); Root-Partition (`90 %` / `3 GiB` frei) bereinigen bzw. Artefakte strikt auf `/srv/shadow` (`465 GiB` frei) halten.
3. **IPC-Bus real schließen:** `.sbf`/`.arrow` + `shadow_ipc_bus.sqlite3` auf `/dev/shm/shadow_ipc` beider VMs generieren & ohne JSON-Wrapper einlesen, sowie den Kùzu-`_kuzu`-Segfault (`0` gesunde Exporter-Ziele) beheben.
