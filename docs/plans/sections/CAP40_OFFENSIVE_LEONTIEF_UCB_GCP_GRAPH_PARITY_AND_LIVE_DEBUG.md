# Kapitel 40: Vollleistungs-GCP (`12 vCPU / 112 GiB`) + Revela-/Prover-Azure, Fehlerfreie Graph-/Corpus-Parität, Offensiver `8-Op`-Leontief MIT UCB1 & Kombinations-Rückführung sowie Echtzeit-Framework-Debugging (`PKG-90..95`, `v18.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md`](CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md)  
> **Verknüpfte Verträge & Vorgängerkapitel:** [`CAP32–CAP39`](README.md) &bull; [`STAGE-19`](../stages/STAGE-19-PKG-90-95-offensive-leontief-ucb-gcp-parity-and-live-debug.md) &bull; [`implementation_plan.md` (`Kapitel 40`)](../../../implementation_plan.md) &bull; [`2026-12-07-shadow-end-to-end-repair-handover.md`](../../reports/2026-12-07-shadow-end-to-end-repair-handover.md) &bull; [`config/environments.json`](../../../config/environments.json)

---

### § 40.1 Strategische 4-Knoten-Aufgabenteilung ohne Drossel & ohne Mocks (`GCP Heavy Primary` + `Azure Revela/Formal` + `Jetson GPU` + `OpenClaw :18790`)

Nach erfolgreicher Grundreparatur in [`CAP39`](CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md) (`PKG-84..89`, `HEAD 22a5c1d5`) deckte die forensische Live-Messung vom `2026-12-07` über beide VMs **acht konkrete Durchfluss- und Paritätsengpässe (`B1–B8`)** auf, weshalb trotz funktionierendem Kernloop weiterhin `E2 = 0, E3 = 0, full_loop_accepted = false` galt:

| ID | Live gemessener Engpass (`2026-12-07`) | Empirischer Beleg (Azure / GCP) | Lösungspaket |
| :--- | :--- | :--- | :---: |
| **`B1`** | Stilles Verschlucken von `:9002` gRPC-/VM-Replay-Fehlern | GCP `24/24` echte PTBs (`bcs_len=493`, `witnesses=2`) -> `REJECTED_UNVERIFIED_FORK_REPLAY` ohne `grpc_status` oder `vm_error_detail` | **`PKG-90`** |
| **`B2`** | Discounted-UCB1-Score-Explosion (`3.568.315.220,16`) | Azure `selected_arm=Skry_Datalog_CPG arm_score=3568315220.1644` durch `discounted_pulls`-Unterlauf auf `~1e-18` bei `record_pull=false`-Timeouts | **`PKG-92`** |
| **`B3`** | `Z3_cvc5_SMT` SAT-Blacklist-Falle | Azure `8/8`, GCP `35/35` `CounterexampleFound` fälschlich als `FALSIFIED_FP -> PENALIZE_COGNEE_AND_BLACKLIST_SLUG` abgestraft | **`PKG-91`** |
| **`B4`** | Controller-`Movy` `exit=101`-Kollision & `PARALLAX` `54/54` `NotApplicable` | Gemeinsames `--install-dir` kollidiert mit Daemon-Fuzzern; fehlende `NotApplicable`-Diagnose | **`PKG-91`** |
| **`B5`** | Azure CPU-Starvation (`exit=124`) & `sui-prover` `exit=1` | Azure `Knowdit 9/11`, `Skry 5/6` Timeout (vs. GCP `51/51 exit=0`); `Sui_Move_Prover 7/7 exit=1` ohne `stderr_tail` | **`PKG-91`** |
| **`B6`** | Fehlendes `:9005` Patched-Control-Overlay (`D_patched != D_unpatched`) | `UNPATCHED_CONTROL_STATE_SKIPPED` blockiert korrekt Fake-`ZERO_LOSS_PASS`, bis ein eigenständiges Patch-Manifest existiert | **`PKG-90` / `PKG-93`** |
| **`B7`** | GCP Split-Brain `data/memory` & fehlender `373.740`-Corpus / `kuzu_store` | GCP `/opt/shadow/current/data/memory` zeigte auf `Shadow1_e75bc594` (ohne Kùzu/CPG/PGQ/Helix!), während `/srv/shadow/prod/data/memory` veraltete `50 MB` CPG hielt; `function_defect_eval_space_373740.jsonl.gz` fehlte komplett | **`PKG-94`** |
| **`B8`** | Offene UCB-Erfolgs-Kombinations-Rückführung ins Domänenwissen | `StrategyFamilyBandit` & `asi_arch_memory.db` speisten geerdete Class-2/3/4-Kombinationserfolge noch nicht zurück in `_collect_adaptive_30class_protocol_coupling` & Jetson `(d_t, c_t)` | **`PKG-92`** |

