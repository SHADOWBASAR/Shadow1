# Project SHADOW — Vollarchitektur-, Integrations-, Test- & Azure/GCP-Ausführungsplan

**Datum:** 23.11.2026 · **Basis:** `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration` @ `c8eaacf`, `39` Commits vor `origin` `a87fc4d`) · **Übergabe-Referenz:** `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (`36eed4d`)
**Beteiligte Planungsinstanzen (100 % Read-Only, 0 Mutationen):** `@pkg-vm` ([Track 1](plan_track_1_infra_azure_gcp_20261123.md)), `@mathgraph-2` ([Track 2](plan_track_2_leontief_atlas_math_20261123.md)), `@pkg-memory-2` ([Track 3](plan_track_3_memory_graphs_knowledge_20261123.md)), `@pkg-movy-v2` ([Track 4](plan_track_4_frameworks_cartography_movy_20261123.md)), `@gitops` ([Track 5](plan_track_5_rules_gitops_worktrees_20261123.md)), `@verifier` ([Track 6](plan_track_6_test_matrix_and_verification_20261123.md)) sowie `shadow-foundry/gpt-6.2-astra` ([Szenarien-Gegenprobe](openclaw_atlas_leontief_scenarios_analysis_20261123.md)).

> [!IMPORTANT]
> **Unverrückbare Schutz- & Evidenzgesetze (`AGENTS.md` / `GEMINI.md` / `F-27` / `F-28`):**
> 1. **Rein defensive Verifikation:** Formale Invariantenprüfung, statische Bytecode-/CPG-Analyse, Zustands-Property-Testing (`Movy v0.0.4`, Zero-Belobog) und kontrollierte lokale Simulationen. Keine offensiven Exploit-Ketten, keine Mainnet-Transaktionen.
> 2. **Denksystem- & Schwarm-Schutz:** Alle `28` lokalen Crates (`bound_local_crates_count() == 28`) + `pub mod monitor;` bleiben vollständig gebunden; kein `swarm(action="kill")`; keine DB-/Korpus-/Evidenz-Resets (`PRODUCTION_DB_RESET_FORBIDDEN`).
> 3. **Strikte Evidenztrennung:** `E1` (Szenario/Prior/Einzelhinweis, Reward `0.0`, `0` Pulls) $\neq$ `E2` ($\ge 2$ unabhängige Verifier-Familien + gemessene Patched-Negative-Control $\le \$0$) $\neq$ `E3` (ungepatchter lokaler Checkpoint-Fork-Replay $> \$100$ + Patched $\le \$0$ + `@verifier`-Sign-off). Aktueller verifizierter Stand bleibt ehrlich `E2 = 0`, `E3 = 0`, `full_loop_accepted = false`.

---

## 1. Verifizierter Infrastruktur-Befund: GCP `shadow-control` vs. Azure `shadow-control`

### 1.1 GCP `shadow-control` (`shadow-511912`, `europe-west3-a`, `34.159.252.178`) — WIEDER ERREICHBAR
- **Live-Befund (`22:15:14 UTC`):** IAP-SSH (`--account=silaeren2018@protonmail.com --tunnel-through-iap`) war **erfolgreich (`rc = 0`, `GCP_SSH_OK`)**; Instanz `n2-custom-12-98304` (`12 vCPU`, `96 GiB RAM`), `up 4 days, 12:11`, `/dev/root` `242 GB` (`152 GB` belegt / `90 GB` frei). Billing (`billingEnabled=true`), IAM und IAP-Firewall (`35.235.240.0/20`) sind intakt.
- **Exakte Ursache der sporadischen IAP-Abbrüche (`plink Exit 1` / `4033`):** `load average: 12.05, 12.35, 12.35` auf `12` Kernen (100 % Volllast durch 12 ungedrosselte Movy-Worker + Controller + Engine), wodurch SSH-/IAP-Handshakes unter Lastspitzen in Timeouts laufen.

### 1.2 Neue Azure-VM `shadow-control` (`SHADOW-CONTROL_GROUP`, `eastus`, Zone `1`, `40.90.237.97`)
| Merkmal | Gemessener Ist-Zustand (`az` CLI Read-Only) | Konsequenz für den Plan |
|---|---|---|
| **Größe & OS** | **`Standard_E8ds_v4`**: **8 vCPUs**, **64 GiB RAM**, **300 GiB lokaler Ephemeral-NVMe**, Ubuntu `24.04 LTS`, TrustedLaunch (`SecureBoot` + `vTPM`), `adminUsername=azureuser` | 33 % kleiner als GCP (`12 vCPU / 96 GiB`): Worker-Zahl auf **`6` Movy-Worker** mit harten `systemd` `CPUQuota`/`MemoryMax`-Caps begrenzen (oder optional auf `Standard_E16ds_v4` skalieren). |
| **Disk LUN 0 (`shadow`)** | **500 GB `PremiumV2_LRS`** (`3.000 IOPS / 125 MB/s`, **Zone `1`**, `Attached`, `createOption: Empty`) | Saubere, schnelle Datenplatte für Referenzspiegel (`/srv/shadow/ref`), Releases (`/opt/shadow`) und Prod-Daten (`/srv/shadow/prod`). |
| **Disk `shadow-gcp-import-500`** | **500 GB `StandardSSD_LRS`**, `Unattached`, `createOption: Empty`, **`zones: None` (nicht-zonal!)** | **Kritischer Frühbefund:** (1) Enthält **keinen** GCP-Import (leer); (2) kann als nicht-zonale Disk technisch **nicht** an eine Zone-1-VM gehängt werden → nach Owner-Freigabe entfernen. |
| **Netzwerk & Extensions** | NSG-Regel `300` erlaubt **TCP `22` für `0.0.0.0/0` (`*`)**; Extension `LinuxDiagnostic 3.0.142` steht auf **`Not Ready` (Exit 52, fehlendes Python 2)**; SSH braucht `shadow-control_key.pem` | Vor Produktivbetrieb NSG `22` auf Owner-IP/Bastion/WireGuard sperren, defekte `LinuxDiagnostic`-Extension entfernen und SSH-Key lokal einbinden. |

---

## 2. Forschungs-Gegenprobe & Szenarien-Abgleich (*FORSCHUNG SHADOW MIT LEONTIEF ATLAS*)

Die gemeinsame Prüfung durch `gpt-6.2-astra` ([openclaw_atlas_leontief_scenarios_analysis_20261123.md](openclaw_atlas_leontief_scenarios_analysis_20261123.md)) und den Schwarm gegen `HEAD c8eaacf` ergab drei präzise Code-Korrekturen vor jeder Skalierung:

| Prüfpunkt aus der Forschung | Code-Wahrheit (`HEAD c8eaacf`) | Geplante Fehlerbehebung |
|---|---|---|
| **1. `reproduced_on_fork=True` & 4-Maps-Platzhalter** | In [cartography_and_4maps.py](../../../src/sui_audit_workflow/cartography_and_4maps.py#L134-L150) änderte `bf36a67` den Default bereits von `True` auf `False`, **aber** ein übergebenes `True` verlangt noch kein Laufartefakt; leere Versionen fallen auf `pkg:v1,pkg:v2` / `v13` (`L173-179,417-424,547`) zurück und Wirtschaftslabels nutzen Substring-Matching (`spool` matcht `pool`, `L198-238`). | `reproduced_on_fork` ausschließlich aus verifiziertem Replay-Receipt-Digest ableiten; fehlende Paketversion explizit `UNVERSIONED` statt `v1`/`v13`; Wirtschafts-Klassifikation strikt über vollständige Move-Typ-Tag-Signatur (`0x2::coin::Coin<T>`, `0x2::balance::Balance<T>`). |
| **2. Anti-FP-Defaults & Non-Vacuity-Lücke** | `bf36a67` setzte `0.98` und `844970.0` in [defensive_math_and_antifp_guard.py](../../../src/sui_audit_workflow/defensive_math_and_antifp_guard.py#L371-L372) auf `0.0`, **aber** `check_not_vacuous` (`L415-432`) gibt ohne SMT-Text oder ohne Z3 weiterhin **`True`** zurück, und [anti_fp_gate.py](../../../src/sui_audit_workflow/anti_fp_gate.py#L94) setzt fehlenden Compiler-Support auf `True`. | Dreiwertiger Status `CONFIRMED_NON_VACUOUS` / `VACUOUS` / `UNCHECKED`; fehlender Solver/SMT-Text liefert zwingend `UNCHECKED` (blockiert `E2`/`E3`, erzeugt aber **keine** `FALSIFIED`-Strafe). |
| **3. Kaskaden-Doppelzählung & 20-Schritte-Abbruch** | **Im Speicher bestätigt (`360.000` statt `260.000`):** [nonlinear_graph_engine.py](../../../src/sui_audit_workflow/nonlinear_graph_engine.py#L282-L294) addiert und propagiert bei Folgeereignissen den **gesamten** negativen Reservebestand erneut statt nur das marginale Defizit-Delta $\Delta D = D_{\text{nach}} - D_{\text{vor}}$ und bricht nach `20` FIFO-Entnahmen (`L267-280`) ohne `truncated`-/`remaining_events`-Kennzeichnung ab. | Strikte Trennung von Bruttofluss, Bestandsdefizit $D = \max(0, -R)$ und marginalem Zuwachs $\Delta D$; explizite Felder `truncated: bool` und `unprocessed_events: int`; kein ungekennzeichnetes Publizieren abgebrochener Läufe. |
| **4. `TENET`, `THF`, `Neuraxon`, `MR-HRNN`** | Nur historische Korpus-Erwähnungen bzw. ein konstantes `true`-Platzhalterfragment (`CausalSheaf`); **0** aktive Schnittstellen im Repo. | Ehrlich als nicht integrierte Forschungsbegriffe ausklammern (keine Schein-Adapter). |

### Architekturentscheidungen (Vor-/Nachteile der Integrations-Szenarien)

1. **Quality Atlas — Szenario A (5. Status-Datenbank) vs. Szenario B (Kanonisches ID- & Provenienz-Rückgrat):**
   - *Szenario A (abgelehnt):* Schneller Einzelprototyp, aber Dual-Write-Drift, zusätzliche Lock-Konkurrenz und abweichende Restore-Zeitpunkte gegenüber Kùzu/Sophia/Neo4j.
   - *Szenario B (**gewählt**):* Atlas definiert den einheitlichen Identitätsvertrag über alle bestehenden Ansichten:
     `Quellenstand → Code-/Datenversion → Atlas-Snapshot-ID → Property-ID+Version → Ausführungsartefakt-Digest → technischer Status`.
     Genau **ein** maßgeblicher Writer pro Faktenklasse; Kùzu liefert lokale Struktur/CPG, Neo4j globale Beziehungen, BigQuery Historie, Sophia Episoden-Erfahrung, und **Cognee dient ausschließlich dem Retrieval ohne Schreibrecht auf Prüfstatus**.
2. **Leontief-Integration — Szenario I/II (Stufenweise `E1`-Prior- & Budget-Steuerung) vs. Szenario III (Direkte Reward-Kopplung):**
   - *Szenario III (abgelehnt):* Selbstverstärkender Feedback-Bias, wenn Modellscores eigene Rewards speisen.
   - *Szenario I → II (**gewählt**):* Drei strikt getrennte Reifestufen (**Stufe 1:** verifizierte AST/CFG/CPG-Topologie; **Stufe 2:** kalibrierte Sensitivität mit Einheit, Unsicherheit & Residuum; **Stufe 3:** verzögerte Rückkopplung erst nach Out-of-Sample-Beweis) sowie **drei getrennte Zeitachsen** (`imported_at`, `describes_code_at`, `modeled_effect_lag`). Wirkt ausschließlich als gedeckelter, mit echten Versuchen abklingender `E1`-Prior (`reward = 0.0`, `0` Pulls).
3. **Azure-Aufbau — Szenario 1 (Rohe GCP-Disk-Kopie) vs. Szenario 2 (Sauberer Git+Manifest-Release-Aufbau + W1-Export):**
   - *Szenario 1 (abgelehnt):* Inkonsistente Mehrplatten-Zeitstempel, offene WAL-/Lock-Reste und übernommene Altlasten.
   - *Szenario 2 (**gewählt**):* Reproduzierbarer Release-Aufbau aus sauberem Gate-Worktree + strikte 3-Schichten-Isolation auf Azure + separater, transaktionskonsistenter W1-Export mit `SHA256SUMS.txt` und `PRAGMA integrity_check` / Kùzu-Readback.

---

## 3. Zielarchitektur des Gesamtsystems

```mermaid
flowchart TD
    subgraph S1["1. Kartografie, Dekompilierung & Domänenwissen (E1-Quellen)"]
        BC["On-Chain Bytecode (.mv) & Move-Quellen"] --> REV["Revela (-b, digest-adressiert) + Movy export-repo-info"]
        REV --> CPG["Kùzu AST / CFG / CPG (CpgNode, CfgBlock, CFG_NEXT, CpgVectorNode 64-d)"]
        KS["5 Knowledge-Stores (Hash- & Review-gegated) + Offline-BQ-Manifest"] --> ATL["Quality Atlas ID-Rückgrat & Evidence Cube (imported_at / describes_code_at)"]
        CPG --> ATL
    end

    subgraph S2["2. Kognitives Mathematik- & Gedächtnis-Steuerwerk (Python -> SHM IPC)"]
        ATL --> LEO["3-Tier Sparse Leontief (I - alpha_t A_t)x_t = d_t + Adjoint y_t"]
        LEO --> HEDGE["Prequential Hedge / Brier-Kalibrator (nur label_time < t)"]
        MEM["Sophia III (6-Tupel + STALE) | Graphnosis (CONFIRMED) | PUMA (.metta) | Cognee (FALSIFIED-only)"] --> HEDGE
        HEDGE --> IPC["Atomare IPC-Snapshots (/dev/shm/shadow_ipc/*.json + SHA-256)"]
    end

    subgraph S3["3. Parallele Verifikations-Ausführung (Rust Controller + 8 Orthogonale Prüfer)"]
        IPC --> UCB["Contextual UCB1 (gamma=0.95) + 4D MAP-Elites + 10D Pareto"]
        UCB --> MOVY["Movy v0.0.4 (Concolic Z3 + Laws 1-4 + 7 Oracles + :9005 gRPC)"]
        UCB --> ORTH["Revela | MoveScanner | Skry Datalog | Knowdit | Sui-Prover | Z3/CVC5 | PARALLAX :9002/:9005"]
        MOVY --> PVQ["parallel_validation_queue Consumer -> FrameworkValidationEvidence"]
        ORTH --> PVQ
    end

    subgraph S4["4. Einheitliches Gate A-D & Ehrliche Erfahrungs-Rückinjektion"]
        PVQ --> GATE["Einheitliches Gate (Daemon + Audit + Sync) & Non-Vacuity (3-wertig)"]
        GATE -->|"UNPROVEN / Timeout / FallbackIncomplete"| ZERO["0 Pulls, 0.0 Reward, 0.0 Cognee-Penalty"]
        GATE -->|"FALSIFIED (Patched-GT reproduziert)"| NEG["Sophia Negativcache + Cognee [-0.40,-0.15] + Kùzu REFUTES"]
        GATE -->|"E2 (>=2 Familien + Patched <=0) / E3 (PARALLAX >$100 + @verifier)"| POS["E2 (0.75) / E3 (1.00) + Kùzu SUPPORTS + Graphnosis CONFIRMED"]
        NEG --> MEM
        POS --> MEM
    end
