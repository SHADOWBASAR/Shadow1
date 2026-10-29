# OpenClaw vs. OpenAI Codex CLI: Architektur-, Synergie- & Entscheidungs-Dokumentation
**Projekt SHADOW (shadow-9cd16 / shadow-511912)**  
**Version:** 1.0 (2026-10-29)  
**Klassifikation:** Technisches Referenz- und Integrationshandbuch für Antigravity IDE, Chief Scientist (Argon) & alle Subsystem-KIs

---

## 1. Executive Summary & Zielsetzung

In der komplexen Sicherheits-, Audit- und Invarianten-Architektur von **Project SHADOW** (Sui Blockchain Autonomous Bug Bounty & Formal Verification Engine) werden mehrere hochspezialisierte Agenten- und Ausführungsschichten benötigt:
1. **Strategische Steuerung & Synthese**: Antigravity IDE (Chief Scientist *Argon* / Gemini 3.1 Pro / Gemini 4).
2. **24/7 Omnichannel-, Monitoring- & Daemon-Gateway**: **OpenClaw** (Node.js Gateway-Service, Channel-Multiplexer, Skill-Registry, MCP-Server/Client).
3. **Deterministischer, isolierter Code- & Refactoring-Worker**: **OpenAI Codex CLI** (`@openai/codex`, Git-Worktree-Isolation, OS-Sandboxing, Headless-Batching via `codex exec`).
4. **Schwere Cloud-Verifikations-Cluster**: Google Cloud Run & Cloud Build (`shadow-9cd16` / `shadow-511912`) für Belobog Fuzzing, Move Prover (Boogie/Z3), PARALLAX sui-fork und BigQuery Property Graph.
5. **Multi-Model-Inferenz & Reasoning**: Azure AI Foundry (`ersi-resource/ersi`, 500k TPM Tier für GPT-6.1 Sol, Astra, DeepSeek-R1, Claude 3.7 Sonnet) und Google Vertex AI.

Dieses Dokument liefert den **umfassenden Direktvergleich**, begründet die **optimale Kombination (Hybrid-Architektur)** und stellt **schlüsselfertige Konfigurationen und Befehle** bereit.

---

## 2. Direktvergleichs-Matrix: OpenClaw vs. OpenAI Codex CLI

| Kriterium | OpenClaw (`openclaw`) | OpenAI Codex CLI (`@openai/codex`) |
| :--- | :--- | :--- |
| **Primäre Rolle** | 24/7 Agent OS, Omnichannel-Gateway, Skill- & Daemon-Orchestrierer | Lokaler, sandboxed Code-Refactoring- & Invarianten-Synthese-Worker |
| **Architektur** | Persistenter Node.js Daemon/Gateway mit typisierter WebSocket-API (`agent`, `chat`, `cron`, `health`) | Terminal-zentrierte Node/Rust-CLI für Repo-Operationen (`codex` interactive & `codex exec`) |
| **Omnichannel / Externe Chat-Integration** | **Hervorragend**: 20+ Kanäle out-of-the-box (Telegram, Discord, Slack, WhatsApp, Signal, WebChat, Teams) | **Keine**: Ausschließlich Terminal, stdin/stdout oder CI/CD-Pipelines |
| **Git-Worktree-Isolation** | Manuell via Shell-Tools oder Custom-Skills zu steuern | **Nativ eingebaut** (`>= 0.162.0`): Automatische isolierte Worktrees (`.git/worktrees/`) für gefahrlose Parallel-Runs |
| **Sandboxing & Sicherheitsgrenzen** | Richtlinienbasiert über Tool-Permissions & Workspace-Root im Gateway | **OS-Level Sandboxing**: `read-only`, `workspace-write` (Workspace-Boundary-Enforcement), `danger-full-access` |
| **Headless / Batch-Modus** | API-gesteuert, Cron-Trigger, Headless-CLI-Subprozesse (`openclaw agent --headless`) | **Nativ optimiert**: `codex exec "<prompt>"` mit `--approval-mode never` oder `auto` |
| **MCP (Model Context Protocol)** | **Client & Server**: Kann externe MCPs einbinden (`mcp.servers`) UND eigene Fähigkeiten via `openclaw mcp serve` exportieren | **MCP Client**: Bindet externe MCP-Server in `config.toml` ein; Approval in non-interactive `exec` erfordert feste Regeln |
| **Multi-Model / Provider-Unterstützung** | **Universell**: Anthropic Claude, Google Gemini (API & CLI), Azure OpenAI (`openclaw-aoai`), LiteLLM, Fallback-Ketten & Aliases | **OpenAI & Custom Endpoints**: OpenAI Direct sowie Azure OpenAI / Azure AI Foundry über `[model_providers.azure]` |
| **Subagent- & Swarm-Orchestrierung** | **Eingebaut**: Coordinator-Worker-Muster, Concurrency-Limits (`maxConcurrent`, `maxChildrenPerGroup`), Lane-Isolation | **Kein nativer Swarm**: Einzel-Session; Swarm-Betrieb erfordert externe Steuerung (z.B. via ADK, Antigravity oder OpenClaw) |
| **Skill- & Erweiterungsökosystem** | **ClawHub**: Öffentliche/private Skill-Registry (`SKILL.md`), Browser-Automation (Playwright), System-Hooks | **Plugins & MCP**: Repo-spezifische Anweisungen (`.rules`, `codex.toml`), Standard-MCP-Server |
| **Ressourcenverbrauch auf 16GB Laptop** | Minimal (~150–250 MB RAM für Node.js Daemon & SQLite State) | Minimal (~100–300 MB RAM pro CLI-Worker, zustandslos nach Task) |
| **Plattform-Kompatibilität** | Windows, Linux (systemd), macOS (launchd), Docker-Container | Windows (PowerShell/CMD), Linux, macOS, Docker-Container |