```mermaid
flowchart TB
    subgraph GCP["1. GCP shadow-spot-control (12 vCPU, 112 GiB RAM, 32 GiB /dev/shm) — VOLLLEISTUNGS-PRIMÄRKNOTEN"]
        GM["Unified Symlink: /opt/shadow/current/data/memory -> /srv/shadow/prod/data/memory"]
        GK["Fehlerfreier Kuzu L1+L2 + 29.196-Knoten CPG (move.so) + DuckPGQ + Helix + Sophia"]
        GC["100% Parität: 373.740 Corpus + 19/19 Knowledge (inkl. kuzu_store) + 24/24 Stores"]
        GMV["Movy v0.0.4 Ungedrosselt (10+ Worker, GraphQL/gRPC Hydration, alle 10 CLI-Subcommands)"]
        GSMT["4-Parallel Z3 + cvc5 QF_BV256 Racer + isoliertes /dev/shm/movy_ctrl_tmp"]
        GCTL["shadow-rust-controller (SHADOW_LIVE_DEBUG=1, B1-B6 Fix, UCB Combo Feedback)"]
        GF["Dual sui-fork 1.85.2 CP 341905794 (:9002 Unpatched | :9005 Patched Control)"]
        GM --> GK --> GCTL --> GF
        GC --> GK
        GMV --> GCTL
        GSMT --> GCTL
    end

    subgraph AZ["2. Azure 40.90.237.97 (8 vCPU, 64 GiB RAM) — REVELA + FORMAL/STATIC + TELEMETRIE"]
        AREV["Revela -b (625 .mv Module + V1->V2 Upgrade-Diffs) -> move.so CPG-Rückspeisung"]
        AFW["Skry (W1..W11) + Knowdit + Sui-Prover 1.5.3/Boogie + MoveScanner (0 CPU-Starvation)"]
        AMV["Movy Worker (SHADOW_MOVY_WORKER_NICE=10) + :9101 Prometheus + Dual-Fork"]
        AREV --> AFW --> AMV
    end

    subgraph JET["3. Jetson Orin (192.168.178.36, CUDA 13.2 sm_87)"]
        J8["8-Op cuSPARSE FP64 auf 29.196 CPG-Knoten + 529 Domain-Nodes (MRR=0,9870) + UCB-Kombi-Delta"]
    end

    subgraph OC["4. OpenClaw (:18790) — Kontingentfreie Kognition (0% Antigravity-Quota)"]
        OCR["shadow-foundry/model-router & gpt-6.2-astra (strikt außerhalb TGMS)"]
    end

    GK -->|"kuzu_cpg_projection.arrow + combination_feedback_delta.jsonl"| J8
    J8 -->|"Atomares SHA-256 Receipt (.sbf/.arrow)"| GCTL
    J8 -->|"Atomares SHA-256 Receipt (.sbf/.arrow)"| AMV
    AREV -->|"Dekompilierte .move & V1->V2 Diffs"| GK
    OCR -.->|"Specs, CAP40 & Trace-Diagnostik"| GCTL
```

