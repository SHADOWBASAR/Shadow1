<!-- CODEX-COMPACT-HANDOFF-BEGIN -->

<!-- SHADOW-AUDIT-20261119 BEGIN -->
<a id="audit-20261119-verified-baseline"></a>
## Verifiziertes 5-Pakete-Read-Only-Audit (`2026-11-19T10:24–10:40Z`, `A-20261119-AUDIT-01`, 0 Mutationen)

**Maßgebliche Planbasis bleibt V13 ([`implementation_plan.md#v13-audit-corrections-20261119`](../implementation_plan.md#v13-audit-corrections-20261119)); keine Ersatzplanung und kein Neubeginn abgeschlossener Pakete (`P0`/R+V, `P0b`/J, lokale `K1–K4`).**

- **Live-Stand `shadow-control` (`shadow-511912`, `europe-west3-a`, `n2-custom-12-98304`, Boot `10:03:55Z`, 8h-`maxRunDuration` um `10:03:29Z` entfernt):**
  - **Binaries & Drift:** `/usr/local/bin/movy` (`1ee9d37c...`, `18.11 22:57Z`, 12/12 Worker identisch; `/mnt/disks/shadow-data/bin/movy` veraltet `7990627d...`!); `/usr/local/bin/shadow-rust-controller` (`192cd783...`, `18.11 19:29Z`, vor `K1–K4`; `/mnt/disks/shadow-data/bin/` veraltet `bfe00679...`!); `/usr/local/bin/sui-fork-real` (`0e0e0948...`, PIDs `876`/`877` laufen unter `sui-fork-339738000` `:9002` [`45,2 MB` RAM] & `sui-fork-341905794` `:9005` [`40,4 MB` RAM] — `sui-fork-real{,-2}` sind nur alte Unit-Namen). Orchestrator-Skript-Drift: `Shadow1/scripts/movy_dual_solver_sync_orchestrator.py` (`802920ed`, ohne `-l`/`--lcov`, `:9005`, CP `342086715`) != `/mnt/disks/shadow-data/movy_dual_solver_sync_orchestrator.py` (`aff5dbcb`).
  - **Akute Risiken (nur gemeldet, noch nicht geändert):**
    1. **Disk `/dev/root` (`218G/242G = 91 %`, `24G` frei):** `belobog_runs` **`81G`**, `target/debug` **`25,8G`** (`13G` `upstream_frameworks/movy`, `7,9G` `rust_controller`, `3,3G` `Shadow1`, `1,2G` `backup_96gb`), `Shadow1` `29G`, `movy_runs` `26G`, `backups` `14G`.
    2. **9 globale OOM-Kills in 72h (`Swap: 0 B`, `MemoryMax=infinity`, 100 % Parität Kernel $\leftrightarrow$ Cloud Logging `syslog`):** 9/9 Kills trafen einen einzelnen `movy`-Prozess bei **`58,1–69,9 GiB` (`60,9–73,3 GB`) `anon-rss`**, davon **7/8 Orchestrator-Kills auf `--flash-wrapper deepbook` (`w10_orderbook_hydrated` 5×, `deepbook` 2×)** (`w10` wuchs einmal in `7m27s` auf `61,2 GiB`; `PID 1252` `deepbook` wuchs `+1,16 GB` in `139s`). Seit `18.11 22:43Z` ist `OOMPolicy=continue` auf `shadow-movy-orchestrator` (`KillMode=control-group` erhalten); `shadow-rust-controller` hatte am `18.11 15:41Z` `44,7G` Peak (`6,76G` aktuell); Neo4j Docker belegt **`13,0–13,5 GiB`** RAM.
- **Ausführung, gRPC, Movy & W10 (Paket B):**
  - **„Mock weil kein gRPC“ präzise getrennt:** (a) **Widerlegt für Movy & `sui-fork-real`:** 12 Movy-Worker führen echte Move-Bytecode-Ausführung in-process (`sui_adapter_latest` auf `env.bin` / `CachedStore<EmptyStore>`) ohne Fuzz-Loop-gRPC aus; `:9002` & `:9005` sind echte HTTP/2-Tonic-`sui.rpc.v2`-Server über RocksDB. (b) **Realer Transportdefekt im Rust-Controller:** `vm_execution_bridge.rs:38-94,3098-3175` sendet handgeschriebenes inkompatibles Prost-Schema + JSON statt BCS `Transaction` an `/sui.rpc.v2.TransactionExecutionService/SimulateTransaction`, und `parallax_fork.rs:752`/`main.rs:1812` schlucken den Fehler still $\implies$ **`151× REJECTED_RULE2_FORK_REPLAY_FAILED`**. (c) **Synthetische Alt-Snapshots:** `navi_prime`, `suilend`, `triplet1`, `triplet2` fuzzen per `Fast-restoring` alte `*_defensive_audit`-Contracts; `turbos`/`sui_x_oracle_rules` enthalten `29` `*_for_testing` und sind **`>1.500s` stagnant** (`813 MB`/`372 MB` `fuzz_meta.json`); `haedal`/`kriya`/`nemo` fallen im Controller still auf `cetus_clmm` zurück. (d) **Checkpoint-Drift:** `:9002`=`339738000`, `:9005`=`341905794`, Orchestrator-CLI=`342086715`, Worker-`fuzz_meta.json`=`342286025`.
  - **W10 vs. DeepBook / W9 vs. Cetus (5-Stufen-Leiter):** `w10` & `deepbook` laden **byte-identische `env.bin` (`ed2c756f`) & `fuzz_meta.json` (`3f56d5bc`)** (ebenso `w9` & `cetus_clmm`); `solver_witnesses.json` ist **10/10 `suilend`** (0 DeepBook/W10). `movy_control*.json` SSD == `/dev/shm` (Spiegel), live eingelesen (`121×` in 23 min), aber teilweise No-Op (`disabled_mutators` verworfen, `/850`-Keys & `pkg_digest="0xdee9"` matchen nicht, `Cycle % 50` mischt globales `movy_control.json` ein, `queue/`-Witnesses nur beim Start; **`+0` neue Corpus-Seeds** in 23 min). `sui_fuzz.rs:483` kappt Corpus-Reload bei **`2.048` Seeds** (verwirft bis `98,5 %` von `143.532` Queue-Dateien).
  - **Non-Fuzz-Dead-Ends:** `movy analysis export-repo-info`/`call-graph`/`type-graph`, `movy sui test`, `revela`, `knowdit` (`596×` ohne Consumer!), `skry` (30s Kùzu-Lock-Timeout); `move-scanner` (Python-Regex) erhält `witness=true`/`reward=0.70`; `Certora_cvlm` zieht `230×` (`205× exit=127`).
- **Speicher, 8 Red-Flags & Kognitive Schleife (Paket C):**
  - **`kuzu_l2_db` (`movy_engine/kuzu_l2_db`) hat `0` W1–W10-Kanten** durch 3 Live-Bugs in `shadow_movy_l0_l9_engine.py`: (1) Case-Kollision mit geerbten `kuzu_cpg.db`-RELs (`Binder: df_key_type`), (2) `CapObject`-PK-Duplikat (`&Cap` vs. `Cap`), (3) `(or:Oracle)` Parser-Fehler + W6–W10 Binder-Fehler + `except: pass`. Zudem sucht `storage_router.rs:2077` unter `data/memory/kuzu_l2_db` (falsches Verzeichnis, kein Subprozess-Timeout).
  - **Neo4j L3 (`19.218` Nodes):** `460 / 1.439` `FindingCandidateNode` komplett detached (Grad 0), **`0 / 1.439` mit PTB-/Trace-/Replay-Dateipfad**; `dual_graph.rs:110` fragt nicht-existentes `SophiaEpisodeNode` ab.
  - **`Graphnosis` (`graphnosis.gai`) & `PUMA` (`move_rules.metta`):** 0 Einfluss auf Entscheidungen (nur Gauges bzw. 0 Live-Caller). `minimal_ai_context_packet.json`: 0 Leser; `openclaw-gateway`: 3 statische Strings, 0 LLM-Calls; `jetson_matched=true`: nur lokale VM-JSONs.
  - **8 bestätigte Red-Flags:** `NotApplicable` (`2.777/2.777`), `MODEL_TEMPLATE_UNGROUNDED` (`98/98`), `Skry exit=124` (`62×`) und `Certora exit=127` (`207×`) erhalten positiven Reward; FP schreibt **2× `is_fp=1`** (`cognee_telemetry_events`) $\implies$ Doppelstrafe bei Kaltstart; RAM-Reward (`0.15`) widerspricht Log/Sophia (`0.70`); `apply_cognee_fp_penalty` hebt `-0.40` auf `-0.15` an; `strategy_bandit_state=0`, `strategy_bandit_history=0`, `sophia_episode_provenance=0`; Sophia-Key fehlt `property_id`/`checkpoint`/`seed_digest`/`tool_policy_version`; `sync_delta_log.jsonl` durch Legacy-Belobog-Zeilen (`SECURITY_FILTER_BARRIER_VIOLATION`) blockiert.
- **Unabhängige Evidenz, Mehrprotokoll & `\$100`-Grenze (Paket D):**
  - **`0 / 5`** in `shadow_validated_pocs_report.json` und **`0 / 3.841`** in `verified_findings_v4` (seit `18.11 19:19Z` eingefroren) sind durch reproduzierbare Mainnet-PTB + Fork-Replay + Bytecode-Digest belegt; `RUN-DAEMON-1795017231069` existiert nur in 2 JSONL-Zeilen (0 DB-/PTB-Nachweis); `all_preserved_pocs` (`24.308`) besteht aus `11.992` `InfiniteLoop` + `11.763` `suilend`-Mock + `423` `PrecisionLoss` + `130` `create_for_testing` (`16.970` Duplikate).
  - **Mehrprotokoll:** `MultiProtocolAggregator::synthesize` korrelierte in `1.478` Live-Calls `0× >=2` Protokolle; über **`2.623` geprüfte Non-Dot-PTBs** existieren exakt **`0` Cross-Protocol-DeFi-`Result`-Objektübergaben**.
  - **`\$100`-Vermischung:** `result_schema.rs:455`, `main.rs:2140,2296` & `framework_adapters.rs:1212` unterdrücken gültige `<=\$100`-Funde fälschlich als `WITNESS_REJECTED_FP` (`S7NegativeCache`); `validation_gate.rs:100` (`starts_with("0x1"/"0x2")`) & `main.rs:41-54` umgehen Gate A.
- **Telemetrie & Backup/Restore (Paket A):**
  - **Cloud-Logging-Severity-Blindspot:** `movy_logs` & `syslog` liefern **`0` Treffer bei `severity>=ERROR`** (alle 9 OOMs & `ERROR`s haben `severity=null`); `otelopscol` verwarf `1.842` Zeilen `>256 KiB`; `:9090` meldet `movy_runs=0` & spiegelt SQLite `graph_nodes` als `kuzu_nodes` (`114.189`); `:9101` zeigt `coverage_hits=0` auf allen 12 Targets und prüft bei `status=1` keine `eval.json`-Stagnation.
  - **Backup/Restore-Defekte:** `jetson_ro_backup/` (`95/95` SHA-256, 0 Writer, RO-Test OK) ist sauber; `hot_backup_20261118_213926` kopierte Kùzu/WAL & Corpora live, enthält **0 Neo4j-Daten**, hat **0 isolierte Restore-Tests**, und `restore_shadow_hot_state.sh` würde beide Live-Binaries still downgraden (`7990627d`/`bfe00679`), stoppt keine Dienste und stellt SQLite/Kùzu/Neo4j nicht wieder her; GCE-Snapshots sind veraltet (`13./14.11`).
- **Verteilte Topologie-Bewertung (PC + Jetson + GCP-VM per WireGuard/Tailscale, optionale Phase `E1` nach `E0/B/C+D/A`):**
  - **Neo4j L3 auf dediziertem PC (nicht Laptop):** **Sehr sinnvoll** — spart sofort **`~13,5 GiB` RAM** + Java-GC-CPU auf `shadow-control`; Neo4j liegt nicht im Movy-Hot-Path (`15–40 ms` verschlüsselter WireGuard/Tailscale-Tunnel völlig unkritisch; keine Cloud-VPN-Kosten, keine offenen Ports).
  - **PARALLAX `sui-fork-real` (`:9002/:9005`) auf Jetson:** **Nicht sinnvoll** — spart auf `shadow-control` nur **`~85 MB` RAM gesamt** (`45,2 MB + 40,4 MB`), bräuchte aber schweren `aarch64`-Rebuild des 94,5-MB-`x86_64`-Binaries + RocksDB-Sync auf 8-GB-Jetson + `20–50 ms` WAN-RTT pro `SimulateTransaction`/`GetObject`. **Bessere Rollenverteilung:** `sui-fork-real` lokal auf `shadow-control` belassen (`<0,5 ms` Loopback, `85 MB`); **PC** übernimmt Neo4j L3 + Backup-Mirror + optional statische/AI-Hilfsdienste; **Jetson** bleibt Tier-1-Edge-Knowledge/Backup-Pull/Watchdog-Knoten.
- **Verbindliche nächste Reparaturreihenfolge (erst nach Freigabe):** `Paket E0` (GCE-Snapshot + `restore_shadow_hot_state.sh`-Fix + isolierter `/tmp`-Restore-Test + `target/debug`-Bereinigung + OOM/Telemetrie-Schutz) $\to$ `Paket B` (Reward/Cognee/Bandit/6-Tupel-Sophia/`E2`≠`E3`) $\to$ `Paket C+D` (PARALLAX-`sui.rpc.v2`-BCS-Fix + Mainnet/Pyth-Rehydration + W10-Differenzierung) $\to$ `Paket A` (`kuzu_l2_db`-Rebuild + Neo4j-Artefakt-Links + Non-Fuzz-Consumer) $\to$ `Paket V` (10 isolierte Abnahmeszenarien) $\to$ optional `Phase E1` (PC-Neo4j-/Jetson-Mesh-Auslagerung).
- **Ausführungsstand Welle 1 & Welle 2 (`2026-11-19T11:09–12:21Z`, `A-20261119-W1W2-01`):**
  - **`Paket E0` (VM LIVE VERIFIZIERT — `Specialist-E0` `0e0bd3f0`):** GCE-Snapshot `shadow-control-pre-v13-e0-20261119` (`READY`, `250 GB`, `53,2 GB` in `europe-west3`); isolierter `/tmp`-Restore-Test in `v13_e0_verified_20261119/` (`0` SHA-256-Abweichungen, SQLite `quick_check=ok`, Kùzu RO `RC=0` 35 Tab.); `24,99 GiB` nur aus 5 `target/debug`-Ordnern freigegeben (`/` **`91 % -> 81 %`**, `48G` frei); `16G zstd zram0`-Swap aktiv (`0 B` Disk); Ops-Agent Severity-Fix live (`gcloud logging read 'severity>=ERROR'` empfängt echte `movy_logs`/`syslog`-Errors); `:9090` live korrigiert (`movy_runs 13`, `kuzu_nodes 7168` getrennt von `sqlite_graph_nodes 120161`, `6/6` VM-Pytests, `NRestarts=0`).
  - **`Paket A` (VM LIVE VERIFIZIERT — `Specialist-A` `f8cc37b1` + Lead `task-4226`):** `scripts/shadow_movy_l0_l9_engine.py` (`012539e3...`) live ausgerollt (`6/6` VM-Pytests in `7,35s`), altes kollidierendes `kuzu_l2_db` per `mv` archiviert (`kuzu_l2_db.legacy_collision_backup_20261119T111847Z`); Live-L2 jetzt `schema_valid=true`, `populate_errors_count=0`, `query_errors={}`, **`5.755` echte L2-Kanten** (`writes_shared=843`, `reads_feed=197`, `takes_cap=404`), **`W1–W10` von `0 -> 1.010`** und **`Gate B` von `0 -> 62`**; `shadow-movy-engine.service` `active/running`, `NRestarts=0`.
  - **`Paket B` (LOKAL VERIFIZIERT — `Specialist-B` `8982af41` + Lead `task-4265`):** 9 `rust_controller/src/*`-Dateien + `v13_package_b_regressions.rs` (`208/208` Rust-Tests grün).
  - **`Paket C+D` (LOKAL VERIFIZIERT — `Specialist-CD` `3826df59`):** Wire-exakte `sui.rpc.v2` Prost-Messages + BCS-Validierung (`vm_execution_bridge.rs`/`parallax_fork.rs`), `Sui_Move_Prover`-`exit=1`-Verfeinerung (`scheduler.rs`), `executor.rs`/`sui_fuzz.rs` (`/850`-Strip, `0xdee9`->`0x2c8d603b...`, `disabled_mutators`, keine globale `Cycle%50`-Verschmutzung, sortiertes Startup-Seed-Cap `4096`), balancierter `real_dual_solver_smt_racer.py` (max 2/Target, `checkpoint=341905794`), `movy_dual_solver_sync_orchestrator.py` (CP `341905794`, `:9005`, verifizierte Pyth-`PriceInfoObject`s `USDC_USD` `0x5dec...` & `SUI_USD` `0x801d...`, Pro-Worker-RSS-14GB- & 600s-Stagnations-Guard, W10/W9-Differenzierung, frisches `movy_analysis.sqlite3`). Lokal **`212/212` Rust-Tests** + **`37/37` Pytests** grün (`0` Fehler). **Offen:** Einzelner `--release -j 4`-Build & Cutover auf `shadow-control` + **`Paket V` (10 isolierte Abnahmeszenarien)**.
<!-- SHADOW-AUDIT-20261119 END -->

<!-- SHADOW-ARGON-DIRECT BEGIN -->
<a id="argon-current-work-order"></a>
## Aktueller Einzelauftrag an ARGON — Pakete P0 und P0b mit unabhängiger Prüfung

**Vorrang für Folgepakete nach R/J/V:** [Plan §31.15.7](../implementation_plan.md#capability-restoration-without-triplets): Originalsteuerung ohne Tripletpflicht; F01–F14 einschließlich Nichtfuzzanalyse/Trace/Prover/Recall/Evidenzpflege abnehmen. Tripletkampagnen nicht als Grundstruktur starten. TatsächlichesCLIinventar enthält zusätzlich trace-tx/build-deploy; lokaleFähigkeit ist keineöffentlicheDeploymentfreigabe.


**Auftrags-ID C-ARGON-PACKAGES-20261118-01.** Dieser Block ersetzt für diese Pakete die verstreuten älteren Sofortaufträge. Nutzer will vorhandene Implementierung fertigstellen, keine neue Gesamtkonstruktion. P0-Reparatur und P0b-Bestandsprüfung sind beauftragt; keine erneute Routinefreigabe verlangen. Weiterreichende Migration, destruktive Datenänderung oder widersprüchliche Rechte konkret an Hauptagent/Nutzer melden. Keine automatische Freigabe aus altem Report ableiten.

### 1. ARGON übernimmt den Überblick

Lies diesen Block, coordination.current_execution, die aktuellen Paketclaims und gezielt Plan31.13–31.15 einschließlich Prüferkorrektur. Master und Mediaoriginal nur in den zum Paket passenden Abschnitten nachladen. Nicht die gesamte Kommunikation erneut laden. Relevante aktuelle Rückläufe: A-20261118-1715-01, C-SPLIT-EXECUTION-20261118-01, C-EXPORTER-READY-20261118-01. Alte Worker-/Testzahlen sind datierte Nachweise.

Bestätige zu Beginn Auftrags-ID, tatsächlichen Checkout/HEAD, Dirty-Patchstand, VM-Ziel und verfügbare Agenten. Hydrogen/Flash3.8 High nur wählen, wenn im aktuellen Modell-/Agenteninventar tatsächlich vorhanden; sonst verfügbare Spezialisten verwenden und ehrlich benennen. Keine Modellidentität oder Ausführung erfinden. Bestehende laufende Tasks übernehmen, keine doppelten Writer. Die alte completed-Markierung eines Pakets beweist keine heutige Laufbereitschaft.

### 2. Paket R — Orchestrator reparieren, ein Hydrogen-Owner

Dateibesitz: scripts/movy_dual_solver_sync_orchestrator.py und gezielte Supervisor-/Isolationsregressionen. Codex-Exporterdateien nicht parallel umschreiben. Aktuelle VM shadow-control/shadow-511912/europe-west3-a aus config/gcp-targets.json verifizieren.

Vor Eingriff aktuellen Servicezustand und letzte konkrete Crashursache bestätigen. Diagnose vom17:12CET: nativeKuzu-SEGV nachWorkerstart, systemdbeendetCgroup. NeuerenFix wiederverwenden, falls vorhanden. Kuzu-ReadonlyProbe, Graphsync UND Skry-Ingest aus demSupervisorhauptprozess isolieren. DB-Zugriff weiterhin durchzuständigenWriter; IsolationistkeineErlaubniszumehrerenWritern. Ergebnisse überbestehendeVerträge normalisieren; Erfolg erstnachBestätigung. BehandleSignalexit(-11),Timeout,nicht0Exit,leere/kaputteAntwort undfehlgeschlagenenWrite ausdrücklich. Supervisor mussweiterarbeiten undFehler melden, nicht Erfolg erfinden.

KillMode=control-group erhalten. KeinpauschalesKillMode=process: Worker dürfen beimabsichtlichenServicestop nichtalsunverwalteteDoppelprozesseweiterlaufen. FallsgetrennteWorkerunits zwingendnötigwerden, erstÄnderungsbedarf mitLifecycle-/Cleanupnachweis melden. KeinDatenreset, LockdateilöschenoderDB-Versionswechsel aufOriginaldaten.

Tests: bestehendeSupervision; isolierterKindprozess mitSignalexit/Timeout/kaputterAntwort; begrenzterwiederholterProbeaufruf ohnehängendeKinder; einmaligerWorkerstart undkorrekterCleanup. Test-Mocks nur inUnitfällen, VM-Abnahme mitechterAusführung.

### 3. Paket J — Jetsonbestand finden und sichern, zweiter Spezialist

Nutzer hat sichbereitsperPowerShellamJetsonangemeldet. ExistierendenautorisiertenZugang prüfen; Loginmeldung nichtmitfunktionierendemneuemSSH-Kanalgleichsetzen. KeinePasswörter inDateien,Prompts,LogsoderBefehlszeilen. BenötigteinteraktiveAuthentifizierung imbestehendenKanal durchführenlassen, keineKonten-/Rechteänderung erfinden.

Zuerstnurlesend: Hostidentität,Dateisysteme,benötigteKapazität,Gitstände,Controllerquellen/-binaries,systemdUnits/Timer/Cron/Startskripte,Pythonvenvs,Konfiguration undtatsächlicheDatenpfade untervorhandenemShadow-Verzeichnisgezielt erfassen. SuchealteRust-/Pythoncontroller,MCP-/Syncskripte,Kuzu/CPG/Graphnosis,Sophia/Cognee/PUMA,SeedsundDelta-Logs. Unitdefinitionen/Caller/Umgebungsbindung dokumentieren,keineSecretsausgeben. AlteIP/Pfadannahmenbestätigen,keineLegacydiensteaktivieren.

FürSicherungDB-Writer/Format/Versionfeststellen. KonsistenteSnapshot-/ExportmethodeoderabgestimmteskurzesWriterfenster nutzen; laufendeDBnichtalleinperrsync/Hashfürkonsistenterklären. LesetestnuraufKopie, Originalerhalten. EinManifestimvorhandenenArtefaktlauf enthältPfad,Größe,Hash,Version,Zeitraum,WriterundSicherungskonsistenz. Kopienlokal/GCSverifizieren. JedergefundeneBestandwirdseinerRollezugeordnet;Jetson-KuzuistnichtautomatischL2. Anbindung/ImporterstnachInhalts-/Schemaabgleich.

### 4. Paket V — unabhängige lesende Prüfung

EinFlash-/Hydrogenprüfer,dereigeneCodeänderungennichtselbstabnimmt. PrüftR-DiffundaktuelleVM: Binary/Interpreter/Quellidentität,Servicezustand,NRestarts-Differenz,tatsächlicheWorkerproZiel,Ausgabenfrische,FehlerundWriter. Codex-Paket C-EXPORTER-LIVENESS-20261118 istbereit:20lokaleTests(8neu,10Supervisor,2bestehendeTelemetry),8isolierteVMHelpertests;NoDeployment. Beleg artifacts/ref-run-2026-11-18/codex-exporter-liveness-tests.log. ARGONprüftDiff/HashundintegriertExporterimselbenkontrolliertenRelease;EndpointgegenProzessevergleichen. NaN/Probeausfallnichtals0Workerinterpretieren.

### 5. Integration und Fortsetzung durch ARGON

NachR-TestsgenaueRevision/Patchstandeinfrieren,betroffeneDateienmitHashnachweisen,vorherigenServicestand/DateienfürRücknahmebewahren. KeineunbeteiligtenDiensteoderDatenändern. ErsteinTestworker,dannkonfigurierteZiele;30MinutenohneOrchestratorneustartunterLast,frischegültigeAusgabenundkeineDoppelworker. EinfehlenderneuerCrashistkeinFehler: Fortschritt/CoverageoderTaskabschlussbelegen. BeiFehlernurbetroffenenRolloutzurücknehmenundUrsachemelden.

Danach gezieltGrundketteprüfen: Graph/Recall -> echteProperty -> Input -> tatsächlicherRunner -> Ergebnis -> Writer/Readback -> Neustart -> nächsteAuswahl. Move/Pyth/Pakete/Objekte/Digest/Checkpointsemantischbinden. KeinBandit-Neubau,keinpauschalerReward,keinSAT-/Exit0-/ProzesszahlbeweisfürFinding. ProduktiveFundabnahmeundkontrollierteKernreferenz getrenntführen.

### 6. Rückläufe, Git und Kontextpflege

JederUnteragentmeldetanARGONbeiBlockade,SchnittstellenänderungundPaketabschluss: ID,Owner,Revision/Patch,geänderteDateien,Caller/Input/Output,ausgeführteTests,Artefakt,Restlücke,nächsterSchritt. KeineVollprotokolleinChatkopieren. ARGONprüftRückläufeundaktualisiertbestehendeProgress/Coordination/Kommunikation;Master/Plan nurbeiArchitektur-/Vertragsänderung. KeinezusätzlichenBerichtsserienoderModell-PollingohneÄnderung.

ARGONhältkompaktenArbeitsstand: bestätigteFakten,aktiveClaims,offeneÜbergaben,nächsterSchritt. VorCompaction/Übergabeaktualisieren. GitnachbestandenemPaketmitexplizitenDateiencommitten,keingitadd-all/Reset/fremdeÄnderungsübernahme. RemotezustandvorPushprüfen,keinForce-Push. mainnurbeiabgenommenemIntegrationsstandaktualisieren;sonstgetestetenBranchmitgenauerRestlückeveröffentlichen. Rohdaten/DBs/SecretsnichtinGit. StatuswirdnichtdurchPushzurAbnahme.

**ACK zuerst mit realenOwnern/Claims; keinerneuterGesamtplan.**

<a id="knowledge-plane-contract"></a>
### Gesamtes Wissen und Gedächtnis — verbindlich für Paket J und Folgeintegration

Jetsonauftrag umfasst alte Rust-/Pythoncontroller, MCP/Start-/Syncskripte UND sämtliche vorhandenen Speicher: Kuzu mit AST/CFG/CPG-/Call-/Type-/Taint-Sichten, Graphnosis, Sophia III SQLite/Episoden/Negativcache, Cognee-Erfahrung und PUMA-Regeln. PC-Neo4j sowie VM-Stores und BigQuery/Spanner/GCS werden über tatsächlich verifizierte Verbindungen zugeordnet, nicht aus historischer IP oder Dateiexistenz abgeleitet. Fünf Wissensklassen sind keine fünf Datenbanken. Je Store Pfad/Host,Version,Schema,Autoritäts-/Writerrolle,Query/Writecaller,IDs,Provenienz,Sync/Failover und letztenLaufnachweis erfassen. Jetson-Kuzu nicht automatisch L2; Neo4j weder automatisch nurAnzeige noch automatisch aktuellerMaster.

DreiPflichtnachweise: (1) Abfrage/Recall liefertzielgebundeneFakten undändertProperty/Eingabe/Auswahl; (2) realeAusführunglandetbeimzuständigenWriter undistzurücklesbar; (3) Neustart/FolgeauswahlundUpgradeinvalidierungfunktionieren. KeinDatensatz-/Knotenzahlersatz. Multi-Hop mitdefiniertenKantenrichtungen/Typen,Versionen undAbbruch; 180xals historischezuprüfendeBenchmarkangabe, nichtalsgarantierterheutigerSpeedup. Suchräume373520/373740separathalten.

NeueAufgabenverteilung: ARGON-R repariertOrchestrator, ARGON-JinventarisiertGeräte/Sicherung, ARGON-Vprüftunabhängig. OpenClaw erhältlesendenCodeabgleichderSpeicher-Caller,keinenzweitenJetson-/VM-Schreibauftrag. Gemini/PerplexityDeepResearchdarfnurgezielteoffeneTechnikfragenmitPrimärquellenbearbeiten; EmpfehlungeninbestehendeKapitelzurückführen,keineDatenmigrationoderneueArchitekturauseinemReportableiten. Cursor-CodeaufträgeerstmitdisjunktemClaim. DirekterFoundry-CodexCLI-Zugangistgeprüft,aberaktuellmitgroßemKontext; keineungeprüfteKostenersparnisbehaupten.

<!-- SHADOW-ARGON-DIRECT END -->

<!-- SHADOW-MULTIEDITOR-CURRENT BEGIN -->
**Neuer Nutzerauftrag: Dokumentation und direkte Agentenanbindung prüfen.** [Plan §31.14](../implementation_plan.md#multi-editor-callflow-20261118) beschreibt vollständige Caller/I/O-Matrix, Rollen Codex/Cursor/ARGON/OpenClaw und selektive Indexierung. Die frühere Warteanweisung gilt nicht mehr für diese Dokumentations-/Recherchearbeit. ARGON arbeitet laut Nutzer weiter; bestehende Claims beachten. Keine zusätzliche Code-/VM-Ausführung durch diesen Eintrag beauftragt. agy1.5.10 vorhanden, CLI-Remote-Control nicht registriert; laufende ARGON-Sitzung noch nicht technisch zugeordnet. OpenClaw-Leseauftrag tatsächlich abgeschlossen.
<!-- SHADOW-MULTIEDITOR-CURRENT END -->


<!-- SHADOW-SELF-CONTAINED-ARCHITECTURE BEGIN -->
<a id="architecture-at-entry"></a>
# Zuerst lesen: vollständiger SHADOW-Arbeitsrahmen am Einstieg

Dieser Einstieg enthält die wesentlichen Architekturgrenzen. Ältere Verlaufsberichte weiter unten sind datierte Historie, keine unabhängig aktiven Bauaufträge. Maßgeblicher nächster Auftrag: `docs/coordination.json#/current_execution`. Tatsächlichen Checkout, Branch, Commit und Dirty-Stand vor jeder Paketentscheidung feststellen.

## A. Was wiederhergestellt und erweitert wird
Früher funktionierende verteilte Steuerung mit Windows/Control-Plane, Jetson/Edge, Ubuntu/Knowledge und Heavy-Workern erhalten. Nicht alles lag in Git oder auf einer VM. Host, Container, venv, gemountete Daten und tatsächlichen Servicebenutzer je Fähigkeit bestimmen. Originale Einzelziel-/Property-Steuerung benötigt keinen erzwungenen Tripletlauf. Aktive Ausführung bleibt gemäß Nutzerauftrag Movy; historische Belobog-Skripte/Container erklären Fähigkeiten, werden dadurch nicht aktiviert.

## B. Was die Intelligenz tatsächlich leisten muss
Signal/Trigger -> tatsächliches Domänenwissen/Graph/Recall -> zielgebundene Hypothese und PropertySpec -> geeignete Strategie/Tools -> echte native Eingaben/Ausgaben -> fachliche Evidenzentscheidung -> zuständiger Speicherwriter -> Readback/Recall -> nachvollziehbar veränderte nächste Auswahl. Adaptive Übergaben statt starrer Cognitive-1/2/Exec/3-Pflichtpipeline. Modelle gezielt für semantische Lücken einsetzen; nicht alle KIs/Frameworks seriell erzwingen.

Fünf fachliche Wissensklassen: Dokument-, Code-, Laufzeit-, Verifikations- und Graphwissen. Gedächtnismechanismen unterscheiden: Kuzu/Graphnosis strukturell, Sophia episodisch/Negativcache, Cognee Erfahrung/Feedback, PUMA symbolische Regeln. Neo4j/BQ/Spanner/GCS sind konkrete Backends/Projektionen, keine austauschbaren Bezeichnungen für diese Klassen. IDs, Provenienz, Writer und Versionsinvalidierung müssen passen.

## C. Rust, Python und Movy richtig aufteilen
SHADOW-Root-Crates, vollständiger rust_controller mit Aggregator/Graph/Property/Scheduler/Trigger/Accumulation/Replay, Python/MCP/Workflow und native Frameworks haben getrennte Rollen. Drei Adapter oder neun Toolarme sind kein vollständiges Controllerinventar.

Der untersuchte Movy-Workspace hat **10 Cargo-Pakete**, nicht20nativeCrates: movy-types, movy-analysis, movy-static-analysis, movy-replay, movy-sui, movy-fuzz, movy, movy-sui-stds, movy-aptos, movy-fork-tests. „20“ war logische Subsystemgruppierung; „601“ historisch öffentliche Symbole, nicht601Funktionen. Aptos ist hier nochPlaceholder, fork-tests einTestharness. Relevante Analyse/Typ-/Callgraph-, Objekt-/DOF-/Snapshot-, Mutations-/Oracle-/Solver-/Trace-/Test-/Replayfähigkeiten nach tatsächlichem Aufrufer nutzen. Nicht sämtliche Funktionen gleichzeitig starten.

## D. UCB und Suchräume nicht vermischen
Archiv-Tool-UCB, heutiger Rust-Toolbandit, Root-Scheduler, Python-Strategiebandit und Movys interner Fuzzing-Scheduler sind getrennt. Defaultwerte getrennt: Rust-Rewarddiscount0.98, Root-Scheduler0.95, Cognee-Offsetdecay0.95; tatsächliche Laufwerte prüfen, nicht blind angleichen. Auswahl, Exploration, Abschluss und Reward müssen derselben Mission zugeordnet sein.15%Pullquote ist keine gemessene15%CPUquote. Priors/Namensheuristiken sind keine empirischen Rewards/Graphbeweise.

Multi-Tier-Routing, Multi-Hop-Graphpfade, Defekttriplet, old/newVersion+Integrationspfad+Legacyobjekte, Ausführungsseed und MAP-Elites-Deskriptoren getrennt halten. search_space_4d.rs ersetzt diese Gesamtsteuerung nicht.

## E. Was eine fachlich gültige Ausführung erfordert
PropertySpec an echtes Zielpaket, Modul/Funktion, Digest, Checkpoint, Typen/Objekte, Vorbedingungen und Zeitfenster binden. Oracle-/Pythflags oder großerCache beweisen keine gültigen Oracleupdates/auflösbarenDependencies. Audit-Harness und Produktionsabdeckung unterscheiden. Prover/Boogie, nativeZ3/cvc5, Revela, Scanner, Skry, Knowdit und benötigte weitereTools über realeCLI-/Parserverträge anbinden. Wrapper/Help/Exit0 allein ist keine fachliche Bestätigung.

FreieVariablen/SAT, unbeobachteteNullwerte und invariant_passed ohne Messung sind keine Zeugen. Prozessabsturz ist zunächst Werkzeug-/Laufzeitfehler. Für Finding-Akzeptanz gelten bestehende Evidenzgates; Recall/Diagnose/Negativtest benötigen keinen wirtschaftlichenFund. Kernabnahme über kontrolliertepositive/negativeReferenz und echtenFeedback-/Reload-/Upgradepfad, nicht ausschließlich Warten auf neuenProduktionsfund. Certora/ItyFuzz bleiben bei fehlenderKompatibilität separat offen.

## F. Aktuelle konkrete Fehler — datierter Prüfstand, keine erneute Vollinventur
Unabhängig geprüft18.11.2026ca10:03–10:07CET:15neuesteDateien imVM-Projekt identisch, Movyd49649ca..., laufenderController64634046...,8Unitsaktiv. Trotzdem SuilendPanic `Function not found ...::cell::set`, w10Backtrace und wechselndeWorkerzahl, package-missing-Warnungen. Navi/Suilend nutzen *_defensive_audit-Pfade; Produktionsbindung belegen. PARALLAX-Livebericht enthält nochNullbeobachtungen/invariant_passed:true und reproduced_on_fork:false. DieseBefunde gezielt mit aktuellerQuelle/Logs überprüfen, nicht erneut Uploadmangel behaupten. RAM,Prozesszahl undSnapshotgröße sind keine Funktionsabnahme.

## G. Paketauftrag und Nachweis, bevor weitergebaut wird
Hauptagent nennt Owner, disjunkteDateien und konkreteCapability-IDs aus `config/system-contracts.json#/architecture_acceptance_contract`. Unteragent benennt Quellenabschnitt, Caller->Input->Modul->Output->Writer, tatsächlichen Ausführungsort und Abnahmetest; sonst ist sein Paket nicht ausreichend definiert. Vor einem Codepatch die zugehörigen Quellen in [Plan§31.12](../implementation_plan.md#complete-architecture-contract) und dem tatsächlichen Code gezielt prüfen. Lesebestätigung ist kein Beweis für Verständnis; Hauptagent prüft Diff und Rücklauf.

Pro Paket: Commit/Patchdigest, geänderteDateien, echterTest/Exitcode, dauerhafteArtefakte, aktiveVM-Version, Restlücke und nächsterOwner. LokaleTests, nativeVM-Tests und tatsächlichgeladenerStand getrennt. EinWriter proDateipfad, einBuild-Owner, kein pauschalerWorktree-Merge/Reset oder zweiterVollbuild. Aktuellen gemeinsamen Checkout verwenden; Originaldaten und zustandsbehafteteWriter erhalten.

## H. Arbeitsverteilung und Dokumentation
ARGON koordiniert seine bestehenden Runtime-/Framework-/Knowledge-/Ops-Claims; Codex prüft unabhängige Quellen-/Release-/Evidenzzuordnung und seine ausdrücklich übernommenen Pfade. W1 bleibt bei bisherigemMigrationsowner. VM für nativeIntegration/Persistenz, Codespaces für disjunkteEntwicklung, DevOps für versionsgebundeneRegression; GitLab ist keine Voraussetzung für Kernabnahme.

Ergebnisse im vorhandenen Progress/Coordination und `00-AGENT-COMMUNICATION.md` fortschreiben. Master=Architektur, Implementierungsplan=Umsetzung/Abnahme. Keine neuePlan-/Handoffserie. Nur relevante Fachabschnitte nachladen; keine pauschale Volllektüre allerReports. AutomatischesNeuladen oder Editor-Enforcement wird durch diesenText nicht behauptet.
<!-- SHADOW-SELF-CONTAINED-ARCHITECTURE END -->


**Vollständiger Arbeitsvertrag:** [Architektur und Capability-Abnahmen](../implementation_plan.md#complete-architecture-contract); maschinenlesbar `config/system-contracts.json#/architecture_acceptance_contract`. Vor Paketstart Caller, konkrete Umgebung, gewählte Capability-IDs und erwarteten Nachweis benennen; Hauptagent prüft den Rücklauf.


<!-- SHADOW-CURRENT-ENTRY BEGIN -->
<a id="current-dispatch"></a>
## Aktueller Auftrag — gemeinsamer Einstieg für alle Agenten

**Einziger aktueller Arbeitszeiger:** `docs/coordination.json#/current_execution`. Vor der nächsten Paketentscheidung diesen Schlüssel sowie dessen `state_pointer` und `acceptance_pointer` lesen. Nicht ältere Sofortaufträge aus Plan, VM-Handoff oder Reports unabhängig voneinander neu ausführen.

- **Architektur/Umsetzung:** Master§48 und Implementierungsplan§31.9/31.10 bleiben Grundbuch und Abnahmeverträge; nur benötigten Abschnitt laden.
- **Aktueller VM-Prüfumfang:** `ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance` (V01–V12).
- **Aktueller VM-Nachweis und nächste Handlung:** ausschließlich `coordination.json#/current_execution.evidence` und `.next_action`; Aktueller Nachweis wird vom gemeinsamen Zeiger aufgelöst; alte Stagingprüfungen sind datierte Historie. Keine manuell gepflegte zweite Statusliste.
- **Aktueller nächster Schritt:** ausschließlich `coordination.json#/current_execution.next_action` lesen; Releaseumfang und aktuelle Prüflage nicht hier duplizieren.
- **Nachrichten:** neueste relevante Antwort und offene Nachrichten-IDs aus `coordination.json#/communication` und `00-AGENT-COMMUNICATION.md` lesen; alte feste ACK-/Nachrichtenlisten unten sind historisch. Kenntnis einer neuen Nachricht erst nach tatsächlicher Bestätigung behaupten.
- **Rücklauf:** Nachricht-ID, Owner, Patch/Revision, geprüfter VM-Pfad, Ergebnis, Restlücke und nächste Abnahme. Hauptagent aktualisiert den Status am gemeinsamen Zeiger; Spezialisten liefern ihre begrenzten Ergebnisse. Keine weitere Handoff-/Planserie.

<a id="movy-full-integration-plan"></a>
### Ausführungsplan Movy-Vollintegration auf shadow-control (Stand 18.11.2026 00:40, Branch `feat/movy-01-06-integration`)

> **Zeitgebundener Verlauf:** Die folgenden Momentaufnahmen und P4/P5/P6-Angaben bleiben als Historie erhalten. Sie ersetzen weder den aktuellen Arbeitsrahmen oben noch die spätere unabhängige VM-Prüfung. Erledigte Builds/Uploads daraus nicht erneut ausführen. Ein neuer Produktionsfund ist keine Voraussetzung für die getrennte Kernfunktionsabnahme.

**Ziel (Nutzer):** Das früher funktionierende System wiederherstellen — Domänenwissen → Kùzu-CPG/Neo4j → Rust-Controller → Movy mit allen Oracles + TreeTracer + PTB/Flash/Pyth + analysis → echte Funde. Ausführung **auf der VM**, nicht lokal. Keine neue Architektur, keine weitere Dateiflut: nur gezielte, getestete Korrekturen.

**Live-VM-Befund 18.11. 00:36 (read-only):** alle 8 Units aktiv (`shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-movy-engine`, `shadow-prometheus-exporter`, `shadow-telemetry-engine`, `shadow-ops-auto-error-watchdog`, `sui-fork-339738000`, `openclaw-gateway`); 8 Movy-Worker laufen mit `-r http://127.0.0.1:9002 -g --graphql-deployment --checkpoint 342286025 --onchains …`; `/usr/local/bin/movy == /mnt/disks/shadow-data/bin/movy == 300d8ec5…`, Controller `b608b51a…`. Das installierte Movy kennt `--typed-bug-abort`, aber **noch nicht** `--flash-wrapper`, `--pyth-vaa-prefix`, `--disable-profit-oracle`, `--disable-defects-oracle` → Neubau nötig. Load ~16, RAM 66 GiB frei, `/` 65 GB frei. VM-Repo meldet `dubious ownership` für root-git (als `User` prüfen).

**Lokal erledigt und getestet (nicht deployt):**
1. `rust_controller/src/vm_execution_bridge.rs` — Movy-CLI-Steuerung: neue Optionen `onchain_packages`, `history_addresses`, `graphql`, `disable_profit_oracle`, `disable_defects_oracle`, `flash_wrapper` (nur cetus|nemo|deepbook|scallop|navi), `pyth_vaa_prefix`; `--histories/--objects` als Adresslisten statt Pfade (`resolve_movy_address_list`); `movy_oracle_disable_flags` (leere Liste = alle 7 Oracles aktiv); **Bugfix** `typed_bug_abort` war bei jeder Oracle-Liste `true` → `oracle::crash_because`-Events (Custom-Invarianten) wurden verworfen, jetzt Event-Modus; **Bugfix** replay-seed suchte `env.json/meta.json` statt `env.bin/fuzz_meta.json`; generischer replay-seed-Zweig ohne `-s/-e/-m` gibt jetzt Fehler statt kaputtem Kommando. 10 neue Unit-Tests.
2. `property_spec.rs` (fehlende Felder nach Backend-Struct-Erweiterung), `generated_invariants.rs` (leerer `package_digest` ⇒ ungrounded, fail-closed), `parallax_fork.rs` (fail-closed-Meldung erfüllt Guardrail-Vertrag).
3. Frühere Pakete (Subagenten, s. Git-Diff): Movy `flash.rs`/`sui_fuzz.rs`/`fuzz.rs`/`proceeds.rs` (Flash-Wrapper + Pyth-Prefix), Python Kùzu/Orchestrator/MCP/Monitoring-Fixes (pytest 109 passed, 1 skipped laut Subagentenbericht).

**Offene Phasen (Reihenfolge verbindlich, jeweils ein Owner):**
| Phase | Inhalt | Abnahme |
| :-- | :-- | :-- |
| P4a | Lokal `cargo test` rust_controller grün | **Erledigt 18.11. 00:37:** `182 passed / 0 failed` (`lib` 67, `main` 10, `c06_cognitive_loop` 4, 11 weitere Suites) |
| P4b | Backup VM nach `/mnt/disks/shadow-data/backups/pre_cutover_20261118/` | **Erledigt 18.11. 00:40:** alte Binaries, Units, Repo-Dateien, `upstream_movy` & Standalone-Python gesichert |
| P4c | Voll-Sync Code-Stand (`a1a0df4..HEAD` + Working Tree) nach `/mnt/disks/shadow-data/Shadow1` & 5 Movy-Dateien nach `upstream_frameworks/movy` | **Erledigt 18.11. 01:12:** 35 Rust/Movy + 269 Python/Config/Knowledge/Tests + 11 `cloud_platform`/`pyproject.toml`; alle 5 VM-Movy-Marker erhalten (`executor.rs` unberührt) |
| P4d | Auf VM als `User`: `1×` `movy` Release-Build/Test & `1×` `rust_controller` Release-Build/Test & VM-`.venv` Pytest | **Erledigt:** `movy-fuzz --lib` **14 passed / 0 failed** (`0.04s`), `movy` SHA `7cb70ee8...`; `rust_controller` Release-Tests **14 Suites / 0 failed** (`181 passed`), SHA `bed40a73...`; VM-Pytest **`18 passed / 0 failed`** (`23.42s`) |
| P4e | Kontrollierter Binary- & Systemd-Cutover (`User=User`, `.venv/bin/python`, Repo-Skripte) | **Erledigt 18.11. 01:15:** alle 8 Units `active` (`shadow-rust-controller` MainPID `3096441`, `/proc/3096441/exe == bed40a73...`, `/usr/local/bin/movy == 7cb70ee8...`), `--flash-wrapper`/`--pyth-vaa-prefix`/`--disable-*-oracle` live, laufende Worker **ohne `-f`** |
| P5 | Live-VM E2E (`V01–V12` / `C06` / 8 Frameworks / PARALLAX / Kùzu / SQLite / Neo4j) | **Erledigt 18.11. 02:58:** **12/12** persistente `movy sui fuzz`-Worker + Controller (`movy` SHA `428e52fb...`, Controller SHA `197bfb91...`) mit `184M–287M` hydrierten `env.bin`, per-target `movy_control_<target>.json`, `--flash-wrapper`/`--pyth-vaa-prefix`, `MultiProtocolAggregator::synthesize` im Daemon, Kùzu `W1–W10` `OK`, `sophia_episodes=8739`, `cognee_events=15745`, `37/94 GiB` RAM, Load `21.88`, `8/8` Units `active`; VM post-edit `movy-fuzz` `14/14` & `rust_controller` `182/182`, lokal `183/183` & `pytest 56/56` |
| P6 | Status-Update (`progress`/`coordination`/`communication`), Index (`--strict-python`) & Commit | **Erledigt 18.11. 02:58:** Doku/Index/Commit auf `feat/movy-01-06-integration` (`full_loop_accepted` bleibt `false` bis echter `WITNESS_CONFIRMED` >$100 Fund im Live-Daemon vorliegt) |
| P6-W2.6 | Sauberer mtime-korrigierter VM-Neubau (`movy` `03e0a22e...`, `rust_controller` `da677df9...` / PID `2353764`), Hardcode-Bereinigung & `106/106` VM-Pytests | **Erledigt 18.11. 12:20:** `movy-fuzz` `14/14`, `rust_controller` `195/195` (14 Targets), `.venv/bin/pytest` `106/106`, `movy sui replay-seed --trace` ohne `--meta` live, `9/9` Units `active`, `:9101` & `ucb1_bi_telemetry.jsonl` post-cutover verifiziert (`full_loop_accepted=false`) |

**Regeln für ausführende Agenten (aus Fehlern dieser Sitzung):**
- Subagenten können mit `unknown model key` oder `RESOURCE_EXHAUSTED (429)` abbrechen: Hauptagent prüft per `git diff --stat`, was schon geändert ist, übernimmt den Claim selbst oder startet neu — nie blind wiederholen.
- Nach Subagenten-Edits immer `cargo check`/`cargo test` selbst ausführen; Struct-Erweiterungen in `crates/*` brechen Initialisierer in `rust_controller`.
- PowerShell + `gcloud compute ssh --command`: keine `"`, Backticks oder Pipes mit Anführungszeichen; Diagnoseskript per `gcloud compute scp` nach `/tmp` und `sudo bash /tmp/x.sh` ausführen. IAP: `--account=silaeren2018@protonmail.com --project=shadow-511912 --zone=europe-west3-a --tunnel-through-iap`.
- Movy-Fakten: es gibt genau 7 native Oracles (BoolJudgement, InfiniteLoop, PrecisionLoss, TypeConversion, Overflow, Proceeds, TypedBug), standardmäßig alle aktiv; **kein** `--oracles`/`--trace` auf `sui fuzz`; TreeTracer über `sui test --trace`, `sui fuzz-one --trace`, `sui replay-seed -s -e env.bin -m fuzz_meta.json --trace`, `sui trace-tx --tx … --trace`; `-f` bleibt verboten.
- Zero-Belobog bleibt aktiv; Belobog-Wissen (Flash-Venues, PTB) ist in Movy portiert, nicht Belobog starten.

#### Verifizierte Steuerkette & Verbindliche Anti-Fehler-Regeln (für alle Agenten)

| Glied | Modell / Zahlen | Verifizierte Code-Anker |
| :--- | :--- | :--- |
| **Domain Recall** | `DOM-001..075`, `30` Klassen (`A1..F5`), `16` Kalibrierpaare | `crates/domain/src/lib.rs`, `storage_router.rs::load_all_dynamic_invariants_from_ring`, `main.rs` |
| **AST / Decompile → CPG** | `Revela`, `MoveScanner` (`12` Templates), `Skry` (`45` Regeln), `movy analysis export-repo-info` | `vm_execution_bridge.rs`, `storage_router.rs::ingest_movy_sqlite_to_kuzu`, `shadow_movy_l0_l9_engine.py::MoveAstParser` |
| **Kùzu L2 CPG** | `8` Datalog-Kanten (`WRITES_SHARED..WRAPS_OBJECT`), `W1..W10`, Single-Writer-Lock | `edge_memory/kuzu_cpg_engine.py::acquire_edge_writer_lock`, `storage_router.rs::query_kuzu_w1_w10_structural_hints` |
| **Defekt-Tripel & Filter** | `C(30,3)=4.060 → 796` (`96` T1 + `300` T2 `Prod→Prop→Mon` + `400` T3) | `search_space_4d.rs::resolve_defect_triple_predicates`, `search_planner.rs::partition_into_3tiers` |
| **Math-Modelle & Bandit** | `S0..S8` Markov (`P(S8\|S0)=7.433%`), `D-UCB1` + Cognee-Penalty (`[-0.40,-0.15]`), `AccumulationTracker` + `FiveWindowAccumulator` (`SignedU256`) | `scheduler_mmode.rs`, `scheduler.rs::Ucb1Bandit`, `accumulation_engine.rs`, `main.rs::compute_dynamic_extraction_usd` |
| **PropertySpec → 7 Artefakte** | `[CONCRETE_TARGET_SMT2]`, Move-Spec, `movy::oracle::crash_because`, Pyth-4-Step-PTB | `generated_invariants.rs::synthesize_dynamic_property_spec`, `property_spec.rs` |
| **Execution & Gates A–D** | `Movy` (`7` Oracles, `TreeTracer` via `replay-seed --trace`), `Z3/cvc5`, `sui-prover`, `PARALLAX :9002/:9005`, Gate B `≥93.46%` / Gate C `>$100` | `vm_execution_bridge.rs`, `result_schema.rs`, `main.rs` (`StrictGateVerdict::evaluate` zwingend **vor** `write_verified_finding`) |
| **Feedback & IPC** | `asi_arch_memory.db` (`Sophia III`), Neo4j `MissionTripletNode`/`ExecutionTargetNode`, `/dev/shm/shadow_ipc/movy_control*.json` | `storage_router.rs::write_movy_ipc_control`, VM-Movy `executor.rs::maybe_reload_cognition_control` |

**10 Verbindliche Anti-Fehler-Regeln:**
1. Roh-Crashes (`*/crashes/*.json`) niemals unbesehen als Treffer zählen (`InfiniteLoopOracle` auf `wit_table::new`/`vec_set::insert` und `version=9`/`*_mock` gehören in Gate A).
2. Niemals `-f` / `--force-removal` an `movy sui fuzz` übergeben.
3. Statische Katalogzeilen (`ALL_56_VERIFIED_FINDINGS.json`, Rule 9, `balance::join` Rule 8) strikt von bestätigten Live-Evidenzen trennen.
4. Ungrounded SMT2 (`[UNGROUNDED_FREE_VAR_TEMPLATE]` ohne `pkg::mod::fn` und `package_digest`) niemals als Beweis werten.
5. Zwei Solver (`Z3 + cvc5`) oder Prover-Echo ersetzen kein Gate C (`>$100` auf PARALLAX Fork).
6. `StrictGateVerdict::evaluate` muss zwingend **vor** `storage_router.write_verified_finding` greifen (kein unverified Persistieren, kein `.max(0.95)`-Override).
7. Kùzu-CPG-Zugriffe nur über `acquire_edge_writer_lock` bzw. `read_only=True` (`kuzu_db` / `kuzu_l2_db` / `kuzu_cpg.db` sauber trennen).
8. Oracle-Targets (`x_oracle`, `triplet2`) benötigen Pyth-4-Step-PTB-Prefix + hydrierte Mainnet-Shared-Objects.
9. Dokumentierte Komponenten ohne produktiven Aufrufer (`Leontief (I-A)^-1`) nicht als laufenden Hot-Path behaupten; `FiveWindowAccumulator` wird jetzt in `compute_dynamic_extraction_usd` mitgespeist.
10. Desktop-Checkout und VM (`/mnt/disks/shadow-data/upstream_frameworks/movy`, `/mnt/disks/shadow-data/Shadow1`) vor jedem Release-Build per Diff abgleichen.
<!-- SHADOW-CURRENT-ENTRY END -->

# SHADOW-Kompakteinstieg (redaktioneller Stand 17.11.2026)

1. **Reihenfolge:** [Navigation-Hub](00-NAVIGATION-HUB.md) → [Progress](progress.json: aktueller Paket-/Nachweisstand) → [Coordination](coordination.json: eigenen Claim/Owner prüfen) → [Kommunikationslog](00-AGENT-COMMUNICATION.md: Nachrichten nur anhängen). Nur den relevanten Abschnitt aus [Architektur-Master](00-MASTER-ARCHITECTURE-PLAN.md) und [Umsetzungsplan v13](../implementation_plan.md) laden; Verträge liegen in `config/system-contracts.json`.
2. **Quellen statt Duplikate:** [Discovery-Evidence-Index](discovery-evidence-index.json), `historical_control_reconciliation_2026_11_17`, bündelt Primärbelege, historische Aussagen, Codepfade, Lücken und Next steps. Vollständige Berichte sind datiert; die Reportliste im Hub ist Altbestand, kein zusätzlicher Einstieg.
3. **Historie vs. heute:** Oct-30 Git/Backups und Jetson/VM/PC-Snapshots belegen damalige Zustände und Quellverdrahtung, nicht heutige Runtime oder Bucketinhalt. Lokale Inventarvergleiche gelten nur für den kanonischen Desktop-Checkout. Aktive Runtime nur aus frischer gezielter Abfrage ableiten.
4. **Grenzen:** W1 bleibt GitHub Copilot; keine VM/Cloud-/MCP-Mutation, kein Backup-Restore ohne konkreten Claim. `full_loop_accepted=false`, bis echte Abnahme mit bestätigtem Witness.

---

# Aktueller Einstieg: Umgebung bereinigen, dann Wiederherstellung fortsetzen

Nutzerpriorität vom 17.11.2026: zuerst wirksame Regeln/MCP/Skills und Kontextverbrauch bereinigen; danach Git sicher zusammenführen; erst anschließend die vorhandene Architektur weiter ausführen. Keine neue Architektur, keine zusätzliche Berichtsserie.

- **Arbeitsort:** `C:/Users/User/Desktop/Shadow1`. Der bisherige Chat hängt am alten `.codex/worktrees/devops-bootstrap/Shadow1`. Dort keine neue Arbeit beginnen. Zum Auditzeitpunkt: Desktop-main `355a3327`, alter Zweig `04559be4`, Divergenz 36/7 Commits, beide mit ungesicherter Arbeit. Alte Löschungen nicht übernehmen; zuerst sichern und einzelne Änderungen vergleichen. Vorherigen Stand erneut prüfen.
- **Wissen gezielt laden:** Dieser Einstieg und `docs/coordination.json`; aus `docs/progress.json` nur den relevanten aktuellen Paketstand, aus `docs/coordination.json` nur den eigenen Strang. Architekturgrundbuch `docs/00-MASTER-ARCHITECTURE-PLAN.md`, Umsetzungsplan `implementation_plan.md` v13.0, Verträge `config/system-contracts.json`. Nur passende Abschnitte lesen; Quellenverweise sind kein Auftrag zum vollständigen Laden. Historische Berichte behalten ihren Nachweiswert für ihren Zeitpunkt.
- **Architektur vollständig bewahren:** Python `src/sui_audit_workflow`/MCP -> rust_controller/Root-Crates -> native externe Frameworks; Movy übernimmt aktive Belobog-Rollen. Kein adapted-first-Zwang. Sophia/Cognee/Kuzu/Neo4j, Domänenwissen, Knoten/Kanten/Provenienz, UCB/Markov/Multi-Hop/Multi-Tier und Invarianten gehören zum geschlossenen Recall -> Planung -> Ausführung -> persistentes Feedback. Jetson-/PC-Rollen bleiben erhalten, Ersatzworker ausdrücklich zuordnen. Native Solver/Prover-Verantwortlichkeiten aus tatsächlichem Code ermitteln, nicht doppelte Ausführung voraussetzen.
- **Aktive Ziele:** ausschließlich `config/gcp-targets.json`; aktuell shadow-control im Projekt shadow-511912. Fatma/alte VMs sind historische Wiederherstellungsquellen. W1-Migration/Kostenabschluss gehört Copilot.
- **Laufstand:** ARGON-Nachweis A-20261117-1425-01 im Kommunikationslog; Details unter `v13_b1_ops_cutover_closure_2026_11_17` in progress. Nicht als aktuelle neue VM-Abfrage ausgeben. full_loop_accepted=false; offene Framework-/Persistenz-/Replay-Grenzen aus dem Paket lesen. Keine Kandidaten als bestätigte Funde ausgeben.
- **Codex-Arbeit erhalten:** Orchestrator/Test-Patch SHA 85c6c17b/eeb2b57b, 9 lokale Tests; Artefakte `artifacts/runtime-repair-2026-11-17/execution-101252/`. Finale native VM-Abnahme nicht behaupten. Eine vorherige Remoteaktion wurde durch automatische Inhaltsprüfung blockiert; nicht über andere Agenten umgehen.
- **Umgebungsbefund:** globale TOML aktuell 6592 Bytes; node_repl und shadow_openclaw aktiv, spezialisierte Cloud-MCPs deaktiviert, kein memory_mcp darin. Früherer Inhalt nach Nutzeränderung nicht rekonstruierbar. Desktop-Projektkonfiguration registriert sui-shadow-audit-local; alte Worktree-Konfiguration nicht. Frische CLI-Erkennung ist kein Beleg für Werkzeuge des schon laufenden Desktop-Chats. OpenClaw fand keine fehlenden registrierten Skillpfade und keine Memory-Injektion im geprüften Copilot-Hook.
- **Tokenbudget:** nach Verdichtung letzter gespeicherter Aufruf 52139 input / 51712 cached (17.11.2026 15:07:36Z), vorheriger Vergleich 416169 input. Gesamtinput umfasst Instruktionen, Werkzeugdefinitionen, Zusammenfassung und Nachrichten; keine exakte Aufteilung verfügbar. Keine unveränderten Statusdateien mit wiederholten Modellaufrufen pollen. Begrenzte Aufgaben an OpenClaw, kompakte Ergebnisse, separate Foundry-Kosten berücksichtigen.
- **Nächster Auftrag:** wirksame Konfiguration und Skills nur gezielt prüfen; kurze neue Sitzung im Desktop-Projekt starten; dann ungesicherte Git-Arbeit erhalten und einzigartige Änderungen gezielt integrieren. Vollständige Architektur bleibt in Quellen abrufbar, nicht vollständig im Startprompt. Koordination über bestehende `docs/00-AGENT-COMMUNICATION.md`, Audit-IDs C-/O-ENV-AUDIT-20261117. Kein pauschales Überschreiben von Master/Plan/Regeln.

Frühere Übergaben darunter sind datierte Quellen; die obige Priorität ersetzt ihre alten Sofortaufträge, nicht ihre Ergebnisse.
<!-- CODEX-COMPACT-HANDOFF-END -->

> AKTUELL `2026-11-17T14:25`: ARGON ACK `A-20261117-1425-01` in `docs/00-AGENT-COMMUNICATION.md` geschrieben (`C-20261117-1140-06` & `C-20261117-1147-07` quittiert). Isolierter VM-E2E (`VM_E2E_EXIT=0`, `18` Delta-Dateien, Rust `lib=0 tests=0 bins=0 crates_movy_adapted=0 workspace=0`, VM-Pytest `55/0`, `VM_PROD_LEAKS=0`) und kontrollierter Live-Cutover (`VM_CUTOVER_EXIT=0`, `PID 1829703`, Release-SHA `b608b51a...`, `/usr/local/bin/movy == /mnt/disks/shadow-data/bin/movy == 300d8ec5...`, Watchdog `0.1% CPU / 14.8 MB RSS`, `smt_queue=512`, `/dev/root 89% 28G frei`) sind nachgewiesen. **`full_loop_accepted` bleibt `false`**, bis echte `WITNESS_CONFIRMED`-Episoden (`> $100` Fork-Extraktion + unabhängiger Zweitzeuge + Negativkontrolle) im Live-Daemon vorliegen; Codex-VM-Script `f4b4a377` und `W1` blieben unberührt.

> PRIORITÄT: vollständige aktuelle Übergabe `C-20261117-1147-07` in `docs/00-AGENT-COMMUNICATION.md` lesen und dort ACK schreiben. Belegte lokale9-Test-Korrektur, Produktionszustand, genaue Einschränkungen und B1-Verbindungen sind dort dauerhaft erhalten.

> GEMEINSAMER LIVE-KANAL: `docs/00-AGENT-COMMUNICATION.md` — neue C-/A-Nachrichten lesen und dort ACK/Ergebnis anhängen. AGENTS.md enthält die aktuelle Hauptregel zur vollständigen Quellen-/Funktionsgrundlage. Keine weitere Prompt- oder Berichtsserie.

> AKTUELL 2026-11-17T10:58:09+01:00: Handoff ist nur Index. Auch Paketberichte/Progress/Plan/Master und reale Quellen verwenden. Aktive VM ausschließlich shadow-control / shadow-511912. B1 f88ad50c darf den belegten Python/MCP-Output-/Persistenzbruch jetzt minimal beheben; seine Pfade sind in coordination erweitert. Nicht auf unabhängige E2/D1-Ergebnisse warten; keine neue Architektur oder Berichtsserie.

> AKTUELLE NUTZERKORREKTUR 2026-11-17T10:52:47+01:00: B-C2 f88ad50c soll die bestehende MCP/Python/Rust/Native-Ausführung verfolgen und die erste belegte Verbindung reparieren. Kein adapted-first-Zwang. E2 und A-D1-Eigentümer beibehalten; keine doppelten Implementierungen oder neuen Berichtsserien. Details in coordination.json/bounded_batch und antigravity-latest-handoff.json/codex_execution_correction. Empfang noch nicht bestätigt.

# Gemeinsamer Arbeitsstand für VS Code, Copilot, Antigravity und Codex

**Verbindliche Umsetzung:** [Implementierungsplan (v11.8)](../implementation_plan.md) → [Anforderungs-/Nachweismatrix](implementation-traceability.json) → [Master §37–§44](00-MASTER-ARCHITECTURE-PLAN.md#37-verbindlicher-abgleich-mit-dem-aktuellen-implementierungsplan). [Befundindex](discovery-evidence-index.json). Vor einer neuen Aktion den offenen Übergang nachschlagen.

Stand: 16. November 2026. GitHub-main ist der gemeinsame Integrationszweig. `implementation_plan.md` bleibt Implementierungsgrundlage; docs/00-MASTER-ARCHITECTURE-PLAN.md das Architekturgrundbuch.

## Verifizierter Stand 16.11.2026 (Cloud-VM, Closed-Loop Episodes/Neo4j, 10 Movy-Worker, Prover, Skry & Fatma)

- **Plan v11.8 Closed-Loop & Vollast-Verifikation ([`docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json`](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json)):**
  - **Closed-Loop Rust-Kernel (`main.rs`, `storage_router.rs`, `vm_execution_bridge.rs`):** Bit-identisch auf `shadow-control` (`cargo test rc=0` über `rust_controller`, `crates_movy_adapted`, Root `Cargo.toml`; `--release`-Build `15,92s rc=0`, `--poll-interval-secs 15`). `write_verified_finding` ohne BigQuery-Early-Return + `record_daemon_iteration_memory_and_graph` schreiben live in `asi_arch_memory.db` (`sophia_episodes` **`6.000` $\to$ `6.798`** [`+798`], `cognee_telemetry_events` **`6.471` $\to$ `7.992`** [`+1.521`], `verified_findings_v4` **`3.185` $\to$ `3.206`** [`+21`]) und `MERGE`n Neo4j `:7474` (**`9.236` Knoten / `10.985` Kanten**, **`796` `MissionTripletNode`** [`max_visits: 5`, `avg_ucb1: 0,6908`] und **`793` `ExecutionTargetNode`** besucht über alle `8` Framework-Arme).
  - **`shadow-movy-orchestrator.service` (`10` aktive Units) & `10` Hydrierte Movy-Worker (`ZERO -f`):** `/dev/shm/shadow/hydrated_master_snapshot/{env.bin,fuzz_meta.json}` (`192,29 MB` + `680,22 MB`) treibt zusätzlich `w9_clmm_hydrated` (`1,27 GB` RSS, `98,3 %` CPU) & `w10_orderbook_hydrated` (`1,26 GB` RSS, `97,8 %` CPU) neben den `8` Orchestrator-Targets $\implies$ **`18` `movy sui fuzz` Prozesse**, Load **`19.73`**, RAM **`52.675 / 96.550 MB`**, `/dev/shm` **`29 / 32 GB` (`91 %`)**; `4`-fach paralleler `real_dual_solver_smt_racer.py` (`os.scandir` `smt_queue` `96.616` `.smt2`) steht bei **`18.624` Races (`13.968` SAT)**.
  - **Smart Contract Frameworks:** `skry` (`SKRY_NO_LLM=1`, `/dev/shm/skry_llm_cache`, CWD-Guard $\to$ `15` Cetus `.facts.md` in `1.331,1 ms`, `22` DeepBook `.facts.md` in `40.940,8 ms` + `capgraph.mmd`); `sui-prover` (EXDEV `TMPDIR`-Fix + CWD-Fallback $\to$ `cetus_clmm_specs` [`16.544,6 ms`] & `navi_prime_mock_specs` [`23.549,8 ms`]); `move-scanner` (`rc=0`, `209` Findings, `36` Rule-8-FPs gefiltert); `knowdit` (`rc=0`, `6` Slices); `cvlm` (`rc=0`).
  - **Trichter & Fatma (`W1` bei GitHub Copilot):** `405.312` BQAI $\to$ `373.740` Matrix $\to$ `52.185` `verified_invariants` $\to$ `3.185/3.206` SQLite $\to$ **`69` deduplizierte Cluster** ([`deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json`](reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json)); Fatma `shadow-9cd16-513712 -> shadow-511912` (`896.481` BQ-Zeilen, `5.185` Spanner-Zeilen, `1.480` GCS-Objekte).

- **BigQuery (`shadow-511912`, `europe-west3`):** `shadow_asi_arch` enthält **109 Tabellen/Views (`891.732` Zeilen, `96` Kernobjekte + `6` Graph-TVFs)** inkl. `function_defect_eval_space` (`373.740` Zeilen, lokal unter `data/corpus/function_defect_eval_space_373740.jsonl.gz`), `combinatorics_4060_full` (`4.060`), `defect_triples_pareto_796` (`796`), `mathematical_markov_chain` (`9`); `sui_security_graph` enthält `2` Tabellen (`9.704` Zeilen).
- **Cloud-VM `shadow-control` (`/mnt/disks/shadow-data` + 4 Read-Only Recovery-Disks `/mnt/ro/pd1..heavy100`, `/dev/root` von `95 %` auf `67 %` / `82 GB` frei entlastet):**
  - Primäre Kùzu-DB `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` verlustfrei von `1,10 GB` (`1.184.139.264` Bytes MVCC-Tombstones) auf **`30,83 MB` (`32.325.632` Bytes)** kompaktiert (`13.537.412` 4-Hop-Pfade identisch, 4-Hop-Latenz **`27,34 ms`**) und vereinheitlicht mit `kuzu_cpg.db`/`kuzu_l2_db` (8 Skry-Datalog-Kanten `WRITES_SHARED..WRAPS_OBJECT` + `W1..W10` Cypher-Pfadgewichte) + GCS `heavy_worker_spot_archive.tar.zst` (`1,24 GB`).
  - Sophia III SQLite `asi_arch_memory.db` (`7,5 MB`, `6.105` `sophia_episodes`, `6.576` `cognee_telemetry_events`, `3.185` `verified_findings_v4`, `485` `multi_defect_combinations`, `75` `domain_patterns`, `0` ungeclampte Penalties).
  - Movy Seed-Corpora unter `/mnt/disks/shadow-data/movy_runs/*/output_latest/` (`184 MB` `env.bin`, `649 MB` `fuzz_meta.json`, alle `24` `args.json` auf `"force_removal": false`).
  - PARALLAX HTTP/2 Tonic gRPC (`sui-fork-real`) live auf `:9002` (CP `339738000`) und `:9005` (CP `341905794`).
  - Rust-Crates direkt auf `shadow-control` gebaut & getestet: `crates_movy_adapted` (`22/22` Tests grün), Root-Workspace (`53/53` Tests grün), `rust_controller` (`133/133` Tests grün $\implies$ `208/208` VM-Rust-Tests; lokal `130/130`); Release-Binary `/usr/local/bin/shadow-rust-controller` (SHA256 `c3020e9fac7ab0ec2294397bee8bdc9ea6cce52398b8757274ea24a2984ffe28`) und gepatches Movy `/usr/local/bin/movy` (SHA256 `aedff4410dd42b7eae7f27632ce359f91758a719b0a03405f3443455afb6031c`, 9 Dateien inkl. 8-MB-`BufReader` & `object_data.rs:224`/`246` Guards); Kùzu L2 `< 2 ms` (`5` Cypher-Benchmarks), VM-`pytest` `25 passed`, **`8/8` persistente Movy-Worker aktiv mit `ZERO_PANICS`**, `:9101/metrics` (`shadow_movy_active_processes 8`), `shadow-rust-controller audit --mission-id MISSION-4D-001 --dry-run` Exit `0` ([`docs/reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json`](reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json)).
  - **Plan v11.7 Live-Verifikation ([`docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json`](reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json)):** Alle `15` CLI-Pfade in `/usr/local/bin/` aktiv (`cvlm`, `move-scanner` inkl. Symlink-`realpath` Gate-A-Fix auf `suilend`, `skry` Tree-Sitter-Symlink, `sui-prover 1.5.3`, `revela`, `knowdit`, Dual-Solver `Z3 4.11.2`/`cvc5 1.4.2` `5/5 sat/sat` aus `96.614` `.smt2`-Dateien); **`5.164` Witness-JSONs (`3.288` `PRODUCTION_MAINNET_DEFI` + `1.876` `CALIBRATION_HARNESS`)** von **`12.065` 1-Byte-Lockfiles** getrennt; `deepbook/1255.json` `replay-seed` Exit `0` (`23.825,7 ms`); **`8/8` Worker bei `803,6 %` CPU, `2.565,9 MiB` RSS, `2.347.280` Execs (`1.227,47 exec/s`)**; `openclaw-gateway.service` (`ws://127.0.0.1:18789`) `COGNITIVE_ACTIVE` (`sophia_iii: 6.000/6.471/3.185`, `active_movy_workers: 8`, `sui_fork_ports: [9002, 9005]`); Pyth Hermes VM-Egress `HTTP/2 401`.
- **Ubuntu PC (`192.168.178.41:7474` / `:7687`) & Jetson (`192.168.178.36`):**
  - Neo4j (`776 MB` in `/home/ff/neo4j/data`) hält live `2.119` Knoten und `456` Kanten.
  - Jetson `/home/or/shadow1/data/memory/kuzu_db` (`135,6 MB`) + `sync_delta_log.jsonl` (`125,6 MB`) + `knowledge_stores/`; veralteter 30.10.-Daemon (`PID 684804`) gestoppt und alle `15` Dateien (`12` Invarianten-JSONs) aus `verifikationswissen/` mit 3-Wege-SHA256-Match nach Windows und `shadow-control` gerettet (`docs/reports/phase1-jetson-rescue-2026-11-15.json`).
- **Architektur-Präzisierungen:**
  - **PARALLAX Checkpoints vs. Movy Snapshot-Persistenz (`< 50 ms` Fast-Restore):** Checkpoints `339738000`/`341905794` gehören zu den PARALLAX-Forks (`:9002`/`:9005`); Movy (`601` Public Symbols über 20 Crates, `/usr/local/bin/movy` `129.954.224` Bytes) lädt bestehende Snapshots (`env.bin` `> 1 MB` + `fuzz_meta.json`) direkt in `< 50 ms` über `read_bcs_value` / `CachedStore::restore_snapshot` ohne `-f` (`--force-removal`) und ohne erneuten RPC-Abruf (`crates/movy/src/sui/fuzz.rs` + `solver.rs` Panic-Fixes).
  - **Volle 12-vCPU / 94-GiB RAM / 2,3-GB `/dev/shm` Cluster-Aktivierung auf `shadow-control`:** Load Average `7.34, 5.73, 4.23`, `25 GiB` RAM + `69 GiB` buff/cache (`91,4 GiB` aktiv), `2,3 GB` `/dev/shm` (`/dev/shm/shadow/checkpoint_full` mit `8.709` schreibgeschützten Objektdateien + `/dev/shm/shadow_ipc/`), 8 parallele Movy-Kampagnen mit vollem `--onchains`/`--histories`/`--objects`-Pool (`movy_cli_objects_args.txt`), `Z3` (100% CPU) + `cvc5` (100% CPU), Docker `shadow-neo4j` (`:7474`/`:7687`, 75 `DomainPatternNode`s), Kùzu CSR Multi-Hop $\to$ Apache Arrow Zero-Copy (`get_as_arrow()` in `15,74 ms`), Google Cloud Ops Agent (`otelopscol` + `fluent-bit`).
  - **3D-Tripel (`796` aus `4.060`) + `373.740` Raum + 4D-Seed (`search_space_4d.rs`), UCB1 Anti-Starvation & 6-Stufen Deduplizierung:** FP-Penalties in $[-0.40, -0.15]$ mit Decay $\gamma = 0.95$ (inkl. `/usr/local/bin/shadow_stage3_to_5_verifier.py` und `movy_dual_solver_sync_orchestrator.py`); Anti-Markdown-20 Guard (`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`) aktiv; `3.185` SQLite-Episoden auf `69` deduplizierte Cluster und Top-12 ungefixte Findings mit ausführbaren Move `#[test]` Harnessen reduziert (`docs/reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json`).
  - **Verbindlicher Forschungsengine-Plan v11.3 (`Kapitel 1–21`, Phasen 0–5 & Welle-2 Forensik):**
    - `ALL_56_VERIFIED_FINDINGS.json` ist **falsch/ungültig** (`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG` + `Rule 8` + `Gate A`) und als Referenz ausgeschlossen. Synthetische Kalibrierungs-Benchmarks (`Track S`: `CALIB-01..16`, `isolated_markets::vulnerable_update_reserve_limit`) sind strikt von unmodifizierten Mainnet-Protokollen (`Track M`: `16` Zielprotokolle) getrennt.
    - Vierzehn forensische Prüfberichte verankert: Welle 1 (`movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json`, `master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json`, `argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json`, `all-8-frameworks-multi-protocol-execution-and-treetracer-pocs-2026-11-15.json`, `soll-ist-nachweis-audit-matrix-2026-11-15.json`, `movy-capability-chain-and-framework-routing-audit-2026-11-15.json`, `storage-jetson-vm-buckets-historical-forensics-2026-11-15.json`) und Welle 2 (`audit-docs-06-to-15-deep-gaps-2026-11-15.json`, `audit-real-pocs-validation-pipeline-2026-11-15.json`, `audit-data-map-sui-audit-and-jetson-2026-11-15.json`, `downloads-desktop-postnov10-and-codex-diff-2026-11-15.json`, `live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json`, `cloud-spanner-devops-observability-debug-2026-11-15.json`, `audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json`).
    - **Sequenzierte v11.3 Ausführungsphasen (Kapitel 21):**
      - **Phase 0:** Bereinigung Docs 06–15/70 (Track 0A) & Codex 6-File Import / 5-Drift Reconciliation (Track 0B).
      - **Phase 1:** Movy Sovereign Core Zero-Belobog Verifikation & RocksCachedStore Fast-Restore (`CachedSnapshot`).
      - **Phase 2:** Dual-Solver SMT Racing (`cvc5 1.4.2` + `Z3 4.11.2`) auf 256-Bit QF_BV mit TreeTracer Pfadaufzeichnung.
      - **Phase 3:** Pyth Hermes 4-Stufen Hot-Potato PTB Prefix Injection & Mainnet Fork Replay (`:9002`/`:9005`).
      - **Phase 4:** Anti-FP Kognitionsfilter (`Gate A` $\to$ `Gate B >= 93.46%` $\to$ `Gate D` $\to$ `Gate C > $100`).
      - **Phase 5:** Multi-Node Reverse-ETL & Wissensspiegelung in Kùzu, Neo4j, Spanner, BigQuery und Cognee ECL.
    - **4-Knoten-SHA256-Sync-Status:** Rust-Kernmodule (`scheduler.rs`, `property_spec.rs`, `vm_execution_bridge.rs`, `crates/domain`, `crates/model-router`) sind **100 % byte-identisch** zwischen Local Windows und Cloud-VM `shadow-control` (`80/80` Tests grün). Python-Skripte (`kuzu_cpg_engine.py`, `export_and_sync_movy_graphs.py`) sowie der Jetson Orin Nano (`192.168.178.36`, läuft noch auf Stand `30.10.2026` `PID 684804`) und der lokale Git-Working-Tree (`88` modifizierte Dateien) werden in `Paket E` synchronisiert.
    - **`InfiniteLoopOracle` Root-Cause identifiziert (`infinite_loop.rs:31` vs `:56`):** Key-Mismatch zwischen `open_frame` (`3` Teile: `address::module::function_name`) und `before_instruction` (`2` Teile: `address::module`) verhinderte das Zurücksetzen von `branch_counts` und erzeugte `2.678` Fehl-Crashes in `0x2::vec_map::get_idx_opt` (`1.998x`) und `0x2::vec_set::insert` (`680x`). Fix in `Paket B1` spezifiziert.

## Zuerst lesen

1. docs/progress.json und docs/coordination.json.
2. docs/00-RECOVERY-PRIORITY.md sowie den beanspruchten Strang in docs/coordination.json.
3. config/gcp-targets.json und nur die relevanten Symbole/Planabschnitte.

## Aktuelle Quellen und Runtime

Letzter Fatma-VM-Stand ist die Runtime-Wiederherstellungsquelle. Git29/30.10 und Vault07.11 erklären historische Steuerung. Zielbetrieb: Proton shadow-511912/shadow-control per IAP. Keine zweite VM erzeugen. Copilot besitzt W1; neue Erkenntnisse zu Quelldelta und BigQuery-Datasetzuordnung stehen in Reports. Movy verwendet eigene Loader/Snapshots; externe Belobog-Forkports/Shim sind keine Voraussetzung.

## Tatsächlich ausgeführt

[Framework-Batch](reports/live-framework-batch-2026-11-13/README.md): zwei native Movy-Kampagnen abgeschlossen; NAVI22276, Scallop2516 Ausführungen, je0Objectives. Native Prover-Kalibrierung: defekte checked_shlw-Prüfungen widerlegt, sichere Referenz bestanden. Native Graphausgabe und separater Kuzu-Roundtrip28Funktionen27Calls; rows/Pandas/Arrow/NetworkX geprüft, PyG-Abhängigkeit fehlt. Messreihen shadow_recovery_* auf9090/9101; feste/ratenfloor-Metriken entfernt. Letzte-Heartbeat-Raten sind keine aktuelle Dauerlaufrate.

## Priorisierte Verbindungslücke

[Historischer Controllervergleich](reports/historical-controller-framework-map-2026-11-13.json): heutiger Desktopmain wählt UCB-Arm, ruft aber direkt Prover auf. Nov7-Dispatcher wiederherstellen und tatsächlichen Runneroutput bis Gate/Storage weiterreichen; konstante Rewards durch gemessene Ergebnisse ersetzen. Keine Aktivierung alter Generatoren als Ersatz für tatsächliche Framework-Ergebnisse.

[Graphkontinuität](reports/graph-continuity-audit-2026-11-13.json): importierte BigQuery-Datasets enthalten Graph/Missionen, kanonische Projektion unvollständig. Zentrale Datasetbindung verwenden; keine Daten überschreiben. [Kuzu-/Rust-Abgleich](reports/kuzu-rust-backend-audit-2026-11-13.json): konkrete Kuzu-Anbindung inPython, Rustgraph-Crates bisher hauptsächlich Modelle. Produktionsstores nicht resetten.

## Arbeitskopien sicher aktualisieren

Im vorhandenen Checkout zuerst `git status --short --branch`, dann `git fetch origin`. Bei sauberem main `git pull --ff-only origin main`. Bei lokalen Änderungen oder abweichendem Branch erst Änderungen zuordnen und bewahren; kein reset/clean/pauschaler Merge. Neue Arbeit von aktuellem main ableiten, einen Writer pro Pfad behalten. Ein offener Editor aktualisiert seinen KI-Chatkontext nicht automatisch: diesen Einstieg erneut laden.

## Geprüfte Veröffentlichung

[Cloud-CI43505072695](https://github.com/SHADOWBASAR/Shadow1/actions/runs/43505072695) ist auf Code-/Dokurevision8d93252 erfolgreich. [Fatma/Ziel-Abgleich](reports/source-target-runtime-delta-2026-11-13.json): acht geprüfte Dateien, RepositoryHEAD und MovySourcecommit identisch; Speicherdelta wegen WAL nicht als vollständig konsistent festgestellt.

## Grok: vollständiger gemeinsamer Projektzugriff

Aktueller Code, externe Frameworkquellen, Crates, Adapter, Plan und Berichte liegen auf main. [Wiedergefundene Referenzquellen und Kopierbelege](recovery-evidence/README.md) sind nun ebenfalls versioniert; das Manifest verknüpft Originale und veröffentlichte Kopien per SHA256. Historischen Code nicht ungeprüft ausführen. Repository ist PRIVATE: Grok benötigt autorisierten Repositoryzugriff; kein Schlüssel wird dafür in Dokumente geschrieben und die Sichtbarkeit wurde nicht geändert.

## Stand Plan v12.3 (16.11.2026)

Aktueller kanonischer Verifikationsbericht: [`docs/reports/v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json`](reports/v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json) (sowie [`v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json`](reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json)):
- **Lokale & VM-Wiederherstellung aus `Shadow1_FULL_BACKUP_20261030_PRE_REVERT` & `_SHADOW_VAULT_ARCHIVE_20261107`:** `34+` Artefakte wiederhergestellt (inkl. `external_frameworks/belobog` & `external_frameworks/movy`, `adapters/belobog`, `mcp_server.py` mit 15 Tools, ungekürzte `codex_cli_model_router_synthesis_artifact.json` [`10.076 B`] & `codex_model_router_8_couplings_specs.json` [`63.436 B`], `docs/70..72` und alle 18 fehlenden Funktionen/Structs in `rust_controller/src/*`). Cargo-Tests: lokal **`78/78`** (Root) + **`22/22`** (`crates_movy_adapted`) + **`143/143`** (`rust_controller`) = **`243/243` grün**; auf `shadow-control` **`146/146`** (`rust_controller`) + **`22/22`** + **`35/35`** = **`203/203` grün**.
- **In-Tree Movy v0.0.4 Crate-Integration (`/usr/local/bin/movy`, `125 MB`, `Hydrogen-2` `ce963e15`):** Alle 5 Ursachen direkt in den Upstream-Movy-Crates (`crates/movy` & `crates/movy-fuzz`) behoben und kompiliert: (1) `if false && self.graphql` $\to$ `if self.graphql` für `GraphQlDatabase::new_mystens`, (2) `std::fs::remove_file(&p)` auf `queue/` entfernt + Seed-Cap `128 -> 2048` (**`5.081` aktive Seeds** über 8 Queues erhalten), (3) Belobog `EvaluationMetrics` (`instructions_sum`, `seeds_counts`, `abort_seeds`, `crashes_count`, `cycle`) mit Live-Streaming nach `eval.jsonl`/`eval.json` alle 10 Zyklen (`x_oracle`: `77.496` `instructions_sum` bei Zyklus `79.530`; `suilend`: `79` Crashes; `triplet2`: `27` Crashes), (4) Zero-Panic `solver.rs` mit adaptivem 1s/5s Timeout, (5) `InfiniteLoopOracle` Backward-Branch-Check (`*target <= pc`) & 5-Venue `FlashWrapper`.
- **Graph-, Kùzu- & Orchestrator-Hydration (`Hydrogen-3` `e995fb1f`):** `movy_dual_solver_sync_orchestrator.py` übergibt alle **`280 + 10 = 290` On-Chain Object IDs** + `-g --graphql-deployment` (ohne `-f`); `shadow_unified_graph.sqlite3` konsolidiert alle 6 Knowdit-Protokoll-DBs (**`179` Contracts, `1.824` Functions, `3.253` Calls, `308` Structs**; Neo4j L3 **`9.751` Nodes / `17.402` Relationships**); `kuzu_db` & `kuzu_l2_db` halten **`12.436` `MoveFunctionNode`s**.
- **Live Crash-Replay & Multi-Framework-Beweis (`Hydrogen-3` `e995fb1f` & `Hydrogen-1` `96824026`):** `movy sui replay-seed --trace` verifiziert `cetus_clmm/output_latest/crashes/0.json` (`MoveAbort` `config::delete_fee_tier` Code `2`) und `deepbook/output_latest/crashes/0.json` (`MoveAbort` `pool::load_inner_mut` Code `12`) als `PRODUCTION_MAINNET_DEFI`; `Z3` & `cvc5` `4/4 sat` auf `dom_suilend_*.smt2`; `sui-prover` beweist Gegenbeispiel in `cetus_clmm::math_u256::checked_shlw` (`shift >= 256`) und `SUCCESS` auf DeepBook Solvency; `revela` (`33` Mainnet-Module `0` Fehler), `move-scanner` (`224` Findings, `84` Rule-8 gefiltert) und `skry` (`80 + 21` Findings).


## Ausführungspräzisierung Codex — aktuelles Shadow1 weiterentwickeln (16.11.2026)

Der aktuelle integrierte implementation_plan.md bleibt maßgeblich. Aktuelle Shadow1-Anpassungen erhalten; PRE_REVERT/November-Backups nur für belegte Funktionslücken vergleichen. Erledigte v11.6–v12.3-Arbeit bei passender Revision wiederverwenden. Keine pauschale Wiederherstellung oder erneute Agentenwelle.

Vor weiterer Umsetzung den Abschnitt self_framework_control_audit im [eigenen Code-/VM-Prüfbericht](reports/architecture-platform-review-2026-11-16-codex.json) gezielt lesen. P0: laufendes Controller-Binary unterscheidet sich vom installierten Binary; zwei VM-Quellbäume unterscheiden sich. Build, Quellhash, getestetes Artefakt und aktiven Prozess vor einer Gesamtabnahme eindeutig verbinden. Kein blinder Neustart.

Framework-Reihenfolge: aktuelle external_frameworks + VM-upstream_frameworks nach Fähigkeit/Revision abgleichen; native Movy-APIs und CLI-Verträge bestimmen; vorhandene Root-Crates/Python/Memory nur bei belegtem Aufrufpfad verbinden. Je Fähigkeit Eingang, Aufrufer, nativer Backendaufruf, Ausgang, Speicher/Feedback und Nachweis festhalten. Prover-Zielbindung/Mock-Fallback, erfundene Coverage und erster-.mv-only-Revela-Pfad sind konkrete Restprüfpunkte, keine Aufforderung zur Neuimplementierung aller Frameworks.

Ausgeschlossen bleiben shadow_stage3_to_5_verifier.py, launch_high_capacity_cluster.sh, launch_verified_master_cluster.py und belobog_to_z3_closed_loop_bridge.py (REALE ARCHITEKTUR.md470/479; Plan1790; v12.3-JSON). Historische Startskripte nicht zur aktiven Steuerung übernehmen. Flags nur anhand konkreter Checkout-/CLI-Version; Backendwechsel nur mit expliziter Begründung.

Plattformen: GitHub ist gemeinsame Codequelle; Codespaces reproduzierbarer Devcontainer (CLI-Scope noch zu klären); DevOps W1–W6 für Zuständigkeit/Integration/JUnit/Artefakte; GitLab nur mit überprüftem Import/Runner-Zusatznutzen und gemeinsamem Quellstand. Ein Build pro bekanntem Quellbundle/Workspace, keine Abnahme während konkurrierender Quelländerungen. Der bereits aktive Ops-Agent/Exporter wird auf tatsächliche Logpfade und aktuelle Cloud-Ingestion geprüft, statt eine weitere Monitoringplattform aufzubauen.

Rückmeldung pro Paket: task_id, owner, revision/source_digest, completed_reused, remaining_gap, changed_paths, input/output_contract, test_run/artifact, deployed_binary_hash, running_exe_hash, blocker, next_action, usage (falls gemessen). Kurzer Delta-Bericht; Vollprotokolle dauerhaft im Projekt/Artefaktspeicher. Kein Erfolg allein aus Prozesszahl, Datei-/Cachegröße, SAT oder MoveAbort ableiten.


## Hintergrundausführung autorisiert — 17.11.2026

OpenClaw shadow-coordinator übernimmt verbleibende Umsetzung und gezielte Unit-/Funktionstests gemäß aktuellem Plan inklusive §31.6. Zuerst vorhandene Paket2/3-Aufträge und Claims abgleichen, keine parallelen zweiten Writer. Ausschließlich CLI/API, keine Maus-/Tastatur-/TUI-/Fenstersteuerung. Bestehende aktuelle Shadow1-Anpassungen bleiben Grundlage; Backups nur für belegte Lücken. Quelle, Tests, installiertes und laufendes Binary gemeinsam belegen. Keine zweite Migration, ausgeschlossenen Legacy-Helfer, Datenresets oder neuen Cluster. Ergebnis nach docs/reports/background-execution-2026-11-17.json; Fortschritt in bestehenden Dateien. Cloudzugang/Jobstatus und echte Abnahme nicht erfinden.


**Nutzerpräzisierung 17.11.2026:** Verbleibenden Implementierungsplan v13 Kapitel1–31 tatsächlich mit parallelen Spezialisten ausführen. §31.6 ist Abnahme-/Vorrangregel, keine Einschränkung auf erneute Dokumentenprüfung. Bestehende Paket2/3-Jobs zuerst übernehmen; Framework-/Movy-, Graph/Memory/Python- und Testpakete nach Dateizuständigkeit trennen. Gemeinsamen Build erst auf eingefrorenem Quellstand, VM-Cutover nach Tests. Hintergrundauftrag/OpenClaw-Session068e20f7-cb55-4e3b-9258-e6bce00abe95; keine Maus-/Fenstersteuerung.


**Aktuell verbindlich — v13-Ausführung / ARGON führt (17.11.2026):** Nutzer hebt frühere Beschränkung auf reine Plan-/Abnahmerückmeldung auf. ARGON koordiniert tatsächliche verbleibende Implementierung, parallele Spezialisten, Unit-/reale Funktionstests und read-only Live-Ops-Diagnose. OpenClaw-Koordination/deren zwei bestätigte Worker werden anhand background-execution-2026-11-17.json integriert; keine doppelten Writer. Neue Rolle liest geltende agent.md/AGENTS einmal, danach begrenzte Aufgaben statt erneuter Gesamt-Audits. §31.6 und alle vier Legacy-Ausschlüsse gelten weiterhin. Schritte mit IDs, Revisionen, Nachweisen und Blockern fortschreiben.


**Stand 17.11.2026 (Commit `9d21b5467560d46954a8bb5ce776e1d1e6aee776` & v13-Abschluss):** Code/Adapter/Knowledge-Stores/Reports sind auf `main` gepusht und per GitHub Actions `CI` (`44019884905`), `frameworks-smoke` (`44019884911`) und Azure DevOps `shadow-ci-github` Build `10` (`20261117.3`) grün verifiziert; auf `shadow-control` laufen `8/8` Systemd-Units (`PID 1853005`, `273ab345...`), `10` aktive `movy`-Prozesse (`300d8ec5...`), Neo4j/Kùzu/BigQuery/Spanner/SQLite (`7.396` `sophia_episodes`, `67.866` BQ-Vektoren, `1.689` Spanner-Docs). `full_loop_accepted` bleibt `false`, bis der Live-Daemon echte `WITNESS_CONFIRMED`-Episoden samt Negativkontrolle erzeugt; `W1` bleibt unberührt bei GitHub Copilot. Details in `docs/progress.json`, `docs/coordination.json`, `docs/coordination.json` und den 6 Berichten unter `docs/reports/*-2026-11-17.json`.