---

## 3. Die SHADOW Hybrid-Architektur: Warum und wie man beide kombiniert

Weder OpenClaw noch Codex CLI allein lösen alle Anforderungen von Project SHADOW:
- **Codex CLI allein** besitzt keine 24/7-Laufzeit, keine Anbindung an Warnkanäle (Telegram/Discord-Feeds für Sui-Upgrades) und kann nicht als zentraler MCP-Server für Antigravity fungieren.
- **OpenClaw allein** verfügt nicht über die tiefe, Git-Worktree-native Sandboxing-Logik von Codex CLI, die sicherstellt, dass parallele Code-Generierungen (z.B. für Rust-Adapter und Move-Prover-Specs) niemals den Master-Arbeitszweig oder die lokale Entwicklungs-IDE korrumpieren.

### 3.1 Das 3-Säulen-Prinzip

```mermaid
flowchart TD
    subgraph ControlPlane["1. Control & Intelligence Plane"]
        Argon["Antigravity Chief Scientist (Argon / Gemini 3.1 Pro)"]
        FoundryRouter["Azure AI Foundry Router (GPT-6.1 Sol / Astra / DeepSeek-R1)"]
    end

    subgraph DaemonPlane["2. 24/7 Gateway & Orchestration (OpenClaw)"]
        OpenClawGW["OpenClaw Gateway (Node.js Daemon / Port 18789)"]
        Channels["Channels: Telegram / Discord / WebChat Alerts"]
        ClawHub["ClawHub Skills: Sui gRPC Watcher / Browser Research"]
        OpenClawMCPServer["OpenClaw MCP Server (openclaw mcp serve)"]
    end

    subgraph WorkerPlane["3. Deterministic Code & Invariant Workers (Codex CLI)"]
        Worktree1["Git Worktree: feature/e1-f2-f1-invariants"]
        Worktree2["Git Worktree: feature/navi-prime-harness"]
        Codex1["codex exec (Worker 1: Rust Invariants)"]
        Codex2["codex exec (Worker 2: Move Prover Specs)"]
    end

    subgraph CloudPlane["4. Heavy Cloud Execution (GCP shadow-9cd16 / shadow-511912)"]
        CloudRun["Cloud Run Jobs: Belobog Fuzzer & Move Prover Z3"]
        BQGraph["BigQuery: Canonical 12-Node Context Graph"]
    end

    Argon -->|Auftrag & Koordination| OpenClawGW
    OpenClawGW -->|Spawnt isolierte Tasks| Codex1
    OpenClawGW -->|Spawnt isolierte Tasks| Codex2
    Codex1 --> Worktree1
    Codex2 --> Worktree2
    Codex1 -.->|Inferenz| FoundryRouter
    Codex2 -.->|Inferenz| FoundryRouter
    OpenClawGW -->|Triggert Cloud Jobs| CloudRun
    OpenClawMCPServer -->|Bietet Tools für| Argon
    CloudRun -->|Ergebnisse| BQGraph
    BQGraph -->|Graphnosis Context| Argon
```

