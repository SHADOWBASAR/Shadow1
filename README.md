# Project SHADOW: Sui Move Autonomous Formal Verification & Multi-Graph Audit Engine

Project SHADOW realisiert eine autonome, mathematisch fundierte Sicherheits-, Kartografie- und Verifikations-Engine für Sui Move Smart Contracts und Cross-Protocol-DeFi-Systeme. Der Kern verbindet **8 orthogonale Verifikations-Frameworks** rund um **Movy v0.0.4 Sovereign Core** (Zero-Belobog: `Movy`, `Triple-SMT Z3+cvc5+Bitwuzla`, `sui-prover/Boogie`, `Skry` Datalog, `Revela`, `MoveScanner`, `Knowdit`, `PARALLAX :9002/:9005/:9006`) mit dem **vollständigen kognitiven Multi-Graph- & Gedächtnis-Ring** (**LadybugDB v0.24** AST/CFG/CPG + `W1..W11` Arrow IPC v2, **Sophia III** Episoden-Gedächtnis, **Cognee ECL** Bandit-Feedback, **HelixDB** 4096-Bit-HDC, **PUMA** `.metta`, **Graphnosis** `.gai`, **Neo4j L3** Dual-Graph, **BigQuery-Mirrors** `373.740` + `5` Knowledge Stores) und adaptiver Mathematik (**Supra-DIIM / Sparse-Leontief**, **SPA**, **Eisenberg-Noe**, **Woodbury**, **1-Hodge**, **Bivariate Gauss-Kopula**, **Eckhardt-Lee**, **Event-Reset Contextual UCB1** & **Jetson CUDA 13.2**).

## Kanonischer Einstieg für Menschen & Agenten (O(1), 0 Vollkontext-Zwang)

