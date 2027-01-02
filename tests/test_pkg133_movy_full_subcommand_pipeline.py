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
    assert not lock_path.as_posix().startswith("/tmp/")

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


def _export_test_args(tmp_path: Path):
    return pipe.parse_args(
        [
            "--role",
            "vm2_analysis",
            "--ipc-dir",
            str(tmp_path / "ipc"),
            "--runs-dir",
            str(tmp_path / "runs"),
            "--targets-root",
            str(tmp_path / "targets"),
            "--memory-dir",
            str(tmp_path / "memory"),
            "--batch-size",
            "2",
        ]
    )


def _export_db_path_from_cmd(cmd: list[str]) -> Path:
    url = cmd[cmd.index("--database-url") + 1]
    assert url.startswith("sqlite://") and url.endswith("?mode=rwc")
    return Path(url.removeprefix("sqlite://").removesuffix("?mode=rwc"))


def _successful_command_result(cmd: list[str]) -> dict[str, object]:
    return {"cmd": cmd, "rc": 0, "duration_s": 0.01, "stdout_tail": "", "stderr_tail": ""}


def test_export_repo_info_isolates_multiple_packages_and_is_idempotent(
    tmp_path: Path, monkeypatch
) -> None:
    packages = [tmp_path / "packages" / "alpha", tmp_path / "packages" / "beta"]
    for package in packages:
        package.mkdir(parents=True)
    memory_dir = tmp_path / "memory"
    memory_dir.mkdir()
    legacy_db = memory_dir / "movy_analysis.sqlite3"
    legacy_sentinels = {
        suffix: f"legacy sqlite sentinel {suffix}".encode() for suffix in ("", "-wal", "-shm")
    }
    for suffix, payload in legacy_sentinels.items():
        Path(f"{legacy_db}{suffix}").write_bytes(payload)

    calls: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], timeout_s: int):
        calls.append(cmd)
        if cmd[1:3] == ["analysis", "export-repo-info"]:
            db_path = _export_db_path_from_cmd(cmd)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            package = Path(cmd[cmd.index("--package") + 1]).name
            with sqlite3.connect(db_path) as con:
                con.execute("CREATE TABLE exported_package (name TEXT)")
                con.execute("INSERT INTO exported_package VALUES (?)", (package,))
        return _successful_command_result(cmd)

    monkeypatch.setattr(pipe, "discover_compilable_export_packages", lambda *_: packages)
    monkeypatch.setattr(pipe, "_run_cmd", fake_run_cmd)
    args = _export_test_args(tmp_path)

    first = pipe.run_cycle(args)["subcommands"]["analysis_export_repo_info"]
    export_calls = [cmd for cmd in calls if cmd[1:3] == ["analysis", "export-repo-info"]]
    assert len(export_calls) == 2
    assert [Path(cmd[cmd.index("--package") + 1]) for cmd in export_calls] == packages
    db_paths = [_export_db_path_from_cmd(cmd) for cmd in export_calls]
    assert db_paths == [pipe.export_repo_info_db_path(memory_dir, package) for package in packages]
    assert len(set(db_paths)) == 2
    assert legacy_db not in db_paths
    assert all(path.parent == memory_dir / "movy_analysis" for path in db_paths)
    assert [run["rc"] for run in first["runs"]] == [0, 0]
    assert [run["status"] for run in first["runs"]] == ["OK", "OK"]
    assert first["db_paths"] == [str(path) for path in db_paths]
    assert [run["db_table_counts"] for run in first["runs"]] == [
        {"exported_package": 1},
        {"exported_package": 1},
    ]
    for path, package in zip(db_paths, packages):
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as con:
            assert con.execute("SELECT name FROM exported_package").fetchall() == [(package.name,)]
    for suffix, payload in legacy_sentinels.items():
        assert Path(f"{legacy_db}{suffix}").read_bytes() == payload

    exported_before = {path: path.read_bytes() for path in db_paths}
    second = pipe.run_cycle(args)["subcommands"]["analysis_export_repo_info"]
    assert len([cmd for cmd in calls if cmd[1:3] == ["analysis", "export-repo-info"]]) == 2
    assert [run["status"] for run in second["runs"]] == ["SKIPPED_EXISTING", "SKIPPED_EXISTING"]
    assert [run["rc"] for run in second["runs"]] == [None, None]
    assert all(run["invoked"] is False for run in second["runs"])
    assert {path: path.read_bytes() for path in db_paths} == exported_before
    for suffix, payload in legacy_sentinels.items():
        assert Path(f"{legacy_db}{suffix}").read_bytes() == payload


