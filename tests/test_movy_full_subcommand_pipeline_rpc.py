"""Offline contracts for Movy pipeline RPC routing and fixed trace-tx GraphQL.

All subprocesses are replaced by a recording double. Tests write only beneath
tmp_path and never contact public RPC, a local fork, or a production store.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

pipe = importlib.import_module("scripts.ops.movy_full_subcommand_pipeline")
REPO_ROOT = Path(pipe.__file__).resolve().parents[2]
PUBLIC = "https://public.example.invalid"
FORK = "http://127.0.0.1:9010"


def test_trace_tx_is_fixed_graphql_in_the_transport_map() -> None:
    assert pipe.SUBCOMMAND_RPC_KIND == {
        "sui_test": "PUBLIC",
        "sui_static_analysis": "PUBLIC",
        "analysis_export_repo_info": "PUBLIC",
        "analysis_call_graph": "PUBLIC",
        "analysis_type_graph": "PUBLIC",
        "sui_trace_tx": "GRAPHQL_FIXED",
        "sui_fuzz": "FORK",
        "sui_fuzz_one": "FORK",
        "sui_replay_seed": "FORK",
        "sui_build_deploy": "FORK",
    }
    with pytest.raises(ValueError, match="unknown movy subcommand"):
        pipe.resolve_subcommand_rpc("sui_unknown_command", PUBLIC, FORK)


def test_other_rpc_subcommand_resolution_is_unchanged() -> None:
    for subcommand in (
        "sui_test",
        "sui_static_analysis",
        "analysis_export_repo_info",
        "analysis_call_graph",
        "analysis_type_graph",
    ):
        assert pipe.resolve_subcommand_rpc(subcommand, PUBLIC, FORK) == PUBLIC
    for subcommand in (
        "sui_fuzz",
        "sui_fuzz_one",
        "sui_replay_seed",
        "sui_build_deploy",
    ):
        assert pipe.resolve_subcommand_rpc(subcommand, PUBLIC, FORK) == FORK


def test_rpc_defaults_and_environment_priority_are_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MOVY_SUI_RPC_URL", raising=False)
    monkeypatch.delenv("MOVY_PUBLIC_SUI_RPC_URL", raising=False)
    defaults = pipe.parse_args(["--role", "all"])
    assert defaults.rpc == pipe.DEFAULT_FORK_RPC
    assert defaults.public_rpc == pipe.DEFAULT_PUBLIC_RPC

    monkeypatch.setenv("MOVY_SUI_RPC_URL", FORK)
    monkeypatch.setenv("MOVY_PUBLIC_SUI_RPC_URL", PUBLIC)
    from_env = pipe.parse_args(["--role", "all"])
    assert from_env.rpc == FORK
    assert from_env.public_rpc == PUBLIC

    from_flags = pipe.parse_args(
        [
            "--role",
            "all",
            "--rpc",
            "http://127.0.0.1:9999",
            "--public-rpc",
            "https://flag.example.invalid",
        ]
    )
    assert from_flags.rpc == "http://127.0.0.1:9999"
    assert from_flags.public_rpc == "https://flag.example.invalid"


def test_trace_tx_builder_never_forwards_rpc_flags_or_env_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MOVY_SUI_RPC_URL", FORK)
    monkeypatch.setenv("MOVY_PUBLIC_SUI_RPC_URL", PUBLIC)
    args = pipe.parse_args(["--role", "vm1_dynamic"])
    command = pipe.build_subcommand_args_trace_tx(args.movy_bin, "5kTestDigest123")

    assert command == [
        args.movy_bin,
        "sui",
        "trace-tx",
        "-t",
        "5kTestDigest123",
        "--sequence",
        "--trace",
    ]
    assert PUBLIC not in command
    assert FORK not in command
    assert not {"-r", "--rpc", "--public-rpc"}.intersection(command)


def test_run_cycle_routes_rpc_commands_but_trace_tx_stays_fixed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def fake_run_cmd(cmd: list[str], timeout_s: int) -> dict[str, object]:
        calls.append(cmd)
        return {
            "cmd": cmd,
            "rc": 0,
            "duration_s": 0.0,
            "stdout_tail": "",
            "stderr_tail": "",
        }

    monkeypatch.setattr(pipe, "_run_cmd", fake_run_cmd)
    resolved_subcommands: list[str] = []
    original_resolver = pipe.resolve_subcommand_rpc

    def recording_resolver(subcommand: str, public_rpc: str, fork_rpc: str) -> str:
        resolved_subcommands.append(subcommand)
        return original_resolver(subcommand, public_rpc, fork_rpc)

    monkeypatch.setattr(pipe, "resolve_subcommand_rpc", recording_resolver)
    monkeypatch.setattr(pipe, "discover_compilable_export_packages", lambda *_: [])
    monkeypatch.setattr(
        pipe, "discover_real_json_seed_and_env", lambda *_: (None, None, "")
    )
    monkeypatch.setattr(pipe, "_discover_tx_digest", lambda *_: "5kTestDigest123")
    args = pipe.parse_args(
        [
            "--role",
            "all",
            "--batch-size",
            "1",
            "--ipc-dir",
            str(tmp_path / "ipc"),
            "--runs-dir",
            str(tmp_path / "runs"),
            "--targets-root",
            str(tmp_path / "targets"),
            "--memory-dir",
            str(tmp_path / "memory"),
            "--public-rpc",
            PUBLIC,
            "--rpc",
            FORK,
        ]
    )

    result = pipe.run_cycle(args)

    def rpc_of(command: list[str]) -> str:
        return command[command.index("-r") + 1]

    test_command = next(c for c in calls if c[1:3] == ["sui", "test"])
    static_commands = [c for c in calls if c[1:3] == ["sui", "static-analysis"]]
    fuzz_one_command = next(c for c in calls if c[1:3] == ["sui", "fuzz-one"])
    trace_command = next(c for c in calls if c[1:3] == ["sui", "trace-tx"])
    assert rpc_of(test_command) == PUBLIC
    assert static_commands and all(rpc_of(c) == PUBLIC for c in static_commands)
    assert rpc_of(fuzz_one_command) == FORK
    assert trace_command == pipe.build_subcommand_args_trace_tx(
        args.movy_bin, "5kTestDigest123"
    )
    assert PUBLIC not in trace_command and FORK not in trace_command
    assert "sui_trace_tx" not in resolved_subcommands
    assert result["subcommands"]["sui_trace_tx"]["transport"] == "GRAPHQL_FIXED"
    assert (
        result["subcommands"]["sui_trace_tx"]["graphql_url"]
        == "https://graphql.mainnet.sui.io/graphql"
    )


def test_rust_trace_tx_has_no_rpc_arg_and_constructs_fixed_graphql_client() -> None:
    trace_rs = (
        REPO_ROOT / "external_frameworks/movy/crates/movy/src/sui/trace.rs"
    ).read_text(encoding="utf-8")
    args_block = trace_rs.split("pub struct SuiTraceArgs", 1)[1].split(
        "impl SuiTraceArgs", 1
    )[0]
    assert "rpc" not in args_block.lower()
    assert "GraphQlClient::new_mystens()" in trace_rs

    graphql_rs = (
        REPO_ROOT / "external_frameworks/movy/crates/movy-sui/src/rpc/graphql.rs"
    ).read_text(encoding="utf-8")
    assert "https://graphql.mainnet.sui.io/graphql" in graphql_rs


def test_docs_and_env_example_describe_trace_tx_as_fixed_graphql() -> None:
    docs = (REPO_ROOT / "docs/operations/movy_public_vs_fork_rpc.md").read_text(
        encoding="utf-8"
    )
    env_example = (REPO_ROOT / "config/shadow_telemetry_env.example").read_text(
        encoding="utf-8"
    )
    public_doc_rows = [
        line
        for line in docs.splitlines()
        if line.startswith("| Public Sui mainnet gRPC")
    ]
    assert len(public_doc_rows) == 1
    assert "trace-tx" not in public_doc_rows[0]
    assert "Fixed Sui mainnet GraphQL" in docs
    assert "https://graphql.mainnet.sui.io/graphql" in docs
    assert "does not append either endpoint" in docs

    public_env_comments = [
        line for line in env_example.splitlines() if line.startswith("# Public hydration")
    ]
    assert len(public_env_comments) == 1
    assert "trace-tx" not in public_env_comments[0]
    assert "sui trace-tx ignores both RPC values" in env_example
    assert "https://graphql.mainnet.sui.io/graphql" in env_example
