# OpenClaw-Konfiguration & Codex-Integration (Recherche & Ist-Analyse)

**Stand:** 2026-11-21 | **Modus:** Read-Only-Analyse (lokale Dateien & offizielle OpenClaw-/Codex-Dokumentation)  
**Aktive OpenClaw-Version (lokal installiert & laufend):** `2026.11.5` (`C:/Users/User/.codex/openclaw-runtime/node_modules/openclaw/package.json`)

---

## 1. Exakte aktive Instanz vs. Altbestand (Windows lokal)

### Aktive SHADOW-Instanz (Gateway auf `127.0.0.1:18790`)
Laufend verifiziert über `Win32_Process`:
- **Gateway-Prozess:** `"C:\Program Files\nodejs\node.exe" C:\Users\User\.codex\openclaw-runtime\node_modules\openclaw\openclaw.mjs gateway run --port 18790` (plus `dist/process/spawn-broker/worker.js`)
- **Startkette:**
  1. `C:\Users\User\.codex\cloud-tools\setup\OpenClaw-Service.cmd` → ruft `Start-ShadowOpenClaw.ps1` auf
  2. `C:\Users\User\.codex\cloud-tools\setup\Start-ShadowOpenClaw.ps1` (und `C:\Users\User\.openclaw-shadow-clean-20261111\start-gateway.ps1`) setzen:
     - `OPENCLAW_STATE_DIR = C:\Users\User\.openclaw-shadow-clean-20261111`
     - `OPENCLAW_CONFIG_PATH = C:\Users\User\.openclaw-shadow-clean-20261111\openclaw.json`
     - DPAPI-entschlüsselte Umgebungsvariablen (`SHADOW_FOUNDRY_KEY`, `OPENCLAW_GATEWAY_TOKEN` – Werte hier geschwärzt)
     - Runtime-Einstieg: `C:\Users\User\.codex\openclaw-runtime\node_modules\openclaw\openclaw.mjs`
  3. `C:\Users\User\.codex\cloud-tools\setup\agent-runtime.json` verweist ebenfalls verbindlich auf `"openclaw_base_url": "http://127.0.0.1:18790/v1"` und `"openclaw_state_dir": "C:\\Users\\User\\.openclaw-shadow-clean-20261111"`.

### Veralteter / inaktiver Bestand (**NICHT** dort editieren!)
- `C:\Users\User\.openclaw\openclaw.json` (Port `18789`, veraltetes Schema mit `agents.list`) und `C:\Users\User\.openclaw\workspaces\shadow-*` sind **nicht** die aktive Instanz. (`C:\Users\User\.openclaw\gateway.cmd` leitet inzwischen zwar auf `OpenClaw-Service.cmd` um, aber das aktive `OPENCLAW_STATE_DIR` liegt ausschließlich unter `C:\Users\User\.openclaw-shadow-clean-20261111`).
- Im aktiven State-Dir liegt außerdem ein verwaister Ordner `C:\Users\User\.openclaw-shadow-clean-20261111\agents\openclaw\agent\openclaw-agent.sqlite` (überholt durch `agents.ownership: "explicit"`).
- **Wichtig:** Antigravitys `.agents/` im Repo (`C:/Users/User/Desktop/Shadow1/.agents/skills`) wird von OpenClaw **nicht** automatisch gelesen; OpenClaw nutzt seine eigenen Workspaces sowie `skills.load.extraDirs` (`C:\Users\User\.agents\skills`).

---

## 2. `openclaw.json`-Schema (v2026.11.5) & aktive Konfiguration

OpenClaw parst `openclaw.json` als **JSON5** mit **strikter Schema-Validierung** (unbekannte Keys oder ungültige Typen verhindern den Gateway-Start). Zwei-Ebenen-Regel: Root-Felder halten Infrastruktur/Plattform-Defaults, `agents.defaults` steuert die Agent-Loop-Defaults, `agents.entries.<agentId>` überschreibt pro Agent.

### Relevante Schema-Felder & Ist-Belegung in `C:\Users\User\.openclaw-shadow-clean-20261111\openclaw.json`

