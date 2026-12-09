# OpenClaw Brief C — Domain Knowledge Hydration + Kuzu W-Prädikate + /dataflow-Cockpit
**Modell:** `shadow-foundry/model-router` (kein Gemini in OpenClaw!)  
**Workspace:** `C:/Users/User/Desktop/Shadow1` (Git-Branch: `feat/movy-01-06-integration`, HEAD: `9453a422`)  
**Claim (exklusiv, kein anderer Writer):**
- `scripts/ops/hydrate_domain_knowledge_and_kuzu_w.py` *(neu)*
- `tests/test_domain_knowledge_live_pack.py` *(neu oder ergänzen)*
- `scripts/monitoring/shadow_dataflow_analytics.py`
- `scripts/monitoring/shadow_prometheus_exporter.py`

---

## 🔴 FESTE REGELN — NIEMALS VERLETZEN

1. **0 DB-Resets**: KEIN `shutil.rmtree`, KEIN `kuzu_db` löschen, KEIN `DROP TABLE` in Kuzu! Nur `MERGE` / upsert / `CREATE NODE TABLE IF NOT EXISTS`!
2. **SQLite bestehende DBs nur read-only**: `?mode=ro`, `PRAGMA query_only=ON` — KEIN INSERT in `cognee_telemetry_events` / `asi_arch_memory.db` ohne explizite Spaltenliste
3. **SonarQube S8707 (Path-Traversal)**: Alle Datei-Pfade gegen `SHADOW_DATA_ROOT` / `SHADOW_IPC_ROOT` containment-prüfen. Hilfsfunktion `_resolve_contained_path(root, rel)` verwenden — niemals rohe String-Concat!
4. **SonarQube S5131 (Reflected XSS)**: Alle HTTP-Responses in `shadow_prometheus_exporter.py` → `html.escape()` und `Content-Type: text/plain; charset=utf-8`
5. **SonarQube S5443 (Temp-Pfade)**: KEIN `/tmp` — `os.environ.get("SHADOW_IPC_ROOT", "/dev/shm/shadow_ipc")` oder `tempfile.gettempdir()`
6. **SonarQube S1244 (Float-Equality)**: KEIN `== 0.0` → `abs(x) < 1e-9` oder `np.isclose(x, 0.0)`
7. **Datei `0o640`** statt `0o644` (S2612)
8. **BigQuery nur read** (`execute_sql_readonly`, niemals `execute_sql` mit DML)
9. **Kein `swarm(action="kill")`**
10. **F-28**: Kuzu-Tabellen nur upserten — niemals `shutil.rmtree(kuzu_db_path)`!

---

## Task C1 — `scripts/ops/hydrate_domain_knowledge_and_kuzu_w.py` (NEU)

**Problem:** Azure-Controller läuft mit leerem Domain Knowledge: `g1_hits=0`, `g2_templates=[]`, `g3_calib=[]`, `m796=[]`, `kuzu_w_tmpls=[]` → Kuzu gibt `StructuralFallbackIncomplete` zurück.

**Implementiere das Script mit folgender Struktur:**

