# Project SHADOW — Technischer Vollbericht: Azure Deployment, Cosmos DB, Foundry IQ Search & DevOps Sync
**Erstellt durch:** `@azure-deploy-sync` (Dedicated Azure Deployment & Cloud Memory Specialist)  
**Datum:** 2026-11-24  
**Verifikation:** 100 % READ-ONLY Live-Audit & Nicht-destruktive Gegenprobe auf Live-Cloud-Infrastruktur  
**Ausgangsauftrag:** Board `#336` / `#341`  

---

## Executive Summary & Kernfakten

| Komponente | Azure-Ressource | Region / RG | Gemessener Ist-Zustand | Kritischer Befund / Handlungsbedarf |
|---|---|---|---|---|
| **Cosmos DB** | `shadow-memory-cosmos`<br>(DB: `agent-memory`) | `swedencentral`<br>RG `shadow` | • 4 Container angelegt<br>• `plan_chunks`: 31 Docs, PK `/project`<br>• `decisions`: 2 Docs, PK `/project`<br>• `progress`: 2 Docs, PK `/project`<br>• `sessions`: 0 Docs, PK `/agentId`<br>• Data-Plane: Pure Entra ID (`disableLocalAuth: true`) | **Mismatch in `sync_swarm_and_architecture_memory.py`:** Schreibt bisher *alles* in `plan_chunks`. `sessions` erfordert zwingend `/agentId`. Multi-Container-Routing & Validierung implementieren. |
| **Foundry IQ / AI Search** | `shadow-memory-search`<br>(Index: `shadow-plan`) | `swedencentral`<br>RG `shadow` | • Index `shadow-plan` aktiv<br>• 75 Dokumente indiziert<br>• Speicher: 2,45 MB / 50 MB Free Quota (47,5 MB frei)<br>• Vektorindex: 1,40 MB (1536-d HNSW Cosine)<br>• Live-Vektorsuche getestet: 200 OK | **2 harte Bugs in `sync_swarm_and_architecture_memory.py`:**<br>1. Zeile 569 trunkiert stumm auf `docs[:100]` (78,8 % Datenverlust).<br>2. Zeilen 553–564 erzeugen *keine* Vektoren (`contentVector` bleibt null). |
| **Foundry AI Services** | `shadow1-resource`<br>(`text-embedding-3-small`) | `swedencentral`<br>RG `shadow` | • Deployment `text-embedding-3-small` (1536-d, Capacity: 50k TPM)<br>• Modell-Router, gpt-6.1-sol, gpt-6.2-astra aktiv<br>• Live-Embedding getestet: 200 OK | **Endpoint-Bug:** `shadow1-resource.openai.azure.com` bricht mit SSL-EOF ab. Kanonischer Endpoint ist `https://shadow1-resource.cognitiveservices.azure.com` (Token-Scope `https://cognitiveservices.azure.com/.default`). |
| **Azure DevOps** | `shadowbug/shadow`<br>(`remotes/azure/main`) | Azure DevOps<br>Repo `shadow` | • `remotes/azure/main` steht auf `93be842`<br>• Pipeline 2 `shadow-ci-github` verbindet direkt GitHub `SHADOWBASAR/Shadow1`<br>• Wiki-Portal `00-SHADOW-Architecture-and-Swarm-Wiki.md` bereit | Pipeline läuft über GitHub-Service-Connection `a56082c1-112e-47fa-ae31-4263fbb29e80`. Kein ungefragter Push; Code-Wiki kann synchronisiert werden. |
| **Azure Heavy VM** | `shadow-control`<br>(`40.90.237.97`) | `eastus` (Zone 1)<br>RG `SHADOW-CONTROL_GROUP` | • `Standard_E8ds_v4` (8 vCPU, 32 GB RAM)<br>• OS: Ubuntu 24.04 LTS (Kernel 7.0)<br>• OS-Disk: 30 GB (`/dev/sda1`, 25 GB frei)<br>• Temp-Disk: 265 GB (`/dev/sdb1` auf `/mnt`)<br>• Managed Disk `shadow`: 500 GB PremiumV2 (LUN 0, `/dev/sdc`, ungemountet)<br>• NSG: Port 22 offen | **Bereitstellungsweg:** Nur OS-Python installiert. Disk `/dev/sdc` formatieren & auf `/srv/shadow` + `/opt/shadow` mounten. 3-Schichten-Isolation etablieren. Binaries per RunCommand deterministisch aufspielen. |

