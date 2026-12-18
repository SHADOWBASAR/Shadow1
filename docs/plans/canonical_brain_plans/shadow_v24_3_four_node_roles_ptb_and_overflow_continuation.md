# SHADOW v24.3 — Vier-Knoten-Rollen, PTB-Wirkung und gestufter Secondary-Overflow

Stand: 18.12.2026. Additive Fortsetzung, **kein Ersatz** für v19–v23.1, `implementation_plan.md` oder `docs/00-MASTER-ARCHITECTURE-PLAN.md`. Abnahme bleibt revisionsgebunden; historische grüne Builds und Prozessnamen werden nicht zu E2/E3 hochgestuft.

## 1. Quellenhierarchie – was ist wofür am detailliertesten?

| Quelle | Maßgebliche Stärke | Verwendung in v24.3 |
|---|---|---|
| v19 final + v21 Unification | 9-Ebenen-Kognition, Zero-JSON SHM, 8 Graphen, Leontief/Markov/UCB, 5 Knowledge-Stores | Datenfluss, Mathematik, Memory/Graph-Reader |
| v20 | sechs E2/E3-Blocker und achtstufiger Sicherheitsfluss | Fehlermodi und Anti-FP-Gates |
| v22/v22.1 | Hardware-/Rollen-Split, Multi-Node, Dual-Fork | Hostzuordnung und Port-/Forktrennung |
| v23/v23.1 | Multi-Role Movy und persistenter Lebenszyklus | GCP-Fleet, Backup/IPC, Queue-Offload |
| `implementation_plan.md` + CAP32–47 | Module, Crates, Framework-Handoffs, TGMS/TOKI, Tests | konkrete Caller/Writer/Reader/Abnahme |
| `00-MASTER` | unveränderte Gesamtreferenz | Navigation und historische Synthese, nicht umschreiben |
| datierte VM-Berichte | tatsächlich gebaute/ausgeführte Gastrevisionen | einzige Betriebswahrheit |

## 2. Verbindliche Rollenentscheidung

```mermaid
flowchart LR
  P["GCP Primary\n12 vCPU / 112 GiB\ngcp_primary_multirole"]
  A["Azure Heavy Verifier\n8 vCPU / 64 GiB\nazure_heavy_verifier"]
  S["GCP Secondary\n8 vCPU / 64 GiB\ngcp_secondary_hybrid"]
  J["Jetson Orin\nLeontief/Sheaf Priors"]

  P -->|"Crash/SMT/Validation Queues"| A
  A -->|"CPG/L2/Framework Verdict Bundles"| P
  P <-->|"Idempotent Overflow Queues"| S
  S -->|"Formal/Static receipts"| A
  J -->|"generation + SHA-bound priors"| A
  J -->|"same generation receipt"| P
```

### GCP Primary — kanonischer Movy-Hot-Node

Zielprofil `1+6+2+1+1+1`:

1. 1 Online/SSD-Hydrator mit RocksCachedStore,
2. 6 `movy sui fuzz`,
3. 2 `replay-seed -t` / `fuzz-one -t`,
4. 1 `sui static-analysis`,
5. 1 `analysis` für Call-/Type-Graph und `export-repo-info`,
6. 1 `trace-tx` / Sui-Test-Rolle.

Vor Aktivierung: laufende Offline-Erhaltungskopie muss `TRANSFER_EXIT=0`, `VERIFY_EXIT=0`, `TERMINAL=verified_copy` liefern; Original bleibt Rollback. Danach additive Pfadumschaltung, Binary-/Git-SHA, Prozesszahl, Reaping, RocksCache, coverage und Graph-Reader werden zurückgelesen. Kein Blindstart auf vollem Altvolume.

### Azure — Heavy Verification und Master-Graph, 0× `movy sui fuzz`

