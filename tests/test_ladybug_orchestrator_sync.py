"""Orchestrated Ladybug worker tests without importing Ladybug in the parent."""
from __future__ import annotations

import pathlib
import os
import subprocess
import sys

import scripts.movy_dual_solver_sync_orchestrator as orch
from tests.test_movy_repo_info_reader_wiring import _isolated, _writer_repo


def _payload(db_path: str) -> dict:
    contracts = [
        ("movy-pkg:alpha:contract:1", "alpha::0x1::vault", "alpha/sources/vault.move"),
        ("movy-pkg:beta:contract:1", "beta::0x1::vault", "beta/sources/vault.move"),
    ]
    functions = [
        ("movy-pkg:alpha:function:1", "alpha::0x1::vault::withdraw#movy-1@alpha", "&mut Pool, &mut TxContext, &Clock, AdminCap", "alpha/sources/vault.move"),
        ("movy-pkg:beta:function:1", "beta::0x1::vault::withdraw#movy-1@beta", "&mut Pool, &mut TxContext, &Clock, AdminCap", "beta/sources/vault.move"),
        ("movy-pkg:alpha:function:2", "alpha::0x1::vault::entry_withdraw#movy-2@alpha", "&mut Pool, &mut TxContext", "alpha/sources/vault.move"),
        ("movy-pkg:beta:function:2", "beta::0x1::vault::entry_withdraw#movy-2@beta", "&mut Pool, &mut TxContext", "beta/sources/vault.move"),
    ]
    return {
        "db_path": db_path,
        "contracts": contracts,
        "functions": functions,
        "calls": [
            (functions[0][1], functions[2][1]),
            (functions[1][1], functions[3][1]),
            ("missing::function", functions[0][1]),
        ],
        "structs": [
            (1, "alpha::0x1::vault", "Pool", "", "uid, id, wrapper"),
            (1, "beta::0x1::vault", "Pool", "", "uid, id, wrapper"),
        ],
        "skry_edges": [
            (functions[0][1], "WRITES_SHARED", "OBJ-SHARED-alpha::0x1::vault"),
            (functions[0][1], "READS_FEED", "OBJ-FEED-alpha::0x1::vault-oracle"),
            (functions[0][1], "TAKES_CAP", "OBJ-CAP-alpha::0x1::vault-admin"),
            (functions[0][1], "CHECKS_SENDER", functions[0][1]),
            (functions[0][1], "GUARDS", functions[0][1]),
            ("OBJ-SHARED-alpha::0x1::vault-Pool", "WRAPS_OBJECT", "OBJ-INNER-alpha::0x1::vault-Pool"),
            (functions[1][1], "WRITES_SHARED", "OBJ-SHARED-beta::0x1::vault"),
        ],
        "source_generation": "gen-orchestrator",
        "cpg_bundle": {"calls_cpg_edges": [], "acquires_edges": []},
    }


def test_ladybug_readonly_probe_uses_configured_buffer_pool():
    """The production reader must not hard-code the old 128 MiB pool."""
    worker = orch._LADYBUG_SUBPROC_WORKER_CODE
    probe_block = worker.split('if op == "probe_ladybug_ro":', 1)[1]
    probe_block = probe_block.split('print(json.dumps({"ok": False, "mode": "unknown_op"', 1)[0]
    assert "buffer_pool_mb=128" not in probe_block
    assert "LadybugGraphEngine(db_path, read_only=True, max_num_threads=1)" in probe_block


def test_ladybug_worker_sync_and_readonly_probe(tmp_path):
    db_path = str(tmp_path / "orchestrated.lbug")
    assert "from edge_memory.kuzu_cpg_engine" not in orch._LADYBUG_SUBPROC_WORKER_CODE
    result = orch._run_ladybug_isolated_subprocess("sync_ladybug_graph", _payload(db_path), timeout_secs=45.0)
    assert result["ok"] is True
    assert result["mode"] == "synced"
    assert result["source_generation"] == "gen-orchestrator"
    assert result["ingest_stats"]["source_generation"] == "gen-orchestrator"
    assert result["ingest_stats"]["calls_skipped_missing_endpoint"] == 1
    assert result["after"]["node:ProgramNode"] == 6
    assert result["after"]["node:CpgNode"] == 4
    assert result["after"]["node:StateObjectNode"] == 7
    assert result["after"]["node:EconomicNode"] == 1
    assert result["after"]["rel:CALLS_CPG"] == 2
    assert result["after"]["rel:WRITES_SHARED"] == 2
    assert result["after"]["rel:WRAPS_OBJECT"] == 1

    probe = orch._probe_ladybug_readonly_counts(db_path)
    assert probe["mode"] == "read_only_verified"
    assert probe["counts"] == result["after"]


