# SHADOW — Komprimiertes Tiefengedächtnis (Swarm `#1–#335`, OpenClaw `c8eaacf` & Vollarchitektur-Synthese)

> **Zweck nach `/compact`:** Diese Datei ergänzt die kurze O(1)-Kapsel (`SWARM_AND_ARCHITECTURE_CAPSULE.json`) um das **tiefe Fachwissen** aller 6 Schwarm-Tracks (`#328–#333`), der `gpt-6.2-astra`-Szenarienprüfung und der `PKG-29..PKG-37`-Umsetzungsarchitektur.

## 1. Persistente Tiefenberichte (lokal & im Backup gesichert)
- Hauptplan (`PKG-29..PKG-37`): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/shadow1_full_architecture_master_plan.md`
- Track 1 (Azure `40.90.237.97` & GCP `shadow-control` + 3-Layer-Isolation): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/plan_track_1_infra_azure_gcp_20261123.md`
- Track 2 (3-Tier Sparse-Leontief + Quality Atlas + Hedge): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/plan_track_2_leontief_atlas_math_20261123.md`
- Track 3 (Kùzu AST/CFG/CPG, 5 Semantikkanten, BQ-Ingest, UNPROVEN!=FALSIFIED): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/plan_track_3_memory_graphs_knowledge_20261123.md`
- Track 4 (Revela, Movy `model.rs:1706`-Fix, Upgrade-Skew, Queue-Consumer L1): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/plan_track_4_frameworks_cartography_movy_20261123.md`
- Track 5 (`@rules`, 3 Worktrees, 39 Commits `c8eaacf`, Dirty-Matrix `A..G`, 4-Stufen-Gate): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/plan_track_5_rules_gitops_worktrees_20261123.md`
- Track 6 (`182` Testdateien / `957` Tests, Voll-CI, `PAIR-01..10`, `KOMB-01..06`, `NEG-01..14`): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/plan_track_6_test_matrix_and_verification_20261123.md`
- Astra Forschungs-Gegenprobe (4-Maps, Non-Vacuity, Kaskaden-Delta `360k->260k`, Szenarien): `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/openclaw_atlas_leontief_scenarios_analysis_20261123.md`

## 2. Kern-Checkliste offener Code-Brüche vor Skalierung (`PKG-29..PKG-37`)
1. **PKG-29 (GitOps):** Backup-Patch -> 6 konfliktfreie Commits `A..G` auf `c8eaacf` -> Clean-Gate in `Shadow1-PKG28C-Uebergabe`.
2. **PKG-30 (Evidenz & Kaskade):** `defensive_math_and_antifp_guard.py:415-432` (`UNCHECKED` statt `True` ohne Z3/SMT), `nonlinear_graph_engine.py:282-294` (marginales Defizit-Delta statt Bestand-Doppelzählung + `truncated`-Flag), `cartography_and_4maps.py` (Receipt-Pflicht + exakte Typ-Tags), `main.rs:3555-3623` (`L1` Queue-Consumer + `UNPROVEN` != `FALSIFIED` + Bandit-Guard bei `StructuralFallbackIncomplete`).
3. **PKG-31 (Kùzu & 5 Stores):** `KuzuL2Graph.close()` vor CPG-Open, 5 Semantikkanten-`MERGE`-Writer, `ingest_bigquery_and_corpus_vectors()`, Rust-Reader auf `kuzu_cpg_live_snapshot.json`.
4. **PKG-32 (Sparse-Leontief & Atlas):** NumPy-CSR Neumann + Adjoint + 5 Guards + 3-Zeiten-Modell + `PrequentialHedgeCalibrator` -> `/dev/shm/shadow_ipc/leontief_atlas_priors.json` (`E1_PRIOR`, 0 neue Crates).
5. **PKG-33 (Kartografie & Movy):** Modul-granulare `immediate_dependencies()`-Closure gegen `model.rs:1706` (`6/13 -> 13/13`), digest-adressiertes `Revela`/`export-repo-info`, `diff_cross_package_upgrade` -> `SharedObjectVersionSkew`, ABI-basierte Laws 2-4, `object_data.rs` ohne Panic, `replay.rs --rpc :9005`.
6. **PKG-34 (Voll-CI):** 100 % Test-Discovery (`582+` Pytest/Atlas + `462+` Rust) + `PAIR-01..10` + `KOMB-01..06` + `NEG-01..14`.
7. **PKG-35 & PKG-36 (Azure & W1):** NSG `:22` sperren, `LinuxDiagnostic` & leere `shadow-gcp-import-500` (`zones: None`) bereinigen, `/srv/shadow/{ref,releases,prod}` + NVMe `/mnt/shadow-stage`, `6` gedrosselte Movy-Worker (`E8ds_v4`) bzw. `12` (`E16ds_v4`), transaktionskonsistenter W1-Export.
8. **PKG-37 (Codebase-Entschlackung, Call-/Schema-Graph & IDE-/Multi-Cloud-Index-Hygiene):** Deterministischer statischer AST/Cargo-Wiring-Scanner (`CODEBASE_WIRING_AND_SCHEMA_GRAPH.json`: alle Aufrufer, Schemas, Dead-Modules & Blast-Radius), `.cursorignore`/`.vscode`-Ausschluss von `artifacts/`/`corpus/`/`cloud_results_backup/`, und saubere `ACTIVE_CORE`-Synchronisation über Foundry IQ, Cosmos DB, Vertex AI Search (`gdk`) und GitHub/DevOps Wiki.


---

## 3. Voll-Synchronisierter Stand `2026-11-24` (`Board #336–#440`, `§0–§26` & `33` Dateien im Kanonischen Plan-Ordner)

