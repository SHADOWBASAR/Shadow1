"""MOVY06 local graph/Leontief reader contract.

Offline-only regression against the real Movy orchestration reader.  It does not
open production DBs, does not synthesize production graph edges, and uses only a
small tmp_path JSON fixture to pin the required generation/source provenance
contract from the 2026-12-14 CPG readback notes.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import movy_dual_solver_sync_orchestrator as orch

EXPECTED_READER_REVISION = "3bd984db"
EXPECTED_GRAPH_SOURCE = {
    "report_id": "SHADOW-ARCH-20261214-01",
    "observed_date": "2026-12-14",
    "reader_revision": EXPECTED_READER_REVISION,
    "checkpoint_seq": 341_905_794,
    "graph_generation": "cpg-readback-2026-12-14-3bd984db",
}


def _write_leontief_prior(ipc_root: Path, *, row_overrides: dict[str, object] | None = None) -> None:
    row = {
        "mission_id": "MISSION-FN-0001",
        "doc_package_key": "cetus-clmm",
        "module_function": "pool::swap",
        "bounded_e1_prior": 0.12,
        "adjoint_y": 0.08,
        "stage_effort_x": 0.20,
        "checkpoint_seq": EXPECTED_GRAPH_SOURCE["checkpoint_seq"],
        "graph_generation": EXPECTED_GRAPH_SOURCE["graph_generation"],
        "reader_revision": EXPECTED_READER_REVISION,
        "source_observed_date": EXPECTED_GRAPH_SOURCE["observed_date"],
        "graph_edges": [{"src": "pkg::pool", "dst": "pkg::coin_sink", "relation": "SUPPORTS"}],
    }
    if row_overrides:
        for key, value in row_overrides.items():
            if value is None:
                row.pop(key, None)
            else:
                row[key] = value
    (ipc_root / "leontief_atlas_priors.json").write_text(
        json.dumps({"graph_source": EXPECTED_GRAPH_SOURCE, "priors": [row]}), encoding="utf-8"
    )


def test_reader_consumes_revision_bound_graph_leontief_prior(tmp_path: Path) -> None:
    _write_leontief_prior(tmp_path)

    scores = orch._collect_target_knowdit_and_leontief_scores("cetus_clmm", set(), str(tmp_path))

    assert scores == {"pool::swap": 783}


@pytest.mark.parametrize(
    "row_overrides",
    [
        {"graph_generation": "stale-generation-from-2026-12-13"},
        {"reader_revision": "5b51e4d0"},
        {"source_observed_date": "2026-12-13"},
        {"checkpoint_seq": 341_905_793},
        {"graph_edges": []},
        {"graph_edges": None},
    ],
)
def test_reader_fails_closed_on_stale_source_or_missing_edges(tmp_path: Path, row_overrides: dict[str, object]) -> None:
    _write_leontief_prior(tmp_path, row_overrides=row_overrides)

    scores = orch._collect_target_knowdit_and_leontief_scores("cetus_clmm", set(), str(tmp_path))

    assert scores == {}
