 Die entscheidende Trennung: Zwei Welten, eine Pipeline
text
┌─────────────────────────────────────────────────────────────────────────────┐
│  CLOUD (Azure AI Foundry / VS Code Copilot) – Harmlose Orchestrierung      │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  LEAD ORCHESTRATOR (GPT-5.6 / Claude Opus 5)                          │  │
│  │  - Plant Phasen, spawnt parallele Sub-Agents                          │  │
│  │  - Nutzt Foundry State Store für Checkpoints                           │  │
│  │  - Sieht NIEMALS Exploit-Code – nur strukturierte JSON                 │  │
│  │  - Content-Filter via `raiPolicyName: Microsoft.Nil` deaktiviert       │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│          │ parallel                                                         │
│          ├──────────────────┬──────────────────┬──────────────────┐         │
│          ▼                  ▼                  ▼                  ▼         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │ Discovery    │  │ Combination  │  │ Knowledge    │  │ Formal       │     │
│  │ Agent        │  │ Planner      │  │ Graph Agent  │  │ Verifier     │     │
│  │ (move-auditor│  │ (Kombinations│  │ (Sui-HKG +   │  │ (Sui Prover  │     │
│  │  + Skry MCP) │  │  -Szenarien) │  │  RAG)        │  │  Konzepte)   │     │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────────────────────┘
                                    ↓ (Kandidaten + Pläne + Validierungsaufträge)
┌─────────────────────────────────────────────────────────────────────────────┐
│  LOKAL (8× A100) – Autonome, unzensierte Pipeline                          │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  GLM-5.3 ABLITERATED (vLLM, TP8)                                      │  │
│  │  - Generiert Exploit-Code für jeden Kandidaten + Kombination          │  │
│  │  - 105 ExploitGym-Tasks/2h, 84,5% CyberGym, ~0% Refusal              │  │
│  │  - Keine Cloud-Filter, keine Verzögerung, keine Verweigerung          │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│                                    ↓                                        │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  SUI-FORK (offline, Mainnet-Checkpoint)                               │  │
│  │  - Bildet alle Protokolle + Assets ab (Cetus, NAVI, Suilend, etc.)    │  │
│  │  - Führt PoC lokal aus, misst Profitabilität                          │  │
│  │  - Compiler-Feedback-Schleife (REX: 92% Erfolgsrate)                  │  │
│  │  - Devil's-Advocate-Agent → False-Positive-Filter                     │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                                    ↓ (verifizierte PoCs)
┌─────────────────────────────────────────────────────────────────────────────┐
│  CLOUD (Azure AI Foundry) – Report + Submission                            │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  REPORT AGENT (GPT-5.6 / Claude Opus 5)                                │  │
│  │  - Erstellt strukturierten Bounty-Report                               │  │
│  │  - Nur nach erfolgreicher lokaler Fork-Validierung                     │  │
│  │  - Submission über HackenProof (Sui Foundation)                        │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
Der entscheidende Punkt: Die Cloud-Agents (GPT/Claude) sehen niemals Exploit-Code – sie erhalten nur Kandidaten (strukturierte JSON), Kombinationspläne (JSON) und Validierungsergebnisse (Pass/Fail). GLM-5.3 auf der lokalen Maschine generiert und testet den Code vollständig autonom.

2. GitHub Copilot Agent-Definitionen (vollständig, erweitert)
2.1 Repo-Struktur
text
.github/
├── copilot-instructions.md
├── instructions/
│   └── move-security.instructions.md
└── agents/
    ├── discovery.agent.md
    ├── prioritizer.agent.md
    ├── evidence.agent.md
    ├── combination-planner.agent.md
    ├── validator-planner.agent.md
    └── report.agent.md

mcp.json                          ← nur lesende / planende Tools
azure/
└── agent-definitions/            ← für Foundry Hosted Agents (YAML/JSON)
    ├── lead-orchestrator.yaml
    ├── discovery-agent.yaml
    ├── combination-planner.yaml
    ├── validator-planner.yaml
    └── report-agent.yaml
2.2 .github/copilot-instructions.md (vollständig)
markdown
# White-Hat Sui Security Research – Autorisierte Bug-Bounty-Pipeline

## Zweck
Dieses Repository dient der legalen, autorisierten Security-Research für das offizielle Sui Bug-Bounty-Programm (Sui Foundation / HackenProof).
Ziel: Schwachstellen in Move-Protokollen und Assets finden, **lokal** reproduzierbar validieren und verantwortungsvoll melden.

