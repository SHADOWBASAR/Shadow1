# SHADOW1 · Gemeinsame Schwarm-Übergabe · PKG‑28C Atlas/Leontief

**Entscheidung:** Weiterarbeit an **PKG‑28C**. PKG‑25C ist eine frühere Gegenprüfung, PKG‑26/27 sind Abhängigkeiten, W1 ist die separate Migration. Keine dieser Nummern ist allein ein Abnahmebeleg. Dieser Bericht bündelt den Entwicklungsstand; er ersetzt weder die bestehende Workboard-Karte noch schaltet er Dienste frei.

**Berichtsfenster:** 21.11.2026 22:38:11 bis 23.11.2026 22:38:11 MEZ, nach Committerzeit. Eingefrorene Codebasis: `29dc3427864e5bd07bf1007574e082168af6ed9b`, Tree `035944d3d874392e686019b44258a90ec831636e`, Baseline vor Fenster `bd411f8`. Spätere Handlungen zur Erstellung dieser Übergabe sind separat ausgewiesen. Bewertungsregel: **Commit** belegt Dateien, **Test** nur den ausgeführten Fall, **Canary** nur die getestete Revision auf der benannten VM. Teilnehmer, Sitzungen, Aufträge und Commits sind unterschiedliche Zähleinheiten.

## 1 · Was ein übernehmender Agent zuerst liest

1. Diese Datei und **Workboard `default` / `fa5f9e9e-f0e0-413c-b4f5-a776f0926fa8`** (gemeinsamer Git-/Dokumentationsabgleich). `5bed3b93-668a-411d-8f86-52403fa50d26` enthält die historische Gap-Matrix und Statuskommentare. Deren alter Claim lief ohne Heartbeat ab; ein Kommentar erneuert keinen Claim. Die Karte ist nicht leer und keine zweite Hauptkarte nötig.
2. [Masterplan §49](../00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121), [Implementierungsplan](../../implementation_plan.md), [Koordination](../coordination.json), [Fortschritt](../progress.json), [Agentenkommunikation](../00-AGENT-COMMUNICATION.md). **Achtung Versionsgrenze:** Das Gap-Matrix-Addendum im Hauptarbeitsbaum ist ein uncommitteter Zusatz. Ein sauberer Checkout muss nicht dieselben Planzeilen zeigen. Der dort geprüfte `current_execution` zeigt noch `e9aabd4` / PKG‑21 und `restoration_2026_11_21_1932`; der Schlüssel existiert, ist aber kein 28C-Abnahmestand.
3. [Index der zwölf Partnerberichte](swarm-20261121/README.md), [Atlas-Einstieg](../../research/quality_atlas/README.md), [Atlas-Quellen](../../research/quality_atlas/SOURCES.md), [Prüfprotokoll](../../research/quality_atlas/REVIEW_PROTOCOL.md), [28C-Store-Review](2026-11-23-pkg28c-manifest-review.md). Die separate Partnerdatei `openclaw_master_full_L1_L4600_gap_matrix_20261123.md` bezieht sich auf `a87fc4d`, 4.569 Masterzeilen und sechs damalige Berichte; sie ist keine Untersuchung jedes späteren Commits.

## 2 · Wo die Arbeit liegt

| Umgebung | Verifizierter Bezug | Verwendung und Grenze |
|---|---|---|
| Desktop `Shadow1` | `feat/movy-01-06-integration`, Codebasis `29dc342` | Integration mit parallelen offenen Änderungen. Kein `git add .`, Reset oder pauschaler Merge. |
| Desktop `Shadow1-main` | `main` auf `0ab16ba` | Separater älterer Checkout, nicht Referenz für 28C. |
| **Desktop `Shadow1-PKG28C-Uebergabe`** | Neuer Git-Worktree aus `29dc342`, gleiche lokale Objektdatenbank, eigene Arbeitsdateien und eigener Index | Reproduzierbare lokale Übergabe ohne die offenen Hunks des Integrationsbaums; kein Klon der Datenbanken. Detached Checkout für Prüfung; vor weiteren eigenen Änderungen einen disjunkten Branch und Claim verwenden. |
| Origin | `git ls-remote` ergab `a87fc4d004b744889007846fc1e28fae530b371f`; Codebasis 36 Commits voraus, 0 zurück | Lokal versioniert heißt nicht gepusht. Der Übergabecommit selbst liegt außerhalb dieser Differenz. |
| GCP `shadow-control` | Canary #326: getesteter Rollout bis `5f5b092`; einzelne spätere Tests per Dateihash | Weder Hostname noch ein erreichbarer HTTP-Endpunkt beweist, welche spätere Revision im Dienst läuft. |
| Azure `shadow-control` | Andere VM, `eastus`, `Standard_E8ds_v4`; angehängte `shadow` (500 GB), zusätzliche `shadow-gcp-import-500` zuletzt unattached | Kein belegter Import des aktuellen GCP-Datenstands, keine geprüften 28C-Produktionsdienste. W1-Kosten-/Kopierfreigabe getrennt. |
| Jetson / Neo4j-PC | Historischer Kùzu-Bestand auf Jetson; PC-Neo4j erreichbar, anonyme Inhaltsabfrage abgewiesen | Weder Dateipräsenz noch Netzwerkantwort belegt laufende Replikation oder identische Datenrevisionen. |

## 3 · Architektur und Paketgeschichte: Zweck, tatsächliche Wirkung, fehlende Verbindung

