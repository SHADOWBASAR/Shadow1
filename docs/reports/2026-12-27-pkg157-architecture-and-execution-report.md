# PKG-157 – Gesamtbericht zu Architektur, Implementierung und Live-Nachweisen

**Datum:** 2026-12-27
**Branch:** `feat/openclaw-sync`
**Code-Stand:** `197aa34069808981db5c1141e48a45a089235d09`
**Arbeits-Worktree:** `C:/Users/User/Desktop/Shadow1-openclaw-wt`
**Status:** **N3 als Differentialkontrolle abgeschlossen; E2=0, E3=0, full_loop_accepted=false**

## 1. Direkte Antworten auf die aktuellen Fragen

### Warum war die Rede von Fork `:9010`?

`:9010` ist **kein produktiver SHADOW-Fork** und ersetzt weder `:9002` noch `:9006`. Es war ein **temporärer, ungepatchter Vergleichsfork** für genau einen read-only PTB-Versuch.

Der Grund war die Checkpoint-Logik:

- Produktiver ungepatcher Fork `:9002`: Checkpoint **341905794**.
- Produktiver Patch-Fork `:9006`: nach dem lokalen Transfer und Upgrade Checkpoint **341905796**.
- Der temporäre Fork `:9010` sollte als ungepatchte Basis ebenfalls Checkpoint **341905796** liefern, damit der Kandidaten-Verifier keine Checkpoint-Ausnahme benötigt.

Die ersten Starts von `:9010` schlugen wegen eines bereits vorhandenen `seed_manifest.json` fehl und erzeugten `checkpoint_9002=null`. Mit einem frischen Klon des produktiven `:9002`-Stores wurde `:9010` anschließend bei `341905794` gestartet, mit zwei lokalen Transfers auf `341905796` gebracht und danach erfolgreich für `borrow_dynamics` verwendet. Der temporäre Fork ist jetzt `inactive`; Daten und Receipts bleiben erhalten. Die produktiven Forks `:9002` und `:9006` sind `active`.

### Habe ich die vollständige Architektur verstanden?

Ich habe ein belastbares Arbeitsbild der aktuellen Codepfade, der Framework-Karte, der Zielarchitektur, der Graph-/IPC-Verträge und der gemessenen VM-Nachweise. **Ich behaupte nicht, die gesamte mehr als 900 KB große Planungs- und Domänendokumentation vollständig gelesen oder jede Funktion live abgenommen zu haben.**

Mehrere Dokumente sind historisch überholt. Beispiele:

- Die Kapsel nennt noch alte VM-Ziele und ältere Paketstände.
- Der AST-/Wiring-Index hat `source_revision=6f2f38e0` mit `worktree_dirty=true` und ist nicht auf dem aktuellen Commit.
- Die SSOT-Dateien enthalten noch keine vollständige PKG-155/156/157-Abgleichung.

Deshalb trennt dieser Bericht strikt:

1. **Implementiert und getestet**,
2. **live auf einer VM oder einem Fork nachgewiesen**,
3. **offen oder nicht abgenommen**.

Ein grüner Test, ein aktiver Prozess oder ein Board-Eintrag allein wird nicht als E2-/E3-Beweis gewertet.

## 2. Aktueller verbindlicher Stand

| Bereich | Aktueller, direkt gelesener Stand |
|---|---|
| Lokaler Branch | `feat/openclaw-sync` |
| Lokaler HEAD | `f34ea33fb21f3748e264aa77a6933267414014b0` |
| GitHub `origin` | Derselbe HEAD, per `git ls-remote` bestätigt |
| GitLab `gitlab` | Derselbe HEAD, per `git ls-remote` bestätigt |
| VM2 `/opt/shadow/current` | `/srv/shadow/staging/pkg157_197aa340/Shadow1` |
| VM2 HEAD | `197aa34069808981db5c1141e48a45a089235d09` |
| Produktive PARALLAX-Forks | `:9002` und `:9006` jeweils `active` |
| PTB-Verifier-Timer | `active` |
| Temporäre N3-Forks | `:9007`, `:9008`, `:9009` gestoppt; `:9010` nach erfolgreichem Lauf `inactive` |
| Mainnet-Transaktionen | **0** |
| Evidenzgrenze | **E2=0, E3=0, full_loop_accepted=false** |

