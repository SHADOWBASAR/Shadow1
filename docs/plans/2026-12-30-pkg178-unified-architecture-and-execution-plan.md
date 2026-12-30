# PKG-178 — Unified Architecture, Interface and Execution Plan

**Stand:** 2026-12-30 22:45 CET
**Status:** **PLAN / NOT_DEPLOYED / NOT_COMMITTED**
**Geltungsbereich:** Project SHADOW, autorisierte lokale Forks und VMs, 0 Mainnet-Transaktionen
**Verbindliche Schutzregeln:** F-27 (28 gebundene Crates + `pub mod monitor;`), F-28 (keine DB-/Graph-/Korpus-/Evidenz-Resets), ein Writer pro Datei/DB/Service, keine synthetischen Rewards/Priors/Zeugen, E2/E3 nur nach unabhängiger Abnahme.

## 1. Zweck und Nicht-Ziele

Dieser Plan vereinigt die Architektur aus `docs/00-MASTER-ARCHITECTURE-PLAN.md` (§49.4–49.6, §61–64), `implementation_plan.md` (CAP32–CAP40, Kapitel 56–58) und den live gemessenen PKG171–177-Befunden. Er ersetzt keine dieser Quellen, sondern macht aus ihnen eine einzige, prüfbare Integrationsreihenfolge.

**Ziel:** Rust, Python, Movy, orthogonale Frameworks, Graphen, BigQuery/Defektraum, Leontief/Atlas und UCB arbeiten als ein System zusammen — mit nachgewiesener Kette:

```text
Wissen/Graph → Prior/Plan → Assignment → Framework-Ausführung
→ Observation/Receipt → orthogonale Verifikation → Reward/Graph-Update
→ nächste, messbar bessere Assignment
```

**Nicht-Ziele:** keine neuen Frameworks/Crates um der Zahl willen, keine künstliche RAM-Füllung, keine Mainnet-TX, keine Fund-/E2-/E3-Behauptung aus Prozessstatus, CI-Grün, Solverlabel oder Dateianwesenheit.

## 2. Verifizierter Ausgangspunkt, der der Planung zugrunde liegt

| Befund | Live-/Code-Nachweis | Konsequenz |
|---|---|---|
| Alte VM-Repos auf `0625aec3`, Feedback auf `56d5a0b3`, Controller auf `2b736b31`; `origin/main=a749eb14`, lokaler HEAD `8149e75c` | Deploy-Drift | Erst ein einziger Kandidaten-Commit und ein Manifest |
| VM1 schreibt 27 Observations/Receipts, VM2 liest 0 | Keine Cross-Node-Bridge-Unit auf der alten Paarung | Bridge vor weiterer UCB-/Graph-Aktivierung |
| UCB-Writer: 39 SUCCESS, danach `SKIPPED_LIVE_INPUTS_MISSING` | `JETSON_GENERATION_WINDOW_HELD` und Generation-Mismatch | Exakte Generation oder geprüfter Base-only-Vertrag |
| T8 erzeugte 32 falsche E2-Markierungen | Unabhängiger Review: keine Cetus-Patched-Control-Bindung; harter Checkpoint | Fail-closed-Fix ist Pflichtbaseline, kein Deploy des alten Wire |
| 373.740-Korpus fehlte auf VM2 | Additiv auf alter und neuer VM2 mit SHA `74a5af29…` restauriert | Daten-Manifest und Reader-Readback werden Pflicht |
| ABI-Seeds: 720 aufgenommen, Coverage 33→63 | Reale Ausführungsverbesserung | Beibehalten, aber Multi-Hop-Vielfalt wiederherstellen |
| Seed-Injektor: 696 Zeilen alte Multi-Hop-Generatoren durch 97 Zeilen primitive Seeds ersetzt | Funktionale Reduktion | Objekt-ABI-fähige Generatoren getrennt wieder aufnehmen |
| `/opt/shadow/current` fehlt; Memory unter zwei Pfaden | Deployment-/Pfad-Drift | Ein Release-Symlink und ein kanonischer Memory-Pfad |
| Movy-Kampagne: 106.313 Ausführungen, 0 Findings | Kein Sicherheitsfund | Keine Erfolgsbehauptung aus Ausführungszahl |

