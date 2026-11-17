# S1 Vollständigkeitsmatrix: Lokal vs. GitHub vs. Cloud-VM (`shadow-control`)

- **Task-ID:** `S1` (Zusatz *„Vollständigkeit lokal, Git und VM vor Aktivierung“*)
- **Verantwortlich:** `ARGON` (`fde26d1e-10ed-4d0b-9954-264020de7a88`)
- **Datum:** `2026-11-17`
- **Maschinenlesbarer Bericht:** [`local-git-vm-completeness-2026-11-17.json`](local-git-vm-completeness-2026-11-17.json)

---

## 1. Drei verglichene Stände

1. **Lokaler Workspace (`C:\Users\User\Desktop\Shadow1`):** Rekonziliert vor Git-Commit (`91 passed, 2 skipped` in `pytest`, `152` `rust_controller` + `crates_movy_adapted` + Root-Workspace `cargo test` grün; `29` ungetrackte temporäre Root-Scratch-Dateien aus dem Workspace-Root ausgelagert).
2. **GitHub (`SHADOWBASAR/Shadow1`, `origin/main` Baseline `e3134f01706c85967ff6868b6dcd0e2b1181a7df`):** Anschließend aktualisiert und per Pipeline `2` (`shadow-ci-github`) + Codespaces verifiziert (siehe `paket-e-ci-codespaces-devops-2026-11-17.json`).
3. **Cloud-VM (`shadow-control`, `shadow-511912`, `europe-west3-a`):** Basis-Checkout `a1a0df417b7eedc99553ff2125047e83d785d071` sauber und zerstörungsfrei mit sämtlichen vereinheitlichten Quellen, `external_frameworks/movy`, `.venv` (`mcp==1.28.1`), `sui-shadow-audit-mcp`, `data/knowledge` und gehärteten Daemons abgeglichen.

---

## 2. Klassifikationsmatrix nach Betriebsbereichen

| Bereich | Status | Lokale Verifikation | VM-Verifikation / Laufzeitbindung |
| :--- | :--- | :--- | :--- |
| **Root-Crates (`16 crates/*`, `adapters/*`, `agents/*`)** | **identisch** (`0` Code-Diffs; `adapters/belobog/*` lokal `bewusst_ausgeschlossen`) | `cargo test --locked --workspace --all-targets`: grün | `cargo test --locked --workspace --all-targets`: `53 passed, 0 failed` |
| **Movy-Adapter (`7 crates_movy_adapted/*`)** | **identisch** (strey VM-Restdatei `generated_invariants.rs` nach `/mnt/disks/shadow-data/legacy_quarantine/` verschoben) | `crates_movy_adapted`: `22 passed, 0 failed` | `crates_movy_adapted`: `22 passed, 0 failed` |
| **Rust Controller (`rust_controller`, `22` `src`-Module)** | **identisch** (`belobog_runner.rs` in VM nach `legacy_quarantine/` verschoben; `test_formal_prover_smt.rs` + `smt_theories/*.smt2` VM-spezifisch für Z3/cvc5) | `--tests --lib`: `152 passed, 0 failed` | `--tests --lib`: `155 passed, 0 failed` (inkl. `test_formal_prover_smt`); `--release` + `/proc/2371765/exe` == **`e280502b75c66968dbc2b2a1ffd004350ef35c7078048c928670b118e6f74ff0`** |
| **Python (`src/sui_audit_workflow`, `edge_memory`, `cloud_platform`, `tests`)** | **identisch** (`147 SAME, 0 ONLY_LOCAL, 0 DIFF`; `5` VM-spezifische Dateien, davon `test_hybrid_cognitive_graph_and_math_loop.py` `historisch_ersetzt`) | `pytest`: `91 passed, 2 skipped` (`Neo4j :7687` & optionales lokales `kuzu`) | `pytest` (11 Suiten inkl. realem `kuzu==0.11.3` 4-Format-Export & Zero-Belobog): **`79 passed, 0 failed, 0 skipped`**; `sui-shadow-audit-mcp` (`16` Tools) über `stdio_client` live grün |
| **`external_frameworks/movy` (v0.0.4 + 31 Patches + `ethnum >= 1.5.3`)** | **identisch** (alle 31 gepatchten Dateien `0` Hash-Abweichung; `upstream_frameworks/movy` sauber nach `Shadow1/external_frameworks/movy` gespiegelt; `407` Source-Files / `1469` Symbole / `10` Cargo-Pakete) | `build_system_index.py`: `407/1469/10`, `0` Parse-Fehler | `build_system_index.py`: `407/1469/10`, `0` Parse-Fehler; `movy-fuzz 9/9`, `movy-replay 5/5`; alle **8/8** `movy`-Worker auf **`eb7ba3087e68c2ceb7961f08bcdfa79f61379c9770305a11a460c1d899513e7f`** ohne `-f` |
| **Steuer-Skripte & Monitoring** | **identisch** für aktive Skripte (`movy_dual_solver_sync_orchestrator.py`, `real_dual_solver_smt_racer.py`, `shadow_movy_l0_l9_engine.py`, `knowdit_rex_ityfuzz_graph_engine.py`, `scripts/monitoring/*`); `scripts/hooks/*` `ONLY_LOCAL`; Legacy-Helfer `bewusst_ausgeschlossen` | `test_movy_dual_solver_orchestrator` grün | `movy_dual_solver_sync_orchestrator.py` (`7643cda5...`), `real_dual_solver_smt_racer.py` (`31bcc797...`), Ops-Agent (`f044f5a9...`), Exporter (`22e49a79...`), Telemetry (`7a0fbee9...`) aktiv |
| **Knowledge, Corpus, Stores & Oracles** | **identisch** für alle statischen Dateien (`data/knowledge/*`, `domain_sources`, `seed`, `data/corpus`, `data/knowledge_stores`, `data/oracles/navi_prime_oracle.move`); **abweichend (Test-Ausgabe)** bei `codex_cli_model_router_synthesis_artifact.json` & `codex_model_router_8_couplings_specs.json` (werden durch `test_canonical_structures.rs` mit OS-/Zeitstempel neu geschrieben) | Statische Kataloge & Seeds geprüft | `query_defensive_knowledge("oracle freshness", top_k=2)` über MCP liefert `2` Treffer |
| **Aktive Datenbanken / Memory-Ringe** | **separater konsistenter Zustand** (kein blindes Überschreiben) | Lokale Kopien nicht auf VM gepusht | `asi_arch_memory.db` (`inode 1312360`, `34,06 MB`, `PRAGMA integrity_check=ok`: `7.328` `sophia_episodes`, `10.627` `cognee_telemetry_events`, `3.667` `verified_findings_v4`, `82` `domain_patterns`, `16` `calibration_pairs`, `489` `multi_defect_combinations`, `23.903` `graph_nodes`, `23.822` `graph_edges`); `latest_verified_bounties.json` (`1.611 B`), `cognee_feedback.json` (`420.089 B`), `solver_racing_metrics.json` (`99.840` Races) |
| **Ausgeschlossene Legacy-Altlasten (`Zero-Belobog` / `§ 6`)** | **`bewusst_ausgeschlossen` / `historisch_ersetzt`** | `adapters/belobog/*`, `scripts/launch_belobog_onchain.py` | `shadow-stage3-5-verifier.service` `inactive/disabled`; `belobog_runner.rs` & `generated_invariants.rs` nach `/mnt/disks/shadow-data/legacy_quarantine/` verlagert; `start_movy_campaign.sh` (`-f`), `two_point_proof.py`, `treetracer_belobog_bridge.py` inaktiv |
