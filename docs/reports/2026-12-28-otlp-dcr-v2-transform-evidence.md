# OTLP DCR-v2 Transformfehler — Beweismatrix und Rollback (2026-12-28)

**Status:** HTTP 204 wird von der authentifizierten Azure-Ingestion akzeptiert, aber jede Zeile wird durch einen KQL-Transformationsfehler verworfen. ShadowAcceptance_CL bleibt ohne Datensatz. DCRLogErrors bleibt auch bei nachweislich unmuteten Fehlern leer. E2=0, E3=0, full_loop_accepted=false.

## Ressourcen
- DCE dce-shadow-hk-obqlgs7bi4sf2
- DCR-v2 otlp-acceptance-dcr-v2, immutableId dcr-108ee57da0314debb4c5c03200b32ed5
- LAW log-shadow-hk-obqlgs7bi4sf2, Tabelle ShadowAcceptance_CL
- Diagnose-Setting dcrlogerrors-dcr-v2-to-law mit Kategorie LogErrors ist deployed und readback-verifiziert.
- Testtabelle ShadowAcceptanceTest_CL mit identischem 14-Spalten-Schema wurde als Isolationsartefakt erstellt und bleibt erhalten (F-28).

## Beweismatrix
| # | Zeit UTC | Payload/Transform | Ergebnis |
|---|---|---|---|
| 1 | 20:32:54 | alle 18 Felder, project-away | HTTP 204, Transformfehler 20:34, LAW 0 |
| 2 | 20:46:21 | alle 18 Felder, 14er-typisierte Projektion | HTTP 204, Transformfehler 20:47, LAW 0 |
| 3 | 20:54:19 | alle 18 Felder, Diagnose aktiv | HTTP 204, Transformfehler 20:56, LAW 0 |
| 4 | 21:02:29 | alle 18 Felder, neue unmutete Stunde | HTTP 204, Transformfehler 21:03, LAW 0, DCRLogErrors leer |
| 5 | 21:05:55 | ohne TimeGenerated | HTTP 204, Transformfehler 21:07, LAW 0 |
| 6 | 21:13:47 | ohne TimeGenerated und ohne Null-Felder | HTTP 204, Transformfehler 21:15, LAW 0 |
| 7 | 21:21:06 | ohne TimeGenerated/Null-Felder, neue ShadowAcceptanceTest_CL als Output | HTTP 204, Transformfehler 21:22, LAW 0 |

## Bewiesene Ausschluesse
- DCE↔DCR-Assoziation: durch v2 mit dataCollectionEndpointId ab Erstellung behoben (403→204).
- Transform-Syntax: sowohl project-away als auch explizite 14-Spalten-Typprojektion schlagen fehl.
- TimeGenerated im Payload: nicht die Ursache.
- Explizite Null-Werte im Payload: nicht die Ursache.
- Ziel-Tabellenschema: auch eine frisch erstellte, schema-identische Tabelle schlaegt fehl.

## Verbleibende Einordnung
Der Fehler liegt plattformseitig in der DCR-/Transform-Verarbeitung dieser Konstellation (Stream-Deklaration ↔ Transform ↔ Destination), nicht im Exporter, Payload oder Tabellenschema. Auch DCRLogErrors persistiert den nachweislich unmuteten Fehler nicht; die Metrik TransformationErrors_Count ist die verlaessliche Beweisquelle.

## Rollback
Der Test-OutputStream wurde nach dem Tabellenexperiment per What-if und Deployment auf Custom-ShadowAcceptance_CL zurueckgesetzt und read-only bestaetigt. dataCollectionEndpointId, immutableId und 14er-Transform bleiben unveraendert. Keine weiteren Exporte; VM2 wurde nie ausgefuehrt.

## Naechster Schritt
Azure-Support-Ticket mit dieser Matrix, DCR-/LAW-Konfiguration und der Frage nach der exakten Transformfehlerursache sowie warum DCRLogErrors auch unmutete Fehler nicht persistiert. Keine weiteren Datenformat- oder Tabellenexperimente ohne neue Plattforminformationen.
