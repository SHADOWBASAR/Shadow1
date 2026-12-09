import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.monitoring import shadow_prometheus_exporter as exporter


@pytest.mark.parametrize(("configured", "expected"), [
    (" 000341905800 ", "341905800"),
    ("0", "0"),
    (None, "341905794"),
    ('123"\n', "341905794"),
    (str(2**64), "341905794"),
])
def test_fork_checkpoint_labels(monkeypatch, configured, expected):
    if configured is None:
        monkeypatch.delenv("SHADOW_PARALLAX_CHECKPOINT", raising=False)
    else:
        monkeypatch.setenv("SHADOW_PARALLAX_CHECKPOINT", configured)

    # Exercise the scrape renderer, without contacting a fork, DB service or cloud API.
    monkeypatch.setattr(exporter, "check_socket", lambda host, port: int(port == 9002))
    monkeypatch.setattr(exporter, "cached_call", lambda key, ttl, fn, default: default)
    monkeypatch.setattr(exporter, "probe_neo4j_metrics", lambda: (None, None, None))
    monkeypatch.setattr(exporter, "probe_cli_ok", lambda *args: 0)
    monkeypatch.setattr(exporter, "probe_cvlm_available", lambda: 0)
    monkeypatch.setattr(exporter, "get_dataflow_snapshot", lambda: {})
    monkeypatch.setattr(exporter.subprocess, "check_output", lambda *args, **kwargs: "")
    samples = {line for line in exporter.get_metrics_text().splitlines()
               if line.startswith("shadow_sui_fork_real_up{")}
    assert samples == {
        f'shadow_sui_fork_real_up{{port="9002",checkpoint="{expected}"}} 1',
        'shadow_sui_fork_real_up{port="9005",checkpoint="341905794"} 0',
    }


PILOT = json.loads((Path(__file__).resolve().parents[1] / 'research/version_map_pilot/cases.json').read_text())


@pytest.mark.parametrize('case', PILOT['cases'], ids=lambda c: c['id'])
@pytest.mark.parametrize('caller', ['engine', 'swarm'])
def test_atlas_interval_at_caller(case, caller):
    from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine, MovePackageInfo
    from src.sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator
    from src.sui_audit_workflow.cartography_and_4maps import MathematicalCartographer

    family, version = case['family'], case['version']
    if caller == 'engine':
        engine = SimpleNamespace(packages=[MovePackageInfo(family, '', version=version)],
                                 version_records=PILOT['records'])
        match = MovyOfflineEngine.build_in_memory_four_maps(engine, [])['version_interval_match']
    else:
        captured = []

        class AtlasComplete(Exception):
            pass

        class AtlasProbe(MathematicalCartographer):
            def build_four_maps(self, **kwargs):
                captured.append(super().build_four_maps(**kwargs))
                raise AtlasComplete  # stop before dispatch or solver work

        coordinator = SimpleNamespace(cartographer=AtlasProbe(None, None))
        with pytest.raises(AtlasComplete):
            ASIArchSwarmCoordinator.execute_phase_shifted_audit(
                coordinator, [], new_version=f'pkg:v{version}', target_protocol=family,
                version_records=PILOT['records'],
            )
        match = captured[0].program_map['version_interval_match']
    assert match['package_version'] == version
    assert match['version_affected'] is case['gold_affected']
    assert [r['family'] for r in match['matched_records']] == ([family] if case['gold_affected'] else [])


def test_jetson_delivery_requires_matching_pair(tmp_path, monkeypatch):
    from scripts import movy_dual_solver_sync_orchestrator as orch

    messages = []
    monkeypatch.setattr(orch, 'log', messages.append)
    directory = tmp_path / 'jetson'
    directory.mkdir()
    receipt = {'generation': 4, 'checkpoint': 341905794}
    for suffix in ('sbf', 'arrow'):
        data = suffix.encode()
        (directory / f'leontief_atlas_priors.{suffix}').write_bytes(data)
        receipt[f'{suffix}_sha256'] = hashlib.sha256(data).hexdigest()
    (directory / 'jetson_delivery_receipt.json').write_text(json.dumps(receipt))
    orch._observe_jetson_delivery(tmp_path)
    assert messages == [f"[JetsonReceiptConsumed] arrow_sha256={receipt['arrow_sha256']} "
                        f"sbf_sha256={receipt['sbf_sha256']} cp=341905794 gen=4"]
    messages.clear()
    (directory / 'leontief_atlas_priors.sbf').write_bytes(b'changed')
    orch._observe_jetson_delivery(tmp_path)
    assert not messages


