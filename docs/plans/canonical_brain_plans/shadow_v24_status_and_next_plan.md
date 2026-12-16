# SHADOW v24: revisionsgebundener Ist-Stand und nächste Abnahme

Stand: 2026-12-16 21:33 UTC. Desktop-Branch `feat/movy-01-06-integration`, HEAD `e191c2a9126b812057188f28a5bce83bae28c795`; `origin` und `gitlab` zeigten per `git ls-remote --heads` dieselbe Revision. Primary-Gast `/opt/shadow/current` und `/srv/shadow/staging/Shadow1` meldeten per IAP-SSH ebenfalls `e191c2a9` (Coordinator-Readback, SSH Exit 0; [Befehle/UTC/Grenzen](../../reports/2026-12-16-primary-v24-readback-2131utc.md), kein unabhängiger Remote-Run-ID). **Kein neues E2/E3 oder voller Loop:** `E2=0`, `E3=0`, `full_loop_accepted=false` bis unabhängige Wirknachweise vorliegen. Dieser Zusatz ersetzt weder [v23-Plan](shadow_v23_full_activation_and_multi_role_plan.md) noch [Master](../../00-MASTER-ARCHITECTURE-PLAN.md), [Implementation](../../../implementation_plan.md), Claims oder Gast-Receipts.

## Topologie und Schutz

Die aktive Primär-VM ist `shadow-spot-recovery`, Projekt `cs-poc-ztew0bop6s0tpsplajemt7d`, Zone `europe-west3-a` ([datierter Gastreadback](../../reports/2026-12-16-primary-v24-readback-2131utc.md)). `config/gcp-targets.json` trennt sie von historischen Migrations-/Bucketdaten. **Azure `shadow-azure-worker` ist nicht historisch/deallokiert:** `az vm show` meldete am 16.12. `VM running`; ihr SHADOW-Orchestrator/Formal-Worker waren beim gesonderten Azure-Readback inaktiv. `shadow-511912` und das alte `shadow-spot-control` sind historische Ziele. Sekundär-VM `shadow-gcp-worker` bleibt ein separat zu prüfender Gast; letzter P0-Befund Root 100 %, Kùzu-DB ~95,58 GiB, [Handoff](../../reports/2026-12-16-gcp-secondary-disk-p0-handoff.md). Jetson `or@192.168.178.36` ist ein separater Edge-Reader; Timerstatus allein ist keine Wirkung.

Antigravity-Board `75874a49` wurde am 16.12. mit 357 Records, SHA-256 `0a79e8bebe4c0247fb4ba1b77519244f7b214ec582bd964df25e013f1b5fda08` lesend gesichert (`artifacts/swarm_backups/swarm_backup_20261216_2131_readonly/board.jsonl`, lokal ignoriert). #354 Primary `@poc-v24-rollout`, #355 Azure `@azure-v24-rollout`, #356 Secondary `@gcp2-v24-rollout`, #357 SSOT `@docs-ssot-sync` bleiben getrennte Writer-Claims **ohne beobachteten Handoff/ACK**. Keine DB-/Korpus-/Evidenz-Resets, kein `swarm kill`, keine Mainnet-Transaktionen oder Gateway-/Credential-/ACL-Änderung.

```mermaid
flowchart LR
  DEV["Desktop e191c2a9"] --> GH["GitHub/GitLab e191c2a9"]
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

## Reihenfolge der nächsten ausführbaren Schritte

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
