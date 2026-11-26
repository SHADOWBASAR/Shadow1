# Track 5 — `@rules`-Audit, 3-Worktree- & 39-Commit-Synchronisation, Dirty-Tree-Bereinigung & 4-Stufen-Deployment-Trennung

- **Autor:** `@gitops` (Track 5, strikt 100 % READ-ONLY auf Repo, DBs und VMs)
- **Zeitpunkt der Beweisaufnahme:** 2026-11-23, 23:12–23:14 MEZ
- **Verifizierte Baseline:** `origin/feat/movy-01-06-integration` @ `a87fc4d` vs. lokales `HEAD` @ `c8eaacf` (**39 lokale Commits ahead** — seit `#327` kam `c8eaacf` direkt nach `700f297` hinzu), **21 dirty tracked Dateien**, **51 untracked Einträge** in `C:/Users/User/Desktop/Shadow1`.
- **Schutzgrenzen:** `bound_local_crates_count() == 28` + `pub mod monitor;` (`gitops_guard.py check-protection` Exit `0`: `ok=true`), 0 DB-Resets, 0 Repo-/VM-Mutationen, `E2=0`, `E3=0`, `full_loop_accepted=false`.

---

## 1. `@rules`-Audit (Regeln, Skills, Codex & GitOps-Guard)

| Regeldatei / Artefakt | Größe / mtime | `F-27`/`F-28` (28 Crates + `monitor`) | Master `§49` | `PKG-28C` / 3 Worktrees | Azure `40.90.237.97` / `W1..W6` | Verifizierter Befund & konkreter Anpassungsbedarf |
|---|---:|:---:|:---:|:---:|:---:|---|
| `AGENTS.md` | 7.182 B / 22.11. 00:36 | ✅ | ✅ | ❌ | ❌ | Erwähnt nur 2 Worktrees (`Shadow1`, `Shadow1-main`), kennt `Shadow1-PKG28C-Uebergabe`, 4-Stufen-Trennung, `PKG-25..28C` und Azure `40.90.237.97` noch nicht. |
| `GEMINI.md` | 5.656 B / 22.11. 00:37 | ✅ | ✅ | ❌ | ❌ | Identische Worktree-/Azure-Lücke wie `AGENTS.md`; sonst konsistent auf `EXECUTION-FIRST-20261121` & `E1/E2/E3`. |
| `.agents/skills/shadow-core-verification/SKILL.md` | 5.329 B / 21.11. 22:49 | ❌ | ✅ | ❌ | ❌ | `F-27`/`F-28` (`28` lokale Crates + `pub mod monitor;`, kein `swarm kill`) fehlt noch explizit; noch Stand vor 22.11. 00:36. |
| `.agents/skills/shadow-evidence-reviewer/SKILL.md` | 2.312 B / 21.11. 22:49 | ❌ | ✅ | ❌ | ❌ | `F-27`/`F-28` und `PKG-28C`/Atlas-Trennregel (Atlas = Doku-Qualität, kein Security-Finding) ergänzen. |
| `.agents/skills/shadow-framework-engineer/SKILL.md` | 3.075 B / 21.11. 22:49 | ❌ | ✅ | ❌ | ❌ | `F-27`/`F-28` + Verweis auf `scripts/release/gitops_guard.py check-protection` ergänzen. |
| `.agents/skills/shadow-indexer/SKILL.md` | 1.845 B / 21.11. 22:49 | ❌ | ✅ | ❌ | ❌ | `F-27`/`F-28` + 3-Worktree-Abgrenzung ergänzen. |
| `C:/Users/User/.codex/AGENTS.md` | 4.107 B / 22.11. 02:51 | ✅ | ✅ | ❌ | ❌ | **Veralteter harter Paketstand in Zeile 9:** `PKG-01..PKG-16 (3515dd0); PKG-17A/B gepusht (ab61bb5)`. Muss auf dynamischen Zeiger `docs/coordination.json#/current_execution` ohne eingefrorene Alt-Hashes umgestellt werden. |
| `C:/Users/User/.codex/agents/shadow-*.toml` (7 Dateien) | 3.169–3.318 B | ✅ (7/7) | ✅ (7/7) | ❌ (7/7) | ❌ (7/7) | Alle 7 TOMLs tragen `F-27`, aber keines kennt `Shadow1-PKG28C-Uebergabe`, Azure `40.90.237.97` oder die 4-Stufen-Trennung. |
| `scripts/release/gitops_guard.py` | 12,8 KB | ✅ (`ok=true`) | — | teilw. | ❌ | `check-protection` besteht live (`28` Crates + `pub mod monitor;` + gültige `coordination.json`/`progress.json`). **4 echte Guard-Lücken:** (1) 0 aktive `.git/hooks/` installiert (`pre-commit` fehlt); (2) keine Blocklist für Ad-hoc-VM-Root-Skripte (`pkg24_*.py`, `pkg24_*.sh`, `vm_*.py`); (3) keine Warnung bei veraltetem `coordination.json#/current_execution.desktop_head` (`36eed4d` vs. `HEAD c8eaacf`); (4) noch kein Host-Trenn-Check (`config/gcp-targets.json` vs. künftiges `config/azure-targets.json`). |

