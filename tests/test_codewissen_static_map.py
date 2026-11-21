"""Isolated static Codewissen mapping fixtures; never open a production DB."""
import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.indexing.codewissen_static_map import CodewissenSqliteProjectionStore, InvalidCodewissen, map_codewissen


class CodewissenStaticMapTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Path(self.temp.name)
        self.modules = self.store / "canonical_module_nodes_bulk.jsonl"
        self.functions = self.store / "canonical_function_nodes_bulk.jsonl"
        self.modules.write_text(json.dumps({"node_id": "MOD1", "package_id": "pkg", "module_name": "bank"}) + "\n", encoding="utf-8")
        self.functions.write_text(json.dumps({"node_id": "FN1", "module_id": "MOD1", "function_name": "withdraw"}) + "\n", encoding="utf-8")

    def test_explicit_edge_and_digest_bound_repeat(self):
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.modules, self.functions)}
        first = map_codewissen(self.store, expected_sha256=hashes)
        self.assertEqual(first, map_codewissen(self.store, expected_sha256=hashes))
        self.assertEqual(first["edges"], [{"module_id": "MOD1", "function_id": "FN1", "relation": "module_contains_function"}])
        self.assertNotIn("writes_shared", str(first))
        self.assertNotIn("is_verified", str(first))

    def test_dangling_module_fails_closed(self):
        self.functions.write_text('{"node_id":"FN1","module_id":"MISSING","function_name":"x"}\n', encoding="utf-8")
        with self.assertRaisesRegex(InvalidCodewissen, "dangling"):
            map_codewissen(self.store)

    def test_digest_mismatch_fails_closed(self):
        with self.assertRaisesRegex(InvalidCodewissen, "digest mismatch"):
            map_codewissen(self.store, expected_sha256={})

    def test_duplicate_ids_fail_closed(self):
        with self.functions.open("a", encoding="utf-8") as out:
            out.write(self.functions.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(InvalidCodewissen, "duplicate function"):
            map_codewissen(self.store)

    def test_invalid_json_and_oversized_input_fail_closed(self):
        self.functions.write_text("{bad}\n", encoding="utf-8")
        with self.assertRaisesRegex(InvalidCodewissen, "invalid JSON"):
            map_codewissen(self.store)
        with self.assertRaisesRegex(InvalidCodewissen, "oversized"):
            map_codewissen(self.store, max_input_bytes=1)

    def test_whitespace_padded_identifiers_do_not_create_dangling_false_negative(self):
        self.modules.write_text(json.dumps({"node_id": " MOD1 ", "package_id": "pkg", "module_name": "bank"}) + "\n", encoding="utf-8")
        self.functions.write_text(json.dumps({"node_id": " FN1 ", "module_id": " MOD1 ", "function_name": " withdraw "}) + "\n", encoding="utf-8")
        result = map_codewissen(self.store)
        self.assertEqual(result["modules"][0]["node_id"], "MOD1")
        self.assertEqual(result["functions"][0]["node_id"], "FN1")
        self.assertEqual(result["functions"][0]["function_name"], "withdraw")
        self.assertEqual(result["edges"][0]["module_id"], "MOD1")

    def test_symlinked_input_is_rejected(self):
        outside = self.store.parent / "outside-functions.jsonl"
        outside.write_text(json.dumps({"node_id": "FN2", "module_id": "MOD1", "function_name": "deposit"}) + "\n", encoding="utf-8")
        self.functions.unlink()
        try:
            self.functions.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable")
        with self.assertRaisesRegex(InvalidCodewissen, "unsafe"):
            map_codewissen(self.store)

    def test_sqlite_scratch_ingest_readback_and_retry_are_idempotent(self):
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.modules, self.functions)}
        projection = map_codewissen(self.store, expected_sha256=hashes)
        scratch_db = self.store / "projection.sqlite"
        adapter = CodewissenSqliteProjectionStore(scratch_db)
        counts = adapter.ingest(projection, source_revision="fixture-rev-1")
        self.assertEqual(counts, {"nodes": 2, "edges": 1})
        self.assertEqual(adapter.ingest(projection, source_revision="fixture-rev-1"), counts)
        readback = adapter.readback(source_revision="fixture-rev-1", source_sha256=hashes)
        self.assertEqual(len(readback["nodes"]), 2)
        self.assertEqual(readback["edges"], projection["edges"])
        self.assertTrue(all(n["payload"]["node_id"] in {"MOD1", "FN1"} for n in readback["nodes"]))
        wrong_hashes = dict(hashes)
        wrong_hashes["canonical_module_nodes_bulk.jsonl"] = "0" * 64
        with self.assertRaisesRegex(InvalidCodewissen, "readback count mismatch"):
            adapter.readback(source_revision="fixture-rev-1", source_sha256=wrong_hashes)

    def test_sqlite_readback_normalizes_revision_like_ingest(self):
        projection = map_codewissen(self.store)
        adapter = CodewissenSqliteProjectionStore(self.store / "projection.sqlite")
        adapter.ingest(projection, source_revision=" rev-a ")
        result = adapter.readback(source_revision=" rev-a ", source_sha256=projection["source_sha256"])
        self.assertEqual(result["source_revision"], "rev-a")
        self.assertEqual(len(result["nodes"]), 2)

    def test_sqlite_imports_are_isolated_by_revision(self):
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.modules, self.functions)}
        projection = map_codewissen(self.store, expected_sha256=hashes)
        adapter = CodewissenSqliteProjectionStore(self.store / "projection.sqlite")
        adapter.ingest(projection, source_revision="revision-a")
        changed = json.loads(self.functions.read_text(encoding="utf-8"))
        changed["function_name"] = "deposit"
        self.functions.write_text(json.dumps(changed) + "\n", encoding="utf-8")
        next_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.modules, self.functions)}
        next_projection = map_codewissen(self.store, expected_sha256=next_hashes)
        adapter.ingest(next_projection, source_revision="revision-b")
        old_nodes = {node["node_id"]: node["payload"] for node in adapter.readback(source_revision="revision-a", source_sha256=hashes)["nodes"]}
        new_nodes = {node["node_id"]: node["payload"] for node in adapter.readback(source_revision="revision-b", source_sha256=next_hashes)["nodes"]}
        self.assertEqual(old_nodes["FN1"]["function_name"], "withdraw")
        self.assertEqual(new_nodes["FN1"]["function_name"], "deposit")

    def test_sqlite_caller_asserted_hashes_do_not_verify_payload(self):
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.modules, self.functions)}
        projection = map_codewissen(self.store, expected_sha256=hashes)
        projection["modules"][0]["module_name"] = "forged"
        adapter = CodewissenSqliteProjectionStore(self.store / "projection.sqlite")
        counts = adapter.ingest(projection, source_revision="fixture-rev-1")
        self.assertEqual(counts, {"nodes": 2, "edges": 1})
        nodes = {node["node_id"]: node["payload"] for node in adapter.readback(source_revision="fixture-rev-1", source_sha256=hashes)["nodes"]}
        self.assertEqual(nodes["MOD1"]["module_name"], "forged")

    def test_sqlite_unknown_revision_readback_fails_closed(self):
        projection = map_codewissen(self.store)
        adapter = CodewissenSqliteProjectionStore(self.store / "projection.sqlite")
        adapter.ingest(projection, source_revision="known-revision")
        with self.assertRaisesRegex(InvalidCodewissen, "readback count mismatch"):
            adapter.readback(source_revision="unknown-revision", source_sha256=projection["source_sha256"])
        self.assertEqual(len(adapter.readback(source_revision="known-revision", source_sha256=projection["source_sha256"])["nodes"]), 2)


if __name__ == "__main__":
    unittest.main()
