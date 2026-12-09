import urllib.request
import json
import ssl

ctx = ssl.create_default_context()
gql_url = "https://graphql.mainnet.sui.io/graphql"

query = """
query {
  deepbook: package(address: "0xdee9") {
    version
    modules {
      nodes {
        name
        functions {
          nodes {
            name
            visibility
            isEntry
          }
        }
      }
    }
  }
}
"""

req = urllib.request.Request(
    gql_url,
    data=json.dumps({"query": query}).encode("utf-8"),
    headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
)
with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
    data = json.loads(r.read().decode("utf-8"))
    nodes = data.get("data", {}).get("deepbook", {}).get("modules", {}).get("nodes", [])
    print(f"DeepBook modules count: {len(nodes)}")
    for n in nodes[:5]:
        fn_names = [f["name"] for f in n.get("functions", {}).get("nodes", [])]
        print(f"  Module {n['name']}: {len(fn_names)} functions -> {fn_names[:3]}")