---

## 2. Bestandsaufnahme der 3 Worktrees & 39 lokalen Commits (`a87fc4d..c8eaacf`)

### 2.1 Die 3 Git-Worktrees (`git worktree list -v`)

| Worktree | Branch / HEAD | Abstand zu `HEAD` (`c8eaacf`) | Dirty / Untracked | Rolle & verbindliche Grenze |
|---|---|---:|---|---|
| `C:/Users/User/Desktop/Shadow1` | `feat/movy-01-06-integration` @ `c8eaacf` | `0` (39 Commits ahead of `origin` `a87fc4d`) | **21 `M`**, **51 `??`** | Primärer Entwicklungs-/Integrations-Worktree. **Verboten:** `git add .`, `git add -A`, `git reset --hard`, Direkt-Deploy aus dirty Tree. |
| `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` | `(detached HEAD)` @ `36eed4d` | 2 Commits behind (`700f297`, `c8eaacf`) | **0 `M`**, **0 `??`** (100 % sauber) | Reproduzierbarer Prüf-/Übergabe-Worktree (`docs/reports/PKG-28C-SCHWARM-UEBERGABE.md`). Für Gate-Builds/Tests geeignet; für neue Arbeit zuvor auf benannten Integrationsbranch umstellen. |
| `C:/Users/User/Desktop/Shadow1-main` | `main` @ `0ab16ba` | **103 Commits behind** (`0` ahead) | **5 `M`**, **0 `??`** | Historischer `main`-Stand (enthält kein `§49` und kein `PKG-01..28C`). **5 dirty Dateien:** `AGENTS.md` (`+8/-0`), `docs/progress.json` (`+35/-0`), `implementation_plan.md` (`+9/-0`), `scripts/release/build_release_manifest.py` (`+6/-2`), `tests/test_release_manifest.py` (`+9/-1`). **Niemals blind mergen**; die kleinen `+6/-2` / `+9/-1` Härtungen in `build_release_manifest.py` + Test erst per Patch-Review prüfen und ggf. gezielt portieren. |

### 2.2 Thematische Gruppierung der 39 lokalen Commits (`a87fc4d..c8eaacf`)

