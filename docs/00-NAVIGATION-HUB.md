# SHADOW — Navigation und aktueller Nachweisstand

**Verbindliche Umsetzung:** [Implementierungsplan](../implementation_plan.md) → [Anforderungs-/Nachweismatrix](implementation-traceability.json) → [Master §37](00-MASTER-ARCHITECTURE-PLAN.md#37-verbindlicher-abgleich-mit-dem-aktuellen-implementierungsplan). [Befundindex](discovery-evidence-index.json). Vor einer neuen Aktion den offenen Übergang nachschlagen.

[Gemeinsamer Editor-/KI-Stand auf main](00-EDITOR-HANDOFF.md) · [Tatsächliche Framework-Batchausführung](reports/live-framework-batch-2026-11-13/README.md).

> [!IMPORTANT]
> **P0 — WIEDERHERSTELLUNG DES BEREITS MEHRFACH BETRIEBENEN SYSTEMS.** Der Nutzer bestätigt mehrfachen früheren Betrieb. Master §26 und die Audit-/Fundberichte vom 30.10. dokumentieren frühere Ausführungen; die Synthese §9 beschreibt den weiterentwickelten Stand vom 07.11. Die zugehörigen Vault-Dateien sind vorhanden und mit Hashes erfasst. Fehlende Funktionen im heutigen Checkout werden zuerst gegen diese Bestände abgeglichen und gezielt wiederhergestellt. Die vorhandene Architektur wird nicht erneut als unentwickeltes Konzept behandelt. Historischer Betrieb und heutige Betriebsabnahme werden getrennt erfasst; frühere Finding-Labels ersetzen keine aktuellen Zeugen.
>
> **Nächste Umsetzung:** Sovereign-Kaskade → sieben PropertySpec-Ausgaben → Graphfeedback und Export → realer VM-Lauf mit dauerhaftem Bericht. Neue Architekturplanung nur für nachgewiesene Lücken. Referenzen: [Wiederherstellungsauftrag](00-RECOVERY-PRIORITY.md), [Quellvergleich](reports/recovery-source-comparison-2026-11-13.json), [dauerhafte Liveberichte](reports/live-canary-2026-11-13/README.md).


Stand: 13. November 2026. Architekturgrundbuch ist der Master; Betriebsstatus steht in progress.json. Historische Aussagen sind keine aktuellen Laufnachweise.

## 1. Kurzer Einstieg für Menschen und Agenten

1. [Fortschritt](progress.json) und [Aufgaben](coordination.json) lesen.
2. [Konten und Ressourcen](../config/gcp-targets.json) für jeden Cloudauftrag explizit auflösen.
3. [Worktrees](../WORKTREE_INDEX.json) und Ausgangscommit prüfen.
4. [Schnittstellen](../config/system-contracts.json), relevante Symbole und nur den benötigten Masterabschnitt lesen.

## 2. Architektur und vollständiger Funktionsvergleich

- [Master](00-MASTER-ARCHITECTURE-PLAN.md): aktueller Vorrangblock und Abschnitt 36; ältere Kapitel bleiben erhalten.
- [Ausführung und Koordination](00-EXECUTION-AND-COORDINATION.md): Frameworks, Graphen, Mathematik, Cloud und Abnahmen.
- [Historisch/aktuell: Funktionsvergleich](00-FUNCTION-RECONCILIATION.md) und [JSON](function-reconciliation.json).
- [Rust-/Movy-Spezifikation](09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md): historischer Anspruch, gegen Code und Lauf prüfen.
- [VM- und Datenflussaudit](70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md): Befunde mit ihrem jeweiligen Prüfzeitpunkt lesen.
- [Graphen und Domänenwissen](10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md).

## 3. Geprüfter Integrationsstand

Codebasis: `f02f654c4df9d8c237c7a3188d3d928f8be7d24c`. [Cloud-CI 43451979001](https://github.com/SHADOWBASAR/Shadow1/actions/runs/43451979001) erfolgreich: Python, Rust-Hauptworkspace, Controller und Movy-Adapter. Das belegt nicht den vollständigen nativen VM-Regelkreis. Azure-Abnahme dieses Standes bleibt offen.

## 4. Quellen, Zuständigkeit und historische Navigation

Fatma-Quelle: `shadow-9cd16-513712`; Protonmail-Datenziel: `shadow-511912`; geplante Ersin-Ausführung: `famous-analyzer-512614-f4`. Maßgeblich ist die Konfigurationsdatei, einschließlich Prüfdatum und Blockern. Migration und Abschaltung bleiben bei Copilot. W2/W4/W5 sind erst nach Übernahme tatsächlich besetzt.

Der [unveränderte frühere Hub](history/2026-11-13-before-reconciliation/00-NAVIGATION-HUB.md) bewahrt alte Verweise und Behauptungen. Seine Projektzuordnung, Testsummen, Finding-Zahlen, VM-IP und Leistungswerte sind historische Angaben. Keine pauschale Live-Zertifizierung daraus ableiten.

## Liveberichte und wiedergefundener Funktionsbestand

[VM-Canary: Berichte und Logs](reports/live-canary-2026-11-13/README.md) · [Vault-Quellvergleich](reports/recovery-source-comparison-2026-11-13.json). Originalberichte dauerhaft im VM- und Desktop-Shadow1; SHA256 geprüft.

[Jetson-/PC-Livebelege und gesicherte Quellen](reports/jetson-recovery-inventory-2026-11-13.json): Erstsystem an heutige Verträge anpassen, siehe Wiederherstellungsauftrag §4.

[Für Grok/Editoren veröffentlichte Wiederherstellungsquellen und Rohbelege](recovery-evidence/README.md).
