# Mathematischer & Architektonischer Abgleich: OpenClaw-Piloten, `MOVE_RUST_DESIGN.md` & `FORSCHUNG SHADOW MIT LEONTIEF ATLAS.md` vs. Masterplan

- **Datum / Scope:** 24.11.2026 (`feat/movy-01-06-integration`, `HEAD c8eaacf`), **100 % READ-ONLY** (0 Repo-/VM-/DB-Mutationen).
- **Geprüfte Primärquellen:**
  - `research/quality_atlas/{MOVE_RUST_DESIGN.md,RESEARCH_PLAN.md,RELEASE_LEARNING_RESULT.md,five_conditions.py,effort_leontief.py,atlas.py,evidence_cube.py,release_learning.py,test_synthetic_candidate_selection_contract.py}`
  - `research/atlas_batch_pilot/{batch.py,bench.py}`
  - `research/version_map_pilot/{pilot.py,STUDIENNOTIZ.md}`
  - `research/telemetry_presence_check/presence.py`
  - `edge_memory/offline_timeseries_parity.py`
  - `docs/reports/2026-11-23-leontief-runtime-gap.md`
  - `C:/Users/User/Desktop/FORSCHUNG SHADOW MIT LEONTIEF ATLAS.md` (`L1–L54`)
  - `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/openclaw_atlas_leontief_scenarios_analysis_20261123.md` (`L1–L109`)
  - Vergleichsziel: `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/shadow1_full_architecture_master_plan.md` (`L1–L229`).

---

## 1. Wiederverwendungs-Matrix: Was OpenClaw bereits vorgebaut hat (für `PKG-31`/`PKG-32`/`PKG-34`/`PKG-36` direkt nutzen statt neu schreiben)

Der aktuelle Masterplan (`shadow1_full_architecture_master_plan.md:1–229`) erwähnt `research/quality_atlas` nur pauschal in `§6 (L152)` und übergeht **sechs konkrete, getestete OpenClaw-Bausteine** im Repo, die in `PKG-31`/`PKG-32` unmittelbar wiederverwendet und ausgebaut werden sollten:

