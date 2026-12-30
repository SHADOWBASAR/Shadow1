"""PKG-137 regression tests: Cross-framework bridge, monotonic SQLite merge, additive LadybugDB delta & rsync guards."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sqlite3

from scripts.ops.cross_framework_orchestration_bridge import run_cross_framework_bridge
from scripts.ops.monotonic_bus_and_lbug_sync import (
    PROTECTED_DB_RSYNC_EXCLUDES,
    merge_ladybug_delta_jsonl,
    merge_sqlite_bus_monotonic,
)
from edge_memory.ladybug_graph_engine import LadybugGraphEngine


def _create_bus_db(path: pathlib.Path, rows: list[tuple], witnesses: list[tuple]) -> None:
    con = sqlite3.connect(str(path))
    con.execute(
        """CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT UNIQUE,
            property_id TEXT,
            target_protocol TEXT,
            target_module TEXT,
            target_function TEXT,
            package_digest TEXT,
            checkpoint INTEGER,
            primary_tool TEXT,
            primary_family TEXT,
            secondary_tool TEXT,
            secondary_family TEXT,
            witness_families_mask INTEGER,
            non_vacuous_verified INTEGER,
            status TEXT,
            patched_control_executed INTEGER,
            patched_control TEXT,
            evidence_tier TEXT,
            net_delta_usd REAL,
            patched_profit_usd REAL,
            bayes_confidence REAL,
            verifier_signoff TEXT,
            claimed_by TEXT,
            lease_until_ms INTEGER,
            created_at_ms INTEGER,
            updated_at_ms INTEGER
        )"""
    )
    con.execute(
        """CREATE TABLE ipc_smt_witnesses (
            witness_id TEXT PRIMARY KEY,
            target TEXT,
            verdict TEXT
        )"""
    )
    con.executemany(
        """INSERT INTO ipc_validation_queue (
            job_id, property_id, target_protocol, target_module, target_function,
            package_digest, checkpoint, primary_tool, primary_family,
            secondary_tool, secondary_family, witness_families_mask, non_vacuous_verified,
            status, patched_control_executed, patched_control, evidence_tier,
            net_delta_usd, patched_profit_usd, bayes_confidence, verifier_signoff,
            created_at_ms, updated_at_ms
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )
    con.executemany("INSERT INTO ipc_smt_witnesses (witness_id, target, verdict) VALUES (?, ?, ?)", witnesses)
    con.commit()
    con.close()


