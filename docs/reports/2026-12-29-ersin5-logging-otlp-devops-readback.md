# Readback — Track 2: Full Logging, Direct-OTLP, Prometheus :9101, Managed Identity & DevOps CI (ersin5)

**Datum:** 2026-12-29 · **Agent:** `shadow-azure-devops` · **Quelle:** Track-2-Spec (`…/scratch/ersin5_vm_clis_mcps_logging_spec.md`, Abschnitt Track 2)
**Ziel:** Subscription `f0378b3f-2882-43e9-97ee-c07cd45d0ae6` (`basar.ersin5@web.de`, Tenant `fa8d125a-ecdd-4f88-abd4-377aa1a76090`), RG `rg-shadow-prod`, VM1 `20.7.147.218`, VM2 `20.84.49.17`. Disjunkt zu Track 1 & Cargo-Builds (`/srv/shadow/staging` nur lesend verwendet). 0 Secrets, 0 Credentials, keine Mainnet-TX, F-27/F-28 unverletzt.

## 1. System-Assigned Managed Identity (beide VMs)
- Live-Principal-IDs (ARM-Readback `az vm identity show`, Tenant `fa8d125a…`):
  - **VM1 `shadow-vm1`:** `ea33b952-1cd2-43ae-a7cd-fc4178c7a33c`
  - **VM2 `shadow-vm2`:** `1ab1eb97-b6d7-453a-b0b7-4f22aff74510`
- `az login --identity` nativ **OK auf beiden VMs** (Readback: Sub `f0378b3f…`, Tenant `fa8d125a…`; 0 Plaintext-Credentials). Token für `https://monitor.azure.com/.default` via `azure.identity` 1.27.1 (DefaultAzureCredential/IMDS).
- RBAC (korrigiert, Live-IDs): Reader auf RG an beide MIs — Zuweisungen `d210d89d-1ec0-41d6-9d76-a7fa8ba196b0` (VM1), `01dd2264-21de-4965-b9ff-0aa5108a9ab1` (VM2).

### 1.1 Drift-Vorfall (transparent, behoben)
- Erste Reader-Grants (`b793beb5…`, `27e7a698…`) gingen an **falsche IDs** `22be0064-9586-42f3-989c-c46bc68d8d72` / `5cec9db8-3651-42cc-81ed-8fba264c57c5` (alt-ersin3-VM-Identitäten aus gleichnamigem RG `rg-shadow-prod` der Default-Subscription). Ursache: erster CLI-Batch lief **ohne** explizites `--subscription f0378b3f…`.
- Die falschen Zuweisungen bleiben **unberührt** (Koordinator-Anweisung, kein Delete); Löschentscheidung obliegt dem Owner.

## 2. Full Local & Systemd Logging (beide VMs, verifiziert)
- `/var/log/shadow/` (`azureuser:azureuser`, `0750`) mit `execution_events.jsonl`, `ucb1_bi_telemetry.jsonl`, `shadow_audit.log`, `framework_errors.jsonl`, `otlp_exporter.log`.
- Persistentes journald: `/etc/systemd/journald.conf.d/90-shadow-persistent.conf` (`Storage=persistent`, `SystemMaxUse=2G`, `MaxRetentionSec=14day`), `/var/log/journal` aktiv, Service `active`, `journalctl --disk-usage` = 16 MB.
- `/etc/logrotate.d/shadow`: daily, rotate 14, compress, copytruncate, missingok, su azureuser — **Lauf RC0** auf beiden VMs.
- `/etc/systemd/logind.conf.d/99-shadow-keep-ipc.conf` mit `RemoveIPC=no` verifiziert.

## 3. Cloud Data Fabric + Log Analytics + Direct-OTLP (Sub f0378b3f / rg-shadow-prod)
- **Fabric:** `bicep/shadow-cloud-fabric-hk.bicep` (aus Haupt-Repo in Worktree kopiert), `az bicep build` RC0, What-if **21 Create / 12 Ignore**; Deploy `shadow-cloud-fabric-ersin5-20261229` = **Succeeded** (2026-12-29T15:00:01Z, 0 Failed-Ops im Final-Readback).
  - Erster Deploy-Versuch schlug mit 4× `PrincipalNotFound` fehl: `ownerPrincipalId` `2609a5cc…` (ersin3-Gast-Home-OID) existiert nicht im Tenant `fa8d125a…`. Korrigiert auf Sub-Owner `c93d8c41-f58b-4c3a-955e-8584c9726d8a`.
  - Ressourcen (Live): `foundryshadowhkchd3hcrbvel3u` (+Projekt `shadow-hk-proj`, Embedding `text-embedding-3-small`), `cosmosshadowhkchd3hcrbvel3u` (Free Tier, `shadow-memory`-DB), `aisearchshadowhkchd3hcrbvel3u` (Free), `log-shadow-hk-chd3hcrbvel3u` (LAW, customerId `42c77dfc-5ea7-4c12-8cad-852859a40b94`), `appi-shadow-hk-chd3hcrbvel3u`, `dce-shadow-hk-chd3hcrbvel3u`.
  - Template-Tags stehen historisch auf `owner: basar.ersin2` (Vorlage aus ersin2-Fabric; dokumentiert, keine Ressource dadurch verändert).
