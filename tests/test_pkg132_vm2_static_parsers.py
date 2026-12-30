from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "ops"))
import vm2_static_decompile_loop as loop  # noqa: E402


def _create_queue_db(db_path: Path) -> None:
    con = sqlite3.connect(str(db_path))
    con.execute(
        """
        CREATE TABLE ipc_validation_queue (
            queue_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id                   TEXT NOT NULL UNIQUE,
            property_id              TEXT NOT NULL,
            target_protocol          TEXT NOT NULL,
            target_module            TEXT NOT NULL,
            target_function          TEXT NOT NULL,
            package_digest           TEXT NOT NULL,
            checkpoint               INTEGER NOT NULL,
            primary_tool             TEXT NOT NULL,
            primary_family           TEXT NOT NULL,
            secondary_tool           TEXT,
            secondary_family         TEXT,
            witness_families_mask    INTEGER NOT NULL DEFAULT 0,
            non_vacuous_verified     INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1)),
            bcs_tx_v1                BLOB,
            type_tags_bcs            BLOB,
            patched_control_tx_bcs   BLOB,
            status                   TEXT NOT NULL CHECK (status IN ('PENDING','CLAIMED','VERIFIED_E2','VERIFIED_E3','UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE')),
            patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
            patched_control          TEXT NOT NULL DEFAULT 'NOT_RUN' CHECK (patched_control IN ('NOT_RUN','ZERO_LOSS_PASS','REPRODUCED_FP','ERROR')),
            evidence_tier            TEXT NOT NULL DEFAULT 'E1' CHECK (evidence_tier IN ('E1','E2','E3','NONE')),
            net_delta_usd            REAL NOT NULL DEFAULT 0.0,
            patched_profit_usd       REAL,
            bayes_confidence         REAL NOT NULL DEFAULT 0.0,
            verifier_signoff         INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
            claimed_by               TEXT,
            lease_until_ms           INTEGER,
            created_at_ms            INTEGER NOT NULL,
            updated_at_ms            INTEGER NOT NULL,
            CHECK (status NOT IN ('UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE') OR evidence_tier = 'NONE'),
            CHECK (status != 'FALSIFIED' OR (patched_control_executed = 1 AND patched_control = 'REPRODUCED_FP')),
            CHECK (status != 'VERIFIED_E2' OR evidence_tier = 'E2'),
            CHECK (status != 'VERIFIED_E3' OR evidence_tier = 'E3')
        ) STRICT
        """
    )
    con.commit()
    con.close()


def test_parse_skry_violations_with_ast_preamble_and_rc1() -> None:
    preamble = (
        "\n=== AST for /srv/shadow/ref/move_targets/suilend/revela_decompiled/cell.move ===\n"
        "source_file [0:699] 'module 0x1::cell { struct Cell<T0> {} }'\n"
        "  module_body [10:60] '{\\n}'\n"
    )
    payload = json.dumps(
        {
            "violations": [
                {
                    "rule": "generic-type-mismatch",
                    "severity": "high",
                    "function": "lending_market::borrow",
                    "location": {"file": "/tmp/lending_market.move", "line": 42, "column": 5},
                },
                {
                    "rule": "unused-arg",
                    "severity": "low",
                    "function": "cell::new",
                    "location": {"file": "/tmp/cell.move", "line": 7, "column": 1},
                },
            ],
            "total": 2,
        }
    )
    items = loop.parse_skry_json_output(preamble + payload + "\n")
    assert len(items) == 2
    assert items[0]["rule"] == "generic-type-mismatch"
    assert items[1]["rule"] == "unused-arg"


@pytest.mark.parametrize("key", ["violations", "findings", "results", "issues", "diagnostics"])
def test_parse_skry_all_dict_schemas(key: str) -> None:
    raw = json.dumps({key: [{"rule": f"r_{key}", "severity": "high", "function": "m::f"}]})
    items = loop.parse_skry_json_output(raw)
    assert len(items) == 1
    assert items[0]["rule"] == f"r_{key}"


def test_parse_skry_top_level_list() -> None:
    raw = "WARN: noisy log line\n" + json.dumps([{"rule": "oracle-stale", "severity": "critical"}])
    items = loop.parse_skry_json_output(raw)
    assert len(items) == 1
    assert items[0]["rule"] == "oracle-stale"