- **Kanonischer Plan- & Audit-Ordner im Repo (`33` SHA-256-geprüfte Dateien statt isolierter `scratch/`-Pfade):**
  - Hauptplan (`§0–§26`, `1.182` Zeilen): `docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md`
  - Index & Manifest: `docs/plans/antigravity-20261124/README.md` + `docs/plans/antigravity-20261124/source-manifest.json` (`synchronized_plan_directory_20261124_s26`)
  - Alle 6 Bereichs-Tracks (`plan_track_1..6_*`), alle 5 Abteilungs-Triaden (`triad1_fw_zero_json_bus_20261124.md`, `triad2_rust_zero_json_bus_20261124.md`, `triad3_graph_sql_arrow_vs_arcadedb_20261124.md`, `triad4_live_leontief_atlas_thf_jax_cudax_jetson_20261124.md`, `triad5_1_2_azure_failover_and_zero_json_bus_20261124.md`), Synthesen `H1`/`H2`, alle Atlas-/Leontief-/Framework-/Master-Audits (`audit_leontief_atlas_pilots_vs_masterplan_20261124.md`, `audit_openclaw_missed_atlas_leontief_pilots_20261124.md`, `audit_full_worktree_frameworks_adapters_600fns_20261124.md`, `audit_why_zero_framework_findings_20261124.md`, `audit_master_plan_missing_items_20261124.md`, `audit_and_upload_azure_memory_code_deploy_20261124.md`, `openclaw_framework_einzelabnahme_20261124.md`, `openclaw_master_full_L1_L4600_gap_matrix_20261123.md`, `openclaw_knowledge_store_audit_20261123.md`) sowie die 919-zeilige Forschungsmonographie `Phasenverschobene Multi-Graphen-Kog.md` und `hauptplan zeichung.pdf`.
- **Lokal Verifizierte Stufe 1 (`PKG-29` + `PKG-40` + `PKG-30` — `[PASS]` durch `@rust-pruefer` `#437`):**
  - `data/knowledge/canonical_defect_taxonomy.json` (`30` Klassen `A1–F5`, `6` Kausalkanten, `7` Orakel-Löcher, `10` Akkumulationsmetriken) + `data/knowledge/canonical_finding_key_golden_vectors.json` (`3/3` Byte-Parität Rust $\equiv$ Python).
  - `rust_controller`: `NonVacuityStatus` (`Default = Unchecked`), 3 Bugs in `main.rs:2547–2612` behoben, striktes fail-closed `encode_type_arguments_strict_bcs` in `parallax_fork.rs`, `pkg40_five_checkers_self_audit.rs` (`21/21 PASS`, Cargo `--locked` `141/141 PASS`).
  - Python & Guards: `cartography_and_4maps.py`, `defensive_math_and_antifp_guard.py`, `anti_fp_gate.py`, `gitops_guard.py check-doc-integrity` & `check-protection` (`28` Crates), `build_worktree_ast_and_wiring_index.py` (`< 17 ms` Cold-Query) -> `28/28 PASS`.
