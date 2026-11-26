# Verzögerte Rückmeldung bei Release-Prognosen

Offline-Experiment mit 24 konstruierten Dokumentationsfällen, nicht mit 24 beobachteten Releases. Drei vorgegebene Prognosen je Fall (Planung, Review, Publikationsvorschau). Vergleich: gleichgewichtetes Mittel vs. Hedge mit kumulierten quadratischen Verlusten; nur Ergebnisse mit `label_time < t` sind zum Prognosezeitpunkt zugelassen. Keine Optimierung anhand der Ergebnisse. „Phase“ meint hier einen zeitlichen Abschnitt wechselnder Quellenqualität, keine physikalische Schwingung.

| Zeitabschnitt | Gleichgewichtet, Brier | Adaptiv, Brier |
|---|---:|---:|
| Ticks 1–12 | 0,20377 | 0,15101 |
| Ticks 13–24 | 0,26721 | 0,50153 |
| Gesamt | 0,23549 | 0,32627 |

Kleiner ist besser. Der spätere Fehleranstieg ist mit wechselnder Quellenqualität und verzögerter Rückmeldung vereinbar; deren einzelne Beiträge sind nicht isoliert. Keine Kalibrierungs-, Kausalitäts- oder Überlegenheitsaussage über reale Releases. Für den nächsten Versuch: vorab fixierte Ereignisse und Horizonte, unveränderliche Vorhersagen, historische Basisrate und Gleichgewichtung, getrennte Zeitblöcke/Releases, echte positive und negative Outcomes. Für Weltspitze wäre ein externer reproduzierbarer Vergleich nötig.

Reproduktion ab Repo-Wurzel:

```text
python -B research/quality_atlas/release_learning.py research/quality_atlas/release_scenarios.json
python -B -m unittest discover -s research/quality_atlas
```
