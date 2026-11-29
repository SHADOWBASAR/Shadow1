# PKG-28C: Stand der VM-, Wissens- und Framework-Integration (23.11.2026)

**Autorität:** `docs/00-MASTER-ARCHITECTURE-PLAN.md` §49, `implementation_plan.md#gap-matrix-pkg25-28-20261123`, Board #5bed3b93; Partnerboard #326 nur lesend. Das ist ein revisionsgebundener Zwischenstand, keine Änderung an produktiven DBs oder Gate-Werten.

## 1. Belegt und nicht belegt

- Canary #326 belegt VM-Code **bis `5f5b092`**; spätere lokale Commits und bestehende Dirty-Hunks sind nicht dadurch ausgerollt. `E2=0`, `E3=0`, `full_loop_accepted=false`.
- PKG-28C lokal: `4efe773` bindet 12 pending Verifikationswissen-Dateien an Größen und SHA-256; `94fe326`/`e6ed75c` lesen fail-closed (bei 12 pending: 0 admitted/12 withheld, Reward 0; doppelte IDs ausgeschlossen); `0fbdc49` begrenzt die lokale Hashprüfung gegenüber gemeinsam manipuliertem Record+Manifest; `0ef8af2` koppelt tatsächlichen Kùzu-Index-Lookup an IPC-Receipt in tmp (1/1 Cargo-Test PASS). **Kein produktiver Kùzu-Writer-/Reader-/Next-Decision-VM-Readback.**
- Weitere lokale Gates: `b143eae` trennt unbelegte E1 von Patched-Control-FP; `e3abc5c` belässt ungeprüfte Graph-Ablehnungen `Hypothesized`; `7c945e9` verschiebt Audit-UCB-Reward hinter Filter/Gate (17/17 lokale Rust-Tests + unabhängiger Reviewer). Die fremd-dirty `main.rs`-/Bandit-/Orchestrator-Dateien bleiben vom aktuellen Coordinator-Claim unberührt.
- Atlas/Leontief: `dc7b2dc` und `58077f0` bestanden **8/8 in isoliertem VM-Scratch** (danach entfernt). Kein installierter produktiver Atlas-/Leontief-Consumer, keine VM-Graph-/Reward-Rückkopplung belegt. Historisches Belobog wird wegen Zero-Belobog-Vertrag nicht blind wieder eingebaut.

## 2. VM und Kopien

- GCP Compute: `shadow-control` RUNNING; 250-GB-Bootdisk (`pd-balanced`, RW) + **vier** Daten-/Archiv-Disks 35/30/30/100 GB (`pd-standard`, RO an dieser VM). Nicht „Boot + fünf SSD“. Images/Snapshots und Buckets existieren, aber Dateisystem-/Datenbankkonsistenz der laufenden Writer nicht belegt.
- Der IAP-Tunneltest meldete 4033 `not authorized`, mehrere SSH-Versuche schlossen vor Gastbefehlen; eine direkte SSH-Route lief ins Timeout. Deshalb **kein heutiger Gast-Readback** für DB-Counts, Dienste, Worker, CPU/RAM/Swap-Deltas, SSD-/Netzwerkverbrauch oder neuen Build. Letzter lesender Gast-Snapshot (23.11. 13:00:47 UTC): sechs laufende SHADOW-Dienste mit NRestarts=0, :9090/:9101 HTTP 200; 96.550 MiB RAM, 52.805 MiB verfügbar, 16.383 MiB Swap mit 6.212 MiB belegt; dies ist kein gegenwärtiges Lastprofil.
- Azure `shadow-control` ist eine andere VM (`SHADOW-CONTROL_GROUP`, `eastus`, `Standard_E8ds_v4`). Bereits angehängt: `shadow` 500 GB PremiumV2, laut Operator noch unformatiert. Zusätzlich auf Owner-Auftrag neu erzeugt: `shadow-gcp-import-500` 500 GB StandardSSD, `Succeeded/Unattached`. **Kein Transfer, kein Attach/Format der neuen Disk.** Migration W1 gehört laut `docs/coordination.json:5` GitHub Copilot; Übergabe und konsistente Quellaufnahme fehlen. Kein weiterer Disk-Create.
- Der Atlas-/Leontief-Scratch und ältere isolierte PKG-23-Hygienetests sind **keine** produktive Installation, kein vollständiger Framework-/Kùzu-/Neo4j-/Sophia-/Cognee-Readback. Keine VM-DB wurde aus diesem Auftrag gelöscht, zurückgesetzt oder kopiert.

## 3. Echte Datenebenen statt vermengter Summen

| Ebene | Letzter datierter Projektbeleg, nicht heute frisch gezählt | Grenze |
|---|---|---|
| Kùzu L1 | ~7.189 Nodes / 104.475 Edges (älterer Status) | nicht Kùzu L2; Worker-Fallback kann nur `StructuralFallbackIncomplete` liefern |
| Kùzu L2 | ~4.837 Nodes / 6.233 Edges, W1–W10 ~1.152, W11 ~3.973 | alte Cycle-/Revision; Full-Index/Status/Summary auf VM heute ungelesen |
| SQLite-Graphspiegel | ~120.161–130.699 Nodes | nicht Neo4j-Count |
| Neo4j VM | 19.494 Nodes / 26.943 Rels (historischer Docker-Readback) | PC-Neo4j separat; anonym dort `Unauthorized` |
| Sophia III | 8.739–9.782 Episoden / Provenienz ~9.782 | nicht aktuelle Reward→Reload→Auswahl-Kette |
| Cognee | ~15.745–17.922 Events | nicht bestätigte Befunde oder unabhängige Zeugen |

Historische Movy-Aborts/Crash-Dateien und `WITNESS_REJECTED_FP` sind E1-Kandidaten; `WITNESS_CONFIRMED=0` im datierten Bericht. Weder hoher Score, SAT-Hit noch Leontief-Amplifikation ersetzen unabhängige Verifier, Patch-Kontrolle und exakte Zielrevision.

## 4. Nächste disjunkte Abnahmekette (nicht als Erfolg gemeldet)

1. **Zugang/Claims:** berechtigter GCP-IAP-/Build-Owner liefert frischen Gast-Readback; W1-GitHub-Copilot bestätigt schriftlich jede Cross-Cloud-Übergabe. Kein Schlüssel-/ACL-/Gateway-Bypass.
2. **Read-only VM-Quellen:** Code-HEAD, Binary-SHA, alle SHADOW-Dienste/12 Worker, Checkpoint und PARALLAX, `/dev/shm`-Index+Status+Summary mit `corpus_sha256`, W-Pages, CPU/RSS/`vmstat`-Swap-in/out, Dateisystemauslastung und Logs. Ohne aktuelle Quelle kein Neustarturteil.
3. **PKG-28C Reader/Writer:** nach disjunktem Dateiclaim den bereits dirty Orchestrator-Loader mit verifizierter Record-/Review-Provenienz und Kùzu-Semantic-Loop-Writer verbinden; fehlender BQ-Seed-Consumer nur bei echten Manifest-/Tabellen-Hashes und nachweisbarer Kùzu-Upsert-Rückgabe, niemals aus `len(input)`.
4. **Wirkung:** derselbe revisions-/checkpointgebundene VM-Lauf muss `Quelle → Caller → Framework → Ergebnis → Gate → persistierter Reward → Reload → tatsächlich geänderte nächste Entscheidung` zeigen; ungeprüfte E1-Priors bleiben Reward 0. Unabhängiger Reviewer trennt E1/E2/E3, dann Backup-/Rollback-Canary durch einen VM-Writer. Bis dahin `full_loop_accepted=false`.
