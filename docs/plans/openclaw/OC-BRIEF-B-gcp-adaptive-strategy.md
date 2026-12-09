# OpenClaw Brief B — Python: GCP Adaptive Strategy + RAM-Guards + E2/E3-Triage-Queue
**Modell:** `shadow-foundry/model-router` (kein Gemini in OpenClaw!)  
**Workspace:** `C:/Users/User/Desktop/Shadow1` (Git-Branch: `feat/movy-01-06-integration`, HEAD: `9453a422`)  
**Claim (exklusiv, kein anderer Writer):**
- `scripts/shadow_movy_l0_l9_engine.py`
- `scripts/movy_dual_solver_sync_orchestrator.py`
- `scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py`
- `tests/test_gcp_adaptive_strategy_switch.py` *(neu, falls nicht vorhanden)*

---

## 🔴 FESTE REGELN — NIEMALS VERLETZEN

1. **0 DB-Resets**: KEIN `shutil.rmtree`, KEIN `DROP TABLE`, KEIN `DELETE FROM` auf `kuzu_db`, `kuzu_cpg.db`, Neo4j, ArcadeDB, `asi_arch_memory.db`, `cognee_telemetry_events`
2. **SQLite nur read-only** für bestehende DBs: `?mode=ro`, `PRAGMA query_only=ON` — KEIN neues `INSERT` in bestehende Schema-Tabellen ohne explizite Spaltenliste!
3. **`cognee_telemetry_events` Schema**: Spalten sind exakt `event_id, exec_id, tool_name, solver_family, property_id, pattern_code, execution_status, property_status, is_false_positive, harness_fix, created_at` — kein `framework`-Feld! Kein INSERT mit falschem Schema!
4. **0 Mainnet-Transaktionen**: Nur lokale Forks `:9002/:9005` — kein echter `sui client publish`, kein echter `move-analyzer` gegen mainnet
5. **0 fabrizierte E2/E3-Claims**: E2 = ≥2 unabhängige Zeugen-Familien + Patched-Negative-Control; E3 = ungepatchter Mainnet-Checkpoint PARALLAX-Replay >$100 + Patched-Control + @verifier-Meldung. Kein `e2_verified_total += 1` ohne echten Beweis!
6. **SonarQube S8707**: Kein path-traversal — alle Datei-Pfade gegen `SHADOW_IPC_ROOT` / `SHADOW_DATA_ROOT` containment prüfen
7. **SonarQube S5131**: Kein Reflected XSS — kein roher User-Input in HTTP-Response ohne `html.escape()`
8. **SonarQube S5443**: Kein `/tmp` — stattdessen `os.environ.get("SHADOW_IPC_ROOT", "/dev/shm/shadow_ipc")` oder `tempfile.gettempdir()`
9. **SonarQube S1244**: Kein `== 0.0` — stattdessen `abs(x) < 1e-9` oder `np.isclose(x, 0.0)`
10. **Keine neuen `import`-Abhängigkeiten** die nicht bereits in `.venv` vorhanden sind (kein `pip install` im Code!)
11. **Kein `swarm(action="kill")`**

---

## Task B1 — Adaptive Strategy Switch bei Stagnation

**Kontext:** `scallop_protocol` lief 44.345 Movy-Executions mit 99,8 % Abort-Rate und NUR 1 Coverage-Hit — und pivotierte NIE die Strategie!

**Implementiere in `scripts/shadow_movy_l0_l9_engine.py` eine `StrategyPivotGuard`-Klasse:**