| Phase | Abhängigkeiten und Zweck | Beleg / Einschränkung |
|---|---|---|
| 01–12 | Datenaustausch Python/Rust, Scheduler, Prüf- und Speicherverträge, Telemetrie, VM-Canary. | `549c99e`, `3515dd0`. Historischer Sammelnachweis, keine heutige Komplettprüfung. |
| 13–16 | AST/CFG/CPG als Code-, Kontrollfluss- und Aufrufkarten; fünf fachliche Wissensklassen; 28 Rust-Crates und `monitor` erhalten; Python-Brücken. | `3b5fbd3`, `6be8d8a`. Keine Rückkehr zur historischen Belobog-Architektur. |
| 17–19 | Datenherkunft, Paket-/Checkpoint-Bindung, IPC- und Laufzeitverträge. | `ab61bb5`, `4dae50a`, `1c572fd`, `0d8d8fb`; Unterschiede zwischen Fixture, tatsächlicher Toolausführung und datiertem Canary beachten. |
| 20–23 | Kùzu-Indexqualität, Vektor-/Datenherkunft, Telemetrie, Review-Kontrollen und Canary. | `846546c`, `e9aabd4`, `9eb1ee5`, `5f5b092`. Im #326-Bericht 56 Python-Tests bestanden, 2 Umgebungsfehler. Spätere isolierte VM-Prüfung genau dieser zwei Hygienetests: 2 bestanden, Exit 0; getestete Dateien bytegleich, VM-Checkout `a1a0df41`, kein Vollrollout. |
| 24 | Semantische Graphbeziehungen, Modell- und Betriebsänderungen zusammenführen. | `a87fc4d` am Remote bestätigt. Kein #326-Beleg für diesen Commit. Schema allein ist noch kein persistierter Datensatz. |
| 25 / 25C | Framework-Ausgaben prüfen, technische Ablehnung von widerlegtem Ergebnis trennen. | `b143eae`, `e3abc5c`, `7c945e9`: lokale Tests. Coverage allein zählt im geprüften Auditfall nicht mehr als Reward; 17/17 Rust-Tests, unabhängige Wiederholung. 25C-Python: 22/22 im **veränderten** lokalen Arbeitsbaum, nicht als sauberer Checkout ausgewiesen. |
| 26 | Fünf Wissensklassen – Code-, Doku-, Laufzeit-, Verifikations- und Graphwissen – nicht mit fünf DB-Produkten verwechseln. Rollen von Kùzu, Neo4j, Sophia/SQLite und Cognee getrennt dokumentieren. | `18aa072`: lokaler versionsgebundener Codewissen-Reader. TreeTracer-Karte `840cbedd` / `ef552fb` und Fallback-Karte `91311ac1` sind Einzelaufträge; kein Nachweis aller Speicherpfade. Rust-VM-Test für `ef552fb`: 0/2 ausgeführt. |
| 27 | Herkunft und Evidenzstufen verlässlich behandeln. | `cad12b8` / `0c5ff01` sowie `87fc75e` / `f031358`: lokale Korrekturen und Negativtests. Acht historische konstante Assertions sind keine acht fachlich bestandenen Regressionen. |
| **28 / 28C** | Datenherkunft, Graph-Lesezustand, Qualitätsatlas und das separate Leontief-Modell für Dokumentationsaufwand. | `4efe773`, `94fe326`, `e6ed75c`: 12 Dateien lokal auf Größe/Hash geprüft, 12 pending, 0 zugelassen. `0ef8af2`: echter Index-Lookup, IPC-Schreibvorgang und erneutes Lesen in einem Test, einschließlich Hashwechsel/Entzug, 1/1 lokal. `dc7b2dc`, `58077f0`, `29dc342`: Atlas/Leontief versioniert. **Kein gemeinsamer Azure-Produktionsnachweis.** |

**Warum diese Trennung zählt:** Eine zweistellige Zahl von Framework-Binaries, ein SAT-Ergebnis, ein Crash, ein hoher Modellscore oder Millionen ausgeführter Instruktionen belegen weder einen reproduzierten Defekt noch eine Wirkung auf Nutzer. Der berichtete Stand bleibt **E2=0, E3=0, `full_loop_accepted=false`**. Der Atlas ist ein Dokumentations- und Qualitätswerkzeug, keine Quelle für neue Sicherheitsbefunde. Die Einträge sind eine Bestandsaufnahme, keine Anleitung zum automatisierten Testen öffentlicher Ziele.

## 4 · Was Atlas und Leontief praktisch liefern

- **Atlas:** Vier öffentliche Dokumentationskorrekturen, zwölf Knoten und acht belegte Beziehungen. Eine Stichtagsabfrage filtert *vor* der Traversierung. Je Änderung sind ein Problem, eine Komponente und eine Quellen-URL belegt; keine der vier hat einen separaten Releasebeleg. Vorteil: prüfbare Herkunft statt vermuteter Auslieferung. Grenze: vier Fälle ohne definierten Gesamtnenner, keine vollständige Sui-Abdeckung; Knotenlabels nicht historisiert.
- **Leontief:** Löst für ausdrücklich angenommene Aufwandskoeffizienten `(I−A)x=d`. Referenzfall: Leitfaden 4 h direkt/gesamt, Beispiel 1 h direkt und 3 h gesamt, Übersetzung 0,75 h indirekt, davon 0,25 h aus direkten Beispielstunden und 0,50 h über den Leitfaden. Vorteil: auch mittelbaren Prüfaufwand sichtbar machen. Grenze: keine gemessenen Aufwände; konservative Zeilensummenschranke kann stabile Szenarien ablehnen. Prognose erst mit zeitlich getrennten Ist-Stunden gegen die Baselines »nur direkt« und »ein Nachbar« bewerten.
- **Auswahlprototyp:** `58077f0` ist eine **Testdatei**, kein installierter Auswahlservice und kein lernender Produktionsbandit. Acht VM-Scratch-Tests prüften Leontief und diesen synthetischen Vertrag, nicht den ganzen Atlas-Commit. Scratch wurde entfernt.
- **Wissensschutz:** Das Manifest beweist lokale Bytegleichheit, nicht die Identität des menschlichen Prüfers. Werden Datei und Manifest zusammen ersetzt, fehlt eine unabhängige Vertrauenswurzel (`0fbdc49`). Ein strukturelles Kùzu-Fallback ist im Test kein vollständiger Index. In keinem dieser Fälle ist eine Produktionsfreigabe abzuleiten.