Alle 39 lokalen Commits bauen linear (0 Merge-Konflikte, 0 Commits hinter `origin` `a87fc4d`) aufeinander auf:
1. **Offline-Export-, Manifest- & Parity-Härtung (10 Commits):** `8cc706b`, `2dee06f`, `ce38ee9`, `3f938a1`, `b717b5a`, `af5e987`, `581ef27`, `9434501`, `43e59e1`, `b224cf0`.
2. **Packaging, Telemetrie & Solver/Movy Fail-Closed (6 Commits):** `f9332f4` (FastAPI), `e18c36a` (Pyth-Mapping im Exporter), `ef552fb` (Movy Trace Fail-Closed), `cad12b8` + `0c5ff01` (Ungrounded-Witness-Corpus-Sperre), `8d45098`.
3. **E1/E2/FP-Trennung, Reward-Verzögerung & Anti-Vacuous-Tests (6 Commits):** `b143eae`, `e3abc5c`, `87fc75e`, `f031358`, `7c945e9`, `0a58ea0` / `cc4456c`.
4. **Hash-/Review-gegatete Knowledge-Stores & Kùzu-IPC (5 Commits):** `18aa072`, `4efe773`, `94fe326`, `e6ed75c`, `0ef8af2`, plus Doku `0fbdc49`.
5. **Quality Atlas & Review-Effort-Leontief (7 Commits):** `4c8d781`, `a723482`, `dc7b2dc`, `776a2b0`, `58077f0`, `29dc342`, **`c8eaacf`** (neu nach `700f297`: `+47/-5` in `research/quality_atlas/{effort_leontief.py,effort_scenarios.json,test_effort_leontief.py}`).
6. **PKG-28C Übergabe & Dispatch (3 Commits):** `c1fdaab`, `36eed4d`, `700f297`.

---

## 3. Vollständige Datei-für-Datei-Entscheidungsmatrix (`Shadow1`)

### 3.1 Alle 21 dirty tracked Dateien (`git diff --numstat` gegen `c8eaacf`)

**Kernerkenntnis:** Nur **4 von 21** Dateien haben überhaupt Commit-Überlappungen mit `a87fc4d..c8eaacf` — und alle 4 sind rein additive oder zeilendisjunkte Hunks (0 semantische Überschreibungen!). **17 von 21** Dateien haben `0` Überlappung (`OVERLAP=0`).

