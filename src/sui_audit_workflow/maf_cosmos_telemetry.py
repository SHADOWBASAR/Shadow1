"""MAF 1.26+ CosmosCheckpointStorage & OpenTelemetry GenAI spans helper (Rule 20/40).

Uses the explicit anti-hang Azure auth/Cosmos singleton from ``azure_auth_factory``
and refuses deprecated ``MemoryContextProvider`` (retiring 2026-12-31).
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sui_audit_workflow.azure_auth_factory import (
    get_cosmos_client,
    resolve_cosmos_container_name,
)

FORBIDDEN_DEPRECATED_PROVIDERS: tuple[str, ...] = ("MemoryContextProvider",)


def assert_no_deprecated_memory_providers(root: Path) -> list[str]:
    """Scan Python sources under ``root`` and return violations of deprecated providers."""
    violations: list[str] = []
    scan_dirs = [root / "src", root / "edge_memory"]
    for base in scan_dirs:
        if not base.is_dir():
            continue
        for py_file in sorted(base.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            try:
                source = py_file.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(py_file))
            except (OSError, SyntaxError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        if alias.name in FORBIDDEN_DEPRECATED_PROVIDERS:
                            violations.append(f"{py_file.as_posix()}:{node.lineno}:import:{alias.name}")
                elif isinstance(node, ast.Name) and node.id in FORBIDDEN_DEPRECATED_PROVIDERS:
                    # Ignore string constants inside this guard module itself.
                    if py_file.name == Path(__file__).name:
                        continue
                    violations.append(f"{py_file.as_posix()}:{node.lineno}:name:{node.id}")
    return violations


def create_cosmos_checkpoint_storage(
    endpoint: str,
    database_name: str = "agent-memory",
    container_role: str = "sessions",
    cosmos_client: Any = None,
) -> Any:
    """Create a MAF ``CosmosCheckpointStorage`` backed by the singleton ``CosmosClient``."""
    from agent_framework_azure_cosmos import CosmosCheckpointStorage

    container_name = resolve_cosmos_container_name(container_role)
    client = cosmos_client if cosmos_client is not None else get_cosmos_client(endpoint)
    return CosmosCheckpointStorage(
        database_name=database_name,
        container_name=container_name,
        cosmos_client=client,
    )


@contextmanager
def start_genai_audit_span(
    operation_name: str,
    *,
    model: str,
    pkg: str,
    run_id: str,
    content_digest: str,
    evidence_tier: str = "E1",
    tracer: Any = None,
) -> Iterator[Any]:
    """Emit an OpenTelemetry span with GenAI attributes and digest/run_id separation."""
    if not run_id.strip():
        raise ValueError("run_id must be non-empty")
    if not content_digest.strip():
        raise ValueError("content_digest must be non-empty")
    if run_id.strip() == content_digest.strip():
        raise ValueError("content_digest must be strictly separated from run_id")

    if tracer is None:
        from opentelemetry import trace

        tracer = trace.get_tracer("sui_audit_workflow.maf_cosmos_telemetry")

    attributes = {
        "gen_ai.operation.name": operation_name,
        "gen_ai.request.model": model,
        "gen_ai.provider.name": "azure.foundry",
        "shadow.pkg": pkg,
        "shadow.run_id": run_id,
        "shadow.content_digest": content_digest,
        "shadow.evidence_tier": evidence_tier,
    }
    with tracer.start_as_current_span(f"shadow.genai.{operation_name}", attributes=attributes) as span:
        yield span
