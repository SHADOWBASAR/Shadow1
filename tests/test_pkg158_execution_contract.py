"""PKG-158 execution/control contract regression tests.

Bounded, read-only scope:
* the merged ``lanpc_graph_mirror_sync.sh`` and the merged PKG-78 overwatch
  test keep the active topology VM1 172.191.172.47 / VM2 20.121.136.17 /
  LAN-PC 192.168.178.61 and keep historical PKG-78 addresses unreachable;
* the PKG-157 framework dependency matrix binds the real Movy v0.0.4
  workspace (10 upstream crates + 7 SHADOW adapter crates) and declares all
  8 orthogonal verification frameworks, with certora-cvlm honestly blocked;
* the PKG-157 control channel bridge keeps column-for-column DDL parity with
  rust_controller/src/storage_router/sqlite_bus.rs through the new
  ``verify_rust_control_contract`` contract function.

No network, database, VM, or mainnet path is touched by these tests.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.monitoring import shadow_overwatch_status as monitoring_overwatch  # noqa: E402
from scripts.ops import framework_dependency_matrix as matrix  # noqa: E402
from scripts.ops import shadow_control_channel_bridge as bridge  # noqa: E402

LANPC_SCRIPT = REPO_ROOT / "scripts" / "ops" / "lanpc_graph_mirror_sync.sh"
PKG78_TEST = Path(__file__).resolve().parent / "test_pkg78_mcp_guard_and_overwatch.py"

ACTIVE_VM1_IP = "172.191.172.47"
ACTIVE_VM2_IP = "20.121.136.17"
ACTIVE_LANPC_IP = "192.168.178.61"

EXPECTED_MOVY_CRATES = (
    "movy",
    "movy-analysis",
    "movy-aptos",
    "movy-fork-tests",
    "movy-fuzz",
    "movy-replay",
    "movy-static-analysis",
    "movy-sui",
    "movy-sui-stds",
    "movy-types",
)
EXPECTED_MOVY_ADAPTERS = (
    "movy_adapter_dof",
    "movy_adapter_flash",
    "movy_adapter_graph",
    "movy_adapter_oracles",
    "movy_adapter_orchestrator",
    "movy_adapter_sequence",
    "movy_adapter_smt",
)
# The 8 orthogonal verification frameworks (master plan §49.4.2); the
# dual-solver SMT racer is declared as the two solver rows z3 + cvc5.
ORTHOGONAL_VERIFIER_ROWS = {
    "sui-prover": ("sui-prover",),
    "certora-cvlm": ("certora-cvlm",),
    "dual-solver-smt-racer": ("z3", "cvc5"),
    "revela": ("revela",),
    "movescanner": ("move-scanner",),
    "skry": ("skry",),
    "knowdit": ("knowdit",),
    "parallax": ("parallax",),
}


def _assert_no_conflict_markers(text: str, source: Path) -> None:
    for marker in ("<<<<<<<", "=======", ">>>>>>>"):
        assert marker not in text, f"unresolved merge marker {marker!r} in {source}"


def test_lanpc_sync_script_merge_resolution_keeps_active_topology() -> None:
    text = LANPC_SCRIPT.read_text(encoding="utf-8")
    _assert_no_conflict_markers(text, LANPC_SCRIPT)
    assert 'VM1_HOST="${SHADOW_VM1_HOST:-azureuser@172.191.172.47}"' in text
    assert 'VM2_HOST="${SHADOW_VM2_HOST:-azureuser@20.121.136.17}"' in text
    assert f"ff@{ACTIVE_LANPC_IP}" in text
    assert r's.source_vm1 = \"172.191.172.47\"' in text
    assert r's.source_vm2 = \"20.121.136.17\"' in text
    # Historical VM addresses may only survive inside header comments.
    for line in text.splitlines():
        if any(ip in line for ip in ("20.91.202.61", "48.217.232.252", "20.83.33.78")):
            assert line.lstrip().startswith("#"), f"historical IP outside comment: {line}"


def test_pkg78_test_merge_resolution_keeps_active_probe_topology() -> None:
    text = PKG78_TEST.read_text(encoding="utf-8")
    _assert_no_conflict_markers(text, PKG78_TEST)
    assert 'is_azure = host in ("172.191.172.47", "20.121.136.17")' in text
    assert f'assert "{ACTIVE_LANPC_IP}" in md_text' in text
    assert (
        "from scripts.monitoring import shadow_overwatch_status as monitoring_overwatch"
        in text
    )
    assert "monitoring_overwatch.main(" in text
    # The old broad PKG-78 tuple (historical addresses reachable) must not return.
    assert 'is_azure = host in (\n            "40.90.237.97"' not in text
    compile(text, str(PKG78_TEST), "exec")


def test_live_probe_topology_matches_active_ips(monkeypatch: pytest.MonkeyPatch) -> None:
    assert monitoring_overwatch.ACTIVE_AZURE_PRIMARY_HOST == ACTIVE_VM1_IP

    def _fake_probe(host: str, port: int, timeout_s: float = 1.5) -> dict[str, Any]:
        reachable = host in (ACTIVE_VM1_IP, ACTIVE_VM2_IP)
        return {
            "host": host,
            "port": port,
            "reachable": reachable,
            "latency_ms": 12.5,
            "error": None if reachable else "TimeoutError",
        }

    monkeypatch.setattr(monitoring_overwatch, "_probe_tcp", _fake_probe)
    probes = monitoring_overwatch.collect_live_probes(skip_gcp_telemetry=True)
    assert probes["tcp"]["azure_ssh_22"]["host"] == ACTIVE_VM1_IP
    assert probes["tcp"]["azure_ssh_22"]["reachable"] is True
    assert probes["tcp"]["pc_neo4j_bolt_7687"]["reachable"] is False
    assert probes["gcp_telemetry"] == {}


def test_config_environments_json_active_topology_is_consistent() -> None:
    data = json.loads((REPO_ROOT / "config" / "environments.json").read_text(encoding="utf-8"))
    planes = data["planes"]
    assert ACTIVE_VM1_IP in planes["PRODUCTION_AZURE_PRIMARY"]["host"]
    assert ACTIVE_VM2_IP in planes["PRODUCTION_AZURE_SECONDARY_BOOTSTRAP"]["host"]
    assert ACTIVE_LANPC_IP in planes["LAN_PC_NEO4J"]["host"]


def test_matrix_binds_real_movy_workspace_and_adapter_crates() -> None:
    built = matrix.build_framework_dependency_matrix()
    assert matrix.validate_matrix(built) == []
    by_name = {row["name"]: row for row in built["frameworks"]}

    real_crates = sorted(
        path.name
        for path in (REPO_ROOT / "external_frameworks" / "movy" / "crates").iterdir()
        if path.is_dir() and (path / "Cargo.toml").is_file()
    )
    assert real_crates == sorted(EXPECTED_MOVY_CRATES)
    movy_row = by_name["movy"]
    bound_sources = {check["path"] for check in movy_row["source_checks"]}
    assert "external_frameworks/movy" in bound_sources
    for crate in EXPECTED_MOVY_CRATES:
        rel = f"external_frameworks/movy/crates/{crate}"
        assert rel in bound_sources, f"movy crate not bound in matrix: {rel}"
    assert all(check["present"] for check in movy_row["source_checks"])
    assert movy_row["missing_inputs"]["sources"] == []

    real_adapters = sorted(
        path.name
        for path in (REPO_ROOT / "crates_movy_adapted").iterdir()
        if path.is_dir() and (path / "Cargo.toml").is_file()
    )
    assert real_adapters == sorted(EXPECTED_MOVY_ADAPTERS)
    adapter_row = by_name["movy_adapters"]
    adapter_bound = {check["path"] for check in adapter_row["source_checks"]}
    for adapter in EXPECTED_MOVY_ADAPTERS:
        rel = f"crates_movy_adapted/{adapter}"
        assert rel in adapter_bound, f"movy adapter crate not bound in matrix: {rel}"
    assert all(check["present"] for check in adapter_row["source_checks"])
    assert set(adapter_row["depends_on"]) == {"movy"}


def test_matrix_declares_all_8_orthogonal_verification_frameworks() -> None:
    built = matrix.build_framework_dependency_matrix()
    names = {row["name"] for row in built["frameworks"]}
    for framework, rows in ORTHOGONAL_VERIFIER_ROWS.items():
        missing = [row for row in rows if row not in names]
        assert not missing, f"orthogonal framework {framework} missing rows: {missing}"

    # The 8th orthogonal verifier (Certora CVLM) stays honestly blocked:
    # declared with real sources, never READY locally, never executed.
    certora = next(row for row in built["frameworks"] if row["name"] == "certora-cvlm")
    assert certora["status"] == "DECLARED_WITH_MISSING_INPUTS"
    assert "certoraSuiProver" in certora["missing_inputs"]["binaries"]
    assert all(check["present"] for check in certora["source_checks"])
    assert certora["runtime_probe"]["executed"] is False
    assert certora["runtime_probe"]["readiness_only"] is True


def test_control_contract_parity_holds_on_real_rust_source() -> None:
    report = bridge.verify_rust_control_contract()
    assert report["ok"] is True, report.get("errors")
    assert report["errors"] == []
    control = report["tables"]["ipc_movy_control"]
    observations = report["tables"]["ipc_framework_observations"]
    assert control["columns_match"] is True
    assert observations["columns_match"] is True
    assert control["python_columns"] == control["rust_columns"]
    assert observations["python_columns"] == observations["rust_columns"]
    assert control["column_count"] == 12
    assert observations["column_count"] == 9
    assert report["e3_count"] == 0
    assert report["full_loop_accepted"] is False
    assert report["database_resets"] == 0


def test_control_contract_parity_detects_column_drift(tmp_path: Path) -> None:
    rust_text = (REPO_ROOT / bridge.RUST_SQLITE_BUS_SOURCE).read_text(encoding="utf-8")
    tampered = re.sub(
        r"pyth_freshness_ms\s+INTEGER NOT NULL DEFAULT 0",
        "pyth_freshness_ms_renamed INTEGER NOT NULL DEFAULT 0",
        rust_text,
        count=1,
    )
    assert tampered != rust_text
    tampered_path = tmp_path / "sqlite_bus_tampered.rs"
    tampered_path.write_text(tampered, encoding="utf-8")
    report = bridge.verify_rust_control_contract(rust_source=tampered_path)
    assert report["ok"] is False
    assert "ipc_movy_control: Rust/Python DDL column drift" in report["errors"]
    assert report["tables"]["ipc_movy_control"]["columns_match"] is False


def test_control_contract_rejects_destructive_schema_operations(tmp_path: Path) -> None:
    rust_text = (REPO_ROOT / bridge.RUST_SQLITE_BUS_SOURCE).read_text(encoding="utf-8")
    destructive = rust_text.replace(
        "CREATE TABLE IF NOT EXISTS ipc_movy_control (",
        "DROP TABLE IF EXISTS ipc_movy_control;\nCREATE TABLE IF NOT EXISTS ipc_movy_control (",
        1,
    )
    assert destructive != rust_text
    path = tmp_path / "sqlite_bus_destructive.rs"
    path.write_text(destructive, encoding="utf-8")
    report = bridge.verify_rust_control_contract(rust_source=path)
    assert report["ok"] is False
    assert any("forbidden operation: DROP TABLE" in e for e in report["errors"])


def test_bridge_cli_contract_flag_and_single_writer_cycle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert bridge.main(["--verify-rust-contract"]) == 0
    parity = json.loads(capsys.readouterr().out)
    assert parity["ok"] is True

    monkeypatch.setattr(bridge, "RUST_SQLITE_BUS_SOURCE", "does/not/exist.rs")
    assert bridge.main(["--verify-rust-contract"]) == 3
    missing = json.loads(capsys.readouterr().out)
    assert missing["ok"] is False
    assert missing["full_loop_accepted"] is False
    monkeypatch.undo()

    ipc_dir = tmp_path / "ipc"
    assert bridge.main(["--ipc-dir", str(ipc_dir), "--once"]) == 0
    idle = json.loads(capsys.readouterr().out)
    assert idle["status"] == "IDLE"
    assert idle["writer"] == {"ipc_movy_control": "python_bridge"}
    assert idle["rust_observation_writer_unchanged"] is True
    assert idle["e3_count"] == 0
    assert idle["full_loop_accepted"] is False
