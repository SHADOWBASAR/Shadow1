# Ersin5 Wiederaufnahme und Folgeplanung — 2026-12-31

**Status:** IN PROGRESS — konsolidierte PR7-/ADO-Readbacks, danach finale Native-Gates.
**Kein Produktiv-GO. E2=0, E3=0, full_loop_accepted=false. Mainnet-TX=0.**

## 1. Verbindlicher Integrationsstand

- Integrations-Worktree: `C:/Users/User/Desktop/Shadow1-g0-freeze-20261230`, Branch `feat/g0-unified-freeze`.
- Veröffentlichter Integrations-HEAD: `63e551cbfd7657884324be8671502eb5b15db5c4` auf `origin`, `gitlab` und `azure`; die finale PR7-/ADO-Abnahme wird auf den resultierenden SSOT-Commit erwartet. Die Statuspflege wird mit der additiven Reanchor-Runde committed.
- Alter Ersin5-Produktivstand bleibt `b872f582a5620f8be69ff5f4985208aa69753c11`; es gab keinen Cutover.
- Der Haupt-Worktree `Shadow1-openclaw-wt` ist weiterhin dirty; fremde Dateien und Scratch wurden nicht pauschal übernommen.
- Kanonischer Zielroot bleibt `/srv/shadow/prod` mit `repo`, `venv`, `data/memory`, `ipc`, `runtime` und `backups`.

## 2. Bereits belegte Ergebnisse

- Movy nativ: **67/67**, `OVERALL_EXIT=0`.
- Rust-G0: **11/11**, `RUST_G0_TEST_EXIT=0`; `bound_local_crates_count()==28` und `pub mod monitor;` bestätigt.
- Weitere bestandene Suiten: V7-Fetch/Manifest 67 + 5 Subtests, V7-IR 24 + 32 Subtests, Static 40 + 4 Skips, Revela 40 + 12 VM-Skips, Deploy 29/29, Control/Leontief 59/59, Movy-Inventar 43/43.
- Recovery-Runbook und Backup-Helper sind in `025f2449` committed; Syntax, Secretscan und read-only Dry-Runs sind belegt. **Kein Apply, Start oder Restore.**

## 3. Replay — aktueller ehrlicher Stand

Der vorhandene Lauf `/srv/shadow/staging/replay-failclosed-20261231T2150Z/test_run.log` endete mit **11 bestandenen Unit-Tests und 8/9 fokussierten Integrationstests**. Der Positive-Control `mint_gas_on_healthy_store_still_resolves_gas` scheiterte mit `InvalidLinkage` (`NARROW_EXIT=101`).

Die Ursache ist in der Fixture belegt: Die leere PTB lief auf `EmptyStore` ohne Sui-Framework-Linkages. Die bereits vorhandene Movy-Fork-Test-Harness installiert hierfür `SuiTestingEnv::mock_testing_std()`. Genau diese Fixture-Installation wurde ergänzt; keine Erwartung wurde abgeschwächt und kein Produktions-Fallback hinzugefügt. Die vorherige Remote-Datei wurde unter `replay-failclosed-20261231T2150Z/fail_closed_shared_and_gas_inputs.rs.before_pkg176` gesichert.

Der erste Wiederholungsversuch erreichte Cargo wegen des nicht interaktiven SSH-PATH nicht (`REPLAY_TEST_EXIT=69`, kein Compile/Test); der zweite scheiterte vor dem Test an der durch SSH entfernten Leerstelle in `RUSTFLAGS`. Mit explizitem Rust-PATH und quoting-sicherem `-Cdebuginfo=0` läuft derselbe fokussierte Test jetzt unter dem bestehenden Cargo-Lock und schreibt `test_run_pkg176_r3.log`. **Ein Erfolg, Commit oder Push der beiden Replay-Dateien wird erst nach `REPLAY_TEST_EXIT=0` erklärt.**

**Abschluss 2027-01-01:** r3 endete mit 9/9, schrieb aber keinen Exit-Marker. r4 zeigte mit 8/9 erneut `InvalidLinkage`; die Remote-Fixture war zwischen den Läufen auf die Version ohne `mock_testing_std` zurückgesetzt worden. Nach erneutem Upload und SHA-256-Vergleich mit der lokalen Fixture lief r5 mit identischem Hash vor/nach dem Test: **9/9, `REPLAY_TEST_EXIT=0`**. Commit `3e54b9e0438c94eabdee2cef8f35dd11ded94461` ist auf origin/gitlab/azure. Das CodeRabbit-Review läuft nun über PR #7 auf der vollständigen Kette.

