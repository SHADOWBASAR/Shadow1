# 06: MATHEMATICAL MODELS, MARKOV DYNAMICS & VERIFICATION MATRIX

<!-- SHADOW-DOC06-REVIEW BEGIN -->
**AktuelleIntegrationspflicht:** DiesesDokument vollständigalsQuellarchitektur einordnen, Detailabschnittegezieltladen. [Originalmodell, adaptive Übergaben, Schema-/Modellkonflikte und Abnahme](../implementation_plan.md#cognitive-loop-06), [Archivwissen/Seeds](../implementation_plan.md#knowledge-seed-acceptance). HistorischeTopologien/CLI/Gates/Leistungswerte vonaktuellerAusführungtrennen; aufgeführteZahlen/WidersprüchevorFestcodierungprüfen. DerMasterbleibtArchitekturgrundbuch, ImplementierungsplanUmsetzung, ProgressLaufstand. KeinepauschaleNeuanlagevonCratesoderPflichtausführungallerTools. Befundindex doc06_complete_cognitive_contract enthältLeseabdeckungundReferenzen.

**Originaltreue:** Der bereitgestellte Originaltext entspricht dem Archivstand. Erkenntnis, Ausführung und Vertrauen sowie Graph-/Gedächtnisvermittlung sind keine feste Vierphasen-KI-Pipeline. Flash/Argon nur gezielt nach deterministischem Abruf/Recall einschalten. Historisch gemeinsamer Belobog-/Movy-Betrieb und Fork-/IPC-Abhängigkeiten sind als Quelle zu erhalten; heutige Zero-Belobog-Entscheidung davon getrennt behandeln.
<!-- SHADOW-DOC06-REVIEW END -->


**Project SHADOW — Mathematische Gesamtspezifikation & Formale Beweisführung**  
**Quellen:** `docs/06`, `docs/10`, `docs/11`, `docs/12`, `docs/65`  
**Stand:** 15.11.2026 (Aktualisiert von 05.11.2026 gemäß Master-Plan v11.3)

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).

---

## 🧭 EINLEITUNG (ZWECK, KONTEXT & ZUSAMMENFASSUNG)

Dieses Dokument formuliert die mathematischen Kernmodelle von Project SHADOW: die absorbierende 9-Zustands-Markov-Kette ($S_0 \dots S_8$), die Raumreduktion ($4.096 \to 373.740 \to 796$), die 10 temporalen U256-Akkumulatoren, die Arithmetik-Modelle P1–P8/M1–M8 und das 8-Regel Anti-FP Gate.
Verknüpft mit der Master-Synthese in [`00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/`](./00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) und [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md).

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `view_file` (StartLine/EndLine) in das gesuchte Kapitel:
>
> - **1. Modell I: Das 9-Zustands-Modell der absorbierenden Markov-Kette ($S_0 \dots S_8$)** (Zeilen 33–52)
>   - **Die $9 \times 9$ Übergangsmatrix $T$:** (Zeilen 53–75)
>   - **Die Fundamentalmatrix $N = (I - Q)^{-1}$:** (Zeilen 76–92)
> - **2. Modell II: Kombinatorische Raumreduktion ($4.096 \to 373.740 \to 796$)** (Zeilen 93–120)
> - **3. Modell III: Die 10 Temporalen Micro-Drain Akkumulationsmetriken ($\Delta_{\text{accum}}$)** (Zeilen 121–129)
>   - **Die Kern-Akkumulationsformel:** (Zeilen 130–134)
> - **4. Modell IV: Die Move-Arithmetik Modelle P1–P8** (Zeilen 135–157)
> - **5. Modell V: Das 8-Regel Anti-False-Positive Gate ($\Phi_{\text{filter}}$)** (Zeilen 158–162)
>   - **Die 8 Regeln:** (Zeilen 163–176)
> - **6. Die 4 Adaptiven Guard-Inversions-Gesetze (Gegen die 82.336 Pre-Execution Aborts)** (Zeilen 177–187)

---

## 1. Modell I: Das 9-Zustands-Modell der absorbierenden Markov-Kette ($S_0 \dots S_8$)

