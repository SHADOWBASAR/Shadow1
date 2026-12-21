"""PKG-134 regression tests for explicit Azure auth & singleton CosmosClient factory."""

from __future__ import annotations

import pathlib
import re
import types
import sys

import pytest

from src.sui_audit_workflow import azure_auth_factory as factory

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


class _FakeCosmosClient:
    def __init__(self, url: str, credential=None, **kwargs):
        self.url = url
        self.credential = credential
        self.kwargs = kwargs


class _FakeManagedIdentityCredential:
    def __init__(self, client_id=None):
        self.client_id = client_id


class _FakeAzureCliCredential:
    def __init__(self, process_timeout=None):
        self.process_timeout = process_timeout


class _FakeWorkloadIdentityCredential:
    pass


def _install_fake_identity(monkeypatch):
    fake_mod = types.ModuleType("azure.identity")
    fake_mod.ManagedIdentityCredential = _FakeManagedIdentityCredential
    fake_mod.AzureCliCredential = _FakeAzureCliCredential
    fake_mod.WorkloadIdentityCredential = _FakeWorkloadIdentityCredential
    monkeypatch.setitem(sys.modules, "azure.identity", fake_mod)
    fake_azure = sys.modules.get("azure") or types.ModuleType("azure")
    fake_azure.identity = fake_mod
    monkeypatch.setitem(sys.modules, "azure", fake_azure)


def test_credential_selection_and_singletons(monkeypatch):
    factory.reset_azure_auth_singletons_for_tests()
    _install_fake_identity(monkeypatch)

    assert factory.select_azure_credential_mode({"IDENTITY_ENDPOINT": "http://169.254.169.254"}) == "managed_identity"
    assert factory.select_azure_credential_mode({"GITHUB_ACTIONS": "true"}) == "oidc_workload_identity"
    assert factory.select_azure_credential_mode({}) == "azure_cli"

    vm_cred = factory.get_azure_credential({"IDENTITY_ENDPOINT": "http://169.254.169.254", "AZURE_CLIENT_ID": "cid-1"})
    assert isinstance(vm_cred, _FakeManagedIdentityCredential)
    assert vm_cred.client_id == "cid-1"
    assert factory.get_azure_credential({"IDENTITY_ENDPOINT": "http://169.254.169.254", "AZURE_CLIENT_ID": "cid-1"}) is vm_cred

    local_cred = factory.get_azure_credential({})
    assert isinstance(local_cred, _FakeAzureCliCredential)
    assert local_cred.process_timeout == 20

    c1 = factory.get_cosmos_client(
        "https://example.documents.azure.com:443/",
        credential=local_cred,
        cosmos_client_cls=_FakeCosmosClient,
    )
    c2 = factory.get_cosmos_client(
        "https://example.documents.azure.com:443",
        credential=local_cred,
        cosmos_client_cls=_FakeCosmosClient,
    )
    assert c1 is c2
    for k, v in factory.COSMOS_DEFAULT_TIMEOUT_KWARGS.items():
        assert c1.kwargs[k] == v


def test_container_routing_and_wam_hint():
    for cname in ("plan_chunks", "decisions", "progress", "sessions"):
        assert factory.resolve_cosmos_container_name(cname) == cname
    assert factory.resolve_cosmos_container_name("architecture") == "plan_chunks"
    with pytest.raises(ValueError):
        factory.resolve_cosmos_container_name("unknown_container")
    assert "core.enable_broker_on_windows=false" in factory.windows_wam_mitigation_hint()


def test_zero_active_bare_default_azure_credential_calls():
    import ast

    offenders: list[str] = []
    for root_name in ("src", "scripts"):
        root = REPO_ROOT / root_name
        for py in root.rglob("*.py"):
            rel = py.relative_to(REPO_ROOT).as_posix()
            if "_archive_202611/" in rel or rel.startswith("tests/"):
                continue
            source = py.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(source, filename=rel)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    if (isinstance(func, ast.Name) and func.id == "DefaultAzureCredential") or (
                        isinstance(func, ast.Attribute) and func.attr == "DefaultAzureCredential"
                    ):
                        offenders.append(f"{rel}:{node.lineno}")
    assert offenders == [], f"Active DefaultAzureCredential() calls remain: {offenders}"
