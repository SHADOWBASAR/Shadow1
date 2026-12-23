# PKG-147 — Neue Azure-Primary, Framework-/Graph-Laufzeit und TODO-Karte

**Stand:** 2026-12-23, Live-Readbacks bis ca. 22:00 UTC
**Source-HEAD:** `b1fcb3729554ea9a15b773043a783875af89ce4b`
**Status:** `RUNTIME_ACTIVE_ACCEPTANCE_IN_PROGRESS`
**Evidenzgrenze:** `E2=0`, `E3=0`, `full_loop_accepted=false`.

Diese Karte ist die aktuelle Wiederaufnahmequelle für PKG-147. Sie ersetzt keine historischen Berichte und unterscheidet Installation, Prozesszustand, technische Funktionsproben und vollständige Writer→Reader→Effect-Abnahme.

## 1. Aktive Azure-Topologie

| Rolle | Azure-Ressource / Gast | Adresse | Nachweis |
|---|---|---|---|
| Primary | Ressource `vm2`, Gast `shadow-azure-primary`, RG `shad2333`, East US, `Standard_E8bds_v6`, Subscription `40b755f7-9d78-42f0-aff7-fd39635569ae` | `172.191.172.47` | SSH-, HEAD-, Hash-, Unit-, Listener- und Funktionsproben vorhanden; Vollabnahme offen |
| Heavy Verifier | `shadow-vm2-replacement`, RG `shads`, centralus, `Standard_E8ds_v6` | `20.83.33.78` | PKG-146 Cutover und produktiver Skry-E1-Lauf belegt; Cross-Node-Abnahme offen |
| Vorherige Primary | `shadow-azure-primary` | `20.91.202.61` | historisch/blockiert: wiederholte SSH-Banner-Timeouts; dort wurde kein Cutover ausgeführt |
| GCP und ältere Azure-Knoten | historische Referenzen | unter anderem `48.217.232.252`, `20.55.83.42`, `40.90.237.97` | **keine aktive Laufzeit und kein Deployment-Ziel; insbesondere kein aktiver GCP Secondary** |

Die Azure-IP `172.191.172.47` wurde live als `vm2-ip` in Subscription `40b755f7-…` und RG `shad2333` aufgelöst. Die VM-Ressource heißt `vm2`; das ist nicht mit `shadow-vm2-replacement` zu verwechseln.

**Storage-Persistenz:** `/srv/shadow` liegt auf dem verwalteten, persistenten 512-GB-`PremiumV2_LRS`-Datenträger `vm2_DataDisk_0` (`Detach`). `/mnt/shadow-expansion` ist dagegen ein lokaler temporärer 440-GB-NVMe-Datenträger (`Microsoft NVMe Direct Disk v2`). Dort liegen nur `pkg147_controller_target`, `pkg147_movy_target`, `pkg147_toolchain` und `lost+found`; diese Artefakte sind aus der gepinnten Quelle neu baubar und dürfen nicht als einzige Produktiv- oder Backup-Kopie gelten.

Die finale Abfrage bestätigt `findmnt`: `/dev/nvme0n2 -> /srv/shadow` und `/dev/nvme1n1 -> /mnt/shadow-expansion`. `azure-nvme-id` meldet `/dev/nvme0n2: type=data,lun=0` sowie `/dev/nvme1n1: type=local,index=1,name=nvme-440G-1`.

## 2. Belegter Primary-Laufzeitstand

