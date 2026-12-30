# PKG-157 N9: CI-/Sonar-Follow-up (2026-12-27)

## Ergebnis

**Status: partial.** Der Run-level-Fehler durch die Sonar-Runner-Auswertung ist lokal adressiert. Ein grüner CI- oder Sonar-Lauf wird nicht behauptet: Es wurde kein Remote-Job gestartet, die passenden Self-hosted-Runner waren offline, Sonar-Konfiguration fehlt auf Repository-Ebene, der bestehende Sonar-Vertragstest erwartet noch den fehlerhaften Ausdruck und der PKG-66-Alt-Test ist rot.

Verifikationsstand: **197aa340** (fix(pkg157): accept type origin upgrade families). Während der Arbeit kam dieser fremde Commit hinzu; fremde Dirty-Dateien wurden nicht bearbeitet.

## GitHub-Befund

- Run [51973403394](https://github.com/SHADOWBASAR/Shadow1/actions/runs/51973403394), SHA e69660089ccaf55e00fe907389c258c262184b69: conclusion=failure, aber genau vier erfolgreiche Jobs (python, rust-workspace, rust-controller, rust-movy-adapters). Kein sonar-Job und kein Sonar-Check-Run.
- Run [52027011903](https://github.com/SHADOWBASAR/Shadow1/actions/runs/52027011903), SHA 8d0da0efc21fd2c4f53a1b64c306b4549c2f14de: reproduziert denselben Befund mit vier grünen Jobs und ohne Sonar-Job.
- Die Repository-Variable SONAR_RUNNER_LABELS ist roh [self-hosted,linux,azure-shadow]. Das ist kein JSON; json.loads(...) endet mit Exit 1 und JSONDecodeError an Spalte 2. Der bisherige Job-Ausdruck fromJSON(vars.SONAR_RUNNER_LABELS || '"ubuntu-latest"') wird vor jedem Step benötigt und kann dadurch die Job-/Check-Run-Erzeugung verhindern.
- Die gemeldeten Node.js-20-Annotations sind Warnungen und erklären den Gesamt-Failure nicht.

## Änderungen

1. .github/workflows/ci.yml: sonar.runs-on verwendet jetzt direkt [self-hosted, linux, azure-shadow]. Dadurch ist die Runner-Auswahl unabhängig von der nicht-JSON Repository-Variablen bereits bei der Job-Erzeugung gültig. Die bestehende Preflight-, Coverage-, Token- und Quality-Gate-Logik bleibt unverändert; kein continue-on-error und kein Bypass.
2. requirements-dev.txt: zusätzlicher exakter Pin ladybug==0.24.0, passend zu uv.lock. Die bisherige Bereichszeile bleibt für den vorhandenen pyproject-/Vertragskontext erhalten. Der Pip-Dry-Run mit beiden Anforderungen löste ladybug-0.24.0 auf, Exit 0.
3. Kein Test wurde verändert oder durch neue Exclusions grün gemacht. Der bekannte rote PKG-66-Alt-Test wurde nicht selektiv oder mit allow_failure in CI aufgenommen.

## Verifikation und Exit-Codes

| Prüfung | Ergebnis | Exit |
|---|---|---:|
| python -m pytest -q tests/test_pkg157_upgrade_family_attestation.py tests/test_pkg155_ptb_controls.py auf 197aa340 | **42 passed in 2.97s** | 0 |
| Dasselbe Pflichtset auf Ausgangsstand 8d0da0ef | 40 passed | 0 |
| Zwischenlauf während des fremden PKG-157-Commits | 1 failed, 41 passed; durch aktuellen Stand mit 42 passed überholt | 1 |
| python -m pytest -q tests/test_sonar_ci_contract.py tests/test_pkg155_ci_dependencies.py | **1 failed, 16 passed**; test_sonar_uses_configured_server_and_waits_for_the_gate, Zeile 81, erwartet weiterhin den alten fromJSON-Ausdruck | 1 |
| python -m pytest -q tests/test_pkg66_knowdit_skry_movy17_gcp_loop.py | **1 failed, 9 passed in 46.97s**; test_scan_all_move_targets_nested_depth3_and_live_skry_cap, Zeile 185: res["ok"] is True scheitert mit False | 1 |
| YAML ci.yml plus JSON state/deploy-matrix.json, state/dev-matrix.json, state/prod-health-digest.json | YAML mit fünf Jobs und statischem Sonar-Label-Array gültig; alle drei JSONs gültig | 0 |
| JSON-Kontrolle der Label-Form | alte Rohform Exit 1; korrekt quotierte Form ["self-hosted", "linux", "azure-shadow"] gültig | 0 für gültige Form |
| git diff --check -- .github/workflows/ci.yml requirements-dev.txt | keine Whitespace-Fehler; nur Git-Hinweis LF/CRLF für requirements-dev.txt | 0 |
| sonar analyze secrets .github/workflows/ci.yml requirements-dev.txt docs/reports/2026-12-27-pkg157-ci-followup.md | keine Secrets in allen drei geänderten Dateien | 0 |
| Installierte Distributionsversionen | ladybug=0.24.0, kuzu=0.11.3 | 0 |
| Nativer Import import ladybug, kuzu lokal unter Windows/Python 3.13 | **nicht bestanden**: Ladybug C-API-DLL/_lbug nicht ladbar; kein Funktionsclaim für die lokale native Ladybug-Ausführung | 1 |

## Weiterhin externe Sonar-Blocker

- gh api repos/SHADOWBASAR/Shadow1/actions/runners: shadow-azure-primary und shadow-azure-heavy-runner mit passenden Labels waren beide **offline**. Es wurde kein Runner- oder VM-Dienst verändert.
- SONAR_HOST_URL wurde als Repository-Variable nicht gefunden (gh variable get, Exit 1). gh secret list listete kein Repository-Secret; insbesondere ist kein SONAR_TOKEN-Nachweis vorhanden. Es wurden keine Credentials oder Remote-Variablen geändert.
- Nach einem künftigen Push kann der Patch daher nur die Job-Erzeugung reparieren. Ein ausgeführter Scan und ein Quality-Gate-Ergebnis benötigen zusätzlich einen online Runner sowie die vom Owner bereitgestellte Sonar-Host-/Token-Konfiguration.

## GitLab: nur dokumentiert

Pipeline [3250890946](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3250890946), SHA 8d0da0efc21fd2c4f53a1b64c306b4549c2f14de, ist failed. Alle sechs Jobs (19331217219 bis 19331217224) haben direkt aus der GitLab-API failure_reason="ci_quota_exceeded"; zwei stichprobenartig gelesene Logs hatten jeweils total_bytes=0. Kein Retry, keine Quota-Umgehung und keine Pipeline-Mutation.

## Verbleibende Blocker

1. Der unveränderte tests/test_sonar_ci_contract.py-Vertrag erwartet den alten Runner-Ausdruck und ist mit der Reparatur rot. Eine Vertragsaktualisierung benötigt den zuständigen Test-Writer; dieser Auftrag untersagt Teständerungen ausdrücklich.
2. Beide passenden Self-hosted-Runner sind offline; SONAR_HOST_URL und ein nachweisbarer SONAR_TOKEN fehlen auf Repository-Ebene.
3. PKG-66 bleibt fachlich rot und ist weiterhin nicht im CI-Pytest-Aufruf verdrahtet. Keine Teständerung oder Ausblendung wurde vorgenommen.
4. Lokale native Ladybug-Ausführung ist wegen der fehlenden C-API-DLL ungeprüft; der exakte Pin und die Distributionsversion sind dagegen belegt.
5. Kein neuer Remote-CI-Lauf wurde ausgelöst. CI-/Sonar-Grün, E2/E3 oder full_loop_accepted werden nicht behauptet.
