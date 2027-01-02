"""Offline tests for PKG-85 atomic Jetson->Azure/GCP receipt validation and SHA-256 verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

from scripts.ops.sync_jetson_leontief_cross_node import (
    DEFAULT_RECEIPT_OUT,
    SBF_MAGIC,
    _resolve_allowed_azure_host,
    _resolve_allowed_gcp_instance,
    _resolve_allowed_jetson_host,
    _resolve_allowed_receipt_out,
    _verify_remote_sha_output,
    build_atomic_bundle_tar,
    sha256_file,
    validate_staged_jetson_artifacts,
    write_receipt_atomically,
)


def _write_valid_stage_fixture(stage_dir: Path, checkpoint: int = 341905794) -> None:
    stage_dir.mkdir(parents=True, exist_ok=True)
    # 1. Valid SBF with SBF_END1 + SHA-256 trailer
    body = bytearray()
    body.extend(SBF_MAGIC)
    body.extend(b"\x11" * 32)
    body.extend(struct.pack("<QQI", checkpoint, 1765106400_000_000_000, 1))
    body.extend(b"\x00" * 64)
    body.extend(b"SBF_END1")
    trailer_sha = hashlib.sha256(bytes(body)).digest()
    (stage_dir / "leontief_atlas_priors.sbf").write_bytes(bytes(body) + trailer_sha)

    # 2. Valid Arrow IPC
    table = pa.table({"doc_package_key": ["cetus_clmm"], "bounded_e1_prior": [0.18]}).replace_schema_metadata({
        "checkpoint_seq": str(checkpoint), "snapshot_sha256": "11" * 32,
    })
    with (stage_dir / "leontief_atlas_priors.arrow").open("wb") as dst:
        with ipc.new_file(dst, table.schema) as writer:
            writer.write_table(table)

    # 3. Valid priors JSON & domain_gap_hypotheses.json
    (stage_dir / "leontief_atlas_priors.json").write_text(
        json.dumps({
            "domain_nodes_count": 529,
            "checkpoint_seq": checkpoint,
            "snapshot_sha256": "11" * 32,
            "priors": [
                {
                    "mission_id": "MISSION-FN-1",
                    "doc_package_key": "cetus_clmm",
                    "spectral_radius_hat": 0.42,
                    "kappa_cond": 3.5,
                    "stage_effort_x": 0.12,
                    "adjoint_y": 0.19,
                    "bounded_e1_prior": 0.18,
                }
            ],
        }),
        encoding="utf-8",
    )
    (stage_dir / "domain_gap_hypotheses.json").write_text(
        json.dumps({
            "checkpoint_seq": checkpoint,
            "backend": "cuda_13_2_cusparse_fp64_8op",
            "node_count": 29196,
            "nnz": 112182,
            "all_8_operators_executed": True,
            "all_guards_passed": True,
            "mrr_comparison": {"combined_8op": 0.986957},
        }),
        encoding="utf-8",
    )


def test_pkg85_validates_jetson_artifacts_and_builds_receipt_tar(tmp_path: Path) -> None:
    stage = tmp_path / "stage"
    _write_valid_stage_fixture(stage, checkpoint=341905794)

    receipt = validate_staged_jetson_artifacts(stage, expected_checkpoint=341905794)
    assert receipt["checkpoint"] == 341905794
    assert receipt["checkpoint_seq"] == 341905794
    assert isinstance(receipt["generation"], int) and receipt["generation"] > 0
    assert receipt["node_count"] == 29196
    assert receipt["all_8_operators_executed"] is True
    assert receipt["all_guards_passed"] is True
    assert len(receipt["arrow_sha256"]) == 64
    assert len(receipt["sbf_sha256"]) == 64

    receipt_path = write_receipt_atomically(stage, receipt)
    tar_path = tmp_path / "bundle.tgz"
    build_atomic_bundle_tar(stage, tar_path)
    assert tar_path.is_file() and tar_path.stat().st_size > 0

    expected = {
        "leontief_atlas_priors.arrow": receipt["arrow_sha256"],
        "leontief_atlas_priors.sbf": receipt["sbf_sha256"],
        "domain_gap_hypotheses.json": receipt["hypotheses_sha256"],
        "jetson_delivery_receipt.json": sha256_file(receipt_path),
    }
    stdout_fake = "\n".join(f"{digest}  /dev/shm/shadow_ipc/jetson/{name}" for name, digest in expected.items())
    ver = _verify_remote_sha_output("azure", "azureuser@40.90.237.97", stdout_fake, expected)
    assert ver["sha256_verified"] is True


def test_pkg85_rejects_checkpoint_mismatch_and_sha_mismatch(tmp_path: Path) -> None:
    stage = tmp_path / "stage_bad"
    _write_valid_stage_fixture(stage, checkpoint=337017592)

    with pytest.raises(ValueError, match="Checkpoint mismatch"):
        validate_staged_jetson_artifacts(stage, expected_checkpoint=341905794)

    with pytest.raises(RuntimeError, match="SHA-256 verification failed"):
        _verify_remote_sha_output(
            "gcp",
            "shadow-spot-control",
            "0" * 64 + "  /dev/shm/shadow_ipc/jetson/leontief_atlas_priors.arrow\n",
            {"leontief_atlas_priors.arrow": "f" * 64},
        )


def test_pkg85_rejects_disallowed_hosts_and_receipt_paths(tmp_path: Path) -> None:
    assert _resolve_allowed_jetson_host("lan") == "or@192.168.178.36"
    # Active defaults follow the owner-approved basar.ersin5 topology.
    # Stopped Ersin3 hosts require an explicit rollback alias and raw old
    # addresses must never be selected implicitly.
    assert _resolve_allowed_azure_host("prod") == "azureuser@20.7.147.218"
    assert _resolve_allowed_azure_host("vm1") == "azureuser@20.7.147.218"
    assert _resolve_allowed_azure_host("heavy") == "azureuser@20.84.49.17"
    assert _resolve_allowed_azure_host("vm2") == "azureuser@20.84.49.17"
    assert _resolve_allowed_azure_host("rollback-ersin3-vm1") == "azureuser@57.162.26.130"
    assert _resolve_allowed_azure_host("rollback-ersin3-vm2") == "azureuser@135.222.208.253"
    for retired in ("azureuser@57.162.26.130", "azureuser@135.222.208.253"):
        with pytest.raises(ValueError, match="Unsupported Azure host"):
            _resolve_allowed_azure_host(retired)
    assert _resolve_allowed_azure_host("both") == "both"
    assert _resolve_allowed_azure_host("legacy") == "azureuser@172.191.172.47"
    assert _resolve_allowed_azure_host("rollback2") == "azureuser@20.121.136.17"
    # the retired pre-migration heavy host is no longer resolvable at all
    with pytest.raises(ValueError, match="Unsupported Azure host"):
        _resolve_allowed_azure_host("azureuser@20.83.33.78")
    assert _resolve_allowed_gcp_instance("prod") == "shadow-gcp-worker"
    assert _resolve_allowed_receipt_out(str(DEFAULT_RECEIPT_OUT)) == DEFAULT_RECEIPT_OUT

    with pytest.raises(ValueError, match="Unsupported Jetson host"):
        _resolve_allowed_jetson_host("-oProxyCommand=id")
    with pytest.raises(ValueError, match="Unsupported Azure host"):
        _resolve_allowed_azure_host("evil.example.org")
    with pytest.raises(ValueError, match="Unsupported GCP instance"):
        _resolve_allowed_gcp_instance("--help")
    with pytest.raises(ValueError, match="canonical"):
        _resolve_allowed_receipt_out(str(tmp_path / "outside.json"))


@pytest.mark.parametrize("mutation,match", [
    ("sbf_checkpoint", "Checkpoint mismatch in SBF"),
    ("json_checkpoint", "Checkpoint mismatch in priors JSON"),
    ("arrow_checkpoint", "Checkpoint mismatch in Arrow"),
    ("snapshot", "Snapshot mismatch"),
    ("row_count", "Row count mismatch"),
    ("guard", "Not all priors"),
])
def test_rejects_mixed_or_invalid_artifacts(tmp_path, mutation, match):
    _write_valid_stage_fixture(tmp_path)
    if mutation == "sbf_checkpoint":
        path = tmp_path / "leontief_atlas_priors.sbf"
        body = bytearray(path.read_bytes()[:-32])
        struct.pack_into("<Q", body, 48, 1)
        path.write_bytes(body + hashlib.sha256(body).digest())
    elif mutation == "arrow_checkpoint":
        path = tmp_path / "leontief_atlas_priors.arrow"
        with path.open("rb") as src:
            table = ipc.open_file(src).read_all()
        table = table.replace_schema_metadata({"checkpoint_seq": "1", "snapshot_sha256": "11" * 32})
        with path.open("wb") as dst, ipc.new_file(dst, table.schema) as writer:
            writer.write_table(table)
    else:
        path = tmp_path / "leontief_atlas_priors.json"
        doc = json.loads(path.read_text())
        if mutation == "json_checkpoint":
            doc["checkpoint_seq"] = 1
        elif mutation == "snapshot":
            doc["snapshot_sha256"] = "22" * 32
        elif mutation == "row_count":
            doc["priors"].append(dict(doc["priors"][0]))
        elif mutation == "guard":
            doc["priors"][0]["spectral_radius_hat"] = 2.0
        path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match=match):
        validate_staged_jetson_artifacts(tmp_path)


def test_dual_delivery_uses_active_targets_only(tmp_path, monkeypatch):
    from scripts.ops import sync_jetson_leontief_cross_node as sync
    from types import SimpleNamespace
    commands = []
    monkeypatch.setattr(sync.shutil, "which", lambda _: "gcloud")
    def run(argv, **kwargs):
        commands.append(argv)
        return SimpleNamespace(stdout="a" * 64 + "  /dev/shm/shadow_ipc/jetson/test.json\n")
    monkeypatch.setattr(sync.subprocess, "run", run)
    result = sync.deliver_to_gcp(tmp_path / "fixture.tgz", {"test.json": "a" * 64}, instance="both")
    assert result["sha256_verified"]
    assert len(commands) == 4
    for argv in commands[:2]:
        assert "--project=groovy-camera-517513-i1" in argv
        assert "--zone=europe-west3-b" in argv
    for argv in commands[2:]:
        assert "--project=cs-poc-ztew0bop6s0tpsplajemt7d" in argv
        assert "--zone=europe-west3-a" in argv
    assert commands[3][3] == "shadow-spot-recovery"
    with pytest.raises(ValueError, match="target/project/zone mismatch"):
        sync.deliver_to_gcp(tmp_path / "fixture.tgz", {}, project="shadow1-517117")
    with pytest.raises(ValueError, match="Unsupported GCP instance"):
        sync._resolve_allowed_gcp_instance("instance-20261210-151437")


def test_dual_azure_delivery_uses_current_hosts_and_explicit_key(tmp_path, monkeypatch):
    from scripts.ops import sync_jetson_leontief_cross_node as sync
    from types import SimpleNamespace

    commands = []

    def run(argv, **kwargs):
        commands.append(argv)
        return SimpleNamespace(stdout="a" * 64 + "  /srv/shadow/prod/ipc/jetson/test.json\n")

    monkeypatch.setattr(sync.subprocess, "run", run)
    key = tmp_path / "vm2_key.pem"
    key.write_text("test-only-key-material", encoding="utf-8")
    result = sync.deliver_to_azure(
        tmp_path / "fixture.tgz", {"test.json": "a" * 64}, host="both", ssh_key=str(key),
        connect_timeout_s=60,
    )
    assert result["node"] == "azure_dual"
    assert result["sha256_verified"] is True
    assert len(commands) == 4
    for host in ("azureuser@20.7.147.218", "azureuser@20.84.49.17"):
        assert sum(any(host in arg for arg in argv) for argv in commands) == 2
    assert all("-i" in argv and str(key) in argv for argv in commands)
    assert all("ConnectTimeout=60" in argv for argv in commands)
    assert all("gcloud" not in argv for argv in commands)


@pytest.mark.parametrize("changed", [False, True])
def test_pull_binds_all_files_to_stable_source_generation(tmp_path, monkeypatch, changed):
    from scripts.ops import sync_jetson_leontief_cross_node as sync
    hashes = {name: hashlib.sha256(name.encode()).hexdigest() for name in sync.ARTIFACT_FILES}
    after = dict(hashes)
    if changed:
        after["leontief_atlas_priors.arrow"] = "f" * 64
    manifests = iter([hashes, after])
    monkeypatch.setattr(sync, "_read_jetson_hashes", lambda host: next(manifests))
    def run(argv, **kwargs):
        name = argv[-2].rsplit("/", 1)[1]
        Path(argv[-1]).write_bytes(name.encode())
    monkeypatch.setattr(sync.subprocess, "run", run)
    if changed:
        with pytest.raises(ValueError, match="generation changed"):
            sync.pull_from_jetson(tmp_path)
    else:
        sync.pull_from_jetson(tmp_path)
        assert all(sync.sha256_file(tmp_path / name) == sha for name, sha in hashes.items())


def test_receipt_is_published_last_and_json_hash_read_back():
    from scripts.ops import sync_jetson_leontief_cross_node as sync
    script = sync._remote_install_script()
    order = "leontief_atlas_priors.arrow leontief_atlas_priors.sbf leontief_atlas_priors.json domain_gap_hypotheses.json jetson_delivery_receipt.json; do"
    assert order in script
    assert "/jetson/leontief_atlas_priors.json" in script.split("sha256sum ")[-1]
    assert "/srv/shadow/prod/ipc/jetson" in script
    assert 'IPC_ROOT=\"${SHADOW_IPC_DIR:-/srv/shadow/prod/ipc}\"' in script
    assert 'case \"$IPC_ROOT\" in /srv/shadow/prod/ipc|/dev/shm/shadow_ipc)' in script
    assert "JETSON_BACKUP=" in script
