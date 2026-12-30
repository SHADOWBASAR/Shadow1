# Report: OpenClaw Neo4j Worktree-AST-Importer (PKG162-AST-NEO4J-IMPORTER, 2026-12-29)

## Auftrag
Kontrollierter Import von `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` in den OpenClaw-Projektgraph auf dem LAN-PC ff: `bolt://192.168.178.61:17687` (Cognee-Kontextdienst: `http://192.168.178.61:18011`). **Owner-Entscheidung 2026-12-29: Laptop-Docker wird abgeschaltet; kein lokales Docker/Neo4j/127.0.0.1 mehr als Default.** — echter Graph-Kontext statt Markdown. Nur neue Dateien, kein Commit/Deploy, Live-Apply erst nach Coordinator-Freigabe nach Unified-Commit.

## Neue Dateien
- `scripts/indexing/index_worktree_to_openclaw_neo4j.py` — Importer (dry-run default, `--apply` erforderlich).
- `tests/test_worktree_to_openclaw_neo4j.py` — 11 Tests mit isoliertem Fake-Transaktions-Treiber (kein Live-Neo4j, keine Secrets).

## Vertrag / Schutzregeln (implementiert und getestet)
- **Additiv & idempotent:** ausschließlich `MERGE` (UNWIND-Batches à 500 Zeilen, `execute_write`-Transaktionen). Kein `DELETE`/`DETACH`/`REMOVE`/`DROP` — per Test über alle abgesetzten Queries verifiziert (einzige Non-MERGE-Query: read-only ImportRun-Rollback-Check).
- **IDs (NO-GO-Fix 2):** `git_commit:path:symbol:kind:line` für Symbol-Nodes — qualifizierte Quellposition; gleichnamige Methoden (`default:fn` x2, `new:pub_fn` x3 in `accumulation_engine.rs`) bleiben eindeutig. Fail-closed Uniqueness-Guard: doppelte geplante Node-/Edge-IDs werfen `ValueError`. Kanten-IDs commitgebunden (`…:defined_in`, `caller->callee:edge_type:call`).
- **Provenanz:** jede Node/Kante trägt `git_commit`, `content_sha256` (SHA-256 der Indexdatei), `indexed_at`; `ImportRun`-Node dokumentiert den Lauf.
- **Fail-closed:** (a) Index-Commit muss Ancestor des Checkout-HEAD sein (Exit 2), (b) kein Rollback-Import gegenüber letzter `ImportRun` in der DB (Exit 2) — der Rollback-Check erhält das aufgelöste `--repo` (nie cwd; fehlendes repo → fail-closed), Git-Fehler (rc≠0/1) sind fail-closed, rc==1 (non-ancestor → neuer/divergenter Import) ist erlaubt, (c) fehlendes `OPENCLAW_MEMORY_NEO4J_PASSWORD` → Exit 2, ohne Secret zu lesen/loggen (Passwort nur aus Env des bestehenden DPAPI-Prozesses).
- **Readback (Nachreview-Fix):** nach Apply volle Parität statt nur Counts: Node-/Edge-Counts, **komplette geplante ID-Set-Digeste** (SHA-256 über sortierte IDs, Plan vs. Readback), **Provenanz-Content-Digeste** (`collect(DISTINCT content_sha256)` muss exakt den Index-Hash enthalten), Sample-IDs; jede Abweichung → Exit 4. Same-Commit + geänderter Indexhash ist erlaubt: `ON MATCH SET n/r += row.props` überschreibt stale Payloads additiv (kein DELETE); Rollback-Sperre bleibt commitbasiert.
- **Paritätssicherheit:** alle Kanten-Endpunkte werden als geplante Module-Nodes erfasst, damit Plan-Counts == Readback-Counts gelten.
- **Homogene Batches (NO-GO-Fix 1):** `build_plan` gruppiert strikt nach Label/Relation VOR dem Batching; ein Batch enthält exakt einen Cypher-Typ. Row-Payloads tragen keinen Typ — der Typ steht nur in der Gruppe (`group["type"]`) und damit im Cypher-Statement; `apply_plan` nutzt nie `batch[0]`. Der Testdouble leitet Label/Relation aus dem Cypher ab, nicht aus Row-Daten.
- **Keine Cognee-Ingestion, keine ACL-/Gateway-Änderung, keine DB-Resets (F-27/F-28 beachtet).** Schema-Referenz: `C:/Users/User/.openclaw/memory-integration/schema.cypher` (Importer nutzt eigenen additiven `GraphEntity`-Layer, verändert bestehende Constraints nicht).

## Exitcodes
| Code | Bedeutung |
|---|---|
| 0 | Dry-Run-Plan OK oder Apply + Paritäts-Readback OK |
| 2 | Fail-closed: veralteter Index, Commit-Mismatch, fehlendes Passwort, bad args |
| 3 | Neo4j-Verbindungs-/Auth-Fehler (ohne Secret-Logging) |
| 4 | Paritäts-Mismatch nach Apply |

## Nachweise
- **Tests (E1, offline):** `21 passed in 4.30s` — inkl. Negativtests des Nachreviews: Rollback-Check mit abweichendem cwd (nutzt `--repo`), non-ancestor erlaubt, Git-Fehler rc=128 fail-closed, fehlendes repo fail-closed, geänderter Indexhash bei gleichem Commit (Payload-Update + sha-Parität), injizierte Extra-Node wird per ID-Set-Digest erkannt. — inkl. Regressionen: homogene/typenlose Rows, gemischte Batches (Crate/ImportRun/CALLS-Labels aus Cypher), gleichnamige Methoden (unique IDs + Parität), ID-Uniqueness fail-closed, Idempotenz, No-Delete, Provenanz, Rollback-Guard, Dry-Run-Default, Stale-Index, LAN-Default-URI. Worktree `feat/openclaw-sync` (eigenes venv, Python 3.12.15, pytest 9.2.0).
- **CLI-Dry-Run gegen echten Index (Exit 0):** index_commit `de3307f6…`, head `56d5a0b3…` (Ancestor geprüft), content_sha256 `8063728c…`, Plan: **8884 Nodes / 8352 Edges** (24+18 homogene Batches). Reale ID-Analyse: 8212 Symbole, 279 Kollisionen bei (path,sym,kind), 0 bei (path,sym,kind,line) — alle 8212 Symbole bleiben als eigenständige Nodes erhalten. Keine Verbindung geöffnet.
- **Live-Apply:** NICHT ausgeführt — wartet ausdrücklich auf Coordinator-Freigabe nach Unified-Commit.

## Aufruf nach Freigabe
```powershell
# Passwort stammt aus dem bestehenden DPAPI-Prozess-Env (nie in Logs):
$env:OPENCLAW_MEMORY_NEO4J_PASSWORD = <aus DPAPI-Prozess>
.venv/Scripts/python.exe scripts/indexing/index_worktree_to_openclaw_neo4j.py --apply  # Default-URI bolt://192.168.178.61:17687 (LAN-PC ff)
```

## Offene Punkte
- Unified-Commit + Coordinator-Freigabe für `--apply` ausstehend.
- Nach Freigabe Readback (Counts/Sample/Commit-Parität) an Coordinator zurückmelden.