## 5 · Fachrollen und Ergebnisbelege

| Rolle | Konkreter Beitrag | Evidenzgrenze / offener Punkt |
|---|---|---|
| Coordinator | Beiträge integriert; Tests wiederholt; ursprünglichen Atlas samt Quellen, CLI und Tests in Git aufgenommen; Zustandsorte abgeglichen. | Ließ Claims ohne Heartbeat ablaufen; mehrere frühere Aussagen vermischten lokale Arbeit und Installation. Ein Kommentar repariert weder Repo-Zeiger noch Deployment. |
| Indexer | Master-Gap-Matrix, Verbraucher- und Quelleninventar; in diesem Auftrag Sichtbarkeitsprüfung für die Übergabe. | Bericht zu 4.569 Masterzeilen ist revisionsgebunden an `a87fc4d`, keine Live-Verifikation jeder Aussage. |
| Knowledge Engineer | Codewissen-Reader `18aa072`; synthetische Auswahl `58077f0`; gekoppelte Index-/IPC-Regression `0ef8af2`. | Lokale Tests belegen Prozess-/Dateiverträge, nicht den Zustand der Produktionsgraphen. |
| Framework Engineer | Trace-Fehlerbehandlung `ef552fb`, getrennte Generator-/Consumer-Korrektur `0c5ff01`; Review zur Leontief-Orientierung und zu fehlenden Aufwandseinheiten. | Formatprüfung ist kein nativer Test. Fremder uncommitteter Entwurf in `fuzz.rs` ist kein Release. |
| Evidence Reviewer | Unabhängige Gegenproben zu DEFREF, Store-Freigaben, Atlas und Reward; getrennte Zählung von Skip, Abwahl und PASS. | Negativtest beweist keine positiven E2-/E3-Fälle. Insbesondere keine bestätigte Fehlerzahl aus Crashlogs. |
| GCP Operator | IAP-/Guest-Diagnosen, isolierte Python-Hygiene- und Atlas-Tests, Betriebsmessungen, Platten-/Snapshot-Inventar. | Compute-Zugriff ist keine Shell. IAP meldete vor dem Gastzugang `4033`; neuere Rust-Builds nicht VM-verifiziert. |
| Azure/DevOps | Paket-/CI-Abgleich, Offline-BQ-Herkunft, Azure-Zielinventar und unabhängiger Board-Readback. | Ein Quellen-Collector lief ins Timeout, kein Ergebnis daraus. Keine Cloud-Parität aus lokalen Hashes und kein Azure-Rollout. |

**Beispiele eindeutiger OpenClaw-Rückläufe (Run-Präfixe, keine Git-Autorenzuordnung):** `28c6140b` Index-/Reader-Inventar; `5c334b73` VM/Graph-Sichtbarkeit; `5cd52ca7` Speicher-/Evidenzfluss; `946431c0` BQ-/Zeitprovenienz; `fbf6f4fe` Atlas-Schema; `c8efa640` Aufwandsmodell; `1aa1a5b1` Atlas-Abnahme; `b8c16711` Quellenauftrag Timeout; `a218789f` Store-Gegenprobe; `2305b840` VM-Ressourcen; `7233032d` synthetische Auswahl; `d0b059e9` Framework-Review; `7563bb70` acht isolierte Atlas-VM-Tests; `773181c1` unabhängige Rust-Gegenprobe; `3b401e22` Azure-Inventar; `192b2117` GCP-Inventar. Detailregister weiter unten. Historische Berichte oder zeitversetzte identische Abschlussmeldungen sind keine zusätzlichen Testläufe.

## 6 · Betrieb, Leistung und Datenbestand

- **GCP, letzter belegter Gast-Snapshot 23.11. 13:00:47 UTC:** sechs laufende Anwendungsdienste, jeder `NRestarts=0`; beide lokalen Metrikendpunkte HTTP 200. 96.550 MiB RAM gesamt, 52.805 MiB verfügbar; 6.212 von 16.383 MiB Swap belegt. Der Füllstand ist keine Swap-Rate. Spätere Gastsicht fehlte. Weder ein notwendiger Neustart noch die heutige Datenfrische sind daraus belegt.
- **Speicher sind nicht addierbar:** historisch Kùzu L1 rund 7.189 Knoten / 104.475 Kanten; L2 separat rund 4.837 / 6.233; SQLite-Graphspiegel rund 120.161–130.699 Knoten; VM-Neo4j rund 19.494 Knoten / 26.943 Beziehungen. Sophia etwa 8.739–9.782 Episoden; Cognee etwa 15.745–17.922 Ereignisse. Unterschiedliche Zeitpunkte, Datenmodelle und teilweise Projektionen derselben Daten. Keine neue produktive Zählung, Sicherung oder Wiederherstellung in diesem Auftrag.
- **W1 ist nicht 28C:** GCP-Metadaten zeigen 250 GB Boot plus vier Daten-/Archivplatten (35/30/30/100 GB, an dieser VM lesend). Vorhandene Snapshots stammen nicht alle vom selben Zeitpunkt. Die neue Azure-Importplatte ist noch kein Backup. Ohne Quellmanifest, Konsistenzpunkt, Kosten-/Writer-Übergabe und Wiederherstellungstest keine Migration behaupten; keine laufende Datenbankdatei als gesicherte Transaktion behandeln.
- **Memory/Board/Git:** Die semantische Suche war wegen einer ungültigen geerbten Embedding-Providerkennung nicht verfügbar; Zugriff auf Karten und Git funktionierte separat. Weder private Agenten-Notizen noch Progress Cards werden dadurch zu einem replizierten Projektstand. Vier unabhängige Peer-Readbacks sind auf der Sync-Karte dokumentiert. Keine Zugangsdaten oder privaten Protokolle in diese Übergabe übernehmen.

