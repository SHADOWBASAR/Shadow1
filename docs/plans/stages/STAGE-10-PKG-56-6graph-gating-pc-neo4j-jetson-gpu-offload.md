# STAGE 10 (`PKG-56`): 6-Graph-Gating (`Neo4j` GCP+PC, `ArcadeDB`, `LadybugDB`, `HelixDB`, `DuckPGQ`, `Sophia III`) & Jetson Orin CUDA-GPU-Offload

- **Zuständige Oberagenten (disjunkt):**
  - **Slot 10A (`PKG-56A`, 6-Graph & PC-Neo4j):** `@ober-multigraph-6db-28` $\to$ `@coordinator`
  - **Slot 10B (`PKG-56B`, Jetson CUDA `13.2` GPU Offload):** `@ober-jetson-gpu-28` $\to$ `@coordinator`
- **Hauptplan-Anker:** `shadow1_full_architecture_master_plan.md` `§34`
- **Exklusive Datei-Claims (1-Writer, 100 % disjunkt):**
  - **Slot 10A:** `edge_memory/sync_unified_multi_graph.py`, `scripts/shadow_pc_node.py`, `tests/test_pkg56_multigraph_6db_parity.py` *(neu)*
  - **Slot 10B:** `scripts/sync_to_jetson.py`, `scripts/ops/run_jetson_cuda_leontief_worker.py` *(neu)*, `tests/test_pkg56_jetson_gpu_offload.py` *(neu)*

## Ist-Befund (verifiziert am `28.11.2026`)
1. **LAN-PC Graph-Knoten (`192.168.178.41:7474` / `:7687`)** ist **`UP`**, **GCP Neo4j (`:7687`)** hält `49.149` Knoten / `53.112` Kanten, **Azure ArcadeDB (`:2480`)** schreibt aktiv nach `shadow_l3_graph` (`neo4j_updated=true`), aber `duckpgq_nodes`/`duckpgq_edges` stehen in `/dataflow` noch auf `0`, für `HelixDB` fehlt der gefilterte Vektor$\to$Pfad-Paritätstest, und auf Azure fällt `KuzuCache` ohne `movy_l0_l9_status.json` nach dem ersten Read auf `StructuralFallbackIncomplete` zurück.
2. **Jetson Orin (`or@192.168.178.36`, CUDA `13.2`, `6.3 GiB` RAM frei, `275 GiB` NVMe frei)** ist per SSH erreichbar, aber `/home/or/shadow1` steht noch auf dem Stand vom `30.10.`, obwohl sein FP64-`cuSPARSE`-Lauf `3,17x` schneller als CPU ist und die kleinere Azure-VM (`64 GiB`) ideal von iterativen Graph-/Matrix-Berechnungen entlastet.

## Konkrete Aufgaben
1. **Slot 10A (`@ober-multigraph-6db-28`):**
   - Schließe in `sync_unified_multi_graph.py` die Befüllung von `DuckPGQ` (`pgq_nodes > 0`, `pgq_edges > 0`, Beachtung von `ANY SHORTEST`), ergänze den reproduzierbaren `HelixDB` Vektor$\to$Graph-Traversierungs-Paritätstest sowie den kombinierten `ArcadeDB` Graph+Telemetrie-Revisionscheck und prüfe die authentifizierte Projektionsabfrage gegen den erreichbaren LAN-PC `192.168.178.41:7687` (`shadow_pc_node.py`, `0` hartkodierte Credentials — strikt Env-Vars wegen Sonar `S2068`!).
   - Sorge dafür, dass `kuzu_l2_w1_w10_index.json` + `movy_l0_l9_status.json` auch auf Knoten ohne `shadow-movy-engine` (Azure) konsistent erhalten bleiben (`0` DB-Resets, `F-28`).
2. **Slot 10B (`@ober-jetson-gpu-28`):**
   - Aktualisiere `/home/or/shadow1` auf Jetson Orin (`or@192.168.178.36`) verlustfrei (bestehende `Sophia`/`Kùzu`/`Graphnosis`-Dateien niemals löschen, `F-28`!) und richte `run_jetson_cuda_leontief_worker.py` ein, das CSR-Graphen per CUDA `13.2` `cuSPARSE` (mit sauberem CPU-SciPy-Fallback) löst, gegen Residuum `< 1e-9` prüft und signierte `leontief_atlas_priors.{sbf,arrow}`-Artefakte erzeugt.

## Abnahme-Gate
- `pytest tests/test_pkg56_multigraph_6db_parity.py tests/test_pkg56_jetson_gpu_offload.py -q` grün.
- Live-Nachweis von `or@192.168.178.36` (echter GPU-/CSR-Lauf + Arrow/SBF-Readback) und `192.168.178.41:7687` Read-Only-Graphcheck; `0` SonarQube-Issues (`S2068`, `S8707`, `S5443`).
