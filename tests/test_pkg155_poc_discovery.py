"""PKG155-T8 (Fix A): PoC-Discovery fuer Movy v0.0.4 queue seeds - isolierte Temp-Fixtures.

Verbindliches, Coordinator-adoptiertes Design (2026-12-26/27):
- output_latest/queue/*.json wird geerntet, aber NUR Seeds mit nicht-leerem
  outcome.findings werden PoC-Kandidaten (Empty-Findings-Skip; keine
  Trivial-PoC-Flut in Katalog, Validation-Queue oder Leontief-Priors).
- eval.json liefert ausschliesslich Metrik-Metadaten; aus Zaehlern werden nie
  PoCs fabriziert.
- crashes/*.json und objectives/*.json Globs bleiben unveraendert wirksam
  (Regression).
- Korrupte/ungekannte Schemas werden fail-closed uebersprungen (Skip + Log, kein
  PoC, keine nach aussen sichtbare Exception).
- CrashTriageQueue sieht keine queue-Verzeichnisse (keine Empty-Seed-Ingestion);
  echte Findings aktivieren Validation-Queue und Leontief-Priors.
- Alle Fixtures sind isoliert in tmp_path; kein produktiver Write.
  E2=0, E3=0, full_loop_accepted=false.
"""
from __future__ import annotations

import builtins
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import scripts.movy_dual_solver_sync_orchestrator as orch  # noqa: E402


TRIVIAL_SEED = {
    "sequence": {"inputs": [], "commands": []},
    "outcome": {
        "events_verdict": "Ok",
        "events": [],
        "allowed_success": True,
        "findings": [],
    },
    "magic_number_pool": {},
    "flash": None,
    "display": (
        "Inputs: <none> | Commands: <none> | Flash: | No flash | Outcome: | "
        "ExecutionOutcome { events_verdict: Ok, allowed_success: true, findings: [] }"
    ),
}

FINDING_SEED = {
    "sequence": {
        "inputs": [],
        "commands": [
            {
                "package": (
                    "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"
                ),
                "module": "flash_loan",
                "function": "borrow_flash_loan",
            }
        ],
    },
    "outcome": {
        "events_verdict": "Err",
        "events": [],
        "allowed_success": False,
        "findings": [
            {
                "oracle": "ProceedsOracle",
                "extra": {
                    "abort_location": (
                        "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"
                        "::flash_loan::borrow_flash_loan"
                    )
                },
            }
        ],
    },
    "magic_number_pool": {},
    "flash": None,
    "display": "ProceedsOracle violation at flash_loan::borrow_flash_loan",
}


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture()
def isolated_orch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    movy_runs = tmp_path / "movy_runs"
    movy_runs.mkdir()
    ipc_root = tmp_path / "ipc"
    ipc_root.mkdir()
    catalog = tmp_path / "all_preserved_pocs_and_validated_findings.json"
    monkeypatch.setattr(orch, "MOVY_RUNS", str(movy_runs))
    monkeypatch.setattr(orch, "POC_CATALOG_PATH", str(catalog))
    monkeypatch.setattr(orch, "SHM_IPC", str(ipc_root))
    recorded = {"validation": [], "leontief": [], "triage_dirs": []}
    delivered_validation_keys = set()

    def _fake_validation_enqueue(findings, ipc_dir=None):
        recorded["validation"].append(list(findings))
        new_keys = {
            str(item.get("canonical_finding_key") or "")
            for item in findings
            if str(item.get("canonical_finding_key") or "") not in delivered_validation_keys
        }
        delivered_validation_keys.update(new_keys)
        return {"ok": True, "inserted": len(new_keys), "skipped_fp": 0}

    def _fake_leontief_feed(findings):
        recorded["leontief"].append(list(findings))

    def _fake_triage_dedup(self, crash_dirs):
        recorded["triage_dirs"].append(list(crash_dirs))
        return []

    monkeypatch.setattr(
        orch,
        "enqueue_real_crash_candidates_to_validation_queue",
        _fake_validation_enqueue,
    )
    monkeypatch.setattr(orch, "feed_new_findings_to_leontief_priors", _fake_leontief_feed)
    monkeypatch.setattr(orch.CrashTriageQueue, "deduplicate_crashes", _fake_triage_dedup)
    return SimpleNamespace(
        movy_runs=movy_runs, catalog=catalog, ipc=ipc_root, recorded=recorded
    )


