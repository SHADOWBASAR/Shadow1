import urllib.request
import json

payload = json.dumps({
    "jsonrpc": "2.0",
    "id": 1,
    "method": "sui_getObject",
    "params": ["0xa029a1b15277876a3e214d021c17ee10787d5598696ee247657d47fc9ec05a76", {"showBcs": True, "showContent": True}]
}).encode()

rpcs = [
    "https://fullnode.mainnet.sui.io:443",
    "https://mainnet.suiet.app",
    "https://sui-mainnet-rpc.blockvision.org",
    "https://mainnet-rpc.sui.chainbase.online",
]

for url in rpcs:
    try:
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            res = data.get("result", {})
            print(url, "-> data:", res.get("data") is not None, "error:", res.get("error"))
    except Exception as e:
        print(url, "-> EXCEPTION:", e)

