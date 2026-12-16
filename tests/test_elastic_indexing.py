"""Tests for safe allowlisted Elastic index publishing."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.indexing import publish_elastic_index as elastic


class ElasticIndexingTests(unittest.TestCase):
    def test_build_documents_indexes_allowlisted_sources_and_redacts_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src" / "module.py"
            source.parent.mkdir()
            secret_value = "sample" + "-value12345"
            content = f'api_key = "{secret_value}"\ndef find_symbol():\n    return 1\n'
            source.write_text(content, encoding="utf-8")
            env_file = root / ".env"
            env_file.write_text("TOKEN=do-not-index\n", encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "missing_include_dirs": [],
                        "files": [
                            {
                                "path": "src/module.py",
                                "bytes": len(content.encode()),
                                "sha256": hashlib.sha256(content.encode()).hexdigest(),
                            },
                            {
                                "path": ".env",
                                "bytes": env_file.stat().st_size,
                                "sha256": hashlib.sha256(env_file.read_bytes()).hexdigest(),
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            documents, skipped = elastic.build_documents(root, manifest, commit="abc123")
            self.assertEqual(len(documents), 1)
            self.assertEqual(skipped, 1)
            self.assertIn("[REDACTED]", documents[0]["content"])
            self.assertNotIn(secret_value, documents[0]["content"])

    def test_manifest_digest_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src.py"
            source.write_text("print('changed')", encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "missing_include_dirs": [],
                        "files": [{"path": "src.py", "bytes": 1, "sha256": "0" * 64}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "changed after manifest"):
                elastic.build_documents(root, manifest, commit="abc123")

    def test_path_escape_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "missing_include_dirs": [],
                        "files": [{"path": "../outside.py", "bytes": 1, "sha256": "0" * 64}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "unsafe path"):
                elastic.build_documents(root, manifest, commit="abc123")

    def test_endpoint_and_api_key_validation(self):
        with self.assertRaisesRegex(ValueError, "HTTPS endpoint"):
            elastic._config(
                environ={
                    "ELASTICSEARCH_URL": "http://localhost:9200",
                    "ELASTICSEARCH_INDEX": "shadow1",
                    "ELASTICSEARCH_WRITE_API_KEY": "key",
                }
            )
        with self.assertRaisesRegex(ValueError, "ELASTICSEARCH_READ_API_KEY"):
            elastic._config(
                read_only=True,
                environ={
                    "ELASTICSEARCH_URL": "https://search.example.test",
                    "ELASTICSEARCH_INDEX": "shadow1",
                },
            )

    def test_bulk_publisher_creates_index_and_indexes_documents(self):
        calls = []

        def fake_request(method, url, api_key, **kwargs):
            calls.append((method, url, kwargs))
            if method == "HEAD":
                return 404, b""
            if method == "POST":
                if "/_bulk?" in url:
                    return 200, json.dumps({"errors": False}).encode()
                return 200, json.dumps({"updated": 1, "failures": []}).encode()
            return 200, b"{}"

        with patch.object(elastic, "_request", side_effect=fake_request):
            count = elastic.publish_documents(
                [{"path": "src/a.py", "content": "def a(): pass", "commit": "abc123", "current": False}],
                endpoint="https://search.example.test",
                index="shadow1",
                api_key="write-key",
            )
        self.assertEqual(count, 1)
        self.assertEqual([call[0] for call in calls], ["HEAD", "PUT", "POST", "POST", "POST"])
        bulk_payload = calls[3][2]["body"].decode()
        self.assertIn('"current":false', bulk_payload)
        activation = json.loads(calls[4][2]["body"])
        self.assertEqual(activation["query"]["term"]["commit"], "abc123")

    def test_search_is_read_only_bounded_and_limited_to_current_commit(self):
        response = {
            "hits": {
                "hits": [
                    {
                        "_source": {"path": "src/a.rs", "language": "rs", "commit": "abc123"},
                        "highlight": {"content": ["fn verify() {}"]},
                    }
                ]
            }
        }
        with patch.dict(
            "os.environ",
            {
                "ELASTICSEARCH_URL": "https://search.example.test",
                "ELASTICSEARCH_INDEX": "shadow1",
                "ELASTICSEARCH_READ_API_KEY": "read-key",
            },
            clear=False,
        ), patch.object(elastic, "_request", return_value=(200, json.dumps(response).encode())) as request:
            result = elastic.search_index("verify", 50)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["results"][0]["path"], "src/a.rs")
        query = json.loads(request.call_args.kwargs["body"])
        self.assertEqual(query["size"], 10)
        self.assertEqual(query["query"]["bool"]["filter"], [{"term": {"current": True}}])
        self.assertEqual(request.call_args.args[0], "POST")


if __name__ == "__main__":
    unittest.main()
