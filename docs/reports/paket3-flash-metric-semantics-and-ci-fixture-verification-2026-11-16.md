# Paket 3 Bericht: Unifizierte Movy-Messsemantik, VM/CI-Referenzlauf & Plattform-Prüfung (Post-Unification Update)

- **Task-ID:** `PAKET-3-FLASH-VERIFICATION` (übernommen & abgeschlossen nach Abgleich aller A1/A2-Fixes)
- **Owner:** `c083ca39-5fc9-40c5-b651-6dd33df915f0` (Nachfolge für `f3edf3b3`)
- **Lead Coordinator:** `ARGON` (`fde26d1e-10ed-4d0b-9954-264020de7a88`)
- **Basis-Revision (Git HEAD):** `e3134f01706c85967ff6868b6dcd0e2b1181a7df`
- **VM Upstream-Revision:** `5f95c158aae470b9ffd90187a1d8ae4ad9040ae6`
- **Status:** `completed_post_unification_and_atomic_install_pending_worker_cutover`

---

## 1. 4-Spalten-Delta-Matrix (§ 31.6 Format)

| bereits_vorhanden | tatsaechliche_luecke | aenderung | notwendiger_nachweis |
| :--- | :--- | :--- | :--- |
| **Movy v0.0.4 In-Tree-Source:** Erste Paket-3-Fixes (`tracer/fuzz.rs`, `executor.rs`, `sui_fuzz.rs`, `sui_replay.rs`, `solver.rs`), aber lokale vs. VM-Checkouts wichen in 21 Dateien ab (`ethnum 1.5.2` lokal vs. `1.5.3` VM; VM-Zero-Panic-Mutatoren vs. lokales `arg.rs`/`sequence.rs`/`input.rs`/`sui_fuzz.rs`; geclippte Kommentarzeichen auf VM; `/mnt/disks/shadow-data/bin/movy` mit Hash `e7d6bd47...`). | **Drift & Cutover-Lücke:** Kein gemeinsamer SHA256-Gleichstand für alle 31 modifizierten Movy-Dateien, kein verifizierter Clean-Target-Build mit `ethnum >= 1.5.3` im `Cargo.toml`, und 8 laufende Worker nutzten noch pre-cutover `35f069fb... (deleted)`. | **Verlustfreie bidirektionale Synchronisation & A1/A2/P3-Build:** Alle 31 modifizierten Movy-Dateien lokal (`external_frameworks/movy/`) und auf `shadow-control` (`/mnt/disks/shadow-data/upstream_frameworks/movy/`) auf identische SHA256-Hashes vereinigt, `ethnum >= 1.5.3` in `Cargo.toml` + `crates/movy-fuzz/Cargo.toml` + `Cargo.lock` verankert, `patches/movy_v13_intree.patch`, `config/_movy_patch_bundle.manifest` und `config/frameworks.json` aktualisiert, Binary neu gebaut und atomar nach `/usr/local/bin/movy` + `/mnt/disks/shadow-data/bin/movy` installiert. | `cargo test --release -p movy-fuzz --lib` (`9/9 passed`), `cargo test --release -p movy-replay --lib` (`5/5 passed`), Clean-Target Build (`RC=0`), bitidentische Binary-SHA256 `eb7ba308...`, begrenzter Scallop-Fuzz-Lauf ohne `-f` mit realem `eval.json`/`eval.jsonl` (`cycle = 20`). |
| **System-Index & Plattform-CI:** `scripts/indexing/build_system_index.py`, `.devcontainer/devcontainer.json`, `.github/workflows/{ci,frameworks-smoke}.yml`, `azure-pipelines.yml`. | **Veraltete Blocker-Aussagen & Indexstand:** Vorheriger `23:45Z`-Bericht verzeichnete Codespaces fälschlich als HTTP 403 und ignorierte den bestehenden `clean-3010-golden`-Container sowie den echten GitLab-Blocker; Systemindex lief noch nicht über den finalen 31-Patch-Movy-Stand. | `build_system_index.py --strict-python --framework-source external_frameworks/movy` ausgeführt; lokalen Zustand via `git remote -v`, `gh auth status`, `gh codespace list` und `.devcontainer/devcontainer.json` direkt geprüft und veraltete Blocker-Texte präzisiert. | Indexer `RC=0` (`6002` Dateien, `2614` Symbole, `447` Movy-Dateien, `1469` Movy-Symbole, `0` Parse-Fehler), `pytest` (`12 passed, 5 skipped`), verifizierte `gh codespace list` & `.devcontainer/devcontainer.json`-Evidenz. |

