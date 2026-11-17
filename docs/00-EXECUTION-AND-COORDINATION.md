# SHADOW — gemeinsamer Ausführungs- und Koordinationsplan

Stand: 13. November 2026. Architekturgrundbuch bleibt `docs/00-MASTER-ARCHITECTURE-PLAN.md`. Aktuelle Aufgaben stehen in `docs/coordination.json`; alle Projekt-/Konten-/Bucket-Zuordnungen kommen aus `config/gcp-targets.json`.

## 1. Zuständigkeit und Abschlusskriterien

GitHub Copilot führt die Migration und den Kostenabschluss aus. Codex hat die Cloud-Mutationen an Copilot übergeben und übernimmt Koordination, Index, Schnittstellenprüfung und CI. Andere Rollen gelten erst nach Claim und tatsächlichem Lauf als aktiv. Eine Aufgabe ist erst mit Quellrevision, Artefakt, Prüfkommando und Ergebnis abgeschlossen. Niemand überschreibt die Arbeit eines anderen oder startet dieselbe Cloudmigration erneut.

| Strang | DevOps-ID | Zuständigkeit | Ergebnis |
|---|---:|---|---|
| W1 Migration/Kosten | 1 | GitHub Copilot | finale Kopier-, Delta-, Wiederherstellungs- und Kostenbelege |
| W2 Worker/Container/Ray/Kubernetes | 2 | Infra-Rolle, noch nicht übernommen | gepinntes Image, Ressourcenbudget, realer Worker-Test |
| W3 Framework-Verträge | 3 | Codex / Framework-Rolle | echte Ein-/Ausgaben, autonome Movy-Pfade, native Fork-Replays |
| W4 Graph/Wissen | 4 | Knowledge-Rolle, noch nicht übernommen | verlustfreie Speicher-Roundtrips und gemeinsame Wissensrevision |
| W5 Adaptive Mathematik | 5 | Math-Rolle, noch nicht übernommen | versionierte Policy, Kalibrierung und Vergleichsbenchmarks |
| W6 Index/CI/Telemetrie | 6 | Codex | Index, JUnit, Cloud-Lauf-IDs, Fehler- und Evidenzprüfungen |

Die IDs sind echte Tasks unter `https://dev.azure.com/shadowbug/shadow/_workitems/edit/ID`. Abhängigkeiten sind als Vorgängerbeziehungen hinterlegt. Aufgabenbeschreibungen benennen Rollen, keine vorgetäuschten laufenden Agenten.

## 2. Vollständiger Regelkreis

```mermaid
flowchart TD
    D[Domänenwissen und historische Bug-/Patchpaare] --> C1[Cognitive 1: Scope, Sophia Recall, Kùzu Multi-Hop]
    C1 --> C2[Cognitive 2: Invariante, 4D-Mission, 7 Artefakte]
    C2 --> M[Movy: autonomer Paket-/Objekt-/Historienzugang]
    C2 --> W[Orthogonale Framework-Zeugen]
    M --> E[Trace, Coverage, Gegenbeispiel, Messwerte]
    W --> E
    E --> P[Native PARALLAX-Forks: gepinnter State und Replay]
    P --> G[Gate A, B, D, C mit unabhängigen Nachweisen]
    G --> C3[Cognitive 3: Erfahrung, Widerlegung, Upgrade-Invalidierung]
    C3 --> S[Sophia / Cognee-ECL / Kùzu]
    C3 --> A[BigQuery-Analyse / Spanner / Cosmos-Projektion]
    S --> C1
    A --> R[Neue Framework-, Seed-, Zeitfenster- und Tier-Auswahl]
    R --> C2
```

Der lokale Such-/Ausführungszyklus wartet nicht auf einen Cloud-Analytics-Query. Cloudanalysen verbessern versionierte Policies. Eine neue Policy erhält erst nach Offlinevergleich, Ressourcengrenzen und Regressionstest produktive Wirkung.

## 3. Movy und PARALLAX korrekt rekonstruieren

Zusätzliche vollständige Referenzen: `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`, `docs/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md` und `docs/graph docs und chainszugänge immer prüfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md`. Sie unterscheiden den gemeinsamen hydratisierten `checkpoint_full` von kleinen Fork-Delta-Stores. Größen-, gRPC- und Leistungsbehauptungen daraus müssen am erhaltenen State nachgemessen werden; die kleinen Stores allein beweisen weder vollständigen noch fehlenden State.

