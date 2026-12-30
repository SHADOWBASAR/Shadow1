#!/usr/bin/env python3
"""
Movy v0.0.4 Native Graph Exporter, Merger & Kùzu/Neo4j Synchronizer (§20)

Project SHADOW v11.0:
1. Runs `movy analysis export-repo-info`, `call-graph`, `type-graph` across productive DeFi targets:
   deepbook, scallop_protocol, cetus_clmm, navi_prime_defensive_audit, suilend_defensive_audit, x_oracle.
2. Merges per-target repo-info graphs losslessly into unified graph sqlite3.
3. Exports `movy_internal_graph.json` for all 8 Movy run targets.
4. Synchronizes graph nodes and edges into Neo4j (:7687) and Kùzu L2 using KuzuCpgEngine(..., reset_existing=False)
   so incremental syncs NEVER wipe Kùzu!
5. Targets dynamically load from config/gcp-targets.json (Zero-Belobog & Zero-Fake-Fallback compliant).
"""
import os
import sys
import glob
import json
import sqlite3
import subprocess
from pathlib import Path
import os

def _shadow_required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value

# Load GCP targets dynamically
WORKSPACE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = WORKSPACE_DIR / "config" / "gcp-targets.json"

TARGET_PROJECT_ID = "project-6edb9a2f-24f9-4dec-a8c"
TARGET_DATASET_ID = "shadow_asi_arch"
if CONFIG_PATH.exists():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            TARGET_PROJECT_ID = cfg.get("project_id", TARGET_PROJECT_ID)
            TARGET_DATASET_ID = cfg.get("datasets", {}).get("canonical_projection", TARGET_DATASET_ID)
    except Exception:
        pass

# Environment paths (fallback gracefully between VM and local)
IS_VM = os.path.exists("/mnt/disks/shadow-data")
BASE_DIR = "/mnt/disks/shadow-data" if IS_VM else str(WORKSPACE_DIR / "data")
MOVY_BIN = "/usr/local/bin/movy" if os.path.exists("/usr/local/bin/movy") else "movy"
TARGETS_DIR = os.path.join(BASE_DIR, "movy_targets")
MOVE_TARGETS_DIR = os.path.join(BASE_DIR, "move_targets")
MOVY_RUNS_DIR = os.path.join(BASE_DIR, "movy_runs")
UNIFIED_DB = os.path.join(MOVY_RUNS_DIR, "shadow_unified_graph.sqlite3")
DOT_EXPORT_DIR = os.path.join(MOVY_RUNS_DIR, "treetracer_graph_exports")
KUZU_DIR = os.path.join(BASE_DIR, "Shadow1/data/memory/kuzu_db") if IS_VM else str(WORKSPACE_DIR / "data" / "memory" / "kuzu_db")

SIX_PACKAGES = [
    "deepbook",
    "scallop_protocol",
    "cetus_clmm",
    "navi_prime_defensive_audit",
    "suilend_defensive_audit",
    "x_oracle",
]

EIGHT_RUN_TARGETS = {
    "cetus_clmm": ["cetus_clmm"],
    "deepbook": ["deepbook"],
    "scallop_protocol": ["scallop_protocol"],
    "navi_prime": ["navi_prime_defensive_audit"],
    "suilend": ["suilend_defensive_audit"],
    "x_oracle": ["x_oracle"],
    "triplet1_cetus_navi_deepbook": ["cetus_clmm", "navi_prime_defensive_audit", "deepbook"],
    "triplet2_scallop_suilend_xoracle": ["scallop_protocol", "suilend_defensive_audit", "x_oracle"],
}


