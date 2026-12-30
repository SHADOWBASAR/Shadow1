# SHADOW v24: revisionsgebundener Ist-Stand und nächste Abnahme

Dokumentationsabgleich: 2026-12-17. Neuester lokal gelesener Git-HEAD ist `95fb36428a517a4719eb1255582b81a797c24d55` auf Branch `feat/movy-01-06-integration`; dieser Commit enthält bereits diesen v24-Plan, den Status-Einstieg und den Primary-Readback. Die folgenden Ergänzungen sind zunächst lokales Dokumentations-WIP, kein neuer Deploy-/Push-Nachweis. **Datierter Readback: 2026-12-16 21:33 UTC:** Damaliger Desktop-HEAD `e191c2a9126b812057188f28a5bce83bae28c795`; `origin` und `gitlab` zeigten damals per `git ls-remote --heads` dieselbe Revision. Primary-Gast `/opt/shadow/current` und `/srv/shadow/staging/Shadow1` meldeten per IAP-SSH ebenfalls `e191c2a9` (Coordinator-Readback, SSH Exit 0; [Befehle/UTC/Grenzen](../../reports/2026-12-16-primary-v24-readback-2131utc.md), kein unabhängiger Remote-Run-ID). **Kein neues E2/E3 oder voller Loop:** `E2=0`, `E3=0`, `full_loop_accepted=false` bis unabhängige Wirknachweise vorliegen. Dieser Zusatz ersetzt weder [v23-Plan](shadow_v23_full_activation_and_multi_role_plan.md) noch [Master](../../00-MASTER-ARCHITECTURE-PLAN.md), [Implementation](../../../implementation_plan.md), Claims oder Gast-Receipts.

## Topologie und Schutz

Die aktive Primär-VM ist `shadow-spot-recovery`, Projekt `cs-poc-ztew0bop6s0tpsplajemt7d`, Zone `europe-west3-a` ([datierter Gastreadback](../../reports/2026-12-16-primary-v24-readback-2131utc.md)). `config/gcp-targets.json` trennt sie von historischen Migrations-/Bucketdaten. **Azure `shadow-azure-worker` ist nicht historisch/deallokiert:** `az vm show` meldete am 16.12. `VM running`; ihr SHADOW-Orchestrator/Formal-Worker waren beim gesonderten Azure-Readback inaktiv. `shadow-511912` und das alte `shadow-spot-control` sind historische Ziele. Sekundär-VM `shadow-gcp-worker` bleibt ein separat zu prüfender Gast; letzter P0-Befund Root 100 %, Kùzu-DB ~95,58 GiB, [Handoff](../../reports/2026-12-16-gcp-secondary-disk-p0-handoff.md). Jetson `or@192.168.178.36` ist ein separater Edge-Reader; Timerstatus allein ist keine Wirkung.

Antigravity-Board `75874a49` wurde am 16.12. mit 357 Records, SHA-256 `0a79e8bebe4c0247fb4ba1b77519244f7b214ec582bd964df25e013f1b5fda08` lesend gesichert (`artifacts/swarm_backups/swarm_backup_20261216_2131_readonly/board.jsonl`, lokal ignoriert). #354 Primary `@poc-v24-rollout`, #355 Azure `@azure-v24-rollout`, #356 Secondary `@gcp2-v24-rollout`, #357 SSOT `@docs-ssot-sync` bleiben getrennte Writer-Claims **ohne beobachteten Handoff/ACK**. Keine DB-/Korpus-/Evidenz-Resets, kein `swarm kill`, keine Mainnet-Transaktionen oder Gateway-/Credential-/ACL-Änderung.

```mermaid
flowchart LR
  DEV["Desktop-Readback 16.12. e191c2a9; Dokumentationsbasis 95fb3642"] --> GH["GitHub/GitLab: datierter Readback e191c2a9"]
  DEV -->|Git-Bundle, Gastreadback Exit 0| P["GCP Primary shadow-spot-recovery e191c2a9"]
  P --> CTRL["Rust Controller aktiv"]
  P --> ORCH["Movy Orchestrator aktiv"]
  ORCH --> M["Movy Worker: Momentbild laufend; Reaping offen"]
  P --> FORM["Formal Worker aktiv"]
  P --> FORK["lokale Forks :9002/:9006"]
  P --> GRAPH["Neo4j/Graph-Dateien: Reader-Receipt offen"]
  P --> EXP["Exporter :9101"]
  AZ["Azure VM running; SHADOW Movy/Formal inaktiv"]:::separate
  SEC["GCP Secondary P0 Root voll; letzter Stand datiert"]:::blocked
  J["Jetson Timer; Delivery→Rust-Wirkung offen"]:::separate
  classDef blocked stroke:#c33,stroke-width:2px
  classDef separate stroke-dasharray:5 5
```

