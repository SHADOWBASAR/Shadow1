"""Rust CSV -> validated atomic Arrow -> 30-class coupling (local E1 only)."""
import csv
import hashlib
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as ipc

from edge_memory.sync_unified_multi_graph import PROTOCOLS_17, _collect_adaptive_30class_protocol_coupling

COLUMNS = ("ts_utc", "run_id", "protocol", "module_fn", "defect_triple_id", "strategy_arm",
           "reward_class", "is_support", "weight", "verified_delta", "calibration_only")


def _collect(memory, ipc_dir):
    indices = {name.lower(): idx for idx, (_, name, _, _, _) in enumerate(PROTOCOLS_17)}
    return _collect_adaptive_30class_protocol_coupling(memory, ipc_dir, indices, [], []), indices


def _row(**changes):
    row = dict(zip(COLUMNS, ("2026-12-08T22:00:00Z", "RUN-1", "cetus_clmm", "pool::swap",
                              "A1_B1_F1", "Movy_Fuzzer", "CLASS2_COVERAGE", "1", "0.25", "0.2", "0")))
    row.update(changes)
    return row


def _write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _arrow(path):
    with pa.memory_map(str(path), "r") as mapped:
        return ipc.open_file(mapped).read_all().to_pylist()


def test_real_csv_arrow_reopen_and_causal_coupling(tmp_path: Path):
    memory, ipc_dir = tmp_path / "memory", tmp_path / "ipc"
    memory.mkdir()
    ipc_dir.mkdir()
    baseline, indices = _collect(memory, ipc_dir)
    source = ipc_dir / "ipc_ucb_combination_feedback.csv"
    _write(source, [_row(), _row(run_id="RUN-2", protocol="deepbook_v3", module_fn="pool::place",
                               defect_triple_id="C1_D2", reward_class="CLASS3_REFUTED", is_support="0",
                               weight="0.3", verified_delta="0.3"),
                    _row(run_id="CAL-3", calibration_only="1", weight="0.9"),
                    _row(run_id="BAD-4", is_support="False"),
                    _row(run_id="BAD-5", reward_class="TIMEOUT"),
                    _row(run_id="BAD-6", defect_triple_id="", weight="1")])
    result, _ = _collect(memory, ipc_dir)
    arrow_path = ipc_dir / "ucb_combination_feedback.arrow"
    rows = _arrow(arrow_path)
    assert {row["run_id"] for row in rows} == {"RUN-1", "RUN-2"}
    assert all(row["source_format"] == "CSV" and
               row["source_generation_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
               for row in rows)
    assert result["source_counts"]["ucb_combo_supports"] == 1
    assert result["source_counts"]["ucb_combo_refutes"] == 1
    assert result["proto_supports"][indices["cetus_clmm"]] > baseline["proto_supports"][indices["cetus_clmm"]]
    assert result["proto_refutes"][indices["deepbook_v3"]] > baseline["proto_refutes"][indices["deepbook_v3"]]
    assert result["class_supports"]["A1"] > baseline["class_supports"].get("A1", 0)
    assert result["class_refutes"]["C1"] > baseline["class_refutes"].get("C1", 0)


def test_partial_csv_and_missing_arrow_dependency_fail_closed(tmp_path: Path, monkeypatch):
    memory, ipc_dir = tmp_path / "memory", tmp_path / "ipc"
    memory.mkdir()
    ipc_dir.mkdir()
    source = ipc_dir / "ipc_ucb_combination_feedback.csv"
    _write(source, [_row()])
    accepted, _ = _collect(memory, ipc_dir)
    arrow = ipc_dir / "ucb_combination_feedback.arrow"
    original = arrow.read_bytes()
    with source.open("ab") as handle:
        handle.write(b"2026-12-08T22:00:00Z,RUN-PARTIAL,cetus_clmm,A1")
    rejected, _ = _collect(memory, ipc_dir)
    assert rejected["source_counts"]["ucb_combo_supports"] == 0
    assert arrow.read_bytes() == original

    # A missing Arrow backend cannot let the CSV contribute an unverified reward.
    _write(source, [_row()])
    import builtins
    original_import = builtins.__import__

    def unavailable(name, *args, **kwargs):
        if name == "pyarrow" or name.startswith("pyarrow."):
            raise ImportError("Arrow unavailable")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unavailable)
    no_backend, _ = _collect(memory, ipc_dir)
    assert no_backend["source_counts"]["ucb_combo_supports"] == 0
    assert accepted["source_counts"]["ucb_combo_supports"] == 1