- Revela + V1→V2 Upgrade-Diff,
- MoveScanner sechs IR-Modi,
- Knowdit→Neo4j nur mit erreichbarem Endpoint und sekretfreiem Env-Vertrag,
- Skry deterministische Regeln + Facts/Cap-Graph,
- bis zu vier `sui-prover`/Boogie/Z3/cvc5 Worker nach CPU-/RAM-Messung,
- PARALLAX `:9002` unpatched und `:9006` patched control,
- additive CPG/L2-/Master-Graph-Verarbeitung.

Der UTF8-Controller-Fix `5a7df6fe` wurde isoliert mit 2/2 Tests und Release-Build geprüft und als begrenzter Canary installiert; Graph-Reader `9599d871` ist davon getrennt offen.

### GCP Secondary — Entscheidung: gestufter Hybrid-Overflow

Nicht unberührt lassen, aber **kein sofortiges 4+4**. Stufen:

| Stufe | Rollen | Eintritt | Abnahme vor nächster Stufe |
|---|---|---|---|
| S0 | bestehender Kernbetrieb | aktive 250-GB-Bootdisk, Kapazität, Prozesshash | keine Disk-/Servicefehler |
| S1 | 1 Movy + 1 Formal/Static | persistentes IPC, eindeutige Queue-Owner, gleiche Schema-Version | 30-min Stabilität, NRestarts=0, gebundener Queue-Receipt |
| S2 | 2 Movy + 2 Formal/Static | S1 plus Azure-Sync | CPU/RAM/Disk unter Budget, idempotente Deduplizierung |
| S3 | 4 Movy + 4 Formal/Static | S2 plus Reader→Next-Decision | keine Doppelverarbeitung, gleiche Generation, UCB-Wirkung belegt |

Die separate fast leere `pd-standard`-Disk unter `/mnt` wird nicht ohne eigenes Datenlayout-/Rollbackpaket benutzt. `/srv/shadow` liegt aktuell auf der erweiterten Bootdisk.

#### Secondary braucht mehr als 4+4 Prozesse

`build_gcp_secondary_hybrid_commands` (`scripts/movy_dual_solver_sync_orchestrator.py:1889+`) und `SHADOW_NODE_ROLE=gcp_secondary_hybrid` (`:1867-1881`, Auswahl `:2291-2294`) sind **vorhandene Codepfade**, aber noch kein auf der VM abgenommenes 4+4-Profil. Die `4× Formal/Static` sind ein separates Queue-/Worker-Ziel, nicht automatisch vier zusätzliche `movy`-Subcommands. Vor S1 müssen folgende Ketten gesondert lesbar sein:

| Sekundär-Glied | Quelle/Framework | notwendiger Reader-/Feedback-Beleg |
|---|---|---|
| Online Hydration | öffentliches Sui-gRPC, Checkpoint/Chain-ID, Paketbytecode und Objekte; Pyth Hermes/on-chain Preisobjekt | auth-bereinigte Endpoint-/Byte-SHA/Freshness/Exitcode; kein Dummy-VAA oder alter CP als Erfolg |
| Movy Dynamic | `fuzz`, `fuzz-one`, `replay-seed --trace` (TreeTracer/Concolic), RocksCachedStore, `coverage.lcov` | Seed-/Target-/Trace-/Coverage-ID und Child-Reaping; CPU allein zählt nicht |
| Movy Static/Analysis | `static-analysis`, `analysis call-graph/type-graph/export-repo-info`, `trace-tx/test` | Scratch-DB fail-closed ohne bestehende DB/WAL/SHM zu überschreiben; Schema, Generation, Graph-Reader |
| Formal/Static Overflow | SMT-Witnesses, Skry-/MoveScanner-Fakten, `sui-prover`/Boogie/Z3/cvc5 nur bei passend gebauter Linux-Binary/CLI | `job_id`/Paketdigest/Checkpoint, Verifier-Exit, deduplizierter Azure-ACK, kein leerer Verified-Targets-PASS |
| Hot Graph/Knowledge | Kùzu CPG/CFG/DFG und L2 W1..W11, Neo4j L3, DuckPGQ, Sophia III/Cognee, PUMA/Graphnosis, HDC; Jetson-Priors | deklarierter Tier-A/B-Reader je Struktur, Quell-SHA/Generation und gleiche Mission/Arm-ID bis zur nächsten UCB-Auswahl. Tier-C nur Cold-Parity, kein Hot-Path-Zwang |
| Cross-node IPC | `sync_smt_and_validation_queues_to_node2` (`:8636`, Caller `:9949`) + persistenter SSD-IPC | atomische Zustellung mit monotonic generation, idempotentem Queue-Key, Source-/Target-Receipt und Negativprobe für stale/mixed generation |

