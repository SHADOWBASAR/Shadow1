# LOCAL STRATEGY — 14.11.2026 (Laptop DESKTOP-Q0JLIN8, `C:\Users\User\Desktop\Shadow1`, HEAD `e3134f0`)

Auftrag pt64u (+ Nachtrag t66: Cloud-Inventar). Ehrlich, konkret, kein neuer Mega-Plan.

## 0. Kurzantwort

| Frage | Antwort |
|---|---|
| Grok-Build-App gefunden? | **Ja, 2 ZIPs** in `Desktop\haki-sui-shadow\`: `DASHBOARD SYTEM .zip` (249 Dateien) und `testdashboard.zip` (339, inkl. `.vercel/output`). Grok-Build-Scaffold (Vite + TanStack Router + React, Paket `app-builder-workspace`, `VITE_AUTH_ENABLED=false`, keine DB). UI-Komponenten `spire/cockpit, causal, curvature, forecast, kernels, spine, canvas` = **Visualisierungs-UI mit Mock/App-Data-Layer**, **keine** Anbindung an Movy/Belobog/Kùzu/BQ. Dazu die Spezifikation `63_GROK_DASHBOARD_BOT_MASTER_SPEC_APIS_MCP_SSH_AND_STORAGE.md` (nur im Vault 07.11). Lauffähig: wahrscheinlich ja nach `npm ci && npm run dev` (Port 8080) — aber nur als Oberfläche. |
| Enterprise Deep Research oder App? | **Hybrid, aber mit klarer Rangfolge:** (1) Extraktion + Tests lokal/code-first, (2) Gemini Deep Research **nur als Quellen-Rechercheur** mit Datastore aus euren MDs, (3) **keine neue App** — das bestehende Lab-Dashboard (Box :8787) bzw. Grok-Build-UI erst anbinden, wenn es echte Gate-B-Ergebnisse zum Anzeigen gibt. |
| Erste 5 Aktionen | siehe §5 — alles Unit-/Movy-Tests, kein DevOps |

## 1. Das „Gold-in-Markdown“-Problem — Diagnose

- `docs/` hat **89 Dateien**, `00-MASTER-ARCHITECTURE-PLAN.md` allein **345 KB**, `implementation_plan.md` 61 KB, `70_*` 102 KB, `09_MOVY_20_*` 43 KB.
- Jede KI (Antigravity, Codex, Copilot, ich) hat daraus **neue Pläne** geschrieben (v8.0 → v10.1, 00-*, Synthesen). Die Docs zitieren sich gegenseitig; Behauptungen (z. B. „100 % Green Unit-Tests“, „5.000 PTBs/s“, „93,46 %“) wandern ungeprüft weiter.
- Ursache: **Es gibt keinen maschinenlesbaren Claim-Speicher.** Wissen bleibt Prosa, also wird es neu zusammengefasst statt getestet.

### Lösung: Claim-Extraktions-Pipeline (statt weiterer Pläne)

```
docs/*.md ──► extract_claims.py ──► claims.jsonl ──► Kùzu (Claim, Doc, Formula, Function, DefectClass, Test)
               (Regel + LLM)          │                     │
                                     ▼                     ▼
                            claim_status: untested │ test_passes │ test_fails │ contradicted
                                     ▲
                    pytest / cargo test / movy sui test / z3+cvc5  (Gate B)
```

1. **Extrahieren, nicht zusammenfassen.** Jede Zeile mit Zahl, Formel, Funktionsname, Pfad oder Defekt-ID wird ein Claim-Objekt: `{id, doc, line, text, kind: formula|function|path|metric|defect|invariant, refs:[code paths], value}`. Regex-Vorfilter (Formeln `$…$`, `` `fn` ``, `DOM-*`, Zahlen mit Einheit) + LLM nur zur Typisierung (Gemini Flash / Foundry GPT über OpenClaw-Router; strukturiertes JSON, Zeilennummer Pflicht → kein Halluzinieren ohne Quelle).
2. **In Kùzu laden** (kuzu ist im `.venv` vorhanden, 0.11.3 Schema `graph/load_kuzu_W.py` auf der Box). Kanten: `CLAIMS`, `REFERS_TO(Function)`, `CONTRADICTS`, `TESTED_BY`.
3. **Widersprüche automatisch finden:** gleiche Größe, andere Zahl (4096 vs 584640; E[T] 3,53 vs 4,12; 373.520 vs 373.740) → `CONTRADICTS`.
4. **Jeder Claim bekommt einen Test oder bleibt sichtbar „untested“.** Das Dashboard zeigt nur noch diese Tabelle: Claim → Test → Status.
5. **Cognee/Sophia erst danach:** Cognee `improve()` / Sophia-Negativ-Cache bekommen **Testergebnisse** als Feedback, nicht Prosa. (Achtung: `cognee` ist im lokalen `.venv` **nicht installiert**.)
6. Spanner/Spark: **nicht** für diesen Schritt. Datenmenge (~100 MD, einige 10k Claims) passt in Kùzu + SQLite. BigQuery bleibt kaltes Archiv; Dataproc/Spark erst bei > 10⁷ Zeilen (373.740 Eval-Raum ist BQ-Größe, nicht Spark-Größe).

## 2. Gold-Capabilities: behauptet, aber nicht an Tests gebunden (Auswahl 14)

| # | Capability (Quelle) | Stand | Test, der fehlt |
|---|---|---|---|
| 1 | Pyth-Hermes 4-Step-Pull-PTB vor Oracle-Zielen (doc 70 Kernaussage 5; Plan §3.2) | nicht implementiert; x_oracle 74–94 % CPU, 0 Crashes | Movy-Harness: Hermes-VAA → `update_price_feeds` → Ziel-Call, lokal |
| 2 | `FlashWrapper` 5 Venues (`movy_adapter_flash`) | dünner Adapter | `cargo test` mit Cetus/DeepBook Flash-Mock-Paketen + Hot-Potato-Rückzahlung |
| 3 | DOF-Baum-Exploration (`movy_adapter_dof`, DOM-BUCKET-DOF-ORPHAN-048) | nur Klasse in oracle_map | Move-Test: Bottle-Löschung mit verwaisten Kindern |
| 4 | 7-Artefakt-Compiler `property_spec` / `compile_all()` | `compile_all()` leer (Codex-Bericht) | Golden-Test: 1 Spec → 7 Artefakte, Byte-Vergleich |
| 5 | 9×9-Markov `S0..S8`, E[T|S0]=3,53 | Übergangsmatrix korrupt (Plan §2.2), `transition` erlaubt illegale Kanten | Rust-Unit: illegale Kante → Err; E[T] numerisch |
| 6 | Discounted-UCB1 γ=0,95, 15 % Exploration | 3 reale Bugs `scheduler.rs` (Plan §2.3) | Property-Test: Regret-Schranke, Cognee-Skala |
| 7 | Cognee-Penalty Δμ −0,15/−0,45 | Skalenbruch `scheduler.rs:500-513` vs `cognee_ecl_feedback.py` | Cross-Language-Test Rust↔Python gleicher Wert |
| 8 | Anti-FP R1–R8 / 10-Prädikat-Gate | Gate B auf Box funktioniert (4/4 Selbsttest); im Repo nicht als Test | `gate_b_selftest` nach `tests/` portieren |
| 9 | QF_BV256 `checked_shlw` Doppel-Defekt | SMT-Zeuge z3∧cvc5 sat (Box) | Regression in CI (z3 lokal **fehlt** als CLI, aber `z3` Python-Modul im venv da) |
| 10 | Bayes 2-Zeugen 61,36 % → 93,46 % | nur Formel | Unit: Posterior aus p0, Likelihoods; p0=1 % → 45 % |
| 11 | 4060 → 796 Triplets (80,39 % Noise-Cut) | BQ-Tabelle + Kùzu 796 Nodes | Reproduzierbarer Filter-Test: Input 4060 → exakt 796 |
| 12 | Kùzu Multi-Hop 180,5× vs Neo4j | Benchmarkzahl ohne Skript | Benchmark-Test mit festem Graph |
| 13 | Checkpoint-Objekt-Loader (Movy `--objects/--histories`) | fehlt; einziger Weg zu „Mainnet-Zustand“ | Movy-Test lädt exportierte Obligation/Pool aus Datei, offline |
| 14 | Version-Skew W2 / Upgrade-Bypass `query_d2_d5_c3_upgrade_bypass` | Cypher existiert archiviert, nicht angebunden | Kùzu-Query auf Fixture-Graph → erwartete Kandidaten |

## 3. Lokale Werkzeuge (Laptop, geprüft 14.11. 18:1x MEZ)

| Vorhanden | Fehlt |
|---|---|
| agy 1.4.7 (Antigravity), grok 1.0.77, gcloud + bq, az, Docker 29.8.2 (Context `desktop-linux`), cargo/rustc 1.99.1, node/npm, VS Code, gh, OpenClaw (`openclaw.ps1`, `~/.openclaw`), `.venv` Python 3.12.15 mit **kuzu, neo4j, z3, google.cloud, azure** | **movy** (nicht im PATH; nur 7 Adapter-Crates), **sui CLI**, **z3/cvc5 CLI**, boogie/sui-prover, **cognee**, codex-CLI, gemini-CLI |

Folge: Movy-Ausführung läuft heute auf **der Box** (`~/.local/bin/movy`, Regression 3/3) oder auf der VM — **nicht auf dem Laptop**. Laptop = Rust/Python-Unit-Tests, Claim-Extraktion, Kùzu. Movy lokal: über Docker (Linux-Container) oder WSL bauen.

## 4. Gemini Enterprise Deep Research vs. eigene App

**Fakten (Docs Google, Stand 10.11.2026):**
- Gemini Enterprise **Plus**: Deep Research **10 Läufe/Tag**, 75 GiB Index-Speicher (gepoolt), 200 Assistant-Anfragen/Tag, Notebooks, Custom Agents, $15 Antigravity-Credits/Monat.
- Deep Research grounded auf **indizierte App-Daten** (Datastores, Drive, GCS) + optional Web; liefert **zitierten Bericht**. API nur per Allowlist.
- Developer-Variante (Interactions API, `deep-research-preview-04-2026` / `deep-research-max-preview-04-2026`): Google Search, URL Context, **Code Execution, File Search, remote MCP-Server**; kein Structured Output / Function Calling.

**Wann was gewinnt (für ein Move/Sui-Bounty-Lab):**

| Aufgabe | Gewinner | Warum |
|---|---|---|
| Externe Recherche: neue Sui-/Move-Exploits, Audit-Reports, Protokoll-Upgrades, Pyth-/DOF-Doku | **Gemini Deep Research (Max)** | Web + Zitate, 10/Tag reicht, keine eigene Infra |
| Q&A über eure 89 MDs („wo steht die Markov-Matrix?“) | **Gemini Enterprise mit GCS-Datastore** (`shadow-knowledge-base-513712` ist schon ein MD-Bucket) oder NotebookLM-Enterprise | Suche + Zitate; aber nur Lesehilfe |
| Claim-Extraktion → Graph → Test | **Eigener Code (Python/Rust) lokal** | braucht Zeilennummern, Determinismus, Testbindung — Deep Research hat kein Structured Output |
| Beweis (Abort, Trace, Gegenprobe) | **Movy + z3/cvc5 + Gate B** | keine KI ersetzt Ausführung |
| Telemetrie/Übersicht | **bestehendes Lab-Dashboard** erweitern (Box :8787, server.js + kuzu_mirror) | Grok-Build-App ist nur UI ohne Backend; neue App = neues DevOps-Loch |

**Empfehlung:** Keine neue App jetzt. Grok-Build-UI-Komponenten (`causal`, `forecast`, `cockpit`) später als Frontend auf **eine** JSON-Datei `claims_status.json` + `gate_b_results.json` setzen — erst wenn ≥ 20 Claims Teststatus haben. Deep Research: 1–2 Läufe/Tag gezielt („Sui Move Pyth pull-oracle staleness exploits 2025–2026, mit Code-Referenzen“), Ergebnis-MD **in die Claim-Pipeline**, nicht in einen neuen Plan.

## 5. Erste 5 Aktionen auf DIESEM Laptop (diese Woche) — jede endet mit grünem/rotem Test

1. **`tools/claims/extract_claims.py` + `tests/test_claims_extract.py`** — Regex-Extraktor über `docs/00*`, `09_*`, `70_*`, `implementation_plan.md` → `artifacts/claims/claims.jsonl` (mit Datei+Zeile). Test: bekannte Claims (4060→796, E[T]=3,53, 93,46 %) werden gefunden; Widerspruch 3,53 vs 4,12 wird als `CONTRADICTS` markiert. Dann Load nach Kùzu (`.venv` hat kuzu). *Kein LLM nötig für v1.*
2. **Markov + UCB als Rust-Unit-Tests** (`rust_controller/src/scheduler_mmode.rs`, `scheduler.rs`): `cargo test` mit (a) illegale Kante `S0→S8` → Fehler, (b) E[T|S0] gegen dokumentierte Matrix, (c) Cognee-Penalty-Skala Rust == Python. Das sind die im Plan §2.2/§2.3 benannten **realen Bugs** — fixen, Test grün.
3. **Bayes-/Gate-B-Regel als Testsuite ins Repo**: `gate_b.py` + Selbsttest (Box `/workspace/lab/movy_pipeline/`) nach `Shadow1/tests/test_gate_b.py` portieren (Stempel `z3_verified`, `reproduced_on_fork`, `sui-prover HOLDS` → REJECT; SHLW-Evidenz → PASS) + Posterior-Test (p0=1 % → 45 %, p0=15 % → 93,46 %).
4. **SMT-Zeugen lokal in pytest**: `witness/shlw_v0_silent_wrap.smt2` und `deepbook_u128_overflow.smt2` mit dem `z3`-Python-Modul (im venv) als `tests/test_smt_witnesses.py` (sat) + Vacuity-Check (Negation sat, Vorbedingung erfüllbar). Damit sind die 4 FP-SMTs vom 13.11. als **erwartet-FP-Regression** gesichert.
5. **Movy lokal via Docker + Pyth-PTB-Harness**: Movy-Linux-Binary in einen Container (Docker Desktop ist da), `run_regression.sh` (3/3) dort reproduzieren, dann **eine** neue Harness: Pyth-Pull-Prefix (Hermes-VAA aus Fixture-Datei, kein Netz) → x_oracle/NAVI-Preis → Assert Staleness-Check. Offline-RPC-Stub (`local_rpc_stub.py`) erzwingen. Ergebnis durch Gate B.

Verteilung: Antigravity/Codex dürfen 1–4 coden (kleine, testbare PRs in Worktrees), **ich prüfe jeden PR gegen Test-Output**. Gemini Deep Research parallel: 1 Lauf zu Pyth-Pull-Fehlermustern auf Sui → speist Aktion 5.

## 6. Was wir NICHT tun

- **Kein neuer Master-/Implementation-Plan** (v10.1 reicht; Änderungen nur als Claim-Status).
- **Kein Public-RPC** (`fullnode.mainnet.sui.io`) für Fuzzing; nur Offline-Stub / Checkpoint-Export.
- **Keine PARALLAX-/Stempel-Beweise** (`reproduced_on_fork`, `z3_verified:true`, identische Posteriors). Nur Gate B.
- **Keine neue App / kein Spanner-/Dataproc-Ausbau** vor ≥ 20 getesteten Claims.
- Keine Cloud-Migration nebenbei (W1 gehört Copilot); keine VM-/Disk-Änderungen ohne explizites Go.
- Deep-Research-Berichte nicht als Wahrheit übernehmen — sie werden Claims mit Status `untested`.

## 7. Cloud-Inventar (t66) — nur lesend, 14.11.2026 ca. 18:15–18:45 MEZ

Rohdaten: `Shadow1\artifacts\gcloud_inventory_20261114\` (pro Projekt eine .txt). Skript: `scratch\gcloud_inventory_readonly*.ps1` (nur list/describe, Prompts aus, keine API-Aktivierung).

**Konten in gcloud:** `Ersin-basar@gmx.de`, `fatmabasar001@gmail.com`, `silaeren2018@protonmail.com` (aktiv) — `ersin@antifalsebounty.de` **Token abgelaufen** (braucht `gcloud auth login` interaktiv → `famous-analyzer-512614-f4` nicht geprüft). 21 Projekt-IDs sichtbar, davon **4 mit echtem Inhalt**:

| Projekt | Billing | Compute | Speicher / DBs |
|---|---|---|---|
| **shadow-9cd16-513712** (Fatma, Quelle) | an (01E48F) | **VM `instance-20261104-130247` RUNNING** (e2-custom 12 vCPU/96 GB, 250 GB pd-ssd); Disks: 3 Backup (30/35/30 GB) + **`shadow-heavy-data-recovered-20261111` 100 GB**; 6 Snapshots; 6 Custom Images (inkl. `img-belobog-worker1-data` 100 GB) | 9 Buckets (asi-arch-artifacts, asi-knowledge, disk-and-vm-backups, knowledge-base, 3× legacy, import_document, cloud-ai-platform); BQ `shadow_asi_arch` **105 Tabellen / 886.779 Zeilen / 406 MB** + `sui_security_graph`; **Spanner `shadow1` → DBs `shadow_unified_graph`, `cymbal`** |
| **shadow-511912** (Proton, Ziel laut `gcp-targets.json`) | an | **VM `shadow-control` RUNNING** (n2-custom 12 vCPU/96 GB) mit 5 Disks (Boot 250 GB + 3 Backup + heavy-data-recovered 100 GB); 10 Cutover-Snapshots (13.+14.11.) | 14 Buckets (Import-Kopien aller 513712-Buckets + `run-sources`, `videosjijo`); BQ: `shadow_asi_arch` (**75 Tab. / 91.611 Zeilen — unvollständig**), `*_from_513712_20261113`, `*_from_513712_20261114` (**vollständige Kopie, 105 Tab. / 886.779 Zeilen**); Spanner `shadow-spanner-free`; Artifact Registry `cloud-run-source-deploy` (131 MB), `shadow-workers` (leer) |
| **shadow-512715** (Proton) | an (01DFDE) | keine VM | 3 Buckets; BQ `shadow_asi_arch`; **Spanner `shadow-spanner` 100 PU → DB `shadow_state_db`** (kostet laufend!); Artifacts `cloud-run-source-deploy` (88 MB) |
| **shadow-9cd16** (alt) | an (0194D6) laut Proton-Sicht | (Scan lief noch) | 7 Buckets (asi-arch-artifacts, asi-knowledge, disk-and-vm-backups, knowledge-base, …); BQ `shadow_asi_arch`, `sui_security_graph` |
| Rest (apt-perception, cs-poc, google-mpf, gen-lang-client-×2, project-c3b3…, project-c51b…, ~10× „My First Project“) | meist aus | — | leer bzw. ohne Rechte; `project-c3b3…` nur Bucket `video3rrer` |

**Dataproc:** in keinem Projekt ein Cluster/Batch (europe-west3, us-central1, europe-west1).

### Was Antigravity (Plan v10.1) vermutlich NICHT sieht
1. **Plan zeigt auf `shadow-511912.shadow_asi_arch`** (§4.1, §5.5) — genau diese Projektion ist **unvollständig**: `function_defect_eval_space` (373.740) und `verified_bounties` fehlen, `autonomous_bqai_discovery_findings` hat **6** statt **405.312** Zeilen. Vollständig ist `shadow_asi_arch_from_513712_20261114`. → Jede BQ-Abfrage aus dem Plan läuft gegen ~10 % der Daten.
2. **Zwei 96-GB-VMs laufen parallel** (Quelle `instance-20261104-130247` + Ziel `shadow-control`) — doppelte Kosten; `source_shutdown_performed: false`.
3. **Drei Spanner-Instanzen** in drei Projekten (`shadow1`, `shadow-spanner-free`, `shadow-spanner` mit DB `shadow_state_db` 100 PU) — Plan kennt nur `ShadowUnifiedGraph`; `shadow-512715` taucht im Plan nicht auf.
4. **`shadow-heavy-data-recovered(-20261111)` 100 GB** existiert in beiden Projekten — Kandidat für die alten Belobog-/Movy-Daten (Gold-Seeds, Cache). Laut RECOVERY-PRIORITY „nicht blind mounten“ — Inhalt ungeprüft. **Das ist die wahrscheinlichste Quelle für „verlorenes“ Material**, nicht Git.
5. Image `img-belobog-worker1-data-20261103` (100 GB) — weitere Belobog-Datenquelle aus der Zeit vor dem 50-GB-Cache-Verlust.
6. Doku-Zahlen veraltet: doc 63 nennt `verified_invariants` = 38 Zeilen, real **52.165**.
7. `ersin@antifalsebounty.de` muss neu angemeldet werden, sonst bleibt die geplante Ersin-Runtime unsichtbar.

**Folgerung für die Strategie:** Für die Claim-Pipeline (§1) ist `shadow_asi_arch_from_513712_20261114` die BQ-Wahrheit; Spanner bleibt ungenutzt (Kostenquelle prüfen); vor jeder Recovery-Arbeit **zuerst** den 100-GB-Recovered-Disk read-only inventarisieren (auf `shadow-control`, wo er schon angehängt ist — Mount nur mit Go).