- **DCR:** `bicep/otlp_acceptance_dcr.bicep` mit **neuer** Parameterdatei `bicep/otlp_acceptance_dcr_ersin5.parameters.json` (alte `…parameters.json` unverändert erhalten, zeigt weiter auf alte ersin3-Fabric `…obqlgs7bi4sf2`). What-if **1 Create / 19 Ignore**; Deploy `otlp-acceptance-dcr-ersin5-20261229` = **Succeeded**.
  - DCR `otlp-acceptance-dcr-ersin5`, immutableId `dcr-d0269fd7665f416b95fbc345a3ea60a6`, `transformKql: "source"`, Stream `Custom-ShadowAcceptance_CL` mit exakten 14 Spalten (Schema-Parität zur LAW-Tabelle `ShadowAcceptance_CL`), DCE `dce-shadow-hk-chd3hcrbvel3u`, Logs-Ingestion `https://dce-shadow-hk-chd3hcrbvel3u-kyta.eastus-1.ingest.monitor.azure.com`.
  - RBAC „Monitoring Metrics Publisher" auf DCR an beide **Live**-MIs: `d9877454-1056-476b-bca7-5988a797b447` (VM1), `8754588d-d66d-4c7c-8a54-cf619268eb36` (VM2).

## 4. Prometheus :9101 + OTLP-Timer (beide VMs, aktiv)
- `shadow-prometheus-exporter.service` (`scripts/monitoring/shadow_prometheus_exporter.py` aus Staging-Repo `/srv/shadow/staging/pkg162-ersin5-20261229/repo`, read-only): **active** auf beiden VMs; `curl :9101/metrics` liefert **597 `shadow_`-Metrikzeilen** mit echten Messwerten (z. B. `shadow_ram_used_bytes` VM1 4.272.594.944 / VM2 1.385.951.232). Movy-Metriken ohne laufende Movy-Prozesse = keine Fake-Samples (`missing != measured_zero` eingehalten).
- `shadow-otlp-acceptance.service/.timer` (60 s, Grafana-Free-Minimum respektiert): **active**, Posting via MI-Token → **HTTP 204** (Receipts `/srv/shadow/prod/ipc/otlp_acceptance_last.json`, Log `/var/log/shadow/otlp_exporter.log`).
- **KQL-Readback (echte Zeilen!):** `ShadowAcceptance_CL` im LAW `log-shadow-hk-chd3hcrbvel3u` — Stand 15:13Z: **VM1=6, VM2=7 Zeilen** (`NodeName`/`NodeRole` korrekt: `azure_primary_multirole`/`azure_heavy_verifier`, `EvidenceTier=E1`, `E3Count=0`, Ages null/offline, kein Fake-Null).

## 5. Self-Hosted Azure DevOps CI Agent (VM2, vorbereitet)
- Agent **v5.282.0** (`vsts-agent-linux-x64-5.282.0.tar.gz`, Quelle `download.agent.dev.azure.com` via GitHub-Release-Verifikation) entpackt nach **`/opt/azp-agent-basarers`** (`config.sh`, `run.sh`, `svc.sh`-Layout; `Agent.Listener --version` = 5.282.0).
- **Offen (Owner-Schritt):** finale Registrierung als `shadow-vm2-ersin5-ci` (Pool `Default`, Org `https://dev.azure.com/basarers`) braucht ein frisches **PAT** — bewusst NICHT durchgeführt, 0 PATs geführt/gedruckt.

## 6. Grafana Cloud Free (60 s) — nur vorbereitet, kein Write
- Vorgeschlagene Scrape-Targets: `20.7.147.218:9101`, `20.84.49.17:9101`. **Achtung:** Beide NSGs erlauben aktuell nur SSH (Admin-Only `195.14.217.16/32`); Port 9101 müsste für Grafana-Cloud-Scraper geöffnet werden. Repo-/NSG-Änderung ist **Single-Writer `shadow-coordinator`** vorbehalten — hier nur dokumentiert, nichts editiert.

## 7. Offene Punkte / kleinster Remediationsplan
1. **Falsche Reader-Grants** (`22be0064…`/`5cec9db8…` auf ersin5-RG): belassen; Owner-Entscheidung über Löschung (F-28-konform dokumentiert).
2. **CI-Agent-Registrierung:** Owner-PAT → `cd /opt/azp-agent-basarers && ./config.sh --url https://dev.azure.com/basarers --auth pat` (Pool `Default`, Name `shadow-vm2-ersin5-ci`), danach `sudo ./svc.sh install/start`.
3. **Grafana-Scrape:** Koordinator entscheidet NSG-Öffnung 9101 (empfohlen: nur Grafana-Cloud-IP-Ranges) + Repo-Config-Edit.
4. **Fabric-Tags** `owner=basar.ersin2` kosmetisch falsch für ersin5 — optional Tag-Korrektur durch Owner/Koordinator.
5. Telemetrie-Zeilen sind reine **E1-Heartbeat-Ebene**; `E2=0`, `E3=0`, `full_loop_accepted=false` unverändert.
