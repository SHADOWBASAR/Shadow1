"""Publish and query the reviewed SHADOW development search pilot."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ".agents/skills/shadow-framework-regression/SKILL.md"
INDEX = "shadow-development-pilot"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(path, payload, media_type="application/json"):
    endpoint = os.environ.get("ELASTICSEARCH_URL", "").rstrip("/")
    key = os.environ.get("ELASTIC_API_KEY", "")
    url = urlsplit(endpoint)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise ValueError("Set ELASTICSEARCH_URL to the HTTPS origin of the Elastic deployment.")
    if not key:
        raise ValueError("Set ELASTIC_API_KEY using the runner's secret environment.")
    req = Request(endpoint + path, data=payload, method="POST",
                  headers={"Authorization": "ApiKey " + key, "Content-Type": media_type})
    try:
        with build_opener(NoRedirect()).open(req, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        raise ValueError(f"Elasticsearch returned HTTP {error.code} for {path}.") from error
    except URLError as error:
        raise ValueError("Could not reach the Elasticsearch origin over HTTPS.") from error


def bulk_document():
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    data = subprocess.check_output(["git", "show", f"{commit}:{SOURCE}"], cwd=ROOT)
    document = {"title": "SHADOW framework regression", "path": SOURCE, "commit": commit,
                "sha256": hashlib.sha256(data).hexdigest(), "content": data.decode("utf-8-sig")}
    action = {"index": {"_index": INDEX, "_id": hashlib.sha256(SOURCE.encode()).hexdigest()}}
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in (action, document)).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export")
    export.add_argument("output", type=Path)
    commands.add_parser("publish")
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--verify-publication", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "export":
            args.output.write_bytes(bulk_document())
        elif args.command == "publish":
            result = request("/_bulk?refresh=wait_for", bulk_document(), "application/x-ndjson")
            items = result.get("items", [])
            if result.get("errors") is not False or len(items) != 1:
                raise ValueError("Elastic did not confirm the document. Check index write permissions and mappings.")
            print("Published one reviewed document.")
        else:
            body = {"size": 5, "_source": ["title", "path", "commit", "sha256"],
                    "query": {"multi_match": {"query": args.query, "fields": ["title^3", "content", "path"]}}}
            result = request(f"/{INDEX}/_search", json.dumps(body).encode())
            hits = [hit["_source"] for hit in result["hits"]["hits"]]
            if args.verify_publication:
                expected = json.loads(bulk_document().splitlines()[1])
                identity = ("path", "commit", "sha256")
                if not any(all(hit.get(key) == expected[key] for key in identity) for hit in hits):
                    raise ValueError("Search did not return the document from the checked-out revision.")
            print(json.dumps(hits, ensure_ascii=False, indent=2))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    main()