| Vorgebauter OpenClaw-Baustein (`Datei:Zeile`) | Konkreter technischer Inhalt & Datenstruktur | Status im aktuellen Masterplan (`L1–L229`) | Direkte Wiederverwendung & Weiterentwicklung in `PKG-31`/`PKG-32` |
|---|---|---|---|
| **1. `MOVE_RUST_DESIGN.md` (`L1–L79`)** | Vollständiger **Import-Datenvertrag v1**: `schema_version=1`, `packages{package_key,publisher_repo,doc_root,revision_ref}`, `components{component_key,package_key,doc_path,node_id}`, `nodes`, `edges`, `provenance{curation_note,reviewed_at}`; Unicode-NFC-Pflicht, kein Casefold, `revision_ref: null` statt Raten, kanonischer SHA-256, CAS-Snapshot-Swap (`L43–L61`), `11` fertige Akzeptanztests (`L65–L77`), 30-Run-Benchmark-Schwelle vor Rust-Code (`L53`). | Nur abstrakt als „ID-Rückgrat“ (`§2 L45`) erwähnt; der fertige Vertrag v1 & die Trennung `package_key != package_digest` fehlen. | In **`PKG-31`** direkt als Schema-Vertrag für den Atlas-Importer übernehmen (Python-Stdlib reicht laut `L51–L53`); explizites kuratiertes Brücken-Mapping `package_key <-> Move package_digest` strikt getrennt halten (`L7–L15`). |
| **2. `atlas_batch_pilot/{batch.py, bench.py}` (`batch.py:12–32`, `bench.py:22–104`)** | `batch.py`: Same-Process-Batch über unverändertes `atlas.py` (einmalige Vollvalidierung + In-Memory-Reuse ohne Filesystem-Cache). `bench.py`: Fertiges **alternierendes A/B-Benchmark-Harness** (`(baseline, batch)` / `(batch, baseline)` pro Paar, Cold-Warmup, `perf_counter_ns`, `SHA-256`-Bitgleichheit, Input-Immutabilitäts-Check `file_digest_before == after`, `median_warm_ms`, `warm_speedup_ratio`). | `§6 L154` plant einen „30-Run-Leontief-Benchmark“, referenziert `bench.py` aber gar nicht. | In **`PKG-32`** `bench.py` als gemeinsame Benchmark-Basis für den 30-Run-Vergleich (`effort_leontief` vs. `NumPy-CSR Neumann` vs. `SciPy GMRES` vs. `Rust CSR`) wiederverwenden und nur um `p95` + `Peak-RSS` (`tracemalloc`/`ru_maxrss`) ergänzen. |
| **3. `version_map_pilot/{pilot.py, STUDIENNOTIZ.md}` (`pilot.py:11–61`, `STUDIENNOTIZ.md:5–11`)** | Halboffene, OSV-inspirierte **Gültigkeitsintervall-Logik** `first_affected <= version < first_fixed` (`L31–L34, L57`), strenger ASCII-Unsigned-Integer-Parser `parse_version` (`L11–L17`), Vergleich `versionsblind` vs. `versionsbewusst` (`TP/FP/FN/TN`, `metadata_rows_inspected`). Begründet aus *OpenSSF OSV* & *The Move Book*, warum Paketfamilie, konkrete Revision und Objektzustand getrennt bleiben müssen (`STUDIENNOTIZ.md:5`), und verlangt eine **versionsbewusste relationale Baseline** + „unbekannt“-Enthaltung (`L11`). | **Fehlt komplett** im gesamten Masterplan! | In **`PKG-31`/`PKG-32`/`PKG-33`** als deterministischer Versions-Intervall-Resolver für `W2_VERSION_SKEW`, `UPGRADED_FROM` und `SophiaMissionKey`-Invalidierung nutzen; relationale versionsbewusste Baseline + Enthaltungs-Option in die `PKG-34`-Evaluationsmatrix aufnehmen. |
| **4. `RELEASE_LEARNING_RESULT.md` (`L1–L18`) & `five_conditions.py` (`L27–L122`)** | **Kritischer empirischer Befund (`RELEASE_LEARNING_RESULT.md:5–11`):** Ungedämpftes Hedge (`release_learning.py`, $\eta=1$) fiel nach Regimewechsel + Delay in Ticks 13–24 auf **`brier_adaptive = 0.50153`** vs. **`brier_equal = 0.26721`** (Gesamt `0.32627` vs. `0.23549`)! `five_conditions.py` liefert das fertige 5-Faktor-Kontrolldesign (`stable/switch × delay∈{1,8} + identical_signals`, `label_time == tick`-Sperre `L113–L115`). | **Empirisches Scheitern von Standard-Hedge fehlt komplett!** `§3.1`/`§5 PKG-32` planen `PrequentialHedgeCalibrator` ohne Gegenmaßnahme für Regimewechsel ein. | In **`PKG-32`** `five_conditions.py` als Pflicht-Regression für jeden Kalibrator verankern und Hedge zwingend mit **Fixed-Share / Discounted-Loss + Gewicht-Floor ($w_{t,m} \ge 0.05$)** gegen das `switch_long`-Versagen absichern; gegen `brier_equal` + historische Basisrate testen (`RELEASE_LEARNING_RESULT.md:11`). |
| **5. `test_synthetic_candidate_selection_contract.py` (`L14–L88`)** | Reiner, seiteneffektfreier **Selektions-Vertragsprototyp**: `select(payload, candidates, knowledge)` mit Kosten-Divisor `-(knowledge[id] / (1.0 + total_hours[id]))`, ID-Tie-Break, `scenario_only == True`-Prüfung und Fail-Closed-Ablehnung bei `reward`-Feld (`L84–L87`), `NaN`/`Inf`/Bool, fehlenden/überzähligen Kandidaten oder instabiler Kopplung (`L64–L87`). | **Fehlt komplett** im Masterplan. | In **`PKG-32`** direkt als Ausgangs-Schnittstellenvertrag für Szenario I (Offline-Baseline) → Szenario II (Sandbox-Budgetsteuerung) nutzen, bevor `mission_filter.rs` angebunden wird. |
| **6. `edge_memory/offline_timeseries_parity.py` (`L1–L120`) & `research/telemetry_presence_check/presence.py` (`L1–L88`)** | `offline_timeseries_parity.py`: 0-Dependency Read-Only-Paritätsprüfer über `(id, revision, timestamp)` (`Summary`: `matched`, `unequal`, `left/right_only`, `duplicates`, `invalid`; Duplikate invalidieren sich selbst; keine Pfad-/Daten-Leaks). `presence.py`: typisierte Unterscheidung `missing` / `parent_missing` / `null` / `wrong_type` / `measured_zero` / `measured_positive` mit Duplicate-Key- & `NaN`-Sperre. | **Beide fehlen komplett** in `PKG-31`, `PKG-34` und `PKG-36`! | In **`PKG-31`/`PKG-34`** für die 6-Stationen-Atlas-Paritätsprüfung und `missing != measured_zero`-Telemetrie (`E2=0` vs. fehlendes Feld) einsetzen; in **`PKG-36`** (W1 GCP→Azure Export) als unabhängigen Readback-Prüfer nutzen. |