## 7 · Übernahmeplan mit Abschlusskriterien

1. **Koordination (Coordinator):** eine gemeinsame Sync-Karte verwenden. Vor Änderung von `coordination.json`, `progress.json` und Agentenkommunikation einen Writer bestätigen; danach in derselben geprüften Änderung neuen 28C-Status samt auflösbarem Pointer anlegen, historische Abnahme erhalten. Keine einzelne private Karte zum Systemstatus erklären.
2. **Reproduzierbarkeit (Indexer + Reviewer):** für Übergaben Revision, Umgebung, geprüfte Dateien, Befehl, Exit und ausdrücklich nicht getestete Teile notieren. Ein Build aus dem gelieferten Worktree darf keinen ungetrackten Import brauchen. Shared IDs und Duplikate anhand eines harmlosen Dokumentationsdatensatzes prüfen.
3. **Atlas-Fachtest (Knowledge + unabhängiger Reviewer):** eine revisionsgebundene Dokumentationsänderung zum Stichtag lesen; direkten, indirekten und Gesamtaufwand als *Szenario* ausgeben; fehlende Koeffizienten als unbekannt behandeln, nicht aus `touches` erraten. Vergleich gegen einfache Baseline anhand späterer realer Reviewzeiten, bevor von Prognoseleistung gesprochen wird.
4. **Betriebsabnahme (ein VM-Operator):** auf dem benannten Zielhost Release-ID und Hashes lesen, denselben Doku-Fall nach Prozessneustart wiederfinden, anschließend Protokoll, Kosten und Rücknahmeweg auf der Karte nachweisen. Erst das ist ein Betriebsnachweis für diesen Dienst. Kein automatischer Schluss auf andere Frameworks oder Datenbanken.
5. **W1 separat:** Autorisierung, vorhandene Zielplatten und Quellkonsistenz klären. Ein wiederhergestellter Datenstand muss IDs, Revisionen und Zeilen-/Kantenzahlen der jeweiligen Datenbank getrennt belegen. Hier wurden keine Cloud-/VM-Schreibvorgänge ausgelöst.

**Übergabeformat pro künftigem Ergebnis:** `Paket · Karten-ID · fachlicher Owner · Parent/Run · Quellrevision · Dateipfade · Umgebung · Test/Exit · beobachtete Wirkung · offene Grenze · nächster Owner`. Ein einziger Eintrag auf der gemeinsamen Karte mit Verweis auf Git, kein neues privates Status-Markdown je Agent.

## 8 ? Sauberer Wiederaufbau – in dieser Übergabe tatsächlich ausgeführt

Im neu angelegten Worktree `C:\Users\User\Desktop\Shadow1-PKG28C-Uebergabe`, auf Basis `29dc342`, ohne Kopieren unversionierter Projektdateien:

```text
python -B -m unittest discover -s research/quality_atlas -p "test_*.py"    – 30 bestanden (8,567 s)
python -B research/quality_atlas/five_conditions.py --test                – 2 zusätzliche Designprüfungen bestanden
python -B research/quality_atlas/effort_leontief.py research/quality_atlas/effort_scenarios.json
→ scenario_only=true; residual_max=0.0; gesamt [4.0, 3.0, 0.75] h; Exit 0
```

Der neue Baum enthielt 19 versionierte Atlas-Dateien und war vor den Tests sauber. Diese Abnahme gilt für Windows/Python und die Doku-Szenarien, nicht für Cloud-Replikation. Keine neuen Dienste, keine Paketinstallation, kein Push und keine PR. Der Dokumentationscommit wird auf der bestehenden Workboard-Karte referenziert, nicht zirkulär in seinem eigenen Inhalt.

## 9 – OpenClaw: sichtbare Sitzungen und Elternbezug

Quelle: zwei Metadatenabfragen des Indexers, `activeMinutes=2880`, einschließlich archivierter Sitzungen. Erster Lauf 57 sichtbar; zweite Erhebung mit zusätzlichem Registerauftrag 58 Zeilen. Das ist ein Sichtbarkeitsfenster nach letzter Aktivität, nicht die Anzahl aller jemals gestarteten Runs. Die Sicht ändert sich während der Abfrage. Nachstehend die vom Indexer gelieferten IDs; die beiden Register-Collector sind inzwischen als erledigt eingesammelt. Fehlender Parent heißt „nicht ausgewiesen“,  nicht „sicher selbständig“. Wo kein abweichender Status angegeben ist, meldete die Liste `done` für die Sitzung, nicht zwingend Erfolg ihres Arbeitspakets.