## 4. Offene Gates in Reihenfolge

1. Replay-Terminal-Exit und Diff-/Secretscan prüfen; nur dann die zwei Replay-Dateien committen und auf alle drei Remotes pushen.
2. CodeRabbit auf der vollständigen aktuellen Kette erneut ausführen; die früheren 43 Befunde und 2 unverified Findings nicht pauschal als geschlossen behandeln.
3. ADO auf dem aktuellen HEAD ausführen und die zuvor roten Prometheus-, Leontief- und Inventar-Tests mit sauberer Checkout-/Import-Provenienz wiederholen. GitHub-Billing und GitLab-Quota bleiben Infrastrukturblockaden, keine grünen Gates.
4. Gleicher Commit auf beiden Ersin5-VMs: native Rust-/Python-/Framework-/Graph-Regression und Writer→Reader→Effect-Nachweise.
5. EB-Git-/Graph-/Serviceparität, frische Snapshots, isolierter Restore und Reader-Readbacks; danach getrennt Dry-Run, `--apply` und `--start`.
6. E2/E3 nur mit unabhängigen Zeugen, echtem Patched-Control und den geforderten wirtschaftlichen Nachweisen. Keine Bounty- oder Vollloop-Behauptung.

## 5. Qualitäts- und Recovery-Wahrheit

- ADO 45/46: abgeschlossen, aber failed. ADO Build **47** auf exakt `16179e48`: **1275 passed, 20 skipped, 5 deselected, 7 failed**; Rust-/Graph-/Infra-Schritte grün. Die fünf Prometheus-Fehler entstanden durch fehlendes `checkout: self` im Python-Job und dadurch importierte stale Quellen. Der Pipeline-Vertrag enthält jetzt `checkout: self` mit `fetchDepth: 1` und eine Regression dagegen. Zusätzlich wurden das SQL-Literal `1_999` zu `1999` und der Windows-only `cygpath`-Aufruf POSIX-portabel korrigiert. Vollständige betroffene Regression: **77 passed, 12 skipped, Exit 0**. Fix `6a4b6658` ist auf allen drei Remotes; ADO Build **48** wurde auf exakt diesen Commit gestartet.
- GitHub CI Run `53054539638` auf exakt `6a4b6658`: Python-/Rust-Jobs failed **ohne Runner und ohne Steps**, Sonar wegen `needs: python` skipped; das ist eine Infrastruktur-/Billing-Blockade, kein nachgewiesener Codefehler und kein Scan-/Quality-Gate-Erfolg. Die SonarCloud-API zeigt weiterhin nur die alte `a749eb14`-Analyse.
- Öffentliche SonarCloud-Baseline nur für die alte Revision `a749eb14`: **13 Bugs + 223 Vulnerabilities + 102 Code Smells = 338 offene Issues**, Duplikationsdichte 1,6 %; kein Coverage-Wert zurückgegeben. Diese Zahlen gelten nicht für den aktuellen HEAD.
- GitLab Pipeline 67 (`3269820374`) ist exakt `6a4b6658`; weiterhin failed, kein grünes Gate.
- SonarCloud: `https://sonarcloud.io`, Org `shadowbasar-2`, Projekt `SHADOWBASAR_Shadow12`. Automatic Analysis hat PR #7 auf `58e1e583` mit **ERROR / 8 Vulnerabilities** analysiert. Die vier Dateien wurden gezielt gehärtet und mit einer fokussierten Suite versehen: **158 passed + 32 Subtests, Exit 0**. Fix `2da65f82` ist auf allen Remotes; die neue PR-Analyse wird noch erwartet. Die Jetson-`/dev/shm`-Meldung ist fachlich ein False Positive (explizit verbotene Route), ihre Sonar-Transition wurde mit HTTP 401 abgelehnt und bleibt offen.
- **CI-/Sonar-Korrektur (2026-12-31T22:59:52Z):** `feat/g0-unified-freeze` ist jetzt in der GitHub-CI-Push-Whitelist und in der Sonar-Job-Bedingung enthalten; der Vertragstest wurde entsprechend erweitert. `test_sonar_ci_contract.py` + `test_pkg155_ci_dependencies.py`: **25 passed**, YAML `YAML_OK`, gezielter Secretscan ohne Befund. Der letzte CI-Lauf auf `a749eb14` scheiterte bereits vor Sonar in Python/Rust-Jobs; das ist kein grünes Gate.
- GitHub: Billing-Sperre. GitLab: `ci_quota_exceeded`.
- EB-VMs haben weiterhin abweichende Git-Stände und fremde Dirty-Dateien; Parität ist nicht behauptet.
- Runbook: `docs/reports/2026-12-31-ersinbasar-full-recovery-runbook.md`. Helper: `scripts/ops/backup_restore_ersinbasar_dual_vm.sh`.

