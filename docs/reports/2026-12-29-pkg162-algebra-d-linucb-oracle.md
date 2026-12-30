# PKG-162 ALGEBRA-D — 16-D Contextual LinUCB & Universal Metamorphic Economic Conservation Oracle

**Datum:** 2026-12-29 · **Task-ID:** PKG162-ALGEBRA-D · **Schreibbereich (streng):**
`src/sui_audit_workflow/scheduler.py`, `rust_controller/src/parallax_fork.rs`,
`tests/test_pkg162_linucb_economic_oracle.py`,
`rust_controller/tests/pkg162_economic_conservation.rs`,
`docs/reports/2026-12-29-pkg162-algebra-d-linucb-oracle.md`.
Keine neuen Crates, kein Commit, kein Deploy, 0 Mainnet, Produktivaktivierung OFF vor Gate-B.

## 1. Umfang

### 1.1 16-D Contextual LinUCB / Ridge-Linear-Thompson (`scheduler.py`, rein additiv: +696 Zeilen, 0 Zeilen gelöscht)

- `ContextualLinUcbBandit` mit exakt `LINUCB_CONTEXT_DIM = 16`:
  `V_a = lambda*I + sum z z^T`, `b_a = sum r*z`, Posterior `theta_a = V_a^-1 b_a`
  (pure-Python-Cholesky, kein numpy). Score: `z^T theta_a + alpha*sqrt(z^T V_a^-1 z)`.
- **Keine synthetischen Priors:** V startet bei `lambda*I`, b bei 0; nur verifizierte
  Commits (strict bool `outcome_verified=True`) aktualisieren V/b. Ungrounded Runs
  (Timeout/Error/Unavailable/NotApplicable/Mock) werden mit Reward 0 im Ledger
  verzeichnet, ohne Posterior-Update.
- **Persistenz** `pkg162_linucb_v1` (eigenes Schema, atomarer tmp+os.replace-Write,
  strikte Fail-Closed-Validierung beim Laden: Dimension, Symmetrie, SPD-Floor,
  Ledger-Status/Bool-Disziplin). **Getrennt** vom Fractional-Beta-Thompson-Zustand
  (`pkg161_v1`): keine gemeinsamen Felder, keine Migration, kein Überschreiben.
- **Generation/Reset:** `apply_generation_reset(arm, new_digest)` erneuert den
  Ridge-Posterior (V→lambda*I, b→0, generation+=1) und behält die Ledger-Identität.
  Stale-Digest-Commits werden fail-closed abgelehnt.
- **Ledger/Dedup:** idempotent per `ledger_id` — byte-identisches Replay zählt nie
  doppelt, abweichende Duplikate werfen `ValueError`. Dedup-Identität überlebt
  Restart und Generation-Reset.
- **Deterministik:** `select_arm` bricht Ties lexikographisch (kleinste arm_id) —
  stabil über Replays.

### 1.2 Universal Metamorphic Economic Conservation Oracle (Python `scheduler.py` + Rust `parallax_fork.rs`, 1:1 gespiegelt)

- **Expliziter Caller/Reservoir:** jede Reservoir-Bilanz muss deklariert sein; der
  Oracle erzeugt **nie** Reservoirs („after"-Schlüssel ohne „before"-Deklaration →
  fail-closed `reservoir creation forbidden`).
- **P-Invariante `y^T C <= 0`:** Flussmatrix C = eine Zeile pro ökonomischer
  Komponente, eine Spalte pro Transaktion (`C[k][t]` = Netto-Veränderung der
  Komponente k in Transaktion t). Jede gepreiste Spalte muss ≤ 0 sein — Wert darf
  verschoben, nie erzeugt werden. Toleranz 1e-9.
- **Reservoir-Accounting:** `extracted_usd` muss durch den Drawdown
  (`sum(before) - sum(after)`) gedeckt sein; keine Bilanz darf ohne deklarierten
  Zufluss steigen.
- **Metamorphe Kontrolle PARALLAX :9002 unpatched vs :9006 patched Control:**
  `compare_control` klassifiziert `conserved_on_both_forks`,
  `anomaly_reproduced_on_unpatched_only`, `systemic_violation_control_not_conserved`
  (gleiche Beobachtungs-ID, korrekte Control-Kinds erzwungen).
