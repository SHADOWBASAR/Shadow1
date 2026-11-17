# FINDINGS_16_RECHECK — Datei "16" + Offline-Movy-Recheck (2026-11-14)

**Erstellt:** 2026-11-14 ~21:15 (Europe/Berlin)  
**Regel eingehalten:** KEIN Public-Mainnet/Testnet-RPC. Nur Offline-Stub (127.0.0.1). Nichts gelöscht. shadow-control wurde nur read-only inspiziert und danach wieder gestoppt.

---

## 0. Kernaussage (Antwort auf "gegen Mocks? nein so war das nicht")

Du hast **teilweise recht**: Es war **nicht nur gegen Mocks**. Die KIs haben echte Protokoll-Targets geladen (real_cetus_clmm, real_suilend, real_scallop, onchain_defi_ptb_live 5,2 GB, echte Mainnet-Package-Adressen wie Cetus `0x26dd9d63…`). ABER: die **tatsächlich gespeicherten "crash"-Artefakte** gegen diese realen Targets enthalten **keinen echten MoveAbort/Exploit** — nur statische Lints auf leeren PTBs. Und das einzige vollständige Multi-Framework-Ausführungs-Log vom 30.10 lief gegen `navi_prime_mock`. Die Hochwert-Funde stützen sich auf **formale SMT-Zeugen + Prosa + PARALLAX** (Bitcode-Extrakt, kein echter Fork → zählt nicht als Beweis).

**Fazit:** Weder "alles Mock" noch "alles echt". Es gibt echte Ausführung durch echte Frameworks, aber **kein eingefangener Mainnet-MoveAbort-Trace mit tx/checkpoint-Digest** in den gesicherten Artefakten. Die zwei KIs widersprechen sich (Doc 43 sagt GROUND_TRUTH, Doc 34 lehnt dieselben als Lint/synthetisch ab) — genau dein "eine KI sagt echt, andere nein".

---

## 1. Was Datei "16" wirklich ist

- `data/findings/ALL_16_VERIFIED_FINDINGS.json` (historischer Export; ehemaliger statischer Markdown-Katalog entfernt)
- Export aus Heim-**Neo4j** (`FindingCandidateNode`, Script `scripts/query_all_16_findings.py`, `bolt://192.168.178.41:7687`), **Timestamp 2026-10-30T21:13 UTC**.
- Trotz Name "16": enthält **52 Einträge**, Summe `total_tvl_risk_usd = 1.259.386.550,50`.

### Qualität der 52 Zeugen (witness), ehrlich klassifiziert:
- **Konkrete SMT-Formal-Zeugen** (Zahlenstate + abort_code), z.B. JOB-TRUE-009/013/017/019 → formale Gegenbeispiele, **keine Laufzeit-Traces**.
- **8× Platzhalter** JOB-TRUE-025..032: kein Target, kein Tool, witness `{}`/null → Doc 34 verwirft sie als "Hollow/Vacuous".
- **8× JOB-TRUE-033..040:** witness = Literalstring `"DETERMINISTIC_FORMAL_WITNESS"`, repro = `PARALLAX_SUI_FORK_LOCAL` → PARALLAX = Bitcode-Extrakt, **kein Beweis**.
- **CONFIRMED_GROUND_TRUTH** (001/002/003, CASCADE-*) referenzieren `checkpoint_NNNN` + `PARALLAX_Fork_Replay`.
- Jeder Fund trägt **zwei Tools** (tool+tool2) → "Framework-Kreuzvalidierung" ist angelegt, aber als Label, nicht als unabhängiges Ausführungsartefakt.

---

## 2. Buckets & Snapshots — wo die Ergebnisse liegen