## 6. Live-Nachtrag 2027-01-01 01:22 CET

- Replay ist bereits in `3e54b9e0` committed und auf allen drei Remotes; der fokussierte Fixture-Lauf ist 9/9 mit `REPLAY_TEST_EXIT=0` bestanden. Die beiden Replay-Dateien werden nicht doppelt committed.
- ADO Build **53** ist auf `refs/pull/7/merge` (`8cd24277679884124bd67d511ad29b5290604692`) **completed/succeeded**. Das ist ein grüner PR-Merge-Gate-Nachweis, noch kein Produktiv-GO für einen späteren HEAD.
- Die automatische SonarCloud-Analyse von PR #7 ist jetzt auf `2da65f82a53212b3b85b7a3a78a0a8a4f9e0010d`: **ERROR, 0 Bugs, 3 Vulnerabilities**. Offen sind `S8701` und `S8707` in `scripts/ops/validate_g0_graph_data_manifest.py` sowie `S5443` in `scripts/ops/sync_jetson_leontief_cross_node.py`.
- Zwei disjunkte Spezialisten beheben genau diese Restbefunde mit neuen Negativ-/Positivtests. Anschließend folgen Integration, fokussierte Regression, Secretscan, ein neuer Commit/Push und ein erneutes automatisches PR7-Readback. Keine weiteren Autoscan-Setup-Versuche.
- Die Jetson-False-Positive-Transition wurde mit HTTP 401 abgelehnt und bleibt offen. Kein Apply/Start/Restore, kein Produktiv-Cutover; E2=0, E3=0, full_loop_accepted=false.

## 7. PR7-R2-Veröffentlichung 2027-01-01 01:35 CET

- Die drei Restbefunde sind in `baf5b029db3f4c8d7e9063300047fbe922d3d560` committed und auf origin/gitlab/azure veröffentlicht. Der Validator nutzt einen statischen Remote-Bootstrap mit JSON-stdin und no-follow-Manifestöffnung; die Jetson-Canary prüft reale POSIX-Modbits und Symlink-Ketten, während die Legacy-shm-Ablehnung erhalten bleibt.
- Validator: **94 passed, 1 skipped**. Erweiterte Jetson-/Cross-Node-Regression: **122 passed, 1 skipped**. Gezielter Secretscan über alle vier Dateien: **keine Funde**. `git diff --check` ist sauber.
- Der Jetson-Agent hatte zunächst im bereits dirty Haupt-Worktree gearbeitet. Dessent Fremd- und Bestandsänderungen wurden nicht überschrieben oder pauschal übernommen; nur der abgegrenzte S5443-Fix und sein Test wurden in den Integrations-Worktree portiert.
- Neue automatische PR7-Analyse und CodeRabbit auf `baf5b029` laufen; ADO53 grün gilt nur für den vorherigen PR-Merge. Kein Produktiv-Cutover/Apply/Start/Restore, E2=0/E3=0.

## 8. Finales PR7-Readback 2027-01-01 01:55 CET

- Die Analyse auf `baf5b029` hatte nur noch `S8707` am Manifest-Opener gemeldet. Der finale Fix verwendet jetzt canonical `Path.resolve()` + `is_relative_to()` sowohl im Sanitizer als auch direkt am `os.open`-Sink, ohne die no-follow-/Regular-File-Prüfung zu entfernen. Die Remote-POSIX-Interpreterprüfung hängt nicht mehr vom hostseitigen Windows-`isabs()` ab.
- Validator-Regression: **101 passed, 1 skipped unter Python 3.12 und 3.13**. Die zuvor erweiterte Jetson-/Cross-Node-Regression bleibt **122 passed, 1 skipped**; Secretscan und Diffcheck sind sauber.
- Veröffentlichter HEAD ist jetzt `3ff7ff07f80abebbba5f89f05de9e5573dc0f55c` auf origin/gitlab/azure; PR7 zeigt auf diesen SHA. Neue automatische Analyse und ADO auf diesem HEAD laufen. Kein Produktiv-Cutover/Apply/Start/Restore, E2=0/E3=0.

