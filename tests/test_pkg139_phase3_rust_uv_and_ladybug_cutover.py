"""PKG-139 (Phase 3) verification tests: Rust Strangler-Fig, Tokio hygiene, clippy.toml, cargo-nextest, uv.lock & LadybugDB cutover."""

from __future__ import annotations

import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
HEX40_USES = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")


def test_kuzu_cache_strangler_fig_decomposition():
    assert not (REPO_ROOT / "rust_controller" / "src" / "kuzu_cache.rs").exists()
    mod_dir = REPO_ROOT / "rust_controller" / "src" / "kuzu_cache"
    for name in ("mod.rs", "arrow_ipc.rs", "tests.rs"):
        f = mod_dir / name
        assert f.is_file(), f"missing {f}"
        loc = len(f.read_text(encoding="utf-8").splitlines())
        assert loc < 700, f"{name} exceeded modular cap: {loc} LOC"
    mod_txt = (mod_dir / "mod.rs").read_text(encoding="utf-8")
    assert "SHADOW_FORCE_LEGACY_KUZU_ARROW" in mod_txt
    assert "lbug_l2_w1_w10.arrow" in mod_txt


def test_storage_router_prefers_ladybug_and_shadow_venv():
    # PKG-149 (3d6f3bb6) refactored the flat storage_router.rs into the
    # rust_controller/src/storage_router/ module folder.  The router contract
    # markers now live in mod.rs and ladybug_ipc.rs; every assertion below is
    # unchanged and still pins the same ladybug-first + shadow-venv policy.
    sr_txt = "\n".join(
        (REPO_ROOT / "rust_controller" / "src" / "storage_router" / name).read_text(encoding="utf-8")
        for name in ("mod.rs", "ladybug_ipc.rs")
    )
    assert "/srv/shadow/venvs/shadow/bin/python3" in sr_txt
    assert "ladybug_cpg_v27.lbug" in sr_txt
    assert '_candidates = ("ladybug", "real_ladybug") if payload.get("backend") == "ladybug" else ("kuzu",)' in sr_txt
    assert 'for _cand in _candidates:' in sr_txt


def test_clippy_toml_and_tokio_async_fix():
    clippy = (REPO_ROOT / "clippy.toml").read_text(encoding="utf-8")
    assert "cognitive-complexity-threshold" in clippy
    prover_txt = (REPO_ROOT / "rust_controller" / "src" / "prover_smt.rs").read_text(encoding="utf-8")
    assert "tokio::fs::create_dir_all" in prover_txt


def test_ci_uses_cargo_nextest_and_40_char_shas():
    ci_txt = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "taiki-e/install-action@8ec25d6ca4de8cb6c8261af8377a9b9bab4fa112" in ci_txt
    assert "cargo nextest run --locked --workspace --all-targets" in ci_txt
    assert "cargo test --doc --locked --workspace" in ci_txt
    for wf in sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")):
        for idx, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
            m = re.match(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)", line)
            if m:
                assert HEX40_USES.match(m.group(1)), f"{wf.name}:{idx} unpinned: {m.group(1)}"


def test_pyproject_ladybug_explicit_uv_indices_and_lockfile():
    pp_txt = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "ladybug>=0.24.0,<1" in pp_txt
    assert "kuzu>=0.11" not in pp_txt
    assert "explicit = true" in pp_txt
    assert "pytorch-cpu" in pp_txt
    assert "pytorch-jetson-cu132" in pp_txt
    uv_lock = REPO_ROOT / "uv.lock"
    assert uv_lock.is_file() and uv_lock.stat().st_size > 1000
    assert 'name = "ladybug"' in uv_lock.read_text(encoding="utf-8", errors="replace")