*(Hinweis zu `RESEARCH_PLAN.md:7–14`: Fixiert außerdem verbindliche Vorbedingungen vor einer Hauptstudie: fester Nenner für Abdeckungsquoten, Kurator genehmigt eigene Datensätze nicht selbst, getrennte Messung von Güte vs. Effizienz, kein Rust-/ML-Ausbau ohne gemessenen Baseline-Vorteil.)*

---

## 2. Zeilenweiser Lücken-Abgleich gegen `shadow1_full_architecture_master_plan.md`

### 2.1 Lücken bei den 3 Leontief-Stufen & Drei-Zeiten-Trennung (`FORSCHUNG:45–51` vs. Masterplan `§2 L50`, `§3.1 L93–L102`, `§5 PKG-32 L142`)

1. **Vermischung von Stufe 1 (Topologie) und Stufe 2 (Sensitivität) in `§3.1 (L94)`:**
   - `§2 L50` nennt korrekt die 3 Stufen, aber `§3.1 L94` springt unmittelbar in den produktiven Operator $A_t = \sum_{r \in \mathcal{R}} \omega_{t,r}\widehat{A}_t^{(r)}$ mit Hedge-Gewichten $\omega_{t,r}$.
   - **Korrekturbedarf:**
     - **Stufe 1 (Topologie):** Rein strukturelle gerichtete Kanten aus AST/CFG/CPG + Extraktorversion + Bytecode-Abgleich; Namensheuristiken explizit als `HYPOTHESIZED` markieren; fehlender Kantenbeleg bedeutet **unbekannt**, nicht Nullsensitivität (`openclaw_atlas_leontief_scenarios_analysis:83`).
     - **Stufe 2 (gemessene Sensitivität):** Jede Kante $A[i,j]$ erfordert zwingend **Einheit** (strikt getrennt zwischen `h/h` im Review-Aufwandsmodell `effort_leontief.py` und dimensionslosen Kopplungsraten — **nie `h/h` in Geld umdeuten!**), **Unsicherheitsintervall**, **Kalibrierbereich** und **Modellversion**. Überschreitet das Unsicherheitsintervall die Stabilitätsgrenze $\rho \ge 1$, muss **fail-closed kein Einzelwert** ausgegeben werden (`openclaw_atlas_leontief_scenarios_analysis:84`).
     - **Konditionswarnung zum Residuum:** `§3.1 L102` prüft `Residuum <= 1e-9 * max(||d||_1, 1)` und `kappa <= 1e12` getrennt — ergänzen muss der Plan explizit die Fehler-Schranke $\frac{\|\Delta x\|}{\|x\|} \le \kappa \cdot \frac{\|r\|}{\|d\|}$ (bei $\kappa = 10^{10}$ kann ein kleines Residuum $10^{-9}$ trotzdem $O(10)$ relativen Lösungsfehler erlauben; daher $\kappa_{\max} \le 10^6$ als Warnschwelle für `E1`-Verwendung und $\kappa \le 10^{12}$ als harte Abbruchgrenze!).
2. **Stufe 3 (phasenverschobene / zeitverzögerte Rückkopplung) im Masterplan nicht mathematisch getrennt:**
   - `§3.1` behandelt nur das statische Gleichungssystem $(I - \alpha_t A_t)x_t = d_t$, obwohl `FORSCHUNG:47–51` und `openclaw_atlas_leontief_scenarios_analysis:85` für Stufe 3 **explizite Verzögerungsmatrizen** $x_t = d_t + \sum_{\ell=1}^{L} A^{(\ell)} x_{t-\ell}$ verlangen.
   - **Korrekturbedarf:** (a) Stabilität muss am **dynamischen Companion-Zustandsoperator** $\rho(\mathcal{C}) < 1$ geprüft werden (nicht nur an der statischen Summenmatrix $\sum_\ell A^{(\ell)}$); (b) harte Unterscheidung zwischen **Labelverfügbarkeits-Delay** (`release_learning.py`) und **physischem Wirkungsverzug** (`modeled_effect_lag`); (c) Stufe 3 bleibt **strikt offline**, bis sie auf getrenntem späterem Zeitblock sowohl das **Modell ohne Lag** als auch **einfache Persistenz** nachweislich schlägt (`openclaw_atlas_leontief_scenarios_analysis:85`).
