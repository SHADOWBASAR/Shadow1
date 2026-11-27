"""Write one progress document per CI run to Cosmos DB (agent-memory/progress) and compare with the previous run."""
import datetime
import os
import sys

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential

PROJECT = "shadow1"


def main() -> int:
    endpoint = os.environ.get("COSMOS_ENDPOINT")
    if not endpoint:
        print("COSMOS_ENDPOINT not set; skipping report")
        return 0
    client = CosmosClient(endpoint, credential=DefaultAzureCredential())
    container = client.get_database_client("agent-memory").get_container_client("progress")

    result = os.environ.get("BUILD_RESULT", "unknown")
    run_id = os.environ.get("BUILD_ID_NUM", "local")
    previous = list(
        container.query_items(
            "SELECT TOP 1 c.result, c.commit FROM c WHERE c.project = @p ORDER BY c.timestamp DESC",
            parameters=[{"name": "@p", "value": PROJECT}],
            partition_key=PROJECT,
        )
    )
    previous_result = previous[0]["result"] if previous else None
    doc = {
        "id": f"run-{run_id}",
        "project": PROJECT,
        "commit": os.environ.get("BUILD_COMMIT", ""),
        "result": result,
        "previousResult": previous_result,
        "regression": previous_result in ("Succeeded", "succeeded") and result not in ("Succeeded", "succeeded"),
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    container.upsert_item(doc)
    print(f"progress written: {doc['id']} regression={doc['regression']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
