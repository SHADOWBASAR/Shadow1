# Commit- und VM-Readback, 16. Dezember 2026

Auftrag: `COMMIT-START-20261216`, Owner: vorhandenen Stand committen und VMs voll starten. Beobachtungsfenster 01:55–02:04 UTC. Die spätere lokale Integration wird unten separat abgegrenzt.

## Git und Ausführungsgrenzen

- Ausgangsrevision `93d49602cbea941cd0e1b1535c380daeb4e6058f`; Movy-Fixes `3bd984db` und `93d49602` waren bereits committed und mit 34 Tests geprüft. Diese abgeschlossene Prüfung wurde nicht wiederholt.
- Während der Arbeit entstand parallel `fcc3a3ecd27597ed71e958c65cafd7dacfae6a8d` mit 93 Dateien. Dieser Commit wurde nicht durch diesen Coordinator-Run erzeugt; die tatsächliche ausführende Session ist nicht belegt. Keine Rücksetzung, kein Amend, kein Doppelcommit.
- `fcc3a3ec` enthält Foundry-/Neo4j-Vorlagen, Skills, Quellcode und Swarm-Metadaten. `.openclaw/` und `data/data/` wurden ignoriert, nicht committed. Die Root-Dateien IDENTITY.md/USER.md sind leere Vorlagen, keine ausgefüllten Nutzerprofile.
- Kein Push, PR, Deployment oder aktuelle CI-/Sonar-Abnahme dieser lokalen Änderungen durch diesen Auftrag. Vorhandene fremde Arbeit blieb erhalten.

## Betriebsreadback

| Host | Revision / Erreichbarkeit | Tatsächlicher Befund | Aktion / Grenze |
|---|---|---|---|
| Azure `shadow-azure-worker`, `20.55.83.42` | VM running; SSH Exit 0; Gast `46e8d9e89c7f3c9b24226a2df90e931b0cbcb155` | Zunächst 7/7 geprüfte Dienste active. Root 95 GiB frei. `/mnt` fiel von 47 auf 35 GiB frei; Kùzu-CPG-Datei wuchs bis 165 GiB. Orchestrator wiederholt `status=11/SEGV`, zuletzt `NRestarts=24`. SQLite-Quelle meldet fehlende Tabellen; Controller meldet `WITHDRAWN_FAIL_CLOSED`. L0-L9-Timerjob `Result=timeout`, `ExecMainStatus=15`. | Nur `shadow-movy-orchestrator.service` kontrolliert gestoppt, danach `inactive/dead`, `MainPID=0`. Um 02:03:51 UTC weiterhin gestoppt, `/mnt` weiter 35 GiB frei. VM, Neo4j, Rust-Controller, Formal-Worker, Exporter und Forks 9002/9006 bleiben aktiv. Keine DB gelöscht, migriert oder zurückgesetzt. |
| GCP `shadow-gcp-worker` | IAP-SSH Exit 0; `74cf6b3c5e31614d5b0cdc26cb20010bec0b4817` | Controller, Movy, Formal, Exporter und Fork 9002 active; Exporter HTTP 200. RAM 62 GiB, 56 GiB verfügbar; Root 30 GiB frei. Engine/PTB/Watchdog/Bridge-Timer active. | Kein Start nötig. Bridge scheitert mit `PermissionError [Errno 13]` unter `/srv/shadow/prod/data/movy_runs/cetus_clmm/output_latest/queue` bzw. `corpus`, `ExecMainStatus=1`. Keine Rechteänderung oder wirkungslose Neustarts. |
| GCP `shadow-spot-recovery` | IAP-SSH Exit 0; `74cf6b3c5e31614d5b0cdc26cb20010bec0b4817` | Frühere SSH-Störung in diesem Readback nicht reproduziert. Controller, Movy, Formal, Exporter, Forks 9002/9006 active; Exporter HTTP 200. RAM 110 GiB, 85 GiB verfügbar; Root 37 GiB und `/srv/shadow` 144 GiB frei. Bridge/Backup zuletzt Exit 0. | Kein Start nötig. HTTP 404 auf Fork-Root ist kein semantischer Fork-Health-Test. |
| Jetson `or@192.168.178.36` | SSH Exit 0; Git-Revision nicht belegt | User-Leontief-Timer active; letzter Lauf 02:55:08–02:55:23 CET `Result=success`, `ExecMainStatus=0`. RAM 7.2 GiB, 5.2 GiB verfügbar; Root 248 GiB frei. GPU-Momentaufnahme 0 %. | Erfolgreich beendeter oneshot ist kein Startbedarf. Kein neuer Run, keine GPU-/Reader-/E2-Abnahme aus Timerstatus. |