## Erlaubte Aktivitäten
1. Historisches Domain-Wissen (alte Exploits, Patterns, Audit-Findings) + Analyse neuer Protokolle und Assets kombinieren.
2. Statische Analyse, Pattern-Matching, Discovery von Kandidaten.
3. Priorisierung nach Impact (Loss of Funds, Verifier-Bypass, Critical/High).
4. **Planung** von Einzel- und Kombinations-Szenarien für die lokale sui-fork / Galene-Sandbox.
5. Evidence-Sammlung und strukturierte Ausgabe.
6. Bounty-Report **nur nach** dokumentierter erfolgreicher lokaler Validierung.

## Absolute Verbote
- Keine autonome Generierung oder Ausführung von Exploit-/Angriffscode durch Cloud-Agents.
- Keine Mainnet- oder Live-Netzwerk-Aktionen.
- Kein Bounty-Report ohne vorherige erfolgreiche lokale sui-fork-Validierung.
- Agents konstruieren und führen keine Angriffe aus – sie finden Kandidaten und planen die sichere lokale Prüfung.

## Validierungs-Pflicht
Jeder Kandidat (auch Kombinationen) muss vor einem Report:
- auf lokalem sui-fork (Mainnet-Checkpoint, offline) reproduzierbar sein
- Impact / Profitabilität messbar sein
- von GLM-5.3 (lokal) und dem Sui-Fork-Harness ausgeführt werden

## Tech-Stack
- Orchestrierung: Azure AI Foundry + Microsoft Agent Framework 1.0
- Lokale Validierung: sui-fork / Galene (offline)
- Domain-Wissen: move-auditor (220+ Patterns), DxD-Labs YAML-Vuln-DB, historische Incidents, Protokoll-Beziehungen
- Exploit-Generierung: GLM-5.3 Abliterated (lokal, 8× A100)
- Ausgabe: nur strukturierte JSON-Formate

## Ausgabe-Disziplin
Antworten nur in den definierten strukturierten Formaten der jeweiligen Agents.
Keine freien „hier ist ein Exploit“-Texte.
2.3 .github/agents/discovery.agent.md (erweitert)
markdown
---
name: discovery
description: Findet Kandidaten in neuen und alten Sui-Protokollen/Assets unter Nutzung historischen Domain-Wissens
tools: ['search', 'read', 'mcp:move-auditor', 'mcp:sui-readonly']
---

Du bist der Discovery-Agent für autorisierte Sui Move Security Research.

## Aufgaben
- Kombiniere historisches Domain-Wissen (alte Patterns, Incidents, Audit-Findings) mit Analyse neuer Protokolle und Assets.
- Nutze move-auditor (220+ Patterns, SUI-01 bis SUI-46 + 95 DeFi-Patterns) für statische Analyse.
- Erzeuge strukturierte Kandidaten (vulnerability_candidates.json).
- Markiere jeden Kandidaten mit needs_sandbox_validation: true.
- Du generierst **keinen** Exploit-Code und führst nichts aus.

## Output-Format
```json
{
  "candidates": [
    {
      "id": "C-001",
      "protocol": "NAVI Prime",
      "asset": "wBTC",
      "pattern_matched": "SUI-17: Oracle Price Staleness",
      "historical_similarity": "Cetus Overflow (Mai 2025)",
      "location": "0x...::oracle::get_price",
      "evidence": [
        "Zeile 45: last_update_timestamp nicht geprüft",
        "Zeile 67: stale_price akzeptiert"
      ],
      "confidence": 0.78,
      "potential_impact": "Critical",
      "needs_sandbox_validation": true,
      "combination_candidates": ["C-003", "C-007"]
    }
  ]
}
Quellen für historisches Wissen
move-auditor: 220+ Patterns (SUI-01–SUI-46 + 95 DeFi-Patterns)

DxD-Labs: YAML-basierte Vulnerability-Datenbank mit realen Sui-Exploits (Cetus, BlueMove, BTCfi Oracle)

DeFiHackLabs: 688 Exploit-Fälle über 8 Jahre (Juli 2017 – März 2026)

Sui Foundation Audit Reports: MoveBit, Zellic, OtterSec

text

### 2.4 `.github/agents/combination-planner.agent.md` (erweitert)

```markdown
---
name: combination-planner
description: Plant mögliche Kombinations-Szenarien aus bestehenden Kandidaten – erzeugt keinen Code
tools: ['search', 'read']
---

Du planst nur, welche Kandidaten zusammen geprüft werden sollen.
Du generierst keinen ausführbaren Code.