Der reale Movy-Einstieg ist kein Ersatz-Shim: Die VM-Hilfe belegt `--rpc`, `--checkpoint`, `--histories`, `--objects`, `--onchain-fallback`, lokale Pakete und Build-Isolation. Movy darf seine unterstützten Zustands-/Quellzugänge selbst verwenden. Zieltests bleiben an dokumentierten Scope, feste Revisionen und kontrollierte Umgebungen gebunden.

Auf der VM wurden v0.0.4 und Commit `5f95c158aae470b9ffd90187a1d8ae4ad9040ae6` geprüft. Der untersuchte Checkout hat zehn Crate-Manifeste. Die Master-Aussage „20 Crates“ ist damit für diesen Checkout nicht belegt; zusätzliche Shadow-Adapter werden separat inventarisiert.

`/usr/local/bin/sui-fork-real` ist als natives ELF-Binary vorhanden. Die erhaltenen Fork-Metadaten nennen tatsächlich Checkpoint **339738000** und **341905794**. Die historischen Zuordnungen `:9002`/`:9005` sind bekannte Soll-Endpunkte; beim aktuellen VM-Audit waren dort keine Listener nachgewiesen. Binary/State, laufender Server, echtes Transportprotokoll und erfolgreicher Replay sind vier getrennte Nachweise.

Die Unterlagen vom 29./30. Oktober und die späteren Änderungen werden als historische Belege rekonstruiert, ohne Belobog als aktiven Fuzzer wieder einzuführen. `simulate_transaction_grpc` im untersuchten Rust-Code erzeugt feste Ergebnisse; es beweist keinen nativen Tonic-Transport. Ein defekter alter RPC-Shim widerlegt umgekehrt nicht Movys autonome Loader oder die Existenz der speziellen Fork-Daten.

## 4. Framework-Ein-/Ausgaben

Verbindliche, maschinenlesbare Details: `config/system-contracts.json`.

| Komponente | Eingaben | Ausgaben / Pflichtprüfung |
|---|---|---|
| Movy | Paket/Objekte/Checkpoint, Typen, Seed, Harness | Coverage, Oracle-Kandidat, TreeTracer, Seed/Replay; Subcommands einzeln prüfen |
| Sui Prover + Boogie | Move/MSL, Toolkonfiguration | proved/disproved/unknown, Gegenbeispiel, Toolversion; kein Stringheuristik-Beweis |
| Certora CVLM | Paket und Regeln | Regelverdict, Gegenbeispiel, Diagnose; echten Prozess nachweisen |
| Z3 + cvc5 | SMT-LIB2 QF_BV256, Pfadbedingungen | sat/unsat/unknown/Modell; Timeout und Übersetzungsfehler getrennt |
| Revela | Bytecode und Paketdigest | dekompilierte Strukturen/CFG/Diff; semantische Aussage zusätzlich prüfen |
| MoveScanner | Source/Bytecode | typisierte Pattern-Kandidaten mit Fundort; Templatezählungen abgleichen |
| Skry | Bytecode-/Source-Fakten | acht kanonische Relationsarten; Regelanzahl und Kantentypen nicht verwechseln |
| Knowdit / ReX / ItyFuzz | Repositorymodell, Muster, frühere Seeds | semantisches Mapping, kompatibler Suffix/Seed; Subtools einzeln registrieren |
| PARALLAX | gepinnter Fork, PTB, Objekt-/Oracle-Zustand | deterministischer Replay, Zustandsdelta, Messwerte und Artefakthashes |

Der siebenfache PropertySpec-Output umfasst Movy-Oracle/Harness, CLI-Matrix, QF_BV256, MSL, CVLM, Move-Regression und PARALLAX-Replaypayload. Ein erzeugtes Artefakt ist noch kein ausgeführter Test.

## 5. Graphen, vier Kùzu-Ausgaben und Speicher

AST, CFG, DFG/CPG, Call-/Type-/Taint-Graph, Protokoll-/Ausführungs-Dual-Graph und die vier fachlichen Maps sind Datenmodelle. Arrow, Pandas, NetworkX und PyG sind Ergebnisrepräsentationen. Beide Ebenen werden getrennt geführt.

