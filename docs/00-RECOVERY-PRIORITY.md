# P0 — Vorhandenen SHADOW-Betrieb wiederherstellen

> **Aktuelle Quellenpriorität:** Der letzte erhaltene Fatma-VM-Betriebsstand ist die maßgebliche Runtimequelle. Git29/30.10 und Vault07.11 erklären die Entwicklung und ergänzen fehlende Fähigkeiten. Eine ältere Zielkopie wird erst nach dem Quellen-/Zielabgleich als vollständig behandelt. Keine pauschale Rücksetzung auf den Anfangsstand.

Stand: 13. November 2026. Nutzerauftrag: früher mehrfach funktionierendes System anhand vorhandener Quellen wiederherstellen und auf der VM weiterbetreiben.

## 1. Ausgangspunkt und Belege

- Nutzer bestätigt wiederholten früheren Betrieb.
- Master §26 und Audit-/Fundberichte vom 30.10. beschreiben Multi-Framework-Ausführung, mathematische Referenzfälle, Graph-Ingestion und Controllerbetrieb.
- Synthese §9 beschreibt den Stand vom 07.11. sowie Regressionen nach dem Rücksetzen.
- Vault `C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/Shadow1_FULL_CURRENT_BACKUP_20261107` existiert. Dateihashes stehen im [Quellvergleich](reports/recovery-source-comparison-2026-11-13.json).
- Der aktuelle Canary lief auf der VM; Berichte und Logs stehen dauerhaft in [Shadow1](reports/live-canary-2026-11-13/README.md).

## 2. Verbindliche Reihenfolge der Wiederherstellung

1. W3: Archivierte `execute_cascade_movy_sovereign` mit aktueller Kaskade vergleichen und erforderliche Fähigkeiten integrieren.
2. W3: Archivierte sieben PropertySpec-Ausgaben einschließlich `movy_autonomous_oracle_code` mit aktuellem Compiler abgleichen. Feldnamen und Funktionen getrennt prüfen.
3. W3/W4: Graphfeedback (`generate_self_sorting_cypher_feedback_query`, `query_d2_d5_c3_upgrade_bypass`) und `export_and_sync_movy_graphs.py` wieder anbinden; aktuelle Konto-/Datenzuordnung verwenden.
4. W6: Cloud-CI auf exaktem Codecommit, anschließend realer VM-Lauf mit Zeitlimit, Logs, Ergebnissen und Speicher-Rückfluss im Projektverzeichnis.

## 3. Arbeitsregeln

Vor Neuentwicklung zuerst aktuelles main, Vault07.11, Clusterbackup30.10 und erhaltene VM-Implementierung vergleichen. Neuere Korrekturen erhalten; kein pauschales Überschreiben. Belobog bleibt historisch. Fehlende aktuelle Listener oder Stubcode widerlegen den früheren Betrieb nicht. Archivcode und historische Berichte allein beweisen umgekehrt keine heutige Funktionsfähigkeit.

W3/W6 bei Codex; W4 erst nach Claim. Copilot behält Migration, Abschaltung und Kostenabschluss. Analyse und Codeabgleich warten nicht auf deren Abschluss. Aufgabe ist erst nach Integration und Laufnachweis erledigt. Laufartefakte dauerhaft unter Shadow1 ablegen und im Hub verlinken; tmp nur als Arbeitsverzeichnis.


## 4. Wichtig: Erstsystem-Funktionen an heutiges System anpassen

Nutzerkorrektur: Jetson-/PC-Bestände gehörten zum ersten verteilten System. Sie liefern Funktionen und Daten zur Wiederherstellung, keine unveränderte neue Deploymentkonfiguration. Am 13.11. lesend bestätigt: Jetson-Userdienst aktiv seit30.10 ohne Restarts, Sophia/Cognee/Graphnosis-Dateien und readable_backup vorhanden; Ubuntu-Neo4j-Ports erreichbar. Neue Rollen-, Konto-, Schema- und Evidenzverträge müssen vor Umstellung integriert werden. Alte Writer dürfen nicht parallel mit neuen dieselben Stores beschreiben.

Aktueller Jetson-Zyklus protokolliert fehlendes Proverprogramm und schreibt trotzdem drei bekannte Finding-IDs zurück. Diesen Ursprung vor Übernahme klären; alte VERIFIED-Labels werden nicht ungeprüft zu neuen Gate-Belegen. Der Dienst blieb unverändert. Neue Recovery-Schnittstelle ist cloudgetestet, aber noch nicht als Ersatzdienst ausgerollt.

Gezielte Quellenkopien liegen lokal in Shadow1/artifacts/recovery-v10.1/jetson-originals; Manifest mit SHA256: docs/reports/jetson-recovery-inventory-2026-11-13.json. Historische Rohdateien wurden wegen möglicher alter Konfiguration nicht pauschal nach Git übertragen. Livebelege: docs/reports/recovery-jetson-controller-live.json.


## 5. Movy-Autonomie vor historischen Forkdiensten

Nutzerkorrektur und Docs09§7.0 sind für den Movy-Betrieb maßgeblich: eigener Snapshot/Objektloader und native replay-seed/trace-tx-Wege. Externe sui-fork-real-Listener und der alte Shim sind keine Startvoraussetzung für Movy. Zwei zu früh gestartete Laufzeitdienste wurden wieder gestoppt; Originalstates blieben unverändert. Vollständige Frameworkaktivierung muss aus Architektur und tatsächlichen Runnern folgen, nicht aus Portlisten.

Aktuell benutzbare Runtime ist Proton shadow-511912/shadow-control per IAP. Keine neue VM erforderlich. Bestehende zusätzliche Datenträger nicht blind mounten; zuerst Quelle, UUID, Dateisystem und Mountziel prüfen. READY ist kein SQLite-/Graph-Wiederherstellungsnachweis; Quell-/Zieldelta mit Copilot abgleichen. Der alte Backupresync hat aktuelle Konfigurationsbezüge und Env-Zugangsdaten erhalten, bleibt wegen historischer Katalogpublikation standardmäßig deaktiviert.