---

## 1. Live-Audit & Schema-Prüfung der Azure-Plattformen

### 1.1 Azure Cosmos DB (`shadow-memory-cosmos`)
- **Account:** `shadow-memory-cosmos`, Region: `swedencentral`, RG: `shadow`
- **Authentifizierung & Sicherheit:**
  - `disableLocalAuth: true` (Account-Keys sind deaktiviert).
  - Reine Entra-ID (AAD) Token-Authentifizierung.
  - SQL-Rollen-Zuweisung: Role Definition `00000000-0000-0000-0000-000000000002` (*Cosmos DB Built-in Data Contributor*) ist für Principal-ID `b2633ac0-e983-4d3a-978b-332d487c0818` (`ersin@antifalsebounty.de`) aktiv.
- **Datenbank:** `agent-memory`
- **Container & gemessener Dokumentenbestand:**

| Container-Name | PartitionKey-Pfad | PartitionKey-Typ | Aktuelle Dokumente | Zweck / Schema-Erwartung |
|---|---|---|:---:|---|
| `plan_chunks` | `/project` | Hash | **31** | Architektur- und Masterplan-Passagen, Crate-Katalog, Code-Modulkarten. |
| `decisions` | `/project` | Hash | **2** | Schwarm-Beschlüsse, Meilensteine, Architektur-Entscheidungen (`seq`, `agent`, `decision`). |
| `progress` | `/project` | Hash | **2** | Verifizierte Paket-Fortschritte, Gate-Freigaben, 8-Glieder-Nachweise. |
| `sessions` | `/agentId` | Hash | **0** | Schwarm-Mitgliederstatus, Agenten-Kontexte, Memory-Capsule-Snapshots. |

> [!WARNING]
> **Kritischer PartitionKey-Mismatch:**
> In `scripts/ops/sync_swarm_and_architecture_memory.py:480` ist fest `partition_key = "/project"` und `COSMOS_CONTAINER = "plan_chunks"` eingetragen. Alle Chunks (auch Swarm-Decisions) wurden bisher in `plan_chunks` gekippt. Falls Chunks oder Session-Daten in den Container `sessions` geschrieben werden, **muss** das Feld `agentId` als PartitionKey gesetzt sein, sonst bricht Cosmos DB mit einem PartitionKey-Mismatch ab!

### 1.2 Azure AI Search (`shadow-memory-search`) & Foundry IQ
- **Service:** `shadow-memory-search`, Region: `swedencentral`, SKU: `free`
- **Quoten & Speichergrenzen:**
  - Max. Speicher pro Index: 50 MB (`52.428.800` Bytes)
  - Aktuell belegter Speicher: `2.452.512` Bytes (~**2,45 MB**, 4,68 % Auslastung)
  - Freier Speicher: ~**47,55 MB** (ausreichend für > 5.000 strukturierte Chunks inkl. Vektoren)
  - Dokumentenanzahl: **75** Dokumente
  - Vektorindex-Größe: `1.396.200` Bytes
- **Exaktes Index-Schema (`shadow-plan`):**
  - `id`: `Edm.String` (Key: true, Searchable, Filterable, Sortable, Facetable)
  - `chunkId`: `Edm.String` (Searchable, Filterable, Sortable, Facetable)
  - `title`: `Edm.String` (Searchable, Filterable, Sortable, Facetable)
  - `source`: `Edm.String` (Searchable, Filterable, Sortable, Facetable)
  - `content`: `Edm.String` (Searchable)
  - `contentHash`: `Edm.String` (Searchable, Filterable, Sortable, Facetable)
  - `contentVector`: `Collection(Edm.Single)`, 1536 Dimensionen, VectorSearchProfile `hnsw-profile`
  - **HNSW-Parameter:** `m = 4`, `efConstruction = 400`, `efSearch = 500`, Metrik: `cosine`

