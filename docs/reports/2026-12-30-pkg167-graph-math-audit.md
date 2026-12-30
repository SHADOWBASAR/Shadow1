# PKG167 — Graph- & Math-Voll-Audit (2026-12-30)

**Task:** PKG167-FULL-AUDIT · **Agent:** shadow-knowledge-engineer · **Report:** docs/reports/2026-12-30-pkg167-graph-math-audit.{json,md}
**Worktree:** C:/Users/User/Desktop/Shadow1-openclaw-wt · Branch feat/openclaw-sync · HEAD 0625aec32b465c66bcbb9df7723f041051e42a2e · ~295 dirty Files (fremde laufende Writer, unangetastet)
**Scope:** LadybugDB v0.24 · Neo4j L3 · Sophia III · Cognee ECL · HelixDB HDC · PUMA MeTTa · Graphnosis · SQLite-Arrow-Bus · 5 Knowledge-Stores + 373.740-Korpus · 9 Solver · Leontief/UCB1 · LinUCB · MAP-Elites · Petri

## 1. Methode & Schutz

- Strikt read-only: Code/Refs nur lesend (git log/status, Datei-Lektüre), SQLite ausschließlich über URI mode=ro, LadybugDB über LadybugGraphEngine(read_only=True, ensure_schema=False) im dedizierten Subprozess auf VM2. Kein DB-/Graph-Schreibzugriff, keine Lock-Kollision beobachtet.
- SSH-Readbacks (BatchMode, read-only): VM1 azureuser@20.7.147.218, VM2 azureuser@20.84.49.17, LAN ff@192.168.178.61 (nur docker ps/inspect/curl).
- Geschrieben wurden ausschließlich diese zwei Report-Dateien. Kein Commit/Push/Deploy, keine Service-/Credential-/ACL-Änderung, keine Mainnet-TX, 0 DB-Resets, F-27/F-28 unverändert.
- Credential-Politik: Neo4j-Auth des LAN-Stacks bewusst NICHT ausgelesen (Inhaltsprüfung stattdessen über Stack-Naming/Health).

## 2. Evidenzlevel

- **E1 (gesehen):** systemd-Units + Prozesstabellen + Journal (Zeitstempel), Status-JSONs der Daemonen (12:05–12:14 UTC), Jetson-Delivery-Receipt, read-only-Zählungen dieses Audits.
- **E2 = 0, E3 = 0, full_loop_accepted = false.** Hart belegter E2-Blocker: parallax_9006_patch_attestation (11:32:45Z) — e2_gate_eligible=false, UNPROVEN_VERSION_MISMATCH, UPGRADE_FAMILY_NOT_DIVERGENT, Checkpoint-Delta 2 (341905794 vs 341905796), Digests null, distinct_patched_state=false, Ausführungscope nur local_grpc_get_object.

## 3. Laufzeit-Snapshot (12:05–12:14 UTC)

**VM1 (20.7.147.218, Primary):** 15 Units aktiv — Movy op01–op10 (12 Units inkl. 4 Fuzz-Worker), rust-controller (Release-Binary pkg163-release-2b736b31, --disable-neo4j --disable-bq, SHADOW_DATA_DIR=/srv/shadow/prod/data, SHADOW_IPC_DIR=/srv/shadow/prod/ipc), PARALLAX sui-fork :9002 (CP 341905794 gepinnt), Movy-Fuzz aktiv (97,9 % CPU), Prometheus :9101. /srv/shadow/prod/data/memory enthält NUR Leontief-Priors + movy_analysis + jetson_latest — Sophia/Cognee/Helix/Ladybug/Graphnosis fehlen dort (liegen nur als Repo-Snapshots unter /srv/shadow/prod/repo/data/memory; dort zeigt die Sophia-DB read-only NUR calibration_pairs=16). /dev/shm: grounded_smt_queue 0 Dateien, tree_traces 32, KEINE movy_control-Dateien. Jetson-Lieferung 12:14: canonical Priors 1.387.586 B, Receipt all_8_operators_executed=true, all_guards_passed=true, 196 Zeilen. VM1-IPC-Bus: ipc_framework_observations=0, ipc_movy_control=0, bq_delta_outbox=0, reader_receipts fehlt (WAL 197 KB, Schema ohne patched_control_passed/witness_family).

