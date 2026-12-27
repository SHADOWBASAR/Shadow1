# Project SHADOW: Sui Move Autonomous Formal Verification & Multi-Graph Audit Engine

Project SHADOW realisiert eine autonome, mathematisch fundierte Sicherheits-, Kartografie- und Verifikations-Engine für Sui Move Smart Contracts und Cross-Protocol-DeFi-Systeme. Der Kern verbindet **8 orthogonale Verifikations-Frameworks** rund um **Movy v0.0.4 Sovereign Core** (Zero-Belobog: `Movy`, `Triple-SMT Z3+cvc5+Bitwuzla`, `sui-prover/Boogie`, `Skry` Datalog, `Revela`, `MoveScanner`, `Knowdit`, `PARALLAX :9002/:9005/:9006`) mit dem **vollständigen kognitiven Multi-Graph- & Gedächtnis-Ring** (**LadybugDB v0.24** AST/CFG/CPG + `W1..W11` Arrow IPC v2, **Sophia III** Episoden-Gedächtnis, **Cognee ECL** Bandit-Feedback, **HelixDB** 4096-Bit-HDC, **PUMA** `.metta`, **Graphnosis** `.gai`, **Neo4j L3** Dual-Graph, **BigQuery-Mirrors** `373.740` + `5` Knowledge Stores) und adaptiver Mathematik (**Supra-DIIM / Sparse-Leontief**, **SPA**, **Eisenberg-Noe**, **Woodbury**, **1-Hodge**, **Bivariate Gauss-Kopula**, **Eckhardt-Lee**, **Event-Reset Contextual UCB1** & **Jetson CUDA 13.2**).

## Kanonischer Einstieg für Menschen & Agenten (O(1), 0 Vollkontext-Zwang)

1. **Projektstruktur & Navigation:** [docs/00-NAVIGATION-HUB.md](docs/00-NAVIGATION-HUB.md#projektstruktur) (vollständige Ordner- & Komponenten-Karte).
2. **Leitregeln & Governance:** [AGENTS.md](AGENTS.md), [GEMINI.md](GEMINI.md) und [.agents/rules/00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md) (`F-27`/`F-28`, `E1–E3`, Single-Writer).
3. **O(1) Memory, Kapsel & AST-Index (zuerst lesen!):** [docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json), [docs/00-MASTER-INDEX.json](docs/00-MASTER-INDEX.json) und [docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json](docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json).
4. **Aktiver Auftrag & verifizierter Fortschritt:** [docs/coordination.json](docs/coordination.json), [docs/progress.json](docs/progress.json), [docs/00-PROGRESS.md](docs/00-PROGRESS.md) und [docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md](docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md).
5. **Aktive 4-Node-Topologie (dynamisch, keine Alt-IPs hardcoden):** [config/azure-targets.json](config/azure-targets.json) & [config/environments.json](config/environments.json) — Azure Primary `172.191.172.47` (`shadow-azure-primary`), Azure Secondary `20.121.136.17` (`shadowvm2`), Jetson Orin `192.168.178.36` (CUDA 13.2), LAN-PC `192.168.178.61` (Neo4j `:17687` / Cognee `:18011`).
6. **Modulare Architekturkapitel (`CAP32–CAP44`, `STAGE-*`) & ungekürzte Master-Bücher:** [docs/plans/sections/README.md](docs/plans/sections/README.md), [docs/00-MASTER-ARCHITECTURE-PLAN.md](docs/00-MASTER-ARCHITECTURE-PLAN.md) (`§1–§52`, inkl. `§49.4–§49.6` Framework-/Graph-/Bandit-Matrix) und [implementation_plan.md](implementation_plan.md).

## Unantastbare Schutzregeln

- **F-27 / F-28:** Erhalt aller **28** gebundenen lokalen Rust-Crates (`bound_local_crates_count() == 28` + `pub mod monitor;`) und aller Wissens-/Graphstrukturen (`ladybug_cpg_v27.lbug`, archivierte `kuzu_*`, Neo4j, `asi_arch_memory.db`, `helix_graph_vector.sqlite3`, `cognee_feedback.json`, `move_rules.metta`, `graphnosis.gai`, Swarm-UI; **0 DB-Resets**, **niemals `swarm(action="kill")`**).
- **Sicherheits- & Modul-Sperren:** **0 Mainnet-Transaktionen** (strikt lokale PARALLAX-Forks `:9002/:9005/:9006`); keine Änderungen an Gateway/ACL/Credentials; keine neuen Crates/Module ohne realen Caller, Test und Freigabe.
- **Evidenz-Disziplin:** Strikte Trennung von `E1` (Kandidat), `E2` (2 orthogonale Zeugen-Familien + Patched-Negative-Control, Kopula >= 93,46 %) und `E3` (Mainnet-Checkpoint-Replay > \$100 + Patched-Control + `@verifier`; offizieller Sui-Bounty-Kanal über HackenProof erfordert zusätzlich einen Testnet-PoC). **Zero-Belobog Doktrin** (`Movy v0.0.4` aktiv).

## Lokale Prüfung (Quickstart)

```powershell
# F-27/F-28 Schutz- & Crate-Prüfung + Rust-Check
python scripts/release/gitops_guard.py check-protection
cargo check --manifest-path rust_controller/Cargo.toml
```

Weitere Details, Ordnerkarte und Aufgabenrouting siehe [docs/00-NAVIGATION-HUB.md](docs/00-NAVIGATION-HUB.md).
