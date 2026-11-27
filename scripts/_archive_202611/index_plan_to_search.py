"""Build the Azure AI Search index `shadow-plan` from Cosmos `plan_chunks`.

Cosmos stays the source of truth; the index is derived and can be rebuilt at any time.
Auth: Entra ID via Azure CLI credential for Cosmos, Search and the Foundry embedding call.
Requires: Cosmos Data Contributor, Search Service/Index Data Contributor,
and access to the text-embedding-3-small deployment.
"""
import hashlib
import json
import sys
import time
import requests
from azure.cosmos import CosmosClient
from azure.identity import AzureCliCredential

COSMOS = "https://shadow-memory-cosmos.documents.azure.com:443/"
SEARCH = "https://shadow-memory-search.search.windows.net"
OPENAI = "https://shadow1-resource.openai.azure.com"
EMBED_DEPLOYMENT = "text-embedding-3-small"
INDEX = "shadow-plan"
PASSAGE_CHARS = 5000
DIMENSIONS = 1536

cred = AzureCliCredential()


def token(scope: str) -> dict:
    return {"Authorization": f"Bearer {cred.get_token(scope).token}"}


def passages(text: str):
    part, size = [], 0
    for para in text.split("\n\n"):
        while len(para) > PASSAGE_CHARS:
            if part:
                yield "\n\n".join(part)
                part, size = [], 0
            yield para[:PASSAGE_CHARS]
            para = para[PASSAGE_CHARS:]
        if size + len(para) > PASSAGE_CHARS and part:
            yield "\n\n".join(part)
            part, size = [], 0
        part.append(para)
        size += len(para) + 2
    if part:
        yield "\n\n".join(part)


def embed(texts):
    out = []
    for i in range(0, len(texts), 8):
        while True:
            r = requests.post(
                f"{OPENAI}/openai/deployments/{EMBED_DEPLOYMENT}/embeddings?api-version=2024-10-21",
                headers={**token("https://cognitiveservices.azure.com/.default"), "Content-Type": "application/json"},
                json={"input": texts[i : i + 8]},
                timeout=120,
            )
            if r.status_code != 429:
                break
            time.sleep(min(int(r.headers.get("Retry-After", "20")), 60))
        r.raise_for_status()
        out.extend(d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"]))
    return out


def ensure_index():
    schema = {
        "name": INDEX,
        "fields": [
            {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
            {"name": "chunkId", "type": "Edm.String", "filterable": True},
            {"name": "title", "type": "Edm.String", "searchable": True, "retrievable": True},
            {"name": "source", "type": "Edm.String", "filterable": True, "retrievable": True},
            {"name": "content", "type": "Edm.String", "searchable": True, "retrievable": True},
            {"name": "contentHash", "type": "Edm.String", "filterable": True},
            {
                "name": "contentVector",
                "type": "Collection(Edm.Single)",
                "searchable": True,
                "retrievable": False,
                "dimensions": DIMENSIONS,
                "vectorSearchProfile": "hnsw-profile",
            },
        ],
        "vectorSearch": {
            "algorithms": [{"name": "hnsw", "kind": "hnsw"}],
            "profiles": [{"name": "hnsw-profile", "algorithm": "hnsw"}],
        },
    }
    r = requests.put(
        f"{SEARCH}/indexes/{INDEX}?api-version=2024-07-01",
        headers={**token("https://search.azure.com/.default"), "Content-Type": "application/json"},
        json=schema,
        timeout=60,
    )
    r.raise_for_status()


def main() -> int:
    container = (
        CosmosClient(COSMOS, credential=cred).get_database_client("agent-memory").get_container_client("plan_chunks")
    )
    chunks = list(container.query_items("SELECT * FROM c", partition_key="shadow"))
    docs = []
    for c in sorted(chunks, key=lambda c: c["index"]):
        for n, p in enumerate(passages(c["content"])):
            docs.append(
                {
                    "id": hashlib.sha1(f"{c['id']}|{n}".encode()).hexdigest(),
                    "chunkId": c["id"],
                    "title": c["title"],
                    "source": c["source"],
                    "content": p,
                    "contentHash": hashlib.sha256(p.encode()).hexdigest(),
                }
            )
    ensure_index()
    for doc, vec in zip(docs, embed([d["content"] for d in docs])):
        doc["contentVector"] = vec
        doc["@search.action"] = "mergeOrUpload"
    for i in range(0, len(docs), 25):
        r = requests.post(
            f"{SEARCH}/indexes/{INDEX}/docs/index?api-version=2024-07-01",
            headers={**token("https://search.azure.com/.default"), "Content-Type": "application/json"},
            data=json.dumps({"value": docs[i : i + 25]}),
            timeout=120,
        )
        r.raise_for_status()
    print(json.dumps({"chunks": len(chunks), "passages": len(docs)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
