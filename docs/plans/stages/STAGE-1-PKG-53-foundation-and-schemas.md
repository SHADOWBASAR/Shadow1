# Stufe 1 (`PKG-53`) — Projektordner-, Schema-, Navigations- & Worktree-Sanierung

- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§30–§31`, `L1377–L1468`)](../../../shadow1_full_architecture_master_plan.md#L1377-L1468)
- **Umgebungs-Ebene:** `DEVELOPMENT` (`C:/Users/User/Desktop/Shadow1`) — **0 Produktivcode-/VM-Mutationen**
- **Zuständig:** `@coordinator` (`Carbon`) + Low-Cost-Auditors (`egm-zoom-out`, `OpenClaw :18790 shadow-foundry/model-router`) + `@azure-deploy-sync` (Board-Verifikation)

## 1. Exakter Liefergegenstand (`Claim`)
1. **Sauberes Repo-Root & Kernmodul-Sichtbarkeit (`src/sui_audit_workflow`, `rust_controller`, `edge_memory`, `research/quality_atlas`, `crates`, `adapters`, `external_frameworks/movy`, `schemas`, `config`):**
   - Verlustfreie Archivierung aller ungetrackten Root-Einmaldateien (`pkg24_*`, `shadow_pkg24_sync.tar.gz`, `*-openclaw-backup.tar.gz`, `implementation_planwichitgst.md`) nach `artifacts/archive/20261127/` mit SHA-256 `ARCHIVE_MANIFEST.json`.
   - Wiederherstellung von `implementation_plan.md` (`git checkout -- implementation_plan.md`, geschützt in `PROTECTED_PLAN_DOCUMENTS`) + kanonischer Kopf-Router.
   - Reparatur von `skills-lock.json` (invalides Doppel-JSON ab Zeile 147) und Schärfung von `.vscode/settings.json`, `.geminiignore`, `.aiexclude`, `.cursorignore`, `.gitignore`, `.coderabbit.yaml` und `sonar-project.properties` (sodass `external_frameworks/movy/crates` sichtbar/durchsuchbar ist, während `belobog`/`deepbookv3`/`target_*`/`*.tar.gz` ausgeschlossen sind).
2. **Zentrales `schemas/`-Register & Umgebungs-Wahrheit (`config/environments.json`):**
   - Anlage aller 6 Schemata in [schemas/](../../../schemas/README.md) (`sbf_v1_priors`, `arrow_ipc_5streams`, `sqlite_ipc_bus_8tables.sql`, `kuzu_l2_shm_index`, `protocols_17_targets`, `environments_and_worktrees`).
   - Eindeutige Trennung von `DEVELOPMENT`, `GATE_AND_CI`, `STAGING_AZURE`, `PRODUCTION_AZURE`, `PRODUCTION_GCP` und `PROTECTED_REFERENCE` in [config/environments.json](../../../config/environments.json).
3. **Widerspruchsfreie JSON- & Markdown-Weiterleitung auf `shadow1_full_architecture_master_plan.md` (`§0–§31`):**
   - Synchronisation von `docs/coordination.json#/current_execution`, `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`, `docs/00-MASTER-INDEX.json`, `WORKTREE_INDEX.json`, `docs/00-NAVIGATION-HUB.md`, `docs/00-EDITOR-HANDOFF.md#current-dispatch`, `docs/00-MASTER-ARCHITECTURE-PLAN.md` (`L1–L25`), `docs/plans/antigravity-20261124/README.md` und `docs/memory/SWARM_BOARD_AND_WIRING_DIGEST.md`.
   - Strukturierter Board-Anker auf `board.jsonl` für den 10-Spezialisten-Kern (`F-27` gewahrt: `0` Kills).

## 2. Verbindliche Abnahme-Prüfung (`T0`)
```powershell
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/release/gitops_guard.py check-protection
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/release/gitops_guard.py check-doc-integrity
```
Alle JSON-Dateien in Root, `config/`, `schemas/`, `docs/` und `docs/memory/` bestehen `python -m json.tool` mit `0` Fehlern.
