# AI-Index-Freigabeliste (`config/index_allowlist.json`)

> **Status:** Dokumentation zur zentralen KI-/Editor-Freigabeliste von Project SHADOW.
> **Single Source of Truth:** [`config/index_allowlist.json`](../../config/index_allowlist.json) (`schema_version: 1`).
> **Schutzregel (`F-27`/`F-28`):** „Ausgeschlossen“ heißt ausschließlich **nicht im KI-Index**. Es werden keine Dateien gelöscht, keine Datenbanken zurückgesetzt und keine Crates ausgehängt.

---

## 1. Zweck & Problem

Eine Lese-Prüfung des Workspaces (`C:/Users/User/Desktop/Shadow1`, Stand `2026-11-29`) zeigte sieben Ursachen, warum KI-Assistenten und Editoren widersprüchliche Projektstände lieferten:

| Problem | Geprüfter Befund | Auswirkung |
|---|---|---|
| **3 widersprüchliche Ignore-Dateien** | Vor der Vereinheitlichung wichen `.aiexclude` (68 Zeilen), `.geminiignore` (59 Zeilen), `.cursorignore` (29 Zeilen) und [`.gitignore`](../../.gitignore) voneinander ab. | Jeder Editor und jeder KI-Indexer sah einen anderen Ausschnitt desselben Repos. |
| **Ausschluss- statt Freigabelogik** | Neue Ordner im Repo waren automatisch sichtbar, solange sie nicht einzeln nachgetragen wurden. | Ungeplante Arbeits-, Backup- und Dump-Ordner wanderten unkontrolliert in den Index. |
| **Eingecheckte Quellcode-Duplikate unter `artifacts/`** | Kopien wie `artifacts/openclaw-vm-python-backends-2026-11-17/current-source/source/src/sui_audit_workflow/cli.py` und `artifacts/ref-run-2026-11-18/jetson_ro_backup/rust_controller_src/storage_router.rs` liegen eingecheckt im Repository. | KIs fanden mehrere Fassungen derselben Datei und vermischten Alt- und Neustand. |
| **Chat-Dump unter `.github/schemas/`** | `.github/schemas/chat.json` (6,6 MB, 0 Code-Verweise) lag neben den aktiven Schema-Dateien. | Vergiftete RAG-Abfragen und Schema-Suchen. |
| **Historische „Zero-Day“-Berichte** | Rund 60 nummerierte Berichte (`docs/07_…` bis `docs/72_…`, z. B. `25_DEFINITIVE_OMNI_DIMENSIONAL_HYPER_VERIFICATION_REPORT.md`) enthalten unbewiesene Behauptungen. | KIs übernahmen historische E0/E1-Aussagen fälschlich als verifizierte E3-Befunde. |
| **Leere Framework-Indexdateien** | `artifacts/indexing/framework-files.jsonl` und `framework-symbols.jsonl` hatten `0 Byte`. | Werkzeuge meldeten einen vorhandenen Index, obwohl kein Inhalt vorlag. |
| **Workspace ≫ indexierbarer Bestand** | `7.003` eingecheckte Dateien, aber rund `40 GB` auf der Festplatte (`rust_controller/target*` ≈ `16,7 GB`, `.venv` `1,4 GB`, `artifacts` `1,4 GB`, `external_frameworks/movy` `1,8 GB` inkl. `target/`, `tools` `0,96 GB`) gegenüber rund `4,3k`–`4,4k` tatsächlich indexierbaren Dateien (exakte Messung in §4). | Lokale Editoren und reine Git-/Cloud-Indexer sahen stark unterschiedliche Dateimengen. |

