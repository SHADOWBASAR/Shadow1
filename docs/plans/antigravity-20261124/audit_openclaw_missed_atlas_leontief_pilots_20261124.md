# Voll-Audit: Übersehene OpenClaw-Commits (`a87fc4d..c8eaacf`), `research/*`-Piloten, `skills/` & Übergabe-Dokumente

**Datum:** 2026-11-24 | **Rolle:** `@ocresearch-2` | **Modus:** 100 % Read-Only im Repo (`C:/Users/User/Desktop/Shadow1` @ `c8eaacf`)  
**Abgeglichene Referenzdokumente:**
- `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json` (`106` Zeilen)
- `docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md` (`98` Zeilen) & `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` (`3.340` Zeilen)
- `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/shadow1_full_architecture_master_plan.md` (`229` Zeilen)
- Owner-Uploads: `PKG-28C-SCHWARM-UEBERGABE.md` (`media_1795471737531_b7ab6cfd.md`) & `FORSCHUNG_SHADOW_MIT_LEONTIEF_ATLAS.md` (`media_1795471762061_9289060d.md`)

---

## 1. Executive Summary: Was konkret übersehen wurde (mit Trefferbelegen)

Ein deterministischer Abgleich von `shadow1_full_architecture_master_plan.md`, `00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md` und `WORKTREE_AST_AND_WIRING_INDEX.json` zeigt exakt, wo wertvolle OpenClaw-Module und Commits fehlen oder nur unvollständig erfasst waren:

| Artefakt / Modul | Git-Status (`c8eaacf`) | Im `shadow1_full_architecture_master_plan.md`? | Im `00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`? | Im `WORKTREE_AST_AND_WIRING_INDEX.json`? |
|---|---|---|---|---|
| `research/atlas_batch_pilot/` (`3` Dateien) | **Untracked (`??`)** | **0 Treffer** | **0 Treffer** | **0 Treffer** |
| `research/version_map_pilot/` (`5` Dateien) | **Untracked (`??`)** | **0 Treffer** | **0 Treffer** | **0 Treffer** |
| `research/telemetry_presence_check/` (`3` Dateien) | **Untracked (`??`)** | **0 Treffer** | **0 Treffer** | **0 Treffer** |
| `research/quality_atlas/MOVE_RUST_DESIGN.md` | Tracked (`29dc342`) | **0 Treffer** | **0 Treffer** | **0 Treffer** |
| `research/quality_atlas/{atlas,evidence_cube,effort_leontief,release_learning,five_conditions}.py` | Tracked (`dc7b2dc`/`29dc342`/`c8eaacf`) | Nur pauschal `quality_atlas` (`Z. 152`), `0` Einzelmodule | Alle 5 im Tabellenüberblick (`Z. 24`) | Alle 5 indexiert (`Z. 2500–2553`) |
| `skills/shadow-coordinator/SKILL.md` (`11.770 B`) | **Untracked (`??`)** | **0 Treffer** | **0 Treffer** | **0 Treffer** |
| `edge_memory/offline_timeseries_parity.py` | **Untracked (`??`)** | **0 Treffer** | In Tabelle (`Z. 23`) | Indexiert (`Z. 2406`) |
| `scripts/reports/audit_snapshot_timestamps.py` | **Untracked (`??`)** | **0 Treffer** | **0 Treffer** | In Quarantäne-Liste (`Z. 3060`)! |
| `scripts/reports/{check_bq_consumer_readback,check_bq_export_subset}.py` | Tracked (`2dee06f..b224cf0`) | **0 Treffer** | **0 Treffer** | In Quarantäne-Liste (`Z. 3071–3083`)! |
| `scripts/indexing/{codewissen_selection_reader,verified_knowledge_store_reader}.py` | Tracked (`18aa072`, `94fe326`, `e6ed75c`) | Erwähnt (`Z. 107`, als `PKG-31`-Ziel) | In `38` aktive Skripte (`Z. 25`) | Indexiert (`Z. 2667`, `2693`) |
| `docs/reports/2026-11-23-*.md` (`12` Berichte, davon `7` untracked) & `PKG-28C` | Gemischter Stand (`36eed4d`, `??`) | **0 Treffer** für `PKG-28C`, `29dc342`, `dc7b2dc` | Nur `36eed4d` als Worktree-Ref (`Z. 12`) | **0 Treffer** |

