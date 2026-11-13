# GEMINI.md: Project SHADOW Gemini Directives & System Context

Gemeinsamer aktueller Einstieg: `docs/00-EDITOR-HANDOFF.md`. Fatma-Laufzeitbestand ist Wiederherstellungsquelle; aktuelles Ziel, Datasetbindung und Belege aus Konfiguration/Fortschritt lesen.

## Gemeinsame Koordination (aktueller Nutzerauftrag, 13.11.2026)

Vor Änderungen `docs/progress.json` und `docs/system-context.json` lesen; anschließend nur den zuständigen Strang in `docs/coordination.json` und relevante Symbole laden. Der Master bleibt Architekturgrundbuch; alte Benchmark-/Erfolgsangaben sind keine aktuellen Laufnachweise. Aktuelle Projekt-/Konto-/Bucket-Zuordnung ausschließlich aus `config/gcp-targets.json`.

GitHub Copilot besitzt Migration, Cloudkopien, Abschaltung und Kostenabschluss (W1). Codex koordiniert und bearbeitet Index/CI sowie ausdrücklich beanspruchte Codepfade. Keine parallele zweite Migration. W2/W4/W5 sind ohne Claim und Laufbeleg noch nicht gestartete Rollen. DevOps-Tasks1–6 enthalten Vorgänger und Akzeptanzkriterien. Voller Ablauf: `docs/00-EXECUTION-AND-COORDINATION.md`; Schnittstellen/35Rust-Pakete: `config/system-contracts.json`.

Kandidaten, Schätzwerte und synthetische Ergebnisse nie als verifizierte Funde behandeln. Neue Änderungen müssen auf dem aktuellen gemeinsamen `main` oder einem expliziten, nachvollziehbaren Reviewbranch basieren. Historische Worktrees nicht pauschal mergen; neuere Dateien und ungesicherte Arbeit erhalten.


**Projektzuordnung:** `config/gcp-targets.json` | **Kontext:** `docs/system-context.json`
**Referenzen:** [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md) &bull; [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md) &bull; [README.md](file:///C:/Users/User/Desktop/Shadow1/README.md)

---

## 1. Zero-Belobog Doktrin (Strikte Systemregel)
> [!IMPORTANT]
> **ZERO-BELOBOG DOCTRINE:** Wir nutzen Belobog nicht mehr (`wir nutzen belobog nicht mehr, wir lassen belobog erstmal raus`). Aktives Fuzzing und Concolic-Execution erfolgen ausschließlich über **Movy v0.0.4 Sovereign Core (20 Crates & CLI-Subcommands)** zusammen mit den **8 orthogonalen Verifikationsframeworks**:
> 1. **Movy v0.0.4 Sovereign Core** (`movy sui fuzz`, `movy sui test`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`, `movy sui static-analysis`, `movy analysis export-repo-info`, `call-graph`, `type-graph`)
> 2. **Asymptotic `sui-prover` v1.5.3 + Boogie v3.5.8** (MSL Formal Bytecode Verification, `#[ext(spec(prove))]`)
> 3. **Certora `cvlm`** (`cvl-move-proto`, Invarianten & Horn Clauses)
> 4. **Dual-Solver 256-Bit `QF_BV` SMT Racer** (`cvc5 1.4.2` + `Z3 4.11.2/4.13.4`, ~10 Hz Boundary Solving)
> 5. **`Revela` Decompiler** (Stackless CFG Recovery & $V_1 \to V_n$ Upgrade Diffs)
> 6. **`MoveScanner`** (12 kanonische Sicherheits-Templates `CAP-01..TIME-12`)
> 7. **`Skry` Datalog** (Soufflé/Ascent relationale Fakten-Extraktion & 8 strukturelle Kantentypen)
> 8. **`Knowdit` / ReX / ItyFuzz** (AST/Semantische Wissensgraphen & Suffix-Chaining)
> 9. **`PARALLAX / sui-fork-real`** (Pure HTTP/2 Tonic gRPC Ports `:9002` CP 339738000 & `:9005` CP 341905794)

---

## 2. Der Interleaved Closed-Loop Kognitionszyklus
Die Verifikation und Wissenssynthese folgt dem strikten **`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`** Regelkreis:
- **Phase 1 (COGNITIVE 1 — Static Extraktion & Recall):** Episodischer Abruf aus Cognee & Cloud Spanner, Revela Stackless CFG, MoveScanner Templates, Skry Datalog Fakten (`1.420+`), Target Isolation Gate (`Gate A`). Output: `796` CPG-Ziele.
- **Phase 2 (COGNITIVE 2 — Invarianten-Planung & Spec-Synthese):** Bipartites semantisches Matching (Knowdit), 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix Injection (`wormhole::parse_and_verify` $\to$ `pyth::create_price_infos_hot_potato` $\to$ `pyth::update_single_price_feed` $\to$ `pyth::destroy`), `property_spec.rs` (7-Artefakt-Compiler).
- **Phase 3 (EXEC — Parallele Movy Execution & SMT Inversion):** Parallele Movy v0.0.4 Worker auf `/dev/shm` Zero-Copy Snapshots, TreeTracer Pfadaufzeichnung, cvc5/Z3 SMT Pfadinversion, Sui Prover Differenzialbeweise.
- **Phase 4 (COGNITIVE 3 — Gate B, Mirroring & Reverse-ETL):** Bayesian Two-Witness Gate (`Gate B` $\ge 93,46\%$), Anti-Loop Circuit Breaker (`Gate D`), Net Exploitation Check (`Gate C` $> \$100$), Reverse-ETL Rückspiegelung in Cloud Spanner (`ShadowUnifiedGraph`), BigQuery AI (`shadow-9cd16-513712.shadow_asi_arch`), Cognee ECL ($\Delta \text{UCB1} \in [-0.15, -0.40]$) und Sophia III SQLite (`asi_arch_memory.db`).

---

## 3. Direkte Direktiven für Gemini
1. **Keine Spekulation ohne Quellcode-Beweis:** Prüfe stets die kanonischen Dokumente und den tatsächlichen Quellcode.
2. **Keine unautorisierten Ressourcen-Änderungen:** Lokaler PC bleibt Control-Plane; schwere Jobs laufen mit Zero-Copy `/dev/shm` und gRPC.
3. **Subagenten & Nachrichten:** Wichtige Ergebnisse immer per `send_message` an den übergeordneten Agenten melden.