| Schema-Pfad | Bedeutung laut Doku (v2026.11.5) | Aktiver Ist-Wert in SHADOW |
|---|---|---|
| `agents.ownership` | `"explicit"` für Multi-Agent-Roster (`agents.list` und `default: true` sind veraltet/retired) | `"explicit"` |
| `agents.defaults.systemAgent.agentId` | Primärer Koordinator/System-Owner im expliziten Roster | `"shadow-coordinator"` |
| `agents.defaults.sessionStore.agentId` | Default-Session-Store-Owner | `"shadow-coordinator"` |
| `agents.defaults.workspace` | Default-Wurzel (Fallback `<state-dir>/workspace`, bei Multi-Agent `<root>/<agentId>` falls kein `entries.*.workspace` gesetzt) | Nicht gesetzt; jeder der 7 Agenten hat explizites `entries.<id>.workspace` |
| `agents.defaults.cwd` / `repoRoot` | Optionales Arbeitsverzeichnis getrennt vom Agent-Workspace (erfordert `sandbox.mode: "off"`) | **Nicht gesetzt** (Tools starten im jeweiligen OpenClaw-Workspace, nicht im Repo!) |
| `agents.defaults.bootstrapMaxChars` | Max. Zeichen **pro Bootstrap-Datei** vor Kürzung (OpenClaw-Default: `20000`) | **`6000`** (explizit in `openclaw.json` gesetzt!) |
| `agents.defaults.bootstrapTotalMaxChars` | Max. **Gesamtzeichen** über alle injizierten Bootstrap-Dateien (OpenClaw-Default: `60000`) | **`16000`** (explizit in `openclaw.json` gesetzt!) |
| `agents.defaults.contextInjection` | `"always"` (Default), `"continuation-skip"` oder `"never"` | Default (`"always"`) |
| `agents.defaults.skipBootstrap` / `skipOptionalBootstrapFiles` | Unterdrückt automatische Anlage von Bootstrap-Dateien | Nicht gesetzt |
| `agents.defaults.model` | `"provider/model"` oder `{ primary, fallbacks }` | `"shadow-foundry/gpt-6.2-astra"` |
| `agents.defaults.utilityModel` | Modellkette für Titel/Recaps/Side-Chat | `{ fallbacks: ["shadow-foundry/model-router"] }` |
| `agents.entries.<id>.model` | Pro-Agent-Modell (String = strikt ohne Fallback; Objekt `{ primary, fallbacks }` = mit Fallback) | `shadow-coordinator`: `{ primary: "google/gemini-4-argon", fallbacks: ["shadow-foundry/model-router"] }` <br> Alle 6 Spezialisten: `"shadow-foundry/model-router"` |
| `agents.defaults.subagents.allowAgents` / `entries.<id>.subagents.allowAgents` | Erlaubte Ziel-Agent-IDs für `sessions_spawn` | `["*"]` (global und bei allen 7 Agenten) |
| `agents.defaults.thinkingDefault` | Standard-Thinking-Level | `"ultra"` (aktiviert bei `sessions_spawn` zusätzlich *Proactive Sub-Agent Orchestration*) |
| `skills.load.extraDirs` | Zusätzliche Skill-Verzeichnisse (niedrigste Präzedenz) | `["C:\\Users\\User\\.agents\\skills"]` |
| `tools.profile` / `fs.workspaceOnly` / `exec` | Werkzeugzugriff & Dateischranke | `profile: "full"`, `fs.workspaceOnly: false`, `exec: { mode: "full", host: "gateway", applyPatch: { enabled: true, workspaceOnly: false } }`, `sandbox.mode: "off"` |
| `gateway.http.endpoints` | OpenAI-kompatible HTTP-Endpunkte | `chatCompletions.enabled: true`, `responses.enabled: true`, Port `18790`, `bind: "loopback"`, `auth.mode: "token"` |
| `plugins.slots.memory` & `plugins.entries` | Aktives Memory-Plugin + Erweiterungen | `memory: "memory-core"` (Dreaming aktiv), plus `active-memory`, `memory-wiki`, `workboard`, `a2a`, `knowledge`, `autoreview`, `microsoft-foundry`, `google`, `openai`, `parallel` u. a. |

> **Wichtiger Hinweis zu Agent-Beschreibungen:** `openclaw.json` v2026.11.5 hat für `agents.entries.*` **kein** `description`-Feld (nur `name`, `identity`, `workspace`, `model` usw.). Beschreibungen existieren stattdessen in:
> 1. `C:\Users\User\.openclaw-shadow-clean-20261111\workspaces\<id>\IDENTITY.md` (`Role: ...`) & `AGENTS.md`
> 2. `C:\Users\User\.agents\skills\shadow-*\SKILL.md` (YAML-Frontmatter `description:`)
> 3. `C:\Users\User\.codex\agents\shadow-*.toml` (`description = "..."` + `developer_instructions = "..."`)

---

## 3. Workspace-Bootstrap-Dateien, Ladereihenfolge & Größenlimits