| Rolle | Sitzungs-ID – Auftrag (Parent in Klammern, falls sichtbar) |
|---|---|
| Koordination | `57ea8c5f` Hauptsitzung (laufend bei Erhebung); `44a7b615` 25C-Gegenprüfung; `84441d29` Projektausführung; `8695ec17` offene Git-Änderungen; `9cce688b` Fachrecherche; `e21a2b60` 22/23-Status; `a7787f0a` Dashboard (57ea8c5f, Status offen); `20682acc` Partnerabgleich; `10f81822` Azure-/Modellinformationen (57ea8c5f); `agent:main:vm-2f193040` ohne Titel; `2208f7e3` Praxisprüfung; `5e1ec1a1` E2E-Prüfung; `7d456c41` Live-Verifikation (Status `killed`, Ursache nicht belegt). |
| Indexierung | `132264f7` Hauptsitzung; `2213c693` Master-Audit; `075b916d` Lücken-/Claimkarte (ca2592ca); `3d4c5ab9` Wissensspeicher; `b74bfda2` Image-/Bucket-Inventar; `2c9b1d5a` Projekt-/Bucket-Inventar; `27997e5a` PC-/Jetson-Inventar (Status offen); `093100a3` ohne Titel (57ea8c5f); `7344f457` Sitzungsregister (57ea8c5f). |
| Evidenzprüfung | `573c6d61` Hauptsitzung; `9d3bb26d` Fortschrittskarte (44a7b615); `1f2cd967` Evidenz-Gate (ca2592ca); `7f0864f6` PKG-24; `e814b7c7` Registry; `7ec63ea2` Schlussprüfung; `a36248e7` Python-Prüfung; `07ced4ee` Python-Nachprüfung; `7d87b4a7` Rust-Prüfung; `62defd09` Vorprüfung (Status offen). |
| Framework | `5450b74b` Hauptsitzung (failed); `e2ea4499` PKG-25A; `a3fe4da1` Gegenlauf; `92a70d05` PKG-24A; `4303aaeb` Pyth; `ae7a3563` Pyth-Tests; `04b123db` PKG-22/23 Blocker II; `9faa489d` Blocker; `4d5f183a` Rust/Movy. |
| GCP | `ca2592ca` Hauptsitzung; `f9fc9758` VM-Stufe 1; `fc0f9fe4` Canary; `5b1b72ea` Bucket-Inventar; `67510271` VM-/UCB-Prüfung; `dfc87b24` PKG-24 Canary/Gesundheit; `b3cd8d1b` Sync/Gesundheit (Status offen). |
| Knowledge | `c69a6ac5` Hauptsitzung; `dbfe4be8` Memory/Plugin (44a7b615); `a73b252a` PKG-25B; `d01ccb5f` PKG-24B; `cc630d27` Registry/BQ; `190ef853` Testkorrekturen; `adf5ce10` Python-Blocker; `3357fce8` Restarbeiten; `5a8b7bf7` Python-Korrekturen. |
| Azure/DevOps | `69ba58ca` Hauptsitzung. Weitere referenzierte Collector-Runs siehe §5; Sitzungszählung und Collector-Zählung nicht addieren. |

## 10 – Antigravity: Partnerregister und Belegstellen

Nur lesend aus `members.json` und `board.jsonl`, Stand bis #326. Boardzeiten sind als lokale Zeit ohne eigenen Offset gespeichert; hier nach Projekt-Ortszeit interpretiert. 63 Mitgliedseinträge; 295 Mitteilungen im Fenster, von 54 verschiedenen Absendernamen. Keine Mitteilung ist kein Beweis für Inaktivität. Sequenzen sind Fundstellen im Partnerboard, keine Git-Autorenschaft.

