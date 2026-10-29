# `shadow-graph-store` (`crates/graph-store`)

**Rolle in Project SHADOW (v3.0 Master-Architektur):**  
Storage adapters for Kuzu Embedded, Graphnosis .gai, Neo4j 5.26+ Bolt mirror, BigQuery ISO GQL, and 5 Knowledge Stores

- **Kanonische Spezifikation:** `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Sektion 25.6)
- **Gekoppelte aktive Implementierung:** `rust_controller/src/storage_router.rs`
- **Hardware-Regel:** Kompilierung und schwere Tests laufen ausschließlich auf der GCP Spot VM (`shadow-heavy-worker-spot` in `europe-west3-a`, Projekt `shadow-9cd16`).
