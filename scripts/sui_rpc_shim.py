#!/usr/bin/env python3
"""
sui_rpc_shim.py - High Performance GraphQL / Local JSON-RPC Shim for Sui Move Framework
Supports Belobog and Movy for Mainnet Checkpoints 339738000 & 341905794.
"""

import json
import os
import sys
import threading
import time
import hashlib
import base64
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

CACHE_PATH = "/mnt/disks/shadow-data/Shadow1/data/sui_rpc_cache.json"
SHM_CACHE_PATH = "/dev/shm/sui_rpc_cache.json"
GRAPHQL_URL = "https://graphql.mainnet.sui.io/graphql"
CHECKPOINT_TARGET = 341905794
CHAIN_IDENTIFIER = "4btiuiMPvEENsttpZC7CZ53DruC3MAgfznDbASZ7DR6S"
CHECKPOINT_DIGEST = "Azuc29M5NjkCgRv23uvgBDDmVjKq6tB9kkxFG2g1rSgz"
PREV_CHECKPOINT_DIGEST = "A77THKAv3ZBVoYybKPhQH9Ti9kHkw9rKSJvBK1MSDTCa"

CACHE = {
    "normalized_modules": {},
    "objects_bcs": {},
    "objects_default": {},
    "checkpoints": {},
    "dynamic_fields": {},
    "latest_checkpoint": str(CHECKPOINT_TARGET)
}

_cache_lock = threading.Lock()

def load_cache():
    for p in [SHM_CACHE_PATH, CACHE_PATH]:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    disk_cache = json.load(f)
                    for k, v in disk_cache.items():
                        if k in CACHE and isinstance(v, dict):
                            CACHE[k].update(v)
                print(f"[SHIM] Loaded cache from {p} ({len(CACHE.get('objects_bcs', {}))} objects)", flush=True)
                break
            except Exception as e:
                print(f"[SHIM] Warning loading {p}: {e}", flush=True)

load_cache()

def save_cache_to_disk():
    try:
        with _cache_lock:
            for p in [SHM_CACHE_PATH, CACHE_PATH]:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(CACHE, f)
    except Exception as e:
        print(f"[SHIM] Error saving cache: {e}", flush=True)

def normalize_addr(addr: str) -> str:
    if not addr:
        return "0x" + "0" * 64
    h = str(addr).strip().lower()
    if h.startswith("0x"):
        h = h[2:]
    return "0x" + h.zfill(64)

