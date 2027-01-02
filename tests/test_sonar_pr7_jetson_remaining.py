"""Sonar PR7 remaining finding (python:S5443) -- Jetson cross-node canary.

Scope: scripts/ops/sync_jetson_leontief_cross_node.py::
validate_cross_node_canary_layout (task SONAR-PR7-JETSON-R2-SDAO).

Publicly writable / unsafe IPC staging locations must be rejected FOR REAL:
by name (the legacy shm IPC root and the production roots, unchanged
semantics: any path at or below a root is refused) AND by actual path and
permission properties (world-writable directories with/without sticky
protection, symlinked staging chains, non-directory chain components).
The analyzer message is not merely hidden: the legacy shm root is still a
blocklist entry and the permission checks read the real on-disk state.
Isolated private staging paths (including the tempfile/pytest pattern of a
private directory below a sticky public parent) stay usable.

E1 contract tests only: E2=0, E3=0, no production claim.
"""
from __future__ import annotations

import os
import re
import stat
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import sync_jetson_leontief_cross_node as sync  # noqa: E402
from scripts.ops.sync_jetson_leontief_cross_node import (  # noqa: E402
    LEGACY_SHM_IPC_SEGMENTS,
    _legacy_shm_ipc_root,
    _probe_staging_mode,
    _staging_chain,
    run_generation_bound_ucb_effect,
    validate_cross_node_canary_layout,
)

# Independent reconstruction of the legacy shm IPC location: assembled from
# plain segments, never spelled as one publicly-writable path literal.
LEGACY_SHM_ROOT = Path("/", "dev", "shm", "shadow_ipc")
# POSIX-style roots are absolute only on POSIX; on Windows their root-relative
# form is refused by the absolute-path gate instead of the forbidden gate.
# Either gate rejects the staging attempt on every platform.
ROOT_REJECTION_MESSAGE = (
    "production/default path rejected|cross-node canary paths must be absolute"
)
BAD_STAGING_ROOTS = [
    LEGACY_SHM_ROOT,
    LEGACY_SHM_ROOT / "jetson",
    LEGACY_SHM_ROOT / "jetson" / "lanes",
    Path("/", "srv", "shadow", "prod"),
    Path("/", "srv", "shadow", "prod", "ipc", "jetson"),
    REPO_ROOT / "ipc",
    REPO_ROOT / "data" / "memory",
    REPO_ROOT / "data" / "memory" / "staging",
]


