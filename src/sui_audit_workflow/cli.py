"""Offline validation commands for audit workflow artifacts and ASI-Arch Swarm evaluation."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError


SCHEMA_DIR = Path(__file__).resolve().parents[2] / ".github" / "schemas"
SCHEMA_FILES = {
    "run": "audit-run.schema.json",
    "candidate": "candidate-finding.schema.json",
    "result": "validation-result.schema.json",
    "knowledge": "knowledge-record.schema.json",
}
FORMAT_CHECKER = FormatChecker()


@FORMAT_CHECKER.checks("uri")
def _is_absolute_http_uri(value: object) -> bool:
    if not isinstance(value, str) or any(character.isspace() for character in value):
        return False

    try:
        parsed = urlsplit(value)
        parsed.port
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.hostname)


@FORMAT_CHECKER.checks("date-time")
def _is_rfc3339_datetime(value: object) -> bool:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?"
        r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)",
        value,
    ):
        return False

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.utcoffset() is not None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sui-audit-workflow",
        description="Validate local Sui audit artifacts without network access.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("check-schemas", help="Check the bundled JSON Schemas.")

    validate = commands.add_parser("validate", help="Validate one local JSON artifact.")
    validate.add_argument("artifact", choices=SCHEMA_FILES)
    validate.add_argument("path", type=Path)

    upload = commands.add_parser(
        "upload-knowledge",
        help="Dry-run or upload human-approved defensive records to Cosmos DB.",
    )
    upload.add_argument("directory", type=Path)
    upload.add_argument("--endpoint")
    upload.add_argument("--database", default="security-knowledge")
    upload.add_argument("--container", default="defensive-records")
    upload.add_argument("--apply", action="store_true", help="Write records to Cosmos DB.")

    search = commands.add_parser(
        "setup-search",
        help="Dry-run or create the Cosmos indexer, Search index, and Foundry IQ knowledge objects.",
    )
    search.add_argument("--search-endpoint", required=True)
    search.add_argument("--cosmos-account-resource-id", required=True)
    search.add_argument("--database", default="security-knowledge")
    search.add_argument("--container", default="defensive-records")
    search.add_argument("--apply", action="store_true", help="Create or update Azure AI Search objects.")

    eval_cmd = commands.add_parser(
        "eval-corpus",
        help="Initialize persistent ASI-Arch Sophia-3/Cognee graph and run labeled calibration synthetic evaluation.",
    )
    eval_cmd.add_argument("--project-id", default="project-6edb9a2f-24f9-4dec-a8c")

    fb_cmd = commands.add_parser(
        "record-feedback",
        help="Record causal Cognee ECL & Sophia III feedback into cognee_feedback.json and asi_arch_memory.db.",
    )
    fb_cmd.add_argument("target_id", help="Pattern, module, or tool arm identifier (e.g. Cetus::pool::swap or Movy_Fuzzer).")
    fb_cmd.add_argument(
        "--verdict",
        choices=("CONTRADICTED", "HARNESS_TYPE_BLOCK", "CONFIRMED"),
        default="CONTRADICTED",
    )
    fb_cmd.add_argument("--reason", default="Contradicted or unproductive iteration")
    fb_cmd.add_argument("--hint", default="")
    fb_cmd.add_argument("--penalty-delta", type=float, default=-0.25)
    return parser


def _check_schemas() -> int:
    for schema_file in SCHEMA_FILES.values():
        try:
            schema = json.loads((SCHEMA_DIR / schema_file).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
        except (OSError, json.JSONDecodeError, SchemaError) as error:
            print(f"Schema check failed for {schema_file}: {type(error).__name__}", file=sys.stderr)
            return 1
    print(f"All {len(SCHEMA_FILES)} bundled schemas are valid.")
    return 0


def _sanitize_artifact_path(path: Path) -> Path:
    """Resolve and validate artifact path against traversal (`pythonsecurity:S8707`)."""
    candidate = Path(path)
    if ".." in candidate.parts:
        raise ValueError(f"Parent directory traversal ('..') rejected: {path}")
    resolved = candidate.resolve()
    allowed_roots = (
        Path.cwd().resolve(),
        SCHEMA_DIR.parents[1].resolve(),
        Path(tempfile.gettempdir()).resolve(),
    )
    if not any(resolved == root or resolved.is_relative_to(root) for root in allowed_roots):
        raise ValueError(f"Artifact path outside allowed roots rejected: {resolved}")
    return resolved


def _validate_artifact(artifact: str, path: Path) -> int:
    schema_dir = SCHEMA_DIR.resolve()
    schema_path = (schema_dir / SCHEMA_FILES[artifact]).resolve()
    if not schema_path.is_relative_to(schema_dir):
        print("Schema path outside bundled schema directory.", file=sys.stderr)
        return 2
    try:
        safe_path = _sanitize_artifact_path(path)
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        instance = json.loads(safe_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print("Artifact or bundled schema file was not found.", file=sys.stderr)
        return 2
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Could not read JSON ({type(error).__name__}).", file=sys.stderr)
        return 2

    validator = Draft202012Validator(
        schema, format_checker=FORMAT_CHECKER
    )
    errors = sorted(
        validator.iter_errors(instance),
        key=lambda error: tuple(str(part) for part in error.absolute_path),
    )
    if errors:
        for error in errors:
            location = "/" + "/".join(str(part) for part in error.absolute_path)
            print(f"Invalid at {location or '/'}: violates {error.validator} constraint.")
        return 1

    print(
        f"{artifact} artifact is schema-valid. This does not verify authorization, "
        "evidence, safety enforcement, or finding correctness."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run a local-only command; no target, Azure, or network operations occur."""
    args = _parser().parse_args(argv)
    if args.command == "check-schemas":
        return _check_schemas()
    if args.command == "upload-knowledge":
        return _upload_knowledge(args)
    if args.command == "setup-search":
        return _setup_search(args)
    if args.command == "eval-corpus":
        return _eval_corpus(args)
    if args.command == "record-feedback":
        return _record_feedback(args)
    return _validate_artifact(args.artifact, args.path)


