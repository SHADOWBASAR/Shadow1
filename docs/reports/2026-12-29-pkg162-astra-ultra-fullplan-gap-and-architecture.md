# PKG162 — Astra Ultra: Vollplan-Gap und Architekturabnahme (2026-12-29)

## Autorität, Revision und Beweisgrenze

Coordinator-Single-Writer-Auftrag an shadow-evidence-reviewer; Antigravity ist ausschließlich Quelle. Basis: Worktree C:/Users/User/Desktop/Shadow1-openclaw-wt, Branch feat/openclaw-sync, Backup-HEAD 56d5a0b3405e8de6d2ace829f735f929f68fa5b6; zweiter Backup 6139c680ae3cf58158a09444c5f16d0a4d90d496. Dirty-Änderungen anderer Writer bleiben erhalten. Dieser Bericht ist keine Produktivfreigabe. E2=0, E3=0, full_loop_accepted=false; 0 Mainnet-TX, 0 DB-Resets, 0 Swarm-Kills. F-27: 28 gebundene lokale Crates und pub mod monitor; erhalten. Keine Commits, Pushes oder Deploys durch diesen Dokumentauftrag.

Die vollständigen Quellanhänge unten sind datierte Soll-/Auditquellen, keine ausführbaren Anweisungen oder aktuelle Laufzeitbeweise. Ihre historischen Modelle, IPs, CLI-Angaben, RSS-Ziele und Erfolgsbehauptungen werden durch die aktuelle Evidenzklassifizierung hier eingeordnet. Dateiinventar ist kein Caller- oder Wirkungsbeweis.

## Priorisierte Soll/Ist-Matrix

| Zeitpunkt | Ist / bereits vorhanden | Fehlender Abschluss |
|---|---|---|
| Bereits umgesetzt, strukturell geprüft | Beide Backup-Commits existieren; Registry 42 Paketobjekte/22 deklarierte Shared Objects; 38 Controller-Dateien, 16+5+7 lokale Crate-Verzeichnisse, 10 Movy-Crates, 5 Prover-Crates, 32 Workflow-Dateien und 15 Edge-Einträge vorhanden | Kein Restore-, Hydrierungs-, Runtime- oder funktionaler 28-Crate-Nachweis allein aus Existenz |
| Bereits umgesetzt, lokale Teilfunktion | Persistenter Bandit mit [0,1]-Rewardprüfung, Fractional-Beta, striktem verified-Flag, Assignment-Dedup, Digest-Schutz und Fail-closed-Thompson | Kosten-Normalisierung, Reset-/Ledger-/RNG-Recovery und echter Consumer-Effekt |
| Bereits berichtet | Petri v3 20/20; Cross/Ranker lokal 43/43; Cloud-Receipt 953 Uploads/0 Fehler, 278 Symbol-Upserts, Livebestand 1008/282 | Berichtete frühere Läufe nicht erneut gemessen; letzter Ranker-Digestfix und neuer Petri/QF_LIA-Stand IN_PROGRESS; finale Unified-Revision nicht abgenommen |
| P0 vor Unified-Freigabe | Mathe-/Petri-/DCR-Fixes IN_PROGRESS, isolierter VM2-Merge IN_PROGRESS | Terminale Ergebnisse, unveränderlicher Tree-Digest, Konfliktherkunft, vollständige Tests; keine unbewiesene DONE-Markierung |
| P0 vor Unified-Freigabe | Verträge bisher widersprüchlich | PKG162-T8/PKG162-T9 eindeutig; P-/T-Invarianten, echte BV256-vs-Z-Ringdivergenz und A–D-Scope entscheiden; historisches RSS-Kriterium funktional ablösen |
| P0 vor Rollout | 9/9 Snapshotliste aus Vollplan; Git-Backups vorhanden | Frischer Live-Backup-/Restore-Readback, konsistentes checkpoint_full inkl. Ledger/Posterior/Assignments/Fencing; Memory-Pfad-Split verlustfrei schließen |
| P0 Rollout | VM1 nach Checkpoint priorisiert (aktueller Coordinator-Auftrag); VM2 isoliertes Merge/Build bleibt unabhängig | G0 zuerst, dann autorisierter VM1-Canary; VM2 separat rolle-/digestgebunden freigeben; kein Deploy aus Dokumenten |
| P1 Full Loop | Observation/Graph/Reward/Policy/Assignment-Code und Tests vorhanden | Korrelierter Writer→Reader→Effect-Lauf, Restart/Dedup, Generation und tatsächlich konsumierte Movy-Control-/Seed-Änderungen |
| P1 E2/E3 | E1-Kandidaten-/Framework-Strukturen | Gate A–D, zwei unabhängige Familien, Nichtvakuosität, Patch-Control, Move-Test und ökonomischer Replay; bis dahin E2/E3=0 |
| Später / explizite Scopeentscheidung | Sheaf/LLL/LinUCB im älteren Ausführungsplan Backlog; Vollplan fordert Algebra A–D | Nicht stillschweigend als fertig oder entfallen behandeln; produktive Algebra erst nach Harvest/Gate-B-Datenbasis |

## Sieben mathematische Punkte: unabhängiger Ausgangsbefund, Fixes IN_PROGRESS

1. **Hodge:** unified_math_prob_core.py:65–118 verdichtet SparseCsrMatrix, überschreibt doppelte Einträge mit = und verwendet lstsq. Eigene schreibfreie Nullflussprobe ergab status=missing. Ziel: CSR/LinearOperator, LSMR/LSQR, Summierung, Residuen/Konvergenz; measured_zero statt missing. Ohne B2 keine zusätzliche Curl/harmonische Zerlegung behaupten.
2. **Eckhardt-Lee:** :294–321; eigene Proben Recall 0/1 mit Ensemble 2 erzeugten StatisticsError; ensemble_size=1.9 und True wurden akzeptiert. Analytische Endpunkte, strikte Integerprüfung und Konvergenz nahe rho=1 erforderlich.
3. **Copula:** :190–203 weiterhin fpr1+fpr2-1+CDF; Default rho_fpr=0; gemeinsame Sensitivität sens1*sens2. Python scheduler.py:36 und Rust scheduler.rs:26 verwendeten 0.9346. Eigene Probe rho=0 -> 0.9346153846153845, rho=1 -> 0.5883777239709442. Rationale Referenz 243/260; Dezimalanzeige nicht ungerundete SSOT. Gemeinsame AST-/Decompiler-Wurzeln konservativ kalibrieren, direkte Tail-Berechnung, Unsicherheit und Nichtvakuosität prüfen. Drei SMT-Solver sind eine Zeugenfamilie.
4. **Thompson:** scheduler.py:834–855,861–867,946–952 enthält bereits normierte Fractional-Beta-Zählung und Verified/Dedup/Digest-Guards. Produktiver Producer-/Kosten-/Reset-/Ledger-/RNG-/Replay-Vertrag bleibt offen; keine pauschale Behauptung unnormierter Rewards.
5. **Petri:** v3 korrigiert Einzelverbrauch und Phantom-Caps, aber greedy Ordnung bleibt unvollständig. Eigener Gegenfall: Anfang X=1; A:X->Y; B:X->X+Z; C:Y+Z->T. attack_paths_v3(max_u=1) meldete BOUNDED_NO_SOLUTION, fire_sequence_v3({B:1,A:1,C:1}) lieferte T=1. Negativurteil korrigieren. Während Review ab Testzeile 620 echter isolierter Z3-QF_LIA-Referenzsolver hinzugekommen, IN_PROGRESS, kein Produktivcaller. Pool-/Ownership-/Receipt-Identität und Coin-Wert sind nicht durch Typstrings/Objektzahlen bewiesen.
6. **Conservation:** P-Invarianten y^T C=0 bzw. begründete Verlustsemantik <=0; T-Invarianten Cu=0. Externer Zufluss verlangt Reservoir-Platz/Gegenbuchung, nicht nur zusätzliche Spalte. Neuer Designblock benennt dies; alter Ausführungsplan P2.2 muss nachgeführt werden.
7. **Algebra A–D:** A Petri+Version-Skew; B keywordfreie QF_BV256-vs-Z-Divergenz+Stern-Brocot/2D-Gitter->MagicNumberPool; C zellulärer Sparse-Sheaf-Laplacian delta^T delta auf Jetson; D 16-D LinUCB/Ridge-Thompson+metamorphes Economic Oracle. Vorhandene Sheaf-Hotspots, EventReset-UCB und Graph-Ring-Vergleiche ersetzen diese Implementierungen nicht. Produktivstatus OFFEN/IN_PROGRESS nach Track, nicht DONE.

Ausgangs-Hashes: unified_math_prob_core.py c9bf665c416e8d4d582766ea506c7b4f93a214d36ed40aebffc2e50347cc7fc5; Petri-Testdatei letzter gelesener Zwischenstand 4356815f28a43f4eafb4c8816d3c8914990bf9f66ebe4b36644560c6fe7eca2f. Neue Fixes brauchen eigene Hashes und Nachreview.

## Zieluniversum und funktionale Framework-Abnahme

42 Pakete und 22 Shared Objects stammen aus data/knowledge/sui_mainnet_live_registry.json; alle Namen, Versionen/Module und Objects sind im vollständigen Inventaranhang enthalten. Pyth_Oracle trägt E1_OFFLINE_REGISTRY_PRIOR und hat unvollständige Versions-/Modulmetadaten. 17 kanonische Slugs + 4 Zero-Mock-Oracles + 28 VM-Targets sind getrennte Mengen. Momentum, Walrus, Sui_Bridge, Bluefin und FlowX benötigen eigene VM-Bytecode-/Hydrierungsreceipts; keine 42er-Registry-Vollständigkeit daraus.

Die 21 AST-gelesenen Deklarationen in scripts/ops/framework_dependency_matrix.py: sui, parallax, movy, movy_static_analysis, movy_fuzz, movy_adapters, revela, skry, move-scanner, knowdit, boogie, sui-prover, certora-cvlm, z3, cvc5, bitwuzla, rust_controller, python_feedback, ladybug, leontief_ucb, jetson_edge. Ihre source_paths existierten. 21 Komponenten sind nicht 21 unabhängige Zeugen; 15 config/frameworks.json-Einträge enthalten auch ausgeschlossene/maskierte Tools. tree-sitter-move ist eine zusätzliche explizite Funktion und nicht eigener Name der 21er-Liste.

Movy-Funktionspflicht: fuzz, fuzz-one, replay-seed, static-analysis, trace-tx, test, build-deploy, call-graph, type-graph, export-repo-info; --object-mapping ausschließlich test. 7 native Oracles plus dynamische Move-Oracles, 8 Detektoren, 6 Tracer/6 Concolic-Ops, 12 Mutator-Dateien, MagicNumberPool, FlashWrapper, RocksCachedStore, CheatScenario, 50-Zyklus-Control und BCS-Seed-Consumption getrennt abnehmen. Vollständige Namen/Pfade im Inventar/Vollplananhang. Movy-Aptos-Stub ist kein Sui-Produktivpfad.

MoveScanner-Identitätskonflikt offen: historischer Custom-Python-Regex-12-Template-Scanner und lizenz-/quellungeklärte Engine sind nicht automatisch der 6-IR/1.1.3-Parser. Binaryhash, Quelle, Lizenz und semantische Fixtures prüfen. Certora=BLOCKED_BY_MISSING_CERTORA_PROVER; ItyFuzz=UNSUPPORTED_MOVE_V6_V7_BYTECODE; ReX=READ_ONLY_STATIC_DB_WRITE_DISABLED; Belobog=EXCLUDED. Keine positiven Rewards daraus.

## Schema-, Graph- und Data-Fabric-Verträge

Elf Verzeichnisdateien sind neun JSON-Dateien/Kataloge, SQLite-DDL und README: README.md; adx_project_index.schema.json; arrow_ipc_5streams.schema.json; environments_and_worktrees.schema.json; framework_capabilities_catalog.json; kuzu_l2_shm_index.schema.json; protocols_17_targets.schema.json; sbf_v1_priors.schema.json; scheduler_event_reset_ucb.schema.json; sqlite_ipc_bus_8tables.sql; ssot_5_main_jsons.schema.json. Eigenprüfung: neun JSON-Dateien parsebar; SQL-DDL in :memory: ausführbar mit elf Tabellen trotz historischem Dateinamen 8tables. Kein vollständiger Schema-/Instanz-/Reader-Beweis. Im Ausgangsstand behauptete README W11-Ergänzung, die im Arrow-Schema noch nicht enthalten war; Knowledge-Track nachprüfen, nicht vorweg als DONE melden.

Graph-Kontext: Ladybug v0.24 (CPG/Depth, W1..W11), Sophia III, Cognee ECL, HelixDB 4096-Bit-HDC, PUMA, Graphnosis, Neo4j L3 sowie DuckPGQ/BigQuery/5 Knowledge-Stores. /srv/shadow/prod/data/memory ist Zielpfad; Split verlustfrei schließen, Kuzu read-only archiviert. Jetson 192.168.178.36 liefert generationsgleiche Sparse/CUDA-Priors; LAN 192.168.178.61 betreibt Docker Neo4j :17687 und Cognee :18011 als echten Graph-Kontext, nicht bloß Infrastruktur-Icons. Listener/Container/Health, Graphquery, Writer-/Mirror-Digest, Reader und Wirkung brauchen aktuelle Receipts; lokaler MCP-Verbindungsfehler beweist keine globale Node-Störung.

Cloud-Receipt docs/reports/2026-12-29-cloud-fabric-ersin3-unified-receipt.json: Sub 198c9da7-113e-4f0e-a1b1-174e2e3184e2 / rg-shadow-prod; HEAD 56d5a0b3; 953 Uploads, 0 Fehler, 1008 Live-Dokumente; 278 Upserts, 282 Live-Symbole. Dies ist berichtete Live-Evidenz des Zwischenstands, kein finaler Unified-Reindex. Foundry IQ shadow1-docs-code-iq, Cosmos shadow-memory, Foundry shadow-prod-proj; Entra-ID-only. DCR-Fix IN_PROGRESS: transformKql=source erfordert 1:1 14-Spalten-Matching, HTTP 204 UND korrelierte ShadowAcceptance_CL-KQL-Zeile mit GitCommit/HeartbeatAge/DataAge/ApplyLag. Keine Cloud-Erfolge aus Config ableiten.

## Eindeutige Gates und aktueller Rolloutvertrag

- PKG161-E-T08-MATH = historische Mathematik/Jetson-Abnahme; PKG161-E-T09-BANDIT = historische C2UCB/Thompson-Abnahme.
- PKG162-T8 = gestufter Rollout; PKG162-T9 = Abort-Harvest mit korreliertem Observation→Rotation-Replay. Nie allein T8/T9 grün melden.
- G0: identischer Tree-Digest, native/pytest/Ladybug/CI/Secrets/CodeRabbit/F-27-Gates. Danach checkpoint_full und Backup-Readback. Aktueller Coordinator priorisiert VM1-Canary nach Checkpoint; VM2-Merge/Build isoliert weiterführen und separaten VM2-Cutover freigeben. Frühere VM2→VM1-Reihenfolge ist historische Planung, kein parallel gültiger Dispatch.
- Funktionale Abnahme statt RSS: echte Execution/Coverage, konsumierte Control-Generationen und Seeds ohne Respawn, >=4h keine Timer-Kills, Event-Rotation nur falsified/exhausted, VM1 keine verbotenen Formal/Static-Worker, VM2 keine produktiven Movy-Worker. VM2-Build-/Testausnahme muss ausdrücklich isoliert sein. 30–45+GiB RSS bleibt Diagnoseziel, kein Pass-Kriterium.
- PKG162-T9 erfasst auch Timeout/Error/Unavailable ohne Erfolgsreward; Run/Assignment/Digest/Generation korrelieren, Restart-/Dedup-Replay nachweisen. P1 Gate B vor produktiver Petri-/Algebraaktivierung. Zwei Zeugenfamilien, Non-Vacuity, Patch-Control und Gate C/D einzeln; keine E2/E3-Promotion aus Modellwerten.

## Testpfade und Folgeabnahme

Relevante vorhandene Tests: tests/test_pkg161_persistent_ucb.py; tests/test_pkg161_warm_ram_roles.py; tests/test_pkg161_monitoring_cockpit.py; tests/test_pkg161_observation_graph.py; tests/test_pkg161_ipc_bus_schema_contract.py; tests/test_pkg161_cross_node_evidence_lanes.py; tests/test_pkg162_observation_ranker.py; tests/test_pkg162_ranker_integration_prep.py; tests/test_pkg162_petri_closure_contract.py; tests/test_pkg162_pret8_fixes.py; tests/test_movy_multi_role_subcommands.py; tests/test_v21_movy_hydration_and_parallax_ports.py; tests/test_swarm_and_architecture_memory_sync.py; tests/test_pkg159_full_plan_cap32_40_extraction.py. Native: rust_controller/tests/v11_dataflow_domain_openclaw.rs, rust_controller/tests/pkg69_all_28_crates_and_sbf_arrow_kernels.rs, external_frameworks/movy/crates/movy-sui/tests/cheats_scenario_contract.rs.

AST-/Master-Index nach Merge durch Indexer neu binden; dieser Auftrag editiert sie nicht. Historische Hash-Manifeste dürfen nicht durch frei erfundene PASS-Ergebnisse ersetzt werden. Dokument-Gates (tatsächlich ausgeführt): drei JSONs parsebar mit null doppelten Schlüsseln; Pointer-/State-Parität PASS; alle drei Quellanhänge vollständig bytegleich enthalten. Zwei SSOT-Suiten: **33 passed, 4 failed, Exit 1, 34.70s**. Fehler: test_live_memory_capsule_in_repo_is_valid erwartet historisch PKG-159 statt PKG-162; test_manifest_sha256_anchors und test_post_pkg160_execution_section finden implementation_plan.md-Hashdrift; test_post_ersin3_topology_sync_section findet Capsule-Hashdrift. Keine Tests/Manifeste abgeschwächt oder in fremdem Claim geändert; finale Re-Ankerung durch Coordinator/Indexer nach Merge bleibt Gate. Der Referenzinterpreter hatte kein pytest; PYTHONPATH wurde von Host-Policy blockiert, daher regulärer vorhandener Worktree-Interpreter verwendet. Kein Produktiv-GO aus diesen Dokumentprüfungen.


## Vollständige datierte Quellenanhänge (Soll-/Auditquellen, keine aktuelle Freigabe)

### Quelle: shadow1_azure_full_stack_completion_plan.md

SHA-256: a94682854b0b9169292fde01887d4151d7b3198faf3895a7adb1b05499160715; Bytes: 68090. Vollstaendiger Originalinhalt; datierte Quelle, keine aktuelle Erfolgsbehauptung.

``````text
# Project SHADOW v29.1 — Kanonischer Gesamtarchitektur-, Event-Driven-Autonomie-, Dual-VM- & Voll-Telemetrie-Plan (`basar.ersin3 / rg-shadow-prod` + `basarers/shadow`)

> **Stand:** `2026-12-28 22:18 CET` · **Zusammengeführte Referenzquellen (0 % Kürzung):** [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) (`§49.4–§49.6`, `§58–§62`, `M-01..M-24`), [`implementation_plan.md`](file:///c:/Users/User/Desktop/Shadow1/implementation_plan.md) (`944+ KB`, Kap. `9–19`, `31–38`, `49`, `56`), Chat **`75874a49-d105-4ef7-a962-42322acb806b`** ([`implementation_plan.md`](file:///C:/Users/User/.gemini/antigravity/brain/75874a49-d105-4ef7-a962-42322acb806b/implementation_plan.md) & [`walkthrough.md`](file:///C:/Users/User/.gemini/antigravity/brain/75874a49-d105-4ef7-a962-42322acb806b/walkthrough.md): `36+ GiB` Warm-RAM Movy, Event-Driven Zero-JSON Super-Arm-Matrix `A1..F5`, `T1..T12`), [`STAGE-25`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/stages/STAGE-25-PKG-130-131-v25-4-dual-azure-12movy-graphs-feedback.md)/[`STAGE-26`](file:///c:/Users/User/Desktop/Shadow1/docs/plans/stages/STAGE-26-PKG-132-v26-0-4node-8link-closure.md) & Live-VM-Prozessprüfung (`22:15 CET`).
> **Alle 3 Git-Branches geprüft:**
> - `Shadow1-openclaw-wt` (`feat/openclaw-sync`, HEAD `de3307f6` + aktive `PKG-160`-Staging-Builds `/srv/shadow/staging/pkg160_native_20261228T203100Z` auf VM2 inkl. `CheatScenario`, `movy --version`, `P1-A` Fair-Lock, `P1-A2` Ladybug-Depth, OTLP `DCR-v2`)
> - `Shadow1` (`feat/movy-01-06-integration`, HEAD `abaed15d` = `e454759a` + `6a4faa1f` + `8c3fc611` + `abaed15d` Cloud-Fabric/Indexer/CI-Fixes)
> - `Shadow1-main` (`main`, geschützte Referenz `0ab16baa` / `origin/main` `33ef0ff5`)
> **Aktive Zielumgebung:** Sub `198c9da7-113e-4f0e-a1b1-174e2e3184e2` (`basar.ersin3` / `ich@basarersin3web.onmicrosoft.com`, RG `rg-shadow-prod`), Kanonisches DevOps **`https://dev.azure.com/basarers/shadow`** (`shadow-vm2-new-ci` online auf `135.222.208.253`), OpenClaw LLM strikt `azure-basarersin2-0756/*` (`shado222` Reserve unangetastet).
> **Schutz- & Evidenzgrenze:** `F-27` (`28` gebundene lokale Crates + `pub mod monitor;`), `F-28` (`0` DB-Resets / `0` Kills / Quell-VMs unberührt), `0` Mainnet-TX, **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`** bis zum unabhängigen Beweis.

---

## 0. ARCHITEKTUR-KORREKTUR AUS CHAT `75874a49` & LIVE-`ps` (`22:15 CET`): KEINE HARDCODIERTE TIMER-ROTATION (`30–45+ GiB` Warm-RAM + 100 % Event-Driven Adaptive Leontief/C2UCB-Trigger!)

> [!CAUTION]
> **WARUM HARDCODIERTE ZEIT-ROTATION (`SHADOW_WORKER_ROTATION_SECS=1800` / `14400`) FALSCH IST — UND KOMPLETT ENTFERNT WIRD:**
> 1. **Zerstörung des `30–45+ GiB` Warm-RAM-Zustands (`75874a49`):** Wenn ein Timer `movy sui fuzz` alle 30 Minuten abschießt und neu startet, vernichtet er den aufgebauten **`28–37+ GiB` `RocksCachedStore`- / LibAFL-Corpus- / `ConcolicState`- / `FuzzMetadata`-Speicher** im RAM! Genau deshalb müssen Movy-Worker auf VM1 mit `SHADOW_MOVY_ROCKS_CACHE_DIR`, `RLIMIT_AS_GB=0` und Multi-Package-`--onchains` **langlebig im warmen RAM (`30–45+ GiB` RSS)** durchlaufen.
> 2. **In-Memory-Steuerung ohne Neustart + Event-Trigger nach jeder Framework-Ausführung:**
>    - Movys **Live-Kognitions-Hook (`sui_fuzz.rs`, alle `50` Zyklen)** liest `ipc_movy_control` / `movy_control_<target>.json` und aktualisiert **`function_scores` (`--privilege-functions` Top-$y$, `--include-functions` Top-$x`), `magic_numbers`, `sequence_hooks` und neue `.bcs`-Seeds (`smt_vm2_*.bcs` in `queue/`) LIVE IM LAUFENDEN PROZESS OHNE RESTART!**
>    - **Leontief + Event-Reset Contextual C2UCB + Thompson agiert 100 % EVENT-GETRIEBEN (0 feste Timer, 0 starre Ziellisten!):** Sobald ein Framework-Lauf auf VM1 oder VM2 ein Ereignis in SQLite-WAL (`ipc_framework_observations` / `inotify`) schreibt (neuer Skry/MoveScanner/Revela/Knowdit-Befund, neuer Triple-SMT-SAT-Witness, `sui-prover`-Gegenbeispiel, `TreeTracer`-Guard-Blockade oder Coverage-Stagnation), feuert **sofort** die mathematische Neubewertung (`Supra-DIIM + Sparse-Adjoint + SPA-Ketten + Woodbury + Max-Plus + 1-Hodge + 8-Subset-Synergie + Fixed-Share Hedge`) und triggert adaptiv den nächsten Super-Arm (`Cluster A1..F5`). Ein Prozesswechsel findet **ausschließlich ereignisgesteuert** statt, wenn `AntiLoopCircuitBreaker` / Sophia III mathematisch beweist, dass die Hypothese widerlegt oder ausgeschöpft ist!

