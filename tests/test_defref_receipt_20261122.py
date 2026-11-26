"""DEFREF-P: isolated reference receipt tests, not a production backend adapter.

All reports below are synthetic Python dictionaries. No DB, network, filesystem,
Jetson, PC or VM backend is opened. A historical topology reference is
`docs/17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md`
(2026-10-30, lines 143-157): PC Neo4j and Jetson Rust supervisor/kuzu_db
were distinct hosts. The later read-only Jetson backup observation is
`docs/00-AGENT-COMMUNICATION.md` (2026-11-18, lines 1188-1193): its Tier-1
Kuzu was NOT VM Kuzu L2. Neither is proof of current replication/readback.
"""

import copy
import unittest


REQUIRED = ("host", "store", "revision")


def defref_receipt(report, readback):
    """Classify synthetic evidence without manufacturing an absent value/index.

    An index proves completeness only when it explicitly covers every distinct
    ID and the report is not truncated. The readback must be a fresh observation
    of the same target and revision, not a writer acknowledgment or summary.
    """
    if not isinstance(report, dict) or not isinstance(readback, dict):
        return False
    if any(not isinstance(report.get(key), str) or not report[key] for key in REQUIRED):
        return False
    if any(readback.get(key) != report[key] for key in REQUIRED):
        return False
    if report.get("observation_id") == readback.get("observation_id"):
        return False
    if not report.get("observation_id") or not readback.get("observation_id"):
        return False
    if readback.get("kind") != "fresh_readback" or report.get("kind") != "writer_report":
        return False
    if report.get("truncated") is not False or readback.get("truncated") is not False:
        return False
    index = report.get("full_index")
    observed = readback.get("full_index")
    if not isinstance(index, dict) or not isinstance(observed, dict):
        return False
    if not index or index.keys() != observed.keys():
        return False
    if report.get("index_count") != len(index) or readback.get("index_count") != len(observed):
        return False
    if report.get("summary_count") != len(index):
        return False
    for key, value in index.items():
        # A known zero is not a missing/null value, nor a false Boolean.
        if not isinstance(key, str) or not key or type(value) not in (int, float):
            return False
        other = observed[key]
        if type(other) not in (int, float) or other != value:
            return False
    return True


class DefrefReceiptTests(unittest.TestCase):
    def setUp(self):
        self.writer = {
            "kind": "writer_report", "host": "synthetic-jetson",
            "store": "synthetic-edge-kuzu", "revision": "rev-1",
            "observation_id": "write-1", "truncated": False,
            "summary_count": 2, "index_count": 2,
            "full_index": {"node-a": 0, "node-b": 7},
        }
        self.reader = {
            "kind": "fresh_readback", "host": "synthetic-jetson",
            "store": "synthetic-edge-kuzu", "revision": "rev-1",
            "observation_id": "read-2", "truncated": False,
            "index_count": 2, "full_index": {"node-a": 0, "node-b": 7},
        }

    def test_complete_index_and_fresh_readback(self):
        self.assertTrue(defref_receipt(self.writer, self.reader))

    def test_summary_only_or_missing_index_cannot_pass(self):
        for key in ("full_index", "index_count"):
            with self.subTest(key=key):
                writer = copy.deepcopy(self.writer)
                writer.pop(key)
                self.assertFalse(defref_receipt(writer, self.reader))
        writer = copy.deepcopy(self.writer)
        writer["full_index"] = {"node-a": 0}
        self.assertFalse(defref_receipt(writer, self.reader))
        writer = copy.deepcopy(self.writer)
        writer["truncated"] = True
        self.assertFalse(defref_receipt(writer, self.reader))

    def test_null_unknown_distinct_from_known_zero(self):
        for value in (None, False):
            with self.subTest(value=value):
                writer = copy.deepcopy(self.writer)
                writer["full_index"]["node-a"] = value
                self.assertFalse(defref_receipt(writer, self.reader))
        reader = copy.deepcopy(self.reader)
        reader["full_index"]["node-a"] = None
        self.assertFalse(defref_receipt(self.writer, reader))
        self.assertTrue(defref_receipt(self.writer, self.reader))

    def test_host_store_revision_are_independent_identity_axes(self):
        for key, value in (("host", "synthetic-pc"),
                           ("store", "synthetic-neo4j"),
                           ("revision", "rev-2")):
            with self.subTest(key=key):
                reader = copy.deepcopy(self.reader)
                reader[key] = value
                self.assertFalse(defref_receipt(self.writer, reader))

    def test_readback_is_fresh_and_complete_not_echo_or_summary(self):
        for key, value in (("observation_id", "write-1"),
                           ("kind", "writer_report"),
                           ("truncated", True),
                           ("full_index", None),
                           ("index_count", 1)):
            with self.subTest(key=key):
                reader = copy.deepcopy(self.reader)
                reader[key] = value
                self.assertFalse(defref_receipt(self.writer, reader))
        reader = copy.deepcopy(self.reader)
        reader["full_index"]["node-b"] = 8
        self.assertFalse(defref_receipt(self.writer, reader))


if __name__ == "__main__":
    unittest.main()
