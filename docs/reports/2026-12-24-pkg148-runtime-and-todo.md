# PKG-148 Runtime SSOT und TODO

- **Stand:** 2026-12-24; Live-Momentaufnahme **02:04 UTC**
- **Task:** `PKG148-SSOT-RUNTIME-DOCS`
- **Source-Revision:** `e6bbd30f9e5dc1a6c344b0ed56b6b39f47fb0d9e`
- **Worktree-Basis:** `92a676315d2381f561f59a7a18a404b909fe327e` auf `feat/openclaw-sync`; dies ist nicht der spätere finale PKG-148-Commit.
- **Status:** `SOURCE_INTEGRATION_COMPLETE_RUNTIME_ACCEPTANCE_OPEN`
- **Abnahmegrenze:** akzeptiert **E2=0**, **E3=0**, `full_loop_accepted=false`; unabhängige E2-/E3-Signoffs und die volle Writer→Reader→Effect-Kette bleiben offen.

Diese Karte ergänzt die bisherigen Berichte additiv. Sie kürzt keine Masterpläne, importiert keine Cloud-Bestände und macht aus Prozessnamen, Listenern oder alten Funden keine aktuelle Runtime-/Finding-Abnahme. Der Coordinator setzt die endgültige Source-Revision nach Review und Commit.

## 1. PKG-148-Quellartefakte und Tests

| Artefakt | Inhalt |
|---|---|
| [Architektur-Gap-Matrix JSON](2026-12-24-pkg148-architecture-gap-matrix.json) / [Markdown](2026-12-24-pkg148-architecture-gap-matrix.md) | **144 Fähigkeiten** mit Ist-/Soll- und Evidenzgrenzen |
| [Framework-Funktionslandkarte JSON](2026-12-24-pkg148-framework-function-map.json) / [Markdown](2026-12-24-pkg148-framework-function-map.md) | **25 Rust-Module**, **14 Python-Module**, **105 Aufrufkanten**, **21 Datenflüsse** |

Finaler PKG-148-Implementierungsstand: **285 Python-Tests passed, 4 skipped**, **59/59 Rust-Tests passed**, Ladybug **30/30** plus Schema-Isolation **6/6**, `cargo check` Exit 0 und Protection-Guard Exit 0 einschließlich 28 gebundener lokaler Crates und `pub mod monitor;`. Die unabhängige Endreview ist **PASS** (V7 einschließlich WAL-/TTL-Nachzüge). Diese Quelltests sind keine Dual-Azure-, Writer→Reader→Effect-, E2- oder E3-Abnahme.

## 2. Live-Readback 02:04 UTC

| Messpunkt | Primary `172.191.172.47` | Heavy Verifier `20.83.33.78` |
|---|---:|---:|
| Azure-Ressource / Gast | `vm2` / `shadow-azure-primary` | `shadow-vm2-replacement` |
| Beobachteter Gast-HEAD | `22f4fa7d` | `46516c41` |
| Movy-Prozesse | 11 × `sui fuzz` | 1 × `sui fuzz-one` |
| `<defunct>` | 1 | 0 |
| Load / logische CPUs | 7.83 / 8 | 1.73 / 8 |
| RAM used / available | 13.5 / 50.8 GB | 4.8 / 59.5 GB |
| Pyth-Worker aktiv / erwartet | 8 / 11 | 0 / 1 |
| Neo4j Nodes / Relationships | 763 / 426 | 3060 / 635 |
| Hydration | 6 | 0 |

Auf beiden Hosts wurden gRPC-Endpunkte `:9002` und `:9006` beobachtet. Gleichzeitig bleiben `cpg_ast_facts=0`, `kuzu_dg_edges=0`, Knowdit `SKIPPED_NO_NEO4J_PASSWORD` und die vollständige Writer→Reader→Effect-Kette offen. Die unterschiedlichen Gast-HEADs sind Momentaufnahmen und nicht mit dem noch ausstehenden finalen PKG-148-Commit gleichzusetzen. Insbesondere beweisen weder 11 Fuzz-Prozesse noch ein `fuzz-one`-Prozess Stabilität, vollständige Subcommand-Abdeckung oder eine nächste UCB-Entscheidung.