def _load_catalog(iso) -> dict:
    return json.loads(Path(iso.catalog).read_text(encoding="utf-8"))


def test_trivial_queue_seed_is_skipped_not_poc(isolated_orch):
    _write_json(
        isolated_orch.movy_runs / "suilend" / "output_latest" / "queue" / "0.json",
        TRIVIAL_SEED,
    )
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    assert catalog["pocs"] == []
    assert catalog["metadata"]["total_pocs"] == 0
    assert result["total_pocs"] == 0
    scan = result["queue_seed_scan"]
    assert scan["seeds_scanned"] == 1
    assert scan["harvested"] == 0
    assert scan["empty_findings_skipped"] == 1
    assert scan["invalid_schema_skipped"] == 0
    assert isolated_orch.recorded["validation"] == []
    assert isolated_orch.recorded["leontief"] == []


def test_finding_queue_seed_becomes_e1_candidate(isolated_orch):
    _write_json(
        isolated_orch.movy_runs / "suilend" / "output_latest" / "queue" / "1.json",
        FINDING_SEED,
    )
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    assert result["total_pocs"] == 1
    assert result["new_pocs"] == 1
    assert result["queue_seed_scan"]["harvested"] == 1
    assert len(catalog["pocs"]) == 1
    poc = catalog["pocs"][0]
    assert poc["target"] == "suilend"
    assert poc["oracle_verdict"] == "ProceedsOracle"
    assert poc["poc_id"].startswith("POC-MOVY-SUILEND-")
    assert poc["blake3_digest"]
    assert poc["gate_evaluation"]["gate_a"]["status"] == "PENDING_VERIFICATION"
    assert poc["gate_evaluation"]["gate_b"]["status"] == "PENDING_INDEPENDENT_WITNESS"
    assert poc["gate_evaluation"]["antifp_triage"] == "E1_CANDIDATE_ACTIVE"
    assert len(isolated_orch.recorded["validation"]) == 1
    assert len(isolated_orch.recorded["validation"][0]) == 1
    assert len(isolated_orch.recorded["leontief"]) == 1
    for dirs in isolated_orch.recorded["triage_dirs"]:
        assert all(Path(d).name != "queue" for d in dirs)


def test_crashes_glob_regression_and_queue_triage_exclusion(isolated_orch):
    _write_json(
        isolated_orch.movy_runs / "suilend" / "output_latest" / "crashes" / "c1.json",
        FINDING_SEED,
    )
    _write_json(
        isolated_orch.movy_runs / "suilend" / "output_latest" / "queue" / "0.json",
        TRIVIAL_SEED,
    )
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    assert result["total_pocs"] == 1
    src = Path(catalog["pocs"][0]["source_path"]).as_posix()
    assert "/crashes/" in src
    assert "/queue/" not in src
    assert result["queue_seed_scan"]["empty_findings_skipped"] == 1
    assert result["queue_seed_scan"]["harvested"] == 0
    assert isolated_orch.recorded["triage_dirs"]
    for dirs in isolated_orch.recorded["triage_dirs"]:
        assert all(Path(d).name != "queue" for d in dirs)
        assert any(Path(d).name == "crashes" for d in dirs)


def test_objectives_glob_regression(isolated_orch):
    _write_json(
        isolated_orch.movy_runs / "suilend" / "objectives" / "o1.json",
        FINDING_SEED,
    )
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    assert result["total_pocs"] == 1
    assert catalog["pocs"][0]["target"] == "suilend"


def test_invalid_and_unknown_schema_seeds_fail_closed(isolated_orch):
    qdir = isolated_orch.movy_runs / "suilend" / "output_latest" / "queue"
    qdir.mkdir(parents=True, exist_ok=True)
    (qdir / "2.json").write_text("{not valid json", encoding="utf-8")
    (qdir / "3.json").write_text(json.dumps({"unrelated": "schema"}), encoding="utf-8")
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    assert result["total_pocs"] == 0
    assert catalog["pocs"] == []
    scan = result["queue_seed_scan"]
    assert scan["seeds_scanned"] == 2
    assert scan["invalid_schema_skipped"] == 2
    assert scan["harvested"] == 0
    assert isolated_orch.recorded["validation"] == []


