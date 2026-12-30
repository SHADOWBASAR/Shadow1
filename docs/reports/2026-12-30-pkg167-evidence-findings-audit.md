# PKG167 — Unabhängiger Read-only Anti-FP- / Evidenz-Audit (Findings & Bounties)

**Task:** PKG167-FULL-AUDIT · **Agent:** shadow-evidence-reviewer · **Modell:** azure-sdao/FW-DeepSeek-V4.1-Flash
**Erstellt (UTC):** 2026-12-30T12:20:00Z
**Worktree:** `C:/Users/User/Desktop/Shadow1-openclaw-wt` (feat/openclaw-sync @ `0625aec32b465c66bcbb9df7723f041051e42a2e`, dirty, 301 Einträge)
**Modus:** strikt READ-ONLY. Kein Commit/Push/Deploy, keine Source-/DB-/Service-/Git-Ref-/Credential-/ACL-Änderung, keine Mainnet-TX, keine Secrets. Einzige Schreibungen: dieser Report (`.json`/`.md`).

---

## 1. Ergebnis in einem Satz
Es gibt **echte E1-Kandidaten** aus laufenden VM1-/VM2-Läufen, aber **keinen einzigen unabhängig validierten** Befund: Jeder Kandidat ist **einfamilig** (kein zweiter orthogonaler Zeuge), und die **live Patched-Control ist unbewiesen** (fail-closed). Damit gilt unverändert **E1-only, E2=0, E3=0, full_loop_accepted=false — kein GO, keine bountyfähige Einreichung.**

## 2. Methode & unabhängige Zeugen
- Git (rev-parse/log/status/grep), Lesen von `coordination.json`/`progress.json`/`docs/reports/*`, Parsen der Kandidaten-/Anti-FP-Artefakte mit `Shadow1/.venv/Scripts/python.exe`.
- **Eigene Read-only-SSH-Readbacks** (BatchMode; Keys nur namentlich referenziert; 0 Secrets ausgegeben):
  - **VM1** `azureuser@20.7.147.218`, **VM2** `azureuser@20.84.49.17`.
- Die unten zitierten Werte sind teils **doppelt belegt**: Writer-Report **und** unabhängiger SSH-Readback.

## 3. Unabhängiger VM-Readback (Ist-Zustand)
**VM1 (shadow-vm1):**
- 15 aktive Units: alle **10 Movy-Subcommands** (op01..op10) + rust-controller + prometheus-exporter + otlp-timer.
- `/srv/shadow/prod/repo` **vorhanden, mit .git**, HEAD = `0625aec3…` (⇒ T6 ist erledigt).
- `/dev/shm/shadow_ipc/grounded_smt_queue` **leer**; `solver_witnesses.json` = `{grounded_sat_count:0, witnesses:[]}` ⇒ **kein** geerdetes SMT2.
- `live_crashes_stream.jsonl` (1 Zeile): `0xdee9::pool_accounting::register_exp`, `TypedBugOracle 19260817`, **checkpoint 339738000**.
- `movy_sync_orchestrator_status.json`: `heavy_verifier_queue_sync.node2_host = 20.83.33.78` (**veraltete IP**), `QUEUES_EMPTY`.

**VM2 (shadow-vm2):**
- 9 aktive Units (0 Movy), PARALLAX :9002/:9005/:9006 aktiv.
- T3-Run-Dir `/srv/shadow/prod/runs/pkg165-t3-verifiers-20261230/` (prover/, knowdit_engine/ 5 Pakete, patched_control/).
- `prover-full-…json`: **179 Boogie-VCs, failed_targets=1, counterexample_detected=true, status=COUNTEREXAMPLE, verified_targets=0, E3=0** (Move-stdlib-Spec, uq32_32/uq64_64 int_mul).
- `parallax_9006_patch_attestation.json`: **UNPROVEN_VERSION_MISMATCH**, `distinct_patched_state=false`, `e2_gate_eligible=false`, `digest_9002/9006=null`, `magic_0xa11ceb0b_ok=false`.
- `upgrade-9006b.log`: gRPC Internal **„Transaction was not signed by the correct sender"** (unsigned-tx wird verworfen) ⇒ Upgrade blockiert.
- `static_decompile_status.json`: cycle 85, target `query`, DEGRADED, 141 mv, **revela_ok=0**, disasm_v7_fallback=141, tree_sitter **ERROR**; `skry_findings=0` (v7).
- `skry_movescanner_gate_status.json`: skry OK / **NO_FINDINGS**, `skry_edges_count=62`; movescanner **UNSUPPORTED_BYTECODE_V7**.
- `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3`: nur Tabelle `ipc_stream_telemetry` (2 Zeilen) — **keine** `ipc_validation_queue`, **keine** 930 PENDING.

