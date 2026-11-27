import urllib.request
import json
import ssl

ctx = ssl.create_default_context()

gql_url = "https://graphql.mainnet.sui.io/graphql"
query = """
query {
  chainIdentifier
  epoch {
    epochId
  }
}
"""
req = urllib.request.Request(
    gql_url,
    data=json.dumps({"query": query}).encode("utf-8"),
    headers={
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    }
)
try:
    with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
        print("Sui GraphQL Success:", r.read().decode("utf-8"))
except Exception as e:
    print("Sui GraphQL Error:", e)
