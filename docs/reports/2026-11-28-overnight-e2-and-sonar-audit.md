# Overnight E2 Forensics, PARALLAX :9005 Readiness & CI/SonarQube Audit (2026-11-28)

- **Auditor:** `ober-e2-ci-audit-28` (Stufe 11 / `PKG-57` Vorprüfung)
- **Target:** GCP `shadow-control` (`shadow-511912`, `europe-west3-a`, IAP), Local Repo `feat/movy-01-06-integration`
- **Mode:** Strictly Read-Only (`?mode=ro`, `PRAGMA query_only=ON`, `0` Mainnet-Tx)

## 1. Forensik der 4 `VERIFIED_E2`-Kandidaten (`ipc_validation_queue`)

Abfrage auf `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3?mode=ro` (`WHERE status='VERIFIED_E2' OR evidence_tier IN ('E2','E3')`) ergab **4 Einträge**:

| `queue_id` | `job_id` | Protokoll / Modul / Funktion | `property_id` | Zeugen (`primary` + `secondary`) | `mask` | `patched_control` | `net_delta_usd` | `bayes_confidence` | `bcs_tx_v1` | `verifier_signoff` |
|---|---|---|---|---|---|---|---|---|---|---|
| `842` | `JOB-EXEC-441094-47-1795832992980` | `Supra::rule::set_price` | `PROP_DYN_SUPRA_RULE_458` | `Movy` (`fuzzer`) + `z3` (`smt`) | `66` | `ZERO_LOSS_PASS` (`1`) | `0.0` | `0.934615` | `null` | `0` |
| `846` | `JOB-EXEC-441094-55-1795833280257` | `Supra::rule::set_price` | `PROP_DYN_SUPRA_RULE_458` | `Movy` (`fuzzer`) + `z3` (`smt`) | `66` | `ZERO_LOSS_PASS` (`1`) | `0.0` | `0.934615` | `null` | `0` |
| `884` | `JOB-EXEC-441094-142-1795837084183` | `Switchboard::rule::assert_price_not_stale` | `PROP_DYN_SWITCHBOARD_RULE_636` | `Movy` (`fuzzer`) + `z3` (`smt`) | `66` | `ZERO_LOSS_PASS` (`1`) | `0.0` | `0.934615` | `null` | `0` |
| `888` | `JOB-EXEC-441094-149-1795837379300` | `Pyth::price_info::new_price_info_object` | `PROP_DYN_PYTH_PRICE_INFO_760` | `MoveScanner` (`scanner`) + `cvc5` (`smt`) | `34` | `ZERO_LOSS_PASS` (`1`) | `0.0` | `0.934615` | `null` | `0` |

### Bewertung nach `E1/E2/E3`-Gesetz
- **E2-Status:** Technisch erfüllen alle 4 Einträge die 2-Familien-Disjunktheit (`fuzzer+smt` bzw. `scanner+smt`), `non_vacuous_verified=1`, `patched_control=ZERO_LOSS_PASS` und `bayes_confidence=0.934615 >= 0.9346`. Allerdings sind `842` und `846` Duplikate desselben Targets/Properties (`PROP_DYN_SUPRA_RULE_458` auf Checkpoint `341905794`), sodass **3 eindeutige E2-Kandidaten** vorliegen.
- **E3-Readiness (PARALLAX `:9005`):** **NICHT E3-bereit.** PARALLAX `:9005` und `:9002` lauschen zwar aktiv auf `127.0.0.1` (`LISTEN`), aber für `E3` fehlen bei allen 4 Kandidaten:
  1. `net_delta_usd > 100.0` (aktuell `0.0`),
  2. `bcs_tx_v1` / `type_tags_bcs` / `patched_control_tx_bcs` (alle `null`),
  3. `verifier_signoff = 1` (aktuell `0`).

## 2. `ipc_smt_witnesses` & `strategy_pivots.jsonl` & `movy_runs`
- **`ipc_smt_witnesses`:** `247` geerdete SAT-Zeugen gesamt (`177 cvc5`, `70 z3`), alle `sat_status='SAT'`, `bytecode_grounded=1`, `non_vacuous_state='CONFIRMED_NON_VACUOUS'`.
- **`strategy_pivots.jsonl`:** `3` Pivots auf `scallop_protocol` (`default` $\to$ `fn-filter-swap-borrow`, `--include-functions swap,borrow,flash`), `executions` `23872 -> 29000 -> 32663`, `abort_rate` `0.996356 -> 0.997336`, `coverage_hits: 1`.
- **`movy_runs/*/output_latest/`:** Aktive Artefakte in `cetus_clmm/output_latest/` und `deepbook/output_latest/` (inkl. `crashes/`, `solver_witnesses/`, `eval.jsonl`, `grpc_hydration_receipt.json`).

## 3. `@sonarqube` & CI-Gesamtbild
- **SonarQube PR `#3` (`SHADOWBASAR_Shadow1`):** `Quality Gate: Passed`.
- **GitHub Actions (`feat/movy-01-06-integration`):** Letzter Run `46095142090` (`pull_request`) `completed / success`.
- **GitLab CI (`antifalse-group/Shadow1`):** Letzte Pipeline `#3125576314` (`#76`) `success`.
