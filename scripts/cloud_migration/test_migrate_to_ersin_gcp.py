#!/usr/bin/env python3
"""Unit tests for scripts/cloud_migration/migrate_to_ersin_gcp.py and align_canonical_bq_views_and_tvfs.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import align_canonical_bq_views_and_tvfs as align_mod  # noqa: E402
import migrate_to_ersin_gcp as mig  # noqa: E402


def test_build_isolated_env_never_inherits_quota_project(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLOUDSDK_CORE_PROJECT", "project-6edb9a2f-24f9-4dec-a8c")
    monkeypatch.setenv("CLOUDSDK_BILLING_QUOTA_PROJECT", "project-6edb9a2f-24f9-4dec-a8c")

    env = mig.build_isolated_env(account="ersin.basar@web.de", project="shadow-ersin-prod")
    assert env["CLOUDSDK_CORE_DISABLE_PROMPTS"] == "1"
    assert env["CLOUDSDK_BILLING_QUOTA_PROJECT"] == ""
    assert env["CLOUDSDK_CORE_ACCOUNT"] == "ersin.basar@web.de"
    assert env["CLOUDSDK_CORE_PROJECT"] == "shadow-ersin-prod"


def test_destination_buckets_cover_all_four_canonical_roles() -> None:
    buckets = mig.destination_buckets("shadow-ersin-prod")
    assert buckets == {
        "artifacts": "gs://shadow-ersin-prod-asi-arch-artifacts",
        "knowledge": "gs://shadow-ersin-prod-asi-knowledge",
        "backups": "gs://shadow-ersin-prod-disk-and-vm-backups",
        "knowledge_base": "gs://shadow-ersin-prod-knowledge-base",
    }


def test_spot_vm_commands_enforce_spot_stop_persistent_disk_and_iap_only() -> None:
    cfg = mig.MigrationConfig(
        dest_account="ersin.basar@web.de",
        dest_project="shadow-ersin-prod",
        zone="europe-west3-a",
        machine_type="e2-highmem-8",
        boot_disk_gb=50,
        data_disk_gb=200,
    )
    cmds = mig.build_spot_vm_commands(cfg)

    vm_cmd = cmds["spot_vm_create"]
    assert "--provisioning-model=SPOT" in vm_cmd
    assert "--instance-termination-action=STOP" in vm_cmd
    assert "--no-boot-disk-auto-delete" in vm_cmd
    assert any("auto-delete=no" in arg for arg in vm_cmd)
    assert "--zone=europe-west3-a" in vm_cmd
    assert "--account=ersin.basar@web.de" in vm_cmd
    assert "--project=shadow-ersin-prod" in vm_cmd
    assert "--shielded-secure-boot" in vm_cmd

    fw_cmd = cmds["firewall_create"]
    assert f"--source-ranges={mig.IAP_SSH_RANGE}" in fw_cmd
    assert "--rules=tcp:22" in fw_cmd
    assert "0.0.0.0/0" not in " ".join(fw_cmd)


def test_apply_fails_closed_when_account_not_authenticated(capsys: pytest.CaptureFixture[str]) -> None:
    fake_auth = subprocess.CompletedProcess(
        args=["gcloud", "auth", "list"],
        returncode=0,
        stdout=json.dumps([{"account": "silaeren2018@protonmail.com", "status": "ACTIVE"}]),
        stderr="",
    )
    fake_bq = subprocess.CompletedProcess(args=["bq", "ls"], returncode=1, stdout="", stderr="not mocked")

    with mock.patch.object(mig, "run_cli", side_effect=[fake_auth, fake_bq, fake_bq]):
        rc = mig.main(["--dest-account=ersin.basar@web.de", "--dest-project=shadow-ersin-prod", "--apply"])

    assert rc == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "BLOCKED_AUTH_OR_BILLING"
    assert payload["auth_and_billing"]["authenticated"] is False
    assert "gcloud auth login ersin.basar@web.de" in payload["auth_and_billing"]["remediation"]


def test_dry_run_reports_blocked_and_normalizes_account_case(capsys: pytest.CaptureFixture[str]) -> None:
    fake_auth = subprocess.CompletedProcess(
        args=["gcloud", "auth", "list"],
        returncode=0,
        stdout=json.dumps([{"account": "Ersin.basar@web.de", "status": "ACTIVE"}]),
        stderr="",
    )
    empty = subprocess.CompletedProcess(args=["gcloud"], returncode=0, stdout="[]", stderr="")
    fail = subprocess.CompletedProcess(args=["bq"], returncode=1, stdout="", stderr="not mocked")

    with mock.patch.object(mig, "run_cli", side_effect=[fake_auth, empty, empty] + [fail] * 10) as run:
        rc = mig.main(["--dest-account=ersin.basar@web.de", "--phase=preflight", "--dry-run"])

    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "DRY_RUN_BLOCKED_AUTH_OR_BILLING"
    assert payload["auth_and_billing"]["authenticated"] is True
    assert payload["auth_and_billing"]["dest_account"] == "Ersin.basar@web.de"
    projects_call = run.call_args_list[1].args[0]
    assert "--account=Ersin.basar@web.de" in projects_call


def test_execute_spot_vm_skips_when_instance_already_exists() -> None:
    cfg = mig.MigrationConfig(dest_project="shadow-ersin-prod", apply=True)
    res = mig.execute_spot_vm(cfg, {"vm_already_exists": True, "existing_instances": [{"name": "shadow-spot-control"}]})
    assert res["status"] == "skipped_already_exists"


def test_local_mirrors_inventory_detects_workspace_backups() -> None:
    inv = mig.inventory_local_mirrors()
    assert inv["local-mirror/cloud_results_backup"]["exists"] is True
    assert inv["local-mirror/cloud_results_backup"]["files"] >= 500
    assert inv["local-mirror/knowledge"]["exists"] is True
    assert inv["local-mirror/knowledge_stores"]["exists"] is True


def test_align_canonical_avoids_self_referential_copy_when_source_equals_target() -> None:
    same_ds_stmts = align_mod.generate_alignment_statements("shadow-ersin-prod", "shadow_asi_arch", "shadow_asi_arch")
    kinds_names = [(k, n) for k, n, _ in same_ds_stmts]
    assert ("TABLE_SYNC", "dual_graph_nodes") not in kinds_names
    assert ("VIEW", "view_cross_protocol_bug_discovery_4stage") not in kinds_names
    assert ("TABLE", "ucb1_bandit_arm_bi_telemetry") in kinds_names
    assert ("VIEW", "v_ucb1_bandit_arm_performance") in kinds_names
    tvf_names = [n for k, n, _ in same_ds_stmts if k == "TABLE FUNCTION"]
    assert len(tvf_names) == 6

    cross_ds_stmts = align_mod.generate_alignment_statements(
        "project-6edb9a2f-24f9-4dec-a8c", "shadow_asi_arch", "shadow_asi_arch_from_513712_20261114"
    )
    assert len(cross_ds_stmts) == len(same_ds_stmts) + 5