```python
class StrategyPivotGuard:
    """
    Erkennt stagnierende Movy-Targets und rotiert deterministisch die Strategie.
    Triggert wenn: executions >= PIVOT_MIN_EXECS AND abort_rate > PIVOT_ABORT_THRESH AND coverage_hits <= PIVOT_MAX_HITS
    """
    PIVOT_MIN_EXECS = 1000
    PIVOT_ABORT_THRESH = 0.95
    PIVOT_MAX_HITS = 5
    PIVOT_STRATEGIES = [
        {"flags": ["--include-functions", "swap,borrow,flash"], "label": "fn-filter-swap-borrow"},
        {"flags": ["--exclude-functions", "admin,upgrade,migrate"], "label": "fn-filter-no-admin"},
        {"flags": ["--trace-movy-init"], "label": "trace-init"},
        {"flags": ["--seed-inject-z3"], "label": "z3-seed-inject"},
    ]
    
    def should_pivot(self, executions: int, abort_rate: float, coverage_hits: int) -> bool:
        return (executions >= self.PIVOT_MIN_EXECS 
                and abort_rate > self.PIVOT_ABORT_THRESH 
                and coverage_hits <= self.PIVOT_MAX_HITS)
    
    def get_next_strategy(self, pivot_count: int) -> dict:
        return self.PIVOT_STRATEGIES[pivot_count % len(self.PIVOT_STRATEGIES)]
    
    def emit_pivot_event(self, target: str, old_strategy: str, new_strategy: str, ipc_root: str):
        """Schreibt strategy_pivot Event in IPC-Datei (kein path-traversal, S8707-safe)."""
        import json, time, pathlib
        ipc = pathlib.Path(ipc_root).resolve()
        pivot_file = ipc / "strategy_pivots.jsonl"
        # Containment-Check (S8707)
        if not str(pivot_file).startswith(str(ipc)):
            raise ValueError(f"Path traversal blocked: {pivot_file}")
        event = {
            "ts": time.time(), "target": target,
            "old_strategy": old_strategy, "new_strategy": new_strategy,
            "type": "strategy_pivot"
        }
        with open(pivot_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
```

**Integriere `StrategyPivotGuard` in die bestehende Movy-Worker-Schleife** (wo Exec-Ergebnisse pro Target gelesen werden) — emit Pivot-Event, rotiere Flags.

---

## Task B2 — RAM/CPU/Worker-Cap-Guard

**Kontext:** GCP hatte 39 GiB RAM + 8,1 GiB Swap bei 9 Movy-Workern → 3 Targets STOPPED wegen RAM-Druck.

**Implementiere `RamGuard` in `scripts/shadow_movy_l0_l9_engine.py`:**

```python
class RamGuard:
    """Prüft /proc/meminfo MemAvailable vor Worker-Spawn. Linux-only (kein Windows /proc)."""
    DEFAULT_MIN_AVAIL_MB = 8192
    DEFAULT_MAX_WORKERS = 6

    def available_ram_mb(self) -> int:
        """Liest /proc/meminfo MemAvailable (stdlib only, kein subprocess)."""
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) // 1024
        except (OSError, ValueError):
            pass
        return 99999  # Windows/kein /proc → kein Block

    def can_spawn_worker(self, current_workers: int) -> tuple[bool, str]:
        max_workers = int(os.environ.get("SHADOW_MAX_MOVY_WORKERS", self.DEFAULT_MAX_WORKERS))
        min_avail = int(os.environ.get("SHADOW_MIN_RAM_MB", self.DEFAULT_MIN_AVAIL_MB))
        avail = self.available_ram_mb()
        if current_workers >= max_workers:
            return False, f"worker_cap ({current_workers}/{max_workers})"
        if avail < min_avail:
            return False, f"ram_pressure ({avail}MB available < {min_avail}MB required)"
        return True, "ok"
```

**Setze `SHADOW_MAX_MOVY_WORKERS=6` als Default-Env-Fallback** in der Worker-Spawn-Logik.

---

## Task B3 — Crash→E2/E3-Triage-Queue

**Kontext:** 3.288+ echte Movy-Crashes (cetus: 2.032, deepbook: 1.256) mit `shadow_dataflow_e2_verified_total = 0` und `shadow_dataflow_e3_replayed_total = 0`.

**Implementiere `CrashTriageQueue` in `scripts/movy_dual_solver_sync_orchestrator.py`:**

