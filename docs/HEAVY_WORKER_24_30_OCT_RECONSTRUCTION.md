# Rekonstruktion Heavy-Worker-Cluster 24.–30.10.2026 (nur Buckets/Snapshots, kein VM-Start)

**Erstellt:** 2026-11-14, Europe/Berlin (MEZ). Nur-Lese-Analyse. Kein VM-Start, keine Löschung, kein Cloud-Write, kein Public-RPC.
**Konto/Projekt:** silaeren2018@protonmail.com · aktiv `shadow-511912`. Quelldaten aus `shadow-9cd16` / `…-513712` liegen gespiegelt in `shadow-511912`-Import-Buckets.
**Lokale Kopien:** `Desktop\Shadow1\docs\heavy_worker_recon_20261114\` (VM-Configs, 30.10-Result-JSONs, Task-Logs, brain_artifacts, Cluster-Backup 30.10).

---

## 1. VM-Konstellation — Timeline (Beweis: `vm_configs/*.json`, Erstellungs-Timestamps)

Deine Beschreibung „erst Spot-VM → dann 2 → Heavy worker hatte alles → dann 96 GB“ bestätigt sich aus den Instanz-Metadaten:

| Phase | Instanz | Projekt / Zone | Typ | Erstellt (MEZ) | Rolle |
|---|---|---|---|---|
| 0 (Spot/Bootstrap) | Cloud-Platform/BigQuery-Seed | `shadow-511912` | — | **21.–22.10.** (Bucket-mtimes `shadow-511912-asi-arch-artifacts`) | Erste Buckets, knowledge_seeds, BQ-Graph-Setup, 00-MASTER-Plan |
| 1 (Heavy) | **shadow-heavy-worker-spot** | shadow-9cd16 / ew3-a | **e2-standard-8**, SPOT | **29.10. ~19:30** | „hatte alles“: 100-GB-SSD `shadow-heavy-data-ssd` → `/mnt/disks/shadow-data/{belobog_runs,sui_snapshots,findings}` |
| 2 (Prover) | shadow-prover-worker-spot | shadow-9cd16 / ew3-a | e2-standard-4, SPOT | **30.10. ~11:10** | sui-prover / SMT-Last ausgelagert |
| 3 (Belobog) | instance-20261031-113732 | project-c3b3d2b0 / us-central1-c | c3-highmem-8 | **31.10. ~12:48** | Belobog/PARALLAX-Worker (ausserhalb 24–30, Billing aus) |
| 4 (96 GB) | shadow-control | shadow-511912 / ew3-a | 12 vCPU / 96 GB | später (aktuell TERMINATED) | heutige Control-VM, dreht leer |

**Wie der Heavy-Worker gestartet wurde (Beweis: `heavy_worker_config.json`, `metadata.startup-script`):**
Das Startup-Script mountet nur die SSD und legt `belobog_runs/ sui_snapshots/ findings/` an — es startet **keine** Frameworks. Die Frameworks liefen also aus dem SSD-Image (manuell/systemd auf der Disk), nicht aus den VM-Metadaten. `lastStart 03.11.`, `lastStop 04.11.`, Status jetzt TERMINATED. Service-Account nur `devstorage.read_only` → Worker konnte Buckets lesen, nicht schreiben (Findings blieben auf der SSD, bis sie separat kopiert wurden).

---

## 2. Welche Rust/Python-Module & Frameworks aktiv waren (Beweis + Zitat)

**Primärbeweis:** `backups/20261030/multi_framework_verification_report.json`
`timestamp: 2026-10-30T10:12:40Z`, `vm_host: User@35.242.243.240`. Der `environment.raw_output`-Block listet die real installierten Binaries **mit Versionen**:

- sui-prover **1.5.3**, revela (move-decompiler 1.0.1-alpha), **movy**, cvc5 **1.4.2**, z3 **4.11.2**, **belobog**, boogie **3.5.8** — alle unter `/usr/local/bin/`.
- Maschine: 31 GiB RAM, load 0.28, uptime 1h01 (→ passt zum e2-standard-8 Heavy-Worker, nicht zur 96-GB-VM).
- Ausgeführte Pipeline-Stufen im selben Report: `step2_sui_prover`, `step3_revela`, `step4_movy`, `step5_skry` (Static/Taint), `step6_dual_smt_z3_cvc5`, `step7_anti_fp_gate`.

**Sekundärbeweis:** `backups/20261030/synthesized_cross_protocol_defect_missions.json` (`2026-10-30T12:15Z`):
`active_frameworks_count: 10`, `neo4j_endpoint: bolt://192.168.178.41:7687`, `edge_supervisor: 192.168.178.36 (Jetson Orin Nano)`. → Der 30.10-Lauf war **hybrid**: Cloud-Heavy-Worker + Heim-LAN (PC-Neo4j + Jetson) als Evidenz-/Graph-Ebene.

**Komponenten-Inventar (Beweis: `v2_knowledge/openclaw_foundry_skeptical_audit_synthesis.md`, §1):**
„Belobog, PARALLAX, Movy, sui-prover, cvlm, Z3, cvc5, CryptoMiniSat, Revela, SuiGPT, MoveScanner“ — ausdrücklicher Hinweis, das Inventar **nicht künstlich auf „7“ zu reduzieren**.

---

## 3. Gespeicherte Ergebnisse 24–30.10 & Beweistyp (für die „echt vs. falsch“-Frage)

Der Kern deiner Frage („eine KI sagt echter Fund, die andere nein“) ist in den Artefakten **direkt dokumentiert** — es sind zwei aufeinanderfolgende Bewertungsschichten:

### Schicht 1 — Heavy-Worker Anti-FP-Gate (30.10, sagt „REAL / releasable“)
`multi_framework_verification_report.json → step7_anti_fp_gate_evaluation`:
- Kandidat `SHADOW-VERIF-CETUS-SHLW-001`, Funktion `checked_shlw`, Typ „Q64.64 Bitmask Shift Overflow“.
- **`total_bounty_score: 0.9665`**, **`is_released_for_bounty: true`**, alle 7 Release-Regeln „passed“.
- Beweiskette: sui-prover DISPROVED buggy-spec + **Z3/cvc5 SAT-Witness `n = 2^192`** + Revela-Bytecode-Konstante + Movy-CFG.
- **ABER:** `target_package = navi_prime_mock_specs` / `navi_prime_mock` → **Mock-Paket, nicht Mainnet-Bytecode.** Beweistyp = **SMT-/Prover-Stempel auf Mock/patched Code**, KEIN eingefangener Mainnet-MoveAbort.

### Schicht 2 — Adversarial Skeptic (31.10, sagt „NEIN, kein aktiver Bounty“)
`brain_artifacts/34_ADVERSARIAL_FALSIFICATION_AND_ANTI_FP_VERDICT_MATRIX.md`:
- Stuft **genau diesen `checked_shlw`-Fund als Klasse B „HISTORICAL CALIBRATION ANCHOR“** herab — scheitert an Regel R5/R7, weil Cetus `checked_shlw` **seit 22.05.2025 gepatcht** ist. → „CALIBRATION BENCHMARK (GROUND-TRUTH VERIFIED, NOT AN ACTIVE ZERO-DAY)“.
- Das ist wörtlich der Widerspruch, den du meinst: Schicht 1 „0.9665 / released=true“, Schicht 2 „historisch, kein Bounty“.

### Was Schicht 2 als „echt“ behauptet — und mit welchem Beweistyp
Doc 34 listet **10 Klasse-A „aktive Zero-Days“** (u. a. Scallop APM Stale-Window Lockout $148.5M, DeepBook Predict Settlement Deadlock $84.5M, Scallop Bad-Debt-Socialization $76M, Scallop Flash-Self-Liquidation $44M, NAVI Prime Supra Underflow Crash $850k, + Ghost Debt, LST Clamping, Pyth Confidence, Dust Repay).
- **Beweistyp dieser 10:** R1 „MoveVM Abort“ und R7 „live auf Mainnet Checkpoint 339738000“ sind **Prosa-Behauptungen** in der MD, plus SMT-Witnesses auf **rekonstruiertem/mock** Code (z. B. `packages/navi_prime_defensive_audit`). Ein **eingefangener, reproduzierter Mainnet-Trace/MoveAbort** liegt in den 30.10-Artefakten **nur** für den Mock-`checked_shlw` vor — und der ist der patched Benchmark.
- **Checkpoint 339738000 = PARALLAX-Hardcode** (taucht als „Live auf Mainnet Checkpoint“ auf), kein Nachweis für sich.

### Von Schicht 2 verworfen (Beweis dass das System FPs erzeugte)
- **78 synthetische Cyber-Lake-Hypothesen** aus BigQuery `autonomous_bqai_discovery_findings` (z. B. „UNC4841 Deserialization RCE in Move VM“) → REJECTED.
- **28 hohle `None:`-Einträge** (`JOB-TRUE-025…032`) aus unvollständigen BQ-Streaming-Batches → REJECTED.
- **Move-Linter-FPs** (`balance::join`-Rückgabewert) → REJECTED.
→ Von 286 Katalog-Einträgen überlebten nach Falsifikation nur ~10 (Klasse A) + 2 Benchmark-Familien (Klasse B).

**Einordnung Beweistyp (für Immunefi entscheidend):**
| Beweistyp | Vorhanden? | Wo |
|---|---|---|
| Eingefangener Mainnet-MoveAbort/Trace | **Nein** (nur Mock) | — |
| MoveAbort auf Mock/patched Paket | Ja | `multi_framework_…json` (checked_shlw, Cetus) |
| SMT-Witness (Z3/cvc5 SAT) | Ja | `step6_dual_smt_z3_cvc5` (3 Fälle), Doc 34 R3 |
| Score/Stempel (0.9665, 7-Faktor) | Ja | `step7_anti_fp_gate` |
| BigQuery-Label/Catalog-Behauptung | Ja (grossteils FP) | Doc 33/34, Cyber-Lake |
| PARALLAX-Hardcode (Checkpoint) | Ja | Doc 34 R7 |

---

## 4. Keine Runtime-Logs 24–30.10 in Cloud Logging — nur auf Disks

- `gcloud logging read` für `shadow-9cd16`, Fenster 24.–30.10., `gce_instance`: **leer**. Älteste Logs dort beginnen erst **31.10. 11:33** (`google_metadata_script_runner`, `cloudaudit/activity`). Für `shadow-…-513712` ebenfalls `[]`.
- → Die zeitgleichen systemd/journald-Runtime-Logs des Heavy-Workers (24–30.10) existieren **nicht** in Cloud Logging (Retention/Billing). Sie liegen ausschliesslich im **SSD-Image**.

---

## 5. Was nur noch auf gestoppten Disks / unlesbaren Projekten liegt

1. **`/mnt/disks/shadow-data/{belobog_runs,sui_snapshots,findings}` vom 24–30.10** — auf der 100-GB-SSD `shadow-heavy-data-ssd`. Heute als Read-only-Disks an der TERMINATED `shadow-control` (`shadow-heavy-data-recovered` + Backup-Boot-Disks). Das sind die **einzigen** Originale der Heavy-Worker-Findings/Runs dieses Fensters.
2. **Belobog-Worker-Disk `shadow-data`** in `project-c3b3d2b0` — Billing aus, nicht lesbar.
3. **8 Tabellen `shadow_asi_arch_stage`** in `project-c51b…` (cpg_*, shadow_docs_chunks) — keine Leserechte für silaeren.
4. **Serielle/Startup-Runtime-Logs** des Heavy-Workers 24–30.10 — nur im SSD-Image, nicht in Cloud Logging.

---

## 6. Fazit

- **„Heavy worker hatte alles“** = `shadow-heavy-worker-spot` (29.10, e2-standard-8, 100-GB-SSD). Frameworks real installiert und am **30.10. 10:12 UTC** nachweislich gelaufen (sui-prover/revela/movy/cvc5/z3/belobog/boogie + skry), hybrid mit Heim-Neo4j/Jetson.
- **Der „echt vs. falsch“-Konflikt ist real und dokumentiert:** das Gate der 30.10 markierte `checked_shlw` als releasable (0.9665), der Skeptiker der 31.10 stufte ihn als historischen, gepatchten Kalibrier-Benchmark ab. Für die 10 behaupteten aktiven Zero-Days fehlt in den gesicherten Artefakten der **eingefangene Mainnet-Trace** — vorhanden sind SMT-Witnesses + Prosa-Claims + PARALLAX-Checkpoint-Hardcode.
- **Nächster belastbarer Schritt** (ohne VM-Start): die drei 30–35-GB-Backup-Boot-Disks + die 100-GB-Recovered-SSD read-only mounten und `belobog_runs/findings/*.json` + journald der Woche 24–30.10 extrahieren. Nur dort können echte MoveAbort-Traces (statt Mock/Score) liegen, die die 10 Klasse-A-Funde bestätigen oder widerlegen.