def test_scanner_facts_reject_missing_and_partial_protocol(tmp_path):
    from scripts import movy_dual_solver_sync_orchestrator as orch

    facts = [{'protocol': p, 'module_key': 'docs', 'symbol': 'render', 'tool': tool}
             for p in ('', 'demo', 'demo_ui_extra') for tool in ('knowdit', 'skry')]
    (tmp_path / 'knowdit_facts.json').write_text(json.dumps({'facts': facts}))
    assert orch._collect_target_knowdit_and_leontief_scores('demo_ui', set(), str(tmp_path)) == {}


def test_differentiate_top_function_scores_breaks_1000_ties():
    from scripts import movy_dual_solver_sync_orchestrator as orch

    raw = {
        "pool::swap": 1000,
        "pool::flash_swap": 1000,
        "pool::repay_flash_swap": 1000,
        "config::fee_rate": 640,
    }
    signals = {
        "pool::swap": (1000.0, 0.12, 0.10, 0.05),
        "pool::flash_swap": (1000.0, 0.19, 0.18, 0.09),
        "pool::repay_flash_swap": (1000.0, 0.15, 0.12, 0.06),
    }
    diff, order = orch._differentiate_top_function_scores(raw, signals)
    assert max(diff.values()) < 1000
    assert order[0] == "pool::flash_swap"
    assert order[1] == "pool::repay_flash_swap"
    assert order[2] == "pool::swap"
    assert diff["pool::flash_swap"] > diff["pool::repay_flash_swap"] > diff["pool::swap"]


def test_grounded_smt_and_seed_queue_delta_filters_foreign_and_mock(tmp_path):
    from scripts import movy_dual_solver_sync_orchestrator as orch

    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "runs"
    (ipc_dir / "grounded_smt_queue").mkdir(parents=True)
    (runs_dir / "cetus_clmm" / "output_latest" / "corpus").mkdir(parents=True)
    (ipc_dir / "grounded_smt_queue" / "cetus_clmm_swap.smt2").write_text("(check-sat)\n")
    (ipc_dir / "grounded_smt_queue" / "deepbook_vault.smt2").write_text("(check-sat)\n")
    cetus_pkg = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
    (ipc_dir / "grounded_smt_queue" / "sat_bcs_seed_cetus_ok.json").write_text(
        json.dumps({"target": "cetus_clmm", "package_digest": cetus_pkg, "checkpoint": 341905794})
    )
    (ipc_dir / "grounded_smt_queue" / "sat_bcs_seed_cetus_mock.json").write_text(
        json.dumps({"target": "cetus_clmm", "package_digest": cetus_pkg, "note": "MOCK_SEED"})
    )
    (ipc_dir / "grounded_smt_queue" / "sat_bcs_seed_foreign.json").write_text(
        json.dumps({"target": "deepbook", "package_digest": "0x" + "99" * 32, "checkpoint": 341905794})
    )

    smts, digests, delta = orch._collect_target_grounded_smt_and_seed_delta(
        "cetus_clmm", str(ipc_dir), str(runs_dir), {cetus_pkg}, 341905794
    )
    assert len(smts) == 1 and "cetus_clmm_swap.smt2" in smts[0]
    assert len(digests) == 1
    assert delta == 1
    assert (runs_dir / "cetus_clmm" / "output_latest" / "corpus" / "sat_bcs_seed_cetus_ok.json").is_file()
    assert not (runs_dir / "cetus_clmm" / "output_latest" / "corpus" / "sat_bcs_seed_cetus_mock.json").exists()


def test_rank_and_rotate_applies_jetson_receipt_prior(tmp_path):
    from scripts import movy_dual_solver_sync_orchestrator as orch

    jdir = tmp_path / "jetson"
    jdir.mkdir()
    arrow_bytes = b"ARROW1_TEST"
    sbf_bytes = b"SHADOW_SBF_V1\x00\x00\x00" + b"\x00" * 52
    (jdir / "leontief_atlas_priors.arrow").write_bytes(arrow_bytes)
    (jdir / "leontief_atlas_priors.sbf").write_bytes(sbf_bytes)
    (jdir / "leontief_atlas_priors.json").write_text(
        json.dumps({
            "priors": [{
                "doc_package_key": "volo",
                "move_package_digest": "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",
                "bounded_e1_prior": 0.20,
            }]
        })
    )
    (jdir / "jetson_delivery_receipt.json").write_text(
        json.dumps({
            "checkpoint": 341905794,
            "generation": 12,
            "arrow_sha256": hashlib.sha256(arrow_bytes).hexdigest(),
            "sbf_sha256": hashlib.sha256(sbf_bytes).hexdigest(),
        })
    )
    cmds = {"bucket": "cmd_b", "volo": "cmd_v"}
    _active, meta = orch.rank_and_rotate_movy_targets(
        cmds, ipc_dir=str(tmp_path), max_workers=2, now_ts=1000.0
    )
    assert meta["jetson_receipt_consumed"] is True
    assert meta["ranked_order"][0] == "volo"
