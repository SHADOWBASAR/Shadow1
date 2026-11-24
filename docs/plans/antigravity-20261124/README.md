# Antigravity-Planungsstand vom 24.11.2026

Dieser datierte Import macht zuvor private Brain-/Scratch-Planungen über Git lesbar. Er ersetzt weder den Architektur-Master noch implementation_plan.md noch coordination.json/current_execution. Aussagen der Quellen bleiben datierte Planungs-/Prüfberichte; der Import bestätigt ihre Laufzeitbehauptungen nicht.

## 1. Einstieg und aktueller Entscheidungsbedarf

1. [Hauptplan §1–§19](shadow1_full_architecture_master_plan.md).
2. [Bestehender Implementierungsplan §31.17](../../../implementation_plan.md#architecture-rebuild-comparison-20261124): Fachgraphen, exakte Schnittstellen, Atlas/Leontief/Policyvergleich, Frameworkfolge, Persistenz und Abnahmematrix.
3. [Neuere Zwei-Knoten-Synthese H2](plan_h2_movy600_supradiim_triofuzz_2node_20261124.md): nach Board #417, Forschungs-/Planungsstand. Noch kein implementierter Gesamtbetrieb.
4. [OpenClaw-Gegenprobe](openclaw_astra_graph_sql_gpu_hardware_20261124.md): insbesondere Publikationsgrenze, flüchtiger Cache und tatsächliche Reichweite der Gegenprüfung.

**Vor Umsetzung auflösen:** Hauptplan §17 lehnt ArcadeDB als Primärsystem ab, §18/19 verteilt vier Knoten; Board #413/#417 und H2 planen ArcadeDB und zwei Knoten. Neuere Ideen überschreiben diesen Unterschied nicht stillschweigend. Forschungsbausteine getrennt benchmarken; bestehende funktionierende Pfade erhalten. SHM/NVMe sind kein alleiniger Sicherungsort. Der GCP-SSH-Zugriff wurde am 24.11. wieder bestätigt.

## 2. Quellenregister

Originalpfad, Quell-SHA-256 und SHA-256 der importierten Fassung stehen im [Quellmanifest](source-manifest.json). Änderungen beim Import: UTF-8/LF, relative Links und Kennzeichnung noch unversionierter lokaler Ziele. Keine Brain-/Board-Dateien wurden verändert.

- [shadow1_full_architecture_master_plan.md](shadow1_full_architecture_master_plan.md)
- [plan_track_1_infra_azure_gcp_20261123.md](plan_track_1_infra_azure_gcp_20261123.md)
- [plan_track_2_leontief_atlas_math_20261123.md](plan_track_2_leontief_atlas_math_20261123.md)
- [plan_track_3_memory_graphs_knowledge_20261123.md](plan_track_3_memory_graphs_knowledge_20261123.md)
- [plan_track_4_frameworks_cartography_movy_20261123.md](plan_track_4_frameworks_cartography_movy_20261123.md)
- [plan_track_5_rules_gitops_worktrees_20261123.md](plan_track_5_rules_gitops_worktrees_20261123.md)
- [plan_track_6_test_matrix_and_verification_20261123.md](plan_track_6_test_matrix_and_verification_20261123.md)
- [openclaw_atlas_leontief_scenarios_analysis_20261123.md](openclaw_atlas_leontief_scenarios_analysis_20261123.md)
- [audit_why_zero_framework_findings_20261124.md](audit_why_zero_framework_findings_20261124.md)
- [audit_full_worktree_frameworks_adapters_600fns_20261124.md](audit_full_worktree_frameworks_adapters_600fns_20261124.md)
- [audit_master_plan_missing_items_20261124.md](audit_master_plan_missing_items_20261124.md)
- [triad5_1_2_azure_failover_and_zero_json_bus_20261124.md](triad5_1_2_azure_failover_and_zero_json_bus_20261124.md)
- [openclaw_astra_graph_sql_gpu_hardware_20261124.md](openclaw_astra_graph_sql_gpu_hardware_20261124.md)
- [plan_h2_movy600_supradiim_triofuzz_2node_20261124.md](plan_h2_movy600_supradiim_triofuzz_2node_20261124.md)
- [triad3_graph_sql_arrow_vs_arcadedb_20261124.md](triad3_graph_sql_arrow_vs_arcadedb_20261124.md)
- [triad4_live_leontief_atlas_thf_jax_cudax_jetson_20261124.md](triad4_live_leontief_atlas_thf_jax_cudax_jetson_20261124.md)
- [FORSCHUNG SHADOW MIT LEONTIEF ATLAS.md](FORSCHUNG%20SHADOW%20MIT%20LEONTIEF%20ATLAS.md)

## 3. Grenzen und Fortführung

Der Desktop-Plan mit WICHTIG im Dateinamen enthält nur §1–§6 und ist älter/kürzer als der hier importierte §1–§19-Stand. Die PKG-28C-Übergabe ist bereits im Projekt unter docs/reports/PKG-28C-SCHWARM-UEBERGABE.md vorhanden. Keine Duplikat-Hauptplanung anlegen. Änderungen künftig am bestehenden Implementierungsplan führen; Antigravity-Importe bei Bedarf mit neuem Quellenhash aktualisieren.

Lokale Pakettests der neuen Index-/Mathe-/Graph-Suiten: 29 passed in 12.35s (Codex, 24.11.2026). Kein Nachweis des vollständigen Azure-Rollouts, keine Änderung von E2/E3/full_loop.


## 4. Heutige Hauptzeichnung und erweiterte Forschung

Die [Original-PDF mit Hauptzeichnung](hauptplan%20zeichung.pdf) umfasst 22 Seiten: Gesamtarchitektur S. 3, Releasekette S. 5, Zwischenleiter S. 11, fünf Abteilungs-Triaden S. 17. Sie reicht bis §19 und enthält CUDA/JAX sowie die Hardwareverteilung in §18. Die 160-zeilige Desktop-Markdown-Datei enthält nur §1–§6. Uploaddatum, Dokumentkopf und tatsächlicher Abschnittsumfang sind deshalb getrennt zu beachten.

Die [heutige Forschungsdatei mit zwei Teilen](Phasenverschobene%20Multi-Graphen-Kog.md) umfasst 919 Zeilen und beschreibt mehr als das Dokumentationsmodell aus PKG-28C: Multilayer-DIIM, nichtlineare/zeitversetzte Wirkungen, temporale Hypergraphen, HDC, MAGMA und T0–T3-Steuerung. Ihre Szenariozahlen sind keine Produktionsbenchmarks. Teilweise fehlen im Markdown exportierte Formeln; keine Lücken durch erfundene Gleichungen ersetzen. THF ist mehrdeutig: Hypergraph-Features im Plan gegenüber Three-Factor Hebbian Learning in der Forschung.

[Implementierungsplan §31.17.11–§31.17.14](../../../implementation_plan.md#proactive-architecture-and-diagram-preservation-20261124) hält die proaktive Steuerung, Gerätezuordnung und verlustfreie Planfortschreibung ausdrücklich fest. Der Originalplan mit seinen vier Mermaid-Zeichnungen wird nicht gekürzt; neue Diagramme sind als Zielentwurf gekennzeichnet.


## 5. Zentrale Graph-/Agentenschicht und vollständiger Quellenvergleich

[Implementierungsplan §31.17.15–16](../../../implementation_plan.md#central-knowledge-and-development-plane-20261124) ergänzt zentrale Speicherzuständigkeit, Neo4j und weitere Vergleichsoptionen, gemeinsame Code-/Datenflussabfragen, automatische Indexpflege und getrennte Entwicklungs-/Betriebsumgebungen. Der vollständige Textvergleich der vier Nutzerquellen samt Hash-/Usage-Nachweisen und der lesende Azure-Readback stehen im [bestehenden Manifest](source-manifest.json) unter `complete_source_comparison_20261124` und `cloud_readback_20261124`. Kein zusätzlicher aktueller Dispatch.


## 6. OpenClaw/Astra-Modellmatrix und Integrationsvergleich

[18 Modell-/Frameworkgruppen mit Hardware, Reife, Priorität und Abnahme](../../../implementation_plan.md#astra-model-framework-matrix-20261124), zweimaliger Astra-Planungspass und zwei tatsächliche Fachagenten. Vollständige I/O-Zeilen, Quellen, Rechenprüfung und Usage im bestehenden Manifest unter `model_framework_study_20261124`; neue Quellen: [Perplexity-Analyse](Perplexite%20letzte%20analyse%20geminifor.md), [Mathematik-/SMT-Monographie](DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE%20-%20Kopie.md). Planung ist keine Produktionsaktivierung.

## 8. Formale Methoden und vollständiger Stack: neue Quelle geprüft

[Vollständiger neuer Nutzertext](FORMAL_METHODS_AND_FULL_STACK_RESEARCH_20261124.md) ist bytegleich archiviert, endet im gelieferten Original mit „reduz“. [Bestehender Implementierungsplan §31.17.19](../../../implementation_plan.md#formal-structure-revision-review-20261124) enthält geprüfte Anschlussmuster, aktuelle Codekorrekturen, den isolierten Receipt-Gegenbeleg, Mathematik-/Ressourcengrenzen und sechs Paketvorschläge. [Quellmanifest](source-manifest.json), Schlüssel formal_methods_review_20261124: 38 koordinierende Claimgruppen plus12 Astra-/21Router-Fachzeilen, zwei echte native Läufe mit je einem abgeschlossenen Fachkind, Usage und verbleibende Lücken. Ergebnisse sind statische/isolierte Prüfung und Planung, keine neue Produktionsabnahme.
