# Azure VM `40.90.237.97` Live-End-to-End-Verifikation (`273edd18`)

**Stand:** `2026-11-27T23:51–23:56 UTC` (`2026-11-28T00:51–00:56 CET`)  
**Host / Scope:** `azureuser@40.90.237.97` (strikt Read-Only-Prüfung, 0 Service-Restarts, 0 DB-Resets, 0 Löschungen)  
**Dienste & Binary:**
- `/usr/local/bin/shadow-rust-controller` (`13,941,888` B, `Nov 27 23:51 UTC`; Backup `/usr/local/bin/shadow-rust-controller.bak.20261128` `13,889,032` B)
- `shadow-rust-controller`: `active` (PID `2018854`, Start `2026-11-27 23:51:14 UTC`, `WorkingDirectory=/opt/shadow/current -> /opt/shadow/releases/670edf13`, `--package /srv/shadow/ref/move_targets/deepbookv3`)
- `shadow-prometheus-exporter`: `active` (PID `2018856`, `:9101`)
- `shadow-arcadedb`: `active` (PID `62835`, `:2480`)

---

## 1. Controller-Live-Telemetrie (`journalctl -u shadow-rust-controller`, ab `23:51:14 UTC`)

| Prüfpunkt | Live-Messwert | Bewertung & Befund |
|---|---|---|
| `CallGraphReachability` | `205` Einträge gesamt, **`115` mit `atlas_eff_prior > 0.1000`** | `navi-prime` (`4` Hits, max `0.2000`, z. B. `NAVI_Prime::lending_pool::repay_flash_loan`), `cetus-clmm` (`12` Hits, max `0.1970`, z. B. `Cetus::pool::repay_flash_swap`), `Supra`/`Switchboard`/`x_oracle` (`0.2000`), `aftermath`/`pyth-network`/`scallop` (`0.1967`), `wormhole-bridge` (`0.1963`). **`deepbook-v3`** wird mit `doc_key=deepbook-v3` gematcht (`15` Hits im Beobachtungsfenster), erreicht aber nur `max_prior=0.1000` (`DeepBook_v3::clob_v2::withdraw_fees` `0.1000`, übrige `DeepBook_v3::*` `0.0667`), obwohl `/dataflow` für `deepbook-v3` (`pool::borrow_flashloan_base`) `e1_prior_raw=0.196692` führt. |
| `DomainKnowledge` | Startup: `82` Katalogmuster (`12` Stubs gefiltert), `30` Defect-Classes, `14` Protokolle, `Group1=1188`, `Group2=20`, `Group3=16`, `Missions796=796`, `CleanAdvisories=167`, `5` Stores, `12` Seeds, `8` Couplings, `Graphnosis=174n/99e/16a`. | Unter `/srv/shadow/prod/data/cloud_results_backup/bigquery/` liegen alle `12` JSONs (`domain_group1_move_findings.json`, `domain_group3_calibration_pairs.json`, `property_spec_templates.json`, `triplet_4d_missions.json`, `shadow_asi_arch__*`). Über die ersten `11` Target-Evaluierungen (`DeepBook_v3::*`): **`6/11` mit `g1_hits > 0`** (z. B. `oracle::read_price_upgraded`: `g1_hits=54`, `vault_events::flush_executed_fee_rates`: `g1_hits=38`, `account_data::borrow_mut` & `big_vector::borrow_mut`: je `36`, `critbit::borrow_mut_leaf_by_index`: `24`, `custodian_v2::withdraw_asset`: `12`), **`2/11` mit `g2_templates`** (`["INV-19", "ARITH-04", "ORAC-05", "INV-16"]`, `["CAP-01", "REF-10", "OBJ-08"]`), **`1/11` mit `g3_calib`** (`["CALIB-03", "CALIB-08"]`), **`2/11` mit `m796`** (`COMBO-T3-*`). |
| `NEO4J-L3` / ArcadeDB `:2480` | `1` Startup-Log (`23:51:15 UTC`), danach **0 `:7474`-Spam**; Episoden: `neo4j_updated=false` (`12/12`) | Routing läuft gegen ArcadeDB `:2480` (`ArcadeDB HTTP status 404 Not Found`, Wiederholungen per `suppressing repeats` unterdrückt; Log-Präfix druckt noch `http://127.0.0.1:7474` aus `neo4j_http_url`). **Ursache der `404`:** Unter `/srv/shadow/prod/arcadedb/databases/` existieren `shadow` und `shadow_l3_graph`, während `storage_router.rs:725` auf DB `shadow_graph` defaultet (`SHADOW_ARCADEDB_DB`/`USER`/`PASSWORD` fehlen in `shadow-rust-controller.service`). |
| `Parallel Slice D` (`movy_analysis.sqlite3` & Revela) | `11/11` Läufe `repo_export_or_revela exit=2 duration=3..5ms` | **Offener Infrastruktur-Punkt:** `/usr/local/bin/revela` (`8,357,736` B) ist vorhanden, aber unter `/srv/shadow/ref/move_targets` (`cetus-clmm-interface`, `deepbookv3`, `integer-mate`, `sui-lending-protocol`) liegen **`0` `.mv`-Bytecode-Dateien** und `movy_analysis.sqlite3` existiert weder in `/srv/shadow`, `/opt/shadow`, `/dev/shm` noch `/mnt`. |