---

### § 40.2 Offensiver `8-Op`-Leontief **MIT** Discounted UCB1 & Geschlossene Kombinations-Rückführung ins Domänenwissen (`B2`, `B8`)

1. **Stabile Discounted-UCB1-Arithmetik (`rust_controller/src/scheduler.rs`):**
   - Bei jedem gezogenen Arm (`pulls > 0`) wird der effektive Nenner auf $n_a = \max(\text{discounted\_pulls}, 1.0)$ begrenzt und der Explorationsterm deterministisch gekappt ($\le 5.0$). Fällt `discounted_pulls < 1e-6`, wird sauber auf `empirical_mean` zurückgefallen. Dadurch sind Score-Explosionen wie `3.56e9` bei wiederholten `record_pull=false`-Timeouts mathematisch ausgeschlossen.
2. **8-Glieder-Rückführung von UCB-Kombinationserfolgen ins Domänenwissen (`ucb_combination_feedback`):**
   - **Strikte Fail-Closed-Grenze:** Nur geerdete **Class 2 (`NewRelevantCoverage`)**, **Class 3 (`RefutedByProofOrTrace`)** und **Class 4 (`ConfirmedWitness` E2/E3)** speisen `asi_arch_memory.db::ucb_combination_feedback` und `/dev/shm/shadow_ipc/combination_feedback_delta.jsonl`. `Timeout`, `Error`, `Unproven`, `Mock` und `CALIBRATION_ONLY` schreiben strikt **`0`** positiven Kombinations-Reward.
   - **Rückfluss in Python & Jetson GPU:** `_collect_adaptive_30class_protocol_coupling` ([`sync_unified_multi_graph.py`](../../../edge_memory/sync_unified_multi_graph.py)) und [`run_jetson_29k_cpg_warp_leontief.py`](../../../scripts/ops/run_jetson_29k_cpg_warp_leontief.py) lesen `ucb_combination_feedback` (`?mode=ro`), verstärken empirisch produktive `(Producer -> Propagator -> Monetizer)`-Kombinationen (`489` Combos / `796` Triplets / `DOM-001..101`), dämpfen durch Sophia widerlegte Sackgassen (`dead_end_refuted`) und aktualisieren `(d_t, c_t)` für die nächsten `8-Op`-Priors (stets gedeckelt unter `bounded_e1_prior <= 0.20 / (1 + visits)`).

```mermaid
flowchart LR
    DOM["Domänenwissen: 30 Klassen (A1-F5) x 489 Combos x 796 Triplets x 373.740 Raum"]
    LEO["8-Op Leontief (Python + Jetson 29.196 CPG GPU) -> Primal x / Adjoint y / Sheaf / 8-Subset"]
    UCB["B2-Fix Discounted UCB1 (n_a >= 1.0, expl <= 5.0) + StrategyFamilyBandit + 4D/10D MAP-Elites"]
    FW["Alle 8 Frameworks (Movy 10 CLI, Revela, Skry, Knowdit, Prover, Z3+cvc5, PARALLAX)"]
    DBG["SHADOW_LIVE_DEBUG=1 -> /dev/shm/shadow_ipc/live_debug_trace.jsonl (<= 5 MB, 0 Secrets)"]
    GATE["Fail-Closed Gate A-D (:9002 Unpatched + :9005 D_patched != D_unpatched)"]
    CFB["ucb_combination_feedback (NUR Class 2/3/4; 0 für Timeout/Unproven/CALIBRATION_ONLY)"]

    DOM --> LEO -->|".sbf (0,09 ms) <= 0.20/(1+visits)"| UCB --> FW --> GATE --> CFB -->|"Aktualisiert (d_t, c_t) & Combo-Priors"| DOM
    FW --> DBG
    GATE --> DBG
```

---