**Hauptursache der Lücke:** `scripts/indexing/build_worktree_ast_and_wiring_index.py` (`Z. 122–152`) scannt unter `research/` **ausschließlich** `research/quality_atlas/*.py` (lässt `atlas_batch_pilot`, `version_map_pilot`, `telemetry_presence_check` und alle `*.md`-Verträge aus), ignoriert `skills/`, und klassifiziert `scripts/reports/{audit_snapshot_timestamps,check_bq_consumer_readback,check_bq_export_subset}.py` fälschlich als `unreferenced_auxiliary_scripts_quarantine_candidates` (`Z. 148–151`), weil sie nur in ihren eigenen Tests bzw. `docs/reports/` referenziert werden.

---

## 2. Voll-Audit der 39 OpenClaw-Git-Commits (`a87fc4d..c8eaacf`)

`git rev-list --count a87fc4d..c8eaacf` = exakt **39 Commits** (plus Basis `a87fc4d` = 40 gezeigte Commits in `a87fc4d^..c8eaacf`). Themencluster aller 39 Commits:

1. **BQ-Export- & Snapshot-Provenienz (`8` Commits):**
   - `2dee06f`, `ce38ee9`, `b717b5a`, `581ef27`: `scripts/reports/check_bq_export_subset.py` + 4 Testdateien (`--receipt`, `--check-rows`, Typprüfung, lokale Manifest-Bindung).
   - `3f938a1`, `af5e987`: `docs/reports/2026-11-23-export-receipt-handoff.md` (VM-CLI-Checks & Cloud-Metadatenabgleich).
   - `43e59e1`, `b224cf0`: `scripts/reports/check_bq_consumer_readback.py` + `tests/test_bq_consumer_readback_contract.py` (`E1_OFFLINE_BQ_PRIOR`, explizites `ingestion_verified: False`).
2. **Knowledge-Stores, DEFREF & Solver-Grounding (`11` Commits):**
   - `18aa072`: `scripts/indexing/codewissen_selection_reader.py` + Test (immutable SQLite RO + `import_id = SHA256(rev:SHA256(hashes))`).
   - `4efe773`, `94fe326`, `0fbdc49`, `e6ed75c`: `data/knowledge_stores/verifikationswissen/STORE_MANIFEST.json`, `scripts/indexing/verified_knowledge_store_reader.py`, Tests & `2026-11-23-pkg28c-manifest-review.md` (Hash-Bindung, `12 withheld`, Duplicate-ID-Sperre).
   - `cad12b8`, `0c5ff01`: `scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py` (verweigert ungrounded Witness-Injektion).
   - `8cc706b`: `edge_memory/sync_unified_multi_graph.py` (trennt abwesende/ungültige Penalty-Snapshots von Parität).
   - `9434501`, `ef552fb`, `e18c36a`: Cross-Language-`DEFREF`-Transport (`receipt.rs`), `movy/src/sui/trace.rs` fail-closed ohne Tx/Prior-Checkpoint, `shadow_prometheus_exporter.py` Pyth-Mapping-Reader.
   - `0ef8af2`: `rust_controller/tests/kuzu_full_index_ipc_receipt_regression.rs` (echter Kùzu-Index-Lookup mit isoliertem IPC-Receipt).
3. **Evidence-Hygiene & Reward-Gate (`6` Commits):**
   - `b143eae`: `rust_controller/src/result_schema.rs` + `pkg25_evidence_disposition.rs` (trennt unbelegte `E1` von widerlegten Patched-Control-FPs).
   - `e3abc5c`, `7c945e9`: `rust_controller/src/multi_protocol_aggregator.rs` (ungeprüfte Gate-Rejects bleiben `Hypothesized`; Bandit-Reward erst nach bestandenem Gate).
   - `87fc75e`, `f031358`: `src/sui_audit_workflow/property_spec.py` (lehnt vakuose Move-Regressionen ab) & Quarantäne tautologischer 8-Coupling-Tests (`tests/test_coupling_artifact_integrity_20261123.py`).
   - `f9332f4`: `pyproject.toml` (FastAPI-Testabhängigkeit).
