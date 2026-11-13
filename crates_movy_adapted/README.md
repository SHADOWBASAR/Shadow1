# crates_movy_adapted: Sovereign Movy v0.0.4 Adapter & Integration Suite

Dieses Verzeichnis dient der sauberen, isolierten und versionierten Adaption unserer **über 20 spezialisierten Rust-Crates** (aus `crates/`, `rust_controller/` und `external_frameworks/belobog/crates/`) für die native Schnittstelle von **Movy v0.0.4** (`BitsLabSec/movy`).

---

## 1. Oberste Sicherheits- & Fallback-Garantie
1. **Kein Überschreiben des alten Systems:**
   - Die ursprünglichen Crates in `crates/`, `rust_controller/` und `external_frameworks/belobog/` bleiben **100% unberührt und intakt**.
   - Sollte jemals ein Problem auftreten, kann das bestehende System (`belobog` + altes Mesh) in weniger als 10 Sekunden reaktiviert werden.
2. **Kein Überschreiben von Funden oder Speichern:**
   - Alle bestehenden Funde, `eval.jsonl` (38,11 Milliarden Instruktionen), `crashes/` (38 Movy-Crashes, 4 Belobog-Crashes), `meta.json` (6,76 MB) und SQLite-/Kùzu-/Neo4j-Datenbanken sind unveränderlich und zusätzlich gesichert in:
     `/mnt/disks/shadow-data/backups/gold_backup_pre_movy_pivot_*.tar.gz` (256 MB Snapshot).

---

## 2. Struktur der adaptierten Module

| Adapter-Modul | Basiert auf Crate / Datei | Neue Rolle mit Movy v0.0.4 |
| :--- | :--- | :--- |
| **`movy_adapter_flash/`** | `belobog/src/flash.rs` | Umschließt Movy-synthetisierte PTBs mit DeepBook v3 / Cetus Flashloans (`borrow_flash_loan` -> PTB -> `repay_flash_loan`). |
| **`movy_adapter_sequence/`** | `belobog/src/sequence.rs` | Erweitert Movys PTB-Generator um 10–15 stufige Sequenz-Mutationen mit dynamischem `Result(i) -> Argument(j)`. |
| **`movy_adapter_dof/`** | `belobog/src/object_sampler.rs` | Harvester für Dynamic Fields, Table- und Bag-Einträge via Sui GraphQL für Movys `--object-mapping`. |
| **`movy_adapter_smt/`** | `belobog/src/solver.rs` & `concolic.rs` | Verbindet Movys `TreeTracer`-Branch-Conditions direkt mit `cvc5 1.4.2` und `Z3 4.11.2` (256-Bit `QF_BV` Racer). |
| **`movy_adapter_oracles/`** | `property-backends/`, `validators/` | Kompiliert die 8 mathematischen Defektmodelle (`M1–M8` / `P1–P8`) als native Move-Orakel in Movys `movy_post_*` Hooks. |
| **`movy_adapter_graph/`** | `graph-store/`, `graph-model/` | Synchronisiert `shadow_unified_graph.sqlite3` in Kùzu L2 (`<15 µs`), Neo4j L3 (`:7687`), Spanner L8 und BigQuery L9. |
| **`movy_adapter_orchestrator/`** | `rust_controller/`, `campaign-controller/` | Nativer Rust-Supervisor zur Prozess-, Ressourcen- und Task-Steuerung ohne langsame Docker- oder Python-Schleifen. |

---

## 3. Dokumentations-Verweise
- Verbindlicher Master-Plan: [`docs/69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md`](file:///c:/Users/User/Desktop/Shadow1/docs/69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md)
- Ungekürzter Master-Ausführungsbaum: [`docs/67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md`](file:///c:/Users/User/Desktop/Shadow1/docs/67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md) (§27)
- Forensischer Bestandsbericht: [`docs/68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md`](file:///c:/Users/User/Desktop/Shadow1/docs/68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md)