| # | Datei | Diff (`+/-`) | mtime | Überlappung mit `a87fc4d..c8eaacf` | Inhalt / Funktion | Ziel-Commit-Gruppe & Behandlung |
|---:|---|---:|---:|---|---|---|
| 1 | `scripts/pyth_price_info_reader.py` | `+54/-3` | 23.11. 00:36 | `0` | BCS-Decode + Staleness-Check (`price_telemetry_from_object`, `:9005` gRPC) | **Commit A (Pyth BCS/Staleness)** — behalten, mit `pytest tests/test_pyth_price_info_reader.py` abnehmen. |
| 2 | `tests/test_pyth_price_info_reader.py` | `+21/-3` | 23.11. 00:37 | `0` | Negativtest `test_stale_parallax_price_is_not_usable_even_when_bcs_and_feed_match` | **Commit A (Pyth BCS/Staleness)** — zusammen mit #1 committen. |
| 3 | `external_frameworks/movy/crates/movy/src/sui/fuzz.rs` | `+38/-1` | 23.11. 11:20 | `0` | `require_grpc_hydration_or_explicit_graphql` + Unit-Test `grpc_hydration_failure_requires_explicit_graphql_fallback` | **Commit B (Movy gRPC Fail-Closed)** — isolierter Movy-Commit nach `rustfmt` & Linux-`cargo test` in Stufe 2/3. |
| 4 | `rust_controller/src/bandit_policy.rs` | `+32/-0` | 23.11. 13:40 | `0` | `catalog_arm_prior` & `decayed_catalog_prior` (gedämpfter E1-Prior) | **Commit C (PKG-25A Rust UCB/Knowledge/Validation)** — mit #5–#7 + `pkg25_ucb_*.rs` nach `cargo test --offline --locked`. |
| 5 | `rust_controller/src/invariant_synthesizer.rs` | `+4/-0` | 23.11. 05:17 | `0` | `SynthesizedVerificationPlan.score_bonus: f64` | **Commit C (PKG-25A)** — prüfen gegen `cargo check --tests` (Struct-Literale in Tests!). |
| 6 | `rust_controller/src/main.rs` | `+166/-15` | 23.11. 13:36 | `0` | `FrameworkValidationEvidence` (`target_digest`, `witness_digests`, `patched_profit_usd`) & Daemon-Anbindung | **Commit C (PKG-25A)** — zentraler Rust-Hunk; zwingend mit `pkg25_ucb_knowledge_and_parallel_validation.rs` & `v14_zero_mock_and_ucb_regressions` testen. |
| 7 | `rust_controller/src/scheduler.rs` | `+16/-2` | 23.11. 13:41 | `0` | `PKG-25A`: bounded, fail-closed E1 context preference aus Knowledge-Store | **Commit C (PKG-25A)** — zusammen mit #4–#6 committen. |
| 8 | `edge_memory/kuzu_cpg_engine.py` | `+65/-0` | 23.11. 05:08 | `0` | `KuzuCpgEngine.export_live_snapshot()` (lock-freier CPG-Snapshot-Export) | **Commit D (PKG-25B/C Python Kùzu-IPC & Telemetrie)** — schließt CPG-Readback-Lock-Lücke. |
| 9 | `scripts/shadow_movy_l0_l9_engine.py` | `+57/-1` | 23.11. 05:09 | `0` | 8 Hunks (`L2119..2599`): Live-Snapshot-Write & Knowledge-Store-Verdrahtung | **Commit D (PKG-25B/C)** — mit `test_pkg25_kuzu_ipc_and_knowledge_stores.py` prüfen. |
| 10 | `scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py` | `+61/-0` | 23.11. 05:15 | `0` | `probe_kuzu_cpg_live_snapshot` + `probe_kuzu_cpg_counts` | **Commit D (PKG-25B/C)** — Verbraucher zu #8 (`export_live_snapshot`). |
| 11 | `scripts/monitoring/shadow_prometheus_exporter.py` | `+7/-5` | 23.11. 10:22 | **1 (`e18c36a`)** | `get_gate_rejection_metrics` (`L656-678`): `snapshot_counts`-Isolation gegen Fallback-Kontamination | **Commit D (PKG-25B/C)** — **0 Hunk-Konflikt mit `e18c36a`** (andere Zeilen); zusammen mit `test_exporter_summary_fallback_isolation.py` committen. |
| 12 | `scripts/movy_dual_solver_sync_orchestrator.py` | `+110/-0` | 23.11. 05:11 | `0` | `_validated_audit_suite`, `_run_audit_solver`, `_read_audit_state`, `_previous_audit_results` | **Commit D (PKG-25B/C)** — defensive Invarianten-Audit-Schleife; mit `test_pkg25c_defensive_invariant_crosscheck.py` prüfen. |
| 13 | `src/sui_audit_workflow/combinatorics_engine.py` | `+36/-0` | 23.11. 05:11 | `0` | `build_defensive_invariant_verification_suite(invariant_specs)` | **Commit D (PKG-25B/C)** — Producer zu #12. |
| 14 | `src/sui_audit_workflow/nonlinear_graph_engine.py` | `+50/-0` | 23.11. 05:11 | `0` | `analyze_synthetic_dependency_amplification(adjacency_matrix, node_labels, max_hops=3)` | **Commit D (PKG-25B/C)** — zusammen mit #12/#13 prüfen. |
| 15 | `rust_controller/src/scheduler_mmode.rs` | `+118/-0` | 23.11. 23:12 | `0` | 3 neue Unit-Tests für 4D `MapElitesArchive` (`grid_4d_distinct_mission_bins`, `from_json_restores_legacy_3d_cells`, `insert_candidate_uses_4th_novelty_dimension`) | **Commit E (4D MAP-Elites & BQ TVF Tests)** — nach `cargo test --offline --locked scheduler_mmode` separat committen. |
| 16 | `tests/test_pkg23_bq_graph_tvfs.py` | `+180/-41` | 23.11. 23:12 | `0` | Erweiterte DDL-Vertragstests für `cloud_platform/advanced_graph_functions.sql` (`Zero-Belobog`, `shadow-511912`) | **Commit E** — nach `pytest -p no:cacheprovider tests/test_pkg23_bq_graph_tvfs.py` separat committen. |
| 17 | `implementation_plan.md` | `+17/-0` | 23.11. 13:05 | `0` | `## Gap-Matrix-Addendum PKG-25..PKG-28` (`L3521-3537`, READ-ONLY-Audit `shadow-indexer`) | **Commit G (Steuerdokumente, 1 Writer)** — additiv, verlustfrei übernehmbar. |
| 18 | `docs/00-PROGRESS.md` | `+4/-0` | 23.11. 01:52 | `0` | Abschnitt `2026-11-23 | Historische Wissensbasis statt Canary als Architekturbeleg` (`L895-898`) | **Commit G (Steuerdokumente)** — additiv. |
| 19 | `docs/00-AGENT-COMMUNICATION.md` | `+20/-0` | 23.11. 22:46 | **1 (`700f297`)** | 3 additive Claims/Nachweise (`L1568-1587`: historische Wissensbasis, Snapshot-Zeitbelege, UCB-/Knowledge-Tests) | **Commit G (Steuerdokumente)** — rein additiv hinter `700f297`, 0 Konflikt. |
| 20 | `docs/coordination.json` | `+4/-0` | 23.11. 22:46 | **1 (`700f297`)** | Zeiger `historical_knowledge_baseline_2026_11_23` (`L982-985`); **Achtung:** `desktop_head` steht noch auf `36eed4d`! | **Commit G (Steuerdokumente)** — `python -m json.tool` valide; im Commit G gleichzeitig `desktop_head` auf den finalen Commit-Stand nachziehen. |
| 21 | `docs/progress.json` | `+29/-0` | 23.11. 22:46 | **1 (`700f297`)** | Objekt `historical_knowledge_baseline_2026_11_23` (`L1506-1534`; `E2=0, E3=0, full_loop_accepted=false`) | **Commit G (Steuerdokumente)** — `python -m json.tool` valide; rein additiv. |

