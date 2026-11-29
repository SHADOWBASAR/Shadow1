# SHADOW1 — Implementationsplan (PKG-25) und belegte Lückenschließung

**Datum:** 2026-11-23 · **Branch:** `feat/movy-01-06-integration` · **HEAD beim Lesen:** `0c5ff01`/`ef552fb` (dirty)
**Verfahren:** `/thinking_frameworks` → Systems-Thinking (Rückkopplung) + First-Principles (belegte vs. angenommene Verbindung) + Red-Team (Writer/Reader/Wirkung) + Bayesian (Evidenzstufen).
**Grenzen beachtet:** keine DB-/Graph-/Korpus-/Evidenz-Resets, keine Mainnet-Tx, keine Credential-/ACL-/Gateway-Änderungen, 28 Crates + `pub mod monitor;` geschützt, Partnerboard `a30795c5` nur lesend, `E2=0`/`E3=0`/`full_loop_accepted=false` unverändert.

---

## 0. Tatsächlich gelesene Quellen (diese Runde)

| Quelle | Zugriff | Kernaussage |
|---|---|---|
| `docs/00-MASTER-ARCHITECTURE-PLAN.md` (2 Fassungen) | gelesen | 8 orthogonale Frameworks, PARALLAX-Multi-Fork-Farm, Zero-Belobog, 28-Crate-Freeze |
| `docs/coordination.json#/current_execution` | gelesen | `state_pointer=progress.json#/restoration_2026_11_21_1932`; `core_loop_accepted=true`, `full_loop_accepted=false` |
| `docs/progress.json` (Pointer-Set) | gelesen | Historie bis `pkg22_23_live_canary_2026_11_23` |
| `docs/00-AGENT-COMMUNICATION.md` | gelesen | Letzte Claims #326, DEFREF, Snapshot-Zeitbelege |
| Anhänge 1–19 (`media/inbound/*.md`) | gelesen | Erweiterter Masterplan, Domänenwissen/Closed-Loop, Framework-Inventar |
| Antigravity-Board `a30795c5` (`board.jsonl`) | nur gelesen | letzter Stand #326, PKG-22/23-Canary |
| Git-Historie (`git log --oneline -8`) | gelesen | letzte 8 Commits inkl. `ef552fb`, `18aa072`, `e18c36a` |
| Live-VM (`shadow-control`, IAP) | nur gelesen | 6 laufende, 0 failed Dienste; `/metrics` 200/200 |

**Nicht gelesen / nicht verfügbar:** Antigravity-`members.json` Detailfelder (nur Board), BigQuery-Cloud-Liveabfrage (bewusst keine Mutation), VM-DB-Inhalte (IAP-Login ohne `sudo`/Fremd-UID-Zugriff). Als Vermutung markiert, wo nicht belegt.

---

## 1. Gesamtarchitektur (rekonstruiert, A–I)

```
A Daten/Zustand      : SQLite(shadow_unified_graph.sqlite3, asi_arch_memory.db), Kùzu(kuzu_cpg.db, kuzu_db, kuzu_l2_db),
                       Neo4j(:7474/:7687), Cognee(data/memory/cognee_*.json), BQ(shadow_asi_arch), Spanner(ShadowUnifiedGraph), GCS/Buckets
B Mapping            : movy analysis export-repo-info | call-graph | type-graph → W1–W10-Gewichte; tree-sitter-Move; Funktions-/Modul-/Aufrufmaps
C Graph/Domäne       : Kùzu CPG (CpgVectorNode), Unified Sync (sync_unified_multi_graph.py), DOM-001..DOM-075, 796 Triplet-Missionen
D Kognition/Math     : UCB1 (gamma=0.95), Sophia III, Cognee ([-0.40,-0.15]), Bayes Gate B ≥0.9346, 4D-Trichter (4096)
E Rust/Frameworks    : rust_controller (Daemon=Closed-Loop-Supervisor), Movy v0.0.4, 8 Verifier, Multiaggregator
F Solver/Prover      : Z3/cvc5 SMT Racer, sui-prover (Boogie), Certora CVLM, Reveal/Revela, PARALLAX
G Fork/Replay        : PARALLAX sui-fork / Checkpoint-Replay (Rust, :9002/:9005)
H Evidenz/Reward     : anti_fp_gate.rs (8-Regel), E1/E2/E3, Bandit-Reward, Sophia/Cognee-Rückführung
I Agenten/VM         : shadow-control (GCP shadow-511912, europe-west3-a), OpenClaw-Swarm + Workboard
```

