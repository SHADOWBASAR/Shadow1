"""Scratch-only S1 plan/receipt regressions; no guest or production queue writes."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts" / "ops" / "secondary_s1_canary.py"
spec_loader = importlib.util.spec_from_file_location("secondary_s1_canary", MODULE)
s1 = importlib.util.module_from_spec(spec_loader)
spec_loader.loader.exec_module(s1)


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def fixture(tmp_path):
    package = "0xabc123"
    target = "cetus_clmm"
    checkpoint = 341905794
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"package_id": package, "checkpoint": checkpoint, "target": target, "rng_seed": 17}))
    move = tmp_path / "source.move"
    move.write_text("module 0xabc123::canary { public fun test() {} }\n")
    smt = tmp_path / "source.smt2"
    smt.write_text(";; [BYTECODE_GROUNDED_SMT2]\n;; S1 target=cetus_clmm package=0xabc123 checkpoint=341905794\n(set-logic QF_BV)\n(assert (= #b1 #b1))\n(check-sat)\n")
    movy = tmp_path / "movy"
    movy.write_bytes(b"pinned movy binary fixture")
    formal = tmp_path / "z3"
    formal.write_bytes(b"pinned z3 binary fixture")
    data = {"schema_version": s1.SCHEMA, "node_role": "gcp_secondary_hybrid",
            "target": target, "package_id": package, "checkpoint": checkpoint,
            "generation": 7, "source_revision": "a" * 40,
            "seed_path": str(seed), "seed_sha256": sha(seed.read_bytes()),
            "move_file": str(move), "move_sha256": sha(move.read_bytes()),
            "smt_file": str(smt), "smt_sha256": sha(smt.read_bytes()),
            "movy_binary": str(movy), "movy_sha256": sha(movy.read_bytes()),
            "formal_binary": str(formal), "formal_sha256": sha(formal.read_bytes()),
            "output_dir": str(tmp_path / "output"), "receipt_path": str(tmp_path / "receipt.json"),
            "rpc_url": "http://127.0.0.1:9002", "time_limit_secs": 60}
    return data, tmp_path


def receipt(planned):
    return {**planned["identity"], "job_id": planned["job_id"], "timestamp_utc": int(time.time()),
            "fork_role": "unpatched", "azure_ack": False, "evidence_tier": "E1_LOCAL",
            "movy_exit": 0, "formal_exit": 0, "verified_targets": 1,
            "formal_verdict": "unsat", "formal_stdout_sha256": sha(b"unsat\n"),
            "movy_stdout_sha256": sha(b"movy output\n")}


def test_exactly_one_movy_and_one_z3_without_shared_paths(fixture):
    data, root = fixture
    planned = s1.plan(data, root)
    assert len(planned["argv"]) == 2
    assert planned["argv"][0][1:3] == ["sui", "fuzz"]
    assert "--onchains" in planned["argv"][0]
    assert planned["argv"][0][planned["argv"][0].index("--seed") + 1] == "17"
    assert planned["argv"][0][planned["argv"][0].index("--checkpoint") + 1] == "341905794"
    assert planned["argv"][1][1] == "-smt2"
    assert s1.validate_receipt(planned, receipt(planned))
    with pytest.raises(s1.GateError):
        s1.execute(planned)
    assert not Path(data["output_dir"]).exists()


@pytest.mark.parametrize("change", [
    {"timestamp_utc": None}, {"timestamp_utc": 1}, {"timestamp_utc": 2**62},
    {"generation": 6}, {"fork_role": "patched"}, {"fork_role": "same_fork"},
    {"azure_ack": True}, {"evidence_tier": "E2"}, {"job_id": "a" * 64},
    {"verified_targets": 0}, {"verified_targets": True}, {"formal_verdict": "PASS"},
    {"formal_stdout_sha256": ""}, {"formal_exit": 1}, {"movy_exit": 1},
])
def test_receipt_negative_cases(fixture, change):
    data, root = fixture
    planned = s1.plan(data, root)
    bad = receipt(planned)
    bad.update(change)
    with pytest.raises(s1.GateError):
        s1.validate_receipt(planned, bad)


def test_missing_receipt_and_stale_min_generation(fixture):
    data, root = fixture
    planned = s1.plan(data, root)
    with pytest.raises(FileNotFoundError):
        s1._load(Path(data["receipt_path"]))
    with pytest.raises(s1.GateError):
        s1.validate_receipt(planned, receipt(planned), min_generation=8)


@pytest.mark.parametrize("key,value", [
    ("target", "cetus;touch /tmp/unsafe"), ("package_id", "0xabc123;id"),
    ("rpc_url", "http://127.0.0.1:9002/;id"),
    ("rpc_url", "http://evil@127.0.0.1:9002"),
    ("output_dir", "/dev/shm/shadow_ipc"),
    ("time_limit_secs", 301), ("checkpoint", 0), ("source_revision", "not-a-revision"),
])
def test_fail_closed_bad_args_and_shell_injection(fixture, key, value):
    data, root = fixture
    data[key] = value
    with pytest.raises(s1.GateError):
        s1.plan(data, root)


def test_path_collision_and_symlink_escape(fixture, tmp_path):
    data, root = fixture
    data["receipt_path"] = data["output_dir"]
    with pytest.raises(s1.GateError):
        s1.plan(data, root)
    data["receipt_path"] = str(root / "receipt.json")
    data["output_dir"] = data["seed_path"]
    with pytest.raises(s1.GateError):
        s1.plan(data, root)
    external = tmp_path.parent / (tmp_path.name + "-external")
    external.write_text("external")
    link = root / "escape.json"
    try:
        link.symlink_to(external)
    except OSError:
        pytest.skip("symlink creation unavailable")
    data["seed_path"] = str(link)
    with pytest.raises(s1.GateError):
        s1.plan(data, root)


def test_deduplicated_job_id_and_no_overwrite(fixture):
    data, root = fixture
    first = s1.plan(data, root)
    assert s1.plan(dict(data), root)["job_id"] == first["job_id"]
    data["generation"] += 1
    assert s1.plan(data, root)["job_id"] != first["job_id"]
    Path(data["receipt_path"]).write_text("existing unrelated receipt")
    with pytest.raises(s1.GateError):
        s1.plan(data, root)


def test_cli_dry_run_and_missing_spec(fixture, capsys):
    data, root = fixture
    path = root / "plan.json"
    path.write_text(json.dumps(data))
    assert s1.main(["--scratch", str(root), "--spec", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "dry_run"
    assert not Path(data["output_dir"]).exists()
    assert s1.main(["--scratch", str(root), "--spec", str(root / "absent.json")]) == 2


def test_formal_empty_or_unbound_inputs_rejected(fixture):
    data, root = fixture
    move = Path(data["move_file"])
    move.write_text("module 0xdead::wrong {}")
    data["move_sha256"] = sha(move.read_bytes())
    with pytest.raises(s1.GateError):
        s1.plan(data, root)
    move.write_text("module 0xabc123::valid {}")
    data["move_sha256"] = sha(move.read_bytes())
    smt = Path(data["smt_file"])
    smt.write_text("(check-sat)\n")
    data["smt_sha256"] = sha(smt.read_bytes())
    with pytest.raises(s1.GateError):
        s1.plan(data, root)
