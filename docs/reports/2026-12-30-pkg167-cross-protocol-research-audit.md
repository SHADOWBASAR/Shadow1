# PKG167 — Cross-Protocol / Upgrade / Oracle / PTB / Invarianten-Forschungsaudit

**Task-ID:** PKG167-FULL-AUDIT
**Agent:** shadow-lead-research (Collector-Run, Subagent)
**Datum:** 2026-12-30 (Europe/Berlin)
**Worktree:** `C:/Users/User/Desktop/Shadow1-openclaw-wt`, Branch `feat/openclaw-sync`
**HEAD:** `0625aec32b465c66bcbb9df7723f041051e42a2e` (viele Dirty-Dateien gehoeren laufenden Writern)
**Modus:** strikt read-only fuer Code/DB/Services/Git-Refs. Kein Commit/Push, keine Source-Edits, keine Service-/Credential-/ACL-Aenderung, keine Mainnet-TX, keine Secrets. Einziges geschriebenes Artefakt: dieser Report (`.json` + `.md`).

## 0. Auftrag und Evidenz-Trennung

Fundoientierte Cross-Protocol-/Upgrade-/Oracle-/PTB-/Invarianten-Recherche **ueber die tatsaechlich hydrierten Registry-Pakete und Move-Targets**. Konkrete Single- und Cross-Protocol-Kandidatenklassen, benoetigte Objekte/PTBs, geeignete Framework-Kombinationen und exakte fehlende Voraussetzungen fuer lokale Fork-PoCs; priorisierte, reproduzierbare naechste PoC-Schritte.

Evidenzstufen (strikt getrennt):

| Stufe | Bedeutung |
|---|---|
| **vorhanden** | Artefakt/Quelle real im Worktree/Registry vorhanden |
| **verdrahtet** | im Katalog/Code referenziert (Target, Entrypoint, Adapter), ohne laufzeitbelegte Wirkung |
| **ausgefuehrt** | auf VM real gestartet/gelaufen (Prozess/Log/Receipt) |
| **reader-belegt** | read-only per GraphQL/gRPC gelesen und mit Digest/Version belegt |
| **unabhaengig validiert** | von zweiter Instanz/Repo unabhaengig gegengeprueft |

**E2 = 0** (kein echter Zeuge + kein divergenter Patched-Control). **E3 = 0** (keine oeffentliche, reproduzierbare Upstream-Provenienz der Binaries). **full_loop_accepted = false**.

## 1. Ground Truth (vorhanden / belegt)

### 1.1 Registry
`data/knowledge/sui_mainnet_live_registry.json` (Harvester 2.0.0, harvested 2026-11-22): **42 Pakete / 22 Shared Objects / 221 exposed functions**.

PKG163-Korrekturen sind in der Worktree-Registry **angewendet** (Turbos_CLMM->`0xae5f1ee0…`, Supra->`0x5d8fbbf6…`, Supra_Dora->`0xc7abe17a…`, Switchboard_Oracle->`0x846e4d91…`, Haedal_LST->`0x0a47803b…`, Volo_Pool->`0x68d22cf8…`, Typus->`0x321848bf…`). Quelle: `docs/reports/2026-12-29-pkg163-registry-residual-research.json`.

**Offen in der Registry (2):**
- `packages.Aftermath_Router` = `0xaf8cd5ed…f7b` — keine belegte Router-ID mit Modulen `router+swap` (alle 6 Aftermath-Core-Versionen haben `router=null`).
- `packages.Pyth_Oracle` = `0x04434670…799` — `E1_OFFLINE_REGISTRY_PRIOR`, weder Version noch Module, keine belegte distinct Ersatzlinie.

### 1.2 Fork / VM1
`sui-fork` (sha256 `8cd44c19fd27…`) @ **CP 341905794, Epoch 1302**; `:9002` (unpatched), `:9005` (cross), `:9006` (patched-control). Quelle: `2026-12-29-pkg163-track3-vm1-full-hydration.json`, `2026-12-30-pkg165-t3-verifiers.json`.

### 1.3 Hydration-Receipt (ausgefuehrt)
Verifier RC 0: **63/63 Objekte** hydriert, 97 Store-Eintraege, **34 target_packages + 1415 target_functions**, `env.bin` sha256 `c9c72e44…`; Kampagne 84 Executions, 13 Zyklen, **0 Crashes**, stability 1/1.

