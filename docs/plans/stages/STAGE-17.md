# Stufe 17 (`PKG-74`): Capability-Recovery, Durchfluss-Wiederherstellung, Filter-Korrektur, AST/CPG-Schließung & E2-Zeugenfamilien

- **Referenz-Architektur:** `shadow1_full_architecture_master_plan.md` (`§31–§35`), modulare Kapitel [`docs/plans/sections/README.md`](../sections/README.md) (`CAP32–CAP37`), `docs/reports/2026-12-06-capability-recovery-audit.md` & `implementation_plan.md`.
- **Status:** **in Arbeit**
- **Schutz- & Qualitätsgesetze (`F-27`/`F-28`, `E1–E3`, SonarQube `0` Issues):** `bound_local_crates_count() == 28` + `pub mod monitor;`; `0` `swarm(action="kill")`; `0` Sammel-Mentions; `0` DB-Resets; `0` Mainnet-Tx (strikt lokale Forks `:9002/:9005`); SonarQube PR `#3` bleibt `[✓ Passed]`.

---

## 1. Ausgangslage & Zielsetzung (Capability-Recovery nach Audit 2026-12-06)

Das Read-Only-Audit vom 2026-12-06 ergab: Die Systemarchitektur (Movy v0.0.4 mit 10 Crates, 28 Controller-Crates, Kùzu/Neo4j, Leontief, UCB) ist weitgehend vollständig, jedoch ist der **Durchfluss zur E2-Verifikation blockiert** (`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`).

Hauptursachen:
1. **Filter-Überblockierung:** Stumme Verwerfungen in `search_space_4d.rs` und pauschale Blacklists in `mission_filter.rs` droppen legitime DeFi-Module (`cetusclmm::acl`, `deepbook::constants`, `deepbook::utils`, `cetusclmm::factory`).
2. **AST-Bruch:** `tree-sitter-move` S-Expressions brechen bei Glied 4/6 ab und werden nicht in `kuzu_cpg.db` persistiert.
3. **Zeugenfamilien-Inkonsistenz:** Fehlende Binaries (`move-scanner`), unvollständige Aliase (`Knowdit_Semantics`) und Scheduler-Inkonsistenzen blockieren das 2-Zeugen-Gating.

Ziel von `PKG-74` ist die **Wiederherstellung des Durchflusses („Durchfluss statt Neubau“)**, um reale Kandidaten bis Gate B/C/D zu führen.

---

## 2. Arbeitspakete & Detaillierte Ziele

### B1–B5: Filter-Korrektur & Belobog/Concolic-Bereinigung
- **B1 (Kontextueller Modulfilter):** `REJECTED_EXACT_MODULES` (`acl`, `constants`, `utils`, `factory`) in `mission_filter.rs` strikt auf Core-Systempakete (`0x1..0x8`) beschränken. Für verifizierte Produktions-DeFi-Pakete (`VERIFIED_DEFI_PROTOCOL_TOKENS`) werden diese Module freigegeben.
- **B2 (Fixture-Token-Bereinigung):** Entfernen der Belobog-Fixture-Tokens (`overflow`, `variant`, `precision_loss`, `transfer_vector`, `mole_oracle`) aus `REJECTED_PACKAGE_TOKENS`, um legitime Move-Module mit diesen Namensbestandteilen nicht pauschal zu sperren.
- **B3 (Telemetrie statt Silent Drop):** Ersetzen des stummen `continue;` in `search_space_4d.rs:1391-1393, 1640-1642` durch `tracing::debug!(target, reason, "rejected_mission")` und Inkrementierung des Zählers `rejected_missions_total{reason}`.
- **B4 (Scheduler-Harmonisierung):** Bereinigen der Belobog-Strings in `scheduler.rs:1252` auf kanonisches `MovyConcolic`. Regel 9 bleibt unantastbar: Belobog ist niemals Zeuge (`result_schema.rs:227, 432`).
- **B5 (UCB-Reward-Audit & Regressionsschutz):** Sicherstellen, dass Timeouts, Unavailable-Tools, Mocks und ungrounded Runs strikt `reward = 0.0` erhalten (`0` positive Belohnung). Aktualisierung der Regressions-Suiten in `rust_controller/tests/v14_zero_mock_and_ucb_regressions.rs`.