Die zahlreichen bereits vorhandenen, nicht zu diesem Bericht gehörenden Dirty- und Scratch-Dateien im Worktree wurden nicht gestaged oder überschrieben.

## 3. Wie die Architektur zusammenwirken soll

```mermaid
flowchart LR
    SRC["Move-Quellen / Protokolle / 373.740-Korpus"] --> AST["Tree-sitter Move AST"]
    AST --> CPG["Ladybug CPG / AST-CFG-CPG"]
    FW["Movy / Revela / Skry / MoveScanner / Knowdit"] --> NORM["NormalizedExecutionResult"]
    PROVER["sui-prover / Boogie / Z3 / cvc5 / Bitwuzla"] --> NORM
    NORM --> IPC["Arrow IPC / SQLite WAL / /dev/shm/shadow"]
    CPG --> IPC
    IPC --> L2["lbug_l2_w1_w10.arrow / L2-Wissenspredikate"]
    IPC --> DUAL["Ladybug Dual Graph / Protocol + Execution Graph"]
    DUAL --> MATH["Leontief / Atlas / UCB / Markov"]
    L2 --> MATH
    JET["Jetson Orin CUDA 13.2"] --> MATH
    MATH --> RUST["Rust Controller / Scheduler / 28 lokale Crates"]
    RUST --> PY["Python-Orchestrierung / Feedback-Daemons"]
    PY --> JOBS["Nächste Movy-/Prover-/PTB-Kombinationen"]
    JOBS --> FW
    JOBS --> PROVER
    JOBS --> QUEUE["ipc_validation_queue"]
    QUEUE --> PTB["PTB-Verifier"]
    PTB --> F9002["Ungepatchter PARALLAX-Fork :9002"]
    PTB --> F9006["Gepatchter PARALLAX-Fork :9006"]
    F9002 --> RECEIPT["Receipts / WAL / Reader-Readback"]
    F9006 --> RECEIPT
    RECEIPT --> QUEUE
    RECEIPT --> DUAL
```

### Bedeutung der einzelnen Ebenen

- **Framework-Ebene:** Movy, MoveScanner, Revela, Skry, Knowdit, sui-prover/Boogie und die SMT-Solver liefern statische, dynamische oder formale Beobachtungen.
- **Normalisierung:** Die Ergebnisse sollen in ein gemeinsames `NormalizedExecutionResult` überführt werden, damit sie nicht als isolierte Tool-Logs enden.
- **IPC und Wissen:** Arrow/SQLite verbinden die Laufzeitresultate mit CPG, L2-Predikaten und dem Dual-Graph.
- **Priorisierung:** Leontief-/Atlas-/UCB-Logik soll aus realen Kanten und Resultaten die nächsten Prüf-Kombinationen priorisieren.
- **Steuerung:** Rust Controller und Python-Daemons sollen daraus Jobs erzeugen und deren Ergebnisse wieder in die Graphen zurückschreiben.
- **Differentialnachweis:** Der PTB-Verifier vergleicht Kandidat und Patched Control auf getrennten lokalen Forks und schreibt nachvollziehbare Receipts.

**Wichtig:** Diese Zielarchitektur ist nicht überall geschlossen. Insbesondere der Rust↔Python-Steuerkanal und mehrere produktive Framework-/Graph-Effekte sind weiterhin offen.

## 4. Was seit PKG-157 tatsächlich umgesetzt wurde