def test_export_repo_info_creates_parent_with_fresh_memory_dir(tmp_path: Path, monkeypatch) -> None:
    package = tmp_path / "packages" / "alpha"
    package.mkdir(parents=True)
    memory_dir = tmp_path / "fresh-empty-memory"
    calls = []

    def fake_run_cmd(cmd: list[str], timeout_s: int):
        calls.append(cmd)
        if cmd[1:3] == ["analysis", "export-repo-info"]:
            db_path = _export_db_path_from_cmd(cmd)
            assert db_path.parent.is_dir(), "pipeline must create the export parent before invocation"
            with sqlite3.connect(db_path) as con:
                con.execute("CREATE TABLE exported_package (name TEXT)")
                con.execute("INSERT INTO exported_package VALUES ('alpha')")
        return _successful_command_result(cmd)

    monkeypatch.setattr(pipe, "discover_compilable_export_packages", lambda *_: [package])
    monkeypatch.setattr(pipe, "_run_cmd", fake_run_cmd)
    args = _export_test_args(tmp_path)
    args.memory_dir = str(memory_dir)
    result = pipe.run_cycle(args)["subcommands"]["analysis_export_repo_info"]

    assert result["runs"][0]["rc"] == 0
    assert result["runs"][0]["status"] == "OK"
    assert Path(result["runs"][0]["db_path"]).parent == memory_dir / "movy_analysis"
    assert len([cmd for cmd in calls if cmd[1:3] == ["analysis", "export-repo-info"]]) == 1


def test_export_repo_info_preserves_existing_db_and_orphan_sidecar(
    tmp_path: Path, monkeypatch
) -> None:
    packages = [tmp_path / "packages" / "alpha", tmp_path / "packages" / "beta"]
    for package in packages:
        package.mkdir(parents=True)
    memory_dir = tmp_path / "memory"
    existing_db = pipe.export_repo_info_db_path(memory_dir, packages[0])
    existing_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(existing_db) as con:
        con.execute("CREATE TABLE preserved (value TEXT)")
        con.execute("INSERT INTO preserved VALUES ('keep')")
    orphan_db = pipe.export_repo_info_db_path(memory_dir, packages[1])
    orphan_wal = Path(f"{orphan_db}-wal")
    orphan_wal.write_bytes(b"orphan wal sentinel: do not delete")
    before = {
        existing_db: existing_db.read_bytes(),
        orphan_wal: orphan_wal.read_bytes(),
    }

    calls: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], timeout_s: int):
        calls.append(cmd)
        return _successful_command_result(cmd)

    monkeypatch.setattr(pipe, "discover_compilable_export_packages", lambda *_: packages)
    monkeypatch.setattr(pipe, "_run_cmd", fake_run_cmd)
    result = pipe.run_cycle(_export_test_args(tmp_path))["subcommands"]["analysis_export_repo_info"]

    assert [cmd for cmd in calls if cmd[1:3] == ["analysis", "export-repo-info"]] == []
    assert [run["status"] for run in result["runs"]] == [
        "SKIPPED_EXISTING",
        "BLOCKED_EXISTING_SIDECAR",
    ]
    assert [run["rc"] for run in result["runs"]] == [None, None]
    assert result["runs"][1]["existing_files"] == [str(orphan_wal)]
    assert not orphan_db.exists()
    assert {path: path.read_bytes() for path in before} == before
    with sqlite3.connect(f"file:{existing_db}?mode=ro", uri=True) as con:
        assert con.execute("SELECT value FROM preserved").fetchall() == [("keep",)]