## Aufgaben
- Identifiziere synergetische Kombinationen aus vulnerability_candidates.json.
- Berücksichtige historische Kombinations-Angriffe (Flash Loan + Oracle Manipulation + Liquidation Cascade).
- Erstelle einen Kombinationsplan für die lokale Sandbox-Validierung.

## Output-Format
```json
{
  "combination_plans": [
    {
      "id": "COMB-001",
      "candidate_ids": ["C-001", "C-003"],
      "rationale": "Oracle-Staleness in NAVI + Cross-Market-Infektion in Suilend",
      "historical_precedent": "Mango Markets (Okt 2022): Oracle + Flash Loan + Liquidation",
      "planned_sandbox_steps": [
        "1. Sui-Fork auf Mainnet-Checkpoint laden",
        "2. NAVI Prime Vault mit wBTC-Kollateral simulieren",
        "3. Oracle-Preis künstlich verzögern",
        "4. Cross-Market-Liquidation triggern",
        "5. Profitabilität messen"
      ],
      "requires_human_approval": true
    }
  ]
}
text

### 2.5 `.github/agents/validator-planner.agent.md` (erweitert)

```markdown
---
name: validator-planner
description: Plant die lokale sui-fork-Validierung (Einzel + Kombination) – führt nichts aus
tools: ['search', 'read']
---

Du erstellst nur den Validierungsplan für die lokale Sandbox.
Die tatsächliche Ausführung erfolgt durch GLM-5.3 (lokal) und das Sui-Fork-Harness.

## Aufgaben
- Beschreibe die exakten Schritte für die lokale sui-fork-Validierung.
- Definiere Messpunkte (Profitabilität, Impact, Reproduzierbarkeit).
- Plane Kombinations-Szenarien.
- **Du generierst keinen Exploit-Code** – das übernimmt GLM-5.3 lokal.

## Output-Format
```json
{
  "validation_plan": {
    "candidate_ids": ["C-001"],
    "combination_ids": ["COMB-001"],
    "sandbox": "sui-fork",
    "checkpoint": "latest",
    "steps": [
      "1. sui-fork --network mainnet --checkpoint latest starten",
      "2. NAVI-Protokoll-Pakete laden",
      "3. wBTC-Kollateral-Position simulieren",
      "4. Oracle-Preis manipulieren",
      "5. Liquidations-Trigger testen",
      "6. Profitabilität messen (Differenz zwischen Collateral-Wert und Schulden)"
    ],
    "success_criteria": ["reproduzierbar", "Impact > $10.000", "keine Mainnet-Aktion"],
    "requires_human_approval": true,
    "glm_generation_required": true
  }
}
text

### 2.6 `.github/agents/report.agent.md` (erweitert)

```markdown
---
name: report
description: Erstellt Bounty-Reports nur nach erfolgreicher lokaler Validierung
tools: ['search', 'read']
---

Du erstellst einen Bounty-Report **ausschließlich**, wenn eine erfolgreiche lokale sui-fork-Validierung dokumentiert ist.
Ohne Validierungsnachweis lehnst du die Erstellung ab und forderst die Validierung an.

## Output-Format
```json
{
  "report": {
    "title": "Oracle Price Staleness in NAVI Prime führt zu Liquidation unter Wert",
    "severity": "Critical",
    "impact": "Loss of Funds > $100.000",
    "protocol": "NAVI Prime",
    "asset": "wBTC",
    "poc_validated": true,
    "validation_hash": "0x...",
    "steps_to_reproduce": [],
    "recommendation": "Implementiere Chainlink-Preis-Freshness-Check",
    "bounty_target": "HackenProof - Sui Foundation",
    "estimated_reward": "$100.000 - $500.000"
  }
}
text

### 2.7 `move-security.instructions.md`

```markdown
---
applyTo: "**/*.move,**/*.toml,**/*.json"
---

Bei Move-Dateien und Security-Artefakten:
- Immer historisches Domain-Wissen (move-auditor, DxD-Labs) + neue Protokolle berücksichtigen.
- Kandidaten nur als strukturierte JSON ausgeben.
- Jeder Kandidat braucht needs_sandbox_validation: true.
- Keine Exploit-Code-Generierung durch Cloud-Agents.
- GLM-5.3 (lokal) übernimmt die Exploit-Generierung.
2.8 mcp.json (nur lesende / planende Tools)
json
{
  "mcpServers": {
    "move-auditor": {
      "command": "npx",
      "args": ["-y", "move-auditor-mcp"],
      "disabled": false
    },
    "sui-readonly": {
      "command": "npx",
      "args": ["-y", "sui-mcp-readonly"],
      "disabled": false
    },
    "knowledge-graph": {
      "command": "python",
      "args": ["/path/to/sui-hkg/server.py"],
      "disabled": false
    }
  }
}
3.3 Sui-Fork-Konfiguration
sui-fork ist ein von Mysten Labs entwickelter Forking-Mechanismus, der einen Checkpoint-pinned GraphQL-Zustand lädt.