- **0 Mainnet:** nur `http://127.0.0.1:9002` und `http://127.0.0.1:9006` sind
  zulässig; Mainnet/Testnet/Endpunkte Dritter werden explizit abgelehnt
  (`0 mainnet`-Fehlermeldung). Kein Netzwerkzugriff im Oracle selbst.
- **Produktivaktivierung OFF vor Gate-B:** Env-Flag
  `SHADOW_ENABLE_ECONOMIC_ORACLE_GATE_B` (Default OFF). Ohne Fixture-Modus wird
  Live-Verifikation fail-closed verweigert („OFF before Gate-B").

Rust-Seite (`parallax_fork.rs`, angehängt nach dem bestehenden Test-Modul):
`EconomicConservationCase/Verdict/Comparison`, `EconomicControlKind`,
`economic_oracle_check_endpoint`, `verify_economic_conservation`,
`compare_economic_control`, `economic_oracle_production_active`,
`economic_oracle_allowed_endpoints` — identische Semantik zur Python-Seite.

## 2. Tests & Evidenz

### 2.1 Python: `tests/test_pkg162_linucb_economic_oracle.py` — **29 passed, 0 failed** (exit 0)

Positiv: reiner Ridge-Prior, exakte V/b-Rank-1-Updates, deterministische &
kontextsensitive Auswahl, konservierte Beobachtung, Restart-Roundtrip
(Posterior + Ledger + Dedup über Restart), Aktivierungs-Flag erlaubt Live-Modus.
Negativ: Dimension 15/17, NaN/inf/String-Kontexte, Rewards außerhalb [0,1],
Truthy-Text statt strict bool, ungrounded positive Rewards, stale Digest,
identisches Duplikat (no double count), abweichendes Duplikat (fail-closed),
Generation-Reset (Posterior erneuert, Ledger-Dedup erhalten), Reservoir-Fabrikation,
NaN/Dimensionsfehler in y/C, ungedeckte Extraktion, P-Invarianten-Verletzung,
Mainnet/Endpunkte Dritter/Kind-Endpunkt-Bindung, Aktivierung OFF,
Metamorphic-Outcomes (beide/anomaly-only/systemisch), compare_control-Guardrails,
fehlende Caller/Reservoir-Deklaration.

### 2.2 Abgrenzung zum bestehenden Fractional-Beta/Event-Reset-UCB (Regression)

`git diff`: `scheduler.py` **rein additiv** (+696/−0). Suiten-Lauf
(tests/test_pkg161_persistent_ucb.py, test_pkg136_ladybug_and_event_reset_ucb.py,
test_pkg148_leontief_ucb.py, test_pkg161_coderabbit_triage.py):
**73 passed, 1 skipped, 5 failed** — alle 5 Failures sind vorbestehend/fremd:
`test_supra_spectral_bound...` (unified_math_prob_core.py, paralleler PKG162-Workstream),
2× Ladybug/Parquet-Subprocess-Migration, 2× duckdb-Modul fehlt in der Umgebung.
Kein Failure berührt scheduler.py oder die neuen Symbole.

### 2.3 Rust: `rust_controller/tests/pkg162_economic_conservation.rs` — 8 Tests

Konserviert auf beiden Forks, P-Invarianten-Verletzung (+6.0 erkannt), ungedeckte
Extraktion, Reservoir-Fabrikation fail-closed, NaN/inf/Dimension/Negativ-Bilanzen,
0-Mainnet- und Kind-Endpunkt-Bindung, Aktivierung OFF vor Gate-B (Live verweigert,
Flag aktiviert), Metamorphic-Klassifikation + Guardrails.

**Ausführungsstatus:** `cargo test --test pkg162_economic_conservation` —
**8 passed, 0 failed** (exit 0, „test result: ok"). Zwischenstand (transparent):
der erste Lauf scheiterte am Windows-GNU-Bin-Link (`ld: cannot find -lsqlite3`),
behebbar über die dokumentierte Umgebung
(`SQLITE3_LIB_DIR=rust_controller/target/openclaw-sqlite-lib` +
`LIBSQLITE3_SYS_USE_PKG_CONFIG=1`); der zweite Lauf scheiterte kurzzeitig an
einem **fremden** Lib-Fehler (`invariant_synthesizer.rs:6431 E0369 WideUint`,
parallel geänderter Workstream, außerhalb des Schreibbereichs), der vom
verantwortlichen Workstream behoben wurde; der abschließende Retry lief komplett grün.

## 3. Grenzen & Guardrails

- `full_loop_accepted=false`, E3=0; E1/E2 nur die oben genannten prüfbaren Referenzen.
- Keine DB/Graph/Corpus/Evidenz-Resets, keine Swarm-Kills, keine Mainnet-TX, keine
  Secrets; F-27 unberührt (keine neuen Crates, 28 lokale Crates bleiben).
- Produktivaktivierung des Economic Oracles bleibt OFF vor Gate-B.

## 4. NO-GO-Härtung (Coordinator-Review 2026-12-29, geschlossen)

Der Coordinator erteilte NO-GO mit vier Negativbefunden plus zwei Zusatzanforderungen.
Alle sechs Punkte sind umgesetzt und durch Negativtests abgesichert:

1. **Volle Beobachtungsidentität bei positiven Commits:** verifizierte Commits ohne
   `package_digest` werden fail-closed abgelehnt (kein Commit mit leerer Generation,
   kein nachträgliches "committed v2"-Divergieren). Der Dedup-Payload ist unveränderlich:
   identisches Replay liefert `duplicate_no_double_count` mit demselben Fencing-Token
   und byte-identischem Ledger-Eintrag. Tests:
   `test_nogo_verified_commit_requires_package_digest_and_replay_is_immutable`.
2. **Kontextgrenze + finite vor Mutation:** `LINUCB_CONTEXT_ABS_BOUND = 1e6`;
   `[1e308]*16` (und alles über der Grenze) wird VOR jeder Mutation abgelehnt —
   V/b/Ledger/Fencing-Sequenz bleiben unverändert, zusätzlich prüft der Commit-Pfad
   alle berechneten V/b-Updates auf Endlichkeit, bevor er sie zuweist (V kann nie
   Infinity werden). Tests: `test_nogo_overflowing_contexts_are_rejected_without_mutation`.
3. **Exakte Reservoir-Parität:** Python verlangt jetzt exakte Before/After-ID-Mengen-
   Parität — das Coordinator-Szenario (before A100 B100 / after A100, extracted 50,
   y^T C neutral) würde vorher drawdown=100/conserved=True liefern und wird jetzt
   fail-closed abgelehnt (`reservoir parity violated ... missing`). Rust lehnt
   zusätzlich doppelte Reservoir-IDs (deklariert und after) ab. Tests:
   `test_nogo_missing_reservoir_is_rejected_no_silent_drawdown_inflation` (Python),
   `missing_reservoir_is_rejected_no_silent_drawdown_inflation` +
   `duplicate_reservoir_ids_are_rejected` (Rust).
4. **Vollständige Beobachtungsbindung im compare_control:** Verdicts tragen jetzt
   caller_id + package_id + checkpoint_seq + ptb_input_digest + patch_control_digest;
   der Vergleich (Python & Rust) lehnt ab, wenn irgendein Bindungsfeld differiert —
   alice-unpatched vs bob-patched mit gleicher ID ist unmöglich. Tests:
   `test_nogo_compare_control_binds_full_observation_identity` (Python),
   `compare_control_binds_full_observation_identity` (Rust).
5. **Exactly-once Event->Posterior->Ack mit Fencing:** jeder neue Ledger-Eintrag
   (committed wie ungrounded) erhält einen monotonen Fencing-Token
   (`commit_sequence`, persistiert, restart-sicher, kein Token-Reuse); Replay
   liefert denselben Token ohne Re-Applikation; der Token wird erst NACH erfolgreicher
   Posterior-Mutation vergeben. Tests:
   `test_nogo_fencing_tokens_are_monotonic_and_restart_safe`.
6. **Gate-B-gebundener Receipt statt nur Env-Flag:** Produktion aktiviert nur bei
   Env-Flag UND strikt validiertem Receipt (`gate_b_v1`, gate B, strict bool
   passed=true, issued_at; Pfad via `SHADOW_ECONOMIC_ORACLE_GATE_B_RECEIPT`, Default
   `state/gate_b_economic_oracle.json`). Default OFF; ungültige/fehlende Receipts
   halten OFF durch. Tests: `test_nogo_gate_b_receipt_required_for_production_activation`
   (Python), `production_activation_requires_env_flag_and_gate_b_receipt` (Rust).

**Ergebnisse nach Härtung:** Python 36/36 bestanden (exit 0);
Rust 12/12 bestanden (exit 0, `cargo test --test pkg162_economic_conservation`,
4m23s Kompilierung + 0.06s Lauf); pkg147-PARALLAX-Regression nach Härtung erneut
grün. Kein Commit, kein Deploy, Schreibbereich unverändert (nur die 5 Task-Dateien).

## 5. NACHREVIEW-D + D5–D8 (Coordinator-Re-Reviews 2026-12-29, geschlossen)

**NACHREVIEW-D (Durability & Receipt-Bindung):**
- Durable transaktionale Commits: `save_state` schreibt unter OS-File-Lock
  (O_CREAT|O_EXCL, Stale-Lock-Bruch) in eine eindeutige tmp-Datei mit
  `flush`+`os.fsync`, atomarem `os.replace` und best-effort Directory-fsync.
  Der ACK eines Commits (inkl. fencing_token) wird ERST nach dem durablem
  Posterior+Ledger+Token erteilt; ein fehlgeschlagener durable Write rollt die
  In-Memory-Mutation vollständig zurück und wirft (kein ACK für verlorenen
  Zustand). Bandits ohne `state_path` müssen explizit `require_durable=False`
  setzen. Tests: Crash-nach-ACK-Recovery, Cross-Crash-Dedup (gleiches Token,
  nie re-appliziert), Rollback bei Broken-Disk, Lock-/Tmp-Hygiene, ungrounded
  Ledger-Einträge ebenfalls durable.
- Gate-B-Receipt v2 (`gate_b_v2`): zwingend volle Bindung (package_id,
  generation, revision, witness, control='unpatched_9002_vs_patched_control_9006',
  issuer) PLUS echte Provenance: `provenance_sha256` = SHA-256 über den
  kanonischen Bindungsinhalt (identische Kanonisierung in scheduler.py und
  parallax_fork.rs, cross-language-Test vorhanden). `issued_at` muss parsebar
  sein (Python ISO-8601 / Rust RFC-3339 via chrono). Ein nacktes
  Vierfeld-JSON wird explizit abgelehnt. Default OFF.

**D5:** `gate_b_v1` wird abgelehnt (Schema-Check); `issued_at='not-a-time'`
wird abgelehnt (Zeitvalidierung). Negativtests in beiden Suiten.
**D6:** ACK nur nach durablem Save/fsync — Crash- und Rollback-Tests wie oben.
**D7:** `compare_control` bindet die volle Identität (observation_id, caller,
package, checkpoint, ptb_input_digest, patch_control_digest) — alice-vs-bob
mit gleicher ID ist unmöglich; Negativtests in beiden Suiten.
**D8:** Reservoir-Accounting ist jetzt aggregiert und transfer-korrekt:
legitime interne Transfers zwischen deklarierten Reservoirs
(A100/B100 -> A90/B110, y=[1,1], C=[[-10],[10]], extracted 0) sind konserviert;
abgelehnt wird nur unautorisierte Wertschöpfung (extracted > drawdown+tol) und
unautorisierter Wertverlust (drawdown > extracted+tol) außerhalb
Reservoir+Caller. Positiv- und Negativtests (Transfer/Create/Loss) in beiden
Suiten.

**Finale Ergebnisse (Scope-Freeze):** Python 42/42 bestanden (exit 0); Rust
14/14 bestanden (exit 0); pkg147-PARALLAX-Regression 13/13 bestanden (exit 0).
Kein Commit, kein Deploy, Schreibbereich unverändert (nur die 5 Task-Dateien).