### C1–C3: AST- & CPG-Integration (8-Glieder-Kette schließen)
- **C1 (tree-sitter AST Persistenz):** S-Expressions aus `tree-sitter-move` parsen und als typisierte `CpgNode` und `CpgVectorNode` in `kuzu_cpg.db` schreiben (Glieder 4 und 6 der Kaskade schließen).
- **C2 (CPG-Leser in Missionsauswahl):** Verbinden der persistierten CPG-Knoten als aktiver Leser in `search_space_4d.rs` / `invariant_synthesizer.rs` für erreichbarkeitsbasierte Defekt-Injektion.
- **C3 (CPG/CFG Exporter-Telemetrie):** Anbindung an `:9101`, sodass CPG/CFG-Tabellen reale Node- und Edge-Zahlen anstelle von 0 melden.

### D1–D2: Unabhängige Zeugenfamilien & Tool-Verfügbarkeit
- **D1 (MoveScanner & Skry Binaries):** MoveScanner und Skry mit gepinntem Commit/Hash und Lizenznachweis verankern; bei Fehlen sauberes Abfangen als `ToolUnavailable` statt unkontrolliertem Exit 127 (`ToolCrash`).
- **D2 (Knowdit-Alias):** Ergänzung des `Knowdit_Semantics`-Alias in `normalize_witness_tool_and_family`, damit Semantik-Funde eine eigene 1-Bit-Zeugenmaske erhalten und mit SMT/Fuzzing zu $\ge 2$ disjunkten Zeugenfamilien kombinierbar sind.

### E1–E3: Datenparität & Release-Corpus
- **E1 (373k Vektor-Corpus):** Aufnahme von `function_defect_eval_space_373740.jsonl.gz` in den kanonischen Azure-Release-Corpus (`/srv/shadow/prod/data/corpus/`).
- **E2 (Symlink- & Pfad-Reparatur):** Bereinigung der gebrochenen Symlinks (Live-Zählung 2026-12-06: **63**, siehe §4) und 58 veralteten GCP-Pfade in `Move.toml` unter `/srv/shadow/prod/move_targets` auf Azure.
- **E3 (State-Snapshots):** Bereitstellung und Prüfung von `checkpoint_full` und `shared_objects` im Azure-Laufzeitpfad.

### F1–F4: Infrastruktur- & Graph-Bereitschaft
- **F1 (Neo4j Auth):** Bereitstellung des Basic-Auth-Tokens für Neo4j (`192.168.178.41:7687`) durch den Owner zur Behebung des Fehlers `Unauthorized: missing key 'scheme'`.
- **F2 (Jetson Git-Parität):** Umstellung von `/home/or/shadow1` auf Orin (`192.168.178.36`) auf einen echten Git-Checkout mit Release-Priors.
- **F3 (OpenClaw Stabilität):** Laufende Überwachung von `:18790` (`shadow-foundry/gpt-6.2-astra` und `model-router`).
- **F4 (GCP-Migration):** Idempotente Vorbereitung via `scripts/cloud_migration/migrate_to_ersin_gcp.py` für den Owner-Login `ersin.basar@web.de`.

---

## 3. Akzeptanzkriterien (`G Acceptance`)

1. **E2-Beweiskandidat:** Mindestens $\ge 1$ valider `E2`-Kandidat auf lokalem Fork (`:9002` / `:9005`) mit $\ge 2$ unabhängigen Zeugen-Familien (z. B. `MovyConcolic` + `Z3_cvc5_SMT` oder `Skry_Datalog` + `MovyFuzz`) und erfolgreicher Patched-Negative-Control (`ZERO_LOSS_PASS` auf gepatchtem Bytecode).
2. **Regel-9-Integrität:** Belobog ist unter keinen Umständen Zeuge.
3. **Ehrlicher Negativbefund:** Sollte trotz Durchfluss-Wiederherstellung kein valider `E2`-Beweis entstehen, wird das Ergebnis ehrlich als `E2 = 0`, `E3 = 0`, `full_loop_accepted = false` dokumentiert — keine Scheinerfolge, keine Mock-Freigaben.
4. **Qualitäts-Gates:** CI, SonarQube PR `#3` `[✓ Passed]` und `check-protection` bleiben vollständig grün.