Die frühere Primary `20.91.202.61`, GCP-Knoten und übrige archivierte Adressen bleiben historisch und sind keine aktiven Deployziele.

## 3. Historische Inventare – nur read-only Vergleich

Die vom Nutzer gelieferten historischen Inventare enthalten im aktuellen Dataset `shadow_asi_arch` **72 Tabellen**, im vollständigeren historischen Dataset `shadow_asi_arch_from_513712_20261114` dagegen **103 Tabellen**. Daraus folgt kein Cloud-Import und keine aktuelle Fundabnahme.

- Im aktuellen Dataset fehlen insbesondere `function_defect_eval_space` und `verified_bounties`.
- Nur historisch oder unverdrahtet sind `autonomous_threat_hypotheses_live`, `shadow_docs_chunks_embedded`, `shadow_docs_edges`, `shadow_docs_entities`, `shadow_docs_entity_edges` und `verified_defensive_findings_stage`.
- Die exakten Artefaktnamen `20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md`, `02_ANTI_FP_AND_VERIFICATION_RULES.md` und `33_EXHAUSTIVE_286_AUTONOMOUS_FINDINGS_CATALOG.md` fehlen lokal. Für ALL_16 existiert das JSON-Äquivalent `data/findings/ALL_16_VERIFIED_FINDINGS.json`; das ist keine Byte- oder Namensparität für die anderen Kataloge.
- Historische Rohverläufe wurden nicht importiert. Alte Befunde, Row-Counts oder Katalogtitel werden nicht als aktuelle Findings ausgegeben.

Exporte und eine etwaige Migration benötigen ein eigenes, ownerfreigegebenes Read-only-/Migrationspaket mit Provenienz, Parität und Reader-Readback.

## 4. Memory und getrennte Integrationsgates

Für diese Integration bleiben **natives OpenClaw-Memory und natives Workboard** aktiv. Das migrierte Cognee-Plugin und Neo4j auf Ubuntu sind als healthy gemeldet; daraus wird **kein ungeprüfter Backendwechsel** abgeleitet. Die oben genannten Neo4j-Readerzahlen sind keine Cognee-Abnahme. Cognee benötigt einen backend-spezifischen Roundtrip mit Provenienz, Consumer-Wirkung und Rollback. Elastic-Publikation/-Readback und SonarQube-Analyse/Quality-Gate werden ebenfalls getrennt nachgewiesen.

## 5. Vollständige nächste Schritte

