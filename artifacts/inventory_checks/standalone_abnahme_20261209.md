# GCP-Standalone: Prüfung der Abnahmebehauptung, 09.12.2026

Vergleichsbasis: `c03d34e5`, zusätzlich uncommittierter Arbeitsbaum. Keine Änderung am gemeinsam bearbeiteten Masterplan.

- **Gastbetrieb, ca. 00:59 MEZ:** GCP meldete `shadow-spot-control` als `RUNNING`. Der Gast meldete 12 CPUs, 110 GiB RAM, davon 95 GiB verfügbar; Load Average 14.10 / 14.26 / 14.20. Das sind Betriebsdaten, kein Anwendungsnachweis.
- **Widerspruch:** `implementation_plan.md:4717` im Arbeitsbaum behauptet bestätigte GCP-Standalone-Parität. `docs/plans/stages/STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md:10` fordert je Gast einen eigenen Rechenpfad ohne Entwicklungsdienste. Der Plan-Verweis auf Board und Build ersetzt weder die Zuordnung der tatsächlich laufenden Binary noch einen protokollgültigen Endpunkt- und lokalen Regressionstest.
- **Quellenrollen:** `docs/plans/antigravity-20261124/README.md:7` kennzeichnet den Ordner als Archiv. CAP38/39 beschreiben einen Vier-Knoten-Verbund. Die 18 Mermaid-Blöcke im Arbeitsbaum-Masterplan und die 11 in den acht CAP32–39-Dateien (ohne Kopien) dokumentieren Architektur, keine Gastabnahme.
- **Befundstatus:** `docs/reports/2026-12-09-gcp-azure-framework-arrow-gap.md:29`: aktuelle E1-Zahl unbekannt, bestätigte E2/E3 im geprüften Bestand 0/0. Das ist kein Nachweis der Fehlerfreiheit. Keine Neueinstufung.

- **Release-Link:** `readlink -e /opt/shadow/current` auf dem Gast ergab `/srv/shadow/Shadow1_e75bc594` (Exit 0). Das identifiziert den Link, nicht die laufende Binary.
- **Lokale Manifest-Regression:** `tests/test_release_manifest.py`: 9 bestanden, 1 übersprungen, 15 Subtests bestanden (Exit 0). Kein Gast-Integrationstest.

**Urteil:** VM läuft. Standalone-Abnahme nicht aus diesen Daten ableitbar. Keine Azure-Neuprüfung in diesem Lauf.