4. **PKG-25/PKG-28C Plan- & Statusberichte (`5` Commits):**
   - `0a58ea0`, `8d45098`, `cc4456c` (`2026-11-23-shadow1-implementation-plan-pkg25.md`), `c1fdaab` (`2026-11-23-pkg28c-vm-state-and-next-claims.md`), `776a2b0` (`2026-11-23-asi-arch-skilled-swarm-plan.md`).
5. **Quality Atlas & Leontief (`7` Commits):**
   - `4c8d781`, `a723482`: `tests/test_leontief_synthetic_scenario_20261123.py` & `docs/reports/2026-11-23-leontief-runtime-gap.md` (zeigt explizit: `compute_leontief_contagion()` hat **0 produktive Leser** im Orchestrator!).
   - `dc7b2dc`: `research/quality_atlas/{effort_leontief.py,effort_scenarios.json,test_effort_leontief.py,README.md}`.
   - `58077f0`: `research/quality_atlas/test_synthetic_candidate_selection_contract.py` (Prior-gewichtete Auswahl ohne UCB-Reward-Kontamination).
   - `29dc342`: Trackt `14` Atlas-Kerndateien inkl. `MOVE_RUST_DESIGN.md`, `RESEARCH_PLAN.md`, `REVIEW_PROTOCOL.md`, `SOURCES.md`, `atlas.py`, `evidence_cube.py`, `five_conditions.py`, `release_learning.py`.
   - `c8eaacf` (**aktueller HEAD**): `effort_leontief.py --as-of` Stichtags-Reproduktion.
6. **Konsolidierte Schwarm-Übergabe & Dispatch (`2` Commits):**
   - `36eed4d`: `docs/reports/PKG-28C-SCHWARM-UEBERGABE.md` (`279` Zeilen, 12 Kapitel).
   - `700f297`: `docs/{00-AGENT-COMMUNICATION.md,coordination.json,progress.json}` (Dispatch auf `PKG-28C` aktualisiert).

---

## 3. Detailanalyse aller 4 `research/*`-Verzeichnisse + Testergebnisse (Read-Only verifiziert)

Alle `research/*`-Tests wurden am `2026-11-24` read-only mit `python -B -m unittest` ausgeführt — **43/43 Tests bestanden (Exit 0)**:

| Verzeichnis | Status | Dateien | Zweck & Mechanik | Verifizierter Testlauf |
|---|---|---:|---|---|
| **`research/atlas_batch_pilot/`** | **Untracked** | 3 | In-Process-Batching identischer Atlas-Abfragen (`--repeat N`) | **`3/3` PASS (`0.137 s`)** |
| **`research/version_map_pilot/`** | **Untracked** | 5 | Versionsintervall `first_affected <= v < first_fixed` vs. versionsblind | **`4/4` PASS (`0.001 s`)** |
| **`research/telemetry_presence_check/`** | **Untracked** | 3 | Striktes fail-closed JSON-Präsenz-/Typ-Prüfwerkzeug | **`5/5` PASS (`5.434 s`)** |
| **`research/quality_atlas/`** | Tracked (`19` Dateien) | 19 | Kanonischer Atlas, Evidence Cube, Leontief, Hedge, 5-Conditions, Synthetic-Contract | **`31/31` PASS (`20.049 s`)** |

### 3.1 `research/atlas_batch_pilot/` (`batch.py`, `bench.py`, `test_batch.py`)
- **Funktion (`batch.py:12–32`):** Lädt das Atlas-JSON *einmal pro Aufruf*, validiert und berechnet `atlas.select(data, about=about, as_of=as_of)` genau einmal (über `quality_atlas_20261123_v1` bzw. Fallback `research/quality_atlas`), serialisiert kompakt und emittiert `[encoded] * repeat`. Kein persistenter oder prozessübergreifender Cache (jeder neue Prozess liest frisch).
- **Gemessene Performance (`docs/reports/2026-11-23-atlas-batch-0428.md`):** Auf `shadow-control` (Python 3.12.3, 1.000 identische Abfragen `--about sui-pr-27375 --as-of 2026-11-23`, 5 alternierende Paare):
  - Baseline (`atlas.main` 1.000×): Warm-Median **`559,895 ms`**
  - Batch (`batch.main --repeat 1000`): Warm-Median **`2,038 ms`**
  - **Speedup: `274,78×`** (~`557,86 ms` Ersparnis pro 1.000 identische Ausgaben, identischer SHA-256 `c9126ba7...`).