**Bewertung:** A/B/C/E/F sind im Code vorhanden und überwiegend verbunden (Beweis in §3). Die **Rückkopplung H→D→E (Evidenz → Reward → nächste Auswahl)** ist der schwächste Punkt und wird in §4 als Kernpaket geführt.

---

## 2. Live-VM-Nachweis (read-only, 2026-11-23)

| Dienst | State | MainPID | NRestarts |
|---|---|---:|---:|
| movy-orchestrator | running | 2075313 | 0 |
| rust-controller | running | 2075298 | 0 |
| ops-auto-error-watchdog | running | 879 | 0 |
| prometheus-exporter | running | 1447792 | 0 |
| movy-engine | running | 1447927 | 0 |
| telemetry-engine | running | 3889913 | 0 |
| zram-swap | active/exited | 0 | 0 |
| bridge-daemon / stage3-5-verifier | inactive/dead, disabled | 0 | 0 |

`/metrics` `:9090` und `:9101` → **HTTP 200**. **Kein Fehler-Dienst.** Beleg: läuft/erreichbar – **nicht** als Beweis für Datenvollständigkeit.

Wichtige Grenze: `lsof` als IAP-Login zeigt **keine** DB-Handles; `/proc/<PID>/fd` → *Permission denied*. Die offene Frage „welcher Prozess hält `kuzu_cpg.db` geöffnet?" ist damit **ohne `sudo`/Owner-Login nicht belegt** und als Vermutung markiert.

---

## 3. Bestätigte Lücken (belegt, nicht vermutet)

### L1 — `parallel_validation_queue`: Writer ohne Reader (P0)
- Writer A: `rust_controller/src/main.rs:1207–1222` (Crash → `status: pending_independent_validation`).
- Writer B: `main.rs:3192–3209` (E1-Eintrag pro Zyklus).
- Serialisierung: `main.rs:4348–4385` → `live_findings_summary.json`.
- Reader der Datei existieren (`shadow_closed_loop_and_telemetry_engine.py:502–520`, `shadow_prometheus_exporter.py:645–679`), lesen aber **nur Zähler**, nicht die Queue.
- `main.rs:3543–3547` übergibt `FrameworkValidationEvidence::default()`.
- **Urteil:** Writer→JSON belegt; **Queue-Reader→Verifier→Ergebnisrücklauf = OFFEN.** `main.rs:26` nennt Dispatch-Einträge selbst *"requests, not results"*.

### L2 — E1/Unbestätigt → FP-Strafe (P0)
- `result_schema.rs:286–290,495–521`: „MISSING_EVIDENCE"/„MISSING_PROVENANCE" landen in `rejected_false_positives`.
- `main.rs:3493–3502` übernimmt Liste → `main.rs:3613–3627` setzt S7 → `main.rs:3809–3819` reicht `!rejected_fps.is_empty()` an Reward.
- `bandit_policy.rs:464–477,650–653`: Reward `0.0`, Pull, Sophia-Negativcache, Cognee-Penalty.
- `main.rs:4117–4132`: Rejection → `FALSIFIED_FALSE_POSITIVE` an Cognee.
- **Urteil:** **Fehlender Beleg wird nicht von widerlegter Hypothese getrennt.** Der ungrounded-/synthetic-Zweig (`bandit_policy.rs:527–540`) macht es korrekt (Reward 0 ohne Pull/Negativcache) → das ist das Vorbild.

