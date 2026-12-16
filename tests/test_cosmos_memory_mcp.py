from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import cosmos_memory_mcp as adapter


REPO = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def valid_record(agent_env: str = "dev", grade: str = "E1") -> dict:
    return {
        "id": "mem_dev_00000001",
        "schema_version": 1,
        "agent_env": agent_env,
        "record_type": "defensive_summary",
        "summary": "Curated defensive summary for local adapter validation only.",
        "provenance": {
            "source_kind": "test_log",
            "source_ref": "tests/test_cosmos_memory_mcp.py::valid_record",
            "source_sha256": None,
            "curator": "unit-test",
            "reviewed_at": "2026-12-14T19:00:00Z",
        },
        "evidence_grade": grade,
        "facts": [
            {
                "claim": "Local dry-run validation completed without contacting cloud.",
                "grade": grade,
                "support_ref": "pytest",
            }
        ],
        "review": {
            "status": "approved",
            "approved_for_cloud": True,
            "defensive_only": True,
            "notes": "unit test fixture",
        },
        "tags": ["unit-test"],
    }


def test_health_requires_env_but_never_contacts_cloud(monkeypatch):
    for key in ("COSMOS_ENDPOINT", "COSMOS_DATABASE", "COSMOS_CONTAINER"):
        monkeypatch.delenv(key, raising=False)

    health = adapter.memory_health()

    assert health["status"] == "not_configured"
    assert health["cloud_contacted"] is False
    assert health["read_only_default"] is True
    assert health["mcp_write_tools"] is False
    assert "COSMOS_ENDPOINT" in health["error"]


def test_health_reports_default_credential_without_secret(monkeypatch):
    monkeypatch.setenv("COSMOS_ENDPOINT", "https://example.documents.azure.com:443/")
    monkeypatch.setenv("COSMOS_DATABASE", "db")
    monkeypatch.setenv("COSMOS_CONTAINER", "memory")
    monkeypatch.setenv("COSMOS_KEY", "secret-value-that-must-not-appear")
    monkeypatch.delenv("COSMOS_ENABLE_KEY_FALLBACK", raising=False)

    health = adapter.memory_health()
    serialized = json.dumps(health)

    assert health["status"] == "configured_readonly"
    assert health["auth_mode"] == "DefaultAzureCredential"
    assert health["partition_key"] == "/agent_env"
    assert "secret-value" not in serialized


def test_database_and_container_are_canonical_env_names(monkeypatch):
    monkeypatch.setenv("COSMOS_ENDPOINT", "https://example.documents.azure.com:443/")
    monkeypatch.delenv("COSMOS_DATABASE", raising=False)
    monkeypatch.delenv("COSMOS_CONTAINER", raising=False)
    monkeypatch.setenv("DATABASE", "enterprise_memory")
    monkeypatch.setenv("CONTAINER", "agent_memory")

    health = adapter.memory_health()

    assert health["status"] == "not_configured"
    assert health["environment_present"]["COSMOS_DATABASE"] is False
    monkeypatch.setenv("COSMOS_DATABASE", "configured_database")
    monkeypatch.setenv("COSMOS_CONTAINER", "configured_container")
    health = adapter.memory_health()
    assert health["status"] == "configured_readonly"
    assert "configured_database" not in json.dumps(health)
    assert "configured_container" not in json.dumps(health)