def test_skry_ingest_defaults_to_ladybug_without_kuzu_write(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", raising=False)
    monkeypatch.setattr(orch, "KUZU_DIR", str(tmp_path / "kuzu_db"))
    monkeypatch.setattr(orch, "LADYBUG_DB_PATH", str(tmp_path / "skry.lbug"))

    def forbid_kuzu(*args, **kwargs):
        raise AssertionError("legacy Kùzu writer must not be called by default")

    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", forbid_kuzu)
    fn = "demo::vault::withdraw"
    edges = [
        (fn, "WRITES_SHARED", "OBJ-SHARED-demo::vault"),
        (fn, "READS_FEED", "OBJ-FEED-demo::vault-oracle"),
        (fn, "TAKES_CAP", "OBJ-CAP-demo::vault-admin"),
        (fn, "CHECKS_SENDER", fn),
        (fn, "GUARDS", fn),
        ("OBJ-SHARED-demo::vault-Pool", "WRAPS_OBJECT", "OBJ-INNER-demo::vault-Pool"),
    ]
    result = orch._ingest_skry_edges_configured(edges)

    assert result["ok"] is True
    assert result["backend"] == "ladybug"
    assert result["ingest_stats"]["skry_writes_shared"] == 1
    assert result["ingest_stats"]["skry_reads_feed"] == 1
    assert result["ingest_stats"]["skry_takes_cap"] == 1
    assert result["ingest_stats"]["skry_checks_sender"] == 1
    assert result["ingest_stats"]["skry_guards"] == 1
    assert result["ingest_stats"]["skry_edges_skipped_missing_endpoint"] == 0
    assert result["after"]["node:ProgramNode"] == 1
    assert result["after"]["node:StateObjectNode"] == 4
    assert result["after"]["node:EconomicNode"] == 1
    assert result["after"]["node:CpgNode"] == 1
    assert result["after"]["rel:WRAPS_OBJECT"] == 1
    assert not (tmp_path / "kuzu_db").exists()


def test_revela_cpg_defaults_to_ladybug_without_kuzu_db(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", raising=False)
    revela_dir = tmp_path / "revela"
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    for path in (revela_dir, memory_dir, ipc_dir):
        path.mkdir()
    (revela_dir / "spot.move").write_text(
        "module kriya::spot_dex { public entry fun swap(amount: u64): u64 { amount } }\n",
        encoding="utf-8",
    )

    def forbid_kuzu(*args, **kwargs):
        raise AssertionError("legacy Kùzu writer must not be called by default")

    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", forbid_kuzu)
    result = orch.ingest_revela_decompiled_into_kuzu_cpg(
        revela_dir=revela_dir,
        memory_dir=memory_dir,
        ipc_dir=ipc_dir,
    )

    assert result["ok"] is True
    assert result["status"] == "REVELA_CPG_INGESTED_LADYBUG"
    assert result["backend"] == "ladybug"
    assert result["move_files"] == 1
    assert result["cpg_ingest"]["cpg_nodes_ingested"] > 0
    assert result["cpg_projection_arrow"]["status"] == "PUBLISHED"
    assert result["cpg_projection_arrow"]["l2_backend"] == "ladybug"
    assert result["w1_w10_queries_executed"] == 0
    assert not (memory_dir / "kuzu_cpg.db").exists()
    probe = orch._probe_ladybug_readonly_counts(result["ladybug_db_path"])
    assert probe["mode"] == "read_only_verified"
    assert probe["counts"]["node:CpgNode"] > 0


def test_revela_uses_configured_ladybug_store(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", raising=False)
    configured = tmp_path / "configured.lbug"
    monkeypatch.setattr(orch, "LADYBUG_DB_PATH", str(configured))
    revela_dir = tmp_path / "revela"
    memory_dir = tmp_path / "isolated-memory"
    ipc_dir = tmp_path / "ipc"
    for path in (revela_dir, memory_dir, ipc_dir):
        path.mkdir()
    (revela_dir / "spot.move").write_text(
        "module kriya::spot_dex { public fun swap(amount: u64): u64 { amount } }\n",
        encoding="utf-8",
    )
    result = orch.ingest_revela_decompiled_into_kuzu_cpg(
        revela_dir=revela_dir,
        memory_dir=memory_dir,
        ipc_dir=ipc_dir,
    )
    assert result["ok"] is True
    assert pathlib.Path(result["ladybug_db_path"]) == configured.resolve()
    assert configured.exists()
    assert not (memory_dir / "ladybug_cpg_v27.lbug").exists()


def test_ladybug_env_alias_priority_matches_rust(tmp_path):
    primary = tmp_path / "primary.lbug"
    secondary = tmp_path / "secondary.lbug"
    legacy = tmp_path / "legacy.lbug"
    primary.write_bytes(b"primary")
    env = dict(os.environ)
    env["SHADOW_LADYBUG_CPG_DB_PATH"] = str(primary)
    env["SHADOW_LADYBUG_DB_PATH"] = str(secondary)
    env["SHADOW_LBUG_CPG_DB_PATH"] = str(legacy)
    env["SHADOW_KUZU_CPG_DB_PATH"] = str(tmp_path / "kuzu_cpg.db")
    root = pathlib.Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-c", "import scripts.movy_dual_solver_sync_orchestrator as o; print(o.LADYBUG_DB_PATH)"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == str(primary)


def test_kuzu_env_is_not_used_as_ladybug_store(tmp_path):
    kuzu = tmp_path / "custom-cpg.db"
    kuzu.write_bytes(b"synthetic-kuzu-path")
    env = dict(os.environ)
    for key in (
        "SHADOW_LADYBUG_CPG_DB_PATH",
        "SHADOW_LADYBUG_DB_PATH",
        "SHADOW_LBUG_CPG_DB_PATH",
    ):
        env.pop(key, None)
    env["SHADOW_KUZU_CPG_DB_PATH"] = str(kuzu)
    root = pathlib.Path(__file__).resolve().parents[1]
    code = (
        "import scripts.movy_dual_solver_sync_orchestrator as o; "
        "print(repr(o.LADYBUG_DB_PATH)); "
        f"print(o._legacy_kuzu_cpg_db_path(r'{tmp_path}')); "
        f"print(o._default_ladybug_db_path(r'{tmp_path}'))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    assert lines[0] == "''"
    assert lines[1] == str(kuzu.resolve())
    assert lines[2] == str((tmp_path / "ladybug_cpg_v27.lbug").resolve())


def test_ladybug_writer_prefers_first_nonempty_override(tmp_path):
    primary = tmp_path / "primary.lbug"
    secondary = tmp_path / "secondary.lbug"
    secondary.write_bytes(b"secondary")
    env = dict(os.environ)
    env["SHADOW_LADYBUG_CPG_DB_PATH"] = str(primary)
    env["SHADOW_LADYBUG_DB_PATH"] = str(secondary)
    env.pop("SHADOW_LBUG_CPG_DB_PATH", None)
    env.pop("SHADOW_KUZU_CPG_DB_PATH", None)
    root = pathlib.Path(__file__).resolve().parents[1]
    code = (
        "from pathlib import Path; "
        "import scripts.movy_dual_solver_sync_orchestrator as o; "
        "print(o.LADYBUG_DB_PATH); "
        f"Path(r'{primary}').write_bytes(b'primary'); "
        "print(o._default_ladybug_db_path())"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [str(primary), str(primary)]


def test_manual_ladybug_override_precedes_environment(tmp_path, monkeypatch):
    manual = tmp_path / "manual.lbug"
    environment = tmp_path / "environment.lbug"
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", str(environment))
    monkeypatch.setattr(orch, "LADYBUG_DB_PATH", str(manual))
    assert orch._default_ladybug_db_path() == str(manual.resolve())


def test_missing_dynamic_ladybug_path_is_preserved_for_creation(tmp_path, monkeypatch):
    missing = tmp_path / "missing.lbug"
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", str(missing))
    monkeypatch.setattr(orch, "LADYBUG_DB_PATH", "")
    assert orch._default_ladybug_db_path(tmp_path) == str(missing.resolve())


def test_ambiguous_ladybug_and_kuzu_same_path_is_rejected(tmp_path):
    shared = tmp_path / "shared.db"
    shared.write_bytes(b"shared")
    env = dict(os.environ)
    env["SHADOW_LADYBUG_CPG_DB_PATH"] = str(shared)
    env["SHADOW_KUZU_CPG_DB_PATH"] = str(shared)
    root = pathlib.Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-c", "import scripts.movy_dual_solver_sync_orchestrator as o; o._default_ladybug_db_path()"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode != 0
    assert "ambiguous CPG backend configuration" in proc.stderr


def test_ambiguous_store_returns_structured_errors(tmp_path, monkeypatch):
    _isolated(monkeypatch, tmp_path)
    _writer_repo(tmp_path)
    shared = tmp_path / "shared.db"
    shared.write_bytes(b"shared")
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", str(shared))
    monkeypatch.setenv("SHADOW_KUZU_CPG_DB_PATH", str(shared))

    result = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert result["ladybug_synced"] is False
    assert result["ladybug_stats"]["mode"] == "sync_exception:ValueError"
    assert "ambiguous CPG backend configuration" in result["ladybug_stats"]["error"]

    skry = orch._ingest_skry_edges_configured([])
    assert skry["ok"] is False
    assert skry["mode"] == "ambiguous_cpg_backend_configuration"

    revela_dir = tmp_path / "revela"
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    for path in (revela_dir, memory_dir, ipc_dir):
        path.mkdir()
    (revela_dir / "spot.move").write_text("module demo::m { fun f() {} }\n", encoding="utf-8")
    revela = orch.ingest_revela_decompiled_into_kuzu_cpg(
        revela_dir=revela_dir,
        memory_dir=memory_dir,
        ipc_dir=ipc_dir,
    )
    assert revela["ok"] is False
    assert revela["status"] == "AMBIGUOUS_CPG_BACKEND_CONFIGURATION"
