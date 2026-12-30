# PKG-157 N4/N5/N7/T8/N9 und Framework-Matrix — 2026-12-27

## 1. Geltungsbereich und ehrlicher Status

Dieser Nachtrag belegt reale Source-, VM- und Telemetrie-Schritte auf Basis
`0d86cbf9f090fc05d98360142132f1df68bd9c5d` (`feat/openclaw-sync`).
Er ist **kein** Full-Loop-, E2-, E3- oder Bug-Bounty-Abschluss:

- `E2=0`, `E3=0`, `full_loop_accepted=false`.
- Keine Mainnet-Transaktionen, keine DB-/Graph-Resets, keine Guard-Abschwächung.
- VM1 blieb beim N4-Cutover unverändert; der N4-Cutover wurde zunächst nur auf
  VM2 mit `MOVY_FUZZ_PROCS=0` durchgeführt.
- SSOT-/LAN-PC-Restarbeiten und die unabhängige E2-/E3-/Anti-FP-Abnahme bleiben
  offen.

## 2. Commit-Kette

| Bereich | Commit | Nachweis |
|---|---|---|
| N7 Control-Channel | `7d2d77b1d9b48b65b4928436d512ad72d6b907bd` | VM2-Release aktiviert, 46/46 Control-Rows |
| T8 Queue-Seeds | `56465e7bf7c8d2325dfa801c3481bcdb986eb889` | origin+gitlab, unabhängige 125er-Regression |
| N9 CI/Sonar | `492e20cf0e849fda41e3be7095534cebf05301fe` | statische Runner-Labels, 17 Vertragstests |
| Framework-Matrix | `0d86cbf9f090fc05d98360142132f1df68bd9c5d` | read-only Matrix, 7 Tests, CI-Aufnahme |

## 3. Reale Datenflusskette

```mermaid
flowchart LR
  MOVY["Movy / Queue-Seeds"] --> SNAP["validierter Snapshot\nSchema + Empty-Skip + Anti-FP"]
  SNAP --> CAT["Append-only PoC-Katalog"]
  CAT --> RETRY["idempotente Validation-Retries\nINSERT OR IGNORE/job_id"]
  RETRY --> IPC["Arrow/SQLite IPC"]
  IPC --> LB["Ladybug / CPG / Dual-Graph"]
  LB --> UCB["Leontief + UCB1"]
  UCB --> NEXT["nächste Framework-Kombination"]
  PROVER["sui-prover + Boogie 3.5.8"] --> EVENT["E1 execution_events.jsonl"]
  EVENT --> PROM["Prometheus\nverified_specs=1"]
  CTRL["Rust/Python Control-Channel"] --> ROWS["46 Control-Dokumente\n46 Rows"]
```

Die Matrix liegt unter `scripts/ops/framework_dependency_matrix.py`. Sie
deklariert 18 Komponenten und 12 Datenflusskanten, prüft Quellpfade und
Binary-/Modul-Pfade ohne Framework-Ausführung und hält `built`, `executed`,
`readback` und `independent_accepted` getrennt von `declared`.

## 4. N4 — Supervisor-Cutover auf VM2

- Release: `/srv/shadow/staging/pkg157_7d2d77b1/Shadow1`.
- Backup: `/srv/shadow/staging/backups/pkg157_n4_vm2_20261227T014143Z`.
- Neuer Supervisor: aktiv, `NRestarts=0`, `ExecMainStatus=0`.
- Schutzumgebung unverändert: `SHADOW_WORKER_RLIMIT_AS_GB=0`,
  `MOVY_FUZZ_PROCS=0`.
- `WORKER_EXIT`-Logs und aufeinanderfolgende PID-Readbacks bestätigen Reaping;
  ältere `Z`-PIDs verschwinden im nächsten Reaper-Zyklus. Ein einzelner
  Snapshot mit transienten Zombies wird nicht als dauerhaftes Leck interpretiert.
- VM1 mit sechs aktiven Langläufern wurde nicht neu gestartet.

## 5. N5 — echter Prover-/Boogie-Nachweis

Kommando und Ergebnis auf VM2:

- Spec: `ascii_spec::length_spec` (nicht der fehlerhafte Gesamtbatch).
- Boogie: isoliert `/srv/shadow/staging/tools/boogie-3.5.8/boogie`,
  Version `3.5.8.0`; die vorhandene `/usr/local/bin/boogie` `3.5.6` wurde nicht
  überschrieben.
- `status=OK`, `service_green=true`, `verified_specs=3`,
  `verified_targets=3`, `tool_errors=0`, `timeouts=0`,
  `counterexample_detected=false`, Prover-Exit `0`.