def test_monotonic_sqlite_bus_merge_promotes_and_never_downgrades(tmp_path: pathlib.Path):
    vm1_db = tmp_path / "vm1.sqlite3"
    vm2_db = tmp_path / "vm2.sqlite3"

    # VM1 has VERIFIED_E2 for JOB-A and PENDING for JOB-B
    _create_bus_db(
        vm1_db,
        [
            ("JOB-A", "P1", "Aftermath", "oracle_config", "transfer", "d1", 341905794, "Revela", "revela", "cvc5", "smt", 3, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", -0.0016, 0.0, 0.936, "ok", 100, 200),
            ("JOB-B", "P2", "Scallop", "pool", "borrow", "d2", 341905794, "Movy", "fuzz", "", "", 1, 0, "PENDING", 0, "", "E1", 0.0, 0.0, 0.6, "", 100, 100),
        ],
        [("W-1", "Aftermath::transfer", "SAT")],
    )
    # VM2 has UNPROVEN for JOB-A, VERIFIED_E2 for JOB-B, and a unique JOB-C
    _create_bus_db(
        vm2_db,
        [
            ("JOB-A", "P1", "Aftermath", "oracle_config", "transfer", "d1", 341905794, "Revela", "revela", "", "", 1, 0, "UNPROVEN", 0, "", "E1", 0.0, 0.0, 0.5, "", 100, 120),
            ("JOB-B", "P2", "Scallop", "pool", "borrow", "d2", 341905794, "Movy", "fuzz", "cvc5", "smt", 3, 1, "VERIFIED_E2", 1, "ZERO_LOSS_PASS", "E2", -0.0016, 0.0, 0.94, "ok", 100, 250),
            ("JOB-C", "P3", "Cetus", "pool", "swap", "d3", 341905794, "Skry", "static", "", "", 1, 0, "PENDING", 0, "", "E1", 0.0, 0.0, 0.6, "", 100, 100),
        ],
        [("W-2", "Scallop::borrow", "SAT")],
    )

    # Merge VM1 -> VM2: JOB-A MUST promote UNPROVEN -> VERIFIED_E2; JOB-B MUST stay VERIFIED_E2 (no downgrade)
    res = merge_sqlite_bus_monotonic(vm2_db, vm1_db, label="vm1->vm2")
    assert res["status"] == "MERGED_MONOTONIC_OK"
    assert res["promoted"] == 1
    assert res["inserted"]["ipc_smt_witnesses"] == 1

    con = sqlite3.connect(str(vm2_db))
    rows = {r[0]: (r[1], r[2], r[3]) for r in con.execute("SELECT job_id, status, secondary_tool, evidence_tier FROM ipc_validation_queue").fetchall()}
    w_cnt = con.execute("SELECT count(*) FROM ipc_smt_witnesses").fetchone()[0]
    con.close()
    assert rows["JOB-A"] == ("VERIFIED_E2", "cvc5", "E2")
    assert rows["JOB-B"] == ("VERIFIED_E2", "cvc5", "E2")
    assert rows["JOB-C"][0] == "PENDING"
    assert w_cnt == 2


def test_non_overwriting_ladybug_delta_merge(tmp_path: pathlib.Path):
    lbug_path = tmp_path / "ladybug_cpg_v27.lbug"
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    with LadybugGraphEngine(lbug_path, buffer_pool_mb=64, max_num_threads=2) as eng:
        eng.upsert_program_node(
            {"node_id": "local::fn1", "module_id": "cetus::pool", "function_name": "swap", "package_key": "cetus", "content_digest": "d1"}
        )

    delta = tmp_path / "ladybug_delta.vm2.jsonl"
    delta.write_text(
        json.dumps(
            {
                "kind": "program_node",
                "node_id": "peer::fn2",
                "module_id": "navi::lending",
                "function_name": "borrow",
                "package_key": "navi",
                "content_digest": "d2",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    res = merge_ladybug_delta_jsonl(lbug_path, delta, ipc_dir)
    assert res["status"] == "MERGED_LBUG_DELTA_OK"
    assert res["merged_program"] == 1

    with LadybugGraphEngine(lbug_path, buffer_pool_mb=64, max_num_threads=2, read_only=True) as eng:
        counts = eng.count_summary()
        assert counts["node:ProgramNode"] == 2


def test_cross_framework_bridge_and_rsync_excludes(tmp_path: pathlib.Path):
    ipc_dir = tmp_path / "ipc"
    mem_dir = tmp_path / "memory"
    (ipc_dir / "disassembled_v7" / "scallop").mkdir(parents=True)
    (ipc_dir / "disassembled_v7" / "scallop" / "obligation.move").write_text("module scallop::obligation {}", encoding="utf-8")
    (ipc_dir / "movescanner_irs").mkdir(parents=True)
    (ipc_dir / "movescanner_irs" / "scallop.json").write_text("{}", encoding="utf-8")
    (ipc_dir / "skry_movescanner_gate_status.json").write_text(
        json.dumps({"skry_status": "OK", "movescanner_status": "OK"}), encoding="utf-8"
    )
    (ipc_dir / "knowdit_facts.json").write_text(
        json.dumps([{"protocol": "scallop", "module": "obligation", "function": "revela_surface"}]), encoding="utf-8"
    )
    (ipc_dir / "leontief_atlas_priors.json").write_text(
        json.dumps({"priors": {"scallop::obligation::revela_surface": 0.85}}), encoding="utf-8"
    )
    mem_dir.mkdir(parents=True)
    with LadybugGraphEngine(mem_dir / "ladybug_cpg_v27.lbug", buffer_pool_mb=64, max_num_threads=2):
        pass

    bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
    _create_bus_db(bus_path, [], [])

    status = run_cross_framework_bridge(
        node_id="vm2",
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        max_enqueue=5,
    )
    assert status["status"] == "OK"
    assert status["defensive_only"] is True
    assert status["mainnet_tx_count"] == 0
    assert status["ladybug_status"] == "MERGED_OK"
    assert status["ladybug_merged_nodes"] == 1
    assert status["candidates_enqueued_pending"] == 1
    assert status["candidates_requeued_pending"] == 0
    assert status["candidates_deduped_existing"] == 0
    assert status["frameworks"]["revela_modules_scanned"] == 1
    assert status["frameworks"]["knowdit_facts_count"] == 1
    assert status["top_candidates"][0]["family_count"] == 2
    assert status["top_candidates"][0]["e1_prior_clamped"] <= 0.20
    assert "certora_cvlm" in status["frameworks"]
    assert (ipc_dir / "cross_framework_bridge_status.json").is_file()
    assert (ipc_dir / "peer" / "ladybug_delta.vm2.jsonl").is_file()

    # Protected DB rsync excludes must guard every active graph/DB family
    for required in (
        "*.lbug*",
        "lbug_l2_w1_w10.arrow*",
        "kuzu_l2_w1_w10.arrow*",
        "*.duckdb*",
        "shadow_ipc_bus.sqlite3*",
        "helix_graph_vector.sqlite3*",
        "asi_arch_memory.db*",
        "kuzu_cpg.db*",
        "kuzu_db*",
        ".locks/",
    ):
        assert required in PROTECTED_DB_RSYNC_EXCLUDES


def _xfw_identity(module: str) -> tuple[str, str, str]:
    key = f"scallop::{module}::revela_surface"
    digest = hashlib.sha256(f"{key}:341905794".encode("utf-8")).hexdigest()[:16]
    job_id = f"XFW-vm2-scallop-{module}-revela_surface-{digest[:8]}"
    return key, digest, job_id


def _xfw_row(
    module: str,
    status: str,
    evidence_tier: str,
    *,
    created_at_ms: int = 1000,
    updated_at_ms: int = 1000,
    patched_control_executed: int = 0,
    patched_control: str = "ERROR",
) -> tuple:
    _, digest, job_id = _xfw_identity(module)
    return (
        job_id,
        "XFW_MULTI_1",
        "scallop",
        module,
        "revela_surface",
        digest,
        341905794,
        "Revela",
        "revela_bytecode",
        "legacy-secondary",
        "legacy-family",
        7,
        1,
        status,
        patched_control_executed,
        patched_control,
        evidence_tier,
        12.5,
        3.25,
        0.61,
        "legacy-signoff",
        created_at_ms,
        updated_at_ms,
    )


def _queue_rows_by_job(path: pathlib.Path) -> dict[str, dict]:
    con = sqlite3.connect(str(path))
    try:
        cur = con.execute("SELECT * FROM ipc_validation_queue")
        names = [item[0] for item in cur.description]
        return {row[names.index("job_id")]: dict(zip(names, row)) for row in cur.fetchall()}
    finally:
        con.close()


def test_cross_framework_bridge_requeues_legacy_terminal_exactly_once(tmp_path: pathlib.Path):
    ipc_dir = tmp_path / "ipc"
    mem_dir = tmp_path / "memory"
    target_dir = ipc_dir / "disassembled_v7" / "scallop"
    target_dir.mkdir(parents=True)
    mem_dir.mkdir(parents=True)

    eligible = {
        "unproven": "UNPROVEN",
        "falsified": "FALSIFIED",
        "timeout": "TIMEOUT",
        "unavailable": "TOOL_UNAVAILABLE",
    }
    protected = ("verified", "claimed", "pending", "terminalupdated", "patched", "claimedterminal")
    modules = [*eligible, *protected, "fresh"]
    for module in modules:
        (target_dir / f"{module}.move").write_text(
            f"module scallop::{module} {{}}",
            encoding="utf-8",
        )

    rows = [
        *[_xfw_row(module, status, "NONE") for module, status in eligible.items()],
        _xfw_row(
            "verified",
            "VERIFIED_E2",
            "E2",
            updated_at_ms=2000,
            patched_control_executed=1,
            patched_control="ZERO_LOSS_PASS",
        ),
        _xfw_row("claimed", "CLAIMED", "E1"),
        _xfw_row("pending", "PENDING", "E1", patched_control="NOT_RUN"),
        _xfw_row("terminalupdated", "UNPROVEN", "NONE", updated_at_ms=2000),
        _xfw_row(
            "patched",
            "UNPROVEN",
            "NONE",
            patched_control_executed=1,
            patched_control="ZERO_LOSS_PASS",
        ),
        _xfw_row("claimedterminal", "UNPROVEN", "NONE"),
    ]
    bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
    _create_bus_db(bus_path, rows, [])
    con = sqlite3.connect(str(bus_path))
    con.execute(
        "UPDATE ipc_validation_queue SET claimed_by = ? WHERE job_id = ?",
        ("worker-active", _xfw_identity("claimed")[2]),
    )
    con.execute(
        "UPDATE ipc_validation_queue SET claimed_by = ? WHERE job_id = ?",
        ("worker-terminal", _xfw_identity("claimedterminal")[2]),
    )
    con.commit()
    con.close()
    before = _queue_rows_by_job(bus_path)

    first = run_cross_framework_bridge(
        node_id="vm2",
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        max_enqueue=12,
    )
    assert first["candidates_ranked"] == len(modules)
    assert first["candidates_enqueued_pending"] == 1
    assert first["candidates_requeued_pending"] == len(eligible)
    assert first["candidates_deduped_existing"] == len(modules) - 1

    after_first = _queue_rows_by_job(bus_path)
    immutable_fields = (
        "property_id",
        "package_digest",
        "secondary_tool",
        "secondary_family",
        "witness_families_mask",
        "non_vacuous_verified",
        "patched_control_executed",
        "patched_control",
        "net_delta_usd",
        "patched_profit_usd",
        "bayes_confidence",
        "verifier_signoff",
        "claimed_by",
        "lease_until_ms",
        "created_at_ms",
    )
    for module in eligible:
        job_id = _xfw_identity(module)[2]
        row = after_first[job_id]
        assert row["status"] == "PENDING"
        assert row["evidence_tier"] == "E1"
        assert row["created_at_ms"] == 1000
        assert row["updated_at_ms"] > 1000
        for field in immutable_fields:
            assert row[field] == before[job_id][field]

    for module in protected:
        job_id = _xfw_identity(module)[2]
        assert after_first[job_id] == before[job_id]

    fresh = after_first[_xfw_identity("fresh")[2]]
    assert fresh["status"] == "PENDING"
    assert fresh["evidence_tier"] == "E1"
    assert fresh["created_at_ms"] == fresh["updated_at_ms"]

    # Simulate a consumer finishing each requeued row in its original terminal
    # state with a later timestamp. The unchanged generation must not requeue again.
    con = sqlite3.connect(str(bus_path))
    for module, terminal_status in eligible.items():
        con.execute(
            "UPDATE ipc_validation_queue SET status = ?, evidence_tier = 'NONE', updated_at_ms = ? WHERE job_id = ?",
            (terminal_status, 9000, _xfw_identity(module)[2]),
        )
    con.commit()
    con.close()

    second = run_cross_framework_bridge(
        node_id="vm2",
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        max_enqueue=12,
    )
    assert second["candidates_enqueued_pending"] == 0
    assert second["candidates_requeued_pending"] == 0
    assert second["candidates_deduped_existing"] == len(modules)

    after_second = _queue_rows_by_job(bus_path)
    for module, terminal_status in eligible.items():
        row = after_second[_xfw_identity(module)[2]]
        assert row["status"] == terminal_status
        assert row["evidence_tier"] == "NONE"
        assert row["updated_at_ms"] == 9000
    for module in protected:
        job_id = _xfw_identity(module)[2]
        assert after_second[job_id] == before[job_id]
    assert after_second[_xfw_identity("fresh")[2]] == fresh