### 3.2 Alle 51 untracked Einträge in `Shadow1` — Klassifikation & Zielaktion

| Kategorie | Anzahl | Pfade | Entscheidung & Regel |
|---|---:|---|---|
| **1. Neue Code-/Test-Dateien zu Commit C (PKG-25A)** | 4 | `rust_controller/tests/pkg25_ucb_knowledge_and_parallel_validation.rs` (5.873 B), `tests/test_ucb_python_reward_parity_20261123.py`, `tests/test_controller_ucb_receipt_20261123.py`, `tests/test_knowledge_readback_selection_20261123.py` | Nach `@verifier`-Prüfung und grünem Testlauf explizit in **Commit C** aufnehmen. |
| **2. Neue Code-/Test-Dateien zu Commit D (PKG-25B/C)** | 5 | `edge_memory/offline_timeseries_parity.py` (4.501 B), `tests/test_exporter_summary_fallback_isolation.py`, `tests/test_offline_timeseries_parity.py`, `tests/test_pkg25_kuzu_ipc_and_knowledge_stores.py`, `tests/test_pkg25c_defensive_invariant_crosscheck.py` | Nach `@verifier`-Prüfung und grünem `pytest` explizit in **Commit D** aufnehmen. |
| **3. Offline-Zeitbeleg-Audit & Pilot-Research (Commit F)** | 5 Einträge (13 Dateien) | `scripts/reports/audit_snapshot_timestamps.py`, `tests/test_snapshot_timestamp_audit.py`, `research/atlas_batch_pilot/` (3 Dateien, 8 KB), `research/telemetry_presence_check/` (3 Dateien, 10,7 KB), `research/version_map_pilot/` (5 Dateien, 11,1 KB) | Nach Prüfung auf fehlende Secrets/absoluten Pfade als eigener **Commit F** (`research/reports`) versionieren — getrennt von Laufzeit-Code! |
| **4. Partner- & Tagesberichte (`docs/reports/`)** | 11 | `docs/reports/2026-11-22-{antigravity-activation-prompt,consumer-gap-execution-plan,hermes-readiness}.md`, `docs/reports/pkg20-blind-verification-20261122.md`, `docs/reports/2026-11-23-{atlas-batch-0428,jetson-kuzu-direct-0428,jetson-source-inventory-0428,neo4j-direct-0428,quality-atlas-vm,snapshot-zeitbelege,status-bericht-owner}.md` | Nach Secret-/PII-Scan per `gitops_guard.py` gezielt als **Commit F2 (Dated Reports)** versionieren oder bewusst in separatem Doku-Commit bündeln — niemals still in Code-Commits mischen. |
| **5. Ad-hoc VM-Root-Hilfsskripte (NICHT ins Repo-Root!)** | 5 | `pkg24_kuzu_vm.py`, `pkg24_precise_vm.py`, `pkg24_probe_vm.py`, `pkg24_readback_vm.sh`, `pkg24_stage_vm.sh` (9,5 KB total) | **NICHT ins Repo-Root committen!** Vor Bereinigung ins Backup-Archiv / Scratch verschieben (kein Datenverlust, kein Root-Wildwuchs). |
| **6. Audit-Artefakte in `artifacts/` (23.11.)** | 3 | `artifacts/historical-source-inventory-20261030-cd0094a.json`, `artifacts/openclaw-codex-path-audit-20261123.txt`, `artifacts/openclaw-routing-R2218.json` | Bewusst ungetrackt oder nach Redaction-Prüfung (keine lokalen Tokens/Pfade) in `artifacts/` archivieren. |
| **7. Harte Blocklist (NIEMALS stagen / niemals löschen)** | 19 | `artifacts/ref-run-2026-11-18/*` (16 Einträge), `data/memory/cognee_memory.json.legacy_20261030`, `data/memory/sync_delta_log.jsonl.legacy_belobog_quarantine`, `skills/` (1 Datei) | Strikt durch `gitops_guard.py` blockiert (`FORBIDDEN_STAGED_PREFIXES` / `forbidden_legacy_backup`); verbleiben unberührt. |

