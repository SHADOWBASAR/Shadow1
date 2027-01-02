# G0 CI-/Quality-Plan für den Kandidaten-Commit

**Stand:** 2026-12-30 22:54 CET
**Status:** PLAN / G0 OFFEN / kein Kandidaten-SHA akzeptiert
**Inventur:** `docs/reports/2026-12-30-g0-cloud-quality-inventory.json`
**Geltungsbereich:** isolierter Kandidaten-Checkout und VM2-CI; 0 Mainnet-TX, 0 DB-/Graph-Resets, 0 Deploy ohne separates GO.

## 1. Ausgangslage und harte Entscheidung

Der aktuelle Branch steht bei `8149e75c8671156eb037bdfd95bece5201c32b4e`, zwei PKG173-Commits über `origin/main=a749eb148a20746baa4735f9e6112b9c2d73b4f2`. Der Worktree hat **559 Status-Einträge** und ist kein Freeze. Der G0-Kandidat muss in einem isolierten Worktree aus `origin/main`, PKG173 und den geprüften T8-, ABI- und Datenmanifest-Fixes entstehen. Der vorhandene Dirty-Tree wird nicht pauschal übernommen.

**Aktuelles Ergebnis: G0 = OPEN/HOLD.** Weder der lokale HEAD noch ein grüner Lauf auf `a749eb14`, `0625aec3` oder einer älteren Revision ist ein G0-Nachweis. Alle Gates müssen auf denselben finalen `G0_SHA` zeigen.

## 2. Live-Baseline der Qualitätsplattformen

| Plattform | Live-Befund 2026-12-30 | G0-Bedeutung |
|---|---|---|
| Azure DevOps | Builds 18/17/16 auf `a749eb14` succeeded; Build 18 manuell, Pool `Default`; Agent `shadow-vm2-ersin5-ci` online, 5.282.0 | Pflichtgate erreichbar, aber nur nach erneutem Lauf auf `G0_SHA` |
| Azure DevOps MCP/REST | Identität nicht materialisiert; interaktive Browser-Anmeldung gefordert. `az pipelines` funktioniert | Externer Auth-Blocker für MCP/Timeline, nicht für die CLI-Buildabfrage |
| GitLab | Direkte MCP: Pipelines 3264985430 und 3264941173 auf `a749eb14` success, jeweils 10/10 Jobs success | Pflichtgate erreichbar; alter Erfolg zählt nicht für G0 |
| GitHub Actions | CI/Clean-Index/SSOT auf `a749eb14` failure: Account wegen Billing gesperrt | **EXTERNAL_BILLING_BLOCKER**, kein Codefehler, kein Test-Pass |
| CodeRabbit | CLI 1.20261221.1: US, Advanced Trial, Seat assigned; MCP listet Repo/PRs | Aktuell kein OAuth-Blocker; Kandidatenreview bleibt OFFEN |
| Sonar | CLI 1.13.1: Keychain für `sonarcloud.io/shadowbasar-1`; Projekt erwartet `sonarqube.us/shadowbasar`; Quality Gate nicht erreichbar, beide öffentlichen API-Proben 404 | Cloud-Gate extern blockiert; lokaler Secretscan bleibt Pflicht |
| Docker/Sonar MCP | Docker Desktop Linux Engine nicht erreichbar; `openclaw mcp probe` benötigte exklusiven Offline-State | Kein Docker-/MCP-Quality-Nachweis; kein Gateway-Stopp oder Config-Change |
| Azure Repos/GCM | `git ls-remote azure` erfolgreich; Refs sind älter als GitHub/HEAD | GCM-Lesen aktuell OK; Push ungeprüft und in dieser Aufgabe verboten |

Die GitLab-Security-Jobs `semgrep-sast`, `secret_detection`, `gemnasium-dependency_scanning` und `gemnasium-python-dependency_scanning` sind derzeit `allow_failure=true`. Für G0 müssen diese Jobs **einzeln** `success` sein; ein grüner Pipeline-Gesamtstatus allein genügt nicht.

## 3. Externe Blocker ohne Umgehung