### Standarddateien & Bedeutung (pro Agent unter `workspaces/<agentId>/`)
1. **`AGENTS.md`** *(Pflicht, in jeder Session & **als Einzige auch in Subagent-Sessions**)*: Operative Regeln, Arbeitsweise, Projektkarte, Tool-/Koordinationsregeln. Die `## Tools`-Sektion in `AGENTS.md` ersetzt laut v2026.11.5-Doku ein separates `TOOLS.md` für lokale Konventionen (steuert keine Tool-Rechte, nur Hinweise).
2. **`SOUL.md`** *(Standard, nur Haupt-/Direkt-Sessions)*: Persona, Ton, Werte und Haltung. **Wird in Subagent-Sessions NICHT injiziert!**
3. **`IDENTITY.md`** *(Standard, nur Haupt-/Direkt-Sessions)*: Name, Rolle, Theme, Emoji/Avatar. (Hier steht bei allen 7 Agenten bereits `Onboarding: completed by the user through Codex; no avatar or naming interview.`). **Wird in Subagent-Sessions NICHT injiziert!**
4. **`USER.md`** *(Optional, nur Haupt-/Direkt-Sessions)*: Präferenzen & Kontext des Nutzers. **Feste harte Obergrenze: `4.000` Zeichen** (kann durch `bootstrapMaxChars` nur weiter gesenkt, nie über 4.000 erhöht werden). **Wird in Subagent-Sessions NICHT injiziert!**
5. **`MEMORY.md`** *(Optional, nur private Haupt-Session)*: Kuratiertes Langzeitgedächtnis (wird von `memory-core` Dreaming Deep-Phase gepflegt). **Wird nicht in Subagent- oder Gruppen-Sessions injiziert.**
6. **`BOOTSTRAP.md`**: Einmaliges Erststart-Ritual; nach Onboarding gelöscht (in keinem der 7 SHADOW-Workspaces mehr vorhanden).
7. **NICHT Teil des normalen Bootstrap-Kontexts:**
   - `HEARTBEAT.md`: In v2026.11.5 **abgelöst** durch Cron-Automation (`openclaw doctor --fix` migriert Altbestände; `skipOptionalBootstrapFiles` akzeptiert es nur noch als No-Op).
   - `memory/YYYY-MM-DD.md`: Tägliche Logs; werden nur bei Bedarf per `memory_search` / `memory_get` geladen (Ausnahme: optionales `startupContext` nach `/new` oder `/reset`).
   - `DREAMS.md` + `memory/dreaming/*`: Ausgabe von `memory-core` Dreaming (menschenlesbares Dream Diary für die UI, **keine** direkte Bootstrap-Injektion und **keine** Promotion-Quelle).
   - `BOOT.md`: Nur aktiv, wenn der interne Hook `boot-md` explizit aktiviert ist.

### Ladereihenfolge & Prompt-Montage (`docs/concepts/system-prompt.md`)
1. **System-Prompt-Schichten** (oben = stabil über Prompt-Cache-Grenze, unten = dynamisch):
   - *Stabil:* Tooling-Disziplin → Execution Bias → Promised Work → Care → Runtime-Context-Regeln → **Workspace & Project Context (Bootstrap-Dateien)** → feste Provider-Beiträge.
   - *Dynamisch:* Verfügbare Tools, `<available_skills>` (kompakte Liste aus Name, Beschreibung, Dateipfad), Memory Recall, Model Aliases, Runtime-Metadaten (Host, OS, `repoRoot`, Session-ID), aktuelle Datum/Uhrzeit.
2. **Worktree-/CWD-Verhalten:** Läuft eine Session in einem anderen Ordner/Worktree als dem konfigurierten Agent-Workspace, wird das `AGENTS.md` des Ausführungsordners *nach* den konfigurierten Workspace-Dateien als Projektkontext angehängt; `SOUL.md`/`IDENTITY.md`/`USER.md`/`MEMORY.md` werden *nie* aus dem Ausführungsordner geladen. Da bei den 7 SHADOW-Agenten in `openclaw.json` **kein** `cwd` gesetzt ist, startet ihr Standard-CWD im jeweiligen `.openclaw-shadow-clean-20261111\workspaces\<agent>` — ohne explizite Pfadangaben in `AGENTS.md` kennen sie weder `C:/Users/User/Desktop/Shadow1` noch `C:/Users/User/Desktop/Shadow1-main` zuverlässig!
3. **Subagent-Filter (entscheidend für `@openclaw`!):**
   > *"Sub-agent sessions only inject `AGENTS.md` (other bootstrap files are filtered out to keep sub-agent context small)."* (`docs/concepts/system-prompt.md`, `docs/concepts/multi-agent.md`)
   → **Konsequenz:** Alle verbindlichen Projekt-, Worktree-, Master-, Koordinations- und Evidenzregeln **müssen in `AGENTS.md`** stehen; Regeln nur in `SOUL.md` erreichen per `sessions_spawn` gestartete Spezialisten **nicht**!
4. **Skills-Ladereihenfolge (höchste → niedrigste Präzedenz bei Namenskonflikt):**
   1. `<agent-workspace>/skills/` (z. B. `workspaces/shadow-coordinator/skills/` mit aktuell 6 Skills: `a2a-exposed-setup`, `github`, `memory-never-forget`, `self-improving-agent`, `skill-vetter`, `thinking-frameworks`)
   2. Projekt-Agent-Skills / persönliche Agent-Skills
   3. Verwaltete Skills (`<state-dir>/skills`)
   4. Bundled & aktivierte Plugin-Skills
   5. `skills.load.extraDirs` → **`C:\Users\User\.agents\skills`** (hier liegen alle 7 `shadow-*`-Rollenskills!)
   - Budget im Prompt-Index: `skills.limits.maxSkillsPromptChars` (Default bzw. pro Agent `skillsLimits.maxSkillsPromptChars`). Die `SKILL.md`-Inhalte selbst werden **on demand** per `read` geladen und zählen **nicht** gegen `bootstrapMaxChars`!

