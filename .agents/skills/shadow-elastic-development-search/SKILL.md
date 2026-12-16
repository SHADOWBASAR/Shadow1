---
name: shadow-elastic-development-search
description: Find versioned SHADOW development references through Elastic and publish the reviewed pilot through a manual Azure DevOps job.
---

# SHADOW-Entwicklungssuche

Starte im Git-Root der geöffneten Sitzung. Die Suche liefert Titel, Pfad, Commit und Prüfsumme. Öffne bei Bedarf die Quelle am gemeldeten Commit. Architekturabschnitte und JSON-Pointer sind über den Planindex im Navigations-Hub erreichbar.

- Suche lokal mit `python scripts/indexing/elastic_development_search.py search "Move regression"`.
- Für die Veröffentlichung den überprüften Commit auschecken und `python scripts/indexing/elastic_development_search.py publish` ausführen. Die Quelle des Piloten ist der eingecheckte Skill für defensive Regressionstests.
- In Azure DevOps ist `.azure/elastic-development-search.yml` die Vorlage für einen manuell ausgelösten Lauf. Verwende die vorhandene GitHub-Verbindung und ein CI-Secret für `ELASTIC_API_KEY`. Die HTTPS-URL kommt aus `ELASTICSEARCH_URL`. Der Suchzugang benötigt Leserechte auf `shadow-development-pilot`. Der Publisher benötigt Schreibrechte und gegebenenfalls das Recht zur Indexanlage.
- Prüfe nach einem Import einen Suchtreffer anhand von Commit, Pfad und SHA-256. Melde HTTP-Fehler mit der betroffenen Operation.
