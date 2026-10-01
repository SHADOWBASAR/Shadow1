"""Fail-closed Cosmos DB import for approved defensive knowledge records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .cli import FORMAT_CHECKER, SCHEMA_DIR


KNOWLEDGE_SCHEMA = SCHEMA_DIR / "knowledge-record.schema.json"


def load_approved_records(directory: Path) -> tuple[list[dict[str, Any]], list[str]]:
    schema = json.loads(KNOWLEDGE_SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FORMAT_CHECKER)
    files = sorted(directory.glob("*.json"))
    if not files:
        raise ValueError("No JSON knowledge records found in the directory.")

    approved: list[dict[str, Any]] = []
    blocked: list[str] = []
    for record_file in files:
        try:
            record = json.loads(record_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            blocked.append(f"{record_file.name}: unreadable JSON ({type(error).__name__})")
            continue

        errors = list(validator.iter_errors(record))
        if errors:
            blocked.append(f"{record_file.name}: schema validation failed")
            continue
        if record["id"] != record["record_id"]:
            blocked.append(f"{record_file.name}: Cosmos id must match record_id")
            continue

        review = record["review"]
        if review["status"] != "approved" or not review["approved_for_cloud"]:
            blocked.append(f"{record_file.name}: human/cloud review is pending")
            continue

        approved.append(record)

    return approved, blocked


def create_records(container: Any, records: list[dict[str, Any]]) -> int:
    """Create new records only; existing IDs are never overwritten."""
    for record in records:
        container.create_item(body=record)
    return len(records)


def upload_approved_records(
    endpoint: str,
    database_name: str,
    container_name: str,
    records: list[dict[str, Any]],
) -> int:
    from azure.cosmos import CosmosClient
    from azure.identity import AzureCliCredential

    with AzureCliCredential() as credential:
        with CosmosClient(endpoint, credential=credential) as client:
            container = client.get_database_client(database_name).get_container_client(
                container_name
            )
            return create_records(container, records)