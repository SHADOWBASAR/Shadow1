"""Chunk docs/00-MASTER-ARCHITECTURE-PLAN.md by heading and upsert into Cosmos `plan_chunks`.

Idempotent: chunk id = sha1(source|index|title); unchanged content hash is skipped.
Auth: Entra ID via Azure CLI credential (account keys are disabled); needs the Cosmos
DB Built-in Data Contributor data-plane role on the account.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from azure.cosmos import CosmosClient
from azure.identity import AzureCliCredential

ACCOUNT = "shadow-memory-cosmos"
RESOURCE_GROUP = "shadow"
DATABASE = "agent-memory"
CONTAINER = "plan_chunks"
PROJECT = "shadow"
MAX_CHARS = 30000
SOURCE = Path(__file__).resolve().parents[1] / "docs" / "00-MASTER-ARCHITECTURE-PLAN.md"
AZ = shutil.which("az") or "az"


def az(*args: str) -> str:
    return subprocess.run([AZ, *args], capture_output=True, text=True, check=True).stdout.strip()


def chunk(text: str):
    sections = re.split(r"(?m)^(?=## )", text)
    for section in sections:
        if not section.strip():
            continue
        title = section.splitlines()[0].lstrip("# ").strip() or "preamble"
        if len(section) <= MAX_CHARS:
            yield title, section
            continue
        part, size, n = [], 0, 1
        for para in section.split("\n\n"):
            if size + len(para) > MAX_CHARS and part:
                yield f"{title} (part {n})", "\n\n".join(part)
                part, size, n = [], 0, n + 1
            part.append(para)
            size += len(para) + 2
        if part:
            yield f"{title} (part {n})", "\n\n".join(part)


def main() -> int:
    text = SOURCE.read_text(encoding="utf-8")
    master_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    endpoint = json.loads(az("cosmosdb", "show", "-g", RESOURCE_GROUP, "-n", ACCOUNT, "-o", "json"))["documentEndpoint"]
    container = CosmosClient(endpoint, credential=AzureCliCredential()).get_database_client(DATABASE).get_container_client(CONTAINER)

    existing = {
        d["id"]: d["contentHash"]
        for d in container.query_items(
            "SELECT c.id, c.contentHash FROM c", partition_key=PROJECT
        )
    }
    written = skipped = 0
    now = datetime.now(timezone.utc).isoformat()
    for index, (title, body) in enumerate(chunk(text)):
        chunk_id = hashlib.sha1(f"{SOURCE.name}|{index}|{title}".encode("utf-8")).hexdigest()
        content_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if existing.get(chunk_id) == content_hash:
            skipped += 1
            continue
        container.upsert_item(
            {
                "id": chunk_id,
                "project": PROJECT,
                "source": f"docs/{SOURCE.name}",
                "sourceSha256": master_hash,
                "index": index,
                "title": title,
                "contentHash": content_hash,
                "chars": len(body),
                "content": body,
                "ingestedAt": now,
            }
        )
        written += 1
    print(json.dumps({"written": written, "skipped": skipped, "masterSha256": master_hash[:12]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