## 3. Identitäts- und Rollenvertrag

Jede Aktion wird mit **öffentlicher IP + IMDS-VM-ID + Subscription + Rolle** protokolliert. Hostnamen und private IPs allein sind nicht eindeutig.

### 3.1 Aktive Stabilisierungspaarung (Ersin5)

- **VM1 Movy:** `20.7.147.218`, IMDS `shadow-vm1`, vmId `ac0cda72-b870-46dc-b8dc-f4306c36faee`, Subscription `f0378b3f-2882-43e9-97ee-c07cd45d0ae6`, eastus2, privat `10.41.1.4`.
- **VM2 Frameworks/Graphen:** `20.84.49.17`, IMDS `shadow-vm2`, vmId `ffd213ef-2df1-4871-9e7f-d099ac2e10ba`, dieselbe Subscription, eastus, privat `10.40.1.4`.

### 3.2 Replikations-/Recovery-Paarung (EB)

- **VM1-EB:** `20.1.169.14`, IMDS `shadow-vm1-eb`, vmId `b0385420-ad13-4781-9a2e-977db01d6e55`, Subscription `453156ba-f470-43af-a919-e7399ea17faa`.
- **VM2-EB:** `20.228.191.66`, IMDS `shadow-vm2-eb`, vmId `eda959be-64bd-4571-8073-65c806e7ba80`, Subscription `ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd`.
- **Restore:** `shadow-vm2-restore-pkg166`, `13.72.72.211`, isoliert; kein ungefragter VM1-Restore wegen Quota/Owner-Entscheidung.

**Live-Abweichungen EB (Topologie-Readback 2026-12-30):** EB-VM1 steht auf `a749eb14`, hat eine 440-GB-NVMe **unmontiert** und `shadow-otlp-acceptance.service` **failed**. EB-VM2 steht auf `0625aec3`, nutzt eine 300-GB-Disk unter `/mnt` (**nicht** `/mnt/nvme-scratch`) und besitzt keine knowdit-/movy-seed-/sui-prover-Units. `:9101` ist auf EB extern geschlossen, auf den alten VMs offen. Diese Unterschiede werden vor jeder Replikation geschlossen, nicht mit den Ersin5-Pfaden gleichgesetzt.

**Regel:** Beide Paare verwenden dieselben privaten IPs, und cross-subscription private Erreichbarkeit wurde bereits beobachtet. Deshalb ist die Adressüberlappung ein reales Routingrisiko, nicht nur theoretisch. Alle Cross-Node-Aktionen erfolgen über eindeutige öffentliche IPs und IMDS-Identität; **kein Peering/keine gemeinsame Route zwischen alt und neu**, keine gemeinsamen produktiven DB-Writer. EB erhält erst nach G0–G5 denselben Kandidaten-Commit und dasselbe Datenmanifest.

### 3.3 Knotenrollen

- **VM1:** alle 10 Movy-Subcommands, lokaler Loopback-Fork `:9002`, dünner Rust-Controller, Prometheus. Keine PARALLAX-Units, kein Prover/Skry/Revela/MoveScanner/Knowdit.
- **VM2:** **0 Movy**, PARALLAX `:9002/:9005/:9006`, sui-prover/Boogie, Triple-SMT, Skry/Revela/MoveScanner/Knowdit/tree-sitter, Ladybug-/Graph-Writer, Leontief/UCB, Feedback, CI-Agent.
- **Jetson `192.168.178.36`:** CUDA-Leontief-Priors als versionierte Arrow/SBF-Artefakte mit Generation/SHA an beide VMs; kein unkontrollierter direkter Steuerungszugriff.
- **LAN `192.168.178.61`:** Neo4j-/Cognee-/Mirror-Backups mit Quell-VM, Commit, Generation, SHA und Reader-Readback; kein Neo4j-`--apply` ohne separates GO.