3. **Drei-Zeiten-Vertrag im Datenmodell (`imported_at`, `describes_code_at`, `modeled_effect_lag`):**
   - `§2 L50` nennt die drei Zeitachsen, aber `§3.1` (`L93–L102`), das Mermaid-Diagramm (`L64`: nur `imported_at / describes_code_at`, `modeled_effect_lag` fehlt!) und `§5 PKG-32 (L142)` verankern noch nicht, dass `effort_leontief.py:167–179` (`c8eaacf`) heute erst **einen** Stichtag (`observed_at` / `--as-of`) prüft. Im `leontief_atlas_priors.json`-Schema müssen alle 3 Zeitfelder explizit und unverwechselbar typisiert sein (`modeled_effect_lag` inkl. Einheit & Bezugspunkt).
4. **Inkompatible Matrix-Orientierung & zwei getrennte Modellfamilien in `nonlinear_graph_engine.py`:**
   - `nonlinear_graph_engine.py:163` (`compute_leontief_contagion`) verwendet **`A[target, source]`**, während `nonlinear_graph_engine.py:19` (`analyze_synthetic_dependency_amplification`) **`A[source, target]`** nutzt (`openclaw_atlas_leontief_scenarios_analysis:47`). Der Masterplan (`PKG-30`/`PKG-32`) muss die Orientierung explizit normieren, einen **asymmetrischen Zweiknoten-Orientierungstest** vorschreiben und den **Fehlende-Reserve-Bug** in `nonlinear_graph_engine.py:255–261, 282` (`reserves[curr_proto] -= loss` wirft `KeyError` für die 9 Protokolle ohne Default-Reserve!) mit in `PKG-30` aufnehmen!
   - Außerdem: `effort_leontief.py` (`_spectral_radius`, `L91–L95`) nutzt die konservative Gershgorin-Zeilensumme (kann stabile Matrizen ablehnen), während `nonlinear_graph_engine.py:164` echte Eigenwerte nutzt — im Plan als bewusste Semantik-Grenze dokumentieren.

### 2.2 Trennung unintegrierter Forschungsbegriffe & Historische Katalog-/Index-Lücken (`FORSCHUNG:6–16, 51`)

| Punkt aus `FORSCHUNG SHADOW MIT LEONTIEF ATLAS.md` | Stand in `shadow1_full_architecture_master_plan.md` | Konkrete Nachschärfung |
|---|---|---|
| **`TENET`, `THF`, `MR-HRNN`, `Neuraxon`** (`FORSCHUNG:51`, `openclaw_analysis:57–64`) | `§2 L39` nennt sie knapp als ausgeklammert, ohne die exakten Korpus-Fundstellen zu belegen. | Im Masterplan explizit als **nicht-integrierte Korpus-/Konzeptbegriffe** mit Fundstellen-Beleg führen (`TENET`: historischer API-Bericht `...corpus.json:16168`; `THF`: Platzhalter-Fragment `CausalSheaf -> true` in `corpus.jsonl:4342`; `Neuraxon`: Korpus-Inventar `:3940–3943`; `MR-HRNN`: `0` Code-Treffer) — niemals in Status-, Crate- oder Framework-Zählungen aufnehmen. |
| **Übersprungene Sachkapitel 11–20 & Musterzahlen (`38` vs. `54` vs. `94`) & Crate-Zahlen (`10`/`16`/`28`)** (`FORSCHUNG:6–16`) | `§7 L176` baut den Router `00-MASTER-INDEX.json`, klärt aber die historische Abweichung zwischen `§24–§27`, Sachkapiteln `11–20` (fehlendes Sachkapitel 21), `38` vs. `54` vs. `94` Mustern und `10`/`16`/`28` Crates noch nicht per Commit-Snapshot-Zuordnung. | In `PKG-29` / `00-MASTER-INDEX.json` eine explizite **Historien-Snapshot-Tabelle** (`Snapshot-ID + Commit-SHA + Musterzahl + Crate-Anzahl`) aufnehmen, damit frühere Planstände nicht mit dem aktuellen `94`-Muster-/`28`-Crates-Stand vermengt werden. |

