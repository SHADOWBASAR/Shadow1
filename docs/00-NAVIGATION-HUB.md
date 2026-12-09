<!-- SHADOW-MEMORY-AND-ROUTER-20261123 BEGIN -->
> **O(1) Anti-Compact Einstieg & Live-Status (`v17.0`, `2026-12-07`, `PKG-84..89` live auf 4-Knoten-Verbund `13d6ef3c`, 0 % Kürzung):**
> 0. **Aktueller Live- & Dispatch-Stand (`2026-12-07`, nächste Pakete ab `PKG-90` — maßgeblich vor historischen `21.11.`-Abschnitten unten):** [`docs/coordination.json#/current_execution`](coordination.json) · [`docs/progress.json`](progress.json) · [`AGENTS.md`](../AGENTS.md) · [`docs/00-AGENT-COMMUNICATION.md`](00-AGENT-COMMUNICATION.md) · [`scripts/ops/shadow_overwatch_status.py`](../scripts/ops/shadow_overwatch_status.py). **4-Knoten-Mesh live (`PKG-89`):** (1) **GCP `shadow-spot-control`** (`project-6edb9a2f-24f9-4dec-a8c`, `Ersin.basar@web.de`, `12 vCPU / 112 GiB` Spot, `RemoveIPC=no` + `linger` + `shadow-shm-hydrate.service`, `5/5` Units aktiv, `ctrl ab31658a...`, `[JetsonLeontiefReceipt]` `796/796`, `[FullForkPtbVerifier] bcs_len=461`), (2) **Azure `40.90.237.97`** (`ctrl 9e74c8cf...`, `sui-fork 1.85.2` `:9002/:9005` CP `341905794`, `:9101` `checkpoint="341905794"`, `24/24` Stores SHA-256 OK, `[JetsonLeontiefReceipt]` `796/796`, differenzierte `movy_control_*.json` `100..999` + `function_prior_order`, **`E2=0`, `E3=0`, `full_loop_accepted=false`**), (3) **Jetson Orin `192.168.178.36`** (5m-Timer auf `cp=341905794`, `29.196` CPG-Knoten, `MRR=0,9870`, SHA-256-Quittung `4b2f6887...`/`40b46510...` auf Azure + GCP), (4) **Ubuntu PC `192.168.178.41`** (Heavy Prover/Witness Worker).
> 1. **Modulare `CAP`-Kapitel (`Kapitel 32–39`, ersetzt langes Vollkontext-Lesen & bündelt `STAGE-1..18`):** [`docs/plans/sections/README.md`](plans/sections/README.md) ([`CAP32` Graphen/IPC](plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md) · [`CAP33` 14 Frameworks/28 Crates](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md) · [`CAP34` 8-Solver Leontief/Domäne](plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md) · [`CAP35` Rust/Python-Schnittstellen](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md) · [`CAP36` TGMS/TOKI/Anti-FP-Loop](plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md) · [`CAP37` Clean-Index/Worktrees/CI/Sonar](plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md) · [`CAP38` 4-Knoten-GCP12/Step-2C/WAL/Forensik](plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md) · [`CAP39` Boot-SHM/Jetson-Receipt/E1-E2-Gate](plans/sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md)) sowie [`implementation_plan.md`](../implementation_plan.md) (`Kapitel 1–39`).
> 2. **Sofort-Kontext nach `/compact` (`< 120` Zeilen):** [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) + [`config/environments.json`](../config/environments.json) + [`config/index_allowlist.json`](../config/index_allowlist.json).
> 3. **Gesamter Master (`§1–§49`, `4640` Zeilen) gezielt statt nur `ab Zeile 4000`:** Nutze [`docs/00-MASTER-INDEX.json`](00-MASTER-INDEX.json) und den [Master-Kopfrouter (`L1–L20`)](00-MASTER-ARCHITECTURE-PLAN.md#L1-L20) für Vision/Evolution/4-Maps/Atlas (`L21–L909`), 5 Wissensklassen & 8 Frameworks (`L910–L2152`), Mathematik/Leontief/UCB1/4D (`L2153–L2761`), Multi-Graph/CPG/Cloud (`L2762–L3679`) und Ist-Synthese `§49` (`L3680–L4640`).
> 4. **Cloud-Wissensabfrage & Portale:** Azure Cosmos DB (`shadow-memory-cosmos`, DB `agent-memory`), Azure AI Search / Foundry IQ (`shadow-memory-search`, Index `shadow-plan`, `1536`-d `text-embedding-3-small`), [DevOps/GitHub-Wiki-Portal](wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md), [PKG-28C Übergabe](reports/PKG-28C-SCHWARM-UEBERGABE.md) sowie [`shadow1_full_architecture_master_plan.md`](../shadow1_full_architecture_master_plan.md) (`§0–§35`).
> 5. [OpenClaw-Arbeitsaufträge](plans/openclaw/) enthalten die historischen Briefings. Der [Diagnosebericht vom 6. November](SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md) dokumentiert den damaligen Betrieb. Für heutige Aufgaben gilt der Koordinationszeiger oben.
> 6. Im [Codeindex](memory/WORKTREE_AST_AND_WIRING_INDEX.json) nennt `source_revision.commit` den Git-Stand beim Aufbau. Bei `worktree_dirty: true` gab es zusätzliche lokale Änderungen. Bei unbekannter Git-Herkunft stehen beide Werte auf `null`.
<!-- SHADOW-MEMORY-AND-ROUTER-20261123 END -->

<!-- SHADOW-CENTRAL-KNOWLEDGE-20261124 -->
**Zentrale Wissens-/Graphschicht und gemeinsamer Agentenzugriff:** [Implementierungsplan §31.17.15](../implementation_plan.md#central-knowledge-and-development-plane-20261124) führt Neo4j/weitere Alternativen, wenig maßgebliche Speicher, Code-/Datenflussabfragen, Foundry-Suche sowie Dev/CI/Staging/Produktion zusammen. Das ist ein Architekturvertrag; aktueller Ausführungsstand bleibt bei coordination/progress.
<!-- /SHADOW-CENTRAL-KNOWLEDGE-20261124 -->

# SHADOW — Navigation und Nachweisstand (Historische Baseline `21.11.2026`; aktueller Live-Stand siehe O(1)-Kopfblock `2026-12-05` & `docs/coordination.json#/current_execution`)

**[HISTORICAL 2026-11-21] Früherer Gesamtstand (`HEAD bd411f8`, ersetzt durch `PKG-73` / Azure `326bb815` im O(1)-Kopfblock oben):** [Master §49 Vollständige Synthese, Fehler & Fehlendes (`#master-synthesis-20261121`)](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) · [Wiederherstellungsvertrag A–J (`21.11.2026`)](../implementation_plan.md#restoration-evidence-contract) · [Gap- & Recovery-Map (`19.11.2026`)](reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json) · [Aktueller Dispatch (`EXECUTION-FIRST`)](00-EDITOR-HANDOFF.md#current-dispatch) · [`coordination.json#/current_execution`](coordination.json) · [`progress.json#/master_synthesis_and_execution_first_2026_11_21`](progress.json) · [`progress.json#/restoration_2026_11_21_1932`](progress.json) · [Progress MD](00-PROGRESS.md) · [`system-contracts.json`](../config/system-contracts.json).

**Abnahme- & Laufzeitstatus:** Historische V13/V14-P2.5-Kernabnahme auf `shadow-control` (`d34bcd9` / `d560b58`, VM-Checkout `/mnt/disks/shadow-data/Shadow1` aktuell auf `main` `a1a0df4` dirty, installiertes Controller-Binary `6039991f...`): **`core_loop_accepted = true`** (ausschließlich für die historischen 10 Referenzszenarien `S1–S10`; der am 21.11. gemeldete Owner-E2E-Fall ist unter `restoration_2026_11_21_1932` `local_readback_verified_current_e2e_unbound`, `vm_execution = false`), **`full_loop_accepted = false`** (`0` verifizierte `E3 > $100` Mainnet-Bounties). Alle 26 offenen Systembrüche (`F-01` bis `F-26`), die 36-Crates-Rationalisierung und die 12 sequenzierten 1-Schicht-Pakete (`PKG-01` bis `PKG-12`) sind verbindlich in [Master §49 (`#master-synthesis-20261121`)](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) verankert.

**Speicher-/Graph-Gesamtvertrag:** [Sophia, Cognee, Neo4j, Kuzu und verteilte Rollen](00-EDITOR-HANDOFF.md#knowledge-plane-contract). Aktuelle ARGON-Pakete R/J/V bestätigt; historische Worktreewerte vor Nutzung mit Git abgleichen.

<!-- SHADOW-MULTIEDITOR-POINTER -->
**Aktuelle Mehr-Editor-/Aufrufketten-Ergänzung:** [Implementierungsplan §31.14](../implementation_plan.md#multi-editor-callflow-20261118). Bestehende ARGON-Claims erhalten; tatsächliche Agentenanbindung prüfen; keine zusätzliche Runtimefreigabe aus Dokumentänderungen.

**Vollständiger Arbeitsvertrag:** [Architektur und Capability-Abnahmen](../implementation_plan.md#complete-architecture-contract); maschinenlesbar `config/system-contracts.json#/architecture_acceptance_contract`. Vor Paketstart Caller, konkrete Umgebung, gewählte Capability-IDs und erwarteten Nachweis benennen; Hauptagent prüft den Rücklauf.


<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Desktop-Integrationscheckout `C:/Users/User/Desktop/Shadow1`; auf der VM den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und config/gcp-targets.json verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter. Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke in bestehendem Progress an Lead zurückmelden.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


<!-- SHADOW-TASK-ROUTING BEGIN -->
<a id="task-routing"></a>
## Aufgaben direkt finden und Ergebnisse zurückführen
| Aufgabe | Gezielt lesen / prüfen | Dokumentieren |
|---|---|---|
| Neuer Chat | [Handoff](00-EDITOR-HANDOFF.md), system-context/session_bootstrap, progress/documentation_integration; Commit/Dirty prüfen | Bestehendes Paket bei echtem Fortschritt |
| Architektur & Zielbild (Python-Kognition + Rust/Movy) | [Master §49 (`#master-synthesis-20261121`)](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121), [Master §48](00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing), [Verträge](../config/system-contracts.json) | Geprüfte Architekturänderung durch Hauptagent |
| Sequenzierte Arbeitspakete (`STAGE-1..16`, `PKG-01..73`; historisch `PKG-01..12`) | [Stufen-Übersicht `STAGE-1..16`](plans/stages/README.md), [Aktueller Dispatch](00-EDITOR-HANDOFF.md#current-dispatch), [`coordination.json#/current_execution`](coordination.json), [Master §49.11](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-sequenced-packages) | 8-Glieder-Nachweis in `progress.json` / `00-PROGRESS.md` |
| Fehler, Fehlendes & Crate-Rationalisierung | [Master §49.7 Crates](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-crate-rationalization), [Master §49.10 Fehler F-01..F-26](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-errors-and-missing), [Gap-Map](reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json) | 1 Schicht, 1 Writer, 1 Test pro Paket (`PKG-01..PKG-12`) |
| Graphstrukturen & Mathematische Modelle | [Master §49.5 Graphen](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-graph-structures), [Master §49.6 Mathe](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-math-models), [Dok 06](06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md), [Dok 10 Dual-Graph](10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md), [Dok 12](12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md), [Dok 64](64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md) | Formel vs. Code-Implementierung, 8-Glieder-Beleg |
| Historische Rollen | [Befundindex](discovery-evidence-index.json): distributed_reports_20261031 und historical_control_reconciliation_2026_11_17 | Fundstelle, Zeitpunkt, Caller, Evidenzklasse |
| Movy/Python/Rust/Frameworks | [Funktionsverträge](../implementation_plan.md#source-recovery), relevantes Symbol | Echte Ausgabe, Lücke und Test |
| Kombination/Graph/Memory/Telemetrie | [TestsF1–T1](../implementation_plan.md#combination-tests) | Commit, Status, Artefakt, offener Teil |
| DevOps/Wiki/Codespaces/GitLab/Cloudwissen | [Master §49.9 Plattformen & Telemetrie](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-platforms-devops-telemetry), [Plattformzuordnung](../implementation_plan.md#platform-routing) | Job-/Indexrevision und Abnahme |
| Verwaiste Audits & Fachbibeln (`docs/reports/`, `47`, `64`, `67`, `paket-*`) | [Master §49.13.3 Register](00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-control-docs-and-orphans), [Dok 47](47_ESSENTIAL_3010_TO_0311_ARCHITECTURE_RUST_CONTROLLER_AND_FRAMEWORKS_BIBLE.md), [Dok 64](64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md), [Dok 67](67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md), [Paket A/B2](reports/paket-a-b2-movy-toolchain-and-8frameworks-2026-11-17.json), [Paket D](reports/paket-d-ops-reference-and-dr-acceptance-2026-11-17.json), [Paket E](reports/paket-e-ci-codespaces-devops-2026-11-17.json), [Paket 1](reports/paket1-hydrogen-storage-checkpoint-writer-manifest-2026-11-16.json), [Paket 2](reports/paket2-hydrogen-causal-integration-and-selection-shift-2026-11-17.json), [Paket 3](reports/paket3-verification-2026-11-17.json) | Revisionsgebundene Evidenzklasse (`E1`/`E2`/`E3`) |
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

**Aktiver Arbeitsauftrag:** Maßgeblich ist ausschließlich `docs/coordination.json#/current_execution` (Stand `2026-12-07`: `PKG-84..89` verifiziert auf `13d6ef3c` über Azure + GCP Spot + Jetson `cp=341905794`, `CAP32–CAP39`, `STAGE-1..18`; nächste Pakete ab **`PKG-90`**; einziger Coordinator: `shadow-coordinator`). Der frühere Owner-Override vom `21.11.2026` (`EXECUTION-FIRST-20261121`, [Wiederherstellungsvertrag A–J](../implementation_plan.md#restoration-evidence-contract), [Master §49 `#master-synthesis-20261121`](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121), historische Queue `PKG-01..PKG-12`), P3-Startsignale und ältere Direktiven bleiben als Nachweis erhalten.

**Originalbestand, neue Ergänzungen und bestehende Pakete gemeinsam bearbeiten:** [C-ARCHITECTURE-COMPLETE-20261117-01](00-AGENT-COMMUNICATION.md#complete-architecture-order). Dieser Gesamtauftrag bündelt die Quellen, bisherigen Reparaturen und VM-Abnahme; laufende Pakete erhalten, keine neue Pipeline und kein Neustart der Analyse.
<!-- SHADOW-TASK-ROUTING END -->


## 1. Schnellstart und Zuständigkeit

- Einstieg: [Kompakter Editor-Handoff](00-EDITOR-HANDOFF.md) → [Progress: aktueller Paket-/Nachweisstand](progress.json) → [Coordination: Owner/Claims](coordination.json) → [Kommunikationslog](00-AGENT-COMMUNICATION.md) (nur anhängen).
- Architektur: [Master-Architekturplan](00-MASTER-ARCHITECTURE-PLAN.md); Umsetzung: [implementation_plan.md v13](../implementation_plan.md); Verträge: [system-contracts.json](../config/system-contracts.json).
- Quellenfinden: [discovery-evidence-index.json](discovery-evidence-index.json), insbesondere `historical_control_reconciliation_2026_11_17`; Matrix: [implementation-traceability.json](implementation-traceability.json). Berichte sind datierte Belege, keine Livezustandsquelle.
- Lies aus großen Dokumenten nur den relevanten Abschnitt. Claims vor Änderungen in coordination abgleichen; Änderungen bestehender Arbeit erhalten. W1 Migration/Kostenabschluss gehört GitHub Copilot. `full_loop_accepted` bleibt false bis echte Abnahme.

## 2. Wiedergefundene Steuerung: historisch vs. heute belegt

[Historische Controller-/Frameworkmatrix](discovery-evidence-index.json) und [primärer Vergleich Oct 29/30 Git + Oct 30/Nov 7 Backups ↔ Desktop-Code](reports/historical-controller-framework-map-2026-11-13.json) markieren frühere Rust-/Python-Steuerpfade und offene Caller-/Outputverbindungen. [Storage-/Worker-/Jetson-/PC-/Bucket-Forensik](reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json) und [Jetson-Originalindex](reports/jetson-recovery-inventory-2026-11-13.json) sind historische Quellen, keine Behauptung aktiver alter Worker. Aktuelle lokale Codepräsenz siehe `rust_controller/`, Root-Crates `crates/`, `external_frameworks/`, `src/sui_audit_workflow/`; aktuelle Runtime nur nach frischer gezielter Prüfung behaupten. Buckets/remote Snapshots im obigen Abgleich nicht lokal erneut geprüft.



[v11.8 Live-Verifikation: Closed-Loop Episoden/Neo4j, 10 Hydrierte Movy-Worker, 4-Parallel SMT, Prover & Skry (16.11.2026)](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json) · [69 Deduplizierte Findings & PoCs](reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json) · [v11.7 Live Crash-Triage & 8 Frameworks](reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json) · [v11.6 Live-Verifikation: 208/208 VM-Rust-Tests & 8/8 Movy-Worker ZERO_PANICS (15.11.2026)](reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json) · [Gemeinsamer Editor-/KI-Stand auf main](00-EDITOR-HANDOFF.md) · [Phase 1A: Jetson 12-JSON Rescue & Orphan-Stop (15.11.2026)](reports/phase1-jetson-rescue-2026-11-15.json) · [Movy-vs-Belobog Crash-Forensik & 35 Rust-Manifeste (15.11.2026)](reports/movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json) · [Master W1–W6, N1–N10 & System-Contracts Abgleich (15.11.2026)](reports/master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json) · [AST/TreeTracer/MoveScanner/Skry Intelligence (15.11.2026)](reports/argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json) · [8-Framework Multi-Protokoll & TreeTracer PoCs (15.11.2026)](reports/all-8-frameworks-multi-protocol-execution-and-treetracer-pocs-2026-11-15.json) · [Soll/Ist/Nachweis Audit-Matrix (15.11.2026)](reports/soll-ist-nachweis-audit-matrix-2026-11-15.json) · [Movy Capability-Chain & Framework-Routing (15.11.2026)](reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json) · [Storage/Jetson/VM/Buckets Forensik (15.11.2026)](reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json) · [VM Storage, BigQuery 109-Tabellen & Rust-Crate Live-Bericht (15.11.2026)](reports/vm-full-storage-bq-and-crate-execution-2026-11-15.json) · [Phase 6: 80/80 VM-Rust-Tests & 8-Framework Closed-Loop (15.11.2026)](reports/phase6-vm-8framework-closed-loop-2026-11-15.json) · [Live CPU/RAM/Prozesse/Systemd & 5-Node Graph-Integritätsbericht (15.11.2026)](reports/live-diagnostics-cpu-ram-processes-graphs-2026-11-15.json) · [Phase 7 & 8: 6 BQ-TVFs, 5-Speicher-Ring, Prometheus & System-Index (15.11.2026)](reports/phase7-8-storage-ring-tvf-openclaw-2026-11-15.json) · `reports/web-github-mcp-movy-belobog-pyth-audit-2026-11-15.json` *(archiviert / lokal nicht vorhanden)* · `reports/downloads-and-00-docs-deep-extraction-2026-11-15.json` *(archiviert / lokal nicht vorhanden)* · [PARALLAX & Live-Loop Bericht (14.11.2026)](reports/vm-parallax-and-live-loop-2026-11-14.json) · [Wave-2 Report 1: Docs 06–15 Deep Gaps Audit (15.11.2026)](reports/audit-docs-06-to-15-deep-gaps-2026-11-15.json) · [Wave-2 Report 2: Real PoCs Validation Pipeline (15.11.2026)](reports/audit-real-pocs-validation-pipeline-2026-11-15.json) · [Wave-2 Report 3: Sui Audit & Jetson Data Map (15.11.2026)](reports/audit-data-map-sui-audit-and-jetson-2026-11-15.json) · [Wave-2 Report 4: Downloads/Desktop & Codex Worktree Diff (15.11.2026)](reports/downloads-desktop-postnov10-and-codex-diff-2026-11-15.json) · [Wave-2 Report 5: Live VM Kùzu, Neo4j & Movy Forensics (15.11.2026)](reports/live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json) · [Wave-2 Report 6: Cloud Spanner & DevOps Observability Debug (15.11.2026)](reports/cloud-spanner-devops-observability-debug-2026-11-15.json) · [Wave-2 Report 7: Fatma Backup & Shadow SCP RO Audit (15.11.2026)](reports/audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json).

> [!NOTE]
> **PDF-Provenienz & Downloads-Referenzwerke:**
> - Die PDF-Datei `audit bericht frameowrk funtkone.pdf` (`7,49 MB`, 31 Seiten) ist forensisch verifiziert als der **1:1 Microsoft Print-to-PDF-Export** von [`docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`](70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md) (`101 KB`, 676 Zeilen).
> - Das Master-Dokument `Optimierte Move-Verifikations- & Cloud-Pipeline.md` (`1,15 MB`, 1.067 Zeilen) definiert die kanonische PhD-Grade-Spezifikation für den geschlossenen Kognitionszyklus (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`), die 4D-Suchraumreduktion (`373.740` $\to$ `4.060` $\to$ `796`), das Pyth Hermes 4-Stufen Pull-Oracle Hot-Potato Injektionsmuster und das absorbierende 9-Zustände Markov-Modell.
> - Das Referenzdokument `SHADOW_COMBINATION_MASTER_REPORT.pdf` definiert die 20-Befunde-Kombinationsmatrix mit **`21.679` Gesamtkombinationen** (\$164,08M TVL-Risiko, 26 P1-Bounty-reife Kombinationen).
> - Sämtliche Umsetzungsdetails inkl. der drei **strikt getrennt geführten** Kùzu-Stores (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db` — gemäß `AGENTS.md §4.4` niemals vereinheitlicht/gleichgesetzt), der 8 Skry-Datalog-Kanten (`W1..W10`), der Cognee-ECL $\to$ UCB1-Bandit-Steuerung und der chirurgischen Vault-`07.11.`-Crate-Wiederherstellung sind im [Implementierungsplan v13](../implementation_plan.md) verankert.

> [!IMPORTANT]
> **HISTORISCHER SYSTEMZUSTAND (15.11.2026; aktueller V13-Live-Stand vom 19.11.2026 Revision `d34bcd9` siehe Kopfzeile oben — `12/12` kanonische Movy-Worker, `94` Patterns in `advanced_domain_catalog.json`, getrennt geführte Kùzu-Stores `kuzu_db` / `kuzu_cpg.db` / `kuzu_l2_db`):**
> 1. **BigQuery (`shadow-511912.shadow_asi_arch`, `europe-west3`):** **109 Tabellen/Views (`891.732` Zeilen, `96` Kernobjekte + `6` Graph-TVFs)** inkl. `function_defect_eval_space` (**`373.740` Zeilen**, lokal: `data/corpus/function_defect_eval_space_373740.jsonl.gz`), `combinatorics_4060_full` (**`4.060`**), `defect_triples_pareto_796` (**`796`**), `mathematical_markov_chain` (**`9`**), `dual_graph_nodes` (`4.749`), `dual_graph_edges` (`5.009`); `sui_security_graph` (**`9.704` Zeilen**).
> 2. **Cloud-VM `shadow-control` (`shadow-511912`, `europe-west3-a`, 12 vCPUs, 96,5 GB RAM, `/dev/shm` 32 GB, NVMe + 4 RO-Recovery-Disks `/mnt/ro/pd1..heavy100`):**
>    - Primäre Kùzu-DB `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` (historisch kompaktiert auf **`30,83 MB`**) wird **strikt getrennt** von `kuzu_cpg.db` und `kuzu_l2_db` (`movy_engine/kuzu_l2_db`, 8 Skry-Datalog-Kanten & `W1..W10` Cypher-Gewichte, V13 live `4.291` Nodes / `5.755` Kanten / `1.010` W1–W10-Treffer) geführt (`AGENTS.md §4.4`) + GCS `heavy_worker_spot_archive.tar.zst` (**`1,24 GB`**).
>    - Sophia III SQLite `asi_arch_memory.db` (Katalog aktuell **`94` `domain_patterns`** in `advanced_domain_catalog.json`; historischer 15.11.-Snapshot: `7,5 MB`, `6.105` `sophia_episodes`, `6.576` `cognee_telemetry_events`, `3.185` `verified_findings_v4`, `485` `multi_defect_combinations`, `75` `domain_patterns`, `0` ungeclampte `cognee_fp_penalties`).
>    - Movy Snapshot-Corpora unter `/mnt/disks/shadow-data/movy_runs/*/output_latest/`: **`184 MB` `env.bin`** (`CachedSnapshot`) & **`649 MB` `fuzz_meta.json`** (alle `24` `args.json` mit `"force_removal": false` gesichert).
>    - PARALLAX HTTP/2 Tonic gRPC (`sui-fork-real`) live auf `:9002` (CP `339738000`) und `:9005` (CP `341905794`).
>    - Rust-Crates & Movy-Worker: aktueller V13-Cutover `d34bcd9` (19.11.2026) fährt **`12/12` kanonische Movy-Worker aktiv** (`212/212` + `35/35` VM-Rust-Tests, `17/17` `movy-fuzz`, `core_loop_accepted=true`); der historische 15.11.-Snapshot belegte `208/208` VM-Rust-Tests und `8/8` Worker (`ZERO_PANICS`).
> 3. **Ubuntu PC (`192.168.178.41:7474` / `:7687`) & Jetson Orin Nano (`192.168.178.36`):**
>    - Neo4j (`/home/ff/neo4j/data`, **`776 MB`**) hält live **`2.119` Knoten** (`801` `MissionTripletNode`, `489` `MultiDefectComboNode`, `82` `DomainPatternNode`, `20` `PropertySpecTemplateNode`, `30` `DefectClassNode`) und **`456` Kanten** (**`0` Belobog-/Rule-9-Verstöße**).
>    - Jetson hält `/home/or/shadow1/data/memory/kuzu_db` (**`135,6 MB`**) + `sync_delta_log.jsonl` (**`125,6 MB`**) + 5 `knowledge_stores/`; der veraltete 30.10.-Daemon (`PID 684804`) ist gestoppt und alle `15` Dateien (`12` Invarianten-JSONs) aus `verifikationswissen/` sind mit 3-Wege-SHA256-Match nach Windows und `shadow-control` gerettet ([`phase1-jetson-rescue-2026-11-15.json`](reports/phase1-jetson-rescue-2026-11-15.json)).

*[Historischer Abschnitt, Stand: 15. November 2026 — verbindlicher Gesamtstand `21.11.2026` siehe Kopfzeile & [Master §49](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121)].* Architekturgrundbuch ist der Master (`docs/00-MASTER-ARCHITECTURE-PLAN.md`); Betriebsstatus steht in `docs/progress.json`.

## 3. Kurzer Einstieg für Menschen und Agenten

1. [Fortschritt](progress.json) und [Aufgaben](coordination.json) lesen.
2. [Konten und Ressourcen](../config/gcp-targets.json) für jeden Cloudauftrag explizit auflösen.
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

Fatma-Quelle: `shadow-9cd16-513712`; Protonmail-Datenziel: `shadow-511912`; geplante Ersin-Ausführung: `famous-analyzer-512614-f4`. Maßgeblich ist die Konfigurationsdatei, einschließlich Prüfdatum und Blockern. Migration und Abschaltung bleiben bei Copilot. W2/W4/W5 sind erst nach Übernahme tatsächlich besetzt.

Der [unveränderte frühere Hub](history/2026-11-13-before-reconciliation/00-NAVIGATION-HUB.md) bewahrt alte Verweise und Behauptungen. Seine Projektzuordnung, Testsummen, Finding-Zahlen, VM-IP und Leistungswerte sind historische Angaben. Keine pauschale Live-Zertifizierung daraus ableiten.

## 7. Datierte Liveberichte und wiedergefundener Funktionsbestand

[Plan v11.8: Closed-Loop Episoden/Neo4j (`6.798`/`7.992`/`3.206`, `9.236` Knoten), `10` Hydrierte Movy-Worker (`52,7 GB` RAM / `29 GB` `/dev/shm`), `4`-Parallel SMT (`18.624` Races), `cetus_clmm_specs` Prover & `skry` (`15`/`22` Fact-Dateien)](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json) · [Plan v11.7: Live Crash-Forensik (`5.164` Witnesses), 8 Frameworks in `/usr/local/bin/`, CPU/RAM/SHM & OpenClaw Cognitive Audit](reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json) · [Plan v11.6: Vollständige Cloud-VM Unifikation (`208/208` Rust-Tests, `8/8` Worker `ZERO_PANICS`)](reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json).

[VM-Canary: Berichte und Logs](reports/live-canary-2026-11-13/README.md) · [Vault-Quellvergleich](reports/recovery-source-comparison-2026-11-13.json). Originalberichte dauerhaft im VM- und Desktop-Shadow1; SHA256 geprüft.

[Jetson-/PC-Livebelege und gesicherte Quellen](reports/jetson-recovery-inventory-2026-11-13.json): Erstsystem an heutige Verträge anpassen, siehe Wiederherstellungsauftrag §4.

[Für Grok/Editoren veröffentlichte Wiederherstellungsquellen und Rohbelege](recovery-evidence/README.md).


### Planungsimport, Vollarchitektur (`Ebene 1–9` + `S1–S4`) und 6-Stufen-Ausführungsplan vom 24.11.2026 (`§0–§26`)

[Master-Ausführungsplan `§0–§26` (`PKG-28C → PKG-29..PKG-46`, 41 Atlas-/Proaktiv-Leontief-Dateien, HelixDB/ArcadeDB/LadybugDB/FalkorDB/TD-Hypergraph, 28+28 Rust-Adaption & Vertex AI + Foundry IQ + Kusto)](plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) · [Plan-Einleitung, Quellen & Lesereihenfolge](plans/antigravity-20261124/README.md) · [DevOps/GitHub-Wiki-Portal (`§1–§12`)](wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md) · [Implementierungsplan `§31.17`: Graphen, Datenfluss, Atlas/Leontief, Frameworks und Vergleichsabnahme](../implementation_plan.md#architecture-rebuild-comparison-20261124). Alle früheren Widersprüche (`#413/#417` vs. `§17–§19` sowie lose `P0..P4`-Bezeichnungen) sind in `§20–§26` ausdrücklich aufgelöst; maßgeblicher Live-Status bleibt `coordination.json#/current_execution` und `progress.json` (`full_loop_accepted = false` bis zur verifizierten Abnahme).


<a id="formal-research-review-20261124"></a>
### Recherchezugang: neue formale Methoden und Gesamtintegration, 24.11.2026

Für TGMS/TOKI/ReplaySCM/COAT, bitemporale Strukturrevision, Leontief-/HDC-Zahlen, konkrete Movy-Flags und offene Abnahmepakete direkt zu [implementation_plan.md §31.17.19](../implementation_plan.md#formal-structure-revision-review-20261124). Quellen und getrennte Codex-/Astra-/Router-Prüfungen: [Manifest](plans/antigravity-20261124/source-manifest.json), Schlüssel formal_methods_review_20261124. Ausführung weiter über current_execution; den umfangreichen Quelltext nicht als neue globale Regeldatei einlesen.
