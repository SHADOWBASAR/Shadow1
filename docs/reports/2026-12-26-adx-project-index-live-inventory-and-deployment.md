# SHADOW ADX Project Index — Live-Befund und Deployment-Übergabe

**Datum:** 2026-12-26  
**Rolle:** `shadow-db-kusto`  
**Status:** `partial` — vollständiges lokales Paket implementiert; Azure-Provisionierung und Ingestion durch die Read-only-Rolle nicht ausgeführt  
**Environment:** `prod`  
**E2:** `0` · **E3:** `0` · **full_loop_accepted:** `false`

## 1. Live bestätigter Azure-Bestand

Read-only über `azureMcpRo` geprüft:

| Prüfung | Live-Ergebnis |
|---|---|
| Primary-Subscription | `40b755f7-9d78-42f0-aff7-fd39635569ae`, Enabled |
| Entra-Tenant | `5cd29503-39bf-4549-bef4-eef6846a4dbb` |
| `kusto_cluster_list` über die gesamte Primary-Subscription | `clusters=[]`, nicht gekürzt — **kein ADX-Cluster vorhanden** |
| Ressourcengruppe `shad2333` | VM2, Disk, Netzwerk und SSH-Key; kein ADX und kein Log Analytics |
| Log Analytics in der Subscription | genau `ersinbb-0705-resource-logs` |
| Workspace-Ressourcengruppe | `shadowwww`, Region `swedencentral` |
| Custom Logs im Workspace | `tables=[]` — **kein `ShadowAcceptance_CL` und kein Projektindex** |

Die älteren konfigurierten Namen `log-shadowsdsd-vnseyws44exd2` und `shadow-telemetry-law` wurden live nicht gefunden. Sie werden nicht als aktuelle Ressourcen behauptet.

## 2. SSOT-/Claim-Drift

- `config/environments.json`: `active_pkg=PKG-154`, `active_work_order=PKG-154-DEPLOY-PENDING`.
- `docs/coordination.json`: `current_execution.id=PKG-148D`, `active_pkg=PKG-148`, Owner `shadow-coordinator`.

Diese Dateien wurden nicht verändert. Der Coordinator muss den Drift auflösen und einen disjunkten Writer-/Deployment-Claim erteilen. Alle Dateien dieses Pakets sind neu und überschreiben keine bestehenden Projektdateien.

## 3. Implementiertes Paket

| Datei | Funktion |
|---|---|
| `bicep/adx_project_index.bicep` | ADX-Cluster mit System Assigned Identity, ReadWrite-Datenbank, Hot Cache und Soft Delete |
| `bicep/adx_project_index.parameters.json` | Primary-Region `eastus`, Datenbank `shadow_project_index`, kostengebundener Dev-/No-SLA-Default |
| `schemas/adx_project_index.schema.json` | Typisierter JSON-Vertrag für sechs Tabellen und JSON-Mappings |
| `config/kusto/adx_project_index_schema.kql` | Idempotentes Management-Skript, ausschließlich für einen autorisierten ADX-Admin |
| `scripts/indexing/index_shadow_to_adx.py` | Dokument-/AST-Aufbau, JSONL, Queued Ingestion und Readback |
| `scripts/indexing/requirements-adx.txt` | Optionale Live-SDK-Abhängigkeiten |
| `config/kusto/adx_project_index_readonly.kql` | Sieben begrenzte Leseabfragen |
| `tests/test_adx_project_indexer.py` | Acht Unit-/Kleinstrepo-Tests ohne Live-Azure |

### Tabellen

1. `ProjectDocuments`: Markdown, Rust-Module/-Symbole, Python-Module, Schemas, Findings, Priors, Text und 384-dimensionale Embeddings.
2. `ProjectSymbols`: vollständiger statischer `symbols_catalog` des Worktree-AST.
3. `ProjectCallEdges`: Caller/Callee, Mechanismus und Status.
4. `ProjectDataflows`: Writer, Readers, Schema- und Schutzvertrag.
5. `ProjectBlastRadius`: Direct Callers, Downstream Consumers, Invarianten und Acceptance Tests.
6. `IndexRuns`: RunId, Commit, Dirty-Flag, ContentDigest, Status und Zählwerte.

Der Dokumentaufbau verwendet den vorhandenen `index_shadow_to_elasticsearch.py` wieder. Der AST-Anteil verwendet ausschließlich den statischen `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`; es wird keine Projekt-Datenbank oder Graph-Engine geöffnet.

## 4. Datenfluss

```text
Markdown/Rust/Python/Schemas/Findings + statischer AST-Index
  -> typisierte Rows + RunId/Commit/SourceDirty/ContentDigest
  -> JSONL (nur mit --out-dir oder temporär bei --push)
  -> DefaultAzureCredential + Queued Ingestion
  -> sechs ADX-Tabellen
  -> Read-only-KQL: Volltext, native Cosine-Vektorsuche, Symbole, Edges, Dataflows, Blast Radius
  -> Suche, Driftanalyse und Review-Entscheidungen
```

Live-Push und Dry-Run sind getrennt. Ohne `--push` werden die Azure-SDKs nicht importiert. Ein Push liefert zunächst `QUEUED`; erst exakte RunId-Zählwerte im Readback liefern `VERIFIED`. Ein Readback-Timeout ergibt `PARTIAL_READBACK` und Exit-Code `2`, niemals einen falschen Erfolg.

## 5. Autorisierte Deployment-Schritte

**Diese Schritte sind eine Übergabe an den Owner/Infrastruktur-Admin und wurden von `shadow-db-kusto` nicht ausgeführt.**

### 5.1 SKU und Kosten freigeben

