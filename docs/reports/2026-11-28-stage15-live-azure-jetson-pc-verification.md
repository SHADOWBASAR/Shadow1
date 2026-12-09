# Stufe 15 (`PKG-65..PKG-67`) Live-Verifikationsbericht — Azure (`62 GiB`), ArcadeDB, Jetson CUDA `13.2`, LAN-PC & CI/SonarQube

- **Datum:** `2026-11-28`
- **Basis-Commit:** `cab4b230` (+ Symlink-Paritäts-Fix für `knowdit_rex_ityfuzz_graph_engine.py`)
- **Beteiligte Schwarm-Spezialisten (`Neon + Hydrogen`, `0` neue Worker angelegt):** `@neon-s15-knowdit-rust`, `@neon-s15-gcp-orch`, `@hydro-s15-py-test`, `@neon-s15-splitcoin-ptb`, `@hydro-s14-azure-28`, `@neon-s14-cutover-28`

---

## 1. Ursache des vorherigen Kontingent-Stopps & dauerhafte Behebung

1. **Unmittelbarer Auslöser (`#589`):** In Board-Nachricht `#589` wurde beim Weiterleiten einer Verbotsregel versehentlich das literale Sammel-Mention-Token in den Text geschrieben, wodurch der Board-Parser alle schlafenden Roster-Worker gleichzeitig aufweckte.
2. **Struktureller Multiplikator:** Wegen Schutzgesetz `F-28` (`0` `swarm(action="kill")`) blieben über `100` historische Worker im Status `waiting` im Roster.
3. **Umgesetzte Gegenmaßnahme:** `0` neue Worker per `swarm(action="add")` angelegt; ausschließliche Wiederverwendung des bestehenden kompakten Neon/Hydrogen-Spezialisten-Pools ohne Sammel-Mentions (`Kontingent: 99 %` stabil).

---

## 2. CI- & `@[plugin:sonarqube]`-Qualitäts-Gates (`cab4b230`)

| Gate | Ziel / Pipeline | Ergebnis | Details |
| :--- | :--- | :--- | :--- |
| **GitHub Actions** | `SHADOWBASAR/Shadow1` (`#46188211813`) | `completed / success` | Alle 4 Matrix-Jobs grün (`2m14s`) |
| **GitLab 5-Stage CI** | `antifalse-group/Shadow1` (`#3127337270` / `#84`) | `success` | Alle 5 Stages grün |
| **SonarQube PR `#3`** | `SHADOWBASAR_Shadow1` (`257a8033-...`) | `Quality Gate: OK` | **`total: 0` Issues** (`bugs: 0`, `vulnerabilities: 0`, `codeSmells: 0`), SCA `MAL-2025-21003`: `FIXED` |

---

## 3. Live-VM- & Hardware-Verifikation

### A. Azure Heavy VM (`40.90.237.97`, `62 GiB` RAM, 8 vCPU — Primärer aktiver Ausführungsknoten)
- **Release & Dienste:** `/opt/shadow/current -> /opt/shadow/releases/cab4b230` (Rollback-Anker `d9b373b9`); alle 5 systemd-Dienste **`active`**:
  - `shadow-rust-controller.service` (`MemoryMax=28G`, `SHADOW_MAX_MOVY_WORKERS=8`)
  - `shadow-movy-orchestrator.service` (`MemoryMax=36G`, `SHADOW_MAX_MOVY_WORKERS=8`, `active=8` Worker)
  - `shadow-arcadedb.service` (`:2480` HTTP / `:7687` Bolt)
  - `shadow-sui-local-fork.service` (`127.0.0.1:9005` + `:9123`, `sui 1.84.2`, **`0` Mainnet-Tx**)
  - `shadow-sui-9002-bridge.service` (`127.0.0.1:9002 -> 127.0.0.1:9005`)