### Verifizierte Größenlimits (Ist vs. Doku)
- **OpenClaw v2026.11.5 Defaults:** `bootstrapMaxChars = 20000`, `bootstrapTotalMaxChars = 60000`, `USER.md` fest max. `4000`.
- **Aktive SHADOW-Konfiguration (`openclaw.json` Z. 177–178):**
  - `bootstrapMaxChars: 6000` (pro Datei!)
  - `bootstrapTotalMaxChars: 16000` (Summe aller injizierten Bootstrap-Dateien!)
  - `USER.md`: max. `4000` Zeichen (hartes OpenClaw-Limit).
- **Trunkierung bei Überschreitung:** OpenClaw kürzt zu große Dateien automatisch und fügt einen kurzen Hinweis ein, dass die Datei gekürzt wurde und direkt gelesen werden soll (ohne Dateinamen im Prompt zu nennen; Detaildiagnose via `/context list` oder `/context detail`).
- **Budget-Planung für `@openclaw`:** Bei aktivem `6000` / `16000`-Limit sollten pro Agent:
  - `AGENTS.md`: **~2.500–4.500 Zeichen** (sicher unter `6000`, enthält alle Pflichtregeln für Haupt- und Subagenten!)
  - `SOUL.md`: **~1.200–2.500 Zeichen**
  - `IDENTITY.md` + `USER.md`: zusammen **~400–800 Zeichen**
  - `MEMORY.md` (falls später genutzt): Puffer von ~8.000+ Zeichen bleibt frei im `16000`-Gesamtbudget.

---

## 4. Multi-Agent-, Subagent-Koordination & Session-Keys

### Session-Key-Formate
| Typ | Format | Bedeutung / Verhalten |
|---|---|---|
| Haupt-Session | `agent:<agentId>:main` | Pro-Agent-Hauptsession (`dmScope: "main"` bündelt DMs dort) |
| Subagent-Session | `agent:<agentId>:subagent:<uuid>` | Durch `sessions_spawn` erzeugte isolierte/geforkte Kind-Session; Ergebnis wird per Announce-Kette an den direkten Parent gemeldet |
| Codex-MCP-Delegation | `agent:<agentId>:delegation:<uuid>` | Von `openclaw-mcp.mjs` (`x-openclaw-session-key`) pro `openclaw_run_agent`-Aufruf erzeugt. **Hinweis:** Die HTTP-API `/v1/chat/completions` lehnt reservierte Präfixe (`subagent:`, `cron:`, `acp:`) mit `HTTP 400` ab; deshalb nutzt `openclaw-mcp.mjs` `:delegation:<uuid>`. |
| Expliziter Modell-Check | `agent:*:explicit:model-run-<uuid>` | Kurzlebig (24h Aufbewahrung unter Druck) |

Session-Persistenz pro Agent: `C:\Users\User\.openclaw-shadow-clean-20261111\agents\<agentId>\agent\openclaw-agent.sqlite`.

### Multi-Agent- & Subagent-Koordinationsmechanik
- **Tooling:**
  - `agents_list`: listet spawn-fähige Agenten (`subagents.allowAgents` = `["*"]` bei allen 7 SHADOW-Agenten).
  - `sessions_spawn`: startet asynchron Kind-Session (`agentId`, `task`, `cwd`, `worktree`, `context: "isolated" | "fork"`, `runTimeoutSeconds`, `cleanup`). **Standard:** `context: "isolated"` (spart Tokens). `delegationMode` ist in `main`-Sessions standardmäßig `"prefer"`, sonst `"suggest"` (Prompt-Steuerung, kein harter Scheduler).
  - `sessions_send` / `sessions_history` / `sessions_list` / `sessions_yield` / `subagents`: cross-agent Nachrichten und Verlaufsabruf (standardmäßig `tools.sessions.visibility: "all"` und `tools.agentToAgent.enabled: true`).
- **Tiefen- & Parallelitäts-Defaults:** `maxSpawnDepth = 5` (Depth 1–4 können weiter spawnen, Depth 5 ist Leaf; bei `shadow-coordinator` als einzigem Orchestrator sollten Spezialisten selbst **nicht** rekursiv weiterdelegieren, wie auch die Codex-`.toml`-Dateien verlangen), `maxChildrenPerAgent = 5`, `maxConcurrent = 8` (Swarm-Collector-Lane: `tools.swarm.maxConcurrent = 32`).
- **Plugin-Workboard & Wiki:** `workboard` (`workboard_claim`, `workboard_read`, `workboard_complete` etc.) und `memory-wiki` sind in `openclaw.json` aktiviert; `memory-wiki` nutzt ohne `vault.scope: "agent"` ein globales Vault, während Builtin-Memory (`memory_search`) strikt pro Agent isoliert ist.

