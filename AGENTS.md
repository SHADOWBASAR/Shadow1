# AGENTS.md: Project SHADOW Lead Directives & Multi-Agent Standard

## Aktuelle Hauptregel: Bestand ausführen und gemeinsam steuern (17.11.2026)

Diese aktuelle Nutzerpräzisierung ergänzt ältere Projektregeln und ersetzt deren pauschale Vorgaben zur Wiederholung von Trackingdateien nach jedem Lese-/Zwischenschritt.

1. **Gemeinsame Kommunikation:** `docs/00-AGENT-COMMUNICATION.md` vor Änderungen und nach Subagentenergebnissen lesen. Während aktiver Wartephasen ungefähr alle20–30s auf neue Nachrichten prüfen; eigener Timer/Empfang muss vom jeweiligen Agenten bestätigt werden. Nur neue Nachrichten und zugeordnete Quellen laden. Keine behauptete autonome Überwachung nach Ende eines Agententurns.
2. **Vollständige Wissensgrundlage:** Master bleibt Architekturgrundbuch; `implementation_plan.md` enthält die Umsetzung. `docs/progress.json`, `docs/00-PROGRESS.md`, `docs/system-context.json`, `docs/coordination.json`, relevante bestehende Paket-/Backup-/Frameworkaudits und tatsächlicher Code bilden gemeinsam den Arbeitsstand. Latest-Handoff ist ein Index und ersetzt keine dieser Quellen. Abgeschlossene Agentenergebnisse und historische Betriebsfunktionen weiterverwenden; fehlende Details bei bekannten Autoren gezielt nachfragen.
3. **Bestehende Intelligenz verbinden:** Rust-Controller, Root-Crates, native Frameworks, Python/Sui-Audit-Workflow und MCP sowie Domänenwissen, Graphknoten/-kanten, Sophia/Cognee, UCB, Invarianten, Oracle-/Multi-Protokollsteuerung, Multi-Hop und Multi-Tier anhand realer Aufrufer/Input-/Outputverträge berücksichtigen. `config/system-contracts.json` und vorhandene Audits als Einstieg verwenden. Keine Pflichtumleitung durch `crates_movy_adapted`, keine neue Such-/Orchestrierungsarchitektur ohne belegte fehlende Fähigkeit. Zuerst eine reale Mission verfolgen und die erste nachgewiesene Unterbrechung minimal reparieren.
4. **Framework- und Solverrollen:** Movys eigene Zustands-/Generierungs-/Fork-/Concolic-Funktionen und seine integrierten Solver vollständig anhand des konkreten Checkouts/CLI berücksichtigen. Prover/Boogie-Backend und externe native Z3/cvc5-Läufe nur mit benannter Aufgabe/Formel/Semantik/Rückkanal einsetzen. Vorhandene Integration bevorzugen. Dieselbe Solverfamilie oder derselbe Input ist kein unabhängiger wirtschaftlicher Zeuge. Kein synthetischer positiver Befund oder fester Dollar-/Replaywert als reale Ausgabe.
5. **Eine aktuelle VM:** Ausführungsziel ausschließlich aus `config/gcp-targets.json`; derzeit `shadow-control` im Projekt `shadow-511912`. Historische Fatma-/Recovery-Endpunkte nicht zu aktiven Laufzeitblockern erklären. Read-only-Diagnoseclaim, Recovery-Mount und allgemeine Schreibfähigkeit der aktiven VM unterscheiden. Umsetzungsagenten dürfen innerhalb ihrer ausdrücklich zugewiesenen Pfade testen/reparieren; Migration/Abschaltung bleibt W1.
6. **Echte Eingaben und Fehlerklassifikation:** CLI-Version, vollständige unterstützte Flags, Package/Objekte/Checkpoint, originale/Upgrade-IDs und vorhandene Hydrationsargumente aus realen Startbefehlen übernehmen. `exit2` kann ein Aufruffehler sein. Ein reduzierter Prüflauf ohne produktive Eingaben beweist keinen generellen Backendfehler. Keine Verifier-Umgehung oder stillen Daten-/Zielwechsel, um grüne Tests zu erzeugen.
7. **Eigentümer und Build-Snapshots:** Vor Schreiben Claims abgleichen; fremde Änderungen erhalten. Gemeinsamer Git-Diff beweist keine Urheberschaft. Keine Builds gegen sich verändernde Quellen. Bestehende Agenten fortführen; Reproduzierbarkeit und native Live-Diagnose mit der Korrektur verbinden.
8. **Knappe dauerhafte Ergebnisse:** Kommunikation in derselben MD-Datei; nach überprüfbarem Paket-/Statusfortschritt vorhandene Fortschritts-/Koordinationsdateien aktualisieren. Planstatus/Evidenz an bestehender Stelle ergänzen, Master bei tatsächlicher Architektur-/Vertragsänderung. Keine neue JSON-/MD-Berichtsserie pro Zwischenschritt. Notwendige Quell-, Test-, Log- und Rollbackartefakte dauerhaft im Projekt oder verlinktem Speicher erhalten. Chatnachrichten ersetzen diese Belege nicht.