- **Ungebremste Gesamtarchitektur `§26` (`Kein Astra-Leistungsdeckel, keine Parallel-Spikes`):**
  - **`41` reale Atlas- & Voll-Proaktive Leontief-Dateien:** `20` in `research/quality_atlas/`, `11` in `atlas_batch_pilot` / `version_map_pilot` / `telemetry_presence_check` + `10` aktive Laufzeit-Module; phasenverschobenes 3-Schichten-Supra-DIIM ($L_{\text{liq}} \times L_{\text{orc}} \times L_{\text{obj}}$, $\gamma_{\text{crit}} = 0{,}5114$, Lag $\tau$) + Eisenberg-Noe + `RedHerring`-Bremse steuert `Movy` & Prover aktiv vor dem Lauf.
  - **Multi-Graph & Hypergraphen (`Zero-JSON`):** `HelixDB` (Rust-Embedded) + `LadybugDB` (`< 15 µs` CPG) + `ArcadeDB` (L3 Multi-Model auf Azure `40.90.237.97`) + `FalkorDB` (`GraphBLAS` Scratchpad) + `DuckPGQ` + `libmdbx` + `TD-Hypergraph/MAGE/HyperRAG-IHM` (n-äre PTBs) + `qFHRR/GHRR/FPE/VFT` (`91,25 MB`, `~2,5 µs`) + `FastTENET` + `THF` (`Wake/Sleep/REM`) + `MAGMA` + `ZenBrain` + `SmarTrim` + `Lobster/xlog` + `PonDeReplay`.
  - **Alle `28+28` Rust-Module & Dual-Cloud-Index:** Sequenzielles Upgrade aller `28` `rust_controller/src/*.rs`-Module & `28` lokalen Crates (`crates/graph-model`, `adapters/rust-fuzz` u. a.) auf Zero-Copy-Traits; Live-Code-/AST-/Wissens-Vektorindex über **GCP Vertex AI Vector Search (`RagCorpus` + Context Cache + BigQuery GQL)** und **Azure Foundry IQ (`shadow-memory-search`) + Cosmos DB + Kusto (`ShadowCallerTrace_CL` / `ShadowAcceptance_CL`)**.
  - **Schwarm-Schutz:** Strikt `max. 1–2` Spezialisten nacheinander (`Neon High` / `Hydrogen High`), absolutes Verbot der Zeichenfolge `at-all`, OpenClaw ausschließlich mit zeilen-/typgenauen `--message-file`-Spezifikationen (`0 %` Antigravity-Quota).


---

## 4. Kanonische Stufen-, Schema- & Board-Struktur `2026-11-27` (`§0–§31`, `Stufe 1–7`, Board `#469`)

- **Einziger kanonischer Hauptplan (`1.468` Zeilen, `12` Zeichnungen):** `shadow1_full_architecture_master_plan.md` (bytegleich in Root, `docs/plans/antigravity-20261124/` und Brain-Artefakt).
- **Modulare 1-Slot-Ausführungsdateien (`85 %` weniger Kontextverbrauch):** `docs/plans/stages/README.md` (`STAGE-1-PKG-53` bis `STAGE-7-PKG-44`, je `~70` Zeilen).
- **Maschinenlesbare Umgebungs- & Schema-Wahrheit:** `config/environments.json` (`DEVELOPMENT != GATE_AND_CI != STAGING_AZURE != PRODUCTION_AZURE / PRODUCTION_GCP != PROTECTED_REFERENCE`) und `schemas/` (`sbf_v1_priors`, `arrow_ipc_5streams`, `sqlite_ipc_bus_8tables.sql`, `kuzu_l2_shm_index`, `protocols_17_targets`, `environments_and_worktrees`).
- **Fokussierter 10-Spezialisten-Kern auf Board `a30795c5` (`0` Kills, `0` Argon, `1` aktiver Slot/Schritt):**
  1. Abt. 1 (Frameworks & 17 Protokolle): `fw-leiter` + `pkg-movy-v2`
  2. Abt. 2 (Rust Controller & 28 Crates): `rust-leiter` + `pkg-rust-v2`
  3. Abt. 3 (6-Engine Multi-Graph & CST): `graph-leiter` + `pkg-memory-v2`
  4. Abt. 4 (Supra-DIIM, Solver & Atlas): `math-leiter` + `mathgraph-v2`
  5. Abt. 5 (Dual-VM, Schemata & CI): `azure-deploy-sync` + `azure-vm-builder`
  *(Flankiert durch `OpenClaw :18790` `gpt-6.2-astra` / `model-router` bei `0 %` Antigravity-Quota und `egm-*` Blind-Auditors).*
