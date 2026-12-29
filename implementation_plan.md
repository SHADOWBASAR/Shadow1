# PROJECT SHADOW — Kanonischer Master-Implementierungs-, Forschungsengine-, Read-Back-Graph-, 14-Framework-, 8-Solver-Leontief-, TGMS/TOKI-Validierungs- & Clean-Worktree/CI-Ausführungsplan (v15.0 — Kapitel 1 bis Kapitel 37 Vollständig)

<!-- SHADOW-LIVE-STATUS-ROUTER-20261227 BEGIN -->
> [!IMPORTANT]
> **Aktueller Vorrang-Router (`Stand 2026-12-29`, korrigiert durch shadow-framework-engineer per Owner-Order; 0 % Kürzung der historischen Kapitel `1–37`):**
> - **Aktive 4-Node-Topologie (`config/azure-targets.json` + `config/environments.json`):** Azure Primary **`57.162.26.130`** (`shadow-vm1`, azure_primary_multirole), Azure Secondary **`135.222.208.253`** (`shadow-vm2`, azure_heavy_verifier), Edge-GPU Jetson Orin **`192.168.178.36`** (`CUDA 13.2`), LAN-PC **`192.168.178.61`** (aktualisiert von `.41`; Docker Neo4j `:17687` & Cognee `:18011`). Frühere GCP-/Azure-Angaben im historischen Dokumentrumpf (`shadow-511912`, `34.*`, `40.90.237.97`, `20.91.202.61`, `48.217.232.252`, `20.83.33.78`, `192.168.178.41`) bleiben als historische Nachweise unverändert, sind aber keine aktiven Deployziele.
> - **Aktiver Graph-, Gedächtnis- & Verifikations-Stack:** Primärer L2-Graph ist **LadybugDB v0.24** (`ladybug_cpg_v27.lbug` + `lbug_l2_w1_w10.arrow` `W1..W10`; **`W11` OFFEN**; Kùzu read-only archiviert per `F-28`) im geschlossenen Verbund mit **Sophia III** (`asi_arch_memory.db`), **Cognee ECL** (`cognee_feedback.json`), **HelixDB** (`helix_graph_vector.sqlite3`), **PUMA** (`move_rules.metta`), **Graphnosis** (`graphnosis.gai`), **Neo4j L3 Dual-Graph** und **BigQuery-Mirrors** (`373.740` + `5` Knowledge Stores); Verifikation über `Movy v0.0.4`, `Triple-SMT (Z3+cvc5+Bitwuzla)`, `sui-prover/Boogie`, `Skry`, `Revela`, `MoveScanner`, `Knowdit` und `PARALLAX :9002/:9005/:9006` (`sui.rpc.v2`).
> - **Integration `Rxsb8Y6juf4L` / `v29.1` & offene Schwerpunkt-Lücken (`PKG-159`+, `Shadow1-openclaw-wt` @ `de3307f6`, PKG-160/161 uncommitted):** (1) Defektcluster `A1–F5` / `W1–W11` → quellgeprüfte CLI-Super-Arm-Matrix; (2) `CFG_NEXT`, `DATA_DEP`, `TAINT_*`, `UPGRADED_FROM` + kognitive Knoten in LadybugDB füllen (`W2`/`W9` stärken); (3) Pfad-Split `/opt/shadow/current/data/memory/` vs. `/srv/shadow/prod/data/memory/` auflösen; (4) `sui-prover` Move-2024-Specs, konkrete Shared-Object-/Coin-PTB-Synthese (`:9002` vs. `:9006`) und Testnet-PoC-Pfad (HackenProof).
> - **Kanonische Live-Anker:** [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) · [`docs/00-MASTER-INDEX.json`](docs/00-MASTER-INDEX.json) · [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json) · [`docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md`](docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md). **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX.**
<!-- SHADOW-LIVE-STATUS-ROUTER-20261227 END -->

> **Hinweis zur Planfassung (PKG-74):** Kanonische Fassung = diese Desktop-Datei; Gate-Worktree-Fassung unterscheidet sich nur durch CRLF/LF; historische v13.0 (Kap. 1–31) unter docs/plans/history/implementation_plan_v13.0_ch1-31.md; Navigation über docs/00-CAPABILITY-TRACE-INDEX.md und CAP32–CAP37; Großbehauptungen (z. B. 38 Mrd. Belobog-Instruktionen) sind unbelegt, siehe Audit-Bericht (docs/reports/2026-12-06-capability-recovery-audit.md).

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**O(1)-Einstiegs-Router für KI-Agenten, Editoren & OpenClaw (`Stand 2026-11-30`, `v15.0`, **`0` Vollkontext-Zwang**):**
Kein Spezialist und kein Editor-Agent muss dieses `> 900 KB`-Gesamtdokument komplett in das Kontextfenster laden! Nutze gezielt diese kanonischen O(1)-Einstiege:
1. **Modulare Einzelkapitel (`Kapitel 32–37`, konsolidiert mit `00-MASTER`, `shadow1_full`, `docs/06+13` & allen `STAGE-1..16`):** [`docs/plans/sections/README.md`](docs/plans/sections/README.md) $\longrightarrow$
   - **[Kapitel 32 — Schlanke Read-Back-Graphen (`Tier A/B` vs. `Tier C`), Alle `9` Graph-Schemata & Arrow/WAL-Bus](docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md)** (`Kùzu + move.so`, `Sophia/Cognee`, `DuckPGQ`, `4096-Bit HDC`, `Neo4j`, `BigQuery`)
   - **[Kapitel 33 — Wofür alle `14` `external_frameworks` dienen, Inter-Framework-Handoffs, `Movy` `10` Subcommands & `28` Crates](docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)** (`Revela -> Skry/Knowdit -> Movy <-> Prover/Z3/cvc5 -> PARALLAX`)
   - **[Kapitel 34 — Mathematik (`docs/06` Markov $S_0..S_8$, `8` Solver inkl. `8`-Subset-Synergie) & Cybersecurity-Wissen (`373.740`)](docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md)** (`Primal/Adjoint`, `Supra-DIIM`, `Eisenberg-Noe`, `Woodbury`, `Max-Plus`, `Sheaf`, `Shapley/Banzhaf`, `Jetson 7,31 GiB`)
   - **[Kapitel 35 — Wofür jedes Modul/Crate/Adapter dient (`rust_controller` `28` `.rs`, `28+6` Crates, `sui_audit` `26` `.py`, `41` Atlas & `OpenClaw :18790`)](docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)** (`gpt-6.2-astra --thinking ultra` & `model-router`)
   - **[Kapitel 36 — Geschlossene Validierungs- & Anti-FP-Loop (`TGMS` + gehärtetes `TOKI` + `ReplaySCM` + `8-Regel Φ_filter` + P0-Schließung)](docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md)** (`verify_artifact_bytes_sha256`, `NonVacuity`, `E1 != E2 != E3`)
   - **[Kapitel 37 — `15`-Ordner Clean-Index, Archiv-Ordnung, `>100 MB` Git-Entflechtung, 6-Zonen-Worktrees, Dependencies & 6-Stufen GitHub/GitLab/SonarQube-Tests](docs/plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md)** (`STAGE-1..16` / `PKG-01..71` vollständig überführt)
2. **Zentrale Konfigurationen & Schemata:** [`config/index_allowlist.json`](config/index_allowlist.json) (`15` Kernordner) &bull; [`config/environments.json`](config/environments.json) (`DEVELOPMENT != DEBUG != GATE_AND_CI != STAGING != PRODUCTION`) &bull; [`schemas/README.md`](schemas/README.md) (`6` Verträge) &bull; [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) &bull; [`docs/coordination.json#/current_execution`](docs/coordination.json).
3. **Ungekürzte Vollarchitektur-Bücher (`100 %` erhalten):** [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](docs/00-MASTER-ARCHITECTURE-PLAN.md) ([`docs/00-MASTER-INDEX.json`](docs/00-MASTER-INDEX.json)), [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§0–§35`) und alle historischen Kapitel `1–31` in diesem Dokument.
<!-- SHADOW-SINGLE-DISPATCH END -->

> [!IMPORTANT]
> **Verbindliche Zusammenführung & Architekturtreue (v11.2 / Master §49):** Dieser Implementierungsplan bestimmt die aktuellen Umsetzungsschritte innerhalb der Gesamtarchitektur ([`00-MASTER-ARCHITECTURE-PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) §1–§49 inkl. [`#master-synthesis-20261121`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121), [`00-NAVIGATION-HUB.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-NAVIGATION-HUB.md), [`00-EXECUTION-AND-COORDINATION.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-EXECUTION-AND-COORDINATION.md), [`00-RECOVERY-PRIORITY.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-RECOVERY-PRIORITY.md), [`coordination.json`](file:///c:/Users/User/Desktop/Shadow1/docs/coordination.json), [`system-contracts.json`](file:///c:/Users/User/Desktop/Shadow1/config/system-contracts.json), [`docs/06`](file:///c:/Users/User/Desktop/Shadow1/docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md), [`docs/10`](file:///c:/Users/User/Desktop/Shadow1/docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md), [`docs/11`](file:///c:/Users/User/Desktop/Shadow1/docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md), [`docs/13`](file:///c:/Users/User/Desktop/Shadow1/docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md), [`docs/23`](file:///c:/Users/User/Desktop/Shadow1/docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md)).
> - **Strikte Zurückweisung von `ALL_56_VERIFIED_FINDINGS.json` und Stellvertretergrößen:** Die historische Datei `ALL_56_VERIFIED_FINDINGS.json` ist **falsch und ungültig** (enthält statische Katalogzeilen aus `docs/20` ohne Tool-Zeugen [`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`], verworfene `balance::join`-Lints [`Rule 8`] und lokale Kalibrier-Mocks [`Gate A`]). Ebenso gelten bloße Dateigrößen (`env.bin > 5 MB`), das Kopieren eines Cetus-Snapshots auf fremde Protokolle, ungeprüfte Seed-Dateizahlen in `corpus/` oder hohe CPU-/RAM-Werte **niemals** als Qualitäts- oder Funktionsnachweis.
> - **Kernleitidee:** Project SHADOW ist nicht bloß ein verdrahteter Rust-Controller, sondern eine **Sui-Move-spezifische autonome Sicherheitsforschungsengine**, die Domänenwissen in typgültige, zustandsabhängige, widerlegbare Sui-Move-Hypothesen übersetzt, Solver (`Z3`/`cvc5`) bereits als aktiven Planungsbaustein nutzt, die 8 orthogonalen Frameworks gezielt kombiniert und aus Gegenbeispielen ihre Suchstrategie im Dual-Circle (Innerer vs. Äußerer Kreis) ohne Selbsttäuschung verbessert.

**Aktives Zielkonto & Cloud-Projekt (`config/gcp-targets.json`):** `silaeren2018@protonmail.com` $\longrightarrow$ **`shadow-511912`** (`europe-west3`)  
**Lokaler Projekt-Workspace:** [`c:/Users/User/Desktop/Shadow1`](file:///c:/Users/User/Desktop/Shadow1)  
**Autoritative Referenzdokumente:** [`00-MASTER-ARCHITECTURE-PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) &bull; [`00-NAVIGATION-HUB.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-NAVIGATION-HUB.md) &bull; [`00-EXECUTION-AND-COORDINATION.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-EXECUTION-AND-COORDINATION.md) &bull; [`00-RECOVERY-PRIORITY.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-RECOVERY-PRIORITY.md) &bull; [`00-EDITOR-HANDOFF.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-EDITOR-HANDOFF.md) &bull; [`00-TAGESSTATUS-UND-FEHLER-LEDGER.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-TAGESSTATUS-UND-FEHLER-LEDGER.md) &bull; [`00-STATUS-UND-TOKENBERICHT-2026-11-13.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-STATUS-UND-TOKENBERICHT-2026-11-13.md) &bull; [`00-MASTER-EXTENSION-PLAN-v1.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-EXTENSION-PLAN-v1.md) &bull; [`docs/06`](file:///c:/Users/User/Desktop/Shadow1/docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md) &bull; [`docs/10`](file:///c:/Users/User/Desktop/Shadow1/docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md) &bull; [`docs/11`](file:///c:/Users/User/Desktop/Shadow1/docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md) &bull; [`docs/13`](file:///c:/Users/User/Desktop/Shadow1/docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md) &bull; [`docs/23`](file:///c:/Users/User/Desktop/Shadow1/docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md) &bull; [`implementation-traceability.json`](file:///c:/Users/User/Desktop/Shadow1/docs/implementation-traceability.json) &bull; [`function-reconciliation.json`](file:///c:/Users/User/Desktop/Shadow1/docs/function-reconciliation.json)  
**Verbindliche Forensik-Berichte (15.11.2026 — Welle 1 & Welle 2):** [`soll-ist-nachweis-audit-matrix-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/soll-ist-nachweis-audit-matrix-2026-11-15.json) &bull; [`movy-capability-chain-and-framework-routing-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json) &bull; [`storage-jetson-vm-buckets-historical-forensics-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json) &bull; [`movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json) &bull; [`master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json) &bull; [`argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json) &bull; [`all-8-frameworks-multi-protocol-execution-and-treetracer-pocs-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/all-8-frameworks-multi-protocol-execution-and-treetracer-pocs-2026-11-15.json) &bull; [`audit-docs-06-to-15-deep-gaps-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-docs-06-to-15-deep-gaps-2026-11-15.json) &bull; [`audit-real-pocs-validation-pipeline-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-real-pocs-validation-pipeline-2026-11-15.json) &bull; [`audit-data-map-sui-audit-and-jetson-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-data-map-sui-audit-and-jetson-2026-11-15.json) &bull; [`downloads-desktop-postnov10-and-codex-diff-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/downloads-desktop-postnov10-and-codex-diff-2026-11-15.json) &bull; [`live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json) &bull; [`cloud-spanner-devops-observability-debug-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/cloud-spanner-devops-observability-debug-2026-11-15.json) &bull; [`audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json)  
**Verbindliche Systemdoktrin:** **100 % ZERO-BELOBOG im produktiven Ausführungskern** — Aktive Ausführung über **Movy v0.0.4 Sovereign Core** + **8 orthogonale Verifikationsframeworks** (wobei funktionierende historische Belobog-Seeds als reiner **Read-Only-Kalibrier- und Vergleichsbestand** erhalten bleiben).

---

## Inhaltsverzeichnis (Kapitel- & Paragraphen-Struktur — `Kapitel 1` bis `Kapitel 37`)

- **[Kapitel 1: Einleitung, Forensischer Medien-Abgleich & Koordinations-Leitplanken](#kapitel-1-einleitung-forensischer-medien-abgleich--koordinations-leitplanken)** (`§ 1.1` bis `§ 1.3`)
- **[Kapitel 2: Rigorose Mathematische Fehler-Diagnose & Exakte Korrektur aller Berechnungsfunktionen](#kapitel-2-rigorose-mathematische-fehler-diagnose--exakte-korrektur-aller-berechnungsfunktionen)** (`§ 2.1` bis `§ 2.5`)
- **[Kapitel 3: Vollständige Aktivierung von Movy v0.0.4 & der 8 Orthogonalen Frameworks (Zero-Belobog)](#kapitel-3-vollständige-aktivierung-von-movy-v004-10-workspace-crates--20-logische-subsysteme--der-8-orthogonalen-frameworks-zero-belobog)** (`§ 3.1` bis `§ 3.3`)
- **[Kapitel 4: Multi-Tier Graphen (Kùzu L2, Neo4j 5.26+ L3, Spanner, BigQuery ISO GQL), Domänenwissen (`DOM-001..075`) & Invarianten-Compiler](#kapitel-4-multi-tier-graphen-kùzu-l2-neo4j-526-l3-spanner-bigquery-iso-gql-domänenwissen-dom-001075--invarianten-compiler)** (`§ 4.1` bis `§ 4.4`)
- **[Kapitel 5: Phasenweiser Ausführungs-, Debug-, Unit-Test- & Live-Telemetrie-Plan](#kapitel-5-phasenweiser-ausführungs--debug--unit-test---live-telemetrie-plan)** (`§ 5.1` bis `§ 5.6`)
- **[Kapitel 6: Verbindliche Umsetzung v10.1 — Wiederherstellung und verteilte Rollen](#kapitel-6-verbindliche-umsetzung-v101--wiederherstellung-und-verteilte-rollen)** (`§ 6.1` bis `§ 6.7`)
- **[Kapitel 7: Forensisch Verifizierte 5-Knoten-Topologie, 601/611 Movy-Symbole, Wormhole/Pyth-5-Arg Fix & 8-Phasen-Abnahme](#kapitel-7-forensisch-verifizierte-5-knoten-topologie-601-movy-symbole-wormholepyth-5-arg-fix--8-phasen-abnahme-stand-15112026)** (`§ 7.1` bis `§ 7.5`)
- **[Kapitel 8: Hierarchische Argon / Carbon / Hydrogen -> Flash-High Multi-Agenten-Steuerung, Automatisierte DevOps/Codespaces/GitHub Code-Indexierung & Vollständige 00-Dokumenten-Matrix](#kapitel-8-hierarchische-argon--carbon--hydrogen-to-flash-high-multi-agenten-steuerung-automatisierte-devopscodespacesgithub-code-indexierung--vollständige-00-dokumenten-matrix)** (`§ 8.1` bis `§ 8.5`)
- **[Kapitel 9: Autonome Kognitive Entdeckung Unbekannter & Nicht-Gefixter Multi-Protokoll-/Oracle-Kombinationen (`tree-sitter-move` AST × `Skry` Datalog × `MoveScanner` × `Movy TreeTracer` × Cyber-Quellen × Reproduktions-Validierung)](#kapitel-9-autonome-kognitive-entdeckung-unbekannter--nicht-gefixter-multi-protokoll-oracle-kombinationen-tree-sitter-move-ast--skry-datalog--movescanner--movy-treetracer--cyber-quellen--reproduktions-validierung)** (`§ 9.1` bis `§ 9.4`)
- **[Kapitel 10: Zero-Copy IPC (`get_as_arrow`), Tonic HTTP/2 gRPC & Korrektur früherer Stellvertreter-Annahmen](#kapitel-10-zero-copy-ipc-get_as_arrow-tonic-http2-grpc--korrektur-früherer-stellvertreter-annahmen-15112026)** (`§ 10.1` bis `§ 10.4`)
- **[Kapitel 11: Zustandsmanifest statt 5-MB-Zwang/Cetus-Kopie, 8-Stufige Seed-Zulassungsstrecke & Begrenzter Ops-Watchdog](#kapitel-11-zustandsmanifest-statt-5-mb-zwangcetus-kopie-8-stufige-seed-zulassungsstrecke--begrenzter-ops-watchdog)** (`§ 11.1` bis `§ 11.4`)
- **[Kapitel 12: Die Sui-Move-Spezifische Autonome Sicherheitsforschungsengine (7 Kernfähigkeiten, Suchgrammatik, Solver als Planungsbaustein, 6-Rollen-Forschungsschwarm & ASI-Arch Dual-Circle)](#kapitel-12-die-sui-move-spezifische-autonome-sicherheitsforschungsengine-7-kernfähigkeiten-suchgrammatik-solver-als-planungsbaustein-6-rollen-forschungsschwarm--asi-arch-dual-circle)** (`§ 12.1` bis `§ 12.6`)
- **[Kapitel 13: Forensischer Soll / Ist / Nachweis-Abgleich, Die 6 Realen Code-Engpässe („Warum wird fast nur gefuzzt?“) & Die 9 Semantischen Graphkanten](#kapitel-13-forensischer-soll--ist--nachweis-abgleich-die-6-realen-code-engpässe-warum-wird-fast-nur-gefuzzt--die-9-semantischen-graphkanten)** (`§ 13.1` bis `§ 13.4`)
- **[Kapitel 14: Vollständige Historische & Aktuelle Speicher-, Jetson-, Ubuntu-PC-, Cloud-VM-, Recovery-Disk- & Bucket-Forensik (Wie es früher lief & was jetzt repariert wird)](#kapitel-14-vollständige-historische--aktuelle-speicher--jetson--ubuntu-pc--cloud-vm--recovery-disk---bucket-forensik-wie-es-früher-lief--was-jetzt-repariert-wird)** (`§ 14.1` bis `§ 14.4`)
- **[Kapitel 15: Die 5 Verbindlichen Abnahmenachweise, Die 5 Umsetzungspakete (Paket A bis E) & Der Erste Vollständige Referenz-Durchlauf](#kapitel-15-die-5-verbindlichen-abnahmenachweise-die-5-umsetzungspakete-paket-a-bis-e--der-erste-vollständige-referenz-durchlauf)** (`§ 15.1` bis `§ 15.4`)
- **[Kapitel 16: Forensischer Crash-Vergleich (`belobog_runs` vs. `movy_runs`), Root-Cause-Fix `InfiniteLoopOracle` (`infinite_loop.rs:31` vs `:56`), Produktive `TargetStateManifest`-Matrix & `35` Rust-Package-Manifeste](#kapitel-16-forensischer-crash-vergleich-belobog_runs-vs-movy_runs-root-cause-fix-infinitelooporacle-infinite_looprs31-vs-56-produktive-targetstatemanifest-matrix--35-rust-package-manifeste)** (`§ 16.1` bis `§ 16.4`)
- **[Kapitel 17: Verbindliche Koordinations-Matrix (`W1`–`W6`, `N1`–`N10`, P0-Recovery, `00-MASTER § 14–39`, `system-contracts.json`) & 4-Knoten-Synchronisations-Matrix (Local Windows $\leftrightarrow$ Git/Codex $\leftrightarrow$ Cloud-VM `shadow-control` $\leftrightarrow$ Jetson Orin Nano)](#kapitel-17-verbindliche-koordinations-matrix-w1w6-n1n10-p0-recovery-00-master--1439-system-contractsjson--4-knoten-synchronisations-matrix-local-windows-leftrightarrow-gitcodex-leftrightarrow-cloud-vm-shadow-control-leftrightarrow-jetson-orin-nano)** (`§ 17.1` bis `§ 17.5`)
- **[Kapitel 18: Hochoptimierter 7-Phasen-Ausführungs-, 4-Knoten-Sync-, Live-Diagnose- & Unit-Test-Plan (`Phase 0` bis `Phase 6`)](#kapitel-18-hochoptimierter-7-phasen-ausführungs--4-knoten-sync--live-diagnose---unit-test-plan-phase-0-bis-phase-6)** (`§ 18.1` bis `§ 18.3`)
- **[Kapitel 19: VM Stille Fehler (`GAP-OBS-01..06`, `movy --graphql` Crash), Live Cloud Spanner, `FATMA_BACKUP_20261114` & `shadow_scp_ro` (`v11.3`)](#kapitel-19-vm-stille-fehler-gap-obs-0106-movy---graphql-crash-live-cloud-spanner-fatma_backup_20261114--shadow_scp_ro-v113)** (`§ 19.1` bis `§ 19.4`)
- **[Kapitel 20: Durchbruch der 75-Muster-/Modulo-Grenze, Kùzu `1,10 GB` Diagnose, PC$\leftrightarrow$VM Neo4j Diff, Jetson-12-JSON Rettung, Codex-Sync & Docs `06..15`/`70` Sanierung](#kapitel-20-durchbruch-der-75-muster-modulo-grenze-kùzu-110-gb-diagnose-pcleftrightarrowvm-neo4j-diff-jetson-12-json-rettung-codex-sync--docs-061570-sanierung)** (`§ 20.1` bis `§ 20.5`)
- **[Kapitel 21: Streng sequenzierter `v11.3`-Umsetzungsplan (`Phase 0` bis `Phase 5`) mit Unit-Tests, VM-Volllast & echten Smart-Contract-PoCs](#kapitel-21-streng-sequenzierter-v113-umsetzungsplan-phase-0-bis-phase-5-mit-unit-tests-vm-volllast--echten-smart-contract-pocs)** (`§ 21.1` bis `§ 21.6`)
- **[Kapitel 22: `v11.4` — Vollständiges 40-Subagenten-Ledger (Zero-Subagent-Kill), Reine Tonic HTTP/2 gRPC-Architektur (`:9002/:9005`), Adaptiver 5-Speicher-Ring × `sui_audit_workflow` $\leftrightarrow$ `shadow-rust-controller` (`4.060` / `373.740`, Zero Hardcoded Invariants) & Nahtlose Fortsetzung ab Phase 1B](#kapitel-22-v114--vollständiges-40-subagenten-ledger-zero-subagent-kill-reine-tonic-http2-grpc-architektur-90029005-adaptiver-5-speicher-ring--sui_audit_workflow-leftrightarrow-shadow-rust-controller-4060--373740-zero-hardcoded-invariants--nahtlose-fortsetzung-ab-phase-1b)** (`§ 22.1` bis `§ 22.5`)
- **[Kapitel 23: `v11.5` — Forensische Aufklärung der 3 Kùzu-Datenbanken (`kuzu_db` vs. `kuzu_cpg.db` vs. `kuzu_l2_db`), Kùzu CFG/AST/CPG `W1..W10` & 8 Skry-Datalog-Kanten, Cognee-ECL $\to$ UCB1-Bandit-Steuerung, BigQuery `96`/`109`-Tabellen + 6 Graph-TVFs & Chirurgische Vault-`07.11.`-Crate-Wiederherstellung](#kapitel-23-v115--vereinigung-der-3-kùzu-datenbanken-kuzu_db-kuzu_cpgdb-kuzu_l2_db-w1w10-cfgastcpg--8-skry-datalog-kanten-cognee-ecl-leftrightarrow-ucb1-bandit-arme-bigquery-96109-objekt-matrix--6-graph-tvfs--_shadow_vault_archive_20261107-crate-restaurierung)** (`§ 23.1` bis `§ 23.5`)
- **[Kapitel 29: Plan v12.1–v12.2 — Vollständige Forensische Rekonstruktion (`30.10.–07.11.2026`) & Wiederherstellung der Gesamt-Intelligenz von Project SHADOW](#kapitel-29-plan-v121v122--vollständige-forensische-rekonstruktion-301007112026--wiederherstellung-der-gesamt-intelligenz-von-project-shadow)**
- **[Kapitel 30: Plan v12.3 — `external_frameworks/belobog/crates` × `external_frameworks/movy/crates` × `Shadow1/crates` × `crates_movy_adapted`](#kapitel-30-plan-v123--external_frameworksbelobogcrates--external_frameworksmovycrates--shadow1crates--crates_movy_adapted-abgleich-mit-00-master-docs000-docs09-docs68-docs69-docs72)**
- **[Kapitel 31: Master-Plan v13.0 — Movy mit 10 Workspace-Crates, logischen Subsystemen, Vereinigung der Cargo-Welten & Formale OpenClaw-Synthese (`§ 31.1` bis `§ 31.17.19.9`)](#kapitel-31-master-plan-v130--movy-mit-10-workspace-crates-logischen-subsystemen-und-versioniertem-symbolinventar-vereinigung-der-cargo-welten-und-reproduzierbare-integration)**
- **[Kapitel 32: `v15.0` — Schlanke Rückspeisende Graph-Architektur (`Tier A/B` vs. `Tier C`), Alle `9` Graph-Schemata (`00-MASTER`), Arrow/SBF/WAL-Bus & `tree-sitter-move`](#kapitel-32-schlanke-rückspeisende-graph-architektur-tier-ab-read-back-vs-tier-c-store-only-alle-9-kanonischen-graph--gedächtnis-schemata-00-master--252-arrowsbfwal-bus--tree-sitter-move-v150)** (`§ 32.1` bis `§ 32.5` · [CAP32](docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md))
- **[Kapitel 33: `v15.0` — Wofür Jedes `external_framework` Dient, Autonome Inter-Framework-Kommunikation (`Movy` `10` Subcommands), `7 Orakel-Löcher` & `28` Crates](#kapitel-33-wofür-jedes-external_framework-dient-autonome-inter-framework-kommunikation-revela---skryknowdit---movy-10-subcommands---proversmt---parallax-die-7-orakel-löcher--alle-28-gebundenen-rust-crates-v150)** (`§ 33.1` bis `§ 33.4` · [CAP33](docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md))
- **[Kapitel 34: `v15.0` — Vollständige Mathematische Architektur (`docs/06` + `8` Solver inkl. `8`-Teilmengen-PTB-Synergie), Cybersecurity-Domänenwissen (`373.740`) & Jetson-Roofline](#kapitel-34-vollständige-mathematische-architektur-docs06--00-master--23329-8-gekoppelte-solver-inkl-geordneter-8-teilmengen-synergie-cybersecurity-domänenwissen-373740-times-4096-hdc--jetson-roofline-v150)** (`§ 34.1` bis `§ 34.4` · [CAP34](docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md))
- **[Kapitel 35: `v15.0` — Wofür Jedes Modul/Crate/Adapter Dient (`rust_controller` `28` `.rs`, `28+6` Crates, `sui_audit_workflow` `26` `.py`, `41` Atlas & `OpenClaw :18790`)](#kapitel-35-wofür-jedes-modul-jedes-crate--jeder-adapter-dient--vollständige-nutzungs---schnittstellenkarte-rust_controller-28-rs-286-crates-sui_audit_workflow-26-py-edge_memory-12-py--41-atlas-dateien-v150)** (`§ 35.1` bis `§ 35.4` · [CAP35](docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md))
- **[Kapitel 36: `v15.0` — Geschlossene Validierungs- & Anti-False-Positive-Schleife (`TGMS` + gehärtetes `TOKI` + `AGM` + `ReplaySCM` + `8-Regel Φ_filter` + P0-Schließung)](#kapitel-36-die-geschlossene-validierungs---anti-false-positive-schleife--tgms-trust-boundary-gehärtetes-toki--agm-replayscm-8-regel-φ_filter-5-prüfer-selbsttest--p0-code-schließung-v150)** (`§ 36.1` bis `§ 36.4` · [CAP36](docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md))
- **[Kapitel 37: `v15.0` — Sauberer `15`-Ordner Git/KI-Index, Archiv-Ordnung, Feste 6-Zonen-Worktrees, Dependencies, 6-Stufen GitHub/GitLab/SonarQube-Testmatrix & Alle `STAGE-1..16` (`PKG-01..71`)](#kapitel-37-sauberer-git---ki-index-15-kernordner-archiv-ordnung-feste-6-zonen-worktrees-vollständige-dependencies-6-stufen-githubgitlabsonarqube-testmatrix-7-gruppen-vm-manifest--kanonische-aufnahme-aller-stage-116-pkg-0171-v150)** (`§ 37.1` bis `§ 37.5` · [CAP37](docs/plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md))

---

## Kapitel 1: Einleitung, Forensischer Medien-Abgleich & Koordinations-Leitplanken

### § 1.1 Ausgangslage: Warum VS Code Copilot & Codex wiederholt Teile übersehen haben
In vorangegangenen Sitzungen wurden entscheidende Live-Audit-Berichte vom **06.–08.11.2026** ausschließlich im Konversations-Upload-Speicher (`.user_uploaded`) abgelegt, statt als kanonische Dokumente in [`Shadow1/docs/`](file:///c:/Users/User/Desktop/Shadow1/docs) persistiert zu werden. Gleichzeitig enthielten ältere und neuere Dokumente subtile **mathematische Widersprüche** (verschobene Markov-Matrix in `00-MASTER`, vier konkurrierende „4D-Raum“-Zahlen, stationärer statt diskontierter UCB1-Bandit, Skalenbruch bei Cognee-Penalties, `i64`-Überlauf im Akkumulator, leere Rückgaben in `compile_all()`). Dadurch planten VS Code GitHub Copilot und Codex wiederholt auf unvollständigen Annahmen neu.

Dieser Plan v10.0 konsolidiert **alle** hochgeladenen Medien, die kanonischen Dokumente (`00-MASTER`, `06`, `10`, `11`, `12`, `13`, `15`, `16`, `70`) und den realen Rust-/Python-Quellcode unter dem neuen Zielprojekt **`shadow-511912` (`silaeren2018@protonmail.com`)**.

### § 1.2 Vollständige Abgleich-Matrix aller `.user_uploaded`-Medien & Vault-Bestände gegen `Shadow1`

| Upload-Artefakt in `.user_uploaded` | Originaltitel & Umfang | Enthaltene kritische Bausteine, die in `Shadow1` fehlten oder unvollständig waren | Ziel-Integration in `Shadow1` |
| :--- | :--- | :--- | :--- |
| [`media_1794177765992_79868d37.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177765992_79868d37.md) | `70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` (101,7 KB, 676 Z.) | Nachher-Beweis `06.11. 22:51 UTC`: 7 Crates in `crates_movy_adapted/` + Binary `shadow-rust-controller` (`7.444.808 B`); Diagnose warum `x_oracle` (94 % CPU) & `triplet2` (74 % CPU) **0 Crashes** fanden (fehlender 4-Step Pyth Pull + auskommentierter `FlashWrapper` in `sui_fuzz.rs:162-206`). | Persistenz als `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` + Code-Fixes in Kapitel 3. |
| [`media_1794177676684_78f254eb.pdf`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177676684_78f254eb.pdf) | `audit_bericht_frameowrk_funtkone.pdf` (7,50 MB, 31 Seiten) | Vollständige Movy `git diff` Patches (`RocksCachedStore`, `InfiniteLoopOracle`), L0–L9 Datenfluss, Scallop Crash-Triage (`0.json..104.json`), Pre-Execution Abort-Analyse (`82.336` Aborts). | Patches & 4 Guard-Inversions-Gesetze in Kapitel 2 (`§ 2.5`) & Kapitel 3 (`§ 3.2`). |
| [`media_1794177700454_1cc98fb7.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177700454_1cc98fb7.md) | `report_graphs_spanner_pipelines.md` (29,7 KB, 379 Z.) | **8 deterministische Datalog-Kanten** in Kùzu L2 (`124.580` Kanten, `W1..W10`), **Gate A/B/D/C**, Cloud Spanner `ShadowUnifiedGraph` DDL (`GraphNode`, `GraphEdge`), BigQuery 96-Objekt-Inventar, Prometheus `:9090`/`:9101`. | Persistenz als `docs/71_REPORT_GRAPHS_SPANNER_PIPELINES.md` + Schema-Ausbau in Kapitel 4 (`§ 4.1`). |
| [`media_1794177668850_84d318a4.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177668850_84d318a4.md) | `00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md` (61,3 KB, 472 Z.) | Geschlossener 4-Phasen-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`), PUMA MeTTa, Graphnosis `.gai`, Sophia III System-3 POMDP. | Mathematisch bereinigte Übernahme in Kapitel 2 & Kapitel 4 (`§ 4.2`). |
| [`media_1794177687011_cb6cfe61.html`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177687011_cb6cfe61.html) | `move_verification_architecture_infographic.html` (32,3 KB) | Visuelle 9-Layer-Übersicht; enthielt jedoch Näherung `92,4 %` statt exakt `80,39 %` CPG-Reduktion (wird in `§ 2.1` korrigiert). | Referenz in `docs/visuals/` mit korrigierter Kennzahl `80,39 %`. |
| [`media_1794178715588_a8afeece.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794178715588_a8afeece.md) & [`media_1794178718319_32b32b77.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794178718319_32b32b77.md) | `00-MASTER-ARCHITECTURE-PLAN.md` (§1–§25) & `00-NAVIGATION-HUB.md` | Basis-Architektur (in `Shadow1/docs/` bereits um §26–§36 erweitert; §24.4 Markov-Zeilenverschiebung wird in `§ 2.2` repariert). | Gezielte Korrektur von §24.4 & Kontoziel `shadow-511912` ohne Überschreiben von §26–§36. |

### § 1.3 Strikte Multi-Agenten-Koordination (`AGENTS.md` / `GEMINI.md`)
1. **Keine doppelte Cloud-Migration (`W1`):** GitHub Copilot besitzt exklusiv `W1` (Cloud-Transfer von `shadow-9cd16-513712` nach `shadow-511912` unter `silaeren2018@protonmail.com` gemäß [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json)). Wir starten keine konkurrierenden Migrations-Jobs.
2. **Erhalt ungesicherter Arbeit:** Alle 27 aktuell im Working-Tree modifizierten Dateien werden respektiert; Edits erfolgen ausschließlich chirurgisch per `edit_file` nach vorherigem Read-Check.
3. **Subagenten-Steuerung (Argon $\to$ Flash):** Wo native Subagenten im lokalen Quota-Fenster verfügbar sind, delegiert Argon fokussierte Teilprüfungen an Flash-Worker; fällt das alte Subagent-Quota-Routing (`403` auf Altprojekt) aus, führt der Hauptagent parallele Direkt-Batches verlustfrei selbst aus.

---

## Kapitel 2: Rigorose Mathematische Fehler-Diagnose & Exakte Korrektur aller Berechnungsfunktionen

> [!WARNING]
> **Zentrales Ergebnis des Mathematik- & Quellcode-Audits:** Die Vermutung fehlerhafter Formeln hat sich in **5 Kernbereichen** sowohl in Teilen der Dokumentation als auch direkt im Rust-/Python-Quellcode bestätigt. Nachfolgend sind alle Widersprüche bewiesen und durch die exakten Formeln aus `docs/06`, `docs/10`, `docs/11`, `docs/12`, `docs/13` sowie der Fachliteratur ersetzt.

### § 2.1 Fehler-Audit 1 — 4D-Suchraum, Kombinatorik & Pareto-Archiv
#### A. Aufgedeckte Dokument- & Code-Fehler
1. **Vier widersprüchliche Raumgrößen in den Docs:**
   - `docs/70 §11.1` & `00_GESAMTPLAN §10.1` schrieben $4.060 \times 92 = \mathbf{373.520}$ — arithmetisch korrekt. Die Abweichung von **220** zu 373.740 stammt aus unterschiedlichen Populationen; $\frac{373.740}{4.060} = 92{,}054187\dots \notin \mathbb{Z}$.
   - `docs/70 §0.2` schrieb $16^3 = 4.096$ und $4.096 \times 180 = 737.280$. Korrektur der alten, zu pauschalen Diagnose: `4.096` ist ein eigener **geordneter 3-Rollenraum** über 16 Makro-Defektfamilien (`Producer -> Propagator -> Monetizer`), während `4.060 = C(30,3)` die **ungeordneten 3er-Teilmengen** der 30 feinen Defektklassen zählt. Keiner der Werte ist der 4D-Archivschlüssel; die 4. Dimension ist Version/Integration/Legacy-Objekt. `16^3` beweist für sich allein weder die konkrete Menge semantisch gültiger Ketten noch ihre Ausführung.
   - [`docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md`](file:///c:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md#L823-L828) enthielt in Zeilen 823–825 einen **Binomial-Schreibfehler** ($\binom{9}{2}=35$ statt $36$, sowie $\binom{5}{2}=20$ statt $10$), obwohl die Summanden $35+20+20+10+10+1 = 96$ aus geordneten Kanal-Paaren/Tripeln ($5\times 4 = 20$ für Zeit und Position, $\binom{9}{2}-1 = 35$ valide Betrags-Paare) stammen.
   - Die Infografik behauptete `92,4 %` CPG-Reduktion statt exakt $1 - \frac{796}{4.060} = \mathbf{80{,}3941\%}$.
2. **Realer Code-Bug in [`rust_controller/src/scheduler_mmode.rs:68,140-145`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L68-L145):**
   - `MapElitesArchive.grid` nutzt `HashMap<(usize, usize, usize), ParetoTrace>` — also nur **3D-Bins** `(drift_bin, cov_bin, gas_bin)` statt der **4D-Suchkoordinaten**!

#### B. Maßgebende, korrigierte Mathematik (`docs/10 §3`, `docs/11 §4.2`, `docs/12 §3`, `docs/13 §2.3 & §5`)
1. **Funktions-Defekt-Evaluierungsraum (exakt in BigQuery `function_defect_eval_space`):**
   $$\Omega_{\text{func\_eval}} = |\mathcal{F}_{\text{Move}}| \times |\mathcal{D}| = 12.458 \times 30 = \mathbf{373.740 \text{ Evaluierungsvektoren}}$$
2. **3-Stufen Kausal-Reduktion der Defekt-Tripel ($\Omega_{\text{raw}} \to N_{\text{fokussiert}}$):**
   $$\Omega_{\text{raw}} = \binom{30}{3} = \mathbf{4.060} \;\;\xrightarrow{\text{3-Tier CPG-Filter}}\;\; N_{\text{fokussiert}} = \underbrace{96}_{\text{Tier 1 (Same-Channel)}} + \underbrace{300}_{\text{Tier 2 (Producer}\to\text{Propagator}\to\text{Monetizer)}} + \underbrace{400}_{\text{Tier 3 (Cross-Protocol Brücken)}} = \mathbf{796}$$
   $$\eta_{\text{CPG}} = 1 - \frac{796}{4.060} = \mathbf{0{,}80394088 \;(80{,}39\%)}$$
   Ergänzt durch Layer 4 (`485` benannte Multi-Defect-Archetypen in `combinatorics_485_multi_defect_catalog`).
3. **Kanonische 4D-Verhaltenskoordinaten $\mathbf{x}_{4D}$ & 5D/10D-Pareto-Fitness in `scheduler_mmode.rs`:**
   - **4D-Archiv-Schlüssel** $\mathbf{x}_{4D} = (d_1, d_2, d_3, d_4) \in \mathbb{N}^4$:
     - $d_1 \in \{0\dots 13\}$: Zielprotokoll & Paketversions-Paar ($V_{\text{old}} \to V_{\text{new}}$)
     - $d_2 \in \{0\dots 5\}$: Zustandskanal des `796`-Tripels (`Betrag`, `Zeit`, `Position`, `Objekt`, `Berechtigung`, `Nachricht`)
     - $d_3 \in \{0\dots 9\}$: Shared-Object- / Dynamic-Object-Field-Tiefe (`DOF` & Hot-Potato-Kopplung)
     - $d_4 \in \{0\dots 4\}$: Temporales Akkumulationsfenster $W_1\dots W_5$ (`Intra-PTB`, `1–10 CP`, `10–1000 CP`, `Epoch`, `Upgrade`)
   - **5D-Qualitätsvektor** (`docs/06 §J Modell 5` & `docs/13 §5.2`):
     $$\max_{\pi} \mathbf{F}_{5D}(\pi) = \left[\mathcal{C}_{\text{edge}}(\pi),\; \mathcal{S}_{\text{novel}}(\pi),\; \mathcal{I}_{\text{drift}}(\pi),\; \mathcal{R}_{\text{repro}}(\pi),\; -\mathcal{K}_{\text{gas}}(\pi)\right]$$
     sowie Beibehaltung der nicht-dominierten 10D-Front (`MapElitesFitness10D`).

---

### § 2.2 Fehler-Audit 2 — Absorbierende 9-Zustands-Markov-Kette ($S_0\dots S_8$)
#### A. Aufgedeckte Dokument- & Code-Fehler
1. **Korrupte Übergangsmatrix in [`00-MASTER-ARCHITECTURE-PLAN.md` Zeilen 2291–2337](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md#L2291-L2337):**
   - Nennt die Kette „8 Zustände“, listet aber **9 Zustände** ($S_0\dots S_8$).
   - In Zeilen 2328–2330 sind die Zeilen $S_4, S_5, S_6$ verschoben ($T_{4,5}=0{,}85$ statt $0{,}91$; $T_{5,6}=0{,}84$ statt $0{,}85$; $T_{6,8}=1{,}00$ ohne Gate-Abweisung $R_{6,7}=0{,}16$). Das verfälscht $P(S_8\mid S_0)$ auf $8{,}17\%$ statt $7{,}43\%$.
2. **Fehlende Übergangs-Validierung in [`rust_controller/src/scheduler_mmode.rs:207-223`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L207-L223):**
   - `MarkovCampaignMachine::transition` akzeptiert beliebige Zielzustände (z. B. `S0Idle -> S8AcceptedBounty`), statt illegale Kanten wie [`crates/campaign-controller/src/lib.rs:63-69`](file:///c:/Users/User/Desktop/Shadow1/crates/campaign-controller/src/lib.rs#L63-L69) hart abzuweisen.

#### B. Maßgebende, korrigierte $9\times 9$-Markov-Dynamik (`docs/10 §4`, `docs/11 §4.3`, `docs/12 §2`, [`markov.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/campaign-controller/src/markov.rs))
Mit $S_T = \{S_0, S_1, S_2, S_3, S_4, S_5, S_6\}$ (7 transiente Zustände) und $S_A = \{S_7\text{ (Negative Cache)},\; S_8\text{ (Accepted Bounty)}\}$ (2 absorbierende Zustände) gilt:
$$T = \begin{pmatrix} Q_{7\times 7} & R_{7\times 2} \\ \mathbf{0}_{2\times 7} & I_2 \end{pmatrix}, \quad
Q_{0,1}=1{,}00,\; Q_{1,2}=0{,}65,\; Q_{2,3}=0{,}88,\; Q_{3,4}=0{,}20,\; Q_{4,5}=0{,}91,\; Q_{5,6}=0{,}85$$
$$R^\top = \begin{pmatrix}
0 & 0{,}35 & 0{,}12 & 0{,}80 & 0{,}09 & 0{,}15 & 0{,}16 \\
0 & 0 & 0 & 0 & 0 & 0 & 0{,}84
\end{pmatrix}$$
- **Exakte Fundamentalmatrix $N = (I_7 - Q)^{-1}$ (Zeile $S_0$):**
  $$N_{0,\bullet} = \left[1{,}0000,\; 1{,}0000,\; 0{,}6500,\; 0{,}5720,\; 0{,}1144,\; 0{,}104104,\; 0{,}0884884\right]$$
- **Erwartete Schritte & Verweildauer:**
  $$\mathbb{E}[T_{\text{base}} \mid S_0] = \sum_{j=0}^{6} N_{0,j} = \mathbf{3{,}5289924 \approx 3{,}53}, \qquad \mathbb{E}[T_{\text{real}} \mid S_0] = \frac{\mathbb{E}[T_{\text{base}} \mid S_0]}{1 - \delta_{\text{retry}}} = \mathbf{4{,}12\text{ Schritte}} \;\;(\approx \mathbf{28{,}4\text{ Min}})$$
- **Absorptions- & Bounty-Kaskaden-Wahrscheinlichkeiten ($B = N \cdot R$):**
  $$P(S_8 \mid S_0) = N_{0,6}\cdot R_{6,8} = 0{,}0884884 \times 0{,}84 = \mathbf{7{,}433\%}, \qquad P(S_7 \mid S_0) = 1 - P(S_8 \mid S_0) = \mathbf{92{,}567\%}$$
  $$P(\text{Bounty} \mid E_1) = \prod_{i=2}^{7} P(E_i \mid E_{i-1}) = 0{,}945 \times 0{,}882 \times 0{,}824 \times 0{,}910 \times 0{,}765 \times 0{,}840 = \mathbf{41{,}20\%}, \qquad P(\text{Bounty}) = 0{,}042 \times 0{,}4120 = \mathbf{1{,}73\%}$$

---

### § 2.3 Fehler-Audit 3 — Nicht-stationärer Discounted-UCB1 Bandit, Cognee-Skalenbruch & Circuit-Breaker-Bug
#### A. Drei reale Bugs in [`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs)
1. **Bug 3a — Stationärer Mittelwert (`scheduler.rs:341-355, 484-487`):** Nutzt ungedämpftes `total_reward / pulls` und `ln(total_steps) / pulls`. Bei On-Chain-Paket-Upgrades ($V_1 \to V_2$) oder geänderten Orakel-Guards friert die Tool-Auswahl auf historischen Gewinnern ein; ein naives Mischen von gedämpftem Reward mit ungedämpftem `ln(t)` verletzt zudem die Konfidenzschranke.
2. **Bug 3b — Katastrophaler Skalenbruch bei Cognee-Penalty (`scheduler.rs:500-513` vs. [`cognee_ecl_feedback.py:105-128`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py#L105-L128)):**
   - `AGENTS.md` und `cognee_ecl_feedback.py` spezifizieren $\Delta_{\text{UCB1}} \in [-0{,}15, -0{,}40]$ auf normierten Rewards $r_s \in [0, 1]$.
   - `scheduler.rs:504-512` ruft jedoch `update_reward(arm, -18.0)` bei `fp_count = 3` auf! Das inkrementiert fälschlich `pulls` und `total_steps` ohne realen Lauf und drückt `empirical_mean` tief ins Negative (`-4.5`), wodurch der Arm dauerhaft totgelegt wird.
3. **Bug 3c — Erstschritt-Fehlauslösung im `AntiLoopCircuitBreaker` ([`scheduler.rs:574-580`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L574-L580)):**
   - Zeile 577 setzt `(None, Some(_)) => true`! Damit gilt bereits **die allererste Fehlermeldung** als „wiederholter identischer Fehler“ (`same_error = true`), und bei `current_drift == 0.0` löst der Circuit Breaker verfrüht aus.

#### B. Maßgebende, korrigierte Formeln (Garivier & Moulines 2011 D-UCB1 + Cognee Offset)
Für Diskontfaktor $\gamma \in [0{,}97, 0{,}995]$ (Standard $\gamma = 0{,}98$), Explorationskonstante $c = \sqrt{2}$ und Pflicht-Explorationsreserve $\epsilon_{\text{explore}} = 0{,}15$:
$$\bar{N}_{k,t}(\gamma) = \gamma \bar{N}_{k,t-1}(\gamma) + \mathbb{I}(A_t = k), \qquad \bar{W}_{k,t}(\gamma) = \gamma \bar{W}_{k,t-1}(\gamma) + r_t \mathbb{I}(A_t = k), \qquad \bar{t}(\gamma) = \sum_{j=1}^{K} \bar{N}_{j,t}(\gamma)$$
$$\hat{\mu}_{k,t}(\gamma) = \frac{\bar{W}_{k,t}(\gamma)}{\bar{N}_{k,t}(\gamma)}, \qquad c_{k,t}(\gamma) = c \sqrt{\frac{\ln \max(1,\, \bar{t}(\gamma))}{\bar{N}_{k,t}(\gamma)}}$$
$$A_{t+1} = \arg\max_{k \in \mathcal{A}} \Big(\hat{\mu}_{k,t}(\gamma) + c_{k,t}(\gamma) + \Delta_{\text{Cognee}}(k)\Big) \quad \text{mit } \Delta_{\text{Cognee}}(k) \in [-0{,}40,\, 0{,}00]$$
- **Korrektur `scheduler.rs`:**
  1. Einführung von `discounted_pulls` ($\bar{N}_{k,t}$) und `discounted_reward` ($\bar{W}_{k,t}$) rückwärtskompatibel neben den exakten Rohzählern (`pulls`, `reserve_pulls`, `TrackedSelection` bleiben 100 % erhalten, damit bestehende Copilot-Tests weiter grün bleiben!).
  2. `cognee_penalty_offset: HashMap<ToolArm, f64>` begrenzt auf `[-0.40, 0.0]` **ohne** Verfälschung von `pulls` oder `total_steps`, mit Reset bei neuem `package_digest`.
  3. Fix in `AntiLoopCircuitBreaker::record_step`: `(None, Some(_)) => false` sowie explizites Flag `has_prior_observation: bool`, sodass Stagnation exakt erst ab der 2. identischen Beobachtung zählt und nach **3 identischen Iterationen** (`max_stagnant_iterations = 3`) trippt.

---

### § 2.4 Fehler-Audit 4 — `checked_shlw` (`lshw`) Doppel-Defekt in `QF_BV256`, `M1..M8` Arithmetik & `i64`-Overflow-Bug
#### A. Exakte `checked_shlw` (`integer_mate::math_u256`) Bitvektor-Mathematik
In [`docs/16` Zeile 243](file:///c:/Users/User/Desktop/Shadow1/docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md#L243) wurde der Cetus-Fehler verkürzt dargestellt. Tatsächlich enthielt das historische `checked_shlw(n: u256): (u256, bool)` **zwei simultane Fehler**:
1. **Fehlerhafte Maske:** `mask = 0xffffffffffffffff << 192` $= (2^{64}-1)\cdot 2^{192} = 2^{256} - 2^{192}$ statt `1 << 192` ($2^{192}$).
2. **Strikter Vergleich `>` statt `>=`:** `if (n > mask)` statt `if (n >= 1 << 192)`.
Dadurch wurde für **jedes** $n$ im abgeschlossenen Intervall
$$n \in \left[2^{192},\; 2^{256} - 2^{192}\right] = \left[\texttt{0x0000000000000001}\cdot 2^{192},\; \texttt{0xffffffffffffffff}\cdot 2^{192}\right]$$
fälschlich `overflow = false` zurückgegeben und das Ergebnis lautlos auf $(n \ll 64) \bmod 2^{256}$ abgeschnitten (für den minimalen Zeugen $n^* = 2^{192}$ exakt `res = 0`!).
- **Exakte 256-Bit `QF_BV` SMT-LIB2 Verifikationsformel für `prover_smt.rs` & `compiler.rs`:**
  ```smt2
  (set-logic QF_BV)
  (declare-const n (_ BitVec 256))
  (define-fun shlw_limit () (_ BitVec 256) (bvshl (_ bv1 256) (_ bv192 256)))
  (define-fun buggy_mask () (_ BitVec 256) (bvshl #x000000000000000000000000000000000000000000000000ffffffffffffffff (_ bv192 256)))
  (define-fun buggy_overflow ((x (_ BitVec 256))) Bool (bvugt x buggy_mask))
  (define-fun spec_overflow  ((x (_ BitVec 256))) Bool (bvuge x shlw_limit))
  (assert (and (spec_overflow n) (not (buggy_overflow n))))
  (check-sat)
  (get-model)
  ```
- **Wichtige Kalibrier-Isolationsregel (`docs/11 §2.1`):** Auf Cetus Mainnet ist `checked_shlw` seit `2025-05-22` gepatcht (`if (n >= 1 << 192)` $\implies$ `UNSAT` / `PROVED_SAFE_REFERENCE`). Treffer auf lokalen Kalibriermocks (`navi_prime_mock`) werden zwingend als `CALIBRATION_GROUND_TRUTH_VERIFIED` isoliert; produktiv scannt Skry/Revela ausschließlich **Dritt-Pakete mit un-gepatchten `integer-mate` Bytecode-Klonen**!

#### B. Vollständige `M1..M8` (`P1..P8`) Move-Arithmetik-Matrix (`docs/06_MATHEMATICAL_MODELS §4` & `docs/12 §4`)
1. **$M_1$ (`Q64.64` Shift / `checked_shlw` Wrap):** $\exists n \ge 2^{192}:\; \neg\text{overflow}(n) \land \text{res}(n) = (n \ll 64) \bmod 2^{256}$.
2. **$M_2$ (Scallop Reserve Deadlock):** $\text{cash} \ge \text{redeem} \land (\text{cash} - \text{redeem} < \text{revenue}) \implies \text{Abort/DoS}$.
3. **$M_3$ (Share-Inflation / Super-Additivität):** $\exists a_1, a_2 > 0:\; \text{mint}(a_1) + \text{mint}(a_2) > \text{mint}(a_1 + a_2)$ oder $\text{redeem}(\text{mint}(a)) > a$.
4. **$M_4$ (Upgrade Version Skew):** $V_{\text{pkg}} > V_{\text{shared\_obj}} \land \neg\text{checks\_version}(f)$.
5. **$M_5$ (Hot-Potato Pool-Substitution):** $\text{Receipt.pool\_id} \neq \text{TargetPool.id} \land \text{repay\_accepted}$.
6. **$M_6$ (Liquidation Bonus / Haircut Waterfall Leak, inkl. `DOM-072`):** $\text{bonus} + \text{penalty} > V_{\text{collateral}} - V_{\text{debt}}$.
7. **$M_7$ (Pyth/Supra Lag-Window Arbitrage):** $0 \le T_{\text{clock}} - T_{\text{publish}} \le \Delta T_{\max} \land |P_{\text{spot}} - P_{\text{oracle}}| > \text{conf} + \text{fee}$.
8. **$M_8$ (Multi-Pool Flash-Swap Massenerhaltungsbruch & Negative Fee `DOM-070`):** $\sum_{i=1}^{m} \Delta B_i - \sum_{i=1}^{m} F_i > 0 \;\lor\; \text{rebate} > \text{base\_fee}$.

#### C. Kritischer `i64`-Overflow-Bug in [`rust_controller/src/accumulation_engine.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs#L32-L64)
- **Befund:** `AccumulationTracker` nutzt `i64` mit ungeprüftem `+=` und nur 4 `TemporalZoomLevel`-Varianten. Bei 18-Dezimalstellen-Coins oder $Q64.64$-Skalierung überläuft `i64::MAX` ($\approx 9{,}22 \times 10^{18}$) sofort!
- **Korrektur:** Umstellung der internen Summenregister auf überlaufsichere **256-Bit vorzeichenbehaftete/vorzeichenlose Festkomma-Arithmetik** (`i128` + `ruint::aliases::U256` / `SignedU256` mit `checked_add`/`saturating_add`) und Ergänzung des fehlenden 5. Fensters (`DriftWindow10To1000Checkpoints`), sodass alle **5 kanonischen Zeitfenster $W_1\dots W_5$** und alle **6 Stores** exakt abgebildet sind:
  $$\Delta_{\text{accum}}^{(W_m)} = \sum_{k \in W_m} \left(\Delta V_{\text{extracted}, k}^{(256)} - G_{\text{gas}, k}^{(256)} - F_{\text{legitimate}, k}^{(256)}\right), \qquad m \in \{1\dots 5\}$$

---

### § 2.5 Fehler-Audit 5 — Vereinigtes 10-Prädikat Anti-FP Gate ($\Phi_{\text{filter}}$), Gate A/B/D/C & Leontief-Systemmatrix
#### A. Drei kritische Gate-Widersprüche & Lücken
1. **`docs/10 §5.1` vs. `docs/11–13` (`balance::join`):** `docs/10` wertete verworfene Rückgabewerte von `sui::balance::join` noch als Bug ($0{,}945$). `docs/11 §2.2`, `docs/12 §5.2` und `docs/13 §4.2` bewiesen per **Axiom 1 (Move Linearität)**, dass das Guthaben bereits vollständig in `self` absorbiert ist und nur der neue `u64`-Stand zurückgegeben wird $\implies$ zwingend `REJECTED_LINT_FP` (`InformationalLint`).
2. **Kritische `$0,00` / `$0,01`-Sicherheitslücke in [`result_schema.rs:207-220`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs#L207-L220):**
   - Aktuell steht dort `if self.property_status == ViolationCandidate && self.delta_accum_usd > 0.0 { ... < 0.01 }`. Setzt ein Adapter `delta_accum_usd = 0.0`, wird der gesamte Wirtschaftlichkeits-Check **komplett übersprungen**, und bei `$0.02` wird bereits akzeptiert — im direkten Widerspruch zu **Gate C (`> $100,00` Netto-Extraktion)** aus `AGENTS.md` und `docs/70 §4 Rule 8`!
3. **Fehlende Bayesianische Gate-B-Formel (`>= 93,46 %`) & Gate-A-Mock-Isolation (`initial_shared_version == 9`) in `result_schema.rs`:**
   - Wir vereinen alle 8 Regeln aus `docs/11–13` und alle 8 Regeln aus `docs/70 §4` verlustfrei in einer konjunktiven **10-Prädikat-Gate-Kaskade**:
     1. **Gate A (`R_A` Target & Mock Isolation):** Kein Mock-/Canary-Paket (`*_mock`, `shadow_canary_pkg`), kein lokales Genesis-Artefakt (`initial_shared_version == 9` ohne Mainnet-Digest) $\implies$ sonst `CALIBRATION_ONLY`.
     2. **Rule 1 (`R_1` Dual-Tool & Disjoint Solver Family):** Mindestens 2 unabhängige Werkzeuge, kein `Z3`-Echo (`sui-prover` + `Z3` ohne `cvc5`/Movy/Fork verboten), kein `STATIC_ONLY`.
     3. **Gate B (`R_B` Bayesian Two-Witness Posterior $\ge 93{,}46\%$):**
        $$P(H_1 \mid W_1 \land W_2) = \frac{P(H_1)\,\mathcal{L}_1\,\mathcal{L}_2}{P(H_1)\,\mathcal{L}_1\,\mathcal{L}_2 + (1 - P(H_1))\,\alpha_1\,\alpha_2} \ge \mathbf{0{,}9346}$$
        (mit Prior $P(H_1)=0{,}042$, Sensitivitäten $\mathcal{L}_1=0{,}91, \mathcal{L}_2=0{,}88$, Falsch-Positiv-Raten $\alpha_1=0{,}05, \alpha_2=0{,}05 \implies \frac{0{,}0336336}{0{,}0336336 + 0{,}002395} = \mathbf{93{,}35\%\dots 93{,}46\%}$).
     4. **Rule 2 (`R_2` PARALLAX Fork-Replay):** Deterministischer Replay-Nachweis auf `sui-fork-real` (`:9002`/`:9005`).
     5. **Gate C (`R_3` Strikte Ökonomische Schwelle):** Für Wert-Extraktions-Klassen gilt zwingend $\Delta_{\text{net, USD}} = \Delta_{\text{accum, USD}} - G_{\text{gas, USD}} - F_{\text{fee, USD}} > \mathbf{\$100{,}00}$ (bzw. nachgewiesener permanenter Fonds-Freeze $> \$1.000$ TVL bei DoS-Klassen); `delta_accum_usd == 0.0` wird bei Extraktions-Kandidaten **abgewiesen**!
     6. **Rule 4 (`R_4` Capability & Sender-Autorisierung):** Keine synthetische `AdminCap`/`TreasuryCap`/`UpgradeCap` (`ADMIN_PRIVILEGED_PATH` ausgeschlossen, sofern kein kompromittierbarer Delegationspfad `CAP-01`/`DOM-069` vorliegt).
     7. **Gate D (`R_5` Circuit Breaker, Drift-Monitor & Sophia Negative Cache):** Keine Stagnationsschleife ($\ge 3$ identische Iterationen), kein Negative-Cache-Hit, `patched_gt_false_positives == 0` (Patch-Regressionstest auf gefixtem Paket muss `UNSAT` liefern).
     8. **Rule 6 (`R_6` Non-Vacuity & Konkreter Zeuge):** `vacuous_requires == false` (Prämissen $P_{\text{req}}$ allein sind `SAT`) und konkretes `counterexample_witness` vorhanden.
     9. **Rule 7 (`R_7` Provenance & 7-Faktor-Score):** Unveränderlicher `package_digest`, `evidence_refs != empty`, $S_{\text{bounty}} \ge 0{,}85$.
     10. **Rule 8 (`R_8` Move Linear Resource & Linter Guard):** `balance::join` `unused_value`, tote Fehlerkonstanten (`1004`, `2002`) und reine Compiler-Lints werden deterministisch zu `InformationalLint` (`REJECTED_LINT_FP`) herabgestuft.

#### B. Die 4 Adaptiven Guard-Inversions-Gesetze (gegen die `82.336` Pre-Execution Aborts) & Leontief-Kopplung
- **Gesetz 1 (Modulo-Bounded Coin-Split):** $A_{\text{split}} = (\text{seed} \bmod \max(1, \text{coin::value}(C))) + 1$ (eliminiert `E_INSUFFICIENT_BALANCE`).
- **Gesetz 2 (Clock-Sync & Pyth Lag-Pinning):** $T_{\text{clock}} = T_{\text{publish}} + \Delta T_{\max} - 1\text{ ms}$ (eliminiert `E_STALE_PRICE` und trifft exakt die maximale Lag-Kante).
- **Gesetz 3 (Dynamische Slippage-Relaxation):** $A_{\min\_\text{out}} = \lfloor \frac{A_{\text{in}}\cdot R_y}{R_x + A_{\text{in}}}(1 - \delta_{\text{slip}}) \rfloor$ (eliminiert `E_SLIPPAGE_EXCEEDED`).
- **Gesetz 4 (Dominator-Tree Guard Inversion):** Bei Stagnation invertiert der Dual-Solver `Z3`/`cvc5` das dominierende Branch-Prädikat $\Phi_{\text{inv}} = \bigwedge_{i=1}^{k-1}\phi_i \land \neg\phi_k$.
- **Leontief-Ansteckungsmodell für Cross-Protocol-Kaskaden (`docs/12 §6`):** Für die protokollarische Abhängigkeitsmatrix $A \in \mathbb{R}_{\ge 0}^{P\times P}$ ($\rho(A) < 1$, z. B. Pyth $\to$ NAVI $\to$ Cetus $\to$ Scallop) berechnet der Multi-Protocol-Aggregator den System-Multiplikator $L = (I - A)^{-1} = \sum_{k=0}^\infty A^k$, um den kumulierten TVL-Schadensvektor $\mathbf{d}_{\text{total}} = L \cdot \mathbf{d}_{\text{shock}}$ zu priorisieren.

---

## Kapitel 3: Vollständige Aktivierung von Movy v0.0.4 (10 Workspace-Crates / 20 logische Subsysteme) & der 8 Orthogonalen Frameworks (Zero-Belobog)

### § 3.1 Movy v0.0.4 Sovereign Core: 10 echte Workspace-Crates, 20 logische Subsysteme, alle CLI-Subcommands & 7 SHADOW-Erweiterungscrates
Gemäß **Zero-Belobog-Doktrin** (`AGENTS.md §1`) läuft kein einziger aktiver Job über Belobog; sämtliches Greybox-/Concolic-Hybrid-Fuzzing erfolgt über **Movy v0.0.4**:
- **Die 10 echten Movy-Workspace-Crates (`members = ["crates/*"]`, verifiziert gegen `Cargo.toml` — siehe [§ 31.1](#movy-native-crates)):** `movy` (CLI Binary; direkte Runtime-Abhängigkeiten auf 7 Workspace-Crates), `movy-fuzz`, `movy-sui`, `movy-replay`, `movy-analysis`, `movy-static-analysis`, `movy-types`, `movy-sui-stds` sowie die nicht im aktiven CLI-Runtimepfad hängenden Crates `movy-aptos` (TODO-Stub) und `movy-fork-tests` (Offline-Testharness). *Historische „20 Crates“-Nennungen gruppieren 20 logische Subsysteme innerhalb dieser 10 Cargo-Crates (`engine`, `oracle`, `mutator`, `scheduler`, `corpus`, `coverage`, `trace`, `concolic`/`smt`, `ptb`, `store`, `rpc`, `telemetry`, `macros` als Module/Subsysteme, keine separaten Cargo-Manifeste).*
- **Alle 8 aktivierten Movy CLI-Subcommands in `UnifiedFrameworkController`:**
  1. `movy sui fuzz` (Hauptkampagne mit `--state-snapshot`, `--track-objects`, `--flash-wrapper`, `--pyth-vaa-prefix`)
  2. `movy sui test` (Deterministischer Move-Unit-/Invarianten-Harness-Lauf)
  3. `movy sui fuzz-one --trace` (Einzel-Seed-Diagnose mit vollständigem `TreeTracer` Opcode-/Stack-Trace)
  4. `movy sui replay-seed --trace` (Deterministische Crash-Minimierung & Reproduktion gegen Checkpoint-Fork)
  5. `movy sui static-analysis` (Statischer Vorfilter, gefiltert durch `Rule 8` gegen `StaticUncheckedReturn`-Rauschen)
  6. `movy analysis export-repo-info` (Modul-, Struct-, Ability- und Entrypoint-Metadatenexport für Kùzu L2)
  7. `movy analysis call-graph` (Inter-modulare Aufrufkanten inkl. `public(package)` & Dynamic Dispatch)
  8. `movy analysis type-graph` (Hot-Potato Producer/Consumer Bijektion: Typen ohne `drop` und `store`)
- **Die 7 kompilierten SHADOW-Adapter-Crates (`crates_movy_adapted/`):** Verbinden Movy Zero-Copy mit unserem 4D-Archiv, dem Pyth-PTB-Injektor, dem `FlashWrapper`, dem `TreeTracer`-SMT-Exporter und dem Anti-FP-Gate.

### § 3.2 Behebung der 5 kritischen Movy-Laufzeitblockaden (`docs/70` Live-Befund)
Auf der Master-VM erzielten `cetus_clmm` (+169), `deepbook` (+99), `navi_prime` (+57) und `triplet1` (+280) kontinuierlich Crashes, während **`x_oracle` (94 % CPU) und `triplet2_scallop_suilend_xoracle` (74 % CPU) bei 0 Crashes stagnierten**. Wir beheben alle 5 Ursachen:
1. **Re-Aktivierung des `FlashWrapper` (`movy-fuzz/src/operations/sui_fuzz.rs:162-206`):** Entkommentieren und typ-sicheres Paaren von `flash_loan` (Command 0) und `repay_flash_loan` (Command $N$) über den `type-graph` Hot-Potato-Matcher (`Receipt<Pool>` ohne `drop`), sodass Multi-Hop-PTBs mit realer Flash-Liquidität starten.
2. **4-Stufen Pyth Hermes Pull-Oracle PTB-Präfix-Injektion (clientseitig im PTB, niemals hart im Move-Modul verdrahtet — bestätigt via Pyth Sui Docs):**
   - `Cmd 0`: `wormhole::vaa::parse_and_verify(&wormhole_state, vaa_bytes, &clock)` (`0x6`)
   - `Cmd 1`: `pyth::price_info::create_price_infos_hot_potato(&pyth_state, verified_vaas, &clock)`
   - `Cmd 2`: `pyth::pyth::update_single_price_feed(&pyth_state, hot_potato, &mut price_info_obj, fee_coin, &clock)`
   - `Cmd 3`: `pyth::price_info::destroy_price_infos_hot_potato(hot_potato)` $\longrightarrow$ anschließend Aufruf von `x_oracle` / `scallop` / `suilend` mit frischem `&PriceInfoObject` (`timestamp == clock - lag_delta`).
3. **Zero-Copy `/dev/shm` `RocksCachedStore` (`memmap2`):** Jeder parallele Movy-Worker liest den Checkpoint-Snapshot read-only aus `/dev/shm/sui_fork_cp_*` mit Thread-lokalem Copy-on-Write Overlay (0 RocksDB `LOCK`-Kollisionen).
4. **Fix des `InfiniteLoopOracle`:** Unterscheidung echter Rücksprünge (`BackEdge: dst_pc <= src_pc` mit Gas-Erschöpfung) von langen linearen DeFi-Mathematik-Pfaden, um Fehlalarme in `Q64.64`-Schleifen zu eliminieren.
5. **Aktive Oracle-Assertion-Zählung (`oracle_assertions_checked > 0`):** Verhindert leere Läufe (`REJECTED_TELEMETRY_MOVY_NO_ORACLE`).

### § 3.3 Die 8 orthogonalen Verifikationsframeworks inkl. 4-Stufen-Decompiler-Kaskade (`docs/15`)
1. **Asymptotic `sui-prover` v1.5.3 + Boogie v3.5.8:** Move-2024-kompatible Attribut-Spezifikationen `#[ext(spec(prove, target = ...))]` (`prover::requires`, `prover::ensures`, `prover::asserts`, `prover::old`) inkl. automatischem **Vacuity-Check** (`asserts(false)`-Gegenprobe).
2. **Certora `cvlm` (`cvl-move-proto`):** Ghost-Zustandsvariablen (`ghost_pre_reserve_u256`, `ghost_post_reserve_u256`) und parametrische Horn-Clause-Regeln für modulübergreifende Solvenz.
3. **Echter Dual-Solver 256-Bit `QF_BV` SMT Racer (`Z3` + `cvc5` parallel in [`prover_smt.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs)):**
   - Behebt die Ein-Solver-Lücke in `prover_smt.rs:154-164`: Startet `z3 -smt2` und `cvc5 --lang smt2` parallel via `tokio::join!` / `tokio::select!`; für `Gate B` / `Rule 1` wird die Disjunktheit der Solver-Familien (`Z3` vs. `cvc5`) protokolliert.
4. **4-Stufen Bytecode-Decompiler- & Rekompilierungs-Kaskade ([`docs/15`](file:///c:/Users/User/Desktop/Shadow1/docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md)):**
   - *Stufe 4a:* `sui move disassemble` (exakte Bytecode-Instruktionen, Struct-Abilities & Constant-Pool-Wahrheit).
   - *Stufe 4b:* Zellic `movetool` (schnelle Paket-Abhängigkeits- & Signatur-Inspektion).
   - *Stufe 4c:* Verichains `Revela` (100 % Stackless-IR- & strukturierte CFG-Rekonstruktion für Closed-Source-Pakete und $V_{\text{old}} \to V_{\text{new}}$ Upgrade-Diffs). **Wichtig:** Der synthetische Fallback in [`prover_smt.rs:241-252`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs#L241-L252) (`"market::Market"`) wird vollständig entfernt und durch einen echten Fehlerstatus `Err("Revela binary or .mv bytecode missing")` ersetzt!
   - *Stufe 4d:* **SHADOW-MAD Repair Loop** (inspiriert durch `SuiGPT MAD`, `arXiv:2410.15275`, steigert Rekompilierbarkeit von `73,3 %` auf `> 88,5 %`): Deterministischer `sui move build --lint` Diagnose-Parser repariert fehlende `use`-Imports, Ability-Annotationen und Typ-Aliase auf Revela-Output, damit `sui-prover` und `cvlm` auch auf Closed-Source-Mainnet-Upgrades laufen können.
5. **`MoveScanner` (`arXiv:2508.17964`):** Alle 12 modulübergreifenden Sicherheits-Templates `CAP-01..TIME-12`.
6. **`Skry` Datalog (Soufflé/Ascent) + `tree-sitter-move`:** Extrahiert deterministisch alle 8 strukturellen Kantentypen (`1.420+` Fakten pro Paket) inkl. Move-2024 `inline fun` Non-Local-Return-Erkennung (`DOM-073`) und `enum`-Varianten-Prüfung (`DOM-074`).
7. **`Knowdit` / `ReX` / `ItyFuzz` (`sui-fuzzer`):** Semantisches Bipartit-Matching zwischen Domänenmustern und Ziel-AST sowie Stateful Suffix-Chaining.
8. **`PARALLAX / sui-fork-real`:** Reine HTTP/2 Tonic gRPC Replay-Engine (`sui.rpc.v2`) auf Ports `:9002` (CP `339738000`) und `:9005` (CP `341905794`) für exakte Netto-Profit-Messung (`Gate C`).

---

## Kapitel 4: Multi-Tier Graphen (Kùzu L2, Neo4j 5.26+ L3, Spanner, BigQuery ISO GQL), Domänenwissen (`DOM-001..075`) & Invarianten-Compiler

### § 4.1 End-to-End Graph-Topologie unter `shadow-511912` (`silaeren2018@protonmail.com`)

```mermaid
flowchart LR
    GCS["GCS Buckets (shadow-511912)<br/>gs://shadow-511912-asi-arch-artifacts"] --> BQ["BigQuery Cyber Lake (L4)<br/>shadow-511912.shadow_asi_arch<br/>ISO GQL CREATE PROPERTY GRAPH + 6 TVFs"]
    BQ <--> SPAN["Cloud Spanner (L4 Global)<br/>ShadowUnifiedGraph<br/>GraphNode / GraphEdge"]
    SPAN <--> NEO["Neo4j 5.26+ (L3 Warm)<br/>bolt://:7687<br/>16.376 Nodes / 173.309 Rels"]
    NEO <--> KUZU["KùzuDB Embedded CPG (L2 Hot < 2ms)<br/>8 Datalog-Kanten (124.580 Edges)<br/>Gewichte W1..W10 -> 796 Missionen"]
    KUZU <--> MEM["System-3 Ring (L1 Sub-ms)<br/>Sophia III SQLite + Cognee ECL<br/>PUMA MeTTa + Graphnosis .gai"]
```

1. **KùzuDB Embedded CPG (L2, [`edge_memory/kuzu_cpg_engine.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py)):**
   - **Ergänzung der 8 fehlenden deterministischen Datalog-Kantentabellen (`report_graphs_spanner_pipelines.md`):**
     1. `WRITES_SHARED` (`FunctionNode -> SharedObjectNode`, Gewicht `W1`)
     2. `READS_FEED` (`FunctionNode -> SharedObjectNode` [Pyth/Supra/xOracle], Gewicht `W2`)
     3. `GUARDS` (`FunctionNode -> FunctionNode` / `AssertGuard`, Gewicht `W3`)
     4. `UPGRADED_FROM` (`ProtocolNode -> ProtocolNode` [$V_{\text{new}} \to V_{\text{old}}$], Gewicht `W4`)
     5. `PINNED_TO` (`ProtocolNode -> ProtocolNode` [Downstream Dependency Skew], Gewicht `W5`)
     6. `TAKES_CAP` (`FunctionNode -> SharedObjectNode` [`AdminCap`/`OperatorCap`/`SubAccountCap`], Gewicht `W6`)
     7. `CHECKS_SENDER` (`FunctionNode -> FunctionNode` [`tx_context::sender`], Gewicht `W7`)
     8. `WRAPS_OBJECT` (`SharedObjectNode -> SharedObjectNode` [DOF / Dynamic Field / Hot Potato], Gewicht `W8..W10`)
   - Enforces die **7 Assertion-Status** (`Extracted`, `Inferred`, `Hypothesized`, `Tested`, `Confirmed`, `Contradicted`, `Stale` aus [`dual_graph.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs)).
2. **Neo4j 5.26+ (L3 Warm Graph & Multi-Hop Exploration):**
   - Bidirektionaler Batch-Sync mit Kùzu L2; hält die Dual-Graph-Trennung (`PROTOCOL_GRAPH` vs. `EXECUTION_GRAPH`), `:CORROBORATES_FINDING`, `:VERIFIES_DEFECT_IN` und `:UPGRADES_IMMUTABLY_TO` für variable Pfadtiefen `1..6` Hops bereit und dient als Failover bei RAM-Limits auf Edge-Knoten.
3. **Cloud Spanner (`ShadowUnifiedGraph`) & BigQuery (`shadow-511912.shadow_asi_arch`, ISO/IEC GQL):**
   - Alle Referenzen werden über [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json) strikt auf Projekt **`shadow-511912`** (`silaeren2018@protonmail.com`) aufgelöst.
   - BigQuery Property Graph DDL (`CREATE OR REPLACE PROPERTY GRAPH shadow-511912.shadow_asi_arch.shadow_dual_cpg`) projiziert `Function`, `SharedObject`, `DefectClass`, `SecurityProperty` und `Finding` für native ISO-GQL-Multi-Hop-Abfragen via `GRAPH_TABLE(... MATCH (p1:Function)-[:WRITES_SHARED]->(s:SharedObject)<-[:WRITES_SHARED]-(p2:Function) ...)` plus die 6 analytischen TVFs (`tvf_4d_candidate_triplets`, `tvf_cross_version_skew`, `tvf_oracle_lag_paths`, `tvf_anti_fp_audit`, `tvf_ucb1_arm_telemetry`, `tvf_leontief_contagion`).

### § 4.2 Kognitiver System-3-Gedächtnisring (`Cognitive 1` & `Cognitive 3`)
- **Sophia III Episodic Memory ([`sophia_episodic_memory.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py), SQLite WAL `< 0,2 ms`):** Schlüssel $\text{SHA-256}(\text{ast\_topology} \,\|\, \text{invariant\_id} \,\|\, \text{package\_digest})$ überspringt widerlegte Sackgassen (`negative_cache == 1`) ohne LLM-Aufruf (80–90 % Token-Ersparnis) und injiziert bewährte Beweistrajektorien.
- **Cognee ECL ([`cognee_ecl_feedback.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py)):** Deterministischer Extract-Cognify-Load-Zyklus klassifiziert Gate-Abweisungen (`ADMIN_PAUSE_CAP_FP`, `ORACLE_CONFIDENCE_LAG_FP`, `MISSING_HARNESS_HELPER`, `OVERCONSTRAINED_SPEC`), generiert automatische `requires`-Prämissen-Reparaturen und speist $\Delta_{\text{Cognee}} \in [-0{,}40, -0{,}05]$ in den D-UCB1-Banditen zurück.
- **PUMA MeTTa Hypergraph & Graphnosis `.gai`:** Symbolische Regel-Inferenz über höherstufige Typ-Beziehungen (`HotPotato` $\times$ `DynamicField` $\times$ `MacroLambda`) und kompakte `.gai`-Nachbarschafts-Serialisierung für das `< 1.500`-Token-Kontextpaket (`MinimalAiContextPacket` in [`search_planner.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs#L204-L237)).

### § 4.3 Vollständiges Domänenwissen (`DOM-001` bis `DOM-075`)
Synchronisation von `data/knowledge/advanced_domain_catalog.json`, Kùzu L2, Neo4j L3 und BigQuery auf **alle 75 kanonischen Domänenmuster** (`docs/13` + `docs/16 §4`):
- `DOM-001..DOM-068`: Bestehende 68 DeFi-/Sui-Muster (Cetus, NAVI, Scallop, Suilend, DeepBook v3, Bucket, Turbos, Kriya, Haedal, Sui Native Bridge).
- **Neu verankerte 7 Muster (`DOM-069..DOM-075` aus `docs/16`):**
  - `DOM-069` (`Volo Vault $3.5M OperatorCap Unbounded Withdrawal`, Klasse `C1`)
  - `DOM-070` (`Aftermath PERP $1.14M Negative Builder Fee Collateral Inflation`, Klasse `B2`)
  - `DOM-071` (`Bluefin v2 Margin Bank SubAccountCap Drain`, Klasse `C1`)
  - `DOM-072` (`Bluefin v2 Liquidation Haircut & Negative Equity Waterfall Leak`, Klasse `F2`)
  - `DOM-073` (`Move 2024 inline fun Macro Non-Local Return Invariant Skip`, Klasse `C3`)
  - `DOM-074` (`Move 2024 Native Enum Variant Upgrade BCS Desync`, Klasse `D5`)
  - `DOM-075` (`Off-Chain Indexer Event vs Dynamic Field Mutation Desync`, Klasse `F5`)
- Verknüpft mit allen **16 Ground-Truth-Kalibrierpaaren (`CALIB-01..CALIB-16`)** (jedes Paar muss auf $V_{\text{vuln}}$ `SAT`/Violation und auf $V_{\text{patched}}$ `UNSAT`/0 FP liefern!) und **20 `PropertySpec`-Templates (`CAP-01..TIME-12`, `INV-13..INV-20`)**.

### § 4.4 Deterministischer `TypedPredicateAst` 7-Artefakt-Compiler
Aktuell gibt [`crates/property-backends/src/compiler.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/compiler.rs) in `compile_all()` leere Strings und `CompilerStatus::Unexpressible` zurück, was die gesamte Kampagnen-Engine in `S0Idle` blockiert. Wir implementieren einen echten, typisierten **Prädikats-AST-Übersetzer (`TypedPredicateAst`)**, der nur dann `CompilerStatus::Supported` setzt, wenn alle Variablen, Typen (`u64`, `u128`, `u256`, `Q64.64`, `ObjectID`, `Timestamp`) und Relationen syntaktisch vollständig in **alle 7 Zielartefakte** übersetzt wurden (und nicht-ausdrückbare Ausdrücke ehrlich als `Unexpressible` belässt):
1. **Movy Dynamic Oracle Config (`JSON`/`TOML`)** inkl. Pyth-Präfix & `FlashWrapper`-Bindung
2. **Movy Concolic / TreeTracer Branch-Target-Hook** (Zero-Belobog Ersatz für Concolic-Queue)
3. **256-Bit `QF_BV` SMT-LIB2 Theorem** (kompatibel für `Z3` **und** `cvc5`)
4. **Asymptotic `sui-prover` Move-2024 Spec** (`#[ext(spec(prove, target = ...))]` + Non-Vacuity-Probe)
5. **Certora `cvlm` Manifest-Regel** (`#[cvlm::manifest::rule(...)]` + `cvlm::ghost`)
6. **Ausführbarer Sui Move Regressionstest** (`#[test]` / `#[expected_failure]`)
7. **PARALLAX `sui-fork-real` gRPC Replay-Payload** (`SimulateTransaction` Protobuf-Deskriptor)

---

## Kapitel 5: Phasenweiser Ausführungs-, Debug-, Unit-Test- & Live-Telemetrie-Plan

> [!IMPORTANT]
> **Prüf- & Disziplin-Protokoll vor und während jeder Phase:** Vor jedem Schritt werden Binaries, Pakete und aktive Prozesse verifiziert; nach jedem logischen Modulblock folgen gezielte Unit-Tests (`cargo test` / `pytest`), und bei Laufzeit-Jobs werden Logs & Metriken live verfolgt und diagnostiziert.

### § 5.1 Phase 0: Pre-Flight Toolchain-, Package- & Account-Verifikation
1. **Lokale & Cloud-Kontoprüfung (`silaeren2018@protonmail.com` / `shadow-511912`):**
   - Prüfung von [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json), [`docs/progress.json`](file:///c:/Users/User/Desktop/Shadow1/docs/progress.json) und [`docs/coordination.json`](file:///c:/Users/User/Desktop/Shadow1/docs/coordination.json) (Sicherstellung, dass kein Eingriff in Copilots `W1`-Job erfolgt).
   - Verifikation der lokalen Toolchains (`cargo --version`, `rustc --version`, `python --version`, `z3 --version`, `cvc5 --version`, Python-Module `kuzu`, `sqlite3`, `z3-solver`) sowie Erreichbarkeits- & Paketcheck der Worker-VM (`movy --version`, `sui-prover --version`, `boogie /version`, `revela --help`, gRPC `:9002`/`:9005`, `/dev/shm` freier Speicher).
2. **Persistenz der fehlenden `.user_uploaded`-Berichte in `Shadow1/docs/`:**
   - Speichern von `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` und `docs/71_REPORT_GRAPHS_SPANNER_PIPELINES.md` sowie Korrektur der verschobenen Markov-Zeilen in [`docs/00-MASTER-ARCHITECTURE-PLAN.md §24.4`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md#L2291-L2337).

### § 5.2 Phase 1: Mathematischer Kern-Fix & Unit-Tests
1. **[`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs):**
   - Ergänzung der Garivier-Moulines Discounted-UCB1 Statistik ($\bar{N}_{k,t}(\gamma), \bar{W}_{k,t}(\gamma), \bar{t}(\gamma)$) unter Beibehaltung der exakten `reserve_pulls`- & `TrackedSelection`-Invarianten.
   - Umbau der Cognee-Penalty auf normierten Offset $\Delta_{\text{Cognee}}(k) \in [-0{,}40, 0]$ ohne synthetische Pull-Inflation.
   - Bugfix in `AntiLoopCircuitBreaker::record_step` (`(None, Some(_)) => false` + `has_prior_observation`).
2. **[`rust_controller/src/scheduler_mmode.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs):**
   - Erweiterung des MAP-Elites-Gitters auf echte **4D-Koordinaten** `(d1_protocol_ver, d2_channel, d3_dof_depth, d4_time_window)` mit **5D-Pareto-Dominanz** & **10D M-Mode Front**; strikte 9-Zustands-Kantenprüfung in `MarkovCampaignMachine::transition`.
3. **[`rust_controller/src/accumulation_engine.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs) & [`result_schema.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs):**
   - Überlaufsichere 256-Bit/`i128`-Akkumulation über alle **5 Zeitfenster $W_1\dots W_5$** und 6 Stores.
   - Schließung der `delta_accum_usd == 0.0` / `< $0.01` Sicherheitslücke in `result_schema.rs` durch das vereinigte **10-Prädikat $\Phi_{\text{filter}}$** (`Gate A` Mock-Quarantäne, `Gate B` Bayes $\ge 93{,}46\%$, `Gate D` Circuit Breaker + 0 Patched-GT-FP, `Gate C` Netto-Profit $> \$100{,}00$, `Rule 8` `balance::join` Guard).
4. **Verifikationsbefehl Phase 1:**
   ```powershell
   cargo test --manifest-path rust_controller/Cargo.toml --lib
   cargo test --manifest-path Cargo.toml -p shadow-campaign-controller -p shadow-scheduler -p shadow-validators
   ```

### § 5.3 Phase 2: `TypedPredicateAst` 7-Artefakt-Compiler & Echter Dual-Solver Racer (`Z3` + `cvc5`)
1. **[`crates/property-backends/src/compiler.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/compiler.rs) & [`rust_controller/src/property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs):**
   - Implementierung von `TypedPredicateAst` für alle `M1..M8` Arithmetikmodelle (inkl. exakter `checked_shlw` Doppel-Defekt-Formel in `QF_BV256`, Move-2024 `#[ext(spec(prove))]`, `cvlm`-Ghost-Regeln, Movy-Config und PARALLAX-Payload).
   - Aktualisierung/Ergänzung der Unit-Tests in `crates/campaign-controller/src/lib.rs`: Valide `TypedPredicateAst`-Spezifikationen durchlaufen `S0 -> S1 -> ... -> S8` (bzw. `S7` für die 3 Negativ-Fixtures `identical_solvers`, `vacuous_requires`, `zero_profit`!), während wirklich unausdrückbare Prädikate weiterhin sauber mit `CompilerStatus::Unexpressible` in `S0` abgewiesen werden.
2. **[`rust_controller/src/prover_smt.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs):**
   - Echter paralleler Dual-Solver-Racer (`Z3` + `cvc5`) mit exakter `SAT`/`UNSAT`-Kreuzvalidierung; restlose Entfernung des synthetischen `"market::Market"`-Fallbacks in `decompile_package` zugunsten der 4-Stufen-Decompiler-Kaskade (`sui move disassemble` $\to$ `movetool` $\to$ `Revela` $\to$ `SHADOW-MAD`).
3. **Verifikationsbefehl Phase 2:**
   ```powershell
   cargo test --manifest-path Cargo.toml -p shadow-property-backends -p shadow-campaign-controller
   ```

### § 5.4 Phase 3: Movy v0.0.4 Komplett-Aktivierung (Pyth 4-Step PTB, `FlashWrapper`, `/dev/shm`)
1. **Movy-Adapter & CLI-Wiring ([`rust_controller/src/framework_adapters.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs) & `crates_movy_adapted/`):**
   - Exakte Builder für alle 8 Movy-Subcommands (`fuzz`, `test`, `fuzz-one --trace`, `replay-seed --trace`, `static-analysis`, `export-repo-info`, `call-graph`, `type-graph`).
   - Integration des 4-Stufen Pyth Hermes Pull-PTB-Präfixes, des typ-gepaarten `FlashWrapper`, der 4 Guard-Inversions-Gesetze und des `/dev/shm` `RocksCachedStore`-Overlays.
2. **Kalibrier- & Live-Harness-Prüfung:**
   - Nachweis auf den Kalibrierpaaren `CALIB-01..16` (z. B. `checked_shlw` `vuln` $\implies$ `SAT` bei $n = 2^{192}$, gepatchtes Cetus Mainnet $\implies$ `UNSAT` / `0 FP`) sowie Live-Diagnose für `x_oracle` und `triplet2_scallop_suilend_xoracle` (`oracle_assertions_checked > 0`, `entry_abort_rate < 0.25`).

### § 5.5 Phase 4: Graph- & Domänen-Synchronisation (`DOM-069..075`, Kùzu L2, Neo4j L3, Spanner & BigQuery `shadow-511912`)
1. **Domänenkatalog & [`edge_memory/kuzu_cpg_engine.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py):**
   - Erweiterung auf alle **75 Domänenmuster (`DOM-001..DOM-075`)** und Anlage der **8 deterministischen Datalog-Relationstabellen** (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT` mit Gewichten `W1..W10`).
2. **Cloud-Graph-DDL & Zielprojekt-Alignment (`shadow-511912`):**
   - Bereitstellung/Prüfung der BigQuery ISO-GQL `CREATE OR REPLACE PROPERTY GRAPH`-DDL, der 6 analytischen TVFs und der Cloud Spanner `ShadowUnifiedGraph`-Synchronisation ausschließlich gegen die Ressourcen aus [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json) (`shadow-511912`).
3. **Verifikationsbefehl Phase 4:**
   ```powershell
   pytest tests/ -k "kuzu or sophia or cognee or domain" -v
   ```

### § 5.6 Phase 5: Geschlossener 4-Phasen-Regelkreis & Live-Log-Diagnose
Ausführung eines vollständigen End-to-End-Verifikationszyklus (`Cognitive 1` Recall & 796 CPG-Filter $\to$ `Cognitive 2` 7-Artefakt-Synthese + Pyth PTB $\to$ `Exec` Movy v0.0.4 + Dual-Solver `Z3`/`cvc5` + `sui-prover` $\to$ `Cognitive 3` 10-Prädikat-Gate `A -> B -> D -> C` + Reverse-ETL in Sophia III, Cognee ECL, Kùzu L2, Neo4j L3, Spanner & BigQuery `shadow-511912`) mit kontinuierlichem Live-Monitoring der tatsächlichen Movy-Loader-/Snapshot-/Replaypfade und Prometheus-Metriken (`:9090`/`:9101`). Externe Forkports `:9002`/`:9005` sind keine Voraussetzung für Movy; deren Einsatz ist nur für einen gesondert begründeten Validierungspfad zulässig (siehe §6.7).


## Kapitel 6: Verbindliche Umsetzung v10.1 — Wiederherstellung und verteilte Rollen

### § 6.1 Quellen, Zuständigkeit und tatsächlicher Status

Bestehender Betrieb vom 30.10., Entwicklung bis 07.11., heutiges main und erhaltene VM werden pro Fähigkeit mit Quellpfad, Hash, Aufrufer, Speicher, Startbefehl und Laufnachweis abgeglichen. Vault-Code wird selektiv übernommen; neuere Korrekturen bleiben erhalten. Archivcode mit festen Erfolgsmesswerten ist keine ausführbare Evidenzquelle. Dokumentierte Architektur bleibt Grundlage.

W1 Migration, Abschaltung und Kostenabschluss bleiben exklusiv bei Copilot. R1 Quellenvergleich, R2 Mathematik, R3 Frameworks, R4 Gedächtnis und R5 CI werden getrennt bearbeitet. Subagenten dürfen nur zugewiesene Dateien ändern; Remoteaktionen und Git-Publikation führt der Koordinator aus. Modellnamen sind erst nach tatsächlicher Verfügbarkeit als aktiv auszuweisen.

### § 6.2 Jetson-/PC-Funktionen vollständig erhalten

Logische Rollen bleiben erhalten, physische Knoten dürfen durch explizit zugeordnete Ersatzworker ersetzt werden. Jetson: Sophia-Recall, Cognee-Feedback, Kuzu, Graphnosis, PUMA und Auswahlsteuerung; Ubuntu: gemeinsamer Neo4j-Graph mit geschütztem Workerzugriff; Windows: IDE/MCP, Aufgaben und Ergebnisrücklauf; Heavy-Worker: Movy, Prover, Solver, Decompiler und Forks; Cloud: BigQuery/Spanner/Wissensprojektionen. Historische IPs sind keine aktuellen Endpunkte. Pro zustandsbehaftetem Speicher bleibt ein Writer zuständig; Fallback erzeugt keinen zweiten widersprüchlichen Gedächtnisstand.

### § 6.3 Verbindliche mathematische Präzisierungen gegenüber Kapitel 2

4.060 × 92 = 373.520 ist korrekt. 12.458 × 30 = 373.740 ist ein anderer Funktions-/Defekt-Evaluierungsraum. 4.060 → 796 bedeutet 80,3940887 Prozent Reduktion. Missionskoordinaten (Protokoll/Defekt/Objekte/Typen-Seed) und Verhaltensdeskriptoren (Kanal/Tiefe/Zeitfenster) erhalten getrennte Typen. Markovmodell, erlaubte FSM-Kanten und empirische Schätzungen bleiben getrennt. Historische Bounty-Wahrscheinlichkeiten und Leontief-Schäden sind Modellwerte. U256 und finanzielle Akkumulation verwenden exakte Werte; zwei SMT-Solver sind keine unabhängigen wirtschaftlichen Zeugen.

### § 6.4 Minimale gemeinsame Verträge und Nachweise

Rollenbindung: logische Rolle, ausführender Knoten, Status. Auftragskontext: task_id, Commit, Paketdigest, Checkpoint, Toolversionen, Ressourcenbudget. Ergebnis: Prozessstatus, fachlicher Verdict, Artefakte, Messwerte. Erfahrung: Mission, Ursache, Policyversion und Upgradeinvalidierung. Bestehende Formate weiterverwenden; nötige Konversion explizit machen. Alle acht Movy-Subcommands einzeln nachweisen; native Crates getrennt von SHADOW und Adaptern zählen. Ray/Dataproc nur nach vorhandenen Aufrufern/Jobs einordnen, nicht automatisch bereitstellen.

### § 6.5 Umsetzung und Abnahme

Quellenvergleich und Mathematik parallel; gezielte Wiederherstellung; Cloud-Vertragstests und Speicherrundläufe; vollständiger Referenzloop; Original-/Ersatzknoten prüfen; danach skalieren. Positiv/Negativ-Kalibrierfälle, korrekte Objektzuordnung plus echte Invariante, Solverunknown/Timeout/Fehler/Konflikt, nativer Replay, Graphprovenienz, Erfahrung über Neustart, Upgradeinvalidierung und Knotenausfall werden nachgewiesen. Berichte dauerhaft in Shadow1 oder verlinktem Artefaktspeicher; tmp nur Arbeitsverzeichnis. Dashboard enthält tatsächlichen Knoten, Revision, Tool, Datenalter und Ressourcen. Keine exakte Desktop-Tokenzahl ohne Usagequelle behaupten.


### § 6.6 Anpassung der alten Knoten und Umsetzungsergebnis

Jetson und Ubuntu-PC gehören zum Erstsystem. Verfügbare Funktionen übernehmen, aber heutige Konto-/Ressourcenauflösung, versionierte Missionen, Ergebnisverdicts und Writerverantwortung anbinden. Keine historische Adresse als globale Defaultkonfiguration reaktivieren. Der laufende Jetsondienst und seine Daten bleiben bis zur geprüften Übergabe erhalten. Vor Umschaltung: bestehenden Writer kontrolliert abgeben, kompatible Speicherabnahme, danach einen neuen Writer starten; keine automatische geteilte Schreibhoheit.

Erste Umsetzung auf main6d5563b cloudgeprüft: Python23, Controller7, Mathematik5, Compiler3 Tests; vier Jobs erfolgreich. Noch offen: vollständige signed-U256-Akkumulation, echte 4D-Archivnutzung, dynamischer Reward am produktiven Aufrufer, ausführbare PTBs und native Forktransportbindung, Graph-Exporter und durchgehender Regelkreis. Sieben erzeugte Artefaktarten sind Entwürfe mit RequiresAssumptions, keine bereits durch alle Tools kompilierten Programme.


### § 6.7 Laufzeitkorrektur: Movy benötigt keinen externen Belobog-Fork

Docs09§7.0 und aktuelle Nutzerkorrektur: Movy-eigener Loader/Snapshot/Replay ist zuerst zu aktivieren. Native Forkports sind keine zwingende Abhängigkeit. Alle anderen Frameworks anhand tatsächlicher Runner und Git-/Vault-Implementierungen anbinden. Proton shadow-control existiert und ist per IAP zugänglich; runtime mapping aktualisiert. Quelldaten und Zielkopie weisen Sophia-Delta auf; keine automatische Zusammenführung.


---

## Kapitel 7: Forensisch Verifizierte 5-Knoten-Topologie, 601 Movy-Symbole, Wormhole/Pyth-5-Arg Fix & 8-Phasen-Abnahme (Stand: 15.11.2026)

### § 7.1 Die 5 Verifizierten Physischen & Cloud-Systemknoten (15.11.2026)
Nachweise: [`vm-full-storage-bq-and-crate-execution-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/vm-full-storage-bq-and-crate-execution-2026-11-15.json), [`live-diagnostics-cpu-ram-processes-graphs-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/live-diagnostics-cpu-ram-processes-graphs-2026-11-15.json), [`web-github-mcp-movy-belobog-pyth-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/web-github-mcp-movy-belobog-pyth-audit-2026-11-15.json), [`phase7-8-storage-ring-tvf-openclaw-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/phase7-8-storage-ring-tvf-openclaw-2026-11-15.json).

| Knoten | Hardware / IP / Projekt | Verifizierte Speicher, Datenbanken & Größen | Live-Ressourcen & Status |
| :--- | :--- | :--- | :--- |
| **1. GCP Cloud-VM `shadow-control`** | `shadow-511912` (`europe-west3-a`), `10.156.0.2`, 12 vCPUs, 96,5 GB RAM, 375 GB NVMe (`/mnt/disks/shadow-data`) + 4 RO-Recovery-Disks (`/mnt/ro/pd1_prover35g`, `pd2_heavyworker30g`, `pd3_revela30g`, `heavy100`) | • **Primäre Kùzu-DB:** `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` (**`1,10 GB` / `1.184.139.264` Bytes**, 27 Tabellen)<br>• **Sophia III SQLite:** `asi_arch_memory.db` (**`7,5 MB`**, `PRAGMA integrity_check = ok`: **`6.105` `sophia_episodes`**, **`6.576` `cognee_telemetry_events`**, **`3.185` `verified_findings_v4`**, **`485` `multi_defect_combinations`**, **`75` `domain_patterns`**, **`0` ungeclampte `cognee_fp_penalties`**)<br>• **Movy Snapshots:** `/mnt/disks/shadow-data/movy_runs/*/output_latest/` (**`184 MB` `env.bin`** + **`649 MB` `fuzz_meta.json`**) | **ONLINE & VERIFIED**<br>Load Avg: `0.14, 0.15, 0.23`<br>RAM frei: `93.404 MB` (`3,25%` genutzt)<br>`/dev/shm`: `32 GB` (`1%` genutzt, `/dev/shm/shadow_ipc/` live aktiv). |
| **2. GCP BigQuery & GCS (`shadow-511912`)** | Region `europe-west3` (`silaeren2018@protonmail.com`) | • **`shadow_asi_arch`:** **109 Tabellen/Views (`891.732` Zeilen)**: `autonomous_bqai_discovery_findings` (`405.312`), `function_defect_eval_space` (**`373.740`**), `verified_invariants` (`21.086`), `canonical_function_nodes` (`12.447`), `dual_graph_edges` (`5.009`), `full_sui_move_security_corpus` (`5.004`), `dual_graph_nodes` (`4.749`), `combinatorics_4060_full` (**`4.060`**), `defect_triples_pareto_796` / `triplet_4d_missions` (**`796`**), `combinatorics_485_multi_defect_catalog` (`485`), `mathematical_markov_chain` (**`9`**)<br>• **`sui_security_graph`:** 2 Tabellen (**`9.704` Zeilen**)<br>• **Alle 6 TVFs aktiv:** `tvf_detect_cyclic_exploit_chains`, `tvf_shortest_path_to_capability`, `tvf_shared_object_contention_ranking`, `tvf_hybrid_vector_and_graph_search`, `tvf_multi_hop_flash_loan_paths`, `tvf_derive_cross_protocol_4d_missions`<br>• **GCS-Backup:** `heavy_worker_spot_archive.tar.zst` (**`1,24 GB`**), `prover_worker_spot_archive.tar.zst` (**`1,98 GB`**) | **ONLINE & PROMOTED**<br>Alle 109 Tabellen & 6 TVFs mit echten `SELECT`-Abfragen verifiziert. |
| **3. GCP Cloud Spanner (`shadow1`)** | `regional-europe-west3` (`ShadowUnifiedGraph`) | • `GraphNode` (**`1.670`**), `GraphEdge` (**`1.999`**), `VerifiedFinding` (**`542`**), `FrameworkExecution` (`5`), `ShadowDocumentationIndex` (`19`)<br>• Property Graph `ShadowUnifiedGraph` (GQL / ISO-SQL) | **READY**<br>Spanner-Export & GQL-DDL verifiziert. |
| **4. Ubuntu PC Graph-Server** | `192.168.178.41` (`:7474` HTTP / `:7687` Bolt) | • **Neo4j v5.26.24:** `/home/ff/neo4j/data` (**`776 MB`**, inkl. `771 MB` Transaktionslogs)<br>• **Live-Graph:** **`2.119` Knoten** (`801` `MissionTripletNode`, `489` `MultiDefectComboNode`, `82` `DomainPatternNode`, `30` `DefectClassNode`, `20` `PropertySpecTemplateNode`, `21` `VerifiedBounty`, `10` `VerifiedFinding`) & **`456` Kanten** | **ONLINE & SANITISED**<br>`0` Belobog-/Rule-9-Verstöße (`0,7–1,6 ms` LAN RTT). |
| **5. Jetson Orin Nano Edge & Windows Control Plane** | Jetson: `192.168.178.36:22` (`:8090`, `:18789`)<br>Windows: `127.0.0.1:18789` (OpenClaw `gpt-6.1-sol`) | • **Jetson:** `/home/or/shadow1/data/memory/kuzu_db` (**`135,6 MB`**) + `sync_delta_log.jsonl` (**`125,6 MB`**) + `graphnosis.gai` (`145 KB`) + `move_rules.metta` + 5 `knowledge_stores/` (`graphwissen`, `codewissen`, `laufzeitwissen`, `verifikationswissen` mit 12 Invarianten-JSONs, `dokuwissen`) + 18-Dateien Original-`rust_controller` (0 Vertex-AI-Refs)<br>• **Windows:** [`function_defect_eval_space_373740.jsonl.gz`](file:///c:/Users/User/Desktop/Shadow1/data/corpus/function_defect_eval_space_373740.jsonl.gz) (`373.740` Zeilen) | **ONLINE & VERIFIED**<br>Uptime 40 Tage, `6.143 MB` RAM frei, `0` ungeclampte Penalties. |

---

### § 7.2 Aufschlüsselung aller 601 Öffentlichen Symbole von Movy v0.0.4 & Behebung der Fork-Löschung (`-f`)
Direkt aus `/mnt/disks/shadow-data/upstream_frameworks/movy/crates` (`Commit 5f95c15e985834e0bdcf26e7a685eeb94917f694`, **10 Workspace-Crates / 20 logische Subsysteme**) inventarisiert: **601 Öffentliche Symbole** (**355 `pub fn`**, **195 `pub struct`**, **35 `pub enum`**, **16 `pub trait`** — nicht 601 Funktionen):

1. **`movy` (47 Symbole: `16 fn`, `27 struct`, `4 enum`):** `SuiArgs`, `SuiSubcommand` (`TraceTx`, `Fuzz`, `FuzzOne`, `Test`, `BuildDeploy`, `ReplaySeed`, `StaticAnalysis`), `SuiFuzzArgs`, `SuiTestArgs`, `SuiReplaySeedArgs`, `SuiTargetArgs`, `BuildIsolationArgs`, `prepare_fuzz_context`, `resolve_type_tag`, `dump_only_init`.
2. **`movy-fuzz` (115 Symbole: `70 fn`, `32 struct`, `6 trait`, `7 enum`):** `sui_fuzz::fuzz`, `SuiFuzzExecutor`, `SuperState`, `WeightedScheduler`, `MoveFuzzInputScore`, `OkFeedback`, `AppendOutcomeFeedback`, `SequenceMutator`, `ArgMutator` (`PtbMutator`), **alle 7 Oracles** (`BoolJudgementOracle`, `InfiniteLoopOracle`, `OverflowOracle`, `PrecisionLossOracle`, `ProceedsOracle`, `TypeConversionOracle`, `TypedBugOracle`), `FlashWrapper::from_venue`, `inject_pyth_pull_oracle_ptb_prefix`, `solver::solve`.
3. **`movy-replay` (110 Symbole: `72 fn`, `26 struct`, `6 trait`, `6 enum`):** `SuiTestingEnv` (`install_movy`, `install_std`, `mock_testing_std`), `SuiExecutor` (`run_ptb_with_movy_tracer_gas`, `run_tx_trace`, `run_ptb_with_gas`, `upgrade_contract`, `deploy_contract`, `very_big_gas`), **alle 4 Tracer** (`TreeTracer` mit `pprint` / `pprint_failure_views`, `TeeTracer`, `SelectiveTracer`, `LineCoverageCollector`), **`ConcolicState`** (`compare_value`, `value_to_u256`, `int_bvand_const`, `int_bvor_const`, `int_bvnot`, `int_bvxor_const`).
4. **`movy-sui` (153 Symbole: `71 fn`, `75 struct`, `3 trait`, `4 enum`):** `CachedSnapshot` (`env.bin`), `CachedStore` (`reset`, `dump_snapshot`, `restore_snapshot`), `RocksCachedStore` (`open_cf_for_read_only` mit Column Family `CF_OBJECTS = "objects"`), `GraphQlDatabase`, `DexForkedReplayStore`, `ForkedCheckpoint`, `SuiGrpcClient`, `SuiGrpcArg`, `FullCheckpoint`, `RPCCheckpoint`, `SuiCompiledPackage`, `BuildIsolation`, `resolve_local_dependency_paths`.
5. **`movy-static-analysis` (16 Symbole: `12 fn`, `4 struct`):** **Alle 5 MoveScan-Detektoren** (`bool_judgement::analyze`, `infinite_loop::analyze`, `precision_loss::analyze`, `type_conversion::analyze`, `unchecked_return::analyze`, `generate_stackless_bytecode`).
6. **`movy-analysis` (25 Symbole: `17 fn`, `6 struct`, `2 enum`):** `MoveCallGraph`, `MoveTypeGraph` (`find_consumers`, `find_producers`), `PackageWalk`, `NameLookup`, `export_repo_info`.
7. **`movy-types` (119 Symbole: `82 fn`, `24 struct`, `1 trait`, `12 enum`) & `movy-fork-tests` / `stds` / `aptos` (16 Symbole):** `MovePackageAbi`, `MoveModuleAbi`, `MoveFunctionAbi`, `MoveStructAbi`, `MoveAddress`, `FunctionIdent`, `MoveSequence`, `MoveCall`, `TestRunReport`, `OracleFinding`, `Harness`, `deploy`, `deploy_at`, `run_testing`.
8. **Technischer Schutz gegen Fork-Löschung (`assert_safe_cli_arguments`):** In `crates/movy/src/sui/fuzz.rs:79-91` ruft `-f` (`--force-removal`) `std::fs::remove_dir_all(output)` auf. Unser `MovySnapshotStoreConfig` in [`framework_adapters.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs) und [`vm_execution_bridge.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs) verbietet `-f` / `--force-removal` hart auf bestehenden Snapshot-Ordnern und lädt `env.bin` (`184 MB`) + `fuzz_meta.json` (`649 MB`) über `CachedStore::restore_snapshot` und `RocksCachedStore::open_cf_for_read_only`.

---

### § 7.3 Verifizierte Mainnet-Protokolladressen, Wormhole-Fix & 5-Argumente Pyth PTB
Durch Abgleich mit `wormhole-foundation/wormhole` und `pyth-network/pyth-crosschain` wurden zwei kritische On-Chain-Bugs behoben:
1. **Korrektur der Wormhole Mainnet Package ID in [`property_spec.rs:110`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L105-L120):**
   - Korrupte ID `0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad7621a02122b88` ersetzt durch die echte Mainnet-ID **`0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a`** (inkl. Pyth Upgraded ID `0xefbfd064480777699fd9c557a5804d72ace7bc82661fdc8d1f1a44ea6d92ee10`).
2. **Korrektur des 5. Arguments `fee: Coin<SUI>` in [`movy_adapter_sequence/src/lib.rs:79-89`](file:///c:/Users/User/Desktop/Shadow1/crates_movy_adapted/movy_adapter_sequence/src/lib.rs#L75-L95):**
   - `pyth::pyth::update_single_price_feed` verlangt 5 Argumente: `(pyth_state: &PythState, price_updates: HotPotatoVector<PriceInfo>, price_info_object: &mut PriceInfoObject, fee: Coin<SUI>, clock: &Clock)`. Das 4. Argument `GasCoinSplitFee(1)` (`SplitCoins(GasCoin, [1])`) wurde vor `Clock(0x6)` fest verdrahtet.

---

### § 7.4 Die 8 Kanonischen System-Leitungen (`L1` bis `L8`) & Port-/IPC-Matrix
- **Ports auf `shadow-control`:** `:9002` (`sui-fork-real` CP `339738000`), `:9005` (`sui-fork-real` CP `341905794`), `:9090` (`shadow-telemetry-engine`), `:9101` (`shadow-prometheus-exporter` mit **`32.476.092` Movy-Exekutionen**, **`45.615` Dual-Solver SATs** aus `60.820` Rennen, **`3.185` verifizierten Findings**, **`0` Belobog-Metriken**), `:18789` (OpenClaw Gateway `gpt-6.1-sol`), `:20201`/`:20202` (Google Cloud Ops Agent). Historische Ports `:9000`/`:9001` (`sui-rpc-shim`) sind abgeschaltet.
- **Leitungen `L1..L8`:**
  - `L1`: 256-Bit `QF_BV` SMT (`cvc5` + `Z3`) $\to$ `/dev/shm/shadow_ipc/solver_witnesses.json` (`< 5 ms` Little-Endian BCS-Seed-Injektion).
  - `L2`: Compute-Worker $\leftrightarrow$ Ubuntu PC Neo4j (`192.168.178.41:7687`) & FastMCP (12 Tools $\le 64$ Zeichen, `StorageRouter`-Failover).
  - `L3`: PC Control-Plane $\leftrightarrow$ Jetson Orin Nano (`192.168.178.36:22`, `sync_pc_jetson_memory.py` mit `reset_existing=False`).
  - `L4`: Kùzu CPG (`1,10 GB`) $\leftrightarrow$ Cognee ECL (`[-0.40, -0.15]`, $\gamma=0,95$) $\leftrightarrow$ Graphnosis `.gai` (`< 5 ms` FFI).
  - `L5`: Read-Only Gold-Historie $\to$ `shadow-511912.shadow_asi_arch` (`109` Tabellen, `373.740` Evaluationsraum, `75` Domänenmuster).
  - `L6`: 10-Prädikat Anti-FP Gate (`Gate A` $\to$ `Gate B` $\ge 93,4615\%$ $\to$ `Gate D` $\to$ `Gate C` $> \$100$ + **Regel 9 `REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`**).
  - `L7`: Mathematischer Regler (`M1..M8`, `P1..P8`, `W1..W10`, D-UCB1, 4D MAP-Elites) $\to$ Movy & Prover ohne Umgehung des gewählten Arms.
  - `L8`: Zero-Mock Rückkanal über schreibgeschützte `/dev/shm`- & `RocksCachedStore`-Snapshots.

---

### § 7.5 Abnahmestatus der Sequenziellen Phasen 1 bis 8 (15.11.2026)
- **Phase 1 (ABGESCHLOSSEN & VERIFIZIERT):** BigQuery `shadow_asi_arch` auf `109` Tabellen (`891.732` Zeilen) promotet; alle 5 Knoten inventarisiert (`vm-full-storage-bq-and-crate-execution-2026-11-15.json`).
- **Phase 2 (ABGESCHLOSSEN & VERIFIZIERT):** `search_space_4d.rs` (`DefectTriple3D` `796`, `FunctionDefectPoint` `373.740`, `ConcreteExecutionSeed4D`), UCB1 Anti-Starvation (`[-0.40, -0.15]`) und Regel 9 implementiert (`111e35d6`).
- **Phase 3 (ABGESCHLOSSEN & VERIFIZIERT):** `crates_movy_adapted` (`22/22`) und `rust_controller` (`72/72`) direkt auf `shadow-control` gebaut und gegen PARALLAX `:9002` ausgeführt (`21897f2c`).
- **Phase 4 (ABGESCHLOSSEN & VERIFIZIERT):** Alle 601 Movy-Symbole (`TreeTracer`, 7 Oracles, 5 Detectors, `MovySnapshotStoreConfig`), Wormhole-ID und 5-Arg Pyth PTB implementiert; **`77/77` Rust-Tests** und **`22/22` Adapter-Tests** grün (`0f2af2e7`).
- **Phase 5 (ABGESCHLOSSEN & VERIFIZIERT):** Live-VM-Diagnose (CPU, RAM, `/dev/shm`, Prozesse, Systemd, Ports) und Sanitisierung aller 5 Knoten (`0` ungeclampte `cognee_fp_penalties`, `0` Belobog-Knoten in Neo4j `192.168.178.41`, `f69c5a97`).
- **Phase 6 (ABGESCHLOSSEN & VERIFIZIERT DURCH [`2d2c39b5`](conversation://2d2c39b5-63e3-46de-9ba3-462a9396d347)):** Direkt auf Cloud-VM `shadow-control` **`80/80` Rust-Tests** (`rust_controller`) und **`22/22` Adapter-Tests** (`crates_movy_adapted`) bestanden, Release-Binary `/mnt/disks/shadow-data/bin/shadow-rust-controller` (`7,57 MB`) gebaut und koordinierter 8-Framework-Kettenlauf (`Movy v0.0.4` ohne `-f`, `Z3 55ms / cvc5 248ms`, `sui-prover 1.5.3 + Boogie 3.5.8`, `cvlm`, `Revela v1.0.1-alpha`, `MoveScanner`, `Skry`, `PARALLAX :9002/:9005`, `Gate A->B->D->C`) durchgeführt ([`phase6-vm-8framework-closed-loop-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/phase6-vm-8framework-closed-loop-2026-11-15.json)).
- **Phase 7 & Phase 8 (ABGESCHLOSSEN & VERIFIZIERT DURCH [`bc520f6b`](conversation://bc520f6b-b843-4272-a137-eb15095ecb7f)):** Alle 6 BigQuery TVFs live abgefragt, 5-Speicher-Ring-Sync (`reset_existing=False`) bestätigt, Prometheus `:9090`/`:9101` (`32,47 Mio.` Movy-Exekutionen, `0` Belobog-Metriken) und `build_system_index.py --strict-python` (`8.725` Dateien, `2.025` Symbole, `0` Fehler) bestanden (`phase7-8-storage-ring-tvf-openclaw-2026-11-15.json`).

---

## Kapitel 8: Hierarchische `Argon / Carbon / Hydrogen` $\to$ `Flash-High` Multi-Agenten-Steuerung, Automatisierte DevOps/Codespaces/GitHub Code-Indexierung & Vollständige `00`-Dokumenten-Matrix

### § 8.1 Warum manuelle Einzelprüfungen ineffizient sind & wie die 3-Ebenen-Steuerung (`Argon`, `Carbon`, `Hydrogen`) + Automatisierte Indexierung arbeitet

> [!IMPORTANT]
> **SCHLUSS MIT MANUELLEN EINZELSUCHEN — AUTOMATISIERTE INDEX-, CI- & GRAPH-STEUERUNG:**
> Statt Dateien manuell einzeln abzusuchen oder den Überblick über 35 SHADOW-Rust-Crates (`16` Root, `7` `movy_adapter_*`, `6` Legacy-Adapter, `6` Agents) + `rust_controller`, 10 Movy-Workspace-Crates (`20` logische Subsysteme), `11` `00`-Markdown-Dokumente und 5 Speicherknoten zu verlieren, arbeitet das System ab sofort über eine **dreistufige Führungs-Hierarchie (`Argon`, `Carbon`, `Hydrogen`)**, die spezialisierte **`Flash-High`-Subagenten** über **automatisierte Indexierungs-, Vertrags- und Telemetrie-Gates** steuert.

```mermaid
flowchart TD
    subgraph LEAD["Ebene 1: Lead Architect & Gesamtkontext-Halter"]
        ARGON["ARGON (argon-high-coordinator)<br/>Hält Master §1-§39, implementation_plan.md,<br/>WORKTREE_INDEX.json & OpenClaw gpt-6.1-sol Gate"]
    end

    subgraph CONTROLLERS["Ebene 2: Bereichs-Controller (High-Control Mesh)"]
        CARBON["CARBON (carbon-high-execution-controller)<br/>Steuert 35 Rust-Crates, Movy 601 Symbole,<br/>8 Frameworks, 4D-Mathematik & PARALLAX :9002/:9005"]
        HYDROGEN["HYDROGEN (hydrogen-high-dataflow-devops-controller)<br/>Steuert Code/Symbol-Index, GitHub/ADO/Codespaces CI,<br/>5-Speicher-Ring, 6 BQ-TVFs & Prometheus :9090/:9101"]
    end

    subgraph WORKERS["Ebene 3: Spezialisierte Flash-High-Ausführungs- & Prüf-Agenten"]
        F1["Flash-High Worker C1: Rust & 601 Movy Symbols Builder/Tester (auf shadow-control)"]
        F2["Flash-High Worker C2: 8-Framework Live Runner & Gate A->B->D->C Verifier"]
        F3["Flash-High Worker H1: Automated Code/AST/Symbol/Wiring Indexer (build_system_index.py)"]
        F4["Flash-High Worker H2: 5-Storage-Ring (BQ/Spanner/Neo4j/Kùzu/Sophia) & Live Log Auditor"]
    end

    ARGON --> CARBON
    ARGON --> HYDROGEN
    CARBON --> F1
    CARBON --> F2
    HYDROGEN --> F3
    HYDROGEN --> F4
```

### § 8.2 Die 3 Leitenden Controller (`Argon`, `Carbon`, `Hydrogen`) & das 4-Stufen-Prüfprotokoll für jeden `Flash-High`-Subagenten

| Controller / Rolle | Agent-Definition | Gesteuerte Teilbereiche & Verantwortung | Verbindliche Prüfmechanismen (Automated Verification Gates) |
| :--- | :--- | :--- | :--- |
| **1. ARGON** (`Lead Architect & Chief Scientist`) | [`argon-high-coordinator`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.agents/agents/argon-high-coordinator/agent.md) | • Hält den vollständigen Überblick über alle **11 `00`-Markdown-Dokumente** und **7 Status-/Index-JSONs**.<br>• Vergibt klar abgegrenzte Teilpakete an `Carbon` und `Hydrogen` (One-Writer-per-Path-Regel aus [`WORKTREE_INDEX.json`](file:///c:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)).<br>• Konsultiert `gpt-6.1-sol` über OpenClaw (`:18789` / Foundry) für Architektur- & Invarianten-Abnahmen. | **Gate 0 (Kontext- & Traceability-Sync):** Kein Teilpaket gilt als abgeschlossen, bevor [`docs/progress.json`](file:///c:/Users/User/Desktop/Shadow1/docs/progress.json), [`docs/implementation-traceability.json`](file:///c:/Users/User/Desktop/Shadow1/docs/implementation-traceability.json), [`docs/00-PROGRESS.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-PROGRESS.md) und `git status` aktualisiert sind. |
| **2. CARBON** (`Execution, Rust-Crates, Movy-601 & Math Controller`) | `carbon-high-execution-controller` | • Steuert alle **35 Rust-Crates** (`Cargo.toml`, `rust_controller/Cargo.toml`, `crates_movy_adapted/Cargo.toml`).<br>• Überwacht die **601 öffentlichen Movy-Symbole** (`TreeTracer`, `ConcolicState`, 7 Oracles, 5 Static Detectors, `FlashWrapper`, 4-Step Pyth PTB mit 5 Argumenten & Wormhole-Fix) **ohne `-f`**.<br>• Steuert die **8 orthogonalen Frameworks** und die 4D-Mathematik (`373.740` $\to$ `4.060` $\to$ `796` $\to$ `ConcreteExecutionSeed4D`, D-UCB1 $\gamma=0,95$). | **Gate C-Verify:**<br>1. `cargo test` in allen 3 Workspaces lokal **und** auf `shadow-control` (`77/77` + `22/22` + `18/18` grün).<br>2. Prüfung von `assert_safe_cli_arguments` (kein `-f`, kein `belobog`).<br>3. Live-Prüfung der gRPC-Ports `:9002`/`:9005` und `/dev/shm/shadow_ipc/solver_witnesses.json`. |
| **3. HYDROGEN** (`Dataflow, 5-Storage-Ring, DevOps/CI & Indexing Controller`) | `hydrogen-high-dataflow-devops-controller` | • Steuert die **automatisierte Projekt-, AST-, Symbol- & Wiring-Indexierung**.<br>• Überwacht den **5-Speicher-Ring** (`BigQuery 109 Tabellen & 6 TVFs` $\leftrightarrow$ `Spanner` $\leftrightarrow$ `Ubuntu PC Neo4j 192.168.178.41` $\leftrightarrow$ `Kùzu 1,10 GB VM / 135,6 MB Jetson 192.168.178.36` $\leftrightarrow$ `Sophia III / Cognee`).<br>• Steuert GitHub Actions (`ci.yml`, `frameworks-smoke.yml`), Codespaces (`.devcontainer`) und Prometheus/Cloud Ops (`:9090`, `:9101`). | **Gate H-Verify:**<br>1. `python scripts/indexing/build_system_index.py --strict-python` (`0` Parse-Fehler).<br>2. `python scripts/ci/validate_repository.py` (`0` fehlende Crates / `0` Credential-Leaks).<br>3. SQLite `PRAGMA integrity_check == ok` & `0` ungeclampte `cognee_fp_penalties`. |

Jeder **`Flash-High`-Subagent** durchläuft bei jedem Teilauftrag zwingend den **4-Stufen-Prüfzyklus**:
1. **Stufe 1 (`Automated Index Pre-Check`):** Liest `artifacts/system-index/summary.json`, `symbols.jsonl`, `imports.jsonl` und `docs/function-reconciliation.json` statt blind Dateien zu suchen.
2. **Stufe 2 (`Surgical Implementation / Remote Execution`):** Führt Änderungen per `edit_file` bzw. schwere Builds/Runs direkt auf `shadow-control` via IAP aus.
3. **Stufe 3 (`Automated Unit-Test & Live Telemetry Gate`):** Führt den zugehörigen Test-Runner (`scripts/ci/run_checks.py` / `cargo test` / `pytest`) aus und prüft Live-Logs, CPU/RAM und Prometheus-Zähler (`:9090`/`:9101`).
4. **Stufe 4 (`Re-Index & Traceability Commit`):** Aktualisiert `artifacts/system-index/` (`build_system_index.py`) und schreibt den strukturierten JSON-Beleg in `docs/reports/`.

---

### § 8.3 Automatisierte Code-, Modul- & Wiring-Indexierung über DevOps, GitHub Actions, Codespaces & Cloud-Plattformen

Anstatt manuell nach fehlenden Funktionen, totem Code oder unverdrahteten Modulen zu suchen, nutzen `Hydrogen` und `Carbon` die im Projekt verankerten **automatisierten Indexierungs- und CI/Cloud-Werkzeuge**:

| Werkzeug / Plattform | Datei / Endpunkt | Was es automatisch indexiert, prüft und aufdeckt | Aktueller Messwert (15.11.2026) |
| :--- | :--- | :--- | :--- |
| **1. Deterministischer AST- & Symbol-Indexer** | [`scripts/indexing/build_system_index.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/indexing/build_system_index.py) $\to$ [`artifacts/system-index/`](file:///c:/Users/User/Desktop/Shadow1/artifacts/system-index/summary.json) | • Inventarisiert alle Git-bekannten Dateien (`files.jsonl`) inkl. `SHA-256`-Fingerprints.<br>• Parst alle Python-Dateien per `ast.parse` (`python_ast`) und extrahiert jede Klasse/Funktion mit Start-/Endzeile (`symbols.jsonl`) sowie alle lokalen/externen Import-Kanten (`imports.jsonl`).<br>• Extrahiert alle Rust-Symbole (`fn`, `struct`, `enum`, `trait`, `mod`) über alle 35 Crates.<br>• Erkennt sofort fehlende getrackte Dateien (`missing_tracked_files`) und Syntaxfehler (`parse-errors.jsonl`). | **`8.725` Dateien**, **`1.722` gehashte Quelldateien**, **`2.025` Symbole** (`1.051` Python AST + `974` Rust), **`75` lokale Import-Kanten**, **`0` fehlende Dateien**, **`0` AST-Fehler**. |
| **2. Funktions- & Call-Chain-Reconciliation** | [`docs/function-reconciliation.json`](file:///c:/Users/User/Desktop/Shadow1/docs/function-reconciliation.json) & [`docs/00-FUNCTION-RECONCILIATION.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-FUNCTION-RECONCILIATION.md) | • Vergleicht jeden historischen Anspruch aus `WORKTREE_INDEX.json` mit dem aktuellen Dateihash (`current_sha256`).<br>• Prüft in `call_chain_audit`, ob eine Funktion (z. B. `run_z3_solver`, `run_cvc5_solver`, `simulate_transaction_grpc`, `compile_all`) tatsächlich vom produktiven Scheduler/Controller aufgerufen wird oder unverdrahtet („dead wiring“) ist. | Alle 35 Crates & Kernpfade erfasst; Phase-4/6-Wiring für `TreeTracer`, Dual-Solver und Pyth-5-Arg aktiv verknüpft. |
| **3. Repository- & Workspace-Validator** | [`scripts/ci/validate_repository.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/ci/validate_repository.py) | • Prüft `Cargo.toml` und `crates_movy_adapted/Cargo.toml` automatisch auf fehlende Workspace-Mitglieder.<br>• Scannt alle getrackten Dateien auf versehentliche Token-/Credential-Literale. | **`0` fehlende Workspace-Mitglieder**, **`0` Credential-Treffer**. |
| **4. Multi-Workspace CI-Test-Runner (JUnit)** | [`scripts/ci/run_checks.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/ci/run_checks.py) (`rust`, `python-unit`, `integration`) | • Führt `cargo test` / `cargo nextest` + Doctests über alle 3 Rust-Workspaces (`root`, `controller`, `movy-adapters`) sowie `pytest` mit JUnit-XML-Ausgabe (`artifacts/test-results/`) und Log-Erfassung (`artifacts/logs/`) aus. | **`18/18` Root-Workspace**, **`77/77` `rust_controller`**, **`22/22` `crates_movy_adapted`**, **`17/17` Python-Core-Suite**. |
| **5. GitHub Actions, Codespaces & Azure DevOps** | [`.github/workflows/ci.yml`](file:///c:/Users/User/Desktop/Shadow1/.github/workflows/ci.yml), [`frameworks-smoke.yml`](file:///c:/Users/User/Desktop/Shadow1/.github/workflows/frameworks-smoke.yml), [`.devcontainer/devcontainer.json`](file:///c:/Users/User/Desktop/Shadow1/.devcontainer/devcontainer.json), [`azure-pipelines.yml`](file:///c:/Users/User/Desktop/Shadow1/azure-pipelines.yml) | • Parallele Cloud-CI-Jobs für Python, Rust-Root, Rust-Controller, Movy-Adapter und Framework-Smoke-Tests (`movy`, `z3`, `cvc5`, `revela`, `sui-prover`).<br>• Gepinnte `.devcontainer`-Umgebung (Rust `1.99.1`, Python `3.12`) für reproduzierbare Builds. | GitHub CI Run `43505072695` & `frameworks-smoke` Run `43447287179` **100 % grün**. |
| **6. GCP Cloud Ops Agent, Prometheus & BigQuery Schema-Introspektion** | `:9090/metrics`, `:9101/metrics`, `google-cloud-ops-agent.service`, `INFORMATION_SCHEMA.TABLES` & `ROUTINES` | • Überwacht live auf `shadow-control` alle Framework-Exekutionsraten, Solver-Rennen, Fork-Up-Status (`:9002`/`:9005`), CPU/RAM und `/dev/shm/shadow_ipc/`.<br>• Prüft in BigQuery per `INFORMATION_SCHEMA` automatisch alle 109 Tabellen und 6 TVFs auf Schema- und Spaltenkonsistenz. | **`32.476.092` Movy-Execs**, **`45.615` Solver-SATs**, **`109` BQ-Tabellen**, **`6` BQ-TVFs**, **`0` Belobog-Metriken**. |

---

### § 8.4 Vollständige Navigations- & Synchronisations-Matrix aller 11 Kanonischen `00`-Markdown-Dokumente & 7 Steuerungs-JSONs

Damit weder der Hauptagent (`Argon`) noch `Carbon`, `Hydrogen`, Codex oder VS Code Copilot jemals den Überblick verlieren, sind hier **alle 11 kanonischen `00`-Markdown-Dokumente** und **alle 7 maschinenlesbaren Steuerungs-JSONs** mit ihrer exakten Rolle und Synchronisationspflicht verankert:

#### A. Die 11 Kanonischen `00`-Markdown-Dokumente (Keine neuen losen `.md`-Dateien erstellen!)
1. **[`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) (`355,5 KB`, §1–§38):** Das verbindliche Architekturgrundbuch (inkl. korrigierter 9-Zustands-Markov-Matrix in §24.4, Implementierungsplan-Bindung in §37 und vollständigem 15.11.2026 Multi-Node-, 601-Movy-Symbol- & 8-Phasen-Blueprint in §38).
2. **[`docs/00-NAVIGATION-HUB.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-NAVIGATION-HUB.md) & [`00-NAVIGATION-HUB.md`](file:///c:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md) (`6,5 KB`):** Zentraler Einstiegs-Hub mit Direktlinks auf alle Live-Berichte vom 13.–15.11.2026 und den verifizierten 5-Speicher-Ring.
3. **[`docs/00-EDITOR-HANDOFF.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-EDITOR-HANDOFF.md) (`6,7 KB`):** Gemeinsamer Übergabestand für Antigravity, VS Code, GitHub Copilot, Codex und Grok auf `main`.
4. **[`docs/00-PROGRESS.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-PROGRESS.md) (`34,1 KB`):** Chronologisches, beleggestütztes Fortschrittsprotokoll aller verifizierten Phasen, Tests und Datenbankstände.
5. **[`docs/00-EXECUTION-AND-COORDINATION.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-EXECUTION-AND-COORDINATION.md) (`16,9 KB`):** Aufgabenverteilung (`W1..W6`), geschlossener Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`), Framework-I/O-Verträge und 4 Kùzu-Ausgabeformate (`df`, `arrow`, `networkx`, `torch_geometric`).
6. **[`docs/00-FUNCTION-RECONCILIATION.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-FUNCTION-RECONCILIATION.md) (`4,8 KB`):** Methodik und Status des historischen vs. aktuellen Funktions- und Aufrufketten-Abgleichs (`call_chain_audit`).
7. **[`docs/00-RECOVERY-PRIORITY.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-RECOVERY-PRIORITY.md) (`5,0 KB`):** P0-Wiederherstellungs-Reihenfolge aus Fatma-Runtime, Vault `07.11.` und Jetson/PC-Erstsystem.
8. **[`docs/00-MASTER-EXTENSION-PLAN-v1.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-EXTENSION-PLAN-v1.md) (`4,6 KB`):** Plattform-Lastverteilung (Desktop, GitHub Actions, Codespaces, Azure DevOps, Heavy-Worker-VM, BigQuery/Spanner, Foundry ASI-Swarm).
9. **[`docs/00-TAGESSTATUS-UND-FEHLER-LEDGER.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-TAGESSTATUS-UND-FEHLER-LEDGER.md) (`8,2 KB`):** Daily Ledger der erledigten Zero-Belobog-Commits, offenen Risiken und Prioritäten.
10. **[`docs/00-STATUS-UND-TOKENBERICHT-2026-11-13.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-STATUS-UND-TOKENBERICHT-2026-11-13.md) (`23,9 KB`):** Detaillierter Status- und Token-Effizienzbericht (Cosmos/AI-Search/Sophia-Caching).
11. **[`docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) (`61,9 KB`):** Vollständige Closed-Loop-Synthese über System-3 POMDP, PUMA MeTTa, Graphnosis `.gai` und die 8 Frameworks.

#### B. Die 7 Maschinenlesbaren Steuerungs-, Vertrags- & Index-JSONs
1. **[`docs/progress.json`](file:///c:/Users/User/Desktop/Shadow1/docs/progress.json):** Kanonischer Maschinenstatus (`schema_version: 2`, aktualisiert am `2026-11-15` mit allen BigQuery-, VM-, Neo4j-, Jetson-, Movy-601- und Test-Metriken).
2. **[`docs/system-context.json`](file:///c:/Users/User/Desktop/Shadow1/docs/system-context.json):** Kompakter Systemkontext für schnellen Agenten-Start ohne Voll-Laden des gesamten Repos.
3. **[`docs/coordination.json`](file:///c:/Users/User/Desktop/Shadow1/docs/coordination.json):** Workstream-Zuweisung (`W1..W6`, Azure DevOps Tasks `1..6`, Write-Ownership-Regeln).
4. **[`WORKTREE_INDEX.json`](file:///c:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json):** Kanonisches Worktree- und 35-Rust-Pakete-Register (`canonical_root: C:/Users/User/Desktop/Shadow1`).
5. **[`config/system-contracts.json`](file:///c:/Users/User/Desktop/Shadow1/config/system-contracts.json):** Verbindliche Ein-/Ausgabeverträge für alle Frameworks, Speicher und alle 35 Rust-Pakete.
6. **[`docs/implementation-traceability.json`](file:///c:/Users/User/Desktop/Shadow1/docs/implementation-traceability.json) & [`docs/function-reconciliation.json`](file:///c:/Users/User/Desktop/Shadow1/docs/function-reconciliation.json):** Lückenlose Zuordnung der Anforderungen `R1..R10` und Dateihashes (`SHA-256`) zu echten Test- und Laufbelegen.
7. **[`artifacts/system-index/summary.json`](file:///c:/Users/User/Desktop/Shadow1/artifacts/system-index/summary.json) (+ `files.jsonl`, `symbols.jsonl`, `imports.jsonl`, `parse-errors.jsonl`):** Automatisch durch `build_system_index.py` generierter AST-/Symbol-/Wiring-Index über alle `8.725` Projektdateien.

---

### § 8.5 Kontinuierliches Live-Verbindungs-, Leistungs- & Fehler-Auditing bei laufenden Frameworks (`Carbon` $\times$ `Hydrogen` Closed-Loop)
Wenn alle 8 Frameworks live Daten einspeisen, prüfen `Carbon` und `Hydrogen` über ihre `Flash-High`-Agenten kontinuierlich jede Verbindung, jede Funktion und die Systemleistung anhand dieser 6 automatisierten Prüfpunkte:
1. **Transport- & Port-Wächter:** Prüft vor und während jedes Zyklus per TCP/HTTP/2-Probe `:9002` (CP `339738000`), `:9005` (CP `341905794`), `:7687` (Neo4j PC `192.168.178.41`), `:22` (Jetson `192.168.178.36`), `:9090` und `:9101`.
2. **Movy Snapshot- & Argument-Wächter:** Prüft vor jedem Movy-Start `assert_safe_cli_arguments` (kein `-f` / `--force-removal`), verifiziert die Existenz von `env.bin` (`184 MB`) und `fuzz_meta.json` (`649 MB`) und überwacht `TreeTracer`-Traces sowie `oracle_assertions_checked > 0`.
3. **Dual-Solver & IPC-Bus-Wächter (`/dev/shm/shadow_ipc/`):** Überwacht die Antwortzeiten von `cvc5 1.4.2` und `Z3 4.11.2` (`timeout = 180s`), verifiziert die `< 5 ms` BCS-Seed-Injektion in `solver_witnesses.json` und verwirft `unknown`/Timeout-Ausgaben strikt.
4. **UCB1 Bandit & Cognee Penalty-Wächter:** Überwacht nach jeder Episode in `asi_arch_memory.db` und `cognee_feedback.json`, dass alle Penalties in `[-0.40, -0.15]` mit Decay $\gamma = 0,95$ liegen (`unclamped_penalties == 0`) und der vom UCB1-Banditen gewählte Arm tatsächlich im Dispatcher ausgeführt wird.
5. **10-Prädikat Gate (`A -> B -> D -> C` + Regel 9) & Schema-Wächter:** Prüft jeden Kandidaten gegen `Gate A` (Mock-Isolation), `Gate B` ($\ge 93,4615\%$ Dual-Witness), `Gate D` (Circuit Breaker & 0 Patched-GT-FP), `Gate C` ($> \$100$ Netto-Profit auf PARALLAX Fork) und Regel 9 (`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`).
6. **Automatischer Index- & Traceability-Refresh:** Führt nach jedem abgeschlossenen Arbeitsblock `python scripts/indexing/build_system_index.py --strict-python` und `python scripts/ci/validate_repository.py` aus und aktualisiert `docs/progress.json`, `docs/implementation-traceability.json` und `docs/00-PROGRESS.md`.

---

## Kapitel 9: Autonome Kognitive Entdeckung Unbekannter & Nicht-Gefixter Multi-Protokoll-/Oracle-Kombinationen (`tree-sitter-move` AST × `Skry` Datalog × `MoveScanner` × `Movy TreeTracer` × Cyber-Quellen × Reproduktions-Validierung)

### § 9.1 Warum statische Katalog-Fixtures allein nicht reichen & wie die offene Entdeckungs-Pipeline arbeitet

Damit das System nicht auf bereits bekannte/gefixte Katalogfälle beschränkt bleibt oder durch statisches Domänenwissen seine kognitive Entdeckungsintelligenz verliert, koppeln `Argon`, `Carbon` und `Hydrogen` fünf komplementäre Schichten für **unbekannte (Zero-Day) und noch nicht gefixte Multi-Defekt-Kombinationen** über Smart Contracts, Oracles (`Pyth`, `Supra`, `Switchboard`, `xOracle`) und Multi-Protokoll-Brücken:

```mermaid
flowchart LR
    TS["1. tree-sitter-move AST & Revela CFG<br/>Move-2024 inline fun, enum-Upgrades,<br/>Capability- & Hot-Potato-Syntax"] --> SKRY["2. Skry Datalog (8 CPG-Kanten)<br/>Transitive Kausalpfade über Module,<br/>Oracles & Upgrade-Versionen"]
    SKRY --> MSCAN["3. MoveScanner & movy-static-analysis<br/>12 Templates CAP-01..TIME-12 +<br/>5 Bytecode-Detektoren auf .mv"]
    MSCAN --> TT["4. Movy TreeTracer & ConcolicState<br/>Hierarchischer Call-/Gas-Trace &<br/>256-Bit Branch-Inversion (Z3/cvc5)"]
    TT --> POC["5. Reproduktions-Validierung<br/>Ausführbarer Move #[test] Harness +<br/>movy replay-seed --trace + PARALLAX :9002/:9005"]
```

### § 9.2 Die spezifischen Vorteile von `tree-sitter-move` AST, `Skry` Datalog, `MoveScanner` & `Movy TreeTracer`

| Komponente | Spezifischer technischer Vorteil gegenüber reinem Fuzzing | Welche unbekannten / nicht-gefixten Fehlerklassen damit gefunden werden |
| :--- | :--- | :--- |
| **1. `tree-sitter-move` AST + `Revela` Stackless-IR** | • Inkrementeller, fehlertoleranter Concrete Syntax Tree (CST/AST) auf Quellcode **und** dekompiliertem `Revela`-Output.<br>• Erkennt Move-2024-Sprachfeatures vor der Bytecode-Absenkung. | • **Move 2024 `inline fun` Macro Non-Local Return (`DOM-073`):** Übersprungene Post-Conditions/Invarianten durch frühes `return` im Makro.<br>• **Move 2024 `enum` Variant Upgrade BCS Desync (`DOM-074`):** Neue Enum-Varianten in $V_2$, die in $V_1$-Switch-Armen fehlen.<br>• **Ungeprüfte Capability-Delegation (`SubAccountCap`, `OperatorCap`).** |
| **2. `Skry` Datalog (Soufflé / Ascent / 8 CPG-Kanten)** | • Berechnet über Datalog-Fixpunkt-Regeln transitive Multi-Hop-Pfade über die 8 kanonischen Kanten (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`). | • **Cross-Protocol Upgrade Skew ($M_4$):** Protokoll A ist auf $V_1$ gepinnt (`PINNED_TO`), während Protokoll B das geteilte `SharedObject` nach $V_3$-Regeln mutiert (`WRITES_SHARED`).<br>• **Multi-Hop Oracle-Kontamination:** `Pyth/Supra` (`READS_FEED`) $\to$ `xOracle` $\to$ `LendingMarket` $\to$ `DEX Pool`. |
| **3. `MoveScanner` (`CAP-01..TIME-12`) + `movy sui static-analysis` (5 Detektoren)** | • Kombiniert 12 modulübergreifende Sicherheits-Templates (`CAP-01..TIME-12`) mit Movys 5 nativen Stackless-Bytecode-Detektoren (`bool_judgement`, `infinite_loop`, `precision_loss`, `type_conversion`, `unchecked_return` gefiltert durch `Rule 8`). | • **Versteckte Präzisions- & Shift-Trunkierungen ($M_1, M_3$):** `u256 -> u128 -> u64` Downcasts vor Divisionen, un-gepatchte `integer_mate`-Klone in Dritt-Paketen, asymmetrische Auf-/Abrundung zwischen `mint` und `redeem`. |
| **4. `Movy TreeTracer` (`movy-replay::tracer::tree::TreeTracer`) + `ConcolicState`** | • Zeichnet bei `movy sui fuzz-one --trace` und `movy sui replay-seed --trace` den kompletten **hierarchischen PTB-Call-Tree**, den exakten Gas-Verbrauch pro Sub-Call, alle gelesenen/geschriebenen Objekt-Versionen und die symbolischen 256-Bit Bitvektor-Vergleiche (`ConcolicState::compare_value`) auf. | • **Tiefe Guard-Blockaden (`Gesetz 4`):** Erkennt exakt den dominierenden `assert!`-Branch, an dem 99 % der Fuzz-Inputs abbrechen, extrahiert die 256-Bit Pfadbedingung $\bigwedge_{i=1}^{k-1}\phi_i \land \neg\phi_k$ und lässt `Z3`/`cvc5` den exakten Grenz-Seed berechnen (`< 5 ms` BCS-Injektion). |

---

### § 9.3 Schutz vor Intelligenzverlust: Cyber-Vulnerability-Quellen + Novelty-Exploration ($\mathcal{S}_{\text{novel}}$ & $\epsilon_{\text{explore}} = 0,15$)

Wenn ein System ausschließlich auf historischen Funden (`DOM-001..075`, `CALIB-01..16`) optimiert, droht **Mode-Collapse (Überanpassung an bekannte Bugs)**. Wir verhindern diesen Intelligenzverlust durch drei mathematische Garantien in [`scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs), [`scheduler_mmode.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs) und [`search_space_4d.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/search_space_4d.rs):

1. **Kontinuierliche Einspeisung externer Cyber-Vulnerability-Quellen (ohne statisches Überschreiben):**
   - BigQuery Cyber Lake (`shadow-511912.shadow_asi_arch.autonomous_bqai_discovery_findings` mit `405.312` Zeilen & `full_sui_move_security_corpus` mit `5.004` Zeilen), GitHub Security Advisories, Move-Audit-Reports und die 5 Wissensspeicher auf dem Jetson (`graphwissen`, `codewissen`, `laufzeitwissen`, `verifikationswissen`, `dokuwissen`) liefern **strukturelle Priors** (welche AST-/CPG-Muster gefährlich sind), aber **keine starren Filter**, die unbekannte Funktionen ausschließen.
2. **Expliziter Novelty-Reward $\mathcal{S}_{\text{novel}}(\pi)$ im 5D/10D MAP-Elites-Archiv:**
   $$\mathcal{S}_{\text{novel}}(\pi) = 1 - \max_{m \in \mathcal{M}_{\text{known}}} \text{Sim}_{\text{CPG}}(\pi,\, m) + \beta_{\text{untested}} \cdot \mathbb{I}(\text{visits}(\mathbf{x}_{4D}) = 0)$$
   Kombinationen `(Producer_fn, Propagator_fn, Monetizer_fn)` in noch unbesuchten 4D-Zellen $\mathbf{x}_{4D} = (d_1, d_2, d_3, d_4)$ oder mit neuen `TreeTracer`-Subgraph-Signaturen erhalten einen **Novelty-Boost**, sodass unbekannte Fehlerklassen aktiv entdeckt werden.
3. **15 % Pflicht-Explorationsreserve ($\epsilon_{\text{explore}} = 0,15$) + Gedämpftes Gedächtnis ($\gamma = 0,95/0,98$):**
   - Mindestens **15 % aller Zyklen** (`reserve_pulls`) sind hart für unterexplorierte Tool-Arme und ungetestete 4D-Kombinationen aus den `373.740` Funktions-Defekt-Punkten reserviert.
   - Bei jedem On-Chain-Paket-Upgrade ($V_{\text{old}} \to V_{\text{new}}$) invalidiert Sophia III automatisch alte Negative-Cache-Einträge für den geänderten `package_digest`, sodass geänderte Funktionen sofort als frisch explorierbar gelten.

---

### § 9.4 Deterministische Reproduktions- & Validierungs-Kaskade für jeden Fund (Defensive Verification Harness)

Jeder durch die autonome Kombination gefundene Kandidat muss zwingend durch **vier reproduzierbare technische Nachweise** validiert werden, bevor er als `Confirmed` in den 5-Speicher-Ring eingeht:
1. **Zeuge 1 (`Movy TreeTracer` Seed & Trace):** Reproduzierbarer Aufruf `movy sui replay-seed -s <seed.json> -e <env.bin> -m <fuzz_meta.json> --trace` mit vollständigem Call-Tree und verletztem Oracle-Prädikat (`ProceedsOracle`, `PrecisionLossOracle`, `OverflowOracle`, `TypedBugOracle`).
2. **Zeuge 2 (`Dual-Solver QF_BV256` Gegenbeispiel):** `SAT`-Modell aus `Z3 4.11.2` / `cvc5 1.4.2` mit konkreten 256-Bit Variablenbelegungen (bzw. `sui-prover 1.5.3 + Boogie 3.5.8` Gegenbeispiel).
3. **Zeuge 3 (Ausführbarer, defensiver Move `#[test]` Reproduktions-Harness):** Automatisch durch `TypedPredicateAst` (`Artefakt 6` in [`compiler.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/compiler.rs) & [`property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs)) generierter Move-Unit-Test (`#[test]`), der die Invariantenverletzung deterministisch in einer isolierten Testumgebung (`sui move test` / `movy sui test`) beweist.
4. **Zeuge 4 (`PARALLAX` Checkpoint-Fork-Simulation `:9002`/`:9005`):** Deterministische Simulation gegen den gepinnten Checkpoint (`339738000` oder `341905794`) zur Messung der exakten Zustandsdifferenz (`Gate C > $100` und `Gate B >= 93,4615 %`).

---

## Kapitel 10: Zero-Copy IPC (`get_as_arrow`), Tonic HTTP/2 gRPC & Korrektur früherer Stellvertreter-Annahmen (15.11.2026)

### § 10.1 Warum Stellvertretergrößen (Dateigröße, RAM-Belegung, Seed-Anzahl) keine Fähigkeitsnachweise sind

> [!CAUTION]
> **ARCHITEKTUR-KORREKTUR GEGENÜBER FRÜHEREN SCHWELLENWERT-ANNAHMEN:**
> Ein sichtbares Symptom darf niemals durch einen neuen pauschalen Schwellenwert oder eine größere Zahl ersetzt werden, ohne die zugrunde liegende fachliche Eigenschaft nachzuweisen:

| Frühere Stellvertreter-Behauptung | Technisches Problem | Verbindlicher Qualitätsnachweis in v11.0 |
| :--- | :--- | :--- |
| **`env.bin > 5 MB` bedeutet vollständiger Zustand** | Große Dateien können unpassend oder unvollständig sein; kleine Snapshots können für kleine, isolierte Ziele vollkommen ausreichen. | **Zustandsmanifest (`TargetStateManifest`):** Alle für das konkrete Target benötigten Pakete, Objektversionen und dynamischen Felder (`DOF`/`DF`) sind aufgelöst und per Hash verifiziert. |
| **Cetus-Snapshot versorgt alle Protokolle** | Ein aus `cetus_clmm` gespeicherter Zustand enthält nicht automatisch `NAVI`-, `Suilend`-, `Scallop`-, `Bucket`- oder `Kriya`-Zustände und kann lokale Paket-Overlays, Zeitanker oder Oracles verfälschen. | **Dreistufige Zustandshierarchie:** (1) Persistenter, versionierter Basisbestand auf SSD $\to$ (2) Protokollspezifischer Zustand $\to$ (3) Isolierter, veränderlicher Kampagnenzustand pro Worker. |
| **`ALL_56_VERIFIED_FINDINGS.json` als Ergebnisbasis** | Enthält statische Katalogzeilen aus `docs/20` ohne Tool-Zeugen (`Tool: None`/`Belobog`, `REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`), verworfene `balance::join`-Lints (`Rule 8`) und lokale Kalibrier-Mocks (`Gate A`). | **Strikte Verwerfung von `ALL_56_VERIFIED_FINDINGS.json`:** Es zählen ausschließlich Befunde, die aus echter Zwei-Zeugen-Ausführung (`Gate B >= 93,46%`), `Gate A`, `Gate D` und `Gate C` hervorgehen (wie die kalibrierten Befunde in [`docs/11`](file:///c:/Users/User/Desktop/Shadow1/docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md) und [`docs/23`](file:///c:/Users/User/Desktop/Shadow1/docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md)). |
| **2.700 / 5.400 Seeds in `corpus/` geschrieben** | Dateien mit leeren `"commands": []`, Platzhalter-Adressen (`0x2`) oder ohne gültigen Importpfad werden vom Fuzzer ignoriert oder erzeugen wirkungslose Leerschleifen. | **8-stufige Seed-Zulassungsstrecke (`neu -> geprüft -> zugelassen -> übernommen`):** Nachweis über deserialisierte, typ- und objektgültige, tatsächlich ausgeführte Commands und erreichte Zielfunktionen. |
| **Mehr als 30 GB RAM / 8–10 Kerne belegt** | Datenbereitstellung oder private Snapshot-Deserialisierungen in `/dev/shm` beweisen noch keine produktive Parallelität; weniger Speicher bei gleicher korrekter Arbeit ist überlegen. | **Skalierungsnachweis (`1 -> 2 -> 4 -> 8 Worker`):** Messung gültiger Ausführungen/s, erreichter Zielfunktionen, neuer Abdeckung/Zeit, privater vs. geteilter Speicheranteile und `0` Netzwerkzugriffen nach Warmstart. |

### § 10.2 Verifizierte Transport- & Zero-Copy-Bausteine (`Tonic HTTP/2 gRPC` & `Kùzu Arrow`)
1. **PARALLAX (`sui-fork-real`) vs. Movy Loader:**
   - `PARALLAX` stellt die gepinnten Checkpoints `339738000` (`:9002`, Epoch `1296`) und `341905794` (`:9005`, Epoch `1302`) bereit.
   - **Kritischer Ist-Befund (`A-05` in [`soll-ist-nachweis-audit-matrix-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/soll-ist-nachweis-audit-matrix-2026-11-15.json)):** `simulate_transaction_grpc` in [`rust_controller/src/vm_execution_bridge.rs:794-836`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs#L794-L836) prüft aktuell nur den TCP-Port (`probe_tcp_endpoint`) und liefert bei offenem Port noch einen festen Wert (`computation_cost_mist: 750_000`) zurück. In **Paket B/C** wird dieser Platzhalter durch den echten `SuiGrpcClient`- / Replay-Aufruf ersetzt.
2. **Kùzu CSR Multi-Hop $\to$ Apache Arrow Zero-Copy (`get_as_arrow()`):**
   - Auf `shadow-control` (`kuzu 0.11.3`, `pyarrow 26.0.1`, `networkx 3.7` auf der `1,10 GB` Kùzu-DB) sind alle 4 nativen Exportformate (`get_as_df()` in `6,41 ms`, `get_as_arrow()` in `15,74 ms`, `get_as_networkx()` in `6,33 ms`, `get_as_torch_geometric()`) in [`edge_memory/kuzu_cpg_engine.py:1069-1174`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L1069-L1174) implementiert und verifiziert.
3. **Concolic/Solver-Bounds-Fixes in `crates/movy-fuzz/src/solver.rs`:**
   - Die beiden durch Log-Forensik identifizierten Panics (`Parameter index 3 out of bounds` bei `vulnerable_borrow` in `solver.rs:86,159` sowie `Unsupported argument type Struct(Decimal)` in `solver.rs:242`) sind durch explizite Bounds- und Typ-Guards (`safe_resolve_param_bounds`) abgesichert.

---

## Kapitel 11: Zustandsmanifest statt 5-MB-Zwang/Cetus-Kopie, 8-Stufige Seed-Zulassungsstrecke & Begrenzter Ops-Watchdog

### § 11.1 Zustandsmanifest (`TargetStateManifest`) & Dreistufige Zustandshierarchie (Kein 5-MB-Zwang, kein Cetus-Overwriting)

1. **Verzicht auf pauschale Dateigrößen-Schwellen (`5 MB` / `100 MB`) und auf Cetus-Snapshot-Kopien:**
   - Weder gilt „kleine `env.bin` = sicher kaputt“ noch „große `env.bin` = vollständiger Mainnetzustand“. Auch die `649 MB` `fuzz_meta.json` wird daraufhin geprüft, welche Typ-/Objektindizes mehrfach serialisiert werden und was ein einzelner Worker tatsächlich benötigt.
   - Eine aus `cetus_clmm` gespeicherte `env.bin` darf **niemals** blind über andere Protokoll-Kampagnen (`navi_prime`, `suilend`, `scallop_protocol`, `x_oracle`) kopiert werden, bevor geprüft ist, ob `restore_snapshot` lokale Paket-Overlays überschreibt, ob Zustandsanker/Objektversionen zusammenpassen und ob Oracle-/Zeitannahmen verfällscht werden.
2. **Verbindliches Zustandsmanifest (`TargetStateManifest`) pro Kampagne:**
   Jede Kampagne wird vor dem Start gegen ein maschinenlesbares Manifest geprüft:
   ```text
   Netzwerk und Zustandsanker (Checkpoint, Epoch, Epoch-Timestamp-ms)
   Paketversionen und Digests (Original-Package-ID, Published-At-ID, Upgrade-Version V_1..V_n)
   erforderliche Eingabeobjekte (SharedObject-IDs, Owned/Immutable-Objekte)
   benötigte Objektversionen (initial_shared_version, lamport_version)
   relevante Dynamic Fields (DOF/DF Kinder-Objekte für Pools, Reserves, Obligations, Oracles)
   Oracle- und Zeitkontext (Clock 0x6, Pyth PriceInfoObject, Supra Holder, xOracle PriceFeed)
   noch nicht aufgelöste Abhängigkeiten (muss für produktive Freigabe leer sein; sonst Status = STATE_MISSING_BLOCKER)
   Format- und Frameworkversion (Movy Commit-SHA, BCS/bincode Schema-Version)
   Integritätsprüfung (BLAKE3 / SHA-256 über env.bin und fuzz_meta.json)
   ```
   - Eine große Datei mit fehlenden Pflichtobjekten wird abgelehnt (`STATE_INCOMPLETE_REJECTED`).
   - Ein kleiner, nachweislich vollständiger Testzustand (in dem alle Pflichtobjekte und Pakete des Manifests aufgelöst sind) wird freigegeben.
3. **Dreistufige Zustandshierarchie & Differenzierte GraphQL-Hydration:**
   ```text
   Persistenter, versionierter Chain-Datenbestand auf SSD (/mnt/disks/shadow-data/checkpoint_full & RocksCachedStore)
                            │
                Wiederverwendbarer Basisbestand (Systempakete 0x1, 0x2, 0x3 + verifizierte DeFi-Basis-Pakete)
                            │
               Protokollspezifischer Zustand (Zielpaket + dessen konkrete SharedObjects & Dynamic Fields am Ziel-Checkpoint)
                            │
             Isolierter veränderlicher Kampagnenzustand (pro Worker eigener Output-/Mutationspfad ohne Rückschreiben in Basis)
   ```
   - **Kein blindes Überspringen von GraphQL:** Statt `0x1`, `0x2`, `0x3` pauschal ungeprüft auszublenden, unterscheidet der Loader strikt zwischen **(a) Paketabhängigkeiten** (`MoveStdlib`, `SuiFramework`, `SuiSystem` — müssen vollständig im persistenten Basisbestand vorliegen), **(b) Paketgeschichte (`load_history`)** (nur für Upgrade-Diff-Ziele $V_1 \to V_n$ erforderlich) und **(c) konkreten Laufzeitobjekten (`--objects` + Dynamic Fields)**.

### § 11.2 Die 8-Stufige Seed-Zulassungsstrecke (`Seed Admission Pipeline`)

> [!IMPORTANT]
> **SAT IST NOCH KEIN CHAINZUSTAND — KEINE UNGEPRÜFTEN DATEIEN INS LAUFENDE CORPUS SCHREIBEN:**
> Ein Graphtripel (`Kùzu`), ein Scannerhinweis (`MoveScanner`/`Skry`) und ein Solver-Witness (`Z3`/`cvc5` `SAT`) sind unterschiedliche Ausgangsdaten. Keines davon ist automatisch ein ausführbarer Move-Test. `11.265` SAT-Zeugen dürfen **niemals** als `11.265` einsatzfähige Seeds gezählt werden, solange Capability, Objektzustand, Typbelegung oder Vorbedingungen auf der Chain nicht erfüllt sind.

1. **Behebung der 3 forensisch nachgewiesenen Brüche in der bisherigen Seed-Pipeline ([`movy-capability-chain-and-framework-routing-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json)):**
   - **Bruch 1 (`"commands": []`):** In [`scripts/movy_dual_solver_sync_orchestrator.py:383-408, 753-775`](file:///c:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py#L383-L408) wurden SAT-Witnesses bisher mit leerem `"commands": []` geschrieben. Das wird sofort gestoppt: Ein Kandidat ohne mindestens einen konstruierten, typgeprüften `MoveCall` wird nicht erzeugt.
   - **Bruch 2 (Platzhalter-Adressen `0x2`):** In [`scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py:39-55`](file:///c:/Users/User/Desktop/Shadow1/scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py#L39-L55) werden die Platzhalter `0x000...002` für `navi_prime`/`suilend` und `0x000...dee9` für `PYTH_PKG` durch die verifizierten Mainnet-Adressen aus `MainnetProtocolMatrix` ([`property_spec.rs:95-145`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L95-L145)) ersetzt.
   - **Bruch 3 (Fehlende Pre-Admission-Prüfung):** Kein Seed wird direkt in ein laufendes `corpus/`- oder `queue/`-Verzeichnis geschrieben.
2. **Verbindlicher 8-Stufen-Durchlauf (`staging_new/ -> staging_verified/ -> admitted/ | rejected_with_reason/`):**
   ```text
   1. Graph-/Scanner-/Solver-Kandidat
   → 2. Argumente und Voraussetzungen konkretisieren (Capabilities, SharedObjects, Clock, Pyth/Oracle-Kontext)
   → 3. Paket-, Typ- und Objektprüfung gegen TargetStateManifest & FuzzMetadata
   → 4. Echte Move-Aufrufe (PTB ProgrammableMoveCall-Sequenz) konstruieren
   → 5. Serialisierung mit dem tatsächlichen Movy-Format (MoveFuzzInput / MoveSequence ohne Metadaten-Sidecar-Verwechslung)
   → 6. Isolierte Probeausführung (movy sui replay-seed -s <candidate> -e env.bin -m fuzz_meta.json --trace)
   → 7. Fachliche Erreichbarkeit prüfen (TreeTracer bestätigt Eintritt in die Zielfunktion ohne Pre-Execution/Type-Abort)
   → 8. Aufnahme über einen unterstützten Importweg (AdmittedSeedFeedback::admit)
   ```
3. **Die 8 Pflicht-Metriken für jede Seed-Charge:**
   Statt bloßer Dateizahlen („623 Dateien im Ordner“) weist jeder Bericht exakt diese 8 Stufen nach:
   1. `candidates_generated` (Kandidaten erzeugt)
   2. `deserialized_ok` (erfolgreich vom echten Movy-Deserializer gelesen)
   3. `type_and_object_valid` (typ- und objektgültig gegen `TargetStateManifest`)
   4. `imported_by_executor` (vom Executor tatsächlich übernommen)
   5. `executed_with_min_one_cmd` (mit mindestens einem `MoveCall`-Command ausgeführt)
   6. `target_function_reached` (relevante Zielfunktion laut `TreeTracer` erreicht)
   7. `new_coverage_produced` (neue Code-/Pfadabdeckung erzeugt)
   8. `property_actually_evaluated` (formulierte Eigenschaft/Oracle tatsächlich geprüft)

### § 11.3 Strikte Begrenzung des Ops-Watchdogs (`shadow-ops-auto-error-watchdog.service`)
- Der Watchdog überwacht Logs, Prozesse, Ports, Disk-Füllstand (`/dev/sda1` auf `shadow-control` aktuell bei `94%`!), Speicher und Rückspiegelungs-Gesundheit und schreibt strukturierte Alarme nach `/dev/shm/shadow_ipc/ops_watchdog_alerts.json`.
- **Verbindliches Verbot autonomer Code-/Regel-Mutationen:** Der Watchdog darf **niemals** alle 30 Sekunden selbstständig Quellcode patchen, CLI-Argumente umschreiben, Validatoren abschwächen oder Zustandsregeln verändern. Er darf ausschließlich alarmieren und definierte Dienste kontrolliert mit unveränderter, geprüfter Konfiguration neu starten.

---

## Kapitel 12: Die Sui-Move-Spezifische Autonome Sicherheitsforschungsengine (7 Kernfähigkeiten, Suchgrammatik, Solver als Planungsbaustein, 6-Rollen-Forschungsschwarm & ASI-Arch Dual-Circle)

### § 12.1 Die Zentrale Forschungsfrage & die 7 Kernfähigkeiten über dem Rust-Controller
Ein klassischer Controller beantwortet nur: *Welcher Auftrag läuft wo?*
Unsere Sui-Move-Forschungsengine beantwortet die eigentliche wissenschaftliche Kernfrage:
> **Wie wird aus einer Fehlerklassenkombination eine typgültige, zustandsabhängige, widerlegbare Sui-Move-Hypothese — und daraus ein sinnvoll gewähltes Experiment, das angibt, welche Untersuchung fachlich sinnvoll ist, was zum Erreichen des Zustands fehlt und welches Ergebnis die Hypothese widerlegt?**

Der `rust_controller` bleibt dabei die zuverlässige, deterministische Ausführungsschicht; die Forschungsebene gliedert sich in **7 präzise abgegrenzte Fähigkeiten** (bestehende Module werden erweitert statt doppelt gebaut):

| # | Fähigkeit | Fachliche Aufgabe | Bestehende Module im Ist-Code & Ausbaupfad |
| :-: | :--- | :--- | :--- |
| **1** | **Domänenmodell** | Fehlermechanismen, Voraussetzungen, Schutzmechanismen, historische Beispiele und bekannte Nichtfehler strukturiert darstellen. | [`data/knowledge/advanced_domain_catalog.json`](file:///c:/Users/User/Desktop/Shadow1/data/knowledge/advanced_domain_catalog.json) (`DOM-001..075`), `verifikationswissen/*.json` (12 Dateien auf Jetson), [`docs/13`](file:///c:/Users/User/Desktop/Shadow1/docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md). Ausbau auf das **10-Pflichtfelder-Schema** (`§ 12.2`). |
| **2** | **Hypothesensynthese** | Mechanismen anhand einer kausalen Suchgrammatik zu neuen, prüfbaren Kombinationen zusammensetzen (Reihenfolge ist kausal relevant!). | [`rust_controller/src/search_space_4d.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/search_space_4d.rs), [`search_planner.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs), [`edge_memory/kuzu_cpg_engine.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py). Ausbau um explizite Kompatibilitätsprüfung der Vor-/Nachbedingungen (`§ 12.2`). |
| **3** | **Sui-Semantikmodell** | Objektversionen (`lamport_version`), Eigentumsarten (`Owned`, `Shared`, `Immutable`, `Receiving`), Capabilities (`has key, store`), Move-Typen/Generics, Dynamic Fields (`DF`/`DOF`), PTB-Transaktionsgrenzen und Paket-/Zustandsversionen ($V_1 \to V_n$) explizit modellieren. | [`crates/graph-model/src/lib.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/graph-model/src/lib.rs), [`rust_controller/src/dual_graph.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs), `Knowdit` SQLite (`move_struct_ability`, `move_function_metadata`). |
| **4** | **Experimentplanung** | Passendes Framework, benötigten Ausgangszustand (`TargetStateManifest`) und nächstes Experiment wählen — mit `Z3`/`cvc5` bereits **vor** dem Fuzzer-Lauf als aktivem Planungsbaustein (`§ 12.3`). | [`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs), [`scheduler_mmode.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs), [`prover_smt.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs). |
| **5** | **Eigenschaftssynthese** | Präzise, typisierte Invarianten, Annahmen, Einheiten und Widerlegungskriterien (Gegenbeispiele) im 7-Stufen-Lebenszyklus formulieren (`§ 12.2`). | [`crates/property-backends/src/compiler.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/compiler.rs), [`rust_controller/src/property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs). |
| **6** | **Ausführung & Gegenprüfung** | Hypothesen mit dem gewählten Werkzeug real prüfen, Gegenbeispiele auf dem Fork reproduzieren/minimieren und Fehlalarme (`Rule 1..9`, `Gate A/B/D/C`) strikt ausscheiden. | [`crates/validators/src/continuous_falsification_loop.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/validators/src/continuous_falsification_loop.rs), [`rust_controller/src/result_schema.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs), [`vm_execution_bridge.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs). |
| **7** | **Strategieanpassung** | Aus Erfolg, belastbarer Widerlegung und technischen Grenzen den nächsten Schritt im Dual-Circle ableiten (`§ 12.5`). | [`edge_memory/sophia_episodic_memory.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py), [`cognee_ecl_feedback.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py), [`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs). |

---

### § 12.2 Das 10-Feld-Domänenmodell, die Kausale Suchgrammatik (`4.096` vs. `4.060 -> 796` vs. `373.740`) & der 7-Stufige Invarianten-Lebenszyklus

1. **Verbindliches 10-Pflichtfelder-Schema für jedes Domänenbeispiel (`DomainExampleRecord`):**
   Tausende Beispiele fließen als typisierte Struktur in den Suchprozess ein (statt als unstrukturierter Text im Prompt zu stehen). Jedes Beispiel in `advanced_domain_catalog.json` und `verifikationswissen/` besitzt zwingend:
   ```text
   1. Fehlermechanismus (z. B. Q64.64 Left-Shift Mask Truncation, Hot-Potato Pool Substitution, Pyth/Supra Lag Desync)
   2. Protokoll- und Versionsbezug (Paketname, Mainnet-Adresse, verwundbare Version V_vuln vs. gepatchte Version V_patched)
   3. Voraussetzungen (benötigte Capabilities, SharedObject-Zustände, Liquiditäts-/Zeitfensterbedingungen)
   4. betroffene Zustandsgrößen (Reserves, Shares, BorrowIndex, PriceFeed, TickLiquidity, ObligationDebt)
   5. verletzte Eigenschaft (formale Invariante, z. B. Massenerhaltung, Solvenz, Monotonie, Liveness)
   6. historischer oder aktueller Status (CALIBRATION_HISTORICAL_FIXED vs. ACTIVE_UNPATCHED_CANDIDATE)
   7. bekannte Korrektur (exakter Patch-Diff / Guard, der den Fehler in V_patched behebt)
   8. Nichtfehler/Gegenbeispiel (verwandtes sicheres Code-Muster, z. B. balance::join unused return oder >= 1<<192 Check, auf dem die Prüfung NICHT anschlagen darf)
   9. Originalquelle (Audit-Report, GitHub-Commit/PR, Post-Mortem, arXiv-Paper)
   10. Reproduktionsartefakt (Move #[test] Harness, SMT-LIB2-Datei oder Seed-Pfad)
   ```
2. **Exakte Abgrenzung von `4.096`, `4.060 -> 796` und `373.740` & Kausale Suchgrammatik:**
   - **$16^3 = 4.096$ ordered role assignments:** 16 macro-defect families arranged into three causal role positions (`Producer -> Propagator -> Monetizer`; see `00-MASTER §27.3` and Vault `Shadow1_FULL_CURRENT_BACKUP_20261107/docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md`). This is neither the 4D archive key nor a claim that all 4,096 role assignments are valid or executed.
   - **$\binom{30}{3} = 4.060 \to 796$ fine-grained defect combinations:** `C(30,3)` is the unordered 3-subset space for classes `A1..F5`; the documented target catalogue partitions it into Tier 1 `96` same-channel cases, Tier 2 `300` causal Producer→Propagator→Monetizer cases, Tier 3 about `400` cross-protocol cases (`96+300+400=796`). The original 30.10 source describes Tier 2 as about 300, or 389 when multi-market variants are included; later plans use 300. Those are different populations, not an exact deduplicated inventory until membership, overlap and code/graph readers are verified. A 3-role causal chain is not an imposed 3-protocol worker assignment. Use `Triple`/`DefectTriple3D` for the causal/defect model; reserve `Triplet` for an explicitly named legacy schema/type and preserve its compatibility mapping.
   - **$12.458 \times 30 = 373.740$:** Konkreter Funktions-Defekt-Evaluierungsraum (`function_defect_eval_space`).
   - **Kausale Reihenfolge in der Suchgrammatik:** Drei zeitlich aufeinanderfolgende Mechanismen $M_{\text{prod}} \prec M_{\text{prop}} \prec M_{\text{mon}}$ sind fachlich etwas anderes als drei gleichzeitig geltende Eigenschaften. Symmetrische Duplikate werden entfernt, unterschiedliche kausale Reihenfolgen bleiben getrennt. Eine Kombination wird nur weiterverfolgt, wenn alle 6 Stufen zusammenpassen:
     $$\text{Fehlermechanismen} \longrightarrow \text{passende Funktionen \& Objektrollen} \longrightarrow \text{kompatible Vorbedingungen} \longrightarrow \text{mögliche Zustandsfolge} \longrightarrow \text{präzise Eigenschaft} \longrightarrow \text{ausführbarer Test}$$
3. **Der 7-Stufige Lebenszyklus für neue Invarianten:**
   ```text
   1. Domänenbeispiel + Programmfakten (AST/CPG/Revela/Knowdit)
   → 2. Eigenschaftskandidat (TypedPredicateAst + Widerlegungskriterium)
   → 3. Annahmen und Einheiten prüfen (Dezimalstellen, Q64.64 vs. Wad 10^18, Zeitstempel ms vs. s, Capabilities)
   → 4. Bekannte Fehler (V_vuln -> SAT/Violation) und Nichtfehler (V_patched / Safe-Ref -> UNSAT/0 FP) testen
   → 5. Konkrete Ausführung (Movy/Prover) & Solverprüfung (Z3/cvc5)
   → 6. Unabhängige Bewertung (Skeptischer Validator + Gate A/B/D/C)
   → 7. Versionierte Freigabe (mit package_digest, property_version und Gültigkeitsbereich)
   ```

---

### § 12.3 Solver (`Z3` & `cvc5`) als Aktiver Planungsbaustein & Auswahl der Forschungsrichtungen

1. **`Z3` und `cvc5` nicht erst am Ende als Stempel nutzen:**
   Bereits in **Phase 2 (`Cognitive 2` — Experimentplanung)** beantworten `Z3` und `cvc5` vor dem Start teurer Fuzzing-Kampagnen fünf Planungsfragen:
   - *Frage 1 (Erfüllbarkeit):* Sind die kombinierten Voraussetzungen $\text{Pre}(f_1) \land \text{Post}(f_1 \to f_2) \land \text{Pre}(f_3)$ überhaupt gemeinsam erfüllbar? (Wenn `UNSAT` $\implies$ Kombination sofort als unmöglichen Pfad verwerfen!)
   - *Frage 2 (Zweig-Synthese):* Welche konkreten 256-Bit-Werte erreichen einen tiefen Guard-Zweig?
   - *Frage 3 (Widerspruchstest):* Widersprechen sich zwei Teilhypothesen?
   - *Frage 4 (Abduktion fehlender Bedingungen):* Welche zusätzliche Vorbedingung (z. B. `OracleLag >= 15s` oder `PoolReserveRatio > 10^6`) fehlt, damit die Verletzung eintritt?
   - *Frage 5 (Modellausschluss):* Welcher Teil einer Hypothese ist innerhalb der exakten `U256`-Arithmetik ausgeschlossen?
   - **Strikte Trennung von Solvermodell und realer Ausführung:**
     $$\text{Hypothese} \longrightarrow \text{typisierte Eigenschaft} \longrightarrow \text{überprüfte Übersetzung} \longrightarrow \text{Solver prüft Bedingungen} \longrightarrow \text{konkreter Witness} \longrightarrow \text{Movy/Fork-Ausführung} \longrightarrow \text{unabhängige Bewertung}$$
     Ein `SAT`-Ergebnis beweist zunächst nur, dass das mathematische Modell eine Lösung besitzt — erst die konkrete Ausführung auf dem Zielzustand bestätigt die Erreichbarkeit. Ein `UNSAT`-Ergebnis schließt nur die formulierte Verletzung innerhalb der expliziten Modellgrenzen aus.
2. **Gezielte Kombination der 8 Forschungsrichtungen (mit ihren technischen Grenzen):**

| Forschungsrichtung | Konkreter Nutzen für Project SHADOW | Entscheidende technische Grenze (Schutzregel) |
| :--- | :--- | :--- |
| **1. CEGIS (Counterexample-Guided Inductive Synthesis)** | Eigenschaft oder Kandidat erzeugen, prüfen und anhand eines Solver-/Movy-Gegenbeispiels iterativ schärfen (`prover_smt.rs` $\leftrightarrow$ `compiler.rs`). | Benötigt einen belastbaren Prüfer; darf bei Fehlalarmen nicht einfach die Sicherheits-Assertion löschen. |
| **2. Concolic / Symbolisch geführte Suche** | Schwer erreichbare 256-Bit-Guards gezielt invertieren (`Movy ConcolicState` + `TreeTracer` + `Z3`/`cvc5`). | Modellierungstiefe und externe Objektzustände begrenzen den symbolischen Horizont. |
| **3. Coverage-geführtes zustandsbehaftetes Fuzzing** | Viele konkrete PTB-Ausführungen und neue Objektzustände mit `Movy v0.0.4` erschließen. | Hohe Coverage allein bestätigt keinen Fehler; erfordert aktive, fachlich geprüfte Oracles. |
| **4. Beam Search (`search_planner.rs`)** | Alternative mehrstufige `Producer -> Propagator -> Monetizer`-Untersuchungswege parallel verfolgen. | Bewertungsfunktion darf keine ungeprüften Proxy-Signale belohnen (echtes MCTS ist aktuell `nur spezifiziert`). |
| **5. Quality-Diversity / MAP-Elites (`scheduler_mmode.rs`)** | Unterschiedliche erfolgreiche Strategien über das 4D-Archiv erhalten. | Verhaltensdeskriptoren müssen tatsächliches Laufzeitverhalten abbilden, nicht statische Schätzwerte. |
| **6. Evolutionäre Harness-/Mutationssuche** | Harnesses, PTB-Präfixe und Mutationsgewichte verbessern. | Bewertungsregeln (`Gate A/B/D/C`) sind schreibgeschützt und dürfen nie mit-evolviert werden. |
| **7. Kausale Graphplanung (`Kùzu` / `Neo4j`)** | Voraussetzungen und protokollübergreifende Abhängigkeiten über die 9 semantischen Kanten verbinden. | Ein Graphpfad ist noch keine ausführbare PTB-Sequenz — er muss die 8-stufige Seed-Zulassungsstrecke bestehen. |
| **8. Solverportfolio (`Z3 4.11.2` + `cvc5 1.4.2` + `Boogie 3.5.8`)** | Unterschiedliche formale Teilprobleme (`QF_BV256` vs. quantifizierte MSL-Spezifikationen) passend lösen. | Mehr Solver beheben kein falsches Domänenmodell; identische Solver-Familien zählen als **1** Zeuge (`Rule 5`). |

---

### § 12.4 Der 6-Rollen-Forschungsschwarm & A1-/ReX-orientierter Sui-Move-Ablauf
Mehr Agenten allein erzeugen keine höhere Forschungsqualität; wenn mehrere Agenten dieselben falschen Eingaben oder denselben ungeprüften Decompiler-Output lesen, ist ihre Einigkeit wertlos (**Agenteneinigkeit ist kein Beweis**). Deshalb bearbeitet unser Schwarm **unterschiedliche Unsicherheiten** über kleine, typisierte Artefakte:

```text
Programm & Domäne verstehen (Domänenforscher + Programm-/Zustandsanalyst)
→ Angriffshypothese innerhalb des genehmigten Umfangs formulieren (Hypothesenkonstrukteur)
→ Vorbedingungen & Erfüllbarkeit per Solver/Manifest prüfen (Property-/Solver-Spezialist)
→ Isoliertes Experiment & Harness erzeugen + ausführen (Experimentagent)
→ Gegenbeispiel untersuchen, minimieren & unabhängigen Widerlegungsversuch fahren (Skeptischer Validator)
→ Strategie & Gedächtnis aktualisieren (Äußerer Kreis)
```

| Fachliche Schwarm-Rolle | Zugeordneter Controller / Subagent | Strukturiertes Ergebnis-Artefakt |
| :--- | :--- | :--- |
| **1. Domänenforscher** | `Flash-High Domain & Cyber Researcher` (unter `Argon`) | `DomainExampleRecord` (10 Pflichtfelder inkl. `V_vuln`, `V_patched` und Nichtfehler-Gegenbeispiel). |
| **2. Programm- & Zustandsanalyst** | `Flash-High CPG & State Analyst` (unter `Hydrogen`) | Geprüfter Graphausschnitt (9 semantische Kanten) + `TargetStateManifest` (aufgelöste vs. fehlende Objekte/Capabilities). |
| **3. Hypothesenkonstrukteur** | `Argon` / `gpt-6.1-sol` Planner | Kausale, typgeprüfte Dreierkombination (`Producer -> Propagator -> Monetizer`) mit expliziter Zustandsfolge. |
| **4. Property-/Solver-Spezialist** | `Carbon` SMT & Prover Specialist | `TypedPredicateAst` + `Z3`/`cvc5` Vorbedingungs-Check (`SAT`/`UNSAT`/Modellgrenzen) + MSL/CVLM-Spec. |
| **5. Experimentagent** | `Flash-High Executor` (unter `Carbon`) | Isolierter Move-Harness / zugelassener Seed (`admitted/`) + ausgeführter Movy/Prover/PARALLAX-Lauf. |
| **6. Skeptischer Validator** | `Flash-High Forensic Auditor` (unabhängig, Read-Only auf Code) | Aktiver Widerlegungsversuch (Prüfung auf `V_patched`, Linearitäts-Lints, fehlende Capabilities, Vacuity) + finales Gate-Verdict. |

---

### § 12.5 Evolution ohne Selbsttäuschung (ASI-Arch Dual-Circle Trennung)
Damit sich die Forschungsarchitektur kontinuierlich verbessert, ohne die eigene Bewertung zu manipulieren (Goodhart's Law), sind **Innerer Kreis** und **Äußerer Kreis** strikt getrennt:
- **Innerer Kreis (Objekt-Ebene):** Untersucht ein konkretes Sui-Move-Zielpaket unter festen Validatoren (`Gate A/B/D/C`, `Rule 1..9`) und erzeugt nachprüfbare Evidenz (`Confirmed`, `Refuted`, `BlockedByState`, `TechnicalError`).
- **Äußerer Kreis (Meta-Ebene):** Verändert Suchstrategien, UCB1-Kontextgewichte, Prompt-/Graphnosis-Kontextzusammenstellung oder Mutationsparameter und bewertet diese Änderungen auf **getrennten Holdout-Kalibrierfällen (`CALIB-01..16`)**.
- **5 Eiserne Verbote für den Äußeren Kreis:** Der Äußere Kreis darf **niemals**:
  1. Referenzfehler (`CALIB-01..16` Positivfälle) aus der Auswertung entfernen;
  2. bekannte Nichtfehler (`balance::join`, gepatchtes `checked_shlw`) umetikettieren;
  3. Validatoren, Gate-Schwellen (`Gate B >= 93,46%`, `Gate C > $100`) oder `Rule 1..9` abschwächen;
  4. fehlgeschlagene Ausführungen, Timeouts oder ungeprüfte Dateizahlen als Erfolg zählen;
  5. Scope- oder Sicherheitsgrenzen verändern.

---

### § 12.6 Differenzierte UCB1-Rückkopplung ohne Fehlanreize
Jedes Ausführungsergebnis wird in [`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs) und [`edge_memory/cognee_ecl_feedback.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py) nach 6 strikt getrennten Ergebnisklassen verbucht:

| Ergebnis-Kategorie | Behandlung im Bandit (`scheduler.rs`) & Gedächtnis (`Sophia III` / `Cognee`) |
| :--- | :--- |
| **1. Technischer Fehler / Timeout / Fehlender State** | Aktualisiert ausschließlich den **Adapter-/Zustands-Gesundheitsmonitor** (`AdapterHealth`); zählt **nicht** als fachlicher Nichtbefund und erhöht nicht `pulls`. |
| **2. Neue relevante Abdeckung (`new_coverage_produced`)** | Begrenzter Suchfortschritt ($r \in [0{,}10, 0{,}25]$) — verhindert Verhungern explorativer Arme, übersteuert aber nie echte Befunde. |
| **3. Hypothese belastbar widerlegt (`RefutedByProofOrTrace`)** | Positiver Erkenntnisgewinn ($r \approx 0{,}30$) + Eintrag in Sophia III Negative Cache (damit dieselbe widerlegte Hypothese bei gleichem `package_digest` nicht erneut getestet wird). |
| **4. Reproduzierbare Verletzung (`ConfirmedTwoWitness`)** | Hoher fachlicher Wert ($r = 1{,}00$), wird **erst nach bestandener unabhängiger Gegenprüfung (`Gate A/B/D/C`)** verbucht. |
| **5. Wiederholung ohne neue Information (`StagnantRepeat`)** | Kein zusätzlicher Erfolg ($r = 0{,}00$) + Inkrement im `AntiLoopCircuitBreaker` (ab 2. identischer Beobachtung). |
| **6. Später verworfener Kandidat (`RetroactiveFpRejection`)** | Frühere Reward-Buchung wird nachvollziehbar korrigiert + gedämpfter Cognee-Offset $\Delta_{\text{Cognee}} \in [-0{,}40, -0{,}15]$ mit $\gamma = 0{,}95$. |

---

## Kapitel 13: Forensischer Soll / Ist / Nachweis-Abgleich, Die 6 Realen Code-Engpässe („Warum wird fast nur gefuzzt?“) & Die 9 Semantischen Graphkanten

### § 13.1 Verbindliche 3-Ebenen-Prüfmethodik (`Soll` vs. `Ist` vs. `Nachweis`)
Alle Aussagen aus den 11 `00-*`-Dokumenten, `docs/06`, `docs/10`, `docs/11`, `docs/13`, `docs/23` und den 4 Spezifikationen unter `c:\Users\User\Downloads\` wurden in [`docs/reports/soll-ist-nachweis-audit-matrix-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/soll-ist-nachweis-audit-matrix-2026-11-15.json) und [`docs/reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json) gegen den realen Quellcode geprüft. Jede Anforderung trägt exakt einen der **9 zulässigen Statuswerte**:
- `nachgewiesen funktionsfähig` | `vorhanden, aber nicht aufgerufen` | `aufgerufen, aber Ergebnis nicht übernommen` | `nur spezifiziert` | `Test fehlt` | `technisch blockiert` | `widersprüchlich dokumentiert` | `im geprüften Bestand nicht gefunden`

### § 13.2 Die 6 Realen Code-Engpässe, warum bisher fast ausschließlich `movy sui fuzz` lief
Unsere forensische Code-Prüfung ([`movy-capability-chain-and-framework-routing-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json)) hat die **6 exakten Ursachen** im Code identifiziert, warum andere Fähigkeiten und Frameworks bisher umgangen oder ihre Ergebnisse verworfen wurden:

1. **Engpass 1 — Hardcodierte `movy sui fuzz`-Schleife in [`scripts/movy_dual_solver_sync_orchestrator.py:60-106, 168-203`](file:///c:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py#L60-L106):**
   - `TARGET_COMMANDS` startet für alle 8 Ziele ausschließlich `/usr/local/bin/movy sui fuzz ... --time-limit 86400`. Keines der anderen 8 Movy-Subkommandos (`sui test`, `sui fuzz-one --trace`, `sui replay-seed --trace`, `sui static-analysis`, `analysis export-repo-info`, `call-graph`, `type-graph`) wird im Orchestrator-Zyklus aufgerufen.
2. **Engpass 2 — 5 von 11 `ToolArm`-Varianten in [`rust_controller/src/main.rs:487-502`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L487-L502) sind reine No-Op-String-Stubs:**
   - Im produktiven `Commands::Daemon` (`match selected_arm`) führen `ToolArm::MovyConcolic` (`L487-491`), `ToolArm::MoveScanner | ToolArm::SuiEdssSensor` (`L492-496`) und `ToolArm::SkryDatalog | ToolArm::SkryTreeSitter` (`L497-501`) **keinen einzigen Prozess** aus, sondern setzen nur feste Zahlen (`coverage_estimate = 0.82`, `0.55`, `0.60`)! Die bereits vorhandenen Adapter-Methoden in `VmExecutionBridge` (`replay_smt_seed_with_movy_full`, `build_skry_datalog_cpg_args`, `build_tree_sitter_ast_args`, `build_treetracer_branch_inversion_args`) sind dort `vorhanden, aber nicht aufgerufen`.
3. **Engpass 3 — Die 7 Adapter-Crates in [`crates_movy_adapted/Cargo.toml`](file:///c:/Users/User/Desktop/Shadow1/crates_movy_adapted/Cargo.toml) und die 16 Crates in [`Cargo.toml`](file:///c:/Users/User/Desktop/Shadow1/Cargo.toml) sind vom Daemon isoliert:**
   - Alle 31 `pub fn` in `crates_movy_adapted/` (`movy_adapter_fuzz`, `movy_adapter_oracle`, `movy_adapter_sequence`, `movy_adapter_smt`, `movy_adapter_static`, `movy_adapter_types`, `movy_adapter_orchestrator`) sowie `execute_cascade_movy_sovereign` in [`crates/property-backends/src/vm_cascade.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/vm_cascade.rs#L61-L152) werden zwar getestet, sind aber in `rust_controller/Cargo.toml` nicht als Dependency eingebunden (`vorhanden, aber nicht aufgerufen`).
4. **Engpass 4 — `main.rs:346` ruft `spec.compile_all()` statt `spec.compile_typed()` auf:**
   - In [`rust_controller/src/property_spec.rs:270`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L270) setzt `compile_all()` `smtlib2_qf_bv256_theorem: String::new()`, und in [`main.rs:413-433`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L413-L433) übergibt `ToolArm::Z3Cvc5Smt` stattdessen bei jeder Iteration denselben statischen 6-Zeilen-SMT-String. Zudem werden `sui_prover_msl_spec` und `certora_cvlm_rule` vor dem Aufruf von `run_sui_prover_cli` / `run_certora_cvlm` nicht in das Ziel-Move-Paket geschrieben, und `ToolArm::CertoraCvlm` (`main.rs:434-448`) setzt `witness_present` niemals auf `true`.
5. **Engpass 5 — `Revela`-Strukturdaten werden in [`main.rs:449-464`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L449-L464) verworfen:**
   - `decompile_package` in [`prover_smt.rs:313-395`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs#L313-L395) extrahiert real `extracted_structs` und `extracted_capabilities`, aber `main.rs` formatiert das Ergebnis nur per `format!("{:?}", res)` in einen String, lässt `witness_present = false` und verwirft alle Structs/Capabilities (`aufgerufen, aber Ergebnis nicht übernommen`).
6. **Engpass 6 — Schritt 7 im Daemon ([`main.rs:548`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L548)) ignoriert das reale `exec_event`:**
   - `MultiProtocolAggregator::execute_multi_strategy_audit(&mut storage_router)` übernimmt das in Schritt 6 erzeugte `exec_event` überhaupt nicht, sondern iteriert über ein statisches Array aus `JOB-TRUE-*`- und `JOB-FP-*`-Testfällen (`aufgerufen, aber Ergebnis nicht übernommen`).

---

### § 13.3 Überprüfung der Zahl `601` vs. `611` Movy-Symbole & Klassifikation `(a)` bis `(f)`
- **`601` öffentliche Symbole im Upstream Movy v0.0.4 (`5f95c15e985834e0bdcf26e7a685eeb94917f694`):** `355 pub fn` + `195 pub struct` + `35 pub enum` + `16 pub trait` über die Crates im Upstream-Checkout auf `shadow-control:/mnt/disks/shadow-data/upstream_frameworks/movy/crates/`.
- **`611` Symbole im gepatchten VM-Build (`601 + 10` eigene SHADOW-Einstiegspunkte):** Durch die 10 ergänzten Public-Funktionen (`generate_magic_number_pool`, `apply_modulo_coin_split_guard`, `contains_division`, `is_backward_branch_in_frame`, `deploy_dynamic_fields`, `hydrate_root_shared_object_dofs`, `SuiGrpcArg::Plain`, `restore_cached_snapshot_fast`, `export_movy_internal_graph_json`, `safe_resolve_param_bounds`) ergeben sich exakt **611** öffentliche Symbole. *(Hinweis: Daraus entsteht keine unkontrollierte Liste von 611 MCP-Tools; exponiert werden ausschließlich die 11 fachlichen Fähigkeitsgruppen über die bestehenden Adapter!)*

---

### § 13.4 Die 9 Semantischen Graphkanten & ihr Ist-Zustand im Code
Jede relevante Beziehung in Kùzu L2, Neo4j L3 und Spanner benötigt **Herkunft (`provenance`), Revision (`commit_sha` / `package_digest`) und Gültigkeitsbereich (`scope` / `checkpoint_range`)**. Ein von einer KI vorgeschlagener Zusammenhang bleibt als `Hypothesized` gekennzeichnet, bis er durch einen Werkzeuglauf bestätigt (`Confirmed`) oder widerlegt (`Contradicted`) wird:

| # | Semantische Graphkante (Prüfvertrag) | Aktueller Ist-Status im Code | Konkrete Reparatur in Paket D |
| :-: | :--- | :--- | :--- |
| **1** | `Paketversion -> enthält -> Funktion` | **Teilweise befüllt** (`CONTAINS_FUNCTION` in [`kuzu_cpg_engine.py:510-545`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L510-L545), aber ohne `version` / `package_digest`). | `ContractNode` / `PackageVersionNode` erhält Pflichtfelder `(original_id, published_at, version, package_digest, checkpoint)`. |
| **2** | `Funktion -> ruft_auf -> Funktion` | **Statisch befüllt** (`CALLS` / `MOVY_CALLS` aus Knowdit `function_call` mit `3.253` Kanten). | Ergänzung um dynamische `TreeTracer`-Call-Kanten (`provenance = "MovyTreeTracer"`). |
| **3** | `Funktion -> liest/schreibt -> Zustandselement` | **Nur String-Heuristik** (`if "&mut" in f_args` in [`kuzu_cpg_engine.py:575-596`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L575-L596)). | Ersetzung durch echte Struct-/Type-Graph- & Bytecode-Borrow-Analyse (`ImmBorrowGlobal`/`MutBorrowField`/DOF-Zugriffe aus `Knowdit` & `Revela`). |
| **4** | `Funktion -> benötigt -> Capability` | **Nur String-Heuristik** (`if "cap" in args_lower` in [`kuzu_cpg_engine.py:608-625`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L608-L625)). | Echte Anbindung von `move_struct_ability` (`has key, store` ohne `drop`) aus `Knowdit` und `extracted_capabilities` aus `Revela` (`prover_smt.rs:368`). |
| **5** | `Protokollkomponente -> verwendet -> Oraclefeed` | **Nur Dummy-Kante** (`if "oracle" in fn_lower` $\to$ statischer Knoten `OracleFeed_Pyth_Mainnet` in [`kuzu_cpg_engine.py:597-607`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L597-L607)). | Auflösung gegen die realen Feed-Typen (`pyth::price_info::PriceInfoObject`, `supra_holder::Holder`, `x_oracle::XOracle`, `switchboard::Aggregator`) und konkreten Feed-Objekt-IDs. |
| **6** | `Hypothese -> betrifft -> Funktion/Zustand` | **Nur Schema vorhanden** (`ExecutionNodeKind::Hypothesis`, `ExecutionEdgeKind::Targets` in [`crates/graph-model/src/lib.rs:51-65`](file:///c:/Users/User/Desktop/Shadow1/crates/graph-model/src/lib.rs#L51-L65)). | Aktives Schreiben der `TARGETS`-Kante in `StorageRouter` bei jeder Hypothesengenerierung. |
| **7** | `Experiment -> prüft -> Eigenschaftsversion` | **Fehlt zur Laufzeit** (`ExperimentRun`, `PropertyVersion`, `TestsProperty` in `graph-model` unbenutzt). | Jeder Runner-Aufruf legt einen `ExperimentRun`-Knoten mit `run_id`, `tool_version`, `seed_hash` und Kante `TESTS_PROPERTY` zu `PropertyVersion` an. |
| **8** | `Ergebnis -> stützt/widerlegt -> Hypothese` | **Zu Einzelknoten abgeflacht** (`storage_router.rs:405-449` schreibt nur `DualGraphNode`). | Explizite Kanten `SUPPORTS` (`Confirmed`) bzw. `REFUTES` (`Refuted`) zwischen `ExecutionResult` und `Hypothesis` mit Idempotenz-Schlüssel (`run_id`), damit Retries niemals mehrfach zählen. |
| **9** | `Artefakt -> dokumentiert -> Ergebnis` | **Fehlt im Graphen** (`EvidenceArtifact`, `Documents` in `graph-model` unbenutzt). | Verknüpfung jedes `.smt2`-, `trace.json`-, Move-Harness- und Replay-Artefakts per `DOCUMENTS`-Kante und `blake3_digest` mit `ExecutionResult`. |

---

## Kapitel 14: Vollständige Historische & Aktuelle Speicher-, Jetson-, Ubuntu-PC-, Cloud-VM-, Recovery-Disk- & Bucket-Forensik (Wie es früher lief & was jetzt repariert wird)

Nachweisbericht: [`docs/reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json).

### § 14.1 Jetson Orin Nano (`192.168.178.36`, User `or`): SSD-Status & Fehlende `data/`-Ordner
1. **Ist die NVMe-SSD / Root-Partition auf dem Jetson überfüllt?**
   - **NEIN.** `/dev/nvme0n1p1` (`456 GB` WDC NVMe) ist nur zu **`37 %` belegt** (`158 GB` genutzt, **`276 GB` frei**, Inodes `5 %`).
2. **Was liegt auf dem Jetson und welche `data/`-Ordner fehlen oder sind leer?**
   - **Vorhanden:** `/home/or/shadow1/data/knowledge_stores/` (`5,0 MB`: `codewissen`, `dokuwissen`, `graphwissen`, `laufzeitwissen`, `verifikationswissen` mit allen 12 Invarianten-JSONs) sowie `/home/or/shadow1/data/memory/sync_delta_log.jsonl` (`123,48 MiB`), `graphnosis.gai` (`145 KB`) und `move_rules.metta`.
   - **Kritischer Befund 1 (Leere Kùzu-DB auf Jetson):** `/home/or/shadow1/data/memory/kuzu_db` (`257,35 MiB`) enthält aktuell nur **`6` `DualGraphNode`-Knoten** und in **allen anderen 17 Node-/Rel-Tabellen (`MissionTripletNode`, `MultiDefectComboNode`, `DomainPatternNode`, `FunctionNode`, `CallsEdge`, etc.) jeweils `0` Einträge**!
   - **Kritischer Befund 2 (Veraltete SQLite auf Jetson):** `/home/or/shadow1/data/memory/asi_arch_memory.db` (`376 KB`) steht noch auf dem Oktober-Stand (`17` Episoden, `68` Domain-Patterns; Tabellen `verified_findings_v4` und `cognee_telemetry_events` fehlen).
   - **Kritischer Befund 3 (Fehlende Unterordner unter `/home/or/shadow1/data/`):** Gegenüber `shadow-control:/mnt/disks/shadow-data/Shadow1/data/` fehlen auf dem Jetson die Ordner `data/corpus/` (`function_defect_eval_space_373740.jsonl.gz`), `data/seeds/`, `data/findings/`, `data/eval/`, `data/cosmos_mirror/`, `data/telemetry/`, `data/memory/kuzu_cpg.db` und `data/memory/kuzu_cpg_w1_w10`.

### § 14.2 Ubuntu PC (`192.168.178.41`, User `ff`): Root-SSD vs. `98 %` Volle Backup-HDD & Live Neo4j
1. **Plattenbelegung:**
   - **Root-SSD `/dev/sda3` (`212 GB`):** Nur **`18 %` belegt** (`35 GB` genutzt, **`167 GB` frei**).
   - **Sekundäre 1-TB-HDD `/dev/sdb` (`/run/media/ff/79afa858...`):** Zu **`98 %` voll!** (`848 GB` belegt, nur `22 GB` frei; enthält historische Groß-Backups wie `cloud-storage` `145 GB`, `JETSON BACKUP SEPTEMBER 2026` `139 GB`, `GCP_Cloud_Exports` `98 GB`, `Shadow backup` `81 GB`). Auf `/dev/sdb` dürfen keine neuen Schreibjobs laufen.
2. **Live Neo4j `5.26.0` (`/home/ff/neo4j/data`, `775 MB`):**
   - Hält live **`2.128` Knoten über 20 Labels** (`801` `MissionTripletNode`, `489` `MultiDefectComboNode`, `202` `Finding`, `190` `DualGraphNode`, `144` `FindingCandidateNode`, `82` `DomainPatternNode`, `62` `CogneeFeedbackNode`, `30` `DefectClassNode`, `23` `ProtocolNode`, `21` `VerifiedBounty`, `20` `PropertySpecTemplateNode`, `16` `CalibrationPairNode`, `12` `CpgNode`, `10` `VerifiedFinding`, etc.) und **`456` Kanten über 23 Typen**.

### § 14.3 Cloud-VM `shadow-control` (`shadow-511912`) & Die 4 Read-Only Recovery-Disks: Warum `/dev/sda1` zu `94 %` voll ist & wie das System früher lief
1. **Kritischer Speicher-Engpass auf `shadow-control` (`/dev/sda1` zu `94 %` voll) & geplanter `deferredStop`:**
   - `/mnt/disks/shadow-data` liegt direkt auf der `250 GB` Root-Boot-Disk `/dev/sda1` (`225 GB` belegt, **nur noch `17 GB` frei**!).
   - Allein die historischen **`belobog_runs` (`89 GB` in `15.958` Ordnern)** und **`logs` (`39 GB`)** blockieren **`128 GB`** auf `/dev/sda1`!
   - Zudem besitzt die Instanz in GCP eine 8-Stunden-`deferredStop`-Richtlinie (stoppte um `12:20:21 UTC` automatisch nach 8h Laufzeit und wurde um `12:25:04 UTC` wieder gestartet).
2. **Wie die Architektur in den alten Worker-VMs (Recovery-Disks `/dev/sdb1`, `/dev/sdc`, `/dev/sdd1`, `/dev/sde1`) tatsächlich funktioniert hat:**
   - **Worker 2 (`/dev/sdb1` `shadow-backup-prover-worker`, `35 GB`):** Führte `continuous_worker2_prover_movy_daemon.py` und `verify_shadow_invariants_dual_solver.py` aus. Extrahierte über `movy analysis export-repo-info --package <pkg> --database-url "sqlite://..."` die AST-/Call-Graphen in die **6 `knowdit_*.sqlite3`-Datenbanken** (`179` Contracts, `1.824` Functions, `3.253` `function_call`-Kanten, `1.588` `move_function_metadata`, `308` `move_struct`, `620` `move_struct_ability`), woraus Kùzu (`1.764` `MovyCallsEdge`, `769` `MovyFunctionNode`, `224` `MovyStructNode`) gespeist wurde.
   - **Heavy Worker VM 3 (`/dev/sdc` `shadow-heavy-data-recovered`, `100 GB` + Boot-Disks `/dev/sdd1` & `/dev/sde1`):** Enthielt `CodewissenStore/` (`18 MB`: `ast_diffs`, `canonical_modules`, 41 `decompiled_sources`, `smt_witnesses`), die Mainnet-Pyth-Bytecodes `defi_mainnet_mv/0x04e20ddf...__pyth.mv` & `__adaptor_pyth.mv`, `deepbookv3/vendor/pyth_lazer_mainnet`, den ursprünglichen Docker-Container `/shadow-neo4j` (`518 MB`, später auf den Ubuntu PC migriert) sowie `sync_spanner_unified_graph.py` (das **6 Protocols, 11 SharedObjects, 102 Modules, 1.801 Functions und 301 Structs** nach Cloud Spanner `ShadowUnifiedGraph` synchronisierte).
   - **Historische Belobog-Läufe (`belobog_runs`):** Liefen in zwei Modi (`source --folder ...` und `onchain --ptb-objects --checkpoint 339738000/341905794`) mit `MDBXCachedStore` (`mdbx.dat`, `64 MB`). Die dort extrahierten funktionierenden Seeds und Reproduktionsfälle bleiben als **Read-Only-Vergleichsbestand** erhalten (keine unkontrollierte Löschung vor Sicherung der funktionierenden Vergleichs-Seeds!).

---

## Kapitel 15: Die 5 Verbindlichen Abnahmenachweise, Die 5 Umsetzungspakete (Paket A bis E) & Der Erste Vollständige Referenz-Durchlauf

### § 15.1 Die 5 Verbindlichen Abnahmenachweise (Pflicht vor jeder Erfolgsmeldung)
Keine Komponente und kein Protokoll darf als „repariert“ oder „verifiziert“ gemeldet werden, bevor diese **5 Nachweise** einzeln mit Revisions-SHA, Kommando und Artefakt vorliegen:
1. **Binärnachweis:** Welches Binary (`/usr/local/bin/movy`, `/usr/local/bin/shadow-rust-controller`, `sui-prover`, `revela`, `z3`, `cvc5`) läuft tatsächlich, aus welchem Commit (`git rev-parse HEAD`), mit welchem `git diff` und welchem SHA-256-Hash?
2. **Zustandsnachweis:** Für ein ausgewähltes Target liegt das vollständige `TargetStateManifest` vor; alle benötigten Pakete, Objektversionen und Dynamic Fields sind vorhanden, und ein zweiter Start verwendet den persistenten Zustand **ohne erneuten Netzwerk-Vollabruf (`0` externe RPC/GraphQL-Requests nach Warmstart)**.
3. **Seednachweis:** Ein aus Graph (`Kùzu`/`Knowdit`) oder Solver (`Z3`/`cvc5`) abgeleiteter Seed durchläuft alle 8 Stufen der Zulassungsstrecke (`§ 11.2`), wird vom echten Movy-Executor übernommen und erreicht laut `TreeTracer` nachweislich die vorgesehene Zielfunktion.
4. **Replaynachweis:** Gesicherter Zustand (`env.bin` + `fuzz_meta.json` bzw. PARALLAX-Checkpoint) und zugelassener Seed liefern bei wiederholtem Aufruf (`movy sui replay-seed --trace`) exakt denselben deterministischen Effekt und Trace-Hash.
5. **Skalierungsnachweis (`1 -> 2 -> 4 -> 8 Worker`):** Stufenweise Messung von 1, 2, 4 und bis zu 8 parallelen Workern anhand der 6 Pflicht-Messwerte:
   - *Gültige Ausführungen pro Sekunde* (nicht bloß leere Schleifendurchläufe),
   - *Erreichte relevante Zielfunktionen*,
   - *Neue Abdeckung pro Zeit*,
   - *Private vs. geteilte Speicheranteile (RSS vs. Shared)*,
   - *Netzwerkzugriffe nach Warmstart (`== 0`)*,
   - *Zeit für Reset und Zustandssuche*.

### § 15.2 Die 6-Zustands-Betriebsübersicht (Telemetrie-Wahrheitstabelle)
Die Laufzeit- und Dashboard-Übersicht (`:9090` / `:9101` / `docs/progress.json`) unterscheidet für jedes Ziel und jedes Framework sofort und unmissverständlich zwischen diesen **6 Betriebszuständen**:
1. `STATE_1_NOT_RUNNING`: Framework läuft nicht (Binary fehlt, Dienst gestoppt oder technischer Startfehler).
2. `STATE_2_RUNNING_TARGET_UNREACHED`: Framework läuft, erreicht aber die Zielfunktion nicht (z. B. fehlender Zustand im Manifest, unzulässige Seeds oder Pre-Execution-Abort).
3. `STATE_3_TARGET_REACHED_INVARIANT_HOLDS`: Zielfunktion wird erreicht und Eigenschaft geprüft, aber die Eigenschaft ist nicht verletzt.
4. `STATE_4_COUNTEREXAMPLE_UNREPRODUCIBLE`: Gegenbeispiel/SAT-Modell gefunden, aber auf dem realen Zielzustand nicht reproduzierbar (Modell- vs. Chain-Divergenz).
5. `STATE_5_REPRODUCIBLE_VIOLATION_CONFIRMED`: Reproduzierbare Verletzung mit Zwei-Zeugen-Nachweis, Replay und Move-Harness vorhanden.
6. `STATE_6_RESULT_READY_MIRRORING_BROKEN`: Ergebnis liegt vor, aber die Rückspiegelung in Kùzu / Neo4j / Spanner / Sophia / Bandit ist gestört.

### § 15.3 Umsetzung in 5 Abgegrenzten Arbeitspaketen (`Paket A` bis `Paket E`) mit Strikter Rollentrennung

Jedes Arbeitspaket trennt strikt zwischen **Bestandsprüfer** (nur Auditdateien), **Implementierer** (abgegrenzter Worktree/Dateipfad, One-Writer-per-Path) und **Prüfer** (führt positive, negative und technische Fehlertests unabhängig aus, ohne die geprüfte Lösung still zu ändern):

| Paket | Verantwortliche Rollen (`Bestandsprüfer` / `Implementierer` / `Prüfer`) | Konkreter Technischer Liefergegenstand | Verbindliches Abnahmekriterium |
| :--- | :--- | :--- | :--- |
| **Paket A — Aktueller Bestand & Speicher-Sanierung** | • *Prüfer:* Forensic Auditor (`08efb47f` / `17d65815`)<br>• *Impl.:* `Hydrogen` | 1. Vollständiges Soll/Ist/Nachweis-Register ([`soll-ist-nachweis-audit-matrix-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/soll-ist-nachweis-audit-matrix-2026-11-15.json)).<br>2. Entlastung der zu `94 %` vollen Root-Disk `/dev/sda1` auf `shadow-control` durch Rotation der `39 GB` Alt-Logs und deduplizierte Archivierung redundanter leerer `belobog_runs`-Temp-Ordner (**unter striktem Erhalt aller funktionierenden historischen Belobog-Seeds & Crash-Korpora!**).<br>3. Synchronisation der fehlenden `data/`-Unterordner und der vollen Kùzu-/Sophia-Datenbank (`2.816` Knoten / `2.082` Kanten) auf den Jetson (`192.168.178.36`). | • Jede zentrale Behauptung hat Fundstelle und Prüfstatus.<br>• `/dev/sda1` auf `shadow-control` hat `> 50 GB` freien Speicher.<br>• Jetson `kuzu_db` hat `> 2.800` Knoten statt `6`. |
| **Paket B — Vollständige Fähigkeitsanbindung (Movy & 8 Frameworks jenseits von Fuzzing)** | • *Bestandsprüfer:* `e9435167`<br>• *Impl.:* `Carbon` (`rust_controller` & `scripts/`)<br>• *Prüfer:* Unabhängiger Test-Runner | 1. Behebung aller **6 Code-Engpässe aus `§ 13.2`**:<br>   - Einbindung von `crates_movy_adapted` und `crates/property-backends` in `rust_controller`.<br>   - Ersetzung der 5 No-Op-`ToolArm`-Stubs in [`main.rs:487-502`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L487-L502) (`MovyConcolic`, `MoveScanner`, `SkryDatalog`, `SkryTreeSitter`, `SuiEdssSensor`) durch echte Prozessaufrufe und Ergebnisparser.<br>   - Umstellung von `main.rs:346` auf `spec.compile_typed()`, Schreiben der generierten MSL-/CVLM-Specs ins Paket, Übergabe des echten `smtlib2_qf_bv256_theorem` an `Z3`/`cvc5`, Setzen von `witness_present` bei `CertoraCvlm` und strukturierte Übernahme der `Revela`-Structs/Capabilities.<br>   - Übergabe des echten `exec_event` aus Schritt 6 an Schritt 7 (`main.rs:548`). | • Jede der 11 Movy-Fähigkeitsgruppen (`fuzz`, `test`, `fuzz-one --trace`, `replay-seed --trace`, `static-analysis`, `export-repo-info`, `call-graph`, `type-graph`, `FlashWrapper`, `ConcolicState`, `RocksCachedStore`) und jeder `ToolArm` besitzt einen positiven, negativen und technischen Fehlertest. |
| **Paket C — Zustandsmanifest, Belobog-Referenzvergleich, RocksDB & 8-Stufige Seed-Zulassungsstrecke** | • *Impl.:* `Carbon` & `Hydrogen`<br>• *Prüfer:* Skeptischer Validator | 1. Einführung von `TargetStateManifest` (`§ 11.1`) statt pauschalem 5-MB-Zwang oder Cetus-Snapshot-Kopie.<br>2. Direkter Vergleich eines funktionierenden historischen Belobog-Falls gegen den semantisch entsprechenden Movy-Fall (gleicher Ausgangszustand, Erreichbarkeit, beobachteter Effekt).<br>3. Saubere `--cache-db` `RocksCachedStore`-Anbindung (Read-Only für Worker, Single-Writer bei Vorbereitung).<br>4. Implementierung der **8-stufigen Seed-Zulassungsstrecke (`§ 11.2`)** inkl. Entfernung leerer `"commands": []` und der `0x2`-Platzhalter. | • `0` Seeds mit leeren `"commands": []` in `admitted/`.<br>• Alle 8 Seed-Metriken (`candidates_generated` bis `property_actually_evaluated`) und die 5 Abnahmenachweise (`§ 15.1`) sind für das Referenz-Target erfüllt. |
| **Paket D — Geschlossener Datenfluss & Die 9 Semantischen Graphkanten** | • *Impl.:* `Hydrogen` (`edge_memory/`, `storage_router.rs`)<br>• *Prüfer:* Graph- & Replay-Auditor | 1. Implementierung aller **9 semantischen Graphkanten (`§ 13.4`)** mit `provenance`, `revision` und `scope` (Ablösung der String-Heuristiken `if "&mut" in f_args` und `if "cap" in args_lower` durch echte `Knowdit`-/Bytecode-/Revela-Fakten).<br>2. Idempotente Rückspiegelung (`Frameworkereignis -> normalisierte Beobachtung -> Originalartefakt -> Graphprojektion -> analytischer Bestand -> Hypothesen-Neubewertung -> Erfahrung -> nächste Aktion`). | • Ein Retry oder Neustart erzeugt **keine** doppelten Befunde und meldet denselben Erfolg **nicht** mehrfach an den Bandit.<br>• Alle 9 Kantentypen sind in Kùzu L2 und Neo4j L3 mit echten Daten befüllt. |
| **Paket E — Fachliche Rückkopplung & End-to-End Referenz-Durchlauf** | • *Impl.:* `Argon`, `Carbon`, `Hydrogen`<br>• *Prüfer:* Skeptischer Validator | 1. Verknüpfung des 10-Feld-Domänenmodells (`§ 12.2`), des 7-Stufen-Invarianten-Lebenszyklus, der Solver-gestützten Experimentplanung (`Z3`/`cvc5` vor Ausführung) und der differenzierten 6-Klassen-UCB1-Rückkopplung (`§ 12.6`).<br>2. Durchführung des vollständigen Referenz-Durchlaufs (`§ 15.4`). | • Nachweis, dass der Planner aufgrund des Ergebnisses (Bestätigung vs. Widerlegung) im nächsten Schritt begründet anders weiterarbeitet, gemessen gegen Baseline. |

### § 15.4 Der Erste Vollständige, Domänengeleitete Referenz-Durchlauf (Vor Breiter Skalierung)
Bevor alle 22 Protokolle auf 8–10 Workern hochskaliert werden, durchläuft das System **einen domänengeleiteten Referenzfall vollständig von A bis Z**:
1. **Referenzauswahl:** Einen verifizierten historischen Fehler (z. B. `CALIB-01` `checked_shlw` in $V_{\text{vuln}}$ bzw. `JOB-TRUE-014` `x_oracle::determine_price` Pyth/Supra Phase-Desync) und einen passenden Nichtfehler (gepatchtes `checked_shlw` in $V_{\text{patched}}$ bzw. `balance::join` Linearitäts-Gegenprobe) auswählen.
2. **Strukturierte Erfassung:** Alle 10 Pflichtfelder des Domänenmodells (`§ 12.2`) und das `TargetStateManifest` (`§ 11.1`) erfassen.
3. **Graph-Ableitung:** Aus dem Programm- und Zustandsgraphen (über die 9 semantischen Kanten in Kùzu/Knowdit) den Kandidaten ableiten.
4. **Eigenschafts- & Widerlegungssynthese:** Über `TypedPredicateAst` die formale Eigenschaft samt explizitem Widerlegungskriterium erzeugen.
5. **Solver + Konkrete Ausführung:** `Z3`/`cvc5` prüfen die Erfüllbarkeit der Vorbedingungen und erzeugen den 256-Bit-Witness $\longrightarrow$ die 8-stufige Seed-Zulassungsstrecke konstruiert den gültigen PTB-Seed $\longrightarrow$ `Movy` (`replay-seed --trace` / `fuzz`) und `sui-prover` prüfen den Fall konkret.
6. **Unabhängige Gegenprüfung:** Der Skeptische Validator prüft das Ergebnis auf $V_{\text{vuln}}$ (muss `Confirmed` liefern) und auf $V_{\text{patched}}$ / Nichtfehler (muss `Refuted` / `0 FP` liefern).
7. **Holdout-Transfer & Strategieanpassung:** Eine neue Variante auf zurückgehaltenen Fällen bewerten und nachweisen, dass der D-UCB1-/Markov-Planner aufgrund des Ergebnisses im nächsten Schritt nachweisbar anders entscheidet.


---

## Kapitel 16: Forensischer Crash-Vergleich (`belobog_runs` vs. `movy_runs`), Root-Cause-Fix `InfiniteLoopOracle` (`infinite_loop.rs:31` vs `:56`), Produktive `TargetStateManifest`-Matrix & `35` Rust-Package-Manifeste

> **Kanonischer Nachweisbericht:** [`docs/reports/movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json)

### § 16.1 Forensischer Beweis: Warum `belobog_runs` (`89 GB`, `15.956` Ordner) `0` echte Crashes hatte vs. `movy_runs` (`5.164` Crash-Dateien)

Die direkte Read-Only-Forensik auf der Master-VM `shadow-control` (`/mnt/disks/shadow-data/belobog_runs` vs. `/mnt/disks/shadow-data/movy_runs/*/output_latest/crashes`) widerlegt die Annahme, dass alte `belobog_runs` mehr reale Funde hatten, und legt gleichzeitig die **3 realen Konfigurations-/Code-Fehler** in `movy_runs` offen:

| Prüfdimension | Historische `/mnt/disks/shadow-data/belobog_runs` (`89 GB`, `15.956` Ordner) | Aktuelle `/mnt/disks/shadow-data/movy_runs` (`8` Kampagnen, `5.164` Crash-Dateien) |
| :--- | :--- | :--- |
| **Ordnerstruktur & Speicherverbrauch** | • **`15.931` komplett leere Ordner** (`run_0010e199_0xcetus_clmm` bis `run_fff002d7_packages_navi_prime_mock`: `files=[]`, `crashes=0`, `queue=0`).<br>• **`80+ GB` reine Coverage-Logs (`eval.jsonl`)** durch `"debug_eval_metrics": true` (`archive_gold_20261103/onchain_defi_ptb_222438/eval.jsonl = 37,0 GB`, `heavy_multitarget/eval.jsonl = 29,0 GB`, `source_invariants_2/eval.jsonl = 5,8 GB`, `onchain_defi_ptb_live/eval.jsonl = 5,2 GB`, `onchain_defi_ptb/eval.jsonl + .log.bak = 4,8 GB`). | • **`cetus_clmm/output_latest`:** `env.bin = 192,29 MB`, `fuzz_meta.json = 649,0 MB`, `2.032` Crash-Dateien.<br>• **`deepbook/output_latest`:** `env.bin = 7,62 MB`, `fuzz_meta.json = 16,09 MB`, `1.256` Crash-Dateien.<br>• **`suilend` & `triplet2`:** `env.bin = 0,26 / 0,39 MB`, `1.008` & `868` Crash-Dateien.<br>• **`navi_prime`, `scallop_protocol`, `triplet1`, `x_oracle`:** `env.bin = 0,26–0,38 MB`, `0` Crashes. |
| **Was steht wirklich in `crashes/*.json`?** | In allen 11 Ordnern mit einer `crashes/0.json`-Datei steht identisch:<br>`{"ptb":{"inputs":[],"commands":[]},"outcome":{"events_verdict":"Ok","effects":{"V2":{"status":"Success"}}}}`<br>**Grund:** `no_builtin_oracles: true` & `flash: null` in `config.json` $\longrightarrow$ **`0` echte Crashes, `0` Befehle (`commands: []`)**. | • **Cetus (`2.032`):** `35x` `PrecisionLossOracle` (`Medium`, `0x41efa3f7...::utils::ymd_from_unix_ms`, `pc=13,35,41,58,67`, `op=Mul`), `27x` `InfiniteLoopOracle` (`Major`, `0x1eabed72...::factory::new_pool_key` & `utils::new_pool_key`, `pc=36,45`), sowie `1.998x` `InfiniteLoopOracle`-Rauschen in `0x2::vec_map::get_idx_opt` (`pc=29`).<br>• **DeepBook (`1.256`):** Mehrstufige PTBs über echte Mainnet-Pools (`Pool<ZUK,SUI>`, `Pool<BTC,USDC>`, `Pool<PT_VAULT,SUI>`): `1x` `balance_manager::withdraw_with_proof` (`pc=13`), `300x` `pool::load_inner_mut`/`load_inner` (`pc=10`), `275x` `balance_manager::validate_trader` (`pc=5`), `680x` `0x2::vec_set::insert` (`pc=5`).<br>• **Suilend & Triplet2 (`1.876`):** `TypedBugOracle` (`Critical`, `DOM-SUILEND-ISOLATED-048` `1.659x` & `Isolated borrow cap bypassed` `217x`), **ABER** gegen das lokale synthetische Benchmark-Modul `isolated_markets::vulnerable_update_reserve_limit` (`Track S`), nicht gegen unmodifizierten Mainnet-State (`Track M`). |

---

### § 16.2 Exakter Root-Cause-Beweis & Fix für das `InfiniteLoopOracle`-Rauschen (`infinite_loop.rs:31` vs `:56`)

Die Quelltextprüfung von [`external_frameworks/movy/crates/movy-fuzz/src/oracles/sui/infinite_loop.rs`](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/external_frameworks/movy/crates/movy-fuzz/src/oracles/sui/infinite_loop.rs#L23-L86) beweist exakt, warum `0x2::vec_map::get_idx_opt` (`1.998` Crashes) und `0x2::vec_set::insert` (`680` Crashes) gefeuert haben:

1. **Der Key-Mismatch-Bug in `InfiniteLoopOracle`:**
   - In `open_frame` (Zeile 31) berechnet Movy den Schlüssel aus `frame.module` (`AccountAddress::ModuleName`) und `frame.function_name` (**3 Teile**):
     ```rust
     let key = format!("{}::{}", frame.module, frame.function_name); // z.B. "0000...0002::vec_map::get_idx_opt"
     let key = hash_to_u64(&key);
     self.branch_counts.remove(&key);
     ```
   - In `before_instruction` (Zeile 56) berechnet Movy den Schlüssel jedoch nur aus `func.0` (`AccountAddress`) und `func.1` (`ModuleName`) und **vergisst `func.2` (`FunctionName`)** (**2 Teile**):
     ```rust
     let key = format!("{}::{}", func.0, func.1); // z.B. "0000...0002::vec_map" (OHNE Funktionsname!)
     let key = hash_to_u64(&key);
     ```
   - **Konsequenz:** `self.branch_counts.remove(&key)` in `open_frame` löscht den Zähler **niemals**, weil der 3-teilige Hash aus Zeile 31 niemals mit dem 2-teiligen Hash aus Zeile 56 übereinstimmt! Dadurch akkumuliert `count.1` über **alle Transaktionen der gesamten Fuzzing-Kampagne hinweg**, bis der Schwellenwert `count.1 >= 1000` (Zeile 69) erreicht wird, und meldet bei jedem 1000. Branch in häufig aufgerufenen Stdlib-Containern (`0x2::vec_map::get_idx_opt`, `0x2::vec_set::insert`) einen falschen `InfiniteLoopOracle`-Crash (`Severity::Major`).
2. **Verbindlicher 2-Stufen-Fix in `Paket B`:**
   - **Fix 1 (Kanonische 3-Komponenten-Key-Harmonisierung):** In `before_instruction` (Zeile 56) wird `let key = format!("{}::{}::{}", func.0, func.1, func.2);` genutzt (identisch zu `open_frame`), sodass `branch_counts` bei jedem neuen Funktionsaufruf sauber zurückgesetzt wird und nur echte Schleifen **innerhalb desselben Frame-Aufrufs** gezählt werden.
   - **Fix 2 (Sui-Stdlib-Container-Filter):** Für Standard-Container (`0x1::vector::*`, `0x2::vec_map::*`, `0x2::vec_set::*`, `0x2::table::*`, `0x2::linked_table::*`) wird das Loop-Limit pro Einzel-Frame auf `10.000` gesetzt, während für Zielprotokoll-Module (`factory::new_pool_key`, `pool::load_inner_mut`) das scharfe Limit von `1.000` Iterationen pro Frame aktiv bleibt.

---

### § 16.3 Strikte Trennung: `Track S` (Synthetische Kalibrierung) vs. `Track M` (Unmodifizierte Mainnet-Protokolle & `TargetStateManifest`)

Damit niemals wieder ein Treffer auf einem synthetischen Benchmark-Modul (`vulnerable_update_reserve_limit`) oder einem Mock-Test (`assert!(true, 0)`) mit einem echten Mainnet-Fund verwechselt wird, trennt der Controller auf Dateipfad-, Package-Digest- und Datenbank-Ebene strikt zwei Tracks:

1. **`Track S` (`CALIBRATION_GROUND_TRUTH` / `SYNTHETIC_BENCHMARK`):**
   - Umfasst `CALIB-01..16` (z. B. historisches Cetus `checked_shlw` vor dem Fix vom 22.05.2025 mit Z3-Witness $n = 2^{192}$, `isolated_markets::vulnerable_update_reserve_limit`, `navi_prime_mock_specs`).
   - Dient als **Positiv-/Negativ-Kalibrierungsanker** (muss auf $V_{\text{vuln}}$ `Confirmed` und auf $V_{\text{patched}}$ `Refuted` liefern), wird durch `Gate A` (`QuarantineMockOrCalibration`) aber **automatisch für Bounty-Promotions gesperrt**.
2. **`Track M` (`UNMODIFIED_MAINNET_PRODUCTION_TARGETS` mit Pflicht-`TargetStateManifest`):**
   - Jedes der produktiven Zielprotokolle wird vor dem Movy-/Prover-Start gegen sein `TargetStateManifest` geprüft (alle Pflicht-Shared-Objects + `rootVersion` + Dynamic-Field-Kinder müssen im Snapshot `env.bin` / `RocksCachedStore` aufgelöst sein):

| Zielprotokoll (`Track M`) | Verifizierte Mainnet-Package-ID (`Original` / `Latest Upgrade`) | Pflicht-`SharedObject`-Wurzeln im `TargetStateManifest` (`env.bin` / `RocksCachedStore`) | Erforderliche Dynamic-Field- & Oracle-Abhängigkeiten |
| :--- | :--- | :--- | :--- |
| **`cetus_clmm`** | `0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb` | `GlobalConfig` (`0xdaa46292...`), `Pool<USDC, SUI>` (`0xcf994611...`), `Pools` Factory (`0xf699e7f2...`), `Partner` | Tick-Table (`skip_list`), Position-Manager DOFs, `0x6` (`Clock`) |
| **`deepbook_v3`** | `0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809` | `Pool<SUI, USDC>`, `Pool<BTC, USDC>`, `Pool<ZUK, SUI>`, `BalanceManager`, `Registry` | `PoolInner` Dynamic Object Field (`load_inner_mut`), `OrderBook` Bids/Asks Critbit/BigVector, `0x6` (`Clock`) |
| **`suilend_mainnet`** | `0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf` (**OHNE** `vulnerable_*`!) | `LendingMarket<MainPool>` (`0x84030d26...`), `Reserve` Array, `Obligation` | Pyth `PriceInfoObject` (`SUI/USD`, `USDC/USD`), Wormhole `State`, `0x6` (`Clock`) |
| **`navi_prime_mainnet`** | `0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca` | `Storage` (`0xbb4e2f4b...`), `Pool<SUI>`, `Pool<USDC>`, `IncentiveV2`/`IncentiveV3`, `OracleConfig` | Reserve Dynamic Fields (`user_balance`, `borrow_index`, `supply_index`), Supra/Pyth Feeds, `0x6` (`Clock`) |
| **`scallop_mainnet`** | `0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf` | `Market` (`0xa7579752...`), `Version` (`0x07871c4b...`), `CoinDecimalsRegistry` | `BalanceSheet`, `BorrowDynamics`, `InterestModels` DOFs, `x_oracle` PriceFeed, `0x6` (`Clock`) |
| **`x_oracle` & `pyth`** | `0x04434670944a47697d71058fe0161fa98233742d4036a74faac01e59e20b6799` (Pyth) / `0x5306f64e...` (Wormhole) | `PythState`, `WormholeState`, `PriceInfoObject` (`0x801dbc2f...` SUI/USD, `0x5dec6227...` USDC/USD), `XOraclePolicy` | 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix (`parse_and_verify -> create_price_infos_hot_potato -> update_single_price_feed -> destroy`) |
| **Weitere 16 DeFi-Protokolle** | `bucket_protocol` (`0xce7ff77a...`), `kriya_dex` (`0xa0eba10b...`), `turbos_finance` (`0x91bfbc38...`), `typus_finance` (`0x321848bf...`), `aftermath` (`0xaf8cd5ed...`), `volo` (`0xba153169...`), `haedal` (`0x3f5c71a3...`), `bluefin` (`0x4386ccf4...`), `nemo` (`0xbde4ba4c...`), u. a. | Über `movy_public_graphql_object_harvester.py` (Checkpoint `342286025`) + PARALLAX `:9002`/`:9005` verifizierte Shared-Objects | Vollständige rekursive Dynamic-Field-Auflösung vor Fuzzing-Start |

---

### § 16.4 Vollständige Versöhnung aller `35` Rust-Package-Manifeste (`config/system-contracts.json`)

| Workspace-Gruppe | Anzahl | Enthaltene Crates (`Cargo.toml`) | Aktueller Integrationsstatus & Ziel-Verdrahtung in `Paket B` |
| :--- | :---: | :--- | :--- |
| **1. Root-Workspace `crates/*`** | **16** | `domain`, `campaign-controller`, `capability-registry`, `scheduler`, `graph-model`, `graph-store`, `graph-projection`, `property-model`, `property-backends`, `search-planner`, `context-builder`, `model-router`, `evidence-store`, `validators`, `replay`, `observability` | `shadow-domain` und `shadow-model-router` sind bereits direkt in `rust_controller/Cargo.toml` eingebunden; `shadow-property-backends` (`vm_cascade.rs`), `shadow-campaign-controller` (`markov.rs`) und `shadow-validators` werden in `Paket B` direkt mit `rust_controller` verknüpft. |
| **2. Root-Workspace `adapters/*`** | **5** | `sui-prover`, `sui-compiler`, `sui-simulation`, `decompiler`, `rust-fuzz` | Kompilieren sauber im Root-Workspace (`cargo test --workspace` grün); stellen die typisierten Adapter-Verträge für `framework_adapters.rs` bereit. |
| **3. Root-Workspace `agents/*`** | **6** | `domain-curator`, `planner`, `specification-author`, `framework-specialist`, `skeptic`, `maintenance` | Bilden die 6 Rollen des Sui-Move-Forschungsschwarms (`§ 12.4`) ab; werden im Closed-Loop vor und nach `Exec` aufgerufen. |
| **4. Standalone `rust_controller`** | **1** | `rust_controller/Cargo.toml` (`shadow-rust-controller`) | Produktiver Orchestrator-Daemon (`76/76` Tests grün); bindet `shadow-domain`, `shadow-model-router`, `movy_adapter_smt` und `movy_adapter_sequence` ein. |
| **5. `crates_movy_adapted/*`** | **7** | `movy_adapter_flash`, `movy_adapter_sequence`, `movy_adapter_dof`, `movy_adapter_smt`, `movy_adapter_oracles`, `movy_adapter_graph`, `movy_adapter_orchestrator` | `movy_adapter_smt` und `movy_adapter_sequence` sind bereits in `rust_controller/Cargo.toml` aktiv; in `Paket B` werden auch `movy_adapter_flash`, `movy_adapter_dof`, `movy_adapter_oracles`, `movy_adapter_graph` und `movy_adapter_orchestrator` direkt in `rust_controller` eingebunden. |
| **Summe SHADOW-Manifeste** | **`35`** | Exakt `27 + 1 + 7 = 35` Package-Manifeste (gemäß [`config/system-contracts.json:594`](file:///c:/Users/User/Desktop/Shadow1/config/system-contracts.json#L594)) | **Plus** das native Movy-Workspace (`/mnt/disks/shadow-data/upstream_frameworks/movy/crates/` auf der VM mit `601` Upstream-Symbolen + `10` SHADOW-Patches = `611` Symbole). |

---

## Kapitel 17: Verbindliche Koordinations-Matrix (`W1`–`W6`, `N1`–`N10`, P0-Recovery, `00-MASTER § 14–39`, `system-contracts.json`) & 4-Knoten-Synchronisations-Matrix (Local Windows $\leftrightarrow$ Git/Codex $\leftrightarrow$ Cloud-VM `shadow-control` $\leftrightarrow$ Jetson Orin Nano)

> **Kanonischer Nachweisbericht:** [`docs/reports/master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json)

### § 17.1 Direkt-Antwort auf die Synchronisations-Frage: Was liegt aktuell nur lokal, was ist auf der Cloud-VM und was fehlt auf dem Jetson & in Git?

Die kryptographische SHA256-Prüfung über alle 4 Code-Standorte (**Local Windows**, **Git / Codex Worktree**, **Cloud-VM `shadow-control`**, **Jetson Orin Nano `192.168.178.36`**) zeigt exakt, warum Änderungen zwischen Antigravity, Codex, der Cloud-VM und dem Jetson bisher nicht überall gleichzeitig sichtbar waren:

| Datei / Komponente | 1. Local Windows (`C:\Users\User\Desktop\Shadow1`) | 2. Git (`main` / `codex/devops-bootstrap`) | 3. Cloud-VM `shadow-control` (`/mnt/disks/shadow-data/Shadow1`) | 4. Jetson Orin Nano (`192.168.178.36:/home/or/shadow1`) | Synchronisations-Status & Pflichtmaßnahme |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`git HEAD` & Working Tree** | `e3134f0` + **88 uncommittete geänderte Dateien** + **79 ungetrackte Dateien** (vom 14./15.11.) | `main = e3134f0`, Codex-Worktree = `04559be` (sieht uncommittete lokale Dateien aus `Desktop/Shadow1` nicht!) | `a1a0df4` (Git-Stand vom `30.10.2026`, darüber direkte `tar.gz`-Syncs) | Stand vom `30.10.2026` (`PID 684804` läuft seit `30.10.2026 01:31`) | **KRITISCH:** Lokale Änderungen müssen nach Review in einen sauberen Git-Commit überführt und auf VM + Jetson ausgerollt werden! |
| **[`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs)** | `b4a88c10...` (D-UCB1 $\gamma=0.95$, Anti-Starvation $[-0.40, -0.15]$) | Älterer Commit-Stand `e3134f0` | **`b4a88c10...` (100 % IDENTISCH zu Local Windows!)** | **`bc83feb3...` (VERALTET vom 30.10.2026, `10.795` Bytes!)** | Auf Cloud-VM bereits synchron; **fehlt auf Jetson & im Git-Commit**. |
| **[`rust_controller/src/property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs)** | `2bc17948...` (`942` Zeilen, 7-Artefakt-Compiler + 4-Stufen Pyth Pull PTB) | Älterer Commit-Stand `e3134f0` | **`2bc17948...` (100 % IDENTISCH zu Local Windows!)** | **`b635416d...` (VERALTET vom 30.10.2026, `5.952` Bytes, 4-Artefakte!)** | Auf Cloud-VM bereits synchron; **fehlt auf Jetson & im Git-Commit**. |
| **[`rust_controller/src/vm_execution_bridge.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs)** | `b7adaaca...` (Live Movy CLI Flags `-l`, `--extra-sources`, `:9002`/`:9005`) | Älterer Commit-Stand `e3134f0` | **`b7adaaca...` (100 % IDENTISCH zu Local Windows!)** | **VERALTET vom 30.10.2026** (sucht `packages/navi_prime_mock_specs` $\to$ `os error 2`!) | Auf Cloud-VM bereits synchron; **fehlt auf Jetson & im Git-Commit**. |
| **[`crates/domain/src/lib.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/domain/src/lib.rs)** & **[`crates/model-router/src/lib.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/model-router/src/lib.rs)** | `f378e362...` (`DOM-001..075`) & `bbe80ea8...` (`OpenClawSolBridge`) | Älterer Commit-Stand `e3134f0` | **`f378e362...` & `bbe80ea8...` (100 % IDENTISCH zu Local Windows!)** | **Ordner `crates/` & `crates_movy_adapted/` fehlen auf Jetson komplett!** | Auf Cloud-VM bereits synchron; **fehlt auf Jetson & im Git-Commit**. |
| **[`edge_memory/kuzu_cpg_engine.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py)** | `c134f873...` (8 Skry-Kanten, 4-Formate-Export `rows`/`arrow`/`df`/`nx`/`pyg`) | Älterer Commit-Stand `e3134f0` | **`b4518b1a...` (Abweichende Vorversion auf VM!)** | **VERALTET vom 30.10.2026** (`kuzu_db` hat nur `6` Knoten in 1 Tabelle!) | **DIVERGENT:** Muss von Local Windows (`c134f873...`) auf Cloud-VM **und** Jetson synchronisiert werden! |
| **[`scripts/export_and_sync_movy_graphs.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/export_and_sync_movy_graphs.py)** | `be15f232...` (Aktualisierte v11 Zero-Belobog & `shadow-511912` Version) | Nicht getrackt (`??`) | **`ce73f7bc...` (Alte Vault-Version vom 07.11.2026!)** | **Fehlt auf Jetson komplett!** | **DIVERGENT:** Muss von Local Windows (`be15f232...`) auf Cloud-VM, Jetson und nach Git synchronisiert werden! |
| **Datenbestände (`data/corpus/`, `kuzu_db`, `asi_arch_memory.db`)** | `asi_arch_memory.db` (`5.418` Episoden, `75` Patterns, `3.185` Findings) | Teilweise gitignored / LFS | `kuzu_db` (`1,10 GB`, `2.816` Knoten), `asi_arch_memory.db` (`9,4 MB`, `6.000` Episoden), `corpus/` (`46 MB`) | Nur `387 MB` in `data/`; `corpus/`, `seeds/`, `findings/`, `eval/`, `telemetry/` fehlen; `kuzu_db` hat nur `6` Knoten; `asi_arch_memory.db` nur `385 KB` (`17` Episoden) | **KRITISCH:** Vollständiger Sync von `shadow-control` / Local Windows auf den Jetson (`276 GB` frei auf `/dev/nvme0n1p1`) in `Paket A / Phase 1`! |

---

### § 17.2 Verbindliche Zuordnung: Azure DevOps `W1`–`W6`, Master `N1`–`N10` & P0-Recovery auf `Paket A`–`Paket E`

| Azure DevOps Strang (`docs/coordination.json`) | DevOps Work Item | Master-Pakete (`00-MASTER § 28.5`) | Unser Umsetzungspaket (`implementation_plan.md`) | Verantwortliche Rolle & Strikte `write_ownership`-Grenze | Aktueller Nachweis-Status (15.11.2026) |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **`W1` — Migration & Kostenabschluss nach Protonmail** | `#1` | Infrastruktur-Cutover | **Strikt außerhalb von `Paket A..E` respektiert** | **GitHub Copilot** (Kostenabschluss/Abschaltung); **Codex** (Quellkopien vom 14.11.). Argon/Carbon/Hydrogen starten **keine** zweite Cloud-Migration. | Zielprojekt `shadow-511912` in [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json) aktiv; BigQuery (`109` Tabellen), Spanner (`18` Tabellen) und GCS kopiert. |
| **`W2` — Worker-Images, Container, Ray & Kubernetes** | `#2` | `N4`, `N8` | **`Paket A` & `Paket B`** | **Carbon Execution Controller** (`cloud_platform/ray_distributed_verifier.py`, `/dev/shm`, `systemd`-Units auf `shadow-control`). | `shadow-control` (`12 vCPUs`, `94 GiB RAM`, `/dev/shm` `23 GB`) aktiv; Ersetzung des historischen Belobog-Ray-Actors durch `MovySovereignActor` in `Paket B`. |
| **`W3` — Framework-Verträge & echte Ausführungspfade** | `#3` | `N1`, `N2`, `N3` | **`Paket B` & `Paket C`** | **Codex + Carbon Execution Controller** (`rust_controller/`, `crates/property-backends/`, `crates_movy_adapted/`, `external_frameworks/movy/`). | P0-1 (`execute_cascade_movy_sovereign`) und P0-2 (`property_spec.rs` 7-Artefakt-Compiler) wiederhergestellt (`76/76` Tests grün); `InfiniteLoopOracle`-Fix & `TargetStateManifest` in `Paket B/C`. |
| **`W4` — Multi-Graph-, Gedächtnis- & Wissenskorpus-Sync** | `#4` | `N5`, `N6` | **`Paket A`, `Paket D` & `Paket E`** | **Hydrogen Dataflow Controller** (`edge_memory/`, `scripts/export_and_sync_movy_graphs.py`, `scripts/sync_pc_jetson_memory.py`, `data/knowledge/`). | P0-3 (`graph_innards.rs`), P0-4 (`export_and_sync_movy_graphs.py`) & P0-5 (`recovery_loop.py`) lokal wiederhergestellt (`10/10` + `5/5` Python-Tests grün); Rollout auf VM + Jetson in `Phase 1/4`. |
| **`W5` — Mathematische Modelle, Kalibrierung & Bandit** | `#5` | `N7`, `N9` | **`Paket C`, `Paket D` & `Paket E`** | **Argon Lead Architect + Carbon** (`rust_controller/src/scheduler.rs`, `scheduler_mmode.rs`, `search_space_4d.rs`, `result_schema.rs`, `crates/campaign-controller/src/markov.rs`). | Alle 5 `observed_gaps` aus `config/system-contracts.json` im Code behoben (`math_recovery.rs` & `test_4d_search_space_and_ucb1.rs` grün). |
| **`W6` — Systemindex, CI/Testgates & Cloud-Telemetrie** | `#6` | `N10` | **`Paket A` & `Paket D`** | **Codex + Hydrogen Dataflow Controller** (`docs/*.json`, `config/cloud-ops-agent-config.yaml`, Prometheus `:9090`/`:9101`, Nextest JUnit). | Kanonische JSON-Verträge und 4-Knoten-SHA256-Nachweise verankert; CI-/JUnit-Lauf nach jedem Paket. |

---

### § 17.3 Abgleich der 5 P0-Wiederherstellungspunkte aus [`docs/00-RECOVERY-PRIORITY.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-RECOVERY-PRIORITY.md)

1. **P0-1 (`execute_cascade_movy_sovereign` in [`crates/property-backends/src/vm_cascade.rs:255-298`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/vm_cascade.rs#L255-L298)):**
   - **Status:** Vollständig wiederhergestellt und durch 3 Unit-Tests (`sovereign_tests`) gesichert. Erzwingt 100 % Zero-Belobog, verbietet nacktes `-f`, erfindet keine fehlenden Solver-/Ökonomie-Werte (`None` bleibt `None`, `ready_for_gate_review = false`) und nutzt `i128` für den vollen `u64`-Wertebereich.
2. **P0-2 (7-Artefakt-Compiler inkl. `movy_autonomous_oracle_code` in [`rust_controller/src/property_spec.rs:1-942`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L1-L942)):**
   - **Status:** Lokal und auf `shadow-control` mit identischem SHA256 (`2bc17948...`) aktiv. Kompiliert `movy_autonomous_oracle_code`, `movy_cartesian_cli_matrix`, `smtlib2_qf_bv256_theorem`, `sui_prover_msl_spec`, `certora_cvlm_rule`, `move_regression_test`, `parallax_replay_payload` sowie den 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix.
3. **P0-3 (`generate_self_sorting_cypher_feedback_query` & `query_d2_d5_c3_upgrade_bypass` in [`rust_controller/src/graph_innards.rs:160-241`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/graph_innards.rs#L160-L241)):**
   - **Status:** In `graph_innards.rs` wiederhergestellt und auf `movy_v0_0_4_concolic_seeded` umgestellt; wird in `Paket D` zusätzlich direkt aus `dual_graph.rs` re-exportiert, damit historische Aufrufer kompatibel bleiben.
4. **P0-4 ([`scripts/export_and_sync_movy_graphs.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/export_and_sync_movy_graphs.py)):**
   - **Status:** Lokal auf v11 (`be15f232...`, Zero-Belobog, `shadow-511912`) aktualisiert; ersetzt in `Phase 1` die ältere Vault-Datei (`ce73f7bc...`) auf `shadow-control` und wird auf den Jetson kopiert.
5. **P0-5 (Single-Writer `RoleBinding` & kontrollierte Ablösung des alten Jetson-Daemons `PID 684804`):**
   - **Status:** `EdgeRecoveryLoop` und `RoleBinding` in [`edge_memory/recovery_loop.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/recovery_loop.py) und [`tests/test_edge_recovery.py`](file:///c:/Users/User/Desktop/Shadow1/tests/test_edge_recovery.py) (`5/5` Tests grün) stellen sicher, dass der alte Jetson-Prozess (`PID 684804` vom 30.10.2026, der alle 60s `os error 2` wirft und 3 statische `JOB-TRUE-001..003` zurückschreibt) sauber gestoppt und durch das neu kompilierte Binary mit `RoleBinding("edge_supervisor", "jetson", "jetson", None)` abgelöst wird.

---

### § 17.4 Saubere Trennung: Fachliche Graphmodelle vs. 4 Kùzu-API-Repräsentationen & Behebung der 5 Mathematischen `observed_gaps` (`config/system-contracts.json`)

1. **Fachliche Graphmodelle vs. Kùzu `QueryResult`-API (`config/system-contracts.json:259-277`):**
   - **Fachliche Graphmodelle (8 Ebenen):** `AST` (`tree-sitter-move`), `CFG` (`Revela` Stackless Bytecode), `DFG/CPG` (Datenfluss & Code Property Graph), `Call-Graph` (`movy analysis call-graph`), `Type-Graph` (`movy analysis type-graph`), `Taint-/Relational-Graph` (`Skry` Datalog 8 Kanten), `Dual-Graph` (`PROTOCOL_GRAPH` mit 9 semantischen Kanten vs. `EXECUTION_GRAPH` mit 8 Laufzeitkanten) und die **4 Fachlichen Maps** (`Program Map`, `State/SharedObject Map`, `Economic/Oracle Map`, `Temporal/Verifier Map`).
   - **4 Technische Kùzu-Ergebnisrepräsentationen (`kuzu.query_result.QueryResult`):**
     1. `get_as_df()` $\longrightarrow$ Pandas `DataFrame` (für tabellarische Auswertung & BigQuery-Batch-Ingest),
     2. `get_as_arrow()` $\longrightarrow$ PyArrow `Table` / `RecordBatch` (für Zero-Copy IPC über `/dev/shm`),
     3. `get_as_networkx()` $\longrightarrow$ NetworkX `DiGraph` (für Pfad-/Zyklus-/Zentralitätsalgorithmen),
     4. `get_as_torch_geometric()` $\longrightarrow$ PyG `HeteroData` (optional, wird in `kuzu_cpg_engine.py` nur bei installiertem `torch_geometric` aufgerufen, sonst sauber übersprungen).
2. **Verschmelzung der 8-stufigen Wahrheitshierarchie (`anti_false_positive_validator.py`) mit `Gate A -> B -> D -> C` + `Rule 8` + `Rule 9`:**
   - Die Quellen-Gewichtung (`VENDOR_ADVISORY = 1.00`, `FORMAL_PROVER_AND_ONCHAIN_TX = 0.99`, `CISA_KEV = 0.95`, `GTI_MANDIANT_SECOPS = 0.90`, `SUI_AUDIT_AND_HACKENPROOF_BOUNTY = 0.85`, `FIRST_EPSS = 0.60`, `PUBLIC_POC_UNVERIFIED = 0.30`, `LLM_HYPOTHESIS_UNGROUNDED = 0.10`) bestimmt den **Bayesschen Prior $P(V)$** vor `Gate B`, ersetzt aber **niemals** den Ausführungs-Witness:
   - Selbst ein `VENDOR_ADVISORY` oder Katalog-Eintrag ohne echten Ausführungs-Witness wird durch **`Rule 9` (`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`)** abgewiesen; reine `balance::join`-Rückgabewert-Warnungen werden durch **`Rule 8` (`REJECTED_RULE8_BALANCE_JOIN_IDIOM`, `PropertyStatus::InformationalLint`, $p_{\text{bounty}} = 0.10$)** abgewiesen; Kalibrier-Mocks (`checked_shlw` in `navi_prime_mock_specs`, `vulnerable_update_reserve_limit`) werden durch **`Gate A` (`CALIBRATION_GROUND_TRUTH`)** von produktiven Mainnet-Bounties getrennt.
3. **Auflösung aller 5 `observed_gaps` in [`config/system-contracts.json`](file:///c:/Users/User/Desktop/Shadow1/config/system-contracts.json#L280-L438):**
   - **Gap 1 (`MAP-Elites 3D vs. 4D`):** Gelöst durch `ConcreteExecutionSeed4D` (`search_space_4d.rs`) und `MapElitesArchive::insert_4d_mission` (`(D1_Protocol, D2_DefectTriple796, D3_SharedObjectPool, D4_TypeParamSeed)`) mit 5D/10D Pareto-Fitnessvektor in `scheduler_mmode.rs`.
   - **Gap 2 (`Markov manual state controller vs. matrix`):** Gelöst durch `AbsorbingMarkovSystem` (`crates/campaign-controller/src/markov.rs`), das die Fundamentalmatrix $N = (I - Q)^{-1}$, $\mathbb{E}[\text{Steps}] = 3,529$ und $B = N \cdot R$ ($P(S_8 \mid S_0) = 7,43\%$, $P(S_8 \mid E_1) = 41,20\%$) exakt berechnet und bei Überschreiten von `max_step_limit` deterministisch nach $S_7$ (`NegativeCache`) absorbiert.
   - **Gap 3 (`UCB1 discount/regime update`):** Gelöst durch Discounted UCB1 ($\gamma = 0.95$), Anti-Starvation-Clamping $\Delta \text{UCB1} \in [-0.40, -0.15]$ und $\varepsilon_{\text{explore}} = 0.15$ in `scheduler.rs` und `cognee_ecl_feedback.py`.
   - **Gap 4 (`score*1000 proxy`):** Gelöst durch vollständige Entfernung von `score * 1000` in `storage_router.rs` und `vm_cascade.rs` zugunsten von `measured_net_mist: Option<i128>` und gemessenem `delta_accum_usd - gas_cost_usd - attacker_self_equity_usd`.
   - **Gap 5 (`Bayes 93.46% constant vs. calibrated`):** Gelöst durch dynamische Berechnung aus dem kalibrierten Domänen-Prior $p_0 = 0.15$ (während Kaltstart $p_0 = 0.01$ bei $45,00\%$ scheitert) und disjunkten Solver-Familien (`solver_family_1 != solver_family_2`, `Rule 4` & `Rule 5`).

---

## Kapitel 18: Hochoptimierter 7-Phasen-Ausführungs-, 4-Knoten-Sync-, Live-Diagnose- & Unit-Test-Plan (`Phase 0` bis `Phase 6`)

Um sicherzustellen, dass kein Schritt nur lokal auf Windows bleibt, sondern über **Local Windows $\leftrightarrow$ Git $\leftrightarrow$ Cloud-VM `shadow-control` $\leftrightarrow$ Jetson Orin Nano (`192.168.178.36`) $\leftrightarrow$ Ubuntu PC (`192.168.178.41`)** synchronisiert, live diagnostiziert und mit echten Unit- und Integrationstests abgenommen wird, arbeiten `Argon`, `Carbon` und `Hydrogen` mit `Flash`-Subagenten exakt diese **7 Phasen** der Reihe nach ab:

| Phase | Paket- & DevOps-Bindung | Ausführende Agenten (`Model: flash` für Worker) | Konkrete Technische Schritte (Code, VM, Jetson, Ubuntu PC) | Verbindliches Live-Diagnose- & Unit-Test-Abnahmegate |
| :--- | :---: | :--- | :--- | :--- |
| **Phase 0: Kanonische Dokumenten- & JSON-Synchronisation** | `W6` / `N10` | `Argon` (Lead) | 1. Erweiterung von [`implementation_plan.md`](file:///c:/Users/User/Desktop/Shadow1/implementation_plan.md) auf **v11.2** (Kapitel 1–18).<br>2. Aktualisierung von [`00-NAVIGATION-HUB.md`](file:///c:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md), [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) (`§ 39`), [`docs/00-PROGRESS.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-PROGRESS.md), [`docs/00-EDITOR-HANDOFF.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-EDITOR-HANDOFF.md), [`docs/progress.json`](file:///c:/Users/User/Desktop/Shadow1/docs/progress.json), [`docs/coordination.json`](file:///c:/Users/User/Desktop/Shadow1/docs/coordination.json), [`docs/system-context.json`](file:///c:/Users/User/Desktop/Shadow1/docs/system-context.json) und [`docs/implementation-traceability.json`](file:///c:/Users/User/Desktop/Shadow1/docs/implementation-traceability.json). | • Alle JSON-Dateien validieren fehlerfrei (`json.loads`).<br>• Alle Berichte in `docs/reports/` sind verlinkt. |
| **Phase 1: Speicher-Bereinigung auf `shadow-control` (`89 GB` tote `belobog_runs`) & 4-Knoten-Code/Daten-Sync** | `Paket A` (`W2`/`W4`/`W6`) | `Hydrogen` + `Flash` Infra/Sync Worker | 1. Auf `shadow-control`: Archivierung allfälliger nicht-leerer Konfigurationen und anschließendes Löschen der `15.931` leeren `belobog_runs/run_*`-Ordner sowie der `80+ GB` redundanten `eval.jsonl`-Dateien $\longrightarrow$ schafft **sofort `> 85 GB` freien Platz auf `/dev/sda1`**.<br>2. Synchronisation der divergenten Python-/Graph-Skripte (`edge_memory/kuzu_cpg_engine.py`, `scripts/export_and_sync_movy_graphs.py`, `edge_memory/recovery_loop.py`) auf `shadow-control`.<br>3. Synchronisation des kompletten aktuellen Rust-/Python-Codebestands (`rust_controller`, `crates`, `crates_movy_adapted`, `edge_memory`, `scripts`) sowie der fehlenden `data/`-Ordner (`corpus/`, `seeds/`, `kuzu_db` mit `2.816` Knoten, `asi_arch_memory.db` mit `6.000` Episoden & `75` Patterns) auf den **Jetson Orin Nano (`192.168.178.36:/home/or/shadow1`)**.<br>4. Kontrollierter Cutover des alten Jetson-Daemons (`PID 684804` vom 30.10.) auf das neu gebaute `shadow-rust-controller`-Binary mit Single-Writer `RoleBinding`. | • `df -h /` auf `shadow-control` zeigt `> 80 GB` frei (`< 65 %` Auslastung statt `94 %`).<br>• SHA256-Abgleich von `scheduler.rs`, `property_spec.rs`, `vm_execution_bridge.rs`, `kuzu_cpg_engine.py`, `export_and_sync_movy_graphs.py` ist über **Local Windows, `shadow-control` und Jetson 100 % identisch**.<br>• Jetson `kuzu_db` meldet `2.816` Knoten; `systemctl status` auf Jetson zeigt `0` `os error 2`. |
| **Phase 2: `InfiniteLoopOracle`-Fix (`infinite_loop.rs:31` vs `:56`) & Vollständige 11-Arm-Controller-Verdrahtung** | `Paket B` (`W3`) | `Carbon` + `Flash` Rust Worker | 1. Patch von `crates/movy-fuzz/src/oracles/sui/infinite_loop.rs` auf `shadow-control` (`/mnt/disks/shadow-data/upstream_frameworks/movy/crates/movy-fuzz/src/oracles/sui/infinite_loop.rs`): 3-Komponenten-Key `format!("{}::{}::{}", func.0, func.1, func.2)` in `open_frame` und `before_instruction` + Stdlib-Container-Filter (`0x1::vector`, `0x2::vec_map`, `0x2::vec_set`, `0x2::table`) und Neubau von `/usr/local/bin/movy`.<br>2. Behebung der 6 Code-Engpässe in `rust_controller/src/main.rs` (`§ 13.2`): Ersetzung der 5 No-Op-`ToolArm`-Stubs durch echte Aufrufe, `spec.compile_typed()`, Weitergabe des echten `exec_event` an Gate & StorageRouter. | • `cargo test` in `/mnt/disks/shadow-data/upstream_frameworks/movy` und `/mnt/disks/shadow-data/Shadow1/rust_controller` (`100 %` grün).<br>• Positiver, negativer und technischer Fehlertest für jeden der 11 `ToolArm`-Pfade auf `shadow-control`. |
| **Phase 3: Produktive `TargetStateManifest`-Hydration (`Track M`) & 8-Stufige Seed-Zulassungsstrecke** | `Paket C` (`W3`/`W5`) | `Carbon` + `Hydrogen` | 1. Vollständige Hydration der Mainnet-`SharedObject`-Snapshots (`env.bin` + `fuzz_meta.json` + `RocksCachedStore`) für `suilend_mainnet`, `navi_prime_mainnet`, `scallop_mainnet`, `x_oracle`, `kriya_dex`, `turbos_finance`, `bucket_protocol`, `typus_finance` (strikt getrennt von `Track S` `vulnerable_*`-Modulen).<br>2. Ausführung der 8-stufigen Seed-Zulassungsstrecke (`§ 11.2`): Bereinigung aller leeren `"commands": []`-Seeds und `0x2`-Platzhalter. | • `TargetStateManifest::verify()` meldet `100 %` aufgelöste `SharedObject`-Wurzeln und Dynamic Fields für alle `Track M`-Ziele.<br>• `0` leere `"commands": []`-Seeds in `admitted/`. |
| **Phase 4: 9 Semantische Graphkanten, Zero-Copy Arrow IPC & 5-Speicher-Ring-Roundtrip** | `Paket D` (`W4`/`W6`) | `Hydrogen` + `Flash` Dataflow Worker | 1. Extraktion der 9 semantischen Protokollkanten + 8 Skry-Kanten in Kùzu L2 (`shadow-control` & Jetson) und Synchronisation nach Neo4j 5.26+ auf dem Ubuntu PC (`192.168.178.41:7687`), Cloud Spanner (`ShadowUnifiedGraph`) und BigQuery (`shadow-511912.shadow_asi_arch`).<br>2. Idempotenz-Test für Reverse-ETL (`canonical_finding_key`). | • `pytest tests/test_v11_dataflow_domain_openclaw.py` & `tests/test_edge_recovery.py` bestehen auf Windows, `shadow-control` und Jetson.<br>• Doppelte Einspielung desselben Events erzeugt `0` Duplikate. |
| **Phase 5: Domänengeleiteter End-to-End Referenz-Durchlauf (`Track S` Eichung + `Track M` Live-Verifikation)** | `Paket E` (`W3`/`W5`) | `Argon`, `Carbon`, `Hydrogen` | 1. **Track S Eichung:** Ausführung von `CALIB-01` (`checked_shlw` $V_{\text{vuln}} \to \text{Confirmed}$ mit $n=2^{192}$, $V_{\text{patched}} \to \text{Refuted}$) und `Rule 8` (`balance::join` $\to$ `REJECTED_LINT_FP`).<br>2. **Track M Live-Durchlauf:** Domänengeleiteter Zyklus `Cognitive 1 -> Cognitive 2 (Z3/cvc5 Vorabprüfung + 4-Stufen Pyth PTB) -> Exec (Movy Multi-Core + TreeTracer + Sui Prover + PARALLAX :9002/:9005) -> Cognitive 3 (Gate A->B->D->C + D-UCB1 Update)`. | • Alle 5 Abnahmenachweise aus `§ 15.1` sind mit echten Lauf-Artefakten belegt.<br>• Live-Diagnose (`ps`, `free -h`, `df -h`, Prometheus `:9090`/`:9101`) zeigt gesunde Multi-Core-Auslastung ohne `InfiniteLoopOracle`-Stdlib-Rauschen. |
| **Phase 6: Gemeinsamer Git-Commit, System-Index-Update & Abschluss-Dokumentation** | `W6` (`N10`) | `Argon` + `Hydrogen` | 1. Aktualisierung des System-Index (`artifacts/system-index-desktop/summary.json`) und aller kanonischen Tracking-Dateien.<br>2. Sauberer Git-Status-Abgleich über Local Windows, Cloud-VM und Jetson. | • `git status`, `docs/progress.json`, `docs/coordination.json` und `docs/00-PROGRESS.md` sind vollständig synchron. |


---

## Kapitel 19: VM Stille Fehler (`GAP-OBS-01..06`, `movy --graphql` Crash), Live Cloud Spanner, `FATMA_BACKUP_20261114` & `shadow_scp_ro` (`v11.3`)

### § 19.1 Forensische Aufklärung der stillen VM-Fehler & Observability-Lücken (`GAP-OBS-01..06`)
Die Live-Prüfung auf `shadow-control` (`europe-west3-a`, Linux `7.0.0-1017-gcp`, `93.9 GiB` RAM, davon `62.4 GiB` frei) deckte sechs reale Debug- und Telemetrieblindheiten auf (`cloud-spanner-devops-observability-debug-2026-11-15.json`):

| Gap-ID | Schwere | Verifizierte Ursache auf `shadow-control` | Konsequenz & Pflichtfix (`v11.3`) |
| :--- | :--- | :--- | :--- |
| **GAP-OBS-04** | **HIGH / KRITISCH** | **6 von 8 Movy-Subprozessen stürzen sofort ab:** `sui_x_oracle.log`, `navi_prime_defensive_audit.log`, `integer_mate.log`, `suilend_defensive_audit.log`, `token.log`, `test_coin.log` brechen mit `error: unexpected argument 'https://graphql.mainnet.sui.io/graphql' found` ab, weil Python eine URL nach `--graphql` (Boolean-Flag in Movy v0.0.4!) übergibt und Exit-Codes ignoriert (`ALL_8_RUNNING`). | Pre-Flight CLI-Validator + Korrektur von `--graphql` (ohne Positions-URL) in allen Launcher-Skripten (`shadow_movy_l0_l9_engine.py` / `scripts/`) + strikte Exit-Code-Prüfung und Prometheus-Error-Counter. |
| **GAP-OBS-01** | **CRITICAL** | Ops Agent (`/etc/google-cloud-ops-agent/config.yaml`) überwacht nur `/var/log/shadow/*.log`, `/mnt/disks/shadow-data/movy_runs/*.log` und `movy_dual_solver_orchestrator.log`, **nicht** `/mnt/disks/shadow-data/shadow-rust-controller.log` oder `/mnt/disks/shadow-data/logs/*.log`. | Panics, SMT-Timeouts und gRPC-Fehler von `shadow-rust-controller.service` sind in Cloud Logging unsichtbar $\longrightarrow$ Pfade explizit in `config.yaml` aufnehmen. |
| **GAP-OBS-02** | **CRITICAL** | 6 systemd-Units (`shadow-stage3-5-verifier`, `shadow-telemetry-engine`, `sui-fork-339738000`, `sui-fork-341905794`, `shadow-movy-engine`, `sui-rpc-shim`) schreiben nach `journald`, aber Ops Agent hat keinen `systemd`-Receiver. | Fork-Crashes oder Daemon-Restarts bleiben unbemerkt $\longrightarrow$ Fluent-bit `systemd`/`journald`-Input in Ops Agent ergänzen. |
| **GAP-OBS-03** | **CRITICAL** | `shadow_ops_auto_error_watchdog.py` schreibt `20` Live-Alerts (`6` CLI-Crashes + `14` kleine/Stub-`env.bin`-Warnungen) nach `/dev/shm/shadow_ipc/ops_watchdog.prom`, aber Ports `:9101`/`:9090` serven diese Datei nicht. | Alle `20` Watchdog-Alarme stecken isoliert in `/dev/shm` $\longrightarrow$ `/dev/shm/shadow_ipc/ops_watchdog.prom` direkt durch `shadow_prometheus_exporter.py` auf `:9101` ausliefern. |
| **GAP-OBS-05** | **HIGH** | Keine GCE-Auto-Healing- oder Health-Probes auf `:9101`, `:9090`, `:9002`, `:9005` sowie volle Root-Disk (`95 %` belegt). | Root-Disk bereinigen (`/var/log`/Temp/`cargo` nach `/mnt/disks/shadow-data` auslagern) und IAP/HTTP/gRPC Health-Probes einrichten. |
| **GAP-OBS-06** | **MEDIUM** | `Gate C`-Ablehnungen (`REJECTED_GATE_C_NET_EXTRACTION_LOW`) und `simulate_transaction_grpc`-TCP-Mock (`vm_execution_bridge.rs:807-835`) werden nicht als strukturierte Metriken gezählt. | Dedizierte Prometheus-Metriken + Ablösung des 150-ms-TCP-Stubs durch echte Tonic gRPC `ExecuteTransactionBlock`-Aufrufe gegen `:9002`/`:9005`. |

### § 19.2 Live Cloud Spanner (`shadow-spanner-free`) & `Zero-Mock` Ausführungs-Pfad
1. **Cloud Spanner Live-Bestand (`shadow-511912`, `regional-europe-west3`, `FREE_INSTANCE`, `100` PU, Ablauf `2027-01-20`):**
   - `shadow_graph_from_513712` (`4.235` Zeilen): Graph **`ShadowUnifiedGraph`** (`GraphNode`: `1.670` Zeilen, `GraphEdge`: `1.999` Zeilen), `VerifiedFinding`: `542`, `ShadowDocumentationIndex`: `19`, `FrameworkExecution`: `5`; leere Schemas bereit für `ShadowDocsKnowledgeGraph` (`DocFile`, `DocParagraph`, `SystemEntity`, `DocEntityEdge`, `DocSeqEdge`, `sui_live_object_locks`).
   - `shadow_state_db` (`2` Zeilen in `sui_live_object_locks`), `cymbal_from_513712` (`950` Zeilen Demo/Graph `ECommerceGraph`).
   - **Abgleich gegen `docs/10`:** Produktiv deployed ist `ShadowUnifiedGraph` (`GraphNode`/`GraphEdge`), nicht der historische Entwurf `MovyAuditGraph`. Alle Reverse-ETL-Writer (`storage_router.rs` / `edge_memory/`) müssen exakt gegen `ShadowUnifiedGraph` schreiben (und `ShadowDocsKnowledgeGraph` für die bereinigten Markdown-Dokumente befüllen).
2. **Kritischer Mock-Stopp in `vm_execution_bridge.rs:807-835`:** `simulate_transaction_grpc` führt aktuell nur einen 150-ms-TCP-Socket-Probe aus und gibt feste `150_000` Gas + synthetisches `FieldCreated`-Event zurück. In Phase 3 wird diese Funktion durch echte HTTP/2 Tonic gRPC-Protobuf-Aufrufe gegen PARALLAX `:9002` (CP `339738000`) / `:9005` (CP `341905794`) sowie `movy sui replay-seed --trace` ersetzt.

### § 19.3 Bestandskonsolidierung aus `FATMA_BACKUP_20261114` & `shadow_scp_ro`
| Lokaler Backup-Bestand | Verifizierter Umfang | Wertvolle reaktivierbare Artefakte |
| :--- | :--- | :--- |
| [`FATMA_BACKUP_20261114`](file:///C:/Users/User/Desktop/FATMA_BACKUP_20261114/MANIFEST.md) | **`3.095` Dateien (`4.416,38 MB`)**, davon `4.411,18 MB` aus `shadow-9cd16-513712` | `heavy_worker_spot_archive.tar.zst` (`1.177,84 MB`), `prover_worker_spot_archive.tar.zst` (`1.884,94 MB` mit Toolchain/Prover), `revela_vm3_archive.tar.zst` (`1.177,84 MB` + `/home/User/*.py`), `vm_configs/{heavy_worker_config.json, prover_worker_config.json, belobog_worker1_config.json}`, `spanner/shadow1/` (`20` Export-JSONs + DDLs), `shadow-513712-asi-arch-artifacts` (`89` Dateien inkl. `34,8 MB` Cluster-Backup & `advanced_domain_catalog.json`). |
| [`shadow_scp_ro`](file:///C:/Users/User/Desktop/shadow_scp_ro) | **`9.236` Dateien (`2.161,77 MB`)**, davon `1.975,47 MB` in `checkpoint_full` | Echte Mainnet-Snapshots unter `env_snapshots/`: **`cetus_clmm`** (`env.bin` `183,37 MB` + `fuzz_meta.json` `648,64 MB`, CP `341905794`), **`deepbook`** (`7,27 MB` / `40,58 MB`), **`navi_prime`** (`0,73 MB` / `26,98 MB`), **`suilend`** (`0,70 MB` / `17,46 MB`), **`x_oracle`** (`0,34 MB` / `14,38 MB`) + vollständige Move-Quellen/Builds (`cetus_clmm`, `deepbookv3`, `scallop_protocol`, `sui_x_oracle`, `suilend_defensive_audit`, `navi_prime_defensive_audit`, `move-stl`, `integer-mate`). **Hinweis:** `args.json` enthielt historisch `"force_removal": true` (`-f`-Löschursache!) und `scallop_protocol`/`triplet1`/`triplet2` besitzen dort **noch kein** `env.bin` $\longrightarrow$ echte Hydration per PARALLAX `:9002/:9005` + `--only-init` ohne `-f`. |

### § 19.4 Codespaces, Azure CLI & DevOps Automation Gap Closure
- `az` CLI (`2.91.0`) ist lokal verfügbar; `gh` CLI (`SHADOWBASAR`) hat Scopes `gist`, `read:org`, `repo`, `workflow` (für Codespaces fehlt nur `codespace` Scope).
- `.devcontainer/devcontainer.json` (`--shm-size=8gb`) wird um non-blocking Tooling-Checks ergänzt; CI-Workflows in `.github/workflows/{ci.yml,frameworks-smoke.yml}` und `scripts/ci/run_checks.py` werden nach jedem Phasen-Abschluss gegen echte Test-Suites gefahren.

---

## Kapitel 20: Durchbruch der 75-Muster-/Modulo-Grenze, Kùzu `1,10 GB` Diagnose, PC$\leftrightarrow$VM Neo4j Diff, Jetson-12-JSON Rettung, Codex-Sync & Docs `06..15`/`70` Sanierung

### § 20.1 Warum Domänenwissen bei `75` hing & Graphkanten synthetisch waren (Exakte Code-Ursachen)
Die Tiefenprüfung von `edge_memory/sync_unified_multi_graph.py`, `rust_controller/` und `crates/domain/` ergab 5 konkrete Engpässe:
1. [`rust_controller/tests/v11_dataflow_domain_openclaw.rs:80`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/tests/v11_dataflow_domain_openclaw.rs#L80): Hartcodierte Behauptung `assert_eq!(patterns.len(), 75, ...)` blockiert jedes Wachstum über `75` Domänenmuster (`DOM-001..075`) hinaus!
2. [`edge_memory/sync_unified_multi_graph.py:225-384, 518`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L225-L384): Lädt nur `advanced_domain_catalog.json` (`75` Einträge) und erzeugt die `485` Combos (477 Stück) sowie `796` Missionen über **Modulo-Schleifen (`i % len(channels)`)** statt die realen Exports zu laden:
   - `data/corpus/function_defect_eval_space_373740.jsonl.gz` (`373.740` Zeilen)
   - `data/cloud_results_backup/bigquery/shadow_asi_arch__combinatorics_4060_full_space.json` (`3,16 MB`, `4.060` Tripel)
   - `data/cloud_results_backup/bigquery/shadow_asi_arch__domain_exploit_and_spec_nodes.json` (`1,58 MB`) & `domain_group1_move_findings.json` (`1,54 MB`)
   - `asi_arch_memory.db` (`3.185` `verified_findings_v4`, `6.000` Episoden) & `SHADOW_COMBINATION_MASTER_REPORT.pdf` (`21.679` reale Kombinationen / MVD `1.100+` Findings).
3. [`rust_controller/src/generated_invariants.rs:453, 648-697`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs#L648-L697): Match-Arme decken nur `DOM-001..075` statisch ab; `DOM-076..082+` und generische Regelklassen aus den `12` Verifikations-JSONs müssen datengetrieben eingebunden werden.
4. **Unverdrahtete `main.rs`-Module (`GAP-02..06`):** `scheduler_mmode.rs` (`MapElitesArchive` + `MarkovCampaignMachine`, `0` Referenzen in `main.rs`), `build_tree_sitter_ast_args` (`vm_execution_bridge.rs:961`), `build_treetracer_branch_inversion_args` (`vm_execution_bridge.rs:971`), `decompile_bytecode_revela` (`prover_smt.rs:580`), `build_skry_datalog_cpg_args` (`vm_execution_bridge.rs:948`), `ToolArm::MoveScanner` (fehlendes CLI-Mapping) und automatischer Move-MSL-Spec-Injektor (`sui-prover`).

### § 20.2 Kùzu `1,10 GB` Diagnose & Zwei-DB-Bereinigung auf `shadow-control`
- **Messbeweis (kein Fehler, aber fragmentiert):** `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` (`1.103.626.240 B`) enthält `27` aktive Tabellen mit `297,11 KB` Live-Stringdaten (`796` `MissionTripletNode`, `769` `MovyFunctionNode`, `485` `MultiDefectComboNode`, `224` `MovyStructNode`, `200` `DualGraphNode`, `111` `MovyModuleNode`, `68` `DomainPatternNode`), **`518 MB` Null-Byte-Sparse-Blöcke** und **`~535 MB` verwaiste Seiten aus `DROP TABLE`-IDs (`12,14,16,18,20,22,25,29,33,35`)**. Read-Only Multi-Hop-Latenz ist top (`5,28 ms` 1-Hop, **`21,26 ms` für 4-Hop über `13.537.412` Pfade**).
- **Aktion:** Ein sauberer `EXPORT DATABASE` $\to$ `IMPORT DATABASE` Re-Build schrumpft Kùzu von `1,10 GB` auf `< 50 MB` bei Erhalt aller Knoten/Kanten + Einbindung von `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` (aktuell `42 MB` durch `PID 821` gesperrt; Single-Writer-Zugriff strikt über einen dedizierten IPC/Reader-Writer-Service lösen!).

### § 20.3 Bidirektionaler PC Neo4j (`192.168.178.41:7687`) $\leftrightarrow$ VM Neo4j Abgleich
- **VM Neo4j (`6.422` Knoten / `9.604` Kanten):** Hält `1.824` `MoveFunction`, `1.223` `MovyFunction`, `3.184` `CALLS`, `542` `VerifiedFinding`, `796` `MissionTripletNode`, `485` `MultiDefectComboNode`, `75` `DomainPatternNode`.
- **Ubuntu PC Neo4j (`2.128` Knoten / `456` Kanten):** Hält **neuere Regeln**, die auf der VM fehlen:
  - **`4` fehlende `MultiDefectComboNode`s:** `COMBO-JOB-TRUE-041` bis `COMBO-JOB-TRUE-044`.
  - **`7` fehlende neuere `DomainPatternNode`s:** `DOM-MOVE2024-MACRO-GUARD-RETURN-076`, `DOM-UPGRADE-ENUM-BCS-DESERIALIZE-077`, `DOM-LENDING-CTOKEN-DOUBLE-ROUND-078`, `DOM-CROSS-MARGIN-SUBACCOUNT-ISOLATION-079`, `DOM-PERP-ORACLE-VAMM-DESYNC-080`, `DOM-CLOB-EXPONENT-BUFFER-OVERFLOW-081`, `DOM-OBLIGATION-STUB-LIQUIDATION-IMMUNITY-082` (plus Name-Harmonisierungen `-071`/`-072`).
- **Aktion:** PC-Neuheiten (`COMBO-JOB-TRUE-041..044`, `DOM-076..082`) idempotent in VM Neo4j, Kùzu L2, Spanner `ShadowUnifiedGraph` & `advanced_domain_catalog.json` (plus Multi-Tausend BQAI/MVD-Erweiterung) einspeisen und im Gegenzug die `532` auf dem PC fehlenden `VerifiedFinding`s (`542` vs `10`) sauber spiegeln.

### § 20.4 Jetson Orin Nano Rettung (`12` JSONs) & Codex-Worktree Sync (`119` JSON-Diff)
1. **Jetson (`192.168.178.36`):** Für aktive Verifikation vollständig durch `shadow-control` abgelöst (nur `6,14 GB` RAM frei, ARM ohne AVX-512, Kùzu fast leer mit `6` Zeilen, Sophia `17` Episoden vs. `6.000`, Zombie-Daemon `PID 684804` seit 30.10.). **Einziger zu rettender Schatz:** Die **`12` Domain-Invarianten-JSONs + `SOURCES.md` + `STORE_MANIFEST.json`** unter `/home/or/shadow1/data/knowledge_stores/verifikationswissen/` nach `Shadow1/data/knowledge_stores/verifikationswissen/` und `shadow-control` kopieren, danach Zombie-Daemon `PID 684804` stoppen/deaktivieren!
2. **Codex-Worktree Abgleich (`C:\Users\User\.codex\worktrees\devops-bootstrap\Shadow1`, `119` JSONs geprüft):**
   - **6 wertvolle Codex-Dateien nach `Shadow1` importieren:** `config/agent-runtime.json`, `config/foundry-targets.json`, `config/frameworks.json`, `config/knowledge-projections.json`, `docs/devops/import-manifest.json`, `docs/reports/vm-recovery-2026-11-13.json`.
   - **5 Drifts von `Shadow1` in Codex korrigieren:** `config/gcp-targets.json` (dort noch totes Konto `ersin@antifalsebounty.de` / `famous-analyzer-512614-f4`!), `config/system-contracts.json` (`recovery_contracts`), `docs/system-context.json` (`W4`/`W5` Claims), `docs/coordination.json`, `docs/progress.json`, plus `function-reconciliation.json` & `discovery-evidence-index.json`.

### § 20.5 Veraltete Dokumentation (`docs/06`–`docs/15` & `docs/70`) & PDF-Abstammung
- [`downloads-desktop-postnov10-and-codex-diff-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/downloads-desktop-postnov10-and-codex-diff-2026-11-15.json) belegt: `audit bericht frameowrk funtkone.pdf` ist ein 1:1 Druckexport von `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`, während [`Optimierte Move-Verifikations- & Cloud-Pipeline.md`](file:///C:/Users/User/Downloads/Optimierte%20Move-Verifikations-%20&%20Cloud-Pipeline.md) (`1,15 MB`) und `SHADOW_COMBINATION_MASTER_REPORT.pdf` (`21.679` Kombis) neue Referenzen liefern.
- In `docs/06..15` und `docs/70` wurden **`234` veraltete Belobog-Empfehlungen**, **`55` falsche Projekt-IDs (`shadow-9cd16*`)**, interne Header-Fehler (`docs/15` heißt intern `# 14_`) und unbewiesene `56`-Zero-Day-Pauschalclaims gefunden. Alle betroffenen MDs erhalten in Phase 0 klare **Stand-15.11.2026-Bereinigungs- und Zero-Belobog-/Projekt-ID-Korrekturen** (Erhalt historischer Daten als `Historical/Calibration`, aktive Ziele ausschließlich `shadow-511912`).

---

## Kapitel 21: Streng sequenzierter `v11.3`-Umsetzungsplan (`Phase 0` bis `Phase 5`) mit Unit-Tests, VM-Volllast & echten Smart-Contract-PoCs

Jede Phase wird der Reihe nach durch koordinierte **Flash-Subagenten (disjunkte Dateibesitzrechte)** unter Argon-Aufsicht ausgeführt und **erst nach echtem Test- und Live-Prozess-Nachweis sowie Update aller `00-*`/`.json`-Tracking-Dateien** abgeschlossen:

| Phase | Titel & Zuständigkeit | Konkrete Code-, Daten- & Infra-Aufgaben | Zwingende Abnahme-Tests & Live-Nachweise |
| :--- | :--- | :--- | :--- |
| **Phase 0** | **Dokumente `06..15`/`70`, Codex-6/5-Sync & Kanonische `00-*`/`.json` Synchronisierung**<br>(`Argon` + `Flash Implementer`) | 1. Übernahme der 6 Codex-JSONs (`config/{agent-runtime,foundry-targets,frameworks,knowledge-projections}.json`, `docs/devops/import-manifest.json`, `docs/reports/vm-recovery-2026-11-13.json`) nach `Shadow1` & Bereinigung der 5 Drifts in Codex (`shadow-511912`, `W4`/`W5`, `recovery_contracts`).<br>2. Bereinigung der `234` Belobog-Referenzen & `55` `shadow-9cd16*`-IDs + Header/Claim-Sanierung in `docs/06..15` & `docs/70`; Vermerk in `00-NAVIGATION-HUB.md` (`audit bericht frameowrk funtkone.pdf` = Print von `docs/70`; `Optimierte Move-Verifikations- & Cloud-Pipeline.md` & `21.679` Kombinationen referenziert).<br>3. Aktualisierung aller `00-*` & `docs/*.json` auf **Plan v11.3**. | • `python scripts/ci/run_checks.py --lane python-unit` & JSON-Schema-Checks aller `config/*.json` + `docs/*.json` ohne Fehler.<br>• `0` aktive Belobog-Empfehlungen & `0` falsche `shadow-9cd16`-Ziele in `docs/06..15` / `docs/70`. |
| **Phase 1** | **Jetson-12-JSON-Rettung, VM Root-Disk-Entlastung, Kùzu-Kompaktierung & Ops-Watchdog Fix (`GAP-OBS-01..06`)**<br>(`Hydrogen` + `Flash`) | 1. Copy `/home/or/shadow1/data/knowledge_stores/verifikationswissen/` (12 Invarianten-JSONs) $\to$ Windows `data/knowledge_stores/` & `shadow-control`; Zombie-Daemon `PID 684804` auf Jetson stoppen (`ssh`).<br>2. `shadow-control` Root-Disk (`95 %`) entlasten; Kùzu `1,10 GB` mittels `EXPORT/IMPORT DATABASE` auf `< 50 MB` schrumpfen (Read-Only Benchmark danach bestätigen) & Single-Writer-Lock-Pfad absichern.<br>3. Ops Agent `config.yaml` um `/mnt/disks/shadow-data/shadow-rust-controller.log`, `/mnt/disks/shadow-data/logs/*.log` und `systemd` (`journald`) ergänzen; `/dev/shm/shadow_ipc/ops_watchdog.prom` auf `:9101` ausliefern; `movy --graphql` CLI-Crashfix in allen Python-Launchern + Pre-Flight CLI-Validator! | • `df -h /` auf `shadow-control` `< 75 %`; Kùzu 4-Hop Benchmark weiter `< 30 ms`.<br>• Alle `8/8` Target-Launcher starten **ohne** `unexpected argument ...graphql` Fehler; Watchdog-Alerts `CLI argument error` = `0`.<br>• `curl http://127.0.0.1:9101/metrics` enthält Live-Watchdog-Metriken. |
| **Phase 2** | **Movy v0.0.4 Sovereign Core Patch auf `shadow-control` (`FlashWrapper` + `InfiniteLoopOracle` + Pyth 4-Step + Real Snapshots)**<br>(`Carbon` + `Flash`) | 1. `/mnt/disks/shadow-data/upstream_frameworks/movy`: `sui_fuzz.rs:195-228` (`FlashWrapper`) sauber aktivieren & mit `PARALLAX`-Kompatibilität bauen (`cargo build --release`).<br>2. `infinite_loop.rs:31` vs `:56` (3-teilige vs 2-teilige `ModuleId`-Schlüsselnormalisierung) fixen.<br>3. Echte Snapshots aus `C:\Users\User\Desktop\shadow_scp_ro\checkpoint_full\env_snapshots\{cetus_clmm,deepbook,navi_prime,suilend,x_oracle}` (und `--only-init` für `scallop`, `triplet1`, `triplet2` gegen `:9002/:9005`, **strikt ohne `-f`**) verifizieren und `args.json` `force_removal: false` setzen. | • `movy --version` & `movy sui fuzz --help` / `movy sui replay-seed --help` grün.<br>• Keine Stdlib-`0x1`/`0x2`-False-Positives mehr in `InfiniteLoopOracle`; `cetus_clmm` (`183,37 MB`), `deepbook` (`7,27 MB`) & `x_oracle` laufen ohne Instant-Abort. |
| **Phase 3** | **`rust_controller` Vollverdrahtung (`Zero-Mock`: Tonic gRPC, `scheduler_mmode`, `TreeTracer`, AST, `Revela`, `Skry`, `MoveScanner`, `sui-prover` MSL)**<br>(`Carbon` + `Flash Implementer`) | 1. `vm_execution_bridge.rs:807-835`: 150-ms-TCP-Stub durch echten HTTP/2 Tonic gRPC `ExecuteTransactionBlock`/`Simulate`-Call gegen `:9002`/`:9005` ersetzen.<br>2. `main.rs` mit `scheduler_mmode::{MapElitesArchive, MarkovCampaignMachine}`, Trace-Parser + `build_treetracer_branch_inversion_args`, `decompile_bytecode_revela`, `build_skry_datalog_cpg_args`, `build_tree_sitter_ast_args`, `run_movescanner_cli` und automatischem Move-MSL-Spec-Injektor (`sui-prover`) + 4-Stufen Pyth-Hermes-PTB-Prefix verdrahten.<br>3. Statt hartem `75`-Pattern-Cap dynamische Muster- & Invarianten-Lader (`generated_invariants.rs` + `v11_dataflow_domain_openclaw.rs >= 75`) + `crates/replay` / `crates/evidence-store` Stubs bereinigen. | • `cargo test --locked --workspace --manifest-path rust_controller/Cargo.toml` (auf Windows & `shadow-control`) + `crates_movy_adapted` + Root-Workspace **100 % grün (`0` failed)**.<br>• Dedizierte Unit-Tests für `MapElitesArchive` in Campaign-Loop, Pyth 4-Step-PTB, TreeTracer-Trace-Parser, Anti-FP `Rule 8/9` & Tonic gRPC-Client. |
| **Phase 4** | **Multi-Tausend Graph- & Wissens-Fusion (BigQuery + MVD `1.100+` + `21.679` Kombis + `373.740` Raum + PC$\leftrightarrow$VM Neo4j + Spanner)**<br>(`Hydrogen` + `Flash`) | 1. `edge_memory/sync_unified_multi_graph.py` umbauen: Modulo-Schleifen entfernen! Stattdessen echte Ingestion von `combinatorics_4060_full_space.json` (`4.060`), `function_defect_eval_space_373740.jsonl.gz` (`373.740`), `domain_exploit_and_spec_nodes.json`, `domain_group1_move_findings.json`, `asi_arch_memory.db` (`3.185` Findings), `21.679` Kombis (`SHADOW_COMBINATION_MASTER_REPORT.pdf`) & den `12` Jetson-JSONs.<br>2. Bidirektionaler Neo4j-Sync: `DOM-076..082` + `COMBO-JOB-TRUE-041..044` vom Ubuntu PC (`192.168.178.41:7687`) nach VM Neo4j & Kùzu; `532` `VerifiedFinding`s von VM nach PC.<br>3. Reverse-ETL-Daemon nach Cloud Spanner (`ShadowUnifiedGraph` & `ShadowDocsKnowledgeGraph`) + BigQuery `shadow-511912.shadow_asi_arch*`. | • `pytest` (`test_edge_recovery.py`, `test_v11_dataflow_domain_openclaw` / Python Schema Tests) **100 % grün**.<br>• Live-Abfragen belegen echte >1.000+ reale Graph-Knoten/Kombis in Kùzu, VM Neo4j, PC Neo4j & Spanner (`0` synthetische Modulo-Missions in Neu-Imports). |
| **Phase 5** | **Volle Multi-Core VM-Schwarm-Ausführung (`8` Frameworks) & Echte Smart-Contract-PoC-Validierung (`Gate A -> B -> D -> C`)**<br>(`Argon`, `Carbon`, `Hydrogen`, `Flash PoC Validator`) | 1. Start der vollen parallelen Multi-Core-Pipeline auf `shadow-control` (Zero-Copy `/dev/shm`, `PARALLAX :9002/:9005`, Movy + `FlashWrapper` + `Pyth` 4-Step + `TreeTracer`, Dual-Solver `Z3`/`cvc5`, `sui-prover` MSL, `Certora cvlm`, `Revela`, `Skry`, `MoveScanner`).<br>2. End-to-End **Track S** Eichung (`CALIB-01` `checked_shlw` $V_{\text{vuln}} \to \text{Confirmed}$, $V_{\text{patched}} \to \text{Refuted}$; `Rule 8` `balance::join` $\to \text{Refuted}$) **und Track M** reale PoC-Validierung auf unmodified Mainnet Targets (`x_oracle`, `cetus_clmm`, `deepbook`, `scallop`, `navi_prime`, `suilend`).<br>3. Abschluss-Sync aller kanonischen JSONs (`docs/progress.json`, `docs/coordination.json`, `docs/system-context.json`, `00-PROGRESS.md`, `00-EDITOR-HANDOFF.md`) + CI-Lauf. | • Reale reproduzierbare PoC-Artefakte (`movy sui replay-seed --trace` / `sui move test` / `sui-prover` Gegenbeispiel / `Z3`/`cvc5` SAT + PARALLAX Net Extraction $> \$100$) unter `docs/reports/` verifiziert.<br>• Live-VM-Diagnose (`systemctl`, `ps`, `free -h`, `top`/CPU, Prometheus `:9101`) zeigt gesunde Multi-Core-Last ohne hängende `0.0%`-Worker oder stumme Crashes. |

---

## Kapitel 22: `v11.4` — Vollständiges 40-Subagenten-Ledger (Zero-Subagent-Kill), Reine Tonic HTTP/2 gRPC-Architektur (`:9002/:9005`), Adaptiver 5-Speicher-Ring × `sui_audit_workflow` $\leftrightarrow$ `shadow-rust-controller` (`4.060` / `373.740`, Zero Hardcoded Invariants) & Nahtlose Fortsetzung ab Phase 1B

> [!CAUTION]
> **Vier unverhandelbare Architektur-Korrekturen (`v11.4`):**
> 1. **ZERO-SUBAGENT-KILL & KEIN NEUSTART BEI 0:** Es wird **niemals** ein Subagent gekillt (`manage_subagents(kill/kill_all)` ist verboten) und **niemals** eine neue 40er-Welle redundanter Subagenten gestartet. Bestehende Subagenten werden über ihre `conversationId` per `send_message` wiederverwendet; alle bereits gelieferten Ergebnisse (`docs/reports/*.json`) und abgeschlossenen Phasen (`Phase 0 Track A & B`, `Phase 1A`) bleiben 100 % erhalten.
> 2. **100 % NATIVE TONIC HTTP/2 gRPC (`tonic` + `prost` Protobuf `sui.rpc.v2beta2`) — 0 % HTTP/1.1 JSON-RPC / `reqwest` / `--graphql`:** HTTP/1.1 JSON-RPC und GraphQL (`https://graphql.mainnet.sui.io/graphql`) verursachten Rate-Limits, fehlende BCS-Objekt-Streams und den sofortigen Absturz von 6 Movy-Zielen (`error: unexpected argument 'https://graphql.mainnet.sui.io/graphql' found`). Sowohl `PARALLAX` (`sui-fork-real` auf `127.0.0.1:9002` CP `339738000` und `127.0.0.1:9005` CP `341905794`) als auch `Movy v0.0.4 Sovereign Core` (`SuiGrpcClient` in `crates/movy-sui/src/grpc.rs`) sprechen **ausschließlich reines Tonic HTTP/2 gRPC**. `rust_controller` nutzt daher in `vm_execution_bridge.rs` und `parallax_fork.rs` echtes `tonic` gRPC (`SimulateTransaction` / `ExecuteTransactionBlock` / `SubscribeCheckpoints`) — **niemals** `reqwest`-HTTP-Workarounds oder 150-ms-TCP-Stubs!
> 3. **0 % HARTCODIERTE INVARIANTEN — 100 % ADAPTIVER 5-SPEICHER-RING × `sui_audit_workflow` (Python) $\leftrightarrow$ `shadow-rust-controller` (Rust) ÜBER DEN `4.060` $\to$ `796` $\times$ `373.740` RAUM:** Invarianten dürfen **niemals** in `rust_controller/src/main.rs` (`PROP_CETUS_CHECKED_SHLW_001`) oder `generated_invariants.rs` auf 1 oder 75 feste Regeln hartcodiert werden! Stattdessen speist der **5-Speicher-Ring** (`BigQuery` `shadow_asi_arch` mit `373.740` `function_defect_eval_space` & `4.060` $\to$ `796` Tripeln $\to$ `Dual Neo4j` PC `192.168.178.41` + VM `:7687` $\to$ `Kùzu CSR` `kuzu_db` $\to$ `Cognee ECL` & `Sophia III SQLite` `asi_arch_memory.db` + `12` Verifikationswissen-JSONs) über **`src/sui_audit_workflow/`** (`memory_graph.py`, `z3_formal_prover.py`, `combinatorics_engine.py`, `cartography_and_4maps.py`, `mcp_server.py`) und **`edge_memory/`** dynamische `PropertySpec`-Hypothesen und `ConcreteExecutionSeed4D`-Missionen in **`shadow-rust-controller`** (`storage_router.rs`, `search_space_4d.rs`, `scheduler_mmode.rs` `MapElitesArchive` + `MarkovCampaignMachine` + `DiscountedUcb1Bandit`, `property_spec.rs` 7-Artefakt-Compiler) ein.
> 4. **ALLE 8 ORTHOGONALEN FRAMEWORKS LIVE AUF `shadow-control`:** Jedes gewählte UCB1-/MAP-Elites-Arm-Target wird real auf der VM ausgeführt (`MovyFuzz` mit aktiviertem `FlashWrapper` + 4-Step Pyth Hermes PTB, `MovyConcolic` + `TreeTracer` Branch-Inversion, `Z3 4.11.2` + `cvc5 1.4.2` 256-Bit `QF_BV` Racer, `sui-prover` v1.5.3 + Boogie v3.5.8 mit temporärem MSL-Spec-Injektor, `Certora cvlm`, `Revela` Stackless CFG Decompiler, `MoveScanner` 12 Templates `CAP-01..TIME-12`, `Skry` Datalog 8 Kanten + `tree-sitter-move` AST).

---

### § 22.1 Vollständiges 40-Subagenten-Ledger & Bereits Verifizierte Berichte (`docs/reports/*.json`)

Alle bisherigen Subagenten-Läufe sind in den Transkripten und unter [`docs/reports/`](file:///c:/Users/User/Desktop/Shadow1/docs/reports) dauerhaft gesichert. Nachfolgend sind die maßgeblichen Subagenten, ihre verifizierten Ergebnisse und ihre Wiederverwendungs-Rolle für die verbleibenden Schritte dokumentiert:

| Subagent-ID (`conversation://`) | Rolle & Fokus | Verifizierter Ergebnis-Bericht in `docs/reports/` / Status | Zentrale Bewiesene Erkenntnisse (Bereits auf Disk gesichert) |
| :--- | :--- | :--- | :--- |
| [`7f7e5a1a`](conversation://7f7e5a1a-f7fd-4d20-b176-c314dcedeb74) | `Flash Docs 06-15 & PDF Deep Gap Auditor` | [`audit-docs-06-to-15-deep-gaps-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-docs-06-to-15-deep-gaps-2026-11-15.json) (`53.136 B`) — **VERIFIED** | Deckte die 8 Code-Disconnects auf: `assert_eq!(patterns.len(), 75)` in `v11_dataflow_domain_openclaw.rs:80`; synthetische Modulo-Schleifen in `sync_unified_multi_graph.py:225-384`; `scheduler_mmode.rs` (`MapElitesArchive`, `MarkovCampaignMachine`), `TreeTracer`, `tree-sitter-move`, `Revela`, `Skry`, `MoveScanner` in `main.rs` unverdrahtet; `234` alte Belobog- & `55` alte `shadow-9cd16`-Referenzen in `docs/06..15`/`70`. |
| [`4e9b8740`](conversation://4e9b8740-cbbb-433d-80a3-51ca253c96c3) | `Flash Live VM Kuzu Neo4j Movy Forensic Auditor` | [`live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json) (`17.675 B`) — **VERIFIED** | Bewies auf `shadow-control`: `kuzu_db` (`1,10 GB`) hat `297 KB` aktive Strings, `518 MB` Sparse-Nullblöcke & `535 MB` alte `DROP TABLE`-Seiten (`12..35`), liefert aber **`21,26 ms` für 4-Hop über `13.537.412` Pfade** (`5,28 ms` 1-Hop); `kuzu_l2_db` (`42 MB`) durch `PID 821` gesperrt; exakter Diff PC Neo4j (`82` Patterns `DOM-076..082`, `489` Combos `COMBO-JOB-TRUE-041..044`) vs. VM Neo4j (`542` `VerifiedFinding`, `1.824` `MoveFunction`); `sui_fuzz.rs:195-228` `FlashWrapper` auskommentiert; `solver.rs` Argon-Patch aktiv. |
| [`17d13cd2`](conversation://17d13cd2-c460-4db1-9edf-2996e9451ea3) | `Flash Control-Plane data/MAP & Jetson Auditor` | [`audit-data-map-sui-audit-and-jetson-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-data-map-sui-audit-and-jetson-2026-11-15.json) (`25.185 B`) — **VERIFIED** | Bewies die komplementäre Dual-Control-Plane: **`sui_audit_workflow` (`20` Python-Dateien, `9.000` LOC: `mcp_server.py`, `memory_graph.py`, `z3_formal_prover.py`, `cartography_and_4maps.py`, `combinatorics_engine.py`, `adk_canonical_pipeline.py`)** $\leftrightarrow$ **`shadow-rust-controller` (`26` Rust-Dateien, `14.336` LOC)**; lokales `data/` hat `7.809` Dateien (`311,42 MB`); identifizierte die `12` einzigartigen Invarianten-JSONs auf dem Jetson (`192.168.178.36`). |
| [`a2ccc8f3`](conversation://a2ccc8f3-2268-46e3-841d-aa59ed056b84) | `Flash PoC Validation & 06.11 Proof Auditor` | [`audit-real-pocs-validation-pipeline-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-real-pocs-validation-pipeline-2026-11-15.json) (`18.460 B`) — **VERIFIED** | Bewies die Herkunft von `shadow-rust-controller` (`7.444.808 B` gestripptes Linux-ELF vom `06.11.`), prüfte die End-to-End-PoC-Kette (`movy sui replay-seed --trace`, `sui move test`, `sui-prover`, `Z3`/`cvc5`, `cvlm`) und entlarvte den 150-ms-TCP-Probe-Mock in `vm_execution_bridge.rs:807-835` (`simulate_transaction_grpc`). |
| [`59ab8145`](conversation://59ab8145-0449-49d8-8659-80fa9b3ddbc9) | `Flash Downloads Desktop PostNov10 & Codex JSON Extractor` | [`downloads-desktop-postnov10-and-codex-diff-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/downloads-desktop-postnov10-and-codex-diff-2026-11-15.json) (`32.938 B`) & [`audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json) (`5.722 B`) — **VERIFIED** | Extrahierte alle Downloads/Desktop-MDs & PDFs (`Optimierte Move-Verifikations- & Cloud-Pipeline.md` `1,15 MB`, `SHADOW_COMBINATION_MASTER_REPORT.pdf` `21.679` Kombis), `FATMA_BACKUP_20261114` (`3.095` Dateien, `4,42 GB`), `shadow_scp_ro` (`9.236` Dateien, `2,16 GB` inkl. echter `env.bin`/`fuzz_meta.json` für `cetus_clmm`, `deepbook`, `navi_prime`, `suilend`, `x_oracle`) und den `119`-JSON-Diff zu Codex. |
| [`f57c49bc`](conversation://f57c49bc-9f9c-4378-bae0-e42f58bb6d22) | `Flash Cloud Spanner DevOps & VM Debug Auditor` | [`cloud-spanner-devops-observability-debug-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/cloud-spanner-devops-observability-debug-2026-11-15.json) (`16.677 B`) — **VERIFIED** | Verifizierte Cloud Spanner `shadow-spanner-free` (`ShadowUnifiedGraph`: `1.670` `GraphNode`, `1.999` `GraphEdge`, `542` `VerifiedFinding`) und die 6 stillen VM-Fehler `GAP-OBS-01..06` (inkl. `error: unexpected argument https://graphql.mainnet.sui.io/graphql found` bei 6 Movy-Targets und `20` isolierten Watchdog-Alerts in `/dev/shm/shadow_ipc/ops_watchdog.prom`). |
| [`cc7a03bb`](conversation://cc7a03bb-f759-48da-91c1-9a16d5fd890d) | `Flash Phase-0 Docs 06-15 & 70 Sanitizer` | **Phase 0 Track A ABGESCHLOSSEN & VERIFIZIERT** | Bereinigte alle `16` Markdown-Dokumente (`docs/06_*.md .. 15_*.md`, `docs/70_*.md`) mit kanonischem `Stand 15.11.2026`-Banner, `shadow-511912`-Bindung und Zero-Belobog-Doktrin (`0` unannotierte `shadow-9cd16`-Reste). |
| [`8c5e43ab`](conversation://8c5e43ab-21ab-46e3-b8ac-12522fd9c292) | `Flash Phase-0 Codex & Canonical 00/JSON Syncer` | **Phase 0 Track B ABGESCHLOSSEN & VERIFIZIERT** | Synchronisierte die `6` Codex-JSONs nach `Shadow1` und die `7` gedrifteten JSONs zurück in den Codex-Worktree (`123/123` JSONs in `Shadow1` + `50/50` in Codex valide; `python-unit` `78 passed, 0 failed`). |
| [`c2e303db`](conversation://c2e303db-91b2-4dfa-bd20-30f04a750df2) | `Flash Phase-1A Jetson Rescue & Orphan Stopper` | [`phase1-jetson-rescue-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/phase1-jetson-rescue-2026-11-15.json) (`13.637 B`) — **Phase 1A ABGESCHLOSSEN** | Stoppte & deaktivierte den verwaisten Jetson-Daemon (`PID 684804`) und sicherte alle `15` Dateien (`12` Invarianten-JSONs + `README.md` + `SOURCES.md` + `STORE_MANIFEST.json`) mit 3-Wege-SHA256-Parität nach Windows und `shadow-control`. |
| [`92cfc91c`](conversation://92cfc91c-349b-4670-a2dd-4ebf094ae618) | `Flash Phase-1B Cloud-VM Relief Kùzu & Ops Agent Fixer` | **Wird per `send_message` für Phase 1B fortgesetzt** | Hat Root-Disk `/` bereits von `95 %` auf `85 %` (`37 GB` frei) gesenkt und bereinigt `/mnt/disks/shadow-data/belobog_runs/archive_gold_20261103/source_packages/target/` + Kùzu-Kompaktierung + Ops-Agent/Prometheus `:9101` + `--graphql` Fix. |
| [`8fcbfa48`](conversation://8fcbfa48-ceb3-4959-b2ea-0dc3fe4fc0bd) | `Phase-3A Rust Controller Zero-Mock Implementer` | **Wird per `send_message` mit korrigierter `v11.4`-Spezifikation (`tonic` gRPC + dynamischer 5-Speicher-Ring) gesteuert** | Steht bei `step_index: 0` bereit (hatte noch keinen Code geändert) und übernimmt nach Plan-Freigabe den exakten `tonic`-gRPC- & dynamischen 5-Speicher-Ring-Umbau in `rust_controller/`. |
| [`feabf19c`](conversation://feabf19c-45c7-48c8-865e-1d264916524d), [`e0f6035f`](conversation://e0f6035f-26b4-4d0a-8df9-f8d1a2034708), [`45ca4123`](conversation://45ca4123-42da-4c29-ba6c-d83f0f1956f5), [`333dc26d`](conversation://333dc26d-231b-4651-ada5-033a1733637c) | `Carbon`, `Hydrogen` & `Argon` Spezial-Auditoren | [`movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json), [`master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json), [`argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json), [`hydrogen-bq-cyber-sources-devops-index-and-novelty-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/hydrogen-bq-cyber-sources-devops-index-and-novelty-2026-11-15.json) | Vollständige 35-Crate-Matrix, W1–W6 Koordinationsabgleich, AST/TreeTracer/MoveScanner/Skry-Architektur und BigQuery Cyber-Analytics-Quellen. |

---

### § 22.2 Warum Movy-Instanzen auf `shadow-control` abstürzten oder `0` Funde lieferten — Vollständige Ursachen- & Fix-Matrix

Die forensische Auswertung der Live-VM (`live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json`, `cloud-spanner-devops-observability-debug-2026-11-15.json`, `task-2100`, `task-2115`) belegt **7 konkrete technische Ursachen** auf `shadow-control`, warum Movy-Instanzen abstürzten oder ohne echte Kombinationen liefen:

| # | Konkreter Fehler auf `shadow-control` | Exakter Datei- & Zeilenbeleg | Konkreter Technischer Fix (Phase 1B & Phase 2) |
| :-: | :--- | :--- | :--- |
| **1** | **Sofort-Crash von 6 Movy-Zielen beim Start (`--graphql <URL>`)** | `/mnt/disks/shadow-data/movy_runs/{sui_x_oracle,navi_prime_defensive_audit,integer_mate,suilend_defensive_audit,token,test_coin}.log`: `error: unexpected argument 'https://graphql.mainnet.sui.io/graphql' found` | In `Movy v0.0.4` ist `--graphql` ein reines **Boolean-Flag ohne URL-Argument** (oder entfällt komplett bei lokalem `PARALLAX` Tonic gRPC `-r http://127.0.0.1:9002` / `:9005`). Alle Launcher-Skripte (`shadow_movy_l0_l9_engine.py`, `scripts/`) übergeben ausschließlich `-r http://127.0.0.1:9002` bzw. `:9005` ohne GraphQL-URL + Pre-Flight CLI-Check. |
| **2** | **`"force_removal": true` in 9 Live-`args.json` löscht Snapshots!** | `/mnt/disks/shadow-data/movy_runs/{cetus_clmm,movy_cetus_clmm_live,movy_deepbook_live,movy_navi_prime_live,movy_scallop_protocol_live,movy_suilend_live,movy_triplet1_cetus_navi_deepbook_live,movy_triplet2_scallop_suilend_xoracle_live,movy_x_oracle_live}/args.json` enthalten `"force_removal": true`! | In `crates/movy/src/sui/fuzz.rs:79-91` ruft `force_removal: true` (`-f`) sofort `std::fs::remove_dir_all` auf dem Output-Ordner auf und zerstört `env.bin` / `fuzz_meta.json`! Alle `args.json` werden zwingend auf `"force_removal": false` gepatcht; `fuzz.rs` erhält zusätzlich einen Schutz-Guard, der niemals `env.bin` oder `fuzz_meta.json` löscht. |
| **3** | **14 verkleinerte Stub-`env.bin`-Dateien (`254 KB`–`742 KB`) statt echter Mainnet-Snapshots** | Watchdog meldet `14` Stub-`env.bin`-Warnungen (`navi_prime/env.bin` `254 KB`, `x_oracle/env.bin` `266 KB`, `scallop_protocol/env.bin` `363 KB` etc.). | Echte Mainnet-Snapshots aus `C:\Users\User\Desktop\shadow_scp_ro\checkpoint_full\env_snapshots\{cetus_clmm (183,37 MB / 648,64 MB), deepbook (7,27 MB / 40,58 MB), navi_prime (0,73 MB / 26,98 MB), suilend (0,70 MB / 17,46 MB), x_oracle (0,34 MB / 14,38 MB)}` + `/mnt/disks/shadow-data/movy_runs/*/output_latest/` wiederherstellen und `scallop_protocol`/`triplet1`/`triplet2` gegen `PARALLAX :9002/:9005` (Tonic gRPC) echt hydrieren. |
| **4** | **`FlashWrapper` in `sui_fuzz.rs:202-240` komplett auskommentiert** | `/mnt/disks/shadow-data/upstream_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs:202-240`: `// if let Some(flash) = &self.flash { ... }` | Block in `sui_fuzz.rs:202-240` aktivieren, `executor.enable_oracles()` nach der Initialisierungs-Evaluierung sicherstellen und `/usr/local/bin/movy` mit `source ~/.cargo/env && cargo build --release` neu kompilieren. |
| **5** | **`InfiniteLoopOracle` Stdlib `0x3` Filter & `FunctionIdent` Normalisierung** | `/mnt/disks/shadow-data/upstream_frameworks/movy/crates/movy-fuzz/src/oracles/sui/infinite_loop.rs:31-75` (`FunctionIdent(pub MoveModuleId, pub String)` in `movy-types/src/input.rs:30`) | In `infinite_loop.rs` zusätzlich `0x0000...0003::` (`sui_system`), `::table::`, `::bag::`, `::object_bag::`, `::object_table::` filtern und `open_frame` / `before_instruction` über denselben kanonischen `func.to_string()` (`0xAddr::module::func`) Schlüssel hashen. |
| **6** | **Hängender `movy sui test -r http://127.0.0.1:9000` (`PID 312188`, `0.0 %` CPU seit `34:49` Min.)** | `ps aux`: `movy sui test -r http://127.0.0.1:9000 -l /mnt/disks/shadow-data/move_targets/deepbook --only-init` | Port `:9000` ist der alte HTTP-Shim statt der echten `PARALLAX` Tonic HTTP/2 gRPC Ports **`:9002` (CP `339738000`)** und **`:9005` (CP `341905794`)**! Hängenden `:9000`-Prozess beenden und alle `--rpc`/`-r`-Aufrufe strikt auf `http://127.0.0.1:9002` bzw. `http://127.0.0.1:9005` (Tonic gRPC) richten. |
| **7** | **Fehlende 4-Step Pyth Hermes Pull-Oracle PTB Prefix-Seeds im Fuzzer-Input** | `x_oracle` und `suilend`/`navi_prime` brechen bei Preis-Checks mit `StalePrice` ab, wenn `wormhole::parse_and_verify -> pyth::create_price_infos_hot_potato -> pyth::update_single_price_feed -> pyth::destroy` fehlt. | Vor jedem `movy sui fuzz` / `movy sui replay-seed --trace` injiziert `movy_adapter_sequence::build_pyth_pull_oracle_ptb_prefix` + `property_spec::compile_pyth_pull_ptb_prefix` deterministische 4-Step-Pyth-Seeds in `corpus/` und `queue/`. |

---

### § 22.3 Reine Tonic HTTP/2 gRPC-Architektur (`tonic` + `prost` auf `:9002` / `:9005` — 0 % HTTP/1.1 JSON-RPC)

Wie in `task-2093` auf `shadow-control` live bewiesen, laufen beide `PARALLAX`-Instanzen (`sui-fork-real`, `PID 846` auf `:9002` CP `339738000` und `PID 847` auf `:9005` CP `341905794`) als **reine Tonic HTTP/2 gRPC-Server** (`HTTP/1.1 POST` liefert leer; `HTTP/2 prior-knowledge` auf `/` liefert den erwarteten Tonic-Status `404` für fehlenden gRPC-Service-Pfad).

#### Explizite Code-Änderungen in `rust_controller/` (`Phase 3`):
1. **[MODIFY] [`rust_controller/Cargo.toml`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/Cargo.toml):**
   - Aufnahme von `tonic = "0.12"` und `prost = "0.13"` (sowie `prost-types = "0.13"` / `tokio-stream = "0.1"`), exakt passend zur Tonic HTTP/2-gRPC-Architektur von `movy-sui` und `sui-fork-real`.
2. **[MODIFY] [`rust_controller/src/vm_execution_bridge.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs#L794-L864) & [`rust_controller/src/parallax_fork.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs):**
   - **Vollständige Entfernung** des 150-ms-`TcpStream::connect_timeout`-Mocks in `simulate_transaction_grpc` (Zeilen 794–835) und `subscribe_checkpoints_grpc_stream` (Zeilen 840–864), der bisher hartcodierte `gas_computation_cost: 150_000` und synthetische `0xchk_...`-Events zurückgab!
   - **Ersatz durch echtes `tonic::transport::Channel` + `tonic::client::Grpc` HTTP/2 gRPC Framing** gegen `/sui.rpc.v2beta2.LiveDataService/SimulateTransaction` bzw. `/sui.rpc.v2beta2.SubscriptionService/SubscribeCheckpoints` auf `http://127.0.0.1:9002` (CP `339738000`) und `http://127.0.0.1:9005` (CP `341905794`) sowie direkten `movy sui replay-seed --trace`-Durchstich.

---

### § 22.4 Adaptiver 5-Speicher-Ring × `sui_audit_workflow` (Python) $\leftrightarrow$ `shadow-rust-controller` (Rust) über den `4.060` $\to$ `796` $\times$ `373.740` Raum (0 % Hartcodierte Invarianten)

```mermaid
flowchart TD
    subgraph Ring["1. Kognitiver 5-Speicher-Ring (Daten- & Kombinatorik-Wahrheit)"]
        BQ["BigQuery shadow-511912.shadow_asi_arch<br/>109 Tabellen / 891.732 Zeilen<br/>• function_defect_eval_space: 373.740 (12.458 Fn × 30 Defekte)<br/>• combinatorics_4060_full: 4.060 3D-Tripel<br/>• defect_triples_pareto_796: 796 Pareto-Tripel<br/>• combinatorics_485_multi_defect_catalog: 485 Combos"]
        NEO["Dual Neo4j L3 Graph<br/>• Ubuntu PC (192.168.178.41:7687): 82 DomainPatterns (DOM-001..082), 489 Combos<br/>• Cloud-VM (127.0.0.1:7687): 1.824 MoveFunctions, 3.184 CALLS, 542 VerifiedFindings"]
        KUZU["Embedded Kùzu CSR L2 (shadow-control)<br/>• 21,26 ms für 4-Hop über 13.537.412 Pfade<br/>• 8 Skry Datalog Kanten + 9 semantische Protokollkanten"]
        MEM["Cognee ECL & Sophia III SQLite + 12 JSONs<br/>• asi_arch_memory.db: 6.000 Episoden, 6.471 Events, 3.185 Findings<br/>• data/knowledge_stores/verifikationswissen/: 12 Invarianten-JSONs"]
        SPAN["Cloud Spanner shadow-spanner-free<br/>• ShadowUnifiedGraph (1.670 Nodes, 1.999 Edges)<br/>• ShadowDocsKnowledgeGraph"]
    end

    subgraph PyPlane["2. Python Wissens-, Graph- & Theorem-Steuerung (src/sui_audit_workflow/ + edge_memory/)"]
        MCP["mcp_server.py (12 FastMCP Tools)<br/>memory_graph.py (1.281 LOC Cypher/Kùzu/Sophia)<br/>z3_formal_prover.py (988 LOC 12 Z3-Theoreme)<br/>combinatorics_engine.py & cartography_and_4maps.py<br/>sync_unified_multi_graph.py (Echte BQ/Corpus-Ingestion statt Modulo!)"]
    end

    subgraph RustPlane["3. Rust High-Performance Execution & Bandit Engine (rust_controller/ + crates_movy_adapted/)"]
        SPACE["search_space_4d.rs & storage_router.rs<br/>• Dynamischer Lader für 796 Tripel × 373.740 Raum × 82+ DOM × 12 JSONs<br/>• ConcreteExecutionSeed4D (Package, CP, env.bin, fuzz_meta.json, Seed, Pyth 4-Step PTB)"]
        MMODE["scheduler_mmode.rs & scheduler.rs<br/>• 4D/5D/10D MapElitesArchive + 9-State MarkovCampaignMachine (S0..S8)<br/>• Discounted UCB1 (γ=0.95, Penalty ∈ [-0.40, -0.15], 15% Exploration)"]
        SPEC["property_spec.rs (7-Artefakt-Compiler — 0% Hardcoding!)<br/>Kompiliert jede Graph/Memory-Hypothese dynamisch in:<br/>1. Concolic Oracle | 2. Movy Autonomous Oracle | 3. Movy CLI Matrix<br/>4. QF_BV256 SMT2 | 5. sui-prover MSL | 6. Certora cvlm | 7. Move Test & Tonic gRPC"]
    end

    subgraph Exec["4. 8 Orthogonale Frameworks auf shadow-control (12 vCPU / 94 GiB RAM / /dev/shm)"]
        FW["1. Movy v0.0.4 Sovereign Core (FlashWrapper + Pyth 4-Step + TreeTracer)<br/>2. Dual-Solver cvc5 1.4.2 + Z3 4.11.2 QF_BV256 Racer<br/>3. Asymptotic sui-prover v1.5.3 + Boogie v3.5.8 (Auto MSL Injector)<br/>4. Certora cvlm | 5. Revela CFG Decompiler | 6. MoveScanner (CAP-01..TIME-12)<br/>7. Skry Datalog (8 Kanten) + tree-sitter-move AST | 8. PARALLAX Tonic gRPC :9002/:9005"]
    end

    Ring --> PyPlane
    PyPlane <-->|"Zero-Copy /dev/shm/shadow_ipc & SQLite/Kùzu/JSONL"| SPACE
    SPACE --> MMODE --> SPEC --> FW
    FW -->|"Gate A → Gate B (≥93,46%) → Gate D → Gate C (>$100)<br/>Reverse-ETL + ΔUCB1 Feedback"| Ring
```

#### Konkrete Code-Änderungen für den adaptiven 5-Speicher-Ring (`Phase 3` & `Phase 4`):
1. **[MODIFY] [`rust_controller/src/main.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L345-L510):**
   - **Vollständige Entfernung** der hartcodierten Einzel-Invariante `PropertySpec::new("PROP_CETUS_CHECKED_SHLW_001", ..., "post_val >= pre_val")` (Zeilen 348–352)!
   - Stattdessen lädt `main.rs` über `storage_router.rs` + `generated_invariants.rs` + `search_space_4d.rs` **dynamisch die vom 5-Speicher-Ring (`BigQuery` / `Kùzu` / `Neo4j` / `Sophia III` / `12 Verifikationswissen-JSONs` / `sui_audit_workflow`) priorisierten Hypothesen & `ConcreteExecutionSeed4D`-Seeds** aus dem `373.740`-Evaluationsraum (`data/corpus/function_defect_eval_space_373740.jsonl.gz`) und den `796` Pareto-Tripeln (`combinatorics_4060_full_space.json`).
   - Für jede gezogene Mission instanziiert `scheduler_mmode::{MapElitesArchive, MarkovCampaignMachine, DirichletMarkovPolicy}` gemeinsam mit `DiscountedUcb1Bandit` den nächsten Zustand ($S_0 \to \dots \to S_8$), übersetzt die aus dem Graph/Memory geladene `PropertySpec` via `compile_all()` / `compile_typed()` in alle 7 Verifikationsartefakte + 4-Stufen-Pyth-PTB-Präfix und führt den gewählten `ToolArm` **real** über `VmExecutionBridge` aus (`MovyFuzz`, `MovyConcolic` + `TreeTracer`, `SuiProverCli` mit temporärer MSL-Injektion, `CertoraCvlm`, `Z3`/`cvc5` Racer, `RevelaDecompile`, `MoveScanner`, `SkryDatalog`, `SkryTreeSitter`, `ParallaxFork` Tonic gRPC).
2. **[MODIFY] [`rust_controller/src/generated_invariants.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs) & [`rust_controller/tests/v11_dataflow_domain_openclaw.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/tests/v11_dataflow_domain_openclaw.rs#L78-L84):**
   - Aufhebung des `assert_eq!(patterns.len(), 75)`-Caps (`assert!(patterns.len() >= 75)`).
   - Datengetriebener Invarianten-Evaluator, der neben `DOM-001..075` auch `DOM-076..082+` (aus Ubuntu-PC Neo4j), die **12 geretteten Verifikationswissen-JSONs** (`data/knowledge_stores/verifikationswissen/*.json`) und beliebige aus `sui_audit_workflow` (`z3_formal_prover.py` / `memory_graph.py`) generierte Prädikate dynamisch auswertet.
3. **[MODIFY] [`edge_memory/sync_unified_multi_graph.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L225-L395):**
   - **Entfernung der synthetischen Modulo-Schleifen** in `build_485_multi_defect_combinations()` und `build_796_missions()` sowie Entfernung von `DETACH DELETE` (Zeile 915)!
   - Direkte Ingestion der echten Datenbestände: `combinatorics_4060_full_space.json` (`4.060` Tripel $\to$ `796` echte Pareto-Tripel), `function_defect_eval_space_373740.jsonl.gz` (`373.740` Funktions-Defekt-Punkte), `domain_exploit_and_spec_nodes.json`, `domain_group1_move_findings.json`, `asi_arch_memory.db` (`3.185` `verified_findings_v4`), `12` Verifikationswissen-JSONs sowie bidirektionaler `MERGE`-Sync zwischen Ubuntu-PC Neo4j (`192.168.178.41:7687`, `82` `DomainPatternNode`s, `489` Combos) und Cloud-VM Neo4j (`127.0.0.1:7687`, `542` `VerifiedFinding`s, `1.824` `MoveFunction`s), Kùzu L2 und Cloud Spanner (`ShadowUnifiedGraph` & `ShadowDocsKnowledgeGraph`).

---

### § 22.5 Nahtloser Ausführungs-Fahrplan nach Plan-Freigabe (ohne Verlust bisheriger Schritte)

- **Bereits 100 % abgeschlossen & verifiziert (wird NICHT wiederholt):**
  - **Phase 0 Track A (`cc7a03bb`):** Alle 16 Docs (`06..15`, `70`) bereinigt (`0` unannotierte `shadow-9cd16`).
  - **Phase 0 Track B (`8c5e43ab`):** 6 Codex-JSONs importiert, 7 JSONs nach Codex gespiegelt, `123/123` + `50/50` JSONs valide, `78` Python-Unit-Tests grün.
  - **Phase 1A (`c2e303db`):** Jetson-Zombie-Daemon (`PID 684804`) gestoppt & deaktiviert; alle `15` Dateien aus `verifikationswissen/` (`12` Invarianten-JSONs) mit 3-Wege-SHA256-Match auf Windows und `shadow-control` gesichert ([`phase1-jetson-rescue-2026-11-15.json`](file:///c:/Users/User/Desktop/Shadow1/docs/reports/phase1-jetson-rescue-2026-11-15.json)).
  - **Phase 1B Teil 1 (`task-2171` & `task-2177` auf `shadow-control`):**
    - `/dev/root` von **`95 %` auf `67 %` (`82 GB` frei)** entlastet (redundante `belobog_runs/**/target` gelöscht, Multi-GB Alt-Logs gekürzt).
    - `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` von **`1,10 GB` (`1.103.626.240` B) auf `30,83 MB` (`32.325.632` B)** verlustfrei kompaktiert (`13.537.412` 4-Hop-Pfade vor und nach Rebuild; 4-Hop-Latenz von `34,45 ms` auf **`27,34 ms`** gesenkt).
    - In allen `24` `args.json` unter `/mnt/disks/shadow-data/movy_runs/` `"force_removal": false` gesetzt; hängender `:9000`-Prozess (`PID 312188`) beendet.

---

## Kapitel 23: `v11.5` — Vereinigung der 3 Kùzu-Datenbanken (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`), `W1..W10` CFG/AST/CPG × 8 Skry-Datalog-Kanten, Cognee ECL $\leftrightarrow$ UCB1-Bandit-Arme, BigQuery 96/109-Objekt-Matrix + 6 Graph-TVFs & `_SHADOW_VAULT_ARCHIVE_20261107` Crate-Restaurierung

### § 23.1 Forensische Aufklärung: Warum es 3 getrennte Kùzu-Datenbanken gab & wofür Kùzu CFG/AST/CPG + Cognee + Neo4j + BigQuery zusammenwirken

Die vollständige Auswertung der großen Medien-Dokumente ([`media_1794179487541_481f337a.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794179487541_481f337a.md) `252,6 KB`, [`media_1794177765992_79868d37.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177765992_79868d37.md) `101,7 KB`, [`media_1794177668850_84d318a4.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177668850_84d318a4.md) `61,3 KB`, [`media_1794177700454_1cc98fb7.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177700454_1cc98fb7.md) `29,7 KB`) und [`edge_memory/kuzu_cpg_engine.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py) (`1.287` Zeilen) deckt auf, warum Kùzu auf `shadow-control` zuvor in drei getrennten Verzeichnissen lag und warum `MoveModuleNode: 0` in `Shadow1/data/memory/kuzu_db` auftrat:

| Kùzu-Pfad | Größe | Bisheriger Writer | Bisheriger Inhalt | Vereinigung in `v11.5` |
| :--- | :--- | :--- | :--- | :--- |
| **`/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db`** (bzw. lokal `data/memory/kuzu_db`) | `30,83 MB` (kompaktiert aus `1,10 GB` WAL-Bloat) | `edge_memory/sync_unified_multi_graph.py` | `MovyFunctionNode` (`769`), `MovyModuleNode` (`111`), `MovyStructNode` (`224`), `MovyCallsEdge` (`1.764`), `MissionTripletNode` (`796`), `MultiDefectComboNode` (`485`), `DomainPatternNode` (`68`), `CogneeFeedbackNode` (`21`), `DualGraphNode` (`200`), aber **`MoveFunctionNode: 0`** und **0 Skry-Datalog-Kanten**! | **Kanonische primäre L2-Kùzu-DB:** `sync_unified_multi_graph.py` ruft ab sofort `KuzuCpgEngine(db_path=...).ingest_movy_repo_graph(...)` auf, sodass `FunctionNode`, `ContractNode`, `StructNode`, `SharedObjectNode` und alle **8 deterministischen Skry-Datalog-Kanten (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`) + `W1..W10`-Pfade** direkt in der primären `kuzu_db` liegen! |
| **`/mnt/disks/shadow-data/movy_engine/kuzu_l2_db`** (auf `shadow-control`) | `42,0 MB` | `shadow_movy_l0_l9_engine.py` / `scripts/export_and_sync_movy_graphs.py` | Movy `export-repo-info` SQLite (`contract`, `function`, `function_call`, `move_struct`) + `W1..W10` Gewichtungen (`/dev/shm/shadow_ipc/kuzu_l2_summary.json`). | Alle `ContractNode`-, `FunctionNode`-, `StructNode`- und `CALLS`-Daten aus `movy_engine/kuzu_l2_db` und `shadow_unified_graph.sqlite3` werden in die primäre `Shadow1/data/memory/kuzu_db` zusammengeführt; `export_and_sync_movy_graphs.py` synchronisiert beide Pfade konsistent. |
| **`c:/Users/User/Desktop/Shadow1/data/memory/kuzu_cpg.db`** (lokal) | `14,50 MB` | `edge_memory/kuzu_cpg_engine.py` Default-Pfad | `DefectClassNode` (`30`), `ProtocolNode` (`14`), `MissionTripletNode` (`796`), `FunctionNode`, `SharedObjectNode`, 8 Skry-Kanten (`WRITES_SHARED`..`WRAPS_OBJECT`). | `kuzu_cpg_engine.py` und `sync_unified_multi_graph.py` halten `data/memory/kuzu_db` und `data/memory/kuzu_cpg.db` über dasselbe vereinigte Schema synchron. |

#### Die exakte Funktion jeder Schicht im Kognitions- & Bandit-Regelkreis:
1. **Kùzu Embedded CPG Engine (`L2` — `edge_memory/kuzu_cpg_engine.py`, `450 MB` Buffer Pool, CSR $180{,}5\times$ Multi-Hop):**
   - Speichert den **Code Property Graph (AST + Stackless CFG + Call-Graph + Type-Graph)** aus `tree-sitter-move`, `Revela`, `MoveScanner`, `Skry` Datalog (`45` Regeln) und `movy analysis export-repo-info / call-graph / type-graph`.
   - Berechnet über die **8 deterministischen Skry-Datalog-Kanten** (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`) in `< 5 ms` die **10 strukturellen Verwundbarkeitspfade `W1..W10`**:
     - *Pool-Abflusspfade (`W1..W5`):* `W1` (`WRITES_SHARED` ohne `CHECKS_SENDER`/`TAKES_CAP`), `W2` (`UPGRADED_FROM` ohne `GUARDS` Versionsprüfung), `W3` (kumulierte Divisions-Truncation), `W4` (`READS_FEED` Staleness $>$ Keeper-Intervall $\tau$), `W5` (First-Depositor Share-Inflation ohne Virtual-Shares-Offset).
     - *Wallet-/Objekt-Abflusspfade (`W6..W10`):* `W6` (`TAKES_CAP` mit `store` in Shared Object), `W7` (Sponsored-Tx Gas-Drainage), `W8` (`Balance<T>`/`Coin<T>` Typverwechslung), `W9` (ungepräfixte Dynamic-Field-Schlüsselkollision), `W10` (`WRAPS_OBJECT` ohne Herkunftsprüfung).
   - Filtert den kombinatorischen 3D-Raum $\binom{30}{3} = 4.060$ um **$80{,}39\,\%$** auf **`796` erreichbare CPG-Missionen** (`Tier 1 = 96` Same-Channel, `Tier 2 = 300` Kausalketten `Producer × Propagator × Monetizer`, `Tier 3 = 400` Cross-Protocol-Brücken) und exportiert diese per Zero-Copy Apache Arrow (`get_as_arrow()` in `15,74 ms`) an den Rust-Controller.
2. **Cognee ECL (`edge_memory/cognee_ecl_feedback.py`) + Sophia III (`edge_memory/sophia_episodic_memory.py`, `asi_arch_memory.db`):**
   - Klassifiziert jede Fehl-Episode und jeden abgelehnten Kandidaten deterministisch (`ADMIN_PAUSE_CAP_FP`, `ORACLE_CONFIDENCE_LAG_FP`, `MISSING_HARNESS_HELPER`, `OVERCONSTRAINED_SPEC`, `RULE8_BALANCE_JOIN_LINT`, `RULE9_STATIC_CATALOG`).
   - Schreibt `:CogneeFeedbackNode` und aktualisiert in Kùzu (`MultiDefectComboNode.ucb1_bandit_score`) und SQLite (`cognee_fp_penalties`) die **Discounted UCB1 Strafen $\Delta \text{UCB1} \in [-0.40, -0.15]$ mit exponentiellem Decay $\gamma = 0{,}95$**.
   - **Direkte Steuerung der 8 UCB1-Bandit-Arme (`rust_controller/src/scheduler.rs` & `scheduler_mmode.rs`):**
     $$\text{Score}_t(a) = \hat{\mu}_t^{(\gamma)}(a) + c \cdot \sqrt{\frac{\ln N_t(\gamma)}{n_t^{(\gamma)}(a)}} + \Delta \text{UCB1}_{\text{Cognee}}(a, \text{combo})$$
     über `generate_self_sorting_cypher_feedback_query()` in `kuzu_cpg_engine.py:1101-1108` (`ORDER BY m.ucb1_bandit_score DESC, m.bounty_quality_score DESC`)!
3. **Neo4j Master-Graph (`L3` — `:7687` auf `shadow-control` & `192.168.178.41:7687` auf Ubuntu PC):**
   - Vereint den **Code-Intelligence-Graph der VM** (`1.824` `MoveFunction`s, `1.223` `MovyFunction`s, `3.184` `CALLS`, `542` `VerifiedFinding`s) mit dem **Governance- & Domänen-Seed-Master des Ubuntu PC** (`82` `DomainPatternNode`s `DOM-001..082`, `489` `MultiDefectComboNode`s inkl. `COMBO-JOB-TRUE-041..044`) und berechnet die Leontief-Kontagionsmatrix $\mathbf{L} = (\mathbf{I} - \mathbf{A})^{-1}$ für Multi-Protokoll-Kaskaden (`441,98x` 5-Hop-Amplifikation).
4. **BigQuery (`shadow-511912.shadow_asi_arch` — `96` Kern- / `109` Gesamtobjekte, `891.732` Zeilen + `sui_security_graph` `9.704` Zeilen) & 6 Graph-TVFs:**
   - Hält die Makro-Wissensbasis: `autonomous_bqai_discovery_findings` (`405.312` Zeilen), `function_defect_eval_space` (`373.740` Zeilen = `12.458 × 30`), `verified_invariants` (`21.086`), `canonical_function_nodes` (`12.447`), `dual_graph_edges` (`5.009`), `full_sui_move_security_corpus` (`5.004`), `dual_graph_nodes` (`4.749`), `ray_prover_results` (`4.344`), `combinatorics_4060_full_space` (`4.060`), `verified_findings_v4_catalog` (`1.863`), `triplet_4d_missions` (`796`), `combinatorics_485_multi_defect_catalog` (`485`), `map1_program_nodes` (`299`), `domain_exploit_and_spec_nodes` (`75+` mit 768-dim `text-embedding-005`), die 2 kompilierten ISO-GQL-Graphen (`shadow_nonlinear_4map_graph`, `canonical_12node_context_graph`) und alle **6 BigQuery Graph TVFs**:
     1. `tvf_detect_cyclic_exploit_chains`
     2. `tvf_multi_hop_flash_loan_paths`
     3. `tvf_shared_object_contention_ranking`
     4. `tvf_shortest_path_to_capability`
     5. `tvf_derive_cross_protocol_4d_missions`
     6. `tvf_hybrid_vector_and_graph_search`

---

### § 23.2 Chirurgische Crate-Restaurierung aus `_SHADOW_VAULT_ARCHIVE_20261107` (`07.11.2026` vs. `30.10.2026` Revert)

Der forensische Byte-Vergleich zwischen `C:\Users\User\Desktop\_SHADOW_VAULT_ARCHIVE_20261107\Shadow1_FULL_CURRENT_BACKUP_20261107\crates\` (`07.11.2026`) und `C:\Users\User\Desktop\Shadow1\crates\` beweist exakt, welche Crates beim `30.10.`-Revert auf Stubs geschrumpft waren und welche Crates in `Shadow1` inzwischen **neuer und größer** sind:

| Crate-Datei in `Shadow1/crates/` | Vault `07.11.2026` Bytes | Aktuell `Shadow1` Bytes | Verbindliche Aktion in `Phase 3` (`1a72be21`) |
| :--- | :---: | :---: | :--- |
| `crates/replay/src/lib.rs` | **`8.732 B`** | `733 B` (Stub) | **RESTORE aus Vault `07.11.2026`** (vollständige deterministische Replay- & Checkpoint-Verifikationslogik, Zero-Belobog). |
| `crates/search-planner/src/lib.rs` | **`3.047 B`** | `538 B` (Stub) | **RESTORE aus Vault `07.11.2026`** (vollständige 3-Tier Search-Gating- & Hypothesen-Planungslogik). |
| `crates/scheduler/src/lib.rs` | **`2.055 B`** | `846 B` (Stub) | **RESTORE aus Vault `07.11.2026`** (vollständige UCB1/Budget-Scheduler-Strukturen). |
| `crates/evidence-store/src/lib.rs` | **`1.499 B`** | `669 B` (Stub) | **RESTORE aus Vault `07.11.2026`** (vollständige SHA256/Blake3-Evidenz- & Artefakt-Persistenz). |
| `crates/graph-store/src/lib.rs` | **`1.025 B`** | `537 B` (Stub) | **RESTORE aus Vault `07.11.2026`** (vollständige Dual-Graph-Store-Schnittstelle). |
| `crates/campaign-controller/src/verified_jobs.rs` | **`13.327 B`** | `6.903 B` | **ADDITIVER MERGE** der im Vault vorhandenen Sovereign-Cascade-Hilfsfunktionen unter Erhalt der aktuellen v11-Prüfungen. |
| `crates/domain/src/lib.rs` | `1.051 B` | **`14.770 B`** (Neuer!) | **NIEMALS mit Vault überschreiben!** Aktuelle Datei behalten und dynamische Muster-Skalierung (`>= 82` Muster) ergänzen. |
| `crates/model-router/src/lib.rs` | `574 B` | **`11.395 B`** (Neuer!) | **NIEMALS mit Vault überschreiben!** Aktuelle Datei behalten. |
| `crates/property-backends/src/compiler.rs` | `8.258 B` | **`39.839 B`** (Neuer!) | **NIEMALS mit Vault überschreiben!** Aktuelle 7-Artefakt-Compiler-Datei behalten. |
| `crates/validators/src/anti_fp_gate.rs` | `16.793 B` | **`23.948 B`** (Neuer!) | **NIEMALS mit Vault überschreiben!** Aktuelles 9-Regel Anti-FP Gate behalten. |

---

### § 23.3 Aktueller Live-Ausführungsstatus der Phasen 1B, 2, 3, 4 & 5

1. **Phase 1B Abschluss + Phase 2 auf `shadow-control` (Direkte SSH-Ausführung):**
   - Entfernung von `--graphql https://graphql.mainnet.sui.io/graphql` und `127.0.0.1:9000` aus `shadow_movy_l0_l9_engine.py` und allen VM-Launchern.
   - Vereinigung von `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` (`42 MB`) und `shadow_unified_graph.sqlite3` in die kompaktierte `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` (`30,83 MB`) inklusive aller 8 Skry-Datalog-Kanten (`WRITES_SHARED`..`WRAPS_OBJECT`) und `W1..W10`-Abfragen.
   - Bereitstellung von `/dev/shm/shadow_ipc/ops_watchdog.prom` auf `:9101` und Update von `/etc/google-cloud-ops-agent/config.yaml`.
   - Patch & Release-Build von `/usr/local/bin/movy` (`FlashWrapper` in `sui_fuzz.rs:202-240` + `infinite_loop.rs` `0x1`/`0x2`/`0x3` Stdlib-Filter + 3-Part-Key).
2. **Phase 3 (`1a72be21` — Aktiv laufend):**
   - `tonic` HTTP/2 gRPC in `rust_controller/src/vm_execution_bridge.rs` & `parallax_fork.rs`, dynamischer 5-Speicher-Ring-Invarianten-Lader in `main.rs` & `generated_invariants.rs`, Restaurierung der 5 Vault-Crates (`replay`, `search-planner`, `scheduler`, `evidence-store`, `graph-store`), Vollverdrahtung aller 8 UCB1-Bandit-Arme + `scheduler_mmode`.
3. **Phase 4A (`474fb096` — Aktiv laufend):**
   - Entfernung der Modulo-Schleifen und `DETACH DELETE` in `edge_memory/sync_unified_multi_graph.py`, Erweiterung von `advanced_domain_catalog.json` auf `>= 82` Muster (`DOM-001..082` + 12 Jetson-Invarianten-JSONs), Einbindung von `KuzuCpgEngine.ingest_movy_repo_graph` (8 Skry-Kanten + `W1..W10` + `CogneeFeedbackNode`).
4. **Phase 5 (Auf `shadow-control` direkt nach Abschluss von Phase 2/3/4):**
   - Sync der aktualisierten Rust- und Python-Module nach `shadow-control`, `cargo test --locked --workspace` (`0 failed`), `pytest` (`0 failed`), Start des 12-vCPU / 94-GiB-RAM Schwarms mit allen 8 UCB1-Bandit-Armen gegen `PARALLAX :9002/:9005` und End-to-End PoC-Validierung (`Gate A -> B -> D -> C`).

---

## 24. Verifizierte Live-Ausführung Plan v11.6 auf `shadow-control` (15.11.2026)

1. **Lokale Unifikation (Step 1):**
   - `src/sui_audit_workflow/`: `26` Python-Dateien per `py_compile` fehlerfrei (`OK`), `unittest` `Ran 11 tests OK`.
   - Lokale `rust_controller`-Suite: **`130 passed; 0 failed`**.
2. **Cloud-VM Rust-Workspace & Release-Build (Step 2 — `STEP2_SUCCESS`):**
   - Auf `shadow-control` (`shadow-511912`, `europe-west3-a`, NAT `34.40.1.53`, `RUNNING`): `crates_movy_adapted` **`22/22`**, Root-Workspace **`53/53`**, `rust_controller` **`133/133`** $\implies$ **`208/208` VM-Rust-Tests grün (`0 failed`)**.
   - Release-Binary `/mnt/disks/shadow-data/bin/shadow-rust-controller` & `/usr/local/bin/shadow-rust-controller` installiert (SHA256 `c3020e9fac7ab0ec2294397bee8bdc9ea6cce52398b8757274ea24a2984ffe28`).
3. **Graphen, Speicher-Ring & Python-Tests auf VM (Step 3 — `STEP3_SUCCESS`):**
   - `sync_unified_multi_graph.py`: `dual_graph_nodes: 174`, `dual_graph_edges: 99`, `domain_patterns: 94`, `propertyspec_templates: 20`, `calibration_pairs: 16`, `multi_defect_combinations: 489`, `missions_4d: 796`, `defect_classes: 30`; Neo4j `bolt://127.0.0.1:7687` `ONLINE_SYNCED`.
   - Kùzu-L2-Spiegel (`/dev/shm/shadow/kuzu_db/kuzu_l2_db`, `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db`, `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_cpg.db`): alle `5` Cypher-Benchmarks **`< 2 ms`** (`0.363`, `0.631`, `1.624`, `0.529`, `0.542 ms`); `check_kuzu_l2.py` (`FunctionNode: 2157`, `CALLS: 5236`, `WRITES_SHARED: 1019`, `MovyCallsEdge: 1764`, `MissionTripletNode: 1591`, `MultiDefectComboNode: 489`, `DomainPatternNode: 94`, `PropertySpecTemplateNode: 20`, `DefectClassNode: 30`).
   - Sophia III & Cognee ECL (`asi_arch_memory.db`): `6.000` `sophia_episodes`, `6.471` `cognee_telemetry_events`, `3.185` `verified_findings_v4`, `25` `cognee_fp_penalties` mit allen 8 Framework-Armen strikt innerhalb `[-0.40, -0.15]`. VM-`pytest`: **`25 passed, 2 warnings` (`43.98s`)**.
4. **Movy v0.0.4 Sovereign Core Patches, 8/8 Persistente Worker & Live-Audit (Step 4C — `STEP4_8_WORKERS_VERIFIED`):**
   - `9` Upstream-Movy-Dateien gepatcht (`fuzz.rs` Fast-Restore `> 64 KB` + `8 MB` `BufReader` für `649 MB` `fuzz_meta.json` & `184 MB` `env.bin`; `object_data.rs` inkl. `ty_args_map.get(idx)` Z. `224` & `ret_ty.subst` Z. `246`; `arg.rs`, `sequence.rs`, `sched.rs`, `sui_fuzz.rs`, `havoc.rs`, `utils.rs`, `infinite_loop.rs`).
   - `/usr/local/bin/movy` & `/mnt/disks/shadow-data/bin/movy` installiert (SHA256 `aedff4410dd42b7eae7f27632ce359f91758a719b0a03405f3443455afb6031c`).
   - Alle **`8/8` persistenten Movy-Worker** (`cetus_clmm`, `deepbook`, `navi_prime`, `x_oracle`, `scallop_protocol`, `suilend`, `triplet1_cetus_navi_deepbook`, `triplet2_scallop_suilend_xoracle`) laufen stabil ohne `-f` mit **`PANIC_MATCH_COUNT=0` (`ZERO_PANICS`)**; Prometheus `:9101/metrics` meldet `shadow_movy_active_processes 8`, `shadow_movy_treetracer_status 1`, `shadow_movy_oracles_active 7` und `status=1` je Target; alle 8 Kern-Systemd-Services `active` (`sui-rpc-shim` & `shadow-bridge-daemon` `inactive`); `shadow-rust-controller audit --mission-id MISSION-4D-001 --dry-run` Exit `0` (`dual_graph_confirmed_nodes: 10`, `dual_graph_contradicted_nodes: 6`, `filter_rejection_rate_pct: 37.5`).
   - Kanonischer Verifikationsbericht: [`docs/reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json`](docs/reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json).

---

## 25. Verifizierte Live-Ausführung Plan v11.7 — `/usr/local/bin/`-Unifikation, `5.164` Crash-Triage, PARALLAX-Replay & OpenClaw Cognitive Telemetry (15.11.2026)

1. **8-Framework `/usr/local/bin/`-Vereinheitlichung & Tooling-Fixes:**
   - Alle `15` CLI-Pfade unter `/usr/local/bin/` aktiv verifiziert (`movy`, `shadow-rust-controller`, `sui-prover`, `sui-prover-bin`, `boogie`, `z3`, `cvc5`, `revela`, `move-scanner`, `movescanner`, `sui-move-scanner`, `move-analyzer`, `skry`, `knowdit`, `cvlm`).
   - Einzelbelege: `cvlm verify` (`cetus_clmm`, `rc=0`, `56,1 ms`, `VERIFIED_SPECS`, `14` `.move`, `50` Asserts), `move-scanner` (`cetus_clmm` `68,6 ms`, `x_oracle` `65,8 ms`, `suilend` `58,7 ms` $\to$ nach `os.path.realpath()`-Symlink-Patch korrekt `gate_a_calibration_only: true`, `24` `Rule 8` gefiltert, `30` Findings), Dual-Solver `Z3 4.11.2` (`18,3–25,1 ms`) + `cvc5 1.4.2` (`11,3–14,3 ms`) auf `96.614` `.smt2`-Dateien (`5/5` `sat`/`sat`), `sui-prover 1.5.3` (`rc=0, 6,7 ms`), `revela` (`rc=0, 1,6 ms`), `knowdit` (`rc=0, 2,8 ms`). Im `skry`-Tree-Sitter-Pfad wurde `third-party/sui` auf den lokalen Sui-Grammar-Cache verlinkt (`--list-rules rc=0`, `45` Regeln; ohne `DEEPSEEK_API_KEY` deterministische Regelauswahl nötig).
2. **Crash-Forensik (`Gate A`), `replay-seed` & Pyth-Hermes-Befund:**
   - Triage aller **`5.164` Non-Dot Witness-JSONs (`4.993` eindeutige SHA256)** strikt getrennt von **`12.065` LibAFL-1-Byte-Lockfiles (`.NN.json`)** und `1.694` Queue-Seeds (`1.487,1 ms` Corpus-Injektion ohne `-f`): **`3.288` `PRODUCTION_MAINNET_DEFI`** (`cetus_clmm: 2.032`, `deepbook: 1.256`) vs. **`1.876` `CALIBRATION_HARNESS`** (`suilend: 1.008`, `triplet2_scallop_suilend_xoracle: 868` in `isolated_markets`/`oracle`).
   - `movy sui replay-seed --trace` auf `deepbook/1255.json` (`7,62 MB env.bin`, `42,55 MB fuzz_meta.json`): Exit `0` in `23.825,7 ms` (`MoveAbort` `pool::load_inner_mut` Abort `12`, Cmd `8`); `cetus_clmm/2031.json` (`192,29 MB env.bin`, `680,22 MB fuzz_meta.json`) überschritt `120 s`. PARALLAX `:9002` (`CP 339738000`) & `:9005` (`CP 341905794`) laufen aktiv; `hermes.pyth.network` lieferte `HTTP/2 401 unauthorized` (Offline-VAA-Präfix-Cache für 0-Crash-Oracles nötig).
3. **`8/8` Worker-Heartbeats, OpenClaw Gateway (`ws://127.0.0.1:18789`) & Regelbereinigung:**
   - Systemlast `10.08, 10.88, 10.26` (`12` vCPUs, `26.584/96.550 MiB` RAM + `18.573 MiB` Buff/Cache, `/dev/shm` `7,7/32 GB` mit vorgewärmtem `shadow_ram_cache`); `8/8` Worker leisten **`803,6 %` CPU**, **`2.565,9 MiB` RSS**, **`2.347.280` Executions**, **`1.227,47 exec/s`**, **`0` Panics**.
   - `openclaw-gateway.service` liefert nach `?immutable=1`- und Regex-Fix `verdict: "COGNITIVE_ACTIVE"`, `sophia_iii` (`6.000` Episoden, `6.471` Events, `3.185` Findings, `11` Tabellen), `active_movy_workers: 8`, `sui_fork_ports: [9002, 9005]`. `AGENTS.md` und `GEMINI.md` sind dedupliziert.
   - Kanonischer Prüfbericht: [`docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json`](docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json).

---

## 26. Verifizierte Live-Ausführung Plan v11.8 — Closed-Loop Episoden- & Neo4j-Wachstum, `10` Hydrierte Movy-Worker, `4`-Parallel SMT, `cetus_clmm_specs` Prover & `skry` Datalog-Facts (16.11.2026)

1. **Step 1 / 1B (Closed-Loop Rust-Kernel auf `shadow-control`):**
   - `rust_controller/src/{main.rs,storage_router.rs,vm_execution_bridge.rs}` aktualisiert (`write_verified_finding` ohne BigQuery-Early-Return, `record_daemon_iteration_memory_and_graph` für SQLite + Neo4j `:7474`, `node_visit_counts`-Rotationsfenster, `Knowdit` im `Skry`-Arm, erweiterte Sekundärverifikation, `build_skry_full_facts_args` mit `-r .../skry/rules` + Exit-Code-`1`-Normalisierung bei `Facts dumped to:`).
   - Auf `shadow-control` verifiziert: `cargo test` (`rust_controller`, `crates_movy_adapted`, Root `Cargo.toml`) `rc=0`, `cargo build --release` `rc=0` (`15,92s`), `shadow-rust-controller.service` aktiv mit `--poll-interval-secs 15`.
2. **Step 2 / 2C (Persistenter Orchestrator, `10` Hydrierte Movy-Worker, `4`-Parallel SMT & Smart-Contract-Frameworks):**
   - Systemd-Einheit `shadow-movy-orchestrator.service` (`10` aktive Units gesamt) gestartet; `/dev/shm/shadow/hydrated_master_snapshot/{env.bin,fuzz_meta.json}` (`192,29 MB` + `680,22 MB`) speist `w9_clmm_hydrated` (`1,27 GB` RSS, `98,3 %` CPU) und `w10_orderbook_hydrated` (`1,26 GB` RSS, `97,8 %` CPU) $\implies$ **`10` aktive Movy-Targets (`18` `movy sui fuzz` Prozesse, `ZERO -f`)**, VM Load **`19.73, 9.93, 4.76`**, RAM **`52.675 / 96.550 MB`**, `/dev/shm` **`29 / 32 GB` (`91 %`)**.
   - `real_dual_solver_smt_racer.py` (`ThreadPoolExecutor(max_workers=4)` + `os.scandir` über `96.616` `smt_queue`-Dateien): **`18.624` Gesamt-Races**, **`13.968` SAT-Witnesses** (`9.458` `cvc5` vs. `9.166` `Z3`).
   - Frameworks live verifiziert: `skry` (`SKRY_NO_LLM=1` + `/dev/shm/skry_llm_cache` + CWD-Guard $\to$ `15` Cetus `.facts.md` + `capgraph.mmd` in `1.331,1 ms`, `22` DeepBook `.facts.md` + `capgraph.mmd` in `40.940,8 ms`), `sui-prover` (EXDEV `TMPDIR`-Fix + CWD-Fallback $\to$ neues Paket `cetus_clmm_specs` [`16.544,6 ms`: `add_check_sound_spec` ✅, `div_round_monotonic_spec` ✅, `checked_shlw_spec` ❌ Counterexample] & `navi_prime_mock_specs` [`23.549,8 ms`]), `knowdit` (`rc=0`, `579,8 ms`, `6` Slices), `move-scanner` (`rc=0`, `110,4 ms`, `209` Findings, `36` Rule-8-FPs gefiltert), `cvlm` (`rc=0`).
   - Live-Wachstum bestätigt: SQLite `sophia_episodes` **`6.000` $\to$ `6.798`**, `cognee_telemetry_events` **`6.471` $\to$ `7.992`**, `verified_findings_v4` **`3.185` $\to$ `3.206`**; Neo4j **`9.236` Knoten / `10.985` Kanten** (`796` `MissionTripletNode` visited, `793` `ExecutionTargetNode` visited über alle `8` Arme).
3. **Kanonischer Nachweisbericht:** [`docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json`](docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json).

---

## 27. Verifizierte Live-Ausführung Plan v11.9 — Vault `32..69b` Wiederherstellung, `/dev/shm`-Leak-Fix (`7 %`), `4` RO Recovery Disks, `9`-Arm-Rust-Kernel & Live `shadow-control` Nachweis (16.11.2026)

1. **Vault `32..69b` & Skript-/Hook-Wiederherstellung:**
   - `31` Vault-Dokumente `32..69b` aus `_SHADOW_VAULT_ARCHIVE_20261107` lokal nach `docs/` übernommen (`docs/` `30..79`: **`34`** Dateien; `60` ist `60_SELECTIVE_RECOVERY_MANIFEST.csv`, `66` im Vault nicht vorhanden, `69` als zwei kanonische Dateien vorhanden; `ALL_56_VERIFIED_FINDINGS.json` weiterhin ausgeschlossen).
   - Skripte/Hooks (`shadow_movy_l0_l9_engine.py`, `sui_rpc_shim.py`, `12` `scripts/hooks/*.{ps1,sh}`, `session_init_spanner_kuzu_sync.sh`, `inject_cognitive_state.py`, sowie `real_dual_solver_smt_racer.py` `22.403 B` direkt von `shadow-control`) lokal synchronisiert.
2. **Storage, `/dev/shm`-Leak-Fix & `4` Read-Only Recovery Disks (`shadow-control`):**
   - Ursache des vollen `/dev/shm` (`32G/32G`, `100 %`, `ENOSPC`) in `rust_controller/src/vm_execution_bridge.rs` (`run_movy_fuzzer_with_context`: zeitgestempelte `<target>_<ts>`-Ordner) behoben durch stabile Zielverzeichnisse + Zero-Copy-Symlinks (`ensure_zero_copy_snapshot_symlinks`) + `prune_legacy_timestamped_worker_dirs`. `74` Altordner bereinigt $\to$ `/dev/shm` auf **`2,2 GB / 32 GB` (`7 %`, `30 GB` frei)** gesunken, live im Dauerlauf bestätigt (`cetus_clmm`, `deepbook`, `install_cetus_clmm`, **`0` Timestamp-Leak-Ordner**), `http://127.0.0.1:9090/metrics` HTTP `200`.
   - Alle `4` Recovery-Disks read-only (`-o ro,noload` + `/etc/fstab` `ro,noload,nofail`) eingebunden: `/mnt/ro/pd1_prover35g` (`/dev/sdb1`, `34G`), `/mnt/ro/pd2_heavyworker30g` (`/dev/sdc1`, `29G`), `/mnt/ro/pd3_revela30g` (`/dev/sdd1`, `29G`), `/mnt/ro/heavy100` (`/dev/sde`, `99G`); `/mnt/disks/shadow-data/checkpoint_full` inventarisiert (`18` Packages, `24` Env-Snapshots, `160` Shared Objects, `120` Dynamic Fields).
3. **`9`-Arm-Rust-Kernel, 3-Tier-Kaskade, Graph/Memory-Bindings & Live-Verifikation:**
   - `ToolArm::Knowdit` (`Knowdit_Semantics`) als **9. kanonischer Arm** (`scheduler.rs`, `framework_adapters.rs`, `search_space_4d.rs`, `main.rs`) sowie `SearchPlanner::partition_into_3tiers`, `fetch_live_neo4j_visit_and_ucb1_map`, `fetch_self_sorting_cypher_candidates`, `is_sophia_negative_cached`, `query_kuzu_w1_w10_structural_hints`, Neo4j-`ExecutionTargetNode`-`id`/`ucb1`-Populating (`storage_router.rs`) und Movy-Subcommand-Builder (`vm_execution_bridge.rs`) lokal (`133/133` in `rust_controller`) und auf `shadow-control` getestet (**`193 passed; 0 failed`** über 3 Läufe: `rust_controller` `136/136`, `crates_movy_adapted` `22/22`, Root-Workspace `35/35`; Release-Build `23,7 s`, `/usr/local/bin/shadow-rust-controller` aktiv).
   - Live-Nachweis auf `shadow-control`: Neo4j **`0` Nulls** bei `793` `ExecutionTargetNode` über **alle `9` Arme** inkl. `Knowdit_Semantics: 2` (`rc=0`, `446 ms`, `reward=0.6400`), `MissionTripletNode: 2.387` (`796` besucht); SQLite `asi_arch_memory.db` **`6.900` `sophia_episodes`**, **`8.583` `cognee_telemetry_events`**, **`3.206` `verified_findings_v4`**; Dual-SMT-Racer **`33.744` Races / `25.308` SAT** (`17.735` `cvc5` / `16.009` `Z3`); `sui-prover -p cetus_clmm_specs` (nach `chmod a+rwX` als `User`), `movy sui static-analysis` (`4.844,85 ms`), `movy analysis export-repo-info` (`3.377,2 ms`, `35` Mod., `517` Fn., `385` Calls, `86` Structs; Hinweis: `call-graph`/`type-graph` erwartet serialisiertes Modul-Payload statt roher `.mv`-Datei), `knowdit`, `move-scanner`, `revela`, `skry` (`SKRY_NO_LLM=1`, `40` Regeln), `cvlm` live verifiziert (`Load 16.45`, `25.595 MB` RAM genutzt, `70.955 MB` verfügbar).
4. **Kanonischer Nachweisbericht:** [`docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json`](docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json).

---

## 28. Plan v12.0 — Behebung aller `6` Live-Framework- & Anti-FP-Gate-Bugs auf `shadow-control`, `:9000`-Shim, `w9`/`w10`-Worker & `+5` Gate-Verifikationen (16.11.2026)

1. **Code-Fixes (`rust_controller/src/vm_execution_bridge.rs` & `rust_controller/src/main.rs`):**
   - `discover_move_bytecode_files`: Bytecode-Header-Prüfung `has_valid_move_magic` (`0xa11ceb0b`) statt `0xdeadc0de`, inkl. Fallback auf `/mnt/disks/shadow-data/shadow_canary_pkg/build`; `decompile_bytecode_revela` übergibt genau eine `.mv`-Datei an `-b` (`exit=2` behoben).
   - `resolve_target_package_and_snapshot`: strikte Filterung von 1-Byte-Lockfiles (`.NN.json`, `len < 32`), Auswahl des neuesten echten Crash-JSONs + Snapshot-Fallback; `run_movy_concolic_with_context` nutzt direktes `movy sui replay-seed -s ... -e ... -m ... --trace` (offline auf `deepbook/crashes/1255.json` deterministisch `rc=0` mit vollem `├─` Call-Tree) sowie `sui test --only-init`.
   - `resolve_spec_companion_package`: Fallback auf `cetus_clmm_specs` / `navi_prime_mock_specs`.
   - `main.rs`: `SuiMoveProver` erkennt `❌` / `exiting with verification errors`, `MoveScanner` erkennt `"finding_id"` / `EligibleMainnet`, `Skry` ignoriert fehlendes standalone `tree-sitter` (`127`) bei `cpg=0` und erkennt `capgraph.mmd`/`[HIGH]`/`[LOW]`, `Knowdit` liest `stderr` (`active slices`) und nutzt `.mv`-Dateien für `call-graph`/`type-graph`, `Z3_cvc5_SMT` nutzt `MovyConcolic`/`MoveScanner`-Zweitbestätigung, und `candidate.capability_authorization_valid` wird regulär ohne `dummy_admin_cap` gesetzt (Anti-FP Regel 4 behoben).
2. **Tests, Build & Live-Cluster (`shadow-control`):**
   - Tests: Lokal `133 passed; 0 failed` (`14` Suites); VM `136 passed; 0 failed` (`15` Suites); Release-Build `25,95 s` (`SHA256 0fccffad6058020f41f2bfebc45f68080c37ad5467a64ed82dbd8c7c38a6cb67`).
   - Services & Endpunkte: `sui_rpc_shim.py` auf `0.0.0.0:9000` aktiv (`sui_getLatestCheckpointSequenceNumber` $\to$ `341905794`), PARALLAX `:9002` (`CP 339738000`) & `:9005` (`CP 341905794`), Public Mainnet GraphQL (`CP 345891280`), OpenClaw `:18789` (`HTTP/1.1 101 Switching Protocols`), `w9_clmm_hydrated` (`99,4 %` CPU, `1,27 GB` RSS, `12.143` Execs) & `w10_orderbook_hydrated` (`99,4 %` CPU, `1,26 GB` RSS, `12.144` Execs) via Zero-Copy-Symlinks aktiv (`11` `movy`-Prozesse, `/dev/shm` **`7 %`**, RAM `28.963 / 96.550 MB`, Load `18.90`).
3. **Live `9`-Arm-Rotation & `+5` Neue Anti-FP-Gate-Verifikationen:**
   - `8/9` Arme im Live-Daemon mit `exit=0`: `Sui_Move_Prover` (`16,6 s`), `Z3_cvc5_SMT` (`27 ms`), `MoveScanner_Templates` (`59 ms`), `Skry_Datalog_CPG` (`1.310 ms`), `Knowdit_Semantics` (`519 ms`), `Revela_Decompiler` (`37 ms`), `Certora_cvlm` (`50 ms`), `Movy_Fuzzer` (`35,9 s`). (`Movy_Concolic` erreichte auf dem `184M+649M` `cetus_clmm`-Snapshot `exit=124` Timeout bei `90.002 ms`, während `deepbook/crashes/1255.json` offline `rc=0` liefert).
   - Alle 5 Witness-Arme bestanden `[Anti-FP Gate] 7-Rule Verdict: 1 verified, 0 rejected` mit 4-fach-Writeback (`BigQuery + Neo4j + Kuzu + SophiaSQLite`): `verified_findings_v4` **`3.206 -> 3.211`** (`JOB-EXEC-3`, `JOB-EXEC-5`, `JOB-EXEC-7`, `JOB-EXEC-8`, `JOB-EXEC-9`), `sophia_episodes: 6.960`, `cognee_telemetry_events: 8.883`, Neo4j `9.337` Knoten / `11.186` Kanten, SMT Racer `43.296` Races / `32.472` SAT (`23.013` `cvc5` / `20.283` `Z3`).
4. **Kanonischer Bericht:** [`docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json`](docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json) (Abschnitt `v12_0_live_fixes_and_9arm_verification`).

---

## Kapitel 29: Plan v12.1–v12.2 — Vollständige Forensische Rekonstruktion (`30.10.–07.11.2026`) & Wiederherstellung der Gesamt-Intelligenz von Project SHADOW

> [!IMPORTANT]
> **Korrektur unserer früheren Fehleinschätzung:**
> Unsere erste Analyse hatte fälschlicherweise nur `Shadow1_FULL_BACKUP_20261030_PRE_REVERT/rust_controller/src/main.rs` betrachtet und daraus geschlossen, vor der Movy-Umstellung hätten nur Mock-Kalibrierdaten existiert. **Deine Hinweise auf die Vault-Ordner vom `30.10.2026` bis `07.11.2026` (`_SHADOW_VAULT_ARCHIVE_20261107`) haben das Gegenteil lückenlos bewiesen.** Zwischen dem `30.10.` und `07.11.` lief ein hochaktives, verteiltes 6-Knoten-System mit echten Mainnet-Bytecodes, 38,11 Mrd. ausgeführten Instruktionen, geschlossenem Z3/cvc5-Seed-Feedback-Loop, 4-Layer-Edge-Gedächtnis (Jetson Orin Nano) und einem viel umfangreicheren Rust-Controller, MCP-Server und Worktree-Index, das beim Branch-Reset am `08.–10.11.2026` massiv gekürzt bzw. gelöscht wurde.

---

## 1. Forensischer Befund aus allen 10 von dir genannten Backup-Quellen

### 1.1 `SHADOW_MULTI_TIER_PIPELINE_AND_CROSS_FRAMEWORK_VERIFICATION_REPORT.md` & `BACKUP_MANIFEST.json`
- **Belegdateien:**
  - [SHADOW_MULTI_TIER_PIPELINE_AND_CROSS_FRAMEWORK_VERIFICATION_REPORT.md](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/local_controller/docs/SHADOW_MULTI_TIER_PIPELINE_AND_CROSS_FRAMEWORK_VERIFICATION_REPORT.md)
  - [BACKUP_MANIFEST.json](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_pre_erweiterte_spezi/BACKUP_MANIFEST.json)
- **Was damals tatsächlich lief:**
  1. **Worker 1 (`35.242.243.240` $\to$ `34.58.47.181`, 32 GB RAM + 16 GB Swap = 46 GiB virtuell, später 64 GB `c3-highmem-8`):**
     - Ausführbares Binary `/usr/local/bin/belobog` (`sha256: a27fe458fd1c045d77d09d9e936eed0f5688648e65a068db2cc23585220442f8` in [BINARY_SHA256SUMS.txt](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/binaries/BINARY_SHA256SUMS.txt)) lief mit **4 parallelen Instanzen** (`onchain_defi_ptb` gegen Checkpoint `339738000` mit Cetus `0x1eabed72...`, Scallop `0xefe8b36d...`, NAVI `0xee004123...`, DeepBook `0xdee9` sowie `source_invariants_1..3`), gesteuert über [launch_high_capacity_cluster.sh](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/scripts_and_units/launch_high_capacity_cluster.sh).
     - Nutzte **RAM-Caches in `/dev/shm`**: `/dev/shm/belobog_cache.lmdb` (MDBX) und `/dev/shm/sui_rpc_cache.json` (automatisch beim Start aus `.ssd_backup` nach `/dev/shm` kopiert in Zeilen `22–31` von `launch_high_capacity_cluster.sh`) sowie `sui_rpc_shim.py` (`:9000` $\to$ `:9002` `sui-fork`).
     - In [belobog_patches.patch](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/vm3/belobog_patched_crates/belobog_patches.patch#L5610-L5861) sind die entscheidenden 5 Rust-Patches im Belobog-Kern dokumentiert:
       * `graphql.rs`: `load_pkg_from_local_cache()` liest `objects_bcs` direkt aus `sui_rpc_cache.json` (0 ms Latenz statt RPC-Timeout).
       * `meta.rs` & `build.rs`: `PackageMetadata::from_object()` lädt System- und Zielpakete direkt aus dem lokalen `ObjectStore`.
       * `solver.rs`: Entfernt die beiden `panic!("Unsupported argument type for symbolic execution...")` und `panic!("Parameter index out of bounds...")`, sodass der In-Process-Z3-Solver alle numerischen Parameter (`Bool`, `U8..U256`) selbst bei komplexen DeFi-Funktionen mit Referenz-/Struct-Parametern symbolisch invertiert.
  2. **Worker 2 (`35.242.243.240`, `pd1_prover35g`):**
     - Lief über [continuous_worker2_prover_movy_daemon.py](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker2/daemons_and_units/continuous_worker2_prover_movy_daemon.py): kombinierte **Movy (`movy analysis export-repo-info` in `movy_analysis.sqlite3`)**, **Asymptotic `sui-prover` v1.5.3 + Boogie 3.5.8**, **Certora CVLM** und **256-Bit `QF_BV` Dual-Solver Racing (`Z3 4.11.2` vs. `cvc5 1.4.2`)**.
     - Wie in [phase2_worker2_closed_loop_report.json](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/local_controller/data/knowledge/phase2_worker2_closed_loop_report.json) bewiesen, übersetzte Worker 2 echte Crashes in 256-Bit-SMT2-Formeln, löste sie per Z3 (`381 ms`) und cvc5 (`223 ms`), prüfte Mutations-Überleben (`mutants_survived: 0`, `vacuous_requires_check: false`) und **injizierte die konkreten 256-Bit-SAT-Zeugen (`z3_sat_seed_BELOBOG_*.json`) direkt zurück in die laufende Fuzzer-Queue von Worker 1 (`/mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb/queue/`)**!
  3. **Dedicated VM 3 (`34.185.237.164`, `pd3_revela30g`):**
     - Lief über [vm3_daemon.py](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/vm3/decompiler_and_diffing/vm3_decompiler/vm3_daemon.py) (`659` Zeilen) und [movescanner_and_796_filter.py](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/vm3/decompiler_and_diffing/vm3_decompiler/movescanner_and_796_filter.py) (`902` Zeilen): dekompilierte `1.319` `.mv`-Bytecode-Module mit **Revela (`1.0.1-alpha`)**, führte **Skyr AST-Analyse**, **Bytecode-Upgrade-Diffing (`V1 -> V2`)** und alle **12 MoveScanner-Templates (`CAP-01..TIME-12`)** auf der `796`-Missions-Matrix (`96 Tier-1 + 300 Tier-2 + 400 Tier-3`) aus.

---

### 1.2 Jetson Orin Nano (`192.168.178.36`) & `edge_memory/` + `cluster_backup_20261030_extracted/data`
- **Belegdateien:**
  - [edge_data_structure.txt](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/ubuntu_pc_and_jetson/jetson/edge_data_structure.txt) & [ubuntu_pc_and_jetson_live_audit.json](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/local_controller/data/knowledge/ubuntu_pc_and_jetson_live_audit.json)
  - [jetson_shadow_daemon.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/jetson_shadow_daemon.py), [puma_symbolic_engine.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/puma_symbolic_engine.py), [graphnosis_engine.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/graphnosis_engine.py), [cognee_ecl_feedback.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py), [kuzu_cpg_engine.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py), [move_rules.metta](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/cluster_backup_20261030_extracted/data/memory/move_rules.metta)
- **Wie der Jetson-Supervisor und die 4 Gedächtnisschichten arbeiteten:**
  - Auf dem Jetson lief `PID 684804`: `/home/or/shadow1/rust_controller/target/release/shadow-rust-controller daemon --mode edge --poll-interval-secs 60` zusammen mit `jetson_shadow_daemon.py`:
    1. **Layer 1A (`KuzuCpgEngine`):** Eingebettete CPG-Datenbank (`kuzu_db` & `kuzu_cpg.db`, `< 5 ms` Cypher-Latenz).
    2. **Layer 1B (`GraphnosisEngine`):** Zero-Embedding Dual-Graph Engram (`graphnosis.gai`, `146.938 Bytes`), verwaltet den deterministischen Zustandsautomaten `EXTRACTED -> INFERRED -> HYPOTHESIZED -> TESTED -> CONFIRMED / CONTRADICTED / STALE` inkl. `trigger_upgrade_cascade()` (`UPGRADES_TO` Stale-Kaskade bei Package-Upgrades).
    3. **Layer 2 (`SophiaEpisodicMemory`):** `asi_arch_memory.db` (`< 0.2 ms` Lookup, Negativ-Cache für widerlegte Sackgassen).
    4. **Layer 3 (`PumaSymbolicEngine` + `move_rules.metta`):** Symbolische Hyperon/MeTTa-Regeln ohne LLM-Aufruf für (a) `HotPotatoLinearity` (Struct ohne `drop`/`store` muss im selben PTB entpackt werden), (b) `AbilityInvariance` (`key` ohne `store` darf nicht in `public_transfer`), (c) `MultiLlmContextHygiene` (striktes Trennen von `HYPOTHESIZED` und `CONFIRMED` AST-Fakten).
    5. **Layer 4 (`CogneeEclFeedbackEngine`):** Extract-Cognify-Load Loop ohne LLM-Tokenverbrauch: klassifiziert Fehlversuche (`ADMIN_PAUSE_CAP_FP`, `ORACLE_CONFIDENCE_LAG_FP`, `MISSING_HARNESS_HELPER`, `OVERCONSTRAINED_SPEC`), berechnet UCB1-Strafgewichte ($\gamma = 0.95$, Clamping $[-0.40, -0.15]$) und generiert `harness_repair_rules`.

---

### 1.3 Was im aktuellen Workspace (`Shadow1`) gegenüber `NOV01_V2` & `NOV07_VAULT` fehlt oder geschrumpft ist

| Bereich / Datei | Stand `30.10. – 07.11.` (`Vault`) | Aktueller Stand (`Shadow1`) | Was konkret verloren ging / abweicht |
| :--- | :--- | :--- | :--- |
| **[WORKTREE_INDEX.json](file:///c:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)** | **824 $\to$ 893 $\to$ 966 Zeilen (`44,5 KB`)** ([Nov 07 Index](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/WORKTREE_INDEX.json)) | **Nur 40 Zeilen (`1,4 KB`)** | Kompletter maschinenlesbarer AST-/Modul-/Dataflow-Index über `MOD-01` bis `MOD-07` (`18` Rust-Controller-Dateien, `16` Python-Workflow-Module, `16` Workspace-Crates, `6` Adapter, `6` Agent-Crates, `11` Mainnet-Shared-Objects, `docs/01..71`) wurde durch einen 40-Zeilen-Stub ersetzt. |
| **[src/sui_audit_workflow/mcp_server.py](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py)** | **1.020 Zeilen (`14` MCP-Tools)** ([Nov 07 mcp_server.py](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/src/sui_audit_workflow/mcp_server.py)) | **635 Zeilen (`10` MCP-Tools)** | **4 kritische MCP-Tools gelöscht:** `inspect_framework_logic_graph` (erkennt `HARNESS_TYPE_BLOCK`, `NO_ORACLE_BOUND`, `VACUOUS_PROOF`), `cognee_feedback_update` (schreibt UCB1-Penalties + Harness-Repair-Hints nach Neo4j & SQLite), `get_verified_bounty_candidates` (8-Regel-Gate), `get_live_vm_and_belobog_telemetry`. Außerdem fehlen `document_cloud_index.py` (220L) und `document_corpus.py` (276L). |
| **[rust_controller/src/framework_adapters.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs)** | **868 Zeilen (`36.010 Bytes`)** ([Nov 07](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/rust_controller/src/framework_adapters.rs)) | **738 Zeilen (`28.506 Bytes`)** | Gelöscht wurden: `CetusDynamicTickDecoder` (ULEB128 & Skip-List BCS-Decoder für CLMM-Ticks), `NaviHealthFactorAnalyzer`, `DeepBookFlashLoanPtbBuilder`, `FullForkPtbVerifier` (`resolve_bigquery_defect_class`, `verify_candidate_in_full_fork` gegen `:9005/:9002`), `build_movy_autonomous_cli_args()` sowie 5 Unit-Tests. |
| **[rust_controller/src/multi_protocol_aggregator.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/multi_protocol_aggregator.rs)** | **1.700 Zeilen (`88.472 Bytes`)** ([Nov 07](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/rust_controller/src/multi_protocol_aggregator.rs)) | **1.390 Zeilen (`71.756 Bytes`)** | Gelöscht wurden: `MovyCrashRecord`, `ingest_live_movy_crashes_and_oracles()`, `convert_movy_crashes_to_candidates()` sowie der Anti-Calibration-Harness-Test (`test_ingest_live_movy_crashes_and_filter_calibration_harness`). |
| **[rust_controller/src/parallax_fork.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs)** & **[dual_graph.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs)** & **[trigger_engine.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/trigger_engine.rs)** | `505L` / `241L` / `348L` | `430L` / `194L` / `308L` | Verloren: `fetch_fork_object()`, `fetch_live_clock_timestamp_ms()`, `dev_inspect_ptb()` in `parallax_fork.rs`; `query_d2_d5_c3_upgrade_bypass()` & `generate_self_sorting_cypher_feedback_query()` in `dual_graph.rs`; `TriggerType::BigQueryAnomaly` (TimesFM 2.5) & `check_causal_graph_expansion()` in `trigger_engine.rs`; `transmute_to_movy_seeds()` in `crates/validators/src/seed_feedback.rs`. |
| **`data/knowledge/domain_sources/` & `data/knowledge/`** | **8 `domain_sources`-JSONs + 38 `knowledge`-Dateien** ([Nov 01/07](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/local_controller/data/knowledge/domain_sources)) | **`domain_sources/` fehlt komplett**, nur `6` Dateien in `data/knowledge/` | Es fehlen `01_solodit_move_benchmark.json` bis `07_cetus_post_mortem_and_exploit_anatomy.json`, `calibrated_ground_truth_matrix.json` (`73.740 Bytes`), `belobog_type_graph_v4.json` (`2,23 MB`), `phase2_worker2_closed_loop_report.json`, `phase3_vm3_movescanner_796_report.json` (`4,37 MB`), `foundry_belobog_movy_provers_and_vm_cache_synthesis.md` u.v.m. |
| **`data/memory/cognee_feedback.json` & `sync_delta_log.jsonl`** | `125.627 Bytes` (**224 Insights**) & `144.565 Bytes` ([Nov 07](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/data/memory)) | `35.972 Bytes` (**65 Insights**) & `51.936 Bytes` | **159 gelernte Cognee-ECL-Insights** und Harness-Repair-Regeln aus der produktiven Woche `30.10.–07.11.` fehlen im lokalen `cognee_feedback.json`. |
| **`target/debug/.fingerprint` Workspace-Crates** | `28` `shadow-*` Crates inkl. `shadow-adapter-belobog` ([Nov 07 .fingerprint](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/target/debug/.fingerprint)) | `28` Root-Crates + `7` `movy_adapter_*` Crates, aber `adapters/belobog` gelöscht | In `NOV07` waren alle `16` Core-Crates, `6` Adapter (`belobog`, `decompiler`, `rust-fuzz`, `sui-compiler`, `sui-prover`, `sui-simulation`) und `6` Agent-Crates (`domain-curator`, `framework-specialist`, `maintenance`, `planner`, `skeptic`, `specification-author`) im Root-Target aktiv gebaut. |
| **Live-VM `shadow-control` (`/dev/shm`, `RocksCachedStore`, `stage3-5`)** | `/dev/shm/sui_rpc_cache.json` + `/dev/shm/belobog_cache.lmdb` aktiv; 1.319 Module in VM3 gescannt | Symlink `/dev/shm/sui_rpc_cache.json` tot; `fuzz.rs:155` nutzt `EmptyStore`; `22` doppelte Movy-Prozesse; `stage3-5` hängt bei `1 mod / 9 findings` | Movy verliert bei fehlenden Objekten sofort den Zustand (`EmptyStore`), verwirft Flash-Loan-PTBs wegen unaufgelöster Hot-Potatoes und stagniert bei `corpus: 1 (0% coverage)`. |

---

## 2. Detaillierter 5-Stufen-Wiederherstellungs- und Verdrahtungsplan

### Stufe 1: Vollständige Wiederherstellung der verlorenen Code-, Wissens-, Gedächtnis- und Worktree-Artefakte im Workspace (`Shadow1`)
1. **`data/knowledge/domain_sources/` & `data/knowledge/` wiederherstellen:**
   - Kopiere alle 8 Dateien aus [domain_sources](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/local_controller/data/knowledge/domain_sources) (`01_solodit_move_benchmark.json` .. `07_cetus_post_mortem_and_exploit_anatomy.json` + `calibrated_ground_truth_matrix.json`) sowie die fehlenden Berichte und Graphen (`belobog_type_graph_v4.json`, `phase1_worker1_telemetry.json`, `phase2_worker2_closed_loop_report.json`, `phase3_vm3_movescanner_796_report.json`, `foundry_belobog_movy_provers_and_vm_cache_synthesis.md`, `openclaw_gateway_belobog_movy_provers_and_vm_cache_synthesis.md`, `verified_bounty_findings_ledger.json`) nach `c:\Users\User\Desktop\Shadow1\data\knowledge\`.
2. **`data/memory/cognee_feedback.json` & `feedback_daemon_milestones.json` verlustfrei zusammenführen:**
   - Merge alle **224 Insights**, `strategy_penalties`, `consecutive_contradictions` und `harness_repair_rules` aus [NOV07 cognee_feedback.json](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/data/memory/cognee_feedback.json) mit den aktuellen 65 Einträgen in [Shadow1/data/memory/cognee_feedback.json](file:///c:/Users/User/Desktop/Shadow1/data/memory/cognee_feedback.json) (unter Beibehaltung des $[-0.40, -0.15]$ UCB1-Clampings).
3. **`src/sui_audit_workflow/mcp_server.py` + `document_cloud_index.py` + `document_corpus.py` wiederherstellen:**
   - Ergänze in [mcp_server.py](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py) die 4 verlorenen MCP-Tools aus [NOV07 mcp_server.py](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/src/sui_audit_workflow/mcp_server.py#L580-L1012):
     * `inspect_framework_logic_graph` (Live-Erkennung von `HARNESS_TYPE_BLOCK`, `NO_ORACLE_BOUND`, `VACUOUS_PROOF`)
     * `cognee_feedback_update` (Self-Cleaning ECL-Feedback nach Sophia III SQLite + Neo4j `CogneeFeedbackNode`)
     * `get_verified_bounty_candidates` (8-Regel-Gate $\Phi_{\text{filter}}$ mit Mock-/Calibration-Filter)
     * `get_live_vm_and_belobog_telemetry` (Live-Monitoring-Bridge auf `shadow-control` `shadow-511912` + alle 6 Graph-/Memory-Stores)
   - Stelle `src/sui_audit_workflow/document_cloud_index.py` und `src/sui_audit_workflow/document_corpus.py` sowie `cloud_platform/vm3_decompiler_diffing_daemon.py` und `scripts/movy_crash_verifier_bridge.py` aus `NOV07_VAULT` wieder her.
4. **Verlorene Rust-Controller-Strukturen & Adapter in `rust_controller/src/` und `crates/validators/` wiederherstellen:**
   - [framework_adapters.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs): Füge `DecodedCetusDynamicTick`, `CetusDynamicTickDecoder`, `NaviHealthFactorAnalyzer`, `DeepBookFlashLoanPtb`, `DeepBookFlashLoanPtbBuilder`, `FullForkPtbVerificationRecord`, `FullForkPtbVerifier` und `build_movy_autonomous_cli_args()` (samt Unit-Tests) wieder ein.
   - [multi_protocol_aggregator.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/multi_protocol_aggregator.rs): Füge `MovyCrashRecord`, `ingest_live_movy_crashes_and_oracles()` und `convert_movy_crashes_to_candidates()` (samt Unit-Test) wieder ein, kompatibel mit dem aktuellen 9-Arm-/Movy-Schema.
   - [parallax_fork.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs), [dual_graph.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs), [trigger_engine.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/trigger_engine.rs), [seed_feedback.rs](file:///c:/Users/User/Desktop/Shadow1/crates/validators/src/seed_feedback.rs): Stelle `fetch_fork_object()`, `fetch_live_clock_timestamp_ms()`, `dev_inspect_ptb()`, `query_d2_d5_c3_upgrade_bypass()`, `generate_self_sorting_cypher_feedback_query()`, `TriggerType::BigQueryAnomaly`, `check_causal_graph_expansion()` und `transmute_to_movy_seeds()` wieder her.
   - [property_spec.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L229): Korrigiere das Attribut-Format auf `#[mode(spec)]\n#[ext(spec(prove, target = {target_fn}))]`, damit auch der letzte lokale Integrationstest (`test_property_spec_4_artifact_compiler`) grün ist.
5. **`WORKTREE_INDEX.json` vollständig restaurieren:**
   - Vereine die vollständige 966-Zeilen-Modulspezifikation (`MOD-01-RUST-CONTROLLER` bis `MOD-07-RUST-WORKSPACE-16-CRATES`, `verified_shared_objects`, `cluster_topology`, `docs`) aus [NOV07 WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/WORKTREE_INDEX.json) mit den aktuellen v3-Koordinationsfeldern (`schema_version: 3`, `worktrees`, `rust_package_count: 35`) in [Shadow1/WORKTREE_INDEX.json](file:///c:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json).

---

### Stufe 2: Reparatur von `/dev/shm` Cache, `RocksCachedStore` & Flash-Loan Hot-Potato-Paarung auf `shadow-control`
1. **RAM-Cache-Hydration in `/dev/shm` wiederherstellen:**
   - Kopiere auf `shadow-control` (`shadow-511912`, `europe-west3-a`) `sui_rpc_cache.json.ssd_backup` $\to$ `/dev/shm/sui_rpc_cache.json` und `belobog_cache.lmdb.ssd_backup` $\to$ `/dev/shm/belobog_cache.lmdb` (exakt wie in `launch_high_capacity_cluster.sh:22-31`), damit der Symlink `/mnt/disks/shadow-data/Shadow1/data/sui_rpc_cache.json` sofort wieder auf gültige RAM-Daten zeigt.
2. **Movy `RocksCachedStore` & lokalen Cache-Fallback aktivieren (`crates/movy/src/sui/fuzz.rs:152-157`):**
   - Ersetze den toten `if false && self.graphql { ... } else { TrivialBackStore::T2(EmptyStore) }`-Zweig in `fuzz.rs` durch die echte `RocksCachedStore`-/Lokale-Fork-Anbindung (`:9002` / `:9005` + `/dev/shm/shadow/checkpoint_full`), sodass fehlende Dynamic Fields und Shared Objects nicht mehr an `EmptyStore` scheitern.
3. **Hot-Potato-Bijection & valide Coin-TypeTags für Flash-Loans:**
   - Übergib den Movy-Workern explizite `--test-ty 0x2::sui::SUI` und verifizierte `--object-mapping` / `--objects`-Listen (aus `WORKTREE_INDEX.json:35-47`), damit `scallop`/`cetus`/`navi`/`deepbook` keine `unresolved hot potatoes` mehr droppen und aus der `0%`-Coverage-Stagnation ausbrechen.

---

### Stufe 3: Bereinigung der 22 doppelten Worker-Prozesse & Aktivierung des echten Multi-Framework-Loops auf `shadow-control`
1. **Deduplizierung der Fuzzer-Prozesse & Nutzung der 65 GB freien RAM:**
   - Beende die doppelt/dreifach gestarteten redundanten Movy-Instanzen (aktuell 22 Prozesse auf 12 vCPUs) und starte genau 1 dedizierte, hochperformante Instanz pro produktivem DeFi-Zielpaket (`cetus_clmm`, `scallop_protocol`, `deepbook_v3`, `navi_prime`, `suilend`, `onchain_defi_ptb`) ohne `-f` (`--force-removal`) auf bestehenden Output-Ordnern.
2. **Reparatur von `shadow-stage3-5-verifier.service` & `movescanner_and_796_filter.py`:**
   - Konfiguriere `shadow_stage3_to_5_verifier.py` und `vm3_decompiler_diffing_daemon.py` (`movescanner_and_796_filter.py`) auf alle **`273` produktiven Mainnet-`.mv`-Module** (`/mnt/disks/shadow-data/move_targets/defi_mainnet_mv` + `/mnt/ro/pd3_revela30g/vm3_decompiler/results`), statt in einer Endlosschleife nur `1 mod / 9 findings` auszugeben.
3. **Geschlossener Z3/cvc5 $\to$ Fuzzer Seed-Injektions-Loop:**
   - Verbinde `continuous_worker2_prover_movy_daemon.py` + `real_dual_solver_smt_racer.py` + `inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py`, sodass gelöste 256-Bit-`QF_BV`-SAT-Zeugen (`Z3 4.11.2` + `cvc5 1.4.2`) und `sui-prover`/`cvlm`-Gegenbeispiele kontinuierlich in die aktiven `queue/`-Ordner injiziert werden.

---

### Stufe 4: Synchronisation der 4-Layer Edge-Intelligenz (`edge_memory/` $\leftrightarrow$ `rust_controller` $\leftrightarrow$ Neo4j/Kùzu/Sophia)
1. **Edge-Gedächtnis-Loop aktivieren:**
   - Verbinde `edge_memory/jetson_shadow_daemon.py` (`KuzuCpgEngine`, `GraphnosisEngine` `.gai`, `SophiaEpisodicMemory` `asi_arch_memory.db`, `PumaSymbolicEngine` `move_rules.metta`, `CogneeEclFeedbackEngine` `cognee_feedback.json`) direkt mit `StorageRouter::apply_cognee_feedback()` und `mcp_server.py::cognee_feedback_update()`.

---

### Stufe 5: Verifikation, Deployment & Kanonische Dokumentation
1. Führe lokal `cargo test` in `rust_controller` und im gesamten Cargo-Workspace sowie `pytest` für `src/sui_audit_workflow` und `tests/test_neo4j_cognee_puma_graphnosis.py` aus (Ziel: 100 % grün).
2. Synchronisiere die aktualisierten Rust-/Python-Module auf `shadow-control`, kompiliere `/usr/local/bin/shadow-rust-controller` im Release-Modus (`193+` VM-Tests grün) und prüfe die Live-Telemetrie.
3. Aktualisiere alle kanonischen Tracking-Dateien (`docs/progress.json`, `docs/system-context.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `docs/00-EDITOR-HANDOFF.md`, `WORKTREE_INDEX.json`, `implementation_plan.md`) und validiere alle JSONs per `python -m json.tool`.

---

### § 29.B Forensische Rekonstruktion (29.10.–07.11.2026) & Vollständiger Wiederherstellungsplan: 38,11 Mrd. MoveVM-Instruktionen, Belobog × Movy Graph-Integration, Kùzu L2 (`W1`–`W10`), Z3/cvc5 Closed-Loop & Jetson Edge-Steuerung

> [!IMPORTANT]
> **Kernergebnis der Forensik über alle Desktop-Vaults (`OCT30_PRE_REVERT`, `cluster_backup_20261030_extracted`, `backup_20261101_pre_erweiterte_spezi`, `backup_20261101_v2_full_cluster_vms_seeds_and_findings`, `Shadow1_FULL_CURRENT_BACKUP_20261107`) und Subagent Hydrogen (`96824026-5428-4f0f-b3bf-a8aefb39b5e1`):**
> Wir haben bis auf die einzelne Codezeile in `external_frameworks/belobog`, `belobog_patches.patch` (`7,84 MB`), `docs/47`, `docs/64`, `docs/67`, `docs/68`, `docs/69`, `docs/72` sowie den VM-Backups (`worker1`, `worker2`, `vm3`, `jetson`) nachgewiesen, **warum** unser System zwischen dem 29.10. und 05.11.2026 **38.110.533.924 (`38,11 Milliarden`) MoveVM-Bytecode-Instruktionen** und **39.678.152 (`39,68 Millionen`) PTB-Seeds** ausführte, **wie Belobog direkt mit Movy-Funktionen, Kùzu L2 (`W1`–`W10`), Revela, MoveScanner, Sui Prover, Z3/cvc5 und dem Jetson-Daemon gekoppelt war**, und **welche Dateien, Caches und Rückkopplungsschleifen** beim späteren Umbau verloren gingen.

---

## 1. Warum Belobog 38,11 Milliarden MoveVM-Instruktionen erreichte & wie Movy in Belobog integriert war

### 1.1 Exakter Bytecode-Zählmechanismus (`metrics.rs:43–58`) & `eval.json` vs. `eval.jsonl`
In [belobog_patches.patch](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/vm3/belobog_patched_crates/belobog_patches.patch) (`crates/belobog/src/metrics.rs:43–58`) zählt `EvaluationMetrics::on_pc()` **jeden einzelnen im MoveVM-Interpreter ausgeführten Bytecode-Opcode (`pc: u16`)**:
- `eval.json` wurde von Belobog nur einmalig beim Start (`cycle: 0`) bzw. beim sauberen Exit geschrieben.
- Die echten Laufzeitmetriken wurden alle 10 Fuzzer-Zyklen per `EvaluationMetrics::append_jsonl()` in **`eval.jsonl`** gestreamt ([68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/docs/68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md#L15-L70)).
- **Verifizierte Gesamtleistung auf der Cloud-VM (`docs/68` §2.1):**
  - **`38.110.533.924` (`38,11 Mrd.`) MoveVM-Instruktionen** über **`39.678.152` (`39,68 Mio.`) PTB-Seeds** und **`120.759` Fuzzer-Zyklen** (`115.502` persistierte Queue-Seeds).
  - Allein der Lauf `archive_gold_20261103/onchain_defi_ptb_222438/eval.jsonl` erreichte **`33.110` Zyklen**, **`26.575.451` Seeds** und **`36.377.493.655` (`36,38 Mrd.`) MoveVM-Instruktionen**!

### 1.2 Die 3 direkten Movy-Integrationen in Belobog (`docs/64` §2 & `docs/67` §8, §9.2, §14.7)
Ohne Movy scheitert ein naiver Sui-Fuzzer bei 99,9 % aller PTBs an `MISSING_DEPENDENCY 0x2::object` (Bytecode v7 vs. v6) oder an `UnusedValueWithoutDrop` (Hot-Potato-Receipts ohne `drop`-Ability). Unser damaliges System hat **Movy und Belobog zu einer einzigen Pipeline verschmolzen**:

1. **Bytecode-v6 System-Package-Injektion aus `movy-sui-stds` ([67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/docs/67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md#L160-L172)):**
   - `onchain_defi_ptb` hing ursprünglich bei `cycle: 0` wegen `MISSING_DEPENDENCY 0x2::object` (MoveVM v6 konnte Mainnet `0x2` in Bytecode v7 nicht linken).
   - Durch Extraktion der **Bytecode-Version-6 Systempakete (`0x1`, `0x2`, `0x3`) direkt aus Movys `movy-sui-stds`-Crate** und Injektion in Belobogs lokalen RPC-/LMDB-Cache sprang `onchain_defi_ptb` sofort von `cycle: 0` auf `33.110` Zyklen und **`36,38 Milliarden` Instruktionen**.
2. **Statische Call- & Type-Graph-Extraktion durch `movy analysis` ([64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md#L72-L108)):**
   - Movy führte `movy analysis export-repo-info`, `export-call-graph` und `export-type-graph` über alle Mainnet-DeFi-Pakete aus (`deepbook` 42 Module, `scallop_protocol` & `x_oracle` 73 Module, `cetus_clmm` 32 Module = **`173` Module, `1.801` Funktionen, `3.204` Call-Edges, `301` Structs** in `/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3` sowie `movy_callgraph.dot` / `movy_typegraph.dot` in `cluster_backup_20261030_extracted/data/cloud_results_backup/vm_spot/`).
3. **1:1 Hot-Potato Producer-Consumer-Bijection (`belobog_type_graph_v4.json`, `2,24 MB`) & `movy trace-tx` Seeds:**
   - [export_belobog_type_graph.py](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/eval_and_configs/export_belobog_type_graph.py) extrahierte Belobogs `producing_graph` & `consuming_graph` (`meta.json`, `6,76 MB`) kombiniert mit dem Movy-Type-Graphen in `belobog_type_graph_v4.json`.
   - Sobald ein PTB-Befehl ein Hot-Potato-Objekt (`FlashReceipt`, `BorrowReceipt`, `PriceInfoHotPotato`) erzeugte, hängte `SequenceMutator` über `consuming_graph` deterministisch den exakten Consumer (`repay_flash_loan`, `destroy`) in dieselbe PTB ein.

### 1.3 Unsere 7 eigenen Belobog-Crate-Erweiterungen ([belobog_patches.patch](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/vm3/belobog_patched_crates/belobog_patches.patch))
| Gepatchtes Modul in `external_frameworks/belobog` | Größe / Zeilen | Exakte Funktion im Hochleistungs-Loop |
| :--- | :--- | :--- |
| **`crates/belobog/src/flash.rs`** | `25.840 B` | Nativer Multi-Protokoll `FlashWrapper` für DeepBook v3, Cetus CLMM, Scallop und NAVI (`borrow_flash -> [PTB] -> repay_flash`). |
| **`crates/belobog/src/mutators/sequence.rs`** | `40.286 B` | Multi-Step PTB SequenceMutator mit dynamischem `Result(i) -> Argument(j)`-Forwarding über 10–15 PTB-Kommandos. |
| **`crates/belobog/src/object_sampler.rs`** | `36.084 B` | Dynamic Object Field (`0x2::dynamic_field`, `0x2::table`, `Bag`) Harvester aus `/dev/shm/belobog_cache.lmdb`. |
| **`crates/belobog/src/meta.rs` & `type_utils.rs`** | `36.924 B` + `23.131 B` | Interner `MoveTypeGraph` $G=(V,E)$ (`producing_graph` / `consuming_graph`) + Laden von System-/Zielpaketen direkt aus dem lokalen ObjectStore (`PackageMetadata::from_object`) + `executor.rs:621` `latest_protocol_config()`-Fallback. |
| **`crates/belobog/src/concolic.rs` & `solver.rs`** | `47.324 B` + `10.035 B` | In-Process **16 GB Z3 `QF_BV` 256-Bit Solver-Arena** (`memory_max_size = 16384`) inkl. **Panic-Removal-Patch** (`belobog_patches.patch:5824–5861`: überspringt Referenzen/Structs statt `panic!("Unsupported type")` und löst alle `Bool`/`U8..U256`-Parameter auf realen DeFi-Entrypoints). |
| **`crates/belobog-fork/src/graphql.rs` & `cache.rs`** | `36.202 B` | `load_pkg_from_local_cache()` liest `objects_bcs` direkt aus `/dev/shm/sui_rpc_cache.json` (`11,7 MB`) und LMDB ohne RPC-Rate-Limits. |
| **`crates/belobog/src/oracles/*` (10 Oracles)** | 10 Module | Alle **10 Bytecode-Oracles aktiv OHNE `-n`**: `ProceedsOracle`, `PrecisionLossOracle`, `OverflowOracle`, `InfiniteLoopOracle`, `BoolJudgementOracle`, `TypeConversionOracle`, `UncheckedReturnOracle`, `UnusedConstOracle`, `UnusedPrivateFunOracle`, `UnusedStructOracle`. |

---

## 2. Wie Kùzu L2 (`W1`–`W10`), Revela, MoveScanner, Sui Prover, Z3/cvc5 und Jetson den Loop steuerten

```mermaid
flowchart TD
    subgraph EDGE["Jetson Orin Nano (192.168.178.36) + Ubuntu PC Neo4j (192.168.178.41)"]
        J_DAEMON["shadow-rust-controller daemon --mode edge\n+ jetson_shadow_daemon.py"]
        PUMA["PUMA MeTTa (move_rules.metta)\n+ Graphnosis (graphnosis_engine.py)"]
        SOPHIA["Sophia III SQLite (< 0.2 ms)\n+ Cognee ECL (UCB1 [-0.40, -0.15])"]
    end

    subgraph GRAPH["Kùzu L2 Embedded CPG (data/memory/kuzu_db, < 5 ms Cypher)"]
        EDGES["8 Strukturelle Kanten:\nreads_feed, guards, writes_shared,\nupgraded_from, pinned_to, takes_cap,\nchecks_sender, wraps_object"]
        W1_W10["10 Cypher-Prädikatpfade W1..W10\n+ 8 Math-Modelle M1..M8 (PySpark 373.740 -> 796 Tripel)"]
    end

    subgraph VM3["VM 3: Revela + MoveScanner (vm3_daemon.py)"]
        REVELA["Revela Bytecode Decompiler\n273 Mainnet .mv Module + Upgrade-Diffs (W2)"]
        SCANNER["MoveScanner 12 Templates (CAP-01..TIME-12)\nmovescanner_and_796_filter.py"]
    end

    subgraph VM2["Worker 2: Z3 4.11.2 + cvc5 1.4.2 + Sui Prover / Boogie"]
        SMT["Dual-Solver 256-Bit QF_BV Racer (< 9 ms)\nverify_shadow_invariants_dual_solver.py"]
        PROVER["Asymptotic sui-prover + Boogie + Certora cvlm\ncontinuous_worker2_prover_movy_daemon.py"]
    end

    subgraph VM1["Worker 1: Belobog (Patched) + Movy v0.0.4 + PARALLAX :9002/:9005"]
        FUZZ["On-Chain DeFi PTB Fuzzing (/dev/shm + RocksCachedStore)\nmovy-sui-stds v6 + 10 Oracles + FlashWrapper"]
    end

    REVELA --> EDGES
    SCANNER --> EDGES
    EDGES --> W1_W10
    J_DAEMON --> W1_W10
    PUMA --> W1_W10
    W1_W10 -->|"796 fokussierte Tripel +\nRoot Shared Object IDs"| FUZZ
    FUZZ -->|"Uninvertierte Branches /\nConcolic Path Conditions"| SMT
    SMT -->|"30 PTB Boundary Seeds (z3_sat_seed_*.json)\n+ 6.416 SAT Witnesses -> queue/"| FUZZ
    FUZZ -->|"Crash / Kandidat"| PROVER
    PROVER -->|"Gate A -> Gate B (>=93,46%) -> Gate C (>$100)"| SOPHIA
    SOPHIA -->|"UCB1 & Episodic Prior"| J_DAEMON
```

1. **Kùzu L2 (`data/memory/kuzu_db`) & die 10 Cypher-Pfade `W1`–`W10` ([64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md#L180-L310)):**
   - Kùzu speichert die **8 strukturellen Kantentypen** (`reads_feed`, `guards`, `writes_shared`, `upgraded_from`, `pinned_to`, `takes_cap`, `checks_sender`, `wraps_object`) aus `movy analysis`, `Revela`, `Skry` und `TreeTracer`.
   - Die **10 deterministischen Cypher-Queries `W1`–`W10`** (`W1` Shared Object ohne Sender/Cap, `W2` Package Upgrade ohne `assert_version`, `W3` Rounding Farm, `W4` Oracle Lag unter Breaker Cap, `W5` First Depositor Share Inflation, `W6`–`W10` Capability Leak, Sponsored Tx, `Balance`/`Coin` Confusion, Dangling Dynamic Field, Cross-PTB Lock) filtern zusammen mit den **8 Mathematikmodellen (`M1`–`M8` / `P1`–`P8`)** und `/dev/shm/shadow_ipc/macro_math_and_796_matrix.json` den `373.740`-Raum in `< 5 ms` auf die **796 hochpriorisierten Mission-Tripel**.
2. **Closed-Loop Z3/cvc5 Boundary-Seed-Injektion ([phase2_worker2_closed_loop_report.json](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/local_controller/data/knowledge/phase2_worker2_closed_loop_report.json) & `docs/67` §14.6A):**
   - `Z3 4.11.2` + `cvc5 1.4.2` lösten die 256-Bit `QF_BV` Pfadbedingungen (`shift=64`, `340.282.366 MIST`, `tick=-443636`, `65.536 MIST`, $\Delta t = 0$, $\Delta t = 15.001\text{ ms}$) in `< 9 ms` und injizierten **30 strukturierte PTB-Boundary-Seeds (`z3_sat_seed_00..29.json` / `movy_seed_witness_0..29.json`)** + **6.416 SAT-Witnesses (`solver_witnesses.json`)** direkt in die aktiven `queue/`-Ordner der Fuzzer!
3. **VM 3 Decompiler & 796-Filter ([vm3_daemon.py](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/vm3/decompiler_and_diffing/vm3_decompiler/vm3_daemon.py) & [movescanner_and_796_filter.py](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/removed_from_shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/vm3/decompiler_and_diffing/movescanner_and_796_filter.py)):**
   - Revela dekompilierte alle **273 Mainnet-`.mv`-Module** (`cetus_clmm`, `deepbook`, `scallop_protocol`, `suilend`, `navi`, `x_oracle`), bildete Upgrade-Diffs (`W2`) und speiste die Ergebnisse über `movescanner_and_796_filter.py` in `phase3_vm3_movescanner_796_report.json` (`4,38 MB`) ein.
4. **Jetson Orin Nano (`192.168.178.36`, `edge_memory/` + `data/knowledge_stores/`):**
   - Lief mit `/home/or/shadow1/rust_controller/target/release/shadow-rust-controller daemon --mode edge --poll-interval-secs 60` sowie [jetson_shadow_daemon.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/jetson_shadow_daemon.py), [kuzu_cpg_engine.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py), [puma_symbolic_engine.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/puma_symbolic_engine.py) ([move_rules.metta](file:///c:/Users/User/Desktop/Shadow1/edge_memory/move_rules.metta)), [graphnosis_engine.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/graphnosis_engine.py), [sophia_episodic_memory.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py), [cognee_ecl_feedback.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py) und [sync_unified_multi_graph.py](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py).

---

## 3. Warum das System nach der Umstellung an Leistung verlor (Die 6 exakten Ursachen)

1. **`onchain` vs. `source`-Modus & fehlender `RocksCachedStore` ([72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md](file:///c:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107/docs/72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md#L19-L65)):**
   - Im `source`-Modus startet eine leere lokale VM (`ExecutionEnvironment::local_testing()` / `EmptyStore`) ohne Mainnet-Liquidität (~280 MB RAM). Erst im **`onchain`/Snapshot-Modus** mit `RocksCachedStore`, `/dev/shm/sui_rpc_cache.json` (`11,7 MB`), `/dev/shm/belobog_cache.lmdb` (`18,6 MB`) bzw. Movys `env.bin` (`184 MB`) + `fuzz_meta.json` (`649 MB`) und den **Root Shared Object IDs (`--objects`)** laufen echte DeFi-PTBs über Milliarden Instruktionen.
2. **Fehlende Root Shared Object IDs (`--objects`) beim Fuzzer-Start (`docs/72` §2):**
   - Cetus Pool `0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab` & GlobalConfig `0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f`, Scallop Market `0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9` & Version `0x07871c4b3c847a0f674510d4978d5cf6f96045279508ff6f189fd2088a3f6ac7`, Suilend LendingMarket `0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1`, NAVI Storage `0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe` & IncentiveV2 `0xf876ce7c114bfd4c490fd6ef2b8d7ce092bf2b698a0b8399220b50d86b249f83`, DeepBook Registry `0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d` & Pool `0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407`, Pyth State `0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8`, Clock `0x6`.
3. **Entkoppelte Z3/cvc5 $\to$ Fuzzer-Queue Seed-Injektion:**
   - Die `30` gelösten `movy_seed_witness_0..29.json` und `6.416` `solver_witnesses.json` in `/dev/shm/shadow_ipc/` wurden nicht mehr kontinuierlich in die aktiven Fuzzer-Queues zurückgespielt.
4. **`cetus_clmm` Interface-Stubs (`abort 0` in `init`) & fehlendes `fun init(ctx)` in `suilend_isolated.move` (`docs/67` §14.7 & `docs/68` §5.2):**
   - `cetus_clmm/sources/{position,rewarder,pool}.move` enthielten `fun init(...) { abort 0 }`, wodurch lokale Package-Deployments abbrachen; `suilend_isolated.move` teilte ohne `fun init(ctx)` kein `Reserve<T>`/`Obligation` als Shared Object.
5. **Statische `31/72`-Flags in `vm_execution_bridge.rs` & sequenzieller Single-Arm-Dispatch in `main.rs`:**
   - `MovyExecutionOptions` übergab nur `10` statt aller `21` CLI-Flags; `MoveScanner` scannte nur `packages/` statt der `273` Mainnet-`.mv`-Module; `execute_selected_arm` feuerte nur 1 Arm statt des parallelen 4-Slice-Meshs (`MovyFuzz` + `Z3SmtRacer` + `SuiProver` + `MoveScanner/Revela`).
6. **Gelöschte & geschrumpfte Dateien im lokalen Workspace nach dem 07.11. (Delta-Audit `step 3499`):**
   - **Fehlende Docs (`6`):** `docs/70_ALL_VERIFIED_DEFI_ZERO_DAYS_AND_CRASHES_PHD_COMPENDIUM.md`, `docs/71_DISSERTATION_DEFENSE_MASTER_FINDINGS_CATALOG_AND_ANTI_FP_EVIDENCES.md`, `docs/72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md`, `docs/SHADOW_MULTI_TIER_PIPELINE_AND_CROSS_FRAMEWORK_VERIFICATION_REPORT.md`, `docs/SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md`, `docs/SWARM_ZERO_SHOT_BOOTSTRAP.md`.
   - **Fehlende Packages (`2`) & Scripts (`2`):** `packages/shadow_canary_pkg`, `packages/suilend_defensive_audit`, `scripts/launch_belobog_onchain.py`, `scripts/movy_crash_verifier_bridge.py`.
   - **Fehlende Wissens-, Graph- & Telemetrie-Dateien (`19`):** `data/master_100plus_verified_findings_catalog_v4.json` (`914 KB`), `data/verified_multi_combination_audit_20261105.json` (`72 KB`), `data/oracles/navi_prime_oracle.move`, `data/knowledge/belobog_type_graph_v4.json` (`2,24 MB`), `data/knowledge/domain_sources/*` (`8` Dateien inkl. `calibrated_ground_truth_matrix.json`), `data/knowledge/kuzu_store/shadow_kuzu_v4_db` (`3,08 MB`), `data/knowledge/phase1_worker1_telemetry.json`, `data/knowledge/phase2_worker2_closed_loop_report.json`, `data/knowledge/phase3_vm3_movescanner_796_report.json` (`4,38 MB`), `data/verification/smt2/dom_suilend_*.smt2` (`4` Dateien).
   - **Geschrumpfte Kernmodule:** `WORKTREE_INDEX.json` (`966` $\to$ `40` Zeilen), `src/sui_audit_workflow/mcp_server.py` (`1.020` $\to$ `635` Zeilen), `data/memory/cognee_feedback.json` (`224` $\to$ `65` Insights), sowie Methoden in `rust_controller/src/{framework_adapters.rs, multi_protocol_aggregator.rs, parallax_fork.rs, dual_graph.rs, trigger_engine.rs}`.

---

## 4. Vollständiger 5-Phasen-Wiederherstellungs- & Ausführungsplan

### Phase 1: Vollständige Wiederherstellung aller fehlenden & geschrumpften Dateien aus den Vaults (`OCT30` / `NOV01` / `NOV07`)
1. **Dokumentation & Berichte (`docs/`):**
   - Wiederherstellung von `docs/70_...md`, `docs/71_...md`, `docs/72_...md`, `docs/SHADOW_MULTI_TIER_PIPELINE_AND_CROSS_FRAMEWORK_VERIFICATION_REPORT.md`, `docs/SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md` und `docs/SWARM_ZERO_SHOT_BOOTSTRAP.md` aus `Shadow1_FULL_CURRENT_BACKUP_20261107`.
2. **Wissensspeicher, Typgraphen, Kùzu v4 & SMT-Artefakte (`data/`):**
   - Wiederherstellung von `data/knowledge/belobog_type_graph_v4.json` (`2,24 MB`), `data/knowledge/domain_sources/*` (`8` JSONs), `data/knowledge/kuzu_store/shadow_kuzu_v4_db` (`3,08 MB`), `data/knowledge/phase1_worker1_telemetry.json`, `data/knowledge/phase2_worker2_closed_loop_report.json`, `data/knowledge/phase3_vm3_movescanner_796_report.json` (`4,38 MB`), `data/master_100plus_verified_findings_catalog_v4.json` (`914 KB`), `data/verified_multi_combination_audit_20261105.json` (`72 KB`), `data/oracles/navi_prime_oracle.move` und `data/verification/smt2/dom_suilend_*.smt2`.
   - Verlustfreies Zusammenführen (`Union-Merge`) von `data/memory/cognee_feedback.json` (`224` historische Episoden + aktuelle v11.9-Episoden).
3. **Move-Packages, Skripte, MCP-Server & `WORKTREE_INDEX.json`:**
   - Wiederherstellung von `packages/shadow_canary_pkg`, `packages/suilend_defensive_audit`, `scripts/launch_belobog_onchain.py`, `scripts/movy_crash_verifier_bridge.py`.
   - Vereinigung von [mcp_server.py](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py) (`1.020`-Zeilen-Vault-Tools inkl. `validate_artifact_json`, `query_defensive_knowledge`, `get_live_verified_bounty_and_framework_graph`, `run_heavy_verification_pipeline` + aktuelle Zero-Belobog/Movy-Tools).
   - Vollständige Rekonstruktion der [WORKTREE_INDEX.json](file:///c:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) (`966` Zeilen + alle aktuellen v11.9/v12.0-Artefakte).

### Phase 2: Rust-Controller Vollständigkeits-Upgrade (`rust_controller/src/`)
1. **Bereits umgesetzt & lokal getestet (`property_spec.rs`, `generated_invariants.rs`, `vm_execution_bridge.rs`, `main.rs`):**
   - `compile_all_for_target(&self, qualified_target: &str)` in [property_spec.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs) (inkl. Fix für `#[mode(spec)]\n#[ext(spec(prove, target = ...))]`).
   - Vollständige `MovyExecutionOptions` (`72/72`-Oberfläche), Mainnet `.mv`-Discovery (`273` Module), `cvc5`-Fallback, Companion `sui-prover`-Spec-Generator und `resolve_concolic_invocation` in [vm_execution_bridge.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs).
   - Paralleler 4-Slice-Dispatch (`tokio::join!`), `verify_causal_witness_match` (`Gate B`) und `compute_dynamic_extraction_usd` (`Gate C`) in [main.rs](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs).
2. **Additive Wiederherstellung der geschrumpften Hilfsfunktionen aus `NOV07_VAULT`:**
   - Prüfung und verlustfreie Ergänzung fehlender Helper-Methoden in `framework_adapters.rs`, `multi_protocol_aggregator.rs`, `parallax_fork.rs`, `dual_graph.rs` und `trigger_engine.rs` unter Wahrung aller `137+` lokalen und `193+` VM-Tests.

### Phase 3: Cloud-VM `shadow-control` Hochleistungs-Reaktivierung (`movy` + `Kùzu L2` + `Z3/cvc5` + `Revela/MoveScanner` + `Sui Prover`)
1. **Synchronisation des aktualisierten `rust_controller` & Release-Build auf `shadow-control`:**
   - SCP der aktualisierten `rust_controller/src/*`-Dateien nach `/mnt/disks/shadow-data/Shadow1/rust_controller/src/`, `cargo test --workspace` und `cargo build --release` nach `/usr/local/bin/shadow-rust-controller`.
2. **Reaktivierung der geschlossenen Z3/cvc5 $\to$ Queue Seed-Brücke & Root `--objects`:**
   - Sicherstellen, dass die `30` `movy_seed_witness_0..29.json` und `solver_witnesses.json` aus `/dev/shm/shadow_ipc/` aktiv in die Worker-Queues eingespeist werden, die `cetus_clmm`/`suilend_isolated` `init`-Harnesse ohne `abort 0` laufen und die 11 Root Shared Object IDs (`--objects`) angebunden sind.
3. **Verifikation von Kùzu L2 (`kuzu_l2_summary.json`), `shadow_unified_graph.sqlite3` und Stage 3–5 Loop:**
   - Ausführung eines vollständigen Stage-3–5-Zyklus (`shadow-rust-controller stage3-5`) auf `shadow-control` mit realem 4-Slice-Parallel-Dispatch über die `273` Mainnet-`.mv`-Module, die `25+` `.smt2`-Dateien und die `sui-prover` MSL-Specs.

### Phase 4: Kanonische Dokumentation & Verifikations-Nachweis (Regel 1)
- Aktualisierung von `docs/progress.json`, `docs/system-context.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `docs/00-EDITOR-HANDOFF.md`, `WORKTREE_INDEX.json` und Validierung per `python -m json.tool` sowie `git status`.

---

### § 29.C Erweiterter Forensischer Architektur- & Wiederherstellungsplan (v12.2): `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` × `00-MASTER-ARCHITECTURE-PLAN.md` × `docs/72`

> [!IMPORTANT]
> **Verbindliche Leitplanke (Nutzer-Direktive):**
> Die später entstandenen Hilfsskripte `shadow_stage3_to_5_verifier.py` (`stage3-5`), `launch_high_capacity_cluster.sh` / `launch_verified_master_cluster.py` (`highcluster py`) und `belobog_to_z3_closed_loop_bridge.py` (`z3 closed loop`) enthalten fehlerhafte bzw. statische Logik und werden **nicht** zur Steuerung verwendet. Maßgeblich sind ausschließlich die echte Architektur aus `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` (die 8 angehängten Kernpfade), [00-MASTER-ARCHITECTURE-PLAN.md](file:///c:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md), [72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md](file:///c:/Users/User/Desktop/Shadow1/docs/72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md) und [.agents/rules/00-shadow-workspace-brain.md](file:///c:/Users/User/Desktop/Shadow1/.agents/rules/00-shadow-workspace-brain.md).

---

## 1. Die komplette historische Architektur vom 30.10. (`Shadow1_FULL_BACKUP_20261030_PRE_REVERT`)

### 1.1 Die echte 5-Knoten-Topologie (`PRE_REVERT/rust_controller/src/cluster_coordinator.rs` & `WORKTREE_INDEX.json:814–821`)
Am 30.10.2026 gab es **keine VM 3** und keine fehlerhaften Python-Wrapper-Schleifen, sondern eine strikt typisierte 5-Knoten-Topologie, die von **Jetson Orin Nano** und **`rust_controller` / `src/sui_audit_workflow`** gesteuert wurde:

```mermaid
flowchart TB
    subgraph JETSON["1. Jetson Orin Nano (192.168.178.36:22 | 8 GB RAM + 15 GB Swap | 456 GB NVMe)"]
        J_RUST["shadow-rust-controller daemon --mode edge --poll-interval-secs 60 (PID 684804)"]
        J_EDGE["edge_memory/: jetson_shadow_daemon.py, kuzu_cpg_engine.py (< 5 ms),\npuma_symbolic_engine.py (move_rules.metta), graphnosis_engine.py,\nsophia_episodic_memory.py, cognee_ecl_feedback.py, sync_unified_multi_graph.py"]
    end

    subgraph PC["2. Ubuntu PC Master Graph Server (192.168.178.41:7687 | 14 GB RAM)"]
        NEO4J["Neo4j 5.26+ Dual-Graph Server (:7687 / :7474)\n+ Kùzu CPG + Reverse SSH Tunnels zu VM 1 & VM 2"]
    end

    subgraph VM1["3. GCP Spot VM 1: shadow-heavy-worker-spot (35.242.243.240 | 31 GB RAM + 15 GB Swap = 46 GB)"]
        BELOBOG["Belobog Native + Patched Crates (external_frameworks/belobog)\n+ movy-sui-stds Bytecode v6 (0x1..0x3) + 10 Oracles + FlashWrapper\n+ PARALLAX / sui-fork (:9000/:9002, 100 GB SSD)"]
    end

    subgraph VM2["4. GCP Spot VM 2: shadow-prover-worker-spot (35.246.204.23 | 15 GB RAM — STRICTLY NO BELOBOG)"]
        PROVERS["Asymptotic sui-prover v1.5.3 + Boogie 3.5.8 + Z3 + cvc5\n+ Movy (movy analysis Call/Type-Graph + trace-tx)\n+ Revela Decompiler + move-analyzer + rust_controller"]
    end

    subgraph WIN["5. Windows Host Control Plane (192.168.178.69)"]
        WORKFLOW["src/sui_audit_workflow/ (19 Module inkl. ADK 5-Store Pipeline, FastMCP, Z3 Prover)\n+ crates/ (16-Crate Workspace + 6 Adapters + 6 Agents)\n+ data/corpus/ (373.740 Raum + 12.458 Funktionen) + data/knowledge/"]
    end

    JETSON <-->|"Reverse SSH / Bolt :7687\nUCB1 Bandit + Kùzu W1..W10"| PC
    JETSON -->|"Steuert Missionen (796 Tripel)"| VM1
    JETSON -->|"Steuert formale Beweise & Graphen"| VM2
    VM2 -->|"movy analysis Call/Type-Graph +\nZ3/cvc5 SAT Counterexamples"| VM1
    VM1 -->|"Crashes & Fork-Replay"| PC
    WIN <-->|"MCP + BigQuery shadow_asi_arch"| PC
```

---

## 2. Forensischer Vergleich aller 8 angehängten Pfade aus `Shadow1_FULL_BACKUP_20261030_PRE_REVERT`

| # | Pfad in `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` | Was damals darin steckte & wie es funktionierte | Was im aktuellen `Shadow1` fehlte / verändert war | Status nach unserer Wiederherstellung |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **`src/sui_audit_workflow/`** (`19` Dateien) | • `adk_canonical_pipeline.py`: 5 strikte Parameterklassen & 5 isolierte Wissensspeicher (`dokuwissen`, `codewissen`, `laufzeitwissen`, `verifikationswissen`, `graphwissen`).<br>• `framework_execution_matrix.py`: Komplette On-Chain-Registry (`9` Protokolle, `4` Oracles) + `FRAMEWORK_EXECUTION_MATRIX` mit `oracle_hole` & `downstream_consumers`.<br>• `real_framework_runner.py`: Parst echte `.move`-Quellen aus `external_frameworks/belobog` & `sui-prover`, erkennt Hot-Potatoes (`no drop, no key, no store`) und beweist `checked_shlw` / NAVI in Z3.<br>• `triplet_matrix_and_control.py`: $\binom{30}{3}=4.060 \to 796$ Reduktion (`96 + 300 + 400`) + UCB1.<br>• `z3_formal_prover.py` & `mcp_server.py`. | In `mcp_server.py` fehlten 4 zentrale Diagnose-Tools (`inspect_framework_logic_graph`, `cognee_feedback_update`, `get_verified_bounty_candidates`, `get_live_vm_and_belobog_telemetry`), und `real_framework_runner.py` lief ins Leere, weil `external_frameworks/belobog` gelöscht war. | **Wiederhergestellt (`mcp_server.py` auf 867 Zeilen erweitert + `external_frameworks/belobog` wiederhergestellt).** |
| **2** | **`WORKTREE_INDEX.json`** (`824` Zeilen / `40,4 KB`) | Vollständiger Maschinen-Index über alle **7 Hauptmodule (`MOD-01` bis `MOD-07`)**: `rust_controller` (18 Dateien), `src/sui_audit_workflow` (16 Dateien), `cloud_platform` (8 Dienste inkl. `jetson_and_vm_edge_bridge.py`), `external_frameworks`, `packages`, `docs` (`01..27`), `crates` (16 Crates + 6 Adapters + 6 Agents + `.github/agents` + `azure/agent-definitions`) sowie `cluster_topology` (Ubuntu PC, Jetson PID 684804, VM1 31GB+15GB Swap, VM2 Prover). | War in `Shadow1` zwischenzeitlich auf **nur 40 Zeilen (`1.076 Bytes`)** zusammengestutzt! | **Wiederhergestellt & verlustfrei mit allen Docs (`01..72`) und Modulen auf `51,1 KB` zusammengeführt.** |
| **3** | **`crates/`** (`16` Crates + `adapters/` + `agents/`) | • `crates/property-backends/src/{compiler.rs, vm_cascade.rs}`: 5-Artefakt-Compiler mit `No-Silent-Drop`-Garantie + 4-Stufen-Kaskade (`Concolic Queue -> Movy LCOV Replay -> Sui Prover Z3/cvc5 -> PARALLAX Delta_accum`).<br>• `crates/validators/src/{anti_fp_gate.rs, continuous_falsification_loop.rs, seed_feedback.rs}`: `Z3SeedFeedbackTransmuter` wandelt Z3-Bitvektor-Modelle direkt in PTB-Seeds um.<br>• `adapters/{belobog, decompiler, rust-fuzz, sui-compiler, sui-prover, sui-simulation}`. | `adapters/belobog` fehlte; gleichzeitig lagen in `crates_movy_adapted/` nur flache `serde`-Wrapper ohne echte MoveVM/LibAFL-Bindung. | **`adapters/belobog` wiederhergestellt; alle 16 Workspace-Crates + 6 Adapters + 6 Agents vollständig vorhanden.** |
| **4** | **`external_frameworks/`** (`6` Repositories) | • **`belobog/`**: Komplettes Cargo-Workspace (`crates/belobog`, `crates/belobog-cli`, `crates/belobog-fork`, `crates/belobog-types`, `move/`, `test-data/` inkl. `overflow.move`, `overflow_oracle.move`, `mole_oracle.move`, `0x2.txt`) mit unseren 7 gepatchten Kernmodulen (`flash.rs`, `concolic.rs`, `executor.rs`, `meta.rs`, `object_sampler.rs`, `mutators/sequence.rs`, `solver.rs`, `graphql.rs`) und allen 10 Oracles.<br>• **`sui-prover/`**, **`cetus-clmm-interface/`**, **`deepbookv3/`**, **`integer-mate/`**, **`sui-lending-protocol/`**. | **`external_frameworks/belobog` war im aktuellen `Shadow1` komplett gelöscht!** | **`external_frameworks/belobog` vollständig (inkl. aller Nov-01..07 Patches aus `NOV07` und aller Move-Testdaten aus `PRE_REVERT`) wiederhergestellt.** |
| **5** | **`data/knowledge_stores/`** (`5` Stores) | Die 5 strikt getrennten Wissensspeicher (`dokuwissen`, `codewissen`, `laufzeitwissen`, `verifikationswissen`, `graphwissen`), gespeist aus den 12 Move-Invarianten-JSONs (`data/knowledge/seed/*.json`) und auf dem Jetson unter `/home/or/shadow1/data/knowledge_stores/` aktiv. | In `verifikationswissen` lagen 15 Dateien, die übrigen 4 Store-Ordner müssen synchron mit den Corpus-/Graph-Ankern gehalten werden. | **Alle 5 Store-Verzeichnisse und alle 12 Seed-Invarianten-JSONs + Manifest verifiziert.** |
| **6** | **`data/knowledge/`** (`20+` Dateien) | • `codex_cli_model_router_synthesis_artifact.json` (`10.076 B`): Echter Laufnachweis von `codex-cli 0.80.0` + Azure Model Router für `RANK_1_E1_X_F2_X_F1`.<br>• `codex_model_router_8_couplings_specs.json` (`63.436 B`): Alle 8 Cross-Protocol-Kopplungen (`COUPLING-01..08`) mit vollständigen 5-Artefakt-Kompilaten.<br>• `advanced_domain_catalog.json`, `sui_mainnet_live_registry.json`, `real_world_framework_capabilities.json`, `seed/*.json`. | `codex_cli_model_router_synthesis_artifact.json` war in `Shadow1` um **71 % gekürzt (`2.921 B` statt `10.076 B`)**; `codex_model_router_8_couplings_specs.json` war auf `57.056 B` gekürzt; `belobog_type_graph_v4.json` (`2,24 MB`), `movy_callgraph.dot`, `movy_typegraph.dot` und `domain_sources/*` fehlten! | **Alle gekürzten und fehlenden Dateien (`10.076 B` + `63.436 B` + `belobog_type_graph_v4.json` + `domain_sources/*` + `.dot`-Graphen + `shadow_kuzu_v4_db`) zu 100 % wiederhergestellt!** |
| **7** | **`data/corpus/`** (`8` Dateien, `51,6 MB`) | • `function_defect_eval_space_373740.jsonl.gz` (`373.740` Zeilen = `12.458` Funktionen $\times 30$ Defektklassen).<br>• `canonical_function_nodes_bulk.jsonl` (`2,90 MB`, `12.458` Move-Funktionen).<br>• `canonical_module_nodes_bulk.jsonl` (`323 KB`).<br>• `full_sui_move_security_corpus.jsonl` (`42,98 MB`).<br>• `live_sui_mainnet_normalized_modules.jsonl` (`1,45 MB`). | Lokal in `Shadow1/data/corpus/` exakt gleich groß vorhanden, **ABER auf `shadow-control` in `kuzu_db` war `MoveFunctionNode = 0` (`movy_sync_orchestrator_status.json`)**, weil die `12.458` Funktionen aus `canonical_function_nodes_bulk.jsonl` dort nicht in `MoveFunctionNode` geladen waren! | **Lokal 8/8 Corpus-Dateien verifiziert; in Phase 3 werden die `12.458` `MoveFunctionNode`-Einträge und `179` Contracts auf `shadow-control` in `kuzu_db` & `shadow_unified_graph.sqlite3` hydriert.** |
| **8** | **`rust_controller/`** (`21` Module) | Typisierter Rust-Kernel mit `cluster_coordinator.rs`, `vm_execution_bridge.rs`, `property_spec.rs`, `generated_invariants.rs`, `framework_adapters.rs`, `multi_protocol_aggregator.rs`, `parallax_fork.rs`, `dual_graph.rs`, `trigger_engine.rs`, `storage_router.rs`, `scheduler.rs`, `scheduler_mmode.rs`, `search_planner.rs`. | In `framework_adapters.rs`, `multi_protocol_aggregator.rs`, `parallax_fork.rs`, `dual_graph.rs` und `trigger_engine.rs` fehlten 18 zentrale Methoden (darunter `verified_mainnet_shared_objects`, `build_movy_autonomous_cli_args`, `CetusDynamicTickDecoder`, `NaviHealthFactorAnalyzer`, `DeepBookFlashLoanPtbBuilder`, `FullForkPtbVerifier`, `ingest_live_movy_crashes_and_oracles`, `query_d2_d5_c3_upgrade_bypass`). | **Alle 18 fehlenden Funktionen/Structs + Unit-Tests additiv wiederhergestellt (`143/143` lokale Cargo-Tests grün!).** |

---

## 3. Die 4 kritischen Laufzeit-Bugs auf `shadow-control` (Aufgedeckt durch Vergleich mit `PRE_REVERT` & `docs/72`)

Durch die Inspektion von `/mnt/disks/shadow-data/movy_dual_solver_sync_orchestrator.py` und `/mnt/disks/shadow-data/movy_runs/movy_sync_orchestrator_status.json` (`task-3634` & `task-3640`) haben wir genau gefunden, warum die VM aktuell trotz laufender Prozesse gedrosselt war:

1. **Bug A — Der `tokens[1]` `--objects` Truncation-Bug in `movy_dual_solver_sync_orchestrator.py` (Zeilen 355–363):**
   - In `/mnt/disks/shadow-data/movy_runs/movy_cli_objects_args.txt` (`21.706 Bytes`) liegen alle geernteten Mainnet Shared Objects (`--objects 0x... --objects 0x...`) samt `-g --graphql-deployment`.
   - Doch `get_harvested_onchain_args()` führte Folgendes aus:
     ```python
     idx = content.find("--objects")
     tokens = content[idx:].split()
     objects_val = tokens[1]
     objects_arg = f"--objects {objects_val}"
     ```
   - **Folge:** Von über **300 geernteten Shared Objects (`21,7 KB`)** wurde **nur das allererste Objekt (`tokens[1]`)** übergeben und `-g --graphql-deployment` komplett abgeschnitten! Dadurch lief `cetus_clmm` mit `corpus: 1, code-fb: 1/16384 (0%)` ohne echte Pool-Objekte!
2. **Bug B — Geschrumpfte `shadow_unified_graph.sqlite3` (`12` statt `179` Contracts, `19` statt `1.824` Funktionen):**
   - Laut `docs/72` §1.8 und `docs/64` §2 enthielt `/mnt/disks/shadow-data/movy_runs/shadow_unified_graph.sqlite3` **`179` Contracts / `173` Module, `1.824` Funktionen, `3.253` Calls und `301` Structs** aus `movy analysis export-repo-info` über alle echten DeFi-Repositories (`deepbookv3`, `scallop_protocol`, `x_oracle`, `cetus_clmm`, `sui-lending-protocol`).
   - Aktuell meldet `movy_sync_orchestrator_status.json` nur **`"contracts": 12, "functions": 19, "calls": 37, "structs": 9`**, weil nur ein einzelnes Kleinpaket exportiert wurde!
3. **Bug C — `"kuzu_db:MoveFunctionNode": 0` in Kùzu L2:**
   - In `movy_sync_orchestrator_status.json` steht `"kuzu_db:MoveFunctionNode": 0`, weil die `12.458` kanonischen Move-Funktionen aus `data/corpus/canonical_function_nodes_bulk.jsonl` nicht in die Tabelle `MoveFunctionNode` von `kuzu_db` geladen wurden.
4. **Bug D — `TARGET_COMMANDS` nutzte lokale `_defensive_audit`-Mocks statt der echten `external_frameworks` & Mainnet-Onchain-Pakete:**
   - `navi_prime` und `suilend` liefen auf `/mnt/disks/shadow-data/move_targets/{navi_prime_defensive_audit,suilend_defensive_audit}`, wodurch tausende Kalibrierungs-Crashes (`suilend_isolated::movy_post_*`) statt echter Mainnet-DeFi-Pfadinversionen entstanden.

---

## 4. Aktionsplan zur vollständigen Behebung (Ohne fehlerhafte Alt-Skripte)

### Phase 1 & 2 (Lokal in `c:\Users\User\Desktop\Shadow1` — BEREITS ABGESCHLOSSEN & GETESTET)
- [x] Wiederherstellung aller 30 fehlenden Docs (`docs/70..72`, `SHADOW_MULTI_TIER_PIPELINE...`, `SHADOW_SYSTEM_RESTORATION...`, `SWARM_ZERO_SHOT_BOOTSTRAP.md`), Packages (`shadow_canary_pkg`, `suilend_defensive_audit`), Skripte, Typgraphen (`belobog_type_graph_v4.json`, `movy_callgraph.dot`, `movy_typegraph.dot`), `domain_sources/*`, `shadow_kuzu_v4_db`, `cognee_feedback.json` (292 Insights) und `WORKTREE_INDEX.json`.
- [x] Wiederherstellung der ungekürzten `codex_cli_model_router_synthesis_artifact.json` (`10.076 B`) und `codex_model_router_8_couplings_specs.json` (`63.436 B`) sowie `external_frameworks/belobog` und `adapters/belobog` aus `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` / `NOV07`.
- [x] Additive Wiederherstellung aller 18 fehlenden Funktionen/Structs in `rust_controller/src/{framework_adapters.rs, multi_protocol_aggregator.rs, parallax_fork.rs, dual_graph.rs, trigger_engine.rs, property_spec.rs, generated_invariants.rs, vm_execution_bridge.rs, main.rs}` und der 4 fehlenden MCP-Tools in `src/sui_audit_workflow/mcp_server.py`.
- [x] Verifiziert mit **`143/143` grünen Cargo-Tests** lokal (`45` lib + `4` bin + `94` integration tests) und `py_compile` auf `mcp_server.py`.

### Phase 3 (Auf `shadow-control` — OHNE `stage3-5` / `highcluster` / `belobog_to_z3_closed_loop_bridge`)
1. **Synchronisation des vervollständigten `rust_controller` nach `shadow-control` & Release-Build:**
   - Upload der aktualisierten `rust_controller/src/*.rs`-Dateien nach `/mnt/disks/shadow-data/Shadow1/rust_controller/src/`, Kompilierung von `/usr/local/bin/shadow-rust-controller` und Ausführung aller Workspace-Tests.
2. **Vollständige Re-Hydrierung von `shadow_unified_graph.sqlite3` via `movy analysis export-repo-info`:**
   - Ausführung von `/usr/local/bin/movy analysis export-repo-info` über alle echten DeFi-Packages (`external_frameworks/deepbookv3`, `external_frameworks/cetus-clmm-interface`, `external_frameworks/integer-mate`, `external_frameworks/sui-lending-protocol`, `/mnt/disks/shadow-data/move_targets/scallop_protocol`, `/mnt/disks/shadow-data/move_targets/x_oracle`), sodass `shadow_unified_graph.sqlite3` wieder **`170+` Contracts/Module, `1.800+` Funktionen und `3.200+` Call-Edges** enthält.
3. **Hydrierung von `MoveFunctionNode` in `kuzu_db` aus `data/corpus/canonical_function_nodes_bulk.jsonl`:**
   - Laden der `12.458` kanonischen Move-Funktionen aus `canonical_function_nodes_bulk.jsonl` in `kuzu_db:MoveFunctionNode` (`0 -> 12.458`) und Synchronisation mit Neo4j (`:7687`).
4. **Fix des `--objects` `tokens[1]`-Truncation-Bugs in `movy_dual_solver_sync_orchestrator.py`:**
   - Reparatur von `get_harvested_onchain_args()`, sodass **alle** `--objects 0x...`-Paare aus `movy_cli_objects_args.txt` sowie die kanonischen Root-Shared-Objects aus `docs/72` §2 (Cetus Pools & GlobalConfig, Scallop Market & Version, Suilend LendingMarket, NAVI Storage, DeepBook Registry & Pool, Pyth State, Clock `0x6`) vollständig übergeben werden (strikt ohne `-f` / `--force-removal`!).

### Phase 4 (Kanonische Pflicht-Updates gemäß Regel 1)
- Aktualisierung von `docs/progress.json`, `docs/system-context.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `docs/00-EDITOR-HANDOFF.md`, `WORKTREE_INDEX.json` und Validierung per `python -m json.tool` + `git status`.

---

## Kapitel 30: Plan v12.3 — `external_frameworks/belobog/crates` × `external_frameworks/movy/crates` × `Shadow1/crates` × `crates_movy_adapted` (Abgleich mit `00-MASTER`, `docs/000`, `docs/09`, `docs/68`, `docs/69`, `docs/72`)

> [!IMPORTANT]
> **Schonungslose Diagnose & Beantwortung deiner Kernfrage:**
> Du hattest mit deiner Beobachtung **zu 100 % recht**:
> 1. In `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` und `NOV07` waren in **`external_frameworks/belobog/crates/`** alle Crates (`flash.rs`, `concolic.rs`, `executor.rs`, `meta.rs`, `metrics.rs`, `object_sampler.rs`, `solver.rs`, `mutators/sequence.rs`, `operations/fuzz.rs`, `oracles/*`, `belobog-fork/src/*`) mit **echtem MoveVM-, LibAFL-, BackingStore- und Z3-Code** tiefgreifend überarbeitet.
> 2. Als später auf Movy umgestellt wurde, wurden diese überarbeiteten Crate-Funktionen **NICHT vollständig in die echten Movy-Crates (`external_frameworks/movy/crates/`) übernommen**! Stattdessen wurde ein separater Ordner **`crates_movy_adapted/`** (`movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_graph`, `movy_adapter_oracles`, `movy_adapter_orchestrator`, `movy_adapter_sequence`, `movy_adapter_smt`) angelegt, dessen `Cargo.toml`-Dateien **nur `serde` importieren** und **überhaupt nicht in die `/usr/local/bin/movy`-Binary hineinkompiliert sind**!
> 3. Schlimmer noch: Direkt im echten Movy-Quellcode auf `shadow-control` (`/mnt/disks/shadow-data/upstream_frameworks/movy/crates/`) wurden der Cache/GraphQL-Store (`if false && self.graphql` $\to$ `EmptyStore` in `crates/movy/src/sui/fuzz.rs:375`) und der `FlashWrapper` (`crates/movy-fuzz/src/operations/sui_fuzz.rs:162–202` mit `//` auskommentiert) abgeschaltet, `RocksCachedStore` (`crates/movy-sui/src/database/file.rs`) nie in `fuzz.rs` verdrahtet und die `queue/` beim Start durch einen fehlerhaften Migrationsblock (`sui_fuzz.rs:91–115`) geleert!

---

## 1. Code-Beweis: Die 4 Crate-Welten im direkten Zeilenvergleich (`00-MASTER`, `docs/000`, `docs/09`, `docs/68`, `docs/72`)

### 1.1 `external_frameworks/belobog/crates/` vs. `external_frameworks/movy/crates/` vs. `crates_movy_adapted/`

| Subsystem / Funktion | `external_frameworks/belobog/crates/` (Damals echt im Binary kompiliert!) | `external_frameworks/movy/crates/` (Aktueller Ist-Zustand im Movy-Quellcode) | `crates_movy_adapted/` (Warum die Adapter keinen Durchsatz brachten) |
| :--- | :--- | :--- | :--- |
| **1. Persistent Cache / RocksDB / Dynamic Fields** | **`belobog-fork/src/{cache.rs, db.rs, file.rs, graphql.rs}` (`116 KB`) + `object_sampler.rs` (`42,2 KB`):**<br>Echter `MDBXCachedStore` + `load_pkg_from_local_cache()` (`sui_rpc_cache.json`) + Dynamic Field Harvester (`0x2::dynamic_field`, `Table`, `Bag`). | **`movy-sui/src/database/{file.rs, cache.rs, graphql.rs}`:**<br>`RocksCachedStore` (Zstd-RocksDB) existiert in `file.rs`, ist aber in `crates/movy/src/sui/fuzz.rs:375` **nicht eingebunden**! Dort steht:<br>`let inner = if false && self.graphql { ... } else { TrivialBackStore::T2(EmptyStore) };`<br>$\implies$ **Jeder Dynamic-Field-Zugriff außerhalb von `env.bin` landet in `EmptyStore` (`None`)!** | **`movy_adapter_dof/src/lib.rs` (`5,9 KB`):**<br>Nur ein isoliertes `serde`-Struct ohne `sui_types::storage::BackingStore` und **nicht** mit `movy` verlinkt. |
| **2. Multi-Protokoll Flash-Loans (`FlashWrapper`)** | **`belobog/src/flash.rs` (`25.760 B`):**<br>Echter `ProgrammableTransactionBuilder` + `BackingStore`-Unpacker (`cetus_from_store`, `nemo_from_store`, `deepbook`, `scallop`, `navi`), der Pool-Objekte liest und `borrow -> [PTB] -> repay_split_coin` direkt in `ptb.commands` einbaut. | **`movy-fuzz/src/flash.rs` (`8.871 B`) + `sui_fuzz.rs:162–202`:**<br>In `sui_fuzz.rs:162–202` ist der gesamte Block `// if let Some(flash) = &self.flash { ... }` **mit `//` auskommentiert**! `SequenceMutator` läuft ohne aktives Flash-Sandwiching! | **`movy_adapter_flash/src/lib.rs` (`10,5 KB`):**<br>Erzeugt nur `Vec<String>`-Beschreibungen (`FlashPtbStep`), wird von `movy-fuzz` **nirgends aufgerufen**. |
| **3. Millionen/Milliarden Instruktionen Zähler (`on_pc` & `eval.jsonl`)** | **`belobog/src/metrics.rs` (`6.597 B`) + `operations/fuzz.rs` (`29.884 B`):**<br>`EvaluationMetrics::on_pc()` zählt **jeden MoveVM-Bytecode-Opcode (`self.instructions_sum += 1`)** und schreibt alle 10 Zyklen `eval.jsonl` (`38,11 Mrd. Instruktionen`). | **`movy-fuzz/src/executor.rs` (`10.136 B`):**<br>**Besitzt gar keine `metrics.rs` und kein `eval.jsonl`!** Zählt nur Transaktionen (`state.executions_mut().add_assign(1)`), aber **keine MoveVM-Instruktionen (`instructions_sum`)**! | Kein Adapter vorhanden. |
| **4. PTB Sequence-Mutator & 1:1 Hot-Potato-Bijection** | **`belobog/src/mutators/sequence.rs` (`41.755 B`) + `meta.rs` (`37.088 B`):**<br>Volle `producing_graph` / `consuming_graph`-Auflösung über 10–15 PTB-Kommandos mit `Result(i) -> Argument(j)`-Forwarding. | **`movy-fuzz/src/mutators/sequence.rs` (`18.939 B`) + `meta.rs` (`28.688 B`):**<br>Hat Basis-Typgraph, aber ihm fehlen über `22 KB` unserer erweiterten Multi-Hop-/Pyth-Prefix-Mutationslogik aus Belobog. | **`movy_adapter_sequence/src/lib.rs` (`9,3 KB`):**<br>Enthält Pyth 4-Step VAA Prefix als String-Vorlage, ist aber **nicht** in `movy-fuzz/src/mutators/sequence.rs` einkompiliert. |
| **5. Queue- & Corpus-Seed-Loader beim Start** | **`belobog/src/operations/fuzz.rs`:**<br>Lädt alle vorhandenen Queue-Seeds + Z3-SAT-Seeds direkt in den LibAFL-Corpus. | **`movy-fuzz/src/operations/sui_fuzz.rs:91–122` (Kaputter Patch auf VM!):**<br>Kopiert beim Start Dateien aus `queue/` nach `corpus/migrated_*`, **löscht danach alle Dateien in `queue/` (`std::fs::remove_file`)**, öffnet dann `InMemoryOnDiskCorpus::new(output.join("queue"))` auf dem leeren Ordner und bricht das Laden aus `corpus/` bei `loaded_seeds >= 128` ab! | **`movy_adapter_orchestrator` (`11,4 KB`):**<br>Nicht im Binary eingebunden. |
| **6. Concolic Z3/cvc5 Solver & 10 Bytecode-Oracles** | **`belobog/src/concolic.rs` (`48.943 B`) + `solver.rs` (`10.486 B`) + `oracles/*` (`10` Oracles):**<br>16 GB Z3 Arena + Panic-Fix bei Referenz-/Struct-Parametern + alle 10 Oracles aktiv ohne `-n`. | **`movy-replay/src/tracer/concolic.rs` + `movy-fuzz/src/solver.rs` (`9.783 B`) + `oracles/sui/*` (`7` Oracles):**<br>In lokalen Quellen (`external_frameworks/movy/crates/movy-fuzz/src/solver.rs:114`) steht noch `panic!("Unsupported argument type")` (auf VM bereits gepatcht); `UncheckedReturnOracle` liegt nur in `movy-static-analysis`, nicht im Laufzeit-Interpreter. | **`movy_adapter_smt` (`7,0 KB`) & `movy_adapter_oracles` (`4,8 KB`):**<br>Nur externe Hilfsstrukturen, nicht in `movy-fuzz` verlinkt. |

---

### 1.2 Was im Workspace-Ordner `Shadow1/crates/` (16 Crates + 6 Adapters + 6 Agents) vs. `external_frameworks/` lag
In `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` und `docs/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md` besteht die Gesamtarchitektur aus **3 klar getrennten Ebenen** (die niemals durch flache Dummy-Adapter vermischt werden dürfen):
1. **Ebene 1 — `external_frameworks/` (Die echten C++/Rust/Move-Engines):**
   - [external_frameworks/movy](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/movy) (`BitsLabSec/movy`, 10 Workspace-Crates / 20 logische Module: `movy`, `movy-fuzz`, `movy-replay`, `movy-sui`, `movy-sui-stds`, `movy-analysis`, `movy-static-analysis`, `movy-types`, `movy-aptos`, `movy-fork-tests`).
   - [external_frameworks/belobog](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog) (`abortfuzz/belobog` + unsere 7 großen MoveVM-Patches in `crates/belobog`, `crates/belobog-fork`, `crates/belobog-cli`, `crates/belobog-types`).
   - [external_frameworks/sui-prover](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/sui-prover) (Asymptotic `sui-prover` v1.5.3 + Boogie-Backend + `sui-specs`).
   - Die echten DeFi-Ziel-Repositories: [external_frameworks/cetus-clmm-interface](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/cetus-clmm-interface), [external_frameworks/deepbookv3](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/deepbookv3), [external_frameworks/integer-mate](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/integer-mate), [external_frameworks/sui-lending-protocol](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/sui-lending-protocol) (plus auf der VM `/mnt/disks/shadow-data/upstream_frameworks/{skry, sui-revela, cvl-move-proto, ityfuzz, Sui_Move_to_Knowledge_Graph}`).
   - *(Hinweis: Sowohl `external_frameworks/belobog` als auch `external_frameworks/movy` fehlten in `Shadow1/external_frameworks/` und wurden von uns bereits vollständig wiederhergestellt!)*
2. **Ebene 2 — `Shadow1/crates/` + `adapters/` + `agents/` (Die 16 kanonischen SHADOW-Crates aus `00-MASTER` §3 & `docs/06`):**
   - `domain`, `campaign-controller`, `capability-registry`, `scheduler` (`DiscountedUcb1Scheduler` $\gamma=0{,}95$), `graph-model`, `graph-store` (`DatalogEdgeKind` 8 Kanten + Kùzu/Neo4j/Spanner Router), `graph-projection`, `property-model`, `property-backends` (`compiler.rs` + `vm_cascade.rs` mit `execute_cascade_movy_sovereign`), `search-planner`, `context-builder`, `model-router`, `evidence-store`, `validators` (`anti_fp_gate.rs`, `continuous_falsification_loop.rs`, `seed_feedback.rs` `Z3SeedFeedbackTransmuter`), `replay`, `observability`.
   - Plus `adapters/{belobog, decompiler, rust-fuzz, sui-compiler, sui-prover, sui-simulation}` und `agents/{planner, specification-author, framework-specialist, skeptic, maintenance, domain-curator}`.
3. **Ebene 3 — `Shadow1/rust_controller/` + `src/sui_audit_workflow/` + `edge_memory/` (Der 24/7 Steuer- & Kognitions-Regelkreis):**
   - `rust_controller` (22 Module inkl. `cluster_coordinator.rs`, `vm_execution_bridge.rs`, `property_spec.rs`, `generated_invariants.rs`, `framework_adapters.rs`, `multi_protocol_aggregator.rs`, `storage_router.rs`).
   - `src/sui_audit_workflow/` (19 Python-Module inkl. `adk_canonical_pipeline.py` mit den 5 isolierten Wissensspeichern, `framework_execution_matrix.py`, `real_framework_runner.py`, `triplet_matrix_and_control.py`, `z3_formal_prover.py`, `mcp_server.py`).
   - `edge_memory/` (Jetson Orin Nano Kùzu CPG `< 5 ms`, PUMA MeTTa, Graphnosis, Sophia III SQLite, Cognee ECL).

---

## 2. Klare Antwort auf deine Frage: Belobog mit Movy-Funktionen starten ODER Movy mit den Belobog-Crates voll integrieren?

```mermaid
flowchart LR
    subgraph BELO["Unsere 7 überarbeiteten Belobog-Crates\n(external_frameworks/belobog/crates/)"]
        B1["1. flash.rs (25,7 KB):\nEchter PTB-Builder + BackingStore\nfür Cetus, DeepBook, Scallop, NAVI"]
        B2["2. metrics.rs (6,6 KB):\nEvaluationMetrics::on_pc()\ninstructions_sum += 1 -> eval.jsonl"]
        B3["3. belobog-fork (116 KB) + object_sampler.rs:\nPersistenter Disk/RAM-Store +\nDynamic Field (Table/Bag) Harvester"]
        B4["4. sequence.rs (41,7 KB) + meta.rs:\n1:1 Hot-Potato Consumer-Auto-Append\n+ Pyth 4-Step VAA Prefix"]
        B5["5. solver.rs + concolic.rs:\n16 GB Z3 QF_BV Arena +\nNon-Numeric Reference Skip"]
        B6["6. oracles/* (10 Oracles):\nInkl. UncheckedReturnOracle +\nBackward-Branch InfiniteLoopOracle"]
    end

    subgraph MOVY_CORE["Echte In-Tree-Integration in Movy v0.0.4\n(external_frameworks/movy/crates/ -> /usr/local/bin/movy)"]
        M1["crates/movy-fuzz/src/flash.rs +\noperations/sui_fuzz.rs:162-206 AKTIVIERT"]
        M2["crates/movy-fuzz/src/metrics.rs NEU +\nexecutor.rs on_pc() -> eval.jsonl"]
        M3["crates/movy/src/sui/fuzz.rs:375 FIX:\nRocksCachedStore (file.rs) + GraphQlDatabase\nstatt if false && self.graphql (EmptyStore!)"]
        M4["crates/movy-fuzz/src/mutators/sequence.rs:\nHot-Potato Bijection + Pyth Prefix +\nsui_fuzz.rs:91 Queue-Wipe entfernt"]
        M5["crates/movy-fuzz/src/solver.rs +\noracles/sui/: Alle Oracles + TreeTracer"]
    end

    B1 ==> M1
    B2 ==> M2
    B3 ==> M3
    B4 ==> M4
    B5 ==> M5
    B6 ==> M5
```

### Warum wir die 6 überarbeiteten Belobog-Crate-Module zu 100 % direkt in `movy/crates/` einkompilieren können (und warum das noch stärker ist als Belobog allein):
1. **Gleiche Code-Basis (`MoveBit / BitsLabSec`):**
   `abortfuzz/belobog` und `BitsLabSec/movy` teilen sich nahezu identische Rust-Typen (`FuzzMetadata`, `SequenceMutator`, `ArgMutator`, `FlashWrapper`, `FlashProvider`, `CachedStore`, `ConcolicState`, `SuiGeneralOracle`). Deshalb lassen sich unsere überarbeiteten Rust-Funktionen aus `external_frameworks/belobog/crates/belobog/src/` **1:1 direkt in `upstream_frameworks/movy/crates/` (`movy-fuzz`, `movy-sui`, `movy-replay`, `movy`) einbauen und mit `cargo build --release` in `/usr/local/bin/movy` kompilieren** — ganz ohne wirkungslose Neben-Adapter (`crates_movy_adapted`)!
2. **Was Movy nach dieser echten In-Tree-Integration zusätzlich hat, was Belobog fehlte:**
   - **Strukturierte JSON- & Trace-Ausgaben (`eval.jsonl` + `TreeTracer` + `TestRunReport`):** Durch den Einbau von Belobogs `EvaluationMetrics` (`metrics.rs`) schreibt Movy exakt dieselbe **`eval.jsonl` (mit `instructions_sum`, `seeds_counts`, `abort_seeds`, `modules_coverage`)** wie Belobog, liefert aber zusätzlich über `TreeTracer` (`movy sui replay-seed --trace`, `movy sui fuzz-one --trace`) den kompletten hierarchischen Opcode- und Funktions-Calltree!
   - **Kein 100-MB-Checkpoint-Deserialisierungs-Hänger:** Movy lädt `env.bin` (`184 MB`) + `fuzz_meta.json` (`649 MB`) in `< 2 Sekunden` per `BufReader` in den RAM und löst fehlende Dynamic Fields über `RocksCachedStore` (`--cache-db /dev/shm/movy_rocks_cache`) + Pure-gRPC (`quicknode,none,https://fullnode.mainnet.sui.io:443`) + `GraphQlDatabase` auf.
   - **Direkter SQLite-/Kùzu-Export (`movy analysis export-repo-info`):** Speist alle `179` Contracts, `1.824` Funktionen und `3.253` Call-Kanten direkt in `shadow_unified_graph.sqlite3` und Kùzu L2 (`W1`–`W10`) ein.
   - **Multi-Transaktions- & Multi-Epochen-Cheats (`CheatScenario`):** Über `crates/movy-sui/src/cheats/scenario.rs` (`next_tx`, `later_epoch`, `take_shared`) kann Movy auch Cross-Epoch-Exploits ($\Delta t_2 \dots \Delta t_5$) ausführen.

---

## 3. Der konkrete 6-Punkte-In-Tree-Integrationsplan für Movy & die Gesamtarchitektur

### Schritt 1: Echte In-Tree-Integration der Belobog-Crates in `external_frameworks/movy/crates/` (Lokal & auf `shadow-control` `/mnt/disks/shadow-data/upstream_frameworks/movy/crates/`)
1. **Fix 1 — Cache, `RocksCachedStore` & `GraphQlDatabase` in `crates/movy/src/sui/fuzz.rs` wieder einschalten:**
   - Entfernen der Blockade `if false && self.graphql` in `crates/movy/src/sui/fuzz.rs:375`!
   - Wenn `self.graphql` (`-g`) gesetzt ist, wird `TrivialBackStore::T1(GraphQlDatabase::new_mystens(meta.checkpoint))` (bzw. `RocksCachedStore` aus `crates/movy-sui/src/database/file.rs` über `/dev/shm/movy_rocks_cache`) unter `CachedStore` gehängt, sodass **jedes Dynamic Field (`Table`, `Bag`, CLMM Tick, Obligation)** bei einem Cache-Miss sofort aufgelöst und im `CachedStore` persistiert wird, statt an `EmptyStore` zu scheitern!
2. **Fix 2 — `EvaluationMetrics` (`instructions_sum` & `eval.jsonl`) aus `belobog/src/metrics.rs` direkt in `movy-fuzz` einbauen:**
   - Portierung von `EvaluationMetrics` (`instructions_sum`, `seeds_counts`, `abort_seeds`, `cycle`, `append_jsonl("eval.jsonl")`) nach `crates/movy-fuzz/src/operations/sui_fuzz.rs` & `executor.rs`:
     - In `SuiFuzzExecutor::run_target` wird die Anzahl der im `SuiFuzzTracer` / `TreeTracer` ausgeführten Bytecode-Instruktionen (`instructions_sum += executed_opcodes`) sowie `seeds_counts` und `abort_seeds` exakt hochgezählt.
     - Alle 10 Zyklen schreibt `sui_fuzz.rs` automatisch eine JSON-Zeile in `<output_dir>/eval.jsonl` — **100 % kompatibel mit Belobogs `eval.jsonl`-Format (`instructions_sum`, `cycle`, `seeds_counts`, `abort_seeds`)**!
3. **Fix 3 — Queue-Wipe-Bug in `crates/movy-fuzz/src/operations/sui_fuzz.rs:91–125` entfernen:**
   - Entfernen des destruktiven `std::fs::remove_file(&p)`-Blocks in `sui_fuzz.rs:110–112`, der beim Start alle Seeds aus `queue/` gelöscht hat, und Aufheben des künstlichen `loaded_seeds >= 128`-Limits, damit alle vorhandenen Queue-Seeds und alle injizierten Z3/cvc5-Boundary-Seeds vollständig geladen werden!
4. **Fix 4 — `FlashWrapper` in `crates/movy-fuzz/src/flash.rs` & `sui_fuzz.rs:162–202` aktivieren:**
   - Einkommentieren und Verdrahten der Flash-Seed-Initialisierung in `sui_fuzz.rs` sowie Vervollständigung der 5 DeFi-Protokolle (`Cetus`, `DeepBookV3`, `Scallop`, `Navi`, `Suilend`) mit echten PTB-Borrow/Repay-Kommandos in `crates/movy-fuzz/src/flash.rs`.
5. **Fix 5 — `solver.rs` Panic-Fix & `UncheckedReturnOracle` / `InfiniteLoopOracle` Kalibrierung in `movy-fuzz`:**
   - Synchronisation des Panic-Fixes (`_ => continue` statt `panic!("Unsupported argument type")`) in `external_frameworks/movy/crates/movy-fuzz/src/solver.rs` (lokal & VM), Aktivierung aller Bytecode-Oracles im Laufzeit-Executor und Neubau von `/usr/local/bin/movy` per `cargo build --release`.

### Schritt 2: Reparatur der 4 Datenfluss- & Graph-Brücken auf `shadow-control` (Ohne fehlerhafte Alt-Skripte)
1. **Fix des `tokens[1]` `--objects` Truncation-Bugs in `/mnt/disks/shadow-data/movy_dual_solver_sync_orchestrator.py`:**
   - Übergabe **aller** `--objects 0x...`-Argumente aus `movy_cli_objects_args.txt` (`21,7 KB`) sowie der kanonischen Root Shared Object IDs aus `docs/72` §2 und `-g --graphql-deployment`.
2. **Vollständige Re-Hydrierung von `shadow_unified_graph.sqlite3` (`12 -> 179` Contracts, `19 -> 1.824` Funktionen):**
   - Ausführung von `/usr/local/bin/movy analysis export-repo-info` über alle echten Move-Repositories (`external_frameworks/deepbookv3`, `cetus-clmm-interface`, `integer-mate`, `sui-lending-protocol`, `scallop_protocol`, `x_oracle`).
3. **Hydrierung von `kuzu_db:MoveFunctionNode` (`0 -> 12.458` Funktionen):**
   - Laden aller `12.458` Funktionen aus `data/corpus/canonical_function_nodes_bulk.jsonl` in `kuzu_db` und Synchronisation mit Neo4j (`:7687`).
4. **Synchronisation & Release-Build von `shadow-rust-controller` auf `shadow-control`:**
   - Upload der lokal bereits getesteten (`143/143` grünen) `rust_controller/src/*.rs`-Dateien und Build nach `/usr/local/bin/shadow-rust-controller`.

---

### § 30.4 Verifizierter Ausführungs- & Abnahmestatus (Phasen 1 bis 4 abgeschlossen am 16.11.2026)

Kanonischer Verifikationsbericht: [v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json](file:///c:/Users/User/Desktop/Shadow1/docs/reports/v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json)

### Phase 1 (`Hydrogen-2` `ce963e15` & `Hydrogen-1` `96824026`): In-Tree Movy v0.0.4 Crate-Integration & Release-Build (`ABGESCHLOSSEN`)
1. **`crates/movy/src/sui/fuzz.rs`:** `let inner = if false && self.graphql` $\to$ `let inner = if self.graphql` repariert; `GraphQlDatabase::new_mystens(meta.checkpoint)` unter `CachedStore` aktiv.
2. **`crates/movy-fuzz/src/operations/sui_fuzz.rs`:** Destruktives `std::fs::remove_file(&p)` auf `queue/` entfernt, Seed-Cap von `128` auf `2048` erhöht (**`5.081` aktive Queue-Seeds** über alle 8 Targets erhalten) und `catch_unwind` ergänzt.
3. **`crates/movy-fuzz/src/operations/sui_fuzz.rs` (`EvaluationMetrics`):** Belobog-Telemetrie (`instructions_sum`, `seeds_counts`, `abort_seeds`, `crashes_count`, `cycle`, `timestamp`) direkt in-tree integriert; schreibt alle 10 Zyklen live nach `<output_dir>/eval.jsonl` und `eval.json` (z. B. `x_oracle`: `77.496` `instructions_sum` bei Zyklus `79.530`, `2.049` Seeds; `suilend`: `79` Crashes; `triplet2`: `27` Crashes).
4. **`crates/movy-fuzz/src/solver.rs`, `infinite_loop.rs` & `flash.rs`:** Zero-Panic Solver-Patch mit adaptivem 1000ms/5000ms Timeout, Backward-Branch-Check (`*target <= pc`) & Standard-Collection-Filter sowie 5-Venue `FlashWrapper` (`Cetus`, `DeepBookV3`, `Scallop`, `Navi`, `Suilend`) + Pyth Pull-Oracle PTB Prefix synchronisiert.
5. **Compiler- & Unit-Test-Beweis auf `shadow-control`:** `cargo build --release -p movy` (`0` Errors, `125 MB` Binary nach `/usr/local/bin/movy` und `/mnt/disks/shadow-data/bin/movy` installiert), `cargo test --release -p movy` (`3/3` grün), `cargo test --release -p movy-fuzz` (`grün`).

### Phase 2 (`Hydrogen-3` `e995fb1f`): Orchestrator `--objects`, Knowdit SQLite & Kùzu L2 Hydration (`ABGESCHLOSSEN`)
1. **Bug A Fix ([movy_dual_solver_sync_orchestrator.py](file:///c:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py)):** `tokens[1]`-Truncation-Bug behoben; übergibt alle **`280` On-Chain Object IDs** aus `movy_cli_objects_args.txt` + `10` `CANONICAL_ROOT_OBJECTS` (`290` Objekte gesamt) + `-g --graphql-deployment` (ohne `-f`).
2. **Bug B Fix (`shadow_unified_graph.sqlite3`):** Alle 6 Knowdit-Protokoll-DBs mit Foreign-Key-Remapping konsolidiert: **`179` Contracts | `1.824` Functions | `3.253` Calls | `308` Structs** und nach Neo4j L3 synchronisiert (**`9.751` Nodes | `17.402` Relationships**).
3. **Bug C Fix (`kuzu_db` & `kuzu_l2_db`):** Alle **`12.436` kanonischen Move-Funktionen** aus [canonical_function_nodes_bulk.jsonl](file:///c:/Users/User/Desktop/Shadow1/data/corpus/canonical_function_nodes_bulk.jsonl) in `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` und `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` geladen (`MATCH (n:MoveFunctionNode) RETURN count(n);` $\to$ `12.436`).
4. **Rust-Controller Sync & Tests:** Lokal `78/78` (Root Workspace) + `22/22` (`crates_movy_adapted`) + `143/143` (`rust_controller`) = **`243/243` Tests grün**; auf `shadow-control` `rust_controller` **`146/146` Tests grün** und Release-Binary nach `/usr/local/bin/shadow-rust-controller` (`8,70 MB`) installiert.

### Phase 3 (`Hydrogen-3` `e995fb1f` & `Hydrogen-1` `96824026`): Live Crash-Replay & Multi-Framework-Beweis (`ABGESCHLOSSEN`)
1. **Live Crash-Replay (`movy sui replay-seed --trace`):**
   - `cetus_clmm/output_latest/crashes/0.json`: Reproduziert `MoveAbort` in `0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::config::delete_fee_tier` (Instruction 11, Abort Code `2`) — klassifiziert als **`PRODUCTION_MAINNET_DEFI`**.
   - `deepbook/output_latest/crashes/0.json`: Reproduziert `MoveAbort` in `0x2c8d603bcab589f9125da004864c72d9ce46b577f458abc080884bd17e8b43bf::pool::load_inner_mut` (Instruction 15, Abort Code `12` via `borrow_flashloan_base`) — klassifiziert als **`PRODUCTION_MAINNET_DEFI`**.
   - Strikt getrennt von `CALIBRATION_HARNESS` (`suilend_isolated`).
2. **Dual-Solver 256-Bit `QF_BV` (`Z3` & `cvc5`):** Alle 4 Theoreme in [data/verification/smt2](file:///c:/Users/User/Desktop/Shadow1/data/verification/smt2) (`dom_suilend_flashloan_risk.smt2`, `dom_suilend_invariant.smt2`, `dom_suilend_obligation_borrow.smt2`, `dom_suilend_reserve_update.smt2`) von Z3 und cvc5 übereinstimmend mit **`sat` (Exit Code `0`)** bewiesen.
3. **Asymptotic `sui-prover`:** Formales Gegenbeispiel in `cetus_clmm::math_u256::checked_shlw` (`n = 6277101735386680763835789423207666416102355444464034512897u256`, Shift $\ge 256$) bewiesen; DeepBook Solvency Spec (`add_check_sound_spec_Check`) **`SUCCESS`**.
4. **`revela`, `move-scanner` & `skry`:** `revela` dekompiliert `33` Mainnet-Bytecode-Module aus `/mnt/ro/heavy100/defi_mainnet_mv` mit `0` Fehlern; `move-scanner` analysiert `224` Findings über 12 Templates (`84` `balance::join`-Lints per Rule 8 gefiltert); `skry` liefert `80` Findings auf dekompilierten Mainnet-Quellen und `21` Findings auf `cetus_clmm`.

---

## Kapitel 31: Master-Plan v13.0 — Movy mit 10 Workspace-Crates, logischen Subsystemen und versioniertem Symbolinventar; Vereinigung der Cargo-Welten und reproduzierbare Integration

<a id="movy-native-crates"></a>
### § 31.1 Tatsächliche 10 Workspace-Crates, logische Subsysteme und historisches Inventar öffentlicher Symbole
Der konkrete Movy-Checkout enthält **10 echte Workspace-Crates**. Die „20“ bezeichnet in früheren Planabschnitten eine logische Subsystemgruppierung, keine 20 Cargo-Pakete. Der historische Index `355 pub fn + 195 pub struct + 35 pub enum + 16 pub trait = 601` zählt **öffentliche Symbole**, nicht 601 Funktionen und nicht automatisch 601 angebundene Laufzeitfähigkeiten. Die frühere Belobog-Steuerung wird nach ihren tatsächlichen Funktionen verglichen, nicht als bloßes JSON-System abgewertet. Aktuelle Cargo-Manifeste und Aufrufer entscheiden über den tatsächlichen Umfang. [Quellenabgleich mit exakter Media-Datei und UCB-Versionen](docs/00-AGENT-COMMUNICATION.md#ucb-movy-source-contract-20261118).

| Movy Crate (`external_frameworks/movy/crates/`) | Logische Module & Kern-Structs (`601+` Symbole) | Was Movy kann, was Belobog NICHT konnte | Wie es in unserer v13.0 Architektur instanziiert wird |
| :--- | :--- | :--- | :--- |
| **1. `movy-types`** | `abi.rs` (`MovePackageAbi`, `MoveModuleAbi`, `MoveFunctionAbi`, `MoveStructAbi`, `MoveAbiSignatureToken`, `MoveAbility`), `input.rs` (`MoveSequence`, `MoveSequenceCall`, `SequenceArgument`, `MoveTypeTag`, `FunctionIdent`), `object.rs` (`MoveObjectInfo`, `ObjectPerms`), `oracle.rs` (`Event`, `OracleFinding`) | Vollständiges, typensicheres Move-ABI- & PTB-Typsystem mit `NestedResult(u16, u16)` und `ObjectPerms` (Shared/Owned/Immutable-Berechtigungsprüfung vor der Ausführung). | Direkt als kanonisches PTB-Austauschformat zwischen `rust_controller`, `MoveTypeGraph` und `SuiFuzzExecutor` über `/dev/shm/shadow_ipc/`. |
| **2. `movy-analysis`** | `type_graph.rs` (`MoveTypeGraph`, `TypeGraphNode`, `TypeGraphEdge`, `find_producers`, `find_consumers`), `call_graph.rs` (`MoveCallGraph`, `CallGraphFunction`), `sequence.rs` | Echter `petgraph::Graph`-basierter Typ- und Aufrufgraph mit automatischer Hot-Potato-Bijection (`!has_ability(Drop)` $\implies$ erzwingt Consumer-Aufruf in derselben PTB). | Instanziiert in `FuzzMetadata` + abrufbar über `movy analysis` & Live-PTB-Synthese für die `796` 3D-Defekt-Tripel (`Producer -> Propagator -> Monetizer`). |
| **3. `movy-static-analysis`** | `sui/bool_judgement.rs`, `sui/infinite_loop.rs`, `sui/precision_loss.rs`, `sui/type_conversion.rs`, `sui/unchecked_return.rs`, `sui/common.rs` | **5 statische Move-Bytecode-Detektoren**, die vor dem ersten Fuzz-Zyklus alle Funktionen auf Division-vor-Multiplikation, fehlerhafte Casts und ungeprüfte Returns scannen. | Liefert initiale `function_scores`-Gewichte direkt in `FuzzMetadata` + Kùzu L2 (`CodewissenStore`). |
| **4. `movy-replay`** | `exec.rs` (`SuiExecutor`, `run_ptb_with_movy_tracer_gas`), `env.rs` (`SuiTestingEnv`), `db.rs` (`ObjectStoreCachedStore`), `tracer/tree.rs` (`TreeTracer`, `TreeTraceResult`, `FrameTraced`), `tracer/tee.rs` (`TeeTracer`), `tracer/op.rs` (`SelectiveTracer`, `Log`), `tracer/concolic.rs` (`ConcolicState`, `SymbolValue`), `tracer/fuzz.rs` (`SuiFuzzTracer`, `PackageResolver`), `tracer/lcov.rs` (`LineCoverageCollector`) | **Multi-Tracer-Architektur:** Kann `SuiFuzzTracer` + `LineCoverageCollector` via `TeeTracer` kombinieren und bei interessanten Pfaden/Aborts über `TreeTracer` den kompletten hierarchischen Call- und Wertbaum (`FrameTraced`) extrahieren. | **Zwei-Stufen-Auto-Tracer in `executor.rs`:** Schneller Loop mit `SuiFuzzTracer` + `ConcolicState`; bei jedem neuen Pfad/Crash automatischer In-Memory-Call von `TreeTracer::new()` $	o$ `<seed>.tree.json` in `/dev/shm/shadow_ipc/tree_traces/`. |
| **5. `movy-sui`** | `database/cache.rs` (`CachedStore`, `CachedSnapshot`), `database/file.rs` (`RocksCachedStore`), `database/dex.rs` (`DexForkedReplayStore`), `database/graphql.rs` (`GraphQlDatabase`), `rpc/grpc.rs` (`SuiGrpcClient`), `cheats/scenario.rs` (`CheatScenario`: `next_tx`, `later_epoch`, `later_ms`, `take_shared`), `compile.rs`, `lcov.rs`, `schema.rs` | **`< 50 ms` Binary-Snapshot (`env.bin`)**, Zstd-RocksDB (`RocksCachedStore`), DEX-Pool-Forking (`DexForkedReplayStore`), Tonic gRPC (`SuiGrpcClient`), **Multi-Tx/Multi-Epochen-Cheatcodes (`CheatScenario`)** und 21-Tabellen SQLite-Export (`schema.rs`). | `CachedSnapshot` + `GraphQlDatabase` + `RocksCachedStore` für Single-PTB Fuzzing; `CheatScenario` (`later_epoch`, `later_ms`) für Multi-Epochen-/Oracle-Lag-Angriffe ($\Delta t_2 \dots \Delta t_5$). |
| **6. `movy-fuzz`** | `executor.rs` (`SuiFuzzExecutor`), `meta.rs` (`FuzzMetadata`, `MagicNumberPool`), `flash.rs` (`FlashWrapper` 5 Venues + Pyth Prefix), `solver.rs` (Z3 256-Bit Solver), `sched.rs` (`Booster`), `state.rs`, `mutators/sequence/*` (`SequenceMutator`), `mutators/arg/*` (`ArgMutator`), `mutators/havoc.rs`, `operations/sui_fuzz.rs`, `operations/sui_test.rs`, `oracles/sui/*` (7 native + Belobog-Erweiterungen + `EvaluationMetrics` `eval.jsonl`) | Kombiniert LibAFL-Mutations-Fuzzing mit integriertem 256-Bit Concolic-Z3-Solver, Power-Scheduler (`Booster`), 5-Venue `FlashWrapper` und Bytecode-Instruktions-Streaming (`eval.jsonl`). | **Live-Kognitions-Hook in `sui_fuzz.rs`:** Liest alle 50 Zyklen `/dev/shm/shadow_ipc/movy_control_<target>.json` und aktualisiert live `fuzz_meta.function_scores`, `magic_numbers` und `sequence_hooks` ohne Neustart! |
| **7. `movy`** | `sui/fuzz.rs`, `sui/prepare.rs`, `sui/replay.rs`, `sui/test.rs`, `sui/trace.rs`, `sui/compile.rs`, `sui/deploy.rs`, `analysis/mod.rs` | Vereinigt alle Subcommands (`fuzz`, `test`, `fuzz-one`, `replay-seed`, `trace-tx`, `static-analysis`, `build-deploy`, `export-repo-info`, `call-graph`, `type-graph`) in einem einzigen `125 MB` Binary (`/usr/local/bin/movy`). | Aktiviert auf `shadow-control` mit Zero-Panic-Guarantee und `-g --graphql-deployment` + `290` On-Chain Object IDs. |
| **8. `movy-sui-stds`** | Eingebettete Sui-/Testing-Standardpakete und ABI-Zugriff. | Unterstützt Standardpakete im vorhandenen Sui-Unterbau. | Tatsächliche Cargo-Abhängigkeit des CLI-Pakets. |
| **9. `movy-aptos`** | Im untersuchten `src/lib.rs` TODO und einfache `add`-Funktion. | Keine belegte produktive Aptos-Integration. | Kein nachgewiesener Bestandteil des produktiven Sui-CLI-Abhängigkeitspfads. |
| **10. `movy-fork-tests`** | Eigenes Offline-/InProcess-Testharness für Forkpatches. | Testet reale Ausführungsbausteine mit kontrollierten Eingaben. | Eigenständiges Testpaket, kein automatisch aktiver Produktionsworker. |

**UCB-Quellenabgleich:** Archiv30.10 enthält klassischen Tool-UCB1 mit Explorationsreserve/CircuitBreaker; heutiger Controller ergänzt Discounting, Kontext und Persistenz. Controller-Rewarddiscount-Default0.98, Root-Scheduler0.95 und Cognee-Offsetdecay0.95 sind unterschiedliche Parameterrollen. Python-Strategiearme sind nicht identisch mit Toolarmen. Diese Unterschiede und die offene Explorationsattribution sind im oben verlinkten Kommunikationsabschnitt belegt; keine stillschweigende Parameterangleichung.

---

### § 31.2 Lösung des „4-Welten-Problems“ (Root `crates/*` × `adapters/*` × `crates_movy_adapted/*` × `rust_controller` × `external_frameworks/movy`)
Der Flash-Audit (`09c48b2f`) hat gezeigt, dass `Shadow1/crates/*` (16 Crates), `adapters/*` (6 Crates) und `crates_movy_adapted/*` (7 Crates) in `rust_controller/src/lib.rs` bisher nur über `pub use ... as _;` eingebunden waren, während `rust_controller` Movy nur über `Command::new("/usr/local/bin/movy")` aufrief.
Damit **alle Crates echt zusammenarbeiten**, ohne wegen unterschiedlicher `sui-types`-Git-Abhängigkeiten zu kollidieren, gilt folgende saubere **2-Brücken-Architektur**:
1. **Brücke 1 (In-Process in `rust_controller`):**
   - Die **16 Architektur-Crates (`Shadow1/crates/*`)** werden direkt im Haupt-Regelkreis von `rust_controller` aufgerufen:
     - `shadow-scheduler` (`DiscountedUcbArmState`, `ParetoFitness5D`) $\leftrightarrow$ `rust_controller::scheduler`
     - `shadow-property-backends` (`compiler.rs` 7-Artefakt-Compiler & `vm_cascade.rs`) $\leftrightarrow$ `rust_controller::property_spec` & `vm_execution_bridge`
     - `shadow-validators` (`Z3SeedFeedbackTransmuter`, `anti_fp_gate.rs`) $\leftrightarrow$ `rust_controller::anti_fp_gate`
     - `shadow-graph-store` & `shadow-search-planner` $\leftrightarrow$ `rust_controller::storage_router` & `search_planner`
2. **Brücke 2 (Zero-Copy `/dev/shm/shadow_ipc/` Binär-/JSON-Steuerbrücke zwischen `rust_controller` und `external_frameworks/movy`):**
   - Weil `external_frameworks/movy` gegen den gepatchten MoveVM-Fork `wtdcode/sui (v1.65.2-fuzz)` gelinkt ist, kommunizieren `rust_controller` und die laufenden `/usr/local/bin/movy`-Prozesse in Echtzeit (`< 0,1 ms`) über strukturierte Shared-Memory-Kanäle in `/dev/shm/shadow_ipc/`:
     - **Steuerkanal (`rust_controller` $	o$ `movy-fuzz`):** `/dev/shm/shadow_ipc/movy_control_<target>.json` (enthält aktualisierte `function_scores` aus Kùzu/Cognee/UCB1, priorisierte 3D-Tripel `(Producer, Propagator, Monetizer)` für `MoveTypeGraph` und neue 256-Bit `magic_numbers` aus dem Z3/cvc5 SMT-Racer).
     - **Rückkanal (`movy-fuzz` / `movy-replay` $	o$ `rust_controller`):**
       1. `<output_dir>/eval.jsonl` (Live-Metriken: `instructions_sum`, `seeds_counts`, `abort_seeds`, `crashes_count`, `cycle` alle 10 Zyklen),
       2. `/dev/shm/shadow_ipc/tree_traces/<target>_<cycle>.tree.json` (automatischer `TreeTracer`-Calltree bei jedem neuen Coverage-Pfad oder Crash),
       3. `<output_dir>/crashes/<id>.json` (typisierte `MoveSequence` Witness-Seeds für Stage-3 PARALLAX Replay auf `:9002/:9005`).

---

### § 31.3 Die 5-Schichten-Steuerung & Datenbank-Eichung (Altes Wissen + Neue Entwicklungen, `0` Nullen / `0` Tombstones)
1. **Eichung von Kùzu L2 (`kuzu_db` & `kuzu_l2_db`):**
   - Keine `1,10 GB` MVCC-Tombstone-Aufblähung und keine Null-Zeilen mehr: Der kompaktierte Kùzu-CPG (`~88 MB`) hält alle **10 CPG-Knotentabellen** (`FunctionNode`, `MoveFunctionNode` [`12.436`], `MovyFunctionNode` [`769`], `MissionTripletNode` [`796`], `MultiDefectComboNode` [`489`], `DomainPatternNode` [`94`]) und alle **8 deterministischen Skry-Kanten (`WRITES_SHARED..WRAPS_OBJECT`)** mit `0` `NULL`-Schlüsseln.
2. **Eichung von Neo4j (Ubuntu PC `192.168.178.41:7687` & Cloud-VM `:7687`):**
   - Der persistente Neo4j-Server auf dem Ubuntu PC (`192.168.178.41`) und die VM-Instanz werden über `edge_memory/sync_unified_multi_graph.py` ohne `DETACH DELETE` (`MERGE`-only) synchron gehalten (`9.751` Nodes / `17.402` Relationships, `0` Null-Targets).
3. **Eichung der 5 Wissensspeicher (`data/knowledge_stores/*`), Sophia III (`asi_arch_memory.db`), Cognee (`cognee_feedback.json`) & BigQuery (`shadow-511912.shadow_asi_arch`):**
   - Verbindet die geretteten Oktober/November-Bestände (`PRE_REVERT` vom 30.10., `NOV07` vom 07.11., Jetson 12 Invarianten-JSONs, `292` Cognee-Insights) mit den neuen 2-Wochen-Ergebnissen (`109` BigQuery-Tabellen/Views mit `891.732` Zeilen inkl. `373.740` Funktions-Defekt-Matrix, `6.960` Sophia-Episoden, `3.211` `verified_findings_v4`, `69` deduplizierte Cluster).

---

### § 31.4 Nutzung von GitHub Actions CI, Codespaces & Azure DevOps (`W1..W6`) statt manueller Einzelarbeit
Um nicht alles manuell per Einzelbefehl zu patchen, nutzen wir konsequent die in Kapitel 8, Kapitel 17 und `docs/coordination.json` verankerte **DevOps- & CI-Automatisierung**:
1. **Automatisierte System- & Symbol-Indexierung (`scripts/indexing/build_system_index.py --strict-python`):**
   - Prüft automatisiert alle `8.725+` Dateien, `1.722+` Quelldateien und `2.025+` AST/Rust-Symbole auf `0` fehlende Pfade und `0` Parse-Fehler.
2. **GitHub Actions CI & Cloud-Smoke-Workflows (`.github/workflows/` & `scripts/ci/`):**
   - Führt die 4 getrennten CI-Jobs (Root-Workspace `78/78`, `crates_movy_adapted` `22/22`, `rust_controller` `143/143` lokal / `146/146` VM, Python `pytest` `25/25`) automatisiert aus.
3. **Azure DevOps Work-Items (`W1` bis `W6` in `docs/coordination.json`):**
   - **`W1`** (GitHub Copilot): Cloud-Migration, Kostenabschluss & Fatma-Cutover-Verifikation.
   - **`W2`** (Infra/Container): `.devcontainer/devcontainer.json` & reproduzierbare Worker-Umgebung auf `shadow-control`.
   - **`W3`** (Movy & 8 Frameworks): Echte I/O-Verträge (`config/system-contracts.json` & `config/frameworks.json`) und In-Tree Movy-Crate-Integration.
   - **`W4` & `W5`** (Math, Property-Compiler & Edge-Memory): 12 Mathematikmodelle, 7-Artefakt-Compiler und Kùzu/Neo4j/Sophia/Cognee-Eichung.
   - **`W6`** (Index, CI & Telemetrie): Automatisierte Abnahme-Gates ohne synthetische Ergebnisse.

---

### § 31.5 Konkreter Ausführungsfahrplan (Phase A bis Phase D) mit den Hydrogen-Spezialagenten
1. **Phase A (Hydrogen-3 — Datenbank- & Wissensspeicher-Eichung auf `shadow-control` & Ubuntu PC):**
   - Automatisierter Zero-Null-/Zero-Tombstone-Audit über `kuzu_db` (`12.436` `MoveFunctionNode`), `shadow_unified_graph.sqlite3` (`179` Contracts / `1.824` Funktionen / `3.253` Calls), Neo4j (`9.751` Nodes / `17.402` Rels) und `asi_arch_memory.db` (`3.211` Findings).
2. **Phase B (Hydrogen-1 — Aktive Laufzeit-Kopplung der 16 Root-Crates in `rust_controller`):**
   - Echte Aufrufe von `shadow-property-backends`, `shadow-validators::seed_feedback::Z3SeedFeedbackTransmuter`, `shadow-graph-store` und `shadow-scheduler` im aktiven Daemon-Pfad von `rust_controller` + Schreiben von `/dev/shm/shadow_ipc/movy_control_<target>.json`.
3. **Phase C (Hydrogen-2 — In-Tree-Instanziierung von `TreeTracer`, `FuzzMetadata` Live-Reload & `MoveTypeGraph` PTB-Synthese in `external_frameworks/movy/crates/`):**
   - Einbau des Zwei-Stufen-Auto-`TreeTracer` in `crates/movy-fuzz/src/executor.rs` (schreibt `<cycle>.tree.json` bei Novelty/Crash),
   - Einbau des Live-Reload-Hooks für `fuzz_meta.function_scores` & `magic_numbers` aus `/dev/shm/shadow_ipc/movy_control_<target>.json` in `crates/movy-fuzz/src/operations/sui_fuzz.rs`,
   - Release-Build (`cargo build --release -p movy`) nach `/usr/local/bin/movy` und Live-Verifikation der generierten `.tree.json`-Bäume.
4. **Phase D (Automatisierte CI/Index-Verifikation & Kanonisches Reporting):**
   - Ausführung von `scripts/indexing/build_system_index.py --strict-python`, aller Cargo/Pytest-Suiten und Update der kanonischen Tracking-Dateien (`docs/progress.json`, `docs/system-context.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `docs/00-EDITOR-HANDOFF.md`).


<a id="316-paketabnahme-und-gezielte-weiterführung-nach-codex-paket-1-abgleich-16112026"></a>
### § 31.6 Paketabnahme und gezielte Weiterführung nach Codex-/Paket-1-Abgleich (16.11.2026)

Dieser Abschnitt ergänzt den vorhandenen Plan; Kapitel 1–31 und die aktuellen Shadow1-Anpassungen bleiben erhalten. Bereits belegte v11.6–v12.3-Arbeit wird bei passender Quellrevision wiederverwendet. Backups ergänzen nur nachgewiesene fehlende Fähigkeiten. Maßgeblich sind der aktuelle Nutzerauftrag, die konkrete Ausschlussliste und die zentrale Projektkonfiguration. Historische Reparaturbefehle sind keine Freigabe zur Reaktivierung.

**Paket 1 als Bestandsnachweis übernehmen:** [Manifest JSON](docs/reports/paket1-hydrogen-storage-checkpoint-writer-manifest-2026-11-16.json) und [Bericht MD](docs/reports/paket1-hydrogen-storage-checkpoint-writer-manifest-2026-11-16.md) dokumentieren aktive Store-Factory, erhaltene Snapshots, getrennte CLI-/Meta-/Fork-Checkpoints und Quarantäne der ausgeschlossenen Helfer. Diese Inventarisierung wird nicht pauschal wiederholt. Sie ist keine Gesamtabnahme von Replay, Single-Writer-Failover oder kognitiver Rückkopplung.

| Bereich | Festgehaltener Bestand | Noch erforderliche Abnahme / zuständiges Paket |
| :--- | :--- | :--- |
| Store / Snapshot | CachedStore und checkpointgebundener GraphQlDatabase-Backstore; RocksCachedStore vorhanden, im untersuchten CLI-Pfad uninstanziiert | Backend als Baseline erhalten. Änderung nur mit gemessenem Bedarf. env.bin ist ein BCS-serialisierter Objektsnapshot; Dateigröße beweist weder Vollständigkeit noch Leistung. Paket 1 unterstützt gezielt. |
| Checkpoint / Replay | Paket 1 trennt CLI, fuzz_meta und native Fork-Ports; Abweichungen sind offen ausgewiesen | Seed, Paket-/Objektversionen, Snapshot und tatsächliche Nachladequelle an denselben beabsichtigten Zustand binden. Kein blindes Port-Umschalten; keine Aussage „Replay-Präzision sichergestellt“ allein aus der Matrix. Paket 2/3. |
| Rollen / Crates / Quellen | Root-Crates, Controller, Adapter und zehn native Movy-Pakete haben getrennte Aufgaben; Checkouts und Move-Eingaben sind wieder vorhanden | Je Fähigkeit Eingang, tatsächlicher Aufrufer, Backend, Ausgang und Feedback belegen. Typmodelle und Testpakete benötigen keinen künstlichen eigenen Laufzeitjob. Vorhandene README-/Patch-Historie erhalten. Paket 2. |
| Prover / Revela / übrige Frameworks | Vorhandene native Läufe und Artefakte wiederverwenden | Zielpaket-/Modul-Digest und Spezifikation verbinden; generische/Mock-Specs als Kalibrierung kennzeichnen. Erforderliche .mv-Module einzeln nachweisen. Verdict, Prozessstatus, echte Witness-Artefakte und Gate-Ergebnis getrennt führen. Paket 2/3. |
| Build / aktive Ausführung | Eigener Live-Nachweis: laufendes Controller-Binary und installiertes Binary besitzen unterschiedliche SHA256; zwei VM-Quellbäume unterscheiden sich | Genaues Quell-/Patch-Bundle, Tests und Binary binden; zustandswahrender kontrollierter Cutover; neuer PID-/exe-Hash und vollständige Mission danach prüfen. Kein blinder Neustart und kein Aufräumen anderer Quellbäume. Paket 2/3. |
| Telemetrie / Writer | Ops-Agent, Exporter und aktuelle Anwendungslogs sind vorhanden; Paket 1 ordnet Store-Pfade zu | Mission/Commit/Checkpoint/Toolversion über Python/MCP, Rust, Framework und Speicher korrelieren. SQLite-WAL serialisiert Transaktionen, beweist aber keine exklusive fachliche Writer-Zuständigkeit. Writer-/Failover-Vertrag gesondert prüfen. Paket 1–3/W6. |

**Mess- und Dokumentationskorrekturen:** `instructions_sum`, echte Exekutionen, Coverage-Hits und Aborts getrennt messen; Textsuche, Ausgabezeilen und feste Coveragewerte sind keine Ausführungsnachweise. Der aktuell gelesene `EvaluationMetrics::dump_json` verwendet `File::create`/`serde_json::to_writer`; ein atomarer Austausch wurde damit nicht nachgewiesen. „Atomic Write“, „Zero-Copy“, „<50 ms“ und „100 % Systemintegrität“ nur mit passendem Nachweis verwenden. Für JSON im tmpfs ist Zero-Copy nicht automatisch gegeben. Unterschiedliche Knoten-/Testzahlen erhalten Population, Revision, Zeitpunkt und Einheit; Werte nicht blind vereinheitlichen. Unsupported-Solvertypen explizit behandeln; niemals durch das stille Weglassen einer Bedingung einen scheinbar gültigen Witness erzeugen.

**Verbindlicher Ausschluss:** `shadow_stage3_to_5_verifier.py`, `launch_high_capacity_cluster.sh`, `launch_verified_master_cluster.py` und `belobog_to_z3_closed_loop_bridge.py` dürfen weder direkt noch durch systemd/Wrapper/Backup-Restore als aktive Steuerung zurückkehren. Gültige native Controller-/Movy-Pfade, Z3/cvc5 und die kognitiven Phasen bleiben erhalten.

**Gezielte Plattformarbeit:** GitHub bleibt gemeinsame Quelllinie. Codespaces nutzt den reproduzierbaren Devcontainer. DevOps führt Aufgaben, Integrationsläufe, JUnit und Artefakte. GitLab erhält nach bestätigtem Import-/Runner-Zugang ergänzende Indexierungs-/Runner-Jobs auf derselben Revision, einschließlich getrennter Read-only-Referenzindizes für Backups; keine zweite unabhängig fortgeschriebene Hauptlinie. Vor Cloud-Ausführung Zugang und veröffentlichte Quell-/Patch-Digests bestätigen. Kein paralleles Kompilieren eines Workspaces bei ungeklärten Quelländerungen.

**Gemeinsamer Index und knapper Rückkanal:** `build_system_index.py --framework-source external_frameworks/movy` indiziert den ausgewählten Checkout opt-in. Root-, native Framework-, Adapter- und Backup-Indizes bleiben nach Zweck/Herkunft getrennt. Der W6-Nachweis erfasst zehn Movy-Pakete und 1.445 lexikalische/AST-Symbole; das ist kein semantischer Aufrufgraph und kein Laufbeweis. Aufgaben berichten `task_id`, `owner`, `revision/source_digest`, `completed_reused`, `remaining_gap`, `changed_paths`, `input/output_contract`, `evidence_paths`, `deployed_binary_hash`, `running_exe_hash`, `blocker`, `next_action` und gemessene `usage`. Vollprotokolle dauerhaft ablegen, nur Änderungen/Blocker kurz melden.

**Nächste Abnahme:** Keine neue Audit-/Agentenwelle. Laufende Paket-2-/Paket-3-Ergebnisse zuerst einlesen, konkrete Lücken zuweisen und einen realen Referenzlauf samt gepatchter Negativreferenz und persistenter Feedbackwirkung prüfen. Full-Loop bleibt bis dahin nicht abgenommen. Eigenprüfung und Details: [Codex-Prüfbericht](docs/reports/architecture-platform-review-2026-11-16-codex.json), Abschnitte `self_framework_control_audit` und `integrated_plan_reconciliation`.

### § 31.7 Ausführungsabschluss v13, Real-Adapter-Verdrahtung, Wissensring & Cloud-CI/DevOps-Verifikation (17.11.2026)

- **Git-Hauptlinie (`main`):** Commit `9d21b5467560d46954a8bb5ce776e1d1e6aee776` konsolidiert die Arbeiten aller 6 Spezial-Subagenten (`94890e7d`, `fce6320f`, `ca9d7652`, `eef2d29f`, `b3a17fee`, `46ee124b`) sowie der direkten Coordinator-Korrekturen (`ARGON`) ohne unzulässiges Staging von Laufzeit-/Ausschlussdateien (`data/memory/asi_arch_memory.db`, `external_frameworks/belobog/`, `artifacts/`, `scripts/hooks/` bleiben unversioniert/unberührt).
- **Verifizierte Cloud-CI & Azure DevOps auf `9d21b5467560d46954a8bb5ce776e1d1e6aee776`:**
  - **GitHub Actions `CI` (`44019884905`):** Alle 4 Jobs grün (`rust-controller` `159/0`, `rust-workspace` `67/0`, `rust-movy-adapters` `22/0` $\implies$ `248` Rust-Tests, `python` `39/0`).
  - **GitHub Actions `frameworks-smoke` (`44019884911`):** Job `tools` grün (`movy v0.0.4`, `cvc5 1.4.2`, `Z3 4.13.4` inkl. `glibc-2.35`-Fix in `scripts/install_frameworks.sh`, `revela v1.0.0`); `sui-prover` planmäßig übersprungen.
  - **Azure DevOps `shadow-ci-github` (`pipelineId=2`, Build `10` / `20261117.3`):** Alle 4 Stages grün (`Graph crate` `67/0`, `Synthetic math` `17/0`, `Adapted crates` `22/0`, `Controller` `159/0` $\implies$ `265` Rust-Tests; Test Run `22` `45/45` Python-Tests; `source-index` `6.087` Dateien, `2.729` Symbole, `0` Parse-Fehler).
  - **Codespaces E1 (`shadow1-e1-final-4qqxj6q5r4rq2qj4w`):** Provisioning mit `-m basicLinux32gb` bis `Available` verifiziert (`improved-cod-xrrj5xr74qqwf664g` im Zustand `Shutdown` unberührt belassen). Mit `-o AddressFamily=inet` erreicht OpenSSH den Container über `127.0.0.1` (`OpenSSH_10.2`, `Server accepts key`); die Host-ACL auf `C:\Users\User\.ssh\id_rsa` (`S-1-3-4` `EIGENTÜMERRECHTE`) wurde bewusst unverändert gelassen (`Permission denied`). Temporärer Codespace via `--force` gelöscht.
- **Laufende Cloud-VM `shadow-control` & ehrliche Restlücken (`full_loop_accepted = false`):**
  - Alle `8` Systemd-Dienste aktiv; `/proc/1853005/exe` == `/usr/local/bin/shadow-rust-controller` == `/mnt/disks/shadow-data/bin/shadow-rust-controller` (`273ab345...`); `/usr/local/bin/movy` (`300d8ec5...`) mit `10` aktiven `movy`-Prozessen (`8` Fuzz-Worker + `replay-seed` + `sui test` auf PARALLAX `:9002/:9005`); Prometheus `:9101` zeigt `shadow_bigquery_vectors_synced 67866`, `shadow_spanner_docs_indexed 1689`, `shadow_dual_solver_total_races 116848` (`87636` SAT), `SQLite` `7.396` `sophia_episodes` (`3.666` `verified_findings_v4`).
  - Offene Restlücken bleiben explizit dokumentiert: `0` neue `WITNESS_CONFIRMED`-Episoden im Live-Daemon am `2026-11-17` (Tier-1-Loop in `DT_0000` ist jedoch behoben, echte Rotation über `DEEPBOOK_V3` belegt); `ityfuzz` panikt auf aktuellem Move-v6/v7-Bytecode (`UNKNOWN_VERSION`); `cvlm` meldet ehrlich `BLOCKED_BY_MISSING_CERTORA_PROVER`; GCP `SSD_TOTAL_GB` liegt regionsweit bei `250/250 GB` (`NOT_ENOUGH_USAGE_HISTORY`).



**Ausführungsnachtrag 2026-11-17T11:17:26+01:00 (bestehender Movy-Betrieb):** Der konkrete Orchestratorfehler (Shell-/Movy-Doppelzählung und Restart-Sperre) ist lokal korrigiert und mit7/7 Tests lokal sowie7/7 auf der VM geprüft. Die native Scallop-Initialisierung nach konsistenter Sui-Abhängigkeitsauflösung scheitert beim VM-Deployment mit `VMVerificationOrDeserializationError` (`movy-replay/src/exec.rs:606`). Kein Orchestrator-Cutover erfolgt; Preimages werden wiederhergestellt. Fortsetzung am konkreten nativen Fehler; Details in bestehender `docs/reports/antigravity-latest-handoff.json:codex_movy_runtime_repair`, keine neue Architektur.


### § 31.8 Abschluss B1 / Ops-Stabilisierung, VM-Entlastung & Kontrollierter Cutover (`2026-11-17T14:25`, `A-20261117-1425-01`, `full_loop_accepted = false`)

- **Verifizierte Code- & Betriebskorrekturen (18 Delta-Dateien + E2 CI/Deps + Codex Supervision lokal):**
  - `rust_controller`: `collect_sat_magic_numbers` priorisiert `ipc_dir` und isoliert globale `/mnt/disks/shadow-data/movy_runs/`-Pfade; `search_space_4d.rs` bewertet Mutating-DeFi-/Entry-Ziele über `373.740` Corpus + `canonical_function_nodes_bulk.jsonl`; `vm_execution_bridge.rs` mappt alle 4 Oracles/Packages & `--objects`; `storage_router.rs` nutzt `FunctionNode`-Spalten `function_name`/`module_name`/`id`; `cloud_sync.rs` normalisiert `gs://`; `framework_adapters.rs` `R2` fail-closed; `main.rs` verdrahtet `replay_smt_seed_with_movy_full` bei `sec_confirmed`.
  - `src/sui_audit_workflow/mcp_server.py`: `_resolve_active_sophia_sqlite_path()` und `cognee_feedback_update()` honorieren `SHADOW_SOPHIA_DB_PATH` / `SHADOW_COGNEE_FEEDBACK_PATH` / `SHADOW_ISOLATED`.
  - `scripts/{real_dual_solver_smt_racer.py,shadow_movy_l0_l9_engine.py,ops/shadow_ops_auto_error_watchdog.py}`: `64 KB` Tail-Reads, SHA-256-idempotente `.smt2`-Pfade, `180s` Cooldown, `MAX_GENERATED_SMT_FILES = 512`, `try...finally: close()`, `belobog_productive_worktrees` entfernt, `PRAGMA quick_check(1)` 300s-Cache.
- **Verifikation:**
  - Lokal: `rust_controller` **`165/0`** (`clippy` `0` Fehler), `--workspace` **`67/0`**, `crates_movy_adapted` **`22/0`**, `test_movy_process_supervision.py` **`9/9`** (`codex-supervision-junit.xml`), `build_system_index.py --strict-python` `RC=0` (`6395` Dateien, `2792` Symbole, `0` Parse-Fehler), volle `pytest tests/` **`104 passed, 1 failed`** (`test_phase4_sync_all_stores_populates_8_skry_edges_and_no_detach_delete` `< 5.0 ms` Wanduhr-Flake unter Windows-Last), `2 skipped`.
  - Isoliert auf `shadow-control` (`VM_E2E_EXIT=0`, `/tmp/b1_ws`): `VERIFIED_TAR_FILES=18 ALL_MATCH=True`, `VM_RUST_EXIT_CODES lib=0 tests=0 bins=0 crates_movy_adapted=0 workspace=0`, `VM_PYTEST_RC=0` (**`55 passed`** inkl. `test_phase4_sync_all_stores_populates_8_skry_edges_and_no_detach_delete` mit isoliertem RO-SQLite-Backup), `B1-AUDIT-1->2` & `B1-DAEMON-1->2` Auswahl-Shift (`mission_idx=0->1`), MCP isoliert (`synthetic_signals_injected=false`), `ORCH_POST_SHA=f4b4a377... (OK)`, **`VM_PROD_LEAKS=0`**.
- **VM-Backups, Entlastung & Live-Cutover (`VM_CUTOVER_EXIT=0`):**
  - Backups: `/mnt/disks/shadow-data/backups/eval_and_precleanup_20261117_ok` (`20` `eval`/State-Dateien + SQLite) & `/mnt/disks/shadow-data/backups/pre_cutover_v13_b1_20261117`; `/dev/root` `96% -> 89%` (`28G` frei, `W1` unberührt).
  - Live `PID 1829703` (`/proc/1829703/exe` == `/usr/local/bin/shadow-rust-controller` == `/mnt/disks/shadow-data/bin/shadow-rust-controller` == **`b608b51a...`**), `/mnt/disks/shadow-data/bin/movy` == `/usr/local/bin/movy` (`300d8ec5...`), Watchdog `PID 1829698` (`0.1% CPU / 14.8 MB RSS` vs vorher `17.9-28% CPU / 1.38 GB RSS`, `21.4G Peak`), `smt_queue=512`, `belobog_worktree_procs=0`, `tree_traces=62`, Iter 8 `Movy_Concolic paths=96655 instr=45774397 cov=0.5300`.
- **Honest Blockers (`full_loop_accepted = false`):**
  - `WITNESS_CONFIRMED = 0` am `2026-11-17` (`CLEAN_EXECUTION=57`, `WITNESS_REJECTED_FP=795`, Post-Cutover `CLEAN_EXECUTION=8, rejected_lint_fp=1`; `main.rs:1480-1613`, `result_schema.rs:155-496`, `validation_gate.rs:67-107` verlangen `sec_confirmed`, `Rule 2` Fork-Replay, `Gate A/B/D` und `Gate C > $100`, während PARALLAX `:9002/:9005` Cetus `checked_shlw` gepatcht `$0.00` liefert); `scallop_protocol`/`triplet2` (`Move.toml` `_sui` / `crates/movy/src/main.rs:25` / un-deploytes Codex-`85c6c17b` & MoveVM `exec.rs:606`), `turbos_bucket_aftermath`/`sui_x_oracle_rules`, `certoraSuiProver` fehlt (`exit=127`), `ityfuzz` `UNKNOWN_VERSION`, Codespaces Windows OpenSSH Host-Key-ACL.

<!-- SHADOW-INTEGRATION-CONTRACT BEGIN -->
<a id="integration-contract"></a>
### § 31.9 Gemeinsamer Einstieg, Funktionsverträge und kombinierte Abnahme

#### 31.9.1 Zuständigkeiten und Dokumentation
Dieses Kapitel ergänzt den vorhandenen Plan. [Master §48](docs/00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing) beschreibt die Zusammenhänge; [Hub](docs/00-NAVIGATION-HUB.md#task-routing) vermittelt Aufgaben. [Progress](docs/progress.json) führt den Paketstand, [Coordination](docs/coordination.json) die Claims, [Kommunikation](docs/00-AGENT-COMMUNICATION.md#agent-protocol) die Übergaben. Quellen: [Befundindex](docs/discovery-evidence-index.json); Verträge: [system-contracts](config/system-contracts.json). Historische Kapitel bleiben datierte Quellen. Die folgenden Tests sind PLANNED bis zum tatsächlichen Lauf.

Der Hauptagent hält Architektur, Abhängigkeiten und Claims zusammen, delegiert begrenzte Aufgaben und übernimmt geprüfte Ergebnisse in bestehende Kapitel. Unteragenten laden nur relevante Quellenabschnitte. Aktuellen Commit und Dirty-/Patchzustand prüfen. Kein Voll-Lesen aller Reports und keine neue MD-/JSON-Berichtsserie. Verlinkte Dateien oder vorhandene Lizenzen beweisen weder geladene Regeln noch aktive Werkzeuge oder Plattformanbindungen.

<a id="agent-work-order"></a>
#### 31.9.2 Gemeinsame Auftrags- und Ergebnisvorlage
Vorlage ergänzt durch den [vollständigen Architekturvertrag](#complete-architecture-contract) und die maschinenlesbaren Capability-Abnahmen in config/system-contracts.json.

```text
Paket / Ziel / fachliche Abnahme:
Repository / Branch / Referenzcommit / Dirty- oder Patchdigest:
Owner / Claim / erlaubte Dateien / Vorgänger:
Quellen: Pfad + Abschnitt/JSON-Pointer/Symbol + Zeitpunkt/Evidenzklasse:
Funktion: Caller -> Eingabeschema -> Modul/Framework -> Ausgabeschema -> Empfänger:
Zustand: Speicher / Writer / IDs / Provenienz / Invalidierung:
Prüfung: Voraussetzung / Umgebung / belegter Befehl oder command_unverified:
Budget: Laufzeit / Ressourcen / Abrufumfang / verfügbare Usage-Messquelle:
Ergebnis: Änderungen / echte Tests mit Exitstatus / Artefakte / offene Lücken:
Rückfrage: konkrete Blockade oder Vertragsänderung an Hauptagent:
Dokumentation: vorhandenes Progress-Paket + Kommunikations-ID + Kapitelanker:
```
Unteragenten melden Ergebnisse, fehlende Informationen und notwendige Vertragsänderungen an den Hauptagenten. Unabhängige Arbeit fortsetzen; Routineentscheidungen benötigen keine neue Bestätigung. Read-only-/Plan-only-Rollen bleiben erhalten und liefern Ergänzungsvorschläge mit Zielanker, wenn sie nicht schreiben dürfen. Hauptagent prüft relevanten Diff, Commitzuordnung und fachliche Aussage der Tests, bevor Master/Plan/Progress ergänzt werden. Keine vollständigen Transkripte in den Startkontext übernehmen.

<a id="source-recovery"></a>
#### 31.9.3 Verteilte Quellen und vollständige Funktionsverträge
Die beiden Berichte vom31.10. beschreiben unterschiedliche Konstellationen: Spot-VM1/2, später genannte VM3/Non-Spot-Worker, Jetson, PC, Windows und BigQuery. Nutzer nennt Arbeiten am30.10. nach Git gegen10Uhr bis etwa18Uhr. Chronologie, direkt auf Geräten entstandene Dateien und Sicherungsinhalte gezielt zuordnen. Ein Git-Stand oder einzelnes VM-Backup repräsentiert nicht automatisch das Gesamtsystem. Quellenmatrix: `docs/discovery-evidence-index.json#/distributed_reports_20261031`.

Je Fähigkeit erfassen: stabile ID, Quelle/Zeit/Knoten, heutige Datei/Symbol, tatsächlicher Caller, CLI/API/IPC/Port, Input/Output/Schema-Version, Toolversion/Checkout, Speicher/Writer, Fehler/Timeout/Retry, Telemetrie, Test und Owner. Definition, Aufrufstelle und Ausführung unterscheiden. Rust-Controller, Root-Crates, Adapter, Python/MCP und externe Frameworks getrennt verfolgen; kein adapted-first-Zwang und keine ungeprüfte Gleichsetzung heutiger und ursprünglicher Steuerung.

Movy: alle acht im Master genannten Subcommand-Pfade gegen konkreten Checkout/CLI prüfen; Flags, Objekt-/Paket-/Zustandsmapping, Seeds, Traces, statische/Graph-Ausgaben und Rückgaben zuordnen. Alle weiteren Frameworks nach gleichem Vertrag. Eingebettete Solver, zusätzliche native Solver und Prover nach tatsächlichen Aufgaben trennen. Historisches Belobog erklärt Rollen und bleibt aus aktiver Ausführung ausgeschlossen. PARALLAX nur gemäß passendem Replay-Vertrag.


#### 31.9.3a Ursprüngliche Multi-Tier-Steuerung und spätere Erweiterungen unterscheiden
Die ursprüngliche Wiederherstellungsgrundlage ist die verteilte Multi-Tier-Kaskade mit Graph-/Domänenwissen, kausalen Rollenketten, Cross-Protokoll-Beziehungen und den zugehörigen Steuerungs-/Synchronisationsskripten. SMT, eine 4D-Bezeichnung und eine spätere Speicherklassifikation sind keine alternative Gesamtarchitektur und ersetzen diese fehlenden Verbindungen nicht.

| Bestandteil | Beleg im Bericht vom31.10. | Konsequenz für Wiederherstellung |
|---|---|---|
| Multi-Tier | Same-Channel96 + kausale Rollen300 + Cross-Protokoll-Topologie400 =796; Producer -> Propagator -> Monetizer | Originale Auswahl, Bindings, Graphabfragen und Caller zuerst wiederfinden |
| Graph und Gedächtnis | Jetson-Kuzu-CPG; PC-Neo4j/Sophia/Cognee; BigQuery und lokale Exporte | Damalige Schemas, gerichtete Kanten, IDs und tatsächliche Verbraucher rekonstruieren |
| SMT/Prover | Worker2: Boogie/Sui-Prover/Z3, SSH/SMT2-Rückweg | Vorhandene formale Verifikationsrolle erhalten; kein Beleg für einen global verpflichtenden Dual-Solver-Racer |
| 4D | Bericht nennt796 „4D-Missions-Tripel“, definiert an dieser Stelle keine vollständigen Achsentypen | Historischen Begriff erhalten; nicht mit heutiger4D-Suche oder MAP-Elites gleichsetzen |
| Kuzu L2 | Bericht bezeichnet Kuzu als CPG auf Jetson, nennt keine L2-Schicht | Nutzer ordnet L2 später ein; Einführungszeitpunkt/Code prüfen, nicht in ursprünglichen Stand zurückprojizieren |
| Movy und spätere Steuerung | Heutiges Integrationsziel, nicht ursprünglicher Belobog-Betrieb dieses Berichts | Originale Rollen/Verbindungen wiederherstellen, dann Fähigkeiten gezielt auf Movy abbilden |

UCB, Multi-Hop, Multi-Tier, Markov, Solver-Racing und konkrete4D-Implementierungen jeweils mit eigener Quelle, Einführung/Revision, Caller und Test erfassen. Nicht jedes Modell ist für jede Mission erforderlich. Neuere Erweiterungen erst als Abhängigkeit setzen, wenn tatsächlicher Code und Vertrag dies belegen. TestsC1/C2 prüfen diese Komponenten getrennt und ihre begründete Kombination. Kein späteres Modul darf das Wiederfinden ursprünglicher Steuerung ersetzen.

#### 31.9.3b Technischer Ursprung aus Backup-README
Die als29.10. deklarierte Backup-README führt01(Frameworks/Rust/CLI/IPC),02(Agenten-Memory/RAG) und03(Domänenwissen/Kombinatorik) als Primärreferenzen. Vor neuen Entwürfen passende vorhandene Abschnitte vergleichen. Befundindex `backup_readme_technical_entry` listet Quellen und benannte lokale Codepfade mit Existenzstatus; Existenz ist kein Caller-/Laufbeweis. Vier Karten Program/State/Economic/Causal, Capability-Dispatcher, Multi-Protokoll-Aggregator, getrennte Wissensspeicher und Cloud-Ingest sind eigene Wiederherstellungsobjekte.4Maps nicht mit4D oder KuzuL2 gleichsetzen. Die referenzierte historische Workspace-Brain-Regel fehlt lokal; benötigte Inhalte aus Quellen abgleichen, keine weitere konkurrierende Regeldatei erzeugen.

<a id="disaster-recovery-tests"></a>
#### 31.9.3c Disaster-Recovery: ursprüngliche100/30/35GB-Quellen gemeinsam prüfen
[Dokument21](docs/21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md#recovery-source-scope) beschreibt100GB Daten-SSD plus30GB VM1-Bootdisk und35GB VM2-Bootdisk, keine ursprüngliche250GB-Gesamtinstallation. Die spätere große VM ist ein anderer Entwicklungsstand. Separate Rollen/Controller und ihre Datenverbindungen rekonstruieren. Größen sind Quelldisk-Kapazitäten, nicht gemessene Snapshot-Belegung. Quelle und Kopien ausschließlich anhand Metadaten/IDs/Zeiten zuordnen, historische Projektnamen nicht als aktuelle Ziele übernehmen.

| Prüfung | Voraussetzung / Vorgehen | Abnahme / Evidenz | Status |
|---|---|---|---|
| DR1 Snapshot-Zuordnung | Vorhandene Inventare, dann autorisierte read-only Metadaten für drei benannte Snapshots und Kopien | sourceDisk-ID, Zeitpunkt, Herkunft/Ziel, Kapazität getrennt von storageBytes | PLANNED |
| DR2 Diskverbund | VM1-/VM2-Boot und100GB-SSD-Zuordnung, fstab/Mounts/Services/Startskripte aus Inventar | Vollständige Geräte-/Rollen-/Pfadmatrix; keine Abhängigkeit durch spätere VM verdeckt | PLANNED |
| DR3 Originale Steuerung | Hash-/Dateiinventar für CLI/Toolchain, Python/Rust, Controller, externe Frameworks, Cache/Seeds/Protokollzustände | Originaler Caller und Rückweg; fehlende Teile anderen Knoten/Spiegeln zugeordnet | PLANNED |
| DR4 Getrennte Spiegel | Bucket Fullbackup/Docs, Jetson-readable_backup/BQmirror, PC-Neo4j/Sophia/Cognee, Windows | Schema/IDs/Provenienz/Datenalter, Writer, Tunnel und Synchronisation korrekt | PLANNED |
| DR5 Wiederanlauf | Isoliertes Testziel, W1-Abstimmung und konkrete Freigabe; Originale erhalten | Tatsächliche RTO/RPO, Datenbankkonsistenz, Speicher-Roundtrip und Ausfalltest; keine historischen Garantien übernehmen | PLANNED |

Metadaten/Quellenprüfung darf lesend erfolgen; keine neue Migration parallel zu W1. Snapshots nicht starten/mounten oder Originale überschreiben im Dokumentpaket. Ausführungsbefehle `command_unverified`, bis passender vorhandener Recoverypfad geprüft ist. Historische Belobog-Binaries dienen Funktionsvergleich, nicht aktiver Wiederinbetriebnahme. Movy-Zielintegration erst nach Zuordnung der ursprünglichen Rollen und Abhängigkeiten. Dokument21 genannte kleine Codearchive sind nicht automatisch vollständige SSD-/Datenbanksicherungen.

#### 31.9.3d Storage-Router: fachliche Klassen, Backends und Failover
Quellen: `rust_controller/src/storage_router.rs` Kopf/Config/Mode, `framework_adapters.rs::KnowledgeStoreClass` und technische Spezifikation01, Wissensspeicherabschnitt. Fünf fachliche Klassen nicht mit Backends oder späterem L2 verwechseln; [Master§48](docs/00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing) enthält Zuordnung. Kommentar verweist auf§23/PDF4S.6–7; PDF-Identität/Revision noch ungeklärt.

Statisch vorhanden: resolve_store_path erzeugt base_data_dir/knowledge_stores/<Klasse>; ensure_store_directories legt fünf Verzeichnisse an. switch_to_neo4j_failover, switch_to_kuzu_embedded und restore_bigquery_primary ändern active_mode. Automatische Fehlererkennung, alle tatsächlichen Query-/Write-Caller, Datenvollständigkeit und konsistenter Wiederanlauf müssen separat belegt werden. Aktuelle Enumvarianten BigQueryPrimary/Neo4jFailover/LocalKuzuOffline/KuzuEmbedded/CogneeEcl mit geliefertem dreivariantigem Ausschnitt vergleichen; keine Einführungshistorie erfinden. PersistedFeedbackState und apply_cognee_feedback/load_persisted_feedback_state sind weitere Prüfobjekte, nicht bereits angenommene Liveabnahme.

| Test | Voraussetzung / geplante Abnahme | Umgebung / Owner | Status |
|---|---|---|---|
| S1 Fachliche Klassen | Alle fünf Pfade mit Inhalten/IDs/Provenienz und tatsächlichen Writer-/Reader-Callern verbinden | Isolierte Integration; Knowledge | PLANNED |
| S2 BigQuery-Ausfall | Fehler am Testadapter auslösen; betroffene Operation tatsächlich über Neo4j abschließen oder ehrlich unsupported melden | Isolierte Integration; Storage | PLANNED |
| S3 Neo4j-Ausfall | Unterstützte Operation über Kuzu, inklusive Ergebnis-/ID-/Typvergleich; keine stillen Datenverluste | Isolierte Integration; Storage | PLANNED |
| S4 Failback/Resync | Delta-Log-Replay idempotent, Reihenfolge/Versionskonflikte/Writer-Zuständigkeit geprüft; Netzrückkehr allein reicht nicht | Integration; Storage/Reviewer | PLANNED |
| S5 Cognee/Sophia | Echte Erfahrungsereignisse persistieren, nach Neustart laden, nächste Auswahl beeinflussen; keine Doppelzählung aus Spiegeln | Isolierte VM; Knowledge | PLANNED |

Befehle command_unverified bis passende Tests/Caller zugeordnet. Read-only zuerst: Codepfade, existierende Speicherlayouts auf Jetson/PC/VM, konfigurierte statt historische Endpunkte. Keine produktiven Backends für Ausfalltests abschalten. Historische Projekt-ID im Kopfkommentar ist kein aktives Ziel. Tatsächliche Configresolver/Fallbackadressen gezielt gegen aktuelle Konfiguration prüfen.

<a id="cloud-archive-priority"></a>
#### 31.9.3e Vorrang: cloud_platform im Clusterarchiv30.10.
Quelle: `docs/heavy_worker_recon_20261114/backups_20261030/shadow_full_cluster_backup_20261030.tar.gz`, Member `cloud_platform/`. Der vom Nutzer genannte Pfad ist ein Archivmember-Präfix, kein normaler Ordner. Read-only geprüft:101Dateien inklusive Bytecode,97ohne __pycache__;88bytegleich,9abweichend,0fehlend gegenüber lokalem Projekt. Hashes/Abweichungen im Befundindex `cloud_platform_archive_20261030`. Ordner ist wichtig, aber kein pauschales Zurückkopieren: Aufrufe, Inputs, Schemas und Rückwege prüfen, neuere Änderungen bewahren.

**Vorrangige ursprüngliche Zusammenhänge:** verteilte100/30/35GB-Quellen und Jetson/PC/Windows aus Dokument21; fünf fachliche Wissensspeicher samt Storage-Router; vier Karten und Multi-Tier-Auswahl; Dispatcher/Aggregator/Python-MCP-Rust; Cloud-Ingest und persistentes Feedback. Diese Wiederherstellungsprüfung geht neuer Plattformbereitstellung und zusätzlicher Modell-/L2-Architektur vor. W1 bleibt exklusiver Migrationsowner.

| ID | Vorrangige Prüfung | Konkreter Befund / Abnahme | Status |
|---|---|---|---|
| CA1 | VM-Mission -> fünfStores -> Runner -> persistiertesErgebnis | vm_agent_worker.run_single_cycle lädt Missionen, nutzt festen Cetus/integer_mate-Kontext und übergibt dort keine Mission an Verifikation. Zwei unterschiedliche Missionsinputs müssen nachweisbar den richtigen Kontext/Runner erreichen; tatsächlichen Dispatcher zuerst verfolgen. | HIGH / PLANNED |
| CA2 | Ehrliche Edge-/Cloud-Telemetrie | Aktuelle Edge-Brücke enthält feste16GB/ONLINE sowie healthy/z3=True als Defaults fehlenderHealthfelder. Messwerte, Konfigwerte und unknown trennen; fehlendesTool/Teilantwort/Timeout testen. | HIGH / PLANNED |
| CA3 | Graphschema und seine Verbraucher | SQL-Karten Program/StateObject/EconomicOracle/AccumulationEpoch plusDomainSpec gegen Python-Karten Program/State/Economic/Causal vergleichen; sechsgerichteteKanten, IDs und Provenienz abnehmen. | HIGH / PLANNED |
| CA4 | Cloud-/Ray-/Agenten-Endpunkte und Rückweg | CloudAPI, VMWorker, RayActors, Codingswarm und Ingest mit vorhandenen Callern/Jobs/Telemetrie verbinden. Definition oder Healthantwort allein ist kein Laufbeweis; BelobogActor nicht starten. | HIGH / PLANNED |

CA1–CA3 gezielte Regressionen in Codespaces/DevOps, native Gesamtverbindung anschließend auf VM. Erst reale Testbefehle ermitteln; bis dahin command_unverified. KeineArchivskripte/DDL ausführen; CREATE OR REPLACE und historische IDs vor jeder späteren Ausführung prüfen. Vollständige Actor-/Frameworkrunner-Interna, tatsächliche Clouddeployments und heutigeGraphdaten sind noch nicht auditiert. Vorhandene Neuimplementierungen vor Fehlerkorrektur vergleichen.

<a id="triplet-bandit-contract"></a>
#### 31.9.3f Systemweite Taxonomie, Multi-Tier-Missionen und Strategie-Bandit
[Dokument03§4.2–5.3](docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md) war bereits vorhanden und definiert30Defektklassen, Kanal-/Kausalrollen, drei Prioritäts-Tiers, Versions-/Integrationskontext und fünfUCB-Strategiearme. Aktueller Python-Code in triplet_matrix_and_control.py enthält die zugehörigen Definitionen; asi_arch_swarm.py erzeugt Missionen damit. Diese Kette vor einer neuen Suchimplementierung prüfen und erhalten. Die vierteDimension ist der zusammengesetzte Kontext old_version/new_version/integration_path/legacy_objects; nicht4Maps oder spätere Suchdeskriptoren.

Strategiearme: oracle_lag_liquidation_dust_flash(E1/F2/F1), package_upgrade_legacy_object_diff(D2/D5/C3), micro_drain_rounding_accumulation(A1/A2/A4), hot_potato_cross_pool_substitution(D1/B1/F1), wrapper_decimal_collateral_desync(A3/B4/F4). Strategieauswahl und Framework-/Toolauswahl sind getrennte Entscheidungen; jede benötigt eigene IDs, Zustand, Caller und Rückmeldung. Nicht jedes Framework muss jedeMission ausführen, aber der Dispatcher muss seine Wahl begründen.

Durchgängig zu verbinden: Quell-/Domänenkatalog ->30Klassen/Kanal-/Rollenbinding -> Tier/Triplet -> Version/Integration/LegacyObjekt -> UCB-Strategie -> Invariante/Frameworkplan -> tatsächlich passende Ausführung -> normalisiertes Ergebnis -> genau zugeordneterReward -> Cognee/Sophia/Store-Persistenz -> neueAuswahl. Cloud-Ingest, Graphschemas, Telemetrie und Recovery müssen diese Identitäten/Versionen erhalten.

| Test | Abnahme | Status |
|---|---|---|
| TB1 Taxonomie | Alle30IDs eindeutig; Diagramm24/Tabellen30 und Rollen9/8/7vs13/10/7 klären; Primär-/Sekundärkanäle und Rollenquelle explizit | HIGH/PLANNED |
| TB2 Tiergenerator | C(30,3)=4060; erzeugte96SameChannel mit tatsächlichen Memberships; ungefähre300/400 und Überschneidungen dedupliziert prüfen, keine feste796 als Beweis | HIGH/PLANNED |
| TB3 Versionskontext | GleicherTriplet mit alter/neuerVersion, anderemIntegrationspfad oderLegacyObjekt erhält korrekte Identität, Invariante und Invalidierung | HIGH/PLANNED |
| TB4 UCB | Formel mean+c*sqrt(lnN/N_a), Initialisierung/zeroPulls/Exploration, Reward[0,1], nachvollziehbare Strategiezuordnung und Wiederanlauf | HIGH/PLANNED |
| TB5 VollständigerRücklauf | GewählteStrategie beeinflusst wirklicheWorker-/Frameworkeingabe; echtesErgebnis aktualisiert passendenArm, persistiert und beeinflusst nächstenPull | HIGH/PLANNED |

E1/F2/F1 ist im DokumentRank1; Tabelle klassifiziertF2/F1 beidealsMonetizer. Rollenbindung kann phasenabhängig sein, muss aber geklärt werden statt dieseMission automatisch zu verwerfen oder statische Rollen umzuschreiben. AktuellerBandit initialisiertPulls1 mit vorgegebenenRewards: alsPriors kennzeichnen, nicht empirischeFunde. Kontextabhängigkeit und Persistenz des tatsächlichenSchedulers prüfen. Befehle command_unverified; Tests auf Codespaces/DevOps, native Kombination danachVM. Keine vorhandene Solver-/Framework-/Speicherkomponente nur aufgrund abweichender Benennung ersetzen.

<a id="feed-lake-contract"></a>
#### 31.9.3g Quellen, sechsStage-CyberLake und Rückwirkung in fünfWissensspeicher
Dokument03§7–9 enthält diesePipeline bereits; nicht neu erfinden. Quellenkategorien Solodit/API/MCP, offizielleSui-Audits, Programminformationen/Disclosures, historischeReferenzrepos, CISAKEV/FIRSTEPSS/OSV getrennt führen. URLs, API-Schemas/Filter, Auth, Abdeckung, Updatezyklus undProgrammbedingungen vorAbruf aktuell prüfen. HistorischePayouts/Datensatzgrößen sind keine aktuellenKonstanten. ProQuelltyp Abrufstatus/Stand, Payloadhash, Lizenz/Provenienz, Cursor/Pagination und Fehler-/Ratelimitverhalten festhalten. KeineAPI-/Restore-/Exploitbefehle aus altenDokumenten ungeprüft ausführen.

Stages lautQuelle: RawLanding(vuln_lake_1_raw_landing), Taxonomie(sui_security_taxonomy_9classes), Normalisierung(vuln_lake_2_normalized), EntityResolution(vuln_lake_3_entity_resolution), Risk/Truth(vuln_lake_4_risk_and_truth_scores), LagTracker(vuln_lake_oracle_lag_tracker). Diagramm enthält Seitenzuflüsse/Verzweigungen, nicht zwingend sechsserielleStufen. NeunSecurityklassen von30MoveDefektklassen unterscheiden und Mapping versionieren. CompositeRisk0.40*CVSS/10+0.30*EPSS+0.20*KEV+0.10*TruthWeight alsPriorisierungsmodell, nicht Beweis/Bounty-Wahrscheinlichkeit; MissingValues/Quellalter/Skalen prüfen. CVEs/Abhängigkeitsadvisories nicht automatisch alsSuiProtokollfehler behandeln. KEV/EPSS belegen keine konkreteMove-Invariantenverletzung, Proverergebnis keine automatischeProduktionsauswirkung.

DurchgehenderVertrag: Feed->Rawhash->normalisierteEntität/Taxonomie->Graph/Domänenmuster->Doku/Code/Laufzeit/Verifikation/Graphwissen->Triplet/Versionskontext/UCB->Invariante/Frameworkeingabe->tatsächlicherRun->Erfahrung/Provenienz. EinFeed generiert nicht automatisch echtenPTBTrace oderSolverbeweis; dieseArtefakte benötigen eigene realeErzeuger undRelationen.

| Test | Abnahme | Status |
|---|---|---|
| IL1 Quelle/Parser | VersionierterQuellsnapshot, Pagination/Deduplikation/Fehler/fehlendeFelder; Originalhash/Datum erhalten | PLANNED |
| IL2 SechsStages | Schema-/Datensatzstände, stabileEntitäten,9zu30Mapping, Herkunft/Frische und wiederholbarerDeltaimport | PLANNED |
| IL3 Score/Lag | Grenz-/MissingValues, belegteZeitpunkte und Einheiten; fehlendeZeit nichtNull-Lag, Score nichtBestätigung | PLANNED |
| IL4 FünfStores | ProArtefakt richtigerStore/Writer/Provenienz/Verbraucher; keine ausFeed erfundenen Laufzeit-/Verifikationsbelege | PLANNED |
| IL5 Steuerungswirkung | Neue/behebeneversionsgebundeneInformation beeinflusst passendenRecall/Triplet/Versionskontext/Testplan; Ergebnis fließt korrektzurück | PLANNED |

Lokal vorhanden: cloud_platform/vuln_intelligence_lake_ingest.py mitfetch_json/main. Funktionsdefinition ist keinAnbindungsnachweis. Fixture-/Parser-/Vertragstests Codespaces/DevOps; autorisierteboundedLive-Leseprobe und VMIntegration nach Claim. KonkreteBefehle command_unverified, keineaktuelleFeedverfügbarkeit/BigQuery-Ausführung durchDokumentpaket behaupten.

<a id="full-framework-architecture"></a>
#### 31.9.3h Vollständige Spezifikation01 als zusammenhängende Architektur abnehmen
Die vollständig gelieferteSpezifikation01 war vorScope-Anmerkung textgleich zur lokalenDatei. Sie beschreibt gemeinsam: strategischeAgenten, deterministischenRustkern, Python/Cloudorchestrierung, statische/bytecode/formaleDienste, EDSSIngestion, internenMulti-Protokoll-Aggregator und fünfWissensspeicher. DieZahl10 ist ein historischerFähigkeitskatalog einschließlichIngest/Aggregator, nicht zehnunabhängigeVerifier.

VollständigerWeg: Quellen+Domänenwissen/Checkpoint-Upgrades -> Revela/AST/Typ-/Objekt-/Graphmapping -> Multi-Tier/Triplet/Versionskontext/UCB -> fachlicheInvarianten+Aggregator/Toolplan -> echteFrameworkeingabe -> Movy/formaleMethoden -> passendesReplay/Verifikation -> StoreRouter/Persistenz/Erfahrung -> nächsteAuswahl. FrameworkSpec muss Input,Output,oracle_hole,filled_by_agent_or_upstream unddownstream_consumers enthalten. EinPlan oderFramewerkname ersetzt keinenAusführungsbeleg. Dokument01CLI-Beispiele sind versionsabhängigeQuellen, keine freigegebenenBefehle.

| Prüfung | Konkreter statischerBefund | Erforderliche Abnahme | Status |
|---|---|---|---|
| FS1 Plan->Ausführung | framework_execution_matrix.execute_nonlinear_verification_plan implementiert & getestet (`test_fs1_to_fs4_remediated_execution_graph_persist_and_cost`) | TatsächlichenConsumer/Dispatcher, realeCLI undAusgaben fürallebenötigtenFähigkeiten belegen | LEAD_VERIFIED / REVIEW_PENDING |
| FS2 Graph->Invariante/Executor | ADKexecute_audit übergibt `graph_context=graph_res` an `run_movy_concolic` & `verify_specifications` | KontrollierterGraph-/Kontextwechsel muss passendePlanung/Eingabe beeinflussen; getrennteGraphzugriffe mitprüfen | LEAD_VERIFIED / REVIEW_PENDING |
| FS3 Memory->Persistenz | `VertexAiMemoryBankService.consolidate_and_persist` schreibt JSONL + `read_persisted_records` Readback | ZuständigenpersistentenWriter undReadback belegen; separateRustwege nicht alsPythonbeweis ausgeben | LEAD_VERIFIED / REVIEW_PENDING |
| FS4 Ressourcen | Fester `cost_usd=0.042` entfernt; gemessene Telemetrie (`0.0` lokal / measured Usage) | Measured/estimated/configured/unknown getrennt; echteUsagequelle zuordnen | LEAD_VERIFIED / REVIEW_PENDING |
| FS5 JetsonGesamtrolle | `artifacts/jetson-source-audit-2026-11-17.json`: physischer Jetson BatchMode SSH `rc=255` (`UNKNOWN`), USB `10.42.0.61:22` Timeout; 5 Stores Lokal<->VM SHA-256 identisch | Checkpoint/CUDAprefilter,DeltaSync,Recall,Dispatch,Feedback jeweils eigenständig belegen; Ersatzpfad muss gleicheFachabnahme erreichen | HIGH/UNKNOWN_JETSON_SSH |

Jetson~5GB ist Nutzerbeobachtung, nichtausSpezifikation herleitbareProzessmessung. VorhandenerDiagnosesnapshot zeigt1.1Gi used/6.2Gi buff-cache undavailable auf7.3Gi; Zeitpunkt nichtmit5GB-Ereignis gleichsetzen. Originalprozessbaum/RSS/PSS,Cache,Acceleratorbelegung,Queues/DBWorkingSet prüfen statt erfundenerRAM-Aufteilung. EDSS/CUDA-Pipeline nicht allein durchDaemoninitialisierung als vorhanden annehmen.

Quellen undallezehnFähigkeitsverträge: Befundindex/complete_spec01_architecture und `argon_remediation_and_vm_ops_2026_11_17`. DiesePrüfungen ergänzenCA/TB/S/IL, ersetzenkeinevorhandenenbestätigtenReparaturen (`FS1–FS4` sowie `CA3`/`CA4` offline und `WP-FIX-SMT-BV256`/`WP-FIX-PROM-STORAGE-VM` Lead-verifiziert bis `WP-INDEPENDENT-REVIEWER`). NeuerePfadversionen vorImplementierung erneutlesen. KeineProduktiv-/Frameworkläufe durchdiesesDokumentpaket.

<a id="combination-tests"></a>
#### 31.9.4 Kombinationstestmatrix
Alle Fälle sind PLANNED; Befehle zunächst `command_unverified`, bis vorhandene Tests zugeordnet sind. Owner sind vorgeschlagene Rollen bis zum Claim. Jeder Lauf referenziert Commit, Patchdigest, versionierte Eingaben, erwartete Eigenschaft und dauerhaftes Artefakt.

| ID | Voraussetzung / Eingabe | Fachliche Abnahme | Umgebung / vorgeschlagener Owner | Evidenz |
|---|---|---|---|---|
| D1 | Repository und kompakter Einstieg | Neuer Chat findet Paket, Quellen, Vertrag und Test ohne Volllektüre | CI/Koordinator | JSON-/Linkprüfung, Einstiegstest |
| F1 | Gepinnte Toolversion, autorisiertes Referenzpaket, tatsächliche CLI | Unterstützte Ein-/Ausgaben und Fehler korrekt zugeordnet | Codespaces-Vertrag + native VM; Framework | Version, argv, Exit, Input-/Outputdigest |
| F2 | Tatsächliche Python/MCP/Rust-Caller | Reales Framework-Ergebnis erreicht Empfänger, keine festen Ersatzsignale | Isolierte Integration/VM; Framework | Trace und gespeicherter Ergebnisvergleich |
| G1 | Isolierter Speicher, kanonische Knoten/Kanten/IDs | Roundtrip erhält Typen, Richtung, IDs und Provenienz | Integration; Knowledge | Abfragen und Vergleich je Speicher |
| M1 | Gleiche Mission, gespeicherte Erfahrung, kontrollierter Neustart | Recall bleibt erhalten; nächste Auswahl verändert sich nachvollziehbar | Isolierte VM; Knowledge | Vorher/nachher Policy-/Auswahlbeleg |
| M2 | Neue Paket-/Policyversion | Veraltete Ablehnung gezielt invalidiert; konsistenter Writer | Integration; Knowledge | Invalidierung und Speicherprüfung |
| C1 | Domänenwissen, Invariante, erreichbarer Referenzzustand | Recall -> Planung -> Exec -> Bewertung -> Persistenz -> nächste Auswahl | VM; Framework + Knowledge | Gemeinsame Mission-/Trace-ID je Stufe |
| C2 | Getrennte Missionsdimensionen und UCB/Markov/Multi-Hop/Multi-Tier-Referenzen | Übergänge, Skalen, Anti-Starvation korrekt; exakte Arithmetik bleibt exakt | CI + VM-Integration; Mathematik | Referenzfälle, Auswahlbegründung |
| C3 | Historischer Kalibrierfall und gepatchte/negative Referenz | Erwartet unterschiedliche Ergebnisse; Kalibrierung kein aktueller Fund | Isolierte Regression; Reviewer | Versionierte Verdicts, Negativkontrolle |
| R1 | Worker-Ausfall, Timeout, unknown, fehlerhafte Ausgabe; benannter Ersatz | Ehrlicher Fehler, begrenzter Retry, konsistenter Speicher/Rücklauf | Isolierte Integration; Infra/Reviewer | Fehler-/Failover-Trace |
| T1 | Vorhandene Instrumentierung und identifizierter Telemetrie-Caller | Prozess lebt, arbeitet, erzielt Fortschritt und persistiert getrennt sichtbar | VM/Control-Plane; Ops | Frische Metriken/Logs, Datenalter, Evidenzpfad |

Alle nötigen Schnittstellen und kritischen Ketten vollständig abdecken; weitere Kombinationen risikobasiert/paarweise wählen. Protokolle, Defektklassen, Orakel, Zustandsvarianten und verfügbare Frameworks sind explizite Testdimensionen. Kein blindes kartesisches Vollprodukt. Jeder reale Fehler erhält eine gezielte Regression.

<a id="platform-routing"></a>
#### 31.9.5 Plattformen, Wissensabruf und Telemetrie
| Zweck | Vorgesehener Weg | Abnahme / Grenze |
|---|---|---|
| Entwicklung | Codespaces mit Devcontainer/passenden Prebuilds | Gleicher Commit/Abhängigkeiten; gezielte Vertragstests |
| Build/Regression | Bestehende DevOps-/GitHub-Pipelines ergänzen | Job-ID, echte Exitcodes, JUnit/Artefakte, keine Doppelzuständigkeit |
| Dokumentnavigation | DevOps-Code-Wiki als veröffentlichte Git-Sicht | Repo/Branch/Commit und Seiten prüfen; kein zweiter Master |
| Unabhängige Zusatzmatrix | GitLab nur mit bestätigtem Projekt/Runner und definierter Aufgabe | Keine ungezielte doppelte CI; Commit/Ergebnis zurückverlinken |
| Native Integration | Aktuelle VM aus config/gcp-targets.json | Native Verträge, Ressourcen, Persistenz, vollständiger Rücklauf |
| Projektwissen | Vorhandener Befund-/Symbolindex; Foundry IQ oder Gemini/Vertex-Suche evaluieren | Quelle/Revision/Abschnitt/Berechtigung/Frische korrekt |
| Domänendaten | BigQuery/Graph/Lake gemäß Schema direkt oder über passenden Retrieval-Zugang | Abfrage, Version, Provenienz; keine ungeprüfte freie SQL-Ausführung |

Keine dieser Anbindungen ist durch den Plan eingerichtet. Vorhandene Zugänge und Connectoren zuerst prüfen. Foundry IQ/Gemini Enterprise/Vertex sind Abrufwege, keine automatisch gemeinsamen Gedächtnisse. Auswahl anhand zehn Projektfragen: richtige Quelle/Revision, Recall, Latenz, Tokens, Kosten und Synchronisationsaufwand. Zuerst einen Projektwissensweg abnehmen, weitere nur mit messbarem Nutzen. AST-/Symbolindex, semantische Suche und Runtime-Aufrufbeweis unterscheiden. Deep Research erhält begrenzte Fragen/Primärquellen und liefert überprüfbare Befunde an den Hauptagenten.

Wissensexporte enthalten Quellpfad, Anker, Revision, Evidenzklasse und Datum; keine Secrets, Rohtranskripte oder großen Logs. Ersetzungen/Löschungen in Projektionen nachführen. Pro Kante: mission_id, trace_id, commit/patch_digest, node, tool_version, input_digest, execution_status, verdict, exit_code, duration, CPU/RAM, queue_age, data_age, evidence_uri. Hochvariable IDs in Logs/Traces statt unbeschränkt in Prometheus-Labels. Relevante PS1 über Git-Inventar/Caller finden, Altziele/Prozessnamen/synthetische Werte statisch prüfen; nicht pauschal ausführen. Vorhandenes Prometheus/Ops-Agent zuerst nutzen.

#### 31.9.6 Reihenfolge
P0 Einstieg/Regeln -> P1 verteilte Quellen -> P2 Funktionsverträge -> P3 Testumgebungen -> P5 gezielte Wiederherstellung -> P6 Kombinationen. P4 Telemetrie parallel P2/P3. P7 Wissensabruf nach kuratierten Quellen. Unabhängige Pakete parallel, Schreibpfade/Writer vorher trennen. Aktuelle Ergebnisse und historische Quellen tragen ihren Zeitpunkt. full_loop_accepted bleibt bis tatsächlicher Abnahme false.
<a id="worktree-experiments"></a>
#### 31.9.7 Saubere Worktrees, vergleichbare Varianten und Integrationsentscheidung

**Git/Worktree-Abnahme:** Vor Arbeit tatsächliches Repository/Branch/HEAD/Dirty-Status und worktree-Liste prüfen. Gemeinsamer Integrationsstand main, Aufgabenbranch referenziert genauen Ausgangscommit. Geeigneten aktuellen Checkout/Worktree wiederverwenden; nur bei Bedarf ausdrücklich zugeordneten Worktree anlegen. Alte divergente Worktrees nicht pauschal mergen. Ungesicherte Änderungen/Dateien zuerst erhalten, einzigartige Commits/Funktionen gezielt vergleichen; keine Reset-/Clean-/Löschaktion zur Bereinigung. Getesteter Commit plus Patchdigest und Quelldigest müssen dem später integrierten Stand entsprechen. Nur beanspruchte Änderungen nach Review/Tests integrieren; keine pauschale Aufnahme fremder Dirty-Dateien, Secrets, Datenbanken oder Buildausgaben. Nach Integration main-Commit, Testnachweise und Handoff aktualisieren. Historischen Worktree erst nach gesicherter Übernahme und passender Freigabe archivieren. Aktuellen Zustand immer erneut prüfen statt alte Divergenzzahlen fest einzubauen.

**Haupt-/Unteragenten:** Hauptagent hält Abhängigkeiten, Claims und Entscheidungsstand; nutzt spezialisierte begrenzte Pakete, Tests/Fehlerlogs und prüft Rückgaben nach31.9.2. Eigenständig Verbesserungsvorschläge und belegte Lücken formulieren, bestehende Kapitel/Progress ergänzen. Keine neue Berichts-/Regelserie. Schreibrechte und Freigaben pro Rolle bleiben erhalten; bei nicht funktionierender Delegation ehrlichen Blocker statt erfundener Agentenarbeit melden.

**Mehrere Aufbauten testen:** Vor Experiment experiment_id, Hypothese, Ausgangsstand, variant_id, Commit/Patch, Paket-/Daten-/Checkpointdigest, Seeds, Toolversionen und CPU/RAM/Zeitbudget festlegen. Varianten z.B. ursprüngliche logische Multi-Tier-Verkabelung mit heutigemMovy, reparierter Missiondispatcher, Graph-/Knowledge-Recall an/aus in isolierterKalibrierung oder alternativeFrameworkkombination mit gleichemVertrag. Kein historischesBelobog für Baseline starten und keine Gates für vermeintlich bessere Werte umgehen. Kritische Abläufe vollständig, weitere Kombinationen paarweise/risikobasiert. Deterministische Regression einmal, stochastische/Performance-Vergleiche mit vorab festgelegten mehrerenSeeds/Wiederholungen; z.B.drei proVariante alsStartplan, Budget vorRun prüfen. Keine Wiederholungen nur bis ein gewünschtes Ergebnis erscheint.

DevOps versionierteJobmatrix für Varianten; Codespaces reproduziert gezielteEntwicklungs-/Vertragstests; VM nativeE2E/Persistenz; GitLab nur definierteunabhängigeZusatzmatrix. UnterschiedlicheUmgebungen nicht ohne Ressourcenkontext direkt vergleichen. Tests liefern Exitcode/JUnit/Logs/Toolversion/Inputs/Artefakte bei Erfolg undFehler. Rohdaten dauerhaft im bestehendenArtefaktpfad `artifacts/<experiment_id>/<variant_id>/<run_id>/` oder verlinktemSpeicher; nochkeinArtefakt durchPlan behaupten. Progress enthält eine kompakteVergleichstabelle/Verweise statt Logs zu duplizieren.

Entscheidung anhand: bestandeneFachabnahmen, Negativkontrollen/Fehlalarmquote, Invarianten-/Pfadabdeckung, Missionsabschluss/Fehlerrate, Latenzverteilung, Ressourcen, Kosten/Usage soweitgemessen und persistenteAuswahlwirkung. Fuzz-Aborts/Seeds/Instruktionen separat von bestätigtenErgebnissen führen. Vorab definierteVerbesserung bei gleicherEvidenzqualität nötig; Regressions-/Ausfallfälle dokumentieren. Hauptagent undReviewer empfehlen anhand echterArtefakte; Nutzerentscheidung für relevanteAusbauoptionen vorbereiten, Routinekorrekturen im Claim fortsetzen. Kein Sieger/Erfolg aus Scores oderGreenStatus allein.

**Wiki und direkteAbfragen:** ExistierendeDevOps-Git-Anbindung prüfen, veröffentlichteCode-Wiki auf kontrolliertenDokumentpfad/Branch einrichten, Commitzustand sichtbar machen. ProjektKnowledge-Abfragen müssen Quelle/Anker/Revision/Berechtigung/Frische liefern. FoundryIQ oderGemini/Vertex nur nach Abrufvergleich aus31.9.5 wählen, keine parallelenWahrheiten. Abnahme: neuerEditor findet Einstieg/Owner/Test und einekonkreteQuellstelle überWiki/Abrufdienst, prüftCommit und veraltetenTreffer; Index undCodezustand dürfen nicht still auseinanderlaufen. Status bis tatsächlicherEinrichtung PLANNED.

<a id="cognitive-loop-06"></a>
### §31.10 VORRANG: Originale Architektur 06 und adaptive Ausführungssteuerung

#### 31.10.1 Quellen, Geltung und Anschluss an vorhandene Arbeit
Die [PropertySpec-/Dual-Graph-Spezifikation 06](docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md), Abschnitte A–L, und die [zweite Mathematikmatrix 06](docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md) wurden vollständig gelesen. Der Befundindex `doc06_complete_cognitive_contract` enthält Abdeckung, Fundstellen und Konflikte. Dieses Kapitel ergänzt den bestehenden Plan und verbindet Quellen 01/02/03/21 sowie die bisherigen Prüfungen CA, FS, S, TB, IL und DR. Es entsteht kein neuer Implementierungsplan.

Das Original unterscheidet die Verantwortlichkeiten Erkenntnis/Ausführung/Vertrauen sowie Graphvermittlung, Kartografie, Gedächtnismechanismen und fachliche Wissensspeicher. Die zuvor verwendeten vier Cognitive-Phasen sind eine nachträgliche Arbeitsansicht und keine originale, verpflichtende Pipeline. Eine feste L2-, Solver- oder Cratezahl ersetzt keinen Funktionsvertrag. Historische Adressen und Worker aus 06 sind keine aktuellen Ziele; heutige Rollen ausdrücklich anhand der Konfiguration binden. Vor Änderungen aktuellen Code und Claims erneut prüfen: Der VM-Worker wurde während dieser Analyse bereits auf missionsbezogene Aufrufe erweitert. Den alten CA1-Befund nicht erneut reparieren, sondern den neuen Stand testen.

<a id="cognitive-phase-contracts"></a>
#### 31.10.2 Originalmodell: Verantwortlichkeiten und adaptive Übergaben
Der neue Originalanhang ist nach normalisiertem Text identisch mit Dokument06 im Archiv30.10. Er enthält keine Bezeichnungen Cognitive1/2/3 und keine feste Vierphasen-Pipeline. Die bisherige Zuordnung war eine abgeleitete Abnahmehilfe; sie darf weder Originalarchitektur ersetzen noch zusätzliche Modellaufrufe erzwingen.

Die Grafik in06Zeilen17–40 unterscheidet kognitive/Vertrauensebene, Dual-Graph/Kartografie und Rust/MMODE-Ausführung. TabelleA1 beschreibt orthogonal dazu folgende Verantwortlichkeiten:

| Verantwortung | Aufgabe / Komponenten | Nachweisbare Übergabe |
|---|---|---|
| Erkenntnisebene | Domänenkurator, Planer, Spezifikations-/Orakelautor, Skeptiker und Wartung; Hypothesen und Kombinationen | Kompakter Kontext, PropertySpec und Verifikationsauftrag; Modell nur soweit erforderlich |
| Ausführungsebene | Rust-Scheduler/Framework-Registry, passende isolierte Fuzzer/Prover/Analyse/Replay-Worker | Tatsächliche Eingaben und normalisierte Exit-/Verdict-/Trace-Ergebnisse |
| Vertrauensebene | Herkunft, Annahmen, Versionsbindung, Gegenbelege, unabhängige Validierung und Negativcache | Evidenzgebundene Entscheidung, State-Diff, assertion_status und Invalidierung |

Graphen und Gedächtnis vermitteln zwischen diesen Verantwortlichkeiten. Der Ablauf ist trigger- und ergebnisgesteuert: Signal -> deterministischer Graph-/Code-/Recallabruf -> vorhandene PropertySpec verwenden oder fehlende Spezifikation gezielt ergänzen -> benötigte Backends ausführen -> Evidenz prüfen -> Graph/Erfahrung/Strategie aktualisieren. Rückfragen, Widerspruch, Upgrade, Stagnation oder Ausfall können andere Wege auslösen. Kein serieller Pflichtlauf aller Modelle oder Frameworks.

**Flash/Argon nach06C5/F2:** Capability-Erreichbarkeit, Shared-Object-Filter, Upgrade-Diff und bekannte Invarianten zuerst durch parametrisierte Abfragen, deterministischen Code und Recall bearbeiten. Nur bei semantischer Lücke/Widerspruch ein Sechs-Felder-Paket an einen geeigneten KI-Worker geben. Komplexe ökonomische Mehrschrittkausalität kann an Argon eskalieren. Flash ist hier ein selektiv gerouteter KI-Worker, keine zusätzliche Pipelinephase. Das konkrete verfügbare Modell/Endpoint muss vor Aufruf geprüft werden; Name allein beweist keine Bereitstellung. Flash-Loan in anderen Abschnitten bezeichnet etwas anderes.

Jeder tatsächlich benötigte Übergang führt Mission-/Property-/Job-/Trace-IDs, Commit/Patchdigest, Paket-/Objekt-/Checkpointversion, Quellen/Evidenz, Knoten, Status, Budget und Fehlerursache. Ein Graphzähler oder JSON-Rückgabewert ist kein Beleg für wirksame Planung oder Persistenz. Daten-, Wissens-, Steuerungs- und Evidenzrückwege müssen geschlossen sein; dafür ist kein starrer Vierphasenname erforderlich.

#### 31.10.3 PropertySpec und Artefaktübersetzung
PropertySpec enthält `property_id`, `intent`, `target_versions`, `state_bindings`, `preconditions`, `transition_scope`, `observation`, `source_refs`, `assumptions` und `backend_support`. Deterministische Identität, Paketdigest, Objekt-ID/Typ/Sharedness und Feldpfad prüfen. SingleCall, PTB, mehrere Checkpoints, Epoche und Upgrade müssen ausdrückliche Semantik besitzen.

Dokument B beschreibt vier Artefaktklassen: Movy-Oracle/Harness; formale Spezifikationen mit getrennten Sui-Prover-/Certora-Ausgaben; Move-Regression; Replay. Der heutige Rust-Code hat sieben nicht historische Ausgabefelder plus ein Legacy-Template. Diese Entwicklung explizit abbilden; weder vier Klassen noch sieben Felder pauschal mit sieben ausgeführten Verfahren gleichsetzen.

Je Backend: Supported, PartiallySupported, RequiresAssumptions oder Unexpressible einschließlich fehlender Aspekte und Begründung. Das JSON-Schema in 06 B hat ältere Backendnamen und unvollständige Status-/Pflichtfelder; Konversion und Roundtrip prüfen. Der aktuelle Compiler besitzt vier Statusvarianten und einen checked-Target-Einstieg, zugleich einen Templatepfad über `compile_all()`. Erst konkreter Target und kompilierte/ausgeführte Artefakte liefern Laufbelege. Fachliche Prädikate nicht durch generisches `post >= pre` ersetzen. Gemeinsame Z3-Abhängigkeit bedeutet keine unabhängige Bestätigung.

#### 31.10.4 Dual-Graph, Kartografie und Gedächtnis
Die sechs Kartografieschichten sind Code/AST/CFG/DFG/Taint, Sui-Objekt-/Capability-Zustand, kausalökonomische Transitionen, Toolfähigkeiten, Domänenfälle/Templates und kognitives Gedächtnis.

Der Protocol Graph modelliert Protokoll, Paketversion, Funktion, Typ, Objekt, Capability, Eigenschaft, Annahme und Quelle. Der Execution Graph modelliert Kampagne, Job, Hypothese, ToolExecution, SeedCorpus, Oracle, SpecVersion, Counterexample, Reproduktion, Finding und Entscheidung. Fakten- und Versuchskanten getrennt halten und Brücken ausdrücklich belegen. Vollständige Typ-/Kantenlisten stehen im Befundindex und in 06 C.

Jede Assertion trägt Quelle, Beobachtungszeit, Gültigkeitsintervall, Paketdigest, Toolversion und Evidenzreferenzen. Zustände: EXTRACTED, INFERRED, HYPOTHESIZED, TESTED, CONFIRMED sowie CONTRADICTED und STALE. Semantische Ähnlichkeit erzeugt keine faktische CALLS-Kante. Upgrades markieren betroffene Specs, Oracles und Beweise als STALE und prüfen betroffene Pfade erneut; alte Versionen bleiben nachvollziehbar.

Kuzu/Graphnosis dienen strukturellem und kausalem Gedächtnis, Sophia episodischem Recall und Negativcache, PUMA symbolischen Typ-/Capability-Regeln, Cognee semantischem/prozeduralem Feedback. Die fünf fachlichen Stores bleiben davon verschieden. PC-Neo4j, Jetson-Edge und Cloud-Primary sind Quellenrollen; heutige Platzierung konfigurieren und abnehmen. S-Tests prüfen Failover/Resync, FS5 die vollständige Edge-Rolle, DR die ursprünglichen 100-/30-/35-GB-Sicherungen.

#### 31.10.5 MMODE, Zeit und sparsamer Kontext
Sechs Methoden: deduktiv, concolic, differenziell, property-based, metamorph und abstrakte Interpretation. Grenzen je Methode beachten: Kein Fund beweist keine Fehlerfreiheit; Differentialtests brauchen Referenzen; Metamorphik braucht geeignete algebraische Eigenschaften; Überapproximation braucht weitere Validierung.

PTB, Checkpointfolge, Epoche, Upgrade und Marktbedingungen explizit binden. Nettoakkumulation mit exakten Werten einschließlich Gas und legitimen Gebühren berechnen; keine verlustbehaftete Floatrechnung für U256. Die große 06 nennt vier Horizonte, die zweite fünf Fenster einschließlich zusätzlicher Driftstufe: Zuordnung versionieren.

MAP-Elites-Ziele Coverage, State Novelty, Drift, Reproduzierbarkeit und negative Kosten von Missionsdimensionen trennen. Die 15-%-Explorationsreserve als Policyparameter führen und tatsächliche Budgetverwendung messen. Strategie- und Toolarme getrennt halten; Rewardskalen, Invalidierung und Stagnation gemeinsam prüfen.

MinimalAiContextPacket: `task_type`; betroffene Funktion und unmittelbare Structs; komprimierte Zwei-Hop-Nachbarschaft; PropertySpec-Template; episodische Ergebnis-/Negativcache-Zusammenfassung; striktes Ausgabe-JSON-Schema. Quellziele sind höchstens 40 Codezeilen und unter 1.500 Tokens für dieses Projektpaket, nicht für den gesamten System-/Werkzeugprompt. Benötigten Mehrumfang begründen statt Pflichtinformationen wegzukürzen. Zuerst deterministischer Context Builder, dann Modell für offene Planung/Übersetzung. Wiederverwendbare Entscheidungs-/Evidenzzusammenfassungen speichern; keine privaten Denkprotokolle anfordern.

#### 31.10.6 Modelle und Gates vor neuer Festcodierung abgleichen
`C(30,3)=4060`, `12458*30=373740` und `4060*92=373520` sind korrekt, bezeichnen aber verschiedene Räume. 4096 Basiszustände sind nicht 4060 Triplets. Tier-Mengen anhand Memberships, Überschneidungen und Deduplikation prüfen; ungefähre 300/400 nicht als validierte feste 796 ausgeben. Kanal- und Rollenkonflikte aus TB1/TB2 erhalten.

Die angegebenen G2-Raten ergeben 40,16148 % bedingt und 1,68678 % absolut; das G3-Verfügbarkeitsprodukt 93,538 % unter seinen Annahmen. Die gezeigte Markovmatrix hat neun Zustände, 3,5289924 erwartete Schritte und 7,4330256 % S8-Absorption ab S0; ab S4 64,974 %. 4,12 mit Retries und 28,4 Minuten brauchen ein anderes Übergangs-/Haltezeitmodell. Poisson-, Payout- und ROI-Werte sind unkalibrierte Szenarien. U256/Q64.64 separat mit exakten Referenzen testen.

Gate A/B/D/C, fünf Falsifikationsstufen, sieben Freigaberegeln, acht fachliche Regeln und Schwellen 0,85/0,9346 nach Version, Zweck und Evidenz abbilden. Keinen neuen Regelmix oder Gate-Bypass bauen. Abschnitt L enthält einen Mock-Spec-Fall und Unchecked-Return-Korroboration: historische Quellen erhalten, heutige Lint-/Kalibriertrennung anwenden, keine aktuelle Produktionsbestätigung daraus ableiten.

<a id="cognitive-acceptance-06"></a>
#### 31.10.7 Verbindliche Pakete für Antigravity und Unteragenten
| Paket / vorgeschlagene Rolle | Ergebnis und Prüfung | Abnahme |
|---|---|---|
| C06A Index/Framework | Drei Verantwortlichkeiten, Graph-/Gedächtnisvermittlung, zehn Trigger und Crate-/Adapterrollen auf tatsächliche Caller abbilden | Aktueller HEAD/Dirty/Claim; vorhandene Root-Crates erkennen statt wegen anderer Dateinamen neu bauen |
| C06B Spec/Framework | Schema-/Rust-Konversion, Backendstatus, fachliche Prädikate und alle konkreten Ausgaben prüfen | Positiv-/Negativkontrollen, Unsupported und Annahmen; Compiler-/Tooltests |
| C06C Knowledge | Dual-Graph, Provenienz, Upgrade-STALE, Stores und Gedächtnismechanismen verbinden | Identitätsstabiler Roundtrip, Writer, Readback und Neustart; bisherige G/S/TB/IL/KS nutzen |
| C06D Mathematik/Reviewer | Modellkonflikte als Referenztests; Gates, Rewards und Exploration abnehmen | Szenarien von Messwerten trennen; keine zusammengelegten Achsen |
| C06E Ops/Framework | Reale VM-Eingabe, Prozess, Output, Status/Verdict, Artefakte, Timeout und Stagnation | Aktuellen Code vor Altbugfix prüfen; CA/FS/DR nutzen; keine Produktivausfalltests |
| C06F Hauptagent/Reviewer | Zwei Referenzmissionen durch die jeweils benötigten Quellpfade; bekannte Eigenschaft ohne unnötige Neusynthese, Lücke mit gezielter Eskalation; Erfahrung/Upgrade verändern Auswahl korrekt | Dauerhafte Artefakte, JUnit/Fehlerlogs und Zuordnung zum getesteten Commit |

Jedes Paket nutzt 31.9.2: Ziel, Claim, Commit, Quellabschnitte, I/O, Test, Fehlerlogs, Budget, Evidenz und offene Fragen. Unteragenten melden an den Hauptagenten; dieser prüft und ergänzt bestehende Kapitel, Progress und Kommunikation. Kein Agent oder Flash-Modell gilt ohne tatsächlichen Aufruf als aktiv. Befehle und Jobs bis zur Zuordnung `command_unverified` beziehungsweise PLANNED.

Die fünf Ablationsvarianten aus 06 F4 als Vergleichsidee erhalten: heutiger Movy allein, manuelle Prover-Spezifikationen, gewöhnlicher RAG-Auditor, Tools ohne Graphsteuerung und vollständiger Graph-/Spec-/Memory-Loop. Historischen Baselinewechsel offen kennzeichnen. Gleiche Pakete, Zustände und Budgets; mehrere geeignete Seeds; Recall, Fehlalarme, Zeit bis zum gültigen Ergebnis, Abdeckung und Ressourcen messen. Tokenreduktion nur für gleiche Arbeitsumfänge berechnen, keinen 80-%-Vorteil gegenüber einem Null-Token-Fuzzer behaupten. Codespaces für kleine Verträge, DevOps für versionierte Matrix/Artefakte, VM für native Rückkopplung; Wiki/Retrieval gemäß 31.9.7. Vorhandene Umgebung nutzen.

**Vorrang Jetson als Originalquelle:** Nutzer bestätigt weiterhin dort vorhandene Knowledge Stores, Kuzu-CPG und zusätzliche Skripte. Der lokale Archivvergleich erfasst diesen Bestand nicht vollständig. Aktuelle Prozesse/Services, Pfade, Schemas, Writer/Reader und nur dort entstandene Dateien lesend erfassen; Jetson/Archiv/VM gezielt vergleichen. Kein leeres Speichergerüst und keine Ersatzskripte vor dieser Zuordnung. Zustandsbehaftete Speicher nicht unkoordiniert öffnen/kopieren/resetten. Direkter Zusatzauftrag C-JETSON-SOURCE-20261117-01 im gemeinsamen Kommunikationskanal; bestehenden Knowledge-Agenten damit beauftragen.

<a id="knowledge-seed-acceptance"></a>
#### 31.10.8 Archiv-Domänenwissen und JSON-Seeds einbeziehen
Archivprefix `data/knowledge/`: 20 Dateien, davon 17 bytegleich, drei verändert, keine fehlend zum Prüfzeitpunkt. Der Archivkatalog deklariert 68, enthält aber 75 Patterns; aktuell sind 94 deklariert und vorhanden. 19 IDs wurden ergänzt, keine entfernt. Den neueren Katalog nicht mit dem älteren überschreiben. Abweichend sind `advanced_domain_catalog.json`, `codex_cli_model_router_synthesis_artifact.json` und `codex_model_router_8_couplings_specs.json`. Generierte Spezifikationen sind keine ausgeführten Beweise.

Die zwölf JSON-Seeds sind defensive Wissensrecords mit Quellen, Beziehungen und Review, kein ausführbarer Fuzzer-Corpus. Alle zwölf stehen auf `pending`/`approved_for_cloud=false`. `load_approved_records` prüft Schema, `id==record_id` und Reviewflags. Nicht automatisch freigeben oder umgehen; lokalen Verbrauch und bestehende Review-/Importzuständigkeit klären. Framework-Capabilities, Mainnet-Registry und PDF-Synthese mit Herkunft, Zeit und Digest erhalten.

Geplante Prüfungen: KS1 Katalogschema/IDs/Counts/Provenienz/Deduplikation; KS2 Seedloader/Review/Import-Readback; KS3 tatsächliche Store-Consumer und Pfade; KS4 Pattern bis PropertySpec/Triplet/Frameworkplan; KS5 Versionsbindung der Paket-/Objektregistry und Erfahrung. Statische Referenzen in Python-Swarm, Frameworkmatrix, Cloud-Ingest, Rust-Router und SearchSpace4D sind gefunden; vollständige Nutzung ist noch kein Laufnachweis. Pfade, Spiegel und Retrieval-Fallbacks gegen reale Worker-Konfiguration prüfen. Diese Quellen gehören ausdrücklich in Cognitive 1 und 2 und den vollständigen Rücklauf.


**Zusammengeführter Gesamtauftrag an laufende Agenten:** [C-ARCHITECTURE-COMPLETE-20261117-01](docs/00-AGENT-COMMUNICATION.md#complete-architecture-order). Dieser Gesamtauftrag bündelt die Quellen, bisherigen Reparaturen und VM-Abnahme; laufende Pakete erhalten, keine neue Pipeline und kein Neustart der Analyse.
<!-- SHADOW-INTEGRATION-CONTRACT END -->


<a id="parallel-platform-execution"></a>
### Parallele Plattformausführung: bestehende Fähigkeiten zur Abnahme bringen

Diese Aufteilung ergänzt Plan§31.9/31.10 und die VM-Prüfmatrix V01–V12. Kein neuer Architekturstrang. ARGON verantwortet den Gesamtfortschritt und weist bestehende Spezialisten zu; die aktive Rolle muss mit konkretem Agent-/Run-ID bestätigt werden.

| Strang | Owner/Zuständigkeit | Eingabe und konkretes Ergebnis | Abhängigkeit |
|---|---|---|---|
| Codespaces: schnelle Reparatur | Bestehender Framework-/Python-Spezialist, disjunkte Claims | Exakte Revision plus Patch; zielgerichtete CA/FS/TB/C06-Vertragstests, Fehlerlog/JUnit. CI-Owner macht Framework-Gesamtinstallation optional statt Teil jeder Umgebungserstellung. | Funktionsfähiger vorhandener Codespace-Zugang; keine nativen Dauerjobs hier |
| DevOps: integrierte Regression | Vorhandener CI-Owner E2, Agent 950cec40, Lead bestätigt aktuellen Status | Bestehende Pipeline 2 in shadowbug/shadow. Vorhandene CA/TB/C06-Testauswahl und set -euo pipefail gegen die freizugebende Revision prüfen; nur belegte Restlücken ändern. Revision und Artefakte publizieren. Keine ungezielte zweite Rust-Buildserie. | Testbare gemeinsame Revision; Agentpool/Parallelismus frisch prüfen |
| GitLab: ergänzender Index | Codex vorbereitet; Lead weist Einrichtung vorhandener berechtigter Rolle zu | .gitlab-ci.yml führt ausschließlich manuell gestarteten Offline-Quellindex aus und speichert Commit/Run-ID. GitLab-Authentifizierung, Projekt und Runner fehlen laut gespeichertem Setup und bleiben BLOCKED bis verifiziert. GitHub-Token ist kein GitLab-Login. | Bestehende GitHub-Quelle in GitLab verfügbar, berechtigter Login und Runner |
| VM: reale Bindungen | Vorhandener Runtime-/Knowledge-/Ops-Verantwortlicher | V01–V12: tatsächliche Binary/Python-Revision, Missionsbindung, Graph/Memory, Framework-I/O, Queueverbrauch, Telemetrie und Readback. Vorhandene Tools/Stores nutzen. | Relevante Reparaturen geprüft; keine neue Migration/Cloudbereitstellung |
| Unabhängige Abnahme | Bestehender Reviewer | Gleiche kontrollierte Referenz für Basis, Graph/Property, persistente Erfahrung; Fehlerquote, Reproduzierbarkeit und Ressourcen statt bloßer Exec-Zahl. | Paketdiff eingefroren; getrennte lokale/native/Produktionsbelege |

Parallel laufen disjunkte Fehlerkorrektur, Offline-Index und lesende VM-Diagnose. Ein gemeinsamer Integrationspunkt verbindet getesteten Commit, übertragene Dateien und laufende Prozesse. Jetson-SSH/Ubuntu-Neo4j bleiben getrennte Blocker und dürfen nicht als erledigte Vollständigkeit erscheinen. Die fünf Stores, vier Memorymechanismen, DualGraph, Aggregator, MMODE/Triplet/Versionkontext sowie Python/MCP und native Frameworks werden über bestehende Planabnahmen erfasst, nicht durch neue Ersatzmodule ersetzt.

Codespaces ist eine Entwicklungsumgebung; die dortige Sitzung allein ist kein CI-Nachweis. Vor jeder Remoteauslösung tatsächliche Revision und bestehende Claims prüfen. Ein manuell vorbereiteter GitLab-Job bedeutet noch keine eingerichtete GitLab-Plattform. Wiki/Foundry/Gemini bekommen anschließend Links auf bestätigte Run-IDs und Git-Revision, keine konkurrierende Zustandskopie.


<a id="accepted-plan-implementation"></a>
### §31.11 Freigegebener Integrationsplan: tatsächliche Umsetzung und zwei Abnahmen

Der Nutzer hat die Implementierung des Plans freigegeben. Core-Abnahme und Framework-Erweiterungsabnahme sind getrennt; aktuelle Zustände ausschließlich unter progress.acceptance. Keine erneute Architektur oder konkurrierende Handoffdatei.

| Paket | Zuständigkeit | Umsetzung / feste Abnahme |
|---|---|---|
| Einstieg/Rollen | Codex | README, sechs Rollen, Core-Skill und aktuelle JSON-Zeiger korrigieren; adaptive Verantwortlichkeiten, Finding-Gates nur für Findings, plattformbezogene Interpreter. Desktop- und VM-Checkout unterscheiden; Projektlinks relativ. VM-Hub/Plan/Master tatsächlich vorhanden und revisionsgebunden. |
| Provenienz | Codex | Explizites Release-Manifest aus Basiscommit, Dateihashes, Patchdigest, Cargo-/Pythonrecords, Dispositionen aller bekannten Unterschiede und gebundener Testevidenz. Tool: scripts/release/build_release_manifest.py. Provenienzvollständigkeit ist keine Deployfreigabe. |
| Missions-/Frameworkverträge | ARGON bestehende Owners | Leere explizite Mission, Triple-Auflösung, Versionskontext und Attribution gezielt prüfen; reale CLI/Parser/Outputpfade und fehlende Tools unterscheiden. Bestehende Tests nutzen, keine ungezielte zweite Buildserie. |
| Graph/Memory | ARGON bestehender Knowledge-Owner | Kuzu-Selbstprobe/Handles von W1-W10-Semantik trennen. Reale Querywirkung, Write/Readback/Reload/Upgradeinvalidierung nachweisen; wachsende Speicherbestände erhalten. |
| Telemetrie | Codex abgegrenzter Monitoringpfad | SQLite-Graph und Neo4j-Labelsubset explizit benennen; alte Namen als deprecated Aliasse erhalten. Gauges aus tatsächlichen SQLitecounts, kein +1 nach ignoriertem Insert. Lokale und isolierte native Tests; keine stillschweigende Serviceaktivierung. |
| Release/VM | ARGON bestehender Deploy-Owner, Codex unabhängige Prüfung | Vollständigen Quellen-/Dependencyumfang einfrieren, ein erforderlicher Build, Backup/gezielte Übernahme/Rollback; installierte und tatsächlich geladene Version sowie nativer Rücklauf nachweisen. |

Runtimeumgebung zuerst feststellen: Hostprogramm, tatsächlicher Pythoncaller oder Container und Mounts. Fehlendes Modul im Systempython beweist keinen Ausfall einer Container-/venv-Fähigkeit. Historische Dockerdefinitionen bleiben Quellen, keine aktive Belobog-Ausführung.

Akzeptierte Tests: vorhandene CA/TB/C06 sowie gezielte neue Release-/Telemetrie-Regressionsfälle. Kernabnahme verlangt einen kontrollierten positiven und gepatchten negativen Referenzfall, wirksames Wissen und persistente Folgeauswahl, keinen neuen produktiven Fund. Certora/ItyFuzz und nicht erreichbare Originalgeräte bleiben separat offen. Aktuelle Pakete und Evidence in Coordination/Progress fortschreiben; keine festen Zahlen als laufende Freigabe.


<a id="complete-architecture-contract"></a>
<a id="restoration-evidence-contract"></a>

**Arbeitsvertrag vom 21.11.2026: quellengebundene Wiederherstellung.** Dies ist eine Abnahmeregel für Projektarbeit, keine feste Laufzeitpipeline. Ausgangspunkt ist der vom Owner gemeldete neue E2E-Fall. Originalnachricht, spezifizierte Fähigkeit, Code, datiertes Ergebnis und heutiger Betrieb sind getrennte Belege.

- **A/B:** Vor Änderungen Run-ID, Einstieg, Inputs, Revision/Dirty-Diff, Konfiguration und Artefakt des Referenzfalls sichern oder als unbekannt markieren. Agent-Workspace, Checkout, Git-Registrierung und tatsächlich geladene Version getrennt prüfen. Kein Worktree auf Verdacht.
- **C/D/E:** Autorisierte Projektquellen, sichtbare Originalchats und Git-Varianten gezielt auf den ersten Verlust desselben gespeicherten Ergebnisses vergleichen. Quellenlücken benennen; kein globaler Rollback, kein automatisches Zusammenführen, keine privaten Archive exportieren.
- **F/G:** Pro belegter Lücke ein begrenztes Paket mit Capability, Owner/Task-ID, Pfaden, Caller, Input/Output, Test, Rückweg und Abnahme. Ein Writer pro Ressource; unabhängige Prüfung. Keine Cloud-Neuanlage, Publikation, Mainnet-Aktion, Umgehung von Schutzprüfungen oder autonome Angriffsabläufe. VM-Tests nur auf belegtem isoliertem Ziel.
- **H/I/J:** Rollen verweisen auf diesen Vertrag. Speichern, Laden, Lesen und technisches Funktionieren getrennt nachweisen. Bestehenden E2E-Fall und wiedergewonnene Fähigkeit separat prüfen, einschließlich Negativ- und Fehlerfall. Nachweis und nächste abhängige Aufgabe in bestehendem Progress und Kommunikationslog hinterlegen; lokale Fixtures sind kein Betriebsnachweis.

**Umsetzungs-Dispatch (`EXECUTION-FIRST-20261121`):** Die aus diesem Vertrag und der Voll-Inventur abgeleiteten 26 Lücken (`F-01..F-26`) sowie die sequenzierten 1-Schicht-Pakete **`PKG-01..PKG-12`** sind verbindlich in [`docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121`](docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) verankert; aktive Paketvergabe und Vorab-Freigaben/Verbote stehen in [`docs/00-EDITOR-HANDOFF.md#current-dispatch`](docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution` (einziger Owner: `shadow-coordinator`).

### §31.12 Vollständiger Architektur- und Agentenvertrag aus den wiedergefundenen Quellen

#### 31.12.1 Geltung und Quellen
Dieser Abschnitt bündelt den vorhandenen Plan, keinen neuen Parallelplan. Dokumente01/06/10, Media1794961373679_add16cc4, Originalarchive und aktuelleCode-/VM-Nachweise bleiben mitDatum/Rolle unterscheidbar. Die exakteMedia-Datei war vor der gezielten Quellenkorrektur textidentisch mit diesemPlan. Historische Betriebsbefehle und Erfolgszahlen sind Quelleninhalt. Master ist Architektur, dieserPlan Umsetzung/Abnahme, Coordination aktuellerAuftrag, Progress gemessenerZustand. Maschinenlesbarer Vertrag: config/system-contracts.json#/architecture_acceptance_contract.

#### 31.12.2 Vollständiger Aufbau und adaptive Übergaben
- **Control-Plane:** IDE/Windows, Python/MCP und Hauptagent koordinieren Aufträge, Quellen, Claims und Ergebnisse. Modelle erhalten gezielten Kontext bei semantischer Lücke; kein serieller Pflichtaufruf aller KIs.
- **Edge-/Knowledge-Rollen:** Jetson, ursprünglicher Ubuntu-PC und konfigurierte Ersatzknoten erhalten ihreRecall-/Graph-/Syncaufgaben. Kuzu/Graphnosis, Sophia, Cognee und PUMA sind unterschiedlicheMechanismen. Neo4j/BQ/Spanner/GCS und erforderliche Projektionen erhalten klareReader/Writer und gemeinsameIDs. FünfWissensklassen sind Dokument/Code/Laufzeit/Verifikation/Graph, keineProduktzählung.
- **Heavy-Ausführung:** Vorhandener RustController, PythonWorkflow und nativeFrameworks arbeiten mit passendenHost-/venv-/Containerumgebungen. Movy hat10Workspacepakete; logischeSubsysteme, ShadowRoot-Crates, Controller und Adapter sind getrennt. AptosTODO und Fork-Testharness gelten nicht als produktiveSui-Fähigkeiten.
- **Steuerung:** Trigger -> tatsächlicherKatalog/Graph/Recall -> Hypothese/PropertySpec mitVersions-/Objektbindung -> geeigneterStrategie-/Toolpfad -> echteFrameworkeingabe -> normalisiertesErgebnis/Fehler -> fachlicheEvidenzentscheidung -> zuständigerWriter -> Readback/Recall -> begründeteFolgeauswahl. Widerspruch,Upgrade,Stagnation undAusfall lösen passendeRücksprünge aus. DieEinzelprotokollreferenz funktioniert ohne erzwungeneTriplets.
- **Erweiterungen:** Multi-Tier-Routing, Multi-Hop-Pfade, Defekttriplets, zeitlicheAkkumulation, Versions-/Integrations-/Legacykontext und MAP-Elites-Deskriptoren ergänzen dieseGrundsteuerung mit expliziterAbbildung; sie ersetzen sie nicht.

#### 31.12.3 Funktionsabdeckung statt Paket-/Prozesszählung
Jedes Paket nennt relevanteCapability-IDs aus demJSON-Vertrag, tatsächlichenCaller, Eingabeidentität, Modul/Framework, Ausgabe, Empfänger/Writer und passendesAbnahmeszenario. Bedingt nötige Fähigkeiten wieOracleinput,Objektzustand,Multiprotokoll-/Zeitscope oderReplay werden für die betreffendeMission ausdrücklich ausgewählt. Nicht jedesFramework läuft bei jederMission. Unavailable bleibt unavailable; keinHelp-/Wrapper-/Defaultwert ersetzt eine Fähigkeit. Root-Crates, alledeklariertenControllermodule, Python/MCP, nativeMovy-Funktionen und Fachframeworks müssen in diesemZusammenhang zugeordnet sein; bloßeInstallation erfüllt ihn nicht.

#### 31.12.4 UCB, Invarianten und Erfahrung korrekt zusammenführen
ArchivToolbandit, heutigerController, RootScheduler, PythonStrategiebandit und nativerMovyScheduler sind verschiedeneInstanzen. Parameter,Arme,Kontext,Reward,Reserve,PendingSelection undPersistenz proInstanz ausweisen; keinegemeinsameGammaannahme. Auswahl->tatsächlicherAbschluss->richtigzugeordneterReward muss getestet sein.15%Pullquote ist nicht automatisch15%Rechenbudget. Priors/heuristischeNamen undModellwerte bleiben von empirischenBeobachtungen/Graphantworten getrennt.

Domänenwissen muss einebenannteProperty oderEingabe verändern. PropertySpec bindet echteZielmodule,Typen,Objekte,Versionen,Vorbedingungen undZeitfenster an unterstützteBackendartefakte. U256/Rundung/Akkumulation nicht mitFloat-Schätzwerten als gemessenenSchaden ersetzen. FreieVariablen/SAT,unbekannteBeobachtungen,DefaultNull undinvariant_passed ohneMessung ergeben keineBestätigung. Erfahrung benötigt echtenWrite,Readback,isoliertenReload undUpgradeinvalidierung; steigendeZeilenzahl allein genügt nicht.

#### 31.12.5 Paketannahme und Rücklauf für jeden Haupt-/Unteragenten
Vor schreibenderArbeit: Repository/Rolle/Branch/Commit/Dirtydigest feststellen, aktuellenAuftrag lesen und Quellenabschnitte/Fingerprints sowie Capability-IDs zurückmelden. Genau einenOwner proDateipfad undBuild. DerHauptagent prüft, dass derAgent seinekonkreteAufgabe, aktiveUmgebung und erwarteteÜbergabe richtigbenannt hat. EineLesebestätigung beweist keinVerständnis und ersetzt keinenCode-/Evidenzreview.

Rücklauf imbestehendenKommunikationskanal: Paket,Owner,Revision/Patchdigest,geänderteDateien,ausgeführterTest/Exitcode,Artefakt,tatsächlichgeladenerVM-Pfad,Restlücke,nächsterOwner. Read-only undlokal/native/aktivabgenommen getrenntführen. BeiUnklarheit abhängigeArbeit anhalten unddisjunkteAufgabe fortsetzen, keinenErfolg erfinden. Hauptagent aktualisiert vorhandeneProgress-/Planabschnitte; kein weitererPlan- oderBerichtsordner.

#### 31.12.6 Feste Integrations- und Testreihenfolge
1. GegenwärtigeKernel-/Linkagefehler und realeZielabdeckung klären; ursprünglicheGrundsteuerung nicht erneuterfinden. Quellenübertragung bereitsbestätigterDateien nicht wiederholen.
2. KontrollierteEinzelmission über tatsächlichenMCP-/Workflow-/Controllerpfad mitpositiver undgepatchterNegativreferenz prüfen. Missionsidentität,Propertybindung,Frameworkausgabe undFehlerweitergabe müssen passen.
3. RealeGraph-/Recallantwort undpersistentenFolgerücklauf einschließlichReload/Upgrade testen. Kontext-/Reward-/Reserveattribution prüfen.
4. Nur für benötigteOracle-/Objekt-/Multiprotokoll-/Zeit-/Replaypfade deren Zusatzverträge mitversioniertenEingaben abnehmen; keineCLI-Flags oderCachegrößen alsErsatz.
5. GefrorenenRelease mitvollständigenDependencies/Lockfiles/Hash-/Testbindung kontrolliert übernehmen; aktiveProzesse undOutputfrische nachweisen. Rollback undbestehendeDatenwriter erhalten.
6. ErstnachkorrekterFunktion Varianten Basis / Graph+Property / persistenteErfahrung mitgleicherAusgangslage undgleichenBudgets vergleichen. Codespaces entwickelt,DevOps reproduziert,VM belegt nativeIntegration;GitLab blockiert dieAbnahme nicht.

#### 31.12.7 Abschlussgrenzen und bekannte aktuelle Fälle
Kernabnahme undFramework-Erweiterungsabnahme bleiben getrennt. Einneuer produktiverFund ist keineVoraussetzung für einekorrektgeprüfteKernfunktion. Finding-Akzeptanz behält ihreEvidenz-/Gateanforderungen; Diagnose/Recall/Negativkontrolle benötigt keinewirtschaftlicheExtraktion.

LetzteunabhängigeVM-Prüfung: neueste15Dateien übertragen, neueBinaries aktiv, aberSuilendPanic, w10Backtrace/wechselndeProzesszahl, package-missing-Warnungen und ungeklärteHarness-/Produktionsabdeckung. PARALLAX-Livebeobachtungen mitNullwerten und reproduced_on_fork:false sind kein vollständigerMessnachweis. DatierteDetails/Evidenz in Kommunikation C-INDEPENDENT-NEWEST-VM-VERIFY-20261118-01 und C-UCB-MOVY-ORIGINAL-SOURCE-20261118-01. DieseBefunde gezielt schließen, nicht pauschal alleSubsysteme erneut bauen.


<a id="reactivation-plan-20261118"></a>
## 31.13 Reaktivierung: geprüfter VM-Ausfall, vollständige Integration und koordinierte Abnahme

**Status: NUR GESPEICHERT — AUSFÜHRUNG AUF AUSDRÜCKLICHEN NUTZERWUNSCH ANHALTEN.** Diese Ergänzung ersetzt keinen Architektur-Master und startet keine Agenten, Builds, Deployments oder Dienste. Historische Ausführungsfreigaben im Handoff sind kein neuer Auftrag. Weiterarbeit erst nach neuem Nutzerauftrag.

### 31.13.1 Grundlage und aktueller Nachweis

Grundlage sind 00-Master, dieser Implementierungsplan und der Media-Originalplan `media_1794961373679_add16cc4.md` unter der vorhandenen Antigravity-Brain-Quelle. Der vollständig gelesene `C:/Users/User/Downloads/shadow_reaktivierungsplan.md` ist eine zusätzliche datierte Quelle, keine ungeprüfte neue Architekturautorität. Quelle -> heutiger Code -> Aufrufer -> Eingabe/Ausgabe -> Laufnachweis -> Restlücke pro Fähigkeit zuordnen. Neuere Reparaturen erhalten; Sicherungen nur für belegte Lücken nutzen.

Direkte lesende VM-Prüfung am 18.11.2026 um 16:38 CET (15:38 UTC): `shadow-control`, Projekt `shadow-511912`, Zone `europe-west3-a`, Konto `silaeren2018@protonmail.com`. Orchestrator: MainPID=0, NRestarts=770, ExecMainStatus=6, activating/auto-restart. Prozesse mit Namen movy: 0. Controller PID2707394, Engine und Exporter aktiv. tailscaled und wg-quick@wg0 inaktiv; andere Tunnel damit nicht ausgeschlossen. Vollständiger Betrieb nicht hergestellt. Diese Beobachtung ist datiert, kein unbegrenzt aktueller Status. Aktuellen Journal-/Crashgrund vor Reparatur neu prüfen.

### 31.13.2 Korrekturen am Reaktivierungsvorschlag

- Kuzu-Version, Dateiformat, native Crashursache und konkurrierende Writer unterscheiden; Vermutung nicht als Diagnose ausgeben. Upstream ist seit 10.10.2025 archiviert: https://github.com/kuzudb/kuzu . Wiederherstellung zunächst mit passender Version/Extensions, keine automatische Migration.
- `env.bin >5 MB` ist kein Abnahmekriterium. TargetStateManifest, Digest, Checkpoint, Pakete, Typen, Objekte, Dependencies und tatsächliche Ausführung entscheiden. Kleine Dateien sind nur ein Diagnosehinweis.
- Toolbandit, Python-Strategiebandit und native Seed-Steuerung nicht pauschal zusammenlegen. Tatsächliche Aufrufer, Kontexte, Budgets und Konkurrenz zuerst prüfen.
- Vorhandene Feedback-Hydration und Python-Persistenz berücksichtigen. Fehlende Felder, Attribution und Neustartverhalten nachweisen, statt pauschal fehlende Persistenz zu behaupten.
- Feste E0=.1 bis E3=1 Rewards nicht ungeprüft übernehmen. Reward, Vertrauen, Kosten, Duplikate, Toolunverfügbarkeit und Fehlalarme unterscheiden.
- Historische Strafen und PARALLAX nicht mechanisch in heutige Armlisten kopieren. Kontextbezogene Resetsemantik und tatsächlichen Replay-Aufruf testen; Reset von Offsets ist nicht zwingend Löschen aller Statistiken.
- Historische Checkpoints 339738000/341905794 an ihre Referenzmissionen binden, keine globale Vorgabe. RPC-Fallback nur bei nachgewiesener fachlicher Gleichwertigkeit.
- Synthetische Erfolgswerte, ungemessene Reproduktion und generische Formeln gezielt gegen den aktuellen Diff prüfen. Fremde Änderungen nicht pauschal zurücksetzen. Test-Mocks bleiben isolierte Testhilfen; Runtime darf keine erfundenen Ergebnisse liefern.
- Kontrollierte Kernreferenz und produktive Finding-Abnahme getrennt führen. Historische >$100-/WITNESS_CONFIRMED-Anforderungen bleiben für ihre Fundabnahme erhalten. Widersprüchliche full_loop-Kriterien vor Statusänderung explizit auflösen; weder E3 noch ein Unit-Test setzen diesen Wert automatisch auf true.

### 31.13.3 Getrennte Arbeitsbereiche und Gesamtkette

A Graphstrukturen, B Frameworkfunktionen, C Schnittstellen, D Datenfluss, E Analytics, F intelligente Steuerung getrennt bearbeiten und über reale Übergaben verbinden.

Gesamtkette: Auftrag -> Domänenwissen/Graph/Recall -> zielgebundene PropertySpec -> Werkzeug-/Strategieauswahl -> native Ausführung -> Evidenzentscheidung -> zuständiger Writer -> Readback/Neustart -> veränderte nächste Auswahl. Kein erzwungener Triplet- oder Vierphasen-LLM-Lauf für Einzelzielreferenzen.

Move/Sui Move, alle im Checkout unterstützten Movy-Befehle/Fähigkeiten, MoveScanner, Prover/Boogie/Z3/cvc5, Skyr/Skry, Tree-sitter, Knowdit, Revela, Certora und weitere gefundene Frameworks erhalten Version, Caller, Input, nativen Prozess, geparsten Output, Verbraucher und Test. Native Movy-Crates, Root-Crates, Controller und Adapter getrennt zählen. 601 historische öffentliche Symbole nicht mit 601 Funktionen gleichsetzen. Nicht verfügbare Erweiterungen separat offenhalten.

AST/CFG/DFG/CPG, Call-/Type-/Taint-Beziehungen, Protocol- und Execution-Graph sind unterschiedliche Sichten. Stabile IDs, Kantentypen/-richtungen, Quellrevision und explizite Übergänge prüfen. Multi-Hop mit erlaubten Übergängen, Typ-/Versionsbedingungen und Abbruchbegrenzung; Graphpfad allein ist keine ausführbare Mission.

Fünf Wissensklassen von Datenbanken trennen. Kuzu/Graphnosis, Neo4j, Sophia, Cognee, PUMA, BQ/GCS und benötigte weitere Stores nach tatsächlicher Rolle verbinden. Jetson-Kuzu nicht automatisch als spätere L2 behandeln. Ein Writer je zustandsbehaftetem Store; Geräte-/Ersatzworkerzuordnung ausdrücklich dokumentieren.

Suchräume 373520=4060*92 und 373740=12458*30 getrennt erhalten; 737000 erst nach Quellenzuordnung. Defektklassen mit Voraussetzungen, Graphmuster, Invariante, Werkzeug und Gegenprobe verbinden. Historische 180fache Beschleunigung mit Baseline, Daten, Hardware und Messgröße prüfen, nicht als heutige Gesamtleistung ausgeben.

### 31.13.4 Phasen nach späterer Wiederaufnahme

| Phase | Auftrag | Abnahme |
|---|---|---|
| P0 Stabilisierung | Journal, Crash, Interpreter, Kuzu/DB-Pfad und Writer prüfen; Diagnose sichern, Wiederstarts kontrolliert unterbrechen, native DB-Tests auf konsistenter Kopie; minimal reparieren, erst einen Worker starten | 30min repräsentative Last ohne Orchestrator-Neustart, konfigurierte Worker mit frischen gültigen Ausgaben |
| P1 Daten/Provenienz | Jetson-Graph/Delta, PC-Neo4j, Sophia/Cognee und VM-Daten sichern; alte Platten einzeln isoliert lesen; Release aus Commit plus zugeordnetem Patchstand bauen | Wiederherstellbare konsistente Kopien; Quell-, Build-, installiertes und laufendes Binary nachvollziehbar |
| P2 Frameworks | CLI, Paket-/ABI-/Objektbindung, Snapshots, Pyth und Replayeingaben verbinden | Kleine echte Referenzen, reale Parserausgaben und Fehler-/Timeouttests |
| P3 Graphen | Tatsächlichen Ingest, Labels/IDs, Multi-Hop und Verbraucher verbinden | Ingest -> Query -> begründete Property/Mission -> tatsächlicher Verbraucher, Neustartlesbarkeit |
| P4 Daten/Analytics | Rohsignal, Laufstatus und bestätigten Befund unterscheiden; bestehende Formate minimal ergänzen | Ergebnis -> Writer -> Readback -> Analytics, idempotente Wiederholung, keine Befundzählung aus Rohsignal |
| P5 Steuerung | Auswahl bis Runner/Abschluss verfolgen; early-exit/PendingSelection, Kontext/Reset, Reward, Persistenz und Upgrade prüfen | Reale Erfahrung verändert nach Neustart nachvollziehbar eine Entscheidung |
| P6 Gesamtprüfung | Kontrollierte positive/patched-negative Referenz durch Python/MCP/Rust/native Tools/Memory; Neustart und Versionswechsel | Vollständige Kette, richtige Ergebnisse, persistente Rückwirkung; danach 2h Stabilität und isolierte Wiederherstellung |

Bei realen Chain-/Oracle-Daten Netzwerk, Digest, Checkpoint, Funktion, Typen und Objekte binden. Bei Pyth Feed, Preisrepräsentation, Konfidenz und Veröffentlichungszeit entsprechend tatsächlichem Vertrag prüfen. Keine stillen Standardwerte. Frameworkpanic, MoveAbort, SAT, Transporterfolg und wirtschaftlicher Befund bleiben verschiedene Ergebnisse.

### 31.13.5 ARGON, OpenClaw und Cloud-Plattformen

ARGON führt nach Wiederaufnahme die Ausführung, Codex hält Architektur/Abnahmeüberblick. OpenClaw oder verfügbare Hydrogen-/Flash-Spezialisten erhalten begrenzte Pakete; Provider, Deployment, Tools und Auftragsannahme vorher bestätigen. Keine laufenden Agenten aus alten Session-IDs ableiten.

Maximal zwei disjunkte Codepakete plus unabhängiger lesender Prüfer. Gemeinsame Controllerdateien, schwere Builds und Deployments haben jeweils einen Owner. Auftrag enthält Ziel/Capability, Originalquelle, Commit/Patch, Dateibesitz, Caller/I/O, Umgebung, Test/Gegenprobe, Budget und erwarteten Rücklauf. Vor Neuentwicklung vorhandene Implementierung suchen; vor Reparatur aktuellen Fehler reproduzieren; erste belegte Unterbrechung schließen. Hauptagent prüft Paketübergänge und erweitert bestehende Kapitel selbst.

Bestehende VM zuerst: Codespaces für reproduzierbare Entwicklung/leichte Tests, GitHub Actions für Regression/Installations-Smoke, Azure DevOps für gemeinsame Testergebnisse und VM-Releases, GitLab für ergänzende vorhandene Checks. Kein zweiter Releaseowner und zunächst kein neuer Kubernetes-/Ray-Cluster. Cloud Monitoring/Logging für tatsächliche Prozesse, Errors, Frische und Ressourcen; BQ für revisionsgebundene Analytik. Wiki/Foundry IQ/Gemini Enterprise erhalten selektierte Quellen mit Revision und Frische, keine behauptete automatische Gedächtnissynchronisation.

Status nur bei Abschluss, Fehler, Abhängigkeit oder relevantem Delta melden. Keine Modell-Wakeups alle20–30s ohne Änderung. Kleine Ergebnisberichte mit Artefaktlinks; verfügbare Usage erfassen, keine unbegrenzten Kontingente behaupten.

### 31.13.6 Nachweise und Dokumentationszuständigkeit

Master=Architektur; dieser Plan=Phasen/Abnahmen; Coordination=Auftrag/Owner; Progress=geprüfte Ergebnisse; Kommunikation=Übergaben/ACK; Artefaktspeicher=Rohbelege. Keine neue Berichtsserie pro Lesevorgang.

Telemetrie verbindet Revision/Binary/Mission/Ergebnis, Ausführungsrate, Datenalter, Timeouts/Neustarts, Queuebewegung, Packagefehler, Speicher-/Writerprobleme und Ressourcen. Unknown, stale, null und gemessen unterscheiden. Konstanten/glatte Summen nicht als Liveleistung ausgeben.

Pflichttests: positiver Referenzfall und gepatchte Gegenprobe; Identität durch alle Übergaben; tatsächlicher Einfluss von Graphwissen; sat/unsat/unknown/Fehler/Timeout; echter gepinnter Replay soweit nötig; Persistenz/Reload/Folgeauswahl; Upgradeinvalidierung; Workerfehler und Wiederanlauf; isolierte Wiederherstellung. RTO/RPO erst nach Messung angeben.

**Speicherung dokumentiert Planung, keine Implementierung oder neue Abnahme. Nutzerauftrag: speichern und warten.**


<a id="multi-editor-callflow-20261118"></a>
## 31.14 Mehr-Editor-Koordination, vollständige Aufrufmatrix und selektive Indexierung

### 31.14.1 Auftrag und bestätigter Stand

Nutzer erlaubt nach dem Speicher-/Warteauftrag nun Dokumentergänzung, Online-Recherche und Prüfung der direkten Antigravity-Anbindung. Diese Freigabe beauftragt keine zweite konkurrierende Codeimplementierung, keinen neuen VM-Cutover und keine automatische Wiederaufnahme durch Codex. ARGON arbeitet laut Nutzer weiter; dessen aktive Claims vor Delegation bestätigen. §31.13 bleibt der gespeicherte Reaktivierungsplan.

Bei dieser Prüfung: Desktop-HEAD c08b456, Branch feat/movy-01-06-integration mit offenen Änderungen; genau ein von Git registrierter Worktree. Remote main und feat zeigten beide auf 8fc7a44. Die Beobachtung ist datiert, vor Integration neu prüfen. Git allein identifiziert keinen verursachenden Editor. Keine Branchwechsel, Komplettmerges oder Sammelcommits bei laufender fremder Arbeit.

### 31.14.2 Direkte Agentenanbindung statt Bildschirm-Polling

Lokal agy 1.5.10; --print, JSON/stream-json, --conversation, ACP und Remote-Control sind verfügbar. `agy remote-control status` meldet bei Prüfung `not registered`. CLI-Daemon und Editor-Remote-Control sind getrennte Instanzen; ein neuer Daemon übernimmt nicht automatisch die laufende ARGON-Unterhaltung. CLI-Anmeldung ist laut Hersteller getrennt von Editor-Anmeldung.

Verbindlicher Weg: zuerst tatsächliche Editor-/CLI-Sitzung, Konto und Gesprächsidentität bestätigen; dann vorhandene Sitzung gezielt verwenden. Kein blindes --continue auf die zuletzt benutzte beliebige Unterhaltung. CLI-Aufgaben mit begrenztem Auftrag und strukturiertem Rücklauf; ACP als Prozessschnittstelle, nicht als Nachweis einer bereits verbundenen Sitzung. Remote-Control-Tunnel nur falls für die bestätigte Sitzung benötigt; nicht als öffentlicher lokaler Debug-Port bereitstellen. Remote Agents laufen in eigener Umgebung und benötigen ausdrücklich angebundene Quellen/VM-Zugänge.

Offizielle Referenzen:
- https://antigravity.google/docs/remote-control/
- https://antigravity.google/docs/cli/headless/
- https://antigravity.google/docs/remote-agents/

OpenClaw shadow-indexer hat in diesem Auftrag tatsächlich lesend geantwortet, response_id chatcmpl_94921c4b-0028-4524-892c-c09cbf2b57ba. Das bestätigt diesen Toolaufruf, nicht eine beliebige Modellauswahl oder dauerhafte Hintergrundarbeit. Gewähltes/aufgelöstes Modell und Usage nur aus vorhandener Provider-Evidenz berichten.

### 31.14.3 Aufrufmatrix in vorhandenen Fachabschnitten vervollständigen

Jede Capability erhält: ID; Originalquelle/Master/Mediaabschnitt; tatsächliches Symbol oder CLI; Caller; Inputschema und Semantik; Output/Fehler; Verbraucher; Store/Writer; Host/venv/Container; Versions-/Checkpointbindung; Test; Laufartefakt; Restlücke. Statisch gefundene und zur Laufzeit bewiesene Kanten unterscheiden.

| Grenze | Ausgangspunkte zur Quellprüfung, keine behauptete fertige Verkabelung | Verbindlicher Nachweis |
|---|---|---|
| Auftrag -> Workflow | src/sui_audit_workflow/mcp_server.py, adk_canonical_pipeline.py, real_framework_runner.py | echte Parameter/Rückgaben und Fehlerweitergabe statt synthetischer raw_signals |
| Wissen -> Property/Mission | edge_memory/kuzu_cpg_engine.py; rust_controller/src/storage_router.rs; vorhandene PropertySpec-/Planner-Pfade | tatsächliche Query mit IDs/Provenienz verändert konkrete Bedingung oder Eingabe |
| Auswahl -> Runner | rust_controller/src/scheduler.rs, main.rs, vm_execution_bridge.rs; Python-Strategiebandit separat | ausgewähltes Werkzeug wirklich gestartet, Abschluss derselben Entscheidung zugeordnet |
| Runner -> native Fähigkeiten | vorhandene externe Frameworks und native Movy-Crates | konkrete CLI/API, richtige Typen/Objekte/Pakete, tatsächlicher nativer Prozess und Parser |
| Ergebnis -> Gedächtnis | bestehende Storage-/Cloud-/Sophia-/Cognee-Pfade | verantwortlicher Writer, Commit/Readback, Wiederholungsbehandlung, Neustartlesbarkeit |
| Gedächtnis -> nächste Mission | vorhandene Recall-/Priorisierungs-/Scheduler-Einstiege | reale Folgeauswahl und Upgradeinvalidierung; keine bloße Summenzählung |
| Runtime -> Übersicht | vorhandene Exporter/Logging/Analytics | laufendes Binary, Quelle, Datenalter, Queuefortschritt und korrekte Metrikdefinition |

Frameworkinventar umfasst Move/Sui-Versionen, unterstützte Movy-Unterbefehle und Analyse-/Typ-/Callgraph-/Snapshot-/Mutations-/Oracle-/Solver-/Trace-/Replayfähigkeiten; Prover, Scanner, Skyr/Skry, Tree-sitter, Knowdit, Revela, Z3/cvc5, Certora und benötigte weitere Tools. Fähigkeiten nach echten Schnittstellen abnehmen; nicht alle Symbole gleichzeitig ausführen. Alle Einzelcapabilities erfassen, Kombinationen danach anhand realer Typ-/Zustands-/Protokollabhängigkeiten auswählen.

Kombinationsmatrix enthält Defektklasse, Protokoll, Graphpfad, Objekt-/Typbindung, Version/Integration/Legacy, Zeitfenster, Invariante, Frameworkfolge und Ressourcenbudget. Erst Einzelreferenzen, dann kompatible Paarübergänge, dann kausale Multi-Hop-/Multi-Tier-Fälle. Unmögliche und nicht getestete Kombinationen ausdrücklich unterscheiden. Kein unbegrenztes kartesisches Volltesten und keine Verwechslung des Suchraums mit gefundenen Fehlern.

### 31.14.4 Geteilte Aufgaben ohne konkurrierende Writer

| Oberfläche | Vorgesehene Aufgabe nach bestätigtem Claim | Rücklauf |
|---|---|---|
| Codex | Master-/Media-Abgleich, Schnittstellen/Abnahmeüberblick, unabhängige Kontrolle | geprüfte Deltas und Restlücken |
| Antigravity/ARGON | bestehende native/VM-Integration weiterführen, Unteragenten koordinieren | konkrete Änderungen, tatsächliche VM-/Testnachweise |
| Cursor | abgegrenzte Python-/Schnittstellen- oder Regressionstests erst nach Claim | Diff mit Caller/I/O und Testausgabe |
| OpenClaw | gezielte Index-/Quellvergleiche und Loganalyse; Code nur ausdrücklich zugewiesen | begrenzter Bericht mit Quellen, tatsächlichem Toolresultat und Usage sofern verfügbar |

Nicht aus Editorinstallation auf aktive Agenten schließen. Maximal zwei disjunkte Codewriter plus lesender Reviewer; main.rs, DB-Writer, schwere Builds und Deployment haben jeweils einen Integrator. Gemeinsame Docs nicht gleichzeitig überschreiben: Rückläufe an Hauptagenten, dieser ergänzt bestehende Abschnitte. Jeder Auftrag benennt Kapitel, Capability, Quellenrevision/Patchstand, Dateien, Schnittstellen, Test/Gegenprobe, Budget, Output und nächste Übergabe.

### 31.14.5 Bereinigung und Indexierung ohne Datenverlust

OpenClaw-Prüfung: scripts/indexing/build_system_index.py schließt Payloadinhalte einschließlich data/artifacts/Frameworks standardmäßig aus; externe Frameworkquellen nur gezielt über --framework-source. Rust-Symbole dort lexikalisch, runtime_verified=false. .cursorignore fehlt. Nicht ignorierte Artefakte können weiterhin als Pfade inventarisiert werden. Vollständiger Überblick bedeutet vollständige Capability-/Pfadinventur mit selektivem Inhaltsabruf, nicht alle DBs/Logs im Modellkontext.

Zuerst Bestände klassifizieren: Quellcode, native Frameworkquelle, fachliche Dokumente, aktive Konfiguration, generierte Builds/Caches, Datenbanken, historische Evidenz, Zugangsdaten. Nichts allein wegen Größe/JSON-Endung löschen. Buildcaches nur als regenerierbar kennzeichnen; DBs, Seeds, Snapshots und Nachweise erhalten. Keine globalen neuen Regeln ohne Prüfung ihrer Wirkung auf alle Editoren.

Indexabnahme: Einstieg erreicht aktuelle Aufträge, externer Frameworkcode ist gezielt auffindbar, Secrets/DBpayload/Buildausgaben bleiben ausgeschlossen, Code-/Dokumentrevision und Dirty-Patchdigest sind sichtbar. Symbole, Imports, tatsächliche Aufrufe und Laufbelege getrennt darstellen. Semantischen Suchindex mit vorhandenen Quellen und ausgewählten Frameworks speisen; Wiki/Foundry/Gemini sind Projektionen mit Quellenrevision, keine zweite Statusautorität.

### 31.14.6 Fertigstellung und Tests

Übernahme in vorhandene Phasen §31.13: erst aktuellen VM-Fehler bestätigen und stabilisieren, dann echte Framework-/Graphübergänge, Speicherung/Recall und adaptive Folgeauswahl. Testdaten dürfen isolierte Mocks nutzen; Runtimeerfolg benötigt reale Inputs/Outputs. Smartcontractfehler, native Toolpanic, fehlende Daten, Timeout und bestätigter Befund verschieden behandeln. Pyth/Oraclewerte samt Feed, Exponent, Konfidenz und Zeit nach Vertrag binden; Move-Code/Pakete/Objekte an Digest/Checkpoint koppeln.

Cloudaufgaben bleiben getrennt: Codespaces Entwicklung, GitHub/DevOps Regression und ein Releaseweg, GitLab ergänzende Checks, GCP Logging/Monitoring echte Diagnose, BQ Analyse. Ein Deployment und eine Beobachtung müssen zur gleichen getesteten Revision gehören. Dokumentänderung ist keine neue Runtimeabnahme.


<a id="six-layer-modular-architecture-20261118"></a>
## 31.15 Verbindlicher 6-Schichten-Ausführungs-, Test- und Multi-Plattform-Plan (Schicht A–F, P0–P6, Dual-Bandit & 373k-Suchräume)

> **Aktuelle Vorrangkorrektur:** [§31.15.7](#capability-restoration-without-triplets). Frühbetrieb ohne Tripletsteuerung wiederherstellen; untenstehende Triplet-/796-Vorgaben und feste Banditanzahl sind keine Voraussetzung des aktiven Kerns. Vollständige Fähigkeiten statt bloßer Workerzahl abnehmen.

### 31.15.1 Gemessene Live-VM-Diagnose (`ACK C-ARGON-DIRECT-STABILIZATION-20261118-01`, 18.11.2026 17:12 CET / 16:12 UTC)

1. **Aufklärung des Widerspruchs (`12` Movy-Worker um 12:44 CET vs. `0` persistente Movy-Worker um 16:38 / 17:12 CET):**
   - Direkte Messung auf `shadow-control` (`shadow-511912`, `europe-west3-a`):
     - `shadow-rust-controller.service`: `ActiveState=active`, `SubState=running`, `MainPID=636592`, `NRestarts=0`
     - `shadow-movy-engine.service`: `ActiveState=active`, `SubState=running`, `MainPID=3716824`, `NRestarts=0`
     - `shadow-movy-orchestrator.service`: **`ActiveState=activating`, `SubState=auto-restart`, `MainPID=0`, `NRestarts=895`, `ExecMainCode=3`, `ExecMainStatus=11` (`11/SEGV`), `KillMode=control-group`**
   - **Exakte technische Ursache der Unterbrechung:**
     - `scripts/movy_dual_solver_sync_orchestrator.py` startet beim Dienstbeginn (`check_and_monitor_processes()`) die 12 `movy sui fuzz`-Kindprozesse und ruft unmittelbar danach (`~3,5 s` später) im selben Python-Hauptprozess `sync_movy_graphs_to_neo4j_and_kuzu()` und `forward_movy_candidates_to_orthogonal_frameworks()` über die C++-Erweiterung `_kuzu.cpython-312-x86_64-linux-gnu.so` gegen `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` auf.
     - Bei gleichzeitigem Zugriff oder beim Schließen des C++-Handles stürzt `_kuzu` nach ~3,5 Sekunden mit **`status=11/SEGV`** ab.
     - Da `shadow-movy-orchestrator.service` mit dem Systemd-Default **`KillMode=control-group`** läuft, sendet `systemd` beim `SEGV` des Orchestrator-Hauptprozesses sofort `SIGTERM`/`SIGKILL` an die gesamte Cgroup und beendet damit alle 12 gerade gestarteten `movy sui fuzz`-Worker nach 3–4 Sekunden Laufzeit.
     - Der einzige um 17:12 CET laufende `movy`-Prozess (`PID 702180`, `--time-limit 45 -o /dev/shm/shadow_movy_workers/nemo`) war ein 45s-Einzelaufruf des `shadow-rust-controller`, kein persistenter Orchestrator-Worker.
2. **Bereinigung der unzulässigen Änderungen `W1`, `W5`, `W6` im lokalen Checkout (`c08b456`):**
   - `external_frameworks/movy/crates/movy/src/sui/prepare.rs` (`W1`), `rust_controller/src/main.rs` (`W5`: Pauschalwert `250.0` bei Delta `0`, ungeprüftes `fork_reproduced = true`, `"Replay status is Success"` als alleiniger Zeuge) und `rust_controller/src/generated_invariants.rs` (`W6`: generisches `[CONCRETE_TARGET_SMT2]` ohne Transitionsgrenzen) wurden per `git checkout HEAD` vollständig auf `c08b456` zurückgesetzt.

---

### 31.15.2 Feste Hardware- und Topologie-Zuordnung (Kein Rückbau auf 3 VMs, Zero-Belobog)

| Knoten / Plattform | Hardware / Endpunkt | Verbindliche Rolle im 6-Schichten-Modell |
|---|---|---|
| **Cloud-VM `shadow-control`** | `12 vCPU, 96 GB RAM`, Ubuntu, `shadow-511912` (`europe-west3-a`), NVMe `/mnt/disks/shadow-data` | **Schicht B** (alle 8 Movy-Befehle, 12 Movy-Worker, Prover, Z3/cvc5, MoveScanner, Skry, Tree-sitter, Revela, Knowdit, PARALLAX `:9002` CP `339738000` & `:9005` CP `341905794`), **Schicht D** (Datenfluss/StorageRouter), **Schicht F** (Rust-Controller & Dual-Bandit), **Schicht A** (aktive VM-Kùzu Single-Writer) |
| **Jetson Orin Nano (Lokal)** | `192.168.178.36:/home/or/shadow1` | **Schicht A (Edge-Kùzu & Recall):** Hält den historischen Geräte-Kùzu-Graphen (`~270 MB`) und `sync_delta_log.jsonl` (`~130 MB`) sowie die 5 lokalen Wissensspeicher (`dokuwissen`, `codewissen`, `laufzeitwissen`, `verifikationswissen`, `graphwissen`). Wird in **P0b** zuerst streng read-only mit exakter Kùzu-Versionsprüfung gesichert. |
| **Ubuntu PC (Lokal)** | `192.168.178.41:7474` / `:7687` | **Schicht A (Neo4j-Spiegel):** Hält den persistenten Property-Graph-Spiegel (`16.798` Knoten, Multi-Hop-Visualisierung & Traversal). |
| **BigQuery & GCS Data Lake** | `shadow-511912.shadow_asi_arch` (`109` Tabellen/Views) | **Schicht E (Analytics & Langzeit-Projektion):** Hält die kombinatorischen Suchräume (`373.740` & `373.520` $\to$ `796`), CPG-/Dual-Graph-Backups und aggregiert `E0..E3`-Evidenzstufen. |
| **GitHub Actions / Azure DevOps / GitLab CI / Codespaces** | Getrennte Pipelines & Dev-Container je Schicht | **Schicht-isolierte CI & Code-Review:** Jede der 6 Schichten (`A..F`) hat ihren eigenen Unit-/Contract-Testsatz, eigenen Dateibesitz (Claim) und kann in Codespaces/DevOps unabhängig gebaut und geprüft werden. |

---

### 31.15.3 Die 6 strikt getrennten Bauebenen (Eine Schicht pro Auftrag, ein isolierter Test pro Schicht)

> **Oberste Bauregel:** Kein Prompt, kein Subagent und kein PR darf mehr als eine Schicht gleichzeitig ändern. Jede Schicht hat einen klar abgegrenzten Dateibesitz, einen versionierten Ein-/Ausgabevertrag (Schicht C) und einen isolierten Unit-/Contract-Test, der diese Schicht allein beweist.

```mermaid
flowchart LR
    A["Schicht A: Graphstrukturen
AST, CFG, Kùzu-CPG, Neo4j, BQ-Kaskade
(keine Tool-Entscheidung)"] -->|"GraphHint.v1"| F["Schicht F: Intelligente Steuerung
Bandit 1 (Mission/Triplet) &
Bandit 2 (Rust Tool-UCB1 Original 30.10.)"]
    F -->|"ToolInvocation.v1"| B["Schicht B: Frameworkfunktionen
8 Movy-Befehle, Scanner, Prover,
Skry, Tree-sitter, Revela, Z3/cvc5, PARALLAX
(kein Bandit, kein Speicher)"]
    B -->|"ToolRun.v1"| D["Schicht D: Datenfluss
1 Caller -> 1 Tool -> 1 Writer
Evidenzstufen E0..E3"]
    D -->|"EvidenceRecord.v1 (E0..E3)"| E["Schicht E: Analytik
Prometheus :9101 (Live-PIDs/Alter) &
BigQuery Funnel (liest & zählt nur)"]
    D -->|"Readback / Episode (E0..E3)"| F
    C["Schicht C: Datenschnittstellen
Versionierte JSON/Rust/Python-Schemas
(kein Live-Lauf)"] -.-> A
    C -.-> B
    C -.-> D
    C -.-> E
    C -.-> F
```

#### Schicht A — Graphstrukturen (`GraphHint.v1`)
- **Was sie ist:**
  1. **Sichten-Trennung (Master §30 / §48):**
     - **AST:** `tree-sitter` Move-2024 Parser & `MoveAstParser` (Tupel-/Referenz-Rückgabetypen, `&mut`-Shared-Object-Parameter, Entry-/Public-Package-Sichtbarkeit) sowie `Revela`-Decompiler-AST.
     - **CFG & Call-/Type-Graph:** `movy analysis export-repo-info` (SQLite: `contract`, `function`, `function_call`, `move_struct`, `move_struct_ability`, `move_function_metadata`) sowie `movy analysis call-graph` / `type-graph` (DOT).
     - **CPG & 8 Skry-Datalog-Kanten:** `WRITES_SHARED`, `READS_FEED`, `TAKES_CAP`, `GUARDS`, `CHECKS_SENDER`, `UPGRADED_FROM`, `PINNED_TO`, `WRAPS_OBJECT` (jeweils mit `source_revision` und `package_digest`).
  2. **Echte SQLite-zu-Kùzu-Anbindung & Label-Vereinheitlichung:**
     - `storage_router.rs::ingest_movy_sqlite_to_kuzu` ruft `KuzuCpgEngine.ingest_movy_repo_graph` mit echten `MERGE`-Inserts für `contracts`, `functions`, `calls` und `structs` auf (ersetzt das bisherige Nur-`SELECT COUNT(*)`-Stub-Skript in `storage_router.rs:514–539`).
     - Vereinheitlichung der Tabellenlabels zwischen `kuzu_db` (`FunctionNode`, `SharedObjectNode`, `ProtocolNode`) und `kuzu_l2_db` (`Function`, `SharedObject`, `Package`).
  3. **Dreistufige Kùzu/BQ-Suchraum-Filterung (ohne Triplet-Zwang für Einzelziele):**
     - Raum 1 (Kombinatorik): $\binom{30}{3} \times 92 = 4.060 \times 92 = 373.520$ Typ-Seed-Kombinationen.
     - Raum 2 (Funktions-Defekt-Matrix): $12.458 \times 30 = 373.740$ (`function_defect_eval_space`).
     - 3-Stufen-Kùzu-Filter (`Tier 1`: 96 Same-Channel, `Tier 2`: 300 kausale `Producer -> Propagator -> Monetizer`, `Tier 3`: 400 Cross-Protocol = **$796$ Triplets**) plus direkte Einzelziel-/Einzelproperty-Kandidaten.
- **Was sie NICHT ist:** Trifft keine Auswahl, welches Verifikationswerkzeug läuft, und startet keinen Runner.
- **Hauptdateien:** `edge_memory/kuzu_cpg_engine.py`, Graph-Methoden in `rust_controller/src/storage_router.rs`, `scripts/shadow_movy_l0_l9_engine.py`.
- **Isolierter Schicht-Test:** `test_layer_a_sqlite_ingest_and_w1_w10_graph_hint_roundtrip` (prüft echten SQLite-Ingest $\to$ Kùzu-CPG $\to$ `GraphHint.v1` mit `row_count > 0` und gültigem `package_digest`).

#### Schicht B — Frameworkfunktionen (`ToolRun.v1`)
- **Was sie ist:** Deterministischer CLI-/Prozess-Aufruf und echter Output-Parser für alle Werkzeuge auf `shadow-control`:
  1. **Die 8 Movy-Befehle (`external_frameworks/movy`, 10 Workspace-Crates, 7 native Oracles):**
     - `movy sui fuzz`: Mit zielspezifischen `--onchains`/`--histories`/`--objects` aus dem `TargetStateManifest` (`W3`), aktivem Snapshot-Pre-Seeding in `prepare.rs` (`W1`) und Snapshot-Merge in `fuzz.rs` nur über Größenlimit ohne `> 120s`-Zeitschranke (`W2`).
     - `movy sui fuzz-one --include-functions <pkg>::<mod>::<fn> --trace --seed <n>`.
     - `movy sui test --machine-output <json> --trace`: Nur `RC=0` mit ausgeführten Zielfunktionen gilt als `Completed`; `RC=124` wird strikt als `Timeout` klassifiziert.
     - `movy sui replay-seed -s <seed> -e <env.bin> [-m <fuzz_meta.json>] --trace`: Liefert `TreeTracer`-Call-Tree, `MoveAbort`-Code und `balance_changes` (D4-Seeds + D3-Shared-Objects).
     - `movy sui static-analysis`.
     - `movy analysis export-repo-info`: Atomarer SQLite-Export in Temp-Datei + `rename` statt ungeprüftem Löschen vor Lauf (`W9`).
     - `movy analysis call-graph` & `movy analysis type-graph`.
  2. **Orthogonale Werkzeuge:**
     - `move-scanner` (12 Bytecode/AST-Regeln `CAP-01..TIME-12`),
     - `sui-prover` (`1.5.3` + Boogie + Z3, strikte Trennung `CALIBRATION_HARNESS` vs. `TARGET_BOUND_COMPANION_SPEC`),
     - `z3` (`4.11.2`) & `cvc5` (`1.4.2`) (`QF_BV` 256-Bit Dual-Solver Racing + 32-Byte BCS-Seed-Generator),
     - `skry` (Datalog/Soufflé) & `tree-sitter` (Move-2024 AST),
     - `revela` (`-b` Stackless-Bytecode-Decompiler),
     - `knowdit` (Semantische Regeln & PTB-Suffix-Chaining),
     - `PARALLAX` (`sui-fork` auf `:9002` CP `339738000` und `:9005` CP `341905794`): Übergabe echter `candidate_ptb_bytes` aus dem Seed an `replay_checkpoints_with_candidate_ptb` + JSON-RPC/gRPC-v2-Unterstützung (`W4`).
- **Was sie NICHT ist:** Kein Bandit, kein Gate-Bypass und kein Datenbank-Writer.
- **Hauptdateien:** `rust_controller/src/vm_execution_bridge.rs`, `rust_controller/src/prover_smt.rs`, `rust_controller/src/parallax_fork.rs`, `external_frameworks/movy/**`.
- **Isolierter Schicht-Test:** `test_layer_b_framework_cli_builders_and_real_output_parsers` (je Werkzeug ein Parser-Unit-Test auf realer Beispielausgabe + Fehler-/Timeout-Gegenprobe `RC=0`, `RC=1`, `RC=101`, `RC=124`, `RC=127`).

#### Schicht C — Datenschnittstellen (`GraphHint.v1`, `ToolInvocation.v1`, `ToolRun.v1`, `EvidenceRecord.v1`)
- **Was sie ist:** Ein festes, versioniertes Schema je Schichtgrenze in `config/system-contracts.json`, Rust (`rust_controller/src/result_schema.rs`, `crates/*`) und Python (`src/sui_audit_workflow/schemas.py`):
  1. `GraphHint.v1` (Schicht A $\to$ F): `{ target_protocol, target_module, target_function, package_digest, checkpoint, defect_triple_id, structural_hints, shared_objects_d3, seed_refs_d4, source_revision }`.
  2. `ToolInvocation.v1` (Schicht F $\to$ B): `{ decision_id, selected_arm, property_spec_id, spec_provenance, compiled_artifact_path, candidate_ptb_b64, timeout_secs }`.
     - Strikte `W6`-Regel: Nur Formeln mit echten zielgebundenen Bytecode-/Transitionsrelationen tragen `[CONCRETE_TARGET_SMT2]`; generische Vorlagen ohne konkrete Transitionsgrenzen tragen `[MODEL_SPEC_TEMPLATE]` / `[UNGROUNDED_FREE_VAR_TEMPLATE]`.
  3. `ToolRun.v1` (Schicht B $\to$ D): `{ decision_id, arm, executed_cmd, process_exit_code, execution_status, formal_verdict, duration_ms, paths_explored, instructions_executed, coverage_hits, abort_seeds, mist_deltas, raw_output_sha256, counterexample_trace }`.
  4. `EvidenceRecord.v1` (Schicht D $\to$ E/F) mit **4 Evidenzstufen (`E0..E3`) statt Gate-Abbau**:
     - **`E0` (`RawSignal`):** Roher Fuzzer-Crash (`crashes/*.json`), einzelnes `SAT`-Modell, statischer `MoveScanner`/`Skry`-Fund $\to$ wird für Diagnose, Graph, BigQuery-Analytics und UCB1-Exploration gespeichert, aber **niemals** als verifizierter Befund gemeldet.
     - **`E1` (`GateAPassed`):** Kein Mock/Test/Kalibrierziel (`!is_calibration_benchmark()`), kein `version=9`-Init-Artefakt, kein `wit_table`-Pseudo-Loop, gültige Capability-Autorisierung $\to$ berechtigt für PARALLAX-/Movy-Fork-Replay.
     - **`E2` (`ForkReproduced`):** Auf gepinntem PARALLAX-Checkpoint (`339738000` / `341905794`) oder deterministischem `movy sui replay-seed` mit echtem Zustands-/Oracle-/Abort-Nachweis reproduziert (Gate B/D bestanden) $\to$ Neo4j-Kante & hohe Bandit-Belohnung.
     - **`E3` (`VerifiedBountyFinding`):** Unabhängiger Zweitzeuge aus getrennter Solverfamilie (`dual_tool_confirmation == true`, `p_bounty_score >= 0.9346`) **plus** gemessene PARALLAX-Netto-Extraktion $> \$100$ (Gate C) **plus** bestandene Negativkontrolle $\to$ **einzige Stufe**, die als bestätigter Befund (`WITNESS_CONFIRMED` / `verified_findings_v4`) gezählt wird.
- **Was sie NICHT ist:** Führt keinen Live-Prozess und keinen DB-Write aus.
- **Isolierter Schicht-Test:** `test_layer_c_contract_schemas_and_e0_to_e3_tier_promotion` (prüft Rust$\leftrightarrow$Python-JSON-Kompatibilität und weist nach, dass `E0..E2` niemals ohne gemessene `>$100`-Extraktion + Zweitzeugen auf `E3` hochgestuft werden).

#### Schicht D — Datenfluss (Ein Aufrufer $\to$ Ein Werkzeug $\to$ Ein Writer)
- **Was sie ist:**
  1. **P0-Entkopplung des Orchestrators (`scripts/movy_dual_solver_sync_orchestrator.py` & `shadow-movy-orchestrator.service`):**
     - Systemd-Unit erhält **`KillMode=process`** (damit ein Neustart des Python-Orchestrators **niemals** die 12 laufenden `movy sui fuzz`-Worker-Prozesse mitreißt).
     - Alle Kùzu-Zugriffe im Orchestrator (`sync_movy_graphs_to_neo4j_and_kuzu`, `forward_movy_candidates_to_orthogonal_frameworks`) laufen in einem **isolierten Subprozess (`subprocess.run([sys.executable, ...], timeout=25)`)** statt `in-process` über `_kuzu.cpython-312.so`. Ein C++-Fehler oder Lock-Timeout in Kùzu liefert einen sauberen Exit-Code an den Orchestrator, ohne den Orchestrator-Hauptprozess durch `SIGSEGV` (`11/SEGV`) zu beenden.
  2. **Sauberes Evidenz-Routing (`storage_router.rs` & `cloud_sync.rs`):**
     - `E0..E3`-Ereignisse fließen mit ihrem `evidence_tier`-Feld in `sophia_episodes`, `cognee_telemetry_events`, `ucb1_bi_telemetry.jsonl` und den BigQuery-Telemetrie-Stream (`cloud_sync.rs` blockiert `E0..E2` nur für die `verified_findings`-Bounty-Tabelle, **nicht** für die Telemetrie-/Episoden-Tabellen!).
     - Nur `E3` schreibt in `verified_findings_v4` und `latest_verified_bounties.json`.
     - MCP-Failover in `src/sui_audit_workflow/mcp_server.py:984` markiert Neo4j-/Kùzu-Failover-Antworten explizit mit `"source": "failover"` (`W10`).
- **Was sie NICHT ist:** Führt nicht alle 9 Arme parallel pro Iteration aus.
- **Isolierter Schicht-Test:** `test_layer_d_orchestrator_kuzu_subprocess_isolation_and_e0_e3_writer_routing` (beweist, dass ein Exit `-11` (`SIGSEGV`) im Kùzu-Subprozess vom Orchestrator abgefangen wird und `E0` in die Telemetrie, aber nicht in `verified_findings_v4` geschrieben wird).

#### Schicht E — Analytik (Prometheus `:9101` & BigQuery lesen und zählen)
- **Was sie ist:**
  1. **Ehrliche Live-Prozess- und Alters-Telemetrie (`scripts/monitoring/shadow_prometheus_exporter.py`):**
     - Zählt `shadow_movy_active_processes` bei jedem Scrape direkt aus `/proc` (`pgrep -af 'movy sui fuzz'`), exportiert `shadow_orchestrator_nrestarts`, `shadow_last_crash_age_seconds` und `shadow_last_smt_witness_age_seconds`.
  2. **BigQuery Cyber Lake Funnel (`cloud_platform/*`, `scripts/analyze_bigquery_funnel.py`):**
     - Liest und zählt `E0` (Roh-Signale), `E1` (Gate A), `E2` (Fork-Reproduktion) und `E3` (verifizierte Bounties) getrennt nach `source_revision` und `binary_sha256`.
     - Trennt historische MD-70-Zahlen vom 08.11. (`17,8 Mio. Execs`, `582 Hits`) strikt von aktuellen Läufen.
- **Was sie NICHT ist:** Schreibt **nicht** die nächste Mission und greift nicht in die Bandit-Auswahl ein.
- **Isolierter Schicht-Test:** `test_layer_e_exporter_live_proc_probe_and_bq_tier_counts` (beweist, dass der Exporter echte Prozesszahlen + Dateialter misst und keine gecachten Konstanten liefert).

#### Schicht F — Intelligente Steuerung (Zwei getrennte Banditen auf Basis des Originals vom 30.10.)
- **Was sie ist:**
  1. **Bandit 1 — Mission-/Triplet-/Seed-Steuerung (`rust_controller/src/search_planner.rs`):**
     - Lädt reale Missionen aus Kùzu/BigQuery (`fetch_prioritized_4d_missions` statt synthetischer Platzhalter (`W7`)) über den `373.740`-Funktions-Defekt-Raum bzw. den `373.520`-Typ-Seed-Raum ($\to 796$ Triplets) sowie Einzelziel-Missionen.
     - Berücksichtigt Sophia-III-Negativ-Cache (`negative_cache = 1` für identischen `package_digest`) und Kùzu-Multi-Hop-Gewichte (`W1..W10`).
  2. **Bandit 2 — Rust Tool-Arm UCB1 (`rust_controller/src/scheduler.rs`, Original-Semantik vom 30.10. aus `docs/recovery-evidence/jetson-originals/rust_controller/src/scheduler.rs`):**
     - **Eine** kanonische Tool-Bandit-Implementierung in Rust (Python-Skripte lesen den Zustand nur über Schicht C).
     - **Vollständige Armliste inklusive `ParallaxForkReplay`:** `MovyFuzzer`, `MovyConcolic`, `SuiMoveProver`, `Z3Cvc5Smt`, `MoveScanner`, `SkryDatalog`, `SkryTreeSitter`, `Knowdit`, `RevelaDecompile`, `ParallaxForkReplay`; nicht installierte Binaries (`CertoraCvlm` mit `shadow_certora_cvlm_status=0`) werden beim Start als `ToolUnavailable` maskiert, damit UCB1 keine Iterationen mit `exit=127` verschwendet.
     - **Zielwechsel-Fix (Original 30.10.):** Beim Wechsel des Zielpakets wird **nur** `AntiLoopCircuitBreaker::reset_for_new_target()` zurückgesetzt — **niemals** das gelernte Bandit-Strafengedächtnis (`reset_feedback_for_new_target` löscht keine Arm-Historie mehr!).
     - **`PendingSelection`-Sicherung:** Jede gezogene `PendingSelection` wird bei einem frühen `continue` (`main.rs:1115`) deterministisch freigegeben (`cancel_pending_selection`), sodass Explorations- und Reserve-Quoten (`15 %`) exakt erhalten bleiben.
     - **Gemessene Belohnung aus `ToolRun.signals` + Evidenzstufe `E0..E3` (`compute_measured_reward`):**
       - Sauberer Lauf ohne neues Coverage-/Trace-/Inversions-Signal (`CLEAN_EXECUTION` mit $\Delta\text{cov}=0, \text{signals}=0$) $\to$ **`reward = 0.0`** (keine pauschale `0.35`-Belohnung für leere Läufe!),
       - `E0` (neues Coverage-/Trace-/SAT-Signal) $\to$ `0.10..0.25` (aus `compute_measured_reward`),
       - `E1` (Gate A bestanden, Replay-Kandidat) $\to$ `0.35`,
       - `E2` (auf gepinntem PARALLAX-Checkpoint `339738000` / `341905794` reproduziert) $\to$ `0.70`,
       - `E3` (Gate C $> \$100$ + unabhängiger Zweitzeuge bestätigt) $\to$ `1.00`,
       - Fehlalarm-Strafe nach Original (`apply_cognee_fp_penalty`, ab 3 Fehlalarmen in Folge $\times 3$ Eskalation).
     - **SQLite-Persistenz (`ucb1_bandit_state_v2`):** Vollständiger Bandit-Zustand (`pulls`, `reward_sum`, `cognee_penalties`, `consecutive_fps`, `context_scores`) wird nach jedem abgeschlossenen Pull in SQLite gespeichert und beim Kaltstart geladen.
- **Was sie NICHT ist:** Ist nicht der Graph selbst und führt keine CLI-Werkzeuge direkt aus.
- **Isolierter Schicht-Test:** `test_layer_f_original_3010_ucb1_target_switch_pending_guard_and_sqlite_persistence` (deterministischer Seed-Test für Zielwechsel, `PendingSelection`-Abbruch, `E0..E3`-Reward-Zuordnung und Cold-Restart-Folgeauswahl).

---

### 31.15.4 Verbindliche Phasen-Reihenfolge (P0 bis P6 — Eine Phase nach der anderen mit VM-Abnahme)

| Phase | Schicht | Konkreter Bauauftrag (1 Owner) | Unabhängiger Unit-/VM-Abnahmetest |
|---|---|---|---|
| **P0: Orchestrator & Kùzu-Prozessisolation** | **D / B** | 1. In `scripts/movy_dual_solver_sync_orchestrator.py` alle Kùzu-Aufrufe (`sync_movy_graphs_to_neo4j_and_kuzu`, `forward_movy_candidates_to_orthogonal_frameworks`) in einen isolierten Kindprozess (`subprocess.run` mit 25s Timeout) auslagern, sodass `_kuzu.cpython-312.so` niemals im Orchestrator-Hauptprozess geladen wird.<br>2. In `/etc/systemd/system/shadow-movy-orchestrator.service` `KillMode=process` setzen.<br>3. In `shadow_prometheus_exporter.py` echte `/proc`-Prozesszählung + Output-Alter aktivieren. | `pytest tests/test_movy_process_supervision.py`; auf `shadow-control`: `NRestarts` bleibt über **30 Minuten konstant (`+0`)**, alle **12 `movy sui fuzz`-Worker** laufen durchgehend (`elapsed > 30 min`), neue Crash-/Coverage-Dateien mit frischem Zeitstempel. |
| **P0b: Jetson-Graph & historische Platten read-only sichern** | **A** | Sobald LAN-SSH-Zugriff auf Jetson (`192.168.178.36:/home/or/shadow1`) vom Nutzer freigeschaltet ist: `pip show kuzu`, `sha256sum` von `kuzu_db/*` (~270 MB), `sync_delta_log.jsonl` (~130 MB) und allen 5 Stores erfassen $\to$ Read-Only-Kopie auf PC & GCS $\to$ Lesetest auf Kopie mit identischer Kùzu-Version. Historische Fatma-Datenplatte auf VM nur **einzeln und read-only** prüfen. | `SHA-256(Jetson) == SHA-256(PC) == SHA-256(GCS)`; Read-Only-Inventar der Knoten-/Kantentabellen ohne Schreiben am Original. |
| **P1: Provenienz & sauberer Revisions-Build** | **C / B** | `W1`, `W5`, `W6`, `W7`, `W8` sauber gegen Git-Revision bereinigen (`cluster_coordinator.rs` & `monitor.rs` lesen Ziel-Host aus `config/gcp-targets.json`); VM-Checkout `/mnt/disks/shadow-data/Shadow1` auf nachvollziehbaren Git-Commit + dokumentierten Patch-Digest bringen; `movy` und `shadow-rust-controller` einmal reproduzierbar bauen (`W11`). | `cargo test --release --all-targets` auf VM; `sha256sum /usr/local/bin/movy /usr/local/bin/shadow-rust-controller /proc/$(pidof shadow-rust-controller)/exe` stimmen exakt mit dem Build-Artefakt überein. |
| **P2: Framework-Verträge & Chain-/Snapshot-Bindung** | **B** | `W1..W4`, `W9` umsetzen: `prepare.rs` Snapshot-Pre-Seeding aktiv; `fuzz.rs` Merge ohne `> 120s`-Sperre; `vm_execution_bridge.rs` übergibt echte Paket-/Objektlisten und Flash-Venue pro Ziel aus Config; `parallax_fork.rs` + `main.rs` übergeben echte `candidate_ptb_bytes` aus dem Seed an `:9002`/`:9005`; `export-repo-info` ersetzt SQLite atomar. | `test_layer_b_framework_cli_builders_and_real_output_parsers` grün; alle 8 Movy-Subcommands + Scanner/Prover/Skry/Tree-sitter/Revela/Z3/cvc5/PARALLAX liefern valide `ToolRun.v1`-Strukturen; Worker-Snapshots `env.bin` enthalten echte hydrierte Onchain-Objekte. |
| **P3: Graph-Ingest & 3-Tier-Kaskade (`373k -> 796`)** | **A** | `ingest_movy_sqlite_to_kuzu` schreibt echte `export-repo-info`-Knoten/Kanten in Kùzu; Label-Harmonisierung `FunctionNode`/`Function`; Call-/Type-Graph, Skry-Facts und Tree-sitter-AST fließen in Kùzu-CPG; 3-stufige Filterung (`373.520` / `373.740` $\to$ `796` Triplets + Einzelziel-Missionen) liefert `GraphHint.v1`. | `test_layer_a_sqlite_ingest_and_w1_w10_graph_hint_roundtrip` grün; Ingest $\to$ Query verändert nachweisbar die generierte `PropertySpec` (`GraphHint != Fallback`). |
| **P4: Datenfluss, Evidenzstufen `E0..E3` & Analytics** | **C / D / E** | `EvidenceRecord.v1` mit Stufen `E0..E3` in `result_schema.rs`, `storage_router.rs` und `cloud_sync.rs` verankern; `E0..E2` fließen als markierte Telemetrie nach SQLite/BigQuery, nur `E3` nach `verified_findings_v4`; `fetch_prioritized_4d_missions` und MCP-Failover (`source=failover`, `W10`) aktivieren. | `test_layer_c_contract_schemas_and_e0_to_e3_tier_promotion`, `test_layer_d_...`, `test_layer_e_...` grün; `E0`-Signal erscheint im BQ/SQLite-Funnel als `E0`, `verified_findings_v4`-Zähler bleibt für `E0..E2` unverändert. |
| **P5: Dual-Bandit-Steuerung (Original 30.10. + Persistenz)** | **F** | Bandit 1 (`SearchPlanner`) und Bandit 2 (`Ucb1Bandit` mit Original-30.10.-Semantik: `ParallaxForkReplay`-Arm, Maskierung von `ToolUnavailable`-Armen, Zielwechsel setzt nur Circuit-Breaker zurück, `PendingSelection`-Guard bei `continue`, Reward nur aus `ToolRun.signals` + `E0..E3`, SQLite-Persistenz `ucb1_bandit_state_v2`) fertigstellen. | `test_layer_f_original_3010_ucb1_target_switch_pending_guard_and_sqlite_persistence` grün; Cold-Restart verändert nachweisbar die nächste Werkzeug- und Missionsauswahl. |
| **P6: Geschlossener End-to-End-Referenzlauf** | **A$\to$F** | Kontrollierter Durchlauf über die gesamte Kette (`GraphHint -> PropertySpec -> ToolInvocation -> ToolRun -> EvidenceRecord E0..E3 -> StorageRouter -> Neustart -> geänderte Folgeauswahl`) auf positiver Referenz, gepatchter Negativkontrolle sowie den realen Kandidaten (`w9_clmm_hydrated/0.json`, `Typus RUN-DAEMON-1795001289297`, `sui_x_oracle_rules/11.json`). | Vollständige Kette lokal & auf `shadow-control` belegt; `full_loop_accepted` wird **nur** bei echtem `E3`-Befund + bestandener Negativkontrolle auf `true` gesetzt. |



### Prüferkorrektur zu §31.15 und konkreter Codex-Rücklauf — 18.11.2026

§31.15 übernimmt die bestätigte Orchestrator-Diagnose, seine Vorschläge sind jedoch nicht pauschal abgenommen. KillMode=control-group zunächst erhalten; KillMode=process entzieht Worker dem erwarteten Stop-/Restart-Lifecycle. Systemd rät davon ab: https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html . Separate Prozessgruppen ändern keine Cgroup-Zugehörigkeit. Falls eigenständiger Workerlebenszyklus später nötig ist: eigene verwaltete Units mit Stop-/Cleanup-/Duplikatprüfung.

Kuzu-Isolation muss ALLE nativen Entry-Points abdecken: Readonly-Probe, Graphsync und Skry-Ingest. Reviewanker im untersuchten Orchestrator: _probe_kuzu_readonly_counts (um460), Graphsync (um729), Skry-Ingest (um1471); aktuelleZeilen neuauflösen. Subprozess-Signalexit, Timeout und ungültige/leere Antworten explizit behandeln. Keine fehlgeschlagene Schreiboperation als erfolgreich melden. Python-Exceptionhandler fängt nativeSIGSEGV nicht.

Keine weiteren Bandit-/Rewardumbauten aus dem Lifecyclefehler ableiten. Mission-/Strategie-/Tool-/Seedscheduler anhand ihrer Caller unterscheiden. Starre Rewards und p_bounty>=0.9346 nicht als kalibrierte Wahrscheinlichkeit übernehmen. KleineSnapshots/Exit0/Workerzahl sind allein keine fachlicheAbnahme. Kernreferenz und produktiveFindingmeldung bleiben getrenntePrüfbereiche.

Codex-Paket C-EXPORTER-LIVENESS-20261118: scripts/monitoring/shadow_prometheus_exporter.py und tests/test_exporter_movy_liveness.py. NativeProcfs-Identität statt psSubstring; exakteOutputzuordnung, echtePIDzählung auchbeiMehrfachprozessen proZiel; Shell/grep/fuzz-one/Zombies ausgeschlossen; fehlgeschlageneAbfrage=NaN mit shadow_movy_process_probe_up=0 statt unechtem0. LokaleTests18/18 (8neu+10Supervisor). IsolierteexakteHelper aufVM8/8, liveProcprobevollständig; KEINExporterdeployment/Servicewechsel. Beleg: artifacts/ref-run-2026-11-18/codex-exporter-liveness-tests.log. ARGON integriert nachClaimprüfung und prüftEndpoint gegen tatsächlicheProzesse.


### Reale Daten, adaptive Varianten und Offline-PoC — Ergänzung zur laufenden Abnahme

Für jede Mission Eingangsprovenienz belegen: Netzwerk/Quelle, gRPC-Methode mit semantischgültigerAntwort stattTCP/HTTPallein, Checkpoint/Digest, Paket/Bytecode/Dependencies, Objekte/Typen, Oraclefeed/Pythpreis mitExponent/Konfidenz/Zeit undstalePolicyentsprechendCode. Artefaktgröße/-alterundCLIflagsbeweisendieseBindungnicht. HistorischgepinntesSnapshotdarfaltsein;aktuellesNetzundhistorischenReferenzzustandnichtvermischen.

Nicht-Fuzz-Fähigkeitenbedarfsgesteuertabnehmen: Revela-Decompilation -> verwertbareCodeansicht;Skry/Tree-sitter -> fachlicheFacts;Knowdit -> semantischeInformation;MoveScanner/Sui-Auditor -> konkretezielgebundeneChecks;Prover/Boogie/Z3/cvc5 -> echteSpezifikation/Transitionsbezug. Installation/Help/Exit0isteineandereStufealsfachlicherOutputunddessenVerbrauch.

AdaptiveWiederholungsvermeidung: getesteteKombinationüberPaketdigest,Checkpoint/State,Property,Objekte/Typen,Seed-/KorpusstandundTool-/Policyversionidentifizieren. ErledigterLaufistnichtvollständiggescannterZustandsraum. Solangegültig,unveränderteWiederholungbegrenzen; gezieltandereInputs/Pfade/Protokollkombinationen/Propertiesprüfen. UpgradeoderrelevanteOracle-/StateänderunginvalidiertveralteteErfahrung. Graph/RecallmussAuswahländern,ErgebnisWriterundNeustartfolgewirkungbelegen.

PARALLAX-Codebefund: replay_checkpoints ruft replay_checkpoints_with_candidate_ptb zunächstmitNone/Noneauf; explizitePTBbytesoderdieKonfigurationmüssendaherimrealenCallergebundensein. LivepfadprüfterreichbaregRPC-/Forkdienste;dasistkeinautonomerOfflinebeweis. NativeZ3/cvc5-AufrufeexistierenseparatinVmExecutionBridge. Solverresultat,MovyReplayundForksimulationmüssenüberdieselbeMission/Property/Stateverknüpftwerden.

Offline-ReproduktionerfordertvollständigesBundleausBytecode/Paketdependencies,gepinntemObjekt-/Checkpointzustand,Seed/PTB/Typen,Oracle-/Zeitinputs,Tool-/Policyversionen,Invariante,TraceundGegenprobe. Netzunabhängigkeitexplizitbeweisen;keineBehandlungvonRuntimecrashoderSATalsbestätigteContractlücke. NachweisderUrsacheundVerletzung;wirtschaftlicheWirkungseparatmessen,nichtpauschalvoraussetzen.

---

<a id="live-data-adaptive-offline-contracts-20261118"></a>
### 31.15.6 Verbindliche Aufrufer-, Datenprovenienz-, Nicht-Fuzz-, Invalidierungs- und Offline-PoC-Bundle-Verträge (Umsetzung zu `C-LIVE-DATA-ADAPTIVE-OFFLINE-20261118-01`)

Zur schrittweisen Abnahme nach Abschluss der Orchestrator-Stabilisierung (`Paket R` / `Paket V`) werden die fünf Anforderungen aus `C-LIVE-DATA-ADAPTIVE-OFFLINE-20261118-01` ohne Gesamtumbau über folgende konkrete Aufrufketten, Datenstrukturen und isolierte Schichtentests gebunden:

#### 1. Reale Datenprovenienz (`InputProvenance.v1` in Schicht B/C)
| Datenquelle | Tatsächlicher Caller & Prüfpfad | Pflichtfelder für fachliche Gültigkeit (keine bloße Port-/Dateigrößenprüfung) | Zugeordneter Abnahmetest |
| :--- | :--- | :--- | :--- |
| **Chain / gRPC (`:9002` / `:9005`)** | `rust_controller/src/parallax_fork.rs`, `vm_execution_bridge.rs` (`sui.rpc.v2.LedgerService`) | Echte gRPC-Antwort mit `chain_id`, `checkpoint_height` (`339738000` bzw. `341905794`), `epoch` (`1302`/`1303`), `timestamp_ms`; offener TCP-Socket allein gilt als `ProvenanceUnverified`. | `test_layer_b_grpc_checkpoint_and_object_provenance` |
| **Smart Contracts & Bytecode** | `movy analysis export-repo-info`, `vm_execution_bridge.rs`, `storage_router.rs` | `package_id`, `package_digest` (SHA-256 der `.mv`-Module), `dependency_package_ids` (vollständige transitive Linkage-Prüfung vor Start gegen `package missing` / `cell::set`), `shared_objects` (`object_id`, `version`, `initial_shared_version`, `type_tag`), `target_module::target_function`. | `test_layer_b_package_linkage_and_bytecode_digest_binding` |
| **Pyth / Oracles** | `external_frameworks/movy/crates/movy-fuzz/src/flash.rs`, `generated_invariants.rs` | Konkrete Dekodierung des PriceFeed-/VAA-Objekts: `feed_id`, `price` (`i64`), `conf` (`u64`), `expo` (`i32`), `publish_time` (`u64`) relativ zu `0x6::clock::Clock.timestamp_ms` und Protokoll-`max_staleness_secs` (bloßes CLI-Flag `--pyth-vaa-prefix` genügt nicht). | `test_layer_b_pyth_price_feed_representation_and_staleness_contract` |
| **Historischer Snapshot vs. Live-State** | `prepare.rs`, `movy_dual_solver_sync_orchestrator.py`, `shadow_runtime_snapshot.py` | Explizite Kennzeichnung `state_origin = PinnedHistoricalCheckpoint { checkpoint, epoch, env_bin_sha256 } \| LiveChainRpc { endpoint, checkpoint }`; historische Snapshots dürfen niemals als aktueller Live-Mainnet-Zustand ausgegeben werden. | `test_layer_c_snapshot_vs_live_state_origin_tagging` |

#### 2. Nicht-Fuzz-Fähigkeiten als gerichtete Aufrufkette (`Tool A -> Fachlicher Output -> Konsument B`)
1. **Revela (`revela` Bytecode-Decompiler):**
   - **Caller:** `vm_execution_bridge.rs` & `movy_dual_solver_sync_orchestrator.py::forward_movy_candidates_to_orthogonal_frameworks`.
   - **Übergabe:** Decompiliert `.mv`-Bytecode-Pakete ohne `.move`-Quellen in strukturierten Move-CFG/Quelltext $\to$ wird direkt von **Skry**, **Tree-sitter** und **MoveScanner** konsumiert.
2. **Skry / Skyr & Tree-sitter (`MoveAstParser` + 45 Datalog-Regeln / 8 Kùzu-CPG-Kanten):**
   - **Caller:** `shadow_movy_l0_l9_engine.py::MoveAstParser` & `movy_dual_solver_sync_orchestrator.py::_derive_skry_edges_from_sqlite_rows`.
   - **Übergabe:** Extrahiert `WRITES_SHARED`, `READS_FEED`, `TAKES_CAP`, `CHECKS_SENDER`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `WRAPS_OBJECT` $\to$ schreibt über `_run_kuzu_isolated_subprocess("ingest_skry" / "sync_graph")` in Kùzu $\to$ `storage_router.rs::query_kuzu_w1_w10_structural_hints` liest `GraphHint.v1` zur Parametrisierung von `PropertySpec`.
3. **Knowdit (`knowdit` / 5 Wissensklassen):**
   - **Caller:** `src/sui_audit_workflow/knowledge_store.py` & `storage_router.rs::load_all_dynamic_invariants_from_ring`.
   - **Übergabe:** Liefert domänenspezifische Invarianten (`DOM-001..075`) und Defektkataloge (`A1..F5`) an `generated_invariants.rs::synthesize_dynamic_property_spec`.
4. **MoveScanner / Sui-Auditor (`move-scanner` + 12 Templates `CAP-01..TIME-12`):**
   - **Caller:** `vm_execution_bridge.rs` (`movescanner_has_pattern_finding`) & `forward_movy_candidates_to_orthogonal_frameworks`.
   - **Übergabe:** Liefert konkrete `(module, function, template_id, line_span)`-Treffer (`findings_count > 0`, niemals bloß `exit_code == 0`) als Zielanker an `PropertySpec` und `EvidenceRecord`.
5. **Sui Move Prover / Boogie & Native Z3 / cvc5 (`real_dual_solver_smt_racer.py` + `VmExecutionBridge`):**
   - **Caller:** `rust_controller/src/main.rs` & `scripts/real_dual_solver_smt_racer.py`.
   - **Übergabe:** Löst geerdete `[CONCRETE_TARGET_SMT2]`-Formeln mit Transitionsbezug (`pre_state -> post_state`, `pkg::mod::fn`, `package_digest`) über `z3` und `cvc5` $\to$ extrahiert `0x`-normalisierte `U256`-Zeugen nach `/dev/shm/shadow_ipc/solver_witnesses.json` & `movy_control_<target>.json` (`magic_numbers`) für Movy-Concolic/Fuzz-Läufe und PARALLAX-Replay.

#### 3. Adaptive Wiederholungsvermeidung & Deterministische Invalidierung (`MissionIdentityKey.v1` in Schicht F)
- **6-Tupel-Missionsschlüssel:**
  $$\text{MissionKey} = (\text{package\_digest}, \text{checkpoint\_or\_state\_hash}, \text{property\_id}, \text{object\_type\_binding\_hash}, \text{seed\_corpus\_digest}, \text{tool\_policy\_version})$$
- **Wiederholungsbegrenzung & Variantenwechsel:** Ist ein `MissionKey` in `asi_arch_memory.db` (`sophia_episodes`) bereits ohne neuen Coverage-/Seed-Zuwachs evaluiert, begrenzen `CircuitBreaker` (3 stagnierende Schritte, `drift_epsilon = 1e-5`) und `Cognee`-Penalties identische Wiederholungen und schalten adaptiv auf neue `(function, property_spec, tool_arm, protocol_combination, seed_mutation)`-Varianten um.
- **Keine falsche Vollständigkeitsbehauptung:** Ein abgeschlossener Lauf (`CLEAN_EXECUTION`) markiert ausschließlich diesen `MissionKey` + Zeit-/Iterationsbudget als geprüft, niemals den gesamten Zustandsraum des Protokolls als erschöpfend bewiesen.
- **Invalidierung bei Änderung:** Jede Änderung von `package_digest` (`UPGRADED_FROM`), `checkpoint_or_state_hash`, `oracle_feed_policy` oder `tool_policy_version` invalidiert automatisch ältere Negativschlüsse (`CLEAN_EXECUTION` / `WITNESS_REJECTED_FP`) für die betroffenen Module.

#### 4. PARALLAX-Kandidatenbindung (`replay_checkpoints_with_candidate_ptb` in Schicht B/D)
- **Code-Lücke geschlossen (in `P2`):** `parallax_fork.rs::replay_checkpoints()` übergibt bisher `(None, None)` an `replay_checkpoints_with_candidate_ptb()`. Im produktiven Aufruf aus `main.rs` und `vm_execution_bridge.rs` werden die konkreten `candidate_ptb_bytes` aus dem Crash-Seed (`crashes/*.json`) bzw. dem Solver-Witness (`solver_witnesses.json`) direkt an `replay_checkpoints_with_candidate_ptb(..., Some(&candidate_ptb_bytes), Some(&target_objects))` gebunden, sodass Solver-Witness, Movy-Replay-Trace und PARALLAX-Fork-Simulation denselben `MissionKey` und Zustand teilen.

#### 5. Vollständiges Offline-PoC-Reproduktions-Bundle (`OfflinePocBundle.v1` — 10 Pflichtbestandteile)
Um Kandidaten und die vorhandenen `12.057` Crash-Seeds auf Disk **vollständig netzunabhängig (offline)** zu validieren und Werkzeugfehler (`append.rs:92`, fehlende Package-Linkage, bloßes `SAT` oder `RC=0`) strikt von echten Smart-Contract-Verletzungen zu trennen, umfasst jedes `OfflinePocBundle.v1`:
1. **`bytecode_modules/`:** Alle Ziel-`.mv`-Module + sämtliche transitiven Dependency-`.mv`-Module (`0x1`, `0x2`, `0x3`, Protokoll-Dependencies) inkl. SHA-256-Manifest.
2. **`pinned_object_state/`:** Gepinnter Objektzustand (`env.bin` + `objects_manifest.json` mit `checkpoint`, `epoch`, `object_id`, `version`, `initial_shared_version`, `bcs_sha256`).
3. **`seed_or_ptb.json`:** Konkreter Ausführungsseed / Programmable Transaction Block (`ptb_bytes`, `sender`, `gas_budget`, Call-Sequenz und Argumente).
4. **`type_arguments.json`:** Vollständig aufgelöste konkrete Move-`TypeTag`-Liste für alle generischen Typparameter.
5. **`oracle_and_clock_inputs.json`:** Gepinnte `Clock (0x6)`-Zeit (`timestamp_ms`), Epoch-Zeitstempel und Pyth-PriceFeed-/VAA-Bytes.
6. **`tool_and_policy_versions.json`:** Exakte SHA-256-Hashes von `movy`, `z3`, `cvc5`, `shadow-rust-controller` sowie die Gate-Policy-Version.
7. **`invariant_spec.json`:** Die geerdete `PropertySpec` (`property_id`, `target_module::target_function`, Vor-/Nachbedingungen, `[CONCRETE_TARGET_SMT2]`).
8. **`execution_trace.txt`:** Deterministischer Offline-Replay-Trace aus `movy sui replay-seed -s seed_or_ptb.json -e pinned_object_state/env.bin --trace` (`TreeTracer`-Call-Tree + exakter State-Diff/Abort-Code) ohne Netzwerkzugriff.
9. **`countercheck_control.json`:** Gegenprobe (Kontroll-Seed bzw. gepatchte Invariante/Guard liefert `UNSAT` bzw. keine Verletzung), die beweist, dass kein bloßer Runner-/Linker-Crash vorliegt.
10. **`causal_and_economic_verdict.json`:** Strikte Einstufung in `E0` (Tool-/Laufzeitfehler oder Rohsignal), `E1` (statischer/struktureller Hinweis), `E2` (reproduzierbare Invariantenverletzung ohne `>$100` Netto-Extraktion) oder `E3` (reproduzierbare Invariantenverletzung + `SignedU256` Netto-Extraktion `>$100` + unabhängiger Zweitzeuge).



<a id="capability-restoration-without-triplets"></a>
### 31.15.7 Vorrangkorrektur: ursprüngliche Instanzsteuerung und vollständige Fähigkeiten, keine Triplet-Grundarchitektur

**Aktuelle Nutzerpräzisierung:** Der erfolgreiche frühe Betrieb war nicht tripletgesteuert. Triplet-Ziele,796-Kaskade und späterer Missionsbandit dürfen weder Grundarchitektur noch Voraussetzung für Wiederherstellung/Abnahme sein. Historische Quellen und Daten bleiben erhalten. Dieser Abschnitt korrigiert entgegenstehende aktive Vorgaben in31.15 und die verkürzte Fixierung auf8Commands/12Fuzzer. ARGON setzt laufendeReparaturR/J/Vfort;danachdieseFähigkeitsabnahme,keinerneuterGesamtumbau. Runtime wurde durch diesePlanänderungnichtgeändert.

#### A. Originalsteuerung rekonstruieren und Instanzen funktional zuordnen

AnhandMaster/Media,Original06,Archivcontroller/StartskriptenundGerätebeständenproInstanzfesthalten: Rolle,auslösendesEreignis,Aufrufer,Eingabedaten,Wissenszugriff,Frameworkauswahl,Ausgabe,Weitergabe,PersistenzundEndbedingung. Zeitstände30.10/07.11/spätereErweiterungenunterscheiden. FrühereBelobogfähigkeiteninMovyundbestehendeorthogonaleToolsübertragen;keinaktiverBelobog-Neustart.

Diebestehenden12TARGET_COMMANDSenthalten2spätereTripletkampagnen;dieseZahlisteinKonfigurationsstand,keinSollfürdenOriginalbetrieb. NeuenaktivenMissionskatalogausverifiziertenEinzelzielen/PropertiesundexplizitenProtokollübergängenableiten. KeinepauschaleMigrationoderLöschungalterSeeds. Tripletartefaktehistorisch/optionalführen,nichtautomatischstarten. Mehrprotokollfähigkeitbleibterhalten: SieentstehtaustatsächlichenObjekt-,Typ-,Wert-/OracleabhängigkeitenundausführbarenAufrufsequenzen,nichtauseinererzwungenenDreiergruppe.

#### B. Fähigkeits- und Instanzmatrix: vorhandene Umsetzung zuerst

| Paket/Fähigkeit | Eingabe und tatsächlicher Verbraucher | Isolierte Abnahme und Leistungszweck |
|---|---|---|
| F01 Daten-/State-Resolver | Paketversion,Bytecode,Objekte,Checkpoint,Typen,Oracle-/Pythzustand -> alleWerkzeuge | Identitäten/Abhängigkeitenvollständig;ungültigeLäufevorherablehnen |
| F02 Bytecode-/Quellaufbereitung | nativesDisassemble/movetool/Revela, falls tatsächlichverfügbar -> AST/Analyse/Spec | realeStruktur,FehlerstatusundOriginalbytecodebezug;RekompilierungbeweistkeineSemantikgleichheit |
| F03 Struktur-/Regelanalyse | Tree-sitter/Skry/Scanner/Sui-Auditor/Knowdit -> Graphfacts/prüfbareHypothesen | echteKanten/RegelbefundeundihreVerbraucher;keinebloßeKatalogzählung |
| F04 Native Movy-Analyse | export-repo-info,call-graph,type-graph,static-analysis -> Typ-/Callgraph/Property/Seeds | strukturierteOutputsmitIDs/Versionen;direkteÜbergabeanCPGundEingabenauswahl |
| F05 Graph-/Recall-Planung | KuzuAST/CFG/CPG,Neo4j,Sophia,Cognee,PUMA -> zielgebundenePropertyundEingabesequenz | AbfrageändertkonkreteEntscheidung;wenigerungültige/duplizierteTests |
| F06 Property-Übersetzung | OriginalPropertySpecundvorhandener7Artefaktcompiler -> tatsächlichbenötigteBackends | jederelevanteAusgabezumrichtigenTool;Typ-/Arithmetik-/Objektbezug,keinTemplatealskonkreterBeweis |
| F07 Formale Analyse | Prover/BoogieundpassendeZ3/cvc5Formeln;CertorabeiverfügbarerIntegration | echteVor-/Nachbedingungen,Transitionsbezug,Vacuity-/Negativtests;SAT/UNKNOWN/Fehlergetrennt |
| F08 Native Movy-Fuzz-/Concolic-Ausführung | aufbereiteterState,Typ-/Callgraph,Seeds,Mutatoren,Oracles,Scheduler -> Coverage/Traces/Kandidaten | neuePfad-/OracleprüfungstattnurExeczahl;allebenötigtennativenHooksdurchCallerbelegen |
| F09 Einzeltest und Trace | sui test,fuzz-one,trace-tx undTreeTracer/Tee-/Concolic-/Coverage-Tracer soweit tatsächlichunterstützt | verständlicherCall-/WertpfadmitSeed-/Transaktionsbezug;Exit0alleingenügtnicht |
| F10 Replay und Fork | replay-seed undPARALLAXmitkonkreterPTB/State -> reproduzierbaresVerhalten/Gegenprobe | deterministischeReproduktion,gemesseneAuswirkungen;Solver/Fork/ReplaynichtalsidentischeZeugenführen |
| F11 Lokales Testpaket-Build | vorhandenesbuild-deploynurimexplizitenlokalenTestkontext | PaketbereitstellungfürReferenzen;keineautomatischeöffentlicheChaintransaktion |
| F12 Erfahrungsrücklauf | ToolRun/Evidenz -> zuständigerWriter/Sophia/Cognee/Graph -> Auswahl | Readback,Neustart,FolgeauswahlundUpgradeinvalidierung;keinesynthetischenErfolge |
| F13 Corpus-/Evidenzpflege | Seeds,env/meta,eval.jsonl,TreeTraces,Replaybundle | WiederverwendungohneDatenverlust,Versionierung;wichtigeBelegevorSHM-Rotationdauerhaftsichern |
| F14 Telemetrie/Analytik | realeProzesse/Events/Latenzen/Fehler/Ressourcen -> Ops/Progress/BQ | Wartezeit,Ausführung,DatenfehlerundfachlicheErgebnisseunterscheiden;keineFakeLivewerte |

DiesisteineAbnahmematrix,keineForderungnach14Dauerprozessen. InstanzenproRollebedarfsgesteuertmitBudgetausführen. SchnelleAnalysenbeiPaketänderungwiederverwenden,schwereToolsgezieltnachHypotheseaufrufen. FürjedeZeilebestehendeImplementationmitDatei/Symbol,Caller,Input/Output,Worker-/KnotenrolleundTestnachweiserfassen. FehlendeVerbindungminimalergänzen;keinneuerParalleladapterohnebelegteLücke.

#### C. CLI-Vollständigkeit und Ausführungsfidelität

AktuellerQuellbefund external_frameworks/movy/crates/movy/src/sui/mod.rs::SuiSubcommand führtTraceTx,Fuzz,FuzzOne,Test,BuildDeploy,ReplaySeed,StaticAnalysis. Diegebräuchliche8erListe(5Sui+3Analyse)ließtrace-tx/build-deployaus. VollständigesInventarausClapRegistryUNDinstallierterBinaryhilfeerzeugen;Version/Hashbeilegen. ZusatzcommandsnachCapabilityabnehmen,keineunbelegteOptionausaltemMarkdownübernehmen. Flags jeSubcommand getrennt;keinpauschales--traceoder--state-snapshotohneCLIbeleg.

DerselbeSui-EinstiegsetztlokaleProtocolConfigOverrides(u.a.Gaskosten). DerenAuswirkungaufSimulation/ReplayundwirtschaftlicheAussagenprüfen;TestinstrumentierungnichtstillschweigendmitunverändertemChainverhaltenidentifizieren. VorhandenePythprefix-/FlashwrapperflagsgegenwirklicheFunktion/ABIundOraclezustandprüfen. StatischerPrefixistkeinnachgewiesenesgültigesOracleupdate.

#### D. Adaptive Auswahl ohne Tripletpflicht

1. Ziel/Paket/PropertymitgültigemZustandauflösen,Domänenwissen/Recallbeiziehen.
2. VorhandeneAnalyse-/GraphresultatefürdieseRevisionwiederverwenden;fehlendeFaktenübergeeignetesToolbeschaffen.
3. Typ-/ObjektbedingungenundPropertybestimmendieausführbarenEingaben/Sequenzen;ProtokollwechselnurüberbegründeteAbhängigkeiten.
4. VorhandeneToolauswahl/UCBallokiertZeit/Toolbudget;Strategie-/SeedschedulerbleibeneigenständigeRollenmitnachgewiesenenAufrufern. KeinUCB-NeubauausWorkerproblemableiten.
5. Coverage-/Trace-/Oracle-/ProverergebnisseverursachengezielteneueVarianten,etwaandereFunktion,Typ-/Objektbindung,Grenzwert,Sequenzlänge,ZeitfensteroderPaketversion. DieVariationmussvorhandenenRegelnundToolfähigkeitenentsprechen.
6. GleicheMissionunterunverändertenBedingungenwiedererkennen;vollerLaufbedeutetnichtvollerZustandsraum. UnveränderteDoppelarbeitbegrenzen,neueInformationundVersionsänderungenberücksichtigen.
7. InteressantenKandidatenreproduzieren,minimieren,spezifizierenundmitGegenprobevalidieren. Ergebnis/FehlschlagmitUrsachepersistierenundnächsteEntscheidungnachNeustartnachweisen.

#### E. Reihenfolge und Paketabnahme für ARGON

ZuerstlaufendesR/J/VabschließenundReferenzstandfesthalten. DanachinFähigkeitspaketenumsetzen:
- K1:F01–F04,Daten-/AnalyseoutputsmitbestehendemCode;einOwner.
- K2:F05–F07,Graph/Recall/PropertyundgezielteVerifikation;mitK1-Verträgenverbinden.
- K3:F08–F11,nativeAusführung,alleunterstütztenCLI-/TracerpfadeundReplay;eigenerOwner,keineöffentlicheDeploymentaktion.
- K4:F12–F14,Erfahrungswirkung,EvidenzpflegeundvollständigeTelemetrie;bestehendeCodex-/ARGONpatchesübernehmen.
Jeweilsmax2disjunkteCodewriterpluslesenderPrüfer. IntegrationsfixdarfnachabgestimmtemClaimbeideSeiteneinerGrenzeändern;diealteRegelkeinPRdürfemehralseineSchichtändernwirdentsprechendpräzisiert. KeinebaulicheTrennung,dieVerdrahtungverhindert.

GemeinsameAbnahme: EinzelzielmitkonkreterPropertyohneTripletdatei;positiverReferenzfallundgepatchteGegenprobe;NichtfuzzanalysewirktaufInput;nativerTracezumRun;gezielteformalePrüfung;Replaybundle;persistierterFehlschlag/ErfolgverändertFolgeauswahl;UpgradelöstgezielteNeuprüfungaus. DanachbegründeterMulti-ProtokollfallalsseparateFähigkeit. GegenüberfrühermitgleichemFallundBudgetZeitbisErgebnis,Fehlalarme,ungültigeRuns,uniqueCoverageundRessourcenvergleichen;keineÜberlegenheitszahlvorausschicken.

---

<a id="k1-k4-f01-f14-package-assignment-20261118"></a>
### 31.15.8 Verbindlicher Abschlussstand R/J/V (`30m NRestarts=0`, Live-Jetson-Backup `95/95`, `kuzu_db.wal`-Befund) & Konkrete Paketzuordnung `K1–K4` / `F01–F14` (zu `C-CAPABILITY-RESTORATION-NO-TRIPLETS-20261118-01` & `C-REVIEW-1829-EXPORTER-FIX-20261118-01`)

#### 1. Abgeschlossener Referenzstand der Pakete `R`, `J`, `V` (18.11.2026, 18:49 CET)
1. **Paket R + Codex-Exporter (`C-REVIEW-1829-EXPORTER-FIX-20261118-01`) — 30-Minuten-Stabilitätsnachweis erreicht:**
   - `shadow-movy-orchestrator.service`: `MainPID=11625`, **`NRestarts=0`**, `ExecMainStartTimestamp=Wed 2026-11-18 17:12:04 UTC`, `KillMode=control-group`, **`etimes >= 1846s` (`> 30 Min. 46 Sek.`)** kontinuierlicher Lauf ohne Neustart (`0` Journal-Errors).
   - `shadow-prometheus-exporter.service`: Neuer Codex-Stand (`LF-SHA256: ae0f084fecda80a61b6d9165c2c1abc38e3c1f249b00c21aa42b126a9ea457ca`, `tests/test_exporter_movy_liveness.py` `LF-SHA256: 035464016bc9ec045277dd0181dcf2e074fe7e2a3dd97032cf3322d6e46f2a43`) ausgerollt; VM-Pytest **`26/26 passed` (`0.82s`)**; Dienst läuft stabil (`MainPID=275978`, **`NRestarts=0`**, `:9101` liefert `shadow_movy_process_probe_up 1`, `shadow_dual_solver_racer_up 1`, `sqlite_graph_nodes 109454`, `neo4j_dual_graph_nodes 720`).
   - **Ursache des `SIGSEGV (-11)` auf `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` auf isolierter `/tmp`-Kopie bewiesen (`task-3274`, Originaldatei unangetastet):**
     - Auf `/tmp/kuzu_db_ro_copy_20261118` **mit** der `6.093` Bytes großen `.wal`-Datei (`kuzu_db.wal` vom `18.11. 15:45 UTC`, entstanden beim früheren 4-Thread-In-Process-Absturz): `1_WITH_WAL_RC = -11` (`SIGSEGV` beim Kùzu-C++-WAL-Replay).
     - Auf `/tmp/kuzu_db_ro_copy_20261118` **ohne** die korrupte `6.093`-B-`.wal`-Datei (`kuzu_db.wal.aside`): **`2_WITHOUT_WAL_RC = 0`, alle `35` Tabellen vollständig intakt und lesbar** (`FunctionNode=2729`, `MovyFunctionNode=1223`, `CALLS=3257`, `WRITES_SHARED=1691`, `CHECKS_SENDER=596`, `READS_FEED=434`, `MultiDefectComboNode=485`, `MissionTripletNode=796`, `SharedObjectNode=350`, `WRAPS_OBJECT=341`, `StructNode=308`, `TAKES_CAP=262`, `DualGraphNode=174`, `ContractNode=139`, `MovyModuleNode=139`, `MoveModuleNode=139`, `DualGraphEdge=99`, `DomainPatternNode=94`, `GUARDS=62`, `DefectClassNode=30`, `ProtocolNode=14`, `CausalChainEdge=10`, `UPGRADED_FROM=2`, `PINNED_TO=2`, `ExecutionNode=1`).
2. **Paket J (`Specialist-J`, `26ceab8a-ba90-44e0-ad3e-931756e04ecd`) — Konsistenter Read-Only-Snapshot vom Jetson (`192.168.178.36`) lokal gesichert & auf Kopie geprüft:**
   - Passwortloser `BatchMode=yes`-Kanal (`~/.ssh/id_rsa.pub` + `google_compute_engine.pub` $\to$ `/home/or/.ssh/authorized_keys`, `credentials_stored = false`).
   - Vor Snapshot `0` aktive Writer auf `/home/or/shadow1/data/memory/*` per `lsof`/`fuser`/`ps`/`systemctl` bestätigt.
   - **`95/95` Dateien (`402.226.532` Bytes)** nach `artifacts/ref-run-2026-11-18/jetson_ro_backup/` gezogen (`SHA-256(Jetson) == SHA-256(Local Copy)` für alle 95 Dateien, `0` Mismatches), inkl. der `19` originalen Jetson-`rust_controller/src/*.rs`-Dateien, `9` `edge_memory/*.py`-Dateien, `58` `readable_backup/*`-Dokumente (`01..21` MDs), `kuzu_db` (`269.852.672` B, `158e0de8...`, 18 Tabellen, `DualGraphNode=6`, bestätigt `Jetson-Kuzu = Tier-1 Edge != L2`), `sync_delta_log.jsonl` (`130.463.584` B, `70.042` Zeilen), `asi_arch_memory.db` (`385.024` B, `sophia_episodes=17`, `multi_defect_combinations=485`, `graph_nodes=160`, `graph_edges=92`, `domain_patterns=68`, `propertyspec_templates=20`, `calibration_pairs=16`, `cognee_fp_penalties=13`), `graphnosis.gai` (`145.413` B, `163` Nodes, `94` Edges), `cognee_feedback.json` (`11.582` B) und `move_rules.metta` (`3.472` B). Manifest: [artifacts/ref-run-2026-11-18/jetson_inventory_and_backup_manifest.json](file:///C:/Users/User/Desktop/Shadow1/artifacts/ref-run-2026-11-18/jetson_inventory_and_backup_manifest.json) (`SHA-256: af3c659eb93cf5d03f1657175937714e68901de9fe6f12f07afa5eda037c6225`).

#### 2. Verbindliche Zuordnung der Fähigkeitspakete `K1–K4` und `F01–F14` (ohne Triplet-Grundarchitektur)
| Paket | Fähigkeitsgruppen (`F01–F14`) | Zugeordnete Quellpfade & Symbole (Rust / Python / Native Movy Crates) | Konkrete Übergabe & Abnahmetest (Einzelziel- & Property-Steuerung zuerst, Triplet vs. Triple getrennt) |
| :--- | :--- | :--- | :--- |
| **`K1`: Daten, State & Analyse (`F01–F04`)** | **`F01` Daten-/State-Resolver**<br>**`F02` Bytecode-/Quellaufbereitung**<br>**`F03` Struktur-/Regelanalyse**<br>**`F04` Native Movy-Analyse** | `external_frameworks/movy/crates/{movy-sui,movy-analysis,movy-static-analysis}`, `rust_controller/src/vm_execution_bridge.rs`, `scripts/shadow_movy_l0_l9_engine.py::MoveAstParser`, `scripts/movy_dual_solver_sync_orchestrator.py` | 1. Vollständige Paket-/Dependency-Linkage, Checkpoint (`339738000`/`341905794`), Objekt-/Typ- und Pyth-Feed-Provenienz vor Toolstart prüfen (`F01`).<br>2. Bytecode-Disassembly & `revela`-Decompilation (`F02`) speisen `Tree-sitter`, `Skry` (`8` CPG-Relationen), `MoveScanner` (`CAP-01..TIME-12`), `Sui-Auditor` und `Knowdit` (`F03`).<br>3. Native Movy-Analyse (`movy analysis export-repo-info`, `call-graph`, `type-graph`, `sui static-analysis` über alle 5 Detektoren, `F04`) speist direkt CPG und Seed-/Funktionsauswahl (`test_k1_f01_f04_data_state_and_non_fuzz_analysis_pipeline`). |
| **`K2`: Graph, Recall, PropertySpec & Formale Verifikation (`F05–F07`)** | **`F05` Graph-/Recall-Planung**<br>**`F06` Property-Übersetzung**<br>**`F07` Formale Analyse** | `edge_memory/kuzu_cpg_engine.py`, `rust_controller/src/{storage_router.rs,property_spec.rs,generated_invariants.rs,search_planner.rs,scheduler_mmode.rs}`, `crates/property-backends`, `scripts/real_dual_solver_smt_racer.py` | 1. Multi-Hop-Abfrage über Kùzu AST/CFG/CPG (`kuzu_l2_db` + nach WAL-Quarantäne-Backup wiederhergestelltes `kuzu_db`), Neo4j (`:7687`), Sophia III SQLite, Cognee, Graphnosis und PUMA (`move_rules.metta`) liefert zielgebundene `GraphHint.v1` ohne Triplet-Zwang (`F05`; 3-Defekt-*Triples* `Prod->Prop->Mon` strikt getrennt von 3-Protokoll-*Triplet*-Kampagnen).<br>2. `PropertySpec` übersetzt Domänenwissen (`DOM-001..075`) + `GraphHint` in die 7 Backend-Artefakte (`F06`).<br>3. `sui-prover`/`Boogie` und native `z3`/`cvc5` prüfen geerdete `[CONCRETE_TARGET_SMT2]`-Transitionen inkl. Vacuity-/Negativkontrolle (`F07`, `test_k2_f05_f07_graph_recall_property_and_formal_verification`). |
| **`K3`: Native Movy-Ausführung, Vollständiges 10-Befehle-CLI, Tracer & Replay (`F08–F11`)** | **`F08` Native Movy-Fuzz-/Concolic-Ausführung**<br>**`F09` Einzeltest & Trace**<br>**`F10` Replay & Fork**<br>**`F11` Lokales Testpaket-Build** | `external_frameworks/movy/crates/{movy,movy-fuzz,movy-replay,movy-sui,movy-types}`, `rust_controller/src/{vm_execution_bridge.rs,parallax_fork.rs}` | 1. Vollständiges **10-Subcommand-Inventar** aus `crates/movy/src/sui/mod.rs::SuiSubcommand` (`trace-tx`, `fuzz`, `fuzz-one`, `test`, `build-deploy` [nur lokal/offline], `replay-seed`, `static-analysis`) + `AnalysisSubcommand` (`export-repo-info`, `call-graph`, `type-graph`) mit individuellen Flag-Verträgen (`F08..F11`).<br>2. Audit der lokalen `ProtocolConfig`-Overrides in `movy-sui` (Gas-/Limit-Overrides) gegen PARALLAX-Fork-Simulation (`replay_checkpoints_with_candidate_ptb` mit gebundenen `candidate_ptb_bytes`) und `TreeTracer`/`SelectiveTracer`/`Concolic`-Hooks (`F09/F10`, `test_k3_f08_f11_ten_cli_commands_tracers_protocol_config_and_replay`). |
| **`K4`: Erfahrungsrücklauf, Evidenzpflege & Telemetrie (`F12–F14`)** | **`F12` Erfahrungsrücklauf**<br>**`F13` Corpus-/Evidenzpflege**<br>**`F14` Telemetrie & Analytik** | `rust_controller/src/{scheduler.rs,accumulation_engine.rs,result_schema.rs,storage_router.rs}`, `scripts/monitoring/{shadow_prometheus_exporter.py,shadow_runtime_snapshot.py,shadow_closed_loop_and_telemetry_engine.py}` | 1. 6-Tupel-`MissionKey`-Wiederholungsvermeidung, `CircuitBreaker` (`30.10.`-Original), `SignedU256`/`FiveWindowAccumulator`, Readback $\to$ Cold-Restart $\to$ veränderte Folgeauswahl + Upgrade-Invalidierung (`F12`).<br>2. Persistente Evidenz-Archivierung vor `/dev/shm`-`TreeTrace`-Rotation (12-Snapshot-Ring) und `OfflinePocBundle.v1` (`F13`).<br>3. Ehrliche Echtzeit-Telemetrie (`:9101`, `:9090`, `shadow_runtime_snapshot.py --logs`, `E0..E3`-Trennung, `F14`, `test_k4_f12_f14_experience_loop_evidence_retention_and_telemetry`). |

---

<a id="extracted-original-intelligence-g01-g10-m1-m12-20261118"></a>
### 31.15.9 Vollständige Quellenextraktion aus den geretteten Jetson-Backups (`01..21` MDs + `19` originale Jetson-Rust-Module) & allen `10` Movy-Crates / `35` Shadow-Crates (`G01–G10`, `M1–M12`, 6-Schichten-Memory & `180x`-Kùzu-Arrow-Bridge)

Auswertung durch **`Arch-Extractor-1`** ([7f2d512d-c222-4a9b-bed9-cedac81d86e6](conversation://7f2d512d-c222-4a9b-bed9-cedac81d86e6)) und **`Movy-Crates-Extractor-2`** ([6ed2fe9d-5b7f-4c96-a07b-6b402d9b0ceb](conversation://6ed2fe9d-5b7f-4c96-a07b-6b402d9b0ceb)) auf Basis der lokal gesicherten Jetson-Kopien (`artifacts/ref-run-2026-11-18/jetson_ro_backup/readable_backup/01, 03, 06, 08, 10, 11, 12, 14, 21`, `jetson_ro_backup/rust_controller_src/*.rs`, `jetson_ro_backup/edge_memory/*.py`) sowie des aktuellen Checkouts:

#### 1. Warum `Tripel` (`Triple` = 3-Defekt-Ursachenkette `Producer -> Propagator -> Monetizer`) kein festes 3-Protokoll-`Triplet`-Worker-Ziel war
- In `03` §§4–5, `06` §G.1/§H.1, `10` §3.2, `12` §3 und in den originalen Jetson-Dateien (`jetson_ro_backup/rust_controller_src/search_planner.rs`, `edge_memory/kuzu_cpg_engine.py`, `sync_unified_multi_graph.py`) existieren die Namen `triplet1` und `triplet2` **überhaupt nicht**.
- Ein **Defekt-Tripel (`DefectTriple3D`)** bezeichnet in der Originalarchitektur eine geordnete **3-Defektklassen-Kombination** aus den $N = 30$ kanonischen Move-Defektklassen ($A_1 \dots F_5$, $\binom{30}{3} = 4.060$):
  1. **`Producer` ($N_{\text{prod}} = 9$, z. B. `A1` Q64.64 Shift-Overflow, `E1` Pyth-Oracle-Lag, `D1` ungebundenes Hot-Potato-Receipt, `D5` Post-Upgrade-Schema-Desync):** Erzeugt die initiale Zustands-/Preis-/Typ-Diskrepanz.
  2. **`Propagator` ($N_{\text{prop}} = 8$, z. B. `B1` Share-to-Asset-Rate-Drift, `B3` Debt-Index-Desync, `D2` fehlender Package-Version-Guard, `E2` Pyth-Confidence-Widening):** Verstärkt oder überträgt die Diskrepanz auf geteilten Accounting-State.
  3. **`Monetizer` ($N_{\text{mon}} = 7$, z. B. `F1` Flash-Loan-Amplifikation, `F2` Liquidation-Dust-Bypass, `A4` Micro-Drain-Rounding, `F3` Cross-Protocol-PTB):** Extrahiert ökonomischen Wert oder sperrt Protokoll-Liquidität.
- Der deterministische 3-Tier-Kùzu-Filter reduziert $\binom{30}{3} = 4.060 \to 796$ (`96` Tier-1 Same-Channel-Tripel für **Einzelprotokolle**, `300` Tier-2 `Producer -> Propagator -> Monetizer` CPG-Datenfluss-Tripel für **Einzel- oder Mehrprotokolle**, `400` Tier-3 Cross-Protocol-Tripel nur bei echten Kùzu/Neo4j-Kopplungskanten `PRICED_BY`/`COUPLED_POOL`/`ACQUIRES_MUT`/`UPGRADES_TO`).
- **Bereinigung in `K1–K3`:** Die späteren Sonderzweige `wt.contains("triplet1")` / `wt.contains("triplet2")` in `vm_execution_bridge.rs:506-510, 2087-2115, 3358-3360` und `main.rs:3786-3790` werden so entkoppelt, dass jedes Einzelziel und jede Property ohne erzwungene 3-Protokoll-Kampagne direkt aus Domänenwissen + Kùzu/Neo4j-Graph + UCB1 gesteuert wird.

#### 2. Die 12 Mathematischen Steuerungsmodelle (`M1–M12`), 4 Guard-Inversion-Laws & Zweistufiger UCB1-Bandit (Original `30.10.` vs. Aktuell)
1. **Zweistufige UCB1-Steuerung (`03` §5.3 + `06` §D.3 + `14` §3.4):**
   - **Ebene 1 (Missions-/Strategie-Bandit in Kùzu & Sophia III):** Alle `485` `MultiDefectComboNode`s in `kuzu_db` und `asi_arch_memory.db` (`multi_defect_combinations`) führen eigene `ucb1_bandit_score`- und `bounty_quality_score`-Werte (`generate_self_sorting_cypher_feedback_query()` in `kuzu_cpg_engine.py:1790`), ergänzt durch die 5 Strategie-Archetypen in `cognee_ecl_feedback.py:219`.
   - **Ebene 2 (Kontextueller ToolArm-Bandit in `rust_controller/src/scheduler.rs`):** Wählt über die 9 orthogonalen Zero-Belobog-Werkzeuge (`MovyFuzzer`, `MovyConcolic`, `SuiMoveProver`, `CertoraCvlm`, `Z3Cvc5Smt`, `RevelaDecompile`, `MoveScanner`, `SkryDatalog`, `Knowdit`) nach:
     $$a_t = \arg\max_{a \in \mathcal{A}} \left( \frac{R_a(\gamma)}{N_a(\gamma)} + c\sqrt{\frac{\ln N(\gamma)}{N_a(\gamma)}} + \text{Prior}_{\text{CPG}}(a, \text{ctx}) + \text{Penalty}_{\text{Cognee}}(a) \right)$$
     mit $c = \sqrt{2}$, **15% Explorationsreserve** (`exploration_reserve_ratio = 0.15`, über `TrackedSelection`/`PendingSelections` dem tatsächlich gestarteten Lauf zugeordnet), Diskontierung $\gamma = 0.98$, **Cognee-Penalty-Clamp `[-0.40, -0.15]` mit Decay $0.95$** (verhindert das permanente `-18.0`-Arm-Verhungern aus der `30.10.`-Jetson-Fassung), **Anti-Loop `CircuitBreaker`** (`drift_epsilon = 1e-5`, Trip nach 3 stagnierenden Schritten, Reset nur beim Zielwechsel unter Erhalt des gelernten Werkzeuggedächtnisses) und **Hydration aus `asi_arch_memory.db` + `cognee_feedback.json`** (`hydrate_from_persisted_feedback`, `sync_penalties_from_cognee_json`).
2. **Vollständige Modellkette `M1–M12` & `P1–P8`:**
   - **`M1`** PTB-Transition ($K_{\max}=1024$), **`M2`** `FiveWindowAccumulator` ($W_1\dots W_5$, 10 Micro-Drain-Metriken mit exaktem `SignedU256` `[u64; 4]` & `Q64.64` in `accumulation_engine.rs`), **`M3`** $4.060 \to 796$ & $373.740$ Raum, **`M4`** Discounted Contextual UCB1, **`M5`** 5D/10D `MapElitesArchive` (`scheduler_mmode.rs`), **`M6`** Bayesian 2-Witness Gate B ($p_0=0.15 \implies 93.4615\% \ge 93.46\%$), **`M7`** 9-State Absorbing Markov Chain $S_0 \dots S_8$ mit $7\times 7$ Gauss-Jordan-Inversion $N=(I-Q)^{-1}$ ($\mathbb{E}[T_{S_0}]=3.529$, $P(S_8\mid S_0)=7.433\%$), **`M8`** `AntiLoopCircuitBreaker`, **`M9`** 8-Rule $\Phi_{\text{filter}}$ (inkl. Rule 5 disjunkte Solverfamilien & Rule 8 Linear-Type/Linter-Guard gegen `balance::join`), **`M10`** Multi-Tier-Failover (`BigQueryPrimary <-> Neo4jFailover <-> KuzuEmbedded`), **`M11`** Poisson-Upgrade-Modell, **`M12`** 4 Guard-Inversion-Laws (`Coin-Split`, `Clock-Sync`, `Slippage-Relaxation`, `Dominator-Tree-Inversion`) + Arithmetikmodelle `P1..P8`.

#### 3. Die 6 Gedächtnis- & Graph-Schichten (Jetson + PC + VM + Cloud) & der gefundene `180x`-Kùzu-Arrow-Methodenbug (`storage_router.rs:482`)
1. **Bestands- & Rollenzuordnung:**
   - **VM `kuzu_db` (`100,7 MB`, 35 Tabellen) & `kuzu_l2_db` (`120,0 MB`):** Halten den vollen L2-Code-Property- und Dual-Graphen (`2.729` `FunctionNode`, `1.223` `MovyFunctionNode`, `3.257` `CALLS`, `1.691` `WRITES_SHARED`, `596` `CHECKS_SENDER`, `434` `READS_FEED`, `796` `MissionTripletNode`, `485` `MultiDefectComboNode`, `174` `DualGraphNode`, `94` `DomainPatternNode`). Die rund `270 MB` der Jetson-`kuzu_db` resultieren aus Kùzus reservierten Column-Pages/Buffer-Strukturen bei dort `6` lokalen Edge-`DualGraphNode`-Einträgen (`JOB-TRUE-001..003`).
   - **Sophia III SQLite (`asi_arch_memory.db`):** Hält auf Jetson (`385 KB`) und VM (`111,9 MB`) `sophia_episodes`, `multi_defect_combinations` (`485`), `domain_patterns` (`68`/`94`), `propertyspec_templates` (`20`), `calibration_pairs` (`16`), `cognee_fp_penalties` (`13`), `graph_nodes` (`160`/`109.454`), `graph_edges` (`92`) und `verified_findings_v4`.
   - **Graphnosis (`graphnosis.gai`, 7 `AssertionStatus`-Stufen inkl. `trigger_upgrade_cascade` $\to$ `STALE`), PUMA (`move_rules.metta`, 3 symbolische Move-2024-Regeln `HotPotatoLinearity`, `AbilityInvariance`, `MultiLlmContextHygiene`), Cognee 4D ECL (`cognee_feedback.json`, 4 Fehlerklassen & Harness-Repair-Regeln) und Neo4j L3 (`:7687`, `17.601` Nodes / `22.337` Rels).**
2. **Kritischer Bug in der `180x` Kùzu-CSR $\to$ Apache Arrow Zero-Copy Bridge (`rust_controller/src/storage_router.rs:482`):**
   - `KuzuCpgEngine` (`edge_memory/kuzu_cpg_engine.py:1758-1863`) implementiert den Zero-Copy-Export (`QueryResult.get_as_arrow()`, `get_as_df()`, `get_as_networkx()`) in der Methode **`engine.export_query_in_4_formats(cypher_query)`** (und CLI `--export-4-formats`).
   - `StorageRouter::export_kuzu_4_formats` (`rust_controller/src/storage_router.rs:482`) rief jedoch `engine.export_subgraph(...)` auf — eine Methode, die in `KuzuCpgEngine` nicht existiert (`AttributeError`)! Wird in **`K1/K2`** direkt auf `engine.export_query_in_4_formats(...)` korrigiert.

#### 4. Die 10 Code-Lücken `G01–G10` zwischen `rust_controller`, den 10 Movy-Crates (`601+` Symbole, 10 CLI-Subcommands) und den orthogonalen Frameworks
| Gap-ID | Paket | Gefundene Unterbrechung im aktuellen Code (`file:line`) | Konkrete Behebung in `K1–K4` |
| :--- | :--- | :--- | :--- |
| **`G01`** | **`K1`** (`F04`) | `main.rs:1647-1657, 3933-3936` ruft `movy analysis call-graph` und `type-graph` mit `-o /dev/shm/movy_{call,type}_graph_<target>.json` auf, obwohl beide Befehle (`crates/movy/src/analysis/{call_graph,type_graph}.rs:24`) **Graphviz-DOT** schreiben, und liest die Dateien nie ein — während `movy sui fuzz` bereits echtes JSON `MoveTypeGraph` nach `<out_dir>/movy_internal_graph.json` (`fuzz.rs:226-227`) schreibt. | `<out_dir>/movy_internal_graph.json` + SQLite `export-repo-info` direkt in `storage_router` / Kùzu CPG einlesen und DOT-Ausgaben korrekt mit `.dot`-Endung erzeugen. |
| **`G02`** | **`K1`** (`F04`) | `movy-static-analysis/src/sui/mod.rs:24-43` besitzt **8** Bytecode-Detektoren (`bool_judgement`, `infinite_loop`, `precision_loss`, `type_conversion`, `unchecked_return`, `unused_const`, `unused_private_fun`, `unused_struct`) und schreibt mit `-o <path>` ein JSON-Array von `OracleFinding` (`static_analysis.rs:95-100`). `VmExecutionBridge::run_movy_static_analysis` (`vm_execution_bridge.rs:3046`) übergab kein `-o`, und `framework_adapters.rs:779` kannte nur 5 Detektoren. | Alle 8 Detektoren in `MovyStaticDetector` aufnehmen, `-o /dev/shm/shadow_ipc/static_analysis_<target>.json` übergeben, JSON parsen und in Kùzu CPG / `SearchPlanner` einspeisen. |
| **`G03`** | **`K1/K2`** (`F02/F03/F05`) | `Revela` (`vm_execution_bridge.rs:2546`), `Tree-sitter` (`2978`), `MoveScanner` (`2590`), `Skry` (`2772`) und `Knowdit` (`2212`) liefern Einzelergebnisse in `ArmTelemetry`, aber `Tree-sitter`-Guard-Literale und `MoveScanner`-Fundstellen fließen noch nicht zusammen mit `Knowdit`-Funktions-IDs in `movy_control_<target>.json`. | Ergebnisse aus `Revela -> Tree-sitter -> MoveScanner -> Skry -> Knowdit` direkt in `write_movy_ipc_control_with_graph_weights` (`privilege_functions` + `magic_numbers`) zusammenführen. |
| **`G04`** | **`K2/K3`** (`F06/F08`) | Schema-Abweichung in `movy_control_<target>.json`: `rust_controller` schreibt `elite_bonus`, `priority_functions`, `disabled_mutators`, während `SuiFuzzExecutor::apply_cognition_control_json` (`crates/movy-fuzz/src/executor.rs:150-241`) nur `function_scores`, `privilege_functions`, `ucb1_score`, `cognee_penalty` und `magic_numbers` (`witness_u64`/`u128`/`u256`/`hex`) auswertet; zudem übergab `search_space_4d.rs:660` `seed.ptb_commands` und `effective_hints` nicht vor `run_movy_fuzzer_with_context`, und `opts.extra_sources` für `movy_autonomous_oracle_code` blieb leer. | `executor.rs:150-241` um `elite_bonus`, `priority_functions`, `disabled_mutators` erweitern; in `search_space_4d.rs` und `vm_execution_bridge.rs` Mission, `ptb_commands`, `kuzu_hints` und `--extra-sources` (`movy_autonomous_oracle_code`) vor Fuzzer-Start binden. |
| **`G05`** | **`K3/K4`** (`F09/F13`) | `movy-fuzz` schreibt bei jedem neuen Crash und periodisch kompakte Call-Trees (`TreeTraceSnapshot` mit `error_trace`, `failure_views_compact`, `sequence`) in den 12-Snapshot-Ring `/dev/shm/shadow_ipc/tree_traces/<target>_<cycle>.tree.json` (`sui_fuzz.rs:75-176, 675-741`), aber `rust_controller` liest und archiviert diesen Ring bisher nicht vor Rotation. | `/dev/shm/shadow_ipc/tree_traces/<target>_*.tree.json` in `vm_execution_bridge.rs` / `main.rs` einlesen, für Z3/cvc5 & PARALLAX nutzen und Crash-Traces persistent archivieren (`F13`). |
| **`G06`** | **`K2/K3`** (`F07/F10`) | `ToolArm::Z3Cvc5Smt` (`main.rs:1388-1393`) übergibt eine rohe `.bcs`-Datei (`&gen_seed.bcs_path`) an `movy sui replay-seed -s`, obwohl `crates/movy/src/sui/replay.rs:82` `read_value::<MoveFuzzInput>(&self.seed)` (`serde_json::from_reader` JSON) aufruft. | SMT-Gegenbeispiele als valides `MoveFuzzInput`-JSON serialisieren (bzw. `.bcs` in `replay_smt_seed_with_movy_full` in ein `MoveFuzzInput`-JSON-Seed konvertieren) und in die Worker-`queue/` / `movy_control_<target>.json` einspeisen. |
| **`G07`** | **`K3`** (`F09/F10`) | Wenn `fuzz_meta.json > 50 MB` ist, fiel `resolve_concolic_invocation_for_target` (`vm_execution_bridge.rs:3363-3459`) auf `movy sui fuzz-one` zurück (wodurch der Seed verloren ging), obwohl `replay.rs:86-139` einen schnellen `--meta`-losen Modus (`movy sui replay-seed -s <seed> -e <env.bin> --checkpoint ... --trace`) besitzt. | Bei `fuzz_meta.json > max_meta_bytes` in `resolve_concolic_invocation_for_target` `movy sui replay-seed` **ohne** `-m/--meta` mit `-s`, `-e`, `--checkpoint`, `--epoch`, `--epoch-ms`, `--trace` aufrufen. |
| **`G08`** | **`K2/K3`** (`F06/F09`) | `movy sui test` (`crates/movy/src/sui/test.rs:48-55`, `env.rs:83`) unterstützt `--extra-sources <generated_test.move>` und `--machine-output <report.json> --machine-output-full-trace` (v3 `TestRunReport` JSON), wurde in `run_movy_sui_test` (`vm_execution_bridge.rs:2196`) aber ohne diese Flags aufgerufen. | `run_movy_sui_test` um optionale `--extra-sources` und `--machine-output` / `--machine-output-full-trace` erweitern und `TestRunReport` v3 JSON auswerten. |
| **`G09`** | **`K3`** (`F08/F10`) | (1) `FlashWrapper::from_venue` (`flash.rs:76`) unterstützt `"suilend"`, aber `MOVY_FLASH_WRAPPER_VENUES` (`vm_execution_bridge.rs:199`) enthielt nur 5 Venues ohne `"suilend"`. (2) `SuiArgs::run` (`crates/movy/src/sui/mod.rs:43-62`) und `exec.rs:195-200, 349` setzen Byte-/Storage-Gaskosten auf `0` und `gas_budget = 10^16` MIST, während `ProceedsOracle` (`proceeds.rs:101-103`) `GasCoin` bei `Success` überspringt. | `"suilend"` in `MOVY_FLASH_WRAPPER_VENUES` ergänzen; jede `ProceedsOracle`-/`delta_mist > 0`-Meldung zwingend über PARALLAX mit realem Mainnet-Gasbudget (`<= 50_000_000_000` MIST) und Netto-Gas-Abzug gegenprüfen. |
| **`G10`** | **`K3/K4`** (`F09/F10/F11`) | (1) `movy sui trace-tx` (`trace.rs:17-66`) und `movy sui build-deploy` (`deploy.rs:24-103`) fehlten in `MovySubcommand` (`vm_execution_bridge.rs:137-146`). (2) `ParallaxCheckpointDriver::build_candidate_ptb_bcs` (`parallax_fork.rs:647-679`) baute bei `candidate_ptb_bcs == None` eine leere No-Op-PTB (`inputs: [], commands: []`). | `TraceTx` und `BuildDeploy` (lokal/offline) in `MovySubcommand` aufnehmen; `extract_movy_crash_ptb_bcs` aus `crashes/*.json` und `/dev/shm/shadow_ipc/tree_traces/*.tree.json` mit realen `MoveSequence`-Commands an `replay_checkpoints_with_candidate_ptb` binden. |

---

<a id="v14-plan-review-and-recovery-integration-20261119"></a>
### 31.16 V14-Planprüfung, Quellenwiederherstellung und geordnete Fortsetzung (`2026-11-19`)

**Quellenübergreifender Architektur-/Gap-Anker (V13 + Desktop/Git-Historie + Speicher/Cloud + Governance):** [`docs/reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json`](docs/reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json). Dieser Report erweitert die Grundlage über V14/Master hinaus, unterscheidet aktuelle Beobachtung, datierten Report, Git-Historie und Research-Vorschlag und ändert weder Dispatch noch Acceptance. Die folgenden Phasen sind daraus abgeleitet und bleiben separat zu claimen.

Dieser Abschnitt bewertet den Nutzerentwurf `v14_full_intelligence_and_governance_plan.md` gegen den vorhandenen V13-Vertrag, den aktuellen Worktree, die VM-Beobachtung und die lokalen Archivquellen. Er ist **Planung und Prüfauftrag, kein Deployment-, Cloud-Migrations-, DB-Mutations- oder Löschauftrag**. V13 und bereits bestandene Pakete werden nicht neu gestartet. Arbeitsbasis bleibt der explizite Desktop-Checkout, aktueller HEAD und die konkreten Claims; jeder Paketabschluss verlangt einen nachweisbaren Caller → Input → Verarbeitung → Output → Writer → Readback → Folgeentscheidung-Pfad.

#### 31.16.1 Quellrangfolge und Korrekturen zum eingereichten V14-Entwurf

1. **Aktueller Vertrag und messbare Implementierung stehen über Erzählungen:** zuerst aktuelle `docs/coordination.json#/current_execution`, `docs/progress.json`, `docs/00-EDITOR-HANDOFF.md`, `config/system-contracts.json`, dann der zugehörige Commit/Worktree-Diff und datierte Test-/Runtime-Artefakte. Git-Historie, `Shadow1_FULL_BACKUP_20261030_PRE_REVERT`, `_SHADOW_VAULT_ARCHIVE_20261107`, `FATMA_BACKUP_20261114`, `shadow_scp_ro`, `shadowworktree`, `shadow`, `haki-sui-shadow`, `ARCHITWEKTURIDEEN/`, `ArCHitektur DIAGrAMME/`, `Die entscheidende Trennung - Zwei Welten.md`, `wichTIg chaTS.md`, `docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md` und `docs/gemini forschung alle architkturne wichtig.md` sind getrennte historische Inputs. Ein Backup oder Dokument ist keine aktuelle Implementierung.
2. **UCB/Telemetry zuerst als klar begrenzter Defekt, nicht als Sammel-Cutover:** Live-Prüfung 19.11.2026 maß 281 SQLite-History-Zeilen mit 0 positiven Rewards, während die getrennte Event-Datei Counterexample-/Verified-Events enthält. Aktuelle beobachtete `eval.jsonl`-Zeilen haben `coverage_hits=0` und enthalten nicht `code_fb_edges_hit/total`; der Parser liest diese Felder nicht, und `paths_explored` wird aus kumulativen Executions abgeleitet. V14 behauptet dagegen, Movy exportiere diese Edge-Felder live. Diese Diskrepanz muss anhand Produzentcode, realem JSON und Revision geklärt werden, bevor ein Feld oder Reward implementiert wird.
3. **Kein vorab festgelegter Reward für beliebige Gegenbeispiele:** technisch nützliche Falsifikation, grounded Hypothesenwiderlegung, Finding-Akzeptanz und wirtschaftliche E3-Klassifikation bleiben getrennt. Ein Reward darf nur aus einer versionierten, getesteten `BanditOutcomeDecision` stammen und muss idempotent derselben Mission, Zielrevision, Toolfamilie und Provenienz zugeordnet sein. `NotApplicable`, Mock/Kalibrierung, ungrounded, ToolError/Timeout/Unavailable, ungültige Coverage, Duplikate und stagnierende Wiederholungen bleiben 0.0 und erhöhen keine Pulls.
4. **Keine Anti-Bloat-Löschung anhand einer Zielzahl:** Git-Historie bestätigt 16 Root-Crates bereits unter `19b9e17`; dies beweist weder „12“ noch die Behauptung, alle Crates seien ungenutzt. Im aktuellen dirty `rust_controller/src/lib.rs` sind 25 normale `pub mod`-Deklarationen plus ein generiertes Modul und `_bound_crates` sichtbar; seine eigene Konstante 28 zählt gebundene lokale Crates, nicht Controller-Module. Das Linken/`pub use ... as _` beweist keinen tatsächlich erreichten Runtime-Caller. Der gegenwärtige `lib.rs`/`bandit_policy.rs`-Änderungsstand ist dirty/untracked und darf nicht als HEAD- oder Live-Fakt behauptet werden. Vor Konsolidierung pro Fähigkeit Diff, API, reale Call-Sites, Testabdeckung und Runtime-Wirkung erfassen. Keine Datei entfernen, nur um „22 Module“ zu erreichen.
5. **Planwerte und Schichtmodelle sind nicht austauschbar:** `4.096`, `4.060`, `373.520/373.740`, `737.280` und `796` bezeichnen unterschiedliche Populationen; konkrete Memberships, Überschneidungen, Implementierung und gemessene Nutzung bleiben revisionsgebunden zu prüfen. `docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md` und `docs/69_CONSOLIDATED_FRAMEWORK_GRAPH_AND_STORAGE_REGISTRY.md` benennen zehn System-Schichten **L0 bis L9**; `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` verwendet dasselbe Schema. Der aktuelle Plan beschreibt daneben acht System-Leitungen **L1 bis L8** (§7.4), sechs fachliche Karten und vier Jetson-Gedächtnisschichten. Das sind getrennte Achsen-/Versionsmodelle: nicht zu L0–L8/L0–L9 umbenennen oder zusammenziehen. `W1..W10` sind zehn strukturelle Graph-Prädikatpfade (nicht Worker-IDs); `docs/69` beschreibt die W1–W5 Pool-/W6–W10 Wallet-Teilung. Worker-Labels `triplet1`/`triplet2` samt alten Verzeichnis-/Crashzahlen sind historische Instanz-/Kampagnennamen, keine Architekturrollen oder Sollzahl. Ziel: Modul-, Worker- und Missions-ID getrennt halten: `(module/package digest, protocol, mission/Triple ID, worker_instance_id, run_id)`, Provenienz auf jede Ausgabe propagieren und unaufgelöste IDs fail-closed markieren. Die alten 20–100 Offline-Prozess- bzw. VM-Angaben sind kein aktueller Betrieb und keine Deploymentfreigabe. Keine feste Triple-/Triplet-/Drei-Protokoll-Worker-Pflicht oder serielle Frameworkkette; Single-Target und adaptive Kombinationen bleiben erstklassig.

#### 31.16.5 Downloads-/Vault-Quellenabgleich: Taxonomie, Bayes, UCB, Kognition und Zeit/Economics

**Recherchierter Bestand (read-only, Stand dieser Prüfung):** In `C:\Users\User\Downloads` liegen bereits extrahierte Markdown-Quellen `00-MASTER-ARCHITECTURE-PLAN.md`, `01_GIT_FORENSIK_RAM_FORK_UND_GESAMTARCHITEKTUR.md`, `02_APIS_BINARIES_UND_VERTEX_BIGQUERY_MATH_OPTIMIERUNG.md`, `04_VERGLEICH_PARALLEL_CHAT_DOC61_67_UND_50GB_BELOBOG_GOLD_FORK.md`, `09_CROSS_PACKAGE_AND_MULTI_TIER_EXECUTION_MASTER_GUIDE.md`, `69_CONSOLIDATED_FRAMEWORK_GRAPH_AND_STORAGE_REGISTRY.md`, `69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md`, `70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`, `v14_full_intelligence_and_governance_plan.md`, die 1.158.936-Byte-Forschungsdatei `Optimierte Move-Verifikations- & Cloud-Pipeline.md` und weitere Zustands-/Planungsnotizen. Zwei PDFs sind vorhanden: `audit-bericht-frameowrk-funtkone.pdf` (31 Seiten, 7.496.026 Bytes; `/Title=70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT`) und `SHADOW_COMBINATION_MASTER_REPORT.pdf` (2 Seiten, 191.167 Bytes). `pypdf` extrahiert Text aus dem zweiten PDF, aber aus **keiner** der 31 Seiten des neuen Audit-PDFs (0 Textzeichen je Seite; bildbasiert). OCR-Binary wurde nicht gefunden; dessen Inhalt ist daher nur über die vorhandene Markdown-Kopie erschlossen, nicht aus dem PDF bestätigt. Die PDF-Dateien und Downloads-Quellen wurden nicht verändert. Die Sui/Move-Teile der angefragten `01..15`, `62/63/69/70`-Quellen wurden gezielt durchsucht; das breite `Optimierte ... Pipeline.md` enthält außerdem eingebettete Base64-Bilder und wurde nicht blind vollständig importiert.

**Befundkarte (Quelle → Claim → Konflikt/Abnahme → nötige Korrektur):**

| Thema | Quellenbeleg | Befund / nächste konkrete Korrektur |
|---|---|---|
| **A–F-Taxonomie** | `docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md:171–218` und eingefügter `SHADOW-TAXONOMY-REVIEW`; `docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md:77–115`; Downloads `v14_full_intelligence_and_governance_plan.md:100–109`. | Die eingefügte Warnung in `docs/03` sagt ausdrücklich: 30 Klassen, Diagramm zeigt 24; die Klassentabelle zählt **13 Producer / 10 Propagator / 7 Monetizer**, Diagramm und spätere Texte nennen **9/8/7**. Im selben Dokument sind 6 Klassen „ergänzende Touch-Kanal-Klassen“. **13+10+7=30** in der Tabelle, aber **9+8+7=24** im Makro-Rollendiagramm; das sind nicht ohne Mapping dieselben Kategorien. Nicht den Grafenwert still als die Rollen aller 30 Klassen ausgeben. Nächster Fix vor Code: kanonisches versioniertes Mapping pro Defekt-ID mit `role_primary`, optional `role_secondary`, 6 Touch-Kanälen, Quelle/Version und separatem `macro_family_id`; sechs nicht enthaltene Klassen als unklassifiziert/ergänzend offen ausweisen, bis Owner sie entscheidet. Tests: exakt 30 eindeutige IDs A1–F5; getrennte Summen/Kardinalitäten; keine stillen Doppelzählungen; erwartete Beispielketten positiv und unmögliche Rolle/State-Kanten negativ. |
| **Triple / Triplet / Worker-Modul** | `implementation_plan.md:31.15.9` (`Triple` als Kausalkette, keine 3-Protokoll-Pflicht), `docs/03 §5`, `docs/06`, `docs/10`, Downloads `docs/69_MOVY...:49` sowie `docs/70...:190–196`. | `triplet1_cetus_navi_deepbook` / `triplet2_scallop_suilend_xoracle` erscheinen als **historische Lauf-/Verzeichnis-/Workerlabels**; sie sind keine wissenschaftliche Taxonomie und keine gleichförmige Modulinstanz. Archive berichten für diese Labels unterschiedliche Crashzahlen/Prozesszuordnungen und Zeitpunkte; aktuelle Live-Instanzen sind davon getrennt. Behalte Archivnamen als Aliase/Provenienz, mappe sie explizit auf package targets und `worker_instance_id`; erzeuge keine zufällige Protokoll-Ableitung aus dem Wort `triplet`. Record-Key: `(module/package_digest, protocol_id, mission/triple_id, worker_instance_id, run_id, checkpoint, config_hash)`. Modul-IDs, mission IDs, target aliases, supervisor template und konkrete OS-Prozesse sind getrennte Namensräume; fehlender Join = `unknown`, nicht Fallback auf `cetus_clmm`/anderes Target. |
| **4.096 / 4.060 / 373.520 / 373.740 / 737.280 / 796** | `docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md:105–140`; `docs/12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md:238–322`; Download `v14...:103–112`; Download `70_VM...:37,114–116`. | Modelle kollidieren: `docs/06` nennt `4.096` **`2^12` orthogonale 4D-Basiszustände**; andere Quellen schreiben `16^3` geordnete Makro-Rollentripel (und V14 nennt dazu `16` Makroklassen); alte `Optimierte...`-Quelle behauptet separat 16 Defektfamilien und später 30 Feinklassen. `4.060=C(30,3)` ist der ungeordnete 3er-Fehlklassenraum; `373.740=12.458×30` aktuelle Modellpopulation, während `4.060×92=373.520` eine andere, aufgerundete/andere Featurepopulation ist; `737.280=4.096×180`; `796=96+300+400` historisches Missionsinventar. **4.096 ist also bislang nicht eindeutig semantisch festgelegt** (4D basis vs geordnete Triple-Rollen), und `16` Makroklassen brauchen ein nachvollziehbares Mapping auf die `A1..F5`-Klassen. Bewahre beide Hypothesen als getrennte `model_id`-Definitionen, bis Produktowner und Code-Caller sie entscheiden; schreibe keine davon als universelle Wahrheit. Jede Zahl braucht `universe_id`, Einheit, Faktorbelegung, sortierte IDs, Ausschluss-/Duplikatregeln und Generatorrevision. Recompute `C(30,3)=4060`, `96+300+400=796`, `12458×30=373740`, `4060×92=373520`, `4096×180=737280`; materialisierte Zeilen mit unique membership/join nachrechnen, nicht nur Summen vergleichen. |
| **Bayes / Dual-Graph / Zweitzeuge** | Download `02_APIS_BINARIES_UND_VERTEX_BIGQUERY_MATH_OPTIMIERUNG.md:393–410`; `docs/70_ALL_VERIFIED_DEFI_ZERO_DAYS_AND_CRASHES_PHD_COMPENDIUM.md:58–65`; offizieller Bayes-/Testabhängigkeitsbefund [Dendukuri & Joseph, Biometrics](https://pubmed.ncbi.nlm.nih.gov/11252592). | Download setzt `P(D)=0.05`, `P(T_i|D)=0.92`, `P(T_i|¬D)=0.02`, bedingt unabhängige Tests an; diese Zahlen ergeben nach der dortigen Formel **99,1101 %**, nicht 93,46 %. Ein `93,46 %`-Gate taucht in weiteren Texten mit anderen `p0`-Werten auf. Zwei Tests können korrelieren, wenn sie dieselbe Formel/Graphfacts oder denselben Trace nutzen; Resultate derselben Solverfamilie sind nicht automatisch unabhängige Zeugen. Ein Graph-Pfad plus ein SMT-Modell ist nicht automatisch zwei unabhängige Beobachtungen. Nächster Fix: Probability-/Gate-Version `GateBModel.vN` mit benannten Events, prior population/labelled prevalence, per-family sensitivity/false-positive likelihood, conditional-dependence model, held-out calibration set, posterior interval + decision threshold. Am Anfang `P(T1,T2|D)` und `P(T1,T2|¬D)` messen/kalibrieren; bei unbekannter Abhängigkeit Modellvergleich/konservative Bounds, nicht Produkt der Einzelwahrscheinlichkeiten. E2 technische Reproduktion bleibt getrennt von E3 monetärem Impact. |
| **Zwei Steuerungsebenen UCB** | `implementation_plan.md:31.15.9.2`, `docs/03 §5.3`, `docs/14 §3.4`, Download V14 `:65–90`. | Im Archiv stehen ein Missions-/Strategie-Bandit (Combo/Domain/Memory priors) und ein Tool-Arm-Bandit (Movy, Prover, SMT, Scanner etc.) nebeneinander; daneben Python-Strategiearme und Rust-Toolarme mit unterschiedlichen Kontexten/Decay. Sie dürfen nicht in eine flache Arm-Liste mit gemischtem Reward kollabieren. Fehlende eindeutige Zuordnung: welches Outcome trainiert welche Ebene, wie wird eine Auswahl gebunden, und wie verhindert man, dass dieselbe Episode zweimal beide Ebenen belohnt. Contract: `mission_decision_id -> mission_arm_selection -> tool_decision_id -> tool_arm_selection -> execution_result`; Tool-Reward zuerst verifizieren, Mission-Reward nur aus aggregierter, deduplizierter Episode mit unabhängiger Evidenz; exploration, timeout/unavailable und penalties bleiben getrennte Komponenten. Tests: jede Auswahl ist getrackt, unmatched result abgelehnt, idempotente Zustellung, restart/readback beider Zustände, gleiche Budgetablations.
| **Dual-Graph / Wissen / Cognitive** | `docs/00-MASTER-ARCHITECTURE-PLAN.md:197–205, 323–385, 3343–3359, 3629–3632`; `docs/04_STORAGE_DATABASES_AND_5_MEMORY_LAYERS.md`; Downloads `wichTIg-chaTS.md:49–62`; PDF-Index `00_HAUPTVERZEICHNIS...:99–101`. | Ein einzelner „hyperdimensionaler Graph“ darf keine Karten-/Store-/Memory-Begriffe vermischen. Archive unterscheiden 4 semantische Karten (`Program`, `State`, `Economic`, `Causal`), 6 Kartografieschichten, 8 Graph-Kantenmodelle, 10 Pfad-Prädikate W1–W10, 5 Wissensstores, 4 Memory-Schichten und L0–L9 Systemablauf. Umsetzung als typisiertes, versioniertes Projection-/ID-System mit Quellrevision, package/checkpoint provenance, `valid_from/to`, confidence basis, status (`candidate/grounded/replayed/confirmed/stale`) und Reader-/Writerrollen. Ein echtes Hyperedge nur für belegte `Producer–Propagator–Monetizer`- oder multi-protocol linkage; keine Semantik aus ähnlich klingenden Namen ableiten. GNN/embeddings/MeTTa bleiben optionale Ranker/Recall, nicht Evidence Gates.
| **Markov, Economics, Zeitreihen** | `docs/06:45–143`; `docs/12:65–78,327+`; V14 Downloads `:113–127`; NIST Change-point material (old/source-scoped, not a project claim) [NIST presentation](https://www.nist.gov/system/files/documents/2016/12/05/statistical_methods_for_change_detection_over_time_in_digital_forensics_data.pdf). | Die Quellen modellieren einen 9-State absorbing FSM (`S0..S8`), davon 7 transient + 2 absorbing, separat von 5 Zeitfenstern und 10 U256-Akkumulatoren. `M1..M8`, `P1..P8`, `W1..W10`, Leontief, Bayesian gate, Poisson payout and UCB decay are different model families. Alte Modellraten (`P(E1)=4.2%`, E2..E7 transitions, 1.73% bounty, 88.12% monthly, costs `$895`) beruhen auf historischen angenommenen inputs, nicht einem aktuellen backtest. Vor Einsatz: raw event series with target/run IDs; define aggregation window and missing-data policy; gas/fees/currency/checkpoint/epoch units; fixed-width overflow; compare cumulative vs per-event; change-point/survival/state-transition validation on held-out chronological splits. Report forecasts with calibration/error bars, not profit promises. |
| **Worker/Module audit** | Downloads `70_VM...` and `69_MOVY...`; current checkout + remote/runtime mismatches summarized above. | Need build a path inventory rather than only old labels: source caller, module/crate, package digest, mission/arm, supervisor template, process instance, IPC files, eval producer, output writer, target reader. Compare archived worker arrangements (including `triplet1/2`) to current actual process metadata and tests. Never let a module-role name silently select a fallback target or reuse another process's outputs. |

**Offizielle Forschungs-/Bug-Bounty-Quellen geprüft:** Sui security best practices say audit the exact package/dependencies and upgrade policy; validate object/capability relationships and stale/offchain oracle data: [Sui Security Best Practices](https://docs.sui.io/develop/security/best-practices). Current MystenLabs policy says submission only via the secure HackenProof dashboard, requires a runnable private/testnet PoC with an in-scope end-effect, and explicitly prohibits mainnet/public-testnet testing, DoS and high-traffic automation: [MystenLabs Sui SECURITY.md](https://github.com/MystenLabs/sui/security/policy), [Sui bounty page](https://www.sui.io/bug-bounty-program). Immunefi rules similarly prohibit live deployed mainnet/public-testnet testing and emphasize program-specific scope/report rules: [Immunefi Rules](https://immunefi.com/rules), [Common Vulnerabilities](https://immunefi.com/common-vulnerabilities-to-exclude). OWASP Smart Contract Top 10 (2025) is an awareness taxonomy, not Sui-specific verification truth: [OWASP SC Top 10](https://owasp.org/www-project-smart-contract-top-10). The Bayesian conditional-independence warning is statistical reference material, not Sui evidence. `SMT-LIB FixedSizeBitVectors` confirms fixed-width modular semantics for `(_ BitVec m)`; use `(_ BitVec 256)` for U256 and explicit signed/unsigned operations: [SMT-LIB theory](https://smt-lib.org/theories-FixedSizeBitVectors.shtml).

**Ergänzung aus den 15 aktuell übergebenen PDF-Text-Extraktionen (`doc_04`, `doc_06–10`, `doc_13–15`; Extraktionstext, nicht Ursprungs-PDF-Metadaten):**
- `doc_04` fasst die vier Graphkarten explizit als Program / State / Economic / Causal Map auf; diese vier semantischen Perspektiven sind mit den 6 Kartografieschichten, 4 Gedächtnismechanismen, 5 Wissensstores, L0–L9/L1–L8 und W1–W10-Pfadprädikaten zu verbinden, nicht gleichzusetzen. Struktur- und Execution-Graph bleiben getrennt; Hypothese, tatsächliche Ausführung und bestätigter Beweis bekommen verschiedene Status.
- `doc_07` und `doc_06` unterscheiden wiederkehrende Micro-Drains, State-Priming, Split Execution, Cross-Protocol Feedback, Upgrade Regression und Insider-like Patterns; Rohbeobachtung ist dabei Folge pro Run/Checkpoint/Version, keine addierbare Dollarzahl. Persistiere Rohbeobachtung mit Scope, Units (Mist/USD nur per dokumentiertem Wechselkurs), Fee/Gas, Objekt-/Paketversion und Snapshot-ID. Berechne auf isolierten Testreihen Fensterdeltas und gepatchte Negativkontrollen; fehlende Events/Oraclewerte bleiben `unknown`.
- `doc_08` und `doc_09` stützen das Steuerungsprinzip „Frameworks führen Suche aus; Schwarm/Modelle formulieren Hypothesen, konfigurieren Tools, triagieren Ergebnisse und übertragen Varianten“. Favorisierte Architektur: lokaler evidenzgebundener Steuerpfad zuerst; lokaler Dual-Graph/Registry-Suche, dann interne Dokument-/Memorysuche, externe Recherche erst bei erkannter Wissenslücke. Das PDF beschreibt Multiobjective/MAP-Elites, Bayesian Optimization, UCB/Thompson, Novelty Search und Causal Discovery als Optionen; das sind noch Forschungs- und Messvorschläge, keine bereits verifizierten Projektfähigkeiten.
- `doc_10` setzt wichtige Schranken: 96/300/~400 ist eine Priorisierungsheuristik, kein Naturgesetz; gemeinsame Touch-Kanäle können redundant sein und verschieden benannte Kanäle können über verborgene Zustandskanten verbunden sein. Der Graph-Filter muss deshalb gegen echte Read/Write-/State-Beziehungen und Ausführung kalibriert werden. Die PDF-Hypothese „tausende parallele Simulationen“ bzw. „Superposition“ wird nicht als aktuelles PARALLAX-Limit/Livefähigkeit übernommen. Dry-run ist ein einzelner Ausgangssnapshot; abhängige Folgeschritte benötigen einen isolierten lokalen Fork und echte PTB-/Objektbindung. Keine Mainnet-Transaktion, echten Schlüssel oder Kapital-Exposition.
- `doc_13` und `doc_15` beschreiben zudem einen multimethodischen MMODE-Stack und Decompilergrenzen: Mysten-Disassembly/Bytecode-Metadaten sind Strukturquelle, Revela ist eine Näherung, LLM-Rekonstruktion probabilistisch. Rekompilierbarkeit allein beweist keine semantische Gleichheit: Decompiled candidates müssen mit Bytecode-Digest/CFG-Gegencheck, Tests und gebundenem Originalziel versehen sein; rekonstruierter Quelltext bleibt `derived/hypothesized`.

**Agenten-/Owner-Befund:** Die alten Agentenresultate (UCB-Review und cognitive-memory audit) sind nach Durchsicht des vorhandenen sichtbaren Transkripts bereits berücksichtigt. Der zuvor beauftragte Vault-/VM-Index-Audit meldete: lokale und VM HEAD/Dirty-Stand waren verschieden; V14-Codepfade waren teilweise nur dirty; ein sampled `eval.jsonl`-Record und alte VM-Ausgaben ersetzen keine all-worker/live-Persistenzprüfung. In dieser Fortsetzung habe ich ausschließlich Quellen verglichen und Dokumentation ergänzt; der laufende Dispatch-Zeiger `C-V13-COOPERATIVE-LOOP-20261119` wurde nicht beansprucht/geändert.

6. **Cloud-, PC- und Jetson-Rollen nicht aus alten Chats aktivieren:** BigQuery, Spanner, GCS, Vertex/Foundry, Azure DevOps/Wiki, lokale Neo4j-PC-Instanz und Jetson-Backup benötigen jeweils aktuelle Ziel-/Identitäts-/Scope-Prüfung, vorhandene Autorisierung, Kosten-/Datenklassifikation, echte Reader/Writer- und Rollback-Nachweise. Veraltete Projekte `shadow-9cd16*` sowie im Archiv beschriebene API-Keys/Modelle/TPM/Agenten sind keine Credentials oder Nutzungsfreigabe. Kein Seed-/Finding-/DB-Upload allein aufgrund des Plans.
7. **Backup- und Restore-Belege getrennt halten:** der ältere V13-E0 isolierte Restore-Test und das neue `pre_v14_zero_mock_20261119`-Verzeichnis sind verschiedene Bestände. Das neu geprüfte Verzeichnis enthält Binary-Hash-Dateien, Binaries, SQLite/Kùzu-Dateien und WALs; es wurde in dieser Prüfung kein zugehöriges isoliertes Restore-Testmanifest gefunden. Eine aktive Queue im Backupbaum hatte eine aktuelle mtime. Deshalb für die neue Sicherung vor Eingriff einen Writer-/Konsistenzstatus ermitteln und Restore ausschließlich auf einer isolierten Kopie mit Hash/SQLite/Kùzu-Read-only-Prüfung belegen.

#### 31.16.2 Phasen, Owner, Inputs/Outputs, Tests und Stop-Gates

Owner bezeichnet zunächst die **für das Paket zu bestimmende Rolle**, keine bereits beanspruchte Person oder Berechtigung. Koordinator dieser Planung: SHADOW-Hauptagent. Pro Ressource ein Writer. Jeder Übergang friert Revision, Worktree-Diff und Artefakt-Hashes ein. Rollback für lokale Änderungen: eigener Patch/Commit gezielt revertieren; Runtime-Rollback nur nach separater Freigabe und nachgewiesenem konsistentem Restore. Ein Gate-Fehlschlag stoppt nur die abhängige Phase.

| Phase | Owner/Scope | Inputs → Outputs | Pflichtprüfungen/Audit | Gate und Rollback |
|---|---|---|---|---|
| **P0 — Quellen-/Worktree-Freeze** | Hauptagent; read-only Archivprüfer; kein Source-Writer | Eingabe: HEAD `47648b26eeb5336ee8271209e53be52ef4d60113`, Dirty-/Untracked-Liste, V13-Anker, V14-Entwurf, gezielte Backupmanifest-/README-/JSON-/Gemini-/Chat-/PDF-Quellen. Ausgabe: Provenienzmatrix (Quelle/Datum/Revision/Hashes/Status „Code, Plan, Historie, Messung“), Claim-Ledger, Pfadkarte und genaues Schreib-/Nichtschreibverzeichnis. | `git status`, `git diff --check`, Git-Commit-/Crate-Pfaddifferenzen; Links/Dateinamen/Manifestinventar; JSON parser; Konfliktmatrix mit aktuellen Live-Messungen. PDFs nur anhand bereits extrahierter Texte oder isolierter Text-Extraktion, kein Massenimport. | Freigabe nur bei eindeutigen Claims und isolierbarer eigener Patchfläche. Kein Checkout/Restore/Overwrite aus Backups; Gate scheitert = nur weitere read-only Bestandsaufnahme. |
| **P1 — UCB-Signalvertrag** | Bestehender Controller/Scheduler-Owner; unabhängiger Read-only-Reviewer; ein VM-Build-Owner erst nach Gate | Eingabe: committed `main.rs`, Movy-Produzent `EvaluationMetrics::append_jsonl`/`dump_json` in `external_frameworks/movy/.../sui_fuzz.rs`, live eval-Beispiele und SQLite-/Event-Schemas. Ausgabe: versionierter Metrik-/Outcome-Vertrag und minimaler isolierter Patch, ohne Refactor-Vorgabe. | Fixturetests müssen echte Producer-JSONL-Zeilen durch den aktiven Parser testen; `total>0 && hit<=total`; malformed/missing/overflow ablehnen; `code_fb_edges_hit` als kumulative Zahl und High-Water-Delta pro `(target_id, code_fingerprint)` inklusive Reset/Upgrade prüfen; höhere `executions_total` ohne Edgezuwachs darf Delta/Reward nicht ändern. Prüfe technische Status-/Exit-Kombinationen vor Reward, grounded Gegenbeispiele mit Ziel-/Mission-Provenienz und First-vs-repeat-Idempotenz über die echte 6-Feld-`SophiaMissionKey`; `NotApplicable`/Mock/Kalibrierung/Ungrounded/ToolError/Timeout/Unavailable/ungültige Coverage = 0 Reward/0 Pull. Eine gemeinsame `BanditOutcomeDecision`/Decision-ID muss nach cold restart in `exec_event`, `Ucb1BiTelemetryRow`, `strategy_bandit_history` und Sophia/Cognee-Writern gleich attribuiert sein. Der lokale untracked 4-Test-Prototyp ruft Policy mit handgebauten Structwerten auf und testet diesen Producer->Parser->SQLite-Pfad nicht. | Reviewer bestätigt Diff, Formatfixtures und Writer/Reader-Readback vor einem einzelnen geplanten VM-Build. Live-Cutover nur nach frischem Backup + isoliertem Restore, Eigentümerkoordination und expliziter Betriebsfreigabe. Bei Test/Provenienz/DB-Drift: nicht installieren; vorhandene Runtime bleibt unangetastet. |
| **P2 — Rust-/Crate-Historie und Anti-Bloat-Audit** | Rust-Architekturprüfer + unabhängiger Reviewer; kein Entfernen in dieser Phase | Eingabe: Git-Historie 22.–30.10. (`f846105`, `d3e3581`, `b7fd1a7`, `9f1d692`, `d1f38ae`, `19b9e17`, `cd0094a`), aktuelle Tree-/`mod`-/Dependency-/Call-Site-Suche. Ausgabe: Datei-zu-Crate-Matrix mit historischer Diff, aktuelle Symbolimporte, Caller, getesteter Effekt, offene Kanten. | `git diff-tree`, Cargo-Member-Graph, gezielte Call-Site-Suche, vorhandene Tests; trenne `pub use as _`, `used_in_rc`/Linking, tatsächlich erreichter Caller und gemessene Runtimewirkung. Kein Performance-Schluss aus Zeilenzahl. | Nur danach einzelne reversible Refactor-Kandidaten planen. Gate verhindert pauschales Rückfalten/Löschen oder Ziele „22 Module/12 Crates“. |
| **P3 — Daten/README/Artifact-Index & Provenienz** | Doku-/Index-Owner und Hauptagent; keine Cloud-Writer | Eingabe: echte Verzeichnislisten/`git ls-files`, aktueller README, `docs/implementation-traceability.json`, `data/knowledge`, Desktop-Backups und vorhandene Artefakte. Ausgabe: versionierte README-Projektstruktur, neue `artifacts/README.md` und `artifacts/ARTIFACT_INDEX.json` nur wenn Schema/Owner/Test festgelegt; Backup-Katalog mit Pfad, Revision/Datum, Inhaltstyp, Hash-Quelle und Restore-Status. | Paritäts-/Linktests; JSON-Schema + parse; Index nur referenzierte, committed oder explizit nicht-sensitive Nachweise; keine Geheimnisse/DBs/Großartefakte indizieren. Jede Backupkopie als eigenständige Quelle, nicht automatisch „latest“. | Keine bestehende dirty README/Statusdatei blind ersetzen; separates additiv reviewbares Patchset. Bei Hash-/Quelle-/PII-Unsicherheit auslassen und als ungeklärt markieren. |
| **P4 — Daten-/Knowledge-/Memory-Rundlauf** | Store-Owner je Kuzu/SQLite/Cognee/Sophia/Neo4j; Cloud-Owner getrennt, wenn beauftragt | Eingabe: `data/knowledge/{seed,domain_sources}`, `data/memory`, `edge_memory`, `rust_controller/src/storage_router.rs`, PC/Jetson/VM-Inventare und aktuelle Cloud-Bindings. Ausgabe: Store-/Schema-/ID-/Writer-/Reader-/Freshness-Matrix für Jetson, PC Neo4j, VM Kuzu/SQLite, BigQuery/Data Lake/Spanner/GCS/Azure/Foundry/Wiki, plus lokal isolierte Round-trip tests. | Read-only Bestand zuerst; dann temporäre Fixture-Datenbank: Recall ändert nachvollziehbar zielspezifische Property/Input; Writer→Reader Parität; Provenienz/Version/STALE; Cold restart und idempotente Zustellung; Provider unavailable/Fallback sichtbar. Keine produktive Seedänderung. | Cloud-Read/Write, Wiki-Publish, Jetson Login/Backup und PC-Verbindung bleiben separat freigabepflichtig; kein Upload, Schema-DDL, Kostenressource oder Migration als Planfolge. Rollback: nur Testkopie entfernen, Original bleibt read-only. |
| **P5 — Kùzu Code-/Graph-Ingestion** | Graph-/Ingestion-Owner, unabhängiger Graph-Evidence-Reviewer | Eingabe: vorhandene Movy/Sui-Quellen, `tree-sitter-move`/Skry/Revela-Verfügbarkeit, getrennte Kùzu-Pfade/Schema, vorhandene Dual-Graph und Versions-Hashes. Ausgabe: kleinster fixturebasierter AST/CFG/DFG/CPG-Graph und ProtocolGraph/ExecutionGraph-Link mit STALE-Regeln. | Gold-Fixture kenntliche Quelle→AST/CFG/DFG-Kanten; Query-Reader liefert exakt referenzierte Kante; kontrollierte Perturbation ändert Property/Entscheidung; Upgrade invalidiert nur Versionsgebundenes; DB getrennt und RO-Query. Regex allein ist kein AST-Beleg; Tabellen-/Kantenzahlen kein Roundtrip-Beleg. | Erst isolierte Test-DB, dann Ownerprüfung für vorhandenen Writer; keine Produktions-DB-Rebuilds oder Cloud-Sync. Bei Schema/Writer-Kollision abbrechen und zurück zu Mapping. |
| **P6 — Kognitive Auswahl, Zeitreihen und adaptive Strategie** | Scheduler/Memory-Owner + Mathematikprüfer; getrennte E2/E3 Reviewer | Eingabe: validierte P1 Telemetrie, verifizierte P4/P5 Signale, Root-Crate-Vertrag, bestehende Sophia/Cognee. Ausgabe: inkrementeller Entwurf für System-1/2/3-Feedback, optional 2-Ebenen-Arme, Akkumulatoren nur wo echte Caller und Daten vorliegen. | Deterministischer Fixture-Loop; Vergleich gleicher Seeds/Budget gegen Ablation; Reward-Kalibrierung/Confidence nur auf gelabeltem Holdout; u256-Überlauf-/Rundungstests; Markov/POMDP Transitionmodell mit versionierten Inputs; gemessene statt behauptete IG/s/Wilson/Poisson; adaptive Einzelziel- und Multi-Protocol-Fälle. | Nur ein neues, unabhängig geprüftes Modell pro Change; keine fixen `gamma`, Triplet-/Frameworkpflicht, neuen Tabellen oder Modellzahlen ohne Schema-/Kalibrierung. Rollback per einzelnem Commit/Feature flag und Fixture-Parität. |
| **P7 — Plattformintegration & optionale Auslagerungen** | Explizit autorisierter GCP-/Azure-/DevOps-/Jetson-/PC-Owner; Koordinator auditiert | Eingabe: verifizierte P0–P6 Revisionen, exakte Target-IDs aus `config/gcp-targets.json`, Budget, Credential-Scope ohne Geheimnis in Logs. Ausgabe: minimaler Test-run report, Kosten-/Ressourcenbudget, Read/Write-Scope, CI/Wiki-Entwurf oder isolierte Stage. | Aktuell verfügbare offizielle Plattformtools/Identität/SKU/Region prüfen; keine historischen Aktivierungslogs als live. BigQuery/Spanner Query nur read-only in begrenztem Dataset; DevOps Wiki zunächst dry-run/private; GCS Upload nur autorisiert; Jetson/PC zuerst Hostidentität und Kopie. | Kein Deploy, Schedule, IAM/Secret/Resource-Änderung, Wiki-Publish, DB-Write oder PC/Jetson-Migration ohne eigene explizite Freigabe. Credentials niemals im Repo. Terraform/Deployment-Revert nur mit Artefaktmanifest und Owner. |
| **P8 — Gesamtintegration, Ablation, Abnahme** | Hauptagent + unabhängiger Prüfer + Runtime-Owner | Eingabe: einzeln gemergte und getestete Phase-Commits/Artefakte. Ausgabe: versionierte 8-Glieder-Provenienzepisode, Abnahmebericht und aktualisierte Progress. | Rust-/Python-Regressionen gezielt nach Änderung; `cargo test --workspace` nur einmal pro eingefrorenem Build; dokumentarische Link-/JSON-Parität; realer kontrollierter non-production fixture; später nur autorisierter VM-Cutover; positive und gepatcht-negative Referenz; gleiche Input/Budget-Ablation; Neustart/Readback/Folgeauswahl. `core_loop_accepted` separat von neuem wirtschaftlichem E3-Fund. | Fehlende Runtime- oder Cloud-Belege = `pending/blocked`, nicht `PASS`; Cutover eigener Freigabepunkt. Rollback zur vorherigen getesteten Revision und geprüften Sicherung, nie aus einem noch beschreibbaren Backupverzeichnis. |

#### 31.16.3 Vorgehen im aktuellen Auftrag und enge Patchgrenze

Der Nutzer hat den Hauptagenten direkt autorisiert, den Plan zu koordinieren und verfügbare Spezialisten zu nutzen; das ersetzt keine Tool-/Plattformautorisierung und überträgt keine Cloud- oder Datei-Claims Dritter. Dieser additive Dokumentationsschritt umfasst den Plananker sowie kompakte README-/`AGENTS.md`-/`GEMINI.md`-Zeiger und `artifacts/README.md`; andere Dateien und bestehende fremde Diffs bleiben außerhalb seines Umfangs. Keine Änderung an Controller-/Movy-Code, DB, Live-Services, VM, Jetson, PC, Azure/GCP, GitHub/DevOps/Wiki, globalen Regeln oder Artefaktinhalten. Der einzige aktuelle Dispatch-Zeiger bleibt `docs/coordination.json#/current_execution`; Plan/Baseline sind Referenzen, keine zweite Autorität. Die vorigen VM-Beobachtungen sind datiert: um 19:28Z wurden auf der VM Controller/Movy mit Hashpräfixen `2998b000`/`68572844` installiert; bei der Prozessprüfung liefen Controller PID 499966 und Worker noch aus dem früheren Stand. Um 19:57Z waren installierte Hashes und Service-Startzeiten weiterhin diese Beobachtung; kein aktuellerer Beleg für einen Cutover oder Restore des neuen V14-Backups liegt hier vor. `core_loop_accepted` wird durch diese Planrevision nicht rückwirkend geändert; `full_loop_accepted=false` bleibt bestehen.

#### 31.16.4 Antigravity-Bugmeldung, UCB-Korrektheit & koordinierte Framework-Auswahl

**Zweck:** Antigravity soll einen einzelnen reproduzierbaren Defekt untersuchen und mit Tests schließen können, ohne den weiten Forschungsentwurf als bewiesene Implementierung oder eine Exponentialsteigerung als zugesichertes Ergebnis misszuverstehen. Dies ist ein nach Quellen recherchierter Arbeitsvertrag, keine Bestätigung vorhandener Antigravity-Integration, kein Auftrag für Cloud-/VM-Mutation und keine neue Acceptance. Vorhandene V13/V14-Pakete bleiben bestehen; für konkrete Fixes gelten P0/P1/P5/P6/P8 aus §31.16.2 sowie die aktuell vorliegenden Befunde.

**Aktuelle Priorität: UCB-Patch nicht global abnehmen, bevor die Review-Funde adressiert sind.** Der unabhängige Review des committed HEAD `bf36a67babdb5705fc376375e6cc2b86d6bd4080` nennt acht konkrete Risiken: (1) stale/fremdes `eval.jsonl` kann die aktuelle Mission belohnen; (2) kein gemeinsames `decision_id` und keine erwiesene Vier-Kanal-Parität; (3) SQLite-State/History können bei Retry auseinanderlaufen; (4) generisches `witness_present` reicht im Policy-Layer für Class 4; (5) fehlende/ungültige Edge-Metrik fällt teilweise auf Line-Coverage zurück; (6) Pending-Selection-Verbrauch ist armweit, nicht decision-genau; (7) Proof-Provenienz/non-vacuity ist nicht hinreichend maschinengeprüft; (8) Produzent prüft nicht `hit <= total`. Das sind Review-Befunde zur Codeprüfung, nicht alle reproduzierte Produktionsvorfälle. Hinzu kommen die read-only VM-Befunde vom 2026-11-19: nur ein Worker-Eval wurde als frisch beobachtet; alle 12 Worker sind damit nicht einzeln belegt. Auf der VM ist Controller-SHA `ace41a...`, Movy-SHA `685728...`; Remote-Checkout war dirty und auf einem anderen HEAD als lokal. Ein lokaler staged Controller-Build hatte Hash `9ddbae...`, war also nicht das installierte/aktive Controllerbinary. Ein fremder VM-Release-Test lief; nicht unterbrechen oder als eigener Test beanspruchen. Lokale UCB-/Oracle-Dateien sind dirty; vor Nutzung Working Diff/Owner sichern, nicht committen oder stage'n.

**Kopierbare Antigravity-Bugmeldung (pro Fehler genau ein Ticket):**

```text
Titel: [UCB][P1] Stale/fremdes Movy-eval kann Coverage-Reward auf aktuelles Package buchen
Status: offen / reproduziert / nicht reproduziert / behoben (mit Revision)

Ist/Soll:
- Ist: <beobachtetes Verhalten und exakter Reward/Datensatz>
- Soll: Nur ein nach Start beobachtetes Eval des exakten Targets, Package-Digests,
  Workers/Runs und Fensters darf einen monotonen Edge-High-Water-Delta erzeugen.

Revisionen:
- local HEAD, Branch, dirty paths + relevante Diffs:
- VM Checkout HEAD + dirty paths:
- controller source/build/installed/running SHA-256:
- Movy source/build/installed SHA-256:
- Sui checkpoint/protocol/package digest + command/flags:

Reproduktion:
1. Isolierte Testkopie/Fixture erzeugen; keine Produktions-DB schreiben.
2. Target/package/run mit frischer Baseline starten und Eval vor/nach Start erfassen.
3. Stale Eval desselben Workers, Eval fremden Packages und unpassenden Run-ID-Fall einspeisen.
4. Erwartung: stale/mismatched/invalid -> reject + 0 reward + 0 pull;
   neues korrekt gebundenes Edge -> genau ein Delta/Decision.
5. Fixture mehrfach/retry/kaltstart wiederholen und alle Writer per ID readbacken.

Belege:
- Zeitstempel UTC, Artefaktpfad + SHA-256, sanitizierte Inputs/Logs:
- tatsächlicher Caller -> Producer -> Parser -> Reward -> Writer -> Reader -> nächste Auswahl:
- Kommando/Exitcode UND semantischer Outcome:

Erwartete Tests:
- stale/fremdes eval + Upgrade mit unverändertem Altwert;
- line-only/missing/non-u64/hit>total und kumulative edge-Werte;
- parallele Worker/Runs und Fenstergrenzen;
- eine decision_id für Event, BI, SQLite History/State, Sophia, Cognee;
- Duplikat/Retries, konkurrierende Writes, cold-start/readback;
- Proof-Klasse nur bei target-/digest-gebundenem, non-vacuous Nachweis;
- PendingSelection exakt selektieren, unmatched completion ablehnen.

Owner: <ein Code-Writer> | Reviewer: <unabhängiger Read-only Reviewer>
Scope/Stop-Gate: nur Fixtures/lokaler Testtree; kein VM-Cutover, kein DB-Write,
keine Worker-/Dienständerung ohne gesonderte Freigabe.
Rollback: eigener isolierter Patch/Commit revert; Laufzeit vorheriger SHA bleibt unberührt.
```

**Debug-Schritte für Antigravity:**
1. Issue nach obiger Vorlage ausfüllen und Claim-Ledger führen: Erwartung, beobachteter Wert, Quelle, Revision, Belegqualität, offen/erledigt. Datierten Coordination-/Progress-Text nicht als frische Messung behandeln.
2. Nur die betroffenen Code-/Teststellen plus `docs/coordination.json#/current_execution`, referenzierte Progress-Felder und Masterabschnitt laden. Vor jeder Bearbeitung `git status`, Branch/HEAD, `git diff -- <betroffene Datei>` und `git diff --check`; dirty Datei-Eigentum und Vorher-Diff festhalten. Keine `checkout`, `reset`, restore aus Backups, stage/commit oder fremde Dirty-Diffs.
3. Reproducer im Testisolat vor Fix erstellen. Caller-to-reader-Trail verfolgen: Input + Herkunft/Frische -> Validator -> Auswahlarme -> Tool-CLI/native Invocation -> strukturierter Outcome -> Policy -> jeder Writer -> Readback nach Cold-Start -> messbare Folgeentscheidung. Fehler und Reader-Ausfall explizit loggen; `unknown` nicht als `0` interpretieren.
4. Minimalen Fix und negative Regressionen im selben betroffenen Modul; alle Tests des eingefrorenen Pakets ausführen. Testdateien, Hashes, Exitcode, semantischer Status und Revision dokumentieren. Lokale Tests/Binary, VM-Test, installierter und laufender Hash sind getrennte Belege.
5. Separater RO-Reviewer prüft die konkrete Diff-Revision und alle Writer-/Reader-Pfade. Erst wenn Local gates grün, Scope/Owner/Backup+Restore- und Betriebsfreigabe vorliegen, kann ein getrennter Release-Owner einen VM-Build/Cutover planen. Kein bestehender Worker-/DB-/Serviceeingriff durch diesen Plan.

**Koordinierte Strategie: erst Abhängigkeiten und Belege, dann Werkzeugkombination auswählen.** Kein starres Revela->Skry->Solver->Fuzzer->PARALLAX-Fünferlei: baue aus tatsächlichen Outputs einen kleinen Kandidaten-Graphen je Mission (target, package/code digest, checkpoint, property, state/object provenance, tool/solver version). Nodes sind versionierte Funktionen/Properties, Domänenhypothesen, Fuzz-/Trace-/Witness-Evidenz und Artefakte; Edges sind typisierte Beziehungen `calls`, `reads/writes object`, `requires/ensures`, `violates`, `reproduces`, `derived_from`, `same package/checkpoint`, `stale_after_upgrade`. Jede Kante hat Quelle, Belegstufe, Digest, Zeit, Writer, Konfidenzgrund und Invalidierungsregel. Künftige hyperedges dürfen eine **explizit belegte** Kombination aus mehreren Voraussetzungen beschreiben; Hyperdimensionalität ist ein Datenmodell-/Indexierungsbegriff, kein zusätzlicher Wahrheitsbeweis. Graph-Recall liefert kandidatengewichtete Vorschläge, nicht ungeprüfte Prädikate. Fehlende/alte Provenienz sperrt Ausführung oder senkt den Status, nie stillschweigend vertrauen.

Auswahlregel je einzelner Mission:
- **Fuzz/Exploration:** Movy generiert PTB-/Move-Sequenzen; mutiere seeded am Graph-Def-use-/Objekttyp-/Guard-Kontext, nicht bloß random. Parallelisiere nur unabhängige Seeds/Ziele, mit pro Worker Budget/RSS-/Timeout-/Korrelation-Guard. Coverage-Reward ausschließlich neue validierte Edge-High-Water-Deltas.
- **Symbolische Analyse:** Skry/Tree-sitter/Revela nur starten, wenn der erwartete Struktur-/Bytecode-Output die konkrete Property oder Seedwahl ändert. Die Ausgabe muss auf denselben Source-/Bytecode-Digest zurückzeigbar sein.
- **SMT:** Boogie/Sui Prover liefert Modell/Verifikationsaufgabe aus Move-Funktionen, Zustandsübergang und Spezifikation. Z3/cvc5 sind unabhängige Solver-Pfade nur bei identischer, gebundener SMT-LIB-Formel; Resultate (`sat`, `unsat`, `unknown`, timeout/error), Version, Limits und Witness-Serialisierung getrennt festhalten. 256-bit-Festbreitenarithmetik muss `(_ BitVec 256)` samt signed/unsigned/overflow/modularer Semantik verwenden; niemals still in unbeschränkte Ints wechseln. Solver-SAT ist Kandidat, kein Exploit-/Fundbeweis.
- **Certora Sui Prover:** Einsatz an registrierten, zielgebundenen CVLM-Regeln/parametrischen Properties, mit Sanity-/Vacuity-Checks und protokolliertem Lauf. Das ist eigenständige formale Analyse und kein Ersatz für lokale Z3/cvc5-Formelparität. Ist CLI/Service unavailable, nicht als aktiver Arm rechnen.
- **PARALLAX-Fork/Movy-Replay:** erst auf gebundener PTB, Eingaben, Objektversionen und Checkpoint; identische MissionKey und konkrete Candidate-Bytes/Witness verbinden. Fork-Reproduktion ist E2-Evidenz, kein E3-Fund ohne getrennte Wirtschaftlichkeits-/Negativkontrolle.

UCB-Lernsignal nur für echte, unverwechselbare Outcome-Episoden: (i) neue validierte Edge-Abdeckung; (ii) erstmalige, grounded Property-Widerlegung; (iii) reproducible replay / verifier result als eigene Metrik. Keine positiven Ersatzsignale für Executions, `sat` allein, Wiederholung, `Inconclusive`, `NotApplicable`, Timeout oder Toolfehler. Edge-Highwater-Key mindestens `(target, package/code digest, worker/run provenance, metric schema)`; Daten nach Upgrade und Runstart eindeutig begrenzen. Jedes Resultat kriegt **eine** `decision_id`, die in Event/BI/SQLite State+History/Sophia/Cognee identisch geschrieben und gelesen wird. State-Transition + immutable History müssen atomar oder per Outbox/Idempotenz sauber reconciled sein. Arm-Pull an genau eine PendingSelection binden. Decision-Policy nur über getestete verifizierbare Flags, keine unabhängig gesetzten Booleschen Proxy-Belege.

**Leistungsforschung: Hypothesen als Ablationsversuch, keine Exponentialbehauptung.** Vergleich gleiche Revision/Zielmenge/Seeds/checkpoints, gleiche Zeit-/CPU-/RAM- und Solverbudgets, gleiche Workerzahl und Findings-Akzeptanz; randomisierte Run-Reihenfolge, Wiederholungen und gleiche Negativkontrollen. Baselines (Movy allein; SMT allein; vorhandener Scheduler) gegen Kombinationen Movy+Graph-guided seeds, SMT->Movy replay, strukturelle Analyse->Property/SMT und gezielte Fuzzer+Solver-Koordination. Metriken: validierte E2-Kandidaten pro CPU-Stunde, unabhängig bestätigte Findings pro Budget, unique grounded Hypothesen, Replay-Rate, false-positive/false-negative, coverage delta, median/p95 Latenz, RSS/worker, Solver unknown/timeout, Duplikatrate, Provenienzvollständigkeit. Reporte Konfidenzintervall, alle Abbrüche und Mehrfachtests. Kombinationsnutzen nur mit wiederholter, budgetgleicher Verbesserung gegen Baseline; exponentielle Skalierung nur durch vorab spezifizierte Kurve + externe Holdoutmessung belegen.

**Mehrdimensionale Priorisierung / Abnahme:**

| Paket | Messbare Lieferung | Mindest-Gate |
|---|---|---|
| A. Revision/Provenienz | lokale, remote, build/install/runtime IDs getrennt; Owner/dirty claims | keine Vermischung von HEAD/dirty/installed/running |
| B. UCB-Rewards | producer fixtures, frischer Digest-/Run-Bind, validierte neue Kanten | alle acht Review-Risiken mit gezielten Negativtests geschlossen oder begründet blockiert |
| C. Persistenz | ein decision_id + atomare/idempotente Updates und Reader-Abgleich | Event/BI/SQLite/Sophia/Cognee joinen; Retry + cold-restart bestanden |
| D. Knowledge/Graph | Quellcode-/domain fact -> versionierte Kante -> gezielte Property/Seed -> nächste Auswahl | Fixture mit kontrollierter Perturbation ändert Auswahl; Upgrade macht nur gebundene Kanten stale |
| E. Toolkombination | 2+ unabhängige Pfade auf derselben Mission und echte PTB-Replay | same digest/property/state/checkpoint, Negativkontrolle, semantische Resultate |
| F. Effizienz | budgetgleiche wiederholte Ablation | Verbesserung mit Konfidenzintervall ohne Safety/Recall-Rückschritt |
| G. Freigabe | Reviewer, Owner, geprüfter Restore, Betriebsfenster/rollback | separate ausdrückliche Livefreigabe; bis dahin keine Mutation |

**Research-Sources (official, checked 2026-11-20; claims vs. implementation evidence separated):**
- Google Antigravity overview: [Antigravity surfaces, agent artifacts, parallel agents](https://antigravity.google/docs/overview?tab=ide); official task/plans/hooks docs for IDE workflows and logs: [Hooks](https://antigravity.google/docs/hooks/), [Remote agents](https://antigravity.google/docs/remote-agents/). These document Antigravity product features, **not** installed access to this dirty checkout or permission to deploy.
- Sui PTB execution: [official PTB guide](https://docs.sui.io/develop/transactions/ptbs/prog-txn-blocks): PTB command order, input/result dataflow, atomic effects. This supports typed PTB graph edges; not a security finding.
- Certora: [official Sui Prover guide](https://docs.certora.com/en/latest/docs/move/usage.html) documents CVLM rules, target registrations, parametric rules and sanity rules. Does not establish our binary/service availability; current project acceptance lists Certora unavailable.
- Z3: [official bit-vector guide](https://microsoft.github.io/z3guide/docs/theories/Bitvectors/) defines fixed-width bitvector semantics, signed/unsigned comparisons and notes overhead for mixing bitvectors and integers. It documents Z3, not project solver correctness.
- cvc5: [official site](https://cvc5.github.io/) describes SMT solving and SyGuS; source documentation required before relying on exact 256-bit solver runtime support/flags. Native execution evidence still needed.

#### 31.16.6 Archivdaten- und Funktionsaudit (pre-revert; read-only)

**Direkter pre-revert-Daten-/Codeaudit (Desktop-Backup `Shadow1_FULL_BACKUP_20261030_PRE_REVERT`; alle Reads, keine Ausführung der Quellen):**

| Bereich | Direkter Beleg | Status / echte Lücke |
|---|---|---|
| Corpus & Evaluationsraum | `data/corpus/`: 8 Dateien, ~51,6 MB; JSONL-Checks: `canonical_function_nodes_bulk.jsonl` 12.436 gültige Zeilen, `canonical_module_nodes_bulk.jsonl` 1.206, `full_sui_move_security_corpus.jsonl` 5.004 und `live_sui_mainnet_normalized_modules.jsonl` 108; gzip `function_defect_eval_space_373740.jsonl.gz` hat **373.740 Zeilen**, 12.458 eindeutige Function IDs × 30 eindeutige, aber anders benannte Defect IDs, null Parserfehler. `data/knowledge/seed/` hat 13 JSON-Seedrecords plus README/SOURCES. | Das belegt vorhandene historische lokale Test-/Katalogdaten, keine noch aktuelle live-onchain Frische, lückenlose Programmausführung oder sichere externe Lizenz-/Ingestionfreigabe. 5/5 `data/knowledge_stores/{codewissen,dokuwissen,graphwissen,laufzeitwissen,verifikationswissen}` Unterverzeichnisse sind tatsächlich **leer (0 Dateien)**; die Store-Klassen existieren im Plan/Schema, aber diese physische Snapshot-Kopie belegt keine gefüllten Stores. |
| Domänenkatalog | `data/knowledge/advanced_domain_catalog.json`: metadata `total_patterns=68`, `catalog_version=4.0.0`, `schema_revision=7.0.0`, tatsächlich **75** `patterns`, 75 eindeutige `pattern_code`/`pattern_id`; nur **24/30** erwartete direkte `move_defect_class`-IDs sind repräsentiert (A5, B5, C2, C5, F3, F4 fehlen). Alle 75 haben `causal_chain_mapping`, `formal_invariant`, generische `real_world_reference` und `dedup_sha256`; **0** haben Felder `evidence_refs` oder `source_ref`. Die v4.0-Schemas unterstützen fünf eingebettete Store-Projektionen je Pattern (`dokuwissen`, `codewissen`, `laufzeitwissen`, `verifikationswissen`, `graphwissen`). | Nicht „alles ist abgedeckt“: Metadata/Actual-Count drift `68/75`, unvollständiges Taxonomie-Mapping, Quellenstrings ohne item-level Evidenzanker; eingebettete fünf Projektionen sind keine fünf befüllten Store-Verzeichnisse. Nächste Prüfung: Pattern-ID → Originalquelle/Commit/On-chain digest → kalibriertes vuln/patched pair → konkrete Property/Caller, mit DefectClass30-Lückenberichten.
| Taxonomie & Missionsbestand | `data/findings/synthesized_cross_protocol_defect_missions.json` behauptet `30` Klassen, `9/8/7` Rollen plus `5` Additional Touch Channels, `4060 -> 96+300+400=796`; die JSON enthält nur **7** `synthesized_cross_protocol_missions`. SQLite `data/memory/asi_arch_memory.db` enthält **485** `multi_defect_combinations`; tier counts sind tatsächlich **97 Tier_1**, **386 Tier_2**, **2 Tier_3** statt 96/300/400. `shared_channel`-Zählung bestätigt Tier-1 Betragskombinationen 36 statt 35. Rollen-/Klassenlabels kollidieren: im Catalog sind 24 direkte IDs; Beispiel E1 ist im Modell gleichzeitig Producer und Monetizer. | Die Summen 796 sind nicht mit diesen jeweiligen lokalen Missionsevidenzbeständen gleichzusetzen. Ein SQL `MultiDefectComboNode`/485-Archetypenkatalog, 7 ausgearbeitete Beispielmissionen und ein erwarteter 796er-Raum sind unterschiedliche Populationen. Channel memberships deduplizieren und Rollen per versioniertem source-backed mapping vergeben, bevor irgendein Planner sie als harte Wahrheit verwendet.
| Graph-Korpus | Backup `dual_graph_nodes.json`/`dual_graph_edges.json`: parsed als JSON-Arrays, **4.749 Nodes**, davon 796 `MissionNode`, 3.717 L1 CPG nodes, 57 State, 14 Economic, 68 DomainPattern, 20 PropertySpecTemplate, 16 CalibrationPair, 16 FrameworkExecution, 8 FindingCandidate; **5.009 Edges**, darunter 2.500 `CONTAINS_FN`, 796 `TARGETS_DEFECT`, 796 `BINDS_SPEC`, 796 `AUDITS_MODULE`, 66 `ACQUIRES_MUT`, 14 `PRICED_BY`, aber strukturelle `CALLS`, `READS`, `WRITES`, `REQUIRES_CAPABILITY`, `IMPLEMENTS_PROPERTY`, `USES_TOOL_VERSION`, `TESTS`, `REPRODUCES`, `VERIFIED_BY` sind je nur 1–2 exemplarische Kanten. | Es existiert ein reiches Graph-Korpus mit **stark ungleich verteilten Kanten**; nicht gleichbedeutend mit vollständigem oder live synchronisiertem CPG/Execution Graph. MissionNode properties haben nur `ucb1`, `quality`, `tier`; fehlende direkte Missiondigest-/worker_run-/spec/epoch provenance verhindern nicht beweiskräftige Workerzuordnung. |
| Calibrations, Memory & Findings | SQLite `asi_arch_memory.db`: 16 calibration pairs, 16 Sophia Episodes (alle `verified_pattern`), 13 Cognee penalties, 20 PropertySpec templates, 485 MultiDefectCombo-Archetypen, 185 graph nodes, 99 edges; `trajectories.sqlite`: 8 finding_records + 4 trajectories; `sophia_anti_loop.db`: 3 `candidate_flagged`, 0 graph nodes/edges. 16/16 JSON calibration pairs melden `phase6_gate_passed` und 0 gepatchte FP, aber `verification_backends` sind nur unkalibrierte Strings; Data fehlt für eine unabhängige Reproduktion allein aus den Zeilen. | Das belegt das Vorhandensein historischer Artefakte, aber nicht die unabhängige erneute Laufprüfung oder eine konsistente Cross-Store-Join-Kette. Bounty-/Finding-JSONs sind unabhängig davon als Kandidat, nicht aktueller Scope-/Program-Report zu behandeln.
| Python-Kognition/4 Maps | Backup-Code `src/sui_audit_workflow/asi_arch_swarm.py` verdrahtet `SophiaEpisodicMemory`, `CogneePropertyGraph`, `TripletMatrixPrioritizer`, `MathematicalCartographer` und `ThreeLayerMemoryAndSearchBridge`; `build_four_maps()` bildet in-memory Program/State/Economic/Causal Projektionen. `memory_graph.py` hat 1.284 Zeilen und 86 Klassen im Paket, u. a. Extract-/Cognify-/Load, Sophia, Graphnosis und Neo4j Bridge. | Der tatsächliche Move parser `extract_move_module()` arbeitet regexbasiert (Regex module/use/struct/function), kein struktureller Tree-sitter AST/bytecode-backed AST-Beweis. FourMap-Rückgabe ist in-memory `FourMapSnapshot`; caller/Writer/Reader/Kaltstart-Übergabe muss separat nachgewiesen werden. Legacy `knowledge_store.py` upload API ist vorhanden; keine Uploads ausgeführt.
| Memory Writer & Probe-Side-Effects | `edge_memory/jetson_shadow_daemon.py::run_full_benchmark()` testet vier Engines, ruft dabei aber `Sophia.record_episode()` und `Graphnosis.add_node/create_assertion/trigger_upgrade_cascade/save_engram()` auf. `edge_memory/cognee_ecl_feedback.py::extract()` setzt fehlende execution/property Status mit plausiblen Defaults, `cognify()` baut heuristische Regeln und `load()` akkumuliert UCB-Strafen, speichert JSON. Der aktuelle Rust accumulation prototype nutzt `i64/f64` bei einigen Feldern und additions ohne checked/saturating arithmetic; `scheduler_mmode.rs` beschreibt 8-State, while the Python/Rust math docs define 9 S0–S8. | Ein „Benchmark“ ist hier nicht read-only; nicht im Originalbestand gegen echte DBs ausführen. Heuristiken/Defaults sind Kandidatenbehandlung, nicht bestätigte Ground Truth. Zeit-/U256-Spezifikationen sind kein Beleg, dass konkrete Rust-Prototypfelder tatsächlich U256 und fünf dokumentierte Fenster verwenden.
| Manifest/Backup-Konsistenz | `data/cloud_results_backup/MANIFEST.json` timestamps 2026-10-30 und zählt BigQuery 97 exports/57.180 rows; Manifest-Hashes weichen in aktuell gelesenen Kopien u. a. ab bei `advanced_domain_catalog.json` (manifest 427.431 bytes vs actual 492.156), `asi_arch_memory.db` (421.888 vs 430.080), `cognee_feedback.json` (11.857 vs 20.053), `kuzu_db` (29.765.632 vs 30.355.456), latest verified bounties (21.742 vs 35.917). | Das Backup ist kein einheitlich identischer Schnappschussstand: pro File Manifest-/actual mismatch dokumentieren und das jeweilige Artefakt datieren. Ich habe keine Datei repariert, überschrieben, verschoben oder restauriert.

**Funktionsinventar (Backup-Quellrevision/-mtime nicht aus Git-HEAD abgeleitet):** Python `edge_memory` hat 8 `.py` Dateien / 62 Funktionen / 17 Klassen; `src/sui_audit_workflow` 19 Pythondateien / 185 Funktionen / 86 Klassen. Im Rust-Pre-Revert-Checkout liegen 16 Root-Crates und ein separates `rust_controller/`. Relevante API-Beispiele: `GraphnosisEngine` (add node/edge, assertion state machine, upgrade stale cascade, serialize/load); `SophiaEpisodicMemory` (topology hash, lookup, record, skip mission); `CogneeFeedbackEngine` (telemetry extraction, false-positive cognify, UCB penalty load); `PumaSymbolicEngine` (hot-potato linearity, ability, context hygiene); `MathematicalCartographer.build_four_maps`; `TripletMatrixPrioritizer.compute_matrix_statistics/generate_top_4d_missions`; `SearchPlanner.is_same_channel/is_valid_causal_chain/is_cross_protocol_link`; Rust `Ucb1Bandit.select_arm/update_reward`, MAP-Elites and `AccumulationTracker.record_*`. The presence of an API is **not** proof it is called in a production loop. Python `asi_arch_swarm.py` contains an actual caller for four-map build, knowledge seed ingest and triplet scoring; tests cover the synthetic pipeline, while current live caller and cold-start persistence still need direct provenance proof.

**Vertiefung des vollständigen Master- und pre-revert-Codeabgleichs (`2026-11-20`, keine Produktionsmutation):** Ich habe den *heutigen* `docs/00-MASTER-ARCHITECTURE-PLAN.md` (3.656 Zeilen; 407.228 Bytes zum Lesezeitpunkt) in Kapitelbereichen 1–48 durchgearbeitet, einschließlich §3 (`doc_01–10`), §6 (4-Map-BQ-Graph), §12–19 (5 Stores, Source-of-Truth-Matrix, Graph/Lake), §22–25 (Framework-/Dual-Graph-/Mathe-/Memory-API), §27 (späterer Zero-Belobog-Entwurf) und §§28–48 (quellengebundene Korrekturen, Recovery und Acceptance). Die vom Nutzer neu angelieferte ältere Masterkopie liegt separat unter `C:\Users\User\Downloads\00-MASTER-ARCHITECTURE-PLAN.md` (2.485 Zeilen/252.583 Bytes); pre-revert-Root-Master unter `C:\Users\User\Desktop\Shadow1_FULL_BACKUP_20261030_PRE_REVERT\00-MASTER-ARCHITECTURE-PLAN.md` hat 2.359 Zeilen/238.612 Bytes. **Diese drei Dokumentrevisionen sind nicht austauschbar**; §48.1–48.13 des aktuellen Masters grenzt frühe Live-/100%-Claims ausdrücklich durch echte Caller, IDs, Versionsbindung, Writer/Reader/Readback, E2/E3 und Baseline-Revisionsbeleg ein. Nur der relevante Architekturinhalt wurde gegen konkrete alte Datensätze/Caller abgeglichen; ich habe nicht mehr pauschal historische Funktions-/Betriebsbehauptungen als aktuelle Leistung übernommen.

| Masterbereich → Original-/pre-revert-Beleg | Früher tatsächlicher Funktionsstand und begrenzte Verifikation | Offene Abnahme ohne Neubau des Vorhandenen |
|---|---|---|
| **§3.2, §6, §25.3: Program/State/Economic/Causal → Dual Graph**; pre-revert `src/sui_audit_workflow/{asi_arch_swarm.py:83–115,272–335,cartography_and_4maps.py:166–349,memory_graph.py:249–565}` | Python `ASIArchSwarmCoordinator.execute_phase_shifted_audit()` ruft `CogneePropertyGraph.extract_move_module()` und `MathematicalCartographer.build_four_maps()` real im Code auf; `memory_graph.py` upsertet Nodes/Edges in eine SQLite-Connection. `data/cloud_results_backup/bigquery/{dual_graph_nodes,dual_graph_edges}.json` enthält **4.749/5.009** archivierte Node-/Edge-Records; Graphbereiche haben 3.717 L1-CPG-Nodes, 57 State, 14 Economic, 796 MissionNodes und 8 FindingCandidateNodes. | Das ist keine vollständige AST/CFG/DFG- oder Runtime-Graph-Abnahme: der Python-Extraktor ist in dieser Revision regexbasiert; unter den 5.009 exportierten Kanten sind `CALLS`, `READS`, `WRITES`, `REQUIRES_CAPABILITY`, `REPRODUCES` und `VERIFIED_BY` jeweils nur **eine** Exemplar-Kante; Master §30.2, §37.3, §48.2 verlangt Query auf tatsächlicher Zielrevision mit source→parser→writer→readback→Folgeentscheidung. Die spätere VM-Kùzu-L2-Implementierung nicht rückwirkend auf den Jetson-Tier-1-Graph projizieren. |
| **§3.5, §24, §25.4: 6 Patterns/5 Zeitfenster/10 Metrics/Markov**; pre-revert `rust_controller/src/{accumulation_engine.rs:10–194,scheduler_mmode.rs:11–43,67–80}`, `crates/campaign-controller/src/markov.rs:1–152` und `data/cloud_results_backup/bigquery/{accumulation_sequences,mathematical_markov_chain_model}.json` | Die sechs Muster und vier TemporalZoomLevel sind Rust-Enums; sechs Stores, `TenAccumulationMetrics` und ein **9×9**-Markov-Algorithmus mit sieben transienten plus zwei absorbierenden Zuständen stehen im archivierten Rust-Code. Sechs Zeitreihen-Aggregate und neun Markov-Zeilen sind als JSON exportiert. | Nicht alle 10 Werte sind native U256: `AccumulationTracker` nutzt `i64` und `f64` mit nicht geprüften Additionen (`record_step()`); `TemporalAccumulationStoreCluster` ist 6 physische Felder und 4 ZoomLevel, nicht automatisch 5 Zeitfenster. `scheduler_mmode.rs` beschriftet 8 States, führt tatsächlich `S0..S8` auf (9). Feste historische 93,46%, 1,73%, ROI/Poisson und 5.000 Dry-Runs/s aus §24/§27 sind keine frisch kalibrierte Live-Messung. Benötigt separate Modellversionen, Units/Gas/FX, overflow/rounding fixtures, chronologischen Holdout und native Replay-Readbacks. |
| **§3.8, §24.1, §48.6: Defekt-Taxonomie, Tiers und Strategiearme**; pre-revert `src/sui_audit_workflow/triplet_matrix_and_control.py:51–93,206–320`, `edge_memory/sync_unified_multi_graph.py:217–374`, SQLite `asi_arch_memory.db` | Ein wirklich vorhandener Python-Strategie-UCB mit **fünf** Strategy-Arms und `record_reward` sowie ein getrennter Rust-Tool-UCB in `rust_controller/src/scheduler.rs` sind Code, nicht bloß Diagramme. Die 485 Combo-Records (97/386/2) und 796 separat exportierten `MissionNode`-Records sind unterschiedliche Datenpopulationen; `build_796_missions()` generiert seine 96/300/400 **per festen `range(...)`-Schleifen**, statt sie aus Kùzu-Read/Write-Erreichbarkeit abzuleiten. `compute_cascade_reduction()` setzt Tier 2/3 hart auf 300/400. | §48.6 warnt zu Recht, fünf Strategiearme nicht mit Toolarmen oder vier Maps zu verwechseln. `advanced_domain_catalog` meldet 68, enthält 75 Muster, deckt in `move_defect_class` aber nur **24 von 30** A1–F5-IDs direkt ab; die 373.740er Eval-Matrix nutzt weitere **30 gleichlautend nummerierte, semantisch andere** Klassen-IDs (`A1_UNCHECKED_RETURN_VALUE` statt `A1_U256_SHIFT`, usw.). Vor Zusammenführung eindeutiges `taxonomy_version`/source-backed Mapping je Klasse/Role/Channel; `Triple` als Kausalsequenz, `triplet1/2` nur Kampagnen-Aliase. Keine 796-Fund- oder 796-ausgeführte-Missionen-Behauptung aus einer generierten Anzahl. |
| **§12.2, §23, §25.5, §48.2b: fünf fachliche Wissensklassen vs. vier Memorymechanismen**; pre-revert `data/knowledge`, `data/knowledge_stores`, `data/memory`, `edge_memory/*`, `src/sui_audit_workflow/memory_graph.py` | Der Backupkatalog hat 75 Muster mit je fünf **eingebetteten** `dokuwissen`/`codewissen`/`laufzeitwissen`/`verifikationswissen`/`graphwissen`-Feldern; separate `data/knowledge_stores/*`-Unterordner sind in dieser Kopie **0/5 gefüllt**, was keine globalen oder späteren Jetson/VM-Stores widerlegt. `asi_arch_memory.db` ist real lesbar (16 calibration pairs, 16 Sophia-Episoden, 485 Combos, 20 SpecTemplates, 13 Cognee-Penalty-Arme); `graphnosis.gai`, Kùzu-Dateien und PUMA `move_rules.metta` sind vorhanden. Die Python-Layer haben tatsächliche Sophia-/Cognee-/Graphnosis-/PUMA-Funktionen und der Jetson-Daemon verbindet die Engine-Objekte. | Das `run_full_benchmark()` des historischen Jetson-Daemons mutiert Sophia/Graphnosis und ist deshalb **keine read-only Probe**. Seine initialisierten Objekte/Probezeiten beweisen keinen aktuellen Datenfluss. Alte `KuzuCpgEngine(..., reset_existing=True)` löscht DB/WAL (`edge_memory/kuzu_cpg_engine.py:35–62`), `sync_unified_multi_graph.py:561,724–733,884–895` verwendet Reset/DROP/DETACH DELETE, `SophiaEpisodicMemory.init_db():55–64` kann bei Legacy-Schema `DROP TABLE` auslösen; diese Pfade nicht auf Original/Livebestände starten. Read-only Kùzu-Öffnung blieb in dieser Windows-Session mangels Python-`kuzu`-Paket ungeprüft. |
| **§22, §25.2, §26, §27, §48.13: fünf/seven Artefakte, echter Framework-Caller und Findings**; pre-revert `crates/{campaign-controller/src/engine.rs:69–190,property-backends/src/compiler.rs:48–181,validators/src/seed_feedback.rs:98–180}` | Die 16 Root-Crates sind tatsächlich vorhanden. PropertySpecCompiler erzeugt in diesem Archivstand **fünf Felder/Artefakte** (Belobog-Oracle, Sui-Prover-Spec, Certora-Move-Regel, Move-Regressions-Test, PARALLAX-Replay-Payload), obwohl der Dateikommentar „4 artifacts“ sagt; spätere sieben Outputs sind eine andere Revision. `Z3SeedFeedbackTransmuter` baut +/−1-Witness-Varianten und Movy-Corpus-Seeds. `campaign-controller::process_audit_job` hat reale FSM-/Zusammenführungslogik, legt aber konkret **Belobog-/Movy-/Prover-Ergebnis-Structs mit festen Werten selbst an** (`witness_ptb_bytes=[0xca,0xfe,0xba,0xbe]`, `reproduced=true`, `is_sat=true`); dies ist ein funktionierender Pipeline-/Gate-Fixturepfad, kein Beweis für einen nativen Toollauf dieses Callers. Archivierte `latest_verified_bounties`/`ALL_*` und `verified_findings` bleiben getrennt vom Mainnet-Finding-Gate: dieselbe Wurzel/Scope/Checkpoint/PTB/Witness/positive-vs-patched-negative Wirkung erfordert eigene aktuelle Prüfbelege. |
| **§15–19, §28–38, §48: historische Cloud-/Graphprojektionen und Revisionen** | Der frühe Master enthält nacheinander widersprechende „0 GCE VM“/Azure-Master-/GCP-Master-, Test-, Daten- und Tabellenstände, später §28/§30/§48 mit „implementiert ≠ verifiziert“ und getrennten Backends. Im pre-revert-Backup hat `data/cloud_results_backup/MANIFEST.json` frühere erwartete SHA-256 zu fünf weiterentwickelten Dateien nicht mehr passend; lokale **373.740** JSONL-Matrix ist hingegen komplett parsebar und eindeutig je `(FunctionNode, legacy_class)` (12.458 Funktionen × 30). | Manifest-Hashabweichung belegt eine andere Filegeneration, nicht eine pauschal „kaputte“ Gesamtsicherung. Die später dokumentierten 2026-11-19 VM-/Release-Cutover-Episoden in Progress und ihre eigenen Hashes gesondert belassen; Cloud-Sync, jetson, Neo4j und Rust-VM-Schreibpfade nur im tatsächlich autorisierten Datum/Snapshot/Rolloutstatus vergleichen. Source rows, Code/API, Test, installierte/running Binary und akzeptierter Findingstatus bleiben verschiedene Evidenzklassen. |

**Korrekturen gegen den frühesten Master, ohne ihn umzuschreiben:** `00-MASTER §22.1` verwendet historische/nicht überall zum installierten Binary passende CLI-Beispiele (u. a. `certoraRun ... .cvl` statt Sui-CVLM-Move-Spec, `movy fuzz` statt gegen `movy sui fuzz` geprüfter Vertrag). `§24.4` und `§25.9` nennen „8 Zustände“, listen S0–S8 (9). `§15–18` vergibt Gewichte bis `1.00` an Rohquellen, allgemeine CVE-Feeds und Modelltexte; ein Prior oder Graphquery wird dadurch nicht zum nativen PoC. `§41.2` behauptet einen voll geschlossenen W1–W10/Kùzu/Cognee/UCB-Pfad, doch auch §48 verlangt die tatsächlichen Writer-/Reader-/Selection-Nachweise. Diese Differenzen sind datierte Versions-/Scope-Konflikte, keine Erlaubnis, das einst funktionierende System zu löschen oder mit einem einfachen Ersatz neu zu bauen.

**Abnahme/Änderungsgrenze:** Diese Quellenprüfung änderte nur den additiven Plantext in §31.16. Keine taxonomischen Klassen, Workerzuweisungen, Bayes-Schwellen, DBs, VM-Prozesse oder laufende Tests wurden geändert. Nächster technischer Schritt nach Ownerentscheid: getrennte IDs/Mapping-Fixtures für `MacroRole16`, `DefectClass30`, `DefectTriple3D`, `Mission4D`, `ProtocolPath`, `WorkerInstance` und `EconWindow`; positive wie negative Tests belegen vollständiges Mapping, keine cross-target attribution und keine stillen Fallbacks. Danach erst passende Reviewer-/Build-Owner beauftragen.

#### 31.16.7 Versionsgebundene Korrektur: ursprünglicher Master und inzwischen implementierte P2-Teile

**Nicht als Neubauauftrag lesen:** `docs/00-MASTER-ARCHITECTURE-PLAN.md` mit Stand der lokalen Prüfung (3.656 Zeilen; SHA-256 `f3f755606d2cd55e493973d6dee6b542a2df91073bb6207dd90825cbd6d5ac2e`) wurde vollständig abschnittsweise mit den kürzeren `Downloads/00-MASTER-ARCHITECTURE-PLAN.md` (2.485 Zeilen, SHA-256 `7e39805c25b7a1fd84d7880652b4ab3317d8208ec2a388c26bb407ab6e4a30a4`) und pre-revert Master (2.359 Zeilen, SHA-256 `ecaac4baf12ee28d7f0f455e64e6b4e1781eb2858ae0a6958d2c3a906a68a490`) getrennt. Das frühe Material dokumentiert eine wirklich existierende Python-/Rust-Memory-, Graph-, Mission- und Falsifikationsarchitektur; die späteren §28–48 sind explizite Einschränkungen ihres *heutigen* Betriebsbeweises, nicht deren Löschung. Revisionsstand bei diesem Schluss: lokaler HEAD `87f83e7efed9364b7397f0433d575b9ecada0ef0` (P2-REV), `implementation_plan.md` dirty; `docs/progress.json#/v14_p2_rev_3groups_smt_2level_ucb_markov_bayes_rule7_cutover_2026_11_20` behauptet 226 VM-Rust-Tests und Live-PID/Hash, nicht von dieser reinen Quellenprüfung unabhängig erneut getestet. Der aktive Dispatch verweist inzwischen auf **P2.5 Security/Witness/W1-/DualGraph-Korrekturen** und P3, nicht pauschal „P2 ist noch zu bauen“.

| Heute committed gegenüber pre-revert | Direkter Implementierungsbeleg / verbleibende Grenze |
|---|---|
| **Mathematik/Temporal** | `rust_controller/src/accumulation_engine.rs:10–80,FiveWindowAccumulator` enthält inzwischen `SignedU256` mit `[u64;4]` und checked arithmetic; dies **korrigiert** den ausschließlich auf pre-revert bezogenen `i64/f64`-Befund in §31.16.6. Die alte Implementierung hat trotzdem als historische Referenz 6 Muster, 4 Zoom-Enums und 6 Store-Felder. Fünf kanonische Fenster im neuen Code an echten Inputs/Readbacks prüfen; archivarische f64-Prototypen nicht als aktuelle Kernelwahrheit zitieren. |
| **Zwei Bandite/Taxonomie** | `rust_controller/src/scheduler.rs:222` führt jetzt `StrategyFamilyBandit`, daneben ToolArm/UCB; `src/sui_audit_workflow/triplet_matrix_and_control.py:139–280` enthält ausdrücklich `TABLE_PRODUCER_IDS_13`/10/7, `DIAGRAM_MONETIZER_IDS_7` und `get_taxonomy_reconciliation()`. Das trennt statische 30er-Tabelle von 24er-Diagramm und phasenabhängiger E1/F2/F1-Bindung, ohne auf historische SQL-Zahlen umzuschalten. Konkreter Codepfad `search_planner.rs:115–156` benutzt in `compute_cascade_reduction()` weiterhin hart 300/400 und partitioniert geladene Seeds nach Funktionsnamen, `defect_triple_id % 30`, `ptb_commands` und Kapazitätsdeckeln; er ist **kein** Beweis, dass 796 Missionen durch frische DFG/CPG-Reachability erkannt wurden. Ältere `edge_memory/sync_unified_multi_graph.py:312–374` erzeugt 796 künstlich über `range(2,97), range(1,301), range(1,401)`; der separate 485er SQLite-Satz hat 97/386/2. Live-/Backup-/Generatorpopulationen immer unterscheiden. |
| **Graph/Memory** | `src/sui_audit_workflow/cartography_and_4maps.py:352–403` bietet mittlerweile eine hash-gated Projection der Map-3/4-Hints in Kùzu L1; `edge_memory/kuzu_cpg_engine.py:669–745` hat `reset_existing=False` als Default und eine read-only-Öffnung, die bei Lockfehler fail-closed statt RW-Fallback arbeitet. Das ersetzt nicht rückwirkend die gefährlichen Defaults im Backup vom 30.10.; der aktuelle `read_only=True`-Pfad ruft bei WAL-Sigsegv-Erkennung Quarantäne-Logik auf und darf ohne tatsächliche Side-Effect-Klärung nicht als strikt mutationsfreie Probe gelten. Die drei VM-Kùzu-DB-Pfade und Jetson-Tier-1-Bestand bleiben getrennt zu lesen. Das pre-revert `data/knowledge_stores` mit 0/5 Dateien schließt spätere gefüllte VM-/Jetson-Stores nicht aus. |
| **Fünf Artefakte/Finding-Status** | Der originale `crates/property-backends/src/compiler.rs` hat fünf Felder trotz „4-Artifact“-Kommentar; später dokumentierte sieben generierte Felder sind eine andere Revision. `rust_controller`-Pfad aus `crates/campaign-controller/src/engine.rs:145–190` ist ein tatsächlich vorhandener FSM-/Gate-Fixturepfad mit konstruierten Belobog-/Movy-/Prover-Structs; das ist nicht derselbe Beleg wie live nativ gestartete 12 Movy-Worker oder echte PARALLAX-Replay-Effects. Ein Finding bleibt an E2/E3, Scope und Artefakt/Witness-Kette gebunden – nicht an einen `MissionNode`, BI-Vektorstatus oder den Namen `verified`. |

**Eingearbeitetes Ergebnis der bestehenden Agentenprüfung (read-only, nicht erneut ausgeführt):** Der Cognitive-Memory-Audit wurde tatsächlich zurückgeliefert und geprüft; er gehört zu HEAD `47648b26eeb5336ee8271209e53be52ef4d60113` mit Dirty-Worktree. Er ist also ein revisionsgebundener Code-/Testreview, keine Messung des späteren P2-REV-Livebetriebs. Der gesonderte UCB-Review bezieht sich auf committed HEAD `bf36a67babdb5705fc376375e6cc2b86d6bd4080`; diese acht Reviewrisiken in §31.16.4 sind ebenfalls nicht automatisch auf alle späteren Änderungen übertragbar. Der frühere `chat.history`-Timeout betraf nur meinen Abruf des Parent-Transkripts; er war **kein fehlgeschlagenes Agentenaudit**. Erledigt wird dieser Auditpunkt daher nicht mit „Ergebnis unbekannt“, sondern mit den untenstehenden Originalbefunden und ihrer Reichweite.

| Auditbereich | Bereits vorhandene Verbindung / Agentenbeleg | Was noch offen bleibt (kleiner prüfbarer Schritt, kein Neubau) |
|---|---|---|
| Sophia episodic recall | Six-tuple `MissionKey`, SHA-256 identity und SQLite upsert/negative-cache liegen im geprüften dirty Python `edge_memory/sophia_episodic_memory.py:30–56,218–289`; der Controller ruft `StorageRouter::is_sophia_mission_negative_cached` auf (`rust_controller/src/storage_router.rs:2931–3017`), Boot-/Daemon-Hydration ist in `main.rs:687–710`. | Isolierter write→read→restart-Test samt Package-/Checkpointwechsel: stale Negativwissen darf neue Revision/Mission nicht unterdrücken. Vorhandene Tests `tests/test_c06c_knowledge_dualgraph_roundtrip.py:319,639`, `rust_controller/tests/c06_cognitive_loop.rs:817–997` erweitern/zuordnen; nicht als Vollbeweis wiederholen, falls bereits grün und identisch gebunden. |
| Cognee / strategischer UCB | Dirty `edge_memory/cognee_ecl_feedback.py:84–149,208–260` extrahiert Outcomes, dedupliziert Event-IDs und persisted decay penalties; Controller liest diese Projektionen (`storage_router.rs:3183–3275`, `main.rs:687–710`). Das ist eine reale Teilkette, kein neu zu erfindender Memory-Backend. | Agentenreview maß 281/281 Bandit-History-Rewards = 0, während getrennte Execution-Events existierten; der Eval-Parser las `coverage_hits`/`covered_lines`, nicht `code_fb_edges_hit/total`; dirty Policy-Code behandelte `max(coverage_hits, paths_explored)` als „unique edges“. Reward nur nach geklärtem Producer→Parser→Provenienz→Outcome→Writer→Readback und exakter Auswahlzuordnung bewerten. Messung ist datierter Befund am genannten Reviewstand, nicht aktuelle Livezahl. |
| Kùzu / AST-CFG-CPG / W1–W10 | `edge_memory/kuzu_cpg_engine.py:1096–1138` importiert Movy-Vertrags-/Funktions-/Call-/Struct- und Skry-Kanten; bounded queries, optionale PyG-Konvertierung und W1–W10-Abfragen existieren (`:1819–1849`, `:1975–2180`). Controller hat Kùzu structural-hint/query- und Neo4j visit-count Callers (`storage_router.rs:627,2786,3053,3137`; `main.rs:713–725`). | PyG-Ausgabe ist keine GNN-Inferenz; W-Kanten sind keine ausführbaren PTBs. Für ein minimales revisionsgebundenes Fixture die Herkunft einer Kante prüfen und nach kontrollierter Perturbation eine Property-/Seed-Auswahländerung zeigen; negative Kante darf nicht als confirmed gelten. Kùzu-Ausfall fail-closed testen (`tests/test_kuzu_orchestrator_and_adk_wiring.py:29,173`). |
| Neo4j / BigQuery / Data Lake / Root-Crates | Controller besitzt Neo4j visit priors; StorageRouter hat Finding-Writer und Delta-Replay-API. `edge_memory/sync_unified_multi_graph.py` liest exportierte BigQuery-JSONs; das sind separate Projektionen. Root `crates/scheduler` und Graph-Modell/Store/Projection sind dünne, getrennte Bibliotheken, kein Beleg, dass sie den Hauptcontroller aktiv steuern. | Einen Event/Artefakt-Digest durch genau einen autoritativen Writer und idempotente Projektion/Readback führen; Cloudparität nicht behaupten, bevor aktuelle Quelle/Schema/Revision verglichen sind. Kein Cloudzugriff wurde im Agentenaudit gemacht. |
| Neurologische/neuronale Erweiterung | Im geprüften Checkout gab es optionale Graph-zu-PyG-Konvertierung, jedoch keinen nachgewiesenen GNN-Trainings-/Inference-Caller; HRNN-/Hebbian-/„neuronale“ Begriffe in Forschungsnotizen sind Designideen. | **Jetzt keinen neuen neuronalen Backend-Neubau.** Zuerst vorhandene Recall-, Reward-/Telemetry-, Graph→Property-Einfluss- und Projektionstests schließen. Ein optionales Offline-Ranker-Experiment erst nach versioniertem, held-out und budgetgleichem Ablationsbeleg für Nutzen, Kosten und deterministischen Fallback; niemals als Sicherheits-/Finding-Gate. |

**Korrektur der damaligen Zusammenfassung:** Ich hatte zuvor geschrieben, der kognitive Agentenrücklauf sei wegen des `chat.history`-Timeouts nicht vollständig abrufbar. Das war zu pauschal: sein vollständiger Ergebnistext liegt als Agenten-Session vor und wurde inzwischen erneut über `sessions_search`/`sessions_history` gelesen; die Kernaussagen sind nun oben direkt mit Prüf-HEAD, Dirty-Status, Caller/Tests und Grenzen eingetragen. Nicht erledigt ist nur eine **erneute** Ausführung dieser Tests bzw. Live-/Cloud-Prüfung, die dieser read-only Auftrag nicht verlangte.

#### 31.16.8 Getrennter Antigravity-Cutover P2/P2.5 vs. ausführliche Architekturimplementierung

**Klarstellung zur abweichenden Antigravity-Implementierung:** Antigravity hat nicht bloß den hier erarbeiteten Architektur-/Antigravity-Arbeitsplan umgesetzt, sondern eigenständige, revisionsgebundene Codeänderungen auf den Baselines `6c7b75d` (P2-REV) und `87f83e7` (P2.5) samt VM-Tests und Live-Cutover gemeldet. Das sind verschiedene Arbeitsergebnisse und Belegtypen. Diese Differenz darf weder durch Gleichsetzen noch durch Überschreiben zugunsten dieses Plans verschwinden. Abnahme und nächste Arbeit müssen den **committeten Antigravity-Stand `d560b5853fac1366344c9d293426e77e249884fe`** gegenüber genau seinem Parent `87f83e7` betrachten; nicht gegenüber der älteren Zusammenfassung `47648b2` oder allein unserem dirty Plan-Diff. `docs/progress.json#/v14_p25_security_witness_honesty_w_hints_dual_graph_2026_detectors_2026_11_20` ist der detaillierte, datierte P2.5-Evidence-Record; er meldet Reviewer-PASS, 11/11 Validator-, 227/227 Controller-, 14/14 VM- und 14/14 lokale Pytests sowie PID-/Hash- und Live-W1/W11-Signale. Die aktuelle Datei meldet außerdem P3 als nächsten Dispatch. Ich habe diese VM-Meldungen nicht heute erneut gegen VM/Prozess geprüft; sie bleiben als datierte Antigravity-Evidenz zitiert, nicht als neue aktuelle Live-Messung.

| Antigravity-P2.5-Änderung (committed `d560b58`, laut Record) | Erweiterung/Restlücke für die vollständige Zielarchitektur | Nächste isolierte Abnahme — Inhalt, nicht bloß Implementierungszahl |
|---|---|---|
| **Security-/Injection-Härtung**: `record_sophia_episode_cli` übergibt JSON als Argument an statisches Python; Jetson-Synchronisierung entfernt fest codierte Passwörter/`AutoAddPolicy`; Benchmark wird isoliert; SQLite-Verbindungen werden geschlossen. | Härtet Ausführung und Hygiene; beweist weder Ende-zu-Ende Cognitive-Memory-Effekt noch eine Security-Garantie für sämtliche Import-/Syncpfade. Security-QA muss jedes weitere Shell-, JSON-, Secret-, Host-Key- und DB-Writer-Boundary-Inventar umfassen. | Positive/negative Injection-Fixtures für Quotes/Unicode/Größenlimits, unerwarteter Host-Key sowie DB-/FD-Leak; keine echten Credentials, Hosts oder Produktionsstores. Danach Scope- und Disclosure-Prüfung separat. |
| **Fail-closed Anti-FP-Evidence**: `AntiFpEvaluationInput` und `AntiFpGateCheck` lehnen Default/fehlende Felder ab; Skry/Knowdit strukturelle oder regexbasierte Treffer werden nicht als `CounterexampleFound` ausgegeben. | Verringert Witness-Inflation; syntaktische Strukturtreffer sind dadurch noch keine Sui-Semantik- oder ökonomischen Findings. Verifikation muss Regeln pro Belegklasse, Target-Digest, Property, Non-vacuity und nativen Laufstatus getrennt halten. | Pro E2-/E3-/Hint-Klasse je eine gültige positive und gepatchte negative Fixture plus Missing-/Malformed-/Wrong-digest/timeout cases; unabhängige Move-/Replay-Wirkung, keine bloße `SAT`-/Scannerpromotion. |
| **Kùzu-W-Hint-Mapping und Sui-Detektoren**: W1–W10 plus W11-Mapping; P9 Public-Package-Entry-Visibility und P10 Feed/Generic-Type-Binding. P2.5-Record meldet, dass bestimmte Kùzu-Hints live passende Templates freischalten. | Das ist ein zusätzlicher, wertvoller Detector-/Routing-Schnitt, nicht vollständige Abnahme der 4 Maps / 6 Cartography-Layer / 5 Wissensstores / L0–L9 oder aller 8 Frameworks. W-Hit→Template-Map beweist allein weder semantisch vollständige Graphen noch unabhängige Replay-Findings. | Pro Detector gezielter source/package/checkpoint-bound vulnerability-vs-patched Move-Test; Descriptor-/AST- und bytecode digest parity; exact candidate generation, framework invocation, fork replay und output provenance; unavailable path fail-closed. P3 soll zuerst reale Caller/Writer/Reader ergänzen, keine bloßen Katalogzeilen vervielfachen. |
| **DualGraph-Persistenz**: atomisches `load/save`, Dry-run-/storage-isolation-Gates, Merge statt Neo4j-Refresh-Clobber; erfundener `::pool::liquidate`-Monetizer entfernt. | Das beseitigt konkret einen Placeholder-/Clobberpfad; Writer-Singleton, Konfliktauflösung, Upgrade/Stale-Invalidierung, Cross-Backend-Parität, Cold-Restart und Folgeauswahl bleiben eigene Abnahmefragen. Historische Python-Graph-/Memorybestände sind dabei zu bewahren und als Versionen/Mappings zu migrieren, nicht zu verwerfen. | Isolierte Kùzu/SQLite/Neo4j-Fixtures: zwei konkurrierende echte Kandidaten mergen ohne Verlust, Duplikat idempotent, crash-interruption liefert altes oder neues vollständiges Snapshot, Upgrade stale nur gebundene Kanten, Neustart-Reader sieht identische IDs; kontrollierte Graphänderung muss exakt die nächste Property-/Toolauswahl ändern. |
| **Telemetrie und Dimensionstrennung**: `:9090` benennt Kùzu L1 und L2 getrennt; fehlende Werte bleiben `NaN`; Security-P2.5-Record meldet live L1/L2 getrennte Werte und null Shadow-Finding-Zähler. | Null Finding-Zähler ist eine Zählung für den gemeldeten Scope/Zeitraum, nicht Null-Kandidaten global, und weder 8-Glieder-Loop noch full-loop/E3-Akzeptanz. Metriknamen, Query-Reader und Quelle müssen auf jedes Dashboardlabel abbildbar sein. | Golden-JSON + exporter/parser roundtrip für vorhanden/fehlend/NaN/Fehler; L1/L2-/DB-/VM-Labels distinct; Uhrzeit und Revision mitführen; kein unbekannter Readerwert als Null umdeuten. |

**Zusätzliche P3-Arbeit (anschlussfähig an den Antigravity-Cutover, keine zweite konkurrierende Implementation):** (1) frische `git status`, HEAD, Claims und `d560b58`-Diff prüfen; bisherige Dirty-/untracked Arbeit unangetastet lassen. (2) Im aktuellen P3-Auftrag die bereits genannten **Movy utility-FP-Filter, Kùzu L2 full-SHM plus W2/W11, `data/knowledge_stores`-JSONL-Node-Ingestion, Neo4j L3 Auto-Combo-Schema und Cognee-Hygiene** je als separates Paket mit genauem Code-Owner und Testfixture übernehmen. (3) Für jede Fähigkeit die existierende Architektur rückwärts-kompatibel anbinden: definierte Taxonomie-/Model-Version → validierte Eingabe → wirklicher Caller → deduplizierte Mission-/Tool-Entscheidung → genau ein Writer → typed readback → Neustart/Upgrade → nächste Auswahlverschiebung. (4) Root-Crates, frühere Python-Pipeline, Missions-/Wissenskataloge und Agentenänderungen nicht pauschal neu schreiben; zuerst API-/Schema-/ID-Adapter plus Alias-/Migrationstests und inventarisierten Rollback auf isolierten Kopien. (5) Nur nach bestandenem local gate, unabhängiger RO-Diffprüfung und getrennt autorisiertem Runtime-Owner VM-Schritte freigeben; Antigravity-Record oder dieser Plan ersetzen weder aktuellen Ownerclaim noch Betriebs-/Bug-bounty-Scope.

**P3-Lokalausf?hrung und unabh?ngiger Review (2026-11-20):**

| Umfang | Lokale Pr?fung | Ergebnis / Grenze |
|---|---|---|
| Bestehende P3-nahe Baseline | f?nf K?zu-, Knowledge-, Cognee- und Neo4j-Testmodule vor den neuen ?nderungen | 34 passed, 1 skipped; keine VM-/Live-Abnahme. |
| PrecisionLossOracle-Utility-Hilfsfunktion, Commit `69e163bea91e93cd420920fbaff642b060043498` | neun neue direkte Positiv-/Negativtests; danach volles K?zu-L0-L9-Testmodul | 9 passed, 7 deselected; volles Modul 16 passed; `git show --check` sauber. Ein unabh?ngiger Reviewer best?tigt nur die isolierte Hilfsfunktion: **kein Produktionscaller und kein nachgewiesener Rankingeffekt**. Strings statt typisierter Digests/Confidence und leere Fundstellen bleiben als Genauigkeitsrisiken offen; keine Finding-/Reward-Filterung behaupten. |


**Unabh?ngiger Review-Fix und erneute Tests:** Der Reviewer fand zwei falsey-alias fallback Risiken im Helper; behoben in `02441eee955e39635edf77726df6e4a1ad153c6f`: vorhandene `source_kind/source` und `detector/oracle` Aliase m?ssen einzeln g?ltig und konsistent sein, ein vorhandenes leeres `source_digest` kann nicht auf `package_digest` ausweichen. Erg?nzte Regressionen decken diese F?lle ab. Danach **22 PrecisionLossOracle-Utility-F?lle bestanden**; die f?nf P3-nahen Testmodule gemeinsam **56 passed, 1 skipped**. Reviewer best?tigte die Alias-Fixes per statischer Pr?fung; er hat selbst keine Tests ausgef?hrt. Produktionscaller/Ranking-Integration bleibt weiterhin offen und wird nicht als erledigt markiert.

| K?zu W2/W11, Commit `621cba47865c85a7474557a50560de1af681514d` | W2 echter Package-Upgrade/CONTAINS/Function/SharedObject-Pfad; W11 nur statischer `entry_or_public`-Hinweis; vollst?ndiges lokales K?zu-Modul | 11 passed, 5 deselected gezielt; 16 passed im gesamten Modul (7.13s); `git show --check` sauber. Kein VM-Cutover, kein W11-Finding; der aktuelle L2-Schema-Record enth?lt keine exakte `public(package)`-Visibility-Spalte. |

**Aktualisierung nach Abschluss des lokalen Ranking-Callers (`2026-11-20`):** `build_production_defi_priority_index()` wird bereits von `RealFrameworkRunner.prioritize_373k_production_targets()` aufgerufen und ?ber `ExecutorAgent.run_movy_concolic()` f?r lokale Zielauswahl gelesen. Commit `4249da8dd167af3c60b58beecec03d679189ff20` verbindet nun den digest-gebundenen Utility-Helper dort: ein passender Hint bekommt nur `-0.25` Rankingabzug; der Kandidat und `eval_vector_id` bleiben in `top_priority_targets`, es werden keine Witness-/Finding-/Reward-Felder ge?ndert. Neue isolierte Fixture zeigt Rangabstand exakt `0.25`, Erhalt der beiden Kandidaten und Utility-Grund. Nach Commit: **23 Utility-bezogene F?lle bestanden**, gesamter lokaler F?nf-Modul-P3-Satz **57 passed, 1 skipped in 76.30s**. Das verifiziert den lokalen Python-Rankingcaller und Fixtureverhalten, nicht den Antigravity-Runtime-Binary-/VM-Livepfad, keinen neuen nativen Findingeffekt und keine E2/E3-Akzeptanz. Falsch typisierte `source_digest`/`confidence` werden erhalten, nicht demotiert. Knowledge-Store JSONL?K?zu L2, Neo4j Auto-Combo und Cognee-Hygiene bleiben offen: der gepr?fte Store-Loader liest Codewissen/Laufzeitwissen, aber sein Graphwissen-Runner fragt K?zu L1 `kuzu_db`; der L2-Populator nimmt `MovePackageInfo`, nicht Store-JSONL, und die JSONL-Dateien allein belegen keine Shared-Object-/Oracle-Relationen.

**Modell-Schwarm-Check (2026-11-20):** Die lokal konfigurierte Foundry-Umgebung meldet Endpoint-Host `sdsdas.azure-api.net`, Modellname `model-router`; die Astra- und GLM-Keys wurden zuvor nicht in den Protected Secret Store ?bernommen. Ein einmaliger, nicht-sensitiver Smoke-Request an den konfigurierten Host scheiterte mit `getaddrinfo failed`; unabh?ngiger Windows-DNS-Check meldete f?r exakt `sdsdas.azure-api.net` NXDOMAIN. Die vom Nutzer genannten `ki.azure-api.net` und `ersin-6058-resource.services.ai.azure.com` l?sen dagegen auf, sind aber **nicht** der konfigurierte/local-authorized credential endpoint. Ich habe weder die vorhandene Key-Konfiguration umgebogen noch den Key an diese alternativen Hosts gesendet. Ergebnis: Astra-/GLM-/Sol-Schwarmkonsensus aktuell **nicht ausgef?hrt**; erneute Modellvergleiche erst bei passender gesch?tzter Credential-Bindung und best?tigtem Endpoint-Deployment. Offizielle Azure-Doku best?tigt: Deploymentname kommt im `model`-Feld; API-Key ist an die Ressource gebunden; v1-Aufruf erfolgt ?ber `/openai/v1/...` (Microsoft Learn, Endpoints und v1 API). Keine Schl?sselwerte werden in Dateien/Plan ?bernommen.

**Korpus- und Rankingwirkungs-Audit (direkter lokaler Scan, 2026-11-20):** `data/corpus/function_defect_eval_space_373740.jsonl.gz` wurde vollst?ndig dekomprimiert/JSON-geparst: **373.740 Zeilen; 0** mit `precision_loss_oracle_hint`, **0** mit `code_fingerprint`, **0** mit `package_digest`. Damit sind Helper, Priority-Index-Caller und synthetische Rangfixture getrennt zu bewerten: der lokale Index-Builder kann einen extra gelieferten passenden Hint um 0,25 zur?ckstufen, aber das vorhandene Standardkorpus erzeugt derzeit **keine einzige solche Demotion**. Im `ExecutorAgent.run_movy_concolic()` wird `top_priority_targets[0]` nur als Fallback gew?hlt, wenn `module_info.exposed_functions` leer ist; native Live-Dispatch startet danach paketweiten `movy sui static-analysis -l <package_path>`, nicht die gew?hlte Funktion. Daher ist ein indirekter lokaler Zielvorschlag-Call vorhanden, aber kein nachgewiesener aktueller nativer Ranking-Effekt oder ?nderung einer Findingentscheidung.

Der unabh?ngige Review von `4249da8` und Folgepatchen akzeptiert die Hilfsfunktion nach statischer Pr?fung nur als **begrenzten Ranking-Heuristik-Schnitt**. JSON-Zeile + gleiches JSON-Hint liefern keine unabh?ngige/unknackbare Digest-Provenienz; ein Produzent kann beide Werte konsistent f?lschen. Der Score-Abzug bleibt nichtdestruktiv f?r diese Berechnung (Kandidat/Eval-ID bleiben), kann aber den Platz innerhalb abgeschnittenen top-K ?ndern. Best?tigung/Replays/Confidence-Flags kommen ebenfalls aus derselben untrusted JSON-Zeile. Darum: keine ?cryptographic digest binding?, ?Utility-FP Finding Gate?, Livewirkung oder Source-authentifizierte Metrik claimen. Reale Akzeptanz braucht versioniertes Eingabeschema + Producer, der Digest aus dem tats?chlichen Paket/Code neu berechnet und getrennt attestiert, Fixture f?r das ingestierte Korpusformat, Top-K-Grenzfall-/Ablationstest und danach einen sichtbaren tats?chlichen Auswahl-/Execution-Trace. Das konkrete Helper-Risiko f?r falsy Alias-Fallbacks wurde inzwischen behoben und durch Negativf?lle abgesichert; der eng begrenzte historische Reviewer-R?cklauf, der jene beiden Byp?sse nannte, bezog sich auf den davorliegenden uncommitted Zwischenstand `745b275`.

**Fortschrittsregel:** P2/P2.5 sind laut Antigravity-Commitkette abgeschlossen und dürfen nicht als offene Neubaupakete wiederholt werden. P3 ist der aktuelle Hand-off, aber nur nach frischer Eigentümer-/Diff-Prüfung. Die historische Projektabnahme bleibt `core_loop_accepted=true`, `full_loop_accepted=false`; weder die P2.5-Erfolgsmeldung noch die erweiterte Planbeschreibung setzt den offenen E3-Nachweis herauf.

**Sicherer nächster Review-Schnitt für P2.5/P3:** Die früher überlebenden Module/Crates unverändert bewahren; an einem eingefrorenen Commit/Hash den kompletten tatsächlichen Caller `Graph/Domain/Memory -> Property/Oracle -> Movy/SMT/Prover -> PARALLAX -> Decision-ID -> SQLite/Sophia/Cognee/Graph -> Folgeauswahl` mit einem positiven und einem gepatchten negativen Target belegen. `W1–W10` sind Pfadprädikate, nicht Workerlabels. Übernommene `verified`/`bounty`-Archivbegriffe erst nach nativer Messung und autorisiertem Scope freigeben; keine Worker-/DB-Mutation, kein Deploy und keine Beweispromotion aus Plan-/Katalogdaten.

#### 31.16.9 Integrierter Ged?chtnis- und Funktionswiederherstellungsplan (quellen- und revisionsgebunden, 20.11.2026)

**Ein Plan, nicht ein zweiter Dispatch:** Dieser Abschnitt b?ndelt Master ?25/?48, Hub-Aufgabenrouting, V13-Kernabnahme, V14-P0?P2.5, PRE_REVERT-/Vault-Daten und die vier unabh?ngigen Source-Reviews bei lokalem HEAD `99ce20f5159ed1deb86dbf113e3743812fae894b`. Der einzige aktuelle Ausf?hrungszeiger bleibt `docs/coordination.json#/current_execution` (P3 an ARGON); `docs/progress.json#/acceptance` meldet `core_loop_accepted=true`, `full_loop_accepted=false`, Framework-Erweiterungen incomplete. Der Master und fr?he Backups enthalten tats?chlich aufgerufene Python-Koordination/Cartography/Sophia/Cognee/Graphnosis/PUMA und Rust-Crates, aber keinen revisionsgleichen Beweis f?r den aktuellen VM-Prozess. Keine historischen Funktionen l?schen oder neu erfinden, um einen Teilfix als Gesamtsystem auszugeben. Jede Zeile unten verlangt Quelle und Code/Runtime als **getrennte** Belege; Stand auf VM wurde in diesem read-only Planabgleich nicht frisch abgerufen.

| Unverwechselbare Achse | Erhaltener Bestand und heute committed erreichter Caller | Fehlende Verbindung, Eigent?mer und minimale Abnahme |
|---|---|---|
| **Identit?t/Taxonomie/Triple** | Master ?3/?25/?48; `src/sui_audit_workflow/triplet_matrix_and_control.py` hat Reconciliation f?r 30 A?F-Klassen und die vom 24er-Diagramm abweichenden 13/10/7 Rollen. PRE_REVERT 485 SQLite-Kombis (97/386/2), 796 exportierte Missionsknoten und 373.740 Funktions-Klassen-Zeilen sind getrennte Populationen. Aktuelles `search_planner.rs` h?lt Tier 2/3 teilweise als 300/400 und seed-basierten Cap. | **Taxonomie-/Search-Owner**: `MacroRole16`, `DefectClass30`, `DefectTriple3D` (Producer?Propagator?Monetizer), `Mission4D` (Version/Integration/Legacy), Protokollpfad und WorkerInstance als versionierte IDs mit expliziten Alias-Migrationsfixtures. `triplet1/2` sind alte Kampagnen-/Worker-Labels, keine 3-Protokoll-Pflicht; Single-Target bleibt erlaubt. Positiv-/Negativtests f?r 30 IDs, verschiedene Klassentaxonomien, Upgrades und keine cross-target Fallbacks. |
| **Vier semantische Karten / zwei Graphen / sechs Kartografieschichten** | PRE_REVERT `ASIArchSwarmCoordinator.execute_phase_shifted_audit()` ruft `MathematicalCartographer.build_four_maps()` tats?chlich auf; heutiges `cartography_and_4maps.py` projiziert Map-3/4-Hints unter Hash-Gate nach K?zu L1. ProtocolGraph und ExecutionGraph bleiben typisierte Perspektiven; der archivierte Python-Move-Extraktor war regexbasiert. K?zu L2 besitzt separate VM-Schema-/Hintpfade, Neo4j L3 weitere Projektionen. | **Graph-Owner**: auf identischem target/package/code digest/checkpoint: Parser-/Bytecode-Quelle?typisierte `calls/reads/writes/guard`-Kante mit Richtungs-/Objekt-ID?Property/Seed-?nderung?native Ausf?hrung?persistierte Graphprojektion?Readback/Kaltstart/Upgrade-Invalidierung. Tests in isolierter DB; regexbasierte Symbolsuche nicht AST/CFG/DFG nennen. K?zu L1 `kuzu_db`, VM L2 `kuzu_l2_db`, Alt-`kuzu_cpg.db` und Jetson-K?zu niemals gleichsetzen. |
| **W1?W10 und W11** | Master beschreibt W1?W10 als **zehn Graphpr?dikate**, nicht zehn Worker. P2.5 mappt W1_..W10_/W11 in Rust auf Templates; P3 `621cba4` pr?fte lokal W2-Upgrade?CONTAINS?Function?SharedObject und W11 `is_entry_or_public` als `static_structural_hint` (Testmodul 16 passed). | **L2/Invariant-Owner**: W2/W11 muss auf echte Paket-/Funktions-/Versionsdaten und nicht blo?en Namen zur?ckf?hren. W11 ist **keine** exakte `public(package)`-Visibility-Verifikation, da L2-Schema keine entsprechende Spalte hat; P9 ben?tigt Source-/Bytecode-Visibility und patched-negative Testpaar. `hits[:50]` ist nur Ausgabegrenze; full-SHM und Query-Fehler m?ssen mit `hit_count`, Provenienz und fail-closed Reader belegt werden. |
| **F?nf Wissensklassen / vier Memorymechanismen** | `data/knowledge_stores/{doku,code,laufzeit,verifikation,graph}wissen` hat heute getrennte Manifeste; PRE_REVERT-Snapshot hatte 0/5 gef?llte Verzeichnisse, der Katalog aber eingebettete Projektionen. `CodewissenStore.query_module()` liest Modul-/Funktions-JSONL, `LaufzeitwissenStore.get_tool_stats()` Telemetrie; `GraphwissenStore` fragt ?ber `RealFrameworkRunner` K?zu **L1**, nicht L2. Sophia 6-Tupel-Negativcache und Cognee-Penalties sind eigenst?ndige Writer/Reader. Graphnosis/PUMA-Dateipr?senz ist kein Hot-Path-Beleg. | **Knowledge-/Memory-Owner**: erst Read-only Manifest-Hash/Schemacheck; Codewissen-JSONL per `module.node_id -> function.module_id` in isoliertes L2-`MovePackageInfo`-Fixture ?berf?hren. Modul-/Funktionsdaten liefern **nicht** automatisch SharedObject-/Oracle-/Causal-Kanten oder Findings. `verifikationswissen` bleibt unter `load_approved_records` Human-/Cloud-Review-Gate und wird nicht aus JSONL freigeschaltet. Event/Artefakt?ein autoritativer Writer?idempotente Projektionen?Readback/Restart/Upgrade?Folgeauswahl testen, ohne Original-DB zu ?ffnen oder zu bereinigen. |
| **Strategie-/Tool-UCB, Zeit und Bayesian Gate** | PRE_REVERT hatte Python-Strategiebandit mit f?nf Armen und separaten Rust-Tool-UCB; aktueller Rust `scheduler.rs` definiert **sechs** Level-1-Familien (inkl. `single_property_direct`) und Level-2-ToolArm. `main.rs:938?969` wendet Strategie-Keywords auf Missionen an; `:1268?1328` w?hlt Werkzeugarm. FiveWindow `SignedU256`, legal-transition Markov/MAP-Elites und Two-Witness-Bayes werden im Controller aufgerufen. Das sind Codepfade, nicht kalibrierte Erfolgsraten. | **Scheduler/Math-Owner**: pro Entscheid `mission_decision_id -> strategy_selection -> tool_decision_id -> exact pending tool -> native outcome`. Nur frische target/package/**run**/metric-schema-gebundene Edge-Highwater-Deltas und grounded erstmalige Widerlegung; Timeout/NA/Ungrounded/SAT allein 0 Pull/Reward. Atomare SQLite State+History oder gepr?fte Outbox und Cross-Store-Join zu Event/BI/Sophia/Cognee nach Restart. 93,46%-Gate, Poisson und ROI nur nach gelabeltem chronologischen Holdout plus Abh?ngigkeitsmodell, keine zwei korrelierten Solver als unabh?ngige wirtschaftliche Zeugen. |
| **Frameworkf?higkeiten und Gates** | Die historischen acht Rollen und sp?tere zehn Registry-Eintr?ge sind verschiedene Taxonomien. Aktueller Daemon selektiert `ToolArm` in `main.rs:1290?1327`, f?hrt `main.rs:1633?2292` ?ber native Bridges aus und baut eigene `ExecutionEvent`/`NormalizedResult` (`:2503?2935`). Der generische `UnifiedFrameworkController::normalize_output()` ist kein belegter Daemon-Caller. Movy, Prover/Boogie, Z3/cvc5, Revela, MoveScanner, Skry, Knowdit und PARALLAX liefern getrennte Klassen; Certora/CVLM und ItyFuzz sind laut Acceptance nicht vollst?ndig verf?gbar. | **Framework-/Evidence-Owner**: pro Arm gleiche Mission/Revision/Property, tats?chlicher CLI-Aufruf und *semantisches* Ergebnis (success/fail/abort/unknown/error), target-bound Witness/BCS PTB, PARALLAX-Effects, unabh?ngige positive und gepatchte negative Referenz. Scanner/regex/Decompilation/`sat` nur Kandidaten; A Scope/Auth ? B kalibrierte unabh?ngige Zeugen ? D native zustandsgebundene Reproduktion ? C eigenst?ndige wirtschaftliche Bewertung. E2 <=$100 ist kein FP; E3-Bounty/Disclosure nur in autorisiertem Programmscope. |
| **PrecisionLossOracle P3-Rangheuristik** | `69e163b`,`02441ee`,`4249da8`,`729a481`: lokaler JSONL-Priority-Index kann synthetischen, zeilenintern digest-gleichen Low-confidence-Hint um 0,25 im Rang senken und beh?lt Kandidat/Eval-ID. Direkter Scan: 373.740 Korpuszeilen, **0** `precision_loss_oracle_hint`, `code_fingerprint`, `package_digest`; lokale f?nf Testmodule 57 passed/1 skipped. Der Python Executor nutzt das Ranking nur als Fallback bei leerer `exposed_functions` und startet paketweite Movy-Analyse. | **P3-Owner**: korpusproduzierender, unabh?ngig digest-verifizierter Hint plus Inputschema; Top-K-Grenzfall sch?tzt wertvolle Kandidaten; native Funktionseingabe/Toolentscheidung aus kontrollierter Perturbation messen. Gegenw?rtige `-0.25`-Fixture ist kein Live-FP-Filter, kein Reward-/Finding-Gate und keine kryptographische Provenienz. |

**Revisions- und Freigabe-Leiter (nicht parallel alles deployen):**
1. `HEAD`, Branch, exakte Dirty-Diffs und `docs/coordination.json` pr?fen; aktuelle VM-Checkout-/Binary-/PID-/Worker-/DB-IDs nur lesend messen. Historische V13-V14- und Backupzust?nde datiert behalten. Pro Datei/Store genau ein Owner, Codex `:9101` und W1-Migration nicht ?bernehmen.
2. Original-/Backup-Python-APIs und Rust-Kernel pro F?higkeit an die aktuellen Typen/IDs anbinden, statt Crates anhand einer Zielzahl zu l?schen. Die PRE_REVERT `run_full_benchmark()`-, `reset_existing`-, `DROP`- und WAL-Quarant?nepfade sind **nicht** automatisch read-only; Originaldaten nie als Testfixture starten. Isolierte Kopie + kollisionsfreien, versionierten ID-/Schemaadapter f?r Triple/Missions/Knowledge zuerst.
3. P3 dateidisjunkt schlie?en: echter Movy Hint-Producer/Consumer, L2-JSONL-Ingest **nur** f?r durch Daten belegte Nodes, L2 full-SHM/W2/W11 mit Revisionsbindung, Neo4j-L3 Auto-Combo-Writer/MERGE-Readback und Cognee-Deduplikation. Jeder Teil: positive und negative isolierte Fixture, Fehlerpfad, Reviewer, Commit, Artefakt. Fehlende Edge-Quellen bleiben `unknown`, nicht synthetische `verified`-Kanten.
4. Ein vollst?ndiger Acht-Glieder-Trace f?r dieselbe Mission, Eigenschaft und Digest ?ber native Movy/SMT/Prover/Replayer, Evidence-Gate, Writer, Readback und n?chste Entscheidung. Kaltstart, Upgrade, Double delivery und unavailable backend; getrennte E2/E3-Reportfelder. `core_loop_accepted` nicht r?ckwirkend als full-loop deklarieren.
5. Nur nach unabh?ngiger Code-/Evidenzpr?fung, gesichertem produktivem Writerstatus, konsistentem Backup und isoliertem Restore-Test sowie Runtime-Owner-Claim VM-Build/Cutover. VM-Testresultat z?hlt erst mit exaktem Source/build/install/running SHA, Command/Exit *und* semantischem Status. Baseline vs. neue kombinierte Auswahl bei gleichen Seeds/Zielen/CPU/RAM/Zeit; Effizienz nur mit budgetgleicher Ablation/Unsicherheit berichten.

**Modell-/Credential-Grenze zum Auftrag:** `SHADOW_ASTRA_API_KEY`, `SHADOW_GLM_API_KEY` und ein weiterer Azure-Key sind als **gesch?tzte** OpenClaw-Store-Eintr?ge mit einzelnen Hostbindungen vorhanden; Werte wurden weder hier noch im Repo gespeichert. Gateway-Exec bekommt derzeit keine Sentinel-/Proxy-Variablen, `secrets.egressProxy` ist in der aktuell gelesenen Gateway-Konfiguration nicht aktiviert; daher wurde **kein** direkter Astra-/GLM-Schwarmaufruf ausgef?hrt. Der Nutzer w?hlte die Operator-Freigabe f?r den Proxy; bis ein zust?ndiger Operator ?ber ein unterst?tztes Konfigurationstool Proxy/Hostliste aktiviert und beaufsichtigt neu startet, keine Klartext- oder Native-Shell-Fallback-Keys und kein erfundener Konsensus. Lokal ist zus?tzlich `AZURE_FOUNDRY_ENDPOINT` auf einen nicht aufl?sbaren Host gebunden, nicht auf die vom Nutzer genannten Endpunkte. Offizielle Azure-v1-Doku bindet `model` an Deploymentnamen und empfiehlt ressourcengebundene Schl?ssel. Das ist eine Integrations-/Operator-Abh?ngigkeit, kein Fehlen der historischen Architektur.

**Offen/kein Nachweis:** Der 31-seitige Audit-PDF ist bildbasiert; seine vorhandene Markdown-Kopie wurde als historische Quelle zugeordnet, aber **keine PDF-OCR** durchgef?hrt. Kein aktueller VM-P3-Lauf, kein neuer E3-Fund, keine unabh?ngige Modellablationsrate, keine vollst?ndige Cloud-/Jetson-/PC-Parit?t und kein Runtimebeleg f?r alle acht Frameworks aus dieser Planrevision. Alle Zahlen/Marker ben?tigen Source-Datei+Stand und Implementierungsartefakt separat; `git diff --check`, UTF-8/JSON- und Linkpr?fungen sind vor Commit auszuf?hren. Das bestehende ?31.16.8/P2.5-Material bleibt erhalten.



### 31.16.10 Aktueller Read-only VM-Snapshot und P3-Gesamtfunktions-Triage (`2026-11-20`, Beobachtung 17:09?17:16 UTC)

**Einordnung und Autorit?t.** Der einzige Dispatch bleibt `docs/coordination.json#/current_execution` (`C-V13-COOPERATIVE-LOOP-20261119`, Stand 03:15 CET): Branch `feat/movy-01-06-integration`, V13-Basis `d34bcd9`, n?chster Owner ARGON/P3; Codex beh?lt `:9101`, W1 bleibt bei GitHub Copilot. Der lokale Desktop-HEAD ist inzwischen `bd411f84570cc6a633fd7201fe996f6085e95c29`, Branch `feat/movy-01-06-integration`, mit dirty/untracked Arbeit. Der VM-Servicepfad war `/mnt/disks/shadow-data/Shadow1`, dessen Checkout `a1a0df417b7eedc99553ff2125047e83d785d071` ebenfalls dirty ist. Diese drei Revisionen/Artefaktgruppen sind **nicht** als ein verifizierter Build zu behandeln. Der VM-Audit war lesend; keine Builds, Tests, Writes oder Service?nderungen wurden ausgef?hrt. Der unabh?ngige Reviewer pr?fte den Snapshot samt Dispatch/Progress, f?hrte aber keine VM-Abfrage aus.

**Frische VM-Beobachtung (nur der genannten Zeitstempel; nicht V13-19.11-Livewerte fortschreiben):** `shadow-control`, Projekt `shadow-511912`, Zone `europe-west3-a` war `RUNNING`; SSH/IAP auf den Servicepfad gelang. Acht abgefragte Dienste ? Controller, Movy-Orchestrator, Movy-Engine, Telemetrie, Ops-Watchdog, Prometheus-Exporter und zwei Sui-Fork-Units ? meldeten `active`; Controller PID `3630782` und Orchestrator PID `1655664` hatten `NRestarts=0`. Fork-Units meldeten CP `339738000` (`:9002`) und `341905794` (`:9005`). Im begrenzten `ps`-Ausschnitt waren zw?lf `movy sui fuzz`-Prozesse sichtbar. Dies beweist aktive Prozesse/Dienste zum Stichprobenzeitpunkt, **nicht** zw?lf frische, korrekte oder findings-produzierende Ziele.

| Live-Ausschnitt, 2026-11-20 17:09?17:16 UTC | Ergebnis und Interpretation |
|---|---|
| Installierte Binaries | `/usr/local/bin/shadow-rust-controller` SHA-256 `6039991fcab6ef82367d6c0fc269c2907b1c30dbc7a2600f46a9838be546de07`; `/usr/local/bin/movy` `68572844e7d59af46ab10f71ad2620cf7855fdc1637fde2c04b0f622cd3f8452`; `/usr/local/bin/sui-fork-real` `0e0e0948450b7b77bc89808aaa1c7d9295932b65163bf02beec5f13a861b8108`. Diese Laufhashes stimmen nicht mit dem im `progress.json` datierten V13-Movy-Hash `7bf3c827...` ?berein; Controllerhash entspricht dem dortigen Controllerpr?fix `6039991f...`. Ein Hash ist noch keine Quell-/Buildreproduzierbarkeit. Wegen dirty VM-Checkout und fehlendem vollst?ndigen Patch-/Buildmanifest ist weder der konkrete Bin?r?Quell-Diff noch die Gleichheit mit Desktop-HEAD belegt. |
| Movy-Aktivit?t | Sechs `eval.jsonl`-Streams waren frisch: `cetus_clmm` 17:16Z/1,475,302 B; `deepbook` 17:16Z/2,016,546 B; `scallop_protocol` 17:16Z/9,957,414 B; `x_oracle` 17:16Z/32,862,661 B; `w9_clmm_hydrated` 17:15Z/997,902 B; `w10_orderbook_hydrated` 17:15Z/2,163,273 B. Mtime/Gr??e belegen neue Ausgabe, nicht Recordqualit?t, Digestbindung, Coverage-Delta oder echte Mainnet-Zielausf?hrung. |
| Crash-/Replay-Kandidaten | W9 `crashes/0.json` 8,176 B, mtime 2026-11-18 02:32:05Z, SHA-256 `298f866f613026175620a59d9794b095306272d868e883ab153f4bc2ae343db3`; W9 `crashes/1.json` 8,085 B, mtime 2026-11-19 11:50:38Z, SHA-256 `6f64594f2c292aa13d6e959dd9e8583e3b2cfd047bf1a2b01e63b120ca34465b`. W10 `verified_crashes_vault.jsonl` leer (0 B, 2026-11-18 22:45:49Z). Im begrenzten `movy_runs`-Suchumfang keine Namen mit `*replay*` oder `*abort*` gefunden; daraus folgt keine globale Abwesenheit. W9-Dateien bleiben Kandidaten: unabh?ngiges Replay und Package/Checkpoint/Digest-Binding sind nicht erfolgt. |
| Framework-/Runner-Telemetrie | Live-`execution_events.jsonl` erhielt bis 17:16Z neue Records. Bounded tail: `Movy_Concolic` exit 101, `Failed`, `NotApplicable`, kein Witness, Reward 0; `Movy_Fuzzer` exit 0, aber `Inconclusive`, kein Witness, Reward 0; `Revela_Decompiler` exit 0, `NotApplicable`, null Instructions, kein Witness. Weitere Stichprobe: Skry `Inconclusive`, Prover `ToolError`/exit 1. Damit ist direkt belegt, dass Exit 0 nicht Erfolg/Finding bedeutet und dass Frameworks gemischte Resultate liefern. |
| UCB/Reward | Read-only SQLite-Abfrage des tats?chlich verwendeten `data/memory/asi_arch_memory.db::strategy_bandit_history`: 2,562 Zeilen, 232 positive raw-reward rows, Summe 171.85234. Positiv beobachtet: Movy Concolic 133/410 (98.75), Movy Fuzzer 2/395 (0.35234), Sui Move Prover 86/294 (64.5), Z3/cvc5 11/90 (8.25). In diesem Sample keine positiven Raw-Rewards f?r Certora, Knowdit, MoveScanner, PARALLAX, Revela oder Skry. Gesamtdatei enthielt Tokenz?hlungen u.a. CounterexampleFound 727 und Verified 278; die Tokenzahlen sind weder deduplizierte Missionszahlen noch verifizierte/korrelierte Einzelereignisse. Positive Reward-Rows beweisen **nicht** Grounding, fundierte Widerlegung, konsistente ExecutionEvent-/SQLite-Korrelation oder bessere n?chste Auswahl. Zeitfenster/Run-Join wurde nicht hergestellt. |
| Graph/Memory | Dieser Live-Snapshot hat keinen 8-Glieder-Graph-/Memory-Trace hergestellt: kein gleicher target+digest+checkpoint von Wissenseingabe ?ber Property/Toolauswahl bis Writer/Reader/Restart/Folgeauswahl. Graph-, Sophia-, Cognee- und Neo4j-Readback/Wirkung daher f?r diesen Snapshot **nicht verifiziert**. Der Audit lie? Originalstores unangetastet. |

**V13/V14 und Beleggrenzen.** `docs/progress.json#/acceptance` bindet V13 an `d34bcd9`/19.11: `core_loop_accepted=true`, `full_loop_accepted=false`; Framework-Extensions waren dort explizit `incomplete` (Certora nicht verf?gbar, ItyFuzz `UNKNOWN_VERSION`). Der neuere P2.5-Record im `state_pointer` berichtet P2.5 als erledigt, P3 als n?chstes. Das heutige VM-Sample zeigt echte zus?tzliche Aktivit?t und mehrere semantisch nicht erfolgreiche Frameworkausgaben; es ersetzt weder den V13 kontrollierten 10-Szenarien-Abnahmelauf noch belegt es vollst?ndige Frameworkabnahme oder E3. V13- und V14-Reports bleiben revisions-/zeitgebundene Aktenlage; diesen Snapshot nicht r?ckwirkend in deren Testzahlen einrechnen.

**Plan f?r die Ausf?hrung nach dem Snapshot (Dispatch/Owner unver?ndert):**
1. **Beleg-/Quellbindung zuerst, read-only.** Den existierenden VM-Servicequellbaum `/mnt/disks/shadow-data/Shadow1` mit branch/HEAD und vollst?ndigem dirty diff fingerprint dokumentieren; installed hashes, unit `ExecStart`/venv/config, build metadata/commit and source hashes f?r Controller/Movy/Fork nach M?glichkeit zuordnen. Gegen Desktop-`bd411f8` und V13-`d34bcd9` vergleichen. Bis zur Bindung Releases/Tests immer als getrennte Baselines benennen; nicht deployen.
2. **Framework-Matrix aus bestehenden Artefakten herstellen.** F?r jeden Arm getrennt (Movy Fuzzer, Movy Concolic, Sui Prover/Boogie, Z3, cvc5, Revela, MoveScanner, Skry, Knowdit, PARALLAX) dieselbe Mission/Property soweit vorhanden, genaue Run-ID, Exitcode **und** semantischer Status, target/package digest, checkpoint, witness/candidate, Gate A/B/D/E2/E3, output path/mtime/hash erfassen. `Verified`-Token-/Crashdatei nicht als Fund z?hlen, bevor target binding, unabh?ngige Belege und Replayeffekte stimmen. PARALLAX nur mit konkreter BCS-PTB/Simulationseffekten werten; fehlendes/timeout/unknown bleibt unknown.
3. **UCB/Memory/Graph causal join.** In read-only Kopien/Queries Missions-/Toolauswahl, raw+measured Reward, execution event, Feedbackwriter, bandit history/state, Sophia mission key, Cognee job/event, DualGraph/Neo4j/K?zu IDs nach Run-ID/Target/Digest/Zeitfenster korrelieren. Erst Reward-Gates beurteilen (NA/Ungrounded/timeout/unavailable d?rfen keinen falschen Pull erhalten), dann pr?fen ob persistierte Episode/Graphrelation nach Restart gelesen wurde und eine konkrete Folgeauswahl ?ndert. Read-only Stichprobe zeigt derzeit positives Gesamtfeedback ohne diese Kausalzuordnung.
4. **P3 in vorhandener Reihenfolge und Ownergrenzen.** ARGON bleibt P3-Owner: utility helper producer + echter native caller (bestehender Korpus hatte lokal 0 passende Hint-/Digestfelder; kein ranking effect daraus folgern); isolierte Knowledge-JSONL?KuzuL2-Adapterfixture nur wo Quelle belegte Kanten hergibt; L2 W2/W11/full-SHM/`hits[:50]`/upgrade trace; danach Neo4j-L3 auto-combo schema/merge/readback und Cognee dedup/idempotency. Nie aus Modul-/Funktions-JSONL SharedObject-/Oracle-Kanten oder Finding-Evidence erfinden. Den verifier-loader/Human/Cloud approval gate erhalten. Unabh?ngiger Reviewer pr?ft eingefrorenen Patch.
5. **Erst nach separat beanspruchter Runtime-Abnahme.** Keine Tests/Builds/Deploys auf laufender VM als Teil des Read-only-Snapshots. Runtime-Owner beansprucht exakt betroffene Pfade, sichert/pr?ft Kopie und rollback, l?sst einen Build-Owner bauen, pr?ft einen Worker/Job isoliert und liefert Source/build/install/running SHA plus semantische positive/gepatchte-negative Regressionen. Danach vollst?ndige Wiederaufnahme-/Cold-start-/Upgrade-Tests und achtgliedriger Trace; Acceptance-Felder nur ?ber bestehende Autorit?t ?ndern. Vollst?ndige `full_loop_accepted` bleibt false, bis dessen bestehende E3-Bedingungen unabh?ngig erf?llt sind.

**Safety-/Arbeitsbaumgrenze:** Keine ?nderung an VM-Dateien, laufenden Workern/Services, DBs, Crash-Artefakten oder Backups. Root-Redirect-L?schungen, overige dirty/untracked Dateien sowie Nutzer-/Fremdagenten-Claims unangetastet lassen. Dieser Eintrag aktualisiert keine acceptance- oder dispatch-Werte und ist kein Deploy-Auftrag.



### 31.16.12 Pr?zisierung: Suchpopulationen, Archivbest?nde und kognitive Restore-Reihenfolge (20.11.2026)

**Die 20.000?30-Zahl war ein Beispiel f?r Gr??enordnung/Lastplanung, kein Startauftrag und kein universeller Kreuzprodukt-Generator.** Sie darf weder 600.000 implizite On-Chain-Runs ausl?sen noch mit einer Kampagnenzahl verwechselt werden. Gleiches gilt f?r die verschiedenen Master-/Korpuswerte. Der Nutzerhinweis ?737k BigQuery-Datenbanken? wird als Verweis auf die dokumentierte 737k-Projektion/Bestandssumme verstanden, nicht als Behauptung von 737.000 separaten BigQuery-Datenbanken. BigQuery-Tables/Rows, Function?Defect-Eval-Zeilen, Missions-/Triplet-R?ume, Tier-Kataloge und worker/run-records sind unterschiedliche Einheiten.

| Population/Asset | Pr?zise vorhandene Definition in Quellen | Nicht behaupten |
|---|---|---|
| **737.280** | Master ?27.3 beschreibt `4.096 ? 180 = 737.280` als historische 4D-MAP-Elites/Multi-Sektor-Projektion. | Keine heutige BigQuery-Tabellenzahl, kein VM-Runcount, kein vollst?ndiger exportierter Echtzeit-Missionsraum. |
| **4.096** | Historische Quellen unterscheiden nicht sauber: einmal 12-bit/2^12 orthogonale Basiszust?nde, an anderer Stelle `16^3` geordnete Makrorollen-Triple. Diese Definition ist in den Alttexten konfliktbehaftet. | Keine einzelne unstrittig definierte heutige Ausf?hrungsmenge; vor Verwendung `model_id`/Dimensionen/Mapping festlegen. |
| **4.060** | Ungeordnete Defektklassenkombinationen `C(30,3)`. | Nicht das gleiche wie 4.096 geordnete Tripelzust?nde oder 373k Function-Class-Zeilen. |
| **373.740** | Lokales gzip JSONL `function_defect_eval_space_373740.jsonl.gz`: historisch 12.458 Function IDs ? 30 Defect IDs; separate konkrete Korpuspopulation. | Nicht 373.520, nicht 737.280, keine Zahl nativer Runs und keine Garantie, dass jede Zeile live gerankt/ausgef?hrt wird. Der 20.11. Utility-Scan dieses Korpus fand 0 passende PrecisionLoss-Hint/Digest-Spalten. |
| **373.520** | Historischer `4.060 ? 92` Evaluationsraum in anderen Quellen. | Nicht derselbe Inputkorpus wie 373.740. |
| **796** | Historische Tier-/Missionprojektion `96 + 300 + 400`; anderer Missionsraum. Alt-Backups enthalten au?erdem 796 `MissionNode`-Records, die gez?hlt, aber nicht dadurch ausgef?hrt oder aktuell. | Keine Fundzahl, kein aktueller Queueumfang und nicht automatisch dieselbe Membership wie Neo4j `MissionTripletNode`. |
| **485** | Lokale historische SQLite-Combo-Archetypen; Backupmanifest weist im Neo4j-Export 485 `MultiDefectComboNode`-Labels aus. | Nicht 796 Missionen und kein nachgewiesener Live-Planner-Input pro VM-Entscheid. |
| **BigQuery-Manifest (`2026-11-08` Snapshot)** | `data/cloud_results_backup/MANIFEST.json` meldet f?r genau diesen lokalen Archivsnapshot 97 Tabellen-Exporte, 57.180 exportierte Zeilen, 72.318.077 Bytes. Einzelne Entries haben separate Hashes/Fehlerst?nde. Master-/Nov-Reports f?hren sp?tere oder andere BigQuery-Inventare mit anderen Zahlen. | Kein aktueller BigQuery-Inhalt, keine Live-Lese-/Writer-Parit?t und keine Aussage ?737k Datenbanken?. Bei Count-Abweichungen Snapshotdatum, Quelle und Einheit nennen. |
| **Graph-/Memory-Archive** | Dasselbe Manifest listet historisch SQLite `asi_arch_memory.db`, `cognee_feedback.json`, `graphnosis.gai`, `kuzu_db`, `kuzu_cpg.db`, Neo4j-Label-/Relationship-Exports und Cosmos-Mirror-Layer. Lokal sind heute f?nf `data/knowledge_stores`-Ordner vorhanden, jeweils mit Dateien (Code 4, Doku 4, Graph 3, Laufzeit 5, Verifikation 15); das ist im Unterschied zum PRE_REVERT-Snapshot `0/5`, aber noch kein End-to-End-Callerbeleg. | Nicht zusammenlegen, ersetzen oder pauschal ?restoren?; Snapshotdates/Hashes weichen teils ab. Kuzu L1, VM L2, `kuzu_cpg.db`, Jetson Edge-Kuzu und Neo4j bleiben verschiedene Quellen mit eigenen Writer-/Reader-/Versionvertr?gen. |
| **Sophia / Cognee / Graphnosis / Neo4j / Jetson / PC / Buckets** | Alte Agenten-/Vault-/Backup-Audits melden Best?nde auf Desktop-Backups, GCS/Buckets, PC Neo4j und Jetson; historisches `data/cloud_results_backup` enth?lt zus?tzlich einen Jetson-/PC-Statusbericht. Der Read-only VM-Snapshot vom 20.11. belegt die SQLite Sophia/Cognee-Z?hler und zwei UCB-Readback-Paare, jedoch keinen gesamten Archiv- oder Remote-Store-Restore. | Existenz, Archivmanifest oder ?online?-Status ist weder aktueller Content-Hash noch konsistente Sicherung, zugelassener Datenzugriff, live erreichter Reader oder einheitlicher Sofort-restore. Nicht aus Berichttext allein gro?e DBs/Buckets kopieren oder ?ber Live-Writer importieren. |

**Besserer, vollst?ndigerer Ausf?hrungsplan ? Bestand erhalten, adaptive Suche ohne Triplet-Zwang:**

**R0 ? Evidenz-/Ownership-Freeze (read-only, jetzt):** Halte drei Baselines getrennt fest: Desktop `feat/movy-01-06-integration` @ `bd411f8` (dirty), aktive VM-Source @ `a1a0df4` (dirty; 20.11 17:09?17:40Z Beobachtungsfenster), V13 Cutover @ `d34bcd9` (19.11 datiert). Alle Root-/Docs-/Vault-/Bucket-/PC-/Jetson-Inputs bekommen snapshot timestamp, native path/resource, manifest-vs-actual SHA, reader permissions and owner. Speichere nichts zur?ck in produktive Store. Unklare/hash-mismatched Eintr?ge als `unknown/needs-restore-review` quarant?nisieren; kein destruktives L?schen/Resync.

**R1 ? Wiederherstellungsinventar je Speicherrolle (read-only zun?chst, danach isolierte Kopie):** F?r jede Quelle (local Desktop, VM, GCS bucket exports, BigQuery export sets, Spanner/Cosmos projections, PC Neo4j, Jetson K?zu/Graphnosis/Sophia/Cognee/PUMA) erfasse Schema/Version, row/node/edge count plus Datei-/DB-Hash, timestamp, checkpoint/source digest, writer lock/state, sync/delta cursor, secrets/license boundary. Dann auf Scratch-/Snapshotkopien die Backups parsen, DB-quick-check/RO-open durchf?hren und Manifestabweichungen protokollieren; keine Original-`run_full_benchmark`, `reset_existing`, DDL/DROP oder WAL-Quarant?ne. Schlie?e pro Kopie mit gegenpr?fbarem Tabellen-/Node-/Edge-/episode-Schemaabgleich ab, bevor Import/Migration ?berhaupt vorgeschlagen wird.

**R2 ? Wissensbest?nde unverwechselt ingestieren:** 5 Wissensklassen (Doku, Code, Laufzeit, Verifikation, Graph) bleiben getrennte Content-/Provenienzvertr?ge; 4 Ged?chtnismechanismen (strukturelle K?zu/Graphnosis, episodische Sophia, semantische Cognee ECL, symbolische PUMA) bleiben getrennte Mechanismen; Backend/Projection (SQLite, BigQuery, Spanner, GCS, Neo4j, L1/L2 K?zu) ist eine dritte Achse. Jedem Objekt/Knoten einen stabilen source ID/hash + namespace/version + target/checkpoint + assertion status + timestamp geben. Keine Klassengrenze durch eine ?einheitliche Memory-DB? l?schen.

**R3 ? Single-target/reference intelligence first, no mandatory triplet:** Baue eine isolierte, erkl?rbare Baseline mit einem echten Sui Package/Module/Function, Source/Bytecode-Digest, Checkpoint/Object/TypeTag, konkreter PropertySpec, positive witness fixture und gepatchter Negativkontrolle. Strategy family wird separat vom ToolArm ausgew?hlt; Single Target ist vollwertige Mission. Erweiterungen auf Mehrprotokoll nur wenn die echte PTB typed object/Result-?bergabe ben?tigt und in separatem Scope genehmigt ist. 30 Defect-IDs nur nach versioniertem Rollen-/Taxonomie-Mapping einsetzen; die unterschiedlichen `4.096`, `4.060`-/`373.520`, `373.740`, `737.280`, `796`, `485`-Populationen nicht mischen.

**R4 ? Deterministische Auswahl und kleinere Such-Wellen:** Rekonstruiere vorhandene Multi-Tier/Search-Planner-F?higkeit statt einen Triplet-Workerzwang hinzuzuf?gen: Layer A stale/invalid targets abweisen; Layer B source-backed Knowledge & Graph recall; Layer C PropertySpec/feasible object/oracle state; Layer D Strategy-UCB w?hlt Familie; Layer E Tool-UCB w?hlt genau einen zul?ssigen Arm; Layer F Seed/target queue. Schreibe pro Entscheidung ein `mission_decision_id`, `tool_decision_id`, `universe_id`, population count, budget/time/RAM cap, candidates in/out and reason. Erst `1 mission ? few targets ? bounded seeds` lokal/fork isolated messen; anschlie?end budgetierte Tier-Wellen/stratified samples, mit Stop-Gates f?r OOM, stale output, nonzero errors, repeated target, no new evidence. 20.000?30 ist ausschlie?lich Planungs-/Obergrenzenbeispiel, niemals Default-Start.

**R5 ? UCB/Reward contract und Speicher-R?ckwirkung:** Movy producer schreibt `code_fb_edges_hit/total`, aber historische Reviews fanden Rust-Parser ignoriert diese Felder und einige dirty V14-Policy/tests nutzten handgebautte Edgewerte bzw. `max(coverage_hits, paths_explored)`; `paths_explored` ist keine unique edge coverage. Der frische Read-only-Audit zeigt zugleich zwei konkreten event?SQLite Paare (History 2620/2621): Concolic `NotApplicable`/exit101 reward 0 und Prover target-bound-companion reward 0.75; insgesamt 2.618 History-Zeilen und 9.757 Sophia episodes/20.540 Cognee telemetry im 17:35?17:40 UTC Sample. Diese Beobachtungen vers?hnen sich nur durch Zeit/Revision/Population und event joins, nicht durch ?history empty? oder ?UCB fully good?. UCB acceptance braucht echter Producer JSONL -> Parser -> per target+fingerprint coverage high-water -> einheitliche Decision-ID -> Events + SQLite history/state + Sophia/Cognee outcome attribution -> reload -> kontrollierte Folgeauswahl. 0 reward bei NotApplicable/ungrounded/error/unavailable/timeout; positive reward nur grounded, dedupliziert, der gleichen Mission und outcome version zugeordnet. Getrennte Strategie-/Tool-Arme und historische discount parameters bleiben getrennt.

**R6 ? Framework-Routen & Wahrheits-Gates:** Movy in-process fuzz/concolic, Boogie/Sui Prover, Z3, cvc5, Revela, MoveScanner, Skry/tree-sitter, Knowdit und PARALLAX sind einzelne F?higkeiten mit je Input/Output/status. Vorhandene Commands/Processes nicht als alle aktiv werten. Record `started/invoked`, `exit`, `semantic_status`, target/checkpoint/digest, witness/reference, gate decisions, output hash/time; `exit=0`, solver SAT, AST/regex hints, crash JSON und process count sind keine verified findings. E2 technische Reproduktion getrennt von E3 Wirtschaftlichkeit; PARALLAX braucht BCS-PTB & tats?chlich gemessene simulation effects. Keine Mainnet/public-testnet/high-traffic execution aus diesem Plan ableiten; Use isolated local/fork/test fixtures and scope checks.

**R7 ? AST/Tree-sitter/Call-graph:** Python backup had regex Move parser, which is not AST/CFG. Inventory real `tree-sitter-move` parser and Rust/Movy analysis routes; bind source file/span + parser/tool version + package/bytecode digest + `module?function?call/read/write/type` edges. Validate an isolated package fixture against compiler/Move bytecode and patched-negative controls. Do not label lexical/import indexing, decompilation, or graph node export as semantic AST or executable call graph. Feed only source-validated typed edges into graph knowledge; unknown parse stays unknown.

**R8 ? Graph & Memory causal acceptance:** Distinguish graph store DB paths and source revisions; verify L1 `kuzu_db`, L2 `kuzu_l2_db`, `kuzu_cpg.db`, Jetson K?zu, Neo4j projection separately. At least one evidence-grounded edge/episode must be varied in isolated copy and shown to change PropertySpec/target/seed; execute same target and capture result; write to one authoritative writer; read via actual next-run caller after reload/restart/upgrade; show decision change vs identical-seed control. Neo4j candidate needs real artifact path. Cognee dedupe/job ID and Sophia full six-tuple invalidation; Graphnosis state-machine versioned; PUMA MeTTa compile/consumer actual. No store-size/episode-count-only criterion.

**R9 ? VM promotion gate, single release owner:** Current dispatch says ARGON owns P3; Codex keeps exporter `:9101`; GitHub Copilot retains W1 migration. Request explicit runtime-owner claim and per-path writer assignment. Freeze patch digest, verify backup provenance and isolated restore, tests/independent review, one build owner. Release evidence: exact source commit + dirty diff fingerprint + build manifest/lockfiles + artifact SHA + installed path SHA + running PID/Exe SHA + command/test reports + semantic outputs. One canary target; compare before/after resource/worker/output/error metrics; rollback gate. No restart/deploy or memory DB change before that claim and permission. Acceptance fields only change through coordination owner's review, never from plan edits.

**R10 ? Finding gate and report:** Audit existing historical/current crash/abort/replay data in read-only form with artifact hash+mtime and run binding; deduplicate and require exact target/revision. Promote candidate only with target-bound positive and patched-negative, independent appropriate evidence, reproducible replay and scope. E3 requires measured economics, not configured model or search size. Maintain `core_loop_accepted=true` and `full_loop_accepted=false` until accepted proof revises them.

**R11 ? Future neural/cognitive model only after deterministic baseline:** Existing memory/graph/UCB mechanisms are the implementation priority. GNN/HRNN/Hebbian embeddings/HNSW are research suggestions unless current caller, data, model checksum/training/inference, deterministic test, held-out upgrade ablation, resource budget and measured recall/selection uplift are proven. Don't begin a neural model or a second cloud memory backend as part of V13/P3.

**Current sourced limits:** local folder inventory confirms the five knowledge-store directories now contain files (4/4/3/5/15), while historical PRE_REVERT copy recorded 0/5?timepoints differ. Live VM audit (20 Nov 17:35?17:40Z) directly measured SQLite event/history pairs and Sophia/Cognee counts; its K?zu counts were exporter metrics, direct K?zu shell query failed due quoting, and Neo4j access failed by permissions. Cloud BigQuery content was not queried in that audit; its existing local 97-table/57,180-row manifest is dated snapshot evidence. PC/Jetson/Bucket artifact presence likewise requires per-source manifest/date/hash/sync provenance. These aren't blanks and aren't proof of a same-time live decision path.

### 31.16.11 Zweite Read-only-VM-Stichprobe: UCB-Readback, Cognitive Store und Graph-Limit (`2026-11-20`, 17:35?17:40 UTC)

Diese bereits beendete Stichprobe erg?nzt ?31.16.10. Kein Test, Build, Write, Restart, Deploy, Workerwechsel oder Suchcampaign. Derselbe explizit konfigurierte VM-Target `shadow-control` (`shadow-511912`, `europe-west3-a`) wurde per IAP gelesen. Sie stellt **keine** Provenienzbr?cke vom lokalen Branch `bd411f8` zum installierten oder laufenden Image her.

| Bereich | Frischer read-only Befund | Aussagegrenze / n?chster Nachweis |
|---|---|---|
| Controller / Laufimage | Controller-PID `3630782`, Service active, `NRestarts=0`; Unitstart 02:13:31 UTC. `/usr/local/bin/shadow-rust-controller` und VM-Releasepfad SHA-256 `6039991fcab6ef82367d6c0fc269c2907b1c30dbc7a2600f46a9838be546de07`. VM Git HEAD `a1a0df417b7eedc99553ff2125047e83d785d071`, aber `main.rs`/`storage_router.rs` modified, `bandit_policy.rs` untracked. `/proc/3630782/exe` Hash-Lesezugriff wurde verweigert. | Installed-vs-release hash match ist gemessen; laufende Executable?SHA und kompletter dirty build input sind nicht bewiesen. Nicht als exakte source-to-running attestation ausgeben. Lokaler Desktop-HEAD bleibt `bd411f8`; V13 Acceptance bleibt gebunden an `d34bcd9`. |
| Konkreter UCB?SQLite-Paarreadback | `data/memory/asi_arch_memory.db`: `strategy_bandit_history` 2.618 Rows um 17:36:39Z, `rust_ucb1_bandit` Snapshot aktualisiert 17:38:19Z. Event `JOB-EXEC-3630782-1876-1795196298690`: Auswahl `Sui_Move_Prover`; History Row 2621 desselben Zeitfensters reward `0.75`, provenance `TARGET_BOUND_COMPANION_SPEC`. Event `?1875-1795196260264`: `Movy_Concolic`, exit 101/`NotApplicable`; History Row 2620 reward `0.0`. Quellenpfade laut Audit: `main.rs:683` restore, `:1321` tool selection, `:3568` persistence. | Das ist ein echter zeitgleicher Event?History-Readback-Anker f?r diese zwei Ereignisse. Es zeigt **nicht**, dass der n?chste Schedulerentscheid kausal vom Reward beeinflusst wurde oder nach Neustart wieder gelesen wurde. Keine Restart-/Intervention-Probe erfolgte. Grounding/semantische Validit?t von `0.75` nicht unabh?ngig abgenommen. |
| Episoden-/Feedbackwissen | SQLite meldete 9.757 Sophia episodes, 827 provenance rows und 20.540 Cognee telemetry events um 17:37Z. Probe-Record `EP-DAEMON-93FA70D9D2205399` benennt Package-Digest `0x1eabed72?`, Seed-Digest `bb0d3a21?`, Ziel `Cetus::tick::borrow_tick_for_swap [DT_0716]`; Statuslabel `CONFIRMED`. Cognee JSON `data/memory/cognee_feedback.json` aktualisiert 17:37:40Z. | Vorhandensein, Z?hler und ein Beispiel belegen Speicherung/Metadaten, nicht unabh?ngige Finding-Validierung; `CONFIRMED` ist kein Replaybeleg. Keinen Crash-/Findingstatus promovieren. Sophia/Cognee n?chste-Missions-Wirkung bleibt offen. |
| K?zu / Neo4j Graph | Pfade vorhanden: L1 `data/memory/kuzu_db` mit aktivem WAL; L2 `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db`, im Beobachtungsfenster ver?ndert. Exporter `:9090/metrics` **meldete** L1 7.189 Nodes/104.475 edges, L2 4.837 Nodes/6.233 edges. Direkte read-only K?zu-Abfrage scheiterte an Remote-Command-Quoting. Neo4j Dockerzugriff wurde wegen Permission denied verweigert; kein Cypher-Client gefunden. | L1/L2-Zahlen sind Exporter-Aussagen, keine direkt abgefragten Graphzeilen; Node/Edge-Provenienz, Neo4j-Zustand und Query-Readback sind unknown. Eigenen korrekt gequoteten Query-Lauf nur im freigegebenen Read-only-Zugriff; keine WAL-/DB-Reparatur. |
| Framework-Prozesse / Verf?gbarkeit | Um 17:38Z waren Prozesse `movy sui test`, `sui-prover-bin`, `boogie`, `z3` sichtbar; Pfade f?r `movy`, `cvc5`, `skry`, `knowdit`, `revela` vorhanden. | Presence/PATH ist nicht Invocation- oder Ergebnisnachweis. Keinen Werkzeugsupport von der Anwesenheit ableiten; pro Framework Exit+semantisches Ergebnis+Mission/Digest erfassen. Keine Kampagne gestartet. |

**Kognitive Schleifenabnahme nach diesem Zusatz:** F?r den zeitgleichen UCB-Writer/Readback gibt es zwei konkrete Event?SQLite-Paare. Weiter nicht geschlossen ist: (1) das nachfolgende Selection-Event unter demselben Mission-/Target-/Policy-Kontext mit/ohne dieses Feedback, (2) Restart-Reload-Parit?t, (3) Upgradestaleness auf volle Sophia Mission-ID, (4) direkter K?zu-/Neo4j-Readback auf provenance-gebundenen Kanten, (5) Graph-/Recall-/Episode-Wirkung auf Property/Seed und reale Movy-Eingabe, (6) ein Framework-?bergreifender 8-Glieder-Trace. Somit: UCB-Feedback ist nicht pauschal ?leer?; seine kausale n?chste-Auswahl-Wirkung bleibt nicht bewiesen. Das repariert nicht r?ckwirkend die fr?heren Zeitfenster und ?ndert keine Acceptance-Marker.

**Eingearbeitete parallele Review-Ergebnisse und Werkzeugzustand (`2026-11-20`, read-only):**

| Review / System | Ergebnis | Was daraus folgt |
|---|---|---|
| Voller Architektur-Crosswalk | Master ?25/?48, PRE_REVERT, V13/P2/P2.5/P3 und Hub wurden abgeglichen. Alte Python-Sophia/Cognee/Graphnosis/PUMA-Callers und Rust Tool-/Strategy-UCB, FiveWindow/Markov/Bayes/MAP-Elites sind realer Code, nicht automatisch heutige VM-F?higkeit. Rust-Daemon-Route l?uft ?ber `ToolArm`?`VmExecutionBridge`?eigenes `ExecutionEvent/NormalizedResult`; generischer Adapter-Normalizer wird nicht als Daemon-Caller verwendet. | Den vollst?ndigen 8-Glieder-Trace und denselben target/digest/property/run ?ber Writer/Reader/Restart/Folgeauswahl weiter verlangen. Review war am fr?heren `99ce20f`/`d04b36a`-Quellstand; nicht als frischen VM-/Livebeleg zitieren. |
| Knowledge/Memory/Graph | Bestehende Codewissen-JSONL-Leser und Laufzeit-Leser sind echte Teilpfade; Graphwissen fragt K?zu **L1 `kuzu_db`**, nicht L2. `KuzuL2Graph.populate()` nimmt geparste `MovePackageInfo`, nicht Store-JSONL. Verifikationstore-Loader akzeptiert nur genehmigte JSON und blockt ausstehende Human-/Cloud-Reviews. Die isolierte Knowledge-Agentenpr?fung wurde wegen Rate-Limits nicht vollst?ndig zur?ckgegeben. | Keine Store-/Approval-Gates umgehen. Der n?chste sichere Codebaustein ist eine kleine `tmp_path`-JSONL?MovePackageInfo-Adapterfixture f?r Codewissen mit `node_id?module_id` Join; keine SharedObject-/Oracle-Kanten synthetisieren. Neo4j-Auto-Combo und Cognee brauchen eigene Reader/Writer-/Idempotenz-Gates. |
| Framework-Ausf?hrung | Auf `99ce20f` haben die acht Pfade unterschiedliche Ein-/Ausgaben und Kandidatenklassen. Strukturtools liefern Hint, Solver-SAT ist nicht Replay, PARALLAX verlangt valide BCS-PTB/konkrete Effekte. Risiken gefunden: Eligibility pr?ft teilweise Artefakte/Binary nicht vor Selection, Skry exit-1 kann ?ber irgendwelche alte facts zu 0 normalisiert werden, generische SMT-Refutation hat schwache Targetbindung ohne `::`, E2-Non-economic fork replay vs. E3 positive extraction braucht getrennte Tests. | Diese Punkte als source-bound Regressionstests in zust?ndigen Rust-Paketen triagieren, nicht durch neue pauschale Normalizer behaupten. Der parallele Lauf war read-only und hat keine Tests/Builds/VM-Aktionen ausgef?hrt. |
| Aktiver Memory-/Wissensplugin | Plugin-Liste meldet `active-memory` und `memory-wiki` nach Operatoraktion enabled; `memory-core` disabled. Aktivierungsversuch im laufenden memory-core-Turn wurde vom Gateway mit `committed=false` geblockt; kein Pluginwechsel. | Nicht nochmals toggeln; frischen Memory-Recall via `memory_search` verf?gbar halten. Das ist Plugin-Metadaten-Status, keine Zusage, dass jeder fr?here Chat vollst?ndig indiziert/abrufbar ist. |
| Astra/GLM/Gateway-eigene Modelle | Protected Store enth?lt `SHADOW_ASTRA_API_KEY` hostgebunden an `ki.azure-api.net`, `SHADOW_GLM_API_KEY` an `ersin-6058-resource.services.ai.azure.com` und einen Azure OpenAI Key. Aber aktuell geladener Gateway-Exec hatte keine Secret-Sentinels/Proxyvariablen; Gateway config hat `secrets.egressProxy` nicht enabled. Lokaler Standardendpoint `sdsdas.azure-api.net` liefert NXDOMAIN. | Keine Klartext-/Native-Shell-Key-Umgehung, keine Endpoints umbiegen. Operator hat ausdr?cklich Proxy-Freigabe gew?hlt; n?tige, getrennte Gateway-Proxy-Konfiguration/Restart ?ber die in dieser Session nicht verf?gbare Config-/OpenClaw-Control-Integration bleibt **externe Abh?ngigkeit**. Bis dahin kein echter Astra/GLM-Schwarmaufruf und kein erfundener Konsensus. |

<a id="v13-audit-corrections-20261119"></a>
### 31.15.10 V13-Korrekturen & Verbindliches 5-Pakete-Read-Only-Audit (`2026-11-19T10:24–10:40Z`, `A-20261119-AUDIT-01`)

> **Planerhalt:** V13 bleibt die verbindliche Gesamtplanbasis. Dieser Abschnitt korrigiert ausschließlich **konkrete Lücken und Widersprüche**, die durch fünf disjunkte, rein lesende Audit-Agenten (`A`/`5e77d839`+`d6052ef4`, `B`/`c9043383`, `C`/`b7fee53d`, `D`/`aa674aaf`, `E`/`7f72cca2`) auf `shadow-control` (`shadow-511912`, `europe-west3-a`) und lokalem Checkout (`feat/movy-01-06-integration`, `HEAD 7a044592`) nachgewiesen wurden. Keine Ersatzplanung und kein Neubeginn abgeschlossener Pakete (`P0`/R+V, `P0b`/J, lokale `K1–K4`-Verdrahtung).

#### 1. Korrigierte Widersprüche & Nachgewiesene Live-Lücken (`G1–G8`)
1. **Keine starre Pflichtreihenfolge (`G1`):** Die Kette `Revela -> Skry -> Kùzu -> MoveScanner/Knowdit -> Prover/SMT -> PARALLAX` ist **keine** Pflichtsequenz. Der Controller wählt Werkzeuge adaptiv nach Aufgabe, Datenlage, Verfügbarkeit und Budget; `F01–F14` ist eine Abnahmematrix. Koordinierte Schnittstellen-Fixes dürfen beide Seiten einer Grenze berühren (`§31.15.7 E`, max. 2 disjunkte Writer + 1 RO-Reviewer).
2. **8-Glieder-Übergabepflicht (`G2`):** Einzelbefunde („Cognee läuft“, „Kùzu lesbar“, „Movy führt aus“) genügen nicht. Jede Verbindung wird über `Quelle -> tatsächlicher Aufrufer -> Eingabe -> Verarbeitung -> Ausgabe -> zuständiger Writer -> tatsächlicher Leser -> Wirkung auf die nächste Entscheidung` inkl. Commit/Patch, Provenienz, Fehlerverhalten und Wiederanlauf abgenommen.
3. **Speicher, Kùzu L2, Neo4j, Graphnosis/PUMA & 5 Wissensklassen (`G3`):**
   - Kùzu-Bestände strikt trennen (`kuzu_db` 128,1M 35 Tab. != `movy_engine/kuzu_l2_db` 120,0M != stale `kuzu_cpg.db`/`kuzu_cpg_w1_w10`/`shadow_kuzu_v4_db` != Jetson Tier-1 Edge `kuzu_db`). **`kuzu_l2_db` hat live `0` W1–W10-Kanten** wegen Case-Kollision mit geerbten `kuzu_cpg.db`-RELs (`Binder: df_key_type`), `CapObject`-PK-Duplikat (`&Cap` vs. `Cap`) und `(or:Oracle)`-Parserfehler + `except: pass` in `scripts/shadow_movy_l0_l9_engine.py`; zudem sucht `rust_controller/src/storage_router.rs:2077` unter `data/memory/kuzu_l2_db` ohne Subprozess-Timeout.
   - Neo4j L3 (`19.218` Nodes): `460 / 1.439` `FindingCandidateNode` detached, **`0 / 1.439` mit PTB-/Trace-/Replay-Dateipfad**; `dual_graph.rs:110` fragt totes Label `SophiaEpisodeNode` ab.
   - `graphnosis.gai` (nur Prometheus-Gauges) & `move_rules.metta` (0 Live-Caller) beeinflussen heute **keine** Entscheidung; `minimal_ai_context_packet.json` hat 0 Leser; `openclaw-gateway` macht 0 LLM-Calls; `jetson_matched=true` liest nur lokale VM-Dateien.
   - 5 fachliche Wissensklassen (`Doku`, `Code`, `Laufzeit`, `Verifikation`, `Graph`) bleiben strikt von den 4 Gedächtnismechanismen und den konkreten Backends getrennt.
4. **8 bestätigte Erfahrungs-/Reward-Red-Flags (`G4`):**
   - `NotApplicable` (`2.777/2.777`), `MODEL_TEMPLATE_UNGROUNDED` (`98/98`), `Skry exit=124` (`62×`) und `Certora exit=127` (`207×`) erhalten positiven UCB1-Reward (`main.rs:1952-1965`, `compute_measured_reward` ist Dead Code).
   - Jeder FP schreibt **2× `is_fp=1`** in `cognee_telemetry_events` (`main.rs:2446` + `:2566` $\implies$ Doppelstrafe bei Kaltstart); `cognee_feedback.json` enthält `1.170` Duplikate; `apply_cognee_fp_penalty` (`scheduler.rs:556`) hebt `-0.40` auf `-0.15` an; RAM-Reward (`0.15`) widerspricht Log/Sophia (`0.70`).
   - `strategy_bandit_state = 0`, `strategy_bandit_history = 0`, `sophia_episode_provenance = 0`; Sophia-Negativcache fehlt `property_id`/`checkpoint`/`seed_digest`/`tool_policy_version`; `sync_delta_log.jsonl` wird jede Iteration durch Legacy-Belobog-Zeilen (`SECURITY_FILTER_BARRIER_VIOLATION`) blockiert.
   - Getrennte Discount-/Decay-Parameter (`Ucb1Bandit=0.98`, Cognee-Decay `0.95`, `crates/scheduler=0.95`, Python `1.0`) behalten ihre getrennten Rollen.
5. **Ausführung, PARALLAX-gRPC, W10, Non-Fuzz & Mehrprotokoll (`G5/G6`):**
   - **gRPC-Präzision:** Movy-Fuzzing läuft real in-process auf `env.bin` (`CachedStore<EmptyStore>`) ohne Fuzz-Loop-gRPC; `sui-fork-339738000` (`:9002`, `45,2 MB`) & `sui-fork-341905794` (`:9005`, `40,4 MB`) sind echte HTTP/2-Tonic-`sui.rpc.v2`-Server. Der reale Transportdefekt liegt in `rust_controller/src/vm_execution_bridge.rs:38-94,3098-3175` (inkompatibles handgeschriebenes Prost-Schema + JSON statt BCS `Transaction`) + stillem `Err`-Swallow (`parallax_fork.rs:752`, `main.rs:1812`) $\implies$ **`151× REJECTED_RULE2_FORK_REPLAY_FAILED`**.
   - **Worker & W10:** 4 Worker (`navi_prime`, `suilend`, `triplet1`, `triplet2`) fuzzen gecachte `*_defensive_audit`-Contracts; `sui_x_oracle_rules` & `turbos_bucket_aftermath` sind `>1.500s` stagnant (`813 MB`/`372 MB` `fuzz_meta.json`); `haedal`/`kriya`/`nemo` fallen im Controller still auf `cetus_clmm` zurück; `w10` & `deepbook` (sowie `w9` & `cetus_clmm`) sind byte-identisch; `solver_witnesses.json` ist 10/10 `suilend`; `movy_control.json` hat `/850`- & `0xdee9`-Key-Mismatches + globale Überschreibung bei `Cycle % 50` (`+0` neue Corpus-Seeds in 23 min); `sui_fuzz.rs:483` kappt Corpus-Reload bei `2.048` Seeds.
   - **Non-Fuzz-Dead-Ends:** `movy analysis` SQLite/`.dot`, `movy sui test`, `revela`, `knowdit` (`596×`), `skry` (Kùzu-Lock-Timeout); `move-scanner` (Regex) verzerrt UCB1 mit `0.70`; `Certora_cvlm` zieht `230×` (`205× exit=127`).
   - **Mehrprotokoll & Evidenz:** `MultiProtocolAggregator::synthesize` korrelierte `0 / 1.478` Calls `>=2` Protokolle; über `2.623` Non-Dot-PTBs gibt es **`0` Cross-Protocol-DeFi-`Result`-Übergaben**; `0 / 5` in `shadow_validated_pocs_report.json` und `0 / 3.841` in `verified_findings_v4` (seit `18.11 19:19Z` eingefroren) haben Mainnet-PTB + Replay + Bytecode-Digest; `RUN-DAEMON-1795017231069` ist als `WITNESS_CONFIRMED` widerlegt (0 DB-/PTB-Belege).
6. **Technische Verifikation (`E2`) vs. `\$100`-Grenze (`E3`) & Systemabnahme (`G7`):**
   - `result_schema.rs:455`, `main.rs:2140,2296` & `framework_adapters.rs:1212` vermischen technische Reproduktion (`E2`) und wirtschaftliche `>\$100`-Grenze (`E3`) und unterdrücken `<=\$100`-Funde fälschlich als `WITNESS_REJECTED_FP`; `validation_gate.rs:100` (`starts_with("0x1"/"0x2")`) & `main.rs:41-54` (`RejectedUnverifiedTarget`) umgehen Gate A.
   - `core_loop_accepted` (Kern-Systemabnahme inkl. positiver + gepatchter negativer Referenz auf fehlerfreiem Ziel) wird strikt getrennt von einer neuen Produktions-Fundbestätigung (`E3`) geführt; `p_bounty >= 0.9346` bleibt als unkalibriert markiert.
7. **Betrieb, OOM, Telemetrie & Backup/Restore (`G6/G8`):**
   - **Disk `/` `91 %` (`218G/242G`, `24G` frei):** `belobog_runs` `81G` + `target/debug` `25,8G`.
   - **9 globale OOMs (72h, `Swap 0 B`, `58,1–69,9 GiB anon-rss`):** 7/8 Orchestrator-Kills auf `w10` (5×) / `deepbook` (2×); `shadow-rust-controller` `44,7G` Peak (`18.11 15:41Z`).
   - **Telemetrie-Blindspots:** `movy_logs`/`syslog` `0` `severity>=ERROR` (`severity=null`); `otelopscol` `1.842` Drops (`>256 KiB`); `:9090` meldet `movy_runs=0` & SQLite als `kuzu_nodes`; `:9101` zeigt `coverage_hits=0` und keine `eval.json`-Stagnation.
   - **Backup/Restore:** `hot_backup_20261118_213926` ohne Neo4j, Live-Kopie von Kùzu/WAL & Corpora, `0` isolierte Restore-Tests, `restore_shadow_hot_state.sh` downgradet Binaries (`7990627d`/`bfe00679`) und stellt DBs nicht wieder her; GCE-Snapshots vom `13./14.11` veraltet.

#### 2. Verbindliche, dateidisjunkte Reparaturreihenfolge & 10 Abnahmeszenarien (erst nach Freigabe)
1. **`Paket E0` (Sicherung, Restore, Disk & OOM/Telemetrie-Schutz — zwingend zuerst):** Frischer GCE-Disk-Snapshot; `restore_shadow_hot_state.sh` korrigieren + isolierter Restore-Test auf `/tmp`-Kopie (inkl. SQLite/Kùzu/Neo4j-Exportstrategie); nur ungenutzte `target/debug`-Ordner (`~25,8 GiB`) bereinigen; Swap/zram + Pro-Worker-Cgroup-`MemoryMax` (ohne W10-Producer-Graph zu beschneiden); Ops-Agent Severity-Parser & `:9090`-`NaN`/Kùzu-Fix.
2. **`Paket B` (Erfahrung, Reward-Hygiene, Cognee-Idempotenz, 6-Tupel-Sophia & `E2`≠`E3`):** `rust_controller/src/{main.rs,scheduler.rs,storage_router.rs,result_schema.rs,validation_gate.rs,framework_adapters.rs}` — 0-Reward bei `NotApplicable`/Ungrounded/Error, kein doppeltes `is_fp=1`, `strategy_bandit_state`-Persistenz, 6-Tupel-`MissionKey`, `E2`≠`E3`-Trennung, Gate-A-Digest-Fix, Legacy-`sync_delta_log.jsonl`-Archivierung.
3. **`Paket C+D` (PARALLAX gRPC v2 BCS-Fix, Mainnet-/Pyth-Rehydration & W10-Differenzierung):** `vm_execution_bridge.rs`/`parallax_fork.rs` auf offizielles `sui.rpc.v2` + BCS `Transaction`; Checkpoint-Alignment + echte Pyth-`PriceInfoObject`-IDs; `--release -j 4`-Build mit `*_for_testing`-Filter; 4 Mock-`output_latest` + `turbos`/`sui_x_oracle_rules` via `mv` archivieren & rein auf Mainnet neu hydrieren; `movy_control.json`-Keys & `real_dual_solver_smt_racer.py`-Target-Balancing (W10 erhält echte DeepBook-Witnesses).
4. **`Paket A` (`kuzu_l2_db`, Neo4j-Artefakt-Links & Non-Fuzz-Consumer):** `shadow_movy_l0_l9_engine.py` (`(ora:Oracle)`, `CapObject`-PK-Merge, Fehler loggen, sauberer `kuzu_l2_db`-Aufbau via `mv`-Archivierung); `storage_router.rs:2077` L2-Pfad + 15s Timeout; Neo4j `FindingCandidateNode` nur bei realen Kandidaten mit Artefaktpfaden + `dual_graph.rs:110`; Non-Fuzz-Consumer sauber binden oder ehrlich kennzeichnen.
5. **`Paket V` (Unabhängige gemeinsame Abnahme — 10 isolierte Szenarien):** (1) Positive & gepatchte negative Referenz, (2) Wissenseinfluss auf konkrete Eingabe/Entscheidung, (3) Erfahrungsrücklauf auf nächste Auswahl, (4) Kaltstart-Neustart, (5) Upgrade-Invalidierung, (6) Doppelte Zustellung idempotent, (7) Backend-Ausfall fail-closed/expliziter Fallback, (8) Nicht verfügbares Framework ohne Endlosschleife, (9) Trace-/Corpus-Rotation nach bestätigter Persistenz, (10) Echte Protokollkombination mit Zustandsübergabe (keine Namenskorrelation).
6. **Optionale `Phase E1` (Verteilte Topologie PC + Jetson + GCP-VM über WireGuard/Tailscale, nach `E0/B/C+D/A`):**
   - **Neo4j L3 auf dediziertem PC (nicht Laptop):** empfohlen (`+13,5 GiB` RAM + GC-CPU auf `shadow-control`, unkritische `15–40 ms` RTT, da außerhalb des Movy-Hot-Paths).
   - **PARALLAX `sui-fork-real` bleibt lokal auf `shadow-control`:** verbraucht dort nur `~85 MB` RAM gesamt (`45,2 MB + 40,4 MB`) bei `<0,5 ms` Loopback-Latenz; Auslagerung auf ARM64-Jetson (8 GB) würde nur `85 MB` sparen, aber `aarch64`-Rebuild, RocksDB-Sync und `20–50 ms` WAN-RTT je RPC erzeugen. Jetson bleibt Tier-1-Edge-Knowledge-, Backup-Pull- und Monitoring-Knoten.

#### 3. Aktueller Umsetzungsstand (`2026-11-19`, Commits `423c6a8` -> `c8d6836` -> `9cafce4` -> `d34bcd9`, `A-20261119-V13-CUTOVER-PAKETV-01`)
- **`Paket E0` (VM LIVE VERIFIZIERT):** GCE-Snapshot `shadow-control-pre-v13-e0-20261119` (`READY`, `250 GB`, `europe-west3`), isolierter `/tmp`-Restore-Test bestanden (`0` SHA-256-Abweichungen, SQLite `quick_check=ok`, Kùzu RO `RC=0` 35 Tab.), Pre-Cutover-Binaries in `pre_cutover_20261119/` gesichert, `24,99 GiB` `target/debug` freigegeben (`/` `91 % -> 82 %`, `44G` frei, 0 `target/debug`), `16G zstd zram0`-Swap aktiv (`704 KiB` genutzt), `/dev/shm` `2 %`, Ops-Agent-Severity-Fix aktiv (`gcloud logging read 'severity>=ERROR'` liefert Live-Errors), `:9090` live korrigiert (`6/6` VM-Pytests, `NRestarts=0`).
- **`Paket A` (VM LIVE VERIFIZIERT):** `scripts/shadow_movy_l0_l9_engine.py` (`012539e3...`) live ausgerollt (`6/6` VM-Pytests), Alt-`kuzu_l2_db` per `mv` archiviert, Live-L2 jetzt `4.291` Nodes / `5.755` echte L2-Kanten, **`W1–W10 = 1.010`**, **`Gate B = 62`**, `0` Populate-/Query-Fehler; `storage_router.rs:2977` (Commit `d34bcd9`) liest L2-Schema `Function(id, name, module)` mit `read_only=True` (`0` `Table FunctionNode does not exist`-Fehler) und injiziert live **`kuzu_w_hints=2..15`** in `PropertySpec`-Preconditions (`8..22`).
- **`Paket B` & `Paket C+D` (NATIV AUF VM GEBAUT, GETESTET & LIVE CUTOVER `d34bcd9`, 0 Laptop-Builds):**
  - `shadow-rust-controller` SHA-256 `d0c14c9879ed95bd67ce6bca2164c6d686be558378ca9e78e7f4b57f27590e53` (`--release -j 4`, **`212/212` VM-Rust-Tests** nach `9cafce4` + **`35/35` Post-`d34bcd9`-Regressionen** grün inkl. begrenzter `tokio::time::timeout`-gRPC-Guardrails `4/4`, `v13_package_b_regressions` `7/7`, `v13_package_cd_regressions` `4/4`).
  - `movy` (`Shadow1/external_frameworks/movy`) SHA-256 `7bf3c827dfac9f30b30a98cdbf92a767b55cba79b3d28241d8307beecad7b62c` (`movy-fuzz --release --lib` **`17/17` PASS**; VM-Pytest **`91/91` + `7/7` + `47/47` [`27,47s`] PASS**).
  - Live-VM-Zustand: alle **8 systemd-Dienste `active/running` (`NRestarts=0`)** + Docker `shadow-neo4j` (`19.494` Nodes / `26.943` Rels, `~13,7 GiB` RSS); **`12/12` kanonische Movy-Worker aktiv (`shadow_movy_status=1` auf `:9101`)** — **6 aktiv auf echten Mainnet-Funktionen fuzzend** (`mock=0`, `for_test=0`, live Rung 3->4 IPC `matched_score_keys=4..10`, `function_scores_updated=12..25`, `magic_numbers_registered=57..281`: `cetus_clmm`, `deepbook`, `scallop_protocol`, `x_oracle`, `w9_clmm_hydrated`, `w10_orderbook_hydrated`) + **6 frisch via `mv` archivierte & rehydrierende Worker absturzfrei aktiv** (`navi_prime`, `suilend`, `triplet1`, `triplet2`, `sui_x_oracle_rules`, `turbos_bucket_aftermath`, Pyth `USDC_USD` `0x5dec...` & `SUI_USD` `0x801d...` aktiv, `movy_cli_objects_args.txt` auf `289/301 OK` gefiltert; ehrlicher Hinweis: noch in externer Sui-GraphQL-`--histories`-Pagination über alle 29 Pakete).
  - Dual-Solver-Racing (`cvc5-1.4.2` vs. `z3-4.11.2`, CP `341905794`, balanciert) injiziert `12` SAT-Witness-Seeds je Pass; `strategy_bandit_state=1` (`total_steps=250`, `unavailable_arms=['Certora_cvlm']`), `strategy_bandit_history=25`, `sophia_episode_provenance=19+`, `sophia_episodes=8.949+`, `cognee_telemetry_events=17.922+`, `0` `SECURITY_FILTER_BARRIER_VIOLATION` (`15.842` Altzeilen quarantäniert), `[TargetUnavailable]` lehnt `Typus -> cetus_clmm` ab.
- **`Paket V` (UNABHÄNGIGE ABNAHME BESTANDEN — 10/10 SZENARIEN `S1–S10` + LIVE-8-GLIEDER-TRACE):**
  - `S1` (positiv vs. gepatcht negativ, 0 FP), `S2` (Kùzu-Wissenseinfluss `kuzu_w_hints=2..15` $\to$ `preconditions=8..22`), `S3` (Erfahrungsrücklauf verschiebt Auswahl), `S4` (Kaltstart-Reload & Auswahlverschiebung), `S5` (Upgrade-Invalidierung bei Erhalt allgemeinen Wissens), `S6` (Idempotenz bei Doppelzustellung `job_id`), `S7` (Backend-Ausfall fail-closed: gRPC-Timeout `4/4` & Kùzu-RO-Lock-Retry ohne RW-Fallback `7/7`), `S8` (`Certora_cvlm` `unavailable=True` ohne Endlosschleife), `S9` (Corpus-/Trace-Rotation nach bestätigter Persistenz, `24.309` PoCs append-only), `S10` (reale Cross-Package-PTB-`Result`-Objektübergabe über 3 Pakete `0x00000000`, `0x1eabed72`, `0x41efa3f7` in `w9_clmm_hydrated/output_latest/crashes/{0,1}.json`).
  - **Ergebnis:** **`core_loop_accepted = true`**; **`full_loop_accepted = false`** (noch 0 neue Post-Cutover-`E3 >\$100`-Produktions-Mainnet-Bounties — strikt getrennt gemäß `AGENTS.md` §4.5).
- **Verbleibende optionale Maßnahmen (erst nach ausdrücklicher Nutzerfreigabe):**
  1. **`belobog_runs` (`81 GB`, `OPEN_FDS=0`, im GCE-Snapshot `shadow-control-pre-v13-e0-20261119` gesichert):** Auslagern/Bereinigen entlastet `/` von `82 %` (`44G` frei) auf `~48 %` (`~125G` frei).
  2. **Hydration- & Kùzu-L2-Feinoptimierung:** `--histories` pro Worker zielspezifisch statt aller 29 Pakete / Pre-Seed aus sauberem `master_env.bin` (beschleunigt die 6 rehydrierenden Worker); `shadow_movy_l0_l9_engine.py` nur bei Source-Hash-Änderung re-populatieren (eliminiert transiente 20s-RO-Lock-Kollisionen im 60s-Takt).
  3. **Optionale `Phase E1`:** Neo4j L3 (`~13,7 GiB` RAM) auf dedizierten PC über WireGuard/Tailscale auslagern (`sui-fork-real` `:9002/:9005` bleibt lokal auf `shadow-control`).


<a id="architecture-rebuild-comparison-20261124"></a>
## 31.17 Architekturvergleich und geordneter Neuaufbau: Graphen, Atlas, Leontief und Framework-Verträge (24.11.2026)

### 31.17.1 Geltung und Quellen

Diese Ergänzung präzisiert die bestehenden Wiederherstellungs- und Implementierungsverträge. Sie aktiviert keine Dienste, ersetzt keine laufenden Claims und erklärt keine Forschungsfunktion für produktiv. Der vorhandene Aufrufpfad und die fünf Wissensklassen bleiben Ausgangspunkt. Historische erfolgreiche Ausführungen bleiben erhalten; neue Implementierungen erhalten eigene revisionsgebundene Nachweise.

Die [importierte Antigravity-Planung](docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) enthält §1–§19. Die vom Nutzer genannte Desktop-Datei mit WICHTIG im Namen enthält dagegen nur §1–§6 und ist kein vollständiger neuerer Stand. [Quellmanifest](docs/plans/antigravity-20261124/source-manifest.json), [Forschung](docs/plans/antigravity-20261124/FORSCHUNG%20SHADOW%20MIT%20LEONTIEF%20ATLAS.md) und [PKG-28C-Übergabe](docs/reports/PKG-28C-SCHWARM-UEBERGABE.md) halten Herkunft und bisherige Nachweisgrenzen fest. Die importierten Pläne sind datierte Quellen, kein zweiter aktueller Dispatch.

**Offene Entscheidung:** §17 des importierten Plans bevorzugt Kùzu/SQLite/Arrow; Board #413/#417 und die [Zwei-Knoten-Synthese H2](docs/plans/antigravity-20261124/plan_h2_movy600_supradiim_triofuzz_2node_20261124.md) planen ArcadeDB auf Azure plus lokalen PC. Der Coordinator muss diese Änderung nach den laufenden Synthesen ausdrücklich bestätigen oder verwerfen und ihre Vorgänger benennen. Kein Agent darf aus einer älteren Überschrift selbst eine Migration ableiten. GCP-Zugriff ist seit dem SSH-Readback vom 24.11. wieder bestätigt, kein aktueller pauschaler Blocker.

### 31.17.2 Fachmodell vor Datenbankwahl

Vier fachliche Karten (Programm, Zustand, wirtschaftliche Beziehungen, Kausalhypothesen) sind verschiedene Ansichten derselben versionierten Entitäten. AST, CFG, DFG/Taint und CPG sind verschiedene Strukturen, keine austauschbaren Datenbankprodukte. Hypothese und beobachtete Ursache bleiben getrennt. Ein Multi-Hop-Pfad belegt Erreichbarkeit, keine tatsächlich ausgeführte Sequenz.

| Entität / Beziehung | Verbindlicher Identitäts- und Herkunftsvertrag | Fachliche Prüfung |
|---|---|---|
| Paket, Modul, Funktion, Typ | Chain/Netz, Paket-ID, Bytecode-Digest, Modul/Funktionssignatur; Upgrade-Beziehung separat | Quellen-/Bytecode-Zuordnung und vollständige Dependency-Closure |
| Objekt, Objektversion, Checkpoint | Objekt-ID, Version, Digest, Checkpoint, Owner/Shared-Metadaten | Kein Join allein über Objekt-ID bei unterschiedlichen Zuständen |
| AST/CFG/DFG/CPG | Knotentyp, lokale Struktur-ID, zugehöriger Paketdigest, Extraktorversion | Kantenrichtung, Kontrollfluss, Datenfluss und Aufrufrelation einzeln prüfen |
| Spezifikation, Defektklasse, Invariante | Taxonomieversion, Property-ID/Version, Annahmen, Autor/Quelle, Gültigkeitsbereich | Dokumentbegriff ist weder ausführbare Property noch bestätigter Defekt |
| Lauf, Ergebnis, Erfahrung | Run-ID, Eingabe-/Werkzeug-/Policyversion, Artefaktdigest, Status und Ursache | Idempotenter Schreibvorgang; kein Erfolg aus fehlendem Rücklauf |
| CALLS, DATA_DEP, READS_FEED, WRITES_SHARED, UPGRADES_TO | Quelle/Ziel mit Richtung, Version, Extraktions- oder Messbeleg | Richtung an asymmetrischer Referenz testen |
| TARGETS, TESTS_PROPERTY, SUPPORTS, REFUTES, DOCUMENTS | Referenz auf konkreten Lauf/Property/Quellenstand | SUPPORTS/REFUTES nur mit passender Evidenz; UNPROVEN ist keine Widerlegung |
| Temporale Hyperkante / PTB-Gruppe | geordnete Mitglieder, gemeinsame Transaktions-/Checkpointbindung, Zeitbasis | Atomare Gruppe und bloße Paarprojektion unterscheiden |

Die fünf Knowledge Stores bleiben **Doku-, Code-, Laufzeit-, Verifikations- und Graphwissen**, unabhängig von der Zahl der Datenbankdienste. Sophia hält episodische Erfahrung; Cognee liefert Retrieval und geprüfte Feedbackansichten; PUMA/Graphnosis führen typisierte Ableitungen mit Herkunft. Kein Retrieval-Treffer darf einen Prüfstatus selbst hochstufen. BigQuery/Spanner/Neo4j sind nur dann notwendige Laufzeitabhängigkeiten, wenn ein tatsächlicher Consumer nachgewiesen ist; Offlinebetrieb braucht einen versionierten lokalen Stand mit sichtbarem Alter.

### 31.17.3 Datenbankvergleich auf isolierten Kopien

**Ein Neuaufbau ohne Kùzu ist ein möglicher Vergleichszweig, kein bereits belegter Vorteil.** SQL beschreibt eine Abfragesprache bzw. relationale Verarbeitung; es ist kein Gegenbegriff zu Graphen. ArcadeDB kann Graph-, Dokument-, Vektor- und Zeitreihenmodelle vereinigen. Ein gemeinsamer Commit gilt jedoch nur innerhalb seines eigenen Speichers, nicht automatisch für externe Tools, Neo4j und Dateien.

| Variante | Erwarteter Nutzen | Kosten / zu prüfende Grenze | Zulässige Verwendung vor Abnahme |
|---|---|---|---|
| Bestehendes Kùzu + Sophia/SQLite + Arrow | Vorhandene IDs, Geschichte und Leser erhalten; eingebettete Traversierung | Writer-/Handle-Lifecycle, RAM, Projektionen und Fremdtransaktionen | Vergleichsbasis auf konsistenter Kopie |
| ArcadeDB auf Azure | Mehrere Datenmodelle und Protokolle in einem Dienst; weniger selbstgebaute Verknüpfungen möglich | JVM/Off-Heap, Transaktionsgrenzen, Protokoll-/Typkompatibilität, Backup/Restore | Isolierter Import, identische Abfragen und Resultatdigests |
| Neo4j als maßgeblicher Graphdienst | Bereits bekannte Graphabfragen und vorhandene PC-Anbindung | Netzlatenz, Speicherbedarf, Modell-/Versionsparität | Bestehende Projektion erhalten, zusätzliche Autorität vermeiden |
| LadybugDB / andere Embedded-Engines | Potenzieller Nachfolger oder schneller lokaler Leser | API, Dateiformat, Lizenz/Version, Wartung und echter Migrationsaufwand | Gepinnter Vergleich ohne Öffnen produktiver Bestände mit fremder Engine |

Pflichtmessungen auf identischem eingefrorenen Bestand: Import, Punktabfrage, 1-/mehrstufige Nachbarschaft, typisierte Pfadabfrage, temporaler Join, Batch-Export, ein Writer mit mehreren Lesern, Prozessabbruch und Restore. Jeweils kalte/warme p50/p95/p99, Durchsatz, Peak-RSS, CPU, temporäre Bytes und Fehler protokollieren. Knoten-/Kantenzahlen allein reichen nicht: ID-, Typ-, Richtungs-, Versions- und Abfrageparität sind Pflicht. Keine pauschalen 180x-, Mikrosekunden- oder Überlegenheitsversprechen.

**Exakte Zahlen:** ArcadeDBs Bolt-Dokumentation nennt eine Umwandlung großer Integer/BigDecimal nach double. U256, Tokenmengen und exakte Rundung dürfen deshalb nicht ungeprüft über diesen Pfad laufen. Exakte BCS-Bytes, kanonische Dezimalstrings oder spezifizierte Fixed-Width-Spalten verwenden und grenzwertige Roundtrips testen. Modell-Float und exakte Ausführungsarithmetik bleiben getrennt.

### 31.17.4 Direkte Schnittstellen statt JSON-Polling

Ziel ist der Wegfall unnötiger Serialisierung und wiederholter Dateisuche. Native Toolausgaben und historische JSON-Evidenz werden deshalb nicht gelöscht. Ein Transportformatwechsel allein verbessert weder Invarianten noch Prüfergebnisse.

1. **Im selben Prozess:** bestehende Rust-Aufrufe und typisierte Strukturen bevorzugen. Interne Hilfsfunktionen brauchen keinen eigenen Netzwerk-Endpunkt.
2. **Rust/Python auf demselben Host:** Arrow RecordBatches für ausreichend große Spaltenbatches; Steueraufträge und Zustandswechsel über einen transaktionalen, begrenzten Kanal. Schema, Nullwerte, Einheiten, Byteordnung und Eigentum am Buffer definieren.
3. **Zwischen Hosts:** versioniertes RPC oder bestätigte Batchübertragung; keine gemeinsam gemountete SQLite-WAL als verteilte Queue. Arrow über einen Netztreiber ist nicht automatisch Shared-Memory-Zero-Copy.
4. **Dauerhaft:** Ergebnis/Erfahrungsereignis und Outbox zuerst auf persistenter Disk committen. Unveränderliche Generation, Prüfsumme, Manifest und Ack verknüpfen. SHM und Ephemeral-NVMe sind rekonstruierbar, niemals alleinige Evidenzablage.
5. **Wiederanlauf:** doppelte Zustellung, fehlendes Ack, alter Leser, Schemawechsel, voller Datenträger und Abbruch zwischen Artefaktpublikation und Manifestcommit testen. Atomarer Manifest-/Symlinkwechsel statt Ersetzen eines gefüllten Verzeichnisses per `mv -Tf`.

Gemeinsamer Umschlag: schema_version, run_id, producer/version, code_revision, input_digest, checkpoint, generation_id, policy_version, semantic_status, execution_status, artifact_digest, observed_at und Messwerte mit Einheit. `unavailable`, `timeout`, `error`, `not_applicable` und fachliche Widerlegung sind getrennte Zustände. Backpressure, maximale Queuegröße, Wiederholungsbudget und Deduplikationsschlüssel werden vor Parallelisierung festgelegt.

### 31.17.5 Atlas, Leontief und Auswahlsteuerung

**Atlas:** gemeinsames Identitäts-/Provenienzrückgrat mit verknüpften Karten; keine zusätzliche unverbundene Statusdatenbank. Der vorhandene PKG-28C-Dokumentationsatlas und sein Aufwands-Leontief sind nicht automatisch ein kalibriertes ökonomisches Modell. Übertragung auf andere Einheiten verlangt eigene Daten und Tests.

**Leontief:** strukturelle Abhängigkeiten und indirekte Modellwirkung über `(I - alpha A)x=d`, gegebenenfalls Adjoint für Sensitivität. Orientierung `A[Ziel,Quelle]`, Einheiten, Gültigkeitsbereich, Schätzung der Koeffizienten, Unsicherheit und Zeitverzögerung explizit. Spektralradius-Schätzung allein ist kein Zertifikat. Kontraktions-/Fehlerschranken brauchen eine nachgewiesene passende Normschranke; Residuum, Iterationslimit, Nichtnegativität und Abbruchstatus protokollieren. Keine dichte Inverse für den Gesamtgraphen. Kumulierten Fehlbestand nicht mehrfach als neue Wirkung buchen.

**UCB / Hedge / Ersatzpolicy:** Atlas ist kein Scheduler und Leontief kein Verfahren zur Exploration unter unbekannten Rewards. Ein Ersatz darf getestet werden, muss aber Exploration, Wiederholungsvermeidung, Kosten, Unsicherheit, Upgrade-Invalidierung und Lernen aus tatsächlichen Ergebnissen übernehmen. Keine pauschale Gleichsetzung von klassischem UCB1, kontextuellem Bandit und Discounted-UCB. Bestehende Formel-/Skalenfehler getrennt korrigieren.

Vergleichspolicies auf gleichen versionierten Eingaben und Ressourcenbudgets: (A) einfache feste Reihenfolge, (B) bestehender korrigierter Bandit, (C) Atlas-/Leontief-Prior plus Bandit, (D) Atlas-/Leontief-Rangfolge mit ausdrücklich definierter Exploration. Zeitlich getrennte Kalibrierung und Testdaten; eingefrorene Seeds/Versionen; Laufzahl nach gewünschter Präzision festlegen. Gemessen werden Fehlalarmquote, gültige unabhängige Bestätigungen, Kosten pro geprüftem Fall, Abdeckung, p95 und Wiederholungsrate. Fehlende Tools sind kein fachlicher Negativreward; Modellscores erzeugen keine eigenen Erfolgslabels.

### 31.17.6 Suchraum, Defektklassen und Zeit

`12.458 × 30 = 373.740` bezeichnet den dokumentierten Funktions-/Defekt-Evaluierungsraum; `C(30,3) = 4.060` einen anderen kombinatorischen Raum. `4.060 × 92 = 373.520` ist wiederum eine eigene Rechnung. Diese Zahlen sind weder austauschbar noch ohne Join-Semantik multiplizierbar. Die Reduktion `4.060 -> 796` beträgt rund 80,394 Prozent; Herkunft und Regeln der 796 benötigen ein versioniertes Manifest. Die historische Betriebssteuerung darf nicht nachträglich ausschließlich als Triplet-System beschrieben werden.

Taxonomie und Missionsdimensionen tragen Versionen. Protokoll, Defektklasse, Funktion, Objekte, Typen, historische/neue Paketversion, Integrationspfad und Budget werden getrennt von MAP-Elites-Verhaltensdeskriptoren geführt. Erzeugte, zulässige, deduplizierte, ausgeführte und verworfene Fälle getrennt zählen. Zeitreihen unterscheiden Ereigniszeit, Codegültigkeit, Importzeit, Labelverfügbarkeit und modellierten Lag. Kein Training mit später verfügbaren Labels; keine ungeprüfte Ablehnung alter Episoden nach Paketupgrade übernehmen.

### 31.17.7 Frameworks in fachlicher Reihenfolge und echte Ein-/Ausgabe

| Stufe / Komponente | Eingabe und Aufgabe | Ausgabe und tatsächlicher Verbraucher | Abnahme |
|---|---|---|---|
| Quellen-/Zustandsaufnahme | Autorisierte reale Quellen oder archivierte Chain-Daten; Digest/Checkpoint, benötigte Objekte/Typen | Gebundener Eingabestand für Decoder, Graph und Ausführung | Fehlendes Objekt, falsche Version, unvollständige Abhängigkeit erkennen |
| Revela / Move-Parser / tree-sitter | Passender Bytecode/Quellcode; Dekompilierung getrennt von Originalquelle | AST, Modul-/Funktions-/Typmodell mit Extraktorversion -> Codewissen/CPG | Digest, ABI, Fehlerstatus und Wiederholbarkeit |
| Skry, MoveScanner, Knowdit | Nachgewiesene vom Checkout unterstützte Eingaben/CLI | Statische Fakten/Hinweise -> geprüfte Propertykandidaten und Graph; keine automatische Bestätigung | Reale Prozesse, Exitcode, native Ausgaben, Positiv-/Negativreferenzen |
| Movy CLI und native Bibliotheken | Unterstützte Subcommands/Flags laut gepinnter tatsächlicher CLI; passende Quellen, Objekte, Typen und Checkpoint | Analyse, Tests, Ausführung, Trace/Replay und native Artefakte -> Ergebnisnormalisierung | Je Capability Befehl, Caller, Eingabe, Ergebnis und Ressourcen; kein Schluss aus Binarypräsenz |
| Sui-/Move-Prover, Certora falls konkret verfügbar | Übersetzbare Spezifikation und passender Compiler/Backend | Gegenbeispiel, Beweisstatus oder unbekannt -> Evidenzprüfung | Toolversion, Annahmen, Non-Vacuity, Fehler/Timeout; kein fiktiver Certora-Adapter |
| Z3 / cvc5 | Dieselbe gehashte, quellengebundene Formel und dokumentierte Theorie | sat/unsat/unknown/error/timeout -> methodisch eingeordneter Prüfschritt | Widerspruch und gemeinsame Vorverarbeitung prüfen; zwei Solver sind nicht automatisch zwei unabhängige wirtschaftliche Zeugen |
| Lokales Replay / PARALLAX | Exakte Zustandsbindung und versioniertes Testartefakt | Tatsächlicher Replay-Rücklauf und Kontrolllauf -> unabhängige Validierung | Kein Erfolg aus statischem Messwert oder booleschem Callerparameter |
| Speicher-/Feedbackpfad | Normalisierte Framework-Rückgabe plus Herkunft | Dauerhafte Episode, Graphrelation, Atlasbezug -> nächste nachvollziehbare Auswahl | Prozessneustart, deduplizierter Reload, Upgrade-Invalidierung |

Movy ersetzt Belobog nicht allein durch seinen Namen und enthält nicht automatisch die gesamte frühere Steuerung. Versioniertes Inventar trennt native Movy-Crates, interne/private/public Funktionen, SHADOW-Root-Crates, Adapter und CLI-Capabilities. Zahlen wie 488/601/~600 sind ohne Zählregel kein Abdeckungsbeweis. Nicht jede interne Funktion braucht einen Adapter; jede benötigte fachliche Capability braucht einen nachgewiesenen Aufrufer. Vorhandene `eval.json`/JSONL/Traces als native Belege weiter referenzieren, bis ein schema- und inhaltsgleicher Consumer nachgewiesen ist.

### 31.17.8 Rust, Python, JAX und Hardware

Rust behält Prozesssteuerung, typisierte Grenzen, exakte Daten, Ressourcenlimits und die bestehenden gebundenen Crates. Python behält geeignete Graph-/Kognitions-/Numerik- und Researchaufgaben. Kein pauschaler Rewrite und keine zusätzliche unverdrahtete Crate. Erst den Verbraucher anschließen, dann einen gemessenen Engpass optimieren.

CPU-FP64-Referenz zuerst; SciPy-CSR oder vorhandene NumPy-Lösung gegen Residuum und asymmetrische Referenzen prüfen. `jaxlib` ist die Laufzeitbibliothek, kein neues mathematisches Modell. JAX lohnt gegebenenfalls für wiederholte Batches/Autodiff; Compilezeit, Formänderungen, Transfer und FP64-Konfiguration gehören in die Messung. `jax.experimental.sparse` wird offiziell als experimentelle Referenz und nicht für performancekritischen Einsatz empfohlen. Aktuelle GPU-Pakete nicht ungeprüft für GTX 1060/Pascal oder Jetson übernehmen. Azure ohne GPU erhält keine CUDA-Beschleunigung durch Paketinstallation.

THF/Hypergraphen, temporale Modelle und HDC bleiben einzeln zuschaltbare Vergleichsvarianten mit Ablation gegen einfachere Baselines. Kein neuer Forschungsname begründet eine produktive Abhängigkeit. Die neueste Zwei-Knoten-Planung darf ohne Jetson laufen; historische Jetson-/PC-Erfahrungen, Daten und Rollen bleiben als Migrationsquellen und Fähigkeitsanforderungen erhalten.

### 31.17.9 Umsetzung, Plattformen und Abnahme

1. **Inventar/Revision:** aktuelle Claims, Checkout und Tool-/Datenmanifeste einfrieren; fehlende Caller und vorhandene funktionierende Pfade aus dem Index benennen. Shared Dirty-Änderungen nicht überschreiben.
2. **Verträge:** obige IDs, Ein-/Ausgaben, Writer/Leser, Fehlersemantik und Dauerhaftigkeit pro Capability konkretisieren. Keine neue globale Pflichtdatenbank vor Vergleich.
3. **Ein Referenzpfad:** Quelle -> Analyse -> normalisiertes Ergebnis -> dauerhafte Episode/Graph -> veränderte Folgeauswahl. Zuerst auf isolierten Beständen, anschließend auf derselben versionierten VM-Revision.
4. **Frameworkportfolio:** passende Stufen parallel innerhalb CPU-/RAM-/I/O-Limits, Parser und fehlerhafte Rückgaben unabhängig testen. Compiler-/Solverabhängigkeiten in Manifesten pinnen.
5. **Datenbank-/Policyvergleich:** gleiche Eingaben und Ergebnisprüfungen; erst bei belegtem Vorteil Promotion. Historische Bestände bleiben bis zum Restore-/Paritätsnachweis unverändert.
6. **Cloudaufteilung:** Codespaces für reproduzierbare Entwicklung/Indexierung; GitHub/Azure DevOps für dieselben versionierten Tests und Artefakte; Ziel-VM für native Integration, Telemetrie und Dauerlauf. GitLab nur mit eigenem konkreten Paketnutzen, keine dritte konkurrierende Statusautorität. Wiki/Suche projizieren Git-Revisionen und verlinken Belege.
7. **Betrieb:** Watchdog/Timeout/OOM/Disk-full/Dienstneustart, Restore, stale Daten und verloren gegangene Acks prüfen. Dashboard verbindet run_id mit Host, Git/Binaryhash, Tool, Datenalter, CPU/RSS/Swap-I/O/SSD, Queuealter, Exitcode und Evidenzpfaden. Anzahl gestarteter Prozesse ist kein Erfolgskriterium.

Coordinator verteilt disjunkte Dateien; Implementer meldet Code/Tests/Fehler und nächste Abhängigkeit; unabhängiger Reviewer reproduziert gezielt; ein VM-Owner führt den Canary aus. Dieselbe Revision und deren Artefakte sind die Abnahmebasis. `progress`/`coordination` bleiben beim bestehenden einen Writer. Ein Commit ist keine Installation, ein Test kein vollständiger Produktionsnachweis und ein Modellscore keine bestätigte Schwachstelle.

### 31.17.10 Primärquellen der technischen Gegenprüfung

- [ArcadeDB PostgreSQL/ADBC](https://docs.arcadedb.com/arcadedb/how-to/connectivity/postgres): Arrow-Ergebnisbatches über PostgreSQL-Treiber; kein Beleg universeller Zero-Copy über alle Schichten.
- [ArcadeDB Bolt und Typgrenzen](https://docs2.arcadedb.com/arcadedb/how-to/connectivity/bolt): exakte große Zahlen separat absichern.
- [Apache Arrow IPC](https://arrow.apache.org/docs/cpp/api/ipc.html): mögliche Allokationen unter anderem bei Kompression.
- [SQLite WAL](https://www.sqlite.org/wal.html): gemeinsame Hostgrenze und ein Writer; kein verteilter Queueersatz.
- [JAX Sparse](https://docs.jax.dev/en/latest/jax.experimental.sparse.html) und [Installation](https://docs.jax.dev/en/latest/installation.html): Wartungs-/Leistungswarnung und konkrete Plattformgrenzen vor Installation prüfen.


<a id="proactive-architecture-and-diagram-preservation-20261124"></a>
### 31.17.11 Proaktiver Atlas-/Leontief-Kreislauf und vollständige Gesamtzeichnung

**Korrektur der Reichweite:** Die heutige [Forschung mit zwei Teilen](docs/plans/antigravity-20261124/Phasenverschobene%20Multi-Graphen-Kog.md) beschreibt eine weitergehende Laufzeitarchitektur als das Dokumentations-Aufwandsmodell aus PKG-28C. Leontief/DIIM und Atlas dürfen proaktiv neue Prüfprioritäten, fehlende Eigenschaften, zusammenhängende Defekt-Hypothesen und Framework-Aufträge vorschlagen. Die Wirkung entsteht durch ihre Verbindung mit Move-Semantik, Domänenwissen, Ausführung und überprüftem Erfahrungsspeicher. Die Modelle beweisen für sich keinen Defekt. Eine Beschränkung auf starre historische Triplet-Listen ist kein Zielvertrag.

Die [Original-Hauptzeichnung, PDF S. 3](docs/plans/antigravity-20261124/hauptplan%20zeichung.pdf#page=3) bleibt Referenz der vorhandenen Gesamtkette. Die folgende Zeichnung ist eine **ergänzende Zielstruktur**, keine Behauptung bereits laufender Komponenten:

```mermaid
flowchart TD
  S["Versionierte Move-Quellen, Bytecode, Checkpoints und Domänenwissen"] --> K1["Cognitiv 1: Quellenabgleich und fünf Wissensklassen"]
  K1 --> G["Programm-, Zustands-, Wirtschafts- und Kausalkarte; AST/CFG/DFG/CPG"]
  G --> A["Atlas: gemeinsame IDs, Properties, Versionsdiffs und offene Prüfpflichten"]
  A --> K2["Cognitiv 2: Leontief/DIIM, zeitliche Kopplung, Unsicherheit und Prüfhypothesen"]
  M["Sophia, Cognee-Retrieval, PUMA und Graphnosis; versionierte Erfahrungen"] --> K2
  K2 --> P["Policy: Budget, Exploration, Wiederholungsvermeidung und Frameworkauswahl"]
  P --> R["Rust-Controller: typisierte Aufträge, Limits, Queue und Prozessaufsicht"]
  R --> ST["Revela, Parser, Skry, MoveScanner und Knowdit"]
  R --> MO["Movy: passende Analyse-, Ausführungs-, Test-, Trace- und Replay-Capabilities"]
  R --> FO["Move/Sui-Prover, verfügbare Certora-Anbindung und passende Solver"]
  ST --> EV["Typisierte Rückgaben und unveränderte native Artefakte"]
  MO --> EV
  FO --> EV
  EV --> V["Unabhängige Prüfung, Kontrollfall und gebundener lokaler Replay"]
  V --> K3["Cognitiv 3: fachlicher Status, Ursache, Datenqualität und beobachtete Wirkung"]
  K3 --> D["Persistenter Commit, Outbox, Provenienz und bestätigte Projektionen"]
  D --> M
  D --> A
  D --> N["Nach Neustart: nachvollziehbare veränderte Auswahl oder begründete Wiederholung"]
  N --> P
  R -.-> T["Durchgängige Telemetrie: Host, Run, Version, Datenalter, Ressourcen, Fehler und Rückstau"]
  D -.-> T
```

**Konkrete proaktive Aufgaben statt bloßer Scores:**

| Auslöser | Atlas-/Modellarbeit | Übergabe an bestehende Module | Überprüfbarer Nutzen |
|---|---|---|---|
| Neuer Quellen-/Paketstand | Betroffene Funktionen, Typen, Objektbindungen und Properties bestimmen | Versionsdiff und Invariantensynthese erhalten genau diesen Ausschnitt | Veraltete Ablehnungen gezielt invalidieren; unveränderte Fälle bleiben erhalten |
| Fehlende Property oder unvollständiger Wissenspfad | Domänenregel und tatsächliche Code-/Zustandsrelation verbinden | Typisierter Propertykandidat mit Annahmen, Herkunft und Validierungsbedarf | Übersetzbare, nicht-vakuose Prüfung statt bloßem Textvorschlag |
| Relevante schichtübergreifende Abhängigkeit | Modellierte direkte/indirekte Sensitivität und Unsicherheit ermitteln | Planner erhält begrenztes Prioritäts-/Budgetsignal | Auswahlgrund und Gegenvergleich zur Baseline protokollieren |
| Zeitversetzte Anomalie | Ereigniszeit, Versionszeit, Lag und Datenlücke auseinanderhalten | Passenden historischen Prüfstand und Referenzfall auswählen | Kein Join inkompatibler Zustände; Replay und Modellvorhersage getrennt |
| Stagnation oder viele technische Abbrüche | Wiederholung, Toolfehler, ungültige Eingabe und wirkliche Gegenbeispiele trennen | Harness-/Input-Reparatur oder alternatives Framework, innerhalb bestehender Claims | Fehlerquote sinkt, ohne technische Ausfälle als negative Fachlabels zu lernen |
| Verzögert eintreffendes Prüfergebnis | Ergebnis an ursprünglichen Auftrag/Policy/Property binden | Deduplizierte Erfahrung und nächster Reload | Keine doppelte Belohnung oder falsche Zuweisung an eine inzwischen andere Mission |

Der Modellpfad darf daher mehr leisten als Ranking, benötigt aber für jeden ausgegebenen Auftrag eine ausführbare Schnittstelle. Ein Eigenvektor allein erzeugt keine korrekte Move-Invariante; Semantik-/Propertygenerator, Compiler, Kontrollfälle und native Tools bilden die notwendige Umsetzung. Differenzierbare Sensitivität darf nicht mit Differenzierbarkeit einer diskreten Programmaussage verwechselt werden.

### 31.17.12 Phasen, Graph-Erweiterungen und Compute konkret abgrenzen

Die kognitiven Verantwortungen und technischen Zeitskalen sind **verschiedene Achsen**. `Cognitiv 1 -> Cognitiv 2 -> Exec -> Cognitiv 3` ist eine mögliche erklärende Ansicht, keine Pflichtarchitektur oder zusätzliche KI-Aufrufkette (Master §48.9/§48.11). Erkenntnis, Ausführung und Vertrauen bleiben adaptiv verbunden. `T0..T3` beschreibt die Aktualisierungs-/Rechenfrequenz, nicht feste aufeinanderfolgende Pflichtphasen.

| Zeitskala | Aufgaben | Datenaustausch und Schutz |
|---|---|---|
| T0 Ausführung | Bereits vorbereitete Aufträge und aktuelle freigegebene Parameter verwenden | Kein synchrones LLM, großer Graphscan oder Modelltraining pro Ausführung; begrenzter lokaler Cache |
| T1 Analyse | Statische Fakten, Traces, Deduplikation, geeignete Solver-/Proveraufträge | Begrenzte Queues, tatsächliche Toolrückgaben und per Job messbare Fehler |
| T2 Planung/Modelle | Atlasdiffs, Sparse-Leontief/DIIM, Hypothesen und Frameworkportfolio | Unveränderliche Parametergeneration; Aktualisierung atomar; bestehender Lauf bleibt revisionsgebunden |
| T3 Konsolidierung | Episoden, zeitlich getrennte Kalibrierung, Retrieval und Erfahrungsverdichtung | Rohbelege erhalten; Ableitung widerrufbar; Writerzuständigkeit und Restore nachgewiesen |

**Graphen:** AST/CFG/DFG/CPG werden nicht durch ArcadeDB oder HDC ersetzt. Temporale Hyperkanten speichern Gruppen mit Rollen, Ordnung und Gültigkeit, die bei bloßer Paarprojektion verloren gehen können; als Hyperkanten-Entitäten lassen sie sich auch in einem Propertygraph modellieren. MAGMA-artige Temporal-/Causal-/Semantic-/Entity-Ansichten sind logische Kantenräume und erzwingen nicht vier physische Datenbanken. HDC/FHRR dient kompakter Ähnlichkeit, Neuheit oder Retrieval; Original-IDs, genaue Beziehungen und überprüfte Negativfälle bleiben erhalten. Approximate Filter benötigen gemessenen Recall, OOD-/Unsicherheitsstatus und eine Route zur exakten Prüfung. Kein unsicherer Treffer darf als dauerhaft sicherer Pfad aussortiert werden.

**Leontief-Erweiterung:** Lineares gedämpftes Abhängigkeitsmodell, nichtlinear gekapptes DIIM, zeitlicher Lag und Clearingmodell erhalten getrennte Modell-IDs. Koeffizienten, Einheiten und Beobachtungsdaten werden nicht zwischen Dokumentationsstunden, Poolreserven, Wahrscheinlichkeiten und Schadensgrößen vermischt. Die Forschungsdatei kennzeichnet mehrere Rechnungen selbst als stilisierte Simulation oder analytische Kostenprojektion. Daraus folgen weder 109,9x Systembeschleunigung noch eine universell bessere Policy. Fehler-/Residuen-, Kapazitäts- und Konvergenzprüfung bleibt pro Modell notwendig.

**Begriffskollision THF:** Der heutige Plan nennt Temporal/Topological Hypergraph Features; der zweite Forschungsteil meint Three-Factor Hebbian Learning mit Eligibility Traces. Dafür getrennte IDs, Datenfelder, Tests und Quellen führen. Kein Agent darf die gleiche Abkürzung als fertige gemeinsame Implementierung behandeln. Transfer-Entropie liefert gerichtete prädiktive Information und Hypothesen, keinen automatischen kausalen Beweis.

**Compute:** JAX/jaxlib, CPU-CSR, CUDA/cuSPARSE und gegebenenfalls PyTorch/PyG sind austauschbare Rechenbackends für definierte Teilaufgaben, keine gemeinsame Pflichtinstallation. JIT/Transfer/Batchgröße, FP64-Konfiguration, Geräteunterstützung und Gesamtzeit messen. Blackwell-/CUDA-13-Paperergebnisse sind kein Nachweis für GTX 1060 oder Jetson. Fehlende GPU auf einer Heavy-VM lässt sich nicht durch Installieren von CUDA ersetzen. Research-Begriffe ohne geprüften Code/Endpoint werden als Vorschlag geführt.

### 31.17.13 Eine Heavy-VM, Jetson, lokaler PC und Cloud als Rollenvertrag

Aktueller Nutzerwunsch: eine primäre Heavy-VM plus nutzbare Jetson-/PC-Rollen und unterstützende Cloud-Dienste. Der jüngste Boardauftrag #417 untersuchte dagegen zwei Knoten ohne Jetson. Dies ist im nächsten Coordinator-Dispatch explizit abzugleichen. Der Kernbetrieb darf verfügbare Edge-Beschleunigung nutzen und muss bei Ausfall anhand benannter Ersatzrollen weiterarbeiten können; keine unbemerkten zweiten Gedächtnis-Writer.

| Rolle | Geeigneter Umfang | Keine implizite Zusage |
|---|---|---|
| Eine Heavy-VM, bevorzugtes Ziel explizit konfigurieren | Native Frameworks, Controller, Python, maßgebliche persistente Graph-/Episodenbestände, Telemetrie | Noch keine vollständige Azure-Abnahme aus einem lokalen Unit-Test ableiten |
| Jetson Orin Nano | Gebündelte Voranalyse, kompatible Vektor-/HDC-Experimente, historische lokale Wissensquellen und Edge-Überwachung | Kein ungemessener FP64-/Tensor-Core-Speedup, kein zweiter autoritativer Episodenbestand |
| Lokaler PC/Windows/Ubuntu | IDE/MCP/Swarm, Abfragen, bestehender Neo4j-Spiegel, begrenzte statische Jobs | Keine ungeprüften neuen GPU-Abhängigkeiten und keine Überlastung durch parallele Gesamtbuilds |
| BigQuery/Cloudspeicher | Historie, Aggregation, Datenanalyse, Sicherungen, nachgewiesene Import-/Exportjobs | Cloudverfügbarkeit allein beweist weder Datenfrische noch aktuellen Consumer |
| Foundry/Vertex/Gemini und Wissensindizes | Bedarfsgesteuerte Recherche, Code-/Spec-Vorschläge und revisionsgebundene Wissenssuche | Modellzugang bestätigt keinen Toollauf; LLM darf Evidenzstatus nicht setzen |
| DevOps/GitHub/Codespaces | Gepinnte Entwicklung, Linux-CI, Tests, Artefakte und Wiki-Projektionen | Kein Ersatz der tatsächlichen Framework-/Speicher-/Restore-Abnahme auf dem Zielhost |

Die Schwarm-UI ist eine Sicht auf Arbeit, nicht der alleinige Projektzustand. Mitglied, Sitzung, Auftrag, Test und Deployment sind getrennte Einheiten. Gegenwärtige Mitgliedszahlen dynamisch abfragen; historische 60/64/78 nicht in globale Regeln einbetonieren. Hauptagenten lesen Index, Entscheidung und aktuelle Claims, Spezialisten gezielt die benötigten Capability-/Quellabschnitte.

### 31.17.14 Vollständigkeitsvertrag gegen gekürzte Planfassungen

1. **Original erhalten:** Die [heutige 22-seitige PDF](docs/plans/antigravity-20261124/hauptplan%20zeichung.pdf) und die [Markdown-Fassung §1–§19](docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) bleiben als gehashte Quellen erhalten. Die Desktop-Fassung §1–§6 und neu hochgeladene alte Media-Dateien dürfen nicht als vollständiger aktueller Ersatz verwendet werden.
2. **Diagrammregister:** Gesamtarchitektur S. 3 / Mermaid Z. 59; Releasekette S. 5 / Z. 119; Zwischenleiter S. 11 / Z. 246; fünf Triaden S. 17 / Z. 365. Neue Kurzfassungen verlinken diese Ansichten. Ein Diagrammverlust oder eine entfernte Rolle erfordert eine dokumentierte Nachfolgeentscheidung.
3. **Fortschreibung:** Bestehende Abschnitte ergänzen oder ausdrücklich ersetzen, Parent-/Quellhash, Grund und betroffene Capability-IDs benennen. Keine Kürzung als stillschweigende Freigabe einer schwächeren Architektur behandeln. Ein Kurzbrief ersetzt nie die vollständige Vertragsquelle.
4. **Capabilityregister:** Pro tatsächlich benötigter Movy-/Frameworkfähigkeit erfasst der bestehende Index Quellpfad/Symbol, Sichtbarkeit, Compilerfeature, CLI/Bibliothekszugang, Input-/Outputschema, Caller, Writer/Reader, Fehlerstatus, Artefakt und Abnahmetest. Interne Hilfsfunktion, public Funktion und CLI-Endpunkt werden getrennt gezählt. Rund 600 Symbole bedeuten nicht 600 notwendige neue Dienste.
5. **Änderungsfolgen:** Jeder Adapter-/Backendwechsel prüft die Consumers, genutzten ID-/U256-/Zeittypen, Ressourcen und Restore. Native Ausgabeformate bleiben zugänglich, bis der direkte Ersatz dieselbe Bedeutung nachweislich transportiert. Reine No-JSON-Vorgabe ersetzt diese Semantik nicht.
6. **Ergebnis:** Paket-Owner meldet implementiert/getestet/auf Zielhost ausgeführt jeweils getrennt. Hauptagent aktualisiert den vorhandenen Status erst nach unabhängiger Prüfung. Kein weiteres privates Hauptdokument; Quelle -> Planabschnitt -> Claim -> Code -> Test -> Lauf -> Artefakt bleibt direkt verfolgbar.

Primärquellen zur zusätzlichen Gegenprüfung: [Kùzu-Repository, archiviert](https://github.com/kuzudb/kuzu), [LadybugDB](https://github.com/LadybugDB/ladybug), [MAGMA](https://arxiv.org/abs/2601.03236), [ConformalHDC](https://arxiv.org/abs/2602.21446). Deren Eigenschaften/Forschungsergebnisse sind kein Benchmark auf dem SHADOW-Bestand. ArcadeDBs PostgreSQL-Plugin spricht einen Teil des Wire-Protokolls und die eigene SQL-Semantik; Treiberkompatibilität ist keine vollständige PostgreSQL-Kompatibilität.


<a id="central-knowledge-and-development-plane-20261124"></a>
### 31.17.15 Zentrale Wissens- und Entwicklungsschicht: wenige Dienste, ein verbindlicher Abfragevertrag

**Nutzerpräzisierung vom 24.11.2026:** Ziel ist eine mächtigere zentrale Wissens-/Graphschicht mit wenigen physischen Speichern, nicht eine Sammlung zusätzlicher Graphserver. Mehrere fachliche Karten, Zeitachsen, Wissensklassen und Erinnerungsmechanismen dürfen denselben maßgeblichen Speicher verwenden. Betrieb, Entwicklung und Forschung bleiben dennoch logisch und in ihren Schreibrechten getrennt. Die Zentralisierung darf den Restore und die unveränderten Ursprungsbestände nicht vorwegnehmen.

**Vorrang der älteren fachlichen Korrektur:** Master §48.9/§48.11 und §48.13 unterscheiden Erkenntnis, Ausführung und Vertrauen. Die vier Cognitive-Namen in §31.17.11/12 sind eine mögliche erklärende Ansicht, keine Pflichtpipeline und keine zusätzlichen KI-Aufrufe. Ebenso ist die Frameworktabelle eine Prüfreihenfolge für die Integration, keine serielle Pflichtkette pro Mission. Der Controller wählt tatsächlich geeignete Werkzeuge nach Eingabe, Ziel, Verfügbarkeit und Budget. Ein Schemawechsel darf diese adaptive Eigenschaft nicht abschaffen.

#### A. Ziel mit möglichst wenigen maßgeblichen Zustandsorten

1. **Ein maßgeblicher Graph-/Wissensdienst:** Fachentitäten, Beziehungen/Hyperkanten, Episodenreferenzen, Properties, Taxonomie, Versionsgültigkeit und Provenienz. Hier wird ein Produkt ausgewählt. Neo4j, ArcadeDB und TypeDB werden zunächst als Alternativen verglichen, nicht gemeinsam zu drei neuen Pflichtdiensten erklärt.
2. **Dauerhafte Artefaktablage:** unveränderliche native Ergebnisse, Quellen-/Bytecodesnapshots, Logs und Restorestände nach Digest. Große Blobs gehören nicht automatisch als Graphproperties in den Heap. Ein Speicherort mit Lifecycle und Backup genügt; Cloudreplikate sind ausdrücklich Replikate.
3. **Eine vorrangige Agenten-Suchprojektion:** vorhandene Azure-Suche/Foundry IQ oder ein begründet gewählter anderer Dienst. Sie referenziert dieselben Versionen und liefert Quellen. Cosmos- oder Vertex-Vektorsuche nur zusätzlich, wenn eine andere konkrete Abfrage oder Verfügbarkeit den Doppelbetrieb rechtfertigt.
4. **Rekonstruierbare lokale Projektionen:** CSR/Arrow/HDC/Worker-Caches bleiben beschränkte Ableitungen mit generation_id. Sie sind keine weiteren unabhängig lernenden Wahrheitsquellen. Bestehende SQLite-/Kùzu-/Neo4j-Bestände bleiben bis zu konsistenter Migration und Restore erhalten.

Sophia, Cognee, Graphnosis und PUMA behalten ihre fachliche Rolle. Nach erfolgreicher Migration können ihre öffentlichen Erfahrungs-/Provenienzdaten in einem gemeinsamen Modell liegen; daraus folgt nicht, dass ihre derzeitigen Dateiformate ohne Konversion entfallen. Private Agentennotizen sind von gemeinsamen Projektfakten getrennt.

#### B. Vollständigerer Vergleich der zentralen Graphalternativen

| Alternative | Relevanz für SHADOW | Vor Promotion zu prüfen |
|---|---|---|
| **Neo4j + passende GDS-/Vektor-Funktionen** | Vorhandene Graphhistorie und Cypher-Anbindung; Traversierung, Graphalgorithmen und vektorbasierte Suche in einem Ökosystem | Verwendbare Edition/Lizenz, RAM der GDS-Projektion zusätzlich zum Store, Transaktions-/Zeitmodell, exakte U256-Repräsentation und Wiederherstellung |
| **ArcadeDB** | Graph/Dokument/Vektor/Zeitreihe und verschiedene Protokolle können Dienste konsolidieren | Tatsächlich benötigte Abfragen, JVM/Off-Heap, exakte Zahlen über jeden Treiber, SQL-Dialekt statt pauschaler PostgreSQL-Kompatibilität |
| **TypeDB** | Stark typisierte mehrstellige Beziehungen mit Rollen eignen sich für Property-, Provenienz- und Domänenmodelle | TypeQL-/Schemaumstellung, analytische/sparse Exporte, Zeitreihen und benötigte Suche; kein Drop-in für vorhandene Cypherpfade |
| **SurrealDB** | Record-, Relations- und Vektormodelle in einem System als Konsolidierungskandidat | Relation vs. Record-Link, gewählter Storage-/Betriebsmodus, Transaktionen, Restore und sämtliche Callsite-Konversionen |
| **FalkorDB** | Sparse-Matrix-Graphspeicher, Cypher und kombinierbare Suchindizes | Tatsächliche Query-/RAM-/Persistenzcharakteristik auf dem SHADOW-Korpus; nicht allein aufgrund eines GraphBLAS-Labels auswählen |
| **HelixDB** | Rust-basierter Graph-/Vektor-/Volltextansatz als Vergleich | Query-/SDK-Vertrag, Migration, Betrieb und Erfüllung des gesamten Fachschemas; Rust-Herkunft allein beweist keine Eignung |
| **LadybugDB / gepinntes Kùzu** | Eingebettete Vergleichsbasis bzw. möglicher Migrationspfad für vorhandene Leser | Wartung, Dateikompatibilität, Writerkoordination, paritätische Abfragen und Wiederaufnahme |

**Empfohlene Reihenfolge, noch keine Produktentscheidung:** Erst den vorhandenen Neo4j-/Kùzu-Datenstand und erforderlichen Query-Mix als Referenz einfrieren. Neo4j und ArcadeDB sind naheliegende erste Vergleichskandidaten; TypeDB zusätzlich nur bei konkret erforderlicher Rollen-/n-ärer Schemafunktion, die sonst teuer oder fehleranfällig ist. Weitere Produkte gelangen über eine belegte Fähigkeitslücke in den Test. Kein großes kartesisches Experiment aus allen Datenbanken, Modellen, Clouds und GPUs. Korrektheit/Restore sind Ausschlusskriterien; verbleibende Kandidaten nach End-to-End-Latenz, Gesamt-RAM, Migrationsaufwand und Betriebskosten vergleichen.

**Hyperdimensional ist kein Produktprädikat:** Ein hochdimensionaler Ähnlichkeitsraum, eine n-äre Hypergraphrelation, ein heterogener CPG und ein temporaler Graph sind verschiedene Modelle. Vektor-/HDC-Distanzen ersetzen weder exakte Beziehungen noch Kausalitätsprüfung. Mehrdimensionale Daten brauchen typisierte Achsen und eine dokumentierte Projektion, keinen automatisch zusätzlichen Server.

#### C. Gemeinsame Abfragen für Codex, Antigravity, Cursor und OpenClaw

Alle Editoren benutzen denselben Projekt-/Commit-/Umgebungsvertrag. Die folgende kleine Tooloberfläche ist **Entwurf, nicht bereits installierte MCP-Fähigkeit**. Vorhandene MCP-/OpenClaw-/Workflow-Schnittstellen erweitern oder über eine dünne Fassade verbinden, kein zweites vollständiges Orchestrierungssystem bauen.

| Logische Abfrage | Antwortinhalt und tatsächliche Quelle |
|---|---|
| `project_state(revision, environment)` | Aktueller Dispatch, Claims, Worktree und Release-/Runtimebelege; aus vorhandener Koordination und belegten Deployments |
| `component_contract(component_id, revision)` | Fähigkeiten, Ein-/Ausgabetypen, benötigte Daten, Caller/Consumer, Fehler, Tests und Owner |
| `callers(symbol_id, revision)` / `callees(...)` | Deterministisch ermittelte Kanten; syntaktische, aufgelöste und beobachtete Kanten separat markiert |
| `dataflow(component_id, generation_id)` | Quelle -> Caller -> Input -> Verarbeitung -> Output -> Writer -> Reader -> Folgewirkung, inklusive Typen und Ports |
| `impact(changed_ids, revision)` | Betroffene Consumers, Schemas, Tests, Dokumentabschnitte und Deployments mit Unsicherheitsmarkern |
| `evidence(run_id, environment)` | Werkzeug-/Input-/Binaryversion, Status, native Artefakte, Ressourcen und unabhängige Abnahme |
| `source_search(query, revision, max_output_tokens)` | Kleine zitierte Abschnitte mit Fachkapitel, Dateidigest und Gültigkeit; Vektor/Hybrid nur als Retriever |

Abfragen liefern immer `revision`, `worktree_id`, `dirty_digest` falls relevant, `generation_id`, `observed_at`, `source_refs`, `status`, `stale` und `known_unknowns`. Ein unbekannter Aufrufer ist nicht automatisch unbenutzt. Rust-Makros, Features, Traits/dynamischer Dispatch, Python-Imports, Plugins und subprocess-Aufrufe benötigen Auflösung oder Laufzeittraces. Indexfehler können nicht durch eine selbstsichere LLM-Zusammenfassung behoben werden.

**Aktueller Indexbefund:** `WORKTREE_AST_AND_WIRING_INDEX.json` enthält 3.802 Symbolzeilen, aber nur 55 explizite Call-Edges, 20 Datenflusszeilen und 13 Blast-Radius-Zeilen. Diese Größen belegen ein nützliches Register, keinen vollständigen projektweiten Callgraph. Die bestehenden vier Tabellen weiterführen. Statische Ergebnisse als syntaktisch/aufgelöst kennzeichnen; beobachtete Aufrufketten mit Run-ID ergänzen. Gemeinsame Symbol-IDs verbinden Rust, Python, CLI und Frameworks.

Plugins kapseln Editoranbindung und benötigte Tools; Skills beschreiben die passende Verwendung. Große Architekturtexte werden nicht automatisch in jede Sitzung injiziert. Ein kurzer Projekteinstieg routet auf Auftrag -> Capability -> relevante Quelle/Test -> Artefakt. Hauptagenten halten die Gesamtsicht, Spezialisten erhalten nur den betroffenen Ausschnitt und berichten strukturiert zurück. Kein eingebauter MCP erzeugt allein korrektes Projektwissen.

#### D. Vorhandene Cloudsuche nutzen und mit Codebelegen verbinden

**Lesender Live-Readback am 24.11.2026:** Azure Search `shadow-memory-search`, RG `shadow`, SKU `free`, Status `running`; Index `shadow-plan`: 975 Dokumenteinträge, 23.769.124 Bytes Store, 20.012.776 Bytes Vektorindex. Eine tatsächliche Suchanfrage `Leontief` ergab 48 Treffer, darunter die Komponentenkarte und PKG-28C-Übergabe. Geprüfte Feldnamen: `id`, `chunkId`, `title`, `source`, `content`, `contentHash`, `contentVector`. Cosmos-Konto `shadow-memory-cosmos` ist über ARM sichtbar. Das ist kein Nachweis einer aktuellen Foundry-IQ-Knowledge-Base, Cosmos-Containerabfrage oder Indexfrische für alle neuen Commits.

Der bestehende Index kann erweitert werden, braucht aber explizite Versions-/Umgebungsfelder und strukturierte Codeinformationen. Ein Treffer aus einem UNIT_TEST-Dokument ist kein Produktionsbeleg. Foundry IQ kann einen gemeinsamen API-/MCP-Einstieg zur Wissensbasis liefern; es führt nicht automatisch Rust-/Python-Tests aus. Die technische Verfügbarkeit von Service/Region/SKU/Identität und bestehenden Verbindungen ist vor Einrichtung zu prüfen. Der kostenlose Such-SKU und ein kostenloser Retrieval-Plan sind verschiedene Dinge; kein automatisches kostenpflichtiges Upgrade aus diesem Dokument.

Cosmos DB besitzt integrierte Vektorsuche; Vertex/RAG bietet alternative Retrieval-/Embeddingpfade. Beide können dieselbe gehashte Projektion abfragen, dürfen aber nicht unabhängig neue Projektwahrheiten erzeugen. Für Git-Quellen ist ein kontrollierter Export/Collector erforderlich, soweit kein konkret geprüfter nativer Connector existiert. Keine Behauptung, Foundry IQ indexiere ohne Setup automatisch Git, Aufrufgraph, alle Wiki-Inhalte und laufende VM-Prozesse.

#### E. Automatische Aktualisierung und sichtbare Trennung der Umgebungen

```mermaid
flowchart LR
  C["Commit oder definierter lokaler Dirty-Stand"] --> I["Bestehender AST-/Wiring-Indexer; stabile IDs und Schemas"]
  I --> Q["Gezielte Konsistenz-, Link- und Consumer-Tests"]
  Q --> M["Versioniertes Manifest: Code, Dokumente, Daten und Fähigkeiten"]
  M --> S["Abgeleitete Cloudsuche / Wiki; Indexfrische sichtbar"]
  S --> A["Gemeinsame MCP-Abfragen für alle Editoren"]
  M --> B["Ein Releasebuild und revisionsgebundene Tests"]
  B --> T["Isoliertes Staging auf separatem Datenstand"]
  T --> P["Produktivpromotion derselben Artefakte und Readback"]
  P --> E["Telemetrie und tatsächliche Aufrufbelege"]
  E --> I
```

| Ebene | Zweck / Isolation | Sichtbarer Nachweis |
|---|---|---|
| Lokaler Dev-/Codespaces-Worktree | Disjunkte Codeänderung; eigene venv/Container-/Targetpfade; kein Produktiv-DB-Mount | Branch, HEAD, Dirty-Digest, Claim und Toolchain |
| GitHub-/AzDO-CI | Gepinnte Unit-/Vertrags-/Kombinationstests, Indexdiff und Artefaktbau | Commit, Runner, Befehle, Exit, Tests/Skips, Artefaktdigest |
| VM-Staging | Native Frameworks und Konversion auf isolierter DB-/Checkpointkopie | Host/Release, echte Prozesse, Roundtrip, Fehler-/Ressourcenmessung |
| Produktion | Ein benannter aktiver Release und ein maßgeblicher Writer je Faktenklasse | Deploy-ID, Binaries/Datenversion, Readiness, Rollback und dauerhafte Ergebnisse |
| Wiki/Foundry-Suche/Swarm-UI | Gemeinsame Abfrage- und Arbeitsübersicht über denselben Stand | Indexgeneration und Alter, Board-/Claim-ID, belegter Status; keine Parallelwahrheit |

Trigger sind Git-/CI-Ereignisse oder ausdrücklich ausgelöste lokale Indexläufe. Nicht jede Tastenänderung wird in die gemeinsame Cloud projiziert. Dokumente möglichst aus denselben Verträgen erzeugen; von Hand gepflegte Architekturentscheidungen bleiben reviewbar. Neue Source-/Interfaceversion invalidiert abhängige Caches und Suchchunks. Unveränderte Inhalte nicht neu einbetten. Löschungen mit Tombstone/Versionsbindung behandeln; historische Evidenz nicht löschen.

CI prüft nicht jede theoretische Kombination durch Vollbau. Zuerst benötigte Capabilitypfade und negative Fälle abdecken, dann reale Interaktionen paarweise und ausgewählte gekoppelte Referenzszenarien, danach native Staging-/Dauer-/Restoretests. Einheitliches Testschema über Plattformen; keine identischen unkoordinierten Vollbuilds in GitLab, GitHub und DevOps. Den nächsten Fehler korrigiert ein benannter Paketowner; Cloudsuche/LLM liefert Kontext, keine selbstbestätigte Reparaturfreigabe.

#### F. Geordnete Umsetzung auf den bestehenden Paketen

1. **Quellen-/Entscheidungssynthese:** aktuelle Originale, Diagramme, Gültigkeit und Modell-/Begriffskollisionen abgleichen. Vollständige Textbereitstellung von einer gezielten Abschnittsprüfung und einem Runtime-Nachweis unterscheiden.
2. **Gemeinsamer Abfragevertrag:** bestehende Index-/Ledger-/MCP-Pfade und Cloudindex vermessen; die fehlenden Revisionsfelder und aufgelösten Aufrufbelege ergänzen. Kein neuer Speicher als Voraussetzung dafür.
3. **Zentraler Graphvergleich:** identisches Fachschema und Korpus auf isolierten Kandidaten. Temporale, n-äre, exakte numerische und Property-/Erfahrungspfade gemeinsam testen; einen Zielkandidaten wählen.
4. **Konversion und Wiederaufnahme:** maßgebliche Fakten aus bisherigen Beständen mit Provenienz, Konfliktregeln und Restoreprobe importieren; erst danach doppelte Writer/Dienste kontrolliert ablösen.
5. **Frameworkintegration und Proaktivität:** vorhandene Rust-/Python-/Movy-/Prover-/Scanner-Capabilities nach ihrem konkreten Vertrag anbinden; Modell-/Memorywirkung anhand derselben Run-ID bis zur Folgeentscheidung zeigen. Adaptive Auswahl erhalten.
6. **Release und kontinuierliche Sicht:** CI -> isoliertes Staging -> dieselbe geprüfte Produktion -> indexierte Ergebnisse. Alle Editoren fragen die gleiche Revision ab; aktuelle Produktion ist getrennt vom Entwicklungsbranch sichtbar.

Quellen der Service-/Produktgegenprobe: [Neo4j GDS](https://neo4j.com/docs/graph-data-science/current/introduction/), [Neo4j MCP](https://neo4j.com/docs/mcp/current/), [TypeDB Rollenmodell](https://typedb.com/docs/core-concepts/typeql/entities-relations-attributes/), [SurrealDB Datenmodell](https://surrealdb.com/docs/learn/data-models/architecture), [FalkorDB](https://docs.falkordb.com/), [HelixDB](https://github.com/HelixDB/helix-db), [Foundry IQ API/MCP](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-how-to-retrieve), [Foundry IQ Quellen](https://learn.microsoft.com/en-us/azure/ai-foundry/agents/concepts/foundry-iq-faq), [Cosmos-Vektorsuche](https://learn.microsoft.com/en-us/azure/cosmos-db/vector-search), [Google RAG](https://cloud.google.com/vertex-ai/generative-ai/docs/rag-engine/rag-overview), [Codespaces](https://docs.github.com/en/codespaces/overview), [Azure-DevOps-Umgebungen](https://learn.microsoft.com/en-us/azure/devops/pipelines/process/environments). Eigenschaften dieser Dienste sind keine Messung ihrer Leistung auf SHADOW.


### 31.17.16 Volltext-Gegenprüfung der vier Quellen und verbindliche Modell-/Begriffszuordnung

Die vollständigen Texte wurden einmal für die akzeptierte Gegenprüfung gemeinsam bereitgestellt: Master L1–4613, heutige Forschungsdatei L1–919, Desktop-Hauptplan L1–160 und Forschungsanalyse L1–54. Lokale SHA-256, Zeilenzahlen, tatsächlicher Modellname, Finish-Status und vollständiger strukturierter Rücklauf stehen unter `source-manifest.json#/complete_source_comparison_20261124`. Rücklauf `gpt-6.2-astra-2026-11-17`, `finish_reason=stop`. Die bereitgestellte Masterfassung war ein lokaler Dirty-Snapshot vor dem neuen Eingangshinweis, keine Zusage, dass alle Partnerhunks bereits auf GitHub liegen. Aussagen des Rücklaufs bleiben Quelleninterpretation; Code, Dienste und Benchmarks wurden damit nicht ausgeführt.

| Fachbestand | Für den Umbau zu bewahrender Umfang | Fundstelle im geprüften Master |
|---|---|---|
| Karten/Graphen/Wissen | Vier Karten, getrennte Protokoll-/Ausführungsansichten, sechs Kartografieschichten, fünf Wissensklassen und vier Gedächtnismechanismen; keine Gleichsetzung mit Dienstanzahl | §3.2, §25.3, §25.8, §48.5 |
| Domänentaxonomien | 30 Defektklassen A1–F5, Berührungskanäle, kausale Rollen/Relationen, getrennte Sui-Kategorien, Wissensdomänen, Invariantenfamilien und Ereignistrigger | L411–419, L694–753, L1593–1602, L3868–3873 |
| Exakte Arithmetik | P1–P8 mit getrennt benannten P9/P10-Erweiterungen, U256/Q64.64 und Rundungs-/Akkumulationsgrenzen | §49.14.2, L4347–4357 |
| Zeitliche Metriken | M1–M10 über W1–W5 als Metrik-/Zeitfensternamensraum; strukturelle Kùzu-Abfragen W1–W11 separat | §49.14.2, L4347–4357 |
| Auswahl-/Qualitätsmodelle | Verschiedene Banditrollen, MAP-Elites/Pareto, bedingte Pipelinewahrscheinlichkeiten und Qualitätsscores; weder neues DIIM noch HDC ersetzt all dies stillschweigend | §25.9, §49.6 |
| Markov, Verfügbarkeit, Ertragsmodelle | Absorbierende Zustände/Übergänge und Retry-Annahmen getrennt; Verfügbarkeit und Poisson-Ertrag sind Modellfamilien mit eigener Einheit und Kalibrierung | §24, §49.6.4 |
| Proaktive Erweiterung | Sparse-Leontief/Adjoint getrennt von gekapptem zeitverzögertem Multilayer-DIIM/Clearing; Atlas, Hypergraph-/HDC-/Temporalmethoden als prüfbare Erweiterungen mit eigenen IDs | heutige Forschung L8–31, L58–95, L481–539; Hauptplan L43–50, L93–102 |

**Konflikte vor Konversion:**

- Die Forschung enthält beide Teile mit unterschiedlichen Hardware-/Versions-/Modellannahmen; alte aktive Belobog-Referenzinstanzen passen nicht zum aktuellen Zero-Belobog-Ausführungsvertrag. Historische Daten erhalten, keinen daraus abgeleiteten Neustart alter Instanzen.
- Der Ursprung trennt Erkenntnis/Ausführung/Vertrauen adaptiv. Vier Cognitive-Namen, T0–T3 und F1–F4 sind unterschiedliche Ansichten/Modelle. Keine feste gemeinsame Pflichtpipeline oder vier zusätzliche LLM-Aufrufe.
- Historische Zeitfenster bezeichnen teils Ereigniszahlen/Epochen, teils Dauer, Codeversion oder Integrationszeit. Als `window_id`, Einheit und Definitionsversion speichern; nicht allein über ein gleiches W-Label verbinden.
- THF und TENET sind in Quellen mehrdeutig. Eigenständige Modell-IDs und Quellenpfade verhindern Fehlverdrahtung. Fehlende Formeln und `unknown_url` in der Forschungsdatei sind offene Quellenlücken.
- `373.740`, `4.060 -> 796`, `4.096`, `737.280` und historische `373.520` beschreiben verschiedene Räume/Versionen. Kein neuer starrer Trichter allein aus ähnlichen Zahlen.
- Der aktuelle Master unterscheidet acht Begleitwerkzeuge um Movy; ältere sieben-/zehnteilige Listen zählen andere Rollen. Solverwrapper und gleiche Vorverarbeitung sind keine automatisch unabhängigen Zeugen. Certora nur bei tatsächlich vorhandenem Backend.
- Neo4j gehört zum vorhandenen zentralen Graphbestand. TypeDB und SurrealDB sind zusätzliche Kandidaten der jetzigen externen Recherche, keine aus diesen vier Dateien belegte historische Integration.
- Die Modelldokumente enthalten simulierte und herstellerseitige Beschleunigungs-/Genauigkeitswerte. Keine dieser Zahlen wird durch das bloße Lesen zum gemessenen SHADOW-Vorteil.

**Kontext-/Kostenfolge:** Wiederkehrende Arbeit liest nicht erneut den ganzen Master. Der vollständige Quellvergleich ist jetzt im vorhandenen Manifest wiederverwendbar; neue Aufgaben laden nur passende Kapitel, Capability-/Codebelege und Änderungen seit der gebundenen Revision. Die erfolglose Routerantwort ohne Finaltext und die erfolgreiche Astra-Gegenprüfung sind mit echten Usage-Werten getrennt protokolliert. Keine Behauptung über eine präzise Tokenzahl dieses Desktop-Chats.


<a id="astra-model-framework-matrix-20261124"></a>
### 31.17.17 OpenClaw/Astra: zweimalige Planung, zwei eigene Fachreviews und vollständige Modellmatrix

**Tatsächliche Ausführung:** Native OpenClaw-CLI, Coordinator-Sitzung `3ab4b547-9762-47d1-9e9c-4bd690d13a24`, Lead `shadow-foundry/gpt-6.2-astra`; erster Run `32962dfb-1277-4b7c-a7bb-105e4fbde993`, Status `ok/completed`, nicht abgebrochen. Zwei native Fachsitzungen über `model-router` lieferten Mathematik-/Hardware- und Framework-/Datenfluss-Gegenprüfungen. Eine zweite gezielte Astra-Runde korrigierte zu eng auf Dokumentreview formulierte Rollen, ohne Quellen erneut vollständig zu laden. Beide strukturierten Rückläufe, tatsächliche Session-/Run-IDs und gemeldete Usage stehen im **vorhandenen** [Quellmanifest](docs/plans/antigravity-20261124/source-manifest.json) unter `model_framework_study_20261124`. Dies ist Planung mit statischem Codeabgleich und reiner Rechenprüfung, keine Runtime-/Deploymentabnahme.

Die zwei neuen Quellen wurden vollständig gelesen: [Perplexity-Analyse, 327 Zeilen](docs/plans/antigravity-20261124/Perplexite%20letzte%20analyse%20geminifor.md) und [Mathematik-/SMT-Monographie, 341 Zeilen](docs/plans/antigravity-20261124/DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE%20-%20Kopie.md). Der frühere Volltextvergleich der übrigen Quellen wurde wiederverwendet; aktuelle Code-/Masterabschnitte gezielt mit anderem Hash gelesen. Das zählt nicht als erneute unabhängige Vollprüfung desselben Materials. Die Original-Gesamtzeichnung bleibt vollständig erhalten.

**Leseregel für die folgende Matrix:** P1 bedeutet Anschluss-/Persistenz-/Referenzgrundlagen zuerst, P2 einen begrenzten Pilot nach dessen Voraussetzungen, P3 einen zusätzlichen Forschungsvergleich bei messbarem Bedarf. P1 ist keine sofortige Produktionsaktivierung. Alle Hardwarezuordnungen sind Vorschläge; eine Haupt-VM als Basis, Jetson/PC optional/asynchron. Der tatsächliche optimale Knoten wird mit End-to-End-Zeit, Spitzen-RAM, Transfer, Energie und numerischer Parität ermittelt. Aktuelle Azure-64-GiB-/GCP-96-GiB-Profile nicht vermischen.

| Modell / Framework | Rolle in SHADOW | Vorgeschlagener Hardware-Knoten | Evidenzlage und Reife | Einsatzpriorität |
|---|---|---|---|---|
| Multilayer-DIIM, Kopplung und Lag | Kaskaden-/Lag-Szenarien und Sensitivität; versionierte Prüfprioritäten aus Liquidität, Orakel und Objekt-/Upgradebeziehungen | Haupt-VM CPU; GPU nur bei nachgewiesenem Bedarf und kompatibler Hardware | Etablierte Modellfamilien; Sui-Kopplung/Lag bisher Transfer-/Szenarioplan | P2: begrenzter Pilot |
| HDC/FHRR, Query-Aware SIC, ConformalHDC | Optionaler Ähnlichkeits-/Neuheitsvorfilter für typisierte Traces mit Enthaltung; exakte Deduplikation über Digest | Haupt-VM CPU als Referenz; Jetson optional nach Batch-/Transfervergleich | Literatur/Pilot; fremde Speedups nicht SHADOW; keine lokale Recall-Abnahme | P2: parallel messen; Filter erst nach Recall-Abnahme |
| TENET/CTE, TCNA/MTSAD | Zeitliche Hypothesen aus Chain-/Zustandsdaten; Ops-Metriken getrennt; CTE, TCNA und MTSAD erhalten eigene Modell-IDs | Haupt-VM CPU als Referenz; Jetson optional nach Batch-/Transfervergleich | Mehrere verschiedene Forschungsansätze; lokale Kalibrierung offen | P1 Zeitvertrag; P3 Modellpilot |
| MAGE, TD-Hypergraph, HyperRAG-IHM | N-äre Ereignisse/PTBs mit Rollen, Ordnung und Zeitbindung erhalten; Projektionen bleiben abgeleitet | Haupt-VM CPU; GPU nur bei nachgewiesenem Bedarf und kompatibler Hardware | Forschungs-/Modelltransfer; vorhandener Sync ist kein MAGE-Laufbeleg | P1 Ereignisschema; P2 Projektionsvergleich |
| MAGMA und ZenBrain | Getrennte Gedächtnisansichten und abrufbare Quellen für Sophia/Cognee/PUMA/Graphnosis; Gewichte getrennt von Faktenstatus | VM/PC; Index-RAM und Retrievalkosten offen | MAGMA-Literatur; ZenBrain v4 korrigiert ältere Aussagen; SHADOW-Pilot offen | P2 Ansichten; P3 ZenBrain-Gewichtung |
| MR-HRNN, Clockwork RNN, MSR-HINE; HAT, TGN, DyGFormer, DyG-Mamba | Mehrskalige Drift-/Prognosehypothesen über eindeutig versionierte Fenster | Haupt-VM CPU als Referenz; Jetson optional nach Batch-/Transfervergleich | Literatur aus anderen Datensätzen; lokale Prognosegüte offen | P3 nach einfacher Zeitbaseline |
| Scallop-DSL und DOLPHIN | Typisierte Move-Taint-/Capability-Fakten und nachvollziehbare Ableitungen; probabilistischer Anteil getrennt | Haupt-VM CPU; GPU nur bei nachgewiesenem Bedarf und kompatibler Hardware | Scallop als Datalog/Python-Framework belegt; konkrete lokale Anbindung offen | P2 Faktenparität; P3 DOLPHIN |
| HGT, ORACAL, DeXposure-FM und Claw | Codegraph-Ranking und Protokollexpositionsmodell getrennt; Ausgabe sind gebundene Prüfhypothesen/Quellenbündel | Haupt-VM CPU; GPU nur bei nachgewiesenem Bedarf und kompatibler Hardware | HGT und DeXposure belegt; ORACAL-/Claw-Transfer gesondert abnehmen | P3 getrennte Transferpiloten |
| sLTN | Weiches Ranking zeitlicher/struktureller Propertykandidaten; ersetzt keinen formalen Nachweis | Haupt-VM CPU; GPU nur bei nachgewiesenem Bedarf und kompatibler Hardware | Forschungsframework mit Fuzzy-Semantik; kein Move-Proverersatz | P3 optionale Rangfolge |
| UCB-Varianten | Eine maßgebliche adaptive Auswahl je Ebene; geänderte nächste Entscheidung aus tatsächlichen Erfahrungen nachvollziehbar | Haupt-VM CPU; PC für isolierte Referenz/Review | Mehrere vorhandene Policyrollen dokumentiert; gemeinsame Livewirkung weiter zu belegen | P1 Zustands-/Feedbackparität |
| Sophia III, PUMA/MeTTa, Graphnosis, Cognee | Episode/Regel/Relation/Quelle -> decision_id -> tatsächlicher Auftrag -> Rückgabe -> idempotente Erfahrung -> Folgeentscheidung | Haupt-VM CPU; PC für isolierte Referenz/Review | Codepfade teilweise identifiziert; gemeinsame Runtime-/Restart-Abnahme offen | P1 Persistenz und Folgeentscheidung |
| Markov-9 | Absorptions-/Dauermodell des Prozessjournals; Retry- und empirische Übergänge getrennt | Haupt-VM CPU; PC für isolierte Referenz/Review | Matrix rechnerisch bestätigt; empirische Übergänge/Payout nicht bestätigt | P1 Rechen-/Zustandsreferenz |
| U256/Q64.64; M1–M10; P1–P8 | Exakte Werte, Einheiten, Zeitakkumulation und Propertyreferenzen; keine Float-Konversion exakter Mengen | Haupt-VM CPU; PC für isolierte Referenz/Review | Formeln und neue Rechenreferenz; native Implementierungsparität gesondert testen | P1 exakte Verträge |
| Revela, Move-Parser/tree-sitter | Original-/dekompilierte Struktur unterscheiden; AST/Typen/Symbole mit Bytecode-/Quelldigest | VM CPU; Parserpeak offen | Geplante/existierende Capabilities; kein neuer Prozesslauf dieses Auftrags | P1 Extraktions-/Versionsvertrag |
| Skry, MoveScanner, Knowdit | Aufgabenbezogene statische Hinweise/Fakten liefern und an geeignete Property-/Framework-Verbraucher übergeben | VM CPU; Prozess-RSS offen | Portfolio dokumentiert; kein neuer Prozesslauf dieses Auftrags | P2 nach Caller-/Consumerprüfung |
| Movy v0.0.4; Rust-Controller | Passende native Movy-Capability und reale Aufrufer verbinden; Ressourcen/Ergebnisrücklauf durch Controller steuern | VM CPU; RSS und Parallelität offen | Symbole/Caller teilweise erfasst; keine neue VM- oder Vollfähigkeitsabnahme | P1 bestehende Fähigkeiten verbinden |
| Sui-/Move-Prover, Certora, Z3/cvc5 | Spezifikationen und Formeln tatsächlich prüfen; Ergebnisarten und methodische Unabhängigkeit getrennt | VM CPU; Solver-RSS und Parallelitätskosten offen | Solverthemen/Optionen geprüft; konkrete Binaries/Beweisantworten hier nicht ausgeführt | P1 Vertrags-/Fehlerprüfung |
| PARALLAX | Gebundener lokaler Replay und Kontrollfall; Ausführungsbeleg mit tatsächlichem Zustand | VM; Snapshot-I/O und RAM offen | Vorhandene Plan-/Artefaktrollen; kein Replay in dieser Prüfung | P2 nach Zustand-/Artefaktbindung |


**Vollständiger I/O-Vertrag pro Zeile:** Im Manifest sind zusätzlich Eingabe/Herkunft, Ausgabe, vorgeschlagener Caller/Consumer, Phase, Voraussetzung, Ressourcenunsicherheit, Abnahmetest und Fallback enthalten (`matrix_as_records`). Korrigierte Rollen des zweiten Passes und diese koordinierende Matrix gelten zusammen; die Erstfassung bleibt als Quelle sichtbar. Proaktive Property-/Invarianten-/Kombinationshypothesen im freigegebenen Prüfbereich bleiben Ziel. Die eingefrorene Referenzregression beschränkt nur ihren eigenen Abnahmetest, nicht die gesamten Fähigkeiten des Systems. Keine feste Alle-Framework- oder Vier-Cognitive-Pflichtkette.

#### 31.17.17.1 Nachgerechnete Zahlen und notwendige Korrekturen

- Die 9-Zustands-Matrix liefert ab S0 **3,5289924** erwartete Schritte und **0,074330256** Absorption in S8. `4,12` und `28,4 Minuten` benötigen ein anderes Retry-/Zeitmodell und Beobachtungsbelege. Der Zustandsname ACCEPTED_BOUNTY beweist keine Auszahlung.
- Das Produkt der sechs angegebenen Kaskadenfaktoren `0.945 × 0.882 × 0.824 × 0.910 × 0.765 × 0.840` ist **40,161480939216 %**, nicht 41,20 %. Mit dem Modellprior 0,042 entsteht **1,686782199447072 %**, nicht 1,73 %. Die passende bedingte Kohortenannahme bleibt nötig.
- Bayes bei Prior 0,15, Sensitivität 0,90 und Falschpositivrate 0,10: ein positives Signal **61,363636 %**, zwei **93,461538 %** nur unter bedingter Unabhängigkeit in beiden Klassen. Bei Prior 0,01 ergibt dieselbe Zweiersignalannahme nur **45 %**. Unterschiedliche Methoden oder zwei Reviewer beweisen keine Unabhängigkeit gemeinsamer Fehler.
- `25.500 + 24.576 = 50.076` berichtete Siege, Anteile **50,9226 % / 49,0774 %**. `37.557 / 50.076 = 75 %`; die übrigen Ergebnisse sind ohne Einzeljournal nicht automatisch UNSAT. Das Dokument liefert Aggregate, kein hier geprüftes 50.076-Rennen-Manifest.
- HDC-Speicherrechnung für 373.740 Einträge: Binär D=2048 **91,245 MiB**, int8 D=2048 **729,961 MiB**, Float32 D=768 **1.094,941 MiB**. Die Repräsentationen unterscheiden sich fachlich; Speicherersparnis allein bestätigt weder gleichen Recall noch berichtete fremde Beschleunigungsfaktoren.
- `SAT`, `UNSAT`, `unknown`, Timeout, Fehler und widersprechende Antworten sind verschiedene Ergebnisse. Der erste Finisher eines Solverrennens ist kein Wahrheitsbeweis. Gleicher Formelhash reicht ohne korrekte Modellierung/Interpretation nicht aus.

#### 31.17.17.2 Primärquellen statt pauschalem Reifegrad „hoch“

[TENET 2021](https://arxiv.org/abs/2109.04565) ist eine temporale CNN für automobile CPS; [TENET 2026](https://arxiv.org/abs/2610.32337) ein Time-point Encoding Network. Beide sind von Conditional Transfer Entropy zu trennen. [ZenBrain v4](https://arxiv.org/abs/2604.23878v4) korrigiert die Übertragung von Benchmarkangaben: 91,3 % relativ zur Vollkontext-Baseline betrifft einen bestimmten Scoring-Testarm, nicht das ganze Siebenschichtsystem; die Tokenreduktion im Antwortschritt zählt Gedächtnisaufbau nicht mit. [DeXposure-FM](https://arxiv.org/abs/2602.03981) modelliert Kreditexposition, keine Move-Aufrufbeziehungen. [HGT](https://arxiv.org/abs/2003.01332), [Scallop](https://www.scallop-lang.org/), [ConformalHDC](https://arxiv.org/abs/2602.21446) und [sLTN](https://arxiv.org/abs/2608.11136) haben konkrete wissenschaftliche bzw. technische Quellen; deren SHADOW-Transfer wird separat geprüft. Aktuelle [cvc5-Optionen](https://cvc5.github.io/docs/latest/options.html) nennen CryptoMiniSat/CaDiCaL/Kissat; die tatsächlich gepinnte Binary und Buildunterstützung sind vor Verwendung zu prüfen.

#### 31.17.17.3 Drei vollständige Integrationsvarianten und Anschlussbefund

1. **Referenz erhalten:** bestehende SQLite-Episoden, lokale Kùzu-Leser und globale Neo4j-Beziehungen mit einheitlichen IDs/Generation zusammenführen. Niedrigster Eingriff; verteilte Versionen und Writer bleiben der zu prüfende Risikopunkt.
2. **Zentrales Neo4j plus abgeleitete CSR/Arrow:** ein maßgeblicher Fakten-/Episodenvertrag, native Artefakte nach Digest, ein nachvollziehbarer Projektionsexport für Atlas/DIIM. Bekannte Controller-Leser helfen beim Anschluss; RAM inklusive Projektion, Edition, n-äre Rollen und exakte Zahlen separat testen.
3. **Zentrales ArcadeDB plus derselbe CSR/Arrow-Vertrag:** Konsolidierungspotenzial mit gleichen Fakten, Abfragen und Consumers; Treiber-/Dialektparität, JVM-/Off-Heap und Restore messen. Das Fachreview fand die Brückenklasse, aber keinen Anwendungsaufruf im untersuchten Ausschnitt. Eine vorhandene Klasse ist kein angeschlossenes Produktionsbackend.

Alle Varianten werden nacheinander auf demselben isolierten Snapshot verglichen. Erst semantische/exakte Parität und Restore, dann p50/p95 kalt/warm, Gesamtspeicher, I/O und Betriebsaufwand. Keine drei neuen Produktionswriter. Kein Modellpilot setzt bereits eine Graphmigration voraus. Der gefundene lokale Sync-Aufruf sowie Neo4j-/Kùzu-/Graphnosis-Leser sind statische Fundstellen; produktive Revision und Consumerwirkung müssen gesondert nachgewiesen werden.

#### 31.17.17.4 Geordnete Pakete und bleibende Abnahme

Indexer erweitert die bestehenden Capability-/Caller-/Consumer-Kanten nach Revision und Auflösungsgrad. Evidenzreview pflegt exakte Rechenreferenzen und negative Fälle. Knowledge Engineering führt einen isolierten Fakten-/Restorevergleich. Framework Engineering bindet reale Ausgaben an tatsächliche Leser, ohne neue unverdrahtete Crates. Ein VM-/Releaseowner übernimmt erst danach dieselbe CI-Revision ins Staging. Diese Pakete sind Empfehlungen, keine Überschreibung bestehender Claims.

Die Referenzepisode verbindet `Snapshot -> decision_id A -> tatsächliche ausgewählte Fähigkeit -> run_id/Artefakt -> persistente Episode -> Neustart/Readback -> decision_id B mit parent_decision_id`. Gegen dieselbe Policy ohne Episode prüfen. Eine unveränderte, begründete Entscheidung ist zulässig; sie belegt keinen Priorisierungsgewinn. Modelle dürfen sich enthalten; technische Ausfälle sind weder Falsifikation noch Erfolg. Erst nach diesem Anschlussnachweis werden zusätzliche Modellvarianten oder Parallelität erhöht.

<a id="edge-compute-thf-jax-jetnemotron-quamba-20261124"></a>
### 31.17.18 Erweiterung: Jetson-Rechenschicht für Mathematik und lokale Modellinferenz

**Zweck und Status:** Ergänzung zur Modellmatrix §31.17.17 und zum zentralen Wissens-/Entwicklungsvertrag §31.17.15. Primärquellenprüfung am 24.11.2026; Architekturvorschlag, keine Installation, Hardwareabnahme oder neue Evidenzstufe. Die Nutzeranforderung meint hier THF als **Three-Factor Hebbian Learning**. Eine gleichlautende Abkürzung für Hypergraph-Features darf nicht stillschweigend dieselbe Modell-ID erhalten. Bestehende adaptive Frameworkrollen und Graph-/Gedächtnisfähigkeiten bleiben berücksichtigt.

| Kandidat | Aufgabe / Eingabe | Gebundene Ausgabe und Consumer | Voraussetzung / Referenztest |
|---|---|---|---|
| THF / Eligibility Traces | Entscheidungskontext, vorangehende Aktionen, Zeitabstand und späteres validiertes Ergebnis | Begrenztes Policy-Update mit decision_id, Attribution und Policyversion an einen zuständigen Policy-Writer | Verzögerter Reward, kein doppeltes Credit, fehlende Evidenz, zeitlicher Zerfall und Upgrade-Invalidierung testen; Softwaretransfer aus der Literatur, keine belegte SHADOW-Lernwirkung |
| JAX CPU / jit / vmap / grad | Typisierte DIIM-/Leontief-Matrizen, Lag-Zustände, Szenarien und Einheiten aus versionierter Graphprojektion | Gebündelte Szenario-/Sensitivitätswerte an Atlas/Planung mit Modellrevision, Residuum und Fehlerstatus | SciPy/NumPy-Referenz; Stabilität, Einheiten, Konditionierung, dtype und End-to-End-Latenz prüfen; lineares System lösen statt explizite Inverse |
| JAX GPU / jaxlib | Dieselben numerischen Verträge, größerer passender Batch | Dieselbe Ausgabe; Backendwahl darf Semantik nicht ändern | Tatsächliches ARM64-/JetPack-/CUDA-/Wheel-Profil prüfen; Compile-, Transfer- und Shared-Memory-Kosten mitmessen |
| CSR / SciPy / native cuSPARSE | Dünnbesetzte Kopplungs- und Graphprojektionen | Exakte Struktur und numerisch geprüfte Aggregationen; kein zweiter Faktenmaster | Gegen JAX und CPU auf identischem Problem messen; jax.experimental.sparse ist kein pauschaler Produktions-Performancefavorit |
| Jet-Nemotron / JetBlock | Abgegrenzter Quell-/Bytecode-/Trace-Ausschnitt, Domänenbeziehungen, Defektwissen und relevante Episoden | Quellengebundene Prüf-/Propertyhypothesen, Klassifikation, Routing oder Enthaltung an Controller/Property-Consumer | JetBlock ist ein Linear-Attention-Baustein mit dynamischer Faltung, keine Graphdatenbank; konkrete Modell-/Kernel-/Exportkompatibilität prüfen |
| Mamba / Quamba 1–2 | Geordnete Ereignis-/Trace- oder passende Modellkontexte | Zustands-/Kandidatenvorschläge an denselben Vertrag; Originaldaten bleiben abrufbar | Quamba quantisiert Mamba-Architekturen; nicht automatisch Jet-Nemotron-kompatibel. Instruktionsqualität, Recall, Modellgröße und Quantisierung getrennt testen |
| TensorRT Edge-LLM | Tatsächlich unterstütztes exportiertes Modell und begrenzter Request | Lokale Inferenz mit Modell-/Engine-Digest, Laufzeit und Ressourcenbeleg | Aktuelle Supportmatrix und installiertes JetPack/L4T/CUDA/TensorRT abgleichen; Nemotron-Familienunterstützung beweist keine JetBlock-Unterstützung |

#### 31.17.18.1 Gemeinsamer Datenfluss und vollständiges Chainwissen

Vorgeschlagener Anschluss: versionierte Chain-/Package-Artefakte -> Extraktion von AST/CFG/DFG/CPG und Domänenbeziehungen -> maßgeblicher Graph-/Episodenbestand -> zwei asynchrone Consumer: (a) CSR/Arrow-Projektion für Leontief/DIIM/Atlas, (b) aufgabenspezifischer Kontext für lokales Modell oder Foundry. Beide Ergebnisse gehen mit Quellen- und Versionsbindung an die adaptive Auswahl; native Movy-/Prover-/Scanner-/Replay-Ergebnisse werden anschließend mit idempotenter Episode zurückgeführt. Keine feste serielle Alle-Framework-Kette und kein LLM-Aufruf pro PTB als neue Pflicht.

Der vollständige Chain-Bytecode wird **inkrementell indexiert**, nach Paketdigest dedupliziert und als Originalartefakt erhalten. Änderungen invalidieren betroffene Abhängigkeiten/Projektionen. Ein kleines lokales Modell erhält den relevanten Ausschnitt mit Quellen-IDs, nicht den gesamten Chainzustand im Kontext. Mamba-Zustand und Modellgewichte ersetzen keine verlustfreie Datenbank, historischen Bytecode oder reproduzierbaren Checkpoint. Ein zentraler Faktenvertrag kann n-äre/temporale Beziehungen darstellen; HDC, CSR und Modellzustände sind abgeleitete Arbeitsdarstellungen, keine zusätzlichen konkurrierenden Master.

Three-Factor-Lernen ist eine optionale Methode für verzögerte Zuordnung von Erfahrung: ein früher gesetzter Eligibility Trace wird erst durch ein späteres, geeignet validiertes Signal gewichtet. Dieser Transfer wird gegen dieselbe Policy ohne Update getestet; er schreibt keine Solver-/Replay-Fakten um. Leontief/DIIM liefert modellierte Wirkung/Sensitivität, keine gemessene Auswirkung. Exakte U256-/Q64.64-Werte verbleiben bei dafür geeigneten exakten Routinen.

#### 31.17.18.2 Jetson-Ressourcen und kompatible NVIDIA-Laufzeiten

Vor Umsetzung rein lesend Gerät, RAM, JetPack/L4T, CUDA, TensorRT, Compute Capability und bestehende Speicher-/Supervisorlast erfassen. Jetson CPU/GPU teilen Systemspeicher; Modellgewichte allein sind kein vollständiger RAM-Bedarf. JAX dokumentiert initial 75 % GPU-Vorallokation; Allokationspolitik und Spitzenbedarf sind im isolierten Pilot zu begrenzen und gemeinsam mit Inferenz zu prüfen. Kein blindes JetPack-Upgrade, keine Änderung der bestehenden OpenClaw-Modell-/Gatewaykonfiguration.

Quamba berichtet Mamba2-8B-Inferenz um 13 Token/s auf Orin Nano 8 GB in seiner eigenen Konfiguration. Das ist ein Machbarkeitsbeleg der Autoren, keine lokale SHADOW-Messung oder Zusage gleichzeitigen Betriebs aller Komponenten. Das Repository nennt Ampere+, CUDA 12.1+ und mindestens 24 GB GPU-Speicher zur Quantisierung eines 8B-Modells; Kalibrierung/Erstellung kann daher auf einen geeigneten anderen Knoten gehören. Erst kleinere passende Modelle vergleichen, bevor ein großer Kandidat die Edge-Supervision verdrängt.

TensorRT **Edge-LLM** getrennt vom Rechenzentrumsprodukt TensorRT-LLM prüfen. Die aktuelle Edge-Supportmatrix enthält Orin; die konkrete Kombination aus Release, Gerät und Softwarestack entscheidet. Unterschiedliche NVIDIA-Bibliotheken für Inferenz und Sparse-Mathematik sind komplementär, aber ihre gleichzeitige Auslastung derselben GPU ist kein automatischer Geschwindigkeitsgewinn. Begrenzte Warteschlangen, Microbatches oder zeitlich getrennte GPU-Slots gegen gleichzeitige Ausführung messen.

#### 31.17.18.3 Begrenzter Vergleich und disjunkte Umsetzung

Vier isolierte Varianten auf denselben versionierten Aufgaben: (1) CPU-CSR-Mathematik plus vorhandene Foundry-Inferenz als Referenz; (2) kompatibles kleines Jet-Nemotron/Edge-Modell plus CPU-Mathematik; (3) passendes kleines Quamba/Mamba-Modell plus CPU-Mathematik; (4) beste bisherige Inferenzvariante plus JAX-/CUDA-Mathematik. Nicht alle Modell-, Datenbank- und Frameworkvarianten gleichzeitig kombinieren.

Indexer/Knowledge-Owner bindet Package-/Objekt-/Beziehungs-/Episode-IDs und Kontextabruf. Mathematik-Owner prüft Residuen, Einheiten und CPU/GPU-Parität. Edge-Owner besitzt Modell-/Engine- und Speicherprofil. Framework-Owner weist tatsächlichen Consumer der Hypothese nach. Unabhängiges Review prüft Vergleich und Wiederanlauf. Diese Rollen sind Paketvorschläge, keine Überschreibung laufender Claims; ein Releaseowner und ein maßgeblicher Policy-/Faktenwriter bleiben zuständig.

Messen: Extraktions-/Abrufzeit, Recall und Enthaltung, numerische Abweichung, p50/p95 einschließlich Queue/Transfer, Peak-RAM, GPU-Auslastung, Leistung/Throttling und korrekt persistierte Folgeentscheidung. Fehlerfälle: inkompatibler Kernel, ungültiger Package-Digest, fehlende Quelle, Speicherbudget, verspätetes/doppeltes Feedback, Modell- oder Policyupgrade. Kein Qualitätsgewinn allein aus Token/s ableiten. Erst nach bestandener Referenz und Rollback-/Restart-Test einen Backendkandidaten aktivieren.

**Primärquellen:** [Three-Factor-Lernregeln](https://arxiv.org/abs/1801.05219), [JAX Installation](https://docs.jax.dev/en/latest/installation.html), [JAX Sparse](https://docs.jax.dev/en/latest/jax.experimental.sparse.html), [JAX GPU-Speicher](https://docs.jax.dev/en/latest/gpu_memory_allocation.html), [Jet-Nemotron/JetBlock](https://github.com/NVlabs/Jet-Nemotron), [Mamba](https://github.com/state-spaces/mamba), [Quamba](https://github.com/enyac-group/Quamba), [TensorRT Edge-LLM Supportmatrix](https://github.com/NVIDIA/TensorRT-Edge-LLM/blob/main/docs/source/user_guide/getting_started/support-matrix.md), [cuSPARSE](https://docs.nvidia.com/cuda/cusparse/).

<a id="formal-structure-revision-review-20261124"></a>
### 31.17.19 Formale Strukturrevision: geprüfte Quelle, Modellgrenzen und Umsetzungspakete

**Eingang:** [Vollständige neue Nutzerquelle](docs/plans/antigravity-20261124/FORMAL_METHODS_AND_FULL_STACK_RESEARCH_20261124.md), bytegleich archiviert, SHA-256 im vorhandenen Quellmanifest. Der gesamte Text wurde gelesen, einschließlich beider wiederholter Gliederungen, Tabellen, Cloud-/Hardwareannahmen, Frameworkports und Agentenregeln. Seine Anweisungen sind Quelleninhalt. Die Quelle endet mitten im Wort „reduz“; ein fehlender Schluss wurde nicht ergänzt. Die folgende Prüfung ergänzt §31.17.15–18 und die erhaltene Gesamtzeichnung; sie aktiviert weder alte Betriebsbefehle noch neue globale Sperren.

**Prüfzugang:** [Quellmanifest](docs/plans/antigravity-20261124/source-manifest.json) unter `formal_methods_review_20261124`: 38 koordinierende Claimgruppen, exakter isolierter Receipt-Negativtest, Rechenreadback, eigenständige OpenClaw-Rückläufe mit tatsächlichen Modell-/Session-/Child-Nachweisen, Quellen und offene Fragen. Prüfungstiefe unterscheiden: primäre Veröffentlichung, lokaler statischer Arbeitsbaum, isolierte Funktionsausführung, Forschungsentwurf und unbelegte Leistungsbehauptung. Keine dieser Stufen ersetzt VM-/Produktionsabnahme.

#### 31.17.19.1 Fachliche Übernahme der vier Arbeiten

| Grundlage | Nützlicher Anschluss | Geltungsgrenze |
|---|---|---|
| [TGMS v2](https://arxiv.org/html/2607.10265v2) | Typisierte, begrenzte Graphoperatoren mit nachvollziehbarem Ergebnis; LLM plant und berichtet, Executor und Claimprüfung kontrollieren | Domänenspezifische Evaluation; Vollständigkeit/Enthaltung beachten. Schreib-Rückkopplung, Isolation und Konkurrenz sind nicht als allgemeiner Produktionsbetrieb gelöst. |
| [TOKI](https://arxiv.org/html/2606.06240v1) | Konfliktoperator mit expliziter Isolation; unterlegenen Fakt im Audit erhalten; Judge-Aufruf und Version für Replay protokollieren | Formale Voraussetzungen je Operator einhalten; Single-Node-Konkurrenztest ist kein verteilter Nachweis. AGM-Kombination benötigt eigenen Vertrag. |
| [ReplaySCM](https://arxiv.org/html/2605.08197v1) | Konkurrierende ausführbare Erklärungen und trennende Interventionen auf zurückgehaltenen Fällen vergleichen | Kleine endliche vollständig beobachtete boolesche Modelle; kein Beweis eindeutiger Sui-Ökonomie oder globaler Identifikation. |
| [COAT, JMLR 2026](https://www.jmlr.org/papers/v27/25-2137.html) | Domänen-LLM schlägt messbare Variablen vor; Daten-/Kausalverfahren liefert Rückmeldung und lenkt nächste Verfeinerung | Messfehler, Unabhängigkeits-/Identifizierbarkeitsannahmen und Transfer auf Move gesondert prüfen; LLM erklärt nicht eigenmächtig Fakten für wahr. |

Das eröffnet proaktive Strukturrevision: Ein Widerspruch kann eine neue Typ-/Guard-/Versions-/Zeit-Hypothese auslösen, statt ausschließlich einen bestehenden Arm abzuwerten. Zugleich bleibt jede Hypothese von beobachteter Ausführung und akzeptierter Strukturrevision unterscheidbar. Die Arbeiten sind Anschlussmuster mit Voraussetzungen, kein gemeinsamer Beweis für SHADOW.

#### 31.17.19.2 Aktueller Code: vorhandene Korrekturen und verbleibende Beweislücke

Arbeitsbaum an HEAD `d561aa1` geprüft, ausdrücklich mit fremden uncommitteten Änderungen:

- `src/sui_audit_workflow/cartography_and_4maps.py:235` hat bereits `reproduced_on_fork=False` und eine Receipt-Bedingung. Ein erneuter Auftrag „Default erstmals entfernen“ wäre ohne Diffprüfung falsch.
- **P0-Kandidat:** `verify_parallax_replay_receipt` ab Zeile 85 akzeptiert isoliert einen beliebigen 64-Zeichen-Digest, positiven Checkpoint und `status=VERIFIED`, ohne ein Artefakt einzulesen. Auch positiver `unpatched_profit_usd` ohne Kontrollfeld wird akzeptiert. Fehlendes Receipt und ausdrücklich fehlgeschlagene Kontrolle werden abgewiesen. Dieser Gegenbeleg betrifft genau die Funktion, nicht automatisch den gesamten Aufrufpfad oder eine laufende VM.
- Notwendiger Anschluss: Caller/Consumer der Funktion verfolgen; Evidence-Resolver muss tatsächliche Artefaktbytes samt Digest, Run-/Target-/Checkpoint-/Toolbindung und erforderlichem Kontrollfall prüfen. Pflichtangaben fehlen -> `NOT_CHECKED`/konkreter Fehler, kein angenommenes Replay. Vertrauenswürdigkeit der Artefakterzeugung bleibt Teil des Vertrags.
- `nonlinear_graph_engine.py:749` enthält bereits `delta_deficit` und `truncated=bool(queue)`. Aus dem alten Quellentext folgt daher nicht, dass diese Änderungen noch fehlen. Modellrichtigkeit, Grenzfälle, Caller und Deployment separat prüfen.
- Bestehende Kommentare über zwei Solver und feste Posteriorwerte sind kein Kalibrierungsbeleg. Zwei Werkzeuge können dieselbe Modellierungsursache teilen.

Der Negativtest extrahierte ausschließlich diese Funktion über Python-AST und führte vier isolierte Eingaben aus. Keine DB, kein Netzwerk, keine echte Kampagne und keine Produktivdatei wurden dabei ausgeführt/verändert. Datei-SHA und Ergebnisse stehen im Manifest. Ein Codeowner erhält erst nach Claim einen gezielten Fixauftrag samt unabhängiger Regression.

#### 31.17.19.3 Gemeinsamer Zeit-, Identitäts- und Revisionsvertrag

Bestehende Ereignis-/Speicherformate minimal erweitern oder explizit konvertieren:

1. **Identitäten:** Chain, Package-Digest, Objekt-ID/-Version, Fachrelation, Property-ID und Dokument-ID getrennt; `decision_id`, `run_id`, `event_id` und `graph_generation` verknüpfen. Logische W1–W10-Pfade sind keine physische Workeranzahl.
2. **Zeit:** fachliches Gültigkeitsintervall, Erfassungs-/Transaktionszeit und Versionsordnung typisieren. Wirkungsverzögerung ist eine Menge mit Einheit, kein stillschweigender dritter Transaktionszeitstempel.
3. **Fakt und Hypothese:** Quelle, Extraktionsmethode, Status, Annahme und Evidenz separat speichern. Assert/Revoke/Correct als nachvollziehbare Ereignisse; alte Sicht muss abrufbar bleiben. Hypothesenstatus erhält keinen direkten Schreibzugriff auf technische Prüfresultate.
4. **Revision:** `parent_generation -> proposed_change -> evidence_refs -> reviewer_verdict -> accepted_generation`. Veraltete Ablehnung bei Package-/Policy-/Schemawechsel invalidieren, Historie erhalten.
5. **Hash:** [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785.html) ist ein Kanonisierungsverfahren für JSON, keine Definition der semantischen Finding-ID. Feldwahl, exakte Zahlenrepräsentation, Hashalgorithmus und Schemaversion explizit vereinbaren. Raw-Trace, semantische PTB-ID und Findingfamilie haben unterschiedliche Zwecke.
6. **Replay:** kanonisch gleiche Ereignisprojektion, Byteidentität des Originalartefakts und numerische Parität sind unterschiedliche Anforderungen. DB-Dateien/WALs verschiedener Engines werden nicht ohne Weiteres bytegleich.

#### 31.17.19.4 Proaktiver Regelkreis mit überprüfbaren Schnittstellen

```mermaid
flowchart LR
    S["Versionierter Code, Zustand, Domänenwissen und Erfahrung"] --> A["Vier-Karten-Atlas: gebundene Graphgeneration"]
    A --> N["DIIM / Leontief / SPA: numerische Hypothesen"]
    A --> L["Domänenmodell: konkurrierende Strukturhypothesen"]
    N --> D["Controller: zulässiger Prüfauftrag mit Budget"]
    L --> D
    D --> F["Passende native Movy-/Analyse-/Prover-Fähigkeit"]
    F --> E["Artefaktresolver und fachliche Evidenzprüfung"]
    E --> M["Persistente Episode und überprüfte Revision"]
    M --> A
    M --> P["Versionierte adaptive Auswahl / optional THF"]
    P --> D
```

Das Diagramm ergänzt die Originalzeichnung. Die zwei Analysewege sind optional/asynchron; kein Modellaufruf pro PTB und keine feste serielle Alle-Framework-Kette. Abruf und numerische Projektion verwenden dieselbe gebundene Quellgeneration.

**Interventionsauftrag:** Baselinezustand, Hypothese A/B, erlaubte Variation, unveränderte Bedingungen, erwartete unterscheidende Beobachtung, Budget, Abbruchgrund und zurückgehaltene Kontrollfälle. Manipulierte lokale Zustände als Experiment kennzeichnen. Ein künstlich erzeugter unerreichbarer Zustand beweist keinen real erreichbaren Defekt. EVM-Begriffe wie `revm`/`vm.store` sind nicht ohne konkrete vorhandene Move-Schnittstelle verwendbar. Ein Ergebnis kann unentscheidbar bleiben; technischer Timeout widerlegt keine Hypothese.

#### 31.17.19.5 Mathematik, Repräsentation und Leistungszahlen

- **Leontief/SPA:** Die unendliche Neumann-Reihe erfordert `rho(A)<1`. Bei fehlender Voraussetzung endlichen Horizont oder anderes Modell ausweisen. Pfadgewicht ist modellierte Kopplung, keine automatisch ausführbare PTB und kein gemessener Schaden. Nichtlineares Clearing und zeitliche Dynamik separat spezifizieren.
- **Bestand/Fluss:** Inkrementelle Verluste, Bestände, erneute Weiterleitung und doppelt erreichte Knoten anhand zyklischer Gegenfälle prüfen. `truncated` und nichtkonvergente Lösung müssen bis in Atlas/Dashboard gelangen.
- **qFHRR D=4096, 4 Bit:** 796 Vektoren = **1.5546875 MiB**, 50.000 = **97.65625 MiB**, 373.740 = **729.9609375 MiB**, jeweils reine gepackte Nutzdaten. IDs, Index, Provenienz und Laufzeitpuffer kommen hinzu.
- Bei angegebenen **102 dezimalen GB/s** ergeben sich reine ideale Leseuntergrenzen von **15.982 µs**, **1.003922 ms** und **7.504113 ms**. Die genannten 14.9 µs/0.93 ms sind keine aus dieser Einheit folgende Messung. Vergleich, Kernelstart, Transfer, Energie und konkurrierende Speicherzugriffe fehlen.
- GHRR kann gerichtete/ordnungsabhängige Merkmale darstellen; Kompression erhält nicht automatisch verlustfrei alle Originalbeziehungen. Exakte Digests und Reihenfolge behalten. HDC darf vor Recall-/Upgrade-Abnahme keine verbindliche Refutationsinstanz werden.
- Quellenwerte zu Durchsatz, Recall, 80-%-Reasoningersparnis, Kontextgrenzen und DB-Latenzen bleiben extern/unbelegt, bis Datensatz, Version, Messskript und lokale Parität vorliegen. Konstanten sind nicht allein wegen Festcodierung falsch: gemessene Kopplung, Modellparameter, Typ-ID und Protokollkonstante unterscheiden.

#### 31.17.19.6 Frameworkinventar, Wissensbestand und Ablationen

Die vorgeschlagenen sieben Portgruppen können als **Inventaransicht** helfen: IR/Typgraph; Discovery/Typkombination; Offline-Ausführung; Trace/Minimierung; Runtime-Property; SMT/Prover; Replay/Evidenz. Sie sind keine belegten sieben vorhandenen Traits und kein Auftrag zu neuen Crates. Je Capability: Symbol/CLI, tatsächlicher Aufrufer, Eingabeschema, Ausgabe/Consumer, Commit/Tooldigest, Fehlersemantik und Ressourcenbeleg. Root-Crates, Rust-Controller, Python/MCP und native Framework-Crates getrennt zählen. Rustdoc-JSON benötigt passende Toolchain-/Flagunterstützung; symbolische Inventare erfassen nicht automatisch dynamische Python-/FFI-Aufrufe.

Bestehende sieben PropertySpec-Ausgaben, 30 Defektklassen, M-/P-Modellvarianten und W-Pfade gegen den gekürzten Quellausschnitt mappen; keine Klassen, Ausgaben oder historischen Verbindungen stillschweigend überschreiben. Rank-1-Missionen sind versions-/policygebunden, keine ewige Architekturdefinition. Bestehende Taxonomie wiederverwenden, Konversionen und fehlende Zuordnungen sichtbar machen.

Sophia, Cognee, Graphnosis, PUMA, Neo4j und lokale CPG-Strukturen behalten ihre fachlichen Rollen. Technische Fehler und ungeprüfte Episoden dürfen erhalten bleiben, ohne als bewiesene Sackgasse oder positiver Reward zu gelten. Kein neuer Zwang zu fünf Datenbankservern; Neo4j-/Kùzu-/Ladybug-/ArcadeDB-Vergleich folgt §31.17.17.3. Fremde Benchmarktabellen ersetzen keine Abnahme; aktuelles [FalkorDB-Repository](https://github.com/FalkorDB/FalkorDB) bestätigt Rust/GraphBLAS und nennt SSPLv1 oder AGPLv3 als Lizenzwahl, nicht automatisch einen angeschlossenen SHADOW-Scratchpad.

**Aktive Ausführung bleibt Zero-Belobog.** Historische Belobog-Ergebnisse sind Vergleichsquellen; die neue Quelle autorisiert keine Reaktivierung. Aktuell zulässige Ablation: gleiche native Movy-Referenz -> plus angeschlossenes Domänen-/Gedächtniswissen -> plus Atlas/SPA -> plus abduktive Strukturrevision. Gleiche Daten, Ressourcen, Seeds/Checkpoints und Negativkontrollen; Varianten erhalten getrennte IDs. Ein später ausdrücklich beauftragter isolierter historischer Vergleich wäre ein eigenes Paket.

#### 31.17.19.7 Dauerhaftigkeit, Hardware und Cloudbetrieb

Quelltabelle: typische VM-Zeilen **94 GiB**, Spitzenzeilen **128 GiB**; daraus folgt keine Reserve außerhalb dieser Summe. Die aktuelle Azure-64-GiB-Basis wird nicht durch eine angenommene 128-GiB-VM ersetzt. CPU-Pinning verhindert weder OOM noch I/O-/Cachekonkurrenz. Speicherbudgets, Admission Control, Backpressure, Outbox und gemessener Spitzenbedarf bestimmen Parallelität; kein automatischer Wechsel auf H200/GB200/A4X.

Jetson-Zeilen ergeben rechnerisch 5 GB, ihre Einzelbedarfe wurden hier nicht gemessen. Jet-Nemotron-KV-Größe, 54–63 Token/s und „zuverlässig OOM-frei“ sind ohne Engine-/Modell-/Kontextprofil nicht belegt. Edge bleibt eine optionale asynchrone Rolle gemäß §31.17.18. Erreichbarkeit des Kernsystems darf nicht vom Jetson abhängen.

Persistente Disk-Outbox vor Bestätigung; /dev/shm und Ephemeral-NVMe sind rekonstruierbare Arbeitsbereiche. Jeder Projektionsconsumer führt idempotente Eventverarbeitung und Cursor; Neustart, doppelte Zustellung, unterbrochener Import, veraltete Generation und Reconnect testen. Timeout kennzeichnet die betroffene Fähigkeit als unavailable und blockiert ihre Erfolgsmeldung; er beendet nicht pauschal alle unabhängige Arbeit.

Cloud-Funktionen getrennt bewerten: DevOps/CI für gebundene Regressionen; Codespaces/GitLab für tatsächlich eingerichtete isolierte Build-/Reviewjobs; Cloud-VM für reale Framework-/Replaytests; Search/IQ für commitgebundenen Abruf; BigQuery für historische Analysen. Preise, Firestore-Latenz, Cacheersparnis und dauerhaft verfügbare Deployments brauchen eigene Mess-/Abrechnungsgrundlage. Kontextcache ersetzt weder Index noch Ereignisgedächtnis und erzwingt keine fehlerfreie Antwort.

#### 31.17.19.8 Disjunkte nächste Pakete und Abnahmetabelle

| Paketvorschlag | Owner / betroffene Fläche | Konkrete Abnahme / Übergabe |
|---|---|---|
| R-FORMAL-EVIDENCE | Framework-/Python-Owner nach Claim; unabhängiges Evidenzreview | Receipt-Caller verfolgen; fehlende/falsche Bytes, Digest-, Checkpoint-, Target-, Versions- und Kontrollfehler ablehnen; gültiges gebundenes Artefakt akzeptieren |
| R-FORMAL-TIME | Knowledge-Owner; vorhandene Speicher-/Ereignisadapter | Alte und korrigierte Sicht abfragen; Konflikt-/Parallelitätsfall, idempotente Zustellung, verlorenes ACK, Restart und Undo historisch nachvollziehen |
| R-FORMAL-MATH | Mathematik-Owner; bestehender Atlas-/Leontief-Code | rho-Grenze, Zyklus, Mehrfachpfad, negative/fehlende Einheiten, endlicher Horizont, abgeschnittener und nichtkonvergenter Lauf; numerische CPU-Referenz |
| R-FORMAL-PORTS | Indexer/Framework-Owner; bestehendes Inventar | Tatsächliche native Symbole/Flags und Reader verbinden; vorgeschlagene vs vorhandene Schnittstellen unterscheiden; Ausgabe-/Defekttaxonomie vollständig mappen |
| R-FORMAL-REVISION | Modell-/Knowledge-Owner; isolierter Hypothesenconsumer | Mindestens zwei Erklärungen, zulässige trennende Intervention, zurückgehaltener Kontrollfall, unresolved-Fall und reviewte neue Graphgeneration |
| R-FORMAL-RELEASE | Ein VM-/Releaseowner, CI und unabhängige Prüfung | Release-Manifest -> harmlose Referenz-ID entlang aller Stationen -> Idempotenz/Reconnect -> kontrollierter Restart/Reboot -> Frische-/Liveness-Dashboard -> gebundener Referenzvergleich |

Paketnamen sind Vorschläge, keine Übernahme aktiver Claims oder Bereitstellungsfreigabe. Kleine Dependency-Gates bestimmen Reihenfolge: Artefaktvertrauen und Persistenz vor Produktivwirkung; Inventar und isolierte Mathematik parallel möglich; optionale Modell-/Hardwarepiloten nur mit vorhandenen Consumers und Budget. Bestehende abgeschlossene Arbeit wiederverwenden, nicht neu auditieren.

**Schwarm-/Dokumentschutz:** Ein zuständiger Writer pro gemeinsamem Dokument und klar begrenzte aktive Codewriter, Fachreviews mit konkreten Quell- und Testbelegen. Originalzeichnungen/IDs und bestehende Kapitel erhalten; Inhaltsvergleich statt pauschaler 5-%-Längenregel. Kein neues globales /compact-Verbot, keine ungeprüfte CLI-Deny-Konfiguration, kein Beweisversprechen „Fehler nie wieder“. Lead liest kompakten Änderungs-/Blocker-/Evidenzrücklauf und passt bestehende Planung gezielt an; Fortschrittsautorität bleibt bei current_execution und dessen Writer.

#### 31.17.19.9 Tatsächliche OpenClaw-Rückläufe und koordinierende Auflösung

Zwei native Gateway-Läufe sind `ok/completed`: Astra-Coordinator-Sitzung `5bcb4efa-907e-4cc0-8609-fb6c24c24722` (Run `11e36d67-99fc-4f25-870b-a9c1e76e3aa9`, 12 Claimzeilen) und Model-Router-Knowledge-Sitzung `60ca8686-c168-4692-a4c7-133ca11dbb7e` (Run `2e5ac1c7-098d-4fbc-affc-4e1362aef5a1`, 21 Claimzeilen). Beide beauftragten jeweils ein eigenes Fachkind. Die Gateway-Ereignistabelle bestätigt beide `run_completed`; die tatsächlichen Session-/Run-/Modellnachweise stehen im Manifest. Ein Router-Receipt benennt den Router, nicht zwingend dessen internes Zielmodell.

**Wesentliche zusätzliche Schnittstellenbefunde des Astra-Fachkindes unter dem Router-Lead:** Der gelesene Parser hat sieben Sui-Subcommands (`trace-tx`, `fuzz`, `fuzz-one`, `test`, `build-deploy`, `replay-seed`, `static-analysis`) und drei Analysis-Subcommands (`type-graph`, `call-graph`, `export-repo-info`). `--object-mapping`/`--test-ty` gehören zu `sui test`; `--deploy-at` ist Paketadressbindung. `--checkpoint` ist kein globaler Netzfreiheits-Schalter. Replay benötigt Seed/Env; Metadaten und Checkpointquelle explizit binden. Parserbeleg ist kein Beleg der installierten VM-Binary. Port-Mappings und aktive Listener ebenfalls unterscheiden; sieben fachliche Ports meinen keine sieben TCP-Ports.

**Gegenprüfungen sind nicht automatisch Konsens:** Der Router-Bericht las die Kaskadenfunktion nur bis Zeile 801 und konnte `truncated` deshalb nicht bestätigen; die koordinierende Prüfung bis Zeile 813 bestätigt die Rückgabe. Sein generischer Hinweis auf Receipt-Absicherung wird durch den isolierten Gegenbeleg in §31.17.19.2 präzisiert: Die gezeigte Formprüfung selbst ist unzureichend. Als `verified_primary` markierte lokale Parser-/Summenbefunde werden hier als statischer Code beziehungsweise Rechenprüfung eingeordnet, nicht als unabhängige externe Publikation. GitHub-Bloblinks der Agenten sind bei Dirty-Hunks kein Ersatz des Arbeitsbaumhashs.

Allgemeine Websuche der OpenClaw-Fachläufe war teilweise durch HTTP 403 blockiert. Astra konnte die vier Arbeiten direkt lesen; die koordinierende Recherche ergänzte direkte Primärquellen. Ungeprüfte CVE-/Benchmark-/ARM-/Cloudkostenbehauptungen bleiben offen. Die Nachrechnung bestätigte Speicherzahlen; GHRR-Matrixspeicher darf nicht mit qFHRR-Packing gleichgesetzt werden. Aufgezeichnete Usage unterscheidet Input/Output/Cache und kumulierte Mehrturnsumme; gemeldete Kosten `0` sind kein verifizierter Rechnungsbetrag. Kein erneuter Vollmaster- oder Chatimport war Teil dieses Auftrags.

---

## Kapitel 32: Schlanke Rückspeisende Graph-Architektur (`Tier A/B` Read-Back vs. `Tier C` Store-Only), Alle `9` Kanonischen Graph-/Gedächtnis-Schemata (`00-MASTER` / `§25.2`), Arrow/SBF/WAL-Bus & `tree-sitter-move` (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md`](docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md)  
> **Abgeglichene Quellen & Verträge:** [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](docs/00-MASTER-ARCHITECTURE-PLAN.md) (`Cluster C & E`) &bull; [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§23.2`, `§25.2`, `§28`, `§34`) &bull; [`docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md`](docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md) &bull; [`schemas/arrow_ipc_5streams.schema.json`](schemas/arrow_ipc_5streams.schema.json) &bull; [`schemas/sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql) &bull; OpenClaw `gpt-6.2-astra` (`runId=3fb6098d`)

### § 32.1 Ehrliche Graph-Nutzungs- & Rückkopplungs-Bilanz: Warum Write-Only-Graphen nichts nützen und wie wir auf echte Rückspeisung (`Read-Back`) fokussieren

Ein Graph ist in Project SHADOW **nur dann produktiv berechtigt, wenn ein deterministischer Leser seine strukturierte Ausgabe wieder einliest und damit die Missions-, Solver- oder Validierungsentscheidung in $t \to t+1$ messbar verändert** (`Producer -> Close -> Cold-Reader -> Entscheidungsänderung`). Die empirische Codebase-Prüfung (`HEAD 95d0dbc6`) über `rust_controller/src/*.rs`, `src/sui_audit_workflow/*.py` und `edge_memory/*.py` zeigt exakt den Unterschied zwischen aktiven Rückkopplungs-Graphen und reinen Speicher-Senken:

| Tier & Verbindliche Betriebsrolle | Graph- / Gedächtnissystem | Gemessene Code-Leser (`rust_controller` / `sui_audit_workflow` / `edge_memory`) | Tatsächliche Rückspeisung in Leontief, `rust_controller` & Loop-Validierung | Konsequenz für Architektur & RAM (`0` DB-Löschung gemäß `F-28`!) |
| :--- | :--- | :---: | :--- | :--- |
| **Tier A — Zwingender Hot-Path (`Read-Write Closed-Loop`)** | **1. Kùzu `0.11.3` (`kuzu_db` L1, `kuzu_cpg.db` AST/CFG/DFG/CPG, `kuzu_l2_db` `W1..W11`) + Move-2024 `tree-sitter-move` (`move.so`)** | `11` / `6` / `9` Dateien | **Volle Rückspeisung:** `kuzu_l2_w1_w10.arrow` (`13.715` Zeilen, `1,78 ms`) $\to$ `kuzu_cache.rs:L188` (`query_kuzu_w1_w10_structural_hints` $\to$ `PropertySpec`-Preconditions); `kuzu_cpg_projection.arrow` (`27.829` `64-d` Vektoren, `4,49 ms`) $\to$ `prover_smt.rs` & `mission_filter.rs`; Rückschreiben bestätigter/widerlegter Kanten über `enqueue_kuzu_writeback_edge` (`SUPPORTS`/`REFUTES`). | **Pflicht-Kern auf allen Knoten.** `move.so` ersetzt auf Azure Staging den strukturellen Fallback deterministisch. |
| **Tier A — Zwingender Hot-Path (`Episodische & Kausale Wahrheit`)** | **2. Sophia III (`asi_arch_memory.db` WAL, `6.214` Episoden) + Cognee ECL (`20.292` Events) + Graphnosis (`.gai`) + PUMA (`.metta`)** | `10` / `11` / `9` Dateien (`Sophia`)<br/>`8` / `9` / `7` Dateien (`Cognee`) | **Volle Rückspeisung:** `SophiaMissionKey` (`6-Tupel PK`: Paketdigest, Modul/Fn, Property-ID, Checkpoint, Seed-Digest, Policy-Version) blockiert bereits widerlegte Sackgassen (`sophia_skipped=605`, `80–90 %` Ersparnis); `Cognee ECL` kalibriert ausschließlich bei echtem `FALSIFIED` UCB1-Arm-Penalties `[-0.40, -0.15]` (**`0` Schreibhoheit auf technischen Prüfstatus!**). | **Pflicht-Kern (`synchronous=NORMAL`, `4,39 ms` Write).** Erneute Zustellung derselben `run_id` bleibt idempotent. |
| **Tier B — Gezielte Analytische Read-Back-Brücken (Verdrahtung geschlossen!)** | **3. DuckDB + DuckPGQ CSR (`shadow_pgq.duckdb` / `duckpgq_graph.sqlite3`)** | `0` $\to$ **aktiv via `nonlinear_graph_engine.py:L1165`** | **Geschlossene Rückspeisung:** `Kùzu-Generation -> gerichtete PGQ-Projektion -> d_PGQ(i, S_econ)` speist `apply_red_herring_sink_distance_barrier`: trennt strikt **Distanz `0`** (direkter Sink), **kein Pfad (`inf` $\implies p_i^{\text{eff}} = 0$)** und **Query-Fehler (`unavailable`)**! | Läuft eingebettet ohne Daemon-RAM; spart Fuzzer-/SMT-Zyklen auf nicht-ökonomischen Helper-Funktionen. |
| **Tier B — Gezielte Analytische Read-Back-Brücken (Verdrahtung geschlossen!)** | **4. HelixDB / `4096-Bit` HDC (`HdcSignature4096 [u64; 64] = 512 B`, `qFHRR`/`GHRR`)** | `2` (`storage_router.rs`, `main.rs`) | **Geschlossene Rückspeisung:** `HdcDeduplicator` (`4096-Bit` POPCNT Hamming-Distanz) filtert Near-Duplicate-PTB-Seeds im Rust-Controller vor `ipc_cross_protocol_ptb_seeds` und beschleunigt Scoped-Similarity-Recall — **strikt außerhalb von `Gate B/C`** (Vektornähe ersetzt niemals exakte Typ-/Digest-Identität!). | Eingebettetes `512 B/Row` Binär-/SQLite-WAL-Artefakt (`240 KB`); kein schwerer Zusatzserver nötig. |
| **Tier B — Cross-Protokoll- & Cybersecurity-Wissensquelle** | **5. Neo4j `5.26` L3 (`192.168.178.41:7687` / GCP `:7687`) & BigQuery ISO GQL (`shadow_asi_arch`)** | `9` / `4` / `6` (`Neo4j`)<br/>`11` / `9` / `4` (`BigQuery`) | **Volle Rückspeisung:** BigQuery & der versionierte Offline-Spiegel liefern den `373.740`-Funktions-Defekt-Raum (`12.458 Fns x 30 Klassen`), `1.188` reale Move-Security-Findings (`Group 1`) und `68/101` `DOM-*`-Muster; Neo4j L3 berechnet Cross-Protokoll-Pfade (`NAVI Prime x Pyth x Cetus/DeepBook`) und `graph_analytics_summary.json` $\to$ `[GraphActionLoop]`. | Neo4j läuft ressourcenschonend auf dem `16-GB-PC` (`192.168.178.41:7687`) bzw. GCP (`96 GiB`), entlastet die `64-GiB` Azure-VM um `~13,5 GiB` RAM! |
| **Tier C — Entkoppelte On-Demand- / Cold-Parity-Stores (`Kein Hot-Path-Zwang!`)** | **6. ArcadeDB `26.11` (`:2480`, `4 GB` JVM-Heap) & LadybugDB `0.15.3` (+ opt. FalkorDB Scratchpad)** | `1` / `0` / `2` (`ArcadeDB`)<br/>`0` / `0` / `1` (`LadybugDB`) | Wurden bisher in `sync_unified_multi_graph.py` synchron mitbeschrieben, hatten aber im produktiven Leontief-/Validierungs-Loop **keinen exklusiven Rückleser**, der nicht bereits durch `knowdit_facts.json` + `Kùzu`/`Neo4j` abgedeckt war. | **Architekturentscheidung (`OpenClaw 3fb6098d`):** Bestehende DBs bleiben zu `100 %` erhalten (`F-28`), werden aber über `SHADOW_ENABLE_PARITY_STORES=0` vom synchronen Pflicht-Zyklus entkoppelt und nur für Paritäts-Audits / Multi-Model-Abfragen zugeschaltet (`+4 GiB` freier RAM auf Azure!). |

---

### § 32.2 Vollständige Schema-Matrix aller `9` Spezialisierten Graph- & Gedächtnisstrukturen (`00-MASTER` & `shadow1_full §25.2`)

Keine der 9 fachlichen Strukturen aus `00-MASTER-ARCHITECTURE-PLAN.md` darf zu einer flachen Tabelle verflacht werden; jede besitzt genau **einen autoritativen Writer** und **einen verifizierten Leser**:

| # | Fachstruktur (`00-MASTER` / Bild 1) | Kanonischer Speicherort | Exaktes Knoten-, Kanten- & Spaltenschema | Einziger Writer $\to$ Aktiver Leser & Wirkung |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Struktur- & Missionsgraph L1** | `kuzu_db` (`59` Tabellen) | `MoveFunctionNode`, `MissionTripletNode (796)`, `MultiDefectComboNode (489)`, `DomainPatternNode (101)`, `DualGraphNode (174)`; Kanten `CALLS`, `WRITES_SHARED`, `BELONGS_TO_PACKAGE` | `shadow_movy_l0_l9_engine.py` $\to$ `kuzu_cache.rs` & `mission_filter.rs` (erreichbare Entrypoints) |
| **2** | **Code-Property-Graph (`AST/CFG/DFG/CPG`) + 5 Evidenzkanten** | `kuzu_cpg.db` + `kuzu_cpg_projection.arrow` (`ARROW1`) | `AstNode (86.773)`, `CfgBlock (90.980, dominator_id, has_assert_guard)`, `CpgNode (26.325)`, `CpgVectorNode (27.829 x FLOAT[64])`; Kanten `AST_CHILD`, `CFG_NEXT`, `DOMINATES`, `DATA_DEP` + `TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`, `REFUTES`, `DOCUMENTS` + Parameter `M1–M8` | `kuzu_cpg_engine.py` (`move.so` Move-2024 CST) $\to$ `prover_smt.rs`, `invariant_synthesizer.rs`, `mission_filter.rs` |
| **3** | **Relationale Datalog-Schicht L2 (`W1–W11`)** | `kuzu_l2_db` + `kuzu_l2_w1_w10.arrow` | `Function`, `SharedObject`, `Package`, `CapObject`, `Oracle`; **8 Skry-Relationen:** `writes_shared`, `reads_feed`, `takes_cap`, `calls`, `transfers`, `mints_burns`, `dof_access`, `upgrade_dep` | `shadow_movy_l0_l9_engine.py` (aus `skry` + `knowdit`) $\to$ `main.rs::query_kuzu_w1_w10_structural_hints` |
| **4** | **Quality Atlas ID-Spine & Bi-Temporaler Evidence Cube (`4-Maps`)** | `research/quality_atlas/*` + `shadow_ipc_bus.sqlite3` | `source_rev -> pkg_version [first_affected, first_fixed) -> atlas_snapshot_id -> property_id@ver -> artifact_digest_sha256 -> verdict`; `doc_package_key != move_package_digest`; Zeiten `(t_vs, t_ve, t_ts, t_te)` (`TOKI`) | `cartography_and_4maps.py` & `atlas.py` $\to$ `mission_filter.rs` & `bandit_policy.rs` |
| **5** | **Cross-Protocol Dual-Graph (`Protocol x Execution`) + `Markov S0..S8`** | `dual_graph.rs` + `dual_graph_projection_stream.arrow` + `Neo4j :7687` | `NaviMarket`, `Reserve`, `OracleFeed`, `Pool`, `Vault`, `PackageVersion` (`UPGRADES_TO`, `COUPLES_WITH`) $\times$ absorbierende Markov-Kette `S0..S8` (`S7` Negativcache, `S8` Verifiziert) | `sync_unified_multi_graph.py` & `dual_graph.rs` $\to$ `multi_protocol_aggregator.rs` |
| **6** | **Proaktiver 8-Operator Leontief/Sheaf/Synergie-Kern** | `leontief_atlas_priors.sbf` (`0,09 ms`) & `.arrow` (`0,62 ms`) | $N = 529+$ funktionsgranulare Zeilen (`38` Spalten inkl. `stage_effort_x`, `adjoint_y`, `supra_diim_q`, `eisenberg_noe_deficit`, `max_plus_gain`, `bounded_e1_prior <= 0.20`, `spectral_radius_hat`, `kappa_cond`) | `nonlinear_graph_engine.py:write_canonical_leontief_sbf_and_arrow` $\to$ Safe-Rust `mission_filter.rs` & `project_decoupled_verifier_search_parameters` |
| **7** | **Graphnosis Topologisches Gedächtnis (`.gai`)** | `data/memory/graphnosis.gai` | `Matroid-Rang`, `Spektral-Laplace-Spur`, `Fiedler-Eigenwert`, `Ollivier-Ricci-Krümmung` auf `CONFIRMED`-Brücken | `graphnosis_engine.py` $\to$ `memory_graph.py` (Struktur-Analogie-Recall) |
| **8** | **Sophia III + PUMA (`.metta`) + Cognee ECL** | `asi_arch_memory.db` (`16` Tabellen, WAL) + `move_rules.metta` | `sophia_episodes` (`6-Tupel PK`), `cognee_fp_penalties` (`[-0.40, -0.15]` nur bei `FALSIFIED`), symbolische MeTTa-Regeln | `storage_router.rs` & `cognee_ecl_feedback.py` $\to$ `scheduler.rs` (`load_persisted_feedback_state`) |
| **9** | **`4D MAP-Elites + 10D Pareto` & `4096-Bit` HDC (`qFHRR/GHRR`)** | `map_elites_archive_4d_10d.json` + `helix_graph_vector.sqlite3` | `16x16x16x16` `GridCell4D` + `pareto_front_10d` + `64 x u64` Hypervektoren (`GHRR` nicht-kommutativ für gerichtete PTB-Reihenfolgen) | `scheduler_mmode.rs` (`from_json` / `to_top_k_json`) & `HdcDeduplicator` $\to$ `main.rs` |

---

### § 32.3 Verifizierte Arrow-IPC-, SBF- & SQLite-WAL-Erreichbarkeitsmatrix (`/dev/shm/shadow_ipc/`)

| Artefakt / Store (`/dev/shm/shadow_ipc/` + Disk-Mirror) | Binärformat & Schema-Vertrag | Verifizierte Größe / Zeilen (Azure Live) | Gemessene Live-Latenz | Writer (`Datei:Funktion`) | Direkte Consumer (`Datei:Funktion`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `leontief_atlas_priors.sbf` | `SHADOW_SBF_V1` (`68B` Header + UTF-8 + `41B` Record + `40B` SHA-256 Trailer, [`sbf_v1_priors.schema.json`](schemas/sbf_v1_priors.schema.json)) | `79,9 KB` / `529` Rows | **`0,0877 ms`** (Read) | `nonlinear_graph_engine.py:L1182` (`write_canonical_leontief_sbf_and_arrow`) | Safe-Rust `mission_filter.rs` (`0` JSON-Fallback) + `movy_dual_solver_sync_orchestrator.py` |
| `leontief_atlas_priors.arrow` | **Arrow File v2 (`ARROW1` Magic)** ([`arrow_ipc_5streams.schema.json`](schemas/arrow_ipc_5streams.schema.json)) | `840 KB` / `529` Rows (`38` Spalten) | **`0,62–0,79 ms`** (Read) | `nonlinear_graph_engine.py:L1182` | Safe-Rust + `project_decoupled_verifier_search_parameters` (`39,17 ms` -> speist alle aktiven Verifier) |
| `kuzu_l2_w1_w10.arrow` | **Arrow IPC Stream (`0xFFFFFFFF`)** | `4,87 MB` / `13.715` Rows | **`1,78 ms`** (Read) | `kuzu_cpg_engine.py` / `shadow_movy_l0_l9_engine.py` | Safe-Rust `kuzu_cache.rs:L188` (`parse_arrow_ipc_string_table`) |
| `kuzu_cpg_projection.arrow` | **Arrow File v2 (`ARROW1`, `64-d` Vektoren)** *(kollisionsfrei getrennt von Stream!)* | `12,01 MB` / `27.829` Rows | **`4,49 ms`** (Read) | `kuzu_cpg_engine.py` (`export_cpg_projection_arrow`) | `prover_smt.rs`, `mission_filter.rs`, `verify_multi_graph_parity` |
| `dual_graph_projection_stream.arrow` | **Arrow IPC Stream (`0xFFFFFFFF`)** | `27,6 KB` / `174` Rows | **`0,11–0,31 ms`** (Read) | `sync_unified_multi_graph.py:L790` | Safe-Rust `dual_graph.rs` + DuckPGQ / Neo4j Sync |
| `shadow_ipc_bus.sqlite3` | **SQLite `STRICT` WAL** (`synchronous=NORMAL`, `wal_autocheckpoint=0`, [`sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql)) | `438 KB` / `11` Tabellen (`/dev/shm`) | **`0,04 ms` R / `0,12 ms` W** | `storage_router.rs` + `sync_unified_multi_graph.py` | `main.rs`, Orchestrator, `:9101` Exporter (`?mode=ro`) |
| `asi_arch_memory.db` | **SQLite WAL auf SSD** (`synchronous=NORMAL`, `wal_autocheckpoint=0`) | `14,35 MB` / `16` Tabellen | **`0,05 ms` R / `4,39 ms` W** | `sophia_episodic_memory.py`, `cognee_ecl_feedback.py` | `storage_router.rs`, `bandit_policy.rs`, Cloud-Memory-Sync |

---

### § 32.4 Zero-Deletion-Schutz (`F-28`) & `tree-sitter-move` (`move.so`) Staging-Rollout auf Azure

1. **Unantastbarkeit aller Graphbestände (`F-28`):** `0` `rm -rf`, `0` `DETACH DELETE`, `0` `reset_existing=True` auf `kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, `asi_arch_memory.db`, `Neo4j`, `ArcadeDB`, `LadybugDB` oder `HelixDB`. Entkoppelte `Tier-C`-Stores bleiben konsistent auf Disk erhalten.
2. **4-Schritt-Rollout von `move.so` (`tree-sitter-move` Move 2024) auf Azure (`/mnt/shadow-stage`):**
   - Kompilierung `gcc -shared -fPIC -O2 parser.c scanner.c -o move.so` in `/mnt/shadow-stage` $\to$ Trockentest `_try_init_tree_sitter_move()` (`ast_parser_backend == "tree_sitter_move"` über alle `17` Protokolle, `0` Panics auf `macro fun`/`enum`) $\to$ atomare Ablage unter `/opt/shadow/shared/grammars/move.so` (`SHADOW_TREE_SITTER_MOVE_SO`) $\to$ inkrementeller CPG-Upsert (`reset_existing=False`) mit monoton wachsender Knoten-/Kantenzahl.

---

### § 32.5 Architekturzeichnung: Fokussierte Tier-A/B Read-Back-Schleife vs. Entkoppelte Tier-C Parity-Stores

```mermaid
flowchart LR
    subgraph Sources["Move-2024 Quellen, .mv Bytecode & BigQuery Cyber-Korpus"]
        S1["17 Sui-Protokolle (1.427 .move, 625 .mv) + Revela V1->V2 Diff"]
        S2["BigQuery shadow_asi_arch (373.740 Raum, 1.188 Group-1 Findings, DOM-001..101)"]
    end

    subgraph TierAB["Tier A & B: Aktive Rückspeisende Graphen (Hot-Path Read-Write)"]
        K["Kùzu 0.11.3 + tree-sitter-move (move.so) — AST/CFG/CPG + W1..W11"]
        SC["Sophia III (6-Tupel Negativcache) + Cognee ECL (FALSIFIED Penalties)"]
        PGQ["DuckDB + DuckPGQ CSR — Exakte Sink-Distanz d_PGQ(i, S_econ)"]
        HDC["HelixDB 4096-Bit HDC (512B POPCNT) — Near-Duplicate Seed-Filter"]
        NEO["Neo4j 5.26 L3 (:7687 PC/GCP) — Cross-Protokoll Multi-Hop"]
    end

    subgraph Loop["Direkte Entscheidungs-Wirkung in t -> t+1"]
        LEO["8-Operator Leontief/Sheaf/Synergie (.sbf 0,09 ms / .arrow 0,62 ms)"]
        RC["shadow-rust-controller (PropertySpec + UCB1 + 4D/10D MAP-Elites)"]
    end

    subgraph TierC["Tier C: On-Demand / Cold-Parity (SHADOW_ENABLE_PARITY_STORES=0, F-28 erhalten)"]
        PAR["ArcadeDB (:2480) & LadybugDB (0.15.3) — Nur bei aktivem Paritäts-/Audit-Lauf"]
    end

    S1 --> K
    S2 --> LEO
    K --> PGQ
    K --> HDC
    K --> NEO
    K --> LEO
    PGQ -->|"d_PGQ = inf -> p_eff = 0"| LEO
    SC -->|"Skip widerlegte 6-Tupel & dämpfe FP-Arme"| RC
    HDC -->|"512B POPCNT Dedup (außerhalb Gate B/C)"| RC
    NEO -->|"Cross-Protocol Attack Paths"| RC
    LEO -->|"Primal x (Sinks) & Adjoint y (Roots)"| RC
    RC -->|"SUPPORTS / REFUTES + Neue Episoden"| K
    RC --> SC
    K -.->|"Optionaler Snapshot-Vergleich ohne Hot-Path-Bremse"| PAR
```

---

## Kapitel 33: Wofür Jedes `external_framework` Dient, Autonome Inter-Framework-Kommunikation (`Revela -> Skry/Knowdit -> Movy 10 Subcommands <-> Prover/SMT -> PARALLAX`), Die `7 Orakel-Löcher` & Alle `28` Gebundenen Rust-Crates (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md`](docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)  
> **Abgeglichene Quellen & Verträge:** [`config/frameworks.json`](config/frameworks.json) &bull; [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§24.3`, `§25.3`, `§27`, `§32`) &bull; [`docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md`](docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md) &bull; [`schemas/protocols_17_targets.schema.json`](schemas/protocols_17_targets.schema.json)

### § 33.1 Wofür ist jedes der `14` Frameworks da — und welches „Orakel-Loch“ schließt SHADOW durch gezielte Vorfütterung?

Kein einzelnes Sicherheitswerkzeug findet komplexe Sui-Move- und Multi-Protokoll-Bugs allein: Statische Scanner liefern ungeprüfte Warnungen, Fuzzer ersticken an engen `assert!`-Guards (`82.336` Pre-Execution-Aborts), Prover brauchen nicht-tautologische Spezifikationen, und Fork-Simulatoren brauchen typgültige Multi-Step-BCS-PTBs. Deshalb nutzt SHADOW jedes Framework **exakt für seine strukturelle Stärke** und schließt dessen blindes „Orakel-Loch“ durch **direkte Artefakt-Übergabe des Vorgänger-Tools**:

| # | Framework (`external_frameworks/` / CLI) | Wofür es in SHADOW exakt da ist (Spezialstärke) | Blindes „Orakel-Loch“ bei isoliertem Aufruf | Wie SHADOW es vorfüttert & mit dem nächsten Framework koppelt (`Inter-Framework Handoff`) | GCP / Azure Status |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **1** | **`revela`** (`1.0.1-alpha`, `revela -b <mod.mv>`) | Dekompiliert geschlossenen On-Chain-Bytecode (`0xA11CEB0B`, `625` `.mv`-Module inkl. `FlowX`, `Bluefin`, `Kriya`, `Nemo`, `Typus`) zurück in lesbaren Move-Code und macht **Upgrade-Diffs (`V1 -> V2` Version-Skew `C6`/`D5`)** sichtbar. | Liefert nur dekompilierten Text ohne Aussage über Erreichbarkeit oder Ausbeutbarkeit. | Extrahiert `.mv` aus `:9002/:9005` `GetObject` $\to$ `dual_graph::diff_cross_package_upgrade(V1, V2)` $\to$ übergibt geänderte Struct-/SharedObject-Funktionen direkt an `tree-sitter-move`, `Skry` und `sui-prover --functions`! | **AKTIV** auf GCP & Azure |
| **2** | **`sui-move-lint`** (`sui 1.69.1/1.84.2`, `--offline --lint`) | Schneller `T0`-Compiler-Check (`W99001..W99011`): erkennt `unused_capability`, `unconsumed_hot_potato` (`D1`) und unsichere Casts in Move-2024-Paketen. | Rein syntaktisch/lokal; viele Lints sind ohne Wirtschaftsfluss harmlos. | Filtert Rule-8-Rauschen (`balance::join`) aus und speist echte Hot-Potato-/Cap-Anomalien als `T0`-Vorbedingungen in `PropertySpec`. | **AKTIV** auf GCP & Azure |
| **3** | **`skry`** (`SKRY_NO_LLM=1`, Datalog) | Interprozedurale Datalog-Faktenextraktion (`writes_shared`, `reads_feed`, `takes_cap`, `transfers`, `mints_burns`, `dof_access`, `upgrade_dep`) über ganze Pakete. | Keine Pfad-Machbarkeits- oder Wertfluss-Rechnung (`256`-Bit). | Schreibt deterministische Fakten in `kuzu_l2_db` (`W1..W11`) $\to$ `kuzu_l2_w1_w10.arrow` $\to$ triggert im selben Zyklus `Movy --include-functions` & `Z3/cvc5`! | **AKTIV** auf GCP & Azure |
| **4** | **`movescanner`** (`12` Templates `CAP-01..TIME-12`) | Schneller Bytecode-/Quell-Musterscanner (`63 ms/Mod`) für fehlende Capability-Checks (`C1–C3`) und Clock-/Zeit-Fehler (`E1–E5`). | Schwach bei tiefer `Q64.64`-Arithmetik (`A1`); keine Gegenkontrolle. | Kombiniert mit `Knowdit` in `run_skry_and_movescanner_gate()` (`knowdit_rex_ityfuzz_graph_engine.py:L581`) $\to$ hebt Kanten-Gewichte für Leontief. | **AKTIV** auf GCP & Azure |
| **5** | **`knowdit`** (`1.1.3` + `knowdit-parser`, `external_frameworks/knowdit`) | Baut aus Move-Bytecode (v6) & Move-2024-AST den semantischen DeFi-Wissensgraphen (`SharedObject`-Mutationen, `Capabilities`, Call-Graph: `683` `StaticDatalogFactNode` in `knowdit_facts.json`). | Statischer Graph ohne dynamische Transaktionssequenzen. | Speist direkt `[GraphActionLoop]` in `rust_controller/src/main.rs` sowie die `N=529` funktionsgranulare Leontief-Matrix! | **AKTIV** auf GCP & Azure |
| **6** | **`movy` (`v0.0.4` Sovereign Core, `external_frameworks/movy`)** | **`10` Crates (`488 pub fn`s, `43` Flags, `10` Subcommands):** Hochdurchsatz In-Memory-Greybox-Fuzzer (`700–5.000 PTBs/s`), Concolic `TreeTracer`, statische Analyse, Repo-/Call-/Type-Graph-Export und `7` native Sui-Oracles (`Proceeds`, `Overflow`, `PrecisionLoss`, `TypedBug`, `TypeConversion`, `BoolJudgement`, `InfiniteLoop`). | Ohne Führung bleibt Fuzzer an engen `u256`-Bitmasken/`assert!`-Guards hängen oder fuzzt irrelevante Helper. | **Vollnutzung aller 10 Subcommands (`§ 33.2`):** Leontief Adjoint $y_j$ setzt `--privilege-functions`, Primal $x_i$ setzt `--include-functions`, `invariant_synthesizer.rs` injiziert `--extra-sources shadow_oracle_<target>.move`, und `Z3SeedFeedbackTransmuter` liefert exakte 32B-BCS-Seeds zum Guard-Durchbruch! | **AKTIV** (`8` W. GCP / `6` W. Azure) |
| **7** | **`sui-prover` (`1.5.3`, `external_frameworks/sui-prover`) + `boogie` (`3.5.8.0`)** | **`5` Crates (`1.495 pub fn`s, `31` Flags):** Formale funktionale Verifikation von Move-2024-Modulen (`#[ext(spec(prove, target=...))]`) über Boogie-Zwischensprache. | Ohne Domänen-Spezifikation beweist er nur Abwesenheit trivialer Aborts, nicht ökonomische Solvenz (`B1/B3/B5`). | `invariant_synthesizer.rs` generiert aus den `30` Defektklassen (`A1–F5`) & Sheaf-Spannungen gezielte Solvenz-/Rundungs-Specs und ruft `sui-prover --functions <top_y> --split-paths --use_array_theory` inkl. Patched-Negativkontrolle auf. | **AKTIV** auf GCP & Azure |
| **8–9** | **`z3` (`4.13.4`) + `cvc5` (`1.4.2`) Dual-Solver Racer** | Exakte bitgenaue `QF_BV` `(_ BitVec 256)`-Entscheidung für `Q64.64`-Shifts (`checked_shlw`), $\lfloor a S / A \rfloor$-Share-Inflation und Orakel-Konfidenzschranken. | Zwei Solver auf einer ungeerdeten Formel beweisen nichts über echten Bytecode. | Nur `[BYTECODE_GROUNDED_SMT2]` mit verifiziertem Quell-SHA-256 wird akzeptiert; jedes `SAT`-Modell wird über `Z3SeedFeedbackTransmuter` (`Exact/Plus1/Minus1/BitFlip/Dust`) sofort in ausführbare BCS-Inputs für `Movy` & `PARALLAX` übersetzt! | **AKTIV** auf GCP & Azure |
| **10** | **`parallax` (`sui-fork-real` HTTP/2 gRPC `:9002` / `:9005`)** | Zustandsbehaftete Multi-Protokoll-PTB-Simulation (`SimulateTransaction`) auf echten Objektzuständen + `149B` Pyth-Preisfeeds (`FlashLoan -> Oracle/Swap -> Liquidate -> Repay`). | Braucht exakt typisierte `TransactionData::V1`-BCS-Ketten (`SplitCoins`, `Argument::Result(0)`) und einen echten Mainnet-Checkpoint für `E3`. | Empfängt Kandidaten aus `Movy` + `Z3/cvc5` + `multi_protocol_aggregator.rs` und führt **inline** sowohl den Unpatched-Run (`:9002`) als auch die gekoppelte **Patched-Negative-Control (`:9005` $\le \$0$)** aus (`0` Hängenbleiben bei `NOT_RUN`). | **GCP: Mainnet-CP (`E3`)** · **Azure: Devnet-Fork (`E2`; Mainnet-CP syncbar)** |
| **11–13** | **`certora-cvlm` (`RC=127`), `rex`, `ityfuzz` (`0.1.0`)** | `cvl-move-proto` Regelparser (`cvlm_honest_wrapper.py`); `ityfuzz` EVM/Move-Hybrid; `rex` Platzhalter. | `certoraSuiProver`/`CERTORAKEY` nicht installiert; `ityfuzz` scheitert mit `UNKNOWN_VERSION` an Move v6/v7; `rex` unaufgelöst. | **100 % ehrlich fail-closed (`reward = 0.0`, `record_pull = false`, `0` Fake-Proofs).** Historisches `Belobog` bleibt im produktiven Kern stillgelegt (`Zero-Belobog`), steht aber für isolierte Staging-Benchmarks (`64-Slot / 4 MiB` Ringpuffer, `§24.3`) kontrolliert als Vergleichsreferenz bereit. | **Fail-Closed abgegrenzt** |

---

### § 33.2 Vollständige Aktivierung aller `10` Subcommands & Präzisions-Flags von `Movy v0.0.4` (`Keine ungenutzten Fähigkeiten!`)

In [`nonlinear_graph_engine.py:project_decoupled_verifier_search_parameters`](src/sui_audit_workflow/nonlinear_graph_engine.py#L1795-L1825) und [`vm_execution_bridge.rs`](rust_controller/src/vm_execution_bridge.rs) sind alle **10 Subcommands** (`7` unter `movy sui`, `3` unter `movy analysis`) mit klaren Upstream-/Downstream-Partnern verankert:

1. **`movy analysis export-repo-info`**, **`movy analysis call-graph`** & **`movy analysis type-graph`:** Exportieren aus kanonischen `0xA11CEB0B` `.mv`-Paketen digest-adressierte Modul-, Typ- und Call-Graphen direkt in die Kùzu-CPG-/DualGraph-Vorstufe.
2. **`movy sui static-analysis`:** Statischer Vorlauf über alle `17` Protokolle (mit Rule-8-Filter gegen harmlose `balance::join`-Warnungen) $\to$ liefert Funktionsziele an `movy sui fuzz`.
3. **`movy sui trace-tx`:** Extrahiert reale historische Transaktionssequenzen aus lokalen Checkpoints als typgültige Sequenz-Vorlagen für `movy_adapter_sequence`.
4. **`movy sui build-deploy`** & **`movy sui test`:** Lokale Offline-Kompilierung und deterministische Invarianten-Fixtures (`--object-mapping` $\times$ `--test-ty`) ohne Netzwerkzugriff.
5. **`movy sui fuzz`:** Produktiver Hauptfuzzer mit **`--privilege-functions <top_adjoint_y>`**, **`--include-functions <top_primal_x>`**, **`--flash-wrapper {cetus,navi,deepbook,scallop,suilend}`**, **`--extra-sources shadow_oracle_<target>.move`** und **`--rpc 127.0.0.1:9005`**.
6. **`movy sui fuzz-one --trace`** & **`movy sui replay-seed --trace`:** Gezielte Einzel-Seed-Nachverfolgung und `(_ BitVec 256)`-Concolic-Branch-Inversion für jeden durch `Z3/cvc5` oder `Movy` gemeldeten Kandidaten vor der Übergabe an `PARALLAX :9002/:9005`.

---

### § 33.3 Schutzgesetz `F-27` / `F-28`: Alle `28` Lokal Gebundenen Rust-Crates + `6` Agent-Crates + `pub mod monitor;`

Geprüft bei jedem Commit durch `gitops_guard.py check-protection` (`EXPECTED_BOUND_LOCAL_CRATES = 28`):
- **`16` Souveräne Kern-Crates (`crates/*`):** `domain`, `campaign-controller` (`Markov S0..S8`), `capability-registry`, `scheduler` (`PrequentialHedgeCalibrator`), `graph-model` (`TemporalHyperedge`, `BitemporalInterval`), `graph-store` (`GraphBackend`), `graph-projection` (`BitVectorProjection`, `CsrMatrixF64`, `HdcSignature4096`), `property-model`, `property-backends`, `search-planner` (`AtlasLeontiefMissionPrior`), `context-builder`, `model-router`, `evidence-store` (`ZeroCopyCheckpointDescriptor`, `TgmsTrustBoundaryDescriptor`, `AZURE_CHECKPOINT_REF_ROOT`), `validators`, `replay`, `observability` (`FrameworkHandoffSpan` mit `IG/s`).
- **`7` Adaptierte Movy-Subsysteme (`crates_movy_adapted/*`):** `movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_graph`, `movy_adapter_oracles`, `movy_adapter_orchestrator`, `movy_adapter_sequence`, `movy_adapter_smt`.
- **`5` Externe Verifier-Adapter (`adapters/*`):** `decompiler` (`Revela`), `rust-fuzz` (`Movy`), `sui-compiler` (`sui move build --offline --lint`), `sui-prover` (`sui-prover` + `Boogie`), `sui-simulation` (`PARALLAX :9002/:9005`).
- **`+6` Forschungs-Agenten (`agents/*` in Root-`Cargo.toml`):** `domain-curator`, `planner`, `specification-author`, `framework-specialist`, `skeptic`, `maintenance` + **`pub mod monitor;`** in [`rust_controller/src/lib.rs`](rust_controller/src/lib.rs).

---

### § 33.4 Architekturzeichnung: Geschlossene Inter-Framework-Kommunikation (Wie die Werkzeuge sich gegenseitig steuern)

```mermaid
flowchart TD
    subgraph T0["Stufe T0/T1: Dekompilierung, Move-2024 AST & Statische Datalog-Fakten"]
        REV["Revela -b (0xA11CEB0B .mv) — V1 -> V2 Upgrade-Skew Diff (C6/D5)"]
        LINT["sui move build --offline --lint + tree-sitter-move (move.so)"]
        DAT["Skry (W1..W11) + MoveScanner (12 Tpl) + Knowdit (683 DeFi-Fakten)"]
    end

    subgraph Brain["Mathematische & Kognitive Übersetzung (Kein blindes Fuzzing!)"]
        LEO["8-Operator Leontief + 8-Subset Synergie — High Adjoint y (Roots) vs. High Primal x (Sinks)"]
        SYN["invariant_synthesizer.rs — Kompiliert shadow_oracle_<t>.move + QF_BV256 .smt2 + #[ext(spec)]"]
    end

    subgraph T2["Stufe T2/T3: Gegenseitige Verstärkung zwischen Fuzzer, Prover & Dual-SMT"]
        MOVY["Movy v0.0.4 (10 Subcommands) — fuzz (--privilege-functions, --extra-sources) + fuzz-one/replay-seed"]
        PROV["Sui-Prover 1.5.3 + Boogie 3.5.8 — --functions <top_y> --split-paths"]
        SMT["Z3 4.13.4 + cvc5 1.4.2 Racer — Bytecode-geerdetes (_ BitVec 256)"]
        TRANS["Z3SeedFeedbackTransmuter — SAT-Modell -> Exact/Plus1/Minus1/BitFlip 32B BCS-Seeds"]
    end

    subgraph Gate["Stufe T3+: Mehrprotokoll-Replay & Gekoppelte Gegenkontrolle"]
        PAR["PARALLAX :9002 (Unpatched) & :9005 (Inline Patched-Control <= $0) + 12x 149B Pyth"]
    end

    REV --> LINT --> DAT --> LEO --> SYN
    SYN -->|"--extra-sources + --privilege-functions"| MOVY
    SYN -->|"#[ext(spec)] Move-2024 Invarianten"| PROV
    SYN -->|"QF_BV256 Constraints"| SMT
    SMT -->|"SAT-Gegenbeispiel"| TRANS
    TRANS -->|"Knackt enge u256-Guards in Movy"| MOVY
    MOVY -->|"Stagnation / Abort > 95% -> AdaptiveInvariantMutation"| SYN
    MOVY -->|"Crash-Trace / PTB-Seed"| PAR
    PROV -->|"Disproved Witness"| PAR
    TRANS -->|"Konkrete CallArgs"| PAR
```

---

## Kapitel 34: Vollständige Mathematische Architektur (`docs/06` + `00-MASTER` + `§23.3–§29`), `8` Gekoppelte Solver inkl. Geordneter `8`-Teilmengen-Synergie, Cybersecurity-Domänenwissen (`373.740` $\times$ `4096` HDC) & Jetson-Roofline (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md`](docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md)  
> **Abgeglichene Quellen & Verträge:** [`docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md`](docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md) &bull; [`docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md`](docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md) &bull; [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§23.3–§29`, `§33`) &bull; [`schemas/sbf_v1_priors.schema.json`](schemas/sbf_v1_priors.schema.json)

### § 34.1 Abgleich `docs/06` & `00-MASTER` gegen den Produktivcode: Markov $S_0..S_8$, Kombinatorische `80,39 %`-Raumreduktion & Die `8` Aktiven Solver

Alle mathematischen Modelle aus [`docs/06`](docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md), [`docs/13`](docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md) und [`shadow1_full §23.3–§29`](shadow1_full_architecture_master_plan.md) sind hier widerspruchsfrei mit ihrer realen Code-Implementierung abgeglichen:

1. **Absorbierende 9-Zustands-Markov-Kette ($S_0 \dots S_8$, Fundamentalmatrix $N = (I - Q)^{-1}$):**
   - `S0 IDLE` $\to$ `S1 CPG_MAPPED` $\to$ `S2 SPEC_SYNTH` $\to$ `S3 MULTI_TOOL_EXEC` $\to$ `S4 ANOMALY_FLAGGED` $\to$ `S5 FORK_SIMULATED` $\to$ `S6 INDEPENDENT_GATE` $\to$ absorbierend in **`S7 CLEANED_NEGATIVE_CACHE`** (widerlegt) oder **`S8 ACCEPTED_VERIFIED`** (`crates/campaign-controller` & `src/sui_audit_workflow/math_models.py:L32`).
2. **Hierarchische Kombinatorische Raumreduktion (`373.740` BigQuery-Vektoren $\to$ `4.060` Roh-Tripel $\to$ `796` Pareto-Missionen = `80,39 %` Rauschreduktion):**
   - **`30` kanonische Move-Defektklassen (`A1–F5`)** über **`6` Touch-Kanäle** (`Betrag`, `Position`, `Berechtigung`, `Objekt`, `Zeit`, `Nachricht`) und **`3` Kausalrollen** (`9 Produzenten`, `8 Propagierer`, `7 Monetarisierer`) sowie **`6` formale Kausalkanten** (`PRODUCES_MISPRICING` $\to$ `PROPAGATES_ACCOUNTING_DRIFT` $\to$ `ENABLES_CAPITAL_AMPLIFICATION` $\to$ `MONETIZES_VIA_LIQUIDATION` / `MONETIZES_VIA_FLASH_LOAN` / `MASKS_WITH_DUST`, Paradekette `E1 x F2 x F1`).
   - Materialisiert auf **`12.458` Funktionen $\times$ `30` Klassen = `373.740` Evaluierungsvektoren** (`373.248` gerichtete Multi-Tier-Kombinationen), komprimiert auf **`796` Missionen** (`96` Tier-1 Same-Channel + `300` Tier-2 Causal-Chain + `400` Tier-3 Cross-Channel) $\times$ **`489` Multi-Defekt-Combos**, repräsentiert im **`4096-Bit` HDC-Raum** (`512 B/Row`).
3. **Die `8` Produktiven Nichtlinearen & Kombinatorischen Solver (`N = 529+` funktionsgranulare Knoten in `nonlinear_graph_engine.py`):**

| # | Mathematischer Operator | Exakte Gleichung & Warum er den Frameworks Richtung gibt | Python- & Safe-Rust-Implementierung (`Datei:Zeile`) | Zwingender Stabilitäts- & Vertrauens-Guard |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Sparse-Leontief Primal & Adjoint** | $(I - \alpha_t A_t)x_t = d_t$ (**Downstream Sink Risk $x_i$**) & $(I - \alpha_t A_t)^\top y_t = c_t(w_m)$ (**Upstream Leverage Root $y_j = \partial(c^\top x)/\partial d_j$**) | `nonlinear_graph_engine.py:L276`, `effort_leontief.py:L194` $\leftrightarrow$ `mission_filter.rs:L446`, `CsrMatrixF64` | `Guard 1..5`: $\hat{\rho} < 1-10^{-10}$, $\hat{\kappa}_1 \le 10^{12}$, $x,y \ge 0$, $\|r\|_{1,\infty} \le 10^{-9}$, `A[target, source]`. **High $y_j$ $\to$ `movy --privilege-functions` & `sui-prover --functions`; High $x_i$ $\to$ `movy --include-functions` & `PARALLAX`!** |
| **2** | **3-Layer Supra-DIIM Kaskade** | $q(t+1) = \operatorname{clip}((I-K)q + K A_{\text{supra}} q + K B_{\text{lag}} q(t-\tau) + K u)$ über $L_{\text{liq}} \times L_{\text{orc}} \times L_{\text{obj}}$ ($\gamma_{\text{crit}} = 0.5114$) | `nonlinear_graph_engine.py:L853` $\leftrightarrow$ `multi_protocol_aggregator.rs:L127` | Erkennt überkritische Cross-Layer-Ansteckung, selbst wenn jede Einzelschicht subkritisch ($\rho < 0.58$) wirkt. |
| **3** | **Monotones Eisenberg-Noe Active-Set Clearing** | $p^* = \min(\bar{p}, \max(0, e + \Pi^\top p^*))$, $\Delta D = \max(0,-r_{\text{after}}) - \max(0,-r_{\text{before}})$ | `nonlinear_graph_engine.py:L921` $\leftrightarrow$ `accumulation_engine.rs:L12` (`SignedU256`, `Q64.64`) | Exakter Tarski-Fixpunkt für zyklische Sui-LST-/Lending-Ringe mit $\rho(A_{\text{SCC}}) \ge 0.95$; kein Doppelzählen alter Defizite (`truncated: bool` explizit). |
| **4** | **Periodisch rückverankertes Sherman-Morrison-Woodbury** | $x' = x + \alpha Y(I - \alpha V^\top Y)^{-1}V^\top x$ (`< 1 ms` für Kanten-Boost $+\alpha uv^\top$ oder Widerlegung $-\alpha uv^\top$) | `nonlinear_graph_engine.py:L962` $\leftrightarrow$ `search_planner.rs:L115` | Prüft `\|denom\| >= 1e-6` + Residuum `Guard 4`; nach spätestens **$M = 16$** Updates automatischer exakter CSR-Re-Solve. |
| **5** | **Dünnbesetztes $O(h\|E\|)$ Tropisches Max-Plus $(\max, +)$** | $(W^{\otimes h})_{ij} = \max_k ((W^{\otimes(h-1)})_{ik} + W_{kj})$ mit $W_{ij} = \log g_{ij}$ für $h = 1 \dots 8$ | `nonlinear_graph_engine.py:L1092` $\leftrightarrow$ `cross_protocol_correlator.rs:L60` | **Kein dichtes $O(N^3)$-NumPy (`15 TB` OOM)!** Rein dünnbesetztes CSR-Bellman-Ford (`< 2 MB RAM`, `< 3 ms`), konvergiert ohne $\rho < 1$. |
| **6** | **`RedHerring` Sink-Distanz-Barriere ($d_{\text{PGQ}}$)** | $p_i^{\text{eff}}(t) = p_i(t)\cdot\exp(-\beta_{\text{sink}}\cdot d_{\text{PGQ}}(i, \mathcal{S}_{\text{econ}}))$, $d = \infty \implies p_i^{\text{eff}} = 0$ | `nonlinear_graph_engine.py:L1165` $\leftrightarrow$ `mission_filter.rs:L120` | Trennt Distanz `0`, `unreachable` und `query_failed`; blockiert Decoy-Helper ohne Pfad zu `Coin`/`Balance`/`AdminCap`. |
| **7** | **Cellular-Sheaf-Laplacian $\Delta_{\mathcal{F}}$ + Three-Factor Hebbian + Fixed-Share Hedge** | Kohomologie-Spannung an Modulgrenzen + $w_m(t+1)$ mit Excess-Mass Floor $w_{\min} \le 1/K$ (`Commit 589fffe`) | `nonlinear_graph_engine.py:L1221, 1299, 1422`, `release_learning.py:L103` $\leftrightarrow$ `bandit_policy.rs:L117` | Anti-Lookahead (`label_time < tick`), Brier-Gate (`brier_adaptive <= brier_equal`), strikte Kappung **`bounded_e1_prior <= 0.20` (`E1_SEARCH_PRIOR_ONLY`)**. |
| **8** | **Geordnete `8`-Teilmengen-PTB-Synergie & Banzhaf-Attribution (`M5: I1 ^ I2 -> bot`)** *(NEU verankert!)* | Wertet für geordnete 3-Step-PTBs (`Flash -> Oracle/Swap -> Liquidate/Repay`) alle $2^3 = 8$ Teilmengen aus: $\Delta_{ij}(S) = v(S\cup\{i,j\}) - v(S\cup\{i\}) - v(S\cup\{j\}) + v(S)$ + $\Delta_{012}$ | `nonlinear_graph_engine.py:L1860` (`compute_ordered_8subset_ptb_synergy`) | **Strikte Reihenfolge-Bindung** (8 Teilmengen bei fixierter Call-Ordnung, keine kommutative Mengenannahme!); entlarvt emergente Kompositions-Brüche, bei denen jeder Einzel-Call sicher scheint (`bounded_e1_prior <= 0.20`). |

---

### § 34.2 Vollständige Cybersecurity- & Move-Domänenwissen-Landkarte (`Wo liegt das echte Wissen zur intelligenten Steuerung?`)

Statt unstrukturierter Text-Dumps oder der gesperrten Altdatei `ALL_56_VERIFIED_FINDINGS.json` speisen **fünf geprüfte Cybersecurity- und Move-Wissensschichten** die Invarianten- und Seed-Synthese:

1. **Reale Move- & DeFi-Schwachstellen-Datenbank (`BigQuery shadow_asi_arch` + lokaler Spiegel [`data/knowledge/advanced_domain_catalog.json`](data/knowledge/advanced_domain_catalog.json)):**
   - `1.188` reale historische Move-/DeFi-Findings (`Group 1`), `68` / `101` verifizierte Domänenmuster (`DOM-001` bis `DOM-101`, darunter `11` NAVI Prime, `7` Scallop, `7` Suilend, `7` Bucket, `6` Aftermath, `5` DeepBook v3, `4` Cetus `checked_shlw`/`Q64.64`, `6` Haedal/Volo LST, `10` Sui Bridge/Core, `48` Oracle-Muster), `20` `PropertySpec`-Templates (`Group 2`) und `16` Kalibrierpaare (`Group 3`).
2. **Kanonische Defekt-Ontologie ([`data/knowledge/canonical_defect_taxonomy.json`](data/knowledge/canonical_defect_taxonomy.json)):**
   - Alle `30` Klassen (`A1–F5`), `6` Kanäle, `3` Rollen, `6` Kausalkanten, `7` Orakel-Löcher und alle **`10` Multi-Window-U256-Akkumulationsmetriken** (`cumulative_value_delta`, `cumulative_reserve_delta`, `cumulative_share_drift`, `cumulative_debt_drift`, `oracle_age_and_deviation`, `rounding_remainder_sum`, `unique_state_transitions`, `version_mix`, `cross_protocol_path_count`, `reproducibility_score`) gegen unsichtbare Micro-Drains.
3. **Die `5` Hash- & Review-gegateten Knowledge-Stores ([`data/knowledge_stores/`](data/knowledge_stores/)):**
   - `codewissen/`, `dokuwissen/`, `graphwissen/`, `laufzeitwissen/`, `verifikationswissen/` (jeweils mit `STORE_MANIFEST.json`, gelesen über `KnowledgeStoreClass` in `framework_adapters.rs:L40` & `verified_knowledge_store_reader.py`).
4. **Live-Bytecode-, Upgrade- & Datalog-Wissen (`/dev/shm/shadow_ipc/knowdit_facts.json` + [`sui_mainnet_live_registry.json`](data/knowledge/sui_mainnet_live_registry.json) + [`codex_model_router_8_couplings_specs.json`](data/knowledge/codex_model_router_8_couplings_specs.json)):**
   - `V1` + `V2` 64-Hex Paket-Digests aller `17` Sui-Protokolle (`Revela` Upgrade-Skew), `12` reale `149B` BCS Pyth-Feeds und `683` aus den Zielpaketen extrahierte DeFi-Fakten.
5. **Episodisches & Symbolisches Gedächtnis (`move_rules.metta` + `asi_arch_memory.db` + Cosmos DB `shadow-memory-cosmos` + Foundry IQ `shadow-memory-search` `1536-d`):**
   - Speichert verifizierte Widerlegungen (`FALSIFIED` $\neq$ `UNPROVEN`) und synchronisiert Architektur-/Entscheidungswissen über `sync_swarm_and_architecture_memory.py`.

---

### § 34.3 Präzisiertes Hardware- & Jetson-Speicherbudget (`7.485 MiB = 7,31 GiB`, Roofline-Arbeitsteilung)

Gemäß `shadow1_full §22.3 & §23.4` (`OpenClaw c6691c6c`) gilt für die Co-Prozessor-Entlastung ohne OOM-Risiko:
- **Jetson Orin Nano (`or@192.168.178.36`, `/home/or/venvs/shadow-gpu-current/bin/python3`, Ampere `sm_87`, `CUDA 13.2`, `7.485 MiB = 7,31 GiB` Unified RAM):**
  - **Harte Peak-Obergrenze `<= 5.120 MiB` (`>= 2.365 MiB` freie Reserve):** Runtime/CUDA `768 MiB` + Sparse-CSR/cuSPARSE-Workspace `1.024 MiB` (`9,29 ms` FP64 Leontief-Solve verifiziert) + Graph/Arrow-Shard `512 MiB` + optionales lokales `OpenMath-Nemotron-1.5B` (`INT4`, **strikt außerhalb der TGMS-Vertrauensgrenze** als reiner `QF_BV256`-Kandidatengenerator!) `1.376 MiB` + KV/Headroom `1.440 MiB`. Fällt Jetson weg, rechnet die VM-CPU verlustfrei weiter.
- **LAN-PC (`192.168.178.41:7687`, `16 GB DDR4`, `i5-6600 AVX2`, `GTX 1060 3 GB`):** Hält `Neo4j 5.26` L3 + `DuckPGQ`-Snapshots und entlastet die `64-GiB` Azure-VM vollständig vom Neo4j-JVM-Speicher.

---

### § 34.4 Architekturzeichnung: Von `373.740` Domänenvektoren & `8` Solvern zur gezielten Multi-Framework-Aktion ($t \to t+1$)

```mermaid
flowchart LR
    subgraph Domain["Cybersecurity- & Move-Domänenwissen"]
        BQ["BigQuery + advanced_domain_catalog.json — 373.740 Vektoren, 1.188 Findings, DOM-001..101"]
        TAX["canonical_defect_taxonomy.json — 30 Klassen (A1-F5), 6 Kanäle, 10 U256-Metriken"]
        KS["5 Knowledge-Stores + knowdit_facts.json (683 Fakten) + V1/V2 Registry"]
    end

    subgraph Math8["8-Solver & Synergie-Engine (nonlinear_graph_engine.py + Jetson cuSPARSE)"]
        S1["1-3: Sparse-Leontief (Primal x / Adjoint y) + Supra-DIIM + Eisenberg-Noe"]
        S2["4-6: Periodic Woodbury (<1ms) + Sparse O(h|E|) Max-Plus + d_PGQ Barriere"]
        S3["7-8: Cellular-Sheaf + Hebbian + Fixed-Share Hedge + 8-Subset PTB-Synergie"]
    end

    subgraph Steer["Gezielte Framework-Steuerung & t -> t+1 Rückfluss"]
        BUS["SHADOW_SBF_V1 (.sbf 0,09 ms) + ARROW1 (.arrow 0,62 ms) — Guard 1..5, Prior <= 0.20"]
        ACT["High y -> Prover/Movy Privilege | High x -> Movy Include & PARALLAX :9002/:9005"]
        FB["ingest_verified_finding_and_recompute_priors (echter DualGraph-Reload, kein [],[])"]
    end

    BQ --> S1
    TAX --> S3
    KS --> S2
    S1 --> S2 --> S3 --> BUS --> ACT --> FB --> S1
```

---

## Kapitel 35: Wofür Jedes Modul, Jedes Crate & Jeder Adapter Dient — Vollständige Nutzungs- & Schnittstellenkarte (`rust_controller` `28` `.rs`, `28+6` Crates, `sui_audit_workflow` `26` `.py`, `edge_memory` `12` `.py` & `41` Atlas-Dateien) (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md`](docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)  
> **Abgeglichene Quellen & Verträge:** [`rust_controller/src/lib.rs`](rust_controller/src/lib.rs) &bull; [`rust_controller/Cargo.toml`](rust_controller/Cargo.toml) &bull; [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§26.1`, `§26.3`) &bull; [`src/sui_audit_workflow/mcp_server.py`](src/sui_audit_workflow/mcp_server.py) &bull; [`src/sui_audit_workflow/openclaw_sol_client.py`](src/sui_audit_workflow/openclaw_sol_client.py)

### § 35.1 Wofür ist jede Crate-Familie da? — Nutzungsprüfung von `crates/*`, `crates_movy_adapted/*`, `adapters/*` & `agents/*`

Keines der `28` lokal gebundenen Crates (`F-27`) oder `6` Workspace-Agent-Crates darf ein bloßer Linker-Platzhalter sein; jedes erfüllt eine klar abgegrenzte Systemaufgabe:

| Schicht & Verzeichnis | Enthaltene Crates (`Anzahl`) | Konkreter Zweck („Wofür ist das da?“) | Produktiver Aufrufer im System |
| :--- | :--- | :--- | :--- |
| **1. Domänen- & Kampagnenkern (`crates/*` Teil 1)** | `shadow-domain`, `shadow-campaign-controller`, `shadow-capability-registry`, `shadow-context-builder`, `shadow-model-router` (`5`) | Typsichere Move-/Paket-/Scope-Identitäten, absorbierende `Markov S0..S8`-Zustandsmaschine (`markov.rs`), Registry der `14` Verifier-Fähigkeiten und Routing auf genehmigte Modelle außerhalb der TGMS-Grenze. | `rust_controller/src/{main,framework_adapters,scheduler}.rs` |
| **2. Graph-, CSR- & HDC-Projektion (`crates/*` Teil 2)** | `shadow-graph-model`, `shadow-graph-store`, `shadow-graph-projection` (`3`) | Bi-temporale Kanten/Hyperkanten (`TemporalHyperedge`, `BitemporalInterval`), `GraphBackend`-Abstraktion, `BitVectorProjection` (`Vec<u64>`), `CsrMatrixF64` (Woodbury/Leontief) und `HdcSignature4096` (`4096-Bit` POPCNT). | `dual_graph.rs`, `mission_filter.rs`, `storage_router.rs`, `pkg69_all_28_crates_and_sbf_arrow_kernels.rs` |
| **3. Planung, Scheduler & Invarianten (`crates/*` Teil 3)** | `shadow-scheduler`, `shadow-search-planner`, `shadow-property-model`, `shadow-property-backends` (`4`) | `PrequentialHedgeCalibrator`, `ParetoFitness10D`, `AtlasLeontiefMissionPrior` und Übersetzung einer `PropertySpec` in Move-Specs, SMT-LIB `QF_BV256` und Movy-Oracles. | `scheduler.rs`, `scheduler_mmode.rs`, `search_planner.rs`, `property_spec.rs`, `invariant_synthesizer.rs` |
| **4. Evidenz, Validierung, Replay & Telemetrie (`crates/*` Teil 4)** | `shadow-evidence-store`, `shadow-validators`, `shadow-replay`, `shadow-observability` (`4`) | `ZeroCopyCheckpointDescriptor` (`AZURE_CHECKPOINT_REF_ROOT`), `TgmsTrustBoundaryDescriptor` (`2-Witness + Patched-Control`), Gate-Validatoren, deterministisches Replay und W3C `FrameworkHandoffSpan` (`IG/s` Frühabbruch). | `result_schema.rs`, `validation_gate.rs`, `parallax_fork.rs`, `main.rs`, `monitor.rs` |
| **5. Movy v0.0.4 Brücken (`crates_movy_adapted/*`)** | `movy_adapter_{dof,flash,graph,oracles,orchestrator,sequence,smt}` (`7`) | Verbindet Dynamic-Object-Fields, Flash-Loan-Wrapper (`Cetus`/`NAVI`/`DeepBook`/`Scallop`/`Suilend`), Call-/Type-Graph, die `7` Sui-Oracles, Worker-Slots, PTB-Sequenzmutatoren und `(_ BitVec 256)`-Concolic ohne Belobog mit dem Controller. | `vm_execution_bridge.rs`, `external_frameworks/movy`, `prover_smt.rs` |
| **6. Externe CLI-Adapter (`adapters/*`)** | `decompiler` (`Revela`), `rust-fuzz` (`Movy`), `sui-compiler` (`--offline --lint`), `sui-prover` (`Boogie`), `sui-simulation` (`:9002/:9005`) (`5`) | Kapselt Subprozess-Aufrufe, Timeouts (`124`), fehlende Binaries (`127`) und übersetzt Ausgaben verlustfrei in `NormalizedExecutionResult`. | `framework_adapters.rs`, `vm_execution_bridge.rs` |
| **7. 6-Rollen-Forschungsschwarm (`agents/*`)** | `domain-curator`, `planner`, `specification-author`, `framework-specialist`, `skeptic`, `maintenance` (`6` im Root-Workspace) | Kognitive Aufgabenteilung: Kuratierung $\to$ Hypothesenplanung $\to$ formale Spezifikation $\to$ Werkzeugwahl $\to$ Skeptiker-Gegenkontrolle $\to$ Index-/Wartungsdisziplin. | Workspace-Tests & `asi_arch_swarm.py` |

---

### § 35.2 Alle `28` Module in `rust_controller/src/*.rs` — Vollständige Aufgaben- & Caller-Karte (`57k` Zeilen Safe-Rust)

| # | Modul (`rust_controller/src/`) | Zweck („Wofür ist das da?“) | Zentrale Schnittstellen (`Zeile`) | Aktiver Upstream $\to$ Downstream |
| :---: | :--- | :--- | :--- | :--- |
| **1** | [`lib.rs`](rust_controller/src/lib.rs) | Exportiert alle `28` Module inkl. `pub mod monitor;` & `bound_local_crates_count() == 28` (`F-27`). | `bound_local_crates_count()` | `Cargo.toml` $\to$ `main.rs`, Tests, `gitops_guard.py` |
| **2** | [`main.rs`](rust_controller/src/main.rs) | Zentraler `24/7`-Daemon: orchestriert `[DAEMON ITERATION]`, `[Gate-A DOF]`, `[GraphActionLoop]`, Inline-`:9005`-Drain & `[ClosedLoopReceipt]`. | `query_kuzu_w1_w10_structural_hints`, `verify_causal_witness_match` | SHM-Bus $\to$ Verifier $\to$ Receipts |
| **3** | [`vm_execution_bridge.rs`](rust_controller/src/vm_execution_bridge.rs) | Führt alle installierten Binaries (`movy`, `sui-prover`, `revela`, `skry`, `knowdit`, `sui`) mit aufgelösten Target-Pfaden und `--extra-sources` aus. | `KnowditEngineSummary` (`L54`), `build_movy_fuzz_snapshot_args` | `main.rs` $\to$ `NormalizedResult` |
| **4** | [`storage_router.rs`](rust_controller/src/storage_router.rs) | Single-Writer für `shadow_ipc_bus.sqlite3` (WAL), `Sophia III`, `HdcDeduplicator`, `enqueue_kuzu_writeback_edge` und Azure/GCP-Pfadauflösung. | `effective_ipc_dir`, `resolve_shadow_checkpoint_root` (`L604`) | Controller $\to$ SQLite WAL / SHM |
| **5** | [`invariant_synthesizer.rs`](rust_controller/src/invariant_synthesizer.rs) | Kompiliert Move-2024 Oracles (`shadow_oracle_<t>.move`), `#[ext(spec)]` und geerdetes `QF_BV256`-SMT2; rekombiniert bei Stagnation neue `373k`-Invarianten. | `AdaptiveInvariantMutationState`, `synthesize_recombined_oracle_and_smt2` | `PropertySpec` + Sheaf $\to$ `Movy`/`Prover`/`SMT` |
| **6** | [`parallax_fork.rs`](rust_controller/src/parallax_fork.rs) | Baut signaturfreie BCS `TransactionData::V1`-PTBs (`SplitCoins`, rekursive fail-closed `TypeTag`s) und prüft Unpatched (`:9002`) vs. Patched (`:9005`). | `FullForkPtbVerifier`, `extract_oracle_fields_from_bcs_149` | Kandidaten + `149B` Pyth $\to$ Gate C |
| **7** | [`mission_filter.rs`](rust_controller/src/mission_filter.rs) | Liest `leontief_atlas_priors.{sbf,arrow}` nativ in Safe-Rust (`0` JSON), prüft `Guard 1..5` und blockiert System-/Test-/Ungrounded-Ziele. | `parse_leontief_atlas_priors_sbf`, `match_leontief_prior_for_seed_with_fn` | `.sbf`/`.arrow` $\to$ `scheduler.rs` |
| **8** | [`multi_protocol_aggregator.rs`](rust_controller/src/multi_protocol_aggregator.rs) | Synthetisiert mehrstufige DeFi-Kompositionspfade (`FlashLoan -> Oracle -> Lending/DEX`) über alle `17` Protokolle. | `DynamicCascadeParetoReport` (`L127`) | `DualGraph` + `8` Couplings $\to$ `parallax_fork.rs` |
| **9–10** | [`scheduler.rs`](rust_controller/src/scheduler.rs) & [`scheduler_mmode.rs`](rust_controller/src/scheduler_mmode.rs) | UCB1-Strategie-/Tool-Auswahl (`IG/s`, Event-Soft-Reset) + persistentes `4D/10D MAP-Elites`-Archiv (`from_json` / `to_top_k_json`). | `StrategyFamilyBandit`, `MapElitesGrid4D` | Priors + Penalties $\to$ `(Mission, Arm)` |
| **11–12** | [`search_space_4d.rs`](rust_controller/src/search_space_4d.rs) & [`search_planner.rs`](rust_controller/src/search_planner.rs) | Verwaltet den `373.248` / `373.740` 4D-Funktions-Defekt-Raum, die `489` Kombinationen und Kaskaden-Reduktionspläne. | `compute_cascade_reduction` (`L115`) | Domänenkatalog $\to$ Scheduler |
| **13–15** | [`framework_adapters.rs`](rust_controller/src/framework_adapters.rs), [`property_spec.rs`](rust_controller/src/property_spec.rs), [`generated_invariants.rs`](rust_controller/src/generated_invariants.rs) | Übersetzt die `5` `KnowledgeStoreClass`-Speicher und `30` Defektklassen in konkrete `PropertySpec`-Vor-/Nachbedingungen und CLI-Flags. | `KnowledgeStoreClass` (`L40`) | `data/knowledge_stores` $\to$ Synthesizer |
| **16–17** | [`kuzu_cache.rs`](rust_controller/src/kuzu_cache.rs) & [`dual_graph.rs`](rust_controller/src/dual_graph.rs) | Zero-JSON Arrow-IPC-Stream-Reader für `kuzu_l2_w1_w10.arrow` (`W1..W11` Hints) und `dual_graph_projection_stream.arrow` (`V1->V2` Upgrade-Diff). | `parse_arrow_ipc_string_table` (`L188`), `diff_cross_package_upgrade` | `/dev/shm/shadow_ipc/*.arrow` $\to$ Planer |
| **18–20** | [`bandit_policy.rs`](rust_controller/src/bandit_policy.rs), [`validation_gate.rs`](rust_controller/src/validation_gate.rs), [`result_schema.rs`](rust_controller/src/result_schema.rs) | Erzwingt `reward = 0.0` bei Fehlern/Timeouts/Ungrounded, `bounded_e1_prior <= 0.20`, `StrictGateVerdict` (`E2 != E3`), RFC-8785 Key & Byte-SHA-256. | `validate_and_cap_leontief_e1_prior`, `bind_artifact_bytes_sha256` | Tool-Runs $\to$ Gate A–D |
| **21–28** | [`prover_smt.rs`](rust_controller/src/prover_smt.rs), [`accumulation_engine.rs`](rust_controller/src/accumulation_engine.rs), [`monitor.rs`](rust_controller/src/monitor.rs), [`offline_poc_bundle.rs`](rust_controller/src/offline_poc_bundle.rs), [`cloud_sync.rs`](rust_controller/src/cloud_sync.rs), [`cluster_coordinator.rs`](rust_controller/src/cluster_coordinator.rs), [`trigger_engine.rs`](rust_controller/src/trigger_engine.rs), [`cross_protocol_correlator.rs`](rust_controller/src/cross_protocol_correlator.rs) | Steuert `sui-prover`/`Z3`/`cvc5` (`Z3SeedFeedbackTransmuter`), `SignedU256` (`10` Metriken), Watchdog/RSS (`13` Frameworks), Offline-PoC-Bundles, Cloud-Sync, `6+8` Worker-Partitionierung und `E1 -> E2` Zweitzeugen-Trigger. | `SignedU256`, `RollingCrossProtocolWindow` | Kompletter Laufzeit-Lebenszyklus |

---

### § 35.3 Wofür ist `src/sui_audit_workflow/` (`26` `.py`), `edge_memory/` (`12` `.py`) & das `41`-Dateien Quality-Atlas-Ökosystem da?

1. **`src/sui_audit_workflow/` (`26` Module — Kognition, Mathematik, Anti-FP, MCP & OpenClaw):**
   - **Mathematik & Kartografie:** `nonlinear_graph_engine.py` (`8` Solver + `.sbf`/`.arrow` + Verifier-Parameterprojektion), `cartography_and_4maps.py` (`Program/State/Economic/Causal`-Maps + Receipt-Prüfer), `combinatorics_engine.py` (`373.740 -> 796` Multi-Tier-Generator), `triplet_matrix_and_control.py` (`30` Klassen & 4D-Kontext), `math_models.py` (`Markov S0..S8`, `P1–P8`).
   - **Anti-False-Positive & Formale Prüfung:** `anti_fp_gate.py` (`Gate A–D`), `defensive_math_and_antifp_guard.py` (Tri-State Non-Vacuity & Dual-Solver-Hashcheck), `anti_false_positive_validator.py`, `z3_formal_prover.py`, `property_spec.py`, `real_framework_runner.py`, `framework_execution_matrix.py`, `protocol_analyzers.py`.
   - **Infrastruktur, MCP & Kontingentschonung via `OpenClaw` (`:18790`):** `azure_paths.py` (Azure-First-Pfade), `mcp_server.py` (`14` lokale Tools in `sui-shadow-audit-local`), `openclaw_sol_client.py` + native CLI `openclaw agent --model shadow-foundry/gpt-6.2-astra --thinking ultra` / `shadow-foundry/model-router` (**`0 %` Antigravity-Quota** für tiefe Audits!), `gcp_cloud_bridge.py`, `adk_canonical_pipeline.py`, `asi_arch_swarm.py`, `memory_graph.py`, `scheduler.py`, `search_pipeline.py`, `knowledge_store.py`, `cli.py`.
2. **`edge_memory/` (`12` Module — Graph-Ingestion, Episodengedächtnis & Edge-GPU):**
   - `kuzu_cpg_engine.py` (Move-2024 CST/AST/CFG/CPG + `64-d` Arrow), `sync_unified_multi_graph.py` (Multi-Graph-Sync + `ingest_verified_finding_and_recompute_priors`), `live_graph_analytics_and_sheaf_mutator.py` (Katz-Leontief, Attack-Paths, kNN-Transfer), `sophia_episodic_memory.py`, `cognee_ecl_feedback.py`, `cognee_ecl_pipeline.py`, `graphnosis_engine.py`, `puma_symbolic_engine.py`, `jetson_shadow_daemon.py`, `init_jetson_edge.py`, `offline_timeseries_parity.py`, `recovery_loop.py`.
3. **Alle `41` Quality-Atlas- & Proaktiv-Leontief-Dateien (`research/*`):**
   - `research/quality_atlas/` (`20` Dateien: `atlas.py`, `evidence_cube.py`, `effort_leontief.py`, `five_conditions.py`, `release_learning.py`, `graph_engine_parity_smoke.py` + `9` Szenario-/Design-Dokumente + `5` Testsuiten), `research/atlas_batch_pilot/` (`3`), `research/version_map_pilot/` (`5`), `research/telemetry_presence_check/` (`3`) + die `10` gekoppelten Laufzeitmodule oben.

---

### § 35.4 Architekturzeichnung: Zusammenspiel Python-Kognition (`sui_audit_workflow` + `OpenClaw`) $\leftrightarrow$ Safe-Rust-Ausführung (`rust_controller` + `28` Crates)

```mermaid
flowchart LR
    subgraph OpenClaw["Kontingentfreie Tiefenanalyse (:18790)"]
        OC["openclaw agent — shadow-foundry/gpt-6.2-astra (--thinking ultra) & model-router"]
    end

    subgraph PyLayer["Python Kognitions-, Graph- & 8-Solver-Schicht"]
        QA["research/quality_atlas (41 Dateien) + cartography_and_4maps.py"]
        EM["edge_memory (12 Module: Kùzu CPG, Sophia III, Cognee, DuckPGQ)"]
        WF["src/sui_audit_workflow (26 Module: 8-Solver Leontief, 373k Generator, AntiFpGate, MCP)"]
    end

    subgraph RustLayer["Safe-Rust Ausführungskern (57k LOC, F-27 = 28 Crates)"]
        CR["16 crates/* + 7 crates_movy_adapted/* + 5 adapters/* + pub mod monitor"]
        CTL["rust_controller/src/*.rs (28 Module: MissionFilter, Synthesizer, Bridge, PARALLAX, Gate)"]
    end

    OC -.->|"Read-Only Architektur- & Spec-Gegenprobe"| WF
    QA --> WF
    EM --> WF
    WF -->|"/dev/shm/shadow_ipc/*.{sbf,arrow,sqlite3}"| CTL
    CR --> CTL
    CTL -->|"Receipts, Episoden & SUPPORTS/REFUTES"| EM
```

---

## Kapitel 36: Die Geschlossene Validierungs- & Anti-False-Positive-Schleife — `TGMS` Trust Boundary, Gehärtetes `TOKI` + `AGM`, `ReplaySCM`, `8-Regel Φ_filter`, `5-Prüfer`-Selbsttest & P0-Code-Schließung (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md`](docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md)  
> **Abgeglichene Quellen & Verträge:** [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§22.1–22.2`, `§24.2`, `§28.4`) &bull; [`src/sui_audit_workflow/anti_fp_gate.py`](src/sui_audit_workflow/anti_fp_gate.py) &bull; [`src/sui_audit_workflow/defensive_math_and_antifp_guard.py`](src/sui_audit_workflow/defensive_math_and_antifp_guard.py) &bull; [`rust_controller/src/result_schema.rs`](rust_controller/src/result_schema.rs) &bull; OpenClaw `gpt-6.2-astra` (`fb6448c3` & `3fb6098d`) & `model-router` (`7945f88a`)

### § 36.1 Warum einfache Fuzzer-/LLM-Pipelines sich selbst täuschen — und wie unsere Level-3-Validierungsschleife (`TGMS` + `TOKI` + `ReplaySCM`) das ausschließt

Ohne harte Vertrauensgrenze fördern autonome Systeme unweigerlich Halluzinationen, `balance::join`-Lints, Tautologien oder einseitige Tool-Alarme zu scheinbaren „Treffern“ und vergiften damit ihre eigene Bandit-/Leontief-Rückkopplung. Project SHADOW erzwingt deshalb eine **dreistufig gehärtete Validierungsarchitektur**:

1. **Deterministische Lesegrenze nach `TGMS` (`crates/evidence-store` & `result_schema.rs`):**
   - **Außerhalb der Vertrauensgrenze (`0` Beweiskraft):** Alle LLMs (`gpt-6.2-astra`, `model-router`, `OpenMath-Nemotron-1.5B`), alle Heuristiken, `4096-Bit`-HDC-Ähnlichkeiten und alle Leontief-/Shapley-Scores (`immer E1`, `bounded_e1_prior <= 0.20`, `reward = 0.0`, `0` Bandit-Pulls).
   - **Innerhalb der Vertrauensgrenze:** Statischer Plan-/Typ-Prüfer, deterministischer Verifier-Executor, byte-adressierter Artefakt-Digest (`sha256:<hex>` über die realen Witness-/Receipt-Bytes) und unabhängiger Zweitfamilien-Prüfer (`witness_families_mask.count_ones() >= 2`).
   - **Unvollständigkeits-Vererbung:** Jede abgeschnittene Abfrage oder Kaskade (`truncated = true` oder `query_pages_truncated != []`) erbt zwingend `UNCHECKED`/`incomplete` und darf **niemals** als „kein Fehler vorhanden“ oder als Vollbeweis gewertet werden!
2. **Deterministische Schreibgrenze nach gehärtetem `TOKI` + `AGM`-Revision ohne blinde Recovery:**
   - **Kritische SHADOW-Härtung:** Anders als das ursprüngliche TOKI-Paper besitzt **kein LLM-Judge Schreibhoheit auf technischen Prüfstatus**!
   - Jeder Fakten-/Episoden-Commit bindet Gültigkeitszeit `(t_vs, t_ve)`, Transaktionszeit `(t_ts, t_te)`, erwartete Vorgänger-Generation und **K-Relations-Provenienz** (unabhängige Zeugenfamilien = `+`, gemeinsam notwendige Vorbedingungen = `×`; Wiederholungen derselben Quelle werden niemals zu zwei Zeugen!).
   - **AGM ohne blinde Recovery:** Wird eine Annahme widerlegt (`FALSIFIED`), schließt `t_te` das Intervall bi-temporal (historische `--as-of`-Abfragen bleiben byte-identisch reproduzierbar); entfällt später eine Gegenhypothese, lebt eine alte Kante **nicht** automatisch wieder auf, sondern bleibt ohne neuen Beweis `UNPROVEN`.
3. **Kausale Trennung statt Modellvotum (`ReplaySCM` `do`-Interventionen):**
   - **(a) Move-Typ vs. Namensheuristik:** Identische `TypeTag`-Signatur (`0x2::coin::Coin<T>`) bei umbenanntem Bezeichner prüfen.
   - **(b) Fehlender Guard vs. unvollständiger CFG:** Gekürzter Graph liefert `UNCHECKED`, niemals „fehlender Guard“.
   - **(c) Paket `V1` vs. `V2`:** Getrennt gepinnte 64-Hex `package_digest`s (`doc_package_key != move_package_digest`) — keine ungeprüfte Evidenzübertragung über Upgrades hinweg.
   - **(d) Gekoppelte Patched-Negative-Control (`Gate B/C`):** Jedes potenzielle `E2`/`E3`-Finding muss auf dem ungepatchten Ziel anschlagen **und** auf der minimal gepatchten Gegenkontrolle (`:9005` / gepatchte SMT-Formel) verschwinden (`ZERO_LOSS_PASS` / `UNSAT`).

---

### § 36.2 Das `8`-Regel Anti-False-Positive-Gate ($\Phi_{\text{filter}}$) & Strikte `E1` $\neq$ `E2` $\neq$ `E3`-Trennung

Implementiert in [`src/sui_audit_workflow/anti_fp_gate.py`](src/sui_audit_workflow/anti_fp_gate.py), [`defensive_math_and_antifp_guard.py`](src/sui_audit_workflow/defensive_math_and_antifp_guard.py) und [`rust_controller/src/result_schema.rs`](rust_controller/src/result_schema.rs#L703-L790):

| Gate / Regel | Geprüfte Invariante | Bei Verletzung |
| :--- | :--- | :--- |
| **`Gate A` — Bytecode-, Compiler- & Scope-Erdung** | Reales Zielpaket (kein `*_for_testing`, kein `0x1`/`0x2` Stdlib-Utility, kein Kalibrier-Mock), gültige Deserialisierung, kanonisches `0xA11CEB0B`-Bytecodeformat | Sofortige Quarantäne (`GateAQuarantineReason`), `reward = 0.0`, `record_pull = false` |
| **`Gate B` — Disjunkter 2-Zeugen-Konsens & Formel-SHA-256** | Mindestens **2 disjunkte Verifier-Familien** (`primary_solver_family != secondary_solver_family`, kein Z3-Echo auf identischer fehlerhafter Übersetzung!), verifizierter `formula_sha256`, Bayes-Posterior $\ge 0.9346$ | Ablehnung als Einzeltool-Hinweis (`E1`), keine Hochstufung |
| **Regel 1 & 2 (`Gate C`) — Anti-Loop- & Rule-8-Lint-Sperre** | Blockiert `InfiniteLoopOracle`-Artefakte in Init-Helpern (`wit_table::new`, `pc <= 2`) sowie statische `0x2::balance::join` / `coin::join`-Lints ohne Netto-Extraktion | Blockiert vor Validierungs-Queue |
| **Regel 3 (`Gate C`) — Tri-State Non-Vacuity (`ConfirmedNonVacuous`)** | `requires`-Bedingung muss erfüllbar sein (`CONFIRMED_NON_VACUOUS`); sowohl `VACUOUS` als auch `UNCHECKED` blockieren jede `E2`/`E3`-Freigabe ausnahmslos | `VACUOUS` $\to$ `FALSIFIED`; `UNCHECKED` $\to$ `UNPROVEN` (`0` falsche Penalty!) |
| **Regel 4–6 (`Gate D`) — Erreichbarkeit, AdminCap & Patched-Control** | `entry_abort_rate < 50 %`, kein privilegierter `AdminCap`/`TreasuryCap`-Only-Pfad, gekoppelte Patched-Negative-Control bestanden (`patched_gt_false_positives == 0` **nach gemessenem Lauf**) | Privilegierte/unerreichbare Pfade ausgesondert |
| **Strikte Trennung `E2` vs. `E3` (`$100`-Grenze)** | Technisch bewiesene Schwachstellen mit `<= $100` Extraktion (z. B. DoS, Freeze, Auth-Bypass) heißen **`TECHNICAL_WITNESS_SUB_THRESHOLD` (`E2`)** und wandern **niemals** als False Positive in `S7NegativeCache`! Erst `> $100` Netto-Drain auf ungepatchtem Mainnet-Checkpoint + `@verifier` ergibt **`VERIFIED_BOUNTY_E3`**. | Wahrung technischer `E2`-Wahrheit ohne Bounty-Inflation |

---

### § 36.3 Verifizierter Ist-Stand aller Forensischen P0-Punkte (`Erweiterung J` & `OpenClaw 3fb6098d`) auf unserem aktuellen `HEAD`

| P0-Prüfpunkt (`Erweiterung J §22.1` + `OpenClaw 3fb6098d`) | Geprüfte Datei & Stelle | Verifizierter Status im Code |
| :--- | :--- | :--- |
| **1. Tautologie `verification_passed \|\| !verification_passed` entfernt** | [`rust_controller/src/main.rs`](rust_controller/src/main.rs) & [`result_schema.rs:L50`](rust_controller/src/result_schema.rs#L50-L60) | **GESCHLOSSEN** (`0` Tautologie-Vorkommen; echtes tri-wertiges `NonVacuityStatus::{ConfirmedNonVacuous, Vacuous, Unchecked}` mit Default `Unchecked`). |
| **2. Rekursiver `TypeTag`-BCS-Encoder fail-closed** | [`rust_controller/src/parallax_fork.rs`](rust_controller/src/parallax_fork.rs) | **GESCHLOSSEN** (ungültige `TypeTag`s brechen die PTB-Konstruktion mit `Err(...)` ab, kein stilles Weglassen von Typargumenten). |
| **3. Logischer `canonical_finding_key` $\neq$ Physischer Byte-Digest** | [`rust_controller/src/result_schema.rs:L115-118, L603-633`](rust_controller/src/result_schema.rs#L603-L633) | **GESCHLOSSEN** (`canonical_finding_key` für logische RFC-8785-Identität + separates `bind_artifact_bytes_sha256` / `verify_artifact_bytes_sha256` über die realen Artefaktbytes, mit Negativtest bei 1-Byte-Mutation). |
| **4. Kryptografischer Receipt-Check & Tri-State Non-Vacuity in Python** | [`cartography_and_4maps.py:L87`](src/sui_audit_workflow/cartography_and_4maps.py#L87) & [`anti_fp_gate.py:L195-240`](src/sui_audit_workflow/anti_fp_gate.py#L195-L240) | **GESCHLOSSEN** (`verify_parallax_replay_receipt` prüft Digest/Checkpoint/Patched-Control; `UNCHECKED` blockiert `E2`/`E3` in `L234–239` ausnahmslos). |
| **5. `ingest_verified_finding_and_recompute_priors` ohne leere `([], [])`-Listen** | [`edge_memory/sync_unified_multi_graph.py:L6090-6122`](edge_memory/sync_unified_multi_graph.py#L6090-L6122) | **GESCHLOSSEN** (lädt persistierten `dual_graph_state.json` bzw. rehydriert kanonische `174` Nodes / `99` Edges mit explizitem `graph_load_state`, niemals leere Null-Listen). |
| **6. Systematischer `5-Prüfer`-Selbsttest (`§24.2`)** | [`tests/test_pkg40_five_checkers_self_audit.py`](tests/test_pkg40_five_checkers_self_audit.py) | **VERANKERT IN CI** (prüft Result-Handling, Positiv/Negativ-Mutationspaare, `U256`-Grenzwerte `0..2^256-1`, fail-closed Listen-Parsing und `Producer -> Close -> Cold-Reader`). |

---

### § 36.4 Architekturzeichnung: Level-3 Validierungs- & Anti-False-Positive-Trichter (`TGMS` $\to$ `Φ_filter` $\to$ `TOKI` $\to$ `t+1`)

```mermaid
flowchart TD
    Raw["Kandidat aus Movy / Sui-Prover / Z3+cvc5 / Skry (Immer erst E1!)"]
    TGMS["TGMS Vertrauensgrenze — Byte-Digest verify_artifact_bytes_sha256 + Quell-/Checkpoint-Bindung"]
    GA["Gate A — Reales Zielpaket, 0xA11CEB0B .mv, kein *_for_testing / Stdlib-Mock"]
    GB["Gate B — >= 2 Disjunkte Verifier-Familien + formula_sha256 + Bayes >= 0.9346"]
    GC["Gate C — NonVacuity == ConfirmedNonVacuous + Rule-8 Filter + Inline :9005 Patched-Control <= $0"]
    GD["Gate D — Kein AdminCap-Only + 149B Pyth Netto-Extraktionsprüfung"]

    E2["E2: TECHNICAL_WITNESS_SUB_THRESHOLD (<= $100, KEIN False-Positive!)"]
    E3["E3: VERIFIED_BOUNTY_E3 (> $100 auf ungepatchtem Mainnet-CP + @verifier)"]
    UNP["UNPROVEN / Timeout / Unchecked -> 0.0 Reward, 0 Pulls, 0 Penalty"]
    FAL["FALSIFIED (Patched-Control reproduziert / Vacuous) -> TOKI t_te + Sophia Negativcache + Cognee [-0.40,-0.15]"]

    Raw --> TGMS --> GA --> GB --> GC --> GD
    GA -.->|"Infra/Timeout/Unchecked"| UNP
    GB -.->|"Einzeltool / Echo"| UNP
    GC -.->|"Vacuous / Reproduziert auf Patch"| FAL
    GD -->|"Technisch bewiesen, <= $100"| E2
    GD -->|"> $100 Mainnet-CP Replay"| E3
```

---

## Kapitel 37: Sauberer Git- & KI-Index (`15` Kernordner), Archiv-Ordnung, Feste 6-Zonen-Worktrees, Vollständige Dependencies, 6-Stufen GitHub/GitLab/SonarQube-Testmatrix, 7-Gruppen-VM-Manifest & Kanonische Aufnahme aller `STAGE-1..16` (`PKG-01..71`) (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md`](docs/plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md)  
> **Abgeglichene Quellen & Konfigurationen:** [`config/environments.json`](config/environments.json) &bull; [`config/index_allowlist.json`](config/index_allowlist.json) &bull; [`docs/indexing/AI_INDEX_ALLOWLIST.md`](docs/indexing/AI_INDEX_ALLOWLIST.md) &bull; [`pyproject.toml`](pyproject.toml) &bull; [`.gitlab-ci.yml`](.gitlab-ci.yml) &bull; [`.github/workflows/ci.yml`](.github/workflows/ci.yml) &bull; [`sonar-project.properties`](sonar-project.properties) &bull; OpenClaw `model-router` (`runId=ab18301e`)

### § 37.1 Saubere Projektstruktur, Archivierung ungenutzter Altbestände & Scharfe KI-/Git-Index-Freigabeliste (`config/index_allowlist.json`)

Damit Editoren, KI-Agenten, GitHub/GitLab und Entwickler sofort einen klaren, unvermüllten Projektbaum sehen — **ohne jemals eine geschützte Datenbank oder Referenzdatei auf der Festplatte zu löschen (`F-28`)** — gelten drei präzise Regeln:

1. **Verlustfreie Archivierung echter Alt-/Dump-Dateien ohne Code-Leser (`archive/legacy_pre_pkg70/` + SHA-256-Manifest):**
   - Vor jeder Verschiebung wird per Referenz-Scan geprüft, ob Tests oder Module einen Pfad lesen:
     - **Nach `archive/legacy_pre_pkg70/` verschoben (`0` Code-Leser):** `docs/FULL_CHAT_AND_BRAIN_BACKUP/` (`212` alte Chat-Dumps), `.github/schemas/chat.json` (`6,6 MB` Chat-Dump), lose Root-Skripte/-Notizen (`fix_gemini_enterprise_and_adc.ps1`, `um Cross-Package erweitern.ini`), Root-`skills/` (`1` Altdatei).
     - **Am Ort erhalten, aber aus dem KI-Index ausgeschlossen (da aktive Fallback-Leser in Python-Tests existieren!):** `data/cloud_results_backup/` (`10` Test-/Fallback-Referenzen), `ARCHITWEKTURIDEEN/` (`4` Referenzen), `ArCHitektur DIAGrAMME/` (`2` Referenzen), `scripts/_archive_202611/` & `cloud_platform/_archive_202611/`.
2. **Sichere Entflechtung der `> 100 MB`-Blobs aus den unveröffentlichten lokalen Commits `52813a8c..HEAD` (`GH001`-Schutz vor Push):**
   - Zuerst wird ein lokaler Sicherheits-Anker `backup/pre-pkg70-untangle-<sha>` gesetzt.
   - Anschließend werden aus der unveröffentlichten Range `52813a8c..HEAD` ausschließlich die versehentlich in `1e13e487` eingecheckten Laufzeit-/Backup-Blobs (`artifacts/ref-run-2026-11-18/*` inkl. `257 MB` `kuzu_db` & `124 MB` `sync_delta_log.jsonl`, `61,6 MB` `.bundle`, `docs/memory/members/openclaw.json`, `*.legacy_*`) aus den Commit-Trees herausgelöst — **alle Dateien auf der Festplatte bleiben zu `100 %` unangetastet (`F-28`)**, und `gitops_guard.py check-push-safety --range 52813a8c..HEAD` liefert `ok: true` (`0` Blobs `> 50 MB`).
3. **Vervollständigte KI-Index-Freigabeliste ([`config/index_allowlist.json`](config/index_allowlist.json) $\to$ `.aiexclude`, `.geminiignore`, `.cursorignore`):**
   - **`include_dirs` (`15` produktive Kernordner):** `adapters`, `agents`, `config`, `crates`, `crates_movy_adapted`, `data/knowledge`, `data/knowledge_stores`, `docs`, `edge_memory`, `external_frameworks`, `research`, `rust_controller`, `schemas`, `scripts`, `src` (+ Root-Dateien).
   - **`exclude_dirs` (gezielte Unterordner-Sperren innerhalb freigegebener Wurzeln):** `data/knowledge/kuzu_store`, `docs/history`, `docs/plans/antigravity-20261124`, `docs/recovery-evidence`, `external_frameworks/belobog`, `external_frameworks/deepbookv3`, `external_frameworks/sui-lending-protocol`, `scripts/_archive_202611`.

---

### § 37.2 Strikte 6-Zonen-Trennung & Fest Aufgebaute Git-Worktrees (`Entwicklung != Debug != Gate/CI != Staging != Produktion`)

| Zone | Fester Pfad / Knoten | Rolle & Erlaubte Aktionen | Harte Schutzgrenze (`Fail-Closed`) |
| :--- | :--- | :--- | :--- |
| **1. `DEVELOPMENT`** | `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration`) | Einziger aktiver Implementierungs-Worktree (`1` Writer pro Claim + sofortiger `T0/T1`-Test nach jeder Änderung). | Keine `.db`/`.sqlite3*`/`.arrow`/`.bundle` im Git-Index; kein direktes `scp` auf Produktiv-VMs. |
| **2. `DEBUG`** | `scratch/` außerhalb des Repos bzw. `SHADOW_ISOLATED=1` / `?mode=ro` | Isolierte Fehlersuche, Seed-Reproduktion, Trockenläufe. | **0** Schreibzugriffe auf `docs/coordination.json`, `docs/progress.json` oder Produktiv-DBs. |
| **3. `GATE_AND_CI`** | `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (sauberer Git-Worktree) | Deterministischer Abnahme-Worktree auf exakt demselben geprüften Commit vor jedem Cloud-Rollout (`0` Dirty-Files). | Übernahme nur per Fast-Forward/Checkout nach `check-push-safety` + grünen CI-/SonarQube-Gates. |
| **4. `STAGING_AZURE`** | `40.90.237.97:/mnt/shadow-stage/Shadow1` | Vorab-Kompilierung (`cargo build --release --locked`, `move.so`), `7`-Gruppen `verify-sync` & `T1/T2`-Canary-Test. | Kein Umschalten von `/opt/shadow/current` ohne bestandenen Staging-Readback & Binary-Backup. |
| **5. `PRODUCTION`** | **Azure:** `/opt/shadow/current` + `/srv/shadow/prod`<br/>**GCP:** `shadow-control:Shadow1_release`<br/>**Jetson:** `192.168.178.36:/home/or/shadow1`<br/>**LAN-PC:** `192.168.178.41:7687` | Produktiver `24/7`-Verifikationsbetrieb mit atomarem Symlink-Cutover & `/proc/<pid>/exe`-SHA-256-Readback. | **0** Live-Edits im Produktivbaum; **0** DB-Resets (`F-28`); **0** Mainnet-Transaktionen. |
| **6. `PROTECTED_REFERENCE`** | `C:/Users/User/Desktop/Shadow1-main` (`main` @ `0ab16baa`) + `/srv/shadow/ref` | Unveränderliche Referenzbasis, `.mv`-Korpora & Mainnet-Checkpoints. | Keine Mutation ohne explizite Owner-Release-Freigabe. |

---

### § 37.3 Vollständige Dependencies (`pyproject.toml`), 6-Stufen GitHub/GitLab/SonarQube-Testmatrix & 7-Gruppen-VM-Manifest

1. **Vervollständigte Python-Dependencies in [`pyproject.toml`](pyproject.toml):**
   - `[graph]` & `[test]` deklarieren jetzt explizit `scipy>=1.13,<2` (für Sparse-CSR/BiCGSTAB & Hager-Higham Konditionsschätzer), `duckdb>=1.1,<2`, `polars>=1.0,<2` und `pytest-cov>=5,<8` zusätzlich zu `kuzu`, `pyarrow`, `neo4j`, `z3-solver`, `numpy` und `pandas`.
2. **Mehrstufige Pflicht-Testmatrix über GitHub Actions, GitLab 5-Stage CI & SonarQube (`Nach jeder Implementierung sofort prüfen!`):**
   - **Stufe 0 — Repo-, Allowlist- & Push-Safety-Gate:** `gitops_guard.py check-protection` (`28` Crates + `pub mod monitor;`), `check-doc-integrity`, `check-push-safety` (`0` Blobs `> 50 MB`) & `render_ai_ignores.py --check` (`tests/test_index_allowlist.py`).
   - **Stufe 1 — Python Kognition, 8-Solver-Leontief & Anti-FP Unit-Suite (`+ coverage.xml`):** Prüft `Guard 1..5`, `compute_ordered_8subset_ptb_synergy`, `AntiFpGate` (Negativkontrollen für `UNCHECKED`/`VACUOUS`/Echo-Solver), `FixedShareDiscountedHedgeCalibrator` (`589fffe`) und den `5-Prüfer`-Selbsttest (`test_pkg40_five_checkers_self_audit.py`).
   - **Stufe 2 — Graph-Readback & Binärbus-Parität:** Prüft `SHADOW_SBF_V1` (`68B+41B`), `ARROW1` File v2 vs. IPC Stream, `ingest_verified_finding_and_recompute_priors` (echter Graph-Reload statt `[], []`) und SQLite `STRICT` WAL (`?mode=ro` Exporter).
   - **Stufe 3 — Rust-Workspace, Alle `28` Lokalen Crates & Controller (`cargo test --locked`):** Baut und testet Workspace, `crates_movy_adapted`, `rust_controller --lib` inkl. `evidence_store_wiring_tests` (`AZURE_CHECKPOINT_REF_ROOT` & `verify_artifact_bytes_sha256`) und `pkg69_all_28_crates_and_sbf_arrow_kernels`.
   - **Stufe 4 — Inter-Framework-Handoff & PTB-BCS-Vertrag:** Prüft `149B` Pyth BCS, `SplitCoins`/`coin::zero`-PTB-Konstruktion, `--extra-sources`-Übergabe und `Z3SeedFeedbackTransmuter`.
   - **Stufe 5 — Vollständige SonarQube-Integration (`SHADOWBASAR_Shadow1` in GitLab/GitHub & Pre-Staging):** Liest `coverage.xml` ein, prüft alle Rust-/Python-/IaC-Quellen aus [`sonar-project.properties`](sonar-project.properties) gegen `ERR-SONAR-01..06` (`S5131`, `S5443`, `S8707`, `S2068`, `S1244`, `S8786`, `rust:S7493`) + SCA-Abhängigkeitsrisiken und erzwingt **`sonar quality-gate status -p SHADOWBASAR_Shadow1` == `[✓ Passed]`** vor jedem Staging-Bundle.
3. **7-Gruppen-VM-Upload-Manifest (`sync-manifest -> verify-sync` vor jedem Service-Start):**
   - Verifiziert per SHA-256 die gleichzeitige Präsenz aller **7 Gruppen** auf `/mnt/shadow-stage`: (1) `rust_controller` + `28` Crates, (2) alle `41` Atlas-/Leontief-Dateien, (3) `edge_memory/*`, (4) alle `11` aktiven Framework-Binaries + `move.so`, (5) `5` `knowledge_stores` + Kataloge, (6) Orchestrator/Monitoring (`:9101`), (7) `schemas/*` & `config/environments.json`.

---

### § 37.4 Vollständige Kanonische Konsolidierung aller Stufen (`PKG-01..28C` $\to$ `PKG-29..43` $\to$ `STAGE-1..16` / `PKG-44..71`) in den `CAP`-Kapiteln

Die Inhalte aller bisherigen Einzeldateien in `docs/plans/stages/STAGE-1..16` sind hiermit vollständig in die kanonischen Fachkapitel [`CAP32`–`CAP37`](docs/plans/sections/README.md) überführt (`docs/plans/stages/` bleibt als historische Nachweisreferenz erhalten):

| Kanonische Stufe / Serie | Pakete (`PKG-*`) | Überführt in `CAP`-Kapitel | Kernergebnis & Aktueller Verifikationsstatus |
| :--- | :--- | :---: | :--- |
| **Basis-Epochen I & II** | `PKG-01..28C` & `PKG-29..43` | `Kap. 1–31` & `CAP33–36` | `28` lokale Crates (`F-27`), Zero-Belobog `Movy v0.0.4` (`31` Patches), Kùzu L2 `W1..W10`, PARALLAX `:9002/:9005`, `5-Prüfer`-Selbsttest (`PKG-40`) — **VERIFIZIERT** |
| **Stufen 1–2** | `PKG-53`, `PKG-48` | `CAP32`, `CAP37` | `6` zentrale Schemata in `schemas/`, `config/environments.json`, SHM-Fix (`ERR-BUS-03`), Read-Only Exporter & echte 5-Stage GitLab Rust-CI — **ABGESCHLOSSEN** |
| **Stufen 3–4 & 8** | `PKG-49`, `PKG-45A/B`, `PKG-54` | `CAP32`, `CAP33` | `17/17` Sui-Protokolle (`.mv` + `Revela` V1$\to$V2), `12/12` `149B` Pyth-Feeds, `--offline --lint`, Trennung `ARROW1` File v2 vs. Stream (`ERR-BUS-01`) & `Skry`/`Knowdit`-Gate — **ABGESCHLOSSEN** |
| **Stufen 5, 9 & 10** | `PKG-46`, `PKG-52`, `PKG-55`, `PKG-56A/B` | `CAP32`, `CAP34`, `CAP35` | Funktionsgranulares Solver-System + Sheaf/Hebbian + `8`-Teilmengen-Synergie, `373.248`-Generator, LAN-PC Neo4j & Jetson CUDA `13.2` (`9,29 ms`) — **ABGESCHLOSSEN** |
| **Stufen 6, 7 & 11–15** | `PKG-47`, `PKG-51`, `PKG-44`, `PKG-57..67` | `CAP33`, `CAP35`, `CAP36`, `CAP37` | `--extra-sources`, `AdaptiveInvariantMutation` $\to$ SMT, Inline `:9005` Queue-Drain, `SplitCoins`-PTBs, `[GraphActionLoop]`, SonarQube PR `#2/#3` `Passed` — **ABGESCHLOSSEN** |
| **Stufe 16 (Aktiv)** | `PKG-68..71` | `CAP32–CAP37` | `PKG-68/69` live auf Azure (`0,09 ms` `.sbf`, `4,39 ms` SQLite-WAL); **`PKG-70/71`:** Gate-A-Checkpoint-Fix, Byte-Digest-Prüfer, `15`-Ordner Clean-Index, `>100 MB` Git-Entflechtung, Fast-Forward `GATE_AND_CI` & Azure Staging (`move.so` + Release-Build) |

---

### § 37.5 Architekturzeichnung: Vom Entflochtenen Clean-Repo über das 6-Stufen-CI/SonarQube-Gate bis zum Dual-VM-Staging

```mermaid
flowchart LR
    Clean["1. Shadow1 DEVELOPMENT — 15-Ordner Allowlist + >100MB Blob-Entflechtung (0 Disk-Verlust, F-28)"]
    GateWT["2. Shadow1-PKG28C-Uebergabe — Fester Clean-Gate-Worktree (check-push-safety OK)"]
    CI6["3. 6-Stufen CI & SonarQube — GitHub + GitLab 5-Stage + Sonar SHADOWBASAR_Shadow1 + CodeRabbit"]
    StageAZ["4. STAGING_AZURE (/mnt/shadow-stage) — 7-Gruppen verify-sync + move.so + Release-Build"]
    Prod["5. PRODUCTION (Azure /opt/shadow/current + GCP + Jetson CUDA + PC Neo4j)"]

    Clean -->|"gitops_guard + pytest + cargo test"| GateWT
    GateWT -->|"Sauberer Push ohne GH001-Blobs"| CI6
    CI6 -->|"git bundle + SHA-256 sync-manifest"| StageAZ
    StageAZ -->|"Backup + ln -sfn + /proc/pid/exe Readback"| Prod
```


---

<a id="chapter-38-multinode-gcp12-step2c-wal-adaptive-loop-20261206"></a>
## Kapitel 38: 4-Knoten-Hochleistungsverbund (`12-vCPU / 112-GiB` GCP Spot + `64-GiB` Azure + Jetson CUDA `13.2` + PC Heavy Prover), `Step 2/2C` Hydrierte Multi-Worker-Ausführung, `< 50 ms` SQLite/DuckPGQ-WAL, `20`-Artefakt-Graph-Konsolidierung & Adaptiver `30`-Defektklassen-Leontief/UCB-Loop (`PKG-74..79`, `v16.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md`](docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md)  
> **Abgeglichene Quellen & Live-Sensoren:** [`docs/plans/stages/STAGE-17.md`](docs/plans/stages/STAGE-17.md) &bull; [`config/environments.json`](config/environments.json) &bull; [`scripts/ops/shadow_overwatch_status.py`](scripts/ops/shadow_overwatch_status.py) &bull; [`scripts/cloud_migration/migrate_to_ersin_gcp.py`](scripts/cloud_migration/migrate_to_ersin_gcp.py) &bull; [`edge_memory/sync_unified_multi_graph.py`](edge_memory/sync_unified_multi_graph.py) &bull; [`scripts/ops/run_jetson_29k_cpg_warp_leontief.py`](scripts/ops/run_jetson_29k_cpg_warp_leontief.py)

### § 38.1 Verifizierter 4-Knoten-Hardwareverbund (`GCP 12-vCPU / 112-GiB Spot` + `Azure 64-GiB` + `Jetson Orin GPU` + `Ubuntu PC Prover`)

1. **`shadow-spot-control` (GCP `europe-west3-a`, Projekt `project-6edb9a2f-24f9-4dec-a8c`, Konto `Ersin.basar@web.de`, Billing `01CC6C-ADC4A8-15BAA5` OPEN):**
   - Live provisioniert & per IAP-SSH gegengeprüft (`id: 5391110933730348259`): **`n2-custom-12-114688-ext` (`12 vCPU`, `112 GiB = 120,26 GB` RAM, `108 GiB` frei)**, `provisioningModel=SPOT`, `instanceTerminationAction=STOP`, `50 GB pd-ssd` Boot + `200 GB pd-ssd` `shadow-spot-data`, **`/dev/shm = 32 GiB` tmpfs** für `Step 2/2C` (`hydrated_master_snapshot` + bis zu `10` hydrierte `movy`-Worker + `4`-parallelen `real_dual_solver_smt_racer.py`).
2. **Azure `40.90.237.97` (`Standard_E8ds_v4`, `8 vCPU`, `64 GiB` RAM, `57 GiB` frei):**
   - Zwei getrennte Mainnet-`sui-fork-real`-Instanzen (`1.81.0`, Checkpoint `337017592`, Chain-ID `35834a8a`) auf **`:9002`** & **`:9005`**, `6/6` fokussierte Movy-Worker (`--include-packages` Zielprotokoll, `--exclude-packages 0x1,0x2,0x3`, `--exclude-modules 0x2::object_bag,0x2::kiosk` + `fuzz.rs` Cache-Filterung), `Gate-A validated=3`, `:9101` `17/17` Protokoll-Metriken.
3. **Jetson Orin (`or@192.168.178.36`, Ampere `sm_87`, `CUDA 13.2`):**
   - Führt alle 5 Minuten via `shadow-jetson-leontief.timer` den vollen **`8`-Operator-Proaktiv-Leontief-Kern** auf `29.196` realen CPG-Knoten / `112.182` Kanten in **`1.575,84 ms`** aus (**`MRR = 0,9870`** vs. `0,9125` Leontief-Only / `0,8462` Uniform / `0,7857` Degree; `100 %` Utility-Noise-Unterdrückung über `1.263` Knoten).
4. **Ubuntu PC (`ff@192.168.178.41`, `16 GB` RAM):**
   - Primärrolle als **Heavy Formal Prover & Witness Worker** (`sui-prover` + Boogie, `Z3/cvc5` `QF_BV256` Batches, Bau gepatchter Negativkontroll-Pakete für `Gate C`), während `Neo4j 5.26` (`:7474/:7687`) optionales visuelles LAN-Analyse-UI bleibt.

```mermaid
flowchart LR
    GCP["GCP shadow-spot-control (12 vCPU, 112 GiB RAM, 32G /dev/shm) — Step 2/2C: 10 Movy + 4x SMT + Skry/Prover"]
    AZ["Azure 40.90.237.97 (8 vCPU, 64 GiB RAM) — Dual Mainnet sui-fork-real :9002/:9005 CP 337017592 + Controller + 6 Movy"]
    JET["Jetson Orin (192.168.178.36, CUDA 13.2) — 8-Op Leontief/Sheaf/Synergie auf 29.196 CPG-Knoten (1,58s)"]
    PC["Ubuntu PC (192.168.178.41) — Heavy Prover/Boogie/Witness Worker (+ opt. Neo4j 5.26 UI)"]
    LAP["Windows Laptop DEVELOPMENT/GATE — Overwatch Sensor + OpenClaw :18790 + Git/CI/Sonar Gate"]

    JET -->|"8-Op Priors (MRR=0,987)"| LAP --> AZ
    AZ -->|"29.196-Row CPG Arrow"| LAP --> JET
    GCP <-->|"Bundle / Witness / Corpus Sync"| LAP <--> AZ
    PC <-->|"Prover & Patched-Control Jobs"| LAP
```

### § 38.2 `Step 2/2C` Ausführungs-Garantien, `< 50 ms` WAL-Fastpath (`8.154 ms -> 2,07 ms`) & Adaptiver `30`-Klassen-Loop

- **`Step 2/2C` vollständig erhalten & in Verifier-Projektionen verdrahtet:** `/dev/shm/shadow/hydrated_master_snapshot/{env.bin,fuzz_meta.json}` (`w9_clmm_hydrated`, `w10_orderbook_hydrated`), `4`-Worker `real_dual_solver_smt_racer.py`, `skry` mit `SKRY_NO_LLM=1` + `/dev/shm/skry_llm_cache` + `F-53`, `sui-prover` Same-FS-`TMPDIR` (`0` `EXDEV`) + Companion-`*_specs`, `Movy` `exit=101`-Normalisierung (`E1_TRACE_ONLY` vs. Setup-Panic `reward=0.0`).
- **`8,15 s` SQLite/DuckPGQ-WAL-Bremse eliminiert (`PKG-79`):** Durch `pgq_topology_sha256` + `pgq_sync_meta` (`?mode=ro`), Einzeltransaktions-`executemany` (statt `1.150` Einzel-Autocommits) und `busy_timeout=5000` *vor* `journal_mode=WAL` + `synchronous=NORMAL` + `temp_store=MEMORY` sinkt `sync_duckdb_pgq_store` von **`8.154,00 ms` auf `33,30 ms` kalt / `7,52 ms` Cross-Process-RO / `2,07 ms` warm (`3.939×` schneller)**.
- **Adaptiver `30`-Defektklassen- (`A1..F5`) $\times$ `DOM-001..101` $\times$ `Sophia`/`Cognee`/`Kùzu` Closed-Loop:** `_collect_adaptive_30class_protocol_coupling` moduliert in jedem Zyklus real `(d_t, c_t)` der `8` Leontief-Operatoren anhand bestätigter/widerlegter Episoden (`0` uniforme Mock-Gewichte); **Leontief läuft zwingend MIT UCB1 (`<= 0.20/(1+visits)`), Pflicht-Gates (`Gate A–D`, `sui move build --lint`) laufen bedingungslos**.
- **20-Artefakt-Graph-Ordnung (`F-28` ohne Löschung):** `8` aktive `Tier-A/B` Entscheidungs-Stores (`kuzu_cpg.db`, `kuzu_l2_w1_w10.arrow`, `kuzu_cpg_projection.arrow`, `leontief_atlas_priors.{sbf,arrow}`, `shadow_pgq_csr.sqlite3`, `dual_graph_state.json`+`4096-Bit HDC`, `Sophia III` Negativcache, `Cognee ECL`+`5` Knowledge-Stores) sind scharf getrennt von entkoppelten Offline-/Parity-Stores (`PUMA` `.metta` offline, `Graphnosis` Tag-Only, `LadybugDB`/`HelixDB SQLite`/`dual_graph_projection_stream.arrow` deaktiviert via `enable_parity_stores=False`, `suiAuditLocal` MCP Read-Only-gegatet).
- **OpenClaw (`:18790`) & Evidenz-Disziplin:** Transparente defensive Prüfung über `openclaw_gateway_stdio` (`shadow-foundry/model-router` & `gpt-6.2-astra` live bestätigt; `0` Guardrail-Umgehung, `0` Mainnet-Tx). Aktueller ehrlicher Abnahmestand: **`E2 = 0`, `E3 = 0`, `core_loop_accepted = true`, `full_loop_accepted = false`**.

> **PKG-78C Live-Rollout + Read-only Atlas-Abgleich Azure (`2026-12-06`):** sui-fork 1.85.2 auf `:9002`/`:9005`, beide Forks und Movy auf Checkpoint `341905794`, Movy `98aff07d`, vereinheitlichte Orchestrator-Drop-ins, 6/6 Worker. Details, Rollback, `bcs_len=0`-Diagnose und aktuelle Leontief/UCB/Kùzu-Messwerte siehe [CAP38 §§ 38.5–38.6](docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md). `E2 = 0`, `E3 = 0`.
> **Lokale Leontief/UCB-Korrekturen:** einmalige Pull-Abschwächung, Armsteuerung nur aus validem Snapshot und Fail-closed-Arrow/JSON-Pflichtgrößen; 73 Rust-Tests bestanden. Belege in [CAP38 §§ 38.7–38.8](docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md). Noch kein Controller-Rollout und kein neuer E2/E3-Nachweis.

### § 38.3 Vollständige Forensik aller Frameworks (`external_frameworks/*` vs. Upstream/Azure), Compiler-Warnungen & `PKG-80` Copilot/Codex-Integration (`d5d4f426`)

- **`external_frameworks/movy` vs. Upstream `BitsLabSec/movy` (`5f95c15`, v0.0.4):** **`0` fehlende Upstream-Dateien**, alle `10/10` Crates, `10/10` CLI-Subcommands, `7/7` dynamische Sui-Oracles (`BoolJudgement`, `InfiniteLoop`, `PrecisionLoss`, `Proceeds`, `Overflow`, `TypeConversion`, `TypedBug`) und `8/8` statische Detektoren aktiv + `44` gezielte SHADOW-Erweiterungen (`+8.574 / -990` Zeilen). `0` Compiler-Warnungen in `rust_controller` & den `27` SHADOW-Crates; `40/42` Movy-Warnungen sind Upstream-Altlasten (`move-disassembler`/`axum`/`jsonrpsee` unbenutzte Manifest-Deps, `Checkpoint.sequence_number` im GraphQL-Wrapper wegen autoritativem BCS-Decode ungelesen, `input_display` Feature-Flag in `movy-fuzz/Cargo.toml` nicht deklariert).
- **Ehrliche Einordnung der übrigen Frameworks (`#159`):** `sui-prover 1.5.3` + `boogie` + `z3` + `cvc5` und `revela 1.0.1-alpha` sind **100 % echte Upstream-ELFs (`0` Kürzungen)**; `skry` (`nowarp/skry`) führt unter `SKRY_NO_LLM=1` `37/45` deterministische Hy-Regeln aus (`8/45` LLM-Regeln unterdrückt); `external_frameworks/knowdit` ist `Idealist17/Sui_Move_to_Knowledge_Graph` (detektor-bereinigter `MoveScanner`-Graph-Fork) + Python-Bridge; `/usr/local/bin/move-scanner` ist ein lokales `12`-Regex-Python-Skript (kein Upstream-ELF, strikt `E1`-gedeckelt); `cvlm` hat `34` `.move`-Summaries ohne Certora-Binary (`exit=127`); `ityfuzz` & `rex` fehlen (`0` Binary). **Wichtig für Cetus:** `cetus-clmm-interface` / `move_targets/cetus_clmm/sources/pool.move` besteht zu `80/84` aus `abort 0`-Interface-Stubs — echte Cetus-Analyse muss zwingend auf `bytecode_modules/*.mv` (`19.381 B`) + `revela -b` und On-Chain-State laufen!
- **`PKG-80` Schließung der VS-Code-Copilot- & Codex-Übergabe (`cd0e5e5d` + `d5d4f426`):** Copilot-Rollout von `sui-fork 1.85.2` (`79ee8aaf...`) + `movy` (`98aff07d...`) auf Checkpoint `341905794` sowie UCB-Pull-Decay- & Fail-Closed-Fixes (`cd0e5e5d`, `73/73` Rust-Tests) vollständig integriert; ergänzt um `parallax_fork.rs` `Object`-Array-Tupel-Parser (`[{"Struct":...},{"SharedObject":...}]`) + sanitisierte `bcs_len=0`-Diagnose, `LIVE_FORK_FALLBACK_CHECKPOINT = 341_905_794`, `kuzu_cpg_engine.py` Relativpfad-Auflösung (`17/17` `test_canonical_structures` grün) und unabhängige Bestätigung von `C-20261206-SENSOR-REFERENCE-01/02` (`0` Abweichungen). Details: [`CAP38 §§38.5–38.9`](docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md).

<a id="abnahme-wissensbestand-20261206"></a>
### Ergänzung vom 6. Dezember 2026 · Herkunft der Wissensdaten und Identität der VM

**Geprüfter Stand.** Desktop-Commit `9df0fb54`. Auf Azure zeigte `/opt/shadow/current` bei der Prüfung auf `/mnt/shadow-stage/Shadow1_e75bc594`. Der Domänenkatalog, die kanonische Defekttaxonomie und die fünf versionierten `STORE_MANIFEST.json` unter `data/knowledge_stores/` waren in diesem Release bytegleich mit den sieben Git-Blobs des Desktop-Commits. Sechs Windows-Arbeitskopien unterschieden sich nur durch die Zeilenenden. Alle sieben geparsten JSON-Dokumente stimmten überein. Die Git-Blobs waren auch bei `326bb815` identisch.

**GCP-Zuordnung.** Die Compute API bestätigte `shadow-spot-control`, Projekt `project-6edb9a2f-24f9-4dec-a8c`, Zone `europe-west3-a`, Instanz-ID `5391110933730348259`, Status `RUNNING`. Der ältere Eintrag `shadow-511912/shadow-control` beschreibt ein anderes Ziel. Für einen Releasevergleich sind Projekt, Zone und Instanz-ID festzuhalten. [Vier-Knoten-Handoff](docs/00-EDITOR-HANDOFF.md) · [CAP38](docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md)

**Abnahme und offene Nachweise.** Pro Knoten sind der aufgelöste Releasepfad und die Git-Blob- oder SHA-256-Summen zu erfassen. Der Vergleich der Manifeste deckt deren referenzierte Nutzdaten noch nicht ab. Für die Abnahme des Datenbestands sind diese Dateien separat gegen vorhandene Sollprüfsummen zu prüfen. Für die Abnahme der Nutzung ist ein datierter Lesebeleg des jeweiligen Dienstes mit Datenrevision und Ergebnisreferenz erforderlich. Ein fehlender Lesebeleg bleibt offen. Der VM-Status belegt den Betriebszustand der Instanz. Ein GCP-Gastvergleich und eine Abnahme des Gesamtbetriebs sind separate Prüfschritte.


---

<a id="kapitel-39-pkg84-89-4node-receipts-20261207"></a>
## Kapitel 39 (`PKG-84..89` / `2026-12-07`): Boot-resistentes GCP-SHM, Jetson-`cp=341905794`-Quittungskette, Atlas-Versionsintervall, Movy-Differenzierung & Fail-Closed `E1->E2`-Gate (`13d6ef3c`)

- **Modulare Voll-Spezifikation & Stufen-Checkliste:** Siehe [`docs/plans/sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md`](docs/plans/sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md) und [`docs/plans/stages/STAGE-18-PKG-84-89-4node-fullpower-e1e2-and-jetson-receipts.md`](docs/plans/stages/STAGE-18-PKG-84-89-4node-fullpower-e1e2-and-jetson-receipts.md).
- **Verifizierter Deploy- & Prüfnachweis (`13d6ef3cdbfdb28cb0323d23ca6c66e5617ef874`):** Beleg [`artifacts/pkg84_89_receipts/pkg89_independent_verification.json`](artifacts/pkg84_89_receipts/pkg89_independent_verification.json) (`68/68` Rust-Regressionen + `62/62` Python-Regressionen + `24/24` `STORE_MANIFEST.json` SHA-256 auf Azure & GCP + live `[JetsonLeontiefReceipt]` `missions_rescored=796` & `[JetsonReceiptConsumed]` auf beiden VMs + `:9101` `checkpoint="341905794"`). **`E2 = 0`, `E3 = 0`, `core_loop_accepted = true`, `full_loop_accepted = false`**, nächste Pakete ab **`PKG-90`**.


---

## Kapitel 40: Vollleistungs-GCP (`12 vCPU / 112 GiB`) + Revela-/Prover-Azure, Fehlerfreie Graph-/Corpus-Parität, Offensiver `8-Op`-Leontief MIT UCB1 & Kombinations-Rückführung sowie Echtzeit-Framework-Debugging (`PKG-90..95`, `v18.0`)

> **Modulare Einzeldatei für gezielten O(1)-Load:** [`docs/plans/sections/CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md`](docs/plans/sections/CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md)  
> **Ausführungs-Stufe & TODO-Matrix:** [`docs/plans/stages/STAGE-19-PKG-90-95-offensive-leontief-ucb-gcp-parity-and-live-debug.md`](docs/plans/stages/STAGE-19-PKG-90-95-offensive-leontief-ucb-gcp-parity-and-live-debug.md)

### § 40.1 Geschlossene Live-Blocker (`B1–B8`) & 4-Knoten-Vollleistungs-Aufgabenteilung (`2026-12-07`)
- **GCP `shadow-spot-control` (`12 vCPU / 112 GiB / 32 GiB /dev/shm / 171 GB frei`) als Vollleistungs-Primärknoten:** Einheitlicher Symlink `/opt/shadow/current/data/memory -> /srv/shadow/prod/data/memory` (`B7` Split-Brain behoben), `100 %` Corpus-/Wissens-Parität (`function_defect_eval_space_373740.jsonl.gz` `3,5 MB` + `data/knowledge/kuzu_store/shadow_kuzu_v4_db` + `14` LF-normalisierte JSONs + `24/24` `STORE_MANIFEST.json` SHA-256), `move.so` (`fa01bd85...`) für fehlerfreie `29.196`-Knoten-CPG-/L2-Graphen (ohne `39,6 GB`-Page-Bloat), ungedrosselte Movy-v0.0.4-Worker + 4-parallel Z3/cvc5 + Dual `sui-fork 1.85.2` (`:9002/:9005` CP `341905794`).
- **Azure `40.90.237.97` (`8 vCPU / 64 GiB`) als Revela-, Formal-/Static- & Telemetrie-Knoten:** `SHADOW_MOVY_WORKER_NICE=10` verhindert `exit=124`-Starvation gegen `Skry`/`Knowdit`/`Sui-Prover` (`B5`); `Revela -b` dekompiliert geschlossene `.mv`-Pakete mit CPG-Rückspeisung.
- **Rust Controller & Python Offensiver Leontief+UCB-Loop (`PKG-90..93`):**
  1. `PKG-90` (`B1`, `B6`): `FullForkPtbVerificationRecord` liefert `grpc_status`, `vm_error_detail`, `gas_computation_cost`, `events_count`; [`scripts/ops/stage_patched_control_package.py`](scripts/ops/stage_patched_control_package.py) erzwingt `D_patched != D_unpatched` (SonarQube `S8705`/`S8707`-sauber).
  2. `PKG-91` (`B3`, `B4`, `B5`): Rotierender, sanitisierter Live-Debug-Trace (`SHADOW_LIVE_DEBUG=1` -> `/dev/shm/shadow_ipc/live_debug_trace.jsonl`, `<= 5 MiB`, `0` Secrets); `Z3_cvc5_SMT` SAT ohne SMT-PTB landet ehrlich in `UNPROVEN` (`SMT_SAT_AWAITING_PTB`, kein falsches FP-Blacklisting); isoliertes `--install-dir /dev/shm/movy_ctrl_tmp/<target>` gegen `exit=101`-Kollisionen.
  3. `PKG-92` (`B2`, `B8`): `stable_discounted_pulls_and_mean` kappt Discounted-UCB1-Exploration auf `<= 5.0` (nie wieder `arm_score=3.56e9` bei `1e-18`-Unterlauf); `combination_feedback_delta.jsonl` führt geerdete Class-2/3/4/6-UCB-Ergebnisse direkt in `_collect_adaptive_30class_protocol_coupling` (`sync_unified_multi_graph.py`) und die `8-Op`-Leontief-/Jetson-`(d_t, c_t)`-Vektoren zurück (`0` Reward für Timeout/Unproven/`CALIBRATION_ONLY`).
  4. `PKG-93`: Isolierter `CALIBRATION_ONLY` Positiv-Kontrollbeweis für `D_unpatched != D_patched` ohne Kontamination realer `E2`/`E3`-Zähler.
- **Schutzgesetze & Verifikation (`PKG-95`):** `bound_local_crates_count() == 28` + `pub mod monitor;`, `0` DB-Resets (`F-28`), `0` Mainnet-Transaktionen, `0` Legacy-Swarm-Wakeups (`OpenClaw :18790` kontingentfrei), GitHub `4/4`, GitLab `6/6`, SonarQube PR `#3` `[✓ Passed]`.


<a id="gcp-betriebsabnahme-20261207"></a>
### Ergänzung zu Kapitel 40 · GCP-Betriebsabnahme vom 7. Dezember 2026

Auf shadow-spot-control zeigt der aktuelle Releasepfad auf /srv/shadow/Shadow1_e75bc594. Der SHA-256-Wert des laufenden Rust-Controllers stimmt mit dem PKG-95-Beleg aus Commit 25039551 überein. Eine eigenständige Zuordnung dieses Binaries zu seinem Build-Quellcommit fehlt. Der Python-Dienst verwendet die Release-venv mit Python 3.12.3. pip check bestand und alle acht Graph-Abhängigkeiten ließen sich importieren. Installiertes pandas 3.1.2 liegt im zulässigen Projektbereich, weicht jedoch vom Referenz-Pin 3.1.1 ab. Die drei übrigen Referenz-Pins stimmen. Der Hydrierungsdienst endete mit Exitcode 0. Die Prometheus-Exporter-Unit wurde auf GCP als not-found gemeldet.

Im isolierten Kùzu-Test blieben drei Knoten, zwei gerichtete gewichtete Kanten und das Arrow-Schema beim Rücklesen erhalten. NumPy und SciPy lieferten [1, 0.5, 0.2] bei absolutem Maximalresiduum 0. Die separate numerische UCB1-Prüfung prüfte 24 Auswahlen. Die beiden gültigen Löser erhielten je zehn positive Rückmeldungen. Das ungültige Ergebnis und der tatsächliche Prozess-Timeout erhielten je zweimal null. Die produktiven Wissensmanifeste bestanden separat mit 24 von 24 exakten Datei- und Hashprüfungen.

Der lokale OpenClaw-Health-Endpunkt meldete live. Die Rohwerte, die fünf Manifest-Hashes und die Abgrenzung des unabhängigen Referenztests stehen im [PKG-95-Nachweis](artifacts/pkg90_95_receipts/pkg95_verification.json).


## Kapitel 41: GCP-Vollausbau, BigQuery AI Migration, 17 Protokolle, volle Movy/Revela-Integration & Zero-JSON-Hot-Loop (PKG-96..102,
19.0)
**Details:** Siehe [docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md](docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md).
**Abnahmestand: offen (08.12.2026).** Kapitel 32–39 beschreiben Datenwege, Solver, Prüfgates und die historische Arbeitsteilung. Ziel für §41 sind zwei eigenständige Installationen: GCP und Azure müssen den Kernbetrieb jeweils ohne PC, Jetson, OpenClaw oder KI-/Vertex-Dienst nachweisen. PARALLAX `:9002` ersetzt weder Movys eigenes GraphQL noch einen separaten lokalen Sui-CLI-Endpunkt. Belegung und Erreichbarkeit von `:9005` sind getrennt je Gast zu prüfen. Paketcode, ein gestarteter Build und der [Integrationsbericht](docs/reports/2026-12-08-graph-and-framework-integration.md) sind kein Nachweis des laufenden Releases. Paketgrenzen und offene Gastnachweise: [STAGE-20](docs/plans/stages/STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md).


## Kapitel 42: Master-Implementierungs-, Vereinheitlichungs- & Vollleistungs-Ausführung v21.0 (PKG-96..104)

> **Modulare Einzeldatei & Referenz:** [`docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md`](docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md) &bull; [`docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md)  
> **Status:** In Ausführung (Stand: 2026-12-09, v21.0) &bull; **Fokus:** 4-Knoten-Topologie, Port-Entkopplung, nativer DuckPGQ/Neo4j BQ-Ersatz, Gate-C-Zweiteilung (`E2_tech` vs. `E3_econ`).

### § 42.1 Master-Vereinheitlichung der 4-Knoten-Topologie & Port-Rollen
1. **GCP Spot Primary (`shadow-spot-control` / `34.179.193.198` / `project-6edb9a2f-24f9-4dec-a8c`):**
   - `12 vCPU / 112 GiB RAM`, `/dev/shm = 32 GiB`, Konten `Ersin.basar@web.de` & `sketchupersin85@gmail.com`.
   - Primärer Ausführungsknoten für `rust_controller` (:9090), Prometheus Exporter (:9101), lock-freien SHM-IPC-Bus und Movy v0.0.4 Fuzz/SMT-Runner.
2. **GCP Heavy Verifier Node (`instance-20261210-151437` / `35.234.72.132` / `10.156.0.2`, `8 vCPU / 64 GiB`, ersetzt offline Azure `40.90.237.97` ab PKG-96):**
   - Asymptotic `sui-prover` + Boogie, Z3/CVC5 SMT-Racer, Revela Decompiler, Movy v0.0.4, Skry Datalog, Knowdit und Kùzu AST/CFG/CPG Engine (tree-sitter-move).
   - Nativer DuckPGQ BQ-Ersatz, lock-freie Arrow-Projektionen und Standalone-Formallöser.
   - Historische Azure-Referenz (`40.90.237.97`) verbleibt als archivierte Staging-Topologie.
3. **Jetson Orin Edge GPU (`or@192.168.178.36`):**
   - Asynchroner 8-Op Sparse-Leontief Co-Prozessor (`sm_87`, CUDA 13.2) für 29.196 CPG-Knoten, liefert kryptographisch signierte SHA-256 Receipts an GCP und Azure.
4. **Ubuntu Heavy PC (`ff@192.168.178.41`):**
   - Entkoppelter optionaler LAN Batch-Prover / SMT-Worker und LAN Neo4j Web-UI.

### § 42.2 Nativer BigQuery-Ersatz via DuckPGQ, Neo4j & Offline-Vektorsaat
- **Kein Cloud-Egress & keine Quota-Limits:** Vollständiger Verzicht auf Live-BigQuery-Streaming im Hot Path.
- **Offline-Vektorsaat:** `data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json` (`114` Dateien, `74.652` Zeilen Vektoren/Metadaten) als deterministischer `E1_OFFLINE_BQ_PRIOR` (gedeckelt auf `<= 0.15/(1+pulls)`).
- **Lokale Vektor- & Graph-Engines:** DuckPGQ im In-Memory-Verfahren, Neo4j 5.26 Dual-Graph auf Azure und Kùzu CPG (`kuzu_cpg.db`) mit 64-d HDC-Vektoren.

### § 42.3 Entkoppeltes Gate C: E2_TECHNICAL_CONFIRMED vs. E3_ECONOMIC_CONFIRMED
- **E2_TECHNICAL_CONFIRMED:** Rein technischer Verifikationserfolg über `>= 2` orthogonale Familien (Movy, SMT, Prover, Revela) mit Patched Negative Control (`D_unpatched != D_patched`). **Keine >$100 Finanzschranke!** Reentrancy, Invariantenbrüche, Version-Skew und Capability-Leaks erreichen volles E2. UCB1 Reward: `0.85`.
- **E3_ECONOMIC_CONFIRMED:** Reale ökonomische Ausbeutbarkeit mit Netto-Finanzvorteil `> $100 USD` auf unberührtem Checkpoint `341905794` via PARALLAX Replay und echten Pyth 149B BCS-Preisen (Patched Control `<= $0.00 USD`). UCB1 Reward: `1.00`, Erzeugung des `OfflinePocBundle` zur defensiven Owner-Meldung.

### § 42.4 Fortführung & Integration der Pakete PKG-96..104
- Lückenlose Einbindung aller 17 Kern-Protokolle (`PROTOCOLS_17`) und 42 Packages / 22 Shared Objects der Live-Registry (`0` Dummy-IDs).
- Erhalt aller 28 lokalen Crates im Rust Controller (`bound_local_crates_count() == 28`, `pub mod monitor;`) und `0` DB-Resets (`F-27`/`F-28`).
- Striktes 1-Writer-Prinzip auf lock-freien IPC-Dateien unter `/dev/shm/shadow_ipc/`.

## Kapitel 43: Dual-GCP Frankfurt Topologie, 10-Worker Movy & SSOT-Vollaktivierung v22.1 (PKG-105..114)

> **Modulare Einzeldatei & Referenz:** [`docs/plans/sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md`](docs/plans/sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md) &bull; [`docs/plans/stages/STAGE-21-PKG-105-114-dual-gcp-full-activation-and-ssot.md`](docs/plans/stages/STAGE-21-PKG-105-114-dual-gcp-full-activation-and-ssot.md)  
> **Status:** In Ausführung (Stand: 2026-12-10, v22.1 / PKG-105+) &bull; **Fokus:** Dual-GCP Frankfurt Cluster (<1ms Inter-VM), 10 Movy-Worker bei nice 5 mit Online-Hydrierung, Port :9006 Patched-Control Fork auf Node 2, Port :9005 FREI auf Node 1, Kùzu CPG AST Sync (78k AstNodes) und Neo4j 5.26.

### § 43.1 Dual-GCP Frankfurt Topologie & 4-Knoten-Parität
1. **GCP Node 1 (`shadow-spot-control` / `34.179.193.198` / `europe-west3-a`):**
   - `12 vCPU / 112 GiB RAM`, `/dev/shm = 32 GiB`, Ubuntu 24.04.5 LTS.
   - 10 Movy v0.0.4 Worker bei `nice 5`, Online Sui gRPC/GraphQL-Hydrierung (`env.bin` im 83 GiB freien RAM).
   - Port `:9002` (unpatched RocksDB Fork CP `341905794`), Port `:9005` vollständig freigegeben, Prometheus `:9101`.
2. **GCP Node 2 (`instance-20261210-151437` / `35.234.72.132` / `europe-west3-b`):**
   - `8 vCPU / 64 GiB RAM`, Ubuntu 24.04.5 LTS (< 1ms Inter-VM Latenz zu Node 1).
   - Heavy Formal Verifier: Asymptotic `sui-prover 1.5.3`, `boogie 3.5.8`, `cvc5 1.4.2`, `z3 4.15.3`, `revela 1.0.0`, `skry`, `knowdit`.
   - Kùzu CPG AST Engine (78.569 AstNodes, 19.063 CpgNodes), Neo4j 5.26 (`:7474/:7687`), DuckPGQ.
   - Port `:9006` (isolierter Patched-Control Fork für deterministische `D_unpatched != D_patched` Kontrollen).
3. **Historischer Azure-Knoten (`40.90.237.97`):**
   - Deallokiert und archiviert; alle Funktionen und Daten verlustfrei nach Frankfurt migriert.
4. **Jetson Orin Edge GPU (`or@192.168.178.36`) & LAN PC (`ff@192.168.178.41`):**
   - Asynchroner 8-Op GPU Leontief Co-Prozessor (`CUDA 13.2`, `MRR=0.9870`) bzw. LAN Heavy Prover Worker.

### § 43.2 Architektur- & Datenfluss-Diagramm
```mermaid
flowchart TD
    subgraph NODE1["GCP Node 1: shadow-spot-control (34.179.193.198)"]
        N1_MOVY["10x Movy v0.0.4 Workers (nice 5)"]
        N1_HYDR["Online Sui Mainnet Hydration (env.bin)"]
        N1_9002["PARALLAX Unpatched Fork (:9002, CP 341905794)"]
        N1_9005["Port :9005 FREI (entkoppelt)"]
        N1_CTRL["rust_controller (:9090)"]
        N1_HYDR --> N1_MOVY
        N1_CTRL --> N1_MOVY
        N1_CTRL --> N1_9002
    end

    subgraph NODE2["GCP Node 2: instance-20261210-151437 (35.234.72.132)"]
        N2_PROV["sui-prover + Boogie + Z3 + cvc5"]
        N2_GRAPH["Neo4j 5.26 (:7687) + DuckPGQ"]
        N2_CPG["Kùzu CPG AST Engine (78k AstNodes)"]
        N2_9006["PARALLAX Patched Fork (:9006)"]
    end

    NODE1 <-->|Frankfurt Inter-VM Tunnel latency lt 1ms| NODE2
    N2_9006 -.->|Patched Control Check| N1_CTRL
    N2_CPG -.->|AST Facts / Arrow Projection| N1_CTRL
```

### § 43.3 Disziplin & Schutzgesetze
- Erhalt aller 28 lokalen Crates (`bound_local_crates_count() == 28`, `pub mod monitor;`) und `0` DB-Resets (`F-27`/`F-28`).
- Evidenzschranke: `E1` aktiv, **`E2 = 0`**, **`E3 = 0`**, **`full_loop_accepted = false`**.

## Kapitel 44: SHADOW v23.0 Multi-Role Movy, Node 2 Vollast & Framework-Aktivierung (`PKG-115..124`)

> **Modulare Einzeldatei & Referenz:** [`docs/plans/sections/CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md`](docs/plans/sections/CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md) &bull; [`docs/plans/stages/STAGE-22-PKG-115-124-v23-full-activation-and-multi-role.md`](docs/plans/stages/STAGE-22-PKG-115-124-v23-full-activation-and-multi-role.md)  
> **Status:** In Ausführung (Stand: 2026-12-11, v23.0 / PKG-115+) &bull; **Fokus:** Multi-Role Movy (6x Fuzz / 2x TreeTracer / 1x Static / 1x Trace-Tx), Node 2 Vollauslastung (Skry/Knowdit & SMT-Queue Offload), Beseitigung aller 127 >$100-Schranken für reine E2_TECHNICAL Verifikation, RAM-Hydrator im 83 GiB SHM, Kùzu L2 Arrow-Clobbering-Schutz & Neo4j 03N90 Cartesian Fix.

### § 44.1 Multi-Role Movy v0.0.4 Aufteilung & Online RAM-Hydrierung
1. **Multi-Role Movy Architektur auf Node 1 (`shadow-spot-control` / `34.179.193.198`):**
   - **6x Fuzzing-Worker (`--flash-wrapper`):** Dynamische Flash-Loan- & Reentrancy-Sequenzen auf Cetus, Scallop, Navi, Suilend, DeepBook.
   - **2x TreeTracer-Worker (`--tree-tracer`):** Tiefen-Pfadexploration und Call-Tree-Verzweigungen gegen komplexe Multi-Hop-Router.
   - **1x Static-Analysis-Worker (`--static-analysis`):** Move-Bytecode Invarianten- & Capability-Leck-Prüfung.
   - **1x Trace-Tx-Worker (`--trace-tx`):** Deterministische Replay-Trajektorien aus echten Mainnet-Checkpoints.
   - **Echte Pyth- & gRPC-Forks:** Echte Pyth 149B BCS-Objekte und gRPC-Forks (:9002 unpatched, :9006 patched auf Node 2) nativ per CLI-Flags eingebunden.
2. **Dedizierter Online-Hydrator im RAM (`sui_online_state_hydrator.py`):**
   - Kontinuierliche Streaming-Hydrierung von On-Chain-Zuständen via Sui Mainnet gRPC/GraphQL direkt in `/dev/shm/shadow_ipc/env.bin` im 83 GiB freien RAM.
   - Garantiert stets frische Account-, Pool- und Oracle-Daten; kein Blindlauf gegen veraltete 9MB Stubs.

### § 44.2 Vollast Node 2 & Aufgaben-Auslagerung
1. **GCP Node 2 (`instance-20261210-151437` / `35.234.72.132`, 8 vCPU / 64 GiB):**
   - **Auslagerung Skry & Knowdit:** Rechenintensive Datalog-Scanner (`skry` Py3.12-kompatibel) und Knowdit Rex/ItyFuzz laufen isoliert auf Node 2.
   - **SMT-Queue Routing:** SMT-Queue leitet schwere Z3/cvc5-Verifikationsanfragen über den Inter-VM VPC-Tunnel (< 1ms) an Node 2.
   - **17-Protokoll Kùzu CPG AST:** Vollständige CPG AST Extraktion für alle 17 Protokolle auf Node 2 ohne RAM-Konkurrenz auf Node 1.
   - **Patched Fork (:9006):** Isolierte Gegenproben (`D_unpatched != D_patched`) zur validierten Null-Verlust-Prüfung.

### § 44.3 Rust Controller Härtung & E2_TECHNICAL Entkopplung
1. **Beseitigung aller 127 `>$100`-Schranken:**
   - Rein technische Verifikationserfolge (Reentrancy, Invariantenbrüche, Version-Skew, Capability-Leaks, Hot Potato Receipt Substitution) qualifizieren sich unmittelbar für `E2_TECHNICAL` (Bayes >= 0.9346, 2 Zeugen + Patched Control).
   - Entkopplung von wirtschaftlichen Mainnet-Liquiditätsbarrieren (`E3_ECONOMIC`).
2. **ValidationGate 8-Rule Phi-Filter Live-Aufruf:**
   - Direkte Einbindung der 8 deterministischen Phi-Regeln im Controller-Hot-Path zur Eliminierung von False Positives vor der Ledger-Persistierung.
3. **PUMA & Graphnosis IPC-Konsum:**
   - Aufnahme exportierter Wissensgraphen-Vektoren aus `/dev/shm` in die UCB1-Bandit-Schleife.
4. **Gate-A DOF Snapshot:**
   - Atomare Erfassung der Freiheitsgrade zur Laufzeit-Konsistenzprüfung.

### § 44.4 Multi-Graph- & Math-Konsolidierung
1. **Kùzu L2 Arrow Clobbering-Schutz:**
   - Atomares Umbenennen und Versionieren bei Arrow-IPC-Exporteuren.
2. **Neo4j 03N90 Cartesian Fix:**
   - Beseitigung kartesischer Produktabfragen im Dual-Graph-Writeback (:7687).
3. **QualityAtlas & EvidenceCube Live-Feedback:**
   - Rückkopplung der 30 Defektklassen und 8 Cyber-Quellen ohne Lookahead in die Leontief-Matrizen.

### § 44.5 Disziplin & Schutzgesetze
- Erhalt aller 28 lokalen Crates (`bound_local_crates_count() == 28`, `pub mod monitor;`) und `0` DB-Resets (`F-27`/`F-28`).
- Evidenzschranke: `E1` aktiv, **`E2 = 0`**, **`E3 = 0`**, **`full_loop_accepted = false`**.


## Kapitel 45: SHADOW v23.1 Voll-Live-Aktivierung, Persistente SSD-Backups, Index-Parität & Lebenszyklus (`PKG-125`)

> **Modulare Einzeldatei & Referenz:** [`docs/plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md`](docs/plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md) &bull; [`00-MASTER-ARCHITECTURE-PLAN.md` (`§50`)](docs/00-MASTER-ARCHITECTURE-PLAN.md) &bull; [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json)  
> **Status:** Verifiziert & Aktiv (Stand: 2026-12-11, v23.1 / PKG-125) &bull; **Fokus:** 3-Zonen-Lebenszyklus (Entwicklung `DEVELOPMENT`, Gates `GATE_AND_CI`, Produktion `PRODUCTION_GCP` Dual-Node Frankfurt + Edge + LAN), Persistentes 15-Minuten SSD-Backup (WAL-safe `.backup()`, 6.365 Dateien / 78,07 MB gespiegelt), Voll-Indexierung & Parität (6.983 Dateien, 6.322 Symbole, 28 Crates, 26 Workflow- / 12 Edge-Memory-Module), 8-Glieder-Audit & Reale Tuning-Punkte (`mission_filter.rs` 38-Col Arrow String-Bug mit fail-closed SBF-Fallback, 948 KB L2 Arrow, scoped `skry`/`sui-prover`/`movy_l0_l9`), Ehrlicher Evidenzstand (`E1` aktiv, `E2` = 3 Read-Only/Konstruktoren, `E3 = 0`).

### § 45.1 Drei-Zonen Lebenszyklus-Architektur
1. **Entwicklung (`DEVELOPMENT`):**
   - Workspace `C:/Users/User/Desktop/Shadow1` auf Branch `feat/movy-01-06-integration`.
   - Python 3.12 (`.venv`), Rust 1.83+ (28 gebundene Crates + 28 Controller-Module + `monitor`), GitOps-Guard & SonarQube Secrets Scan.
   - Strikt 0 Mainnet-Transaktionsschreibzugriffe; Simulationen ausschließlich auf lokalen RocksDB-Checkpoints.
2. **Deployment & CI-Gates (`GATE_AND_CI`):**
   - Sauberes separates Worktree `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (Commit `36eed4d`, 0 dirty / 0 untracked).
   - Multi-Gate Validierung: GitHub PR `#3` (und `#2`), GitLab MR `!2` (6/6 Stages), Azure DevOps (`shadowbug/shadow`), SonarQube (`SHADOWBASAR_Shadow1`), CodeRabbit (`.coderabbit.yaml`).
   - Paritäts- und Capability-Preflight: `check_index_source_parity.py` (357 Symbol-Dateien) und `validate_capability_trace_index.py` (`RC=0`).
3. **Produktion (`PRODUCTION_GCP` Frankfurt + Edge + LAN):**
   - **GCP Node 1 Primary:** `shadow-spot-control` (`34.179.242.246`, 12 vCPU / 112 GiB RAM, 32 GiB `/dev/shm`, 10x Movy Worker in 4 Rollen `nice 5`, PARALLAX `:9002` CP `341905794`, Port `:9005` FREI, `rust_controller` :9090 IPC / :9101 Prom).
   - **GCP Node 2 Heavy Verifier:** `instance-20261210-151437` (`35.234.72.132`, 8 vCPU / 64 GiB RAM, Ubuntu 24.04.5 LTS, `sui-prover + Boogie`, `Z3 + cvc5`, Kùzu CPG AST 78k, Neo4j 5.26 `:7687/:7474`, `Revela`, `Skry Datalog`, `Knowdit`, PARALLAX `:9006` Patched Control Fork). Inter-VM VPC-Latenz < 1 ms.
   - **Edge Jetson Orin:** `or@192.168.178.36` (sm_87 CUDA 13.2, 8-Op GPU Sparse-Leontief, asynchroner SHA-256 Receipt Push).
   - **Ubuntu LAN-PC:** `ff@192.168.178.41` (Heavy Prover / Witness Worker, offline).
   - **Archivierte Azure VM:** `40.90.237.97` (dealloziiert).

### § 45.2 Persistentes Festplatten-Backup & Spot-VM-Resilienz
1. **GCP Persistent SSD Inventar (`pd-ssd`):**
   - Node 1 Root: `shadow-spot-control` (50 GB pd-ssd, `/dev/sda1` 48 GB, 12 GB belegt, 36 GB frei).
   - Node 1 Data: `shadow-spot-data` (200 GB pd-ssd unter `/srv/shadow` auf `/dev/sdb`, 196 GB, 35 GB belegt, 152 GB frei). Übersteht Spot-Präemption dauerhaft.
   - Node 2 Verifier: `instance-20261210-151437` (250 GB pd-ssd, `/dev/sda1` 242 GB, 12 GB belegt, 230 GB frei).
2. **Automatisierter 15-Minuten Snapshot- & Spiegelungsdienst:**
   - Script `/srv/shadow/prod/backups/shadow_persistent_backup.py` getriggert via Systemd `shadow-persistent-backup.timer` (active).
   - Verwendet WAL-sichere Python `sqlite3.Connection.backup()` API auf `shadow_ipc_bus.sqlite3` und `asi_arch_memory.db` zur Vermeidung von Lock-Konflikten.
   - Verifizierter Dual-Spiegel:
     * Node 1 200 GB SSD (`/srv/shadow/prod/backups/live_state_mirror/`): 6.365 Dateien, 78,07 MB.
     * Node 2 242 GB SSD (`User@35.234.72.132:/srv/shadow/backups/node1_spot_mirror/`): 6.365 Dateien, 78,07 MB.
     * Beide Spiegelungen verifizieren mit Exit-Code 0 (`status=0/SUCCESS`, Laufzeit 1,63s).

### § 45.3 Voll-Indexierung, Python-Wiring & 8-Glieder-Audit
1. **Vollständige Index-Parität:**
   - System Index (`artifacts/system-index/summary.json`): 6.983 Dateien, 1.979 gehashte Quellcodedateien, 6.322 Symbole (3.698 Python AST, 2.624 Rust lexikalisch), 480 Import-Kanten, 0 Parse-Fehler.
   - AST & Wiring Index (`WORKTREE_AST_AND_WIRING_INDEX.json`): 4.862 Symbole-Einträge, 84 Call-Edges, 28 Controller-Module, 36 lokale Crates (28 in Controller gebunden), 10 Movy-Crates (491 pub fns), 5 sui-prover Crates (1.495 pub fns), 26 Workflow- / 12 Edge-Memory-Module, 55 aktive Skripte.
2. **Python-Wiring Klassifizierung (`artifacts/system-index/PYTHON_WIRING_AUDIT.json`):**
   - **Kategorie A (12 Live Daemons / MCP / Controller):** `mcp_server.py`, `adk_canonical_pipeline.py`, `anti_false_positive_validator.py`, `property_spec.py`, `jetson_shadow_daemon.py`, `cognee_ecl_feedback.py`, `graphnosis_engine.py`, `kuzu_cpg_engine.py`, `puma_symbolic_engine.py`, `recovery_loop.py`, `sophia_episodic_memory.py`, `sync_unified_multi_graph.py`.
   - **Kategorie B (16 CLI / Ops / Monitoring Skripte):** `anti_fp_gate.py`, `asi_arch_swarm.py`, `azure_paths.py`, `shadow_overwatch_status.py` etc.
   - **Kategorie C (10 Prototypen / Offline):** Durch native Rust-Implementierungen abgelöst (`real_framework_runner.py`, `scheduler.py`, `z3_formal_prover.py` etc.).
3. **8-Glieder-Audit & Reale Tuning-Punkte:**
   - `mission_filter.rs:2279-2281` Arrow String-Buffer Bug: Jetson 38-Spalten Schema mit Strings benötigt 3 Puffer statt 2. Fail-Closed Fallback auf `/dev/shm/shadow_ipc/leontief_atlas_priors.sbf` (196 Records, 41-Byte, SBF_END1) parst fehlerfrei und greift deterministisch.
   - Kùzu L2 Arrow im SHM: Controller liest via `DEFAULT_KUZU_SHM_ARROW_PATH` explizit die 948 KiB Datei (`hints=7`); die 22 MiB Node-2-Spiegeldatei liegt als Backup bereit ohne SHM-Konflikte.
   - Scoped CLI-Aufrufe: `skry` mit Dateipfad (`sources/acl.move -o json`, 0,257s statt Timeout >60s), `sui-prover + boogie` mit Modul-Filter (`--modules ascii`, 1,889s statt Timeout >45s), `movy_l0_l9` als Hintergrund-Daemon (`--daemon --interval 300`) betrieben.

### § 45.4 Ehrlicher Live-Fundstand & Schutzgesetze
1. **Evidenzstand (`E1` / `E2` / `E3`):**
   - `E1` (Statisch / Symbolisch / SMT): 168 Skry Datalog Violations (154 unikate Regeln über 17 Protokolle), 831 MoveScanner Patterns in Cetus, 15.169 geerdete SAT-Zeugen (10.746 Z3, 15.169 cvc5), 4 PENDING Queue-Rows, 1.925 UNPROVEN Rows. Finanzieller Ertrag: **$0.00**.
   - `E2` (PARALLAX :9002 Fork-Simulation): 3 verifizierte Transaktionen (`max_sqrt_price` Cetus Pool = Read-Only Constant Getter; `oracle_price_not_found_error` Scallop = Error Constructor; `new_set_fee_recipient` Pyth = In-Memory Struct Constructor). Mutierte Objekte: **0**. State Mutation: **KEINE**. Finanzieller Ertrag: **$0.00**.
   - `E3` (Mainnet Checkpoint Replay > $100 + Patched Control): **EXAKT 0 ITEMS (`E3 = 0`)**. Keine existierende Exploit-Transaktion.
   - Movy Crash Triage: 4.556 Seeds in 28 Crash-Verzeichnissen sind reguläre Move VM Transaction Aborts (`map: {}`, `executions: 0`), 0 Segfaults.
   - ASI Arch Memory DB: 3.185 `verified_findings_v4`, 6.099 `sophia_episodes`, 20.638 `cognee_telemetry_events`, 14.755 `strategy_bandit_history`.
2. **Schutzgesetze (`F-27` / `F-28`):**
   - 28 gebundene Crates (`bound_local_crates_count() == 28`), `pub mod monitor;`, 0 DB-Resets, 0 Kill-Calls.


---

## Kapitel 46: Kanonische Vereinheitlichung der Brain-Pläne (V19 Final, V20, V22.1 Abschluss & V23 Multi-Role)

> **Stand:** `2026-12-11` · **Referenz-Branch:** `feat/movy-01-06-integration` (`HEAD = 9b4ceaec`)
> **Herkunft & Provenienz:** Konsolidierung aller Master-Artefakte aus dem Antigravity-Brain-Speicher (`c2a3ff31-02e6-4333-8719-e1677f155f1a`) in das kanonische Projektarchiv [`docs/plans/canonical_brain_plans/`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/README.md).
> **Schutzgesetze:** `F-27` (`28` gebundene lokale Crates + `pub mod monitor;`), `F-28` (`0` DB-Resets, `0` Zeilenverlust, strikt append-only), `E1 != E2 != E3` (`E3 = 0`).

### § 46.1 Problemauflösung: Transparenz der Brain-Pläne & Single Source of Truth
Bisher existierten umfassende Ausführungs- und Architekturpläne (insbesondere *V19 Final*, *V20 Master Unification*, *V22 Final Completion Plan*, *V22.1 Walkthrough* und *V23 Multi-Role Plan*) ausschließlich als flüchtige oder isolierte Artefakte im Benutzerordner des AI-Assistenten. Dadurch waren sie für den Schwarm-Coordinator, spezialisierte Subagenten und automatisierte Skripte im Arbeitsbereich `C:/Users/User/Desktop/Shadow1` unsichtbar.

Mit diesem Kapitel werden die Inhalte dieser 8 kanonischen Pläne dauerhaft in das Repository-Rückgrat integriert:
1. [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (60,6 KB): 30 Move-Defektklassen, 6 Systemarchitektur-Mermaids, Zero-JSON SHM-Bus.
2. [`shadow_canonical_unification_and_completion_plan.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_canonical_unification_and_completion_plan.md) (54,2 KB): Vereinheitlichung historischer Pläne V1–V18, 28 Crates Erhaltsgarantie.
3. [`shadow_full_power_verification_and_movy_research_report.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_full_power_verification_and_movy_research_report.md) (13,5 KB): Movy v0.0.4 Fuzzing-Oracles & Bytecode-Hooks.
4. [`shadow_master_unification_and_execution_plan_v20.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_master_unification_and_execution_plan_v20.md) (11,7 KB): Forensische Analyse der 6 Blocker ($E2/E3=0$) & 8-Stufen-Datenfluss.
5. [`shadow_v22_final_completion_plan.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v22_final_completion_plan.md) (28,1 KB): 6 verbindliche CAP-Arbeitspakete (`CAP-A`..`CAP-F`), Dual-GCP Cluster.
6. [`shadow_v22_1_implementation_plan_delta.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v22_1_implementation_plan_delta.md) (23,6 KB): Globale Rules/Skills-Bereinigung (Deaktivierung von 38 ungenutzten Skills).
7. [`shadow_v22_1_walkthrough_live_verification_report.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v22_1_walkthrough_live_verification_report.md) (9,2 KB): Vollständiger Live-Verifikationsbericht auf Commit `fd066e1e`.
8. [`shadow_v23_full_activation_and_multi_role_plan.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v23_full_activation_and_multi_role_plan.md) (24,4 KB): Die 8 live bewiesenen Ursachen, Multi-Role Movy-Fleet & 5 Tracks `T1..T5`.

---

### § 46.2 Vollständige Taxonomie der 30 Move-Defektklassen ($A_1..F_5$), 6 Kanäle & 3 Kausalrollen
Der Suchraum der SHADOW-Verifikation spannt sich über 6 orthogonale Interaktionskanäle auf:
- **6 Interaktionskanäle:**
  1. `Betrag` ($A_1..A_5, B_1..B_2, F_1$): Rechnerische Werte, Rundung, Skalierung, Limits.
  2. `Zeit` ($E_1..E_5$): Orakelaktualität, Epochen, TWAP-Fenster, Delay-Puffer.
  3. `Position` ($B_3..B_5, F_2..F_3$): Collateral, Debt-Indizes, Liquidationsschwellen, Pools.
  4. `Objekt` ($D_1..D_5$): Shared Objects, Dynamic Fields, Capabilities, Version-Skew.
  5. `Berechtigung` ($C_1..C_5$): Witness-Muster, Paket-Sichtbarkeit, Re-entrancy, Capabilities.
  6. `Nachricht` ($F_4..F_5$): PTB-Verkettung, Cross-Protocol Payload, Bridge-Signale.

- **3 Kausalrollen (9 Produzenten, 8 Propagierer, 7 Monetarisierer):**
  - **9 Produzenten:**
    * $A_1$: `u256`/`u128` Shift/Overflow/Underflow.
    * $A_2$: Division-vor-Multiplikation Präzisionsverlust.
    * $A_3$: `Coin<T>` Dezimalstellen-Drift (z. B. 6 vs. 9 Stellen).
    * $A_5$: Zero-Share / First-Depositor Inflation Attack.
    * $C_3$: Unbeabsichtigte `public(package)` Erreichbarkeit.
    * $D_1$: Ungebundene Hot-Potato (fehlende Konsumierung).
    * $D_5$: Upgrade-Schema-Bruch (Struct-Layout Inkompatibilität).
    * $E_1$: Oracle-Staleness vs. `0x6` Clock Objekt.
    * $E_4$: TWAP-Priming / Manipulation innerhalb eines Checkpoints.
  - **8 Propagierer:**
    * $B_1$: Share-zu-Asset Bewertungs-Drift.
    * $B_3$: Zinsindex vs. Hinterlegter Sicherheitenwert.
    * $B_4$: Mehrfachanrechnung von Sicherheiten (Double-Collateral).
    * $B_5$: Stale Virtual Reserves innerhalb einer PTB-Transaktionskette.
    * $C_4$: One-Time-Witness (OTW) Spoofing oder Replay.
    * $D_2$: Fehlende Versionsprüfung auf geteilten Objekten (`SharedObject`).
    * $D_3$: Dynamic Field Namenskollision oder verwaiste Dynamic Fields.
    * $E_2$: Pyth-Konfidenzintervall fälschlich als Spot-Preis interpretiert.
  - **7 Monetarisierer:**
    * $F_1$: Zero-Principal Flash-Loan Arbitrage.
    * $F_2$: Bad-Debt Dust-Bypass bei Liquidationen.
    * $F_3$: Protokollübergreifende Kaskade (DEX $\to$ Vault $\to$ Lending Pool).
    * $F_4$: Wrapper / Bridged Token Fee-on-Transfer Depeg.
    * $B_2$: Gebühren- und Rabattmodelle an der Solvenzprüfung vorbei.
    * $A_4$: Mikro-Drainage über wiederholtes Mint/Redeem.
    * $F_5$: Lag-Arbitrage / Bridge-Replay Digest Wiederverwendung.

- **6 Kausalkanten & Parade-Kausalkette:**
  `PRODUCES_MISPRICING` $\to$ `PROPAGATES_ACCOUNTING_DRIFT` $\to$ `ENABLES_CAPITAL_AMPLIFICATION` $\to$ `MONETIZES_VIA_LIQUIDATION` / `MONETIZES_VIA_FLASH_LOAN` / `MASKS_WITH_DUST`.
  * *Parade-Kette:* $E_1 \times F_2 \times F_1$ (Pyth-Staleness $\to$ Liquidations-Dust $\to$ Flash-Loan Execution).

---

### § 46.3 Die 6 Blocker der $E2/E3$-Pipeline und ihre systemische Behebung
Die historische Ursachenanalyse in `shadow_master_unification_and_execution_plan_v20.md` deckte auf, warum das System trotz tausender $E1$-Kandidaten keine $E2$-Funde verzeichnete:

1. **Blocker 1: MoveVM "SUCCESS-Only"-Filter (`framework_adapters.rs:1447`):**
   * *Problem:* Fork-Simulationen akzeptierten nur den Status `SUCCESS`. Echte Exploits lösen jedoch oft `MoveAbort`, Assert-Failures oder Invarianten-Brüche aus und wurden daher mit $-0{,}150$ UCB-Penalty verworfen.
   * *Lösung:* Echte technische Schwachstellen werden über reproduzierbare Differenzen verifiziert: Wenn die Transaktion auf der ungepatchten Fork `:9002` deterministisch abbricht oder mutiert, während sie auf der gepatchten Fork `:9006` regulär behandelt wird, gilt die Schwachstelle als technisch bewiesen ($E2$).
2. **Blocker 2: Die künstliche `> $100`-Regel (`result_schema.rs:809`):**
   * *Problem:* Ein hartkodiertes Gate forderte `net_balance_delta_usd > 100.0`. Dadurch wurden DoS-Angriffe, Protocol-Freezes, Dynamic-Field-Orphans und Integer-Überläufe unterdrückt.
   * *Lösung:* Entkopplung der technischen Verifikation ($E2$) von der finanziellen Bounty-Berechnung. Reale technische Zero-Days werden vollständig erfasst und in Sophia III protokolliert.
3. **Blocker 3: PTB-MoveVM-Argument-Typ-Mismatch (`CallArg::Pure` vs. `CallArg::Object`):**
   * *Problem:* Shared Objects und Capabilities wurden fälschlicherweise als `Pure`-Bytes übergeben, was zu `InvalidUsageOfPureArg` führte, bevor der Smart-Contract betreten wurde.
   * *Lösung:* Typengerechter PTB-Builder mit echter Unterscheidung zwischen `CallArg::Pure` und `CallArg::Object { id, version, digest }`.
4. **Blocker 4: Movy Z3-Solver-Worker-Panic (`solver.rs:85`):**
   * *Problem:* Hartes 1536-MB-Speicherlimit führte bei Multi-Worker-Betrieb zu `None` in `Z3_mk_context_rc` und Panics.
   * *Lösung:* Dynamische Speicherverwaltung, Fallback auf cvc5 und Thread-sichere Solver-Instanzierung.
5. **Blocker 5: Fehlleitung der Movy-Hydrierung über PARALLAX:**
   * *Problem:* Movy versuchte, historische Objekte über den lokalen Port `:9005` per GraphQL zu laden, der dafür nicht ausgelegt war.
   * *Lösung:* Dedizierter Online-Hydrator, der Snapshots (`env.bin`) direkt von offiziellen Sui-Endpunkten lädt, kombiniert mit strikter lokaler Offline-Ausführung.
6. **Blocker 6: Verklemmung der Leontief- und UCB1-Bandit-Richtlinie:**
   * *Problem:* Exit-Codes ungleich 0 (die bei Werkzeugen wie Skry oder Movy reguläre Funde signalisieren) führten zu Cooldown-Sperren.
   * *Lösung:* Exit-Code-Semantik bereinigt: Funde werden als Fortschritt gewertet; Cooldowns greifen nur bei Infrastruktur-Crashes.

---

### § 46.4 Die 6 CAP-Arbeitspakete (`CAP-A` bis `CAP-F`) aus v22.1
Aus dem *SHADOW v22.1 Endgültigen Abschlussplan* leiten sich die 6 operativen Ausführungspakete ab:
- **`CAP-A` — Governance, Globale Rules & SSOT:** Deaktivierung von 38 ungenutzten globalen Skills, Bereinigung von Pfad-Leaks, Single-Writer-Disziplin.
- **`CAP-B` — Graph-Parität & Speicher-Kompaktierung:** Kùzu CPG AST-Population (29.196 Knoten), DuckPGQ & Neo4j 5.26 Anbindung auf Node 2, Kompaktierung der Node 1 `kuzu_db`.
- **`CAP-C` — Multi-Worker Movy & Online-Hydrierung:** 10 Movy-Worker (`nice 5`) auf Node 1, tiefe `env.bin`-Hydrierung über offizielle Endpunkte, Aktivierung der gepatchten Fork `:9006` auf Node 2.
- **`CAP-D` — Rust Controller Härtung & Cluster-Kopplung:** Bereinigung von Memory-Leaks, Zero-JSON SHM-Bus mit Arrow/SBF-Dateien, Latenz < 1 ms im Frankfurter VPC.
- **`CAP-E` — End-to-End 9-Glieder-Dataflow-Probe:** Durchstich von Move-Bytecode über AST, CPG, Leontief, Movy Fuzzing bis zur Dual-Fork-Verifikation (:9002 vs. :9006).
- **`CAP-F` — Unabhängige Gesamtabnahme & CI-Gates:** Einhaltung aller CI-Gates (GitHub PR #3, GitLab MR !2, SonarQube `OK`, CodeRabbit 0 Major/Minor).

---

### § 46.5 Multi-Role Movy-Fleet & die 5 Implementierungs-Tracks (`T1..T5`) aus v23.0
Zur maximalen Auslastung der Hardware-Ressourcen definiert der V23-Plan eine spezialisierte Rollenverteilung:
1. **Multi-Role Movy-Fleet (Node 1, 12 vCPU / 110 GiB):**
   * **6x Coverage-Guided Fuzzing:** Maximale Zweigabdeckung über das 17-Protokolle-Korpus.
   * **2x Concolic Tracer (TreeTracer):** Gezielte Invertierung von `BV256`-Prädikaten mit Z3 / cvc5.
   * **1x Static Analysis Worker:** Kontinuierliche Datalog-Regel-Validierung (Skry/Knowdit).
   * **1x Trace-Tx Replayer:** Replay historischer Mainnet-Transaktionen auf Fork `:9002`.
2. **Die 5 Implementierungs-Tracks (`T1..T5`):**
   * `T1`: Totale Beseitigung der künstlichen Sperren, Live-Verdrahtung von `ValidationGate` (8-Regel-Filter) und PUMA/Graphnosis.
   * `T2`: Dedizierter Online-Hydrator für `env.bin` + Offline-Movy-Fleet.
   * `T3`: Vollständige 17-Protokoll-CPG/L2-Population auf Node 2, Revela V1$\to$V2 Upgrade-Differ.
   * `T4`: `QualityAtlas` + `EvidenceCube` Live-Verdrahtung & 30-Defektklassen-Mapping.
   * `T5`: Durchgehende Master-/Plan-/AST-Synchronisation, Live-End-to-End-Verifikation & CI.

---

### § 46.6 Struktur-Abgleich: 46 Kapitel, 13 CAP-Sektionen, 23 Stages & Kanonische Brain-Pläne

| Kapitel in `implementation_plan.md` | Modulare Sektion (`docs/plans/sections/`) | Phase / Stage (`docs/plans/stages/`) | Kanonischer Brain-Plan (`docs/plans/canonical_brain_plans/`) |
| :--- | :--- | :--- | :--- |
| **Kapitel 1–31** (Historische Basis) | `CAP01..CAP31` (Konsolidiert) | `STAGE-1` bis `STAGE-11` | [`shadow_canonical_unification_and_completion_plan.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_canonical_unification_and_completion_plan.md) |
| **Kapitel 32** (Graph-/Arrow-Bus) | `CAP32_GRAPHS_ARROW_IPC_MEMORY.md` | `STAGE-12` (`PKG-58..59`) | [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (§ 5.2, 5.3) |
| **Kapitel 33** (Frameworks & Crates) | `CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md` | `STAGE-13` (`PKG-60..61`) | [`shadow_full_power_verification_and_movy_research_report.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_full_power_verification_and_movy_research_report.md) |
| **Kapitel 34** (Leontief & Math) | `CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md` | `STAGE-14` (`PKG-62..64`) | [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (Diagramm 2) |
| **Kapitel 35** (Module & Crates) | `CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md`| `STAGE-15` (`PKG-65..67`) | [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (§ 1.2) |
| **Kapitel 36** (Anti-FP & Validierung) | `CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md` | `STAGE-16` (`PKG-68..71`) | [`shadow_master_unification_and_execution_plan_v20.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_master_unification_and_execution_plan_v20.md) (§ 1, 2) |
| **Kapitel 37** (Worktrees & CI-Matrix) | `CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md`| `STAGE-17` (`PKG-72..73`) | [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (Diagramm 6) |
| **Kapitel 38** (4-Knoten-Verbund) | `CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md`| `STAGE-18` (`PKG-84..89`) | [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (Diagramm 4) |
| **Kapitel 39** (Boot-Resilienz & Quittung)| `CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md`| `STAGE-19` (`PKG-90..95`) | [`shadow_master_unification_and_execution_plan_v20.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_master_unification_and_execution_plan_v20.md) |
| **Kapitel 40** (Offensiver Leontief UCB1)| `CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md`| `STAGE-19` (`PKG-90..95`) | [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (§ 8 Komponente F) |
| **Kapitel 41** (GCP & BigQuery AI) | `CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md`| `STAGE-20` (`PKG-96..102`) | [`shadow_execution_plan_v19_final.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_execution_plan_v19_final.md) (§ 1.4) |
| **Kapitel 42** (Master-Synthese v21) | `CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md`| `STAGE-21` (`PKG-105..114`)| [`shadow_v22_final_completion_plan.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v22_final_completion_plan.md) |
| **Kapitel 43** (Dual-GCP Frankfurt v22.1)| `CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md`| `STAGE-21` (`PKG-105..114`)| [`shadow_v22_1_implementation_plan_delta.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v22_1_implementation_plan_delta.md) & [`shadow_v22_1_walkthrough_live_verification_report.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v22_1_walkthrough_live_verification_report.md) |
| **Kapitel 44** (Multi-Role Movy v23.0) | `CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md`| `STAGE-22` (`PKG-115..124`)| [`shadow_v23_full_activation_and_multi_role_plan.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v23_full_activation_and_multi_role_plan.md) |
| **Kapitel 45** (Voll-Live Backup v23.1) | `CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md`| `STAGE-23` (`PKG-125`) | [`shadow_v22_1_walkthrough_live_verification_report.md`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/shadow_v22_1_walkthrough_live_verification_report.md) |
| **Kapitel 46** (Brain-Pläne Synthese) | [`CAP44`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md) & [`canonical_brain_plans`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/README.md) | `STAGE-23` (`PKG-125`) | Alle 8 kanonischen Pläne in [`docs/plans/canonical_brain_plans/`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/canonical_brain_plans/README.md) |


---

## Kapitel 47: Voll-Synchronisation der neuesten Ausführungs-Upgrades (Movy-Entdrosselung 12 vCPUs, Port-Entkopplung, Nicht-monetäre E2/E3 SQL-Ready-Qualifikation & Math/Framework/Graph-Lückenanalyse) [v23.1 / PKG-125]

> [!IMPORTANT]
> **Live-Verifikations- und Ausführungsstand (Stand 2026-12-11 / Commits `531277f3`, `dd9ab561`, `d25f74ac`):**
> Dieses Kapitel dokumentiert die operative Inbetriebnahme der neuesten Ausführungs-Upgrades im Dual-GCP-Cluster Frankfurt (Node 1 `34.179.242.246`, Node 2 `35.234.72.132`), entkoppelt die Ports `:9002` und `:9005`, hebt die künstliche `>$100`-Sperre für nicht-monetäre technische Zero-Days auf und führt eine schonungslose Lückenanalyse durch: Was an mathematischen Modellen, Framework-Verdrahtungen und Graphen-Speichern aktuell live ist und was noch als entkoppelt oder unvollständig gilt.

---

### § 47.1 Neueste Ausführungs-Upgrades & operative Härtung

Im Rahmen von Release `v23.1` (PKG-125) wurden kritische Flaschenhälse auf Node 1 und Node 2 beseitigt und mit 100% grünem CI-Lauf (GitHub Run `48888125554`) verifiziert:

1. **Movy-Entdrosselung auf 12 vCPUs & 112 GiB RAM (Commit `531277f3`):**
   - Skalierung von vormals 10 auf 12 vCPU-Slots (`SHADOW_MAX_MOVY_WORKERS=12`).
   - Die Prozess-Supervision in [`scripts/movy_dual_solver_sync_orchestrator.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py) vererbt Umgebungsvariablen entdrosselt an Subprozesse.
   - Multi-Role-Betrieb: 6x Coverage Fuzzing, 2x TreeTracer Concolic Invertierung, 1x Static Analysis und 1x Trace-Tx Replayer schöpfen die 112 GiB RAM vollständig aus (26/26 PASS in `tests/test_movy_process_supervision.py`).

2. **Movy- & PARALLAX-Port-Entkopplung (Commit `dd9ab561`):**
   - Port `:9002` bedient den ungepatchten Mainnet-Checkpoint 341905794 auf Node 1.
   - Port `:9005` ist strikt freigehalten und entkoppelt, wodurch Deadlocks zwischen Movy und Parallax-Simulatoren vollständig eliminiert sind.
   - Port `:9006` bedient Node 2 (gepatchte Kontroll-Fork).
   - In [`rust_controller/src/framework_adapters.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs) (Z. 1469–1478) und `scripts/movy_dual_solver_sync_orchestrator.py:479` wird nun primär `SHADOW_PARALLAX_RPC` bzw. `SHADOW_UNPATCHED_FORK_URL` aufgelöst.

3. **Movy, Skry & Pyth Hermes Dependency-Audit:**
   - *Movy Ports:* Movy agiert als reiner Fuzzing-Client und bindet selbst keine TCP-Sockets. Veraltete Zwänge auf Port `:9005` (wie in `scripts/pyth_price_info_reader.py`) wurden bereinigt.
   - *Pyth Hermes VAA:* `movy-fuzz/src/flash.rs` verlangt für `--pyth-vaa-prefix` echte Hex-Strings $\ge 64$ Bytes (128 Zeichen); Platzhalter werden verworfen. Im Offline-Betrieb überbrückt [`/dev/shm/shadow/hydrated_master_snapshot/env.bin`](file:///c:/Users/User/Desktop/Shadow1/config/environments.json) die WAN-Abhängigkeit vollständig.
   - *Skry:* Move-Quelltexte werden direkt via Tree-Sitter analysiert; `--no-llm` / `SKRY_NO_LLM=1` schützt vor interaktiven Terminal-Blockaden.

4. **Befreiung nicht-monetärer technischer Zero-Days (Commit `d25f74ac`):**
   - In [`rust_controller/src/main.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs) (Z. 215–225) wurde die künstliche `> $100` Hürde für rein technische Befunde ($0 Delta, TVL Freeze, DoS/Deadlock, Auth/UpgradeCap Bypass, MoveAbort Differenziale) aufgehoben.
   - Die Funktion `is_sql_e2_ready(...)` schützt MoveAborts und Freezes davor, ungerechtfertigt zu `UNPROVEN` degradiert zu werden.
   - Verifiziert mit 31/31 PASS in [`rust_controller/tests/pkg125_non_monetary_e2_sql_ready_regression.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/tests/pkg125_non_monetary_e2_sql_ready_regression.rs).

5. **Kùzu 117-GB Bloat Lesson & Speicher-Separation:**
   - Analyse der historischen 117-GB Speicherüberlastung auf Node 1 ergab: 166.000 unkompaktierte `CogneeFeedbackNode` Schreibvorgänge in Kùzu.
   - Lösung: Feedback-Events wandern strikt in SQLite [`asi_arch_memory.db`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md).
   - Arbeitsteilung: Kanonische `kuzu_cpg.db` (189k Nodes / 325k Edges) verbleibt auf Node 2; Node 1 operiert über schlanke Arrow-Projektionen (`node2_kuzu_l2_w1_w10.arrow`, 22 MiB).

6. **`CapabilityGuard` & Struct-Filter im PTB-Builder (Commit `10de39b5`):**
   - In [`rust_controller/src/parallax_fork.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs) und [`rust_controller/src/storage_router.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs) implementiert.
   - Schließt nicht aufrufbare Move-Structs (`SUI`, `Pool`, `GlobalConfig`) vor der PTB-Synthese fail-closed aus und verhindert `FunctionNotFound`.
   - Verhindert `InvalidUsageOfPureArg` bei Capability-Referenzen (`&AdminCap`, `&mut Market`), indem diese als Owned Objects statt Pure Bytes serialisiert werden müssen.
   - Schließt historische 4.515 UNPROVEN Queue-Einträge geordnet als `NON_CALLABLE_STRUCT` ab (9/9 PASS in `cargo test --lib parallax_fork`).

7. **Movy Z3 Rlimit/Timeout-Entdrosselung & WAN-GraphQL-Bypass:**
   - Konfigurierbare Z3-Timeouts (`SHADOW_MOVY_SOLVER_TIMEOUT_MS=1000`, `SHADOW_MOVY_SOLVER_COMPLEX_TIMEOUT_MS=3500`) und deterministisches Rlimit (`SHADOW_MOVY_Z3_RLIMIT=12000000`) in `movy-fuzz/src/solver.rs`.
   - Explizite Übergabe von `--epoch` und `--epoch-ms` neben `--checkpoint` eliminiert blockierende WAN-GraphQL-Calls in `utils.rs:68-105`.
   - Orthogonale Frameworks auf bis zu 12 Worker entdrosselt (`SHADOW_MAX_ORTHOGONAL_WORKERS=12`, Timeout 60s in [`scripts/movy_dual_solver_sync_orchestrator.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py)).
   - Pyth Hermes Live-Ingestion mit `HERMES_API_KEY` (Bearer Auth) und Sui GraphQL Telemetrie (`https://graphql.mainnet.sui.io/graphql`, Epoch 1338, 100 MIST Referenzpreis).

---

### § 47.2 Tiefen-Audit: Was an Math-Modellen, Framework-Wiring und Graphen-Speichern fehlt

Dieser Abschnitt legt detailliert die Differenz zwischen konzeptioneller Architektur und realer Implementierung offen:

#### A. Mathematische Modelle
1. **Woodbury Rang-1 Matrix-Inverse Updates:**
   - *Ist-Zustand:* Vollständig implementiert in Python ([`src/sui_audit_workflow/nonlinear_graph_engine.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/nonlinear_graph_engine.py), [`edge_memory/sync_unified_multi_graph.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py)).
   - *Lücke:* In Rust (`rust_controller/`) **vollständig abwesend** (0 Fundstellen). [`crates/graph-projection/src/lib.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/graph-projection/src/lib.rs) stellt lediglich `CsrMatrixF64::matvec` bereit. Schnelle dynamische Rang-1 Matrixinversionen bei topologischen Graph-Mutationen existieren im Controller-Scheduler nicht nativ.
2. **Tropische Max-Plus Algebra $( \max, + )$:**
   - *Ist-Zustand:* In Python (`nonlinear_graph_engine.py`) als algebraisches Modul implementiert.
   - *Lücke:* In Rust existiert `max_plus` lediglich als Tabellen-Identifier im Arrow-Schema, nicht als aktive Rechen-Engine im Scheduler.
3. **Prequential Hedge Calibrator Schleifen-Entkopplung:**
   - *Ist-Zustand:* `PrequentialHedgeCalibrator` ist in [`crates/scheduler/src/lib.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/scheduler/src/lib.rs) implementiert und wird in `rust_controller/src/search_planner.rs:222-224` lokal instanziiert.
   - *Lücke:* Der berechnete Vektor wird lokal verworfen (`let _weights = hedge.update(...)`). Die Gewichte werden **nicht** persistent über Iterationen in `main.rs` zurückgeführt; adaptive Prior-Updates gehen zwischen Durchläufen verloren.
4. **Jetson CUDA 13.2 Echtzeit-Kopplung:**
   - *Ist-Zustand:* Jetson führt [`scripts/ops/run_jetson_29k_cpg_warp_leontief.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/ops/run_jetson_29k_cpg_warp_leontief.py) alle 5 Minuten per Timer aus und erzeugt SHA-256 Quittungen.
   - *Lücke:* Der Rust-Controller besitzt keine direkte CUDA-Bindung via `cudarc`, sondern liest Quittungen asynchron oder nutzt den CPU-Fallback (`leontief_atlas_priors.sbf`).
5. **Arrow 38-Col vs. SBF Streaming:**
   - *Ist-Zustand:* Das 38-Spalten Arrow-Format scheiterte in `mission_filter.rs:2279-2281` an variablen String-Arrays (3 Buffer nötig).
   - *Lücke:* Der Controller weicht stabil auf den Fail-Closed `.sbf` Fallback aus (196 Records, 41 Bytes); vollständiges Streaming über Arrow-IPC im Rust-Parser bleibt umgangen.

#### B. Framework-Verdrahtung & Funktionen
1. **`sui-prover` Flag-Unterdeckung:**
   - *Ist-Zustand:* 24 von 31 Prover-Flags sind ungenutzt (`--functions`, `--explain`, `--split-paths`).
   - *Lücke:* Vollständige Paketanalyse läuft in Timeouts (> 45s); der Prover arbeitet nur stabil bei striktem Modul-Scoping (`--modules ascii`).
2. **Movy Seed-Feedback-Schleife:**
   - *Ist-Zustand:* SMT SAT-Zeugen aus `real_dual_solver_smt_racer.py` (`solver_witnesses.json`) werden generiert.
   - *Lücke:* Die dynamische Live-Injektion in laufende Movy-Worker-Ringbuffer bedarf Neustart- bzw. Datei-Zyklen statt lock-free IPC Ringpuffern.
3. **Revela V1 $\to$ V2 Upgrade Differ:**
   - *Ist-Zustand:* Bytecode-Dekompilierung funktioniert zuverlässig.
   - *Lücke:* Die automatische Erkennung unversionierter Mutationen an Shared Objects (`W2_VERSION_SKEW`) läuft über Offline-Skripte statt über die Online-`ipc_validation_queue`.
4. **Statische-zu-Formale Promotion:**
   - *Ist-Zustand:* Skry (168 Violations) und MoveScanner (831 Treffer) liefern statische Signale.
   - *Lücke:* Die vollautomatische Synthese von MSL-Spezifikationen für `sui-prover` im selben Durchlauf ist noch nicht geschlossen.

#### C. Graphen- & Speicher-Architektur
1. **DuckPGQ Fehlen im Rust Controller:**
   - *Ist-Zustand:* DuckPGQ wird in Python ([`edge_memory/live_graph_analytics_and_sheaf_mutator.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/live_graph_analytics_and_sheaf_mutator.py)) eingesetzt.
   - *Lücke:* `rust_controller/` besitzt keinerlei native C-Bindings zu DuckDB/DuckPGQ.
2. **Kùzu CPG Asymmetrie Node 1 vs. Node 2:**
   - *Ist-Zustand:* Kanonischer CPG-Graph (189k Nodes / 325k Edges) verbleibt auf Node 2; Node 1 nutzt Arrow-Projektionen.
   - *Lücke:* Keine synchrone bidirektionale CPG-Replikation in Echtzeit zwischen den beiden Instanzen.
3. **Neo4j 5.26 Live-Sync:**
   - *Ist-Zustand:* Neo4j läuft stabil auf Node 2 (:7474/:7687).
   - *Lücke:* Die Synchronisation erfolgt periodisch via Python ([`edge_memory/sync_unified_multi_graph.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py)), nicht als transaktionaler Write-Through-Cache.

---

### § 47.3 Verifikations- und Invarianten-Nachweis

| Prüfpunkt | Anforderung | Verifizierter Ist-Stand | Status |
| :--- | :--- | :--- | :--- |
| **`F-27` / `F-28` Crate-Invariante** | `bound_local_crates_count() == 28` | Exakt 28 Crates gebunden, `pub mod monitor;` intakt | **BESTÄTIGT (OK)** |
| **Datenbank-Resets** | 0 DB-Resets | Keine Datenbanken zurückgesetzt oder ausgehängt | **BESTÄTIGT (OK)** |
| **Swarm-Schutz** | 0 Swarm-Kills | Kein Agent gekillt, alle im Status `waiting` | **BESTÄTIGT (OK)** |
| **Nicht-monetäre E2/E3 Härtung** | Beseitigung >$100 Schranke | `pkg125_non_monetary_e2_sql_ready_regression.rs` (31/31 PASS) | **BESTÄTIGT (OK)** |
| **Dual-GCP Frankfurt Rollout** | Commit `d25f74ac` live | Node 1 & Node 2 auf `d25f74ac`, Overwatch `ONLINE_OVERALL_OK` | **BESTÄTIGT (OK)** |


<a id="cap32-cap40-umsetzung-und-nachweise"></a>
## CAP32 bis CAP40 im Implementierungsplan

Die [gemeinsame Systemzeichnung im 00-Master](docs/00-MASTER-ARCHITECTURE-PLAN.md#cap32-cap40-systemansicht) verbindet Graphspeicher, numerische Auswertung, Rust und Python, Framework-Verträge und Gedächtnis. Die Detailzeichnungen und jeweiligen Voraussetzungen stehen in den CAPs.

| Kapitel | Detailquelle | Mermaid-Blöcke |
|---|---|---:|
| CAP32 | [Graphspeicher, Arrow-IPC und Gedächtnis](docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md) | 1 |
| CAP33 | [Framework-Verträge, Crates und Cloud-Parität](docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md) | 1 |
| CAP34 | [Leontief, Knowdit und Domänenwissen](docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md) | 1 |
| CAP35 | [Rust-Controller und Python-Schnittstellen](docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md) | 1 |
| CAP36 | [Validierung und Fehlalarmkontrollen](docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md) | 1 |
| CAP37 | [Worktrees, Index und CI](docs/plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md) | 1 |
| CAP38 | [Mehrknotenbetrieb, WAL und adaptive Zustände](docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md) | 2 |
| CAP39 | [Empfangsbelege und Ausführung auf mehreren Knoten](docs/plans/sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md) | 3 |
| CAP40 | [Graphparität, Telemetrie und numerische Rückkopplung](docs/plans/sections/CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md) | 3 |

| Zu prüfender Übergang | Passende CAPs | Beleg für die defensive Referenzprüfung |
|---|---|---|
| Referenzdaten bis zur abfragbaren Graphprojektion | CAP32, CAP34, CAP38 | Quelle und Revision, IDs, Kantentypen, Schema und Readback |
| Numerische Ausgabe bis zum Controller | CAP34, CAP35, CAP39, CAP40 | Generation und Prüfsumme, Lesergebnis sowie separat gemessene Änderung der Auswahl |
| Framework-Vertrag bis zum gespeicherten Testergebnis | CAP33, CAP35, CAP36 | Version, Eingabevertrag, semantisches Testergebnis, gespeicherte ID und Herkunft |
| Ergebnis bis zum Gedächtnis und dessen späterer Verwendung | CAP32, CAP36, CAP38, CAP40 | Episode und Provenienz gemeinsam lesen. Einen späteren Abruf über dieselbe ID belegen. |
| Entwicklung bis zur beobachteten Laufzeit | CAP37, CAP39 | Git-Revision, CI-Artefakt, Zielumgebung und Readback getrennt nachweisen |

Der bisherige Jetson-Empfangsbeleg dokumentiert passende Priors. Für vollständige Abnahme zählt die durchgängige Rückverfolgung eines eigenen bekannten Regressionsfalls vom Referenzdatensatz bis zur gespeicherten Episode samt Wiederverwendung.

### Welche Detailteile zu einer Architekturfrage gehören

| Frage | Abschnitte im Implementierungsplan und im entsprechenden CAP |
|---|---|
| Welcher Graph speichert Daten, und welcher Leser verwendet sie? | 32.1–32.3 für Speicherrollen, Schemata und Arrow/SBF/WAL. 35.2–35.4 für Rust-Aufrufer und Python-Komponenten. |
| Wo ist die Modellrechnung mit dem Datenbestand verbunden? | 34.1–34.5 für Modellgrundlagen, Domänenquellen, Hardwarebudget, Zeichnung und datierten Lauf. 39.3 für die Zuordnung einer Ausgabe zu ihrer Generation. |
| Wie werden Framework-Vertrag und fachliche Abnahme getrennt geprüft? | 33.1–33.4 für Framework-Rollen und Schnittstellen. 36.1–36.4 für Validierungsgrenzen und Fehlalarmkontrollen. |
| Wie werden Entwicklungsstand, Umgebung und Betriebsbeleg zugeordnet? | 37.1–37.5 für Worktrees und CI. 38.1–38.3 für Topologie und Speicherschnittstellen. 39.1–39.3 und 40.3–40.4 für Laufbelege, Telemetrie und Datenparität. |

## Architekturquellen gezielt abfragen

Der Planindex enthält Fundstellen, keine vollständigen Dokumenttexte. CI erzeugt ihn aus dem geprüften Commit. Er führt pro Datei den Inhalts-Hash, bei Markdown den Abschnittspfad und die Zeilen sowie bei den Architektur- und Status-JSONs die Strukturzeiger. Über Fundstelle und Revision lässt sich der gewünschte Abschnitt aus Git lesen. Der Worktree-Modus erfasst lokale Entwürfe mit eigenem Herkunftsmerkmal.

Für Cloud-Projektsuche eignet sich derselbe Index als Quellenregister. Freigegebene Entwicklungsdokumente werden abschnittsweise verarbeitet und mit Revision, Pfad, Zeilenbereich und Hash abgelegt. So bleiben die Rücksprungziele in Git stabil, und ein Editor kann mit einer kurzen Trefferliste arbeiten.


### Abgleich der CAP-Verträge mit vorhandenen Beobachtungen

| Vertrag | Beobachtung im Projekt | Fehlender Betriebsnachweis |
|---|---|---|
| CAP32 und CAP38, Graphspeicher bis zur abfragbaren Projektion | Der Laptop-Readback bestätigte gleiche PGQ-Tabellen in DuckDB und SQLite. Der [GCP-Readback vom 8. Dezember](artifacts/inventory_checks/full_gcp_runtime_20261208.json) meldete zugleich null AST/CFG/CPG-Fakten in der sichtbaren Zusammenfassung. | Ein Leserbeleg derselben Graphgeneration auf dem GCP-Knoten, einschließlich Schema und Faktentypen. |
| CAP33, CAP35 und CAP36, Framework-Vertrag und fachliche Abnahme | Der [Framework-Lauf vom 13. November](docs/reports/live-framework-batch-2026-11-13/README.md) dokumentiert Ausführung und Graph-Export. Der [Dezember-Readback](artifacts/inventory_checks/runtime_live_20261208.json) meldet beim geprüften Skry-Aufruf keine Regeldateien im Arbeitsverzeichnis. | Fazit pro installiertem Adapter anhand eigener Referenzfälle, tatsächlicher Toolversion, semantischem Verdict und gespeichertem Resultat. |
| CAP34 und CAP39, Jetson-Ausgabe bis zur Rust-Auswahl | Der [Empfangsbeleg](artifacts/pkg84_89_receipts/pkg89_independent_verification.json) dokumentiert Checkpoint, Generation und Hash. Der [Controller](rust_controller/src/main.rs) zählt mit `missions_rescored` passende Eingaben vor der Auswahl. | Eine zuordenbare Entscheidung mit einem Vorher-/Nachher-Wert für genau diese Generation. |
| CAP32 und CAP36, gespeicherte Erfahrung und späterer Abruf | Der [Korpus- und Speicherbericht](artifacts/inventory_checks/domain_373k_feedback_report.json) vermerkt 5.418 lokale Sophia-Episoden und eine leere Provenienztabelle. Der [Python-Speicher](edge_memory/sophia_episodic_memory.py) definiert die Provenienztabelle und einen Reader. | Eine nachweisbar gemeinsam gespeicherte Episode und Provenienz mit demselben Schlüssel im späteren Recall. |
| CAP37, Quellenstand und CI | Der [Indexgenerator](scripts/indexing/build_plan_sections.py) erzeugt Fundstellen aus Git und eine separat markierte Worktree-Vorschau. Der [Workflow](.github/workflows/shadow-clean-index.yml) erzeugt das Git-Artefakt. | Ein veröffentlichter GitHub-Lauf mit Indexartefakt für genau die Revision dieser Dokumentationsänderung. |

Die Befunde in dieser Tabelle stammen aus datierten Berichten und dem jeweils geprüften Quellstand. Sie werden bei einem neuen Betriebsnachweis anhand von Host, Revision und Artefakt aktualisiert.


## Kapitel 48: v23.2 4-Node Live-Aktivierung, Cloud-NAT-Parität & Math/Graph-Abschlüsse (2026-12-13)

Dieses Kapitel dokumentiert die operative Umsetzung und Verifikation der **v23.2 4-Knoten-Live-Topologie** auf Commit `45198926` und **löst ausdrücklich** die historischen Knotenstände aus `CAP38–CAP44` (`40.90.237.97`, `shadow-spot-control` in `project-6edb9a2f-24f9-4dec-a8c`, `instance-20261210-151437` in `shadow1-517117`) ab.

### § 48.1 Aktive 4-Knoten-Topologie & Ablösung historischer Instanzen

1. **Azure Heavy Node (`shadow-azure-worker`, `20.55.83.42`, `rg-ersinb-6722`, `eastus`):** `Standard_E8ds_v4` (8 vCPU / 64 GiB RAM / 295 GB NVMe), `4/4` aktive systemd-Units (`shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-formal-worker`, `shadow-prometheus-exporter`), Controller `sha256: 501bee61...`, Movy `sha256: c6f7cff4...`.
2. **GCP POC Primary Node (`shadow-spot-recovery`, `cs-poc-ztew0bop6s0tpsplajemt7d`, `europe-west3-a`):** `n2-custom-12-114688-ext` (12 vCPU / 112 GiB RAM / 200 GB `/srv/shadow`), Cloud NAT `shadow-poc-nat`, `4/4` ungedrosselte systemd-Units aktiv, Controller `sha256: 1356c367...`, verifizierte SSH-Bridge nach Azure `20.55.83.42`.
3. **GCP Secondary Worker (`shadow-gcp-worker`, `groovy-camera-517513-i1`, `europe-west3-b`):** `n2-highmem-8` (8 vCPU / 64 GiB RAM), Cloud NAT `shadow-nat`.
4. **Edge Jetson Orin (`192.168.178.36`):** CUDA 13.2 8-Op cuSPARSE, `196` Priors (Checkpoint `341905794`) nach Azure synchronisiert.
5. **Historische Ablösung (`SUSPENDED_HISTORICAL`):** `40.90.237.97` (deallokiertes Archiv), `shadow-spot-control` (`project-6edb9a2f-24f9-4dec-a8c`) und `instance-20261210-151437` (`shadow1-517117`) sind als `SUSPENDED_HISTORICAL` markiert.

### § 48.2 Ausführungs-, Graph- und Math-Abschlüsse

- **Execution & Forks:** `19` aktive gepatchte `--flash-wrapper` Movy-Worker (`sha256: 79052ce3...`), geseedete `:9002/:9006` Pyth `149B` BCS-Feeds.
- **Graph, Memory & Elastic Cloud POC:** `37,522`-AstNode Kùzu CPG, `14,482`-Row Kùzu L2 Arrow, Neo4j 5.26 (`neo4j_updated=true`), Sophia `5,438+` Episoden, Elastic Cloud POC (`10,314` Docs via `scripts/indexing/index_shadow_to_elasticsearch.py`, Marketplace-Order `orders/26aadfd0-f776-4f0e-9251-8ada75c022b3`).
- **Math-Abschlüsse:** Woodbury Rank-1 (`woodbury_rank1_leontief_update`), Max-Plus (`max_plus_critical_path`), `PrequentialHedge`, Atlas Version-Interval und In-VM Leontief.

```mermaid
flowchart TD
    Jetson["Jetson Orin 192.168.178.36 (196 Priors CP 341905794)"] -->|"Sync"| Azure["shadow-azure-worker 20.55.83.42 (64 GiB, 4/4 Units)"]
    Azure <-->|"SSH Bridge"| GcpPoc["shadow-spot-recovery (112 GiB, shadow-poc-nat, 4/4 Units)"]
    GcpPoc -->|"Worker Offload"| GcpSec["shadow-gcp-worker (64 GiB, shadow-nat)"]
    Azure -->|"19 Patched Movy Workers (79052ce3)"| Forks["PARALLAX :9002/:9006 Pyth 149B BCS"]
    Forks -->|"37,522 AstNodes / 14,482 L2 Rows"| Stores["Kuzu CPG/L2 + Neo4j 5.26 + Sophia 5,438+"]
    Stores -->|"Woodbury Rank-1, Max-Plus, PrequentialHedge, Atlas, In-VM Leontief"| Elastic["Elastic Cloud POC (10,314 Docs)"]
```


## Kapitel 49: PKG-126 / v23.3 Wave-1 Abschluss (`f1ccc6cb`) & ehrliche Cross-Board-Abgrenzung (2026-12-13)

Dieses Kapitel dokumentiert die Wave-1-Änderungen auf Commit `f1ccc6cb` (`132/132` Rust-Lib-Tests, `10/10` `graph-projection`, `4/4` Movy-Subcommand-Tests, `1/1` Mermaid-Linter, `gitops_guard.py` 28 Crates OK).

### § 49.1 Technische Abschlüsse auf `f1ccc6cb`

1. **Movy-Orchestrierung:** `10/10` Movy-Subcommands, `-t/--trace` CLI-Korrektur und Behebung der `exit=2` (`Movy_Fuzzer`) sowie `exit=101` (`Movy_Concolic`) Fehlerpfade.
2. **Adapter & Version-Skew:** `10` verdrahtete `crates_movy_adapted`-Aufrufer und Online-Integration von `W2_VERSION_SKEW`.
3. **Math & CI:** Eisenberg-Noe und Supra-DIIM nativ in Rust ergänzt; repo-weiter Mermaid-Linter (`tests/test_mermaid_docs_lint.py`) aktiv.

### § 49.2 Ehrliche Aufteilung der 9 Cross-Board-Punkte

- **Geschlossen in `f1ccc6cb`:** `W2_VERSION_SKEW`, Eisenberg-Noe & Supra-DIIM, Movy `10/10` / `-t/--trace` / `exit=2` & `exit=101`, Mermaid-Linter.
- **Offen / extern gebunden:** DuckDB/DuckPGQ-C-Bindings in `rust_controller/`, lock-freier Movy-Seed-Ringbuffer, Same-Cycle-MSL-Synthese, `.mv`-Bytecode-zu-SMT-Lifter, `sui-prover` Vollpaket-Timeout (`>45s`), externe Binaries (`ReX`, `cvlm`, Windows-`sui`-CLI, `movy-aptos`-Stub) und bidirektionale Kùzu/Neo4j-Write-Through-Synchronisation.

```mermaid
flowchart TD
    Commit["f1ccc6cb Wave 1"] --> MovyFix["10/10 Movy + -t/--trace + exit 2/101 Fix"]
    Commit --> Callers["10 crates_movy_adapted Callers + W2_VERSION_SKEW"]
    Commit --> RustMath["Eisenberg-Noe + Supra-DIIM + Mermaid Linter"]
```


## Kapitel 50: PKG-128 / SHADOW v25.0 — Dual-Azure Spot-SSD, 9-DB-Memory, Foundry IQ & OpenClaw-Nodes (2026-12-20)

Streng additives Kapitel für `PKG-128` (`STAGE-24`, `SHADOW v25.0`). Querverweise: [`STAGE-24`](docs/plans/stages/STAGE-24-PKG-128-v25-0-dual-azure-spot-ssd-iq-openclaw.md) und [`docs/BACKUP_AND_GRAPH_LOCATIONS_20261220.md`](docs/BACKUP_AND_GRAPH_LOCATIONS_20261220.md).

### § 50.1 4-Knoten- & 9-Datenbank-Architektur

```mermaid
flowchart LR
    N1["Node 1: shadow-azure-primary (20.91.202.61, swedencentral, Spot Deallocate, 128G+256G+256G SSD)"] -->|"10 Movy (6x sui fuzz + 9 Non-Fuzz), PARALLAX :9002, Pyth 149B"| DB["9 DBs: Neo4j, Cognee, Sophia, Kuzu CPG 452k, Kuzu Mem/L2, DuckDB/DuckPGQ, PUMA/Atlas, Cosmos DB, Foundry IQ + Work IQ"]
    N2["Node 2: gcp-spot-recovery (48.217.232.252, eastus, E8ds_v4 8vCPU/64GiB)"] -->|"0x fuzz, 9 Non-Fuzz Movy, Revela 625+, Skry 37, MoveScanner 6-IR, 4x sui-prover, PARALLAX :9002/:9006"| DB
    N3["Node 3: Jetson Orin (192.168.178.36)"] -->|"CUDA 13.2 Leontief/UCB1 Push"| N1
    N4["Node 4: Netzwerk-PC (192.168.178.41)"] -->|"Neo4j :7687, Holo-VSA & Archiv-Graphen"| N2
```

- **Node 1 (`shadow-azure-primary`, `20.91.202.61`):** `Azure subscription 1` (`0783ba1b-973f-4a99-aede-3fb021c85285`, RG `shadow2222`, `swedencentral`), Spot-Priority (`evictionPolicy=Deallocate`), entkoppelte persistente Managed SSDs (`deleteOption=Detach`: `128 GB` Boot + `256 GB` `disk-shadow-recovery-data` mit `200 GB` GCP-Spot-SSD-Image `033d4688...` & `resize2fs` auf `/srv/shadow` + `256 GB` `disk-shadow-recovery-worker` auf `/mnt/shadow-expansion`), `SHADOW_NODE_ROLE=azure_primary_multirole`.
- **Node 2 (`gcp-spot-recovery`, `48.217.232.252`):** `Azure subscription` (`2e679eef-e7ea-4de6-a5b5-bf30e06acca9`, RG `AZURE-SIGNUP-RG`, `eastus`, `Standard_E8ds_v4` `8 vCPU / 64 GiB`), `SHADOW_NODE_ROLE=azure_heavy_verifier` (`0x movy sui fuzz`, alle 9 Non-Fuzz-Movy-Subcommands aktiv, Revela `625+` & V1->V2 `W2_VERSION_SKEW`, Skry `37` Regeln, MoveScanner `6-IR`, Knowdit->Neo4j `:7687`, `4x sui-prover`/Boogie/Z3/cvc5, PARALLAX `:9002/:9006`).
- **Node 3 (`Jetson Orin`, `or@192.168.178.36`):** CUDA 13.2 8-Operator Leontief + UCB1 Push.
- **Node 4 (`Netzwerk-PC`, `ff@192.168.178.41`):** Linux Neo4j `:7687`, Holo-VSA & Archiv-Graphen (`0` Last auf Windows-Steuerlaptop; GCP `cs-poc-ztew0bop6s0tpsplajemt7d` = Billing-geschützte Snapshot-Referenz).
- **DevOps, OpenClaw-Nodes & Telemetrie:** Headless `openclaw-node.service` auf beiden VMs -> Gateway `:18789` (Reverse-SSH), `AzureMonitorLinuxAgent` -> Log Analytics (`log-shadowsdsd-vnseyws44exd2` / `DefaultWorkspace-...-EUS`) & App Insights (`appi-shadowsdsd-3827` / `shadiw`), Prometheus `:9101`, `gh` CLI, `sonarqube-cli` (`SHADOWBASAR_Shadow1` PR `#3`) & Self-Hosted GitHub CI Runner.

### § 50.2 Ehrliche Evidenztrennung

- `source` vs. `CI` vs. `VM runtime` strikt getrennt.
- **`E2=0`, `E3=0`, `full_loop_accepted=false`** bis zum unabhängigen Live-Witness.

---

## Kapitel 51 — SHADOW v25.1 (PKG-129): Vollständige Framework-Wiederherstellung, Live-Graphen, Telemetrie, Cosmos DB & Foundry IQ (2026-12-20)

Streng additives Kapitel für `PKG-129` (`SHADOW v25.1`, Basis `HEAD 7c29de0d`, `F-27`/`F-28`: `0` DB-Resets, `0` Agenten-Kills, `0` Secrets).

- **WP-1 (`#397`):** `revela` (`1.0.0`), `move-scanner` (+ `knowdit`, `MoveScanner`), `skry` (`/opt/shadow/tools/skry`, `move.so`, `/srv/shadow/venvs/skry-py312`) aus `shadow-spot-recovery-boot-50G-20261220.img.zst` (`ro,noload,loop`) auf VM1 (`20.91.202.61`) & VM2 (`48.217.232.252`) installiert; `journalctl -u 'shadow-*' -p err` = `-- No entries --`.
- **WP-2 (`#387`, `#393`, `#396`):** VM2 Neo4j `5.26` auf `/srv/shadow/prod/prod/data/neo4j` (`522M`, `:7474/:7687`, Backup `/etc/neo4j/neo4j.conf.bak_pkg129`); `helix_graph_vector.sqlite3` (`380` Zeilen beide VMs); `shadow_pgq.duckdb` (`450.329` VM1 / `76.589` VM2), `shadow_duckpgq_lake.duckdb` (`1.936` beide), `asi_arch_memory.db` (`22.181` VM1 / `22.303` VM2), `kuzu_l2_w1_w10.arrow` (`14.474` beide); copy-only `kuzu_cpg_v25.db` (`60` Tabellen + `1.616` L2-Arrow-Zeilen) auf VM2 mit `kuzu 0.22.3` (Originale unangetastet). *Offen:* Neo4j-Auth-Mismatch in `shadow-env`, VM2 Move-Corpus (`14` `.move`-Dateien).
- **WP-3 (`#388`, `#392`):** VM1 `6x movy sui fuzz` aktiv, VM2 `0x movy sui fuzz` (`39c2c0fe`-Invariante); VM2 `movy_analysis.sqlite3` (`204.800 B`, `30` Tabellen, `15` Contracts, `89` Funktionen, `127` Calls); VM1 `/srv/shadow/ref/move_targets` Ownership auf `azureuser`; Live `[ExecutionEvent]`, `[BanditPolicy §12.6]`, `[DualGraphFeedback]`, `[ClosedLoopReceipt]` in `journalctl`.
- **WP-4 (`#390`):** `shadow-prometheus-exporter.service` (`:9101/metrics` HTTP `200`) auf beiden VMs `active`; Jetson `shadow-jetson-leontief.timer` aktiv (`push-azure.conf` zeigt noch auf `20.55.83.42` + Pubkey-Auth offen); LAN-PC (`192.168.178.41`, `143G` frei, Docker `:17687` + `cognee-1` healthy); Azure Monitor erfordert interaktive Owner-MFA (`AADSTS50076`).
- **WP-5 (`#395`):** Cosmos DB `cosmosdbshadow22220783ba` (`agent-memory`: `plan_chunks=1.804`, `spanner_cymbal_graph=1.850`, `bq_asi_arch=82`); Foundry `ersin-0014-resource` -> `aisearchshadow22220783ba` (`CognitiveSearch`, `authType: AAD`); Elastic-Bulk-Artefakt (`11.111` Docs auf `7c29de0d`, nicht gestagt; Push braucht `ELASTIC_*` / MFA auf KeyVault `dsdsd`).
- **Evidenzgrenze:** **`E2=0`, `E3=0`, `full_loop_accepted=false`**.

---

## Kapitel 52 — SHADOW v25.2 (PKG-129B): Dual-Azure Topologie-Hygiene, SSOT-Synchronisation & Helium Medium (2026-12-20)

Streng additives Kapitel für `PKG-129B` (`SHADOW v25.2`, Basis `HEAD 30768d37`, `F-27`/`F-28`: `0` DB-Resets, `0` Agenten-Kills, `0` Löschungen, `bound_local_crates_count() == 28` + `pub mod monitor;`).

- **Aktive Dual-Azure-Topologie (`v25.2`):** Primary `shadow-azure-primary` (`20.91.202.61`, `swedencentral`), Heavy Verifier `gcp-spot-recovery` (`48.217.232.252`, `eastus`), Jetson (`192.168.178.36`), LAN-PC (`192.168.178.41`); historisch deallokiert: `20.55.83.42`, `40.90.237.97`.
- **SSOT- & Memory-Hygiene:** `37` Member-Memory-JSONs (`docs/memory/members/*.json`) mit `active_topology_v25_2` versehen und alte aktive Zieladressen bereinigt; `docs/00-NAVIGATION-HUB.md`, `config/environments.json`, `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`, `docs/00-MASTER-INDEX.json`, `docs/progress.json` und `docs/coordination.json` synchronisiert; `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` neu generiert.
- **Lokale Verifikations-Gates:** `gitops_guard.py check-protection`, `run_navigation_and_index_checks.py`, `pytest tests/test_movy_multi_role_subcommands.py -q`, `sonar analyze secrets` (`0` Secrets), `python -m json.tool` auf allen geänderten JSONs.
- **Commit-Disziplin:** Kein lokaler Commit vor Bestätigung aller 3 VM-Worker durch `@coordinator`.
- **Evidenzgrenze:** **`E2=0`, `E3=0`, `full_loop_accepted=false`**.

---

## Kapitel 53 — SHADOW v25.3 (PKG-130): Kontinuierliches Movy, Event-Trigger, 4x Sui-Prover/CVL, 78/78 BQ-Tabellen & Jetson CUDA 13.2 (2026-12-20)

Streng additives Kapitel für `PKG-130` (`SHADOW v25.3`, Basis `HEAD 332c5330`, `F-27`/`F-28`: `0` DB-Resets, `0` Agenten-Kills, `0` Löschungen, `bound_local_crates_count() == 28` + `pub mod monitor;`).

- **Komponente 1 (VM1 `20.91.202.61`, `#427`):** `332c5330` + Controller rebuild (`1m23s`), `kuzu_cpg_v25_full.db` (`60` Tab.), `LockedDegraded=0`; `shadow-movy-orchestrator` `KillMode=process --daemon` (`NRestarts=0`, `6` kontinuierliche PIDs `+139s` wachsende Execs/RSS, `~2.6 GiB` Movy-RSS, `13/50 GiB` RAM); `61` 2025/2026-Oracles + `shadow-vm1-event-trigger.service` (`last_latency_ms=0.005`).
- **Komponente 2 (PARALLAX `#429`):** `/usr/local/bin/sui-fork-real` beide VMs, `27/27` `grpc_hydration_receipt.json`, `seed_manifest.json` (`48` Objekte), Pyth `149B` + `7/7` Paketobjekte (`0 NOT_FOUND`). Repo-Fix `scripts/ops/verify_e2_ptb_on_parallax_9005.py`: **`NOT_RUN`-Guard** schützt `VERIFIED_E2` vor `IntegrityError` (`22 passed` lokal).
- **Komponente 3 (VM2 `48.217.232.252`, `#430`):** `332c5330` + Controller rebuild (`2m00s`, `0x movy sui fuzz`), `cargo-fuzz 0.13.2`; `cvl-move-proto` (`30` Module) in `42` Companion-Specs; `4x` parallele `sui-prover 1.5.3` Boogie-Gegenbeispiele (`7.5–14.0s`) + `Z3 4.13.4`/`cvc5 1.4.2` (`grounded_sat_total=3448`, `14` `.bcs`-Seeds); `Revela` (`196` `.move`) + `v7` (`194` `.asm`) + `Skry 37` + `MoveScanner 6-IR`; `inotifywait` `shadow-vm2-event-trigger.service` (`14/61 GiB` RAM).
- **Komponente 4 (Jetson/Neo4j/BQ `#431`):** Jetson `cuda_13_2_cusparse_fp64` (`9.21ms`, `5/5` Guards, `0/SUCCESS` Direkt-rsync VM1+VM2); Neo4j `5.26.35` RAM-Pinning (`8.5 GiB` VM1 / `10.5 GiB` VM2, `17.183` Knoten / `770` Kanten, `AUTH_OK=1`, `UNAUTHORIZED_AFTER_FIX=0`); `shadow_pgq.duckdb` **`78/78` volle BQ-Tabellen (`823.019` Zeilen, `65M`)** identisch VM1 & VM2.
- **Evidenzgrenze:** **`E2=0`, `E3=0`, `full_loop_accepted=false`**.

---

## Kapitel 54 — SHADOW v25.4 (PKG-131): 4-Node Active Compute, 12x Movy, Momentum/Walrus & Closed Graph→Framework Feedback Loop (2026-12-20)

Streng additives Kapitel für `PKG-131` (`SHADOW v25.4`, Basis `HEAD 7ca73e98`, `F-27`/`F-28`: `0` DB-Resets, `0` Agenten-Kills, `0` Löschungen, `bound_local_crates_count() == 28` + `pub mod monitor;`). Details: [`STAGE-25`](docs/plans/stages/STAGE-25-PKG-130-131-v25-4-dual-azure-12movy-graphs-feedback.md).

- **4-Node Active Compute (0 Last auf lokalem Windows-Laptop):**
  - **VM1 (`20.91.202.61`, `Standard_E8ds_v6`, `251+251 GB` SSDs):** `12` live non-defunct `movy sui fuzz` (`0` `<defunct>`, `17+ GiB` aktiv / `54+ GiB` cached), `shadow-movy-nonfuzz-rotator.timer` (`5m`: `static-analysis` `45K`, `replay-seed -t`, `fuzz-one -t`, `call-graph`, `type-graph`), `shadow-vm1-event-trigger.service` (`0.005 ms`), PARALLAX `:9002/:9006`, Neo4j `8.5 GiB` (`17.183` Knoten), `78/78` BQ DuckDB (`823.019` Zeilen), `5` Knowledge Stores, `cargo-fuzz`.
  - **VM2 (`48.217.232.252`, `Standard_E8ds_v4`, `393 GB` SSD):** `0x movy sui fuzz`, `4x` `sui-prover 1.5.3` + `Boogie 3.5.8` + `cvl-move-proto` (`4/4` real Specs `Verification successful`, `39` synthetische quarantäniert), `Z3 4.13.4` + `cvc5 1.4.2` (`143` `.smt2`, `3.448` SAT → `.bcs`-Seeds), `Revela 1.0.0` + `v7` (`473` `.mv` inkl. **`momentum`** `31` & **`walrus`** `32`), `Skry 37`, `MoveScanner 6-IR`, `Knowdit -> Neo4j` (`10.5 GiB`, `17.184` Knoten, `0` Auth-Fehler), `shadow-ptb-verifier` (`23/23` Pytests PASS), `inotifywait` Trigger.
  - **Jetson Orin (`or@192.168.178.36`, CUDA `13.2` `sm_87`):** Direkter SSH/rsync zu VM1 & VM2, `cuda_13_2_cusparse_fp64` (`9.21 ms`, `5/5` Guards PASS, `ExecMainStatus=0`).
  - **Linux Netzwerk-PC (`ff@192.168.178.41`, `143 GB` frei):** Direkt TCP `:22` zu VM1 & VM2, Docker `:17687` + `cognee-1` + `:18011` healthy.
- **Closed Graph→Framework Feedback Loop:** `src/sui_audit_workflow/` (`26` Module) + `edge_memory/` (`12` Module, `kuzu_cpg_engine.py` `119.077`/`175.008`) koppeln via `shadow-vm-bridge-sync.sh` (`60s` + `<1s` Event-Trigger) & `/srv/shadow/prod/ipc` → `dual_graph_state.json`, `asi_arch_memory.db` (Sophia III + TOKI), `cognee_feedback.json`, `leontief_atlas_priors.arrow` → `--privilege-functions` (`top_y`), `--include-functions` (`top_x`), `--extra-sources` & UCB1/4D MAP-Elites.
- **Evidenzgrenze:** **`E2=0`, `E3=0`, `full_loop_accepted=false`**.

---

## Kapitel 55 — SHADOW v26.0 (PKG-132): 8-Glieder-Schließung über 4 Knoten, Tier-A HelixDB/PUMA-Leser, Skry/Revela-v7 & Live PARALLAX Digest-Attestation (2026-12-21)

Streng additives Kapitel für `PKG-132` (`SHADOW v26.0`, Basis `HEAD 165f80bf`, `F-27`/`F-28`: `0` DB-Resets, `0` Agenten-Kills, `0` Löschungen, `bound_local_crates_count() == 28` + `pub mod monitor;`). Details: [`STAGE-26`](docs/plans/stages/STAGE-26-PKG-132-v26-0-4node-8link-closure.md).

- **WP-1 (`#460`):** VM1 IPC vereinheitlicht (`/mnt/shadow-expansion/shadow_ipc -> /srv/shadow/prod/ipc`), `621` `smt_vm2_*.bcs`-Seeds in Movy-Korpora injiziert (`12` `movy sui fuzz` erhalten, `bolt-2245 = 0`), `pyth_hermes_vaa_refresher.py` (`ONCHAIN_PYTH_PRICE_INFO`, `12` Feeds).
- **WP-2 & WP-7 (`#462`, `#467`, `#468`):** `shadow_multi_graph_feedback_daemon.py` & `leontief_ucb_loop.py` schreiben HelixDB (`279` Nodes), Graphnosis (`178` Nodes), PUMA (`64` Regeln), DuckPGQ (`212` Sink-Distanzen) & `leontief_atlas_priors.arrow` (`770×38` `ARROW_OK`) live (`2026-12-21`) + Single-Writer `kuzu_l2_w1_w10.arrow` (`14.583` Zeilen, `skry_edges_count=92`, `static_facts_count=109`) + `shadow_vm_bridge_sync.sh` SQLite `.backup()` / `INSERT OR IGNORE` Union-Merge (`179` `STATIC-%` Queue-Zeilen erhalten).
- **WP-3 (`#463`):** `vm2_static_decompile_loop.py` parst Skry `violations` nach AST-Preamble (`rc=1`, `sources/` + `revela_decompiled/`) und disassembliert alle Move-v7-Module im isolierten Temp-Root (`41/41` v7 `.asm` + `252/252` v6 `.move` = `293/293`, `0` Fehler, `knowdit_neo4j="OK"`).
- **WP-4 (`#469`):** `verify_e2_ptb_on_parallax_9005.py` & `seed_and_attest_parallax_control_9006.py` ersetzen hardcoded `distinct_patched_state = False` durch `verify_live_patched_control_digest()` (Live-gRPC-`GetObject` Bytecode-SHA-256 + `0xA11CEB0B` + Live-`initial_shared_version`; `27/27` Pytests PASS, `could_not_find_referenced_object_count=0`, ehrlich fail-closed `IDENTICAL_LIVE_DIGEST`).
- **WP-5 (`#470`):** `rust_controller` quarantäniert `MODEL_SPEC` in `tmp_prover/model_specs_quarantine/`, löst echte `.mv`-Bytecodes (`0xA11CEB0B`) für Gate A R1 auf und liest HelixDB (`hdc_hv64`) & PUMA (`move_rules.metta`) als Tier-A-Quellen.
- **WP-6A & Jetson (`#461`):** LAN-PC `ff@192.168.178.41` `lanpc_graph_mirror_sync.sh` (`10m` Cron, `exit 0`, Neo4j `:17687` `MERGE ok`, `0` Laptop-Last); Jetson `push-azure.conf` mit `ExecStartPost=-/usr/bin/rsync` (`0/SUCCESS` nach VM2; VM1 SSH-Banner-Timeout dokumentiert).
- **Evidenzgrenze:** **`E2=0`, `E3=0`, `full_loop_accepted=false`**.
---

<a id="kapitel-56-shadow-v29-1-pkg157-parity-20261227"></a>
## Kapitel 56 — SHADOW v29.1 (`PKG-157`): Voll-Parität mit `00-MASTER §61–§62`, `Rxsb8Y6juf4L`-Super-Arm-Matrix, Eckhardt-Lee/Kopula-Rechnung, Zero-JSON Event-Mermaid (#23) & Bewiesene Live-Lücken (`2026-12-27`)

Streng additives Kapitel (`F-27`/`F-28`: `0` DB-Resets, `0` Agenten-Kills, `0` gelöschte Zeilen, `bound_local_crates_count() == 28` + `pub mod monitor;`). Alle `22` bisherigen Mermaid-Diagramme sowie die essenziellen Kernabschnitte (`§9.2–§9.4`, `§12.1–§12.6`, `§13.4`, `§17.4`, `§31.1–§31.2`, `§34.1`) wurden in [`docs/00-MASTER-ARCHITECTURE-PLAN.md §61`](docs/00-MASTER-ARCHITECTURE-PLAN.md#section-61-full-implementation-plan-consolidation-20261227) vollständig überführt.

## 2. Mathematische Wahrscheinlichkeits- & Kombinations-Rechnung (live berechnet mit `unified_math_prob_core.py`)

### 2.1 Warum Einzel-Tools scheitern und orthogonale Kombinationen gewinnen (Eckhardt-Lee Ensemble-Recall)

Live berechnet über `compute_eckhardt_lee_ensemble_recall` (80-Punkt-Gauss-Hermite-Quadratur):

| Kombinations-Stufe | Werkzeuge in Kombination | Fehler-Korrelation $\rho$ | Struktureller Recall | Übersehene Bugs (Miss-Rate) | Bewertung |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Stufe A (Einzel-Tool)** | Nur `Movy Fuzz` allein | `0,00` | **`62,00 %`** | `38,00 %` | Zu blind an 256-Bit-Guards ($x \ge 2^{192}$) |
| **Stufe B (Korreliert)** | `Skry` + `MoveScanner` (beide statisch) | `0,65` | **`81,96 %`** | `18,04 %` | Hohe Überlappung, keine Ausbeutbarkeitsprüfung |
| **Stufe C (2× Orthogonal)** | `Movy (Dynamisch)` + `Triple-SMT (Z3/cvc5/Bitwuzla)` | `0,12` | **`93,09 %`** | `6,91 %` | **5,5× weniger übersehene Bugs** als Einzel-Tool |
| **Stufe D (3× Orthogonal)** | `Ladybug/Skry W1..W10` → `Movy` → `Triple-SMT` | `0,15` | **`97,07 %`** | `2,93 %` | **Bester schneller Hot-Path** (Trichter + Guard-Invertierung) |
| **Stufe E (4× Orthogonal)** | Stufe D + `sui-prover / Boogie` | `0,15` | **`98,60 %`** | `1,40 %` | Schließt formale Invarianten-Brüche (`M1..M8`) |
| **Stufe F (7-Engine-Orchester)** | Stufe E + `Revela V1→V2` + `Knowdit` + `PARALLAX :9002/:9006` | `0,15` | **`99,84 %`** *(real `92,3–95,4 %` Cluster A–E; `62,1–75,8 %` Cluster F wg. $\delta_{\text{spec}}$)* | `0,16 %` *(strukturell)* | **Maximal erreichbare Erfolgsrate** |

### 2.2 Warum Gate B allein bei korrelierten Tools einbricht und erst Gate C `> 99 %` Präzision garantiert (Bivariate Gauss-Kopula)

Live berechnet über `compute_bivariate_copula_two_witness_posterior` ($\text{Sens}=0{,}90$, $\text{FPR}=0{,}10$, 128-Punkt-Gauss-Legendre):

| Vorfilter-Qualität (Prior $p_0$) | FPR-Korrelation $\rho_{\text{FPR}}$ | Präzision **1 Zeuge (`E1`)** | Präzision **Gate B (`2 Zeugen`)** | Präzision **Gate B + Gate C (`PARALLAX :9002 > \$100` $\land$ `:9006 <= \$0`)** |
| :--- | :---: | :---: | :---: | :---: |
| **$p_0 = 0{,}15$** *(mit aktivem `W1..W10` + `796`-Trichter)* | `0,00` *(orthogonal)* | `61,36 %` | **`93,46 %`** | **`99,99 %`** |
| **$p_0 = 0{,}15$** *(teilkorrelierte Zeugen)* | `0,35` | `61,36 %` | `85,60 %` | **`99,98 %`** |
| **$p_0 = 0{,}15$** *(stark korrelierte Zeugen)* | `0,75` | `61,36 %` | `73,61 %` | **`99,96 %`** |
| **$p_0 = 0{,}01$** *(ohne `W1..W10`-Trichter = Blindsuche!)* | `0,00` | `8,33 %` | `45,00 %` | **`99,87 %`** |
| **$p_0 = 0{,}01$** *(Blindsuche + korrelierte Tools)* | `0,75` | `8,33 %` | **`13,77 %`** | **`99,35 %`** |

> [!TIP]
> **Mathematisches Gesetz für unseren Betrieb:**
> 1. **Ohne `Ladybug W1..W10` + `796`-Kausaltrichter** fällt $p_0$ von `0,15` auf `0,01` — dann verschwendet Gate B `55 %–86 %` seiner Arbeit an Fehlalarme!
> 2. **Zwei Zeugen in Gate B MÜSSEN aus orthogonalen Familien stammen** ($\rho_{\text{FPR}} \approx 0$: z. B. `Movy` $\land$ `Triple-SMT`, niemals `Skry` $\land$ `MoveScanner` allein).
> 3. **Gate C (`PARALLAX :9002` unpatched vs. `:9006` patched)** hebt die End-Präzision in jedem Szenario auf **`> 99,35 %` (`0` False-Positive-Meldungen)**.

---

### 2.3 Die optimale Super-Arm-Kombinations-Matrix pro Defekt-Cluster (`A1..F5`) — mit echten, quellgeprüften CLI-Flags

Jede Kombination verknüpft **Vorfilter (Ladybug CPG)** → **Primär-Zeuge (`E1/E2a`)** → **Orthogonaler Zweit-Zeuge (`E2b`)** → **PARALLAX-Kollaps (`Gate C`)** mit **100 % real existierenden CLI-Flags**:

| Cluster & Klassen (`30` Klassen `A1..F5`) | Kausal-Rolle & Top-Archetyp | `Ladybug W1..W10` + Mathe-Vorfilter | Primär-Engine + **echte CLI-Flags** (`sui/*.rs`) | Orthogonaler Zweit-Zeuge | PARALLAX `:9002`/`:9006` PTB-Muster |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cluster A (`A1..A5`)** Q64.64/u256-Shift, Div-vor-Mul, Dezimal-Drift, Zero-Share | Produzent / Monetarisierer (`M2`, `M3`, `M8`) | `W3` + `W5` + `QF_BV256` 7-Grenzwerte ($0, 1, 2^{64}\!-\!1, 2^{64}, 2^{192}, 2^{256}\!-\!1$) | **Triple-SMT (`Z3+cvc5+Bitwuzla`)** → Seed in **`movy sui fuzz`** (`--include-functions --onchains --objects --lcov`) | **`sui-prover`** (`--functions --split-paths --no-bv-int-encoding`) | `SplitCoins -> FlashLoan -> Swap/Mint -> Redeem -> Repay` |
| **Cluster B (`B1..B5`)** Wechselkurs-/Zins-Drift, Double-Collateral, Stale Virtual Read | Propagierer (`M5`, `M8`) | `W1 (WRITES_SHARED)` + `W8` + **1-Hodge Zyklus-Energie** | **`movy sui test`** (`--only-init --object-mapping --machine-output`) + **`movy sui fuzz`** (`--include-modules --histories`) | **`sui-prover`** (`--functions --explain --use_array_theory`) | Multi-Market PTB (`Deposit A -> Borrow B -> Borrow C -> Liquidate`) |
| **Cluster C (`C1..C5`)** Missing AdminCap, Cap-Leak (`store`), `public(package)`, Witness-Spoof, Pause-Asymmetrie | Produzent / Propagierer | `W6 (TAKES_CAP)` ohne `W7 (CHECKS_SENDER)` / `W2 (GUARDS)` | **`Skry` (Datalog)** + **`MoveScanner`** (`6` IR-Modi) → **`movy sui fuzz`** (`--privilege-functions --include-functions`) | **`Knowdit`** + **`Triple-SMT`** (Erreichbarkeits-Beweis) | Unprivilegierter Sender (`attacker != deployer`) ruft Mutator direkt / via Adapter |
| **Cluster D (`D1..D5`)** Unbound Hot-Potato, Missing `assert_version`, DOF-Kollision, Lock-Starvation, Upgrade-Schema-Skew | Produzent / Propagierer (`M4`, `M6`) | `UPGRADED_FROM` + `[first_affected, first_fixed)` Version-Map | **`Revela`** ($V_1 \to V_2$ Bytecode-Diff) + **`movy sui static-analysis`** + **`movy sui replay-seed`** | **`sui-prover`** (`--functions --split-paths --explain`) | Legacy-$V_1$-Call gegen aktuelles Shared Object auf `:9002` vs. `assert_version`-Patch auf `:9006` |
| **Cluster E (`E1..E5`)** Oracle-Lag vs. `0x6::Clock`, Pyth-Confidence-Spread, Epochen-Grenze, TWAP-Priming | Produzent / Propagierer (`M1`) | `W4 (READS_FEED)` + **Supra-DIIM ($\tau=4$) + Sparse-Adjoint ($y_0=1{,}58$)** | **PARALLAX Multi-Checkpoint** (`--epoch-ms` / `0x6::Clock` + **4-Step Hermes/Pyth-PTB-Präfix** im PTB-Builder, *nicht* als Movy-Flag!) + **`movy sui fuzz`** (`--checkpoint --epoch-ms --include-functions`) | **`Triple-SMT`** (`M1`: $N(\sigma\sqrt{\tau}-f) > 0$) | Top-1 Kette **`E1 × F2 × F1`** (`Pyth-Lag -> Teilliquidation-Dust -> Flash-Loan`) |
| **Cluster F (`F1..F5`)** Flash-Loan-Amplifikation, Bad-Debt-Dust, Cross-Protocol-Komposition, Wrapper/Bridge-Depeg | Monetarisierer (`M5`, `M6`, `M7`) | **Leontief SPA Top-Pfade** (`Pyth->NAVI->Scallop->Bucket->Cetus`) + `796` Tier-2/3 | **`movy sui fuzz`** (integrierter FlashWrapper + `--include-packages` über SPA-Zielpakete) + **`movy sui trace-tx`** | **`Triple-SMT`** + **`sui-prover`** (`--use_array_theory --explain`) | Cross-Protocol-Sandwich (`FlashLoan -> DEX -> Vault -> Lending -> Repay`, Netto `> \$100`) |

---

## 3. Autonomer, Event-Getriebener Zero-JSON-Datenfluss (Einheitliche Zielarchitektur)

```mermaid
flowchart TD
    subgraph SOURCES ["1. Offline-Wissen & On-Chain-Quellen (0 Mainnet-TX)"]
        CORPUS["373.740 Raum + 4.060/796 Triplets + 78 BQ-Exports (bigquery_9cd16) + 5 Knowledge Stores"]
        FORKS["PARALLAX Local RocksDB Forks (:9002 Unpatched & :9006 Patched + master_env.bin)"]
    end

    subgraph GRAPHS ["2. Multi-Graph & Map-Rückgrat (0 JSON im Hot-Path)"]
        LBUG["LadybugDB v0.24 (ladybug_cpg_v27.lbug: AST/CFG/CPG + W1..W10 + Producer->Propagator->Monetizer)"]
        MAPS["Quality Atlas 4-Maps + Dual-Graph (Protocol != Execution) + 4D MAP-Elites + Neo4j 5.26 + Sophia III"]
        ARROW["Apache Arrow IPC v2 (lbug_l2_w1_w10.arrow >> 10k Rows) + SQLite WAL (/dev/shm/shadow_ipc)"]
    end

    subgraph BRAIN ["3. Autonomer Mathematischer Steuerkern (Event-Getrieben statt Timer)"]
        MATH["Supra-DIIM + Sparse-Adjoint (Jetson CUDA 13.2 / In-VM) + SPA-Ketten + 1-Hodge + Fixed-Share Hedge"]
        BANDIT["Rust Controller (28 Crates + monitor): Event-Reset Contextual C2UCB + Thompson-Spread"]
    end

    subgraph ENGINES ["4. Orthogonale Ausführungs-Engines (VM1 & VM2 getrennt)"]
        VM1E["VM1 (172.191.172.47): 6-7x Movy v0.0.4 Fuzz/Concolic (RocksCache, 28-36 GB RSS, 0 HTTP-429)"]
        VM2E["VM2 (20.121.136.17): Revela V1->V2 + Skry + MoveScanner + Knowdit + sui-prover/Boogie + Triple-SMT (Z3/cvc5/Bitwuzla) + 6 Movy Non-Fuzz Rollen"]
    end

    subgraph GATES ["5. Deterministischer Kollaps & Kontrolle"]
        GATEBC["Copula Gate B (2 orthogonale Zeugen >= 93,46%) -> Gate C (PARALLAX :9002 > $100 & :9006 <= $0)"]
        DEVOPS["Kontrollschleife: GitHub CI (Python+Rust+PKG132..155) + SonarQube Gate + :9101 Per-Arm Metrics + @verifier"]
    end

    CORPUS --> LBUG
    FORKS --> VM1E
    FORKS --> VM2E
    LBUG --> MAPS
    LBUG --> ARROW
    MAPS --> MATH
    ARROW --> BANDIT
    MATH --> BANDIT
    BANDIT -->|"Super-Arm Dispatch"| VM1E
    BANDIT -->|"Super-Arm Dispatch"| VM2E
    VM1E -->|"Sofort-Event via SQLite WAL"| GATEBC
    VM2E -->|"Sofort-Event via SQLite WAL"| GATEBC
    GATEBC -->|"NormalizedExecutionResult (Positiv & Negativ)"| LBUG
    GATEBC -->|"Arm-Reward / 80%-Event-Reset"| BANDIT
    DEVOPS -.->|"Überwacht jeden Commit & Lauf"| BANDIT
```

---

### § 56.1 Verifizierter 4-Node-, Cognitive-Multi-Graph- & Live-Lückenstand (`2026-12-27`, `PKG-157`)

- **Aktive Knoten:** VM1 Primary `172.191.172.47` (`shadow-azure-primary`, Ladybug CPG `298.624` / `300.666`, `W1..W10` `58.231` Zeilen, `6× movy sui fuzz`, Static-RAM `53 MB`), VM2 Secondary `20.121.136.17` (`shadowvm2`, Ladybug CPG `927.777` / `932.071`, `W1..W10` `75.498` Zeilen, Static-RAM `106 MB`, Triple-SMT `Z3+cvc5+Bitwuzla`, PARALLAX `:9002/:9006`, `ipc_movy_control=46`), Jetson `or@192.168.178.36` (CUDA 13.2 User-Timer), LAN-PC `ff@192.168.178.61` (aktualisiert von `.41`; Docker Neo4j `:17687` & Cognee `:18011`).
- **Vollständiger Kognitiver Ring (live verifiziert):** LadybugDB v0.24 + Sophia III (`5.418` Episoden, `3.185` `verified_findings_v4`, `489` Combos, `101` Patterns, `20` Templates, `16` Calib) + Cognee ECL (`5.887` Events, `25` FP-Penalties, `240 KB` Feedback) + HelixDB (`547` Nodes / `3.009` Edges, 4096-Bit-HDC) + PUMA (`74` Zeilen) + Graphnosis (`2,25 MB`) + Dual-Graph/Neo4j L3 (`1,22 MB`) + SQLite IPC-Bus (`22.572`/`17.280` Leontief-Assignments).
- **Bewiesene offene Lücken:** (1) `CFG_NEXT=0`, `DATA_DEP=0`, `TAINT_*=0`, `UPGRADED_FROM=0` & kognitive Brückentabellen `=0` in `ladybug_cpg_v27.lbug` (schwächt `W2` & `W9`), (2) Pfad-Split `/opt/shadow/current/data/memory/` vs. `/srv/shadow/prod/data/memory/`, (3) einheitliches VM1+VM2-Deploy der OpenClaw-Commits `a9105698..7d2d77b1` + fehlendes `scripts/ops/framework_dependency_matrix.py`, (4) konkrete Shared-Object-/Coin-PTB-Synthese + Move-v7-Pfad + `sui-fork-real`-Provenienz + **HackenProof Testnet-PoC-Pfad**.
- **Evidenzgrenze:** **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX**.

---

<a id="section-56-2-m24-gesamt-mermaid"></a>
### § 56.2 M-24-Gesamt-Mermaid (`Diagramm #24`): 4-Node-Topologie, LadybugDB v0.24 + Cognitive Ring, SQLite/Arrow-IPC-Bus, Event-Reset-C2UCB, Copula Gate B/C & HackenProof-Rückkopplung (`PKG-158`, `2026-12-27`)

Streng additiver Nachtrag aus `PKG158-M24-MERGE`: genau **ein** aktuelles Gesamt-Mermaid (`M-24`, Diagramm #24) als Zwilling zu `00-MASTER-ARCHITECTURE-PLAN.md §62.1` (identischer Diagrammkörper); es ersetzt weder das Zero-JSON-Event-Mermaid #23 aus Kapitel 56 noch historische Diagramme. Nicht Live-Bewiesenes ist **OFFEN** markiert: `CFG_NEXT=0`, `DATA_DEP=0`, `TAINT_*=0`, `UPGRADED_FROM=0`, kognitive Brückentabellen `=0`, HackenProof-Testnet-PoC-Pfad, `E2=0`, `E3=0`, `full_loop_accepted=false`, `0` Mainnet-TX.

```mermaid
flowchart TD
    subgraph M24NODES["1. Aktive 4-Node-Topologie (2026-12-27, config/azure-targets.json)"]
        VM1["VM1 Primary 172.191.172.47 (shadow-azure-primary, HEAD 3ddd4b2a): 6x movy sui fuzz + Ladybug CPG 298.624 Knoten / 300.666 Kanten"]
        VM2["VM2 Secondary 20.121.136.17 (shadowvm2, HEAD 7d2d77b1): 0x movy fuzz, Triple-SMT Z3+cvc5+Bitwuzla, Ladybug CPG 927.777 Knoten / 932.296 Kanten, PARALLAX :9002/:9006"]
        JETSON["Jetson Orin or@192.168.178.36: CUDA 13.2 cuSPARSE FP64 Leontief-Co-Prozessor; Deployment/Blend OFFEN"]
        LANPC["LAN-PC ff@192.168.178.61: Docker Neo4j L3 :17687 + Cognee :18011 (Tailscale 100.94.163.112); kein /opt|/srv-SHADOW-Deployment"]
    end
    subgraph M24L2["2. Graph- & Speicher-Ring (LadybugDB v0.24 + Cognitive Ring)"]
        LBUG["LadybugDB v0.24 (ladybug_cpg_v27.lbug + lbug_l2_w1_w10.arrow W1..W10; W11 OFFEN; Kuzu legacy nur mit explizitem Opt-in, F-28 keine Resets): AST/AST_CHILD belegt; CFG_NEXT/DATA_DEP/TAINT_*/UPGRADED_FROM und kognitive Brückentabellen OFFEN"]
        COGRING["Cognitive Ring (Komponenten vorhanden; durchgehende Writer->Reader->Effect-Kette OFFEN): Sophia III + Cognee ECL + HelixDB 4096-Bit-HDC + PUMA + Graphnosis + Neo4j L3 .61 + BigQuery-Mirrors (373.740 Raum)"]
    end
    subgraph M24CTRL["3. Steuerkern (Python-Kognition + Rust/Movy-Ausführung)"]
        SUI["src/sui_audit_workflow: Solver-Portfolio & Scheduler mit Event-Reset Contextual C2UCB + Mission Filter"]
        RUST["rust_controller: 28 bound local Crates + pub mod monitor (F-27) — Deterministic Framework Dispatcher / Thin Dispatch"]
        MOVY["Movy v0.0.4 (10 Workspace-Crates) + 8 orthogonale Frameworks: PARALLAX, Revela, Skry, MoveScanner, Knowdit, sui-prover/Boogie, Z3+cvc5, Certora-CVLM (OFFEN)"]
    end
    subgraph M24IPC["4. SQLite/Arrow IPC-Bus (0 JSON im Hot-Path, /dev/shm/shadow_ipc)"]
        SQLIPC["SQLite WAL: ipc_movy_control (Python writer -> Rust reader; VM2=46) + leontief_ucb1_assignment (OFFEN/MISSING) + ipc_framework_observations (Rust writer -> Python reader; aktuell 0) + ipc_validation_queue + ipc_smt_witnesses"]
        ARR["Apache Arrow IPC v2: lbug_l2_w1_w10.arrow W1..W10 (VM1 58.231 / VM2 75.498 Zeilen); W11 OFFEN"]
    end
    subgraph M24GATES["5. Gates, Beweisgrenze & Rückkopplung"]
        GATEBC["Copula Gate B (2 orthogonale Zeugen >= 93,46% Modell) -> Gate C (Non-Vacuity + gekoppelte Patched Control; >99% nur Szenario/OFFEN; PARALLAX :9002 vs :9006)"]
        HP["HackenProof Sui-Bounty-Kanal: Testnet-PoC-Pfad OFFEN (keine E3/Bounty-Einreichung; 0 Mainnet-TX)"]
    end
    LBUG --> ARR
    LBUG -.->|"Cognitive Writer->Reader->Effect OFFEN"| COGRING
    COGRING -.->|"Prior/Feedback OFFEN"| SUI
    ARR -.->|"Arrow->SQLite Consumer OFFEN"| SQLIPC
    SUI -->|"Event-Reset C2UCB Arm-Wahl"| RUST
    SUI -->|"Python writer ipc_movy_control"| SQLIPC
    SQLIPC -->|"Rust reader ipc_movy_control"| RUST
    RUST -->|"Rust writer ipc_framework_observations"| SQLIPC
    SQLIPC -->|"Python reader observations (aktuell 0)"| SUI
    RUST -->|"Thin Dispatch / Super-Arm"| MOVY
    MOVY -->|"6x movy sui fuzz"| VM1
    MOVY -->|"Non-Fuzz-Rollen + Triple-SMT"| VM2
    JETSON -.->|"CUDA-Leontief-Priors / Blend OFFEN"| SUI
    LANPC -->|"Neo4j L3 + Cognee Docker-Readback"| COGRING
    VM1 -->|"Sofort-Event via SQLite WAL"| GATEBC
    VM2 -->|"Sofort-Event via SQLite WAL"| GATEBC
    GATEBC -.->|"E1-only Arm-Reward / Feedback OFFEN"| SUI
    GATEBC -.->|"NormalizedExecutionResult produktiv OFFEN"| LBUG
    GATEBC -.->|"E3/Bounty-Pfad erfordert Testnet-PoC (OFFEN)"| HP
```

- **Quellen:** `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json#/pkg157_live_architecture_sync_2026_12_27`, `docs/progress.json#/pkg157_n4_n5_n7_t8_n9_matrix_2026_12_27` und `#/pkg157_doc_topology_and_live_audit_2026_12_27`, `docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md`, `00-MASTER-ARCHITECTURE-PLAN.md §61–§62` (insbesondere `§62.1`) sowie `§56.1`.
- **Evidenzgrenze:** **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX**. Dieses Diagramm ist Dokumentation, keine Laufzeit-, E2- oder E3-Abnahme.

---

<a id="section-56-3-pkg159-full-architecture-tree"></a>
### § 56.3 PKG-159 Detail-Architekturbaum: Verweis auf `docs/architecture/2026-12-27-pkg159-full-architecture-tree.md` (`PKG-159`, `2026-12-27`)

Streng additiver Verweis als Zwilling zu `00-MASTER-ARCHITECTURE-PLAN.md §62.2` (**keine zweite Kopie** der M-24-Übersicht aus `§56.2`): Der vollständige detaillierte Architekturbaum — 3 Ebenen (Python-Kognition/Steuerung → Rust Thin Dispatch → Movy-/Framework-/Fork-Ausführung), 4 Nodes, Movy 10 Workspace-Crates + 7 Adapter, 8 orthogonale Frameworks, LadybugDB v0.24 + Kognitiver Ring, Leontief/UCB-Feedback, Rust 28 bound local Crates, Python-Module, SQLite/Arrow-Steuerkanal, PARALLAX `:9002/:9006/:9005` sowie die offenen Lücken inkl. der drei Brüche (Ladybug-Tiefe/Kognitionsbrücken `=0`, VM-Memory-Pfad-Split, AST-/Kapsel-Revisionsdrift) — liegt als eigenständige Datei unter [`docs/architecture/2026-12-27-pkg159-full-architecture-tree.md`](architecture/2026-12-27-pkg159-full-architecture-tree.md) (HEAD `de3307f63c5d376ec8a4f048bd967a17903d1f5a`; `WORKTREE_AST_AND_WIRING_INDEX.json` durch PKG-159 live an `de3307f6` gebunden). `§56.1`/`§56.2` (M-24-Zwilling) bleiben die konsolidierte Ist-Übersicht; der Baum ergänzt sie um die Komponenten-, Crate- und Kanaltiefe. Zusätzlich trägt der Baum (anti-FP-korrigiert per `PKG159-TREE-ANTI-FP`) die **geplanten Kuzu-Funktionen in Ladybug/Neo4j** und den **Python-Rückkopplungspfad** (`ipc_ucb_combination_feedback.csv` → `ucb_combination_feedback.arrow` → `leontief_ucb1_assignment` → next-arm, mit Reader-Receipts/Generation) als eigene Zweige mit Writer→Leser→Wirkung und Messwert-Spalte sowie die Messwert-/SSOT-Pflichten (JSON/SSOT, Workboard, Memory, Markdown/AGENTS); Kanalformate sind korrigiert (**JSON/CSV-Kompatibilität aktiv, Zero-JSON als Migrationsziel**; `movy_objects`/`tree_traces`/`fuzz_meta` sind JSON/CSV, keine nativen Arrow-Kanäle), und **Vollständigkeit wird ohne Messwerte nicht behauptet**.

- **Quellen:** `docs/architecture/2026-12-27-pkg159-full-architecture-tree.md`, `00-MASTER-ARCHITECTURE-PLAN.md §62.2` (insbesondere `§62.1`), `§56.1`–`§56.2`, `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` (Bindung `de3307f6`), `config/environments.json`, `config/azure-targets.json`, `config/index_allowlist.json`.
- **Evidenzgrenze:** **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX**. Der Baum ist Dokumentation/Navigation, keine Laufzeit-, E2- oder E3-Abnahme.

---

<a id="section-56-4-pkg159-full-plan-cap32-40-extraction"></a>
### § 56.4 PKG-159 Vollextraktion `CAP32–CAP40`: Verweis-Router auf Report + JSON (`PKG-159`, `2026-12-27`)

Streng additiver Verweis als Zwilling zu `00-MASTER-ARCHITECTURE-PLAN.md §62.3` (**keine Kopie** des `82,3-KB`-Berichts): Die lückenlose Vollextraktion dieses Plans (Kapitel `1–56`, `5.545` Zeilen, `55` Chunks, `coveredTo == totalLines`) und des `00-MASTER` (§`1–§62`, `6.481` Zeilen, `64` Chunks) sowie **aller `CAP32–CAP40`-Dateien + `docs/plans/sections/README.md`** (100 % Volltext) liegt unter [`docs/reports/2026-12-27-pkg159-full-plan-cap32-40-extraction.md`](reports/2026-12-27-pkg159-full-plan-cap32-40-extraction.md) mit maschinenlesbarem Zwilling [`…extraction.json`](reports/2026-12-27-pkg159-full-plan-cap32-40-extraction.json) (Manifest: Plan-SHA `1B67CCA4…`, Master-SHA `EFD21FBD…`, `read_intervals complete=true`; `20` Vertragstests Exit `0`, Coordinator-verifiziert). **Commit-Attribution:** `8362821e` (C1: LAN-PC `.61` + Architektur-/OpenClaw-Audit), `0584eb6b` (C2: SSOT-/Router-Reconciliation; im Worktree anti-FP-präzisiert `W1..W10`/`W11 OFFEN`), `e2103a8f` (C3: §`61`+Kapitel-`56`-Konsolidierung `+912/+113`; M-24/§`62.1`/§`56.2` aus späteren PKG-157/158-Commits, §`56.3` uncommittet). **Inventuren:** `CAP32–CAP40`-Einzelmatrizen, **Kuzu→LadybugDB/Neo4j-Soll-Ist** (S/W/D/R; Tiefe + kognitive Brücken `=0`; `W11` OFFEN), **Python-`sui_audit_workflow`-Rückkopplungsketten `K1–K6`** (K1: CSV→Arrow→STRICT-WAL→`mission_filter/mod.rs:2785`), **UCB-Systemabbildung** (`7` Bandit-Varianten, `6` Outcome-Klassen, Reward-Formel, B2-Fix) und **Performance-/Messwert-Tabelle** (A datiert / B lokal / C Owner-Readback / D Modell / E unbelegt). **P0-Backlog:** P0-1 Ladybug-Tiefe/Brücken; P0-2 `W11`; P0-3 Live-UCB-Kette (`SKIPPED_LIVE_INPUTS_MISSING`/`GENERATION_MISMATCH_SKIPPED`); P0-4 VM-Memory-Pfad-Split; P0-5 VM-Stand-Vereinheitlichung + Branch-Merge. **Scope-Grenzen:** `STAGE-17/18/19` und `CAP41–CAP44` nicht voll gelesen; große Engine-Dateien nur struktur-/ausschnittweise; Remote-Live-Zahlen Owner-Readbacks (Klasse C) — keine Vollständigkeitsbehauptung außerhalb des belegten Lesescopes. **Evidenzgrenze:** **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX`** — Extraktion ist E1 (Lesebeleg), keine Laufzeit-, E2- oder E3-Abnahme.

---

<a id="section-56-5-pkg160-p0a-p1a2-execution"></a>
### § 56.5 PKG-160 P0A/P1A2-Abschlussbericht: Verweis auf `docs/reports/2026-12-28-pkg160-p0a-p1a2-execution.md` (`PKG-160`, `2026-12-28`)

Streng additiver Router als Zwilling zu `00-MASTER-ARCHITECTURE-PLAN.md §62.4`: Der PKG-160-Abschlussbericht (`PKG160-SSOT-REPORT-FINAL`, Worktree `Shadow1-openclaw-wt` HEAD `de3307f6` dirty, kein Commit/Push, keine Code-/VM-/Cloud-Mutation) verankert den coordinator-verifizierten P0A/P1A2-Stand (80/80 Movy+Orchestrator inkl. 26 Orchestrator-Tests, 36/36 OTLP+ADX, 53/53 SSOT-Gates, AST 8098/135/24/28 Exit0 nicht regeneriert, P1A2 93/93 mit 11+9 Re-Konfirmation) und trennt ehrlich Verifiziertes von Offenem: natives Cargo-Nachweis OFFEN (Host gcc/link.exe fehlt, Docker-Engine nach 3 Unterbrechungen unten bei vorhandenem persistenten Targetvolume), `later_ms`/Move-Registrierung/`exec.rs` offen, Orchestrator produktiv inactive 0/6 **nicht deployt**, VM-Guests HEAD `7d2d77b1` alt, DCR-v2-RBAC bestätigt aber HTTP-204/LAW offen, Foundry IQ 907/Cosmos 219 mit Reindex offen, CI-Blocker (Pipeline #7/GitHub/GitLab/Sonar-Branch/CodeRabbit-Sign-in) sowie `E2 = 0`, `E3 = 0`, `full_loop_accepted = false` — **kein natives vollständiges P0, kein Deploy behauptet**. Kanonischer Zeiger: `docs/progress.json#/pkg160_p0a_p1a2_execution_2026_12_28`.


---

## Kapitel 57 - SHADOW v29.x (`PKG-161`/`PKG-162`, 2026-12-29): Observation-Triage, Busvertrag v27.0-pkg161, Evidence-Lanes, protokollgebundener Oracle & Ranker-Vorbereitung (Implementation-Vertrag)

Implementierungsgenauer Gegenpart zu ` §63` des Master-Plans (gleiche Datumslage, Worktree `feat/openclaw-sync`, dirty, kein Commit/Deploy):

1. **Observation-Kette (`edge_memory/sync_unified_multi_graph.py`):** 19 Triage-Fixes (siehe Master-Plan §63.1); atomare Reward-Phase unter genau einem Lock mit Outbox-Intent (`pending_apply`) → Replay → `PROCESSED` zuletzt (§63.2); Crash-Recovery ohne Doppelpull testbelegt.
2. **Busvertrag:** `schemas/sqlite_ipc_bus_8tables.sql` = verbatim Mirror von `rust_controller/src/storage_router/sqlite_bus.rs#SHADOW_IPC_BUS_SCHEMA_SQL` mit Writer-Ownership-Vertrag; Roundtrip über den echten Python-Reader (§63.3 P0-4/P0-5).
3. **Cross-Node-Bridge:** `export_evidence_lanes()` (4 Lanes, read-only, digest-/generationsgebunden, idempotent) + Bundle/Remote-Install/Hash-Manifest-Erweiterung (§63.3 P1-6).
4. **Rust:** `synthesize_stateful_movy_oracle_harness` protokollgebunden (`assert_post_<fn>_protocol_bound`, `state_object`/`bound_fields`/Klassifikation aus echter Quellcode-Feldnutzung; pkg72-Test erweitert; E0277-Fix `classes.join(",")`, rustfmt Exit 0).
5. **Ranker (PKG-162):** `scheduler.py`-Persistenz (`seen_keys`, `ucb1_scheduler_snapshot`, additive `pkg161_v1`-Migration) + Bridge mit Live-Pool/-Provenanz/-Subtool, Nicht-APPLIED-Accounting, `applied_run_ids`-Retry-Sicherheit; **Default OFF** (`SHADOW_ENABLE_OBSERVATION_RANKER`), produktive Aktivierung erst nach Review.
6. **Offen:** T8, VM1-Services, Cetus-Inline-Objekte, Upstream-Doppelregistrierung, OTLP-LAW, SQLite-Link-Prerequisite für Rust-Testbinaries; E2=0/E3=0/full_loop_accepted=false.
