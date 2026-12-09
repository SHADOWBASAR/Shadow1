# ASI-Arch Fachschwarm: detaillierter Kartografie-Plan (defensiv)

**Datum:** 2026-11-23 · **Branch:** `feat/movy-01-06-integration` · **Anker:** `docs/00-MASTER-ARCHITECTURE-PLAN.md` §49, `implementation_plan.md#restoration-evidence-contract`, `docs/coordination.json#/current_execution`
**Schutz:** Zero-Belobog, 28 Crates + `pub mod monitor;`, keine DB-/Graph-/Korpus-/Evidenz-Resets, keine Mainnet-Tx, keine Credential-/ACL-/Gateway-Änderungen, `E1/E2/E3` strikt getrennt (`E3=0`, `full_loop_accepted=false`), Partnerboard `a30795c5` nur lesend.

---

## 1. Auftrag und Grenze

Der Nutzer wünscht einen **ASI-Arch-Fachschwarm** aus spezialisierten Leaf-Architekten (Move, Cybersecurity, Rust, Knowledge, Oracle, Quellen) und eine **mehrdimensionale Kartografie** von L1/Move/Sui-Portfolio/Oracle-Fehlern über Domänenwissen und Google-/Plattform-Vulnerability-Quellen.

**Defensiv umgesetzt:** Katalogisierung **öffentlich belegter** Bug-/Dokumentationsereignisse und deren Beziehungen (Problem → Änderung → Komponente → Release → Quelle) mit multidimensionalen Vektoren. **Nicht umgesetzt/nicht geplant:** autonome Dekompilierung fremder Protokolle, aktives Fuzzing/Exploitieren, Zielsuche nach unbekannten kombinierten Schwachstellen, operative Priorisierung. Das Projekt bleibt bei autorisierter Sicherheitsforschung; `E3=0` wird nicht umgedeutet.

---

## 2. Rekonstruierte Ausgangslage (belegt)

| Baustein | Quelle | Status |
|---|---|---|
| Atlas-Kern (Knoten `issue/change/release/component`, Kanten `addresses/touches/shipped_in`, `source`+`known_at`, `--about`, `--as-of`) | `research/quality_atlas/atlas.py:9–129` | implementiert, 4 kuratierte PR-Fälle (12 Knoten, 8 Kanten) |
| Mehrdimensionaler Evidenzwürfel (problems/components/releases/source_urls je Change) | `research/quality_atlas/evidence_cube.py` | implementiert, 6 Tests |
| Release-Lern-Fixture (3 Kanäle, prequential Hedge) | `research/quality_atlas/release_learning.py`, `five_conditions.py` | implementiert, synthetisch, 9 Tests |
| **Änderungs-Aufwandsmodell (Leontief)** | `research/quality_atlas/effort_leontief.py` | **neu (dc7b2dc)**, 4 Tests |

**Bestätigte Lücken** (unabhängig durch Indexer/Reviewer belegt):
- Kein **Paketidentitätsvertrag** (`family`/`revision`) im Laufzeitformat; `release`-Knoten und `shipped_in` sind strukturell vorgesehen, aber im Bestand **nicht belegt**.
- **Null** `shipped_in`-Kanten; null belegte Release-Zuordnungen.
- **Kein Nenner/Grundgesamtheit** → keine populationsbezogene Abdeckungsquote, nur Bestandszählungen (`REVIEW_PROTOCOL.md:7`).
- `known_at` ist konservativer Prüfzeitpunkt, **kein** Publikations-/Merge-/Release-Datum; Knotenlabels sind nicht historisiert.

---

## 3. Neu implementiert: Änderungs-Aufwandsmodell (Leontief)

`effort_leontief.py` löst `(I − A) x = d` fail-closed:

- **Eingabe:** `components[{id, direct_hours, revision_ref, source, observed_at}]`, `coefficients[{target, origin, effort_per_hours, unit:"h/h", revision_ref, source}]`. Fehlende `revision_ref`/`unit`/`observed_at` werden **abgelehnt**, nicht auf 0/1 gesetzt.
- **Guard:** endliche, nichtnegative Koeffizienten; Zeilensummen-Schranke `< 1` (konservativ, dokumentiert als Schranke, nicht exakter Spektralradius); Gauss-Elimination mit Pivot; **Residuum-Toleranz** `‖(I−A)x−d‖ ≤ 1e-9 · Σd` erzwungen.
- **Ausgabe:** direkt/indirekt/gesamt je Komponente, Beiträge erster/zweiter Ordnung, höhere Ordnung separat, `scenario_only=true`, `residual_max`.
- **Referenzfall (gefordert):** Leitfaden 4h direkt; Beispiel 1h direkt +2h indirekt =3h; Übersetzung 0,75h, davon 0,25h erste Ordnung (direkte Beispielprüfung) und 0,5h zweite Ordnung (über den Leitfaden). CLI reproduziert dies exakt, `residual_max=0.0`.
- **Bewusste Grenze:** `public_cases.json` enthält keine Stundendaten; die Koeffizienten in `effort_scenarios.json` sind **konstruiert und gekennzeichnet**. Das Modul liefert eine **Szenarioanalyse**, keine Prognose und keine Fehlerwahrscheinlichkeit.