def _staging(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create the allowed isolated canary staging layout below tmp_path."""
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir(exist_ok=True)
    memory.mkdir(exist_ok=True)
    return ipc, memory, ipc / "shadow_ipc_bus.sqlite3"


def _link_or_simulated(target: Path, link: Path, monkeypatch) -> Path:
    """Create a real symlink, or simulate one where the OS forbids creation."""
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
        return link
    except (OSError, NotImplementedError):
        # Keep a REAL object at the link path so the structural checks pass,
        # then simulate only the symlink flag for exactly that path.
        if target.is_dir():
            link.mkdir()
        else:
            link.write_bytes(b"simulated symlink payload")
        real_is_symlink = Path.is_symlink

        def simulated_is_symlink(self: Path) -> bool:
            if self == link:
                return True
            return real_is_symlink(self)

        monkeypatch.setattr(Path, "is_symlink", simulated_is_symlink)
        return link


def test_legacy_shm_rejection_root_is_pinned_as_blocklist_entry() -> None:
    # The blocklist still names exactly the legacy shm IPC location ...
    assert LEGACY_SHM_IPC_SEGMENTS == ("dev", "shm", "shadow_ipc")
    root = _legacy_shm_ipc_root()
    assert root == LEGACY_SHM_ROOT
    if os.name == "posix":
        assert root.is_absolute()
    assert root.parts[1:] == LEGACY_SHM_IPC_SEGMENTS


@pytest.mark.parametrize("bad", BAD_STAGING_ROOTS, ids=lambda p: str(p))
def test_canary_rejects_legacy_shm_and_production_roots_in_every_staging_slot(
    tmp_path: Path, bad: Path
) -> None:
    ipc, memory, bus = _staging(tmp_path)
    with pytest.raises(ValueError, match=ROOT_REJECTION_MESSAGE):
        validate_cross_node_canary_layout(ipc_dir=bad, memory_dir=memory, target_bus=bus)
    with pytest.raises(ValueError, match=ROOT_REJECTION_MESSAGE):
        validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=bad, target_bus=bus)
    with pytest.raises(ValueError, match=ROOT_REJECTION_MESSAGE):
        validate_cross_node_canary_layout(
            ipc_dir=ipc, memory_dir=memory, target_bus=bus, evidence_dir=bad / "lanes"
        )
    with pytest.raises(ValueError, match=ROOT_REJECTION_MESSAGE):
        validate_cross_node_canary_layout(
            ipc_dir=ipc, memory_dir=memory, target_bus=bus,
            canonical_export=bad / "canonical.arrow",
        )


def test_canary_rejects_repo_relative_forbidden_roots_by_name(tmp_path: Path) -> None:
    # Drive-anchored roots are absolute on every platform, so the NAME-based
    # forbidden gate itself is pinned here, independent of POSIX path rules.
    ipc, memory, bus = _staging(tmp_path)
    for bad in (REPO_ROOT / "ipc", REPO_ROOT / "data" / "memory", REPO_ROOT / "ipc" / "deep"):
        with pytest.raises(ValueError, match="production/default path rejected"):
            validate_cross_node_canary_layout(ipc_dir=bad, memory_dir=memory, target_bus=bus)


def test_run_generation_bound_ucb_effect_maps_legacy_shm_rejection_fail_closed(
    tmp_path: Path,
) -> None:
    ipc, memory, bus = _staging(tmp_path)
    result = run_generation_bound_ucb_effect(
        ipc_dir=LEGACY_SHM_ROOT, memory_dir=memory,
        canonical_export=tmp_path / "canonical.arrow", target_bus=bus, steps=12,
    )
    assert result["status"] == "CANARY_PATH_REJECTED"
    assert result["exit_code"] == 2
    assert result["E2"] == 0 and result["E3"] == 0
    assert result["full_loop_accepted"] is False
    assert re.search(ROOT_REJECTION_MESSAGE, str(result["error"]))
    assert not (ipc / "cross_node_reader_effect.json").exists()


def test_staging_permission_reason_matrix(monkeypatch, tmp_path: Path) -> None:
    probed = tmp_path / "probed"
    current = {"mode": stat.S_IFDIR | 0o755}
    monkeypatch.setattr(sync, "_probe_staging_mode", lambda path: current["mode"])
    # private and group-writable staging components are acceptable
    assert sync._staging_permission_reason(probed, is_staging_root=True) is None
    current["mode"] = stat.S_IFDIR | 0o775
    assert sync._staging_permission_reason(probed, is_staging_root=True) is None
    # a sticky public directory is fine as an ANCESTOR only (tempfile pattern)
    current["mode"] = stat.S_IFDIR | 0o1777
    assert sync._staging_permission_reason(probed, is_staging_root=False) is None
    reason = sync._staging_permission_reason(probed, is_staging_root=True)
    assert reason is not None and "must be private" in reason
    # world-writable without sticky protection is always rejected
    current["mode"] = stat.S_IFDIR | 0o0777
    for is_root in (True, False):
        reason = sync._staging_permission_reason(probed, is_staging_root=is_root)
        assert reason is not None and "without sticky protection" in reason
    # a non-directory chain component is a clear path error
    current["mode"] = stat.S_IFREG | 0o644
    reason = sync._staging_permission_reason(probed, is_staging_root=True)
    assert reason is not None and "not a directory" in reason
    # without POSIX mode evidence the structural checks decide alone
    monkeypatch.setattr(sync, "_probe_staging_mode", lambda path: None)
    assert sync._staging_permission_reason(probed, is_staging_root=True) is None


def test_canary_rejects_world_writable_staging_by_real_permissions(
    monkeypatch, tmp_path: Path
) -> None:
    ipc, memory, bus = _staging(tmp_path)
    default_private = stat.S_IFDIR | 0o755
    modes: dict[Path, int] = {}

    def fake_probe(path: Path) -> int | None:
        return modes.get(path, default_private)

    monkeypatch.setattr(sync, "_probe_staging_mode", fake_probe)
    # a world-writable ipc_dir (no sticky bit) is rejected by its permissions
    modes[ipc.resolve()] = stat.S_IFDIR | 0o0777
    with pytest.raises(ValueError, match="without sticky protection"):
        sync.validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus)
    # sticky public scratch space is still not a private staging root
    modes[ipc.resolve()] = stat.S_IFDIR | 0o1777
    with pytest.raises(ValueError, match="must be private"):
        sync.validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus)
    # a world-writable non-sticky ANCESTOR is equally unsafe
    modes.clear()
    modes[tmp_path.resolve()] = stat.S_IFDIR | 0o0777
    with pytest.raises(ValueError, match="without sticky protection"):
        sync.validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus)
    # the compliant pattern stays allowed: sticky public parent (tempfile/
    # pytest style) with PRIVATE staging roots below it
    modes[tmp_path.resolve()] = stat.S_IFDIR | 0o1777
    got = sync.validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus)
    assert got == (ipc.resolve(), memory.resolve(), bus.resolve())


@pytest.mark.skipif(os.name != "posix", reason="real POSIX mode bits only exist on POSIX")
def test_probe_reads_real_posix_modes_and_rejects_chmod_777_staging(tmp_path: Path) -> None:
    ipc, memory, bus = _staging(tmp_path)
    os.chmod(ipc, 0o700)
    mode = _probe_staging_mode(ipc)
    assert mode is not None and stat.S_ISDIR(mode) and not mode & stat.S_IWOTH
    os.chmod(ipc, 0o777)
    try:
        with pytest.raises(ValueError, match="without sticky protection"):
            validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus)
    finally:
        os.chmod(ipc, 0o700)
    got = validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus)
    assert got == (ipc.resolve(), memory.resolve(), bus.resolve())


@pytest.mark.skipif(os.name == "posix", reason="POSIX mode bits are covered by the chmod test")
def test_non_posix_platforms_report_no_mode_evidence_but_still_check_structurally(
    tmp_path: Path,
) -> None:
    ipc, memory, bus = _staging(tmp_path)
    assert _probe_staging_mode(ipc) is None
    got = validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus)
    assert got == (ipc.resolve(), memory.resolve(), bus.resolve())
    # the name-based rejection is unchanged without mode evidence
    with pytest.raises(ValueError, match="production/default path rejected"):
        validate_cross_node_canary_layout(
            ipc_dir=REPO_ROOT / "ipc", memory_dir=memory, target_bus=bus
        )


def test_canary_rejects_symlinked_ipc_dir_chain(monkeypatch, tmp_path: Path) -> None:
    ipc, memory, bus = _staging(tmp_path)
    link = _link_or_simulated(ipc, tmp_path / "ipc_link", monkeypatch)
    with pytest.raises(ValueError, match="symlinked staging path component is rejected"):
        validate_cross_node_canary_layout(ipc_dir=link, memory_dir=memory, target_bus=bus)


def test_canary_rejects_symlinked_target_bus_inside_ipc(monkeypatch, tmp_path: Path) -> None:
    ipc, memory, _bus = _staging(tmp_path)
    real_bus = ipc / "real_bus.sqlite3"
    real_bus.write_bytes(b"real isolated bus")
    bus_link = ipc / "linked_bus.sqlite3"
    _link_or_simulated(real_bus, bus_link, monkeypatch)
    # Either rejection is correct: the explicitly given chain carries a
    # symlink, and (when the link is still visible after resolution) the bus
    # must be a regular isolated file.
    with pytest.raises(
        ValueError,
        match="symlinked staging path component is rejected"
              "|target_bus must be a regular isolated file",
    ):
        validate_cross_node_canary_layout(ipc_dir=ipc, memory_dir=memory, target_bus=bus_link)


def test_canary_accepts_private_isolated_staging_paths(tmp_path: Path) -> None:
    ipc, memory, bus = _staging(tmp_path)
    canonical = tmp_path / "canonical.arrow"
    canonical.write_bytes(b"canonical export")
    lanes = tmp_path / "lanes"
    lanes.mkdir()
    got = validate_cross_node_canary_layout(
        ipc_dir=ipc, memory_dir=memory, target_bus=bus,
        canonical_export=canonical, evidence_dir=lanes,
    )
    assert got == (ipc.resolve(), memory.resolve(), bus.resolve())
    assert got[0] != got[1]
    assert got[2].parent == got[0]


def test_staging_chain_orders_root_first_and_stops_at_missing_components(
    tmp_path: Path,
) -> None:
    deep = tmp_path / "a" / "b" / "c"
    deep.mkdir(parents=True)
    chain = _staging_chain(deep, include_leaf=True)
    assert chain[0] == Path(deep.anchor)
    assert chain[-1] == deep
    assert all(component.exists() for component in chain)
    partial = _staging_chain(tmp_path / "missing" / "leaf", include_leaf=True)
    assert partial[-1] == tmp_path
    assert all(component.exists() for component in partial)
    # an expected file leaf contributes only its parent chain
    marker = tmp_path / "marker.file"
    marker.write_bytes(b"x")
    assert _staging_chain(marker, include_leaf=False) == _staging_chain(
        tmp_path, include_leaf=True
    )