- Aktiver Checkout: `/opt/shadow/current -> /srv/shadow/staging/pkg147_deploy_22f4fa7d/Shadow1_22f4fa7d`, HEAD `22f4fa7d333e2c7fc636615830651adb414bcb7f`.
- Laufende Binaries: Controller SHA-256 `be3450ec99b9e996e47ac23c3ec5d584cbbdad1ab4f24aa110a559765c8e30fa`; Movy SHA-256 `c5909e51ab46cd7b347bc0b249153fff31883c831ef9be3d5a24cae7304197a1`.
- `shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-prometheus-exporter`, `shadow-leontief-ucb-loop`, `shadow-formal-worker`, `shadow-static-decompile-loop`, beide Sui-Forks und Neo4j waren `active/running`, `ExecMainStatus=0`.
- Listener: `:9002`, `:9006`, `:9101` sowie Neo4j loopback `:7474/:7687`.
- Versionen: Sui `1.85.2-e36218779b8c`, Revela `1.0.0`, MoveScanner `1.1.3`, Z3 `4.13.4`, cvc5 `1.4.2`; Skry-Installation und 45 Regeln wurden separat belegt.
- Der Formal-Worker hatte beim eigenen Readback `NRestarts=51`; die übrigen genannten Units hatten `NRestarts=0`.
- Nach dem Supervisor-Deployment wurden um 21:55:45 UTC **7 aktive Movy-Worker und 0 `<defunct>`-Kinder** auf Primary gelesen. Auf VM2 waren gleichzeitig **0 aktive Worker und 0 `<defunct>`-Kinder**; die Non-Fuzz-Aktivierung dort bleibt eine offene Runtime-Aufgabe. Prozessnamen allein sind kein Stabilitäts- oder Fundnachweis.
- Pyth ist auf beiden VMs mit dem ownerfreigegebenen Secret in `/srv/shadow/prod/shadow-env` (`0600`, keine Repo-Ablage) aktiv. Der produktive Mixed-Source-Refresh belegte 12 Feeds: 5 erlaubte Hermes-Feeds und 7 explizit markierte Onchain-Feeds. Der Orchestrator nutzt inzwischen reale Hermes-VAAs; `publish_time=1798063209000` und `observed_price_usd=0.56593079` wurden nach dem Freshness-Fix gelesen. 403 `Not entitled` und 404 unbekannte Feed-IDs werden nicht umgangen.
- Jetson `gen-341905794-2539c6a71f15`: 196 Priors, alle Guards, identische Arrow-/SBF-/JSON-SHA-256 auf beiden Azure-VMs. Die historischen Jetson-Push-Hooks auf Alt-Azure/GCP wurden mit Backup deaktiviert. Ein Rust-Reader-Log wurde danach noch nicht beobachtet und ist nicht Teil dieser Zustellungsbestätigung.

## 3. Writer→Reader→Effect-Landkarte

~~~mermaid
flowchart LR
  subgraph FW[Frameworks auf Primary]
    M[Movy fuzz / replay / trace / analysis]
    R[Revela / Skry / MoveScanner]
    P[Z3 / cvc5 / sui-prover]
  end
  M --> IPC[Persistente IPC / Arrow / SQLite Queue]
  R --> IPC
  P --> SMT[Grounded SMT / Solver Witnesses]
  SMT --> IPC
  IPC --> LB[Ladybug Standard-Writer]
  IPC --> G[Graphnosis / Helix / DuckPGQ / Neo4j]
  LB --> LU[Leontief + UCB Feedback]
  G --> LU
  LU --> RC[rust_controller]
  LU --> PY[Python sui_audit_workflow / Services]
  RC --> CLR[Closed-Loop Receipts / naechste Pruefauftraege]
  PY --> CLR
  F9002[sui-fork :9002] --> M
  F9006[sui-fork :9006 patched control] --> RC
  M -. Zombies und Dependency-Closures offen .-> IPC
  P -. Prover status=0 / Lint exit=1 .-> SMT
  F9002 -. GetServiceInfo Timeout beobachtet .-> RC
  G -. vollstaendige Reader-/Cross-Node-Wirkung offen .-> LU
  CLR -. UNPROVEN; patched_control=NOT_RUN .-> NEXT[Keine E2/E3-Hochstufung]
~~~

Ladybug ist der produktive Standard-Writer für Movy/Skry/Revela. Kùzu bleibt historisch/read-only und wird nicht gelöscht. Der Controller-Journalbeleg `KuzuCache outcome=FreshIndex source=shm_arrow_lbug` und reale UCB-/Closed-Loop-Dateien belegen einzelne Reader-/Feedback-Wirkungen, nicht die gesamte Kette.

## 4. Movy-Exporter: technische Fixture, kein Protokollnachweis

Das abschließende, ausdrücklich isolierte Testfixture liegt unter `/tmp/pkg147_export_demo_v2`; Ausgaben liegen unter `/srv/shadow/prod/movy_runs/export_demo_v2`.

- `export-repo-info`: Exit 0, **1 Modul, 1 Funktion, 0 Call-Kanten, 0 Structs, 1 Funktions-Metadatenzeile**.
- `call-graph`: Exit 0, DOT 56 Bytes.
- `type-graph`: Exit 0, DOT 177 Bytes.
- SQLite-Readback: `contract=1`, `function=1`, `move_function_metadata=1`.

Das erste Fixture mit Adresse `0x1` war ungeeignet, weil Movy Sui-Standardadressen filtert; das korrigierte Fixture verwendet `0x42`. Diese technische Probe ist weder ein produktiver Protokoll-Export noch ein Bug-Bounty-Fund. Aftermath/x_oracle benötigen weiterhin vollständige Dependency-/Edition-Closures.