## 4. Kanonisches Datei-, Disk- und Speicherlayout

| Zweck | Kanonischer Pfad | Regel |
|---|---|---|
| Release-Quelle | `/srv/shadow/releases/<commit-sha>/` | exakt ein geprüfter Commit pro Release |
| Aktiver Release-Zeiger | `/opt/shadow/current -> /srv/shadow/releases/<commit-sha>` | atomarer Wechsel nach Backup/Gate |
| Produktiver Repo-Checkout | `/srv/shadow/prod/repo` | echter Git-Checkout desselben Commit |
| Persistente Graphen/DBs | `/srv/shadow/prod/data/memory/` | ein kanonischer Memory-Pfad |
| SQLite-/Arrow-IPC | `/srv/shadow/prod/ipc/` | STRICT SQLite-WAL + immutable Arrow/SBF |
| Scratch/Fuzz/Cache | `/mnt/nvme-scratch/` auf Ersin5; EB-VM2 `/mnt`; EB-VM1 Scratch erst nach Mount/Format-Gate | rekonstruierbar, keine einzige Wahrheitsquelle; pro Host validieren |
| Legacy `prod/repo/data/memory` | nur Migrationsquelle | Backup, dann Symlink/Reader-Umstellung ohne Löschung |

**Pflicht:** `SHADOW_DATA_DIR`, `SHADOW_MEMORY_DIR`, `SHADOW_IPC_DIR` werden pro Unit explizit gesetzt. `missing` ist niemals `measured_zero`. Ladybug hat genau einen Writer auf VM2; VM1 nutzt Read-only-Projektionen.

## 5. Ziel-Datenfluss

```text
BigQuery/373.740 + Ladybug/CPG + Framework-Fakten + Upgrade-Historie
        ↓
30 Klassen → 4.060 Roh-Triplets → 796 Missionen / 489 Combos / 4096-Bit-HDC
        ↓
Leontief/Atlas (Primal/Adjoint/SPA/Supra-DIIM/Eisenberg-Noe/Woodbury/Max-Plus/Hodge/8-Subset)
        ↓  generationsgleiche Arrow/SBF-Priors
EventReset-UCB / LinUCB / Thompson (nur reale Outcomes)
        ↓  eine idempotente Assignment
VM1 Movy + VM2 orthogonale Frameworks
        ↓
Observations / TreeTraces / Prover-VCs / SMT-Witnesses / PARALLAX-Replays
        ↓  Cross-Node Evidence-Lanes, run_id/digest/checkpoint/generation
Non-Vacuity + zwei orthogonale Zeugen + target-bound Patched-Control
        ↓
Receipt → Reward/Graph-Update → nächste Assignment
```

**Rückkopplung nur aus realen, verifizierten Outcomes.** Ein SAT, Abort, Prozess-Exit oder Graphpfad ist allein kein Reward und kein Fund.

## 6. Schnittstellenmatrix