Der gesamte Lebenszyklus eines Sicherheitsprüfauftrags im `shadow-rust-controller` folgt einer zeithomogenen absorbierenden Markov-Kette mit 7 transienten Zuständen $S_T = \{S_0, \dots, S_6\}$ und 2 absorbierenden Zuständen $S_A = \{S_7, S_8\}$.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        DIE 9 ZUSTÄNDE DER MARKOV-KETTE                                 │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ S0 (Transient) : IDLE_MONITORING            (Initialzustand / Event-Listener)          │
│ S1 (Transient) : TARGET_INGESTED_CPG_MAPPED (AST, CFG und DFG in Kùzu CPG indiziert)   │
│ S2 (Transient) : TRIPLET_SELECTED_SPEC_SYNTH (796 Triplets / PropertySpec generiert)   │
│ S3 (Transient) : MULTI_TOOL_EXECUTION       (Parallele Ausführung Movy v0.0.4 Sovereign Core + 8 Frameworks [Belobog decommissioned])│
│ S4 (Transient) : CANDIDATE_ANOMALY_FLAGGED  (Invarianzverletzung / Crash detektiert)   │
│ S5 (Transient) : FORK_SIMULATED             (Replay auf sui-fork-real :9002/:9005)     │
│ S6 (Transient) : INDEPENDENT_SCOPE_GATE     (Gate A, B, D & Immunefi Scope Prüfung)    │
│ S7 (Absorbierend): CLEANED_NEGATIVE_CACHE   (Widerlegt / Verworfen / Penalty)          │
│ S8 (Absorbierend): ACCEPTED_BOUNTY          (Deterministisch verifiziert / Monetarisiert)│
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### Die $9 \times 9$ Übergangsmatrix $T$:
$$T = \begin{pmatrix} Q & R \\ \mathbf{0} & I \end{pmatrix}$$

Wobei $Q$ die Übergänge zwischen den transienten Zuständen beschreibt:
$$Q = \begin{pmatrix}
0 & 1{,}00 & 0 & 0 & 0 & 0 & 0 \\
0 & 0 & 0{,}65 & 0 & 0 & 0 & 0 \\
0 & 0 & 0 & 0{,}88 & 0 & 0 & 0 \\
0 & 0 & 0 & 0 & 0{,}20 & 0 & 0 \\
0 & 0 & 0 & 0 & 0 & 0{,}91 & 0 \\
0 & 0 & 0 & 0 & 0 & 0 & 0{,}85 \\
0 & 0 & 0 & 0 & 0 & 0 & 0
\end{pmatrix}, \quad
R = \begin{pmatrix}
0 & 0 \\
0{,}35 & 0 \\
0{,}12 & 0 \\
0{,}80 & 0 \\
0{,}09 & 0 \\
0{,}15 & 0 \\
0{,}16 & 0{,}84
\end{pmatrix}$$

### Die Fundamentalmatrix $N = (I - Q)^{-1}$:
$$N = \begin{pmatrix}
1 & 1{,}000 & 0{,}650 & 0{,}572 & 0{,}114 & 0{,}104 & 0{,}088 \\
0 & 1 & 0{,}650 & 0{,}572 & 0{,}114 & 0{,}104 & 0{,}088 \\
0 & 0 & 1 & 0{,}880 & 0{,}176 & 0{,}160 & 0{,}136 \\
0 & 0 & 0 & 1 & 0{,}200 & 0{,}182 & 0{,}155 \\
0 & 0 & 0 & 0 & 1 & 0{,}910 & 0{,}774 \\
0 & 0 & 0 & 0 & 0 & 1 & 0{,}850 \\
0 & 0 & 0 & 0 & 0 & 0 & 1
\end{pmatrix}$$

- **Erwartete Verifikationsdauer:** $\mathbb{E}[T \mid S_0] = \sum_{j=0}^6 N_{0,j} = \mathbf{3{,}529\text{ Schritte}}$.
- **Absorptions-Wahrscheinlichkeiten:**
  $$B = N \cdot R \implies P(S_8 \mid S_0) = \mathbf{7{,}43\%}, \quad P(S_8 \mid S_4) = \mathbf{65{,}02\%}, \quad P(S_8 \mid S_6) = \mathbf{84{,}00\%}$$