## V23-Lücken gegen aktuellen V24-Code und Gast (kein Label-Upgrade)

| v23-Anspruch / Quelle | Heute belegt | Offener Test und nächster Writer |
|---|---|---|
| Multi-Role Movy: [v23 §1/§5 T2](shadow_v23_full_activation_and_multi_role_plan.md), `scripts/movy_dual_solver_sync_orchestrator.py` | Primary: `shadow-movy-orchestrator` PID 3084336 aktiv, ein `movy sui fuzz`-Prozess im Momentbild; Journal startet weitere Rollen, aber vollständiger 6/2/1/1-Split nicht nachgewiesen. Kein `<defunct>` im Einzelsnapshot. | Framework-Agent: Prozess-Lebenszyklus/PID-Reaping mit Red-Test und Exitcode; dann #354-Writer Backup+Canary+Zeitreihen-Readback. Kein Neustart aus Prozessmomentbild. |
| Movy-internes Graph-JSON: `external_frameworks/movy/crates/movy/src/sui/fuzz.rs:561`, Leser `rust_controller/src/storage_router.rs:1704+` und `main.rs:9052+` | `/srv/shadow/prod/movy_runs/gcp_knn_suilend/output_latest/movy_internal_graph.json`: **0 Byte**, mtime 15.12. 00:11 UTC ([SSH/stat 21:31/21:33 UTC](../../reports/2026-12-16-primary-v24-readback-2131utc.md), Exit 0). Nicht als aktueller Schreibvorgang bewiesen. | Framework-Agent: Writer-Ausgabe atomisch und nichtleer, Null-/Teilfile fail-closed; Test für Producer→Parser→Next-Decision. Produktiven 0B-Bestand nicht löschen/überschreiben. |
| `ValidationGate::evaluate_full_8_rule_phi_filter` sei 0-Caller (v23 §1 Nr.6, §5 T1) | **Veralteter Planbefund:** `rust_controller/src/main.rs:5701–5726` baut `FullGateEvaluationInput` und ruft die Funktion bei `:5726` auf (`git grep` Exit 0). | Daemon-Effekt statt bloßem Caller prüfen: realer `NormalizedExecutionResult` → Gate → Persistenz → nächste Auswahl, negative Kontrollfälle/Exitcodes. |
| QualityAtlas/EvidenceCube, PUMA, Graphnosis und 30 Defektklassen (v23 §1 Nr.6/8, §5 T1/T4) | Plantexte und Module vorhanden; heutiger konsumierender Gast-Receipt je Modul nicht geprüft. | Knowledge/Math: Source→Caller→Input→Output→Writer→Reader→t+1-Auswahl je Modul, kein positives Reward für Timeout/Mock. |
| Kùzu CPG/L2/Neo4j, Leontief/Markov/UCB (v23 §2/T3/T4) | Azure-Dateien vorhanden; IPC-CPG und Memory-CPG verschiedene Hashes/Zeiten, L2 älter. Sidecar-Zahlen sind keine DB-Zählung. Primary-Graph-DB im Journal erwähnt, aber keine generationgebundene Reader-Quittung. | Zuständiger Graph-Writer: isolierter konsistenter Kùzu-Snapshot + Neo4j-RO-Abfrage; CPG/L2/Jetson-Receipts mit SHA, Generation, Leserrevision und beobachteter UCB-Änderung. |
| Prover/Z3/cvc5, Revela/Skry/MoveScanner, PARALLAX (CAP43/v23) | Primary Formal-Worker und Fork-Prozesse aktiv; Prozess/CLI-Präsenz allein keine nicht-vakuose Bestätigung. Sui-Prover-Parser kann Boogie-Exit0 ohne positiven Vacuity-Nachweis zu `FormalVerdict::Verified` machen (`adapters/sui-prover/src/lib.rs:26–27,155–162,191–192`; `main.rs:8116–8119`). | Disjunkter Framework-Claim für Red-Test/Fix; unabhängiger Verifier prüft Anti-FP, Patched-Negative-Control und echte Exitcodes. E1≠E2≠E3. |
| v24-Kapazität und Backup (CAP44, v24-Commit `290d4f05`) | Primary `/srv/shadow` 169/196 GiB, **18 GiB frei / 91 %** um 21:33 UTC ([SSH/df-Readback](../../reports/2026-12-16-primary-v24-readback-2131utc.md)); Root 33 GiB und `/dev/shm` 21 GiB frei um 21:31 UTC. | Vor Build/Deploy: Volume-/Backup-/Restore-Gate und Kapazitätsbudget, exklusiver #354-Writer. Keine DB-/Korpuslöschung als Cleanup. |