### L3 — Gate-Umgehung Sync/Audit (P0)
- Daemon-Pfad: Reward *nach* Anti-FP/Strict-Gate (`main.rs:3493–3502,3564–3604,3773–3827`) → Gate vorhanden.
- Audit-Pfad: `main.rs:4646–4688,4772–4802` übergibt `summary.measured_reward` **ohne** §12.6-Reklassifizierung an Sophia/Neo4j/Telemetrie.
- Sync: `edge_memory/sync_unified_multi_graph.py:1002–1013,1346–1349` projiziert vorhandene Cognee-Penalties weiter, ohne Evidenz erneut durchs Gate.
- **Urteil:** Audit/Sync sind **keine gemeinsame Gate-Grenze**. Reviewer-Nachtrag: `main.rs` `Commands::Sync:671–746` und `Commands::Audit:4655–4669` als konkrete Bypass-Stellen. Zusätzlich ist der einzelne UCB-Arm-Score wegen geändertem UCB-Logarithmus nicht unmittelbar mit historischen Baselines vergleichbar; Baseline nur nach Formel-/Versionsabgleich vergleichen.

### L4 — `kuzu_cpg.db` CpgVectorNode/bq_vec Cycle-1 (offen)
- Writer/Query/Consumer-Kette existiert: `edge_memory/kuzu_cpg_engine.py:3711–3750` (Query), `shadow_movy_l0_l9_engine.py:2557–2597` (Boost), `:3010–3036` (Score), `:3112–3114` (`movy_control_<target>.json`), `executor.rs:881–918/516–546` (Movy liest).
- **Aber:** `shadow_movy_l0_l9_engine.py:2484` setzt `bq_corpus_vectors_persisted = len(bq_corpus_sigs)` (nicht Upsert-Rückgabe) → kein DB-Readback-Beweis.
- `shadow_prometheus_exporter.py:912–922` liest Felder, die der Status-Payload (`:4668–4692`, geschrieben `:4788`) **nicht enthält** → Metrik belegt keinen DB-Zustand.
- **Urteil:** Code-Kette vorhanden und isoliert getestet; **produktiver Cycle-1-Zustand OFFEN.**