### 1.4 Target-Katalog (verdrahtet)
17 Single-Protokolle + 4 Cross-Protocol-Triplets + Flash-Wrapper-Map + `SUPRA_DIIM_TARGET_ENTRYPOINTS` (konkrete Move-Entrypoints). Quelle: `scripts/movy_dual_solver_sync_orchestrator.py`.

12 verifizierte Pyth-PriceInfoObjects; **nicht hydrierte Feeds:** `USDT_USD, NAVX_USD, BUCK_USD, VSUI_USD`.

### 1.5 Frameworks (vorhanden)
movy 0.0.4 · sui-cli 1.85.2 · movescanner 1.1.3 · knowdit 1.1.3 · skry 1.0.0 · sui-prover 1.5.3 · revela 1.0.1-alpha · parallax 1.85.2 · certora (Binary fehlt, fail-closed). Klassen-Zuordnung siehe `FRAMEWORK_CAPABILITY_REGISTRY` in `src/sui_audit_workflow/triplet_matrix_and_control.py`.

### 1.6 Taxonomie (vorhanden)
30 Defect-Klassen (A1..F5) ueber 6 Touch-Channels; MWC 37 Weaknesses mit Shadow-Pendants; 5 UCB1-Strategie-Arme; Tier-2-Kausal-Kette **Rank #1: E1 -> F2 -> F1** (Oracle-Lag -> Liquidation-Dust -> Flash-Loan).

### 1.7 Kalibrierungs-Matrix (reader-belegt, aber STALE)
`calibrated_ground_truth_matrix.json`: 64 Findings (63 Klasse-A + 1 Klasse-B-Anker). **Referenz-CP 340259494 vs. aktueller Fork 341905794** — Statusaussagen ("Active on Current Fork") sind **nicht** auf den aktuellen Fork uebertragen; nicht unabhaengig validiert.

## 2. Single-Protocol-Kandidatenklassen

Jede Klasse: Defect-Klassen -> hydrierte Move-Targets -> benoetigte Objekte -> PTB-Form -> Framework-Kombination -> Evidenzstand -> fehlende Voraussetzung.

### S1 — Cetus CLMM (A1/A4) — checked_shlw-Wrap, Tick-Boundary, asymmetrischer Swap-Limit-Abort
- **Target:** `0x1eabed72…` `pool::swap` / `pool::flash_swap` / `pool::repay_flash_swap`
- **Objekte:** GlobalConfig `0xdaa46292…`, CLMM Pool USDC/SUI `0x51e883ba…`, Pool USDT-USDC `0x03d7739b…` (E1_OFFLINE_REGISTRY_PRIOR, nicht aufloesbar)
- **PTB:** flash_swap -> add_liquidity(get_delta_a/checked_shlw) -> repay_flash_swap
- **Frameworks:** z3 (QF_BV256 Maske) · parallax (:9002) · move_prover/sui-prover (`spec checked_shlw`)
- **Anker:** DOM-CETUS-SHLW-WRAP-001 (patched), DOM-CETUS-TICK-BOUNDARY-OVERFLOW-ABORT-073, DOM-CETUS-SWAP-ASYMMETRIC-LIMIT-ABORT-075
- **Fehlt:** Patched-Control-Divergenz (MP1); USDT-USDC-Pool nicht aufloesbar.

### S2 — NAVI Prime (E1/D1) — Oracle-Staleness + Flash-Loan-Hot-Potato
- **Targets:** `0xd899cf7d…` `incentive_v2::entry_borrow`, `lending::flash_loan_with_ctx`; `0xa99b8952…` `oracle_pro::update_single_oracle`
- **Objekte:** NAVI Storage `0xbb4e2f4b…`
- **Fehlt:** NAVI-Oracle-Shared-Object fehlt (nur Paket); Staleness-Schwelle nicht belegt.

### S3 — DeepBook v3 (D1/F2) — Flashloan-Receipt + Margin-Dust/Repay-Zero-Shares
- **Target:** `0x2c8d603b…` `pool::borrow_flashloan_base|quote`, `pool::swap_exact_quantity`
- **Objekte:** Registry `0xaf16199a…`, Pool SUI/USDC `0xe05dafb5…`
- **Fehlt:** deepbook_margin nicht im 42er-Satz.