---

## 5. Wie Codex OpenClaw lädt (Codex-Integration lokal)

Codex und OpenClaw laufen als **zwei getrennte Laufzeiten**, die über Konfiguration + MCP gekoppelt sind:

1. **Codex-Hauptkonfiguration (`C:\Users\User\.codex\config.toml`):**
   - Definiert globale Model-Provider (`shadow_foundry` → `http://127.0.0.1:18766/v1`, `shadow_foundry_native` → Azure-Foundry-URL), Sandbox (`danger-full-access`), und den MCP-Server `[mcp_servers.shadow_openclaw]`:
     - `command = powershell.exe -NoProfile -File C:\Users\User\.codex\cloud-tools\setup\Start-OpenClawMcp.ps1`
     - `enabled = true`, `tool_timeout_sec = 660`
     - `openclaw_run_agent` und `codex_run_agent` stehen auf `approval_mode = "approve"`.
2. **Codex-Profile (`C:\Users\User\.codex\shadow-*.config.toml`):**
   - Eigenständige Profil-Dateien (z. B. `shadow-foundry.config.toml`, `shadow-foundry-sol.config.toml`), per `codex --profile <name>` überlagert.
   - **Achtung:** `shadow-foundry.config.toml` (Z. 186–187) setzt `[mcp_servers.shadow_openclaw] disabled_tools = ["codex_run_agent"]`, sodass dort nur `openclaw_run_agent` aktiv bleibt.
3. **Projekt-lokale Codex-Configs in beiden Worktrees:**
   - `C:\Users\User\Desktop\Shadow1\.codex\config.toml` und `C:\Users\User\Desktop\Shadow1-main\.codex\config.toml` (aktuell identisch, je 17 Zeilen) binden `[mcp_servers.sui-shadow-audit-local]` (`Shadow1\.venv\Scripts\python.exe -m sui_audit_workflow.mcp_server`) ein.
   - **Codex-Präzedenz:** CLI-Flags (`-c`, `--profile`) > Projekt-`.codex/config.toml` > Profil-`.config.toml` > `~/.codex/config.toml`.
4. **Die MCP-Brücke (`Start-OpenClawMcp.ps1` → `C:\Users\User\.codex\cloud-tools\setup\openclaw-mcp.mjs`):**
   - **`openclaw_run_agent(agent, task, timeout_seconds)`:** Lädt Token + `agent-runtime.json`, sendet HTTP `POST http://127.0.0.1:18790/v1/chat/completions` mit `model: "openclaw/<agent>"` und `x-openclaw-session-key: agent:<agent>:delegation:<uuid>`. **Hierbei läuft der Agent vollständig im OpenClaw-Gateway** mit OpenClaw-Workspace-Bootstrap (`workspaces/<agent>/*`) und OpenClaw-Skills (`~/.agents/skills`).
   - **`codex_run_agent(agent, task, workspace, profile, allow_write)`:** Spawnt `codex.exe --no-daemon --profile <profile> exec --ephemeral --json --sandbox <read-only|workspace-write> -C <workspace> -`. **Hierbei läuft Codex CLI direkt** im übergebenen `<workspace>` und lädt die Repo-`AGENTS.md` + Codex-Configs (nicht den OpenClaw-Workspace!).
   - Zusätzlich existiert `C:\Users\User\.codex\cloud-tools\setup\mcp-call.mjs` als CLI-Hilfsaufrufer für `openclaw`, `gcloud`, `azure`, `devops`.
5. **Codex-native Subagent-Definitionen (`C:\Users\User\.codex\agents\shadow-*.toml`):**
   - 7 TOML-Dateien (`shadow-coordinator.toml`, `shadow-azure-devops.toml`, `shadow-evidence-reviewer.toml`, `shadow-framework-engineer.toml`, `shadow-gcp-operator.toml`, `shadow-indexer.toml`, `shadow-knowledge-engineer.toml`).
   - Sie verweisen auf `~/.agents/skills/shadow-<role>/SKILL.md` und `docs/progress.json`, kennen aber weder beide Worktrees noch `docs/00-MASTER-ARCHITECTURE-PLAN.md` oder `docs/coordination.json#/current_execution`!
6. **Codex-Repo-`AGENTS.md`:**
   - `~/.codex/AGENTS.md` existiert **nicht** (`False`).
   - Beide Worktrees haben eigene, leicht unterschiedliche `AGENTS.md`:
     - `C:\Users\User\Desktop\Shadow1\AGENTS.md` (`feat/movy-01-06-integration`, `bd411f8`)
     - `C:\Users\User\Desktop\Shadow1-main\AGENTS.md` (`main`, `0ab16ba`)

---

## 6. Ist-Inventar der 7 aktiven OpenClaw-Agenten & erkannte Lücken

