# PKG-148B SSOT- und Runtime-Synchronisation — 2026-12-25

## Ergebnis

Die beiden freigegebenen SSOT-Configs sind auf **PKG-148 / PKG-148B** synchronisiert. Der Primary-Cutover auf **a70949acd427530a5dd67ba3aba969b9186e97db** einschließlich Binary-Hashes, sechs aktiver Units, Listener und generationengebundener Live-UCB-/SQLite-Wirkung ist übernommen. Die bisherige Heavy-Verifier-VM ist deallokiert; der neue Secondary befindet sich im Coordinator-Bootstrap und hat noch keine SHADOW-Installation.

**Abnahmegrenze:** Die Primary-Kette Writer→Reader→Effect ist nur für die berichteten Generationen belegt. Historische **>100.000-Knoten-Ladybug-Produktionsparität**, **VM2-Non-Fuzz**, Protokoll-Replay/Dependency-Closures und unabhängige E2-Signoffs bleiben offen. **E2=0, E3=0, full_loop_accepted=false.**

- **Task-ID:** `PKG148B-SSOT-DOCS-20261225`
- **Worktree-Basis:** `6f2f38e0f773fdfd1315b4ef63cce799e9c038b4` auf `feat/openclaw-sync`
- **Primary-Code:** `a70949acd427530a5dd67ba3aba969b9186e97db`
- **SSOT-Zeitstempel:** `2026-12-25T13:51:13Z`; Bericht erzeugt `2026-12-25T13:55:42Z`
- **Vorheriger Lauf:** HTTP 401 am alten Provider vor Arbeitsbeginn; keine früheren Änderungen oder Ergebnisse werden als ausgeführt übernommen.

## 1. Quellen und Evidenzordnung

| Quelle | Verwendung | Beobachtungszeit |
|---|---|---|
| `docs/reports/2026-12-25-pkg148-primary-cutover-readback.json` / `.md` | Primary-HEAD, Cutover, Hashes, Units, Listener, Live-UCB, SQLite, Tests und offene Abnahmen | `2026-12-25T02:09:05.210Z` |
| `docs/reports/2026-12-25-pkg148-ladybug-parity-precheck.json` / `.md` | Ladybug-Generalproben, Exportvergleich und fehlende historische >100k-Produktionsparität | `2026-12-25T03:01:45.667Z` |
| Owner-Auftrag PKG-148B, 2026-12-25 14:47 GMT+1 | Azure-Power-/Provisioning-Zustände und neue Secondary-SSH-/Hostfakten | als `2026-12-25T13:47:00Z` erfasst |

Die Owner-Liveangaben werden nicht als unabhängiger Azure-/SSH-Readback dieses Dokumentationslaufs ausgegeben. Dieser Lauf hat keine VM, SSH-Sitzung, Datenbank, Graph oder Azure-Ressource verändert oder erneut ausgelesen.

## 2. Primary-Cutover und Laufzeitwirkung

- **Gast/Release:** `172.191.172.47`, `/opt/shadow/current` → `/srv/shadow/staging/pkg148_deploy_d2461e05/Shadow1`; `PREPARE_OK`, `CUTOVER_OK`.
- **Controller:** SHA-256 `c20ee72c2c8a46b5fd10779359332126d27957ad0848fd411332ddc75540dacf`; PID `259250`; Prozesshash entspricht dem installierten Binary.
- **Movy:** SHA-256 `2591bf1d324a625323087c36c43e6da065c66a814e2730eb3edd138c44d8ece3`; 5 aktive Prozesse, 0 defunct.
- **Listener:** `:9002`, `:9006`, `:9101`.
- **Verifiziert aktive Units:** `shadow-rust-controller`, `shadow-prometheus-exporter`, `shadow-leontief-ucb-loop`, `shadow-movy-orchestrator`, `shadow-formal-worker`, `shadow-static-decompile-loop`.

### Live-UCB-Reader

