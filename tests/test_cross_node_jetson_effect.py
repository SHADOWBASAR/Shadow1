"""Cross-node/Jetson writer -> reader -> effect contract tests.

All stores are isolated tmp_path canaries.  These are E1 contract/regression
checks only: E2=0, E3=0 and no production/full-loop claim.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest
import pyarrow as pa
import pyarrow.ipc as pa_ipc

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from research.quality_atlas.release_learning import (  # noqa: E402
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from scripts.ops.run_jetson_cuda_leontief_worker import (  # noqa: E402
    read_canonical_leontief_generation,
)
from scripts.ops.sync_jetson_leontief_cross_node import (  # noqa: E402
    _json_arrow_content_binding,
    validate_cross_node_steps,
    discover_evidence_binding,
    export_evidence_lanes,
    import_evidence_lanes,
    read_cross_node_bus,
    run_generation_bound_ucb_effect,
    select_generation_bound_priors,
    sha256_file,
)

CP = 341_905_794
PACKAGE = "0x" + "1" * 64
EVIDENCE_PACKAGE = "0x" + "2" * 64
SNAPSHOT = hashlib.sha256(b"cross-node-canonical").hexdigest()
EVIDENCE_SNAPSHOT = hashlib.sha256(b"cross-node-evidence").hexdigest()
EVIDENCE_GENERATION = {
    "generation_id": compute_leontief_generation_id(EVIDENCE_SNAPSHOT, CP),
    "snapshot_sha256": EVIDENCE_SNAPSHOT,
    "checkpoint_seq": CP,
}


def _schema() -> str:
    text = (REPO_ROOT / "schemas" / "sqlite_ipc_bus_8tables.sql").read_text(encoding="utf-8")
    return text.split("-- ============================================================================\n", 2)[-1]


def _bus(path: Path, *, package_column: bool = False) -> Path:
    con = sqlite3.connect(str(path))
    try:
        con.executescript(_schema())
        if package_column:
            con.execute("ALTER TABLE ipc_closed_loop_receipts ADD COLUMN package_digest TEXT")
        con.commit()
    finally:
        con.close()
    return path


def _canonical(root: Path, *, snapshot: str = SNAPSHOT) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    generation_id = compute_leontief_generation_id(snapshot, CP)
    row = {
        "target_key": "Scallop::pool::swap",
        "doc_package_key": "Scallop",
        "move_package_digest": PACKAGE,
        "module_fn": "pool::swap",
        "primal_effort": 1.0,
        "adjoint_leverage": 2.0,
        "e1_prior_raw": 0.2,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CP,
        "generation_id": generation_id,
        "imported_at": "2026-12-31T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=root / "leontief_atlas_priors.arrow",
        sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=CP,
        snapshot_sha256=snapshot,
        generation_id=generation_id,
        imported_at="2026-12-31T00:00:00+00:00",
    )
    return read_canonical_leontief_generation(root / "leontief_atlas_priors.arrow")


def _dual_graph(path: Path) -> None:
    state = {
        "protocol_nodes": {
            "Scallop::pool::swap": {
                "id": "Scallop::pool::swap", "label": "FunctionNode",
                "graph_plane": "PROTOCOL_GRAPH", "assertion_status": "Extracted",
                "source_ref": "canary", "properties": {
                    "module": "pool", "function": "swap", "protocol": "Scallop",
                },
            },
        },
        "execution_nodes": {
            "EXEC::Revela_Decompiler::Scallop::pool::swap": {
                "id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
                "label": "FrameworkExecutionNode", "graph_plane": "EXECUTION_GRAPH",
                "assertion_status": "Tested", "source_ref": "canary",
                "properties": {
                    "arm": "Revela_Decompiler", "module": "pool", "function": "swap",
                    "protocol": "Scallop",
                },
            },
        },
        "protocol_edges": [{
            "id": "entry", "source_id": "Scallop::pool",
            "target_id": "Scallop::pool::swap", "relation": "HAS_ENTRYPOINT",
            "assertion_status": "Extracted", "created_at": 0,
        }],
        "execution_edges": [{
            "id": "coverage", "source_id": "EXEC::Revela_Decompiler::Scallop::pool::swap",
            "target_id": "Scallop::pool::swap", "relation": "COVERAGE_FRONTIER_EXTENDED_ON",
            "assertion_status": "Tested", "created_at": 1,
        }],
    }
    path.write_text(json.dumps(state), encoding="utf-8")


def _evidence_source(path: Path) -> None:
    _bus(path, package_column=True)
    con = sqlite3.connect(str(path))
    try:
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("run-cross-1", "Z3_cvc5_SMT", "cetus_clmm", "pool::swap", "oracle_lag",
             "UNPROVEN", 0.0, "a" * 64, 1000),
        )
        con.execute(
            "INSERT INTO ipc_closed_loop_receipts (run_id,target,invariant_id,leontief_prior,"
            "ucb_arm,verifier_family,verdict,patched_control,next_decision,payload_sha256,"
            "recorded_at_ms,generation_id,snapshot_sha256,checkpoint_seq,package_digest)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("run-cross-1", "Cetus::pool::swap", "PROP-1", 0.1, "Z3_cvc5_SMT",
             "SMT_QF_BV256_Z3_CVC5", "UNPROVEN", "NOT_RUN", "CONTINUE", "b" * 64,
             1000, EVIDENCE_GENERATION["generation_id"], EVIDENCE_SNAPSHOT, CP, EVIDENCE_PACKAGE),
        )
        con.commit()
    finally:
        con.close()


def _export(source: Path, out: Path) -> dict:
    return export_evidence_lanes(
        source, out, EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE
    )


def _count(bus: Path, table: str) -> int:
    con = sqlite3.connect(str(bus))
    try:
        return int(con.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    finally:
        con.close()


def test_cross_node_reader_imports_real_bound_rows_and_replay_is_idempotent(tmp_path: Path) -> None:
    source = tmp_path / "vm1.sqlite3"
    target = _bus(tmp_path / "vm2.sqlite3")
    _evidence_source(source)
    assert discover_evidence_binding(source)["status"] == "BOUND"
    lanes = tmp_path / "lanes"
    exported = _export(source, lanes)
    assert exported["generation_check"]["status"] == "BOUND"
    observation = json.loads((lanes / exported["lanes"]["observations"]["file"]).read_text())
    assert observation["rows"][0]["package_digest"] == EVIDENCE_PACKAGE
    assert observation["rows"][0]["snapshot_sha256"] == EVIDENCE_SNAPSHOT

    first = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert first["status"] == "IMPORTED"
    assert first["imported"] == 2
    assert first["reader_effect"] is True
    assert first["reader"]["observation_count"] == 1
    assert first["reader"]["receipt_count"] == 1
    assert _count(target, "ipc_framework_observations") == 1
    assert _count(target, "ipc_closed_loop_receipts") == 1

    second = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert second["status"] == "REPLAYED"
    assert second["imported"] == 0
    assert second["duplicates"] == 2
    assert _count(target, "ipc_framework_observations") == 1
    assert _count(target, "ipc_closed_loop_receipts") == 1


def test_cross_node_missing_or_mismatched_generation_and_package_fail_closed(tmp_path: Path) -> None:
    source = tmp_path / "vm1.sqlite3"
    target = _bus(tmp_path / "vm2.sqlite3")
    _evidence_source(source)
    lanes = tmp_path / "lanes"
    _export(source, lanes)
    other = dict(EVIDENCE_GENERATION, snapshot_sha256="f" * 64, generation_id="gen-other")
    mismatch = import_evidence_lanes(lanes, target, other, EVIDENCE_PACKAGE)
    assert mismatch["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert mismatch["imported"] == 0
    package_mismatch = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, PACKAGE)
    assert package_mismatch["status"] == "PACKAGE_MISMATCH_SKIPPED"
    assert _count(target, "ipc_framework_observations") == 0
    assert _count(target, "ipc_closed_loop_receipts") == 0

    # Remove the source binding from every lane: an UNBOUND file is not live input.
    for path in lanes.glob("evidence_*.json"):
        payload = json.loads(path.read_text())
        payload["generation_check"] = {"status": "UNBOUND"}
        path.write_text(json.dumps(payload))
    unbound = import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert unbound["status"] in {"GENERATION_MISMATCH_SKIPPED", "GENERATION_MISSING"}
    assert _count(target, "ipc_framework_observations") == 0


def test_cross_node_conflicting_replay_rolls_back_without_double_effect(tmp_path: Path) -> None:
    source = tmp_path / "vm1.sqlite3"
    target = _bus(tmp_path / "vm2.sqlite3")
    _evidence_source(source)
    lanes = tmp_path / "lanes"
    _export(source, lanes)
    assert import_evidence_lanes(lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)["imported"] == 2
    before = read_cross_node_bus(target)
    con = sqlite3.connect(str(source))
    try:
        con.execute("UPDATE ipc_framework_observations SET observed_delta=0.9 WHERE run_id='run-cross-1'")
        con.commit()
    finally:
        con.close()
    changed_lanes = tmp_path / "changed"
    _export(source, changed_lanes)
    conflict = import_evidence_lanes(changed_lanes, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)
    assert conflict["status"] == "REPLAY_CONFLICT"
    after = read_cross_node_bus(target)
    assert after["observation_count"] == before["observation_count"] == 1
    assert after["receipt_count"] == before["receipt_count"] == 1
    assert after["observations"][0]["observed_delta"] == 0.0


def test_jetson_exact_handoff_is_selected_without_overwriting_divergent_base(tmp_path: Path) -> None:
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    other = _canonical(tmp_path / "other", snapshot=hashlib.sha256(b"other-base").hexdigest())
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    jetson = ipc / "jetson"
    memory.mkdir()
    jetson.mkdir(parents=True)
    (ipc / "leontief_atlas_priors.json").write_bytes((Path(str(other["canonical_export_path"])).with_suffix(".json")).read_bytes())
    for name in ("leontief_atlas_priors.arrow", "leontief_atlas_priors.json"):
        (jetson / name).write_bytes((canonical_root / name).read_bytes())
    (jetson / "jetson_delivery_receipt.json").write_text(json.dumps({
        "canonical_generation_bound": True,
        "generation_id": canonical["generation_id"],
        "snapshot_sha256": canonical["snapshot_sha256"],
        "checkpoint_seq": CP,
        "canonical_export_sha256": canonical["canonical_export_sha256"],
        "arrow_sha256": sha256_file(jetson / "leontief_atlas_priors.arrow"),
        "priors_json_sha256": sha256_file(jetson / "leontief_atlas_priors.json"),
    }))
    _dual_graph(memory / "dual_graph_state.json")
    selected = select_generation_bound_priors(
        canonical_export=Path(str(canonical["canonical_export_path"])),
        memory_dir=memory, ipc_dir=ipc,
    )
    assert selected["status"] == "BOUND"
    assert selected["source"] == "jetson"
    assert selected["base_generation_mismatch"] is True
    assert (ipc / "leontief_atlas_priors.json").read_bytes() == (Path(str(other["canonical_export_path"])).with_suffix(".json")).read_bytes()


def test_cross_node_writer_reader_effect_is_real_and_generation_bound(tmp_path: Path) -> None:
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    jetson = ipc / "jetson"
    memory.mkdir()
    jetson.mkdir(parents=True)
    for name in ("leontief_atlas_priors.arrow", "leontief_atlas_priors.json"):
        (jetson / name).write_bytes((canonical_root / name).read_bytes())
    (jetson / "jetson_delivery_receipt.json").write_text(json.dumps({
        "canonical_generation_bound": True,
        "generation_id": canonical["generation_id"],
        "snapshot_sha256": canonical["snapshot_sha256"],
        "checkpoint_seq": CP,
        "canonical_export_sha256": canonical["canonical_export_sha256"],
        "arrow_sha256": sha256_file(jetson / "leontief_atlas_priors.arrow"),
        "priors_json_sha256": sha256_file(jetson / "leontief_atlas_priors.json"),
    }))
    _dual_graph(memory / "dual_graph_state.json")
    source = tmp_path / "vm1.sqlite3"
    _evidence_source(source)
    lanes = tmp_path / "lanes"
    _export(source, lanes)
    target = _bus(ipc / "shadow_ipc_bus.sqlite3")
    base_before = (jetson / "leontief_atlas_priors.arrow").read_bytes()
    result = run_generation_bound_ucb_effect(
        ipc_dir=ipc, memory_dir=memory,
        canonical_export=Path(str(canonical["canonical_export_path"])),
        evidence_dir=lanes, evidence_generation=EVIDENCE_GENERATION,
        evidence_package_digest=EVIDENCE_PACKAGE, target_bus=target,
        reader_id="canary-vm2", steps=12,
    )
    assert result["status"] == "READER_EFFECT_OK", result
    assert result["writer"]["status"] == "SUCCESS"
    assert result["effect"]["observations_read"] == 1
    assert result["effect"]["receipts_read"] == 1
    assert result["effect"]["assignments_read"] > 0
    assert result["effect"]["reader_receipts_read"] > 0
    assert result["reader"]["ucb"]["checkpoint_seq"] == CP
    assert result["E2"] == 0 and result["E3"] == 0
    assert result["full_loop_accepted"] is False
    assert (jetson / "leontief_atlas_priors.arrow").read_bytes() == base_before


def test_canary_rejects_default_paths_and_unbounded_steps(tmp_path: Path) -> None:
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    canonical = tmp_path / "canonical.arrow"
    target = ipc / "shadow_ipc_bus.sqlite3"
    assert validate_cross_node_steps(None) == 12
    assert validate_cross_node_steps(12) == 12
    for bad in (0, -1, 65):
        result = run_generation_bound_ucb_effect(
            ipc_dir=ipc, memory_dir=memory, canonical_export=canonical,
            target_bus=target, steps=bad,
        )
        assert result["status"] == "INVALID_STEPS"
        assert result["exit_code"] == 2
    missing_target = run_generation_bound_ucb_effect(
        ipc_dir=ipc, memory_dir=memory, canonical_export=canonical, steps=12,
    )
    assert missing_target["status"] == "CANARY_PATH_REJECTED"
    production = run_generation_bound_ucb_effect(
        ipc_dir=Path("/srv/shadow/prod/ipc"), memory_dir=memory,
        canonical_export=canonical, target_bus=Path("/srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3"), steps=12,
    )
    assert production["status"] == "CANARY_PATH_REJECTED"
    assert not (ipc / "cross_node_reader_effect.json").exists()


def test_selected_json_numeric_tamper_fails_even_with_updated_receipt_hash(tmp_path: Path) -> None:
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    jetson = ipc / "jetson"
    memory.mkdir()
    jetson.mkdir(parents=True)
    for name in ("leontief_atlas_priors.arrow", "leontief_atlas_priors.json"):
        (jetson / name).write_bytes((canonical_root / name).read_bytes())
    receipt_path = jetson / "jetson_delivery_receipt.json"
    receipt_path.write_text(json.dumps({
        "canonical_generation_bound": True,
        "generation_id": canonical["generation_id"],
        "snapshot_sha256": canonical["snapshot_sha256"],
        "checkpoint_seq": CP,
        "canonical_export_sha256": canonical["canonical_export_sha256"],
        "arrow_sha256": sha256_file(jetson / "leontief_atlas_priors.arrow"),
        "priors_json_sha256": sha256_file(jetson / "leontief_atlas_priors.json"),
    }))
    _dual_graph(memory / "dual_graph_state.json")
    document_path = jetson / "leontief_atlas_priors.json"
    document = json.loads(document_path.read_text())
    document["priors"][0]["primal_effort"] = float(document["priors"][0]["primal_effort"]) + 99.0
    document_path.write_text(json.dumps(document), encoding="utf-8")
    # Even an attacker who updates the JSON hash in the receipt cannot alter
    # the numeric rows without breaking the independent Arrow comparison.
    receipt = json.loads(receipt_path.read_text())
    receipt["priors_json_sha256"] = sha256_file(document_path)
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    result = select_generation_bound_priors(
        canonical_export=Path(str(canonical["canonical_export_path"])),
        memory_dir=memory, ipc_dir=ipc,
    )
    assert result["status"] == "CONTENT_MISMATCH_SKIPPED"
    assert result["base_arrow_unchanged"] is True
    assert result["candidates"][-1]["content_binding"]["verified"] is False


def test_same_run_id_with_different_generation_is_replay_conflict(tmp_path: Path) -> None:
    source = tmp_path / "vm1.sqlite3"
    target = _bus(tmp_path / "vm2.sqlite3")
    _evidence_source(source)
    lanes_a = tmp_path / "lanes-a"
    _export(source, lanes_a)
    assert import_evidence_lanes(lanes_a, target, EVIDENCE_GENERATION, EVIDENCE_PACKAGE)["imported"] == 2
    generation_b = {
        "generation_id": compute_leontief_generation_id("d" * 64, CP),
        "snapshot_sha256": "d" * 64,
        "checkpoint_seq": CP,
    }
    con = sqlite3.connect(str(source))
    try:
        con.execute(
            "UPDATE ipc_closed_loop_receipts SET generation_id=?,snapshot_sha256=? WHERE run_id='run-cross-1'",
            (generation_b["generation_id"], generation_b["snapshot_sha256"]),
        )
        con.commit()
    finally:
        con.close()
    lanes_b = tmp_path / "lanes-b"
    export_evidence_lanes(source, lanes_b, generation_b, package_digest=EVIDENCE_PACKAGE)
    conflict = import_evidence_lanes(lanes_b, target, generation_b, EVIDENCE_PACKAGE)
    assert conflict["status"] == "REPLAY_CONFLICT"
    assert _count(target, "ipc_framework_observations") == 1
    assert _count(target, "ipc_closed_loop_receipts") == 1
    assert _count(target, "cross_node_evidence_provenance") == 2
    reader = read_cross_node_bus(target, generation=EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE)
    assert reader["observation_count"] == 1
    assert reader["observations"][0]["generation_id"] == EVIDENCE_GENERATION["generation_id"]
    assert reader["observations"][0]["package_digest"] == EVIDENCE_PACKAGE


def test_reader_rejects_rows_without_representable_provenance(tmp_path: Path) -> None:
    target = _bus(tmp_path / "vm2.sqlite3")
    con = sqlite3.connect(str(target))
    try:
        con.execute(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
            ("unbound-observation", "z3", "cetus_clmm", "pool::swap", "oracle",
             "UNPROVEN", 0.0, "a" * 64, 1),
        )
        con.execute(
            "INSERT INTO ipc_closed_loop_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("unbound-receipt", "Cetus::pool::swap", "PROP-1", 0.1, "z3", "z3",
             "UNPROVEN", "NOT_RUN", "CONTINUE", "b" * 64, 1,
             EVIDENCE_GENERATION["generation_id"], EVIDENCE_SNAPSHOT, CP),
        )
        con.commit()
    finally:
        con.close()
    reader = read_cross_node_bus(target, generation=EVIDENCE_GENERATION, package_digest=EVIDENCE_PACKAGE)
    assert reader["observation_count"] == 0
    assert reader["receipt_count"] == 0
    assert reader["reader_effect"] is False


def test_base_json_and_sibling_arrow_tamper_cannot_replace_canonical(tmp_path: Path) -> None:
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    memory.mkdir()
    ipc.mkdir()
    _dual_graph(memory / "dual_graph_state.json")
    base_json = ipc / "leontief_atlas_priors.json"
    base_arrow = ipc / "leontief_atlas_priors.arrow"
    for path in (base_json, base_arrow):
        path.write_bytes((canonical_root / path.name).read_bytes())
    bound = select_generation_bound_priors(
        canonical_export=Path(str(canonical["canonical_export_path"])),
        memory_dir=memory, ipc_dir=ipc,
    )
    assert bound["status"] == "BOUND"
    assert bound["source"] == "base_ipc"

    with base_arrow.open("rb") as stream:
        table = pa_ipc.open_file(stream).read_all()
    values = table.column("primal_effort").to_pylist()
    values[0] = float(values[0]) + 77.0
    table = table.set_column(
        table.schema.get_field_index("primal_effort"), "primal_effort",
        pa.array(values, type=pa.float64()),
    )
    with pa_ipc.new_file(str(base_arrow), table.schema) as writer:
        writer.write_table(table)
    document = json.loads(base_json.read_text())
    document["priors"][0]["primal_effort"] = values[0]
    base_json.write_text(json.dumps(document), encoding="utf-8")
    # The tampered pair is internally consistent; it must still fail because
    # the sibling Arrow is no longer the canonical export bytes.
    assert _json_arrow_content_binding(document, base_json, base_arrow)["verified"] is True
    rejected = select_generation_bound_priors(
        canonical_export=Path(str(canonical["canonical_export_path"])),
        memory_dir=memory, ipc_dir=ipc,
    )
    assert rejected["status"] == "CONTENT_MISMATCH_SKIPPED"
    base_candidate = next(c for c in rejected["candidates"] if c["source"] == "base_ipc")
    assert base_candidate["content_binding"]["canonical_arrow_bound"] is False
    assert rejected["base_arrow_unchanged"] is True


def test_control_math_r2_json_arrow_floats_use_explicit_isclose_tolerances(
    tmp_path: Path,
) -> None:
    """R2 (1): the JSON/Arrow content binding compares floats with
    math.isclose and the explicit module tolerances (rel_tol 1e-9 /
    abs_tol 1e-12): representation noise still verifies, a real numeric
    tamper beyond the tolerances fails closed exactly as before."""
    canonical_root = tmp_path / "canonical"
    canonical = _canonical(canonical_root)
    memory = tmp_path / "memory"
    ipc = tmp_path / "ipc"
    memory.mkdir()
    ipc.mkdir()
    _dual_graph(memory / "dual_graph_state.json")
    base_json = memory / "leontief_atlas_priors.json"
    base_arrow = memory / "leontief_atlas_priors.arrow"
    for path in (base_json, base_arrow):
        path.write_bytes((canonical_root / path.name).read_bytes())

    def _select() -> dict:
        return select_generation_bound_priors(
            canonical_export=Path(str(canonical["canonical_export_path"])),
            memory_dir=memory, ipc_dir=ipc,
        )

    assert _select()["status"] == "BOUND"

    # WITHIN the explicit tolerances: the base JSON row still verifies
    # against the unchanged canonical Arrow bytes.
    document = json.loads(base_json.read_text())
    document["priors"][0]["primal_effort"] = 1.0 + 5e-13
    base_json.write_text(json.dumps(document), encoding="utf-8")
    within = _select()
    assert within["status"] == "BOUND", within
    base_candidate = next(c for c in within["candidates"] if c["source"] == "base_memory")
    assert base_candidate["content_binding"]["verified"] is True

    # NEGATIVE: BEYOND the explicit tolerances the same numeric-tamper
    # contract as before fails closed (no silent acceptance through a wide
    # tolerance), and the base Arrow bytes stay untouched.
    document["priors"][0]["primal_effort"] = 1.0 + 1e-6
    base_json.write_text(json.dumps(document), encoding="utf-8")
    beyond = _select()
    assert beyond["status"] == "CONTENT_MISMATCH_SKIPPED"
    base_candidate = next(c for c in beyond["candidates"] if c["source"] == "base_memory")
    assert base_candidate["content_binding"]["verified"] is False
    assert beyond["base_arrow_unchanged"] is True
