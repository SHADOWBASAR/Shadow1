# 04 — Antigravity Desktop, Antigravity IDE & CLI: Tunneling, Sidecar (`agentapi`) & Direkte MCP-Steuerung

> **Verifiziert über:** Google Developer Knowledge MCP (`gdk` -> `documents/antigravity.google/docs/remote-control`, `documents/antigravity.google/docs/mcp`, `documents/antigravity.google/docs/sidecars`, `documents/antigravity.google/docs/ide/extensions/vscode`) sowie lokale Binary- & Prozess-Inspektion durch [`shadow-fast-worker`](conversation://de941b7d-eac3-45b3-adea-0186f81fd313).

---

## 1. Warum Antigravity Desktop und Antigravity IDE getrennte Ordner haben — und wie sie verbunden werden

Auf dieser Workstation laufen zwei getrennte Oberflächen-Binaries mit eigenen lokalen State-Verzeichnissen:

| Oberfläche | Binary-Pfad & aktive Ports | Lokaler State & Chat-Speicher | MCP-Konfigurationsquelle |
| :--- | :--- | :--- | :--- |
| **Antigravity Desktop (App)** | `C:\Users\User\AppData\Local\Programs\antigravity\Antigravity.exe` (PID `19356`, Ports `58143`, `62649`) + `language_server.exe` (PID `20692`, Ports `64361`, `64362`) | `C:\Users\User\AppData\Roaming\Antigravity` + `C:\Users\User\.gemini\antigravity\brain\<id>\` | `~/.gemini/config/mcp_config.json` (Global) + `<workspace>/.agents/mcp_config.json` |
| **Antigravity IDE (VS Code Basis)** | `Antigravity IDE` / VS Code Extension `Google.google-antigravity` + `code-tunnel.exe` (`1.141.2`) | `C:\Users\User\AppData\Roaming\Antigravity IDE` (`state.vscdb`) + `C:\Users\User\.gemini\tmp\antigravity-ide\chats\*.jsonl` | `~/.gemini/config/mcp_config.json` (Global) + `<workspace>/.agents/mcp_config.json` (+ `.vscode/mcp.json` für VS Code Native) |
| **Antigravity CLI (`agy`)** | `C:\Users\User\AppData\Local\agy\bin\agy.exe` | `C:\Users\User\.gemini\antigravity-cli\log\` | `~/.gemini/config/mcp_config.json` (Global) + `<workspace>/.agents/mcp_config.json` |

---

## 2. Drei verifizierte Tunneling- & Brücken-Mechanismen (Desktop <-> IDE <-> Cloud)

### Mechanismus A: Antigravity Native Remote Control Tunnel (`agy remote-control` & Desktop App)
Laut offizieller Dokumentation (`documents/antigravity.google/docs/remote-control`) baut Antigravity einen ausgehenden Reverse-Tunnel zu Googles Relay-Infrastruktur auf:
1. **Antigravity Desktop App**: Ist in [`C:\Users\User\.gemini\config\config.json`](file:///C:/Users/User/.gemini/config/config.json#L108-L109) bereits aktiv:
   ```json
   "remoteControlEnabled": true,
   "remoteControlHostname": "desktop-q0jlin8-super-vector"
   ```
2. **Antigravity CLI Headless Daemon (`agy.exe`)**: Registriert einen dauerhaften Windows-Hintergrunddienst (Scheduled Task), der das gesamte Projekt `C:\Users\User\Desktop\Shadow1` als steuerbaren Remote-Tunnel bereitstellt:
   ```powershell
   & "C:\Users\User\AppData\Local\agy\bin\agy.exe" remote-control start --name "shadow-workstation"
   & "C:\Users\User\AppData\Local\agy\bin\agy.exe" remote-control status
   ```
3. **Interaktiver Sitzungs-Tunnel**: In jeder `agy`-Sitzung startet `/remote-control` (oder `agy --remote-control`) sofort einen Live-Bidirektional-Tunnel (`https://antigravity.google.com/r/<instance-id>?p=c%2F<conversation-id>`).

### Mechanismus B: VS Code / Antigravity IDE Tunnel (`code-tunnel.exe`)
Für die VS-Code-basierte IDE liegt die Standalone-Tunnel-Binary unter `C:\Users\User\AppData\Local\Programs\Microsoft VS Code\bin\code-tunnel.exe` (Version `1.141.2`):
- **Remote Tunnel starten (ohne Port-Forwarding)**:
  ```powershell
  & "C:\Users\User\AppData\Local\Programs\Microsoft VS Code\bin\code-tunnel.exe" tunnel --name "shadow-ide-tunnel" --accept-server-license-terms
  ```
- **Lokalen Web-Server für Browser/Agent-Steuerung starten (`serve-web`)**:
  ```powershell
  & "C:\Users\User\AppData\Local\Programs\Microsoft VS Code\bin\code-tunnel.exe" serve-web --host 127.0.0.1 --port 8088 --without-connection-token
  ```
- **Agent-Host-Sessions verwalten**:
  ```powershell
  & "C:\Users\User\AppData\Local\Programs\Microsoft VS Code\bin\code-tunnel.exe" agent --help
  ```

### Mechanismus C: Offizieller Antigravity Sidecar + `agentapi` Bridge (`documents/antigravity.google/docs/sidecars`)
In Antigravity 2.0 können Hintergrundprozesse, IDEs und externe Agenten (OpenClaw, ADK, Codex CLI) über **Sidecars** (`~/.gemini/config/sidecars/<id>/sidecar.json`) und das eingebaute CLI-Tool **`agentapi`** direkt mit Antigravity-Konversationen kommunizieren:
- **Neue Konversation aus IDE / Skript / Sidecar starten**:
  ```bash
  agentapi new-conversation "Führe Modul X gemäss docs/00-NAVIGATION-HUB.md aus"
  ```
- **Nachricht direkt in eine laufende Konversation (z.B. diesen Chat `ec48a08d-8e53-48bc-b11d-496b91ef39ff`) senden**:
  ```bash
  agentapi send-message ec48a08d-8e53-48bc-b11d-496b91ef39ff "Status-Update vom IDE/ADK-Worker"
  ```

---

## 3. Direkte MCP-Nutzung & Aktivierung aller deaktivierten MCP-Server

### Warum 4 MCP-Server zuvor keine Tools im Prompt zeigten
Die Untersuchung durch [`shadow-fast-worker`](conversation://de941b7d-eac3-45b3-adea-0186f81fd313) ergab:
- Die Tool-Schemas in `C:\Users\User\.gemini\antigravity\mcp\` waren **vollständig auf der Festplatte vorhanden**:
  - `azure-mcp-server`: **72 Tool-Schema-Dateien**
  - `github-mcp-server`: **26 Tool-Schema-Dateien**
  - `datacloud_spanner_remote`: **16 Tool-Schema-Dateien**
  - `datacloud_bigquery_remote`: **9 Tool-Schema-Dateien**
- Sie wurden nur deshalb ohne Tools aufgelistet, weil in [`C:\Users\User\.gemini\config\mcp_config.json`](file:///C:/Users/User/.gemini/config/mcp_config.json) `"disabled": true` gesetzt war!

### Durchgeführte Aktivierung über `agy.exe mcp enable`
Über die offizielle CLI (`C:\Users\User\AppData\Local\agy\bin\agy.exe`) wurden alle 4 Server aktiviert:
```powershell
& "C:\Users\User\AppData\Local\agy\bin\agy.exe" mcp enable azure-mcp-server
& "C:\Users\User\AppData\Local\agy\bin\agy.exe" mcp enable github-mcp-server
& "C:\Users\User\AppData\Local\agy\bin\agy.exe" mcp enable datacloud_bigquery_remote
& "C:\Users\User\AppData\Local\agy\bin\agy.exe" mcp enable datacloud_spanner_remote
```
Zusätzlich wurde [`C:\Users\User\Desktop\Shadow1\.agents\mcp_config.json`](file:///C:/Users/User/Desktop/Shadow1/.agents/mcp_config.json) erstellt, sodass **Antigravity Desktop**, **Antigravity IDE**, **Antigravity CLI (`agy`)** und das **Antigravity Python SDK** im Workspace `Shadow1` automatisch exakt dieselben MCP-Server laden.