def test_run_skry_target_scans_sources_and_revela_on_rc1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tdir = tmp_path / "suilend"
    (tdir / "sources").mkdir(parents=True)
    (tdir / "sources" / "a.move").write_text("module 0x1::a {}", encoding="utf-8")
    ipc_rev = tmp_path / "ipc_revela"
    (ipc_rev / "suilend").mkdir(parents=True)
    (ipc_rev / "suilend" / "b.move").write_text("module 0x1::b {}", encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run_safe(cmd: list[str], timeout: int = 45, env=None, cwd=None):
        calls.append(cmd)
        target = cmd[1]
        if "sources" in target:
            out = "AST [0:1] { }\n" + json.dumps({"violations": [{"rule": "oracle-stale", "severity": "high", "function": "a::price"}], "total": 1})
        else:
            out = json.dumps({"violations": [{"rule": "unchecked-math", "severity": "critical", "function": "b::swap"}], "total": 1})
        return {"rc": 1, "stdout": out, "stderr": "", "out_len": len(out), "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    res = loop.run_skry_target(tdir, ipc_revela_root=ipc_rev)
    assert len(calls) == 2
    assert res["rc"] == 1
    assert len(res["findings"]) == 2
    assert {f["source_dir"] for f in res["findings"]} == {"sources", "revela_decompiled"}


def test_inspect_mv_header_and_disasm_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tdir = tmp_path / "cetus_clmm"
    bc = tdir / "bytecode_modules"
    bc.mkdir(parents=True)
    mv_v7 = bc / "acl.mv"
    mv_v7.write_bytes(b"\xa1\x1c\xeb\x0b\x07\x00\x00\x05" + b"\x00" * 32)
    valid, ver = loop.inspect_mv_header(mv_v7)
    assert valid is True
    assert ver == 7

    bad_mv = bc / "bad.mv"
    bad_mv.write_bytes(b"\xde\xad\xbe\xef\x00\x00\x00\x00")
    assert loop.inspect_mv_header(bad_mv) == (False, -1)

    asm_text = "// Move bytecode v7\nmodule 0x1.acl {\n  public new(): u64 { B0: 0: Ret }\n}\n"

    def fake_disassemble(mv_path: Path, timeout: int = 20):
        return {"ok": True, "rc": 0, "stdout": asm_text, "version": 7, "err": ""}

    monkeypatch.setattr(loop, "disassemble_standalone_mv", fake_disassemble)
    ipc_rev = tmp_path / "ipc_rev"
    ipc_dis = tmp_path / "ipc_dis"
    dec = loop.decompile_target_mvs(tdir, ipc_revela_root=ipc_rev, ipc_disasm_root=ipc_dis)
    assert dec["disasm_v7"] == 1
    assert dec["invalid_magic"] == 1
    assert (ipc_dis / "cetus_clmm" / "acl.mv.asm").exists()
    assert loop.is_valid_disasm_text("Unable to find module or script with name 'acl'") is False


def test_enqueue_high_findings_sqlite_check_compliant(tmp_path: Path) -> None:
    db_path = tmp_path / "ipc.sqlite3"
    _create_queue_db(db_path)
    items = [
        {"rule": "oracle-stale", "severity": "HIGH", "module": "oracles", "function": "get_price"},
        {"rule": "unused-arg", "severity": "LOW", "module": "cell", "function": "new"},
        {"rule": "W2_VERSION_SKEW", "severity": "MEDIUM", "module": "pool", "function": "swap"},
    ]
    n1 = loop.enqueue_high_findings("suilend", items, "Skry", db_path=db_path)
    n2 = loop.enqueue_high_findings("suilend", items, "Skry", db_path=db_path)
    assert n1 == 2
    assert n2 == 0
    con = sqlite3.connect(str(db_path))
    rows = con.execute("SELECT job_id, status, evidence_tier, patched_control, primary_tool FROM ipc_validation_queue").fetchall()
    con.close()
    assert len(rows) == 2
    assert all(r[1] == "PENDING" and r[2] == "E1" and r[3] == "NOT_RUN" and r[4] == "Skry" for r in rows)


def test_write_static_kuzu_facts_dedup_and_no_arrow_writer(tmp_path: Path) -> None:
    facts_path = tmp_path / "static_kuzu_facts.jsonl"
    recs1 = loop.write_static_kuzu_facts(
        "suilend",
        [{"rule": "oracle-stale", "severity": "HIGH", "module": "oracles", "function": "get_price"}],
        {"graph_nodes": 12, "graph_edges": 34},
        [{"module": "pool", "function": "swap"}],
        facts_path=facts_path,
    )
    assert len(recs1) == 3
    assert loop.count_skry_edges(recs1) == 1

    # Re-writing same fact plus one new protocol fact appends & deduplicates atomically
    recs2 = loop.write_static_kuzu_facts(
        "bluefin",
        [{"rule": "generic-type-mismatch", "severity": "CRITICAL", "module": "pool", "function": "swap"}],
        {"graph_nodes": 5, "graph_edges": 10},
        [],
        facts_path=facts_path,
    )
    assert len(recs2) == 5
    assert loop.count_skry_edges(recs2) == 2

    lines = [ln for ln in facts_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 5
    # WP-7 single-writer discipline: this worker must not write kuzu_l2_w1_w10.arrow directly
    assert not hasattr(loop, "merge_static_facts_into_arrow")
    assert not hasattr(loop, "KUZU_L2_ARROW_PATH")