Kùzus Python-QueryResult bietet `get_as_df`, `get_as_arrow`, `get_as_networkx` und `get_as_torch_geometric`. Der aktuelle Projektadapter nutzt bisher Zeilenlisten und Laufzeit. Die vier Konversionen müssen Spaltennamen, Typen, IDs, Kantenrichtung und Provenienz erhalten; optionale Bibliotheken werden nur für die betreffende Konversion installiert. Primärer schneller Austausch: typisierte Arrow-Batches; NetworkX für Graphalgorithmen, PyG nur für tatsächlich verwendete Graph-ML-Experimente.

- **Kùzu:** lokaler Multi-Hop-/CPG-Index; gepinnte Version, regelmäßige portable Exporte. Upstream ist seit 10.10.2025 archiviert; keine unbewiesene Wartungs-/Updateannahme.
- **Sophia III:** SQLite-Episoden und Negative Cache. Schlüssel enthalten Topologie, Invariante, Paketdigest, Schema-/Toolversion; Upgrade und TTL invalidieren alte Ablehnungen.
- **Cognee/ECL:** vorhandene eigene JSON-/SQLite-Feedbacklogik getrennt vom noch nicht nachgewiesenen Upstream-Cognee-Dienst. Bestätigte Erfahrung und ungeprüfte Hypothese bleiben getrennt.
- **Spanner:** globaler transaktionaler Graph/Registry. Die Testinstanz im Ziel läuft am 20.01.2027 aus; dauerhafte Sicherung und Betriebsentscheidung sind Pflicht.
- **BigQuery:** Historie, Zeitfenster, Graph-TVFs, Analyse/Kalibrierung und Telemetrie. Kein Cloud-Roundtrip pro Fuzzerinstruktion.
- **Cosmos DB:** Foundry-nahe Entscheidungen und Wissensprojektionen mit Change Feed, gleicher Quellrevision und Evidenz-IDs. Kein zweites widersprüchliches Grundbuch.
- **Neo4j:** optionaler Mirror. Ein Ausfall darf lokale Kandidaten nicht als durch Cypher validierte Findings zurückgeben.

## 6. Mathematik und adaptive Auswahl

### 6.1 Die tatsächlichen vier Suchdimensionen

D1: Protokoll/Sektor. D2: Defekttriplet. D3: konkrete Shared-Object-/Pool-/Dynamic-Field-Zuordnung. D4: Typparameter und Seed. Die vorhandenen drei MAP-Elites-Bins aus Drift/Coverage/Gas sind eine andere Implementierung und müssen gegen dieses 4D-Soll explizit abgeglichen werden.

Die drei kausalen Stufen bleiben: gleicher Zustandskanal; Producer→Propagator→Monetizer; Cross-Protocol-Brücken. Multi-Hop-Traversals sind über Tiefe, Frontiers, Typkompatibilität, Budgets und nachgewiesene Kausalität begrenzt.

### 6.2 Mehrere Modelle statt einer einzelnen Markov-Kette

1. Exakte U256-/modulare Arithmetik, Rundung, Skalierung und Invariantenerhaltung; keine f64-Ersatzrechnung für Move-Arithmetik.
2. QF_BV256-Pfadbedingungen und Solver-Racing mit echten Modellen/Gegenbeispielen.
3. Kausale Graph-/Taint-/Capability-Modelle und semantischer Vergleich alter Bug-/Patchpaare mit neuen Versionen.
4. MAP-Elites-Verhaltensarchiv und separat der bereits vorhandene zehnkomponentige Pareto-Vergleich.
5. UCB1 sowie erst nach Kalibrierung Discounting/Regimewechsel und kontextabhängige Zuteilung.
6. Zeitreihen-/Akkumulationsmodelle: intra-PTB, 1–10 Checkpoints, 1–5 Epochen, Versionswechsel, 30-Tage-Makrofenster.
7. Markov-/POMDP-Anteile mit expliziten Zuständen, Beobachtungen und geschätzten Übergängen. Der heutige manuelle Zustandswechsel allein ist keine probabilistische Policy.
8. Kalibriertes Zwei-Zeugen-Modell mit getesteten Fehlerquoten und Abhängigkeiten.

Bei bedingt unabhängigen Zeugen gilt beispielsweise
`posterior = prior*TPR1*TPR2 / (prior*TPR1*TPR2 + (1-prior)*FPR1*FPR2)`.
93,46% entsteht etwa aus prior0,15, TPR0,9 und FPR0,1 je Zeuge. Es ist kein universeller Beweiswert; Abhängigkeit und empirische Kalibrierung fehlen sonst. Ebenso müssen Population und Rechenschritt im historischen Trichter geklärt werden: 373.520→796 bedeutet rund99,79% Reduktion, nicht80,39%.