| Paket/Bereich | Commits | Ergebnis |
|---|---|---|
| A1 – kanonische Jetson-Generation | `6098b2ff`, `0fb70224`, `ef29fba5` | Canonical-Export und Generationsbindung eingeführt |
| A1 – aktuelle Heavy-Route | `49901dfe` | Jetson-Sync auf aktuelle Azure-Heavy-VM korrigiert |
| A1 – divergente Basen | `ea3dc8c6` | Fail-closed Canonical-Handoff ohne Ersetzen neuerer Live-Basen |
| N1 – RAM/Lebenszyklus | `77e0f487` | Static-Ingest isoliert und Worker-Reaping eingeführt |
| N1 – Economic Flows | `8067b85a` | Kausale Economic-Flow-Kanten materialisiert |
| N1 – Writer-Lock | `6bd9f538` | Jetson-Blend mit Prior-Writer-Lock serialisiert |
| N1 – Buffer-Pool | `308b998d` | Tree-sitter-/Ladybug-Writer-Pool begrenzt |
| N1 – Reader-Kapazität | `a50ceb9f` | Ladybug-CPG-Reader für gewachsene Stores angepasst |
| N1 – Summary-Readback | `7be96748` | Economic-Relation-Zählungen in Summary zurückgelesen |
| N2 – MoveScanner | `70743a1c` | Valider Graph-only-Nullbefund von Parserfehlern getrennt |
| N3 – Warmup-Historie | `3ddd4b2a` | Fehlende Warmup-Objekte checkpoint-gebunden klassifiziert |
| N3 – Upgrade-Family | `8d25424d` | Patched Controls an echte UpgradeCap-/Paket-Familie gebunden |
| N3 – Retry/Receipts | `f34ea33f` | Retry-sichere Controls und receipt-basierte Wiederholungsbehandlung |
| N3 – Type-Origin-Familie | `197aa340` | Ältere Pakete derselben Upgrade-Familie über `type_origin_table` bewiesen |

Die Commits stehen auf `origin` und `gitlab`; die letzten beiden sind auch das aktive VM2-Release.

## 5. Nachgewiesene Live-Ergebnisse

### 5.1 A1 – Jetson und kanonischer Handoff

Nach dem Writer-Lock und dem separaten, hashgeprüften Canonical-Anchor wurde auf beiden VMs ein gültiger Blend zurückgelesen:

- VM1: `BLENDED_ARROW_IPC_V2`, `blended_rows=875`.
- VM2: `BLENDED_ARROW_IPC_V2`, `blended_rows=1033`.
- Beide: `canonical_handoff_verified=true`, `delivery_receipt_verified=true`.
- Direkter Window-Readback: `BLEND_COMPLETE_RECOMPUTE_ALLOWED`, `hold_base=false`.

Der Canonical-Anchor wurde **nicht über eine neuere Live-Basis installiert**. Alte Generationen und inkonsistente Receipts bleiben fail-closed blockiert.

### 5.2 N1 – Ladybug, RAM und Economic Flows

- Static-Hauptprozess von etwa `9,24/18,89 GiB` auf etwa `52/63 MiB` reduziert.
- Native Writer sind kurzlebige, reaped Prozesse mit 1-GiB-Pool.
- Temp-Tree-sitter→Ladybug→Readback: `OK_TREE_SITTER`, `EMBEDDED_SYNCED`, 22 CPG-Knoten, 22 AST-/CFG- und 24 AST-Child-Kanten.
- Produktive CPG-Probes:
  - VM1: **298.624 Knoten / 300.666 Kanten**, `OK`.
  - VM2: **927.777 Knoten / 931.687 Kanten**, `OK`.
- Economic-Flows auf beiden: **107 PRODUCER_TO_PROPAGATOR**, **99 PROPAGATOR_TO_MONETIZER**.
- L2 W5–W10: VM1 **58.231**, VM2 **75.498** Rows.
- Korpus auf beiden VMs: **373.740 Rows**, **30 Defektklassen**, SHA-256 `74a5af2915382a84929918729b914031da23d045c86e8fe28adac5c3730f4759`.

Die 35 bereits als `VERIFIED_DEFECT` markierten Korpuszeilen sind keine neuen, aus diesem N3-Lauf entstandenen Funde. Ältere 4096-Klassen-Modelle sind mit dem installierten 30-Klassen-Korpus nicht gleichzusetzen.

### 5.3 N2 – MoveScanner

MoveScanner 1.1.3 liefert nachweislich Graph-only:

- `detector_status=OK`
- `graph_valid=true`
- `findings_count=0`
- 235 Nodes / 624 Edges
- `sb/cm/cfg/du/fs/cg` jeweils `rc=0`