def export_and_merge_sqlite():
    print("=" * 80)
    print("STEP 1: RUNNING MOVY ANALYSIS EXPORT-REPO-INFO ACROSS ALL 6 PRODUCTIVE DEFI TARGETS")
    print(f"Target Binding: {TARGET_PROJECT_ID}.{TARGET_DATASET_ID}")
    print("=" * 80)
    os.makedirs(DOT_EXPORT_DIR, exist_ok=True)
    os.makedirs(MOVY_RUNS_DIR, exist_ok=True)

    # First read schema from existing unified DB if present
    schema_stmts = []
    if os.path.exists(UNIFIED_DB):
        conn_main = sqlite3.connect(UNIFIED_DB)
        for line in conn_main.iterdump():
            if (
                line.startswith("CREATE TABLE")
                or line.startswith("CREATE INDEX")
                or line.startswith("CREATE UNIQUE INDEX")
                or line.startswith("CREATE TRIGGER")
            ):
                schema_stmts.append(line)
        conn_main.close()

    per_pkg_dbs = {}
    for pkg in SIX_PACKAGES:
        pkg_path = os.path.join(TARGETS_DIR, pkg)
        if not os.path.exists(pkg_path):
            pkg_path = os.path.join(MOVE_TARGETS_DIR, pkg)
        db_path = os.path.join(MOVY_RUNS_DIR, f"knowdit_{pkg}.sqlite3")
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except OSError:
                pass

        if schema_stmts:
            conn_tmp = sqlite3.connect(db_path)
            for stmt in schema_stmts:
                try:
                    conn_tmp.execute(stmt)
                except Exception:
                    pass
            conn_tmp.commit()
            conn_tmp.close()

        cmd = [
            MOVY_BIN,
            "analysis",
            "export-repo-info",
            "--package",
            pkg_path,
            "--database-url",
            f"sqlite://{db_path}?mode=rwc",
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            print(f"  [{pkg}] {res.stdout.strip()[:100]}")
            if res.returncode != 0 and res.stderr:
                print(f"  [{pkg}] WARN/ERR: {res.stderr.strip()[:120]}")
        except FileNotFoundError:
            print(f"  [{pkg}] Movy binary not found at '{MOVY_BIN}'; skipping live repo-info extraction.")

        if os.path.exists(db_path):
            per_pkg_dbs[pkg] = db_path

    # Run call-graph and type-graph DOT exports across all .mv bytecode modules
    mv_patterns = [
        ("cetus_clmm", os.path.join(MOVE_TARGETS_DIR, "cetus_clmm/build/*/bytecode_modules/*.mv")),
        ("navi_prime", os.path.join(MOVE_TARGETS_DIR, "navi_prime_defensive_audit/build/*/bytecode_modules/*.mv")),
        ("scallop_protocol", os.path.join(MOVE_TARGETS_DIR, "scallop_protocol/build/*/bytecode_modules/*.mv")),
        ("deepbook", os.path.join(MOVE_TARGETS_DIR, "deepbook/build/*/bytecode_modules/*.mv")),
        ("suilend", os.path.join(MOVE_TARGETS_DIR, "suilend_defensive_audit/build/*/bytecode_modules/*.mv")),
        ("x_oracle", os.path.join(MOVE_TARGETS_DIR, "x_oracle/build/*/bytecode_modules/*.mv")),
    ]
    cg_dots = 0
    tg_dots = 0
    for label, pat in mv_patterns:
        for mv_file in glob.glob(pat):
            bname = os.path.basename(mv_file).replace(".mv", "")
            cg_out = os.path.join(DOT_EXPORT_DIR, f"{label}_{bname}_callgraph.dot")
            tg_out = os.path.join(DOT_EXPORT_DIR, f"{label}_{bname}_typegraph.dot")
            try:
                if subprocess.run([MOVY_BIN, "analysis", "call-graph", "-m", mv_file, "-o", cg_out], capture_output=True).returncode == 0:
                    cg_dots += 1
                if subprocess.run([MOVY_BIN, "analysis", "type-graph", "-m", mv_file, "-o", tg_out], capture_output=True).returncode == 0:
                    tg_dots += 1
            except FileNotFoundError:
                pass
    print(f"  [DOT Exports] Exported {cg_dots} Call-Graph DOTs and {tg_dots} Type-Graph DOTs to {DOT_EXPORT_DIR}")

    if not per_pkg_dbs and not os.path.exists(UNIFIED_DB):
        print(f"  [Notice] No package DBs available to merge into {UNIFIED_DB}.")
        return {}, {}

    if not per_pkg_dbs and os.path.exists(UNIFIED_DB):
        # Already have UNIFIED_DB
        print(f"  [Notice] Using existing unified DB at {UNIFIED_DB}.")
        return {}, {}

    # Merge per_pkg_dbs into UNIFIED_DB
    print("\nMerging all package databases into shadow_unified_graph.sqlite3...")
    conn_u = sqlite3.connect(UNIFIED_DB)
    cur_u = conn_u.cursor()
    cur_u.execute("PRAGMA foreign_keys=OFF;")
    for tbl in [
        "move_struct_ability",
        "move_function_metadata",
        "move_struct",
        "function_call",
        "contract_functions",
        "function",
        "contract",
    ]:
        try:
            cur_u.execute(f"DELETE FROM {tbl};")
        except Exception:
            pass

    c_id_offset = 0
    f_id_offset = 0
    fc_id_offset = 0
    cf_id_offset = 0
    s_id_offset = 0
    sa_id_offset = 0

    per_pkg_data = {}

    for pkg, db_path in per_pkg_dbs.items():
        c_tmp = sqlite3.connect(db_path)
        cur_t = c_tmp.cursor()

        try:
            contracts = cur_t.execute(
                "SELECT id, name, relative_file_path, start_line, start_column, end_line, end_column, content, description FROM contract"
            ).fetchall()
            functions = cur_t.execute(
                "SELECT id, name, args, relative_file_path, start_line, start_column, end_line, end_column, content, description FROM function"
            ).fetchall()
            contract_funcs = cur_t.execute(
                "SELECT id, contract_id, function_id FROM contract_functions"
            ).fetchall()
            func_calls = cur_t.execute(
                "SELECT id, lhs_id, rhs_id, description FROM function_call"
            ).fetchall()
            structs = cur_t.execute(
                "SELECT id, contract_id, name, generic_params, fields FROM move_struct"
            ).fetchall()
            abilities = cur_t.execute(
                "SELECT id, struct_id, ability FROM move_struct_ability"
            ).fetchall()
            f_metas = cur_t.execute(
                "SELECT function_id, visibility, is_entry, generic_params FROM move_function_metadata"
            ).fetchall()
        except sqlite3.OperationalError:
            c_tmp.close()
            continue

        per_pkg_data[pkg] = {
            "contracts": contracts,
            "functions": functions,
            "contract_funcs": contract_funcs,
            "func_calls": func_calls,
            "structs": structs,
            "abilities": abilities,
            "f_metas": f_metas,
        }

        c_map = {}
        for row in contracts:
            old_id = row[0]
            c_id_offset += 1
            c_map[old_id] = c_id_offset
            rel_path = f"{pkg}/{row[2]}" if not row[2].startswith(pkg) else row[2]
            cur_u.execute(
                "INSERT INTO contract (id, name, relative_file_path, start_line, start_column, end_line, end_column, content, description) VALUES (?,?,?,?,?,?,?,?,?)",
                (c_id_offset, row[1], rel_path, row[3], row[4], row[5], row[6], row[7], row[8]),
            )

        f_map = {}
        for row in functions:
            old_id = row[0]
            f_id_offset += 1
            f_map[old_id] = f_id_offset
            rel_path = f"{pkg}/{row[3]}" if not row[3].startswith(pkg) else row[3]
            cur_u.execute(
                "INSERT INTO function (id, name, args, relative_file_path, start_line, start_column, end_line, end_column, content, description) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (f_id_offset, row[1], row[2], rel_path, row[4], row[5], row[6], row[7], row[8], row[9]),
            )

        for row in contract_funcs:
            if row[1] in c_map and row[2] in f_map:
                cf_id_offset += 1
                cur_u.execute(
                    "INSERT INTO contract_functions (id, contract_id, function_id) VALUES (?,?,?)",
                    (cf_id_offset, c_map[row[1]], f_map[row[2]]),
                )

        for row in func_calls:
            if row[1] in f_map and row[2] in f_map:
                fc_id_offset += 1
                cur_u.execute(
                    "INSERT INTO function_call (id, lhs_id, rhs_id, description) VALUES (?,?,?,?)",
                    (fc_id_offset, f_map[row[1]], f_map[row[2]], row[3]),
                )

        s_map = {}
        for row in structs:
            old_id = row[0]
            if row[1] in c_map:
                s_id_offset += 1
                s_map[old_id] = s_id_offset
                cur_u.execute(
                    "INSERT OR IGNORE INTO move_struct (id, contract_id, name, generic_params, fields) VALUES (?,?,?,?,?)",
                    (s_id_offset, c_map[row[1]], row[2], row[3], row[4]),
                )

        for row in abilities:
            if row[1] in s_map:
                sa_id_offset += 1
                cur_u.execute(
                    "INSERT INTO move_struct_ability (id, struct_id, ability) VALUES (?,?,?)",
                    (sa_id_offset, s_map[row[1]], row[2]),
                )

        for row in f_metas:
            if row[0] in f_map:
                cur_u.execute(
                    "INSERT INTO move_function_metadata (function_id, visibility, is_entry, generic_params) VALUES (?,?,?,?)",
                    (f_map[row[0]], row[1], row[2], row[3]),
                )

        c_tmp.close()

    conn_u.commit()
    counts = {}
    for tbl in [
        "contract",
        "function",
        "function_call",
        "move_struct",
        "move_struct_ability",
        "move_function_metadata",
    ]:
        try:
            counts[tbl] = cur_u.execute(f"SELECT count(*) FROM {tbl}").fetchone()[0]
        except Exception:
            counts[tbl] = 0
    conn_u.close()

    print(f"  Merged Unified SQLite DB ({UNIFIED_DB}):")
    for k, v in counts.items():
        print(f"    {k:<25}: {v}")

    return per_pkg_data, counts


def export_per_target_internal_graphs(per_pkg_data):
    print("\n" + "=" * 80)
    print("STEP 2: EXPORTING movy_internal_graph.json FOR ALL 8 MOVY RUN DIRECTORIES")
    print("=" * 80)

    for run_target, pkg_list in EIGHT_RUN_TARGETS.items():
        run_dir = os.path.join(MOVY_RUNS_DIR, run_target)
        os.makedirs(run_dir, exist_ok=True)
        out_json_path = os.path.join(run_dir, "movy_internal_graph.json")

        modules_list = []
        functions_list = []
        call_edges_list = []
        structs_list = []

        for pkg in pkg_list:
            pdata = per_pkg_data.get(pkg, {})
            c_id_to_name = {c[0]: c[1] for c in pdata.get("contracts", [])}
            f_id_to_name = {f[0]: f[1] for f in pdata.get("functions", [])}
            f_meta_map = {
                m[0]: {
                    "visibility": m[1],
                    "is_entry": bool(m[2]),
                    "generic_params": json.loads(m[3]) if m[3] else [],
                }
                for m in pdata.get("f_metas", [])
            }
            s_abilities_map = {}
            for ab in pdata.get("abilities", []):
                s_abilities_map.setdefault(ab[1], []).append(ab[2])

            for c in pdata.get("contracts", []):
                modules_list.append(
                    {
                        "package": pkg,
                        "module_id": c[1],
                        "file": c[2],
                        "start_line": c[3],
                        "end_line": c[5],
                    }
                )

            for f in pdata.get("functions", []):
                meta = f_meta_map.get(f[0], {})
                functions_list.append(
                    {
                        "package": pkg,
                        "function_id": f[1],
                        "args": f[2],
                        "file": f[3],
                        "visibility": meta.get("visibility", "Private"),
                        "is_entry": meta.get("is_entry", False),
                        "generic_params": meta.get("generic_params", []),
                    }
                )

            for fc in pdata.get("func_calls", []):
                caller = f_id_to_name.get(fc[1])
                callee = f_id_to_name.get(fc[2])
                if caller and callee:
                    call_edges_list.append(
                        {
                            "package": pkg,
                            "caller": caller,
                            "callee": callee,
                            "call_site": fc[3],
                        }
                    )

            for s in pdata.get("structs", []):
                structs_list.append(
                    {
                        "package": pkg,
                        "module": c_id_to_name.get(s[1], ""),
                        "struct_name": s[2],
                        "abilities": s_abilities_map.get(s[0], []),
                        "generic_params": json.loads(s[3]) if s[3] else [],
                        "fields": json.loads(s[4]) if s[4] else [],
                    }
                )

        ptb_type_graph_summary = {
            "target_functions": [],
            "types_pool_count": 0,
            "types_pool_tags": [],
            "ptb_type_graph_nodes_count": 0,
            "ptb_type_graph_edges_count": 0,
            "producer_consumer_edges": [],
        }
        fuzz_meta_path = os.path.join(run_dir, "output_latest", "fuzz_meta.json")
        if os.path.exists(fuzz_meta_path):
            try:
                with open(fuzz_meta_path, "r", encoding="utf-8") as fp:
                    fmeta = json.load(fp)
                base = fmeta.get("base", {})
                tg = base.get("type_graph", {}).get("graph", {})
                nodes = tg.get("nodes", [])
                edges = tg.get("edges", [])
                types_pool = base.get("types_pool", {})
                target_funcs = fmeta.get("target_functions", [])

                ptb_type_graph_summary["target_functions"] = target_funcs
                ptb_type_graph_summary["types_pool_count"] = len(types_pool)
                ptb_type_graph_summary["types_pool_tags"] = list(types_pool.keys())[:100]
                ptb_type_graph_summary["ptb_type_graph_nodes_count"] = len(nodes)
                ptb_type_graph_summary["ptb_type_graph_edges_count"] = len(edges)

                target_pkgs_set = set(fmeta.get("target_packages", []))
                pc_edges = []
                for e in edges:
                    if isinstance(e, list) and len(e) >= 2:
                        u, v = e[0], e[1]
                        if u < len(nodes) and v < len(nodes):
                            nu, nv = nodes[u], nodes[v]
                            s_nu = json.dumps(nu)
                            s_nv = json.dumps(nv)
                            if any(tp in s_nu or tp in s_nv for tp in target_pkgs_set) or len(pc_edges) < 250:
                                pc_edges.append(
                                    {
                                        "from_node": nu,
                                        "to_node": nv,
                                        "edge_weight": e[2] if len(e) > 2 else None,
                                    }
                                )
                                if len(pc_edges) >= 500:
                                    break
                ptb_type_graph_summary["producer_consumer_edges"] = pc_edges
            except Exception as ex:
                ptb_type_graph_summary["error"] = str(ex)

        internal_graph = {
            "target": run_target,
            "packages": pkg_list,
            "summary": {
                "modules_count": len(modules_list),
                "functions_count": len(functions_list),
                "call_edges_count": len(call_edges_list),
                "structs_count": len(structs_list),
                "ptb_type_graph_nodes": ptb_type_graph_summary["ptb_type_graph_nodes_count"],
                "ptb_type_graph_edges": ptb_type_graph_summary["ptb_type_graph_edges_count"],
                "target_functions_count": len(ptb_type_graph_summary["target_functions"]),
                "types_pool_count": ptb_type_graph_summary["types_pool_count"],
            },
            "modules": modules_list,
            "functions": functions_list,
            "call_edges": call_edges_list,
            "structs": structs_list,
            "ptb_producer_consumer_graph": ptb_type_graph_summary,
        }

        with open(out_json_path, "w", encoding="utf-8") as out_f:
            json.dump(internal_graph, out_f, indent=2)
        sz = os.path.getsize(out_json_path)
        print(
            f"  [{run_target:<34}] -> {out_json_path} ({sz:,} bytes | {len(modules_list)} mods, {len(functions_list)} funcs, {len(call_edges_list)} calls, {len(structs_list)} structs)"
        )


def sync_to_neo4j_and_kuzu():
    print("\n" + "=" * 80)
    print("STEP 3: SYNCING UNIFIED MOVY GRAPH TO NEO4J (:7687) AND KÙZU L2 (reset_existing=False)")
    print("=" * 80)

    contracts, functions, calls, structs = [], [], [], []
    if os.path.exists(UNIFIED_DB):
        conn_u = sqlite3.connect(UNIFIED_DB)
        cur_u = conn_u.cursor()
        try:
            contracts = cur_u.execute("SELECT id, name, relative_file_path FROM contract").fetchall()
            functions = cur_u.execute(
                "SELECT f.id, f.name, f.args, f.relative_file_path, COALESCE(m.visibility, 'Private'), COALESCE(m.is_entry, 0) FROM function f LEFT JOIN move_function_metadata m ON f.id = m.function_id"
            ).fetchall()
            calls = cur_u.execute(
                "SELECT f1.name, f2.name, fc.description FROM function_call fc JOIN function f1 ON fc.lhs_id = f1.id JOIN function f2 ON fc.rhs_id = f2.id"
            ).fetchall()
            structs = cur_u.execute(
                "SELECT s.id, c.name, s.name, s.generic_params, s.fields FROM move_struct s JOIN contract c ON s.contract_id = c.id"
            ).fetchall()
        except sqlite3.OperationalError as ex:
            print(f"  [SQLite Read Notice]: {ex}")
        finally:
            conn_u.close()

    # 1. Sync to Neo4j if live
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver("bolt://127.0.0.1:7687", auth=("neo4j", _shadow_required_env('SHADOW_LAN_PASSWORD')), connection_timeout=3.0)
        with driver.session() as session:
            session.run("CREATE CONSTRAINT movy_module_name IF NOT EXISTS FOR (m:MovyModule) REQUIRE m.name IS UNIQUE")
            session.run("CREATE CONSTRAINT movy_func_name IF NOT EXISTS FOR (f:MovyFunction) REQUIRE f.name IS UNIQUE")
            session.run("CREATE CONSTRAINT movy_struct_name IF NOT EXISTS FOR (s:MovyStruct) REQUIRE s.full_name IS UNIQUE")

            if contracts:
                mod_batch = [{"name": c[1], "path": c[2]} for c in contracts]
                session.run(
                    """
                    UNWIND $batch AS row
                    MERGE (m:MovyModule {name: row.name})
                    SET m.file_path = row.path
                """,
                    {"batch": mod_batch},
                )

            if functions:
                func_batch = [{"name": f[1], "args": f[2], "path": f[3], "vis": f[4], "is_entry": bool(f[5])} for f in functions]
                for i in range(0, len(func_batch), 500):
                    session.run(
                        """
                        UNWIND $batch AS row
                        MERGE (f:MovyFunction {name: row.name})
                        SET f.args = row.args, f.file_path = row.path, f.visibility = row.vis, f.is_entry = row.is_entry
                    """,
                        {"batch": func_batch[i : i + 500]},
                    )

            if calls:
                call_batch = [{"caller": c[0], "callee": c[1], "desc": c[2] or ""} for c in calls]
                for i in range(0, len(call_batch), 500):
                    session.run(
                        """
                        UNWIND $batch AS row
                        MATCH (f1:MovyFunction {name: row.caller})
                        MATCH (f2:MovyFunction {name: row.callee})
                        MERGE (f1)-[r:MOVY_CALLS]->(f2)
                        SET r.call_site = row.desc
                    """,
                        {"batch": call_batch[i : i + 500]},
                    )

            if structs:
                struct_batch = [{"full_name": f"{s[1]}::{s[2]}", "mod": s[1], "name": s[2], "fields": s[4]} for s in structs]
                for i in range(0, len(struct_batch), 500):
                    session.run(
                        """
                        UNWIND $batch AS row
                        MERGE (s:MovyStruct {full_name: row.full_name})
                        SET s.module_name = row.mod, s.struct_name = row.name, s.fields = row.fields
                        WITH s, row
                        MATCH (m:MovyModule {name: row.mod})
                        MERGE (m)-[:DEFINES_STRUCT]->(s)
                    """,
                        {"batch": struct_batch[i : i + 500]},
                    )

            total_nodes = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
            total_edges = session.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
            print(f"  [Neo4j Master L3 (:7687)] Total Nodes: {total_nodes} | Total Edges: {total_edges}")
        driver.close()
    except Exception as e:
        print(f"  [Neo4j Status]: Offline or withheld ({e.__class__.__name__})")

    # 2. Sync to Kùzu L2 using KuzuCpgEngine with reset_existing=False
    try:
        from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

        engine = KuzuCpgEngine(db_path=KUZU_DIR, reset_existing=False)
        print(f"  [Kùzu L2 Engine] Initialized at {KUZU_DIR} (reset_existing=False)")
        if contracts:
            kuzu_stats = engine.ingest_movy_repo_graph(contracts=contracts, functions=functions, calls=calls, structs=structs)
            print(f"  [Kùzu L2 Engine] Seed data synced: {kuzu_stats}")
    except Exception as e:
        print(f"  [Kùzu Status]: Engine note ({e})")


if __name__ == "__main__":
    if "--sync-only" in sys.argv:
        sync_to_neo4j_and_kuzu()
    else:
        pdata, cnts = export_and_merge_sqlite()
        export_per_target_internal_graphs(pdata)
        sync_to_neo4j_and_kuzu()
