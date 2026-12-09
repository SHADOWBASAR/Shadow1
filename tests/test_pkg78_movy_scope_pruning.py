"""PKG-78B regression tests: Movy scope pruning & stdlib/utility crash noise elimination."""

from __future__ import annotations

import shlex
from pathlib import Path

import scripts.movy_dual_solver_sync_orchestrator as orch


REPO_ROOT = Path(__file__).resolve().parents[1]


def _parse_flag_map(cmd: str) -> dict[str, str]:
    tokens = shlex.split(cmd)
    out: dict[str, str] = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in (
            "--onchains",
            "--histories",
            "--objects",
            "--include-packages",
            "--exclude-packages",
            "--exclude-modules",
            "--checkpoint",
            "--epoch",
            "--epoch-ms",
            "-o",
            "-r",
        ) and i + 1 < len(tokens):
            out[tok] = tokens[i + 1]
            i += 2
            continue
        i += 1
    return out


def test_verified_onchains_excludes_stdlib_framework_packages() -> None:
    normalized = {p.strip().lower() for p in orch.VERIFIED_ONCHAINS}
    for std_pkg in ("0x1", "0x2", "0x3"):
        assert std_pkg not in normalized, f"{std_pkg} must not be in VERIFIED_ONCHAINS"
    assert orch.CETUS_CLMM_PACKAGE_ID in normalized
    assert orch.DEEPBOOK_V3_PACKAGE_ID in normalized


def test_harvested_onchain_args_scopes_include_and_exclude_filters() -> None:
    raw = orch.get_harvested_onchain_args("cetus_clmm")
    argv = shlex.split(raw)
    assert argv[0] == "--graphql-deployment"
    # Preserve strict --flag value pairing after --graphql-deployment
    assert (len(argv) - 1) % 2 == 0
    flags = _parse_flag_map(raw)
    onchains = set(flags["--onchains"].split(","))
    assert not ({"0x1", "0x2", "0x3"} & onchains)
    assert flags["--histories"] == orch.CETUS_CLMM_PACKAGE_ID
    assert flags["--include-packages"] == orch.CETUS_CLMM_PACKAGE_ID
    assert flags["--exclude-packages"] == "0x1,0x2,0x3"
    assert flags["--exclude-modules"] == "0x2::object_bag,0x2::kiosk"


def test_rotating_17_plus_triplet_commands_enforce_scope_filters(tmp_path: Path) -> None:
    move_targets = tmp_path / "move_targets"
    kriya_dir = move_targets / "kriya"
    kriya_dir.mkdir(parents=True)
    (kriya_dir / "Move.toml").write_text('[package]\nname = "kriya"\n', encoding="utf-8")

    commands = orch.build_rotating_17_plus_triplet_commands(
        rpc_url="http://127.0.0.1:9005",
        time_limit_secs=300,
        move_targets_dir=str(move_targets),
        movy_runs_dir=str(tmp_path / "movy_runs"),
    )
    assert len(commands) == 21
    for target, cmd in commands.items():
        tokens = shlex.split(cmd)
        assert "-f" not in tokens and "--force-removal" not in tokens, target
        flags = _parse_flag_map(cmd)
        onchains = set(flags["--onchains"].split(","))
        assert not ({"0x1", "0x2", "0x3"} & onchains), f"{target} leaked stdlib in --onchains"
        assert flags["--include-packages"] == flags["--histories"], target
        assert flags["--exclude-packages"] == "0x1,0x2,0x3", target
        assert "--exclude-modules 0x2::object_bag,0x2::kiosk" in cmd, target
        assert flags["--exclude-modules"] in (
            "0x2::object_bag,0x2::kiosk",
            "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools",
        ), target


def test_benign_utility_crash_filter_catches_stdlib_noise_not_protocol_bugs() -> None:
    assert orch._is_benign_utility_precision_loss_crash("PrecisionLoss", "string_tools::u64_to_string", "") is True
    assert orch._is_benign_utility_precision_loss_crash("PrecisionLoss", "table_queue::pop_front", "") is True
    assert orch._is_benign_utility_precision_loss_crash("Overflow", "0x2::object_bag::remove", "") is True
    assert orch._is_benign_utility_precision_loss_crash("TypeConversion", "0x2::kiosk::place", "") is True
    # Genuine protocol functions must never be suppressed
    assert orch._is_benign_utility_precision_loss_crash("Overflow", "clmm_math::checked_shlw", "") is False
    assert orch._is_benign_utility_precision_loss_crash("TypeConversion", "spot_dex::swap_token_x", "") is False
    assert orch._is_benign_utility_precision_loss_crash("PrecisionLoss", "pool::compute_swap_step", "") is False


def test_movy_fuzz_rs_reapplies_cli_filters_on_cached_snapshot_restore() -> None:
    fuzz_rs = REPO_ROOT / "external_frameworks" / "movy" / "crates" / "movy" / "src" / "sui" / "fuzz.rs"
    src = fuzz_rs.read_text(encoding="utf-8")
    assert "fn apply_cli_filters_to_cached_metadata(" in src
    assert "apply_cli_filters_to_cached_metadata(&mut loaded_meta, &cached_filters)" in src
