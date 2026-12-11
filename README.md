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