```python
#!/usr/bin/env python3
"""
hydrate_domain_knowledge_and_kuzu_w.py
Hydratiert Domain Knowledge (W1..W10 Kuzu-Prädikate, 796-Triple-Taxonomie, 489-Kombos)
aus lokalen JSON-Quelldaten + optionalem BigQuery-Live-Pull.
NIEMALS shutil.rmtree! Nur MERGE/upsert in Kuzu.
"""

import argparse, json, pathlib, os, sys, time, hashlib

SHADOW_DATA_ROOT = pathlib.Path(os.environ.get("SHADOW_DATA_ROOT", "C:/Users/User/Desktop/Shadow1"))
KUZU_DB_PATH = SHADOW_DATA_ROOT / "kuzu_db"
KNOWLEDGE_DIR = SHADOW_DATA_ROOT / "data" / "knowledge"
STAGING_CHUNKS = SHADOW_DATA_ROOT / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
OUTPUT_PACK = KNOWLEDGE_DIR / "domain_live_pack.json"

def _resolve_contained_path(root: pathlib.Path, rel: str) -> pathlib.Path:
    """S8707-safe: wirft ValueError bei path traversal."""
    resolved = (root / rel).resolve()
    if not str(resolved).startswith(str(root.resolve())):
        raise ValueError(f"Path traversal blocked: {resolved}")
    return resolved

def load_local_defect_triples() -> list[dict]:
    """Lädt 796-Triple-Taxonomie aus data/knowledge/*.json (offline-first)."""
    triples = []
    for f in sorted(KNOWLEDGE_DIR.glob("defect_triple*.json")):
        try:
            triples.extend(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as e:
            print(f"[hydrate] WARN: {f}: {e}", file=sys.stderr)
    return triples

def load_staging_chunks() -> list[dict]:
    """Lädt architecture chunks aus memory_staging (Cosmos-Fallback)."""
    chunks = []
    if STAGING_CHUNKS.is_file():
        for line in STAGING_CHUNKS.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    chunks.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return chunks

def try_bigquery_pull(table: str, limit: int = 500) -> list[dict]:
    """
    Optionaler BQ-Pull aus shadow-511912.shadow_asi_arch.
    Gibt [] zurück wenn nicht verfügbar — NIEMALS crash!
    Tabellen: defect_triples_pareto_796, combinatorics_485_multi_defect_catalog,
              dual_graph_nodes, dual_graph_edges, kb1..kb5_dokuwissen, kb1..kb5_graphwissen
    """
    try:
        import google.cloud.bigquery as bq
        client = bq.Client(project="shadow-511912")
        rows = client.query(
            f"SELECT * FROM `shadow-511912.shadow_asi_arch.{table}` LIMIT {limit}"
        ).result()
        return [dict(row) for row in rows]
    except Exception as e:
        print(f"[hydrate] BQ unavailable ({table}): {e}", file=sys.stderr)
        return []

def upsert_kuzu_w_predicates(triples: list[dict], dry_run: bool = False) -> int:
    """
    Non-destructiv: CREATE NODE TABLE IF NOT EXISTS, dann MERGE-Upsert.
    NIEMALS DROP / TRUNCATE / shutil.rmtree!
    Gibt Anzahl upsertierter Rows zurück.
    """
    if not triples:
        return 0
    try:
        import kuzu
        db = kuzu.Database(str(KUZU_DB_PATH))
        conn = kuzu.Connection(db)
        # Tabelle anlegen falls nicht vorhanden (idempotent)
        conn.execute("""
            CREATE NODE TABLE IF NOT EXISTS W_DefectTriple (
                triple_id STRING, protocol STRING, channel STRING,
                role STRING, pattern_code STRING, severity STRING,
                PRIMARY KEY (triple_id)
            )
        """)
        count = 0
        for t in triples:
            tid = t.get("triple_id") or hashlib.sha256(json.dumps(t, sort_keys=True).encode()).hexdigest()[:16]
            if not dry_run:
                conn.execute(
                    "MERGE (n:W_DefectTriple {triple_id: $id}) SET n.protocol=$proto, n.channel=$ch, n.role=$role, n.pattern_code=$pc, n.severity=$sev",
                    {"id": tid, "proto": t.get("protocol",""), "ch": t.get("channel",""),
                     "role": t.get("role",""), "pc": t.get("pattern_code",""), "sev": t.get("severity","HIGH")}
                )
            count += 1
        return count
    except ImportError:
        print("[hydrate] kuzu not installed — skip Kuzu upsert", file=sys.stderr)
        return 0
    except Exception as e:
        print(f"[hydrate] Kuzu upsert error: {e}", file=sys.stderr)
        return 0

def write_domain_live_pack(triples: list[dict], chunks: list[dict], kuzu_rows: int):
    """Schreibt data/knowledge/domain_live_pack.json (wird von rust_controller gelesen)."""
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    pack = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "domain_pack_loaded": True,
        "g1_triples_total": len(triples),
        "g1_hits": min(len(triples), 796),
        "kuzu_w_rows_upserted": kuzu_rows,
        "staging_chunks": len(chunks),
        "source": "local_json+staging_chunks" if not triples else "local_json",
    }
    OUTPUT_PACK.write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(OUTPUT_PACK, 0o640)   # S2612: 0o640 nicht 0o644
    print(f"[hydrate] domain_live_pack.json written: {pack}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Lese nur, schreibe nicht in Kuzu")
    parser.add_argument("--bq-tables", nargs="*", default=[], help="BigQuery-Tabellen zum Pull")
    args = parser.parse_args()

    triples = load_local_defect_triples()
    chunks = load_staging_chunks()
    
    # Optionaler BQ-Pull
    for table in args.bq_tables:
        bq_rows = try_bigquery_pull(table)
        triples.extend(bq_rows)
    
    kuzu_rows = upsert_kuzu_w_predicates(triples, dry_run=args.dry_run)
    if not args.dry_run:
        write_domain_live_pack(triples, chunks, kuzu_rows)
    else:
        print(f"[hydrate] DRY-RUN: triples={len(triples)}, chunks={len(chunks)}, kuzu_rows_would_upsert={kuzu_rows}")

if __name__ == "__main__":
    main()
```

---

## Task C2 — `/dataflow` Cockpit erweitern (`shadow_dataflow_analytics.py`)

