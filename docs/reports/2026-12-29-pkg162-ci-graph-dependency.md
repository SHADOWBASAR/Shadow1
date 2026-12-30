# PKG-162 CI/Graph-Dependency-Isolation — Root-Cause-Nachweis & Testkorrektur (2026-12-29)

- **Task-ID:** `PKG162-CI-GRAPH-DEPENDENCY-ISOLATION`
- **Claim (exklusiv):** `tests/test_pkg155_ci_dependencies.py` (nur bei nachgewiesenem Vertrags-/Prozessisolationsfehler) + dieser Report
- **Engineer:** shadow-framework-engineer (OpenClaw-Subagent)
- **Revision:** Worktree `feat/openclaw-sync` @ `56d5a0b3` (dirty, PKG-162-Flow); VM2-Beweis im isolierten Repo `/srv/shadow/staging/pkg162-unified-20261229/repo`
- **Evidenzklasse:** E1 (lokal Windows + VM2-Staging isoliert); **kein Deploy, E2/E3 unverändert offen**

## 1. Symptom

VM2 (Produktions-Venv `/srv/shadow/venvs/shadow/bin/python3`, Python 3.12.3, pytest 9.2.0): Kombi
`tests/test_sonar_ci_contract.py` + `tests/test_pkg155_ci_dependencies.py` → **17 PASS / 1 FAIL** in
`test_kuzu_cpg_engine_opens_real_connection_and_executes_query` (Testdef Zeile 90 des Pre-Edit-Stands):
`engine.conn is None` — **ohne Exception**. Lokal (Windows-Worktree-Venv) dieselbe Kombi 18/18 PASS.

## 2. Root-Cause-Kette (vollständig belegt; alle Task-Hypothesen geprüft)

| # | Befund | Beleg (read-only auf VM2 bzw. lokal) |
|---|---|---|
| 1 | Produktions-Venv hat **kein kuzu** | `/srv/shadow/venvs/shadow/bin/python3 -c 'import kuzu; print(kuzu.__version__)'` → `ModuleNotFoundError: No module named 'kuzu'` (RC=1) |
| 2 | **Keine** Ladybug/pybind11-Native-Kollision | `pip list` im Produktions-Venv: `ladybug 0.24.0` installiert, kuzu fehlt; der Fail ist ein sauberes `ModuleNotFoundError` **bevor** nativer Code läuft — kein Crash-Signatur |
| 3 | Engine-Modul degradiert still auf `conn=None` | `import edge_memory.kuzu_cpg_engine as e` (Staging-Repo, Prod-Venv): `e.kuzu → None`, `e._KUZU_HELPER_PYTHON → None`. Codepfad: `try: import kuzu / except ImportError: _discover_kuzu_helper_python(); kuzu = _ProxyKuzuModule() if helper else None`; `KuzuCpgEngine.__init__` öffnet nur unter `if kuzu is not None:` → `self.conn` bleibt `None` |
| 4 | Kein Helper-Fallback möglich | VM2-Venv-Census (find pyvenv.cfg + Probes): einzig `staging/skry-offline…/.venv`, `venvs/shadow`, `/opt/shadow/tools/skry/.venv` — **alle kuzu=NONE**; `/usr/bin/python3` ebenfalls; `/opt/shadow/current/.venv/bin/python3` existiert nicht (`/opt/shadow/current → staging/pkg157_7d2d77b1/Shadow1`, ohne .venv) |
| 5 | **Kein** Readonly-Archive-Guard-Problem | Der Fail passiert **vor** jedem DB-Open (`read_only=True requires existing database`-Guard und WAL-Quarantine wurden nie erreicht); der Test nutzt eine frische RW-DB in pytest `tmp_path` |
| 6 | **Root Cause** | **Fehlende Dependency `kuzu==0.11.3` in der Laufzeit-Umgebung** (VM2-Prod-Venv + kein kuzu-fähiger Helper-Interpreter auf der ganzen VM) **×** testseitiger Prozessisolationsfehler: nacktes `assert engine.conn is not None` ohne Grundangabe; die vom Engine selbst bereitgestellte Helper-/Kind-Prozess-Isolation (`SHADOW_KUZU_PYTHON` + `_ProxyKuzuModule`) wurde vom Test nicht genutzt |

**Fehlerklasse:** Environment-Dependency-Gap × Test-Isolationsdefekt. **Kein Engine-Bug** (der Proxy-Pfad ist
first-class: `_read_kuzu_table_catalog` dokumentiert native+Proxy-Resultate als gleichwertig; `query`,
`init_schema`, `detect_kuzu_schema_tag` sind ausschließlich über `has_next/get_next/get_column_names/close`
implementiert). **Keine Ursachen-Codeänderung** vorgenommen.

## 3. Korrektur (nur `tests/test_pkg155_ci_dependencies.py`, Funktion Zeilen 86–212)

Die Funktion `test_kuzu_cpg_engine_opens_real_connection_and_executes_query` wurde ersetzt
(11 Zeilen → 130 Zeilen; Datei 93 → 212 Zeilen; alle gültigen Asserts und das `RETURN 42`-Query unverändert):

