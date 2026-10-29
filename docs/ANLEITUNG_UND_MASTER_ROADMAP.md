# ANLEITUNG & MASTER-ROADMAP: ARTEFAKTE, PRÜFUNG DER ALTEN SCHEMAS & DEEP FORSCHUNG

> **Status:** 2026-10-22  
> **Ziel-Projekt:** `C:\Users\User\Desktop\Shadow1`  
> **Transkript-Archiv:** [`COMPLETE_CONVERSATION_HISTORY.md`](./COMPLETE_CONVERSATION_HISTORY.md) (179 KB, 100% aller Chat-Schritte)  
> **Voll-Backup aller Brain-Logs & Tasks:** [`FULL_CHAT_AND_BRAIN_BACKUP/`](./FULL_CHAT_AND_BRAIN_BACKUP)

---

## 1. Übersicht aller erstellten Architektur-, Konfigurations- & Gedächtnisdateien

Alle diese Dateien liegen **dauerhaft und unzerstörbar auf deiner Festplatte in `Shadow1`** und sind zusätzlich nach **Google Cloud (`shadow-511912`, `europe-west3`)** repliziert:

| Datei / Pfad | Zweck & Inhalt | Wo gesichert? |
| :--- | :--- | :--- |
| [`00-MASTER-ARCHITECTURE-PLAN.md`](../00-MASTER-ARCHITECTURE-PLAN.md) | Die verbindliche 9-Layer Gesamtarchitektur, 4 synchronisierte Karten, Hardware-Grenzen (Laptop 16GB vs. Jetson 8GB vs. GCP/Azure), Orakel-Löcher. | Lokal + `gs://shadow-511912-asi-arch-artifacts/architecture/` |
| [`AGENTS.md`](../AGENTS.md) | Verbindliche Direktive für jeden Agenten (Claude, OpenClaw, ADK, Codex), der in diesem Ordner startet. | Lokal + `gs://shadow-511912-asi-arch-artifacts/architecture/` |
| [`SWARM_ZERO_SHOT_BOOTSTRAP.md`](../SWARM_ZERO_SHOT_BOOTSTRAP.md) | Komplettes Onboarding-Dokument. Erlaubt jedem neuen Modell (Claude, GPT, Sol) in 1 Schritt 100% Kontext zu laden. | Lokal + `gs://shadow-511912-asi-arch-artifacts/bootstrap/` |
| [`cloud_platform/UNIVERSAL_SWARM_REGISTRY.json`](../cloud_platform/UNIVERSAL_SWARM_REGISTRY.json) | 49.8 KB maschinenlesbares Register aller 9 Layer, 30 Klassen, 96 Tier-1 Tripel, 7 Frameworks, 4 Gedächtnisebenen. | Lokal + BigQuery `swarm_system_registry` + GCS |
| [`cloud_platform/bigquery_dual_graph_schema.sql`](../cloud_platform/bigquery_dual_graph_schema.sql) | DDL für BigQuery Property Graph (`shadow_dual_graph`) und die 5 Kerntabellen. | Lokal + Live in BigQuery `shadow-511912.shadow_asi_arch` |
| [`cloud_platform/adk_openclaw_swarm_config.yaml`](../cloud_platform/adk_openclaw_swarm_config.yaml) | Konfiguration für OpenClaw & Google ADK mit 8 Rollen und Multi-Cloud-Routing. | Lokal + GCS |
| [`cloud_platform/Dockerfile.heavy_sui_worker`](../cloud_platform/Dockerfile.heavy_sui_worker) | Container für Cloud Run / Cloud Build für Belobog, Move Prover, Z3/cvc5 und `sui-fork`. | Lokal + Artifact Registry `shadow-workers` |
| [`docs/COMPLETE_CONVERSATION_HISTORY.md`](./COMPLETE_CONVERSATION_HISTORY.md) | Vollständiger, lesbarer Verlauf dieser gesamten Unterhaltung mit allen Code-Snippets, Argumenten und Plänen. | Lokal |