### 3.2 Rollenverteilung im Detail

1. **OpenClaw als 24/7 Nervensystem**:
   - Läuft permanent als Windows-Hintergrunddienst oder Linux-Daemon.
   - Lauscht auf gRPC-Events von Mainnet-Upgrade-Diffs und Security-Feeds.
   - Koordiniert zeitgesteuerte Cron-Jobs (z.B. Sophia III Trajektorien-Deduplizierung, BigQuery Property Graph Synchronisation).
   - Exportiert über `openclaw mcp serve` Systemwerkzeuge und Channel-Schnittstellen an Antigravity.

2. **OpenAI Codex CLI als chirurgischer Code-Worker**:
   - Wird von OpenClaw oder Antigravity nur bei konkretem Programmierbedarf on-demand aufgerufen.
   - Legt automatisch einen isolierten Git-Worktree an (`git worktree add -b worker/task-xyz`).
   - Schreibt, kompiliert und testet Rust L0–L6 Crates (`rust_controller`), Move Prover `spec`-Blöcke und Belobog PTB-Invarianztests.
   - Führt Code im strengen Sandbox-Modus (`--sandbox workspace-write`) aus, sodass Dateizugriffe strikt auf den Worktree beschränkt bleiben.
   - Nach erfolgreichem `cargo check` / `sui move test` committet Codex CLI das Ergebnis und reicht den PR/Patch an OpenClaw und Argon zur Freigabe ein.

3. **Google ADK & Cloud Run als Heavy-Lift-Engine**:
   - Verhindert jegliche Überlastung des lokalen Laptops (16 GB RAM, 4 Cores).
   - Übernimmt Fuzzing-Kampagnen (Belobog), SMT-Solver-Läufe (Z3/cvc5) und dezentrale Sui-Fork-Cluster.

---

## 4. Vollständige Installations- & Setup-Anleitung

### 4.1 Voraussetzungen auf Windows / PowerShell
- Node.js `>= 20.x` (LTS empfohlen)
- Git `>= 2.40.x`
- Python 3.11/3.12 mit aktiviertem Virtual Environment (`C:\Users\User\Desktop\Shadow1\.venv`)
- Azure CLI (`az`) und Google Cloud SDK (`gcloud`)

---

### 4.2 OpenAI Codex CLI (`@openai/codex`) Installation & Setup

#### Schritt 1: Globale Installation via npm
```powershell
npm install -g @openai/codex
codex --version
```

#### Schritt 2: Konfiguration für Azure AI Foundry (`GPT-6.1 Sol`, `Astra`)
Erstelle oder bearbeite die Konfigurationsdatei unter `%USERPROFILE%\.codex\config.toml` (bzw. `~/.codex/config.toml`):

```toml
# ==============================================================================
# OpenAI Codex CLI Configuration — Project SHADOW
# ==============================================================================

# Standardmodell für autonome Code-Generierung
model = "gpt-6.1-sol"
model_provider = "azure"

# Standard-Genehmigungs- und Sandbox-Richtlinien
approval_policy = "auto"
sandbox_mode = "workspace-write"

[model_providers.azure]
name = "Azure AI Foundry SHADOW Router"
base_url = "https://ersi-resource.openai.azure.com/openai/v1"
env_key = "AZURE_OAI_API_KEY"
wire_api = "responses"

# Optional: Zusätzlicher Provider für OpenAI Direktzugriff
[model_providers.openai_direct]
name = "OpenAI Production"
base_url = "https://api.openai.com/v1"
env_key = "OPENAI_API_KEY"
wire_api = "chat"

# MCP-Server-Integration für Codex
[plugins.shadow_audit.mcp_servers.sui_shadow_audit]
enabled = true
command = "python"
args = ["-m", "sui_audit_workflow.mcp_server"]
cwd = "C:/Users/User/Desktop/Shadow1"
default_tools_approval_mode = "approve"
```

#### Schritt 3: Ausführung in isoliertem Git-Worktree
Um einen Refactoring-Task sicher parallel auszuführen:

```powershell
# 1. Neuen isolierten Worktree erstellen
cd C:\Users\User\Desktop\Shadow1
git worktree add -b feat/sol-invariants ..\Shadow1-worktree-sol

# 2. Codex CLI im Worktree non-interaktiv ausführen
cd ..\Shadow1-worktree-sol
$env:AZURE_OAI_API_KEY = "DEIN_AZURE_API_KEY"

codex exec --sandbox workspace-write --approval-mode auto `
  "Synthetisiere das Rust-Modul generated_invariants.rs fuer die E1-F2-F1 Invariante und fuehre cargo check aus."

# 3. Nach erfolgreichem Durchlauf Worktree mergen und aufraeumen
git commit -am "feat(invariants): E1-F2-F1 composite invariant synthesized by Codex CLI"
cd C:\Users\User\Desktop\Shadow1
git merge feat/sol-invariants
git worktree remove ..\Shadow1-worktree-sol
```

---

### 4.3 OpenClaw Installation & Setup

#### Schritt 1: Globale Installation
```powershell
npm install -g openclaw
openclaw --version
```

#### Schritt 2: OpenClaw Daemon / Gateway Service einrichten
```powershell
# Initialisiere OpenClaw
openclaw init

# Installiere den Gateway-Hintergrunddienst (Windows Task Scheduler / Service)
openclaw gateway install

# Starte das Gateway
openclaw gateway start

# Prüfe den Status des Control Planes
openclaw gateway status
```

#### Schritt 3: Multi-Model & Provider Setup in OpenClaw
OpenClaw unterstützt Anthropic, Gemini und Azure OpenAI nativ:

```powershell
# 1. Anthropic Claude (für komplexe Architektur-Reviews)
$env:ANTHROPIC_API_KEY = "sk-ant-api..."
openclaw models set anthropic/claude-3-7-sonnet

# 2. Google Gemini (über Vertex AI oder Google AI Studio)
$env:GEMINI_API_KEY = "AIzaSy..."
openclaw models aliases add fast google/gemini-3.0-flash
openclaw models aliases add smart google/gemini-3.1-pro

# 3. Azure OpenAI / AI Foundry Plugin installieren & konfigurieren
openclaw plugins install openclaw-aoai.zip
openclaw plugins enable azure-openai
openclaw models auth login --provider azure-openai --method api-key

# 4. Fallback-Kette definieren (High-Availability Resilience)
openclaw models fallbacks add anthropic/claude-3-7-sonnet google/gemini-3.1-pro
openclaw models fallbacks add google/gemini-3.1-pro azure-openai/gpt-4o
```

#### Schritt 4: OpenClaw Konfiguration `~/.openclaw/config.yaml`
```yaml
# ==============================================================================
# OpenClaw 24/7 Gateway Configuration — Project SHADOW
# ==============================================================================
gateway:
  port: 18789
  bind: "127.0.0.1"
  auth_token: "shadow-secure-local-token-2026"
  log_level: "info"

channels:
  telegram:
    enabled: true
    bot_token: "${TELEGRAM_BOT_TOKEN}"
    allowed_chat_ids:
      - 123456789
  discord:
    enabled: false
  slack:
    enabled: false

mcp:
  servers:
    shadow_audit_local:
      command: "C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe"
      args: ["-m", "sui_audit_workflow.mcp_server"]
      cwd: "C:/Users/User/Desktop/Shadow1"
      transport: "stdio"

swarm:
  maxConcurrent: 4
  maxChildrenPerGroup: 3
  executionTimeoutMs: 300000

models:
  default: "anthropic/claude-3-7-sonnet"
  code_worker: "azure-openai/gpt-6.1-sol"
  triage: "google/gemini-3.0-flash"
```

#### Schritt 5: OpenClaw als MCP-Server für Antigravity IDE bereitstellen
Damit die Antigravity IDE direkt auf OpenClaw-Skills, Hintergrund-Trigger und Alert-Channels zugreifen kann, exportiert OpenClaw einen Standard-MCP-Server:

```powershell
openclaw mcp serve --port 18790
```

In der Antigravity MCP-Konfiguration (`C:\Users\User\.gemini\antigravity\mcp\openclaw-gateway.json`):
```json
{
  "name": "openclaw-gateway",
  "command": "openclaw",
  "args": ["mcp", "connect", "--port", "18790"],
  "transport": "stdio"
}
```

---

## 5. Das Orchestrierungs-Skript: Verknüpfung von ADK, OpenClaw & Codex CLI

In `C:\Users\User\Desktop\Shadow1\cloud_platform\adk_rust_coding_swarm.py` ist der Swarm Controller implementiert. Hier ist das Integrationsmuster, wie OpenClaw den Codex-CLI-Worker in einem isolierten Git-Worktree aufruft:

```python
"""Automated Codex CLI Subprocess Bridge for ADK & OpenClaw Swarm."""