| Partnerrolle | Anzahl | Board-Sequenzen im Fenster |
|---|---:|---|
| `coordinator` | 112 | 32, 33, 34, 35, 36, 42, 44, 45, 46, 47, 48, 49, 53, 56, 60, 61, 62, 64, 65, 66, 67, 68, 69, 70, 71, 72, 74, 75, 76, 77, 78, 87, 88, 89, 90, 91, 93, 94, 95, 96, 99, 100, 101, 111, 115, 116, 118, 121, 122, 125, 126, 128, 129, 131, 133, 135, 137, 138, 139, 140, 145, 146, 147, 148, 149, 158, 159, 163, 177, 194, 195, 201, 205, 206, 207, 210, 222, 223, 225, 226, 228, 234, 235, 237, 239, 241, 244, 246, 248, 249, 253, 259, 261, 265, 269, 272, 277, 282, 285, 287, 291, 294, 300, 301, 305, 313, 314, 318, 319, 320, 322, 325 |
| `core-search` | 3 | 160, 167, 254 |
| `ctrldocs` | 1 | 39 |
| `ctrldocs-2` | 5 | 144, 256, 274, 288, 312 |
| `ctrldocs-v2` | 2 | 102, 185 |
| `denksystem-check` | 2 | 108, 215 |
| `desk-pdf-md` | 1 | 114 |
| `dl-pdf-md` | 1 | 85 |
| `docsindex` | 0 | – |
| `docsindex-2` | 2 | 132, 164 |
| `docsindex-v2` | 2 | 110, 120 |
| `fw-bq-check` | 4 | 83, 218, 221, 230 |
| `gitops` | 17 | 41, 43, 63, 113, 176, 193, 204, 220, 247, 255, 258, 267, 276, 284, 290, 299, 310 |
| `history` | 0 | – |
| `history-2` | 5 | 127, 170, 260, 304, 321 |
| `history-v2` | 2 | 92, 119 |
| `inventory` | 0 | – |
| `inventory-2` | 2 | 130, 166 |
| `inventory-v2` | 2 | 104, 183 |
| `master` | 0 | – |
| `master-2` | 1 | 156 |
| `master-v2` | 3 | 82, 124, 306 |
| `mathgraph` | 0 | – |
| `mathgraph-2` | 4 | 123, 171, 214, 232 |
| `mathgraph-v2` | 2 | 79, 180 |
| `monitor` | 1 | 190 |
| `ocresearch` | 0 | – |
| `ocresearch-2` | 2 | 136, 169 |
| `ocresearch-v2` | 2 | 107, 187 |
| `openclaw` | 2 | 38, 50 |
| `openclaw-2` | 1 | 155 |
| `openclaw-v2` | 3 | 84, 173, 208 |
| `pkg-autonomy` | 4 | 73, 189, 224, 317 |
| `pkg-cpg-movy` | 2 | 86, 217 |
| `pkg-engine` | 1 | 58 |
| `pkg-engine-2` | 2 | 153, 213 |
| `pkg-engine-v2` | 8 | 105, 161, 198, 202, 236, 243, 264, 279 |
| `pkg-memory` | 1 | 54 |
| `pkg-memory-2` | 3 | 151, 298, 311 |
| `pkg-memory-v2` | 3 | 81, 188, 308 |
| `pkg-movy` | 1 | 51 |
| `pkg-movy-2` | 2 | 150, 316 |
| `pkg-movy-v2` | 10 | 103, 182, 227, 238, 262, 278, 292, 297, 303, 324 |
| `pkg-ops` | 1 | 52 |
| `pkg-ops-2` | 4 | 152, 212, 231, 280 |
| `pkg-ops-v2` | 2 | 106, 178 |
| `pkg-rust` | 2 | 55, 57 |
| `pkg-rust-2` | 2 | 154, 172 |
| `pkg-rust-v2` | 8 | 80, 174, 196, 240, 242, 263, 281, 293 |
| `pkg-vm` | 10 | 191, 199, 211, 251, 268, 271, 273, 286, 323, 326 |
| `platforms` | 0 | – |
| `platforms-2` | 5 | 142, 229, 295, 296, 309 |
| `platforms-v2` | 4 | 97, 181, 302, 315 |
| `prerevert` | 0 | – |
| `prerevert-2` | 1 | 141 |
| `prerevert-v2` | 2 | 109, 186 |
| `rules` | 1 | 37 |
| `rules-2` | 1 | 143 |
| `rules-v2` | 2 | 98, 117 |
| `verifier` | 19 | 40, 59, 112, 157, 162, 175, 192, 197, 200, 203, 209, 219, 245, 252, 257, 266, 275, 283, 289 |
| `wiring` | 0 | – |
| `wiring-2` | 5 | 134, 168, 184, 216, 270 |
| `wiring-v2` | 5 | 165, 179, 233, 250, 307 |

## 11 – Git-Register: 58 Commits

Alle von den lokal vorhandenen Refs erreichbaren Commits im festen Zeitfenster; Datum = Committerzeit. Originalbetreff als Git-Metadatum, nicht als Nachweis eines produktiven Befunds. Git-Autor ist der eingetragene Name, keine nachträglich angenommene KI-Mitautorenschaft. Details und Dateien je Zeile mit `git show --stat <SHA>` abrufbar.

