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


## Forschungsabgleich und defensive Prognoseauswertung — 16.12.2026

Dieser Abschnitt erweitert den bestehenden Vertrag. Er aktiviert weder einen Angriffsdispatcher noch eine automatische Produktivmutation. Gegenstand sind eigene Betriebsdaten, defensive Risikoprognosen, reproduzierbare Modellvergleiche und getrennte Rechenexperimente. Die zuvor ergänzte Protocol-1-Policy gilt nur im Overwatch-Sensor; sie bildet keinen globalen Berechtigungs- oder Modellvertrag.

### Quellen und fachliche Zuordnung

| Ansatz | Verifizierte Primärquelle | Geeigneter Untersuchungsgegenstand / Abnahme |
|---|---|---|
| AlphaEvolve | [Google-Entwicklerdokumentation](https://docs.cloud.google.com/gemini/enterprise/docs/alphaevolve/developer-guide/overview), [Originalarbeit](https://arxiv.org/abs/2506.13131) | Evolutionäre Verbesserung funktionsfähigen Codes mit automatischem Evaluator. Für numerische Kernel oder fest begrenzte Forecast-Experimente prüfen; kein allgemeiner Nachweis von Angriffsvorhersage. Externer Dienstzugang ist nicht geprüft. |
| OpenEvolve | [Maintainer-Repository](https://github.com/algorithmicsuperintelligence/openevolve) | Separates quelloffenes Projekt; nicht als installierter Google-Dienst ausgeben. Vor Ausführung Abhängigkeiten, Lizenz, Sandbox und Budget prüfen. In diesem Paket nicht installiert oder gestartet. |
| Neuraxon | [Autoren-Repository und Modellbeschreibung](https://github.com/DavidVivancos/Neuraxon/blob/main/readme.md) | Bioinspiriertes dynamisches Modell; Autoren veröffentlichen auch CUDA-Arbeiten. Relevanz für SHADOW erst mit definiertem Datenadapter und demselben zeitlichen Holdout wie Baselines testen; Autorenbehauptungen sind kein SHADOW-Laufnachweis. |
| TENET | [Original-Implementierung](https://github.com/neocaleb/TENET), [Originalpublikation](https://academic.oup.com/nar/article/49/1/e1/5973444) | Diese konkrete TENET-Variante rekonstruiert Genregulationsnetze aus Pseudozeit-Daten mittels Transferentropie. Transfer zu Betriebsereignissen wäre ein neues Experiment. Der Name TENET bezeichnet außerdem andere Arbeiten; TI/TenetSynth bleiben ohne genaue Quellzuordnung offen. |
| Hadamard / strukturierte Projektionen | [Fastfood-Originalarbeit](https://arxiv.org/abs/1408.3060) | Effiziente strukturierte Transformation als Vergleichsvariante. Durch eine Transformation allein entstehen keine empirisch belegten Ereigniswahrscheinlichkeiten. Vergleich mit unveränderten Features und gleichem Budget erforderlich. |
| GPU-Graphen / sparse Solver | [NVIDIA Warp](https://developer.nvidia.com/warp-python), [Warp-CG-Vertrag](https://nvidia.github.io/warp/stable/api_reference/_generated/warp.optim.linear.cg_function.html), [cuGraph](https://github.com/rapidsai/cugraph) | Beschleunigung vorhandener numerischer/Graph-Operationen. CPU-Referenz, Restfehler, VRAM, Transferkosten, Cold-/Warm-Latenz, Host-/CUDA-Kompatibilität und Release-Digests messen. |

Die Publikationen begründen konkrete Forschungsansätze. Keine davon beweist für den aktuellen SHADOW-Checkout vollständige Kartografie, sichere Kausalität, Vorhersage bisher unbekannter Angriffe oder absolute Sicherheit. Quanten-Superposition wird durch klassische Rotation/Phasenparameter nicht als Hardwarefähigkeit nachgewiesen. DNA/biologische Analogien sind von tatsächlicher Sequenzdatenverarbeitung und vom defensiven Betriebsziel zu trennen.

### Vorhandenen Code verwenden

`src/sui_audit_workflow/nonlinear_graph_engine.py` enthält Leontief- sowie Hebbian-/Sheaf-Kopplung. `edge_memory/sync_unified_multi_graph.py::synthesize_30_class_leontief_ucb1_priors` liefert Prior-Artefakte. Die gezielt geprüfte `MarkovChainModel`-Variante in `math_models.py` verwendet feste Modellparameter. Im untersuchten Pfad ist keine durchgängige kalibrierte Prognoseauswertung an Overwatch belegt. Existierende Struktur behalten; neue Namen nicht mit neuen Fähigkeiten gleichsetzen.

### Durchgehender Datenvertrag

1. Beobachtungen und versionierte Graph-Features tragen Quellenrevision, Datenzeitpunkt, Verfügbarkeit, Definition und Herkunft. Kanten unterscheiden beobachtete Abhängigkeit, statistische Assoziation und experimentell gestützte Kausalannahme.
2. Jede gespeicherte Vorhersage benennt Ereignisdefinition, Asset-/Versionskontext, Horizont, Modellversion und den Informationsstand vor dem Prognosezeitpunkt. Ein Leontief-Prior oder LLM-Score wird nicht ungeprüft zu einer Wahrscheinlichkeit umbenannt.
3. Das spätere Label hat einen eigenen Verfügbarkeitszeitpunkt. Unbekannte oder noch nicht ausgereifte Outcomes sind keine negativen Labels. Auch Features und Graphrevisionen dürfen keine Zukunftsinformation enthalten.
4. Training, Kalibrierung und Test werden zeitlich getrennt; über die Grenze reichende Label-Verfügbarkeit wird bereinigt. Parameter-/Transformationswahl nutzt ausschließlich Training/Kalibrierung. Ein unangetasteter Testzeitraum bleibt für die letzte Bewertung reserviert.
5. Vergleich umfasst mindestens eine nur auf Training geschätzte Basisrate, Brier-Score und Log-Loss sowie Zuverlässigkeitsbins mit Stichprobengrößen. ECE hängt von Bins und Datenmenge ab und belegt für sich keine Kalibrierung. Für wiederholte Experimente weitere unberührte Zeiträume reservieren.
6. LLM-Vorschläge oder evolutionäre Kandidaten werden als Vorschläge mit Herkunft gespeichert. Im jetzigen Durchstich wird kein erzeugter Code geladen oder ausgeführt. Eine Verbesserung auf einer Fixture ist kein Produktionsnachweis. Prognosebewertung verändert keine E1/E2/E3-Zähler, UCB-Rewards oder Ausführungsrechte.

### Numerische und experimentelle Abnahmen

Für Leontief `L x = d`, `L = I - A`, Dimensionen, Einheiten, Stabilitätsannahmen und Residuum dokumentieren. Eine gerichtete Einflussmatrix ist nicht automatisch symmetrisch positiv definit. NVIDIA dokumentiert CG für SPD-Systeme; diese Voraussetzung vor Auswahl des Solvers prüfen. Keine pauschale CG-Zuweisung aufgrund von GPU-Verfügbarkeit. GPU- und CPU-Ergebnisse mit gleichem Datenstand/Toleranz vergleichen.

Reihenfolge: (A) Auswerter und Zeitvertrag testen; (B) tatsächlich gespeicherte defensive Vorhersagen mit späteren Labels anbinden; (C) vorhandene Leontief-/Markov-Modelle gegen Baselines vergleichen; (D) Hadamard/Hebbian/Neuraxon als getrennte Ablationen prüfen; (E) beschleunigte Kernel erst nach numerischer Parität vergleichen. AlphaEvolve/OpenEvolve erst mit funktionsfähigem Evaluator, isolierter Ausführung und geprüftem Dienst-/Modellzugang als gesondertes Paket erwägen. Keine automatischen produktiven Modellwechsel aus diesem Vertrag.


### Wiedergefundene lokale AURA-/Aurora-Quellen

Die auf SHADOW beschränkte Suche genügte nicht. Drei parallele Leseaufträge haben Desktop-Ablagen, den bekannten Linux-PC und den Jetson untersucht. Auf den inzwischen sichtbaren PC-Datenträgern und auf dem Jetson liegt konkreter Originalcode. Die lokale TENET-Implementierung ist separat von gleichnamigen öffentlichen Forschungsprojekten zu bewerten.

Nachweise (Dateipfade, Hashes, AST-Symbole; nicht pauschal in Agentenkontext laden):
- [PC-Archivkatalog](../../artifacts/aurora-source-discovery/pc-archive-source-catalog.json): 183 passende Python-Kandidaten/Versionen; Metadaten und ausgewählte Funktionskörper.
- [PC-HOLO-VSA-Katalog](../../artifacts/aurora-source-discovery/pc-holo-vsa-catalog.json): eigenständiger kleiner Projektbestand und ergänzende statische Prüfung.
- [Jetson-Katalog](../../artifacts/aurora-source-discovery/jetson-source-catalog.json): fünf konkret untersuchte Dateien im Jetson-Projekt.

| Quelle | Tatsächlicher Fund | Einordnung vor Integration |
|---|---|---|
| PC `ff@192.168.178.41`, `/run/media/ff/79afa858-6654-4bb5-a10f-8fa202314c7c` | u.a. `jetson_may_backup`, `AURA_KERN`, `JETSON BACKUP SEPTEMBER 2026`; im Katalog 16 `mmode_solver_jax.py`, 41 `tenet_causal_engine.py`, 10 `e8_hadamard_hrr.py`, 16 `topo_hrnn.py`, 14 `delta_rule_recurrent.py` | Mehrere Versionen, kein einzelner kanonischer Importpfad. Vergleiche müssen Hash und Ein-/Ausgabe berücksichtigen; nicht pauschal über SHADOW kopieren. |
| PC `/run/media/ff/6B1F-78F4/HOLO_VSA_SPEICHER/Local_Projects/Omega-lcof-prod` | JAX-MMode, TENET, `data_source_connector.py`, `asi_jetnemotron_node.py`, `e8_hadamard.py.tmp` | Aktuell lesbare Dateien; der Namensfund Jetnemotron kann den Nutzerhinweis erklären, ist aber keine gesicherte Auflösung jeder Schreibvariante. |
| Jetson `or@192.168.178.36`, `/home/or/Omage-lcof-prod` | `neuromorphic_engine.py`, `reasoning/tenet_causal_engine.py`, `reasoning/neuraxon_minimal.py`, `reasoning/mmode_solver_jax.py`, `bridge/neuraxon2tenet.py` | Echte Import-/Initialisierungs- und Aufrufpfade statisch gefunden. Dienstbetrieb, GPU-Nutzung und numerische Abnahme in diesem Suchauftrag nicht getestet. |

**Verifizierte Operatoren:** `neuromorphic_cycle` ruft einen normalisierten Walsh-Hadamard-Butterfly auf. `data_source_connector.E8HadamardEncoder.bind` nutzt FFT-Multiplikation und inverse FFT als zirkuläre Faltung. Das größere `E8HadamardHRR` bietet zirkuläre, Hadamard-, E8-Projektions- und Walsh-Bindung. `SophiaHRRMemory` und `NeurAxonHRRDecision` sind konkrete Speicher-/Retrieval-/Ranking-Definitionen. HRNN-Dateien enthalten einen GRU-ähnlichen NumPy-Zelloperator und ein gegatetes Outer-Product-Speicherupdate.

**Unterschiedliche MMode-Varianten:** Die 4.308-Byte-Datei im HOLO-VSA-Projekt enthält einen TSIT5-artigen Runge-Kutta-Schritt und eine als Geodäsik bezeichnete Näherung `a = -T v`. Andere 15.448-Byte-Varianten enthalten JAX/NumPy-Matrixoperationen. Gleicher Dateiname bedeutet weder gleiche Signatur noch denselben mathematischen Solver. Modellannahmen und Residuen zuerst gegen eine numerische Referenz prüfen.

**Noch keine kalibrierte Kausal-/Zukunftsaussage:** Die untersuchte lokale TENET-Variante verwendet verzögerte Korrelation und einen festen p-Wert; ihre Interventionsschätzung enthält einfache Heuristiken. Das ist kein bestätigter PCMCI-/Transferentropie-Signifikanztest. HRR-Konfigurationen benennen PCMCI/Attention, während ein Benchmark die kausale Dichte ausdrücklich als Platzhalter ausweist. Einige Engine-Pfade liefern bei Ausfällen Zufallsvektoren beziehungsweise einen festen PHI-Wert. Einzelne Statushandler geben deklarierte Erfolgswerte aus. Solche Werte nicht als Live-Evidenz, gelernte Wahrscheinlichkeit oder unabhängigen Befund übernehmen.

**Phasen-/Komplexbegriffe:** Cosinus-Phasenmodulation wurde im Bridge-Code gefunden. HRR benutzt komplexe FFT-Zwischenwerte, liefert im untersuchten Bindungspfad aber reelle Vektoren. Ein importiertes `fftshift` allein belegt keine verwendete Farbverschiebung. QDX, TAF und Holotidea sind weiterhin nicht eindeutig einer überprüften Implementierung zugeordnet.

**Abdeckung und Grenzen:** Windows-Namenssuche schloss Desktop/Downloads, Documents sowie weitere Projekt-/Benutzerablagen einschließlich `C:/science`, `C:/dev`, `C:/mnt` ein; der erweiterte Lauf besuchte 31.222 Verzeichnisse. PC-Archivsuche: 44.302 Verzeichnisse, 43 Lesefehler, Filter und Mehrfachkopien. HOLO-VSA-Bestand: 29 Verzeichnisse. Kein Anspruch auf vollständige Untersuchung jeder Festplatte oder aller Dateien. Historische Mounts waren zunächst nicht sichtbar, wurden bei späterer Inventur sichtbar; daraus keine dauerhafte Abwesenheit ableiten.

Es wurden keine gefundenen Module importiert/ausgeführt, keine Checkpoints entpackt oder unpickelt, keine Dienste aktiviert, keine Handels-/Transaktionsbefehle ausgeführt und keine Graphen zurückgesetzt. Weiterarbeit: Originalvarianten anhand der Kataloge auswählen, isolierte Operator-Tests und Datenverträge prüfen, dann defensive Ein-/Ausgaben an den vorhandenen Prognose-Auswerter anbinden. Vorhersagequalität und Dienstaktivierung bleiben eigene Abnahmen.


<a id="aurora-restoration-topology"></a>
## Historische AURA-/Overwatch-/Cloud-Verbindungen und Wiederaufstellung

### Quellenbefund statt angenommener Gesamtarchitektur

Die PC- und Jetson-Quelltexte zeigen mehrere verbundene Teilsysteme. Ein erfolgreicher historischer oder heutiger Gesamtlauf wird daraus nicht pauschal abgeleitet. Nachweise: [PC-Topologie](../../artifacts/aurora-source-discovery/pc-historical-topology.json), [Jetson-Topologie](../../artifacts/aurora-source-discovery/jetson-topology.json), [gezielte Cloud-Run-Quellverweise](../../artifacts/aurora-source-discovery/cloud-run-source-references.json), [aktuelle Cloud-Metadatenabfrage](../../artifacts/aurora-source-discovery/cloud-services-readonly.json).

- **Lokaler Engine-Zyklus:** Datenquellen bzw. Ersatzpfad -> Hadamard/Featurepuffer -> TENET-Korrelationsgraph -> Geodäsik-Delegation -> NeurAxon-Bewertung -> lokale Persistenz/Hub-Episoden. Rechen-, Daten- und Fallbackpfade einzeln prüfen.
- **Historische Cloud-Ereignisse:** `AURA_KERN/neuromorphic_engine.py` initialisiert einen Pub/Sub-Publisher und den Topic-Pfad `projects/{PROJECT}/topics/evolution-events`; genanntes Projekt `project-4176c1fe-17f0-485f-856`. Firestore-Client und `LocalFirestoreClient` mit `/home/or/asi_hub_consolidated/firestore_kern.json` sowie JSONL-Backups sind getrennte Pfade. `HUB_URL` hat historischen Standard `http://127.0.0.1:8080`; ein Sophia-Episoden-POST ist vorhanden. Publizier-/Initialisierungscode belegt keinen erfolgreichen Publish oder konsumierenden Subscriber.
- **Konkreter Cloud-Run-Entrypoint:** `functions_backup/functions/cloud_run_entrypoint.py` (SHA `ff10a9c3bc6d010b97126c418583f185cc320a3d233f4704fe99672c7f167465`) ruft in `main` `_step_data_refresh`, `_step_big_search`, `_step_g8_rescore`, `_step_firestore_push` auf. Die Schritte verwenden `FreeDataOrchestrator`, `BigSearchOrchestrator`/`VariantEvaluator`/`VariantSpace`, Rescoring und Firestore `.set`. Kommentare beschreiben Scheduler und Tagesjob; ein tatsächlich registrierter Scheduler ist ungeprüft. Historische Defaults: Projekt `project-eb48c546-bc43-47c2-b05`, Bucket `project-eb48c546-bc43-47c2-b05-lcof-prod`, Collection `prod_variants`. Diese Defaults sind keine heutige Zielkonfiguration.
- **Alter Overwatch-Dienst:** `aura_overwatch.py` ist ein eigener TCP-Dienst (historisch :8083) mit administrativen Handlern. Sein STATUS kombiniert deklarierte ACTIVE/OK-Werte mit Socket-Prüfungen. Nicht mit dem aktuellen lesenden SHADOW-Overwatch-Sensor oder validierter Modellqualität gleichsetzen. Keine ungeprüfte Wiederinbetriebnahme administrativer Befehlswege.
- **Ungeklärter Name:** Der Quellbestand belegt Cloud Run. Für eine eigenständige Integration namens Cloud Rooms oder Room-ID wurde im geprüften Ausschnitt kein Beleg gefunden; Gleichsetzung mit der Nutzerbezeichnung bleibt offen.

### Heutige Google-Cloud-Prüfung

Die aktuelle lokale Runtime-Konfiguration benennt `cs-poc-ztew0bop6s0tpsplajemt7d`, `europe-west3`, Konto `ersin@antifalsebounty.de`. Gezielte `gcloud run services list` und `gcloud run jobs list` mit expliziter Identität scheitern an erforderlicher erneuter Anmeldung im nicht interaktiven Betrieb. Kein Login und keine Konfigurations-/Ressourcenänderung ausgeführt. Historische Projekt-IDs nicht automatisch in aktuelle Deployments oder Schreibpfade übernehmen.

### Optimierte Aufgabenverteilung als zu prüfender Entwurf

| Rolle | Wiederverwendeter Bestand | Ziel / Abnahme |
|---|---|---|
| Python-Kognition | bestehendes SHADOW-Python, HRR/MMode/TENET-Funktionen | Reine numerische Adapter mit expliziten Datenverträgen; keine impliziten Netzwerk-/Prozessaktionen beim Import. |
| Jetson-GPU | vorhandene passende CUDA/JAX/Graph-Berechnungen | Numerische CPU-Parität, reale Backend-Erkennung, Lade-/Transferkosten und Arbeitsspeicherbudget vor Verlagerung messen. |
| Rust/VM | bestehender Controller und registrierte defensive Framework-Regressionen | Reproduzierbare schnelle Ausführung mit Revision, Budget, Ergebnis und nachvollziehbarem Rücklauf; 28 Crates/monitor erhalten. |
| Graph/Gedächtnis | bestehende Kuzu-/Neo4j-/Sophia-/Cognee-/PUMA-Rollen | Typisierte Fakten und Versionen beibehalten; HRR als abgeleitete Retrievalsicht mit Provenienz anbinden, keine zweite widersprüchliche Faktquelle. Ein Writer je Speicher. |
| Overwatch | aktueller SHADOW-Sensor plus überprüfte historische Diagnoseanforderungen | Dienstgesundheit, Datenfrische, Modellgültigkeit und Ergebnisstatus separat beobachten. Festtexte sind keine Messwerte. Administrative Eingriffe separat autorisiert/prüfbar halten. |
| Cloud Run / Jobs | wiedergefundenes Entrypoint-Muster | Zustandlose APIs/abgeschlossene Analysejobs für freigegebene defensive Daten; kontinuierliche/private/stateful Rollen erst nach konkretem Betriebsvergleich verlagern. |
| Cloud-Wissen | vorhandene bestätigte Persistenz und historische Projektionen | Datenzustand, Modellversion und spätere Labels getrennt speichern. Cloud-Ausfall darf lokale Referenzprüfung nicht durch Zufallsersatz scheinbar erfolgreich machen. |

Google dokumentiert [Services/Jobs/Worker Pools/Instances](https://docs.cloud.google.com/run/docs/overview/what-is-cloud-run) als verschiedene Betriebsformen. Der [Containervertrag](https://docs.cloud.google.com/run/docs/container-contract) verlangt passende Images/Ports und beschreibt flüchtiges Container-Dateisystem; dort abgelegte SQLite-/Kuzu-Dateien sind kein dauerhafter Masterbestand. [Cloud Monitoring](https://docs.cloud.google.com/run/docs/monitoring) liefert Laufzeitmetriken, ersetzt aber keine fachlichen Qualitätsmetriken. Diese Recherche begründet Auswahlkriterien, kein neues Deployment.

### Wiederaufstellung in überprüfbaren Schritten

1. **Quellen festlegen:** Varianten nach Hash/API/Abhängigkeiten vergleichen, Originale erhalten. Eine ausgewählte Referenz je mathematischem Operator; keine Archivkopie pauschal über das aktuelle Projekt.
2. **Operatoren isoliert prüfen:** Hadamard-Orthogonalität und Dimensionsfehler, Bindung/Abfrage unter Störung, MMode gegen numerische Referenz, TENET gegen einfache Assoziationsbaselines. NeurAxon-Gate und trainiertes Modell getrennt ausweisen. Keine Live-Endpunkte nötig.
3. **Einen defensiven Datenpfad schließen:** Registrierte eigene Beobachtung -> versionierte Graph-Features -> Modellscore -> gespeicherte Prognose -> späteres Label -> Auswertung. Zufalls-/PHI-Fallback nur explizit als Test-/Fehlerzustand, nicht als reale Eingabe.
4. **Gedächtnis-Roundtrip belegen:** gleiche IDs/Revisionen und tatsächlicher Writer/Reader; Neustart/Upgrade-Invalidierung; abgeleitete HRR-Sicht verbessert eine konkrete Abfrage oder bleibt optional.
5. **Overwatch und Cloud gezielt verbinden:** aktuelle Endpunkte/Identitäten verifizieren; erst dann isolierter Cloud-Job mit festem Datensatz, überprüfbarer Ausgabe und Rücklauf. Alte lokale Pfade und unterschiedliche Cloud-Projekte konvertieren statt still übernehmen.
6. **Vergleich und Ausbau:** gleiche Testdaten und Budgets für Baseline, Leontief, HRR und Modellkombinationen. Gesamtlatenz/CPU/GPU/RAM/Kosten, Fehlalarme, Brier/Log-Loss und Datenlag messen. LLM-/Evolutionsvorschläge bleiben Kandidaten für abgegrenzte numerische Experimente; keine automatische Produktivumschaltung oder Erweiterung von Zugriffsrechten.

Aufgaben bleiben in vorhandener Koordination/Implementierung; diese Ergänzung eröffnet keine konkurrierende Paketnummernserie. Historische Verbindungen, heutiger Zugriff und vorgeschlagener Ausbau werden getrennt geführt.


<a id="sonar-function-coverage"></a>
## SonarQube als Quellcode-Gate und getrennte Funktionsabnahme

Geprüfter lokaler Quellstand: `27956a7d56f1a9a8e9363ee2cfcf6b5e9838d35f` mit offenen Arbeitsbaumänderungen. Projektkonfiguration: `SHADOWBASAR_Shadow1`, Organisation `shadowbasar`, Region EU. SonarScanner8.0.1 ist installiert. Ein vorhandener Scanner oder eine Konfigurationsdatei belegt keinen ausgeführten Scan.

`sonar-project.properties` und `.sonarcloud.properties` umfassen Rust-Controller/Crates/Adapter/Agents, Movy-Crates, ausgewählte Pythonbereiche und Infrastrukturcode. Archive/Artefakte und mehrere externe Frameworkbestände sind ausgeschlossen. Die wiedergefundenen AURA-Quellen auf PC/Jetson liegen außerhalb des Projekt-Scans. Diese Originale nicht pauschal in den Scanner laden; ausgewählte, rechtmäßig nutzbare Entwicklungsquellen mit Hash/Revision in einem klaren Analyseumfang prüfen.

Die geprüften getrackten CI-Dateien erzeugen optional Python-Coverage, enthalten aber keinen ausdrücklichen Sonar-Scan-Schritt. Eine möglicherweise außerhalb der Dateien eingerichtete Sonar-App/Automatic-Analysis ist dadurch nicht ausgeschlossen. Rust-Coverage-Import ist nicht belegt. Sonar unterstützt Rust und Python; Move ist in der abgefragten globalen Sprachliste nicht enthalten. Vor einer Freigabe erfasste Dateien/Sprachen mit dem vorgesehenen Inventar vergleichen.

Aktueller Zugriff: lesende Projekt-/Analyseabfragen für den Branch und das Standardprojekt lieferten HTTP404; ohne verifizierten Zugriff kann das private Sichtbarkeit, fehlende Projekt-/Branchzuordnung oder andere Zugriffskonfiguration bedeuten. Kein aktuelles Quality Gate bestätigt. SONAR_TOKEN/SONARQUBE_TOKEN waren im Prozess nicht verfügbar; keine anderen Secret-Speicher ausgelesen. GitHub-Check-Readback war ebenfalls nicht verfügbar. Lokales `pytest_cov` fehlt; der vorbereitete gezielte Coverage-Lauf wurde deshalb nicht ausgeführt. Keine Installation oder Serveranalyse durchgeführt.

Abnahme zusammensetzen:
1. Sonar-Analyse mit tatsächlicher Revision/Dirty-Provenienz, Sprachen und Dateizahl; Findings/Gate ohne Regelsuppression prüfen.
2. Tests erzeugen ihre eigenen Coverage-/Testberichte; Sonar importiert diese. Testabdeckung nicht als Nachweis korrekter mathematischer Eigenschaften ausgeben.
3. Hadamard/HRR/MMode/TENET mit numerischen Referenzen, Daten-/Zeitvertrag und Fehlerfällen prüfen. Move mit den passenden Compiler-/Property-/Prover-Regressionen behandeln.
4. Laufzeitvertrag auf dem tatsächlichen Host/venv/Container, Graph-Roundtrip und späterer Rückwirkung prüfen. Sonar ersetzt keinen VM-/Framework-/GPU- oder Modellkalibrierungsnachweis.

Quellen: [Sonar-Sprachen](https://docs.sonarsource.com/sonarqube-cloud/analyzing-source-code/languages), [Coverage-Import](https://docs.sonarsource.com/sonarqube-cloud/analyzing-source-code/test-coverage/overview), [Rust-Unterstützung](https://www.sonarsource.com/blog/introducing-rust-in-sonarqube/). Keine Meldung wurde als behoben und kein Quality Gate als grün markiert.
