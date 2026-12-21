"""Explicit Azure credential and singleton Cosmos DB client factory (Rule 20).

Replaces bare ``DefaultAzureCredential()`` calls (which can hang on Windows WAM
or silently cascade across unwanted auth providers) with deterministic role
selection and hard timeout/retry limits on a cached ``CosmosClient`` singleton.

Windows WAM hang mitigation hint:
    az config set core.enable_broker_on_windows=false
"""

from __future__ import annotations

import inspect
import os
import threading
from typing import Any, Mapping

ALLOWED_COSMOS_CONTAINERS: tuple[str, ...] = (
    "plan_chunks",
    "decisions",
    "progress",
    "sessions",
)

COSMOS_DEFAULT_TIMEOUT_KWARGS: dict[str, Any] = {
    "connection_timeout": 10,
    "read_timeout": 15.0,
    "timeout": 30,
    "retry_total": 3,
    "retry_backoff_max": 10,
    "retry_write": 0,
}

_CONTAINER_ALIASES: dict[str, str] = {
    "plan_chunks": "plan_chunks",
    "plans": "plan_chunks",
    "architecture": "plan_chunks",
    "decisions": "decisions",
    "decision": "decisions",
    "progress": "progress",
    "status": "progress",
    "sessions": "sessions",
    "session": "sessions",
}

_LOCK = threading.Lock()
_CREDENTIAL_SINGLETONS: dict[tuple[str, str], Any] = {}
_COSMOS_CLIENT_SINGLETONS: dict[tuple[str, int, int], Any] = {}


def windows_wam_mitigation_hint() -> str:
    """Return the exact CLI command to disable the Windows WAM broker hang."""
    return "az config set core.enable_broker_on_windows=false"


def resolve_cosmos_container_name(role_or_name: str) -> str:
    """Map a logical role or container name onto one of the 4 allowed Cosmos containers."""
    normalized = str(role_or_name or "").strip().lower()
    if normalized in _CONTAINER_ALIASES:
        return _CONTAINER_ALIASES[normalized]
    raise ValueError(
        f"Unsupported Cosmos container {role_or_name!r}; allowed: {', '.join(ALLOWED_COSMOS_CONTAINERS)}"
    )


def select_azure_credential_mode(environ: Mapping[str, str] | None = None) -> str:
    """Deterministically select the Azure auth mode without DefaultAzureCredential probing."""
    env = os.environ if environ is None else environ
    if (
        str(env.get("IDENTITY_ENDPOINT", "")).strip()
        or str(env.get("MSI_ENDPOINT", "")).strip()
        or str(env.get("AZURE_VM_MANAGED_IDENTITY", "")).strip() in {"1", "true", "yes"}
    ):
        return "managed_identity"
    if (
        str(env.get("GITHUB_ACTIONS", "")).strip().lower() == "true"
        or str(env.get("AZURE_FEDERATED_TOKEN_FILE", "")).strip()
    ):
        return "oidc_workload_identity"
    return "azure_cli"


def get_azure_credential(environ: Mapping[str, str] | None = None) -> Any:
    """Return a cached, explicit Azure credential singleton (zero DefaultAzureCredential)."""
    env = os.environ if environ is None else environ
    mode = select_azure_credential_mode(env)
    client_id = str(env.get("AZURE_CLIENT_ID", "")).strip()
    cache_key = (mode, client_id)
    with _LOCK:
        cached = _CREDENTIAL_SINGLETONS.get(cache_key)
        if cached is not None:
            return cached
        from azure import identity as az_identity

        if mode == "managed_identity":
            cred = (
                az_identity.ManagedIdentityCredential(client_id=client_id)
                if client_id
                else az_identity.ManagedIdentityCredential()
            )
        elif mode == "oidc_workload_identity":
            if hasattr(az_identity, "WorkloadIdentityCredential"):
                cred = az_identity.WorkloadIdentityCredential()
            else:
                raise RuntimeError(
                    "WorkloadIdentityCredential is unavailable for OIDC CI environment; "
                    "refusing to fall back to DefaultAzureCredential."
                )
        else:
            cred = az_identity.AzureCliCredential(process_timeout=20)
        _CREDENTIAL_SINGLETONS[cache_key] = cred
        return cred


def _build_cosmos_timeout_kwargs(cosmos_client_cls: Any) -> dict[str, Any]:
    """Return hard timeout/retry kwargs, filtering only when a test double omits **kwargs."""
    try:
        sig = inspect.signature(cosmos_client_cls)
    except (TypeError, ValueError):
        return dict(COSMOS_DEFAULT_TIMEOUT_KWARGS)
    params = sig.parameters
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return dict(COSMOS_DEFAULT_TIMEOUT_KWARGS)
    return {k: v for k, v in COSMOS_DEFAULT_TIMEOUT_KWARGS.items() if k in params}


def get_cosmos_client(
    endpoint: str,
    *,
    credential: Any | None = None,
    cosmos_client_cls: Any | None = None,
    environ: Mapping[str, str] | None = None,
) -> Any:
    """Return a cached singleton CosmosClient configured with hard timeout & retry guards."""
    clean_endpoint = str(endpoint or "").strip().rstrip("/")
    if not clean_endpoint:
        raise ValueError("Cosmos endpoint must be non-empty")
    if cosmos_client_cls is None:
        from azure.cosmos import CosmosClient

        cosmos_client_cls = CosmosClient
    effective_credential = credential if credential is not None else get_azure_credential(environ)
    cache_key = (clean_endpoint, id(cosmos_client_cls), id(effective_credential))
    with _LOCK:
        cached = _COSMOS_CLIENT_SINGLETONS.get(cache_key)
        if cached is not None:
            return cached
        kwargs = _build_cosmos_timeout_kwargs(cosmos_client_cls)
        client = cosmos_client_cls(clean_endpoint, credential=effective_credential, **kwargs)
        _COSMOS_CLIENT_SINGLETONS[cache_key] = client
        return client


def reset_azure_auth_singletons_for_tests() -> None:
    """Clear singleton caches (strictly for isolated unit tests)."""
    with _LOCK:
        _CREDENTIAL_SINGLETONS.clear()
        _COSMOS_CLIENT_SINGLETONS.clear()
