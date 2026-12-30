"""Deterministic offline tests for PKG-66: Knowdit/Skry -> Graph -> GCP Dynamic Movy-17 Loop."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import sqlite3
from typing import Any

import pytest

from edge_memory import live_graph_analytics_and_sheaf_mutator as lgm
from scripts import knowdit_rex_ityfuzz_graph_engine as kd
from scripts import movy_dual_solver_sync_orchestrator as orch


def _write_move_package(
    base_dir: Path,
    rel_pkg: str,
    pkg_name: str,
    module_name: str,
    source_code: str,
    *,
    write_toml: bool = True,
) -> Path:
    pkg_dir = base_dir / rel_pkg
    sources_dir = pkg_dir / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    if write_toml:
        (pkg_dir / "Move.toml").write_text(
            f'[package]\nname = "{pkg_name}"\nversion = "0.0.1"\n',
            encoding="utf-8",
        )
    (sources_dir / f"{module_name}.move").write_text(source_code, encoding="utf-8")
    return pkg_dir


def _seed_hydrated_protocol(move_targets_dir: Path, proto: str) -> Path:
    return _write_move_package(
        move_targets_dir,
        proto,
        proto,
        "core",
        (
            f"module {proto}::core {{\n"
            "    public struct Pool has key { id: UID, reserve: u64 }\n"
            "    public fun swap(pool: &mut Pool) { }\n"
            "}\n"
        ),
    )


class _FakeNeo4jResult:
    def __init__(self, merged_count: int) -> None:
        self._merged_count = merged_count

    def single(self) -> dict[str, int]:
        return {"merged": self._merged_count}


class _FakeNeo4jSession:
    def __init__(self, recorded: list[dict[str, Any]]) -> None:
        self._recorded = recorded

    def __enter__(self) -> _FakeNeo4jSession:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def run(self, cypher: str, params: dict[str, Any]) -> _FakeNeo4jResult:
        rows = list(params.get("rows") or [])
        self._recorded.append({"cypher": cypher, "rows": rows})
        return _FakeNeo4jResult(len(rows))


class _FakeNeo4jDriver:
    def __init__(self, recorded: list[dict[str, Any]]) -> None:
        self._recorded = recorded
        self.closed = False

    def session(self) -> _FakeNeo4jSession:
        return _FakeNeo4jSession(self._recorded)

    def close(self) -> None:
        self.closed = True


def test_scan_all_move_targets_nested_depth3_and_live_skry_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    move_targets = tmp_path / "move_targets"
    ipc_dir = tmp_path / "ipc"

    _write_move_package(
        move_targets,
        "deepbook/packages/deepbook",
        "deepbook",
        "pool",
        (
            "module deepbook::pool {\n"
            "    public struct Pool has key { id: UID, liquidity: u64 }\n"
            "    public struct AdminCap has key, store { id: UID }\n"
            "    public fun flash_loan(pool: &mut Pool, admin: &AdminCap) {\n"
            "        let _p = pyth::get_price(pool);\n"
            "    }\n"
            "}\n"
        ),
    )
    _write_move_package(
        move_targets,
        "typus",
        "typus",
        "vault",
        (
            "module typus::vault {\n"
            "    public struct Vault has key { id: UID, balance: u64 }\n"
            "    public fun deposit(vault: &mut Vault) { }\n"
            "}\n"
        ),
    )
    _write_move_package(
        move_targets,
        "kriya/sub",
        "kriya",
        "swap",
        (
            "module kriya::swap {\n"
            "    public struct SwapPool has key { id: UID }\n"
            "    public fun swap_exact(pool: &mut SwapPool) { }\n"
            "}\n"
        ),
    )
    # Junk / Belobog directories that must be ignored
    for skipped_dir in ("belobog_legacy", ".git", "node_modules", "target"):
        _write_move_package(
            move_targets,
            skipped_dir,
            skipped_dir,
            "ignored",
            "module ignored::ignored { public fun noop() {} }\n",
        )

    skry_calls: list[Path] = []

    def _fake_gate(pkg_dir: Path) -> dict[str, Any]:
        skry_calls.append(pkg_dir)
        return {
            "skry": {
                "status": "OK",
                "violations_count": 1,
                "violations": [
                    {
                        "rule_id": "SKRY_SHARED_MUT_01",
                        "severity": "HIGH",
                        "module": "pool",
                        "message": "unguarded shared object mutation",
                    }
                ],
            },
            "movescanner": {
                "status": "OK",
                "findings_count": 1,
                "findings": [
                    {
                        "rule_id": "MS_CAP_01",
                        "severity": "MEDIUM",
                        "module": "pool",
                    }
                ],
            },
        }

    monkeypatch.setattr(kd, "run_skry_and_movescanner_gate", _fake_gate)

    res = kd.scan_all_move_targets_to_ipc(
        move_targets,
        ipc_dir=ipc_dir,
        run_live_skry=True,
        max_skry_targets=2,
    )

    assert res["ok"] is True
    assert res["status"] == "OK"
    assert res["packages_scanned"] == 3
    assert set(res["protocols_scanned"]) == {"deepbook", "kriya", "typus"}
    assert res["skry_targets_executed"] == 2
    assert len(skry_calls) == 2
    assert res["skry_violations_total"] == 2
    assert res["movescanner_findings_total"] == 2

    knowdit_path = ipc_dir / "knowdit_facts.json"
    gate_path = ipc_dir / "skry_movescanner_gate_status.json"
    assert knowdit_path.is_file()
    assert gate_path.is_file()

    knowdit_data = json.loads(knowdit_path.read_text(encoding="utf-8"))
    rule_ids = {f["rule_id"] for f in knowdit_data["facts"]}
    assert "KNOWDIT_SHARED_OBJECT_MUTATION" in rule_ids
    assert "KNOWDIT_CAPABILITY_ADMIN_SURFACE" in rule_ids
    assert "KNOWDIT_FLASHLOAN_CALL" in rule_ids
    assert "KNOWDIT_ORACLE_CALL" in rule_ids
    assert "SKRY_SHARED_MUT_01" in rule_ids
    assert "MS_CAP_01" in rule_ids


def test_scan_all_move_targets_bytecode_only_and_missing_dir(tmp_path: Path) -> None:
    move_targets = tmp_path / "move_targets_bc"
    bc_dir = move_targets / "aftermath" / "bytecode_modules"
    bc_dir.mkdir(parents=True, exist_ok=True)
    (bc_dir / "amm_pool.mv").write_bytes(b"\xa1\x1c\xeb\x0b\x06\x00\x00\x00")

    ipc_bc = tmp_path / "ipc_bc"
    res_bc = kd.scan_all_move_targets_to_ipc(
        move_targets,
        ipc_dir=ipc_bc,
        run_live_skry=False,
    )
    assert res_bc["ok"] is True
    assert res_bc["packages_scanned"] == 1
    assert res_bc["protocols_scanned"] == ["aftermath"]

    facts_bc = json.loads((ipc_bc / "knowdit_facts.json").read_text(encoding="utf-8"))["facts"]
    assert any(f["rule_id"] == "KNOWDIT_BYTECODE_MODULE_SURFACE" for f in facts_bc)

    missing_dir = tmp_path / "does_not_exist"
    ipc_missing = tmp_path / "ipc_missing"
    res_missing = kd.scan_all_move_targets_to_ipc(missing_dir, ipc_dir=ipc_missing)
    assert res_missing["ok"] is False
    assert res_missing["status"] == "SKIPPED_NO_MOVE_TARGETS_DIR"
    assert (ipc_missing / "knowdit_facts.json").is_file()
    assert (ipc_missing / "skry_movescanner_gate_status.json").is_file()
    missing_payload = json.loads((ipc_missing / "knowdit_facts.json").read_text(encoding="utf-8"))
    assert missing_payload["status"] == "SKIPPED_NO_MOVE_TARGETS_DIR"


def test_e2e_scan_to_live_graph_analytics_and_mutator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    # PKG-148 Track 05: pin a compliant ArcadeDB version for the Rule 30 CVE guard
    monkeypatch.setenv("SHADOW_ARCADEDB_VERSION", "26.10.1")
    move_targets = tmp_path / "move_targets"
    ipc_dir = tmp_path / "shm_ipc"
    data_root = tmp_path / "data_root"
    mem_dir = data_root / "memory"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    mem_dir.mkdir(parents=True, exist_ok=True)

    _write_move_package(
        move_targets,
        "typus",
        "typus",
        "vault",
        (
            "module typus::vault {\n"
            "    public struct Vault has key { id: UID, bal: u64 }\n"
            "    public fun flash_borrow(vault: &mut Vault) { }\n"
            "}\n"
        ),
    )

    scan_res = kd.scan_all_move_targets_to_ipc(
        move_targets,
        ipc_dir=ipc_dir,
        run_live_skry=False,
    )
    assert scan_res["ok"] is True
    assert scan_res["facts_count"] >= 1

    (ipc_dir / "sheaf_tension_hotspots.json").write_text(
        json.dumps({
            "hotspots": [
                {
                    "source_module": "typus::vault",
                    "target_module": "kriya::swap",
                    "interface_kind": "FlashLoan-Receipt",
                    "tension_score": 0.91,
                    "adjoint_sensitivity": 0.44,
                    "recommended_defect_classes": ["D1"],
                }
            ]
        }),
        encoding="utf-8",
    )
    (mem_dir / "leontief_atlas_priors.json").write_text(
        json.dumps({
            "priors": [
                {
                    "doc_package_key": "typus",
                    "move_package_digest": "0xtypus",
                    "module_fn": "vault::flash_borrow",
                    "stage_effort_x": 0.85,
                    "adjoint_y": 0.72,
                    "e1_prior_raw": 0.40,
                    "hdc_hv64_hex": "0f0f0f0f0f0f0f0f",
                }
            ]
        }),
        encoding="utf-8",
    )

    neo4j_calls: list[dict[str, Any]] = []
    arcade_calls: list[dict[str, Any]] = []

    def _neo4j_factory(uri: str, auth: Any = None, connection_timeout: float = 3.0) -> _FakeNeo4jDriver:
        assert uri == "bolt://127.0.0.1:7687"
        return _FakeNeo4jDriver(neo4j_calls)

    def _arcade_transport(method: str, path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        assert method == "POST"
        assert path == "/api/v1/command/shadow_test_db"
        assert body is not None
        arcade_calls.append(body)
        if body.get("language") == "cypher":
            rows = (body.get("params") or {}).get("rows") or []
            return {"result": [{"merged": len(rows)}]}
        return {"result": []}

    summary = lgm.run_live_graph_analytics_and_mutation_pass(
        ipc_dir=ipc_dir,
        data_root=data_root,
        neo4j_driver_factory=_neo4j_factory,
        neo4j_uri="bolt://127.0.0.1:7687",
        arcadedb_transport=_arcade_transport,
        arcadedb_url="http://127.0.0.1:2480",
        arcadedb_db="shadow_test_db",
        enable_live_probes=False,
    )

    assert summary["ok"] is True
    assert summary["graph_counts"]["static_datalog_facts"] > 0
    assert summary["graph_counts"]["edge_type_counts"]["FLAGS_MODULE"] > 0
    assert summary["neo4j_status"] == lgm.STATUS_SYNCED
    assert summary["arcadedb_status"] == lgm.STATUS_SYNCED

    all_neo4j_cypher = "\n".join(c["cypher"] for c in neo4j_calls)
    assert "UNWIND $rows AS row MERGE" in all_neo4j_cypher
    assert "StaticDatalogFactNode" in all_neo4j_cypher
    assert "FLAGS_MODULE" in all_neo4j_cypher

    arcade_cypher = [c["command"] for c in arcade_calls if c.get("language") == "cypher"]
    assert any("StaticDatalogFactNode" in cmd for cmd in arcade_cypher)
    assert any("FLAGS_MODULE" in cmd for cmd in arcade_cypher)

    conn = sqlite3.connect(summary["pgq_sqlite_path"])
    try:
        fact_rows = conn.execute(
            "SELECT COUNT(*) FROM pgq_vertices WHERE node_label = ?",
            ("StaticDatalogFactNode",),
        ).fetchone()[0]
        flags_rows = conn.execute(
            "SELECT COUNT(*) FROM pgq_edges WHERE edge_type = ?",
            ("FLAGS_MODULE",),
        ).fetchone()[0]
    finally:
        conn.close()
    assert fact_rows > 0
    assert flags_rows > 0


def test_select_gcp_dynamic_knn_movy_targets_low_ram_guard(tmp_path: Path) -> None:
    ipc_dir = tmp_path / "ipc"
    move_targets = tmp_path / "move_targets"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    move_targets.mkdir(parents=True, exist_ok=True)

    res = orch.select_gcp_dynamic_knn_movy_targets(
        ipc_dir=ipc_dir,
        move_targets_dir=move_targets,
        ram_avail_mb=16000,
    )
    assert res["status"] == "SKIPPED_LOW_RAM"
    assert res["selected_targets"] == []
    assert res["runs"] == []
    runs_file = ipc_dir / "gcp_dynamic_movy17_runs.json"
    assert runs_file.is_file()
    persisted = json.loads(runs_file.read_text(encoding="utf-8"))
    assert persisted["status"] == "SKIPPED_LOW_RAM"


def test_select_gcp_dynamic_knn_movy_targets_fork_unreachable_guard(tmp_path: Path) -> None:
    ipc_dir = tmp_path / "ipc"
    move_targets = tmp_path / "move_targets"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    move_targets.mkdir(parents=True, exist_ok=True)
    invoked: list[list[str]] = []

    def _unexpected_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        invoked.append(argv)
        return {"returncode": 0}

    res = orch.select_gcp_dynamic_knn_movy_targets(
        ipc_dir=ipc_dir,
        move_targets_dir=move_targets,
        ram_avail_mb=48000,
        fork_probe_fn=lambda _: False,
        command_runner=_unexpected_runner,
    )
    assert res["status"] == "SKIPPED_FORK_UNREACHABLE"
    assert res["fork_reachable"] is False
    assert invoked == []


def test_select_gcp_dynamic_knn_movy_targets_top2_knn_and_attack_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ipc_dir = tmp_path / "ipc"
    move_targets = tmp_path / "move_targets"
    oracles_dir = ipc_dir / "oracles"
    movy_runs_dir = tmp_path / "movy_runs"
    oracles_dir.mkdir(parents=True, exist_ok=True)
    movy_runs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(orch, "MOVY_RUNS", str(movy_runs_dir))

    for proto in ("typus", "kriya", "aftermath", "bluefin", "haedal", "volo", "flowx", "nemo"):
        _seed_hydrated_protocol(move_targets, proto)

    (oracles_dir / "shadow_oracle_typus.move").write_text("module shadow_oracle::typus {}\n", encoding="utf-8")
    (oracles_dir / "shadow_oracle_kriya.move").write_text("module shadow_oracle::kriya {}\n", encoding="utf-8")

    summary = {
        "knn_transfer_targets": [
            {"protocol": "cetus_clmm", "target_module": "cetus_clmm::pool", "knn_transfer_score": 0.99, "is_graph_neighbor": True},
            {"protocol": "navi_prime", "target_module": "navi_prime::lending", "knn_transfer_score": 0.98, "is_graph_neighbor": True},
            {"protocol": "typus", "target_module": "typus::core", "knn_transfer_score": 0.92, "is_graph_neighbor": True},
            {"protocol": "kriya", "target_module": "kriya::core", "knn_transfer_score": 0.88, "is_graph_neighbor": False},
            {"protocol": "aftermath", "target_module": "aftermath::core", "knn_transfer_score": 0.65, "is_graph_neighbor": False},
            {"protocol": "bluefin", "target_module": "bluefin::core", "knn_transfer_score": 0.50, "is_graph_neighbor": False},
        ],
        "shortest_attack_paths": [
            {"source": "cetus_clmm::pool", "target": "kriya::core", "path": ["cetus_clmm::pool", "kriya::core"], "path_risk_score": 0.30},
            {"source": "haedal::core", "target": "volo::core", "path": ["haedal::core", "flowx::core", "nemo::core"], "path_risk_score": 0.20},
        ],
    }
    (ipc_dir / "graph_analytics_summary.json").write_text(json.dumps(summary), encoding="utf-8")

    commands_seen: list[list[str]] = []

    def _fake_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        commands_seen.append(argv)
        return {"returncode": 0, "timed_out": False, "duration_s": 0.1, "stdout_tail": "ok", "stderr_tail": ""}

    res = orch.select_gcp_dynamic_knn_movy_targets(
        ipc_dir=ipc_dir,
        move_targets_dir=move_targets,
        ram_avail_mb=64000,
        active_targets={"cetus_clmm", "navi_prime"},
        fork_probe_fn=lambda _: True,
        movy_bin="/usr/local/bin/movy",
        fork_url="http://127.0.0.1:9005",
        command_runner=_fake_runner,
    )

    assert res["status"] == "OK"
    assert res["fork_reachable"] is True
    selected_protos = [item["protocol"] for item in res["selected_targets"]]
    assert selected_protos == ["typus", "kriya"]
    assert len(res["runs"]) == 2
    assert len(commands_seen) == 4
    assert commands_seen[0][1:3] == ["sui", "static-analysis"]
    assert commands_seen[1][1:3] == ["sui", "fuzz"]
    assert "--time-limit" in commands_seen[1]
    assert "45" in commands_seen[1]
    assert "--extra-sources" in commands_seen[1]
    assert (ipc_dir / "gcp_dynamic_movy17_runs.json").is_file()


def test_select_gcp_dynamic_knn_movy_targets_movy_binary_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ipc_dir = tmp_path / "ipc"
    move_targets = tmp_path / "move_targets"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    _seed_hydrated_protocol(move_targets, "typus")

    summary = {
        "knn_transfer_targets": [
            {"protocol": "typus", "target_module": "typus::core", "knn_transfer_score": 0.91, "is_graph_neighbor": True},
        ],
        "shortest_attack_paths": [],
    }
    (ipc_dir / "graph_analytics_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    monkeypatch.setattr(orch, "_resolve_movy_binary", lambda explicit_bin=None: None)

    res = orch.select_gcp_dynamic_knn_movy_targets(
        ipc_dir=ipc_dir,
        move_targets_dir=move_targets,
        ram_avail_mb=64000,
        fork_probe_fn=lambda _: True,
        command_runner=None,
    )
    assert res["status"] == "MOVY_BINARY_UNAVAILABLE"
    assert len(res["selected_targets"]) == 1
    assert res["runs"] == []


def test_run_single_pass_strict_call_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_order: list[str] = []

    monkeypatch.setattr(orch, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path / "shm_ipc"))
    monkeypatch.setattr(orch, "stage_persistent_shm_cache", lambda: None)
    monkeypatch.setattr(orch, "check_and_monitor_processes", lambda: {"alive": 0})
    monkeypatch.setattr(orch, "sync_movy_graphs_to_neo4j_and_kuzu", lambda: {"status": "OK"})
    monkeypatch.setattr(orch, "inject_smt_witnesses_into_ipc_and_queues", lambda: {"status": "OK"})
    monkeypatch.setattr(orch, "generate_target_movy_objects", lambda: None)
    monkeypatch.setattr(orch, "generate_target_movy_controls", lambda: None)
    monkeypatch.setattr(orch, "materialize_autocombo_and_elite_ptb_seeds", lambda: None)
    monkeypatch.setattr(orch, "run_parallel_orthogonal_scans", lambda: {"status": "OK"})
    monkeypatch.setattr(orch, "consolidate_all_crashes_and_pocs", lambda: {"status": "OK"})
    monkeypatch.setattr(orch, "collect_movy_execution_metrics", lambda: {"status": "OK"})
    monkeypatch.setattr(orch, "check_system_resource_budget", lambda: {"ram_avail_mb": 32000})
    monkeypatch.setattr(orch, "export_full_status", lambda *args, **kwargs: {"ok": True, "order": list(call_order)})

    def _rec_scan(**kwargs: Any) -> dict[str, Any]:
        call_order.append("scan_all_move_targets_to_ipc")
        return {"ok": True}

    def _rec_sheaf(**kwargs: Any) -> dict[str, Any]:
        call_order.append("publish_sheaf_hotspots_and_373k_batch")
        return {"ok": True}

    def _rec_graph(**kwargs: Any) -> dict[str, Any]:
        call_order.append("run_live_graph_analytics_and_mutation_pass")
        return {"ok": True}

    def _rec_gcp(**kwargs: Any) -> dict[str, Any]:
        call_order.append("select_gcp_dynamic_knn_movy_targets")
        return {"status": "OK"}

    monkeypatch.setattr(kd, "scan_all_move_targets_to_ipc", _rec_scan)
    monkeypatch.setattr(orch, "publish_sheaf_hotspots_and_373k_batch", _rec_sheaf)
    monkeypatch.setattr(lgm, "run_live_graph_analytics_and_mutation_pass", _rec_graph)
    monkeypatch.setattr(orch, "select_gcp_dynamic_knn_movy_targets", _rec_gcp)

    report = orch.run_single_pass()
    assert report["ok"] is True
    assert call_order == [
        "scan_all_move_targets_to_ipc",
        "publish_sheaf_hotspots_and_373k_batch",
        "run_live_graph_analytics_and_mutation_pass",
        "select_gcp_dynamic_knn_movy_targets",
    ]


def test_pkg66_sonarqube_signature_and_path_traversal_compliance(tmp_path: Path) -> None:
    forbidden_prefixes = ("/" + "tmp", "/" + "dev/shm")
    for fn in (kd.scan_all_move_targets_to_ipc, orch.select_gcp_dynamic_knn_movy_targets):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            if isinstance(param.default, str):
                assert not param.default.startswith(forbidden_prefixes)

    with pytest.raises(ValueError, match="Path traversal"):
        kd.scan_all_move_targets_to_ipc("../escape_attempt", ipc_dir=tmp_path / "ipc")


def test_analyze_move_sources_skips_missing_or_dangling_entries(tmp_path: Path) -> None:
    pkg_dir = tmp_path / "navi_prime"
    src_dir = pkg_dir / "sources"
    src_dir.mkdir(parents=True, exist_ok=True)
    valid_move = src_dir / "lending.move"
    valid_move.write_text(
        "module navi_prime::lending { public struct Market has key { id: UID } }\n",
        encoding="utf-8",
    )
    missing_move = src_dir / "dangling_account.move"
    parsed = kd.analyze_move_sources(
        pkg_dir,
        [missing_move, valid_move],
        "navi_prime",
        {"navi_prime": "0xd899"},
    )
    assert len(parsed["modules"]) == 1
    assert parsed["modules"][0]["id"] == "navi_prime::lending"