### 2.3 Lücken in der 6-System-Kopplung (`Atlas ID Spine <-> Kùzu AST/CFG/CPG <-> BigQuery 373.740 <-> Neo4j <-> Cognee <-> Sophia III`)

Der Zeilenvergleich von `shadow1_full_architecture_master_plan.md` (`§2 L43–L47`, `§3 L59–L108`, `§5 PKG-31/32`) gegen `FORSCHUNG:38–44` und `openclaw_atlas_leontief_scenarios_analysis:66–77` deckt **fünf konkrete Kopplungslücken** auf:

1. **Inhalts-ID vs. Lauf-ID nicht getrennt (`§2 L46`):**
   - `§2 L46` verkettet `Quellenstand → Code-/Datenversion → Atlas-Snapshot-ID → Property-ID+Version → Ausführungsartefakt-Digest → technischer Status`, trennt aber **`content_digest` (Inhalts-ID)** nicht explizit von **`run_id` (Lauf-ID)** (`openclaw_analysis:75`). Da identischer Inhalt mehrfach geprüft wird, verursacht fehlende Trennung entweder stille Überschreibung oder Doppelzählung.
2. **Neo4j und BigQuery (`373.740`) fehlen im Zielarchitektur-Diagramm (`§3 L59–L91`) & in der Wasserzeichen-Spezifikation:**
   - **Neo4j** kommt im gesamten Mermaid-Diagramm (`§3 L59–L91`) überhaupt **nicht vor**, und **BigQuery (`373.740` Vektoren / Historie)** erscheint nur indirekt als `Offline-BQ-Manifest` (`L64`), nicht als historische Vergleichs-/Audit-Projektion!
   - Jede der 6 Stationen braucht pro Projektion `(schema_version, source_event_id, watermark, last_confirmed_digest)` sowie eindeutige Rolle:
     - **Quality Atlas (ID Spine):** Kanonischer Identitäts- & Provenienzvertrag (kein 5. Status-Master!).
     - **Kùzu AST/CFG/CPG (`L1`/`L2`/`CPG`):** Lokale Struktur-, Typ-, Upgrade- & 64-d-Vektorprojektion (Single-Writer pro Datei).
     - **BigQuery (`373.740` / `shadow_asi_arch`):** Historische Ereignis-, Korpus- & Offline-Vergleichsprojektion (`manifest_sha256` + Zeilen-Verifikation).
     - **Neo4j Dual-Graph (`:7687`):** Globale Cross-Protocol-Beziehungen & `AutoCombos` (synchrones Readback in `node_visit_counts` nach `main.rs:905–910` ergänzen!).
     - **Sophia III (`asi_arch_memory.db`):** Einziger autoritativer Episoden- & 6-Tupel-Erfahrungsspeicher (inkl. Supersedierung bei Widerruf — Historie niemals überschreiben!).
     - **Cognee ECL:** **Streng nur Retrieval (liefert Quellen-IDs)** — **KEIN Schreibrecht auf Prüfstatus!**
3. **Widerspruch bei Cognee zwischen `§2 L47` und `§3 L86`:**
   - `§2 L47` schreibt korrekt: *„Cognee dient ausschließlich dem Retrieval ohne Schreibrecht auf Prüfstatus“*.
   - `§3 L86` (Mermaid) leitet jedoch `GATE -->|FALSIFIED| Cognee [-0.40,-0.15]` ab.
   - **Auflösung für `PKG-30`/`PKG-31`:** Prüfstatus (`FALSIFIED`/`CONFIRMED`/`UNPROVEN`) wird ausschließlich vom **einheitlichen Gate → Sophia-Ledger** geschrieben; der `Ucb1Bandit` liest den FP-Penalty aus dem Sophia-Ledger (nicht als Status-Schreibvorgang durch Cognee), während Cognee nur Retrieval-Quellen-IDs + Harness-Reparaturhinweise indiziert.
