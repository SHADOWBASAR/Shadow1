# 00-MASTER — Erweiterungsplan v1 (Ausführungs-Architektur, 2026-11-10)

> Abgeleitet aus `docs/00-MASTER-ARCHITECTURE-PLAN.md`. Planer: Foundry `gpt-6.1-sol`
> (Lead-Architekt), Review: Copilot (Orchestrator). Status getrennt: **installiert /
> konfiguriert / verifiziert**. Rein defensiv, Zero-Belobog, keine Live-Targets.

## 1. Plattform-Matrix (Last-Verteilung)

| Aufgabe | Plattform | Warum | RAM-Klasse |
|---|---|---|---|
| Control-Plane, Planung, Patches | Codex Desktop lokal + Memory-MCP | kontrollierte read-only Wissensanbindung | 16–32 GB |
| Framework-Install, Smoke-Parität | GitHub Actions `frameworks-smoke` | bereits grün, reproduzierbar | Runner |
| Framework-Install, Entwicklung | Codespaces (devcontainer) | portabler Container, Spark | 16–32 GB |
| Framework-Install, 2. CI-Pfad | Azure DevOps `shadow-ci` (nach Autorisierung) | Build-/Testparität | 16–32 GB |
| Python/Rust-Regression | GitHub Actions, 3 Jobs | grün, keine Heavy-Last | Runner |
| Heavy-Fuzz/SMT (offline) | **nur** Azure VM | Ressourcenlimit, Isolation, Abbruch | 32–64 GB |
| KùzuDB Multi-Hop, Zeitreihen | Azure VM | lokale Graphprojektion, echter Benchmark | 32–64 GB |
| Batch-Graph / PySpark | GCP BigQuery (Spanner optional) | datennahe Aggregation | managed |
| Retrieval, Inferenz, Telemetrie | Azure Foundry/Search/App Insights | getrennte Wissens-/Beobachtungsebene | managed |

VM-SKU erst nach Verfügbarkeitsprüfung; alle VMs zusammen ≤ 10 vCPU/Region.

## 2. ASI-Arch Schwarm (Foundry-Subagenten)

Aufrufe über Endpoint + Key **nur aus ENV**; read-only Wissenszugriff; Ergebnisse sind
zunächst **Kandidaten-Artefakte** (Schema-validiert). Gate-Reihenfolge verbindlich:
**A → B (≥ 93,46 %) → D → C**. Meta-Evolution darf Gates nicht ändern.

| Rolle | Modell | Input | Output-Artefakt | Stop |
|---|---|---|---|---|
| Framework-Funktions-Forscher | DeepSeek-V4.1-Flash | Repo, AI Search | `Capability{framework,evidence,limits}` | Matrix vollständig / Evidenz fehlt |
| Graph-Struktur-Analyst | Kimi-K3.1-Pro | BigQuery-Snapshot, Master | `GraphProposal{maps,queries,benchmarks}` | Baseline-Vergleich fertig |
| Mathemodell-Optimierer | gpt-6.1-sol | Cosmos, Offline-Telemetrie | `ModelCandidate{assumptions,parameters,tests}` | Budget / kein validierter Gewinn |
| Domänenwissen-Kurator | Kimi-K3.1-Pro | AI Search, Cosmos | `KnowledgeDelta{sources,claims,conflicts}` | Quellen vollständig / Konflikt eskaliert |
| Rust-Controller-Ingenieur | gpt-6.1-sol | Repo, Decisions | `PatchPlan{paths,contracts,tests}` | testbarer, begrenzter Patch |
| Verifikations-Gate-Prüfer | model-router | Artefakte, unabh. Testberichte | `GateVerdict{gate,metric,evidence,reason}` | Freigabe / begründeter Stopp |

## 3. Codex-Aufgabenpakete

Siehe [CODEX-TASKS.md](./CODEX-TASKS.md). Copilot bleibt zuständig für Integration,
CI/Devcontainer, Cloud-Deploy, Identitäten, Berechtigungen, Kostenlimits, Abnahme.

## 4. Mathemodell-Optimierung

| Modell | Messung/Optimierung | Tests & Metriken |
|---|---|---|
| Übergangswahrscheinlichkeiten | zeitlich getrennte Kalibrierung | Zeilensumme = 1, Wertebereich; Brier-Score, Drift |
| Kaskaden-Filterung | Fehlnegative ↔ gesparte Solverzeit | kein Verlust bekannter Positive; Recall, Kosten/Fall |
| Systemzuverlässigkeit | bedingte Ausfälle inkl. Common-Cause | Korrelations-/Grenzfalltests; Ausfallrate, MTTR |
| MAP-Elites | Archivabdeckung/Qualität, eingefrorener Korpus | Zellzuordnung, Elite-Monotonie; Coverage, Diversität |
| UCB1-Scheduler | Reward aus Erkenntnis/Kosten, Drift | unbesuchte Arme, Budgettreue; Reward, Regret |

Alle Vergleiche: feste Seeds, Baselines, Konfidenzintervalle.

## 5. Telemetrie

Strukturierte Events → App Insights/Log Analytics: `run_id, framework, dauer,
fehlerklasse, gate_ergebnis, kosten` + Artefakthash, Modell-/Frameworkversion,
Ressourcenverbrauch. Kosten als gemessen/geschätzt markieren. **Keine Prompts,
Quelleninhalte oder Secrets.** Siehe `scripts/shadow_telemetry.py`.

## Priorisierte nächste 10 Schritte

1. Master-Pfade & Gate-Semantik abgleichen.
2. Install-/Konfig-/Verifikations-Inventar fixieren.
3. DevOps-Autorisierung klären (TF400813).
4. VM-SKU, Quota, Isolation, Budget prüfen.
5. Framework-Installationsparität (VM = Codespaces = CI).
6. Wissens-/Artefakt-Schemas implementieren.
7. Controller + Gate-Zustandsmaschine testen.
8. Telemetrie-Export + Alarmtests.
9. Offline-Baselines für Modelle & Graphen messen.
10. Begrenzter Schwarm-Pilot; Promotion nur A→B→D→C.