Das ist ein **valider Nullbefund**, kein Parserfehler und kein Exploit-Nachweis.

### 5.4 N6 – PTB/WAL

Die letzten echten PTB-Verifier-Ereignisse auf VM1 und VM2 waren zuvor `COMPLETED`, Exit `0`, mit vollständigen `processed_job_ids`. Ältere `INVALID_REPORT`-Receipts bleiben unverändert als Historie erhalten.

### 5.5 N3 – Standalone-Upgrade-Attest

Ein kontrolliertes lokales Upgrade mit `--skip-signing` wurde tatsächlich ausgeführt:

| Eigenschaft | Ungepatcht | Gepatcht |
|---|---|---|
| Paket | `0xde5c09ad171544aa3724dc67216668c80e754860f419136a68d78504eb2e2805` | `0x88591939dab82292491a3080ff4a558bbae681a768bf647d653bd12b0f6858cd` |
| Paketversion | 19 | 20 |
| UpgradeCap | `0x38527d154618d1fd5a644b90717fe07cf0e9f26b46b63e9568e611a3f86d5c1a` | dieselbe Capability |
| Checkpoint | 341905794 | 341905796 |

Receipt: `/srv/shadow/prod/ipc/parallax_9006_patch_attestation.json`

Nachweis:

- `status=PROVEN_DISTINCT_BYTECODE`
- `upgrade_family_verified=true`
- `package_bytecode_verified=true`
- `magic_0xa11ceb0b_ok=true`
- 9/9 untersuchte Objekte auf beiden Forks vorhanden
- unterschiedliche Live-Bytecode-Digests
- `mainnet_transaction_count=0`
- `e2_gate_eligible=false` wegen Checkpoint-Delta 2

Das ist ein **echter Standalone-Patch-Nachweis**, aber noch kein E2-/E3-Fund und kein abgeschlossener PTB-Kandidatenbeweis.

## 6. Was die neuen Verifier-Änderungen technisch bewirken

Die Commits `8d25424d` und `f34ea33f` erweitern den PTB-/Patch-Verifier um folgende Schutz- und Datenflussregeln:

1. **Upgrade-Family statt beliebiger Paketdifferenz:** Unterschiedliche Paket-IDs werden nur mit derselben UpgradeCap, steigenden Paket-/Objektversionen und unterschiedlichem Live-Bytecode akzeptiert.
2. **Kein Digest-only-Pass:** Fehlen `package_modules` oder Move-Magic, wird der Nachweis mit `PACKAGE_BYTECODE_NOT_RETURNED` beziehungsweise `INVALID_MOVE_MAGIC_0xA11CEB0B` abgelehnt.
3. **Checkpoint-/Epoch-Trennung:** Ein begrenzter lokaler Checkpoint-Fortschritt kann ein Standalone-Attest liefern, öffnet aber niemals das E2-/E3-Kandidaten-Gate.
4. **Control-Paketbindung:** Die Kontroll-PTB ruft das tatsächlich attestierte Upgrade-Paket auf, nicht weiterhin das Originalpaket.
5. **Defining-ID für Objekte:** Pools und andere Objekte behalten ihre ursprüngliche Typadresse; nur die Move-Aufrufe verwenden die Upgrade-ID.
6. **Getrennte Fork-Caches:** Kandidaten- und Control-Reads verwenden getrennte Clients und laufweit deduplizierte Caches.
7. **Readback vor Serialisierung:** Fehlende oder abweichende Owned-/Shared-Object-Metadaten werden vor der Simulation als ungültiger Control abgelehnt.
8. **Foreign Producer/Repay:** Die Objektidentität folgt dem final aufgelösten On-chain-Paket, nicht einer eventuell neueren `published_at`-Quellannotation.
9. **Lazy Hydration:** Ungenutzte Registry-Objekte blockieren nicht mehr den gesamten Lauf.
10. **Retryable Queue:** Transiente Read-Fehler bleiben ohne `UNPROVEN/ERROR`-Writeback wiederholbar; strukturelle Fehler wie `0x0` oder fehlende Objekte sind nicht retrybar.
11. **Receipt-Retry:** Retrybare Jobs erscheinen in `retryable_job_ids` und nicht als bestätigte `processed_job_ids`, sodass der vorhandene WAL-Mechanismus sie erneut einplant.
12. **Type-Origin-Familie:** Ein älteres Paket derselben Upgrade-Familie wird über die live gelesene `type_origin_table` anerkannt, statt nur die aktuelle Capability-Paket-ID zu akzeptieren.