**VM2 (20.84.49.17, Graph-Host):** 8 laufende Units (SMT-Racer cvc5 1.4.2/Z3 4.13.4/bitwuzla 0.11.1 mit Peer-Pull von VM1; leontief-ucb-loop ~90 s; multi-graph-feedback-daemon 120 s — Unit-Fehler 11:09 '$RUNS nicht absolut' behoben 11:10; PARALLAX 9002/9005/9006; static-decompile-loop; Prometheus) + 3 Timer (OTLP 60 s ok; sui-prover 20 min, letzter Run rc=2; knowdit 30 min). Laufzeit-Code: /srv/shadow/staging/pkg163-final-r2-20261230/real-worktree + /srv/shadow/venvs/shadow. Live-Stores: ladybug_cpg_v27.lbug 676 MB (WAL aktiv, committed_generation=4), Helix-SQLite, Graphnosis .gai, move_rules.metta (101 Zeilen) + puma_rules.arrow, Dual-Graph-State + Projection-Stream, PGQ DuckDB/SQLite, Leontief-Priors. IPC-Dir: Bus NUR ipc_stream_telemetry=3, movy_control*.json (03:40 stale), unified_math_prob_inputs.json, map_elites_archive.json, static_kuzu_facts.jsonl (63), Arrow-Streams, peer/ladybug_delta…jsonl, patched_controls/calibration_checked_shlw.

**LAN-Spiegel (192.168.178.61):** Ports 17687/18011 von außen False; SSH ok. Docker läuft: global-openclaw-memory-project-graph-1 (Neo4j, healthy, Auth aktiv), local-api :18011, cognee-1 + cognee-graph-1 — **OpenClaw-Memory-Stack, nicht der SHADOW-L3-Dual-Graph** (Cognee-Health: 1.6.13-local, session_summary/context_usage). MCP neo4j-openclaw-ro lokal refused.

## 4. Komponenten-Matrix (vorhanden / verdrahtet / ausgeführt / reader-belegt / unabhängig validiert)

| Komponente | vorh. | verdr. | ausgef. | reader | valid. | Kernbefund |
|---|---|---|---|---|---|---|
| LadybugDB v0.24 | ja | teilweise | ja | teilweise | teilweise | 1,61 Mio. AST-Knoten/-Kanten live; alle 8 Datalog-Kanten 0; Rust-Reader auf VM1 ohne Datei |
| Neo4j L3 | teils | nein | embedded ja / Neo4j nein | teils | nein | Dual-Graph embedded (188/24/118, Anker 174/99); keine Live-Instanz; LAN=Docker OpenClaw-Stack |
| Sophia III | ja | Code ja / Runtime nein | historisch ja | teils | teils | lokal 5.418 Episoden/3.185 Findings; auf VMs kein aktiver Store am Reader-Pfad (VM1 nur calibration_pairs=16) |
| Cognee ECL | ja | Code ja / Runtime stale | historisch ja | teils | teils | Penalties sauber [-0.40,-0.15] (Snapshot 22.12.); kein frischer Zyklus; LAN-18011 ist OpenClaw-API |
| HelixDB HDC | ja | VM2 ja / VM1 nein | ja | teils | teils | EMBEDDED_BINARY_HV64_SYNCED, 313/217, 119,6 ms; SQLite nur helix_edges-Tabelle |
| PUMA MeTTa | ja | VM2 ja / VM1 unsicher | ja | teils | teils | 101 Zeilen live, 64 Regeln geladen, hot_potato VALID; Skill-Soll '74' veraltet |
| Graphnosis | ja | VM2 ja / VM1 nein | ja | teils | teils | 212/118/17 live (12:11); VM1-Reader-Pfade leer |
| SQLite-Arrow-Bus | ja | umgebaut/inkonsistent | Arrow ja / SQLite-Vertrag nein | nein | teils | Vertragstabellen fehlen/divergieren (VM2 ohne, VM1 0-Zeilen + altes Schema); Arrow-Streams echt (122,65 MB/s) |
| 5 Stores + Korpus | ja | teilweise | teilweise | teils | teils | Korpus lokal exakt 373.740; auf VM2-Runtime CORPUS_MISSING → economic flows 0 |
| 9 Solver (+stoch.) | ja | ja | ja | ja | teils | unified_math SUCCESS mit echten Werten; Jetson 8/8 Guards; Math-Feedback real in PGQ-SQLite; teils Platzhalter-Inputs |
| Leontief/UCB1 | ja | ja, aber blockiert | Loop ja / Writer nein | nein | nein | ucb1_writer SKIPPED_LIVE_INPUTS_MISSING (0/0); Generations-Mismatch base↔jetson |
| LinUCB | ja | ja | nur lokal/historisch | teils | teils | Contract-Fixes #29/#40 mit Tests; keine UCB1-Telemetrie auf VMs |
| MAP-Elites 4D/10D | ja | ja | ja | teils | nein | Archiv live (12:07), 4D-Zellen Eval-Counts 4–24; Basis schmal |
| Petri-Closure | ja | wartend | nein | nein | nein | MISSING_INPUT, enqueued 0, productive_activation false |

