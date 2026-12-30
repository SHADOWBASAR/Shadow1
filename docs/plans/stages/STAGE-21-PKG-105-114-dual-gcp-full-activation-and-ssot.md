# STAGE-21: Dual-GCP Frankfurt Topologie, 10-Worker Movy & SSOT-Vollaktivierung (`PKG-105..114`, `v22.1`)

> **Stufen-Verantwortlicher:** `@coordinator` / `@azure-deploy-sync` / Abteilungs-Leiter  
> **Kanonisches Master-Kapitel:** [`CAP42`](../sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md)  
> **Zuständige Pakete:** `PKG-105` bis `PKG-114`  
> **Stand:** 2026-12-10, `v22.1` / `PKG-105+`

---

## Kanonische Stufen- & Versions-Zuordnung (`v22.1`)

| Produktversion | Stage | CAP | Kapitel | Paket | Commit | Beleg |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `v22.1` | **Stufe 21** ([`STAGE-21-PKG-105-114-dual-gcp-full-activation-and-ssot.md`](STAGE-21-PKG-105-114-dual-gcp-full-activation-and-ssot.md)) | [`CAP42`](../sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md) | Kapitel 42 (und Kapitel 43) | `PKG-105..114` | `fd066e1e` | [`artifacts/pkg105_114_receipts/pkg105_ssot_receipt.json`](../../../artifacts/pkg105_114_receipts/pkg105_ssot_receipt.json) & [`docs/progress.json#/pkg105_114_dual_gcp_full_activation_and_ssot_2026_12_10`](../../progress.json) |

---

## 1. Auftrag & Zielsetzung
Vollständige Überführung des Systems von der historischen Azure-Topologie in das hochperformante **Dual-GCP Frankfurt Cluster** (`europe-west3`, < 1ms Inter-VM Latenz) mit deallokierter Azure VM, Aktivierung von 10 Movy-Workern bei `nice 5` mit Online-Mainnet-Hydrierung, Port-Entkopplung (`:9002` unpatched, `:9005` frei, `:9006` patched auf Node 2), Kùzu CPG AST Extraktion (78.569 AstNodes) und vollständiger SSOT-Dokumenten- und JSON-Konsolidierung.

---

## 2. Abnahme-Kriterien (Definition of Done)
1. **Wave 0 (CAP-A SSOT & Rules Hygiene):**
   - Globale Regeln in `GEMINI.md` auf Kapitel 1–43 / CAP32–CAP42 / STAGE-1..21 aktualisiert.
   - Genau 38 redundante globale Skills nach `C:\Users\User\.agents\skills_disabled\` verschoben (8 schlanke Skills aktiv).
   - `AGENTS.md`, `GEMINI.md`, `README.md`, `terraform/README.md`, `docs/wiki/` auf Dual-GCP v22.1 synchronisiert.
   - Alle modifizierten JSON-Dateien fehlerfrei durch `python -m json.tool` validiert.
2. **Track 1 (CAP-B Graph & DB Parität — `@graph-leiter`):**
   - Node 2: Neo4j 5.26 (`:7474/:7687`), DuckPGQ mit 114/114 Offline-BQ-Views (74.652 Zeilen), Kùzu L2 W1..W10.
   - Node 1: Verlustfreie Kompaktierung der 117-GB `kuzu_db` (Festplattenbelegung < 35%), atomarer Sync von `kuzu_cpg.db` (78k AstNodes) und Arrow-Projektionen.
3. **Track 2 (CAP-C Node 2 Tools & Node 1 Online Movy — `@flash-fw-deps-check`):**
   - Node 2: Standalone-Verifikation von `skry` (mit `-r rules` Wrapper), `knowdit`, `sui-prover`, `boogie`, `z3`, `cvc5` und Port `:9006` Patched-Control Fork.
   - Node 1: 10 Movy-Worker bei `nice 5` (Drop-in `zzzz-v22-10w-nice5-online.conf`), Port `:9005` vollständig FREI, Online Sui Mainnet RPC/GraphQL Hydrierung (`env.bin` im 83 GiB freien RAM).
4. **Track 3 (CAP-D Controller Runtime & Inter-VM Tunnel — `@rust-leiter`):**
   - Behebung des BigQuery 404 Spams via `--disable-bq` / `SHADOW_DISABLE_BQ_STREAM=1`.
   - Behebung des Movy Concolic `exit=101` Fehlers.
   - Frankfurt Inter-VM VPC Tunnel (<1ms) zwischen Node 1 und Node 2 für `:9006` Patched Fork und `:7687` Neo4j DualGraph.
5. **Track 4 (CAP-B.4 Leontief & Jetson Priors — `@math-leiter`):**
   - Jetson Orin 8-Op GPU Leontief Priors (`MRR=0.9870`) atomar zu beiden GCP-Knoten synchronisiert.
   - Quality Atlas Feedback-Schleife ohne Lookahead aktiv.
6. **Schutzgesetze (`F-27`, `F-28`) & Evidenz (`E1 != E2 != E3`):**
   - 28 gebundene lokale Crates (`bound_local_crates_count() == 28`), `pub mod monitor;` intakt.
   - Null DB-Resets; **`E2 = 0`**, **`E3 = 0`**, **`full_loop_accepted = false`**.

---

## 3. Disjunkte Datei-Claims (Single-Writer)
- `@azure-deploy-sync`: Globale Regeln, Skills, SSOT-Dokumente (`README.md`, `AGENTS.md`, `GEMINI.md`, `docs/wiki/`, `docs/00-WORKTREE-*`, `docs/00-MASTER-*`, `implementation_plan.md`, `docs/plans/sections/CAP42*`, `docs/plans/stages/STAGE-21*`), Config- & Memory-JSONs.
- `@graph-leiter`: `edge_memory/*`, Graph-Pipelines, Node 2 Neo4j/DuckPGQ/Kuzu L2, Node 1 kuzu_db Kompaktierung.
- `@flash-fw-deps-check`: Systemd-Services auf Node 1 und Node 2, Toolchain-Binaries, Movy 10W Drop-In, `:9006` Patched Fork.
- `@rust-leiter`: `rust_controller/src/*`, `rust_controller/tests/*`, Inter-VM Tunneling.
- `@math-leiter`: `research/quality_atlas/*`, `src/sui_audit_workflow/*`, Jetson Sync Skripte.
- `@egm-verifier`: Unabhängige Gate A–D Verifikation.