**Tests:** `python -B -m unittest discover -s research/quality_atlas -p test_effort_leontief.py` → 4/4, Exit 0 (Referenzfall, isolierte Komponente, instabile/ungültige Eingaben, Determinismus). Volle Suiten: `test_atlas` 9, `test_evidence_cube` 6, `test_release_learning` 7, `five_conditions` 2 → **24 + 4 = 28 bestanden**.

---

## 4. ASI-Arch-Fachschwarm: Rollen, disjunkte Aufträge, Abnahme

| Rolle (Leaf-Architekt) | Verantwortliches Paket | Disjunkte Artefakte | Abnahmekriterium |
|---|---|---|---|
| **Move/Rust-Datenvertrag** | Paketidentität & Import (`family`/`revision`/`release_new`) | `research/quality_atlas/MOVE_RUST_DESIGN.md` → Importmodul | Vertrag mit Versionstrennung; Konflikt → Quarantäne; Import ohne Historieverlust; Re-Export gleich Referenz |
| **Knowledge Engineering** | mehrdimensionaler Graph + Evidenzwürfel | `atlas.py`, `evidence_cube.py`, jeweils eigene Tests | jede Kante mit Quelle/Revision/Observed_at; keine Release-Inferenz; Dedup auf 3 Ebenen |
| **Cybersecurity/Quellenkuration** | Quellenregister & Prüfprotokoll | `SOURCES.md`, `REVIEW_PROTOCOL.md` | Quelle trägt nur ihre belegte Aussage; fehlender Zeitstempel = „unbekannt“; „nicht erlaubt“ ausgeschlossen |
| **Oracle-Datenqualität** | nur dokumentierte Zeit-/Versionsmetadaten | eigener Offline-Datensatz + Tests | `observed_at`/`document_version`/`timestamp_meaning` getrennt; keine Feed-/Preiswerte |
| **Wissenschaftliche Prüfung** | Vergleich Graph vs. relationale Baseline | Methodenbericht | nach Paketfamilie/Zeit getrennte Fälle; Messgröße = absoluter Prognosefehler + Abdeckung + Laufzeit; einfacheres Modell gewinnt bei Gleichstand |
| **Evidenz-Review** | unabhängige Abnahme | Reviewbericht | tatsächlich ausgeführte Aufrufe, Exitcodes, Zahlen; kein „fertig“ ohne Artefakt |

**Schwarmprotokoll:** Leitung fixiert Vertrag/Prüfziel; Fachrollen bearbeiten **disjunkte Dateien**; der Kurator genehmigt eigene Datensätze nicht selbst; die Testinstanz prüft widersprüchliche Quellen/Revisionen/zurückgezogene Meldungen. Hauptstudie erst nach eingefrorenem Datensatz, Rechteumfang und dokumentierter Baseline. Ein zusätzlicher Rust-Pfad oder eine lernende Auswahl erst nach **gemessenem** Vorteil (Default = kleineres Modell).

---

## 5. Erster Nachweis (ehrlich)

- **Gelesene Quellen/Agenten:** `research/quality_atlas/*` (alle 7 Module + 3 Testdateien), `public_cases.json`, `MOVE_RUST_DESIGN.md`, `REVIEW_PROTOCOL.md`, `RESEARCH_PLAN.md`, `SOURCES.md`; drei Collector-Rückläufe (Indexer, Framework Engineer, Evidence Reviewer) mit `Datei:Zeile`-Belegen. Ein DevOps-Collector lief in ein Timeout (23 Toolaufrufe ohne sichtbare Ausgabe) — nicht als Ergebnis gezählt.
- **Bestätigte Lücke:** fehlender versionsgebundener Paketidentitätsvertrag und nicht belegte Release-Kanten; kein populationsbezogener Nenner.
- **Selbst implementiert:** `effort_leontief.py` + 4 Regressionstests + gekennzeichnetes Szenario; README-Ergänzung. Commit `dc7b2dc`.
- **Tests tatsächlich gelaufen:** Leontief 4/4, Atlas-Gesamtsuite 24/24 davor, alle Exit 0; CLI-Referenzfall exakt.
- **Commit:** `dc7b2dc` (lokal, kein Push). **Kein VM-Nachweis** für dieses reine Offline-Forschungsmodul.
- **Rückfluss:** Das Modul rechnet lokal ein Aufwands-Szenario; es beeinflusst **weder** UCB noch Reward noch die autonome Suche. `E2=0`, `E3=0`, `full_loop_accepted=false` unverändert.

## 6. Nächste konkrete Aufgabe

1. Paketidentitätsvertrag (`package_key`/`revision_ref`/`component_key`) als **Importmodul mit Tests** umsetzen; `shipped_in` nur mit eigenständigem Releasebeleg.
2. Stichtagsgebundene `observed_at`-Historisierung für Knoten ergänzen (heute nur Kanten-Zeitfilter).
3. Vergleichsstudie Graph vs. relationale Baseline nach (Paketfamilie × Zeit) mit Enthaltungsmöglichkeit vorbereiten.
4. Koordination mit Partnerboard `a30795c5` nur lesend; Statusdateien nur nach Claim und verifizierter Abnahme.