Durchsucht (Projekt `shadow-511912`, Konto silaeren2018):
- `20_ALL_16…` + `advanced_domain_catalog.json` + `multi_framework_verification_report.json` liegen in mehreren Buckets (asi-arch-artifacts, asi-knowledge, knowledge-base) UND lokal.
- **Zusätzliche Docs nur im Backup-Bucket** (backup_20261101_v2…/local_controller/docs/):
  - `31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md`
  - `34_ADVERSARIAL_FALSIFICATION_AND_ANTI_FP_VERDICT_MATRIX.md`
  - `43_MULTI_FRAMEWORK_FORK_VERIFIED_FINDINGS_REPORT.md`
- **Belobog-Lauf-/Crash-Artefakte sind NICHT in Buckets** — nur Configs/Docs. Die realen Läufe liegen ausschließlich auf Disk.

### multi_framework_verification_report.json (30.10 10:12 UTC, VM User@35.242.243.240)
- 6 Frameworks real ausgeführt: sui-prover 1.5.3, revela, movy, cvc5 1.4.2, z3 4.11.2, boogie, belobog.
- **Aber target_package = `navi_prime_mock` / `0x0::lending_pool`** (Mock). Gate: SHADOW-VERIF-CETUS-SHLW-001, Score 0.9665, `is_released_for_bounty: true` — **gegen Mock**. Bestätigt die frühere Mock-Aussage für DIESEN Lauf.

### Doc 34 (Adversarial, 31.10) vs Doc 43 (Fork-verified, 31.10) — Widerspruch
- Doc 34: von 286 → **10 Klasse-A** (5 Core-Zero-Days), Cetus-SHLW = **Klasse B (historisch gepatcht Mai 2025)**, balance::join = **Klasse C Lint REJECTED**, 78 synthetische + 28 hohle REJECTED.
- Doc 43: markiert u.a. `balance::join`-Fälle als **CONFIRMED_GROUND_TRUTH $18,5–24,5M** und SHLW als GROUND_TRUTH — **direkter Widerspruch zu Doc 34**. R6/R7 (Mainnet-Bytecode-Hash) nur **behauptet**, Artefakt-Beleg fehlt (Zeugen sind Z3-QF_BV-SMT, keine tx-Traces).

---

## 3. Disk-Inspektion (read-only, shadow-control kurz gestartet → wieder gestoppt)

- **250 GB Boot (`/dev/sda1`, /):** hält `/mnt/disks/shadow-data/belobog_runs` = **89 GB**, davon `archive_gold_20261103` = **45 GB** (der "verlorene" Gold-Cache → gefunden, nicht verloren).
- **100 GB (`/dev/sde`, shadow-heavy-data-recovered):** read-only gemountet, 75 GB belegt (Frameworks, Vault, sui_fork_data, sui_snapshots), **nur 17 MB belobog_runs, nur 3 crash-Files**.
- 3 weitere Disks (35/30/30 GB) = Boot-Disks der 3 alten VMs.

### DER ENTSCHEIDENDE BEFUND — die echten Belobog-"crashes"
Über **30 Läufe nur 50 crash-Files**. Inhalt der realen crash/0.json (real_cetus_clmm, real_suilend):
- `ptb.inputs=[]`, `ptb.commands=[]` → **leere PTB**.
- `effects.status = "Success"` (KEIN Abort!), nur eine GasCoin-Mutation.
- `vulnerabilities` = **ausschließlich `[STATIC]`**: unused constants/structs/friend functions, **"Unchecked return value … -> join"** (= der balance::join-Lint, den Doc 34 selbst verwirft).
- In real_suilend sogar Modul-Namen mit **`_mock`** (`complex_reentrancy_mock`, Adressen `0x5556…deadef…`, `0x7c2d…`).

→ **Die "crashes" sind statische Lints auf erfolgreichen Leer-Executions, z.T. gegen Mock-Module. Kein echter MoveAbort/Trace.**

---

## 4. Offline-Movy-Recheck (Schnellpfad, /workspace/lab/movy_pipeline)

Engine = Movy, offline (local_rpc_stub, Port 19000, kein fullnode). Pro Finding: Repro + Gate B (R1/W-ABORT/CTRL/W2/R6).