1. **GitHub Billing:** Owner/Account-Admin muss die Billing-Sperre für `SHADOWBASAR` lösen. Keine Runner-Umgehung und keine Interpretation als Codefehler.
2. **Sonar OAuth/Projektbindung:** Die Keychain-Verbindung und die projektseitig erwartete Verbindung unterscheiden sich. Owner muss Projekt, Organisation, Region und Berechtigung auf eine Verbindung festlegen. Keine Token-/Config-Änderung durch diese Inventur.
3. **Sonar Docker/MCP:** Docker-Daemon durch den Dienstebesitzer starten bzw. die unterstützte WSL-/Container-Laufzeit bereitstellen. Der lokale `sonar analyze secrets`-Lauf benötigt Docker nicht und bleibt ein separates hartes Gate.
4. **Azure DevOps Identität:** Interaktive Materialisierung der Identität durch den berechtigten Nutzer. Die CLI kann bis dahin Buildstatus liefern; MCP/Timeline bleibt OFFEN.
5. **Azure Repos GCM:** Lesen funktioniert aktuell. Vor einem späteren autorisierten Mirror-Push ist GCM erneut nicht-interaktiv zu prüfen; Push-Readback auf `G0_SHA` ist Pflicht. Kein aktueller Leseblocker wird erfunden.
6. **CodeRabbit OAuth/Plan:** Aktuell funktionsfähig. Trial-/Plan-/OAuth-Status ist vor dem Kandidatenreview erneut zu prüfen; ein nicht vorhandener Blocker wird nicht behauptet.
7. **Azure Search/Foundry Auth:** Search-Datenebene liefert 401, Foundry Knowledge-Index-Liste timed out. Schreibberechtigung und Projektendpunkt müssen vor Reindex geklärt werden.

## 4. Verbindliche G0-Gates

### G0.1 — Freeze, Tree-Digest und Manifest

- Isolierter Worktree; finaler `G0_SHA` mit 40 Hex-Zeichen; `git status --porcelain` leer.
- Keine Scratch-, Dump-, Backup-, `.pkg*`- oder `%SystemDrive%`-Dateien; kein `git add -A`.
- `git diff --check` muss RC 0 liefern.
- `git rev-parse HEAD^{tree}` als terminaler Tree-Digest; Commit, Eltern, Branch und `origin/main`-Basis ins Manifest.
- Dateiliste und SHA-256 aller Kandidatendateien, Datenartefakte/Generationen, VM-Identitäten und erwartete Binaries ins Manifest.
- `python scripts/release/gitops_guard.py check-protection --root .` und `check-doc-integrity --root .`: RC 0; 28 gebundene Crates plus `pub mod monitor;` bleiben erhalten.
- Unabhängige Manifest-Review. F-28: keine DB-/Graph-/Korpus-/Evidenz-Resets.

**Nachweis:** `freeze-manifest.json`, Tree-Digest, Datei-/SHA-Liste, Reviewer-Signoff. Ohne finalen SHA startet kein Qualitätsgate.

### G0.2 — VM2-Identität und Isolation

Ziel für die native G0-/G1-Ausführung ist die Stabilisierungs-VM2 `20.84.49.17` (`shadow-vm2`, Subscription `f0378b3f-...`, vmId `ffd213ef-...`). Der ADO-Agent `shadow-vm2-ersin5-ci` ist online. EB-Replikation erfolgt erst nach den vorgesehenen späteren Gates und wird nicht mit diesem Lauf vermischt.

- Checkout: `/srv/shadow/staging/g0-<G0_SHA>/repo`.
- Vor jedem Lauf: öffentliche IP, IMDS-VM-ID, Subscription und `git rev-parse HEAD` protokollieren; HEAD muss exakt `G0_SHA` sein.
- Kein produktiver Movy-Start auf VM2, kein Daemon-/Service-Restart, keine produktive DB. Tests nutzen Scratch/temporäre Verzeichnisse bzw. frische DB-Kopien.
- Rust stable mit rustfmt/clippy, Python 3.12 und Z3 gemäß Pipeline installieren bzw. Versionen protokollieren.

### G0.3 — Rust auf VM2

Die folgenden Kommandos laufen im Kandidaten-Root; alle RCs und Logs werden mit `G0_SHA` abgelegt:

```bash
python3 scripts/indexing/build_system_index.py --strict-python
cargo fmt --all -- --check
cargo fmt --manifest-path rust_controller/Cargo.toml --all -- --check
cargo fmt --manifest-path external_frameworks/movy/Cargo.toml --all -- --check
cargo clippy --locked --workspace --all-targets -- -D warnings
cargo check --workspace --locked
cargo test --locked --workspace --all-targets
cargo test --locked -p shadow-campaign-controller -p shadow-validators
cargo check --locked --manifest-path rust_controller/Cargo.toml
cargo test --locked --manifest-path rust_controller/Cargo.toml --lib --bins --tests
cargo test --locked --workspace --manifest-path crates_movy_adapted/Cargo.toml
cargo test --locked --workspace --manifest-path external_frameworks/movy/Cargo.toml --all-targets
```

