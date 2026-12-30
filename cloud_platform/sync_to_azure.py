"""Synchronize curated SHADOW architecture and bootstrap artifacts to Azure Blob Storage.

The manifest is deliberately shared with the historical GCS synchronizer, while
all target resolution and upload behavior in this module is Azure-only. A dry
run performs only local filesystem and Git operations; Azure SDK imports and
credential acquisition are deferred until a real synchronization is requested.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib.parse import quote, urlparse


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AZURE_TARGETS_PATH = REPO_ROOT / "config" / "azure-targets.json"
DEFAULT_STORAGE_ACCOUNT = "stshadow22220783ba"
DEFAULT_CONTAINER = "shadow-artifacts"
DEFAULT_SUBSCRIPTION_ID = "0783ba1b-973f-4a99-aede-3fb021c85285"
DEFAULT_RESOURCE_GROUP = "shadow2222"
UNKNOWN_SOURCE_REVISION = "UNKNOWN"

# These options are passed to BlobServiceClient and every service operation also
# receives OPERATION_TIMEOUT_SECONDS. No SDK import happens at module import time.
AZURE_CLIENT_TIMEOUT_KWARGS: Dict[str, Any] = {
    "connection_timeout": 10,
    "read_timeout": 30,
    "timeout": 60,
    "retry_total": 3,
    "retry_backoff_max": 10,
}
OPERATION_TIMEOUT_SECONDS = 60

try:  # Support imports and direct script execution.
    from cloud_platform.sync_to_gcs import SYNC_SPECS as _CURATED_SYNC_SPECS
except ModuleNotFoundError as exc:  # pragma: no cover - depends on invocation style
    if exc.name != "cloud_platform":
        raise
    from sync_to_gcs import SYNC_SPECS as _CURATED_SYNC_SPECS

# Keep the curated docs/registry allowlist as the single source of truth. Do not
# add artifacts/, target/, data/, secrets, or raw corpus exports here.
SYNC_SPECS: List[Tuple[str, str]] = list(_CURATED_SYNC_SPECS)


def _clean(value: object) -> str:
    return str(value or "").strip()


def _validate_target_part(value: str, *, label: str) -> str:
    cleaned = _clean(value)
    if not cleaned:
        raise ValueError(f"Azure {label} must not be empty")
    if cleaned.lower().startswith(("gs://", "gcs://")):
        raise ValueError(f"Azure {label} must not be a GCP/GCS URI: {cleaned!r}")
    if any(char in cleaned for char in ("/", "\\", "?", "#")):
        raise ValueError(f"Azure {label} contains a path or URI delimiter: {cleaned!r}")
    if any(char.isspace() for char in cleaned):
        raise ValueError(f"Azure {label} must not contain whitespace")
    return cleaned


def _normalize_account_url(raw_url: object, storage_account: str) -> str:
    cleaned = _clean(raw_url).rstrip("/")
    if not cleaned:
        return f"https://{storage_account}.blob.core.windows.net"
    if cleaned.lower().startswith(("gs://", "gcs://")):
        raise ValueError("Azure account_url must not be a GCP/GCS URI")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError("Azure account_url must be an absolute HTTPS URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Azure account_url must not contain credentials, query, or fragment")
    return cleaned


def resolve_azure_sync_config(
    azure_targets_path: Optional[Path] = None,
    storage_account_override: Optional[str] = None,
    container_override: Optional[str] = None,
    subscription_id_override: Optional[str] = None,
    resource_group_override: Optional[str] = None,
    account_url_override: Optional[str] = None,
) -> Dict[str, str]:
    """Resolve the private Azure artifact target and apply explicit CLI overrides.

    Existing VM/top-level SSOT fields are read only as fallbacks for subscription
    and resource group. The artifact target lives in artifact_sync and never
    falls back to a GCP bucket or URI.
    """
    cfg_path = Path(azure_targets_path) if azure_targets_path is not None else DEFAULT_AZURE_TARGETS_PATH
    data: Dict[str, Any] = {}
    if cfg_path.is_file():
        loaded = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Azure targets config must be a JSON object: {cfg_path}")
        data = loaded

    artifact_sync = data.get("artifact_sync")
    if artifact_sync is None:
        artifact_sync = {}
    if not isinstance(artifact_sync, dict):
        raise ValueError(f"artifact_sync must be a JSON object: {cfg_path}")

    storage_account = _validate_target_part(
        _clean(storage_account_override)
        or _clean(artifact_sync.get("storage_account"))
        or DEFAULT_STORAGE_ACCOUNT,
        label="storage_account",
    )
    container = _validate_target_part(
        _clean(container_override) or _clean(artifact_sync.get("container")) or DEFAULT_CONTAINER,
        label="container",
    )
    subscription_id = (
        _clean(subscription_id_override)
        or _clean(artifact_sync.get("subscription_id"))
        or _clean(data.get("subscription_id"))
        or DEFAULT_SUBSCRIPTION_ID
    )
    resource_group = (
        _clean(resource_group_override)
        or _clean(artifact_sync.get("resource_group"))
        or _clean(data.get("resource_group"))
        or DEFAULT_RESOURCE_GROUP
    )

    # An account override must not retain an account URL for the old account.
    # Derive the canonical URL unless the caller explicitly overrides both.
    configured_url = artifact_sync.get("account_url")
    if account_url_override is not None and _clean(account_url_override):
        raw_url = account_url_override
    elif storage_account_override and _clean(storage_account_override):
        raw_url = ""
    else:
        raw_url = configured_url
    account_url = _normalize_account_url(raw_url, storage_account)

    return {
        "storage_account": storage_account,
        "container": container,
        "subscription_id": subscription_id,
        "resource_group": resource_group,
        "account_url": account_url,
    }


def _resolve_source_revision(repo_root: Path) -> str:
    """Return a verified Git HEAD SHA, or UNKNOWN without invoking a shell."""
    env = os.environ.copy()
    env.update({"GIT_TERMINAL_PROMPT": "0", "PAGER": "cat", "GIT_PAGER": "cat"})
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--verify", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN_SOURCE_REVISION
    revision = str(result.stdout or "").strip()
    if result.returncode == 0 and re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", revision):
        return revision.lower()
    return UNKNOWN_SOURCE_REVISION


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_sync_manifest(
    repo_root: Optional[Path] = None,
    strict: bool = False,
) -> Tuple[List[Tuple[Path, str]], List[str]]:
    """Build curated local_path/blob_name pairs and report missing files.

    This mirrors the historical synchronizer's manifest behavior. Strict mode
    fails before any credential or Azure client can be created.
    """
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    present: List[Tuple[Path, str]] = []
    missing: List[str] = []
    for rel_path, blob_name in SYNC_SPECS:
        local_path = root / rel_path
        if local_path.is_file():
            present.append((local_path, blob_name))
        else:
            missing.append(rel_path)
    if strict and missing:
        raise FileNotFoundError(f"Missing sync artifacts: {', '.join(missing)}")
    return present, missing


def _azure_blob_uri(config: Mapping[str, str], blob_name: str) -> str:
    # Keep path separators in curated destinations while escaping other URL
    # characters. The result is always an HTTPS Azure Blob URI, never gs://.
    return f"{config['account_url'].rstrip('/')}/{config['container']}/{quote(blob_name, safe='/')}"


def _manifest_entry(
    local_path: Path,
    blob_name: str,
    config: Mapping[str, str],
    source_revision: str,
) -> Dict[str, object]:
    return {
        "local_path": str(local_path),
        "blob_name": blob_name,
        "azure_blob_uri": _azure_blob_uri(config, blob_name),
        "bytes": int(local_path.stat().st_size),
        "sha256": _sha256_file(local_path),
        "source_revision": source_revision,
    }


def _default_get_azure_credential() -> Any:
    """Load the project's explicit ManagedIdentity/AzureCli credential factory."""
    try:
        from sui_audit_workflow.azure_auth_factory import get_azure_credential
    except ModuleNotFoundError as exc:  # pragma: no cover - source checkout fallback
        if exc.name not in {"sui_audit_workflow", "sui_audit_workflow.azure_auth_factory"}:
            raise
        src_root = str(REPO_ROOT / "src")
        if src_root not in sys.path:
            sys.path.insert(0, src_root)
        from sui_audit_workflow.azure_auth_factory import get_azure_credential
    return get_azure_credential()


