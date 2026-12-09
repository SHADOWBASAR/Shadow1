# STAGE 8 (`PKG-54`): 17-Protokoll-Vollhydrierung auf GCP (`gRPC` + `GraphQL` + `Pyth 12/12`) & `Skry`/`Knowdit`-Live-Gate

- **Zuständiger Oberagent:** `@ober-protokolle-28` $\to$ `@coordinator`
- **Hauptplan-Anker:** `shadow1_full_architecture_master_plan.md` `§32.1`
- **Exklusiver Datei-Claim (1-Writer):**
  - `scripts/ops/install_and_sync_sui_protocols.py`
  - `scripts/pyth_price_info_reader.py`
  - `scripts/knowdit_rex_ityfuzz_graph_engine.py`
  - `tests/test_pkg54_protocols17_pyth_skry_knowdit.py` *(neu)*

## Ist-Befund (verifiziert am `28.11.2026`)
1. Auf GCP `/mnt/disks/shadow-data/move_targets/` liegen `10/17` kanonische Protokolle (`deepbook`, `navi_prime`, `cetus_clmm`, `turbos`, `aftermath`, `scallop_protocol`, `suilend`, `bucket`, `wormhole_bridge`, `x_oracle`), aber **`7/17` fehlen noch als eigene hydrierte Target-Ordner**: `kriya`, `flowx`, `bluefin`, `haedal`, `volo`, `typus`, `nemo`.
2. `/dev/shm/shadow_ipc/pyth_feed_telemetry.json` liefert bereits `ONCHAIN_PYTH_PRICE_INFO` (`price_valid: true`, `observed_price_usd: 0.80864996`), aber `:9101/metrics` meldet noch `shadow_pyth_usable_targets = 0`, weil `movy_control_<target>.json` beim Ziel-Schreiben `observed_price_usd` / `ONCHAIN_PYTH_PRICE_INFO` verliert oder überschreibt.
3. `/usr/local/bin/skry`, `/usr/local/bin/knowdit` und `/usr/local/bin/movescanner` existieren auf GCP, benötigen aber ein hartes Ausführungs- & Output-Gate (reale Faktenzahl `> 0`, kein stilles Verschlucken von Fehlern).

## Konkrete Aufgaben
1. **7 fehlende Protokolle hydrieren (`gRPC :9005` + `Sui GraphQL` Read-Only + `Revela`):**
   - Erweitere `install_and_sync_sui_protocols.py` um einen nicht-destruktiven `--hydrate-missing-on-vm`-Modus, der für fehlende Einträge aus `CANONICAL_17_SUI_PROTOCOLS` die `.mv`-Module über den lokalen `:9005` `GetObject`-Endpunkt (und optional Read-Only Sui GraphQL für SharedObject-/DynamicField-/Upgrade-Metadaten, `0` Mainnet-Tx!) abruft und per `/usr/local/bin/revela` nach `<move_targets>/<slug>/` dekompiliert.
2. **Pyth `12/12` Usability schließen:**
   - Stelle sicher, dass `PythFeedTelemetry` (Python + Rust Consumer-Prüfung) `ONCHAIN_PYTH_PRICE_INFO` inkl. `observed_price_usd` und `feed_ids` verlustfrei in jede `movy_control_<target>.json` propagiert (`0` erfundene Preise; unhydrierte Feeds bleiben ehrlich `UNHYDRATED_AT_CHECKPOINT`).
3. **`Skry` / `Knowdit` / `MoveScanner` Live-Gate:**
   - Prüfe per `search_web` / lokalem CLI-Help die exakten Aufrufparameter von `skry`, `knowdit` und `movescanner`, verifiziere deren Lauf auf GCP gegen reale Move-Pakete und speise deren Fakten in den L2/L3-Ingest ein.

## Abnahme-Gate
- `pytest tests/test_pkg54_protocols17_pyth_skry_knowdit.py tests/test_pyth_price_info_reader.py -q` grün.
- `sonar analyze secrets` ohne Befund; SonarQube-Regeln `S8707`/`S5443`/`S2612` eingehalten.
- Auf GCP: alle `17/17` Protokoll-Slugs unter `/mnt/disks/shadow-data/move_targets/` vorhanden und `shadow_pyth_usable_targets > 0` (`12` aktive Targets).
