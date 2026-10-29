# Workspace Rule: 00-shadow-workspace-brain
**Project SHADOW — Sui Move Autonomous Formal Verification & Bug Bounty Engine**  
**GCP Context:** `shadow-9cd16` (Primary) / `shadow-511912` (Fallback) | **Azure Context:** `056f0c00-cda9-4805-8226-ac436a76af0c` (`ersi-resource/ersi`)  
**Workspace Root:** `C:\Users\User\Desktop\Shadow1`  
**Letzte Aktualisierung:** 2026-10-29

---

## 1. Obligatorische Direktive für jede KI beim Öffnen des Workspaces

Jede KI und jeder Agent (in Antigravity IDE, Antigravity Desktop, Google ADK, OpenClaw oder OpenAI Codex CLI), die eine Aufgabe in diesem Repository bearbeitet, MUSS vor der Ausführung von Befehlen oder Code-Generierungen folgende Master-Dateien konsultieren:

1. **[00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md)**: Der zentrale Einstiegspunkt und das Inhaltsverzeichnis aller Dokumente, Pläne und Quellcode-Module.
2. **[docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)**: Vollständige technische Spezifikation aller 10 Analyse-Frameworks (Belobog, Movy, Sui Prover, Z3/cvc5, Certora cvlm, Revela, PARALLAX, Skry, Sui gRPC, Multi-Protocol) inkl. CLI-Flags, Tuning-Matrizen und IPC-Schemas.
3. **[docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)**: Reale Sui & Move Vulnerability-Datenbanken (v2.0 Master): Alle realen Exploits (Cetus $223M, Nemo $2M, Sui Bridge, NAVI Prime, Typus, Bucket, DeepBook), 9 Sui-Sicherheitsklassen, 30 Move-Defektklassen, 6 Kanäle, Triplet-Matrix ($E \times F \times C$), UCB1 Bandit, 68 Domänen-Muster & 6-Stage BigQuery Cyber Lake.
4. **[WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)**: Der maschinenlesbare AST- und Modulbaum mit aktuellem Status (`DONE`, `PARTIAL`, `PLANNED`) und Datenfluss-Zielen.
5. **[docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md)**: Das lückenlose Übergabeprotokoll aus der Lead-Architekt-Sitzung mit dem exakten Fortschritts-Ledger.
6. **[00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md)**: Der 23-Sektionen umfassende Master-Plan (inkl. Sektion 22 für alle 10 Frameworks und Sektion 23 für Unified Multi-Tier Storage & Graph Memory).

---

## 2. Die 4 Goldenen Regeln von Project SHADOW

### Regel 1: Hardware-Isolation & Zero-Desktop-Crash
Der lokale Entwicklungsrechner (Intel i5-6600, 16 GB RAM, 4 Cores) dient **ausschließlich als Control-Plane**.
- **ERLAUBT LOKAL**: Antigravity IDE, schlanker Rust-Controller CLI Dispatch, statische AST-Prüfungen (`tree-sitter-move`), Sophia III SQLite Cache, Kùzu Hot Graph.
- **STRENG VERBOTEN LOKAL**: Ausführung massiver Concolic Fuzzing-Läufe (Belobog/Movy), parallele Sui-Fork Instanzen, schwere Boogie/Z3 Prover-Cluster. Diese laufen **ausschließlich serverlos in GCP Cloud Run Jobs (`shadow-9cd16` / `europe-west3`)**!

### Regel 2: Strikte Token-Disziplin via Subagenten-Kaskade
- Keine gigantischen Code-Dumps oder ungefilterten Logdateien in den Primär-Chat laden.
- Schwere Lese-, Such- und Syntheseaufgaben immer an Subagenten (Gemini 3.0/3.8 Flash oder Claude 3.5 Sonnet) delegieren oder serverseitig über den **Vertex AI Context Cache** (`shadow-4map-context`, 32k+ Token, 85% Ersparnis) abwickeln.

### Regel 3: Die 3-Pfeiler-Arbeitsteilung
- **OpenClaw (`openclaw`)**: 24/7 Hintergrund-Gateway, lauscht auf Sui gRPC Checkpoint Upgrades, steuert Cron-Jobs und fungiert als MCP-Server (`openclaw mcp serve`).
- **OpenAI Codex CLI (`@openai/codex`)**: Führt Code- und Invarianten-Synthese in **isolierten Git-Worktrees** (`.git/worktrees/`) mit `--sandbox workspace-write` und `--approval-mode auto` durch.
- **Google ADK & Cloud Run**: Führt verifizierende Fuzzing- und SMT-Solver-Workloads in der Cloud aus.

### Regel 4: Defensive First & Formal Verification
- Jede gefundene Schwachstelle muss mathematisch bewiesen oder durch ein unabhängiges Zweit-Framework bestätigt sein (`anti_false_positive_validator.py`), bevor sie in den Bounty-Status erhoben wird.
- Verifizierte Daten fließen in die 5 Wissensspeicher:
  - `DokuwissenStore` -> Vertex AI Search & Azure AI Search `sui-defensive-index`
  - `CodewissenStore` -> BigQuery `canonical_module_nodes` & `revela_decompiled_ast`
  - `LaufzeitwissenStore` -> Sophia III SQLite & BigQuery `canonical_tool_call_nodes`
  - `VerifikationswissenStore` -> BigQuery `canonical_proof_result_nodes` & Spanner `shadow-spanner-free`
  - `GraphwissenStore` -> BigQuery 12-Node Context Graph & Kùzu Dual Graph

---

## 3. Schlüssel-Verzeichnisse

- `rust_controller/`: High-Performance Rust Kernel (Invarianz-Checker, SMT Treiber, Belobog Runner, Parallax Fork).
- `src/sui_audit_workflow/`: Python ADK Workflow Engine, MCP-Server, Cartography & Combinatorics Engine.
- `cloud_platform/`: Cloud Run Microservice (`adk_swarm_app/`), BigQuery DDL Ingest, GCS Synchronisation.
- `packages/`: Move Pakete und defensive Audit-Targets (NAVI Prime Lending & Vaults).
- `docs/`: Alle Detail-Spezifikationen und Runbooks.
