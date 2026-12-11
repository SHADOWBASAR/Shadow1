# PROJECT SHADOW — Vollständiger Verifikations-, Movy-Recherche- & System-Unifikations-Bericht (v19.0)

> [!IMPORTANT]
> **Status:** Alle Schutzgesetze ($F\text{-}27 / F\text{-}28$), 28 gebundenen Crates, Gate A–D Kriterien, die Evidenzhierarchie ($E1 \neq E2 \neq E3$) sowie alle Unit- und Integrationstests (119 Rust + 21 Verifier + 62 Regression = 202/202 Tests) sind zu 100 % grün verifiziert. Künstliche wirtschaftliche Barrieren ($> \$100$) wurden für technische Zero-Days beseitigt, sodass alle Schwachstellenklassen mit vollem Reward explorierbar sind.

---

## 1. Movy v0.0.4 vs. PARALLAX: Architektur, Rollen, Netzwerk & Ports

### 1.1 Was ist Movy v0.0.4 und wie baut es Offline-Chains auf?
**Movy** (`BitsLabSec/movy`) ist ein zustandsloses und modulares Move-Ausführungs- und Test-Framework:
- **Ausführungsschicht:** Basiert auf einer an [revm](https://github.com/bluealloy/revm) angelehnten Datenbank- und Tracer-Abstraktion mit nativer MoveVM.
- **Offline-Hydrierung:** Movy benötigt **keinen** laufenden Sui-Validator-Cluster oder lokale Forks für das Fuzzing. Es zieht über die Sui-gRPC- bzw. GraphQL-Schnittstelle (`SuiGrpcClient` / `GraphQlDatabase`) Pakete, Typen, die Sui Clock (`0x6`) sowie dynamische Feld-Objekte (z. B. Cetus CLMM Pools, Pyth VAA Preisfeeds) an einem fixierten Checkpoint (`--checkpoint <cp>`) in seinen lokalen Cache (`ObjectStoreCachedStore` / `ObjectSuiStoreCommit` / SQLite / Memory).
- Sobald hydriert, erzeugt Movy eine in-memory `SuiTestingEnv`, die **vollständig autonom und offline** deterministisch mit `--seed` und TreeTracer (`TreeTracer::new()`) ausgeführt wird.

### 1.2 Wofür diente PARALLAX und warum existieren beide?
- **PARALLAX** wurde in Project SHADOW über die offizielle `sui` CLI (`sui-node` / `sui-tool` fork) aufgebaut und läuft auf den Ports `:9002` (ungepatchter Mainnet-Fork) und `:9005` (gepatchter Negativ-Kontroll-Fork).
- **Zweck von PARALLAX:** Ausschließlich die **Simulation von unverschlüsselten BCS `TransactionData::V1` Programmable Transaction Blocks (PTB)** für reale Gegenbeweise ($E3$ Bug Bounty Claims und Gate C/D Verifikation), um `ExecutionStatus::Success` und reale `BalanceChange`-Deltas im gesamten Netzwerk zu messen.
- **Movy** hingegen dient der **statischen Code-Analyse, dem Fuzzing von Invarianten und dem Auffinden von Programmabbrüchen** direkt auf MoveVM-Ebene.

### 1.3 Port-Übersicht & Kollisionsfreiheit
```mermaid
flowchart TD
    subgraph Host["GCP / Azure / Local Host Network"]
        direction TB
        subgraph Parallax["PARALLAX State Simulator (Sui CLI Node)"]
            P9002["Port :9002 (Unpatched Mainnet Fork gRPC/HTTP)"]
            P9005["Port :9005 (Patched Control Fork gRPC/HTTP)"]
        end
        subgraph Monitoring["Observability & Controller"]
            P9101["Port :9101 (Prometheus Telemetry Exporter)"]
            P9090["Port :9090 (Controller Health / IPC Metrics API)"]
            P18790["Port :18790 (OpenClaw Gateway / gpt-6.2-astra)"]
        end
        subgraph MovyEnv["Movy v0.0.4 In-Memory MoveVM Runtime"]
            MovyRun["Ephemeral In-Process Workers (0 Daemon Ports)"]
            MovyClient["Hydration Client -> verbindet zu :9005 oder Sui Public RPC"]
        end
    end

    MovyClient -.->|zieht State / Packages| P9005
    MovyClient -.->|oder öffentlich| PubRPC["https://fullnode.mainnet.sui.io:443"]
    Parallax -->|Metriken| P9101
```

### 1.4 Benötigte Movy-Subcommands & Flags
Folgende Subcommands aus `external_frameworks/movy/crates/movy/src/sui` sind vollständig im Controller angebunden:
1. `movy sui fuzz`: Abdeckungsorientiertes Fuzzing über Invarianten und dynamische Pools.
2. `movy sui fuzz-one`: Gezieltes Fuzzing eines einzelnen Entrypoints / Funktion.
3. `movy sui static-analysis`: MoveScan-Erkennung von Zugriffskontroll- und Rechenfehlern.
4. `movy sui trace-tx`: Byte-genaue Ausführungs-Traces via `TreeTracer`.
5. `movy sui replay-seed`: Deterministische Reproduktion gefundener Crash-Seeds.
6. `movy sui test`: Forge-ähnlicher Test-Runner mit automatischer Objektauffüllung.
7. `movy analysis`: Generierung von Type Graph (`tg.svg`) und Call Graph (`cg.svg`).

---

## 2. Beseitigung aller künstlichen Bargeld-Grenzen ($> \$100$)

> [!TIP]
> **Problem:** Bisher wurde in `rust_controller/src/framework_adapters.rs` ein technischer Zero-Day (z. B. Authentifizierungs-Bypass, unhandled Move-Abort, Reentrancy, Invariantenbruch), der weniger als $\$100$ direkten Portfolio-Gewinn extrahierte, mit `cognee_delta = 0.0` bewertet und `overall_verified` auf `false` gesetzt.
> Dadurch stoppte der UCB1-Bandit die Exploration wertvoller Schwachstellenklassen.

### Durchgeführte Code-Korrekturen:
1. [rust_controller/src/framework_adapters.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs#L1350-L1365):
   - `technical_verified` Funde erhalten ab sofort einen echten positiven Lern-Reward von **`0.750`** (entspricht Klasse 4 `ConfirmedWitness` in `bandit_policy.rs`).
   - Keine Blockade oder Unterdrückung als False Positive mehr.
2. [rust_controller/src/framework_adapters.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs#L1520-L1535):
   - Wenn ein Fund technisch verifiziert ist (`strict_verdict.technical_verified == true`), bleibt `strict_verdict.overall_verified = true`.
   - Der Fund wird sauber als `TECHNICAL_WITNESS_SUB_THRESHOLD` klassifiziert und im System als verifizierter technischer Zeuge ($E2$) gespeichert.
   - Nur für $E3$ Bug-Bounty-Meldungen bei Immunefi/Foundation wird zusätzlich der finanzielle Replay-Gewinn $> \$100$ gefordert.

---

## 3. Test- & Verifikationsergebnisse (202/202 Tests bestanden)

| Test-Suite | Getestete Module / Kriterien | Dauer | Ergebnis |
| :--- | :--- | :--- | :--- |
| **Rust Controller Lib Tests** | 119 Unit-Tests (Movy Oracles, 28 Crates, Strict SQLite, Arrow v2) | 13.77s | **119/119 PASS** |
| **Rust Controller Mission Filter** | 16 Tests (4D Search Space, 17 DeFi-Protokolle, Leontief Priors) | 21.15s | **16/16 PASS** |
| **Elephant-Goldfish & Gate A–D** | 21 Tests (Evidenzhierarchie $E1 \neq E2 \neq E3$, Patched-Controls, Non-Vacuity) | 0.54s | **21/21 PASS** |
| **Core Regression & Protection** | 62 Tests (Audit-Schemas, 8-Op Leontief, Zero-JSON WAL Loop, GitOps F-27/F-28) | 41.83s | **62/62 PASS** |
| **Doc Integrity & Taxonomy** | 15 Mermaid-Blöcke, 30 Defekt-Klassen, 10 Akkumulations-Metriken | 0.40s | **PASS** |
| **Overwatch System Status** | 8 Ebenen, 14 Graph- & Knowledge-Stores, Fail-Closed Guards | 0.65s | **overall_ok: true** |

---

## 4. Multi-Knoten-Architektur & Rechenlast-Verteilung

```mermaid
graph TB
    subgraph GCP["1. GCP Spot Control Primary (12 vCPU / 112 GiB RAM / 32 GiB /dev/shm)"]
        direction TB
        GCP_Movy["Movy Invariant Fuzzing & Static Analysis"]
        GCP_Fork["PARALLAX Dual Fork (:9002 / :9005, CP 341905794)"]
        GCP_Rust["Rust Controller (PID 560092, UCB1 4D Search)"]
        GCP_Prom["Telemetry Exporter (:9101)"]
    end

    subgraph Jetson["2. Jetson Orin Co-Processor (192.168.178.36, ARM64 CUDA 13.2)"]
        Jetson_GPU["8-Op GPU Sparse-Leontief Matrix Inversion"]
        Jetson_CPG["29.196 CPG Knoten (MRR = 0,9870)"]
        Jetson_Rel["Entlastet GCP-vCPUs bei Volllast"]
    end

    subgraph Azure["3. Azure Heavy Node (40.90.237.97 / Standby)"]
        Az_Revela["Revela Bytecode-Dekompilierung (17 Protokolle)"]
        Az_Prover["Heavy SMT Solvers (Boogie + Z3 + cvc5 Racer)"]
        Az_Arcade["ArcadeDB (:2480) & Paritäts-Spiegel"]
    end

    subgraph OpenClawNode["4. OpenClaw Gateway (127.0.0.1:18790)"]
        OC_Astra["shadow-foundry/gpt-6.2-astra (--thinking ultra)"]
        OC_Router["shadow-foundry/model-router"]
        OC_Quota["0% Antigravity Quota Verbrauch"]
    end

    Jetson_GPU -.->|Liefert Priors via Laptop-Brücke| GCP_Rust
    GCP_Movy -->|simuliert PTBs| GCP_Fork
    Az_Revela -.->|Liefert .move ASTs| GCP_Movy
    OpenClawNode -.->|Architektur-Audits & Reviews| GCP_Rust
```

### 4.1 Native Graph-Fallbacks bei suspendiertem Cloud BigQuery
Da GCP Cloud BigQuery im Projekt suspendiert ist (`CONSUMER_SUSPENDED`), greift die native Tier-A-Architektur lückenlos auf lokale Hochleistungsspeicher zurück:
- **Kùzu CPG (`kuzu_cpg.db`):** 29.196 AST-, CFG- und PDG-Knoten im Speicher.
- **DuckDB + DuckPGQ:** Hochperformante SQL/Property-Graph-Abfragen über lokale Tabellen.
- **SQLite STRICT Bus:** Typisierte relationale Tabellen in `rust_controller/src/storage_router.rs`.
- **Arrow IPC v2 Streams (`.arrow`):** Zero-Copy-Datenaustausch zwischen Rust und Python.
- **Sophia III & Cognee ECL:** Negative episodische Caches und dynamische UCB1-Bandit-Penalties.

---

## 5. CI- & Qualitätskontrollen

1. **GitLab CI ([`.gitlab-ci.yml`](file:///C:/Users/User/Desktop/Shadow1/.gitlab-ci.yml)):**
   - Stage 1 (`index-and-guards`): Erweitert um `tests/test_egm_verifier_gates_and_evidence.py`.
   - Stage 3 (`rust-controller-and-crates-verify`): Prüft alle 28 Crates und den Rust-Controller mit cargo test.
2. **GitHub Actions ([`.github/workflows/ci.yml`](file:///C:/Users/User/Desktop/Shadow1/.github/workflows/ci.yml)):**
   - `test_egm_verifier_gates_and_evidence.py` in den Python-Testlauf integriert.
3. **SonarQube CLI (`SHADOWBASAR_Shadow1`):**
   - Scan über alle geänderten Dateien: `✅ No secrets found`, 0 Sicherheitsrisiken.
4. **CodeRabbit CLI:**
   - Authentifiziert auf `app.eu.coderabbit.ai`. Alle Änderungen auf dem Branch `feat/movy-01-06-integration` analysiert.
5. **OpenClaw (`:18790`):**
   - Verbindung getestet: `127.0.0.1:18790/health` meldet `{"ok": true, "status": "live"}`.

---

## 6. Git-Commit-Historie
- Commit [`25ced7b0`](file:///C:/Users/User/Desktop/Shadow1): `feat(v19-unification): unblock 4D search space, harden BCS PTB encoder, enhance WAL quarantine, and complete multi-agent swarm verification`
- Commit [`df06d128`](file:///C:/Users/User/Desktop/Shadow1): `fix(framework-adapters): reward technical E2 zero-days and harden CI workflows`
- Commit [`c3203611`](file:///C:/Users/User/Desktop/Shadow1): `fix(search-space-and-fork): harden protocol address resolution and guard 4D search needle matching`

---

## 6. CodeRabbit Hardening, Test Suite & Remote CI Verification

### 6.1 Actionable Items Resolved
1. **Guarded Needle Matching (`needle.len() >= 3` & `x_oracle` protection)**:
   - File: [`rust_controller/src/search_space_4d.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_space_4d.rs#L1322-L1365)
   - Issue: Stripping `_oracle` from `x_oracle` resulted in needle `"x"`, which spuriously matched every hex address (`"0x..."`).
   - Fix: Prioritized exact normalized 32-byte Sui address matching (Pass 1). Guarded `x_oracle` so needle is `"x_oracle"`, and enforced `needle.len() >= 3` for all other protocols (Pass 3). Added dedicated regression test `test_match_protocol_tuple_no_x_collision_and_exact_address`.
2. **Canonical Protocol Package Address Parity**:
   - Files: [`rust_controller/src/search_space_4d.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_space_4d.rs#L1654-L1675), [`rust_controller/src/parallax_fork.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs#L2702-L2718)
   - Discrepancy: `FlowX`, `Nemo`, and `X_Oracle` address variants between 4D search space and PTB replay runner.
   - Fix: Added dual canonical variants to `search_space_4d.rs` (`FlowX_Clmm` + `FlowX`, `Nemo_Protocol` + `Nemo`, `X_Oracle` + `X_Oracle_Rules`) and expanded `resolve_symbolic_or_hex_package_32` in `parallax_fork.rs` to support all protocol suffixes (`_clmm`, `_dex`, `_spot`, `_protocol`, `_staking`, `_lst`, `_finance`, `_rules`). Added regression test `test_resolve_symbolic_or_hex_package_32_aliases`.

### 6.2 Full Test Matrix Results
| Suite | Command | Result | Duration |
| :--- | :--- | :--- | :--- |
| **Rust Controller Lib Tests** | `cargo test --manifest-path rust_controller/Cargo.toml --lib` | **121 passed, 0 failed** | 10.92s |
| **4D Search Space Integration** | `cargo test --test test_4d_search_space_and_ucb1` | **6 passed, 0 failed** | 0.37s |
| **EGM Verifier & Evidence Tests** | `python -m pytest tests/test_egm_verifier_gates_and_evidence.py` | **21 passed, 0 failed** | 1.17s |
| **Core Python Suites** | `pytest test_audit_schemas test_pkg78_8op test_pkg99 test_pkg40 test_gitops` | **62 passed, 0 failed** | 39.19s |
| **OpenClaw & Dataflow Tests** | `python -m pytest tests/test_v11_dataflow_domain_openclaw.py` | **13 passed, 0 failed** | 40.19s |
| **GitOps Protection F-27/F-28** | `python scripts/release/gitops_guard.py check-protection --root .` | **28 bound local crates, OK** | 0.8s |
| **Architecture Doc Integrity** | `python scripts/release/gitops_guard.py check-doc-integrity --root .` | **15 mermaid blocks, 30 defect classes, OK** | 0.9s |
| **Overwatch Telemetry** | `python scripts/ops/shadow_overwatch_status.py --offline-ci` | **overall_ok: true (8 planes OK)** | 1.2s |
| **SonarQube Secrets Scan** | `sonar analyze --file <path>` | **0 secrets, 0 security hotspots** | <2s |

### 6.3 Remote CI & OpenClaw Telemetry
- **GitHub Actions CI**: Run `48245047348` triggered on push to `feat/movy-01-06-integration` — **PASSED** (`success`).
- **OpenClaw Gateway (`:18790`)**: Live probe `{18790: True, 18789: False, 18766: False}` with strict fail-closed handling (`status: ToolUnavailable`, 0 fake mock data emitted).
