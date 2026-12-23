# PKG-146 — Azure-Laufzeit, Wissensspeicher und TODO-Karte

**Stand:** 2026-12-23T14:03:01.197Z
**Status:** BLOCKED_PRIMARY_SSH_VM2_VERIFIED — VM2 produktiv, Primary-Cutover blockiert
**Source-HEAD:** 46516c41cee976540ef05b02de40d55647d071d9
**Branch:** feat/movy-01-06-integration

Diese Karte ist die aktuelle, revisionsgebundene Arbeits- und Wiederaufnahmequelle. Sie ersetzt keine historischen Berichte und stuft keine Evidenz hoch. **E2=0, E3=0, full_loop_accepted=false.**

## 1. Aktive Topologie

| Knoten | Adresse | Rolle | aktueller Nachweis |
|---|---|---|---|
| shadow-azure-primary | 20.91.202.61, swedencentral | Primary/Movy | Staging verify-sync=55/55, Funktionsmap 7/7; GCC-13b-Build und Cutover noch offen |
| shadow-vm2-replacement | 20.83.33.78, centralus | Heavy Verification/Graph | Source-/Framework-Build und Dienste laut letztem Readback; vollständige Wirkkette offen |

Die frühere gcp-spot-recovery (48.217.232.252) sowie 20.55.83.42, 40.90.237.97 und sämtliche GCP-Laufzeit sind historisch. Es gibt keine aktive GCP-Laufzeit.

## 2. Datenfluss und Abnahmegrenze

~~~mermaid
flowchart LR
  M[Movy v0.0.4 / TreeTracer] --> IPC[Arrow IPC / persistente SSD-IPC]
  R[Revela / Skry / MoveScanner / Prover] --> IPC
  IPC --> LB[Ladybug CPG/L2]
  IPC --> G[Graphnosis / Helix / Neo4j / weitere Projektionen]
  LB --> LU[Leontief / UCB / Feedback]
  G --> LU
  LU --> RC[rust_controller]
  LU --> PY[Python sui_audit_workflow / Services]
  RC --> OUT[Readback / naechste Pruefauftraege]
  PY --> OUT
  LB -. Writer-Reader-Effect auf beiden VMs noch nicht vollstaendig abgenommen .-> OUT
  G -. Installation oder Prozessname ist kein Wirkungsnachweis .-> OUT
~~~

Ladybug ist der produktive Standard-Writer für Movy/Skry/Revela. Kùzu bleibt historisch/read-only und wird nicht gelöscht. Die Karte behauptet keine direkten DB-Knotenzahlen aus Arrow-, Sidecar- oder Prozesswerten.

## 3. Bereits belegte Laufzeitpunkte

- **VM2-Graph-Loop-Telemetrie:** kuzu_l2_rows=54964, graphnosis_nodes=450, helixdb_nodes=551, skry_edges_count=92, static_facts_count=109, puma_rules=64, arrow_blend=VERIFIED_ARROW_IPC_V2, duckpgq_status=SQLITE_FEEDBACK_WRITTEN_DUCKPGQ_READONLY. Dies sind Telemetrie-/Sidecar-Werte, keine pauschal direkt gezählten DB-Bestände.
- **Native TreeTracer-Canary:** math::max(1u64,2u64) -> 2u64 erfolgreich. Das ist nur eine Canary, kein Protokoll- oder Bug-Bounty-Nachweis.
- **Protokoll-Replay offen:** seed_1.bin → VMVerificationOrDeserializationError; seed_2.bin → FunctionNotFound; konfigurierte Trace-Transaktion nicht gefunden.
- **Primary:** Backup /srv/shadow/staging/backups/pkg146_20261223T111828; Cutover wurde noch nicht ausgeführt.

## 4. Wissensspeicher — getrennte Abnahme