---

## 4. Verlustfreie Zusammenführungs-Reihenfolge (0 Datenverlust)

Vor **jeder** Staging- oder Commit-Aktion im Haupt-Worktree `Shadow1`:
1. **Vollständiges Backup-Patch- & Untracked-Bundle erstellen** (außerhalb des Repos, z. B. unter `<scratch>/gitops_pre_cleanup_20261123/`):
   - `git -C C:/Users/User/Desktop/Shadow1 diff > pre_cleanup_21_tracked.patch`
   - `git -C C:/Users/User/Desktop/Shadow1 status --short > pre_cleanup_status.txt`
   - Tar-Archiv aller neuen/nicht-blocklist-untracked Dateien (inkl. `pkg24_*.{py,sh}`) + `SHA256SUMS.txt`.
2. **Thematische Einzel-Commits A → B → C → D → E → F → G** mit **strikt explizitem** `git add -- <pfade>` (NIEMALS `git add -A` / `git add .`).
3. **Vor jedem einzelnen Commit Pflicht-Gate:**
   - `python scripts/release/gitops_guard.py check-staged --root C:/Users/User/Desktop/Shadow1 --allow-file <claim.txt>` (Exit `0` erzwingt Allowlist, DB-Schutz, `F-27`/`F-28`, JSON/YAML, Secret-Scan).
   - Zugehörige Unit-/Regressionstests (Rust `cargo test --offline --locked`, Python `.venv/Scripts/python.exe -m pytest -p no:cacheprovider`, Movy `rustfmt --edition 2024 --check`).
4. **Sonderfall `Shadow1-main` (`main` @ `0ab16ba`):**
   - `main` **nicht** blind auf `feat/movy-01-06-integration` rebasen oder mergen.
   - Die 2 echten Tooling-Diffs in `Shadow1-main` (`scripts/release/build_release_manifest.py` `+6/-2` und `tests/test_release_manifest.py` `+9/-1`) separat diffen, prüfen und bei Bedarf als eigenen Patch auf `feat/movy-01-06-integration` übernehmen.