Azure-Neo4j wurde unabhängig von den Orchestrator-Logs direkt gelesen:

```sh
printf 'RETURN 1 AS ok;\n' | timeout 20 cypher-shell -a bolt://127.0.0.1:7687 --format plain --non-interactive
```

Ergebnis `ok / 1`, SSH-Prozess Exit 0. Eine frühere kombinierte Shell-Ausgabe hatte einen Quotingfehler beim Exitcode-Label; nur dieser isolierte Aufruf zählt als Query-Exitcode-Nachweis.

## Lokale Korrekturen nach `fcc3a3ec`

1. **Foundry-Testisolation:** OS-Basisvariablen SYSTEMROOT/WINDIR bleiben für Windows-SSL erhalten; sonstige Umgebungswerte, insbesondere Credentials, werden weiterhin entfernt. Kein Produktions-TLS verändert. Regression beweist explizit die Credential-Isolation.
2. **Katalog-Anti-FP:** `scripts/ops/batch_verify_100plus_catalog.py` erzeugte zuvor künstliche SAT-Status, Solverfamilien und Formelhashes aus Katalog-IDs und leitete E2 aus TVL/Protokollnamen ab. Dies ist entfernt. Jetzt reine Offline-Inventur: keine Solver-/Gate-Ausführung, Tier NONE, `verified_findings=[]`, E2/E3=0; keine fachfremden Seed-Ersatzzuordnungen; Inventarhash über alle Zeilen. Standardausgabe liegt unter `out/`, nicht über einem historischen Evidenzartefakt.
3. **Overwatch:** Ungeprüftes `ONLINE_IAP/ok=True` und Produktionscode-Sonderzweig `PYTEST_OFFLINE_MOCK_CLEAN` entfernt. POC und Worker werden unabhängig mit ihren tatsächlichen Projekt-/Zonenangaben abgefragt. Ein Fehlschlag darf nicht als ONLINE erscheinen. Azure-Ressourcengruppe auf den live bestätigten Wert `RG-ERSINB-6722` korrigiert.

**Nicht als Evidenz akzeptiert:** `artifacts/inventory_checks/100PLUS_FINDINGS_BATCH_VERIFICATION_RECEIPT.json` aus `fcc3a3ec`. Dieses historische Artefakt wurde erhalten, nicht neu erzeugt oder als gültiger Befund übernommen. Labels daraus belegen weder echte Solverläufe noch unabhängige Witnesses, patched/unpatched Replay, Reward oder Bounty-Akzeptanz. Kein Downstream-Import dieses Artefakts durch diesen Auftrag.

## Prüfungen

- Erster Foundry/Cosmos/Jetson-Lauf: 33 passed, 2 failed; beide Fehler beim Windows-SSL-Kontextaufbau in der geleerten Testumgebung.
- Nach Testisolationsfix Foundry: 8 passed, 6 subtests passed, Exit 0.
- Gemeinsamer Lauf nach Anti-FP-Fix: **45 passed, 6 subtests passed**, Exit 0 (34.86 s):

```text
.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_batch_catalog_no_evidence_promotion.py tests/test_cosmos_memory_mcp.py tests/test_pkg85_jetson_cross_node_receipt.py foundry/test_cloud_connections.py tests/test_plan_navigation.py
```