### § 40.3 Echtes Live-Debugging (`SHADOW_LIVE_DEBUG=1`), Vollnutzung aller Movy-/Revela-Fähigkeiten & Bidirektionale Graph-Rückkopplung (`B1`, `B3–B6`)

1. **`FullForkPtbVerifier` Live-Diagnose (`PKG-90`, `B1` & `B6`):**
   - `FullForkPtbVerificationRecord` erfasst ab sofort `grpc_status`, `vm_error_detail`, `gas_computation_cost` und `events_count`, statt gRPC- oder Move-VM-Fehler still zu verschlucken.
   - `scripts/ops/stage_patched_control_package.py` baut/verifiziert lokale gepatchte Kontrollpakete mit Konstant-Allowlist-Pfaden (SonarQube `S8705`/`S8707`-sauber), erzwingt `patched_package_digest != original_package_digest` und schreibt atomar `data/patched_controls/<target>/manifest.json`.
2. **Voll-Framework-Trace & Beseitigung von `B3/B4/B5` (`PKG-91`):**
   - **`SHADOW_LIVE_DEBUG=1`:** Rotierender, sanitisierter JSONL-Trace unter `/dev/shm/shadow_ipc/live_debug_trace.jsonl` (`<= 5 MiB`, `0` Secrets/Keys) mit `arm`, `target`, `exit_code`, `duration_ms`, `stderr_tail`, `bcs_len`, `grpc_status`, `vm_error_detail`, `verdict` und `bandit_decision`.
   - **`B3`-Fix:** `Z3_cvc5_SMT` `CounterexampleFound` ohne SMT-abgeleiteten PTB wird ehrlich als `UNPROVEN (SMT_SAT_AWAITING_PTB)` klassifiziert (`0` falsches `FALSIFIED_FP`-Blacklisting).
   - **`B4`-Fix:** Isoliertes `--install-dir /dev/shm/movy_ctrl_tmp/<target>` für Controller-Movy-Aufrufe gegen Kollisionen mit Daemon-Fuzzern + expliziter `NotApplicable`-Grund für `PARALLAX_Fork_Replay`.
   - **`B5`-Fix:** `Sui_Move_Prover` Move-2024 Companion-Spec-Header (`#[mode(spec), ext(spec(prove, target = ...))]`) + `stderr_tail`-Erfassung + `SHADOW_MOVY_WORKER_NICE=10` auf 8-vCPU-Azure (während 12-vCPU-GCP ungedrosselt auf `nice 0` läuft).
3. **Bidirektionale Graph-Rückkopplung (Movy 10 Subcommands + Revela $\leftrightarrow$ Kùzu/CPG/DuckPGQ/Helix):**
   - `Movy` nutzt auf 12-vCPU-GCP seine volle CLI (`export-repo-info`, `call-graph`, `type-graph`, `static-analysis`, `trace-tx`, `fuzz`, `fuzz-one --trace`, `replay-seed --trace`) mit GraphQL-/gRPC-Hydrierung (`hydrated_master_snapshot`) und schreibt neue Kanten/Seeds zurück in den IPC-/Graph-Bus.
   - `Revela -b` dekompiliert geschlossene `.mv`-Module auf Azure, speist `tree-sitter-move` (`move.so`) $\to$ `kuzu_cpg.db` (`29.196` Knoten) und versorgt `Skry`, `Knowdit`, `Sui-Prover` und `GCP` über denselben deterministischen Graph-Vertrag.