| Speicher | aktueller Arbeitsstand | noch erforderlich |
|---|---|---|
| Ladybug | Source-Integration und Standard-Writer vorhanden | realer Writer→Reader→Effect auf beiden VMs |
| Helix | Telemetrie vorhanden | unabhängiger Reader-/Wirkungsbeleg |
| ArcadeDB | nicht aus Installationsstatus hochgestuft | sichere RO-/Writer-/Reader-Prüfung |
| Neo4j | VM2 loopback :7474/:7687 beobachtet | reale Query-/Projection-Wirkung |
| Cognee ECL | Projektcode vorhanden, natives OpenClaw-Memory aktiv | Backendfehler diagnostizieren, kein ungeprüfter Wechsel |
| Sophia III | keine aktuelle Wirkungsabnahme | Dead-End-/Feedback-Reader belegen |
| Corpus/Domänenwissen | Quellen im Repo | Auswahl→Graph→nächste Prüfung belegen |

## 5. TODO / Wiederaufnahme

1. **PKG146-01 — Primary:** GCC-13b-Exitcode abwarten; nur bei 0 Cutover, danach HEAD, Binary-/Prozesshashes, Units, Listener, Reader-Wirkung und Rollback prüfen.
2. **PKG146-02 — Skry:** Static-Loop und reale Skry-Ausführung/Fakten sowie Downstream-Reader unabhängig abnehmen.
3. **PKG146-03 — Wissen:** Ladybug, Helix, ArcadeDB, Neo4j, Cognee ECL, Sophia III, Corpus und Domänenwissen getrennt mit sicheren RO-Belegen prüfen.
4. **PKG146-04 — Karten:** AST-Index auf 29aae95b rebuilden, PKG-146-JSON-/Mermaid-Karten erzeugen, Funktionsmap-Tests und Schutzprüfungen ausführen.
5. **PKG146-05 — Replay:** eine projekteigene gRPC-/GraphQL-Route und bestätigten Digest verwenden; keine E2/E3-Hochstufung aus der Canary.
6. **PKG146-06 — Backup:** Backup-Inhalt, Rollback und getestete Wiederanlaufreihenfolge für beide VMs belegen; Dateiexistenz allein reicht nicht.
7. **PKG146-07 — Integration:** scoped Diff, CodeRabbit, gitops_guard, Tests, Commit und nur erlaubte Pushes; fremde Dirty-Dateien unangetastet lassen.

## 6. Parallele Spezialisten

Fünf GLM-5.3-Collector laufen read-only mit disjunktem Scope: Skry (21bc0446), Wissensspeicher (9f5ee377), AST/Karten (4c4f060d), Ladybug-Architektur (abdb70d4) und Backup/Startfähigkeit (45194095). Ihre Ergebnisse werden erst nach agents_wait und eigener Diff-/Exitcode-Prüfung integriert.

## 7. Schutz und ehrliche Grenzen

Keine DB-/Graph-/Korpus-Resets, keine Mainnet-Transaktionen, keine Credential-/Gateway-/ACL-Änderungen, keine Agenten-Kills. Die 28 gebundenen lokalen Rust-Crates und pub mod monitor; bleiben geschützt. CI-, Prozess-, Installations- und Boardstatus sind keine E2/E3- oder Full-Loop-Abnahme.

## 8. Eigenreadback und Spezialistenbefunde (2026-12-23, ca. 14:12 UTC)

Der Coordinator hat den VM2-Readback selbst wiederholt: Gast-HEAD ist **7be3c1416ecbd45cb9f05f3931775a422313dc95**; rust-controller, Orchestrator, Leontief/UCB, Static-Loop und Neo4j sind active; :9002/:9006/:9101 sowie loopback :7474/:7687 lauschen. Kein :2480-Listener für ArcadeDB wurde gefunden.

### Skry — reale Ausführung, aber produktiver Blocker