- **Speicher & Stabilität:** `62 GiB` total, `4.4–5.9 GiB` genutzt, **`56–58 GiB` frei/verfügbar**, **`0` OOM, `0` SIGTERM**.
- **`Knowdit` (`exit=101 -> exit=0`) & `[GraphActionLoop]` Live-Steuerung:**
  - `arm=Knowdit_Semantics ... exit=101`: **`0` Vorkommen** seit Rollout.
  - `arm=Knowdit_Semantics`: `status=Completed, process_exit=0, verdict=NoWitness, duration=300–332ms` (`reward=0.0000`).
  - Live-Daemon-Steuerung (`journalctl -u shadow-rust-controller`):
    - `[GraphActionLoop] target=DeepBook_v3::tick_pricing_reference_data::priced_at_ms sbf_prior=0.2000 katz=0.2302 knn=0.0000 attack_path=0.7500 knowdit_flags=162 domain_hits=1 -> graph_action_boost=0.0798`
    - `[GraphActionLoop] target=Scallop::borrow_dynamics::update_borrow_index sbf_prior=0.1957 katz=0.4230 knn=0.1985 attack_path=0.7500 knowdit_flags=1 domain_hits=52 -> graph_action_boost=0.0718`
- **ArcadeDB (`shadow_l3_graph` `:2480`) & DuckPGQ Graph-Mutationen:**
  - `scan_all_move_targets_to_ipc`: `62` Pakete gescannt, **`683` statische/Datalog-Fakten** extrahiert; `kuzu_l2_w1_w10_index.json` (`866 KB`, `1.441` W-Zeilen).
  - Gemergte Graph-Entitäten (`arcadedb_status=SYNCED`, `1.038` Knoten / `720` Kanten):
    - `ProtocolModuleNode = 354`, `RecombinedOracleNode = 1`, **`StaticDatalogFactNode = 683`**
    - `SHEAF_TENSION = 19`, `LEONTIEF_CONTAGION = 16`, `GUARDS_MODULE = 2`, **`FLAGS_MODULE = 683`**
- **Dynamische `Movy`-Läufe (`gcp_dynamic_movy17_runs.json`):**
  - `scallop_protocol` (`score=7.2732`): **`fuzz rc=0`, `1.175` Ausführungen (`26.10 execs/s`)**, `0` Crashes.
  - `116` grounded Dual-Solver (`Z3 + cvc5`) SAT-Races aus `11.649` Rennen injiziert (`0` bestätigte `E2`/`E3` PoCs auf Azure).

### B. GCP VM `shadow-control` (`shadow-511912`, `94 GiB` RAM, 12 vCPU)
- **Status:** Extern durch Google Cloud Billing gesperrt (`cloudbilling.googleapis.com: CONSUMER_SUSPENDED` auf Projekt `projects/303598591671` / `shadow-511912`).
- Letzter verifizierter Stand vor der Billing-Sperre (`d9b373b9`): Neo4j `:7687` mit `51.031` Knoten / `54.708` Kanten, **`8` `VERIFIED_E2`-Einträge**, **`294` grounded `SAT`-Zeugen** und `184` rekombinierte Move-2024-Orakel. Sobald Billing in der GCP-Konsole reaktiviert wird, kann `cab4b230+` direkt per `git pull && cargo build --release` nachgezogen werden.

### C. Jetson Orin (`192.168.178.36`, CUDA `13.2`) & LAN-PC (`192.168.178.41`)
- **Jetson Orin:** `89` Dateien synchronisiert, `shadow-jetson-leontief.timer` `active`, `6.0 GiB` von `7.3 GiB` RAM frei (`0` OOM), `cuda_13_2_cusparse_fp64` (`9.29 ms`, `all_guards_passed=true`).
- **Lokaler DuckPGQ & LAN-PC Neo4j:** Lokal `StaticDatalogFactNode=321`, `FLAGS_MODULE=321` (`502` Vertices / `327` Edges in `duckpgq_graph.sqlite3`); LAN-PC `192.168.178.41:7687` ist per TCP erreichbar (`AUTH_NOT_CONFIGURED` ohne gesetztes `NEO4J_PASSWORD`).
