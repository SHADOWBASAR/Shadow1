# Sui-Qualitätsatlas: Berichte, Änderungen, Komponenten und Releases

Lokales Forschungswerkzeug mit Python-Standardbibliothek. Der Bestand enthält vier redaktionell erfasste Dokumentationskorrekturen aus MystenLabs/sui und MystenLabs/move-book, keine synthetischen Fälle und keine neuen Sicherheitsbefunde. Die Problemknoten sind Zusammenfassungen der PRs, keine separaten GitHub-Issues. Quelle und Datum stehen an jeder Beziehung in `public_cases.json`.

## Reproduzieren (Repo-Wurzel)

```text
python -B research/quality_atlas/atlas.py research/quality_atlas/public_cases.json --about move-book-pr-153
python -B research/quality_atlas/atlas.py research/quality_atlas/public_cases.json --as-of 2026-11-23
python -B -m unittest discover -s research/quality_atlas -p test_atlas.py -v
```

```text
python -B research/quality_atlas/effort_leontief.py research/quality_atlas/effort_scenarios.json
```

`effort_leontief.py` löst das Aufwands-Szenario `(I - A) x = d`: `d` sind direkt belegte Review-Stunden je Komponente, `A[i][j]` ist "Review-Stunden in Komponente i pro direkter Review-Stunde in Komponente j" (Feld `effort_per_hours`, Einheit `h/h`, Revision und Quelle je Koeffizient). Ausgegeben werden direkt/indirekt/gesamt sowie Beiträge erster und zweiter Ordnung, die Zeilensummen-Schranke für den Spektralradius und der Residuum-Höchstwert. Das Modul weist das Ergebnis ausdrücklich als Szenario aus (`scenario_only`), nie als Fehlerwahrscheinlichkeit oder Befund; das Eingabeschema lässt `revision_ref`, `observed_at` und `unit` nicht weg. `public_cases.json` enthält selbst keine Aufwandsstunden oder Koeffizienten; die Werte in `effort_scenarios.json` sind konstruiert.

`--about` liefert alle über explizite Beziehungen verbundenen Knoten, nicht nur unmittelbare Nachbarn. Die Richtung und Bedeutung jeder Kante bleiben erhalten. `--as-of` schließt spätere Kanten **vor** der Traversierung aus. `known_at` bezeichnet hier konservativ den Tag der Quellenprüfung, nicht das PR-Erstellungsdatum oder den Liefertermin. Die heutige PR-Fassung ist kein archivierter Beleg ihres früheren Inhalts. Statische Labels haben keine eigene Versionshistorie. Ein leeres Ergebnis bedeutet nur: im kuratierten Bestand bis dahin kein Beleg.

## Bestand und Interpretation

| Quelle | Dokumentierter Gegenstand |
|---|---|
| [sui #27375](https://github.com/MystenLabs/sui/pull/27375) | Datumsangabe im JSON-RPC-Migrationsplan |
| [sui #26209](https://github.com/MystenLabs/sui/pull/26209) | Formulierungen und Beispielreferenzen in der Digital-Assets-Dokumentation |
| [move-book #153](https://github.com/MystenLabs/move-book/pull/153) | Unterschiedlicher Funktionsname in Erklärung und Beispiel |
| [move-book #210](https://github.com/MystenLabs/move-book/pull/210) | Grammatik und Überschriften im Grundlagenkapitel |

Vier Änderungen, vier Problemzusammenfassungen, vier Komponenten, acht belegte Beziehungen. `addresses` verbindet Änderung und Problem, `touches` Änderung und Komponente. `shipped_in` ist nur bei explizitem Releasebeleg zulässig; für diese vier Fälle ist kein solcher Nachweis erfasst. Die Zuordnung zu einem gemeinsamen Thema, ein gemeinsames Verzeichnis oder ein Merge beweist weder Ursache noch Auslieferung. Der lokale Validator prüft die Struktur und gültige Quellen-URLs; er beurteilt nicht automatisch, ob ein Text die Aussage tatsächlich stützt.

## Weitere Berichte aufnehmen

Stabile ID, Typ (`issue`, `change`, `component`, `release`) und kurzen faktischen Text als Knoten ergänzen. Beziehungen ausschließlich mit Primärquelle und Beobachtungsdatum erfassen; anschließend die CLI auf der Datei laufen lassen. Wiederverwendete Komponenten müssen dieselbe ID haben, sonst bleiben die Teilgraphen getrennt. Keine automatische Suche, kein Datenabruf während einer Abfrage und keine Abdeckung der ganzen Sui-Chain. Der Atlas misst keine Fehlerhäufigkeit, Vorhersagegüte oder Entdeckungsrate.