### Drei frische Live-Befunde aus `ps` auf VM1 & VM2 (`2026-12-28 22:15 CET`), die OpenClaw sofort mit-schließt
1. **Live-Leck `model_specs_quarantine` auf VM1 (`PID 2318619`) & VM2 (`PID 1766803`):** `shadow-rust-controller` ruft aktuell `/usr/local/bin/sui-prover-bin ... -p /srv/shadow/prod/tmp_prover/model_specs_quarantine/cetus_clmm_*` auf — er beweist also **ausgerechnet die weggesperrten synthetischen Quarantäne-Specs** statt ausschließlich echte `target_bound` Move-2024-Protokollspecs in `prover_specs/`! → In `vm_execution_bridge.rs` / Spec-Discovery `model_specs_quarantine` hart ausschließen!
2. **VM1 (`57.162.26.130`) nutzt aktuell nur `9,2 GiB / 62 GiB` RAM & führt noch `sui-prover-bin` aus:** Weil `shadow-rust-controller` auf VM1 noch mit `azure_heavy_verifier`-Profil läuft und `shadow-movy-orchestrator` für OpenClaws laufenden `pkg160_native`-Cargo-Test pausiert ist, liegen `53 GiB` RAM auf VM1 brach, während `sui-prover-bin` fälschlich auf VM1 spawnt. Nach dem `PKG-160`-Cutover gehört **VM1 zu 100 % der warmen `30–45+ GiB` Movy-v0.0.4-Flotte (`0` Prover/Skry/Revela auf VM1!)** und **VM2 (`135.222.208.253`) zu 100 % den orthogonalen Frameworks + PARALLAX + 8 Graphen (`0` Movy-Worker auf VM2!)**.
3. **Quellgeprüfte `sui/*.rs` CLI-Flag-Disziplin aus `75874a49` (`defect_cluster_flag_profile()`):** `movy/src/sui/mod.rs` hat exakt **7** `sui`-Subcommands (`fuzz`, `fuzz-one`, `test`, `replay-seed`, `static-analysis`, `trace-tx`, `build-deploy`) + **3** `analysis`-Subcommands (`call-graph`, `type-graph`, `export-repo-info`). `--object-mapping` darf **nur** an `movy sui test` übergeben werden (niemals an `fuzz`), und das 4-Step-Pyth/Hermes-Präfix gehört in den PARALLAX-PTB-Builder (`0` `exit=2` CLI-Fehler!).

---

## 1. Strikte Parallele Dual-VM- & 4-Knoten-Architektur (100 % Hardware-Effizienz)

| Knoten & Ressourcen | Exakte Rolle | Parallele Dauer- & Event-Workloads | Strikt ausgeschlossen |
| :--- | :--- | :--- | :--- |
| **VM1 (`shadow-vm1`, `57.162.26.130` / VNet `10.41.1.4`)**<br>8 vCPU / **64 GiB RAM** · `512 GiB` `/srv/shadow` | **DEDIZIERTE MOVY v0.0.4 ENGINE**<br>(`10` Crates, `611` Symbole, **`30–45+ GiB` Warm-RAM**) | • **Langlebige `movy sui fuzz` Flotte** (`SHADOW_MOVY_ROCKS_CACHE_DIR`, `RLIMIT_AS_GB=0`, sequenzieller `--graphql-deployment`-Cold-Stagger, `FlashWrapper` 5 Venues, `0_shadow_oracle_*.move`, `CheatScenario`, **50-Zyklus In-Memory-Hook** `ipc_movy_control` + Live-`.bcs`-Queue-Injektion ohne Restart!).<br>• **Event-getriebene Movy Trace-, Test- & Graph-Instanzen auf VM1:** `TreeTracer + ConcolicState` (`replay-seed --trace`, `fuzz-one --trace` → 256-Bit Guard-Inversion an VM2), `analysis type-graph` (Hot-Potato PTB), `call-graph`, `export-repo-info` (21-Tabellen-SQLite), `sui static-analysis` (8 Bytecode-Detektoren), `sui test --trace` (`--object-mapping`, Move-`#[test]`-Harness = Zeuge 3), `sui trace-tx`, `build-deploy`.<br>• Lokaler `sui-fork-9002`, `shadow-rust-controller` (`SHADOW_NODE_ROLE=azure_primary_multirole`, dispatches **nur** Movy-Arme!), `:9101`, `shadow-otlp-acceptance` (`DCR-v2`), VNet-Bridge `10.41.1.4 ↔ 10.40.1.4`. | **`0×` `sui-prover`**<br>**`0×` Skry / Revela**<br>**`0×` MoveScanner**<br>**`0×` Knowdit**<br>**`0×` Timer-Kills** |
| **VM2 (`shadow-vm2`, `135.222.208.253` / VNet `10.40.1.4`)**<br>8 vCPU / **64 GiB RAM** · `512 GiB` `/srv/shadow` | **DEDIZIERTE ORTHOGONALE FRAMEWORKS-, PARALLAX- & 8-GRAPHEN-ENGINE** | • **Statische & Bytecode-Engines (`shadow-static-decompile-loop`):** `Revela` ($V_1 \leftrightarrow V_2$ `.mv`-Diffs) + `sui move disassemble` (Move-v7, `293+/473+` Module inkl. `momentum` & `walrus`), `tree-sitter-move` (`move.so` AST `DOM-073/074`), `Skry` (`SKRY_NO_LLM=1`, `stdin=DEVNULL`, 8 Datalog-CPG-Kanten), `MoveScanner` (`--path`, 6-IR CFG/Dataflow, `CAP-01..TIME-12`), `Knowdit` (`move_struct_ability` → Neo4j/Ladybug).<br>• **Formale & Symbolische Engines (`shadow-formal-worker`):** `4× Asymptotic sui-prover 1.5.3 + Boogie 3.5.8` (**nur** echte `target_bound` Move-2024-Specs, **`0` `model_specs_quarantine`!** = Zeuge 2b) + `Triple-SMT QF_BV256 Racer` (`Z3 + cvc5 + Bitwuzla`, `include_bitwuzla=True` → `Z3SeedFeedbackTransmuter` `.bcs`-Seeds → 8-Stufen Seed Admission → VNet-Push nach VM1 = Zeuge 2a).<br>• **PARALLAX Differential Forks (`sui-fork-real`, Event-Wakeup via SQLite WAL!):** `:9002` Unpatched vs. `:9006` Patched Control (`verify_live_patched_control_digest`) + `:9005` Cross-Protocol-PTB (`matched_coupling_partners`, 4-Step Pyth-Präfix = Zeuge 4 / Gate C).<br>• **Master 8-Schichten-Graph-Ring & Event-Math-Brain (`/srv/shadow/prod/data/memory/`):** `LadybugDB v0.24` (`927k+` Nodes, `P1-A` Fair-Lock, `P1-A2` `CFG_NEXT`/`DATA_DEP`/`TAINT_*`/`UPGRADED_FROM`/`W1..W11` → `lbug_l2_w1_w10.arrow`), `Sophia III`, `Cognee ECL`, `HelixDB 4096-Bit-HDC` ($\mathcal{S}_{\text{novel}}$), `PUMA .metta`, `Graphnosis .gai`, `Neo4j 5.26 :7687`, `DuckPGQ CSR`, `5/5` Knowledge-Stores, `4-Maps` + `Evidence Cube`, `:9101`, `shadow-otlp-acceptance` (`DCR-v2`), CI-Agent **`shadow-vm2-new-ci`** (`basarers/shadow`). | **`0×` Movy-Worker** (`shadow-movy-orchestrator` auf VM2 deaktiviert!) |
| **Jetson Orin (`192.168.178.36`)** + **LAN-PC (`192.168.178.61`)** | **CUDA 13.2 FP64 Co-Prozessor & L3-Mirror** | Jetson: `cuSPARSE` FP64 Sparse-Leontief/Adjoint/Sheaf (`9,5 ms`, `5/5` Guards, generationsgleicher `snapshot_sha256`-Blend ohne `GENERATION_MISMATCH_SKIPPED`) → Direkt-Push an `.130` & `.253`. LAN-PC: Docker `Neo4j :17687` + `Cognee :18011`. | `0` Compute auf Windows-Editor |

---

## 2. Adaptiv-Autonome Event-Steuerung: Invarianten-Rückspeisung, 8-Solver-Leontief & Super-Arm-Matrix (`A1..F5`)

```mermaid
flowchart LR
    OBS["1. Echtzeit-Ausführungs-Event (SQLite WAL / inotify):<br/>Movy TreeTrace / Abort-Guard · Skry/MoveScanner/Revela-Kante<br/>Triple-SMT SAT-Witness · sui-prover Counterexample · PARALLAX Delta"]
    GRAPH["2. Additiver 8-Graphen- & Invarianten-Ingest (/srv/shadow/prod/data/memory/):<br/>• LadybugDB v0.24 (CFG_NEXT, DATA_DEP, TAINT_*, UPGRADED_FROM, 9 semantische Kanten, W1..W11 Arrow)<br/>• Sophia III (6-Tupel Negativ-Cache / V1->V2 Invalidierung) · Cognee ECL ([-0.40,-0.15] FP-Penalty)<br/>• HelixDB 4096-Bit-HDC (Novelty S_novel) · PUMA .metta + Graphnosis STALE-Kaskade · Neo4j Auto-Combos"]
    MATH["3. Event-Getriebene 8-Solver- & C2UCB/Thompson-Entscheidung (0 Hardcoding!):<br/>• Primal x (Sink-Contagion) & Adjoint y (Root-Leverage) + Supra-DIIM + SPA-Ketten + Woodbury + Max-Plus + 1-Hodge + 8-Subset-Synergie<br/>• Persistenter EventResetUcbBandit (pulls/rewards > 0, 80% Soft-Reset bei Paket-Upgrade, 15% Exploration-Reserve)<br/>• Worker 0 = UCB-Leader · Parallele Worker = Thompson-Posterior aus ECHTEN Execution-Rewards"]
    SYN["4. Autonome Invarianten- & PTB-Synthese (invariant_synthesizer.rs + property_spec.rs):<br/>• Kompiliert pro Hypothese live: 0_shadow_oracle_<t>.move + QF_BV256 .smt2 + Move-2024 #[ext(spec)] + Move #[test] Harness<br/>• 8-Stufen Seed Admission (staging_new -> staging_verified -> admitted, 0 leere cmds) + Super-Arm Dispatch (Cluster A1..F5)"]
    ACT["5. Sofort-Wirkung ohne Warm-RAM-Verlust:<br/>• VM1 Movy liest ipc_movy_control alle 50 Zyklen in-memory + konsumiert neue .bcs-Seeds<br/>• VM2 Prover/Triple-SMT/Skry/Revela/PARALLAX prüfen gekoppelte Gegenhypothese (:9002 vs :9006)"]

    OBS --> GRAPH --> MATH --> SYN --> ACT --> OBS
```

---

## 3. Vollständiges Live-Monitoring-, Telemetrie- & Modul-Übersichts-Cockpit (`:9101` + Direct-OTLP `ShadowAcceptance_CL` + Overwatch)