```python
class CrashTriageQueue:
    """
    Dedupliciert Movy-Crash-Artefakte und enqueut Top-Kandidaten in die 
    Multi-Framework-Verifikations-Pipeline (Z3/cvc5 + sui-prover + PARALLAX :9005 Replay).
    
    STRENGE EVIDENZ-REGELN:
    - E1: Einzelner Movy-Crash → nur Kandidat, KEINE Promotion!
    - E2: ≥2 unabhängige Solver-Familien bestätigen (Z3 UND cvc5, ODER Z3 UND Boogie) 
          + Patched-Negative-Control (Crash verschwindet nach Fix) → e2_verified_total += 1
    - E3: Ungepatchter Mainnet-Checkpoint :9005-Replay MIT >$100-Schaden-Nachweis 
          + Patched-Control + @verifier-Meldung → e3_replayed_total += 1
    - 0 UCB-Reward für Timeout/Error/Unavailable/NotApplicable/Mock-Runs!
    """
    
    def deduplicate_crashes(self, crash_dirs: list[str]) -> list[dict]:
        """Dedup by: abort_location + oracle_tag + bcs_hash (first 32 bytes of crash file)."""
        seen = set()
        unique = []
        for d in crash_dirs:
            p = pathlib.Path(d)
            if not p.is_dir():
                continue
            for crash_file in sorted(p.glob("*.crash")):
                try:
                    data = crash_file.read_bytes()[:64]
                    key = hashlib.sha256(data).hexdigest()[:16]
                    if key not in seen:
                        seen.add(key)
                        unique.append({"file": str(crash_file), "dedup_key": key})
                except OSError:
                    pass
        return unique

    def record_e2_verified(self, dedup_key: str, solver_families: list[str], db_path: str):
        """
        Schreibt E2-Ergebnis in cognee_telemetry_events mit korrektem Schema.
        SCHEMA: event_id, exec_id, tool_name, solver_family, property_id, pattern_code,
                execution_status, property_status, is_false_positive, harness_fix, created_at
        KEIN framework-Feld!
        """
        import sqlite3, uuid, time
        if len(solver_families) < 2:
            raise ValueError("E2 requires ≥2 independent solver families!")
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """INSERT INTO cognee_telemetry_events 
                   (event_id, exec_id, tool_name, solver_family, property_id, pattern_code,
                    execution_status, property_status, is_false_positive, harness_fix, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (str(uuid.uuid4()), dedup_key, "crash_triage_e2",
                 "+".join(sorted(solver_families)), dedup_key[:8], "E2_VERIFIED",
                 "CONFIRMED", "VERIFIED", 0, "", int(time.time()))
            )
```

> ⚠️ **NIEMALS** `e2_verified_total += 1` oder `e3_replayed_total += 1` inkrementieren ohne echten Beweis-Durchlauf!  
> Die Prometheus-Counter werden NUR durch `record_e2_verified()` / `record_e3_replayed()` nach realem Solver-Run erhöht.

---

## Tests (neu: `tests/test_gcp_adaptive_strategy_switch.py`)

Mindest-Testfälle:
```python
def test_strategy_pivot_triggers_at_threshold()
def test_strategy_pivot_does_not_trigger_below_threshold()
def test_ram_guard_blocks_above_cap()
def test_ram_guard_allows_below_cap()
def test_crash_dedup_removes_duplicates()
def test_e2_requires_two_solver_families()  # ValueError wenn nur 1 Familie
def test_triage_queue_does_not_reset_db()   # Kein shutil.rmtree im Aufruf
```

## Verifikation

```powershell
cd C:\Users\User\Desktop\Shadow1
.venv/Scripts/python.exe -m pytest -q tests/test_gcp_adaptive_strategy_switch.py -v 2>&1 | Select-Object -Last 20
```

## Abschluss-Bericht

```
@coordinator [OC-B done]
task-B1: StrategyPivotGuard in shadow_movy_l0_l9_engine.py integriert
task-B2: RamGuard + SHADOW_MAX_MOVY_WORKERS=6 Default integriert
task-B3: CrashTriageQueue in movy_dual_solver_sync_orchestrator.py (E1/E2/E3-Disziplin, korrektes cognee-Schema)
tests: test_gcp_adaptive_strategy_switch.py → [X passed, 0 failed]
Geänderte Dateien: shadow_movy_l0_l9_engine.py, movy_dual_solver_sync_orchestrator.py, [ggf. shadow_closed_loop...] — 0 andere
```
