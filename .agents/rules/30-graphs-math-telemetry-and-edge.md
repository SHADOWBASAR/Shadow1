---
trigger: model_decision
description: Architekturregeln für Post-Kùzu-Graphdatenbanken, deterministische Abhängigkeits- und Bandit-Priorisierung, Kusto/OTLP-Telemetrie sowie Jetson Orin Nano RAM-Budgets.
---

# Post-Kùzu-Graphen, Deterministische Priorisierung, Telemetrie & Edge (`30`)

## 1. Graph-Routing nach KùzuDB-Archivierung (`0.11.3` archiviert `10/2025`)
Bestehende Kùzu-Datenbanken bleiben gemäß `F-28` erhalten (`0` DB-Resets); Neu- und Ausbau folgt strikt diesem Rollen-Routing:
- **L2 Embedded Nachfolger:** `LadybugDB` (`lbug`, MIT `v0.24+`) als direkter Embedded-Graph-Nachfolger für Kùzu.
- **Rust Graph + Vektor + BM25:** `HelixDB` für hybride Code-/CPG-/Semantik-Abfragen im schnellen Pfad.
- **GraphBLAS Scratchpads:** `FalkorDB` für temporäre Matrix-/Subgraph-Analysen.
- **ArcadeDB (strikt `>= 26.10.1`):**
  - Gehärtet gegen `CVE-2026-114059`, `CVE-2026-75841`, `CVE-2026-75842`, `CVE-2026-76225`.
  - Pflicht-Härtung: Loopback-only-Bind (`127.0.0.1`), Groovy/JavaScript-Engines deaktiviert, `jmxremote.local.only=true`.
  - **Ressourcen-Sperre:** Niemals parallel zu `Neo4j` auf derselben VM betreiben und niemals auf dem `8-GB`-Jetson starten.
- **Neo4j Aura:** Hosted OAuth MCP (**Read-Only** für Analyse-Agenten) + Serverless GDS für Graph-Algorithmen.
- **DuckPGQ:** Strikt **Read-Only** — keine Graph-Mutationen wegen `rowid`-CSR-Crash.
- **BigQuery:** Ausschließlich als Cold-Path-Lake / Langzeit-Projektion, kein heißer Online-Graph.

## 2. Deterministische Priorisierung & 4D-Hygiene
- **3-Tier Sparse-Dependency / Leontief mit 5 Fail-Closed-Guards** (Referenz: `research/quality_atlas/effort_leontief.py`):
  1. Spektralradius-Schranke `rho < 1 - 1e-10`
  2. Konditionszahl `kappa <= 1e6` (Warnung) / `<= 1e12` (sofortiger Abbruch)
  3. Nichtnegativität der Lösung (`>= -1e-9`)
  4. Residuum `<= 1e-9`
  5. Explizite Orientierung `A[target, source]` + **3-Zeiten-Vertrag** (`imported_at`, `describes_code_at`, `modeled_effect_lag`)
- **Bandit & Online-Learning:**
  - **Event-Reset UCB** bei Regime-/Upgrade-Wechsel statt undifferenziertem Dauer-Discounting.
  - **Fixed-Share Hedge** (`gamma=0.95`, `alpha_share=0.08`, `w_min=0.05`, strikte Kausalität `label_time < t`, Referenz: `research/quality_atlas/release_learning.py`).
  - **Halboffene Versionsintervalle:** `[first_affected, first_fixed)` (Referenz: `research/version_map_pilot/`).
  - **E1-Prior-Cap:** Unbestätigte `E1`-Hinweise erhalten `0` Pulls und `0.0` Reward bis echte Zeugen-Evidenz vorliegt.

## 3. Kusto- & OTLP-Telemetrie
- **Direct OTLP (GA):** Primärer Ingest in `shadow-telemetry-law` → Tabelle `ShadowAcceptance_CL` mit strikt getrennten Signalen:
  - Liveness: `HeartbeatAge`
  - Freshness: `DataAge`
  - Lag: `ApplyLag` (strikt `null` bei Offline-Quelle — niemals `0` melden!)
- **Azure Monitor Pipeline OTLP:** Als Preview vorerst ausschließlich **Non-Prod**.
- **Grafana Cloud Free:** Scrape-Intervall fest auf `60 s` begrenzen (Budget-/Rate-Limit-Schutz).

## 4. Jetson Orin Nano RAM- & CUDA-Budget
- **Hardware-Grenze:** `7,31 GiB` nutzbares Unified RAM (`aarch64`, `sm_87`, CUDA `13.2`).
- **Mode 0 (0-LLM, Standard):** ~`3,05 GiB` Verbrauch (`4,26 GiB` frei) für CUDA-Sparse-Leontief/Graph-Offload.
- **Mode 1 (SLM-Betrieb):** Ein `BF16` 2B-SLM sprengt das Limit (`7,36 GiB` → OOM). Zulässig sind ausschließlich **Mixed `W4A16`/`W8A16`**-Quantisierungen + **CUDA `13.2` Green Contexts**, **`QK-Restore`** nach CoT-SFT (gegen Attention Amnesia) sowie dokumentierte kommerzielle Lizenzprüfung (`ncslv1` vs. `Apache-2.0`).