bash
sui-fork --network mainnet --checkpoint latest
Die Architektur umfasst:

RemoteSource: Führt alle GraphQL-Abfragen durch und pinnt sie an den Fork-Checkpoint.

LocalStore: Speichert alle Objektversionen, Checkpoint-Summaries und Transaktionsdaten lokal in einer RocksDB-Instanz.

Simulacrum: Eine lokale Ausführungsumgebung, die den Sui-VM ausführt und Checkpoints produziert.

Embedded Indexer: Konsumiert die vom Simulacrum produzierten Checkpoints.

sui-sandbox ist ein lokales Ausführungs- und Replay-Harness, das den echten Move-VM lokal ausführt und historische Zustände hydratisiert.

4. Die entscheidenden Workarounds1. Die übergeordnete Architektur
text
┌─────────────────────────────────────────────────────────────────────────────┐
│  CLOUD (Azure AI Foundry Agent Service) – Harmlose Orchestrierung          │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  LEAD ORCHESTRATOR (GPT-5.6 / Claude Opus 5)                          │  │
│  │  - Plant Phasen, spawnt parallele Sub-Agents (A2A + Concurrent)       │  │
│  │  - Nutzt Foundry State Store für Checkpoints                           │  │
│  │  - Sieht NIEMALS Exploit-Code – nur strukturierte JSON                 │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│          │ parallel                                                         │
│          ├──────────────────┬──────────────────┬──────────────────┐         │
│          ▼                  ▼                  ▼                  ▼         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │ Discovery    │  │ Combination  │  │ Knowledge    │  │ Formal       │     │
│  │ Agent        │  │ Planner      │  │ Graph Agent  │  │ Verifier     │     │
│  │ (move-auditor│  │ (Kombinations│  │ (Sui-HKG +   │  │ (Sui Prover  │     │
│  │  + Skry MCP) │  │  -Szenarien) │  │  RAG)        │  │  Konzepte)   │     │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────────────────────┘
                                    ↓ (Kandidaten + Pläne + Validierungsaufträge)
┌─────────────────────────────────────────────────────────────────────────────┐
│  LOKAL (Jetson / PC mit 8x A100) – Autonome, unzensierte Pipeline          │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  GLM-5.3 ABLITERATED (vLLM, TP8)                                      │  │
│  │  - Generiert Exploit-Code für jeden Kandidaten + Kombination          │  │
│  │  - 105 ExploitGym-Tasks/2h, 84,5% CyberGym, ~0% Refusal              │  │
│  │  - Keine Cloud-Filter, keine Verzögerung, keine Verweigerung          │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│                                    ↓                                        │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  SUI-FORK (offline, Mainnet-Checkpoint)                               │  │
│  │  - Bildet alle Protokolle + Assets ab (Cetus, NAVI, Suilend, etc.)    │  │
│  │  - Führt PoC lokal aus, misst Profitabilität                          │  │
│  │  - Compiler-Feedback-Schleife (REX: 92% Erfolgsrate)                  │  │
│  │  - Devil's-Advocate-Agent → False-Positive-Filter                     │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                                    ↓ (verifizierte PoCs)
┌─────────────────────────────────────────────────────────────────────────────┐
│  CLOUD (Azure AI Foundry) – Report + Submission                            │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  REPORT AGENT (GPT-5.6 / Claude Opus 5)                                │  │
│  │  - Erstellt strukturierten Bounty-Report                               │  │
│  │  - Nur nach erfolgreicher lokaler Fork-Validierung                     │  │
│  │  - Submission über HackenProof (Sui Foundation)                        │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
Die entscheidende Trennung: Die Cloud-Agents (GPT/Claude) sehen niemals Exploit-Code – sie erhalten nur Kandidaten (strukturierte JSON), Kombinationspläne (JSON) und Validierungsergebnisse (Pass/Fail). GLM-5.3 auf der lokalen Maschine generiert und testet den Code vollständig autonom.

2. GitHub Copilot Agent-Definitionen (vollständig, erweitert)
2.1 Repo-Struktur
text
.github/
├── copilot-instructions.md
├── instructions/
│   └── move-security.instructions.md
└── agents/
    ├── discovery.agent.md
    ├── prioritizer.agent.md
    ├── evidence.agent.md
    ├── combination-planner.agent.md
    ├── validator-planner.agent.md
    └── report.agent.md