## 5. Protokoll-Replay: bestätigter Digest, realer Fehler

Über dieselbe projekteigene Mysten-GraphQL-Route, die auch `movy sui trace-tx` verwendet, wurden drei Transaktionen im Fork-Checkpoint `341905794` mit `SUCCESS` gefunden. Für genau einen Digest wurde der Trace ausgeführt:

- Digest: `4mQ6QWUnVdfZfqKehcz4M3VbkFRqoegXyyjqw1kzPjhZ`.
- GraphQL-Discovery: Exit 0, `status=SUCCESS`, `checkpoint=341905794`.
- `movy sui trace-tx --sequence --trace`: **Exit 101**.
- Fehler: `MISSING_DEPENDENCY` für `0x2::object`, anschließend `UNEXPECTED_VERIFIER_ERROR` im ConsensusCommitPrologue.
- Log: `/tmp/pkg147_trace_4mQ6QWUnVdfZfqKehcz4M3VbkFRqoegXyyjqw1kzPjhZ.log`.

Damit ist die Digest-Route belegt, nicht aber ein erfolgreiches Protokoll-Replay. Die native `math::max`-Canary bleibt ebenfalls nur eine Canary.

## 6. Graph-, Domänen- und Feedback-Belege

- Reale `ucb1_bi_telemetry.jsonl`- und `closed_loop_receipts.jsonl`-Einträge enthalten `leontief_prior`, `ucb_arm`, `verifier_family`, `payload_sha256` und `next_decision`.
- Die gelesenen Receipts blieben `UNPROVEN` mit `patched_control=NOT_RUN`; UCB-Metriken und Receipts werden nicht als E2/E3 gewertet.
- Controller-Journal: wiederholte `Episode recorded ... neo4j_updated=true` sowie DomainKnowledge-/Sophia-/Cognee-Wirkzeilen.
- Neo4j Discovery antwortete loopback mit Version `5.26.35`; gleichzeitig meldeten Metriken `neo4j_dual_graph_nodes=0` und `shadow_neo4j_dual_graph_nodes=NaN`. Die vollständige Projection-/Reader-Wirkung ist daher nicht abgenommen.
- `shadow_kuzu_l2_status=0` ist ein Telemetrie-/Pfadstatus und keine Aussage, dass historische Kùzu-Daten gelöscht wurden.
- Knowdit wird im Static-Loop mit `SKIPPED_NO_NEO4J_PASSWORD` übersprungen. Es werden keine Credentials erfunden oder umgangen.
- Helix, ArcadeDB, Cognee ECL, Sophia III, Corpus und Domänenwissen benötigen weiterhin getrennte Reader-/Effect-Nachweise; ArcadeDB ist nicht aktiv belegt.

## 7. Offene technische Blocker

1. **Movy-Supervision:** defunct Kinder und wiederholte Worker-Neustarts beseitigen; vorhandene Reaping-Tests nicht abschwächen und danach VM-Readback durchführen.
2. **Formal-/Build-Gates:** `sui_move_build_lint exit=1` mit `non_benign_warnings=12` diagnostizieren; `shadow_sui_prover_status=0`, `verified_specs=0` und Formal-Worker-Restarts getrennt beheben.
3. **gRPC:** beobachteten `GetServiceInfo ... grpc_status=Cancelled / Timeout expired` auf `:9002` reproduzieren und beheben; Listener allein reicht nicht.
4. **Dependency-Closures:** reale Protokoll-Exporte und den bestätigten Trace-Digest mit vollständiger Move-Dependency-Hydration ausführen.
5. **Reader-Wirkung:** direkte Ladybug-Reader-Auflösung und Neo4j-/Helix-/Sophia-/Domänen-Reader mit gebundenen Receipts abnehmen.
6. **Dual-Azure-Sync:** einen Zero-Overwrite-/Monotonic-Sync zwischen `172.191.172.47` und `20.83.33.78` ausführen und beidseitig zurücklesen.
7. **Pyth:** erledigt für Secret-Ablage, Consumer und echte Hermes-/Onchain-Telemetrie auf beiden VMs. Feed-spezifische 403/404 bleiben als Berechtigungs-/Kataloggrenze dokumentiert; keine Umgehung.
8. **OpenClaw/Tailscale:** nur CLI-Installation belegt; Pairing erst mit gültiger Pairing-URL oder Join-Code, ohne Gateway-/ACL-/Credential-Änderung.
9. **Backup/Restore:** vollständiges Backup-Inventar, externe Binary-/venv-/Graph-/IPC-Abhängigkeiten und Wiederanlaufreihenfolge durch einen echten Restore-/Rollback-Drill beweisen.
10. **Modelle/Integrationen:** DeepSeek bleibt nach dem erneuten Authentifizierungsfehler ungenutzt; GitLab `ci_quota_exceeded`, SonarQube-/Elastic-/Cognee-Restbefunde separat behandeln.
11. **VM2 Movy:** 0 aktive Worker beim letzten Readback; Non-Fuzz-Subcommands und Worker-Wirkung erneut live abnehmen.
12. **Jetson-Reader:** Zustellung und Hashes sind bewiesen, aber noch kein Rust-Reader-/UCB-Wirkungslog; dies getrennt von der erfolgreichen Zustellung abnehmen.