```mermaid
flowchart TD
    SEED["Kandidat (Movy Crash / AutoCombo / Z3-cvc5 SAT / Revela V1->V2 / Sui-Prover)"]
    DBG["live_debug_trace.jsonl (arm, exit_code, stderr_tail, bcs_len, grpc_status, vm_error_detail)"]
    SMTCHK{"Z3 SAT ohne SMT-PTB?"}
    UNP["UNPROVEN: SMT_SAT_AWAITING_PTB (reward=0, KEIN FP-Blacklist!)"]
    FORK9002[":9002 Unpatched gRPC SimulateTransaction -> grpc_status + vm_error_detail + gas + events"]
    CTRL9005[":9005 Patched Control (stage_patched_control_package.py: D_patched != D_unpatched)"]
    CAL["CALIBRATION_ONLY Positiv-Kontrollbeweis (strikt getrennt, 0 Live-E2/E3, 0 UCB-Reward)"]
    REAL["Live Gate A-D: >=2 disjunkte native Zeugen + Patched ZERO_LOSS_PASS -> E2 / E3"]

    SEED --> DBG
    SEED --> SMTCHK
    SMTCHK -->|"Ja"| UNP
    SMTCHK -->|"Nein (bcs_len > 0)"| FORK9002 --> CTRL9005 --> REAL
    CTRL9005 -.->|"Isolierter Selbsttest"| CAL
```

---

### § 40.4 Fehlerfreie GCP-Graph-, Corpus- & Domänenwissen-Parität (`PKG-94`, `B7`, `0` `39-GB`-Bloat)

Azure hält historisch `39,63 GB` in `kuzu_db` (inkl. gewachsener WAL-/Page-Altlasten). Auf **GCP (`171,1 GB` frei auf `/srv/shadow`, `112 GiB` RAM, `32 GiB /dev/shm`)** wird stattdessen eine **kompakte, 100 % fehlerfreie Vollparität** ohne Bloat und ohne Datenverlust (`F-28`) hergestellt:
1. **Einheitlicher Speicher-Anker:** Eindeutige Dateien aus `/srv/shadow/Shadow1_e75bc594/data/memory` additiv nach `/srv/shadow/prod/data/memory` sichern, anschließend `/opt/shadow/current/data/memory -> /srv/shadow/prod/data/memory` atomar verlinken.
2. **Corpus & Domänenwissen `100 %` auf GCP:** `data/corpus/function_defect_eval_space_373740.jsonl.gz` (`3,66 MB`, alle `8/8` Corpus-Dateien) + `data/knowledge/kuzu_store` (`19/19` Einträge, LF-normalisiert) + `24/24` `STORE_MANIFEST.json` (SHA-256) auf GCP ausrollen.
3. **Fehlerfreier Graph-Build auf GCP:** `kuzu_db` (L1/L2 kompakt) + `kuzu_cpg.db` (`29.196` Knoten via `move.so`) + `kuzu_cpg_projection.arrow` (`~12 MB`) + `kuzu_l2_w1_w10.arrow` (`~5,3 MB`) + `shadow_pgq.duckdb`/`csr` + `helix_graph_vector.sqlite3` + boot-resilientes `shadow-shm-hydrate.service` (`0` `LockedDegraded`).

---

### § 40.5 Kontingentfreie Arbeitsteilung (`OpenClaw :18790` + Zero-Waste-Ausführung) & Voll-CI (`GitHub` + `GitLab` + `SonarQube`)

- **Kontingentschutz:** Keine historischen `>300-KB`- oder `mentions_only=False`-Swarm-Worker wecken (`0` Kills gemäß `F-28`, `0` Sammel-Mentions). Schwere Dokumentations-, Spec- und Review-Analysen laufen über **OpenClaw (`127.0.0.1:18790`, `shadow-foundry/model-router` & `gpt-6.2-astra`)** bei `0 %` Antigravity-Kontingent.
- **Dreifach-Grün-Abnahme (`PKG-95`):** Jede Änderung durchläuft lokal `cargo test --locked`, `pytest`, `shadow_overwatch_status.py --offline-ci`, `python -m json.tool` und nach Push **GitHub Actions PR `#3` (`4/4` + Clean Index Gate)**, **GitLab 6-Stage CI (`6/6`)** sowie **SonarQube PR `#3` (`SHADOWBASAR_Shadow1`, `[✓ Passed]`, `0` Bugs / `0` Vulnerabilities / `0` Taint)**.