## 5. Gemessene Tabellen-/Kanten-Zählungen (read-only)

**LadybugDB VM2 (12:2x UTC):** AstNode 1.611.733 · AST_CHILD 1.610.966 · L2WTargetNode 79.460 · CpgNode 33.280 · CfgBlock 4.374 · MovyFunctionNode 220 · SophiaEpisode 5.425 · CogneeFeedbackNode 21 · ProgramNode 13 · DualGraphNode 11 · EconomicNode 5 · StateObjectNode 5 · DefectClass30 30 · MigrationReceiptNode 3 · VerifiedBounty 2 · TaintFlow 1 · **SecurityProperty 0 · ExecutionRunNode 0**. Kanten: **CFG_NEXT 383 · DATA_DEP 361** (≈9 % der CfgBlocks) · UPGRADED_FROM 3 · TAINT_SOURCE_OF/TAINT_SINKS_INTO/TAINT_REACHES je 1 · **WRITES_SHARED/TAKES_CAP/CHECKS_SENDER/WRAPS_OBJECT/READS_FEED/GUARDS/PINNED_TO/PRODUCER_TO_PROPAGATOR/PROPAGATOR_TO_MONETIZER/CALLS_CPG/CPG_CALLS/CPG_ACQUIRES/TESTS_PROPERTY alle 0**.

**Weitere:** Helix-SQLite helix_edges 217 (einzige Tabelle) · PGQ-SQLite pgq_edges 118 (feedback_rows 12) · DuckDB read-only pgq_sink_distances 212 · Sophia lokal: sophia_episodes 5.418, verified_findings_v4 3.185, domain_patterns 101, calibration_pairs 16, multi_defect_combinations 489, propertyspec 20, cognee_fp_penalties 25, cognee_telemetry_events 5.887, bandit_state 1/history 4, sophia_episode_provenance 0 · Graphnosis VM2 212/118/17 (lokal 160/92/16) · Dual-Graph 188 Protokoll-/24 Exec-Knoten, 118+118 Kanten · Bus: VM1 obs/ctrl 0/0, VM2 nur Telemetrie 3 · kuzu_l2_w1_w10.arrow 164 Zeilen/9 Spalten · Korpus 373.740 exakt · Codewissen 12.436/1.206 · Katalog 94 Patterns/12 Protokolle/4 Oracles · Missions_4d 796, Combos 489, PropSpec 20, CALIB 16.

**Quellbindung:** AST-Masse aus heutigem pkg164-Fill (move-scanner/export-repo-info); Leontief-Priors 196 quellgebunden an CP 341905794 (SHA + Generation); W2_VERSION_SKEW-Report aktuell count=0; Verified-Bounty/Taint/security-Ebenen weitgehend ohne Quell-Feed; ökonomische Flusskanten wegen fehlendem Korpus auf 0.

