"""Provider-independent, read-only MCP/CLI adapter for curated Cosmos memory.

Contract highlights:
- Uses an existing Azure Cosmos DB for NoSQL account only; no provisioning.
- Configuration is environment-only: COSMOS_ENDPOINT, COSMOS_DATABASE, COSMOS_CONTAINER.
- Partition key is /agent_env and accepted records must include typed agent_env.
- Default mode is read-only/dry-run. Writes require CLI --allow-write and dev/staging.
- MCP stdio exposes read-only tools only; there is intentionally no MCP write tool.
- Only explicitly reviewed defensive summaries with E1/E2 facts are accepted for writes.
- No raw transcript, workboard, graph, or payload export helpers exist in this module.

This file is safe to import in tests: it does not instantiate Azure SDK clients or contact cloud
unless a read/list operation is called with a real client class, or the write CLI is explicitly
invoked with --allow-write outside dry-run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import urlsplit

try:  # jsonschema is a project dependency, but keep import errors explicit for CLI users.
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("jsonschema is required for cosmos_memory_mcp") from exc

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # pragma: no cover - lets unit tests import without mcp installed.

    class FastMCP:  # type: ignore[no-redef]
        def __init__(self, name: str):
            self.name = name

        def tool(self):
            def _decorator(fn):
                return fn

            return _decorator

        def run(self):
            raise RuntimeError("mcp package is required to run the stdio MCP server")


SCHEMA_PATH = Path(__file__).resolve().parents[1] / "foundry" / "cosmos" / "cosmos-memory-schema.json"
ALLOWED_WRITE_ENVS = frozenset({"dev", "staging"})
CONFIG_VARIABLES = ("COSMOS_ENDPOINT", "COSMOS_DATABASE", "COSMOS_CONTAINER")
RECORD_ID = re.compile(r"mem_[A-Za-z0-9][A-Za-z0-9_.:-]{7,127}")
BLOCKED_CONTENT_RE = re.compile(
    r"\b(exploit(?:ation)?\s+workflow|attack\s+workflow|raw\s+transcript|workboard\s+export|"
    r"graph\s+payload|payload\s+dump|exfiltrat(?:e|ion)|weaponiz(?:e|ation)|mainnet\s+exploit)\b",
    re.IGNORECASE,
)

mcp = FastMCP("shadow-cosmos-memory")
_CREDENTIAL_CACHE: Any | None = None


class CosmosMemoryError(ValueError):
    """Raised for fail-closed contract violations."""


@dataclass(frozen=True)
class CosmosMemoryConfig:
    endpoint: str
    database: str
    container: str

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "CosmosMemoryConfig":
        env = os.environ if environ is None else environ
        endpoint = str(env.get("COSMOS_ENDPOINT", "")).strip()
        database = str(env.get("COSMOS_DATABASE", "")).strip()
        container = str(env.get("COSMOS_CONTAINER", "")).strip()
        missing = [name for name, value in zip(CONFIG_VARIABLES, (endpoint, database, container)) if not value]
        if missing:
            raise CosmosMemoryError("missing required environment: " + ", ".join(missing))
        try:
            url = urlsplit(endpoint)
            valid = (
                url.scheme == "https"
                and re.fullmatch(r"[a-z0-9-]+\.documents\.azure\.(?:com|us|cn)", url.hostname or "")
                and url.username is None and url.password is None
                and url.port in (None, 443) and url.path in ("", "/")
                and not url.query and not url.fragment
            )
        except ValueError:
            valid = False
        if not valid:
            raise CosmosMemoryError("COSMOS_ENDPOINT must be an HTTPS Azure Cosmos account endpoint")
        if any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,255}", name) for name in (database, container)):
            raise CosmosMemoryError("invalid Cosmos database or container name")
        return cls(endpoint=endpoint.rstrip("/") + "/", database=database, container=container)


def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _validator() -> Draft202012Validator:
    return Draft202012Validator(_load_schema(), format_checker=FormatChecker())


def _clean_item(item: Mapping[str, Any]) -> dict[str, Any]:
    """Remove Cosmos system fields and avoid returning hidden service metadata."""
    return {str(k): v for k, v in item.items() if not str(k).startswith("_")}


def _ensure_no_blocked_content(record: Mapping[str, Any]) -> None:
    text_parts: list[str] = []
    for key in ("record_type", "summary"):
        text_parts.append(str(record.get(key, "")))
    for fact in record.get("facts", []) if isinstance(record.get("facts"), list) else []:
        if isinstance(fact, Mapping):
            text_parts.append(str(fact.get("claim", "")))
            text_parts.append(str(fact.get("support_ref", "")))
    for section in ("provenance", "review"):
        value = record.get(section)
        if isinstance(value, Mapping):
            text_parts.extend(str(v) for v in value.values() if isinstance(v, str))
    joined = "\n".join(text_parts)
    if BLOCKED_CONTENT_RE.search(joined):
        raise CosmosMemoryError("blocked content: only curated defensive summaries are accepted")


def validate_curated_record(record: Mapping[str, Any], *, expected_agent_env: str | None = None) -> dict[str, Any]:
    """Validate a curated memory record and fail closed for all mismatches.

    The adapter never changes evidence grades. Top-level evidence_grade must match every fact grade
    or the record is rejected instead of normalized/upgraded.
    """
    first = next(_validator().iter_errors(record), None)
    if first is not None:
        raise CosmosMemoryError(f"schema validation failed ({first.validator})")

    candidate = dict(record)
    agent_env = str(candidate["agent_env"])
    if expected_agent_env is not None and agent_env != expected_agent_env:
        raise CosmosMemoryError("agent_env mismatch with requested partition")
    if candidate["evidence_grade"] not in {"E1", "E2"}:
        raise CosmosMemoryError("evidence grade must be E1 or E2")
    for fact in candidate["facts"]:
        if fact["grade"] != candidate["evidence_grade"]:
            raise CosmosMemoryError("fact grade mismatch: adapter never changes evidence grades")
    if candidate["review"]["status"] != "approved" or not candidate["review"]["approved_for_cloud"]:
        raise CosmosMemoryError("record must be explicitly reviewed and approved for cloud")
    if not candidate["review"].get("defensive_only"):
        raise CosmosMemoryError("record must be defensive_only")
    _ensure_no_blocked_content(candidate)
    return candidate


def _default_credential() -> Any:
    global _CREDENTIAL_CACHE
    if _CREDENTIAL_CACHE is None:
        from src.sui_audit_workflow.azure_auth_factory import get_azure_credential

        _CREDENTIAL_CACHE = get_azure_credential()
    return _CREDENTIAL_CACHE


def _key_credential_from_env(environ: Mapping[str, str] | None = None) -> str | None:
    env = os.environ if environ is None else environ
    # Explicit opt-in key fallback for local/emergency testing only. We never print the key.
    opt_in = str(env.get("COSMOS_ENABLE_KEY_FALLBACK", "")).strip().lower() in {"1", "true", "yes"}
    key = str(env.get("COSMOS_KEY", "")).strip()
    if opt_in and key:
        return key
    return None


def build_cosmos_client(
    config: CosmosMemoryConfig,
    *,
    cosmos_client_cls: Any | None = None,
    credential: Any | None = None,
    environ: Mapping[str, str] | None = None,
) -> Any:
    """Build a singleton Cosmos client with hard timeout/retry guards (Rule 20)."""
    from src.sui_audit_workflow.azure_auth_factory import get_cosmos_client

    effective_credential = credential
    if effective_credential is None:
        effective_credential = _key_credential_from_env(environ) or _default_credential()
    return get_cosmos_client(
        config.endpoint,
        credential=effective_credential,
        cosmos_client_cls=cosmos_client_cls,
        environ=environ,
    )


def get_container_client(
    *,
    config: CosmosMemoryConfig | None = None,
    cosmos_client_cls: Any | None = None,
    credential: Any | None = None,
    environ: Mapping[str, str] | None = None,
) -> Any:
    cfg = config or CosmosMemoryConfig.from_env(environ)
    client = build_cosmos_client(
        cfg, cosmos_client_cls=cosmos_client_cls, credential=credential, environ=environ
    )
    return client.get_database_client(cfg.database).get_container_client(cfg.container)


def memory_health(environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Return non-secret configuration status without opening a network connection."""
    env = os.environ if environ is None else environ
    try:
        CosmosMemoryConfig.from_env(env)
        configured = True
        error = None
    except CosmosMemoryError as exc:
        configured = False
        error = str(exc)
    key_fallback_ready = bool(_key_credential_from_env(env))
    return {
        "status": "configured_readonly" if configured else "not_configured",
        "read_only_default": True,
        "mcp_write_tools": False,
        "cloud_contacted": False,
        "auth_mode": "DefaultAzureCredential" if not key_fallback_ready else "explicit_key_fallback_opt_in",
        "environment_present": {name: bool(env.get(name, "").strip()) for name in CONFIG_VARIABLES},
        "partition_key": "/agent_env",
        "error": error,
    }