| Messpunkt | Wert |
|---|---:|
| Snapshot SHA-256 | `c9bacfe8710e04875a3e283a357982c5f54254fa341cb477812b97afa6cb5c56` |
| Checkpoint | `341905794` |
| Kandidaten / prepended | `12 / 12` |
| `sequences_differ` | `true` |
| Verbesserte Boosted Targets | `178 / 180` |
| Mittleres Boosted-Rank-Delta | `224.8111` |
| Exploitation-Selektionen / distinct Targets | `810 / 15` |

### SQLite-/Receipt-Readback

- Generation `d98998504c1411fc746813dfadb2da9828cd26a6d6f037ed384c42a439583707`, `write_seq=11`, Checkpoint `341905794`, `SUCCESS`, `reward_policy=zero`.
- `receipts_verified=1`, 12 Assignments; Planner A `790/770`, Planner B `1580/0` (`total_steps/exploration_pulls`), beide Receipt-Einträge `verified=1`.
- Residuen: Primal L1 `1.1967591263271268e-16`, Primal Linf `3.0253577421035516e-15`, Adjoint L1 `1.15713829140597e-17`, Adjoint Linf `2.220446049250313e-16`.
- JSON-/SBF-Priors stimmen mit derselben Generation überein. Der Quellbericht belegt außerdem den Fail-closed-Ausschluss abweichender Jetson-Generationen vor dem Merge.

Die im Quellbericht gebundenen Tests waren Python **62 passed/5 skipped**, Rust `pkg148_live_feedback` **37/37**, Rust `pkg148_leontief_ucb` **16/16**, CodeRabbit `findings=0` und Protection-Guard mit 28 Crates `ok=true`. Sie wurden von diesem SSOT-Lauf **nicht erneut ausgeführt** und nicht als neue Testergebnisse um-etikettiert.

## 3. Owner-Livezustände und neuer Secondary

| Ziel | Ressource / RG / Subscription | Power / Provisioning | Konsequenz |
|---|---|---|---|
| Primary `172.191.172.47` | `vm2` / `shad2333` / `40b755f7-9d78-42f0-aff7-fd39635569ae` | `running / Succeeded` | Produktiver Primary auf a70949ac |
| Bisherige VM2 `20.83.33.78` | `shadow-vm2-replacement` / `shads` / `59c450d5-2426-4bd0-9cc5-ac1648cacb73` | `deallocated / Succeeded` | `az vm start` mit `ReadOnlyDisabledSubscription` abgelehnt; kein Bypass; Non-Fuzz offen |
| Frühere Primary `20.91.202.61` | historische Ressource, kein neuer Cutover | `stopped / Failed` | Historischer Eintrag bleibt erhalten; kein aktives Deployziel |

Neuer Secondary laut Owner-bestätigtem SSH-/Host-Readback:

- `azureuser@20.121.136.17`, Gast-Hostname `shadowvm2`, Schlüsseldateiname `shadowvm2_key.pem` bestätigt; keine Schlüsseldaten gespeichert.
- 8 vCPU, 64 GiB RAM, Ubuntu 24.04, 123G Root-Disk.
- **Keine SHADOW-Installation** und keine Runtime-/Non-Fuzz-Abnahme; Coordinator-Bootstrap läuft.
- Das vom Owner gemeldete Subscription-Präfix `61167f2b` wurde im `az`-Login nicht erkannt. `azure_resource_name`, `resource_group` und volle `subscription_id` bleiben ausdrücklich `null`; es wird keine Azure-Ressource erfunden.

## 4. Ladybug-Parität und offene Gates

Die Vorprüfung beweist Migrationsmechanik, aber keine historische >100k-Produktionsparität:

- Vollsuite **40/40**, Exit 0, laut Quellbericht.
- Isolierte Primary-Generalprobe ohne produktive DB-Mutation: zweimal `MIGRATED_L2_W1_W10_OK`, 55.105 Zielknoten, zweiter Lauf `l2_keys_new=0`, `l2_keys_existing=55105`, 61 Quell-Duplikate; Receipt `5c1e33a90b8ec139154742472b29cc442e261e005c6863a17a57466eedf38201`, Sequenz 2, Reader mit vier Checks verifiziert; 55.105 exportierte Zeilen.
- Lokale historische Klonprobe: Knoten-/Kantenparität, aber nur **3.634 Knoten / 286 Kanten**; Quellhash unverändert `d8a494979e15cb379a0a73f0b07637c19ae958419af91b1c0e4ff74a269e9bd9`.
- Aktuelle Kùzu-/Ladybug-L2-Arrow-Exporte sind byteidentisch, enthalten jedoch 54.964 Zeilen und sind kein historischer >100k-CPG-Nachweis.
- Auf der Primary fehlen weiterhin die autorisierte historische >100k-Quelle, `kuzu_cpg_projection.arrow` und `lbug_l2_migration_receipt.json`.