---

## 2. Modell II: Kombinatorische Raumreduktion ($4.096 \to 373.740 \to 796$)

```
+-----------------------------------------------------------------------------------+
| 1. 4D-Basiszustandsraum: Ω_4D = 2^12 = 4.096 orthogonale Basiszustände            |
+-----------------------------------------------------------------------------------+
                                         │
                                         ▼
+-----------------------------------------------------------------------------------+
| 2. BigQuery Evaluationsvektoren: 12.458 Funktionen x 30 Defektklassen = 373.740  |
+-----------------------------------------------------------------------------------+
                                         │  (Kùzu W1–W10 CPG & PySpark Kausalfilter)
                                         ▼
+-----------------------------------------------------------------------------------+
| 3. Kombinatorische Roh-Tripel: binom(30, 3) = 4.060 Multi-Protokoll-Kandidaten    |
+-----------------------------------------------------------------------------------+
                                         │  (Deterministische Rauschunterdrückung 80,39 %)
                                         ▼
+-----------------------------------------------------------------------------------+
| 4. FOKUSSIERTE PRÜFAUFTRÄGE: 796 VALIDE MULTI-PROTOKOLL-TRIPLETS                 |
|    - Tier 1: 96 Triplets (Direkte Flashloan- & Cross-Pool Kaskaden)               |
|    - Tier 2: 300 Triplets (Lending-Reserve & Oracle-Lag Drift)                    |
|    - Tier 3: 400 Triplets (Multi-Hop Liquidations- und Dust-Kaskaden)             |
+-----------------------------------------------------------------------------------+
```

---

## 3. Modell III: Die 10 Temporalen Micro-Drain Akkumulationsmetriken ($\Delta_{\text{accum}}$)

Berechnet in nativer 256-Bit Integer- und Festkomma-Arithmetik (`ruint::aliases::U256` / $Q64.64$) über 5 Zeitfenster:
1. $\Delta t_1$: Intra-PTB ($\Delta t = 0$, atomar innerhalb eines Blocks).
2. $\Delta t_2$: Near-Ledger ($1 \le \Delta c \le 10$ Checkpoints).
3. $\Delta t_3$: Drift-Fenster (10 bis 1.000 Checkpoints / Zins-Akkumulation).
4. $\Delta t_4$: Epochen-Wechsel (Sui Epochengrenze, Stake-Reward Distribution).
5. $\Delta t_5$: Package-Upgrade ($V_1 \to V_2$ Ledger-Migration).

### Die Kern-Akkumulationsformel:
$$\Delta_{\text{accum}} = \sum_{k=1}^K \left( \Delta V_{\text{extracted}}^{(k)} - G_{\text{gas}}^{(k)} - F_{\text{legitimate}}^{(k)} \right)$$

---

## 4. Modell IV: Die Move-Arithmetik Modelle P1–P8

Die mathematischen Spezifikationen, die im Dual-Solver Racer (`cvc5 1.4.2` vs. `Z3 4.11.2`) in 256-Bit `QF_BV` gelöst werden:

- **P1 (Fixed-Point Q64.64 Bit-Shift Wrap-Around):**  
  $\text{checked\_shlw}(x, 64) \stackrel{?}{=} 0$ oder Wrap $\implies$ Cetus CLMM Kollaps auf Preis 0 (`DOM-CETUS-002`).
- **P2 (Reserve Invariant Violation & Deadlock):**  
  $\text{cash} \ge \text{redeem} \land (\text{cash} - \text{redeem} < \text{revenue}) \implies$ Scallop Protocol Deadlock (`DOM-SCALLOP-009`).
- **P3 (Share Inflation & Rounding Truncation):**  
  $\mathcal{M}_{\text{split}}: \sum f(a_i) > f(\sum a_i)$ und $\mathcal{M}_{\text{roundtrip}}: \text{Withdraw}(\text{Deposit}(a)) > a$.
- **P4 (Version Skew & Missing Version Check):**  
  $V_1 \to V_2 \land \neg \text{assert\_version}() \implies$ DeepBook v1 Bypass (`DOM-DEEPBOOK-053`).
