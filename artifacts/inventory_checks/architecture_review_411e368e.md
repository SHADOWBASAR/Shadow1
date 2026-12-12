# Gesamtprüfung: Planstand, Generationsbindung und unabhängige Ergebnisbewertung

Desktop-Referenz `411e368ee5f66bfde99aae1292d4539727d29d59`. Zwei getrennte Leseprüfungen (Planinventar, Evidenzprüfung); Rust-Leser und gemeinsame lokale Tests im Hauptlauf geprüft. Kein Deployment, keine aktive Zielprüfung. Erkenntnisse aus früherem Jetson-/VM-Readback sind nicht als neue Laufmessung zu zählen.

| Abschnitt | Geprüfter Umfang | Grenze / Entscheidung |
|---|---|---|
| Dokumente | Hauptplan 4.615 Zeilen, vorheriger Diagrammabgleich 17/17; sechs CAPs plus Index, 17 nummerierte Stages plus Ergänzung und Index; insgesamt 66 getrackte Markdown unter docs/plans | Paketnummern im Archiv sind keine laufenden Aufträge. CAP32/34/35 und Stage-Index enthalten parallele uncommittete Änderungen. |
| Navigation | Stage-Index nennt 74–78, Detailkopf Stage 17 nennt 74, Sections-Index nennt Stufen 1–16, Coordination verweist auf 73 | Releasebezogene Quellverweise mit Commit/Datum; Historie erhalten, keinen Status aus Überschrift oder jüngstem Commit ableiten. |
| Graph und Modell | Früherer Jetson-Receipt zu acht Operatoren, 29.196 Knoten, 112.182 Nichtnullwerte | Gemeinsam gerechnet; strukturelles Proxylabel ist kein unabhängiger Defektnachweis. Graph-ID, Operatorversion und Artefaktbytes separat identifizieren. |
| Rust | main.rs:7688 ruft generischen Leser; mission_filter.rs:2376 übergibt None/None | Generationsprüfung verfügbar, aber hier wird keine *vorgegebene* Generation verlangt. Kein Nachweis, dass jeder technisch gültige Input fachlich aktuell ist. |
| Evaluierung | release_learning.py:79–95 schließt zukünftige Labels aus der Gewichtsanpassung aus. RELEASE_LEARNING_RESULT.md:3–11 dokumentiert 24 konstruierte Fälle | Auch Eingangssignale benötigen einen historischen Wissensstichtag. Kein Beleg für unabhängige Releaseerfolge. |
| Betrieb | Lokal 20 Tests + 8 Subtests erfolgreich; unabhängiger Lauf 10 Release-Learning-Tests (überlappend) | Kein neuer Rust-Build, GPU-Lauf, Cloud-CI- oder Produktionsnachweis. |

## Abnahme in drei unabhängigen Schritten
1. Datenlieferung: Generation, Revision, Stichtag, Schema und Datei-Digests verbinden. Doppelte, verspätete oder gemischte Lieferung getrennt ausweisen. Ein Leser quittiert konkret verwendete Bytes; eine Trace-ID allein ist kein Inhaltsnachweis.
2. Regressionsbetrieb: festgelegte Pflichtprüfungen laufen auch bei fehlender GPU. Pflicht- und optionale Tests, ungetestet, Timeout und reproduzierte Beobachtung sind unterscheidbar. Historischer Bytecode-/Fork-Pfad bleibt Vergleichsbasis; nichts wird als Fund gewertet, nur weil es einen hohen Score hat.
3. Wissenschaftlicher Nutzen: Kohorte abgeschlossener, freigegebener Regressionen vorab fixieren, nach Zeit und Paketfamilie trennen, auf dieselben Eingangsdaten und dasselbe Budget begrenzen. Positive und korrigierte/negative Fälle aus unabhängigen Quellen, plus Enthaltungen. Erst nach den Prognosen öffnen. Messen: erkannte bekannte Regressionen, Fehlalarme, Reviewzeit, Rechenkosten sowie Ende-zu-Ende-Latenz. Feedback kann geprüft in eine neue Offline-Modellversion eingehen; keine unmittelbare Selbstbestätigung.

Methodische Referenzen (extern, keine SHADOW-Betriebsevidenz): https://scikit-learn.org/stable/common_pitfalls.html#data-leakage und https://opentelemetry.io/docs/concepts/signals/traces/ .