---

## 2. Synchronisierte Quellcode- & Binary-Äquivalenz (`0` Mismatches)

Alle 31 gegen Upstream-Commit `5f95c158aae470b9ffd90187a1d8ae4ad9040ae6` modifizierten Dateien sind lokal (`external_frameworks/movy/`) und auf `shadow-control` (`/mnt/disks/shadow-data/upstream_frameworks/movy/`) **byte-identisch** (`0` Abweichungen).

### Schlüssel-SHA256-Hashes (Lokal == VM):
- `Cargo.toml`: `53e87da9319d471a29cea3e76a6b2b127eff83d40da5b8aa22441931a3022279`
- `Cargo.lock`: `c6c4b9e08f8a83815d6650df82905bc624d1557acbb26f8f8a79c4e1e6f33a92` (`ethnum 1.5.3`)
- `crates/movy-fuzz/Cargo.toml`: `adaa9a6971140b2ad80851c49b2a741ce84e4684d60b341e3dd10a30144d6eaf`
- `crates/movy-fuzz/src/lib.rs`: `169925d7d33246c33b3baad8d3e2ed504976d6b0ef9db1a0348f3bb3394321b5`
- `crates/movy-fuzz/src/input.rs`: `502e2b12393e632588d96e61d22d0f3877b08e7145ecf70fbed9322d78a4f988`
- `crates/movy-fuzz/src/operations/sui_fuzz.rs`: `edf46835ddc6e309844191256c5231985ac17cad2413859726c1a57491410b97`
- `crates/movy-fuzz/src/solver.rs`: `de5805f08d62e5fa179d7d247305183af94889dc7301413288c0e4a00672680a`
- `crates/movy-fuzz/src/executor.rs`: `da5326ba35fa37ab4a39e8e2fb11c80938bbe932ecb51f14170475169983191d`
- `crates/movy-replay/src/tracer/fuzz.rs`: `c15a52e0300e0981d55992e16c00517bf5c4b681fa5664e0199e29399fab7a6f`
- `crates/movy-fuzz/src/mutators/arg.rs`: `38480c3e8e356991f9f83ae2c461b7b55c5b93b549084dd58421e49c2247572d`
- `crates/movy-fuzz/src/mutators/sequence.rs`: `c759a9e0d1e532ba562cf638d0d2f79cf01d721e9797693b1a7a6f5c97369e24`
- `patches/movy_v13_intree.patch`: `97057af7317361db32556994bb38c728c60d8c19cb1f698cf30612464e1b0891` (`git apply --check` auf `5f95c158` `RC=0`)
- `config/_movy_patch_bundle.manifest` (`31` Dateien, LF-Digest): `a80c6303a2355f8d5b3dd9e336ae8e1b488353d35e1355f960c2c381fafe52a7`

