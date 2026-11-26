# Antigravity-Übergabe: nächste offene Systemverbindungen (22.11.2026)

**Keine eigenständige Dispatch-Liste.** Maßgeblich: `docs/00-EDITOR-HANDOFF.md#current-dispatch`, `docs/coordination.json#/current_execution`, `docs/progress.json`, `docs/00-MASTER-ARCHITECTURE-PLAN.md` §49 und `implementation_plan.md#restoration-evidence-contract`. Dieser Text ist eine quellengebundene, begrenzte Übergabe – nicht das Ergebnis einer vollständigen Lektüre aller rund 590 KB Master und 699 KB Plan. Die dortigen Rollen- und Schutzverträge bleiben maßgeblich.

## Vorher erledigt – nicht erneut starten

- Blindreview auf `846546c`: vier lokale Gegenbeispiele; Quellen `docs/reports/pkg20-blind-verification-20261122.md` und `docs/reports/2026-11-22-consumer-gap-execution-plan.md`. Diese Dokumente sind **datierte Befunde**, nicht aktuelle Ausführungsbefehle.
- `PKG-21` ist inzwischen auf `shadow-control` als Live-Canary dokumentiert (`e9aabd4`, Board `#286`, Statuscommit `7ffc45a`). Blindreview-Fälle #1–#3 wurden nach aktuellem Dispatch geschlossen. Vor einer neuen Bearbeitung jedes alten Symptoms Revision, Test und tatsächlichen Consumer erneut gegenlesen; keine vier Fixpakete blind duplizieren.
- DEFREF `8f57fd2`: 5 synthetische Python-Tests auf VM, 4 lokale Rust/TCP-Tests; kein Beleg für produktiven gRPC-/Gedächtnis-Roundtrip. Statuswerte `E2=0`, `E3=0`, `full_loop_accepted=false` nicht künstlich ändern.
- `PKG-19`: Bericht `#268` mit 13/13 statischen Werkzeugaufrufen, 9/13 Move-Builds und 6/13 Movy-Static-Analysis. Werkzeuge, Build und validierte Wirkung sind verschiedene Evidenzklassen.

## Offene, im aktuellen Dispatch konkret benannte Arbeit

1. **Movy Static Analysis / Abhängigkeiten:** Nach PKG-19 bei 6/13; PKG-21 hat bereits einen Fallback geändert. Framework-Owner prüft den nächsten tatsächlichen Teststand *ohne* Live-Zielkampagne: genaue Toolchain-/Dependency-Fehler und `GlobalEnv`-Auflösung an bereits vorhandenen autorisierten Paket-Fixtures. Ein fehlender Build bleibt „nicht geprüft“, nicht „sicher“.
2. **Ops-Telemetrie:** `otelopscol` wurde im PKG-19-Bericht mit hoher CPU gemeldet; PKG-21 enthält eine Ops-Agent-Konfigurationsänderung. Ops-Owner misst nach dem Canary einen begrenzten Vorher-/Nachher-Zeitraum samt Prozessorlast, Neustartzahl und Pipeline-Freshness; HTTP 200 beweist nur Erreichbarkeit. Keine Konfigurationsänderung ohne aktuellen Writer-Claim.
3. **CPG-/BQ-Vektorpfad:** PKG-21 hat einen 64-dimensionalen BQ/Korpus-Vektorbankpfad hinzugefügt. Knowledge-Owner prüft einen datierten, möglichst lesenden Cycle-1-Readback (`CpgVectorNode`, `bq_vec`) gegen identische Revision, Digest und tatsächlichen Caller. Definition oder Dateizahl ist kein Nutzungsbeleg. Produktive Stores nicht kopieren, leeren oder auf Verdacht neu aufbauen.
4. **Weitere Komponenten:** Für 28 gebundene Crates und `pub mod monitor;` gilt Erhaltungsschutz. Ob eine Crate über einen realen Caller und Readback wirksam ist, muss gezielt geprüft werden; Linkerbindung allein beweist es nicht. Kognitive Python-Rollen, Rust/Movy-Ausführung, Kùzu/Neo4j/Graphnosis/Sophia/Cognee/PUMA sowie Tool-, Strategie- und native Scheduler bleiben getrennte Ebenen.

## Korrekte Mathematik statt Raumvermischung

- `16³ = 4.096`: geordnetes 4D-Achsen-/Rollenmodell. `C(30,3) = 4.060`: ungeordnete Defekt-Tripel; im separaten Export liegt ein Fokus-Subset `96+300+400 = 796`. Beides nicht gleichsetzen.
- `12.458 × 30 = 373.740`: materialisierter Funktions-/Defekt-Katalog, **kein** Zähler ausgeführter Missionen oder verifizierter Funde. `737.280 = 4.096 × 180` ist im geprüften Bestand eine Modellprojektion.
- Markov-, Bayes- und UCB-Formeln sind nur bei konkretem Caller, Inputs, Counter-/Reward-Readback und datierter Kalibrierung eine Aussage über Betrieb. Ein berechneter Posterior `0,934615…` aus fest angenommenen Prior/TPR/FPR ist keine gemessene Präzision. Python und Rust nicht ohne Nachweis als identischen Scheduler behandeln.

## Host- und Speichervertrag

Historische Quellen: Jetson-Kùzu = Tier-1-/Edge-Cache mit eigenem Delta-Log; VM-Kùzu-L2 und `kuzu_cpg.db` sind andere Stores; PC-Neo4j = L3-Code-/Objekt-/Evidenzgraph; Sophia SQLite = episodischer Recall. Die historische Jetson-Sicherung (95/95 geprüfte Dateien am 18.11.) und PC/VM-Graphzahlen sind **keine** heutige Replikations- oder Live-Readback-Abnahme. Aktivierung benötigt je Host Identität, laufenden Writer, Store-Revision und unabhängigen Leser. Kein pauschaler Cross-Host-Sync.

## Wiederverwendbarer, **nicht automatisch auszuführender** Fachauftrag

```text
Rolle: <Framework | Knowledge | Ops | unabhängiger Reviewer>.
Lies zuerst current_execution, Claims, den relevanten Master-§49-Teil und den neuesten PKG-21-Abnahmebeleg (#286/7ffc45a). Wähle genau einen noch offenen Punkt 1–3 oben; gib Capability, exklusiven Owner, Revision, Pfade/Store, Caller/Input/Output, sichere Positiv- und Negativfixture, Testkommando, Exitcode, Rückweg und Restlücke an. Übernimm keine bereits geschlossenen PKG-20-/PKG-21-Fixes. Produktive VM-Builds/Deployments nur durch den einen bestätigten VM-Writer mit Backup und Readback; Reviewer verändert nicht den abgenommenen Produktivcode. Trenne lokal, VM, installiert, laufend und nach Neustart gelesen. Keine DB-Resets, Gateway-/ACL-/Credential-Änderungen, Mainnet-TX oder behauptete Findings ohne E1/E2/E3-Beleg. Gib den Bericht im bestehenden Kommunikationskanal an den Coordinator zurück.
```

**Abschlussbedingung:** Für den gewählten Punkt muss ein tatsächlicher Consumer mit revisionsgebundenem Output und Readback nachgewiesen sein; andernfalls ist das Ergebnis offen/blocked, nicht „voll aktiviert“. Diese Übergabe ersetzt keine unabhängige Prüfung und setzt `full_loop_accepted` oder E3 nicht auf Erfolg.