### S4 — Scallop (E1/F2/C2) — Close-Factor PTB-Bypass + Stale-Price + Reserve-Deadlock
- **Target:** `0xefe8b36d…` `borrow::borrow`, `liquidate::liquidate`, `flash_loan::borrow_flash_loan`
- **Objekte:** Market `0xa7579752…`, Version `0x07871c4b…` (**Paket unresolved -> movy rc=101**)
- **Anker:** DOM-SCALLOP-LIQUIDATE-CAP-PTB-BYPASS-070, -STALE-PRICE-EXACT-SECOND-062, -RESERVE-DEADLOCK-009, -APM-STARVATION-013

### S5 — Suilend (B3/F2/D5) — Liquidation-Threshold-Diskontinuitaet + Isolated-Dependency
- **Target:** `0xf95b0614…` `lending_market::liquidate|borrow_request`
- **Objekte:** LendingMarket Main `0x84030d26f9…`, Reserve `0x84030d26d85e…`

### S6 — Bucket (D3/F2) — DOF-Orphan + borrow/absorb
- **Target:** `0xce7ff77a…` `buck::borrow`, `tank::absorb` · **Objekt:** Bucket Core `0x9e3dab13…` (initial_shared_version 6365975) · **Fehlt:** BUCK_USD-Feed.

### S7 — Aftermath (A4/F2) — Coin-Zero-Value-Split + Pool-Withdraw
- **Target:** `0xefe170ec…` `swap::swap_exact_in`, `pool::withdraw` · **Objekt:** PoolRegistry `0xfcc77449…` · **Fehlt:** Router-ID offen (MP6).

### S8 — Turbos CLMM (A1/E1/D2) — Swap/Flash-Swap + V1->V2-Upgrade-Diff
- **Targets:** `0x91bfbc38…` (V1) und `0xae5f1ee0…` (V2) · **Objekt:** Versioned `0xf1cf0e81…` · **Frameworks:** revela (V1->V2) + z3 + parallax.

### S9 — Oracles (E1/E2/D2) — Pyth/Supra/Switchboard/x_oracle
- **Targets:** Pyth `0x04e20ddf…`/`0x8d97f1cd…`, Supra `0x5d8fbbf6…`, Switchboard `0x846e4d91…`, x_oracle `0x00b53b0f…`
- **Objekte:** Pyth State `0x1f931023…`, 12 PriceInfoObjects, XOracle State `0x93d5bf09…`, Supra OracleHolder `0xaa0315f0…`
- **Fehlt:** USDT/NAVX/BUCK/VSUI-Feeds; Supra v3 `0x49795434…` nicht in Registry.

### S10 — LST (A1/B1/C3/E3) — Haedal/Volo (Slashing-Brick, OTW-Reuse, V1->V2)
- **Targets:** Haedal `0xbde4ba4c…` `staking::request_stake_coin|request_unstake_instant`; Volo `0x549e8b69…` `native_pool::stake|unstake`
- **Objekte:** Haedal Staking Pool `0x47b22476…`, Volo Native Staking Pool `0x7fa2faa1…` (initial_shared_version 34377055)
- **Anker:** DOM-LST-SLASHING-BRICK-PERMANENT-063, DOM-VOLO-EPOCH-UNSTAKE-051, DOM-HAEDAL-VAULT-LEGACY-041

### S11 — Typus DOV (C1/E1) — Oracle-Update ohne assert! + bid/exercise
- **Target:** `0x321848bf…` `typus_dov_single::bid|exercise` · **Anker:** DOM-TYPUS-ORACLE-ASSERT-039 · **Fehlt:** Typus-Shared-Objekte.

### S12 — Nemo Yield (B4/F2) — PT/SY-Swap + redeem_py
- **Target:** `0x45fe3ef1…` `market::swap_exact_pt_for_sy`, `py::redeem_py` · **Fehlt:** Nemo Market/PT/SY-Objekte.