---

## 5. Synchronisationsplan über alle 6 Steuer- & Plattformebenen

| Ebene | Aktueller Ist-Zustand | Synchronisations- & Single-Writer-Vertrag |
|---|---|---|
| **1. Steuerdokumente (`coordination.json`, `progress.json`, `00-PROGRESS.md`, `00-AGENT-COMMUNICATION.md`)** | `coordination.json#/current_execution.desktop_head = "36eed4d"` (hinter `c8eaacf` + 21 dirty Dateien); `state_pointer = docs/progress.json#/pkg28c_atlas_leontief_status`. | **Strikt 1 Writer (`shadow-coordinator` / `@ctrldocs-2`)** nach Abnahme von Commit A–F; alle 4 Dateien in einem atomaren **Commit G** mit `python -m json.tool` (Exit `0`), aktualisiertem `desktop_head`, unveränderten historischen Blöcken und einheitlichem Übergabeformat (`PKG-28C-SCHWARM-UEBERGABE.md:77`). |
| **2. GitHub `origin` (`feat/movy-01-06-integration`)** | `origin` @ `a87fc4d`; lokal 39 Commits voraus (`a87fc4d..c8eaacf`). | Push nach `origin/feat/movy-01-06-integration` **erst** nach (a) grünem Gate-Lauf im sauberen Integrations-Worktree (Stufe 2), (b) `gitops_guard.py check-protection` Exit `0` und (c) ausdrücklicher Nutzerfreigabe (kein Force-Push!). |
| **3. OpenClaw Workboard & Partner-Synchronisation** | Gemeinsame Sync-Karte `default` / `fa5f9e9e-f0e0-413c-b4f5-a776f0926fa8`; Antigravity-Swarm-Board `board.jsonl` (strikt read-only für OpenClaw). | Genau **ein** Referenzeintrag pro abgeschlossenem Paket/Commit auf `fa5f9e9e-...` mit Git-Hash und Evidenzpfad; keine konkurrierenden privaten Status-Markdowns je Agent; `board.jsonl` bleibt exklusiv dem Antigravity-Swarm vorbehalten. |
| **4. Azure DevOps (`W1..W6`)** | `W1` (Migration/Platten/Kosten) strikt getrennt von `PKG-28C` (`PKG-28C-SCHWARM-UEBERGABE.md:3,66,75`). | `W1..W6` bleiben eigene Migration-/Ops-Work-Items mit separater Kosten-, Platten- und Konsistenzfreigabe; Code-Commits `PKG-25..28C` schließen **kein** `W1..W6`-Item ohne Zielhost-Readback. |
| **5. Projektregeln (`AGENTS.md`, `GEMINI.md`, `.agents/skills/*`, `.codex/*`)** | `F-27` fehlt in 4 Repo-Skills; `.codex/AGENTS.md:9` zeigt noch `3515dd0`/`ab61bb5`; Azure `40.90.237.97` & 3. Worktree fehlen überall. | Nach Commit G genau 1 kleiner Regel-Alignment-Commit (`rules-v2` + `openclaw-v2` + `verifier`) mit: dynamischem `HEAD`-Check, `F-27`/`F-28` in allen 4 `.agents/skills/`, 3-Worktree- & 4-Stufen-Vertrag, und getrennter Host-Referenz (`GCP shadow-control` vs. `Azure 40.90.237.97`). |
| **6. `.git/hooks/pre-commit` & `gitops_guard.py`** | 0 aktive Git-Hooks; `gitops_guard.py` besteht `check-protection`, hat aber noch keinen Root-Skript- & `desktop_head`-Check. | Lokalen nicht-invasiven Pre-Commit-Hook (ruft `gitops_guard.py check-staged --root .`) einrichten + `gitops_guard.py` um Root-Ad-hoc-Skript-Blocklist (`pkg24_*.{py,sh}`) und `desktop_head`-Warnung erweitern. |