---

## 2. Prometheus `:9101/metrics` & `:9101/dataflow` + Ressourcen

### Neue Gauges, SBF & F-28-Erhalt

| Metrik (`:9101/metrics` / `:9101/dataflow`) | Wert | Status |
|---|---|---|
| `shadow_vm_ram_avail_mb` | `62019` (`/dataflow`: `62027`) | OK |
| `shadow_vm_swap_used_mb` | `0` | OK |
| `shadow_vm_load_1m` | `0.34` (`/dataflow`: `0.31`) | OK |
| `shadow_vm_active_framework_procs` | `0` | OK (Idle zwischen Intervallen) |
| `shadow_framework_stagnant_targets` | `0` | OK |
| `shadow_strategy_pivots_total` | `0` | OK |
| `shadow_domain_pack_loaded` | **`0.0`** (`/dataflow`: `domain_pack_loaded: false`) | **Offener Drift:** `/srv/shadow/prod/data/knowledge/domain_live_pack.json` existiert (`197` B, `23:51:14Z`, `"domain_pack_loaded": true`, `"g1_triples_total": 160`). Da `shadow-prometheus-exporter` auf Release `670edf13` läuft und `SHADOW_DATA_ROOT=/srv/shadow/prod/data` gesetzt ist, prüft `shadow_dataflow_analytics.py:178` `SHADOW_DATA_ROOT/data/knowledge/domain_live_pack.json` (doppeltes `data/data/`). |
| `shadow_dataflow_sbf_valid` / `sbf_rows` | `1` / **`17`** (`checkpoint_seq=341905794`, `2542` B) | OK |
| F-28-Erhalt (`sophia` / `cognee`) | `shadow_sophia_memory_status=1`, `shadow_sophia_episodes_total=5713`, `verified_findings=3185`, `multi_defect=489`, `cognee_tracked_patterns=101`, `demoted_fp=25`, `cognee_events` im Log `11420 -> 11431` | Erhalten & aktiv |

### Disk-Check (`df -h / /srv/shadow /mnt`) & Cleanup-Vorschläge (nicht gelöscht)

| Mountpoint | Size | Used | Avail | Use% | Bewertung |
|---|---:|---:|---:|---:|---|
| `/` (`/dev/root`) | `29G` | `26G` | `2.9G` | **`90%`** | **> 85 % Warnung** |
| `/srv/shadow` (`/dev/sdc1`) | `492G` | `1.9G` | `465G` | `1%` | OK |
| `/mnt` (`/dev/sdb1`) | `265G` | `55G` | `197G` | `22%` | OK |

**Konkrete Cleanup-Kandidaten auf `/` (nur zur Freigabe vorgeschlagen, nichts gelöscht):**
1. **Alte Release-Ordner unter `/opt/shadow/releases/` (`8.2G` gesamt):** `b436ddd3`, `a5ee3e1f`, `6c1a93d7`, `6511df4a`, `46f41d32`, `32e8f442`, `258a34fe` (je `1.1G`, Stand Nov 21) + `ea49aced` (`813M`); aktiv über `/opt/shadow/current` ist `670edf13` (`146M`). Entfernen der älteren Releases spart `~7.7–8.0G`.
2. **Logs unter `/var/log/` (`2.7G`):** `/var/log/syslog` (`2.4G`) rotieren/komprimieren + `/var/log/journal` (`253M`) per `journalctl --vacuum-size=...` begrenzen.
3. **Rust/Cargo-Caches im Home-Verzeichnis:** `/home/azureuser/.cargo` (`3.8G`), `/home/azureuser/.rustup` (`1.5G`), `/root/.cargo` (`1.1G`), `/root/.rustup` (`1.2G`) selektiv bereinigen oder nach `/srv/shadow` bzw. `/mnt` auslagern. (`/tmp` belegt nur `2.6M`.)
4. **Älteres Controller-Backup:** `/usr/local/bin/shadow-rust-controller.bak.20261127` (`13M`) nach Abnahme von `273edd18` entbehrlich (`.bak.20261128` behalten).

