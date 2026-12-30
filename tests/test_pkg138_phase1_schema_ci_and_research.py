"""PKG-138 tests: Revela *.mv.asm scanning, research/* pilots, Draft 2020-12 5-JSON validator, 40-char Action SHAs & loop-free auto-sync."""

from __future__ import annotations

import json
import pathlib
import re

import yaml

from scripts.ci.validate_5_main_jsons import validate_all
from scripts.ops.cross_framework_orchestration_bridge import _collect_revela_targets
from src.sui_audit_workflow.research_pilots_adapter import (
    classify_telemetry_presence,
    evaluate_prequential_hedge,
    evaluate_version_interval_records,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
HEX40_USES = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")


def test_revela_targets_scans_mv_asm_and_strips_suffix(tmp_path: pathlib.Path):
    d = tmp_path / "disassembled_v7" / "cetus_clmm"
    d.mkdir(parents=True)
    (d / "pool.mv.asm").write_text("// asm", encoding="utf-8")
    (d / "clmm_math.mv.asm").write_text("// asm", encoding="utf-8")
    (d / "legacy.move").write_text("module cetus_clmm::legacy {}", encoding="utf-8")
    targets = _collect_revela_targets(tmp_path)
    mods = {(p, m) for p, m, _ in targets}
    assert ("cetus_clmm", "pool") in mods
    assert ("cetus_clmm", "clmm_math") in mods
    assert ("cetus_clmm", "legacy") in mods


def test_research_pilots_adapter_contracts():
    cases_path = REPO_ROOT / "research" / "version_map_pilot" / "cases.json"
    corpus = json.loads(cases_path.read_text(encoding="utf-8"))
    aware = evaluate_version_interval_records(corpus["cases"], corpus["records"], aware=True)
    assert aware["precision"] == 1.0

    pres = classify_telemetry_presence({"a": 0, "b": 3, "c": None}, ("a", "b", "c", "missing_key"))
    assert pres["a"]["state"] == "measured_zero"
    assert pres["b"]["state"] == "measured_positive"
    assert pres["c"]["state"] == "null"
    assert pres["missing_key"]["state"] == "missing"

    hedge = evaluate_prequential_hedge(
        [
            {"id": 1, "t": 1, "signals": [0.8, 0.2, 0.5], "label_time": 2, "y": 1},
            {"id": 2, "t": 3, "signals": [0.9, 0.1, 0.4], "label_time": 4, "y": 1},
        ]
    )
    assert hedge["n"] == 2
    assert hedge["brier_adaptive"] is not None


def test_validate_5_main_jsons_and_schemars_draft_2020_12():
    res = validate_all(root=REPO_ROOT)
    assert res["ok"] is True, res
    assert res["checked_count"] == 5
    assert res["scheduler_schema_draft_2020_12"] is True


def test_all_github_workflows_pin_40_char_shas_and_autosync_is_loop_free():
    wf_dir = REPO_ROOT / ".github" / "workflows"
    found_uses = 0
    for wf in sorted(wf_dir.glob("*.yml")):
        text = wf.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), 1):
            m = re.match(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)", line)
            if not m:
                continue
            found_uses += 1
            ref = m.group(1).strip()
            assert HEX40_USES.match(ref), f"{wf.name}:{idx} unpinned action ref: {ref}"
    assert found_uses >= 10

    autosync_text = (wf_dir / "ssot-5json-autosync.yml").read_text(encoding="utf-8")
    assert "github.actor != 'github-actions[bot]'" in autosync_text
    assert "[skip ci]" in autosync_text
    assert "GITHUB_TOKEN" in autosync_text
    assert "contents: write" in autosync_text


def test_lefthook_yml_valid_and_wires_ssot_and_gitops():
    data = yaml.safe_load((REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))
    raw = json.dumps(data)
    assert "validate_5_main_jsons.py" in raw
    assert "gitops_guard.py check-protection" in raw
    assert "run_navigation_and_index_checks.py" in raw
