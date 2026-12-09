import urllib.request
import json
import ssl

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

endpoints = [
    "https://sui-mainnet-rpc.allthatnode.com",
    "https://mainnet.sui.rpcpool.com",
    "https://sui-rpc.mainnet.stakely.io",
    "https://sui.rpc.subquery.network/public",
    "https://fullnode.mainnet.sui.io",
    "https://sui-mainnet.nodereal.io/rpc/v1/public"
]

payload = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "sui_getObject",
    "params": ["0x6", {"showType": True, "showContent": True}]
}
body = json.dumps(payload).encode("utf-8")

for ep in endpoints:
    req = urllib.request.Request(
        ep,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
            res = json.loads(r.read().decode("utf-8"))
            if "result" in res:
                print(f"[WORKING JSON-RPC] {ep} -> Object 0x6 type: {res['result'].get('data', {}).get('type')}")
            else:
                print(f"[ERR] {ep} -> {res.get('error')}")
    except Exception as e:
        print(f"[FAIL] {ep} -> {e}")