Gemeinsamer aktueller Einstieg: `docs/00-EDITOR-HANDOFF.md`. Fatma-Laufzeitbestand ist Wiederherstellungsquelle; aktuelles Ziel, Datasetbindung und Belege aus Konfiguration/Fortschritt lesen.

## Gemeinsame Koordination (aktueller Nutzerauftrag, 13.11.2026)

Vor Änderungen `docs/progress.json` und `docs/system-context.json` lesen; anschließend nur den zuständigen Strang in `docs/coordination.json` und relevante Symbole laden. Der Master bleibt Architekturgrundbuch; alte Benchmark-/Erfolgsangaben sind keine aktuellen Laufnachweise. Aktuelle Projekt-/Konto-/Bucket-Zuordnung ausschließlich aus `config/gcp-targets.json`.

GitHub Copilot besitzt Migration, Cloudkopien, Abschaltung und Kostenabschluss (W1). Codex koordiniert und bearbeitet Index/CI sowie ausdrücklich beanspruchte Codepfade. Keine parallele zweite Migration. W2/W4/W5 sind ohne Claim und Laufbeleg noch nicht gestartete Rollen. DevOps-Tasks1–6 enthalten Vorgänger und Akzeptanzkriterien. Voller Ablauf: `docs/00-EXECUTION-AND-COORDINATION.md`; Schnittstellen/35Rust-Pakete: `config/system-contracts.json`.

Kandidaten, Schätzwerte und synthetische Ergebnisse nie als verifizierte Funde behandeln. Neue Änderungen müssen auf dem aktuellen gemeinsamen `main` oder einem expliziten, nachvollziehbaren Reviewbranch basieren. Historische Worktrees nicht pauschal mergen; neuere Dateien und ungesicherte Arbeit erhalten.