def _require_partition_key(container: Any) -> None:
    metadata = container.read()
    partition = metadata.get("partitionKey") if isinstance(metadata, Mapping) else None
    if not isinstance(partition, Mapping) or partition.get("paths") != ["/agent_env"]:
        raise CosmosMemoryError("existing Cosmos container must use exactly /agent_env")


def list_memory(
    agent_env: str,
    *,
    limit: int = 10,
    container: Any | None = None,
    container_factory: Callable[[], Any] | None = None,
) -> list[dict[str, Any]]:
    if agent_env not in {"dev", "staging", "prod"}:
        raise CosmosMemoryError("agent_env must be dev, staging, or prod")
    bounded_limit = max(1, min(int(limit), 50))
    active_container = container if container is not None else (container_factory or get_container_client)()
    _require_partition_key(active_container)
    query = f"SELECT TOP {bounded_limit} * FROM c WHERE c.agent_env = @agent_env ORDER BY c._ts DESC"
    params = [{"name": "@agent_env", "value": agent_env}]
    items = active_container.query_items(
        query=query,
        parameters=params,
        partition_key=agent_env,
        enable_cross_partition_query=False,
    )
    return [validate_curated_record(_clean_item(item), expected_agent_env=agent_env) for item in items]


def read_memory(
    record_id: str,
    agent_env: str,
    *,
    container: Any | None = None,
    container_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    if agent_env not in {"dev", "staging", "prod"}:
        raise CosmosMemoryError("agent_env must be dev, staging, or prod")
    if not RECORD_ID.fullmatch(record_id):
        raise CosmosMemoryError("invalid curated record id")
    active_container = container if container is not None else (container_factory or get_container_client)()
    _require_partition_key(active_container)
    item = active_container.read_item(item=record_id, partition_key=agent_env)
    cleaned = _clean_item(item)
    if cleaned.get("id") != record_id:
        raise CosmosMemoryError("stored item id mismatch")
    return validate_curated_record(cleaned, expected_agent_env=agent_env)


def write_curated_record(
    record: Mapping[str, Any],
    *,
    allow_write: bool = False,
    dry_run: bool = True,
    container: Any | None = None,
    container_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    validated = validate_curated_record(record)
    agent_env = str(validated["agent_env"])
    if not allow_write:
        return {
            "status": "DRY_RUN_READ_ONLY",
            "would_write": False,
            "validated": True,
            "agent_env": agent_env,
            "id": validated["id"],
        }
    if agent_env not in ALLOWED_WRITE_ENVS:
        raise CosmosMemoryError("writes are allowed only for dev/staging partitions")
    if dry_run:
        return {
            "status": "DRY_RUN_WRITE_VALIDATED",
            "would_write": True,
            "validated": True,
            "agent_env": agent_env,
            "id": validated["id"],
        }
    active_container = container if container is not None else (container_factory or get_container_client)()
    _require_partition_key(active_container)
    active_container.create_item(body=validated)  # Duplicate IDs conflict instead of replacing evidence.
    return {
        "status": "WRITTEN",
        "would_write": True,
        "validated": True,
        "agent_env": agent_env,
        "id": validated["id"],
    }


def _load_record(path: str) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CosmosMemoryError("record JSON must be an object")
    return data


@mcp.tool()
def cosmos_memory_health() -> dict[str, Any]:
    """Non-secret health/configuration summary. Does not contact cloud."""
    return memory_health()


@mcp.tool()
def cosmos_list_memory(agent_env: str, limit: int = 10) -> list[dict[str, Any]]:
    """Read curated memory records from one /agent_env partition."""
    try:
        return list_memory(agent_env, limit=limit)
    except CosmosMemoryError:
        raise
    except Exception:
        raise CosmosMemoryError("Cosmos read failed; check the data-plane configuration") from None


@mcp.tool()
def cosmos_read_memory(record_id: str, agent_env: str) -> dict[str, Any]:
    """Read one curated memory record by id and /agent_env partition."""
    try:
        return read_memory(record_id, agent_env)
    except CosmosMemoryError:
        raise
    except Exception:
        raise CosmosMemoryError("Cosmos read failed; check the data-plane configuration") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only/dry-run Cosmos curated memory adapter")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="Serve read-only MCP via stdio (also the default without arguments)")
    sub.add_parser("health", help="Show non-secret local configuration without cloud contact")

    list_p = sub.add_parser("list", help="List curated records (contacts Cosmos)")
    list_p.add_argument("--agent-env", required=True, choices=["dev", "staging", "prod"])
    list_p.add_argument("--limit", type=int, default=10)

    read_p = sub.add_parser("read", help="Read one curated record (contacts Cosmos)")
    read_p.add_argument("record_id")
    read_p.add_argument("--agent-env", required=True, choices=["dev", "staging", "prod"])

    write_p = sub.add_parser("write-curated", help="Validate or write an explicitly curated record")
    write_p.add_argument("record_json")
    write_p.add_argument("--allow-write", action="store_true", help="Permit dev/staging writes")
    write_p.add_argument(
        "--execute",
        action="store_true",
        help="Actually contact Cosmos and write; otherwise write mode remains dry-run",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args((list(argv) if argv is not None else sys.argv[1:]) or ["serve"])
    try:
        if args.command == "serve":
            mcp.run()
            return 0
        if args.command == "health":
            print(json.dumps(memory_health(), sort_keys=True))
            return 0
        if args.command == "list":
            print(json.dumps(list_memory(args.agent_env, limit=args.limit), sort_keys=True))
            return 0
        if args.command == "read":
            print(json.dumps(read_memory(args.record_id, args.agent_env), sort_keys=True))
            return 0
        if args.command == "write-curated":
            result = write_curated_record(
                _load_record(args.record_json),
                allow_write=bool(args.allow_write),
                dry_run=not bool(args.execute),
            )
            print(json.dumps(result, sort_keys=True))
            return 0
    except CosmosMemoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover - protects CLI from tracebacks/secrets.
        print(f"error: {type(exc).__name__}", file=sys.stderr)
        return 1
    parser.error("unreachable command")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