| Komponente | Eingang | Transport/Schema | Ausgang/Reader | Harte Vertragsbedingung |
|---|---|---|---|---|
| **Movy Hydration/Lesen** | öffentliches `https://fullnode.mainnet.sui.io` | gRPC/GraphQL, Registry/Objekt-IDs | `env.bin`, `fuzz_meta.json`, Hydration-Receipt | keine Mainnet-TX; explizites `--rpc` hat Vorrang |
| **Movy Ausführung** | `movy_control_<target>.json`, BCS-Seeds, ABI aus `fuzz_meta.json` | lokaler Fork `127.0.0.1:9002` | `eval.json(l)`, TreeTraces, Coverage, Queue-Findings | Objekt-ABI und Ziel-Digest müssen passen; kein Seed-Drop still akzeptieren |
| **Rust↔Python Control** | persistente Rewards/Assignments | `ipc_movy_control` + JSON-Kompatibilität, SQLite-WAL | Rust `read_ipc_movy_control` → Movy `apply_cognition_control_json` | ein Writer, idempotent, Generation/Digest/Checkpoint |
| **Framework-Observations** | Rust-Controller | `ipc_framework_observations` | Python-Bridge/Graph/Ranker | Cross-Node-Lane erforderlich; VM2-Zähler > 0 nach Sync |
| **PARALLAX** | unsigned BCS `TransactionData::V1` | `:9002` unpatched, `:9006` patched | Verifier-Record, Net-Delta, Patched-Control | `technical_verified`, konkrete Wirkung, exakte PTB-/Target-/Checkpoint-/Manifestbindung |
| **sui-prover/Boogie** | echte target-bound Move-2024-Specs | Prover-Report/VC/Counterexample | Zweitzeuge nur nach Non-Vacuity und Fork-Repro | `model_specs_quarantine` niemals ausführen |
| **Triple-SMT** | quellengebundene `.smt2` QF_BV256/QF_LIA | z3/cvc5/bitwuzla, Witness/BCS | Grounded-Seed-Queue | gleiche Solverfamilie zählt als ein Zeuge; SAT ≠ Ausführung |
| **Revela/Skry/MoveScanner/Knowdit** | v6/v7 Bytecode, Disassembly/IR | `.mv`, `.facts`, JSON/Graph/AST | additive Ladybug-/CPG-Ingests | v7-IR als solches kennzeichnen, nicht als rekonstruierte Move-Quelle |
| **Ladybug** | AST/CFG/DFG/Taint/UPGRADED_FROM + kognitive Brücken | `.lbug` + Arrow W1–W10; W11 separat | `kuzu_cache`/Mission-Filter | Single-Writer, Provenienz, keine erfundenen semantischen Kanten |
| **Sophia/Cognee** | Episoden, FP-Feedback | SQLite + JSON | Neg-Cache, Penalty `[-0.40,-0.15]` | Provenienzpflicht; kein positiver Penalty-Pfad |
| **Helix/PUMA/Graphnosis** | HDC-Novelty, Regeln, Zustände | SQLite/MeTTa/GAI | Tier-A-Priors/Guards | kein ungelesener Datei-„Effekt“ |
| **Leontief/UCB** | Priors + reale Outcomes | Arrow/SBF + `leontief_ucb1_*` | Assignment/Receipt/PolicyUpdate | exakte Generation; 0 synthetische Pulls/Rewards |
| **BigQuery/Defektraum** | 373.740 JSONL.gz + Mirrors | JSONL/BigQuery/DuckPGQ | Mission-/Combo-Ranking | Datenmanifest/SHA; BigQuery nicht als unbewiesene Laufzeitabhängigkeit |
| **Jetson** | Graph-/Atlas-Snapshot | Arrow/SBF + Generation/SHA | beide VM-Reader | `GENERATION_MATCH` oder fail-closed |
| **Telemetrie** | Units, Exits, Digests, Receipts | Prometheus + OTLP | Cockpit/LAW | HTTP 204 allein reicht nicht; LAW-Readback |

## 6.1 Kuzu/Ladybug-L2 und Graph-Vollständigkeit

**Kuzu L1/L2 ist migrationspflichtiger Bestand und read-only Referenz, kein einfach abgehaktes Archiv. Ladybug ist der aktive Ziel-Writer.** Alle Kuzu-DBs, AST/CFG/CPG-/Data-Dep-/Taint-/UPGRADED_FROM-Kanten, W1–W11 und kognitiven Knoten werden **additiv und ohne Löschung/Reset nach Ladybug übernommen**. Erst wenn Quell- und Ziel-Reader dieselben Inhalte und Wirkungen bestätigen, darf Kuzu als historische Referenz verbleiben. Die L2-Map umfasst die 9 Node- und 9 Rel-Tabellen, W1–W10 als Arrow-Stream und W11 als separates Predicate. Keine Treffer aus Namensheuristik oder alten Receipts.

