# PKG-162 — Petri/Gate-B Ausführungsplan (Planungsartefakt, 2026-12-29)

**Task:** PKG162-PLAN · **Agent:** shadow-framework-engineer · **Art:** NUR PLAN — keine Implementierung, kein Config-/VM-/DB-Eingriff; genau dieses eine Dokument.
**Fachliche Quelle:** Astra Architektur- und Model-Router-Review (2026-12-28, `docs/reports/2026-12-28-astra-architecture-and-model-router-review.md`, Response-ID `resp_0a7ababbbad4dc62006b32d09caf2c87d19415f99fe96b8409`), Owner-Dispatch (PKG162) und Masterplan (22:18 CET).
**Schutzgrenzen:** F-27 (28 lokale Crates + `pub mod monitor;`), F-28 (0 DB-Resets/Kills), 0 Mainnet-TX, E2=0, E3=0, full_loop_accepted=false, 0 neue Crates.

## 0. Echter Ausgangsstand (verbindlich, keine Projektion)

- **CodeRabbit-Triage Framework:** abgeschlossen — 133 Python-Tests grün (Exit 0, 48.60 s, `pkg161+pkg160+pkg159+ladybug`), 12 valid Fixes + 3 rejected (mit Codegründen), `git diff --check` Exit 0.
- **Native Compile (VM2, Coordinator-belegt):** `movy --version` = 0.0.4, `cargo check` Workspace grün, movy 24/24, movy-sui lib 8/8 inkl. pfadunabhängigem `test_build`, cheats 9/9, quarantine 3/3, **Komma-`--extra-sources` und E03002 Negativ+Positiv COMPILE**. Operator-Minimalfixes (scenario.rs E0277, Kontrakttest-Drift, main.rs expect_err→match) bewahrt.
- **Native OFFEN (bekannt, nicht Planblocker):** `cached_package_store`-Doppelregistrierung 0xdeadbeef liegt in der gepinnten sui-Git-Dependency — Laufzeitassertion nach erfolgreichem Compile, KEIN Compilefehler, OFFEN. Die frühere Komma-BCS-Startpanik ist durch den aktualisierten Resolver geschlossen.
- **Ladybug-Finalregression:** läuft aktuell (P1-A Fair-Lock + 9/9 Single-Writer vorab grün); Ergebnis wird als Eingang für Phase 2 gefordert, nicht angenommen.
- **Observation→UCB→Thompson:** geschlossen (persistentes Bandit-State-Gate, kein synthetischer Posterior, Event-Dedup generationsgebunden).
- **Uncommitted-Stand:** PKG159/160/161-Artefakte liegen als Dirty-Diff bereit (Reviewer-Gates vor Merge, siehe Phase 0-Gate G0).

## 1. Planungsprinzipien (aus Astra-Review abgeleitet)

1. **Ausführungsgrenzen als Invariante:** VM1 (57.162.26.130) = alle 10 Movy-Subcommands, langlebig warm (30–45+ GiB, RLIMIT_AS_GB=0, Event-Rotation); VM2 (135.222.208.253) = 0 Movy, nur orthogonale Frameworks/PARALLAX/Graphen; Jetson nur Priors.
2. **Replaybarer Outcome-Vertrag:** ipc_framework_observations → GraphCommit → RewardCommitted (verified only) → PolicyUpdate → Assignment (run_id/framework/subcommand/target_node/policy_version/budget/lease_epoch) → RotationOutcome; Idempotenz über event/run/assignment/digest.
3. **Rewards nur aus verifiziertem Nutzen** (verified_delta, cost, confidence, evidence_refs); Prozessende ist kein Outcome; Priors versioniert und getrennt.
4. **Ein Schreibbesitzer je Zustand; Modelle (GLM/Kimi/Astra) nur als Vorschlagsgeber** — Proposal{base_version, scope, evidence_refs} → deterministische Validierung → autorisierter Commit; Fencing über lease_epoch.
5. **Recovery als Regelkreis:** checkpoint_full mit Graph-Version, Reward-Ledger-Offset, Posterior, Reset-Epoche, Assignments, Budgets, Writer-Zustand.
6. **Domänenwissen als ausführbare Struktur:** Die 30 Defektklassen A1–F5 und ihre Exploit-/Zero-Day-Muster werden nicht nur als Korpus geführt, sondern mit Provenance, Paket-/Checkpoint-Scope, Framework-Zeugen, Leontief-Kopplung und UCB-Reward verknüpft. Autonome Schleifen starten erst, wenn diese Daten strukturiert in Ladybug und den kognitiven Graphen liegen und ein nachgewiesener Writer→Reader→Effect-Pfad besteht; Jetson-Priors bleiben generationsgebunden.

## 2. Phasenplan

### Phase 0 — T8-Rollout & T9-Abort-Harvest VOR aller Algebra (Voraussetzung für alles)