Zusätzlich, weil die aktuellen YAMLs diesen neuen Test noch nicht enthalten:

```bash
cargo test -j2 --locked --manifest-path rust_controller/Cargo.toml --test pkg175_t8_false_promotion_fix -- --nocapture
```

Erwartung für diesen Test: **4 passed / 0 failed**. Der vorhandene PKG175-Report belegt das nur für den damaligen Dirty-Stand, nicht für `G0_SHA`.

### G0.4 — Python, PKG173 und Graphen auf VM2

Zuerst fokussierte Contract-/Negativsuiten:

```bash
python -m pytest -q -p no:cacheprovider \
  tests/test_pkg133_movy_full_subcommand_pipeline.py \
  tests/test_anti_fp_gate_non_monetary_e2.py \
  tests/test_pkg161_cross_node_evidence_lanes.py \
  tests/test_pkg161_ipc_bus_schema_contract.py \
  tests/test_pkg161_persistent_ucb.py \
  tests/test_pkg162_pret8_fixes.py \
  tests/test_proactive_leontief_generation_contract.py \
  tests/test_telemetry_and_storage_resync.py \
  tests/test_pkg163_ci_security.py \
  tests/test_pkg165_t5_math.py \
  tests/test_movy_process_supervision.py \
  --junitxml=/srv/shadow/staging/g0-<G0_SHA>/focused-pytest.xml
```

Danach sind zwei Ergebnisse getrennt zu liefern:

1. die vollständige Offline-Auswahl aus `azure-pipelines.yml` (`Python.pytest`) mit JUnit und den dort dokumentierten fünf Ausschlüssen;
2. die vollständige Suite mit echtem RC:

```bash
python -m pytest -q -p no:cacheprovider --junitxml=/srv/shadow/staging/g0-<G0_SHA>/full-pytest.xml
```

Kein Fehlschlag wird durch nachträgliche `-k`-Filter versteckt. Umgebungsbedingte Skips/Failures werden einzeln mit Grund und Artefakt ausgewiesen; ein RC 1 bleibt ein rotes Gate.

Ladybug-/Graph-Parität zusätzlich commitgebunden:

```bash
python research/quality_atlas/graph_engine_parity_smoke.py kuzu
python research/quality_atlas/graph_engine_parity_smoke.py ladybug
python research/quality_atlas/graph_engine_parity_smoke.py arcadedb
python -m pytest -q -p no:cacheprovider \
  tests/test_pkg160_ladybug_graph_depth.py \
  tests/test_pkg160_ladybug_regressions.py \
  tests/test_pkg160_ladybug_single_writer.py \
  tests/test_arcadedb_ladybug_leontief_closed_loop.py
```

### G0.5 — T8-, Cross-Node-, Generation-, Pfad- und ABI-Abnahme

- **T8:** fehlende Attestation, `e2_gate_eligible=false`, Checkpoint-Mismatch, leeres Compiled-Patch, falsche Zielbindung, gRPC-Fehler und `vm_success_no_effects` erzeugen 0 Positiveffekte/0 `VERIFIED_E2`. Ein echter target-bound Patched-Control ist der positive Gegenfall.
- **Isolierter T8-Zyklus:** frische Kopie der IPC-DB; reale Kalibrations-Attestation; 0 False Promotions. Produktions-DB und laufende Daemons bleiben unangetastet.
- **Cross-Node:** identische `run_id` wird höchstens einmal konsumiert; Retry erzeugt keinen Doppelreward; Writer→Reader→Effect ist auf VM2 sichtbar.
- **Generation:** Mismatch blockt UCB; exakt gleiche Generation erlaubt sie; `missing` ist nicht `measured_zero`.
- **Pfade:** jede getestete Unit liest ausschließlich die kanonischen Daten-/IPC-Pfade.
- **ABI:** primitive und objektgebundene Seeds werden zugelassen **und tatsächlich ausgeführt**; Seed-Drop ist ein Fehler. Der alte T1c-Livebericht (720 Seeds, Coverage 33→63) ist nur historische E1-Evidenz.