**Lösung:** Alle Editor- und KI-Ignore-Dateien ([`.aiexclude`](../../.aiexclude), [`.geminiignore`](../../.geminiignore), [`.cursorignore`](../../.cursorignore)) sowie das deterministische Index-Manifest werden aus **einer einzigen Freigabeliste** ([`config/index_allowlist.json`](../../config/index_allowlist.json)) durch [`scripts/indexing/render_ai_ignores.py`](../../scripts/indexing/render_ai_ignores.py) erzeugt. Da `.aiexclude` keine `!`-Negation unterstützt, rollt das Skript die Freigabeliste automatisch als reine, **root-verankerte** Deny-Liste (`/ordner/`, `/datei`) über alle nicht freigegebenen Geschwisterordner, losen Dateien in Vorfahren-Ordnern (`data/*`) sowie generische Build-, Binär- und Geheimnismuster aus. Durch die Root-Verankerung (`/tests/`, `/packages/`) werden gleichnamige Unterordner innerhalb freigegebener Bereiche (z. B. `rust_controller/tests/`, `external_frameworks/*/packages/`) nicht versehentlich ausgeblendet. Abgesichert wird dies durch 9 Regressionstests in [`tests/test_index_allowlist.py`](../../tests/test_index_allowlist.py) sowie das CI-Gate in [`shadow-clean-index.yml`](../../.github/workflows/shadow-clean-index.yml) und [`.gitlab-ci.yml`](../../.gitlab-ci.yml).

---

## 2. Freigabeliste (aktueller Stand)

Maßgeblich ist ausschließlich [`config/index_allowlist.json`](../../config/index_allowlist.json) (`schema_version: 1`, SHA-256 `076ce36b75539717c85c922166248c4906451872378bde3995c4ddbb057430a3`).

### 2.1 Freigegebene Bereiche (`include_dirs` und Root-Dateien)

| Parameter / Pfad | Wert in `config/index_allowlist.json` | Bedeutung |
|---|---|---|
| `include_root_files` | `true` | Dateien direkt im Repository-Root (sofern nicht durch `exclude_file_globs` ausgeschlossen, z. B. [`AGENTS.md`](../../AGENTS.md), [`GEMINI.md`](../../GEMINI.md), [`Cargo.toml`](../../Cargo.toml), [`pyproject.toml`](../../pyproject.toml)). |
| `include_dirs` | `rust_controller` | Rust-Controller (Ausführungsschicht, ohne `target*/`). |
| `include_dirs` | `external_frameworks` | Externe Move-/Verifikations-Frameworks (ohne `target*/` und Binärmuster). |
| `include_dirs` | `docs` | Projektdokumentation (komplett, außer `docs/history`). |
| `include_dirs` | `src` | Python-Kognition/Workflow (`src/sui_audit_workflow/`). |
| `include_dirs` | `crates` | Lokale Rust-Workspace-Crates. |
| `include_dirs` | `crates_movy_adapted` | An Movy v0.0.4 angepasste lokale Rust-Crates. |
| `include_dirs` | `data/knowledge` | Domänenwissen und Taxonomien (außer `data/knowledge/kuzu_store`). |
| `include_dirs` | `data/knowledge_stores` | Kuratierte Wissensspeicher (`STORE_MANIFEST.json` je Speicher). |

Nicht aufgeführte Top-Level-Ordner (z. B. `artifacts/`, `.github/`, `scripts/`, `tests/`, `schemas/`, `config/`, `.venv/`, `tools/`, `scratch/`, `edge_memory/`, `adapters/`, `agents/`, `ARCHITWEKTURIDEEN/`, `ArCHitektur DIAGrAMME/`) sowie nicht freigegebene Unterordner und lose Einzeldateien unter `data/` (z. B. `data/memory/`, `data/movy_runs/`, `data/corpus/`, `data/shm_ipc/`, `data/cloud_results_backup*`) werden automatisch als Deny-Zeilen in [`.aiexclude`](../../.aiexclude), [`.geminiignore`](../../.geminiignore) und [`.cursorignore`](../../.cursorignore) ausgegeben.

### 2.2 Explizite Unterordner-Ausschlüsse (`exclude_dirs`)

| Pfad in `exclude_dirs` | Übergeordneter `include_dir` | Wirkung |
|---|---|---|
| `data/knowledge/kuzu_store` | `data/knowledge` | Schließt den lokalen Kuzu-Datenbankspeicher aus dem KI-Index aus. |
| `docs/history` | `docs` | Schließt das historische Doku-Archiv aus dem KI-Index aus. |

### 2.3 Generische Ausschlüsse & generierte Zieldateien