- Sechs-Target-Hydration: `OK`, `target_count=6`, `invalid_bytecode=0`;
  alle sechs sind `NOT_REQUIRED`, weil keine v7-Module vorliegen. Es werden
  keine v7-Hydrationserfolge erfunden.
- Das validierte E1-Event wurde zunächst in `/tmp` erzeugt und danach mit
  Dedup/Backup in den tatsächlich laufenden Exporterpfad
  `/opt/shadow/current/artifacts/telemetry/execution_events.jsonl` publiziert.
- Produktiver Readback: `shadow_sui_prover_status 1`,
  `shadow_sui_prover_verified_specs 1`.
- Backups: `pkg157_n5_event_20261227T013739Z` und
  `pkg157_n5_exporter_event_20261227T013948Z`.

Der frühere Gesamtbatch bleibt als `DEGRADED` mit Timeout/Gegenbeispielen
historisch erhalten; er wird nicht als Erfolg uminterpretiert.

## 6. N7 — Control-Channel

- Commit `7d2d77b1` normalisiert `HERMES_VERIFIED_VAA` und Feed-ID-Objekte.
- VM2-Release wurde aus einem verifizierten Git-Bundle als eigener Worktree
  erzeugt, getestet und atomar per Symlink aktiviert.
- Readback: `control_documents_read=46`, `control_rows_written=46`,
  `observations_read=0`, `database_resets=0`, `source_documents_mutated=0`,
  `status=PUBLISHED`.
- Release-Tests: `12 passed`; Rollback-Metadaten unter
  `/srv/shadow/staging/backups/pkg157_n7_20261227T013114Z`.

## 7. T8 — Queue-Seed-Härtung

Commit `56465e7b` enthält ausschließlich:

- `scripts/movy_dual_solver_sync_orchestrator.py`
- `tests/test_pkg155_poc_discovery.py`

Implementiert sind Schema-/Typguards, Empty-Findings-Skip, Anti-FP-Schutz,
validierte Snapshots, kein erneutes `getmtime`, Set-basierte Pfad-Dedup,
eval-Ziel-Fallback, katalogbasierte Retry-Kandidaten und idempotente
Validierungszustellung. Leontief erhält weiterhin nur neue Funde.

Nachweise:

- Unabhängige finale Abnahme: `12 focused PASS`, `125 Regressionen PASS`.
- VM2-Linux Ladybug+T8: `23 passed`.
- VM2-Gesamtsuite: `132 passed, 1 skipped`; vier getrennte
  Umgebungs-/Legacy-Konfigurationsfehler wurden nicht versteckt.
- Windows-Lauf: `121 passed` plus vier bekannte Ladybug-DLL-Umgebungsfehler.
- `gitops_guard check-staged=0`, `check-protection=0` (28 Crates),
  Secret-Scan `0`, Diff-Check `0`.
- Kein T8-VM-Deployment und keine E2-/E3-Hochstufung.

## 8. N9 und Matrix-CI

- `492e20cf` ersetzt den ungültigen `fromJSON(vars.SONAR_RUNNER_LABELS ...)`-
  Ausdruck durch statische Labels `[self-hosted, linux, azure-shadow]`.
- `tests/test_sonar_ci_contract.py` wurde auf diesen korrigierten Vertrag
  angepasst, nicht abgeschwächt: `17 passed` mit den CI-Abhängigkeitstests.
- Der Sonar-Job wird nun tatsächlich als `SonarQube quality gate` erzeugt.
  Beide passenden Self-hosted-Runner waren weiterhin offline; Host-/Token-
  Konfiguration wird nicht erfunden oder verändert.
- CI `52042284773` wurde ausschließlich durch den nachfolgenden Matrix-Push
  per Concurrency abgebrochen, nicht durch einen roten Test.
- Matrix-CI `52042920324` wurde separat gestartet; sein Abschluss wird im
  nächsten Statusreadback festgehalten.
- GitLab-Quota und PKG-66 bleiben eigenständige, unveränderte Blocker.

## 9. LAN-PC-Abschluss und offene Punkte

- Mirror-Cron mit Backup auf 172.191.172.47 und 20.121.136.17 umgestellt; bash -n und 4 passed bestanden. Kein Mirror-Lauf wurde ausgel?st.
- Backup: /home/ff/shadow1_mirror/backups/lanpc_graph_mirror_sync.sh.pre_pkg157_20261227T021815Z.

## 10. Offene Punkte

1. SSOT-Restabgleich und abschließender CI-/Sonar-Readback.
2. VM1-N4-Cutover nur mit separatem Schutz-/Worker-Plan.
4. Zweite disjunkte Zeugenfamilie, gekoppelte Patched Controls und unabhängige
   E2-/E3-/Anti-False-Positive-Abnahme.
4. Keine Bug-Bounty- oder Reward-Aussage aus den obigen technischen Nachweisen.