Alle 7 Workspaces liegen unter `C:\Users\User\.openclaw-shadow-clean-20261111\workspaces\<agentId>\`. Keiner hat derzeit `TOOLS.md`, `HEARTBEAT.md`, `BOOTSTRAP.md` oder `MEMORY.md` (nur `AGENTS.md`, `SOUL.md`, `IDENTITY.md`, `USER.md`, `DREAMS.md` + `memory/`).

| Agent-ID | Primär-Modell (+ Fallback) | `AGENTS.md` (Zeichen) | `SOUL.md` (Zeichen) | `IDENTITY`+`USER` | Summe injiziert (Limit 16.000) | Zugehöriger Skill (`~/.agents/skills/`) |
|---|---|---:|---:|---:|---:|---|
| `shadow-coordinator` | `google/gemini-4-argon` (`shadow-foundry/model-router`) | 2.169 | 1.527 | 400 | 4.096 | `shadow-coordinator/SKILL.md` (3.388 Z.) |
| `shadow-framework-engineer` | `shadow-foundry/model-router` | 1.040 | 1.527 | 407 | 2.974 | `shadow-framework-engineer/SKILL.md` (1.951 Z.) |
| `shadow-knowledge-engineer` | `shadow-foundry/model-router` | 1.009 | 1.527 | 407 | 2.943 | `shadow-knowledge-engineer/SKILL.md` (2.726 Z.) |
| `shadow-indexer` | `shadow-foundry/model-router` | 1.010 | 1.527 | 407 | 2.933 | `shadow-indexer/SKILL.md` (1.942 Z.) |
| `shadow-evidence-reviewer` | `shadow-foundry/model-router` | 1.010 | 1.527 | 407 | 2.943 | `shadow-evidence-reviewer/SKILL.md` (2.980 Z.) |
| `shadow-gcp-operator` | `shadow-foundry/model-router` | 1.115 | 1.527 | 407 | 3.043 | `shadow-gcp-operator/SKILL.md` (3.168 Z.) |
| `shadow-azure-devops` | `shadow-foundry/model-router` | 1.036 | 1.527 | 407 | 2.964 | `shadow-azure-devops/SKILL.md` (2.743 Z.) |

### Konkrete Mängel am Ist-Zustand
1. **Einseitiger Worktree-Fokus:** Alle 7 `AGENTS.md` nennen nur `Project: C:\Users\User\Desktop\Shadow1`. Der zweite aktive Worktree `C:\Users\User\Desktop\Shadow1-main` (Branch `main`) fehlt komplett.
2. **Fehlende/inkonsistente Steuerdokument-Anker:**
   - `shadow-coordinator/AGENTS.md` nennt nicht einmal `docs/00-MASTER-ARCHITECTURE-PLAN.md` explizit, noch `docs/00-NAVIGATION-HUB.md`, `docs/00-EDITOR-HANDOFF.md#current-dispatch`, `docs/coordination.json#/current_execution` oder `docs/progress.json`.
   - Die 6 Spezialisten-`AGENTS.md` nennen nur `docs/00-MASTER-ARCHITECTURE-PLAN.md`, aber nicht Hub, Handoff, `coordination.json#/current_execution`, `progress.json` oder `docs/00-AGENT-COMMUNICATION.md`.
   - Einige der `~/.agents/skills/shadow-*/SKILL.md` (z. B. `shadow-coordinator`, `shadow-framework-engineer`) verweisen zwar auf `#current-dispatch` und `ANTIGRAVITY-VM-EXECUTION-HANDOFF`, werden aber nur *on demand* nachgeladen – nicht automatisch beim Bootstrap!
3. **Generisches `SOUL.md`:** Alle 7 Agenten haben exakt dasselbe generische 1.527-Zeichen-Default-Template (`"Remember you're a guest..."`, `"Save this file at the workspace root as SOUL.md"`).
4. **Fehlende Architektur-/Schutzregeln in den Spezialisten-`AGENTS.md`:**
   - Zielarchitektur (**Python = Kognition/Graph/Gedächtnis/UCB-Auswahl**; **Rust/Movy = schlanke schnelle Ausführung**; **Verbot neuer unverdrahteter Rust-Crates/Module** ohne belegten Aufrufer + Test + Coordinator-Freigabe) steht nicht in den `AGENTS.md` der Spezialisten.
   - Single-Writer-Regel (disjunkte Claims durch Coordinator in `docs/coordination.json`, genau ein Writer pro Datei/Service/DB) fehlt in den 6 Spezialisten-`AGENTS.md`.
   - Strenge Trennung **E1 (Hinweis) / E2 (technischer Nachweis) / E3 (Bounty-tauglich)** sowie defensive Meldepflicht und Verbot unautorisierter VM-/DB-Mutationen fehlen bzw. stehen nur bruchstückhaft in einzelnen Skills.