> Die historische Queue „930 PENDING / 54 UNPROVEN / 12 CLAIMED" (2026-12-13) lag auf dem **alten** Azure-Substrat und ist auf der aktuellen VM2 **nicht** vorhanden.

## 4. Evidenzstufen (sauber getrennt)
| Stufe | Inhalt |
|---|---|
| **vorhanden** | Units/Prozesse, Tool-Binaries (move-scanner 1.1.3, sui-fork 1.85.2, z3 4.13.4, cvc5 1.4.2, bitwuzla 0.11.1, boogie 3.5.8.0, sui-prover 1.5.3), gestagtes Patched-Control-Manifest, Run-Dirs, 69er-Katalog, 100PLUS-Receipt |
| **verdrahtet** | `rust_controller::main.rs::is_sql_e2_ready` (fail-closed, `patched_control_status` Default `NOT_RUN`); `mission_filter::resolve_distinct_patched_control_digest`; xfw-Bridge mit Live-Caller; petri `attack_paths_v3` im Queue-Step |
| **ausgeführt** | 10 Movy-Ops (VM1); skry 62 Findings auf kd (v6); sui-prover 179 VCs/1 CE; knowdit 5 Pakete; xfw-Sweep 250 Kandidaten gerankt |
| **reader-belegt** | teilweise: :9101-Counters (93/197/Status), static_decompile_heartbeat, map_elites (50 Zellen), xfw `candidates_ranked=250` **aber** `candidates_enqueued_pending=0` |
| **unabhängig validiert** | **KEINE** Protokoll-Schwachstelle (kein E1-Kandidat mit gebundenem 2. orthogonalen Zeugen + ausgeführtem Patched-Control) |

## 5. Echte E1-Kandidaten (nicht validiert)
| ID | Quelle | Familie | Bindung | Bewertung |
|---|---|---|---|---|
| E1-VM1-CRASH-deepbook-register_exp | VM1 crash stream | movy-Oracle | datiert (cp 339738000 ≠ 341905794), Einzelzeile | Roh-Kandidat |
| E1-VM2-SKRY-kd-62 | VM2 skry (T3+Readback) | skry datalog (einfach) | statisch, v7=0 (korrekt) | Kandidat |
| E1-VM2-SUIPROVER-movestdlib | VM2 prover-full | sui-prover (einfach) | Tooling/Spec-Ebene | Tool-Kandidat |
| E1-T5-XFW-250 | VM2 xfw/map_elites | revela-Ranking | 0 enqueued, Pareto-Front leer | Ranking-Kandidat |
| E1-REPO-LEDGER-cetus-shlw | `data/memory/verified_findings_ledger.jsonl` (3) | SMT-Race | **stale**: R1-Demotion → E1; net=0; CALIB-01 (mainnet 2025-05-22 gepatcht) | eigentlich E1 |
| E1-CATALOG-69-20261115 | 69er-Report | gemischt | **49/69 Zieldateien fehlen im Repo**, Harnesse nicht in `packages/`, Test fehlt | **ungebunden** |
| E1-BATCH-100PLUS-20261213 | 100PLUS-Receipt | statischer Gate-Batch | 543 Items in **0,32 s**, Label E2_TECHNICAL (≠ E2) | ungebunden |
| E1-REPO-DEFENSIVE-PKGS | `packages/navi_prime_defensive_audit`, `suilend_defensive_audit` | lokale Fixtures | navi: `get_dual_oracle_price` ohne `#[test]`; suilend: 5 `#[test]` | lokale Fixtures |

## 6. Fehlende zweite orthogonale Zeugen
- Jeder Live-Kandidat ist **einfamilig**: skry-only, suiprover-only, movy-oracle-only, revela-only.
- `is_sql_e2_ready` verlangt **`has_disjoint_second`** (≥2 disjunkte Familien) **und** `non_vacuous` **und** `p_bounty_score ≥ 0.9346` **und** ausgeführtes Patched-Control.
- Der einzige historische „zweite Zeuge" (:9006 patched control) ist **live unbewiesen**.