```mermaid
flowchart LR
  SRC["Move/Bytecode + 5 Wissensklassen"] --> AST["AST/CPG + typisierte Graphkanten"]
  AST --> PRIOR["Leontief/Markov/UCB Priorisierung"]
  PRIOR --> RUN["Movy/Revela/Skry/Prover/Solver/Fork"]
  RUN --> NORM["NormalizedExecutionResult"]
  NORM --> GATE["Gate A/B/D/C + Non-Vacuity"]
  GATE -->|nur unabhängige Witnesses| E2["E2 Kandidat + patched negative control"]
  GATE -->|Fehler, stale Generation, 0B JSON| HOLD["Fail closed / Reward 0"]
  E2 --> RECEIPT["Writer+Reader-Receipt, Hash, Revision, Generation"]
  RECEIPT --> NEXT["persistierte nächste Entscheidung t+1"]
  HOLD -.-> NEXT
```

## Abhängigkeiten und Reihenfolge der nächsten Schritte (nicht in diesem Dokumentationsauftrag ausführen)

1. **Lokal und disjunkt:** Movy-Worker-Reaping und atomisches Graph-JSON mit Red-Test und Exitcode; Sui-Prover-Non-Vacuity als separater Claim. `cargo`/`pytest` auf exakter Revision, 28 Crates+`pub mod monitor;` schützen.
2. **Independent verifier:** Diff, Anti-FP und fehlende Mock-/Vacuity-/0B-Positivpfade prüfen; keine E2-Hochstufung aus CI/Boardlabels.
3. **VM-Canary nur nach #354-Handoff:** Gast-Backup (Dateien/Binary+SHA), Kapazität/Restore, gezielter Build/Deploy/Restart, Prozess-/Reader-/Exitcode-Readback. #355/#356 getrennt belassen.
4. **SSOT-Writer #357:** `coordination.json`, Kapsel und `environments.json` nur nach explizitem Handoff revisionsgebunden aktualisieren; Azure laufende VM nicht als historisch falsch markieren. Master nicht kürzen; Indizes nicht mit `build_lossless_master_router.py --help` regenerieren (dieser Aufruf schreibt Dateien).
5. **CI/Push/Bundle:** lokaler geprüfter Commit → GitHub/GitLab genaue SHA → CI/Sonar für diese SHA → VM-Bundle/Backup+Rollback+Readback. Ein grüner Clean-Index-Gate-Lauf ist keine Framework- oder E2-Abnahme.

```mermaid
flowchart LR
  FIX["Disjunkter lokaler Fix + Red/Green"] --> VERIFY["Unabhängiger Anti-FP-Review"]
  VERIFY --> COMMIT["Git commit + Remote SHA-Parität"]
  COMMIT --> CI["GitHub/GitLab/Sonar je SHA"]
  CI --> CLAIM["#354 Writer-Handoff + Backup/Restore/Kapazität"]
  CLAIM --> CANARY["VM Build/Canary gezielter Dienste"]
  CANARY --> READ["Prozesshash + Generation + Readerwirkung + Exitcode"]
  READ --> ACCEPT["E1/E2/E3 separat entscheiden"]
```

## Quellenkontinuität: vollständigen Implementation-Plan erhalten, CAP32–44 berücksichtigen

Der lokal vorhandene [Implementation-Plan](../../../implementation_plan.md) hat beim Abgleich **965.916 Byte / 5.267 Zeilen** und endet mit **Kapitel 49**. Er wird weder gekürzt noch durch diese Statusdatei ersetzt. Gelesen wurden gezielt die Kapitel-/Versionsanker, Kapitel 44–46 und 48–49 sowie die modularen CAP32–44-Einstiege. Damit sind alte Implementierungsverträge berücksichtigt; eine vollständige neue Code- oder Laufzeitabnahme aller Kapitel wird nicht behauptet. Das in Partnerboard #357 angekündigte v24-**Kapitel 50** und die **STAGE-24** sind in der geprüften Fassung noch nicht vorhanden. Das ist eine Dokumentationslücke, kein Grund, PKG-127 als abgeschlossen zu markieren.