**Rust-Decompile gehört nicht in ein separates Silo:** Revela/`sui move disassemble`/v7-IR → Python-Normalisierung → Ladybug/Neo4j/Sophia/Cognee/Helix → Leontief/UCB → Movy-/Framework-Assignments. Neo4j-Container **healthy** bedeutet nur, dass der Dienst läuft; der SHADOW-L3-Dual-Graph muss zusätzlich Knoten, Kanten und Reader-Wirkung nachweisen.

| Predicate | Zweck | Erforderliche echte Provenienz |
|---|---|---|
| W1_UNCHECKED_SHARED_OBJECT | ungeschützte Shared-Object-Schreibzugriffe | Function/SharedObject + Sender/Cap-Guards |
| W2_VERSION_SKEW | Upgrade-/Migrations- und Guard-Skew | echte On-Chain/Move.lock `UPGRADED_FROM` |
| W3_ROUNDING_FARM | uneinheitliche Skalierung/Rundung | Scale-/Rounding-Metadaten |
| W4_LAG_WINDOW_BREAKER | Oracle-Staleness/Lag-Fenster | Feed-ID, max_age/conf, tau_keeper |
| W5_SHARE_INFLATION | Share-/Supply-Verwässerung | Mint/Join/Virtual-Offset |
| W6_CAPABILITY_LEAK | Capability-Verlust/Fehlbindung | Cap-Typ, Storage, Owner-Check |
| W7_SPONSORED_TX_ASSUMPTION | Sponsor-/Sender-Fehlannahme | TxContext/Effects-Validierung |
| W8_TYPE_CONFUSION | fehlende Typbindung | TypeTag/Pool-Bindung; **Namensdrift zu STATIC_INVARIANT/REENTRANCY_HOT_POTATO versionieren** |
| W9_DYNAMIC_FIELD_COLLISION | Dynamic-Field-/Key-Kollision | user_controlled_key + Domain-Prefix + Taint/Data-Dep |
| W10_OBJECT_WRAPPING_UNVERIFIED | ungeprüftes Object-Wrapping | inner package/object ID |
| W11_PUBLIC_PACKAGE_ENTRY | Entry-/Visibility-Oberfläche | separates Discovery-Predicate, nicht im W1–W10-Arrow |

