import urllib.request
import json

gql_url = "https://sui-mainnet.mystenlabs.com/graphql"
query = """
query {
  object(address: "0x6") {
    version
    asMoveObject {
      contents {
        type {
          repr
        }
      }
    }
  }
}
"""
req = urllib.request.Request(
    gql_url,
    data=json.dumps({"query": query}).encode("utf-8"),
    headers={"Content-Type": "application/json", "User-Agent": "Shadow-Harvester/1.0"}
)
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        print("Sui GraphQL Success:", r.read().decode("utf-8"))
except Exception as e:
    print("Sui GraphQL Error:", e)