Die vorhandenen Vorgänger bleiben Quellen: [v19 Final](shadow_execution_plan_v19_final.md), [kanonische Vereinheitlichung](shadow_canonical_unification_and_completion_plan.md), [v19 Framework-Research](shadow_full_power_verification_and_movy_research_report.md), [v20 Master](shadow_master_unification_and_execution_plan_v20.md), [v22 Abschluss](shadow_v22_final_completion_plan.md), [v22.1 Delta](shadow_v22_1_implementation_plan_delta.md), [v22.1 Readback auf fd066e1e](shadow_v22_1_walkthrough_live_verification_report.md) und [v23](shadow_v23_full_activation_and_multi_role_plan.md). Ein `v29`-Plan wurde weder in der Git-Dateiliste noch bei der gezielten Pfadsuche unter `docs/plans/` gefunden; daraus wird keine neue Version erfunden.

| Erhaltener Vertrag / geprüfter Einstieg | Zuordnung im Implementation-Plan | V24-Ist und erforderliches Soll |
|---|---|---|
| [CAP32: Graphen, Arrow, IPC, Memory](../sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md), §32.1–32.3 | Kapitel 32 | Writer→Cold-Reader→t+1 bleibt der Vertrag. Aktuelle generationgebundene Graph-Reader-Quittung offen; keine Store-Löschung oder E2 aus Dateipräsenz. |
| [CAP33: Frameworks, Crates und Parität](../sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md), §33.1–33.3 | Kapitel 33 | Framework-Stärken und 28-Crate-Schutz erhalten. Primary-Prozesse sind belegt, vollständige Rollen-/Oracle-/Proverwirkung nicht. |
| [CAP34: Leontief, Knowdit, Domänenloop](../sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md), §34.1–34.3 | Kapitel 34 | Markov/Leontief/UCB und 30 Klassen bleiben Soll; aktuelle Graph-Eingabe→Prior→Queue-Änderung mit Residuum/Receipt noch abnehmen. Historische Reduktions-/GPU-Zahlen nicht als heutige Leistung ausgeben. |
| [CAP35: Rust-/Python-Schnittstellen](../sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md), §35.1–35.3 | Kapitel 35 | Vorhandene Module und native Ausführung wiederverwenden. Caller-, Ergebnis- und Persistenzbindung je erreichbarem Einstieg prüfen; kein Ersatzmonolith. |
| [CAP36: Validation, Anti-FP, TGMS/TOKI](../sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md), §36.1–36.3 | Kapitel 36 | Non-vacuity, zwei unabhängige Familien und Patched-Control sind maßgeblich. Historischer 0-Caller-Befund des Phi-Filters ist überholt; seine heutige Daemonwirkung bleibt offen. |
| [CAP37: Clean Index, Worktrees, CI](../sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md), §37.1–37.3 | Kapitel 37 | Desktop, Gate, Gastcheckout und laufende Binary strikt trennen. Vorhandene Dirty-Änderungen erhalten; CI nur für ihre genaue SHA werten. Kein Push in diesem Auftrag. |
| [CAP38: Multinode, WAL, adaptiver Loop](../sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md), §38.1–38.4 | Kapitel 38 | Alte Step-2/2C-/WAL-Implementierungen erhalten. Die alten Knotenidentitäten sind nicht die aktuelle Primary; neue Reader-/Kapazitätsbelege vor Laufzeitänderungen nötig. |
| [CAP39: Cross-Node-Receipts](../sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md), §39.1–39.4 | Kapitel 39 | Hash, Checkpoint, Generation, Reader und Entscheidung separat belegen. Ein Jetson-Timer ist keine aktuelle Cross-Node-Wirkung. |
| [CAP40: Leontief/UCB, Parität, Live-Debug](../sections/CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md), §40.1–40.4 | Kapitel 40 | B1–B8 bleiben historische Reparaturverträge. Aktuelle Queue-Rückführung und Graphparität je Gast prüfen, nicht aus Board-DONE ableiten. |
| [CAP41: BigQuery-Ersatz, 17 Protokolle, Gate C](../sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md), §41.1–41.6 | Kapitel 41 **und 42** | DuckPGQ/Neo4j- und Offline-Vektorsaat-Verträge erhalten; heutige Parität nicht geprüft. E2_TECHNICAL ohne monetäre Hürde von E3_ECONOMIC trennen. |
| [CAP42: Dual-GCP, Online-Movy](../sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md), §42.1–42.3 | Kapitel **43** | Alte Dual-GCP-Ziele werden bereits durch Kapitel 48 abgelöst. Primary ist shadow-spot-recovery; Secondary hat den datierten P0-Root-voll-Befund, kein gesundes Offload-Receipt. |
| [CAP43: Multi-Role v23](../sections/CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md), §43.1–43.3 | Kapitel **44**, STAGE-22 | 6/2/1/1, Hydrator, Phi-Filter, PUMA/Graphnosis und alle acht ursprünglichen Lücken als Soll erhalten; aktuelle Abnahme siehe nächste Tabelle. |
| [CAP44: Backup, Index, Lifecycle](../sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md), §44.1–44.9 | Kapitel **45 und 47**, STAGE-23; spätere Deltas Kapitel 48–49 | Historische Backups/Tests wiederverwenden, nicht wiederholen. Heutige Restore-/Kapazitätsprüfung offen; Kapitel 48 ersetzt alte Hosts, Kapitel 49 hält echte Restlücken fest. |

