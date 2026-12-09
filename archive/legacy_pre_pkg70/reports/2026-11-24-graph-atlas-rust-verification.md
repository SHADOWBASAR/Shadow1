# SHADOW Graph-, Atlas- und Rust-Prüfstand

Stand 24.11.2026. Lokaler Windows-Arbeitsbaum auf Basis von `44092ae` mit ausstehenden Änderungen. Die Ergebnisse gelten für den dabei gelesenen Arbeitsbaum. Der getrennte [GitLab-Vergleichscommit](https://gitlab.com/antifalse-group/Shadow1/-/commit/0484da0c6fcd655400c4cc7fe2b42ab9ed9bc357) enthält nur die Drei-Engine-Probe. Architekturbezug: Vollplan §§17–18, 24–25 und Implementierungsplan §§31.17.19–20.

| Prüfung | Umfang und Ergebnis | Offene Abdeckung |
|---|---|---|
| Python-Referenzen | `test_atlas.py`, `test_effort_leontief.py`, `test_evidence_cube.py`, `test_release_learning.py`, Batch-Pilot, Versionspilot, synthetische Leontief-Szenarien, Offline-Zeitreihen, Knowledge-Store-Reader und Snapshot-Zeitstempel. **57 Tests und 31 Subtests bestanden** in 14,80 s. | Gemeinsamer Quellenstand für alle Engines und der verbundene Rust-Verbraucher. |
| Schema und Numerik | `tests/test_pkg24_semantic_loop_leontief_and_otel.py` mit Selektor `semantic_loop_schema_additive_idempotent or leontief`. **11 Tests bestanden** in 3,47 s. | Der Testbericht belegt ausgewählte isolierte Aufrufe. |
| Drei Engines | Kùzu 0.11.3, real-ladybug 0.15.3, ArcadeDB embedded 26.11.1.post3. Zwei gerichtete Abhängigkeiten nach Wiederöffnung identisch. Arrow-Roundtrip und Lösung [1, 0,5, 0,2], Residuum 0 bei allen. | Serveradapter, Atlas-Zeitabfragen, Mischlast, Ausfall und Recovery. |
| Rust | `cargo test --locked --offline --manifest-path crates/graph-projection/Cargo.toml -p shadow-graph-projection -p shadow-graph-model -p shadow-graph-store -p shadow-evidence-store`. Vier Crates gebaut. **Ein Test bestanden** in graph-projection. Die übrigen drei hatten null ausgeführte Tests. | Ein mit realem Arrow-Batch verbundener Leser bleibt unbelegt. Der bestandene Rust-Test prüft die Initialisierung der Adjazenzdarstellung. |

## Vergleichsmatrix für §25

1. Eine freigegebene Quellenkopie mit einem Versionswechsel, einer verspäteten Korrektur und kontrollierten Negativfällen als gemeinsamen Referenzstand verwenden. Skry-Fakten, Knowdit- und eigene Domänenquellen sowie einen zeitlich eingefrorenen BigQuery-Export jeweils mit Revision und Herkunft vergleichen. In diesem Lauf wurde die Quellenkopie nicht importiert.
2. Kùzu und Ladybug auf eingebettete Abfragen prüfen. ArcadeDB zusätzlich über den vorhandenen Serveradapter mit Graph-, Zeitreihen- und Vektorabfrage prüfen. Neo4j als PC-Serverreferenz einschließen. HelixDB für gefilterten Abruf mit Ranking, FalkorDB für Matrix- und Mehrleserlast und die Datalog-Optionen für nachvollziehbare Regelableitung getrennt beurteilen.
3. Den vorhandenen komplexeren Atlas-/Leontief-Pfad gegen unabhängige Referenzen für Matrixorientierung, Mehrschrittpfade, Stabilitätsgrenze, Residuum, Aktualisierung der Koeffizienten und Versionskorrektur prüfen. Laufzeitmessungen umfassen Datenzugriff, Queue, Transfer und Rücklesung.
4. Als Integrationsprüfung denselben Arrow-Batch dem tatsächlichen Rust-Leser übergeben. Passende Generation, veraltete Generation, beschädigtes Artefakt und doppelte Zustellung einzeln prüfen. Verhalten nach Wiederanlauf und die tatsächliche Verwendung des Ergebnisses protokollieren.

## CI-Start und Gerätemessung

GitLab wies den Start des vorhandenen Vergleichs mit `Identity verification is required in order to run CI jobs` ab. Azure DevOps antwortete beim lesenden Check mit `TF400813`. Die gespeicherte Codex-Cloud-Umgebung Shadow1 meldete `runnable: false`. Die Standardumgebung war ausführbar und ohne Repo-Zuordnung. Aus diesem Durchgang liegen lokale Testresultate vor. PC-/Jetson-/VM-Messungen, ein neuer Framework-Startbeleg und der vollständige Rust-Rücklauf bleiben ausstehend.


## Nachtrag nach erneuter Anmeldung

GitLab-Pipeline [3110675521](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3110675521) auf Commit 0484da0c6fcd655400c4cc7fe2b42ab9ed9bc357 und Job 18337589526 erfolgreich. Alle drei JSON-Artefakte einzeln gelesen. Kùzu 0.11.3, real-ladybug 0.15.3 und ArcadeDB embedded 26.11.1.post3 bestätigen dieselben Kanten nach Wiederöffnung, dieselbe Lösung [1, 0.5, 0.2] und Residuum 0. Dies ist Linux-Funktionsparität auf dem Dreiknoten-Referenzsatz. Der Job enthält keine vergleichende Leistungsmessung.

Lokal zusätzlich vier bestehende Tests zu Atlas-Batch, Sparse-Leontief und Adjoint, Defizitkaskade sowie Kalibrierung und atomarem Arrow-Export bestanden. In der aktuellen Arbeitskopie ruft Rust main.rs den Prior-Leser auf. Der Publisher schreibt snapshot_sha256 und checkpoint_seq in die Arrow-Schemametadaten. Der Leser konvertiert nur Zeilen und verwendet bei vorhandener JSON-Datei diese zuerst. Der gezeigte Pfad gleicht die Arrow-Metadaten nicht mit einer erwarteten Generation ab. Eine vorhandene ältere JSON-Datei kann deshalb den Arrow-Lesepfad verdecken. Das ist ein statischer Befund aus dem Arbeitsbaum. Ein durchgängiger Lauf mit dem Controller wurde hier nicht ausgeführt.

Azure DevOps antwortet weiterhin mit TF400813. Codex Cloud meldet Shadow1 weiterhin als nicht ausführbar. GitLab ist der bestätigte CI-Pfad für diese Probe.

## Übergabe an Schwarm und CI

Einstieg über den Vollplan §§25–26 und den Implementierungsplan §§31.17.19–20. Board #442 berichtet eine Abweichung beim README-Prüfwert des Planordners. In diesem Checkout fehlt der vom Board genannte Manifestabschnitt complete_directory_files. Vor einer Freigabe müssen beide Seiten den konkreten Manifestpfad, SHA-256 und Git-/Arbeitsbaumstand nennen. Der lokale README-Hash beginnt mit 6791a7170473.

| Fläche | Zuständigkeit für den vorgeschlagenen Vergleich | Abnahme |
|---|---|---|
| Bestehender Integrationscheckout feat/movy-01-06-integration | Die jeweiligen Eigentümer übernehmen ausschließlich ihre zugeordneten Änderungen. Der Coordination-Zeiger und Antigravity-Claims führen aktive Arbeit. | Jede Übernahme hat einen benannten Commit und zugehörige Testartefakte. |
| Saubere Prüfbasis 44092ae | Für reproduzierbare Referenztests. Neuere lokale Änderungen gelangen nach Prüfung als zugeordnete Commits in einen Prüflauf. | Status, Commit und Testumfang im Laufprotokoll. Die ältere main und der historische PKG-28C-Checkout sind eigene Referenzen. |
| Graph und Zeit | Ein Graph-Owner bindet die neun Strukturen aus §25.2 an denselben versionierten synthetischen Datensatz. | Gerichtete Kanten, identische IDs, historische Sicht nach Korrektur, Export und Wiederöffnung. |
| Atlas und Leontief | Ein Mathematik-Owner hält die Referenzlösung und Matrixorientierung, Versionsgrenze, Residuum, Pfadbeiträge und Aktualisierung fest. | CPU-Referenz für gleiche und geänderte Generation sowie eindeutiger Fehlerstatus bei unvollständigen oder instabilen Eingaben. |
| Rust-Datenvertrag | Ein Rust-Owner für den isolierten Verbraucher und ein eigener Reviewer. | Passende und veraltete Generation, fehlendes Artefakt, doppelte Zustellung und Wiederanlauf separat prüfen. |
| GitLab, Azure DevOps und Codex Cloud | GitLab führt Linux-Graphparität aus. Azure DevOps prüft dieselbe Commit-ID nach Wiederherstellung des Zugangs. Der bestehende Cloud-Chat bearbeitet die isolierte Arrow-Referenz. | GitLab 3110675521 erfolgreich auf 0484da0. Azure DevOps weiterhin TF400813. Der Cloud-Chat wartet auf den Start seiner Umgebung. |

Zusätzlicher lokaler Test: sieben ausgewählte Fälle aus test_pkg31_multigraph_arrow_and_cpg_links.py bestanden. Sie prüfen in temporären Datenbeständen CPG-Kanten und Arrow-Export, Offline-Zeitreihen, Parität und PUMA-Status. Die Auswahl deckt sieben der zehn Fälle der Datei ab. PC, Jetson und VM verwenden anschließend dieselbe Referenz mit getrennt ausgewiesenen Geräteprofilen und Latenzen.

### Readback der Prüfbasis

Der verwaltete Prüf-Worktree liegt unter C:/Users/User/.codex/worktrees/shadow-graph-atlas-validation/Shadow1. Detached HEAD 44092ae und leerer Git-Status wurden geprüft. Der Atlas-/Evidence-Cube-/Aufwand-Leontief-Lauf im sauberen Checkout meldete 20 Tests und 17 Subtests bestanden. Der zusätzliche Versuch mit test_leontief_synthetic_scenario_20261123.py scheiterte bei der Testsammlung mit Exit 2. Das Testmodul importiert analyze_synthetic_dependency_amplification, das im nonlinear_graph_engine.py dieser Revision fehlt. Der bisherige grüne Arbeitsbaumlauf und der saubere Commit haben damit unterschiedliche Abdeckung.

Im bestehenden Integrationsarbeitsbaum baute cargo test --locked --offline den Rust-Controller und führte den gezielten Test only_confirmed_assertions_supply_rules_without_pruning_structure aus. Ein Test bestanden. Der Compiler meldete zwei Warnungen in main.rs zu einer überschriebenen Initialzuweisung und einer unbenutzten Funktion. Der Test belegt Graphnosis-Statusverhalten. Die Arrow-Generationsbindung im Controller sowie Leistungs- und Recovery-Parität über alle Graph-Engines bleiben offen.

### GitLab Linux: Graph, Atlas und Rust parallel

Pipeline [3110749320](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3110749320) meldet success auf CI-Commit 73a408a. Der CI-Zweig enthält die explizit kopierten Referenzdateien aus dem sauberen Prüfstand 44092ae. Graphparität für Kùzu, Ladybug und ArcadeDB ist grün. Atlas, Evidence Cube und Aufwand-Leontief liefern im JUnit-Artefakt 37 Einträge, entsprechend der Referenzsuite mit 20 Tests und 17 Subtests, ohne Fehler. Rust meldet einen bestandenen Test im isolierten Graph-Projektionscrate. Der erste CI-Anlauf scheiterte im Rust-Job an der Zuordnung zum übergeordneten Cargo-Workspace; ein eigener Workspace im Testmanifest löste den Fehler.

Der neue GitLab-Lauf ist eine reproduzierbare Linux-Referenz für drei getrennte Prüfungen. Offen bleiben der verbundene Atlas-zu-Rust-Durchstich, die zusätzlichen spezialisierten Engines, die Gerätemessungen und das Importproblem der umfangreicheren synthetischen Suite auf 44092ae. Azure DevOps antwortet weiterhin TF400813; der laufende Cloud-Chat meldet die Umgebung weiterhin als starting.

## Ausführungsplan für Kombinationen nach Antigravity §26

Die am 24.11. um 22:14 aktualisierte Repo-Fassung liegt unter docs/plans/antigravity-20261124. §§25–26 liefern Rollen, Datenpfade und Kandidaten. Als Testbasis dient der verwaltete Prüf-Worktree auf 44092ae. Aktuelle Arbeitsbaum-Tests bleiben separat ausgewiesen.

| Stufe | Eingabe und Ausgang | Test und Vergleich |
|---|---|---|
| 1. Laufzeit und native Schnittstellen | Gepinnte Frameworkrevision und harmloses eigenes Paket mit dokumentierter Ausgabe. | Je Framework Start, Version, Status, Schema und Consumer erfassen. Ein fehlendes Binary und eine nicht unterstützte Option als eigene Zustände testen. |
| 2. Domänenwissen | Versionierte eigene Dokumente, kuratierte Skry-/Knowdit-Fakten und eingefrorener BigQuery-Auszug. | Ohne Zusatzwissen, je Quelle einzeln und zusammen vergleichen. Quellen-ID, Version, widersprüchliche Fakten, zeitversetzte Korrektur und Duplikate prüfen. |
| 3. Vier fachliche Vergleichsarme | Gleicher Datensatz und gleicher Beobachtungsstichtag. | Direkte Werte als Basis, Atlas ohne numerische Kopplung, gekoppelte Rechnung mit fixierter Projektion, Atlas mit Kopplung. Erwartete Werte und Provenienz je Arm unabhängig prüfen. |
| 4. Python zu Rust | Versionierte Arrow-Datei mit Schema, Snapshot-Hash und Checkpoint im Testverzeichnis. | Python-Referenz und echter Rust-Verbraucher erhalten dieselben Daten. Gültige, veraltete, unvollständige und beschädigte Eingabe sowie Doppelzustellung und Neustart testen. JSON und Arrow gleichzeitig vorlegen, um die Formatpriorität sichtbar zu machen. |
| 5. Engine- und Gerätematrix | Dieselben Graphzeilen, Zeitsichten und Ausgabeinhalte je Kandidat. | Kùzu, Ladybug und ArcadeDB als erste Referenzgruppe, danach Neo4j, HelixDB, FalkorDB und Regelableitung nach ihrer vorgesehenen Rolle. Parität vor Last. p50/p95, RSS, I/O, Wiederöffnung und Übertragung auf PC, Jetson und VM protokollieren. |

Ausgeführt wurde eine zusätzliche lokale Ablation mit dem vorhandenen dokumentationsbezogenen Aufwandsszenario. Ohne Kopplungskoeffizienten ergeben sich an beiden Stichtagen 5,00 h Gesamtaufwand und 0 h Übersetzung. Mit bis zum 23.11. beobachteten Koeffizienten ergibt sich 7,00 h und 0 h Übersetzung. Am 24.11. ergeben sich 7,75 h und 0,75 h Übersetzung. Alle vier Rechnungen hatten Residuum 0. Die Probe verbindet Stichtag und Koeffizientenwahl. Der vollständige Vier-Arme-Vergleich mit kontrollierten Quellen und Rust-Leser bleibt offen.

Der Rust-Graphnosis-Regressionstest wurde erneut mit Lockfile und offline ausgeführt: 1 bestanden, zwei Warnungen in main.rs. GitLab 3110749320 bleibt der bestätigte Linux-CI-Stand. Der erneute SSH-Versuch zum bestehenden Codespace scheiterte vor der ersten Remote-Anweisung beim Start des SSH-Servers. Azure DevOps antwortete TF400813. Der bestehende Codex-Cloud-Chat meldete zuletzt eine startende Arbeitsumgebung.

## Cloud-Readback und Zuordnung der Leistungstests

GitHub-Repo SHADOWBASAR/Shadow1 ist über die CLI lesbar. Der Codespace wird als Available aufgelistet. Der letzte SSH-Versuch scheiterte beim SSH-Serverstart. GitLab 3110749320 ist grün. Azure-CLI ist im Abonnement angemeldet, Azure DevOps antwortet weiterhin TF400813. Ein vorhandener GitHub-Serviceanschluss für eine Pipeline belegt keine Rechte der Azure-CLI-Identität.

Azure shadow-control in eastus ist erreichbar über Azure Run Command. Beobachtet wurden 8 vCPUs, 64.244 MiB RAM und kein Swap. Der geprüfte Pfad /mnt/shadow-stage/Shadow1 ergab keinen Git-Checkout. GCP shadow-control ist per IAP-SSH erreichbar und meldete 12 vCPUs, 96.550 MiB RAM, 6.207 MiB belegten Swap und Checkout a1a0df4. Der Prüf-Worktree steht auf 44092ae. Ein VM-Vergleich braucht dieselben kontrollierten Referenzartefakte und einen dokumentierten Lastzustand.

BigQuery shadow-511912 listet unter anderem shadow_asi_arch und sui_security_graph sowie historische Import-Datasets. Im aktuellen Dataset sind unter anderem dual_graph_nodes, dual_graph_edges, kb5_graphwissen und layer4_domain_knowledge_catalog sichtbar. Azure AI Search shadow-memory-search meldet Free und running. Cosmos agent-memory meldet decisions, progress, sessions und plan_chunks. Das ist Dienst- und Tabelleninventar. Es wurden keine Datenzeilen übertragen und kein Foundry-IQ-Retrieval gemessen.

Die erste lokale Timing-Probe auf 44092ae hat je Arm 200 Messungen nach 20 Warmläufen erfasst. Reine Aufwand-Rechnung auf drei Dokumentationskomponenten ergab Median/p95 23,3/41,6 µs für direkte Werte und 24,8/25,6 µs für die gekoppelte Variante. Beide Residuen 0. Die Stichprobe dient nur zur Prüfung der Messmethode. Sie umfasst weder IPC noch Hosttransfer und trägt keine Aussage über relative Engines oder VM-Durchsatz.

Reihenfolge für die ausführbare Messung: GitLab für revisionsgebundene Korrektheit. Azure als isolierter Laufkandidat nach Nachweis des Staging-Inhalts. GCP als Referenz für vorhandene Integration und gesonderte Lastmessung. Prüfgruppen umfassen Import, historische Abfragen, Vektorfilter, Zeitreihen, Solver, Datenübergabe, Wiederanlauf sowie RSS und p50/p95. Foundry-IQ-Abruf separat anhand bekannter Dokument-IDs und Quellenbelege testen. Cosmos bildet Sitzungs- und Entscheidungsdaten ab; BigQuery liefert eine eingefrorene und versionierte Quellenprojektion. Die Ressourceninventur hat keine Produktionsdaten geändert.

## Reproduzierbarer Leontief-Referenzfix

Der verwaltete Prüf-Worktree erhielt den lokalen Commit df29f8e auf fix/atlas-synthetic-reference. Ausgehend von 44092ae wurden ausschließlich die zwei bereits im Integrationsarbeitsbaum vorhandenen Funktionen für die numerische Abhängigkeitsreferenz und ihre Residuenkontrolle übernommen. Der bestehende kombinierte Lauf aus synthetischer Regression, Atlas, Evidence Cube und Aufwand-Leontief meldet 26 Tests und 17 Subtests bestanden. Die sechs zusätzlichen Tests decken die zyklische Referenz, instabile oder ungültige Eingaben und den isolierten Nullkantenfall ab. Git-Status im Prüf-Worktree nach dem Commit leer. Der Fix wurde in diesem Durchgang lokal committet. GitLab 3110749320 belegt weiterhin den separaten Linux-Referenzstand, nicht df29f8e.

### GitLab-Readback zum Leontief-Fix

[Pipeline 3110906835](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3110906835) auf CI-Commit 11b04ec: vier Jobs erfolgreich. Die kopierte mathematische Referenz und ihre Tests stammen aus df29f8e. Der neue Job synthetic-leontief-reference meldet im JUnit-Artefakt sechs Tests, null Fehler und null Fehlschläge. Graphparität, Atlas und isolierter Rust-Test sind ebenfalls grün. Das ist eine gezielte CI-Kopie. Der GitHub-Zweig des Integrationscheckouts und der komplette Projektstand wurden hier nicht veröffentlicht. GitHub-PR #1 lieferte über den Connector keine Reviews oder Kommentare. Ein separater CodeRabbit-Befund ist daher nur mit seinem konkreten Diff oder Bericht zuzuordnen.

## VM-Gegenprobe am 25.11.2026

| Prüfung | Azure `shadow-control` (`eastus`) | GCP `shadow-control` (`shadow-511912`) |
| --- | --- | --- |
| Gast | 64.244 MiB RAM gesamt, 1.786 MiB belegt, kein Swap | 94 GiB RAM gesamt, 25 GiB belegt, 68 GiB verfügbar, 6,1 GiB Swap belegt |
| Dienste und Prozesse | Rust-Controller, ArcadeDB und Prometheus-Exporter aktiv, keine Neustarts seit Start der jeweiligen Unit. Kein separater Movy-Service oder Movy-Prozess in der Stichprobe. | Rust-Controller, Movy-Engine, Movy-Orchestrator, Telemetrie und Exporter aktiv, jeweils 0 Neustarts. 11 Movy-Prozesse in der Stichprobe. |
| Revision | Controller aus `/usr/local/bin/shadow-rust-controller`, Arbeitsverzeichnis `/opt/shadow/current`. `/mnt/shadow-stage/Shadow1` existiert und ist kein Git-Checkout. | Git-Checkout `a1a0df4`. Das identifiziert den Quellbaum, die Zuordnung zu den laufenden Binaries bleibt separat. |
| Graph-Readback | ArcadeDB lauscht auf Loopback. Exporter meldet 1 eingeschränktes Kùzu-Leseziel, 0 gesunde, 0 CFG-Knoten, 0 CFG-Kanten, Neo4j-Zählwerte `NaN`. | Exporter meldet 39.393 Neo4j-Knoten, 2.311 Kùzu-CFG-Knoten, 3.253 CFG-Kanten, 12 eingeschränkte Kùzu-Leseziele und 0 gesunde. |

Die Kùzu-Zielzähler stammen aus den Kontrollmeldungen des Exporters. Sie belegen einen eingeschränkten Leserpfad laut Telemetrie. Alter und Ursprung der Einzelmeldungen und die Ursache der Einschränkung sind offen. Gastzugriff und aktive Dienste sind separat von aktueller Graphwirkung zu bewerten.

**Prüf-Worktree `df29f8e`**. Manifestinventar 28 direkte lokale Rust-Abhängigkeiten mit 28 vorhandenen Manifesten. `monitor` ist exportiert. Graphnosis-Rust-Regression 1 bestanden (`cargo test --locked --offline --manifest-path rust_controller/Cargo.toml --test graphnosis_status_invalidation_regressions`). Leontief/Atlas/Aufwand 20 Tests und 17 Subtests bestanden. Kùzu-Export in vier Formaten und isolierter Kùzu/SQLite/Cognee/Sophia-Neustart-Roundtrip 2 bestanden. Das sind revisionsgebundene Referenztests. Auswirkungen im laufenden Controller auf beiden VMs bleiben offen.

**Abnahme nach der vorhandenen Gesamtzeichnung**. [Gesamtzeichnung §20.1](../plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) und die Original-PDF im selben Ordner bleiben die Referenz. Als nächstes die Zeitstempel und Revisionen der Kontrollmeldungen je Leser nachweisen. Danach eine unveränderliche Testprojektion mit gleicher Quellenrevision für Kùzu und ArcadeDB verwenden. Graphabfrage, Arrow-Schema, Leontief-/Atlas-Ergebnis und das Lesen derselben Ausgabe durch den Rust-Controller getrennt protokollieren. CI-Erfolg, Gaststatus und fachliche Abnahme getrennt ausweisen.

Azure-Nachtrag. /opt/shadow/current zeigt auf /opt/shadow/releases/ea49aced. SHA-256 des laufenden Controllers a684a76fb77533c78091abdbb199a260f637c2ce15c358d9a477b72d623da241. ArcadeDB-HTTP auf Loopback antwortete am Root-Pfad mit 404. Das bestätigt den HTTP-Transport; authentifizierte Graphabfrage und Veröffentlichungsprovenienz bleiben offen.

## CI- und IPC-Abgleich für PR #2 am 25.11.2026

GitHub [CI 45545383857](https://github.com/SHADOWBASAR/Shadow1/actions/runs/45545383857) und GitLab [MR-Pipeline 3111783352](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3111783352) sind auf demselben Review-Commit `6a729823` grün. GitHub meldet vier Jobs erfolgreich und GitLab zwei. Der ältere GitLab-MR-Lauf 3111163569 scheiterte an fehlendem `jsonschema` und einer separaten Assertion in Checker 2. Der ältere GitHub-Lauf 45509344584 hatte vier Python-Assertions. Die aktuellen grünen Läufe ersetzen diese Fehlstände für die ausgeführten Jobs. Der Checks-Endpunkt für PR #2 antwortet 403. Es ist kein zeilenbezogener CodeRabbit-Befund im gelesenen Review sichtbar. SonarQube meldet unter anderem offene Exporter-Hinweise `python:S5443` für öffentlich beschreibbare Pfade. Die Funde sind nicht als behoben markiert.

Drei lokale Tests auf dem veränderten Desktop-Arbeitsbaum bestanden. Geprüft wurden Kùzu-CPG-Vektoren mit Arrow-Projektion, Arrow-/Parquet-Zeitreihen und die Erkennung abweichender Graph-Projektionen. Kùzu 0.11.3 lieferte auf der synthetischen Referenz mit drei Knoten nach Wiederöffnung über Arrow die Lösung `[1, 0.5, 0.2]` bei Residuum 0. Ladybug und ArcadeDB waren in dieser Windows-venv nicht importierbar. Der Linux-Referenzlauf bleibt separat. HelixDB hat hier keinen ausgeführten Paritätsnachweis.

Der aktuelle veröffentlichte Rust-Quellstand `6a729823` liest für Leontief/Atlas bevorzugt JSON. Der Arrow-Fallback startet Python und serialisiert die Zeilen als JSON auf stdout. Vorhandene WAL- und Arrow-Komponenten belegen damit für diesen Leser keinen JSON-freien End-to-End-Pfad. Für eine defensive Abnahme mit neutralen Daten gehören zum selben veröffentlichten Snapshot: Schema und Version, Quellrevision, Generations-ID, deterministische Graphzeilen, Vektordimensionen, mathematisches Referenzergebnis und ein unabhängiger Verbraucher-Test. Je Datenbank dieselbe Abfrage sowie Wiederöffnung und getrennter Schreib-/Lesedurchsatz. Keine Änderung am gemeinsam bearbeiteten Storage Router oder Exporter vorgenommen.

## Azure–GCP-Ressourcenvergleich am 25.11.2026

Nahezu gleichzeitige Gastmessung 06:17 CET. Azure: 8 vCPU, 0,25 % CPU aktiv über 2 s, Load 1/5/15 min 2,02/1,30/2,97. 2.386 von 64.244 MiB RAM belegt, 61.858 MiB verfügbar, kein Swap, Root 15 von 29 GiB. GCP: 12 vCPU, 1,75 % CPU aktiv über 2 s, Load 2,64/2,78/2,75. 24.514 von 96.550 MiB belegt, 72.036 MiB verfügbar, 6.204 MiB Swap belegt, Root 156 von 242 GiB. CPU ist das Delta der aggregierten /proc/stat-Zähler ohne idle und iowait. Kein Dauertest.

Azure: Release-Pfad ea49aced, Controller und Exporter aktiv, ArcadeDB aktiv. Controller-cgroup rund 27 MiB, ArcadeDB rund 352 MiB. Movy-Engine und Orchestrator inaktiv. GCP: Checkout a1a0df4. Controller rund 7,36 GiB, Movy-Engine 6,54 GiB und Orchestrator 5,26 GiB cgroup-Speicher, alle aktiv. NRestarts jeweils 0 für diese geprüften aktiven Units. Die absoluten Hostwerte messen unterschiedliche Dienstlasten.

Identische synthetische SQLite-In-Memory-Graphabfrage auf beiden VMs. 36.000 Kanten, acht Hops, 9.841 erwartete Pfadzeilen, fünf Warmläufe und 40 Messläufe, Python 3.12.3 und SQLite 3.45.1. Azure Median/p95 5,957/5,994 ms. GCP 5,062/5,246 ms. Das misst die Abfragezeit einer seriellen Referenz, keine Engine-, Arrow-IPC- oder Controller-End-to-End-Leistung.

[GitLab 3111929149](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3111929149) neu ausgelöst auf 11b04ec. Graphparität, Rust-Graph-Referenz, Atlas und synthetisches Leontief bestanden. Die [GitHub-CI für ea49aced](https://github.com/SHADOWBASAR/Shadow1/actions/runs/45517773416) ist grün. CI-Commit und VM-Release-Verzeichnis sind separat vom laufenden Binary zu prüfen. SonarQube-Projektabfrage ohne Branchfilter meldet 828 offene oder bestätigte Einträge.

## VM-Artefaktabgleich nach Exporter-Fix am 25.11.2026

Exporter-Korrektur a7c4cd2 ist lokal. SHA-256 des Git-Blobs 3c738e783437b9a9dea7511f581eb56ffbdb99f96c7fba191dcc334ceb0a6954. Die Startdateien auf Azure und GCP haben andere Hashes und enthalten weder LOCAL_MEMORY_DIR noch das neue Lesen von SHADOW_IPC_DIR. Beide Exporter beantworten /health. Auf Azure ist SHADOW_IPC_DIR bereits im Prozess gesetzt. Auf GCP war der direkte Zugriff auf die Prozessumgebung dem SSH-Benutzer nicht möglich.

Azure ea49aced: Rust-Controller, ArcadeDB und Exporter aktiv. Im Release vorhanden: Rust-Manifest, crates, Movy-Quellordner, Kùzu, CPG, Sophia III und Graphnosis. Leontief-Artefakte liegen als Arrow und JSON unter /srv/shadow/prod/data/memory. Der SQLite-Bus mit WAL liegt unter /dev/shm/shadow_ipc. In diesem Bus-Pfad wurde kein Arrow gefunden. Das Vorliegen der Dateien belegt keine konsumierte Generation. Exporter: 1 eingeschränktes, 0 gesundes Kùzu-Leseziel, Neo4j-Zähler NaN.

GCP a1a0df4: Rust-Controller, Movy-Engine, Orchestrator und Exporter aktiv. Rust-Manifest, crates, Movy-Quellordner, Kùzu, CPG, Sophia III und Graphnosis vorhanden. Status-JSON unter /dev/shm/shadow_ipc vorhanden. Im abgefragten IPC-Verzeichnis wurde kein Arrow oder WAL-Bus gefunden. Exporter: 12 eingeschränkte, 0 gesunde Kùzu-Leseziele. Auf beiden VMs wurde kein kuzu_l2_db im erwarteten Release-Pfad data/memory nachgewiesen. Die Suche war auf die üblichen Datenpfade begrenzt. Die Prüfungen haben keinen Dienst neu gestartet und keine Datenbank geöffnet.

## 28.11.2026 – Jetson CUDA-Referenz für sparse Leontief

Jetson Orin wurde per SSH geprüft. MAXN_SUPER, 7.485 MiB Gesamt-RAM und 6.351 MiB verfügbar in der Stichprobe. Das CuPy-Paket 14.2.0 für CUDA 12.x meldete Runtime 12.9 und scheiterte bei NVRTC-Kompilierung gegen den System-Toolkit-Pfad CUDA 13.2. Nativer CUDA-13.2-/cuSPARSE-Lauf mit FP64 und 32 Fixpunkt-Iterationen auf einem neutralen, regulären CSR-Graphen erfolgreich. Drei Warmläufe und zwölf Messungen je Größe. 16.384 Knoten/49.152 Kanten: CPU 2,239 ms, GPU resident 1,961 ms, GPU mit Matrix-/Vektortransfer 1,916 ms. 131.072/393.216: CPU 26,885 ms, GPU resident 8,480 ms, GPU mit Transfer 9,938 ms. Zahlen sind Mediane. Maximaler CPU-/GPU-Unterschied 4,44e-16 und Residuum 4,00e-14. Der Test umfasst weder komplexe Graphverteilung noch Produktiv-Artefakte, Mehrschichtmodell oder IPC. Der separate Ubuntu-PC ist auf SSH erreichbar; öffentlicher Schlüssel für ff wurde abgelehnt. Der lokale Windows-Rechner meldet Intel Iris Xe. Kein GTX- oder PC-GPU-Benchmark.

## 28.11.2026 – Jetson-Graphparität und Neo4j-PC-Readback

Jetson ARM64, temporäre Python-venv ohne Systempakete, NumPy 2.2.6 und PyArrow 26.0.1. Kùzu 0.11.3, real-ladybug 0.15.3 und ArcadeDB 26.11.1.post3 jeweils Exit 0. Drei Knoten, zwei gerichtete Kanten, Datenbank wiedergeöffnet, Arrow-Roundtrip, Leontief [1, 0.5, 0.2], Residuum 0. Erster Versuch mit Systempaketen scheiterte an Pandas/NumPy-ABI. SQLite 3.45.1 WAL bestand temporär Wiederöffnung, Generationsfilter und chronologischen Recall. Originaldateien für Sophia III, Kùzu und Graphnosis vorhanden und nur auf Existenz geprüft. PC Neo4j 5.26.0 Community HTTP 200; neutrale Abfrage 401, SSH ff weist Schlüssel ab. HelixDB ohne Paritätslauf. Keine Produktionsmigration oder persistente Installation.

## 28.11.2026 – Jetson-Fünf-Löser-, SpMM-, THF- und Transferentropie-Referenz

Neutraler regulärer CSR-Graph mit 32.768 Knoten, 98.304 Kanten und Zeilensumme 0,45. SciPy 1.18.1, ein BLAS-Thread. Median Einzel-RHS in ms: Fixpunkt 8,590, GMRES 33,670, BiCGSTAB 12,639, Sparse LU 3,811 plus 52,205 Setup, ILU+GMRES 20,856 plus 54,530 Setup. Alle max. Residuen unter 1e-8. Separater nativer FP64-Batch mit acht rechten Seiten und 32 Fixpunkt-Iterationen: CPU 58,851 ms, cuSPARSE SpMM resident 19,590 ms, mit Transfer 20,224 ms; Residuum 2,082e-12, max. CPU/GPU-Abweichung 4,441e-16. THF-Prinzipprobe: verzögertes Signal bei sechs Schritten und Verfall 0,8 ergab 0,262144 für aktive Spur und 0 für inaktive, Kontrolllauf ohne Spur 0. Transferentropie-Referenz auf 8.000 synthetischen Übergängen: vorwärts 0,526201 Bit, rückwärts 0,00000208 Bit, unabhängiger Kanal 0,00020752 Bit. Kein vollständiger TENET- oder Produktivmodell-Lauf. cuDNN 9.20.0 Kontext erstellen/freigeben erfolgreich, keine Leistungsoperation gemessen. cuGraph, cuDSS, AmgX und petsc4py im geprüften Runtime-Pfad nicht verfügbar. Keine Produktivänderung.

Weiterführende Runtime-Qualifizierung auf demselben Jetson. Der spätere Durchgang dokumentiert den FP64-Acht-RHS-Vergleich aller fünf CPU-Löser, einen nativen cuDSS-Lauf, cuDNN-/ONNX-/TensorRT-Operatoren, JAX-Autodiff und die Sparse-Latenz während Jet-Nemotron-Decode. [Jetson-Runtime und Messergebnisse](../memory/JETSON_MODEL_RUNTIME.md#6-runtime-qualifizierung-am-28112026)