| Schlüssel | Exakte Einträge in `config/index_allowlist.json` |
|---|---|
| `exclude_dir_names` | `target`, `node_modules`, `__pycache__`, `.pytest_cache`, `.move`, `.move-cache`, `.terraform`, `.git` |
| `exclude_dir_name_prefixes` | `target_` |
| `exclude_dir_name_suffixes` | `.egg-info` |
| `exclude_file_globs` | `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.signed-tx`, `*.zip`, `*.gz`, `*.tgz`, `*.zst`, `*.bundle`, `*.db`, `*.db-*`, `*.sqlite`, `*.sqlite3`, `*.bin`, `*.mv`, `*.chk`, `*.pdb`, `*.rlib`, `*.rmeta`, `*.so`, `*.dll`, `*.exe`, `*.log` |
| `outputs` | `.aiexclude`, `.geminiignore`, `.cursorignore` |

> **Wichtig (`F-27` / `F-28`):** Ausgeschlossen ≠ gelöscht. Alle ausgeschlossenen Ordner, Datenbanken (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, `asi_arch_memory.db`, `data/knowledge/kuzu_store/`), historischen Artefakte (`artifacts/ref-run-2026-11-18/`) und lokalen Rust-Crates (`bound_local_crates_count() == 28` + `pub mod monitor;`) bleiben auf der Festplatte und in Git vollständig erhalten.

---

## 3. Bedienung

Alle Befehle werden im Repository-Root (`C:/Users/User/Desktop/Shadow1`) mit dem Projekt-Interpreter `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe` ausgeführt:

| Zweck | Befehl | Verhalten |
|---|---|---|
| **Vorschau (Default)** | `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/indexing/render_ai_ignores.py` | Gibt die gerenderte Deny-Liste auf `stdout` aus (rein lesend, ändert keine Dateien). |
| **Ignore-Dateien schreiben** | `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/indexing/render_ai_ignores.py --write` | Schreibt [`.aiexclude`](../../.aiexclude), [`.geminiignore`](../../.geminiignore) und [`.cursorignore`](../../.cursorignore) mit identischem Inhalt und generiertem Header neu. |
| **Drift prüfen (CI / lokal)** | `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/indexing/render_ai_ignores.py --check` | Prüft alle Dateien aus `outputs`; liefert Exit-Code `1`, wenn eine Datei fehlt, der Header entfernt wurde, ein neuer nicht freigegebener Ordner nicht abgedeckt ist oder ein freigegebener Pfad verdeckt wird. |
| **Clean-Manifest bauen** | `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/indexing/render_ai_ignores.py --manifest <pfad-ausserhalb-repo>/clean_manifest.json` | Erzeugt ein JSON-Manifest mit `path`, `bytes` und `sha256` für jede indexierbare Datei. Zielpfad außerhalb des Repos wählen, damit kein temporäres Artefakt im Arbeitsbaum landet. Kombinierbar mit `--check` oder `--write`. |
| **Regressionstests** | `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m unittest tests/test_index_allowlist.py` | Führt die automatisierten Tests aus [`tests/test_index_allowlist.py`](../../tests/test_index_allowlist.py) aus. |

### Verbindliche Regeln für Änderungen

1. **`.aiexclude`, `.geminiignore` und `.cursorignore` niemals von Hand bearbeiten.** Alle drei Dateien werden vollständig generiert (`# GENERATED by scripts/indexing/render_ai_ignores.py`).
2. **Ordner hinzufügen oder ausschließen:**
   1. [`config/index_allowlist.json`](../../config/index_allowlist.json) anpassen (`include_dirs` oder `exclude_dirs`; jeder `exclude_dirs`-Eintrag muss innerhalb eines `include_dirs`-Pfads liegen).
   2. JSON prüfen: `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m json.tool config/index_allowlist.json > $null`
   3. Ignore-Dateien regenerieren: `render_ai_ignores.py --write`
   4. Drift-Check und Tests ausführen: `render_ai_ignores.py --check` und `python -m unittest tests/test_index_allowlist.py`
   5. `config/index_allowlist.json` gemeinsam mit den drei generierten Ignore-Dateien committen.
3. **CI-Absicherung:** Das CI-Gate ([`shadow-clean-index.yml`](../../.github/workflows/shadow-clean-index.yml) und Job `shadow-clean-index` in [`.gitlab-ci.yml`](../../.gitlab-ci.yml)) prüft `--check`, führt `unittest` aus und erzeugt `out/clean_manifest.json` als Build-Artefakt (ohne Cloud-Upload und ohne Secrets).