import subprocess
import os
from pathlib import Path

def run_isolated_codex_worker(
    task_prompt: str,
    worktree_name: str = "codex-temp-worker",
    model: str = "gpt-6.1-sol"
) -> dict:
    repo_root = Path("C:/Users/User/Desktop/Shadow1")
    worktree_path = repo_root.parent / worktree_name
    
    # 1. Git Worktree anlegen
    subprocess.run(
        ["git", "worktree", "add", "-b", f"worker/{worktree_name}", str(worktree_path)],
        cwd=repo_root,
        check=True
    )
    
    try:
        # 2. Codex CLI im Sandbox-Modus aufrufen
        cmd = [
            "codex", "exec",
            "--sandbox", "workspace-write",
            "--approval-mode", "auto",
            task_prompt
        ]
        
        env = os.environ.copy()
        # Azure AI Foundry Key übergeben
        env["AZURE_OAI_API_KEY"] = os.getenv("AZURE_OAI_API_KEY", "")
        
        result = subprocess.run(
            cmd,
            cwd=worktree_path,
            capture_output=True,
            text=True,
            env=env
        )
        
        # 3. Verifikation: cargo check / sui move build im Worktree
        check_res = subprocess.run(
            ["cargo", "check", "--manifest-path", "rust_controller/Cargo.toml"],
            cwd=worktree_path,
            capture_output=True,
            text=True
        )
        
        success = (result.returncode == 0 and check_res.returncode == 0)
        return {
            "success": success,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "worktree_path": str(worktree_path)
        }
        
    finally:
        # 4. Sauberes Aufräumen des Worktrees nach Merge
        pass
```

---

## 6. Entscheidungsmatrix & Handlungsanweisungen für Antigravity & KIs

| Anforderung / Situation | Empfohlenes Tool | Ausführungspfad |
| :--- | :--- | :--- |
| **Generierung von Rust Controller & Adapter Code** | **OpenAI Codex CLI** | `codex exec --sandbox workspace-write` in einem dedizierten Git-Worktree. |
| **Synthese von Move Prover `spec`-Blöcken** | **OpenAI Codex CLI** | `codex exec` mit Anbindung an Azure Foundry `GPT-6.1 Sol` oder `DeepSeek-R1`. |
| **24/7 Monitoring von Sui gRPC & Checkpoint-Streams** | **OpenClaw Gateway** | OpenClaw Daemon mit Telegram-Kanal & gRPC-Event-Listener. |
| **Auslösen von periodischen Bereinigungen / Sophia III** | **OpenClaw Cron** | OpenClaw Scheduled Triggers (`openclaw cron add`). |
| **Multi-Agenten-Dialog & Tool-Exposition für Antigravity** | **OpenClaw MCP Server** | `openclaw mcp serve` als lokaler SSE/Stdio-MCP-Dienst. |
| **Schwere Fuzzing- & Verifikationsläufe (Belobog, Z3)** | **Google ADK & Cloud Run** | Cloud Run Jobs via GCP SDK (`shadow-9cd16` / `shadow-511912`), niemals lokal! |
| **Strategische Gesamtentscheidung & Validierung** | **Antigravity Chief Scientist (Argon)** | Lokale Antigravity IDE Steuerungskonsole. |

---

## 7. Zusammenfassung

Durch die strikte Trennung von **OpenClaw** (als 24/7 Gateway, Daemon und Kommunikations-Broker) und **OpenAI Codex CLI** (als isoliertem, sandboxed Code-Generierungs-Worker) bleibt der lokale Steuerungs-Laptop jederzeit stabil, sauber und unüberlastet. Die Ausführung schwerer Verifikationen erfolgt nahtlos in der Cloud, während das High-Reasoning über Azure AI Foundry (`GPT-6.1 Sol`, `Astra`) und Gemini 3.1 Pro abgewickelt wird.