Der Default ist `Dev(No SLA)_Standard_E2a_v4`, Basic, Capacity 1 und AutoStop. Für einen produktiven SLA-Betrieb muss der Owner bewusst eine Standard-SKU und Kapazität freigeben, beispielsweise `Standard_E2a_v4`, Standard, Capacity 2, AutoStop false.

### 5.2 Cluster und Datenbank deployen

```powershell
az deployment group create `
  --subscription "40b755f7-9d78-42f0-aff7-fd39635569ae" `
  --resource-group "shad2333" `
  --template-file "bicep/adx_project_index.bicep" `
  --parameters "bicep/adx_project_index.parameters.json"
```

Die Ausgaben `clusterUri`, `ingestionUri`, `databaseName` und `clusterPrincipalId` sind für die Folgeschritte zu verwenden.

### 5.3 Schema durch ADX-Admin anwenden

Der autorisierte Admin führt den Inhalt von `config/kusto/adx_project_index_schema.kql` in der Datenbank `shadow_project_index` aus. Das Skript enthält `.create-merge table` und `.create-or-alter ... ingestion json mapping`; es enthält keine Drops, Ingestion- oder Retention-Befehle.

### 5.4 Berechtigungen ohne Secrets

- Die ingestierende VM-/Benutzeridentität benötigt mindestens **Database Ingestor** auf `shadow_project_index`.
- Die lesende OpenClaw-/Benutzeridentität benötigt **Database Viewer**.
- Rollen werden ausschließlich durch den autorisierten Owner/Admin zugewiesen. Keine Keys, SAS-Tokens oder Passwörter im Repository oder Chat.
- `DefaultAzureCredential` unterstützt die freigegebene Azure-CLI-/Managed-Identity-Kette.

### 5.5 Live-Abhängigkeiten und Dry-Run

```powershell
python -m pip install -r scripts/indexing/requirements-adx.txt
python scripts/indexing/index_shadow_to_adx.py --repo-root . --dry-run
```

Der Dry-Run ohne `--out-dir` gibt nur Status, Zählwerte und Digest aus und schreibt keinen Volltextkorpus.

### 5.6 Queued Ingestion und Readback

```powershell
python scripts/indexing/index_shadow_to_adx.py `
  --repo-root . `
  --ingest-uri "https://ingest-<cluster>.eastus.kusto.windows.net" `
  --cluster-uri "https://<cluster>.eastus.kusto.windows.net" `
  --database "shadow_project_index" `
  --push `
  --verify `
  --verify-timeout-seconds 600
```

Ohne `--out-dir` verwendet der Push ein temporäres lokales Verzeichnis. Ein optionaler JSONL-Export enthält Projekttext und ist entsprechend zu schützen; er wurde in diesem Read-only-Lauf nicht erzeugt.

## 6. Read-only-Nutzung

`config/kusto/adx_project_index_readonly.kql` enthält einzeln ausführbare Blöcke für:

1. Index-Run-Status und Zählwerte,
2. Volltext-/Pfadsuche,
3. native `series_cosine_similarity`-Vektorsuche,
4. Funktions-/Symbolsuche,
5. Caller-/Callee-Nachbarschaft,
6. Writer→Reader→Schema-/Schutzvertrag,
7. Blast Radius und Acceptance Tests.

Jeder Block verlangt ein UTC-Fenster, projiziert benannte Spalten und hat ein festes Zeilenlimit.

## 7. Validierung

- Python-Syntax: bestanden.
- Unit-/Kleinstrepo-Tests: **8 passed in 1.20s** mit System-Python/pytest 9.2.0.
- Read-only-KQL: **7/7 Blöcke** statisch auf UTC-Fenster, explizite Projektion, Limit und fehlende Management-Befehle geprüft.
- Generiertes Schema: **6 Tabellen + 6 JSON-Mappings**, exakt aus dem JSON-Vertrag gerendert.
- Bicep-Build: **bestanden, Exit-Code 0** (`az bicep build --stdout`; kein Deployment).
- Vollständiger lokaler Dry-Run: **bestanden, Exit-Code 0**, RunId `adx-535007207dcd49669945`, Commit `809f1f9c915420bf8049c05e3579a068da128853`, `source_dirty=true`, ContentDigest `ea5c8ca4cc7091d7ae5de7cee6ebe11d977cbb9240d7e601a5c0599a5bff424c`.
- Dry-Run-Zählwerte: **11.669 ProjectDocuments**, **7.115 ProjectSymbols**, **105 ProjectCallEdges**, **21 ProjectDataflows**, **13 ProjectBlastRadius**; `files={}`, also kein JSONL-/Volltextexport.
- Live-Deployment/Ingestion/Readback: **nicht ausgeführt**; kein ADX-Cluster wurde durch diese Rolle angelegt.

## 8. Offene Owner-/Coordinator-Aufgaben

1. PKG-154-/PKG-148D-Drift auflösen und disjunkten Deployment-Claim erteilen.
2. SKU/Kosten und Netzwerkzugriff freigeben; für Produktion Private Endpoint/Restricted Access separat planen.
3. Bicep durch autorisierte Infrastruktur deployen und Ausgaben in `config/environments.json` nach tatsächlichem Readback eintragen.
4. Schema und Datenbankrollen durch autorisierten ADX-Admin anwenden.
5. Push mit RunId ausführen, exakte Zählwerte verifizieren und anschließend Blueprint/AST-/Datenkarten gemeinsam aktualisieren.
6. E2/E3 und Full-Loop weiterhin getrennt sign-offen; Projektindex allein ist kein Laufzeit- oder E2-/E3-Nachweis.