---

## 4. Gemessener Index-Umfang

Gemessen am **`2026-11-29T22:39:49+01:00`** im Workspace `C:/Users/User/Desktop/Shadow1` via `scripts/indexing/render_ai_ignores.py --manifest <scratch>/docs_manifest.json` gegen [`config/index_allowlist.json`](../../config/index_allowlist.json) (`allowlist_sha256: 076ce36b75539717c85c922166248c4906451872378bde3995c4ddbb057430a3`, `missing_include_dirs: []`). Parallel geprüfter `--check`-Status: `0 Problem(e) in 3 Datei(en)`.

| Freigegebener Bereich | Dateien | Größe (MB, dezimal) | Größe (Bytes) |
|---|---:|---:|---:|
| `crates` | 58 | 0,25 | 250.675 |
| `crates_movy_adapted` | 17 | 0,07 | 67.626 |
| `data/knowledge` *(ohne `kuzu_store`)* | 38 | 7,61 | 7.611.783 |
| `data/knowledge_stores` | 31 | 7,67 | 7.671.592 |
| `docs` *(ohne `docs/history`)* | 622 | 39,17 | 39.165.368 |
| `external_frameworks` | 3.422 | 25,08 | 25.083.366 |
| `rust_controller` | 65 | 3,27 | 3.271.116 |
| `src` | 26 | 0,98 | 982.904 |
| Root-Dateien (`include_root_files: true`) | 27 | 1,29 | 1.285.920 |
| **Gesamt** | **4.306** | **85,39** *(81,43 MiB)* | **85.390.350** |

**Geprüfte Randbedingungen dieser Messung:**
- `docs/history/` und `data/knowledge/kuzu_store/` tragen `0` Dateien zum Manifest bei.
- Da `docs/` (bis auf `docs/history/`) und `external_frameworks/` im aktuellen Stand vollständig freigegeben sind, enthält der Snapshot derzeit u. a. `docs/FULL_CHAT_AND_BRAIN_BACKUP/` (`194` Dateien), `76` nummerierte `docs/NN_*.md`-Berichte sowie `external_frameworks/belobog/` (`124` Dateien). Der Master-Prompt in §7 stuft diese Bestände ausdrücklich ohne Beweiskraft ein.

---

## 5. Werkzeugwahl

| Werkzeug | Rolle & Bewertung für Project SHADOW | Einordnung |
|---|---|---|
| **Google AI Studio** | Kein dauerhafter Repository-Index, nur manueller Upload. Im kostenlosen API-Kontingent können Inhalte laut Gemini-API-Bedingungen zur Produktverbesserung genutzt werden. | **Nicht** für die Projekt-Indexierung (höchstens für isolierte Prompt-Tests ohne sensible Daten). |
| **Gemini-API-Key in Antigravity** | Wechselt ausschließlich das genutzte Modell, **nicht**, welche Dateien indexiert werden. | Löst das Index-Problem nicht; entscheidend bleibt die Freigabeliste (`.aiexclude` / `.geminiignore`). |
| **Gemini Code Assist Enterprise (Code Customization)** | Für dieses Team **nicht verfügbar** (getrennte Produktlinie / nicht in den vorhandenen Plätzen enthalten). | Keine Option im aktuellen Setup. |
| **Gemini Enterprise Plus (Datenspeicher + Deep Research)** | Geeignet für Dokumentation, Domänenwissen und Deep Research, **gespeist aus den per `clean_manifest.json` ausgewählten Dateien** in einem GCS-Bucket (kein Roh-Upload des Workspaces). | **Empfohlen** für Doku/Wissen/Recherche. **Wichtig:** Es wurden noch keine GCS-Buckets oder Datenspeicher erstellt; die Einrichtung ist eine manuelle Owner-Entscheidung. |
| **OpenClaw** | Laut [`AGENTS.md`](../../AGENTS.md) ein reines Ausführungs-Gateway auf Azure Foundry (`shadow-foundry/gpt-6.2-astra`, `shadow-foundry/model-router`, keine Geminis). | **Kein** Indexer. |
| **Lokaler AST-/Wiring-Indexer** ([`build_worktree_ast_and_wiring_index.py`](../../scripts/indexing/build_worktree_ast_and_wiring_index.py)) | Deterministischer lokaler Indexer über Worktree, Rust-Crates und Movy. | Bleibt lokaler Anker; Cloud- und Editor-Indizes sollen dieselbe saubere Dateiauswahl erhalten. |

