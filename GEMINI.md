# GEMINI.md: Project SHADOW Gemini Directives & System Context

Aktueller gemeinsamer Kanal: `docs/00-AGENT-COMMUNICATION.md`. Verbindliche aktuelle Hauptregel in `AGENTS.md` (17.11.2026) vor älteren Trackinganweisungen lesen; eigenen Empfang/Prüfintervall dort bestätigen.

Gemeinsamer aktueller Einstieg: `docs/00-EDITOR-HANDOFF.md`. Fatma-Laufzeitbestand ist Wiederherstellungsquelle; aktuelles Ziel, Datasetbindung und Belege aus Konfiguration/Fortschritt lesen.

## Gemeinsame Koordination (aktueller Nutzerauftrag, 13.11.2026)

Vor Änderungen `docs/progress.json` und `docs/system-context.json` lesen; anschließend nur den zuständigen Strang in `docs/coordination.json` und relevante Symbole laden. Der Master bleibt Architekturgrundbuch; alte Benchmark-/Erfolgsangaben sind keine aktuellen Laufnachweise. Aktuelle Projekt-/Konto-/Bucket-Zuordnung ausschließlich aus `config/gcp-targets.json`.

GitHub Copilot besitzt Migration, Cloudkopien, Abschaltung und Kostenabschluss (W1). Codex koordiniert und bearbeitet Index/CI sowie ausdrücklich beanspruchte Codepfade. Keine parallele zweite Migration. W2/W4/W5 sind ohne Claim und Laufbeleg noch nicht gestartete Rollen. DevOps-Tasks1–6 enthalten Vorgänger und Akzeptanzkriterien. Voller Ablauf: `docs/00-EXECUTION-AND-COORDINATION.md`; Schnittstellen/35Rust-Pakete: `config/system-contracts.json`.

Kandidaten, Schätzwerte und synthetische Ergebnisse nie als verifizierte Funde behandeln. Neue Änderungen müssen auf dem aktuellen gemeinsamen `main` oder einem expliziten, nachvollziehbaren Reviewbranch basieren. Historische Worktrees nicht pauschal mergen; neuere Dateien und ungesicherte Arbeit erhalten.


**Projektzuordnung:** `config/gcp-targets.json` | **Kontext:** `docs/system-context.json`
**Referenzen:** [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md) &bull; [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md) &bull; [README.md](file:///C:/Users/User/Desktop/Shadow1/README.md)

---

## 1. Autoritative Systemregeln (Dedupliziert -> AGENTS.md)
> [!NOTE]
> Die vollständige **Zero-Belobog-Doktrin**, der geschlossene **4-Phasen-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`)**, der **4D-Suchraum** (`4.060 → 796` Tripel, `373.740` Matrix, `ConcreteExecutionSeed4D`), das **UCB1 Anti-Starvation Clamping** ($\Delta \text{UCB1} \in [-0.40, -0.15]$) sowie die **Multi-Node Speicher-Topologie** (`shadow-511912.shadow_asi_arch` BigQuery `europe-west3`, `shadow-control` `/mnt/disks/shadow-data`, Ubuntu-PC Neo4j `192.168.178.41`, Jetson `192.168.178.36`, OpenClaw `ws://127.0.0.1:18789`) sind **einmalig und autoritativ in [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md)** definiert, um Doppelpflege und Widersprüche zu vermeiden.

---

## 2. Gemini-spezifische Ausführungs- & Synchronisationsdirektiven (v11.9)
1. **Kanonische Pflicht-Updates:** Nach jedem Implementierungs-, VM-Diagnose- oder Subagenten-Schritt müssen `docs/progress.json`, `docs/system-context.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `docs/00-EDITOR-HANDOFF.md`, `docs/00-MASTER-ARCHITECTURE-PLAN.md` und `implementation_plan.md` aktualisiert und per `python -m json.tool` + `git status` verifiziert werden.
2. **Cloud-VM-First & Movy Snapshot-Schutz:** Schwere Builds, Tests (v11.9 nachgewiesen: **`193/193`** VM-Rust-Tests über `rust_controller` `136`, `crates_movy_adapted` `22`, Workspace `35`; lokal `133/133`) und `9`-Arm-Framework-Läufe inkl. `Knowdit_Semantics` erfolgen direkt auf `shadow-control` (`shadow-511912`, `europe-west3-a`). Movy v0.0.4 darf niemals mit `-f` auf aktiven Output-Ordnern gestartet werden (`/dev/shm` `7 %` bei `0` Timestamp-Leak-Ordnern); PARALLAX `:9002/:9005` dient ausschließlich Stage-3-Replay (`Gate C`), nicht `/dev/shm`-Fuzz-Workern.
3. **Subagenten- & Gate-Disziplin:** Recherche- und Code-Subagenten arbeiten strikt faktisch (Web/GitHub/VM-Logs), ohne synthetische Ergebnisse oder ungeprüfte Pfade als verifiziert auszugeben. `Gate A` trennt strikt `CALIBRATION_HARNESS` von `PRODUCTION_MAINNET_DEFI`, und `Rule 9` blockiert statische Markdown-20-Katalogzeilen (`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`).
4. **Aktueller v11.9-Stand:** Siehe [v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json](file:///C:/Users/User/Desktop/Shadow1/docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json) (Vault `32..69b` wiederhergestellt, `4` RO Recovery-Disks `/mnt/ro/*`, `0` Neo4j Null-Targets bei `793` Nodes, `33.744` SMT-Races).