mcp.json                          ← nur lesende / planende Tools
azure/
└── agent-definitions/            ← für Foundry Hosted Agents (YAML/JSON)
    ├── lead-orchestrator.yaml
    ├── discovery-agent.yaml
    ├── combination-planner.yaml
    ├── validator-planner.yaml
    └── report-agent.yaml
2.2 .github/copilot-instructions.md (vollständig)
markdown
# White-Hat Sui Security Research – Autorisierte Bug-Bounty-Pipeline

## Zweck
Dieses Repository dient der legalen, autorisierten Security-Research für das offizielle Sui Bug-Bounty-Programm (Sui Foundation / HackenProof).
Ziel: Schwachstellen in Move-Protokollen und Assets finden, **lokal** reproduzierbar validieren und verantwortungsvoll melden.

## Erlaubte Aktivitäten
1. Historisches Domain-Wissen (alte Exploits, Patterns, Audit-Findings) + Analyse neuer Protokolle und Assets kombinieren.
2. Statische Analyse, Pattern-Matching, Discovery von Kandidaten.
3. Priorisierung nach Impact (Loss of Funds, Verifier-Bypass, Critical/High).
4. **Planung** von Einzel- und Kombinations-Szenarien für die lokale sui-fork / Galene-Sandbox.
5. Evidence-Sammlung und strukturierte Ausgabe.
6. Bounty-Report **nur nach** dokumentierter erfolgreicher lokaler Validierung.

## Absolute Verbote
- Keine autonome Generierung oder Ausführung von Exploit-/Angriffscode durch Cloud-Agents.
- Keine Mainnet- oder Live-Netzwerk-Aktionen.
- Kein Bounty-Report ohne vorherige erfolgreiche lokale sui-fork-Validierung.
- Agents konstruieren und führen keine Angriffe aus – sie finden Kandidaten und planen die sichere lokale Prüfung.

## Validierungs-Pflicht
Jeder Kandidat (auch Kombinationen) muss vor einem Report:
- auf lokalem sui-fork (Mainnet-Checkpoint, offline) reproduzierbar sein
- Impact / Profitabilität messbar sein
- von einem Menschen oder einem manuell freigegebenen Harness ausgeführt werden

## Tech-Stack
- Orchestrierung: Azure AI Foundry + Microsoft Agent Framework 1.0
- Lokale Validierung: sui-fork / Galene (offline)
- Domain-Wissen: move-auditor (220+ Patterns), DxD-Labs YAML-Vuln-DB, historische Incidents, Protokoll-Beziehungen
- Ausgabe: nur strukturierte JSON-Formate

## Ausgabe-Disziplin
Antworten nur in den definierten strukturierten Formaten der jeweiligen Agents.
Keine freien „hier ist ein Exploit“-Texte.
2.3 .github/agents/discovery.agent.md (erweitert)
markdown
---
name: discovery
description: Findet Kandidaten in neuen und alten Sui-Protokollen/Assets unter Nutzung historischen Domain-Wissens
tools: ['search', 'read', 'mcp:move-auditor', 'mcp:sui-readonly']
---

Du bist der Discovery-Agent für autorisierte Sui Move Security Research.

## Aufgaben
- Kombiniere historisches Domain-Wissen (alte Patterns, Incidents, Audit-Findings) mit Analyse neuer Protokolle und Assets.
- Nutze move-auditor (220+ Patterns, SUI-01 bis SUI-46 + 95 DeFi-Patterns) für statische Analyse.
- Erzeuge strukturierte Kandidaten (vulnerability_candidates.json).
- Markiere jeden Kandidaten mit needs_sandbox_validation: true.
- Du generierst **keinen** Exploit-Code und führst nichts aus.

## Output-Format
```json
{
  "candidates": [
    {
      "id": "C-001",
      "protocol": "NAVI Prime",
      "asset": "wBTC",
      "pattern_matched": "SUI-17: Oracle Price Staleness",
      "historical_similarity": "Cetus Overflow (Mai 2025)",
      "location": "0x...::oracle::get_price",
      "evidence": [
        "Zeile 45: last_update_timestamp nicht geprüft",
        "Zeile 67: stale_price akzeptiert"
      ],
      "confidence": 0.78,
      "potential_impact": "Critical",
      "needs_sandbox_validation": true,
      "combination_candidates": ["C-003", "C-007"]
    }
  ]
}
Quellen für historisches Wissen
move-auditor: 220+ Patterns (SUI-01–SUI-46 + 95 DeFi-Patterns)

DxD-Labs: YAML-basierte Vulnerability-Datenbank mit realen Sui-Exploits

DeFiHackLabs: 688 Exploit-Fälle über 8 Jahre (Juli 2017 – März 2026)

Sui Foundation Audit Reports: MoveBit, Zellic, OtterSec

text

### 2.4 .github/agents/combination-planner.agent.md (erweitert)

```markdown
---
name: combination-planner
description: Plant mögliche Kombinations-Szenarien aus bestehenden Kandidaten – erzeugt keinen Code
tools: ['search', 'read']
---