---

## 4. Laufbelege 2026-12-06 (read-only, keine Dienst-Neustarts, keine Datenänderung)

### 4.1 Azure `azureuser@40.90.237.97` – Inventar
| Prüfung | Befund |
| :--- | :--- |
| Aktiver Release | `/opt/shadow/current -> /mnt/shadow-stage/Shadow1_326bb815` (PKG-74 **nicht** deployt) |
| Zielbaum | `SHADOW_MOVE_TARGETS_DIR=/srv/shadow/ref/move_targets`; `87` reguläre `Move.toml`, **`63` defekte Links** (frühere Angabe 64 war Zählung ohne `-xtype`) |
| Defekte Link-Ziele | `20` -> `/mnt/disks/shadow-data/mainnet_defi_repos/protocol-interface/*`, `23` -> `/mnt/disks/shadow-data/mainnet_defi_repos/suilend/*`, `20` -> `/mnt/ro/heavy100/CodewissenStore/decompiled_sources/*` |
| Ursache | `/mnt/disks/shadow-data -> /srv/shadow/prod` (GCP-Pfad-Alias vorhanden), aber `mainnet_defi_repos` existiert dort nicht; `/mnt/ro/heavy100` existiert gar nicht (GCP-Read-only-Disk nicht migriert). Teilersatz vorhanden: `move_targets/{suilend,navi_prime}/decompiled_sources` |
| `checkpoint_full` | `/srv/shadow/ref/checkpoint_full` fehlt; auf `/srv`, `/mnt`, `/opt/shadow` (Tiefe 6) **keine** Kopie gefunden |
| CPG-Store | `/srv/shadow/prod/data/memory/kuzu_cpg.db` existiert (193 MB, zuletzt geschrieben 2026-12-06 04:29); Schema nicht geöffnet, um den Writer-Lock des laufenden Controllers nicht zu stören |
| Controller-Env | `SHADOW_MEMORY_DIR=/srv/shadow/prod/data/memory`, `SHADOW_TREE_SITTER_MOVE_SO=/opt/shadow/shared/grammars/move.so`, `SHADOW_GRAPH_BACKEND=arcadedb`, `SHADOW_MAX_MOVY_WORKERS=6`; kein `SHADOW_KUZU_CPG_DB_PATH` -> PKG-74-Writer löst über `kuzu_db_path.parent()/kuzu_cpg.db` korrekt auf |

**Nächster Schritt (Owner-Freigabe nötig):** `mainnet_defi_repos/{protocol-interface,suilend}` und `CodewissenStore/decompiled_sources` aus GCP-Snapshot/Bucket (Projekt `fatmabasar`/`silaeren2018`) nach `/srv/shadow/prod/` zurückholen; erst danach Canary-Deploy von PKG-74 (nur `shadow-rust-controller`, Backup `/usr/local/bin/shadow-rust-controller.bak-326bb815`, Readback der Drop-Telemetrie und `cpg_ast_fact_counts`).

### 4.2 GitHub CI
- `SHADOW Clean Index Gate` @ `199409b4`: **success**.
- `CI / python` war seit `b5cb227d` (2026-12-03) durchgehend rot, also **vor** PKG-74: `Path.is_file()` wirft unter Python 3.12 auf dem Runner `PermissionError` für den Suchpfad `/root/.dotnet/tools` in `RealFrameworkRunner.inspect_all_frameworks` (11 Tests). Fix: `OSError` beim Kandidatentest abfangen + Regressionstest `test_inspect_all_frameworks_tolerates_unreadable_search_prefix` (ohne Fix rot, mit Fix grün; die 11 betroffenen Testdateien lokal 66/66 grün).

### 4.3 Evidenzstand
`E2 = 0`, `E3 = 0`, `full_loop_accepted = false` – unverändert; Statusdateien bleiben bei `PKG-73`.

---

## 5. Verteilte Topologie: Laptop als einzige Brücke (Live-Prüfung 2026-12-06 06:50, read-only)

