<!-- SHADOW-OPS-CURRENT-20261231 BEGIN -->
> **Betriebs- und Verifikationsstand 2026-12-31 (Vorrang vor älteren Statusblöcken; kein Produktiv-Cutover).** Aktuelle Quelle: `68e64eefe400a2cf6fe2daa13800cd485baf6e44`; GitLab `3267208218` **success**. Weitere commitgebundene Nachweise: `f73dafbf` (historischer Trace-Tx-Replay), `d66e99e1` (exakte Package-ID-Bindung), `7239c575` (v7-IR). Native VM2-Nachweise: Trace **2/2 + 8/8**, Package-Gate **15/15**, v7 **21/21**, Cross-Node **10/10** plus **59/59** angrenzende Tests; Sonar-Secretscan sauber.
> **Alte Ersin5-Paarung für diesen Stand:** VM1 `20.7.147.218` = Movy-Canary mit öffentlichem gRPC und lokaler Fork-Ausführung; VM2 `20.84.49.17` = orthogonale Frameworks/PARALLAX/Graphen, **0× ALL Movy**. Kanonische Pfade: `/srv/shadow/prod/data/memory/`, `/srv/shadow/prod/ipc/`, Ladybug `/srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug`; Jetson `or@192.168.178.36`, LAN-Mirror `ff@192.168.178.61`. EB-VMs sind nicht Teil dieser Abnahme.
> **LIVE in isolierter Verifikation:** Historischer `trace-tx`-Replay auf Protocol **111** mit `Success` und vollständigem Trace; Protocol **139** bleibt ohne Max-Fallback fail-closed. VM2-v7-IR verarbeitet **141 bytecode-gebundene Module**, **1.659 Funktionen** und **2.737 Call-Kanten** bis `resolve`/`DISPATCH_V7_IR_CONSUMER`; dies ist strukturierte IR, kein rekonstruierter Move-Quelltext und kein produktiver Consumer. Patched-Control-Gates verwenden exakte kanonische Package-IDs statt Teilzeichenfolgen.
> **E1-CANARY, nicht Produktion:** Cross-Node/Jetson weist **158 Observations + 158 Receipts**, **12 Assignments** und **2 Reader-Receipts** mit Generation-/Checkpoint-/Package-/Content-Bindung nach; Produktions-VM2 bleibt unverändert. Ein produktiver Handoff ist nicht erfolgt.
> **PARTIAL/OFFEN:** Sui-1.85.2-/Fuzz-Hook-Rebase, target-bound Move-2024-Specs, isolierte PARALLAX-Attestation, produktive Cross-Node-Aktivierung, Kuzu→Ladybug-Parität inkl. W1–W11, Neo4j-L3-Reader und Objekt-ABI-Multi-Hop bleiben offen. Hermes bleibt ohne konfigurierten Key `401 unauthorized`.
> **Evidenzgrenze:** `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX. Prozessnamen, CI-Grün, Graphzählungen und Solverläufe sind keine bestätigten Schwachstellen. Details und Betriebsgrenzen: [Runbook](21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md#current-ops-20261231).
<!-- SHADOW-OPS-CURRENT-20261231 END -->

<!-- PKG165-T8-SSOT-CURRENT-20261230 BEGIN -->
> **Aktueller Gesamtstand: PKG-165 Wave A (2026-12-30) — 10 disjunkte Parallel-Tracks; T8 (Doku-/SSOT-/Index-Parität) durch shadow-indexer ausgeführt.** [T8-Report](reports/2026-12-30-pkg165-t8-ssot.json) · [Master §64](00-MASTER-ARCHITECTURE-PLAN.md#section-64-pkg165-ssot) · [Implementierungsplan Kapitel 58](../implementation_plan.md#kapitel-58-pkg165-ssot) · PKG-165 Master-Blueprint (All-in-One, 2026-12-30 12:10 CET).
> **Verifizierte Ersin5-Live-Topologie (E1-SSH-Readback 2026-12-30, shadow-indexer, RC 0/0):** VM1 `shadow-vm1` `20.7.147.218 / 10.41.1.4` — **15 aktive Shadow-Units**: `shadow-pkg164-movy-fuzz@1..4` (op01) + `shadow-pkg164-op-{fuzzone,replayseed,test,tracetx,staticanalysis,builddeploy,exportrepoinfo,callgraph,typegraph}` (op02–op10 → **alle 10 Movy-Subcommands als Units**) + `shadow-pkg164-rust-controller` + `shadow-prometheus-exporter`; `11` Movy-Prozesse. VM2 `shadow-vm2` `20.84.49.17 / 10.40.1.4` — **9 aktive Units, 0 Movy** (PARALLAX `:9002/:9005/:9006`, Dual-Solver-SMT `Z3+cvc5+Bitwuzla`, Leontief-UCB-Loop, Multi-Graph-Feedback-Daemon, VM2-Static-Decompile-Loop, Prometheus-Exporter) + **ADO-Agent `shadow-vm2-ersin5-ci` (basarersin5, active/running)**. Beide VMs: `/mnt/nvme-scratch` gemountet (VM1 `nvme1n1`, VM2 `nvme0n1`) + **16-GiB-Swapfile aktiv**; `/srv/shadow/prod` befüllt (`data/ipc/runs/tmp`), **`/srv/shadow/prod/repo` + `/srv/shadow/prod/shadow-env` noch offen (T6)**; Staging `/srv/shadow/staging/pkg162-ersin5-20261229/repo` vorhanden (ohne `.git`).
> **Multi-Plattform-Quality (PKG-163..165):** Azure DevOps **`basarersin5/shadow`** (Pipeline #1 `SHADOWBASAR.Shadow1`, Agent `shadow-vm2-ersin5-ci` online) · GitLab Ultimate **`shadow7780953/Shadow1`** (ID `90887827`, Trial bis `2027-01-28`) · SonarQube Cloud EU **`https://sonarcloud.io`** (Org `shadowbasar-1`, CLI verbunden; Shadow1-Projekt-Onboarding Owner-2-Klick OFFEN) · CodeRabbit Paid `SHADOWBASAR` (Env `shadow1-rust-python-env`) · GitHub `SHADOWBASAR/Shadow1` (`origin`).
> **T8-SSOT-Parität (dieser Sync, 0 % Kürzung, nur additiv):** Router + **§64** (Master) und Router + **Kapitel 58** (Implementierungsplan) additiv; `PonDeReplay`, `Verite`, `qFHRR`/`GHRR`, `ConformalHDC`, `PKG-163..165`, Ersin5-VMs überall registriert; 9 SSOT-/Config-/State-JSONs + Master-/AST-Index synchronisiert/validiert; Alt-Pfade (`/mnt/disks/shadow-data`, `/opt/shadow/current`) aus AKTIVEN Einträgen entfernt (Historie datiert erhalten); Cloud-Reindex (AI Search `aisearchshadowhkchd3hcrbvel3u` + Cosmos `cosmosshadowhkchd3hcrbvel3u`) **erst nach Freeze (T9/Wave B)**. [README PKG-165](../README.md#pkg165-t8-ssot-20261230)
> **Grenzen:** `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX; F-27 (`bound_local_crates_count() == 28` + `pub mod monitor;`) / F-28 unverändert; kein Commit/Push/Deploy durch T8; PonDeReplay/Verite/qFHRR/ConformalHDC-Wirkketten sind TARGET (T5), keine produktiven Counts; `missing != measured_zero`.
<!-- PKG165-T8-SSOT-CURRENT-20261230 END -->

<!-- PKG162-ERSIN5-STAGING-CURRENT-20261229 BEGIN -->
> **Aktueller Infrastrukturstand: PKG-162 Ersin5-Dual-VM STAGING (2026-12-29, Owner-Dispatch 15:27 GMT+1).** [SSOT-Sync-Report](reports/2026-12-29-ersin5-ssot-sync.json) · [Test-Reanchor](reports/2026-12-29-pkg162-ssot-test-reanchor.json) · [Runbook](reports/2026-12-29-ersin5-deployment-runbook.md)
> **Neue Ziel-VMs (Infrastruktur live verifiziert laut Runbook §2; Anwendung STAGING/kein GO):** basar.ersin5, Sub `f0378b3f-2882-43e9-97ee-c07cd45d0ae6`, RG `rg-shadow-prod`, Tenant `fa8d125a-ecdd-4f88-abd4-377aa1a76090` — VM1 `shadow-vm1` `20.7.147.218 / 10.41.1.4` (vmId `ac0cda72-b870-46dc-b8dc-f4306c36faee`, Key `vm2_key.pem`, eastus2, `Standard_E8bds_v6`, 8 vCPU/64 GiB, 512-GiB-`Premium_LRS`-Boot) · VM2 `shadow-vm2` `20.84.49.17 / 10.40.1.4` (vmId `ffd213ef-2df1-4871-9e7f-d099ac2e10ba`, Key `shadowvm2_key.pem`, eastus, `Standard_E8nds_v6`, 8 vCPU/64 GiB, 512-GiB-`Premium_LRS`-Boot); Cloud-Init `done`, VNet-Peering `Connected/FullyInSync`. Quellstaging auf beiden VMs: `/srv/shadow/staging/pkg162-ersin5-20261229/repo` @ HEAD `56d5a0b3405e8de6d2ace829f735f929f68fa5b6` + 187 hashverifizierte Overlay-Dateien, 0 Deletions.
> **Alte VMs `57.162.26.130`/`135.222.208.253` sind GESTOPPT (Migrationsquelle, nicht ansprechen; `ReadOnlyDisabledSubscription` blockiert Start/SAS-Export).** Graph-Mirror: LAN-PC `ff@192.168.178.61` (Neo4j `:17687`, Cognee `:18011`). ADO kanonisch `basarers/shadow`; `basarersin3` nur Mirror. `E2=0`, `E3=0`, `full_loop_accepted=false`, 0 Mainnet-TX; F-27/F-28 unverändert.
> **Verbindlicher Planzusatz:** [Runbook §6](reports/2026-12-29-ersin5-deployment-runbook.md) (Nutzen-/Abhängigkeitsgate) — **kein Push/Produktivstart/Golden-Snapshot/Fabric-Deploy vor den dortigen Gates**; §8 nur gategebunden; kein pauschales `ersin5=True`; historische IPs/Konten/Commits bleiben datiert erhalten; keine Releasebehauptung.
<!-- PKG162-ERSIN5-STAGING-CURRENT-20261229 END -->

<!-- PKG162-SSOT-RESYNC-CURRENT-20261229 BEGIN -->
> **Datierter Vorrängerstand 29.12. 04:11 UTC (aktueller Ersin5-Staging-Block oben): PKG-162, PRE_FINAL (2026-12-29).** [Aktueller Nachweis](../docs/reports/2026-12-29-pkg162-ssot-resync.json) · [Master §63.10](00-MASTER-ARCHITECTURE-PLAN.md#section-63-10-pkg162-ssot-resync). Quelle: `feat/openclaw-sync` @ `56d5a0b3` **+ Dirty-Deltas**, isolierter VM2-Unified-Stand auf gleicher Backup-Basis; **keine finale Release-, Commit-, Push- oder Deployfreigabe**.
> **SOLL:** VM1 `57.162.26.130 / 10.41.1.4` alle **10 Movy-Subcommands**; VM2 `135.222.208.253 / 10.40.1.4` **ZERO_ALL_MOVY einschließlich Oneshots**, nur orthogonale Frameworks/PARALLAX/Graphen. Jetson `.36`, LAN `.61`. Keine Timer-Kills/RAM-Quota; Algebra **OFF**, Gate B ist **keine Voraussetzung für E1-Fuzzing**.
> **Belege getrennt:** R1-Producer + VM2-Fixture **131 PASS, RC0**; R123-Replay-/Gate-Autoritätsgegenbeispiele **offen**, Knowledge-Owner korrigiert. R4-Cargo: **13/14 Läufe RC0**, pkg30 **RC101 (44 PASS/2 FAIL, pyarrow fehlt)**; Movy-Pool-Nachlauf inzwischen **4/4 RC0**, ursprüngliche 2-PASS/1-FAIL-Belege bleiben erhalten. Dies sind Quell-/isolierte Testbelege, **kein E2**.
> **IST 29.12., 04:11–04:13 UTC:** Beide produktiven Guests `7d2d77b1`, Controller inaktiv; VM1 Movy `0`. VM2 **Rollenverletzung** durch Journal `04:12:07 UTC`, `sui_fuzz_one` PID3914614 Exit101; `movy_total=4` ist keine native Movy-Prozesszahl, Prover/Skry sind kein Movy. Jetson-Kopien byteidentisch auf beiden VMs, aber auf beiden VMs `GENERATION_MISMATCH_SKIPPED`/fehlende UCB-Inputs. LAN `.61`: vier laufende Container, Neo4j-Container healthy und Cognee-HTTP erreichbar; HTTP200 auf Bolt `:17687` **nicht belegt**; Reader-/Entscheidungseffekt offen. Sonar-Token blockiert nur Sonar-CI; Laptop-Docker **AUS**. Memory-RPC ready/FTS-only/vector OFF, Search weiterhin partial; keine Konfigurationsänderung. **E2=0, E3=0, full_loop_accepted=false; F-27/F-28, 0 Mainnet-TX.** Frühere Datums-/Erfolgsblöcke sind Historie.
<!-- PKG162-SSOT-RESYNC-CURRENT-20261229 END -->

<!-- PKG162-ASTRA-ULTRA-CURRENT-20261229 -->
> **Datierter vorheriger PKG162-Zwischenstand (v29.2; aktueller Vorrang oben):** [Astra-Ultra-Gap und vollständige Quellen](reports/2026-12-29-pkg162-astra-ultra-fullplan-gap-and-architecture.md) · [Master §63.9](00-MASTER-ARCHITECTURE-PLAN.md#section-63-9-pkg162-astra-ultra). Mathe/Petri/DCR/letzter Ranker-Digestfix und isolierter VM2-Merge **IN_PROGRESS**. **VM1 nach checkpoint_full, frischem Backup und G0 priorisiert**, kein Deploy behauptet. PKG162-T8=Rollout, PKG162-T9=Harvest/Replay; funktionale Abnahme statt RSS. 9/9 Snapshots quellenberichtet; Cloud-Receipt **1008/282** am Backup-HEAD, finaler Unified-Reindex offen. 42 Pakete/22 Objects/17+28 Targets/17+ Funktionen/21 Komponenten sind getrennte Mengen, keine Runtime-Vollständigkeit. E2=0, E3=0, full_loop_accepted=false. Ältere folgende Statusblöcke bleiben historische Belege.

<!-- SHADOW-PKG162-CURRENT-ROUTER BEGIN -->
> **Aktueller PKG162-Router (2026-12-29; Vorrang vor historischen IP-/Statusblöcken, 0 % Kürzung):**
> - **Zuerst:** [`coordination.json#/current_execution`](coordination.json) → [`progress.json#/pkg162_ersin5_ssot_sync_2026_12_29`](progress.json) → [Memory-Kapsel](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json).
> - **Architektur:** [Master-Einleitung §0.1–§0.8 und §63](00-MASTER-ARCHITECTURE-PLAN.md#section-63-pkg162-current) · [Implementierungsplan Kapitel 57](../implementation_plan.md#kapitel-57-pkg162-current) · [README-Projektbaum](../README.md#pkg162-current-project-tree).
> - **Aktive Rollen:** VM1 `20.7.147.218` / `10.41.1.4` = 10 Movy-Subcommands, langlebig; VM2 `20.84.49.17` / `10.40.1.4` = **0 Movy**, orthogonale Frameworks/PARALLAX/Graphen; Jetson `.36` = Leontief-Priors; LAN-PC `.61` = Neo4j/Cognee. — Ersin5-STAGING/kein GO (Runbook §6-Gates); alte Ersin3-VMs gestoppt (Migrationsquelle)
> - **PKG162:** Backups `56d5a0b3`/`6139c680`; Unified-Merge auf VM2 **läuft**; Petri v3 **20/20 nur Design-/Vertragstest**; finales Review **OFFEN**. Produktive Petri-/PTB-/Copula-/Reward-/Graph-Wirkketten bleiben **OFFEN**.
> - **Beweisgrenze:** `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX. Keine produktiven Counts aus Dokumentation, AST, Prozesspräsenz oder isolierten Tests ableiten.
<!-- SHADOW-PKG162-CURRENT-ROUTER END -->

<!-- SHADOW-MEMORY-AND-ROUTER-20261123 BEGIN -->
> **Historische O(1)-Navigation und Topologie (`2026-11-23`, 0 % Kürzung):**
> 1. **Sofort-Kontext nach `/compact` (`< 120` Zeilen):** [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) + Schwarm-Backup via `python scripts/ops/sync_swarm_and_architecture_memory.py --backup-swarm --build-capsule`.
> 2. **Gesamter Master (`§1–§49`, `5349` Zeilen) gezielt statt nur `ab Zeile 4000`:** Nutze [`docs/00-MASTER-INDEX.json`](00-MASTER-INDEX.json) und den [Master-Kopfrouter (`L1–L20`)](00-MASTER-ARCHITECTURE-PLAN.md#L1-L20) für Vision/Evolution/4-Maps/Atlas (`L21–L909`), 5 Wissensklassen & 8 Frameworks (`L910–L2152`), Mathematik/Leontief/UCB1/4D (`L2153–L2761`), Multi-Graph/CPG/Cloud (`L2762–L3679`) und Ist-Synthese `§49` (`L3680–L5349`).
> 3. **Cloud-Wissensabfrage & Portale:** Azure Cosmos DB (`cosmosdbshadow22220783ba`, DB `agent-memory`; historisch `shadow-memory-cosmos`), Azure AI Search / Foundry IQ (`aisearchshadow22220783ba`, `768-d` Spanner + `1536-d` BQ/AST; historisch `shadow-memory-search`), [DevOps/GitHub-Wiki-Portal](wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md), [PKG-28C Übergabe](reports/PKG-28C-SCHWARM-UEBERGABE.md) sowie die aktive **SHADOW v26.0 4-Node Active Compute Topologie** ([`STAGE-26`](plans/stages/STAGE-26-PKG-132-v26-0-4node-8link-closure.md) / [`STAGE-25`](plans/stages/STAGE-25-PKG-130-131-v25-4-dual-azure-12movy-graphs-feedback.md): `shadow-azure-primary` `20.91.202.61` `swedencentral` `12x` Movy + `gcp-spot-recovery` `48.217.232.252` `eastus` Heavy Verifier, Jetson `192.168.178.36` direkt, LAN-PC `192.168.178.41` direkt; Laptop = Editor/Git/Coordinator only; historisch deallokiert: `40.90.237.97`, `20.55.83.42`).
<!-- SHADOW-MEMORY-AND-ROUTER-20261123 END -->

<a id="projektstruktur"></a>
## Projektstruktur und Einstieg im geöffneten Checkout

Mit `git rev-parse --show-toplevel` und `git rev-parse --short HEAD` Checkout und Revision bestimmen. Alle folgenden Pfade beziehen sich auf diesen Checkout.

### Übergabe in Antigravity prüfen

Board-ID aus der geöffneten Sitzung, Request-ID aus der Übergabe und den vollständigen zugehörigen Commit verwenden. Im passenden Checkout ausführen:

```text
python scripts/indexing/check_editor_handoff.py --board BOARD_UUID --request REQUEST_ID --commit COMMIT_SHA
```

Der Befehl liest nur das benannte Board. Ein Treffer bestätigt eine Nachricht auf diesem Board mit der genannten Revision. Der fachliche Nachweis steht im zugehörigen Test oder Artefakt. Eine abweichende Revision oder fehlende Nachricht ergibt Exitcode 1. Bei offenen Änderungen zusätzlich den Arbeitsbaum prüfen.

**CAP32 bis CAP40:** [Gemeinsame Architekturzeichnung](00-MASTER-ARCHITECTURE-PLAN.md#cap32-cap40-systemansicht) und [Implementierung mit Prüfnachweisen](../implementation_plan.md#cap32-cap40-umsetzung-und-nachweise).

**Architekturindex:** Der Clean-Index-Workflow erzeugt mit `python scripts/indexing/build_plan_sections.py` die Datei `out/plan_sections.json` aus Git. Sie enthält Markdown-Abschnitte mit Zeilenbereichen, Mermaid-Fundstellen und JSON-Pointer für Status, Architekturindizes und Schemas. Lokale Entwürfe mit `--worktree --out out/plan_sections_worktree.json` prüfen. Suchtreffer anhand von Quelle, Modus und Revision zuordnen.

### Wo suche ich für diese Frage?

| Kernressource | Zweck & Suchfokus | Einstieg |
|---|---|---|
| `README` | Projektzweck, schneller Überblick, lokale Quickstarts | [README.md](../README.md) |
| `00-Hub` | Orientierung, Komponenten- und Ordnerkarte, Aufgabenrouting | [docs/00-NAVIGATION-HUB.md](00-NAVIGATION-HUB.md) |
| `00-Master` | Gesamtarchitektur, theoretische Grundlagen, Systemverträge & Synthese | [docs/00-MASTER-ARCHITECTURE-PLAN.md](00-MASTER-ARCHITECTURE-PLAN.md) (Index: [docs/00-MASTER-INDEX.json](00-MASTER-INDEX.json)) |
| `implementation_plan` | Umsetzungspläne, Capability-Verträge und Stufen | [implementation_plan.md](../implementation_plan.md) (CAPs: [plans/sections/](plans/sections/README.md), Stufen: [plans/stages/](plans/stages/README.md), Brain-Pläne: [plans/canonical_brain_plans/](plans/canonical_brain_plans/README.md)) |
| `00-AGENT-COMMUNICATION` | Laufende Agentenprotokolle, Übergaben und Abstimmungen | [docs/00-AGENT-COMMUNICATION.md](00-AGENT-COMMUNICATION.md) |
| `progress.json` | Verifizierter Arbeitsstand, Abnahmestatus und Evidenz | [docs/progress.json](progress.json) / [docs/00-PROGRESS.md](00-PROGRESS.md) |
| `SWARM_AND_ARCHITECTURE_CAPSULE.json` | O(1)-Sofort-Kontext nach `/compact` (< 120 Zeilen) | [docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) |

Dynamische Referenzen für Live-Auftrag und Umgebungen:
- **Aktueller Auftrag & Claims:** [docs/coordination.json](coordination.json) (`#/current_execution`).
- **Aktive Infrastruktur & Endpunkte:** [config/environments.json](../config/environments.json) (IPs, Hosts, Ports, Storage).
- **Datenverträge & Schemas:** [schemas/README.md](../schemas/README.md) und [config/system-contracts.json](../config/system-contracts.json).

- **Overwatch Protocol 1:** [Diagnose-Policy](../config/shadow_protocol1_policy.json), geprüft durch [Overwatch-Sensor](../scripts/ops/shadow_overwatch_status.py). `enabled` bezeichnet die lokale Policy; Dienstaktivierung und Modellkalibrierung benötigen eigene Nachweise. Keine parallele Zustandsquelle.

- **AURA-/Overwatch-Wiederaufstellung:** [historische Verbindungen und geordnete Integration](plans/framework-regression-feedback-contract.md#aurora-restoration-topology), mit Quellkatalogen und getrenntem aktuellem Cloud-Zugriffsstatus.

### Komponenten- und Ordnerkarte

| Verzeichnis | Reale Rolle im Projekt | Wichtige Einstiegspfade |
|---|---|---|
| `rust_controller/` | Zentraler Rust-Controller & Movy-Ausführungsmotor (Zero-Belobog, 28 bound crates + `monitor`) | [rust_controller/Cargo.toml](../rust_controller/Cargo.toml), [rust_controller/src/](../rust_controller/src/) |
| `crates/` | Projektinterne Rust-Bibliotheken (Parser, PTB, SMT, Oracles, Tracing) | [crates/](../crates/) |
| `src/sui_audit_workflow/` | Python-Kognitionsschicht: Audit-Workflows, Graph-Pipelines, UCB1-Bandit-Steuerung | [src/sui_audit_workflow/](../src/sui_audit_workflow/) |
| `external_frameworks/` | Externe statische & dynamische Analyseframeworks (Movy v0.0.4, DeepBook v3, etc.) | [external_frameworks/](../external_frameworks/) |
| `adapters/` | Rust-Adapter für externe Framework-Schnittstellen und Toolchains | [adapters/](../adapters/) |
| `crates_movy_adapted/` | Für Movy adaptierte Core-Crates und Abhängigkeiten | [crates_movy_adapted/](../crates_movy_adapted/) |
| `edge_memory/` | Kognitives Gedächtnis, Graph-Engines (Kùzu, Neo4j, Sophia) und Caching-Schichten | [edge_memory/](../edge_memory/) |
| `config/` | System-Konfigurationen, Umgebungsdefinitionen (`environments.json`) und Verträge | [config/environments.json](../config/environments.json), [config/system-contracts.json](../config/system-contracts.json) |
| `schemas/` | Kanonische JSON-Schemas und Datenverträge für Schnittstellenvalidierung | [schemas/README.md](../schemas/README.md) |
| `tests/` | Integrations-, Regressions- und Evidenztests über Sprach- und Komponentengrenzen | [tests/](../tests/) |
| `scripts/` | Betriebs-, Synchronisations- und Wartungsskripte (Ops, CI, Backup) | [scripts/](../scripts/) |
| `docs/` | Architektur-Dokumentation, Master-Pläne, Navigation, Koordination und Nachweise | [docs/00-NAVIGATION-HUB.md](00-NAVIGATION-HUB.md), [docs/00-MASTER-ARCHITECTURE-PLAN.md](00-MASTER-ARCHITECTURE-PLAN.md) |

<!-- SHADOW-MEMORY-AND-ROUTER BEGIN -->
> **O(1) Anti-Compact Einstieg & Vollarchitektur-Weiterleitung (0 % Kürzung):**
> 1. **Sofort-Kontext nach `/compact` (`< 120` Zeilen):** [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json).
> 2. **3-Zonen-Lebenszyklus:**
>    - **Zone 1: Entwicklung (`DEVELOPMENT`):** Lokaler Arbeits-Worktree (`28` bound Crates + `monitor`, Parität).
>    - **Zone 2: Deployment & CI-Gates (`GATE_AND_CI`):** CI-Worktree (PR `#3`, GitLab MR `!2` 6/6, Azure DevOps `shadowbug/shadow`, SonarQube `SHADOWBASAR_Shadow1`, CodeRabbit).
>    - **Zone 3: Infrastruktur & Produktion (`PRODUCTION`):** Endpunkte, Hosts und Remote-Services werden dynamisch über [`config/environments.json`](../config/environments.json) aufgelöst.
> 3. **Kanonische Vollpläne & Abschnitte:** Nutze [`CAP44`](plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md), [`Brain-Pläne Manifest`](plans/canonical_brain_plans/README.md), [`docs/plans/sections/README.md`](plans/sections/README.md), [`docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md), [`docs/00-MASTER-INDEX.json`](00-MASTER-INDEX.json) und den [Master-Kopfrouter (`L1–L20`)](00-MASTER-ARCHITECTURE-PLAN.md#L1-L20) (inkl. `§50 & §51`, `implementation_plan.md` Kapitel 45 & 46).
<!-- SHADOW-MEMORY-AND-ROUTER END -->

<!-- SHADOW-CENTRAL-KNOWLEDGE-20261124 -->
**Zentrale Wissens-/Graphschicht und gemeinsamer Agentenzugriff:** [Implementierungsplan §31.17.15](../implementation_plan.md#central-knowledge-and-development-plane-20261124) führt Neo4j/weitere Alternativen, wenig maßgebliche Speicher, Code-/Datenflussabfragen, Foundry-Suche sowie Dev/CI/Staging/Produktion zusammen. Das ist ein Architekturvertrag; aktueller Ausführungsstand bleibt bei coordination/progress.
<!-- /SHADOW-CENTRAL-KNOWLEDGE-20261124 -->

# SHADOW — Navigation und Nachweisstand (Historische Baseline `21.11.2026`; aktueller Live-Stand siehe O(1)-Kopfblock & `docs/coordination.json#/current_execution`)

**[HISTORICAL 2026-11-21] Früherer Gesamtstand (`HEAD bd411f8`):** [Master §49 Vollständige Synthese, Fehler & Fehlendes (`#master-synthesis-20261121`)](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) · [Wiederherstellungsvertrag A–J (`21.11.2026`)](../implementation_plan.md#restoration-evidence-contract) · [Gap- & Recovery-Map (Archiv)](../archive/legacy_pre_pkg70/reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json) · [Aktueller Dispatch (`EXECUTION-FIRST`)](00-EDITOR-HANDOFF.md#current-dispatch) · [`coordination.json#/current_execution`](coordination.json) · [`progress.json#/master_synthesis_and_execution_first_2026_11_21`](progress.json) · [`progress.json#/restoration_2026_11_21_1932`](progress.json) · [Progress MD](00-PROGRESS.md) · [`system-contracts.json`](../config/system-contracts.json).

**Abnahme- & Laufzeitstatus:** Historische V13/V14-P2.5-Kernabnahme auf Test-VM (`d34bcd9` / `d560b58`): **`core_loop_accepted = true`** (ausschließlich für die historischen 10 Referenzszenarien `S1–S10`; der am 21.11. gemeldete Owner-E2E-Fall ist unter `restoration_2026_11_21_1932` `local_readback_verified_current_e2e_unbound`, `vm_execution = false`), **`full_loop_accepted = false`** (`0` verifizierte `E3 > $100` Mainnet-Bounties). Alle 26 offenen Systembrüche (`F-01` bis `F-26`), die 36-Crates-Rationalisierung und die 12 sequenzierten 1-Schicht-Pakete (`PKG-01` bis `PKG-12`) sind verbindlich in [Master §49 (`#master-synthesis-20261121`)](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) verankert.

**Speicher-/Graph-Gesamtvertrag:** [Sophia, Cognee, Neo4j, Kuzu und verteilte Rollen](00-EDITOR-HANDOFF.md#knowledge-plane-contract). Aktuelle ARGON-Pakete R/J/V bestätigt; historische Worktreewerte vor Nutzung mit Git abgleichen.

<!-- SHADOW-MULTIEDITOR-POINTER -->
**Aktuelle Mehr-Editor-/Aufrufketten-Ergänzung:** [Implementierungsplan §31.14](../implementation_plan.md#multi-editor-callflow-20261118). Bestehende ARGON-Claims erhalten; tatsächliche Agentenanbindung prüfen; keine zusätzliche Runtimefreigabe aus Dokumentänderungen.

**Vollständiger Arbeitsvertrag:** [Architektur und Capability-Abnahmen](../implementation_plan.md#complete-architecture-contract); maschinenlesbar `config/system-contracts.json#/architecture_acceptance_contract`. Vor Paketstart Caller, konkrete Umgebung, gewählte Capability-IDs und erwarteten Nachweis benennen; Hauptagent prüft den Rücklauf.


<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Lokaler Arbeits-Checkout im geöffneten Workspace; auf Remotes den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und [config/environments.json](../config/environments.json) verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter. Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke in bestehendem Progress an Lead zurückmelden.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


<!-- SHADOW-TASK-ROUTING BEGIN -->
<a id="task-routing"></a>
## Aufgaben direkt finden und Ergebnisse zurückführen
| Aufgabe | Gezielt lesen / prüfen | Dokumentieren |
|---|---|---|
| Neuer Chat | [Handoff](00-EDITOR-HANDOFF.md), system-context/session_bootstrap, progress/documentation_integration; Commit/Dirty prüfen | Bestehendes Paket bei echtem Fortschritt |
| Architektur & Zielbild (Python-Kognition + Rust/Movy) | [Master §49 (`#master-synthesis-20261121`)](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121), [Master §48](00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing), [Verträge](../config/system-contracts.json) | Geprüfte Architekturänderung durch Hauptagent |
| Sequenzierte Arbeitspakete (`STAGE-1..16`, `PKG-01..73`; historisch `PKG-01..12`) | [Stufen-Übersicht `STAGE-1..16`](plans/stages/README.md), [Aktueller Dispatch](00-EDITOR-HANDOFF.md#current-dispatch), [`coordination.json#/current_execution`](coordination.json), [Master §49.11](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-sequenced-packages) | 8-Glieder-Nachweis in `progress.json` / `00-PROGRESS.md` |
| Fehler, Fehlendes & Crate-Rationalisierung | [Master §49.7 Crates](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-crate-rationalization), [Master §49.10 Fehler F-01..F-26](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-errors-and-missing), [Gap-Map (Archiv)](../archive/legacy_pre_pkg70/reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json) | 1 Schicht, 1 Writer, 1 Test pro Paket (`PKG-01..PKG-12`) |
| Graphstrukturen & Mathematische Modelle | [Master §49.5 Graphen](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-graph-structures), [Master §49.6 Mathe](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-math-models), [Dok 06](06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md), [Dok 10 Dual-Graph](10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md), [Dok 12](12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md), [Dok 64](64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md) | Formel vs. Code-Implementierung, 8-Glieder-Beleg |
| Historische Rollen | [Befundindex](discovery-evidence-index.json): distributed_reports_20261031 und historical_control_reconciliation_2026_11_17 | Fundstelle, Zeitpunkt, Caller, Evidenzklasse |
| Movy/Python/Rust/Frameworks | [Funktionsverträge](../implementation_plan.md#source-recovery), relevantes Symbol | Echte Ausgabe, Lücke und Test |
| Kombination/Graph/Memory/Telemetrie | [TestsF1–T1](../implementation_plan.md#combination-tests) | Commit, Status, Artefakt, offener Teil |
| DevOps/Wiki/Codespaces/GitLab/Cloudwissen | [Master §49.9 Plattformen & Telemetrie](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-platforms-devops-telemetry), [Plattformzuordnung](../implementation_plan.md#platform-routing) | Job-/Indexrevision und Abnahme |
| Verwaiste Audits & Fachbibeln (`docs/reports/`, `47`, `64`, `67`) | [Master §49.13.3 Register](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-control-docs-and-orphans), [Dok 47](47_ESSENTIAL_3010_TO_0311_ARCHITECTURE_RUST_CONTROLLER_AND_FRAMEWORKS_BIBLE.md), [Dok 64](64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md), [Dok 67](67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md), [Aktive Berichte](reports/), [Archivierte Berichte](../archive/legacy_pre_pkg70/reports/) | Revisionsgebundene Evidenzklasse (`E1`/`E2`/`E3`) |
| Haupt-/Unteragenten | [Vorlage](../implementation_plan.md#agent-work-order), [Claims](coordination.json), [Kommunikation](00-AGENT-COMMUNICATION.md#agent-protocol) | Kurzes Ergebnis; bestehende Kapitel ergänzen |
README ist Einstieg, Master Architektur, Plan Umsetzung, Progress Zustand, Coordination Eigentum, Kommunikation Übergabe. Nur relevante Abschnitte laden; historische Sofortaufträge ersetzen nicht aktuelle Nutzerpriorität.
**Entwicklungsstände:** Ursprüngliche Multi-Tier-Steuerung zuerst; SMT/Prover als Werkzeugrolle, historische4D-Bezeichnung und späterer KuzuL2-Layer getrennt zuordnen. Keine spätere Komponente als pauschale Voraussetzung des früheren Betriebs behandeln. Details: Implementierungsplan§31.9.3a.

### Technische Ursprungsreferenzen aus der Backup-README
- [01 Frameworks/Rust/CLI/IPC](01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md): gezielt passenden Framework- und Speicherabschnitt lesen.
- [02 Agenten-Memory/RAG/Ingest](02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md): Verbindung zu Foundry/Vertex/Caching prüfen, damalige Beschreibung kein aktueller Anbindungsnachweis.
- [03 Domänenwissen/Taxonomie/Kombinatorik](03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md): passende Muster, Kanäle und Auswahlgrundlagen.
- Quellenzuordnung und Pfadinventar: Befundindex `backup_readme_technical_entry`. Vier Karten Program/State/Economic/Causal, Dispatcher und Ingest sind eigene Fähigkeiten; weder spätere4D-Suche noch KuzuL2 ersetzen sie. Historische Workspace-Brain-Regel fehlt am genannten Ort; nicht ungeprüft rekonstruieren.

**Disaster-Recovery:** [Dokument21: historische100/30/35GB-Quellen](21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md#recovery-source-scope) -> [PrüfmatrixDR1–DR5](../implementation_plan.md#disaster-recovery-tests). Getrennte Worker, SSD, Jetson/PC/Windows und Spiegel gemeinsam zuordnen; spätere großeVM ersetzt den Ursprung nicht.

**Storage-Router:** Fünf fachliche Wissensklassen, Backends, Failover und Cognee/Sophia getrennt prüfen. Quellen: Befundindex/storage_router_knowledge_plane; Master§48.2b und Plan§31.9.3d mit TestsS1–S5.

**VORRANG Wiederherstellung:** [cloud_platform-Archivvergleich und PrüfaufträgeCA1–CA4](../implementation_plan.md#cloud-archive-priority). Originale Multi-Tier-Steuerung, fünfStores, Graphkarten,100/30/35GB-Quellen und getrennteController zuerst verbinden.97Archivdateien vorhanden; entscheidend sind Caller/Datenfluss/Telemetrie, kein Ordner-Restore.

**Systemweite Auswahlsteuerung:** [Dokument03§4.2–5.3](03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md) -> [Triplet-/UCB-VertragTB1–TB5](../implementation_plan.md#triplet-bandit-contract). VorhandenerPython-Priorisierer/Swarm und Cloudmappings zuerst verfolgen. Versionskontext, Strategiearm und Frameworkarm getrennt dokumentieren.

**Quellen/Lake/Stores:** [Dok03§7–9](03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md) -> [AbnahmeIL1–IL5](../implementation_plan.md#feed-lake-contract). **Git und Varianten:** [Worktree-/Experiment-/Wiki-Vertrag](../implementation_plan.md#worktree-experiments) für aktuellenCommit, Claims, mehrerevergleichbareRuns und realeEntscheidungsdaten.

**Gesamtspezifikation01:** [AlleFähigkeiten/CLI/IPC/Stores](01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md) -> [ArchitekturketteFS1–FS5](../implementation_plan.md#full-framework-architecture). Plan/Exec,Graphwirkung,Memorypersistenz undEdgegesamtrolle getrenntprüfen.

**VORRANG vollständigerRegelkreis06:** [Originalmodell und adaptive Übergaben](../implementation_plan.md#cognitive-loop-06) mit [PaketenC06A–F](../implementation_plan.md#cognitive-acceptance-06), [Archiv-Domänenwissen/SeedsKS1–KS5](../implementation_plan.md#knowledge-seed-acceptance). Große06A-Lundzweite06vollständiggelesen; gezielteQuell-/CodeabschnittestattallesjeAgentneu.

**Korrektur Original06:** Erkenntnis/Ausführung/Vertrauen und Graph-/Gedächtnisvermittlung adaptiv umsetzen. Vier Cognitive-Namen waren eine abgeleitete Ansicht, keine Pflichtarchitektur. Deterministische Abfragen und Recall zuerst, Flash/Argon bei konkreter Lücke; Plan31.10.2. Keine zusätzlichen Modellläufe allein wegen Phasennamen.

**Aktiver Arbeitsauftrag:** Maßgeblich ist ausschließlich [`docs/coordination.json#/current_execution`](coordination.json), die Stufenübersicht in [`docs/plans/stages/README.md`](plans/stages/README.md) sowie die Abschnitte in [`docs/plans/sections/README.md`](plans/sections/README.md). Alle Infrastruktur- und Umgebungsdaten dynamisch über [`config/environments.json`](../config/environments.json) auflösen. Der frühere Owner-Override vom `21.11.2026` (`EXECUTION-FIRST-20261121`, [Wiederherstellungsvertrag A–J](../implementation_plan.md#restoration-evidence-contract), [Master §49 `#master-synthesis-20261121`](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121), historische Queue `PKG-01..PKG-12`), P3-Startsignale und ältere Direktiven bleiben als Nachweis erhalten.

**Originalbestand, neue Ergänzungen und bestehende Pakete gemeinsam bearbeiten:** [C-ARCHITECTURE-COMPLETE-20261117-01](00-AGENT-COMMUNICATION.md#complete-architecture-order). Dieser Gesamtauftrag bündelt die Quellen, bisherigen Reparaturen und VM-Abnahme; laufende Pakete erhalten, keine neue Pipeline und kein Neustart der Analyse.
<!-- SHADOW-TASK-ROUTING END -->


## 1. Schnellstart und Zuständigkeit

- Einstieg: [Kompakter Editor-Handoff](00-EDITOR-HANDOFF.md) → [Progress: aktueller Paket-/Nachweisstand](progress.json) → [Coordination: Owner/Claims](coordination.json) → [Kommunikationslog](00-AGENT-COMMUNICATION.md) (nur anhängen).
- Architektur: [Master-Architekturplan](00-MASTER-ARCHITECTURE-PLAN.md); Umsetzung: [implementation_plan.md v13](../implementation_plan.md); Verträge: [system-contracts.json](../config/system-contracts.json).
- Quellenfinden: [discovery-evidence-index.json](discovery-evidence-index.json), insbesondere `historical_control_reconciliation_2026_11_17`; Matrix: [implementation-traceability.json](implementation-traceability.json). Berichte sind datierte Belege, keine Livezustandsquelle.
- Lies aus großen Dokumenten nur den relevanten Abschnitt. Claims vor Änderungen in coordination abgleichen; Änderungen bestehender Arbeit erhalten. W1 Migration/Kostenabschluss gehört GitHub Copilot. `full_loop_accepted` bleibt false bis echte Abnahme.

## 2. Wiedergefundene Steuerung: historisch vs. heute belegt

[Historische Controller-/Frameworkmatrix](discovery-evidence-index.json) und [primärer Vergleich Oct 29/30 Git + Oct 30/Nov 7 Backups ↔ Desktop-Code](../archive/legacy_pre_pkg70/reports/historical-controller-framework-map-2026-11-13.json) markieren frühere Rust-/Python-Steuerpfade und offene Caller-/Outputverbindungen. [Storage-/Worker-/Jetson-/PC-/Bucket-Forensik](../archive/legacy_pre_pkg70/reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json) und [Jetson-Originalindex](../archive/legacy_pre_pkg70/reports/jetson-recovery-inventory-2026-11-13.json) sind historische Quellen, keine Behauptung aktiver alter Worker. Aktuelle lokale Codepräsenz siehe `rust_controller/`, Root-Crates `crates/`, `external_frameworks/`, `src/sui_audit_workflow/`; aktuelle Runtime nur nach frischer gezielter Prüfung behaupten. Buckets/remote Snapshots im obigen Abgleich nicht lokal erneut geprüft.

Historische Berichte vor PKG-70 sind im Archiv unter [archive/legacy_pre_pkg70/reports/](../archive/legacy_pre_pkg70/reports/) hinterlegt. Aktive Berichte und Abnahmen liegen in [docs/reports/](reports/) (u. a. [v11.8 Live-Verifikation](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json), [69 Deduplizierte Findings](reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json), [8-Frameworks & TreeTracer](reports/all-8-frameworks-multi-protocol-execution-and-treetracer-pocs-2026-11-15.json)).

> [!NOTE]
> **PDF-Provenienz & Downloads-Referenzwerke:**
> - Die PDF-Datei `audit bericht frameowrk funtkone.pdf` (`7,49 MB`, 31 Seiten) ist forensisch verifiziert als der **1:1 Microsoft Print-to-PDF-Export** von [`docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`](70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md) (`101 KB`, 676 Zeilen).
> - Das Master-Dokument `Optimierte Move-Verifikations- & Cloud-Pipeline.md` (`1,15 MB`, 1.067 Zeilen) definiert die kanonische PhD-Grade-Spezifikation für den geschlossenen Kognitionszyklus (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`), die 4D-Suchraumreduktion (`373.740` $\to$ `4.060` $\to$ `796`), das Pyth Hermes 4-Stufen Pull-Oracle Hot-Potato Injektionsmuster und das absorbierende 9-Zustände Markov-Modell.
> - Das Referenzdokument `SHADOW_COMBINATION_MASTER_REPORT.pdf` definiert die 20-Befunde-Kombinationsmatrix mit **`21.679` Gesamtkombinationen** (\$164,08M TVL-Risiko, 26 P1-Bounty-reife Kombinationen).
> - Sämtliche Umsetzungsdetails inkl. der drei **strikt getrennt geführten** Kùzu-Stores (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db` — gemäß `AGENTS.md §4.4` niemals vereinheitlicht/gleichgesetzt), der 8 Skry-Datalog-Kanten (`W1..W10`), der Cognee-ECL $\to$ UCB1-Bandit-Steuerung und der chirurgischen Vault-`07.11.`-Crate-Wiederherstellung sind im [Implementierungsplan v13](../implementation_plan.md) verankert.

> [!IMPORTANT]
> **HISTORISCHER SYSTEMZUSTAND (15.11.2026; Details und aktuelle Endpunkte dynamisch über [config/environments.json](../config/environments.json) auflösen):**
> 1. **BigQuery (Infrastruktur siehe `environments.json`):** 109 Tabellen/Views (`891.732` Zeilen, `96` Kernobjekte + `6` Graph-TVFs) inkl. `function_defect_eval_space` (`373.740` Zeilen), `combinatorics_4060_full` (`4.060`), `defect_triples_pareto_796` (`796`), `mathematical_markov_chain` (`9`), `dual_graph_nodes` (`4.749`), `dual_graph_edges` (`5.009`); `sui_security_graph` (`9.704` Zeilen).
> 2. **Cloud-VM & Controller:**
>    - Primäre Kùzu-DB wird **strikt getrennt** von `kuzu_cpg.db` und `kuzu_l2_db` (`movy_engine/kuzu_l2_db`, 8 Skry-Datalog-Kanten & `W1..W10` Cypher-Gewichte) geführt (`AGENTS.md`).
>    - Sophia III SQLite `asi_arch_memory.db` (Katalog aktuell in `advanced_domain_catalog.json`).
>    - Movy Snapshot-Corpora unter gesicherten Pfaden.
>    - PARALLAX HTTP/2 Tonic gRPC (`sui-fork-real`) Ports und Endpunkte dynamisch über [config/environments.json](../config/environments.json) auflösen.
>    - Rust-Crates & Movy-Worker: 28 bound Crates + `monitor`, Movy-Worker aktiv (`core_loop_accepted = true`).
> 3. **Graph-Knoten & Jetson (Netzwerk-Endpunkte via [config/environments.json](../config/environments.json)):**
>    - Neo4j hält Mission-, Defect- und Pattern-Knoten (0 Belobog-Verstöße).
>    - Jetson hält Kùzu-DB und Wissensspeicher; alle Invarianten sind verifiziert gerettet ([Archiv-Bericht](../archive/legacy_pre_pkg70/reports/phase1-jetson-rescue-2026-11-15.json)).

*[Historischer Abschnitt, Stand: 15. November 2026 — verbindlicher Gesamtstand siehe Kopfzeile & [Master §49](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121)].* Architekturgrundbuch ist der Master (`docs/00-MASTER-ARCHITECTURE-PLAN.md`); Betriebsstatus steht in `docs/progress.json`.

## 3. Kurzer Einstieg für Menschen und Agenten

1. [Fortschritt](progress.json) und [Aufgaben](coordination.json) lesen.
2. [Konten und Ressourcen](../config/environments.json) für jeden Cloudauftrag explizit auflösen.
3. [Worktrees](../WORKTREE_INDEX.json) und Ausgangscommit prüfen.
4. [Schnittstellen](../config/system-contracts.json), relevante Symbole und nur den benötigten Masterabschnitt lesen.

## 4. Architektur und vollständiger Funktionsvergleich

- [Master](00-MASTER-ARCHITECTURE-PLAN.md): aktueller Vorrangblock und Abschnitt 36; ältere Kapitel bleiben erhalten.
- [Ausführung und Koordination](00-EXECUTION-AND-COORDINATION.md): Frameworks, Graphen, Mathematik, Cloud und Abnahmen.
- [Historisch/aktuell: Funktionsvergleich](00-FUNCTION-RECONCILIATION.md) und [JSON](function-reconciliation.json).
- [Rust-/Movy-Spezifikation](09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md): historischer Anspruch, gegen Code und Lauf prüfen.
- [VM- und Datenflussaudit](70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md): Befunde mit ihrem jeweiligen Prüfzeitpunkt lesen.
- [Graphen und Domänenwissen](10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md).

## 5. Geprüfter Integrationsstand (datiert; keine heutige Liveprüfung)

Codebasis: `f02f654c4df9d8c237c7a3188d3d928f8be7d24c`. [Cloud-CI 43451979001](https://github.com/SHADOWBASAR/Shadow1/actions/runs/43451979001) erfolgreich: Python, Rust-Hauptworkspace, Controller und Movy-Adapter. Das belegt nicht den vollständigen nativen VM-Regelkreis. Azure-Abnahme dieses Standes bleibt offen.

## 6. Quellen, Zuständigkeit und historische Navigation

Cloud-Quellen, Service-Accounts und Datenziele werden dynamisch über [config/environments.json](../config/environments.json) und [config/gcp-targets.json](../config/gcp-targets.json) aufgelöst. Maßgeblich ist die Konfigurationsdatei, einschließlich Prüfdatum und Blockern. Migration und Abschaltung bleiben bei Copilot. W2/W4/W5 sind erst nach Übernahme tatsächlich besetzt.

Der [unveränderte frühere Hub](history/2026-11-13-before-reconciliation/00-NAVIGATION-HUB.md) bewahrt alte Verweise und Behauptungen. Seine Projektzuordnung, Testsummen, Finding-Zahlen, VM-IP und Leistungswerte sind historische Angaben. Keine pauschale Live-Zertifizierung daraus ableiten.

## 7. Datierte Liveberichte und wiedergefundener Funktionsbestand

Historische Berichte und Abnahmen (u. a. geschlossener Kognitionszyklus, VM-Rust-Tests, Movy-Worker, SMT/Prover) sind im Archiv unter [archive/legacy_pre_pkg70/reports/](../archive/legacy_pre_pkg70/reports/) und in [reports/](reports/) dokumentiert.

Originalberichte dauerhaft im VM- und Desktop-Shadow1; SHA256 geprüft.

[Jetson-/PC-Livebelege und gesicherte Quellen](../archive/legacy_pre_pkg70/reports/jetson-recovery-inventory-2026-11-13.json): Erstsystem an heutige Verträge anpassen, siehe Wiederherstellungsauftrag §4.

[Für Grok/Editoren veröffentlichte Wiederherstellungsquellen und Rohbelege](recovery-evidence/README.md).


### Planungsimport, Vollarchitektur (`Ebene 1–9` + `S1–S4`) und 6-Stufen-Ausführungsplan vom 24.11.2026 (`§0–§26`)

[Master-Ausführungsplan `§0–§26` (`PKG-28C → PKG-29..PKG-46`, 41 Atlas-/Proaktiv-Leontief-Dateien, HelixDB/ArcadeDB/LadybugDB/FalkorDB/TD-Hypergraph, 28+28 Rust-Adaption & Vertex AI + Foundry IQ + Kusto)](plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) · [Plan-Einleitung, Quellen & Lesereihenfolge](plans/antigravity-20261124/README.md) · [DevOps/GitHub-Wiki-Portal (`§1–§12`)](wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md) · [Implementierungsplan `§31.17`: Graphen, Datenfluss, Atlas/Leontief, Frameworks und Vergleichsabnahme](../implementation_plan.md#architecture-rebuild-comparison-20261124). Alle früheren Widersprüche (`#413/#417` vs. `§17–§19` sowie lose `P0..P4`-Bezeichnungen) sind in `§20–§26` ausdrücklich aufgelöst; maßgeblicher Live-Status bleibt `coordination.json#/current_execution` und `progress.json` (`full_loop_accepted = false` bis zur verifizierten Abnahme).


<a id="formal-research-review-20261124"></a>
### Recherchezugang: neue formale Methoden und Gesamtintegration, 24.11.2026

Für TGMS/TOKI/ReplaySCM/COAT, bitemporale Strukturrevision, Leontief-/HDC-Zahlen, konkrete Movy-Flags und offene Abnahmepakete direkt zu [implementation_plan.md §31.17.19](../implementation_plan.md#formal-structure-revision-review-20261124). Quellen und getrennte Codex-/Astra-/Router-Prüfungen: [Manifest](plans/antigravity-20261124/source-manifest.json), Schlüssel formal_methods_review_20261124. Ausführung weiter über current_execution; den umfangreichen Quelltext nicht als neue globale Regeldatei einlesen.

### Entwicklungs-CI und Projektsuche

- Azure DevOps verwendet aktuell [shadowfuck/shadow](https://dev.azure.com/shadowfuck/shadow). Pipeline 1 liest `azure-pipelines.yml` aus `SHADOWBASAR/Shadow1` auf `main`. Build 1 scheiterte bei der Agentenzuweisung im Pool Azure Pipelines. Die historischen Organisationslinks bleiben in den datierten Berichten nachvollziehbar.
- Für defensive Projektdokumentation und Entwicklungsnachweise dienen `config/index_allowlist.json` und die vorhandenen Generatoren unter `scripts/indexing/` als Ausgangspunkt. Veröffentlichte Einträge enthalten Git-Revision, Quellpfad und Zeilenbereich.
- Elastic Cloud ist als Suchziel vorgesehen. Endpoint und CI-Zugang gehören in die jeweilige Umgebungs- und Geheimnisverwaltung. Für einen ersten Suchindex eignen sich Projektnavigation, Schnittstellenschemata und freigegebene CI-Nachweise.


## SHADOW v25.0 (`PKG-128` / `STAGE-24`, 2026-12-20)
- **Stage:** [STAGE-24](plans/stages/STAGE-24-PKG-128-v25-0-dual-azure-spot-ssd-iq-openclaw.md) | **CAP44 § 44.10:** [CAP44](plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md) | **Backup/Graphen:** [BACKUP_AND_GRAPH_LOCATIONS_20261220.md](BACKUP_AND_GRAPH_LOCATIONS_20261220.md) | **OpenClaw:** [openclaw_handoff_20261220.md](../artifacts/openclaw_handoff_20261220.md)
- Dual-Azure Spot-SSD (`20.91.202.61` `swedencentral` + `48.217.232.252` `eastus`), Jetson Orin (`192.168.178.36`), Netzwerk-PC (`192.168.178.41`), 9 DBs/Memory, Foundry IQ (`aisearchshadow22220783ba`) & OpenClaw headless `openclaw-node.service` -> `:18789`. `E2=0`, `E3=0`, `full_loop_accepted=false`.


---

## Stand 2026-12-29 (PKG-161/162)

- [Master-Plan §63](00-MASTER-ARCHITECTURE-PLAN.md) – Observation-Triage 24/24, Busvertrag v27.0-pkg161, Evidence-Lanes, protokollgebundener Stateful-Oracle, atomare Reward-Phase, Ranker OFF.
- [Implementation-Plan Kapitel 57](../implementation_plan.md) – implementierungsgenauer Gegenpart.
- [README Stand 2026-12-29](../README.md) – Projektbaum, verifizierte Exitcodes, offene Punkte.
- [Bus-Vertrag](../schemas/sqlite_ipc_bus_8tables.sql) – versiongebundener Mirror der Rust-Quellwahrheit + Writer-Ownership.
- Tests: `tests/test_pkg161_observation_graph.py`, `tests/test_pkg161_coderabbit_triage.py`, `tests/test_pkg161_ipc_bus_schema_contract.py`, `tests/test_pkg161_cross_node_evidence_lanes.py`, `tests/test_pkg162_observation_ranker.py`, `tests/test_pkg162_ranker_integration_prep.py`.
- **Ersin5-Staging (2026-12-29, PKG162-ERSIN5-SSOT-SYNC):** Neue Ziel-VMs basar.ersin5 (Sub `f0378b3f-2882-43e9-97ee-c07cd45d0ae6`, RG `rg-shadow-prod`): VM1 `20.7.147.218`/`10.41.1.4` + VM2 `20.84.49.17`/`10.40.1.4`, je 8 vCPU/64 GiB/512-GiB-Boot, Cloud-Init done, Peering `Connected/FullyInSync`; Quellstaging `/srv/shadow/staging/pkg162-ersin5-20261229/repo` (HEAD `56d5a0b3` + 187 hashverifizierte Overlay-Dateien) auf beiden; **STAGING/kein GO** — verbindlicher Planzusatz [Runbook §6](reports/2026-12-29-ersin5-deployment-runbook.md) (kein Push/Produktivstart/Golden-Snapshot/Fabric-Deploy vor den Gates); alte VMs `57.162.26.130`/`135.222.208.253` gestoppt (Migrationsquelle, nicht ansprechen); Graph-Mirror LAN `.61`; ADO `basarers/shadow` kanonisch. [SSOT-Sync-Report](reports/2026-12-29-ersin5-ssot-sync.json) · [Test-Reanchor](reports/2026-12-29-pkg162-ssot-test-reanchor.json) · [Master §63.11](00-MASTER-ARCHITECTURE-PLAN.md#section-63-11-ersin5-staging).


---

<a id="stand-2026-12-30-pkg165"></a>
## Stand 2026-12-30 (PKG-163..165, T8-SSOT)

- **PKG-163** (abgeschlossen): Final-R2-Review + Fixes, Ersin5-Config-Reanchor — [Master §64.2](00-MASTER-ARCHITECTURE-PLAN.md#section-64-pkg165-ssot), [Berichte](reports/2026-12-30-pkg163-final-r2-review.json) · [Live-Platforms](reports/2026-12-30-pkg163-live-quality-platforms.json).
- **PKG-164** (Live-Movy-Suite): VM1-Unit-Familie `shadow-pkg164-*` (alle 10 Movy-Ops + Controller) per SSH gemessen 2026-12-30; keine separaten Report-Dateien (ehrliche Lücke).
- **PKG-165** (aktiv, Wave A, 10 Tracks): T8 = Doku-/SSOT-/Index-Parität durch shadow-indexer — [Master §64](00-MASTER-ARCHITECTURE-PLAN.md#section-64-pkg165-ssot) · [Implementierungsplan Kapitel 58](../implementation_plan.md#kapitel-58-pkg165-ssot) · [T8-Report](reports/2026-12-30-pkg165-t8-ssot.json).
- **Topologie (E1 2026-12-30, RC 0/0):** VM1 `20.7.147.218` (15 Units, 10 Movy-Ops, 11 Movy-Prozesse) · VM2 `20.84.49.17` (9 Units, 0 Movy, ADO-Agent `shadow-vm2-ersin5-ci` active/running) · Jetson `192.168.178.36` · LAN-PC `192.168.178.61` (Neo4j `:17687`/Cognee `:18011`); `/srv/shadow/prod/repo` + `shadow-env` offen (T6).
- **Quality-Plattformen:** ADO `basarersin5/shadow` · GitLab `shadow7780953/Shadow1` · SonarCloud EU `sonarcloud.io`/`shadowbasar-1` · CodeRabbit `SHADOWBASAR`/`shadow1-rust-python-env` · GitHub `SHADOWBASAR/Shadow1`.
- **Komponenten-Registrierung (TARGET T5):** `PonDeReplay`, `Verite`, `qFHRR`/`GHRR`, `ConformalHDC` — Master §64.3/Impl §58.3.
- **Grenzen:** `E2=0`, `E3=0`, `full_loop_accepted=false`, 0 Mainnet-TX; F-27/F-28; kein Commit/Push/Deploy durch T8; Cloud-Reindex erst nach Freeze (T9).
