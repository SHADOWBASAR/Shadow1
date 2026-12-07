# Stufe 18 (`PKG-84..89`): Boot-Resilienter 4-Knoten-Vollbetrieb, Cross-Node-Jetson-Receipts, Fail-Closed `E1 -> E2`-Gate & Feedback-Schließung

- **Referenz-Architektur:** [`CAP39`](../sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md), [`CAP32–CAP38`](../sections/README.md), [`docs/reports/2026-12-07-shadow-end-to-end-repair-handover.md`](../../reports/2026-12-07-shadow-end-to-end-repair-handover.md), [`docs/reports/2026-12-07-copilot-worklog-2026-12-05-bis-07.md`](../../reports/2026-12-07-copilot-worklog-2026-12-05-bis-07.md) & [`config/environments.json`](../../../config/environments.json).
- **Basis-Stand (`2026-12-07`):** `HEAD 750beb48` (Branch `feat/movy-01-06-integration`), `core_loop_accepted = true`, **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`**.
- **Unantastbare Schutzgesetze (`F-27`/`F-28`, `E1–E3`):** `bound_local_crates_count() == 28` + `pub mod monitor;`; `0` `swarm(action="kill")`; `0` Sammel-Mentions; `0` DB-/Graph-Resets; `0` Lock-/WAL-Löschungen; `0` Mainnet-Transaktionen (strikt lokale Forks `:9002/:9005` auf Checkpoint `341905794`); fremde Dirty-Dateien (`implementation_plan.md`, `docs/00-AGENT-COMMUNICATION.md`, `.vscode/settings.json`) bleiben strikt unangetastet.

---

## 1. Ausführungs-Sequenz & Disjunkte 1-Slot-Ownership (`PKG-84..89`)

```mermaid
flowchart LR
    P84["PKG-84 (P0): GCP Spot Boot-SHM-Hydration + 24/24 Manifest-LF"]
    P85["PKG-85 (P0): Jetson 8-Op SHA-256 Receipt + Atomarer Relay"]
    P87["PKG-87 (P0): Rust bcs_reject_reason + :9005 Digest-Gate + Jetson-Reader"]
    P86["PKG-86 (P1): Movy-Control SMT/Score-Fix + Atlas-Versionen + Triplets"]
    P88["PKG-88 (P1): CAP39 + STAGE-18 + check-doc-integrity"]
    P89["PKG-89 (P2): Azure/GCP Canary + PR #3 Sonar/GitLab + Cleanup"]
    OWN["Owner (P2): SSH-Key ff@192.168.178.41 + Jetson Git-Checkout"]

    P84 --> P89
    P85 --> P87 --> P89
    P86 --> P89
    P88 --> P89
    OWN -.-> P89
