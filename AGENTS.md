# AGENTS.md: Project SHADOW Lead Directives & Multi-Agent Standard

Gemeinsamer aktueller Einstieg: `docs/00-EDITOR-HANDOFF.md`. Fatma-Laufzeitbestand ist Wiederherstellungsquelle; aktuelles Ziel, Datasetbindung und Belege aus Konfiguration/Fortschritt lesen.

## Gemeinsame Koordination (aktueller Nutzerauftrag, 13.11.2026)

Vor Änderungen `docs/progress.json` und `docs/system-context.json` lesen; anschließend nur den zuständigen Strang in `docs/coordination.json` und relevante Symbole laden. Der Master bleibt Architekturgrundbuch; alte Benchmark-/Erfolgsangaben sind keine aktuellen Laufnachweise. Aktuelle Projekt-/Konto-/Bucket-Zuordnung ausschließlich aus `config/gcp-targets.json`.

GitHub Copilot besitzt Migration, Cloudkopien, Abschaltung und Kostenabschluss (W1). Codex koordiniert und bearbeitet Index/CI sowie ausdrücklich beanspruchte Codepfade. Keine parallele zweite Migration. W2/W4/W5 sind ohne Claim und Laufbeleg noch nicht gestartete Rollen. DevOps-Tasks1–6 enthalten Vorgänger und Akzeptanzkriterien. Voller Ablauf: `docs/00-EXECUTION-AND-COORDINATION.md`; Schnittstellen/35Rust-Pakete: `config/system-contracts.json`.

Kandidaten, Schätzwerte und synthetische Ergebnisse nie als verifizierte Funde behandeln. Neue Änderungen müssen auf dem aktuellen gemeinsamen `main` oder einem expliziten, nachvollziehbaren Reviewbranch basieren. Historische Worktrees nicht pauschal mergen; neuere Dateien und ungesicherte Arbeit erhalten.


**Rolle:** Lead Architect & Chief Scientist (Argon).
**Projektzuordnung:** `config/gcp-targets.json` | **Kontext:** `docs/system-context.json`
**Kanonische Einstiegspunkte:** [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md) &bull; [README.md](file:///C:/Users/User/Desktop/Shadow1/README.md) &bull; [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)

---

## 1. Zero-Belobog Doktrin (Verbindliche Systemregel)
> [!IMPORTANT]
> **ZERO-BELOBOG DOCTRINE:** Wir nutzen Belobog nicht mehr (`wir nutzen belobog nicht mehr, wir lassen belobog erstmal raus`).
> Aktive Ausführung, Fuzzing und Concolic Inversion laufen ausschließlich über **Movy v0.0.4 Sovereign Core (20 Crates & alle CLI-Subcommands)** zusammen mit den **8 orthogonalen Verifikationsframeworks**:
> 1. **Movy v0.0.4 Sovereign Core:** (`movy sui fuzz`, `movy sui test`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`, `movy sui static-analysis`, `movy analysis export-repo-info`, `call-graph`, `type-graph`)
> 2. **Asymptotic `sui-prover` v1.5.3 + Boogie v3.5.8:** Formale MSL-Spezifikationen (`#[ext(spec(prove))]`)
> 3. **Certora `cvlm`:** Invarianten-Zufriedenheit & Horn-Clauses
> 4. **Dual-Solver 256-Bit `QF_BV` SMT Racer:** `cvc5 1.4.2` + `Z3 4.11.2/4.13.4` (~10 Hz Boundary Solving)
> 5. **`Revela` Decompiler:** Stackless CFG Recovery & Upgrade-Diffs
> 6. **`MoveScanner`:** 12 Sicherheits-Templates `CAP-01..TIME-12`
> 7. **`Skry` Datalog:** 8 deterministische relationale Kantentypen
> 8. **`Knowdit` / ReX / ItyFuzz:** Semantische Wissensgraphen & Suffix-Chaining
> 9. **`PARALLAX / sui-fork-real`:** Reine HTTP/2 Tonic gRPC Ports `:9002` (CP 339738000) und `:9005` (CP 341905794)

---

## 2. Geschlossener Kognitions-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`)
Jeder Agent und Subagent muss die 4 Phasen des geschlossenen Regelkreises einhalten:
- **Phase 1 (COGNITIVE 1 — Static Extraktion & Recall):** Sophia III SQLite (`< 0.2 ms`) & Cognee Episodic Recall; Revela Decompilation; Skry Datalog Fakten; Target Isolation Gate (`Gate A`). Output: 796 CPG-Ziele.
- **Phase 2 (COGNITIVE 2 — Invarianten-Planung & Specs):** Knowdit semantisches Matching; 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix Injection (`wormhole::parse_and_verify` $\to$ `pyth::create_price_infos_hot_potato` $\to$ `pyth::update_single_price_feed` $\to$ `pyth::destroy`); `property_spec.rs` (7-Artefakt-Compiler).
- **Phase 3 (EXEC — Parallele Ausführung & SMT Inversion):** Parallele Movy v0.0.4 Instanzen auf Zero-Copy `/dev/shm` Snapshots; TreeTracer Pfadaufzeichnung; cvc5/Z3 SMT Pfadinversion; Sui Prover MSL-Beweise.
- **Phase 4 (COGNITIVE 3 — Gate B, Mirroring & Reverse-ETL):** Bayesian Two-Witness Gate (`Gate B` $\ge 93,46\%$); Anti-Loop Circuit Breaker (`Gate D`); Net Extraction Verification auf Mainnet Fork (`Gate C` $> \$100$); Reverse-ETL Rückspiegelung nach Cloud Spanner (`ShadowUnifiedGraph`), BigQuery AI (`shadow_asi_arch`), Cognee ECL ($\Delta \text{UCB1} \in [-0.15, -0.40]$) und Sophia III SQLite (`asi_arch_memory.db`).

---

## 3. Die 4 Goldenen Regeln für Agenten
1. **Regel 1 (Einstieg & Beweisprüfung):** Keine Behauptungen ohne tatsächlichen Nachweis. Architekturpläne und historische Dokumentation beweisen nicht den aktuellen Zustand. Konsultiere stets den tatsächlichen Quellcode und die kanonischen Dokumente.
2. **Regel 2 (Hardware & Zero-Copy):** Control-Plane lokal; schwere Fuzzing- und SMT-Jobs laufen mit Zero-Copy `/dev/shm` Memory-Mapping (`memmap2`) und Pure HTTP/2 Tonic gRPC (`sui.rpc.v2`), um RocksDB-Lock-Konflikte zu vermeiden.
3. **Regel 3 (Anti-False-Positive Disziplin):** Jedes Finding muss zwingend die Validierungskette `Gate A` $\to$ `Gate B` ($\ge 93,46\%$) $\to$ `Gate D` $\to$ `Gate C` durchlaufen, bevor es akzeptiert wird.
4. **Regel 4 (Token-Ökonomie & Subagenten):** Komplexe Code- und Dokumentenanalysen an spezialisierte Subagenten (Flash) delegieren. Wichtige Ergebnisse immer per `send_message` an den übergeordneten Agenten melden.