**Soll laut Owner und `rust_controller/src/cluster_coordinator.rs`:** Rust-Controller und Frameworks laufen auf der Azure-VM. Leontief/Atlas laufen auf Jetson und PC. Neo4j L3 läuft auf dem PC. Jetson und PC haben **nur interne LAN-IPs**; die VM bekommt keine externe Route. Die Verbindung läuft über den Laptop.

| Knoten | Adresse | erreichbar von Laptop `192.168.178.69` | erreichbar von Azure | Live-Befund |
| :--- | :--- | :---: | :---: | :--- |
| Azure-VM | `40.90.237.97` | ja (SSH) | — | Release `326bb815`; `SHADOW_GRAPH_BACKEND=arcadedb`; Bolt `127.0.0.1:7687` gehört zu **ArcadeDB** (java, lokal) |
| PC Neo4j L3 | `192.168.178.41:7687/:7474` | **ja** | **nein** | Neo4j ist nicht mit Azure verbunden |
| Jetson Orin | `192.168.178.36` | **ja** | **nein** | User-Timer `shadow-jetson-leontief.timer` (5 min), Backend `cuda_13_2_cusparse_fp64`, **Warp `cpu_fallback`**, Interpreter `/home/or/shadow1/.venv` → `/usr/bin/python3.12` (nicht der kanonische `shadow-gpu-current`) |

**Kausale Lücken (warum es nicht als Ganzes funktioniert):**
1. **Jetson-Leontief ist eine Insel.** Die Priors (`leontief_atlas_priors.{sbf,arrow,json}`, ~2,5 KB `.sbf`) landen nur in `/home/or/shadow1/data/memory/shadow_ipc`. Auf Azure liegt keine Jetson-Datei in `shadow_ipc`. Azure berechnet `leontief_prior` selbst (z. B. `0.1952` im `ClosedLoopReceipt`). Glied 7 „Leser“ fehlt also für den Jetson-Pfad.
2. **PC-Neo4j ist eine Insel.** Die Controller-Logzeile `[Sophia III + Cognee + Neo4j L3] … neo4j_updated=true` (`main.rs:6320`) meint die **lokale ArcadeDB** und nicht den PC-Neo4j. Das Etikett ist irreführend; es belegt keine Synchronisation mit `192.168.178.41`.
3. **Fehlende Brücke.** In `cluster_coordinator.rs:4` ist ein „Reverse SSH Tunnel“ vorgesehen, aber kein Tunnel ist aktiv. Ohne Laptop-Relay bleiben beide LAN-Knoten unerreichbar.

**Brücke (Owner-Freigabe nötig, weil sie Produktionseingaben ändert):**
- Neo4j: vom Laptop aus `ssh -N -R 127.0.0.1:17687:192.168.178.41:7687 azureuser@40.90.237.97` (bindet nur Loopback der VM, keine NSG/ACL-Änderung). Danach `NEO4J_URI=bolt://127.0.0.1:17687` nur nach Backend-Entscheidung (`arcadedb` vs. `neo4j`) setzen.
- Jetson-Priors: Laptop-Relay `scp` Jetson `shadow_ipc/leontief_atlas_priors.*` → Azure-Staging `/srv/shadow/prod/data/memory/shadow_ipc/jetson/` (nicht die Live-Datei), dann Leser-Abgleich gegen Azure-eigene Priors, bevor der Controller umgeschaltet wird.
- Der Laptop ist damit Single Point of Failure. Der Controller muss bei fehlender Brücke fail-soft auf die Azure-eigenen Priors zurückfallen (heutiges Verhalten).

## 6. Koordinationskonflikt mit dem Antigravity-Swarm `f89f7543` (Stand Board `#126`, 01:24)