## 9. SSH-S8701-Härtung 2027-01-01 02:05 CET

- Die Analyse auf `3ff7ff07` schloss S8707, meldete aber noch S8701 am Remote-SSH-Sink. `--host`, `--user` und `--key` werden jetzt vor dem Runner und erneut an jeder Kommando-Assembly-Stelle mit strikten Allowlists validiert; Remote-Sinks verwenden explizit `shell=False`. Der statische Bootstrap und JSON-stdin bleiben unverändert.
- Vier Suiten: **212 passed, 2 skipped unter Python 3.12 und 3.13**. Secretscan und Diffcheck sind sauber. Veröffentlichter HEAD: `b0cba6c85415ff338898808614d2c2dec7fc3b8a` auf origin/gitlab/azure.
- Neue automatische PR7-Analyse und ADO auf diesem HEAD laufen. Kein Produktiv-Cutover/Apply/Start/Restore, E2=0/E3=0.

## 10. Konsolidierte R3-Veröffentlichung 2027-01-01 03:27 CET

- Commit `6efa0b5c0ae808b278bd7eed6e7dfe1cc25926af` enthält die bisherigen PR7-Security-Fixes sowie Validator-Messwahrheit, V7-Managed-Path, Static-Cache-Unterscheidung, SMT-Multi-Root-Queue, Control-Source-Transition und Cross-Node-Paging/Ack/Revocation/Expiry. Haupt-Worktree-Fremddiffs wurden nicht pauschal übernommen.
- Gesamtregression: **404 passed, 17 skipped, 37 Subtests** unter Python 3.12; Validator/V7 unter Python 3.13: **240 passed, 1 skipped, 37 Subtests**. Secretscan und Diffcheck sind sauber.
- Cross-Node-R3 ist 15/15 grün; Static-Verträge 69/15 skipped; V7/SMT 66 passed/37 Subtests. Kein Produktiv-Cutover/Apply/Start/Restore; E2=0/E3=0.
- Nächster Schritt ist ausschließlich das commit-gebundene PR7-/ADO-Readback und danach die native Dual-VM-/Recovery-Abnahme.

## 11. PR7-Restbefunde und Sicherheitsfix 2027-01-01

- PR7 auf `fe4ad272` meldete **ERROR mit 2 Vulnerabilities**: `python:S5443` am SHM-Peerpfad in `scripts/real_dual_solver_smt_racer.py` und `pythonsecurity:S8701` am lokalen Python-Sink in `scripts/ops/validate_g0_graph_data_manifest.py`.
- Fix `793371bb8e87ff7e7a0614387f021ac32903d9be` ist auf origin/gitlab/azure. Der Remote-POSIX-Pfad wird segmentweise konstruiert; lokale Probes akzeptieren nur den laufenden Interpreter oder feste Shadow-Venv-Konstanten. Die Remote-Queue-Semantik und der statische Remote-Bootstrap bleiben erhalten.
- Fokussierte Regression: **253 passed, 1 skipped**; direkter Security-Contract-Probe und `git diff --check` bestanden. PR7 auf `793371bb` und ADO63 auf demselben Commit sind noch offen. ADO61 auf `fe4ad272` wird separat ausgewertet.
- Kein Produktiv-Cutover/Apply/Start/Restore; E2=0, E3=0, full_loop_accepted=false.

## 12. Native Dual-VM-Abnahme und V7-Abschluss 2027-01-01

- `844c88f2` behebt die V7-Allowlist nur für den exakt laufenden `sys.executable`-Symlink; andere absolute Symlinks bleiben verboten. `32da74ca` ergänzt die unveränderte Hash-Bindungsfixture um ein ausführbares POSIX-Shelläquivalent.
- Beide Staging-Clones sind exakt `32da74ca7def66fe4ce4808f6ff15a9e0583c16b`. VM1 und VM2: jeweils **313 passed + 32 Subtests**, `NATIVE_PY_R3_EXIT=0`; Rust-G0 jeweils **11/11**, `RUST_G0_R3_EXIT=0`. Die vorhandene Kompatibilitäts-Venv wurde explizit verwendet; der kanonische Venv fehlt weiterhin im Produktionsroot.
- PR7 auf `793371bb` ist **OK / 0 Vulnerabilities**; PR7 und ADO67 auf `32da74ca` sind noch offen. Deploy-Dry-Run läuft auf beiden Staging-Clones; kein Apply/Start/Restore und kein Produktiv-Cutover. E2=0, E3=0, full_loop_accepted=false.