- **Ehrliche Grenzen & gefundener Bug in `bench.py`:**
  1. Gilt ausschließlich für identische Abfragen auf unverändertem In-Memory-Snapshot innerhalb eines Aufrufs (nicht für wechselnde `--about`/`--as-of`-Parameter).
  2. **Konkreter Bug in `research/atlas_batch_pilot/bench.py:17`:** `bench.py` fügt nur `HERE.parent / "quality_atlas_20261123_v1"` in `sys.path` ein — im Gegensatz zu `batch.py:17–20` fehlt der Fallback auf `HERE.parent / "quality_atlas"`. Dadurch scheitert `bench.py` im lokalen Desktop-Checkout mit `ModuleNotFoundError: No module named 'atlas'`, solange `quality_atlas_20261123_v1` nicht existiert.
- **Architektur-Nutzen:** Vorlage für **In-Memory Snapshot-Reuse** bei wiederholten Worker-/Controller-Abfragen auf denselben unveränderten Atlas-/Leontief-Snapshot im `PKG-32` IPC-Generator.

### 3.2 `research/version_map_pilot/` (`pilot.py`, `cases.json`, `STUDIENNOTIZ.md`, `README.md`, `test_pilot.py`)
- **Funktion (`pilot.py:11–50`):** Deterministische Evaluation des halboffenen Gültigkeitsintervalls `first_affected <= version < first_fixed` (`parse_version` nur unsigned dotted integers, explizite Booleans) gegen eine versionsblinde Familien-Baseline auf 10 Fällen (`cases.json`).
- **Gemessenes Ergebnis (`pilot.py` CLI-Lauf verifiziert):**
  - Versionsblind: `TP=4, FP=5, FN=0, TN=1`, Precision `0.4444`, Recall `1.0`, `15` Zeileninspektionen.
  - Versionsbewusst: `TP=4, FP=0, FN=0, TN=6`, Precision **`1.0`**, Recall **`1.0`**, `18` Zeileninspektionen.
- **Architektur-Nutzen (`STUDIENNOTIZ.md:5–11`):** Begründet mit OpenSSF OSV (`introduced`/`fixed`) und Sui Move Upgradeability (`UpgradeCap`/`UpgradeTicket`/`UpgradeReceipt`), warum SHADOW **Paketfamilie ≠ konkrete Paketrevision ≠ mutierbarer Objektzustand** niemals vermischen darf — direkte Grundlage für `W2_VERSION_SKEW`, `dual_graph.diff_cross_package_upgrade()` und `SharedObjectVersionSkew` in `PKG-33`.

### 3.3 `research/telemetry_presence_check/` (`presence.py`, `README.md`, `test_presence.py`)
- **Funktion (`presence.py:9–84`):** Liest genau eine lokale UTF-8-JSON-Statusdatei (`allow_abbrev=False`, blockiert UNC/URI-Pfade, lehnt `NaN`/`Infinity` via `parse_constant` und doppelte JSON-Schlüssel via `unique_object` ab) und klassifiziert jeden angeforderten Top-Level-Zähler sowie getypte `--flag-path` / `--count-path` Pfade exakt in:
  - Strukturfehler: `parent_missing`, `parent_null`, `parent_wrong_type`, `missing`, `null`, `wrong_type`
  - Gültige Messwerte: `false`/`true` (streng `type(v) is bool`), `measured_zero`/`measured_positive` (streng `type(v) is int and v >= 0`; `bool` und `float` abgelehnt!).
- **Datenschutz/Sicherheit:** Gibt niemals Quellstrings, Unterobjekte oder Fehlereingaben aus (verhindert Path-/Secret-Leakage in Logs).
- **Architektur-Nutzen:** Direkt wiederverwendbar als deterministischer **Tier-3 Canary-/Snapshot-Health-Gate-Prüfer** (`PKG-31`/`PKG-34`/`PKG-35`) gegen fehlende Felder wie `CpgVectorNode` / `bq_corpus_vectors_persisted` (schließt `L4` aus dem PKG-25-Plan!).

