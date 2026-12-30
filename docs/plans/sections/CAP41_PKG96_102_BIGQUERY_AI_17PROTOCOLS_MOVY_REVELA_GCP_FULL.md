# Kapitel 41: GCP-Vollausbau, BigQuery-Ersatz via DuckPGQ/Neo4j, 17 Protokolle, volle Movy/Revela-Integration & Gate-C-Entkopplung (`PKG-96..104`, `v21.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** `docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md`
> **Verknüpfte Verträge & Vorgängerkapitel:** [`CAP40`](CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md) &bull; [`STAGE-20`](../stages/STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md) &bull; [`implementation_plan.md` (`Kapitel 41` & `Kapitel 42`)](../../../implementation_plan.md)

---

### Kanonische Stufen- & Versions-Zuordnung (`v21.0`)

| Produktversion | Stage | CAP | Kapitel | Paket | Commit | Beleg |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `v21.0` | **Stufe 20** ([`STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md`](../stages/STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md)) | [`CAP41`](CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md) | Kapitel 41 (und Kapitel 41 & 42) | `PKG-96..104` | `13d6ef3c` / `66e06e9a` | [`Prüfbericht 2026-12-08`](../../reports/2026-12-08-graph-and-framework-integration.md) & [`sui_mainnet_offline_bq_vector_seed_manifest.json`](../../../data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json) |

---

### § 41.1 Voller Ausbau der GCP VM (`12 vCPU / 112 GiB`) & Port-Rollen
- **Move Targets & Checkpoint Full:** Transfer aller 33 `move_targets` (zuvor nur auf Azure) sowie des 1.8 GB großen `checkpoint_full` auf die GCP VM `shadow-spot-control` (`34.179.193.198`).
- **Verbindliche Port-Rollen:**
  - `:9002`: PARALLAX Sui CLI Unpatched Fork (`sui.rpc.v2`, Checkpoint `341905794`).
  - `:9005`: **FREI** (vollständig vom Fuzzing-Pfad entkoppelt; kein Zwangskanal mehr).
  - `:9006`: Patched Control Fork Overlay (`D_patched != D_unpatched`).
  - Movy hydratisiert über öffentliche Sui gRPC/GraphQL-Endpunkte direkt in `env.bin` unter Einbindung echter 149-Byte Pyth-Preise.
- **Exporter:** `:9101` Prometheus Exporter auf GCP analog zu Azure konfigurieren (`:9090` Controller).

### § 41.2 Nativer BigQuery-Ersatz via DuckPGQ, Neo4j & Offline-Vektorsaat (373k Corpus)
- **Vollständige Entkopplung von Cloud-Egress & Quotas:** Anstelle fragiler Live-Streaming-Queries gegen BigQuery nutzt das System die voraggregierte Offline-BQ-Vektorsaat ([`data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json`](../../../data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json), `114` Dateien, `74.652` Zeilen Vektoren und Metadaten).
- **Lokale Graph-Engines:**
  - **DuckPGQ:** SQL/PGQ-konforme Graph-Musterabfragen auf tabularisierten Edge-Listen direkt im lokalen Speicher ohne Netzwerklatenz.
  - **Neo4j 5.26 Dual-Graph:** Auf GCP Node 2 `35.234.72.132` (Frankfurt Tunnel `:7474`/`:7687`) und LAN PC `:7474` (historische Azure-Instanz `40.90.237.97` dealloziiert/archiviert), synchronisiert über `sync_unified_multi_graph.py`.
  - **Kùzu CPG (`kuzu_cpg.db`):** 64-dimensionale CPG-Vektoren für semantisches Mapping (`vector_boost_by_target`).
- **Prioritäts-Einstufung:** BQ-Saatgut dient strikt als Vorfilter (`E1_OFFLINE_BQ_PRIOR`, gedeckelter Bonus `<= 0.15/(1+pulls)`), niemals als eigenständiger Verifikationsbeweis.