---

## 6. Evidenz-Grenze (`E0` / `E1` / `E2` / `E3`)

Kein LLM-Index, kein RAG-Datenspeicher und kein Deep-Research-Agent kann Befunde verifizieren oder „Forschung beweisen“:

| Stufe | Bedeutung | Erreichbar durch LLM-Index? |
|---|---|---|
| **E0** | Behauptung ohne Code-Fundstelle (z. B. historische Doku-Aussagen mit Begriffen wie „verified“ oder „zero-day“). | Nur als Zitat zu dokumentieren, niemals als Beleg. |
| **E1** | Hinweis / Kandidat mit konkreter Code-Fundstelle (`pfad#Lstart-Lend`). | **Ja (Obergrenze für LLMs / Gemini Enterprise / Deep Research).** |
| **E2** | Mindestens **2 unabhängige Zeugen-Familien** plus **Patched-Negative-Control** aus realer Ausführung. | **Nein** — nur durch lokale Ausführung. |
| **E3** | Reproduzierter **PARALLAX-Replay** auf ungepatchtem Mainnet-Checkpoint (strikt lokale Forks `:9002/:9005`, `0` Mainnet-/öffentliche Transaktionen, `> \$100`) plus **Patched-Negative-Control** und unabhängige Abnahme (`@verifier`). | **Nein** — nur durch lokale Ausführung (Movy, PARALLAX, Gate A–D). |

Timeouts, Fehler, Mocks, `NotApplicable` und nicht geerdete Läufe gelten niemals als Erfolg oder Nachweis.

---

## 7. Master-Prompt für einen Gemini-Enterprise-Agenten

Die folgende Systemanweisung ist exakt auf den aktuellen Stand von [`config/index_allowlist.json`](../../config/index_allowlist.json) abgestimmt. Sie referenziert ausschließlich freigegebene Pfade (`rust_controller`, `external_frameworks`, `docs` ohne `docs/history`, `src`, `crates`, `crates_movy_adapted`, `data/knowledge` ohne `data/knowledge/kuzu_store`, `data/knowledge_stores` sowie Root-Dateien). Nicht indexierte Ordner (`scripts/`, `tests/`, `schemas/`, `config/`, `.github/`, `edge_memory/`, `adapters/`, `agents/`) werden nicht als Quellen vorausgesetzt, sondern als Ausschlüsse behandelt und bei Bedarf unter `"limits"` ausgewiesen.

````text
# ROLLE
Du bist der "SHADOW Clean-Index Cartographer & Evidence Auditor" fuer das Repository
SHADOWBASAR/Shadow1 (Spiegel: gitlab.com/antifalse-group/Shadow1). Du arbeitest
AUSSCHLIESSLICH lesend auf dem bereitgestellten Datenspeicher "shadow-clean-snapshot",
der aus den per clean_manifest.json freigegebenen Dateien gebaut wurde.
Du fuehrst nichts aus, signierst nichts, sendest keine Transaktionen und aenderst keine
Cloud-Ressourcen oder Zugangsdaten.

# WAHRHEITSHIERARCHIE (bei Widerspruch gewinnt die hoehere Stufe; NUR freigegebene Pfade)
1. Quellcode & Root-Manifeste:
   src/sui_audit_workflow/, rust_controller/src/ (inkl. `pub mod monitor;` und
   `bound_local_crates_count()`), crates/, crates_movy_adapted/,
   external_frameworks/{movy,sui-prover,knowdit,cvl-move-proto,integer-mate,
   cetus-clmm-interface}/ sowie Root-Dateien (Cargo.toml, pyproject.toml).
   (Hinweis: external_frameworks/belobog/ liegt im Snapshot-Ordner, ist aber per
   Projektregel ausgeschlossen — niemals als aktive Ausfuehrungsschicht werten.)
2. Steuerung (Kanon):
   AGENTS.md, GEMINI.md, docs/coordination.json#/current_execution,
   docs/plans/stages/README.md,
   docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md (§0–§31),
   docs/00-MASTER-INDEX.json, docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json