def graphql_query(query: str, timeout: int = 10):
    payload = json.dumps({"query": query}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "ShadowSuiRpcShim/2.1"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("data"), data.get("errors")
    except Exception as e:
        return None, str(e)

def query_object_graphql(address: str, version: int = None):
    norm_id = normalize_addr(address)
    ver_clause = f", version: {version}" if version is not None else ""
    q = f"""
    query {{
      object(address: "{norm_id}"{ver_clause}) {{
        version
        digest
        owner {{
          __typename
          ... on AddressOwner {{ address {{ address }} }}
          ... on Shared {{ initialSharedVersion }}
          ... on Immutable {{ __typename }}
        }}
        previousTransaction {{ digest }}
        storageRebate
        asMoveObject {{
          contents {{
            type {{ repr }}
            bcs
          }}
        }}
        asMovePackage {{
          packageBcs
          modules {{
            nodes {{ name }}
          }}
        }}
      }}
    }}
    """
    data, err = graphql_query(q)
    if data and data.get("object"):
        obj = data["object"]
        v = obj.get("version", 1)
        digest = obj.get("digest", "")
        pkg = obj.get("asMovePackage")
        mo = obj.get("asMoveObject")
        owner_raw = obj.get("owner") or {}
        owner_type = owner_raw.get("__typename", "Unknown")

        if owner_type == "Shared":
            owner_val = {"Shared": {"initial_shared_version": owner_raw.get("initialSharedVersion", 1)}}
        elif owner_type == "Immutable":
            owner_val = "Immutable"
        elif owner_type == "AddressOwner":
            addr_val = (owner_raw.get("address") or {}).get("address", norm_id)
            owner_val = {"AddressOwner": addr_val}
        else:
            owner_val = {"AddressOwner": norm_id}

        if pkg:
            entry = {
                "data": {
                    "objectId": norm_id,
                    "version": v,
                    "digest": digest,
                    "type": "package",
                    "owner": owner_val,
                    "previousTransaction": (obj.get("previousTransaction") or {}).get("digest", "11111111111111111111111111111111"),
                    "storageRebate": str(obj.get("storageRebate") or "0"),
                    "bcs": {
                        "dataType": "package",
                        "version": v,
                        "moduleMap": {}
                    }
                }
            }
        elif mo:
            contents = mo.get("contents") or {}
            type_repr = (contents.get("type") or {}).get("repr", "unknown")
            bcs_bytes = contents.get("bcs") or ""
            entry = {
                "data": {
                    "objectId": norm_id,
                    "version": v,
                    "digest": digest,
                    "type": type_repr,
                    "owner": owner_val,
                    "previousTransaction": (obj.get("previousTransaction") or {}).get("digest", "11111111111111111111111111111111"),
                    "storageRebate": str(obj.get("storageRebate") or "0"),
                    "bcs": {
                        "dataType": "moveObject",
                        "type": type_repr,
                        "hasPublicTransfer": True,
                        "version": v,
                        "bcsBytes": bcs_bytes
                    },
                    "content": {
                        "dataType": "moveObject",
                        "type": type_repr,
                        "hasPublicTransfer": True,
                        "fields": {}
                    }
                }
            }
        else:
            entry = {
                "data": {
                    "objectId": norm_id,
                    "version": v,
                    "digest": digest,
                    "type": "unknown",
                    "owner": owner_val,
                    "previousTransaction": (obj.get("previousTransaction") or {}).get("digest", "11111111111111111111111111111111"),
                    "storageRebate": str(obj.get("storageRebate") or "0"),
                    "bcs": {
                        "dataType": "moveObject",
                        "type": "unknown",
                        "hasPublicTransfer": True,
                        "version": v,
                        "bcsBytes": ""
                    }
                }
            }
        return entry
    return None

class RpcHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        content_len = int(self.headers.get('Content-Length', 0))
        post_body = self.rfile.read(content_len)
        try:
            req = json.loads(post_body.decode('utf-8'))
            req_id = req.get('id', 1)
            method = req.get('method', '')
            params = req.get('params', [])
        except Exception:
            req_id = 1
            method = ''
            params = []

        if method == 'rpc.discover':
            res = {
                'jsonrpc': '2.0',
                'result': {
                    'info': {'title': 'Sui JSON-RPC (GraphQL Shim)', 'version': '1.30.0'},
                    'methods': [
                        {'name': 'sui_getObject'},
                        {'name': 'sui_multiGetObjects'},
                        {'name': 'sui_getNormalizedMoveModulesByPackage'},
                        {'name': 'sui_tryGetPastObject'},
                        {'name': 'sui_getTransactionBlock'},
                        {'name': 'suix_queryTransactionBlocks'},
                        {'name': 'suix_queryEvents'},
                        {'name': 'suix_getReferenceGasPrice'},
                        {'name': 'sui_getLatestCheckpointSequenceNumber'},
                        {'name': 'sui_getCheckpoint'},
                        {'name': 'sui_getChainIdentifier'},
                        {'name': 'suix_getDynamicFields'}
                    ]
                },
                'id': req_id
            }

        elif method == 'sui_getChainIdentifier':
            res = {'jsonrpc': '2.0', 'result': CHAIN_IDENTIFIER, 'id': req_id}

        elif method == 'suix_getReferenceGasPrice':
            res = {'jsonrpc': '2.0', 'result': '1000', 'id': req_id}

        elif method == 'sui_getLatestCheckpointSequenceNumber':
            res = {'jsonrpc': '2.0', 'result': str(CHECKPOINT_TARGET), 'id': req_id}

        elif method == 'sui_getCheckpoint':
            ckpt_id = str(params[0]) if len(params) > 0 and params[0] is not None else str(CHECKPOINT_TARGET)
            if ckpt_id in CACHE.get("checkpoints", {}):
                res = {'jsonrpc': '2.0', 'result': CACHE["checkpoints"][ckpt_id], 'id': req_id}
            else:
                dummy_ckpt = {
                    "epoch": "1302",
                    "sequenceNumber": ckpt_id,
                    "digest": CHECKPOINT_DIGEST,
                    "networkTotalTransactions": "6397941423",
                    "previousDigest": PREV_CHECKPOINT_DIGEST,
                    "epochRollingGasCostSummary": {
                        "computationCost": "2450154679371",
                        "storageCost": "124127401226800",
                        "storageRebate": "124152712813514",
                        "nonRefundableStorageFee": "12416576486"
                    },
                    "endOfEpochData": {
                        "nextEpochProtocolVersion": "60",
                        "nextEpochCommittee": [],
                        "epochCommitments": []
                    }
                }
                res = {'jsonrpc': '2.0', 'result': dummy_ckpt, 'id': req_id}

        elif method == 'sui_getObject':
            raw_id = params[0] if len(params) > 0 else "0x0"
            opts = params[1] if len(params) > 1 and isinstance(params[1], dict) else {}
            norm_id = normalize_addr(raw_id)
            want_bcs = opts.get("showBcs", True)
            bucket = CACHE.get("objects_bcs" if want_bcs else "objects_default", {})
            
            if norm_id in bucket and bucket[norm_id] is not None:
                res = {'jsonrpc': '2.0', 'result': bucket[norm_id], 'id': req_id}
            elif norm_id in CACHE.get("objects_bcs", {}) and CACHE["objects_bcs"][norm_id] is not None:
                res = {'jsonrpc': '2.0', 'result': CACHE["objects_bcs"][norm_id], 'id': req_id}
            else:
                fetched = query_object_graphql(norm_id)
                if fetched:
                    CACHE.setdefault("objects_bcs", {})[norm_id] = fetched
                    CACHE.setdefault("objects_default", {})[norm_id] = fetched
                    res = {'jsonrpc': '2.0', 'result': fetched, 'id': req_id}
                    save_cache_to_disk()
                else:
                    res = {'jsonrpc': '2.0', 'result': {'data': None, 'error': {'code': 'notExists', 'object_id': norm_id}}, 'id': req_id}

        elif method == 'sui_multiGetObjects':
            obj_ids = params[0] if len(params) > 0 else []
            opts = params[1] if len(params) > 1 and isinstance(params[1], dict) else {}
            items = []
            need_save = False
            for oid in obj_ids:
                norm_id = normalize_addr(oid)
                bucket = CACHE.get("objects_bcs" if opts.get("showBcs", True) else "objects_default", {})
                if norm_id in bucket and bucket[norm_id] is not None:
                    items.append(bucket[norm_id])
                elif norm_id in CACHE.get("objects_bcs", {}) and CACHE["objects_bcs"][norm_id] is not None:
                    items.append(CACHE["objects_bcs"][norm_id])
                else:
                    fetched = query_object_graphql(norm_id)
                    if fetched:
                        CACHE.setdefault("objects_bcs", {})[norm_id] = fetched
                        CACHE.setdefault("objects_default", {})[norm_id] = fetched
                        items.append(fetched)
                        need_save = True
                    else:
                        items.append({'data': None, 'error': {'code': 'notExists', 'object_id': norm_id}})
            if need_save:
                save_cache_to_disk()
            res = {'jsonrpc': '2.0', 'result': items, 'id': req_id}

        elif method == 'suix_getDynamicFields':
            parent_id = params[0] if len(params) > 0 else "0x0"
            norm_id = normalize_addr(parent_id)
            fields = CACHE.get("dynamic_fields", {}).get(norm_id, [])
            res = {
                'jsonrpc': '2.0',
                'result': {
                    'data': fields,
                    'nextCursor': None,
                    'hasNextPage': False
                },
                'id': req_id
            }

        elif method == 'sui_getNormalizedMoveModulesByPackage':
            raw_id = params[0] if len(params) > 0 else "0x0"
            norm_id = normalize_addr(raw_id)
            if norm_id in CACHE.get("normalized_modules", {}) and CACHE["normalized_modules"][norm_id] is not None:
                res = {'jsonrpc': '2.0', 'result': CACHE["normalized_modules"][norm_id], 'id': req_id}
            else:
                res = {'jsonrpc': '2.0', 'result': {}, 'id': req_id}

        elif method in ('suix_queryTransactionBlocks', 'suix_getOwnedObjects', 'suix_getCoins', 'suix_getAllCoins', 'suix_queryEvents'):
            res = {
                'jsonrpc': '2.0',
                'result': {
                    'data': [],
                    'nextCursor': None,
                    'hasNextPage': False
                },
                'id': req_id
            }

        else:
            res = {'jsonrpc': '2.0', 'result': None, 'id': req_id}

        body = json.dumps(res).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def run_server(port=9000):
    server = ThreadingHTTPServer(('0.0.0.0', port), RpcHandler)
    print(f"[SHIM] Starting Sui JSON-RPC Shim on 0.0.0.0:{port}...", flush=True)
    server.serve_forever()

if __name__ == '__main__':
    run_server(9000)