**T1C-TESTGAP ALS OFFLINE-VERTRAG GESCHLOSSEN:** `tests/test_pkg175_t1c_abi_seed_contracts.py` ist jetzt Teil des Kandidaten und testet den realen Python-Injektor: strikte ABI-Grenzen, Witness-Admission, exakte Seed-/Call-Bindung, deterministische Queue-/Corpus-/IPC-/`fuzz_out_dir`-Reader unter `tmp_path`, Schreibfehler und einen fail-closed Objekt-ABI-Negativfall ohne `xfail`. Coordinator-Readback am 2026-12-30: **84 passed in 12.85s, Exit 0** für dieses Harness plus `tests/test_g0_cross_node_contracts.py`. Der verbindliche VM2-Ubuntu-Lauf auf dem finalen Commit bleibt G1; Objekt-ABI-Multi-Hop ist weiterhin nicht implementiert und wird nicht als abgedeckt behauptet.

### G0.6 — Secrets, CodeRabbit und Sonar

Reihenfolge ist verbindlich:

1. `sonar analyze secrets <alle geänderten Dateien aus dem Manifest>`: **0 Findings**.
2. Erst danach `coderabbit review --agent --committed --base-commit a749eb148a20746baa4735f9e6112b9c2d73b4f2` im Kandidaten-Checkout.
3. NDJSON/Review-Receipt auf `G0_SHA` speichern: 0 ungelöste Critical/Major, alle übrigen Befunde triagiert; keine akzeptierte False-Promotion-/Secret-/Auth-Schwächung.
4. Sonar Cloud Quality Gate nur nach nachgewiesener korrekter Projektverbindung und auf `G0_SHA`. Aktuell ist es **BLOCKED**, nicht `PASSED`. Der lokale Secretscan ist davon unabhängig und bleibt Pflicht.

### G0.7 — Commitgleiche Cloud-CI

- **GitLab Pflicht:** neue Pipeline auf `G0_SHA`; alle sechs harten Jobs plus die vier derzeit `allow_failure=true` markierten Security-/Dependency-Jobs einzeln `success`.
- **Azure DevOps Pflicht:** Pipeline 1 mit `agentPool=Default` auf dem Kandidaten-Branch ausführen; anschließend `sourceVersion == G0_SHA`, `result=succeeded`, Pool `Default`, Rust-/Python-/Infra-/Report-Artefakte und JUnit prüfen. Der manuelle Aufruf erfolgt erst nach dem autorisierten Push des Kandidaten.
- **GitHub:** Billing-Blocker als `EXTERNAL_BLOCKED` dokumentieren; keine künstliche Grünmarkierung.
- **Azure Repos:** nach erfolgreichem GCM-/Push-Readback muss der Ziel-Ref exakt `G0_SHA` zeigen. Der aktuelle Mirror ist älter und kein Nachweis.
- Die aktuellen YAMLs enthalten weder `pkg175_t8_false_promotion_fix` noch den PKG133-Python-Test in ihrer Auswahl. Die Supplemental-Tests aus G0.3/G0.4 sind daher auch dann separat zu protokollieren, wenn GitLab und ADO grün sind.

### G0.8 — Unabhängige Abnahme

Ein Reviewer ohne Schreibzugriff prüft Manifest, Tree-Digest, alle RCs, JUnit, CodeRabbit, Secretscan, CI-SHAs und die Negativtests. `E2=0`, `E3=0`, `full_loop_accepted=false` bleiben unverändert. Kein Deploy, Reindex oder Produktivstart wird aus CI-Grün abgeleitet.

## 5. AI Search und Cosmos nach G0

### 5.1 Verbindliche Vorbedingungen

1. Finaler `G0_SHA`, sauberer Checkout und unabhängige G0-Abnahme.
2. `python scripts/indexing/check_index_source_parity.py --root . --index docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` muss RC 0 liefern. Der aktuelle Index (`56d5a0b3`, dirty) erfüllt das nicht.
3. Der AST-Index wird im Freeze-Prozess aus einem sauberen Code-Freeze erzeugt und in einem nachfolgenden Index-/SSOT-Commit versioniert; die Quellparität muss auf dem finalen SHA weiterhin bestehen. Kein nachträgliches stillschweigendes Überschreiben des geprüften Index.
4. Search-Schreibberechtigung ist mit Entra ID nachzuweisen; die aktuelle 401-Lage ist ein Blocker.
5. **REINDEX-BLOCK-01:** `index_shadow_to_foundry_iq_and_cosmos.py` enthält alte Default-Subscription/Tenant-Werte und einen hartcodierten `decision-2026-12-29-cloud-fabric-ersin3`-Datensatz mit Ersin3-Titel. Explizite Parameter korrigieren die Defaults, aber nicht diesen Metadatensatz. Vor produktivem Cosmos-Schreiben muss die Provenienz neutral bzw. auf G0/Ersin5 korrigiert und getestet werden.
6. Das live gefundene Foundry-Projekt heißt `shadow-hk-proj`; das Konfigurationsfeld `shadow-prod-proj` ist abweichend. Für projektbezogene Foundry-Abfragen ist diese Abweichung zuerst zu klären.

