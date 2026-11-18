# SHADOW — Navigation und aktueller Nachweisstand

**Speicher-/Graph-Gesamtvertrag:** [Sophia, Cognee, Neo4j, Kuzu und verteilte Rollen](docs/00-EDITOR-HANDOFF.md#knowledge-plane-contract). Aktuelle ARGON-Pakete R/J/V bestätigt; historische Worktreewerte vor Nutzung mit Git abgleichen.

**Vollständiger Arbeitsvertrag:** [Architektur und Capability-Abnahmen](implementation_plan.md#complete-architecture-contract); maschinenlesbar `config/system-contracts.json#/architecture_acceptance_contract`. Vor Paketstart Caller, konkrete Umgebung, gewählte Capability-IDs und erwarteten Nachweis benennen; Hauptagent prüft den Rücklauf.


<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Desktop-Integrationscheckout `C:/Users/User/Desktop/Shadow1`; auf der VM den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und config/gcp-targets.json verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter. Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke in bestehendem Progress an Lead zurückmelden.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


<!-- SHADOW-ROOT-ROUTING BEGIN -->
## Gemeinsamer Einstieg
[Aufgabenhub](docs/00-NAVIGATION-HUB.md#task-routing) -> [Master§48](docs/00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing) -> [Plan§31.9](implementation_plan.md#integration-contract). [Progress](docs/progress.json), [Claims](docs/coordination.json), [Handoff](docs/00-EDITOR-HANDOFF.md). Root-Hub ist Wegweiser zur gemeinsamen Dokumentstruktur.
<!-- SHADOW-ROOT-ROUTING END -->


**Verbindliche Umsetzung:** [Implementierungsplan](implementation_plan.md) → [Anforderungs-/Nachweismatrix](docs/implementation-traceability.json) → [Master](docs/00-MASTER-ARCHITECTURE-PLAN.md). Aktuelle Laufstände stehen in [docs/progress.json](docs/progress.json) und [docs/reports/antigravity-latest-handoff.json](docs/reports/antigravity-latest-handoff.json).

**Dokumentationsnavigation:** Detaillierter, aktueller Agenteneinstieg und historische Quellenmatrix: [docs/00-NAVIGATION-HUB.md](docs/00-NAVIGATION-HUB.md) → [docs/00-EDITOR-HANDOFF.md](docs/00-EDITOR-HANDOFF.md) → [docs/discovery-evidence-index.json](docs/discovery-evidence-index.json).

> [!NOTE]
> Historische Kennzahlen und frühere Snapshot-Berichte bleiben ausschließlich als datierte Belege unter `docs/reports/` und `docs/history/` erhalten; maßgeblich für Cloud-/VM-Ziele ist [`config/gcp-targets.json`](config/gcp-targets.json).

Stand: 15. November 2026. Architekturgrundbuch ist der Master (`docs/00-MASTER-ARCHITECTURE-PLAN.md`); Betriebsstatus steht in `docs/progress.json`.

## 1. Kurzer Einstieg für Menschen und Agenten

1. [Fortschritt](docs/progress.json) und [Aufgaben](docs/coordination.json) lesen.
2. [Konten und Ressourcen](config/gcp-targets.json) für jeden Cloudauftrag explizit auflösen.
3. [Worktrees](WORKTREE_INDEX.json) und Ausgangscommit prüfen.
4. [Schnittstellen](config/system-contracts.json), relevante Symbole und nur den benötigten Masterabschnitt lesen.

## 2. Architektur und vollständiger Funktionsvergleich

- [Master](docs/00-MASTER-ARCHITECTURE-PLAN.md): aktueller Vorrangblock und Abschnitt 36; ältere Kapitel bleiben erhalten.
- [Ausführung und Koordination](docs/00-EXECUTION-AND-COORDINATION.md): Frameworks, Graphen, Mathematik, Cloud und Abnahmen.
- [Historisch/aktuell: Funktionsvergleich](docs/00-FUNCTION-RECONCILIATION.md) und [JSON](docs/function-reconciliation.json).
- [Rust-/Movy-Spezifikation](docs/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md): historischer Anspruch, gegen Code und Lauf prüfen.
- [VM- und Datenflussaudit](docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md): Befunde mit ihrem jeweiligen Prüfzeitpunkt lesen.
- [Graphen und Domänenwissen](docs/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md).

## 3. Geprüfter Integrationsstand

Codebasis: `f02f654c4df9d8c237c7a3188d3d928f8be7d24c`. [Cloud-CI 43451979001](https://github.com/SHADOWBASAR/Shadow1/actions/runs/43451979001) erfolgreich: Python, Rust-Hauptworkspace, Controller und Movy-Adapter. Das belegt nicht den vollständigen nativen VM-Regelkreis. Azure-Abnahme dieses Standes bleibt offen.

## 4. Quellen, Zuständigkeit und historische Navigation

Aktuelle Projektzuordnung und Ressourcenziele stehen ausschließlich in [`config/gcp-targets.json`](config/gcp-targets.json) (`shadow-511912`, `europe-west3`, `shadow-control`). Migration und Abschaltung historischer Endpunkte bleiben bei Copilot (`W1`).

Der [unveränderte frühere Hub](docs/history/2026-11-13-before-reconciliation/00-NAVIGATION-HUB.md) bewahrt alte Verweise und Behauptungen. Seine Projektzuordnung, Testsummen, Finding-Zahlen, VM-IP und Leistungswerte sind historische Angaben. Keine pauschale Live-Zertifizierung daraus ableiten.

## Liveberichte und wiedergefundener Funktionsbestand

[Plan v12.0 & v11.9: Live-Fixes `8/9` Arme `exit=0`, Anti-FP Gate `+5` (`3.211`), `:9000`+`w9`/`w10` (`11` `movy`), Vault `32..69b`, `/dev/shm` `7 %`, `4` RO Disks, SMT `43.296` Races](docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json) · [Plan v11.8: Closed-Loop Episoden/Neo4j (`6.798`/`7.992`/`3.206`, `9.236` Knoten), `10` Hydrierte Movy-Worker (`52,7 GB` RAM / `29 GB` `/dev/shm`), `4`-Parallel SMT (`18.624` Races), `cetus_clmm_specs` Prover & `skry` (`15`/`22` Fact-Dateien)](docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json) · [Plan v11.7: Live Crash-Forensik (`5.164` Witnesses), 8 Frameworks in `/usr/local/bin/`, CPU/RAM/SHM & OpenClaw Cognitive Audit](docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json) · [Plan v11.6: Vollständige Cloud-VM Unifikation (`208/208` Rust-Tests, `8/8` Worker `ZERO_PANICS`)](docs/reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json).

[VM-Canary: Berichte und Logs](docs/reports/live-canary-2026-11-13/README.md) · [Vault-Quellvergleich](docs/reports/recovery-source-comparison-2026-11-13.json). Originalberichte dauerhaft im VM- und Desktop-Shadow1; SHA256 geprüft.

[Jetson-/PC-Livebelege und gesicherte Quellen](docs/reports/jetson-recovery-inventory-2026-11-13.json): Erstsystem an heutige Verträge anpassen, siehe Wiederherstellungsauftrag §4.

[Für Grok/Editoren veröffentlichte Wiederherstellungsquellen und Rohbelege](docs/recovery-evidence/README.md).