```

### 3.1 Adaptives Kognitives Leontief-Modell & Hochleistungsbibliotheken ([Track 2](plan_track_2_leontief_atlas_math_20261123.md))
- **Mehrschicht-Operator auf realem Graphen:** Über die 7 verifizierten Kùzu-/Upgrade-Kantentypen $\mathcal{R} = \{\text{CALLS}, \text{WRITES\_SHARED}, \text{READS\_FEED}, \text{TAKES\_CAP}, \text{UPGRADED\_FROM}, \text{DATA\_DEP}, \text{PTB\_COMPOSE}\}$ wird $A_t = \sum_{r \in \mathcal{R}} \omega_{t,r}\widehat{A}_t^{(r)}$ aufgebaut und mit adaptiver Dämpfung $\alpha_t = \min(0.85, (1 - 0.05)/\hat{\rho}_t)$ auf $\rho(\alpha_t A_t) \le 0.95 < 1$ stabilisiert.
- **Vektor- & Adjoint-Lösung statt 1,24-GB-Dense-Inverse ($n = 12.436$):**
  $$(I - \alpha_t A_t)x_t = d_t, \qquad (I - \alpha_t A_t)^T y_t = c_t$$
  inklusive Zerlegung in direkte, Erst-, Zweit- und Höherordnungs-Anteile $x_t^{(\ge 3)}$ (Multi-Hop-Kopplungsindikator).
- **3-Tier-Hochleistungs-Solver (0 neue Rust-Crates):**
  - **Tier 1 ($n \le 256$):** `numpy 2.5.4` BLAS (`np.linalg.solve`, $< 0.3\text{ ms}$).
  - **Tier 2A ($256 < n \le 50.000$, Zero-New-Dep):** Vektorisierter **NumPy-CSR + Neumann-Reihe** mit zertifizierter a-posteriori Schranke $\|x^* - x^{(K)}\|_\infty \le \frac{q}{1-q}\delta_K$ ($< 15\text{ MB}$).
  - **Tier 2B (optional auf Azure `.venv`):** `scipy.sparse.csr_matrix` + Jacobi-vorkonditioniertes `gmres` / SuperLU `spsolve` für $\rho \to 1$.
  - **Rust (`28` bestehende Crates erhalten):** Kompaktes `CsrMatrixF64` + `LeontiefPriorSnapshot`-Validator in [crates/graph-projection/src/lib.rs](../../../crates/graph-projection/src/lib.rs), `PrequentialHedgeCalibrator` + `E1PriorWeight(f64)` in [crates/scheduler/src/lib.rs](../../../crates/scheduler/src/lib.rs), `AtlasLeontiefMissionPrior` in [crates/search-planner/src/lib.rs](../../../crates/search-planner/src/lib.rs). Alle 5 numerischen Guards ($\hat{\rho} < 1 - 10^{-10}$, $\kappa \le 10^{12}$, $x_i \ge -10^{-9}$, Residuum $\le 10^{-9}\max(\|d_t\|_1, 1)$) sind Pflicht.

### 3.2 Kùzu AST/CFG/CPG, Gedächtnis-Schichten & 5 Knowledge-Stores ([Track 3](plan_track_3_memory_graphs_knowledge_20261123.md))
- **Behebung von `StructuralFallbackIncomplete` & Buffer-Pool-OOM:** `KuzuL2Graph.close()` zwingend *vor* Öffnen von `KuzuCpgEngine` in [shadow_movy_l0_l9_engine.py](../../../scripts/shadow_movy_l0_l9_engine.py); einheitlicher `SHADOW_KUZU_CPG_DB_PATH`; Rust liest `kuzu_cpg_live_snapshot.json` lock-frei ohne zweiten DB-Handle.
- **Echte Semantikkanten & Offline-BQ-Ingest:** Neue Methode `record_cpg_verification_links()` schreibt bestätigte `MERGE`-Kanten in `TARGETS`, `TESTS_PROPERTY`, `SUPPORTS` (nur `E2`/`E3`), `REFUTES` (nur `FALSIFIED`) und `DOCUMENTS`; neue Methode `KuzuCpgEngine.ingest_bigquery_and_corpus_vectors()` verifiziert vorab [sui_mainnet_offline_bq_vector_seed_manifest.json](../../../data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json) (`114` Dateien / `74.652` Zeilen, SHA-256 + Arraylänge) und persistiert `CpgVectorNode`-Einträge mit exakter Upsert-Rückgabe statt `len(input)`.
- **5 Knowledge-Stores sauber gebunden:** `verifikationswissen` wird direkt über [verified_knowledge_store_reader.py](../../../scripts/indexing/verified_knowledge_store_reader.py) (`load_verified_records`, `pending` bleibt strikt zurückgehalten) und `codewissen` über [codewissen_selection_reader.py](../../../scripts/indexing/codewissen_selection_reader.py) gelesen; `sui_mainnet_live_registry.json` wird zwischen `data/knowledge/` und `laufzeitwissen/` per SHA-256 synchron gehalten.

### 3.3 Gesamt-Chain-Kartografie, Dekompilierung, `Movy v0.0.4` & Lag-/Upgrade-Prüfung ([Track 4](plan_track_4_frameworks_cartography_movy_20261123.md))
- **Fix des `move-model/src/model.rs:1706` Panics (`movy sui static-analysis` `6/13 → 13/13`):** Modul-granulare Fixpunkt-Prüfung über `CompiledModule::immediate_dependencies()` pro `(addr, module_name)` in [common.rs](../../../external_frameworks/movy/crates/movy-static-analysis/src/sui/common.rs#L71-L174) & [env.rs](../../../external_frameworks/movy/crates/movy/src/sui/env.rs#L1001-L1117) inkl. `:9005`-Modul-Refresh und panic-freiem `SkippedIncompleteClosure`-Report pro unauflösbarem Einzelmodul.
- **Digest-adressierte Dekompilierung & Repo-Kartografie:** Einmaliges `revela -b` nach `<cache>/decompiled/<pkg_digest>/` + eigene SQLite `repo_<pkg_digest>.sqlite3` in `export-repo-info` (verhindert Überschreiben in [export_repo_info.rs](../../../external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs#L58-L63)).
- **Upgrade-Skew & Clock-/Oracle-Lag:** Anbindung von `dual_graph.diff_cross_package_upgrade()` ([dual_graph.rs](../../../rust_controller/src/dual_graph.rs#L437-L485)) in `main.rs` an `AdaptiveInvariantFamily::SharedObjectVersionSkew`; ABI-basierte Guard-Inversion Laws 2–4 in [append.rs](../../../external_frameworks/movy/crates/movy-fuzz/src/mutators/sequence/append.rs#L65-L102) (erkennt `&0x2::clock::Clock`- und `Balance<T>`/`Coin<T>`-Signaturen statt nur Setter-Namen); panic-freies Überspringen von `Receiving`/`ObjectOwner` in `object_data.rs:129,141`; `--rpc :9005` in `replay.rs`.
- **Geschlossene Verifikations-Queue & Gate-Einheit (`L1`–`L4`):** Echter Consumer für `parallel_validation_queue` in [main.rs](../../../rust_controller/src/main.rs#L3555-L3623) → `FrameworkValidationEvidence`; einheitliches `classify_reward_disposition`-Gate über `Daemon`, `Commands::Audit` und `Commands::Sync`; strikter Bandit-Guard (`0` Pulls / `0.0` Reward / `0.0` Penalty) bei `UNPROVEN` und `StructuralFallbackIncomplete`.

---

## 4. Saubere Trennung von Worktrees, Git, Staging & Produktion ([Track 1](plan_track_1_infra_azure_gcp_20261123.md) & [Track 5](plan_track_5_rules_gitops_worktrees_20261123.md))

```mermaid
flowchart LR
    W1["Stufe 1: Dev-Worktree\nC:/Users/User/Desktop/Shadow1\n(Disjunkte Claims + Pre-Commit-Guard)"] --> W2["Stufe 2: Clean Gate-Worktree\nShadow1-PKG28C-Uebergabe\n(0 Dirty/Untracked + 957 Tests + Manifest)"]
    W2 --> W3["Stufe 3: VM Staging / Canary\nAzure /mnt/shadow-stage (300 GB NVMe)\n(verify-sync SHA-256 + Test-DBs + :19005/:19090/:19101)"]
    W3 --> W4["Stufe 4: VM Produktion\nAzure /opt/shadow/current + /srv/shadow/prod\n(Atomarer Symlink + CPUQuota/MemoryMax + <5s Rollback)"]
