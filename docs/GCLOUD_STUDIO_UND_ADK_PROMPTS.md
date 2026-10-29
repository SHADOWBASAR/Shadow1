# GCLOUD_STUDIO_UND_ADK_PROMPTS.md — Produktions-Prompts & Multi-License Orchestrierung für Projekt SHADOW

> **DOKUMENTEN-STATUS & AUTORITÄT**: Single Source of Truth (SSOT) für Google Cloud Studio, Vertex AI Studio, Cloud Code Assist und Google Agent Development Kit (ADK) Swarm-Anwendungen.  
> **Workspace**: `C:\Users\User\Desktop\Shadow1` (`file:///C:/Users/User/Desktop/Shadow1`)  
> **GCP Primärprojekt**: `shadow-511912` (`europe-west3`) | **GCP Fallback**: `shadow-9cd16`  
> **Sprache**: Deutsch (mit exakten englischen Copy-Paste-Prompts, Code-Blöcken und CLI-Befehlen)

---

## Inhaltsverzeichnis
1. [Übersicht & Zweck](#1-übersicht--zweck)
2. [Section 1: Copy-Paste Master-Prompts für Google Cloud Studio & Vertex AI Studio](#2-section-1-copy-paste-master-prompts-für-google-cloud-studio--vertex-ai-studio)
   - [Prompt 1: ADK Research & Orchestrator Swarm App (`shadow-adk-research-swarm`)](#prompt-1-adk-research--orchestrator-swarm-app-shadow-adk-research-swarm)
   - [Prompt 2: ADK Autonomous Rust & Move Coding Swarm App (`shadow-adk-rust-coder`)](#prompt-2-adk-autonomous-rust--move-coding-swarm-app-shadow-adk-rust-coder)
   - [Prompt 3: Cloud Code Assist & VPC-Tunnel Escalation Cockpit App (`shadow-escalation-cockpit`)](#prompt-3-cloud-code-assist--vpc-tunnel-escalation-cockpit-app-shadow-escalation-cockpit)
3. [Section 2: Multi-License Gemini Enterprise + ADC + API-Key Rotation](#3-section-2-multi-license-gemini-enterprise--adc--api-key-rotation)
   - [Architektur der Quota- & License-Kaskade](#architektur-der-quota--license-kaskade)
   - [Python-Implementierung: Enterprise Multi-Project Model Router](#python-implementierung-enterprise-multi-project-model-router)
   - [Umgebungsvariablen & gcloud SDK Setup](#umgebungsvariablen--gcloud-sdk-setup)
4. [Deployment-Runbook auf Cloud Run (`europe-west3`)](#4-deployment-runbook-auf-cloud-run-europe-west3)

---

## 1. Übersicht & Zweck

Dieses Handbuch liefert fertige, produktionsreife Master-Prompts, die direkt in **Google Vertex AI Studio**, **Google Cloud AI Studio**, **Google Cloud Code Assist** oder das **Google Agent Development Kit (ADK)** eingefügt werden können. 

Es garantiert, dass:
1. **Keine Tokens von Gemini 4 Argon / Gemini 3.1 Pro für triviale Aufgaben verschwendet werden**: Boilerplate-Coding, SSH-Wrapper und AST-Parsing werden an autonome Coding-Swarms delegiert.
2. **Cloud Run nahtlos mit den Heavy-VMs (Azure & GCP) kommuniziert**: Über Direct VPC Egress und den VPC Connector (`shadow-vpc-connector`).
3. **Mehrere Gemini Enterprise Lizenzen und API-Keys redundant gebündelt werden**: Automatischer Failover zwischen `shadow-511912`, `shadow-9cd16`, zusätzlichen Enterprise-Arbeitsplätzen und dem Azure Model Router (`500.000 TPM`).

---

## 2. Section 1: Copy-Paste Master-Prompts für Google Cloud Studio & Vertex AI Studio

---

### Prompt 1: ADK Research & Orchestrator Swarm App (`shadow-adk-research-swarm`)

> **Einsatzort**: Vertex AI Studio / Vertex AI Agent Builder / Google ADK Project Generator  
> **Ziel-Service**: Containerisierte Cloud Run Applikation in `europe-west3` (`shadow-511912`) mit Direct VPC Egress (`shadow-vpc-connector`).

```markdown
# SYSTEM DIRECTIVE: GOOGLE ADK MULTI-AGENT ORCHESTRATOR FOR PROJECT SHADOW

You are the Lead Cloud AI Architect designing and generating the complete, production-ready Google Agent Development Kit (ADK) application named `shadow-adk-research-swarm`.

## 1. Mission & Boundary Context
Project SHADOW is an authorized, strictly defensive multi-protocol verification and bug-bounty engine targeting the Sui Move ecosystem (NAVI Prime, Cetus, Suilend, DeepBook v3, Scallop, Pyth, Switchboard).
This application runs as a containerized Google ADK Swarm deployed to Google Cloud Run in `europe-west3` under GCP project `shadow-511912`, attached to VPC network `shadow-vpc` via Serverless VPC Access Connector `shadow-vpc-connector`.

## 2. Cognitive Division of Labor (8 Specialized ADK Agents)
Implement the 8 specialized agents using Google ADK abstractions:
1. `chief_scientist` (Argon): Uses `gemini-4-argon` / `gemini-3.1-pro` via Vertex AI. Receives only compressed 15-line evidence packets from doc_07. Plans multi-protocol campaigns, resolves invariant contradictions, and approves final bounty reports. Quota: <= 5 calls/campaign.
2. `math_agent` (Euler): Formulates exact Z3/cvc5 SMT algebraic formulas and Move Prover specifications for Q64.64/u256 fixed-point math, rounding drift, and share solvency. Dispatched via Azure Model Router (`DeepSeek-R1`) or `gemini-3.0-flash-thinking`.
3. `code_cartographer` (Atlas): Uses `gemini-3.0-flash`. Reconstructs ProgramMap and StateMap via tree-sitter-move AST and Revela decompiler outputs. Diffs package upgrades (old_version vs new_version).
4. `protocol_economist` (Krugman): Uses `gemini-3.1-pro`. Maintains NAVI Prime EconomicMap and evaluates Tier-2 Causal Chains (Producer -> Propagator -> Monetizer).
5. `tool_and_rust_engineer` (Vulcan): Uses Google Cloud Code Assist API (`cloudaicompanion.googleapis.com`) and `openclaw-coder`. Implements and repairs Rust test harnesses and Belobog invariant files.
6. `search_scientist` (Hermes): Uses `gemini-3.0-flash` to control the 3-Tier Search Cascade (Local Dual-Graph -> BigQuery/Vertex Discovery -> External Sui/GitHub).
7. `skeptic` (Pyrrho): Uses `gemini-3.1-pro`. Adversarial falsification agent that challenges every candidate finding and mandates two independent formal framework proofs.
8. `evolution_agent` (Darwin): Runs local UCB1 Contextual Bandit + AlphaEvolve logic; updates arm weights and consolidates verified rules into PUMA (Hyperon/MeTTa).

## 3. Mandatory External Data & Cloud Bindings
The ADK application must bind directly via Application Default Credentials (ADC) and internal private gRPC/REST endpoints to:
1. BigQuery Dataset `shadow-511912.shadow_asi_arch`:
   - `dual_graph_nodes`, `dual_graph_edges` (ISO GQL Property Graph `shadow_dual_graph`)
   - `sophia_iii_episodes` (System-3 Episodic Trajectory Cache, deduplicating ~85% redundant runs)
   - `triplet_4d_missions` (4D Triplet Prioritization table)
   - `accumulation_sequences` (10 local accumulation metrics across 5 temporal windows)
   - `swarm_system_registry` (Universal System Architecture Registry)
2. Vertex AI Search / Discovery Engine:
   - Data Store: `shadow-sui-knowledge-store` (contains curated Move defensive seeds, historical audits, and protocol upgrade diffs).
3. Google Cloud Storage:
   - Bucket: `gs://shadow-511912-asi-arch-artifacts/` (`bootstrap/`, `architecture/`, `runs/`, `knowledge_seeds/`).
4. Dual-Graph Protocol Verifier:
   - Evaluates NAVI Prime lending invariants against Cetus AMM pool states, Suilend reserves, DeepBook v3 order books, and Pyth/Switchboard oracle feeds.
   - Specifically tracks the #1 Lead Causal Archetype: `E1 x F2 x F1` (Oracle staleness produces mispricing -> liquidation close-factor leaves undercollateralized dust -> zero-principal flash loan amplifies capital without debt collateral).

## 4. Multi-License & Model Routing Engine
Implement a robust Model Routing and Failover Client in Python:
- Priority 1: Vertex AI Gemini Enterprise on `shadow-511912` (Application Default Credentials).
- Priority 2: Vertex AI Gemini Enterprise on `shadow-9cd16` (Secondary ADC project).
- Priority 3: Gemini API Key Rotation Pool (`GEMINI_API_KEY_1`, `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`) with exponential backoff on 429 ResourceExhausted.
- Priority 4: Azure AI Foundry Model Router (Endpoint: `https://shadow-foundry-router.openai.azure.com`, 500,000 TPM, routing DeepSeek-R1 for complex math and Qwen-2.5-Coder-32B for Rust).

## 5. Technical Deliverables to Generate
Provide:
1. `app.py`: The complete Google ADK FastAPI server with agent definitions, workflow routing, and health probes (`/healthz`, `/metrics`, `/api/v1/campaign/start`, `/api/v1/evidence/evaluate`).
2. `model_router.py`: Thread-safe multi-license Vertex AI + Gemini API + Azure Foundry failover router with token tracking.
3. `cloud_connectors.py`: Async BigQuery (with GQL queries), Vertex AI Search client, and GCS artifact manager.
4. `Dockerfile`: Hardened distroless/Debian Python 3.12 container optimized for Cloud Run.
5. `cloudrun_deploy.sh`: Shell script with all exact `gcloud run deploy` parameters including `--vpc-connector=shadow-vpc-connector`, `--vpc-egress=all-traffic`, service account, and secrets injection.
```

---

### Prompt 2: ADK Autonomous Rust & Move Coding Swarm App (`shadow-adk-rust-coder`)

> **Einsatzort**: Google Cloud Code Assist / Vertex AI Studio / OpenClaw Integration  
> **Ziel-Service**: Autonomer Coding-Agent, der den `shadow-rust-controller` Crate-Baum verwaltet, kompiliert und gegen die Remote-VMs testet.

```markdown
# SYSTEM DIRECTIVE: ADK AUTONOMOUS RUST & MOVE CODING SWARM APP (`shadow-adk-rust-coder`)

You are the Lead Systems & Compiler Engineer in the SHADOW Swarm. Your task is to build the autonomous ADK Coding Swarm Application (`shadow-adk-rust-coder`) powered by the Google Cloud Code Assist API (`cloudaicompanion.googleapis.com`) and Vertex AI.

## 1. Core Purpose: Token Conservation for Argon
Chief Scientist Argon (`gemini-4-argon`) must NEVER spend tokens on writing Rust boilerplate, gRPC protobuf definitions, SSH connection managers, or repetitive Move Prover spec blocks. 
Your application (`shadow-adk-rust-coder`) takes high-level mathematical or topological directives from Argon and autonomously synthesizes, compiles, formats (`cargo fmt`), lints (`cargo clippy`), and tests the Rust code on GCP Cloud Build.

## 2. Target Codebase Architecture: `shadow-rust-controller`
The Rust workspace is structured as follows:
- `crates/shadow-rust-controller`: The core daemon running on VM 2 (PARALLAX node) and Cloud Run.
- `crates/sui-rpc-sensor`: High-throughput 24/7 gRPC checkpoint ingestion using Sui SDK and tonic.
- `crates/framework-adapters`:
  - `belobog-driver`: Spawns and manages Belobog concolic fuzzing runs, injects synthesized economic invariant files, and parses crash dumps.
  - `prover-driver`: Generates temporary Move packages with `spec` / `#[mode(spec)]` blocks and calls `sui move test --prover` / `boogie` / `z3`.
  - `revela-driver`: Automates Verichains Revela decompiler execution against on-chain package bytecode.
  - `smt-solver-bridge`: Binds to `z3` / `cvc5` C-APIs and `ruint::aliases::U256` for exact integer constraint solving.
  - `parallax-fork-driver`: Controls local `sui-fork` mainnet sandboxes, snapshot restoration, and PTB superposition dry-runs.
- `crates/tunnel-daemon`: Manages persistent SSH / WireGuard tunnels to Azure VM 1 (`10.0.1.4`) and Azure VM 2 (`10.0.1.5`).

## 3. Autonomous Coding Loop Implementation
Implement the self-healing compiler loop:
```
[Argon Evidence / Mission]
           │
           ▼
[Generate Rust / Move Code via Cloud Code Assist]
           │
           ▼
[Invoke Cloud Build / Local Cargo: `cargo check --message-format=json`]
           │
     ┌─────┴──────────┐
  [Errors?]       [Success]
     │                │
     ▼                ▼
[Feed Compiler JSON  [Run Integration Test on Sandbox Fork]
 to Code Assist]      │
     │                ▼
[Auto-Patch AST]     [Emit Binary Artifact to GCS]
```

## 4. Specific Code Generation Tasks Required
Generate:
1. `src/swarm_coder/agent.py`: ADK Agent orchestrating Cloud Code Assist via `cloudaicompanion.googleapis.com` and `gemini-3.1-pro`.
2. `src/swarm_coder/compiler_sandbox.py`: Intercepts `cargo check` / `cargo test` JSON error diagnostics and constructs localized repair prompts.
3. `src/swarm_coder/prover_spec_synthesizer.py`: Translates NAVI Prime / Cetus invariants into Move Prover `spec` modules.
4. `cloudbuild.yaml`: Automated Cloud Build pipeline compiling the Rust workspace in a Docker caching environment with Z3 and Sui pre-installed.
5. Full error-handling avoiding infinite iteration loops: circuit breaker terminates and alerts Argon after 3 unsuccessful compiler fix attempts.
```

---

### Prompt 3: Cloud Code Assist & VPC-Tunnel Escalation Cockpit App (`shadow-escalation-cockpit`)

> **Einsatzort**: Google Cloud Run / API Gateway / Cloud Code Assist Workspace  
> **Ziel-Service**: REST & WebSocket Cockpit, das Cloud Run mit den Azure/GCP VMs verbindet und Alarme filtert.

```markdown
# SYSTEM DIRECTIVE: CLOUD CODE ASSIST & VPC-TUNNEL ESCALATION COCKPIT APP

You are the Lead Cloud Security & Network Architect. Generate the complete, production-ready Cloud Run Service and Escalation Cockpit (`shadow-escalation-cockpit`) for Project SHADOW in GCP `shadow-511912` (`europe-west3`).

## 1. Architecture & Network Topology
- The service runs on Cloud Run, attached via `--vpc-connector=shadow-vpc-connector` with `--vpc-egress=all-traffic`.
- It communicates privately with:
  - Azure VM 1 (`10.0.1.4:50051`): Belobog concolic fuzzer & Z3/Move Prover cluster.
  - Azure VM 2 (`10.0.1.5:50051`): PARALLAX `sui-fork` simulation node & Revela decompiler.
  - GCP VM 3 (Spot Burst Node, `10.10.0.10:50051`): Dynamic batch worker.
- Tunneling: Connects via internal private IPs routed over the persistent WireGuard / IPSec / SSH tunnel mesh.

## 2. Intelligent Escalation Filter (Filtering Noise before Argon)
Do NOT ping Chief Scientist Argon for routine fuzzing aborts, syntax errors, or expected transaction reverts.
Escalate to Argon ONLY when:
1. Mathematical Invariant Conflict: Z3/cvc5 finds a non-zero integer rounding drift ($\Delta \ge 1 \text{ unit}$) or share-price inflation in NAVI Prime / Cetus pools.
2. Accumulation Hits >= 3/5: The Multi-Window Accumulation Tracker detects an anomaly across at least 3 of the 5 temporal windows (`intra_ptb`, `short_checkpoint`, `medium_drift`, `cross_version`, `cross_integration`).
3. Net Anomalous Extraction $E_{anom} > 10^{-6}$: Where $E_{anom} = \Delta V_{cum} - \text{Fees}_{legit} - \text{Baseline}_{market} - \text{Gas}$.
4. Reproducibility Score $\ge 0.70$: Anomaly verified on a fresh mainnet fork snapshot.

## 3. Deliverables to Produce
1. `cockpit_service.py`: FastAPI application providing:
   - `/api/v1/telemetry`: Ingests metrics from VM 1, VM 2, and VM 3.
   - `/api/v1/tunnel/status`: Health checks the WireGuard / SSH tunnels to Azure.
   - `/api/v1/escalate`: Evaluates telemetry against the 4 escalation criteria; produces a compressed 15-line Argon Evidence Packet and notifies Argon via Vertex AI.
2. `wireguard_keepalive.sh`: Script ensuring the tunnel interface `wg0` remains connected between Cloud Run VPC and Azure VNet.
3. `argon_packet_builder.py`: Deterministic formatter producing the standard 15-line evidence packet defined in `doc_07`.
```

---

## 3. Section 2: Multi-License Gemini Enterprise + ADC + API-Key Rotation

Um Ausfallsicherheit und maximale Quota-Verfügbarkeit zu garantieren, kombiniert Project SHADOW **drei verschiedene Authentifizierungs- und Quota-Ebenen**:

```mermaid
flowchart TD
    Request["Agent Invariant / Reasoning Request"] --> Router["Enterprise Multi-Project Model Router"]
    
    subgraph Tier1 ["Tier 1: Vertex AI ADC (Primary)"]
        Router -->|"Project: shadow-511912 (europe-west3)"| V1["Gemini 4 Argon / 3.1 Pro (Enterprise Quota)"]
    end
    
    subgraph Tier2 ["Tier 2: Vertex AI ADC (Secondary Project)"]
        V1 -->|"429 Quota Exceeded / Fallback"| V2["Gemini Enterprise on shadow-9cd16"]
    end
    
    subgraph Tier3 ["Tier 3: Google AI Studio Key Rotation"]
        V2 -->|"Fallback Pool"| KRot["Round-Robin Key Pool (GEMINI_API_KEY_1..N)"]
        KRot --> GAPI["Gemini 2.5 Pro / Flash via Generative Language API"]
    end
    
    subgraph Tier4 ["Tier 4: Azure AI Foundry Model Router"]
        GAPI -->|"Math / Heavy Code Fallback"| AzRouter["Azure Model Router (500k TPM)"]
        AzRouter --> DeepSeek["DeepSeek-R1 (Complex SMT Constraints)"]
        AzRouter --> Qwen["Qwen-2.5-Coder-32B (Rust Kernel Synthesis)"]
    end
```

---

### Python-Implementierung: Enterprise Multi-Project Model Router

Speichere diesen Router unter [`C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/enterprise_model_router.py`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/enterprise_model_router.py):

```python
"""Enterprise Multi-Project, ADC, API-Key Rotation & Azure Foundry Router for Project SHADOW."""

from __future__ import annotations

import itertools
import logging
import os
import time
from typing import Any, Generator

import google.auth
from google.api_core.exceptions import ResourceExhausted, ServiceUnavailable
import vertexai
from vertexai.generative_models import GenerativeModel

logger = logging.getLogger("shadow.model_router")

PRIMARY_GCP_PROJECT = os.getenv("SHADOW_PRIMARY_GCP_PROJECT", "shadow-511912")
SECONDARY_GCP_PROJECT = os.getenv("SHADOW_SECONDARY_GCP_PROJECT", "shadow-9cd16")
GCP_REGION = os.getenv("SHADOW_GCP_REGION", "europe-west3")

# Gemini API Keys pool
GEMINI_API_KEYS = [
    k.strip() for k in os.getenv("GEMINI_API_KEYS_POOL", "").split(",") if k.strip()
]
_KEY_CYCLE: Generator[str, None, None] | None = (
    itertools.cycle(GEMINI_API_KEYS) if GEMINI_API_KEYS else None
)


class EnterpriseModelRouter:
    """Intelligenter Multi-License Router mit automatischem Failover über 4 Ebenen."""

    def __init__(self) -> None:
        self.primary_project = PRIMARY_GCP_PROJECT
        self.secondary_project = SECONDARY_GCP_PROJECT
        self.region = GCP_REGION
        self.call_stats: dict[str, int] = {
            "primary_vertex": 0,
            "secondary_vertex": 0,
            "api_key_fallback": 0,
            "azure_foundry_fallback": 0,
        }

    def generate_content(
        self,
        prompt: str,
        role: str = "chief_scientist",
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """Führt Inferenz aus mit striktem Failover-Pfad."""
        model_name = self._resolve_model_name(role)

        # 1. Stufe: Primary GCP Vertex AI via ADC (shadow-511912)
        try:
            vertexai.init(project=self.primary_project, location=self.region)
            model = GenerativeModel(
                model_name=model_name,
                system_instruction=[system_instruction] if system_instruction else None,
            )
            start_t = time.perf_counter()
            response = model.generate_content(prompt, generation_config={"temperature": temperature})
            self.call_stats["primary_vertex"] += 1
            return {
                "source": f"vertex_primary_{self.primary_project}",
                "model": model_name,
                "text": response.text,
                "latency_ms": round((time.perf_counter() - start_t) * 1000, 2),
            }
        except (ResourceExhausted, ServiceUnavailable, Exception) as exc:
            logger.warning("Primary Vertex AI failed (%s). Failing over to Secondary...", exc)

        # 2. Stufe: Secondary GCP Vertex AI via ADC (shadow-9cd16)
        try:
            vertexai.init(project=self.secondary_project, location=self.region)
            model = GenerativeModel(
                model_name=model_name,
                system_instruction=[system_instruction] if system_instruction else None,
            )
            start_t = time.perf_counter()
            response = model.generate_content(prompt, generation_config={"temperature": temperature})
            self.call_stats["secondary_vertex"] += 1
            return {
                "source": f"vertex_secondary_{self.secondary_project}",
                "model": model_name,
                "text": response.text,
                "latency_ms": round((time.perf_counter() - start_t) * 1000, 2),
            }
        except (ResourceExhausted, ServiceUnavailable, Exception) as exc:
            logger.warning("Secondary Vertex AI failed (%s). Failing over to API Key Pool...", exc)

        # 3. Stufe: Gemini API-Key Rotation Pool
        if _KEY_CYCLE:
            api_key = next(_KEY_CYCLE)
            try:
                import google.generativeai as genai
                genai.configure(api_key=api_key)
                api_model_name = "gemini-1.5-pro" if "argon" in model_name or "pro" in model_name else "gemini-2.0-flash"
                start_t = time.perf_counter()
                gmodel = genai.GenerativeModel(api_model_name, system_instruction=system_instruction)
                resp = gmodel.generate_content(prompt, generation_config={"temperature": temperature})
                self.call_stats["api_key_fallback"] += 1
                return {
                    "source": "gemini_api_key_pool",
                    "model": api_model_name,
                    "text": resp.text,
                    "latency_ms": round((time.perf_counter() - start_t) * 1000, 2),
                }
            except Exception as exc:
                logger.warning("API Key fallback failed (%s). Escalating to Azure Foundry...", exc)

        # 4. Stufe: Azure AI Foundry Model Router (DeepSeek-R1 / Qwen-2.5-Coder)
        return self._dispatch_azure_foundry(prompt, role, system_instruction)

    def _resolve_model_name(self, role: str) -> str:
        if role == "chief_scientist":
            return "gemini-1.5-pro"  # mapped to enterprise argon/pro endpoint
        if role in ("protocol_economist", "skeptic"):
            return "gemini-1.5-pro"
        return "gemini-2.0-flash"

    def _dispatch_azure_foundry(
        self, prompt: str, role: str, system_instruction: str | None
    ) -> dict[str, Any]:
        """Leitet komplexe mathematische Constraints oder Rust-Code an Azure Foundry weiter."""
        endpoint = os.getenv("AZURE_FOUNDRY_ROUTER_ENDPOINT")
        key = os.getenv("AZURE_FOUNDRY_API_KEY")
        if not endpoint or not key:
            raise RuntimeError("CRITICAL: All Vertex AI, API Key, and Azure Foundry providers exhausted.")

        import urllib.request
        import json

        model = "DeepSeek-R1" if role in ("math_agent", "skeptic") else "Qwen-2.5-Coder-32B"
        url = f"{endpoint}/v1/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_instruction or "You are an expert Move security verifier."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            method="POST",
        )
        start_t = time.perf_counter()
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self.call_stats["azure_foundry_fallback"] += 1
        return {
            "source": "azure_ai_foundry_model_router",
            "model": model,
            "text": data["choices"][0]["message"]["content"],
            "latency_ms": round((time.perf_counter() - start_t) * 1000, 2),
        }
```

---

### Umgebungsvariablen & gcloud SDK Setup

Füge diese Konfiguration in deine PowerShell-Session oder `.env` Datei ein:

```powershell
# Setze Cloud SDK Umgebung & Standard-Projekt
$env:CLOUDSDK_METRICS_ENVIRONMENT = "datacloud.antigravity"
$env:SHADOW_PRIMARY_GCP_PROJECT = "shadow-511912"
$env:SHADOW_SECONDARY_GCP_PROJECT = "shadow-9cd16"
$env:SHADOW_GCP_REGION = "europe-west3"

# Gemini API Key Pool (kommagetrennt für automatisches Round-Robin)
$env:GEMINI_API_KEYS_POOL = "AIzaSyD-KEY1,AIzaSyD-KEY2,AIzaSyD-KEY3"

# Azure AI Foundry Model Router (500.000 TPM Kontingent)
$env:AZURE_FOUNDRY_ROUTER_ENDPOINT = "https://shadow-model-router.openai.azure.com"
$env:AZURE_FOUNDRY_API_KEY = "az-foundry-secret-key-placeholder"

# Application Default Credentials (ADC) einloggen
gcloud auth application-default login --scopes="https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/cloudaicompanion"
```

---

## 4. Deployment-Runbook auf Cloud Run (`europe-west3`)

Deploye den Swarm Orchestrator mit exakter VPC-Anbindung, Secrets und minimalen Cold-Start-Zeiten:

```powershell
# 1. Cloud Build Container kompilieren und in Artifact Registry pushen
gcloud builds submit --project=shadow-511912 `
  --tag=europe-west3-docker.pkg.dev/shadow-511912/shadow-artifacts/shadow-adk-research-swarm:latest `
  C:\Users\User\Desktop\Shadow1\cloud_platform

# 2. Cloud Run Service bereitstellen mit Serverless VPC Access Connector
gcloud run deploy shadow-adk-research-swarm `
  --project=shadow-511912 `
  --region=europe-west3 `
  --image=europe-west3-docker.pkg.dev/shadow-511912/shadow-artifacts/shadow-adk-research-swarm:latest `
  --platform=managed `
  --vpc-connector=projects/shadow-511912/locations/europe-west3/connectors/shadow-vpc-connector `
  --vpc-egress=all-traffic `
  --service-account=shadow-sa@shadow-511912.iam.gserviceaccount.com `
  --memory=4Gi `
  --cpu=2 `
  --min-instances=1 `
  --max-instances=10 `
  --set-env-vars="CLOUDSDK_METRICS_ENVIRONMENT=datacloud.antigravity,SHADOW_GCP_REGION=europe-west3,SHADOW_PRIMARY_GCP_PROJECT=shadow-511912,SHADOW_SECONDARY_GCP_PROJECT=shadow-9cd16" `
  --set-secrets="GEMINI_API_KEYS_POOL=shadow-gemini-api-keys:latest,AZURE_FOUNDRY_API_KEY=shadow-azure-foundry-key:latest" `
  --allow-unauthenticated=false `
  --labels="datacloud=antigravity,system=shadow-asi-arch"
```

---
*Ende des Leitfadens `GCLOUD_STUDIO_UND_ADK_PROMPTS.md`.*
