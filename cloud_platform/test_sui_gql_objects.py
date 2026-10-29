import urllib.request
import json
import ssl

ctx = ssl.create_default_context()
gql_url = "https://graphql.mainnet.sui.io/graphql"

query = """
query {
  clock: object(address: "0x6") {
    version
    asMoveObject {
      contents {
        type {
          repr
        }
      }
    }
  }
  navi_storage: object(address: "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe") {
    version
    asMoveObject {
      contents {
        type {
          repr
        }
      }
    }
  }
  cetus_config: object(address: "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f") {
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
    headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
)
with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
    print(r.read().decode("utf-8"))