### S13 — Wormhole (F5/E3) — VAA-Replay + authorize_transfer
- **Targets:** `0x5306f64e…` `vaa::parse_and_verify`; `0x26efee2b…` `complete_transfer::authorize_transfer` · **Objekt:** Wormhole State `0xaeab97f9…` · **Fehlt:** kein flash_wrapper.

### S14 — Kriya/FlowX/Bluefin (A1/E1) — DEX-Swaps + Perp-Trade/Withdraw
- **Targets:** Kriya `0xa0eba10b…`, FlowX `0xba153169…cae0`, Bluefin `0x3492c874…` · **Fehlt:** Shared-Objekte (Pools/Banks).

## 3. Cross-Protocol-Kandidatenklassen

| ID | Triplet / Kette | Pakete | Flash-Wrapper | PTB-Form |
|---|---|---|---|---|
| **X1** | E1->F2->F1 (triplet1) | Cetus + NAVI + DeepBook | cetus | DeepBook flashloan -> Cetus swap -> NAVI oracle/borrow |
| **X2** | E1->F2->F1 (triplet2) | Scallop + Suilend + Pyth | scallop | Scallop flash_loan -> oracle -> Suilend liquidate |
| **X3** | A1->E1->F3 (triplet3) | Kriya + FlowX + Bluefin | cetus | swap -> swap -> trade/withdraw |
| **X4** | A1->B1->F4 (triplet4) | Haedal + Volo + Nemo + Typus | nemo | unstake -> swap -> exercise |
| **X5** | A3/B4/F4 | x_oracle + Pyth + NAVI | — | price_update -> lending valuation |
| **X6** | F5/F4 | Wormhole + Token-Bridge + Cetus | — | VAA -> authorize_transfer -> swap |
| **X7** | A3/B4/F2 | Haedal/Volo + NAVI/Suilend | — | LST staken -> Kollateral -> borrow |
| **X8** | F2/F3 | Scallop + Suilend | scallop | N x liquidate in einer atomaren PTB |

Alle Cross-Klassen: **verdrahtet** (Triplet-Specs/Entrypoints), Einzelobjekte **reader-belegt**; **kein** zusammenhaengender Cross-Protocol-PTB wurde bisher auf dem Fork ausgefuehrt.

## 4. Geeignete Framework-Kombinationen

| Kausal-Kette / Klasse | Framework-Kombination | Strategie-Arm |
|---|---|---|
| E1-F2-F1 (Oracle/Dust/Flash) | parallax + z3 + sui-prover | `oracle_lag_liquidation_dust_flash` |
| D2-D5-C3 (Upgrade/Legacy) | revela + sui-prover + skry/movescanner | `package_upgrade_legacy_object_diff` |
| A1-A2-A4 (Micro-Drain/Rounding) | z3 + sui-prover + parallax | `micro_drain_rounding_accumulation` |
| D1-B1-F1 (Hot-Potato/Cross-Pool) | sui-prover + certora + z3 | `hot_potato_cross_pool_substitution` |
| A3-B4-F4 (Wrapper/Dezimal) | certora + z3 + parallax | `wrapper_decimal_collateral_desync` |

## 5. Exakte fehlende Voraussetzungen fuer lokale Fork-PoCs

1. **MP1 (kritisch):** Patched-Control-Divergenz fehlt — :9006-Upgrade BLOCKED (unsigned tx regression); `UPGRADE_FAMILY_NOT_DIVERGENT`, `e2_gate_eligible=false`. Ohne divergenten Patched-Control keine E2.
2. **MP2 (hoch):** keine `[BYTECODE_GROUNDED_SMT2]`-Theoreme -> Racer `total_races=0`.
3. **MP3 (hoch):** `0x5 SuiSystemState` nicht im Receipt; `0x6 Clock` nur via Master-Pre-Seed.
4. **MP4 (hoch):** Pyth-Feeds `USDT_USD, NAVX_USD, BUCK_USD, VSUI_USD` nicht hydriert.
5. **MP5 (hoch):** Scallop Version-Objekt `0x07871c4b` Paket unresolved -> movy-Abbruch.
6. **MP6 (mittel):** 10 NOT_FOUND-Diskrepanzen (2 OPEN, 1 Tippfehler-Zwilling `0xbfd4f1`<->`0xdfb4f1`, 1 FlowX-Praefix-Verwechslung).
7. **MP7 (mittel):** Linkage-Dep `0xecf47609…` fehlt (nicht fatal).
8. **MP8 (mittel):** Shared-Objekte fuer Kriya/FlowX/Bluefin/Nemo/Typus fehlen im 22er-Katalog.
9. **MP9 (hoch):** Source-/Binary-Provenienz — sui-fork-real ohne oeffentlichen Upstream -> E3=0.
10. **MP10 (mittel):** kein konkolischer flash_wrapper fuer Bridge/Oracle.
11. **MP11 (mittel):** Kalibrierungs-Matrix stale (CP 340259494 vs. 341905794).
12. **MP12 (niedrig):** Certora-Binary fehlt (fail-closed).

