# Aktive Ausführungs-Stufen (`docs/plans/stages/`) — Modulare 1-Slot-Pakete für Swarm & OpenClaw

> [!IMPORTANT]
> **Warum dieser Ordner existiert (85 % weniger Kontextverbrauch pro Agent):**
> Kein Spezialist (`@pkg-*`, `@*-leiter`) und kein `OpenClaw`-Lauf (`:18790`) muss jemals `1.468` Zeilen Hauptplan oder `4.623` Zeilen Architektur-Historie auf einmal laden. Jede der **7 Ausführungs-Stufen** aus [shadow1_full_architecture_master_plan.md (`§31.2`)](../../../shadow1_full_architecture_master_plan.md#L1458-L1468) besitzt hier ihr eigenes, zeilen- und schemagenaues Ausführungsdokument (`50–80` Zeilen).

## Verbindliche Leseregel für jeden geweckten Agenten (`3 kleine Dateien = voller Fokus`)

1. **Eigenes Gedächtnis (`~40` Zeilen):** `docs/memory/members/<agent_name>.json` + `read_board(seqs=[<dispatch_seq>])` (**niemals** ungefiltertes `read_board(limit=20..50)`!).
2. **Umgebungs-Wahrheit (`~95` Zeilen):** [config/environments.json](../../../config/environments.json) (`DEVELOPMENT` $\neq$ `GATE_AND_CI` $\neq$ `STAGING_AZURE` $\neq$ `PRODUCTION_AZURE` / `PRODUCTION_GCP`).
3. **Nur die eigene Stufen-Datei (`~70` Zeilen)** + das zugehörige Schema in [schemas/](../../../schemas/README.md):

| Stufe | Datei | Paket(e) | Spezialist (`1` Slot) $\to$ Leiter | Hauptplan-Anker | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Stufe 1** | [STAGE-1-PKG-53-foundation-and-schemas.md](STAGE-1-PKG-53-foundation-and-schemas.md) | `PKG-53` | `@azure-deploy-sync` / `@coordinator` | `§30–§31` (`L1377–L1468`) | **ABGESCHLOSSEN (Verifiziert)** |
| **Stufe 2** | [STAGE-2-PKG-48-branch-shm-and-ci.md](STAGE-2-PKG-48-branch-shm-and-ci.md) | `PKG-48` | `@azure-vm-builder` $\to$ `@azure-deploy-sync` | `§28.3–28.4`, `§30.1–30.2` | **ABGESCHLOSSEN (Lokal verifiziert)** |
| **Stufe 3** | [STAGE-3-PKG-49-protocols17-and-oracles.md](STAGE-3-PKG-49-protocols17-and-oracles.md) | `PKG-49` | `@pkg-movy-v2` $\to$ `@fw-leiter` | `§27.1–27.2` (`L1189–L1240`) | **ABGESCHLOSSEN (Lokal verifiziert)** |
| **Stufe 4** | [STAGE-4-PKG-45-multigraph-and-arrow.md](STAGE-4-PKG-45-multigraph-and-arrow.md) | `PKG-45A/B` | `@pkg-memory-v2` $\to$ `@graph-leiter` | `§28.1–28.4` (`L1243–L1335`) | **ABGESCHLOSSEN (Lokal verifiziert, Board #481)** |
| **Stufe 5** | [STAGE-5-PKG-46-52-nonlinear-solvers-and-crates.md](STAGE-5-PKG-46-52-nonlinear-solvers-and-crates.md) | `PKG-46`, `PKG-52` | `@dept4-math-27` & `@dept2-rust-27` *(Parallel-Disjoint: `0-KB`)* | `§29.1–29.2` (`L1338–L1374`) | **ABGESCHLOSSEN (Lokal verifiziert, Board #494 + 145 Rust / 77 Python Tests grün)** |
| **Stufe 6** | [STAGE-6-PKG-47-51-movy-smt-parallax-igs.md](STAGE-6-PKG-47-51-movy-smt-parallax-igs.md) | `PKG-47`, `PKG-51` | `@dept1-fw-27` & `@dept2-rust-27` *(Parallel-Disjoint: `0-KB`)* | `§28.2`, `§29` #6 (`L1296–L1350`) | **ABGESCHLOSSEN (Lokal verifiziert, Board #495; `movy` Linux-Build auf VM in Stufe 7)** |
| **Stufe 7** | [STAGE-7-PKG-44-gate-ci-and-dual-vm-cutover.md](STAGE-7-PKG-44-gate-ci-and-dual-vm-cutover.md) | `PKG-44` | `@dept5-cloud-27` $\to$ `@coordinator` + `OpenClaw` | `§30.2`, `§31.1–31.2` (`L1411–L1468`) | **ABGESCHLOSSEN (GitHub/GitLab/Sonar PR #3 GRÜN auf `aefe448c`, Dual-VM Azure+GCP live verifiziert, 6-Worker-RAM-Cap + DomainKnowledge + ArcadeDB aktiv; Ops-Rest: Azure `.mv`-Build & `/` Cleanup-OK)** |

### Parallele Disjoint-Slots (Stufe 5–6, `0-KB`-Spezialisten)
- **Slot 5A (`PKG-46`, Python/Math):** Disjunkter Claim auf `research/quality_atlas/**`, `edge_memory/**`, `src/sui_audit_workflow/**` (frischer `0-KB`-Worker unter `@math-leiter`, niemals `> 300 KB` Legacy-Worker wecken).
- **Slot 5B (`PKG-52`, Rust/Crates):** Disjunkter Claim auf `crates/**`, `crates_movy_adapted/**`, `adapters/**`, `agents/**`, `rust_controller/src/**` (frischer `0-KB`-Worker unter `@rust-leiter`).
- **Slot 6A (`PKG-47`, Movy/SMT/Prover):** Disjunkter Claim auf `external_frameworks/movy/**`, `scripts/real_dual_solver_smt_racer.py`, `scripts/movy_dual_solver_sync_orchestrator.py` (frischer `0-KB`-Worker unter `@fw-leiter`).
- **Slot 6B (`PKG-51`, PARALLAX & IG/s):** Disjunkter Claim auf `rust_controller/src/parallax_fork.rs`, `rust_controller/tests/pkg33_*` (frischer `0-KB`-Worker unter `@rust-leiter`).

> **Archiv-Hinweis:** Der Ordner [docs/plans/antigravity-20261124/](../antigravity-20261124/README.md) (`34` Dateien) bleibt als unveränderter Forschungs- und Audit-Quellenbestand vom 23./24.11.2026 erhalten; aktive Ausführungssteuerung läuft ausschließlich über diese `STAGE-1..7`-Dateien + [config/environments.json](../../../config/environments.json) + `docs/coordination.json#/current_execution`.
