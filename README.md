# Project SHADOW: Sui Move Autonomous Formal Verification & Bug Bounty Engine

Project SHADOW realisiert eine autonome, mathematisch fundierte Sicherheits-, Analyse- und Verifikations-Engine für Sui Move Smart Contracts und DeFi-Protokolle. Der Kern verbindet deterministische Programmverifikation (SMT-Löser cvc5/Z3, Skry-Datalog-Fakten, MSL-Spezifikationen via Asymptotic sui-prover) mit zustandsbehaftetem Concolic Fuzzing (Movy v0.0.4 Sovereign Core) und adaptiven Wissensgraphen (Kùzu L1/L2/CPG, Neo4j, Sophia III).

## Kanonischer Einstieg für Menschen & Agenten

1. **Projektstruktur & Navigation:** [docs/00-NAVIGATION-HUB.md](docs/00-NAVIGATION-HUB.md#projektstruktur) beantwortet gezielt, wo welche Frage im Checkout beantwortet wird, und enthält die vollständige Komponenten- und Ordnerkarte.
2. **Leitregeln & Governance:** [AGENTS.md](AGENTS.md) und [GEMINI.md](GEMINI.md) definieren verbindliche Schutzgesetze (`F-27`/`F-28`), Evidenzstufen (`E1`–`E3`), 1-Slot-Disziplin und den kanonischen Arbeitsweg.
3. **Aktiver Auftrag & Koordination:** Maßgeblicher Einzelzeiger ist ausschließlich [docs/coordination.json](docs/coordination.json) (`#/current_execution`). Kommunikationsübergaben stehen in [docs/00-AGENT-COMMUNICATION.md](docs/00-AGENT-COMMUNICATION.md).
4. **Umgebungen & Topologie:** Aktive Umgebungen, Hosts und Zonen werden dynamisch über [config/environments.json](config/environments.json) und [config/gcp-targets.json](config/gcp-targets.json) ermittelt (keine statischen IP-Adressen oder veralteten Host-Zuweisungen im Code).
5. **Verifizierter Fortschritt & Nachweise:** Geprüfte Abnahmen und Belege sind in [docs/progress.json](docs/progress.json) und [docs/00-PROGRESS.md](docs/00-PROGRESS.md) dokumentiert.
6. **O(1) Memory & Architektur:** Nach `/compact` oder Neustart zuerst [docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) und [docs/00-MASTER-INDEX.json](docs/00-MASTER-INDEX.json) konsultieren. Vollständige Architekturabschnitte liegen in [docs/00-MASTER-ARCHITECTURE-PLAN.md](docs/00-MASTER-ARCHITECTURE-PLAN.md) und [implementation_plan.md](implementation_plan.md).

## Unantastbare Schutzregeln

- **F-27 / F-28:** Erhalt aller 28 gebundenen lokalen Crates (`bound_local_crates_count() == 28` + `pub mod monitor;`) und aller Wissens-/Graphstrukturen (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, Neo4j, Sophia III, Swarm-UI; 0 DB-Resets). Niemals `swarm(action="kill")` aufrufen.
- **Sicherheits- & Modul-Sperren:** 0 Mainnet-Transaktionen (strikt lokale Forks `:9002/:9005`); keine Änderungen an Gateway/ACL/Credentials; keine neuen Crates/Module ohne realen Caller, Test und Coordinator-Freigabe.
- **Evidenz-Disziplin:** Strikte Trennung von `E1` (Kandidat), `E2` (2 Zeugen-Familien + Negativkontrolle) und `E3` (Mainnet-Fork-Replay > $100 + Patched-Control + Reviewer-Signoff). Movy v0.0.4 aktiv, Belobog ausgeschlossen (Zero-Belobog Doktrin).

## Lokale Prüfung (Quickstart)

```powershell
# Invarianten- & Kompilierungsprüfung
cargo check --manifest-path rust_controller/Cargo.toml
cargo test --manifest-path rust_controller/Cargo.toml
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