### 3.4 `research/quality_atlas/` (19 Dateien — kanonischer Bestand)
- **`atlas.py` (`159 Z.`):** Kuratierter Graph (`issue`, `change`, `release`, `component`; Kanten `addresses`, `touches`, `shipped_in` mit strenger `https://`-URL ohne Credentials und `YYYY-MM-DD` `known_at`). `--as-of` filtert Kanten **vor** der Traversierung; isolierte Knoten ohne datierte Kante verschwinden; keine Release-Inferenz aus gemeinsamen Komponenten.
- **`evidence_cube.py` (`63 Z.`):** Projiziert pro `change` eindeutige Zählwerte `(problems, components, releases, source_urls)` zum Stichtag `--as-of`, ohne Scores oder Übertragung zwischen Änderungen.
- **`effort_leontief.py` (`186 Z.`):** Löst `(I - A) x = d` (Gauss mit Partial-Pivoting) mit strengem Schema (`unit="h/h"`, `revision_ref`, `source`, `observed_at` Pflicht; `--as-of` seit `c8eaacf`), Gershgorin-Zeilensummen-Schranke `< 1.0`, Residuum-Guard `<= 1e-9 * max(sum(d), 1.0)` und Zerlegung in 1./2./höhere Ordnung. Verifizierter CLI-Lauf (`effort_scenarios.json`): `scenario_only=true`, `spectral_radius_bound=0.5`, `residual_max=0.0`, `total_hours=[4.0, 3.0, 0.75]`.
- **`release_learning.py` (`120 Z.`) & `five_conditions.py` (`130 Z.`):** Prequential Hedge (`exp(-loss)`) über 3 Kanäle (`editorial readiness`, `documentation integration`, `release timing`) mit striktem Leakage-Schutz **`label_time < t`**. `RELEASE_LEARNING_RESULT.md` dokumentiert ehrlich, dass bei verzögertem Feedback + Regimewechsel (`Ticks 13–24`) `brier_adaptive` (`0.50153`) schlechter als Gleichgewichtung (`0.26721`) wird — zentrales Gegenargument gegen unreflektierte Online-Gewichtsanpassung!
- **`test_synthetic_candidate_selection_contract.py` (`91 Z.`):** Definiert den sauberen Trennungsvertrag: `score = knowledge[name] / (1.0 + total_hours[name])` (deterministischer Tie-Break nach ID), **ohne** UCB-Reward oder `ToolArm` zu verändern, und lehnt `reward`-Felder, instabile Kopplung oder NaN/Inf fail-closed ab.
- **`MOVE_RUST_DESIGN.md` (`79 Z.`):** Spezifiziert den **Paketidentitäts- und Offline-Importvertrag v1** (`package_key`, `publisher_repo`, `doc_root`, `revision_ref`, `component_key` + Unicode-NFC-Prüfung, atomarer Digest-CAS-Swap) und setzt eine explizite **Rust-Schwelle**: Python bleibt Eigentümer, solange kein reproduzierbarer Benchmark (`>= 30 Warm-Runs`, p50/p95, Peak-RSS, bestehender Rust-Pfad ohne neue Crate) ein Budget verfehlt.
- **`REVIEW_PROTOCOL.md` (`54 Z.`), `SOURCES.md` (`13 Z.`), `RESEARCH_PLAN.md` (`16 Z.`):** 3-Ebenen-Dedup, Zeit-Leckage-Verbot, Rechte-/Advisory-Schutz, Oracle-Dokumentationsmetadaten-Vertrag und 6-Rollen-ASI-Arch-Schwarmprotokoll.

---

## 4. Weitere übersehene OpenClaw-Module, `skills/`, Berichte & Tests (`66/66` Pytests grün)

Alle 10 zugehörigen Python-Testsuiten liefen mit `.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider` read-only durch: **`66 passed in 13.03s`**.

1. **`skills/shadow-coordinator/SKILL.md` (`11.770 B`, untracked im Repo-Root):**
   - Ein historischer Entwurf vom `2026-11-20` (Kopf verweist noch auf `bd411f8` und `ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md`), aber mit wertvollen OpenClaw-Regeln in `Z. 20–49` (Tool-Verfügbarkeitsprüfung per `session_status(capabilities=true)`, explizite Trennung E2 vs. E3, UCB-Wirkungskette, `skills-lock.json`-Hinweis).
   - **Bereinigungsempfehlung (`PKG-29`):** Nicht als redundanten vierten Skill-Baum neben `.agents/skills/`, `C:/Users/User/.agents/skills/` und `.openclaw-shadow-clean-20261111/workspaces/shadow-coordinator/` liegen lassen — sinnvolle Prüfpunkte in `.agents/skills/shadow-coordinator/` / OpenClaw-Workspace konsolidieren und `skills/` im Repo-Root archivieren/bereinigen.
