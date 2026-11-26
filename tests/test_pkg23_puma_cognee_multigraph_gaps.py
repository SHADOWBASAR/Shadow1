"""PKG-23 memory tests; all persistence lives strictly inside tmp_path."""
import json
import sqlite3
from pathlib import Path

from edge_memory.cognee_ecl_pipeline import CogneeEclPipeline
from edge_memory.jetson_shadow_daemon import verify_memory_layers_readonly
from edge_memory.sync_unified_multi_graph import verify_multi_graph_parity
from edge_memory.puma_symbolic_engine import PumaSymbolicEngine, StructDef, PtbCommand


def test_cognee_filters_synthetic_arms_and_exports_only_production(tmp_path):
    pipeline = CogneeEclPipeline(storage_path=str(tmp_path / "cognee_feedback.json"))
    raw = {"run_id": "real-1", "property_status": "CONTRADICTED", "error_message": "oracle contradiction"}
    before = (tmp_path / "cognee_feedback.json").exists()
    _, _, filtered = pipeline.execute_ecl_cycle(raw, strategy_arm="test_movy")
    assert filtered["status"] == "SYNTHETIC_ARM_IGNORED"
    assert pipeline.get_strategy_penalty("test_movy") == 0.0
    assert (tmp_path / "cognee_feedback.json").exists() == before
    pipeline.execute_ecl_cycle({**raw, "run_id": "real-2"}, strategy_arm="Movy_Concolic")
    snapshot = pipeline.export_ucb_penalty_snapshot()
    assert -0.40 <= snapshot["Movy_Concolic"] <= -0.15
    assert "test_movy" not in snapshot
    assert pipeline.engine.strategy_penalties["Movy_Concolic"] == snapshot["Movy_Concolic"]


def _memory_fixture(tmp_path: Path, penalty: float = -0.15) -> Path:
    memory = tmp_path / "data" / "memory"
    memory.mkdir(parents=True)
    with sqlite3.connect(memory / "asi_arch_memory.db") as conn:
        conn.execute("CREATE TABLE graph_nodes (node_id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO graph_nodes VALUES ('n1')")
        conn.execute("CREATE TABLE cognee_arm_penalties (strategy_arm TEXT, cumulative_penalty REAL)")
        conn.execute("INSERT INTO cognee_arm_penalties VALUES ('Movy_Concolic', ?)", (penalty,))
    (memory / "cognee_feedback.json").write_text(json.dumps({"strategy_penalties": {"Movy_Concolic": penalty}}))
    (memory / "move_rules.metta").write_text("(= (test) True)\n")
    return memory


def test_readonly_parity_and_daemon_never_mutate_fixture(tmp_path):
    memory = _memory_fixture(tmp_path)
    db = memory / "asi_arch_memory.db"
    before = db.read_bytes()
    report = verify_multi_graph_parity(memory)
    daemon = verify_memory_layers_readonly(tmp_path)
    assert report["status"] == "PARITY"
    assert report["sqlite_counts"]["graph_nodes"] == 1
    assert daemon["multi_graph"]["parity"] is True
    assert daemon["puma_rules_present"]
    assert db.read_bytes() == before


def test_readonly_parity_fail_closed_when_missing_or_mismatched(tmp_path):
    assert verify_multi_graph_parity(tmp_path)["status"] == "UNAVAILABLE"
    assert not (tmp_path / "asi_arch_memory.db").exists()
    memory = _memory_fixture(tmp_path)
    (memory / "cognee_feedback.json").write_text(json.dumps({"strategy_penalties": {"Movy_Concolic": -0.4}}))
    assert verify_multi_graph_parity(memory)["status"] == "MISMATCH"


def test_existing_puma_rules_in_isolated_copy(tmp_path):
    source = Path(__file__).resolve().parents[1] / "edge_memory" / "move_rules.metta"
    copied = tmp_path / "move_rules.metta"
    copied.write_bytes(source.read_bytes())
    puma = PumaSymbolicEngine(metta_file_path=str(copied))
    receipt = StructDef(name="FlashReceipt", abilities=set())
    commands = [PtbCommand(0, "MoveCall", "navi", "borrow_flash", ["1"], ["FlashReceipt"]),
                PtbCommand(1, "MoveCall", "navi", "repay_flash", ["FlashReceipt"], [])]
    assert puma.check_hot_potato_linearity(receipt, commands).verdict
