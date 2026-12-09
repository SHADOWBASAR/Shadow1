## Kapitel 36: Die Geschlossene Validierungs- & Anti-False-Positive-Schleife — `TGMS` Trust Boundary, Gehärtetes `TOKI` + `AGM`, `ReplaySCM`, `8-Regel Φ_filter`, `5-Prüfer`-Selbsttest & P0-Code-Schließung (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md`](docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md)  
> **Abgeglichene Quellen & Verträge:** [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§22.1–22.2`, `§24.2`, `§28.4`) &bull; [`src/sui_audit_workflow/anti_fp_gate.py`](src/sui_audit_workflow/anti_fp_gate.py) &bull; [`src/sui_audit_workflow/defensive_math_and_antifp_guard.py`](src/sui_audit_workflow/defensive_math_and_antifp_guard.py) &bull; [`rust_controller/src/result_schema.rs`](rust_controller/src/result_schema.rs) &bull; OpenClaw `gpt-6.2-astra` (`fb6448c3` & `3fb6098d`) & `model-router` (`7945f88a`)

### § 36.1 Warum einfache Fuzzer-/LLM-Pipelines sich selbst täuschen — und wie unsere Level-3-Validierungsschleife (`TGMS` + `TOKI` + `ReplaySCM`) das ausschließt

Ohne harte Vertrauensgrenze fördern autonome Systeme unweigerlich Halluzinationen, `balance::join`-Lints, Tautologien oder einseitige Tool-Alarme zu scheinbaren „Treffern“ und vergiften damit ihre eigene Bandit-/Leontief-Rückkopplung. Project SHADOW erzwingt deshalb eine **dreistufig gehärtete Validierungsarchitektur**:

1. **Deterministische Lesegrenze nach `TGMS` (`crates/evidence-store` & `result_schema.rs`):**
   - **Außerhalb der Vertrauensgrenze (`0` Beweiskraft):** Alle LLMs (`gpt-6.2-astra`, `model-router`, `OpenMath-Nemotron-1.5B`), alle Heuristiken, `4096-Bit`-HDC-Ähnlichkeiten und alle Leontief-/Shapley-Scores (`immer E1`, `bounded_e1_prior <= 0.20`, `reward = 0.0`, `0` Bandit-Pulls).
   - **Innerhalb der Vertrauensgrenze:** Statischer Plan-/Typ-Prüfer, deterministischer Verifier-Executor, byte-adressierter Artefakt-Digest (`sha256:<hex>` über die realen Witness-/Receipt-Bytes) und unabhängiger Zweitfamilien-Prüfer (`witness_families_mask.count_ones() >= 2`).
   - **Unvollständigkeits-Vererbung:** Jede abgeschnittene Abfrage oder Kaskade (`truncated = true` oder `query_pages_truncated != []`) erbt zwingend `UNCHECKED`/`incomplete` und darf **niemals** als „kein Fehler vorhanden“ oder als Vollbeweis gewertet werden!
2. **Deterministische Schreibgrenze nach gehärtetem `TOKI` + `AGM`-Revision ohne blinde Recovery:**
   - **Kritische SHADOW-Härtung:** Anders als das ursprüngliche TOKI-Paper besitzt **kein LLM-Judge Schreibhoheit auf technischen Prüfstatus**!
   - Jeder Fakten-/Episoden-Commit bindet Gültigkeitszeit `(t_vs, t_ve)`, Transaktionszeit `(t_ts, t_te)`, erwartete Vorgänger-Generation und **K-Relations-Provenienz** (unabhängige Zeugenfamilien = `+`, gemeinsam notwendige Vorbedingungen = `×`; Wiederholungen derselben Quelle werden niemals zu zwei Zeugen!).
   - **AGM ohne blinde Recovery:** Wird eine Annahme widerlegt (`FALSIFIED`), schließt `t_te` das Intervall bi-temporal (historische `--as-of`-Abfragen bleiben byte-identisch reproduzierbar); entfällt später eine Gegenhypothese, lebt eine alte Kante **nicht** automatisch wieder auf, sondern bleibt ohne neuen Beweis `UNPROVEN`.
3. **Kausale Trennung statt Modellvotum (`ReplaySCM` `do`-Interventionen):**
   - **(a) Move-Typ vs. Namensheuristik:** Identische `TypeTag`-Signatur (`0x2::coin::Coin<T>`) bei umbenanntem Bezeichner prüfen.
   - **(b) Fehlender Guard vs. unvollständiger CFG:** Gekürzter Graph liefert `UNCHECKED`, niemals „fehlender Guard“.
   - **(c) Paket `V1` vs. `V2`:** Getrennt gepinnte 64-Hex `package_digest`s (`doc_package_key != move_package_digest`) — keine ungeprüfte Evidenzübertragung über Upgrades hinweg.
   - **(d) Gekoppelte Patched-Negative-Control (`Gate B/C`):** Jedes potenzielle `E2`/`E3`-Finding muss auf dem ungepatchten Ziel anschlagen **und** auf der minimal gepatchten Gegenkontrolle (`:9005` / gepatchte SMT-Formel) verschwinden (`ZERO_LOSS_PASS` / `UNSAT`).

---

### § 36.2 Das `8`-Regel Anti-False-Positive-Gate ($\Phi_{\text{filter}}$) & Strikte `E1` $\neq$ `E2` $\neq$ `E3`-Trennung

Implementiert in [`src/sui_audit_workflow/anti_fp_gate.py`](src/sui_audit_workflow/anti_fp_gate.py), [`defensive_math_and_antifp_guard.py`](src/sui_audit_workflow/defensive_math_and_antifp_guard.py) und [`rust_controller/src/result_schema.rs`](rust_controller/src/result_schema.rs#L703-L790):

| Gate / Regel | Geprüfte Invariante | Bei Verletzung |
| :--- | :--- | :--- |
| **`Gate A` — Bytecode-, Compiler- & Scope-Erdung** | Reales Zielpaket (kein `*_for_testing`, kein `0x1`/`0x2` Stdlib-Utility, kein Kalibrier-Mock), gültige Deserialisierung, kanonisches `0xA11CEB0B`-Bytecodeformat | Sofortige Quarantäne (`GateAQuarantineReason`), `reward = 0.0`, `record_pull = false` |
| **`Gate B` — Disjunkter 2-Zeugen-Konsens & Formel-SHA-256** | Mindestens **2 disjunkte Verifier-Familien** (`primary_solver_family != secondary_solver_family`, kein Z3-Echo auf identischer fehlerhafter Übersetzung!), verifizierter `formula_sha256`, Bayes-Posterior $\ge 0.9346$ | Ablehnung als Einzeltool-Hinweis (`E1`), keine Hochstufung |
| **Regel 1 & 2 (`Gate C`) — Anti-Loop- & Rule-8-Lint-Sperre** | Blockiert `InfiniteLoopOracle`-Artefakte in Init-Helpern (`wit_table::new`, `pc <= 2`) sowie statische `0x2::balance::join` / `coin::join`-Lints ohne Netto-Extraktion | Blockiert vor Validierungs-Queue |
| **Regel 3 (`Gate C`) — Tri-State Non-Vacuity (`ConfirmedNonVacuous`)** | `requires`-Bedingung muss erfüllbar sein (`CONFIRMED_NON_VACUOUS`); sowohl `VACUOUS` als auch `UNCHECKED` blockieren jede `E2`/`E3`-Freigabe ausnahmslos | `VACUOUS` $\to$ `FALSIFIED`; `UNCHECKED` $\to$ `UNPROVEN` (`0` falsche Penalty!) |
| **Regel 4–6 (`Gate D`) — Erreichbarkeit, AdminCap & Patched-Control** | `entry_abort_rate < 50 %`, kein privilegierter `AdminCap`/`TreasuryCap`-Only-Pfad, gekoppelte Patched-Negative-Control bestanden (`patched_gt_false_positives == 0` **nach gemessenem Lauf**) | Privilegierte/unerreichbare Pfade ausgesondert |
| **Strikte Trennung `E2` vs. `E3` (`$100`-Grenze)** | Technisch bewiesene Schwachstellen mit `<= $100` Extraktion (z. B. DoS, Freeze, Auth-Bypass) heißen **`TECHNICAL_WITNESS_SUB_THRESHOLD` (`E2`)** und wandern **niemals** als False Positive in `S7NegativeCache`! Erst `> $100` Netto-Drain auf ungepatchtem Mainnet-Checkpoint + `@verifier` ergibt **`VERIFIED_BOUNTY_E3`**. | Wahrung technischer `E2`-Wahrheit ohne Bounty-Inflation |

---

### § 36.3 Verifizierter Ist-Stand aller Forensischen P0-Punkte (`Erweiterung J` & `OpenClaw 3fb6098d`) auf unserem aktuellen `HEAD`

| P0-Prüfpunkt (`Erweiterung J §22.1` + `OpenClaw 3fb6098d`) | Geprüfte Datei & Stelle | Verifizierter Status im Code |
| :--- | :--- | :--- |
| **1. Tautologie `verification_passed \|\| !verification_passed` entfernt** | [`rust_controller/src/main.rs`](rust_controller/src/main.rs) & [`result_schema.rs:L50`](rust_controller/src/result_schema.rs#L50-L60) | **GESCHLOSSEN** (`0` Tautologie-Vorkommen; echtes tri-wertiges `NonVacuityStatus::{ConfirmedNonVacuous, Vacuous, Unchecked}` mit Default `Unchecked`). |
| **2. Rekursiver `TypeTag`-BCS-Encoder fail-closed** | [`rust_controller/src/parallax_fork.rs`](rust_controller/src/parallax_fork.rs) | **GESCHLOSSEN** (ungültige `TypeTag`s brechen die PTB-Konstruktion mit `Err(...)` ab, kein stilles Weglassen von Typargumenten). |
| **3. Logischer `canonical_finding_key` $\neq$ Physischer Byte-Digest** | [`rust_controller/src/result_schema.rs:L115-118, L603-633`](rust_controller/src/result_schema.rs#L603-L633) | **GESCHLOSSEN** (`canonical_finding_key` für logische RFC-8785-Identität + separates `bind_artifact_bytes_sha256` / `verify_artifact_bytes_sha256` über die realen Artefaktbytes, mit Negativtest bei 1-Byte-Mutation). |
| **4. Kryptografischer Receipt-Check & Tri-State Non-Vacuity in Python** | [`cartography_and_4maps.py:L87`](src/sui_audit_workflow/cartography_and_4maps.py#L87) & [`anti_fp_gate.py:L195-240`](src/sui_audit_workflow/anti_fp_gate.py#L195-L240) | **GESCHLOSSEN** (`verify_parallax_replay_receipt` prüft Digest/Checkpoint/Patched-Control; `UNCHECKED` blockiert `E2`/`E3` in `L234–239` ausnahmslos). |
| **5. `ingest_verified_finding_and_recompute_priors` ohne leere `([], [])`-Listen** | [`edge_memory/sync_unified_multi_graph.py:L6090-6122`](edge_memory/sync_unified_multi_graph.py#L6090-L6122) | **GESCHLOSSEN** (lädt persistierten `dual_graph_state.json` bzw. rehydriert kanonische `174` Nodes / `99` Edges mit explizitem `graph_load_state`, niemals leere Null-Listen). |
| **6. Systematischer `5-Prüfer`-Selbsttest (`§24.2`)** | [`tests/test_pkg40_five_checkers_self_audit.py`](tests/test_pkg40_five_checkers_self_audit.py) | **VERANKERT IN CI** (prüft Result-Handling, Positiv/Negativ-Mutationspaare, `U256`-Grenzwerte `0..2^256-1`, fail-closed Listen-Parsing und `Producer -> Close -> Cold-Reader`). |

---

### § 36.4 Architekturzeichnung: Level-3 Validierungs- & Anti-False-Positive-Trichter (`TGMS` $\to$ `Φ_filter` $\to$ `TOKI` $\to$ `t+1`)

```mermaid
flowchart TD
    Raw["Kandidat aus Movy / Sui-Prover / Z3+cvc5 / Skry (Immer erst E1!)"]
    TGMS["TGMS Vertrauensgrenze — Byte-Digest verify_artifact_bytes_sha256 + Quell-/Checkpoint-Bindung"]
    GA["Gate A — Reales Zielpaket, 0xA11CEB0B .mv, kein *_for_testing / Stdlib-Mock"]
    GB["Gate B — >= 2 Disjunkte Verifier-Familien + formula_sha256 + Bayes >= 0.9346"]
    GC["Gate C — NonVacuity == ConfirmedNonVacuous + Rule-8 Filter + Inline :9005 Patched-Control <= $0"]
    GD["Gate D — Kein AdminCap-Only + 149B Pyth Netto-Extraktionsprüfung"]

    E2["E2: TECHNICAL_WITNESS_SUB_THRESHOLD (<= $100, KEIN False-Positive!)"]
    E3["E3: VERIFIED_BOUNTY_E3 (> $100 auf ungepatchtem Mainnet-CP + @verifier)"]
    UNP["UNPROVEN / Timeout / Unchecked -> 0.0 Reward, 0 Pulls, 0 Penalty"]
    FAL["FALSIFIED (Patched-Control reproduziert / Vacuous) -> TOKI t_te + Sophia Negativcache + Cognee [-0.40,-0.15]"]

    Raw --> TGMS --> GA --> GB --> GC --> GD
    GA -.->|"Infra/Timeout/Unchecked"| UNP
    GB -.->|"Einzeltool / Echo"| UNP
    GC -.->|"Vacuous / Reproduziert auf Patch"| FAL
    GD -->|"Technisch bewiesen, <= $100"| E2
    GD -->|"> $100 Mainnet-CP Replay"| E3
```

---

### § 36.5 Befund Missionsfilter & Stummes Verwerfen von DeFi-Zielen (`mission_filter.rs` & `search_space_4d.rs`) — Korrekturplan (PKG-74)

Im Capability-Recovery-Audit vom 2026-12-06 ([`docs/reports/2026-12-06-capability-recovery-audit.md`](../../reports/2026-12-06-capability-recovery-audit.md), Befund R3/R3b) wurde aufgedeckt, dass der Filtermechanismus des Rust-Controllers produktive DeFi-Module und -Funktionen stumm vor der Ausführung verwirft:

1. **Audit-Befund (Fakt vs. Hypothese):**
   - **Stumme Verwerfungen (`search_space_4d.rs:1391-1393, 1640-1642`):** In `search_space_4d.rs` werden abgewiesene Missionskandidaten und Seeds über ein einfaches `if !is_production_defi_target(...) { continue; }` **vollständig stumm gedroppt** — es erfolgt weder ein Log-Eintrag (`tracing::debug!`/`warn!`) noch eine Inkrementierung von Telemetriezählern.
   - **Pauschale Sperre realer DeFi-Module (`mission_filter.rs:34-39, 62-63, 2660, 2774`):**
     - `cetusclmm::acl` (`external_frameworks/cetus-clmm-interface/sui/cetus_clmm/sources/acl.move:8`) wird durch `REJECTED_EXACT_MODULES` pauschal verworfen, was die Entdeckung von Access-Control- und Privilegien-Eskalationsdefekten blockiert.
     - `deepbook::constants` (`external_frameworks/deepbookv3/packages/deepbook/sources/helper/constants.move:4`) wird durch `REJECTED_EXACT_MODULES` abgewiesen.
     - `deepbook::utils` (`.../utils.move:4`) enthält arithmetische Hilfsroutinen wie `encode_order_id` (Bitshift-Arithmetik für Order-IDs/Preise) und wird über `is_non_defi_utility_or_stub_module` (:2660) als vermeintlicher Non-DeFi-Stub verworfen.
     - `cetusclmm::factory` & `config`: Werden über `is_admin_or_setup_non_defi_target` (:2774) blockiert, sofern kein `CORE_OPS`-Token im Funktionsnamen vorhanden ist.
     - **Belobog-Fixture-Tokens als Paketsperre:** Die Tokens `mole_oracle`, `precision_loss`, `overflow`, `overflow_oracle`, `variant`, `transfer_vector` (`mission_filter.rs:34-39`) stammen aus Belobog-Testdaten (`external_frameworks/belobog/crates/belobog/test-data/`), sperren aber jedes echte Move-Modul mit den Segmentnamen `overflow` oder `variant`.
   - **Scheduler- vs. Gate-Inkonsistenz:** `scheduler.rs:1252` mappt `belobog`, `concolic` und `treetracer` auf `ToolArm::MovyConcolic`, während `result_schema.rs:227,432` und `mission_filter.rs:568` dieselben Bezeichner hart als Regel-9-Verstoß ablehnen.
   - **Hypothese:** Durch diese Filter gehen systematisch legitime Defektvarianten (z. B. Privilege Escalation in ACLs, Precision-Loss in Order-Berechnungen) verloren, bevor sie die Verifikations-Pipeline erreichen können.

2. **Verbindlicher Korrekturplan (PKG-74):**
   - **Kontextueller Ausschluss:** `REJECTED_EXACT_MODULES` (`acl`, `constants`, `utils`, `factory`) wird strikt auf Systemadressen (`0x1..0x8`) beschränkt; für verifizierte DeFi-Pakete (`VERIFIED_DEFI_PROTOCOL_TOKENS`) werden die Module freigegeben.
   - **Fixture-Token-Bereinigung:** Die Tokens `overflow`, `variant`, `precision_loss`, `transfer_vector` werden aus `REJECTED_PACKAGE_TOKENS` entfernt, damit Move-Module mit diesen Namen nicht mehr pauschal blockiert werden.
   - **Telemetrie statt Silent Drop:** Das stumme `continue;` in `search_space_4d.rs:1392, 1641` wird durch `tracing::debug!(target, reason, "rejected_mission")` und einen Metrikzähler `rejected_missions_total{reason=...}` ersetzt.
   - **Scheduler-Harmonisierung:** Tilgung der Belobog-Strings im Scheduler zugunsten kanonischer `MovyConcolic`-Nomenklatur; Regel 9 (Belobog ist niemals Zeuge) bleibt unantastbar.
   - **Test-Absicherung:** Anpassung von `rust_controller/tests/v14_zero_mock_and_ucb_regressions.rs`, um Positivtests für `cetusclmm::acl`, `deepbook::utils` und `cetusclmm::factory` zu etablieren.