Der Reward verwendet gemessene neue Abdeckung, Informationsgewinn, reproduzierbare Zeugen, Laufzeit/Ressourcen und Fehlalarme. `score*1000`, geschätzte Bounties und pauschale Konfidenzen sind keine gemessenen Nettoerträge. Alte Muster werden auf neue Protokolle übertragen, aber erst nach neuem Scope-/Typ-/State-/Witness-Nachweis bestätigt.

## 7. Rust, Python und Ausführungsplattformen

**Rust:** exakte Arithmetik, Schedulerzustand, Ressourcen-/Timeoutkontrolle, Parallelsteuerung, stabile Prozess-/Transportverträge. **Python:** Graph-/SQLite-Adapter, SDKs, Analysen, Invarianten-/Harness-Synthese, Evaluation und KI-Projektionen. Gemeinsame Ereignisschemata statt doppelt implementierter Policy.

**Container/Devcontainer:** gleiche gepinnte Werkzeuge in VS Code, Codespaces und CI. Schnelle Offlinebasis und schweres Framework-Workerimage getrennt. Ein `/dev/shm`-Budget umfasst Forkdaten und gegebenenfalls Rays Object Store; die gemessene VM hat32GiB tmpfs, nicht die60GiB aus älteren Plänen.

**Ray:** begrenzte zustandslose Analysen als Tasks, Single-Writer-Zustand als Actor, große unveränderliche Daten als ObjectRefs. CPU/RAM/shm, Wiederholbarkeit, Timeout und Retry pro Auftrag. Rust entscheidet die fachliche Auswahl; Ray verteilt die gewählten Jobs und lernt nicht heimlich eine zweite Policy.

**Kubernetes/KubeRay:** sinnvoll für belegten Mehrknotenbedarf, Isolation und wiederholbare Worker-Pools. Erst Clusterinventar, Ressourcengrenzen und Tests; kein neuer kostenpflichtiger Cluster allein aufgrund des Projektnamens. Der geprüfte lokale Docker-Daemon läuft nicht, Ray ist dort nicht installiert, Azure-AKS-Liste war leer. GCP-Infra bleibt beim Migrationsverantwortlichen.

## 8. CI, Telemetrie und KI-Zusammenarbeit

GitHub Actions und Azure Pipelines verwenden dieselben Testkommandos und JUnit-/Artefaktverträge. Codespaces-Prebuilds beschleunigen reproduzierbare Starts, ersetzen aber keine CI. Die aktuelle GitHub-Anmeldung braucht für Codespaces zusätzlich den `codespace`-Scope. DevOps-JUnit-Erfassung darf fehlende Dateien nicht als Erfolg werten.

Telemetrie enthält event_id/run_id/task_id, Quellrevision, Paket-/Input-/Outputhashes, Frameworkversion, Checkpoint, Status, Dauer, Coverage und Ressourcen. Kandidat, reproduziert, verifiziert, timeout, unknown und error sind getrennte Zustände. BigQuery-Streaming wird erst mit Schema, Backpressure, Retry-/Offset-Konzept und Kostenbudget aktiviert; anfangs reichen geprüfte Batches. OpenTelemetry/Prometheus messen die reale Pipeline und deren Ausfälle.

Foundry, Gemini Enterprise, Codex, Copilot und weitere Modelle bekommen kurze Rollenpakete: Aufgabe, Quellrevision, relevante Symbole, Ein-/Ausgaben, Akzeptanztests und Budget. Wissen wird als versionierte Projektion mit Hashes geteilt, nicht als vermeintliches gemeinsames Gedächtnis. Gemini nutzt Recherche/Retrieval und gegebenenfalls registrierte ADK-/A2A-Agenten; Foundry bearbeitet klar abgegrenzte Implementierungs-/Reviewaufträge. Grok/Opus/Astra werden nur mit nachgewiesenem Endpoint und tatsächlichem Lauf als aktiv ausgewiesen.

Die letzte externe Sol-Prüfung funktionierte trotz erschöpfter nativer Credits, verbrauchte aber kumuliert328.964 Inputtokens, davon261.517 gecacht, und4.610 Outputtokens über mehrere Toolrunden. Delegation spart daher nicht automatisch Tokens. Vollständiger Master, Skillkatalog und gesamte MCP-Toolliste gehören nicht in jedes Rollenpaket.

