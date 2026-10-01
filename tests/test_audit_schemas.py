import asyncio
import json
import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jsonschema import Draft202012Validator, ValidationError
from mcp.client.session import ClientSession
from mcp.shared.memory import create_connected_server_and_client_session
from sui_audit_workflow.cli import FORMAT_CHECKER, main
from sui_audit_workflow.knowledge_store import create_records, load_approved_records
from sui_audit_workflow.mcp_server import mcp
from sui_audit_workflow.search_pipeline import build_search_resources, validate_search_endpoint


SCHEMA_DIR = Path(__file__).resolve().parents[1] / ".github" / "schemas"
COMMIT = "a" * 40
CONTENT_HASH = "b" * 64


class AuditArtifactSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema_files = {
            "run": "audit-run.schema.json",
            "candidate": "candidate-finding.schema.json",
            "result": "validation-result.schema.json",
            "knowledge": "knowledge-record.schema.json",
        }
        cls.validators = {}
        for schema_name, file_name in schema_files.items():
            schema = json.loads((SCHEMA_DIR / file_name).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            cls.validators[schema_name] = Draft202012Validator(
                schema, format_checker=FORMAT_CHECKER
            )

    def test_approved_offline_run_is_valid(self):
        self.validators["run"].validate(self.valid_run())

    def test_run_rejects_live_access_and_unknown_fields(self):
        run = self.valid_run()
        run["execution"]["live_chain_access"] = True
        with self.assertRaises(ValidationError):
            self.validators["run"].validate(run)

        run = self.valid_run()
        run["unmodeled_field"] = "rejected"
        with self.assertRaises(ValidationError):
            self.validators["run"].validate(run)

    def test_candidate_requires_citations_and_rejects_extra_fields(self):
        candidate = self.valid_candidate()
        self.validators["candidate"].validate(candidate)

        candidate["steps_to_reproduce"] = []
        with self.assertRaises(ValidationError):
            self.validators["candidate"].validate(candidate)

    def test_validation_result_requires_offline_assertions(self):
        result = self.valid_result()
        self.validators["result"].validate(result)

        result["network_egress_blocked"] = False
        with self.assertRaises(ValidationError):
            self.validators["result"].validate(result)

    def test_defensive_knowledge_record_requires_provenance_and_review(self):
        record = self.valid_knowledge_record()
        self.validators["knowledge"].validate(record)

        record["relationships"].append(
            {"type": "canCombineWith", "target_record_id": "KNOW-OTHER"}
        )
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_cloud_knowledge_requires_approved_sources(self):
        record = self.valid_knowledge_record()
        record["review"]["approved_for_cloud"] = True
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

        record["review"]["status"] = "approved"
        record["sources"][0]["license_status"] = "verified"
        record["sources"][0]["permission_status"] = "approved"
        self.validators["knowledge"].validate(record)

        record["unreviewed_payload"] = "rejected"
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_knowledge_record_validates_source_uri_and_review_time(self):
        record = self.valid_knowledge_record()
        record["sources"][0]["canonical_url"] = "not a uri"
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_knowledge_seed_is_blocked_from_cloud_until_approved(self):
        seed_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge" / "seed"
        records, blocked = load_approved_records(seed_dir)

        self.assertEqual(records, [])
        self.assertEqual(len(blocked), 5)

    def test_knowledge_import_rejects_cosmos_id_mismatch(self):
        record = self.valid_knowledge_record()
        record["id"] = "KNOW-DIFFERENT"
        with TemporaryDirectory() as directory:
            record_path = Path(directory) / "record.json"
            record_path.write_text(json.dumps(record), encoding="utf-8")

            records, blocked = load_approved_records(Path(directory))

        self.assertEqual(records, [])
        self.assertIn("Cosmos id must match record_id", blocked[0])

    def test_upload_cli_dry_run_does_not_connect_to_azure(self):
        output = io.StringIO()
        seed_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge" / "seed"

        with redirect_stdout(output):
            exit_code = main(["upload-knowledge", str(seed_dir)])

        self.assertEqual(exit_code, 0)
        self.assertIn("Dry run only", output.getvalue())
        self.assertIn("Approved records: 0; blocked records: 5.", output.getvalue())

    def test_create_records_only_calls_create_item(self):
        class CreateOnlyContainer:
            def __init__(self):
                self.created = []

            def create_item(self, body):
                self.created.append(body)

        container = CreateOnlyContainer()
        records = [{"id": "one"}, {"id": "two"}]

        created_count = create_records(container, records)

        self.assertEqual(created_count, 2)
        self.assertEqual(container.created, records)

    def test_upload_refuses_pending_records_even_with_apply(self):
        output = io.StringIO()
        errors = io.StringIO()
        with TemporaryDirectory() as directory:
            record_path = Path(directory) / "pending.json"
            record_path.write_text(
                json.dumps(self.valid_knowledge_record()), encoding="utf-8"
            )

            with patch(
                "sui_audit_workflow.knowledge_store.upload_approved_records"
            ) as upload, redirect_stdout(output), redirect_stderr(errors):
                exit_code = main(
                    [
                        "upload-knowledge",
                        directory,
                        "--endpoint",
                        "https://cosmos.example.invalid:443/",
                        "--apply",
                    ]
                )

        self.assertEqual(exit_code, 2)
        self.assertIn("no records are cloud-approved", errors.getvalue())
        upload.assert_not_called()

    def test_upload_apply_sends_only_approved_records(self):
        approved = self.valid_knowledge_record()
        approved["review"].update(status="approved", approved_for_cloud=True)
        approved["sources"][0].update(
            license_status="verified", permission_status="approved"
        )
        pending = self.valid_knowledge_record()

        with TemporaryDirectory() as directory:
            Path(directory, "approved.json").write_text(
                json.dumps(approved), encoding="utf-8"
            )
            Path(directory, "pending.json").write_text(
                json.dumps(pending), encoding="utf-8"
            )
            output = io.StringIO()

            with patch(
                "sui_audit_workflow.knowledge_store.upload_approved_records",
                return_value=1,
            ) as upload, redirect_stdout(output):
                exit_code = main(
                    [
                        "upload-knowledge",
                        directory,
                        "--endpoint",
                        "https://cosmos.example.invalid:443/",
                        "--apply",
                    ]
                )

        self.assertEqual(exit_code, 0)
        self.assertIn("blocked records: 1", output.getvalue())
        self.assertEqual(upload.call_args.args[3], [approved])

    def test_search_pipeline_uses_keyless_auth_and_approved_record_filter(self):
        resources = build_search_resources(
            "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.DocumentDB/databaseAccounts/cosmos",
            "security-knowledge",
            "defensive-records",
        )
        by_collection = {collection: body for collection, _name, body in resources}
        data_source = by_collection["datasources"]

        self.assertIn("IdentityAuthType=AccessToken", data_source["credentials"]["connectionString"])
        self.assertNotIn("AccountKey", data_source["credentials"]["connectionString"])
        self.assertIn("c.review.status = 'approved'", data_source["container"]["query"])
        self.assertIn("c.review.approved_for_cloud = true", data_source["container"]["query"])
        self.assertIn("@HighWaterMark", data_source["container"]["query"])
        index = by_collection["indexes"]
        sources_field = next(field for field in index["fields"] if field["name"] == "sources")
        self.assertNotIn("retrievable", sources_field)
        citation_url = next(field for field in sources_field["fields"] if field["name"] == "canonical_url")
        self.assertTrue(citation_url["retrievable"])
        knowledge_source = by_collection["knowledgesources"]
        source_fields = knowledge_source["searchIndexParameters"]["sourceDataFields"]
        self.assertIn({"name": "sources/canonical_url"}, source_fields)
        self.assertEqual(resources[-1][0], "indexers")

    def test_search_pipeline_dry_run_does_not_connect_to_azure(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = main(
                [
                    "setup-search",
                    "--search-endpoint",
                    "https://12333.search.windows.net",
                    "--cosmos-account-resource-id",
                    "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.DocumentDB/databaseAccounts/cosmos",
                ]
            )

        self.assertEqual(exit_code, 0)
        self.assertIn("sui-move-security", output.getvalue())
        self.assertIn("Dry run only", output.getvalue())

    def test_search_pipeline_rejects_untrusted_endpoint(self):
        with self.assertRaises(ValueError):
            validate_search_endpoint("http://example.com")

        record = self.valid_knowledge_record()
        record["review"]["reviewed_at"] = "yesterday"
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_cli_validates_a_local_run_manifest(self):
        with TemporaryDirectory() as directory:
            artifact_path = Path(directory) / "run.json"
            artifact_path.write_text(json.dumps(self.valid_run()), encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                exit_code = main(["validate", "run", str(artifact_path)])

        self.assertEqual(exit_code, 0)
        self.assertIn("schema-valid", output.getvalue())
        self.assertIn("does not verify authorization", output.getvalue())

    def test_cli_check_schemas(self):
        output = io.StringIO()

        with redirect_stdout(output):
            exit_code = main(["check-schemas"])

        self.assertEqual(exit_code, 0)
        self.assertIn("All 4 bundled schemas are valid", output.getvalue())

    def test_local_mcp_tools_over_in_memory_transport(self):
        async def exercise_server():
            async with create_connected_server_and_client_session(
                mcp, raise_exceptions=True
            ) as session:
                tools = await session.list_tools()
                self.assertEqual(
                    {tool.name for tool in tools.tools},
                    {"check_schemas", "validate_artifact_json"},
                )

                schema_result = await session.call_tool("check_schemas", {})
                self.assertFalse(schema_result.isError)
                self.assertTrue(schema_result.structuredContent["all_valid"])

                artifact_result = await session.call_tool(
                    "validate_artifact_json",
                    {"artifact": "run", "json_text": json.dumps(self.valid_run())},
                )
                self.assertFalse(artifact_result.isError)
                self.assertTrue(artifact_result.structuredContent["valid"])

                oversized_result = await session.call_tool(
                    "validate_artifact_json",
                    {"artifact": "run", "json_text": " " * 1_000_001},
                )
                self.assertFalse(oversized_result.isError)
                self.assertEqual(
                    oversized_result.structuredContent["error"], "input_too_large"
                )

        asyncio.run(exercise_server())

    @staticmethod
    def valid_run():
        return {
            "schema_version": "1.0",
            "run_id": "RUN-001",
            "scope": {
                "program": "authorized-program",
                "repository": "local-checkout",
                "package_path": "move/package",
                "commit": COMMIT,
                "permitted_methods": ["source_review", "official_build"],
            },
            "execution": {
                "mode": "local_offline",
                "network_egress": False,
                "live_chain_access": False,
            },
            "data_policy": {
                "cloud_excerpt_mode": "none",
                "corpus_permissions_reviewed": True,
                "secrets_in_context": False,
            },
            "approvals": {
                "scope_verified": True,
                "data_flow_approved": True,
                "operator": "human-reviewer",
            },
        }

    @staticmethod
    def valid_candidate():
        return {
            "schema_version": "1.0",
            "candidate_id": "C-001",
            "run_id": "RUN-001",
            "target": {"package": "example", "commit": COMMIT},
            "category": "accounting_arithmetic",
            "claim": "A source-level invariant may be inconsistent.",
            "evidence": [
                {
                    "path": "sources/module.move",
                    "line_start": 4,
                    "line_end": 8,
                    "content_sha256": CONTENT_HASH,
                }
            ],
            "preconditions": [],
            "disconfirming_evidence": [],
            "confidence": 0.4,
            "potential_impact": {
                "class": "accounting_invariant",
                "rationale": "Requires local review.",
            },
            "remediation": "Review and specify the invariant.",
            "safe_test": {
                "kind": "unit",
                "intent": "Assert the documented invariant with synthetic state.",
                "synthetic_objects_only": True,
                "offline_only": True,
            },
            "needs_human_triage": True,
        }

    @staticmethod
    def valid_result():
        return {
            "schema_version": "1.0",
            "run_id": "RUN-001",
            "candidate_id": "C-001",
            "target_commit": COMMIT,
            "check": "official_build",
            "outcome": "passed",
            "exit_status": 0,
            "synthetic_objects_only": True,
            "network_egress_blocked": True,
            "evidence_sha256": CONTENT_HASH,
            "review_status": "pending",
        }

    @staticmethod
    def valid_knowledge_record():
        return {
            "schema_version": "1.0",
            "id": "KNOW-INVARIANT-001",
            "record_id": "KNOW-INVARIANT-001",
            "kind": "invariant",
            "title": "Synthetic authorization invariant",
            "summary": "State changes must be restricted to authorized capabilities.",
            "domains": ["access_control", "object_model"],
            "defensive_guidance": "Document the capability owner and test denied access with synthetic objects.",
            "sources": [
                {
                    "source_id": "SRC-TEST-001",
                    "publisher": "Synthetic test fixture",
                    "canonical_url": "https://example.invalid/source",
                    "revision": "fixture-revision",
                    "content_sha256": CONTENT_HASH,
                    "license": "test-only",
                    "license_status": "pending",
                    "permission_status": "pending",
                }
            ],
            "relationships": [],
            "review": {
                "status": "pending",
                "reviewer": "test-reviewer",
                "reviewed_at": "2026-09-29T00:00:00Z",
                "approved_for_cloud": False,
            },
        }


if __name__ == "__main__":
    unittest.main()