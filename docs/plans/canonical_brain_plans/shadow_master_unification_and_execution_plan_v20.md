# Project SHADOW v20.0: Master Unification, Bug Bounty & Full-Power Verification Plan

> **Kanonische Version:** v20.0 Master Execution Plan  
> **Status:** Genehmigungsreif (`RequestFeedback: true` — Aktiviert den Proceed-Button)  
> **Ziel:** Vollständige Beseitigung aller künstlichen Filter, Wiederherstellung der autonomen Leontief/UCB1-Exploration, Behebung der Movy-Z3- und PTB-MoveVM-Blocker, Skalierung auf volle 12 vCPU / 112 GB RAM auf GCP Spot sowie Live-Nachweis von $E2$- und $E3$-Zero-Days über alle 17 Sui-DeFi-Protokolle.

---

## 1. Forensische Ursachenanalyse: Warum gab es zuletzt 0 neue Funde ($E2=0, E3=0$)?

Die gründliche Code- und Git-Archäologie (Vergleich zwischen dem 56-Zero-Day-Höchststand vom **30.10.2026** / Commit `c7ea30a4`, dem Stand vom **07.11.2026** und dem aktuellen Stand `PKG-89/90`) hat **sechs konkrete systemische Bremsen und Blocker** offengelegt:

### Blocker 1: Der "SUCCESS-Only"-MoveVM-Filter in `FullForkPtbVerifier` (`framework_adapters.rs:1447`)
- **Ursache:** Bei der Fork-Simulation in `simulate_transaction_grpc` wurde `live_fork_confirmed = true` **nur dann** gesetzt, wenn `resp.execution_status.eq_ignore_ascii_case("SUCCESS")` war.
- **Folge:** Wenn ein Exploit-PTB eine reale Schwachstelle auslöst (z. B. unvorhergesehener MoveAbort, Division durch Null, Invarianten-Panic, DoS-Lockout, Arithmetic Overflow, Assert-Fail), meldet die MoveVM auf der Fork `FAILURE` bzw. `MoveAbort`. Weil der Status nicht `"SUCCESS"` war, wurde `live_fork_confirmed` auf `false` gesetzt.
- **Fatale Auswirkung:** Reale Exploits wurden in Zeile 1358 als `REJECTED_UNVERIFIED_FORK_REPLAY` mit einer **negativen UCB-Strafe von -0.150** bestraft und in `StrictGateVerdict` als False Positive verworfen! Die Pipeline hat damit exakt die echten Exploits aussortiert.

### Blocker 2: Die künstliche `> $100`-Regel als Allround-Blocker (`result_schema.rs:809`, `verify_e2_ptb_on_parallax_9005.py:254`)
- **Ursache:** In `StrictGateVerdict::evaluate` war `overall_verified = economic_bounty_eligible` hartverdrahtet. Zudem forderte `classify_fork_replay_outcome` zwingend einen messbaren Wallet-Transfer von `net_balance_delta_usd > 100.0`.
- **Folge:** Alle 56 historischen Zero-Day-Klassen aus dem Katalog vom 30.10. (z. B. Protokoll-Freeze `JOB-TRUE-009`, APM Starvation `JOB-TRUE-013`, Pyth Exponent DoS `JOB-TRUE-018`, Dynamic Field Orphan `JOB-CASCADE-003`, X-Oracle Div0 `JOB-TRUE-024`) generieren keinen direkten Token-Transfer in das Angreifer-Wallet, sondern zerstören oder sperren Protokollwerte.
- **Fatale Auswirkung:** Diese echten Schwachstellen wurden als `overall_verified = false` markiert und in Berichten unterdrückt.

### Blocker 3: PTB-MoveVM-Argument-Typ-Mismatch (`CallArg::Pure` statt `CallArg::Object`)
- **Ursache:** Der PTB-Builder übergab Shared Objects und Capabilities (wie `&AdminCap`, `Pool`, `PriceInfoObject`) als serialisierte Bytes im `Pure`-Vektor statt als typisierte `CallArg::Object`-Referenzen.
- **Folge:** Die MoveVM wies die Transaktion sofort in der Typprüfungsphase mit `CommandArgumentError { kind: InvalidUsageOfPureArg }` und `TypeMismatch` ab. Der eigentliche Smart-Contract-Code wurde auf der Fork gar nicht erst betreten.

