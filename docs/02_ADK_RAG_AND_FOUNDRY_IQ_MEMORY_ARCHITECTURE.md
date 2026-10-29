# Persistente Memory- & RAG-Architektur: Google ADK & Azure Foundry IQ
**Projekt SHADOW (shadow-9cd16 / shadow-511912)**  
**Version:** 1.0 (2026-10-29)  
**Komponenten:** Google ADK `VertexAiRagMemoryService`, Vertex Context Cache, Azure Foundry IQ & Cosmos DB Memory Store  
**Zielsetzung:** Zero-Relearning Garantie & 85% Token-Einsparung über alle Agenten-Sitzungen

---

## 1. Das Problem: Kontextverlust & Re-Prompting-Overhead

In komplexen Multi-Agenten-Systemen wie Project SHADOW verbrauchen wiederholte System-Prompts, vollständige Architekturpläne, AST-Worktrees und Framework-Dokumentationen Millionen redundanter Token. Wenn Agenten nach jedem Neustart ihren Zustand vergessen:
1. Steigen die API-Kosten exponentiell.
2. Entstehen Halluzinationen und widersprüchliche Invarianzprüfungen.
3. Werden bereits untersuchte Transaktionspfade mehrfach analysiert.

### Die Lösung: Zweistufige Persistente Memory-Architektur

```mermaid
flowchart TD
    subgraph AgentLayer["Agent Execution Layer"]
        Antigravity["Antigravity IDE (Argon / Gemini 3.1 Pro)"]
        ADKSwarm["Google ADK Swarm Microservices"]
        FoundryAgents["Azure Foundry Agent Service (GPT-6.1 Sol / Astra)"]
    end

    subgraph GoogleMemory["Google Cloud Memory Fabric (shadow-9cd16)"]
        ContextCache["Vertex AI Context Cache (shadow-4map-context)
32k+ Tokens / TTL 3600s / 0-Token Cost"]
        ADKRag["VertexAiRagMemoryService (RagCorpus)
Automatischer Session-Transcript Vector Store"]
        BigQueryGraph["BigQuery Property Graph (shadow_asi_arch)
Canonical 12-Node Truth"]
    end

    subgraph AzureMemory["Azure AI Foundry Memory Fabric (Subscription gmx.de)"]
        FoundryIQ["Foundry IQ Knowledge Base (sui-move-security)
Azure AI Search S1 (Central US)"]
        AgentMemory["Agent Memory Store (Azure Cosmos DB ers)
Sweden Central / Vector Indexing / Scoped Context"]
        FoundryVector["File Search Vector Store
Up to 10k Files / Semantic Rerank"]
    end

    Antigravity --> ContextCache
    ADKSwarm --> ADKRag
    FoundryAgents --> FoundryIQ
    FoundryAgents --> AgentMemory
    ADKSwarm <--> BigQueryGraph
    FoundryIQ <--> AgentMemory
```

---

## 2. Google ADK Memory & Vertex AI Context Caching

### 2.1 Vertex AI Context Caching (`shadow-4map-context`)
Für statische, hochvolumige Architekturzustände nutzt Project SHADOW das native **Vertex AI Context Caching**. Anstatt bei jedem LLM-Call den 45.000-Token-Kontext neu zu senden, wird ein serverseitiger Cache referenziert.

- **Konfiguration (`sui_audit_workflow/gcp_cloud_bridge.py`)**:
  - `min_token_threshold`: 32.768 Tokens
  - `ttl_seconds`: 3.600 Sekunden (1 Stunde, auto-refresh)
  - `cached_contents`:
    1. `00-NAVIGATION-HUB.md` & `WORKTREE_INDEX.json`
    2. Die 4 Karten (Program Map, State Map, Economic Map NAVI Prime, Causal Map)
    3. Triplet Prioritization Matrix & 54-Pattern Elite Domain Catalog
    4. Defensive Invariant Rules
  - **Kostenersparnis**: Reduziert Input-Token-Kosten für wiederholte Anfragen um bis zu **85%**.

### 2.2 `VertexAiRagMemoryService` im Google ADK
Im `google-adk` Framework (Version 2.13.0) wird persistentes Episodengedächtnis über den `VertexAiRagMemoryService` realisiert:

