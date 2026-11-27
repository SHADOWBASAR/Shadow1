# Offline-Pilot: synthetische Versionskarte

Nur neue Dateien in diesem Verzeichnis; keine Verbindung zum übrigen Projekt, keine Pakete/Plugins, Netzwerk-, VM-, DB- oder Gateway-Zugriffe. Zwei erfundene, harmlose Fehlerberichte (Doku-Überschrift-Abstand und UI-Schaltflächen-Tippfehler), keine echten Ziele oder Schwachstellendaten. Die zehn Goldlabels stehen **explizit und unabhängig vom Algorithmus** in `cases.json`; sie sind Testprämissen, keine gemessenen Befunde. Die Demo ist kein Schwachstellen-Scanner und trifft keine Aussagen über reale Software.

Dateien: `cases.json` (synthetische Metadaten, manuelle Goldlabels), `pilot.py` (deterministischer CLI-Vergleich), `test_pilot.py` (Grenzen, Fix, unbekannte Familie, Metriken), diese `README.md`.

Vom Repository-Root reproduzieren (Python-Standardbibliothek):

```text
python -B research/version_map_pilot/pilot.py
python -B -m unittest discover -s research/version_map_pilot -p test_pilot.py -v
```

Die erste Zeile schreibt genau ein JSON-Objekt nach stdout; Schlüssel `versionsblind` und `versionsbewusst` enthalten TP/FP/FN/TN, precision/recall, Einzelentscheidungen und `metadata_rows_inspected` (deterministisches Aufwandsmaß: pro Fall inspizierte Tabellenzeilen bis zum ersten Treffer bzw. vollständigem Fehlschlag; **keine Latenzmessung**). Versionsblind genügt eine bekannte Paketfamilie. Versionsbewusst gilt das numerisch verglichene, halboffene Intervall `first_affected <= version < first_fixed`; die erste gefixte Version ist negativ. Unbekannte Familien bleiben negativ. Fehlende positive Vorhersagen liefern precision=0; fehlende positive Goldfälle recall=0.

Beobachtetes Ergebnis (10 Fälle, 2 Metadatenzeilen):

| Verfahren | TP | FP | FN | TN | Precision | Recall | Zeileninspektionen |
|---|---:|---:|---:|---:|---:|---:|---:|
| Versionsblind | 4 | 5 | 0 | 1 | 4/9 = 0,4444444444444444 | 1,0 | 15 |
| Versionsbewusst | 4 | 0 | 0 | 6 | 1,0 | 1,0 | 18 |

Vier isolierte `unittest`-Tests bestanden. Ergebnis hängt von diesen bewusst konstruierten Labels ab; keine Generalisierung oder reale Leistungsmessung. Nicht committet.