Der aktuelle Secondary-Betriebsreadback (250-GB-Bootdisk, Kernel-/Rust-/Movy-Teilbetrieb) belegt **S0**, nicht die obigen Reader- und Handoff-Ketten. Die vorhandene zusätzliche `/mnt`-Disk bleibt unangetastet. S1 darf nur einen disjunkten Movy- und Formal-Job mit denselben target-/package-/checkpointgebundenen Inputs ausführen; 30 Minuten stabile Prozesse ohne passende Output-/Reader-Receipts reichen nicht für S2. Ein `E2_TECHNICAL`-Label ist ohne zweite Zeugenfamilie und attestierte, wirklich gepatchte Nullverlustkontrolle unzulässig.

## 3. Was ein PTB-Job wirklich tut

```mermaid
flowchart LR
  PROD["Producer\nMovy crash / SMT witness / Rust target"]
  Q["ipc_validation_queue\njob_id + target + checkpoint"]
  SYN["ABI-/Object-aware PTB synthesis"]
  U[":9002 unpatched"]
  C[":9006 patched"]
  V["Verdict\nabort/gas/mutation/delta"]
  W["Queue writer\nstatus + evidence"]
  R["Reader by same job_id"]
  UCB["next UCB selection"]

  PROD --> Q --> SYN --> U & C --> V --> W --> R --> UCB
```

PTB-Jobs simulieren lokale Sui Programmable Transaction Blocks. Sie prüfen ABI-/Objektargumente, Ausführungsstatus, Abort, Gas, Objektmutationen und Balance-Deltas gegen eine Kontrollausführung. Sie senden keine Mainnet-Transaktion. Ein systemd-Exit 0 oder `execution_success_count>0` ist kein E2.

Aktueller Beleg: 48 gezielte Fixture-Tests bestanden. Der Azure-Job `4548210` simulierte 55 Kandidaten, 2 Ausführungserfolge, aber E2=0/E3=0. Nutzen: Getter, identische Fehler und unbrauchbare Kandidaten werden herausgefiltert. Offene Lücke: Runtime-Patch-Digest/Checkpoint des zweiten Forks und der jobidentische Python-Timer-Outcome→nächste-UCB-Reader sind nicht vollständig belegt.

## 4. Framework- und Graph-Wirkungskette

Jede produktive Aktivierung muss liefern:

1. Git-/Binary-/Frameworkrevision,
2. Quelle und Eingabe-Governance,
3. exakten Caller und CLI-Vertrag,
4. Exitcode und normalisiertes Ergebnis,
5. Writer-Pfad/DB-Tabelle/Generation,
6. Reader mit derselben Job-/Generations-ID,
7. beobachtete nächste Entscheidung,
8. unabhängige Anti-FP-Abnahme.

```mermaid
flowchart TD
  SRC["Move/Bytecode + Domain Knowledge"] --> CPG["CPG/L2/Neo4j/DuckPGQ"]
  CPG --> PRI["Leontief/Markov/UCB prior"]
  PRI --> FW["Movy/Revela/Skry/Scanner/Prover"]
  FW --> PTB["Dual-Fork PTB"]
  PTB --> GATE["TGMS + NonVacuity + patched control"]
  GATE -->|"not proven"| ZERO["Reward 0 / NOT_RUN"]
  GATE -->|"two witnesses + real control"| E2["E2 technical"]
  E2 --> NEXT["persist + next selection"]
  ZERO --> NEXT
```