## 6. Priorisierte, reproduzierbare naechste PoC-Schritte

1. **P1 — X1 (triplet1):** Fork :9002 @ CP 341905794; Objekte (Cetus GlobalConfig/CLMM Pool, NAVI Storage, DeepBook Registry/Pool, Pyth PriceInfos) hydrieren; PTB DeepBook-flashloan -> Cetus-swap -> NAVI-oracle/borrow; movy (flash-wrapper cetus) + PARALLAX-Dry-Run; E_anom messen. *Blocker: MP2, MP1.*
2. **P2 — X8/S4:** Scallop Close-Factor-PTB-Bypass (10x liquidate atomar); Version-Objekt-Problem loesen. *Blocker: MP5.*
3. **P3 — S1:** Cetus checked_shlw Z3-Gegenbeispiel + Patched-Control-Kalibrierung + Tick/Swap-Abort-PTBs. *Blocker: MP1.*
4. **P4 — X7/S10:** LST-Slashing-Brick + LST-als-Kollateral (Haedal/Volo -> NAVI/Suilend). *Blocker: MP4, MP8.*
5. **P5 — S13/X6:** Wormhole VAA-Replay/Domain-Separation. *Blocker: MP10.*
6. **P6 — S3/S5:** DeepBook-Margin-Dust + Suilend-Threshold-Diskontinuitaet.
7. **P7 — S8/S9/S10:** Revela V1->V2-Upgrade-Diff-Kampagne (Supra/Turbos/Switchboard/Haedal/Volo/NAVI).

## 7. Offene Punkte

- Registry-Residuals OPEN: `packages.Aftermath_Router`, `packages.Pyth_Oracle`.
- 10 NOT_FOUND-Katalog-Diskrepanzen (s. MP6).
- `0x5 SuiSystemState` / `0x6 Clock` (MP3); Linkage-Dep (MP7).
- Patched-Control + grounded SMT offen (MP1/MP2).
- Kalibrierungs-Matrix stale (MP11).

## 8. Schutzregeln

Keine Code-/Crate-Aenderung, 0 Mainnet-TX, keine DB-/Graph-Resets, kein Swarm-Kill, keine Credential-/Gateway-/ACL-Aenderung, keine Secrets. Nur der eigene Report unter `docs/reports/` wurde geschrieben. E1/E2/E3 getrennt; **E2=0, E3=0, full_loop_accepted=false**.

## 9. Quellenindex

`data/knowledge/sui_mainnet_live_registry.json` · `data/knowledge/domain_sources/02_mwc_taxonomy_matrix.json` · `07_cetus_post_mortem_and_exploit_anatomy.json` · `calibrated_ground_truth_matrix.json` · `data/knowledge/canonical_defect_taxonomy.json` · `data/knowledge/real_world_framework_capabilities.json` · `data/knowledge/seed/{package-upgrade-invariants,ptb-state-invariants,oracle-data-integrity}.json` · `schemas/framework_capabilities_catalog.json` · `scripts/movy_dual_solver_sync_orchestrator.py` · `src/sui_audit_workflow/triplet_matrix_and_control.py` · `docs/reports/2026-12-29-pkg163-registry-residual-research.json` · `2026-12-29-pkg163-track3-vm1-full-hydration.json` · `2026-12-29-pkg163-vm1-registry-repair.json` · `2026-12-30-pkg165-t3-verifiers.json` · `2026-12-30-main-vs-openclaw-function-gap.json` · `2026-12-27-sui-framework-research.md`