def _record_feedback(args: argparse.Namespace) -> int:
    from .mcp_server import record_cognee_feedback

    res = record_cognee_feedback(
        pattern_or_module_id=args.target_id,
        verdict=args.verdict,
        failure_reason=args.reason,
        harness_repair_hint=args.hint,
        ucb1_penalty_delta=args.penalty_delta,
    )
    print(json.dumps(res, indent=2))
    return 0 if res.get("status") == "success" else 1


def _eval_corpus(args: argparse.Namespace) -> int:
    from .asi_arch_swarm import ASIArchSwarmCoordinator, DEFAULT_DB_PATH

    swarm = ASIArchSwarmCoordinator(db_path=DEFAULT_DB_PATH)
    try:
        eval_report = swarm.run_synthetic_evaluation()
        ddl = swarm.graph.export_bigquery_property_graph_ddl(
            project_id=args.project_id, dataset_id="sui_security_graph"
        )
        ddl_path = DEFAULT_DB_PATH.parent / "bigquery_property_graph.sql"
        ddl_path.write_text(ddl, encoding="utf-8")

        eval_path = SCHEMA_DIR.parents[1] / "docs" / "SYNTHETIC_EVAL_REPORT.md"
        telemetry = swarm.memory.get_memory_telemetry()
        lines = [
            "# Synthetic Evaluation & ASI-Arch Readiness Report",
            "",
            "> **[CALIBRATION_HARNESS]**: This report measures offline synthetic retrieval recall only.",
            "> It is NOT native Movy/Revela/Prover execution evidence and never certifies production findings.",
            "",
            "- **Classification**: `CALIBRATION_SYNTHETIC_BENCHMARK`",
            f"- **Total Queries**: {eval_report['total_queries']}",
            f"- **Passed Queries**: {eval_report['passed_queries']}",
            f"- **Citation Recall**: {eval_report['recall'] * 100:.1f}%",
            f"- **ASI-Arch Composite Fitness Score F(c)**: {eval_report['asi_arch_fitness']['composite_score']}",
            f"- **Persistent Graph Nodes**: {telemetry['graph_nodes']}",
            f"- **Persistent Graph Edges**: {telemetry['graph_edges']}",
            "",
            "## Per-Query Citation Verification",
            "",
            "| Query ID | Query | Expected Citations | Retrieved Citations | Status |",
            "|---|---|---|---|---|",
        ]
        for r in eval_report["results"]:
            exp = ", ".join(r["expected_record_ids"])
            ret = ", ".join(r["retrieved_record_ids"])
            status = "**PASS**" if r["passed"] else "FAIL"
            lines.append(f"| `{r['query_id']}` | {r['query']} | `{exp}` | `{ret}` | {status} |")
        eval_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(
            f"[CALIBRATION_SYNTHETIC_BENCHMARK] Evaluation complete: {eval_report['passed_queries']}/{eval_report['total_queries']} "
            f"queries passed (Recall={eval_report['recall']:.2f}, Fitness={eval_report['asi_arch_fitness']['composite_score']})."
        )
        return 0 if eval_report["all_passed"] else 1
    finally:
        swarm.close()


def _upload_knowledge(args: argparse.Namespace) -> int:
    from .knowledge_store import load_approved_records, upload_approved_records

    try:
        records, blocked = load_approved_records(args.directory)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Could not prepare knowledge records ({type(error).__name__}).", file=sys.stderr)
        return 2

    print(f"Approved records: {len(records)}; blocked records: {len(blocked)}.")
    for item in blocked:
        print(f"Blocked: {item}")

    if not args.apply:
        print("Dry run only. No Azure connection or write was attempted.")
        return 0
    if not records:
        print("Upload refused because no records are cloud-approved.", file=sys.stderr)
        return 2
    if not args.endpoint:
        print("--endpoint is required with --apply.", file=sys.stderr)
        return 2

    try:
        count = upload_approved_records(
            args.endpoint, args.database, args.container, records
        )
    except Exception as error:
        print(f"Cosmos upload failed ({type(error).__name__}).", file=sys.stderr)
        return 1

    print(f"Created {count} new records in Cosmos DB; existing records were not overwritten.")
    return 0


def _setup_search(args: argparse.Namespace) -> int:
    from .search_pipeline import (
        KNOWLEDGE_BASE_NAME,
        build_search_resources,
        provision_search_pipeline,
        validate_search_endpoint,
    )

    try:
        endpoint = validate_search_endpoint(args.search_endpoint)
        resources = build_search_resources(
            args.cosmos_account_resource_id, args.database, args.container
        )
    except ValueError as error:
        print(f"Invalid Search setup input: {error}", file=sys.stderr)
        return 2

    print(f"Search endpoint: {endpoint}")
    print(f"Cosmos source: {args.database}/{args.container}")
    print(f"Knowledge base: {KNOWLEDGE_BASE_NAME}")
    print("Search objects: " + ", ".join(name for _, name, _ in resources))

    if not args.apply:
        print("Dry run only. No Azure connection or write was attempted.")
        return 0

    try:
        results = provision_search_pipeline(
            endpoint, args.cosmos_account_resource_id, args.database, args.container
        )
    except RuntimeError as error:
        print(f"Search setup failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"Search setup failed ({type(error).__name__}).", file=sys.stderr)
        return 1

    for result in results:
        print(f"Created or updated {result['resource']} (HTTP {result['status']}).")
    return 0
