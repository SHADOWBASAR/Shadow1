# 00-TAGESSTATUS-UND-FEHLER-LEDGER: Was heute gemacht wurde · Wo Fehler sind · Was zu tun ist

**Projekt SHADOW — lebendes Haupt-Statusdokument (Daily Ledger)**
**Stand:** 2026-11-10 · **Branch:** `main` · **origin/main:** `77b846e` (synchron) · **GitHub CI:** grün ✅
**Zweck:** Kanonischer Tagesstatus für Menschen und KIs (Foundry IQ / Gemini Enterprise / Codex). Ergänzt — ersetzt nicht — [00-MASTER-ARCHITECTURE-PLAN.md](./00-MASTER-ARCHITECTURE-PLAN.md) und [05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](./05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md).

> Belege-Disziplin: Jeder Eintrag unterscheidet **verifiziert** (lokal/CI geprüft), **gepusht** (auf `origin/main`) und **offen/unverifiziert** (Hypothese oder blockiert). Commit-SHAs sind die Quelle der Wahrheit.

---

## 1. Was heute gemacht wurde (2026-11-10) — verifiziert & gepusht

Alle folgenden Commits sind auf `origin/main` und die GitHub-Actions-`CI` ist auf dem Kopf-Commit `77b846e` **grün**.

### 1.1 Belobog vollständig aus dem Build-/Core-Pfad entfernt (Zero-Belobog-Doktrin)
| Commit | Inhalt | Verifikation |
| --- | --- | --- |
| `7640735` | `adapters/belobog/` und komplettes `external_frameworks/belobog/` (inkl. 14k-Zeilen `Cargo.lock`, Dockerfile, Crates) gelöscht; gepinnter Movy-Installer + Codespaces-Setup hinzugefügt | Workspace baut ohne Belobog |
| `117051d` | Belobog-Bezeichner in Agents/Configs umbenannt; `.devcontainer/devcontainer.json`, `.github/workflows/frameworks-smoke.yml` + Movy-Installer; `Cargo.toml`/`Cargo.lock` Member entfernt | CI grün |
| `314e7a4` | `rust_controller`: `belobog_runner.rs` (221 Zeilen) entfernt, `ToolArm::BelobogConcolic`/CLI-Subcommand/Docker-Arm und **Live-/Mainnet-Default-Endpunkte** entfernt; 14 Dateien bereinigt | Tests angepasst |
| `9010065` | Belobog aus Agent-/Infra-Config (Bicep, Terraform, ADK/OpenClaw-YAML) entfernt; Movy-`sui fuzz`-Argumente erfordern lokalen RPC; `tests/ci_offline.rs` erweitert | Offline-Tests grün |

**Ergebnis:** Kern-Rust (`crates/**`, `rust_controller/**`, `adapters/**`, `Cargo.toml`) und alle CI-YAMLs sind **belobog-frei** bis auf **eine Prosazeile** (siehe §2.1).

### 1.2 Framework-Installation & Codespaces/CI (Cloud-first, Akku-schonend)
| Commit | Inhalt |
| --- | --- |
| `2f372a9` | `scripts/install_frameworks.sh` + `frameworks-smoke.yml`: gepinnte Installation von **cvc5, Z3, Revela** zusammen mit Movy; optionaler gepinnter `sui-prover`-Build |
| `102e018` | GitHub-`ci.yml` in parallele Python-/Rust-Jobs gesplittet, Caching + Concurrency-Guard |
| `77b846e` | `scripts/create_heavy_worker.sh` + `scripts/vm_install_frameworks.sh`: schlüsselfertiges Erstellen eines Heavy-Worker-VM und Framework-Install darauf |

### 1.3 Persistenter Speicher für KIs (Foundry / Gemini / Codex)
| Commit | Inhalt |
| --- | --- |
| `8fa2489` | `scripts/ingest_plan_to_cosmos.py`: idempotente Master-Plan-Chunk-Ingestion in Cosmos `plan_chunks` |
| `573cf11` | `scripts/index_plan_to_search.py`: Aufbau eines **Azure AI Search**-Index aus den Cosmos `plan_chunks` |
| `78b7995` | `scripts/shadow_memory_mcp.py`: **read-only** Memory-MCP für Codex Desktop (AI Search + Cosmos); `.codex/config.toml` registriert |
| `c088901` | `docs/00-MASTER-EXTENSION-PLAN-v1.md`, `docs/CODEX-TASKS.md` (Aufgaben-Split an Codex), `scripts/asi_swarm.py`, `scripts/foundry_chat.py` (Foundry-Endpoint-Client), `scripts/shadow_telemetry.py`, `scripts/swarm_roles.json` |

**Token-Spar-Logik (Begründung):** Master-Plan-Chunks liegen in Cosmos + AI Search; KIs rufen sie über den read-only Memory-MCP ab, statt bei jeder Anfrage das ganze Repo zu lesen. Foundry-IQ/Gemini erhalten **versionierte Projektionen**, kein automatisch geteiltes Gedächtnis.

---

## 2. Wo Fehler / offene Risiken sind