- Antigravity hat einen eigenen Plan **„PKG-74..79“** dispatcht (`#123–#126`). Die Paketnummer **PKG-74 ist bereits vergeben** (Commits `a26444d5`, `199409b4`, `c6a2935f`). Antigravity-Pakete deshalb ab **PKG-75** führen oder als `PKG-74A/B` eindeutig von diesem Paket abgrenzen.
- Die uncommitteten Änderungen im Desktop-Worktree (`edge_memory/{sync_unified_multi_graph,kuzu_cpg_engine,live_graph_analytics_and_sheaf_mutator}.py`, `src/sui_audit_workflow/nonlinear_graph_engine.py` mit `solve_sparse_max_plus_tropical`, `scripts/ops/run_jetson_cuda_leontief_worker.py` u. a., 00:07–03:45) sind **Antigravity/Codex-WIP** und von Copilot weder committet noch verändert.
- Test-Zuordnung: `tests/test_nonlinear_graph_engine.py` + `tests/test_arcadedb_ladybug_leontief_closed_loop.py`: **sauberer HEAD `c6a2935f` 1 Fehler** (vorbestehend: `test_decoupled_verifier_search_parameters_529_priors_sheaf_and_contagion`), **mit WIP 3 Fehler** (zusätzlich `test_recompute_wiring_all_solvers_9_cols_3_timestamps_and_pgq_sinks`, `test_e2_zero_dollar_technical_finding_feeds_back_into_leontief_priors`: `priors_count 21 != 17`). Der WIP darf erst nach grünen Tests committet werden.
- Tropical Max-Plus: Im WIP ersetzt `solve_sparse_max_plus_tropical` die dichte `n×n`-Matrix (OOM bei n=12.458) durch eine O(n)-Vektorrelaxation; `compute_max_plus_h_hop_closure` blockt n>1024. **Aber** `sync_unified_multi_graph.py:6048` ruft weiterhin die dichte Variante auf. Dieser Aufrufer muss im selben Paket umgestellt werden.
- `PKG-76` (Azure-Symlink-Hydration) ist **nicht** ausgeführt: `/srv/shadow/prod/move_targets` ist unverändert der Link vom 28.11., und es gibt kein `.symlink_bak_pkg76`.

## 7. Live-Diagnose „Warum 0 Funde?“ (Azure, 2026-12-06 06:15–06:40 UTC, read-only)

**Methode:** `journalctl -u shadow-rust-controller` und `-u shadow-movy-orchestrator`, pro Kalendertag 2026-11-30 bis 2026-12-06 ausgezählt. Dazu RPC-/`sui client`-Probe des Forks und Codepfad `rust_controller/src/main.rs:4982-5170`. Kein Neustart, keine Datenänderung.

### 7.1 Was auf der VM real läuft
| Komponente | Live-Zustand |
| :--- | :--- |
| Dienste | `shadow-{arcadedb,movy-orchestrator,prometheus-exporter,rust-controller,sui-9002-bridge,sui-local-fork}` alle `active/running` |
| Controller-Binary | `/usr/local/bin/shadow-rust-controller` vom 2026-12-04 23:56, `--package /srv/shadow/ref/move_targets/deepbookv3`, `SHADOW_MAX_MOVY_WORKERS=6`, `SHADOW_ENABLE_PARITY_STORES=0` |
| Framework-Binaries | `movy`, `revela`, `move-scanner`, `skry`, `knowdit`, `sui`, `sui-prover`, `boogie`, `z3`, `cvc5` in `/usr/local/bin` vorhanden; `certoraSuiProver` fehlt (bleibt maskiert) |
| Arme pro Tag | Alle 9 Arme laufen (Knowdit, MoveScanner, PARALLAX, Revela, Movy Concolic/Fuzzer, Z3/cvc5, Prover, Skry); Orchestrator je Tag 200–520 `sat`, 130–350 Crashes |
| Wissen/Graph | `DomainKnowledge`-Treffer 1.300–1.900/Tag, `KuzuCache hints>0` 1.000–2.500/Tag – die Wissensschicht erreicht den Controller |

### 7.2 Tagesverlauf (Zählung aus dem Journal)
| Tag | `E2_technical=true` | `CounterexampleFound` | `accepted_bounty=true` | `Gate-A validated>0` | Bemerkung |
| :--- | ---: | ---: | ---: | ---: | :--- |
| 11-30 | 0 | 0 | 0 | 0 / 2.511 | Knowdit-lastig |
| 12-01 | 37 | 222 | 0 | 0 / 2.846 | |
| 12-02 | 93 | 242 | 0 | 0 / 2.507 | stärkster Tag |
| 12-03 | 0 | 0 | 0 | 0 / 2.372 | Einbruch: 2.240 `GUARDRAIL_BLOCKED` (`HOLD_GUARDRAIL_UNGROUNDED`), Releases `6594f6ef`/`d7021805` |
| 12-04 | 2 | 49 | 0 | 0 / 2.235 | 1.792 × MoveScanner dominiert den Bandit |
| 12-05 | 40 | 250 | 0 | 0 / 1.826 | nach Binary vom 12-04 23:56 wieder auf 12-01/02-Niveau; 913 `E1->E2 DisjointDispatch` |
| 12-06 (bis 06:15) | 13 | 68 | 0 | 0 / 473 | |