## 7. E2-Blocker
1. **Patched-Control unbewiesen** (Attestation UNPROVEN, `e2_gate_eligible=false`).
2. **Unsigned-tx-Regression** auf frischen Forks (Signaturprüfung schlägt fehl) ⇒ Upgrade :9006 blockiert.
3. PKG-162 Fork-Datadirs (echter patched v8-State) **nicht restartbar** (Seed-Manifest-Vergleich).
4. **Kein tx-by-digest-Query** auf sui-fork 1.85.2.
5. **Triple-SMT-Racer races=0** (geerdete Queue leer).
6. **Gate C ($100 net)** von keinem Kandidaten erreicht (net=0).
7. **Cross-VM-Fluss kaputt**: Orchestrator `node2_host=20.83.33.78` (veraltet) ⇒ `QUEUES_EMPTY`; VM2-Bus ohne `ipc_validation_queue`.

## 8. E3-Blocker
- E3 setzt validiertes E2 **plus** >$100 Netto-Extraktion auf Mainnet-Fork voraus; **E2=0 ⇒ E3=0**. 0 Mainnet-TX (Vertrag).

## 9. Warum bisher keine validierten Bounties vorliegen
1. **Anti-FP-Triage:** 100 % der hoch-gerankten statischen Funde (tainted-amount-drain, tainted-state-modification, admin-bypasses-pause, generic-type-mismatch, pause-check-missing, single-step-ownership) sind **False Positives** (Objektkapselung `&AdminCap`/`&ProtocolFeeCap`, `public(package)`-Sichtbarkeit, mathematische Schranken `assert!(amount<=earned_fees)`).
2. **Movy:** 3.222.693 reale PTB-Ausführungen über 28 Targets, **0 ausnutzbare Crashes**; die 97 Kriya-„Crashes" sind harmlose `u128→u64`-Downcasts (durch `fee<=1e6` beschränkt).
3. Differenzielle :9002/:9006-Abweichungen waren nur **E2-TECHNICAL-Aborts** ohne Fondsextraktion.
4. **Kein E2:** Producer haben früher E2_TECHNICAL für einfamilige SAT/sui-prover-Counterexamples fabriziert; **PKG162-R1 (2026-12-29) hat sie alle auf E1 herabgestuft** (kein orthogonaler Zeuge, kein gebundener :9006-Readback).
5. Historische **Overclaims** (69er-Katalog $5,2 M; 100PLUS 193 „E2_TECHNICAL" in 0,32 s) sind ungebunden/statisch und widersprechen dem fail-closed Gate.
6. Der einzige Live-Crash-Kandidat ist **datiert und nicht reproduzierbar**.
7. Fazit: Jede jetzige Einreichung (Immunefi/Sui Foundation) wäre ein False Positive.

## 10. Anti-FP-/Overclaim-Findings (an Autoren)
- **P1** 69er-Katalog: `gate_b/gate_c passed`, $5.212.400 Netto über 69 CRITICAL/HIGH — aber 49/69 Zieldateien fehlen, Harnesse/Tests nicht im Repo ⇒ **nicht reproduzierbar**; als überholt markieren.
- **P1** 100PLUS-Receipt: 193 „VERIFIED_E2_TECHNICAL" aus 0,32 s statischem Lauf ⇒ umetikettieren (kein E2).
- **P2** Repo-Ledger: 3 `E2_TECHNICAL`-Zeilen (cetus_checked_shlw) nach R1-Demotion **stale** ⇒ auf E1_CANDIDATE re-tiern.
- **P2** SSOT-Drift: T8/T5 sagen „`/srv/shadow/prod/repo` + shadow-env absent (T6 pending)", Readback zeigt Repo @ HEAD ⇒ reanchor.
- **P2** Orchestrator `node2_host=20.83.33.78` (veraltete IP) ⇒ Cross-VM-Queue leer.

## 11. Grenzen & Schutz
- Read-only; `E2=0`, `E3=0`, `full_loop_accepted=false`; 0 Mainnet-TX; 0 DB-/Graph-Resets; 0 Secrets; F-27/F-28 nicht angetastet.
- Kein GO. Keine Upgrades ohne zweite orthogonale Zeugenfamilie **und** ausgeführten Patched-Control-Readback.
- Report-Artefakte: `docs/reports/2026-12-30-pkg167-evidence-findings-audit.json`, `docs/reports/2026-12-30-pkg167-evidence-findings-audit.md`.
