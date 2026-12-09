# Stufe 13 (`PKG-60`, `PKG-61`): Vollständige `@[plugin:sonarqube]`-Bugbereinigung (`16 -> 0` PR-Issues + SCA), ABI-Multi-Step-PTB-Debug (`:9005`) & 4-Node + `OpenClaw` + `Jetson` Volllauf

- **Modell-Routing:** `Neon` (`gemini-4-neon-high` / `gemini-4-neon-medium`) + `Hydrogen` (`gemini-4-hydrogen-medium`) + `OpenClaw :18790` (`shadow-foundry/gpt-6.2-astra`).
- **Schutzgesetze (`F-27`/`F-28` & `E1–E3`):** `28` lokale Crates + `pub mod monitor;` bewahren; `0` `swarm(action="kill")`; **niemals** literales Broadcast-Token schreiben; `0` DB-Resets; `0` Mainnet-Tx; `0` erfundene `E3`-Befunde.

---

## Live-Diagnose-Befunde aus `@[plugin:sonarqube]` & `:9005` Replay

1. **SonarQube PR `#3` (`16` offene Issues + `1` SCA-Blocker):**
   - `BLOCKER` `python:S3516`: `scripts/monitoring/shadow_dataflow_analytics.py:194` (Methode gibt auf beiden Pfaden denselben Wert zurück).
   - `MAJOR` `python:S8786` (4x ReDoS / Backtracking-Regex): `scripts/ops/hydrate_domain_knowledge_and_kuzu_w.py:643`, `scripts/ops/install_and_sync_sui_protocols.py:272,273`, `edge_memory/kuzu_cpg_engine.py:5217`.
   - `MINOR` `python:S1313` (11x Hardcoded IPs statt `config/environments.json` + Env): `scripts/shadow_pc_node.py:40`, `scripts/ops/sync_swarm_and_architecture_memory.py:554,584,585`, `scripts/monitoring/shadow_runtime_snapshot.py:174,177`, `edge_memory/kuzu_cpg_engine.py:5702`, `scripts/sync_pc_jetson_memory.py:68`, `scripts/sync_to_jetson.py:24`, `scripts/shadow_movy_l0_l9_engine.py:668`.
   - `SCA BLOCKER` `MAL-2025-21003`: `pkg:npm/fs@0.0.1-security` in `external_frameworks/sui-lending-protocol/package.json` (`sonar.sca.exclusions` für Referenz-Fremdpakete + Triage-Nachweis).
2. **`:9005` Move-VM-Diagnose (`PKG-59` -> `PKG-61` Fix):**
   - `&TxContext` / `&mut TxContext` darf in Sui `ProgrammableTransaction` **nicht** als explizites `CallArg` übergeben werden (wird von der Move-VM injiziert $\to$ Ursache von `ArityMismatch in command 0`!).
   - Nicht-`public`-Funktionen bzw. Content-Digests (`0x506a6f14...` bei `Supra`) müssen über reale `.move`-Quellen (`move_targets/<proto>/sources/*.move`), `Move.toml` (`published-at`) und `:9005` `GetObject` auf echte `public`/`entry`-Funktionen und mehrstufige PTBs (`Command 0` Producer $\to$ `Result(0)` $\to$ `Command 1` Consumer) abgebildet werden.
3. **VM-Laufzeit-Defekt:** `asi_arch_memory.db` Schreibrecht für `User` auf `shadow-control` korrigieren (`0` DB-Reset) + `Jetson Orin` CUDA-13.2-Worker aktiv starten & Artefakte rückkoppeln.

---

## Disjunkte 1-Slot-Claims

1. **Slot 13A (`@neon-ober-sonar-fix-28`, `gemini-4-neon-high` + Unteragent `@hydro-sub-sonar-ip-28`, `gemini-4-hydrogen-medium`):**
   - `@neon-ober-sonar-fix-28`: `scripts/monitoring/shadow_dataflow_analytics.py`, `scripts/ops/hydrate_domain_knowledge_and_kuzu_w.py`, `scripts/ops/install_and_sync_sui_protocols.py`, `edge_memory/kuzu_cpg_engine.py`, `sonar-project.properties`, `tests/test_pkg60_sonarqube_zero_issues_and_sca.py`.
   - `@hydro-sub-sonar-ip-28`: `scripts/shadow_pc_node.py`, `scripts/ops/sync_swarm_and_architecture_memory.py`, `scripts/monitoring/shadow_runtime_snapshot.py`, `scripts/sync_pc_jetson_memory.py`, `scripts/sync_to_jetson.py`, `scripts/shadow_movy_l0_l9_engine.py`.
2. **Slot 13B (`@neon-ober-abi-ptb-28`, `gemini-4-neon-high`):**
   - `scripts/ops/verify_e2_ptb_on_parallax_9005.py`, `rust_controller/src/parallax_fork.rs`, `tests/test_pkg59_e2_parallax_ptb_verifier.py`, `rust_controller/tests/pkg60_abi_multistep_ptb.rs`.
3. **Slot 13C (`OpenClaw :18790` `shadow-evidence-reviewer`, `shadow-foundry/gpt-6.2-astra`):**
   - Read-only Code-/ABI-/SCA-Gegenprüfung $\to$ exklusiver Schreib-Claim `docs/reports/2026-11-28-openclaw-live-abi-and-vm-diagnostics.md`.