### 5.2 Dry-Run und Manifest

Nach den Vorbedingungen, mit Receipt außerhalb des Repos:

```bash
python scripts/indexing/index_shadow_to_foundry_iq_and_cosmos.py \
  --repo-root /srv/shadow/staging/g0-<G0_SHA>/repo \
  --search-endpoint https://aisearchshadowhkchd3hcrbvel3u.search.windows.net \
  --index-name shadow1-docs-code-iq \
  --cosmos-endpoint https://cosmosshadowhkchd3hcrbvel3u.documents.azure.com:443/ \
  --cosmos-db shadow-memory \
  --subscription-id f0378b3f-2882-43e9-97ee-c07cd45d0ae6 \
  --resource-group rg-shadow-prod \
  --tenant-id fa8d125a-ecdd-4f88-abd4-377aa1a76090 \
  --dry-run \
  --receipt-out /srv/shadow/staging/g0-<G0_SHA>/reindex-dry-run.json
```

Prüfen: `git_commit=G0_SHA`, Dokument-/Kindzahlen, Content-SHA-Stichproben, 16-MiB-Korpusgrenze und erwartete Container. Der Dry-Run ist noch kein Cloud-Nachweis.

### 5.3 Produktiver Reindex — nur mit separater Freigabe

Derselbe Aufruf **ohne** `--dry-run`, mit neuem Receipt `reindex-live.json`, wird erst nach ausdrücklicher Owner-Freigabe ausgeführt. In dieser Aufgabe wurde er nicht ausgeführt.

- AI Search: Upsert in `shadow1-docs-code-iq`; deterministic Content-SHA-IDs; `live_document_count` und Sample-Hits im Receipt.
- Cosmos: nur `code_symbols`, `progress` und `decisions` werden vom vorhandenen Indexer geschrieben. `verified_findings` und `sessions` bleiben unverändert.
- Kein Index-/DB-Reset und keine Löschung alter Revisionen. Alte Dokumente bleiben Historie; Abnahme und Reader-Queries filtern auf `G0_SHA`. Fehlende Lösch-/Tombstone-Semantik wird nicht durch einen Reset ersetzt.

### 5.4 Readback

- `shadow1_foundry_lookup`: eindeutige neue Quelle bzw. `G0_SHA` suchen; jede Stichprobe muss `git_commit=G0_SHA` und den manifestgleichen `content_sha256` liefern.
- `shadow1_cosmos_sources`: `code_symbols` auf `G0_SHA` prüfen.
- Cosmos `progress`: Dokument `shadow-cloud-fabric-index-latest` muss `G0_SHA`, Dokumentzahlen und das AI-Search-Receipt tragen; `decisions` muss nach der Korrektur die richtige Provenienz haben.
- Search-Statistik nach gelöster Auth: `GET /indexes/shadow1-docs-code-iq/stats` auf dem Service; Zähler mit dem Live-Receipt abgleichen.
- Ein Reader muss eine neue G0-Quelle in einer nachfolgenden Entscheidung/Suche tatsächlich finden. Upload-HTTP-Erfolg allein ist kein Wirkungsnachweis.

## 6. ADX/Kusto

Die Artefakte `bicep/adx_project_index.bicep`, `schemas/adx_project_index.schema.json`, `config/kusto/adx_project_index_schema.kql`, `scripts/indexing/index_shadow_to_adx.py` und `requirements-adx.txt` existieren. In Subscription `f0378b3f-...` wurde live **kein** `Microsoft.Kusto/clusters` gefunden. Daher: **ADX = OFFEN_NOT_CONFIGURED**, kein Endpoint, keine Verbindung, kein Query und kein Deployment erfunden.

