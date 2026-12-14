from __future__ import annotations

import json
from pathlib import Path

import pytest

from edge_memory.sync_unified_multi_graph import (
    ingest_verified_finding_and_recompute_priors,
    recompute_leontief_priors_from_graph,
)


def test_e2_zero_dollar_technical_finding_feeds_back_into_leontief_priors(tmp_path: Path) -> None:
    """Verify real $0 technical findings (no $100 gate) persist and shift Leontief decoupling priors."""
    baseline = recompute_leontief_priors_from_graph(tmp_path, [], [])
    assert baseline["status"] == "PRIORS_UPDATED"
    assert baseline["priors_count"] >= 17
    assert baseline["persisted_findings_fed_back"] == 0

    priors_before = {
        row["doc_package_key"]: row["e1_prior_bonus"]
        for row in json.loads((tmp_path / "leontief_atlas_priors.json").read_text(encoding="utf-8"))["priors"]
    }

    res = ingest_verified_finding_and_recompute_priors(
        tmp_path,
        {
            "evidence_tier": "E2_TECHNICAL",
            "protocol": "cetus_clmm",
            "module": "clmm_math",
            "function": "checked_shlw",
            "detector": "U256_SHIFT_BOUNDARY_OVERFLOW",
            "frameworks": ["sui_prover", "skry"],
            "net_extraction_usd": 0.0,
            "simulated_or_mock": False,
            "summary": "Shift guard boundary allows high-bit truncation without requiring $100 profit gate.",
        },
    )
    assert res["appended_to_ledger"] is True
    assert res["leontief_recompute"]["persisted_findings_fed_back"] == 1

    priors_after_doc = json.loads((tmp_path / "leontief_atlas_priors.json").read_text(encoding="utf-8"))["priors"]
    priors_after_proto = {
        row["doc_package_key"]: row["e1_prior_bonus"]
        for row in priors_after_doc
        if str(row.get("mission_id", "")).startswith("MISSION-4D-")
    }

    cetus_keys = [k for k in priors_after_proto if "cetus" in k]
    assert cetus_keys, f"Expected cetus key in {list(priors_after_proto)}"
    ck = cetus_keys[0]
    assert priors_after_proto[ck] > priors_before[ck]
    assert 0.0 < priors_after_proto[ck] <= 0.20
    assert priors_after_proto[ck] == max(priors_after_proto.values())

    # Identity law & spectral stability invariants hold for every generated prior
    # (d_PGQ = inf RedHerring-unreachable protocols cleanly yield 0.0 per CAP32 §32.1)
    for row in priors_after_doc:
        assert row["doc_package_key"] != row["move_package_digest"]
        assert row["spectral_radius_hat"] < 1.0
        assert 0.0 <= row["e1_prior_bonus"] <= 0.20

    # Mock findings are strictly rejected fail-closed
    with pytest.raises(ValueError, match="simulated or mock"):
        ingest_verified_finding_and_recompute_priors(
            tmp_path,
            {"protocol": "cetus_clmm", "simulated_or_mock": True},
        )
