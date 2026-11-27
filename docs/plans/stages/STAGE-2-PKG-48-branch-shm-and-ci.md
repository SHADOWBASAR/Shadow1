# Stufe 2 (`PKG-48`) — Branch-Konsolidierung, SHM-Fix (`ERR-BUS-03`), Exporter-Read-Only & Echte 5-Stage Rust-CI

- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§28.3–28.4`, `§30.1–30.2`, `§31.2`)](../../../shadow1_full_architecture_master_plan.md#L1314-L1421)
- **Schemata:** [sqlite_ipc_bus_8tables.sql](../../../schemas/sqlite_ipc_bus_8tables.sql), [environments_and_worktrees.schema.json](../../../schemas/environments_and_worktrees.schema.json)
- **Umgebungs-Ebene:** `DEVELOPMENT` (`Shadow1`) $\to$ Verifikation in `GATE_AND_CI` (`Shadow1-PKG28C-Uebergabe`)
- **Spezialist (`1` Slot) $\to$ Leiter:** `@azure-vm-builder` (`Neon High`) $\to$ `@azure-deploy-sync` + `OpenClaw` (`model-router`)

## 1. Disjunkte Claim-Pfade
- `rust_controller/src/storage_router.rs` (`effective_ipc_dir()`, `is_canonical_prod_data_root()`, `_sanitize_local_dir()`)
- `scripts/monitoring/shadow_prometheus_exporter.py` (`open_sqlite_ro`, `?mode=ro`, Bolt `ServerAgent` Check `0` `NaN`, `S5131`/`S5443`)
- `config/azure-targets.json` & `config/gcp-targets.json` (`sui-fork-9002/9005`, `shadow-movy-orchestrator`, Release-Pfade)
- `.gitlab-ci.yml`, `.github/workflows/`, `.coderabbit.yaml`, `sonar-project.properties`

## 2. Konkrete Umsetzungsinvarianten (`0` Schein-Jobs!)
1. **Branch-Konsolidierung:** Verlustfreie Vereinigung von `6c1a93d` mit den beiden isolierten Codex-Fixes `589fffe` (*Excess-Mass Weight Floor* $w_{\min} \le 1/K$) und `ab6ce80` (*atomic `os.replace` rollback*) + `a7c4cd2`.
2. **Fix `ERR-BUS-03`:** `SHADOW_DATA_ROOT=/srv/shadow/prod` ohne `SHADOW_IPC_ROOT` behält zwingend `/dev/shm/shadow_ipc` (`0o750`/`0o700`); Allowlist akzeptiert `/srv/shadow/prod`, `/mnt/shadow-stage` und `/mnt/disks/shadow-data/Shadow1_release`.
3. **Echte Stage 3 in `.gitlab-ci.yml`:** Ersetzt das fehlerhafte `python:3.12-slim`-Platzhalter-Image in `rust-controller-and-crates-verify` durch `rust:1.85-bookworm` (`libz3-dev`, `clang`, `pkg-config`) mit echtem `cargo check --manifest-path rust_controller/Cargo.toml --tests --locked` und `cargo test --manifest-path rust_controller/Cargo.toml --lib --locked`.
4. **SonarQube `ERR-SONAR-01..04`:** Exporter öffnet SQLite ausschließlich via `file:...?mode=ro` und setzt `Content-Type: text/plain; version=0.0.4; charset=utf-8` + `X-Content-Type-Options: nosniff`.

## 3. Abnahme-Gate (`T0 + T2`)
```powershell
cargo check --manifest-path rust_controller/Cargo.toml --tests --locked
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest -q tests/test_exporter_movy_liveness.py tests/test_pkg30_gate_unblock_and_zero_json_bus.py
```