def test_cross_framework_bridge_discovers_per_package_dbs_presence_only(tmp_path: Path) -> None:
    from scripts.ops.cross_framework_orchestration_bridge import _collect_movy_and_bus

    memory_dir = tmp_path / "memory"
    export_dir = memory_dir / "movy_analysis"
    export_dir.mkdir(parents=True)
    canonical = memory_dir / "movy_analysis.sqlite3"
    alpha = export_dir / "alpha.sqlite3"
    beta = export_dir / "beta.sqlite3"
    for path in (canonical, alpha, beta):
        path.write_bytes(f"presence sentinel {path.name}".encode())
    Path(f"{export_dir / 'orphan.sqlite3'}-wal").write_bytes(b"wal must not be discovered")
    Path(f"{export_dir / 'orphan.sqlite3'}-shm").write_bytes(b"shm must not be discovered")
    (export_dir / "directory.sqlite3").mkdir()
    symlink = export_dir / "link.sqlite3"
    try:
        symlink.symlink_to(alpha)
    except OSError:
        symlink = None

    first = _collect_movy_and_bus(tmp_path / "ipc", memory_dir)
    expected = [str(path.resolve()) for path in (canonical, alpha, beta)]
    assert first["movy_analysis_db_present"] is True
    assert first["movy_analysis_db_paths"] == expected
    assert _collect_movy_and_bus(tmp_path / "ipc", memory_dir)["movy_analysis_db_paths"] == expected
    if symlink is not None:
        assert str(symlink.absolute()) not in first["movy_analysis_db_paths"]
        assert str(symlink) not in first["movy_analysis_db_paths"]
    for path in (canonical, alpha, beta):
        assert path.read_bytes() == f"presence sentinel {path.name}".encode()


def test_telemetry_discovers_per_package_dbs_without_reading_sqlite(
    tmp_path: Path, monkeypatch
) -> None:
    from scripts.monitoring import shadow_closed_loop_and_telemetry_engine as telemetry

    data_dir = tmp_path / "data"
    memory_dir = data_dir / "memory"
    export_dir = memory_dir / "movy_analysis"
    export_dir.mkdir(parents=True)
    canonical = data_dir / "movy_analysis.sqlite3"
    alpha = export_dir / "alpha.sqlite3"
    beta = export_dir / "beta.sqlite3"
    for path in (canonical, alpha, beta):
        path.write_bytes(f"telemetry presence {path.name}".encode())
    Path(f"{export_dir / 'orphan.sqlite3'}-wal").write_bytes(b"not a database")
    symlink = export_dir / "link.sqlite3"
    try:
        symlink.symlink_to(alpha)
    except OSError:
        symlink = None

    monkeypatch.setattr(telemetry, "DATA_DIR", str(data_dir))
    monkeypatch.setattr(telemetry, "MEMORY_DIR", str(memory_dir))
    monkeypatch.setattr(telemetry, "SQLITE_MOVY_ANALYSIS", str(canonical))
    monkeypatch.setattr(telemetry, "SQLITE_MOVY_ANALYSIS_PATHS", [])
    monkeypatch.setattr(telemetry, "METRICS_FILE", str(tmp_path / "metrics.prom"))
    monkeypatch.setattr(telemetry, "LIVE_STATE_FILE", str(tmp_path / "live_state.json"))

    discovered = telemetry._refresh_movy_analysis_db_paths()
    expected = [str(path.resolve()) for path in (canonical, alpha, beta)]
    assert discovered == expected
    assert telemetry.SQLITE_MOVY_ANALYSIS_PATHS == expected
    if symlink is not None:
        assert str(symlink) not in discovered

    monkeypatch.setitem(telemetry.GLOBAL_STATE, "movy_analysis_db_count", len(discovered))
    monkeypatch.setitem(telemetry.GLOBAL_STATE, "movy_analysis_db_paths", discovered)
    rendered = telemetry.write_prometheus_metrics()
    assert "movy_analysis_db_count 3" in rendered
    live_state = json.loads((tmp_path / "live_state.json").read_text(encoding="utf-8"))
    assert live_state["movy_analysis_db_paths"] == expected
    for path in (canonical, alpha, beta):
        assert path.read_bytes() == f"telemetry presence {path.name}".encode()


# --- PKG-173: public vs local-fork RPC split ------------------------------------