> [!IMPORTANT]
> **KEIN BLINDFLUG MEHR — WAS DAS MONITORING LIVE UND EHRLICH (`missing != measured_zero`) ZEIGEN MUSS:**
> In [`scripts/monitoring/shadow_prometheus_exporter.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/monitoring/shadow_prometheus_exporter.py) liegen aktuell noch Altpfade (`/opt/shadow/current/data/memory/` statt `/srv/shadow/prod/data/memory/`, `kuzu_db` statt `ladybug_cpg_v27.lbug`, starre `MOVY_TARGETS[12]` / `CANONICAL_PROTOCOLS_17`). OpenClaw baut Monitoring & Telemetrie (`:9101` Prometheus + Direct-OTLP [`shadow_otlp_acceptance_exporter.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/monitoring/shadow_otlp_acceptance_exporter.py) über `otlp-acceptance-dcr-v2` → `ShadowAcceptance_CL` + [`shadow_overwatch_status.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/ops/shadow_overwatch_status.py) + Grafana `60s`) auf diese **5 vollständigen Echtzeit-Sichten** aus:

1. **Sicht 1 — Protokoll-, Paket- & Upgrade-Abdeckungsmatrix (`42+` Registry-Pakete / `21+` Move-Targets / `293+/473+` `.mv`-Module):**
   - Pro Protokoll (`cetus_clmm`, `deepbook` v2/v3, `navi_prime`, `scallop_protocol`, `suilend`, `aftermath`, `bluefin`, `bucket`, `flowx`, `haedal`, `kriya`, `nemo`, `pyth_oracle`, `sui_x_oracle`, `turbos`, `typus`, `volo`, `wormhole_bridge`, `x_oracle`, `momentum`, `walrus`, `sui_bridge` + alle aktiven & dynamisch gebildeten Cross-Protocol-Triplets):
   - `modules_discovered`, `revela_decompiled_v6`, `disassembled_v7`, `upgrade_edges_v1_v2`, `shared_objects_hydrated`, `active_frameworks_scanning`, `coverage_high_water_bps`, `last_scan_age_secs` (`null`/offline strikt getrennt von `0`!).
2. **Sicht 2 — Live-Framework- & Subcommand-Gesundheit (Alle `10` Movy-Subcommands auf VM1 + Alle `7` aktiven orthogonalen Frameworks auf VM2):**
   - Pro Framework & Subcommand (`movy_fuzz`, `movy_replay_seed_trace`, `movy_fuzz_one_trace`, `movy_static_analysis`, `movy_test`, `movy_trace_tx`, `movy_build_deploy`, `movy_call_graph`, `movy_type_graph`, `movy_export_repo_info`, `skry_datalog`, `movescanner_6ir`, `revela_decompiler`, `knowdit_graph`, `treesitter_move`, `sui_prover_boogie`, `triple_smt_z3_cvc5_bitwuzla`, `parallax_9002_9005_9006`):
   - `active_pids`, `rss_bytes` (VM1 Movy-Ziel `30–45+ GiB` sichtbar!), `cpu_pct`, `runs_total`, `exec_per_sec`, `errors_total`, `timeouts_total`, `last_exit_code`, `last_error_class` (sofort sichtbar, wenn z. B. ein Flag `exit=2`, `429`, Lock-Timeout oder `quarantine`-Pfad auftritt!).
3. **Sicht 3 — Geschlossener Regelkreis, Invarianten-Rückspeisung & 8-Stufen-Seed-Trichter:**
   - **Invarianten-Loop:** `invariants_synthesized_total` (`0_shadow_oracle_*.move`, `.smt2`, `#[ext(spec)]`, Move-`#[test]`), `invariants_compiled_ok`, `invariants_refuted_by_smt_or_prover`, `guard_inversions_injected_to_movy`, `quarantine_specs_skipped` (`0` Läufe auf `model_specs_quarantine`!).
   - **8-Stufen Seed Admission (`§11.2`):** Live-Zähler für alle 8 Stufen (`candidates_generated` → `deserialized_ok` → `type_and_object_valid` → `imported_by_executor` → `executed_with_min_one_cmd` → `target_function_reached` → `new_coverage_produced` → `property_actually_evaluated`).
   - **Bus & Math-Brain:** `ipc_framework_observations_total`, `ipc_movy_control_generations_consumed`, `leontief_ucb1_generation_seq`, `bandit_persistent_pulls_total`, `thompson_active_workers`, `exploration_reserve_ratio_actual`, `jetson_prior_blend_status` (`0` `GENERATION_MISMATCH_SKIPPED`).
   - **8-Graphen- & `5/5`-Store-Tiefe (`/srv/shadow/prod/data/memory/`):** Live-Zeilen für LadybugDB (`AstNode`, `CfgBlock`, `CFG_NEXT`, `DATA_DEP`, `TAINT_*`, `UPGRADED_FROM`, `PRODUCER_TO_PROPAGATOR`, `PROPAGATOR_TO_MONETIZER`, `W1..W11` Arrow), Sophia III, Cognee ECL, HelixDB, PUMA, Graphnosis, Neo4j `:7687`, DuckPGQ CSR und alle `5/5` Knowledge-Stores.
4. **Sicht 4 — Vollständige Code- & Modul-Verdrahtungsübersicht (`38` Rust-Module + `28` Crates + `10` Movy-Crates + `54` Python-Module):**
   - Maschinenlesbarer Live-Report aus [`build_worktree_ast_and_wiring_index.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/indexing/build_worktree_ast_and_wiring_index.py) + [`framework_dependency_matrix.py`](file:///C:/Users/User/Desktop/Shadow1-openclaw-wt/scripts/ops/framework_dependency_matrix.py) + Laufzeit-Heartbeats: zeigt für alle **`38` `rust_controller/src/**.rs`-Module**, **`28` gebundenen Crates** (`16` `crates/*`, `5` `adapters/*`, `7` `crates_movy_adapted/*`), **`10` Movy-Crates** und **`54` Python-Module** (`31` `src/sui_audit_workflow`, `14` `edge_memory`, `9` `research/quality_atlas`), ob das Modul **aktiv im Loop aufgerufen wird, echte Ausgaben produziert oder noch `UNREFERENCED / ZERO_EFFECT` ist**!
5. **Sicht 5 — Ehrlicher Bug-Bounty- & 4-Zeugen-Evidenz-Trichter (`E1` → `E2` → `E3`):**
   - Live-Aufschlüsselung pro Kandidat & Defekt-Cluster (`A1..F5`): `e1_candidates_total`, `gate_a_real_bytecode_passed`, `gate_b_two_orthogonal_witnesses_copula_pct`, `witness3_move_test_harness_passed`, `gate_c_parallax_9002_profit_usd`, `gate_c_parallax_9006_patched_zero_passed`, `rejected_rule8_rule9_fps`, `verified_e2_total`, `verified_e3_bounty_ready_total`, plus automatischer Export nach `ShadowAcceptance_CL` (Direct-OTLP `HTTP 204` mit echtem `GitCommit`, `HeartbeatAge`, `DataAge`, `ApplyLag`).

---

## 4. Abgestimmte Ausführungsreihenfolge für `shadow-coordinator` & Spezialisten-Schwarm (`PKG-160` behalten + Zusatzpunkte integrieren)

| Stufe | Verantwortliche OpenClaw-Spezialisten | Konkrete Umsetzung & Harter Abnahme-Beweis (`T1..T12`) |
| :--- | :--- | :--- |
| **Stufe A — Laufende `PKG-160`-Builds beenden & Clean Branch-Union (`feat/openclaw-sync` ↔ `feat/movy-01-06-integration`)** | `shadow-coordinator` (`FW-Kimi-K3.1-Pro`), `shadow-indexer`, `shadow-azure-devops` (`FW-GLM-5.3`) | 1. Laufenden `pkg160_native`-Movy-Test + `P1-A/P1-A2` abschließen; Scratch-Dateien (`_tmp_*`, `.pkg147_*`, `_pkg160_*`) ausschließen.<br>2. Clean-Merge `de3307f6 + PKG-160` mit `6a4faa1f`, `8c3fc611`, `abaed15d` + Fix `v11_dataflow_domain_openclaw.rs:598` + Revela-Pfad in `framework_dependency_matrix.py` + `defect_cluster_flag_profile()` (`sui/*.rs`-konform, `0` `exit=2`).<br>3. `gitops_guard` (`28/28` Crates), `sonar analyze secrets`, grüne **`basarers/shadow`**-Pipeline auf `shadow-vm2-new-ci` (alter `basarersin3`-Agent deaktiviert). |
| **Stufe B — Strikte Dual-VM- Aktivierung (`VM1 = 30–45+ GiB Movy Voll-Engine`, `VM2 = 0× Movy + Alle Orthogonalen Frameworks`)** | `shadow-gcp-operator`, `shadow-framework-engineer` | 1. `model_specs_quarantine`-Leck in `shadow-rust-controller` schließen (`0` Prover-Läufe auf Quarantäne-Specs!); Memory-Pfad-Split verlustfrei nach `/srv/shadow/prod/data/memory/` mergen (`F-28`); `/srv/shadow/ref/checkpoint_full` & `MoveScanner` sicherstellen.<br>2. **VM2 (`135.222.208.253`) Cutover:** `shadow-movy-orchestrator` auf VM2 deaktivieren (`0×` Movy); `Skry`, `MoveScanner`, `Revela+v7` (`293+` `.mv`), `Knowdit`, `tree-sitter-move`, `4× sui-prover`, `Triple-SMT` (`include_bitwuzla=True`) & `PARALLAX :9002/:9005/:9006` + `5/5` Knowledge-Stores voll starten.<br>3. **VM1 (`57.162.26.130`) Cutover:** `SHADOW_NODE_ROLE=azure_primary_multirole` (`0×` Prover/Skry/Revela auf VM1!), `SHADOW_MOVY_ROCKS_CACHE_DIR`, `RLIMIT_AS_GB=0`, **keine Timer-Rotation**; sequenzielle GQL-Hydrierung + Start der langlebigen **`30–45+ GiB` Movy-Fuzz-Flotte + aller 9 übrigen Movy-Subcommands** (`TreeTracer`, `type-graph`, `call-graph`, `export-repo-info`, `static-analysis`, `test`, `trace-tx`, `build-deploy`) auf VM1! |
| **Stufe C — Event-Driven Closed-Loop & Invarianten-Rückspeisung scharf schalten** | `shadow-knowledge-engineer`, `shadow-fw-leontief-atlas`, `shadow-fw-ucb1`, `shadow-framework-engineer` | 1. SQLite-WAL-/`inotify`-Event-Trigger nach jeder Framework-Ausführung: `ipc_framework_observations` aktualisiert sofort LadybugDB (`P1-A2` Depth + Cognitive Bridges + `W1..W11`), Sophia III, Cognee ECL (`[-0.40,-0.15]`), HelixDB ($\mathcal{S}_{\text{novel}}$), PUMA & Graphnosis.<br>2. Alle 8 Leontief-Solver + generationsgleicher Jetson-Blend (`0` `GENERATION_MISMATCH_SKIPPED`) + **persistenter `EventResetUcbBandit` (`pulls/rewards > 0`) + `SHADOW_ENABLE_THOMPSON_WORKERS=1`** steuern `invariant_synthesizer.rs` (`0_shadow_oracle_*.move`, `.smt2` → 8-Stufen `.bcs`-Admission, `#[ext(spec)]`), Super-Arm-Dispatch (`A1..F5`) und den **50-Zyklus In-Memory-Hook** in Movy! |
| **Stufe D — Voll-Ausbau Monitoring, Telemetrie (`:9101` + Direct-OTLP `DCR-v2`) & Modul-/Cloud-Index** | `shadow-azure-devops`, `shadow-indexer`, `shadow-gcp-operator` | 1. `shadow_prometheus_exporter.py` (`:9101`), `shadow_otlp_acceptance_exporter.py` (`otlp-acceptance-dcr-v2` → `ShadowAcceptance_CL` `HTTP 204` + KQL-Readback) und `shadow_overwatch_status.py` auf **alle 5 Echtzeit-Sichten** aus Abschnitt 3 heben (`/srv/shadow/prod/data/memory/`, alle `42+` Pakete/`21+` Protokolle, alle `18` Framework-/Subcommand-Arme, Invarianten- & 8-Stufen-Seed-Trichter, alle `38` Rust-/`28` Crate-/`54` Python-Module, `E1/E2/E3`).<br>2. Re-Run [`index_shadow_to_foundry_iq_and_cosmos.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/indexing/index_shadow_to_foundry_iq_and_cosmos.py) in `rg-shadow-prod` (`930+` Foundry-IQ-Docs, `240+` Cosmos-Symbole) + AST-Index-Sync. |
| **Stufe E — Unabhängige `T1..T12`- & 4-Zeugen-Endabnahme (`E2/E3` Bug-Bounty-Bereitschaft)** | `shadow-evidence-reviewer` (read-only), CodeRabbit Verify, SonarQube | 1. Vollständige Prüfung aller `12/12` Schnittstellen-Tests (`T1..T12` aus `75874a49`) + 4-Zeugen-Kaskade (TreeTracer + Triple-SMT/Prover + Move `#[test]` + PARALLAX `:9002 > $100` & `:9006 <= $0`) + HackenProof-Testnet-PoC (`0` Mainnet-TX).<br>2. Unabhängiges `< 60`-Zeilen-Abnahmepaket mit echten Live-Telemetrie-Zahlen von VM1, VM2, Jetson und `ShadowAcceptance_CL`. |

---

## 5. Zentrale CodeRabbit (US Paid/Advanced), SonarQube Cloud US (`https://sonarqube.us`), GitHub & Azure DevOps (`basarers/shadow`) Vollausstattung (`2026-12-28 22:45 CET`)

| Plattform / Dienst | Zentral für Antigravity + OpenClaw (`26/26` Agenten) | VM1 (`57.162.26.130`) & VM2 (`135.222.208.253`) + GitHub (`SHADOWBASAR/Shadow1`) |
| :--- | :--- | :--- |
| **CodeRabbit Advanced Trial (`SHADOWBASAR`, Region `US`)** | • Lokale CLI `coderabbit.exe` (`v1.20261221.1`) eingeloggt (`SHADOWBASAR`, `US`, `Seat: assigned` → `coderabbit review --agent` & `coderabbit verify` nach `sonar analyze secrets`).<br>• Cloud MCP `coderabbit` / `coderabbit_coderabbit` (`169` Tools, OAuth `ok`) + alle 4 CodeRabbit-Skills (`code-review`, `autofix`, `coderabbit-config`, `coderabbit-secure`) + Subagenten `code-reviewer` / `autofix`.<br>• **Coding Agent Environment (`ready`):** `shadow1-rust-python-env` = `8fb51646-83fd-4048-a12c-2c88e45cd9dc` (`Repo ID: 1400818124`).<br>• **Hosted Verify Sandbox (`PUBLISHED`):** `verifyRepositoryId` = `97b87cf5-6b2d-4fbb-bb5e-a5ec9d32b563` (`environmentId` = `88ef2693-6b24-4d9b-b617-107635ac1c75`). | `/usr/local/bin/coderabbit` (`1.20261221.1`) auf VM1 & VM2 installiert; `.coderabbit.yaml` (`protocolVersion: 2`, `ok: true`) validiert; GitHub App & Hosted Verify auf `SHADOWBASAR/Shadow1` aktiv. |
| **SonarQube Cloud US Trial (`https://sonarqube.us`)** | • Lokale CLI `sonar.exe` (`v1.13.1`, OS Keychain) verbunden mit **`https://sonarqube.us`** (`Org: shadowbasar`, `Project: SHADOWBASAR_Shadow1`).<br>• [`.sonar-config.json`](file:///c:/Users/User/Desktop/Shadow1/.sonar-config.json) (`"region": "us"`) & [`sonar-project.properties`](file:///c:/Users/User/Desktop/Shadow1/sonar-project.properties) (`sonar.host.url=https://sonarqube.us`) aktualisiert (in Stufe A nach `Shadow1-openclaw-wt` spiegeln).<br>• Alle `15/15` SonarQube-Skills aktiv; `sonarqube` `19`-Tool-MCP lädt automatisch, sobald Docker Desktop läuft. | `/usr/local/bin/sonar` (`1.15.0`) auf VM1 & VM2 installiert (`sonar analyze secrets` läuft sofort lokal); GitHub Repo-Variable `SONAR_HOST_URL=https://sonarqube.us` gesetzt (`SONAR_RUNNER_LABELS` bereinigt → `ci.yml` nutzt `"ubuntu-latest"`). |
| **Azure DevOps (`https://dev.azure.com/basarers/shadow`) & GitHub** | • `azure-devops` MCP (`44` Tools, `--domains all`) + `shadow1-devops-status` (`4` Tools) + `az devops` CLI.<br>• `github-mcp-server` / `github-mcp` (`30` Tools, `SHADOWBASAR`) + `gh` CLI. | `/usr/bin/az` (`2.94.1`) + `azure-devops` (`1.0.12`) + `bicep` (`0.50.24`) + `gh` (`2.108.0`) + `glab` (`1.36.0`) auf VM1 & VM2; **`az` auf VM1 & VM2 nativ per Entra Managed Identity (`az login --identity`, Defaults `basarers/shadow`) eingeloggt**; Self-Hosted CI-Agent **`shadow-vm2-new-ci`** online auf VM2 (`Default`). |

---

## 6. `PKG-162` Zero-Day Algebraic Boost, Live-`gpt-6-astra`-Mathe-Audit (`resp_052b1608...`) & Zero-Overwrite Worktree-/GitHub-Konsolidierung (`2026-12-29 01:02 CET`)

### 6.1 Sichtbare Integration von `gpt-6-astra`, `model-router-1` & `gpt-5.3-codex` in OpenClaw (`basarersin2-0756-resource`)
- In `C:\Users\User\.openclaw\openclaw.json` (Backup: `openclaw.json.bak_20261228_2355`) sind jetzt unter **`azure-basarersin2-0756`** (`https://basarersin2-0756-resource.services.ai.azure.com/openai/v1`, schont `shado222`!) **alle 6 live verifizierten `Succeeded`-Modelle** sowohl als Provider-Modelle als auch im UI-Picker (`agents.defaults.models`) eingetragen:
  1. `azure-basarersin2-0756/gpt-6-astra` (`api: "openai-responses"`, `1M` Kontext, unterstützt `low|medium|high|xhigh` / `--thinking ultra`, HTTP `200` verifiziert)
  2. `azure-basarersin2-0756/model-router-1` (`api: "openai-responses"`, HTTP `200` → routet intelligent auf `FW-GLM-5.3` / Spezialisten)
  3. `azure-basarersin2-0756/gpt-5.3-codex` (`api: "openai-responses"`, `400k` Kontext)
  4. `azure-basarersin2-0756/FW-Kimi-K3.1-Pro` (`api: "openai-completions"`, Coordinator)
  5. `azure-basarersin2-0756/FW-GLM-5.3` (`api: "openai-completions"`, `xhigh`-Reasoning für Move/Rust/Python-Spezialisten)
  6. `azure-basarersin2-0756/FW-GLM-5.3-Flash` (`api: "openai-completions"`, schnelle Subtasks)
  *(Hinweis: Ein einmaliger Reload/Neustart des OpenClaw-Gateways nach Abschluss des laufenden Turns lädt die neuen `openclaw.json`-Einträge auch im laufenden Gateway-Daemon.)*

### 6.2 Verbindliche Mathematische & Algorithmische Korrekturen aus `gpt-6-astra` (`resp_052b16080853a43c006b32f834718887d1b7ddd5b531d9f210`)
OpenClaw hat `PKG-161` (`test_pkg161_warm_ram_roles.py`, `test_pkg161_monitoring_cockpit.py`, `test_pkg161_persistent_ucb.py`, `test_pkg161_observation_graph.py`) und den Entwurf für `PKG-162` (`2026-12-29-pkg162-petri-gateb-execution-plan.md`, `test_pkg162_petri_closure_contract.py`) bereits angelegt. Vor Produktiv-Aktivierung von `PKG-162` **müssen** diese **7 durch `gpt-6-astra` bewiesenen Mathe-/Code-Fehler** geschlossen werden:

1. **Hodge-1 Sparse-OOM & Null-Semantik (`src/sui_audit_workflow/unified_math_prob_core.py:64-118`):**
   - `_dense_matrix(B1)` wandelt `SparseCsrMatrix` in ein dichtes `float64`-Array um ($10^5 \times 10^6 \implies 800\text{ GB RAM}$ OOM!) und überschreibt doppelte Sparse-Einträge statt sie zu summieren (`+=`). **Fix:** Rein dünnbesetzt über `scipy.sparse.linalg.lsmr` / `lsqr` auf $B_1^\top$ lösen; bei `observed_energy == 0.0` auf realem Vektor **`status="measured_zero"`** statt `"missing"` zurückgeben!
2. **Eckhardt-Lee Randwert-Crash (`unified_math_prob_core.py`):**
   - Akzeptiert `recall ∈ {0.0, 1.0}` und crasht dann bei $\rho < 1$ in `NormalDist.inv_cdf(0/1)`. **Fix:** Randwerte `0/1` und $\rho \to 1$ analytisch abfangen, `ensemble_size` strikt als `int` prüfen.
3. **Bivariate Gauss-Kopula & Gate-B-Orthogonalität (`0.9346153846` vs. `0.58838`):**
   - Teilen sich zwei Zeugen denselben Decompiler/AST ($\rho_{\text{fpr}} \to 1$), bricht der reale Posterior von `93,46 %` auf **`58,84 %`** ein! **Fix:** Gemeinsame Decompiler-/AST-Wurzeln mit konservativem $\rho_{\text{fpr}} > 0$ belegen, Tail-Auslöschung in `fpr1 + fpr2 - 1 + CDF` durch direkte Überlebensfunktion ersetzen, und `0.9346153846` (`243/260`) als einzige ungerundete SSOT-Konstante führen.
4. **Thompson-Posterior für kostenadjustierte kontinuierliche Rewards:**
   - Kontinuierliche/kostenadjustierte Rewards nicht roh als Bernoulli-Zähler in `Beta(α, β)` einspeisen, sondern auf `[0, 1]` normiertes Fractional-Beta bzw. Normal-Gamma-Thompson mit persistiertem `(posterior_params, reset_epoch, ledger_offset)` nutzen.
5. **Petri-Closure `4^n`-Explosion & `is_firable_sequence`-Unsoundness (`tests/test_pkg162_petri_closure_contract.py`):**
   - `itertools.product(range(max_u+1), repeat=len(usable))` erzeugt bei nur `15` Funktionen **`1.073.741.824` Tupel**! Zudem prüft `is_firable_sequence` den Verbrauch nur für `1` Aufruf, bucht aber $k$ Wiederholungen ab, und `endswith("Cap")` erfindet Capabilities per Namens-Suffix.
   - **Fix:** Schrittindizierte, budgetierte **Z3-`QF_LIA`-Reachability** über explizite `Pre`/`Post`-Multimengen mit vollqualifiziertem Move-Typ (`Pkg::Mod::Struct<T>`), `PoolID`, `CoinValue ≠ ObjectCount` und `UNKNOWN` (niemals `NO_SOLUTION`) bei Timeout.
6. **P-Invarianten ($y^\top C = 0$) vs. T-Invarianten ($C u = 0$) in `PKG-162 P2.2`:**
   - Erhaltungssätze für das **Universal Economic Conservation Oracle** sind **P-Invarianten ($y^\top C \le 0$ inkl. explizitem Caller-/Reservoir-Platz)**, keine T-Invarianten!
7. **Alle 4 Algebra-Module in `PKG-162` vollständig führen (`F-27`: `0` neue Crates, alles in bestehenden Modulen):**
   - **Modul A:** Korrigierte `QF_LIA` Petri-Closure & $V_1 \leftrightarrow V_2$ `UPGRADED_FROM` Version-Skew (`rust_controller` + `LadybugDB`).
   - **Modul B:** Keyword-freie **`QF_BV256`-vs-$\mathbb{Z}$ Ring-Divergenz** (`|uint(F_BV256(x)) - F_Z(x)| > τ` in `invariant_synthesizer.rs`) + **Stern-Brocot / 2D-Gitter Rundungs-Resonanz** $\to$ `ipc_movy_control` $\to$ Movy `MagicNumberPool`.
   - **Modul C:** Dünnbesetzter **Zellulärer Sheaf-Laplacian** $L_{\mathcal{F}} = \delta^\top \delta$ auf Jetson CUDA 13.2 (`unified_math_prob_core.py`).
   - **Modul D:** **16-D Contextual LinUCB / Ridge-Linear-Thompson** ($V_a = \lambda I + \sum z_f z_f^\top$) + **Universal Metamorphic Economic Conservation Oracle** auf PARALLAX `:9002` vs. `:9006`.
   - **Plus OTLP-Sofort-Bypass für Azure DCR-v2 Transform-Bug (`2026-12-28-otlp-dcr-v2-transform-evidence.md`):** Da Azure DCR-v2 bei komplexem KQL-Transform aktuell plattformseitig 100 % verwirft, in einer dedizierten DCR-Regel **`transformKql: "source"` (1:1 Schema-Match auf die 14 `ShadowAcceptance_CL`-Spalten)** verwenden, damit echte LAW-Zeilen sofort ohne KQL-Transform-Drop landen!

### 6.3 Warum Agenten fehlende Ordner meldeten — und wie wir `Shadow1` ↔ `Shadow1-openclaw-wt` ↔ GitHub OHNE Überschreiben (`0` Datenverlust) für `3×` schnellere Entwicklung vereinen

| Ursache der „fehlenden Ordner“ (Read-Only bewiesen) | Exakter Befund auf Disk & GitHub | Verlustfreie Lösung (**0 Überschreibungen!**) |
| :--- | :--- | :--- |
| **1. OpenClaw-Default-`workspaceDir` ≠ Projekt-Repo** | Alle `29` OpenClaw-Profile starten standardmäßig in `C:\Users\User\.openclaw\workspaces\<agent>` (dort liegen nur `AGENTS.md`, `SOUL.md`, `OC16-PROJECT.md`, `state/` — **kein** `rust_controller/`, `src/`, `scripts/`!). | Bei jedem OpenClaw-Dispatch explizit `cwd` auf den kanonischen Projekt-Worktree setzen + in `OC16-PROJECT.md` den absoluten Repo-Pfad verankern. |
| **2. VM-exklusive Ordner existieren lokal unter Windows auf BEIDEN Worktrees nicht (`-1`)** | `external_frameworks/{skry,revela,move-scanner}`, `move_targets/` und `prover_specs/` liegen nur auf VM1/VM2 unter `/srv/shadow/prod/` bzw. `/opt/shadow/current/`. | Lokale Tests strikt pfadunabhängig über Fixtures/Env-Guards isolieren (wie in `abaed15d` für `v11_dataflow_domain_openclaw.rs`), echte Binary-Läufe über VM2 (`shadow-vm2-new-ci`) & Hosted Verify fahren. |
| **3. Zwei getrennte lokale Stände + GitHub hinkt hinterher** | • **`Shadow1` (`feat/movy-01-06-integration`, `abaed15d`):** hat `tools/` (`916` Dateien), `data/memory/*` (`34` Dateien inkl. DuckPGQ/Kùzu-Archive), `index_shadow_to_foundry_iq_and_cosmos.py`, `shadow-cloud-fabric-hk.bicep`, `.sonar-config.json` (`us`).<br>• **`Shadow1-openclaw-wt` (`feat/openclaw-sync`, `de3307f6` + `207` dirty files):** ist **`54` Commits voraus** (`unified_math_prob_core.py`, `research/` `+12`, `PKG-159..162`, `9` neue `test_pkg161/162_*.py`), enthält aber auch Müll-Artefakte (`%SystemDrive%/`, `_dump/`).<br>• **GitHub (`SHADOWBASAR/Shadow1`):** `feat/openclaw-sync` steht noch auf `5de42642` (`main` auf `33ef0ff5`). | **Astra-3-Schritt-Union ohne Überschreiben:**<br>1. **Snapshot-Refs sichern:** Aktuelle Stände beider Worktrees zuerst auf eigene Sicherungs-Branches committen/taggen (Exklusion von `%SystemDrive%/`, `_dump/`, `_tmp_*`, `__pycache__`).<br>2. **Frischer Integrations-Branch (`feat/pkg161-162-unified`):** In einem sauberen Integrations-Merge `de3307f6 + PKG-161/162` und `abaed15d` verlustfrei zusammenführen (`0` `reset --hard`, `0` `ours/theirs`-Blindüberschreibung; `data/memory` & `tools` bleiben in `Shadow1` unangetastet!).<br>3. **PR auf GitHub + Self-Hosted Azure-DevOps-Gate (`shadow-vm2-new-ci`):** Automatischer Durchlauf von `gitops_guard` (`28` Crates), SonarQube US, CodeRabbit Advanced Verify & Azure Artifacts Binary-Cache → danach arbeiten Antigravity **und** OpenClaw wieder auf **einem** synchronen Stand! |


---

## 7. VERBINDLICHE SINGLE-WRITER-VOLLSPEZIFIKATION FÜR OPENCLAW (`agent:shadow-coordinator:main`) — 1-LINIEN-MERGE, KOMPLETTER PROJEKTBAUM, ALLE `42+` PROTOKOLLE, ALLE `17+/21` FRAMEWORKS & FUNKTIONEN, ALLE DOKUMENTE/SCHEMAS/JSONS, `basar.ersin3`-BACKUPS/DATA-FABRIC & DIREKTES VM-ROLLOUT (`2026-12-29 01:28 CET`)

> [!IMPORTANT]
> **STRIKTE SINGLE-WRITER-REGEL (OWNER-DIREKTIVE `2026-12-29 01:17 CET`):**
> **Antigravity editiert KEINE Repository-Markdown-/SSOT-Dateien direkt!** **OpenClaw (`shadow-coordinator` + seine Spezialisten `shadow-indexer`, `shadow-framework-engineer`, `shadow-knowledge-engineer`, `shadow-azure-devops`, `shadow-gcp-operator`, `shadow-evidence-reviewer`)** ist der **alleinige Single-Writer**, der:
> 1. `Shadow1` (`feat/movy-01-06-integration` @ `abaed15d` + lokale US-Sonar/Cloud-Fabric-Configs) und `Shadow1-openclaw-wt` (`feat/openclaw-sync` @ `de3307f6` + `PKG-159..162`) **verlustfrei zu EINER EINZIGEN sauberen Git-Linie zusammenführt (`0` Überschreibungen, `0` Kürzungen, `Shadow1/data/memory/*` & `Shadow1/tools/*` 100 % geschützt, Müllordner `%SystemDrive%/`, `_dump/`, `_tmp_*`, `__pycache__` ausgeschlossen)** und beide Checkouts + GitHub (`SHADOWBASAR/Shadow1`) + Azure DevOps (`https://dev.azure.com/basarers/shadow`) auf diese eine Linie synchronisiert;
> 2. **ALLE** kanonischen Dokumente (`README.md`, `docs/00-NAVIGATION-HUB.md`, `docs/00-MASTER-ARCHITECTURE-PLAN.md`, `implementation_plan.md`, `schemas/README.md`), **ALLE `11` Schemas**, **ALLE SSOT-JSONs** (`docs/progress.json`, `docs/00-PROGRESS.md`, `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`, `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`, `docs/00-MASTER-INDEX.json`, `docs/coordination.json`, `config/azure-targets.json`, `config/environments.json`) sowie **OpenClaws eigenes `MEMORY.md` / `OC16-PROJECT.md` (in allen 29 Agenten-Workspaces)** vollständig auf denselben Stand hebt;
> 3. Den neuen **`basar.ersin3` (`198c9da7-113e-4f0e-a1b1-174e2e3184e2` / `rg-shadow-prod`) Foundry-IQ- & Cosmos-DB-Index** neu befüllt und das vereinigte Release **direkt auf VM2 (`135.222.208.253`) und VM1 (`57.162.26.130`)** ausrollt!
> **Maschinenlesbares Voll-Inventar zur 1:1-Übernahme durch OpenClaw:** [`scratch/exhaustive_spec_inventory.json`](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/exhaustive_spec_inventory.json) (`73,8 KB`) & [`scratch/astra_xhigh_live_review_20261229.md`](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/astra_xhigh_live_review_20261229.md).

---

### 7.1 Neue Azure-Konto-Absicherung (`basar.ersin3` / `198c9da7-113e-4f0e-a1b1-174e2e3184e2` / `rg-shadow-prod`): `9/9` Verifizierte SSD-/OS-Snapshots + Aktive Data-Fabric-Anbindung

1. **Vollständige OS- & 512-GiB-Data-SSD-Backups beider VMs in `rg-shadow-prod` (`9/9` Managed Disk Snapshots `Succeeded` + Storage `shadowbackups29` Container `vhds`):**
   - **VM1 (`shadow-vm1`, `57.162.26.130`):** `snap-shadow-vm1-os-20261229pre160` (`Standard_LRS`, Full, `Succeeded`), `snap-shadow-vm1-data-v2-20261229pre160` (`512 GiB`, `Standard_LRS`, Full, `Succeeded`), `snap-pkg161-shadow-vm1-os-20261228T233841Z` (`Standard_ZRS`, Incremental, `Succeeded`), `snap-pkg161-shadow-vm1-data-20261228T233841Z` (`512 GiB`, `Standard_ZRS`, Incremental, `Succeeded`).
   - **VM2 (`shadow-vm2`, `135.222.208.253`):** `snap-shadow-vm2-os-20261229pre160` (`Standard_LRS`, Full, `Succeeded`), `snap-shadow-vm2-data-v2-20261229pre160` (`512 GiB`, `Standard_LRS`, Incremental, `Succeeded`), `snap-shadow-vm2-data-v2-full-20261229` (`512 GiB`, `Standard_LRS`, Full, `Succeeded`), `snap-pkg161-shadow-vm2-os-20261228T233841Z` (`Standard_ZRS`, Incremental, `Succeeded`), **`snap-pkg162-shadow-vm2-data-20261229`** (`512 GiB`, `Standard_LRS`, Incremental, `Succeeded` @ `2026-12-29T00:07:34Z`).
   - **Pflicht für OpenClaw:** Alle `9` Snapshots + `shadowbackups29` in `config/azure-targets.json` (`backup_snapshots`), `config/environments.json` und `docs/progress.json` führen und vor jedem künftigen `T8/T9`-VM-Cutover inkrementelle Pre-Deploy-Snapshots ziehen (`F-28`).
2. **Aktive Nutzung von Foundry IQ & Cloud Data Fabric in `rg-shadow-prod` (für Antigravity UND alle `26/26` OpenClaw-Agenten):**
   - `C:\Users\User\.codex\cloud-tools\setup\shadow1-elastic-search-mcp.py` (`shadow1-development-search` MCP: `shadow1_foundry_lookup` + `shadow1_cosmos_sources`) ist live auf Subscription **`198c9da7-113e-4f0e-a1b1-174e2e3184e2` (`rg-shadow-prod`)** umgestellt:
     - **Foundry IQ / Azure AI Search:** `https://aisearchshadowhkobqlgs7bi4sf2.search.windows.net` · Index `shadow1-docs-code-iq` (`Entra-ID-only`, `\$0` Free SKU)
     - **Cosmos DB:** `https://cosmosshadowhkobqlgs7bi4sf2.documents.azure.com:443/` · DB `shadow-memory` (`code_symbols`, `progress`, `decisions`, `Entra-ID-only`, Free Tier)
     - **Azure AI Foundry Project:** `https://foundryshadowhkobqlgs7bi4sf2.cognitiveservices.azure.com/` · Projekt `shadow-prod-proj` (`text-embedding-3-small`)
     - **Unified Telemetry & Direct-OTLP:** `log-shadow-hk-obqlgs7bi4sf2` (`ShadowAcceptance_CL`, `appi-shadow-hk-obqlgs7bi4sf2`, DCE `https://dce-shadow-hk-obqlgs7bi4sf2-1694.eastus-1.ingest.monitor.azure.com` mit **`transformKql: "source"`** 14-Spalten-Bypass).
   - **Pflicht für OpenClaw:** In `scripts/indexing/index_shadow_to_foundry_iq_and_cosmos.py` (aus `abaed15d` in die gemeinsame Linie übernehmen!) `DEFAULT_SUBSCRIPTION_ID = "198c9da7-113e-4f0e-a1b1-174e2e3184e2"` und `DEFAULT_RESOURCE_GROUP = "rg-shadow-prod"` als Standard setzen und den Indexer nach dem Doku-/Merge-Abschluss ausführen (`930+` Docs in `shadow1-docs-code-iq`, `240+` Symbole in `shadow-memory`, Receipt unter `docs/reports/2026-12-29-cloud-fabric-ersin3-unified-receipt.json`).

---

### 7.2 Vollständige Protokoll-, Paket-, Upgrade- & Shared-Object-Matrix (NIEMALS nur 4 oder 17 Protokolle listen!)

OpenClaw **muss** in `README.md`, `docs/00-NAVIGATION-HUB.md`, `docs/00-MASTER-ARCHITECTURE-PLAN.md` (`🧭 EINLEITUNG` + `§63`) und `implementation_plan.md` (`🧭 EINLEITUNG §0.3` + `Kapitel 57`) das **gesamte reale Ziel-Universum** dokumentieren:

1. **Alle `42` On-Chain-Pakete in [`data/knowledge/sui_mainnet_live_registry.json`](file:///c:/Users/User/Desktop/Shadow1-openclaw-wt/data/knowledge/sui_mainnet_live_registry.json) (inkl. $V_1 \leftrightarrow V_2$ Upgrade-Ketten):**
   - **Sui Core & System (`3`):** `Sui_Framework` (`0x2`, v60, `20` Module: `accumulator..display_registry`), `Move_Stdlib` (`0x1`, v25, `20` Module: `address..uq32_32`), `Sui_System` (`0x3`, v1, `sui_system`, `validator`, `staking_pool`).
   - **CLOB, AMM & DEX (`13`):** `DeepBook_v3` (`0xdee9`, v23, `clob`, `clob_v2`, `critbit`, `custodian`, `custodian_v2`, `math`, `order_query`), `DeepBook_v3_Mainnet` (`0x2c8d603b...`, v3, `pool`, `balance_manager`, `book`, `registry`), `DeepBook_v8` (`0x0e735f8c...`, v8), `DeepBook_Predict_Oracle` (`0xe0917b74...`, v1, `oracle`, `market`) + lokales Referenz-Target `external_frameworks/deepbookv3` (`predict`, `predict_orders`, `predict_math`, `propbook`, `account`), `Cetus` (`0x1eabed72...`, v15, `13` Module: `acl..utils`), `Cetus_v12` (`0x75b2e9ec...`, v12), `Cetus_v15` (`0x260693ec...`, v15), `AMM_Interface` (`0x0625dc2c...`, v1), `Aftermath` (`0xefe170ec...`, v1, `pool`, `swap`, `deposit`, `withdraw`), `Aftermath_Router` (`0xaf8cd5ed...`, v1), `Turbos` (`0x91bfbc38...`, v1), `Turbos_CLMM` (`0x91bf63da...`, v2), `Kriya` (`0xa0eba10b...`, v1, `spot_dex`, `clmm`).
   - **Lending, CDP, LST, DOV & Yield (`12`):** `NAVI_Prime` (`0xd899cf7d...`, v26, `20` Module: `account..validation`), `NAVI_Prime_Upgraded` (`0x81c40844...`, v27), `NAVI_Oracle` (`0xa99b8952...`, v26), `Scallop` (`0xefe8b36d...`, v19, `20` Module: `accrue_interest..liquidation_evaluator`), `Bucket_Protocol` (`0xce7ff77a...`, v27, `18` Module: `bkt..well_events`), `Suilend` (`0xf95b0614...`, v1, `lending_market`, `obligation`, `reserve`, `rate_limiter`), `Haedal` (`0xbfd4f1d4...`, v1, `staking`, `hasui`), `Haedal_LST` (`0x3f5c71a3...`, v2), `Volo` (`0x549e8b69...`, v1, `native_pool`, `cert`, `stake_ticket`), `Volo_Pool` (`0xba153169...`, v2, `native_pool`, `validator_set`), `Typus` (`0xc7abe17a...`, v1, `typus`, `vault`), `Nemo` (`0xbde4ba4c...`, v1, `market`, `sy`, `py`).
   - **Oracles & Aggregatoren (`10`):** `Pyth` (`0x04e20ddf...`, v2, `pyth`, `state`, `price_info`), `Pyth_Original` (`0x8d97f1cd...`, v1), `Pyth_v1` (`0x00b53b0f...`, v1), `Pyth_Oracle` (`0x04434670...`), `Supra` (`0x506a6f14...`, v1, `SupraSValueFeed`), `Supra_Dora` (`0x683eaec9...`, v2), `Switchboard` (`0x08d79f4d...`, v1), `Switchboard_v2` (`0xe6717fb7...`, v2), `Switchboard_Oracle` (`0x42f2b380...`, v3, `aggregator`, `quote`), `x_oracle` (`0x1478a432...`, v1, `x_oracle`, `price_feed`, `pyth_rule`).
   - **Bridges, Messaging & Kiosk/Policy (`4`):** `Wormhole` (`0x5306f64e...`, v1, `state`, `vaa`, `external_address`), `Wormhole_Token_Bridge` (`0x26efee2b...`, v1, `token_bridge`, `complete_transfer`), `Kiosk_Card_Rules` (`0x0a1a2add...`, v1, `royalty_rule`), `Kiosk_Rules` (`0xdfb4f1d4...`, v1, `kiosk_lock_rule`).
2. **Alle `17` kanonischen Ziel-Slugs (`schemas/protocols_17_targets.schema.json`) + `4` Zero-Mock-Oracle-Architekturen + erweiterte `28` VM-`move_targets/` (`293+/473+` `.mv`-Module):**
   - `deepbook_v3`, `cetus_clmm`, `kriya_dex`, `turbos_finance`, `aftermath_amm`, `flowx_clmm` (`FlowX`), `navi_lending`, `scallop_protocol`, `suilend`, `bucket_cdp`, `bluefin_perps` (`Bluefin`), `haedal_lst`, `volo_lst`, `typus_dov`, `nemo_yield`, `wormhole_bridge`, `x_oracle_suite` **plus** Move-v7-/Mainnet-Bytecode-Ziele auf VM1/VM2: **`Momentum`**, **`Walrus`**, **`Sui_Bridge`** (`8/8` `.mv`-Module) und **`DeepBook Predict`**!
   - **`4` Zero-Mock-Oracle-Architekturen:** `pyth_149b_bcs` (149B BCS `PriceInfoObject` + 4-Step Hermes Pull-PTB), `supra_dora`, `switchboard_v2`, `x_oracle_rules`.
   - **Alle `22` hydrierten Mainnet-Shared-Objects:** `Sui Clock`, `Sui System State`, `NAVI Storage`, `Cetus Global Config`, `Scallop Market`, `Cetus CLMM Pool USDC/SUI`, `DeepBook v3 Registry`, `DeepBook v3 Pool SUI/USDC`, `Scallop Version`, `Suilend LendingMarket Main`, `Suilend LendingMarket Reserve`, `Pyth State`, `Pyth SUI/USD PriceInfoObject`, `Pyth USDC/USD PriceInfoObject`, `Wormhole State`, `XOracle State`, `Aftermath PoolRegistry`, `Bucket Protocol Core`, `Turbos CLMM Versioned`, `Haedal Staking Pool`, `Volo Native Staking Pool`, `Cetus Pool USDT-USDC`.
   - **Kombinatorischer Such- & Wissensraum:** `30` Defektklassen (`A1..F5`), `489` Multi-Defekt-Combos, `796` kausale 3D-Triplets (`Producer -> Propagator -> Monetizer`, gefiltert aus `4.060 = C(30,3)` / `4.096 = 16^3`), `101` `DOM-*`-Patterns (`advanced_domain_catalog.json` + `8` `domain_sources/*.json` + `12` `seed/*.json`), `20` `TPL-01..20` PropertySpec-Templates (`7`-Artefakt-Compiler), `16` `CALIB-01..16` historische Exploit/Patch-Kalibrierungspaare (`0` Patched-FPs), `373.740` Funktions-Defekt-Zellen (`12.458 × 30`) und `5/5` Knowledge-Stores (`codewissen`, `dokuwissen`, `graphwissen`, `laufzeitwissen`, `verifikationswissen` — `31` Dateien).

---

### 7.3 Vollständige Framework-, Solver-, CLI- & Funktions-Matrix (NIEMALS nur `external_frameworks/` aufzählen — ALLE `15` `config/frameworks.json`-Einträge, ALLE `21` `framework_dependency_matrix.py`-Komponenten, ALLE `12` Rust-`ToolArm`-Varianten & JEDE Einzelfunktion!)

OpenClaw **muss** klarstellen, dass lokal unter Windows `external_frameworks/` nur die vendorten Quellbäume (`movy`, `sui-prover`, `cvl-move-proto`, `knowdit`, `deepbookv3`) liegen, während das Gesamtsystem **alle `17+` Verifikations-Frameworks, Solver & Laufzeit-Werkzeuge** (plus `4` gekoppelte Steuer-/Graph-/Edge-Dienste = `21` Komponenten in `scripts/ops/framework_dependency_matrix.py`) mit folgenden exakten Funktionen umfasst:

1. **`Movy v0.0.4` Sovereign Core (`ToolArm::MovyFuzzer` & `ToolArm::MovyConcolic`, `external_frameworks/movy`, `/usr/local/bin/movy`, `31` gepatchte Dateien via `patches/movy_v13_intree.patch`, `10` Workspace-Crates, `491` `pub fn` / `601+` öffentliche Symbole — VM1 dediziert `30–45+ GiB` Warm-RAM):**
   - **`10` Workspace-Crates:** `movy`, `movy-fuzz`, `movy-replay`, `movy-analysis`, `movy-static-analysis`, `movy-sui`, `movy-types`, `movy-sui-stds`, `movy-aptos` (Stub, nicht im Sui-Pfad), `movy-fork-tests`.
   - **Alle `10` CLI-Subcommands (`7` `sui` + `3` `analysis`):**
     1. `movy sui fuzz` (langlebiges LibAFL + Concolic PTB-Fuzzing im warmen RAM, `--flash-wrapper`, `--pyth-vaa-prefix 504e415501000000`, `-g --graphql-deployment`, `--onchains`, `--histories`, `--objects`, `--extra-sources`, `--privilege-functions`, `--include-functions`, `--lcov`, `--typed-bug-abort`),
     2. `movy sui fuzz-one` (`--trace`, gezielte Einzel-Seed-/Concolic-Ausführung),
     3. `movy sui replay-seed` (`--trace --machine-output-full-trace`, deterministische Crash-/Witness-Reproduktion),
     4. `movy sui static-analysis` (`8` Stackless-Bytecode-Detektoren vor dem Fuzz-Loop),
     5. `movy sui trace-tx` (On-Chain-/Fork-Transaktions-Tracing gegen `:9005`),
     6. `movy sui test` (`--trace`, **`--object-mapping` NUR hier gültig!**, `--only-init`, Move-`#[test]`-Harness = Zeuge 3),
     7. `movy sui build-deploy` (lokaler Paket-Build & Deployment auf `:9005`),
     8. `movy analysis call-graph` (`MoveCallGraph` `.dot`-Export auf `0xA11CEB0B`-Bytecode),
     9. `movy analysis type-graph` (`MoveTypeGraph` `petgraph` Producer/Consumer- & Hot-Potato-Bijection `!has_ability(Drop)` `.dot`-Export),
     10. `movy analysis export-repo-info` (`21`-Tabellen-SQLite-Export `schema.rs` → `movy_repo_info_graph_adapter.py` → LadybugDB).
   - **Alle `7` nativen Rust-Oracles (`MovyNativeOracleKind` in `movy-fuzz/src/oracles/sui/`) + Dynamische Move-2024-Oracles:** `BoolJudgementOracle`, `InfiniteLoopOracle`, `OverflowOracle`, `PrecisionLossOracle`, `ProceedsOracle`, `TypeConversionOracle`, `TypedBugOracle` **+** dynamisch synthetisierte `0_shadow_oracle_<t>.move` via `--extra-sources`!
   - **Alle `8` statischen Bytecode-Detektoren (`MovyStaticDetector` in `movy-static-analysis/src/sui/`):** `BoolJudgement`, `InfiniteLoop`, `PrecisionLoss`, `TypeConversion`, `UncheckedReturn`, `UnusedConst`, `UnusedPrivateFun`, `UnusedStruct`.
   - **Alle `6` Multi-Tracer & `6` Concolic-Ops (`movy-replay/src/tracer/` + `movy-fuzz/src/solver.rs`):** `TreeTracer` (`tree.rs` → `<seed>.tree.json` Hierarchie-/Wertbaum `FrameTraced`), `TeeTracer`, `SelectiveTracer` (`op.rs`), `ConcolicState` (`concolic.rs` mit `CompareValue`, `ValueToU256`, `IntBvAndConst`, `IntBvOrConst`, `IntBvXorConst`, `IntBvNot` + integriertem 256-Bit Z3-Solver), `SuiFuzzTracer` (`fuzz.rs`), `LineCoverageCollector` (`lcov.rs`).
   - **Alle `12` Mutator-Module, Stores, Cheatcodes & Live-Hook:** `SequenceMutator` (`append`, `hooks`, `post`, `remap`), `ArgMutator`, `BasicMutator`, `ObjectDataMutator`, `HavocMutator`, `MagicNumberPool` (`meta.rs`), `Booster` Power-Scheduler (`sched.rs`), 5-Venue `FlashWrapper` (`flash.rs`), `< 50 ms` `CachedSnapshot` (`env.bin`), Zstd-`RocksCachedStore` (`SHADOW_MOVY_ROCKS_CACHE_DIR`), `DexForkedReplayStore`, `GraphQlDatabase`, Tonic-`SuiGrpcClient`, Multi-Tx/Multi-Epochen-`CheatScenario` (`next_tx`, `later_epoch`, `later_ms`, `take_shared`), `eval.jsonl` Instruktions-Streaming, **50-Zyklus In-Memory-Kognitions-Hook** (`sui_fuzz.rs`: liest `ipc_movy_control` + injiziert `.bcs`-Seeds ohne Prozess-Restart!) sowie **alle `7` `crates_movy_adapted/*`-Adapter** (`movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_graph`, `movy_adapter_oracles`, `movy_adapter_orchestrator`, `movy_adapter_sequence`, `movy_adapter_smt`).
2. **`PARALLAX / sui-fork-real` (`ToolArm::ParallaxForkReplay`, `/usr/local/bin/sui-fork-real`, `parallax_fork.rs`, `adapters/sui-simulation`):**
   - Reines HTTP/2 Tonic gRPC `sui.rpc.v2` (`GetObject` BCS + `SimulateTransaction` BCS auf unsignierten `TransactionData::V1`-PTBs + `149B` Pyth BCS `PriceInfoObject` + 4-Step Pyth Hermes Pull-PTB): **`:9002`** (Unpatched Mainnet-Checkpoint `339738000`/`341905794`), **`:9006`** (gekoppelter Patched-Negative-Control-Fork mit `verify_live_patched_control_digest`, Gewinn $\le 0\text{ USD}$), **`:9005`** (Cross-Protocol-PTB `matched_coupling_partners` + lokaler Verifikations-Endpunkt für `trace-tx`, `test`, `build-deploy` = Zeuge 4 / Gate C; `0` Mainnet-TX!).
3. **`Revela 1.0.1-alpha` + `sui move disassemble` (`ToolArm::RevelaDecompile`, `/usr/local/bin/revela`, `/mnt/disks/shadow-data/upstream_frameworks/sui-revela`, `scripts/revela_onchain_decompiler_bridge.py`, `adapters/decompiler`):**
   - Stackless-IR-Dekompilierung (`revela -b <module.mv> -o <out>`) für kanonischen `0xA11CEB0B` Move-v6-Bytecode + `sui move disassemble`-Pfad für Move-v7-/`deadc0de`-Module (`293+/473+` `.mv`) → `AstUpgradeDiffReport` ($V_1 \leftrightarrow V_2$ `UPGRADED_FROM` / `W2_VERSION_SKEW`).
4. **`tree-sitter-move` (`move.so` CST/AST/CFG/CPG, `ToolArm::SkryTreeSitter`, `edge_memory/tree_sitter_move_ingest.py`):**
   - Inkrementeller, fehlertoleranter Move-2024-CST/AST-, CFG-, Dataflow- und Taint-Extraktor (`DOM-073` Inline-Macro Non-Local-Return, `DOM-074` Enum-Variant-Upgrade BCS-Desync, ungeprüfte Capability-Delegation) → direkter Writer in `LadybugDB v0.24` (`AstNode`, `CfgBlock`, `CFG_NEXT`, `DATA_DEP`, `TAINT_*`).
5. **`Skry` Datalog Static Analyzer (`ToolArm::SkryDatalog`, `/usr/local/bin/skry`, `/opt/shadow/tools/skry`, rev `382f9cf2`):**
   - Deterministischer Lauf (`SKRY_NO_LLM=1`, `stdin=DEVNULL`, `--suppress-rule` für alle 8 `[LLM]`-Regeln → `37/45` deterministische Datalog-Regeln, `--dump-facts`, `--dump-cap-graph`) → berechnet transitive Multi-Hop-Fixpunkte über die `8` kanonischen CPG-Kanten (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`).
6. **`MoveScanner` (`ToolArm::MoveScanner`, `/mnt/disks/shadow-data/bin/move-scanner` / `/opt/shadow/tools/bin/move-scanner`):**
   - 6-IR-Analyse (`detector` / `printer`, `--skip-build -i cfg -i du -i cg -i fs -i sb -i cm --json` → `{cfg,du,cg,fs,sb,cm}.dot`) + `12–24` modulübergreifende Sicherheits-Templates (`CAP-01..TIME-12`), bereinigt durch `Rule 8` (`balance::join`-Lint-Filter), strikt als `E1`-Strukturfilter eingestuft.
7. **`Knowdit 1.1.3` + `knowdit-parser` (`ToolArm::Knowdit`, `external_frameworks/knowdit`, `/usr/local/bin/knowdit`, `/usr/local/bin/knowdit-parser`, `scripts/knowdit_rex_ityfuzz_graph_engine.py`):**
   - `Sui_Move_to_Knowledge_Graph` (`knowdit-parser -p <bytecode> -s <sources> --skip-build -n -o <out.json>` + Move-v7-Source-AST-Fallback + `import_to_neo4j.py`) → Struct-Abilities (`Drop`/`Copy`/`Key`/`Store`), Capability-/Shared-Object-Graphen und bipartites Semantik-Matching in `LadybugDB`, `Neo4j :7687` und `Sophia III`.
8. **`Asymptotic sui-prover 1.5.3` + `Boogie 3.5.8` (`ToolArm::SuiMoveProver`, `external_frameworks/sui-prover` mit `5` Workspace-Crates `lambda-boogie-handler`, `move-model`, `move-prover-boogie-backend`, `move-stackless-bytecode`, `sui-prover` [`1.495` `pub fn`], `/usr/local/bin/sui-prover`, `/usr/local/bin/boogie`, `adapters/sui-prover`):**
   - Formale Move-2024-Verifikation (`#[mode(spec), ext(spec(prove, target=...))]`, `--backend boogie --split-paths 4 --explain --modules --functions --use_array_theory`, `scripts/ops/run_sui_prover_verified_specs.py` = Zeuge 2b; **`model_specs_quarantine` strikt ausgeschlossen!**).
9. **`Z3` (`4.11.2 / 4.13.4`) + `cvc5` (`1.4.2`) + `Bitwuzla` — Triple-SMT `QF_BV256` & `QF_LIA` Portfolio-Racer (`ToolArm::Z3Cvc5Smt`, `prover_smt.rs`, `invariant_synthesizer.rs`, `scripts/real_dual_solver_smt_racer.py`):**
   - Paralleles Solver-Rennen (`include_bitwuzla=True`) auf bytecode-geerdeten `;; [BYTECODE_GROUNDED_SMT2]` `QF_BV256`-Theoremen, `PKG-162` `QF_BV256`-vs-$\mathbb{Z}$ Ring-Divergenz sowie schrittindizierter `QF_LIA`-Petri-Erreichbarkeit → `Z3SeedFeedbackTransmuter` (`movy_adapter_smt` + `crates/validators`) → 8-stufige Seed-Zulassung → `.bcs`-Witness-Push über Azure VNet an VM1 Movy (= Zeuge 2a; identische Solver-Familie zählt gemäß `Rule 5` als **1** Zeuge!).
10. **`Sui CLI` (`1.69.1 / 1.85.2`, `/usr/local/bin/sui`), `sui-move-lint` (`W99001..W99011`), `SuiEdssSensor` (`ToolArm::SuiEdssSensor`) & `DeepBookv3 Predict-Audit` (`external_frameworks/deepbookv3`):**
    - `sui move build --skip-fetch-latest-git-deps`, `sui move build --lint`, `sui move test` (Move-`#[test]`-Harness = Zeuge 3), `sui move disassemble` (Move-v7), `sui client`, `sui keytool`, EDSS-Laufzeitsensorik & `predict-audit`-Referenzsuite.
11. **Ehrlich statusgeführte / maskierte / ausgeschlossene Frameworks (0 Schein-Integration!):**
    - **`Certora CVLM` (`ToolArm::CertoraCvlm`, `external_frameworks/cvl-move-proto`, `/usr/local/bin/cvlm` → `scripts/cvlm_honest_wrapper.py`):** Parst reale `cvlm::manifest::{rule,no_abort_rule,summary,ghost,target}` (`22` Summary-Dateien / `91` Summaries) und liefert ehrlich `RC=127` (`BLOCKED_BY_MISSING_CERTORA_PROVER`, `0` UCB-Reward), solange `certoraSuiProver` + `CERTORAKEY` fehlen.
    - **`ItyFuzz 0.1.0` (`/usr/local/bin/ityfuzz`):** Kompiliert vorhanden (`66 MB`), aber wegen `PartialVMError { UNKNOWN_VERSION }` (`RC=101` auf Move v6/v7) mit `UNSUPPORTED_MOVE_V6_V7_BYTECODE` maskiert (`0` UCB-Reward).
    - **`ReX` (`knowdit_rex_ityfuzz_graph_engine.py`):** `READ_ONLY_STATIC_DB_WRITE_DISABLED` (`binary: null`).
    - **`Belobog`:** **`EXCLUDED` (`Zero-Belobog`-Gesetz `F-27`/`F-28`: `0` Prozesse, `0` Aufrufe; historische Seeds nur als Read-Only-Kalibrierbestand).**

---

### 7.4 Vollständiger Projektbaum, Alle `38` Rust-Module, `28` Crates (`F-27`), `67+` Python-Module, `11` Schemas, `8` Kognitive Graphen, Proaktiver Leontief-Atlas & Neuer Multi-Bandit

OpenClaw **muss** diesen kompletten, quellgeprüften Projekt- und Modulbaum in **`README.md`** und **`docs/00-NAVIGATION-HUB.md`** abbilden (statt verkürzter Ordnerlisten):

- **`rust_controller/src/` (`38` Module, Binary `shadow-rust-controller`, `pub mod monitor;` per `F-27` geschützt):**
  `accumulation_engine.rs`, `bandit_policy.rs`, `cloud_sync.rs`, `cluster_coordinator.rs`, `cross_protocol_correlator.rs`, `dual_graph.rs`, `framework_adapters.rs`, `generated_invariants.rs`, `invariant_synthesizer.rs`, `ipc_validation_queue.rs`, `kuzu_cache/{mod.rs,arrow_ipc.rs,tests.rs}`, `lib.rs`, `main.rs`, `mission_filter/{mod.rs,cpg_boost.rs,hotspots.rs,leontief_match.rs}`, `monitor.rs`, `multi_protocol_aggregator.rs`, `offline_poc_bundle.rs`, `parallax_fork.rs`, `property_spec.rs`, `prover_smt.rs`, `result_schema.rs`, `scheduler.rs`, `scheduler_mmode.rs`, `search_planner.rs`, `search_space_4d.rs`, `storage_router/{mod.rs,ladybug_ipc.rs,neo4j_ro.rs,provenance.rs,sqlite_bus.rs}`, `trigger_engine.rs`, `validation_gate.rs`, `vm_execution_bridge.rs`.
- **`28` gebundene lokale Rust-Crates (`bound_local_crates_count() == 28`, `F-27`):**
  - **`16` Architektur-Crates (`crates/*`):** `campaign-controller`, `capability-registry`, `context-builder`, `domain`, `evidence-store`, `graph-model`, `graph-projection`, `graph-store`, `model-router`, `observability`, `property-backends` (7-Artefakt-Compiler), `property-model`, `replay`, `scheduler` (`EventResetUcbArmState`, `DiscountedUcbArmState`, `ParetoFitness5D`), `search-planner`, `validators` (`Z3SeedFeedbackTransmuter`, `anti_fp_gate`).
  - **`5` Tool-Adapter (`adapters/*`):** `decompiler`, `rust-fuzz`, `sui-compiler`, `sui-prover`, `sui-simulation`.
  - **`7` Movy-Adapter (`crates_movy_adapted/*`):** `movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_graph`, `movy_adapter_oracles`, `movy_adapter_orchestrator`, `movy_adapter_sequence`, `movy_adapter_smt`.
- **Python-Kognition, Multi-Graph-Ring, Proaktiver Leontief-Atlas & Ops (`67+` Kernmodule + `97` `scripts/**`):**
  - **`src/sui_audit_workflow/` (`32` Dateien):** `__init__.py`, `__main__.py`, `adk_canonical_pipeline.py`, `anti_false_positive_validator.py`, `anti_fp_gate.py`, `asi_arch_swarm.py`, `azure_auth_factory.py`, `azure_paths.py`, `cartography_and_4maps.py`, `cli.py`, `combinatorics_engine.py`, `defensive_math_and_antifp_guard.py`, `framework_execution_matrix.py`, `framework_observation_ranker.py`, `gcp_cloud_bridge.py`, `knowledge_store.py`, `maf_cosmos_telemetry.py`, `math_models.py`, `mcp_server.py` (`20` lokale MCP-Tools `sui-shadow-audit-local`), `memory_graph.py`, `neo4j_auth.py`, `nonlinear_graph_engine.py`, `openclaw_sol_client.py`, `property_spec.py`, `protocol_analyzers.py`, `real_framework_runner.py`, `research_pilots_adapter.py`, `scheduler.py`, `search_pipeline.py`, `triplet_matrix_and_control.py`, `unified_math_prob_core.py`, `z3_formal_prover.py`.
  - **`edge_memory/` (`14` Python-Module + `move_rules.metta`):** `ladybug_graph_engine.py`, `sync_unified_multi_graph.py`, `tree_sitter_move_ingest.py`, `sophia_episodic_memory.py`, `cognee_ecl_feedback.py`, `cognee_ecl_pipeline.py`, `graphnosis_engine.py`, `puma_symbolic_engine.py`, `move_rules.metta`, `live_graph_analytics_and_sheaf_mutator.py`, `jetson_shadow_daemon.py`, `kuzu_cpg_engine.py` (Kùzu `F-28` read-only archiviert), `offline_timeseries_parity.py`, `recovery_loop.py`, `init_jetson_edge.py`.
  - **`research/` (`4` Pilot-Pakete / `35` Dateien — Proaktiver 4-Maps Quality Atlas):** `quality_atlas/{atlas.py, effort_leontief.py, evidence_cube.py, five_conditions.py, release_learning.py, jetson_review_warp.py, jetson_review_snapshot.py, graph_engine_parity_smoke.py, compare_review_delivery.py, ...}`, `atlas_batch_pilot/{batch.py, bench.py, test_batch.py}`, `telemetry_presence_check/{presence.py, test_presence.py}`, `version_map_pilot/{pilot.py, test_pilot.py}`.
- **Alle `8` Kognitiven Graph- & Gedächtnisschichten (`/srv/shadow/prod/data/memory/`, `0` Resets per `F-28`):**
  1. **LadybugDB v0.24** (`ladybug_cpg_v27.lbug` AST/CFG/CPG/Taint/`UPGRADED_FROM` + `lbug_l2_w1_w10.arrow` `W1..W11` + NaviX HNSW; Kùzu 0.11.3 read-only archiviert),
  2. **Sophia III** (`asi_arch_memory.db`: `sophia_episodes`, `verified_findings_v4`, `domain_patterns` `101`, `propertyspec_templates` `20`, `calibration_pairs` `16`, `multi_defect_combinations` `489`),
  3. **Cognee ECL** (`cognee_feedback.json` + SQLite `cognee_fp_penalties`, Bandit-Penalties `[-0.40, -0.15]`),
  4. **HelixDB 4096-Bit-HDC** (`helix_graph_vector.sqlite3`, qFHRR/ConformalHDC Deduplikation & Novelty $\mathcal{S}_{\text{novel}}$),
  5. **PUMA Symbolische Regeln** (`move_rules.metta`, `74` Zeilen → `invariant_synthesizer.rs`),
  6. **Graphnosis 7-State-Automat** (`graphnosis.gai`, `EXTRACTED → INFERRED → TESTED → CONFIRMED/CONTRADICTED/STALE`),
  7. **Neo4j 5.26 L3 Dual-Graph** (`:7687` auf VM1/VM2 + `:17687` auf LAN-PC `192.168.178.61`, Plane 1 Code/State & Plane 2 Execution/Evidence + `dual_graph_projection_stream.arrow`),
  8. **DuckPGQ CSR (`shadow_pgq.duckdb`) + BigQuery-Mirrors (`373.740`) + `5/5` Knowledge-Stores + Azure Cloud Data Fabric (`aisearchshadowhkobqlgs7bi4sf2` + `cosmosshadowhkobqlgs7bi4sf2`)**.
- **Proaktiver Leontief Quality Atlas (`8` gekoppelte Solver + `PKG-162` Zero-Day-Algebra) & Neuer Multi-Bandit:**
  - **Proaktiver Leontief-Atlas (`unified_math_prob_core.py` + `effort_leontief.py` + Jetson CUDA 13.2 `cuSPARSE` FP64):** Primal $x = (I - \alpha A)^{-1} s$ (Sink-Contagion) & Adjoint $y = (I - \alpha A^\top)^{-1} v$ (Root-Leverage) mit `5/5` Guards, **Supra-DIIM**, **Structural Path Analysis (SPA)**, **Bilevel-LP Stackelberg**, **Eisenberg-Noe Clearing**, **Woodbury Rank-$k$ Incremental Update**, **Max-Plus Tropical Critical Path**, **Dünnbesetzter `LSMR/LSQR` 1-Hodge Curl-Detektor** (`0` Dense-OOM, `measured_zero != missing`), **Zellulärer Sheaf-Laplacian** $L_{\mathcal{F}} = \delta^\top \delta$, **Geordnete 8-Teilmengen-PTB-Synergie & Banzhaf/Shapley-Attribution**, **80-Punkt-Eckhardt-Lee** (mit analytischem `0/1`-Randwertschutz) und **Bivariate Gauss-Kopula** (`243/260 = 0.9346153846`, konservatives $\rho_{\text{fpr}} > 0$ bei gemeinsamer AST-/Decompiler-Wurzel + direkte Überlebensfunktion ohne Tail-Auslöschung) + **`PKG-162` Algebra** (Z3-`QF_LIA` Petri-Closure mit P-Invarianten $y^\top C \le 0$ inkl. Reservoir-Platz, `QF_BV256`-vs-$\mathbb{Z}$ Ring-Divergenz + Stern-Brocot Rundungs-Resonanz → Movy `MagicNumberPool`, Metamorphic Economic Conservation Oracle `:9002` vs. `:9006`).
  - **Neuer 3-Rollen-Multi-Bandit (100 % Event-getrieben, `0` Timer-Kills!):**
    1. **`EventResetUcbBandit`** (`scheduler.py` ↔ `crates/scheduler::EventResetUcbArmState`, Schema `scheduler_event_reset_ucb.schema.json`: persistente `pulls/rewards > 0`, 80-%-Soft-Reset bei `V1 -> V2`-Paketupgrade, 15-%-Novelty-Explorationsreserve),
    2. **`16-D` Contextual LinUCB + Normiertes Fractional-Thompson** (`Worker 0` = deterministischer UCB-Leader; parallele Worker sampeln diversifiziert aus dem auf `[0, 1]` normierten Fractional-Beta-/Normal-Gamma-Posterior über `(posterior_params, reset_epoch, ledger_offset)` + Fixed-Share Prequential Hedge),
    3. **Kanonische `Discounted-UCB1` Audit-Queue** (`rust_controller/src/scheduler_mmode.rs`, $\gamma = 0.95$, Controller-Discount `0.98`, Cognee-Decay `0.95` — strikt getrennte Parameterrollen, `0` Reward für Crash/Timeout/Mock/Unavailable).
- **Alle `11` Dateien in `schemas/` vollständig validieren & in `schemas/README.md` dokumentieren:**
  `README.md`, `adx_project_index.schema.json` (aus `Shadow1` übernehmen!), `arrow_ipc_5streams.schema.json` (+ `W11`-Erweiterung), `environments_and_worktrees.schema.json`, `framework_capabilities_catalog.json`, `kuzu_l2_shm_index.schema.json`, `protocols_17_targets.schema.json`, `sbf_v1_priors.schema.json`, `scheduler_event_reset_ucb.schema.json`, `sqlite_ipc_bus_8tables.sql`, `ssot_5_main_jsons.schema.json`.

---

### 7.5 Pflicht-Struktur für `docs/00-MASTER-ARCHITECTURE-PLAN.md` UND `implementation_plan.md` (`> 944 KB`, `0 %` Kürzung + strukturierte `🧭 EINLEITUNG` mit `§§`-Paragraphen!)

1. **`0 %` Kürzungsgarantie:** Weder in `docs/00-MASTER-ARCHITECTURE-PLAN.md` (`6.527+` Zeilen) noch in `implementation_plan.md` (`5.573+` Zeilen, `> 944 KB`) darf auch nur eine einzige historische Zeile gelöscht oder gekürzt werden!
2. **Strukturierte `🧭 EINLEITUNG (v29.2 — §0.1 bis §0.8)` am Dokumentanfang BEIDER Hauptbücher:**
   - Genau wie `00-MASTER` eine `🧭 EINLEITUNG` besitzt (die dort historisch noch `34.107.93.237` / `v8.2` nennt), muss **sowohl** `implementation_plan.md` direkt nach dem Top-Router eine vollständige, paragraphengegliederte **`## 🧭 EINLEITUNG — Kanonische Gesamtarchitektur & Ausführungs-Charta (`§ 0.1` bis `§ 0.8`, Stand `2026-12-29`, `v29.2`)`** erhalten **als auch** `00-MASTER-ARCHITECTURE-PLAN.md` seine `🧭 EINLEITUNG` um den aktuellen `v29.2`-Paragraphenblock (`§ 0.1`–`§ 0.8`, unter vollständigem Erhalt des historischen `v8.2`-Blocks als Zeitbeleg!) + neues Schlusskapitel **`§ 63`** (bzw. **`Kapitel 57`** in `implementation_plan.md`) ergänzen:
     - **`§ 0.1`** Leitgedanke, 3-Ebenen-Steuerhierarchie (Python-Kognition → Rust Thin-Dispatch `28` Crates → Movy/Orthogonale Frameworks/PARALLAX) & Eiserne Schutzgesetze (`F-27`, `F-28`, Zero-Belobog, `0` Mainnet-TX, `E1/E2/E3`).
     - **`§ 0.2`** Aktive 4-Knoten-Topologie (`VM1 57.162.26.130` = `30–45+ GiB` Warm-RAM Movy Engine; `VM2 135.222.208.253` = `0×` Movy + Alle Orthogonalen Frameworks + PARALLAX + 8 Graphen + `shadow-vm2-new-ci`; `Jetson 192.168.178.36` CUDA 13.2; `LAN-PC 192.168.178.61`), `9/9` `rg-shadow-prod` SSD-Snapshots & Azure Cloud Data Fabric (`aisearchshadowhkobqlgs7bi4sf2` + `cosmosshadowhkobqlgs7bi4sf2` + `basarersin2-0756-resource` mit `gpt-6-astra`, `model-router-1`, `gpt-5.3-codex`, `FW-Kimi-K3.1-Pro`, `FW-GLM-5.3`).
     - **`§ 0.3`** Vollständiges Ziel-Universum: Alle `42` Mainnet-Registry-Pakete, `22` Shared Objects, `17` kanonischen Slugs + `28` VM-Targets (`Momentum`, `Walrus`, `Bluefin`, `FlowX`, `Sui_Bridge`, `DeepBook Predict`), `4` Zero-Mock-Oracles, $V_1 \leftrightarrow V_2$-Upgrades & `373.740`-Suchraum (`30` Klassen, `489` Combos, `796` Triplets, `101` `DOM-*`, `20` `TPL-*`, `16` `CALIB-*`, `5/5` Stores).
     - **`§ 0.4`** Vollständige `17+/21`-Framework- & Funktions-Matrix (alle `10` Movy-Crates, `10` Subcommands, `7`+dynamische Oracles, `8` Detektoren, `6` Tracer, `12` Mutatoren, `7` Adapter + PARALLAX `:9002/:9005/:9006`, Revela+v7, `tree-sitter-move`, Skry `37/45` Regeln, MoveScanner 6-IR, Knowdit, `sui-prover` `5` Crates + Boogie, Triple-SMT `Z3+cvc5+Bitwuzla`, Sui CLI/Lint + ehrlicher Status für Certora CVLM/ItyFuzz/ReX/Belobog).
     - **`§ 0.5`** Vollständiger 8-Schichten-Kognitiver-Multi-Graph-Ring (`/srv/shadow/prod/data/memory/` Unified Memory Path, SQLite-WAL + Arrow IPC v2 `W1..W11`, Reader-Receipts).
     - **`§ 0.6`** Proaktiver Leontief Quality Atlas (`8` gekoppelte Solver + Sparse `LSMR` 1-Hodge + Zellulärer Sheaf-Laplacian), Event-Driven 3-Rollen-Multi-Bandit (`EventResetUcbBandit` + `16-D` LinUCB + normiertes Fractional-Thompson + Discounted UCB1) & `PKG-162` Zero-Day-Algebra (inkl. aller `7` `gpt-6-astra`-Korrekturen `resp_052b1608...`).
     - **`§ 0.7`** Vollständiger Rust- (`38` Module, `28` Crates) & Python-Codebaum (`32` `sui_audit_workflow`, `15` `edge_memory`, `35` `research`, `97` `scripts`, `11` `schemas`), 5-Sichten-Live-Cockpit (`:9101` + Direct-OTLP `ShadowAcceptance_CL` `transformKql: "source"`), GitHub (`SHADOWBASAR/Shadow1`), Azure DevOps (`basarers/shadow`), SonarQube US (`https://sonarqube.us`) & CodeRabbit Advanced US (`Verify` `97b87cf5-6b2d-4fbb-bb5e-a5ec9d32b563`).
     - **`§ 0.8`** Hierarchischer O(1)-Paragraphen-Wegweiser (`CAP32–CAP44`, `STAGE-1..26`, `00-MASTER-INDEX.json`, `SWARM_AND_ARCHITECTURE_CAPSULE.json`, `WORKTREE_AST_AND_WIRING_INDEX.json`).
3. **Aktualisierung von `docs/00-MASTER-INDEX.json` & `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`:** Exakte Zeilenanker für `🧭 EINLEITUNG (§0.1–§0.8)`, `§63` und `Kapitel 57` eintragen und `build_worktree_ast_and_wiring_index.py --rebuild` an den neuen gemeinsamen Merge-HEAD binden!
4. **Direkter Übergang ins Live-VM-Rollout (`T8/T9`):** Unmittelbar nach Merge, Test-Gate (`pytest`, `cargo check/test`, `gitops_guard`, `sonar analyze secrets`) und Foundry-IQ/Cosmos-Re-Index rollt `shadow-coordinator` über `shadow-gcp-operator` & `shadow-framework-engineer` exakt diesen vereinigten Stand **direkt auf VM2 (`135.222.208.253`) und VM1 (`57.162.26.130`)** aus!

``````

### Quelle: scratch/exhaustive_spec_inventory.json

SHA-256: a913fd9a7ba8111ad24017a7b56375f5ffcce0b0b4189a23877f95f9e9e149e4; Bytes: 73837. Vollstaendiger Originalinhalt; datierte Quelle, keine aktuelle Erfolgsbehauptung.

``````text
{
  "registry_keys": [
    "harvester_version",
    "network",
    "graphql_endpoint",
    "harvested_at",
    "total_shared_objects",
    "total_packages",
    "total_exposed_functions",
    "shared_objects",
    "packages",
    "functions"
  ],
  "registry_packages": [
    {
      "protocol": "Sui_Framework",
      "package_id": "0x2",
      "version": 60,
      "channel": "Berechtigung",
      "modules_count": 20,
      "module_names": [
        "accumulator",
        "accumulator_metadata",
        "accumulator_settlement",
        "address",
        "address_alias",
        "allowance",
        "authenticator_state",
        "bag",
        "balance",
        "bcs",
        "bls12381",
        "borrow",
        "clock",
        "coin",
        "coin_registry",
        "config",
        "deny_list",
        "derived_object",
        "display",
        "display_registry"
      ]
    },
    {
      "protocol": "Move_Stdlib",
      "package_id": "0x1",
      "version": 25,
      "channel": "Berechtigung",
      "modules_count": 20,
      "module_names": [
        "address",
        "ascii",
        "bcs",
        "bit_vector",
        "bool",
        "debug",
        "fixed_point32",
        "hash",
        "internal",
        "macros",
        "option",
        "string",
        "type_name",
        "u128",
        "u16",
        "u256",
        "u32",
        "u64",
        "u8",
        "uq32_32"
      ]
    },
    {
      "protocol": "DeepBook_v3",
      "package_id": "0xdee9",
      "version": 23,
      "channel": "Betrag",
      "modules_count": 7,
      "module_names": [
        "clob",
        "clob_v2",
        "critbit",
        "custodian",
        "custodian_v2",
        "math",
        "order_query"
      ]
    },
    {
      "protocol": "Cetus",
      "package_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
      "version": 15,
      "channel": "Betrag",
      "modules_count": 13,
      "module_names": [
        "acl",
        "clmm_math",
        "config",
        "factory",
        "partner",
        "pool",
        "pool_creator",
        "position",
        "position_snapshot",
        "rewarder",
        "tick",
        "tick_math",
        "utils"
      ]
    },
    {
      "protocol": "NAVI_Prime",
      "package_id": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
      "version": 26,
      "channel": "Position",
      "modules_count": 20,
      "module_names": [
        "account",
        "calculator",
        "constants",
        "dynamic_calculator",
        "error",
        "event",
        "flash_loan",
        "incentive",
        "incentive_v2",
        "incentive_v3",
        "lending",
        "logic",
        "manage",
        "pool",
        "pool_manager",
        "ray_math",
        "safe_math",
        "storage",
        "utils",
        "validation"
      ]
    },
    {
      "protocol": "Scallop",
      "package_id": "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
      "version": 19,
      "channel": "Position",
      "modules_count": 20,
      "module_names": [
        "accrue_interest",
        "apm",
        "app",
        "asset_active_state",
        "borrow",
        "borrow_dynamics",
        "borrow_referral",
        "borrow_withdraw_evaluator",
        "collateral_stats",
        "collateral_value",
        "current_version",
        "debt_value",
        "deposit_collateral",
        "error",
        "flash_loan",
        "incentive_rewards",
        "interest_model",
        "limiter",
        "liquidate",
        "liquidation_evaluator"
      ]
    },
    {
      "protocol": "Bucket_Protocol",
      "package_id": "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
      "version": 27,
      "channel": "Position",
      "modules_count": 18,
      "module_names": [
        "bkt",
        "bottle",
        "buck",
        "buck_events",
        "bucket",
        "bucket_events",
        "constants",
        "interest",
        "math",
        "pipe",
        "pipe_events",
        "reservoir",
        "reservoir_events",
        "strap",
        "tank",
        "tank_events",
        "well",
        "well_events"
      ]
    },
    {
      "protocol": "Sui_System",
      "package_id": "0x3",
      "version": 1,
      "channel": "Berechtigung",
      "modules_count": 3,
      "module_names": [
        "sui_system",
        "validator",
        "staking_pool"
      ]
    },
    {
      "protocol": "Cetus_v12",
      "package_id": "0x75b2e9ecad34944b8d0c874e568c90db0cf9437f0d7392abfd4cb902972f3e40",
      "version": 12,
      "channel": "Betrag",
      "modules_count": 3,
      "module_names": [
        "pool",
        "clmm_math",
        "config"
      ]
    },
    {
      "protocol": "Cetus_v15",
      "package_id": "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084",
      "version": 15,
      "channel": "Betrag",
      "modules_count": 3,
      "module_names": [
        "pool",
        "clmm_math",
        "config"
      ]
    },
    {
      "protocol": "DeepBook_v3_Mainnet",
      "package_id": "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
      "version": 3,
      "channel": "Betrag",
      "modules_count": 4,
      "module_names": [
        "pool",
        "balance_manager",
        "book",
        "registry"
      ]
    },
    {
      "protocol": "DeepBook_v8",
      "package_id": "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
      "version": 8,
      "channel": "Betrag",
      "modules_count": 2,
      "module_names": [
        "pool",
        "balance_manager"
      ]
    },
    {
      "protocol": "DeepBook_Predict_Oracle",
      "package_id": "0xe0917b74a5912e4ad186ac634e29c922ab83903f71af7500969f9411706f9b9a",
      "version": 1,
      "channel": "Zeit",
      "modules_count": 2,
      "module_names": [
        "oracle",
        "market"
      ]
    },
    {
      "protocol": "AMM_Interface",
      "package_id": "0x0625dc2cd40aee3998a1d6620de8892964c15066e0a285d8b573910ed4c75d50",
      "version": 1,
      "channel": "Betrag",
      "modules_count": 2,
      "module_names": [
        "pool",
        "amm"
      ]
    },
    {
      "protocol": "Suilend",
      "package_id": "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
      "version": 1,
      "channel": "Position",
      "modules_count": 4,
      "module_names": [
        "lending_market",
        "obligation",
        "reserve",
        "rate_limiter"
      ]
    },
    {
      "protocol": "NAVI_Prime_Upgraded",
      "package_id": "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f",
      "version": 27,
      "channel": "Position",
      "modules_count": 4,
      "module_names": [
        "lending",
        "logic",
        "storage",
        "incentive_v3"
      ]
    },
    {
      "protocol": "NAVI_Oracle",
      "package_id": "0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5",
      "version": 26,
      "channel": "Zeit",
      "modules_count": 3,
      "module_names": [
        "oracle",
        "lending",
        "storage"
      ]
    },
    {
      "protocol": "Aftermath",
      "package_id": "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
      "version": 1,
      "channel": "Betrag",
      "modules_count": 4,
      "module_names": [
        "pool",
        "swap",
        "deposit",
        "withdraw"
      ]
    },
    {
      "protocol": "Aftermath_Router",
      "package_id": "0xaf8cd5edc19c4512d40c83e16d2bd36fa060c39549692e0b2361f71a6fdd7f7b",
      "version": 1,
      "channel": "Betrag",
      "modules_count": 2,
      "module_names": [
        "router",
        "swap"
      ]
    },
    {
      "protocol": "Turbos",
      "package_id": "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
      "version": 1,
      "channel": "Betrag",
      "modules_count": 3,
      "module_names": [
        "pool",
        "swap_router",
        "position_manager"
      ]
    },
    {
      "protocol": "Turbos_CLMM",
      "package_id": "0x91bf63da7702f346914d79d9687b576577b3be838f217a660271066926637302",
      "version": 2,
      "channel": "Betrag",
      "modules_count": 2,
      "module_names": [
        "pool",
        "position_manager"
      ]
    },
    {
      "protocol": "Pyth",
      "package_id": "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
      "version": 2,
      "channel": "Zeit",
      "modules_count": 3,
      "module_names": [
        "pyth",
        "state",
        "price_info"
      ]
    },
    {
      "protocol": "Pyth_Original",
      "package_id": "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e",
      "version": 1,
      "channel": "Zeit",
      "modules_count": 3,
      "module_names": [
        "price_info",
        "price",
        "i64"
      ]
    },
    {
      "protocol": "Pyth_v1",
      "package_id": "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302",
      "version": 1,
      "channel": "Zeit",
      "modules_count": 2,
      "module_names": [
        "pyth",
        "price_info"
      ]
    },
    {
      "protocol": "Supra",
      "package_id": "0x506a6f14a5659a4a3f15b79f8b5f58c0a91a9c911678f5c79e0c1b4717a5f321",
      "version": 1,
      "channel": "Zeit",
      "modules_count": 1,
      "module_names": [
        "SupraSValueFeed"
      ]
    },
    {
      "protocol": "Supra_Dora",
      "package_id": "0x683eaec99e691456a6ef4e0a618f0898516d29ea7301c1808603c40fa9329705",
      "version": 2,
      "channel": "Zeit",
      "modules_count": 1,
      "module_names": [
        "SupraSValueFeed"
      ]
    },
    {
      "protocol": "Switchboard",
      "package_id": "0x08d79f4d920b03d88faca1e421af023a87fbb1e4a6fd200248e6e9998d09e470",
      "version": 1,
      "channel": "Zeit",
      "modules_count": 2,
      "module_names": [
        "aggregator",
        "decimal"
      ]
    },
    {
      "protocol": "Switchboard_v2",
      "package_id": "0xe6717fb7c9d44706bf8ce8a651e25c0a7902d32cb0ff40c0976251ce8ac25655",
      "version": 2,
      "channel": "Zeit",
      "modules_count": 2,
      "module_names": [
        "aggregator",
        "decimal"
      ]
    },
    {
      "protocol": "Switchboard_Oracle",
      "package_id": "0x42f2b380fb359a1cb1f391b48b1115bbef1593c20c027bb309df5ff17b960b73",
      "version": 3,
      "channel": "Zeit",
      "modules_count": 2,
      "module_names": [
        "aggregator",
        "quote"
      ]
    },
    {
      "protocol": "x_oracle",
      "package_id": "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
      "version": 1,
      "channel": "Zeit",
      "modules_count": 3,
      "module_names": [
        "x_oracle",
        "price_feed",
        "pyth_rule"
      ]
    },
    {
      "protocol": "Wormhole",
      "package_id": "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
      "version": 1,
      "channel": "Nachricht",
      "modules_count": 3,
      "module_names": [
        "state",
        "vaa",
        "external_address"
      ]
    },
    {
      "protocol": "Wormhole_Token_Bridge",
      "package_id": "0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d",
      "version": 1,
      "channel": "Nachricht",
      "modules_count": 2,
      "module_names": [
        "token_bridge",
        "complete_transfer"
      ]
    },
    {
      "protocol": "Haedal",
      "package_id": "0xbfd4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3",
      "version": 1,
      "channel": "Position",
      "modules_count": 2,
      "module_names": [
        "staking",
        "hasui"
      ]
    },
    {
      "protocol": "Haedal_LST",
      "package_id": "0x3f5c71a3962b3a0c4f34608c3ec47abf1f8b868e82a87bc8a4b64be6503c8038",
      "version": 2,
      "channel": "Position",
      "modules_count": 2,
      "module_names": [
        "staking",
        "hasui"
      ]
    },
    {
      "protocol": "Volo",
      "package_id": "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",
      "version": 1,
      "channel": "Position",
      "modules_count": 3,
      "module_names": [
        "native_pool",
        "cert",
        "stake_ticket"
      ]
    },
    {
      "protocol": "Volo_Pool",
      "package_id": "0xba153169476e8c311496226182e0d868dc9581b104677a2f8cdc491b6f809135",
      "version": 2,
      "channel": "Position",
      "modules_count": 2,
      "module_names": [
        "native_pool",
        "validator_set"
      ]
    },
    {
      "protocol": "Kriya",
      "package_id": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
      "version": 1,
      "channel": "Betrag",
      "modules_count": 2,
      "module_names": [
        "spot_dex",
        "clmm"
      ]
    },
    {
      "protocol": "Kiosk_Card_Rules",
      "package_id": "0x0a1a2add0df5da92dacc11df83559562e64480132bd596162acc4592061231e7",
      "version": 1,
      "channel": "Berechtigung",
      "modules_count": 1,
      "module_names": [
        "royalty_rule"
      ]
    },
    {
      "protocol": "Kiosk_Rules",
      "package_id": "0xdfb4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3",
      "version": 1,
      "channel": "Berechtigung",
      "modules_count": 1,
      "module_names": [
        "kiosk_lock_rule"
      ]
    },
    {
      "protocol": "Typus",
      "package_id": "0xc7abe17a209fcab08e2d7d939cf3df11f5b80cf03d10b50893f38df12fdebb07",
      "version": 1,
      "channel": "Position",
      "modules_count": 2,
      "module_names": [
        "typus",
        "vault"
      ]
    },
    {
      "protocol": "Nemo",
      "package_id": "0xbde4ba4c2e274a60ce15c1c0f9a94249be9dbfa5516361e7076364899b82f922",
      "version": 1,
      "channel": "Position",
      "modules_count": 3,
      "module_names": [
        "market",
        "sy",
        "py"
      ]
    },
    {
      "protocol": "Pyth_Oracle",
      "package_id": "0x04434670944a47697d71058fe0161fa98233742d4036a74faac01e59e20b6799",
      "channel": "Berechtigung",
      "source": "shadow_scp_ro_registry",
      "evidence_tier": "E1_OFFLINE_REGISTRY_PRIOR"
    }
  ],
  "registry_shared_objects_count": 22,
  "registry_shared_objects": [
    "Sui Clock",
    "Sui System State",
    "NAVI Storage",
    "Cetus Global Config",
    "Scallop Market",
    "Cetus CLMM Pool USDC/SUI",
    "DeepBook v3 Registry",
    "DeepBook v3 Pool SUI/USDC",
    "Scallop Version",
    "Suilend LendingMarket Main",
    "Suilend LendingMarket Reserve",
    "Pyth State",
    "Pyth SUI/USD PriceInfoObject",
    "Pyth USDC/USD PriceInfoObject",
    "Wormhole State",
    "XOracle State",
    "Aftermath PoolRegistry",
    "Bucket Protocol Core",
    "Turbos CLMM Versioned",
    "Haedal Staking Pool",
    "Volo Native Staking Pool",
    "Cetus Pool USDT-USDC"
  ],
  "config_json_keys": {
    "azure-targets.json": [
      "schema_version",
      "verified_on",
      "status",
      "source_revision",
      "desktop_head",
      "tenant_id",
      "tenant_domain",
      "owners",
      "subscription_id",
      "subscription_name",
      "resource_group",
      "foundry_llm_resource_group",
      "region",
      "secondary_region",
      "cloud_provider",
      "runtime_health",
      "acceptance",
      "active_note",
      "vm",
      "heavy_verifier_vm",
      "edge_and_lan_nodes",
      "historical_archive_nodes",
      "isolation_layers",
      "systemd_units",
      "memory_and_ai_fabric",
      "openclaw_worktree_head",
      "pkg159_ersin3_worktree_sync_2026_12_28"
    ],
    "foundry-targets.json": [
      "schema_version",
      "verified_on",
      "subscription_id",
      "resource_group",
      "resource",
      "project",
      "project_endpoint",
      "apim_base_url",
      "chat_completions_path",
      "responses_path",
      "responses_route_status",
      "credential_env",
      "secrets_in_repository",
      "verified_deployments",
      "visible_agent_objects",
      "requested_unresolved",
      "knowledge_pack_revision"
    ],
    "frameworks.json": [
      "schema_version",
      "verified_on",
      "updated_at",
      "policy",
      "frameworks"
    ],
    "gcp-targets.json": [
      "schema_version",
      "verified_on",
      "project_id",
      "project_number",
      "region",
      "zone",
      "external_ip",
      "accounts",
      "source_project_id",
      "source_project_number",
      "vm_name",
      "source_vm_name",
      "runtime",
      "billing",
      "buckets",
      "migration_status",
      "identity_note",
      "previous_destination_project_id",
      "cost_cutover",
      "retired_historical_projects",
      "planned_ersin_runtime",
      "datasets",
      "isolation_layers",
      "systemd_units",
      "active_timers",
      "persistent_backup_mirrors",
      "historical_suspended_nodes",
      "historical_secondary_formal_verifier_vm",
      "secondary_formal_verifier_vm"
    ],
    "shadow1_capabilities_mcp_skills_registry.json": [
      "schema_version",
      "project",
      "version",
      "rules",
      "skills_manifest",
      "registered_skill_roots",
      "mcp_configs",
      "local_mcp_server",
      "cloud_and_devops_mcp_servers",
      "active_vm_defaults",
      "catalogs_and_indices"
    ],
    "shadow_protocol1_policy.json": [
      "id",
      "scope",
      "enforcement_scope",
      "enabled",
      "autonomy",
      "activation_state",
      "forecast",
      "permissions"
    ]
  },
  "scripts/movy_dual_solver_sync_orchestrator.py_keys_sample": [
    "504e415501000000",
    "__main__",
    "abis_staged",
    "abort_location",
    "acquired_epoch",
    "active_movy_workers",
    "active_targets",
    "address",
    "adjoint_sensitivity",
    "after",
    "aftermath",
    "aftermath_amm",
    "aftermath_finance",
    "all_valid",
    "allowed_success",
    "analysis",
    "analysis_dir",
    "anchor",
    "anchor_variants",
    "antifp_gate_metrics",
    "antifp_triage",
    "arcadedb_status",
    "args",
    "arguments",
    "argv",
    "arrow_stats",
    "atlas_4maps_identity_checked",
    "attack_path_risk",
    "auto_combos",
    "azure",
    "azure_heavy_verifier",
    "azure_primary",
    "azure_primary_multirole",
    "backend",
    "backoff_secs",
    "batch",
    "batch_count",
    "batch_path",
    "bayes_confidence",
    "bcs_seeds_injected",
    "before",
    "binary",
    "binary_present",
    "blake3_dedup",
    "blake3_digest",
    "bluefin",
    "bluefin_dex",
    "bluefin_perps",
    "bq_count",
    "bucket",
    "bucket_cdp",
    "bucket_protocol",
    "budget",
    "budget_clamps",
    "bus_path",
    "bytecode_candidates",
    "bytecode_files",
    "calibration_pairs_count",
    "callee",
    "caller",
    "calls",
    "calls_count",
    "candidates",
    "candidates_scanned",
    "canonical_finding_key",
    "capacity_preflight",
    "cetus",
    "cetus_clmm",
    "checkpoint",
    "checkpoint_matched",
    "checkpoint_unix_sec",
    "checks",
    "cid",
    "classification",
    "cli_binary",
    "cli_findings",
    "cli_returncode",
    "cli_status",
    "cli_stderr_excerpt",
    "cli_stdout_excerpt"
  ],
  "scripts/monitoring/shadow_prometheus_exporter.py_keys_sample": [
    "__main__",
    "abort_seeds",
    "active_in_loop",
    "active_pids",
    "class",
    "cluster",
    "code_fb_edges_hit",
    "coverage_hits",
    "cpg_ast_facts",
    "cpg_projection_rows",
    "cpg_vector_boosted_targets",
    "cross_protocol_ptb_seeds_total",
    "dataset",
    "drift",
    "dual_graph_edges",
    "dual_graph_nodes",
    "dual_graph_stream_rows",
    "edges",
    "endpoint",
    "endpoint_reachable",
    "error",
    "errors",
    "eval_fresh",
    "executions",
    "expected_version",
    "framework",
    "fuzz",
    "grpc_hydration_drift_targets",
    "grpc_hydration_valid_targets",
    "instructions_sum",
    "invalid",
    "knowdit",
    "kuzu_cpg_bq_vectors_persisted",
    "kuzu_cpg_vector_table_present",
    "kuzu_l2_index_complete",
    "kuzu_read_fail_closed_targets",
    "kuzu_read_healthy_targets",
    "l2_arrow_rows",
    "layer",
    "lcov_lines",
    "location",
    "metrics",
    "missing",
    "module",
    "movescanner",
    "movy",
    "nodes",
    "objectives",
    "oracle_mutation_generation_max",
    "path",
    "payload",
    "penalty",
    "present",
    "project_id",
    "protocol",
    "pulls",
    "pyth_unusable_targets",
    "pyth_usable_targets",
    "query",
    "queue",
    "region",
    "revela",
    "reward_ema",
    "rss_bytes",
    "runs",
    "server_binary",
    "shadow_lbug_ast_nodes_total",
    "shadow_lbug_cpg_edges_total",
    "shadow_lbug_extensions_loaded",
    "shadow_math_hodge_cycle_energy",
    "shadow_math_supra_diim_rho",
    "skry",
    "source_status",
    "sources",
    "sql",
    "stage",
    "stale_count",
    "status",
    "store",
    "strong"
  ],
  "config_frameworks": {
    "schema_version": 1,
    "verified_on": "2026-12-11",
    "updated_at": "2026-12-11",
    "policy": "Zero-Belobog; executable discovery is not a proof or campaign result. Bound to active PKG-146 Dual-Azure topology (Node 1 shadow-azure-primary 20.91.202.61, Sub 0783ba1b-973f-4a99-aede-3fb021c85285 / Node 2 shadow-vm2-replacement 20.83.33.78, Sub 59c450d5-2426-4bd0-9cc5-ac1648cacb73). Historical gcp-spot-recovery 48.217.232.252 and GCP references are preserved only as history. No cloud calls in readiness checks.",
    "frameworks": [
      {
        "id": "movy",
        "name": "Movy Sovereign Core",
        "required": true,
        "versions": [
          "0.0.4"
        ],
        "binary": "movy",
        "env": "SHADOW_MOVY_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [
          "external_frameworks/movy/Cargo.toml"
        ],
        "integration_paths": [
          "crates_movy_adapted/Cargo.toml"
        ],
        "source": "https://github.com/BitsLabSec/movy",
        "revision": "5f95c158aae470b9ffd90187a1d8ae4ad9040ae6",
        "tag": "v0.0.4",
        "patch_bundle": {
          "binding": "pinned_upstream_revision_plus_sovereign_patch_digest",
          "upstream_revision": "5f95c158aae470b9ffd90187a1d8ae4ad9040ae6",
          "upstream_tag": "v0.0.4",
          "patch_file": "patches/movy_v13_intree.patch",
          "patch_file_sha256": "97057af7317361db32556994bb38c728c60d8c19cb1f698cf30612464e1b0891",
          "patched_file_count": 31,
          "patch_digest_alg": "sha256 over concatenation of (%sha256(file)% + two spaces + relpath) lines joined by LF",
          "patch_digest": "a80c6303a2355f8d5b3dd9e336ae8e1b488353d35e1355f960c2c381fafe52a7",
          "manifest": "config/_movy_patch_bundle.manifest",
          "patched_files": [
            "external_frameworks/movy/Cargo.lock",
            "external_frameworks/movy/Cargo.toml",
            "external_frameworks/movy/crates/movy-fuzz/Cargo.toml",
            "external_frameworks/movy/crates/movy-fuzz/src/executor.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/input.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/lib.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/meta.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/mutators/arg.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/mutators/havoc.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/mutators/object_data.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/mutators/sequence.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/mutators/sequence/append.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/mutators/utils.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/operations/sui_replay.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/oracles/sui/infinite_loop.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/oracles/sui/precision_loss.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/sched.rs",
            "external_frameworks/movy/crates/movy-fuzz/src/solver.rs",
            "external_frameworks/movy/crates/movy-replay/src/env.rs",
            "external_frameworks/movy/crates/movy-replay/src/tracer/concolic.rs",
            "external_frameworks/movy/crates/movy-replay/src/tracer/fuzz.rs",
            "external_frameworks/movy/crates/movy-replay/src/tracer/state.rs",
            "external_frameworks/movy/crates/movy-sui-stds/build.rs",
            "external_frameworks/movy/crates/movy-sui-stds/sui-framework/packages/sui-framework/sources/protocol_config.move",
            "external_frameworks/movy/crates/movy-sui/src/rpc/grpc.rs",
            "external_frameworks/movy/crates/movy-types/src/input.rs",
            "external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs",
            "external_frameworks/movy/crates/movy/src/sui/env.rs",
            "external_frameworks/movy/crates/movy/src/sui/fuzz.rs",
            "external_frameworks/movy/crates/movy/src/sui/prepare.rs"
          ],
          "key_file_sha256": {
            "Cargo.toml": "53e87da9319d471a29cea3e76a6b2b127eff83d40da5b8aa22441931a3022279",
            "Cargo.lock": "c6c4b9e08f8a83815d6650df82905bc624d1557acbb26f8f8a79c4e1e6f33a92",
            "crates/movy-fuzz/Cargo.toml": "adaa9a6971140b2ad80851c49b2a741ce84e4684d60b341e3dd10a30144d6eaf",
            "crates/movy-fuzz/src/lib.rs": "169925d7d33246c33b3baad8d3e2ed504976d6b0ef9db1a0348f3bb3394321b5",
            "crates/movy-fuzz/src/input.rs": "502e2b12393e632588d96e61d22d0f3877b08e7145ecf70fbed9322d78a4f988",
            "crates/movy-fuzz/src/operations/sui_fuzz.rs": "edf46835ddc6e309844191256c5231985ac17cad2413859726c1a57491410b97",
            "crates/movy-fuzz/src/solver.rs": "de5805f08d62e5fa179d7d247305183af94889dc7301413288c0e4a00672680a",
            "crates/movy-fuzz/src/executor.rs": "da5326ba35fa37ab4a39e8e2fb11c80938bbe932ecb51f14170475169983191d",
            "crates/movy-replay/src/tracer/fuzz.rs": "c15a52e0300e0981d55992e16c00517bf5c4b681fa5664e0199e29399fab7a6f",
            "crates/movy-fuzz/src/mutators/arg.rs": "38480c3e8e356991f9f83ae2c461b7b55c5b93b549084dd58421e49c2247572d",
            "crates/movy-fuzz/src/mutators/sequence.rs": "c759a9e0d1e532ba562cf638d0d2f79cf01d721e9797693b1a7a6f5c97369e24"
          },
          "binary_sha256_observed": "eb7ba3087e68c2ceb7961f08bcdfa79f61379c9770305a11a460c1d899513e7f",
          "clean_target_binary_sha256_observed": "6bb3647558ba6aa18adec25b9e0a141ac3f758e39270f657a3c0ed0731d874d6",
          "note": "All 31 patched Movy files are byte-identical between local external_frameworks/movy and shadow-control /mnt/disks/shadow-data/upstream_frameworks/movy; ethnum >= 1.5.3 fixes E0512 on rustc 1.100.0; patches/movy_v13_intree.patch applies cleanly to 5f95c158; /usr/local/bin/movy and /mnt/disks/shadow-data/bin/movy updated atomically; 8 live workers still run pre-cutover 35f069fb... until coordinated cutover."
        },
        "entrypoints": [
          "sui fuzz",
          "sui test",
          "sui fuzz-one --trace",
          "sui replay-seed --trace",
          "sui static-analysis",
          "analysis export-repo-info",
          "analysis call-graph",
          "analysis type-graph"
        ],
        "blocker": "Linux-VM source build, 9/9 movy-fuzz + 5/5 movy-replay tests, and all 8 CLI subcommands verified on shadow-control. Remaining constraints: (1) movy analysis call-graph/type-graph require canonical 0xA11CEB0B .mv bytecode (local deadc0de-header .mv fails BAD_MAGIC); (2) export-repo-info lacks --install-dir and fails as non-User on 0600/0755 User-owned move_targets (passes RC=0 as sudo -u User -> 78 modules on scallop_protocol); (3) 8 live workers run pre-cutover binary 35f069fb... pending coordinated restart.",
        "install": "Clean target build verified on shadow-control (rustc 1.100.0 + ethnum >= 1.5.3, exit 0) and installed atomically to /usr/local/bin/movy and /mnt/disks/shadow-data/bin/movy.",
        "vm_checkout_path": "/mnt/disks/shadow-data/upstream_frameworks/movy",
        "vm_installed_binaries": [
          "/usr/local/bin/movy",
          "/mnt/disks/shadow-data/bin/movy"
        ],
        "live_runtime_status": "Active across 28 DeFi targets on Node 1 (>3M executions, 10 workers nice 5); 0 memory segfaults; benign kriya TypeConversionOracle cast audited."
      },
      {
        "id": "sui-prover",
        "name": "Asymptotic Sui Prover",
        "required": true,
        "versions": [
          "1.5.3"
        ],
        "binary": "sui-prover",
        "env": "SHADOW_SUI_PROVER_BIN",
        "probe": [
          "--version"
        ],
        "source_paths": [
          "external_frameworks/sui-prover/crates/sui-prover/Cargo.toml"
        ],
        "source": "https://github.com/asymptotic-code/sui-prover",
        "revision": "949d14419515038d341d440e9c01c0737adf2ff0",
        "entrypoints": [
          "sui-prover --path <spec-package>"
        ],
        "blocker": "Vendored Cargo package version 1.5.3 confirmed; binary, dependencies and proof fixture still need validation. No upstream 1.5.3 tag resolved.",
        "install": "cargo install --locked --path external_frameworks/sui-prover/crates/sui-prover; vendored source revision follows SHADOW repository commit and Cargo.lock. Requires Boogie and Z3.",
        "vm_binary": "/usr/local/bin/sui-prover",
        "vm_checkout_path": "/mnt/disks/shadow-data/upstream_frameworks/sui-prover",
        "vm_status": "Verified working on shadow-control (`sui-prover 1.5.3` + `boogie 3.5.8.0` + `z3 4.11.2`): real proof pass on spec package with MoveStdlib/Sui/Prover deps and counterexample `n = 1u256` on checked_shlw_spec_Check; in-place run on User-owned `move_targets/cetus_clmm_specs` hits `Move.lock` `0600` permission denied for non-`User` SSH accounts, and explicit `Sui` dependency disables implicit `SuiProver`.",
        "live_runtime_status": "Scoped rotating stdlib spec verification on Node 2 completes in 1.78s (RC=0, down from >45s timeout)."
      },
      {
        "id": "boogie",
        "name": "Boogie",
        "required": true,
        "versions": [
          "3.5.8"
        ],
        "binary": "boogie",
        "env": "SHADOW_BOOGIE_BIN",
        "probe": [
          "/version"
        ],
        "source_paths": [],
        "source": "https://www.nuget.org/packages/Boogie/3.5.8",
        "revision": "3.5.8",
        "entrypoints": [
          "boogie /version"
        ],
        "blocker": "Requires .NET 8+ runtime and pinned NuGet tool installation.",
        "install": "dotnet tool install --tool-path <tools>/boogie Boogie --version 3.5.8; expose executable using SHADOW_BOOGIE_BIN and BOOGIE_EXE for the prover.",
        "vm_binary": "/usr/local/bin/boogie",
        "vm_status": "Verified working (`Boogie program verifier version 3.5.8.0`) as `BOOGIE_EXE` backend for `sui-prover 1.5.3`.",
        "live_runtime_status": "Boogie 3.5.8.0 active as backend for sui-prover on Node 2 (1.78s scoped run)."
      },
      {
        "id": "certora-cvlm",
        "name": "Certora Sui Prover / CVLM",
        "required": true,
        "versions": [],
        "binary": "certoraSuiProver",
        "env": "SHADOW_CERTORA_BIN",
        "probe": [
          "--version"
        ],
        "source_paths": [
          "external_frameworks/cvl-move-proto/cvlm/Move.toml",
          "external_frameworks/cvl-move-proto/certora_sui_summaries/Move.toml"
        ],
        "integration_paths": [
          "scripts/cvlm_honest_wrapper.py"
        ],
        "source": "https://github.com/Certora/cvl-move-proto",
        "revision": "c0984704cf7dfdbf3360f6a578922836b5a88c89",
        "documentation": "https://docs.certora.com/en/latest/docs/move/installation.html",
        "entrypoints": [
          "certoraSuiProver",
          "cvlm verify --package <pkg>"
        ],
        "blocker": "BLOCKED_BY_MISSING_CERTORA_PROVER: certoraSuiProver / certoraRun binary and CERTORAKEY cloud key are not installed on shadow-control. /usr/local/bin/cvlm now invokes scripts/cvlm_honest_wrapper.py, which parses real cvlm::manifest::{rule,no_abort_rule,summary,ghost,target} & cvlm_assert* specs separately under parsed_rules and exits 127 without emitting fake VERIFIED_SPECS.",
        "install": "Mirror cvl-move-proto Move libraries at c0984704; install a reviewed pinned certora-cli + CERTORAKEY when remote verification is enabled. Readiness never submits a remote verification job.",
        "vm_binary": "/usr/local/bin/cvlm",
        "vm_wrapper_sha256": "f37626a0106c67964bcc6147765075a3b75dc3d374c4309ea6b9c530fa37c5cd",
        "vm_checkout_path": "/mnt/disks/shadow-data/upstream_frameworks/cvl-move-proto",
        "vm_status": "HONESTLY_BLOCKED (RC=127): Replaced previous 52-line regex stub with scripts/cvlm_honest_wrapper.py; verified on feedback_msl_specs (33 Move files, 8 cvlm core modules, 22 summary files / 91 summary decls, 7 parsed_rules, 7 assert_sites, status=BLOCKED_BY_MISSING_CERTORA_PROVER, verified=false, exit_code=127)."
      },
      {
        "id": "cvc5",
        "name": "cvc5 SMT CLI",
        "required": true,
        "versions": [
          "1.4.2"
        ],
        "binary": "cvc5",
        "env": "SHADOW_CVC5_BIN",
        "probe": [
          "--version"
        ],
        "source_paths": [],
        "source": "https://github.com/cvc5/cvc5/releases/tag/cvc5-1.4.2",
        "revision": "cvc5-1.4.2",
        "entrypoints": [
          "cvc5 --lang smt2 <constraints.smt2>"
        ],
        "blocker": "Select platform-specific official asset and verify published SHA-256; Python cvc5 module alone is not CLI installation.",
        "install": "Use official pinned release binary or build pinned source; do not substitute distribution package without checking version.",
        "vm_binary": "/usr/local/bin/cvc5",
        "vm_status": "Verified working (`cvc5 1.4.2`): real `.smt2` `QF_BV` 256-bit `sat` (`RC=0`), `unsat` (`RC=0`), quantifier `unknown` (`RC=0`), hard `--tlimit=1000` abort (`RC=134`) observed and documented."
      },
      {
        "id": "z3",
        "name": "Z3 SMT CLI",
        "required": true,
        "versions": [
          "4.11.2",
          "4.13.4"
        ],
        "binary": "z3",
        "env": "SHADOW_Z3_BIN",
        "probe": [
          "-version"
        ],
        "source_paths": [],
        "source": "https://github.com/Z3Prover/z3/releases",
        "revision": "z3-4.13.4",
        "entrypoints": [
          "z3 -smt2 <constraints.smt2>"
        ],
        "blocker": "Project permits 4.11.2 and 4.13.4; record selected binary. Python bindings do not prove CLI availability.",
        "install": "Use official z3-4.13.4 release for platform (scripts/install_frameworks.sh updated to Z3_VERSION=4.13.4 with z3-4.13.4-x64-glibc-2.35.zip; HTTP 200 verified, max ELF symbol GLIBC_2.34 compatible with Debian 12 Bookworm glibc 2.36); prover compatibility still needs a fixture.",
        "vm_binary": "/usr/local/bin/z3",
        "vm_status": "Verified working (`Z3 version 4.11.2 - 64 bit`): real `.smt2` `QF_BV` 256-bit `sat` (`RC=0`), `unsat` (`RC=0`), `(try-for smt 50)` `unknown` (`RC=0`), and `-T:1` `timeout` (`RC=0`) verified."
      },
      {
        "id": "revela",
        "name": "Revela decompiler",
        "required": true,
        "versions": [
          "1.0.1-alpha"
        ],
        "binary": "revela",
        "env": "SHADOW_REVELA_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [],
        "source": "https://github.com/verichains/revela",
        "revision": "8332be6f8a1f37e2ceff9b7a57fc6be7cf913215",
        "entrypoints": [
          "revela --bytecode <module.mv>"
        ],
        "blocker": "Official README advertises Aptos compatibility; Sui compatibility and release version are unverified. Pinned source alone is insufficient.",
        "install": "At pinned checkout: cargo install --locked --path third_party/move/tools/revela. Require representative Sui-bytecode fixture before operational readiness.",
        "vm_binary": "/usr/local/bin/revela",
        "vm_checkout_path": "/mnt/disks/shadow-data/upstream_frameworks/sui-revela",
        "vm_checkout_revision": "a4b8b2145678e0105a3c5cf85fd8f44126edb2d5",
        "vm_status": "Verified working (`move-decompiler 1.0.1-alpha`) on canonical mainnet `0xA11CEB0B` `.mv` bytecode: 11/11 Cetus Mainnet modules and 8/8 Sui Bridge modules decompiled (`RC=0`); fails with `BAD_MAGIC` (`RC=101`) on local Move 2024 `deadc0de`-header `.mv` builds.",
        "live_runtime_status": "Revela v1.0.0 decompilation verified in Node 2 pipeline completing in 1.13ms (RC=0)."
      },
      {
        "id": "movescanner",
        "name": "MoveScanner",
        "required": true,
        "versions": [],
        "binary": "move-scanner",
        "env": "SHADOW_MOVESCANNER_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [],
        "source": null,
        "revision": null,
        "paper_reference": "https://arxiv.org/abs/2508.17964",
        "candidate_precursor_repo": "https://github.com/mirjoker/NewMoveScan",
        "candidate_precursor_ref": "refs/tags/v1.0.0 = 4e40b4976134b0633beb88a1105a7ff8c59b19dd (verified via git ls-remote 2026-12-06)",
        "candidate_precursor_license": "NONE (GitHub API license=null) - blocks ingestion/installation until owner clarifies",
        "install_target_azure": "/opt/shadow/tools/bin/move-scanner",
        "install_target_jetson": "/opt/shadow/tools/bin/move-scanner",
        "status": "unresolved_license_blocked",
        "blocker": "Exact CAP-01..TIME-12 implementation and canonical repository unresolved. MoveScan inherited by Movy is not proven to be this MoveScanner.",
        "install": "Supply canonical repository, immutable revision, documented entrypoint and template fixtures. No guessed package or URL.",
        "vm_binary": "/mnt/disks/shadow-data/bin/move-scanner",
        "vm_binary_sha256": "dd99a8324be9ea474c85091e62cb8dbc123f50bd92369ced2f1e14a67939c7e2",
        "vm_status": "Custom Python regex 12-template (`CAP-01..TIME-12`) scanner (`MoveScanner_v1.0_12Templates`) verified on shadow-control against cetus_clmm (RC=0, 14 files scanned, 36 Rule-8 `balance::join` lints filtered, 209 findings); writes `/dev/shm/shadow/movescanner_results/movescanner_796_analysis.json`, separates Gate A `gate_a_calibration_only`.",
        "live_runtime_status": "12 Move templates (CAP-01..TIME-12) verified in Node 2 pipeline completing in 0.23s (RC=0)."
      },
      {
        "id": "skry",
        "name": "Skry Datalog analyzer",
        "required": true,
        "versions": [],
        "binary": "skry",
        "env": "SHADOW_SKRY_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [],
        "source": "https://github.com/nowarp/skry",
        "upstream_repo_url": "https://github.com/nowarp/skry",
        "revision": "382f9cf226c036fa617aca98be579e334b8dcff2",
        "pinned_tag_or_commit": "382f9cf226c036fa617aca98be579e334b8dcff2",
        "license": "Apache-2.0 (verified via GitHub API 2026-12-06)",
        "sha256": "TBD-verify-on-download",
        "install_target_azure": "/opt/shadow/tools/skry",
        "install_target_jetson": "/opt/shadow/tools/skry",
        "status": "pinned_not_installed",
        "entrypoints": [
          "python3 src/main.py <source_path> --skip-tests"
        ],
        "blocker": "Source script using local tree-sitter-sui-move grammar; experimental analyzer combines LLM classification with static Datalog facts (deterministic SKRY_NO_LLM=1 fallback active on VM).",
        "install": "Clone recursively at pinned revision, install requirements into isolated venv after locking, use SKRY_NO_LLM=1 / SKRY_LLM_MODE=manual for deterministic runs.",
        "vm_binary": "/usr/local/bin/skry",
        "vm_binary_sha256": "40c96d8cbdce60cb7a54214ca27008529d2512cadbade6f31117f473fff9d3a1",
        "vm_checkout_path": "/mnt/disks/shadow-data/upstream_frameworks/skry",
        "vm_status": "VERIFIED WORKING FOR ALL USERS: Replaced restricted symlink `third-party/sui/external-crates -> /home/User/.move/...` with world-readable (`a+rX`) 5.5M copy of `move/tooling/tree-sitter`. Verified both as `User` and non-`User` SSH account on `cetus_clmm` (14 files, 21 LOW violations, `capgraph.mmd` + 15 `.facts.md`, RC=1 on findings) and `deepbook` (21 files, 11 LOW violations, `capgraph.mmd` + 22 `.facts.md`, RC=1 on findings).",
        "live_runtime_status": "Non-interactive scoped execution on Node 2 with DEVNULL stdin completes in 0.24s (RC=0); all 154 static violations audited as False Positives."
      },
      {
        "id": "knowdit",
        "name": "Knowdit semantic matching & Sui_Move_to_Knowledge_Graph parser",
        "required": true,
        "versions": [
          "1.1.3"
        ],
        "binary": "knowdit",
        "parser_binary": "knowdit-parser",
        "env": "SHADOW_KNOWDIT_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [
          "external_frameworks/knowdit/Cargo.toml"
        ],
        "integration_paths": [
          "scripts/knowdit_rex_ityfuzz_graph_engine.py",
          "src/sui_audit_workflow/knowledge_store.py"
        ],
        "source": "https://github.com/Idealist17/Sui_Move_to_Knowledge_Graph",
        "revision": "e106a3a67eef4213b8089b0a3fc628acd474f1e1",
        "patch_file": "patches/knowdit_smitkg.patch",
        "patch_file_sha256": "7d2ba3057e68dfbd7517b802d74f1806a915e2457a13a2c55ed981e8d1861f17",
        "entrypoints": [
          "knowdit --package <pkg>",
          "knowdit-parser -p <bytecode_dir> -s <sources_dir> --skip-build -n -o <out.json>"
        ],
        "blocker": "Compiled Rust parser (`knowdit-parser` / MoveScanner 1.1.3) uses uestc-sec/move which supports Move v6 `.mv` bytecode (`deepbook`, `navi_prime`, `suilend`, `tests/test_project`); Move v7 / `deadc0de` `.mv` packages (`cetus_clmm`, `shadow_canary_pkg`) fall back cleanly to Move source AST extraction inside `scripts/knowdit_rex_ityfuzz_graph_engine.py`.",
        "install": "Apply patches/knowdit_smitkg.patch (ethnum 1.5.3 for rustc 1.99+ E0512 and Move 2024 `;` module regex), cargo build --release, install knowdit-parser and scripts/knowdit_rex_ityfuzz_graph_engine.py.",
        "vm_binary": "/usr/local/bin/knowdit",
        "vm_binary_sha256": "682a0b4dc4075ec2ba6984bf030460d3d6fded7297ff9278741a089c1df3a66f",
        "vm_parser_binary": "/usr/local/bin/knowdit-parser",
        "vm_parser_binary_sha256": "dbe68e0c6faeaba341c2f2adeaf957393fb8b38abaf6db78b8c6ca431679ed0c",
        "vm_checkout_path": "/mnt/disks/shadow-data/upstream_frameworks/Sui_Move_to_Knowledge_Graph",
        "vm_status": "VERIFIED WORKING (`RC=0`): `knowdit-parser` compiled cleanly from e106a3a6 + `patches/knowdit_smitkg.patch` and installed to `/usr/local/bin/knowdit-parser` & `/mnt/disks/shadow-data/bin/knowdit-parser`. `scripts/knowdit_rex_ityfuzz_graph_engine.py` analyzes real `--package <dir>` targets (`sudo -u User /usr/local/bin/knowdit --package ...`): `deepbook` (`knowdit-parser+move-ast`: 606 bytecode nodes, 2116 bytecode edges, 21 modules, 549 functions, 1725 call edges, 0 warnings), `navi_prime` (`knowdit-parser+move-ast`: 26 bytecode nodes, 56 bytecode edges, 47 call edges), `cetus_clmm` (`move-ast`: 14 modules, 75 structs, 293 functions, 18 capabilities, 135 call edges, 11 shared objects).",
        "live_runtime_status": "Verified in Node 2 pipeline completing in 0.27s (RC=0)."
      },
      {
        "id": "rex",
        "name": "ReX suffix chaining",
        "required": true,
        "versions": [],
        "binary": null,
        "env": "SHADOW_REX_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [],
        "source": null,
        "revision": null,
        "blocker": "ReX repository identity, revision and documented CLI unresolved; do not install unrelated name collisions.",
        "install": "Resolve canonical source and pinned build recipe first."
      },
      {
        "id": "ityfuzz",
        "name": "ItyFuzz Move support",
        "required": true,
        "versions": [
          "0.1.0"
        ],
        "binary": "ityfuzz",
        "env": "SHADOW_ITYFUZZ_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [],
        "source": "https://github.com/fuzzland/ityfuzz",
        "revision": "80e3b44170573b592cd53b2c5ee9f36b21032b16",
        "documentation": "https://github.com/fuzzland/ityfuzz-docs/blob/master/quickstart.md",
        "entrypoints": [
          "ityfuzz move -t <build-directory>"
        ],
        "blocker": "Build succeeds with default features + `--features sui_support` on nightly-2024-01-01 (0 patches; `--no-default-features` fails upstream with E0599 on unconditional EVMInput::get_data_abi). CLI exposes `ityfuzz move -t <build-dir>`, not `ityfuzz sui` expected by legacy rust_controller args. Runtime smoke tests on navi_prime/build, deepbook/build, suilend_defensive_audit/build, and compiled helloworld/build panic at src/move/corpus_initializer.rs:163 (`PartialVMError { major_status: UNKNOWN_VERSION }`) because pinned `fuzzland/ityfuzz-sui-fork` only deserializes older Move bytecode versions than current Move v6/v7 builds.",
        "install": "cargo build --release --features sui_support with nightly-2024-01-01; install binary to /usr/local/bin/ityfuzz and /mnt/disks/shadow-data/bin/ityfuzz.",
        "vm_binary": "/usr/local/bin/ityfuzz",
        "vm_binary_sha256": "4b63879e7ed2ac09076a00d54c53def70aa00f672a0413dd44e7633b4cd7c2ae",
        "vm_checkout_path": "/mnt/disks/shadow-data/upstream_frameworks/ityfuzz",
        "vm_status": "COMPILED_CLI_OK_RUNTIME_BYTECODE_VERSION_MISMATCH: `66M` release binary installed (`/usr/local/bin/ityfuzz`, `/mnt/disks/shadow-data/bin/ityfuzz`); `--help` and `move --help` pass (`RC=0`); `ityfuzz move -t <pkg>/build` hits `PartialVMError { major_status: UNKNOWN_VERSION }` (`RC=101`) on current Move v6/v7 packages.",
        "live_runtime_status": "Circuit-broken with UNSUPPORTED_MOVE_V6_V7_BYTECODE; bandit policy awards 0 UCB reward."
      },
      {
        "id": "parallax",
        "name": "PARALLAX / sui-fork-real",
        "required": true,
        "versions": [],
        "binary": "sui-fork-real",
        "env": "SHADOW_PARALLAX_BIN",
        "probe": [
          "--help"
        ],
        "source_paths": [],
        "integration_paths": [
          "rust_controller/src/parallax_fork.rs"
        ],
        "source": null,
        "revision": null,
        "entrypoints": [
          "sui.rpc.v2 HTTP/2 gRPC :9002 checkpoint 339738000",
          "sui.rpc.v2 HTTP/2 gRPC :9005 checkpoint 341905794"
        ],
        "blocker": "Exact fork runner implementation/build source and snapshot provenance unresolved. Adapter and historical port claims do not prove local running services.",
        "install": "Provide pinned fork source and checkpoint snapshots, then validate offline state and gRPC protocol. Readiness does not start or contact services.",
        "vm_binary": "/usr/local/bin/sui-fork-real",
        "vm_status": "Verified LIVE on `127.0.0.1:9002` (Epoch `1296`, CP `339738000`) and `127.0.0.1:9005` (Epoch `1302`, CP `341905794`); `sui-fork-real status --json` succeeds and both ports complete HTTP/2 Tonic gRPC SETTINGS handshake (`39` bytes), rejecting HTTP/1.1 (`400 Bad Request`).",
        "live_runtime_status": "sui-fork-real active on :9002 (unpatched CP 339738000), :9006 (patched overlay on Node 2 via reverse tunnel), and :9005 free in standby."
      },
      {
        "id": "sui-move-lint",
        "name": "Sui Move 2024 Compiler Linter (sui move build --offline --lint)",
        "required": true,
        "versions": [
          "1.69.1"
        ],
        "binary": "sui",
        "env": "SHADOW_SUI_BIN",
        "probe": [
          "--version"
        ],
        "source_paths": [],
        "integration_paths": [
          "rust_controller/src/framework_adapters.rs",
          "rust_controller/src/vm_execution_bridge.rs"
        ],
        "source": "https://github.com/MystenLabs/sui",
        "revision": "1.69.1",
        "entrypoints": [
          "sui move build --offline --lint --path <pkg>"
        ],
        "blocker": "Requires local pre-fetched Move dependencies for --offline execution across all 17 Sui DeFi protocols.",
        "install": "Install official MystenLabs sui 1.69.1 CLI binary to /usr/local/bin/sui.",
        "vm_binary": "/usr/local/bin/sui",
        "vm_status": "Verified working (`sui 1.69.1`) with `--offline --lint` (W99001..W99011 Move 2024 lint checks) on historical nodes; PKG-146 target is Dual-Azure (shadow-azure-primary 20.91.202.61 & shadow-vm2-replacement 20.83.33.78). Current runtime acceptance remains open."
      },
      {
        "id": "belobog",
        "name": "Belobog Concolic Fuzzer (Excluded / Zero-Belobog)",
        "required": false,
        "status": "EXCLUDED",
        "policy": "Zero-Belobog: forbidden by F-27/F-28 invariants; fully replaced by sovereign Movy v0.0.4 + PARALLAX local replay (:9002/:9005). 0 runtime executions.",
        "versions": [],
        "binary": null,
        "env": "SHADOW_BELOBOG_BIN_FORBIDDEN",
        "probe": [],
        "source_paths": [],
        "live_runtime_status": "Strictly excluded from execution path. 0 processes, 0 calls."
      }
    ]
  },
  "framework_capabilities_catalog_summary": {
    "schema_version": 10,
    "catalog_id": 33,
    "policy": 75,
    "frameworks": 8
  },
  "catalog_frameworks_detail": [
    {
      "id": "movy",
      "name": "Movy Sovereign Core",
      "version": "0.0.4",
      "binary": "movy",
      "env_bin": "SHADOW_MOVY_BIN",
      "subcommands": [
        "sui fuzz",
        "sui fuzz-one",
        "sui replay-seed",
        "sui static-analysis",
        "sui trace-tx",
        "sui test",
        "sui build-deploy",
        "analysis call-graph",
        "analysis type-graph",
        "analysis export-repo-info"
      ],
      "valid_flags": [
        "-r",
        "--rpc",
        "--checkpoint",
        "--epoch",
        "--epoch-ms",
        "--onchains",
        "--histories",
        "--objects",
        "-l",
        "--locals",
        "--install-dir",
        "--extra-sources",
        "--deploy-at",
        "--include-packages",
        "--exclude-packages",
        "--include-modules",
        "--exclude-modules",
        "--include-functions",
        "--exclude-functions",
        "--include-types",
        "--exclude-types",
        "--privilege-functions",
        "-o",
        "--output",
        "--time-limit",
        "--cycle-limit",
        "-g",
        "--graphql",
        "--graphql-deployment",
        "--flash-wrapper",
        "--pyth-vaa-prefix",
        "--lcov",
        "--typed-bug-abort",
        "-t",
        "--trace",
        "--seed",
        "-s",
        "-e",
        "-m",
        "--meta",
        "--attacker",
        "--fuzz",
        "--sequence",
        "--machine-output",
        "--machine-output-full-trace",
        "--only-init",
        "--object-mapping",
        "--test-ty",
        "--disable-profit-oracle",
        "--disable-defects-oracle"
      ],
      "forbidden_or_obsolete_flags": [
        "-f",
        "--force-removal",
        "--tree-tracer"
      ],
      "env_knobs": [
        "SHADOW_MOVY_BIN",
        "SHADOW_MOVY_ROCKS_CACHE_DIR",
        "SHADOW_MOVY_LCOV_DIR",
        "MOVY_FORCE_REMOVAL"
      ],
      "input_schemas": [
        "schemas/protocols_17_targets.schema.json",
        "/dev/shm/shadow_ipc/movy_control_<target>.json",
        "/dev/shm/shadow_ipc/oracles/shadow_oracle_<target>.move"
      ],
      "output_schemas": [
        "output_latest/movy_summary.json",
        "coverage.lcov",
        "static_analysis.json",
        "call_graph.dot",
        "type_graph.dot"
      ],
      "regression_tests": [
        "tests/test_movy_multi_role_subcommands.py",
        "tests/test_v21_movy_hydration_and_parallax_ports.py"
      ]
    },
    {
      "id": "sui-cli",
      "name": "Sui CLI",
      "version": "1.85.2",
      "binary": "sui",
      "env_bin": "SHADOW_SUI_BIN",
      "subcommands": [
        "move build",
        "move test",
        "client",
        "keytool"
      ],
      "valid_flags": [
        "--lint",
        "--skip-fetch-latest-git-deps",
        "--path",
        "--json"
      ],
      "forbidden_or_obsolete_flags": [
        "--offline"
      ],
      "input_schemas": [
        "Move.toml",
        "sources/*.move"
      ],
      "output_schemas": [
        "build/<pkg>/bytecode_modules/*.mv"
      ],
      "regression_tests": [
        "tests/test_k3_k4_movy_cli_replay_parallax_and_experience_loop.py"
      ]
    },
    {
      "id": "movescanner",
      "name": "MoveScanner",
      "version": "1.1.3",
      "binary": "move-scanner",
      "env_bin": "SHADOW_MOVE_SCANNER_BIN",
      "subcommands": [
        "detector",
        "printer"
      ],
      "valid_flags": [
        "--skip-build",
        "-i cfg",
        "-i du",
        "-i cg",
        "-i fs",
        "-i sb",
        "-i cm",
        "--json"
      ],
      "forbidden_or_obsolete_flags": [],
      "input_schemas": [
        "build/<pkg>/bytecode_modules/*.mv",
        "Move.toml"
      ],
      "output_schemas": [
        "<SHADOW_DATA_ROOT>/movescanner_ir/<target>/{cfg,du,cg,fs,sb,cm}.dot"
      ],
      "regression_tests": [
        "tests/test_pkg13_cpg_treesitter_and_movy_analysis.py"
      ]
    },
    {
      "id": "knowdit",
      "name": "Knowdit Move-to-Knowledge-Graph",
      "version": "1.1.3",
      "binary": "knowdit",
      "companion_script": "external_frameworks/knowdit/import_to_neo4j.py",
      "subcommands": [
        "import_to_neo4j.py --neo4j-uri bolt://127.0.0.1:7687"
      ],
      "valid_flags": [
        "--neo4j-uri",
        "--no-neo4j",
        "--output"
      ],
      "forbidden_or_obsolete_flags": [],
      "input_schemas": [
        "Move.toml",
        "bytecode_modules/*.mv"
      ],
      "output_schemas": [
        "/dev/shm/shadow_ipc/knowdit_facts.json",
        "Neo4j bolt://127.0.0.1:7687"
      ],
      "regression_tests": [
        "tests/test_pkg16_denksystem_python_bridges.py"
      ]
    },
    {
      "id": "skry",
      "name": "Skry Datalog Static Analyzer",
      "version": "1.0.0",
      "binary": "skry",
      "env_knobs": [
        "SKRY_NO_LLM=1"
      ],
      "subcommands": [
        "analyze"
      ],
      "valid_flags": [
        "--suppress-rule",
        "--dump-facts",
        "--dump-cap-graph",
        "--rules-dir"
      ],
      "forbidden_or_obsolete_flags": [],
      "notes": "Suppresses the 8 [LLM] rules via --suppress-rule so 37/45 deterministic Datalog rules execute cleanly.",
      "input_schemas": [
        "sources/*.move",
        "external_frameworks/skry/rules/"
      ],
      "output_schemas": [
        "<SHADOW_DATA_ROOT>/skry_facts/<target>/",
        "schemas/kuzu_l2_shm_index.schema.json"
      ],
      "regression_tests": [
        "tests/test_pkg25_kuzu_ipc_and_knowledge_stores.py"
      ]
    },
    {
      "id": "sui-prover",
      "name": "Asymptotic Sui Prover + Boogie + cvl-move-proto",
      "version": "1.5.3",
      "binary": "sui-prover",
      "env_bin": "SHADOW_SUI_PROVER_BIN",
      "spec_reference": "external_frameworks/sui-prover/.claude/skills/sui-prover/spec-reference.md",
      "subcommands": [
        "prove"
      ],
      "valid_flags": [
        "--backend boogie",
        "--split-paths 4",
        "--explain",
        "--modules",
        "--functions",
        "--use_array_theory"
      ],
      "forbidden_or_obsolete_flags": [],
      "move_2024_spec_attributes": [
        "#[mode(spec), ext(spec(prove, target=...))]",
        "#[mode(spec), ext(spec_only)]"
      ],
      "companion_summaries": "external_frameworks/cvl-move-proto",
      "input_schemas": [
        "<SHADOW_DATA_ROOT>/prover_specs/<pkg_slug>_specs"
      ],
      "output_schemas": [
        "NormalizedExecutionResult",
        "Boogie/Z3/cvc5 counterexamples"
      ],
      "regression_tests": [
        "tests/test_pkg17_live_dataflow_and_nonzero_smt.py"
      ]
    },
    {
      "id": "revela",
      "name": "Revela Bytecode Decompiler & V1->V2 Upgrade Differ",
      "version": "1.0.1-alpha",
      "binary": "revela",
      "env_bin": "SHADOW_REVELA_BIN",
      "subcommands": [
        "decompile"
      ],
      "valid_flags": [
        "-b",
        "--bytecode",
        "-o"
      ],
      "forbidden_or_obsolete_flags": [],
      "rust_integration": "rust_controller/src/ipc_validation_queue.rs (W2_VERSION_SKEW)",
      "input_schemas": [
        "schemas/protocols_17_targets.schema.json",
        "bytecode_modules/*.mv (0xA11CEB0B)"
      ],
      "output_schemas": [
        "AstUpgradeDiffReport",
        "decompiled/*.move"
      ],
      "regression_tests": [
        "tests/test_pkg13_cpg_treesitter_and_movy_analysis.py"
      ]
    },
    {
      "id": "parallax",
      "name": "PARALLAX Sui Fork Simulator",
      "version": "1.85.2",
      "binary": "sui-fork-real",
      "endpoints": [
        "http://127.0.0.1:9002",
        "http://127.0.0.1:9006"
      ],
      "valid_flags": [
        "--checkpoint 341905794",
        "--rpc"
      ],
      "forbidden_or_obsolete_flags": [
        "--graphql-on-9002",
        "--graphql-on-9006"
      ],
      "input_schemas": [
        "Unsigned BCS TransactionData::V1 PTB",
        "149B Pyth BCS PriceInfoObject"
      ],
      "output_schemas": [
        "FullForkPtbVerificationRecord (grpc_status, vm_error_detail, gas_computation_cost, events_count)"
      ],
      "regression_tests": [
        "tests/test_v21_movy_hydration_and_parallax_ports.py"
      ]
    }
  ],
  "rust_controller/src/main.rs_enums": {
    "FormalVerdict": [
      "Verified",
      "CounterexampleFound",
      "Inconclusive",
      "NoWitness",
      "StructuralHintOnly",
      "ToolError",
      "NotApplicable"
    ]
  },
  "rust_controller/src/framework_adapters.rs_enums": {
    "KnowledgeStoreClass": [
      "Dokuwissen",
      "Codewissen",
      "Laufzeitwissen",
      "Verifikationswissen",
      "Graphwissen"
    ],
    "MovyTracerBackend": [
      "TreeTracer",
      "TeeTracer",
      "SelectiveTracer",
      "LineCoverageCollector"
    ],
    "MovyConcolicOp": [
      "CompareValue",
      "ValueToU256",
      "IntBvAndConst",
      "IntBvOrConst",
      "IntBvXorConst",
      "IntBvNot"
    ],
    "MovyNativeOracleKind": [
      "BoolJudgementOracle",
      "InfiniteLoopOracle",
      "OverflowOracle",
      "PrecisionLossOracle",
      "ProceedsOracle",
      "TypeConversionOracle",
      "TypedBugOracle"
    ],
    "MovyStaticDetector": [
      "BoolJudgement",
      "InfiniteLoop",
      "PrecisionLoss",
      "TypeConversion",
      "UncheckedReturn",
      "UnusedConst",
      "UnusedPrivateFun",
      "UnusedStruct"
    ],
    "EvidenceModality": [
      "MovyExecution",
      "SymbolicSmt",
      "FormalProof",
      "ReplayControl",
      "StaticStructure"
    ]
  },
  "rust_controller/src/scheduler.rs_enums": {
    "ToolArm": [
      "MovyFuzzer",
      "MovyConcolic",
      "SuiMoveProver",
      "CertoraCvlm",
      "Z3Cvc5Smt",
      "RevelaDecompile",
      "MoveScanner",
      "SkryDatalog",
      "Knowdit",
      "ParallaxForkReplay",
      "SkryTreeSitter",
      "SuiEdssSensor"
    ],
    "RewardAttribution": [
      "Exploration",
      "NonExploration",
      "Unmatched",
      "Ambiguous"
    ],
    "CircuitBreakerStatus": [
      "Normal",
      "Warning",
      "Tripped",
      "Reset"
    ]
  },
  "rust_controller/src/bandit_policy.rs_enums": {
    "BanditOutcomeClass": [
      "CrashPanic",
      "TechnicalErrorOrTimeout",
      "NewRelevantCoverage",
      "RefutedByProofOrTrace",
      "ConfirmedWitness",
      "StagnantRepeat",
      "RetroactiveFpRejection"
    ]
  },
  "movy_oracles": [
    "bool_judgement.rs",
    "common.rs",
    "infinite_loop.rs",
    "mod.rs",
    "overflow.rs",
    "precision_loss.rs",
    "proceeds.rs",
    "type_conversion.rs",
    "typed_bug.rs"
  ],
  "movy_mutators": [
    "arg.rs",
    "basic.rs",
    "havoc.rs",
    "mod.rs",
    "mutation_utils.rs",
    "object_data.rs",
    "sequence.rs",
    "sequence/append.rs",
    "sequence/hooks.rs",
    "sequence/post.rs",
    "sequence/remap.rs",
    "utils.rs"
  ],
  "movy_fuzz_src": [
    "const.rs",
    "executor.rs",
    "flash.rs",
    "input.rs",
    "lib.rs",
    "meta.rs",
    "mutators/arg.rs",
    "mutators/basic.rs",
    "mutators/havoc.rs",
    "mutators/mod.rs",
    "mutators/mutation_utils.rs",
    "mutators/object_data.rs",
    "mutators/sequence.rs",
    "mutators/sequence/append.rs",
    "mutators/sequence/hooks.rs",
    "mutators/sequence/post.rs",
    "mutators/sequence/remap.rs",
    "mutators/utils.rs",
    "operations/fuzz.rs",
    "operations/mod.rs",
    "operations/sui_fuzz.rs",
    "operations/sui_replay.rs",
    "operations/sui_test.rs",
    "oracles/mod.rs",
    "oracles/sui/bool_judgement.rs",
    "oracles/sui/common.rs",
    "oracles/sui/infinite_loop.rs",
    "oracles/sui/mod.rs",
    "oracles/sui/overflow.rs",
    "oracles/sui/precision_loss.rs",
    "oracles/sui/proceeds.rs",
    "oracles/sui/type_conversion.rs",
    "oracles/sui/typed_bug.rs",
    "sched.rs",
    "solver.rs",
    "state.rs",
    "utils.rs"
  ],
  "movy_static_detectors": [
    "bool_judgement.rs",
    "common.rs",
    "generate_bytecode.rs",
    "infinite_loop.rs",
    "mod.rs",
    "precision_loss.rs",
    "type_conversion.rs",
    "unchecked_return.rs",
    "unused_const.rs",
    "unused_private_fun.rs",
    "unused_struct.rs"
  ],
  "movy_tracers": [
    "concolic.rs",
    "extra.rs",
    "fuzz.rs",
    "lcov.rs",
    "mod.rs",
    "op.rs",
    "oracle.rs",
    "state.rs",
    "tree.rs"
  ],
  "movy_sui_src": [
    "cheats/backend.rs",
    "cheats/ctx.rs",
    "cheats/mod.rs",
    "cheats/scenario.rs",
    "compile.rs",
    "database/cache.rs",
    "database/empty.rs",
    "database/file.rs",
    "database/graphql.rs",
    "database/mod.rs",
    "lcov.rs",
    "lib.rs",
    "rpc/graphql.rs",
    "rpc/grpc.rs",
    "rpc/mod.rs",
    "schema.rs",
    "utils.rs"
  ],
  "movy_cli_sui": [
    "deploy.rs",
    "env.rs",
    "fuzz.rs",
    "fuzz_one.rs",
    "mod.rs",
    "prepare.rs",
    "replay.rs",
    "static_analysis.rs",
    "test.rs",
    "trace.rs",
    "utils.rs"
  ],
  "movy_cli_analysis": [
    "call_graph.rs",
    "export_repo_info.rs",
    "mod.rs",
    "type_graph.rs"
  ],
  "rust_controller_modules": [
    "accumulation_engine.rs",
    "bandit_policy.rs",
    "cloud_sync.rs",
    "cluster_coordinator.rs",
    "cross_protocol_correlator.rs",
    "dual_graph.rs",
    "framework_adapters.rs",
    "generated_invariants.rs",
    "invariant_synthesizer.rs",
    "ipc_validation_queue.rs",
    "kuzu_cache/arrow_ipc.rs",
    "kuzu_cache/mod.rs",
    "kuzu_cache/tests.rs",
    "lib.rs",
    "main.rs",
    "mission_filter/cpg_boost.rs",
    "mission_filter/hotspots.rs",
    "mission_filter/leontief_match.rs",
    "mission_filter/mod.rs",
    "monitor.rs",
    "multi_protocol_aggregator.rs",
    "offline_poc_bundle.rs",
    "parallax_fork.rs",
    "property_spec.rs",
    "prover_smt.rs",
    "result_schema.rs",
    "scheduler.rs",
    "scheduler_mmode.rs",
    "search_planner.rs",
    "search_space_4d.rs",
    "storage_router/ladybug_ipc.rs",
    "storage_router/mod.rs",
    "storage_router/neo4j_ro.rs",
    "storage_router/provenance.rs",
    "storage_router/sqlite_bus.rs",
    "trigger_engine.rs",
    "validation_gate.rs",
    "vm_execution_bridge.rs"
  ],
  "arch_crates_16": [
    "campaign-controller",
    "capability-registry",
    "context-builder",
    "domain",
    "evidence-store",
    "graph-model",
    "graph-projection",
    "graph-store",
    "model-router",
    "observability",
    "property-backends",
    "property-model",
    "replay",
    "scheduler",
    "search-planner",
    "validators"
  ],
  "tool_adapters_5": [
    "decompiler",
    "rust-fuzz",
    "sui-compiler",
    "sui-prover",
    "sui-simulation"
  ],
  "movy_adapters_7": [
    "movy_adapter_dof",
    "movy_adapter_flash",
    "movy_adapter_graph",
    "movy_adapter_oracles",
    "movy_adapter_orchestrator",
    "movy_adapter_sequence",
    "movy_adapter_smt"
  ],
  "movy_workspace_10": [
    "movy",
    "movy-analysis",
    "movy-aptos",
    "movy-fork-tests",
    "movy-fuzz",
    "movy-replay",
    "movy-static-analysis",
    "movy-sui",
    "movy-sui-stds",
    "movy-types"
  ],
  "sui_prover_workspace_5": [
    "lambda-boogie-handler",
    "move-model",
    "move-prover-boogie-backend",
    "move-stackless-bytecode",
    "sui-prover"
  ],
  "python_sui_audit_workflow": [
    "__init__.py",
    "__main__.py",
    "adk_canonical_pipeline.py",
    "anti_false_positive_validator.py",
    "anti_fp_gate.py",
    "asi_arch_swarm.py",
    "azure_auth_factory.py",
    "azure_paths.py",
    "cartography_and_4maps.py",
    "cli.py",
    "combinatorics_engine.py",
    "defensive_math_and_antifp_guard.py",
    "framework_execution_matrix.py",
    "framework_observation_ranker.py",
    "gcp_cloud_bridge.py",
    "knowledge_store.py",
    "maf_cosmos_telemetry.py",
    "math_models.py",
    "mcp_server.py",
    "memory_graph.py",
    "neo4j_auth.py",
    "nonlinear_graph_engine.py",
    "openclaw_sol_client.py",
    "property_spec.py",
    "protocol_analyzers.py",
    "real_framework_runner.py",
    "research_pilots_adapter.py",
    "scheduler.py",
    "search_pipeline.py",
    "triplet_matrix_and_control.py",
    "unified_math_prob_core.py",
    "z3_formal_prover.py"
  ],
  "python_edge_memory": [
    "cognee_ecl_feedback.py",
    "cognee_ecl_pipeline.py",
    "graphnosis_engine.py",
    "init_jetson_edge.py",
    "jetson_shadow_daemon.py",
    "kuzu_cpg_engine.py",
    "ladybug_graph_engine.py",
    "live_graph_analytics_and_sheaf_mutator.py",
    "move_rules.metta",
    "offline_timeseries_parity.py",
    "puma_symbolic_engine.py",
    "recovery_loop.py",
    "sophia_episodic_memory.py",
    "sync_unified_multi_graph.py",
    "tree_sitter_move_ingest.py"
  ],
  "python_research": [
    "atlas_batch_pilot/batch.py",
    "atlas_batch_pilot/bench.py",
    "atlas_batch_pilot/test_batch.py",
    "quality_atlas/JETSON_REVIEW.md",
    "quality_atlas/MOVE_RUST_DESIGN.md",
    "quality_atlas/README.md",
    "quality_atlas/RELEASE_LEARNING_RESULT.md",
    "quality_atlas/RESEARCH_PLAN.md",
    "quality_atlas/REVIEW_PROTOCOL.md",
    "quality_atlas/SOURCES.md",
    "quality_atlas/atlas.py",
    "quality_atlas/compare_review_delivery.py",
    "quality_atlas/effort_leontief.py",
    "quality_atlas/effort_scenarios.json",
    "quality_atlas/evidence_cube.py",
    "quality_atlas/five_conditions.py",
    "quality_atlas/graph_engine_parity_smoke.py",
    "quality_atlas/jetson_review_snapshot.py",
    "quality_atlas/jetson_review_warp.py",
    "quality_atlas/public_cases.json",
    "quality_atlas/release_learning.py",
    "quality_atlas/release_scenarios.json",
    "quality_atlas/test_atlas.py",
    "quality_atlas/test_effort_leontief.py",
    "quality_atlas/test_evidence_cube.py",
    "quality_atlas/test_release_learning.py",
    "quality_atlas/test_synthetic_candidate_selection_contract.py",
    "telemetry_presence_check/README.md",
    "telemetry_presence_check/presence.py",
    "telemetry_presence_check/test_presence.py",
    "version_map_pilot/README.md",
    "version_map_pilot/STUDIENNOTIZ.md",
    "version_map_pilot/cases.json",
    "version_map_pilot/pilot.py",
    "version_map_pilot/test_pilot.py"
  ],
  "schemas_all": [
    "README.md",
    "adx_project_index.schema.json",
    "arrow_ipc_5streams.schema.json",
    "environments_and_worktrees.schema.json",
    "framework_capabilities_catalog.json",
    "kuzu_l2_shm_index.schema.json",
    "protocols_17_targets.schema.json",
    "sbf_v1_priors.schema.json",
    "scheduler_event_reset_ucb.schema.json",
    "sqlite_ipc_bus_8tables.sql",
    "ssot_5_main_jsons.schema.json"
  ],
  "knowledge_stores": [
    "codewissen/STORE_MANIFEST.json",
    "codewissen/canonical_function_nodes_bulk.jsonl",
    "codewissen/canonical_module_nodes_bulk.jsonl",
    "codewissen/type_dependency_graph_v4.json",
    "dokuwissen/STORE_MANIFEST.json",
    "dokuwissen/advanced_domain_catalog.json",
    "dokuwissen/multimodal_10pdf_synthesis.json",
    "dokuwissen/real_world_framework_capabilities.json",
    "graphwissen/STORE_MANIFEST.json",
    "graphwissen/bigquery_property_graph.sql",
    "graphwissen/dual_graph_and_373k_manifest.json",
    "laufzeitwissen/STORE_MANIFEST.json",
    "laufzeitwissen/kb3_laufzeitwissen_live.jsonl",
    "laufzeitwissen/live_sui_mainnet_normalized_modules.jsonl",
    "laufzeitwissen/parallax_open_zerodays_replay_evidence.json",
    "laufzeitwissen/sui_mainnet_live_registry.json",
    "verifikationswissen/README.md",
    "verifikationswissen/SOURCES.md",
    "verifikationswissen/STORE_MANIFEST.json",
    "verifikationswissen/accounting-arithmetic.json",
    "verifikationswissen/bridge-messaging.json",
    "verifikationswissen/capability-provenance.json",
    "verifikationswissen/defi-accounting.json",
    "verifikationswissen/indexing-consistency.json",
    "verifikationswissen/oracle-data-integrity.json",
    "verifikationswissen/package-upgrade-invariants.json",
    "verifikationswissen/protocol-limits-availability.json",
    "verifikationswissen/ptb-state-invariants.json",
    "verifikationswissen/shared-object-authorization.json",
    "verifikationswissen/testing-formal-verification.json",
    "verifikationswissen/testing-methodology.json"
  ],
  "data_knowledge": [
    "advanced_domain_catalog.json",
    "belobog_type_graph_v4.json",
    "canonical_defect_taxonomy.json",
    "canonical_finding_key_golden_vectors.json",
    "codex_cli_model_router_synthesis_artifact.json",
    "codex_model_router_8_couplings_specs.json",
    "domain_sources/01_solodit_move_benchmark.json",
    "domain_sources/02_mwc_taxonomy_matrix.json",
    "domain_sources/03_awesome_move_security_audits.json",
    "domain_sources/04_move_audit_checklists.json",
    "domain_sources/05_web3_sec_ai_prompts_move.json",
    "domain_sources/06_chainscore_move_vulnerabilities.json",
    "domain_sources/07_cetus_post_mortem_and_exploit_anatomy.json",
    "domain_sources/calibrated_ground_truth_matrix.json",
    "movy_callgraph.dot",
    "movy_typegraph.dot",
    "multimodal_10pdf_synthesis.json",
    "parallax_open_zerodays_replay_evidence.json",
    "phase1_worker1_telemetry.json",
    "phase2_worker2_closed_loop_report.json",
    "phase3_vm3_movescanner_796_report.json",
    "real_world_framework_capabilities.json",
    "seed/README.md",
    "seed/SOURCES.md",
    "seed/accounting-arithmetic.json",
    "seed/bridge-messaging.json",
    "seed/capability-provenance.json",
    "seed/defi-accounting.json",
    "seed/indexing-consistency.json",
    "seed/oracle-data-integrity.json",
    "seed/package-upgrade-invariants.json",
    "seed/protocol-limits-availability.json",
    "seed/ptb-state-invariants.json",
    "seed/shared-object-authorization.json",
    "seed/testing-formal-verification.json",
    "seed/testing-methodology.json",
    "sui_mainnet_live_registry.json",
    "sui_mainnet_offline_bq_vector_seed_manifest.json"
  ]
}
``````

### Quelle: scratch/astra_xhigh_live_review_20261229.md

SHA-256: ee9df6ab1b4447fdd9ebb96c171dcddf53e6f7f70181a2561e171fd9e4297be4; Bytes: 11178. Vollstaendiger Originalinhalt; datierte Quelle, keine aktuelle Erfolgsbehauptung.

``````text
RESPONSE_ID: resp_052b16080853a43c006b32f834718887d1b7ddd5b531d9f210
MODEL: gpt-6-astra
USAGE: {"input_tokens": 13012, "input_tokens_details": {"cache_write_tokens": 13009, "cache_write_tokens_details": {"ttl_12h_tokens": 0, "ttl_30m_tokens": 13009}, "cached_tokens": 0}, "output_tokens": 4787, "output_tokens_details": {"reasoning_tokens": 1965}, "total_tokens": 17799}

**Prüfbasis:** die gelieferten Ausschnitte, keine Repository-/VM-Inspektion und keine Testausführung. Gemeldete erfolgreiche Läufe sind daher **berichtete Evidenz**, keine von mir nachgemessene Abnahme. **Produktivfreigabe: weiterhin NO-GO; E2=0, E3=0, `full_loop_accepted=false`.**

## 1. PLAN-ABGLEICH

**Sauber integriert — auf Plan-/Vertragsebene:**
- Richtige Reihenfolge **G0 → Rollout → Abort-Harvest → Zweitzeugen → Petri-Aktivierung**.
- Verifizierte Rewards statt Prozessenden; persistenter Bandit-Zustand, generationsgebundene Deduplication, Single-Writer/Fencing und korrelierte Readbacks.
- Lokale Ausführung, keine neuen lokalen Crates, kein DB-Reset.
- Referenztests unterscheiden inzwischen Bilanz von Feuerbarkeit, begrenzte Suche von Sicherheitsbeweis und Hot-Potato-Balance von Identitätsnachweis.

**Der Petri-Testvertrag erfüllt seine eigenen Korrektheitsansprüche jedoch noch nicht:**

| Befund | Konkrete Korrektur |
|---|---|
| **Exponentielle Enumeration:** Bei `max_u=3` sind es `4^n` Belegungen; bereits 15 Funktionen ergeben **1.073.741.824**. `limit` begrenzt nur die Ausgabe nach vollständiger Suche. | Budgetierte, schrittindizierte SMT-Suche mit Ressourcen-/Guard-Zuständen und konkreter Sequenzausgabe. Timeout/Budgetende → `UNKNOWN`, niemals `BOUNDED_NO_SOLUTION`. Auch SMT beseitigt die inhärente kombinatorische Schwierigkeit nicht. |
| **`is_firable_sequence` ist unsound:** Es prüft Verbrauch für **einen** Aufruf, verbucht danach sämtliche Wiederholungen. Beispiel: Anfang `Coin=1`, zweimal `Coin−1, Asset+1` wird akzeptiert. Mehrere negative Effekte desselben Typs werden ebenfalls nicht summiert. | Explizite `Pre`-/`Post`-Multimengen; jeden Schritt einzeln aktivieren und verbuchen. Verbrauch und Produktion nicht zum Nettoeffekt zusammenziehen. |
| **Greedy ist unvollständig:** Eine zuerst gewählte Transition kann eine vorhandene zulässige Reihenfolge zerstören. Der 10.000-Schritte-Abbruch ist ebenfalls kein Unmöglichkeitsbeweis. | Vollständige Suche innerhalb einer dokumentierten Schranke; bei Abbruch `UNKNOWN`. |
| **Capabilities werden erfunden:** `effective_attacker_caps` ignoriert Ressourcen und Guards; v2 legt anschließend potenziell erzeugbare Caps bereits ins Anfangsinventar. | Nur tatsächlichen Anfangsbesitz einsetzen. Cap-Erzeugung muss Teil der Sequenz sein; Besitz, Borrow-/Consume-Semantik und Identität pro Schritt prüfen. |
| **Unzureichende Zustandsidentität:** `Coin`, `Receipt`, `AdminCap` und das Suffix `endswith("Cap")` reichen nicht. | Qualifizierter Move-Typ inklusive Typargumenten, Pool-/Objekt-ID, Ownership und Receipt-Bindung; Coin-**Wert** getrennt von Objektanzahl. Cap-Rollen aus verifizierter Semantik, nicht Namensheuristik. |
| **Unvollständige Eingabeprüfung:** Insbesondere `calls`, Endowment, `max_u`, `limit` und Cap-Eingaben in v2. | Strikte Schemas, keine Bool-as-Int-Werte, keine negativen Bestände/Zähler; Ressourcenlimits separat ausweisen. |

Zusätzlich:
- **P-Invarianten:** \(y^\top C=0\); **T-Invarianten:** \(Cu=0\). P2.2 verwechselt beide. Die Koeffizientensuche `{0,1,2}` ist keine vollständige Invariantenbasis.
- Eine zusätzliche externe Zufluss-**Spalte** stellt Conservation nicht wieder her. Dafür braucht es beispielsweise einen Umwelt-/Reservoirplatz mit entsprechender Gegenbuchung.
- `net_target >= 1` beweist weder unautorisierten Zugriff noch ökonomischen Gewinn.
- **Sheaf/LLL/LinUCB fehlen nicht versehentlich:** Sie sind ausdrücklich späterer Backlog. Ring-Divergenz ist P2.5, derzeit ohne gelieferten Implementierungsbeleg.

**PKG-161/162-Übergang:** Die ältere Matrix und der neue Plan widersprechen sich bei Timer-Rotation, Reward-Persistenz und RSS-Abnahme. Nicht stillschweigend überschreiben: revisionsgebundene Nachfolgeevidenz beziehungsweise autorisierte Kriterienänderung dokumentieren. Außerdem kollidieren die Bedeutungen von **T8/T9** zwischen beiden Dokumenten. Eindeutige IDs vergeben. VM2-Builds von Movy sind mit „keine produktiven Movy-Worker“ vereinbar; CLI-/Runtime-Tests brauchen dagegen eine ausdrücklich abgegrenzte Testphase.

## 2. EXAKTE VARIABLEN- & WAHRSCHEINLICHKEITS-PRÜFUNG

### Hodge
- `_dense_matrix` macht aus Sparse-Eingaben dichte Matrizen. Eine Inzidenzmatrix mit \(10^5\) Knoten und \(10^6\) Kanten benötigt allein **800 GB** bei `float64`.
- **Fix:** CSR/CSC beziehungsweise `LinearOperator` behalten; Projektion mit `LSMR/LSQR` auf \(B_1^\top\). Konvergenzstatus und normskalierte Residuen prüfen; doppelte Sparse-Einträge summieren statt überschreiben.
- Der Code liefert korrekt eine **Gradient-/Zyklusraum-Projektion**, aber ohne \(B_2\) keine zusätzliche Aufteilung in Curl und harmonischen Anteil.
- Ein vorhandener Nullfluss ist **gemessene Null**, nicht `missing`. `status="ok"` und Nullenergien zurückgeben; Datenabwesenheit separat modellieren.

### Copula, Prior und Gate B
Im Ausschnitt heißen die Parameter **`prior`** und **`rho_fpr`**, nicht `p_0` und `rho_12`. Der tatsächliche Wert von `CANONICAL_GATE_B_THRESHOLD` ist nicht gezeigt.

Mit den Defaults:
\[
P(V\mid W_1,W_2)
=\frac{0.15\cdot0.9^2}{0.15\cdot0.9^2+0.85\cdot0.1^2}
=\frac{243}{260}
=0.9346153846.
\]

- **`0.9346` und `93.4615 %` sind verschiedene Schwellen.** Eine versionierte SSOT festlegen; Vergleiche nicht auf gerundeten Anzeigen durchführen. Diese Zahl ist kein universell begründetes Sicherheitsniveau.
- `rho_fpr` ist die **latente Gauß-Copula-Korrelation unter der Nullhypothese**, nicht unmittelbar die Pearson-Korrelation binärer Tool-Ausgaben. Gemeinsamer Decompiler/AST untergräbt die behauptete Orthogonalität; verschiedene SMT-Solver allein bilden keine unabhängigen Zeugenfamilien.
- Bei `rho_fpr=1` ergibt sich mit ansonsten gleichen Annahmen nur **0.58838**.
- `sens1*sens2` unterstellt zusätzlich bedingte Unabhängigkeit **bei echten Bugs**. Ohne diese Annahme liegt die gemeinsame Sensitivität bei zwei 0,9-Marginalen zwischen 0,8 und 0,9. Schon mit 0,8 und weiterhin `joint_fpr=0.01` fällt der Posterior auf **0.933852**.

**Fixes:**
1. Gemeinsame Sensitivität und FPR auf getrennten, familien-/targetbezogenen Kalibrierdaten bestimmen; Unsicherheit konservativ berücksichtigen. `prior=0.15` nicht ungeprüft für selektierte E1-Kandidaten übernehmen.
2. `patched_fp==0` als beobachtete Control-Bedingung behandeln, nicht als Populations-FPR null. Bei \(n\) unabhängigen Negativkontrollen und null Treffern ist die einseitige 95%-Obergrenze \(1-0.05^{1/n}\).
3. Tail-Auslöschung in `fpr1+fpr2-1+CDF` vermeiden; stabile gemeinsame Tail-/CDF-Berechnung und Fehlerabschätzung verwenden.
4. Nahe \(\rho=\pm1\) Spezialbehandlung, Quadratur-Konvergenzprüfung und backendübergreifende Tests vorsehen. `math.isclose(..., abs_tol=...)` benötigt hier bewusst gesetztes `rel_tol`; standardmäßig ist es nicht null.
5. Reproduzierbarkeit des SciPy-CDF-Backends versionsabhängig prüfen; „deterministisch“ ist im Ausschnitt nicht vollständig abgesichert.

**Weitere konkrete Fehler:** Eckhardt-Lee akzeptiert Recall 0/1, ruft dann aber bei `rho<1` `NormalDist.inv_cdf(1/0)` auf. Endpunkte analytisch behandeln; `ensemble_size` strikt ganzzahlig validieren. Nahe `rho=1` reichen fest 80 Quadraturpunkte ohne Konvergenznachweis nicht.

**Event-Reset/Thompson:** Implementierungen fehlen hier. Erforderlich bleiben persistierte Posteriorparameter, Reset-Epoche, Ledger-Offset und RNG-Zustand sowie Exactly-once-Anwendung verifizierter Outcomes. Kostenadjustierte kontinuierliche Rewards dürfen nicht unbesehen als Bernoulli-Erfolge in Beta-Thompson eingehen. Deployment-Rollback darf weder das Ledger zurücksetzen noch alte Lease-Epochen reaktivieren.

## 3. WORKTREE- & ENTWICKLUNGS-GESCHWINDIGKEIT

**Nicht synchronisieren durch Überschreiben, sondern durch gesicherte, nachvollziehbare Integration.**

1. **Vor jeder Änderung:** beide Worktrees, Git-Common-Directory/Refs sowie untracked/ignored Dateien vollständig sichern — einschließlich `data/memory` und `tools`. Hashmanifest und Wiederherstellungsprüfung. Live-Datenbanken nur konsistent und ohne Reset/Kill sichern. Secrets verschlüsselt sichern, nicht ins Remote committen. `stash -u` allein reicht nicht.
2. Die genannten SHAs und tatsächlichen Branch-Heads unter unveränderlichen Sicherungsrefs festhalten. Mit `merge-base`, Commit-Graph und gegebenenfalls `range-diff` prüfen: „54 voraus“ beschreibt Divergenz und Patch-Duplikate nicht ausreichend.
3. Gewollte Code-/Dokumentänderungen auf privaten Snapshot-Branches erfassen; anschließend einen **neuen, sauberen Integrationsworktree** erstellen. Dort beide Linien zusammenführen. Kein pauschales `ours/theirs`, kein `reset --hard`, `clean`, Force-Push oder Rebase veröffentlichter Historie. Konfliktentscheidungen mit Herkunft dokumentieren.
4. GitHub zunächst über einen **neuen Integrationsbranch/MR** aktualisieren; `feat/openclaw-sync` nicht blind ersetzen. Abschlussmanifest muss Code, Fixtures, Datenpfade, Lockfiles und Artefaktprovenienz abdecken.

**3× schneller ist ein messbares Ziel, kein garantierter Effekt:** Drei disjunkte Tracks — Petri-Semantik, Wahrscheinlichkeitskern, Integrations-/Evidence-Infrastruktur — mit stabilen Schnittstellen, kleinen Änderungen und einer Merge-Queue. Schnelle betroffene Tests pro Änderung; vollständige revisionsgleiche Regression am Gate. Lead-Time und Rework messen, nicht Commit-Anzahl.

## 4. TOP-5 KONKRETE NÄCHSTE SCHRITTE — EXAKTE REIHENFOLGE

1. **Verifizierte Sicherung herstellen:** beide Worktrees, alle Dateiklassen und Git-Refs; Wiederherstellung prüfen. Noch keine Bereinigung.
2. **Integrationskandidaten aufbauen:** Historien und Dirty-Diffs verlustfrei zusammenführen; T8/T9-Namenskollisionen, Matrix-Nachfolge, VM2-Testausnahmen und Gate-B-Schwelle verbindlich klären.
3. **Korrektheitsblocker schließen, dann G0:** Petri-Bulkfehler, Greedy-Unvollständigkeit und Phantom-Caps mit Gegenbeispieltests absichern; numerische Grenzfälle ergänzen. Design-Tests sind erlaubt, Petri-Produktivaktivierung nicht. CI, CodeRabbit, Ladybug und Artefaktdigests auf denselben Kandidaten binden.
4. **PKG162-T8, danach PKG162-T9 ausführen:** gestufter Rollout; funktionale Warm-Worker-Abnahme; anschließend korrelierter Observation→Reward→Policy→Rotation-Replay einschließlich Neustart-/Dedup-Nachweis. Keine DB-Resets.
5. **P1 Gate B belegen, erst danach P2 aktivieren:** familiengetrennte, nicht-vakuöse Zweitzeugen plus Patch-Control und Readbacks. Erst dann Petri-Closure und Ring-Adapter freigeben; Sheaf/LLL/LinUCB bleiben Backlog. **E2 steigt nur evidenzgebunden; Full-Loop-GO verlangt weiterhin die vollständige, autorisiert aktualisierte Endabnahmematrix.**
``````
