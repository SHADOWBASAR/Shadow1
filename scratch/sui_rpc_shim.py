import json
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler

class RpcHandler(BaseHTTPRequestHandler):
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

        with open('/tmp/shim_requests.log', 'a') as f:
            f.write(f"METHOD: {method} PARAMS: {params}\n")

        if method == 'sui_getChainIdentifier':
            res = {'jsonrpc': '2.0', 'result': 'db994e52', 'id': req_id}
        elif method == 'rpc.discover':
            res = {
                'jsonrpc': '2.0',
                'result': {
                    'info': {'title': 'Sui JSON-RPC', 'version': '1.82.0'},
                    'methods': [
                        {'name': 'sui_getChainIdentifier'},
                        {'name': 'sui_getLatestCheckpointSequenceNumber'},
                        {'name': 'sui_getCheckpoint'},
                        {'name': 'sui_getObject'},
                        {'name': 'sui_getNormalizedMoveModulesByPackage'},
                        {'name': 'sui_multiGetObjects'},
                        {'name': 'sui_tryGetPastObject'}
                    ]
                },
                'id': req_id
            }
        elif method == 'sui_getLatestCheckpointSequenceNumber':
            res = {'jsonrpc': '2.0', 'result': '1000', 'id': req_id}
        elif method == 'sui_getObject':
            obj_id = params[0] if len(params) > 0 else "0x0"
            res = {
                'jsonrpc': '2.0',
                'result': {
                    'error': {'notExists': {'object_id': obj_id}}
                },
                'id': req_id
            }
        elif method == 'sui_multiGetObjects':
            obj_ids = params[0] if len(params) > 0 else []
            items = [{'error': {'notExists': {'object_id': oid}}} for oid in obj_ids]
            res = {
                'jsonrpc': '2.0',
                'result': items,
                'id': req_id
            }
        elif method == 'sui_getNormalizedMoveModulesByPackage':
            res = {'jsonrpc': '2.0', 'result': {}, 'id': req_id}
        else:
            res = {'jsonrpc': '2.0', 'result': None, 'id': req_id}

        body = json.dumps(res).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass

if __name__ == '__main__':
    server = HTTPServer(('127.0.0.1', 9001), RpcHandler)
    server.serve_forever()
