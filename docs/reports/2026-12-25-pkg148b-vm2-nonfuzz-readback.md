# PKG-148B — VM2 Non-Fuzz Readback (2026-12-25)

## Belegter Stand

- Source-Commit: `55190916a4750eb06228dea77cbfff3237bdcd6a` (`feat/openclaw-sync`), auf GitHub und GitLab gepusht.
- VM2: `shadowvm2` / `20.121.136.17`, Checkout `/srv/shadow/staging/pkg148_deploy_d2461e05/Shadow1` auf exakt diesem Commit.
- Sync-Manifest: 13/13 Dateien, `verify-sync` Exit 0; Protection-Guard: 28 lokale Crates, Exit 0.
- Hydration-Receipt: 17/17 kanonische Protokolle aus lokalem PARALLAX `127.0.0.1:9002`, 230 initiale `.mv`-Dateien, Exit 0. Kein GraphQL- oder Mainnet-Schreibzugriff.
- Bewiesene Scallop-Quell-Closure mit lokalem Sui-Framework und `--unpublished-dependencies`; vorherige decompilierte Variante unverändert unter `/srv/shadow/staging/backups/pkg148b_scallop_source_pre_20261225T180107Z` gesichert.
- Alle sechs Shadow-Units aktiv; Orchestrator `NRestarts=0` beim letzten Readback.

## Reale Kommando-Exits

| Kommando | Manueller Exit | Produktions-Readback |
|---|---:|---|
| `sui_fuzz_one` (gefiltert `0x1::u64::sqrt`) | 0; 2/2 erfolgreiche Fälle | zuvor Exit 0 |
| `sui_test` | 0 (2,82 s) | Exit 0, 18:03:09 UTC |
| `sui_build_deploy` | 0 (2,87 s) | Exit 0, 18:03:09 UTC |
| `analysis_export_repo_info` | 0 (4,72 s) | Exit 0, aber Reader-Validierung fehlgeschlagen |
| `analysis_call_graph` | 0 (0,02 s) | DOT 80.094 Bytes |
| `analysis_type_graph` | 0 (0,02 s) | DOT 68.710 Bytes |

Der Export schrieb 73 Module, 587 Funktionen, 1.243 Call-Kanten, 117 Structs und 508 Function-Metadata-Zeilen. Der Testreport ist 86.681 Bytes groß.

## Lokale Prüfung

- Auth: **38 passed**.
- Supervisor/Builder inkl. gefiltertem Fuzz-One und Quellziel-Override: **8 passed**.
- Track05-Multi-Graph/Ladybug-Guards: **14 passed**.
- Static-Decompile/Skry: **14 passed**.
- CodeRabbit auf dem Commit: abgeschlossen, **13 Befunde**; kein Clean-Review behauptet.

## Offene Blocker / keine Hochstufung

1. **Writer→Reader→Effect noch nicht abgenommen:** Der Supervisor meldet bei jedem Export `EXPORT_VALIDATION_FAILED`: `function_call` fehlen die indexierten Spalten `lhs_id` und `rhs_id`. Der Exit-0-Export allein ist daher kein E2-/E3-Beleg; die Export-Reader-Schemaabbildung muss noch korrigiert und mit Reader-Receipt erneut geprüft werden.
2. `sui_trace_tx` bleibt ohne echten Transaktions-Digest absichtlich ungeplant; kein Dummy-Digest wurde verwendet.
3. Primary `172.191.172.47` zeigt weiterhin reale `SIGABRT (-6)`-Abbrüche; Dauerstabilität ist nicht bewiesen.
4. Ladybug-`>100k`-Produktionsparität, Jetson-Generationsabgleich und die vollständige bidirektionale Graphwirkung bleiben offen.
5. Die übrigen T1/T2/T5-Dirty-Cluster und ihre Rust-/Integrationstests sind nicht Teil dieses Commits; die 13 CodeRabbit-Befunde bleiben als offene Review-Arbeit sichtbar.
6. **E2=0, E3=0, full_loop_accepted=false.** Keine Mainnet-Transaktion, kein DB-/Graph-Reset und keine Löschung historischer Archive.

Nächster sicherer Schritt: die Export-Schemaabbildung `function_call(lhs_id,rhs_id)` mit einem echten Reader-Receipt schließen; danach erst die unabhängige technische Abnahme wiederholen.
