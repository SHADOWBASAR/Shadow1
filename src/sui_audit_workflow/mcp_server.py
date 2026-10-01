"""Local, read-only MCP tools for audit artifact validation."""

from __future__ import annotations

import json
from typing import Literal

from jsonschema import Draft202012Validator, SchemaError
from mcp.server.fastmcp import FastMCP

from .cli import FORMAT_CHECKER, SCHEMA_DIR, SCHEMA_FILES


MAX_ARTIFACT_BYTES = 1_000_000
mcp = FastMCP("sui-shadow-audit-local", json_response=True)


@mcp.tool()
def check_schemas() -> dict[str, object]:
    """Check the three bundled schemas; this does not inspect a target package."""
    results: dict[str, str] = {}
    for name, schema_file in SCHEMA_FILES.items():
        try:
            schema = json.loads((SCHEMA_DIR / schema_file).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
        except (OSError, json.JSONDecodeError, SchemaError) as error:
            results[name] = type(error).__name__
        else:
            results[name] = "valid"
    return {"all_valid": all(value == "valid" for value in results.values()), "schemas": results}


@mcp.tool()
def validate_artifact_json(
    artifact: Literal["run", "candidate", "result"], json_text: str
) -> dict[str, object]:
    """Validate caller-supplied JSON against a bundled schema without storing it."""
    if len(json_text.encode("utf-8")) > MAX_ARTIFACT_BYTES:
        return {"valid": False, "error": "input_too_large", "max_bytes": MAX_ARTIFACT_BYTES}

    try:
        instance = json.loads(json_text)
        schema = json.loads((SCHEMA_DIR / SCHEMA_FILES[artifact]).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except json.JSONDecodeError:
        return {"valid": False, "error": "invalid_json"}
    except (OSError, SchemaError) as error:
        return {"valid": False, "error": type(error).__name__}

    validator = Draft202012Validator(
        schema, format_checker=FORMAT_CHECKER
    )
    violations = []
    for error in validator.iter_errors(instance):
        pointer = "/" + "/".join(
            str(part).replace("~", "~0").replace("/", "~1")
            for part in error.absolute_path
        )
        violations.append({"path": pointer, "rule": str(error.validator)})

    return {
        "valid": not violations,
        "schema": artifact,
        "violations": violations,
        "note": "Schema validity does not prove authorization or finding correctness.",
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")