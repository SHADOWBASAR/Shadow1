"""PKG-23-ORCH regression tests (`history-2`):
- `F-A`/`F-B`: `read_lockfree_kuzu_summary_and_dual_graph` index completeness & `corpus_sha256` coherence.
- `F-C`: `verify_movy_grpc_hydration_receipt` & `collect_grpc_hydration_receipts_status` (`|` preimage).
- `#316`: Pyth producer telemetry (`freshness_epoch_ms`, `vaa_hex`, `observed_price_usd`, dict `feed_ids`).
- `keep_key` preservation (`kuzu_read_outcome`, `kuzu_index_complete`, `kuzu_source_detail`) &
  `cross_protocol_ptb_*.json` ingestion in `generate_target_movy_controls`.
- `GAP-M8`: Real `revela -b`, `sui-prover -v -p`, and `skry` (`rc=1` findings) CLI execution + fail-closed.
- `adk_canonical_pipeline`: `ExecutorAgent.run_rust_controller_audit` & `VerifierAgent` live health parity.
- `triplet_matrix_and_control`: `ContextualBanditScheduler` UCB/Bayes harmonization with `scheduler.py`.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _canonical_receipt_digest(
    checkpoint: int,
    rpc_url: str,
    entries: list[tuple[str, int, str]],
) -> str:
    h = hashlib.sha256()
    h.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for obj_id, ver, dig in sorted(entries):
        h.update(f"{obj_id}|{ver}|{dig}\n".encode("utf-8"))
    return h.hexdigest()


def _fixture_sui_digest(seed: int) -> str:
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    value = int.from_bytes(bytes([seed]) * 32, "big")
    encoded = ""
    while value:
        value, remainder = divmod(value, 58)
        encoded = alphabet[remainder] + encoded
    return encoded


def test_fa_fb_kuzu_index_coherence_and_corpus_sha256_fail_closed(tmp_path: Path) -> None:
    from scripts.movy_dual_solver_sync_orchestrator import read_lockfree_kuzu_summary_and_dual_graph

    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    summary_path = ipc_dir / "kuzu_l2_summary.json"
    status_path = ipc_dir / "movy_l0_l9_status.json"
    index_path = ipc_dir / "kuzu_l2_w1_w10_index.json"

    sha_a = "a" * 64
    sha_b = "b" * 64

    summary_path.write_text(
        json.dumps(
            {
                "kuzu_nodes": 256,
                "kuzu_edges": 512,
                "kuzu_schema_valid": True,
                "kuzu_index_complete": True,
                "index_status": "COMPLETE",
                "full_index_file": "kuzu_l2_w1_w10_index.json",
                "corpus_sha256": sha_a,
            }
        ),
        encoding="utf-8",
    )
    status_path.write_text(
        json.dumps(
            {
                "status": "ONLINE",
                "kuzu_index_complete": True,
                "index_status": "COMPLETE",
                "full_index_file": "kuzu_l2_w1_w10_index.json",
                "corpus_sha256": sha_a,
            }
        ),
        encoding="utf-8",
    )

    # F-A: missing kuzu_l2_w1_w10_index.json -> fail closed
    res_missing = read_lockfree_kuzu_summary_and_dual_graph(ipc_dir=str(ipc_dir), workspace_dir=tmp_path)
    assert res_missing["fresh"] is False
    assert res_missing["index_complete"] is False
    assert res_missing["index_status"] == "WITHDRAWN_FAIL_CLOSED"
    assert res_missing["index_file_present"] is False

    # F-A: empty / invalid JSON index -> fail closed
    index_path.write_text("{corrupt", encoding="utf-8")
    res_corrupt = read_lockfree_kuzu_summary_and_dual_graph(ipc_dir=str(ipc_dir), workspace_dir=tmp_path)
    assert res_corrupt["fresh"] is False
    assert res_corrupt["index_status"] == "WITHDRAWN_FAIL_CLOSED"

    # F-B: corpus_sha256 mismatch -> fail closed
    index_path.write_text(
        json.dumps({"corpus_sha256": sha_b, "w_queries": {"w1": []}}),
        encoding="utf-8",
    )
    res_mismatch = read_lockfree_kuzu_summary_and_dual_graph(ipc_dir=str(ipc_dir), workspace_dir=tmp_path)
    assert res_mismatch["fresh"] is False
    assert res_mismatch["index_complete"] is False
    assert res_mismatch["corpus_sha256_coherent"] is False
    assert res_mismatch["index_status"] == "WITHDRAWN_FAIL_CLOSED"

    # Coherent index + matching corpus_sha256 -> COMPLETE & fresh
    index_path.write_text(
        json.dumps({"corpus_sha256": sha_a, "w_queries": {"w1": [{"fn": "swap"}]}}),
        encoding="utf-8",
    )
    res_ok = read_lockfree_kuzu_summary_and_dual_graph(
        ipc_dir=str(ipc_dir),
        workspace_dir=tmp_path,
        require_index_file=True,
    )
    assert res_ok["fresh"] is True
    assert res_ok["index_complete"] is True
    assert res_ok["index_status"] == "COMPLETE"
    assert res_ok["corpus_sha256"] == sha_a
    assert res_ok["corpus_sha256_coherent"] is True


def test_fc_grpc_hydration_receipt_verification_and_metrics(tmp_path: Path) -> None:
    from scripts.movy_dual_solver_sync_orchestrator import (
        collect_grpc_hydration_receipts_status,
        collect_movy_execution_metrics,
        verify_movy_grpc_hydration_receipt,
    )

    runs_dir = tmp_path / "movy_runs"
    t_dir = runs_dir / "cetus_clmm" / "output_latest"
    t_dir.mkdir(parents=True, exist_ok=True)

    cp = 341905794
    rpc_url = "https://fullnode.mainnet.sui.io:443"
    entries = [
        (
            "0x0000000000000000000000000000000000000000000000000000000000000006",
            12,
            _fixture_sui_digest(1),
        ),
        (
            "0x2e041f3fd93646dcc877f783c1f2b7fa62d30271bdef1f21ef002cebf857bded",
            99,
            _fixture_sui_digest(2),
        ),
    ]
    valid_digest = _canonical_receipt_digest(cp, rpc_url, entries)

    receipt_file = t_dir / "grpc_hydration_receipt.json"
    receipt_file.write_text(
        json.dumps(
            {
                "checkpoint": cp,
                "rpc_url": rpc_url,
                "source_mode": "LOCAL_GRPC_HYDRATED",
                "hydrated_count": 2,
                "requested_count": 2,
                "hydrated_objects": [
                    {"object_id": entries[1][0], "version": entries[1][1], "digest": entries[1][2]},
                    {"object_id": entries[0][0], "version": entries[0][1], "digest": entries[0][2]},
                ],
                "hydration_digest_sha256": valid_digest,
            }
        ),
        encoding="utf-8",
    )

    v_ok = verify_movy_grpc_hydration_receipt(receipt_file, expected_checkpoint=cp)
    assert v_ok["valid"] is True
    assert v_ok["digest_valid"] is True
    assert v_ok["checkpoint_matched"] is True
    assert v_ok["hydrated_count"] == 2

    # Relabeled checkpoint -> fail closed
    v_relabel = verify_movy_grpc_hydration_receipt(receipt_file, expected_checkpoint=cp + 1)
    assert v_relabel["valid"] is False
    assert v_relabel["checkpoint_matched"] is False

    status = collect_grpc_hydration_receipts_status(movy_runs_dir=str(runs_dir), ipc_dir=str(tmp_path / "ipc_none"), expected_checkpoint=cp)
    assert status["receipts_found"] == 1
    assert status["valid_count"] == 1
    assert status["all_valid"] is True

    metrics = collect_movy_execution_metrics(movy_runs_dir=str(runs_dir), expected_checkpoint=cp)
    assert metrics["cetus_clmm"]["grpc_hydration_receipt"]["valid"] is True

    # Empty hydrated_objects -> fail closed
    receipt_file.write_text(
        json.dumps(
            {
                "checkpoint": cp,
                "rpc_url": rpc_url,
                "source_mode": "LOCAL_GRPC_HYDRATED",
                "hydrated_count": 1,
                "requested_count": 1,
                "hydrated_objects": [],
                "hydration_digest_sha256": valid_digest,
            }
        ),
        encoding="utf-8",
    )
    v_empty = verify_movy_grpc_hydration_receipt(receipt_file, expected_checkpoint=cp)
    assert v_empty["valid"] is False
    assert v_empty["reason"] == "empty_hydrated_objects"

    # Tampered digest -> fail closed
    receipt_file.write_text(
        json.dumps(
            {
                "checkpoint": cp,
                "rpc_url": rpc_url,
                "source_mode": "LOCAL_GRPC_HYDRATED",
                "hydrated_count": 1,
                "requested_count": 1,
                "hydrated_objects": [
                    {
                        "object_id": entries[0][0],
                        "version": 12,
                        "digest": entries[0][2],
                    }
                ],
                "hydration_digest_sha256": "0" * 64,
            }
        ),
        encoding="utf-8",
    )
    v_bad_dig = verify_movy_grpc_hydration_receipt(receipt_file, expected_checkpoint=cp)
    assert v_bad_dig["valid"] is False
    assert v_bad_dig["digest_valid"] is False


def test_exporter_accepts_movy_linkage_dependency_entries(tmp_path: Path) -> None:
    from scripts.monitoring import shadow_prometheus_exporter as exporter

    checkpoint = 341905794
    rpc_url = "http://127.0.0.1:9002"
    entries = [
        ("0x" + "4" * 64, 7, _fixture_sui_digest(4)),
        ("0x" + "5" * 64, 8, _fixture_sui_digest(5)),
    ]
    receipt = tmp_path / "grpc_hydration_receipt.json"
    receipt.write_text(
        json.dumps(
            {
                "checkpoint": checkpoint,
                "rpc_url": rpc_url,
                "source_mode": "LOCAL_GRPC_HYDRATED",
                "hydrated_count": 1,
                "requested_count": 1,
                "hydrated_objects": [
                    {"object_id": object_id, "version": version, "digest": digest}
                    for object_id, version, digest in entries
                ],
                "hydration_digest_sha256": _canonical_receipt_digest(
                    checkpoint, rpc_url, entries
                ),
            }
        ),
        encoding="utf-8",
    )
    assert exporter._verify_grpc_hydration_receipt_file(str(receipt)) == "valid"


def test_local_parallax_hydration_tick_delegates_to_real_movy_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.ops import seed_local_parallax_fork_and_master_env as seeder
    import scripts.movy_dual_solver_sync_orchestrator as orch

    runs = tmp_path / "nested" / "movy_runs"
    captured = {}

    def fake_writer(**kwargs):
        captured.update(kwargs)
        return {"status": "HYDRATED_SUCCESS", "valid": True}

    monkeypatch.setattr(seeder, "run_local_grpc_hydration", fake_writer)
    monkeypatch.setattr(orch, "MOVY_RUNS", str(runs))
    result = orch.run_local_parallax_hydration_tick(
        rpc_url="http://127.0.0.1:9002",
        checkpoint=341905794,
        include_packages=[orch.CETUS_CLMM_PACKAGE_ID],
        object_ids=[orch.CANONICAL_ROOT_OBJECTS[0]],
    )
    assert result["valid"] is True
    assert captured["runs_root"] == runs
    assert captured["rpc_endpoint"] == "http://127.0.0.1:9002"
    assert captured["checkpoint"] == 341905794
    assert captured["package_ids"] == [orch.CETUS_CLMM_PACKAGE_ID]
    assert captured["object_ids"] == [orch.CANONICAL_ROOT_OBJECTS[0]]


def test_316_pyth_parity_and_control_keep_keys_and_ptb_seeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.movy_dual_solver_sync_orchestrator as orch

    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "runs"
    seeds_dir = ipc_dir / "seeds"
    seeds_dir.mkdir(parents=True, exist_ok=True)
    runs_dir.mkdir(parents=True, exist_ok=True)

    real_vaa = "ab" * 80
    (ipc_dir / "pyth_vaa_cache.json").write_text(
        json.dumps({"vaa_hex": real_vaa, "observed_price_usd": 3.25}),
        encoding="utf-8",
    )
    monkeypatch.delenv("SHADOW_PYTH_VAA_HEX", raising=False)

    vaa, tel = orch.resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(ipc_dir))
    assert vaa == real_vaa
    assert isinstance(tel["feed_ids"], dict)
    assert tel["freshness_epoch_ms"] == tel["epoch_ms"]
    assert tel["vaa_hex"] == real_vaa
    assert tel["observed_price_usd"] == pytest.approx(3.25)

    # Pre-seed a control with PKG-21A Kùzu fields + cross_protocol_ptb seed
    ctrl_path = ipc_dir / "movy_control_cetus_clmm.json"
    ctrl_path.write_text(
        json.dumps(
            {
                "kuzu_read_outcome": "OK",
                "kuzu_index_complete": True,
                "kuzu_source_detail": "kuzu_l2_summary.json",
            }
        ),
        encoding="utf-8",
    )
    (seeds_dir / "cross_protocol_ptb_cetus_1.json").write_text(
        json.dumps([{"protocol": "cetus", "target": "cetus_clmm", "steps": ["flash_swap", "repay"]}]),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        orch,
        "load_supplemental_corpus_and_mission_sources",
        lambda: {"hints": [], "auto_combos": [], "stats": {}},
    )
    written = orch.generate_target_movy_controls(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(runs_dir),
        solver_witnesses_path=str(tmp_path / "no_wit.json"),
    )
    updated_cetus = json.loads(Path(written["cetus_clmm"]).read_text(encoding="utf-8"))
    assert updated_cetus["kuzu_read_outcome"] == "OK"
    assert updated_cetus["kuzu_index_complete"] is True
    assert updated_cetus["kuzu_source_detail"] == "kuzu_l2_summary.json"
    assert updated_cetus["cross_protocol_ptb_seed_count"] == 1
    assert updated_cetus["pyth_feed_telemetry"]["vaa_hex"] == real_vaa
    assert updated_cetus["pyth_feed_telemetry"]["freshness_epoch_ms"] == updated_cetus["pyth_feed_telemetry"]["epoch_ms"]


def test_gap_m8_real_revela_prover_and_skry_execution_and_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.movy_dual_solver_sync_orchestrator as orch

    pkg_dir = tmp_path / "demo_pkg"
    (pkg_dir / "sources").mkdir(parents=True)
    (pkg_dir / "build").mkdir(parents=True)
    (pkg_dir / "Move.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
    (pkg_dir / "sources" / "vault.move").write_text(
        "module demo::vault { public fun swap(v: &mut Vault, ctx: &TxContext) { assert!(tx_context::sender(ctx) != @0x0, 1); } }",
        encoding="utf-8",
    )
    mv_file = pkg_dir / "build" / "vault.mv"
    mv_file.write_bytes(b"\xa1\x1c\xeb\x0b" + b"\x00" * 16)

    # Case 1: Missing binaries -> honest fail-closed
    monkeypatch.setattr(orch, "_find_tool_bin", lambda name, win_rel=None: None)
    res_missing = orch.forward_movy_candidates_to_orthogonal_frameworks(
        str(pkg_dir), run_cli=True, skip_kuzu_ingest=True
    )
    assert res_missing["revela_decompiler"]["status"] == "ToolUnavailable"
    assert res_missing["sui_prover"]["status"] == "ToolUnavailable"
    assert res_missing["skry_datalog"]["status"] == "HEURISTIC_SOURCE_PARSE_ONLY"
    assert res_missing["skry_datalog"]["skry_binary_executed"] is False

    # Case 2: Binaries present -> execute `revela -b <mv>`, `sui-prover -v -p <dir>`, `skry <dir>` (rc=1 normal findings)
    calls: list[list[str]] = []

    def _fake_find(name: str, win_rel: str = None):
        return f"/usr/local/bin/{name}"

    def _fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        exe = cmd[0]
        if exe.endswith("revela"):
            return SimpleNamespace(returncode=0, stdout="module demo::vault {}", stderr="")
        if exe.endswith("sui-prover"):
            return SimpleNamespace(returncode=0, stdout="Prover: 2 specs verified", stderr="")
        if exe.endswith("skry"):
            return SimpleNamespace(returncode=1, stdout="Found 2 violation(s)\nwarning: unchecked oracle", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(orch, "_find_tool_bin", _fake_find)
    monkeypatch.setattr(orch.subprocess, "run", _fake_run)

    res_live = orch.forward_movy_candidates_to_orthogonal_frameworks(
        str(pkg_dir), run_cli=True, skip_kuzu_ingest=True
    )
    assert res_live["revela_decompiler"]["status"] == "EXECUTED"
    assert res_live["revela_decompiler"]["executed"] is True
    assert res_live["revela_decompiler"]["decompiled_ok"] == 1
    assert res_live["sui_prover"]["status"] == "EXECUTED"
    assert res_live["sui_prover"]["verification_passed"] is True
    assert res_live["skry_datalog"]["status"] == "EXECUTED"
    assert res_live["skry_datalog"]["skry_binary_executed"] is True
    assert res_live["skry_datalog"]["violations_found"] == 2
    assert any(c[:2] == ["/usr/local/bin/revela", "--bytecode"] for c in calls)
    assert any(c[:3] == ["/usr/local/bin/sui-prover", "-v", "-p"] for c in calls)
    assert any(c == ["/usr/local/bin/skry", str(pkg_dir)] for c in calls)


def test_gap_m8_empty_revela_stdout_is_not_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.movy_dual_solver_sync_orchestrator as orch

    pkg_dir = tmp_path / "demo_pkg"
    (pkg_dir / "build").mkdir(parents=True)
    (pkg_dir / "Move.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
    (pkg_dir / "build" / "vault.mv").write_bytes(b"\xa1\x1c\xeb\x0b" + b"\x00" * 16)
    monkeypatch.setattr(orch, "_find_tool_bin", lambda name, win_rel=None: f"/usr/local/bin/{name}")
    monkeypatch.setattr(
        orch.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=" \n\t", stderr=""),
    )
    result = orch.forward_movy_candidates_to_orthogonal_frameworks(
        str(pkg_dir), run_cli=True, skip_kuzu_ingest=True
    )
    assert result["revela_decompiler"]["status"] == "CLI_ERROR"
    assert result["revela_decompiler"]["decompiled_ok"] == 0
    assert result["revela_decompiler"]["decompiled_failed"] == 1


def test_adk_rust_controller_runner_and_bandit_scheduler_harmonization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sui_audit_workflow.adk_canonical_pipeline import (
        AgentParameters,
        ExecutorAgent,
        VerifierAgent,
        VerifierParameters,
    )
    from sui_audit_workflow import scheduler as sched
    from sui_audit_workflow.triplet_matrix_and_control import ContextualBanditScheduler

    executor = ExecutorAgent(AgentParameters("ExecutorAgent", ["movy_sui_fuzz"]))
    off = executor.run_rust_controller_audit("NAVI_Prime", "lending", execute_live_commands=False)
    assert off["status"] == "SkippedOfflineOrIsolated"
    assert off["executed"] is False

    monkeypatch.setattr("sui_audit_workflow.adk_canonical_pipeline.shutil.which", lambda _n: None)
    monkeypatch.setattr("sui_audit_workflow.adk_canonical_pipeline.PROJECT_ROOT", tmp_path / "empty_root")
    missing = executor.run_rust_controller_audit("NAVI_Prime", "lending", execute_live_commands=True)
    assert missing["status"] == "ToolUnavailable"
    assert missing["executed"] is False

    fake_ctrl = tmp_path / "shadow-rust-controller"
    fake_ctrl.write_text("", encoding="utf-8")
    monkeypatch.setattr("sui_audit_workflow.adk_canonical_pipeline.shutil.which", lambda name: str(fake_ctrl) if "shadow-rust-controller" in name else None)
    monkeypatch.setattr(
        "sui_audit_workflow.adk_canonical_pipeline.subprocess.run",
        lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="audit dry-run ok", stderr=""),
    )
    live = executor.run_rust_controller_audit("NAVI_Prime", "lending", execute_live_commands=True)
    assert live["status"] == "ExecutedNative"
    assert live["executed"] is True
    assert "--dry-run" in live["command"]

    verifier = VerifierAgent(
        AgentParameters("VerifierAgent", ["sui_prover"]),
        VerifierParameters(["inv_solvency"], ["lending"]),
    )
    monkeypatch.setattr(
        verifier.runner,
        "check_native_cli_health",
        lambda timeout_sec=3.0: {"sui-prover": {"status": "ToolUnavailable"}, "z3": {"status": "Available"}},
    )
    v_res = verifier.verify_specifications("NAVI_Prime", {"package_id": "0x834a", "target_function": "borrow"}, execute_live_commands=True)
    assert v_res["provenance"] == "CALIBRATION_TOY_MODEL_ONLY"
    assert v_res["is_mainnet_finding"] is False
    assert v_res["live_prover_health"]["executed"] is True

    # UCB / Bayes canonical parity with scheduler.py
    assert ContextualBanditScheduler.DEFAULT_GAMMA == pytest.approx(sched.CANONICAL_UCB_GAMMA)
    assert ContextualBanditScheduler.CANONICAL_REWARD_WEIGHTS == sched.CANONICAL_REWARD_WEIGHTS
    assert ContextualBanditScheduler.CANONICAL_GATE_B_THRESHOLD == pytest.approx(sched.CANONICAL_GATE_B_THRESHOLD)
    post = ContextualBanditScheduler.evaluate_two_witness_posterior()
    assert post["posterior"] == pytest.approx(sched.compute_two_witness_posterior())
    assert post["gate_b_confirmed"] is True
