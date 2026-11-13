# SHADOW – Gesamtstatus und Tokenbericht

**Berichtsdatum: 13. November 2026.** Dieser Bericht trennt heute erneut geprüfte Ergebnisse, Nachweise vom 10./11. November und offene Arbeiten. Architekturtexte und frühere Statusmeldungen gelten nicht als Ausführungsnachweis. Einstieg für Maschinen: `docs/progress.json`; Tokenmessung und Detailstatus: `docs/reports/status-token-2026-11-13.json`.

## 1. Ergebnis und Prüfgrenzen

Die Entwicklungs- und Zugriffsgrundlage ist erheblich erweitert: DevOps-Branch und Entwurfs-PR, Rust-/Python-Prüfläufe, Codespaces-Konfiguration, globale Agentenrollen, zwei tatsächlich aufrufbare Foundry-CLI-Profile, Cloud-Kopien und ein importierter Planungsdatenspeicher sind vorhanden. Der vollständige Bug-Bounty-Betrieb mit allen echten Frameworks, produktivem Controller-Wiring und durchgehender Gate-A/B/D/C-Validierung ist noch nicht nachgewiesen.

Am 13.11. wurden drei erfolgreiche Tokenproben über die benannten Desktop-MCP-Werkzeuge, der OpenClaw-Agentenaufruf, die Codex-Kontoanzeige, Azure-Build #6 und Gemini-Import/Suche erneut geprüft. Es erfolgten keine vollständige neue VM-/Framework-Inventur, keine neue Migration der verbleibenden Medienobjekte und kein vollständiger neuer Foundry-Ressourcenscan. Für diese Bereiche gelten die datierten älteren Nachweise.

## 2. Tokenmessung zuerst: tatsächlich ausgeführte Proben

Alle drei erfolgreichen Proben verwendeten denselben Arbeitsauftrag: `Token measurement only. Do not use tools, read files, or change anything. Reply exactly TOKEN_PROBE_OK.` Rolle: `shadow-evidence-reviewer`; bestehender SHADOW-Worktree; nur Lesen erlaubt. Die Werte sind die vom CLI-/Providerpfad gemeldeten Zähler.

| Probe vom 13.11. | Eingabetokens | Gemeldete Cache-Lesetokens | Gemeldete Cache-Schreibtokens | Ausgabetokens | Ergebnis |
|---|---:|---:|---:|---:|---|
| Codex CLI / Foundry Model Router | 13.647 | 0 | 0 | 6 | TOKEN_PROBE_OK |
| Codex CLI / Foundry Sol | 14.669 | 0 | 14.666 | 8 | TOKEN_PROBE_OK |
| Sol, gleicher Arbeitsauftrag erneut | 15.690 | 0 | 15.687 | 8 | TOKEN_PROBE_OK |
| Summe der drei Aufrufe | **44.006** | **0** | **30.353** | **22** | Drei erfolgreiche Antworten |

Die Summe bezeichnet gemeldeten Eingabeverbrauch über drei Anfragen, nicht 44.006 unterschiedliche Wörter oder Dokumenttokens. Cachewerte sind gesonderte Nutzungsmerkmale und werden nicht nochmals zu den Eingabetokens addiert. Auch identische sichtbare Aufgaben garantieren keinen identischen vollständigen Request. Der zusätzliche Kontext von 1.021 Tokens zwischen den beiden Sol-Proben ist gemessen; seine genaue Zusammensetzung wurde nicht abschließend isoliert. Drei Proben sind keine statistisch belastbare Leistungsstudie.

**Aktuell kein belegter Cache-Lesevorteil:** Beide Sol-Aufrufe meldeten Cache-Schreibvorgänge, aber keinen Cache-Lesetreffer. Cache-Schreiben ist nicht gleich Wiederverwendung. Laut Microsoft können Cache-Schreibvorgänge bei neueren Modellfamilien zusätzlich berechnet werden. Eine Preisersparnis in Euro lässt sich daraus ohne die konkreten Abrechnungsdaten nicht seriös berechnen. [Microsoft: Prompt Caching](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/prompt-caching)

### 2.1 Frühere Vergleichswerte und Optimierung