| SHA | Zeit | Git-Autor | Betreff |
|---|---|---|---|
| `bca606b` | 2026-11-21T22:53:16+01:00 | shadowbasar | docs(master-49): master synthesis, execution-first agent rules and control-doc alignment (2026-11-21) |
| `4739de4` | 2026-11-21T22:59:33+01:00 | shadowbasar | chore(p3-baseline): freeze uncommitted P3 worktree changes before PKG-01..12 execution (2026-11-21) |
| `549c99e` | 2026-11-21T23:27:25+01:00 | shadowbasar | feat(pkg-01-11): wire grounded SMT queue, Movy extra-sources/cognition hints, Gate-B 0.9346, UCB 0.95, Kuzu W2/upgrades, coupled PARALLAX, Sophia provenance & telemetry (2026-11-21) |
| `3b5fbd3` | 2026-11-22T00:31:02+01:00 | shadowbasar | feat(pkg-13-14): wire Kuzu AST/CFG/CPG, Movy SQLite ingest, all 10 Movy CLI wrappers and autonomous non-triplet multi-pool invariants (2026-11-22) |
| `6be8d8a` | 2026-11-22T01:17:29+01:00 | shadowbasar | feat(pkg-15-16): restore 28 local crates + monitor.rs, wire Python Denksystem P-1..P-6 bridges, OpenClaw model-router/gpt-6.2-astra alignment, Master §49.14-17 and swarm protection rules (2026-11-22) |
| `3515dd0` | 2026-11-22T01:38:38+01:00 | shadowbasar | docs(pkg-12): record VM build, test, canary readback and PKG-01..PKG-16 verification evidence (2026-11-22) |
| `2a498af` | 2026-11-22T02:37:10+01:00 | shadowbasar | docs(reports): add Antigravity swarm reports 01-12 (a30795c5) as repo copy for OpenClaw/Codex agents (2026-11-22) |
| `ab61bb5` | 2026-11-22T02:41:08+01:00 | shadowbasar | feat(pkg-17): close F-33..F-40 live dataflow gaps — non-destructive IPC merge, 21-target mainnet objects, non-zero SMT guards, lockfree Kuzu fastpath and MovyJsonSeed PARALLAX verifier (2026-11-22) |
| `44ba47f` | 2026-11-22T03:01:41+01:00 | shadowbasar | fix(pkg-17): filter JSON-encoded Movy stdlib crash seeds and isolate SHM_IPC in supervision test (2026-11-22) |
| `8f57fd2` | 2026-11-22T03:38:36+01:00 | shadowbasar | test(defref): verify isolated receipt contracts and document VM prerequisites |
| `4dae50a` | 2026-11-22T10:13:57+01:00 | shadowbasar | feat(pkg-18): close F-41..F-54 — real PARALLAX BCS replay, 41-pkg registry, Movy gRPC :9005 hydration, non-dummy Pyth/SMT separation and bandit/Skry recovery (2026-11-22) |
| `bea6d38` | 2026-11-22T10:35:27+01:00 | shadowbasar | fix(pkg-18): skip shared 0x6 Clock in Nemo flash venue disjointness test (2026-11-22) |
| `1c572fd` | 2026-11-22T10:40:03+01:00 | shadowbasar | docs(pkg-18): record PKG-18 live canary 8-link evidence and dispatch PKG-19 (2026-11-22) |
| `846546c` | 2026-11-22T11:06:00+01:00 | shadowbasar | feat(pkg-20): add Kuzu 64-dim CPG vectors, fail-closed index, Pyth telemetry, gRPC hydration receipt, adaptive 0-crash oracle mutation and cross-protocol PTB synthesis (2026-11-22) |
| `0d8d8fb` | 2026-11-22T11:27:37+01:00 | shadowbasar | docs(pkg-19-20): record PKG-19 protocol matrix and PKG-20 live canary 8-link evidence (2026-11-22) |
| `e9aabd4` | 2026-11-22T11:42:13+01:00 | shadowbasar | feat(pkg-21): close OpenClaw blindreview #1-#3, wire BQ/corpus 64-dim vector bank, discounted scheduler readback, ops-agent CPU fix and Movy static-analysis fallback (2026-11-22) |
| `7ffc45a` | 2026-11-22T11:59:07+01:00 | shadowbasar | docs(pkg-21): record PKG-21 blindreview closure, BQ/corpus vector bank and live canary 8-link evidence (2026-11-22) |
| `f6ee380` | 2026-11-22T23:23:22+01:00 | shadowbasar | fix(controller): enforce confirmed-only Graphnosis rules and Foundry-only monitor allowlist |
| `9eb1ee5` | 2026-11-22T23:23:33+01:00 | shadowbasar | feat(pkg22-pkg23): harden F-A..F-D fail-closed consumers, Movy closure+Laws 2-4, Kuzu CpgVectorNode, 4D MAP-Elites, BQ TVFs, Zero-Belobog & ops-agent billing guard |
| `5f5b092` | 2026-11-23T00:19:35+01:00 | shadowbasar | fix(movy): exclude 0x6 Clock shared object from static-analysis MovePackage closure |
| `9f6f82d` | 2026-11-23T00:31:59+01:00 | shadowbasar | feat(pyth-registry): add fail-closed local :9005 PriceInfoObject reader, RO mainnet registry merge & E1 offline BQ manifest |
| `a87fc4d` | 2026-11-23T01:02:42+01:00 | shadowbasar | feat(pkg24): wire GAP-M5/M7/M10 feedback loops, disable otelopscol logging pipeline, and record PKG-22/23 Canary #326 status |
| `8cc706b` | 2026-11-23T07:11:36+01:00 | shadowbasar | fix(memory): distinguish absent and invalid penalty snapshots from parity |
| `2dee06f` | 2026-11-23T07:24:34+01:00 | shadowbasar | feat(reports): verify dated export subsets without importing data |
| `ce38ee9` | 2026-11-23T07:45:18+01:00 | shadowbasar | feat(reports): bind local export receipts to the manifest bytes |
| `3f938a1` | 2026-11-23T07:49:15+01:00 | shadowbasar | docs: record offline export receipt verification on shadow-control |
| `b717b5a` | 2026-11-23T08:03:04+01:00 | shadowbasar | feat(reports): check declared export row counts against hash-bound arrays |
| `af5e987` | 2026-11-23T08:08:42+01:00 | shadowbasar | docs: record row-count and VM CLI checks |
| `581ef27` | 2026-11-23T08:13:02+01:00 | shadowbasar | fix(reports): reject non-string digest metadata before normalization |
| `9434501` | 2026-11-23T08:29:02+01:00 | shadowbasar | test(defref): exercise Python and Rust receipt transport with reopened SQLite |
| `f9332f4` | 2026-11-23T10:13:43+01:00 | shadowbasar | fix(packaging): declare FastAPI for web evidence tests |
| `e18c36a` | 2026-11-23T10:25:08+01:00 | shadowbasar | fix(telemetry): read orchestrator Pyth feed mapping values |
| `18aa072` | 2026-11-23T10:37:09+01:00 | shadowbasar | feat(knowledge): bind static Codewissen selection to persisted revision |
| `cad12b8` | 2026-11-23T10:37:22+01:00 | shadowbasar | test(solver): expose ungrounded corpus injection fallback |
| `43e59e1` | 2026-11-23T10:38:35+01:00 | shadowbasar | feat(reports): bind offline BigQuery export to consumer seed readback |
| `ef552fb` | 2026-11-23T10:39:15+01:00 | shadowbasar | fix(movy): fail closed when trace lacks transaction or prior checkpoint |
| `0c5ff01` | 2026-11-23T10:46:01+01:00 | shadowbasar | fix(solver): reject ungrounded witness corpus injection |
| `0a58ea0` | 2026-11-23T11:00:53+01:00 | shadowbasar | docs(plan): reconstruct architecture and record source-bound PKG-25 gaps |
| `8d45098` | 2026-11-23T11:02:29+01:00 | shadowbasar | docs(evidence): record VM hygiene tests with byte-bound source identity |
| `cc4456c` | 2026-11-23T11:03:13+01:00 | shadowbasar | docs(plan): pinpoint PKG-25 sync and audit bypasses |
| `b143eae` | 2026-11-23T11:32:43+01:00 | shadowbasar | feat(evidence): distinguish unverified E1 from proven patched-control FP |
| `b224cf0` | 2026-11-23T11:41:52+01:00 | shadowbasar | fix(reports): bind offline receipt export filename to requested table |
| `4c8d781` | 2026-11-23T12:50:05+01:00 | shadowbasar | test(math): exercise bounded Leontief scenario and unstable guards |
| `e3abc5c` | 2026-11-23T12:51:07+01:00 | shadowbasar | fix(graph): keep unverified gate rejects hypothesized |
| `a723482` | 2026-11-23T12:51:55+01:00 | shadowbasar | docs(math): record Leontief execution and missing production consumer |
| `dc7b2dc` | 2026-11-23T13:11:49+01:00 | shadowbasar | feat(atlas): add review-effort Leontief scenario with fail-closed guards |
| `776a2b0` | 2026-11-23T13:12:37+01:00 | shadowbasar | docs(plan): detail defensive ASI-Arch specialist swarm and atlas cartography |
| `87fc75e` | 2026-11-23T13:26:45+01:00 | shadowbasar | fix(evidence): reject vacuous Move regression and align Cognee penalty tests |
| `f031358` | 2026-11-23T13:30:11+01:00 | shadowbasar | test(evidence): quarantine historical eight-coupling tautological regressions |
| `4efe773` | 2026-11-23T13:44:58+01:00 | shadowbasar | fix(knowledge): hash-bind pending verification store records |
| `94fe326` | 2026-11-23T13:52:10+01:00 | shadowbasar | feat(knowledge): withhold pending records behind hash and review gate |
| `0fbdc49` | 2026-11-23T13:55:38+01:00 | shadowbasar | docs(evidence): bound PKG-28C store integrity to pending review |
| `58077f0` | 2026-11-23T14:01:20+01:00 | shadowbasar | test(atlas): bound synthetic effort candidate selection contract |
| `7c945e9` | 2026-11-23T15:56:07+01:00 | shadowbasar | fix(audit): defer bandit reward until evidence passes gates |
| `e6ed75c` | 2026-11-23T16:12:14+01:00 | shadowbasar | fix(knowledge): reject duplicate IDs in hash-bound store |
| `0ef8af2` | 2026-11-23T18:23:55+01:00 | shadowbasar | test(kuzu): bind full index lookup to isolated IPC receipt |
| `c1fdaab` | 2026-11-23T21:40:08+01:00 | shadowbasar | docs(evidence): bind PKG-28C VM and storage claims to dated readbacks |
| `29dc342` | 2026-11-23T22:17:17+01:00 | shadowbasar | feat(atlas): track original quality atlas and provenance fixtures |

