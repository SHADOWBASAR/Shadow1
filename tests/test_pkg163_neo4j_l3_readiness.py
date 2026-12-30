"""PKG163 Neo4j L3 readiness: full content parity and read-only dry-run.

All graph access is fake/in-memory. No --apply, network, credential, Cognee
ingestion, schema write, DELETE, or production activation is used.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


imp = load("pkg163_neo4j_importer", REPO / "scripts/indexing/index_worktree_to_openclaw_neo4j.py")
support = load("pkg163_neo4j_test_support", REPO / "tests/test_worktree_to_openclaw_neo4j.py")


class ContentTx(support.FakeTx):
    def run(self, query, **params):
        if "properties(n) AS props" in query:
            rows = []
            for nid, node in self.s.nodes.items():
                props = node["props"]
                if props.get("git_commit") == params["c"]:
                    rows.append({
                        "id": nid,
                        "labels": sorted(node["labels"]),
                        "props": dict(props),
                    })
            return support.FakeResult(rows)
        if "properties(r) AS props" in query:
            rows = []
            for (src, dst, rel, eid), props in self.s.edges.items():
                if props.get("git_commit") == params["c"]:
                    rows.append({
                        "id": eid, "rel": rel, "src_id": src, "dst_id": dst,
                        "props": dict(props),
                    })
            return support.FakeResult(rows)
        return super().run(query, **params)


class ContentSession(support.FakeSession):
    def execute_read(self, fn, *args, **kwargs):
        return fn(ContentTx(self))


class FakeDriver:
    def __init__(self, session):
        self._session = session
        self.closed = False

    def session(self):
        session = self._session

        class Context:
            def __enter__(self_inner):
                return session

            def __exit__(self_inner, exc_type, exc, tb):
                return False

        return Context()

    def close(self):
        self.closed = True


def applied_fixture():
    plan = support.make_plan()
    session = ContentSession()
    session.execute_write(imp.apply_plan, plan)
    return plan, session


def test_full_content_parity_and_homogeneous_batches():
    plan, session = applied_fixture()
    for group in plan["node_batches"] + plan["edge_batches"]:
        assert group["type"] and group["rows"]
        assert all("label" not in row and "rel" not in row for row in group["rows"])
    rb = imp.readback(session, plan, include_content=True)
    assert imp.parity_check(plan, rb, require_content=True) == []
    assert rb["node_content_digest"] == imp.plan_content_digests(plan)["node_content_digest"]
    assert rb["edge_content_digest"] == imp.plan_content_digests(plan)["edge_content_digest"]


def test_content_digest_covers_props_relation_and_endpoints():
    plan = support.make_plan()
    before = imp.plan_content_digests(plan)
    node_group = next(g for g in plan["node_batches"] if g["type"] == "Function")
    node_group["rows"][0]["props"]["status"] = "tampered"
    changed = imp.plan_content_digests(plan)
    assert changed["node_content_digest"] != before["node_content_digest"]
    assert changed["edge_content_digest"] == before["edge_content_digest"]

    edge_group = plan["edge_batches"][0]
    original_src = edge_group["rows"][0]["src_id"]
    edge_group["rows"][0]["src_id"] = original_src + ":different-endpoint"
    changed_again = imp.plan_content_digests(plan)
    assert changed_again["edge_content_digest"] != changed["edge_content_digest"]


def test_indexed_at_is_volatile_provenance_not_payload_drift():
    first = imp.build_plan(
        support.synthetic_index(), support.COMMIT, support.SHA, "2026-12-29T00:00:00+00:00"
    )
    later = imp.build_plan(
        support.synthetic_index(), support.COMMIT, support.SHA, "2026-12-29T23:59:59+00:00"
    )
    assert imp.plan_content_digests(first) == imp.plan_content_digests(later)
    assert first["indexed_at"] != later["indexed_at"]


def test_node_payload_tamper_fails_even_with_same_ids_counts_and_provenance():
    plan, session = applied_fixture()
    victim = next(iter(session.nodes.values()))
    victim["props"]["status"] = "same-id-different-content"
    rb = imp.readback(session, plan, include_content=True)
    assert rb["node_total"] == plan["total_nodes"]
    assert rb["node_id_digest"] == imp.plan_id_digests(plan)["node_id_digest"]
    assert set(rb["node_shas"]) == {plan["content_sha256"]}
    problems = imp.parity_check(plan, rb, require_content=True)
    assert problems == ["node content digest mismatch (labels/properties)"]


def test_edge_payload_tamper_fails_even_with_same_ids_counts_and_provenance():
    plan, session = applied_fixture()
    victim = next(iter(session.edges.values()))
    victim["status"] = "same-id-different-edge-content"
    rb = imp.readback(session, plan, include_content=True)
    assert rb["edge_total"] == plan["total_edges"]
    assert rb["edge_id_digest"] == imp.plan_id_digests(plan)["edge_id_digest"]
    assert set(rb["edge_shas"]) == {plan["content_sha256"]}
    problems = imp.parity_check(plan, rb, require_content=True)
    assert problems == ["edge content digest mismatch (relation/endpoints/properties)"]


def prepare_live_main_fixture(tmp_path, monkeypatch):
    repo, commit = support.make_repo(tmp_path)
    index_path = repo / "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    monkeypatch.setattr(imp, "utc_now_iso", lambda: "2026-12-29T00:00:00+00:00")
    plan = imp.build_plan(
        index, commit, imp.content_sha256_of(str(index_path)), imp.utc_now_iso()
    )
    session = ContentSession()
    session.execute_write(imp.apply_plan, plan)

    def forbidden_write(*args, **kwargs):
        raise AssertionError("dry-run-read attempted a write transaction")

    session.execute_write = forbidden_write
    driver = FakeDriver(session)
    monkeypatch.setattr(imp, "connect", lambda *args, **kwargs: driver)
    monkeypatch.setenv("OPENCLAW_MEMORY_NEO4J_PASSWORD", "fake-not-a-secret")
    return repo, driver


def test_dry_run_read_full_parity_uses_no_write(tmp_path, monkeypatch):
    repo, driver = prepare_live_main_fixture(tmp_path, monkeypatch)
    rc = imp.main(["--repo", str(repo), "--dry-run-read"])
    assert rc == imp.EXIT_OK
    assert driver.closed


def test_dry_run_read_empty_graph_is_readiness_parity_failure(tmp_path, monkeypatch):
    repo, _ = support.make_repo(tmp_path)
    session = ContentSession()

    def forbidden_write(*args, **kwargs):
        raise AssertionError("dry-run-read attempted a write transaction")

    session.execute_write = forbidden_write
    driver = FakeDriver(session)
    monkeypatch.setattr(imp, "connect", lambda *args, **kwargs: driver)
    monkeypatch.setenv("OPENCLAW_MEMORY_NEO4J_PASSWORD", "fake-not-a-secret")
    rc = imp.main(["--repo", str(repo), "--dry-run-read"])
    assert rc == imp.EXIT_PARITY
    assert driver.closed


def test_apply_and_dry_run_read_are_mutually_exclusive(tmp_path, monkeypatch):
    repo, _ = support.make_repo(tmp_path)
    monkeypatch.setenv("OPENCLAW_MEMORY_NEO4J_PASSWORD", "fake-not-a-secret")
    monkeypatch.setattr(
        imp, "connect", lambda *args, **kwargs: pytest.fail("must not connect for invalid flags")
    )
    rc = imp.main(["--repo", str(repo), "--dry-run-read", "--apply"])
    assert rc == imp.EXIT_VALIDATION