**T8 (gestufter Produktiv-Rollout der PKG-161-Architektur, Coordinator-executed):**
- T8.1 Merge-Gate G0: Revisionsbindung auf denselben Tree-Digest (inkl. PKG159/160/161-Excludes), CI (GitHub/GitLab/Azure-DevOps) grün auf dem Branch, CodeRabbit Clean, Ladybug-Finalregression grün. Kein Deploy vor G0.
- T8.2 Staging-Bundle → VM2-Native-Nachbuild (movy/cheats/quarantine + die 3 neuen Rust-Tests: Komma-Form, test_build-Fixture, Quarantine-Symlink) → atomarer Cutover nach /opt/shadow/current (SHA-256-Readback /proc/<pid>/exe).
- T8.3 VM1-Cutover: Orchestrator-Rollensplit scharf (VM1 alle Subcommands langlebig, VM2 0 Movy mit graceful Recycle), Cold-Stagger + GQL-Injektion (Fork/Warm/Kill-Switch-Bedingungen aktiv), Budget-Clamps 10+2, Event-Rotation ONLY (falsified/exhausted, Dedup-Marker). placement_violation_total=0 als Messwert.
- **Abnahmekriterien T8:** funktionale Abnahme statt RSS-Zahl: langlebige Fuzz-Worker mit echter Ausführung/Coverage und 50-Zyklus-Control-Updates ohne Respawn, 0 Timer-Kills über ≥ 4 h, Event-Rotation nur bei echtem Event, VM2 `pgrep movy` = 0. gRPC-/Pyth-Zugang und vollständige Protokoll-/Smart-Contract-Objekt-Hydrierung werden per Readback geprüft; alle 10 Movy-Subcommands und die orthogonalen Frameworks benötigen Writer→Reader→Effect-Nachweise. E1-Status ehrlich je Worker; keine Vollständigkeits- oder 6/6-Behauptung vor Messung.

**T9 (Abort-Harvest-Pipeline — Datenbasis für Gate B):**
- T9.1 Movy-Aborts/Crashes → `<runs>/<target>/crashes/*.bcs` + eval/graph Outputs → strukturierte `ipc_framework_observations`-Events (tool, run_id, target, subcommand, digest, abort_code, tree_trace_ref) — Writer: Orchestrator/Movy, Reader: Graph-Commit (Ladybug), Effect: Observation-Store.
- T9.2 Dedup/Idempotenz (event-digest) + Survivorship-Bias-Guard: auch Timeouts/Errors/Unavailable werden als Beobachtung mit Status geführt (keine Nur-Erfolg-Stichprobe).
- T9.3 Abnahmekriterium: korrelierter Observation→Rotation-Lauf mit persistiertem Reward/Policy-Update und Replay ohne Doppelzählung (Astra-Gate).

### Phase 1 — Gate-B-Zweitzeugen ZUERST (vor aller Petri-Algebra)

- P1.1 Für jede T9-gelieferte E1-Kandidatenmenge: Zweitzeugen-Familien-Dispatch auf VM2 (Skry/Revela/MoveScanner statisch, sui-prover target_bound ONLY — Quarantine-Gate aktiv, Triple-SMT Z3+cvc5+Bitwuzla symbolisch, PARALLAX :9002-vs-:9006 differentiell).
- P1.2 Patched-Negative-Control (patched_fp == 0) und Copula Gate B (≥ 93.4615 %) als harte Schwellen; Tri-State Non-Vacuity (CONFIRMED_NON_VACUOUS|VACUOUS|UNCHECKED), UNCHECKED promoviert nie.
- P1.3 VM2 Gate-B-Readbacks pro WITNESS (nicht pro Batch): exit code, Artefakt-SHA256, Zeuge-Familie, Korrelation zu run_id/assignment_id; Readback-Datei unter /srv/shadow/prod/data/gateb_readbacks/<run_id>/.
- P1.4 Abnahmekriterium: erste E2-Kandidaten (2 orthogonale Familien + Control + Copula) — E2-Anteil wird gezählt, sobald alle Readbacks korreliert sind; bis dahin E2=0 gemeldet.

### Phase 2 — Modul A: Petri-Closure in BESTEHENDEN Crates (0 neue Crates)