### 2.1 Fehler — klein, konkret
- **Letzte Belobog-Prosazeile im Kern:** [crates/property-backends/README.md](../crates/property-backends/README.md) Zeile 4 nennt noch „Belobog concolic oracles“. Nur Dokumentation, kein Build-Effekt → auf Movy-Formulierung umtexten.
- **`cloud_platform/` (30 Dateien) und Docs (62 `.md`)** enthalten weiterhin Belobog-Referenzen (Python-Skripte, Registries `UNIVERSAL_SWARM_REGISTRY.json`/`WORKTREE_INDEX.json`, historische Reports). Nicht buildrelevant, aber für Konsistenz/Indexierung zu bereinigen bzw. als „historisch“ zu markieren.

### 2.2 Blockiert / unverifiziert
- **Azure DevOps-Pipeline nicht verifizierbar:** `az pipelines runs list` liefert `TF400813` (aktuelle az-Identität nicht autorisiert). ADO-Pipeline-MCP-Tools sind deferred. GitHub-CI ist grün; der ADO-Fix (`stageDependencies.*`-Report-Variablen aus `d7fd194`) ist in ADO **noch nicht** bestätigt.
- **Lizenz-/Provenance-Review ausstehend:** Movy (v0.0.4) und `sui-prover` haben **keine deklarierte SPDX-Lizenz**; Revela/cvc5/Z3 = `NOASSERTION`; KùzuDB ist archiviert. Daher: nur gepinnt zur Laufzeit herunterladen, **nicht** vendored/committen, bis Review erfolgt.
- **Foundry Live-Deployment:** Cosmos `ers`/AI Search bereit, aber Live-Model-Deployment (`GPT-6.1 Sol`, `Astra`, Claude Opus auf dem Foundry des Operators) wartet auf finalen API-Key / Operator-Freigabe. Diese Modelle liegen auf dem **Foundry des Nutzers**, nicht lokal.
- **Cloud Spanner (`shadow-511912`):** `BILLING_DISABLED` → ggf. Migration auf `shadow-9cd16`.

### 2.3 Scope-/Sicherheits-Hinweise (unverändert gültig)
- Kein Mainnet/Testnet-Zugriff, keine Exploit-/Draining-Tools, keine automatische Report-Einreichung. Zieltests nur mit Scope-Nachweis, gepinnter Revision, synthetischem State und verifizierter Netzisolation.
- **Alter API-Key in früherer Git-History** (alte Codex-Config): beim Anbieter rotieren; History nicht ohne ausdrückliche Anweisung umschreiben.
- Viele **nicht committete Worktree-Änderungen des Nutzers** (`.agents/skills_disabled/*`-Löschungen, `README.md`, Docs) bleiben unangetastet — nicht zurücksetzen, nicht pauschal mitcommitten.

---

## 3. Was als Nächstes zu tun ist (priorisiert)

1. **Konsistenz Belobog→Movy abschließen:** Prosazeile in `crates/property-backends/README.md` umtexten; `cloud_platform/`-Skripte und Registries auf Movy umstellen oder historische Doc-Abschnitte klar als „historisch (Zero-Belobog)“ markieren.
2. **ADO-Lauf verifizieren:** ADO-Pipeline-MCP-Tools per tool_search laden **oder** `az login` mit autorisierter Identität; Report-Stage-Fix in ADO bestätigen.
3. **Frameworks-Smoke in Codespaces real durchlaufen:** `frameworks-smoke.yml` via `workflow_dispatch` starten; Movy `--help`/`movy sui static-analysis`-Hilfe und cvc5/Z3/Revela-Versionen als Artefakt protokollieren (nur synthetisch/offline).
4. **Lizenz-/Provenance-Review** für Movy, sui-prover, Revela, cvc5, Z3 dokumentieren und dem Nutzer vorlegen, bevor Quellen vendored/indexiert werden.
5. **Memory-Pipeline end-to-end testen:** `ingest_plan_to_cosmos.py` → `index_plan_to_search.py` → `shadow_memory_mcp.py` mit echten Credentials (Operator) prüfen; Foundry-IQ-Index aus denselben Projektionen aufbauen.
6. **`rust_controller` auf Movy-Subcommands finalisieren:** `run_movy_fuzzer` auf die dokumentierten `movy sui …`-Aufrufe und gepinnte Binary; Offline-Unit-Tests für Argumentaufbau/Runner-Map ergänzen.
7. **ASI-Swarm / Foundry-Unteragenten:** `scripts/asi_swarm.py` + `swarm_roles.json` mit Foundry-API-Key/Endpoint des Operators scharf schalten (GPT-6.1 Sol / Claude Opus als Lead-Planer, Model-Router darunter) — erst nach Freigabe von Modell und minimalem Datenfluss.

---

## 4. Verifikations-Schnappschuss (2026-11-10)

| Prüfung | Ergebnis |
| --- | --- |
| `git rev-parse --abbrev-ref HEAD` | `main` |
| `origin/main` | `77b846e` (lokal == remote) |
| GitHub Actions `CI` auf `77b846e` | **success** |
| Belobog-Refs Kern-Rust (`crates`/`rust_controller`/`adapters`/`Cargo.toml`) | **1** (nur README-Prosa) |
| Belobog-Refs CI-YAML | **0** |
| Belobog-Refs `cloud_platform/` · Docs | 30 · 62 (nicht buildrelevant) |
| ADO-Pipeline-Lauf | **unverifiziert** (`TF400813`) |

_Aktualisierung: Diesen Ledger bei jedem Arbeitsblock oben in §1 ergänzen, Fehler in §2 pflegen und erledigte To-dos aus §3 streichen._