**Explizite Abgrenzung alter Implementierungen:** [STAGE-22](../stages/STAGE-22-PKG-115-124-v23-full-activation-and-multi-role.md) enthält bereits abgeschlossene T1–T5 und Test-/Callerbelege auf `c34dd2a8`; [STAGE-23](../stages/STAGE-23-PKG-125-v23-1-full-live-backup-and-index.md) enthält Backup-/Indexbelege auf `9b4ceaec`. Kapitel 48 aktualisiert die Topologie auf `45198926`; Kapitel 49 dokumentiert Wave 1 auf `f1ccc6cb` und offene externe Bindungen. Diese Implementierungen nicht neu bauen, nur weil der ältere v23-Problemtext noch „0 Caller“ sagt. Die dort als „E2“ bezeichneten drei Getter/Konstruktor-Simulationen ohne Objektmutation sind **keine heutigen E2-Sicherheitsfunde**; `E2=0`, `E3=0`, `full_loop_accepted=false` bleibt bestehen.

## Jede der acht ursprünglichen v23-Lücken: Ist, Soll, Abnahme

| Nr. aus v23 §1 | Ist aus vorhandener Implementierung / datiertem Readback | Soll und noch fehlender Abnahmetest |
|---|---|---|
| **1 Offline-Hydrator / Multi-Role statt nur Fuzz** | STAGE-22 T2 dokumentiert implementierte Rollen; Primary-Momentbild vom 16.12. zeigt einen laufenden Fuzzer, keinen vollständigen 6/2/1/1-Split. Reaping über Zeit offen. | Frische snapshotgebundene Offline-Eingaben, alle Rollen mit echten Outputs, Exitcodes und kontrolliertem Reaping; kein erneuter Rollen-Neubau ohne Quellvergleich. |
| **2 127 monetäre E2-Schranken** | STAGE-22 T1 meldet Bereinigung und Tests; CAP41/Kapitel 42 trennen technische E2- von ökonomischer E3-Abnahme. Dies wurde in diesem Dokumentationsauftrag nicht neu getestet. | Niedrig-/nichtmonetären Defekt bei zwei Familien + Non-vacuity + Patched-Control zulassen, reine Getter und fehlerhafte Runs ablehnen; aktuelle Regression/Daemon-Receipt erforderlich. |
| **3 Node-2-Queue und Formal/Static-Offload** | Vorhandene T2-/Kapitel-48-Offload-Implementierung nicht neu erfinden. Aktuelle Secondary hat den datierten `Errno 28`-P0; Primary Formal-Prozess allein attestiert keine übertragene Jobbearbeitung. | Identische Job-ID/Revision/Generation von Quelle bis Solver-Receipt und Rückkanal; vor Offload Kapazitäts-/Writer-Handoff an #356. |
| **4 Kùzu-L2-Aliasing / Clobbering** | STAGE-22 T3 dokumentiert `.tmp`/`os.replace` und Regressionstests. Neuere unterschiedliche Arrow-Hashes/Zeiten sind keine aktuelle Bestätigung des richtigen Writerstands. | Kein Schema-/Generation-Downgrade, Alias-/Hint-Erhalt über mehrere Exporte, Reader-Quittung auf genau diesem Hash; Canonical-Store/WAL erhalten. |
| **5 CPG-Abdeckung 17 Protokolle / 33 Targets** | T3 dokumentiert Population; spätere Board-Zahlen sind datierte Producerangaben, keine aktuelle unabhängige DB-Zählung auf Primary. | Protokoll-/Target-Inventar gegen Quellenrevision und echte AST/CFG/CPG-Counts prüfen; Hash/Generation zum konsumierenden Controller binden. |
| **6 Phi-Filter, PUMA/Graphnosis, Atlas und DOF** | STAGE-22 T1/T3/T4 und heutiger Phi-Caller widersprechen pauschalem „0 Aufrufer“. Aktuelle consuming Reader-/t+1-Wirkung der übrigen Module nicht nachgewiesen. | Regelartefakt/objects_snapshot→echter Input→Filter/Atlas→Persistenz→nächste Mission, einschließlich negativer/stale/tautologischer Kontrollen. |
| **7 Dokumentations-/Memory-Drift** | v24-Plan/Status-Einstieg bereits in `95fb3642`; Kapsel, coordination und environments weiter veraltet. Kapitel 50/STAGE-24 aus Board #357 noch nicht vorhanden. | Drei JSONs revisions- und quellengebunden aktualisieren, Historie erhalten, aktueller lokaler HEAD ≠ datierter Gastcheckout. Vor gemeinsamen Edits #357-Handoff bestätigen; JSON-/Link-/Mermaid-Prüfung. |
| **8 30 Defektklassen, 8 Wissensquellen, Upgrade-Bugs** | Mapping ist bereits in T4/Kapitel 46/49 dokumentiert, W2_VERSION_SKEW in Wave 1 implementiert. Kein aktueller vollständiger konsumierender Gastnachweis für alle Klassen. | Quellen→Klasse/Upgrade→Framework-Paar→Nicht-vakuoser Witness→Reader→Queue-Effekt je abgedecktem Fall; unbelegte Klassen bleiben offen. |