1. **Pin als Single Source of Truth:** `kuzu==<ver>` wird aus `requirements-dev.txt` gelesen (kein Zweit-Hardcode).
2. **In-Process-Pfad** (CI ubuntu-latest, Dev-Venvs): `import kuzu` muss funktionieren und `kuzu.__version__` muss exakt dem Pin entsprechen (legacy 0.11.3).
3. **Helper-Fallback (Engine-eigene Prozessisolation):** falls In-Process-Import scheitert, wird ein verifizierter kuzu-fähiger Interpreter gesucht (`SHADOW_KUZU_PYTHON` → Repo-`.venv` (Scripts/bin) → dokumentiertes isoliertes VM2-Test-Venv `/srv/shadow/venvs/test-kuzu0113` → `/opt/shadow/current/.venv`), dessen kuzu-Version dem Pin entsprechen muss; er wird via `monkeypatch.setenv("SHADOW_KUZU_PYTHON", …)` (auto-restored, kein OS-globaler Leak) an eine **frische Engine-Modulinstanz** übergeben (pkg162-importlib-Muster, unabhängig von Import-Reihenfolge im selben pytest-Prozess). Database-Open, `init_schema`, Katalog-Detection und `RETURN 42` laufen dann **real im Helper-Kind-Prozess** (Produktions-Venv bleibt pip-unberührt).
4. **Hartes Fail mit exakter Meldung**, falls überhaupt kein kuzu-fähiger Interpreter existiert (inkl. Provisioning-Anleitung isoliertes Venv) — **kein Skip, kein xfail, kein `conn=None`-Hardcode, nie Fake-Erfolg**.
5. Das `engine.conn`-Assert behält seine Aussage und meldet jetzt bei Verletzung den **exakten Grund** (Modul-kuzu, Helper, Versionen, Pin).

`git diff --check` sauber; Hunks (git diff -U0) ausschließlich innerhalb dieser einen Funktion (+ des bereits
vor Claim bestehenden, nicht von mir stammenden `test_ci_lists_cover_pkg162…`-Blocks, der bereits im
Pre-Edit-Hash enthalten war).

## 4. Beweise (echte Exitcodes, FULL SHA256)

| Lauf | Ergebnis | RC |
|---|---|---|
| Lokal Windows: vollständige `tests/test_pkg155_ci_dependencies.py` (In-Process-kuzu 0.11.3) | **4 passed** (1.81s) | **0** |
| Lokal Windows: Kombi sonar+pkg155 (Coordinator-Baseline) | **18 passed** (4.65s) | **0** |
| Lokal Windows: Proxy-Sim (In-Process-kuzu blockiert, Helper 0.11.3; Scratch außerhalb des Repos, danach gelöscht) | `_ProxyKuzuModule`, Helper aufgelöst, `schema_tag=l1_cpg`, `rows=[[42]]` (13.82ms), `PROXY_SIM_OK` | **0** |
| VM2 Staging-Repo + Prod-Venv: Kombi sonar+pkg155 nach Remote-Write | **18 passed** (1.34s, Linux) — der vormals failende Test **PASSED** über Helper-Kind-Prozess | **0** |

**Hashes (SHA-256):**

- Pre-Edit (lokal == VM2-Staging-Backup, byte-identisch): `e873460edd641f232d0f87d6e86d61ed55e1f4792387bdd513a7fb96a8b598f6`
- Post-Edit (lokal == VM2-Staging nach Remote-Write, byte-identisch): `12063df133c56163387951a3f29ac880b355f61357bb39031d8dd9cbcc849523`
- Numstat vs HEAD: 153 insertions / 5 deletions (enthält den vor-Claim existierenden pkg162-CI-Listing-Block; mein Claim-Edit = Funktion 11→130 Zeilen)

## 5. VM2-Infra & Remote-Write-Protokoll

- **Isoliertes Test-Venv** `/srv/shadow/venvs/test-kuzu0113` (system `python3 -m venv`, V1_RC=0; Eigentümer azureuser) mit `pip install kuzu==0.11.3` (cp312-manylinux-Wheel, aus pip-Cache, PIP_RC=0; Verify `0.11.3`, RC=0). **Keine Pip-Mutation am Produktions-Venv.**
- **Backup + Compare vorher:** `cp -p` nach `/srv/shadow/staging/pkg162-unified-20261229/test_pkg155_ci_dependencies.pre-pkg162-ci-graph-fix.bak`; SHA-Staging == SHA-Backup == lokaler Pre-Edit-Hash (siehe oben).
- **Remote-Write nur der Testdatei** (scp, byte-genau), Post-Write-Hash-Verifikation identisch mit lokal; kein anderer Staging-/Repo-Pfad angefasst.

## 6. Beobachtungen für den Coordinator (gemeldet, nicht eigenmächtig gehandelt)

1. **Produktions-Venv ohne kuzu:** Jede produktive `edge_memory`-Nutzung des Embedded-CPG degradiert auf VM2 derzeit still auf `conn=None` (fail-open-Design des Engines). Falls der produktive CPG auf VM2 erwartet wird, ist die Bereitstellung von kuzu im produktiven Laufzeit-Venv bzw. ein `SHADOW_KUZU_PYTHON`-Daemon-Config eine **separate Coordinator/Owner-Entscheidung** — gemeldet, nicht umgesetzt.
2. Die Helper-Kandidatenliste des Engines enthält `/srv/shadow/venvs/*` nicht; der Test löst das; eine engine-seitige Ergänzung wäre eine Produktionsänderung (außerhalb dieses Claims).
3. Der kuzu-0.11.3-Wheel lag bereits im pip-Cache der VM — frühere Installationen haben ihn mal bezogen; die Dependency wurde also irgendwann entfernt/nie ins Prod-Venv übernommen.

## 7. Grenzen (eingehalten)

`.github/workflows/ci.yml`, `azure-pipelines.yml`, `tests/test_sonar_ci_contract.py` (Coordinator-Scope) **unangetastet**;
kein Cargo (dawn-dune aktiv); keine produktive DB (nur pytest `tmp_path` bzw. Temp-Verzeichnis); Kernmanifest
(frozen `c861fe78`) nicht mutiert; PID-Test (pkg160, übernommen) nicht mehr angefasst; kein Deploy; E2/E3
unverändert offen; remote ausschließlich Testdatei + isoliertes Test-Venv + Backup-Datei geschrieben.
