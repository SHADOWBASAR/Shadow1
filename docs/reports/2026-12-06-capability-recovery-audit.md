# Capability-Recovery-Audit (Read-only) — 2026-12-06

Basis: HEAD `b2c8b153` (Doku-Commit auf `326bb815`), Branch `feat/movy-01-06-integration`.
Methode: 7 parallele Read-only-Unteragenten plus Stichproben-Gegenprüfung durch den Coordinator. Keine Code-, Dienst-, DB- oder Statusänderung.
Evidenzklasse dieses Berichts: **Diagnose**. Kein Fund, kein E2/E3.

## Kurzurteil

Die Architektur ist leistungsfähig, und die Fähigkeiten aus der Zeit um den 30.10. sind im Code **größtenteils vorhanden**.
Was fehlt, ist der **Durchfluss**. Filter, unterbrochene AST-Ketten, fehlende Binaries und leere CPG-Tabellen verhindern, dass Kandidaten bis E2 gelangen.
Stand: `E2=0`, `E3=0`, `full_loop_accepted=false`.

## Ergebnisse

| # | Bereich | Befund | Klasse | Beleg |
|---|---|---|---|---|
| R1 | `implementation_plan.md` | Desktop (862 KB) und Gate (867 KB) sind inhaltlich identisch; nur CRLF/LF unterscheidet sich. Der Plan enthält unbelegte Großbehauptungen (z. B. 38 Mrd. Belobog-Instruktionen trotz 15.931 leerer Ordner). | Fakt | `git diff --no-index` |
| R2 | Belobog → Movy | Concolic-Branch-Inversion und SMT-Solve sind im Movy-Kern vorhanden. Der Verdacht auf Fähigkeitsverlust ist **widerlegt**. TreeTracer ist Movy-nativ. | Fakt (gegengeprüft) | `external_frameworks/movy/crates/movy-fuzz/src/mutators/arg.rs:9,166`, `movy-fuzz/src/solver.rs` |
| R3 | Missionsfilter | Echte DeFi-Module werden **stumm verworfen** (`cetusclmm::acl`, `deepbook::constants`, `deepbook::utils::encode_order_id`, `factory`/`config` ohne CORE_OPS). Die Segment-Tokens `overflow`/`variant`/`precision_loss` stammen aus Belobog-Fixtures. Für die Ablehnungsliste gibt es keine Tests, kein Log und keinen Zähler. | Fakt; dass dadurch Defektvarianten verloren gehen, ist eine Hypothese | `rust_controller/src/mission_filter.rs:34-39,62-63,2660,2774`; `search_space_4d.rs:1391-1393,1640-1642` |
| R3b | Inkonsistenz | `scheduler.rs:1252` mappt `belobog`/`concolic`/`treetracer` auf `MovyConcolic`. `result_schema.rs:227,432` und `mission_filter.rs:568` blockieren dieselben Strings. | Fakt | dito |
| R4 | Analyseketten (8 Glieder) | Revela: Glied 1–8 FOUND. Ausnahme: Die Kùzu-CPG-AST-Brücke fehlt. tree-sitter/Move-AST: **Bruch bei Glied 4 und 6**; S-Expressions werden nur als Text angehängt, nicht geparst oder persistiert. MoveScanner: Binary fehlt (Exit 127, `ToolUnavailable`). Skry: Controller-Seite verdrahtet, externe Binary nötig. | Fakt | Bericht r4 |
| R5 | Kombinationsraum | 373.740 / 4.060 / 796 / 4.749 / 5.009 / 12.447 sind in Code, lokalen BQ-Mirrors (Stand 09.11.) und Kùzu (`MissionTripletNode`=796) belegt. BigQuery live ist nicht prüfbar (GCP suspendiert). Auf Azure fehlt `function_defect_eval_space_373740.jsonl.gz` im Release-Corpus. | Fakt (Mirror), live offen | `data/cloud_results_backup/bigquery/` |
| R6 | Swarm-Boards | 823 Board-Einträge (B1 `0c5ec553`: 69, B2 `a30795c5`: 628, B3 `f89f7543`: 126). Dokumentierte Verluste: Belobog-Call-Sites, CPG/CFG auf Exporter `:9101` mit 0 Nodes, Neo4j `192.168.178.41` Auth-Fehler (`missing key 'scheme'`), Jetson ohne `.git` und mit synthetischen Priors, 43 gebrochene Symlinks und 58 GCP-Pfade in `move_targets` auf Azure. | Board-Aussage, nicht live verifiziert | Bericht r6 |
| R7 | OpenClaw | `:18790` live (`/health` ok). `:18789` aus. Nur `shadow-foundry/model-router` und `gpt-6.2-astra` konfiguriert. | Fakt | Bericht r7 |

