from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
_WORKER = r"""
import json
import os
import pathlib
import sqlite3
import sys
import pytest
from edge_memory.sync_unified_multi_graph import (
    ingest_verified_finding_and_recompute_priors,
    recompute_leontief_priors_from_graph,
)

tmp_path = pathlib.Path(sys.argv[1])
# The hardened sink accepts E2 only from an authoritative gate row bound to
# this finding. Isolate the real-shaped strict queue inside this subprocess.
ipc = tmp_path / "shadow_ipc"
ipc.mkdir(parents=True, exist_ok=True)
os.environ["SHADOW_IPC_DIR"] = str(ipc)
os.environ["SHADOW_IPC_ROOT"] = str(ipc)
con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
try:
    con.execute(
        "CREATE TABLE ipc_validation_queue ("
        "job_id TEXT PRIMARY KEY, target_protocol TEXT, target_module TEXT,"
        " target_function TEXT, package_digest TEXT, checkpoint INTEGER,"
        " status TEXT, evidence_tier TEXT, updated_at_ms INTEGER,"
        " non_vacuous_verified INTEGER, patched_control_executed INTEGER,"
        " patched_control TEXT, witness_families_mask INTEGER,"
        " bayes_confidence REAL, secondary_tool TEXT, verifier_signoff INTEGER,"
        " net_delta_usd REAL) STRICT"
    )
    con.execute(
        "INSERT INTO ipc_validation_queue VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "PKG163-TEST-E2-ZERO", "cetus_clmm", "clmm_math", "checked_shlw",
            "f" * 64, 341905794, "VERIFIED_E2", "E2", 1,
            1, 1, "ZERO_LOSS_PASS", 3, 0.95, "skry", 0, 0.0,
        ),
    )
    con.commit()
finally:
    con.close()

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
        "run_id": "PKG163-TEST-E2-ZERO",
        "package_digest": "f" * 64,
        "checkpoint": 341905794,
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
assert res["effective_tier"] == "E2_TECHNICAL"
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
for row in priors_after_doc:
    assert row["doc_package_key"] != row["move_package_digest"]
    assert row["spectral_radius_hat"] < 1.0
    assert 0.0 <= row["e1_prior_bonus"] <= 0.20
with pytest.raises(ValueError, match="simulated or mock"):
    ingest_verified_finding_and_recompute_priors(
        tmp_path,
        {"protocol": "cetus_clmm", "simulated_or_mock": True},
    )
"""


def test_e2_zero_dollar_technical_finding_feeds_back_into_leontief_priors(tmp_path: Path) -> None:
    """Run the Kùzu-importing sync test away from Ladybug's pybind11 process."""
    proc = subprocess.run(
        [sys.executable, "-c", _WORKER, str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        timeout=180,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