def test_pkg173_rpc_split_defaults_without_env(monkeypatch) -> None:
    monkeypatch.delenv("MOVY_SUI_RPC_URL", raising=False)
    monkeypatch.delenv("MOVY_PUBLIC_SUI_RPC_URL", raising=False)
    args = pipe.parse_args(["--role", "all"])
    assert args.rpc == "http://127.0.0.1:9002"
    assert args.public_rpc == "https://fullnode.mainnet.sui.io"


def test_pkg173_env_overrides_builtin_defaults(monkeypatch) -> None:
    monkeypatch.setenv("MOVY_SUI_RPC_URL", "http://127.0.0.1:9010")
    monkeypatch.setenv("MOVY_PUBLIC_SUI_RPC_URL", "https://public.example.invalid")
    args = pipe.parse_args(["--role", "all"])
    assert args.rpc == "http://127.0.0.1:9010"
    assert args.public_rpc == "https://public.example.invalid"


def test_pkg173_explicit_flags_beat_env(monkeypatch) -> None:
    monkeypatch.setenv("MOVY_SUI_RPC_URL", "http://127.0.0.1:9010")
    monkeypatch.setenv("MOVY_PUBLIC_SUI_RPC_URL", "https://public.example.invalid")
    args = pipe.parse_args(
        [
            "--role",
            "all",
            "--rpc",
            "http://127.0.0.1:9999",
            "--public-rpc",
            "https://flag.example.invalid",
        ]
    )
    assert args.rpc == "http://127.0.0.1:9999"
    assert args.public_rpc == "https://flag.example.invalid"


def test_pkg173_subcommand_routing_kinds() -> None:
    public, fork = "https://public.example.invalid", "http://127.0.0.1:9002"
    for sub in (
        "sui_test",
        "sui_static_analysis",
        "analysis_export_repo_info",
        "analysis_call_graph",
        "analysis_type_graph",
        "sui_trace_tx",
    ):
        assert pipe.resolve_subcommand_rpc(sub, public, fork) == public
    for sub in ("sui_fuzz", "sui_fuzz_one", "sui_replay_seed", "sui_build_deploy"):
        assert pipe.resolve_subcommand_rpc(sub, public, fork) == fork
    import pytest

    with pytest.raises(ValueError):
        pipe.resolve_subcommand_rpc("sui_unknown_command", public, fork)


def test_pkg173_run_cycle_routes_public_reads_and_fork_execution(monkeypatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], timeout_s: int):
        calls.append(cmd)
        return {"cmd": cmd, "rc": 0, "duration_s": 0.0, "stdout_tail": "", "stderr_tail": ""}

    monkeypatch.setattr(pipe, "_run_cmd", fake_run_cmd)
    monkeypatch.setattr(pipe, "discover_compilable_export_packages", lambda *_: [])
    monkeypatch.setattr(pipe, "discover_real_json_seed_and_env", lambda *_: (None, None, ""))
    monkeypatch.setattr(pipe, "_discover_tx_digest", lambda *_: None)

    args = pipe.parse_args(
        [
            "--role",
            "all",
            "--ipc-dir",
            str(tmp_path / "ipc"),
            "--runs-dir",
            str(tmp_path / "runs"),
            "--targets-root",
            str(tmp_path / "targets"),
            "--memory-dir",
            str(tmp_path / "memory"),
            "--public-rpc",
            "https://pub.example.invalid",
            "--rpc",
            "http://127.0.0.1:9002",
        ]
    )
    pipe.run_cycle(args)

    def rpc_of(cmd: list[str]) -> str:
        return cmd[cmd.index("-r") + 1]

    test_cmd = next(c for c in calls if c[1:3] == ["sui", "test"])
    assert rpc_of(test_cmd) == "https://pub.example.invalid"
    sa_cmds = [c for c in calls if c[1:3] == ["sui", "static-analysis"]]
    assert sa_cmds and all(rpc_of(c) == "https://pub.example.invalid" for c in sa_cmds)
    fo_cmd = next(c for c in calls if c[1:3] == ["sui", "fuzz-one"])
    assert rpc_of(fo_cmd) == "http://127.0.0.1:9002"
