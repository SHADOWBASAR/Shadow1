# SHADOW — Funktionsvergleich historisch / aktuell

## 1. Verfahren und Grenzen

Der frühere Worktree-Index ist unverändert archiviert. Jede darin genannte Modul-/Dateiposition wurde mit dem aktuellen Checkout verglichen; Dateihashes und historische Funktionsbeschreibungen stehen in `function-reconciliation.json`. Vorhandensein bedeutet weder funktionale Gleichwertigkeit noch laufenden Betrieb. Fehlende Pfade bedeuten zunächst einen offenen Zuordnungsfall, nicht bewiesenen Funktionsverlust. Uncommittete Dateien sind über ihren Hash kenntlich; der Referenzcommit allein beschreibt sie nicht.

## 2. Fachliche Entscheidungen und Abnahmen

| Bereich | Historischer Anspruch | Aktueller Nachweis / offene Arbeit |
|---|---|---|
| Belobog / Movy | Gemeinsame Runner und vier PropertySpec-Artefakte | Belobog inaktiv; Movy und sieben Artefaktarten im Zielvertrag. Alle realen Aufrufe und Ausgaben separat prüfen. |
| Rust-Struktur | Controller und wechselnde Crate-Zählungen | 35 Paketmanifeste in Root-, Controller- und Adapterbereichen; externe Framework-Repositories separat. CI grün ersetzt keinen Test jeder Funktion. |
| PARALLAX | Native Forks, feste Ports und Checkpoints | Binary-/State-Nachweise vorhanden; nativer Listener und echter Replay offen. Historischer Shim und Stub sind kein Ersatz. |
| Solver | Z3/cvc5 und 256-Bit-Arithmetik | CLI-Verfügbarkeit und echte Pfadinversion getrennt prüfen; Modell in Seed und Replay rückübersetzen. |
| Kuzu / Graphen | CPG, vier Maps, Multi-Hop, Performancewerte | Vier Ausgabeformen getrennt von Datenmodellen; Roundtrip und Benchmark fehlen als vollständige aktuelle Abnahme. |
| Sophia / Cognee | Persistenter kognitiver Regelkreis | Schutz vor implizitem Reset/Schema-DROP geprüft; echte Erfahrung → neue Auswahl end-to-end nachweisen. |
| Mathematik | 4D/5D, UCB, Markov, Pareto, Zeitfenster | 4D-Fachdimensionen gegen drei Code-Bins abgleichen; U256, QF_BV, kausale Tiers, Multi-Hop und Zeitmodelle einzeln evaluieren. |
| Cloudwissen | Frühere Projekte als Primary/Fallback | Fatma als Quelle, Protonmail511912 als Datenziel, Ersin als geplante Runtime. Historische Datenreferenzen nicht blind umschreiben. |
| Findings / Telemetrie | DONE, 56 Findings, feste Konfidenzen | Keine aktuelle Zertifizierung ohne Gate A/B/D/C, unabhängige Zeugen, Replay und Messdaten. |

## 3. Arbeitsreihenfolge

Die sechs fehlenden Pfade sind konkret zugeordnet: `belobog_runner.rs`, `external_frameworks/belobog` und `adapters/belobog` bleiben gemäß Zero-Belobog historisch. `framework_adapters.rs` (u.a. `normalize_output`) und `crates/property-backends/src/vm_cascade.rs` (`execute_cascade`) sind heutige Prüfeinstiege, keine bereits bewiesenen gleichwertigen Runner. Die drei Dokumente `OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md`, `25_DEFINITIVE_OMNI_DIMENSIONAL_HYPER_VERIFICATION_REPORT.md` und `26_DEEP_OMNI_DIMENSIONAL_ZERO_DAYS_VERIFICATION_REPORT.md` fehlen im Arbeitsverzeichnis, sind aber im Referenzcommit vorhanden. Sie sind daher nicht aus Git verloren. Bestehende lokale Löschungen werden nicht ungefragt rückgängig gemacht.

W6 synchronisiert Status und Cloud-CI. W3 verfolgt Framework-Aufrufe bis zum tatsächlichen Prozess und Output. W4 prüft Speicher-Roundtrips und gemeinsame KnowledgeRevision. W5 prüft Modellannahmen und Nutzen gegen feste Baseline. W2 bereitet die Cloudworker vor; produktive Aktivierung hängt an W1 und Runtime-Abnahme. Offline-Verträge und Tests müssen nicht auf die Migration warten.

Für jede offene Funktion wird ein Ergebnis ergänzt: erhalten, ersetzt (mit Nachfolger), fehlend oder ungeklärt; dazu Commit/Dateihash, Testkommando, Lauf-URL und verantwortliche Aufgabe. Automatische Gleichwertigkeitsbehauptungen sind ausgeschlossen.


## 4. Aufrufkettenprüfung und erste Korrektur

Am Codecommit e4997f8 wurde der Prover-Fallback korrigiert: kein erfundenes Gegenbeispiel bei fehlendem Binary, kein Beweis bei unknown/Fehler/mehrdeutiger Ausgabe. Konfigurierter Z3-Pfad, Timeout und getrennte temporäre Eingaben werden berücksichtigt. [Cloud-CI43454181240](https://github.com/SHADOWBASAR/Shadow1/actions/runs/43454181240) bestätigt vier erfolgreiche Jobs einschließlich sechs Controller-Regressionen.

Die weiterverfolgten Aufrufketten stehen in function-reconciliation.json unter call_chain_audit. Offene Integrationslücken: PARALLAX erzeugt Checkpoint-/Replaydaten synthetisch; simulate_transaction_grpc ignoriert den Endpoint; der Synthesize-Befehl übergibt Move-Text an den SMT-Einstieg und benötigt einen echten Spec-Package-Compiler; Sophia-/Cognee-Bezeichnungen im Controller beweisen keine persistente Anbindung. Diese Fähigkeiten sind weder gelöscht noch als funktionierend freigegeben.