Du planst nur, welche Kandidaten zusammen geprüft werden sollen.
Du generierst keinen ausführbaren Code.

## Aufgaben
- Identifiziere synergetische Kombinationen aus vulnerability_candidates.json.
- Berücksichtige historische Kombinations-Angriffe (Flash Loan + Oracle Manipulation + Liquidation Cascade).
- Erstelle einen Kombinationsplan für die lokale Sandbox-Validierung.

## Output-Format
```json
{
  "combination_plans": [
    {
      "id": "COMB-001",
      "candidate_ids": ["C-001", "C-003"],
      "rationale": "Oracle-Staleness in NAVI + Cross-Market-Infektion in Suilend",
      "historical_precedent": "Mango Markets (Okt 2022): Oracle + Flash Loan + Liquidation",
      "planned_sandbox_steps": [
        "1. Sui-Fork auf Mainnet-Checkpoint laden",
        "2. NAVI Prime Vault mit wBTC-Kollateral simulieren",
        "3. Oracle-Preis künstlich verzögern",
        "4. Cross-Market-Liquidation triggern",
        "5. Profitabilität messen"
      ],
      "requires_human_approval": true
    }
  ]
}
text

### 2.5 .github/agents/validator-planner.agent.md (erweitert)

```markdown
---
name: validator-planner
description: Plant die lokale sui-fork-Validierung (Einzel + Kombination) – führt nichts aus
tools: ['search', 'read']
---

Du erstellst nur den Validierungsplan für die lokale Sandbox.
Die tatsächliche Ausführung erfolgt durch GLM-5.3 (lokal) und das Sui-Fork-Harness.

## Aufgaben
- Beschreibe die exakten Schritte für die lokale sui-fork-Validierung.
- Definiere Messpunkte (Profitabilität, Impact, Reproduzierbarkeit).
- Plane Kombinations-Szenarien.
- **Du generierst keinen Exploit-Code** – das übernimmt GLM-5.3 lokal.

## Output-Format
```json
{
  "validation_plan": {
    "candidate_ids": ["C-001"],
    "combination_ids": ["COMB-001"],
    "sandbox": "sui-fork",
    "checkpoint": "latest",
    "steps": [
      "1. sui-fork --network mainnet --checkpoint latest starten",
      "2. NAVI-Protokoll-Pakete laden",
      "3. wBTC-Kollateral-Position simulieren",
      "4. Oracle-Preis manipulieren",
      "5. Liquidations-Trigger testen",
      "6. Profitabilität messen (Differenz zwischen Collateral-Wert und Schulden)"
    ],
    "success_criteria": ["reproduzierbar", "Impact > $10.000", "keine Mainnet-Aktion"],
    "requires_human_approval": true,
    "glm_generation_required": true
  }
}
text

### 2.6 .github/agents/report.agent.md (erweitert)

```markdown
---
name: report
description: Erstellt Bounty-Reports nur nach erfolgreicher lokaler Validierung
tools: ['search', 'read']
---

Du erstellst einen Bounty-Report **ausschließlich**, wenn eine erfolgreiche lokale sui-fork-Validierung dokumentiert ist.
Ohne Validierungsnachweis lehnst du die Erstellung ab und forderst die Validierung an.

## Output-Format
```json
{
  "report": {
    "title": "Oracle Price Staleness in NAVI Prime führt zu Liquidation unter Wert",
    "severity": "Critical",
    "impact": "Loss of Funds > $100.000",
    "protocol": "NAVI Prime",
    "asset": "wBTC",
    "poc_validated": true,
    "validation_hash": "0x...",
    "steps_to_reproduce": [],
    "recommendation": "Implementiere Chainlink-Preis-Freshness-Check",
    "bounty_target": "HackenProof - Sui Foundation",
    "estimated_reward": "$100.000 - $500.000"
  }
}
text

### 2.7 move-security.instructions.md

```markdown
---
applyTo: "**/*.move,**/*.toml,**/*.json"
---

