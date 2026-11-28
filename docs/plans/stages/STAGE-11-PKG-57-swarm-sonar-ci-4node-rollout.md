# STAGE 11 (`PKG-57`): Verbindliches `@sonarqube` + GitHub + GitLab CI-Gate, 4-Knoten-Rollout & `E2 -> E3` Replay-Verifikation

- **Zuständiger Oberagent:** `@ober-ci-vm-rollout-28` $\to$ `@coordinator`
- **Hauptplan-Anker:** `shadow1_full_architecture_master_plan.md` `§35`
- **Exklusiver Datei-Claim (1-Writer):**
  - `config/environments.json`
  - `docs/reports/2026-11-28-4node-swarm-and-ci-verification.md` *(neu)*
  - Koordiniertes Staging & Rollout nach Freigabe der Stufen 8–10 durch `@coordinator`

## Konkrete Aufgaben
1. **Vollständige Qualitäts- & Sicherheits-Gates vor jedem VM-Rollout:**
   - Ausführen von `gitops_guard.py check-protection` (`28` lokale Crates + `pub mod monitor;`), `check-doc-integrity` (`15` Mermaid-Diagramme, `0 %` Kürzung), `check-staged`, `sonar analyze secrets` sowie Prüfung von **GitHub Actions CI**, **GitLab 5-Stage CI** (`antifalse-group/Shadow1`) und **`sonar quality-gate status -p SHADOWBASAR_Shadow1 --pull-request 3` (`Passed`, Rating `A`)**.
2. **Synchronisierter 4-Knoten-Rollout & Live-Readback:**
   - Ausrollen des abgenommenen Commits auf **GCP `shadow-control`**, **Azure `40.90.237.97`** (`/opt/shadow/releases/<sha>` $\to$ `/opt/shadow/current`, Build-Cache auf `/srv/shadow/build_cache`), **Jetson Orin `192.168.178.36`** und Anbindung an **LAN-PC Neo4j `192.168.178.41:7687`**.
3. **Ehrliche `E1 -> E2 -> E3` Triage & Verifikation der 4 neuen `VERIFIED_E2`-Kandidaten:**
   - Read-Only-Forensik der `4` über Nacht in `ipc_validation_queue` auf GCP entstandenen `VERIFIED_E2`-Einträge + `237` geerdeten SAT-SMT-Zeugen: Prüfung der Disjunktheit der Zeugenfamilien, des Patched-Negative-Controls (`ZERO_LOSS_PASS`) und — falls reale ökonomische Extraktion reproduzierbar ist — ungepatchter `:9005` PARALLAX-Replay-Check (`0` fabrizierte Bounties, `0` Mainnet-Tx).

## Abnahme-Gate
- Alle 3 externen Plattform-Gates grün (**GitHub CI**, **GitLab CI**, **SonarQube PR `#3` Passed**).
- Lückenloser 8-Glieder-Verifikationsbericht mit Live-Metriken aller 4 Knoten (`GCP`, `Azure`, `Jetson Orin`, `PC Neo4j`).