4. **Fehlender 1-Beleg-E2E-Paritätspilot in `PKG-31`/`PKG-34`:**
   - `openclaw_analysis:75–77` und `FORSCHUNG:25` fordern ausdrücklich, **einen einzelnen neutralen, versionierten Beleg** durch alle 6 Stationen (Atlas → Kùzu → BigQuery-Export → Neo4j → Cognee-Retrieval → Sophia III) zu schleusen und mit `edge_memory/offline_timeseries_parity.py` + `research/telemetry_presence_check/presence.py` **inhaltlich (nicht nur Zeilenzahlen!)** zurückzulesen — inklusive 4 Pflicht-Stresstests: **(a) Doppelzustellung (Idempotenz), (b) Projektionsausfall (`STALE` sichtbar, kein Statusrückschreiben), (c) Cold-Restart (ab letztem Wasserzeichen), (d) Widerruf/Supersedierung (`0` freigegebene Leser)**.
5. **Unabhängige Review-Autorität fehlt im Manifest-Vertrag (`openclaw_analysis:77`, `RESEARCH_PLAN.md:14`):**
   - `PKG-31` prüft aktuell `manifest_sha256` in `verified_knowledge_store_reader.py`, aber ein Hash samt gemeinsam austauschbarem Manifest trennt noch nicht Originalartefakt und unabhängige Review-Signatur (`Kurator != Freigeber`). In `PKG-31` ist diese Trennung explizit als Schema-Invariante nachzuziehen.

---

## 3. Konkrete, minimal-invasive Ergänzungen für `shadow1_full_architecture_master_plan.md` (additiv, 0 Kürzungen)

Für die nächste verlustfreie Plan-Erweiterung (durch Lead-Architekt `Carbon` nach Abschluss aller 5 Audits aus `#337`) empfehlen sich exakt **5 gezielte Ergänzungspunkte**:

1. **In `PKG-30` (`L140`):** `KeyError`-Reserve-Fix (`nonlinear_graph_engine.py:255–261, 282`) + Normierung der Matrix-Orientierung (`A[target, source]` vs. `A[source, target]` in `:19` vs. `:163` + asymmetrischer 2-Knoten-Test) aufnehmen.
2. **In `PKG-31` (`L141`):**
   - `MOVE_RUST_DESIGN.md` Import-Datenvertrag v1 + `version_map_pilot` Halboffen-Intervall `[first_affected, first_fixed)` + getrennte `content_digest`/`run_id` + `Kurator != Freigeber`-Prüfung aufnehmen.
   - 6-Stationen-Kopplung (`Atlas ID Spine ↔ Kùzu ↔ BigQuery 373.740 ↔ Neo4j ↔ Cognee [Retrieval-only] ↔ Sophia III`) im Mermaid-Diagramm (`§3`) vervollständigen und mit dem **1-Beleg-E2E-Paritätspilot** (`offline_timeseries_parity.py` + `presence.py`) abnehmen.
3. **In `PKG-32` (`L142`):**
   - Strikt getrennte 3 Leontief-Stufen (Stufe 1 Topologie → Stufe 2 kalibrierte Sensitivität mit Einheit/Unsicherheit/$\kappa$-Warnung → Stufe 3 verzögerte Rückkopplung mit Companion-Stabilität **strikt offline bis Out-of-Sample-Beweis**) und vollständiger Drei-Zeiten-Vertrag (`imported_at`, `describes_code_at`, `modeled_effect_lag`).
   - Wiederverwendung von `atlas_batch_pilot/bench.py` (alternierendes SHA-256-Benchmark-Harness), `test_synthetic_candidate_selection_contract.py` (reiner Selektions-Vertrag) und `five_conditions.py` (Fixed-Share-/Discounted-Hedge gegen den in `RELEASE_LEARNING_RESULT.md` gemessenen `0.50153`-Brier-Einbruch!).
   - Strikte Trennung der beiden Modellfamilien (`effort_leontief.py` `h/h` vs. `nonlinear_graph_engine.py` Protokoll-Szenario).
4. **In `PKG-29` (`L139`):** Explizite Commit-/Snapshot-Zuordnungstabelle für historische Masterplan-Zahlen (`Sachkapitel 11–20`, `38` vs. `54` vs. `94` Muster, `10`/`16`/`28` Crates) + klare Korpus-Referenzliste für ausgeklammerte Begriffe (`TENET`, `THF`, `MR-HRNN`, `Neuraxon`).
5. **In `PKG-34` & `PKG-36` (`L144, L146`):** `offline_timeseries_parity.py`, `telemetry_presence_check/presence.py`, `version_map_pilot` (relationale Baseline + Enthaltung) und `five_conditions.py --test` direkt in Tier-1-/W1-Abnahmegates aufnehmen.
