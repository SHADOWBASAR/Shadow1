<!-- PKG165-T8-SSOT-CURRENT-20261230 BEGIN -->
> **Aktueller Gesamtstand: PKG-165 Wave A (2026-12-30) — 10 disjunkte Parallel-Tracks; T8 (Doku-/SSOT-/Index-Parität) durch shadow-indexer ausgeführt.** [T8-Report](docs/reports/2026-12-30-pkg165-t8-ssot.json) · [Master §64](docs/00-MASTER-ARCHITECTURE-PLAN.md#section-64-pkg165-ssot) · [Implementierungsplan Kapitel 58](implementation_plan.md#kapitel-58-pkg165-ssot) · PKG-165 Master-Blueprint (All-in-One, 2026-12-30 12:10 CET).
> **Verifizierte Ersin5-Live-Topologie (E1-SSH-Readback 2026-12-30, shadow-indexer, RC 0/0):** VM1 `shadow-vm1` `20.7.147.218 / 10.41.1.4` — **15 aktive Shadow-Units**: `shadow-pkg164-movy-fuzz@1..4` (op01) + `shadow-pkg164-op-{fuzzone,replayseed,test,tracetx,staticanalysis,builddeploy,exportrepoinfo,callgraph,typegraph}` (op02–op10 → **alle 10 Movy-Subcommands als Units**) + `shadow-pkg164-rust-controller` + `shadow-prometheus-exporter`; `11` Movy-Prozesse. VM2 `shadow-vm2` `20.84.49.17 / 10.40.1.4` — **9 aktive Units, 0 Movy** (PARALLAX `:9002/:9005/:9006`, Dual-Solver-SMT `Z3+cvc5+Bitwuzla`, Leontief-UCB-Loop, Multi-Graph-Feedback-Daemon, VM2-Static-Decompile-Loop, Prometheus-Exporter) + **ADO-Agent `shadow-vm2-ersin5-ci` (basarersin5, active/running)**. Beide VMs: `/mnt/nvme-scratch` gemountet (VM1 `nvme1n1`, VM2 `nvme0n1`) + **16-GiB-Swapfile aktiv**; `/srv/shadow/prod` befüllt (`data/ipc/runs/tmp`), **`/srv/shadow/prod/repo` + `/srv/shadow/prod/shadow-env` noch offen (T6)**; Staging `/srv/shadow/staging/pkg162-ersin5-20261229/repo` vorhanden (ohne `.git`).
> **Multi-Plattform-Quality (PKG-163..165):** Azure DevOps **`basarersin5/shadow`** (Pipeline #1 `SHADOWBASAR.Shadow1`, Agent `shadow-vm2-ersin5-ci` online) · GitLab Ultimate **`shadow7780953/Shadow1`** (ID `90887827`, Trial bis `2027-01-28`) · SonarQube Cloud EU **`https://sonarcloud.io`** (Org `shadowbasar-1`, CLI verbunden; Shadow1-Projekt-Onboarding Owner-2-Klick OFFEN) · CodeRabbit Paid `SHADOWBASAR` (Env `shadow1-rust-python-env`) · GitHub `SHADOWBASAR/Shadow1` (`origin`).
> **T8-SSOT-Parität (dieser Sync, 0 % Kürzung, nur additiv):** Router + **§64** (Master) und Router + **Kapitel 58** (Implementierungsplan) additiv; `PonDeReplay`, `Verite`, `qFHRR`/`GHRR`, `ConformalHDC`, `PKG-163..165`, Ersin5-VMs überall registriert; 9 SSOT-/Config-/State-JSONs + Master-/AST-Index synchronisiert/validiert; Alt-Pfade (`/mnt/disks/shadow-data`, `/opt/shadow/current`) aus AKTIVEN Einträgen entfernt (Historie datiert erhalten); Cloud-Reindex (AI Search `aisearchshadowhkchd3hcrbvel3u` + Cosmos `cosmosshadowhkchd3hcrbvel3u`) **erst nach Freeze (T9/Wave B)**. [PKG-165-Abschnitt](#pkg165-t8-ssot-20261230)
> **Grenzen:** `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX; F-27 (`bound_local_crates_count() == 28` + `pub mod monitor;`) / F-28 unverändert; kein Commit/Push/Deploy durch T8; PonDeReplay/Verite/qFHRR/ConformalHDC-Wirkketten sind TARGET (T5), keine produktiven Counts; `missing != measured_zero`.
<!-- PKG165-T8-SSOT-CURRENT-20261230 END -->

<!-- PKG162-ERSIN5-STAGING-CURRENT-20261229 BEGIN -->
> **Aktueller Infrastrukturstand: PKG-162 Ersin5-Dual-VM STAGING (2026-12-29, Owner-Dispatch 15:27 GMT+1).** [SSOT-Sync-Report](docs/reports/2026-12-29-ersin5-ssot-sync.json) · [Test-Reanchor](docs/reports/2026-12-29-pkg162-ssot-test-reanchor.json) · [Runbook](docs/reports/2026-12-29-ersin5-deployment-runbook.md)
> **Neue Ziel-VMs (Infrastruktur live verifiziert laut Runbook §2; Anwendung STAGING/kein GO):** basar.ersin5, Sub `f0378b3f-2882-43e9-97ee-c07cd45d0ae6`, RG `rg-shadow-prod`, Tenant `fa8d125a-ecdd-4f88-abd4-377aa1a76090` — VM1 `shadow-vm1` `20.7.147.218 / 10.41.1.4` (vmId `ac0cda72-b870-46dc-b8dc-f4306c36faee`, Key `vm2_key.pem`, eastus2, `Standard_E8bds_v6`, 8 vCPU/64 GiB, 512-GiB-`Premium_LRS`-Boot) · VM2 `shadow-vm2` `20.84.49.17 / 10.40.1.4` (vmId `ffd213ef-2df1-4871-9e7f-d099ac2e10ba`, Key `shadowvm2_key.pem`, eastus, `Standard_E8nds_v6`, 8 vCPU/64 GiB, 512-GiB-`Premium_LRS`-Boot); Cloud-Init `done`, VNet-Peering `Connected/FullyInSync`. Quellstaging auf beiden VMs: `/srv/shadow/staging/pkg162-ersin5-20261229/repo` @ HEAD `56d5a0b3405e8de6d2ace829f735f929f68fa5b6` + 187 hashverifizierte Overlay-Dateien, 0 Deletions.
> **Alte VMs `57.162.26.130`/`135.222.208.253` sind GESTOPPT (Migrationsquelle, nicht ansprechen; `ReadOnlyDisabledSubscription` blockiert Start/SAS-Export).** Graph-Mirror: LAN-PC `ff@192.168.178.61` (Neo4j `:17687`, Cognee `:18011`). ADO kanonisch `basarers/shadow`; `basarersin3` nur Mirror. `E2=0`, `E3=0`, `full_loop_accepted=false`, 0 Mainnet-TX; F-27/F-28 unverändert.
> **Verbindlicher Planzusatz:** [Runbook §6](docs/reports/2026-12-29-ersin5-deployment-runbook.md) (Nutzen-/Abhängigkeitsgate) — **kein Push/Produktivstart/Golden-Snapshot/Fabric-Deploy vor den dortigen Gates**; §8 nur gategebunden; kein pauschales `ersin5=True`; historische IPs/Konten/Commits bleiben datiert erhalten; keine Releasebehauptung.
<!-- PKG162-ERSIN5-STAGING-CURRENT-20261229 END -->

<!-- PKG162-SSOT-RESYNC-CURRENT-20261229 BEGIN -->
> **Datierter Vorrängerstand 29.12. 04:11 UTC (aktueller Ersin5-Staging-Block oben): PKG-162, PRE_FINAL (2026-12-29).** [Aktueller Nachweis](docs/reports/2026-12-29-pkg162-ssot-resync.json) · [Master §63.10](docs/00-MASTER-ARCHITECTURE-PLAN.md#section-63-10-pkg162-ssot-resync). Quelle: `feat/openclaw-sync` @ `56d5a0b3` **+ Dirty-Deltas**, isolierter VM2-Unified-Stand auf gleicher Backup-Basis; **keine finale Release-, Commit-, Push- oder Deployfreigabe**.
> **SOLL:** VM1 `57.162.26.130 / 10.41.1.4` alle **10 Movy-Subcommands**; VM2 `135.222.208.253 / 10.40.1.4` **ZERO_ALL_MOVY einschließlich Oneshots**, nur orthogonale Frameworks/PARALLAX/Graphen. Jetson `.36`, LAN `.61`. Keine Timer-Kills/RAM-Quota; Algebra **OFF**, Gate B ist **keine Voraussetzung für E1-Fuzzing**.
> **Belege getrennt:** R1-Producer + VM2-Fixture **131 PASS, RC0**; R123-Replay-/Gate-Autoritätsgegenbeispiele **offen**, Knowledge-Owner korrigiert. R4-Cargo: **13/14 Läufe RC0**, pkg30 **RC101 (44 PASS/2 FAIL, pyarrow fehlt)**; Movy-Pool-Nachlauf inzwischen **4/4 RC0**, ursprüngliche 2-PASS/1-FAIL-Belege bleiben erhalten. Dies sind Quell-/isolierte Testbelege, **kein E2**.
> **IST 29.12., 04:11–04:13 UTC:** Beide produktiven Guests `7d2d77b1`, Controller inaktiv; VM1 Movy `0`. VM2 **Rollenverletzung** durch Journal `04:12:07 UTC`, `sui_fuzz_one` PID3914614 Exit101; `movy_total=4` ist keine native Movy-Prozesszahl, Prover/Skry sind kein Movy. Jetson-Kopien byteidentisch auf beiden VMs, aber auf beiden VMs `GENERATION_MISMATCH_SKIPPED`/fehlende UCB-Inputs. LAN `.61`: vier laufende Container, Neo4j-Container healthy und Cognee-HTTP erreichbar; HTTP200 auf Bolt `:17687` **nicht belegt**; Reader-/Entscheidungseffekt offen. Sonar-Token blockiert nur Sonar-CI; Laptop-Docker **AUS**. Memory-RPC ready/FTS-only/vector OFF, Search weiterhin partial; keine Konfigurationsänderung. **E2=0, E3=0, full_loop_accepted=false; F-27/F-28, 0 Mainnet-TX.** Frühere Datums-/Erfolgsblöcke sind Historie.
<!-- PKG162-SSOT-RESYNC-CURRENT-20261229 END -->

# Project SHADOW: Sui Move Autonomous Formal Verification & Multi-Graph Audit Engine

Project SHADOW realisiert eine autonome, mathematisch fundierte Sicherheits-, Kartografie- und Verifikations-Engine für Sui Move Smart Contracts und Cross-Protocol-DeFi-Systeme. Der Kern verbindet **8 orthogonale Verifikations-Frameworks** rund um **Movy v0.0.4 Sovereign Core** (Zero-Belobog: `Movy`, `Triple-SMT Z3+cvc5+Bitwuzla`, `sui-prover/Boogie`, `Skry` Datalog, `Revela`, `MoveScanner`, `Knowdit`, `PARALLAX :9002/:9005/:9006`) mit dem **vollständigen kognitiven Multi-Graph- & Gedächtnis-Ring** (**LadybugDB v0.24** AST/CFG/CPG + `W1..W11` Arrow IPC v2, **Sophia III** Episoden-Gedächtnis, **Cognee ECL** Bandit-Feedback, **HelixDB** 4096-Bit-HDC, **PUMA** `.metta`, **Graphnosis** `.gai`, **Neo4j L3** Dual-Graph, **BigQuery-Mirrors** `373.740` + `5` Knowledge Stores) und adaptiver Mathematik (**Supra-DIIM / Sparse-Leontief**, **SPA**, **Eisenberg-Noe**, **Woodbury**, **1-Hodge**, **Bivariate Gauss-Kopula**, **Eckhardt-Lee**, **Event-Reset Contextual UCB1** & **Jetson CUDA 13.2**).

## Kanonischer Einstieg für Menschen & Agenten (O(1), 0 Vollkontext-Zwang)

1. **Projektstruktur & Navigation:** [docs/00-NAVIGATION-HUB.md](docs/00-NAVIGATION-HUB.md#projektstruktur) (vollständige Ordner- & Komponenten-Karte).
2. **Leitregeln & Governance:** [AGENTS.md](AGENTS.md), [GEMINI.md](GEMINI.md) und [.agents/rules/00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md) (`F-27`/`F-28`, `E1–E3`, Single-Writer).
3. **O(1) Memory, Kapsel & AST-Index (zuerst lesen!):** [docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json), [docs/00-MASTER-INDEX.json](docs/00-MASTER-INDEX.json) und [docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json](docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json).
4. **Aktiver Auftrag & verifizierter Fortschritt:** [docs/coordination.json](docs/coordination.json), [docs/progress.json](docs/progress.json), [docs/00-PROGRESS.md](docs/00-PROGRESS.md) und [docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md](docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md).
5. **Aktive 4-Node-Topologie (dynamisch, keine Alt-IPs als Deployziele verwenden):** [config/azure-targets.json](config/azure-targets.json) & [config/environments.json](config/environments.json) — VM1 `57.162.26.130` / intern `10.41.1.4` (10 Movy-Subcommands, langlebige Worker), VM2 `135.222.208.253` / intern `10.40.1.4` (**0 Movy**, orthogonale Frameworks/PARALLAX/Graphen), Jetson Orin `192.168.178.36` (CUDA-/Leontief-Priors), LAN-PC `192.168.178.61` (Neo4j `:17687` / Cognee `:18011`).
6. **Modulare Architekturkapitel (`CAP32–CAP44`, `STAGE-*`) & ungekürzte Master-Bücher:** [docs/plans/sections/README.md](docs/plans/sections/README.md), [docs/00-MASTER-ARCHITECTURE-PLAN.md](docs/00-MASTER-ARCHITECTURE-PLAN.md#section-63-pkg162-current) (`§0.1–§0.8`, `§1–§63`, inkl. Framework-/Graph-/Bandit-Matrix und PKG162-Gesamtarchitektur) und [implementation_plan.md](implementation_plan.md#kapitel-57-pkg162-current) (Einleitung `§0.1–§0.8` sowie Kapitel 56–57).

## Unantastbare Schutzregeln

- **F-27 / F-28:** Erhalt aller **28** gebundenen lokalen Rust-Crates (`bound_local_crates_count() == 28` + `pub mod monitor;`) und aller Wissens-/Graphstrukturen (`ladybug_cpg_v27.lbug`, archivierte `kuzu_*`, Neo4j, `asi_arch_memory.db`, `helix_graph_vector.sqlite3`, `cognee_feedback.json`, `move_rules.metta`, `graphnosis.gai`, Swarm-UI; **0 DB-Resets**, **niemals `swarm(action="kill")`**).
- **Sicherheits- & Modul-Sperren:** **0 Mainnet-Transaktionen** (strikt lokale PARALLAX-Forks `:9002/:9005/:9006`); keine Änderungen an Gateway/ACL/Credentials; keine neuen Crates/Module ohne realen Caller, Test und Freigabe.
- **Evidenz-Disziplin:** Strikte Trennung von `E1` (Kandidat), `E2` (2 orthogonale Zeugen-Familien + Patched-Negative-Control, Kopula >= 93,46 %) und `E3` (Mainnet-Checkpoint-Replay > \$100 + Patched-Control + `@verifier`; offizieller Sui-Bounty-Kanal über HackenProof erfordert zusätzlich einen Testnet-PoC). **Zero-Belobog Doktrin** (`Movy v0.0.4` aktiv).

## Lokale Prüfung (Quickstart)

```powershell
# F-27/F-28 Schutz- & Crate-Prüfung + Rust-Check
python scripts/release/gitops_guard.py check-protection
cargo check --manifest-path rust_controller/Cargo.toml
```

Weitere Details, Ordnerkarte und Aufgabenrouting siehe [docs/00-NAVIGATION-HUB.md](docs/00-NAVIGATION-HUB.md).

## SHADOW v29.1 — Komponenten-, Topologie- und Super-Arm-Vertrag (PKG-154)

Dieser Abschnitt ergänzt die bestehende Projekt- und Historiennavigation. Er kürzt oder ersetzt keine historischen Pläne und ist keine eigenständige Laufzeit-, E2- oder E3-Abnahme. Der verbindliche Ausführungs- und Evidenzstatus bleibt in docs/coordination.json, docs/progress.json und docs/00-PROGRESS.md.

### Zielknoten und Graphbasis

| Rolle | Zieladresse | v29.1-Komponentenvertrag |
| --- | --- | --- |
| Azure VM1 / Primary | 20.7.147.218 (Ersin5-STAGING; alt 57.162.26.130 gestoppt) | Orchestrierung, formale und statische Verifikation, kanonische IPC-/Arrow-Artefakte und generationengebundene Readbacks. |
| Azure VM2 / Secondary | 20.84.49.17 (Ersin5-STAGING; alt 135.222.208.253 gestoppt) | Heavy-/Non-Fuzz- und Decompile-Arbeitslasten mit denselben Schema-, Offline- und Patched-Control-Verträgen; keine Annahme eines abgeschlossenen Deployments allein aus Erreichbarkeit oder Buildstatus. |
| Jetson Orin / Edge | 192.168.178.36 | CUDA-/Sparse-Leontief-/Sheaf-Priors und GPU-Telemetrie für nachgelagerte, revisionsgebundene Leser. |

> **Historischer Zwischenstand vor aktuellem PKG162-PRE_FINAL-Router (shadow-framework-engineer, Owner-Order):** VM-Adressen oben korrigiert — VM1 `57.162.26.130` (azure_primary_multirole), VM2 `135.222.208.253` (azure_heavy_verifier); alte Adressen historisch/deallokiert. Worktree-HEAD `de3307f6` (PKG-159), PKG-160/161 in Arbeit. Pre-Cutover-Snapshots + Blob-DR (shadowbackups29) gesaet. Live-Quelle der Topologie bleibt `config/azure-targets.json`. E2=0/E3=0/full_loop_accepted=false.

LadybugDB v0.24 (0.24.x) ist die primäre eingebettete L2-Graphbasis mit NaviX und Arrow IPC v2. Bestehende Kùzu-/Neo4j-/Sophia-Strukturen bleiben gemäß F-28 erhalten; Legacy-Kùzu-Artefakte sind Read-only-Bestand, kein Reset- oder Löschziel. F-27 bleibt mit 28 gebundenen lokalen Crates und pub mod monitor; unverändert.

### Super-Arm-Kombinationen

Die folgenden Super-Arm-Kombinationen bündeln vorhandene Komponenten zu prüfbaren Arbeitsprofilen. Sie sind keine neuen Rust-Crates und keine automatische Hochstufung von Kandidaten oder Telemetrie zu E2/E3.

| Super-Arm | Kombination | Verbindlicher Effekt und Schutz |
| --- | --- | --- |
| Formal-Triple | Movy v0.0.4 + cvc5 + Z3 + Bitwuzla + QF_BV 256 + PARALLAX | Bitwuzla läuft standardmäßig als zusätzlicher Telemetrie-Racer. Ein Bitwuzla-only-SAT erzeugt keinen Legacy-Z3/cvc5-Witness und keine eigenständige E2-Hochstufung; PARALLAX-Replay und Patched-Control bleiben separat nachweispflichtig. |
| Static-Graph | Revela + Tree-sitter-Move + Skry/MoveScanner/Knowdit + LadybugDB v0.24 + Neo4j-Readback | Dekompilierte Dateien, AST/CFG/CPG und W1..W10-Fakten behalten Dateipfad, Modul, Funktion und Provenienz. Ein fehlendes deployed Knowdit-Skript nutzt den In-Tree-Fallback ohne Netzwerk- oder Credential-Erweiterung. |
| Oracle-PTB | Movy-Funktions-/Privilege-Filter + PARALLAX-PTB-Synthesizer + Pyth-Hermes-/Flash-Loan-Strategien + Patched-Control | CLI-valide Movy-Flags bleiben von PTB-Strategienamen getrennt. Jede Kombination benötigt echte Ausführung, nicht-vakuöse Zeugen und eine unterscheidbare Negativkontrolle; keine Mainnet-Transaktion. |
| Non-Fuzz-Offline | Neun Movy-Non-Fuzz-Subcommands + verifizierte env.bin + Grounded-Seed-Filter + Fair-Rotation | Ungültige/ungrounded SMT-Templates werden verworfen, historische Catalog-only-Fehlen wird nur nach Live-Hydrationsnachweis übersprungen, und Exit-/Backoff-/Quarantänezustände blockieren unversuchte Arme nicht. |
| Adaptive-Math | Quality Atlas + Sparse-Leontief Primal/Adjoint + Structural Path Analysis + Event-Reset-UCB/Thompson + Arrow-Metadaten | A[target, source], Primal-/Adjoint-Residuen und die Dualitätsidentität cᵀx = yᵀd bleiben P0-Invarianzen. SPA-Ränge und Adjoint-Vektoren erhalten eine deterministische Feedback-ID ohne die eingefrorenen Prior-Spalten zu verändern. |

### Isolierter v29.1-Komponentencheck

Der folgende Testlauf verwendet ausschließlich synthetische Fixtures, Mocks und temporäre Verzeichnisse; er öffnet keine Produktivdatenbank, keinen Netzwerkendpunkt und keine Mainnet-Transaktion:

    .venv/Scripts/python.exe -m pytest -q tests/test_pkg154_unified_components_and_combinations.py

Komponenten- und Kombinationstests ersetzen weder VM-Readbacks noch Writer→Reader→Effect-Nachweise. E2, E3 und full_loop_accepted werden durch diese Dokumentation oder durch grüne isolierte Tests nicht verändert.


---

## Stand 2026-12-29 (PKG-161/162 Owner-Doku, Knowledge-Track)

### Projektbaum (überblick)

- **Frameworks:** Movy `0.0.4` (10+ Subcommands, VM1-exklusiv), PARALLAX Fork-Replay (:9002/:9006, Pyth 149B BCS), Sui-Prover/CVL, Skry TreeSitter-CPG, Revela v7, Z3/CVC5 SMT, Certora/CVLM, SUI-EDSS, Belobog, Boogie, Knowdit, MoveScanner.
- **Graphen/Stores:** LadybugDB v0.24 AKTIV (Depth-Store `ladybug_cpg_depth_v1.lbug`, CPG `ladybug_cpg_v27.lbug`, W1–W11, Sophia III, Cognee ECL, HelixDB 4096-bit HDC, PUMA MeTTa, Graphnosis, Leontief-Atlas-Priors); **Kuzu NUR read-only Archiv** (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db` – F-27/F-28); Neo4j L3 `:17687`; persistente EventReset-UCB + Thompson (`pkg161_v1`, `<ipc>/persistent_bandit_state.json`).
- **VMs/Nodes:** VM1 `20.7.147.218` (alle Movy-Subcommands, Movy-Orakel), VM2 `20.84.49.17` (0 Movy, orthogonale Frameworks, Self-Hosted CI `shadowvm2-ci`), Jetson `192.168.178.36` (CUDA-Leontief-Priors-Quelle), LAN-PC `192.168.178.61`; Azure `rg-shadow-prod` (Foundry/Cosmos/AI Search/DevOps, Entra-ID 100%). — Ersin5-STAGING/kein GO (Runbook §6-Gates); alte Ersin3-VMs 57.162.26.130/135.222.208.253 gestoppt (Migrationsquelle)
- **Rust:** 28 bound local crates (`bound_local_crates_count()==28`, F-27) inkl. `rust_controller` (Scheduler/Bandit/Invariant-Synthesizer/Storage-Router), Movy-Adapter, Graph-Store/Projection.
- **Python:** `.venv` 3.12 Worktree; `edge_memory/` (Multi-Graph-Sync, Ladybug-Engine), `src/sui_audit_workflow/` (Scheduler, Ranker, Math-Core), `research/quality_atlas/` (Leontief/UCB/Replay), `scripts/ops/` (Control-Bridge, Feedback-Loop, Cross-Node-Sync).
- **Bus:** `shadow_ipc_bus.sqlite3` STRICT WAL (10 Rust-Tabellen + PKG-99 Observation-Lane + `leontief_ucb1_*`-Generation/Assignment/Receipt) – versiongebundener Vertrag `schemas/sqlite_ipc_bus_8tables.sql` (v27.0-pkg161-buscontract), Rust = einziger produktiver Observation-Writer.

### Verifiziert (Exit 0)

Observation-Kette + Triage + Ranker-Prep 29 passed · Ranker-Chain 14 passed · Bus-Contract/Evidence-Lanes 10 passed · Swarm-Sync 14 · Bridge/Loader 43 · Feedback-Zyklus 9 · Rust-Lib kompiliert (E0277 behoben). Atomare Reward-Phase (ein Lock, Outbox-Intent → Replay → PROCESSED zuletzt), Crash-Recovery ohne Doppelpull, parallele V1/V2 serialisiert, Late-V1-Withhold, stabiler Arm-Digest.

### Ehrlich offen

T8 · VM1-Services-Nachweis · Cetus-Inline-Objekte · Upstream-Runtime-Doppelregistrierung · OTLP-LAW-Nachweis · SQLite-Link-Prerequisite für Rust-Testbinaries auf Windows-GNU-Hosts · Ranker produktiv OFF bis Review · **E2=0, E3=0, full_loop_accepted=false**; kein Commit/Deploy.

---

<a id="pkg162-current-project-tree"></a>
## PKG162 — aktueller vollständiger Projektbaum, Ausführung und Beweisgrenze (2026-12-29)

**Aktueller Integrationsstand:** Die beiden Pre-PKG162-Backups `56d5a0b3405e8de6d2ace829f735f929f68fa5b6` und `6139c680ae3cf58158a09444c5f16d0a4d90d496` bleiben erhalten. Der Unified-Merge läuft auf VM2; ein terminaler Merge-/Review-/Deploy-Erfolg wird nicht behauptet. Petri-Closure v3 besteht **20/20 isolierte Design-/Vertragstests**; das ist kein Produktivbeweis. Das unabhängige finale Review ist **OFFEN**. `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-Transaktionen.

### Vollständige getrackte Top-Level- und Komponentenkarte

Der Baum beschreibt den getrackten Projektbestand; lokale Logs, `.venv`, `target`, Caches und fremde ungetrackte Dateien sind keine Produktivkomponenten. Die detaillierte Symbol-/Caller-Karte bleibt im separat gepflegten AST-/Wiring-Index.

```text
Shadow1-openclaw-wt/
├─ .agents/ .azure/ .codex/ .config/ .cursor/ .devcontainer/
├─ .github/ .vscode/                         # Agenten-, Editor-, CI- und Devcontainer-Verträge
├─ adapters/                                 # externe Framework-/Toolchain-Adapter
├─ agents/                                   # agentische Ausführungs- und Rollenartefakte
├─ archive/                                  # unveränderte historische Belege und Altstände
├─ artifacts/                                # revisionsgebundene Lauf-, Review- und Receipt-Artefakte
├─ azure/ bicep/ terraform/                  # Azure-/IaC-Zielbild und Deployverträge
├─ cloud_platform/                           # Cloud-Synchronisation und Plattformintegration
├─ config/                                   # azure-targets, environments, frameworks, system-contracts
├─ crates/                                   # 16 projektinterne Rust-Bibliotheksbereiche
│  ├─ campaign-controller/ capability-registry/ context-builder/ domain/
│  ├─ evidence-store/ graph-model/ graph-projection/ graph-store/
│  ├─ model-router/ observability/ property-backends/ property-model/
│  └─ replay/ scheduler/ search-planner/ validators/
├─ crates_movy_adapted/                      # 7 Movy-Adapter: DOF, Flash, Graph, Oracles,
│                                            # Orchestrator, Sequence, SMT
├─ data/                                     # Memory, Knowledge Stores, Priors und geschützte Korpora
├─ docs/                                     # SSOT, Master, Navigation, Pläne, Reports, Wiki, Memory
│  ├─ architecture/ devops/ history/ indexing/ memory/ plans/
│  ├─ recovery-evidence/ reports/ wiki/
│  ├─ 00-MASTER-ARCHITECTURE-PLAN.md 00-NAVIGATION-HUB.md 00-PROGRESS.md
│  └─ coordination.json progress.json
├─ edge_memory/                              # Ladybug/Kuzu-RO, Sophia, Cognee, Helix/PUMA/Graphnosis
├─ external_frameworks/                      # eigenständige Upstream-/Fork-Bäume
│  ├─ movy/ sui-prover/ knowdit/ cvl-move-proto/ deepbookv3/
│  ├─ belobog/ cetus-clmm-interface/ integer-mate/ sui-lending-protocol/
├─ foundry/ packages/ patches/               # Foundry-, Paket- und Patchintegration
├─ research/                                 # Quality Atlas und Piloten
│  ├─ quality_atlas/ atlas_batch_pilot/ telemetry_presence_check/ version_map_pilot/
├─ rust_controller/                          # 28 bound local crates + pub mod monitor; F-27
│  └─ src/                                   # Scheduler, C2UCB, Mission Filter, SMT, PTB, Storage,
│                                            # Dual-Graph, PARALLAX, Validation, VM-Bridge
├─ schemas/                                  # 9 JSON-Verträge + SQLite-DDL + Schema-Register
├─ scratch/ scripts/                         # Recherche bzw. Ops/CI/Index/Monitoring/Release
├─ skills-catalog/                           # versionierte Skill-Registry
├─ src/sui_audit_workflow/                   # Python-Kognition, Scheduler, Ranker, Math, MCP, Graphen
├─ state/                                    # Zustands-/Laufmetadaten, keine E2/E3-Abnahme
├─ tests/                                    # isolierte Python-/Integrations-/Vertragstests
├─ ARCHITWEKTURIDEEN/ "ArCHitektur DIAGrAMME"/
├─ Cargo.toml Cargo.lock pyproject.toml uv.lock requirements-*.txt
├─ azure-pipelines.yml .gitlab-ci.yml docker-compose.neo4j.yml
├─ AGENTS.md GEMINI.md CLAUDE.md SOUL.md IDENTITY.md USER.md README.md
├─ WORKTREE_INDEX.json UNIVERSAL_SWARM_REGISTRY.json skills-lock.json
└─ implementation_plan.md shadow1_full_architecture_master_plan.md
```

### Ausführungsrollen und offensive Forschungskette

1. **Python-Kognition und Atlas:** `research/quality_atlas` und `src/sui_audit_workflow` berechnen aus revisionsgebundenen Graph-/Provenienzdaten Sparse-Leontief-/Supra-DIIM-Primal- und Adjointwerte, Structural Path Analysis, Eisenberg-Noe-/Woodbury-/Hodge-Signale. `A[target,source]` und `L=(I-αA)^-1` bleiben orientierungs- und generationsgebunden; Jetson liefert nur Priors, keine verifizierten Findings.
2. **C2UCB und Thompson:** Event-Reset-C2UCB wählt Framework-/Subcommand-/Target-Arme; Paket-Digest-/Checkpoint-Events invalidieren alte Generationen. Rewards entstehen nur aus verifiziertem Nutzen. Die atomare Outbox-/Replay-/PROCESSED-Phase verhindert Doppelpulls. Thompson-Posterior ist persistent und replaybar vorgesehen, aber kein synthetischer Posterior und kein produktiv nachgewiesener geschlossener Score-Loop.
3. **Offensive Ausführung:** VM1 führt alle 10 Movy-Subcommands mit langlebigen Workern und Event-Rotation nur bei `falsified`/`exhausted` aus. VM2 führt **0 Movy** und übernimmt Skry/Revela/MoveScanner/Knowdit/sui-prover/Triple-SMT/PARALLAX/Graphen. Petri-Kandidaten, PTBs und Copula-Gates bleiben bis zur produktiven Gate-B-/Gate-C-Abnahme **OFFEN**.
4. **Petri-Closure v3 (Design):** Schrittweise Feuerung prüft PRE-Multimengen je Einzelaufruf, erzeugte Capabilities existieren erst nach ihrem realen Erzeuger, Hot-Potato-Balance ist nur `BALANCE_PASS_ONLY`, Objektidentität und Coin-Wertsemantik bleiben separate Gates. `BOUNDED_NO_SOLUTION` ist bound-relativ; Budgetabbruch ist `UNKNOWN_SEARCH_BUDGET_EXHAUSTED`. Das schrittindizierte QF_LIA-/Triple-SMT-Encoding ist Design, nicht produktiv verdrahtet.
5. **Copula und Evidenz:** Zwei orthogonale Zeugenfamilien plus Patched-Negative-Control und Non-Vacuity sind Voraussetzung für Gate B; der Copula-Schwellenwert `>=93,4615 %` ist ein Modell-/Kalibrierungsgate, kein aktueller E2-Beleg. PARALLAX-Unpatched/Patched-Replay und ökonomische Wertsemantik sind separate Gates. Kein Petri-Pfad wird direkt zu E2/E3 hochgestuft.
6. **Event-Loop:** `Observation → GraphCommit → RewardCommitted(verified only) → PolicyUpdate → Assignment → RotationOutcome` mit `run_id`, Framework/Subcommand, Target, Package-Digest/Checkpoint, `policy_version`, Budget und `lease_epoch`. Produktive Writer→Reader→Effect-Belege über alle zehn Movy-Kommandos, orthogonale Frameworks, Graph-Ring und nächste Entscheidung sind **OFFEN**.

### Lokale Ausführung und Prüfung

```powershell
# Kanonische Umgebung
.venv/Scripts/python.exe -m pytest -q <isolierte_testsuite>
python scripts/release/gitops_guard.py check-protection
cargo check --manifest-path rust_controller/Cargo.toml

# Nur Dokumentations-/Schemaabgleich; kein Deploy und keine DB-Mutation
.venv/Scripts/python.exe -m json.tool docs/progress.json
.venv/Scripts/python.exe -m json.tool docs/coordination.json
git diff --check
```

Produktive Ausführung wird ausschließlich über den aktuellen Coordinator-Dispatch, dieselbe Source-Revision, Backups/Rollback und generationsgebundene Writer→Reader→Effect-Receipts freigegeben. Diese README ist Navigation und Architekturvertrag, keine Laufzeit- oder Bounty-Abnahme.

### Vollständiges Ziel-Universum (42 Pakete, 22 Shared Objects, 17 Slugs, 28 VM-Targets)

**42 Registry-Pakete:**

- **Core/System (3):** `Sui_Framework`, `Move_Stdlib`, `Sui_System`.
- **CLOB/AMM/DEX (13):** `DeepBook_v3`, `DeepBook_v3_Mainnet`, `DeepBook_v8`, `DeepBook_Predict_Oracle`, `Cetus`, `Cetus_v12`, `Cetus_v15`, `AMM_Interface`, `Aftermath`, `Aftermath_Router`, `Turbos`, `Turbos_CLMM`, `Kriya`.
- **Lending/CDP/LST/DOV/Yield (12):** `NAVI_Prime`, `NAVI_Prime_Upgraded`, `NAVI_Oracle`, `Scallop`, `Bucket_Protocol`, `Suilend`, `Haedal`, `Haedal_LST`, `Volo`, `Volo_Pool`, `Typus`, `Nemo`.
- **Oracles/Aggregatoren (10):** `Pyth`, `Pyth_Original`, `Pyth_v1`, `Pyth_Oracle`, `Supra`, `Supra_Dora`, `Switchboard`, `Switchboard_v2`, `Switchboard_Oracle`, `x_oracle`.
- **Bridges/Messaging/Kiosk (4):** `Wormhole`, `Wormhole_Token_Bridge`, `Kiosk_Card_Rules`, `Kiosk_Rules`.

Die kanonischen Digests, Versionen und Modulnamen stehen in `data/knowledge/sui_mainnet_live_registry.json`; Upgrade-Ketten bleiben V1↔V2-Prüfpfade. **22 Shared Objects:** `Sui Clock`, `Sui System State`, `NAVI Storage`, `Cetus Global Config`, `Scallop Market`, `Cetus CLMM Pool USDC/SUI`, `DeepBook v3 Registry`, `DeepBook v3 Pool SUI/USDC`, `Scallop Version`, `Suilend LendingMarket Main`, `Suilend LendingMarket Reserve`, `Pyth State`, `Pyth SUI/USD PriceInfoObject`, `Pyth USDC/USD PriceInfoObject`, `Wormhole State`, `XOracle State`, `Aftermath PoolRegistry`, `Bucket Protocol Core`, `Turbos CLMM Versioned`, `Haedal Staking Pool`, `Volo Native Staking Pool`, `Cetus Pool USDT-USDC`.

**17 kanonische Slugs:** `deepbook_v3`, `cetus_clmm`, `kriya_dex`, `turbos_finance`, `aftermath_amm`, `flowx_clmm`, `navi_lending`, `scallop_protocol`, `suilend`, `bucket_cdp`, `bluefin_perps`, `haedal_lst`, `volo_lst`, `typus_dov`, `nemo_yield`, `wormhole_bridge`, `x_oracle_suite`. **28 VM-Targets:** diese 17 plus `triplet1_cetus_navi_deepbook`, `triplet2_scallop_suilend_xoracle`, `triplet3_kriya_flowx_bluefin`, `triplet4_haedal_volo_nemo_typus`, `Momentum`, `Walrus`, `Sui_Bridge`, `DeepBook Predict`, `pyth_oracle`, `sui_x_oracle_rules`, `turbos_bucket_aftermath`. Vier Zero-Mock-Oracle-Architekturen: `pyth_149b_bcs`, `supra_dora`, `switchboard_v2`, `x_oracle_rules`.

Der Wissensraum umfasst 30 Defektklassen `A1..F5`, 489 Multi-Defekt-Combos, 796 kausale Triplets (aus 4.060/4.096 Kandidaten), 101 DOM-Muster, 20 TPL-Templates, 16 CALIB-Paare, 373.740 Funktions-Defekt-Zellen und 5/5 Knowledge-Stores (`codewissen`, `dokuwissen`, `graphwissen`, `laufzeitwissen`, `verifikationswissen`). Dies sind Katalog-/Suchraumgrößen, keine produktiven Findings.

### Vollständige 15-/21-Framework- und Funktionsmatrix

**15 `config/frameworks.json`-Einträge:** `movy`, `sui-prover`, `boogie`, `certora-cvlm`, `cvc5`, `z3`, `revela`, `movescanner`, `skry`, `knowdit`, `rex`, `ityfuzz`, `parallax`, `sui-move-lint`, `belobog` (excluded). **21 Dependency-Komponenten:** `sui`, `parallax`, `movy`, `movy_static_analysis`, `movy_fuzz`, `movy_adapters`, `revela`, `skry`, `move-scanner`, `knowdit`, `boogie`, `sui-prover`, `certora-cvlm`, `z3`, `cvc5`, `bitwuzla`, `rust_controller`, `python_feedback`, `ladybug`, `leontief_ucb`, `jetson_edge`.

| Bereich | Vollständiger Funktionsvertrag |
| --- | --- |
| Movy Core | 10 Crates: `movy`, `movy-fuzz`, `movy-replay`, `movy-analysis`, `movy-static-analysis`, `movy-sui`, `movy-types`, `movy-sui-stds`, `movy-aptos` (Stub), `movy-fork-tests`; 10 Subcommands: `sui fuzz`, `fuzz-one`, `replay-seed`, `static-analysis`, `trace-tx`, `test`, `build-deploy`, `analysis call-graph`, `type-graph`, `export-repo-info`. `--object-mapping` nur bei `sui test`; Pyth/Hermes im PTB-Builder. |
| Movy Oracles/Detektoren | 7 native Oracles (`BoolJudgement`, `InfiniteLoop`, `Overflow`, `PrecisionLoss`, `Proceeds`, `TypeConversion`, `TypedBug`) + dynamische Move-Oracles; 8 statische Detektoren (`BoolJudgement`, `InfiniteLoop`, `PrecisionLoss`, `TypeConversion`, `UncheckedReturn`, `UnusedConst`, `UnusedPrivateFun`, `UnusedStruct`). |
| Movy Tracer/Mutation/Stores | `TreeTracer`, `TeeTracer`, `SelectiveTracer`, `ConcolicState`, `SuiFuzzTracer`, `LineCoverageCollector`; 6 Concolic-Ops; Sequence/Arg/Basic/ObjectData/Havoc-Mutatoren, `MagicNumberPool`, `Booster`, 5-Venue-FlashWrapper, CachedSnapshot, RocksCachedStore, DexForkedReplayStore, GraphQlDatabase, Tonic-gRPC, CheatScenario, eval.jsonl und 50-Zyklus-In-Memory-Hook; 7 Movy-Adapter. |
| PARALLAX | `sui.rpc.v2` HTTP/2-Tonic, unsigned BCS-PTBs, 149B Pyth BCS, 4-Step-Hermes; `:9002` unpatched, `:9006` patched control, `:9005` Cross-Protocol/lokale Movy-Endpunkte; 0 Mainnet-TX. |
| Statik/Graph | Revela + `sui move disassemble` v6/v7; tree-sitter-move CST/AST/CFG/Dataflow/Taint; Skry 37/45 deterministische Regeln + 8 CPG-Kanten; MoveScanner 6-IR `cfg/du/cg/fs/sb/cm` + CAP-01..TIME-12 als E1; Knowdit/Parser für Abilities/Capabilities/Shared Objects/Semantik. |
| Formal/Symbolik | sui-prover 1.5.3 (5 Crates) + Boogie 3.5.8 nur `target_bound` Move-2024-Specs, Quarantäne ausgeschlossen; Z3+cvc5+Bitwuzla QF_BV256/QF_LIA, Seed-Transmutation + 8-Stufen-Admission; eine Solverfamilie = ein Zeuge. |
| Sui/sonstige | Sui CLI Build/Lint/Test/Disassemble/Client/Keytool, W99001..W99011, EDSS, DeepBook Predict; Certora `BLOCKED_BY_MISSING_CERTORA_PROVER` (RC127), ItyFuzz `UNSUPPORTED_MOVE_V6_V7_BYTECODE` (RC101), ReX read-only/DB-write disabled, Belobog excluded. |

Rust kennt 12 `ToolArm`-Varianten (`MovyFuzzer`, `MovyConcolic`, `SuiMoveProver`, `CertoraCvlm`, `Z3Cvc5Smt`, `RevelaDecompile`, `MoveScanner`, `SkryDatalog`, `Knowdit`, `ParallaxForkReplay`, `SkryTreeSitter`, `SuiEdssSensor`) und fünf getrennte Evidenzmodalitäten (`MovyExecution`, `SymbolicSmt`, `FormalProof`, `ReplayControl`, `StaticStructure`).

### Vollständiger Rust-/Python-Modulbestand

**39 Rust-Controller-Module (PRE_FINAL-AST):** `accumulation_engine.rs`, `bandit_policy.rs`, `cloud_sync.rs`, `cluster_coordinator.rs`, `cross_protocol_correlator.rs`, `dual_graph.rs`, `framework_adapters.rs`, `generated_invariants.rs`, `invariant_synthesizer.rs`, `ipc_validation_queue.rs`, `kuzu_cache/{mod.rs,arrow_ipc.rs,tests.rs}`, `lib.rs`, `main.rs`, `mission_filter/{mod.rs,cpg_boost.rs,hotspots.rs,leontief_match.rs}`, `monitor.rs`, `multi_protocol_aggregator.rs`, `offline_poc_bundle.rs`, `parallax_fork.rs`, `property_spec.rs`, `prover_smt.rs`, `result_schema.rs`, `ring_resonance.rs` (Algebra OFF), `scheduler.rs`, `scheduler_mmode.rs`, `search_planner.rs`, `search_space_4d.rs`, `storage_router/{mod.rs,ladybug_ipc.rs,neo4j_ro.rs,provenance.rs,sqlite_bus.rs}`, `trigger_engine.rs`, `validation_gate.rs`, `vm_execution_bridge.rs`.

**28 gebundene Crates:** 16 Architektur-Crates (`campaign-controller`, `capability-registry`, `context-builder`, `domain`, `evidence-store`, `graph-model`, `graph-projection`, `graph-store`, `model-router`, `observability`, `property-backends`, `property-model`, `replay`, `scheduler`, `search-planner`, `validators`), 5 Tool-Adapter (`decompiler`, `rust-fuzz`, `sui-compiler`, `sui-prover`, `sui-simulation`), 7 Movy-Adapter (`movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_graph`, `movy_adapter_oracles`, `movy_adapter_orchestrator`, `movy_adapter_sequence`, `movy_adapter_smt`).

**32 `src/sui_audit_workflow`-Dateien:** `__init__.py`, `__main__.py`, `adk_canonical_pipeline.py`, `anti_false_positive_validator.py`, `anti_fp_gate.py`, `asi_arch_swarm.py`, `azure_auth_factory.py`, `azure_paths.py`, `cartography_and_4maps.py`, `cli.py`, `combinatorics_engine.py`, `defensive_math_and_antifp_guard.py`, `framework_execution_matrix.py`, `framework_observation_ranker.py`, `gcp_cloud_bridge.py`, `knowledge_store.py`, `maf_cosmos_telemetry.py`, `math_models.py`, `mcp_server.py`, `memory_graph.py`, `neo4j_auth.py`, `nonlinear_graph_engine.py`, `openclaw_sol_client.py`, `property_spec.py`, `protocol_analyzers.py`, `real_framework_runner.py`, `research_pilots_adapter.py`, `scheduler.py`, `search_pipeline.py`, `triplet_matrix_and_control.py`, `unified_math_prob_core.py`, `z3_formal_prover.py`.

**15 `edge_memory`-Dateien:** `cognee_ecl_feedback.py`, `cognee_ecl_pipeline.py`, `graphnosis_engine.py`, `init_jetson_edge.py`, `jetson_shadow_daemon.py`, `kuzu_cpg_engine.py` (read-only Legacy), `ladybug_graph_engine.py`, `live_graph_analytics_and_sheaf_mutator.py`, `move_rules.metta`, `offline_timeseries_parity.py`, `puma_symbolic_engine.py`, `recovery_loop.py`, `sophia_episodic_memory.py`, `sync_unified_multi_graph.py`, `tree_sitter_move_ingest.py`.

**35 Research-Dateien:** `quality_atlas` (Atlas, Leontief, Evidence Cube, Five Conditions, Release Learning, Jetson Review/Snapshot/Warp, Parity/Compare, Tests und Provenienz), `atlas_batch_pilot` (`batch.py`, `bench.py`, `test_batch.py`), `telemetry_presence_check` (`presence.py`, Test/README), `version_map_pilot` (`pilot.py`, Test/README/Studiennote/Cases). Die Ops-/CI-/Index-/Monitoring-/Release-Skripte bilden den vierten Python-Arbeitsraum; ihre Symbol-/Caller-Zuordnung bleibt im separaten AST-Index.

### Acht kognitive Graph-/Gedächtnisschichten

1. LadybugDB v0.24 AST/CFG/CPG/Taint/UPGRADED_FROM + W1..W11 Arrow/NaviX; Kùzu read-only archiviert.
2. Sophia III `asi_arch_memory.db` (Episoden, Findings, 101 Patterns, 20 Templates, 16 CALIB, 489 Combos).
3. Cognee ECL `cognee_feedback.json` + FP-Penalties `[-0.40,-0.15]`.
4. HelixDB 4096-Bit-HDC `helix_graph_vector.sqlite3` für Dedup/Novelty.
5. PUMA `move_rules.metta` für symbolische Regeln.
6. Graphnosis `graphnosis.gai` mit 7-State-Automat.
7. Neo4j L3 Dual-Graph `:7687` und LAN `:17687` mit Code/State- und Execution/Evidence-Plane.
8. DuckPGQ CSR + BigQuery-Mirrors + 5/5 Knowledge-Stores + Azure Foundry IQ/Cosmos.

Der kanonische VM-Pfad ist `/srv/shadow/prod/data/memory/`; produktive Ringwirkung bleibt ohne Writer→Reader→Effect-Receipt **OFFEN**.

### 9/9 Azure-Snapshots und aktueller Cloud-Reindex

- **VM1 (4):** `snap-shadow-vm1-os-20261229pre160`, `snap-shadow-vm1-data-v2-20261229pre160`, `snap-pkg161-shadow-vm1-os-20261228T233841Z`, `snap-pkg161-shadow-vm1-data-20261228T233841Z`.
- **VM2 (5):** `snap-shadow-vm2-os-20261229pre160`, `snap-shadow-vm2-data-v2-20261229pre160`, `snap-shadow-vm2-data-v2-full-20261229`, `snap-pkg161-shadow-vm2-os-20261228T233841Z`, `snap-pkg162-shadow-vm2-data-20261229`.

Alle 9 sind im Vollplan als `Succeeded` dokumentiert; Storage `shadowbackups29`, Container `vhds`. Vor PKG162-T8/T9 sind neue Pre-Deploy-Snapshots Pflicht. Der datierte Zwischen-Reindex ist berichtet erfolgreich; der finale Unified-Reindex bleibt offen: `docs/reports/2026-12-29-cloud-fabric-ersin3-unified-receipt.json` belegt Source `56d5a0b3`, 953/953 Uploads, **Foundry live 1008**, 278 Cosmos-Upserts und **Cosmos live 282**. Kein erneuter Reindex durch diese Dokumentation.

### Fünf Monitoring-Sichten und Plattform-Gates

1. 42 Pakete/22 Objects/28 Targets: Module, Revela/v7, Upgrade-Kanten, Shared Objects, aktive Frameworks, Coverage-High-Water, Scan-Age.
2. 10 Movy-Subcommands + orthogonale Frameworks: PID/RSS/CPU/Runs/Exec/s/Errors/Timeouts/Exitklasse; Warm-RAM und Rollenverletzungen sichtbar.
3. Invarianten-/8-Stufen-Seed-/Bus-/Math-Loop: Oracle/SMT/Spec/Test, Guard-Inversionen, Quarantäne-Skips, Observation/Control-Generationen, Bandit/Thompson/Jetson und acht Graphen.
4. 39 Rust-Controller-Module/28 gebundene Crates/10 Movy-Crates/32 Python-Workflow- und 14 Edge-Memory-Module im PRE_FINAL-AST mit `UNREFERENCED/ZERO_EFFECT` statt bloßer Dateipräsenz.
5. E1→E2→E3-Trichter: Gate A/B, Move-Test, PARALLAX Gate C, Rejected Rule8/9, E2/E3 und OTLP-Heartbeat/DataAge/ApplyLag.

`:9101` und Direct-OTLP `ShadowAcceptance_CL` verwenden den 14-Spalten-`transformKql:"source"`-Bypass; LAW-Readback bleibt separat nachweispflichtig. GitHub `SHADOWBASAR/Shadow1`, Azure DevOps `basarers/shadow` (`shadow-vm2-new-ci`), SonarQube US und CodeRabbit Advanced US/Verify sind Gates, keine automatischen Abnahmen.

### PKG162-Mathestatus und eindeutige T8/T9-IDs

Die sieben Astra-Korrekturblöcke — Sparse-Hodge/Nullsemantik, Eckhardt-Randwerte, Copula-Orthogonalität/Tail/SSOT `243/260`, Fractional-/Normal-Gamma-Thompson, budgetierte Petri-Feuerbarkeit, P-vs-T-Invarianten sowie vier Algebra-Module A–D + OTLP-Bypass — **laufen und sind nicht abgeschlossen**. Modul A = QF_LIA-Petri/UPGRADED_FROM; B = QF_BV256-vs-Z + Stern-Brocot/2D-Rundungsresonanz; C = Sparse-Sheaf-Laplacian; D = 16-D-LinUCB/Ridge-Thompson + metamorphes Conservation-Oracle.

**PKG162-T8** = ausschließlich gestufter Dual-VM-Rollout nach G0. **PKG162-T9** = ausschließlich Abort-Harvest und Observation→Reward→Policy→Rotation-Replay. Reihenfolge: finales Review/Merge → G0 → PKG162-T8 → PKG162-T9 → Gate B → Petri/Algebra-Produktivintegration → Gate C. **Finales Review, Mathe-Fixes und alle produktiven Wirkketten bleiben OFFEN.**

---

<a id="ersin5-staging-topology-20261229"></a>
## Ersin5-Dual-VM-Staging-Topologie (2026-12-29, PKG162-ERSIN5-SSOT-SYNC)

- **Konto/Subscription:** `basar.ersin5@web.de`, Sub `f0378b3f-2882-43e9-97ee-c07cd45d0ae6`, Tenant `fa8d125a-ecdd-4f88-abd4-377aa1a76090`, RG `rg-shadow-prod` (Quelle: [Runbook §2](docs/reports/2026-12-29-ersin5-deployment-runbook.md), Owner-Dispatch 2026-12-29 15:27 GMT+1; Infrastruktur live verifiziert, Anwendung nicht gestartet).
- **VM1 `shadow-vm1`:** `20.7.147.218` / `10.41.1.4`, vmId `ac0cda72-b870-46dc-b8dc-f4306c36faee`, Key `C:/Users/User/Downloads/vm2_key.pem`, eastus2, `Standard_E8bds_v6`, 8 vCPU/64 GiB, 512-GiB-`Premium_LRS`-Bootdisk (Root ext4 ≈ 495 GiB, keine Zusatzdisk), Cloud-Init `done`.
- **VM2 `shadow-vm2`:** `20.84.49.17` / `10.40.1.4`, vmId `ffd213ef-2df1-4871-9e7f-d099ac2e10ba`, Key `C:/Users/User/Downloads/shadowvm2_key.pem`, eastus, `Standard_E8nds_v6`, 8 vCPU/64 GiB, 512-GiB-`Premium_LRS`-Bootdisk, Cloud-Init `done`.
- **Peering:** VNet-Peering beide Richtungen `Connected/FullyInSync`; private ICMP-Readbacks erfolgreich.
- **Quellstaging (beide VMs):** `/srv/shadow/staging/pkg162-ersin5-20261229/repo` @ `feat/openclaw-sync` HEAD `56d5a0b3405e8de6d2ace829f735f929f68fa5b6` + 187 hashverifizierte Overlay-Dateien (0 Deletions); Base SHA256 `52459499d233c74af3e508f6599097801531b210f16e69ecbac09e3656a31c9c`, Overlay SHA256 `657d57c570e861450c1e93739cc2aa67243510301c22afa33f404a172003f35c`, Manifest SHA256 `bf191c16d066e1a667870360fac19eba6935cb7d1bb91beef42b96db0c308faf`.
- **Alte VMs:** `57.162.26.130`/`135.222.208.253` (basar.ersin3) **gestoppt** — Migrationsquelle, nicht ansprechen (`ReadOnlyDisabledSubscription`); 9 alte Snapshots read-only sichtbar; Cross-Tenant-Kopie derzeit nicht belegt.
- **Anwendungszustand:** **STAGING / kein GO** — keine SHADOW-Dienste gestartet. **Verbindlicher Planzusatz [Runbook §6](docs/reports/2026-12-29-ersin5-deployment-runbook.md):** kein Push/Produktivstart/Golden-Snapshot/Fabric-Deploy vor den Gates; §8 nur mit Nutzen-/Abhängigkeitsgate; Reihenfolge: Restore+Builds+Readbacks → native Tests → Golden-Bundle/Mirror+Snapshots → Fabric-What-if/Deploy → Source-Freeze/r2 → Commit/Push/CI → VM2 → VM1 E1.
- **Graph-Mirror:** LAN-PC `ff@192.168.178.61` (Docker Neo4j `127.0.0.1:17687`, Cognee `127.0.0.1:18011`) — nicht-destruktive Spiegelung; fehlendes `ladybug_cpg_v27.lbug` gilt als Rebuild, nicht als exakte Wiederherstellung.
- **ADO:** `https://dev.azure.com/basarers/shadow` kanonisch (Agent `shadowvm2-ci` zuletzt auf gestoppter alter VM2 gemessen; Verfügbarkeit auf neuer VM2 offen, CI ohne GO); `basarersin3` nur Mirror.
- **Grenzen:** kein Produktivstart, kein Commit/Push/Deploy durch diese Sync; 0 Mainnet-TX; keine DB-/Graph-Resets; F-27/F-28; `E2=0`, `E3=0`, `full_loop_accepted=false`; kein pauschales `ersin5=True`, historische IPs/Konten/Commits datiert erhalten.
- **Nachweise:** [SSOT-Sync-Report](docs/reports/2026-12-29-ersin5-ssot-sync.json) · [Test-Reanchor-Report](docs/reports/2026-12-29-pkg162-ssot-test-reanchor.json) · [Runbook §6](docs/reports/2026-12-29-ersin5-deployment-runbook.md) · [Deployment-Receipt](docs/reports/2026-12-29-ersin5-dual-vm-deployment.json).

---

<a id="pkg165-t8-ssot-20261230"></a>
## PKG-165 T8 — Doku-/SSOT-/Index-Parität (2026-12-30, shadow-indexer)

- **Auftrag:** PKG-165 Wave A, Track T8 — vollständige Doku-, SSOT-JSON-, Index-Parität (0 % Kürzung, nur additiver Router + §64/Kapitel 58). Quellen: PKG-165 Master-Blueprint (2026-12-30 12:10 CET), [T8-Report](docs/reports/2026-12-30-pkg165-t8-ssot.json), [PKG-163 Live-Platforms](docs/reports/2026-12-30-pkg163-live-quality-platforms.json).
- **Verifizierte Ersin5-Live-Topologie (E1-SSH-Readback 2026-12-30, RC 0/0):** VM1 `shadow-vm1` `20.7.147.218` — 15 aktive Units (`shadow-pkg164-*`: 4× fuzz op01 + op02–op10 = **alle 10 Movy-Subcommands** + `shadow-pkg164-rust-controller` + Prometheus-Exporter; 11 Movy-Prozesse); VM2 `shadow-vm2` `20.84.49.17` — 9 Units, **0 Movy** (PARALLAX `:9002/:9005/:9006`, Triple-SMT `Z3+cvc5+Bitwuzla`, Leontief-UCB, Multi-Graph-Feedback, Static-Decompile, Exporter) + **ADO-Agent `shadow-vm2-ersin5-ci` active/running**; beide: `/mnt/nvme-scratch` + 16-GiB-Swapfile; `/srv/shadow/prod/repo` + `shadow-env` offen (T6).
- **Multi-Plattform-Quality:** ADO `basarersin5/shadow` (Pipeline #1 `SHADOWBASAR.Shadow1`) · GitLab Ultimate `shadow7780953/Shadow1` (ID `90887827`, Trial bis `2027-01-28`) · SonarQube Cloud EU `https://sonarcloud.io` (Org `shadowbasar-1`, CLI verbunden, Projekt-Onboarding Owner-2-Klick offen) · CodeRabbit Paid `SHADOWBASAR` (`shadow1-rust-python-env`) · GitHub `SHADOWBASAR/Shadow1` (`origin`).
- **Komponenten-Parität (TARGET, T5):** `PonDeReplay`/`Verite` (Replay-/Evidenz-Harness), `qFHRR`/`GHRR` + `ConformalHDC` (konformale HDC-Risikomaße) — registriert in [Master §64.3](docs/00-MASTER-ARCHITECTURE-PLAN.md#section-64-pkg165-ssot) und [Implementierungsplan §58.3](implementation_plan.md#kapitel-58-pkg165-ssot); keine produktiven Counts.
- **SSOT-Sync:** 15 Schreibdateien nur additiv; Keywords `PKG-163`/`PKG-164`/`PKG-165` überall registriert; `scripts/ci/validate_5_main_jsons.py` RC 0; `config/environments.json`-Schema-Fehler (`schema_version` → Kontrakt `2026-11-27`) korrigiert; `state/deploy-matrix.json` auf reale Zählungen (`7617`/`561`/`774`/`1557`/`66`/`94`) + HEAD `0625aec32b465c66bcbb9df7723f041051e42a2e`; Alt-Pfade `/mnt/disks/shadow-data`/`/opt/shadow/current` nur noch in datierter Historie; AST-Index additiv re-geankert (LAN-Bolt `192.168.178.41:7687` → `192.168.178.61:17687`); Cloud-Reindex + Freeze-SHA + Commit/Push **erst nach Freeze (T9/Wave B)**.
- **Grenzen:** `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX; F-27 (28 bound Crates + `pub mod monitor;`) / F-28 unverändert; kein Commit/Push/Deploy durch T8; `missing != measured_zero`.