## 9. Umsetzungsstufen und Tests

1. **Übernahme abschließen (W1):** Kopierbelege, Delta, Wiederherstellung und weitere Datenquellen durch Copilot abnehmen. Erst danach Ersin-Runtime und Fatma-Kostenabschluss.
2. **Reproduzierbare Basis (W2/W6):** ein Quellstand mit Fingerprints, Containerpins, Index und unverändert wiederholbare Offline-Tests.
3. **Ein echter vertikaler Lauf (W3/W4):** synthetischer Scope→Movy→zweiter Zeuge→Fork-Replay→Gate→Sophia/Kùzu→Telemetrie. Ein End-to-End-Lauf vor breiter Skalierung.
4. **Adaptive Varianten (W5):** mehrere Framework-/Seed-/Zeitfensteraktionen, richtige negative Rückmeldung, Upgradeinvalidierung und Vergleich gegen feste Baseline. Keine dauernde Wiederholung identischer Jobs.
5. **Verteilte Ausführung (W2/W6):** Container-Worker und Ray mit Messwerten skalieren; erst danach gegebenenfalls KubeRay. Fehler-/Wiederanlauf-, Ressourcen- und Datenkonsistenztests.
6. **Betriebsfreigabe:** scopegebundene Zielregressionen, reproduzierbare Zeugen und unabhängiger Review. Kein Fund allein aufgrund eines Datenbanklabels.

Bereits im Codex-Worktree korrigiert und gezielt geprüft: unsicherer Neo4j-Fallback, impliziter Kùzu-Reset, Sophia-DROP bei altem Schema und Nextest-JUnit-Pfad. Zusammen mit zugehörigen Graphprüfungen13Tests bestanden,1übersprungen; noch keine pauschale Aussage über alle Frameworks. Die geprüften Änderungen wurden in main f02f654 integriert; Cloud-CI43451979001 ist für diesen Commit erfolgreich. Historische lokale Testsummen bleiben auf ihren jeweiligen Umfang begrenzt.

## 10. Aktuelle Nachweise und Quellen

- `docs/coordination.json`: echte DevOps-Tasks, Rollen, Abhängigkeiten, Claim-Regel.
- `config/system-contracts.json`: vollständiger maschinenlesbarer Schnittstellen-/Modellstand.
- `docs/system-context.json`: kompakter Einstieg für Agenten.
- `artifacts/system-index-desktop/summary.json`:4970GitbekanntePfadpositionen,1279Symbole,0Python-Parsefehler zumIndexzeitpunkt; fehlendehistorischePfadesindseparatgezählt.
- `artifacts/cutover-2026-11-13/`: Migrationsbelege zur Übergabe an Copilot; kein Abschluss weiterer Quellen behauptet.
- GitHub-Frameworksmoke43447287179: erfolgreich aufb828cb0553332cc6b2d48db07e1e0b32fe991d8f; vierTools geprüft, Prover-Build übersprungen.
- Plan v11.9 Live-Verifikation (`shadow-control`, 16.11.2026): [`v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json`](reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json) — Vault `32..69b` lokal wiederhergestellt, `/dev/shm` Leak behoben (`100 % -> 7 %`, `0` Timestamp-Leak-Ordner), `4` RO Recovery Disks `/mnt/ro/*` in `/etc/fstab`, `9`-Arm-Rust-Kernel (`ToolArm::Knowdit`, `133` lokale / `193` VM-Rust-Tests bestanden) & Live-Daemon über alle `9` Arme verifiziert (`W1` weiter bei GitHub Copilot).

Offizielle Quellen: [Kùzu QueryResult](https://github.com/kuzudb/kuzu/blob/master/tools/python_api/src_py/query_result.py), [Codespaces-Prebuilds](https://docs.github.com/en/codespaces/prebuilding-your-codespaces/about-github-codespaces-prebuilds), [Azure JUnit](https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-test-results-v2), [Ray-Ressourcen](https://docs.ray.io/en/latest/ray-core/scheduling/resources.html), [BigQuery Write API](https://docs.cloud.google.com/bigquery/docs/write-api-intro), [Cosmos Change Feed](https://learn.microsoft.com/en-us/azure/cosmos-db/change-feed), [Gemini-Agenten](https://docs.cloud.google.com/gemini/enterprise/docs/agents-overview).