## 13. Deploy-Snapshotfix und offene Schlussreview 2027-01-01

- `7671fdf4` trennt eine leere geladene Alt-Unit-Menge von echten `systemctl`-Fehlern; die vorherige Dry-Run-Warnung war eine `grep`-Pipeline bei leerer Ausgabe. Auf beiden VMs: Bash-Syntax **0**, **342 passed + 32 Subtests**, Rust-G0 **11/11**, Deploy-Dry-Run **0**.
- Die committed-only CodeRabbit-Schlussreview fand anschließend **6 noch gültige Befunde (4 major)** in `sync_jetson_leontief_cross_node.py` und `shadow_control_channel_bridge.py`: Assignment-Widerrufsfallback, Transaktions-Recheck/Revocation-Reset, Export-Snapshot-Ack-Mischung, globaler Sidecar-Konflikt, Seitenindexbreite und Source-Timestamp-Anker.
- Zwei disjunkte SDAO-Tracks bearbeiten diese Befunde mit Negativtests. Der erste Agentenversuch scheiterte nur am veralteten Provider und schrieb keine Dateien. **Kein Apply/Start/Restore/Produktiv-Cutover**, E2=0, E3=0, full_loop_accepted=false.

## 14. Integrierte Cross-Node-/Control-Fixes 2027-01-01

- `bce407c1` schließt die sechs CodeRabbit-Befunde und zusätzlich datenerhaltende Bestandsmigrationen: Assignment-Source-Zeit mit Legacy-`0`-Fail-Closed, Legacy-Reader-Revocation/Expiry, Export-Snapshot-IDs einschließlich gleichbleibender Seiten-Digests, transaktionale Revocation-/Checkpoint-Rechecks, seitenbezogene Sidecar-Konflikte und breite Seitenindizes.
- Lokale kombinierte Regression: **463 passed, 1 skipped, 32 Subtests**, `py_compile=0`, `diffcheck=0`; vollständige Cross-Node-Suite **145 passed**. Native R5 auf beiden VMs mit exakt `bce407c1`: jeweils **464 passed + 32 Subtests**, Bash-Syntax **0**, Rust-G0 **11/11**, Deploy-Dry-Run **0**.
- `4d9e64ed` schließt beide Auswahlrandfälle gemeinsam. Lokale Regression **470 passed, 1 skipped, 32 Subtests**; vollständige Cross-Node-Suite **152 passed**. Native Abnahme auf beiden VMs jeweils **471 passed + 32 Subtests**, Rust-G0 **11/11**, Dry-Run **0**. CodeRabbit **0 Befunde**, PR7 **OK / 0 Vulnerabilities**, unabhängige Evidence-Abnahme **GO nur für den nichtproduktiven Checkpoint** ohne offene P0/P1-Vertragsbefunde im Scope. ADO79 läuft noch. Kein Apply/Start/Restore/Produktiv-Cutover; E2=0, E3=0, full_loop_accepted=false.

## 15. ADO75-Diagnose und Legacy-Kompatibilität 2027-01-01

- ADO75 auf `60a40bac`: **10 failed / 1271 passed / 21 skipped**. Drei Fehler sind additive SSOT-Hash-Drifts; sieben entstehen durch das entfernte Legacy-Attribut `PEER_PULL_QUEUE`. Der Agent `shadow-vm2-ersin5-ci` ist online, also kein Offline-Blocker.
- `63e551cb` stellt das alte Attribut als Kompatibilitätsalias wieder her: expliziter Override oder lokale Grounded-Runtime-Queue. Die neue kanonische Multi-Root-Peer-Logik bleibt unverändert. Fokussierte Scheduler-/R3-Tests: **28 passed**.
- Die drei SSOT-Fehler werden durch eine neue additive Reanchor-Runde mit aktuellen Statushashes geschlossen; historische Pins bleiben unverändert. Finale Native-/PR7-/ADO-Gates folgen auf dem resultierenden Commit. Kein Apply/Start/Restore/Produktiv-Cutover; E2=0, E3=0, full_loop_accepted=false.

Maschinenlesbarer Stand mit Zeitstempel und nächsten Aktionen: `docs/reports/2026-12-31-ersin5-resume-and-next-plan.json`.
