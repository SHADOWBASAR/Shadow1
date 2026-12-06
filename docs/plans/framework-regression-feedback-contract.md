# Frameworks, Leontief und Überwachung: Vertrag für KI-Editoren

Entwurf für die Regression eigener oder ausdrücklich freigegebener Paketrevisionen. Kein automatisch aktivierter Dispatcher. [Architekturentscheidung](architecture-source-to-reader-20261206.md) · [Graphrollen](sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md) · [Mathematik](sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md).

## Von einem Symbol zu einer überprüfbaren Fähigkeit

Nicht jede interne Funktion ist eine aufrufbare Fähigkeit. Für jede freigegebene Adapteroperation eine Zeile führen: `capability_id`, verantwortlicher Adapter, Toolversion/Binärhash, unterstützte Eingabeschemata, zulässiger Trigger, Budget, Ergebnis-Schema, Artefaktleser, Status und letzter belegter Test. Status getrennt halten: gefunden / gebaut / mit Fixture geprüft / auf diesem Host gelaufen / vom fachlichen Leser bestätigt. Unbekannte Operationen nicht dynamisch aus einem AST aktivieren.

| Familie | Zulässiger Anlass und Eingabe | Output und Nicht-Erfolg |
|---|---|---|
| Compiler/Parser/Revela | Änderung an einer freigegebenen Revision; gepinnte Quellen bzw. Bytecode mit Digest und Compiler-Version | Diagnostik, Symbol-/Strukturartefakt; nicht auflösbare Symbole bleiben unbekannt. |
| Skry/Knowdit | Review eines festgelegten Pakets oder einer Regeländerung; versioniertes Paket und Regelwerk | Regel-ID, Fundstelle, Herkunft und Berichts-Digest; Duplikat oder fehlende Zuordnung ist kein zweiter Beleg. |
| Movy/Belobog | Vorab registrierter Regressionstest mit Fixture, Invariante, Test-ID, Limit und Revisionsbezug | Tatsächlich geprüfte Assertions, Status, Trace-Digest und Ressourcen. Null geprüfte Assertions ist nicht bestanden; Laufzeitüberschreitung bleibt separat. |
| Sui-Prover/Z3/cvc5 | Geänderte Spezifikation oder festgelegter mathematischer Regressionstest | Property-ID, geprüfte Ziele, Toolstatus und Beleg; null Ziele, Timeout, `unknown` und fachliches Ergebnis nicht zusammenfassen. |
| Isolierte Simulation | Explizit benannter historischer Regressionsfall; versionierter Zustand und erwartetes Resultat | Beobachteter Zustand vor/nach, Kontrollvergleich und Digest; erreichbarer Dienst ist kein erfolgreich reproduzierter Test. |

## Rückmeldung ohne Zirkelschluss

1. **Request:** `request_id`, Commit, Paket-/Fixture-Digest, Property, Snapshot, Schema-Version, Budget und Auswahlgrund. Pflichtregressionen laufen unabhängig von Leontief. Optionale Regressionen sind vorab registriert; kein Modell erzeugt neue Zielrechte.
2. **Prognose:** vor Ausführung unveränderlich speichern: `prediction_id`, Stichtag, Operator-/Modellversion, Baseline und erwartete Beobachtung. Fehlender Modellstand verhindert keine Pflichtprüfung.
3. **Ergebnis:** `run_id`, Request, Tool-/Adapter-Version, Start/Ende, tatsächliche Eingabe-Digests, Exitcode **und** fachliches Urteil, auch Timeout/übersprungen/unbekannt. Wiederholungen mit derselben Run-ID idempotent, bewusste Wiederholung mit neuer Run-ID und Referenz zum Ursprung.
4. **Transport:** Manifest referenziert abgeschlossene Artefakte. Arrow File/Stream explizit unterscheiden; SBF und Arrow derselben Ausgabe als Generation veröffentlichen. Leser bestätigt gewählten Pfad und echte Datei-Prüfsumme, nicht nur Graph-ID. Doppelte oder verspätete Lieferung darf keine zweite Beobachtung erzeugen.
5. **Lernen:** erst ein später beobachtetes Regressionsergebnis mit identischem Kontext als Label verknüpfen. Fehlende oder veraltete Outcomes getrennt zählen. Vorschlag, Tool-Erfolg und bestätigte Wirkung sind drei verschiedene Ereignisse. Modellversionen gegen direkte und Ein-Schritt-Baselines auswerten; kein automatischer Produktivwechsel.

## Drei getrennte Prüfstellen

- **PR-CI/Sonar:** Quellrevision, Specs, Schemas, Build und Fixture-Tests. `.github/workflows/frameworks-smoke.yml` läuft auf GitHub-Runnern; kein VM-Beleg. Keine Produktionsschlüssel für fremden PR-Code.
- **Release-Abnahme (Vorschlag):** Ein vertrauenswürdiger, nur lesender Prüfer vergleicht nach freigegebenem Deployment installierten Digest, letzte abgeschlossene Generation, deren Alter, Zeilen, Guards und tatsächliche Leserquittung. Netzwerkfehler = unbekannt. PC als möglicher unabhängiger Leser eines exportierten Snapshots; erst Kapazität und bisherige Neo4j-Leser erheben, keinen Dienst dafür abschalten.
- **Laufender Betrieb:** Dienst verfügbar, Daten frisch und Ergebnis fachlich gültig separat alarmieren. Prometheus: Alter der letzten vollständigen Generation, Fehler nach Adapter/Status, Rückstand und Laufzeitverteilung. Keine Digest-, Modul- oder Run-ID als Metriklabel; Details in versionierten Belegen. Alarm bei ausbleibender Produktion (z. B. zwei erwartete Intervalle), falschem Backend oder Leser-Versatz; Entwarnung bei bestätigter Erholung. Ein reiner systemd-Watcher deckt nur die Verfügbarkeit ab.

## Aktualisierung und Abnahme

Bei Adapter-/CLI-, Schema- oder Parserwechsel: Fähigkeitseintrag und Positiv-/Negativtest im selben Review aktualisieren. Bei Graphwechsel: Writer, Filter, Generation und Leser erfassen; zehn Sichten erfordern nicht zehn synchrone Kopien. Neue Daten nur ergänzen, wenn Nutzungsrecht, Herkunft, Zeitbezug, fachlicher Leser und ein Vergleichsmaß dokumentiert sind. Keine Beschaffung allein aufgrund von Volumen.

Abnahmekette für den ersten Durchstich: bekannte harmlose Änderung → Pflichtregression auch ohne Modell → gespeicherte Vorhersage → beobachteter Test → identische Generation am Leser → spätere Bewertung. Gegenproben: doppelte Zustellung, altes SBF neben frischem Arrow, keine Assertions, fehlendes Label, nicht erreichbarer Jetson. Jeder Fall muss ohne Statushochrechnung enden. Diese Liste bezeichnet ausstehende Integrationsprüfungen, keine nachgewiesenen Produktionsfähigkeiten.
