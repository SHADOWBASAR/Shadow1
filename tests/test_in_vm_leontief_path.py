"""Red->Green unit tests for in-VM vs Jetson Leontief path resolution."""

from __future__ import annotations

import pathlib

import pytest

from scripts.ops import run_jetson_29k_cpg_warp_leontief as leontief_worker


def test_precedence_1_explicit_cli_overrides_env_vm_and_jetson(tmp_path: pathlib.Path) -> None:
    cli_arrow = tmp_path / "explicit" / "custom.arrow"
    env_root = tmp_path / "env_root"
    (env_root / "memory").mkdir(parents=True)
    (env_root / "memory" / "kuzu_cpg_projection.arrow").write_bytes(b"env")
    vm_arrow = tmp_path / "vm" / "kuzu_cpg_projection.arrow"
    vm_arrow.parent.mkdir(parents=True)
    vm_arrow.write_bytes(b"vm")
    jetson_arrow = tmp_path / "jetson" / "kuzu_cpg_projection.arrow"

    resolved = leontief_worker.resolve_cpg_arrow_path(
        cli_arrow,
        env={"SHADOW_DATA_ROOT": str(env_root)},
        vm_default_path=vm_arrow,
        jetson_default_path=jetson_arrow,
    )
    assert resolved == cli_arrow


def test_precedence_2_shadow_data_root_memory_and_direct(tmp_path: pathlib.Path) -> None:
    env_root = tmp_path / "data_root"
    mem_arrow = env_root / "memory" / "kuzu_cpg_projection.arrow"
    direct_arrow = env_root / "kuzu_cpg_projection.arrow"
    vm_arrow = tmp_path / "vm" / "kuzu_cpg_projection.arrow"
    vm_arrow.parent.mkdir(parents=True)
    vm_arrow.write_bytes(b"vm")
    jetson_arrow = tmp_path / "jetson" / "kuzu_cpg_projection.arrow"

    # (2a) Direct $SHADOW_DATA_ROOT/kuzu_cpg_projection.arrow when memory/ variant absent
    env_root.mkdir(parents=True)
    direct_arrow.write_bytes(b"direct")
    resolved_direct = leontief_worker.resolve_cpg_arrow_path(
        None,
        env={"SHADOW_DATA_ROOT": str(env_root)},
        vm_default_path=vm_arrow,
        jetson_default_path=jetson_arrow,
    )
    assert resolved_direct == direct_arrow

    # (2b) $SHADOW_DATA_ROOT/memory/kuzu_cpg_projection.arrow takes priority when present
    mem_arrow.parent.mkdir(parents=True)
    mem_arrow.write_bytes(b"mem")
    resolved_mem = leontief_worker.resolve_cpg_arrow_path(
        None,
        env={"SHADOW_DATA_ROOT": str(env_root)},
        vm_default_path=vm_arrow,
        jetson_default_path=jetson_arrow,
    )
    assert resolved_mem == mem_arrow

    # (2c) When neither exists under SHADOW_DATA_ROOT, defaults to $SHADOW_DATA_ROOT/memory/kuzu_cpg_projection.arrow
    empty_root = tmp_path / "empty_root"
    resolved_empty = leontief_worker.resolve_cpg_arrow_path(
        None,
        env={"SHADOW_DATA_ROOT": str(empty_root)},
        vm_default_path=vm_arrow,
        jetson_default_path=jetson_arrow,
    )
    assert resolved_empty == empty_root / "memory" / "kuzu_cpg_projection.arrow"


def test_precedence_3_in_vm_default_when_present(tmp_path: pathlib.Path) -> None:
    vm_arrow = tmp_path / "srv" / "shadow" / "prod" / "data" / "memory" / "kuzu_cpg_projection.arrow"
    vm_arrow.parent.mkdir(parents=True)
    vm_arrow.write_bytes(b"vm")
    jetson_arrow = tmp_path / "home" / "or" / "shadow1" / "data" / "memory" / "kuzu_cpg_projection.arrow"

    resolved = leontief_worker.resolve_cpg_arrow_path(
        None,
        env={},
        vm_default_path=vm_arrow,
        jetson_default_path=jetson_arrow,
    )
    assert resolved == vm_arrow


def test_precedence_4_jetson_fallback_when_vm_missing(tmp_path: pathlib.Path) -> None:
    vm_arrow = tmp_path / "missing_srv" / "kuzu_cpg_projection.arrow"
    jetson_arrow = tmp_path / "home" / "or" / "shadow1" / "data" / "memory" / "kuzu_cpg_projection.arrow"

    resolved = leontief_worker.resolve_cpg_arrow_path(
        None,
        env={},
        vm_default_path=vm_arrow,
        jetson_default_path=jetson_arrow,
    )
    assert resolved == jetson_arrow


def test_output_path_decoupled_precedence(tmp_path: pathlib.Path) -> None:
    explicit_out = tmp_path / "out.json"
    env_root = tmp_path / "env_data"
    (env_root / "memory").mkdir(parents=True)
    vm_mem_dir = tmp_path / "srv_mem"
    vm_mem_dir.mkdir(parents=True)
    jetson_out = tmp_path / "jetson_out.json"

    assert (
        leontief_worker.resolve_output_path(
            explicit_out,
            env={"SHADOW_DATA_ROOT": str(env_root)},
            vm_memory_dir=vm_mem_dir,
            jetson_default_path=jetson_out,
        )
        == explicit_out
    )
    assert (
        leontief_worker.resolve_output_path(
            None,
            env={"SHADOW_DATA_ROOT": str(env_root)},
            vm_memory_dir=vm_mem_dir,
            jetson_default_path=jetson_out,
        )
        == env_root / "memory" / "shadow_ipc" / "domain_gap_hypotheses.json"
    )
    assert (
        leontief_worker.resolve_output_path(
            None,
            env={},
            vm_memory_dir=vm_mem_dir,
            jetson_default_path=jetson_out,
        )
        == vm_mem_dir / "shadow_ipc" / "domain_gap_hypotheses.json"
    )
    assert (
        leontief_worker.resolve_output_path(
            None,
            env={},
            vm_memory_dir=tmp_path / "nonexistent_srv_mem",
            jetson_default_path=jetson_out,
        )
        == jetson_out
    )


def test_main_uses_resolved_paths_and_env_root(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env_root = tmp_path / "shadow_data"
    mem_dir = env_root / "memory"
    mem_dir.mkdir(parents=True)
    cpg_arrow = mem_dir / "kuzu_cpg_projection.arrow"
    cpg_arrow.write_bytes(b"stub")

    captured: dict[str, pathlib.Path] = {}

    def _fake_solve(cpg_path: pathlib.Path, out_path: pathlib.Path, **kwargs: object) -> dict[str, object]:
        captured["cpg"] = cpg_path
        captured["out"] = out_path
        return {"ok": True, "hypotheses": []}

    monkeypatch.setenv("SHADOW_DATA_ROOT", str(env_root))
    monkeypatch.setattr(leontief_worker, "solve_cpg_gpu_leontief", _fake_solve)

    leontief_worker.main([])
    assert captured["cpg"] == cpg_arrow.resolve()
    assert captured["out"] == (mem_dir / "shadow_ipc" / "domain_gap_hypotheses.json").resolve()
