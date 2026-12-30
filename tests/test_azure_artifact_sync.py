"""Local-only regression tests for the curated Azure artifact synchronizer."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))


def _load_module():
    path = REPO_ROOT / "cloud_platform" / "sync_to_azure.py"
    spec = importlib.util.spec_from_file_location("sync_to_azure_pkg145", path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def sync_mod():
    return _load_module()


def _config(tmp_path: Path) -> Path:
    path = tmp_path / "azure-targets.json"
    path.write_text(
        json.dumps(
            {
                "subscription_id": "top-level-subscription",
                "resource_group": "top-level-rg",
                "artifact_sync": {
                    "storage_account": "stshadow22220783ba",
                    "container": "shadow-artifacts",
                    "subscription_id": "0783ba1b-973f-4a99-aede-3fb021c85285",
                    "resource_group": "shadow2222",
                    "account_url": "https://stshadow22220783ba.blob.core.windows.net",
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def _one_artifact(sync_mod, tmp_path: Path, monkeypatch, content: bytes = b"curated\n") -> Path:
    source = tmp_path / "README.md"
    source.write_bytes(content)
    monkeypatch.setattr(sync_mod, "SYNC_SPECS", [("README.md", "docs/README.md")])
    return source


class FakeNotFoundError(Exception):
    status_code = 404


class FakeBlobClient:
    def __init__(self, properties: Any = None, not_found: bool = True):
        self.properties = properties
        self.not_found = not_found
        self.uploads: list[dict[str, Any]] = []

    def get_blob_properties(self, **kwargs):
        if self.not_found:
            raise FakeNotFoundError("missing")
        return self.properties

    def upload_blob(self, data, **kwargs):
        self.uploads.append({"data": data.read(), **kwargs})
        return {"etag": "fake"}


class FakeContainerClient:
    def __init__(self, blob: FakeBlobClient, exists: bool = True):
        self.blob = blob
        self.exists_value = exists
        self.create_calls: list[dict[str, Any]] = []
        self.exists_calls: list[dict[str, Any]] = []

    def exists(self, **kwargs):
        self.exists_calls.append(kwargs)
        return self.exists_value

    def create_container(self, **kwargs):
        self.create_calls.append(kwargs)
        self.exists_value = True

    def get_blob_client(self, name):
        assert name == "docs/README.md"
        return self.blob


class FakeBlobServiceClient:
    def __init__(self, container: FakeContainerClient):
        self.container = container

    def get_container_client(self, name):
        assert name == "shadow-artifacts"
        return self.container


def test_resolve_azure_sync_config_and_cli_overrides(sync_mod, tmp_path: Path) -> None:
    cfg_path = _config(tmp_path)
    cfg = sync_mod.resolve_azure_sync_config(cfg_path)
    assert cfg == {
        "storage_account": "stshadow22220783ba",
        "container": "shadow-artifacts",
        "subscription_id": "0783ba1b-973f-4a99-aede-3fb021c85285",
        "resource_group": "shadow2222",
        "account_url": "https://stshadow22220783ba.blob.core.windows.net",
    }

    overridden = sync_mod.resolve_azure_sync_config(
        cfg_path,
        storage_account_override="otheraccount",
        container_override="other-container",
        subscription_id_override="other-subscription",
        resource_group_override="other-rg",
    )
    assert overridden["storage_account"] == "otheraccount"
    assert overridden["container"] == "other-container"
    assert overridden["subscription_id"] == "other-subscription"
    assert overridden["resource_group"] == "other-rg"
    assert overridden["account_url"] == "https://otheraccount.blob.core.windows.net"
    assert "gs://" not in json.dumps(overridden)


def test_dry_run_hashes_manifest_without_credential_or_sdk(sync_mod, tmp_path: Path, monkeypatch) -> None:
    source = _one_artifact(sync_mod, tmp_path, monkeypatch)
    cfg_path = _config(tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("dry-run must not acquire credentials or construct an Azure client")

    monkeypatch.setattr(sync_mod, "_default_get_azure_credential", forbidden)
    summary = sync_mod.sync_artifacts(
        repo_root=tmp_path,
        azure_targets_path=cfg_path,
        dry_run=True,
        strict=True,
        credential_factory=forbidden,
        blob_service_client_factory=forbidden,
    )
    assert summary["dry_run"] is True
    assert summary["planned_count"] == 1
    assert summary["uploaded_count"] == 1
    item = summary["uploaded"][0]
    assert item["azure_blob_uri"] == (
        "https://stshadow22220783ba.blob.core.windows.net/shadow-artifacts/docs/README.md"
    )
    assert item["bytes"] == source.stat().st_size
    assert item["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert item["source_revision"] == "UNKNOWN"
    assert item["status"] == "planned"
    assert "gs://" not in json.dumps(summary)


def test_strict_missing_fails_before_any_azure_access(sync_mod, tmp_path: Path) -> None:
    cfg_path = _config(tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("strict missing must fail before Azure access")

    with pytest.raises(FileNotFoundError, match="Missing sync artifacts: README.md"):
        sync_mod.sync_artifacts(
            repo_root=tmp_path,
            azure_targets_path=cfg_path,
            dry_run=True,
            strict=True,
            credential_factory=forbidden,
            blob_service_client_factory=forbidden,
        )


def test_real_sync_uploads_with_explicit_credential_timeouts_and_metadata(
    sync_mod, tmp_path: Path, monkeypatch
) -> None:
    source = _one_artifact(sync_mod, tmp_path, monkeypatch)
    blob = FakeBlobClient()
    container = FakeContainerClient(blob)
    service = FakeBlobServiceClient(container)
    credential = object()
    captured: dict[str, Any] = {}

    def service_factory(**kwargs):
        captured.update(kwargs)
        return service

    summary = sync_mod.sync_artifacts(
        repo_root=tmp_path,
        azure_targets_path=_config(tmp_path),
        strict=True,
        credential_factory=lambda: credential,
        blob_service_client_factory=service_factory,
    )
    assert captured["account_url"] == "https://stshadow22220783ba.blob.core.windows.net"
    assert captured["credential"] is credential
    assert captured["connection_timeout"] == 10
    assert captured["read_timeout"] == 30
    assert captured["timeout"] == 60
    assert container.create_calls == []
    assert len(blob.uploads) == 1
    upload = blob.uploads[0]
    assert upload["data"] == source.read_bytes()
    assert upload["overwrite"] is True
    assert upload["timeout"] == sync_mod.OPERATION_TIMEOUT_SECONDS
    assert upload["metadata"] == {
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "source_revision": "UNKNOWN",
    }
    assert summary["uploaded_count"] == 1
    assert summary["skipped_count"] == 0
    assert summary["uploaded"][0]["status"] == "uploaded"
    source_text = (REPO_ROOT / "cloud_platform" / "sync_to_azure.py").read_text(encoding="utf-8")
    assert "DefaultAzureCredential" not in source_text


def test_real_sync_skips_identical_sha256_without_upload(sync_mod, tmp_path: Path, monkeypatch) -> None:
    source = _one_artifact(sync_mod, tmp_path, monkeypatch)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    blob = FakeBlobClient(
        properties=SimpleNamespace(metadata={"sha256": digest, "source_revision": "old"}),
        not_found=False,
    )
    container = FakeContainerClient(blob)
    service = FakeBlobServiceClient(container)
    summary = sync_mod.sync_artifacts(
        repo_root=tmp_path,
        azure_targets_path=_config(tmp_path),
        strict=True,
        credential_factory=lambda: object(),
        blob_service_client_factory=lambda **kwargs: service,
    )
    assert blob.uploads == []
    assert summary["uploaded_count"] == 0
    assert summary["skipped_count"] == 1
    assert summary["uploaded"][0]["status"] == "skipped"


def test_real_sync_overwrites_only_same_curated_blob_when_hash_differs(
    sync_mod, tmp_path: Path, monkeypatch
) -> None:
    _one_artifact(sync_mod, tmp_path, monkeypatch, content=b"new curated content")
    blob = FakeBlobClient(
        properties={"metadata": {"sha256": "0" * 64}},
        not_found=False,
    )
    container = FakeContainerClient(blob)
    service = FakeBlobServiceClient(container)
    summary = sync_mod.sync_artifacts(
        repo_root=tmp_path,
        azure_targets_path=_config(tmp_path),
        strict=True,
        credential_factory=lambda: object(),
        blob_service_client_factory=lambda **kwargs: service,
    )
    assert len(blob.uploads) == 1
    assert blob.uploads[0]["overwrite"] is True
    assert summary["uploaded_count"] == 1
    assert summary["skipped_count"] == 0


def test_optional_container_creation_is_private_and_never_in_dry_run(
    sync_mod, tmp_path: Path, monkeypatch
) -> None:
    _one_artifact(sync_mod, tmp_path, monkeypatch)
    blob = FakeBlobClient()
    container = FakeContainerClient(blob, exists=False)
    service = FakeBlobServiceClient(container)
    summary = sync_mod.sync_artifacts(
        repo_root=tmp_path,
        azure_targets_path=_config(tmp_path),
        strict=True,
        create_container_if_not_exists=True,
        credential_factory=lambda: object(),
        blob_service_client_factory=lambda **kwargs: service,
    )
    assert summary["create_container_if_not_exists"] is True
    assert len(container.create_calls) == 1
    assert container.create_calls[0]["public_access"] is None
    assert container.create_calls[0]["timeout"] == sync_mod.OPERATION_TIMEOUT_SECONDS

    dry_container = FakeContainerClient(FakeBlobClient(), exists=False)
    dry_service = FakeBlobServiceClient(dry_container)
    dry_summary = sync_mod.sync_artifacts(
        repo_root=tmp_path,
        azure_targets_path=_config(tmp_path),
        dry_run=True,
        strict=True,
        create_container_if_not_exists=True,
        credential_factory=lambda: (_ for _ in ()).throw(AssertionError("no credential in dry-run")),
        blob_service_client_factory=lambda **kwargs: dry_service,
    )
    assert dry_summary["dry_run"] is True
    assert dry_container.create_calls == []
    assert dry_container.exists_calls == []


def test_default_credential_delegates_to_project_factory(sync_mod, monkeypatch) -> None:
    import sui_audit_workflow.azure_auth_factory as auth_factory

    sentinel = object()
    monkeypatch.setattr(auth_factory, "get_azure_credential", lambda: sentinel)
    assert sync_mod.get_azure_credential() is sentinel


def test_cli_errors_are_nonzero_and_do_not_claim_success(sync_mod, tmp_path: Path, capsys) -> None:
    exit_code = sync_mod.main(
        [
            "--dry-run",
            "--storage-account",
            "gs://legacy-bucket",
            "--azure-targets-path",
            str(_config(tmp_path)),
        ]
    )
    captured = capsys.readouterr()
    assert exit_code != 0
    assert '"status": "error"' in captured.err
    assert "gs://legacy-bucket" in captured.err
    assert captured.out == ""