- P2.1 Platzierung: Petri-Modell-Erzeugung (places/transitions aus Move-AST/Bytecode-CFG) in `rust_controller`-Modul (z. B. Erweiterung `invariant_synthesizer`/`property_spec`-Nachbarschaft) bzw. `crates_movy_adapted`-Adapter — KEIN neues Crate (F-27: bound_local_crates_count()==28 bleibt). Erst Writer→Reader→Effect-Kette benennen + Coordinator-Freigabe pro Modul-Edit (Rollenregel: kein neues unverdrahtetes Modul ohne realen Caller + Test).
- P2.2 Petri-Invarianten: place-invariants (T-Invarianten via ganzzahliger Linearisierung) als Conservation-Nachweis über Protokoll-Zustände; Ausgabe als QF_LIA/QF_BV-SMT2 in die bestehende Triple-SMT-Queue (Wiederverwendung Seed-Admission 8-Stufen).
- P2.3 **Conservation Oracle** (Move-2024, `0xdeadbeef::`-Kontrakt wie PKG-161): konservationssichere Oracles, die Petri-Place-Invarianten als Abort-Assertions kodieren; Erzeugung im bestehenden `0_shadow_oracle_*.move`-Staging (kein neuer Generator). Achtung Known-OPEN: 0xdeadbeef-Doppelregistrierung (sui-Dependency) — Oracle-Paar-Tests nur via separate Flags bis Klärung.
- P2.4 **V1V2-Skew:** PARALLAX-Differential :9002 (unpatched) vs :9006 (patched) als Divergenz-Metrik pro Coupling (Guard-Blockade, Digest-Delta); Skew-Werte fließen als verified_delta-Kandidaten in Rewards (nicht als Rewards selbst — Verifikation via Gate B).
- P2.5 **Ring-Divergenz mit egg NUR als Dependency nach Review:** egg (e-graph) zur algebraischen Äquivalenzprüfung der 8-Graphen-Ring-Konsolidierung; Aufnahme in Cargo.toml erst NACH Coordinator-Review (Dependency-Freeze, --locked, Lizenz/Audit), als pure dev/deps-Abhängigkeit ohne neuen Crate. Bis dahin: Ring-Divergenz über bestehende deterministische Vergleichsoperatoren.
- P2.6 Abnahmekriterien: Petri-Closure-Tests in den bestehenden Test-Suiten (pytest + cargo test im Movy-Workspace/rust_controller), jede Invariante mit Writer(Generator)→Reader(SMT-Queue/Oracle-Compile)→Effect(Gate-B-Zeuge)-Nachweis; 0 Mainnet.

### Phase 3 — Später (explizit NICHT in diesem Rollout): Sheaf-Tension, LLL, LinUCB
Nur Benennung als Folge-Backlog; keine Aufwandschätzung, kein Startkriterium hier.

## 3. Disjunkte GLM-Tracks (jeweils Writer→Reader→Effect, ein Writer pro Artefakt)

| Track | Artefakt (Writer) | Reader | Effect | Disjunktion |
| --- | --- | --- | --- | --- |
| GLM-T1 Petri-Synthese | Petri-Modell+SMT2-Generator (rust_controller-Modul, GLM-Vorschlag → deterministische Validierung → Commit) | Triple-SMT-Queue (VM2) | Gate-B-Zeuge symbolisch | keine Überlappung mit T2/T3-Dateien |
| GLM-T2 Conservation-Oracle | `0_shadow_oracle_*.move`-Staging (Orchestrator) | Movy-Compile (Komma- und separate extra-sources beide grün) | Runtime-Abort-Orakel | getrennt von Generator-Track |
| GLM-T3 Ring/Divergenz-Adapter | deterministische Ring-Divergenz-Vergleicher (crates_movy_adapted) | Graph-Ring-Konsolidierung | Reward-verified_delta-Kandidaten | egg erst nach Review |
| GLM-T4 Planungs-/Patchvorschläge | NUR Proposals (base_version/evidence_refs) | Coordinator/Reviewer | autorisierter Commit durch Mensch/Coordinator-Regel | GLM niemals direkter Dispatcher |

Regeln: GLM erzeugt typisierte Adapter-/Patchvorschläge, kein direkter Dispatch (Astra-Routervertrag); Kimi plant, Astra prüft Invarianten/Risiken; Modellübereinstimmung ersetzt keinen Nachweis; kein Modell ist Autor und Prüfer desselben Laufs.

## 4. Verifikations- & Rollback-Vertrag

- **VM2 Gate-B-Readbacks** (P1.3) sind Pflicht-Eingang für jede E2-Zählung; ohne Readback: E1.
- **Recovery:** Rollback auf Staging-Bundle-Backup + SHA-256-Readback; Reward-Ledger-Offset/Posterior/Assignments im checkpoint_full-Snapshot; kein DB-Reset (F-28).
- **Exit-Codes:** jede Phase schließt mit echten pytest/cargo/CLI-Exit-Codes und Testzahlen; keine Behauptung ohne Ausführung.
- **Gates-Reihenfolge strikt:** G0 (Merge/CI/Ladybug) → T8 → T9 → P1 (Gate B) → P2 (Petri) — Algebra erst nach Datenbasis.

## 5. Offene Punkte / Rückfragen an den Coordinator

1. T8-Deploy-Window und Reihenfolge VM2→VM1 (Astra: gestuft) — Bestätigung.
2. egg-Dependency-Review: Wer audiert Lizenz/Lockfile-Änderung (Coordinator oder shadow-azure-devops)?
3. 0xdeadbeef-Doppelregistrierung: Upstream-Fork-Patch der sui-Dependency als eigenes Paket verfolgen oder dauerhaft über separate-Flags-Workaround?
4. Ladybug-Finalregressionsergebnis als G0-Formalbeleg gewünscht (Exit-Code + Testzahl)?

**Status dieses Dokuments:** PLAN ONLY — keine Zeile Behauptet Implementiertes; E2=0, E3=0, full_loop_accepted=false.