1. **Projektstruktur & Navigation:** [docs/00-NAVIGATION-HUB.md](docs/00-NAVIGATION-HUB.md#projektstruktur) (vollständige Ordner- & Komponenten-Karte).
2. **Leitregeln & Governance:** [AGENTS.md](AGENTS.md), [GEMINI.md](GEMINI.md) und [.agents/rules/00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md) (`F-27`/`F-28`, `E1–E3`, Single-Writer).
3. **O(1) Memory, Kapsel & AST-Index (zuerst lesen!):** [docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json), [docs/00-MASTER-INDEX.json](docs/00-MASTER-INDEX.json) und [docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json](docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json).
4. **Aktiver Auftrag & verifizierter Fortschritt:** [docs/coordination.json](docs/coordination.json), [docs/progress.json](docs/progress.json), [docs/00-PROGRESS.md](docs/00-PROGRESS.md) und [docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md](docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md).
5. **Aktive 4-Node-Topologie (dynamisch, keine Alt-IPs hardcoden):** [config/azure-targets.json](config/azure-targets.json) & [config/environments.json](config/environments.json) — Azure Primary `172.191.172.47` (`shadow-azure-primary`), Azure Secondary `20.121.136.17` (`shadowvm2`), Jetson Orin `192.168.178.36` (CUDA 13.2), LAN-PC `192.168.178.61` (Neo4j `:17687` / Cognee `:18011`).
6. **Modulare Architekturkapitel (`CAP32–CAP44`, `STAGE-*`) & ungekürzte Master-Bücher:** [docs/plans/sections/README.md](docs/plans/sections/README.md), [docs/00-MASTER-ARCHITECTURE-PLAN.md](docs/00-MASTER-ARCHITECTURE-PLAN.md) (`§1–§62`, inkl. `§49.4–§49.6` Framework-/Graph-/Bandit-Matrix, `§61–§62` v29.1-Überführung & aktive 4-Node-Ist-Topologie, `§62.1` M-24-Gesamt-Mermaid) und [implementation_plan.md](implementation_plan.md) (inkl. Kapitel 56 & `§56.2` M-24-Gesamt-Mermaid).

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

## SHADOW v29.1 — Komponenten-, Topologie- und Super-Arm-Vertrag (PKG-154)

Dieser Abschnitt ergänzt die bestehende Projekt- und Historiennavigation. Er kürzt oder ersetzt keine historischen Pläne und ist keine eigenständige Laufzeit-, E2- oder E3-Abnahme. Der verbindliche Ausführungs- und Evidenzstatus bleibt in docs/coordination.json, docs/progress.json und docs/00-PROGRESS.md.

### Zielknoten und Graphbasis

| Rolle | Zieladresse | v29.1-Komponentenvertrag |
| --- | --- | --- |
| Azure VM1 / Primary | 172.191.172.47 | Orchestrierung, formale und statische Verifikation, kanonische IPC-/Arrow-Artefakte und generationengebundene Readbacks. |
| Azure VM2 / Secondary | 20.121.136.17 | Heavy-/Non-Fuzz- und Decompile-Arbeitslasten mit denselben Schema-, Offline- und Patched-Control-Verträgen; keine Annahme eines abgeschlossenen Deployments allein aus Erreichbarkeit oder Buildstatus. |
| Jetson Orin / Edge | 192.168.178.36 | CUDA-/Sparse-Leontief-/Sheaf-Priors und GPU-Telemetrie für nachgelagerte, revisionsgebundene Leser. |

LadybugDB v0.24 (0.24.x) ist die primäre eingebettete L2-Graphbasis mit NaviX und Arrow IPC v2. Bestehende Kùzu-/Neo4j-/Sophia-Strukturen bleiben gemäß F-28 erhalten; Legacy-Kùzu-Artefakte sind Read-only-Bestand, kein Reset- oder Löschziel. F-27 bleibt mit 28 gebundenen lokalen Crates und pub mod monitor; unverändert.

### Super-Arm-Kombinationen

Die folgenden Super-Arm-Kombinationen bündeln vorhandene Komponenten zu prüfbaren Arbeitsprofilen. Sie sind keine neuen Rust-Crates und keine automatische Hochstufung von Kandidaten oder Telemetrie zu E2/E3.

| Super-Arm | Kombination | Verbindlicher Effekt und Schutz |
| --- | --- | --- |
| Formal-Triple | Movy v0.0.4 + cvc5 + Z3 + Bitwuzla + QF_BV 256 + PARALLAX | Bitwuzla läuft standardmäßig als zusätzlicher Telemetrie-Racer. Ein Bitwuzla-only-SAT erzeugt keinen Legacy-Z3/cvc5-Witness und keine eigenständige E2-Hochstufung; PARALLAX-Replay und Patched-Control bleiben separat nachweispflichtig. |
| Static-Graph | Revela + Tree-sitter-Move + Skry/MoveScanner/Knowdit + LadybugDB v0.24 + Neo4j-Readback | Dekompilierte Dateien, AST/CFG/CPG und W1..W10-Fakten behalten Dateipfad, Modul, Funktion und Provenienz. Ein fehlendes deployed Knowdit-Skript nutzt den In-Tree-Fallback ohne Netzwerk- oder Credential-Erweiterung. |
| Oracle-PTB | Movy-Funktions-/Privilege-Filter + PARALLAX-PTB-Synthesizer + Pyth-Hermes-/Flash-Loan-Strategien + Patched-Control | CLI-valide Movy-Flags bleiben von PTB-Strategienamen getrennt. Jede Kombination benötigt echte Ausführung, nicht-vakuöse Zeugen und eine unterscheidbare Negativkontrolle; keine Mainnet-Transaktion. |
| Non-Fuzz-Offline | Neun Movy-Non-Fuzz-Subcommands + verifizierte env.bin + Grounded-Seed-Filter + Fair-Rotation | Ungültige/ungrounded SMT-Templates werden verworfen, historische Catalog-only-Fehlen wird nur nach Live-Hydrationsnachweis übersprungen, und Exit-/Backoff-/Quarantänezustände blockieren unversuchte Arme nicht. |
| Adaptive-Math | Quality Atlas + Sparse-Leontief Primal/Adjoint + Structural Path Analysis + Event-Reset-UCB/Thompson + Arrow-Metadaten | A[target, source], Primal-/Adjoint-Residuen und die Dualitätsidentität cᵀx = yᵀd bleiben P0-Invarianzen. SPA-Ränge und Adjoint-Vektoren erhalten eine deterministische Feedback-ID ohne die eingefrorenen Prior-Spalten zu verändern. |

### Isolierter v29.1-Komponentencheck

Der folgende Testlauf verwendet ausschließlich synthetische Fixtures, Mocks und temporäre Verzeichnisse; er öffnet keine Produktivdatenbank, keinen Netzwerkendpunkt und keine Mainnet-Transaktion:

    .venv/Scripts/python.exe -m pytest -q tests/test_pkg154_unified_components_and_combinations.py

Komponenten- und Kombinationstests ersetzen weder VM-Readbacks noch Writer→Reader→Effect-Nachweise. E2, E3 und full_loop_accepted werden durch diese Dokumentation oder durch grüne isolierte Tests nicht verändert.
