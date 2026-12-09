# Stufe 4 (`PKG-45A/B`) — Move-2024 `tree-sitter-move`, Arrow-Trennung (`ERR-BUS-01`) & 6-Engine Multi-Graph

- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§28.1–28.4`, `L1243–L1335`)](../../../shadow1_full_architecture_master_plan.md#L1243-L1335)
- **Schemata:** [arrow_ipc_5streams.schema.json](../../../schemas/arrow_ipc_5streams.schema.json), [kuzu_l2_shm_index.schema.json](../../../schemas/kuzu_l2_shm_index.schema.json), [protocols_17_targets.schema.json](../../../schemas/protocols_17_targets.schema.json)
- **Umgebungs-Ebene:** `DEVELOPMENT` (`Shadow1`, non-destruktives Upsert — **0 DB-Resets**, `F-28`!)
- **Spezialist (`1` Slot) $\to$ Leiter:** `@pkg-memory-v2` (`Hydrogen High`) $\to$ `@graph-leiter` (`Neon High`)

## 1. Disjunkte Claim-Pfade
- `edge_memory/kuzu_cpg_engine.py` (`PROTOCOLS_17`, Move-2024 `move.so`/`move.dll` CST-Loader, `kuzu_cpg_projection.arrow` `ARROW1` File v2)
- `edge_memory/sync_unified_multi_graph.py` (`PROTOCOLS_17`, Korrektur `haedal`/`volo` Digests, `dual_graph_projection_stream.arrow`, `sync_duckdb_pgq_store()`, Subprozess-isoliertes `LadybugDB`, ungekürztes `ArcadeDB`, `HelixDB` `4096-Bit` HDC)
- `scripts/shadow_movy_l0_l9_engine.py` (vollständig paginierte `W1..W11`-Abfragen: `query_pages_truncated == []`, kohärenter `corpus_sha256` zwischen `kuzu_l2_w1_w10_index.json` und `kuzu_l2_summary.json`)

## 2. Konkrete Umsetzungsinvarianten (`6` aktive Graph-Engines, `0` Kollisionen)
1. **Fix `ERR-BUS-01`:** `kuzu_cpg_projection.arrow` bleibt exklusiv `ARROW1` File v2 (`64-d FLOAT[64]`), während `sync_unified_multi_graph.py` getrennt nach `dual_graph_projection_stream.arrow` schreibt.
2. **Subprozess-Isolation `kuzu` $\neq$ `real_ladybug`:** Jeder `LadybugDB`-Aufruf läuft in einem eigenen Subprozess über Arrow-IPC-Pipe (`0` `pybind11` `"Database"`-Kollision, `0` `shutil.rmtree`).
3. **6. Engine `DuckDB + DuckPGQ` (`sync_duckdb_pgq_store`):** Erzeugt `shadow_pgq.duckdb` für $O(1)$-Sink-Distanz-Abfragen $d_{\text{PGQ}}(i, \mathcal{S}_{\text{econ}})$ an ökonomische Sinks.
4. **Fix `VM-GAP-B` (`12/12` gesunde Kùzu-SHM-Ziele):** Atomare Publikation (`0o644` in `0o750` `/dev/shm/shadow_ipc`) mit `stats.index_complete = true` und `stats.query_pages_truncated == []`.

## 3. Abnahme-Gate (`T1`)
```powershell
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest -q tests/test_pkg31_multigraph_arrow_and_cpg_links.py tests/test_pkg39_zero_json_streaming_supradiim_and_hdc.py
```