## 6. Solver-Input-Audit (echt gemessen vs. deklariert)

**Gemessen:** direct_weights (Witness-Count-Boost 0,893/0,775/1,0/0,843/0,788), OU time_lag 76.915,8 s (real), Hawkes/Poisson μ=0,2735 aus Event-Zeitpunkten — **nur 2 Events**, HDC calibration_scores 7, Fail-Closed-Gate (<2 Witness-Familien → ValueError), Priors-SHA/Checkpoint-Bindung.
**Deklariert (nicht Messung, aber sauber im provenance-Block getrennt):** α=0,85; 5×5-Struktur + Gewichte 0,18/0,16/0,15/0,12/0,10/0,14/0,11 (hardcodiert CANONICAL_ROWS/COLS/VALS) über die realen Protokolle Cetus, Scallop, Suilend, NAVI_Prime, DeepBook_v3; Bellman 2-State; Markov 3×3; **Copula fpr=0,0/sens=0,5; Eckhardt-Lee recalls 0,5/0,5 (ρ=1,0); Kelly p=0,5/b=2,0**; cost_vector fix.
**Laufend mit echten Werten (12:12):** Leontief primal/adjoint (6,154/6,944, Spektralradius 0,175), Woodbury (denom 0,99899), Supra-DIIM (ρ 0,5017), Eisenberg-Noe (ρ 0,1752), 1-Hodge ok, SPA 16 Top-Pfade, Bilevel-LP; Jetson 8/8 Operatoren mit Guards (196 Zeilen, 12:14). **Einziger realer Wirkung-Pfad:** Math-Feedback in PGQ-SQLite (12 Zeilen, 16 SPA-Pfade, 5 adjoint Sensitivitäten, math_feedback_id SHA).

## 7. Rewards → Assignments → Effect (Kernfrage)

- **Rewards:** VM1-Bus-Observations 0, ucb1_telemetry_lines 0, solver_witnesses 0 (SMT-Queue VM1 leer, Triple-Racer ohne Input), verified_findings_lines 2, movy_static_findings 0, live_crashes_stream 1 alter Eintrag (CP 339738000, ~14.12.). Anti-Fabrication intakt (reward_policy=zero, Producer fail-closed).
- **Assignments:** ipc_movy_control 0 Zeilen; movy_control*.json zuletzt 03:40 (prod) bzw. 29.12. 18:22 (/dev/shm), **auf VM1-/dev/shm gar nicht vorhanden** → Movy-Fuzz-Hook (sui_fuzz.rs, 3-Stufen-Fallback) findet am Hot-Path nichts. Ziele sind synthetische Canary-Pakete (0xdeadbeef0001/0002), kuzu_boost 0, kuzu_hints [], neo4j_ucb1 0,0. Writer-Status: **SKIPPED_LIVE_INPUTS_MISSING** (assignment_count 0, receipt_count 0, write_seq 13).
- **Effect:** reader_receipts existieren nirgends; E2-Gate der Patched-Control-Attestation false (UNPROVEN_VERSION_MISMATCH). Zusätzlich blockiert: leontief_recompute JETSON_GENERATION_WINDOW_HELD (base gen-…-c8780fa vs jetson gen-…-4ad89b16, divergent_base), leontief_arrow_blend GENERATION_MISMATCH_SKIPPED, delivery_receipt_verified=false.
- **Urteil:** Die Kette ist aktuell **nicht geschlossen** (E2/E3=0 ist die ehrliche Lage); einzig realer, belegbarer Effekt ist das Math-Feedback in die PGQ-SQLite sowie die Arrow-Stream-Veröffentlichung mit gemessenem Throughput.

## 8. Fehlende Funktionen (F01–F15)