### Release-Binaries & Live-Worker-Status:
- `target/release/movy` == `/usr/local/bin/movy` == `/mnt/disks/shadow-data/bin/movy` == `eb7ba3087e68c2ceb7961f08bcdfa79f61379c9770305a11a460c1d899513e7f`
- Backups gesichert unter `/usr/local/bin/movy.bak`, `/usr/local/bin/movy.bak_20261108` und `/mnt/disks/shadow-data/bin/movy.bak`.
- Clean-Target Build (`/mnt/disks/shadow-data/scratch/movy_clean_target_verify`, danach wegen 90%-Root-Disk wieder gelöscht; aktuell `28G` frei / `89%` belegt): `cargo check` `RC=0`, `cargo build --release --bin movy` `RC=0` (`6bb3647558ba6aa18adec25b9e0a141ac3f758e39270f657a3c0ed0731d874d6`).
- **Offener Cutover für laufende Worker:** Die 8 laufenden Worker (`1245091, 1245093, 1245107, 1245121, 1245148, 1245149, 1245151, 1245177`) laufen noch auf `/usr/local/bin/movy (deleted)` mit Pre-Cutover-Hash `35f069fbe8aaccc689647830cbfdda40c4df47c3d5aff84b7f02e1ad171b87d2` und müssen nach ARGON-Freigabe kontrolliert (ohne `-f`) neu gestartet werden.

---

## 3. Verifizierte Tests & Live-Scallop-Lauf (`shadow-control`)

- `cargo test --release -p movy-fuzz --lib`: **9 passed, 0 failed** (inkl. 3× `f6_metrics_tests`, 2× `input::tests`, 1× `executor::tests`, 3× `solver::tests` mit explizitem Unsupported-Type-Abbruch).
- `cargo test --release -p movy-replay --lib`: **5 passed, 0 failed** (Subfilter `tracer::fuzz`: **1 passed, 0 failed, 4 filtered out**).
- **Isolierter Scallop-Lauf ohne `-f`** (`--cycle-limit 21 --time-limit 45`): `RC=0`
  - `eval.json`: `{"instructions_sum":15408,"coverage_hits":0,"executions_total":68,"seeds_counts":3,"abort_seeds":53,"crashes_count":0,"cycle":20,"timestamp":1794877820725}`
  - `eval.jsonl`: 7 Datensätze (`cycle` `1..5`, `10`, `20`), `instructions_sum` steigt real von `3575` auf `15408`, `executions_total` (`34 -> 68`) ist getrennt von `abort_seeds` (`29 -> 53`).

---

## 4. Indexer & Korrigierter Plattform-/CI-Status

1. **System-Index:** `python scripts/indexing/build_system_index.py --strict-python --framework-source external_frameworks/movy` (`RC=0`): `6002` Dateien, `2614` Symbole (`1351` python_ast, `1263` rust_lexical), `0` Python-Parse-Fehler, `external_frameworks/movy` mit `447` Dateien / `407` Source-Files / `1469` Symbolen / `10` Cargo-Paketen.
2. **Pytest lokal:** `tests/test_framework_source_index.py` + `tests/test_v11_dataflow_domain_openclaw.py`: **12 passed, 5 skipped, 0 failed**.
3. **GitHub Actions & Codespaces:** `origin` = `https://github.com/SHADOWBASAR/Shadow1.git`, `gh auth status` angemeldet als `SHADOWBASAR`. `gh codespace list` meldet `improved-cod-xrrj5xr74qqwf664g` (`SHADOWBASAR/Shadow1`, `clean-3010-golden*`, Status `Available`); `.devcontainer/devcontainer.json` enthält bereits `ghcr.io/devcontainers/features/sshd:1` (im vorab erstellten Container fehlt lediglich `sshd:1` bis Rebuild/Nachinstallation).
4. **GitLab CI & Azure DevOps:** Lokales `git remote -v` führt nur GitHub `origin`; gemäß Koordinator-Beleg existiert `antifalse-group/Shadow1` auf GitLab, CI-Jobs blockieren dort jedoch exakt mit `"Identity verification is required in order to run CI jobs"`; AzDO Pipeline (`azure-pipelines.yml`, Koordinator `id=2`) ist aktiv. Foundry CLI ist lokal nicht installiert.