**Folgerung:** Das System liefert heute wieder dieselbe Klasse von Ergebnissen wie am 01./02.12. Auch damals entstand **kein** angenommener Fund: Alle `E2_technical=true` waren `TECHNICAL_WITNESS_SUB_THRESHOLD` mit `net extraction $0.00` und `patched_control=NOT_RUN`. Der Einbruch am 03./04.12. war eine Regression, die mit dem Binary vom 04.12. 23:56 behoben ist.

### 7.3 Kausale Ursachen für `E2=0` / `E3=0` (bestätigt)
1. **Der „Fork“ ist kein Mainnet-Fork.** `shadow-sui-local-fork` startet `sui start --network.config /srv/shadow/prod/sui_local_fork` (Genesis vom 28.11., 37 GB). Chain-ID **`2d126e0d`** (Mainnet: `35834a8a`). Der vom Controller benutzte DeepBook-Pool `0xe05dafb5…4407` ist dort `not found`; `0xdee9` existiert nur als Genesis-Systempaket v1. Jeder PARALLAX-Replay läuft also gegen leeren Zustand → `paths=0`, `$0.00` → `FORK_REPLAY_UNCONFIRMED` bzw. `GATE_C_NET_EXTRACTION_LOW`.
2. **Keine Objekt-Hydration.** An allen 7 Tagen hat jede Gate-A-Zeile `validated=0 objects_json=none checkpoint_root=/srv/shadow/ref/checkpoint_full`; das Verzeichnis existiert nicht. Die einzige Spur auf der VM sind `layer2_state_and_shared_objects.json` in alten Release-Archiven unter `/opt/shadow/releases/*/data.git_archive/`. Diese Datei wird nicht geladen. Zusätzlich `CHECKPOINT_DRIFT(receipt_cp=341905794 != fork_cp=339738000)`.
3. **Patched-Control ohne getrennte Kette.** `main.rs:5031-5049` startet die Patched-Control nur bei `witness_digests.len() >= 2 && gate_candidate_bcs.is_some()` und schickt sie an `http://127.0.0.1:9005`. Der „unpatched“-Lauf nutzt `SHADOW_PARALLAX_GRPC_URL=http://127.0.0.1:9002`; das ist jedoch nur `shadow-sui-9002-bridge` (TCP → `:9005`). Ungepatchte und gepatchte Seite treffen **dieselbe** Kette, und es gibt keine gepatchte Paketvariante. Dadurch bleibt `patched_control=NOT_RUN`, und `sql_e2_ready` (`main.rs:5147`) wird nie wahr.
4. **Verteilte Knoten getrennt** (siehe §5): Jetson-Leontief und PC-Neo4j liefern nichts an den Controller.

### 7.4 Was lokal existiert, aber auf der VM nicht geladen/gestartet ist
| Lokal / Plan | VM-Stand |
| :--- | :--- |
| 91 Mainnet-Shared-Objects (Plan §5.2, früher `/mnt/disks/shadow-data` auf GCP) | nicht vorhanden; `checkpoint_full` fehlt |
| Mainnet-Fork mit State (Plan „PARALLAX“) | lokale Genesis ohne DeFi-State |
| PKG-74-Commits `a26444d5`…`e073fa8c` (Filter, AST→CPG, UCB-Reward 0) | nicht deployt (Release `326bb815`) |
| `mainnet_defi_repos`, `heavy100/CodewissenStore` | 63 defekte Links (§4.1) |
| Jetson-Priors, PC-Neo4j | nicht erreichbar (§5) |
| Parity-Stores | per `SHADOW_ENABLE_PARITY_STORES=0` aus |

