# VM-Abnahme: isolierter Forschungsatlas, 23.11.2026

**Geltungsbereich:** Nur `research/quality_atlas/`. Kein Rollout des SHADOW-Controllers, kein Anschluss an produktive Graphen, Solver, Framework-Orchestrierung oder externe Feeds. Die nachstehenden Linux-Ergebnisse stammen vom ausführenden VM-Operator; ein zweiter Prüfer führte den Windows-Referenzlauf unabhängig aus.

## Installation und Identität

- `shadow-control`, `europe-west3-a`, Projekt `shadow-511912`, Linux Python 3.12.3.
- Neuer Pfad `~/quality_atlas_20261123_v1` im Home des verwendeten VM-Kontos. Angelegt 01:44:16 UTC, letzter Readback 01:45:43 UTC.
- 15 direkte reguläre Dateien, 80.787 Bytes. Keine Links/Caches. Verzeichnis 0700, Dateien 0600. SHA-256 des sortierten Dateimanifests lokal und remote: `b6f95782e58bf3c6624fdaea9ddc9d81e009dd316fc43a538bf8109a056f6daa`.
- Das Verzeichnis war lokal ungetrackt; der Checkout-HEAD `a87fc4d` allein identifiziert den Atlas daher nicht. Maßgeblich ist der Dateihashvergleich.

## Reproduktion auf der VM, unter dem Installationskonto

```sh
cd ~/quality_atlas_20261123_v1
python3 -B -m unittest discover -s . -v
python3 -B five_conditions.py --test
python3 -B five_conditions.py
python3 -B evidence_cube.py public_cases.json --as-of 2026-11-23
```

Linux und unabhängige lokale Referenz: 22/22 Atlas-Tests und 2/2 Designprüfungen bestanden. Der Graph enthält 4 reale Dokumentationsänderungen, 4 redaktionelle Problembeschreibungen, 4 Komponenten und 8 belegte Beziehungen. Keine Releasezuordnung. Die Quelle ist jeweils der öffentliche PR; Datum der Quellenprüfung nicht mit Merge/Release gleichsetzen. Oracle-Quellen sind Dokumentation, keine Preismessungen.

## Modell-Readback

| Bedingung (gleiche 40 synthetische Fälle pro Bedingung) | Brier gleich | Brier adaptiv |
|---|---:|---:|
| Stabil / kurz | 0,25000 | 0,03406 |
| Stabil / lang | 0,25000 | 0,07605 |
| Quellenwechsel / kurz | 0,25000 | 0,28771 |
| Quellenwechsel / lang | 0,25000 | 0,42045 |
| Identische Kanäle | 0,25000 | 0,25000 |

Niedriger ist besser. Linux reproduziert die lokalen Ergebnisse; daraus folgt keine Prognosegüte an realen Releases. Kein Training oder Umschalten der produktiven Steuerung.

## Abhängigkeiten und Grenzen

Atlas: Standardbibliothek, keine externe Paketinstallation. FastAPI ist eine deklarierte Abhängigkeit der separaten ADK-App, SciPy keine nachgewiesene Atlas-Anforderung. Frühere produktive VM-Tests und der PKG-24-Healthbericht haben einen anderen Umfang. Hier wurden keine produktiven Umgebungen repariert oder neu geprüft, keine Dienste gestartet und keine Graphdaten geschrieben. Kein neuer E2/E3-Nachweis.
