#!/usr/bin/env python3
"""Regression tests for scripts/cloud_migration/migrate_to_ersin_gcp.py (PKG-79 Spot VM)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

MIGRATION_DIR = Path(__file__).resolve().parent.parent / "scripts" / "cloud_migration"
if str(MIGRATION_DIR) not in sys.path:
    sys.path.insert(0, str(MIGRATION_DIR))

import migrate_to_ersin_gcp as mig  # noqa: E402


def test_defaults_target_12_vcpu_over_100gb_ram_with_e2_highmem_16_fallback() -> None:
    assert mig.DEFAULT_MACHINE_TYPE == "n2-custom-12-114688-ext"
    assert mig.DEFAULT_FALLBACK_MACHINE_TYPE == "e2-highmem-16"
    assert mig.DEFAULT_SHM_SIZE_GB == 32
    assert mig._normalize_custom_machine_type("n2-custom-12-114688") == "n2-custom-12-114688-ext"
    family, vcpus = mig._parse_machine_vcpus(mig.DEFAULT_MACHINE_TYPE)
    assert family == "n2"
    assert vcpus == 12
    # 114688 MiB == 112 GiB == 120.26 GB (> 100 GB RAM)
    assert 114688 / 1024 == 112


def test_spot_vm_commands_include_12vcpu_spot_startup_metadata_and_iap_only() -> None:
    cfg = mig.MigrationConfig(
        dest_account="Ersin.basar@web.de",
        dest_project="project-6edb9a2f-24f9-4dec-a8c",
        zone="europe-west3-a",
    )
    cmds = mig.build_spot_vm_commands(cfg)

    vm_cmd = cmds["spot_vm_create"]
    assert "--machine-type=n2-custom-12-114688-ext" in vm_cmd
    assert "--provisioning-model=SPOT" in vm_cmd
    assert "--instance-termination-action=STOP" in vm_cmd
    assert "--maintenance-policy=TERMINATE" in vm_cmd
    assert "--no-boot-disk-auto-delete" in vm_cmd
    assert any("auto-delete=no" in arg for arg in vm_cmd)
    assert "--metadata=enable-oslogin=TRUE" in vm_cmd
    assert any(arg.startswith("--metadata-from-file=startup-script=") for arg in vm_cmd)
    assert "--billing-project=project-6edb9a2f-24f9-4dec-a8c" in vm_cmd
    assert "shadow-511912" not in " ".join(vm_cmd)

    fw_cmd = cmds["firewall_create"]
    assert f"--source-ranges={mig.IAP_SSH_RANGE}" in fw_cmd
    assert "--rules=tcp:22" in fw_cmd
    assert "0.0.0.0/0" not in " ".join(fw_cmd)


def test_startup_script_configures_32g_dev_shm_and_iap_ssh_without_tmp() -> None:
    script = mig.build_spot_vm_startup_script(32)
    assert script.startswith("#!/bin/sh\n")
    assert "mount -o remount,size=32G /dev/shm" in script
    assert "tmpfs /dev/shm tmpfs defaults,nosuid,nodev,size=32G 0 0" in script
    assert "PasswordAuthentication no" in script
    assert "PermitRootLogin no" in script
    assert "/tmp" not in script

    with pytest.raises(ValueError):
        mig.build_spot_vm_startup_script(0)


def test_select_machine_type_keeps_n2_when_quota_sufficient() -> None:
    cfg = mig.MigrationConfig(dest_project="project-6edb9a2f-24f9-4dec-a8c")
    compute_check = {"quotas": {"N2_CPUS": {"usage": 0.0, "limit": 32.0}}}
    selection = mig.select_spot_vm_machine_type(cfg, compute_check)
    assert selection["machine_type"] == "n2-custom-12-114688-ext"
    assert selection["fallback_applied"] is False
    assert selection["reason"] is None


def test_select_machine_type_falls_back_to_e2_highmem_16_when_n2_quota_below_12() -> None:
    cfg = mig.MigrationConfig(dest_project="project-6edb9a2f-24f9-4dec-a8c")
    compute_check = {"quotas": {"N2_CPUS": {"usage": 0.0, "limit": 8.0}}}
    selection = mig.select_spot_vm_machine_type(cfg, compute_check)
    assert selection["machine_type"] == "e2-highmem-16"
    assert selection["fallback_applied"] is True
    assert "N2_CPUS" in (selection["reason"] or "")


def test_select_machine_type_falls_back_when_available_n2_cpus_below_12() -> None:
    cfg = mig.MigrationConfig(dest_project="project-6edb9a2f-24f9-4dec-a8c")
    compute_check = {"quotas": {"N2_CPUS": {"usage": 24.0, "limit": 32.0}}}
    selection = mig.select_spot_vm_machine_type(cfg, compute_check)
    assert selection["machine_type"] == "e2-highmem-16"
    assert selection["fallback_applied"] is True


def test_execute_spot_vm_dry_run_surfaces_startup_script_and_fallback() -> None:
    cfg = mig.MigrationConfig(
        dest_account="Ersin.basar@web.de",
        dest_project="project-6edb9a2f-24f9-4dec-a8c",
        apply=False,
    )
    res = mig.execute_spot_vm(cfg, {"quotas": {"N2_CPUS": {"usage": 0.0, "limit": 8.0}}})
    assert res["status"] == "dry_run"
    assert res["selected_machine_type"] == "e2-highmem-16"
    assert res["fallback_applied"] is True
    assert res["shm_size_gb"] == 32
    assert "size=32G /dev/shm" in res["startup_script"]
    assert "--machine-type=e2-highmem-16" in res["commands"]["spot_vm_create"]


def test_execute_spot_vm_apply_retries_with_fallback_on_n2_quota_error() -> None:
    cfg = mig.MigrationConfig(
        dest_account="Ersin.basar@web.de",
        dest_project="project-6edb9a2f-24f9-4dec-a8c",
        apply=True,
    )
    observed_startup_contents: list[str] = []

    def fake_run_cli(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        if "firewall-rules" in args and "describe" in args:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="{}", stderr="")
        if "disks" in args and "describe" in args:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="{}", stderr="")
        if "instances" in args and "create" in args:
            for item in args:
                if item.startswith("--metadata-from-file=startup-script="):
                    script_path = Path(item.split("=", 2)[2])
                    observed_startup_contents.append(script_path.read_text(encoding="utf-8"))
            if "--machine-type=n2-custom-12-114688-ext" in args:
                return subprocess.CompletedProcess(
                    args=args,
                    returncode=1,
                    stdout="",
                    stderr="ERROR: Quota 'N2_CPUS' exceeded. Limit: 8.0 in region europe-west3.",
                )
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="CREATED", stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with mock.patch.object(mig, "run_cli", side_effect=fake_run_cli):
        res = mig.execute_spot_vm(cfg, {"vm_already_exists": False, "quotas": {}})

    assert res["firewall"] == "already_exists"
    assert res["data_disk"] == "already_exists"
    assert res["spot_vm"] == "created"
    assert res["selected_machine_type"] == "e2-highmem-16"
    assert res["fallback_applied"] is True
    assert len(observed_startup_contents) == 2
    assert "\r\n" not in observed_startup_contents[0]
    assert "size=32G /dev/shm" in observed_startup_contents[0]


def test_cli_accepts_project_account_and_fallback_flags() -> None:
    args = mig.parse_args(
        [
            "--project",
            "project-6edb9a2f-24f9-4dec-a8c",
            "--account",
            "Ersin.basar@web.de",
            "--fallback-machine-type",
            "e2-highmem-16",
            "--shm-size-gb",
            "32",
            "--phase",
            "spot-vm",
            "--dry-run",
        ]
    )
    assert args.dest_project == "project-6edb9a2f-24f9-4dec-a8c"
    assert args.dest_account == "Ersin.basar@web.de"
    assert args.fallback_machine_type == "e2-highmem-16"
    assert args.shm_size_gb == 32
    assert args.phase == ["spot-vm"]


def test_check_auth_reports_console_billing_url_when_disabled() -> None:
    cfg = mig.MigrationConfig(
        dest_account="Ersin.basar@web.de",
        dest_project="project-6edb9a2f-24f9-4dec-a8c",
    )
    auth_ok = subprocess.CompletedProcess(
        args=["gcloud", "auth", "list"],
        returncode=0,
        stdout=json.dumps([{"account": "Ersin.basar@web.de", "status": "ACTIVE"}]),
        stderr="",
    )
    projs_ok = subprocess.CompletedProcess(
        args=["gcloud", "projects", "list"],
        returncode=0,
        stdout=json.dumps([{"projectId": "project-6edb9a2f-24f9-4dec-a8c", "lifecycleState": "ACTIVE"}]),
        stderr="",
    )
    bill_empty = subprocess.CompletedProcess(args=["gcloud"], returncode=0, stdout="[]", stderr="")
    bill_disabled = subprocess.CompletedProcess(
        args=["gcloud"],
        returncode=0,
        stdout=json.dumps({"billingEnabled": False, "billingAccountName": ""}),
        stderr="",
    )

    with mock.patch.object(mig, "run_cli", side_effect=[auth_ok, projs_ok, bill_empty, bill_disabled]):
        res = mig.check_auth_and_project(cfg)

    assert res["authenticated"] is True
    assert res["dest_project_billing_enabled"] is False
    assert (
        res["billing_activation_url"]
        == "https://console.cloud.google.com/billing/linkedaccount?project=project-6edb9a2f-24f9-4dec-a8c"
    )


def test_main_spot_vm_phase_dry_run_skips_bq_probe(capsys: pytest.CaptureFixture[str]) -> None:
    auth_ok = subprocess.CompletedProcess(
        args=["gcloud"],
        returncode=0,
        stdout=json.dumps([{"account": "Ersin.basar@web.de", "status": "ACTIVE"}]),
        stderr="",
    )
    projs_ok = subprocess.CompletedProcess(
        args=["gcloud"],
        returncode=0,
        stdout=json.dumps([{"projectId": "project-6edb9a2f-24f9-4dec-a8c", "lifecycleState": "ACTIVE"}]),
        stderr="",
    )
    bill_accts = subprocess.CompletedProcess(
        args=["gcloud"],
        returncode=0,
        stdout=json.dumps([{"name": "billingAccounts/01CC6C-ADC4A8-15BAA5", "displayName": "Mein Rechnungskonto", "open": True}]),
        stderr="",
    )
    bill_desc = subprocess.CompletedProcess(
        args=["gcloud"],
        returncode=0,
        stdout=json.dumps({"billingEnabled": True, "billingAccountName": "billingAccounts/01CC6C-ADC4A8-15BAA5"}),
        stderr="",
    )
    inst_list = subprocess.CompletedProcess(args=["gcloud"], returncode=0, stdout="[]", stderr="")
    region_desc = subprocess.CompletedProcess(
        args=["gcloud"],
        returncode=0,
        stdout=json.dumps({"quotas": [{"metric": "N2_CPUS", "usage": 0.0, "limit": 32.0}]}),
        stderr="",
    )

    with mock.patch.object(
        mig,
        "run_cli",
        side_effect=[auth_ok, projs_ok, bill_accts, bill_desc, inst_list, region_desc],
    ):
        rc = mig.main(
            [
                "--project",
                "project-6edb9a2f-24f9-4dec-a8c",
                "--account",
                "Ersin.basar@web.de",
                "--phase",
                "spot-vm",
                "--dry-run",
            ]
        )

    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "READY_FOR_APPLY"
    assert payload["source_bq_probe"]["skipped"] is True
    assert payload["spot_vm"]["selected_machine_type"] == "n2-custom-12-114688-ext"
    assert payload["spot_vm"]["fallback_applied"] is False


def test_security_validators_reject_invalid_identifiers_and_path_traversal() -> None:
    with pytest.raises(ValueError):
        mig._validate_gcp_identifier("machine_type", "n2-custom-12-114688;rm -rf /")
    with pytest.raises(ValueError):
        mig._write_report("../../outside-workspace-report.json", "{}")