**Ergänze in der `/dataflow`-JSON-Response folgende Felder** (additiv, keine bestehenden Felder löschen):

```python
# In der bestehenden build_dataflow_response() oder äquivalenten Funktion:
"vm_resources": {
    "load_1m": _read_proc_loadavg(),       # /proc/loadavg Feld 1 (stdlib)
    "ram_avail_mb": _read_proc_meminfo_avail_mb(),  # /proc/meminfo MemAvailable
    "swap_used_mb": _read_proc_meminfo_swap_used_mb(),
    "shm_used_mb": _read_shm_used_mb(),    # du -sm /dev/shm/shadow_ipc (subprocess, fail-soft)
    "active_framework_procs": _count_movy_procs(),  # /proc/*/cmdline count
},
"knowledge_and_graphs": {
    "domain_pack_loaded": _check_domain_pack_loaded(),  # domain_live_pack.json vorhanden?
    "kuzu_w_complete": False,  # Placeholder bis Kuzu-Query verfügbar
    "duckpgq_nodes": 0,        # DuckPGQ CSR WAL (fail-soft 0 wenn leer)
    "duckpgq_edges": 0,
},
"strategy_pivots_total": _count_strategy_pivot_events(),  # strategy_pivots.jsonl line count
```

**Hilfsfunktionen (stdlib only, kein subprocess für /proc-Reads):**
```python
def _read_proc_meminfo_avail_mb() -> int:
    """S8707-safe: liest nur /proc/meminfo, kein path-join mit User-Input."""
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return -1

def _check_domain_pack_loaded() -> bool:
    p = pathlib.Path(os.environ.get("SHADOW_DATA_ROOT", "/opt/shadow/current")) / "data" / "knowledge" / "domain_live_pack.json"
    return p.is_file()
```

---

## Task C3 — Prometheus-Gauges ergänzen (`shadow_prometheus_exporter.py`)

**Ergänze folgende Gauges** (additiv):
```
shadow_vm_ram_avail_mb GAUGE
shadow_vm_swap_used_mb GAUGE  
shadow_vm_load_1m GAUGE
shadow_vm_active_framework_procs GAUGE
shadow_framework_stagnant_targets GAUGE
shadow_strategy_pivots_total COUNTER
shadow_domain_pack_loaded GAUGE  # 1.0 wenn vorhanden, 0.0 sonst
```

**S5131-Fix (Reflected XSS) in `MetricsHandler.do_GET`:**
```python
# VORHER (unsicher):
self.wfile.write(user_path.encode())  # XSS!
# NACHHER (S5131-sicher):
import html
self.send_response(200)
self.send_header("Content-Type", "text/plain; charset=utf-8")
self.end_headers()
self.wfile.write(html.escape(metrics_text).encode("utf-8"))
```

---

## Tests (`tests/test_domain_knowledge_live_pack.py`)

```python
def test_hydrate_dry_run_no_kuzu_write()   # dry-run → kein domain_live_pack.json
def test_hydrate_writes_pack_with_triples() # echte triples → pack vorhanden + domain_pack_loaded=True
def test_path_containment_raises_on_traversal()  # "../../../etc/passwd" → ValueError
def test_bq_pull_returns_empty_on_unavailable()  # offline → [], kein crash
def test_prometheus_xss_header_text_plain()  # Content-Type = text/plain; charset=utf-8
```

## Verifikation

```powershell
cd C:\Users\User\Desktop\Shadow1
# Dry-run Test
.venv/Scripts/python.exe scripts/ops/hydrate_domain_knowledge_and_kuzu_w.py --dry-run
# Unit Tests
.venv/Scripts/python.exe -m pytest -q tests/test_domain_knowledge_live_pack.py -v 2>&1 | Select-Object -Last 20
# SonarQube Secrets-Check
C:\Users\User\AppData\Local\sonarqube-cli\bin\sonar.EXE analyze secrets --file scripts/ops/hydrate_domain_knowledge_and_kuzu_w.py
```

## Abschluss-Bericht

```
@coordinator [OC-C done]
task-C1: hydrate_domain_knowledge_and_kuzu_w.py implementiert (dry-run OK, kuzu-upsert, domain_live_pack.json)
task-C2: shadow_dataflow_analytics.py vm_resources + knowledge_and_graphs + strategy_pivots_total ergänzt
task-C3: shadow_prometheus_exporter.py 7 neue Gauges + S5131 XSS-Fix
tests: test_domain_knowledge_live_pack.py → [X passed, 0 failed]
sonar secrets: [clean]
Geänderte Dateien: hydrate_domain_knowledge_and_kuzu_w.py (neu), shadow_dataflow_analytics.py, shadow_prometheus_exporter.py — 0 andere
```
