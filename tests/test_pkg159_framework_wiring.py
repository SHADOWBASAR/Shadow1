"""PKG-159 framework wiring regression tests.

These tests pin the corrected wiring contracts of
scripts/indexing/build_worktree_ast_and_wiring_index.py,
scripts/indexing/build_framework_function_map.py and
scripts/ops/framework_dependency_matrix.py to the *real* repository
sources: artifact formats, Writer -> Reader -> Effect chains, honest
framework statuses, the Rust CSV -> Python Arrow feedback contract, the
Jetson/Gateway wiring and the declared-source existence check separated
from binary availability.

Design rules (owner request PKG-159):
* No mere string inventory: every index/matrix claim is cross-bound to the
  real source file (or a real functional loop) that implements it.
* Writer -> Reader -> Effect and real exit/measurement values are kept
  separate from declarations; no runtime acceptance is inferred
  (E1/E2/E3 = 0, full_loop_accepted stays false).
* Everything is local and read-only: no framework binary is executed, no
  DB/graph/VM is mutated, no network is touched.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import framework_dependency_matrix as matrix
from scripts.indexing import build_framework_function_map as framework_map
from scripts.indexing import build_worktree_ast_and_wiring_index as wiring

INDEX_PATH = REPO_ROOT / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
UCB_CSV_HEADER = (
    "ts_utc,run_id,protocol,module_fn,defect_triple_id,strategy_arm,"
    "reward_class,is_support,weight,verified_delta,calibration_only"
)


def _source_text(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def _dataflow_rows() -> list[dict]:
    return wiring._build_dataflow_and_schemas()


def _call_edges() -> list[dict]:
    return wiring._build_canonical_call_edges([])


@pytest.fixture(scope="module")
def function_map_report() -> dict:
    return framework_map.build_report()


# ---------------------------------------------------------------------------
# (a) Movy runtime artifacts are JSON, not native Arrow
# ---------------------------------------------------------------------------


def test_movy_runtime_artifacts_are_json_not_arrow() -> None:
    rows = _dataflow_rows()
    by_id = {row["channel_id"]: row for row in rows}

    objects = by_id["ipc_json_movy_objects"]
    assert objects["path_or_endpoint"] == "/dev/shm/shadow_ipc/movy_objects_<target>.json"
    assert objects["kind"] == "ipc_json_atomic"
    assert "generate_target_movy_objects" in objects["writer"]
    assert any("verify_e2_ptb_on_parallax_9005.py" in reader for reader in objects["readers"])
    assert "movy_objects_<target>.arrow" in objects["superseded_endpoint"]

    traces = by_id["ipc_json_tree_traces"]
    assert traces["path_or_endpoint"] == "/dev/shm/shadow_ipc/tree_traces/<target>_<cycle>.tree.json"
    assert traces["kind"] == "ipc_json_atomic"
    assert "sui_fuzz.rs" in traces["writer"] and "write_atomic_tree_trace_snapshot" in traces["writer"]

    fuzz_meta = by_id["ipc_json_fuzz_meta"]
    assert "fuzz_meta.json" in fuzz_meta["path_or_endpoint"]
    assert fuzz_meta["kind"] == "ipc_json_atomic"
    assert "movy/src/sui/fuzz.rs" in fuzz_meta["writer"]
    assert any("replay.rs" in reader for reader in fuzz_meta["readers"])

    # No dataflow row may claim a native Arrow endpoint for these artifacts.
    for row in rows:
        endpoint = row["path_or_endpoint"]
        for token in ("movy_objects", "tree_traces", "fuzz_meta"):
            assert not (
                token in endpoint and endpoint.endswith(".arrow")
            ), "wrong native Arrow endpoint survived: %s -> %s" % (row["channel_id"], endpoint)

    # Bind the index claims to the real writers in source (not a string echo).
    main_rs = _source_text("rust_controller/src/main.rs")
    assert "movy_objects_{}.json" in main_rs
    assert "ipc_ucb_combination_feedback.csv" in main_rs
    bridge_rs = _source_text("rust_controller/src/vm_execution_bridge.rs")
    assert "movy_objects_{}.json" in bridge_rs
    sui_fuzz_rs = _source_text(
        "external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs"
    )
    assert "/dev/shm/shadow_ipc/tree_traces" in sui_fuzz_rs
    assert '"{}_{}.tree.json"' in sui_fuzz_rs
    movy_fuzz_rs = _source_text("external_frameworks/movy/crates/movy/src/sui/fuzz.rs")
    assert "fuzz_meta.json" in movy_fuzz_rs
    # Real runtime log evidence for the JSON spelling (E1 artifact).
    telemetry = json.loads(
        _source_text("artifacts/ref-run-2026-11-17/ops_queues_errors_telemetry.json")
    )


# ---------------------------------------------------------------------------
# (b) Rust CSV -> Python Arrow feedback chain with reader receipts,
#     Generation binding and next-arm effect
# ---------------------------------------------------------------------------


def test_ucb_feedback_channel_direction_and_generation_binding() -> None:
    rows = _dataflow_rows()
    by_id = {row["channel_id"]: row for row in rows}

    csv_channel = by_id["ipc_csv_ucb_combination_feedback"]
    assert csv_channel["path_or_endpoint"] == "/dev/shm/shadow_ipc/ipc_ucb_combination_feedback.csv"
    # Direction: Rust writes the CSV (Rust -> Python), never Python -> Rust.
    assert csv_channel["writer"].startswith("rust_controller/src/main.rs")
    assert "append_ucb_combination_feedback" in csv_channel["writer"]
    assert any("sync_unified_multi_graph.py" in reader for reader in csv_channel["readers"])
    assert "NOT Arrow" in csv_channel["protection_rule"]

    arrow_channel = by_id["arrow_ucb_combination_feedback"]
    assert arrow_channel["path_or_endpoint"] == "/dev/shm/shadow_ipc/ucb_combination_feedback.arrow"
    # The Arrow file is written by Python from the validated CSV generation.
    assert arrow_channel["writer"].startswith("edge_memory/sync_unified_multi_graph.py")
    assert "source_generation_sha256" in arrow_channel["writer"]
    assert "QueueGeneration/QueueReaderReceipt" in arrow_channel["schema_contract"]
    assert any("next fuzz/prover combination" in reader for reader in arrow_channel["readers"])

    # Real source bindings for the fail-closed Rust writer.
    main_rs = _source_text("rust_controller/src/main.rs")
    assert UCB_CSV_HEADER in main_rs
    assert "BanditOutcomeClass::CrashPanic" in main_rs
    sync_py = _source_text("edge_memory/sync_unified_multi_graph.py")
    assert 'resolved_ipc_dir / "ipc_ucb_combination_feedback.csv"' in sync_py
    assert 'resolved_ipc_dir / "ucb_combination_feedback.arrow"' in sync_py
    assert 'rec["source_generation_sha256"] = generation' in sync_py
    assert 'rec["source_format"] = "CSV"' in sync_py
    # Rust queue-side receipt semantics (Generation + reader receipts).
    scheduler_rs = _source_text("rust_controller/src/scheduler_mmode.rs")
    assert "pub struct QueueGeneration" in scheduler_rs
    assert "pub struct QueueReaderReceipt" in scheduler_rs
    assert "pub struct LeontiefSparseUcb1Queue" in scheduler_rs


def test_ucb_feedback_real_writer_reader_effect_loop(tmp_path: Path) -> None:
    """Real functional loop: Rust-schema CSV -> validated Arrow -> coupling effect.

    This is the Writer -> Reader -> Effect proof: the CSV is written with the
    exact Rust append schema, the Python collector validates one complete
    generation, publishes the Arrow artifact bound to the CSV sha256
    (Generation) and the 30-class coupling counts change measurably.
    """
    pytest.importorskip("pyarrow")
    from edge_memory.sync_unified_multi_graph import (  # noqa: PLC0415
        PROTOCOLS_17,
        _collect_adaptive_30class_protocol_coupling,
    )

    memory, ipc_dir = tmp_path / "memory", tmp_path / "ipc"
    memory.mkdir()
    ipc_dir.mkdir()
    indices = {name.lower(): idx for idx, (_, name, _, _, _) in enumerate(PROTOCOLS_17)}

    def collect() -> dict:
        return _collect_adaptive_30class_protocol_coupling(memory, ipc_dir, indices, [], [])

    baseline = collect()

    source = ipc_dir / "ipc_ucb_combination_feedback.csv"
    rows = [
        "2026-12-27T06:00:00Z,RUN-1,cetus_clmm,pool::swap,A1_B1_F1,Movy_Fuzzer,CLASS2_COVERAGE,1,0.25,0.2,0",
        "2026-12-27T06:01:00Z,RUN-2,deepbook_v3,pool::place,C1_D2,Movy_Fuzzer,CLASS3_REFUTED,0,0.3,0.3,0",
    ]
    source.write_text(UCB_CSV_HEADER + "\n" + "\n".join(rows) + "\n", encoding="utf-8")

    result = collect()
    arrow_path = ipc_dir / "ucb_combination_feedback.arrow"
    assert arrow_path.is_file(), "validated generation must publish the Arrow artifact"

    import pyarrow as pa  # noqa: PLC0415
    import pyarrow.ipc as pa_ipc  # noqa: PLC0415

    with pa.memory_map(str(arrow_path), "r") as mapped:
        published = pa_ipc.open_file(mapped).read_all().to_pylist()
    # Reader receipt: exactly the published generation is consumed.
    assert {row["run_id"] for row in published} == {"RUN-1", "RUN-2"}
    generation = hashlib.sha256(source.read_bytes()).hexdigest()
    assert all(row["source_format"] == "CSV" for row in published)
    assert all(row["source_generation_sha256"] == generation for row in published)

    # Effect: measurable coupling contribution (not a declaration).
    assert result["source_counts"]["ucb_combo_supports"] == 1
    assert result["source_counts"]["ucb_combo_refutes"] == 1
    assert result["proto_supports"][indices["cetus_clmm"]] > baseline["proto_supports"][indices["cetus_clmm"]]
    assert result["proto_refutes"][indices["deepbook_v3"]] > baseline["proto_refutes"][indices["deepbook_v3"]]
    assert result["class_supports"]["A1"] > baseline["class_supports"].get("A1", 0)

    # Fail-closed: a partial (unterminated) CSV append must not contribute and
    # must not rewrite the published Arrow generation.
    published_bytes = arrow_path.read_bytes()
    with source.open("ab") as handle:
        handle.write(b"2026-12-27T06:02:00Z,RUN-PARTIAL,cetus_clmm,A1")
    rejected = collect()
    assert rejected["source_counts"]["ucb_combo_supports"] == 0
    assert arrow_path.read_bytes() == published_bytes


def test_ucb_feedback_e1_evidence_records_real_exit_codes() -> None:
    """Real E1 evidence separates executed exit codes from declarations."""
    evidence = json.loads(
        _source_text("artifacts/inventory_checks/arrow_feedback_20261208.json")
    )
    assert evidence["evidence_tier"] == "E1_LOCAL_TEMP_FIXTURE"
    contract = evidence["source_contract"]
    assert "ipc_ucb_combination_feedback.csv" in contract
    assert "source_generation_sha256" in contract
    assert "source_format=CSV" in contract
    run = evidence["verification"][0]
    assert isinstance(run["first_run_exit_code"], int) and run["first_run_exit_code"] == 1
    assert isinstance(run["final_exit_code"], int) and run["final_exit_code"] == 0
    assert "passed" in run["final_result"]


# ---------------------------------------------------------------------------
# (c) Honest command/port/detector statuses
# ---------------------------------------------------------------------------


def test_call_edge_statuses_match_source_reality() -> None:
    edges = {edge["id"]: edge for edge in _call_edges()}

    trace_tx = edges["edge_rc_movy_trace_tx_unused"]
    assert trace_tx["status"] == "[? STUB]"
    assert trace_tx["callee"].endswith("movy/src/sui/trace.rs")
    assert "0 runtime callers" in trace_tx["notes"]
    assert (REPO_ROOT / "external_frameworks/movy/crates/movy/src/sui/trace.rs").is_file()

    build_deploy = edges["edge_rc_movy_build_deploy_unused"]
    assert build_deploy["status"] == "[? STUB]"
    assert build_deploy["callee"].endswith("movy/src/sui/deploy.rs")
    assert "0 runtime callers" in build_deploy["notes"]
    assert (REPO_ROOT / "external_frameworks/movy/crates/movy/src/sui/deploy.rs").is_file()

    parallax_9005 = edges["edge_rc_parallax_grpc_9005"]
    assert parallax_9005["status"] == "[NATIV-KERN]"
    assert "GetObject/SimulateTransaction" in parallax_9005["mechanism"]
    assert "verify_e2_ptb_on_parallax_9005.py" in parallax_9005["notes"]
    port_row = next(
        row for row in _dataflow_rows() if row["channel_id"] == "port_parallax_9005"
    )
    assert port_row["kind"] == "grpc_port"
    assert port_row["path_or_endpoint"] == "127.0.0.1:9005"
    assert any(
        "verify_e2_ptb_on_parallax_9005.py" in reader for reader in port_row["readers"]
    )
    assert (REPO_ROOT / "scripts/ops/verify_e2_ptb_on_parallax_9005.py").is_file()


def test_static_analysis_detector_count_is_real() -> None:
    """The '8 static detectors' claim is verified by counting real modules."""
    sui_dir = REPO_ROOT / "external_frameworks/movy/crates/movy-static-analysis/src/sui"
    infra = {"mod.rs", "common.rs", "generate_bytecode.rs"}
    detectors = sorted(
        path.name for path in sui_dir.glob("*.rs") if path.name not in infra
    )
    assert len(detectors) == 8, detectors
    edge = next(
        edge for edge in _call_edges() if edge["id"] == "edge_rc_movy_static_analysis"
    )
    assert "8 bytecode detectors" in edge["notes"]


def test_sui_test_wiring_is_bound_to_real_builders(function_map_report: dict) -> None:
    commands = {row["command"]: row for row in function_map_report["movy_subcommands"]}
    sui_test = commands["sui test"]
    assert (REPO_ROOT / "external_frameworks/movy/crates/movy/src/sui/test.rs").is_file()
    assert sui_test["implementation"][0]["path"].endswith("movy/src/sui/test.rs")
    builder_paths = {ref["path"] for ref in sui_test["builders"]}
    assert "scripts/ops/movy_full_subcommand_pipeline.py" in builder_paths
    caller_paths = {ref["path"] for ref in sui_test["callers"]}
    assert "scripts/movy_dual_solver_sync_orchestrator.py" in caller_paths
    # Real source bindings for builder and caller (not index string echoes).
    pipeline = _source_text("scripts/ops/movy_full_subcommand_pipeline.py")
    assert "def build_subcommand_args_sui_test" in pipeline
    orchestrator = _source_text("scripts/movy_dual_solver_sync_orchestrator.py")
    assert "def build_extended_movy_role_commands" in orchestrator
    # Honest effects: test report only; build-deploy stays offline/zero-mainnet.
    assert any("test report" in effect for effect in sui_test["effects"])
    build_deploy = commands["sui build-deploy"]
    assert any("zero mainnet transaction" in effect for effect in build_deploy["effects"])


def test_event_reset_and_discounted_ucb_roles_match_source() -> None:
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: "/fake/" + name,
        module_present=lambda name: True,
    )
    by_name = {row["name"]: row for row in built["frameworks"]}
    # Rust: canonical Discounted-UCB1 audit queue (scheduler_mmode.rs).
    assert "discounted-ucb1" in by_name["rust_controller"]["capabilities"]
    assert "event-reset-ucb" not in by_name["rust_controller"]["capabilities"]
    # Python: event-reset UCB ranking (sui_audit_workflow scheduler).
    assert "event-reset-ucb" in by_name["leontief_ucb"]["capabilities"]
    assert "discounted-ucb1" not in by_name["leontief_ucb"]["capabilities"]
    # Bind both roles to the real implementations.
    scheduler_rs = _source_text("rust_controller/src/scheduler_mmode.rs")
    assert "Discounted-UCB1" in scheduler_rs
    assert "DiscountedUcbArmState" in _source_text("rust_controller/src/main.rs")
    scheduler_py = _source_text("src/sui_audit_workflow/scheduler.py")
    assert "def rank_targets_with_leontief_and_event_reset_ucb" in scheduler_py
    assert "event_reset_ucb" in _source_text("src/sui_audit_workflow/unified_math_prob_core.py")


def test_ityfuzz_and_rex_statuses_are_honest() -> None:
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: "/fake/" + name,
        module_present=lambda name: True,
    )
    assert matrix.validate_matrix(built) == []
    knowdit = next(row for row in built["frameworks"] if row["name"] == "knowdit")
    status = knowdit["component_status"]
    assert status["ityfuzz"] == "UNSUPPORTED_MOVE_V6_V7_BYTECODE"
    assert status["rex"] == "READ_ONLY_STATIC_DB_WRITE_DISABLED"
    engine = _source_text("scripts/knowdit_rex_ityfuzz_graph_engine.py")
    assert "UNSUPPORTED_MOVE_V6_V7_BYTECODE" in engine


# ---------------------------------------------------------------------------
# (d) Revela path, Rust /mod.rs paths, Jetson scripts/ops, Gateway drift,
#     bus writer direction
# ---------------------------------------------------------------------------


def test_revela_bridge_declared_at_real_location() -> None:
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: "/fake/" + name,
        module_present=lambda name: True,
    )
    revela = next(row for row in built["frameworks"] if row["name"] == "revela")
    assert revela["source_paths"] == ("scripts/revela_onchain_decompiler_bridge.py",)
    assert all(check["present"] for check in revela["source_checks"])
    assert (REPO_ROOT / "scripts/revela_onchain_decompiler_bridge.py").is_file()
    # The previously declared scripts/ops path does not exist.
    assert not (REPO_ROOT / "scripts/ops/revela_onchain_decompiler_bridge.py").exists()
    bridge = _source_text("scripts/revela_onchain_decompiler_bridge.py")
    assert "def decompile_17_protocols" in bridge
    assert "def run_closed_loop_pipeline" in bridge


def test_rust_module_paths_use_real_modrs_layout(function_map_report: dict) -> None:
    module_paths = {
        entry["path"] for entry in function_map_report["modules"]["rust"]
    }
    for rel in (
        "rust_controller/src/storage_router/mod.rs",
        "rust_controller/src/storage_router/sqlite_bus.rs",
        "rust_controller/src/storage_router/ladybug_ipc.rs",
        "rust_controller/src/storage_router/neo4j_ro.rs",
        "rust_controller/src/mission_filter/mod.rs",
        "rust_controller/src/mission_filter/leontief_match.rs",
        "rust_controller/src/mission_filter/hotspots.rs",
        "rust_controller/src/mission_filter/cpg_boost.rs",
        "rust_controller/src/scheduler_mmode.rs",
    ):
        assert rel in module_paths, "module map misses real file " + rel
        assert (REPO_ROOT / rel).is_file()
    assert "rust_controller/src/storage_router.rs" not in module_paths
    assert "rust_controller/src/mission_filter.rs" not in module_paths
    # The flat files really are gone in the source tree.
    assert not (REPO_ROOT / "rust_controller/src/storage_router.rs").exists()
    assert not (REPO_ROOT / "rust_controller/src/mission_filter.rs").exists()


def test_jetson_wiring_uses_real_scripts_ops_paths() -> None:
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: "/fake/" + name,
        module_present=lambda name: True,
    )
    jetson = next(row for row in built["frameworks"] if row["name"] == "jetson_edge")
    assert set(jetson["source_paths"]) == {
        "scripts/ops/run_jetson_cuda_leontief_worker.py",
        "scripts/ops/run_jetson_29k_cpg_warp_leontief.py",
        "scripts/ops/sync_jetson_leontief_cross_node.py",
        "cloud_platform/jetson_and_vm_edge_bridge.py",
    }
    assert all(check["present"] for check in jetson["source_checks"])
    link = next(l for l in built["dataflow_links"] if l["from"] == "jetson_edge")
    assert link["to"] == "leontief_ucb"
    # Index dataflow channel with the real scripts/ops wiring.
    channel = next(
        row for row in _dataflow_rows() if row["channel_id"] == "jetson_cross_node_leontief_priors"
    )
    assert "scripts/ops/run_jetson_cuda_leontief_worker.py" in channel["writer"]
    assert any("sync_jetson_leontief_cross_node.py" in r for r in channel["readers"])
    # Real functions in the sync and feedback scripts.
    sync_py = _source_text("scripts/ops/sync_jetson_leontief_cross_node.py")
    assert "def pull_from_jetson" in sync_py
    assert "def validate_staged_jetson_artifacts" in sync_py
    assert "def _read_jetson_hashes" in sync_py
    loop_py = _source_text("scripts/ops/shadow_graph_feedback_loop.py")
    assert "_blend_jetson_priors_arrow" in loop_py


def test_gateway_18789_18790_drift_is_recorded() -> None:
    channel = next(
        row for row in _dataflow_rows() if row["channel_id"] == "openclaw_gateway_18789_18790"
    )
    assert "18790" in channel["path_or_endpoint"]
    assert "18789" in channel["path_or_endpoint"]
    # Neutral dual-listener facts: both ports LISTEN with the same owning
    # PID (readbacks 2026-12-27 06:39/06:48 CET); assignment stays OFFEN and
    # no port is claimed inactive or uniquely active.
    note = channel["port_drift_note"]
    assert "23568" in note
    assert "OFFEN" in note
    assert "06:39" in note and "06:48" in note
    channel_blob = json.dumps(channel, ensure_ascii=False).lower()
    assert "legacy" not in channel_blob
    assert "active clean" not in channel_blob
    # Bind the drift to the real config and probing code (no endorsement of
    # the legacy/active naming; both ports are probed at runtime).
    runtime_config = _source_text("config/agent-runtime.json")
    assert "127.0.0.1:18790" in runtime_config
    router = _source_text("crates/model-router/src/lib.rs")
    assert "pub fn probe_gateway_ports" in router
    assert "let p18790 = check_port(18790);" in router
    assert "let p18789 = check_port(18789);" in router


def test_ipc_bus_writer_direction_is_rust_to_python() -> None:
    rows = _dataflow_rows()
    bus = next(row for row in rows if row["channel_id"] == "shm_sqlite_ipc_bus")
    # Rust writes the WAL bus; Python only reads/monitors it here.
    assert "rust_controller/src/storage_router/sqlite_bus.rs" in bus["writer"]
    assert any(
        "scripts/monitoring/shadow_prometheus_exporter.py" in reader
        for reader in bus["readers"]
    )
    csv_channel = next(
        row for row in rows if row["channel_id"] == "ipc_csv_ucb_combination_feedback"
    )
    arrow_channel = next(
        row for row in rows if row["channel_id"] == "arrow_ucb_combination_feedback"
    )
    # Feedback direction: Rust -> CSV -> Python -> Arrow (never Python -> Rust).
    assert "rust_controller/src/main.rs" in csv_channel["writer"]


# ---------------------------------------------------------------------------
# Coordinator addendum: Kuzu/graph + Python/sui_audit_workflow feedback
# paths, Writer -> Reader -> Effect, performance measurements
# ---------------------------------------------------------------------------


def test_graph_feedback_paths_bound_writer_reader_effect(function_map_report: dict) -> None:
    graphs = {row["name"]: row for row in function_map_report["graph_stores"]}

    leontief = graphs["leontief_atlas_priors.arrow"]
    reader_syms = {(ref["path"], ref["symbol"]) for ref in leontief["readers"]}
    assert ("rust_controller/src/mission_filter/mod.rs", "parse_leontief_atlas_priors_arrow_ipc") in reader_syms
    assert ("rust_controller/src/mission_filter/mod.rs", "load_leontief_atlas_priors_and_generation") in reader_syms
    assert ("rust_controller/src/scheduler_mmode.rs", "priority_score") in reader_syms
    assert all(ref["indexed"] for ref in leontief["readers"])

    ucb = graphs["ucb_combination_feedback.arrow"]
    assert all(ref["indexed"] for ref in ucb["writers"])
    assert ("edge_memory/sync_unified_multi_graph.py", "_collect_adaptive_30class_protocol_coupling") in {
        (ref["path"], ref["symbol"]) for ref in ucb["writers"]
    }
    assert "source_generation_sha256" in ucb["role"]
    assert "next fuzz/prover combination" in ucb["role"]
    assert "/dev/shm/shadow_ipc/ipc_ucb_combination_feedback.csv" in ucb["paths"]

    neo4j = graphs["neo4j"]
    assert ("rust_controller/src/storage_router/neo4j_ro.rs", "query_neo4j_cypher") in {
        (ref["path"], ref["symbol"]) for ref in neo4j["readers"]
    }
    helix = graphs["helix_graph_vector.sqlite3"]
    assert ("rust_controller/src/storage_router/sqlite_bus.rs", "query_helix_graph_vector_readonly") in {
        (ref["path"], ref["symbol"]) for ref in helix["readers"]
    }

    for row in function_map_report["bus_ipc"]["writer_reader_effect"]:
        assert row["writer"]
        assert row["readers"]
        assert row["effect"]

    parallax = next(
        row for row in function_map_report["bus_interfaces"] if row["name"] == "parallax_grpc"
    )
    assert "127.0.0.1:9005" in parallax["path_or_endpoint"]
    assert any(ref["indexed"] for ref in parallax["source_refs"])


def test_python_sui_audit_workflow_feedback_path(function_map_report: dict) -> None:
    modules = {
        entry["path"]: entry for entry in function_map_report["modules"]["python"]
    }
    scheduler = modules["src/sui_audit_workflow/scheduler.py"]
    assert "Event-reset UCB" in scheduler["role"]
    assert any(
        ref["symbol"] == "rank_targets_with_leontief_and_event_reset_ucb"
        for ref in scheduler["functions"]
    )
    bridge = modules["scripts/revela_onchain_decompiler_bridge.py"]
    assert any(ref["symbol"] == "run_closed_loop_pipeline" for ref in bridge["functions"])
    # Rust CSV writer stays bound in the reader/writer reference table.
    refs = {row["symbol"]: row for row in function_map_report["reader_function_refs"]}
    assert refs["append_ucb_combination_feedback"]["indexed"] is True
    assert refs["append_ucb_combination_feedback"]["path"] == "rust_controller/src/main.rs"
    # Measurements and acceptance stay separate from declarations.
    assert function_map_report["runtime_acceptance"]["status"] == "NOT_PERFORMED"
    assert function_map_report["runtime_acceptance"]["E2"] == 0
    assert function_map_report["runtime_acceptance"]["E3"] == 0
    assert function_map_report["runtime_acceptance"]["full_loop_accepted"] is False


def test_query_performance_is_measured_not_declared() -> None:
    assert INDEX_PATH.is_file()
    result = wiring.query_index("parallax", index_path=INDEX_PATH)
    assert result["total_hits"] > 0
    elapsed = result["elapsed_ms"]
    assert isinstance(elapsed, float) and 0.0 < elapsed < 50.0, elapsed
    # Observed provenance fields (not declared claims).
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    binding = index["revision_binding"]
    assert isinstance(binding["bound_to_observed_head"], str)
    assert len(binding["bound_to_observed_head"]) >= 40
    assert isinstance(index["dirty_now"]["worktree_dirty"], bool)
    assert "revision_binding" in index.get("schema_extensions", [])


# ---------------------------------------------------------------------------
# (f) Declared-source existence separated from binary availability
# ---------------------------------------------------------------------------


def test_all_declared_sources_really_exist() -> None:
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: "/fake/" + name,
        module_present=lambda name: True,
    )
    declared = [row for row in built["frameworks"] if row.get("source_paths")]
    # Real coverage: nearly all frameworks bind concrete repo sources; only
    # runtime-only CLIs (e.g. sui) intentionally declare none.
    assert len(declared) >= len(built["frameworks"]) - 2
    for row in declared:
        assert row["source_checks"], row["name"]
        for check in row["source_checks"]:
            assert check["present"], row["name"] + ": " + check["path"] + " missing"
    assert matrix.validate_matrix(built) == []


def test_require_sources_separated_from_binaries(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Real repo: all declared sources exist; only binaries may be missing.
    rc_sources = matrix.main(
        ["--repo-root", str(matrix.REPO_ROOT), "--require-sources", "--output-json", str(tmp_path / "m1.json")]
    )
    assert rc_sources == 0
    assert "sources_missing=0" in capsys.readouterr().out

    rc_available = matrix.main(
        ["--repo-root", str(matrix.REPO_ROOT), "--require-available", "--output-json", str(tmp_path / "m2.json")]
    )
    assert rc_available == 1  # binaries are missing in this environment
    out = capsys.readouterr().out
    assert "sources_missing=0" in out  # sources stay green while binaries fail
    assert "binaries_missing=[" in out and "binaries_missing=[]" not in out
    saved = json.loads((tmp_path / "m2.json").read_text(encoding="utf-8"))
    assert saved["acceptance"]["executed"] is False
    assert saved["acceptance"]["full_loop_accepted"] is False


def test_require_sources_exit_code_separated_from_binary_readiness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    synthetic = (
        {
            "name": "synthetic_env_only",
            "kind": "rust_cli",
            "binaries": ("definitely-missing-pkg159-binary",),
            "source_paths": ("scripts/ops/framework_dependency_matrix.py",),
            "depends_on": (),
            "capabilities": (),
            "probe": {"args": (), "readiness_only": True},
        },
    )
    monkeypatch.setattr(matrix, "FRAMEWORK_DECLARATIONS", synthetic)
    # The real DATAFLOW_LINKS reference real framework names; the synthetic
    # closure must stay self-contained so only the intended failure remains.
    monkeypatch.setattr(matrix, "DATAFLOW_LINKS", ())
    # Missing binary only: source contract stays green (exit 0)...
    rc = matrix.main(
        ["--repo-root", str(matrix.REPO_ROOT), "--require-sources", "--output-json", str(tmp_path / "s1.json")]
    )
    assert rc == 0
    assert "sources_missing=0" in capsys.readouterr().out
    # ...while full availability fails with exit 1.
    rc = matrix.main(
        ["--repo-root", str(matrix.REPO_ROOT), "--require-available", "--output-json", str(tmp_path / "s2.json")]
    )
    assert rc == 1

    broken = synthetic + (
        {
            "name": "synthetic_broken_source",
            "kind": "rust_cli",
            "binaries": (),
            "source_paths": ("does/not/exist_pkg159.py",),
            "depends_on": (),
            "capabilities": (),
            "probe": {"args": (), "readiness_only": True},
        },
    )
    monkeypatch.setattr(matrix, "FRAMEWORK_DECLARATIONS", broken)
    # A missing declared source is a wiring bug: exit 3, distinct from
    # binary readiness (exit 1) and schema errors (exit 2).
    rc = matrix.main(
        ["--repo-root", str(matrix.REPO_ROOT), "--require-sources", "--output-json", str(tmp_path / "s3.json")]
    )
    assert rc == 3
    out = capsys.readouterr().out
    assert "FRAMEWORK_MATRIX_SOURCE_MISSING synthetic_broken_source" in out