- **P5 (Hot Potato Receipt Substitution):**  
  $\text{FlashLoanReceipt.pool\_id} = \emptyset \implies$ Cross-Pool Substitution (`DOM-HOTPOTATO-006`).
- **P6 (Toxic Dust Liquidation & Bonus Skew):**  
  $\text{collateral} < \text{dust\_threshold} \implies$ risikofreie Liquidation (`DOM-NAVI-001`).
- **P7 (Oracle Lag-Window Drift):**  
  $T_{\text{clock}} - T_{\text{feed}} = \Delta T_{\max} + \epsilon \implies$ Preis-Diskrepanz $\sigma\sqrt{\tau}$.
- **P8 (Multi-Pool Flash Swap Conservation Violation):**  
  $\sum \Delta \text{Balance}_i - \sum \text{Fee}_i > 0$ über $N \ge 3$ Pools $\implies$ **Aktuell live im SMT-Racer (PID 682814/682823) in Berechnung!**

---

## 5. Modell V: Das 8-Regel Anti-False-Positive Gate ($\Phi_{\text{filter}}$)

Ein Fund $c$ gilt nur dann als verifiziert, wenn er alle 8 Regeln konjunktiv erfüllt:
$$\Phi_{\text{filter}}(c) = \bigwedge_{j=1}^8 R_j(c) = \mathbf{TRUE}$$

### Die 8 Regeln:
1. **$R_1$ (Conservation of Mass):** Kein Token entsteht ohne entsprechende Berechtigung oder Einzahlung.
2. **$R_2$ (Flashloan Neutrality):** Alle Hot Potatoes müssen im selben PTB vernichtet werden.
3. **$R_3$ (Oracle Bound Consistency):** Preisabweichungen müssen innerhalb realer Volatilitätsschranken liegen.
4. **$R_4$ (Capability Authorization):** Funktionen mit Cap-Parametern können nicht ohne Signer aufgerufen werden.
5. **$R_5$ (Dynamic Field Type Integrity):** Dynamic Fields müssen typkonform gelesen werden.
6. **$R_6$ (Version Pinning):** Paket-Upgrades müssen autorisiert sein.
7. **$R_7$ (Deterministic Replay):** Der Trace muss auf `sui-fork-real :9002` exakt dasselbe Abort/Profit-Verhalten zeigen.
8. **$R_8$ (Move Linear Type & Linter Guard — Die Gold-Regel):**  
   Ungenutzte Rückgabewerte von `sui::balance::join` (`unused_return_value`) oder unbenutzte Fehlerkonstanten (`U64(1004)`) sind **harmlos**, da lineare Move-Typen nicht verloren gehen können. Sie werden als **`REJECTED_LINT_FP`** verworfen!
- **Zusatzregel $R_{21}$ (Anti-Mock Guard):** Ausschluss aller Mocks (`navi_prime_mock`, `shadow_canary_pkg` $\implies$ `CALIBRATION_ONLY`).

---

## 6. Die 4 Adaptiven Guard-Inversions-Gesetze (Gegen die 82.336 Pre-Execution Aborts)

1. **Modulo-Bounded Coin-Split:**  
   $$A_{\text{split}} = (\text{seed\_raw} \bmod \text{coin::value}(C)) + 1 \implies \text{Eliminiert } E\_INSUFFICIENT\_BALANCE$$
2. **Clock-Sync & Lag-Pinning:**  
   $$T_{\text{clock}} = T_{\text{feed}} + \Delta T_{\max} - 1\text{ ms} \implies \text{Eliminiert } E\_STALE\_PRICE$$
3. **Dynamische Slippage-Relaxation:**  
   $$A_{\text{min\_out}} = \left\lfloor \frac{A_{\text{in}} \cdot R_y}{R_x + A_{\text{in}}} (1 - \delta_{\text{slip}}) \right\rfloor \implies \text{Eliminiert } E\_SLIPPAGE\_EXCEEDED$$
4. **CFG Dominator-Tree Guard Inversion:**  
   Bei Stagnation invertiert Z3/cvc5 den dominierenden Guard vor dem Abort-Block ($\neg b_k \land \bigwedge_{i<k} b_i$).