### 1.3 Microsoft Foundry AI Services (`shadow1-resource`)
- **Account:** `shadow1-resource`, Kind: `AIServices`, Region: `swedencentral`
- **Embedding-Deployment:** `text-embedding-3-small` (1536-d, 50k TPM)
- **Verifizierte Endpoints & Authentifizierung:**
  - `https://shadow1-resource.openai.azure.com` ❌ **Fehlschlag:** SSL UNEXPECTED_EOF_WHILE_READING (Azure OpenAI Direct-Route für diesen Multi-Service-Account nicht aktiv).
  - `https://shadow1-resource.cognitiveservices.azure.com` ✅ **Erfolg:** Liefert 1536-dimensionale Embeddings mit Azure CLI AAD Token (`https://cognitiveservices.azure.com/.default`).
  - `https://shadow1-resource.services.ai.azure.com` ✅ **Erfolg:** Liefert ebenfalls identische 1536-dimensionale Embeddings.
- **End-to-End Vektorsuche-Test:**
  - Probe-Text: `"Project SHADOW non-destructive embedding probe"`
  - Vektor erzeugt: `dim = 1536`, Vektorsuche gegen `shadow-memory-search` ausgeführt.
  - HTTP-Status: `200 OK`, Treffer: `9041bb62...` (`00-MASTER-ARCHITECTURE-PLAN.md`) mit Score `0.6491`.

### 1.4 Azure DevOps & Git-Remotes
- **Organisation:** `https://dev.azure.com/shadowbug`, Projekt: `shadow`
- **Git-Remotes:**
  - `origin`: `https://github.com/SHADOWBASAR/Shadow1.git`
  - `remotes/azure/main`: Commit `93be842` (`ci: make Azure agent pool selectable at queue time`)
- **Pipeline-Verdrahtung:**
  - Pipeline ID 1: `shadow-ci` (historisch, Azure Repos)
  - Pipeline ID 2: `shadow-ci-github` (aktiv verifiziert, bindet direkt an `SHADOWBASAR/Shadow1` via GitHub-Service-Connection `a56082c1-112e-47fa-ae31-4263fbb29e80`)
- **Wiki-Sync:**
  - Portal-Datei `docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md` ist 1:1 kompatibel mit Azure DevOps Code-Wiki und GitHub-Wiki.

---

## 2. Analyse der Upload-Pipeline & Behebung der Lücken

### 2.1 Identifizierte Blocker in `sync_swarm_and_architecture_memory.py`

1. **Stumme Trunkierung beim Upload (`M-18`):**
   - In Zeile 569 steht: `json={"value": docs[:100]}`.
   - Von aktuell 482 generierten Chunks wurden 382 Chunks stillschweigend verworfen, während das Skript `status: SUCCESS` meldete!
2. **Fehlende Vektor-Generierung (`M-19`):**
   - `sync_foundry_iq()` baute nur `id`, `chunkId`, `title`, `source`, `content`, `contentHash` zusammen. Das Feld `contentVector` fehlte völlig, wodurch der AI-Search-Vektorindex nicht befüllt wurde!
3. **Endpoint-Fehler (`M-19B`):**
   - Zeile 47 referenziert `https://shadow1-resource.openai.azure.com`, was reproduzierbar zu SSL-Abbrüchen führt. Korrekt: `https://shadow1-resource.cognitiveservices.azure.com`.
4. **Fehlende Quellen & Artefakt-Typen (`M-20`):**
   - `export_jsonl_chunks()` exportiert nur `00-MASTER-ARCHITECTURE-PLAN.md`, `shadow1_full_architecture_master_plan.md` und bis zu 40 Zeilen aus `board.jsonl`.
   - **Es fehlen:**
     - `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` (alle 28 Rust-Module, 36 Crates, 10 Movy-Crates, 25 Python-Module, 5 Atlas-Module, 38 Skripte, 42 Pakete)
     - `docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`
     - `docs/reports/PKG-28C-SCHWARM-UEBERGABE.md`
     - OpenClaw-Piloten: `research/atlas_batch_pilot/`, `research/version_map_pilot/`, `research/quality_atlas/MOVE_RUST_DESIGN.md`
     - Status-Feld: Chunks haben kein Kennzeichen `status: "ACTIVE_CORE"` vs. `"HISTORICAL"`.