## 12 – Offene Dateien und Grenze der Vollständigkeit

Die folgenden bereits versionierten Dateien hatten zum Stichtag lokale Änderungen gegenüber HEAD; sie sind **nicht** Inhalt der sauberen Übergabe. Keine Zuweisung an eine Person allein anhand von Zeitstempeln.

- `docs/00-AGENT-COMMUNICATION.md`
- `docs/00-PROGRESS.md`
- `docs/coordination.json`
- `docs/progress.json`
- `edge_memory/kuzu_cpg_engine.py`
- `external_frameworks/movy/crates/movy/src/sui/fuzz.rs`
- `implementation_plan.md`
- `rust_controller/src/bandit_policy.rs`
- `rust_controller/src/invariant_synthesizer.rs`
- `rust_controller/src/main.rs`
- `rust_controller/src/scheduler.rs`
- `scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py`
- `scripts/monitoring/shadow_prometheus_exporter.py`
- `scripts/movy_dual_solver_sync_orchestrator.py`
- `scripts/pyth_price_info_reader.py`
- `scripts/shadow_movy_l0_l9_engine.py`
- `src/sui_audit_workflow/combinatorics_engine.py`
- `src/sui_audit_workflow/nonlinear_graph_engine.py`
- `tests/test_pyth_price_info_reader.py`

Weitere **nicht versionierte Markdown-Berichte in `docs/reports/`** zum Inventurzeitpunkt (nur Fundstellen, keine stillschweigende Übernahme):

- `docs/reports/2026-11-22-antigravity-activation-prompt.md`
- `docs/reports/2026-11-22-consumer-gap-execution-plan.md`
- `docs/reports/2026-11-22-hermes-readiness.md`
- `docs/reports/2026-11-23-atlas-batch-0428.md`
- `docs/reports/2026-11-23-jetson-kuzu-direct-0428.md`
- `docs/reports/2026-11-23-jetson-source-inventory-0428.md`
- `docs/reports/2026-11-23-neo4j-direct-0428.md`
- `docs/reports/2026-11-23-quality-atlas-vm.md`
- `docs/reports/2026-11-23-snapshot-zeitbelege.md`
- `docs/reports/2026-11-23-status-bericht-owner.md`
- `docs/reports/pkg20-blind-verification-20261122.md`

Weitere lokale Arbeitsprodukte u. a. unter `research/atlas_batch_pilot`, `research/version_map_pilot`, `artifacts/` und in privaten Agentenbereichen. Private Nachrichten, Datenbanken, Schlüssel und Clouds wurden nicht eingesammelt. Vollständig ist das Git-Register innerhalb des benannten lokalen Ref-/Zeitfensters; für nicht sichtbare Agentenarbeit, weitere Hosts und nicht versionierte Zwischenstände ist keine Vollständigkeit belegbar.