## 5. Worktree- und Indexvertrag

Isolierter Integrationsworktree: `Shadow1-PTB-Integration-20261218`, Basis `d9979d17`.

- AST/Wiring-Index erneuert: 6.835 Symbolzeilen, 89 Call-Edges, 21 Dataflows.
- Der Index ist ein Suchkatalog, kein Laufzeitbeweis.
- Fehlende PTB-Producer→Reader-Kante bleibt als Gap markiert.
- `out/full_shadow1_symbols_and_schemas.json` und `.agents/mcp_config.json` sind lokal/Git-ignoriert; keine Cloud-/Gateway-Aktivierung behaupten.
- Sui-Prover-Projekteinstieg verweist auf die vorhandene gepinnte Upstream-Skillquelle; ein Skill-Link ist keine Prover-Ausführung.

## 6. Reihenfolge ab v24.3

1. Primary Offline-Kopie und Prüfsummen-Receipt abschließen.
2. Primary additiven Cutover mit Original-Rollback; erst danach Multi-Role Canary 1→6/2/1/1/1.
3. Azure UTF8-Canary stabil rücklesen; Reader separat mit nativer Linux-/Generationsprüfung.
4. Secondary S1 (1+1) aktivieren und 30 Minuten messen; dann S2/S3 nur nach Receipts.
5. Azure-Frameworks einzeln aktivieren und deren echte CLI-/Outputverträge zurücklesen.
6. CPG/L2 nur additiv skalieren, Kùzu/Neo4j direkt oder aus isoliertem Snapshot zählen.
7. Jetson-Prior mit aktueller Generation und Rust/UCB-Readerreceipt binden.
8. E2/E3 nur nach patched negative control, disjunkten Zeugen und jobidentischem Reader.

## 7. Live-Datenzufuhr: öffentliches Sui-gRPC, Pyth, Protokolle und Movy-Vollrollen

Die 1+6+2+1+1+1-Aufteilung ist nur dann funktional, wenn die Eingaben der Rollen denselben realen Paket-/Objekt-/Checkpoint-Bezug besitzen. Desktop-Quellanker bei Basis `d9979d17` (fremde Dirty-Diffs nicht übernommen):