Zusätzlich bleiben die **4 Maps** (Program, State/SharedObject, Economic/Oracle, Temporal/Verifier) und die **8 Graphmodelle** (AST, CFG, DFG/CPG, Call-Graph, Type-Graph, Taint-/Relational-Graph, Dual-Graph und die 4 Maps) mit Reader- und Provenienzbindung Pflicht. `CFG_NEXT`, `DATA_DEP`, `TAINT_*`, `UPGRADED_FROM`, `WRITES_SHARED`, `READS_FEED`, `GUARDS`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT` und die Cognitive-Brücken werden einzeln mit Counts und Readern geführt.

## 6.2 External-Crates-/Framework-Vollständigkeit

Kein „halbes Framework“: Für jede Komponente wird **Caller → Output → Reader → nächste Entscheidung** verlangt.

- **Alle 15 Framework-Einträge:** `movy`, `sui-prover`, `boogie`, `certora-cvlm`, `cvc5`, `z3`, `revela`, `movescanner`, `skry`, `knowdit`, `rex`, `ityfuzz`, `parallax`, `sui-move-lint`, `belobog` (excluded).
- **Alle 21 Dependency-Komponenten:** `sui`, `parallax`, `movy`, `movy_static_analysis`, `movy_fuzz`, `movy_adapters`, `revela`, `skry`, `move-scanner`, `knowdit`, `boogie`, `sui-prover`, `certora-cvlm`, `z3`, `cvc5`, `bitwuzla`, `rust_controller`, `python_feedback`, `ladybug`, `leontief_ucb`, `jetson_edge`.
- **28 gebundene Crates + 10 Movy-Crates:** Bound-/Caller-/Test-Nachweis; keine neuen unverdrahteten Crates.
- **Externe Crates/Frameworks:** jede Komponente erhält im G0-Manifest `LIVE/PARTIAL/MISSING` mit Grund, Binary-/Quellpfad, Output und Reader. `certora-cvlm`, `ityfuzz`, `rex` und `belobog` bleiben ehrlich maskiert statt scheinintegriert.

## 7. Modul- und Integrationsordnung

### 7.1 Rust

1. **`main.rs` (15.791 Zeilen):** schrittweise in dünne Bereiche `daemon`, `control_channel`, `validation_drain`, `execution`, `receipts`, `telemetry` zerlegen. Keine Verhaltensänderung ohne Contract-/Negativtests.
2. **`storage_router/`:** Modularisierung beibehalten; `sqlite_bus.rs` bleibt der einzige DDL-/Bus-Vertrag. Keine zweite konkurrierende Writer-Implementierung.
3. **`mission_filter/`:** einzige Target-Eligibility-/Prior-Entscheidung. Leere Eligibility öffnet nicht automatisch `base_available`.
4. **`scheduler.rs` / `bandit_policy.rs`:** kanonisches `gamma=0.95`, sechs Outcome-Klassen, technische Fehler ohne Pull, kein synthetischer Reward.
5. **`framework_adapters.rs`:** T8-Fix als Baseline; Checkpoint nur aus echter Antwort, konkrete Effekte und target-bound Gate.
6. **`parallax_fork.rs` / `trigger_engine.rs`:** geplante Secondary-Felder dürfen nicht im Job-Input verloren gehen; Receipt und Queue verwenden denselben Verdict.

### 7.2 Python

1. **`sync_unified_multi_graph.py` (14.187 Zeilen):** in `observations`, `graph_writers`, `rewards`, `outbox`, `receipts` entzerren; eine atomare Reward-/Outbox-Reihenfolge.
2. **`movy_dual_solver_sync_orchestrator.py` (15.300 Zeilen):** in `targets`, `workers`, `seed_admission`, `feedback`, `cli` trennen; keine alte Rolle/Pfadlogik doppelt führen.
3. **`scheduler.py`:** EventReset/LinUCB/Thompson nur mit persistenten realen Outcomes; Ranker bleibt Default OFF bis Review.
4. **`nonlinear_graph_engine.py`:** reine Solver-/Numerikbibliothek ohne versteckte Produktionsaktivierung.
5. **Seed-Generatoren:** primitive ABI-Seeds als Fast-Path behalten; alte Pyth/Cetus/DeepBook/Scallop/Suilend/x_oracle-Multi-Hop-Generatoren in einem separaten Objekt-ABI-Adapter wieder aufnehmen.
6. **Gemeinsame Schemas:** Rust und Python validieren dieselben JSON-/SQLite-/Arrow-Verträge aus `schemas/`; keine driftigen Parallel-Parser ohne Contract-Test.

## 8. Verbindliche Ausführungsgates

### G0 — Integrations-Freeze und Manifest

- Kandidat aus `origin/main` + PKG173 + geprüften Fixes (T8-Fail-Closed, ABI-Seed-Fix, Datenmanifest) in isoliertem Worktree.
- Keine Scratch-/Dump-/Backup-Dateien, kein pauschales `git add -A`.
- Manifest: Commit, Dateiliste, SHA-256, Datenartefakte, VM-Identitäten, erwartete Binaries.
- **Abnahme:** terminaler Tree-Digest, `git diff --check`, F-27, unabhängige Manifest-Review.

### G1 — Native Builds, Tests und Quality auf VM2

- Rust: fmt, Clippy über 28-Crate-Workspace, Controller-/Movy-/T8-/Contract-Tests.
- Python: fokussierte Contract-Suiten, danach vollständige Suite mit echtem RC.
- CodeRabbit CLI auf exakt dem Kandidaten; Sonar Secretscan und — sofern Cloud korrekt verbunden — Quality Gate.
- GitLab und Azure DevOps auf exakt dem Kandidaten-Commit. GitHub-Billing wird als externer Blocker dokumentiert, nicht als Codefehler.
- **Abnahme:** alle Exits und Logs commitgebunden; kein Deploy bei rotem Gate.

### G2 — Isolierte Schnittstellen- und Negativtests

- T8: 0 False Promotions bei falscher/fehlender Attestation, gRPC-Fehler, `vm_success_no_effects`, Checkpoint-Mismatch, falscher Funktion.
- Cross-Node: identische `run_id` wird höchstens einmal konsumiert; Retry erzeugt keinen Doppelreward.
- Generation: Mismatch blockt UCB; exakte Generation erlaubt sie.
- Pfade: jede Unit liest ausschließlich kanonische Pfade.
- ABI: primitive und objektgebundene Seeds werden aufgenommen und ausgeführt.
- **Abnahme:** positive und negative Writer→Reader→Effect-Readbacks.

### G3 — Staging-/Canary-Deployment auf alter Paarung

- Release unter `/srv/shadow/releases/<sha>`, Backup und Rollback, `/opt/shadow/current` erst nach Gate.
- Neues Binary neben dem laufenden System testen; kein warmer Worker-/Daemon-Restart ohne separates Deploy-GO.
- Ein isolierter 1-Zyklus mit kopierter IPC-DB vor jedem Controller-Canary.
- **Abnahme:** Binary-/Quell-SHA, Servicezustand, Gast- und Reader-Readback.

### G4 — Cross-Node-Bridge und UCB-Wirkung

- Eine Evidence-Lane VM1→VM2 für Observations/Receipts, idempotent und generationsgebunden.
- Anschließend ein exakt generationsgleicher Jetson-Push auf beide VMs.
- **Abnahme:** VM2 `ipc_framework_observations>0`, `ipc_closed_loop_receipts>0`, UCB `SUCCESS`, Assignments/Receipts von zwei realen Readern, keine Duplikate.

### G5 — Vollaktivierung je Rolle

- VM1: alle 10 Movy-Subcommands mit echten Artefakten; bekannte RC101-Fehler separat schließen.
- VM2: PARALLAX, Prover, Triple-SMT, Skry/Revela/Scanner/Knowdit, Graph-Writer und Leontief/UCB mit echten Readern.
- **Abnahme:** jede Funktion hat Output + Reader + nächste Entscheidung; kein Start um des Starts willen.

### G6 — Offensive Forschungskampagne

- Objekt-ABI-Multi-Hop, V1↔V2-Upgrade-Skew, Cross-Protocol-PTBs, A1–F5 mit DeepSeek/GLM/Kimi disjunkt.
- Jeder Kandidat: Witness, Non-Vacuity, Original-vs-Patched-Control, Fork-Repro, ehrliche Schwere.
- **Abnahme:** unabhängiger Evidence-Reviewer; erst danach E2/E3. Keine Bounty-Behauptung ohne HackenProof-/Testnet-Anforderungen.

### G7 — EB-Replikation und Recovery

- Derselbe Commit und dasselbe Datenmanifest auf EB-VM1/VM2, getrennte Writer.
- Vergleich von Units, Graph-Counts, Bus-Counts, UCB-Receipts und Reader-Effekten.
- **Abnahme:** keine Abweichung ohne dokumentierten Grund; Restore-Runbook getestet.

### G8 — SSOT-Reanchor und Abschluss

- Master, Implementation-Plan, Kapsel, AST-/Wiring-Index, Queue, Progress, Coordination, Agentenkarten auf **eine Freeze-SHA** reankern.
- Alte IPs/Revisionen als Historie kennzeichnen, nicht löschen.
- **Abnahme:** keine widersprüchlichen „aktuellen“ Revisionen oder Servicebehauptungen.

## 9. Quality-/CI-Vertrag

1. **CodeRabbit CLI:** konkrete Befunde auf dem Kandidaten, keine Cloud-Task-Wartezeit.
2. **Sonar:** Secretscan immer; Quality Gate nur bei nachgewiesener korrekter Cloud-Anbindung.
3. **GitLab + ADO:** beide sind Pflichtgates für den Kandidaten; alte grüne Läufe zählen nicht.
4. **GitHub Actions:** Billing-Lock extern dokumentieren; kein Umgehen und kein Interpretieren als Codefehler.
5. **Azure Repos:** erst nach abgeschlossener GCM-Anmeldung spiegeln.
6. **Nach jedem Fix:** derselbe Gate-Zyklus, kein „kleiner“ ungeprüfter Deploy.

## 10. Backup-/Recovery-Vertrag

- Vor jedem Cutover: Quell-/Binary-/DB-Backup, Rollback-Kommando, SHA und Reader-Readback.
- LAN-Mirror aller Graphen mit Quell-VM, Commit, Generation und SHA; Mirror ist kein unabhängiger E2-Zeuge.
- Vorhandene Azure-Nachweise: `pkg166-vm1-image` und `pkg166-vm2-image` in Subscription `453156ba…` (`Succeeded`); PKG166-OS-Snapshots in `f0378b3f…` (`Succeeded`).
- Kein VM1-Restore ohne Quota-/Owner-Entscheidung; `shadow-vm1-eb` nicht ungefragt stoppen oder ersetzen.

## 11. Arbeitsaufteilung nach diesem Plan

| Track | Owner | Schreibumfang | Voraussetzung |
|---|---|---|---|
| Freeze/Manifest | shadow-indexer | nur isolierter Kandidat + Manifest | G0 |
| Rust/Verifier | shadow-framework-engineer | `main.rs`, `framework_adapters.rs`, Tests | T8-Baseline, G1 |
| Python/Bus/Reward | shadow-framework-engineer + knowledge | disjunkte Bus-/Scheduler-Dateien | G1/G2 |
| Graph/Domain/Jetson | shadow-knowledge-engineer | Ladybug/Arrow/Priors/Reader | G2/G4 |
| VM-/Release-Ops | shadow-gcp-operator | Releases, Units, Backups, Readbacks | G3+ |
| CI/Quality | shadow-azure-devops | GitLab/ADO/CodeRabbit/Sonar | G1 |
| Unabhängige Abnahme | shadow-evidence-reviewer | read-only, Negativ-/Anti-FP-Signoff | jedes Gate |

**Ein Writer pro Datei/DB/Service. Keine parallelen Edits an `main.rs`, `sync_unified_multi_graph.py` oder dem Orchestrator.**

## 12. Definition of Done

Das System gilt erst als integriert, wenn **alle** Punkte belegt sind:

- ein Commit und ein Manifest auf beiden Rollen;
- alle Schnittstellen mit positiven und negativen Readbacks;
- VM2 empfängt reale VM1-Observations und erzeugt UCB-Assignments/Receipts;
- Jetson-/Basis-Generationen stimmen überein;
- alle Frameworks liefern Output, der von einem Reader in eine nächste Entscheidung überführt wird;
- kanonische Pfade und `/opt/shadow/current` sind aktiv;
- CI/Quality auf exakt dem Deploy-Commit;
- EB-Replikation und LAN-Restore sind getestet;
- unabhängige Evidence-Abnahme ohne False Promotion.

**Bis dahin:** `E2=0`, `E3=0`, `full_loop_accepted=false`. Keine produktive Aktivierung aus diesem Plan heraus.

## 13. Externe, nicht durch Code lösbare Blocker

- Hermes-Key auf VM1 fehlt weiterhin; kein Dummy-VAA und keine Key-Ausgabe im Chat.
- GitHub-Actions-Billing-Lock.
- CodeRabbit-MCP-/Sonar-MCP-Anmeldung bzw. lokale Docker-Abhängigkeit.
- Azure-Repos-GCM-Anmeldung unvollständig.
- EastUS2-Quota und Owner-Entscheidung für zusätzlichen VM1-Restore.

Diese Blocker werden offen ausgewiesen; die übrigen Gates laufen ohne Umgehung weiter.
