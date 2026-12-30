"""Unit tests for version-interval filtering (first_affected <= v < first_fixed) in 4-Maps & version_map_pilot."""

from __future__ import annotations

from research.version_map_pilot.pilot import evaluate
from src.sui_audit_workflow.cartography_and_4maps import MathematicalCartographer


RECORDS = [
    {
        "family": "cetus_clmm",
        "first_affected": "1.2.0",
        "first_fixed": "1.5.0",
    }
]


def test_pilot_version_interval_boundaries() -> None:
    """Verify v < first_affected (excluded), first_affected <= v < first_fixed (included), v >= first_fixed (excluded)."""
    cases = [
        {"id": "below", "family": "cetus_clmm", "version": "1.1.9", "gold_affected": False},
        {"id": "at_lower", "family": "cetus_clmm", "version": "1.2.0", "gold_affected": True},
        {"id": "inside", "family": "cetus_clmm", "version": "1.4.2", "gold_affected": True},
        {"id": "at_upper", "family": "cetus_clmm", "version": "1.5.0", "gold_affected": False},
        {"id": "above", "family": "cetus_clmm", "version": "2.0.0", "gold_affected": False},
    ]
    res = evaluate(cases, RECORDS, aware=True)
    assert res["counts"] == {"TP": 2, "FP": 0, "FN": 0, "TN": 3}
    by_id = {d["case_id"]: d["predicted_affected"] for d in res["decisions"]}
    assert by_id == {
        "below": False,
        "at_lower": True,
        "inside": True,
        "at_upper": False,
        "above": False,
    }


def test_four_maps_version_interval_filtering() -> None:
    """Verify FourMapCartographer.build_four_maps applies first_affected <= v < first_fixed."""
    cart = MathematicalCartographer(memory=None, graph=None)

    snap_below = cart.build_four_maps(
        modules=[], package_version="1.1.9", version_records=RECORDS
    )
    assert snap_below.program_map["version_interval_match"]["version_affected"] is False
    assert snap_below.program_map["version_interval_match"]["matched_records"] == []

    snap_inside = cart.build_four_maps(
        modules=[], package_version="1.2.0", version_records=RECORDS
    )
    assert snap_inside.program_map["version_interval_match"]["version_affected"] is True
    assert len(snap_inside.program_map["version_interval_match"]["matched_records"]) == 1

    snap_fixed = cart.build_four_maps(
        modules=[], package_version="1.5.0", version_records=RECORDS
    )
    assert snap_fixed.program_map["version_interval_match"]["version_affected"] is False
    assert snap_fixed.program_map["version_interval_match"]["matched_records"] == []


def test_four_maps_backward_compatibility_without_version() -> None:
    """Verify build_four_maps preserves backward compatibility when version info is absent."""
    cart = MathematicalCartographer(memory=None, graph=None)
    snap = cart.build_four_maps(modules=[])
    assert snap.program_map.get("version_interval_match") is None