---

## 6. Verbindlicher 4-Stufen-Trennungsvertrag (Entwicklung → Produktion)

```text
Stufe 1: Entwicklungs-Worktree (Shadow1, feat/movy-01-06-integration)
   │  • Disjunkte Datei-Claims, 1 Writer pro Datei, 0 DB-Mutationen
   │  • Backup-Patch vor Bereinigung; thematische Einzel-Commits (A..G)
   │  • Gate: gitops_guard.py check-staged + check-protection (28 Crates + monitor)
   ▼
Stufe 2: Sauberes Integrations- & Gate-Worktree (Shadow1-PKG28C-Uebergabe / Release-Worktree)
   │  • 0 dirty / 0 untracked Dateien (beweist: kein versteckter lokaler Import!)
   │  • Volle Gate-Suite: cargo test --offline --locked, pytest -p no:cacheprovider,
   │    unittest discover research/quality_atlas, rustfmt --check
   │  • Erzeugt deterministisches Manifest:
   │    - scripts/release/gitops_guard.py sync-manifest --range <base>..<head> --output sync_manifest.json
   │    - scripts/release/build_release_manifest.py (hash-gebundene Provenienz)
   │  • Erst jetzt: Nutzer-freigegebener `git push origin feat/movy-01-06-integration`
   ▼
Stufe 3: Canary / Staging auf Ziel-VM (Azure 40.90.237.97 bzw. GCP shadow-control — 1 VM-Owner)
   │  • Pre-Canary-Backup + SHA256SUMS.txt aller zu ersetzenden Binaries/Skripte/Configs
   │  • Transfer + Pflichtprüfung: `gitops_guard.py verify-sync --target-root <staging> --manifest sync_manifest.json` (100 % SHA-256)
   │  • Native Linux-Builds (`-j 4`) & Tests gegen isolierte Staging-Pfade / kopierte Test-DBs (0 Live-DB-Schreibzugriffe!)
   ▼
Stufe 4: Produktive Services (`shadow-*` auf benanntem Zielhost)
      • Atomare Binary-Installation (`install -m 755 ... .new && sudo mv .new /usr/local/bin/...`) + SHA-256-Abgleich
      • Neustart NUR der betroffenen `shadow-*`-Units (laufende unbeteiligte Worker & DBs bleiben intakt)
      • Pflicht-Readback T1/T2 (>= 60 s): `/proc/<pid>/exe` == Ziel-SHA-256, `:9090`/`:9101` HTTP 200, `journalctl` Fehlerzahl,
        E1/E2/E3 ehrlich (`full_loop_accepted` nur bei vollständiger Erfüllung)
      • Sofort-Rollback-Pfad: atomarer `mv` zurück auf Pre-Canary-Binary + Service-Restart bei Gate-Verletzung
```

---

## 7. Offene Grenzen & Beweisstatus (ehrlich)
- **Keine Ausführung in diesem Track:** 100 % Read-Only — kein Backup erstellt, kein Commit durchgeführt, kein Push, kein VM-Befehl, keine DB geöffnet.
- **Live-Bewegung im Worktree:** Zwischen `#327` (`700f297`) und dieser Prüfung landete bereits Commit `c8eaacf` (`research/quality_atlas/effort_leontief.*`) und die mtimes von `scheduler_mmode.rs` & `test_pkg23_bq_graph_tvfs.py` stehen auf `23:12`. Vor Start der Commit-Sequenz A–G muss daher ein kurzer Freeze der Schreib-Agenten auf `Shadow1` vereinbart werden.
- **Ungeprüfte Hunk-Kompilierbarkeit:** Ob die 21 dirty Dateien gemeinsam mit `c8eaacf` fehlerfrei unter Linux-`cargo test` und `.venv`-`pytest` laufen, ist erst durch Track 6 / Stufe 2 (sauberes Gate-Worktree) zu beweisen.