- Planindex: 107 Dateien / 124 Mermaid-Diagramme indiziert, Exit 0. Kein Rendering-/Architektur-Abnahmebeweis.
- UTF-8/AST/JSON-Preflight: 47 Python-/JSON-Dateien syntaktisch lesbar, keine Parsefehler. Ein URL-Credential-Muster in `tests/test_cosmos_memory_mcp.py:98` ist ein negativer Test mit Platzhaltern, kein tatsächliches Secret. Musterprüfung ist keine vollständige Secret-Garantie.
- `git diff --check` für die Änderungen und `git diff-tree --check fcc3a3ec^ fcc3a3ec`: Exit 0.
- `scripts/release/gitops_guard.py check-protection`: Exit 0, `ok=true`, 28 lokale Crates und Monitor-Schutz erhalten. Der erste Aufruf unter `scripts/gitops_guard.py` scheiterte mit Datei-nicht-gefunden; der richtige Pfad wurde aus Git ermittelt.
- Der Reviewer-Mustertreffer in `fcc3a3ec:foundry/test_cloud_connections.py:256` ist `credential = object()` im Unit-Test, kein Secret. Die Vorlage USER.md/IDENTITY.md enthält keine ausgefüllten persönlichen Daten.
- Overwatch-Worker: `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_pkg78_mcp_guard_and_overwatch.py`: **8 passed in 14.07 s**, erfolgreicher Toolabschluss; anschließendes `diff --check` explizit Exit 0. Zusammen mit dem Coordinator-Lauf sind **53 unterschiedliche Tests und 6 Subtests bestanden**.
- `gitops_guard.py check-staged --allow-file out/commit-start-20261216-allow.txt`: Exit 0, genau 7 freigegebene Dateien, keine Fehler/Warnungen.
- Der unabhängige Reviewer hat den Parallelcommit geprüft und die oben korrigierten Risiken benannt. Die zweite, eng begrenzte Prüfung des finalen Fix-Diffs ist angefordert, zum Commit-Zeitpunkt aber noch nicht zurückgegeben. Kein unabhängiges Final-PASS, kein Deployment-Gate daraus abgeleitet.

## Agenten und Ownership

- [GCP-Operator](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-gcp-operator%2Fdashboard%2Ftask-chat): GCP/Jetson gelesen; keine Starts nötig, keine Cloud-/DB-/Credential-/ACL-Mutation.
- [Lead Dev](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-lead-dev%2Fdashboard%2Ftask-chat) → bestehender Rust/Python-Worker: exklusiv Overwatch, dessen Tests und Azure-Targetkonfiguration. Lead selbst besitzt keine Exec-/Schreibtools; die Workerroute wurde verwendet.
- [Lead Deploy](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-lead-deploy%2Fdashboard%2Ftask-chat): Foundry-Ursache eingegrenzt, ohne Schreib-/Exec-Tools blockiert beendet. Coordinator führte danach den lokalen Patch und Test aus.
- [Evidence Reviewer](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-evidence-reviewer%2Fdashboard%2Ftask-chat): read-only Review des Parallelcommits und gezielter Fix-Review. Ein angenommener Auftrag zählt nicht als Abnahme.

## Wiederaufnahme / echte Blocker

1. Azure-Orchestrator erst nach kausal belegter Behebung von SEGV/CPG-Wachstum und Prüfung des konsistenten Restorepfads wieder starten. Vorher erneute Kapazitäts-/Writer-Prüfung; keine pauschale Löschung von Worker-Verzeichnissen oder aktiven DBs.
2. GCP-Bridge: Pfade, Service-Identität und Dateneigentum prüfen; minimalen zulässigen Fix testen, nicht pauschal Rechte öffnen.
3. Lokale/VM-Revisionen kontrolliert synchronisieren (Backup/Rollback/Reader-Readback). Lokaler Commit ist kein Deployment.
4. Generation-bound Reader-Receipt, unabhängige Witnesses und echte patched/unpatched Controls fehlen weiterhin.

**Gesamtstatus:** VMs eingeschaltet, aber kein vollständiger Produktionszustand. E2/E3 nicht hochgestuft; `full_loop_accepted=false`. Antigravity-Board nicht beschrieben, keine direkte Zustellung dorthin behauptet.
