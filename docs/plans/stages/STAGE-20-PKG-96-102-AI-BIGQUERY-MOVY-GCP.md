# STAGE-20: GCP-Vollausbau, BigQuery AI, 17 Protokolle, Movy/Revela & Zero-JSON (`PKG-96..104`, `v21.0`)

> **Stufen-Verantwortlicher:** `@coordinator` / `OpenClaw`  
> **Kanonisches Master-Kapitel:** [`CAP41`](../sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md)  
> **Zuständige Pakete:** `PKG-96` bis `PKG-104` (historischer Dateiname `STAGE-20-PKG-96-102...md` spiegelt den Initial-Scope; autoritative Gesamtzuteilung umfasst `PKG-96..104` gemäß `config/environments.json` und `CAP41`)  
> **Stand:** 2026-12-08, `v21.0` / `PKG-96..104`  

---

## 1. Kanonische Stufen- & Versions-Zuordnung (`v21.0`)

| Produktversion | Stage | CAP | Kapitel | Paket | Commit | Beleg |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `v21.0` | **Stufe 20** ([`STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md`](STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md)) | [`CAP41`](../sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md) | Kapitel 41 (und Kapitel 41 & 42) | `PKG-96..104` | `13d6ef3c` / `66e06e9a` | [`Prüfbericht 2026-12-08`](../../reports/2026-12-08-graph-and-framework-integration.md) & [`sui_mainnet_offline_bq_vector_seed_manifest.json`](../../../data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json) |

---

## 1. Auftrag / Briefing (Was ist zu tun?)
Die historische 4-Knoten-Topologie ist kein Standalone-Nachweis. GCP und Azure sind getrennt abzunehmen, jeweils mit lokalen Daten, Werkzeugen und eigenem Rechenpfad. PC, Jetson, Vertex und OpenClaw dürfen für den Kernbetrieb nicht erforderlich sein. Die BigQuery-Migration ist ein separater Arbeitsstrang.

## 2. Abnahme-Kriterien (Wann ist es "DONE"?)
1. **`PKG-96` (Fixes & Parity Prep):** `0x6` Clock Mutability in `parallax_fork.rs` gefixt. Z3 Blacklisting-Fehler in `anti_fp_gate.py` korrigiert.
2. **`PKG-97` (GCP Vollausbau):** Alle 33 `move_targets`, der 1.8 GB `checkpoint_full`, Kùzu Store und der `:9101` Exporter sind auf der GCP VM lauffähig; PARALLAX nutzt `:9002`, Movy eigenes GraphQL und Sui CLI eigene freie Ports. Auf jedem Gast `:9005` auf Listener und Protokoll prüfen; ohne Listener ist eine Firewall-Sperre weder bewiesen noch ausgeschlossen.
3. **`PKG-98` (Movy/Revela Integration):** Rust Controller ruft Movy Hydratisierung und Revela Decompilation für PTB-Generierung auf.
4. **`PKG-99` (Zero-JSON Hot Loop):** HDC `512 B` POPCNT via Arrow IPC und SQLite STRICT WAL löst JSON ab.
5. **`PKG-100..102` (BigQuery AI & 17 Protokolle):** Alle 17 Protokolle (inkl. DeepBook v3, Pyth) sind integriert; Google Cyber Sources sind in BigQuery hochgeladen; die Abnahme des optionalen Cloud-Abgleichs ist von der lokalen Funktionsprüfung getrennt.
6. **`PKG-103..104` (Gate-C Entkopplung & DuckPGQ/Neo4j BQ-Ablösung):** `E2_tech`-Qualifikation ohne willkürliche Finanzschranken; lokale Offline-Graph-Engines (DuckPGQ + Neo4j 5.26 Dual-Graph) ersetzen fragile BQ-Live-Streams.
7. **Schutzgesetze (`F-27`, `F-28`):** Keine Kùzu/Neo4j Datenbank wurde resettet (`0` Resets). 28 Crates erhalten.
8. **CI/CD:** SonarQube PR `#3` ist durchgängig, GitHub Actions / GitLab MR sind grün.

## 3. Disjunkte Datei-Claims (Single-Writer-Prinzip)
- `@coordinator` (bzw. via OpenClaw): `scripts/cloud_migration/migrate_to_ersin_gcp.py`, `docs/plans/stages/STAGE-20...md`
- `@rust-leiter`: `rust_controller/src/parallax_fork.rs`, `rust_controller/src/scheduler.rs`, `rust_controller/src/main.rs`, `rust_controller/src/framework_adapters.rs`
- `@graph-leiter`: `edge_memory/kuzu_cpg_engine.py`, BigQuery Schema Migration

## 4. Unmittelbare nächste Schritte für OpenClaw / Swarm
1. **Commit PKG-96/97:** Fix der `SharedObjectMutability` (C1) und Bereitstellung der GCP Parity Skripte.
2. **Commit PKG-98:** Erweiterung des `vm_execution_bridge.rs` für Movy / Revela.
3. **Commit PKG-99:** Ablösung von JSON durch Arrow IPC / SQLite WAL.
4. **Validierung:** `pytest`, `cargo test`, `gitops_guard` ausführen.
