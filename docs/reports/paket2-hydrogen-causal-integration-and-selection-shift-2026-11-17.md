# Paket 2 (`B1`, `C1`–`C3`, `D2`): Kausalintegration, MCP/Feedback-Fix & Kontrollierter Cutover

- **Urprünglicher Subagent:** `1123b307-d098-412e-ab6d-d576b989463a` (`Hydrogen-Controller-Knowledge-B1-C-D2`, abgebrochen am `2026-11-17T01:02:14Z` wegen Plattformfehler `unknown model key MODEL_PLACEHOLDER_M528: model not found`)
- **Fertigstellung & Cutover-Nachweis durch Koordinator:** `ARGON` (`fde26d1e-10ed-4d0b-9954-264020de7a88`)
- **Maschinenlesbarer Bericht:** [`paket2-hydrogen-causal-integration-and-selection-shift-2026-11-17.json`](paket2-hydrogen-causal-integration-and-selection-shift-2026-11-17.json)

## 1. Übernommene Vorarbeiten von `1123b307` (vor `MODEL_PLACEHOLDER_M528`)
- Bestätigte `35/35` Paket-3-Python-Tests sowie Rust Workspace / `crates_movy_adapted` / `rust_controller` auf `shadow-control`.
- Verifizierte die exakte `12.458` vs. `12.436` (= `22` `MOD_NAVI_PRIME_DEFENSIVE_AUDIT` / `MOD_NAVI_PRIME_MOCK`) Differenz in `kuzu_db`, live Neo4j `:7474` Multi-Hop-Cypher (`160–1370 ms`), Cloud Spanner `ShadowUnifiedGraph` (`1.670` Nodes, `1.999` Edges, `542` Findings) sowie BigQuery `shadow_asi_arch` (`109` Objekte) + `sui_security_graph` (`2` Objekte); meldete fehlendes `spanner.instances.list`-IAM auf `shadow-worker@...`.
- Fand den `NameError: name 'ROOT_DIR' is not defined` in `src/sui_audit_workflow/mcp_server.py`.

## 2. Durch ARGON abgeschlossene Fixes & Live-Cutover (`D2`)
1. **`rust_controller` (`B1` Prover/Slice-D/Classifier):**
   - `VmExecutionBridge::build_movy_analysis_export_repo_info_args` & `main.rs` normalisieren `sqlite://...` automatisch um `?mode=rwc`.
   - `generate_dynamic_companion_spec_package` legt `companion_specs` auf `/mnt/disks/shadow-data/tmp_prover/companion_specs` (`ext4`) ab und verhindert `Invalid cross-device link (os error 18)` mit `sui-prover --install-dir`.
   - Integer-Division in `verify_prop_oracle_freshness` ersetzt; `"error: prover::ensures does not hold"` in `is_build_or_cli_error` ergänzt.
   - Lokale Tests: `152` (`rust_controller`) + `53` (Root) + `22` (`crates_movy_adapted`); VM-Tests: `155` + `53` + `22`; Release-Binary `/usr/local/bin/shadow-rust-controller` = `e280502b75c66968dbc2b2a1ffd004350ef35c7078048c928670b118e6f74ff0` (Rollback `.pre_cutover_v13.bak` gesichert).
   - **Live-Beweis nach Restart (`PID 2371765`):** `Sui_Move_Prover` läuft gegen `DeepBook_v3` und `scallop_protocol` sauber durch (`status=Completed, process_exit=0, verdict=Verified, paths=3`, `0` EXDEV). `Slice D` meldet nur auf `scallop_protocol` lokalem Move-2024-Bytecode (`revela` `BAD_MAGIC`) weiterhin `exit=101`, ohne `Sui_Move_Prover` zu blockieren.
2. **`sui_audit_workflow` & `sui-shadow-audit-mcp` (`C2`):**
   - `ROOT_DIR` definiert, `cognee_feedback.json` atomar (`.tmp.<pid>` + `fsync` + `os.replace`) gespeichert, Fehler explizit zurückgegeben (`tests/test_mcp_cognee_feedback.py` grün).
   - VM `.venv` (`mcp==1.28.1`, `networkx`, `pandas`, `pyarrow`), `/usr/local/bin/sui-audit-workflow` und `/usr/local/bin/sui-shadow-audit-mcp` installiert und mit realem `stdio_client` über alle `16` Tools geprüft (`sophia_episodes=7312`, `query_defensive_knowledge("oracle freshness")=2`).
3. **Orchestrator, SMT-Racer & 8 Movy-Worker (`D2` / `C3`):**
   - `scripts/real_dual_solver_smt_racer.py` (`31bcc797...`) schreibt `solver_racing_metrics.json` und Witness-Dateien atomar (`0` JSON-Parse-Races nach Restart).
   - `scripts/movy_dual_solver_sync_orchestrator.py` (`7643cda5...`) ergänzt `WORKSPACE_DIR`-Fallback für `/mnt/disks/shadow-data/Shadow1`, wodurch `edge_memory` + `Kùzu L2 Engine` im Daemon wieder sauber synchronisieren (`3.253` Calls, `308` Structs, `172` Skry-Kanten, Neo4j `10.644` Nodes).
   - Alle **8/8** laufenden Movy-Worker nutzen nun `/usr/local/bin/movy` (`eb7ba308...`) **ohne `-f`** und schreiben getrennte `instructions_sum` / `executions_total` / `abort_seeds` / `cycle` in sämtliche 8 `eval.json`.
   - Persistente Rückkopplung im Live-Log nachgewiesen: `DeepBook_v3::fat_loop` zeigt nach Controller-Neustart `total_visits=203->208` und `fb_offset=-0.4000` (`mission_score` `0.5000 -> 0.0500`).