2. **`edge_memory/offline_timeseries_parity.py` (`120 Z.`, untracked, aber bereits von `sync_unified_multi_graph.py` via `8cc706b` vorausgesetzt/getestet):**
   - Prüft zwei lokale JSONL-Zeitreihen (`id`, `revision`, `timestamp`, `value`) ohne Projektimports oder DB-Zugriffe auf exakte Parität; unterscheidet abwesende/duplizierte/ungültige Einträge (inkl. `NaN`/`bool`) strikt von `null` oder Gleichheit.
3. **`scripts/reports/audit_snapshot_timestamps.py` (`59 Z.`, untracked) & `docs/reports/2026-11-23-snapshot-zeitbelege.md`:**
   - Zeigt am echten `data/knowledge/phase1_worker1_telemetry.json` (`run_records=5`, `runs_without_explicit_timestamp=5`, `distinct_run_instants=0`), dass ein einziger Snapshot-Zeitstempel niemals mehrere Beobachtungszeitpunkte der enthaltenen Runs beweist.
4. **`scripts/reports/check_bq_export_subset.py` (`122 Z.`) & `check_bq_consumer_readback.py` (`99 Z.`):**
   - Binden lokale BQ-Exporte (`94` matched, `3` export errors in `data/cloud_results_backup`) kryptografisch per SHA-256 + Row-Count (`--receipt --check-rows`) an ein `E1_OFFLINE_BQ_PRIOR`-Seed-Manifest, erzwingen aber `ingestion_verified: False` & `cloud_parity_verified: False`, bis der echte Consumer (`PKG-31`) den Upsert-Readback liefert.
5. **`scripts/indexing/codewissen_selection_reader.py` (`106 Z.`) & `verified_knowledge_store_reader.py` (`74 Z.`):**
   - Produktionsreife, hash- und revisionsgebundene RO-Reader (`import_id`-Prüfung auf `sqlite ?mode=ro&immutable=1`; Withhold-Gate für `12` `pending` Einträge in `verifikationswissen/`). In `shadow1_full_architecture_master_plan.md` bereits für `PKG-31` eingeplant, aber in `WORKTREE_AST_AND_WIRING_INDEX.json` als Leser ohne Produktions-Caller noch offen.
6. **Abgedeckte `docs/reports/2026-11-23-*.md` (`12` Berichte):**
   - `2026-11-23-shadow1-implementation-plan-pkg25.md` (L1–L6: `parallel_validation_queue` Writer ohne Reader, E1→FP-Strafe, Audit/Sync Gate-Bypass, CPG-Readback-Lücke, BQ `shadow-9cd16` vs. `shadow-511912`, `LLAE` = 0 Treffer im Repo), `2026-11-23-leontief-runtime-gap.md`, `2026-11-23-asi-arch-skilled-swarm-plan.md`, `2026-11-23-atlas-batch-0428.md`, `2026-11-23-quality-atlas-vm.md`, `2026-11-23-status-bericht-owner.md`, `2026-11-23-pkg28c-vm-state-and-next-claims.md`, `2026-11-23-pkg28c-manifest-review.md`, `2026-11-23-snapshot-zeitbelege.md`, `2026-11-23-export-receipt-handoff.md`, `2026-11-23-jetson-kuzu-direct-0428.md` (`kuzu_db`: 18 Tabellen, aber **nur 6 `DualGraphNode` / 0 Kanten**!), `2026-11-23-jetson-source-inventory-0428.md` (Jetson kein Git-Repo, `shadow-rust-controller` user unit `disabled/inactive`), `2026-11-23-neo4j-direct-0428.md` (`192.168.178.41:7687` anonym `Unauthorized` — kein Beleg ohne Auth), `PKG-28C-SCHWARM-UEBERGABE.md`.

---

## 5. Konkreter Integrations- & Erweiterungsplan für Masterplan & Blueprint

Damit keines dieser verifizierten Module verloren geht oder isoliert liegen bleibt, sollten `shadow1_full_architecture_master_plan.md` und `00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md` (+ `build_worktree_ast_and_wiring_index.py`) gezielt und additiv erweitert werden:

