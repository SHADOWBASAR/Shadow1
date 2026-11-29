# PKG-20: Blindprüfung der Leser auf `846546c`

**Urteil:** Der Vektor hat einen Nicht-Test-Leser. Ein expliziter Rückzug wird vom Rust-Indexleser beachtet. Eine durchgängige Unterscheidung „leer/unvollständig“ oder „Preis vorhanden/nicht vorhanden“ ist dagegen nicht belegt: Es gibt konkrete Gegenbeispiele.

| Frage | Befund und Fundstelle (Zeilen auf `846546c`) |
|---|---|
| 1. Nicht-Fixture-Aufrufer? | **Belegt (Quellcode).** `edge_memory/kuzu_cpg_engine.py:34,76,92` definiert und verwendet die Dimension 64. `scripts/shadow_movy_l0_l9_engine.py:2353,2402,2427–2439` importiert die Funktion, erzeugt Embedding bzw. Abfragevektor und übergibt letzteren an `query_similar_cpg_functions`. Das ist kein Testmodul. Ob der bedingte Zweig in einem Live-Lauf erreicht wurde: **UNKNOWN**. Suche A/W. |
| 2. Unvollständig ≠ leer? | **Belegt am Rust-Leser, nicht durchgängig.** `rust_controller/src/kuzu_cache.rs:247–264,274–280,387–402` unterscheidet ein vollständiges Ergebnis ohne Treffer (`FreshIndex` mit leerer Liste) von `index_complete:false` (`IndexUnavailableFailClosed`). Fehlende oder abgeschnittene Dateien können im regulären Leser zum ausdrücklich unvollständigen Fallback führen (`:409–448`). `rust_controller/src/main.rs:1168–1182` wertet den Status aus, `:1707–1713` übernimmt hingegen nur `.hints` und verliert die Unterscheidung. Suche B/W. |
| 3. Rückzug fail-closed? | **Belegt für expliziten Rückzug im regulären Rust-Leser.** Der Writer setzt `kuzu_index_complete:false` im Status (`scripts/shadow_movy_l0_l9_engine.py:4119–4133`); `rust_controller/src/kuzu_cache.rs:291–308,387–401` prüft den Geschwisterstatus vor dem Indexzugriff, leert beide Caches und gibt keine Hints zurück. Kein Beleg für atomare Sicht über mehrere Dateien. Der separate Python-*Summary*-Leser (`scripts/movy_dual_solver_sync_orchestrator.py:1608–1612,1630–1638`) liefert dagegen auch bei explizitem `false` ein `fresh:true` – **kein** Nachweis für einen vollständigen Index. Suche A/B/W. |
| 4. Fehlender Pyth-Abruf/401 ≠ Preis 0? | **Belegt für Python und expliziten 401-Status; Gegenbeispiel bei ganz fehlender Rust-Telemetrie.** Python liefert kein VAA, `price_valid:false`, keinen numerischen Preis (`scripts/movy_dual_solver_sync_orchestrator.py:334–347,407–414,456–474`). Rust lehnt strukturierten 401 ab (`rust_controller/src/storage_router.rs:4239–4246,4321–4329`). Ohne verwertbare Telemetrie/VAA setzt der Rust-Fallback ab Checkpoint `341905794` jedoch feste Feed-IDs und `hermes_ready_only:false` (`:4357–4366`); damit ist `is_price_usable()` **true**, ohne beobachteten Preis. Das Problem ist falsche Verfügbarkeit, kein numerischer Nullpreis. Suche C/W. |

**Unabhängige Offline-Fixtures:** Aus dem unveränderten Python-Quelltext ausschließlich die beiden Reader und den VAA-Helfer per `ast` geladen (`.venv\Scripts\python.exe -B -`); `os.environ`, Dateizugriff und `urlopen` isoliert. Kein Key → `ONCHAIN_CHECKPOINT_341905794`, HTTP `None`, 0 Aufrufe; simulierte `HTTPError(401)` → `AUTH_REQUIRED_401`, HTTP 401; simulierter Timeout → `ONCHAIN_CHECKPOINT_341905794`, HTTP `None`. Jedes Mal `VAA=None`, `price_valid=False`, kein `price`-Feld. Zwei gleich alte Summary-Fixtures (`nodes=3`, Schema gültig, Index vollständig `true`/`false`) lieferten **beide** `fresh=True, w_hits=0`. Rust-Befunde sind Quellpfadnachweise, keine ausgeführten Rust-Tests. Keine Autorentests, DB, VM oder Netzabrufe.

**Suchbefehle** (PowerShell ab Repo-Wurzel; W liest auch nicht getrackte Dateien):

```powershell
# A
git grep -n -I -E 'compute_move_cpg_feature_vector|CPG_VECTOR_DIM|kuzu_index_complete' 846546c -- '*.py' '*.rs' '*.ps1' '*.js' '*.ts' '*.sh'
# B
git grep -n -E 'lookup_index_only\(|lookup_index_strict_fail_closed\(|lookup_w1_w10_hints\(' 846546c -- rust_controller/src
# C
git grep -n -I -E 'pyth_telemetry|PYTH_UNAVAILABLE|pyth_unavailable|fetch_pyth' 846546c -- scripts adapters rust_controller/src
git grep -n -E 'resolve_real_pyth_vaa_with_telemetry|def .*vaa|401|class Pyth|struct PythFeedTelemetry|is_price_usable|PYTH_FEED_UNAVAILABLE|unavailable' 846546c -- scripts/movy_dual_solver_sync_orchestrator.py rust_controller/src/storage_router.rs
# W
$roots='adapters','agents','edge_memory','scripts','src','tools','rust_controller\src','crates','crates_movy_adapted','packages','scratch','skills'
$files=Get-ChildItem -Path $roots -Recurse -File -Include *.py,*.rs,*.ts,*.js,*.ps1,*.sh | Where-Object {$_.FullName -notmatch '\\(target|node_modules|\.venv)\\'}
$files | Select-String -Pattern 'compute_move_cpg_feature_vector|CPG_VECTOR_DIM|kuzu_index_complete|pyth_telemetry|pyth_unavailable'
```