```

| Paket | Priorität | Spezialist / Owner | Exklusiver Datei- & Ressourcen-Claim (100 % disjunkt) | Kern-Verifikation |
| :--- | :---: | :--- | :--- | :--- |
| **`PKG-84`** | **P0** | `@pkg84-gcp-fullpower` | Remote GCP `shadow-spot-control` (`Ersin.basar@web.de`, `project-6edb9a2f-24f9-4dec-a8c`, `europe-west3-a`); neu: `scripts/cloud_migration/gcp_boot_shm_hydrate.sh`, `tests/test_pkg84_gcp_shm_hydration.py`, `artifacts/pkg84_89_receipts/pkg84_gcp_readback.json` | `shadow-shm-hydrate.service` aktiv, `/dev/shm/shadow_ipc/*.arrow` befüllt, `24/24` Manifest-SHA-256 grün, `0` `LockedDegraded`-Storm, `pytest` grün |
| **`PKG-85`** | **P0** | Jetson/Relay-Worker | Jetson `or@192.168.178.36` Timer-Output + Laptop-Relay nach `/dev/shm/shadow_ipc/jetson/` (Azure & GCP); `jetson_delivery_receipt.json` (SHA-256, Generation, CP `341905794`) | Atomarer `.tmp -> mv`-Transfer; Producer-SHA == Remote-SHA; `0` DB-Überschreibung |
| **`PKG-87`** | **P0** | `@pkg87-rust-e1e2-gate` | `rust_controller/src/{main.rs,parallax_fork.rs,mission_filter.rs}`, neu: `rust_controller/tests/pkg87_e1e2_gate_and_jetson_receipt.rs` | `cargo check --tests --locked` + `pkg87`, `pkg75`, `pkg74_*` grün; `bcs_reject_reason=<static_tag>`, `UNPATCHED_CONTROL_STATE_SKIPPED`, `[JetsonLeontiefReceipt]` |
| **`PKG-86`** | **P1** | Python-Feedback-Worker | `scripts/movy_dual_solver_sync_orchestrator.py`, `scripts/shadow_movy_l0_l9_engine.py`, `src/sui_audit_workflow/{cartography_and_4maps.py,asi_arch_swarm.py}`, gezielte Tests | `grounded_smt_files > 0` bei gültigen Seeds, `1000`-Score-Klemme beseitigt, `first_affected <= v < first_fixed` aktiv, Skry/Knowdit/Prover-Diagnose & 373k-Reader-Receipt |
| **`PKG-88`** | **P1** | `@pkg88-cap39-todo-sync` | `docs/plans/sections/{CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md,README.md}`, `docs/plans/stages/{STAGE-18-PKG-84-89-4node-fullpower-e1e2-and-jetson-receipts.md,README.md}` | `gitops_guard.py check-doc-integrity` (`ok == true`, `15+` Mermaid-Blöcke, `0` Fehler) |
| **`PKG-89`** | **P2** | `@coordinator` + `@azure-deploy-sync` | Canary-Rollout Azure/GCP (Backup + Rollback + Binary-SHA + Gate-A–D-Readback), CI/Sonar PR `#3` / GitLab `6/6` am neuen HEAD, Temp-Cleanup nach Freigabe | `shadow_overwatch_status.py --offline-ci` + PR `#3` `[✓ Passed]` + Binary-SHA-Readback |
| **Owner** | **P2** | **Projekt-Owner** | SSH-Key für **`ff@192.168.178.41`** (LAN-PC Prover/Neo4j); Jetson `/home/or/shadow1` Git-Checkout (`0` Credentials im Repo) | `ssh -o BatchMode=yes ff@192.168.178.41 "hostname"` Exit `0` |

---

## 2. Detaillierte Arbeitspakete & 8-Glieder-Kette pro Slot

### Slot 18A — `PKG-84` (GCP Spot Boot-Resilienz & `24/24` Knowledge-Parität)
1. `shadow-spot-control` starten (explizite Flags `--account`, `--project`, `--billing-project`, `--zone`, `--quiet`; bei `ZONE_RESOURCE_POOL_EXHAUSTED` sofort sauber abbrechen und melden).
2. `scripts/cloud_migration/gcp_boot_shm_hydrate.sh` + `/etc/systemd/system/shadow-shm-hydrate.service` (`Type=oneshot`, `RemainAfterExit=yes`, `Before=shadow-rust-controller.service shadow-movy-orchestrator.service`) installieren: stellt `/dev/shm/shadow/hydrated_master_snapshot/{env.bin,fuzz_meta.json}` und `/dev/shm/shadow_ipc/*.{arrow,sbf,json}` atomar (`.tmp -> mv`) aus `/srv/shadow/prod/` wieder her, **ohne** jemals Kùzu-Lock- oder `.wal`-Dateien zu löschen.
3. CRLF->LF auf `/opt/shadow/current/data/knowledge_stores/**` normalisieren und `24/24` Payloads via `load_unified_vulnerability_knowledge` gegen alle `5` `STORE_MANIFEST.json`-SHA-256-Summen verifizieren.
4. Read-only Kùzu-Knoten-/Kantenzahlen, `4/4` aktive Units (`:9002/:9005` CP `341905794`, `10+` `14400s`-Worker) und `0` `LockedDegraded`-Stürme in `artifacts/pkg84_89_receipts/pkg84_gcp_readback.json` dokumentieren.

### Slot 18B — `PKG-85` & `PKG-87` (Kryptographisches Cross-Node-Receipt & Fail-Closed `E1 -> E2`-Gate)
1. **Sanitized `bcs_len=0`-Diagnose (`parallax_fork.rs` & `main.rs`):** Statisches Tag über `ParallaxForkRunner::classify_seed_bcs_rejection_reason` (oder `"no_candidate_seed_file"`) als `bcs_reject_reason=<static_tag>` loggen (`0` Roh-PTB-Bytes, `0` Adressen/Keys). Unit-Tests für reale `2-Call` AutoCombo-Seeds (`Object`-2-Tupel-Array + `Vector` + `Pyth`-Hot-Potato-Destroy).
2. **Isolierte `:9005` Patched-Control-Digest-Bindung (`main.rs`):** Führt `:9005` denselben ungepatchten Paket-Digest wie `:9002` ohne echtes Patch-Overlay, setzt der Controller zwingend `measured_patched_profit = None` und `cycle_patched_control = "UNPATCHED_CONTROL_STATE_SKIPPED"` (`E2 = 0`, fail-closed). Nur ein echter abweichender Patch-Digest mit `<= 0.0` Loss auf `:9005` bei `>= 2` disjunkten nichtvakuosen Zeugen und `posterior >= 0.9346` auf `:9002` erzeugt ein `E2`-Receipt (gebunden an beide Digests, CP `341905794` und Artifact-SHA).
3. **Jetson-Digest-Receipt-Reader (`mission_filter.rs` / `main.rs`):** Liest `/dev/shm/shadow_ipc/jetson/jetson_delivery_receipt.json` + `.sbf`/`.arrow` nur nach Bestand aller `5` Guards + Checkpoint-/SHA-256-Abgleich und loggt `[JetsonLeontiefReceipt] arrow_sha256=<sha> sbf_sha256=<sha> cp=<cp> gen=<gen> missions_rescored=<n>`.

### Slot 18C — `PKG-86` (Movy-Funktionsfeedback, Atlas-Versionsintervall & 373k-Kopplung)
1. `grounded_smt_files=0` an einem konkreten Target über `solver_witnesses.json`/`sat_bcs_seed_*` -> `movy_control_*.json` mit Digest-/Checkpoint-Bindung nachverfolgen und die `1000`-Punkte-Klemme bei Funktions-Scores differenzieren.
2. `MathematicalCartographer.build_four_maps` in `scripts/shadow_movy_l0_l9_engine.py:3605` und `src/sui_audit_workflow/asi_arch_swarm.py:547` mit `package_version` und `version_records` aus `research/version_map_pilot` speisen und per Testfall („innerhalb / außerhalb `[first_affected, first_fixed)`“) absichern.
3. Durchgehende 8-Glieder-Kette für Leontief-Kante -> `MissionTripletNode` -> Movy `--include-functions` (begrenzter E1-Prior `<= 0.20/(1+visits)`) sowie 373k-Reader -> `PropertySpec` -> UCB/Movy-Receipt nachweisen; Skry/Knowdit Exit `124` und Sui-Prover Exit `1` nach Zielumfang diagnostizieren (keine pauschale Timeout-Erhöhung).

### Slot 18D — `PKG-88` & `PKG-89` (Plan-Synthese, Canary-Rollout & CI/Sonar-Abnahme)
1. `PKG-88` verankert [`CAP39`](../sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md) und diese `STAGE-18`-Datei in den modularen `README.md`-Indizes und verifiziert `scripts/release/gitops_guard.py check-doc-integrity` (`ok == true`, `15+` Mermaid-Blöcke, `0` Fehler).
2. `PKG-89` rollt die getesteten Commits per Canary (mit Binary-Backup, SHA-256-Readback und Gate-A–D-Stichprobe) auf Azure & GCP aus, liest GitHub PR `#3`, SonarQube und GitLab am exakten neuen SHA und bereinigt nach Owner-Freigabe temporäre Artefakte (`%TEMP%`, `/tmp/{movy.pkg78,sui-fork.1852}`, `trial_1852`).

---

## 3. Verbindliche Abnahmekriterien (`Stage-18 Exit Gate`)

1. **Infrastruktur & Integrität:** `gitops_guard.py check-doc-integrity` (`ok == true`, `0` Fehler), `shadow_overwatch_status.py --offline-ci` (`overall_ok == true`, `28` Crates + `monitor`), `24/24` `STORE_MANIFEST.json`-Payloads auf Azure & GCP verifiziert, `shadow-shm-hydrate.service` boot-resilient aktiv.
2. **Cross-Node-Beweis:** Mindestens ein belegtes `[JetsonLeontiefReceipt]` mit identischem `arrow_sha256`/`sbf_sha256`/Checkpoint `341905794` und nachgewiesenem `missions_rescored > 0`.
3. **Ehrliche `E2`/`E3`-Grenze:** `E2 > 0` wird **ausschließlich** akzeptiert bei `>= 2` disjunkten nativen Zeugenfamilien, echtem `bcs_len > 0`-Replay auf `:9002` und ausgeführter gepatchter Negativkontrolle auf isoliertem `:9005` (`D_patched != D_unpatched`, `ZERO_LOSS_PASS`). `E3 > 0` erfordert zusätzlich `> $100` Netto-Extraktion, `@verifier`-Prüfung und Owner-Signoff. Andernfalls bleibt es ehrlich bei `E2 = 0`, `E3 = 0`, `full_loop_accepted = false`.