## Korrekturen an zirkulierenden Statusbehauptungen (Stand 06.11.)

- „GCP Master-VM 34.107.93.237 ONLINE / Neo4j ACTIVE / 0 % Mocks“ ist **historisch**. Aktuell ist GCP `CONSUMER_SUSPENDED`, Neo4j hat einen Auth-Fehler, MoveScanner ist nicht verfügbar.
- „8 reale Upstream-Schwachstellen verankert“ ist **kein** E2/E3-Nachweis. Aktuell gilt `E2=0`, `E3=0`.
- Die BigQuery-Zeilenzahlen sind als Mirror-Daten belegt, nicht als Live-Tabellen.

## Vorschlag PKG-74 „Durchfluss statt Neubau“ (nicht umgesetzt; Claim und Freigabe nötig)

1. **Filter**: `REJECTED_EXACT_MODULES` nur auf Systemadressen `0x1..0x8` anwenden. Belobog-Fixture-Tokens (`overflow`, `variant`, `precision_loss`, `transfer_vector`, `mole_oracle`) aus der Paketsperre nehmen. Stummes `continue` durch `tracing::debug!` plus Zähler `rejected_missions_total{reason}` ersetzen. Regressionstests für `acl`/`utils`/`factory` in DeFi-Paketen hinzufügen. Dafür `tests/v14_zero_mock_and_ucb_regressions.rs` bewusst anpassen.
2. **Konsistenz**: Belobog-Aliase im Scheduler auf `MovyConcolic` vereinheitlichen. Rule 9 bleibt bestehen (Belobog ist nie Zeuge).
3. **AST**: tree-sitter-S-Expressions parsen und als `CpgNode`/`CpgVectorNode` in `kuzu_cpg.db` schreiben (deckt sich mit der offenen Aktion aus `current_execution`). Danach einen Leser in der Missionsauswahl anbinden.
4. **Zeugen-Familien**: MoveScanner-Binary beschaffen (gepinnt, Lizenz geprüft) oder als `unavailable` maskiert lassen. Skry-Binary pinnen. Den `Knowdit_Semantics`-Alias in `normalize_witness_tool_and_family` ergänzen. Ziel: ≥2 unabhängige Familien pro Kandidat.
5. **Daten**: `function_defect_eval_space_373740.jsonl.gz` in den Azure-Release-Corpus aufnehmen. `move_targets`-Symlinks und GCP-Pfade reparieren.
6. **Neo4j / Jetson**: Auth-Konfiguration durch den Owner (keine Credential-Änderung durch Agenten). Jetson auf einen Git-Checkout umstellen.

Abnahme: ein Kandidat mit 2 Familien plus Patched-Negative-Control auf lokalem Fork (`:9002`/`:9005`) ergibt E2 ≥ 1. Erst danach dürfen Statusdateien aktualisiert werden.

## Nachtrag: Live-Diagnose Azure 06:15–06:40 UTC (read-only)

Details und Tageszählung: [STAGE-17 §7](../plans/stages/STAGE-17.md#7-live-diagnose-warum-0-funde-azure-2026-12-06-0615-0640-utc-read-only).

- Alle 6 Dienste und alle 9 Arme laufen. `move-scanner`, `skry`, `knowdit` und `sui-prover` sind auf der VM vorhanden; R4 „MoveScanner fehlt“ gilt für Azure **nicht**.
- Am 01./02.12. gab es 37 bzw. 93 `E2_technical=true`, am 05.12. 40. Alle sind `TECHNICAL_WITNESS_SUB_THRESHOLD` mit `$0.00` und `patched_control=NOT_RUN`. Auch der als „voll funktionsfähig“ erinnerte Zustand hatte **0** angenommene Funde.
- **Hauptursache:** `:9005` ist eine lokale Genesis (Chain-ID `2d126e0d`), kein Mainnet-State. Der DeepBook-Pool `0xe05d…4407` fehlt dort. `checkpoint_full` fehlt, Gate-A meldet an allen 7 Tagen `validated=0`, und `:9002` ist nur eine TCP-Brücke auf `:9005`. Patched- und Unpatched-Lauf treffen dieselbe Kette.