### 7.5 Wiederherstellungsreihenfolge (jeder Schritt braucht Owner-Freigabe, weil er Produktionseingaben ändert)
1. **State-Snapshot statt Genesis:** Shared Objects der Zielprotokolle zu einem festen Checkpoint als **lokalen Snapshot** materialisieren (aus GCP-Snapshot/Bucket `fatmabasar`/`silaeren2018` oder den archivierten `layer2_state_and_shared_objects.json`). Kein Mainnet-Write. Danach `checkpoint_full/shared_objects` befüllen, sodass Gate-A `validated>0` meldet.
2. **Zwei getrennte Fork-Instanzen:** `:9002` mit dem ungepatchten State, `:9005` mit der gepatchten Paketvariante (heute TCP-Brücke). Erst dann misst die Patched-Control etwas.
3. **PKG-74 per Canary deployen** (Backup des Binaries + Readback), danach PKG-76-Links reparieren.
4. **Abnahme:** ≥1 Kandidat mit 2 Familien, ungepatcht Delta > 0 und gepatcht `ZERO_LOSS_PASS` → `VERIFIED_E2`. Erst danach die Statusdateien ändern.

---

## 8. PKG-75 & PKG-76 Ausgeführt & Live Verifiziert (`2026-12-06`, `d37939dd` $\to$ `f69979fd`)

- **Umgesetzt & gepusht (`origin` + `gitlab`, Gate `Shadow1-PKG28C-Uebergabe`):** Multi-Offensive Sparse-Leontief (`O(n)` `solve_sparse_max_plus_tropical`, gewichtete Fn-Kanten, LTP/LTD-Trennung, persistentes Hedge, `kuzu_db`-Fallback `28.762` CPG-Zeilen), Safe-Rust P0-Fixes (`sui 1.84.2` `--offline`-Retry, `resolve_gate_a_shared_objects_dir()`, `AntiLoopCircuitBreaker`, `FiveWindowAccumulator`, `BitVectorProjection`), Jetson NVIDIA Warp `1.21.0.dev0` + `cuSPARSE` Domain-Gap-Worker, `17`-Protokoll-Exporter (`:9101`), `S8707`-Pfad-Guard. **CI:** GitHub `#47646529533` `4/4` grün, GitLab `#3160395356` `6/6` grün.
- **Azure `40.90.237.97` Live Cutover (`PKG-76`):** `/opt/shadow/current -> /mnt/shadow-stage/Shadow1_d37939dd`, Binary `586b2df3...` (Backup `.bak_326bb815_20261206` `8a86e3bd...`), `6/6` Dienste `active` (`NRestarts=0`), `6/6` Movy-Worker, `leontief_atlas_priors.arrow` = `1.806` Zeilen / `281` verschiedene Priors (live im Controller `0.0816` vs. `0.1949`), `kuzu_cpg_projection.arrow` = `28.762` Zeilen, `[Gate-A DOF]` = `validated=3 rejected=0`, defekte Symlinks `63 -> 9`.
- **Jetson & PC Topologie:** Jetson `192.168.178.36` Warp `1.21.0.dev0` (`196` Knoten, `check_snapshot.py == PASS`) live nach Azure `/dev/shm/shadow_ipc/jetson/` übertragen. PC `192.168.178.41` (`Neo4j 5.26.0` `:7474/:7687`, SSH `:22`) auf LAN offen; externe WAN-IP `195.14.216.165` von Azure aus geschlossen (`Timeout` auf `7687/7474/22`) → Kopplung über Laptop Reverse-SSH-Tunnel + Owner-`NEO4J_PASSWORD` / SSH-Key für `ff@192.168.178.41`.
- **Offen für `E2 > 0` / `E3 > 0`:** Getrennter ungepatchter Mainnet-State-Fork (`:9002`) vs. gepatchter Kontroll-Fork (`:9005`) statt Genesis `2d126e0d` + TCP-Bridge (`E2 = 0`, `E3 = 0`, `full_loop_accepted = false` unverändert).


---

## 9. PKG-78 Live-Rollout Fork 1.85.2 + Movy + Checkpoint-Angleichung (Azure, `2026-12-06` 16:30–16:51 UTC)

Ausgeführt mit Owner-Freigabe („alles voll auf der VM“). Jeder Schritt hat Backup und Readback. Kein Mainnet-Schreibzugriff, kein DB-Reset, keine Credential-Änderung. Evidenzklasse: **Betrieb/Diagnose**. `E2=0`, `E3=0`, `full_loop_accepted=false` bleiben unverändert.