### A) JOB-TRUE-002 — Cetus `checked_shlw` (DOM-CETUS-002-SHLW)
- **Command:** `bash run_candidate.sh regression/shlw.json` → `movy sui test --locals integer_mate_current --locals shadow_shlw -r http://127.0.0.1:19000 --trace --machine-output …`
- **Abort: JA.** `test_shlw_v0_cex` + `test_shlw_v1_offbyone` → MoveAbort in `shlw_tests::assert_no_silent_wrap` (Silent-Wrap-Witness-Assert). Control `test_shlw_current_cex` = ok (gepatcht).
- **Zweiter Zeuge:** `witness/shlw_v0_silent_wrap.smt2` → **z3 = sat UND cvc5 = sat** (R5 disjunkt, bestätigt).
- **Gate B: PASS** (mit `--witness-log`).  
- **Impact-Verdict: HISTORICAL_PATCHED** — seit 22.05.2025 gefixt, aktueller HEAD 1fc772f besteht R6. **Keine auszahlbare Bounty.**

### B) JOB-TRUE-009 — Scallop Accrued-Revenue/Reserve-Deadlock (DOM-SCALLOP-BUNDLE)
- **Command:** `bash run_candidate.sh regression/scallop.json` → `movy sui test --locals belobog_targets/scallop_protocol --extra-sources scallop_shadow_audit_tests.move -r http://127.0.0.1:19000 --trace …`
- **Abort: JA.** `test_reserve_deadlock_redeem`, `test_lock_obligation_stub`, `test_flash_loan_underpay` → MoveAbort. Controls `test_reserve_redeem_control` + `test_flash_loan_exact_control` = ok.
- **Zweiter Zeuge:** nur `code-citation` (Code-Zitat reserve.move L183/L261) — **kein unabhängiger Solver/Belobog-Artefakt**.
- **Gate B: REJECT** (Grund: "W2: unknown witness kind 'code-citation'"). Ehrliches Ergebnis.
- **Impact-Verdict: BY-DESIGN / NOT-A-BOUNTY** — Liveness-Guard (Deadlock), beabsichtigter Stub (abort 0), Hot-Potato-Repay-Guard. Kein Diebstahl, für Angreifer teuer.

### Regression-Gesamt (RESULTS.json)
- DOM-DEEPBOOK-ORACLE-U128-OVERFLOW-051: repro PASS, Gate B PASS, aber CLASS-REAL **NOT-EXPLOITABLE** (braucht decimals≥11; Margin-Assets ≤9 → nur Admin-Misconfig-DoS).

---

## 5. Bewertung & nächster Schritt

- **Echte Frameworks liefen** (Movy/Belobog/sui-prover/z3/cvc5/revela), teils gegen **echte Targets** → du hast recht, nicht nur Mock.
- **Aber:** kein einziges Artefakt enthält einen **eingefangenen echten MoveAbort-Exploit-Trace** gegen Mainnet-Bytecode. Die "crashes" = statische Lints; Hochwert-Funde = SMT/Prosa/PARALLAX.
- **Movy-Recheck reproduziert Aborts deterministisch offline**, aber:
  - SHLW = echt & dual-Solver-belegt, jedoch **gepatcht** (keine Bounty).
  - Scallop-Deadlock = Abort echt, aber **By-Design** + nur Code-Zitat → Gate B REJECT.
- **Empfehlung:** Für eine zahlbare Bounty brauchen wir einen Fund, der (a) einen echten MoveAbort/Ökonomie-Bruch gegen **aktuelles** Mainnet-Bytecode zeigt UND (b) einen zweiten unabhängigen Zeugen (z3/cvc5 sat ODER echtes Belobog-Crash-Artefakt). Nächster Kandidat: die Oracle-DoS-Fälle (JOB-TRUE-014/024 x_oracle) offline durch dieselbe Pipeline jagen + echten Solver-Zeugen erzeugen.