- Static-Loop-Zyklus 252 (Target typus) wurde gelesen: Skry rc=1, findings=0, enqueued_high=0; MoveScanner detector_rc=0 mit 233 Graph-Knoten/1.242 Kanten.
- Der eigene harmlose Aufruf **SKRY_NO_LLM=1 SKRY_SKIP_LLM=1 /opt/shadow/tools/bin/skry --list-rules** endete mit **Exit 1**. Alle vier Hy-Regeldateien melden „too many values to unpack (expected 1)“ und anschließend „No rules found“.
- Das Statusfeld **rule_count=37** ist damit kein Regel-Nachweis, sondern der bisherige Fallback im Wrapper. Ein disjunkter GLM-Implementierungsworker behebt diese Telemetrie und ergänzt fokussierte Tests; die Hy-Reparatur auf VM2 ist noch nicht deployt.
- Die übrige Kette ist davon zu unterscheiden: Revela/MoveScanner/Movy-Static und der Graph-Reader erzeugen weiterhin reale Artefakte. Skry-Fehler werden nicht als Fund oder E2 gewertet.

Der Wrapper-Fix ist inzwischen lokal implementiert: `LOAD_FAILED`/`EMPTY` ersetzen den 37er-Fallback, Fehler werden redaktionell begrenzt ausgegeben und 15/15 fokussierte plus bestehende Parser-Tests sind mit Exit 0 durchgelaufen. Die Hy-Reparatur und der Neustart auf VM2 sind noch nicht ausgeführt.

Der saubere AST-Build auf `46516c41` ist mit **Parity PASS**, `worktree_dirty=false`, 28 Rust-Modulen/28 gebundenen Crates und 7.115 Symbolen abgeschlossen. Der native Skry-Output `Available rules (45):` wird mit eingerückten Regelnamen korrekt als OK gezählt. Die Karten-Tests bestehen **19/20**; der einzige Fehler ist die unveränderte Alt-Assertion `symbols_catalog_entries == 7112`. Die drei neuen Symbole sind die zwei Skry-Helfer und der PKG-146-Monitor-Regressionstest. Kein Test oder Zähler wurde angepasst.

Der kontrollierte GCC-13b-Rebuild auf Primary ist mit **Exit 0** abgeschlossen. Movy-Binary: `/mnt/shadow-expansion/pkg146_movy_target_gcc13b/release/movy`, SHA-256 `c59668b72d0f3157a7bbe37904e97d78c6f497ce5da222d51f3a8411b6aadd90`. Der Cutover wird erst nach dem neuen Source-Commit, Staging-Sync und Readback ausgeführt.

### Begrenzte VM2-Wirknachweise

- **Ladybug:** Controller-Journal zeigt **KuzuCache outcome=FreshIndex source=shm_arrow_lbug** mit lbug_l2_w1_w10.arrow; das ist ein realer Reader-Beleg, keine direkte DB-Zählung.
- **Domänenwissen/Sophia/Cognee/Neo4j:** DomainKnowledge- und TriggerEngine-Logs sowie wiederholte „Episode recorded … neo4j_updated=true“ wurden selbst gelesen. Cognee meldet 101 Patterns/25 FP-Demotions; eine aktive Strafanwendung und das Neo4j-Label CogneeFeedbackNode sind weiterhin offen.
- **Helix/Graphnosis/PUMA/DuckPGQ:** laufende Daemon-Telemetrie mit 551 Helix-Knoten, 450 Graphnosis-Knoten, 64 PUMA-Regeln und READONLY-DuckPGQ; keine direkten DB-Zählungen daraus abgeleitet.
- **ArcadeDB:** auf VM2 nicht aktiv belegt. **Cross-Node-Sync:** ein Zero-Overwrite-Zyklus zwischen Primary und der neuen VM2-Adresse ist noch nicht belegt.

### Backup-/Startfähigkeit

Der GLM-Deploy-Readback bestätigt das Primary-Backup als hash-verifizierte Pre-Cutover-Baseline und den Rollback-Pfad im Cutover-Skript. Es ist **kein Vollrestore-Artefakt**: das echte sui-fork-Binary liegt außerhalb (Backup enthält nur einen Symlink), Graph-/IPC-Snapshots, venv, vollständiger Source-Tree sowie Neo4j-/Timer-/Static-Units fehlen. Wiederherstellung und Kaltstart wurden nicht getestet. Die VM2-Backupbewertung bleibt separat offen.

