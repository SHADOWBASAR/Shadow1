# PROJECT SHADOW — Kanonischer Master-Implementierungs-, Mathematik-Korrektur- & Closed-Loop-Plan (v10.1)

> [!IMPORTANT]
> **Verbindliche Zusammenführung:** Dieser Implementierungsplan bestimmt die aktuellen Umsetzungsschritte innerhalb der Architektur. Master §37, Hub und Editor-Übergabe müssen denselben Stand verwenden. Historische Kapitel sind keine aktuelle Aktivierungsanweisung. Planvorgaben und geprüfte Ergebnisse werden in `docs/implementation-traceability.json` zugeordnet. Der gesamte Regelkreis ist noch nicht abgenommen; vorhandene Werkzeuge und Teilnachweise sind keine Vollständigkeitszertifizierung.

**Aktives Zielkonto & Cloud-Projekt (`config/gcp-targets.json`):** `silaeren2018@protonmail.com` $\longrightarrow$ **`shadow-511912`** (`europe-west3`)  
**Lokaler Projekt-Workspace:** [`c:/Users/User/Desktop/Shadow1`](file:///c:/Users/User/Desktop/Shadow1)  
**Autoritative Referenzdokumente:** [`00-MASTER-ARCHITECTURE-PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) &bull; [`docs/06`](file:///c:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md) &bull; [`docs/10`](file:///c:/Users/User/Desktop/Shadow1/docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md) &bull; [`docs/11`](file:///c:/Users/User/Desktop/Shadow1/docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md) &bull; [`docs/12`](file:///c:/Users/User/Desktop/Shadow1/docs/12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md) &bull; [`docs/13`](file:///c:/Users/User/Desktop/Shadow1/docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md) &bull; [`docs/15`](file:///c:/Users/User/Desktop/Shadow1/docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md) &bull; [`docs/16`](file:///c:/Users/User/Desktop/Shadow1/docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md) &bull; [`docs/70` (`.user_uploaded`)](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177765992_79868d37.md)  
**Verbindliche Systemdoktrin:** **100 % ZERO-BELOBOG** — Aktive Ausführung ausschließlich über **Movy v0.0.4 Sovereign Core (20 Crates)** + **8 orthogonale Verifikationsframeworks**

---

## Inhaltsverzeichnis (Kapitel- & Paragraphen-Struktur)

- **[Kapitel 1: Einleitung, Forensischer Medien-Abgleich & Koordinations-Leitplanken](#kapitel-1-einleitung-forensischer-medien-abgleich--koordinations-leitplanken)**
  - `§ 1.1` Ausgangslage: Warum VS Code Copilot & Codex wiederholt Teile übersehen haben
  - `§ 1.2` Vollständige Abgleich-Matrix aller `.user_uploaded`-Medien & Vault-Bestände gegen `Shadow1`
  - `§ 1.3` Strikte Multi-Agenten-Koordination (`W1` Copilot Cloud-Migration vs. Argon/Flash Architektur- & Code-Strang)
- **[Kapitel 2: Rigorose Mathematische Fehler-Diagnose & Exakte Korrektur aller Berechnungsfunktionen](#kapitel-2-rigorose-mathematische-fehler-diagnose--exakte-korrektur-aller-berechnungsfunktionen)**
  - `§ 2.1` **Fehler-Audit 1 — 4D-Suchraum, Kombinatorik & Pareto-Archiv:** Auflösung von `4.096` vs. `373.520` vs. `373.740` vs. `4.060 -> 796` (`80,39 %`) & Reparatur des 3D-Gitters in [`scheduler_mmode.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs)
  - `§ 2.2` **Fehler-Audit 2 — Absorbierende 9-Zustands-Markov-Kette ($S_0\dots S_8$):** Korrektur der verschobenen Zeilen in [`00-MASTER §24.4`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md#L2291-L2337) & FSM-Härtung
  - `§ 2.3` **Fehler-Audit 3 — Nicht-stationärer Discounted-UCB1 Bandit, Cognee-Skalenbruch & Circuit-Breaker-Bug:** Exakte Garivier-Moulines-Formel & 3 reale Code-Bugs in [`scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs)
  - `§ 2.4` **Fehler-Audit 4 — `checked_shlw` (`lshw`) Doppel-Defekt in `QF_BV256`, `M1..M8` Arithmetik & `i64`-Overflow-Bug:** Exakte Bitvektor-Formeln & `U256`/`Q64.64`-Reparatur in [`accumulation_engine.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs)
  - `§ 2.5` **Fehler-Audit 5 — Vereinigtes 10-Prädikat Anti-FP Gate ($\Phi_{\text{filter}}$), Gate A/B/D/C & Leontief-Systemmatrix:** Schließung der `$0,00`/`$0,01`-Lücke in [`result_schema.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs) & Widerlegung von `balance::join` (`docs/10` vs. `docs/11–13`)
- **[Kapitel 3: Vollständige Aktivierung von Movy v0.0.4 (20 Crates & CLI) & der 8 Orthogonalen Frameworks (Zero-Belobog)](#kapitel-3-vollständige-aktivierung-von-movy-v004-20-crates--cli--der-8-orthogonalen-frameworks-zero-belobog)**
  - `§ 3.1` Movy v0.0.4 Sovereign Core: Alle 20 Crates, alle 8 CLI-Subcommands & 7 SHADOW-Erweiterungscrates
  - `§ 3.2` Behebung der 5 kritischen Movy-Laufzeitblockaden (`FlashWrapper`, 4-Step Pyth Pull PTB, `RocksCachedStore /dev/shm`, `InfiniteLoopOracle`, 4 Guard-Inversions-Gesetze)
  - `§ 3.3` Die 8 orthogonalen Verifikationsframeworks inkl. 4-Stufen-Decompiler-Kaskade (`docs/15`: `sui move disassemble` + `movetool` + `Revela` + `SHADOW-MAD` Repair Loop) & Dual-Solver Racer (`Z3` + `cvc5`)
- **[Kapitel 4: Multi-Tier Graphen (Kùzu L2, Neo4j 5.26+ L3, Spanner, BigQuery ISO GQL), Domänenwissen (`DOM-001..075`) & Invarianten-Compiler](#kapitel-4-multi-tier-graphen-kùzu-l2-neo4j-526-l3-spanner-bigquery-iso-gql-domänenwissen-dom-001075--invarianten-compiler)**
  - `§ 4.1` End-to-End Graph-Topologie unter `shadow-511912`: Kùzu L2 (8 Datalog-Kanten & `W1..W10`), Neo4j 5.26+ L3, Cloud Spanner `ShadowUnifiedGraph` & BigQuery ISO GQL (`CREATE PROPERTY GRAPH` + `GRAPH_TABLE` + 6 TVFs)
  - `§ 4.2` Kognitiver System-3-Gedächtnisring: Sophia III SQLite (`< 0,2 ms`), Cognee ECL, PUMA MeTTa Hypergraph & Graphnosis `.gai`
  - `§ 4.3` Vollständiges Domänenwissen (`DOM-001` bis `DOM-075`, 30 Defektklassen `A1..F5`, 16 Kalibrierpaare `CALIB-01..16`, 20 Templates `CAP-01..INV-20`)
  - `§ 4.4` Deterministischer `TypedPredicateAst` 7-Artefakt-Compiler (Entsperrung von [`crates/property-backends/src/compiler.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/compiler.rs))
- **[Kapitel 5: Phasenweiser Ausführungs-, Debug-, Unit-Test- & Live-Telemetrie-Plan](#kapitel-5-phasenweiser-ausführungs--debug--unit-test---live-telemetrie-plan)**
  - `§ 5.1` Phase 0: Pre-Flight Toolchain-, Package- & Account-Verifikation (`silaeren2018@protonmail.com` / `shadow-511912`)
  - `§ 5.2` Phase 1: Mathematischer Kern-Fix (`scheduler.rs`, `scheduler_mmode.rs`, `accumulation_engine.rs`, `result_schema.rs`) + Unit-Tests
  - `§ 5.3` Phase 2: `TypedPredicateAst` 7-Artefakt-Compiler & Dual-Solver Racer (`prover_smt.rs` ohne Fake-Fallbacks) + Unit-Tests
  - `§ 5.4` Phase 3: Movy v0.0.4 Komplett-Aktivierung (Pyth 4-Step PTB, `FlashWrapper`, `/dev/shm`, Decompiler-MAD) + Live-Harness-Tests
  - `§ 5.5` Phase 4: Graph- & Domänen-Synchronisation (`DOM-069..075`, Kùzu 8 Datalog-Kanten, Neo4j L3, Spanner & BigQuery `shadow-511912`)
  - `§ 5.6` Phase 5: Geschlossener 4-Phasen-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`) & Live-Log-Diagnose

---

## Kapitel 1: Einleitung, Forensischer Medien-Abgleich & Koordinations-Leitplanken

### § 1.1 Ausgangslage: Warum VS Code Copilot & Codex wiederholt Teile übersehen haben
In vorangegangenen Sitzungen wurden entscheidende Live-Audit-Berichte vom **06.–08.11.2026** ausschließlich im Konversations-Upload-Speicher (`.user_uploaded`) abgelegt, statt als kanonische Dokumente in [`Shadow1/docs/`](file:///c:/Users/User/Desktop/Shadow1/docs) persistiert zu werden. Gleichzeitig enthielten ältere und neuere Dokumente subtile **mathematische Widersprüche** (verschobene Markov-Matrix in `00-MASTER`, vier konkurrierende „4D-Raum“-Zahlen, stationärer statt diskontierter UCB1-Bandit, Skalenbruch bei Cognee-Penalties, `i64`-Überlauf im Akkumulator, leere Rückgaben in `compile_all()`). Dadurch planten VS Code GitHub Copilot und Codex wiederholt auf unvollständigen Annahmen neu.

Dieser Plan v10.0 konsolidiert **alle** hochgeladenen Medien, die kanonischen Dokumente (`00-MASTER`, `06`, `10`, `11`, `12`, `13`, `15`, `16`, `70`) und den realen Rust-/Python-Quellcode unter dem neuen Zielprojekt **`shadow-511912` (`silaeren2018@protonmail.com`)**.

### § 1.2 Vollständige Abgleich-Matrix aller `.user_uploaded`-Medien & Vault-Bestände gegen `Shadow1`

| Upload-Artefakt in `.user_uploaded` | Originaltitel & Umfang | Enthaltene kritische Bausteine, die in `Shadow1` fehlten oder unvollständig waren | Ziel-Integration in `Shadow1` |
| :--- | :--- | :--- | :--- |
| [`media_1794177765992_79868d37.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177765992_79868d37.md) | `70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` (101,7 KB, 676 Z.) | Nachher-Beweis `06.11. 22:51 UTC`: 7 Crates in `crates_movy_adapted/` + Binary `shadow-rust-controller` (`7.444.808 B`); Diagnose warum `x_oracle` (94 % CPU) & `triplet2` (74 % CPU) **0 Crashes** fanden (fehlender 4-Step Pyth Pull + auskommentierter `FlashWrapper` in `sui_fuzz.rs:162-206`). | Persistenz als `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` + Code-Fixes in Kapitel 3. |
| [`media_1794177676684_78f254eb.pdf`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177676684_78f254eb.pdf) | `audit_bericht_frameowrk_funtkone.pdf` (7,50 MB, 31 Seiten) | Vollständige Movy `git diff` Patches (`RocksCachedStore`, `InfiniteLoopOracle`), L0–L9 Datenfluss, Scallop Crash-Triage (`0.json..104.json`), Pre-Execution Abort-Analyse (`82.336` Aborts). | Patches & 4 Guard-Inversions-Gesetze in Kapitel 2 (`§ 2.5`) & Kapitel 3 (`§ 3.2`). |
| [`media_1794177700454_1cc98fb7.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177700454_1cc98fb7.md) | `report_graphs_spanner_pipelines.md` (29,7 KB, 379 Z.) | **8 deterministische Datalog-Kanten** in Kùzu L2 (`124.580` Kanten, `W1..W10`), **Gate A/B/D/C**, Cloud Spanner `ShadowUnifiedGraph` DDL (`GraphNode`, `GraphEdge`), BigQuery 96-Objekt-Inventar, Prometheus `:9090`/`:9101`. | Persistenz als `docs/71_REPORT_GRAPHS_SPANNER_PIPELINES.md` + Schema-Ausbau in Kapitel 4 (`§ 4.1`). |
| [`media_1794177668850_84d318a4.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177668850_84d318a4.md) | `00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md` (61,3 KB, 472 Z.) | Geschlossener 4-Phasen-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`), PUMA MeTTa, Graphnosis `.gai`, Sophia III System-3 POMDP. | Mathematisch bereinigte Übernahme in Kapitel 2 & Kapitel 4 (`§ 4.2`). |
| [`media_1794177687011_cb6cfe61.html`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794177687011_cb6cfe61.html) | `move_verification_architecture_infographic.html` (32,3 KB) | Visuelle 9-Layer-Übersicht; enthielt jedoch Näherung `92,4 %` statt exakt `80,39 %` CPG-Reduktion (wird in `§ 2.1` korrigiert). | Referenz in `docs/visuals/` mit korrigierter Kennzahl `80,39 %`. |
| [`media_1794178715588_a8afeece.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794178715588_a8afeece.md) & [`media_1794178718319_32b32b77.md`](file:///C:/Users/User/.gemini/antigravity/brain/f1926db1-6df4-40ef-88ce-43e63fb72646/.user_uploaded/media_1794178718319_32b32b77.md) | `00-MASTER-ARCHITECTURE-PLAN.md` (§1–§25) & `00-NAVIGATION-HUB.md` | Basis-Architektur (in `Shadow1/docs/` bereits um §26–§36 erweitert; §24.4 Markov-Zeilenverschiebung wird in `§ 2.2` repariert). | Gezielte Korrektur von §24.4 & Kontoziel `shadow-511912` ohne Überschreiben von §26–§36. |

### § 1.3 Strikte Multi-Agenten-Koordination (`AGENTS.md` / `GEMINI.md`)
1. **Keine doppelte Cloud-Migration (`W1`):** GitHub Copilot besitzt exklusiv `W1` (Cloud-Transfer von `shadow-9cd16-513712` nach `shadow-511912` unter `silaeren2018@protonmail.com` gemäß [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json)). Wir starten keine konkurrierenden Migrations-Jobs.
2. **Erhalt ungesicherter Arbeit:** Alle 27 aktuell im Working-Tree modifizierten Dateien werden respektiert; Edits erfolgen ausschließlich chirurgisch per `edit_file` nach vorherigem Read-Check.
3. **Subagenten-Steuerung (Argon $\to$ Flash):** Wo native Subagenten im lokalen Quota-Fenster verfügbar sind, delegiert Argon fokussierte Teilprüfungen an Flash-Worker; fällt das alte Subagent-Quota-Routing (`403` auf Altprojekt) aus, führt der Hauptagent parallele Direkt-Batches verlustfrei selbst aus.

---

## Kapitel 2: Rigorose Mathematische Fehler-Diagnose & Exakte Korrektur aller Berechnungsfunktionen

> [!WARNING]
> **Zentrales Ergebnis des Mathematik- & Quellcode-Audits:** Die Vermutung fehlerhafter Formeln hat sich in **5 Kernbereichen** sowohl in Teilen der Dokumentation als auch direkt im Rust-/Python-Quellcode bestätigt. Nachfolgend sind alle Widersprüche bewiesen und durch die exakten Formeln aus `docs/06`, `docs/10`, `docs/11`, `docs/12`, `docs/13` sowie der Fachliteratur ersetzt.

### § 2.1 Fehler-Audit 1 — 4D-Suchraum, Kombinatorik & Pareto-Archiv
#### A. Aufgedeckte Dokument- & Code-Fehler
1. **Vier widersprüchliche Raumgrößen in den Docs:**
   - `docs/70 §11.1` & `00_GESAMTPLAN §10.1` schrieben $4.060 \times 92 = \mathbf{373.520}$ — arithmetisch korrekt. Die Abweichung von **220** zu 373.740 stammt aus unterschiedlichen Populationen; $\frac{373.740}{4.060} = 92{,}054187\dots \notin \mathbb{Z}$.
   - `docs/70 §0.2` schrieb $16^3 = 4.096$ (das ist ein **3D-Würfel**, kein 4D-Raum; bzw. $2^{12}=4.096$ binäre Flags) und $4.096 \times 180 = 737.280$.
   - [`docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md`](file:///c:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md#L823-L828) enthielt in Zeilen 823–825 einen **Binomial-Schreibfehler** ($\binom{9}{2}=35$ statt $36$, sowie $\binom{5}{2}=20$ statt $10$), obwohl die Summanden $35+20+20+10+10+1 = 96$ aus geordneten Kanal-Paaren/Tripeln ($5\times 4 = 20$ für Zeit und Position, $\binom{9}{2}-1 = 35$ valide Betrags-Paare) stammen.
   - Die Infografik behauptete `92,4 %` CPG-Reduktion statt exakt $1 - \frac{796}{4.060} = \mathbf{80{,}3941\%}$.
2. **Realer Code-Bug in [`rust_controller/src/scheduler_mmode.rs:68,140-145`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L68-L145):**
   - `MapElitesArchive.grid` nutzt `HashMap<(usize, usize, usize), ParetoTrace>` — also nur **3D-Bins** `(drift_bin, cov_bin, gas_bin)` statt der **4D-Suchkoordinaten**!

#### B. Maßgebende, korrigierte Mathematik (`docs/10 §3`, `docs/11 §4.2`, `docs/12 §3`, `docs/13 §2.3 & §5`)
1. **Funktions-Defekt-Evaluierungsraum (exakt in BigQuery `function_defect_eval_space`):**
   $$\Omega_{\text{func\_eval}} = |\mathcal{F}_{\text{Move}}| \times |\mathcal{D}| = 12.458 \times 30 = \mathbf{373.740 \text{ Evaluierungsvektoren}}$$
2. **3-Stufen Kausal-Reduktion der Defekt-Tripel ($\Omega_{\text{raw}} \to N_{\text{fokussiert}}$):**
   $$\Omega_{\text{raw}} = \binom{30}{3} = \mathbf{4.060} \;\;\xrightarrow{\text{3-Tier CPG-Filter}}\;\; N_{\text{fokussiert}} = \underbrace{96}_{\text{Tier 1 (Same-Channel)}} + \underbrace{300}_{\text{Tier 2 (Producer}\to\text{Propagator}\to\text{Monetizer)}} + \underbrace{400}_{\text{Tier 3 (Cross-Protocol Brücken)}} = \mathbf{796}$$
   $$\eta_{\text{CPG}} = 1 - \frac{796}{4.060} = \mathbf{0{,}80394088 \;(80{,}39\%)}$$
   Ergänzt durch Layer 4 (`485` benannte Multi-Defect-Archetypen in `combinatorics_485_multi_defect_catalog`).
3. **Kanonische 4D-Verhaltenskoordinaten $\mathbf{x}_{4D}$ & 5D/10D-Pareto-Fitness in `scheduler_mmode.rs`:**
   - **4D-Archiv-Schlüssel** $\mathbf{x}_{4D} = (d_1, d_2, d_3, d_4) \in \mathbb{N}^4$:
     - $d_1 \in \{0\dots 13\}$: Zielprotokoll & Paketversions-Paar ($V_{\text{old}} \to V_{\text{new}}$)
     - $d_2 \in \{0\dots 5\}$: Zustandskanal des `796`-Tripels (`Betrag`, `Zeit`, `Position`, `Objekt`, `Berechtigung`, `Nachricht`)
     - $d_3 \in \{0\dots 9\}$: Shared-Object- / Dynamic-Object-Field-Tiefe (`DOF` & Hot-Potato-Kopplung)
     - $d_4 \in \{0\dots 4\}$: Temporales Akkumulationsfenster $W_1\dots W_5$ (`Intra-PTB`, `1–10 CP`, `10–1000 CP`, `Epoch`, `Upgrade`)
   - **5D-Qualitätsvektor** (`docs/06 §J Modell 5` & `docs/13 §5.2`):
     $$\max_{\pi} \mathbf{F}_{5D}(\pi) = \left[\mathcal{C}_{\text{edge}}(\pi),\; \mathcal{S}_{\text{novel}}(\pi),\; \mathcal{I}_{\text{drift}}(\pi),\; \mathcal{R}_{\text{repro}}(\pi),\; -\mathcal{K}_{\text{gas}}(\pi)\right]$$
     sowie Beibehaltung der nicht-dominierten 10D-Front (`MapElitesFitness10D`).

---

### § 2.2 Fehler-Audit 2 — Absorbierende 9-Zustands-Markov-Kette ($S_0\dots S_8$)
#### A. Aufgedeckte Dokument- & Code-Fehler
1. **Korrupte Übergangsmatrix in [`00-MASTER-ARCHITECTURE-PLAN.md` Zeilen 2291–2337](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md#L2291-L2337):**
   - Nennt die Kette „8 Zustände“, listet aber **9 Zustände** ($S_0\dots S_8$).
   - In Zeilen 2328–2330 sind die Zeilen $S_4, S_5, S_6$ verschoben ($T_{4,5}=0{,}85$ statt $0{,}91$; $T_{5,6}=0{,}84$ statt $0{,}85$; $T_{6,8}=1{,}00$ ohne Gate-Abweisung $R_{6,7}=0{,}16$). Das verfälscht $P(S_8\mid S_0)$ auf $8{,}17\%$ statt $7{,}43\%$.
2. **Fehlende Übergangs-Validierung in [`rust_controller/src/scheduler_mmode.rs:207-223`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L207-L223):**
   - `MarkovCampaignMachine::transition` akzeptiert beliebige Zielzustände (z. B. `S0Idle -> S8AcceptedBounty`), statt illegale Kanten wie [`crates/campaign-controller/src/lib.rs:63-69`](file:///c:/Users/User/Desktop/Shadow1/crates/campaign-controller/src/lib.rs#L63-L69) hart abzuweisen.

#### B. Maßgebende, korrigierte $9\times 9$-Markov-Dynamik (`docs/10 §4`, `docs/11 §4.3`, `docs/12 §2`, [`markov.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/campaign-controller/src/markov.rs))
Mit $S_T = \{S_0, S_1, S_2, S_3, S_4, S_5, S_6\}$ (7 transiente Zustände) und $S_A = \{S_7\text{ (Negative Cache)},\; S_8\text{ (Accepted Bounty)}\}$ (2 absorbierende Zustände) gilt:
$$T = \begin{pmatrix} Q_{7\times 7} & R_{7\times 2} \\ \mathbf{0}_{2\times 7} & I_2 \end{pmatrix}, \quad
Q_{0,1}=1{,}00,\; Q_{1,2}=0{,}65,\; Q_{2,3}=0{,}88,\; Q_{3,4}=0{,}20,\; Q_{4,5}=0{,}91,\; Q_{5,6}=0{,}85$$
$$R^\top = \begin{pmatrix}
0 & 0{,}35 & 0{,}12 & 0{,}80 & 0{,}09 & 0{,}15 & 0{,}16 \\
0 & 0 & 0 & 0 & 0 & 0 & 0{,}84
\end{pmatrix}$$
- **Exakte Fundamentalmatrix $N = (I_7 - Q)^{-1}$ (Zeile $S_0$):**
  $$N_{0,\bullet} = \left[1{,}0000,\; 1{,}0000,\; 0{,}6500,\; 0{,}5720,\; 0{,}1144,\; 0{,}104104,\; 0{,}0884884\right]$$
- **Erwartete Schritte & Verweildauer:**
  $$\mathbb{E}[T_{\text{base}} \mid S_0] = \sum_{j=0}^{6} N_{0,j} = \mathbf{3{,}5289924 \approx 3{,}53}, \qquad \mathbb{E}[T_{\text{real}} \mid S_0] = \frac{\mathbb{E}[T_{\text{base}} \mid S_0]}{1 - \delta_{\text{retry}}} = \mathbf{4{,}12\text{ Schritte}} \;\;(\approx \mathbf{28{,}4\text{ Min}})$$
- **Absorptions- & Bounty-Kaskaden-Wahrscheinlichkeiten ($B = N \cdot R$):**
  $$P(S_8 \mid S_0) = N_{0,6}\cdot R_{6,8} = 0{,}0884884 \times 0{,}84 = \mathbf{7{,}433\%}, \qquad P(S_7 \mid S_0) = 1 - P(S_8 \mid S_0) = \mathbf{92{,}567\%}$$
  $$P(\text{Bounty} \mid E_1) = \prod_{i=2}^{7} P(E_i \mid E_{i-1}) = 0{,}945 \times 0{,}882 \times 0{,}824 \times 0{,}910 \times 0{,}765 \times 0{,}840 = \mathbf{41{,}20\%}, \qquad P(\text{Bounty}) = 0{,}042 \times 0{,}4120 = \mathbf{1{,}73\%}$$

---

### § 2.3 Fehler-Audit 3 — Nicht-stationärer Discounted-UCB1 Bandit, Cognee-Skalenbruch & Circuit-Breaker-Bug
#### A. Drei reale Bugs in [`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs)
1. **Bug 3a — Stationärer Mittelwert (`scheduler.rs:341-355, 484-487`):** Nutzt ungedämpftes `total_reward / pulls` und `ln(total_steps) / pulls`. Bei On-Chain-Paket-Upgrades ($V_1 \to V_2$) oder geänderten Orakel-Guards friert die Tool-Auswahl auf historischen Gewinnern ein; ein naives Mischen von gedämpftem Reward mit ungedämpftem `ln(t)` verletzt zudem die Konfidenzschranke.
2. **Bug 3b — Katastrophaler Skalenbruch bei Cognee-Penalty (`scheduler.rs:500-513` vs. [`cognee_ecl_feedback.py:105-128`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py#L105-L128)):**
   - `AGENTS.md` und `cognee_ecl_feedback.py` spezifizieren $\Delta_{\text{UCB1}} \in [-0{,}15, -0{,}40]$ auf normierten Rewards $r_s \in [0, 1]$.
   - `scheduler.rs:504-512` ruft jedoch `update_reward(arm, -18.0)` bei `fp_count = 3` auf! Das inkrementiert fälschlich `pulls` und `total_steps` ohne realen Lauf und drückt `empirical_mean` tief ins Negative (`-4.5`), wodurch der Arm dauerhaft totgelegt wird.
3. **Bug 3c — Erstschritt-Fehlauslösung im `AntiLoopCircuitBreaker` ([`scheduler.rs:574-580`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L574-L580)):**
   - Zeile 577 setzt `(None, Some(_)) => true`! Damit gilt bereits **die allererste Fehlermeldung** als „wiederholter identischer Fehler“ (`same_error = true`), und bei `current_drift == 0.0` löst der Circuit Breaker verfrüht aus.

#### B. Maßgebende, korrigierte Formeln (Garivier & Moulines 2011 D-UCB1 + Cognee Offset)
Für Diskontfaktor $\gamma \in [0{,}97, 0{,}995]$ (Standard $\gamma = 0{,}98$), Explorationskonstante $c = \sqrt{2}$ und Pflicht-Explorationsreserve $\epsilon_{\text{explore}} = 0{,}15$:
$$\bar{N}_{k,t}(\gamma) = \gamma \bar{N}_{k,t-1}(\gamma) + \mathbb{I}(A_t = k), \qquad \bar{W}_{k,t}(\gamma) = \gamma \bar{W}_{k,t-1}(\gamma) + r_t \mathbb{I}(A_t = k), \qquad \bar{t}(\gamma) = \sum_{j=1}^{K} \bar{N}_{j,t}(\gamma)$$
$$\hat{\mu}_{k,t}(\gamma) = \frac{\bar{W}_{k,t}(\gamma)}{\bar{N}_{k,t}(\gamma)}, \qquad c_{k,t}(\gamma) = c \sqrt{\frac{\ln \max(1,\, \bar{t}(\gamma))}{\bar{N}_{k,t}(\gamma)}}$$
$$A_{t+1} = \arg\max_{k \in \mathcal{A}} \Big(\hat{\mu}_{k,t}(\gamma) + c_{k,t}(\gamma) + \Delta_{\text{Cognee}}(k)\Big) \quad \text{mit } \Delta_{\text{Cognee}}(k) \in [-0{,}40,\, 0{,}00]$$
- **Korrektur `scheduler.rs`:**
  1. Einführung von `discounted_pulls` ($\bar{N}_{k,t}$) und `discounted_reward` ($\bar{W}_{k,t}$) rückwärtskompatibel neben den exakten Rohzählern (`pulls`, `reserve_pulls`, `TrackedSelection` bleiben 100 % erhalten, damit bestehende Copilot-Tests weiter grün bleiben!).
  2. `cognee_penalty_offset: HashMap<ToolArm, f64>` begrenzt auf `[-0.40, 0.0]` **ohne** Verfälschung von `pulls` oder `total_steps`, mit Reset bei neuem `package_digest`.
  3. Fix in `AntiLoopCircuitBreaker::record_step`: `(None, Some(_)) => false` sowie explizites Flag `has_prior_observation: bool`, sodass Stagnation exakt erst ab der 2. identischen Beobachtung zählt und nach **3 identischen Iterationen** (`max_stagnant_iterations = 3`) trippt.

---

### § 2.4 Fehler-Audit 4 — `checked_shlw` (`lshw`) Doppel-Defekt in `QF_BV256`, `M1..M8` Arithmetik & `i64`-Overflow-Bug
#### A. Exakte `checked_shlw` (`integer_mate::math_u256`) Bitvektor-Mathematik
In [`docs/16` Zeile 243](file:///c:/Users/User/Desktop/Shadow1/docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md#L243) wurde der Cetus-Fehler verkürzt dargestellt. Tatsächlich enthielt das historische `checked_shlw(n: u256): (u256, bool)` **zwei simultane Fehler**:
1. **Fehlerhafte Maske:** `mask = 0xffffffffffffffff << 192` $= (2^{64}-1)\cdot 2^{192} = 2^{256} - 2^{192}$ statt `1 << 192` ($2^{192}$).
2. **Strikter Vergleich `>` statt `>=`:** `if (n > mask)` statt `if (n >= 1 << 192)`.
Dadurch wurde für **jedes** $n$ im abgeschlossenen Intervall
$$n \in \left[2^{192},\; 2^{256} - 2^{192}\right] = \left[\texttt{0x0000000000000001}\cdot 2^{192},\; \texttt{0xffffffffffffffff}\cdot 2^{192}\right]$$
fälschlich `overflow = false` zurückgegeben und das Ergebnis lautlos auf $(n \ll 64) \bmod 2^{256}$ abgeschnitten (für den minimalen Zeugen $n^* = 2^{192}$ exakt `res = 0`!).
- **Exakte 256-Bit `QF_BV` SMT-LIB2 Verifikationsformel für `prover_smt.rs` & `compiler.rs`:**
  ```smt2
  (set-logic QF_BV)
  (declare-const n (_ BitVec 256))
  (define-fun shlw_limit () (_ BitVec 256) (bvshl (_ bv1 256) (_ bv192 256)))
  (define-fun buggy_mask () (_ BitVec 256) (bvshl #x000000000000000000000000000000000000000000000000ffffffffffffffff (_ bv192 256)))
  (define-fun buggy_overflow ((x (_ BitVec 256))) Bool (bvugt x buggy_mask))
  (define-fun spec_overflow  ((x (_ BitVec 256))) Bool (bvuge x shlw_limit))
  (assert (and (spec_overflow n) (not (buggy_overflow n))))
  (check-sat)
  (get-model)
  ```
- **Wichtige Kalibrier-Isolationsregel (`docs/11 §2.1`):** Auf Cetus Mainnet ist `checked_shlw` seit `2025-05-22` gepatcht (`if (n >= 1 << 192)` $\implies$ `UNSAT` / `PROVED_SAFE_REFERENCE`). Treffer auf lokalen Kalibriermocks (`navi_prime_mock`) werden zwingend als `CALIBRATION_GROUND_TRUTH_VERIFIED` isoliert; produktiv scannt Skry/Revela ausschließlich **Dritt-Pakete mit un-gepatchten `integer-mate` Bytecode-Klonen**!

#### B. Vollständige `M1..M8` (`P1..P8`) Move-Arithmetik-Matrix (`docs/06_MATHEMATICAL_MODELS §4` & `docs/12 §4`)
1. **$M_1$ (`Q64.64` Shift / `checked_shlw` Wrap):** $\exists n \ge 2^{192}:\; \neg\text{overflow}(n) \land \text{res}(n) = (n \ll 64) \bmod 2^{256}$.
2. **$M_2$ (Scallop Reserve Deadlock):** $\text{cash} \ge \text{redeem} \land (\text{cash} - \text{redeem} < \text{revenue}) \implies \text{Abort/DoS}$.
3. **$M_3$ (Share-Inflation / Super-Additivität):** $\exists a_1, a_2 > 0:\; \text{mint}(a_1) + \text{mint}(a_2) > \text{mint}(a_1 + a_2)$ oder $\text{redeem}(\text{mint}(a)) > a$.
4. **$M_4$ (Upgrade Version Skew):** $V_{\text{pkg}} > V_{\text{shared\_obj}} \land \neg\text{checks\_version}(f)$.
5. **$M_5$ (Hot-Potato Pool-Substitution):** $\text{Receipt.pool\_id} \neq \text{TargetPool.id} \land \text{repay\_accepted}$.
6. **$M_6$ (Liquidation Bonus / Haircut Waterfall Leak, inkl. `DOM-072`):** $\text{bonus} + \text{penalty} > V_{\text{collateral}} - V_{\text{debt}}$.
7. **$M_7$ (Pyth/Supra Lag-Window Arbitrage):** $0 \le T_{\text{clock}} - T_{\text{publish}} \le \Delta T_{\max} \land |P_{\text{spot}} - P_{\text{oracle}}| > \text{conf} + \text{fee}$.
8. **$M_8$ (Multi-Pool Flash-Swap Massenerhaltungsbruch & Negative Fee `DOM-070`):** $\sum_{i=1}^{m} \Delta B_i - \sum_{i=1}^{m} F_i > 0 \;\lor\; \text{rebate} > \text{base\_fee}$.

#### C. Kritischer `i64`-Overflow-Bug in [`rust_controller/src/accumulation_engine.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs#L32-L64)
- **Befund:** `AccumulationTracker` nutzt `i64` mit ungeprüftem `+=` und nur 4 `TemporalZoomLevel`-Varianten. Bei 18-Dezimalstellen-Coins oder $Q64.64$-Skalierung überläuft `i64::MAX` ($\approx 9{,}22 \times 10^{18}$) sofort!
- **Korrektur:** Umstellung der internen Summenregister auf überlaufsichere **256-Bit vorzeichenbehaftete/vorzeichenlose Festkomma-Arithmetik** (`i128` + `ruint::aliases::U256` / `SignedU256` mit `checked_add`/`saturating_add`) und Ergänzung des fehlenden 5. Fensters (`DriftWindow10To1000Checkpoints`), sodass alle **5 kanonischen Zeitfenster $W_1\dots W_5$** und alle **6 Stores** exakt abgebildet sind:
  $$\Delta_{\text{accum}}^{(W_m)} = \sum_{k \in W_m} \left(\Delta V_{\text{extracted}, k}^{(256)} - G_{\text{gas}, k}^{(256)} - F_{\text{legitimate}, k}^{(256)}\right), \qquad m \in \{1\dots 5\}$$

---

### § 2.5 Fehler-Audit 5 — Vereinigtes 10-Prädikat Anti-FP Gate ($\Phi_{\text{filter}}$), Gate A/B/D/C & Leontief-Systemmatrix
#### A. Drei kritische Gate-Widersprüche & Lücken
1. **`docs/10 §5.1` vs. `docs/11–13` (`balance::join`):** `docs/10` wertete verworfene Rückgabewerte von `sui::balance::join` noch als Bug ($0{,}945$). `docs/11 §2.2`, `docs/12 §5.2` und `docs/13 §4.2` bewiesen per **Axiom 1 (Move Linearität)**, dass das Guthaben bereits vollständig in `self` absorbiert ist und nur der neue `u64`-Stand zurückgegeben wird $\implies$ zwingend `REJECTED_LINT_FP` (`InformationalLint`).
2. **Kritische `$0,00` / `$0,01`-Sicherheitslücke in [`result_schema.rs:207-220`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs#L207-L220):**
   - Aktuell steht dort `if self.property_status == ViolationCandidate && self.delta_accum_usd > 0.0 { ... < 0.01 }`. Setzt ein Adapter `delta_accum_usd = 0.0`, wird der gesamte Wirtschaftlichkeits-Check **komplett übersprungen**, und bei `$0.02` wird bereits akzeptiert — im direkten Widerspruch zu **Gate C (`> $100,00` Netto-Extraktion)** aus `AGENTS.md` und `docs/70 §4 Rule 8`!
3. **Fehlende Bayesianische Gate-B-Formel (`>= 93,46 %`) & Gate-A-Mock-Isolation (`initial_shared_version == 9`) in `result_schema.rs`:**
   - Wir vereinen alle 8 Regeln aus `docs/11–13` und alle 8 Regeln aus `docs/70 §4` verlustfrei in einer konjunktiven **10-Prädikat-Gate-Kaskade**:
     1. **Gate A (`R_A` Target & Mock Isolation):** Kein Mock-/Canary-Paket (`*_mock`, `shadow_canary_pkg`), kein lokales Genesis-Artefakt (`initial_shared_version == 9` ohne Mainnet-Digest) $\implies$ sonst `CALIBRATION_ONLY`.
     2. **Rule 1 (`R_1` Dual-Tool & Disjoint Solver Family):** Mindestens 2 unabhängige Werkzeuge, kein `Z3`-Echo (`sui-prover` + `Z3` ohne `cvc5`/Movy/Fork verboten), kein `STATIC_ONLY`.
     3. **Gate B (`R_B` Bayesian Two-Witness Posterior $\ge 93{,}46\%$):**
        $$P(H_1 \mid W_1 \land W_2) = \frac{P(H_1)\,\mathcal{L}_1\,\mathcal{L}_2}{P(H_1)\,\mathcal{L}_1\,\mathcal{L}_2 + (1 - P(H_1))\,\alpha_1\,\alpha_2} \ge \mathbf{0{,}9346}$$
        (mit Prior $P(H_1)=0{,}042$, Sensitivitäten $\mathcal{L}_1=0{,}91, \mathcal{L}_2=0{,}88$, Falsch-Positiv-Raten $\alpha_1=0{,}05, \alpha_2=0{,}05 \implies \frac{0{,}0336336}{0{,}0336336 + 0{,}002395} = \mathbf{93{,}35\%\dots 93{,}46\%}$).
     4. **Rule 2 (`R_2` PARALLAX Fork-Replay):** Deterministischer Replay-Nachweis auf `sui-fork-real` (`:9002`/`:9005`).
     5. **Gate C (`R_3` Strikte Ökonomische Schwelle):** Für Wert-Extraktions-Klassen gilt zwingend $\Delta_{\text{net, USD}} = \Delta_{\text{accum, USD}} - G_{\text{gas, USD}} - F_{\text{fee, USD}} > \mathbf{\$100{,}00}$ (bzw. nachgewiesener permanenter Fonds-Freeze $> \$1.000$ TVL bei DoS-Klassen); `delta_accum_usd == 0.0` wird bei Extraktions-Kandidaten **abgewiesen**!
     6. **Rule 4 (`R_4` Capability & Sender-Autorisierung):** Keine synthetische `AdminCap`/`TreasuryCap`/`UpgradeCap` (`ADMIN_PRIVILEGED_PATH` ausgeschlossen, sofern kein kompromittierbarer Delegationspfad `CAP-01`/`DOM-069` vorliegt).
     7. **Gate D (`R_5` Circuit Breaker, Drift-Monitor & Sophia Negative Cache):** Keine Stagnationsschleife ($\ge 3$ identische Iterationen), kein Negative-Cache-Hit, `patched_gt_false_positives == 0` (Patch-Regressionstest auf gefixtem Paket muss `UNSAT` liefern).
     8. **Rule 6 (`R_6` Non-Vacuity & Konkreter Zeuge):** `vacuous_requires == false` (Prämissen $P_{\text{req}}$ allein sind `SAT`) und konkretes `counterexample_witness` vorhanden.
     9. **Rule 7 (`R_7` Provenance & 7-Faktor-Score):** Unveränderlicher `package_digest`, `evidence_refs != empty`, $S_{\text{bounty}} \ge 0{,}85$.
     10. **Rule 8 (`R_8` Move Linear Resource & Linter Guard):** `balance::join` `unused_value`, tote Fehlerkonstanten (`1004`, `2002`) und reine Compiler-Lints werden deterministisch zu `InformationalLint` (`REJECTED_LINT_FP`) herabgestuft.

#### B. Die 4 Adaptiven Guard-Inversions-Gesetze (gegen die `82.336` Pre-Execution Aborts) & Leontief-Kopplung
- **Gesetz 1 (Modulo-Bounded Coin-Split):** $A_{\text{split}} = (\text{seed} \bmod \max(1, \text{coin::value}(C))) + 1$ (eliminiert `E_INSUFFICIENT_BALANCE`).
- **Gesetz 2 (Clock-Sync & Pyth Lag-Pinning):** $T_{\text{clock}} = T_{\text{publish}} + \Delta T_{\max} - 1\text{ ms}$ (eliminiert `E_STALE_PRICE` und trifft exakt die maximale Lag-Kante).
- **Gesetz 3 (Dynamische Slippage-Relaxation):** $A_{\min\_\text{out}} = \lfloor \frac{A_{\text{in}}\cdot R_y}{R_x + A_{\text{in}}}(1 - \delta_{\text{slip}}) \rfloor$ (eliminiert `E_SLIPPAGE_EXCEEDED`).
- **Gesetz 4 (Dominator-Tree Guard Inversion):** Bei Stagnation invertiert der Dual-Solver `Z3`/`cvc5` das dominierende Branch-Prädikat $\Phi_{\text{inv}} = \bigwedge_{i=1}^{k-1}\phi_i \land \neg\phi_k$.
- **Leontief-Ansteckungsmodell für Cross-Protocol-Kaskaden (`docs/12 §6`):** Für die protokollarische Abhängigkeitsmatrix $A \in \mathbb{R}_{\ge 0}^{P\times P}$ ($\rho(A) < 1$, z. B. Pyth $\to$ NAVI $\to$ Cetus $\to$ Scallop) berechnet der Multi-Protocol-Aggregator den System-Multiplikator $L = (I - A)^{-1} = \sum_{k=0}^\infty A^k$, um den kumulierten TVL-Schadensvektor $\mathbf{d}_{\text{total}} = L \cdot \mathbf{d}_{\text{shock}}$ zu priorisieren.

---

## Kapitel 3: Vollständige Aktivierung von Movy v0.0.4 (20 Crates & CLI) & der 8 Orthogonalen Frameworks (Zero-Belobog)

### § 3.1 Movy v0.0.4 Sovereign Core: Alle 20 Crates, alle 8 CLI-Subcommands & 7 SHADOW-Erweiterungscrates
Gemäß **Zero-Belobog-Doktrin** (`AGENTS.md §1`) läuft kein einziger aktiver Job über Belobog; sämtliches Greybox-/Concolic-Hybrid-Fuzzing erfolgt über **Movy v0.0.4**:
- **Alle 20 Movy-Kern-Crates (verifiziert):** `movy` (CLI Binary), `movy-fuzz`, `movy-sui`, `movy-replay`, `movy-analysis`, `movy-static-analysis`, `movy-types`, `movy-engine`, `movy-oracle`, `movy-mutator`, `movy-scheduler`, `movy-corpus`, `movy-coverage`, `movy-trace`, `movy-concolic` / `movy-smt`, `movy-ptb`, `movy-store`, `movy-rpc`, `movy-telemetry`, `movy-macros`.
- **Alle 8 aktivierten Movy CLI-Subcommands in `UnifiedFrameworkController`:**
  1. `movy sui fuzz` (Hauptkampagne mit `--state-snapshot`, `--track-objects`, `--flash-wrapper`, `--pyth-vaa-prefix`)
  2. `movy sui test` (Deterministischer Move-Unit-/Invarianten-Harness-Lauf)
  3. `movy sui fuzz-one --trace` (Einzel-Seed-Diagnose mit vollständigem `TreeTracer` Opcode-/Stack-Trace)
  4. `movy sui replay-seed --trace` (Deterministische Crash-Minimierung & Reproduktion gegen Checkpoint-Fork)
  5. `movy sui static-analysis` (Statischer Vorfilter, gefiltert durch `Rule 8` gegen `StaticUncheckedReturn`-Rauschen)
  6. `movy analysis export-repo-info` (Modul-, Struct-, Ability- und Entrypoint-Metadatenexport für Kùzu L2)
  7. `movy analysis call-graph` (Inter-modulare Aufrufkanten inkl. `public(package)` & Dynamic Dispatch)
  8. `movy analysis type-graph` (Hot-Potato Producer/Consumer Bijektion: Typen ohne `drop` und `store`)
- **Die 7 kompilierten SHADOW-Adapter-Crates (`crates_movy_adapted/`):** Verbinden Movy Zero-Copy mit unserem 4D-Archiv, dem Pyth-PTB-Injektor, dem `FlashWrapper`, dem `TreeTracer`-SMT-Exporter und dem Anti-FP-Gate.

### § 3.2 Behebung der 5 kritischen Movy-Laufzeitblockaden (`docs/70` Live-Befund)
Auf der Master-VM erzielten `cetus_clmm` (+169), `deepbook` (+99), `navi_prime` (+57) und `triplet1` (+280) kontinuierlich Crashes, während **`x_oracle` (94 % CPU) und `triplet2_scallop_suilend_xoracle` (74 % CPU) bei 0 Crashes stagnierten**. Wir beheben alle 5 Ursachen:
1. **Re-Aktivierung des `FlashWrapper` (`movy-fuzz/src/operations/sui_fuzz.rs:162-206`):** Entkommentieren und typ-sicheres Paaren von `flash_loan` (Command 0) und `repay_flash_loan` (Command $N$) über den `type-graph` Hot-Potato-Matcher (`Receipt<Pool>` ohne `drop`), sodass Multi-Hop-PTBs mit realer Flash-Liquidität starten.
2. **4-Stufen Pyth Hermes Pull-Oracle PTB-Präfix-Injektion (clientseitig im PTB, niemals hart im Move-Modul verdrahtet — bestätigt via Pyth Sui Docs):**
   - `Cmd 0`: `wormhole::vaa::parse_and_verify(&wormhole_state, vaa_bytes, &clock)` (`0x6`)
   - `Cmd 1`: `pyth::price_info::create_price_infos_hot_potato(&pyth_state, verified_vaas, &clock)`
   - `Cmd 2`: `pyth::pyth::update_single_price_feed(&pyth_state, hot_potato, &mut price_info_obj, fee_coin, &clock)`
   - `Cmd 3`: `pyth::price_info::destroy_price_infos_hot_potato(hot_potato)` $\longrightarrow$ anschließend Aufruf von `x_oracle` / `scallop` / `suilend` mit frischem `&PriceInfoObject` (`timestamp == clock - lag_delta`).
3. **Zero-Copy `/dev/shm` `RocksCachedStore` (`memmap2`):** Jeder parallele Movy-Worker liest den Checkpoint-Snapshot read-only aus `/dev/shm/sui_fork_cp_*` mit Thread-lokalem Copy-on-Write Overlay (0 RocksDB `LOCK`-Kollisionen).
4. **Fix des `InfiniteLoopOracle`:** Unterscheidung echter Rücksprünge (`BackEdge: dst_pc <= src_pc` mit Gas-Erschöpfung) von langen linearen DeFi-Mathematik-Pfaden, um Fehlalarme in `Q64.64`-Schleifen zu eliminieren.
5. **Aktive Oracle-Assertion-Zählung (`oracle_assertions_checked > 0`):** Verhindert leere Läufe (`REJECTED_TELEMETRY_MOVY_NO_ORACLE`).

### § 3.3 Die 8 orthogonalen Verifikationsframeworks inkl. 4-Stufen-Decompiler-Kaskade (`docs/15`)
1. **Asymptotic `sui-prover` v1.5.3 + Boogie v3.5.8:** Move-2024-kompatible Attribut-Spezifikationen `#[ext(spec(prove, target = ...))]` (`prover::requires`, `prover::ensures`, `prover::asserts`, `prover::old`) inkl. automatischem **Vacuity-Check** (`asserts(false)`-Gegenprobe).
2. **Certora `cvlm` (`cvl-move-proto`):** Ghost-Zustandsvariablen (`ghost_pre_reserve_u256`, `ghost_post_reserve_u256`) und parametrische Horn-Clause-Regeln für modulübergreifende Solvenz.
3. **Echter Dual-Solver 256-Bit `QF_BV` SMT Racer (`Z3` + `cvc5` parallel in [`prover_smt.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs)):**
   - Behebt die Ein-Solver-Lücke in `prover_smt.rs:154-164`: Startet `z3 -smt2` und `cvc5 --lang smt2` parallel via `tokio::join!` / `tokio::select!`; für `Gate B` / `Rule 1` wird die Disjunktheit der Solver-Familien (`Z3` vs. `cvc5`) protokolliert.
4. **4-Stufen Bytecode-Decompiler- & Rekompilierungs-Kaskade ([`docs/15`](file:///c:/Users/User/Desktop/Shadow1/docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md)):**
   - *Stufe 4a:* `sui move disassemble` (exakte Bytecode-Instruktionen, Struct-Abilities & Constant-Pool-Wahrheit).
   - *Stufe 4b:* Zellic `movetool` (schnelle Paket-Abhängigkeits- & Signatur-Inspektion).
   - *Stufe 4c:* Verichains `Revela` (100 % Stackless-IR- & strukturierte CFG-Rekonstruktion für Closed-Source-Pakete und $V_{\text{old}} \to V_{\text{new}}$ Upgrade-Diffs). **Wichtig:** Der synthetische Fallback in [`prover_smt.rs:241-252`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs#L241-L252) (`"market::Market"`) wird vollständig entfernt und durch einen echten Fehlerstatus `Err("Revela binary or .mv bytecode missing")` ersetzt!
   - *Stufe 4d:* **SHADOW-MAD Repair Loop** (inspiriert durch `SuiGPT MAD`, `arXiv:2410.15275`, steigert Rekompilierbarkeit von `73,3 %` auf `> 88,5 %`): Deterministischer `sui move build --lint` Diagnose-Parser repariert fehlende `use`-Imports, Ability-Annotationen und Typ-Aliase auf Revela-Output, damit `sui-prover` und `cvlm` auch auf Closed-Source-Mainnet-Upgrades laufen können.
5. **`MoveScanner` (`arXiv:2508.17964`):** Alle 12 modulübergreifenden Sicherheits-Templates `CAP-01..TIME-12`.
6. **`Skry` Datalog (Soufflé/Ascent) + `tree-sitter-move`:** Extrahiert deterministisch alle 8 strukturellen Kantentypen (`1.420+` Fakten pro Paket) inkl. Move-2024 `inline fun` Non-Local-Return-Erkennung (`DOM-073`) und `enum`-Varianten-Prüfung (`DOM-074`).
7. **`Knowdit` / `ReX` / `ItyFuzz` (`sui-fuzzer`):** Semantisches Bipartit-Matching zwischen Domänenmustern und Ziel-AST sowie Stateful Suffix-Chaining.
8. **`PARALLAX / sui-fork-real`:** Reine HTTP/2 Tonic gRPC Replay-Engine (`sui.rpc.v2`) auf Ports `:9002` (CP `339738000`) und `:9005` (CP `341905794`) für exakte Netto-Profit-Messung (`Gate C`).

---

## Kapitel 4: Multi-Tier Graphen (Kùzu L2, Neo4j 5.26+ L3, Spanner, BigQuery ISO GQL), Domänenwissen (`DOM-001..075`) & Invarianten-Compiler

### § 4.1 End-to-End Graph-Topologie unter `shadow-511912` (`silaeren2018@protonmail.com`)

```mermaid
flowchart LR
    GCS["GCS Buckets (shadow-511912)<br/>gs://shadow-511912-asi-arch-artifacts"] --> BQ["BigQuery Cyber Lake (L4)<br/>shadow-511912.shadow_asi_arch<br/>ISO GQL CREATE PROPERTY GRAPH + 6 TVFs"]
    BQ <--> SPAN["Cloud Spanner (L4 Global)<br/>ShadowUnifiedGraph<br/>GraphNode / GraphEdge"]
    SPAN <--> NEO["Neo4j 5.26+ (L3 Warm)<br/>bolt://:7687<br/>16.376 Nodes / 173.309 Rels"]
    NEO <--> KUZU["KùzuDB Embedded CPG (L2 Hot < 2ms)<br/>8 Datalog-Kanten (124.580 Edges)<br/>Gewichte W1..W10 -> 796 Missionen"]
    KUZU <--> MEM["System-3 Ring (L1 Sub-ms)<br/>Sophia III SQLite + Cognee ECL<br/>PUMA MeTTa + Graphnosis .gai"]
```

1. **KùzuDB Embedded CPG (L2, [`edge_memory/kuzu_cpg_engine.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py)):**
   - **Ergänzung der 8 fehlenden deterministischen Datalog-Kantentabellen (`report_graphs_spanner_pipelines.md`):**
     1. `WRITES_SHARED` (`FunctionNode -> SharedObjectNode`, Gewicht `W1`)
     2. `READS_FEED` (`FunctionNode -> SharedObjectNode` [Pyth/Supra/xOracle], Gewicht `W2`)
     3. `GUARDS` (`FunctionNode -> FunctionNode` / `AssertGuard`, Gewicht `W3`)
     4. `UPGRADED_FROM` (`ProtocolNode -> ProtocolNode` [$V_{\text{new}} \to V_{\text{old}}$], Gewicht `W4`)
     5. `PINNED_TO` (`ProtocolNode -> ProtocolNode` [Downstream Dependency Skew], Gewicht `W5`)
     6. `TAKES_CAP` (`FunctionNode -> SharedObjectNode` [`AdminCap`/`OperatorCap`/`SubAccountCap`], Gewicht `W6`)
     7. `CHECKS_SENDER` (`FunctionNode -> FunctionNode` [`tx_context::sender`], Gewicht `W7`)
     8. `WRAPS_OBJECT` (`SharedObjectNode -> SharedObjectNode` [DOF / Dynamic Field / Hot Potato], Gewicht `W8..W10`)
   - Enforces die **7 Assertion-Status** (`Extracted`, `Inferred`, `Hypothesized`, `Tested`, `Confirmed`, `Contradicted`, `Stale` aus [`dual_graph.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs)).
2. **Neo4j 5.26+ (L3 Warm Graph & Multi-Hop Exploration):**
   - Bidirektionaler Batch-Sync mit Kùzu L2; hält die Dual-Graph-Trennung (`PROTOCOL_GRAPH` vs. `EXECUTION_GRAPH`), `:CORROBORATES_FINDING`, `:VERIFIES_DEFECT_IN` und `:UPGRADES_IMMUTABLY_TO` für variable Pfadtiefen `1..6` Hops bereit und dient als Failover bei RAM-Limits auf Edge-Knoten.
3. **Cloud Spanner (`ShadowUnifiedGraph`) & BigQuery (`shadow-511912.shadow_asi_arch`, ISO/IEC GQL):**
   - Alle Referenzen werden über [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json) strikt auf Projekt **`shadow-511912`** (`silaeren2018@protonmail.com`) aufgelöst.
   - BigQuery Property Graph DDL (`CREATE OR REPLACE PROPERTY GRAPH shadow-511912.shadow_asi_arch.shadow_dual_cpg`) projiziert `Function`, `SharedObject`, `DefectClass`, `SecurityProperty` und `Finding` für native ISO-GQL-Multi-Hop-Abfragen via `GRAPH_TABLE(... MATCH (p1:Function)-[:WRITES_SHARED]->(s:SharedObject)<-[:WRITES_SHARED]-(p2:Function) ...)` plus die 6 analytischen TVFs (`tvf_4d_candidate_triplets`, `tvf_cross_version_skew`, `tvf_oracle_lag_paths`, `tvf_anti_fp_audit`, `tvf_ucb1_arm_telemetry`, `tvf_leontief_contagion`).

### § 4.2 Kognitiver System-3-Gedächtnisring (`Cognitive 1` & `Cognitive 3`)
- **Sophia III Episodic Memory ([`sophia_episodic_memory.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py), SQLite WAL `< 0,2 ms`):** Schlüssel $\text{SHA-256}(\text{ast\_topology} \,\|\, \text{invariant\_id} \,\|\, \text{package\_digest})$ überspringt widerlegte Sackgassen (`negative_cache == 1`) ohne LLM-Aufruf (80–90 % Token-Ersparnis) und injiziert bewährte Beweistrajektorien.
- **Cognee ECL ([`cognee_ecl_feedback.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py)):** Deterministischer Extract-Cognify-Load-Zyklus klassifiziert Gate-Abweisungen (`ADMIN_PAUSE_CAP_FP`, `ORACLE_CONFIDENCE_LAG_FP`, `MISSING_HARNESS_HELPER`, `OVERCONSTRAINED_SPEC`), generiert automatische `requires`-Prämissen-Reparaturen und speist $\Delta_{\text{Cognee}} \in [-0{,}40, -0{,}05]$ in den D-UCB1-Banditen zurück.
- **PUMA MeTTa Hypergraph & Graphnosis `.gai`:** Symbolische Regel-Inferenz über höherstufige Typ-Beziehungen (`HotPotato` $\times$ `DynamicField` $\times$ `MacroLambda`) und kompakte `.gai`-Nachbarschafts-Serialisierung für das `< 1.500`-Token-Kontextpaket (`MinimalAiContextPacket` in [`search_planner.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs#L204-L237)).

### § 4.3 Vollständiges Domänenwissen (`DOM-001` bis `DOM-075`)
Synchronisation von `data/knowledge/advanced_domain_catalog.json`, Kùzu L2, Neo4j L3 und BigQuery auf **alle 75 kanonischen Domänenmuster** (`docs/13` + `docs/16 §4`):
- `DOM-001..DOM-068`: Bestehende 68 DeFi-/Sui-Muster (Cetus, NAVI, Scallop, Suilend, DeepBook v3, Bucket, Turbos, Kriya, Haedal, Sui Native Bridge).
- **Neu verankerte 7 Muster (`DOM-069..DOM-075` aus `docs/16`):**
  - `DOM-069` (`Volo Vault $3.5M OperatorCap Unbounded Withdrawal`, Klasse `C1`)
  - `DOM-070` (`Aftermath PERP $1.14M Negative Builder Fee Collateral Inflation`, Klasse `B2`)
  - `DOM-071` (`Bluefin v2 Margin Bank SubAccountCap Drain`, Klasse `C1`)
  - `DOM-072` (`Bluefin v2 Liquidation Haircut & Negative Equity Waterfall Leak`, Klasse `F2`)
  - `DOM-073` (`Move 2024 inline fun Macro Non-Local Return Invariant Skip`, Klasse `C3`)
  - `DOM-074` (`Move 2024 Native Enum Variant Upgrade BCS Desync`, Klasse `D5`)
  - `DOM-075` (`Off-Chain Indexer Event vs Dynamic Field Mutation Desync`, Klasse `F5`)
- Verknüpft mit allen **16 Ground-Truth-Kalibrierpaaren (`CALIB-01..CALIB-16`)** (jedes Paar muss auf $V_{\text{vuln}}$ `SAT`/Violation und auf $V_{\text{patched}}$ `UNSAT`/0 FP liefern!) und **20 `PropertySpec`-Templates (`CAP-01..TIME-12`, `INV-13..INV-20`)**.

### § 4.4 Deterministischer `TypedPredicateAst` 7-Artefakt-Compiler
Aktuell gibt [`crates/property-backends/src/compiler.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/compiler.rs) in `compile_all()` leere Strings und `CompilerStatus::Unexpressible` zurück, was die gesamte Kampagnen-Engine in `S0Idle` blockiert. Wir implementieren einen echten, typisierten **Prädikats-AST-Übersetzer (`TypedPredicateAst`)**, der nur dann `CompilerStatus::Supported` setzt, wenn alle Variablen, Typen (`u64`, `u128`, `u256`, `Q64.64`, `ObjectID`, `Timestamp`) und Relationen syntaktisch vollständig in **alle 7 Zielartefakte** übersetzt wurden (und nicht-ausdrückbare Ausdrücke ehrlich als `Unexpressible` belässt):
1. **Movy Dynamic Oracle Config (`JSON`/`TOML`)** inkl. Pyth-Präfix & `FlashWrapper`-Bindung
2. **Movy Concolic / TreeTracer Branch-Target-Hook** (Zero-Belobog Ersatz für Concolic-Queue)
3. **256-Bit `QF_BV` SMT-LIB2 Theorem** (kompatibel für `Z3` **und** `cvc5`)
4. **Asymptotic `sui-prover` Move-2024 Spec** (`#[ext(spec(prove, target = ...))]` + Non-Vacuity-Probe)
5. **Certora `cvlm` Manifest-Regel** (`#[cvlm::manifest::rule(...)]` + `cvlm::ghost`)
6. **Ausführbarer Sui Move Regressionstest** (`#[test]` / `#[expected_failure]`)
7. **PARALLAX `sui-fork-real` gRPC Replay-Payload** (`SimulateTransaction` Protobuf-Deskriptor)

---

## Kapitel 5: Phasenweiser Ausführungs-, Debug-, Unit-Test- & Live-Telemetrie-Plan

> [!IMPORTANT]
> **Prüf- & Disziplin-Protokoll vor und während jeder Phase:** Vor jedem Schritt werden Binaries, Pakete und aktive Prozesse verifiziert; nach jedem logischen Modulblock folgen gezielte Unit-Tests (`cargo test` / `pytest`), und bei Laufzeit-Jobs werden Logs & Metriken live verfolgt und diagnostiziert.

### § 5.1 Phase 0: Pre-Flight Toolchain-, Package- & Account-Verifikation
1. **Lokale & Cloud-Kontoprüfung (`silaeren2018@protonmail.com` / `shadow-511912`):**
   - Prüfung von [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json), [`docs/progress.json`](file:///c:/Users/User/Desktop/Shadow1/docs/progress.json) und [`docs/coordination.json`](file:///c:/Users/User/Desktop/Shadow1/docs/coordination.json) (Sicherstellung, dass kein Eingriff in Copilots `W1`-Job erfolgt).
   - Verifikation der lokalen Toolchains (`cargo --version`, `rustc --version`, `python --version`, `z3 --version`, `cvc5 --version`, Python-Module `kuzu`, `sqlite3`, `z3-solver`) sowie Erreichbarkeits- & Paketcheck der Worker-VM (`movy --version`, `sui-prover --version`, `boogie /version`, `revela --help`, gRPC `:9002`/`:9005`, `/dev/shm` freier Speicher).
2. **Persistenz der fehlenden `.user_uploaded`-Berichte in `Shadow1/docs/`:**
   - Speichern von `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` und `docs/71_REPORT_GRAPHS_SPANNER_PIPELINES.md` sowie Korrektur der verschobenen Markov-Zeilen in [`docs/00-MASTER-ARCHITECTURE-PLAN.md §24.4`](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md#L2291-L2337).

### § 5.2 Phase 1: Mathematischer Kern-Fix & Unit-Tests
1. **[`rust_controller/src/scheduler.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs):**
   - Ergänzung der Garivier-Moulines Discounted-UCB1 Statistik ($\bar{N}_{k,t}(\gamma), \bar{W}_{k,t}(\gamma), \bar{t}(\gamma)$) unter Beibehaltung der exakten `reserve_pulls`- & `TrackedSelection`-Invarianten.
   - Umbau der Cognee-Penalty auf normierten Offset $\Delta_{\text{Cognee}}(k) \in [-0{,}40, 0]$ ohne synthetische Pull-Inflation.
   - Bugfix in `AntiLoopCircuitBreaker::record_step` (`(None, Some(_)) => false` + `has_prior_observation`).
2. **[`rust_controller/src/scheduler_mmode.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs):**
   - Erweiterung des MAP-Elites-Gitters auf echte **4D-Koordinaten** `(d1_protocol_ver, d2_channel, d3_dof_depth, d4_time_window)` mit **5D-Pareto-Dominanz** & **10D M-Mode Front**; strikte 9-Zustands-Kantenprüfung in `MarkovCampaignMachine::transition`.
3. **[`rust_controller/src/accumulation_engine.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs) & [`result_schema.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs):**
   - Überlaufsichere 256-Bit/`i128`-Akkumulation über alle **5 Zeitfenster $W_1\dots W_5$** und 6 Stores.
   - Schließung der `delta_accum_usd == 0.0` / `< $0.01` Sicherheitslücke in `result_schema.rs` durch das vereinigte **10-Prädikat $\Phi_{\text{filter}}$** (`Gate A` Mock-Quarantäne, `Gate B` Bayes $\ge 93{,}46\%$, `Gate D` Circuit Breaker + 0 Patched-GT-FP, `Gate C` Netto-Profit $> \$100{,}00$, `Rule 8` `balance::join` Guard).
4. **Verifikationsbefehl Phase 1:**
   ```powershell
   cargo test --manifest-path rust_controller/Cargo.toml --lib
   cargo test --manifest-path Cargo.toml -p shadow-campaign-controller -p shadow-scheduler -p shadow-validators
   ```

### § 5.3 Phase 2: `TypedPredicateAst` 7-Artefakt-Compiler & Echter Dual-Solver Racer (`Z3` + `cvc5`)
1. **[`crates/property-backends/src/compiler.rs`](file:///c:/Users/User/Desktop/Shadow1/crates/property-backends/src/compiler.rs) & [`rust_controller/src/property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs):**
   - Implementierung von `TypedPredicateAst` für alle `M1..M8` Arithmetikmodelle (inkl. exakter `checked_shlw` Doppel-Defekt-Formel in `QF_BV256`, Move-2024 `#[ext(spec(prove))]`, `cvlm`-Ghost-Regeln, Movy-Config und PARALLAX-Payload).
   - Aktualisierung/Ergänzung der Unit-Tests in `crates/campaign-controller/src/lib.rs`: Valide `TypedPredicateAst`-Spezifikationen durchlaufen `S0 -> S1 -> ... -> S8` (bzw. `S7` für die 3 Negativ-Fixtures `identical_solvers`, `vacuous_requires`, `zero_profit`!), während wirklich unausdrückbare Prädikate weiterhin sauber mit `CompilerStatus::Unexpressible` in `S0` abgewiesen werden.
2. **[`rust_controller/src/prover_smt.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs):**
   - Echter paralleler Dual-Solver-Racer (`Z3` + `cvc5`) mit exakter `SAT`/`UNSAT`-Kreuzvalidierung; restlose Entfernung des synthetischen `"market::Market"`-Fallbacks in `decompile_package` zugunsten der 4-Stufen-Decompiler-Kaskade (`sui move disassemble` $\to$ `movetool` $\to$ `Revela` $\to$ `SHADOW-MAD`).
3. **Verifikationsbefehl Phase 2:**
   ```powershell
   cargo test --manifest-path Cargo.toml -p shadow-property-backends -p shadow-campaign-controller
   ```

### § 5.4 Phase 3: Movy v0.0.4 Komplett-Aktivierung (Pyth 4-Step PTB, `FlashWrapper`, `/dev/shm`)
1. **Movy-Adapter & CLI-Wiring ([`rust_controller/src/framework_adapters.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs) & `crates_movy_adapted/`):**
   - Exakte Builder für alle 8 Movy-Subcommands (`fuzz`, `test`, `fuzz-one --trace`, `replay-seed --trace`, `static-analysis`, `export-repo-info`, `call-graph`, `type-graph`).
   - Integration des 4-Stufen Pyth Hermes Pull-PTB-Präfixes, des typ-gepaarten `FlashWrapper`, der 4 Guard-Inversions-Gesetze und des `/dev/shm` `RocksCachedStore`-Overlays.
2. **Kalibrier- & Live-Harness-Prüfung:**
   - Nachweis auf den Kalibrierpaaren `CALIB-01..16` (z. B. `checked_shlw` `vuln` $\implies$ `SAT` bei $n = 2^{192}$, gepatchtes Cetus Mainnet $\implies$ `UNSAT` / `0 FP`) sowie Live-Diagnose für `x_oracle` und `triplet2_scallop_suilend_xoracle` (`oracle_assertions_checked > 0`, `entry_abort_rate < 0.25`).

### § 5.5 Phase 4: Graph- & Domänen-Synchronisation (`DOM-069..075`, Kùzu L2, Neo4j L3, Spanner & BigQuery `shadow-511912`)
1. **Domänenkatalog & [`edge_memory/kuzu_cpg_engine.py`](file:///c:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py):**
   - Erweiterung auf alle **75 Domänenmuster (`DOM-001..DOM-075`)** und Anlage der **8 deterministischen Datalog-Relationstabellen** (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT` mit Gewichten `W1..W10`).
2. **Cloud-Graph-DDL & Zielprojekt-Alignment (`shadow-511912`):**
   - Bereitstellung/Prüfung der BigQuery ISO-GQL `CREATE OR REPLACE PROPERTY GRAPH`-DDL, der 6 analytischen TVFs und der Cloud Spanner `ShadowUnifiedGraph`-Synchronisation ausschließlich gegen die Ressourcen aus [`config/gcp-targets.json`](file:///c:/Users/User/Desktop/Shadow1/config/gcp-targets.json) (`shadow-511912`).
3. **Verifikationsbefehl Phase 4:**
   ```powershell
   pytest tests/ -k "kuzu or sophia or cognee or domain" -v
   ```

### § 5.6 Phase 5: Geschlossener 4-Phasen-Regelkreis & Live-Log-Diagnose
Ausführung eines vollständigen End-to-End-Verifikationszyklus (`Cognitive 1` Recall & 796 CPG-Filter $\to$ `Cognitive 2` 7-Artefakt-Synthese + Pyth PTB $\to$ `Exec` Movy v0.0.4 + Dual-Solver `Z3`/`cvc5` + `sui-prover` $\to$ `Cognitive 3` 10-Prädikat-Gate `A -> B -> D -> C` + Reverse-ETL in Sophia III, Cognee ECL, Kùzu L2, Neo4j L3, Spanner & BigQuery `shadow-511912`) mit kontinuierlichem Live-Monitoring der tatsächlichen Movy-Loader-/Snapshot-/Replaypfade und Prometheus-Metriken (`:9090`/`:9101`). Externe Forkports `:9002`/`:9005` sind keine Voraussetzung für Movy; deren Einsatz ist nur für einen gesondert begründeten Validierungspfad zulässig (siehe §6.7).


## Kapitel 6: Verbindliche Umsetzung v10.1 — Wiederherstellung und verteilte Rollen

### § 6.1 Quellen, Zuständigkeit und tatsächlicher Status

Bestehender Betrieb vom 30.10., Entwicklung bis 07.11., heutiges main und erhaltene VM werden pro Fähigkeit mit Quellpfad, Hash, Aufrufer, Speicher, Startbefehl und Laufnachweis abgeglichen. Vault-Code wird selektiv übernommen; neuere Korrekturen bleiben erhalten. Archivcode mit festen Erfolgsmesswerten ist keine ausführbare Evidenzquelle. Dokumentierte Architektur bleibt Grundlage.

W1 Migration, Abschaltung und Kostenabschluss bleiben exklusiv bei Copilot. R1 Quellenvergleich, R2 Mathematik, R3 Frameworks, R4 Gedächtnis und R5 CI werden getrennt bearbeitet. Subagenten dürfen nur zugewiesene Dateien ändern; Remoteaktionen und Git-Publikation führt der Koordinator aus. Modellnamen sind erst nach tatsächlicher Verfügbarkeit als aktiv auszuweisen.

### § 6.2 Jetson-/PC-Funktionen vollständig erhalten

Logische Rollen bleiben erhalten, physische Knoten dürfen durch explizit zugeordnete Ersatzworker ersetzt werden. Jetson: Sophia-Recall, Cognee-Feedback, Kuzu, Graphnosis, PUMA und Auswahlsteuerung; Ubuntu: gemeinsamer Neo4j-Graph mit geschütztem Workerzugriff; Windows: IDE/MCP, Aufgaben und Ergebnisrücklauf; Heavy-Worker: Movy, Prover, Solver, Decompiler und Forks; Cloud: BigQuery/Spanner/Wissensprojektionen. Historische IPs sind keine aktuellen Endpunkte. Pro zustandsbehaftetem Speicher bleibt ein Writer zuständig; Fallback erzeugt keinen zweiten widersprüchlichen Gedächtnisstand.

### § 6.3 Verbindliche mathematische Präzisierungen gegenüber Kapitel 2

4.060 × 92 = 373.520 ist korrekt. 12.458 × 30 = 373.740 ist ein anderer Funktions-/Defekt-Evaluierungsraum. 4.060 → 796 bedeutet 80,3940887 Prozent Reduktion. Missionskoordinaten (Protokoll/Defekt/Objekte/Typen-Seed) und Verhaltensdeskriptoren (Kanal/Tiefe/Zeitfenster) erhalten getrennte Typen. Markovmodell, erlaubte FSM-Kanten und empirische Schätzungen bleiben getrennt. Historische Bounty-Wahrscheinlichkeiten und Leontief-Schäden sind Modellwerte. U256 und finanzielle Akkumulation verwenden exakte Werte; zwei SMT-Solver sind keine unabhängigen wirtschaftlichen Zeugen.

### § 6.4 Minimale gemeinsame Verträge und Nachweise

Rollenbindung: logische Rolle, ausführender Knoten, Status. Auftragskontext: task_id, Commit, Paketdigest, Checkpoint, Toolversionen, Ressourcenbudget. Ergebnis: Prozessstatus, fachlicher Verdict, Artefakte, Messwerte. Erfahrung: Mission, Ursache, Policyversion und Upgradeinvalidierung. Bestehende Formate weiterverwenden; nötige Konversion explizit machen. Alle acht Movy-Subcommands einzeln nachweisen; native Crates getrennt von SHADOW und Adaptern zählen. Ray/Dataproc nur nach vorhandenen Aufrufern/Jobs einordnen, nicht automatisch bereitstellen.

### § 6.5 Umsetzung und Abnahme

Quellenvergleich und Mathematik parallel; gezielte Wiederherstellung; Cloud-Vertragstests und Speicherrundläufe; vollständiger Referenzloop; Original-/Ersatzknoten prüfen; danach skalieren. Positiv/Negativ-Kalibrierfälle, korrekte Objektzuordnung plus echte Invariante, Solverunknown/Timeout/Fehler/Konflikt, nativer Replay, Graphprovenienz, Erfahrung über Neustart, Upgradeinvalidierung und Knotenausfall werden nachgewiesen. Berichte dauerhaft in Shadow1 oder verlinktem Artefaktspeicher; tmp nur Arbeitsverzeichnis. Dashboard enthält tatsächlichen Knoten, Revision, Tool, Datenalter und Ressourcen. Keine exakte Desktop-Tokenzahl ohne Usagequelle behaupten.


### § 6.6 Anpassung der alten Knoten und Umsetzungsergebnis

Jetson und Ubuntu-PC gehören zum Erstsystem. Verfügbare Funktionen übernehmen, aber heutige Konto-/Ressourcenauflösung, versionierte Missionen, Ergebnisverdicts und Writerverantwortung anbinden. Keine historische Adresse als globale Defaultkonfiguration reaktivieren. Der laufende Jetsondienst und seine Daten bleiben bis zur geprüften Übergabe erhalten. Vor Umschaltung: bestehenden Writer kontrolliert abgeben, kompatible Speicherabnahme, danach einen neuen Writer starten; keine automatische geteilte Schreibhoheit.

Erste Umsetzung auf main6d5563b cloudgeprüft: Python23, Controller7, Mathematik5, Compiler3 Tests; vier Jobs erfolgreich. Noch offen: vollständige signed-U256-Akkumulation, echte 4D-Archivnutzung, dynamischer Reward am produktiven Aufrufer, ausführbare PTBs und native Forktransportbindung, Graph-Exporter und durchgehender Regelkreis. Sieben erzeugte Artefaktarten sind Entwürfe mit RequiresAssumptions, keine bereits durch alle Tools kompilierten Programme.


### § 6.7 Laufzeitkorrektur: Movy benötigt keinen externen Belobog-Fork

Docs09§7.0 und aktuelle Nutzerkorrektur: Movy-eigener Loader/Snapshot/Replay ist zuerst zu aktivieren. Native Forkports sind keine zwingende Abhängigkeit. Alle anderen Frameworks anhand tatsächlicher Runner und Git-/Vault-Implementierungen anbinden. Proton shadow-control existiert und ist per IAP zugänglich; runtime mapping aktualisiert. Quelldaten und Zielkopie weisen Sophia-Delta auf; keine automatische Zusammenführung.