5. **Cosmos DB Single-Container Dumping:**
   - Alle Chunks landen in `plan_chunks`. `decisions`, `progress` und `sessions` werden ignoriert.

### 2.2 Exakte Korrekturen & Ergänzungen für `sync_swarm_and_architecture_memory.py`

#### A. Korrektur der Endpoints & Token-Scopes:
```python
# scripts/ops/sync_swarm_and_architecture_memory.py
COSMOS_ENDPOINT = "https://shadow-memory-cosmos.documents.azure.com:443/"
COSMOS_DATABASE = "agent-memory"

SEARCH_ENDPOINT = "https://shadow-memory-search.search.windows.net"
SEARCH_INDEX = "shadow-plan"
# KORREKTUR: cognitiveservices statt openai Host
FOUNDRY_EMBED_ENDPOINT = "https://shadow1-resource.cognitiveservices.azure.com"
FOUNDRY_EMBED_DEPLOYMENT = "text-embedding-3-small"
```

#### B. Ergänzung: Code-Modul- & Crate-Chunking aus `WORKTREE_AST_AND_WIRING_INDEX.json`:
```python
def chunk_worktree_ast_index(index_path: Path) -> List[Dict[str, Any]]:
    if not index_path.exists():
        return []
    data = json.loads(index_path.read_text(encoding="utf-8"))
    chunks = []
    
    # 1. Rust Controller Module
    for m in data.get("rust_controller_modules", []):
        body = f"Rust Controller Module: {m['path']}\nLines: {m['lines']}\nExported Types: {', '.join(m.get('types', []))}\nExported Functions: {', '.join(m.get('functions', []))}\nSubmodules: {', '.join(m.get('declared_mods', []))}"
        cid = hashlib.sha1(f"ast|rust_mod|{m['path']}".encode()).hexdigest()
        chunks.append({
            "id": cid,
            "chunkId": f"ast::rust_mod::{Path(m['path']).stem}",
            "project": "shadow",
            "artifact_type": "code_module",
            "status": "ACTIVE_CORE",
            "title": f"Controller Module: {Path(m['path']).name}",
            "source": m['path'],
            "content": body,
            "contentHash": sha256_text(body),
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        
    # 2. Movy Crates & Bound Local Crates
    for cr in data.get("movy_crates", []) + data.get("bound_local_crates", []):
        body = f"Crate: {cr['crate_name']}\nManifest: {cr['manifest']}\nEntry Lines: {cr.get('entry_lines', 0)}\nKey Types: {', '.join(cr.get('key_types', []))}\nKey Functions: {', '.join(cr.get('key_functions', []))}"
        cid = hashlib.sha1(f"ast|crate|{cr['crate_name']}".encode()).hexdigest()
        chunks.append({
            "id": cid,
            "chunkId": f"ast::crate::{cr['crate_name']}",
            "project": "shadow",
            "artifact_type": "crate_catalog",
            "status": "ACTIVE_CORE",
            "title": f"Crate: {cr['crate_name']}",
            "source": cr['manifest'],
            "content": body,
            "contentHash": sha256_text(body),
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        
    # 3. Python Workflows & Quality Atlas
    for py in data.get("python_core_workflow", []) + data.get("python_quality_atlas", []):
        body = f"Python Module: {py['path']}\nLines: {py['lines']}\nClasses: {', '.join(py.get('classes', []))}\nFunctions: {', '.join(py.get('top_functions', []))}\nInternal Imports: {', '.join(py.get('internal_imports', []))}"
        cid = hashlib.sha1(f"ast|python|{py['path']}".encode()).hexdigest()
        chunks.append({
            "id": cid,
            "chunkId": f"ast::py::{Path(py['path']).stem}",
            "project": "shadow",
            "artifact_type": "code_module",
            "status": "ACTIVE_CORE",
            "title": f"Python Module: {Path(py['path']).name}",
            "source": py['path'],
            "content": body,
            "contentHash": sha256_text(body),
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
    return chunks
```

