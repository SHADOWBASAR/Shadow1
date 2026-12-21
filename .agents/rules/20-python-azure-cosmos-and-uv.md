---
trigger: glob
globs: "**/*.py, pyproject.toml, uv.lock, scripts/**"
description: Multi-Plattform-uv, Azure/Cosmos Anti-Hang-Vertrag, Foundry-1536d-Batching, Windows-WAM-Fix, POSIX-Prozessgruppen und Python/Sonar-Qualität.
---

# Python, Multi-Plattform-`uv` & Azure/Cosmos Anti-Hang (`20`)

## 1. Multi-Plattform-`uv` (`pyproject.toml` + `uv.lock`)
- **Reproduzierbare Auflösung:** Abhängigkeiten werden über `pyproject.toml` + gemeinsames `uv.lock` verwaltet.
- **PyTorch-Index-Trennung (`explicit = true`):** Plattform-Indizes für **Windows-PC (CPU)**, **Azure-VM (`x86_64` CPU)** und **Jetson Orin Nano (`aarch64`, `sm_87`, CUDA `13.2`)** müssen strikt mit `explicit = true` und plattformgebundenen Markern getrennt werden — niemals `cu12`- und `cu13`-Wheels mischen.

## 2. Anti-Hang-Vertrag für Azure, Cosmos & Foundry
- **Kein blankes `DefaultAzureCredential()`:** In Skripten und Tests niemals unkonfiguriertes `DefaultAzureCredential()` verwenden (hängt lokal in WAM/IMDS-Ketten). Stattdessen eine explizite Singleton-Credential-Factory einsetzen:
  - Auf Azure-VM: `ManagedIdentityCredential`
  - Lokal (Dev): `AzureCliCredential(process_timeout=20)`
  - In CI: OIDC (`WorkloadIdentityCredential` / `EnvironmentCredential`)
- **Singleton `CosmosClient` mit harten Timeouts:**
  - `connection_timeout=10`, `read_timeout=15.0`, `timeout=30`
  - `retry_total=3`, `retry_backoff_max=10`, `retry_write=0`
  - Striktes 4-Container-Partition-Routing: `plan_chunks`, `decisions`, `progress` → `/project`; `sessions` → `/agentId`.
- **Foundry-Embeddings (`1536`-d):**
  - Endpunkt ausschließlich `https://shadow1-resource.cognitiveservices.azure.com` (niemals `.openai.azure.com`).
  - Vollständiges **100er-Batching** über alle Dokumente (kein stilles `docs[:100]`-Abschneiden) mit echten `1536`-d-Vektoren (`text-embedding-3-small`).

## 3. Windows-CLI-Fix & Prozessgruppen-Hygiene
- **Windows WAM-Hänger verhindern:** Azure CLI lokal mit `az config set core.enable_broker_on_windows=false` konfigurieren.
- **Non-Interactive-Shell-Env:** Alle Subprozesse und CI-/Ops-Aufrufe setzen explizit:
  `PAGER=cat`, `GIT_PAGER=cat`, `GIT_TERMINAL_PROMPT=0`, `CI=true`, `AZURE_CORE_OUTPUT=json`.
- **POSIX-Prozessgruppen gegen verwaiste Kinder:** Subprozesse unter Linux/POSIX mit `start_new_session=True` starten und bei Timeout/Abbruch gezielt via `os.killpg(proc.pid, signal.SIGTERM/SIGKILL)` beenden (immer mit `timeout=...`, niemals `shell=True` mit unkontrollierten Eingaben).

## 4. Python-Qualität, SonarQube & Aktivierung von `research/*`
- **Typisierung & Schemas:** `Pydantic v2` für Datenverträge; Schema-Validierung gegen JSON Schema Draft `2020-12` via `check-jsonschema`.
- **SonarQube-Regeln:**
  - `S8701–S8707` (Path-Traversal-Schutz): lokale Zielpfade strikt über `_sanitize_local_dir()` / `realpath`-Root-Prüfung validieren.
  - `S5443`: niemals geteiltes `/tmp` als IPC-/Arbeitsverzeichnis verwenden — ausschließlich privates `SHADOW_IPC_ROOT` mit Rechten `0o700`.
  - `S1244`: Gleitkomma-Gleichheit strikt über `math.isclose(...)` statt `==`.
- **Bestehende `research/*`- & Edge-Module aktiv nutzen statt neu bauen:**
  - `research/quality_atlas/`, `research/atlas_batch_pilot/`, `research/version_map_pilot/`, `research/telemetry_presence_check/`
  - `edge_memory/offline_timeseries_parity.py`