---

## 3. Kompakter 8-Glieder-Verifikationsbericht

1. **Quelle:** Release-Binary `273edd18` (`/usr/local/bin/shadow-rust-controller`), Leontief-Priors `/srv/shadow/prod/data/memory/leontief_atlas_priors.sbf` (`17` Zeilen), BigQuery-Domänenwissen (`/srv/shadow/prod/data/cloud_results_backup/bigquery/`, `12` Dateien), `domain_live_pack.json` (`160` Triples), `/srv/shadow/ref/move_targets/deepbookv3` und ArcadeDB `:2480`.
2. **Caller:** `shadow-rust-controller.service` (`--mode master --package /srv/shadow/ref/move_targets/deepbookv3`, PID `2018854`) und `shadow-prometheus-exporter.service` (`670edf13`, PID `2018856`).
3. **Eingabe:** `SBF` (`17` Rows, `cp=341905794`), `82` Domänenmuster (`Group1=1188`, `Group2=20`, `Group3=16`, `Missions796=796`), Target-Pfade unter `/srv/shadow/ref/move_targets`, `/proc/meminfo` & `/proc/loadavg`.
4. **Verarbeitung:** CallGraph-Matching setzt `atlas_eff_prior` (`0.1970` `cetus-clmm`, `0.2000` `navi-prime`, `0.0667–0.1000` `deepbook-v3`); DomainKnowledge reichert Targets mit `g1_hits`, `g2_templates`, `g3_calib`, `m796` an; `storage_router` routet L3-HTTP nach ArcadeDB `:2480` (derzeit `404` mangels `SHADOW_ARCADEDB_DB=shadow_l3_graph`); Slice D fällt ohne `.mv`-Artefakte auf `revela` (`exit=2`) zurück.
5. **Ausgabe:** Strukturierte `journalctl`-Telemetrie, Prometheus `:9101/metrics` (alle `7` neuen Gauges + `sbf_rows=17` + Sophia/Cognee-Zähler) und JSON `:9101/dataflow`.
6. **Writer:** `shadow-rust-controller` schreibt Episoden/Events nach `asi_arch_memory.db` (`sophia_episodes=5713`, `cognee_events=11420..11431`), ohne `:7474`-Logspam; ArcadeDB-Write bleibt `neo4j_updated=false` bis DB-Name/Creds konfiguriert sind.
7. **Leser:** `:9101/metrics` & `:9101/dataflow` lesen SBF/Arrow/SQLite/procfs read-only korrekt aus; nur `shadow_domain_pack_loaded` liest wegen `SHADOW_DATA_ROOT/data/...` noch `0.0`.
8. **Nächste Entscheidung:**
   - `/opt/shadow/releases/` auf `/` (`90%` voll) bereinigen (alte Nov-21-Releases entfernen -> `~8G` frei).
   - `SHADOW_ARCADEDB_DB=shadow_l3_graph` (+ User/Pass-Mapping) in `shadow-rust-controller.service` prüfen/setzen, um `ArcadeDB 404` -> `neo4j_updated=true` zu schließen.
   - `/opt/shadow/current` bzw. `shadow_dataflow_analytics.py` Pfadauflösung (`SHADOW_DATA_ROOT` ohne doppeltes `/data`) angleichen, damit `shadow_domain_pack_loaded == 1.0`.
   - Optionale `.mv`-Build-Artefakte unter `/srv/shadow/ref/move_targets` für Parallel Slice D (`movy_analysis.sqlite3` / `revela`) bereitstellen sowie `deepbook-v3` Funktions-Prior (`0.0667–0.1000` vs. `0.1967`) prüfen.