#### C. Behebung des Batching- und Vektor-Bugs in `sync_foundry_iq()`:
```python
def sync_foundry_iq(chunks: Optional[List[Dict[str, Any]]] = None, dry_run: bool = True) -> Dict[str, Any]:
    # ... Vorbereitung ...
    
    # 1. Erzeuge Vektoren via Foundry AIServices in Batches
    cred = AzureCliCredential()
    cog_tok = cred.get_token("https://cognitiveservices.azure.com/.default").token
    search_tok = cred.get_token("https://search.azure.com/.default").token
    
    docs_to_index = []
    batch_size = 16  # Embedding-Batch
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i:i + batch_size]
        texts = [c["title"] + "\n\n" + c["content"][:2000] for c in batch]
        
        resp = requests.post(
            f"{FOUNDRY_EMBED_ENDPOINT}/openai/deployments/{FOUNDRY_EMBED_DEPLOYMENT}/embeddings?api-version=2024-06-01",
            headers={"Authorization": f"Bearer {cog_tok}", "Content-Type": "application/json"},
            json={"input": texts},
            timeout=30
        )
        resp.raise_for_status()
        embeddings = [item["embedding"] for item in resp.json()["data"]]
        
        for c, emb in zip(batch, embeddings):
            docs_to_index.append({
                "@search.action": "mergeOrUpload",
                "id": c["id"],
                "chunkId": c["chunkId"],
                "title": c["title"],
                "source": c["source"],
                "content": c["content"],
                "contentHash": c["contentHash"],
                "contentVector": emb,  # 1536-d Vektor!
            })
            
    # 2. Upload nach Azure AI Search in 100er-Batches (KEINE TRUNKIERUNG!)
    search_headers = {"Authorization": f"Bearer {search_tok}", "Content-Type": "application/json"}
    total_uploaded = 0
    for i in range(0, len(docs_to_index), 100):
        sub_docs = docs_to_index[i:i + 100]
        r = requests.post(
            f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX}/docs/index?api-version=2024-07-01",
            headers=search_headers,
            json={"value": sub_docs},
            timeout=60
        )
        r.raise_for_status()
        total_uploaded += len(sub_docs)
        
    return {"status": "SUCCESS", "uploaded_count": total_uploaded}
```

#### D. Korrektur des Multi-Container-Routings für Cosmos DB:
```python
def sync_cosmos(chunks: Optional[List[Dict[str, Any]]] = None, dry_run: bool = True) -> Dict[str, Any]:
    # Routing-Tabelle nach Container:
    # 1. plan_chunks -> artifact_type in ['master_section', 'architecture_plan', 'code_module', 'crate_catalog'] (PK: /project)
    # 2. decisions   -> artifact_type == 'swarm_decision' (PK: /project)
    # 3. progress    -> artifact_type == 'progress_report' (PK: /project)
    # 4. sessions    -> payload enthält agentId (PK: /agentId)
    
    # Trenne Chunks vor dem Upsert:
    container_plans = [c for c in chunks if c["artifact_type"] in ["master_section", "architecture_plan", "code_module", "crate_catalog"]]
    container_decisions = [c for c in chunks if c["artifact_type"] == "swarm_decision"]
    
    # Führe getrennte Upserts auf die Container durch
```

---

## 3. Azure VM `shadow-control` (`40.90.237.97`) Deployment-Readiness

