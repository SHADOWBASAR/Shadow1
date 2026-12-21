"""PKG-133 unit tests for scripts/ops/movy_full_subcommand_pipeline.py."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from scripts.ops import movy_full_subcommand_pipeline as pipe


def test_is_valid_movy_json_seed_rejects_bcs_and_accepts_move_fuzz_json(tmp_path: Path) -> None:
    bcs = tmp_path / "smt_vm2_deepbook_3ba8.bcs"
    bcs.write_bytes(b"\x01\x02\x03\x04not_json_binary_bcs_payload")
    assert pipe.is_valid_movy_json_seed(bcs) is False

    meta = tmp_path / ".1.json_3.metadata"
    meta.write_text('{"sequence":{"inputs":[]}}', encoding="utf-8")
    assert pipe.is_valid_movy_json_seed(meta) is False

    fuzz_meta = tmp_path / "fuzz_meta.json"
    fuzz_meta.write_text('{"sequence":{"inputs":[]}}', encoding="utf-8")
    assert pipe.is_valid_movy_json_seed(fuzz_meta) is False

    good = tmp_path / "1.json"
    good.write_text(
        json.dumps({"sequence": {"inputs": [], "commands": []}, "display": "pool::swap"}),
        encoding="utf-8",
    )
    assert pipe.is_valid_movy_json_seed(good) is True


def test_discover_real_json_seed_prefers_json_over_bcs_and_resolves_env(tmp_path: Path) -> None:
    runs = tmp_path / "movy_runs"
    qdir = runs / "aftermath" / "output_latest" / "queue"
    cdir = runs / "aftermath" / "output_latest" / "corpus"
    qdir.mkdir(parents=True)
    cdir.mkdir(parents=True)
    (cdir / "smt_vm2_seed.bcs").write_bytes(b"\xde\xad\xbe\xef" * 10)
    seed_file = qdir / "7.json"
    seed_file.write_text(json.dumps({"sequence": {"inputs": [], "commands": []}}), encoding="utf-8")
    env_bin = runs / "aftermath" / "output_latest" / "env.bin"
    env_bin.write_bytes(b"ENVBIN")

    found_seed, found_env, target = pipe.discover_real_json_seed_and_env(runs, tmp_path / "missing.bin")
    assert found_seed == seed_file
    assert found_env == env_bin
    assert target == "aftermath"


def test_fuzz_one_uses_numeric_seed_and_all_subcommand_builders_match_cli_contract(tmp_path: Path) -> None:
    fo = pipe.build_subcommand_args_fuzz_one(
        "/usr/local/bin/movy", "http://127.0.0.1:9002", 341905794, 1302, 1793923544619, ["0xdee9"], 1337
    )
    seed_idx = fo.index("--seed") + 1
    assert fo[seed_idx].isdigit(), "movy sui fuzz-one --seed MUST be numeric u64"
    assert "--graphql-deployment" not in fo

    eri = pipe.build_subcommand_args_export_repo_info(
        "/usr/local/bin/movy", tmp_path / "cetus_clmm", tmp_path / "movy_analysis.sqlite3"
    )
    assert eri[:3] == ["/usr/local/bin/movy", "analysis", "export-repo-info"]
    assert any(a.startswith("sqlite://") and a.endswith("?mode=rwc") for a in eri)

    st = pipe.build_subcommand_args_sui_test(
        "/usr/local/bin/movy",
        "http://127.0.0.1:9002",
        341905794,
        1302,
        1793923544619,
        ["0xdee9"],
        42,
        tmp_path / "report.json",
    )
    assert "--machine-output" in st and "--lcov" not in st and "--typed-bug-abort" not in st

    bd = pipe.build_subcommand_args_build_deploy(
        "/usr/local/bin/movy", 341905794, 1302, 1793923544619, ["0xdee9"], 42
    )
    assert bd[:3] == ["/usr/local/bin/movy", "sui", "build-deploy"]
    assert "-r" not in bd and "--rpc" not in bd and "--lcov" not in bd

    tt = pipe.build_subcommand_args_trace_tx("/usr/local/bin/movy", "5kTestDigest123")
    assert tt == ["/usr/local/bin/movy", "sui", "trace-tx", "-t", "5kTestDigest123", "--sequence", "--trace"]


def test_static_analysis_filter_enqueues_non_benign_and_skips_lint_noise(tmp_path: Path) -> None:
    sa_json = tmp_path / "static_analysis.json"
    sa_json.write_text(
        json.dumps(
            [
                {
                    "oracle": "StaticUncheckedReturn",
                    "severity": "Minor",
                    "extra": {
                        "module": "0x1eab::acl",
                        "function": "remove_member",
                        "callee": "remove",
                        "message": "Return value dropped",
                    },
                },
                {
                    "oracle": "StaticUncheckedReturn",
                    "severity": "Medium",
                    "extra": {
                        "module": "0x1eab::string_tools",
                        "function": "u64_to_string",
                        "message": "string format",
                    },
                },
                {
                    "oracle": "FlashLoanMissingRepayCheck",
                    "severity": "High",
                    "extra": {
                        "module": "0xefe8::borrow",
                        "function": "borrow_flash_loan",
                        "message": "Flash loan receipt can be bypassed across pools",
                    },
                },
            ]
        ),
        encoding="utf-8",
    )

    total, actionable = pipe.parse_and_classify_static_findings(sa_json, "scallop_protocol")
    assert total == 3
    assert len(actionable) == 1
    assert actionable[0]["oracle"] == "FlashLoanMissingRepayCheck"

    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(str(bus))
    con.execute(
        """
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT UNIQUE NOT NULL,
            property_id TEXT NOT NULL,
            target_protocol TEXT NOT NULL,
            target_module TEXT NOT NULL,
            target_function TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            checkpoint INTEGER NOT NULL,
            primary_tool TEXT NOT NULL,
            primary_family TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('PENDING','CLAIMED','VERIFIED_E2','UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE')),
            evidence_tier TEXT NOT NULL DEFAULT 'E1' CHECK(evidence_tier IN ('E1','E2','E3','NONE')),
            created_at_ms INTEGER NOT NULL,
            updated_at_ms INTEGER NOT NULL
        ) STRICT
        """
    )
    con.commit()
    con.close()

    enq1 = pipe.enqueue_movy_static_findings_to_bus(bus, actionable)
    enq2 = pipe.enqueue_movy_static_findings_to_bus(bus, actionable)
    assert enq1 == 1
    assert enq2 == 0  # idempotent INSERT OR IGNORE

    facts = tmp_path / "static_kuzu_facts.jsonl"
    added1 = pipe.append_movy_static_kuzu_facts(facts, actionable)
    added2 = pipe.append_movy_static_kuzu_facts(facts, actionable)
    assert added1 == 1
    assert added2 == 0
    assert len(facts.read_text(encoding="utf-8").splitlines()) == 1


def test_parse_fuzz_one_summary_private_lock_and_export_package_order(tmp_path: Path) -> None:
    parsed = pipe.parse_fuzz_one_summary(
        "full_call_trace\nsummary: total=144 ok=3 oracle_crash=0 execution_failure=43 sequence_build_failure=98\n",
        "The application panicked",
    )
    assert parsed == {
        "total": 144,
        "ok": 3,
        "oracle_crash": 0,
        "execution_failure": 43,
        "sequence_build_failure": 98,
    }
    assert pipe.parse_fuzz_one_summary("no summary here", "") is None

    lock_path = pipe._resolve_private_lock_path(tmp_path / "ipc", "vm1_dynamic")
    assert lock_path.parent.name == ".locks"
    assert "/tmp/" not in lock_path.as_posix()

    repo = tmp_path / "repo"
    libs_math = repo / "external_frameworks" / "sui-lending-protocol" / "contracts" / "libs" / "math"
    targets_after = tmp_path / "targets" / "aftermath"
    libs_math.mkdir(parents=True)
    targets_after.mkdir(parents=True)
    (libs_math / "Move.toml").write_text("[package]\nname='math'\n", encoding="utf-8")
    (targets_after / "Move.toml").write_text("[package]\nname='aftermath'\n", encoding="utf-8")
    ordered = pipe.discover_compilable_export_packages(repo, tmp_path / "targets")
    assert ordered[0] == libs_math
    assert ordered[-1] == targets_after
