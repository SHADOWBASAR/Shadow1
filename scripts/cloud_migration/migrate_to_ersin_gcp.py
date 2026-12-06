#!/usr/bin/env python3
"""
scripts/cloud_migration/migrate_to_ersin_gcp.py

Idempotent, strictly additive Google Cloud migration (BigQuery + GCS) and
cost-efficient Spot VM provisioning tool for Project SHADOW on account
`ersin.basar@web.de`.

Safety guarantees (AGENTS.md F-27 / F-28):
- Zero mutations to global `gcloud` active configuration/defaults (all CLI
  invocations use explicit `--account`, `--project`, and isolated env vars).
- Zero deletions of source datasets, source buckets, local backups, or
  destination data (strictly additive `cp`/`rsync` without `--delete`).
- Zero duplicate VMs (checks existing compute instances before creation).
- Zero hardcoded credentials or tokens; never logs sensitive auth material.
- Supports `--dry-run` (default) and `--apply` with phased execution:
  `preflight`, `apis`, `bq`, `gcs`, `spot-vm`, or `all`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WORKSPACE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = WORKSPACE_DIR / "data"
ARTIFACTS_DIR = WORKSPACE_DIR / "artifacts"
ALIGN_SCRIPT = Path(__file__).resolve().parent / "align_canonical_bq_views_and_tvfs.py"

DEFAULT_DEST_ACCOUNT = "ersin.basar@web.de"
DEFAULT_SOURCE_BQ_PROJECT = "shadow-9cd16-513712"
DEFAULT_SOURCE_BQ_ACCOUNT = "Ersin-basar@gmx.de"
DEFAULT_SOURCE_IAM_ACCOUNT = "fatmabasar001@gmail.com"
DEFAULT_SUSPENDED_PROJECT = "shadow-511912"
DEFAULT_SUSPENDED_ACCOUNT = "silaeren2018@protonmail.com"

DEFAULT_REGION = "europe-west3"
DEFAULT_ZONE = "europe-west3-a"
DEFAULT_VM_NAME = "shadow-spot-control"
DEFAULT_DATA_DISK_NAME = "shadow-spot-data"
DEFAULT_MACHINE_TYPE = "e2-highmem-8"
DEFAULT_BOOT_DISK_GB = 50
DEFAULT_DATA_DISK_GB = 200
IAP_SSH_RANGE = "35.235.240.0/20"
IAP_SSH_TAG = "shadow-iap-ssh"
IAP_FIREWALL_RULE = "shadow-allow-iap-ssh"

FLAG_QUIET = "--quiet"
FLAG_JSON = "--format=json"
FLAG_EMPTY_BILLING_PROJECT = "--billing-project="
STATUS_DRY_RUN = "dry_run"

REQUIRED_APIS = (
    "compute.googleapis.com",
    "bigquery.googleapis.com",
    "storage.googleapis.com",
    "iap.googleapis.com",
)

SOURCE_BQ_DATASETS = (
    "shadow_asi_arch",
    "sui_security_graph",
)

BUCKET_SUFFIXES = {
    "artifacts": "asi-arch-artifacts",
    "knowledge": "asi-knowledge",
    "backups": "disk-and-vm-backups",
    "knowledge_base": "knowledge-base",
}

SUSPENDED_SOURCE_BUCKETS = {
    "artifacts": "gs://shadow-511912-import-513712-asi-arch-artifacts",
    "knowledge": "gs://shadow-511912-import-513712-asi-knowledge",
    "backups": "gs://shadow-511912-import-513712-disk-and-vm-backups",
    "knowledge_base": "gs://shadow-511912-import-513712-knowledge-base",
}

LEGACY_SOURCE_BUCKETS = {
    "artifacts": "gs://shadow-513712-asi-arch-artifacts",
    "knowledge": "gs://shadow-513712-asi-knowledge",
    "backups": "gs://shadow-513712-disk-and-vm-backups",
    "knowledge_base": "gs://shadow-knowledge-base-513712",
}

LOCAL_MIRROR_SOURCES = (
    ("knowledge", "local-mirror/knowledge", DATA_DIR / "knowledge"),
    ("knowledge_base", "local-mirror/knowledge_stores", DATA_DIR / "knowledge_stores"),
    ("backups", "local-mirror/cloud_results_backup", DATA_DIR / "cloud_results_backup"),
    ("artifacts", "local-mirror/cutover-2026-11-14/spanner", ARTIFACTS_DIR / "cutover-2026-11-14" / "spanner"),
    ("artifacts", "local-mirror/cutover-2026-11-14/vm_readback", ARTIFACTS_DIR / "cutover-2026-11-14" / "vm" / "cloud-readback"),
)


@dataclass
class MigrationConfig:
    dest_account: str = DEFAULT_DEST_ACCOUNT
    dest_project: str = ""
    region: str = DEFAULT_REGION
    zone: str = DEFAULT_ZONE
    source_bq_project: str = DEFAULT_SOURCE_BQ_PROJECT
    source_bq_account: str = DEFAULT_SOURCE_BQ_ACCOUNT
    source_iam_account: str = DEFAULT_SOURCE_IAM_ACCOUNT
    bq_mode: str = "auto"  # auto | server-side | local-mirror
    vm_name: str = DEFAULT_VM_NAME
    data_disk_name: str = DEFAULT_DATA_DISK_NAME
    machine_type: str = DEFAULT_MACHINE_TYPE
    boot_disk_gb: int = DEFAULT_BOOT_DISK_GB
    data_disk_gb: int = DEFAULT_DATA_DISK_GB
    no_external_ip: bool = False
    apply: bool = False
    phases: list[str] = field(default_factory=lambda: ["preflight", "apis", "bq", "gcs", "spot-vm"])


def find_cli(name: str) -> str:
    """Resolve a CLI executable cleanly on Windows or POSIX."""
    if os.name == "nt":
        for candidate in (f"{name}.cmd", f"{name}.exe", name):
            resolved = shutil.which(candidate)
            if resolved:
                return resolved
    return shutil.which(name) or name


def build_isolated_env(account: str | None = None, project: str | None = None) -> dict[str, str]:
    """Build a subprocess env that never mutates or leaks global gcloud defaults."""
    env = os.environ.copy()
    env["CLOUDSDK_CORE_DISABLE_PROMPTS"] = "1"
    env["CLOUDSDK_BILLING_QUOTA_PROJECT"] = ""
    env["CLOUDSDK_CORE_PROJECT"] = project or ""
    if account:
        env["CLOUDSDK_CORE_ACCOUNT"] = account
    return env


def run_cli(
    args: list[str],
    *,
    account: str | None = None,
    project: str | None = None,
    timeout: int = 120,
) -> subprocess.CompletedProcess[str]:
    """Execute a CLI command with explicit account/project isolation."""
    env = build_isolated_env(account=account, project=project)
    return subprocess.run(
        args,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def destination_buckets(dest_project: str) -> dict[str, str]:
    """Return canonical destination bucket URIs for a project."""
    return {
        key: f"gs://{dest_project}-{suffix}"
        for key, suffix in BUCKET_SUFFIXES.items()
    }


def inventory_local_mirrors() -> dict[str, dict[str, Any]]:
    """Measure local lossless mirror directories without modifying them."""
    summary: dict[str, dict[str, Any]] = {}
    for bucket_key, prefix, local_path in LOCAL_MIRROR_SOURCES:
        if not local_path.exists():
            summary[prefix] = {
                "bucket_key": bucket_key,
                "path": str(local_path),
                "exists": False,
                "files": 0,
                "bytes": 0,
            }
            continue
        files = [p for p in local_path.rglob("*") if p.is_file()]
        total_bytes = sum(p.stat().st_size for p in files)
        summary[prefix] = {
            "bucket_key": bucket_key,
            "path": str(local_path),
            "exists": True,
            "files": len(files),
            "bytes": total_bytes,
        }
    return summary


def build_spot_vm_commands(cfg: MigrationConfig) -> dict[str, list[str]]:
    """Build idempotent gcloud commands for the persistent Spot VM + IAP firewall."""
    gcloud = find_cli("gcloud")
    base_flags = [FLAG_QUIET, f"--account={cfg.dest_account}", f"--project={cfg.dest_project}"]

    firewall_cmd = [
        gcloud,
        "compute",
        "firewall-rules",
        "create",
        IAP_FIREWALL_RULE,
        *base_flags,
        "--direction=INGRESS",
        "--priority=1000",
        "--network=default",
        "--action=ALLOW",
        "--rules=tcp:22",
        f"--source-ranges={IAP_SSH_RANGE}",
        f"--target-tags={IAP_SSH_TAG}",
        "--description=Allow SSH strictly via Google IAP for SHADOW Spot VM",
    ]

    disk_cmd = [
        gcloud,
        "compute",
        "disks",
        "create",
        cfg.data_disk_name,
        *base_flags,
        f"--zone={cfg.zone}",
        "--type=pd-ssd",
        f"--size={cfg.data_disk_gb}GB",
        "--description=Persistent SHADOW data disk (survives Spot preemption)",
    ]

    vm_cmd = [
        gcloud,
        "compute",
        "instances",
        "create",
        cfg.vm_name,
        *base_flags,
        f"--zone={cfg.zone}",
        f"--machine-type={cfg.machine_type}",
        "--provisioning-model=SPOT",
        "--instance-termination-action=STOP",
        "--maintenance-policy=TERMINATE",
        "--image-family=ubuntu-2404-lts-amd64",
        "--image-project=ubuntu-os-cloud",
        "--boot-disk-type=pd-ssd",
        f"--boot-disk-size={cfg.boot_disk_gb}GB",
        "--no-boot-disk-auto-delete",
        f"--disk=name={cfg.data_disk_name},device-name={cfg.data_disk_name},mode=rw,boot=no,auto-delete=no",
        f"--tags={IAP_SSH_TAG}",
        "--shielded-secure-boot",
        "--shielded-vtpm",
        "--shielded-integrity-monitoring",
        "--metadata=enable-oslogin=TRUE",
        "--scopes=cloud-platform",
    ]
    if cfg.no_external_ip:
        vm_cmd.append("--no-address")

    return {
        "firewall_create": firewall_cmd,
        "data_disk_create": disk_cmd,
        "spot_vm_create": vm_cmd,
    }


def check_auth_and_project(cfg: MigrationConfig) -> dict[str, Any]:
    """Verify whether dest_account is authenticated and dest_project has open billing."""
    gcloud = find_cli("gcloud")
    result: dict[str, Any] = {
        "dest_account": cfg.dest_account,
        "dest_project": cfg.dest_project,
        "authenticated": False,
        "projects": [],
        "open_billing_accounts": [],
        "dest_project_billing_enabled": False,
        "remediation": [],
    }

    auth_proc = run_cli([gcloud, "auth", "list", FLAG_JSON])
    if auth_proc.returncode == 0:
        try:
            accts = json.loads(auth_proc.stdout)
            names = [a.get("account", "") for a in accts]
            result["credentialed_accounts"] = names
            match = next((a for a in names if a.lower() == cfg.dest_account.lower()), None)
            result["authenticated"] = match is not None
            if match is not None and match != cfg.dest_account:
                # gcloud keys credentials by the exact stored spelling (e.g. "Ersin.basar@web.de");
                # passing a differently-cased --account yields "does not have any valid credentials".
                result["account_case_normalized_from"] = cfg.dest_account
                cfg.dest_account = match
                result["dest_account"] = match
        except json.JSONDecodeError:
            result["auth_parse_error"] = auth_proc.stdout[:200]

    if not result["authenticated"]:
        result["remediation"].append(f"gcloud auth login {cfg.dest_account}")
        return result

    proj_proc = run_cli(
        [gcloud, "projects", "list", FLAG_QUIET, f"--account={cfg.dest_account}", FLAG_EMPTY_BILLING_PROJECT, FLAG_JSON],
        account=cfg.dest_account,
    )
    if proj_proc.returncode == 0:
        try:
            projs = json.loads(proj_proc.stdout)
            result["projects"] = [p.get("projectId") for p in projs if p.get("lifecycleState") == "ACTIVE"]
        except json.JSONDecodeError:
            result["projects_error"] = proj_proc.stdout[:200]
    else:
        result["projects_error"] = (proj_proc.stderr or proj_proc.stdout).strip()[:300]

    bill_proc = run_cli(
        [gcloud, "billing", "accounts", "list", FLAG_QUIET, f"--account={cfg.dest_account}", FLAG_EMPTY_BILLING_PROJECT, FLAG_JSON],
        account=cfg.dest_account,
    )
    if bill_proc.returncode == 0:
        try:
            accts = json.loads(bill_proc.stdout)
            result["open_billing_accounts"] = [
                {"id": b.get("name"), "displayName": b.get("displayName")}
                for b in accts
                if b.get("open") is True
            ]
        except json.JSONDecodeError:
            result["billing_error"] = bill_proc.stdout[:200]

    if cfg.dest_project:
        bdesc = run_cli(
            [
                gcloud,
                "billing",
                "projects",
                "describe",
                cfg.dest_project,
                FLAG_QUIET,
                f"--account={cfg.dest_account}",
                FLAG_EMPTY_BILLING_PROJECT,
                FLAG_JSON,
            ],
            account=cfg.dest_account,
        )
        if bdesc.returncode == 0:
            try:
                info = json.loads(bdesc.stdout)
                result["dest_project_billing_enabled"] = bool(info.get("billingEnabled"))
                result["dest_project_billing_account"] = info.get("billingAccountName")
            except json.JSONDecodeError:
                pass
        if not result["dest_project_billing_enabled"]:
            result["remediation"].append(
                f"gcloud billing projects link {cfg.dest_project} --billing-account=<OPEN_BILLING_ACCOUNT_ID> --account={cfg.dest_account}"
            )
    else:
        result["remediation"].append(
            f"Pass --dest-project <PROJECT_ID> (or create one: gcloud projects create shadow-ersin-prod --account={cfg.dest_account})"
        )

    return result


def probe_source_bq(cfg: MigrationConfig) -> dict[str, Any]:
    """Read-only probe of live BigQuery tables in source_bq_project."""
    bq = find_cli("bq")
    probe: dict[str, Any] = {
        "source_project": cfg.source_bq_project,
        "source_account": cfg.source_bq_account,
        "readable": False,
        "datasets": {},
    }
    total_tables = 0
    for ds in SOURCE_BQ_DATASETS:
        proc = run_cli(
            [bq, f"--project_id={cfg.source_bq_project}", "ls", "--max_results=200", FLAG_JSON, ds],
            account=cfg.source_bq_account,
            project=cfg.source_bq_project,
        )
        if proc.returncode != 0:
            probe["datasets"][ds] = {"error": (proc.stderr or proc.stdout).strip()[:240]}
            continue
        try:
            items = json.loads(proc.stdout or "[]")
            tables = [x["tableReference"]["tableId"] for x in items if x.get("type") == "TABLE"]
            views = [x["tableReference"]["tableId"] for x in items if x.get("type") == "VIEW"]
            probe["datasets"][ds] = {"tables": len(tables), "views": len(views), "table_names": tables}
            total_tables += len(tables)
        except (json.JSONDecodeError, KeyError) as exc:
            probe["datasets"][ds] = {"error": str(exc)}

    probe["total_tables"] = total_tables
    probe["readable"] = total_tables > 0
    return probe


def execute_enable_apis(cfg: MigrationConfig) -> dict[str, Any]:
    """Enable required GCP APIs on dest_project."""
    gcloud = find_cli("gcloud")
    cmd = [
        gcloud,
        "services",
        "enable",
        *REQUIRED_APIS,
        FLAG_QUIET,
        f"--account={cfg.dest_account}",
        f"--project={cfg.dest_project}",
    ]
    if not cfg.apply:
        return {"status": STATUS_DRY_RUN, "command": cmd}
    proc = run_cli(cmd, account=cfg.dest_account, project=cfg.dest_project, timeout=240)
    return {
        "status": "ok" if proc.returncode == 0 else "error",
        "returncode": proc.returncode,
        "stderr": proc.stderr.strip()[:400],
    }


def _ensure_bq_dataset(bq: str, cfg: MigrationConfig, dataset: str) -> dict[str, Any]:
    cmd = [
        bq,
        f"--project_id={cfg.dest_project}",
        f"--location={cfg.region}",
        "mk",
        "--dataset",
        "--exists_ok",
        f"{cfg.dest_project}:{dataset}",
    ]
    if not cfg.apply:
        return {"dataset": dataset, "status": STATUS_DRY_RUN, "command": cmd}
    proc = run_cli(cmd, account=cfg.dest_account, project=cfg.dest_project)
    return {
        "dataset": dataset,
        "status": "ok" if proc.returncode == 0 else "error",
        "stderr": (proc.stderr or proc.stdout).strip()[:300],
    }


def _list_existing_bq_tables(bq: str, account: str, project: str, dataset: str) -> set[str]:
    proc = run_cli(
        [bq, f"--project_id={project}", "ls", "--max_results=200", FLAG_JSON, dataset],
        account=account,
        project=project,
    )
    if proc.returncode != 0:
        return set()
    try:
        items = json.loads(proc.stdout or "[]")
        return {x["tableReference"]["tableId"] for x in items if x.get("type") == "TABLE"}
    except (json.JSONDecodeError, KeyError):
        return set()


def _grant_source_bq_viewer(cfg: MigrationConfig) -> dict[str, Any]:
    """Additively grant roles/bigquery.dataViewer on source_bq_project to dest_account."""
    gcloud = find_cli("gcloud")
    cmd = [
        gcloud,
        "projects",
        "add-iam-policy-binding",
        cfg.source_bq_project,
        FLAG_QUIET,
        f"--account={cfg.source_iam_account}",
        FLAG_EMPTY_BILLING_PROJECT,
        f"--member=user:{cfg.dest_account}",
        "--role=roles/bigquery.dataViewer",
    ]
    if not cfg.apply:
        return {"status": STATUS_DRY_RUN, "command": cmd}
    proc = run_cli(cmd, account=cfg.source_iam_account)
    return {
        "status": "ok" if proc.returncode == 0 else "error",
        "stderr": (proc.stderr or proc.stdout).strip()[:300],
    }


def _copy_bq_server_side(bq: str, cfg: MigrationConfig, source_probe: dict[str, Any]) -> dict[str, Any]:
    """Copy all source tables server-side in europe-west3 without overwriting existing tables."""
    copied: list[str] = []
    skipped_existing: list[str] = []
    failed: list[dict[str, str]] = []

    for ds in SOURCE_BQ_DATASETS:
        ds_info = source_probe.get("datasets", {}).get(ds, {})
        table_names = ds_info.get("table_names", [])
        existing = _list_existing_bq_tables(bq, cfg.dest_account, cfg.dest_project, ds) if cfg.apply else set()
        for tbl in table_names:
            fq_dest = f"{cfg.dest_project}:{ds}.{tbl}"
            fq_src = f"{cfg.source_bq_project}:{ds}.{tbl}"
            if tbl in existing:
                skipped_existing.append(fq_dest)
                continue
            if not cfg.apply:
                copied.append(fq_dest)
                continue
            proc = run_cli(
                [bq, f"--project_id={cfg.dest_project}", f"--location={cfg.region}", "cp", "-n", fq_src, fq_dest],
                account=cfg.dest_account,
                project=cfg.dest_project,
                timeout=180,
            )
            if proc.returncode == 0:
                copied.append(fq_dest)
            else:
                failed.append({"table": fq_dest, "error": (proc.stderr or proc.stdout).strip()[:240]})

    return {
        "mode": "server-side",
        "planned_or_copied": len(copied),
        "skipped_existing": len(skipped_existing),
        "failed": failed,
    }


def _load_bq_from_local_backup(bq: str, cfg: MigrationConfig) -> dict[str, Any]:
    """Fallback loader from data/cloud_results_backup/bigquery/ NDJSON/JSON exports."""
    backup_dir = DATA_DIR / "cloud_results_backup" / "bigquery"
    cutover_path = ARTIFACTS_DIR / "cutover-2026-11-14" / "bq-cutover.json"
    schema_map: dict[str, list[dict[str, Any]]] = {}
    if cutover_path.exists():
        cutover = json.loads(cutover_path.read_text(encoding="utf-8"))
        for entry in cutover.get("tables", []):
            key = f"{entry.get('dataset')}__{entry.get('table')}"
            fields = entry.get("result", {}).get("schema", {}).get("fields")
            if fields:
                schema_map[key] = fields

    files = sorted(backup_dir.glob("*__*.json")) if backup_dir.exists() else []
    table_files = [f for f in files if "__view_" not in f.name]
    if not cfg.apply:
        return {
            "mode": "local-mirror",
            "status": STATUS_DRY_RUN,
            "candidate_files": len(table_files),
            "schemas_indexed": len(schema_map),
        }

    loaded = 0
    skipped = 0
    failed: list[dict[str, str]] = []
    existing_by_ds = {
        ds: _list_existing_bq_tables(bq, cfg.dest_account, cfg.dest_project, ds)
        for ds in SOURCE_BQ_DATASETS
    }
    for json_file in table_files:
        ds, tbl = json_file.stem.split("__", 1)
        if ds not in SOURCE_BQ_DATASETS:
            continue
        if tbl in existing_by_ds.get(ds, set()):
            skipped += 1
            continue
        load_cmd = [
            bq,
            f"--project_id={cfg.dest_project}",
            f"--location={cfg.region}",
            "load",
            "--source_format=NEWLINE_DELIMITED_JSON",
            "--autodetect",
            f"{cfg.dest_project}:{ds}.{tbl}",
            str(json_file),
        ]
        proc = run_cli(load_cmd, account=cfg.dest_account, project=cfg.dest_project, timeout=180)
        if proc.returncode == 0:
            loaded += 1
        else:
            failed.append({"table": f"{ds}.{tbl}", "error": (proc.stderr or proc.stdout).strip()[:240]})

    return {"mode": "local-mirror", "loaded": loaded, "skipped_existing": skipped, "failed": failed}


def execute_bq_migration(cfg: MigrationConfig, source_probe: dict[str, Any]) -> dict[str, Any]:
    """Create datasets, copy/load tables, and align canonical views & 6 TVFs."""
    bq = find_cli("bq")
    datasets_res = [_ensure_bq_dataset(bq, cfg, ds) for ds in SOURCE_BQ_DATASETS]

    use_server_side = (cfg.bq_mode == "server-side") or (cfg.bq_mode == "auto" and source_probe.get("readable"))
    iam_res = _grant_source_bq_viewer(cfg) if use_server_side else {"status": "skipped"}
    copy_res = (
        _copy_bq_server_side(bq, cfg, source_probe)
        if use_server_side
        else _load_bq_from_local_backup(bq, cfg)
    )

    align_cmd = [
        sys.executable,
        str(ALIGN_SCRIPT),
        f"--project-id={cfg.dest_project}",
        "--dataset-id=shadow_asi_arch",
        "--source-dataset=shadow_asi_arch",
        f"--location={cfg.region}",
        f"--account={cfg.dest_account}",
        "--apply" if cfg.apply else "--dry-run",
    ]
    align_res: dict[str, Any]
    if not cfg.apply:
        align_res = {"status": STATUS_DRY_RUN, "command": align_cmd}
    else:
        proc = run_cli(align_cmd, account=cfg.dest_account, project=cfg.dest_project, timeout=240)
        align_res = {
            "status": "ok" if proc.returncode == 0 else "error",
            "returncode": proc.returncode,
            "tail": (proc.stdout or proc.stderr).strip()[-400:],
        }

    return {
        "datasets": datasets_res,
        "source_iam_viewer_grant": iam_res,
        "table_transfer": copy_res,
        "views_and_tvfs_alignment": align_res,
    }


def execute_gcs_migration(cfg: MigrationConfig) -> dict[str, Any]:
    """Create 4 uniform-access europe-west3 buckets and upload lossless local mirrors."""
    gcloud = find_cli("gcloud")
    buckets = destination_buckets(cfg.dest_project)
    created_or_checked: dict[str, Any] = {}

    for key, uri in buckets.items():
        create_cmd = [
            gcloud,
            "storage",
            "buckets",
            "create",
            uri,
            FLAG_QUIET,
            f"--account={cfg.dest_account}",
            f"--project={cfg.dest_project}",
            f"--location={cfg.region}",
            "--uniform-bucket-level-access",
            "--public-access-prevention",
        ]
        if not cfg.apply:
            created_or_checked[key] = {"uri": uri, "status": STATUS_DRY_RUN, "command": create_cmd}
            continue
        exists_proc = run_cli(
            [gcloud, "storage", "buckets", "describe", uri, FLAG_QUIET, f"--account={cfg.dest_account}", f"--project={cfg.dest_project}"],
            account=cfg.dest_account,
            project=cfg.dest_project,
        )
        if exists_proc.returncode == 0:
            created_or_checked[key] = {"uri": uri, "status": "already_exists"}
        else:
            cproc = run_cli(create_cmd, account=cfg.dest_account, project=cfg.dest_project)
            created_or_checked[key] = {
                "uri": uri,
                "status": "created" if cproc.returncode == 0 else "error",
                "stderr": (cproc.stderr or cproc.stdout).strip()[:240],
            }

    mirror_uploads: list[dict[str, Any]] = []
    for bucket_key, prefix, local_path in LOCAL_MIRROR_SOURCES:
        if not local_path.exists():
            continue
        dest_uri = f"{buckets[bucket_key]}/{prefix}"
        rsync_cmd = [
            gcloud,
            "storage",
            "rsync",
            "--recursive",
            str(local_path),
            dest_uri,
            FLAG_QUIET,
            f"--account={cfg.dest_account}",
            f"--project={cfg.dest_project}",
        ]
        if not cfg.apply:
            mirror_uploads.append({"source": str(local_path), "dest": dest_uri, "status": STATUS_DRY_RUN, "command": rsync_cmd})
            continue
        rproc = run_cli(rsync_cmd, account=cfg.dest_account, project=cfg.dest_project, timeout=600)
        mirror_uploads.append(
            {
                "source": str(local_path),
                "dest": dest_uri,
                "status": "ok" if rproc.returncode == 0 else "error",
                "stderr": (rproc.stderr or rproc.stdout).strip()[:240],
            }
        )

    return {"buckets": created_or_checked, "local_mirror_sync": mirror_uploads}


def check_compute_quotas_and_instances(cfg: MigrationConfig) -> dict[str, Any]:
    """Check existing VMs (0 duplicates) and europe-west3 CPU/SSD quotas."""
    gcloud = find_cli("gcloud")
    info: dict[str, Any] = {"existing_instances": [], "vm_already_exists": False, "quotas": {}}
    if not cfg.dest_project:
        return info

    inst_proc = run_cli(
        [gcloud, "compute", "instances", "list", FLAG_QUIET, f"--account={cfg.dest_account}", f"--project={cfg.dest_project}", FLAG_JSON],
        account=cfg.dest_account,
        project=cfg.dest_project,
    )
    if inst_proc.returncode == 0:
        try:
            insts = json.loads(inst_proc.stdout or "[]")
            info["existing_instances"] = [
                {"name": i.get("name"), "zone": i.get("zone", "").rsplit("/", 1)[-1], "status": i.get("status")}
                for i in insts
            ]
            info["vm_already_exists"] = any(i.get("name") == cfg.vm_name for i in insts)
        except json.JSONDecodeError:
            pass

    q_proc = run_cli(
        [
            gcloud,
            "compute",
            "regions",
            "describe",
            cfg.region,
            FLAG_QUIET,
            f"--account={cfg.dest_account}",
            f"--project={cfg.dest_project}",
            FLAG_JSON,
        ],
        account=cfg.dest_account,
        project=cfg.dest_project,
    )
    if q_proc.returncode == 0:
        try:
            reg = json.loads(q_proc.stdout)
            wanted = {"CPUS", "PREEMPTIBLE_CPUS", "SSD_TOTAL_GB", "DISKS_TOTAL_GB"}
            for q in reg.get("quotas", []):
                if q.get("metric") in wanted:
                    info["quotas"][q["metric"]] = {"usage": q.get("usage"), "limit": q.get("limit")}
        except json.JSONDecodeError:
            pass
    return info


def execute_spot_vm(cfg: MigrationConfig, compute_check: dict[str, Any]) -> dict[str, Any]:
    """Provision IAP-only firewall, persistent SSD data disk, and Spot VM (STOP on preemption)."""
    cmds = build_spot_vm_commands(cfg)
    if not cfg.apply:
        return {"status": STATUS_DRY_RUN, "commands": cmds}

    if compute_check.get("vm_already_exists"):
        return {"status": "skipped_already_exists", "vm_name": cfg.vm_name}

    gcloud = find_cli("gcloud")
    results: dict[str, Any] = {}

    fw_check = run_cli(
        [gcloud, "compute", "firewall-rules", "describe", IAP_FIREWALL_RULE, FLAG_QUIET, f"--account={cfg.dest_account}", f"--project={cfg.dest_project}"],
        account=cfg.dest_account,
        project=cfg.dest_project,
    )
    if fw_check.returncode == 0:
        results["firewall"] = "already_exists"
    else:
        p = run_cli(cmds["firewall_create"], account=cfg.dest_account, project=cfg.dest_project)
        results["firewall"] = "created" if p.returncode == 0 else f"error: {p.stderr.strip()[:200]}"

    disk_check = run_cli(
        [
            gcloud,
            "compute",
            "disks",
            "describe",
            cfg.data_disk_name,
            FLAG_QUIET,
            f"--account={cfg.dest_account}",
            f"--project={cfg.dest_project}",
            f"--zone={cfg.zone}",
        ],
        account=cfg.dest_account,
        project=cfg.dest_project,
    )
    if disk_check.returncode == 0:
        results["data_disk"] = "already_exists"
    else:
        p = run_cli(cmds["data_disk_create"], account=cfg.dest_account, project=cfg.dest_project)
        results["data_disk"] = "created" if p.returncode == 0 else f"error: {p.stderr.strip()[:200]}"

    vm_proc = run_cli(cmds["spot_vm_create"], account=cfg.dest_account, project=cfg.dest_project, timeout=240)
    results["spot_vm"] = "created" if vm_proc.returncode == 0 else f"error: {(vm_proc.stderr or vm_proc.stdout).strip()[:300]}"
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Idempotent SHADOW GCP BigQuery/GCS migration & Spot VM provisioner for ersin.basar@web.de."
    )
    parser.add_argument("--dest-account", default=DEFAULT_DEST_ACCOUNT, help="Authorized destination GCP account.")
    parser.add_argument("--dest-project", default="", help="Billing-enabled destination GCP project ID.")
    parser.add_argument("--region", default=DEFAULT_REGION, help="GCP region (default: europe-west3).")
    parser.add_argument("--zone", default=DEFAULT_ZONE, help="GCP zone (default: europe-west3-a).")
    parser.add_argument("--source-bq-project", default=DEFAULT_SOURCE_BQ_PROJECT, help="Readable source BigQuery project.")
    parser.add_argument("--source-bq-account", default=DEFAULT_SOURCE_BQ_ACCOUNT, help="Account with BQ read access on source.")
    parser.add_argument("--source-iam-account", default=DEFAULT_SOURCE_IAM_ACCOUNT, help="Owner account to grant BQ dataViewer.")
    parser.add_argument("--bq-mode", choices=("auto", "server-side", "local-mirror"), default="auto")
    parser.add_argument("--vm-name", default=DEFAULT_VM_NAME)
    parser.add_argument("--data-disk-name", default=DEFAULT_DATA_DISK_NAME)
    parser.add_argument("--machine-type", default=DEFAULT_MACHINE_TYPE)
    parser.add_argument("--boot-disk-gb", type=int, default=DEFAULT_BOOT_DISK_GB)
    parser.add_argument("--data-disk-gb", type=int, default=DEFAULT_DATA_DISK_GB)
    parser.add_argument("--no-external-ip", action="store_true", help="Omit external IP (requires Cloud NAT for egress).")
    parser.add_argument(
        "--phase",
        action="append",
        choices=("preflight", "apis", "bq", "gcs", "spot-vm", "all"),
        help="Phase(s) to run (default: all).",
    )
    parser.add_argument("--apply", action="store_true", help="Execute live GCP operations (default is dry-run).")
    parser.add_argument("--dry-run", action="store_true", help="Plan only without mutations.")
    parser.add_argument("--report-path", default="", help="Optional path to write JSON execution report.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    phases = args.phase or ["all"]
    if "all" in phases:
        phases = ["preflight", "apis", "bq", "gcs", "spot-vm"]

    cfg = MigrationConfig(
        dest_account=args.dest_account,
        dest_project=args.dest_project.strip(),
        region=args.region,
        zone=args.zone,
        source_bq_project=args.source_bq_project,
        source_bq_account=args.source_bq_account,
        source_iam_account=args.source_iam_account,
        bq_mode=args.bq_mode,
        vm_name=args.vm_name,
        data_disk_name=args.data_disk_name,
        machine_type=args.machine_type,
        boot_disk_gb=args.boot_disk_gb,
        data_disk_gb=args.data_disk_gb,
        no_external_ip=args.no_external_ip,
        apply=bool(args.apply and not args.dry_run),
        phases=phases,
    )

    report: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "APPLY" if cfg.apply else "DRY_RUN",
        "dest_account": cfg.dest_account,
        "dest_project": cfg.dest_project,
        "region": cfg.region,
        "zone": cfg.zone,
        "local_mirrors": inventory_local_mirrors(),
    }

    auth_info = check_auth_and_project(cfg)
    report["auth_and_billing"] = auth_info
    source_probe = probe_source_bq(cfg)
    report["source_bq_probe"] = source_probe

    if cfg.apply and (not auth_info.get("authenticated") or not auth_info.get("dest_project_billing_enabled")):
        report["status"] = "BLOCKED_AUTH_OR_BILLING"
        print(json.dumps(report, indent=2))
        if args.report_path:
            Path(args.report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
        return 2

    if not cfg.dest_project:
        cfg.dest_project = "<YOUR_ERSIN_PROJECT_ID>"

    if "apis" in cfg.phases:
        report["apis"] = execute_enable_apis(cfg)
    if "bq" in cfg.phases:
        report["bigquery"] = execute_bq_migration(cfg, source_probe)
    if "gcs" in cfg.phases:
        report["gcs"] = execute_gcs_migration(cfg)
    if "spot-vm" in cfg.phases:
        compute_check = (
            check_compute_quotas_and_instances(cfg)
            if auth_info.get("authenticated") and not cfg.dest_project.startswith("<")
            else {"existing_instances": [], "vm_already_exists": False, "quotas": {}}
        )
        report["compute_preflight"] = compute_check
        report["spot_vm"] = execute_spot_vm(cfg, compute_check)

    if cfg.apply:
        report["status"] = "COMPLETED"
    elif auth_info.get("authenticated") and auth_info.get("dest_project_billing_enabled"):
        report["status"] = "READY_FOR_APPLY"
    else:
        report["status"] = "DRY_RUN_BLOCKED_AUTH_OR_BILLING"
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.report_path:
        Path(args.report_path).write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