def test_eval_json_metrics_only_never_fabricates(isolated_orch):
    _write_json(
        isolated_orch.movy_runs / "suilend" / "output_latest" / "eval.json",
        {
            "instructions_sum": 1234,
            "coverage_hits": 458,
            "code_fb_edges_hit": 458,
            "code_fb_edges_total": 16384,
            "executions_total": 88901,
            "seeds_counts": 219,
            "abort_seeds": 63554,
            "crashes_count": 5,
            "cycle": 1870,
            "timestamp": 1798286921255,
        },
    )
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    assert result["movy_eval_stats_targets"] == ["suilend"]
    stats = catalog["metadata"]["movy_eval_stats"]["suilend"]
    assert stats["crashes_count"] == 5
    assert stats["abort_seeds"] == 63554
    assert stats["cycle"] == 1870
    assert "timestamp" not in stats
    assert "instructions_sum" not in stats
    assert result["total_pocs"] == 0
    assert catalog["pocs"] == []
    assert isolated_orch.recorded["validation"] == []
    assert "queue_seed_scan" in catalog["metadata"]


def test_catalog_append_only_and_dedup_across_runs(isolated_orch):
    _write_json(
        isolated_orch.movy_runs / "suilend" / "output_latest" / "queue" / "1.json",
        FINDING_SEED,
    )
    first = orch.consolidate_all_crashes_and_pocs()
    assert first["total_pocs"] == 1
    assert first["new_pocs"] == 1
    second = orch.consolidate_all_crashes_and_pocs()
    assert second["total_pocs"] == 1
    assert second["new_pocs"] == 0
    catalog = _load_catalog(isolated_orch)
    assert len(catalog["pocs"]) == 1
    assert len(isolated_orch.recorded["validation"]) == 2
    assert second["validation_queue_enqueued"]["inserted"] == 0
    assert len(isolated_orch.recorded["leontief"]) == 1


def test_failed_validation_delivery_is_retried_without_duplicate_leontief(isolated_orch, monkeypatch):
    calls = []

    def _flaky_validation(findings, ipc_dir=None):
        calls.append(list(findings))
        if len(calls) == 1:
            raise RuntimeError("database is locked")
        return {"ok": True, "inserted": len(findings), "skipped_fp": 0}

    monkeypatch.setattr(orch, "enqueue_real_crash_candidates_to_validation_queue", _flaky_validation)
    seed_path = isolated_orch.movy_runs / "suilend" / "output_latest" / "queue" / "retry.json"
    _write_json(seed_path, FINDING_SEED)
    first = orch.consolidate_all_crashes_and_pocs()
    assert first["validation_queue_enqueued"]["ok"] is False
    seed_path.unlink()  # queue rotation must not lose the persistent retry candidate
    second = orch.consolidate_all_crashes_and_pocs()
    assert len(calls) == 2
    assert second["validation_queue_enqueued"]["inserted"] == 1
    assert second["new_pocs"] == 0
    assert len(isolated_orch.recorded["leontief"]) == 1


def test_queue_seed_uses_validated_snapshot_without_second_read(isolated_orch, monkeypatch):
    seed_path = isolated_orch.movy_runs / "suilend" / "output_latest" / "queue" / "snapshot.json"
    _write_json(seed_path, FINDING_SEED)
    real_open = builtins.open
    reads = 0

    def _guarded_open(file, mode="r", *args, **kwargs):
        nonlocal reads
        if Path(file).resolve() == seed_path.resolve() and "r" in mode:
            reads += 1
            if reads > 1:
                raise AssertionError("validated queue seed was read twice")
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(orch, "open", _guarded_open, raising=False)
    real_getmtime = orch.os.path.getmtime

    def _no_queue_mtime(path):
        if Path(path).resolve() == seed_path.resolve():
            raise AssertionError("queue snapshot must not need a later mtime read")
        return real_getmtime(path)

    monkeypatch.setattr(orch.os.path, "getmtime", _no_queue_mtime)
    result = orch.consolidate_all_crashes_and_pocs()
    assert result["total_pocs"] == 1
    assert reads == 1