| Nachweis vom 11.11. | Eingabetokens | Ausgabe | Einordnung |
|---|---:|---:|---|
| Einfacher Router-CLI-Aufruf vor Eingrenzung | 85.774 | 7 | Erfolgreich, aber zu großer Grundkontext |
| Einfacher Router-CLI-Aufruf nach Eingrenzung | 13.585 | 7 | Rund **84,16 % weniger gemeldeter Eingangskontext** in dieser Vergleichsprobe |
| Delegierter tatsächlicher Konfigurations-Dateizugriff | 27.527 | 175 | Mehrstufige Aufgabe mit Werkzeugzugriff; nicht mit einem reinen Antworttest gleichzusetzen |

Die Reduktion entstand durch auf Foundry-CLI-Profile begrenztes Abschalten nicht benötigter Apps, Plugins, MCP-Oberflächen und Skill-Katalogeinträge. Globale Skill-Dateien bleiben bei Bedarf lesbar; die Desktop-Konfiguration wurde dafür nicht pauschal reduziert. Die heutige Router-Probe mit 13.647 Tokens bestätigt ungefähr dieselbe Größenordnung. Die Prozentzahl ist kein garantierter Rabatt für jede Aufgabe und keine Messung des gesamten Desktop-Chats.

### 2.2 Codex-Kontingent und Messlücke dieses Chats

Die heutige Kontoabfrage zeigte: Fünf-Stunden-Fenster **2 % verbraucht**, Wochenfenster **42 % verbraucht**, normale Nutzung erlaubt, keine zusätzlichen Credits gemeldet. Das sind kontoweite Prozentwerte. Daraus lassen sich weder die genaue Tokenzahl dieses Chats noch sein Anteil am Wochenverbrauch ableiten. Ein exakter Zähler für sämtliche Eingabe-, Ausgabe-, Reasoning- und Cachetokens dieses Desktop-Chats steht mir hier nicht zur Verfügung. Die Foundry-CLI-Proben und die Desktop-Orchestrierung sind deshalb getrennt auszuweisen.

Ein früherer nativer Unteragent endete mit der Meldung `workspace is out of credits`. Daraus folgt nicht, dass das heute angezeigte Fünf-Stunden-Kontingent ausgeschöpft ist. Die genaue interne Zuordnung dieses Fehlers wurde nicht nachgewiesen.

## 3. Warum mein Tokenverbrauch hier gestiegen ist

1. **Langer gemeinsamer Verlauf:** Architektur, Git-Wiederherstellung, DevOps, GCP-Migration, Gemini, Foundry, VS Code und Gateway-Reparatur wurden in demselben Chat bearbeitet. Bei weiteren Modellschritten wird relevanter Verlauf erneut Bestandteil des Kontexts; eine Kompaktierung beseitigt nicht sämtliche Grundinformationen.
2. **Werkzeug- und Anweisungskontext:** Neben dem Arbeitsauftrag kommen System-/Agentenanweisungen, Skills, Werkzeugschemas und Projektregeln hinzu. Der frühere CLI-Adapter maß im bereits eingegrenzten Request ungefähr 32.058 Zeichen Eingabe und 25.028 Zeichen Werkzeugschemas. Diese Zeichenzahlen sind keine exakte Tokenzerlegung des heutigen Requests. Dass eine einzelne kurze Frage trotzdem rund 14.000 Eingabetokens benötigt, ist durch die heutigen Proben belegt.
3. **Werkzeugschleifen:** Ein Agent liest eine Datei, erhält das Ergebnis und verarbeitet es in einem weiteren Modellschritt. Die CLI-Nutzung kann mehrere Modellaufrufe einer Aufgabe aufsummieren. Lange Logs, Dateiausgaben und Suchtreffer erhöhen diese Folgeschritte.
4. **Parallelität spart nicht automatisch Tokens:** Jeder Agent benötigt einen eigenen Grundkontext. Delegation entlastet den Hauptchat nur, wenn der Auftrag eng begrenzt ist und ein kompakter Bericht zurückkommt. Große Aufgabenpakete und mehrere identische Grundkontexte können den Gesamtverbrauch erhöhen.
5. **Fehlstarts und Wiederholungen:** Veraltete CLI-Pfade, geänderte Profilformate, fehlende MCP-Werkzeugfreigaben, Gateway-Startprobleme und die Responses-/Chat-Kompatibilität führten zu erneuten Prüfungen. Diese Arbeit erzeugte zusätzlichen Verbrauch, ohne jeweils eine neue Projektfunktion zu liefern.
6. **Caching ist nicht belegt stabil:** Gleiche Aufgaben, frische Prozesse, unterschiedliche vollständige Requests und dynamische Toolinformationen ergeben nicht automatisch einen Cache-Treffer. Heute sind null Cache-Lesetokens gemeldet.