def get_azure_credential() -> Any:
    """Public lazy adapter; kept patchable without importing Azure on dry runs."""
    return _default_get_azure_credential()


def _is_not_found_error(exc: BaseException) -> bool:
    return exc.__class__.__name__ == "ResourceNotFoundError" or getattr(exc, "status_code", None) == 404


def _is_already_exists_error(exc: BaseException) -> bool:
    return exc.__class__.__name__ == "ResourceExistsError" or getattr(exc, "status_code", None) == 409


def _ensure_private_container(container_client: Any, create_if_not_exists: bool) -> None:
    """Optionally create the target container, always with private access."""
    if not create_if_not_exists:
        return
    try:
        exists = bool(container_client.exists(timeout=OPERATION_TIMEOUT_SECONDS))
    except AttributeError:
        # Small test doubles and older SDK-compatible clients may not expose
        # exists(); create_container still has atomic already-exists handling.
        exists = False
    if exists:
        return
    try:
        container_client.create_container(
            public_access=None,
            timeout=OPERATION_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        if not _is_already_exists_error(exc):
            raise


def _existing_blob_metadata(blob_client: Any) -> Optional[Mapping[str, object]]:
    """Return existing metadata, or None only when the blob is genuinely absent."""
    try:
        properties = blob_client.get_blob_properties(timeout=OPERATION_TIMEOUT_SECONDS)
    except Exception as exc:
        if _is_not_found_error(exc):
            return None
        # Auth, network, and service failures are not treated as an absent blob:
        # callers must fail closed instead of silently overwriting blindly.
        raise
    if isinstance(properties, Mapping):
        metadata = properties.get("metadata")
        if metadata is None and any(str(key).lower() == "sha256" for key in properties):
            metadata = properties
    else:
        metadata = getattr(properties, "metadata", None)
    if metadata is None:
        return {}
    if not isinstance(metadata, Mapping):
        return {}
    return metadata


def _existing_sha256(metadata: Optional[Mapping[str, object]]) -> Optional[str]:
    if not metadata:
        return None
    for key, value in metadata.items():
        if str(key).lower() == "sha256":
            cleaned = _clean(value).lower()
            return cleaned if re.fullmatch(r"[0-9a-f]{64}", cleaned) else None
    return None


def sync_artifacts(
    *,
    repo_root: Optional[Path] = None,
    azure_targets_path: Optional[Path] = None,
    storage_account_override: Optional[str] = None,
    container_override: Optional[str] = None,
    subscription_id_override: Optional[str] = None,
    resource_group_override: Optional[str] = None,
    account_url_override: Optional[str] = None,
    dry_run: bool = False,
    strict: bool = False,
    create_container_if_not_exists: bool = False,
    blob_service_client_factory: Any = None,
    credential_factory: Any = None,
) -> Dict[str, object]:
    """Synchronize curated artifacts to Azure, or produce a local-only dry run."""
    config = resolve_azure_sync_config(
        azure_targets_path=azure_targets_path,
        storage_account_override=storage_account_override,
        container_override=container_override,
        subscription_id_override=subscription_id_override,
        resource_group_override=resource_group_override,
        account_url_override=account_url_override,
    )
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    entries, missing = build_sync_manifest(repo_root=root, strict=strict)
    source_revision = _resolve_source_revision(root)

    if dry_run:
        planned: List[Dict[str, object]] = []
        for local_path, blob_name in entries:
            item = _manifest_entry(local_path, blob_name, config, source_revision)
            item.update({"dry_run": True, "status": "planned", "skipped": False})
            planned.append(item)
        return {
            **config,
            "dry_run": True,
            "source_revision": source_revision,
            "planned_count": len(planned),
            # Retain the historical summary field for callers; dry_run=true and
            # status=planned make explicit that these were not cloud uploads.
            "uploaded_count": len(planned),
            "skipped_count": 0,
            "missing_files": missing,
            "uploaded": planned,
        }

    # Both imports are intentionally below the dry-run branch. In particular,
    # no default credential chain is constructed here or in the auth factory.
    if blob_service_client_factory is None:
        from azure.storage.blob import BlobServiceClient

        blob_service_client_factory = BlobServiceClient
    effective_credential_factory = credential_factory or get_azure_credential
    credential = effective_credential_factory()
    service_client = blob_service_client_factory(
        account_url=config["account_url"],
        credential=credential,
        **AZURE_CLIENT_TIMEOUT_KWARGS,
    )
    container_client = service_client.get_container_client(config["container"])
    _ensure_private_container(container_client, create_container_if_not_exists)

    processed: List[Dict[str, object]] = []
    uploaded_count = 0
    skipped_count = 0
    for local_path, blob_name in entries:
        item = _manifest_entry(local_path, blob_name, config, source_revision)
        blob_client = container_client.get_blob_client(blob_name)
        existing_metadata = _existing_blob_metadata(blob_client)
        if _existing_sha256(existing_metadata) == item["sha256"]:
            item.update({"dry_run": False, "status": "skipped", "skipped": True})
            skipped_count += 1
        else:
            metadata = {
                "sha256": str(item["sha256"]),
                "source_revision": source_revision,
            }
            # Overwrite is limited to this exact curated blob name; no delete or
            # container-wide operation is ever performed.
            with local_path.open("rb") as stream:
                blob_client.upload_blob(
                    stream,
                    overwrite=True,
                    metadata=metadata,
                    timeout=OPERATION_TIMEOUT_SECONDS,
                )
            item.update({"dry_run": False, "status": "uploaded", "skipped": False})
            uploaded_count += 1
        processed.append(item)

    return {
        **config,
        "dry_run": False,
        "source_revision": source_revision,
        "planned_count": 0,
        "uploaded_count": uploaded_count,
        "skipped_count": skipped_count,
        "missing_files": missing,
        "uploaded": processed,
        "create_container_if_not_exists": create_container_if_not_exists,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Resolve and hash locally without Azure access")
    parser.add_argument("--strict", action="store_true", help="Fail if any expected curated artifact is missing")
    parser.add_argument("--storage-account", default=None, help="Override the Azure Storage account name")
    parser.add_argument("--container", default=None, help="Override the private Azure Blob container name")
    parser.add_argument("--subscription-id", default=None, help="Override the Azure subscription ID")
    parser.add_argument("--resource-group", default=None, help="Override the Azure resource group")
    parser.add_argument("--account-url", default=None, help="Override the HTTPS Blob service account URL")
    parser.add_argument("--azure-targets-path", type=Path, default=None, help=argparse.SUPPRESS)
    parser.add_argument(
        "--create-container-if-not-exists",
        action="store_true",
        help="During a real sync only, create a missing private container (never public)",
    )
    args = parser.parse_args(argv)

    try:
        summary = sync_artifacts(
            azure_targets_path=args.azure_targets_path,
            storage_account_override=args.storage_account,
            container_override=args.container,
            subscription_id_override=args.subscription_id,
            resource_group_override=args.resource_group,
            account_url_override=args.account_url,
            dry_run=args.dry_run,
            strict=args.strict,
            create_container_if_not_exists=args.create_container_if_not_exists,
        )
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