### Sync- und Rust-Integration

- Acht aktive Sync-/Monitoring-Dateien zeigen jetzt auf **20.83.33.78 / shadow-vm2-replacement**; Ports, DB-Pfade und Credentials blieben unverändert. Ein echter Zero-Overwrite-Sync wurde noch nicht ausgeführt.
- Drei Rust-/Sync-Dateien ergänzen den neuen Host in Monitor-Whitelists und aktive Ressourcengruppen/VM-Namen; der globale Cluster-Fallback bleibt unverändert und wird per `SHADOW_HEAVY_VM_HOST` im Deployment überschrieben. Historische IPs bleiben kompatibel. **cargo check Exit 0**, Crate-/Monitor-Schutz **2/2**, direkte Python-Tests **14/14**; ein eigener PKG-146-Topologietest wurde ergänzt.
- Die eigene Sync-Testsuite ergab **32 passed, 2 failed**. Die beiden Fehler sind unveränderte Alt-Fixtures: pkg78 kennt die neue IP nicht in seiner Mock-Whitelist; pkg85 erwartet die historische 20.55.83.42. Keine Testdatei wurde zum Grünwerden geändert.

### VM2-Cutover und produktiver Skry-Status

- **CUTOVER_OK:** VM2 läuft auf **46516c41cee976540ef05b02de40d55647d071d9**; rust-controller, Orchestrator, Prometheus, Leontief/UCB und Static-Loop sind active. Controller SHA-256 **cc03a45bded1d793ac894457f0b7e30e0e9db6241823718b99437355e9cf0ff3**, Movy **ee7427f68862c2a11427db098de72ff5b2b291aebb48a06af2f844b85aa2b31a**. Listener :9002/:9006/:9101/:7474/:7687 sind bestätigt.
- Der erste Movy-Version-Fehler wurde vor einer Mutation erkannt und per Rollback auf alten HEAD, Hy 1.3.1 und alte Binaries zurückgesetzt; der korrigierte Cutover mit movy --help war danach erfolgreich.
- **Skry:** Hy 1.0.0 lädt jetzt **45 Regeln** (rules_status=OK, list_rules_rc=0). Ein realer Zyklus mit sources und revela_decompiled wurde beobachtet, scheitert aber noch an der fehlenden tree-sitter-sui-move-Grammatik. Submodule-Initialisierung und isolierter Scan sind erfolgreich; produktiver Zyklus 57 (flowx) mit 45 Regeln und 15 E1-Findings ist belegt. Keine E2/E3-Hochstufung.
- VM2-Backup: /srv/shadow/staging/backups/pkg146_5aea6a30_pre; Rollback wurde nur für den Versionsfehler getestet, kein Vollrestore-Drill.

### Finale CI- und Evidenzgrenze

- GitHub **51380040577** (SHADOW Clean Index Gate) und **51380040630** (SSOT 5-JSON Auto-Sync) sind auf **13fd13de** completed/success.
- GitLab **3239956286** ist auf **13fd13de** mit **ci_quota_exceeded** vor Jobstart fehlgeschlagen; kein GitLab-Erfolg wird behauptet.
- Diese CI-Ergebnisse sind getrennt von der VM2-Laufzeitabnahme und ändern **E2=0, E3=0, full_loop_accepted=false** nicht.

### Wiederverwendete Vorarbeit

Die abgeschlossenen PKG-145-GLM-/Flash-Läufe wurden gelesen. Ihre Befunde zu Movy-Subcommands, Bus-/Arrow-Verträgen, Ladybug-Mehrschichtigkeit und möglichen Paket-Scoping-Risiken werden nur als historische, erneut zu prüfende Hinweise verwendet; sie werden nicht ungeprüft als aktuelle Runtime-Abnahme übernommen.