Nach einer separaten Infrastrukturfreigabe sieht der Vertrag `shadow_project_index` die Tabellen `ProjectDocuments`, `ProjectSymbols`, `ProjectCallEdges`, `ProjectDataflows`, `ProjectBlastRadius` und `IndexRuns` vor. Erst dann: Dry-Run, autorisiertes Schema durch einen ADX-Admin, `--push` mit explizitem Ingest-/Cluster-URI und `--verify`. Jede Zeile trägt RunId, CommitSha, SourceDirty und ContentDigest; Readback muss die erwarteten Tabellenzahlen für `run_id=g0-<G0_SHA>` liefern.

## 7. Große Rust-/Python-Module über Symbols/AST verknüpfen

Gemessene Modulgrößen im aktuellen Tree: `rust_controller/src/main.rs` 15.377 Zeilen, `edge_memory/sync_unified_multi_graph.py` 13.258 und `scripts/movy_dual_solver_sync_orchestrator.py` 14.170. Die Werte im älteren PKG178-Plan sind damit nicht als aktuelle Messung zu verwenden.

Der vorhandene Generator `scripts/indexing/build_worktree_ast_and_wiring_index.py` erzeugt vier verknüpfte Tabellen:

1. `symbols_catalog`: Funktionen, pub fns, Klassen, Typen und Pakete mit `path:line` und Status;
2. `call_edges`: Rust↔CLI↔Python↔Movy/Prover/gRPC sowie Python-Importe;
3. `dataflow_and_schemas`: Writer→Reader, SQLite-WAL, Arrow, Ports und Cloud-Provenienz;
4. `blast_radius_view`: direkte Caller, Downstream-Consumer, Schutzregeln und Acceptance-Tests.

Aktueller Stand: 8.432 Symbole, 140 Call-Edges, 27 Dataflows, 13 Blast-Radius-Einträge. **Parsergrenze:** Python verwendet `ast.parse`; Rust-Deklarationen werden derzeit per Regex erfasst. Die Call-Edges sind deterministische kuratierte Brücken plus Importe, kein vollständig typaufgelöster Rust-Callgraph. Diese Grenze darf nicht als vollständige semantische Abdeckung verkauft werden.

Für die schrittweise Modulzerlegung gilt:

- Pro Symbol eine stabile logische ID (`repo/path::symbol`) plus alter und neuer `path:line`-Location führen; Verschiebungen als versionierte Symbol-Map dokumentieren.
- Python-Klassen/-Funktionen/-Importe per AST zuordnen; Rust-Funktionen/-Typen/-Module mit dem vorhandenen Scanner erfassen und kritische Caller zusätzlich durch Contract-Tests binden.
- Jede Extraktion erhält Caller-/Callee-Kanten, Dataflow-/Schema-Verweis, Blast-Radius-Eintrag und mindestens einen realen Acceptance-Test. Keine neuen unverdrahteten Module/Crates.
- `main.rs`-Bereiche (`daemon`, `control_channel`, `validation_drain`, `execution`, `receipts`, `telemetry`) sowie Python-Bereiche (`observations`, `graph_writers`, `rewards`, `outbox`, `receipts`; `targets`, `workers`, `seed_admission`, `feedback`, `cli`) nur schrittweise und ohne parallele konkurrierende Writer zerlegen.
- Read-only Lookup auf dem versionierten Index, z. B.:

```bash
python scripts/indexing/build_worktree_ast_and_wiring_index.py --query evaluate_patched_control_gate --table symbols_catalog --json
python scripts/indexing/build_worktree_ast_and_wiring_index.py --query ipc_framework_observations --table call_edges --json
python scripts/indexing/build_worktree_ast_and_wiring_index.py --query rust_controller/src/main.rs --table blast_radius_view --json
```

- Für Cloud-Verknüpfung dienen `git_commit`, `content_sha256`, `SourceUri`, `RunId` und `ContentDigest` als gemeinsame Schlüssel zwischen AI Search, Cosmos und dem späteren ADX-Bestand. Statische Kanten sind kein Laufzeit-, E2- oder E3-Beweis.

## 8. Definition of Done für G0

G0 ist erst akzeptiert, wenn ein einziger finaler `G0_SHA` mit sauberem Tree-Digest und Manifest vorliegt, alle VM2-Tests und Supplemental-Tests RC 0 haben, T8/ABI/Cross-Node/Generation/Pfade positive und negative Wirkungsnachweise liefern, Secrets=0 und CodeRabbit Clean sind, GitLab und ADO auf genau diesem SHA erfolgreich sind und ein unabhängiger Reviewer alles bestätigt. Externe Blocker bleiben als solche sichtbar. Danach folgen Reindex/Deploy ausschließlich über ihre eigenen Freigaben.
