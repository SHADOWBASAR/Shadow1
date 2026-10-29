# GEMINI_ENTERPRISE_CLOUD_CODE_FIX_UND_TERRAFORM.md — Cloud Code Assist Lizenz-Fix, Hybrid-Architektur & Zero-Token Memory Pipeline

> **VERBINDLICHE DOKUMENTATION FÜR SYSTEM-ARCHITEKTUR & LIZENZ-BINDUNG**  
> **Workspace**: `C:\Users\User\Desktop\Shadow1` (`file:///C:/Users/User/Desktop/Shadow1`)  
> **GCP Primärprojekt**: `shadow-511912` (`europe-west3`) | **Azure Ressourcengruppe**: `rg-shadow-sec-prod`  
> **Geltungsbereich**: Alle Entwickler, IDEs (VS Code / Antigravity), Claude Subagents, OpenClaw Workers und Google ADK Agents.

---

## Inhaltsverzeichnis
1. [Ursachenanalyse: Warum zeigte die IDE „Lizenz fehlt“ bei Cloud Code Assist?](#1-ursachenanalyse-warum-zeigte-die-ide-lizenz-fehlt-bei-cloud-code-assist)
2. [Die dauerhafte Lösung: ADC, IAM-Rollen, .vscode & fix_gemini_enterprise_and_adc.ps1](#2-die-dauerhafte-lösung-adc-iam-rollen-vscode--fix_gemini_enterprise_and_adcps1)
3. [Die 3-stufige Arbeitsteilung der Gesamt-Pipeline](#3-die-3-stufige-arbeitsteilung-der-gesamt-pipeline)
   - [Stufe 1: Heavy Frameworks auf Azure Compute VMs (Belobog, Move Prover, Z3/cvc5, sui-fork)](#stufe-1-heavy-frameworks-auf-azure-compute-vms)
   - [Stufe 2: Rust Kernel + Cloud Code Assist + ADK Swarm Apps + Vertex AI](#stufe-2-rust-kernel--cloud-code-assist--adk-swarm-apps--vertex-ai)
   - [Stufe 3: Zero-Token Shared Memory (Context Caching, BigQuery, GCS, Sophia III)](#stufe-3-zero-token-shared-memory)
4. [Das deklarative Terraform-Fundament (`terraform/`)](#4-das-deklarative-terraform-fundament-terraform)
5. [Protokoll-, Asset- & Orakel-Reichweite](#5-protokoll--asset---orakel-reichweite)

---

## 1. Ursachenanalyse: Warum zeigte die IDE „Lizenz fehlt“ bei Cloud Code Assist?

Wenn Visual Studio Code, Cursor oder Antigravity beim Aufruf von Cloud Code / Gemini Code Assist die Fehlermeldung:
```text
Lizenz fehlt: Für dieses Konto ist keine aktive Gemini Enterprise Lizenz oder Cloud AI Companion Zuweisung konfiguriert.
```
anzeigte, lag dies **nicht** an einem Fehlen der bezahlten Gemini Enterprise Plus Lizenz, sondern an einer **dreifachen Konfigurationsdiskrepanz zwischen IDE, OAuth-Scopes und GCP-IAM**:

1. **Fehlender OAuth-Scope beim ADC-Login**:  
   Ein normales `gcloud auth login` oder `gcloud auth application-default login` autorisiert standardmäßig nur Standard-Google-Cloud-APIs, fordert jedoch **nicht** den dedizierten Scope für Google Cloud AI Companion an (`https://www.googleapis.com/auth/cloudaicompanion`). Dadurch wies das empfangene OAuth2-Token der IDE die API-Anfragen an `cloudaicompanion.googleapis.com` ab.
2. **Fehlende IAM-Rollenbindung (`roles/cloudaicompanion.user`)**:  
   Selbst wenn der Nutzer die Lizenz auf Organisationsebene besitzt, muss dem jeweiligen Entwickler-Account oder der Service-Account im Zielprojekt (`shadow-511912`) explizit die Rolle `Cloud AI Companion User` (`roles/cloudaicompanion.user`) zugewiesen sein.
3. **Falsches oder nicht synchronisiertes Projekt in `.vscode/settings.json`**:  
   Cloud Code Assist suchte in der Workspace-Konfiguration standardmäßig nach Keys wie `cloudcode.duetAI.project`, `cloudcode.gemini.project` oder `geminicodeassist.project`. War dort kein oder ein falsches Projekt eingetragen, fiel das Plugin auf ein unlizenziertes Standardprojekt zurück.

---

## 2. Die dauerhafte Lösung: ADC, IAM-Rollen, .vscode & `fix_gemini_enterprise_and_adc.ps1`

Zur dauerhaften Behebung wurde das PowerShell-Automatisierungsskript [`fix_gemini_enterprise_and_adc.ps1`](file:///C:/Users/User/Desktop/Shadow1/fix_gemini_enterprise_and_adc.ps1) erstellt.

### 1. Ausführung des Fix-Skripts
```powershell
& "C:\Users\User\Desktop\Shadow1\fix_gemini_enterprise_and_adc.ps1" -ProjectId "shadow-511912" -Region "europe-west3"
```

### 2. Was das Skript im Detail durchführt:
1. **Aktivierung der APIs**:
   ```bash
   gcloud services enable cloudaicompanion.googleapis.com aiplatform.googleapis.com --project=shadow-511912
   ```
2. **ADC-Erneuerung mit vollen Cloud Code Assist Scopes**:
   ```bash
   gcloud auth application-default login \
     --scopes="https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/cloudaicompanion"
   ```
3. **Synchronisation von [`.vscode/settings.json`](file:///C:/Users/User/Desktop/Shadow1/.vscode/settings.json)**:
   ```json
   {
     "geminicodeassist.project": "shadow-511912",
     "cloudcode.duetAI.project": "shadow-511912",
     "cloudcode.project": "shadow-511912",
     "geminicodeassist.enable": true,
     "geminicodeassist.agentYoloMode": true,
     "google.cloud.project": "shadow-511912",
     "google.cloud.region": "europe-west3"
   }
   ```
4. **IAM-Rollenbindung via Terraform oder CLI**:
   ```bash
   gcloud projects add-iam-policy-binding shadow-511912 \
     --member="serviceAccount:shadow-swarm-sa@shadow-511912.iam.gserviceaccount.com" \
     --role="roles/cloudaicompanion.user"
   ```

Damit haben alle Agenten und Entwickler-Tools im Workspace sofort uneingeschränkten Zugriff auf die Cloud Code Assist Vervollständigungen, Refactorings und Chat-Funktionen unter Gemini Enterprise Plus.

---

## 3. Die 3-stufige Arbeitsteilung der Gesamt-Pipeline

Projekt SHADOW trennt die Verifikationskette streng nach Hardware-Eignung, Token-Kosten und Zuständigkeit:

```mermaid
flowchart TD
    subgraph Stufe1 ["Stufe 1: Heavy Frameworks auf Azure VMs (32 GB RAM / 8 vCPU)"]
        F1["Belobog (Type-guided Concolic Fuzzing)"]
        F2["Move Prover & Move Auditor (Boogie / Z3 Proofs)"]
        F3["Certora Sui Prover (CVL Conservation Theorems)"]
        F4["Z3 / cvc5 (Exact u256 / Q64.64 Arithmetic Solving)"]
        F5["Revela Decompiler (Bytecode Reverse-Engineering)"]
        F6["PARALLAX sui-fork (Mainnet Sandbox Simulation)"]
    end

    subgraph Stufe2 ["Stufe 2: Rust Kernel + Cloud Code Assist + ADK Swarm + Vertex AI"]
        R1["shadow-rust-controller (Rust Daemon & Adapter Mesh)"]
        R2["Google Cloud Code Assist API (cloudaicompanion)"]
        R3["ADK Swarm: Chief Scientist Argon + 7 Specialized Agents"]
        R4["Cross-Correlator: Causal Triplet Synthesizer (E1 x F2 x F1)"]
    end

    subgraph Stufe3 ["Stufe 3: Zero-Token Shared Memory (0 Token Waste)"]
        M1["Vertex AI Context Caching (24h TTL für AST & NAVI Prime Graph)"]
        M2["BigQuery Property Graph (shadow-511912.shadow_asi_arch)"]
        M3["GCS Universal Swarm Registry (UNIVERSAL_SWARM_REGISTRY.json)"]
        M4["Sophia III System-3 Episodic Memory (85% Token Reduction)"]
    end

    Stufe1 -->|"Rohe Crash-Dumps & Gegenbeispiele"| Stufe2
    Stufe2 <-->|"Zero-Token Context & Invarianten"| Stufe3
    Stufe2 -->|"Synthetisierte Invarianten & PTB-Payloads"| Stufe1
```

---

### Stufe 1: Heavy Frameworks auf Azure Compute VMs

Die Verifikations-Werkzeuge laufen auf den spezialisierten Azure Linux VMs ([`Standard_D8s_v5`](file:///C:/Users/User/Desktop/Shadow1/terraform/main.tf#L254-L290)):

- **`Belobog`**: Führt typleitendes Fuzzing über zusammengesetzte PTBs durch und fuzzt cross-package Schnittstellen.
- **`Move Prover / Move Auditor / Certora`**: Führen vollständige mathematische Beweise durch; generieren Z3-Gegenbeispiele für Grenzfälle.
- **`Z3 / cvc5`**: Löst nicht-lineare Rundungsgleichungen für `Q64.64` und `u256` Arithmetik.
- **`Revela Decompiler`**: Dekompiliert geschlossene oder geupgradete on-chain Bytecode-Blobs in Move Source-AST.
- **`PARALLAX sui-fork`**: Klont Mainnet-Objektzustände für realistische Multitransaktions-Akkumulation ohne Risiko.

**Reichweite**:  
- Protokolle: **NAVI Prime, Cetus, Suilend, DeepBook v3, Scallop, Aftermath, Turbos**.
- Neue Coins & Wrappers: Alle `Coin<T>` Varianten, Liquid Staking Tokens (vSUI, haSUI), Bridged Assets.
- Orakel: **Pyth, Switchboard, Supra** (Lag-Injektion, Conf-Interval Widening, Stale-Epochs).

---

### Stufe 2: Rust Kernel + Cloud Code Assist + ADK Swarm Apps + Vertex AI

Hier findet die **Synthese und Kausal-Analyse** statt:
1. **Keine Tokens für Boilerplate**: Cloud Code Assist (`cloudaicompanion.googleapis.com`) und der autonome Rust-Coder (`shadow-adk-rust-coder`) schreiben die Rust-Treiber, gRPC-Wrapper und SMT-Gleichungen.
2. **Kausale Verknüpfung**: Der Swarm nimmt isolierte Befunde (z. B. eine Rundungsdifferenz aus Z3 und eine Dynamic-Field-Warnung aus Move Auditor) und verknüpft sie zu **Tier-2 Kausalketten** (`Produzent -> Propagierer -> Monetarisierer`), angeführt von der Top-1 Referenzkette `E1 × F2 × F1`.
3. **Argon Eskalations-Schutz**: Das [Escalation Cockpit](file:///C:/Users/User/Desktop/Shadow1/docs/GCLOUD_STUDIO_UND_ADK_PROMPTS.md#prompt-3-cloud-code-assist--vpc-tunnel-escalation-cockpit-app-shadow-escalation-cockpit) filtert Routine-Meldungen heraus. Nur verifizierte Anomalien mit Akkumulation über mindestens 3 Zeitfenster und $E_{anom} > 10^{-6}$ werden als komprimiertes 15-Zeilen-Paket an Argon gemeldet.

---

### Stufe 3: Zero-Token Shared Memory

Jeder neu gespawnte Agent (Claude, OpenClaw, Gemini 4 Argon, Gemini 3.1 Pro, Azure Model Router) muss ohne erneutes Anlernen sofort über das gesamte Vorwissen verfügen:

1. **Vertex AI Context Caching**: Der vollständige AST aller Sui-Protokolle, die 4 synchronisierten Karten und der NAVI Prime Graph werden in Vertex AI Context Caching vorgehalten (TTL: 24 Stunden). Abfragen greifen mit **0 Eingabe-Tokens** auf das gespeicherte Fundament zu.
2. **BigQuery Property Graph (`shadow_asi_arch`)**: Speichert alle topologischen Knoten und Kanten (`dual_graph_nodes`, `dual_graph_edges`) abrufbar per ISO GQL.
3. **GCS Swarm Registry (`UNIVERSAL_SWARM_REGISTRY.json`)**: Das deterministische JSON-Register liegt in `gs://shadow-511912-asi-arch-artifacts/bootstrap/` und liefert allen Agenten den exakten Systemzustand.
4. **Sophia III System-3 Episodenspeicher**: Caches für widerlegte Dead-Ends und verifizierte sichere Topologien sparen bis zu **85 % redundante Inferenzläufe** ein.

---

## 4. Das deklarative Terraform-Fundament (`terraform/`)

Alle Ressourcen werden vollständig deklarativ verwaltet:
- [`terraform/variables.tf`](file:///C:/Users/User/Desktop/Shadow1/terraform/variables.tf): Variablen für GCP (`shadow-511912`, `europe-west3`) und Azure (`rg-shadow-sec-prod`, `germanywestcentral`).
- [`terraform/main.tf`](file:///C:/Users/User/Desktop/Shadow1/terraform/main.tf): Deklariert Azure VM 1 (`Belobog/Prover`), VM 2 (`sui-fork/Controller`), optionale Spot VM 3, BigQuery Dataset + 6 Tabellen, GCS Bucket, VPC Network + Connector und Cloud Run Services.
- [`terraform/outputs.tf`](file:///C:/Users/User/Desktop/Shadow1/terraform/outputs.tf): Exponiert Endpunkte, private IPs (`10.0.1.4`, `10.0.1.5`) und GCS-Pfade.
- [`terraform/README.md`](file:///C:/Users/User/Desktop/Shadow1/terraform/README.md): Ausführliches Runbook zur Initialisierung (`terraform init`), Planung (`terraform plan`) und Bereitstellung (`terraform apply`).

---

## 5. Protokoll-, Asset- & Orakel-Reichweite

| Kategorie | Unterstützte Protokolle & Komponenten | Verifikations-Fokus |
| :--- | :--- | :--- |
| **Lending & Money Markets** | `NAVI Prime`, `Suilend`, `Scallop` | Solvenz-Invariante, Collateral/Debt Accrual Desync, Dynamic Fields Key Isolation, Micro-Drains. |
| **DEX & Concentrated Liquidity** | `Cetus AMM`, `DeepBook v3`, `Aftermath`, `Turbos` | `Q64.64` Shift/Rounding Boundaries, Tick-Index Normalization, Virtual Reserves Stale Read. |
| **Oracles & Feeds** | `Pyth Network`, `Switchboard`, `Supra Oracles` | Timestamp Monotonicity vs Clock `0x6`, Staleness Window Lag, Confidence Interval Widening. |
| **Flash-Loans & Vaults** | `NAVI Flash Loan`, `Cetus Flash Swap`, `Yield Vaults` | Zero-Principal Capital Amplification, Hot-Potato Receipt Substitution (`D1`), Re-Entrancy PTBs. |
| **Frameworks** | `Belobog`, `Move Prover`, `Move Auditor`, `Certora`, `Z3/cvc5`, `sui-fork`, `Revela` | Vollständige Schließung des *Orakel-Lochs* durch den Swarm. |

---
*Ende des Leitfadens `GEMINI_ENTERPRISE_CLOUD_CODE_FIX_UND_TERRAFORM.md`.*