Damit bleiben offen: Bezug einer autorisierten historischen >100k-Snapshotquelle, isolierte Wiederholung und später separater Single-Writer-Produktionslauf mit Read-only-Receipt/Export-Readback; alle neun VM2-Non-Fuzz-Kommandos mit Reader-/Next-Decision-Wirkung; Protokoll-Replay/Dependency-Closures; unabhängige E2-Signoffs. GraphQL-429-Workerabbrüche bleiben als Laufzeitproblem offen.

## 5. Geänderte SSOT-Felder

- `config/environments.json`: aktives PKG-148 mit Arbeitsauftrag PKG-148B, PKG-147 als abgeschlossen/ersetzt, neuer Stage-28E-Eintrag, PKG-148-Stagingpfad, Primary-Revision/Hashes/Units/Live-UCB, bisherige VM2 als deallokiert, neuer Secondary-Bootstrap-Plane und aktualisierte Topologieverweise. Historische GCP-/Azure-Knoten und alte Beobachtungen bleiben erhalten.
- `config/azure-targets.json`: `source_revision=a70949ac…`, detaillierter `primary_pkg148`-Block, getrennter `owner_live_readback`, neue Secondary-Struktur ohne erfundene Azure-Ressource, aktualisierte Staging-/Unit-Zeiger sowie maschinenlesbare `acceptance`-Grenzen.

## 6. Validierung dieses Dokumentationslaufs

| Prüfung | Ergebnis / Exit |
|---|---|
| `python -m json.tool config/environments.json` | Exit **0** |
| `python -m json.tool config/azure-targets.json` | Exit **0** |
| Quell-zu-SSOT-Assertions für Revision, Hashes, Units, Reader, SQLite, Secondary und Acceptance | Exit **0**, `SEMANTIC_ASSERTIONS_OK` |
| `python scripts/release/gitops_guard.py check-protection` | Exit **0**, `errors=[]`, `expected_bound_local_crates=28`, `ok=true` |
| `python scripts/ci/validate_5_main_jsons.py --use-cli` | Exit **0**, 5/5 geprüft, Scheduler Draft 2020-12 `true`, CLI `SKIPPED`, `errors=[]` |
| `git diff --check` für beide Configs | Exit **0** |
| Berichts-JSON per `json.tool`; Whitespace-/EOF beider neuer Berichte | Exit **0** / **0**, `NEW_FILES_WHITESPACE_EOF_OK` |
| Getrackter Diff-Stat | `2 files changed, 260 insertions(+), 43 deletions(-)` |
| Diff-Umfang einschließlich neuer Dateien | `4 files changed, 645 insertions(+), 43 deletions(-)`; MD 104 Zeilen, JSON 281 Zeilen |

Python lief mit `PYTHONDONTWRITEBYTECODE=1`; es wurden keine Pakete installiert, kein Commit/Push ausgeführt und keine fremden Dirty-Dateien verändert.

## 7. Schutz- und Evidenzgrenze

Der Lauf schreibt ausschließlich die zwei freigegebenen Configs und diese zwei neuen Berichte. Keine VM-/DB-/Graph-Mutation, kein Reset/Löschen, keine Mainnet-Transaktion, keine Gateway-/ACL-/Credential-Änderung, kein Kill und kein Deploy. F-27/F-28 bleiben gewahrt. E1-Beobachtungen, die generationengebundene Primary-Wirkung und fehlende E2-/E3-Abnahmen werden nicht vermischt; `full_loop_accepted` bleibt `false`.
