"""Tests for Project SHADOW Track T3:
- Kùzu L2 Arrow Clobbering Protection
- Neo4j 03N90 Cartesian Fix
- PUMA Rules and Graphnosis SHM Export
- SHM Self-Healing Mirror Validation
"""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

from edge_memory.sync_unified_multi_graph import (
    _is_valid_mirror_artifact,
    heal_shm_from_memory_mirror,
    publish_arrow_ipc_streams_and_telemetry,
)


def _write_mock_arrow_stream(rows: list[dict[str, str]], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = pa.schema([
        ("target", pa.string()),
        ("module", pa.string()),
        ("protocol", pa.string()),
        ("defect_class", pa.string()),
        ("w_predicate", pa.string()),
        ("pattern_id", pa.string()),
        ("category", pa.string()),
        ("title", pa.string()),
        ("relation_hint", pa.string()),
    ])
    tbl = pa.Table.from_pylist(rows, schema=schema)
    sink = pa.BufferOutputStream()
    with pa_ipc.new_stream(sink, schema) as writer:
        writer.write_table(tbl)
    raw_bytes = sink.getvalue().to_pybytes()
    path.write_bytes(raw_bytes)
    return len(raw_bytes)


def test_kuzu_l2_arrow_clobbering_protection_preserves_rich_stream(tmp_path: Path) -> None:
    safe_mem = tmp_path / "memory"
    shm_dir = tmp_path / "shm"
    safe_mem.mkdir(parents=True, exist_ok=True)
    shm_dir.mkdir(parents=True, exist_ok=True)

    # 1. Simulate pre-existing rich Kùzu L2 stream with 1,200 rows in safe_mem
    rich_rows = [
        {
            "target": f"cetus::pool_{i}::swap",
            "module": f"pool_{i}",
            "protocol": "Cetus",
            "defect_class": f"W{(i % 10) + 1}",
            "w_predicate": f"W{(i % 10) + 1}",
            "pattern_id": f"PAT-{i:04d}",
            "category": "AMM",
            "title": f"Cetus Pool {i} Swap Invariant",
            "relation_hint": "CALLS,GUARDS",
        }
        for i in range(1200)
    ]
    _write_mock_arrow_stream(rich_rows, safe_mem / "kuzu_l2_w1_w10.arrow")

    # 2. Call publish_arrow_ipc_streams_and_telemetry with empty patterns (would normally yield 0-10 fallback rows)
    res = publish_arrow_ipc_streams_and_telemetry(
        memory_dir=safe_mem,
        dg_nodes=[],
        dg_edges=[],
        patterns=[],
        ipc_dir=shm_dir,
    )

    # 3. Verify shm_dir has the rich 1,200 rows, NOT a tiny fallback table
    target_shm_l2 = shm_dir / "kuzu_l2_w1_w10.arrow"
    assert target_shm_l2.exists()
    with pa.memory_map(str(target_shm_l2), "r") as src:
        stream_tbl = pa_ipc.open_stream(src).read_all()
        assert stream_tbl.num_rows == 1200

    # 4. Verify telemetry recorded 1200 rows
    l2_stream_metric = next(
        m for m in res["streams"] if m["stream_name"] == "kuzu_l2_w1_w10"
    )
    assert l2_stream_metric["rows_transferred"] == 1200
    assert l2_stream_metric.get("protected_preserved") is True


def test_puma_rules_arrow_and_graphnosis_export_to_shm(tmp_path: Path) -> None:
    safe_mem = tmp_path / "memory"
    shm_dir = tmp_path / "shm"
    safe_mem.mkdir(parents=True, exist_ok=True)
    shm_dir.mkdir(parents=True, exist_ok=True)

    # Place a valid graphnosis.gai in safe_mem
    gai_payload = {
        "format": "Graphnosis-GAI-v1",
        "nodes": {"PKG:cetus": {"label": "Package", "version": "v1"}},
    }
    (safe_mem / "graphnosis.gai").write_text(json.dumps(gai_payload), encoding="utf-8")

    res = publish_arrow_ipc_streams_and_telemetry(
        memory_dir=safe_mem,
        dg_nodes=[],
        dg_edges=[],
        patterns=[],
        ipc_dir=shm_dir,
    )

    # 1. PUMA rules stream exported
    puma_shm = shm_dir / "puma_rules.arrow"
    assert puma_shm.exists()
    with pa.memory_map(str(puma_shm), "r") as src:
        puma_tbl = pa_ipc.open_stream(src).read_all()
        assert puma_tbl.num_rows == 10
        rule_ids = [str(r) for r in puma_tbl.column("rule_id").to_pylist()]
        assert "PUMA-R01" in rule_ids
        assert "PUMA-R03" in rule_ids
        assert "PUMA-R10" in rule_ids

    # 2. Graphnosis mirrored
    gai_shm = shm_dir / "graphnosis.gai"
    assert gai_shm.exists()
    loaded_gai = json.loads(gai_shm.read_text(encoding="utf-8"))
    assert loaded_gai["format"] == "Graphnosis-GAI-v1"


def test_is_valid_mirror_artifact_recognizes_gai_and_puma() -> None:
    valid_gai_bytes = b'{"format": "Graphnosis-GAI-v1", "nodes": {}}'
    invalid_gai_bytes = b''
    assert _is_valid_mirror_artifact("graphnosis.gai", valid_gai_bytes) is True
    assert _is_valid_mirror_artifact("graphnosis.gai", invalid_gai_bytes) is False
    assert _is_valid_mirror_artifact("custom_model.gai", valid_gai_bytes) is True


def test_heal_shm_from_memory_mirror_with_puma_and_graphnosis(tmp_path: Path) -> None:
    safe_mem = tmp_path / "memory"
    shm_dir = tmp_path / "shm"
    safe_mem.mkdir(parents=True, exist_ok=True)
    shm_dir.mkdir(parents=True, exist_ok=True)

    gai_content = b'{"format": "Graphnosis-GAI-v1", "nodes": {"N1": 1}}'
    (safe_mem / "graphnosis.gai").write_bytes(gai_content)

    # Heal should restore graphnosis.gai from memory to shm
    heal_res = heal_shm_from_memory_mirror(memory_dir=safe_mem, ipc_dir=shm_dir)
    assert "graphnosis.gai" in heal_res["restored_to_shm"]
    assert (shm_dir / "graphnosis.gai").read_bytes() == gai_content