def test_rejected_queue_fp_is_not_retried_after_rotation(isolated_orch):
    seed = json.loads(json.dumps(FINDING_SEED))
    seed["outcome"]["findings"] = [{"oracle": "PrecisionLoss"}]
    seed["display"] = ("x" * 350) + " string_tools::u64_to_string"
    seed_path = isolated_orch.movy_runs / "suilend" / "output_latest" / "queue" / "fp.json"
    _write_json(seed_path, seed)
    first = orch.consolidate_all_crashes_and_pocs()
    assert first["total_pocs"] == 1
    assert first["validation_queue_enqueued"]["inserted"] == 0
    seed_path.unlink()
    second = orch.consolidate_all_crashes_and_pocs()
    assert second["validation_queue_enqueued"]["inserted"] == 0
    assert isolated_orch.recorded["validation"] == []
    assert isolated_orch.recorded["leontief"] == []


def test_eval_fallback_uses_target_directory_for_unknown_targets(isolated_orch):
    for target, cycle in (("unknown_a", 1), ("unknown_b", 2)):
        _write_json(
            isolated_orch.movy_runs / target / "output_latest" / "eval.json",
            {"cycle": cycle, "crashes_count": cycle},
        )
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    assert result["movy_eval_stats_targets"] == ["unknown_a", "unknown_b"]
    assert catalog["metadata"]["movy_eval_stats"]["unknown_a"]["cycle"] == 1
    assert catalog["metadata"]["movy_eval_stats"]["unknown_b"]["cycle"] == 2


def test_type_violating_queue_seeds_fail_closed(isolated_orch):
    qdir = isolated_orch.movy_runs / "suilend" / "output_latest" / "queue"
    qdir.mkdir(parents=True, exist_ok=True)
    (qdir / "10.json").write_text(
        json.dumps({"sequence": {"inputs": [], "commands": []}, "outcome": "not-an-object"}),
        encoding="utf-8",
    )
    (qdir / "11.json").write_text(
        json.dumps({"sequence": [], "outcome": {"findings": [{"oracle": "X"}]}}),
        encoding="utf-8",
    )
    (qdir / "12.json").write_text(
        json.dumps(
            {"sequence": {"inputs": [], "commands": []}, "outcome": {"findings": "not-a-list"}}
        ),
        encoding="utf-8",
    )
    (qdir / "13.json").write_text(
        json.dumps(
            {
                "sequence": {"inputs": [], "commands": []},
                "outcome": {"findings": [{"oracle": "X"}]},
                "display": 12345,
            }
        ),
        encoding="utf-8",
    )
    (qdir / "14.json").write_text(
        json.dumps(
            {
                "sequence": {"inputs": [], "commands": {"not": "a-list"}},
                "outcome": {"findings": [{"oracle": "X"}]},
            }
        ),
        encoding="utf-8",
    )
    (qdir / "15.json").write_text(
        json.dumps(
            {
                "sequence": {"inputs": [], "commands": []},
                "outcome": {"findings": [{"oracle": "X"}], "events": None},
            }
        ),
        encoding="utf-8",
    )
    (qdir / "16.json").write_text(
        json.dumps({"sequence": {"commands": []}, "outcome": {"findings": [None]}}),
        encoding="utf-8",
    )
    (qdir / "17.json").write_text(
        json.dumps({"sequence": {"commands": []}, "outcome": {"findings": [{}]}}),
        encoding="utf-8",
    )
    result = orch.consolidate_all_crashes_and_pocs()
    catalog = _load_catalog(isolated_orch)
    scan = result["queue_seed_scan"]
    assert scan["seeds_scanned"] == 8
    assert scan["invalid_schema_skipped"] == 8
    assert scan["harvested"] == 0
    assert scan["empty_findings_skipped"] == 0
    assert result["total_pocs"] == 0
    assert catalog["pocs"] == []
    assert isolated_orch.recorded["validation"] == []
    assert isolated_orch.recorded["leontief"] == []