F01 Datalog-CPG-Kanten-Feeds (8/8 = 0) · F02 CFG_NEXT/DATA_DEP nur ~9 % Deckung · F03 373k-Korpus auf VM2-Runtime MISSING → economic flows 0 · F04 SecurityProperty/ExecutionRunNode/TaintFlow/VerifiedBounty ohne Quell-Feed · F05 Bus-Vertragstabellen fehlen/divergieren (Schema ohne patched_control_passed/witness_family; journal_mode=missing) · F06 UCB1-Writer ohne Live-Inputs + Generations-Reconciliation base↔jetson offen · F07 movy_control erreicht VM1-Hot-Path nicht (stale, Canary-Ziele) · F08 SMT-Witness-Pipeline leer (0 Zeugen) · F09 Neo4j L3 ohne Live-Instanz (Skill veraltet) · F10 Copula/Eckhardt-Lee/Kelly ohne Detektor-Statistik, Hawkes 2 Events · F11 Store-Spiegelung VM2→VM1 für die 6 Graph-Speicher fehlt · F12 Petri ohne Input · F13 kb3_laufzeitwissen_live.jsonl 693 B · F14 prod-repo/shadow-env (T6) + Cloud-Reindex offen · F15 Helix-Speicherlayout (nur edges-Tabelle).

## 9. Maßnahmen für fundorientierte Steuerung

| Prio | Bereich | Aktionen (Kern) | Akzeptanz | KPI |
|---|---|---|---|---|
| P0 | Steuerungskette | Bus auf Skill-Vertrag vereinheitlichen (patched_control_passed, witness_family, reader_receipts, beide Knoten, Schema-Drift-Test); Live-Inputs für ucb1_writer; Jetson↔Base-Generations-Reconciliation (ein kanonischer snapshot_sha256 pro CP); movy_control-Publish an VM1-/dev/shm + Readback-Receipt | 1 Zyklus mit assignment_count>0, receipt_count>0, verified=1, sequences_differ=true | assignments/Tag, verified receipts/Tag, writer_skip_rate=0 |
| P1 | Graph-Substanz | Skry/Revela/move-scanner-Feeds über LadybugGraphEngine mit MigrationReceiptNode-Quittungen; Korpus auf VM2-Restore + economic flows materialisieren; SecurityProperty/ExecutionRun/Bounty-Feeds | TAKES_CAP>0, WRITES_SHARED>0, UPGRADED_FROM>10, CFG_NEXT≥90 %, economic nodes>0 | quellgebundene Kantentypen (aktuell 4/20), Deckungsgrade |
| P2 | Solver-Realismus | Gemessene Detektor-Statistik (fpr/sens) für Copula/Eckhardt-Lee; ≥100 Events für Hawkes/Poisson aus Crash-/Defect-Strömen; unabhängige Solver-Gegenprobe (SciPy/Referenz, FP64-Residual-Audit) in CI | provenance.measured für copula/eckhardt_lee/kelly/hawkes nicht leer; Residual-Report grün | Anteil Solver mit ≥1 gemessenem Input; Residual<1e-12 |
| P3 | Knoten-Architektur & Neo4j | Store-Spiegel VM2→VM1 (oder Controller-Reader auf VM2-IPC; peer/ladybug_delta ausbauen); Neo4j-Entscheidung: echte SHADOW-Instanz ODER Doku auf embedded Dual-Graph umstellen; LAN-Mirror-Kennzeichnung korrigieren | VM1-Hot-Path findet lbug_l2_w1_w10.arrow; neo4j-Sektion im Status oder embedded deklariert | Reader-Hit-Rate, kuzu_hints_count>0 |
| P4 | Ops/QA/E2 | E2-Patched-Control (9006 auf divergente Upgrade-Family, Digest-Vergleich, e2_gate_eligible=true); T6 prod-repo/env + Cloud-Reindex; Komponenten-Dashboard mit 5 Audit-Flags + Alarme; kb3-laufzeitwissen-Befüllung | e2_gate_eligible=true; Dashboard live je Komponente | E2-Zähler>0 erst dann; Flag-Deckung 14/14 |

