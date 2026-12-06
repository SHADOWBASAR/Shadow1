# Historische Planfassungen & Versionen-Inventar (Project SHADOW)

Dieses Verzeichnis dokumentiert die bekannten historischen Fassungen des Implementierungsplans sowie deren Rollen, Dateigrößen und Beziehungen zueinander (Stand: PKG-74, 2026-12-06).

## Die 6 bekannten Planversionen

| # | Planfassung / Pfad | Größe (Bytes) | Stand (UTC+1) | Zeilenenden | Rolle & Kontext |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **1** | **Kanonischer Masterplan v15.0**<br>`C:\Users\User\Desktop\Shadow1\implementation_plan.md` | 882.717 B (~862 KB) | 30.11.2026 17:41 | LF (`\n`) | **Kanonische Hauptfassung** (Kapitel 1–37) im primären Desktop-Entwicklungs-Workspace. Alle operativen Bezüge richten sich nach dieser Datei. |
| **2** | **Gate-Worktree-Fassung**<br>`C:\Users\User\Desktop\Shadow1-PKG28C-Uebergabe\implementation_plan.md` | 887.330 B (~867 KB) | 30.11.2026 21:32 | CRLF (`\r\n`) | **Inhaltlich identisch mit Fassung 1** (0 Zeilen Diff nach EOL-Normalisierung). Entstanden durch Windows-CRLF-Resave (+4.613 Bytes `\r`) im separaten Gate-/CI-Worktree. |
| **3** | **Historische v13.0 (Kapitel 1–31)**<br>`docs/plans/history/implementation_plan_v13.0_ch1-31.md`<br>*(Kopie von `C:\Users\User\Desktop\implementation_plan33.md`)* | 383.060 B (~374 KB) | 16.11.2026 21:53 | LF / CRLF | **Historische Baseline v13.0** vor Einführung und Auslagerung der modularen Kapitel 32–37. Dient als Nachweis der ursprünglichen Planungsstruktur vor der Schwarm-Skalierung. |
| **4** | **Antigravity Brain UI-Integration**<br>`0c5ec553-ae9e-4738-aead-7f562b3ab4c4\implementation_plan.md` | 95.427 B (~93 KB) | 27.11.2026 15:32 | LF / CRLF | Teilplan zur Integration des Antigravity Schwarm-UI, Board-Anbindung (69 Nachrichten) und Offloading von Brain `0c5ec553`. |
| **5** | **Antigravity Brain Vor-Schwarm-Architektur**<br>`fde26d1e-10ed-4d0b-9954-264020de7a88\implementation_plan.md` | 387.062 B (~378 KB) | 17.11.2026 14:24 | LF / CRLF | Vor-Schwarm-Architekturfassung (v13.x Übergang); Brücke zwischen frühem Movy-Stand und der Etablierung des 5-Abteilungs-Modells. |
| **6** | **Antigravity Brain Movy-Integration & Pre-Swarm-Freeze**<br>`f1926db1-6df4-40ef-88ce-43e63fb72646\implementation_plan.md`<br>*(bzw. `ctrldocs_backup_20261121\implementation_plan.md`)* | 263.497 B (~257 KB) /<br>702.956 B (~686 KB) | 15.11.2026 17:45 /<br>21.11.2026 19:33 | LF / CRLF | Mid-November Movy-Integrationsplan nach Ausmusterung von Belobog bzw. vollständiges Kontroll-Backup vor dem 21.11.-Schwarmstart. |

## Navigation & Einordnung

- **Aktive Navigation:** Statt des Lesens des gesamten `> 880 KB`-Plans v15.0 erfolgt der Zugriff O(1) über [`docs/00-CAPABILITY-TRACE-INDEX.md`](../../00-CAPABILITY-TRACE-INDEX.md) und die modularen Kapitel [`docs/plans/sections/README.md`](../sections/README.md) (`CAP32–CAP37`).
- **Audit-Befund zu Altforderungen:** Frühere Großbehauptungen in historischen Plänen (z. B. 38 Mrd. Belobog-Instruktionen trotz 15.931 leerer Ordner) sind unbelegte Zählerstände ohne validierte Sicherheitsfunde. Details siehe [`docs/reports/2026-12-06-capability-recovery-audit.md`](../../reports/2026-12-06-capability-recovery-audit.md).
