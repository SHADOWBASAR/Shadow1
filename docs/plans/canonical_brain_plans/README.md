# Kanonische Brain-Plan-Artefakte (Project SHADOW v19–v23.1)

Dieses Verzeichnis enthält die vollständigen, unverkürzten Original-Artefakte der SHADOW-Architektur- und Implementierungspläne, die während der Coordinator-Sitzungen (insbesondere Konversation `c2a3ff31-02e6-4333-8719-e1677f155f1a`) im Antigravity-Brain-Speicher generiert wurden.

Bisher lagen diese Dokumente ausschließlich im lokalen Antigravity-Benutzerordner (`C:\Users\User\.gemini\antigravity\brain\c2a3ff31-02e6-4333-8719-e1677f155f1a\`) und waren daher für automatisierte Werkzeuge, Schwarm-Subagenten und Git-basierte Prüfungen im Repository nicht direkt referenzierbar.

Zur Herstellung einer lückenlosen Single Source of Truth (SSOT) und zur Einhaltung von Schutzgesetz `F-28` (0 Zeilenverlust, vollständiger Wissenserhalt) sind sie hier als kanonische Repository-Artefakte verankert und im [Master-Index](../../00-MASTER-INDEX.json), im [Master-Architekturplan](../../00-MASTER-ARCHITECTURE-PLAN.md) (§ 51) sowie im [Gesamt-Implementierungsplan](../../../implementation_plan.md) (Kapitel 46) verknüpft.

---

## Inventar der kanonischen Brain-Pläne

| Datei | Stand / Version | Größe | Kernthemen & Wissensbestandteile |
| :--- | :--- | :--- | :--- |
| [`shadow_execution_plan_v19_final.md`](shadow_execution_plan_v19_final.md) | `v19.0-FINAL` (2026-12-09) | 60,6 KB (805 Zeilen) | • Forensische Analyse des 63k-Zeilen-Monolithen vs. 28 Crates<br>• Überwindung des `> $100`-Bounty-Dogmas<br>• Movy v0.0.4 vs. PARALLAX Networking & 8-Graph-Hydrierung<br>• Fataler Verdrahtungsriss in `adk_canonical_pipeline.py`<br>• Vollständige Taxonomie der **30 Move-Defektklassen ($A_1..F_5$)**, 6 Kanäle & 3 Kausalrollen<br>• Sophia III, Cognee ECL & PUMA Gedächtnisringe<br>• **6 vollständige Systemarchitektur-Mermaids** (9 Ebenen, Leontief 8-Op, Zero-JSON SHM-Bus, 4-Knoten-Hardwareverbund, Movy vs. PARALLAX, Testpyramide PR #3) |
| [`shadow_canonical_unification_and_completion_plan.md`](shadow_canonical_unification_and_completion_plan.md) | `v19.0-UNIFIED` (2026-12-09) | 54,2 KB (809 Zeilen) | • Kanonische Vereinheitlichung aller historischen Pläne (V1..V18)<br>• Disjunkte Domänenaufteilung (Python Kognition vs. Rust Movy Ausführung)<br>• 28 gebundene Crates + `pub mod monitor;` Erhaltsgarantie<br>• Detaillierte Schnittstellenspezifikation für AST, CPG, Leontief, UCB1, Concolic & PARALLAX |
| [`shadow_full_power_verification_and_movy_research_report.md`](shadow_full_power_verification_and_movy_research_report.md) | `v19.1-RESEARCH` (2026-12-09) | 13,5 KB (195 Zeilen) | • Movy v0.0.4 Deep Dive: Fuzzing-Oracles, Bytecode-Hooks, L0–L9 Coverage<br>• Trace-Tx Replay-Engine und Seed-Mutations-Strategie<br>• ABI-Hook-Extraktion für Sui Move PTB-Synthese |
| [`shadow_master_unification_and_execution_plan_v20.md`](shadow_master_unification_and_execution_plan_v20.md) | `v20.0-MASTER` (2026-12-09) | 11,7 KB (128 Zeilen) | • **Die 6 Blocker der $E2/E3$-Pipeline**: MoveVM SUCCESS-Filter, künstliche `> $100`-Bremse, PTB Argument Mismatch (`Pure` vs. `Object`), Z3-Context Panic, Fehlgeleitete Hydrierung, Leontief-Policy-Stall<br>• 8-Stufen-Datenfluss: Move/Bytecode $\to$ AST $\to$ CPG $\to$ Leontief $\to$ Movy $\to$ PARALLAX $\to$ Finding |
| [`shadow_v22_final_completion_plan.md`](shadow_v22_final_completion_plan.md) | `v22.0-FINAL` (2026-12-10) | 28,1 KB (172 Zeilen) | • 6 verbindliche CAP-Arbeitspakete (`CAP-A` bis `CAP-F`)<br>• Globale Rules-/Skills-Bereinigung (Deaktivierung von 38 ungenutzten Skills)<br>• Endgültige Frankfurt Dual-GCP Cluster-Topologie (< 1 ms)<br>• Online-Hydrierung, 10x Movy-Fuzzing & Dual-Fork-Verifikation (`:9002` vs. `:9006`) |
| [`shadow_v22_1_implementation_plan_delta.md`](shadow_v22_1_implementation_plan_delta.md) | `v22.1-DELTA` (2026-12-10) | 23,6 KB (166 Zeilen) | • Erweiterter Gesamtplan Delta auf v19/v20/v21 (0 Doppelarbeit)<br>• Frankfurt Dual-GCP Node 1 (`34.179.242.246`) + Node 2 (`35.234.72.132`) Rollenverteilung<br>• 10 Movy-Worker (`nice 5`) + tiefe Online-Hydrierung<br>• Premortem-Analyse der drei strukturellen Systemfehler |
| [`shadow_v22_1_walkthrough_live_verification_report.md`](shadow_v22_1_walkthrough_live_verification_report.md) | `v22.1-LIVE` (2026-12-11) | 9,2 KB (62 Zeilen) | • Vollständiger Live-Verifikationsbericht auf Commit `fd066e1e`<br>• Live-Aktivierung beider Frankfurt GCP VMs (Node 1 & Node 2)<br>• Zero-Mock-Validierung ohne `> $100`-Sperre (`E1 -> E2` Loop = true)<br>• Vollständige Test- und CI-Matrix (alle 100 % grün) |
| [`shadow_v23_full_activation_and_multi_role_plan.md`](shadow_v23_full_activation_and_multi_role_plan.md) | `v23.0-ACTIVATION` (2026-12-11) | 24,4 KB (198 Zeilen) | • **Die 8 live bewiesenen Ursachen** für suboptimale Auslastung<br>• Strikte Trennung: Online-Hydrator vs. Offline-Ausführung<br>• Multi-Role Movy-Fleet: Fuzzing (6x), TreeTracer/Concolic (2x), Static Analysis (1x), Trace-Tx (1x)<br>• 5 disjunkte Implementierungs-Tracks (`T1..T5`)<br>• QualityAtlas & EvidenceCube Live-Verdrahtung |

---

## Verwendung im Schwarm

Schwarm-Agenten und Abteilungsleiter (`@fw-leiter`, `@rust-leiter`, `@graph-leiter`, `@math-leiter`, `@azure-deploy-sync`, `@coordinator`) können bei Bedarf gezielt einzelne Abschnitte dieser Pläne per Dateipfad einlesen, ohne auf externe Brain-Verzeichnisse angewiesen zu sein.
Alle übergeordneten Synthesen, Datenflüsse und Diagramme sind zusätzlich direkt in [00-MASTER-ARCHITECTURE-PLAN.md](../../00-MASTER-ARCHITECTURE-PLAN.md#§-51-kanonische-synthese-aller-v19–v23-brain-architekturpläne--vollständige-wissensintegration) (§ 51) und [implementation_plan.md](../../../implementation_plan.md#kapitel-46-kanonische-vereinheitlichung-der-brain-pläne-v19-final-v20-v221-abschluss--v23-multi-role) (Kapitel 46) integriert.
