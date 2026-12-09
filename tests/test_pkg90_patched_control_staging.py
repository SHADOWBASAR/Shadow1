"""PKG-90 & PKG-93 regression tests: fail-closed :9005 patched-control staging & CALIBRATION_ONLY check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.ops.stage_patched_control_package import (
    resolve_allowed_target,
    stage_patched_control_manifest,
)


def test_pkg90_rejects_identical_unpatched_and_patched_control(tmp_path: Path) -> None:
    orig_dir = tmp_path / "orig"
    patched_dir = tmp_path / "patched"
    orig_dir.mkdir()
    patched_dir.mkdir()
    same_src = "module cetus::math { public fun checked_shlw(n: u256): u256 { n << 64 } }\n"
    (orig_dir / "math.move").write_text(same_src, encoding="utf-8")
    (patched_dir / "math.move").write_text(same_src, encoding="utf-8")

    with pytest.raises(ValueError, match="fail_closed_identical_control_digest"):
        stage_patched_control_manifest(
            target="cetus_clmm",
            original_path=orig_dir,
            patched_path=patched_dir,
            data_root=tmp_path / "data",
        )


def test_pkg90_stages_distinct_patched_control_manifest_and_calibration_flag(tmp_path: Path) -> None:
    orig_dir = tmp_path / "orig_shlw"
    patched_dir = tmp_path / "patched_shlw"
    orig_dir.mkdir()
    patched_dir.mkdir()
    # Vulnerable Cetus-style mask vs patched mask (strictly CALIBRATION_ONLY fixture)
    (orig_dir / "math_u256.move").write_text(
        "module cal::math_u256 { public fun checked_shlw(n: u256): (u256, bool) { "
        "let mask = 1 << 192; if (n > mask) { (0, true) } else { (n << 64, false) } } }\n",
        encoding="utf-8",
    )
    (patched_dir / "math_u256.move").write_text(
        "module cal::math_u256 { public fun checked_shlw(n: u256): (u256, bool) { "
        "let mask = 0xffffffffffffffffffffffffffffffffffffffffffffffff; "
        "if (n > mask) { (0, true) } else { (n << 64, false) } } }\n",
        encoding="utf-8",
    )

    data_root = tmp_path / "data"
    res = stage_patched_control_manifest(
        target="calibration_checked_shlw",
        original_path=orig_dir,
        patched_path=patched_dir,
        data_root=data_root,
        checkpoint=341_905_794,
        calibration_only=True,
    )

    manifest_file = data_root / "patched_controls" / "calibration_checked_shlw" / "manifest.json"
    assert manifest_file.is_file()
    loaded = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert loaded["target"] == "calibration_checked_shlw"
    assert loaded["checkpoint"] == 341_905_794
    assert loaded["calibration_only"] is True
    assert loaded["distinct_from_unpatched"] is True
    assert loaded["patched_package_digest"].startswith("0x")
    assert loaded["original_package_digest"] != loaded["patched_package_digest"]
    assert res["patched_package_digest"] == loaded["patched_package_digest"]


def test_pkg90_rejects_disallowed_target_and_traversal() -> None:
    with pytest.raises(ValueError, match="unsupported_target"):
        resolve_allowed_target("../etc/passwd")
    with pytest.raises(ValueError, match="unsupported_target"):
        resolve_allowed_target("unknown_protocol")