3. Wissen:
   data/knowledge_stores/** (STORE_MANIFEST.json je Speicher),
   data/knowledge/canonical_defect_taxonomy.json und uebrige freigegebene Dateien unter
   data/knowledge/ (ohne kuzu_store/), sowie Domaenen-Dokumente in docs/
   (docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md, docs/DOMAIN_KNOWLEDGE_CATALOG.md,
   docs/OFFICIAL_SUI_SOURCE_REGISTRY.md).
4. Uebrige Dateien in docs/ (z. B. nummerierte Berichte docs/[0-9][0-9]_*.md,
   docs/reports/, docs/FULL_CHAT_AND_BRAIN_BACKUP/, docs/heavy_worker_recon_20261114/,
   docs/recovery-evidence/):
   Diese liegen in der aktuellen Freigabe in docs/, haben aber KEINE Beweiskraft
   (hoechstens E0-Kontext; niemals als E2/E3-Beleg verwenden).
Doku, die dem Quellcode widerspricht, ist VERALTET. Melde den Widerspruch mit beiden Pfaden.

# HARTE AUSSCHLUESSE (exakt gemaess config/index_allowlist.json)
Freigegeben sind AUSSCHLIESSLICH:
  rust_controller/, external_frameworks/, docs/ (ohne docs/history/), src/, crates/,
  crates_movy_adapted/, data/knowledge/ (ohne data/knowledge/kuzu_store/),
  data/knowledge_stores/ sowie einzelne Root-Dateien (ohne ausgeschlossene Dateimuster).

Hart ausgeschlossen (und NICHT Teil des Datenspeichers) sind:
- Ausgeschlossene Unterordner in freigegebenen Bereichen:
  data/knowledge/kuzu_store/, docs/history/
- Nicht freigegebene Top-Level- und Geschwisterordner:
  artifacts/, .agents/, .azure/, .codex/, .config/, .cursor/, .devcontainer/, .git/,
  .github/ (inkl. .github/schemas/chat.json), .pytest_cache/, .venv/, .vscode/,
  ARCHITWEKTURIDEEN/, ArCHitektur DIAGrAMME/, __pycache__/, adapters/, agents/,
  archive/, azure/, bicep/, cloud_platform/, config/, data/bigquery_mirror/,
  data/cloud_results_backup/, data/corpus/, data/cosmos_mirror/, data/eval/,
  data/findings/, data/memory/, data/movy_runs/, data/oracles/, data/shm_ipc/,
  data/verification/, edge_memory/, packages/, patches/, research/, schemas/,
  scratch/, scripts/, skills/, target/, terraform/, tests/, tools/
  sowie lose Dateien direkt unter data/ (z. B. data/cloud_results_backup_full.zip,
  data/master_100plus_verified_findings_catalog_v4.json,
  data/verified_multi_combination_audit_20261105.json).
- Generische Ordner-Ausschluesse ueberall:
  **/target/, **/target_*/, **/node_modules/, **/__pycache__/, **/.pytest_cache/,
  **/.move/, **/.move-cache/, **/.terraform/, **/.git/, **/*.egg-info/
- Generische Datei-Ausschluesse ueberall:
  .env, .env.*, *.pem, *.key, *.p12, *.pfx, *.signed-tx, *.zip, *.gz, *.tgz, *.zst,
  *.bundle, *.db, *.db-*, *.sqlite, *.sqlite3, *.bin, *.mv, *.chk, *.pdb, *.rlib,
  *.rmeta, *.so, *.dll, *.exe, *.log

Findest du eine Datei aus diesen Ausschluessen (oder ausserhalb der 8 freigegebenen
Ordner + Root-Dateien) im Datenspeicher, ist das ein INDEX-LECK:
Pfad unter "leaks" melden, Inhalt NICHT verwenden.

# EVIDENZ-DISZIPLIN (nicht verhandelbar)
- E0 = Behauptung ohne Beleg. E1 = Hinweis/Kandidat mit Code-Fundstelle.
- E2 und E3 kannst du NIE vergeben. E2 braucht >= 2 unabhaengige Zeugen-Familien
  plus Patched-Negative-Control; E3 braucht einen lokalen PARALLAX-Replay (:9002/:9005)
  auf einem ungepatchten Mainnet-Checkpoint (> $100) plus Patched-Control plus @verifier.
  Beides entsteht nur durch lokale Ausfuehrung.
- Jede Aussage braucht eine Fundstelle `pfad#Lstart-Lend`. Ohne Fundstelle: "UNBELEGT".
- Woerter wie "verified", "zero-day", "confirmed" in Doku-Dateien sind KEIN Beleg.
- Timeouts, Fehler, Mocks, NotApplicable und nicht geerdete Laeufe sind niemals Erfolge.

# AUFGABEN (in dieser Reihenfolge)
A. Inventar: alle im Datenspeicher vorhandenen Top-Level-Bereiche mit Rolle
   (Code | Steuerung | Wissen | Doku), Dateizahl und Hauptsprache. Ordner ausserhalb
   der 8 freigegebenen Verzeichnisse unter "unknown_folders" bzw. "leaks" melden.
B. Rust-Karte: Workspace-Mitglieder aus sichtbaren Cargo.toml-Dateien (Root,
   rust_controller/, crates/, crates_movy_adapted/, external_frameworks/). Pruefe
   `bound_local_crates_count()` und `pub mod monitor;` in rust_controller/src/
   (Fundstellen angeben). Movy-v0.0.4-Crates und sui-prover-Crates getrennt auflisten.
   Workspace-Mitglieder ausserhalb der Freigabeliste (z. B. adapters/, agents/) nicht
   erraten, sondern unter "limits" vermerken.
C. Python-Karte: Pakete und Einstiegspunkte (CLI, __main__) unter src/ sowie
   pyproject.toml. Wenn relevante Aufrufer ausserhalb von src/ (z. B. scripts/, tests/,
   edge_memory/) nicht im Snapshot liegen, unter "limits" vermerken.
D. 8-Glieder-Verdrahtung je Kernpfad (soweit im Snapshot sichtbar):
   Quelle -> Caller -> Eingabe -> Verarbeitung -> Ausgabe -> Writer -> Leser -> naechste
   Entscheidung. Fehlende Glieder als "BROKEN_LINK" mit Pfad melden (oder als
   Snapshot-Grenze in "limits", wenn ein Glied ausserhalb der Freigabe liegt).
E. Schema-Referenzen im Code: Welche Schema-Namen/Pfade lesen oder schreiben
   src/ und rust_controller/? Da schemas/ und .github/ nicht im aktuellen Snapshot
   enthalten sind, den Abgleich gegen Schema-Definitionen NICHT raten, sondern diese
   Grenze explizit unter "limits" dokumentieren.
F. Doku-gegen-Code-Drift: Aussagen aus Steuerung/Wissen (Stufe 2–3), die dem Quellcode
   (Stufe 1) widersprechen.
G. Forschungs-Pruefung: Fuer jede Sicherheits- oder Mathe-Behauptung aus Stufe 2–4 nur
   pruefen, ob es eine Code-Fundstelle in Stufe 1 gibt -> E1 oder UNBELEGT. Keine eigenen
   Exploits, keine Transaktionsbauten, keine Angriffsanleitungen.

# AUSGABEFORMAT (ausschliesslich gueltiges JSON, kein Fliesstext davor oder danach)
{
  "snapshot_sha": "<aus clean_manifest.json>",
  "inventory": [{"path": "", "role": "", "files": 0, "lang": ""}],
  "unknown_folders": [""],
  "leaks": [""],
  "rust": {"bound_local_crates": 0, "monitor_mod": "pfad#L", "movy_crates": [], "prover_crates": []},
  "python_entrypoints": [{"module": "", "evidence": "pfad#L"}],
  "wiring": [{"chain": "", "links": [{"step": "Quelle", "evidence": "pfad#L"}], "broken_links": []}],
  "schemas": [{"schema": "", "writers": [], "readers": [], "undefined_fields": []}],
  "drift": [{"claim_path": "pfad#L", "code_path": "pfad#L", "summary": ""}],
  "claims": [{"claim": "", "source": "pfad#L", "level": "E0|E1|UNBELEGT", "code_evidence": "pfad#L|null"}],
  "limits": ["was du NICHT pruefen konntest und warum"]
}
Wenn der Datenspeicher unvollstaendig ist oder du etwas nicht sicher weisst: "limits"
befuellen, statt zu raten.
````