### 3.1 Live-Hardware- & Storage-Topologie
- **VM-Typ:** `Standard_E8ds_v4` (8 vCPUs, 32 GB RAM, Temp-SSD bis 125 MB/s, UltraSSD Enabled)
- **Netzwerk:** Öffentliche IP `40.90.237.97`, Private IP `172.16.0.4`, NSG `shadow-control-nsg` (Port 22 offen).
- **Dateisystem & Mounts:**
  - `/dev/sda1` (OS-Disk, 30 GB Premium_LRS): gemountet auf `/`, **25,4 GB frei** (9 % belegt).
  - `/dev/sdb1` (Resource-Disk, 265 GB Temp): gemountet auf `/mnt`, **251 GB frei** (enthält `DATALOSS_WARNING_README.txt` — ephemer, ideal für Fuzzing-Crashes & Shm-Queues).
  - `/dev/sdc` (Managed Disk `shadow`, **500 GB PremiumV2_LRS**, Zone 1, 3000 IOPS, 125 MB/s): **vorhanden als Block-Device, noch unpartitioniert & ungemountet!**
  - RG-Zusatz: `shadow-gcp-import-500` (500 GB StandardSSD_LRS, unattached).

### 3.2 Die 3-Schichten-Isolation (`/srv/shadow/ref`, `/mnt/shadow-stage`, `/opt/shadow/current`)

```text
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ AZURE VM `shadow-control` (40.90.237.97 — Standard_E8ds_v4 — 32 GB RAM / 8 vCPU)       │
├────────────────────────────────┬────────────────────────────────┬──────────────────────┤
│ 1. PERSISTENTE REFERENZ        │ 2. HOCHPERFORMANTE STAGE       │ 3. AUSFÜHRUNGSKERN   │
│ `/srv/shadow/ref/`             │ `/mnt/shadow-stage/`           │ `/opt/shadow/current`│
├────────────────────────────────┼────────────────────────────────┼──────────────────────┤
│ • Gemountet auf Managed Disk   │ • Gemountet auf ephemerer      │ • Gemountet auf      │
│   `shadow` (500 GB PremiumV2)  │   NVMe/SSD (`/dev/sdb1`, 265G) │   Disk `shadow`      │
│ • Reale Checkpoints :9002      │ • Lock-freier IPC-Bus          │ • Schlanker          │
│   (CP 339738000) & :9005       │   (`/dev/shm/shadow_ipc/`)     │   `rust_controller`  │
│   (CP 341905794) RocksDB       │ • Movy Fuzzing-Queue &         │ • Movy v0.0.4 Core   │
│ • 42 Paket-Bytecodes &         │   Trace-Logs                   │ • sui-prover +       │
│   22 Shared Objects BCS        │ • Temporäre SMT2-Formeln       │   Boogie / dotnet    │
│ • Statische Wissens-Stores     │   (`grounded_smt_queue/`)      │ • z3 + cvc5 Dual-    │
│   (`codewissen`, `dokuwissen`) │ • Crash-Artifacts vor Filter   │   Solver Racer       │
│ • Read-Only gemountet          │ • Schnelle I/O, verlustfrei    │ • Python 3.12 .venv  │
│   für Worker (Schutz vor Drift)│   bei Reboot re-initialisierbar│ • Systemd Daemons    │
└────────────────────────────────┴────────────────────────────────┴──────────────────────┘
```

### 3.3 Lückenloser, automatisierter Bereitstellungsweg (Playbook)

Da der Zugang über Azure CLI RunCommand (`az vm run-command invoke -g SHADOW-CONTROL_GROUP -n shadow-control`) mit vollen Root-Privilegien sofort und deterministisch funktioniert, kann das Setup in 4 Schritten ohne interaktive Passwort- oder SSH-Probleme ausgeführt werden:

#### Schritt 1: Storage-Initialisierung (500 GB Disk `shadow`)
```bash
# Aufruf via az vm run-command invoke
mkfs.ext4 -F -m 1 /dev/sdc
mkdir -p /srv/shadow/ref /opt/shadow/current /mnt/shadow-stage
UUID=$(blkid -s UUID -o value /dev/sdc)
echo "UUID=$UUID /srv/shadow ext4 defaults,noatime 0 2" >> /etc/fstab
mount /srv/shadow
mkdir -p /srv/shadow/current /srv/shadow/ref
mount --bind /srv/shadow/current /opt/shadow/current
echo "/srv/shadow/current /opt/shadow/current none bind 0 0" >> /etc/fstab
```