## Begrenzter Owner-Auftrag 1 und 2: aktueller Arbeitsstand und Zeitplan

- **Aufgabe 2:** Bestehenden v24-Plan aus `95fb3642` weiterverwendet; diese lokale Ergänzung bindet CAP32–44, Vorgängerpläne, alle acht v23-Lücken und die drei vorhandenen Mermaid-`flowchart LR`-Diagramme zusammen. Keine Runtime-Reparatur, kein zusätzlicher Gesamtplan.
- **Aufgabe 1 noch offen:** Kapsel, `docs/coordination.json` und `config/environments.json` sind im gelesenen Stand unverändert und weiter veraltet. Board `75874a49` **#357** weist genau diese gemeinsamen JSONs exklusiv `docs-ssot-sync` zu. Es liegt kein bestätigter Handoff/ACK und kein in dieser Sitzung verfügbares offizielles Partnerboard-Lesewerkzeug vor. Keine parallele Überschreibung und keine erfundene Zustellung.
- **Minimaler Wiederaufnahmepunkt:** Owner bestätigt die Übergabe der drei JSONs von #357 an `shadow-coordinator` oder der bisherige Writer liefert einen expliziten Handoff. Danach gezielten Git-Diff neu lesen, Anspruch dokumentieren, aktuelle Felder mit getrennten Historien-/Readbackfeldern aktualisieren und JSONs prüfen. Azure `40.90.237.97`/`shadow-511912` historisch erhalten; Azure `20.55.83.42` nicht als abgeschaltete VM behaupten, sondern separates SHADOW-Ziel mit zuletzt inaktiven Movy/Formal-Diensten kennzeichnen.
- **Zeitplan ohne erfundene Laufzeiten:** P0 = Dokumentationsabgleich jetzt; P1 = drei JSONs unmittelbar nach Writer-Handoff; P2 = lokale JSON-/Quellen-/Mermaid-Abnahme. Die weiter oben gezeichnete Laufzeit-/CI-/Canary-Kette ist ein späterer, separat freizugebender Ablauf, kein hier gestarteter Job. Keine Kalendertermine oder Hintergrundüberwachung zugesagt.
- **Grenze:** Keine Änderungen am vollständigen Implementation-/Master-Plan, an CAP32–44, Partnerboard, DBs, Framework-WIP oder Umgebungsdiensten; **kein Push und kein Deployment**.
