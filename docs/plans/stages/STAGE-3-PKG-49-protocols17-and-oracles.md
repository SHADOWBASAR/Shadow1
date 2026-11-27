# Stufe 3 (`PKG-49`) — Durchgängige `17`-Sui-Protokoll- & `4`-Zero-Mock-Oracle-Hydrierung

- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§27.1–27.2`, `L1189–L1240`)](../../../shadow1_full_architecture_master_plan.md#L1189-L1240)
- **Schema:** [protocols_17_targets.schema.json](../../../schemas/protocols_17_targets.schema.json)
- **Umgebungs-Ebene:** `DEVELOPMENT` (`Shadow1`) + lokale Offline-Checkpoints (`0` Mainnet-Transaktionen!)
- **Spezialist (`1` Slot) $\to$ Leiter:** `@pkg-movy-v2` (`Hydrogen High`) $\to$ `@fw-leiter` (`Neon High`)

## 1. Disjunkte Claim-Pfade
- `rust_controller/src/vm_execution_bridge.rs`, `rust_controller/src/framework_adapters.rs`
- `config/frameworks.json` (`13` Verifikationswerkzeuge inkl. `sui-compiler --offline --lint` + `PROTOCOLS_17`)
- `scripts/pyth_price_info_reader.py`, `scripts/movy_dual_solver_sync_orchestrator.py`
- Hydrierungs-Logik in bestehenden `scripts/ops/`-Modulen (kein Skript-Wildwuchs, `F-28`!)

## 2. Konkrete Umsetzungsinvarianten (`0` Fake-Hex, `17/17` real aufgelöst!)
1. **Einheitliche `PROTOCOLS_17`-Tabelle in Rust & Config:** Alle `17` kanonischen Slugs (`deepbook_v3`, `cetus_clmm`, `kriya_dex` + Alias `krya`, `turbos_finance`, `aftermath_amm`, `flowx_clmm`, `navi_lending`, `scallop_protocol`, `suilend`, `bucket_cdp`, `bluefin_perps`, `haedal_lst` `0xbde4ba4c...`, `volo_lst` `0x549e8b69...`, `typus_dov`, `nemo_yield`, `wormhole_bridge`, `x_oracle_suite`) ohne stillen Fallback auf `cetus_clmm`.
2. **Reale `.mv`- & `Revela -b`-Dekompilation:** Fehlende Closed-Source-/Bytecode-Ziele (`flowx_clmm`, `bluefin_perps`, `kriya_dex`, `nemo_yield`, `typus_dov`) werden deterministisch aus dem lokalen Checkpoint-Store (`:9002/:9005`) als `.mv` extrahiert und via `revela -b` (`V1` vs. `V2` Upgrade-Skew) dekompiliert.
3. **Zero-Mock `149B` BCS Pyth-Vertrag:** Alle abgetippten Platzhalter-Hexwerte (`VSUI_USD`, `HASUI_USD`, `NAVX_USD`, `BUCK_USD`) werden restlos entfernt; `VERIFIED_ON_9005_149B_BCS` gilt nur für real auf `:9005` geprüfte `149`-Byte-Objekte + deterministische Dynamic-Field-Auflösung über Pyth-State `0x1f931023...` (sonst `UNHYDRATED_AT_CHECKPOINT`); Staleness relativ zu `checkpoint_timestamp_s` (`1793923544` für CP `341905794`).
4. **Move-2024 Compiler-Linter (`T0`):** `sui move build --offline --lint` strukturiert `unused_capability`, `unconsumed_hot_potato` und `arithmetic_cast` als `13.` Werkzeug in `config/frameworks.json`.

## 3. Abnahme-Gate (`T1 + T2`)
```powershell
cargo test --manifest-path rust_controller/Cargo.toml vm_execution_bridge parallax_fork -- --nocapture
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest -q tests/test_pyth_price_info_reader.py
```