@pytest.mark.parametrize("endpoint", ["https://invalid.test", "https://name:password@a.documents.azure.com", "https://a.documents.azure.com/path"])
def test_cosmos_endpoint_is_an_azure_account_url(endpoint):
    health = adapter.memory_health({"COSMOS_ENDPOINT": endpoint, "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "memory"})
    assert health["status"] == "not_configured"
    assert endpoint not in json.dumps(health)


def test_explicit_key_fallback_is_opt_in_and_masked(monkeypatch):
    monkeypatch.setenv("COSMOS_ENDPOINT", "https://example.documents.azure.com:443/")
    monkeypatch.setenv("COSMOS_DATABASE", "db")
    monkeypatch.setenv("COSMOS_CONTAINER", "memory")
    monkeypatch.setenv("COSMOS_KEY", "secret-value-that-must-not-appear")
    monkeypatch.setenv("COSMOS_ENABLE_KEY_FALLBACK", "1")

    health = adapter.memory_health()
    serialized = json.dumps(health)

    assert health["auth_mode"] == "explicit_key_fallback_opt_in"
    assert "secret-value-that-must-not-appear" not in serialized


def test_validate_rejects_schema_and_partition_mismatches():
    record = valid_record(agent_env="dev")

    with pytest.raises(adapter.CosmosMemoryError, match="agent_env mismatch"):
        adapter.validate_curated_record(record, expected_agent_env="staging")

    broken = dict(record)
    broken["agent_env"] = "qa"
    with pytest.raises(adapter.CosmosMemoryError, match="schema validation failed"):
        adapter.validate_curated_record(broken)


def test_validate_rejects_grade_changes_and_e3():
    mismatch = valid_record(grade="E1")
    mismatch["facts"][0]["grade"] = "E2"
    with pytest.raises(adapter.CosmosMemoryError, match="never changes evidence grades"):
        adapter.validate_curated_record(mismatch)

    e3 = valid_record(grade="E1")
    e3["evidence_grade"] = "E3"
    with pytest.raises(adapter.CosmosMemoryError, match="schema validation failed"):
        adapter.validate_curated_record(e3)


def test_validate_rejects_automatic_or_attack_workflow_content():
    record = valid_record()
    record["summary"] = "Curated defensive summary that includes an attack workflow payload dump."

    with pytest.raises(adapter.CosmosMemoryError, match="blocked content"):
        adapter.validate_curated_record(record)


def test_write_defaults_to_read_only_dry_run_and_does_not_call_container():
    class FailingContainer:
        def create_item(self, body):  # pragma: no cover - should never be reached
            raise AssertionError("cloud write should not happen")

    result = adapter.write_curated_record(valid_record(), container=FailingContainer())

    assert result["status"] == "DRY_RUN_READ_ONLY"
    assert result["would_write"] is False
    assert result["validated"] is True


def test_allow_write_is_still_dry_run_unless_execute_path_calls_function_with_dry_run_false():
    class FailingContainer:
        def create_item(self, body):  # pragma: no cover - should never be reached
            raise AssertionError("cloud write should not happen in dry-run")

    result = adapter.write_curated_record(
        valid_record(agent_env="staging"), allow_write=True, dry_run=True, container=FailingContainer()
    )

    assert result["status"] == "DRY_RUN_WRITE_VALIDATED"
    assert result["would_write"] is True
    assert result["agent_env"] == "staging"


def test_prod_write_fails_closed_even_with_allow_write():
    with pytest.raises(adapter.CosmosMemoryError, match="dev/staging"):
        adapter.write_curated_record(
            valid_record(agent_env="prod"), allow_write=True, dry_run=False, container=object()
        )


def test_actual_dev_write_is_append_only_and_explicit():
    class Container:
        def __init__(self):
            self.items = []

        def read(self):
            return {"partitionKey": {"paths": ["/agent_env"]}}

        def create_item(self, body):
            self.items.append(body)

    container = Container()
    result = adapter.write_curated_record(
        valid_record(agent_env="dev"), allow_write=True, dry_run=False, container=container
    )

    assert result["status"] == "WRITTEN"
    assert len(container.items) == 1
    assert container.items[0]["agent_env"] == "dev"


def test_list_and_read_are_partition_scoped_and_strip_system_fields():
    class Container:
        def read(self):
            return {"partitionKey": {"paths": ["/agent_env"]}}

        def query_items(self, **kwargs):
            assert kwargs["partition_key"] == "dev"
            assert kwargs["enable_cross_partition_query"] is False
            assert {p["name"]: p["value"] for p in kwargs["parameters"]} == {"@agent_env": "dev"}
            return [dict(valid_record(), _etag="hidden")]

        def read_item(self, item, partition_key):
            assert item == "mem_dev_00000001"
            assert partition_key == "dev"
            return dict(valid_record(), _ts=123)

    container = Container()

    assert adapter.list_memory("dev", container=container) == [valid_record()]
    assert adapter.read_memory("mem_dev_00000001", "dev", container=container) == valid_record()


@pytest.mark.parametrize(
    "metadata",
    [
        {"partitionKey": {"paths": ["/project"]}},
        {"partitionKey": {"paths": ["/agent_env", "/project"]}},
        {"partitionKey": {"paths": ["/agent_env", "/agent_env"]}},
        {"partitionKey": {"paths": "/agent_env"}},
        {"partitionKey": {}},
        {},
        None,
    ],
)
def test_invalid_partition_metadata_blocks_every_document_operation(metadata, monkeypatch):
    class Container:
        metadata_reads = 0

        def read(self):
            self.metadata_reads += 1
            return metadata

        def query_items(self, **kwargs):
            pytest.fail("document query reached an unverified container")

        def read_item(self, **kwargs):
            pytest.fail("point read reached an unverified container")

        def create_item(self, **kwargs):
            pytest.fail("document write reached an unverified container")

    container = Container()
    monkeypatch.setattr(adapter, "get_container_client", lambda: container)

    with pytest.raises(adapter.CosmosMemoryError, match="exactly /agent_env"):
        adapter.cosmos_list_memory("dev")
    assert container.metadata_reads == 1

    with pytest.raises(adapter.CosmosMemoryError, match="exactly /agent_env"):
        adapter.cosmos_read_memory("mem_dev_00000001", "dev")
    assert container.metadata_reads == 2

    with pytest.raises(adapter.CosmosMemoryError, match="exactly /agent_env"):
        adapter.write_curated_record(valid_record(), allow_write=True, dry_run=False)
    assert container.metadata_reads == 3


def test_unreviewed_document_fails_closed():
    class WrongRecord:
        def read(self):
            return {"partitionKey": {"paths": ["/agent_env"]}}

        def query_items(self, **kwargs):
            return [dict(valid_record(), review={"status": "pending"})]

    with pytest.raises(adapter.CosmosMemoryError, match="schema validation failed"):
        adapter.list_memory("dev", container=WrongRecord())


def test_mcp_exports_read_tools_only():
    assert hasattr(adapter, "cosmos_memory_health")
    assert hasattr(adapter, "cosmos_list_memory")
    assert hasattr(adapter, "cosmos_read_memory")
    assert not hasattr(adapter, "cosmos_write_memory")
    assert not hasattr(adapter, "cosmos_export_transcripts")


def test_cli_health_and_dry_run_exit_codes_without_cloud(tmp_path):
    record_path = tmp_path / "record.json"
    record_path.write_text(json.dumps(valid_record()), encoding="utf-8")
    env = {
        **os.environ,
        "COSMOS_ENDPOINT": "https://example.documents.azure.com:443/",
        "COSMOS_DATABASE": "db",
        "COSMOS_CONTAINER": "memory",
    }

    health = subprocess.run(
        [PYTHON, "scripts/cosmos_memory_mcp.py", "health"],
        cwd=REPO,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert health.returncode == 0
    assert "configured_readonly" in health.stdout

    dry = subprocess.run(
        [PYTHON, "scripts/cosmos_memory_mcp.py", "write-curated", str(record_path)],
        cwd=REPO,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert dry.returncode == 0
    assert "DRY_RUN_READ_ONLY" in dry.stdout

    prod_record_path = tmp_path / "prod-record.json"
    prod_record_path.write_text(json.dumps(valid_record(agent_env="prod")), encoding="utf-8")
    bad = subprocess.run(
        [
            PYTHON,
            "scripts/cosmos_memory_mcp.py",
            "write-curated",
            str(prod_record_path),
            "--allow-write",
            "--execute",
        ],
        cwd=REPO,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert bad.returncode == 2
    assert "dev/staging" in bad.stderr