**Mein Anteil:** Ich habe zeitweise zu breit recherchiert, zu lange Ausgaben in den Chat geholt und Gateway-/CLI-/Pipeline-Status wiederholt abgefragt. Zudem wurden laufende oder historische Erfolge teilweise zu lange als aktueller Status stehen gelassen. Das erforderte zusätzliche Abgleiche. Diese Vorgehensweise war teilweise ineffizient; die gesamte Erhöhung dem Projektumfang oder deinen Nachrichten zuzuschreiben wäre falsch.

OpenAI dokumentiert, dass zum gerenderten Modellkontext auch Entwickleranweisungen, Werkzeugdefinitionen und Gesprächsverlauf gehören. Wiederverwendung setzt passende gemeinsame Präfixe voraus. [OpenAI: Prompt Caching](https://developers.openai.com/api/docs/guides/prompt-caching)

## 4. Was wir eingerichtet und tatsächlich geprüft haben

### 4.1 Git, Dokumentation und DevOps

- Verwalteter Worktree `devops-bootstrap/Shadow1`; Desktop-Arbeitskopie und lokale Recovery-Daten erhalten.
- Bestehende Copilot-Änderungen im Remote-Branch berücksichtigt. Unsere Änderungen liegen auf `codex/devops-bootstrap` und im [Entwurfs-PR #1](https://dev.azure.com/shadowbug/shadow/_git/shadow/pullrequest/1). Ein Merge ist nicht nachgewiesen.
- Zugangsdaten enthaltende Chat-/Cloud-Backups, lokale Datenbanken und lokale Editor-Konfigurationen aus dem neuen Branch entfernt. Die Dateien bleiben lokal; ältere Remote-Historie bleibt betroffen. Keine erzwungene Historienumschreibung vorgenommen.
- Zentrale Fortschrittsdateien `docs/00-PROGRESS.md` und `docs/progress.json`; Einstiegshinweise in Master, Navigation, AGENTS und Copilot-Anweisungen.
- JSON-Konfigurationen für GCP-Ziele, Foundry-Ziele, Frameworks, Agentenlaufzeit und Wissensprojektionen erstellt. Die ursprüngliche Forderung nach vollständig automatisch aus einer einzigen Umgebungskonfiguration gerenderten historischen Dokumenten ist noch nicht vollständig umgesetzt.

### 4.2 Rust, Python und CI

| Bereich | Nachweis | Grenze |
|---|---|---|
| Python-Unit-/Schematests | Zuletzt lokal 56 bestanden, 2 Live-Integrationen ausdrücklich abgewählt | Kein Nachweis laufender Neo4j-/ADK-Cloud-Integration |
| Python → Rust | Eine Demonstrationsintegration bestanden | Keine produktive Fuzzing-Kampagne und kein Bug-Bounty-Finding |
| Rust | Hauptworkspace, Controller und Movy-Adapter lokal gebaut/getestet; zwei neue CPU-/Zero-Belobog-Invariantentests bestanden | Adapter-Workspace hatte zuvor keine eigenen Tests; frühere Cargo-Erfolge bedeuteten dort lediglich Build-/Doctest-Erfolg |
| Testumgebung | Hashgesicherte Python-Abhängigkeiten einschließlich Z3-Python-Paket; drei Cargo-Workspaces mit Locks | Produktionsabhängigkeiten und alle externen Frameworks sind damit nicht automatisch installiert |
| CI | YAML, Cargo-Caches, Nextest, JUnit-Sammlung, Logartefakte und Bicep-Kompilierung angelegt | **Pipeline #6 ist fehlgeschlagen** |

**Heute verifizierte genaue CI-Ursache:** In [Build #6](https://dev.azure.com/shadowbug/shadow/_build/results?buildId=6) hatten alle drei Rust-Testbefehle und alle drei Doctest-Befehle Exitcode 0. Der veröffentlichte `rust-summary.json` enthält jedoch für jedes Workspace den zusätzlichen Fehler `nextest did not produce the required JUnit report`. Der Sammler findet die erwarteten JUnit-Dateien nicht. Damit sind erfolgreiche Testbefehle belegt, aber kein vollständig grüner CI-Lauf. Ob Nextest die Berichte anderswo schreibt oder nicht erzeugt, ist der nächste konkrete Untersuchungsschritt.

### 4.3 Agenten, Codex CLI, OpenClaw und VS Code

- Sieben globale Rollen: Coordinator, GCP Operator, Azure/DevOps, Framework Engineer, Knowledge Engineer, Indexer und Evidence Reviewer. Globale TOML-Definitionen unter `~/.codex/agents/`; passende globale SHADOW-Skills vorhanden.
- Native Codex-Unteragenten wurden eingesetzt, unter anderem ein Evidence Reviewer. Nicht jede der sieben Rollen wurde separat einem vollständigen Funktionstest unterzogen.
- Codex CLI heute Version `0.167.0-alpha.4.1`. Stabile Starter statt fest verdrahteter alter Versionspfade; aktuelle Profile als separate `*.config.toml`-Dateien.
- `codex_run_agent` ist in diesem Desktop-Chat als benanntes MCP-Werkzeug verfügbar und wurde heute erfolgreich verwendet. Router über lokale Responses-Kompatibilitätsbrücke; Sol über die native APIM-Responses-Schnittstelle.
- Historisch geprüft: `MCP_CODEX_OK`, `SOL_SUBAGENT_OK`, echter Dateizugriff auf die GCP-Zuordnung und ein Schreib-/Lesetest `AGENT_WRITE_OK` mit 15 Bytes. Schreiben ist für den CLI-Delegationsaufruf ein gesonderter Parameter; Standard ist lokales Lesen.
- Cloudrollen aktivieren gezielt die zugehörigen vorhandenen MCP-Dienste. Das ist eine Zugriffskonfiguration; daraus folgt kein separater Ausführungsnachweis für jede Cloudoperation über jeden Agenten.
- VS Code erhielt globale MCP- und Modellkonfigurationen für OpenClaw, Router und Sol. Interaktive Key-Eingabe und ein vollständiger Copilot-Endtest sind nicht nachgewiesen.

**OpenClaw:** Ursprünglicher State blieb erhalten. Nach `doctor` und Startproblemen wurde ein isolierter State `~/.openclaw-shadow-clean-20261111` mit übernommenen Rollen-Markdowns und ohne alte SQLite-/Sessionjournale eingerichtet. Am 11.11. waren Health, Modellliste und eine echte Antwort `SHADOW_AGENT_OK` auf Port 18790 erfolgreich. Starter, Autostartpfad und MCP-Ziel wurden angepasst. **Heute:** Health HTTP 200, aber der einmalige Agententest über MCP überschritt 90 Sekunden. Keine erneute Ausführung desselben Auftrags gestartet, da dessen Abschlussstatus unklar ist. OpenClaw ist damit heute nur teilweise gesund und nicht als zuverlässig arbeitender Agentenpfad bestätigt.

### 4.4 Foundry und Modelle

Die am 11.11. geprüfte sichtbare Subscription enthielt das Projekt `shadow1-resource/shadow1` und die Deployments `model-router`, `gpt-6.1-sol`, `Kimi-K3.1-Pro`, `DeepSeek-V4.1-Flash`, `text-embedding-3-small`. Die abgefragten Agent-/Assistant-Listen waren leer. Die bereitgestellte Zugriffsdatei bestätigte Router, Sol, Kimi, DeepSeek und Endpunkte; sie enthielt keine Astra-/Opus-Zuordnung.

Heute sind Router und Sol über echte CLI-Aufrufe bestätigt. Für die vom Nutzer genannten neuen Astra-/Opus-Agenten fehlen weiterhin eine bestätigte Projekt-URL beziehungsweise Agent-/Deployment-IDs und deren Tool-/Wissensbindungen. Heute wurde kein vollständiger neuer Foundry-Inventarlauf durchgeführt. Ein Modell-Deployment und ein verwalteter Agent mit File Search sind getrennte Nachweise. Keine Schlüssel wurden in Projekt-JSON oder Markdown übernommen.

### 4.5 Google Cloud, VM und Datenkopien

Nutzerbestätigte Zuordnung: Zielprojekt `shadow-9cd16-513712` (439916750811), Quellprojekt `shadow-9cd16` (624385004845), Region europe-west3. VM-Verwaltung über `ersin@antifalsebounty.de`, Speicher/Dienste über `silaeren2018@protonmail.com`; bestehender Fatma-Zugriff zur Migration.

- Am 11.11. vier Kern-Bucket-Paare mit **1.351 aktuellen Objekten / 4.515.125.532 Bytes** nach Name, Größe, CRC32C und soweit vorhanden MD5 identisch verifiziert. Historische Generationen und Bucket-Policies sind damit nicht gleichgesetzt.
- Vorhandene Ziel-VM `instance-20261104-130247` mit 250-GB-Bootdisk und drei Framework-Disk-Kopien (30/35/30 GB) bestätigt; bei letzter VM-Inventur gestoppt.
- Zusätzliche zuvor fehlende 100-GB-Datendisk aus dem Quellprojekt als Snapshot gesichert, im Ziel als `shadow-heavy-data-recovered-20261111` wiederhergestellt und read-only angehängt. Wegen ausgeschöpfter SSD-Quote verwendet die Recovery-Disk `pd-standard`.
- Für Ersin Compute Instance Admin, OS Admin Login und Service Account User am vorhandenen VM-Servicekonto gesetzt. Tatsächliche Anmeldung/SSH als Ersin und Dateisystem-Inventur der kopierten Frameworks stehen aus. Das Benutzerkonto ist nicht die Laufzeit-Servicekontoidentität der VM.
- Drei weitere private Legacy-Zielbuckets angelegt. Der leere Import-Bucket ist vollständig abgeglichen. **19 Medienobjekte / 135.884.234 Bytes** wurden beim letzten Versuch wegen `accountDisabled` / Quellabrechnung `delinquent` nicht kopiert. Dies ist der letzte belegte Transferfehler vom 11.11.; heute wurde kein erneuter Transfer versucht und keine Billing-Verknüpfung geändert.
- Bei der Wissensübertragung stimmten CLI-Kontolabel und von GCS gemeldeter Prinzipal einmal nicht überein. Das ist dokumentiert; die Identitätsprüfung pro Aufruf bleibt erforderlich. Keine pauschalen Storage-Rollen für Ersin als Umgehung vergeben.

### 4.6 Gemini und gemeinsamer Wissensstand

- Versionierter Export mit Originalquell-SHA256, Quellrevision, Zeilen-/Abschnittsprovenienz, redigierten credentialähnlichen Inhalten und getrennten Autoritätsrollen für kanonischen und historischen Master.
- Veröffentlichte Revision `7f448e6742c29d219ce7511f46e0ab18d0a70f4eb07f26bd0b643c72d9af82e0`: **26 Quellen, 123 Abschnitte, 126 Cloudobjekte**, 1.356.043 Bytes unter dem Wissensbucket.
- **Heute neu bestätigt:** Importoperation abgeschlossen; `successCount=123`, `totalCount=123`. Direkte Suche nach `Zero-Belobog` lieferte drei Dokumente ohne API-Fehler. Dies belegt Datenspeicher-Retrieval, noch keine fachliche Präzisionsbewertung oder zitierte Agentenantwort.
- Die Gemini-App-Anbindung war zuletzt durch eine Mindestanzahl von zwei Stores bei der vorhandenen Multi-Store-App blockiert. Kein Dummy-Store angelegt. Die Appbindung wurde heute nicht geändert.
- Die Exportkonfiguration enthält 32 Quellen für eine nächste Revision. Die sechs zusätzlichen Quellen sind nicht rückwirkend Bestandteil des veröffentlichten 26-Quellen-Snapshots.
- Ein wiederholbarer Export-/Publisher mit Dry Run als Standard, explizitem Konto, Generation-Guard und Fehler-Exitcodes ist vorhanden. Ein automatisch laufender Cloud-/CI-Synchronisationsjob ist nicht nachgewiesen.
- Foundry-Vectorstores, File-Search-Bindungen und zitierte Wissensantworten für Sol/Astra/Opus fehlen. Eine automatische gemeinsame Erinnerung oder Modellschulung wurde nicht eingerichtet. Eine persönliche Gemini-Enterprise-Plus-Lizenz wurde nicht unabhängig verifiziert.

### 4.7 Frameworks, Speicherarchitektur und Betrieb

Das Frameworkmanifest und die lokale Bestandsaufnahme existieren. Letzter dokumentierter lokaler Windows-Befund: Sui-Prover-Quellen vorhanden; die übrigen erforderlichen CLI-Programme nicht als ausführbar gefunden. Das Z3-Python-Paket ist separat in der Testumgebung installiert. Dieser lokale Befund beweist nicht, dass dieselben Werkzeuge auf der kopierten VM fehlen.

Für Movy ist ein offizieller v0.0.4-Commit gepinnt und ein optionaler Linux-Buildschritt vorbereitet. Der vollständige erfolgreiche Movy-Build und die eigene im Master beschriebene 20-Crate-Ausprägung sind nicht nachgewiesen. Für Boogie, CVLM/Certora, native Solver, Revela, MoveScanner, Skry, Knowdit/ReX/ItyFuzz und PARALLAX fehlen vollständige Versions-/CLI-/Fixture-Nachweise im Zielbetrieb. Besonders CVLM-Bibliothek und tatsächlich ausführbarer Certora-Befehl müssen sauber zugeordnet werden.

Die vorgesehenen Kùzu-/Neo4j-/Cognee-/Sophia-/Spanner-/BigQuery-Pfade, mathematischen Modelle, Multi-Hop-/Multi-Tier-Verfahren und Rückspiegelungen sind in Architektur-/Spezifikationsdokumenten beschrieben. Ihr vollständiges produktives Wiring, echte Laufzeit-, Latenz- und Erfolgsratenmessungen, Telemetrie sowie kalibrierte Scoring-Aussagen sind nicht als geschlossenes System abgenommen. Es wurde keine neue reale Schwachstelle und keine vollständige Gate-A/B/D/C-Kette durch diese Vorbereitung bewiesen.

Codespaces ist als Devcontainer mit Python/Rust und nativen Voraussetzungen vorbereitet. Ein erfolgreicher Container-Build fehlt; lokal war der Docker-Daemon nicht verfügbar. Eine tatsächlich gestartete Codespaces- oder verwaltete Codex-Cloud-Arbeitsumgebung sowie ein vollständiger Indexierungs-/Korrekturlauf dort sind nicht nachgewiesen.

## 5. Offene Arbeiten mit Ursache und nächstem Nachweis

| Priorität | Offene Arbeit | Ursache / letzter Befund | Nächster überprüfbarer Abschluss |
|---|---|---|---|
| P0 | CI vollständig grün | Rust-Befehle erfolgreich, JUnit-Sammler findet drei Berichte nicht | Tatsächliche Nextest-Ausgabepfade prüfen, Sammlung korrigieren, neuer grüner Lauf mit drei Rust-Berichten |
| P0 | OpenClaw zuverlässig | Heute Health 200, Agentenauftrag Timeout | Abschluss des letzten Auftrags/Admission-/Gateway-Logs begrenzt prüfen, danach ein erfolgreicher Agentenlauf mit Dauer und Usage |
| P0 | Tatsächliche Frameworkbasis finden | Recovery-Disk vorhanden, Ziel-Dateisystem noch nicht inventarisiert | Ersin-Login, Mount-/Pfad-/Versionsinventur und kleine nichtproduktive CLI-Fixtures |
| P1 | Alle Frameworks und Controller verdrahten | Quellen, Binärprogramme und echte Prozessverträge teils ungeklärt | Pro Framework gepinnte Herkunft, Input/Output/Exitcode, Timeout, Unit-/Vertragstest, dann kombinierte Pipeline |
| P1 | Gemini-App nutzbar machen | Datenspeichersuche funktioniert; letzte Appbindung scheiterte am Multi-Store-Vertrag | Passenden Appmodus/echte zweite Quelle prüfen; erfolgreiche Appsuche mit Quellzitaten |
| P1 | Foundry-Wissensagenten anbinden | Astra-/Opus-Projektzuordnung und Agentobjekte fehlen im Nachweis | Konkrete Projekt-/Agent-IDs, Tool-/Vectorstore-Bindungen, Testfrage mit Zitaten pro Agent |
| P1 | Restliche Medienobjekte kopieren | Letzter Rewrite: Quellabrechnung delinquent | Abrechnungszustand klären; wiederaufnehmbaren Kopierer ausführen; 19 Objekte per Hash prüfen |
| P1 | Codespaces/Cloud-Entwicklung praktisch prüfen | Nur Konfiguration; kein erfolgreicher Image-/Cloud-Task-Lauf | Reproduzierbarer Build, Indexierung, Start und ein kontrollierter Controller-PR |
| P2 | Einheitliche Umgebungs-/Dokumentgenerierung | Mehrere zentrale JSONs vorhanden, historische Dokumente enthalten feste Pfade/IPs | Ein validiertes Schema und Generator, der relevante MD-/JSON-/Worktree-Ausgaben reproduzierbar rendert |
| P2 | Telemetrie, Betriebs- und Erfolgsmessung | Spezifikationen und Kompilierungsprüfungen reichen nicht aus | Reale Metriken, Logs, Latenz-/Exec-Raten, Witness-Unabhängigkeit, Debug-/Recovery- und Produktionstest |
| P2 | Globale Einrichtung portabel sichern | Teile der funktionsfähigen Starter/MCP-/Agentkonfiguration liegen nur im Benutzerprofil | Schlüsselarmes versioniertes Bootstrap-Paket, Installationsnachweis auf frischer Umgebung |
| P2 | Alte Zugangsdaten endgültig bereinigen | Dateien aus aktuellem Branch entfernt, Alt-Historie enthält frühere Inhalte | Betroffene echte Credentials widerrufen/ersetzen; Historienbehandlung getrennt abstimmen |

Diese Punkte sind eine Reihenfolge von Abnahmen, kein bereits ausgeführter Implementierungsnachweis.

## 6. Arbeitsregeln für weniger Tokens und weniger Wiederholungen

- Ein enger Auftrag pro Agent: Eigentümer, konkrete Dateien, erlaubte Aktion und erwarteter Nachweis. Keine vollständigen Master-Dokumente an jeden Agenten wiederholen.
- Zuerst `progress.json`, dann nur passende Spezifikationen. Originaldaten und ausführliche Logs bleiben in Artefakten; in den Hauptchat kommen kurze Ergebnisse und Pfade.
- Gemessene Agentennutzung pro Auftrag mit Backend, Profil, Input/Output, Cache-Lesen/-Schreiben und Dauer speichern. Desktop-Kontingentprozente separat halten.
- Nur benötigte Apps/MCPs/Skills im jeweiligen CLI-Profil aktivieren. Bei neuen Rollen erst den Grundkontext messen; Ziel für einfache Koordination ist die beobachtete Größenordnung von ca. 14–16k Tokens statt der früheren 86k, keine universelle Obergrenze für Codingaufgaben.
- Mehrstufige Aufgaben nach Gesamtnutzung beurteilen. Cachetreffer nicht aus erfolgreichen Antworten oder gemeldeten Schreibwerten ableiten.
- Statusabfragen bündeln und begrenzen. Nach Timeout zuerst Abschlussstatus prüfen; keine unkontrollierte Doppel-Ausführung. Keine langen Wiederholungsserien bei unverändertem externem Blocker.
- Fortschritt nach abgeschlossenen Schritten aktualisieren. Der neue Bericht berichtigt insbesondere die veralteten Zustände „Pipeline läuft“, „Gemini-Import offen“ und „OpenClaw vollständig bereit“.

## 7. Nachweise und Grenzen des Berichts

Heute neu erzeugt: `artifacts/audit-2026-11-13/token-measurement.json`, `current-cloud-status.json`, `azure-build-6-current.json`, `azure-failure-detail.json`, `rust-summary-cloud.json`. Historische Nachweise liegen unter `artifacts/agents`, `artifacts/gcp-migration`, `artifacts/knowledge` sowie in den vorhandenen Setup-/Planungsberichten. Ausführliche Artefakte werden nicht als zusätzlicher Dauerprompt eingebunden.

Der Bericht enthält keine Zugangsschlüssel. Er ersetzt keine produktive Systemabnahme, keine vollständige Sicherheitsprüfung, keine Preisabrechnung und keinen neuen vollständigen Scan sämtlicher Cloudressourcen. Die konkreten Grenzen sind pro Bereich angegeben.