### L5 — BQ-Export-Identitätsbindung/Run-Provenienz (P1)
- `export_all_cloud_and_local_results_v2.py:110–145` exportiert `shadow_asi_arch` + `sui_security_graph`; `PROJECT_ID="shadow-9cd16"` (`:63`) ≠ kanonisch `shadow-511912`.
- `check_bq_export_subset.py:26–55` prüft nur lokales Manifest („not a cloud receipt", `:99`).
- `check_bq_consumer_readback.py:20–82` setzt bewusst `ingestion_verified: False`, `cloud_parity_verified: False`; Seed nennt Consumer nur **deklariert** (`sui_mainnet_offline_bq_vector_seed_manifest.json:1–10`, `ingestion_performed: false`).
- Writer speichert **keine** Run-ID/Commit/Host (`:444–470`).
- **Urteil:** **Keine Lauf–Commit–Host-Provenienz und keine bestätigte Cloud-Inhaltsparität.**

### L6 — `LLAE` nicht belegt
Gezielte Suche in `docs, scripts, edge_memory, cloud_platform, src, rust_controller, tests, data/knowledge` → **0 Treffer**. Weder Schreibweise noch Bedeutung noch Implementierung belegbar. **Keine Erfindung**; als offene Klärung geführt (mögliche Verwechslung mit `LLM`/`L2`/`LAE`).

---

## 4. Implementationsplan — disjunkte Pakete, je mit Claim/Test/Abnahme

> Reihenfolge nach Risiko × Wirkung (First-Principles): zuerst H (Rückkopplung), da sie D/E steuert; parallel B/C-Messung, zuletzt BQ-Parität.

### PKG-25A — E1-FP-Trennung im Reward (P0, höchste Priorität)
- **Owner:** Rust (Framework Engineer) + Sachprüfung Knowledge.
- **Dateien (disjunkt):** `rust_controller/src/result_schema.rs`, `rust_controller/src/bandit_policy.rs`, `rust_controller/src/main.rs`.
- **Erwartete Änderung:** Neuer Dispositions-Enum statt Sammel-`rejected_false_positives`: `UNPROVEN` (fehlender Beleg → kein FP-Signal, Reward 0 ohne Pull/Negativcache wie `bandit_policy.rs:527–540`), `FALSIFIED` (widerlegt → FP-Signal). `main.rs:3613–3627/3809–3819` unterscheidet beide.
- **Test:** Neue Unit-Tests: (a) `MISSING_EVIDENCE` erzeugt **keinen** Pull/Cognee-Penalty; (b) `FALSIFIED` erzeugt Pull+Penalty; (c) Reward ungleich 0 nur bei belegtem E2/E3.
- **Abnahme:** Tests grün lokal + Reviewer-Gegenprobe; `E1`-Zähler unverändert gegen Baseline.
- **Risiko:** Reward-Semantik berührt → Baseline-Vergleich Pflicht.

### PKG-25B — Queue-Rücklauf oder ehrliche Rücknahme (P0)
- **Owner:** Rust (Framework Engineer) + Indexer (Konsumenten-Map).
- **Dateien:** `rust_controller/src/main.rs`; optional `vm_execution_bridge.rs`.
- **Weg A (bevorzugt):** Reader für `parallel_validation_queue` implementieren: dispatchte Verifier-Ergebnisse als `FrameworkValidationEvidence` zurück in `aggregate_framework_validation` (`main.rs:3543–3547`-Stelle), Zähler `pending→validated` sichtbar.
- **Weg B (falls Verifier-Anbindung außerhalb Scope):** Feld nicht als Ergebnis ausgeben; Umbenennen zu `dispatch_requests_pending` + Doku, damit kein falscher Vollständigkeits-Readback entsteht.
- **Test:** Integrationstest Writer→Reader→Ergebnis sichtbar in Summary + anschließender Gate-Status.
- **Abnahme:** Entweder geschlossene Kette ODER irreführender Name entfernt. **Kein Pseudogrün.**

### PKG-25C — Gate-Grenze für Audit/Sync (P0)
- **Owner:** Knowledge Engineer.
- **Dateien:** `main.rs:4646–4688,4772–4802` (Audit-Pfad), `edge_memory/sync_unified_multi_graph.py:1002–1013,1346–1349`.
- **Erwartete Änderung:** Gemeinsame Funktion `classify_reward_disposition(evidence)`; Audit/Sync dürfen `measured_reward` nur nach dieser Klassifikation an Sophia/Neo4j/Telemetrie weitergeben.
- **Test:** Audit-Pfad mit E1-ohne-Zeuge darf Score 0 **ohne** Negativprojektion erzeugen; Sync mit vorhandener Penalty muss erneut klassifizieren.
- **Abnahme:** Ein einziger Reward-Klassifikationspunkt nachweisbar; `E2=0/E3=0` unverändert.

### PKG-25D — Cycle-1-DB-Readback-Härtung (P1)
- **Owner:** Rust (Engine) + GCP-Operator (read-only Readback).
- **Dateien:** `scripts/shadow_movy_l0_l9_engine.py:2412–2484,4668–4692`, `scripts/monitoring/shadow_prometheus_exporter.py:912–922`.
- **Erwartete Änderung:** `bq_corpus_vectors_persisted` = **Upsert-Rückgabewert**, nicht `len(input)`; Status-Payload um die real gelesenen Felder ergänzen, damit die Exporter-Metrik einen echten Wert darstellt.
- **VM-Nachweis:** read-only Query `CpgVectorNode`-Count + `bq_vec>0` im **aktuellen** Cycle 1, plus bestätigte Control-Datei-Wirkung.
- **Abnahme:** Metrik-Zahl = DB-Readback-Zahl; sonst `UNAVAILABLE` statt Scheinzahl.

### PKG-25E — BQ-Export-Provenienz (P1)
- **Owner:** DevOps/KG + GCP-Operator.
- **Dateien:** `scripts/export_all_cloud_and_local_results_v2.py`, `scripts/reports/check_bq_export_subset.py`.
- **Erwartete Änderung:** Manifest um `project_id`, `run_id`, `git_commit`, `host` erweitern; Receipt um authentisierte Projekt-/Dataset-Bindung; `PROJECT_ID` auf `shadow-511912` prüfen (keine Cloud-Mutation, nur Deklaration).
- **Test:** `tests/test_bq_export_receipt.py` um Pflichtfelder erweitern.
- **Abnahme:** Receipt trägt Projekt+Run+Commit+Host; „cloud parity" nur mit echter Cloud-Gegenprobe.

### PKG-25F — `LLAE` Klärung (P2, Recherche)
- **Owner:** Koordinator + Indexer.
- **Aktion:** Alle Architekturquellen + Vault-Archiv nach `LLAE`/Schreibvarianten durchsuchen; falls nicht vorhanden → als „im Projekt undefiniert" dokumentieren und aus der Komponentenliste entfernen. **Keine Erfindung.**

---

## 5. Parallele Agentenzuordnung (diese Runde gestartet/gelaufen)

| Agent | Auftrag | Ergebnis |
|---|---|---|
| shadow-indexer | Writer/Reader/Wirkung Queue + CPG | L1 + L4 belegt |
| shadow-gcp-operator | Live-VM-Prozess/Graph | §2 (read-only) |
| shadow-knowledge-engineer | Reward/UCB-Rückführung | L2 + L3 belegt |
| shadow-azure-devops | BQ-Export/Provenienz + LLAE | L5 + L6 belegt |

Für die Entwicklung (PKG-25A–E) werden bei Claim-Freigabe zusätzlich Framework Engineer (Rust) und Knowledge Engineer (Python) mit **disjunkten Dateien** beauftragt; Reviewer prüft Diffs + Gegenprobe. Single-Writer/Schutzgesetze bleiben verbindlich.

---

## 6. Erster Nachweis (Anforderung §10, ehrlich)

- **Gelesene Quellen/Agenten:** siehe §0 + §5 (keine erfundene Aktivität).
- **Bestätigte fehlende Funktion:** L1 (Queue ohne Reader) — zuvor Vermutung aus #326, jetzt mit `Datei:Zeile` belegt.
- **Parallel entwickelnde Agenten:** vier Collector-Läufe, je mit terminalem Ergebnis (Abschnitt 5).
- **Eigener Code geändert:** in dieser Runde `docs/reports/2026-11-23-shadow1-implementation-plan-pkg25.md` (dieses Dokument). Früher in dieser Sitzung: `pyproject.toml` (`f9332f4`, Test-Extra FastAPI) — lokal getestet, VM-Healthcheck HTTP 200, **nicht** die eigentliche VM-Testabnahme.
- **Tests tatsächlich gelaufen:** lokal `tests/test_pkg23_zero_belobog_and_adk_hygiene.py` (2 passed/1 deselected). **Nachtrag VM-Operator:** dieselben zwei `test_audit_`-Tests auf `shadow-control` in privater FastAPI-0.141.1-venv: 2 passed, 1 deselected, 2 DeprecationWarnings, 0.79 s, SSH/pytest Exit 0; `run_z3=False`, nur `tmp_path`-Finding-JSON; private venv anschließend entfernt. Der VM-Checkout war `a1a0df41`, **nicht** `f9332f4`; die beiden geprüften Test-/App-Dateien wurden per SHA-256 byteidentisch zum Desktop belegt. Dies beweist die zwei Tests, nicht den produktiven Reward-Loop.
- **Commit/VM-Nachweis:** `f9332f4` (Test-Extra, lokal, kein Push); VM-Quellidentität nur für zwei geprüfte Dateien belegt. Für die neuen Lücken **kein** Codecommit (nur Diagnose/Dokument).
- **Rückfluss Graph/Knowledge/Reward:** noch **nicht** – genau das ist PKG-25A–C. Ohne diese bleibt `full_loop_accepted=false`, `E2=0`, `E3=0`.

---

## 7. Nächste konkrete Aufgabe

PKG-25A (E1-FP-Trennung) und PKG-25B (Queue-Rücklauf) beanspruchen und implementieren, sobald der Dateiclaim frei ist (Rust-Dateien aktuell fremd-dirty). Parallel hält DevOps PKG-25E vor. Reihenfolge bewusst so, weil ohne korrekte Reward-Rückkopplung jede weitere Canary-Zahl nicht interpretierbar ist.