| Zufluss / Funktion | Quell-Wiring | Gast- und Ergebnisnachweis vor Aktivierung |
|---|---|---|
| Öffentliches Sui-Fullnode-gRPC | `scripts/movy_dual_solver_sync_orchestrator.py:491` liest `SHADOW_SUI_GRPC_URL` mit `https://fullnode.mainnet.sui.io` als Fallback; `:3116` validiert `grpc_hydration_receipt.json`; `:8558` Hydration-Tick, aktiver Caller `:9914`. | Von GCP-Gast aus TLS/gRPC-Status, erreichter Checkpoint/Chain-ID, Objektbytes/BCS-/Paketdigest, Exitcode und datiertes Receipt; öffentlich lesen, **keine** Mainnet-Transaktion. Reine URL/Prozessname reicht nicht. |
| Pyth Preis-/VAA-Telemetrie | `:299-332` Real-Objekt-/Feed-IDs; `:590-861` Signed-VAA-/Hermes-/gRPC-Fallback mit Auth-/Unavailable-Status, Dummy-VAA abweisen. | Bei gleicher Chain/Checkpoint Preisobjekt-ID, Preiszeitstempel, Confidence und Signatur-/Bytebezug zurücklesen; 401/403/fehlende Feeds bleiben unavailable und Reward 0. Kein hartcodierter Preis als E3-Nachweis. |
| Reale Protokollziele | `:873+` Target-Paketdefinitionen, `:968+` Paketlisten; Auto-Hydration/ABI aus echten `package_digest,module,function`. | Für jedes freigegebene Target Paketbytecode/Version, Move-Funktion, Objektargumente und Genehmigung/Scope notieren; bei fehlender Kompatibilität `NOT_RUN`, nicht künstliche Funktionsnamen. |
| Movy TreeTracer/Concolic | `build_multi_role_movy_commands` `:1895-1960` plant `replay-seed --trace`, `fuzz-one`; Prozessinventur `:1121` erkennt die Subcommands. | PIDs je Rolle, Trace-Bytes und zum gleichen Seed/Paket gebundene Ausführung, Reaping/Exitcodes, keine Zombie- oder 0B-Graph-Scheinabnahme. |
| Movy statisch und Graphanalyse | `:1815` `analysis export-repo-info` nach SQLite; `:1895+` weitere Analyse-/Static-Rollen; read-only Adapter und Reader-Wiring Commits `00e46603`/`9599d871`. | SQLite Schema/PK/FK, Content-Hash, Generation und Reader-Receipt; CPG/L2/Neo4j-Writeback getrennt von reiner Datei-/DB-Größe. |
| RocksCachedStore/coverage | `external_frameworks/movy/crates/movy/src/sui/fuzz.rs:609-727` initialisiert/seedet optional `RocksCachedStore`, bei Fehler Fallback `CachedStore`. | Wirklich installiertes Movy-v0.0.4-Binary/Prozesshash, Cachepfad/Read-/Write-Rate, `coverage.lcov` nur mit zugeordnetem Target und Run; Fallback offen melden. |
| Azure/Secondary Sync | Python `sync_smt_and_validation_queues_to_node2` `:8611`, Caller `:9924`; Graphenvertrag CAP32; Secondary S1/S2/S3. | Je Job `job_id`, Source-/Target-Revision, Queue-WAL-Commit, Ack und deduplizierte Reader-ID; gleiche Graph-/Jetson-Generation bis UCB t+1. |

Die Graphen sind verschieden: Kùzu CPG/CFG/DFG und L2-Fakten, Neo4j Cross-Protocol, DuckPGQ gerichtete Sink-Distanz, Sophia-Episoden/Cognee-Feedback, PUMA/Graphnosis und 4096-Bit-HDC. CAP32 unterscheidet verpflichtenden Tier-A/B-Reader von kalten Tier-C-Paritätsspeichern. Kein Zwang, alle DBs synchron zu öffnen oder aus historischen Zählerwerten Funktion zu folgern. Für jede Struktur: Writer→Schema/Node-/Edge-Typ→Generation→Read-only Reader→Änderung der nächsten Entscheidung; keine Reset-/Delete-Operation.

**Aktuell nicht belegt:** öffentlicher gRPC-Call vom heutigen GCP-Primary nach dem Kapazitätsvorfall, aktuelles Pyth-Receipt, alle Movy-Rollen gleichzeitig, versionsgebundene Graphreader und bidirektionales Jetson-Prior→Rust/UCB. Deshalb keine Freigabe des vollen 1+6+2+1+1+1-Profils aus dieser Planergänzung.

## 8. Abnahmezustand

- Azure UTF8-Canary: technisch begrenzt bestanden; Reader offen.
- Secondary Kapazität/Kernbetrieb: belegt; Hybrid-Stufe S1 noch nicht abgenommen.
- Primary Datenkopie: laufend, Abschluss offen.
- PTB: Ausführung/Filterwirkung belegt, E2/E3 und nächste UCB-Wirkung offen.
- Movy Linux-CI-Sentinel: ENOSPC, kein nativer PASS.

`E2=0`, `E3=0`, `full_loop_accepted=false` bis die vollständige Wirkungskette revisionsgebunden vorliegt.
