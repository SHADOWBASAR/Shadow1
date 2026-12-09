"""Azure AI Search pipeline for approved Cosmos DB defensive knowledge."""

from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


SEARCH_API_VERSION = "2026-04-01"
INDEX_NAME = "sui-defensive-index"
DATA_SOURCE_NAME = "sui-cosmos-defensive-ds"
INDEXER_NAME = "sui-cosmos-defensive-indexer"
KNOWLEDGE_SOURCE_NAME = "sui-defensive-knowledge-source"
KNOWLEDGE_BASE_NAME = "sui-move-security"
SEMANTIC_CONFIGURATION = "sui-defensive-semantic"


def validate_search_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".search.windows.net")
        or parsed.path not in ("", "/")
    ):
        raise ValueError("Search endpoint must be an https://<service>.search.windows.net URL.")
    return endpoint.rstrip("/")


def build_search_resources(cosmos_account_resource_id: str, database: str, container: str):
    if not cosmos_account_resource_id.startswith("/subscriptions/"):
        raise ValueError("Cosmos account resource ID must be a complete ARM resource ID.")
    if any(char in database + container for char in "/?#"):
        raise ValueError("Database and container names cannot contain path/query separators.")

    data_source = {
        "name": DATA_SOURCE_NAME,
        "type": "cosmosdb",
        "credentials": {
            "connectionString": (
                f"ResourceId={cosmos_account_resource_id};Database={database};"
                "IdentityAuthType=AccessToken"
            )
        },
        "container": {
            "name": container,
            "query": (
                "SELECT * FROM c WHERE c.review.status = 'approved' "
                "AND c.review.approved_for_cloud = true "
                "AND c._ts >= @HighWaterMark ORDER BY c._ts"
            ),
        },
        "dataChangeDetectionPolicy": {
            "@odata.type": "#Microsoft.Azure.Search.HighWaterMarkChangeDetectionPolicy",
            "highWaterMarkColumnName": "_ts",
        },
    }

    index = {
        "name": INDEX_NAME,
        "fields": [
            {"name": "id", "type": "Edm.String", "key": True, "searchable": False},
            {"name": "record_id", "type": "Edm.String", "filterable": True},
            {"name": "kind", "type": "Edm.String", "searchable": True, "filterable": True, "facetable": True},
            {"name": "title", "type": "Edm.String", "searchable": True},
            {"name": "summary", "type": "Edm.String", "searchable": True},
            {"name": "defensive_guidance", "type": "Edm.String", "searchable": True},
            {"name": "domains", "type": "Collection(Edm.String)", "searchable": True, "filterable": True, "facetable": True},
            {
                "name": "sources",
                "type": "Collection(Edm.ComplexType)",
                "fields": [
                    {"name": "source_id", "type": "Edm.String", "filterable": True, "retrievable": True},
                    {"name": "publisher", "type": "Edm.String", "searchable": True, "retrievable": True},
                    {"name": "canonical_url", "type": "Edm.String", "searchable": True, "retrievable": True},
                    {"name": "revision", "type": "Edm.String", "filterable": True, "retrievable": True},
                    {"name": "content_sha256", "type": "Edm.String", "filterable": True, "retrievable": True},
                    {"name": "license", "type": "Edm.String", "searchable": True, "retrievable": True},
                    {"name": "license_status", "type": "Edm.String", "filterable": True, "facetable": True, "retrievable": True},
                    {"name": "permission_status", "type": "Edm.String", "filterable": True, "facetable": True, "retrievable": True},
                ],
            },
            {
                "name": "review",
                "type": "Edm.ComplexType",
                "fields": [
                    {"name": "status", "type": "Edm.String", "filterable": True, "facetable": True},
                    {"name": "reviewer", "type": "Edm.String", "searchable": True},
                    {"name": "reviewed_at", "type": "Edm.DateTimeOffset", "filterable": True, "sortable": True},
                    {"name": "approved_for_cloud", "type": "Edm.Boolean", "filterable": True},
                ],
            },
        ],
        "semantic": {
            "defaultConfiguration": SEMANTIC_CONFIGURATION,
            "configurations": [
                {
                    "name": SEMANTIC_CONFIGURATION,
                    "prioritizedFields": {
                        "titleField": {"fieldName": "title"},
                        "prioritizedContentFields": [
                            {"fieldName": "summary"},
                            {"fieldName": "defensive_guidance"},
                        ],
                        "prioritizedKeywordsFields": [{"fieldName": "domains"}],
                    },
                }
            ],
        },
    }

    indexer = {
        "name": INDEXER_NAME,
        "dataSourceName": DATA_SOURCE_NAME,
        "targetIndexName": INDEX_NAME,
        "parameters": {
            "maxFailedItems": 0,
            "maxFailedItemsPerBatch": 0,
        },
    }

    knowledge_source = {
        "name": KNOWLEDGE_SOURCE_NAME,
        "kind": "searchIndex",
        "description": "Curated, cloud-approved defensive Sui Move knowledge records.",
        "searchIndexParameters": {
            "searchIndexName": INDEX_NAME,
            "semanticConfigurationName": SEMANTIC_CONFIGURATION,
            "searchFields": [
                {"name": "title"},
                {"name": "summary"},
                {"name": "defensive_guidance"},
            ],
            "sourceDataFields": [
                {"name": "id"},
                {"name": "record_id"},
                {"name": "sources/canonical_url"},
            ],
        },
    }

    knowledge_base = {
        "name": KNOWLEDGE_BASE_NAME,
        "description": "Cited, human-approved defensive Sui Move knowledge.",
        "knowledgeSources": [{"name": KNOWLEDGE_SOURCE_NAME}],
        "encryptionKey": None,
    }

    return [
        ("indexes", INDEX_NAME, index),
        ("datasources", DATA_SOURCE_NAME, data_source),
        ("knowledgesources", KNOWLEDGE_SOURCE_NAME, knowledge_source),
        ("knowledgebases", KNOWLEDGE_BASE_NAME, knowledge_base),
        ("indexers", INDEXER_NAME, indexer),
    ]


def provision_search_pipeline(
    endpoint: str,
    cosmos_account_resource_id: str,
    database: str,
    container: str,
) -> list[dict[str, Any]]:
    from azure.identity import AzureCliCredential

    endpoint = validate_search_endpoint(endpoint)
    resources = build_search_resources(cosmos_account_resource_id, database, container)
    credential = AzureCliCredential()
    token = credential.get_token("https://search.azure.com/.default").token
    results = []

    for collection, name, body in resources:
        path = f"/{collection}/{quote(name, safe='')}?{urlencode({'api-version': SEARCH_API_VERSION})}"
        request = Request(
            endpoint + path,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="PUT",
        )
        try:
            with urlopen(request, timeout=30) as response:
                results.append({"resource": name, "status": response.status})
        except HTTPError as error:
            try:
                error_body = json.loads(error.read().decode("utf-8"))
                details = error_body.get("error", {})
                code = details.get("code", "")
                message = details.get("message", "")
            except (UnicodeDecodeError, json.JSONDecodeError):
                code = ""
                message = ""
            suffix = f" {code}: {message}" if code or message else ""
            raise RuntimeError(
                f"Search {collection}/{name} failed with HTTP {error.code}.{suffix}"
            ) from None
        except URLError as error:
            raise RuntimeError(f"Search {collection}/{name} failed ({type(error.reason).__name__}).") from None

    return results