**Fonds-Reihenfolgeempfehlung:** P0 vor P1 vor P2 — ohne geschlossene Steuerungskette (P0) erzeugen P1/P2 Substanz ohne nachweisbare Wirkung; P3 parallel (Risikosenkung), P4 als Dauer-QA.

## 10. Offene Blocker (in diesem Lauf nicht auflösbar)

1. LAN-Neo4j-Inhalte nicht prüfbar (Auth; bewusst kein Credential-Zugriff) — Klassifizierung über Stack-Naming/Health hergeleitet.
2. Cloud-Spiegel (AI Search 1.098 Docs, Cosmos 5 Container, Foundry IQ, Kusto, Elastic) ohne read-only-Zugriffspfad hier; Reindex laut pkg165-T8 deferred.
3. MCP coderabbit/grafana-cloud/klaviyo OAuth-blockiert; neo4j-openclaw-ro refused.
4. Tests inventarisiert (289 Py-/69 Rust-Testdateien, u.a. test_ladybug_ast_cfg_cpg_ingest, test_full_graph_leontief_feedback, test_neo4j_cognee_puma_graphnosis, pkg145_ladybug_cpg_roundtrip.rs, pkg163_main_helix_closure.rs, graphnosis_status_invalidation_regressions.rs), aber **nicht ausgeführt** (Audit-Budget, Schreibvermeidung) — Testbelege stammen aus Reports (z.B. pkg165-t5-math.json, #29/#32/#40 CLOSED) als E1-Reader-Zeugen.

## 11. Quellen (Auswahl)

Worktree-Code: edge_memory/ladybug_graph_engine.py (1383–1450 read_only-Ctor, openCypher-MERGE, Writer-Lease 430–467, STALE 2481–2539) · scripts/leontief_ucb_loop.py (Docstring: 'No synthetic rewards') · scripts/ops/shadow_multi_graph_feedback_daemon.py (resolve_ladybug_first_sources, materialize_ladybug_economic_defect_flows 2441–2448) · research/quality_atlas/unified_math_measured_inputs.py (SCHEMA pkg165-…, CANONICAL_*) · src/sui_audit_workflow/unified_math_prob_core.py · nonlinear_graph_engine.py · map_elites_archive.py · scheduler.py (CANONICAL_UCB_GAMMA 0,95) · petri_closure_engine.py · rust_controller/src: main.rs 13686/13689/8741, dual_graph.rs 220–226, invariant_synthesizer.rs 738–746/2679, vm_execution_bridge.rs 1134–1136, storage_router/mod.rs 356 (SHADOW_MEMORY_ROOT) · external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs 386–413.
VM-Artefakte: /srv/shadow/prod/ipc/multi_graph_feedback_status.json (12:12:39), unified_math_prob_inputs.json, map_elites_archive.json, parallax_9006_patch_attestation.json, cross_framework_bridge_status.json, jetson_delivery_receipt.json, ladybug_cpg_v27.write.generation, /dev/shm/shadow_ipc/*.
Doku/Skills: shadow-ladybug-cognitive-graphs-master SKILL.md (Sektion 2/3/4/5), shadow-frameworks-grpc-bus-master references/bus-and-grpc-contracts.md, docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json (pkg162/pkg165), docs/coordination.json, docs/reports/2026-12-30-pkg165-t5-math.json.

---
**Fazit:** Vorhanden ist breit und solide verdrahtet im Code; ausgeführt werden Graph-Fill (1,6 Mio. AST), Daemon-Loops, Solver-Suite (mit teils deklarierten Inputs) und Jetson-8/8 — aber die steuerungsrelevante Substanz (Datalog-Kanten, ökonomische Kanten, Rewards, Receipts, SMT-Zeugen) ist 0 bzw. blockiert, und Publisher (VM2) und Rust-Reader (VM1) sind ohne Store-Spiegelung getrennt. E2/E3 bleiben 0; die ehrliche Null-Semantik (missing≠measured_zero, reward_policy=zero, fail-closed-Producer) funktioniert und ist das Fundament, auf dem P0–P2 die fundorientierte Steuerung schließen können.