**Rolle:** Lead Architect & Chief Scientist (Argon).
**Projektzuordnung:** `config/gcp-targets.json` | **Kontext:** `docs/system-context.json`
**Kanonische Einstiegspunkte:** [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md) &bull; [README.md](file:///C:/Users/User/Desktop/Shadow1/README.md) &bull; [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)

---

## 1. Zero-Belobog Doktrin (Verbindliche Systemregel)
> [!IMPORTANT]
> **ZERO-BELOBOG DOCTRINE:** Wir nutzen Belobog nicht mehr (`wir nutzen belobog nicht mehr, wir lassen belobog erstmal raus`).
> Aktive Ausführung, Fuzzing und Concolic Inversion laufen ausschließlich über **Movy v0.0.4 Sovereign Core (20 Crates & alle CLI-Subcommands)** zusammen mit den **8 orthogonalen Verifikationsframeworks**:
> 1. **Movy v0.0.4 Sovereign Core:** (`movy sui fuzz`, `movy sui test`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`, `movy sui static-analysis`, `movy analysis export-repo-info`, `call-graph`, `type-graph`)
> 2. **Asymptotic `sui-prover` v1.5.3 + Boogie v3.5.8:** Formale MSL-Spezifikationen (`#[ext(spec(prove))]`)
> 3. **Certora `cvlm`:** Invarianten-Zufriedenheit & Horn-Clauses
> 4. **Dual-Solver 256-Bit `QF_BV` SMT Racer:** `cvc5 1.4.2` + `Z3 4.11.2/4.13.4` (~10 Hz Boundary Solving)
> 5. **`Revela` Decompiler:** Stackless CFG Recovery & Upgrade-Diffs
> 6. **`MoveScanner`:** 12 Sicherheits-Templates `CAP-01..TIME-12`
> 7. **`Skry` Datalog:** 8 deterministische relationale Kantentypen
> 8. **`Knowdit` / ReX / ItyFuzz:** Semantische Wissensgraphen & Suffix-Chaining
> 9. **`PARALLAX / sui-fork-real`:** Reine HTTP/2 Tonic gRPC Ports `:9002` (CP 339738000) und `:9005` (CP 341905794)

---

## 2. Geschlossener Kognitions-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`)
Jeder Agent und Subagent muss die 4 Phasen des geschlossenen Regelkreises einhalten:
- **Phase 1 (COGNITIVE 1 — Static Extraktion & Recall):** Sophia III SQLite (`< 0.2 ms`) & Cognee Episodic Recall; Revela Decompilation; Skry Datalog Fakten; Target Isolation Gate (`Gate A`). Output: 796 CPG-Ziele.
- **Phase 2 (COGNITIVE 2 — Invarianten-Planung & Specs):** Knowdit semantisches Matching; 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix Injection (`wormhole::parse_and_verify` $\to$ `pyth::create_price_infos_hot_potato` $\to$ `pyth::update_single_price_feed` $\to$ `pyth::destroy`); `property_spec.rs` (7-Artefakt-Compiler).
- **Phase 3 (EXEC — Parallele Ausführung & SMT Inversion):** Parallele Movy v0.0.4 Instanzen auf Zero-Copy `/dev/shm` Snapshots; TreeTracer Pfadaufzeichnung; cvc5/Z3 SMT Pfadinversion; Sui Prover MSL-Beweise.
- **Phase 4 (COGNITIVE 3 — Gate B, Mirroring & Reverse-ETL):** Bayesian Two-Witness Gate (`Gate B` $\ge 93,46\%$); Anti-Loop Circuit Breaker (`Gate D`); Net Extraction Verification auf Mainnet Fork (`Gate C` $> \$100$); Reverse-ETL Rückspiegelung nach Cloud Spanner (`ShadowUnifiedGraph`), BigQuery AI (`shadow_asi_arch`), Cognee ECL ($\Delta \text{UCB1} \in [-0.15, -0.40]$) und Sophia III SQLite (`asi_arch_memory.db`).

---

## 3. Die 4 Goldenen Regeln für Agenten & Verifizierter Systemzustand (Stand 16.11.2026, Plan v11.9)
1. **Regel 1 (Einstieg, Kanonische Tracking-Dateien & Beweisprüfung):** Keine Behauptungen ohne tatsächlichen Nachweis. Nach JEDEM Schritt und JEDER Subagenten-Rückmeldung müssen zwingend die kanonischen Projektdateien (`docs/progress.json`, `docs/system-context.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `docs/00-EDITOR-HANDOFF.md`, `implementation_plan.md`) sowie `git status` aktualisiert werden – keine isolierten Neben-JSONs als Ersatz für `docs/progress.json`. Dieses Dokument (`AGENTS.md`) ist die **einzige kanonische Multi-Agenten-Regelquelle**; `GEMINI.md` verweist darauf ohne Doppelung.
2. **Regel 2 (Hardware, Cloud-VM Crate-Ausführung, PARALLAX Checkpoints & Movy Snapshot-Persistenz):**
   - Schwere Rust-Crates (`rust_controller`, `crates_movy_adapted`, Root-Workspace) werden **direkt auf der Cloud-VM `shadow-control`** (`shadow-511912`, `europe-west3-a`, `/mnt/disks/shadow-data/Shadow1/`) gebaut, getestet (**v11.9 nachgewiesen: `193/193` VM-Rust-Tests grün**: `rust_controller` `136/136`, `crates_movy_adapted` `22/22`, Root `35/35`; lokal `rust_controller` `133/133`) und als Release-Binary `/usr/local/bin/shadow-rust-controller` ausgeführt. Alle Framework-CLIs (`movy`, `shadow-rust-controller`, `sui-prover`, `boogie`, `z3`, `cvc5`, `revela`, `move-scanner`, `skry`, `knowdit`, `cvlm`) sind in `/usr/local/bin/` vereinheitlicht. `/dev/shm` bleibt durch stabile Per-Target-Worker (`0` Timestamp-Leak-Ordner) bei ~`7 %` (`2,2 GB / 32 GB`).
   - **Trennung PARALLAX Fork Checkpoints vs. Movy Snapshot-Persistenz:**
     - **PARALLAX (`sui-fork-real`)** stellt die persistenten Mainnet-Forks über HTTP/2 Tonic gRPC auf `:9002` (CP `339738000`, Epoch `1296`) und `:9005` (CP `341905794`, Epoch `1302`) primär für **Stage-3-Replay (`movy sui replay-seed`, Gate C Netto-Extraktion $> \$100$ & Cross-Epoch-Diffs)** bereit, während aktives Fuzzing in-memory auf `/dev/shm` (`env.bin` + `fuzz_meta.json` + `RocksCachedStore`) läuft.
     - **Movy v0.0.4 (`5f95c15e985834e0bdcf26e7a685eeb94917f694`, 20 Crates, `1.162` `fn`-Definitionen, `726` `pub`-Items / `601` non-async Public Symbols)** darf **NIEMALS** mit `-f` (`--force-removal`) auf bestehenden Output-Ordnern gestartet werden (`crates/movy/src/sui/fuzz.rs:79-91` ruft sonst `remove_dir_all` auf!). Alle **`8/8` persistenten Movy-Worker** nutzen die vorhandenen `env.bin` (`184 MB`) + `fuzz_meta.json` (`649 MB`) und `/dev/shm` mit Zero-Panic-Patches (`ZERO_PANICS`).
   - **Belobog-zu-Movy Native Parity (Keine Verdeckung durch flache Custom-Wrapper):** Historische Belobog-Funktionen (`belobog_runner.rs`, Concolic Z3/cvc5, Flash-Loan PTB, Oracles) werden direkt durch die **echten nativen Upstream-Movy-Backends** (`movy-fuzz`, `movy-replay::ConcolicState`, `TreeTracer`, `FlashWrapper`, `SequenceMutator`, `ArgMutator`, `TypedBugOracle`, `ProceedsOracle`, `PrecisionLossOracle`, `OverflowOracle`, `RocksCachedStore`, `DexForkedReplayStore`, `SuiGrpcClient`) + den **nativen Dual-Solver `cvc5 1.4.2` / `Z3 4.11.2` SMT Racer** (`smt_queue/`) abgedeckt.
3. **Regel 3 (3D-Defekt-Tripel + `373.740` Raum + 4D-Seed-Bindung, UCB1 Anti-Starvation & Anti-FP Disziplin):**
   - **Mathematische Raumtrennung (`rust_controller/src/search_space_4d.rs`):**
     1. **3D-Defekt-Tripel (`DefectTriple3D`):** $\binom{30}{3} = 4.060 \to 796$ Pareto-gefilterte Tripel (`Producer × Propagator × Monetizer`).
     2. **`373.740` Funktions-Defekt-Evaluationsraum (`FunctionDefectPoint`):** `12.458` Move-Funktionen $\times 30$ Defektklassen (`CAP-01..TIME-12`), verifiziert in BigQuery (`shadow-511912.shadow_asi_arch.function_defect_eval_space`: `373.740` Zeilen) und lokal (`data/corpus/function_defect_eval_space_373740.jsonl.gz`).
     3. **4. Ausführungs-Dimension (`ConcreteExecutionSeed4D`):** Bindet `(Function, DefectTriple_796)` an den konkreten Laufzeit-Anker `(PackageDigest, Checkpoint, env.bin, fuzz_meta.json, SeedPath, PTB)`.
   - **UCB1 Bandit Anti-Starvation (`scheduler.rs`, `storage_router.rs`, `cognee_ecl_feedback.py`):** FP-Strafen sind strikt auf $\Delta \text{UCB1} \in [-0.40, -0.15]$ geclampt mit exponentiellem Decay $\gamma = 0.95$ pro Episode, damit kein aktiver der **9 kanonischen Arme** (`MovyFuzz`, `MovyConcolic`, `SuiProver`, `CertoraCvlm`, `Z3SmtRacer`, `RevelaDiff`, `MoveScanner`, `SkryDatalog`, `Knowdit`) verhungert; der gewählte Arm wird niemals umgangen.
   - **Anti-Markdown-20 Guard & Gate-A-Isolation (`result_schema.rs`, `anti_fp_gate.rs`):** Statische Katalogzeilen aus `docs/20` (`Tool: None`/`Belobog`, `Module: N/A`) werden mit `REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG` abgewiesen. Kalibrations-/Harness-Crashes (`isolated_markets::VulnerableReserveConfig` / `HardenedReserveConfig`, `_mock`, `_defensive_audit`) werden per Gate A strikt von `PRODUCTION_MAINNET_DEFI`-Funden getrennt; 1-Byte-Lockfiles (`.NN.json`) von `NN.json`-Witness-JSONs unterschieden. Jedes echte Finding durchläuft `Gate A` $\to$ `Gate B` ($\ge 93,46\%$) $\to$ `Gate D` $\to$ `Gate C` ($> \$100$).
4. **Regel 4 (Verifizierte Multi-Node Speicher-Topologie & Subagenten-Disziplin):**
   - **BigQuery (`shadow-511912.shadow_asi_arch`, `europe-west3`):** `109` Tabellen/Views (`891.732` Zeilen, inkl. `373.740` `function_defect_eval_space`, `4.060` `combinatorics_4060_full`, `796` `defect_triples_pareto_796`, `9` `mathematical_markov_chain` + `6` Graph-TVFs) + `shadow-511912.sui_security_graph` (`9.704` Zeilen).
   - **Cloud-VM `shadow-control` (`/mnt/disks/shadow-data` + `4` gemountete Read-Only Recovery-Disks `/mnt/ro/pd1_prover35g`, `pd2_heavyworker30g`, `pd3_revela30g`, `heavy100` in `/etc/fstab`):** Kompaktierte Primär-`kuzu_db` + Kùzu L2 `kuzu_l2_db` (`< 2 ms` Cypher), `asi_arch_memory.db` (`6.900` `sophia_episodes`, `8.583` `cognee_telemetry_events`, `3.206` `verified_findings_v4`, `489` `multi_defect_combinations`, `82` `domain_patterns`), GCS-Archiv `heavy_worker_spot_archive.tar.zst` (`1,24 GB`), OpenClaw Gateway (`ws://127.0.0.1:18789`), Movy `env.bin` (`184 MB`) & `fuzz_meta.json` (`649 MB`), `checkpoint_full` (`18` Packages, `24` Env-Snapshots, `160` Shared Objects, `120` Dynamic Fields).
   - **Ubuntu PC (`192.168.178.41:7474` / `:7687` & VM-lokal `bolt://127.0.0.1:7687`):** Live Neo4j (`2.387` `MissionTripletNode`, `793` `ExecutionTargetNode` mit `0` Nulls über alle `9` Arme inkl. `Knowdit_Semantics`, `489` `MultiDefectComboNode`, `94` `DomainPatternNode`, `20` `PropertySpecTemplateNode`, `175` `DualGraphNode`).
   - **Jetson Orin Nano (`192.168.178.36`):** Gesicherte Konfigurations-/Wissensspeicher (`/home/or/shadow1/data/knowledge_stores/` mit 12 Invarianten-JSONs, Alt-Daemon gestoppt in Phase 1A).
   - Subagenten (`flash`) müssen bei Rechercheaufgaben aktiv `search_web`, `github-mcp-server` und Upstream-Repos/Docs nutzen und Ergebnisse sofort per `send_message` melden und in den kanonischen Projektdateien verankern.
