# SHADOW Gast-Readback — 17.12.2026, 14:27 UTC

Rein lesender Nachlauf zum datierten Board #357 und den vorhandenen Berichten `docs/reports/2026-12-17-full-runtime-execution-matrix.md`, `docs/reports/2026-12-17-movy-live-cli-rootcause.md`, `docs/reports/2026-12-17-vm-handoff-gates-prod-review.md`. **Kein** neuer Build, Dienststart, Graph-/DB-Writer, Corpus-Lauf, Git-Push oder E2/E3-Nachweis durch diesen Readback.

## Revisions- und Quellenstand

- Desktop `feat/movy-01-06-integration` HEAD `95fb36428a517a4719eb1255582b81a797c24d55`; `git ls-remote --exit-code origin refs/heads/feat/movy-01-06-integration` dieselbe Revision, Exit 0. GitHub Clean Index Gate [49918961803](https://github.com/SHADOWBASAR/Shadow1/actions/runs/49918961803) meldet completed/success für diese SHA. Das ist keine Gast- oder Framework-Abnahme.
- Arbeitsbaum beim Readback dirty: fremde bzw. noch unzugeordnete Dokument-/Movy-/Verifier-/Teständerungen und untracked `artifacts/context_refresh_20261217/` sowie Berichte. Diese Dateien weder gestaged noch überschrieben.
- Antigravity Board `75874a49-d105-4ef7-a962-42322acb806b/.system_generated/swarm/board.jsonl`: 357 Records, SHA256 `0a79e8bebe4c0247fb4ba1b77519244f7b214ec582bd964df25e013f1b5fda08`; keine Einträge nach #357. Exklusive Schreibaufträge #354 GCP Primary, #355 Azure, #356 Secondary sowie #357 SSOT ohne beobachtete offizielle Freigabe. Board nicht verändert.
- Zwei neue lokale Commits seit vorigem Readback `32dc02d9` (aktive Cloud-Zielrouten) und `05569547` (gated Skills) sind Teil von `95fb3642`; keine Doppelimplementierung. `docs/coordination.json`/ältere Master-Index-Pointer bleiben historisch, nicht heutiger Gastnachweis.

## Gäste und Grenzen

| Ziel | Neu beobachtet | Getrennt offen |
|---|---|---|
| GCP Primary `shadow-spot-recovery`, `cs-poc-ztew0bop6s0tpsplajemt7d/europe-west3-a` | Neuer IAP-Befehl `gcloud compute ssh ... --command="date -u -Is; df -P /srv/shadow /dev/shm; git ...; systemctl is-active ..."` scheitert **vor Gastzugriff** mit `Reauthentication failed. cannot prompt during non-interactive execution`, gcloud Exit 1. | Letzter Gaststand aus der früheren direkten Matrix: Checkout `e191c2a9`, `/srv/shadow` voll/nahe voll, native Movy-CLI-Fehler. Keine frische Kapazitäts-, Prozess- oder 6+2+1+1-Quittung. Interaktives `gcloud auth login` ausschließlich durch berechtigten Owner/Operator, kein Credential-Bypass. |
| GCP Secondary `shadow-gcp-worker`, `groovy-camera-517513-i1/europe-west3-b` | Derselbe **vor-Gast** Reauth-Fehler, Exit 1. | Letzte direkte Belege: Root 100 %, `kuzu_db` 102.6 GB und falsches identisches `:9002` für gepatchten/ungepatchten Fork; keine aktuelle Gesundmeldung oder Freigabe neuer DB-/Build-Jobs. |
| Azure `azureuser@20.55.83.42` | SSH Exit 0, UTC `2026-12-17T14:27:26+00:00`, Checkout `290d4f0`; `/mnt` 32 % belegt (199418352 KiB verfügbar), `/dev/shm` 1 %. `shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-formal-worker` jeweils **active/running** und Result=success. `shadow-movy-l0-l9-engine.service` **failed**, Result=timeout, ExecMainStatus=15; Timer **inactive/dead**. | Azure Heavy-Verifier ist teilweise gestartet, **nicht** voll funktionsabgenommen. Gastcheckout hinter `95fb3642`; separate vorherige SHA-Prüfung der Orchestrator-Datei ergab die alte `290d4f05`-Version. Laufende Dienste belegen keine aktuelle target-bound Revela-/Skry-/Prover-/Graph-Readerwirkung. Kein L0–L9-Neustart wegen #355 und ausstehender Fehler-/Backupprüfung. |
| Jetson `or@192.168.178.36` | SSH Exit 0. Beim ersten `systemctl --user show` um 14:27:26 UTC Service `activating/start`; begrenzter Folgereadback: `shadow-jetson-leontief.service` **Result=success, ExecMainStatus=0, ExecMainExitTimestamp=17.12. 15:27:31 CET**. `shadow-jetson-leontief.timer` **active/waiting**. Kein zweiter Lauf gestartet. | Erfolgreicher Edge-Job ≠ Zustell-/Rust-Readerabnahme. Am 16.12. waren Azure-Arrow/SBF-Hashes `71845a4f...`/`a2795bef...` mit den im `jetson_delivery_receipt.json` genannten `090d6ef4...`/`a069b76e...` nicht identisch; diese Abweichung wurde heute nicht durch ein neues Reader-Receipt behoben. |

## Vorige Funktionsproben nicht wiederholt

Am 16.12. antworteten die drei Cloud-Exporter per HTTP 200, und Z3/cvc5 beantworteten eine neutrale arithmetische UNSAT-Formel auf jedem Gast korrekt; neun CLIs waren im `PATH`. Die Gäste verwendeten dabei die Orchestrator-Datei aus `290d4f05`, nicht den lokal gepushten fail-closed Fix `58ab6522`/`ad2448dd`. Diese datierten Proben wurden nicht als heutige vollständige Frameworkabnahme hochgestuft und nicht erneut gestartet.

## Konkreter Wiederaufnahmepunkt

1. Berechtigter GCP-Operator stellt die normale interaktive gcloud-Anmeldung wieder her; danach erst kurze lesende Gastproben gegen die oben genannten beiden Instanzen. Keine Änderung an Gateway/ACL/Credentials durch diesen Auftrag.
2. Exklusive Partnerwriter #354–#356 (oder offiziell dokumentierte Übergabe) prüfen Capacity, restorable Snapshot, Dateisystem/DB-Writer und exakte Release-/Prozesshashes, **bevor** neue Builds/Starts erfolgen. GCP Secondary bei zuletzt 0 freiem Root nicht belasten.
3. Auf Azure L0–L9-Journal, Eingabe- und Kapazitätszustand durch den Writer reparieren; ein aktiver Rust/Python-Dienst ist kein L0–L9-Erfolg. Für Jetson aktuelle Delivery-SHA und konsumierte Generation im Rust/UCB-Reader belegen.
4. Nach disjunkter lokaler Übernahme der fremden Movy-Änderungen: die bereits rote CLI-Regression `tests/test_movy_live_cli_contract.py` (2 failed, 6 passed im datierten Bericht) an realen `--modules`-Inputs reparieren und testen, **keinen** `-l`→`-m`-Dummytausch; anschließend Linux Build/Backup/Canary durch zuständigen VM-Writer.

**E2=0, E3=0 und `full_loop_accepted=false` bleiben unverändert.**
