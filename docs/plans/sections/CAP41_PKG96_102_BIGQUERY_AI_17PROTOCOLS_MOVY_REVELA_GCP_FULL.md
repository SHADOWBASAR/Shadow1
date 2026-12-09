# Kapitel 41: GCP-Vollausbau, BigQuery AI Migration, 17 Protokolle, volle Movy/Revela-Integration & Zero-JSON-Hot-Loop (`PKG-96..102`, `v19.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** `docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md`
> **Verknüpfte Verträge & Vorgängerkapitel:** [`CAP40`](CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md) &bull; [`STAGE-20`](../stages/STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md) &bull; [`implementation_plan.md` (`Kapitel 41`)](../../../implementation_plan.md)

---

### § 41.1 Voller Ausbau der GCP VM (`12 vCPU / 112 GiB`)
- **Move Targets & Checkpoint Full:** Transfer aller 33 `move_targets` (aktuell nur auf Azure) sowie des 1.8 GB großen `checkpoint_full` auf die GCP VM.
- **Dienstgrenzen (Soll):** `:9002` gehört zu PARALLAX. Movy benötigt eigenes GraphQL; Sui CLI benötigt separate konfliktfreie lokale Ports. Vor jeder Zuweisung Listener, Prozess, Protokoll und Erreichbarkeit pro Gast prüfen. `:9005` ist kein pauschaler Ersatz. Kein Portwechsel allein aufgrund dieses Plans.
- **Exporter:** `:9101` Prometheus Exporter auf GCP analog zu Azure konfigurieren.

### § 41.2 BigQuery AI Migration & 373k Corpus
- **Datenmigration:** Vollständige Übertragung des 373.740 Datensatz-Corpus auf BigQuery (`shadow_asi_arch`).
- **Optionaler Entwicklungspfad:** BigQuery-Export und Vertex-Experimente sind vom Kernbetrieb getrennt. Fehlende IAM-Rechte blockieren den Export, nicht automatisch die lokale Ausführung auf einer VM.
- **Tooling:** Nutzung von `migrate_to_ersin_gcp.py` für den Transfer von `kuzu_store` und Arrow-Graphen.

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

### § 41.6 OpenClaw Delegation (`127.0.0.1:18790`)
- **Geltungsbereich:** OpenClaw dient Entwicklung, Koordination und Prüfung. Weder der Gateway noch ein KI-Modell ist eine Laufzeitvoraussetzung für die eigenständigen Cloud-VMs.
- **Maßnahme:** Delegierung schwerer oder deterministischer Ausführungs-Aufgaben (`gitops_guard`, Build-Tests, direkte GCP-Deployments) an OpenClaw unter Nutzung der Model Router.
- **Bedingung:** `F-27` (28 Crates Limit) und `F-28` (0 DB Resets) strikt einhalten. Keine Modifikation von Kùzu AST Worktrees durch unwissende Agenten.