```python
from google.adk.memory import VertexAiRagMemoryService
from google.adk.core import Agent

# Initialisierung des persistenten Cloud-RAG Memory
rag_memory = VertexAiRagMemoryService(
    rag_corpus="projects/shadow-9cd16/locations/europe-west3/ragCorpora/shadow-sui-audit-corpus",
    similarity_top_k=5,
    vector_distance_threshold=0.6,
)

# Registrierung am ADK Agenten
agent = Agent(
    name="ChiefScientistArgon",
    memory_service=rag_memory,
    tools=[...]
)
```

**Wie das Gedächtnis funktioniert**:
1. **Nach jeder Session**: `add_session_to_memory(session)` kompiliert die abgeschlossene Konversation, validierte Invarianten und Tool-Outputs in ein strukturiertes Dokument und lädt es direkt in den Vertex `RagCorpus` hoch.
2. **Bei neuen Aufgaben**: `search_memory(request)` führt vor der Prompt-Generierung eine semantische Vektorsuche im Corpus durch und injiziert nur relevante frühere Erkenntnisse.

---

## 3. Azure AI Foundry IQ & Foundry Agent Memory

In Azure AI Foundry (`ersi-resource/ersi`) werden Unternehmenswissen (RAG) und sitzungsübergreifendes Benutzer-/Agentengedächtnis (Memory) architektonisch sauber getrennt.

### 3.1 Foundry IQ Knowledge Base (`sui-move-security`)
- **Backing Service**: Azure AI Search `12333` (Standard S1, Central US).
- **Index**: `sui-defensive-index`.
- **Datenquelle**: Azure Cosmos DB `ers` (Serverless, Sweden Central) via verifizierter Indexer-Pipeline (`sui-cosmos-defensive-indexer`).
- **Gating**: Nur der MCP-Tool-Aufruf `knowledge_base_retrieve` ist für Agenten freigegeben. Schreib- und Löschoperationen sind streng gesperrt.

### 3.2 Agent Memory Store (Langzeit-Faktenspeicher)
- **Technologie**: Cosmos DB Vector Store gekoppelt mit dem Foundry Agent Service.
- **Funktionsweise**:
  - Asynchroner Fact-Extraction-Worker scannt Konversationen nach verifizierten Entdeckungen (z.B. "Cetus Pool 0x123 hat Tick-Spacing 2").
  - Filtert Fakten über Konfidenz-Thresholds (`min_confidence: 0.85`).
  - Speichert Entitäten mit dem Deduplizierungs-Schlüssel:
    $$\text{Deduplication Key} = \text{SHA-256}(\text{normalized\_ast\_topology} + \text{invariant\_id} + \text{package\_version})$$
  - Zukünftige Agenten-Runs in Azure greifen transparent auf diese Fakten zu, ohne dass der Benutzer sie erneut eingeben muss.

---

## 4. Ingestion-Pipeline: Worktree & AST in die RAG-Stores synchronisieren

Um `WORKTREE_INDEX.json`, `00-NAVIGATION-HUB.md` und die Module synchron zu halten, existiert das Skript `cloud_platform/bulk_corpus_bigquery_and_vertex_ingest.py`.

### Automatische Ausführung & Sync-Befehle
```powershell
# 1. Lokale Dokumente & Worktree in Vertex AI Search & BigQuery injizieren
& "C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe" `
  C:\Users\User\Desktop\Shadow1\cloud_platform\bulk_corpus_bigquery_and_vertex_ingest.py `
  --sync-all --project shadow-9cd16

# 2. Azure Cosmos DB Defensive Knowledge spiegeln
& "C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe" `
  C:\Users\User\Desktop\Shadow1\cloud_platform\multi_layer_bigquery_cosmos_sync.py `
  --direction bq_to_cosmos
```

---

## 5. Leitfaden für Antigravity IDE & Subagenten

Wenn ein Agent ein neues Problem löst, muss er folgende Memory-Regeln befolgen:
1. **Tier 1 (Lokal 0 Token)**: Prüfe immer zuerst Kùzu / Sophia III SQLite auf bestehende Trajektorien.
2. **Tier 2 (Cloud Cache)**: Nutze den Vertex Context Cache `shadow-4map-context` statt den Masterplan neu im Prompt zu übergeben.
3. **Tier 3 (Foundry IQ / Vertex RAG)**: Verwende `knowledge_base_retrieve` für gezielte Fragen zu spezifischen Move-Audit-Befunden.
4. **Schreib-Disziplin**: Nur formal verifizierte oder per Second-Framework bestätigte Ergebnisse dürfen in den persistenten Speicher geschrieben werden.
