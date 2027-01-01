# PKG174 Deployment-Abschluss — 2027-01-01

## Status und Evidenzgrenze

- **Task:** `PKG174-DEPLOYMENT-SSOT`
- **Integrations-/Deployment-Status:** **DONE**
- **Acceptance:** `E2=0`, `E3=0`, `full_loop_accepted=false`; **keine Bounty**.
- **Nächster Task ohne neue Paketnummer:** `E2-EVIDENCE-CHAIN` — reale gebundene Petri-/Non-Vacuity-/Witness-/Patched-Control-E2-Kette produktiv nachweisen.

Die Deployment-, VM-, Datenbank-, Test- und CI-Fakten wurden vom Coordinator im Auftrag vom 2027-01-01 19:30 GMT+1 geliefert. Dieser dokumentarische Lauf hat lokal ausschließlich die Git-Identität von `bb2529e63ddc3803cb059abff453e6b4c98b587d` sowie den ADO-Mergecommit und dessen Eltern verifiziert. Es erfolgten **keine** SSH-, Cloud-, Remote-Git-, DB-, Service- oder CI-Zugriffe und keine Deploy-, Commit- oder Push-Aktion.

## Integration und Apply

| Ziel | Abschluss |
|---|---|
| Integrationscommit | `bb2529e63ddc3803cb059abff453e6b4c98b587d` |
| Veröffentlichung laut Coordinator | `origin`, `gitlab`, `azure` |
| VM1 Produktiv-Repo | exakt `bb2529e63ddc3803cb059abff453e6b4c98b587d` |
| VM2 Produktiv-Repo | exakt `bb2529e63ddc3803cb059abff453e6b4c98b587d` |
| VM1 Apply | **RC 0** |
| VM1 Backup | `/srv/shadow/prod/backups/pre-deploy-20270101T181542Z` — **1.1G** |
| VM2 Apply | **RC 0** |
| VM2 Backup | `/srv/shadow/prod/backups/pre-deploy-20270101T181947Z` — **1.3G** |

Der lokale HEAD ist der genannte Integrationscommit mit Subject `fix(pkg174): close control and graph validation gaps`. Die Remote-Veröffentlichung und beiden Produktiv-Readbacks sind Coordinator-Evidenz und wurden hier nicht erneut remote abgefragt.

## Produktiver Laufzeit-Readback

### VM1

- Orchestrator nach **PASS COMPLETE** am **2027-01-01T18:27:56Z** neu gestartet.
- Aktiver Orchestrator-PID: **3057979**.
- Controller: **active**.
- Fork: **active**.

### VM2

| Dienst/Port | Status |
|---|---|
| Racer | **active**, PID **651061** |
| Leontief | **active**, PID **651064** |
| Static | **active**, PID **651065** |
| PARALLAX `:9002` | **active** |
| PARALLAX `:9005` | **active** |
| PARALLAX `:9006` | **active** |

## Direkter Ladybug-Readback

Status: **`read_only_verified`**, direkter Read-only-Zugriff laut Coordinator.

| Objekt/Kante | Anzahl |
|---|---:|
| `AstNode` | 22.737 |
| `CfgBlock` | 24.331 |
| `TaintFlow` | 3.167 |
| `CFG_NEXT` | 21.801 |
| `DATA_DEP` | 28.871 |
| `TAINT_REACHES` | 3.167 |
| `AST_OF_FUNCTION` | 22.737 |
| `CFG_OF_FUNCTION` | 24.331 |

Diese Zählungen sind ein direkter Datenbestands-Readback, aber kein E2-/E3- oder Full-Loop-Nachweis.

## VM2 Racer, Static und Control

- **Racer:** echter neuer Lauf mit `run_id=smt-race-1798827921230903945-651061`.
- `non_vacuous_state=UNCHECKED`: Non-Vacuity ist ausdrücklich **nicht bestätigt** und wird nicht als bestanden behauptet.
- **Static:** nach dem Neustart `tree_sitter=OK` bei `kd_wallet_staking`.
- **Weiter offen:** MoveScanner-CFG-Panic und Revela-Enum-Limits.
- **Control-One-Shot:** nicht aktiviert.
- **Produktiv-Control-Statusdatei:** nicht vorhanden.
- **Writer:** kein erzwungener Writer.
- **Petri:** weiterhin `MISSING_INPUT`.

## Tests und Secretscan des Deployments

- Finales fokussiertes natives Hauptset: **154 passed / 17 skipped / RC 0**.
- Der unveränderte Prozessgruppen-Bestandstest bestand einzeln: **1/1**.
- Die komplette PKG157-Datei hatte einen **flaky Fehler** und wird ausdrücklich **nicht als komplett grün** behauptet.
- Secretscan: **sauber**.

Diese Deployment-Testangaben sind vom Coordinator geliefert und getrennt von der unten dokumentierten lokalen Validierung dieses SSOT-Laufs.

## Commit-gebundene CI-/Qualitätsreadbacks

