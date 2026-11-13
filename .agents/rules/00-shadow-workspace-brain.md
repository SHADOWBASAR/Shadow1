# Workspace Rule: 00-shadow-workspace-brain

**Lead Architect Directives for Project SHADOW:**
1. **Kanonische Navigation:** Konsultiere stets [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md), [00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md), [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) und [README.md](file:///C:/Users/User/Desktop/Shadow1/README.md).
2. **Zero-Belobog Doktrin:** Wir nutzen Belobog nicht mehr (`wir nutzen belobog nicht mehr, wir lassen belobog erstmal raus`). Aktive Ausführung, Fuzzing und Concolic Inversion laufen ausschließlich über **Movy v0.0.4 Sovereign Core (20 Crates & alle CLI-Subcommands)** zusammen mit den **8 orthogonalen Verifikationsframeworks** (`sui-prover + Boogie`, `Certora CVLM`, `cvc5 + Z3`, `Revela`, `MoveScanner`, `Skry`, `Knowdit`, `PARALLAX / sui-fork-real`).
3. **Geschlossener Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`):**
   - **Cognitive 1 (Static Extraktion):** Sophia III SQLite (`< 0.2 ms`), Revela, Skry Datalog (8 relationale Kantentypen), Target Isolation Gate (`Gate A`). Output: 796 CPG-Ziele.
   - **Cognitive 2 (Invarianten-Planung):** Knowdit Matching, 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix Injection (`wormhole::parse_and_verify` $\to$ `pyth::create_price_infos_hot_potato` $\to$ `pyth::update_single_price_feed` $\to$ `pyth::destroy`), `property_spec.rs` (7-Artefakt-Compiler).
   - **Exec (Parallele Movy Worker):** Parallele Movy v0.0.4 Instanzen auf Zero-Copy `/dev/shm` Snapshots, TreeTracer Pfadaufzeichnung, cvc5/Z3 SMT Pfadinversion, Sui Prover MSL-Beweise.
   - **Cognitive 3 (Gate B, Mirroring & Reverse-ETL):** Bayesian Two-Witness Gate (`Gate B` $\ge 93,46\%$), Anti-Loop Circuit Breaker (`Gate D`), Net Exploitation Check (`Gate C` $> \$100$), Rückspiegelung nach Cloud Spanner (`ShadowUnifiedGraph`), BigQuery AI (`shadow-9cd16-513712.shadow_asi_arch`), Cognee ECL ($\Delta \text{UCB1} \in [-0.15, -0.40]$) und Sophia III SQLite (`asi_arch_memory.db`).
4. **Hardware & Zero-Copy Disziplin:** Lokaler PC bleibt Control-Plane; schwere Fuzzing- und SMT-Jobs laufen mit Zero-Copy `/dev/shm` Memory-Mapping (`memmap2`) und Pure HTTP/2 Tonic gRPC (`sui.rpc.v2`), um RocksDB-Lock-Konflikte zu vermeiden.
5. **Token-Ökonomie & Subagenten:** Komplexe Recherchen an Subagenten (Flash) delegieren; wichtige Ergebnisse stets per `send_message` an den übergeordneten Agenten melden.

## Codex Kontext und globale Werkzeuge
- Der vom Nutzer benannte Architektur-Master ist docs/00-MASTER-ARCHITECTURE-PLAN.md. Root-Duplikate sind keine zusätzliche Statusautorität.
- Lade zuerst die konkrete Aufgabe, betroffene Symbole und passende Masterabschnitte. Lade keine vollständigen Dokumentbäume, JSON-Register oder früheren Logs vorsorglich in den Kontext.
- Wiederverwendbare Skills liegen global unter ~/.agents/skills, Rollen unter ~/.codex/agents und Provider/MCP unter ~/.codex. Projektspezifische Konfiguration enthält keine Zugangsschlüssel.
- Wähle nur die benötigte Rolle und das passende Cloudprofil. Foundry-CLI-Sitzungen nutzen das globale Profil; Rollen erben den Provider der Elternsitzung.
- Python und Rust gehören beide zum System. Behauptungen zu Funktion oder Tests benötigen Quellcode- und Laufnachweise.
- Das gewünschte Google-Konto ist silaeren2018@protonmail.com. Projekt-ID, Region und Zielressource vor Aufrufen explizit auflösen; keine Kontoidentität aus dem Repositorynamen ableiten.