5. **Veraltete kognitive Vier-Phasen-Pflicht in Spezialisten-`AGENTS.md`:** Alle 6 Spezialisten-`AGENTS.md` enthalten noch `"Follow Cognitive 1 recall, Cognitive 2 planning, Exec, Cognitive 3 evidence feedback"`, was laut Repo-`AGENTS.md` (Korrektur Original 06) **keine** starre Pflichtarchitektur sein darf, sondern adaptiv umgesetzt werden muss!

---

## 7. Was genau wo geändert werden muss (Handlungsempfehlung für `@openclaw`)

### Unbedingt ändern (im erlaubten Schreibbereich von `@openclaw`)
1. **Alle 7 `AGENTS.md` unter `C:\Users\User\.openclaw-shadow-clean-20261111\workspaces\<agentId>\AGENTS.md`** *(höchste Priorität, da sie als einzige Datei sowohl in Haupt- als auch in Subagent-Sessions injiziert wird!)*:
   - **Budget:** je **2.500–4.500 Zeichen** (sicher unter `bootstrapMaxChars = 6000` und `bootstrapTotalMaxChars = 16000`).
   - **Pflichtinhalte pro Agent:**
     1. **Rolle & harte Grenzen** (inkl. Read-only für Reviewer/Indexer ohne Schreibauftrag; keine rekursive Delegation durch Spezialisten; Entfernung der starren `"Cognitive 1..3"`-Floskel zugunsten adaptiver Steuerung).
     2. **Projektkarte (beide Worktrees + Steuerdokumente):**
        - Integration-Worktree: `C:/Users/User/Desktop/Shadow1` (Branch `feat/movy-01-06-integration`)
        - Main-Worktree: `C:/Users/User/Desktop/Shadow1-main` (Branch `main`) — fremde Dirty-Änderungen in beiden Worktrees strikt erhalten, Branch vor Schreibzugriff prüfen!
        - Einziger Auftragszeiger: `docs/coordination.json#/current_execution` & `docs/00-EDITOR-HANDOFF.md#current-dispatch`
        - Einzige Architekturquelle: `docs/00-MASTER-ARCHITECTURE-PLAN.md` (inkl. Master-Synthese-/Fehler-/Fehlend-Anker `#master-synthesis-20261121` nach `@master`-Abschluss)
        - Einstieg & Laufstand: `docs/00-NAVIGATION-HUB.md#task-routing`, `docs/progress.json`, `docs/00-AGENT-COMMUNICATION.md`, `implementation_plan.md` (V13/V14, Wiederherstellungsvertrag A–J).
     3. **Zielarchitektur:** Python = Kognition/Strategie/UCB/Graph/Gedächtnis (Sophia III, Cognee ECL, Kùzu AST/CFG/CPG W1–W11, tree-sitter-move, Revela, Neo4j L3, Domänenwissen, kombinierte Alt-/Neu-/Mehrprotokoll-Suche); Rust/Movy v0.0.4 + orthogonale Verifier = schnelle Ausführung; Zero-Belobog (Belobog nur historisch); **keine neuen Rust-Crates/Module** ohne nachgewiesenen Aufrufer + Test + Coordinator-Freigabe.
     4. **Koordination & Single-Writer:** Coordinator vergibt disjunkte Datei-/Ressourcen-Claims vor Schreibarbeit; genau 1 Writer pro Datei/Service/DB; Rückmeldung an Coordinator mit `Worktree/Branch/HEAD`, geänderten Pfaden, echtem Aufrufer/I/O, ausgeführtem Test + Ergebnis und offenen Lücken.
     5. **Evidenz & Sicherheit:** E1 / E2 / E3 strikt trennen; nichts erfinden; defensive verantwortungsvolle Meldung; keine VM-/DB-/Cloud-/Produktionsmutation ohne explizite Inhaber-Freigabe; Secrets niemals ausgeben.
2. **Alle 7 `SOUL.md` unter `C:\Users\User\.openclaw-shadow-clean-20261111\workspaces\<agentId>\SOUL.md`:**
   - Generisches Chatbot-Template ersetzen durch kurze, scharfe **SHADOW-Rollenpersona & Arbeitsethos** (~1.000–2.000 Zeichen, passend zur jeweiligen Spezialisten-/Coordinator-Rolle). Operativ notwendige Regeln **zusätzlich** immer in `AGENTS.md` halten (wegen Subagent-Filter).
3. **Rollen-Beschreibungen / `IDENTITY.md` (und optional Abgleich der Skills):**
   - `workspaces/<agentId>/IDENTITY.md` (`Role:`-Zeile präzisieren, Onboarding-Vermerk beibehalten).
   - Prüfen, ob innerhalb des Auftrags auch die **externen** Skill-Beschreibungen in `C:\Users\User\.agents\skills\shadow-*\SKILL.md` (von OpenClaw über `extraDirs` geladen) und/oder `C:\Users\User\.codex\agents\shadow-*.toml` (`description` / `developer_instructions`) konsistent mitgezogen werden sollen; falls `.codex/agents/*.toml` oder `.agents/skills/*` außerhalb des OpenClaw-Workspace-Scopes bleiben sollen, mindestens in der Übergabe als Synchronisations-Hinweis für `@coordinator` festhalten. *(Hinweis: In `openclaw.json` selbst gibt es kein `description`-Textfeld für Agenten.)*