1. **In `scripts/indexing/build_worktree_ast_and_wiring_index.py` (`PKG-29`/`PKG-37`):**
   - Scan unter `research/` auf **alle** Unterordner (`quality_atlas`, `atlas_batch_pilot`, `version_map_pilot`, `telemetry_presence_check`) inkl. Design-/Vertragsdokumente (`MOVE_RUST_DESIGN.md`, `REVIEW_PROTOCOL.md`) ausweiten.
   - `scripts/reports/{check_bq_export_subset,check_bq_consumer_readback,audit_snapshot_timestamps}.py` und `edge_memory/offline_timeseries_parity.py` als **aktive Provenienz-/Prüfskripte** klassifizieren (nicht in `unreferenced_auxiliary_scripts_quarantine_candidates`!).
   - `skills/` (Root) explizit als Konsolidierungs-/Archiv-Kandidat ausweisen, um Verwechslung mit `.agents/skills/` zu vermeiden.
2. **In `docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`:**
   - In §1.2 (`Quality Atlas & Leontief` / `Edge-Memory`) die drei untracked Piloten (`atlas_batch_pilot`, `version_map_pilot`, `telemetry_presence_check`) sowie `MOVE_RUST_DESIGN.md` und die drei `scripts/reports/*`-Provenienzprüfer nachtragen.
3. **In `shadow1_full_architecture_master_plan.md` (additiv als Erweiterung E):**
   - **`PKG-29` (GitOps & Cleanup):** Explizite Entscheidung über die **14 untracked Ziele**:
     - Übernehmen & committen: `edge_memory/offline_timeseries_parity.py`, `research/{atlas_batch_pilot,version_map_pilot,telemetry_presence_check}/` (nach Fix des Fallback-Imports in `atlas_batch_pilot/bench.py:17`), `scripts/reports/audit_snapshot_timestamps.py`, `docs/reports/2026-11-23-*.md`.
     - Konsolidieren/Quarantäne: `skills/shadow-coordinator/SKILL.md` in `.agents/skills/shadow-coordinator/` abgleichen und Root-`skills/` beräumen.
   - **`PKG-31` (Kùzu & 5 Stores):** `check_bq_export_subset.py` (`--receipt --check-rows`) + `check_bq_consumer_readback.py` als vorgeschaltete Eingangsprüfung vor `KuzuCpgEngine.ingest_bigquery_and_corpus_vectors()` verdrahten, und `offline_timeseries_parity.py` fest für Zeitreihen-Readback nach W1-Export einbinden.
   - **`PKG-32` (Sparse-Leontief & Atlas):**
     - `atlas_batch_pilot`-Muster (Einmal-Load + Validierung + serialisiertes Reuse pro Zyklus) für den IPC-Snapshot `leontief_atlas_priors.json` nutzen.
     - `test_synthetic_candidate_selection_contract.py`-Vertrag (`knowledge / (1 + total_hours)`, `reward` unverunreinigt) und `RELEASE_LEARNING_RESULT.md`-Erkenntnis (Prequential Hedge nur bei nachweislich stationärer / zeitverzögerungs-bereinigter Phase über Gleichgewichtung stellen) als verbindliche Abnahmeregel übernehmen.
     - `MOVE_RUST_DESIGN.md`-Importvertrag v1 (`package_key`, `revision_ref`, `component_key`, Unicode-NFC, Digest-CAS) als kanonisches Schema für `atlas.py` → `Kùzu` übernehmen (und Rust-Auslagerung strikt an die dortige 30-Run-Benchmark-Schwelle binden).
   - **`PKG-33` (Upgrade-Skew):** `version_map_pilot` (`first_affected <= version < first_fixed` + Trennung Paketfamilie / Paketrevision / Objektzustand) direkt mit `dual_graph.diff_cross_package_upgrade()` verknüpfen.
   - **`PKG-34` / `PKG-35` (Telemetrie- & Canary-Gate):** `telemetry_presence_check/presence.py` + `audit_snapshot_timestamps.py` als standardisierte Tier-3-Canary-Probes auf `shadow_runtime_snapshot.json` und `movy_l0_l9_status.json` einbauen (trennt `measured_zero` sauber von `missing`/`null`/`wrong_type`).