| System | Ergebnis |
|---|---|
| GitLab | Pipeline **3271830911**, IID **103**, **success**, exakt `bb2529e63ddc3803cb059abff453e6b4c98b587d` |
| Azure DevOps | Build **101**, **succeeded**, auf Merge `e24253a972121486c530a9598ce0636f8507db8a` |
| ADO-Mergeeltern | `a749eb148a20746baa4735f9e6112b9c2d73b4f2` + `bb2529e63ddc3803cb059abff453e6b4c98b587d` |
| SonarCloud | PR **7**, Quality Gate **OK** |
| GitHub | Self-hosted-Jobs weiterhin ohne Logs/Infrastruktur **failed**; **keine GitHub-CI-Freigabe** |

Der ADO-Mergecommit und beide Eltern wurden lokal über Git verifiziert. Die jeweiligen CI-Resultate stammen aus der Coordinator-Übergabe. Grüne GitLab-/ADO-/Sonar-Ergebnisse ersetzen weder die fehlende GitHub-CI-Freigabe noch fachliche E2-/E3-Nachweise.

## Deferred Trivial-/Minor-Punkte

Ohne neue Review-Schleife dokumentiert:

1. Pydantic-Vertrag.
2. Relativer Grammatikpfad.
3. Petri-Manifest-Doppelread-Hashvergleich.
4. IPC-`/tmp`-Härtung.

Diese Punkte ändern nichts an den offenen produktiven Evidence-Ketten.

## Nächste TODOs in verbindlicher Reihenfolge

1. **`E2-EVIDENCE-CHAIN`:** reale gebundene Petri-/Non-Vacuity-/Witness-/Patched-Control-E2-Kette produktiv nachweisen. `petri=MISSING_INPUT` und Racer `UNCHECKED` sind keine Bestätigung.
2. **W11 / kognitive Brücken / Neo4j-L3:** W11 und kognitive Brücken produktiv nachweisen; Neo4j-L3 nur mit separatem Apply-GO.
3. **MoveScanner / Revela:** MoveScanner native V7 sowie vier Revela-Enums schließen; CFG-Panic und Enum-Limits mit terminalem Test und Live-Readback belegen.
4. **Logische Klone:** erst danach vollstartbare logische Klone in `ersin-basar@web.de` erstellen. Deployment oder CI allein sind keine Klon-Freigabe.

## Queue, Wiring-Index und additiver Reanchor

- `docs/openclaw_queue.json`: neuer Block `pkg174_deployment_ssot_2027_01_01` mit `status=DONE`; aktuelle Berichts-/Revisionszeiger und `next_task.id=E2-EVIDENCE-CHAIN`. Der bisherige Live-Resume-Block bleibt unverändert erhalten.
- `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`: nur additiver Block `pkg174_deployment_ssot_2027_01_01`. Kein AST-Rebuild; `sourceFingerprint`, Symbolkatalog, historische Manifeste und `dirty_now` bleiben unverändert.
- `docs/reports/2026-12-27-pkg159-full-plan-cap32-40-extraction.json`: ausschließlich neue Runde `post_pkg174_deployment_ssot_reanchor_2027_01_01` für Queue und Wiring-Index. Keine historischen Pins ersetzt oder gelöscht.
- `tests/test_pkg159_full_plan_cap32_40_extraction.py`: neue aktuelle Reanchor-Prüfung; alter Live-Resume-Pin wird als historischer Pin geprüft. Die Hash-/Byte-Hilfe verwendet konsistent die bereits in allen zwölf Basis-Manifestpins belegte kanonische LF-Form.

Neue kanonische LF-Pins:

| Datei | SHA-256 | Bytes | Zeilen |
|---|---|---:|---:|
| `docs/openclaw_queue.json` | `F188A6485DEAD109BD2BB68DF4898741CA5547E7D76AFA4CFF6EDF35CBF63F7F` | 107478 | 1617 |
| `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` | `E17698F1DE63CC04E0EF82050E44B42FA37D2E9B0018427149F52A968D3EAF88` | 1948481 | 405 |

## Lokale Validierung dieses SSOT-Laufs

- `json.loads` für Abschluss-JSON, Queue, Wiring-Index und PKG159-Extraktions-JSON: **Exit 0**.
- Queue-Semantik: `DONE`, nächster Task `E2-EVIDENCE-CHAIN`, Revision `bb2529e6`, `E2=0/E3=0/full_loop_accepted=false`: **bestanden**.
- Historienvergleich gegen `HEAD`: nur neuer Deployment-Block im Index; Queue nur neuer Block plus ausdrücklich aktualisierte aktuelle Zeiger: **bestanden**.
- Fokussierter nativer Testlauf mit `PYTHONDONTWRITEBYTECODE=1` und `-p no:cacheprovider`:
  - `test_post_pkg174_live_resume_reanchor_preserves_historical_pins`
  - `test_post_pkg174_deployment_ssot_reanchor_is_additive_and_current`
  - `test_manifest_sha256_anchors`
  - Ergebnis: **3 passed, RC 0**.
- `git diff --check` für die bearbeiteten tracked Dateien: **RC 0**.

Kein Commit, kein Push, kein Deploy, kein Remote-Zugriff, keine VM-/DB-/Service-Mutation und keine Mainnet-Transaktion.