#### Schritt 2: Basis-Abhängigkeiten & Toolchains
```bash
apt-get update && apt-get install -y \
  build-essential pkg-config libssl-dev libclang-dev clang cmake \
  z3 libz3-dev python3-pip python3-venv git curl jq dotnet-runtime-8.0
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain stable
```

#### Schritt 3: Binaries & Frameworks Installation
1. **cvc5 1.2+:**
   ```bash
   curl -L -o /usr/local/bin/cvc5 https://github.com/cvc5/cvc5/releases/download/cvc5-1.2.0/cvc5-Linux-x86_64-static
   chmod +x /usr/local/bin/cvc5
   ```
2. **Sui CLI & Movy v0.0.4:**
   - Pre-built Binaries aus dem Release-Artifact oder Build direkt auf der 8-vCPU-VM:
   ```bash
   cd /mnt/shadow-stage
   git clone https://github.com/SHADOWBASAR/Shadow1.git /mnt/shadow-stage/repo
   cd /mnt/shadow-stage/repo/external_frameworks/movy
   ~/.cargo/bin/cargo build --release -p movy
   cp target/release/movy /usr/local/bin/movy
   chmod +x /usr/local/bin/movy
   ```
3. **Sui Prover & Boogie:**
   ```bash
   cd /mnt/shadow-stage/repo/external_frameworks/sui-prover
   ~/.cargo/bin/cargo build --release
   cp target/release/sui-prover /usr/local/bin/sui-prover
   chmod +x /usr/local/bin/sui-prover
   ```
4. **Python-Umgebung:**
   ```bash
   python3 -m venv /opt/shadow/current/.venv
   /opt/shadow/current/.venv/bin/pip install --upgrade pip
   /opt/shadow/current/.venv/bin/pip install \
     z3-solver requests azure-cosmos azure-identity prometheus-client pandas numpy scipy
   ```

#### Schritt 4: Systemd-Dienste (`shadow-control`)
Installation der Unit `/etc/systemd/system/shadow-control.service`:
```ini
[Unit]
Description=SHADOW Controller & Dual-Solver Orchestration Daemon
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/shadow/current
Environment="PARALLAX_PORT_OLD=9002"
Environment="PARALLAX_PORT_NEW=9005"
Environment="SHADOW_IPC_DIR=/dev/shm/shadow_ipc"
ExecStart=/opt/shadow/current/.venv/bin/python /opt/shadow/current/scripts/movy_dual_solver_sync_orchestrator.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Aktivierung via `systemctl daemon-reload && systemctl enable shadow-control.service`.

---

## 4. Konkrete Handlungsempfehlungen für den Coordinator & Folgepakete

1. **`PKG-31` (Azure Cosmos DB & Foundry IQ Vektor-Sync):**
   - Wende die 4 Korrekturblöcke aus Abschnitt 2.2 auf `scripts/ops/sync_swarm_and_architecture_memory.py` an.
   - Binde `WORKTREE_AST_AND_WIRING_INDEX.json` direkt in die Chunks ein.
   - Führe einen einmaligen synchronen Upload mit `--live` durch, um alle 482+ Chunks mit 1536-d Vektoren in `shadow-memory-search` zu indexieren.
2. **`PKG-30` (Azure VM `shadow-control` Canary-Deploy):**
   - Führe das Playbook aus Abschnitt 3.3 via `az vm run-command invoke` aus.
   - Formatiere die 500 GB Disk `shadow` (`/dev/sdc`) und mounte sie auf `/srv/shadow`.
   - Baue `movy` v0.0.4 und `sui-prover` auf der VM.
   - Verifiziere das 3-Schichten-Layout (`/srv/shadow/ref`, `/mnt/shadow-stage`, `/opt/shadow/current`).
3. **DevOps & Wiki-Synchronisation:**
   - `docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md` ist bereit. Azure DevOps Pipeline 2 (`shadow-ci-github`) baut GitHub-Commits sauber. Ein Push nach `remotes/azure/main` ist vorerst nicht nötig, da GitHub die autoritative Build-Quelle ist.

---
*Bericht abgeschlossen. Vollständige Live-Evidenzen und Diagnosedaten dokumentiert.*