Diese Änderungen sind Schutz- und Verdrahtungsarbeiten. Sie sind **kein Nachweis**, dass alle Frameworks oder der gesamte Rust↔Python-Loop bereits produktiv funktionieren.

## 7. N3 als echte Differentialkontrolle abgeschlossen

Mit dem Commit `197aa340` und einem frischen Klon des produktiven `:9002`-Stores wurde `:9010` bei `341905794` gestartet und mit zwei lokalen Transfers auf `341905796` gebracht. Der read-only Kandidat `T1-139-scallop_protocol-market::borrow_dynamics` lief anschließend mit `:9010` als ungepatchter Basis und `:9006` als Patch-Fork.

```text
PTB_RC=0
total_simulated=1
skipped_preflight_count=0
retryable_preflight_count=0
distinct_patched_state_count=1
e2_eligible_count=0
e3_eligible_count=0
```

Der Guard ist gültig: `checkpoint_match=true`, `epoch_match=true`, beide Checkpoint-Höhen `341905796`. Die Attestierung beweist `upgrade_family_verified=true`, `upgrade_family_origin_verified=true`, `package_bytecode_verified=true` und `LIVE_GRPC_UPGRADE_FAMILY_DIVERGENT`.

Die Kontrolle ist `control_verified=true` und `patched_zero_loss=true`, aber die Klassifikation lautet `FAIL_CLOSED_IDENTICAL_FAILURE`: Kandidat und Kontrolle scheitern beide mit `InvalidTransferObject` in Command 1. **N3 ist damit als Differentialkontrolle abgeschlossen, nicht als Exploit, E2/E3 oder Bug-Bounty-Fund.**

## 8. Was noch nicht fertig ist

| Bereich | Ehrlicher Reststand |
|---|---|
| N3 | **Abgeschlossen als Differentialkontrolle mit `distinct_patched_state_count=1`; kein E2/E3-Fund** |
| N4 | `sui_fuzz_one`-Quarantäne mit fünf Crash-Loops und `[movy] <defunct>` offen |
| N5 | `shadow_sui_prover_verified_specs=0`; Boogie 3.5.6 statt Vertrag 3.5.8; Move-v7-Hydration unvollständig |
| N7 | `ipc_movy_control=0`, `ipc_framework_observations=0`; Rust↔Python-Steuerkanal und Super-Arm-Matrix nicht produktiv geschlossen |
| Graphen | Ladybug-Nachweise vorhanden; Neo4j/Helix/Sophia/Cognee/Graphnosis/PUMA/BigQuery nicht durchgehend als Writer→Reader→Effect-Kette abgenommen |
| Rust | 28 lokale Crates und `pub mod monitor;` geschützt; keine vollständige Rust-Bridge für alle Solver-/Control-Arme nachgewiesen |
| Python | Mehrere Daemons und Verifier verbessert; kein vollständig autonomer, fehlerfreier Gesamtloop |
| Hydration | Nur sechs valide Targets pro VM belegt, keine 21/21-Abdeckung |
| LAN-PC | Mirror-Cron enthält weiterhin historische IPs `20.91.202.61` und `48.217.232.252` |
| SSOT | PKG-155/156/157 fehlen noch in mehreren kanonischen Statusdateien |
| CI | GitHub CI `51973403394` Gesamt-`failure`; vier Jobs grün, Sonar-Check-Run fehlt; GitLab-Quota-Problem |
| Evidenz | Keine zweite disjunkte Zeugenfamilie und kein unabhängiges finales Live-E2-/E3-PASS |

## 9. Test- und Review-Nachweise