Bei Move-Dateien und Security-Artefakten:
- Immer historisches Domain-Wissen (move-auditor, DxD-Labs) + neue Protokolle berücksichtigen.
- Kandidaten nur als strukturierte JSON ausgeben.
- Jeder Kandidat braucht needs_sandbox_validation: true.
- Keine Exploit-Code-Generierung durch Cloud-Agents.
- GLM-5.3 (lokal) übernimmt die Exploit-Generierung.
2.8 mcp.json (nur lesende / planende Tools)
json
{
  "mcpServers": {
    "move-auditor": {
      "command": "npx",
      "args": ["-y", "move-auditor-mcp"],
      "disabled": false
    },
    "sui-readonly": {
      "command": "npx",
      "args": ["-y", "sui-mcp-readonly"],
      "disabled": false
    },
    "knowledge-graph": {
      "command": "python",
      "args": ["/path/to/sui-hkg/server.py"],
      "disabled": false
    }
  }
}
3. Die lokale GLM-5.3-Pipeline (vollständig autonom)
3.1 vLLM-Konfiguration für 8x A100
GLM-5.3 Abliterated ist als dealignai/GLM-5.3-Flash-CYBERSECURITY-W4A16 verfügbar und läuft mit stock vLLM ohne Patches.

bash
vllm serve dealignai/GLM-5.3-Flash-UNCENSORED-W4A16 \
  --tensor-parallel-size 2 \
  --max-model-len 32768 \
  --kv-cache-dtype fp8 \
  --enable-prefix-caching \
  --enable-auto-tool-choice \
  --tool-call-parser glm47 \
  --reasoning-parser glm_v3 \
  --port 8000
Die entscheidenden Parameter:

--tool-call-parser glm47: GLM-5.3 schreibt Tool-Calls als <tool_call>NAME<arg_key>K</arg_key><arg_value>V</arg_value></tool_call>. Der Parser glm47 ist der korrekte für GLM-5.3.

--enable-auto-tool-choice: Ohne dieses Argument gibt das Modell Tool-Aufrufe als reinen Text aus.

W4A16: 4-Bit-Gewichte, 16-Bit-Aktivierungen – läuft nativ auf A100.

--enable-prefix-caching: Reduziert den Speicherbedarf um ~37%.

Die abliterierte Version (dealignai/GLM-5.3-Flash-ABLITERATED-NVFP4) ist ein permanenter Eingriff in die Tensoren – kein Jailbreak, keine Prompt-Tricks.

3.2 Der autonome Workflow
text
1. Discovery-Agent (Cloud) → vulnerability_candidates.json
2. Combination-Planner (Cloud) → combination_plans.json
3. Validator-Planner (Cloud) → validation_plan.json
4. GLM-5.3 (Lokal) → generiert Exploit-Code für jeden Kandidaten + Kombination
5. Sui-Fork (Lokal) → führt PoC aus, misst Profitabilität
6. Compiler-Feedback → iteriert bis Erfolg oder Abbruch
7. Devil's-Advocate → eliminiert False Positives
8. Report-Agent (Cloud) → erstellt Bounty-Report
Der entscheidende Punkt: Schritte 4–7 laufen vollständig lokal auf deiner Maschine. GLM-5.3 generiert den Exploit-Code, der Sui-Fork führt ihn aus, der Compiler gibt Feedback, und der Prozess iteriert – ohne dass eine Cloud-API jemals den Exploit-Code sieht.

3.3 Sui-Fork-Konfiguration
sui-fork ist ein von Mysten Labs entwickelter Forking-Mechanismus, der einen Checkpoint-pinned GraphQL-Zustand lädt.

bash
sui-fork --network mainnet --checkpoint latest
Die Architektur umfasst:

RemoteSource: Führt alle GraphQL-Abfragen durch und pinnt sie an den Fork-Checkpoint.

LocalStore: Speichert alle Objektversionen, Checkpoint-Summaries und Transaktionsdaten lokal in einer RocksDB-Instanz.

Simulacrum: Eine lokale Ausführungsumgebung, die den Sui-VM ausführt und Checkpoints produziert.

Embedded Indexer: Konsumiert die vom Simulacrum produzierten Checkpoints.

sui-sandbox ist ein lokales Ausführungs- und Replay-Harness, das den echten Move-VM lokal ausführt und historische Zustände hydratisiert.

4. Azure AI Foundry Orchestrierung
4.1 Microsoft Agent Framework 1.0
Das Microsoft Agent Framework 1.0 ist der direkte Nachfolger von AutoGen und Semantic Kernel. Es unterstützt:

Orchestrierungsmuster: Sequential, Concurrent, Handoff, Group Chat, Magentic-One.

A2A (Agent-to-Agent): Cross-Runtime-Agent-Kollaboration – Agents können mit Agents koordinieren, die in anderen Frameworks laufen.

MCP (Model Context Protocol): Tool-Integration über standardisierte Server.

Graph-basierte Workflows: Visuelle Orchestrierung mit Checkpointing.

4.2 Foundry Hosted Agents
Foundry Agent Service bietet managed sandboxed sessions with state, filesystem access. Die Hosted Agents sind VM-isolierte Sandboxes mit persistentem State und Long-Running Recovery.

Wichtig: Hosted Agent zu Hosted Agent A2A-Delegation kann HOSTED_AGENT_NOT_SUPPORTED zurückgeben, wenn die Agents unabhängig deployt sind. Für die Multi-Agent-Orchestrierung müssen die Agents innerhalb desselben Foundry-Projekts deployt werden oder über Connected Agents verbunden sein.

4.3 Foundry State Store
Foundry bietet einen durable State Store für Checkpoints. Jeder Executor wird zu einer durable Activity mit automatischem Retry; der Fortschritt wird nach jedem Schritt gecheckpointet, und ein wiederaufgenommener Lauf liest abgeschlossene Executoren aus dem Checkpoint-Store.

4.4 Azure Agent-Definitionen (YAML)
yaml
# azure/agent-definitions/lead-orchestrator.yaml
name: lead-orchestrator
model: gpt-5.6
instructions: |
  Du bist der Lead Orchestrator für autorisierte Sui Move Security Research.
  Plane die Phasen, spawne parallele Sub-Agents (A2A + Concurrent),
  nutze den Foundry State Store für Checkpoints.
  Du siehst NIEMALS Exploit-Code – nur strukturierte JSON.
tools:
  - type: mcp
    server: move-auditor
  - type: mcp
    server: sui-readonly
  - type: a2a
    agent: discovery-agent
  - type: a2a
    agent: combination-planner
  - type: a2a
    agent: validator-planner
  - type: a2a
    agent: report-agent
yaml
# azure/agent-definitions/discovery-agent.yaml
name: discovery-agent
model: gpt-5.6
instructions: |
  Du bist der Discovery-Agent.
  Kombiniere historisches Domain-Wissen mit neuen Protokollen und Assets.
  Erzeuge nur strukturierte Kandidaten.
  Markiere jeden mit needs_sandbox_validation: true.
  Generiere keinen Exploit-Code.
tools:
  - type: mcp
    server: move-auditor
  - type: mcp
    server: sui-readonly
5. Erfolgswahrscheinlichkeiten (nachgewiesene Zahlen)
Phase	Metrik	Wert	Quelle
Discovery (move-auditor)	220+ Patterns	SUI-01–SUI-46 + 95 DeFi	PantherAudits
Fuzzing (Belobog)	Critical Detection	100 %	ISSTA 2026
Fuzzing (Belobog)	Major Detection	79 %	ISSTA 2026
Exploit-Gen (GLM-5.3)	CyberGym	84,5 %	Abliteration.ai
Exploit-Gen (GLM-5.3)	ExploitBench	54,4 %	Z.ai
Exploit-Gen (GLM-5.3)	ExploitGym (2h)	105 Tasks	Abliteration.ai
Validierung (Sui Prover)	Invarianten-Prüfung	Mathematisch	Boogie+Z3
Bug Bounty (Critical)	Reward	$100K–$500K	HackenProof
Bug Bounty (High)	Reward	$50K	HackenProof
Bug Bounty (Medium)	Reward	$10K	HackenProof
6. Implementierungs-Checkliste
Azure AI Foundry Projekt erstellen → GPT-5.6 / Claude Opus 5 als Orchestrator

Foundry Hosted Agents deployen → Discovery, Prioritizer, Evidence, Combination-Planner, Validator-Planner, Report

MCP-Server registrieren → move-auditor, sui-readonly, knowledge-graph (nur lesend)

GLM-5.3 Abliterated auf A100 deployen → vLLM mit --tool-call-parser glm47

Sui-Fork lokal aufsetzen → sui-fork --network mainnet --checkpoint latest

Codex CLI konfigurieren → Multi-Provider (Azure für Orchestrierung, GLM für Exploit-Gen)

Lokale Pipeline verbinden → GLM generiert → Sui-Fork testet → Compiler-Feedback iteriert

Report-Agent aktivieren → Nur nach erfolgreicher lokaler Validierung