---

## 2. Anleitung: Was uns noch fehlt & was als Nächstes geprüft werden MUSS

Obwohl die Architektur, die Cloud-Speicher und die 25 Unit-Tests stehen, müssen folgende 5 Schritte als Nächstes abgearbeitet werden:

### Schritt A: Überprüfung der alten MD- & JSON-Dateien in `Shadow1`
1. In `C:\Users\User\Desktop\Shadow1\schemas\` liegen alte Schemas (`audit-run.schema.json`, `candidate-finding.schema.json`, etc.). Diese müssen mit den neuen 4D-Feldern (Kanal, Tripel-Tier, 10 Akkumulationsmetriken) synchronisiert werden.
2. In `C:\Users\User\Desktop\Shadow1\data\knowledge\seed\` liegen 12 JSON-Dateien. Sie müssen durch neue Domänen-Seeds für **Cetus (Q64.64 Shift & CLMM-Rundung)**, **Suilend/Scallop (Lending/Obligation-State)**, **DeepBook v3 (Flash-Loans)** und **Pyth/Switchboard (Confidence/Lag)** erweitert werden.

### Schritt B: Deep Research über Vertex AI Search & Azure Model Router
Da wir jetzt **Google AI Search (`shadow-sui-knowledge-store`)** und **Azure Model Router (`500.000 TPM`, routing zu `gpt-6-astra` & `gpt-5.6-terra`)** angebunden haben, muss der Schwarm autonom folgende Forschungsfragen beantworten:
1. **Re-Extraktion aller PDFs aus `ARCHITWEKTURIDEEN`**: Die PDFs wurden als Rohtext extrahiert. Wir lassen nun `dispatch_cloud_worker_and_search` (über den Azure Model Router oder Vertex Gemini Pro) gezielt nach übersehenen mathematischen Formeln, Move-Bytecode-Tricks und Speicher-Konzepten scannen.
2. **KùzuDB vs. Memgraph/Neo4j Performance-Validierung**: Ein Benchmark-Skript ausführen, das den Speicherverbrauch (RAM) und die Multi-Hop-Traversierung auf 100.000 synthetischen Sui-Objekt-Knoten misst.
3. **Dataproc Serverless Spark Job**: Ein PySpark-Skript vorbereiten, das auf `shadow-511912` historische Sui-Checkpoints nach wiederholten Micro-Drains aggregiert.

### Schritt C: Offloading schwerer Frameworks in Cloud-Container
1. `sui move prove` und `Belobog` dürfen niemals lokal 32 GB RAM belegen.
2. Mittels `cloudbuild_heavy_frameworks.yaml` wird das Image in Google Cloud Artifact Registry (`shadow-workers`) gebaut und als Cloud Run Job ausgeführt.

---

## 3. Wie du jetzt in Antigravity mit 100% freiem Claude/GPT-Kontingent arbeitest

1. Klicke in Antigravity auf **File -> Open Folder** und öffne:
   `C:\Users\User\Desktop\Shadow1`
2. Öffne einen neuen Chat.
3. Wähle im Dropdown oben **Claude 3.7 Sonnet** oder **GPT-4o / o1** (dein Kontingent steht bei 100%).
4. Schreibe ihm einfach:
   > *"Lies `AGENTS.md` und `SWARM_ZERO_SHOT_BOOTSTRAP.md`, prüfe `docs/ANLEITUNG_UND_MASTER_ROADMAP.md` und führe `get_swarm_bootstrap_and_4d_matrix` aus."*
5. Claude oder GPT übernimmt sofort nahtlos die Rolle als Ausführer, nutzt das MCP-Tool `dispatch_cloud_worker_and_search` (über deinen Azure Model Router und Google Vertex), und dein Argon-Konto bleibt geschont!