1. **Abschluss und Veröffentlichung:** Ladybug-Suite und unabhängige Endreview sind **PASS**. Jetzt finalen Commit erstellen, pushen und sämtliche konfigurierten CI-Läufe mit SHA, Run-ID und terminalem Ergebnis zurücklesen. Keinen Platzhalter durch einen erfundenen SHA ersetzen.
2. **Dual-Azure-Deploy:** erst die akzeptierte Revision mit Preimage/Backup und getestetem Rollback auf beiden Azure-VMs ausrollen; vollständige Rust-/Python-Binaries und Services, Gast-HEAD, Binary-Hashes, Units, Listener und Wirkung prüfen. Primary-Defunct-/Pyth-Lücke und VM2-Pyth-Lücke ohne Credential-/ACL-Umgehung behandeln.
3. **Graph-Vorher/Nachher-Reader:** Ladybug, Neo4j, CPG/L2 und übrige verdrahtete Graph-/Domain-Reader mit generationsgebundenen Vorher-/Nachher-Werten und Receipts abnehmen; `cpg_ast_facts=0`, `kuzu_dg_edges=0` und Hydration-Asymmetrie erklären und die Kette bis zur nächsten Entscheidung belegen.
4. **VM2 Non-Fuzz vollständig:** bei null `sui fuzz` alle neun zulässigen Non-Fuzz-Subcommands einzeln ausführen und mit Ausgabe plus Reader-/Next-Decision-Wirkung abnehmen: `sui trace-tx`, `sui fuzz-one`, `sui test`, `sui build-deploy`, `sui replay-seed`, `sui static-analysis`, `analysis type-graph`, `analysis call-graph`, `analysis export-repo-info`. `build-deploy` bleibt lokal/offline; keine Mainnet-Transaktion.
5. **Protokoll-Replay:** reale Dependency-/Edition-Closures hydratisieren und reproduzierbare Digest-/Checkpoint-Replays auf `:9002` mit gekoppeltem Patched-Negative-Control auf `:9006` durchführen. Der frühere `MISSING_DEPENDENCY` gilt bis zu neuem Gegenbeweis als offen.
6. **Unabhängige Evidenzsignoffs:** E2 und E3 getrennt prüfen. E2 verlangt den vertraglichen Zwei-Witness-Nachweis, Patched-Control und Bayes ≥ 0.9346; E3 den vertraglichen Mainnet-PARALLAX-Replay > 100 USD und Zero-Loss-Control. Bis dahin bleiben akzeptiert E2=0, E3=0 und `full_loop_accepted=false`.
7. **Historische Daten:** read-only Exporte und allenfalls eine Migration separat genehmigen, mit Tabellen-/Artefaktparität, Provenienz und Readback durchführen; kein Cloud-Import in diesem Paket.
8. **Cognee:** migriertes Plugin/Neo4j getrennt von nativem OpenClaw-Memory reviewen und per Roundtrip/Consumer/Rollback abnehmen; kein ungeprüfter Backendwechsel.
9. **Elastic:** Publikation und unabhängigen Consumer-Readback revisions- und hashgebunden nachweisen; keinen automatischen Korpusimport.
10. **SonarQube:** Analyse auf dem finalen Commit und terminales Quality-Gate separat dokumentieren; kein Ersatz für Runtime-, E2- oder E3-Abnahme.

## 6. Verifikation dieses SSOT-Diffs

- **JSON/Zeiger/Fakten:** 8/8 JSON-Dateien parsen; benutzerdefinierte Assertions für PKG-148-Zeiger, Pending-Revision, Evidenzgrenzen, Livewerte, Artefaktzahlen und TODOs bestanden. Der Coordination-Einstieg inklusive Markdown-Anker und der Progress-JSON-Pointer lösen auf.
- **Artefakttests:** `test_architecture_gap_matrix.py`, `test_framework_function_map.py`, `test_move_tree_sitter_probe.py` = **35 passed, 3 skipped**.
- **Navigation:** `test_navigation_and_index_ci.py` = **7 passed**.
- **Canonical Parity:** `test_canonical_docs_and_contracts_parity.py` = **11 passed, 2 failed**. Unverändert offen sind die Alt-Assertion auf die frühere Azure-Subscription/IP und die fehlende `sync_delta_log`-Quarantänefixture. Der frühere Entry-Ankerfehler ist behoben; kein Test wurde verändert.
- **Schutz/Hygiene:** `gitops_guard.py check-protection` mit `errors=[]`, 28 Crates und `ok=true`; `git diff --check` für die sechs verfolgten freigegebenen Dateien bestanden, neue Dateien separat auf Whitespace geprüft.
- **Testumgebung:** Die Worktree-`.venv` wurde verwendet, weil die kanonische `Shadow1/.venv` `No module named pytest` meldete. Es wurden keine Pakete installiert und keine Alt-Tests angepasst.

## 7. Schutz- und Evidenzgrenze

Dieser Dokumentationsauftrag führt keinen Commit/Push, keine VM-/DB-/Graph-/Gateway-/Credential-/ACL-Mutation, keinen Cloud-Import und keine Kürzung historischer Pläne aus. Fremde Dirty-Diffs bleiben unangetastet. Kùzu-/Ladybug-/Neo4j-/SQLite-Bestände werden nicht resettet oder gelöscht. Prozessnamen, Health-Labels, CI-Grün, SAT, statische Finding-Zahlen und Neo4j-Zähler allein ändern die Abnahme nicht.