### § 41.3 17 Protokolle & Volle Movy CLI Integration
- **DeepBook v3 & Pyth:** Lückenlose Integration ohne Mocking. Alle 17 Protokolle (`PROTOCOLS_17`) müssen im Python-Subsystem und Rust-Controller verfügbar sein.
- **Movy 600+ Funktionen:** Erschließung aller Movy-Unterbefehle (nicht nur Fuzzer), inkl. PTB-Erstellung (TransactionData::V1), Hydratisierung, Tracing.
- **Revela Decompilation:** Systematischer Einsatz von Revela zur Analyse von V1->V2 Upgrade Skews und Bytecode-Decompilation direkt in Kùzu CPGs.

### § 41.4 Zero-JSON-Hot-Loop (HDC + Arrow IPC + SQLite STRICT WAL)
- **Problem:** Die Nutzung von JSON (`combination_feedback_delta.jsonl`) im Hot Path des Controllers bremst die UCB1-Rückführung.
- **Lösung:** Ersetzung durch 4096-Bit Hyperdimensional Computing (HDC, `512 B` POPCNT), persistiert über SQLite `STRICT` WAL und transportiert via Arrow IPC `5streams`.
- **Rust Controller Update:** Rust-Seite (`scheduler.rs`, `main.rs`) auf HDC Binary-Parser umrüsten.

### § 41.5 Leontief 8-Op Math + UCB1 Integration
- **Eigenständiger Rechenpfad als Abnahmeziel:** Die Berechnung muss auf jeder Cloud-VM ohne Jetson und PC funktionieren; Jetson-GPU-Ergebnisse allein belegen das nicht.
- **Controller-Einbindung:** UCB1 muss die Outputs (Reihen A-F) direkt als Pull-Events und Rewards ohne Score-Explosion (`PKG-92` Fix) übernehmen.
- **Feedback-Verkettung:** Domänenwissen fließt über Kùzu-Graphen und Leontief-Matrizen direkt in die Movy/Revela/Skry-Entscheidungen ein.

### § 41.6 Entkoppeltes Gate C (E2_TECHNICAL_CONFIRMED vs. E3_ECONOMIC_CONFIRMED)
- **E2_TECHNICAL_CONFIRMED (Rein technischer Verifikationserfolg):** Mindestens 2 orthogonale Werkzeugfamilien (z. B. Movy + Z3/CVC5 SMT-Racer ODER Revela + sui-prover) und Nachweis auf ungepatchtem Stand (:9002), der auf Patched Control (:9006) deterministisch verschwindet. **Keine >$100 Finanzschranke!** Reentrancy, Version-Skew, Cap-Leaks und Invariantenbrüche erreichen volles `E2`. UCB1 Reward `0.85`.
- **E3_ECONOMIC_CONFIRMED (Ökonomische Ausbeutbarkeit):** Alle E2-Kriterien plus realer, ungepatchter PARALLAX-Replay auf Checkpoint `341905794` mit Netto-Finanzvorteil `> $100 USD` (149B Pyth-Preise). Auf Patched Control Netto-Gewinn `<= $0.00 USD`. UCB1 Reward `1.00`, Erzeugung von `OfflinePocBundle`.

### § 41.7 OpenClaw Delegation (`127.0.0.1:18790`)
- **Geltungsbereich:** OpenClaw dient Entwicklung, Koordination und Prüfung. Weder das Gateway noch ein KI-Modell ist eine Laufzeitvoraussetzung für die eigenständigen Cloud-VMs.
- **Maßnahme:** Delegierung schwerer oder deterministischer Ausführungs-Aufgaben (`gitops_guard`, Build-Tests, direkte GCP-Deployments) an OpenClaw unter Nutzung der Model Router.
- **Bedingung:** `F-27` (28 Crates Limit) und `F-28` (0 DB Resets) strikt einhalten. Keine Modifikation von Kùzu AST Worktrees durch unwissende Agenten.