| Nachweis | Ergebnis |
|---|---|
| A1 fokussierte Tests | 71 passed / 5 skipped; PKG85-kompatible 12 passed / 2 deselected |
| N2 MoveScanner | 67 passed / 1 skipped |
| N3 erster Commit `8d25424d` | 113 passed in erweiterter Matrix; unabhängige Review PASS; CodeRabbit findings=0 |
| N3 Folge-Matrix vor den letzten zwei Retry-Fixes | 119 passed |
| N3 finale fokussierte Suite | **79 passed** |
| Type-Origin-Familie `197aa340` | **81 passed** |
| VM2 Folge-Release `f34ea33f` | **30 passed** |
| Trace-Index | Exit 0 |
| `gitops_guard.py check-protection` | `ok=true`, 28 lokale Crates |
| Secret-Scan auf den N3-Dateien | 0 Secrets |
| Unabhängige Folge-Reviews | PASS auf Code-/Regressionsebene, keine Live-E2-/E3-Abnahme |

Die Testzahlen sind unterschiedliche Suites und **nicht additiv**. Ein bestandener Test ist keine Mainnet- oder Bug-Bounty-Evidenz.

## 10. Schutzregeln und Grenzen der Arbeit

- Keine Mainnet-Transaktionen; lokale Fork-Transaktionen nur mit `--skip-signing`.
- Keine DB-, Graph-, Korpus- oder Evidenz-Resets.
- `bound_local_crates_count() == 28` und `pub mod monitor;` bleiben erhalten.
- Keine Gateway-, ACL- oder Credential-Änderungen.
- Keine fremden Dirty-Dateien, Scratch-Dateien oder ungeprüften Korpusdaten committet.
- Keine Hochstufung aus Prozessnamen, Boardlabels, CI-Grün, Dateigrößen oder Mocks.
- Deployments erfolgten mit separatem Release, Backup und atomarem Symlink-Rollbackpfad.

## 11. Nächster fachlich korrekter Schritt

N3 ist als Differentialkontrolle abgeschlossen. Der nächste technische Schritt ist **N4**: die `sui_fuzz_one`-Quarantäne mit fünf Crash-Loops und `[movy] <defunct>` beheben, ohne die produktiven Worker zu gefährden. Danach folgen N5 Prover/Boogie, N7 Rust↔Python-Steuerkanal und N9 CI/SSOT.

## 12. Maßgebliche Quellen und Belegpfade

- Aktiver Code: `scripts/ops/verify_e2_ptb_on_parallax_9005.py`
- Standalone-Attest: `scripts/ops/seed_and_attest_parallax_control_9006.py`
- Regressionen: `tests/test_pkg157_upgrade_family_attestation.py`
- Live-Attest: `/srv/shadow/prod/ipc/parallax_9006_patch_attestation.json`
- Letzter PTB-Report: `/tmp/n3_same_checkpoint_ptb_followup.json` auf VM2
- Älterer N1–N9-Handoff: `docs/reports/2026-12-26-pkg157-live-gaps-and-architecture-handoff.md`
- Framework-Karte: `docs/reports/2026-12-24-pkg148-framework-function-map.md`
- Gap-Matrix: `docs/reports/2026-12-24-pkg148-architecture-gap-matrix.md`
- Zielarchitektur: `docs/architecture/2026-12-21-shadow-target-architecture.md`
- Kapsel: `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`
- AST-/Wiring-Index: `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`
- Workboard-Karte: `cd395ccd-8239-4caf-b21e-3e887914275e`

**Fazit:** Die Architektur ist in wichtigen Teilen real und messbar aktiv – insbesondere Jetson-Handoff, Ladybug/RAM, Economic Flows, MoveScanner und die Same-Checkpoint-Upgrade-Differentialkontrolle. Der vollständige autonome Framework→Graph→Rust/Python→PTB-Loop ist jedoch noch nicht fertig. Die korrekte Aussage lautet deshalb nicht „alles funktioniert“, sondern: **mehrere kritische Teilpfade sind jetzt real verdrahtet und belegt; N3 ist abgeschlossen, die übrigen Gesamtannahmen bleiben offen.**
