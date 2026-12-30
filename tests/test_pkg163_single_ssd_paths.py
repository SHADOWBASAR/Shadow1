"""PKG163 Track 1: single-SSD path and volatile-storage regressions.

These tests are offline contract tests.  They do not open project databases,
start services, format devices, or perform network/mainnet operations.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROD = "/srv/shadow/prod"
REPO = f"{PROD}/repo"
MEMORY = f"{PROD}/data/memory"
IPC = f"{PROD}/ipc"
TMP = f"{PROD}/tmp"
SCRATCH = "/mnt/nvme-scratch"
LEGACY = ("/opt/shadow/current", "/mnt/disks/shadow-data")

SCOPED_FILES = [
    "src/sui_audit_workflow/azure_paths.py",
    "rust_controller/src/cluster_coordinator.rs",
    "rust_controller/src/mission_filter/mod.rs",
    "rust_controller/src/invariant_synthesizer.rs",
    "rust_controller/src/vm_execution_bridge.rs",
    "rust_controller/src/storage_router/mod.rs",
    "rust_controller/src/storage_router/ladybug_ipc.rs",
    "rust_controller/src/storage_router/neo4j_ro.rs",
    "rust_controller/src/monitor.rs",
    "rust_controller/src/multi_protocol_aggregator.rs",
    "scripts/ops/vm2_static_decompile_loop.py",
    "scripts/ops/shadow_ops_auto_error_watchdog.py",
    "scripts/monitoring/systemd/shadow-otlp-acceptance.service",
    "config/frameworks.json",
    "config/azure-targets.json",
    "config/environments.json",
    "schemas/framework_capabilities_catalog.json",
    "scripts/ops/lanpc_graph_mirror_sync.sh",
]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_no_undated_legacy_defaults_in_scoped_files() -> None:
    for rel in SCOPED_FILES:
        for line_no, line in enumerate(read(rel).splitlines(), 1):
            if any(old in line for old in LEGACY):
                if rel == "config/environments.json":
                    assert "historical_" in line, f"undated history {rel}:{line_no}"
                else:
                    pytest.fail(f"legacy default {rel}:{line_no}: {line.strip()}")


def test_python_single_ssd_defaults_and_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import sui_audit_workflow.azure_paths as paths

    for key in (
        "SHADOW_IPC_ROOT", "SHADOW_IPC_DIR", "SHADOW_TMP_ROOT", "SHADOW_TMPDIR",
        "SHADOW_NVME_SCRATCH_ROOT", "SHADOW_DATA_ROOT", "SHADOW_BASE_DIR",
    ):
        monkeypatch.delenv(key, raising=False)
    assert paths.AZURE_PROD_ROOT == PROD
    assert paths.AZURE_REPO_ROOT == REPO
    assert paths.AZURE_MEMORY_ROOT == MEMORY
    assert paths.AZURE_RELEASE_ROOT == REPO
    assert paths.resolve_ipc_root() == IPC
    assert paths.resolve_tmp_root() == TMP
    assert paths.resolve_nvme_scratch_root() == SCRATCH

    monkeypatch.setenv("SHADOW_IPC_ROOT", "/volatile/only-if-explicit")
    monkeypatch.setenv("SHADOW_TMP_ROOT", str(tmp_path / "tmp"))
    monkeypatch.setenv("SHADOW_NVME_SCRATCH_ROOT", str(tmp_path / "cargo-cache"))
    assert paths.resolve_ipc_root() == "/volatile/only-if-explicit"
    assert paths.resolve_tmp_root() == str(tmp_path / "tmp")
    assert paths.resolve_nvme_scratch_root() == str(tmp_path / "cargo-cache")


def test_python_memory_candidate_uses_data_memory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import sui_audit_workflow.azure_paths as paths

    repo = tmp_path / "repo"
    data_root = tmp_path / "prod"
    canonical = data_root / "data" / "memory"
    canonical.mkdir(parents=True)
    repo.mkdir()
    db = canonical / "asi_arch_memory.db"
    db.write_bytes(b"offline-fixture")
    monkeypatch.setenv("SHADOW_DATA_ROOT", str(data_root))
    assert paths.resolve_memory_store_path(db.name, repo) == db


def test_watchdog_defaults_are_on_single_ssd(monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts.ops import shadow_ops_auto_error_watchdog as watchdog

    for key in (
        "SHADOW_MOVY_RUNS", "SHADOW_ASI_MEMORY_DB", "SHADOW_SOPHIA_DB_PATH",
        "SHADOW_IPC_DIR", "SHADOW_SHM_IPC", "XDG_RUNTIME_DIR",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(watchdog.os.path, "exists", lambda _path: False)
    assert watchdog.resolve_movy_runs_dir() == f"{PROD}/movy_runs"
    assert watchdog.resolve_asi_memory_db_path() == f"{MEMORY}/asi_arch_memory.db"
    assert watchdog.resolve_shm_ipc_dir() == IPC


def test_active_json_layout_and_dated_history() -> None:
    azure = json.loads(read("config/azure-targets.json"))
    layers = azure["isolation_layers"]
    assert layers["data_root"] == PROD
    assert layers["repo_root"] == REPO
    assert layers["memory_root"] == MEMORY
    assert layers["ipc_root"] == IPC
    assert layers["tmp_root"] == TMP
    assert layers["layer_c_active_release"] == REPO
    assert layers["expansion_root"] == SCRATCH
    assert "no primary databases" in layers["nvme_scratch_allowed"]

    environments = json.loads(read("config/environments.json"))
    staging = environments["planes"]["STAGING_AZURE"]
    assert staging["prod_repo_root"] == REPO
    assert staging["prod_memory_root"] == MEMORY
    assert staging["prod_ipc_root"] == IPC
    assert staging["prod_tmp_root"] == TMP
    assert staging["nvme_scratch_root"].startswith(SCRATCH)


def test_service_catalog_and_mirror_use_active_paths() -> None:
    service = read("scripts/monitoring/systemd/shadow-otlp-acceptance.service")
    assert "WorkingDirectory=/srv/shadow/prod/repo" in service
    assert "/srv/shadow/prod/repo/scripts/monitoring/shadow_otlp_acceptance_exporter.py" in service
    assert "SHADOW_IPC_ROOT=/srv/shadow/prod/ipc" in service

    catalog = read("schemas/framework_capabilities_catalog.json")
    assert "/srv/shadow/prod/ipc/movy_control_<target>.json" in catalog
    assert "/dev/shm/shadow_ipc/movy_control" not in catalog

    mirror = read("scripts/ops/lanpc_graph_mirror_sync.sh")
    assert "azureuser@20.7.147.218" in mirror
    assert "azureuser@20.84.49.17" in mirror
    assert "/srv/shadow/prod/data/memory" in mirror
    assert "/srv/shadow/prod/ipc" in mirror


def test_rust_persistent_ipc_does_not_default_to_shm() -> None:
    storage = read("rust_controller/src/storage_router/mod.rs")
    bridge = read("rust_controller/src/vm_execution_bridge.rs")
    assert 'pub const SHADOW_PROD_ROOT: &str = "/srv/shadow/prod";' in storage
    assert 'pub const SHADOW_REPO_ROOT: &str = "/srv/shadow/prod/repo";' in storage
    assert 'pub const SHADOW_IPC_ROOT: &str = "/srv/shadow/prod/ipc";' in storage
    assert "PathBuf::from(SHADOW_IPC_ROOT)" in storage
    assert "crate::storage_router::resolve_shadow_ipc_root()" in bridge

    for source in (storage, bridge):
        for line in source.splitlines():
            if "/dev/shm/shadow_ipc" in line:
                # Only the explicitly volatile trace ring and an offline test
                # fixture may retain a SHM IPC literal.
                assert "tree_traces" in line or "grounded_smt_files" in line, line
                assert not any(token in line for token in ("movy_control", "shadow_ipc_bus", "static_analysis", "knowdit_facts"))


def test_f27_monitor_declaration_remains_present() -> None:
    assert "pub mod monitor;" in read("rust_controller/src/lib.rs")