### Strikte Verbote für `@openclaw` (nicht anfassen!)
- **Nicht ändern:** `C:\Users\User\.openclaw-shadow-clean-20261111\openclaw.json` (Gateway, Modelle/Router, Tool-ACLs, Plugins, MCP), `C:\Users\User\.codex\config.toml`, DPAPI-Dateien, `.openclaw/` (Legacy).
- **Nicht neu starten:** OpenClaw Gateway (`PID 17504`) oder Agenten.
- **Nicht ändern:** Dateien innerhalb `C:\Users\User\Desktop\Shadow1` oder `Shadow1-main`.
- **Vor Änderungen:** Vollständiges Backup inkl. SHA-256 nach `C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/openclaw_backup_20261121/`.

---

## 8. Quellen (Offizielle Doku + verifizierte lokale Dateien)

### Online / Offizielle OpenClaw- & Codex-Dokumentation
- OpenClaw GitHub Repository: https://github.com/openclaw/openclaw
- OpenClaw Configuration & `agents.entries` / Bootstrap-Limits:
  - https://docs.openclaw.ai/gateway/configuration
  - https://docs.openclaw.ai/gateway/config-agents/workspace-and-bootstrap (`docs/gateway/config-agents/workspace-and-bootstrap.md` lokal in `node_modules/openclaw/docs/`)
  - https://docs.openclaw.ai/gateway/config-agents/entries-and-multi-agent (`docs/gateway/config-agents/entries-and-multi-agent.md`)
  - https://docs.openclaw.ai/gateway/config-agents/models (`docs/gateway/config-agents/models.md`)
  - https://docs.openclaw.ai/gateway/config-agents/sessions (`docs/gateway/config-agents/sessions.md`)
- OpenClaw Workspaces, System Prompt, Multi-Agent & Sessions:
  - https://docs.openclaw.ai/concepts/agent-workspace (`docs/concepts/agent-workspace.md`)
  - https://docs.openclaw.ai/concepts/system-prompt (`docs/concepts/system-prompt.md` — u. a. Subagent-`AGENTS.md`-Filter & Budget-Tabelle)
  - https://docs.openclaw.ai/concepts/multi-agent (`docs/concepts/multi-agent.md`)
  - https://docs.openclaw.ai/concepts/session (`docs/concepts/session.md`)
  - https://docs.openclaw.ai/concepts/dreaming (`docs/concepts/dreaming.md` — `DREAMS.md`)
- OpenClaw Subagents, Skills & OpenAI HTTP API:
  - https://docs.openclaw.ai/tools/subagents (`docs/tools/subagents.md`, `docs/tools/subagents/tool-reference.md`, `docs/tools/subagents/nesting.md`)
  - https://docs.openclaw.ai/tools/skills (`docs/tools/skills-config.md`)
  - https://docs.openclaw.ai/gateway/openai-http-api (`docs/gateway/openai-http-api.md` — `x-openclaw-session-key`)
  - `docs/specs/codex-supervision.md` (lokal im Runtime-Paket)
- OpenAI Codex CLI & `AGENTS.md`:
  - https://agents.md/
  - https://github.com/openai/codex (`config.toml`, Profile `*.config.toml`, `[mcp_servers]`, `AGENTS.md`)

### Verifizierte lokale Pfade (Read-Only geprüft, Secrets geschwärzt)
- `C:/Users/User/.codex/cloud-tools/setup/Start-ShadowOpenClaw.ps1`
- `C:/Users/User/.codex/cloud-tools/setup/OpenClaw-Service.cmd`
- `C:/Users/User/.codex/cloud-tools/setup/Start-OpenClawMcp.ps1`
- `C:/Users/User/.codex/cloud-tools/setup/openclaw-mcp.mjs`
- `C:/Users/User/.codex/cloud-tools/setup/agent-runtime.json`
- `C:/Users/User/.codex/cloud-tools/setup/mcp-call.mjs`
- `C:/Users/User/.openclaw-shadow-clean-20261111/openclaw.json` & `start-gateway.ps1`
- `C:/Users/User/.openclaw-shadow-clean-20261111/workspaces/shadow-{coordinator,framework-engineer,knowledge-engineer,indexer,evidence-reviewer,gcp-operator,azure-devops}/*`
- `C:/Users/User/.codex/config.toml`, `C:/Users/User/.codex/shadow-foundry.config.toml`, `C:/Users/User/.codex/agents/shadow-*.toml`
- `C:/Users/User/.agents/skills/shadow-*/SKILL.md`
- `C:/Users/User/Desktop/Shadow1/.codex/config.toml` & `AGENTS.md`
- `C:/Users/User/Desktop/Shadow1-main/.codex/config.toml` & `AGENTS.md`