```

### 4.1 Verlustfreie Bereinigung der 39 Commits & Dirty-Dateien (0 Konflikte!)
Die Hunk-Analyse von `@gitops` beweist: Zwischen den **39 lokalen OpenClaw-Commits (`a87fc4d..c8eaacf`)** und allen **19 verbleibenden dirty Dateien** gibt es **0 semantische Konflikte** (`scheduler_mmode.rs` & `test_pkg23_bq_graph_tvfs.py` sind bereits auf `0` Diff bereinigt). Vor dem ersten Staging wird ein vollständiges Patch- & Tar-Backup mit `SHA256SUMS.txt` außerhalb des Repos angelegt; die 5 temporären Root-Skripte (`pkg24_*.{py,sh}`) wandern ins Scratch-Archiv, die 19 Blocklist-Pfade bleiben unberührt. Danach erfolgen **6 saubere thematische Einzel-Commits (`Commit A` Pyth-BCS, `Commit B` Movy-gRPC-Guard, `Commit C` PKG-25A Rust, `Commit D` PKG-25B/C Python, `Commit F` Pilot-Reports, `Commit G` Steuer-Docs + `@rules`-Harmonisierung)**.

### 4.2 `@rules`-, CI- & Swarm-UI-Synchronisation
- Update von [AGENTS.md](../../../AGENTS.md), [GEMINI.md](../../../GEMINI.md), allen 4 `.agents/skills/shadow-*/SKILL.md`, `C:/Users/User/.codex/AGENTS.md` (dynamischer Zeiger statt eingefrorenem `3515dd0`) und den 7 `.codex/agents/shadow-*.toml` auf: `F-27`/`F-28`, 3-Worktree-Topologie, 4-Stufen-Deployment-Vertrag und getrennte GCP-/Azure-Zielkonfiguration (`config/gcp-targets.json` + neues `config/azure-targets.json`).
- Installation eines nicht-invasiven `.git/hooks/pre-commit` (`gitops_guard.py check-staged`) inkl. Root-Ad-hoc-Skript-Sperre.

---

## 5. Sequenzierte Umsetzungspakete (`PKG-29` bis `PKG-36` — 1 Writer pro Datei)

| Paket | Owner (Hybrid: OpenClaw Foundry + Swarm Verifier) | Exklusiver Datei-Scope | Kerninhalt |
|---|---|---|---|
| **`PKG-29` (GitOps & `@rules` Cleanup)** | `@gitops` + `@verifier` | Dirty-Hunks `A..G`, `AGENTS.md`, `GEMINI.md`, `.agents/skills/*`, `scripts/release/gitops_guard.py` | Verlustfreies Patch-Backup → thematische Commits `A..G` → Clean-Checkout-Prüfung in `Shadow1-PKG28C-Uebergabe` → `@rules`- & `coordination.json`-Sync. |
| **`PKG-30` (Evidenz-, Kaskaden- & Gate-Fixes)** | `shadow-framework-engineer` / `@pkg-rust-v2` | `cartography_and_4maps.py`, `defensive_math_and_antifp_guard.py`, `anti_fp_gate.py`, `rust_controller/src/{main,bandit_policy,result_schema,multi_protocol_aggregator}.rs` | Dreiwertiges Non-Vacuity (`UNCHECKED`), Receipt-Pflicht für `reproduced_on_fork`, Kaskaden-Delta-Buchung $\Delta D$ + `truncated`-Flag, `L1` Queue-Consumer, `L2`/`L3` einheitliches `UNPROVEN`-vs.-`FALSIFIED`-Gate + Bandit-Guard bei `StructuralFallbackIncomplete`. |
| **`PKG-31` (Kùzu CPG, 5 Semantikkanten & BQ/5-Stores)** | `shadow-knowledge-engineer` / `@pkg-memory-2` | `edge_memory/kuzu_cpg_engine.py`, `scripts/shadow_movy_l0_l9_engine.py`, `rust_controller/src/kuzu_cache.rs` | `KuzuL2Graph.close()` vor CPG-Open, `record_cpg_verification_links()` (`TARGETS`..`DOCUMENTS`), `ingest_bigquery_and_corpus_vectors()` (Hash+Zeilen-geprüft), direkter Aufruf von `load_verified_records` & `select_static_functions`, Rust-Reader für `kuzu_cpg_live_snapshot.json`. |
| **`PKG-32` (Adaptives Sparse-Leontief & Quality Atlas)** | `shadow-coordinator` (`gpt-6.2-astra`) + `@mathgraph-2` | `src/sui_audit_workflow/nonlinear_graph_engine.py`, `crates/{graph-projection,scheduler,search-planner}/src/lib.rs`, `rust_controller/src/{mission_filter,scheduler_mmode}.rs` | 3-Tier Sparse-Leontief $(I - \alpha_t A_t)x_t = d_t$ + Adjoint $y_t$ (NumPy-CSR Neumann + optional `scipy.sparse`), 5 Guards, 3-Zeiten-Vertrag, `PrequentialHedgeCalibrator` (`label_time < t`), atomarer `leontief_atlas_priors.json`-IPC-Kanal in UCB1 & 4D MAP-Elites (`0` neue Crates). |
| **`PKG-33` (Kartografie, Revela, Movy Static-Analysis & Upgrade-Lag)** | `shadow-framework-engineer` / `@pkg-movy-v2` | `external_frameworks/movy/crates/{movy-static-analysis/src/sui/common.rs,movy/src/sui/{env,replay,fuzz_one,test}.rs,movy-fuzz/src/mutators/{sequence/append,object_data}.rs}`, `rust_controller/src/dual_graph.rs` | Fix `model.rs:1706` (`6/13 → 13/13`), digest-adressiertes `Revela` + `export-repo-info`, Live-Kopplung `diff_cross_package_upgrade` → `SharedObjectVersionSkew`, ABI-basierte Laws 2–4 (`&Clock`-Lag), panic-freies `object_data.rs`, `--rpc :9005` in `replay.rs`. |
| **`PKG-34` (Voll-CI & 957+Kombinatorik-Testsuite)** | `@verifier` | `.github/workflows/ci.yml`, `azure-pipelines.yml`, `tests/test_pkg30..34_*.py`, `rust_controller/tests/pkg30..34_*.rs` | Upgrade von `24,7 %` Hardcode-CI auf 100 % Voll-Discovery (`85` Python/Atlas-Suiten + `25` Controller-Integrationstests + `25` Movy-Suiten + `28` Crates auf `main` & `feat/movy-01-06-integration`), Implementierung von `PAIR-01..10`, `KOMB-01..06` und `NEG-01..14`. |
| **`PKG-35` (Azure 3-Schichten-Bootstrap & Canary)** | `@pkg-vm` / `shadow-gcp-operator` | `config/azure-targets.json`, `infra/azure/*`, Azure `shadow-control` (`40.90.237.97`) | Nach Key-/NSG-Härtung: Entfernen von `LinuxDiagnostic` & leerer `shadow-gcp-import-500`, Formatierung von `shadow` (`500 GB` Zone 1) als `/srv/shadow/{ref,releases,prod}` + NVMe `/mnt/shadow-stage`, Toolchain-Setup, Tier-2/3 Staging-Canary (`6` Worker, `CPUQuota`/`MemoryMax`), atomarer `/opt/shadow/current`-Cutover + T1/T2-Readback. |
| **`PKG-36` (W1 Konsistenter Datenexport GCP → Azure)** | W1-Owner + `@pkg-vm` (separat freigegeben) | GCP `shadow-control` → Azure `/srv/shadow/ref` & `/srv/shadow/prod` | GCP-Boot-Snapshot → 2–5 min Writer-Pause → SQLite `.backup` + `PRAGMA integrity_check` + separate Kùzu-Tarballs (`L1`/`CPG`/`L2`) + `source_manifest.json`/`SHA256SUMS.txt` → verschlüsselter Transfer → 100 % Zeilen-/Knoten-/Hash-Gegenprobe auf Azure vor GCP-Abschaltung. |

---

## 6. Vollständige Verifikations-, Debug- & Abnahmematrix ([Track 6](plan_track_6_test_matrix_and_verification_20261123.md))

1. **Tier 0 — Pre-Commit Gate ($\le 45\text{ s}$):** `gitops_guard.py check-staged` + `check-protection` (`28` Crates + `monitor`), JSON/YAML-Parse, schnelle Kern-Regressionen (`research/quality_atlas/` `31+2` Tests + `PKG-24/25/28C` Kern-Suiten).
2. **Tier 1 — Clean-Worktree Offline Gate ($\le 4\text{ min}$ in `Shadow1-PKG28C-Uebergabe`):** Alle `582+` Python-/Atlas-Tests (`-p no:cacheprovider -m "not live_lan and not large_corpus"`), alle `14` negativen Blockier-Kontrollen (`NEG-01..NEG-14`), `sync-manifest`-Generierung.
3. **Tier 2 — Native Linux / Azure Staging Gate ($\le 12\text{ min}$ auf `/mnt/shadow-stage`):** Alle `462+` Rust-Tests (`rust_controller` inkl. aller `25+` Integrationstests, `external_frameworks/movy` alle `71+` Tests, alle `28` lokalen Crates), Cross-Language `DEFREF`-Tests, `PAIR-01..10`, `KOMB-01..06` sowie der 30-Run-Leontief-Benchmark ($n \in \{14, 256, 2000, 12436\}$).
4. **Tier 3 — Produktiver Canary & Live-Readback ($\le 5\text{ min}$):**
   - `/proc/<pid>/exe`-SHA-256 identisch mit `RELEASE_MANIFEST.json`,
   - `0` `failed` Units, CPU-Headroom $\ge 20\,\%$ (kein SSH/IAP-Starvation),
   - `:9090` und `:9101` `HTTP 200` mit `0` unbeabsichtigten `NaN`,
   - `kuzu_cpg_live_snapshot.json` frisch (`CpgVectorNode > 0`, `0` Buffer-Manager-Exceptions),
   - Gegenfaktischer Zyklus-Beweis `Cycle t → Gate → Persistenz → Cold-Reload → veränderte Auswahl in Cycle t+1` bei strikt ehrlichem `E1`/`E2`/`E3`-Status.


---

## 7. Erweiterung A (23.11.2026): O(1) Anti-Compact-Gedächtnis, Kontinuierliches Schwarm-Backup & Verlustfreier `00-MASTER`-Router (`L1–EOF`)

> [!TIP]
> **Architekturprinzip gegen Kontextverlust & Blindfokus ab Zeile 4000:** Statt große Markdowns immer wieder komplett zu laden (was `/compact` erzwingt) oder nur `§49` am Dateiende zu lesen (wodurch `§1–§48` vergessen werden), kombiniert SHADOW eine **105-Zeilen O(1)-Gedächtniskapsel**, **automatische Lifecycle-Backups** und einen **100 % verlustfreien semantischen Zeilen-Index (`0` gekürzte Bytes)**.

1. **Kontinuierliche maschinenlesbare Schwarm- & Worktree-Sicherung:**
   - Skript: sync_swarm_and_architecture_memory.py (lokale Quelle, noch nicht versioniert: `scripts/ops/sync_swarm_and_architecture_memory.py`) (`--backup-swarm --build-capsule`, getestet mit `8/8` Pytests).
   - Automatisiert über .agents/hooks.json (lokale Quelle, noch nicht versioniert: `.agents/hooks.json`) (`Stop`-Lifecycle-Hook): Sichert bei Turn-Abschluss deterministisch `board.jsonl`, `members.json` (alle `63` Schwarm-Mitglieder), `plan.json`, `swarm.json` sowie den Git-Status/Diff aller `3` Worktrees mit `BACKUP_MANIFEST.json` (SHA-256).
2. **Sofortiges Vollgedächtnis nach `/compact` in 1 Lesezugriff (`< 1.500` Tokens):**
   - SWARM_AND_ARCHITECTURE_CAPSULE.json (lokale Quelle, noch nicht versioniert: `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`) bündelt Mission, `F-27`/`F-28`-Schutzgesetze, `E1`/`E2`/`E3`-Gates, alle `3` Worktree-HEADs, die komplette Dual-Cloud-Topologie (Azure `40.90.237.97`, GCP `shadow-control`, Cosmos DB, Foundry IQ), das 63-Mitglieder-Roster und alle Einstiegszeiger.
3. **100 % verlustfreier Gesamtarchitektur-Router über `L1–EOF` (`0` gelöschte/gekürzte Zeilen):**
   - build_lossless_master_router.py (lokale Quelle, noch nicht versioniert: `scripts/ops/build_lossless_master_router.py`) prüft kryptografisch den SHA-256-Hash des gesamten Originaltexts von [00-MASTER-ARCHITECTURE-PLAN.md](../../00-MASTER-ARCHITECTURE-PLAN.md), stellt einen kompakten 6-Cluster-Weiterleitungsrouter (`§1–§7` Vision/4-Maps/Atlas/Evolution, `§8–§16` Domänenwissen/5 Stores/8 Frameworks, `§17–§23` BQ/EDSS/Speicher, `§24–§27` Mathe/Leontief/UCB1/4D/Movy, `§28–§48` Cloud/CPG/8-Glieder, `§49` Ist-Synthese) voran und erzeugt 00-MASTER-INDEX.json (lokale Quelle, noch nicht versioniert: `docs/00-MASTER-INDEX.json`) sowie passende Kopfanker in [00-NAVIGATION-HUB.md](../../00-NAVIGATION-HUB.md) und [00-EDITOR-HANDOFF.md](../../00-EDITOR-HANDOFF.md).

---

## 8. Erweiterung B (23.11.2026): Azure Foundry IQ, Cosmos DB, Azure DevOps Wiki & GitHub-Wissensabfrage

Die Live-Bestandsprüfung in Resource Group `shadow` (`swedencentral`) bestätigte, dass die zentralen Wissensdienste bereits aktiv bereitstehen und direkt genutzt werden können:

| Dienst / Ressource | Verifizierter Live-Bestand | Konkrete Rolle für Architektur-, Plan- & Schwarm-Kontext |
|---|---|---|
| **Azure Cosmos DB (`shadow-memory-cosmos`)** | Aktiv (`Succeeded`), DB **`agent-memory`**, Container: `plan_chunks` (PK `/project`), `decisions`, `progress`, `sessions` | Maschinenlesbarer Single-Source-Spiegel aller `471+` SHA-256-adressierten Architektur-Chunks (`§1–§49`), Plan-Pakete (`PKG-01..PKG-36`), Schwarm-Entscheidungen (`#1–#335`) und Sitzungs-Kapseln. Abfragbar über `azureMcpServer::cosmos` und Python SDK. |
| **Microsoft Foundry IQ / Azure AI Search (`shadow-memory-search`)** | Aktiv (`running`), Index **`shadow-plan`** (`1536`-dim HNSW, gekoppelt an `shadow1-resource` Deployment `text-embedding-3-small`) | Hybride Volltext- + Vektor- + semantische Agentic-Retrieval-Abfragen über Masterplan, Fachberichte, Forschungsdokumente und Schwarm-Board (`azureMcpServer::search` & `foundryextensions`) — spart >90 % Kontextfenster gegenüber Volltext-Reads. |
| **Azure DevOps Wiki & GitHub Wiki Mirror** | Generiertes Portal 00-SHADOW-Architecture-and-Swarm-Wiki.md (lokale Quelle, noch nicht versioniert: `docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md`) (`docs/wiki/`) | Direkt als Git-gestütztes **Code-Wiki** in Azure DevOps (`https://dev.azure.com/shadowbug/shadow/_wiki` mit `AZURE_DEVOPS_EXT_PAT`) und in GitHub (`github-mcp-server`) einbindbar. |

---

## 9. Erweiterung C (23.11.2026): Geprüfte Plugin-/MCP-Matrix & Kostenbewusste Hybrid-Orchestrierung

### 9.1 Leistungsfähigste & stabilste Plugins / MCP-Server (geprüft)
1. **Bereits installiert & produktiv nutzbar (höchste Stabilität, kein Zusatz-Overhead):**
   - **`azureMcpServer`** (`cosmos`, `search`, `foundry`, `foundryextensions`, `storage`, `monitor`): Direkter nativer Zugriff auf `shadow-memory-cosmos` und `shadow-memory-search` (Foundry IQ).
   - **`github-mcp-server`**: Gezielte Code-, Commit-, Issue- und PR-Abfragen ohne lokales Voll-Clonen.
   - **`sui-shadow-audit-local`** & **`datacloud_bigquery_remote` / `datacloud_spanner_remote`**: Direkte Graph-/Sophia-/BigQuery-/Spanner-Abfragen.
   - **Native Antigravity Customization Engine (`.agents/hooks.json` + `.agents/skills/` + `AGENTS.md`/`GEMINI.md`):** Deterministische Lifecycle-Backups und Progressive Disclosure (`0` unnötige Tokens im Ruhezustand).
2. **Optionale Marketplace-Ergänzungen (bei Bedarf über Karte aktivierbar):**
   - **`Context7` (`antigravity-plugins-partners/plugin/context7`):** Lädt versionsgenaue Bibliotheks-Dokumentation (`kuzu`, `scipy`, `tokio`, `tonic`) punktuell statt große Doku-Seiten zu suchen.
   - **`Elephant-Goldfish Model` (`antigravity-plugins-official/plugin/egm`):** Strukturierte Trennung von Langzeit-Kontext und frischem Gegenprüfungs-Blickwinkel für Dokument-Reviews.

### 9.2 Rollen- & Kostenteilung der Modelle (bereit für die kommenden Gemini-Forschungen)
- **Lead-Architekt (`Gemini 4 Carbon`):** Hält den schlanken Steuerungskontext (`SWARM_AND_ARCHITECTURE_CAPSULE.json` + Plan-Artefakt), trifft Architekturentscheidungen, prüft kritische Übergänge und erweitert diesen Plan **ausschließlich additiv** (niemals überschreibend).
- **Kosteneffiziente Strukturierungs- & Indexierungs-Worker (`Gemini 3.8 Flash High` im Schwarm / `shadow-foundry/model-router` in OpenClaw):** Übernehmen breite Datei-Scans, JSON-Indexierung, Markdown-Weiterleitungen und Chunk-Exporte ohne Kürzungen.
- **Tiefen-Synthese & Unabhängige Fehlerkorrektur (`shadow-foundry/gpt-6.2-astra` + Schwarm-Spezialisten `@verifier`, `@mathgraph-2`, `@pkg-movy-v2`, `@pkg-memory-2`, `@pkg-vm`, `@gitops`):** Prüfen jede Modell-Ausgabe gegeneinander gegen echten Code (`Datei:Zeile`), Tests und Live-Readbacks ab, bevor ein Paket abgenommen wird.


---

## 10. Erweiterung D (24.11.2026): `PKG-37` — Codebase-Entschlackung, Statischer Call-/Schema-Graph, IDE-Index-Schutz & Vertex AI / Multi-Cloud-Hygiene

> [!WARNING]
> **Warum IDEs (Cursor, VS Code, Antigravity IDE) & Vertex AI Search früher falsche/verwirrte Antworten gaben:**
> 1. **Kontext-Explosion im IDE-Indexer:** Große Rohdaten-, Backup- und Historien-Ordner (`artifacts/`, `data/cloud_results_backup/`, `data/corpus/`, `docs/reports/`, `*.legacy_*`, `.venv/`, `target/`) lagen ungeschützt im Workspace und fluteten den semantischen Vektorindex mit veralteten Zahlen und JSON-Dumps.
> 2. **Ungefiltertes RAG in Vertex AI Search / Gemini Enterprise (`gdk`) & Foundry IQ:** Historische Entwürfe und aktive Verträge wurden ohne Versions-/Status-Filter (`ACTIVE_CORE` vs. `HISTORICAL_SUPERSEDED`) gemeinsam abgefragt (`answer_query`), statt deterministische Call-Graphen mit revisionsgefilterten Chunks zu kombinieren.

### Konkreter Bauplan für `PKG-37` (vor großen Refactorings ausführen, um Folgedefekte auszuschließen)
1. **Deterministischer Call-, Schema- & Blast-Radius-Scanner (`scripts/indexing/build_codebase_wiring_graph.py` → `docs/memory/CODEBASE_WIRING_AND_SCHEMA_GRAPH.json`):**
   - Parst in `< 5 s` per Python-`ast` + `cargo metadata` / Rust-Symbolscan + JSON/SQL/Kùzu-Schema-Parser:
     - **Wer ruft wen auf?** (Jedes Python-Modul, jede Rust-Datei, jedes CLI-Skript, jeder `systemd`-Service und jeder Test-Caller).
     - **Schema-Landkarte:** Welche JSON-, SQLite-, Kùzu-, BigQuery- und Protobuf-Schemas haben echte Writer **und** echte Reader — und welche sind doppelte/tote Alt-Schemas?
     - **Entschlackungs-Kandidaten (Quarantäne statt Blind-Löschen):** Listet alle `0-Caller`-Skripte/Hilfsdateien mit Sicherheits-Check auf, sodass überflüssiger Ballast kontrolliert ins Archiv verschoben wird, **ohne** eine einzige aktive Kette oder die `28` geschützten Crates zu beschädigen.
2. **IDE- & Cloud-Editor-Index-Hygiene (`.cursorignore`, `.ignore`, `.vscode/settings.json`, `.devcontainer/devcontainer.json`):**
   - Schließt `artifacts/`, `data/cloud_results_backup/`, `data/corpus/`, `docs/history/`, `*.legacy_*`, `pkg24_*`, `.venv/` und `target/` strikt aus dem Dateiwatcher und semantischen Index von **Cursor, VS Code, Antigravity IDE und GitHub Codespaces** aus (reduziert das Indexvolumen um >85 % auf echten Produktivcode + kanonische Doku).
3. **Saubere Multi-Cloud-Wissens-Synchronisation (Azure + GCloud Vertex AI / Gemini Enterprise + GitHub/DevOps):**
   - **Nur `ACTIVE_CORE`-gekennzeichnete Chunks + `CODEBASE_WIRING_AND_SCHEMA_GRAPH.json`** erhalten das Produktiv-Label im Index von **Azure Foundry IQ (`shadow-memory-search`)**, **Cosmos DB (`shadow-memory-cosmos`)** und **GCloud Vertex AI Search / Gemini Enterprise (`gdk` MCP)**.
   - Abfrageregel für alle KIs: Bei Vertex AI (`gdk`) und Foundry IQ immer **quellen- und revisionsgebundene Dokumentabfragen** (`search_documents` / `get_documents` mit `status=ACTIVE_CORE`) gegen den deterministischen Call-Graphen prüfen — niemals ungeprüfte Freitext-Synthesen alter Berichte übernehmen.


---

## 11. Erweiterung E.1 (24.11.2026): Schwarm-Datensicherung, 0-Token Worker-Compaction (`--compact-workers`) & 3-Stufen-Sub-Lead-Hierarchie gegen Kontingent-Explosion

> [!IMPORTANT]
> **Bewiesene Ursache des 20-Minuten-Kontingentverbrauchs (gemessen an `members.json` & `transcript.jsonl`):**
> **26 langlebige Schwarm-Mitglieder** trugen angewachsene Gesprächshistorien zwischen **`300 KB` und `2.117 KB` (`2,1 MB`!)** (u. a. `c9bed98d` `2.105 KB`, `c1144081` `1.797 KB`, `eec8500a` `1.539 KB`, `5664c14e` `1.423 KB`, `a55a7c11` `1.395 KB`). Jedes Aufwecken eines `2 MB`-Workers mit 15 Tool-Aufrufen sendet `~400.000 Tokens × 15 = ~6 Mio. Input-Tokens` für einen einzigen Auftrag! Gleichzeitig existiert im nativen Antigravity-Swarm kein Subagent-Slash-Command `/compact`, und `F-28` verbietet strikt `swarm(action="kill")`.

### 11.1 Deterministische 0-Token-Lösung (`--compact-workers`, 100 % `F-28`-konform)
1. **Maschinenlesbare Vollsicherung + Destillation bei `0` LLM-Tokens:** sync_swarm_and_architecture_memory.py (lokale Quelle, noch nicht versioniert: `scripts/ops/sync_swarm_and_architecture_memory.py`) (`--backup-swarm --compact-workers`) sichert `board.jsonl`, `members.json`, `plan.json` und Git-Diffs per SHA-256 und extrahiert aus allen `64` Worker-Transkripten deterministisch SWARM_WORKER_COMPACT_CAPSULES.json (lokale Quelle, noch nicht versioniert: `docs/memory/SWARM_WORKER_COMPACT_CAPSULES.json`) (`agentId`, letzte Board-Erkenntnis, Scratch-Pfade, `transcript_kb`, `quota_policy`).
2. **Einfrieren schwerer Alt-Worker im Ruhezustand (`0` Tokens dauerhaft, `0` `kill`):** Alle Worker mit `transcript_kb >= 300 KB` erhalten den Status `COMPACTED_ARCHIVE_KEEP_WAITING_DO_NOT_WAKE` — sie bleiben unangetastet im Swarm-UI sichtbar (`0` Tokenverbrauch in `waiting`), werden aber **nicht mehr direkt aufgeweckt**.
3. **3-Stufen-Hierarchie mit Zwischen-Leitern VOR `Coordinator (Carbon)`:**
   Statt dass 12 Einzel-Worker ungeprüfte Rohberichte direkt an `Carbon` senden, wird eine schlanke Führungs- und Prüfschicht vorgeschaltet:

```mermaid
flowchart TD
    Owner["Projektinhaber (Strategie & Freigaben)"] --> Carbon["Coordinator: Carbon<br/>(Liest nur geprüfte <60-Zeilen-Abnahmepakete + Kapsel)"]
    Carbon --> LP["1. @lead-planner (Planungs- & Mathe-Leiter)<br/>Steuert Atlas/Leontief/Graph-Spezialisten"]
    Carbon --> LI["2. @lead-impl (Implementierungs- & Framework-Leiter)<br/>Steuert Rust/Movy/Prover/Python-Writer (1 Writer/Datei)"]
    Carbon --> LR["3. @lead-reviewer (Qualitäts- & Gate-Prüfer)<br/>Prüft Diffs, Unit-Tests, 8-Glieder & Negativproben VOR Carbon"]
    Carbon --> LA["4. @azure-deploy-sync (Cloud-, Memory- & Deploy-Leiter)<br/>Steuert Azure 40.90.237.97, Cosmos DB, Foundry IQ, BQ & Wiki"]
    LP --> W1["Frische Kurz-Kontext-Worker (<8k Tokens)<br/>Gemini 3.8 Flash High + OpenClaw gpt-6.2-astra"]
    LI --> W2["Frische Disjoint-Writer (<8k Tokens)<br/>Gemini 3.8 Flash High + OpenClaw model-router"]
    LR --> W3["Unabhängige Gegenprobe & Test-Runner<br/>0 Code-Schreibrechte auf eigene Prüfobjekte"]
```

---

## 12. Erweiterung E.2 (24.11.2026): 7 Modulare On-Demand Framework- & Defensive Bug-Bounty-Skills (`~180` Ruhe-Tokens via Progressive Disclosure)

> [!TIP]
> **Warum dedizierte Framework-Skills den Tokenverbrauch senken UND die Trefferquote vervielfachen:**
> Laut Antigravity Customization Engine (`agy-customizations`) injizieren Skills unter `.agents/skills/<name>/SKILL.md` im Ruhezustand **nur Name + 1-Zeilen-Beschreibung (`~25` Tokens pro Skill = `~180` Tokens gesamt)**. Das tiefe Fachwissen (exakte CLI-Flags, ABI-Hook-Regeln, Move-2024-Spec-Syntax, BCS-Layout, bekannte Panic-Fallen) lädt **nur derjenige Spezialist on-demand**, der genau an diesem Framework arbeitet! Alle Analysen und PoC-Verifikationen bleiben dabei strikt defensiv auf lokalem Korpus und isolierten lokalen Forks (`:9002/:9005`).

| Skill-Name (`.agents/skills/`) | Ziel-Spezialisten | Gekapseltes Tiefenwissen (0 Ruhe-Overhead für andere Agenten!) |
|---|---|---|
| **`shadow-movy-fuzzer`** | `@lead-impl`, Movy-Worker | `Movy v0.0.4` (`10` Crates, `488 pub fn`s): gezielte Scope-Filter (`--include-functions`, `--include-modules`, `--onchain-fallback`, `--unpublished-dependencies`), `trace-tx`, ABI-exakte `movy_pre_`/`movy_post_`-Hooks (`hooks.rs:131`), Auswertung aller 7 Sui-Oracles (`Proceeds`, `Overflow`, `PrecisionLoss`, `TypedBug`, `TypeConversion`, `BoolJudgement`, `InfiniteLoop`) & `strip_hooks_only` vor `:9005`-Replay. |
| **`shadow-prover-smt`** | Formal-Spec- & Solver-Worker | `external_frameworks/sui-prover` (`5` Crates, `1.495 pub fn`s): Einbindung der 4 nativen Spec-Packages (`prover`, `sui-prover`, `sui-specs`, `move-stdlib`) + offizieller Asymptotic `spec-reference.md`, gezielte Einzel-Funktions-Beweise (`--functions <fn> --explain --split-paths --use_array_theory --skip-fun-no-abort`) + `Z3`/`cvc5` `QF_BV256` Formel-SHA256-Racer. |
| **`shadow-revela-decompiler`** | Bytecode- & Upgrade-Worker | `revela -b <module.mv>` Digest-Cache (`<cache>/decompiled/<pkg_digest>/`) für Closed-Source-Pakete (`navi_prime`, `turbos`, `aftermath`, `supra`) + `version_map_pilot` (`first_affected <= v < first_fixed`) + `dual_graph::diff_cross_package_upgrade` für `W2_VERSION_SKEW`. |
| **`shadow-scanner-skry-knowdit`** | Static-Triage-Worker | `Skry` Datalog (`SHADOW_SKRY_SRC`, 8 Kanten -> `kuzu_l2_db`), `MoveScanner` (`CAP-01..TIME-12`), `Knowdit` (`knowdit scan` + `import_to_neo4j.py`) inkl. verpflichtender 2-Stufen-Übergabe an `sui-prover --functions` / `movy --include-functions` im selben Zyklus. |
| **`shadow-parallax-ptb`** | Replay- & Gate-C-Worker | `PARALLAX :9002/:9005` HTTP/2 gRPC: generischer `TypeTag`-Parser (`Pool<CoinA, CoinB>`), `Argument::Result`/`NestedResult`-Verkettung (Flash-Loan -> Swap -> Repay), gefundeter Fork-Sender, reale `SimulateTransaction`-Balance-Change-USD-Rechnung via 149-Byte Pyth BCS + gekoppelter Patched-Negative-Control (`<= \$0`). |
| **`shadow-leontief-atlas`** | `@lead-planner`, Mathe-Worker | Quality Atlas ID-Rückgrat (`doc_package_key != move_package_digest` via `DOCUMENTS`), `atlas_batch_pilot` (`274,8×` Speedup), 3-Stufen Sparse-Leontief + Adjoint, Fixed-Share/Discounted Hedge (`five_conditions.py`, Floor $w \ge 0.05$) & `offline_timeseries_parity.py`. |
| **`shadow-azure-memory-sync`** | `@azure-deploy-sync` | Azure `40.90.237.97` 3-Schichten-Deploy (`/srv/shadow/ref`, `/mnt/shadow-stage`, `/opt/shadow/current`), `shadow-memory-cosmos` (4 Container inkl. `sessions` PK `/agentId`), `shadow-memory-search` (`100`er-Batching + `1536`-d `contentVector` über `shadow1-resource.cognitiveservices.azure.com`), BigQuery & DevOps/GitHub Wiki. |

---

## 13. Erweiterung E.3 (24.11.2026): Forensische Auflösung von `E2/E3 = 0` (`Blocker #1..#10`) — Verbindliche Schärfung für `PKG-30` & `PKG-33`

Der Tiefen-Audit durch `@pkg-movy-v2` ([audit_why_zero_framework_findings_20261124.md](audit_why_zero_framework_findings_20261124.md)) und `@inventory-2` ([audit_full_worktree_frameworks_adapters_600fns_20261124.md](audit_full_worktree_frameworks_adapters_600fns_20261124.md)) bewies, dass `E2 = 0` / `E3 = 0` auf **7 harte Code-Blockaden** zurückgeht, die in **`PKG-30`** und **`PKG-33`** exakt behoben werden:

1. **Global-Stopp #1 in `PKG-30` beheben (`rust_controller/src/main.rs:5055-5078`):** `verify_causal_witness_match` gibt aktuell an Zeile `5077` für jeden `Z3/cvc5/SMT`-Co-Verifier pauschal `return false;` zurück. **Fix:** Gibt `true` zurück, genau dann wenn `provenance == "BYTECODE_GROUNDED_SMT2"`, derselbe `formula_sha256` an `target_module::target_function` + `source_sha256` gebunden ist **und** der transmutierte BCS-Seed im lokalen Movy/`:9005`-Replay denselben Pfad auslöst.
2. **Global-Stopp #2 in `PKG-30` beheben (`rust_controller/src/main.rs:3554-3559, 3214-3221`):** `aggregate_framework_validation` wird mit `..FrameworkValidationEvidence::default()` aufgerufen, wodurch `real_gate.tier` fest auf `"E1"` klebt (`L3590` `E3` & `L3594` `E2` tot!). **Fix:** Reale `witness_digests`, `unpatched_profit_usd`, `patched_profit_usd`, `checkpoint` und `parallax_mainnet_fork_reproduced` übergeben + aktiven Consumer für `live_validation_queue` verdrahten.
3. **Global-Stopp #3 & #4 in `PKG-30`/`PKG-33` beheben (`rust_controller/src/parallax_fork.rs:864-876, 1187-1279, 1491`):**
   - `type_arguments = []` (`L1269`) durch vollständigen `TypeTag`-BCS-Serializer aus `move_calls[].type_arguments` ersetzen (macht generische Pools `Pool<CoinA, CoinB>` auf `:9005` überhaupt erst aufrufbar!).
   - `Argument::Result(u16)` & `NestedResult(u16, u16)` (`L1187-1196`) für mehrstufige PTBs serialisieren, `0xdeadbeef`-Test-Hooks strippen, gefundeten Fork-Sender nutzen, DoS/Freeze-Divergenz für `E2` ohne `SUCCESS`-Zwang zulassen und Netto-USD-Extraktion aus realen `SimulateTransaction`-`balance_changes` × lokalen `149B` Pyth-Preisen (geprüft gegen Patched-Control $\le \$0$) berechnen!
4. **Global-Stopp #5 in `PKG-33` beheben (`vm_execution_bridge.rs:1483-1631`):** Tautologische `ensures(result >= 0)` Companion-Specs durch echte protokollgebundene Specs (`#[ext(spec(prove, target = ...))]` unter Nutzung von `external_frameworks/sui-prover/packages/sui-specs` sowie `--functions <fn> --explain --split-paths --use_array_theory --skip-fun-no-abort`) ersetzen.
5. **Global-Stopp #6 & #7 in `PKG-33` beheben (`hooks.rs:131`, `main.rs:2194, 2476-2854`):** Movy-Oracles über `movy_control_<t>.json` + ABI-passende Hooks + gezieltes `--include-functions` steuern, `ProceedsOracle`/`OverflowOracle`/`PrecisionLossOracle` in `main.rs:2194` auswerten und Treffer aus `Revela`/`Skry`/`MoveScanner`/`Knowdit` automatisch im selben Zyklus an `sui-prover --functions` + `movy --include-functions` weiterreichen.

---

## 14. Erweiterung E.4 (24.11.2026): Integration aller OpenClaw-Piloten (`research/*`) & Schließung aller 24 `@verifier`-Punkte (`M-01..M-24`)

Alle `24` im Gegenprüfungsbericht von `@verifier` ([audit_master_plan_missing_items_20261124.md](audit_master_plan_missing_items_20261124.md)), `@ocresearch-2` und `@mathgraph-2` identifizierten Lücken sind hiermit verbindlich geschlossen:

1. **Wiederverwendung aller 4 OpenClaw-`research/*`-Verzeichnisse (`43/43` Tests grün — `M-11`, `M-12`):**
   - `research/atlas_batch_pilot/{batch.py,bench.py}` (`274,78×` Warm-Speedup; inkl. Import-Fallback-Fix in `bench.py:17`) -> in `PKG-32` versionieren & produktiv einbinden.
   - `research/version_map_pilot/pilot.py` (`first_affected <= version < first_fixed`, Precision `1.0`) -> direkt in `PKG-33` für `W2_VERSION_SKEW` nutzen.
   - `research/telemetry_presence_check/presence.py` (`measured_zero != missing`) & `edge_memory/offline_timeseries_parity.py` -> in `PKG-31`/`PKG-34` für Telemetrie- & 6-Store-Parität nutzen.
   - `research/quality_atlas/{MOVE_RUST_DESIGN.md,five_conditions.py,RELEASE_LEARNING_RESULT.md}`:
     - **Strikte Identitätstrennung (`M-08`):** `doc_package_key` (Doku-Atlas) $\neq$ `move_package_digest` (On-Chain-Bytecode), verknüpft ausschließlich über explizite `DOCUMENTS`-Kante.
     - **Fixed-Share / Discounted Prequential Hedge (`PKG-32` Pflicht):** Ungedämpftes Hedge kollabiert nach Regime-Shift + Delay (`brier_adaptive = 0.50153` vs. `brier_equal = 0.26721`!). `PKG-32` erzwingt daher Fixed-Share-Mischung + Gewichts-Floor $w \ge 0.05$, Companion-Stabilität $\rho(\mathcal{C}) < 1$, Matrix-Orientierungsfix `A[target,source]`, `KeyError`-Reserve-Fix (`nonlinear_graph_engine.py:255-261`) sowie Beförderung Stufe 1→2→3 nur bei Out-of-Sample-Sieg über die Baselines „nur direkt“ und „1-Hop-Nachbar“ (`M-09`).
2. **Governance-, Worktree-, Speicher- & Dauerbetriebs-Präzisierungen (`M-01..M-07`, `M-10`, `M-13..M-24`):**
   - **3 Worktrees (`M-01`, `M-04`):** `Shadow1` (`c8eaacf`), `Shadow1-PKG28C-Uebergabe` (`36eed4d`, Basis `29dc342`, `58` Commits seit `bd411f8`) und `Shadow1-main` (`0ab16ba` + 5 lokale dirty Dateien — niemals blind mergen); Workboard `default / fa5f9e9e` + 11-Felder-Übergabeformat (`M-02`); Bereinigung des veralteten `skills/shadow-coordinator/SKILL.md` in `PKG-29` (`M-15`).
   - **Speicher-Grenzen & 6-Store-Probe (`M-03`, `M-06`, `M-07`, `M-16`):** Knoten-/Episodenzahlen über Kùzu L1/L2/CPG, Neo4j (`192.168.178.41`), Jetson (`192.168.178.36`), Sophia & Cognee sind Projektionen und **nicht addierbar**; externe Git-Pin-Trust-Root für `verifikationswissen`; Muster-Genealogie `26→38→54→75→94` & `§20→§22`-Nummernlücke dokumentiert; `PKG-31`/`PKG-34` prüft **1 identische Artefakt-ID über alle 6 Stationen** (`Kùzu`, `Neo4j`, `BigQuery`, `Spanner` optional/explizit, `Sophia III`, `Cognee`); `TENET`/`THF`/`MR-HRNN`/`Neuraxon` bleiben klar als externe Forschungskonzepte ohne aktive Laufzeitschnittstelle abgegrenzt.
   - **Rollen- & Anti-Wildwuchs-Fix (`M-23`, `M-24`):** In **`PKG-34`** sind `@gitops` + `@pkg-rust-v2`/`@pkg-memory-2` die Writer, während **`@verifier` strikt READ-ONLY** prüft! In **`PKG-37`** wird kein zweites Index-Skript angelegt, sondern das kanonische build_worktree_ast_and_wiring_index.py (lokale Quelle, noch nicht versioniert: `scripts/indexing/build_worktree_ast_and_wiring_index.py`) erweitert.
   - **Tier-4 Azure-Dauerbetriebsabnahme (`M-10`, `PKG-35`) & W1-5-Platten-Grenze (`M-05`, `PKG-36`):** „Läuft auf Azure (`40.90.237.97`)“ gilt erst nach **$\ge 24\text{ h}$ Dauerbetriebs-Soak-Run + `systemctl restart` + VM-Reboot** mit identischem Release-SHA-256, `0` OOMs und kaltem Readback; `W1` prüft alle 5 GCP-Platten (`250 + 35/30/30/100 GB`) erst nach separater Kosten-/Writer-Freigabe.
   - **Cloud-Memory-Pipeline-Fixes (`M-18..M-21` — bereits direkt in `sync_swarm_and_architecture_memory.py` umgesetzt!):** `100`er-Batching statt `docs[:100]`-Trunkierung, `1536`-d `contentVector` über `https://shadow1-resource.cognitiveservices.azure.com`, 4-Container-Routing (`plan_chunks`, `decisions`, `progress`, `sessions` mit PK `/agentId`), `status=ACTIVE_CORE` und kanonische 5 Wissensklassen im Wiki.

---

## 15. Erweiterung E.5 (24.11.2026): Ehrliche Plugin-Bilanz, Editor-Synchrones Komponenten-Ledger & Direkte Cloud-Code-Abfragen (`PKG-37` & `PKG-38`)

### 15.1 Ehrliche Bewertung unserer installierten Plugins: Was hilft wirklich — und was nicht?
| Plugin / Mechanismus | Ehrlicher Nutzen für Gedächtnis, Code-Wissen & Fortschritt | Grenze / Warum es allein nicht reicht |
|---|---|---|
| **Native Swarm UI + `.agents/hooks.json` (`--backup-swarm --compact-workers`)** | **SEHR HOCH** für Live-Orchestrierung & Board-Entscheidungen (`#1..#343`). | Liegt unter `<appData>/brain/<id>/` -> für **VS Code, Cursor (separat), GitHub Codespaces & OpenClaw unsichtbar**, wenn es nicht ins Repo + Cloud gespiegelt wird! |
| **`azureMcpServer` (`cosmos` + `search` Foundry IQ)** | **SEHR HOCH** für editor- und sitzungsübergreifende Abfragen (`shadow-memory-cosmos` 4 Container + `shadow-memory-search` `1536`-d Vektorsuche, `47,55 MB` frei für `>5.000` Code-&-Plan-Karten). | Braucht sauberes Chunking mit `status=ACTIVE_CORE` + deterministischem AST-Index (jetzt in `sync_swarm_and_architecture_memory.py` aktiv). |
| **`datacloud_bigquery_remote` (`shadow_asi_arch`)** | **HOCH** für SQL-Abfragen über den `373.740`-Suchraum, `4.060` Paare und die 4 AST/Call-Graph-Tabellen ohne lokales Datei-Lesen. | Kein Echtzeit-Ersatz für lokale Git-/Worktree-Diffs. |
| **`sui-shadow-audit-local` MCP** | **MITTEL–HOCH** für gezielte Sophia-/Defensivkatalog-/Graph-Checks. | Zeigt standardmäßig auf lokale/GCP-Umgebungsvariablen; ersetzt kein strukturiertes Komponenten- & Release-Ledger. |
| **`context7_context7` & `github-mcp-server`** | **HOCH** für exakte Crate-/SDK-Doku (`kuzu`, `tonic`, `scipy`) & Remote-Git/PR-Abgleich ohne Token-Ballast. | Halten keinen internen Projektfortschritt. |
| **`gdk` (Google Developer Knowledge) & `gdrive`** | **GERING für internen SHADOW-Code** (nur bei Google-Cloud-API-Fragen bzw. Drive-Dateien nützlich). | Niemals für interne SHADOW-Architekturfragen nutzen. |

### 15.2 Editor-übergreifende Fortschritts- & Komponenten-Struktur (Antigravity App + Cursor + VS Code + Codespaces + OpenClaw)
Damit jede KI in **jedem Editor** sofort denselben Stand hat, wurde das maschinen- und menschenlesbare Ledger **COMPONENT_AND_PIPELINE_LEDGER.json (lokale Quelle, noch nicht versioniert: `docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json`)** im Git-Repo angelegt (und automatisch nach Cosmos DB `progress` + Foundry IQ `shadow-plan` + Wiki gespiegelt):
- Jede Komponente (jedes der 8+ Frameworks, Rust-Controller + 36 Crates, Python-Kognition, Graphen/5 Stores, Leontief+Atlas, Cloud/Telemetry) dokumentiert stückweise erweiterbar:
  1. **Funktionen & CLI/gRPC-Schnittstellen** (z. B. `488 pub fn`s Movy, `1.495 pub fn`s Sui-Prover)
  2. **Vorwärts-Datenfluss (`Speist Daten von X über IPC/gRPC nach Z`)**
  3. **Rücklauf-Schleife (`Erfolg/Falsifikation -> UCB1 / Sophia / Cognee / Kùzu / Hedge`)**
  4. **Exakte Reifestufe:** `RESEARCH` → `PLAN` → `IMPL` → `UNIT_TEST` → `DEBUG` → `STAGING_CANARY` → `PROD`
  5. **Offener Forschungs-, Implementierungs- & Debug-Bedarf** + zugeordnetes `PKG-xx`.

### 15.3 `PKG-38` (Neu in Ausführungs-Queue direkt mit `PKG-37`): Hierarchische Sub-Leads, 7 Framework-Skills & 1-Befehl-Code-Query
- **Umfang (`PKG-38`):**
  1. Anlegen der **7 progressiven Framework-Skills** unter `.agents/skills/shadow-{movy-fuzzer,prover-smt,revela-decompiler,scanner-skry-knowdit,parallax-ptb,leontief-atlas,azure-memory-sync}/SKILL.md` + Synchronisation leichter `.cursor/rules/*.mdc`-Pointer (`alwaysApply: false`) für Cursor/VS Code.
  2. Erweiterung von `build_worktree_ast_and_wiring_index.py` + `sync_swarm_and_architecture_memory.py --query <symbol|module|framework>` + `--live`-Upload aller Code-AST-, Ledger- & Plan-Karten nach **Foundry IQ (`shadow-memory-search`)**, **Cosmos DB (`shadow-memory-cosmos`)**, **BigQuery (`shadow_asi_arch`)** und **Azure DevOps / GitHub Wiki**, sodass jeder Worker in `< 300` Tokens gezielt Funktionen, Aufrufer und Dataflows abfragt statt Module komplett zu lesen.
  3. Etablierung der **4 Zwischen-Leiter (`@lead-planner`, `@lead-impl`, `@lead-reviewer`, `@azure-deploy-sync`)** vor `Coordinator (Carbon)`.


---

## 16. Erweiterung F (24.11.2026): 5-Abteilungs-Triaden (`Planer + Leiter + Prüfer` je Architekturteil), 429-Abbruch-Wächter & Persönlicher Berichts-/Hauptdatei-Zugriff für jedes Mitglied

### 16.1 Exakte Diagnose aller 64 Schwarm-Mitglieder: Kontextgrößen, `429`-Abbrüche & Entscheidung zu „Swarm-Compact“
Über SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP.json (lokale Quelle, noch nicht versioniert: `docs/memory/SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP.json`) wurden **alle 64 Mitglieder** bei `0` Tokenverbrauch auf ihre exakte Transkriptgröße, offene Aufträge (`last_coord_mention_seq > last_post_seq` = durch Host-`429` oder Neustart abgebrochene Läufe!) und ihre eigenen Berichte geprüft:

1. **Warum `429`-Abbrüche bisher im Swarm-Status unsichtbar blieben — und wie wir das jetzt dauerhaft abfangen:**
   - Bei einem API-`429 (RESOURCE_EXHAUSTED)` verwirft der Host den abgebrochenen Turn vor dem Board-Post und setzt den Worker still zurück auf `waiting`/`stopped`.
   - Unser neuer **0-Token-Abbruch-Detektor** (`last_coord_mention_seq > last_post_seq` in `SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP.json`) hat alle betroffenen Mitglieder sofort offengelegt:
     - **Gestern Nacht (`#334` / `#337`):** `@pkg-movy-v2` (`2.129,6 KB`, schrieb `audit_why_zero_framework_findings_20261124.md` `26,7 KB` vollständig auf Disk, brach dann beim Board-Post mit `429` ab — durch `#341` gesichert) und `@docsindex-2` (`200,7 KB`, `00-MASTER-INDEX.json` `289` Sektionen gesichert). (`@inventory-2` `#342`, `@azure-deploy-sync` `#343`, `@pkg-memory-v2` `#344` und `@master-2` `#345` haben ihre Bestandsaufgaben heute sauber abgeschlossen!)
     - **Frühere `#318`-Welle (vor `9eb1ee5`/`a87fc4d`):** `@pkg-engine-v2` (`2.117,1 KB`), `@pkg-rust-v2` (`1.458,1 KB`), `@wiring-v2` (`666,0 KB`) — deren Hauptteile wurden durch OpenClaw in `9eb1ee5`/`a87fc4d` übernommen, die verbliebenen Restlücken (`real_framework_runner.py`, `anti_fp_gate.py`, `protocol_analyzers.py`, `storage_router.rs`) sind exakt in **`PKG-30..PKG-33`** eingeplant.
2. **Entscheidung zu „Compact für den Schwarm“ (Kontingent schützen, 0 Risiko, `F-28` 100 % gewahrt):**
   - **Technischer Fakt:** Einzelne Swarm-Worker besitzen keinen eigenen UI-Slash-Befehl `/compact`; würde man alle 47 lebenden Worker per Nachricht aufwecken, um sie selbst zusammenfassen zu lassen, würden allein die **9 `🔴 ROT`-Mitglieder (`> 900 KB`, bis `2,13 MB`!)** sofort Millionen Tokens verbrennen!
   - **Verbindliche Ampel-Regel ab sofort (überlegen & kontrolliert statt blindem Aufwecken):**
     - **`🟢 GRÜN (< 350 KB / < 85k Tokens)`:** Direkt und günstig einsetzbar (insb. auf `Gemini 3.8 Flash High`).
     - **`🟡 GELB (350–900 KB)`:** Nur gezielt für kurze Fachaufgaben aufwecken oder auf `Gemini 3.8 Flash High` umschalten.
     - **`🔴 ROT (> 900 KB: u. a. pkg-movy-v2 2,13 MB, pkg-engine-v2 2,12 MB, verifier 1,80 MB, mathgraph-2 1,54 MB, pkg-rust-v2 1,46 MB, pkg-vm 1,40 MB)`:** Bleiben unangetastet in `waiting` (`0` Ruhe-Tokens, `0` `kill` gem. `F-28`!). Ihre gesamten bisherigen Berichte stehen in ihrem **Mitglieds-Dossier**, sodass schlanke Abteilungs-Worker nahtlos darauf aufbauen, ohne jemals `2 MB` Alt-Transkript mitschleppen zu müssen!

---

### 16.2 Die 5-Abteilungs-Triaden-Architektur: Je Architektur-Bereich ein eigener `Planer + Leiter + Prüfer` VOR `Coordinator Carbon`

Damit **jeder Teil der Gesamtarchitektur** parallel, fehlerfrei und kontingentsparend vorangetrieben wird, erhält **jede der 5 Fachabteilungen** eine eigene dreiköpfige Führungstriade (**`Bereichs-Planer` → `Bereichs-Leiter` → `Bereichs-Prüfer`**), die die jeweiligen Spezialisten-Members führt und **erst nach bestandener Bereichs-Prüfung** ein kompaktes, verifiziertes Übergabepaket an **`Coordinator (Carbon)`** (und über `Carbon` an den **Projektinhaber**) übergibt:

```mermaid
flowchart TD
    Owner["Projektinhaber (Strategie, Freigaben & Gemini-Forschungen)"]
    Carbon["Coordinator: Carbon<br/>(Gesamtsynthese, Abteilungs-Kopplung & Owner-Bericht)"]
    Owner <--> Carbon

    subgraph D1["Abteilung 1: Frameworks, Fuzzer, Decompiler & Prover"]
        D1T["Planer: fw-planer | Leiter: fw-leiter | Prüfer: fw-pruefer"]
        D1M["Members & Dossiers: pkg-movy-v2, pkg-movy-2, wiring-v2, wiring-2, fw-bq-check<br/>Skills: movy-fuzzer, prover-smt, revela, scanner-skry-knowdit, parallax-ptb"]
        D1T --> D1M
    end

    subgraph D2["Abteilung 2: Rust-Controller, 36 Crates, IPC & Telemetrie"]
        D2T["Planer: rust-planer | Leiter: rust-leiter | Prüfer: rust-pruefer"]
        D2M["Members & Dossiers: pkg-rust-v2, pkg-rust-2, pkg-ops-2, pkg-autonomy, denksystem-check<br/>Scope: 28 Controller-Module, 28 geschützte Crates, Gate A-D, :9090/:9101"]
        D2T --> D2M
    end

    subgraph D3["Abteilung 3: Graphen, Gedächtnis & 5 Wissensklassen"]
        D3T["Planer: graph-planer | Leiter: graph-leiter | Prüfer: graph-pruefer"]
        D3M["Members & Dossiers: pkg-memory-2, pkg-memory-v2, pkg-engine-v2, pkg-cpg-movy, core-search<br/>Scope: Kùzu L1/L2/CPG, Sophia III, Cognee, PUMA, Graphnosis, Neo4j, BQ 373.740"]
        D3T --> D3M
    end

    subgraph D4["Abteilung 4: Adaptive Mathematik, 4-Maps / Atlas & Leontief"]
        D4T["Planer: math-planer | Leiter: math-leiter | Prüfer: math-pruefer"]
        D4M["Members & Dossiers: mathgraph-2, mathgraph-v2, ocresearch-2, ocresearch-v2<br/>Scope: 3-Stufen Sparse-Leontief, Quality Atlas, Fixed-Share Hedge, UCB1, 4D MAP-Elites"]
        D4T --> D4M
    end

    subgraph D5["Abteilung 5: Dual-Cloud Deploy, Memory-Portale & Multi-Editor-GitOps"]
        D5T["Planer: cloud-planer | Leiter: azure-deploy-sync | Prüfer: verifier"]
        D5M["Members & Dossiers: pkg-vm, platforms-2, gitops, docsindex-2, inventory-2, ctrldocs-2<br/>Scope: Azure 40.90.237.97, GCP, Cosmos DB, Foundry IQ, Wiki, Cursor/VS Code/AGY Sync"]
        D5T --> D5M
    end

    Carbon <--> D1T
    Carbon <--> D2T
    Carbon <--> D3T
    Carbon <--> D4T
    Carbon <--> D5T
```

| Abteilung | Architektur-Domäne & Pakete | 1. Bereichs-Planer *(Feinspezifikation & Aufrufer-Check)* | 2. Bereichs-Leiter *(Steuert Members, 1 Writer/Datei)* | 3. Bereichs-Prüfer *(Tests, Negativprobe & 8-Glieder VOR Carbon!)* |
|---|---|---|---|---|
| **Abt. 1 — Frameworks & PoC-Verifikation** | `Movy v0.0.4` (`488 pub fn`s), `Sui-Prover` (`1.495 pub fn`s + `sui-specs`), `Revela`, `Skry`, `MoveScanner`, `Knowdit`, `Z3/cvc5`, `PARALLAX :9002/:9005` (`PKG-30`, `PKG-33`) | Prüft CLI-Flags (`--include-functions`, `--functions --explain`), ABI-Hooks & `COMBO-1..5` über den AST-Index (`<300` Tokens). | Verteilt disjunkte Teil-Claims an Framework-Spezialisten (`Flash High` / OpenClaw `shadow-framework-engineer`). | Prüft reale Ausführung, `TypeTag`/`Result`-BCS, Non-Vacuity & Patched-Control ($\le \$0$), bevor er an `Carbon` meldet. |
| **Abt. 2 — Rust-Controller, IPC & Telemetrie** | `rust_controller/src/*` (`28` Module), `36` Crates (`28` geschützt via `F-27`), `/dev/shm/shadow_ipc/*`, `:9090/:9101` (`PKG-30`, `PKG-31`, `PKG-34`) | Plant exakte Struct-/Gate-Änderungen (`main.rs:5077`, `main.rs:3554`, `live_validation_queue`) ohne Crate-Bruch. | Koordiniert Rust- & Telemetrie-Writer (kein Doppel-Schreiben auf `main.rs` oder `storage_router.rs`). | Führt `cargo test --offline`, `gitops_guard.py` (`28` Crates + `monitor.rs`) & `telemetry_presence_check` aus. |
| **Abt. 3 — Graphen, Memory & 5 Stores** | `kuzu_db` (L1), `kuzu_l2_db`, `kuzu_cpg.db` (AST/CFG/CPG), `Sophia III`, `Cognee`, `PUMA`, `Graphnosis`, `Neo4j`, `BigQuery` (`PKG-31`, `PKG-34`) | Plant Lock-Reihenfolge (`L2.close() -> CPG`), 5 Semantikkanten & 6-Store-Synchronisationsprobe (`1` Artefakt-ID). | Steuert `edge_memory/*`- & Store-Writer (`1` Writer-Lock pro DB, `0` DB-Reset). | Prüft `23+20` Memory-Pytests (`#344`), `offline_timeseries_parity.py` & `UNPROVEN != FALSIFIED`. |
| **Abt. 4 — Leontief, Quality Atlas & Mathe** | `research/{quality_atlas,atlas_batch_pilot,version_map_pilot}`, `nonlinear_graph_engine.py`, `cartography_and_4maps.py`, `UCB1`, `4D MAP-Elites` (`PKG-30`, `PKG-32`) | Spezifiziert Stufe 1–3 Sparse-Leontief, `doc_package_key != move_package_digest` & Fixed-Share Hedge (`w >= 0.05`). | Steuert Mathe-/Atlas-Implementierer (`274,8×` Batch-Index, Matrix-Orientierung `A[target,source]`). | Prüft `43/43` Research-Unittests, `five_conditions.py`, 5 numerische Guards & 30-Run-A/B-Benchmark. |
| **Abt. 5 — Cloud, Deploy & Multi-Editor-Sync** | Azure `40.90.237.97` (`3`-Schichten), GCP `34.159.252.178`, `shadow-memory-cosmos`, `shadow-memory-search`, DevOps/GitHub Wiki, Cursor/VS Code/AGY (`PKG-29`, `PKG-35..38`) | Plant atomare Git-Commits `A..G`, Cosmos/Foundry-Schema, `.cursor/rules` & Azure-Release-Symlinks. | `@azure-deploy-sync` + `@gitops` führen Staging, Cloud-Index-Uploads & saubere Worktree-Gates (`36eed4d`) aus. | Prüft SHA-256-Manifeste, 100 % Chunk-Indexierung (`contentVector`), Clean-Checkout-Tests & **Tier-4 24h-Azure-Soak**. |

---

### 16.3 Verbindlicher Sichtbarkeits- & Zugriffsvertrag für JEDES Schwarm-Mitglied (Hauptdateien + Eigene Berichte + Projektstruktur)

Kein Mitglied arbeitet mehr „blind“ mit nur einem kleinen JSON-Schnipsel. Jeder Brief an ein Abteilungs-Mitglied enthält automatisch seinen **4-Punkte-Sichtbarkeitsblock** aus SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP.json (lokale Quelle, noch nicht versioniert: `docs/memory/SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP.json`):

1. **Eigene Historie & Eigene Berichte des Mitglieds (`own_reports` + `own_board_post_seqs`):** Jedes Mitglied (und jeder Nachfolge-Spezialist in derselben Abteilung) sieht sofort seine eigenen bisherigen Fachberichte in `scratch/*.md` und `docs/reports/*.md` sowie seine letzten Board-Entscheidungen — `0` Wissensverlust über eigene Vorarbeit!
2. **Vollständige Projekt- & Worktree-Struktur (`~3.400` Tokens):** 00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md (lokale Quelle, noch nicht versioniert: `docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`) + COMPONENT_AND_PIPELINE_LEDGER.json (lokale Quelle, noch nicht versioniert: `docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json`) (`Funktionen -> X nach Z -> Rücklauf -> Stage -> Offene Lücken`).
3. **Gezielter Zugriff auf alle Haupt-Pläne (`StartLine..EndLine` statt 200k Voll-Load):**
   - Gesamtarchitektur (`§1–§49.20`): [00-MASTER-ARCHITECTURE-PLAN.md](../../00-MASTER-ARCHITECTURE-PLAN.md) über 00-MASTER-INDEX.json (lokale Quelle, noch nicht versioniert: `docs/00-MASTER-INDEX.json`)
   - Repo-Umsetzungs-/Abnahmevertrag: [implementation_plan.md](../../../implementation_plan.md)
   - Aktiver Vollarchitektur- & Ausführungsplan (`§1–§16`, `PKG-29..PKG-38`): [shadow1_full_architecture_master_plan.md](shadow1_full_architecture_master_plan.md)
4. **Direkte 1-Befehl-Code-/Dataflow-Abfrage (`< 300` Tokens):** `python scripts/ops/sync_swarm_and_architecture_memory.py --query "<modul|funktion|framework>"` (lokal `< 50 ms` sowie identisch in **Foundry IQ `shadow-memory-search`**, **Cosmos DB `shadow-memory-cosmos`**, **BigQuery `shadow_asi_arch`** und **DevOps/GitHub Wiki**).


---

## 17. Erweiterung G.1 (24.11.2026): 3-fach Geprüfte Speicher- & Bus-Entscheidung — `Kùzu CSR + SQLite WAL + Arrow IPC v2` statt `ArcadeDB` & Vollständige Ablösung von Losem JSON (`Abt. 1, 2, 3` + `gpt-6.2-astra`)

> [!IMPORTANT]
> **Einstimmiges Urteil aller Prüfer (`@graph-pruefer` `#389`, `@rust-pruefer` `#392`, `@fw-pruefer` `#383`, `@verifier` `#400` & OpenClaw `gpt-6.2-astra`):**
> **KEINE Primärmigration auf `ArcadeDB`, `Memgraph` oder `SurrealDB`!**
> - **Warum `ArcadeDB` abgelehnt wird:** Benötigt JVM-Heap + Off-Heap + GC-Pausen (kritisch auf dem `8 GB` Jetson Orin Nano und unnötig neben `6` Movy-Workern auf Azure), bietet kein lokales `/dev/shm` Apache-Arrow-Zero-Copy-Mapping zwischen Rust & Python und wäre redundant zu `Neo4j (:7687)` ohne gemeinsame Transaktion über externe Tools.
> - **Gewählte Hochleistungs-Architektur (`F-28` 100 % gewahrt):** Beibehaltung und Ausbau von **`Kùzu CSR (0.11.3)`** (`kuzu_db`, `kuzu_l2_db`, `kuzu_cpg.db`) + **`Sophia III SQLite WAL`** (`asi_arch_memory.db`) + **einheitlichem Zero-JSON-Bus (`/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` + `6` Apache-Arrow-IPC-v2-Streams `*.arrow`)** + optionalem zustandslosem `DuckDB` für analytische Batch-Joins.

### 17.1 Der 4-Kanal-Zero-JSON-Bus zwischen allen 8 Frameworks, Rust-Controller & Python-Kognition (`PKG-39`)
1. **Kanal 1 — Nativer SQLite-WAL-Steuer- & Evidenzbus (`/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3`, `rusqlite 0.32 bundled`, `BEGIN IMMEDIATE` Single-Writer):**
   - Ersetzt **alle `8–13` `Command::new(py_bin)`-SQLite-Subprocess-Spawns** in `rust_controller/src/storage_router.rs` (`:653..:3625`, inkl. `load_persisted_feedback_state()` `:3496-3625`).
   - Vereinheitlichte Tabellen (`fw_control_targets`, `fw_hydrated_objects`, `smt_grounded_jobs`, `smt_solver_witnesses`, `fw_static_triage_queue`, `ipc_validation_queue` / `fw_findings_and_gates`) mit **in SQLite 3.53.1 empirisch gegen `16/16` Bypass-Fälle verifizierten `CHECK`-Constraints (`#392`, `#400`):**
     - `secondary_family IS NOT NULL AND primary_family != secondary_family` (verhindert SQL-`NULL`-Bypass!),
     - `witness_families_mask` ($\ge 2$ disjunkte Familien), `non_vacuous_verified = 1`, `patched_control_executed = 1 AND patched_control = 'ZERO_LOSS_PASS'`,
     - Strikte Kopplung `UNPROVEN` / `TIMEOUT` / `TOOL_UNAVAILABLE` $\to$ `evidence_tier = 'NONE'` (`0` Pulls, `0.0` Penalty) vs. `FALSIFIED`.
2. **Kanal 2 — Zero-Copy Apache Arrow IPC v2 (`/dev/shm/shadow_ipc/*.arrow`, `pyarrow 26.0.1` $\leftrightarrow$ `arrow-ipc` + `memmap2`, `4 GiB` `/dev/shm`):**
   - Exakt **6 kanonische Arrow-Streams** (atomarer Write + Schema-Metadaten `corpus_sha256`/`generation_id`):
     1) `kuzu_l2_w1_w10.arrow`, 2) `kuzu_cpg_projection.arrow`, 3) `leontief_atlas_priors.arrow` (`1.000` Zeilen = `108 KB` / `5,00 ms`), 4) `movy_objects_<target>.arrow`, 5) `tree_traces_<target>.arrow` (alle 7 Movy-Oracles als Bitmaske), 6) `fuzz_meta_<target>.arrow` (beseitigt den `649 MB` JSON-Deserialisierungs-Bypass bei `cetus_clmm` in `vm_execution_bridge.rs:4790`!).
3. **Kanal 3 — Explizite Schließung aller `#344`- & `#385`-Memory-/PUMA-/Cognee-Lücken (Schärfung `PKG-31`):**
   - **Tabellen-Split-Brain in `asi_arch_memory.db` auflösen:** `cognee_fp_penalties` (`cognee_ecl_feedback.py:321`) ist kanonisch; `sync_unified_multi_graph.py::verify_multi_graph_parity` liest primär `cognee_fp_penalties` (mit Rückwärtskompatibilität für `cognee_arm_penalties`) und bleibt **100 % READ-ONLY** (`publish_multi_graph_parity_receipt` getrennt unter `acquire_edge_writer_lock`).
   - **PUMA & Cognee Restanschlüsse (`#344`):** `puma_symbolic_engine.py::sanitize_multi_llm_context` mit kompatiblem Return-Adapter zu `memory_graph.py:1779` und Sperre gegen Selbst-Hochstufung über `assertion_status="CONFIRMED"` (`:676-686`); Verdrahtung von `cognee_ecl_pipeline.py::{export_ucb_penalty_snapshot, ingest_knowledge_jsonl, get_harness_repair_directives, exclude_synthetic}` sowie RO-Arrow/Parquet-Adapter in `edge_memory/offline_timeseries_parity.py`.
4. **Kanal 4 — Binary Wire, Telemetrie & GitOps-Schutz:** Tonic HTTP/2 gRPC + BCS (`:9002/:9005`), `:9090` (`shadow_closed_loop_and_telemetry_engine.py`) / `:9101` (`shadow_prometheus_exporter.py`) und Erweiterung von `gitops_guard.py:42-51` um `.sqlite3*` und `.arrow`.

---

## 18. Erweiterung G.2 (24.11.2026): Live-Integration von Leontief + Quality Atlas, `THF` / `CUDA-X` / `JAX` / `GNN` (Strikt OHNE `Neuraxon`!) & Exakte 4-Knoten-Hardware-Matrix (`Abt. 4` `#396/#397` + `gpt-6.2-astra`)

### 18.1 Nicht-Isolierte Live-Kopplung von Sparse-Leontief + Quality Atlas (`PKG-32` Upgrade)
- **Ende der Isolation in `research/` (`gpt-6.2-astra` & `#397`):** `effort_leontief.py` schrieb bisher nur auf `stdout` ohne Rust-Leser. In `PKG-32` wird die Kette durchgehend produktiv verdrahtet:
  `research/{quality_atlas,atlas_batch_pilot,version_map_pilot}` + `nonlinear_graph_engine.py` (`A[target, source]`, marginales $\Delta D$, `truncated`-Flag) $\to$ `scripts/shadow_movy_l0_l9_engine.py` $\to$ `/dev/shm/shadow_ipc/leontief_atlas_priors.arrow` + `shadow_ipc_bus.sqlite3` $\to$ `mission_filter.rs` (`!p.move_package_digest.is_empty()`, gedeckelter `E1`-Prior $\le 0.20/(1+\text{visits})$, `0` Pulls) / `bandit_policy.rs` / `scheduler_mmode.rs`.
- **Mathematisch verifizierte Schranken (`#396`):**
  - **Normkonsistenter Guard #4:** $\|(I-\alpha_t A_t)x_t - d_t\|_1 \le 10^{-9}\max(\|d_t\|_1, 1.0)$ **und** $\|r_t\|_\infty \le 10^{-9}\max(\|d_t\|_\infty, 1.0)$ (NumPy-CSR Neumann $N=5.000, \text{nnz}=40.000, \hat{\rho}=0,65$ erreicht bei **$K=49$ Iterationen in `23,09 ms`** exakt `rel_l1 = 4,42e-10` und `rel_linf = 2,23e-10`).
  - **Fixed-Share + Discounted Hedge ($\alpha=0,08, \gamma=0,95, w_{\min}=0,05$, `label_time < t`):** Reduziert `switch_short` Brier von `0,28771` auf `0,12470` und Ticks 13–24 von `0,50153` auf `0,37013`; Beförderung Stage `1->2->3` erfordert 30-Run-Out-of-Sample-Sieg über `equal`, `direct-only` und `1-hop`.
  - *(Präzisierung Code-Status `HEAD 9767984`: `F-10` `0.9346`, `F-11` `gamma=0.95` und `F-12` `0`-Pull-Penalty in `scheduler.py` sind seit `PKG-22B` bereits aktiv und werden als feste Regression-Guards geführt.)*

### 18.2 Bewertung der Beschleuniger- & ML-Bibliotheken (**STRIKT OHNE `Neuraxon`!**)
| Technologie | Entscheidung | Verifizierte technische Begründung & Einsatzort |
|---|:---:|---|
| **`Neuraxon`** | **STRIKT VERBOTEN** | Ausdrückliche Owner-Vorgabe (`0` Einbindung, auch nicht als Fallback). |
| **`THF` (Temporal/Topological Hypergraph Features)** | **ADOPT (Stage 3)** | Exakt nichtnegative, diagonalfreie Projektion $A_{\text{hyper}} = \alpha_{\text{proj}}\, D_v^{-1}\!\big(H W D_e^{-1} H^T - \operatorname{diag}(H W D_e^{-1} H^T)\big)$ via 2-Pass-SpMV minus Diagonale $q_i = \sum_e w_e H_{ie}^2 / d_e$ (`min_entry = 0.0`, `diag = 0.0`) für Mehrpool-/Mehrprotokoll-Beziehungen. |
| **NVIDIA `CUDA-X` (`cuSPARSE` `FP64` + Tensor Cores)** | **ADOPT (Jetson Tier-1)** | Auf Jetson Orin Nano: `cuSPARSE` `FP64` SpMV (`50` Iterationen bei $N=50\text{k}$ in `10–18 ms`) + `32` Tensor Cores (`FP16`-Input mit `FP32`-Akkumulation) für gekachelte `64-d` CPG-Vektorsuche (niemals unrefined `FP16` für Leontief!). |
| **Gezieltes `LLM` (`gpt-6.2-astra` / `model-router`)** | **ADOPT (Event-Gated)** | Stagnations- & Top-$K$ ($K \le 5$) Invarianten-/Spec-Synthese; setzt niemals selbst Evidenzstatus. |
| **`JAX` (`jax.experimental.sparse`) & leichtes `2-Layer-HGNN`** | **SANDBOX (`E1`-Only)** | `JAX` auf `x86_64` Azure für feste Batch-Shapes (JIT-Recompile bei dynamischen Shapes beachten); `HGNN` nur bei nachgewiesenem Out-of-Sample-Gewinn auf späteren Revisionen. |
| **RAPIDS `cuGraph`** | **REJECT (auf LAN)** | Kein Support für Jetson/L4T ARM64; Pascal `sm_61` (`GTX 1060`) ab `v24.02` offiziell gestrichen. |

### 18.3 Verbindliche Last- & Speicherverteilung über alle 4 realen Hardware-Knoten
| Knoten & reale Hardware | Zugewiesene Produktiv-Rolle | Verifiziertes RAM-/VRAM-/CPU-Budget (Kein OOM, kein SSH-Tod!) |
|---|---|---|
| **1. Azure VM `shadow-control` (`40.90.237.97`)**<br>`Standard_E8ds_v4`: `8 vCPU`, `64 GiB RAM`, `265 GB NVMe` + `500 GB PremiumV2` | **Primärer autonomer Hauptknoten:** Rust-Controller, `Movy` (6 Worker), `Sui-Prover`, `Z3/cvc5`, `PARALLAX :9002/:9005`, Kùzu L1/L2/CPG, Sophia SQLite & **live integriertes CPU-Sparse-Leontief + Quality Atlas**. | **`shadow.slice`: `CPUQuota=700%`, `MemoryMax=54.5G`** (`1` volle vCPU + `9,5 GiB` RAM dauerhaft frei für SSH/Kernel!), darunter `shadow-movy-workers.slice` (`12 GiB` = `6 × 2 GiB` Worker + `4 GiB` Orchestrator), `/dev/shm` `4 GiB`, RocksDB-Cache auf `265 GB` NVMe `/mnt/shadow-stage`. |
| **2. Lokaler Jetson Orin Nano (`192.168.178.36`)**<br>`6-Core ARM`, `8 GB LPDDR5 Unified`, `1024 CUDA / 32 Tensor Cores`, `512 GB NVMe` | **GPU-Batch- & Edge-Vorfilter-Knoten:** Gekachelte `64-d` CPG-Ähnlichkeitssuche auf `32` Tensor Cores + `cuSPARSE` `FP64` SpMV-Batches + leichte Schema-/Manifest-Checks auf `512 GB` NVMe (keine zweite Graphserverinstanz!). | **`4.024 MB` Steady-State / `4.168 MB` Headroom** (`MemoryMax=6G`; strikt sequentielle GPU-Tiles, da CPU & GPU denselben physischen `8 GB` LPDDR5-Pool teilen!). |
| **3. Lokaler Intel-PC (`192.168.178.41`)**<br>`4-Core i5-6600`, `16 GB DDR4`, `GTX 1060 3 GB VRAM` (`sm_61`) | **Neo4j-Dual-Graph- & Static-Triage-Knoten:** `Neo4j (:7687)` als abgeleitete Leseprojektion + gepoolte statische Frameworks (`Skry`, `MoveScanner`, `Knowdit`, `Revela -b`) + opt. kleine `FP32`-CUDA-Batches. | **`11.956 MB / 16.384 MB` RAM** (`4.428 MB` frei): `Neo4j` `6 GB` (3G Heap + 3G Pagecache, Kerne `0–1`), Static-Pool `2,4 GB` (Kerne `2–3`), `GTX 1060` max. `<= 1,6 GB / 3,0 GB` VRAM (`cu121` `FP32`, AVX2-Fallback). |
| **4. GCP VM `shadow-control` (`34.159.252.178`)**<br>`12 vCPU`, `96 GiB RAM` | **Versionierte W1- & Checkpoint-Quelle + Parallel-Verifier:** Liefert abgeschlossene, prüfsummengebundene Generationen (`~8,3 GB` Aktiv-Payload) per 15-min-Delta-Sync an Azure. | Kein Cloud-übergreifendes Dual-Write in dieselbe DB-Datei; bei GCP-Ausfall arbeitet Azure mit sichtbarem Datenstempel und Cosmos-Lease-Fencing autonom weiter. |

---

## 19. Erweiterung G.3 (24.11.2026): Live-Vermessener `~8,3 GB` GCP $\to$ Azure Kopier- & `< 60 s` Failover-Plan (`Abt. 5 + 1 + 2` `#400/#401` + `PKG-39`)

1. **Nur `~8,3 GB` konsistenter Aktiv-Payload statt `153 GB` Rohplatten-Kopie (`#401` live vermessen):**
   - PARALLAX Checkpoints `339738000` (`20 MB`), `341905794` (`18 MB`) & `checkpoint_full` (`2,16 GB` exkl. `belobog_state`), die 3 getrennten Kùzu-DBs (`kuzu_db` `151 MB`, `kuzu_cpg.db` `2,2 GB + 115 MB`, `kuzu_l2_db` `47 MB`), `asi_arch_memory.db` via `sqlite3 .backup` (`146 MB`), `neo4j_data` (`790 MB`), sowie `move_targets`, `corpus`, `findings` & Verifier-Binaries.
   - Übertragung nach kurzer Writer-Pause (`0` aktive Locks via `fuser`) mit `SHA256SUMS.txt`, `PRAGMA integrity_check` und `kuzu(..., read_only=True)`-Readback auf `/srv/shadow/ref` (`500 GB PremiumV2` `/dev/sdc` auf Azure `40.90.237.97`; SSH-Key lokal unter `C:/Users/User/Downloads/shadow-control_key.pem` verifiziert!).
2. **Beseitigung aller `93 + 2` GCP-Pfad-Hardcodes & Pyth-Dummy-Fallen (`PKG-35` / `PKG-39`):**
   - Zentrale Umgebungsvariablen `SHADOW_{DATA,UPSTREAM,BIN,IPC,CHECKPOINT}_ROOT` für alle `93` Treffer in `rust_controller/src/*.rs` (`vm_execution_bridge.rs`, `parallax_fork.rs`, `monitor.rs`, `cloud_sync.rs` IMDS) + `2` Crate-Konstanten (`crates/evidence-store/src/lib.rs:5`, `movy_adapter_dof/src/lib.rs:13`) + Pyth `>= 128` Hex-VAA / `149B` BCS `PriceInfoObject` (kein `504e415501000000`-Dummy!).
3. **`PKG-39` (Ergänzt in Ausführungs-Roadmap): Zero-JSON SQLite-WAL/Arrow-Bus (`shadow_ipc_bus.sqlite3` + `6` `*.arrow`-Streams) + Jetson `cuSPARSE`/Tensor-Core & Intel-PC Static-Worker-Anbindung:**
   - Wird durch **Abt. 2 (`@rust-planer/@rust-leiter/@rust-pruefer`)**, **Abt. 3 (`@graph-planer/@graph-leiter/@graph-pruefer`)** und **Abt. 4 (`@math-planer/@math-leiter/@math-pruefer`)** umgesetzt und durch **`@verifier`** gegen den 5-Schritte-Neustart- & GCP-Disconnect-Abnahmetest (`gpt-6.2-astra §4` + `#400`) abgenommen.