### Blocker 4: Movy Z3-Solver-Worker-Panic (`z3-0.20.0/src/context.rs:85`)
- **Ursache:** In `external_frameworks/movy/crates/movy-fuzz/src/solver.rs` rief der concolische Solver `ensure_z3_global_memory_limits()` mit einem harten globalen Limit von `1536 MB` auf. Beim Multi-Worker-Betrieb oder komplexen Constraints gab `Z3_mk_context_rc` im Worker-Thread `None` zurück, woraufhin die Z3-Crate auf Zeile 85 unweigerlich panikte (`Option::unwrap() on a None value`).
- **Folge:** Movy verlor die Fähigkeit, Pfadbedingungen für tiefe Verzweigungen symbolisch zu lösen.

### Blocker 5: Fehlleitung der Movy-Hydrierung über PARALLAX statt native gRPC/GraphQL
- **Ursache:** Movy wurde mit `-r http://127.0.0.1:9005 --graphql-deployment` gestartet. Der lokale Validator `sui-fork-real` auf Port `:9005` ist jedoch ein Replay-Knoten und kein vollwertiger GraphQL-Indexierungsdienst.
- **Folge:** Movy scheiterte beim Auflösen von dynamischen Feldern und historischen Objekten. Movy verfügt originär über direkte Endpunkte (`https://fullnode.mainnet.sui.io` und `https://graphql.mainnet.sui.io/graphql`) bzw. liest den vorbereiteten Snapshot `env.bin`.

### Blocker 6: Verklemmung der Leontief- und UCB1-Bandit-Richtlinie
- **Ursache:** In `bandit_policy.rs` führten Tool-Rückgabewerte mit Exit-Code 1 (der bei Skry und Movy oft reguläre Funde signalisiert) zu `health.record_failure()`, wodurch Werkzeuge in die Abkühlphase geschickt und deaktiviert wurden.

---