| Schritt | Vorher | Nachher | Rollback |
|---|---|---|---|
| sui-fork (GCP-Build, sha256 `79ee8aaf…`, glibc 2.39) | `sui-fork-real` 1.81.0, Panik bei Protokoll 139 während Tx-Ausführung | `sui-fork 1.85.2-e36218779b8c` auf `:9002` und `:9005`, `NRestarts=0`, 0 Paniken | `/usr/local/bin/sui-fork-real.bak_1.81.0_20261206T1730`, Datenverzeichnisse `fork_stores/*.bak_1.81.0_20261206T1730` |
| Fork-Checkpoint | Forks 337017592, Movy und Pyth-Evidenz 341905794 (Versatz) | beide Forks auf **341905794**, neue Datenverzeichnisse `fork_stores/{unpatched_9002,control_9005}_cp341905794` per Drop-in `zzz-pkg78-checkpoint.conf` | Drop-in löschen; alte Datenverzeichnisse sind unverändert |
| Readback gRPC | — | `GetServiceInfo`: Chain `4btiuiMP…` mainnet; `GetObject` DeepBook-Pool `0xe05d…4407` → `grpc-status 0` (127 B) auf beiden Ports | — |
| Movy (GCP-Build PKG-78, sha256 `98aff07d…`, Exit-101-Fix) | `7dd159ee…` | `98aff07d…` | `/usr/local/bin/movy.bak_pkg72_20261206T1745` |
| Orchestrator-Drop-ins | Workers 4 vs. 6, GraphQL-Seiten 3 vs. 2 (Drossel gewann), RPC `:9005` | einzige Quelle `zzz-pkg78-unified.conf`: Workers 6, GraphQL-Seiten 8, `SHADOW_MOVY_RPC=:9002` (ungepatcht); `zz-graphql-throttle.conf` deaktiviert | `/etc/systemd/backup_20261206T1745/` |
| Wirkung | Movy-Exit 101, Fork-Panik | 6/6 Worker je ~88 % CPU, RSS ~0,3 GB, Last 9,2, RAM 56/62 GB frei, 0 Fork-Paniken | — |

**Damit ist widerlegt bzw. erledigt:** Die Aussage „`:9005` ist Genesis `2d126e0d`“ aus §7 gilt nicht mehr. Beide Forks liefern Mainnet-State auf dem gemeinsamen Checkpoint.

**Nächster Blocker (Code, nicht Betrieb):** Der Controller meldet weiterhin `[FullForkPtbVerifier] bcs_len=0 status=REJECTED_UNVERIFIED_FORK_REPLAY`. Die Seeds `corpus/sat_bcs_seed_autocombo_*.json` sind strukturiertes Movy-JSON (`sequence.inputs` mit `SharedObject`, `sequence.commands`). `ParallaxForkRunner::extract_movy_crash_ptb_bcs` (`rust_controller/src/parallax_fork.rs:671`) gibt dafür JSON-Bytes zurück, und `build_unsigned_bcs_transaction_data_v1_from_seed_json` (`main.rs:~5000`) erzeugt daraus kein BCS. Fix: Movy-`sequence` → `ProgrammableTransaction` → `TransactionData::V1` (unsigniert), mit Regressionstest auf genau dieses Seed-Format. Danach Controller-Neubau (GCP) und Rollout mit Backup.

**Weiterhin offen:**
- gepatchter Kontroll-Fork mit echtem Patch-Overlay (`:9005` ist derzeit nur ein zweiter ungepatchter State auf gleichem Checkpoint)
- `--objects`-Liste und hydrierter Snapshot (`movy_cli_objects_args.txt`, `hydrated_master_snapshot`)
- Solver meldet häufig `unknown` (Timeout/rlimit)
- Leontief-Live-Signale und Jetson → Azure-Übertragung
- Release `411e368e` ausrollen

> Hinweis: Die kanonische, aktuelle Fassung dieses Abschnitts steht in [CAP38 § 38.5](../sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md). STAGE-17 ist älter und hier nur als Verweis ergänzt.
