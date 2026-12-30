"""Tests for PKG162-AST-NEO4J-IMPORTER (scripts/indexing/index_worktree_to_openclaw_neo4j.py).

Uses an isolated fake transaction driver only: no live Neo4j, no secrets,
no Cognee ingestion, no network. Verifies idempotency, provenance and
the no-delete (additive MERGE only) contract.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "indexing" / "index_worktree_to_openclaw_neo4j.py"

spec = importlib.util.spec_from_file_location("index_worktree_to_openclaw_neo4j", SCRIPT)
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)


# ---------------------------------------------------------------- fakes ----

class FakeResult:
    def __init__(self, records):
        self._records = list(records)

    def __iter__(self):
        return iter(self._records)

    def single(self):
        return self._records[0] if self._records else None


class FakeSession:
    """Minimal bolt session simulation for the importer Cypher subset."""

    def __init__(self):
        self.nodes = {}   # id -> {"labels": set, "props": dict}
        self.edges = {}   # (src_id, dst_id, rel, edge_id) -> props
        self.queries = []  # (query, params) in issue order
        self.missing_endpoints = []

    def execute_write(self, fn, *args, **kwargs):
        tx = FakeTx(self)
        return fn(tx, *args, **kwargs)

    def execute_read(self, fn, *args, **kwargs):
        return fn(FakeTx(self))

    def close(self):
        pass


class FakeTx:
    def __init__(self, session: FakeSession):
        self.s = session

    def run(self, query, **params):
        s = self.s
        s.queries.append((query, params))
        rows = params.get("rows") or []
        if "MERGE (n:GraphEntity" in query:
            # test double evaluates the node type from the Cypher statement,
            # NOT from row payloads (rows carry no type by design)
            label = query.split("SET n:")[1].split(" ")[0]
            for row in rows:
                node = s.nodes.get(row["id"])
                if node is None:
                    s.nodes[row["id"]] = {"labels": {label}, "props": dict(row["props"])}
                else:
                    node["labels"].add(label)
                    node["props"].update(row["props"])  # ON MATCH SET n += row.props
            return FakeResult([])
        if "MERGE (a)-[r:" in query:
            rel = query.split("-[r:")[1].split(" ")[0]
            for row in rows:
                if row["src_id"] not in s.nodes or row["dst_id"] not in s.nodes:
                    s.missing_endpoints.append(row["id"])
                    continue
                key = (row["src_id"], row["dst_id"], rel, row["id"])
                if key not in s.edges:
                    s.edges[key] = dict(row["props"])
                else:
                    s.edges[key].update(row["props"])  # ON MATCH SET r += row.props
            return FakeResult([])
        if "MATCH (r:ImportRun)" in query:
            runs = [n["props"] for n in s.nodes.values() if "ImportRun" in n["labels"]]
            runs.sort(key=lambda p: p.get("indexed_at", ""), reverse=True)
            rec = {"c": runs[0]["git_commit"]} if runs else None
            return FakeResult([rec] if rec else [])
        c = params.get("c")
        if "RETURN labels(n)" in query:
            grouped = {}
            for node in s.nodes.values():
                if node["props"].get("git_commit") == c:
                    key = tuple(sorted(node["labels"]))
                    grouped[key] = grouped.get(key, 0) + 1
            return FakeResult([{"labels": list(k), "cnt": v} for k, v in grouped.items()])
        if "count(r)" in query:
            cnt = sum(1 for p in s.edges.values() if p.get("git_commit") == c)
            return FakeResult([{"cnt": cnt}])
        if "collect(DISTINCT n.content_sha256)" in query:
            shas = {n["props"].get("content_sha256") for n in s.nodes.values()
                    if n["props"].get("git_commit") == c}
            return FakeResult([{"shas": sorted(x for x in shas if x)}])
        if "collect(DISTINCT r.content_sha256)" in query:
            shas = {p.get("content_sha256") for p in s.edges.values()
                    if p.get("git_commit") == c}
            return FakeResult([{"shas": sorted(x for x in shas if x)}])
        if "RETURN r.id AS id" in query:
            eids = [k[3] for k, p in s.edges.items() if p.get("git_commit") == c]
            return FakeResult([{"id": i} for i in eids])
        if "RETURN n.id AS id" in query:
            ids = [nid for nid, n in s.nodes.items() if n["props"].get("git_commit") == c]
            if "LIMIT" in query:
                ids = ids[: params.get("l", 5)]
            return FakeResult([{"id": i} for i in ids])
        raise AssertionError("unrecognized query: " + query)


# ------------------------------------------------------------- fixtures ----

COMMIT = "a" * 40
SHA = "b" * 64


def synthetic_index():
    return {
        "schema_version": "test-1",
        "source_revision": {"commit": COMMIT, "worktree_dirty": True},
        "symbols_catalog": [
            {"sym": "alpha", "kind": "pub_fn", "layer": "rust_controller",
             "crate_or_pkg": "core", "path": "src/a.rs", "line": 1, "status": "[NATIV-KERN]"},
            {"sym": "beta", "kind": "struct", "layer": "python_core_workflow",
             "crate_or_pkg": "pkg", "path": "src/b.py", "line": 2, "status": "[NATIV-KERN]"},
        ],
        "call_edges": [
            {"id": "e1", "caller": "src/a.rs", "callee": "src/c.rs", "edge_type": "rust_cli_spawn",
             "mechanism": "cli", "status": "[NATIV-KERN]", "notes": "n"},
        ],
        "dataflow_and_schemas": [
            {"channel_id": "chan1", "kind": "ipc", "path_or_endpoint": "/dev/shm/x",
             "writer": "w", "status": "[NATIV-KERN]"},
        ],
        "blast_radius_view": [
            {"target": "src/a.rs", "layer": "rust_controller", "status": "[NATIV-KERN]"},
        ],
        "bound_local_crates": [
            {"crate_name": "crate-x", "manifest": "crates/x/Cargo.toml", "entry_lines": 10,
             "pub_fn_count": 1, "all_fn_count": 2, "status": "[NATIV-KERN]"},
        ],
        "rust_controller_modules": [{"path": "src/a.rs", "lines": 5, "status": "[NATIV-KERN]"}],
        "python_core_workflow": [{"path": "src/b.py", "lines": 3, "status": "[NATIV-KERN]"}],
        "python_edge_memory": [],
        "python_quality_atlas": [],
        "active_scripts": [],
        "movy_crates": [],
        "sui_prover_crates": [],
        "schemas": [],
        "configs": [],
    }


def make_plan():
    return imp.build_plan(synthetic_index(), COMMIT, SHA, "2026-12-29T00:00:00+00:00")


def make_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "docs" / "memory").mkdir(parents=True)
    (repo / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json").write_text(
        json.dumps(synthetic_index()), encoding="utf-8")
    # index commit stays synthetic here; it is rebound to HEAD below
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=repo, check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True)
    head_commit = head.stdout.strip()
    idx = repo / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    data = json.loads(idx.read_text(encoding="utf-8"))
    data["source_revision"]["commit"] = head_commit
    idx.write_text(json.dumps(data), encoding="utf-8")
    return repo, head_commit


# ---------------------------------------------------------------- tests -----

def test_plan_deterministic_and_id_shape():
    p1 = make_plan()
    p2 = make_plan()
    assert p1["total_nodes"] == p2["total_nodes"]
    ids1 = [r["id"] for g in p1["node_batches"] for r in g["rows"]]
    ids2 = [r["id"] for g in p2["node_batches"] for r in g["rows"]]
    assert ids1 == ids2
    sym = [r for g in p1["node_batches"] for r in g["rows"] if g["type"] == "Function"][0]
    assert sym["id"] == COMMIT + ":src/a.rs:alpha:pub_fn:1"
    assert sym["id"].count(":") >= 4


def test_batches_are_homogeneous_and_rows_carry_no_type():
    plan = make_plan()
    seen_labels = set()
    for group in plan["node_batches"]:
        assert "type" in group and group["rows"]
        seen_labels.add(group["type"])
        for row in group["rows"]:
            assert "label" not in row and "rel" not in row
            assert "id" in row and "props" in row
    seen_rels = set()
    for group in plan["edge_batches"]:
        assert "type" in group and group["rows"]
        seen_rels.add(group["type"])
        for row in group["rows"]:
            assert "label" not in row and "rel" not in row
            assert {"id", "src_id", "dst_id", "props"} <= set(row)
    # Crate/Module/Function/File/ImportRun etc. never share a batch
    assert {"Function", "Crate", "Module", "ImportRun"} <= seen_labels
    assert seen_rels == {"DEFINED_IN", "CALLS"}


def test_same_name_same_kind_symbols_get_unique_ids():
    data = synthetic_index()
    data["symbols_catalog"] = [
        {"sym": "default", "kind": "fn", "layer": "rust_controller",
         "crate_or_pkg": "acc", "path": "rust_controller/src/accumulation_engine.rs",
         "line": 232, "status": "[NATIV-KERN]"},
        {"sym": "default", "kind": "fn", "layer": "rust_controller",
         "crate_or_pkg": "acc", "path": "rust_controller/src/accumulation_engine.rs",
         "line": 571, "status": "[NATIV-KERN]"},
        {"sym": "new", "kind": "pub_fn", "layer": "rust_controller",
         "crate_or_pkg": "acc", "path": "rust_controller/src/accumulation_engine.rs",
         "line": 238, "status": "[NATIV-KERN]"},
    ]
    plan = imp.build_plan(data, COMMIT, SHA, "2026-12-29T00:00:00+00:00")
    fn_rows = [r for g in plan["node_batches"] if g["type"] == "Function" for r in g["rows"]]
    fn_ids = [r["id"] for r in fn_rows]
    assert len(fn_ids) == len(set(fn_ids)) == 3
    assert fn_ids[0] != fn_ids[1]  # same name+kind, different source position
    assert fn_ids[0].endswith(":fn:232") and fn_ids[1].endswith(":fn:571")
    session = FakeSession()
    session.execute_write(imp.apply_plan, plan)
    rb = imp.readback(session, plan)
    assert rb["node_total"] == plan["total_nodes"]
    assert rb["edge_total"] == plan["total_edges"]


def test_duplicate_ids_fail_closed():
    data = synthetic_index()
    data["symbols_catalog"].append(dict(data["symbols_catalog"][0]))  # exact duplicate
    with pytest.raises(ValueError, match="duplicate planned node ids"):
        imp.build_plan(data, COMMIT, SHA, "2026-12-29T00:00:00+00:00")


def test_mixed_batch_regression_crate_importrun_and_calls_labels():
    # If grouping regressed, the test double would stamp every row in a batch
    # with the batch-first type; these assertions would then fail.
    session = FakeSession()
    plan = make_plan()
    session.execute_write(imp.apply_plan, plan)
    by_id = session.nodes
    crate_ids = [r["id"] for g in plan["node_batches"] if g["type"] == "Crate" for r in g["rows"]]
    assert crate_ids and by_id[crate_ids[0]]["labels"] == {"Crate"}
    run_ids = [r["id"] for g in plan["node_batches"] if g["type"] == "ImportRun" for r in g["rows"]]
    assert run_ids and by_id[run_ids[0]]["labels"] == {"ImportRun"}
    calls = [k for k in session.edges if k[2] == "CALLS"]
    assert calls and all(k[2] == "CALLS" for k in calls)
    defined = [k for k in session.edges if k[2] == "DEFINED_IN"]
    assert defined


def test_provenance_on_every_node_and_edge():
    plan = make_plan()
    nodes = [r for g in plan["node_batches"] for r in g["rows"]]
    edges = [r for g in plan["edge_batches"] for r in g["rows"]]
    assert nodes and edges
    for row in nodes + edges:
        props = row["props"]
        assert props["git_commit"] == COMMIT
        assert props["content_sha256"] == SHA
        assert props["indexed_at"]


def test_edge_endpoints_are_planned_nodes():
    plan = make_plan()
    node_ids = {r["id"] for g in plan["node_batches"] for r in g["rows"]}
    for e in [r for g in plan["edge_batches"] for r in g["rows"]]:
        assert e["src_id"] in node_ids
        assert e["dst_id"] in node_ids


def test_apply_idempotent_and_no_delete():
    session = FakeSession()
    plan = make_plan()
    session.execute_write(imp.apply_plan, plan)
    q1 = list(session.queries)
    n1, e1 = len(session.nodes), len(session.edges)
    session.execute_write(imp.apply_plan, plan)
    assert len(session.nodes) == n1
    assert len(session.edges) == e1
    # same batch statements are re-issued; MERGE keeps counts stable
    assert len(session.queries) == 2 * len(q1)
    forbidden = ("DELETE", "DETACH", "REMOVE", "DROP", "CREATE CONSTRAINT")
    for query, params in session.queries:
        up = query.upper()
        for tok in forbidden:
            assert tok not in up, query
        # every mutating batch statement is MERGE-only; the only non-MERGE
        # statement allowed is the read-only ImportRun rollback check.
        if "rows" in params:
            assert "MERGE" in up, query
        else:
            assert "MATCH (R:IMPORTRUN)" in up, query


def test_readback_parity_after_apply():
    session = FakeSession()
    plan = make_plan()
    session.execute_write(imp.apply_plan, plan)
    rb = imp.readback(session, plan)
    assert rb["node_total"] == plan["total_nodes"]
    assert rb["edge_total"] == plan["total_edges"]
    assert rb["sample_ids"]
    assert imp.parity_check(plan, rb) == []
    assert session.missing_endpoints == []


def test_parity_check_detects_mismatch():
    plan = make_plan()
    bad = {"node_total": 0, "edge_total": 0, "sample_ids": [],
           "node_id_digest": "0" * 64, "edge_id_digest": "0" * 64,
           "node_shas": ["dead" * 16], "edge_shas": []}
    problems = imp.parity_check(plan, bad)
    # counts x2, id digests x2, provenance shas x2, empty sample
    assert len(problems) == 7


def test_rollback_guard_fails_closed_with_repo():
    session = FakeSession()
    newer = "c" * 40
    newer_plan = imp.build_plan(synthetic_index(), newer, SHA, "2026-12-29T01:00:00+00:00")
    session.execute_write(imp.apply_plan, newer_plan)
    plan = make_plan()
    plan["repo"] = "Z:/some/repo"  # repo is passed through, cwd is irrelevant
    orig_git = imp._git

    def fake_git(repo, *args):
        assert repo == "Z:/some/repo"  # must NOT fall back to cwd
        return subprocess.CompletedProcess(args, 0, "", "")  # rc 0 = ancestor -> rollback

    imp._git = fake_git
    try:
        with pytest.raises(ValueError, match="no rollback imports"):
            session.execute_write(imp.apply_plan, plan)
    finally:
        imp._git = orig_git


def test_rollback_guard_without_repo_fails_closed():
    session = FakeSession()
    newer_plan = imp.build_plan(synthetic_index(), "c" * 40, SHA, "2026-12-29T01:00:00+00:00")
    session.execute_write(imp.apply_plan, newer_plan)
    with pytest.raises(ValueError, match="no repo passed"):
        session.execute_write(imp.apply_plan, make_plan())


def test_rollback_guard_git_error_fails_closed():
    session = FakeSession()
    newer_plan = imp.build_plan(synthetic_index(), "c" * 40, SHA, "2026-12-29T01:00:00+00:00")
    session.execute_write(imp.apply_plan, newer_plan)
    plan = make_plan()
    plan["repo"] = "Z:/some/repo"
    orig_git = imp._git

    def broken_git(repo, *args):
        return subprocess.CompletedProcess(args, 128, "", "fatal: not a git repository")

    imp._git = broken_git
    try:
        with pytest.raises(ValueError, match="git error during rollback check"):
            session.execute_write(imp.apply_plan, plan)
    finally:
        imp._git = orig_git


def test_rollback_guard_non_ancestor_is_allowed():
    session = FakeSession()
    newer_plan = imp.build_plan(synthetic_index(), "c" * 40, SHA, "2026-12-29T01:00:00+00:00")
    session.execute_write(imp.apply_plan, newer_plan)
    plan = make_plan()
    plan["repo"] = "Z:/some/repo"
    orig_git = imp._git

    def fake_git(repo, *args):
        # rc 1 = commit is NOT an ancestor -> newer/divergent import allowed
        return subprocess.CompletedProcess(args, 1, "", "")

    imp._git = fake_git
    try:
        session.execute_write(imp.apply_plan, plan)  # must not raise
    finally:
        imp._git = orig_git


def test_same_commit_changed_index_hash_updates_payload():
    session = FakeSession()
    session.execute_write(imp.apply_plan, make_plan())
    sha2 = "f" * 64
    plan2 = imp.build_plan(synthetic_index(), COMMIT, sha2, "2026-12-29T02:00:00+00:00")
    session.execute_write(imp.apply_plan, plan2)  # same commit -> no rollback check
    rb = imp.readback(session, plan2)
    assert set(rb["node_shas"]) == {sha2}
    assert set(rb["edge_shas"]) == {sha2}
    assert rb["node_total"] == plan2["total_nodes"]
    assert imp.parity_check(plan2, rb) == []


def test_id_set_mismatch_detected_by_digest():
    session = FakeSession()
    plan = make_plan()
    session.execute_write(imp.apply_plan, plan)
    # tamper: inject an extra node carrying the same git_commit
    injected = plan["total_nodes"] + 1
    session.nodes[COMMIT + ":injected:extra:node:0"] = {
        "labels": {"Module"},
        "props": {"git_commit": COMMIT, "content_sha256": SHA,
                  "indexed_at": "2026-12-29T00:00:00+00:00"},
    }
    rb = imp.readback(session, plan)
    problems = imp.parity_check(plan, rb)
    assert any("node parity" in p for p in problems)
    assert any("node id-set digest mismatch" in p for p in problems)


def test_dry_run_default_no_connection(tmp_path, monkeypatch):
    repo, _ = make_repo(tmp_path)
    monkeypatch.setattr(imp, "connect", lambda *a, **k: pytest.fail("must not connect in dry-run"))
    rc = imp.main(["--repo", str(repo)])
    assert rc == imp.EXIT_OK


def test_apply_without_password_fails_closed(tmp_path, monkeypatch):
    repo, _ = make_repo(tmp_path)
    monkeypatch.delenv("OPENCLAW_MEMORY_NEO4J_PASSWORD", raising=False)
    monkeypatch.setattr(imp, "connect", lambda *a, **k: pytest.fail("must not connect without password"))
    rc = imp.main(["--repo", str(repo), "--apply"])
    assert rc == imp.EXIT_VALIDATION


def test_default_uri_targets_lan_pc_no_localhost():
    # Owner decision: Laptop-Docker decommissioned; LAN-PC ff is the target.
    assert imp.DEFAULT_URI == "bolt://192.168.178.61:17687"
    assert "127.0.0.1" not in imp.DEFAULT_URI
    assert "localhost" not in imp.DEFAULT_URI


def test_stale_index_fails_closed(tmp_path, monkeypatch):
    repo, _ = make_repo(tmp_path)
    idx = repo / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    data = json.loads(idx.read_text(encoding="utf-8"))
    data["source_revision"]["commit"] = "0" * 40
    idx.write_text(json.dumps(data), encoding="utf-8")
    rc = imp.main(["--repo", str(repo)])
    assert rc == imp.EXIT_VALIDATION


def test_dry_run_against_real_worktree_index():
    # E1-level offline evidence: the plan builds from the real index file
    # without any connection (dry-run default).
    rc = imp.main(["--repo", str(REPO)])
    assert rc == imp.EXIT_OK