## 8. Backup-, CI- und Schutzstand

- Source-Bundle, Sync-Manifest, Build-/Install-Receipts und der persistente `/srv/shadow`-Datenträger sind vorhanden; das ist noch kein Vollrestore-Nachweis. Der temporäre Expansion-Datenträger muss bei einem Hostwechsel neu aufgebaut werden und ist kein Backup.
- GitHub-CI auf `22f4fa7d`: Runs `51380454247` und `51380454239` erfolgreich. Für den neuen PKG-147-Dokumentationscommit ist eine neue CI erforderlich.
- GitLab-Pipeline `3239964678`: `ci_quota_exceeded` vor Jobstart; kein GitLab-Erfolg wird behauptet.
- Keine DB-/Graph-/Korpus-Resets, keine Mainnet-Transaktionen, keine Credential-/Gateway-/ACL-Änderungen, kein Force-Push und kein Agenten-Kill.
- `bound_local_crates_count() == 28` und `pub mod monitor;` bleiben geschützt. Fremde Dirty-Diffs und ungetrackte `_tmp_`-/`_dump`-Dateien werden nicht committet.

## 9. Verifikation dieses SSOT-/Berichtsdiffs

- Integrationscommits: `5a9d4827` (Rust/Supervisor/Pyth/Jetson), `1f1132ed` (konfigurierbares Jetson-SSH-Timeout), `b16cd57c` (Jetson-Daten und Dual-Azure-Receipt), `b1fcb372` (Hermes-`publish_time` im Orchestrator und Cache). Alle vier sind auf GitHub und GitLab gepusht.
- Final selbst ausgeführte Tests: **49/49 Supervisor**, **11/11 Prover**, **13/13 PARALLAX**, **12/12 Pyth-Refresher**, **14/14 Jetson-Sync**, **17/17 Pyth-Freshness** sowie `cargo check --tests --locked` Exit 0 und `gitops_guard` mit 28 Crates Exit 0.
- CodeRabbit-Befunde zu Cache-Freshness, Rotations-/PID-Buchführung, Racer-Quarantäne, bounded Discovery und Jetson-IPC wurden behoben. Die verbleibende Major-Frage zur Reaper-Nebenläufigkeit wurde anhand der sequenziellen `main()`-Schleife widerlegt; kein paralleler Reaper existiert in diesem Zeitfenster.

- Drei JSON-Dateien parsen fehlerfrei; `git diff --check` und `gitops_guard.py check-protection` mit 28 gebundenen Crates sind erfolgreich.
- `tests/test_azure_artifact_sync.py`: **9/9 bestanden**.
- `tests/test_framework_function_map.py`: **6/7 bestanden**. Der unveränderte Alt-Test erwartet `symbols_catalog_entries == 7112`, der aktuelle Index enthält 7115. Kein Test oder Zähler wurde angepasst.
- `tests/test_canonical_docs_and_contracts_parity.py`: **19/22 bestanden**. Unverändert offen sind dieselben drei Alt-/Hygienebefunde `coordination.json#/current_execution/entry` ohne `#`, die historische Cloud-Topologie-Assertion auf die alte Subscription/IP und eine fehlende Quarantänedatei `sync_delta_log.jsonl.legacy_belobog_quarantine` beziehungsweise `.quarantined.jsonl`. Diese Tests wurden nicht zum Grünwerden verändert.
- Das erste unabhängige Vier-Dateien-Review fand zwei Inkonsistenzen (Unit-Liste und Staging-Pfad); beide wurden korrigiert. Die zusätzliche Nachprüfung endete ohne Ergebnis im Zeitlimit und wird nicht als PASS ausgegeben.
- CodeRabbit meldete eine Major-Persistenzfrage zur Expansion-Disk. Azure-Storage-Readback, `findmnt` und `azure-nvme-id` belegen die oben dokumentierte managed-/local-Trennung; die Konfiguration und Restore-Hinweise wurden entsprechend korrigiert.