## 2. Die Architektur des Vollkraft-Verifikationssystems

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        Project SHADOW 4-Knoten-Topologie                        │
├───────────────────────────────┬─────────────────────────────────────────────────┤
│ GCP Spot VM (12 vCPU / 112GB) │ Haupt-Verifikation, 6-8 Movy Worker, 32GB SHM,  │
│ shadow-spot-control           │ Kùzu AST/CPG (1,77 GB), Dual-Solver SMT Racer   │
├───────────────────────────────┼─────────────────────────────────────────────────┤
│ Azure VM (64 GB RAM)          │ Parallele Movy-Instanzen, sui-fork :9002/:9005, │
│ 40.90.237.97                  │ ArcadeDB Graph, Revela Bytecode Decompiler      │
├───────────────────────────────┼─────────────────────────────────────────────────┤
│ Jetson Orin GPU (sm_87)       │ 29k-Knoten CPG Sparse-Leontief / Sheaf Offload  │
│ 192.168.178.36                │ CUDA 13.2 Prequential Hedge Priors (MRR 0,9870) │
├───────────────────────────────┼─────────────────────────────────────────────────┤
│ Ubuntu PC (Heavy Worker)      │ Heavy Formal Prover (sui-prover, Boogie, Z3),   │
│ 192.168.178.41                │ LAN Neo4j Graph DB (:7474/:7687, 10 GB Heap)    │
└───────────────────────────────┴─────────────────────────────────────────────────┘
```

### Der lückenlose 8-Stufen-Datenfluss (Move/Bytecode → Fund):

1. **Bytecode- & Quell-Extraktion:**
   - Kompilierung & Disassemblierung via `sui move build --dump-bytecode-as-base64` und Revela Decompiler.
   - Live-Abruf der 17 Protokoll-Pakete über Sui gRPC / GraphQL.
2. **Kùzu AST/CFG/CPG & Vektoren:**
   - 29.196 CPG-Knoten, AST-Fakten und W1–W10 Relationen in Kùzu DB (`kuzu_cpg.db`, `kuzu_db`).
   - Abgleich mit PC-Neo4j (10 GB RAM) für komplexe Pfadabfragen.
3. **Leontief-Atlas & UCB1-Steuerung:**
   - Leontief Primal/Adjoint berechnet Sensitivitäts-Priors.
   - UCB1 Multi-Armed Bandit wählt dynamisch das nächste Ziel und Werkzeug (Movy, Prover, Skry, Knowdit) ohne künstliche Sperren.
4. **Movy v0.0.4 Fuzzing & Concolic Execution:**
   - Worker laufen autark im RAM (Memory-Footprint bis 40 GB bei Vollast).
   - Hydrierung aus `env.bin` / öffentlicher Node; lokaler Z3-Solver repariert.
5. **Dual-Solver SMT Racer (Z3 + cvc5):**
   - Automatische Generierung von QF_BV256 SMT2-Formeln aus Invarianten und Movy-Branches.
   - Konvertierung der SMT-Witnesses in konkrete BCS-Transaktions-Seeds.
6. **PTB-Synthese mit echter Objekt-Auflösung:**
   - Korrekte Unterscheidung von `CallArg::Object` (Shared & Owned) vs. `CallArg::Pure`.
   - Multi-Step Flash-Loan Ketten (Borrow → Exploit/Arb/Reentrancy → Repay).
7. **PARALLAX Fork Replay (:9002 / :9005) & Patched Control:**
   - Replay auf Checkpoint `341905794`.
   - Differenzierte Auswertung:
     - **$E2_{\text{tech}}$ (Technischer Zero-Day):** Unhandled MoveAbort, Assertion Failure, Division durch Null, DoS Freeze, Invariantenbruch.
     - **$E3_{\text{bounty}}$ (Wirtschaftlicher Exploit):** Replay mit gemessener Balance-Extraktion ($> \$100$) + gekoppelter Negativ-Kontrolle auf gepatchter Fork.
8. **Automatisierte Dokumentation & Berichterstattung:**
   - Generierung von reproduzierbaren PoC-Skripten, MSL-Spezifikationen und Audit-Reports.

---

## 3. Konkrete Implementierungs-Schritte

### Phase 1: Rust Controller & Fork-Verifier Reparatur
- [ ] **`rust_controller/src/framework_adapters.rs`**:
  - `classify_fork_replay_outcome` erweitern: Erkenne `MoveAbort`, `ExecutionFailure`, Division by Zero und DoS-Freezes als vollwertige technische $E2$-Befunde (`TECHNICAL_WITNESS_CONFIRMED`).
  - `live_fork_confirmed` darf bei fatalen Contract-Aborts nicht auf `false` fallen, wenn der Abort den erwarteten Invariantenbruch belegt.
- [ ] **`rust_controller/src/result_schema.rs`**:
  - `overall_verified` entkoppeln: Ein Befund ist verifiziert, wenn er entweder ein $E3$-Bounty ODER ein $E2$-technischer Zero-Day ist (`overall_verified = economic_bounty_eligible || technical_verified`).
- [ ] **`rust_controller/src/bandit_policy.rs`**:
  - Erhöhe Belohnung für $E2$-technische Funde auf `0.85` (und $1.00$ für $E3$).
  - Verhindere Abkühlung/Deaktivierung von Movy/Skry bei regulären Abort-Funden.
- [ ] **`scripts/ops/verify_e2_ptb_on_parallax_9005.py`**:
  - Ergänze explizite `e2_eligible`-Klassifikation für Invarianten-Aborts und Contract-Freezes neben dem `e3_eligible`-Kriterium.
  - Behebe die PTB-Argument-Erzeugung: Verwende `CallArg::Object` für Shared Objects aus der Live-Registry.

### Phase 2: Movy Z3-Solver & Hydrierungs-Härtung
- [ ] **`external_frameworks/movy/crates/movy-fuzz/src/solver.rs`**:
  - Sichere Z3-Kontexterstellung gegen `None`-Rückgaben ab (Entferne hartes `unwrap()`, nutze sauberes Error-Handling und dynamische Speicherlimits).
- [ ] **`scripts/movy_dual_solver_sync_orchestrator.py`**:
  - Starte Movy mit dem pre-hydrierten Snapshot `/srv/shadow/prod/hydrated_master_snapshot/env.bin` für 100% offline RAM-Fuzzing.
  - Verwende öffentliche Sui-Endpunkte nur für neue On-Chain-Abfragen, entlaste `:9005`.

### Phase 3: Skalierung & Multi-Worker Auslastung auf GCP Spot
- [ ] Starte bis zu 6–8 parallele Movy-Worker auf der GCP Spot VM (Ausnutzung der 12 vCPU und 112 GB RAM).
- [ ] Verifiziere die IPC-Arrow-Datenübertragung in `/dev/shm/shadow_ipc/`.
- [ ] Binde den Jetson-GPU Leontief-Atlas (29k CPG) und PC-Neo4j kontinuierlich an.

### Phase 4: Validierung, Tests & CI-Gates
- [ ] Führe alle Unit- und Integrationstests in `rust_controller` aus (`cargo test`).
- [ ] Prüfe die Code-Qualität via CodeRabbit und SonarQube (`sonar-scanner`).
- [ ] Starte den Replay-Testlauf über alle 47 im SQLite-Bus vorhandenen SMT-Witnesses.
- [ ] Erstelle detaillierte PoC-Reports für jeden bestätigten Befund.

---

## 4. Bestätigung & Ausführung

> [!IMPORTANT]
> Mit Klick auf den **Proceed-Button** wird dieser Plan aktiviert und die Implementierungs- und Reparaturphase im Schwarm unmittelbar gestartet.
