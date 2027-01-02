"""Isolated grounded W11 writer -> temp Ladybug -> fresh RO reader tests.

Every command is a separate process: extraction may import Kuzu through the
real MoveAstParser, while writer/reader processes load only Ladybug.  No
production store, Arrow projection, Neo4j database or service is touched.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "ops" / "w11_depth_store.py"


def _run_process(
    argv: list[str], *, env_overrides: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env.pop("SHADOW_LADYBUG_CPG_DB_PATH", None)
    env.pop("SHADOW_LADYBUG_DEPTH_DB_PATH", None)
    env.pop("SHADOW_IPC_ROOT", None)
    env.pop("SHADOW_IPC_DIR", None)
    if env_overrides:
        env.update(env_overrides)
    return subprocess.run(
        argv,
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )


def _cli(
    args: list[str], *, expected: int = 0, env_overrides: dict[str, str] | None = None
) -> dict:
    proc = _run_process(
        [sys.executable, str(SCRIPT), *args], env_overrides=env_overrides
    )
    assert proc.returncode == expected, (
        f"exit={proc.returncode}, expected={expected}\nSTDOUT={proc.stdout}\nSTDERR={proc.stderr}"
    )
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:  # pragma: no cover - diagnostic path
        raise AssertionError(f"invalid JSON output: {proc.stdout}; stderr={proc.stderr}") from exc


def _python(code: str, args: list[str], *, expected: int = 0) -> dict:
    """Run native Ladybug work in a fresh interpreter, never after Kuzu here."""
    proc = _run_process([sys.executable, "-c", code, *args])
    assert proc.returncode == expected, (
        f"exit={proc.returncode}, expected={expected}\nSTDOUT={proc.stdout}\nSTDERR={proc.stderr}"
    )
    return json.loads(proc.stdout.strip().splitlines()[-1])


@pytest.fixture()
def move_package(tmp_path: Path) -> Path:
    root = tmp_path / "package"
    (root / "sources").mkdir(parents=True)
    (root / "Move.toml").write_text(
        '[package]\nname = "GroundedPool"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    (root / "sources" / "pool.move").write_text(
        "module 0xCAFE::pool;\n"
        "public entry fun swap(amount: u64): bool { amount > 0 }\n"
        "fun helper(amount: u64): bool { amount > 0 }\n",
        encoding="utf-8",
    )
    return root


def _extract(
    move_package: Path,
    tmp_path: Path,
    *,
    expected_functions: int = 2,
    expected_candidates: int = 1,
) -> dict:
    output = tmp_path / "w11-source.json"
    result = _cli([
        "extract",
        "--package-root", str(move_package),
        "--package-name", "0xCAFE",
        "--source-revision", "0123456789abcdef0123456789abcdef01234567",
        "--checkpoint-seq", "341905794",
        "--output", str(output),
    ])
    assert result["status"] == "SOURCED"
    assert result["functions_read"] == expected_functions
    assert result["w11_candidates"] == expected_candidates
    envelope = json.loads(output.read_text(encoding="utf-8"))
    assert envelope["source_generation"] == result["source_generation"]
    return {"result": result, "path": output, "envelope": envelope}


def test_grounded_writer_fresh_read_only_reader_and_idempotency(move_package: Path, tmp_path: Path):
    source = _extract(move_package, tmp_path)
    envelope = source["envelope"]
    store = tmp_path / "memory" / "ladybug_cpg_depth_v1.lbug"
    locks = tmp_path / "ipc-locks"
    write_args = [
        "write", "--source", str(source["path"]),
        "--db-path", str(store),
    ]
    lock_env = {"SHADOW_IPC_ROOT": str(locks)}
    written = _cli(write_args, env_overrides=lock_env)
    assert written["status"] == "LIVE"
    assert written["writer"]["rows_written"] == 1
    assert written["writer"]["transactional"] is True
    assert written["readback_verification"]["full_expected_row_set_verified"] is True
    assert written["lock_root"] == str(locks.resolve())
    assert written["lock_root_source"] == "canonical_ipc_resolver"
    assert written["committed_generation"] >= 1
    assert written["ipc_effect"] == "NOT_APPLIED"
    assert written["e2"] == written["e3"] == 0
    assert written["full_loop_accepted"] is False
    readback = written["readback"]
    assert readback["status"] == "LIVE"
    assert readback["read_only"] is True
    assert readback["row_count"] == 1
    assert readback["l2_w11_target_count"] == 0
    assert readback["all_row_digests_verified"] is True
    row = readback["rows"][0]
    assert row["w_key"] == "W11_PUBLIC_PACKAGE_ENTRY"
    assert row["module"] == "pool" and row["function"] == "swap"
    assert row["source_generation"] == envelope["source_generation"]
    assert row["source_revision"] == envelope["source_revision"]
    assert row["package_digest"] == envelope["package"]["package_digest_sha256"]
    assert row["checkpoint_seq"] == 341905794
    assert row["source_path"] == "sources/pool.move"
    assert row["source_line"] == 2
    assert "public" in row["visibility"] and "entry" in row["visibility"]

    # A separate fresh process must read exactly the same persisted state and
    # must not change the store bytes while opening it read-only.
    before_hash = written["store_sha256"]
    fresh = _cli([
        "read", "--db-path", str(store),
        "--expect-source-generation", envelope["source_generation"],
        "--expect-package-digest", envelope["package"]["package_digest_sha256"],
        "--expect-checkpoint-seq", "341905794",
        "--expect-source-revision", envelope["source_revision"],
    ])
    assert fresh["status"] == "LIVE" and fresh["row_count"] == 1
    assert fresh["store_sha256"] == before_hash

    # MERGE is idempotent even though the fair-writer commit sequence advances.
    second = _cli(write_args, env_overrides=lock_env)
    assert second["status"] == "LIVE"
    assert second["readback"]["row_count"] == 1
    assert second["committed_generation"] > written["committed_generation"]


def test_tampered_or_unbound_source_fails_before_store_creation(move_package: Path, tmp_path: Path):
    source = _extract(move_package, tmp_path)
    envelope = source["envelope"]
    envelope["package"]["checkpoint_seq"] = 0
    source["path"].write_text(json.dumps(envelope), encoding="utf-8")
    store = tmp_path / "refused" / "ladybug_cpg_depth_v1.lbug"
    refused = _cli([
        "write", "--source", str(source["path"]), "--db-path", str(store),
    ], expected=2)
    assert refused["status"] == "MISSING"
    assert refused["fail_closed"] is True and refused["store_written"] is False
    assert "checkpoint_seq" in refused["reason"]
    assert not store.exists()

    # Restore the checkpoint but change a parsed fact: the generation check
    # must reject the otherwise well-formed envelope before Ladybug is opened.
    envelope["package"]["checkpoint_seq"] = 341905794
    envelope["functions"][0]["name"] = "forged"
    source["path"].write_text(json.dumps(envelope), encoding="utf-8")
    forged = _cli([
        "write", "--source", str(source["path"]), "--db-path", str(store),
    ], expected=2)
    assert forged["fail_closed"] is True
    assert not store.exists()


def test_missing_store_is_not_a_measured_zero(tmp_path: Path):
    store = tmp_path / "absent" / "ladybug_cpg_depth_v1.lbug"
    incomplete = _run_process([
        sys.executable, str(SCRIPT), "read", "--db-path", str(store),
    ])
    assert incomplete.returncode == 2
    assert "required" in incomplete.stderr
    assert not store.exists()
    result = _cli([
        "read", "--db-path", str(store),
        "--expect-source-generation", "w11-move-ast-v1:" + "0" * 64,
        "--expect-package-digest", "1" * 64,
        "--expect-checkpoint-seq", "1",
        "--expect-source-revision", "2" * 64,
    ], expected=3)
    assert result["status"] == "MISSING"
    assert result["row_count"] is None
    assert result["missing_not_measured_zero"] is True
    assert not store.exists()


def test_complete_private_only_package_does_not_invent_coverage(move_package: Path, tmp_path: Path):
    source_file = move_package / "sources" / "pool.move"
    source_file.write_text(
        "module 0xCAFE::pool;\nfun helper(amount: u64): bool { amount > 0 }\n",
        encoding="utf-8",
    )
    source = _extract(
        move_package, tmp_path, expected_functions=1, expected_candidates=0
    )
    assert source["envelope"]["functions"][0]["is_entry_or_public"] is False
    store = tmp_path / "empty" / "ladybug_cpg_depth_v1.lbug"
    result = _cli([
        "write", "--source", str(source["path"]), "--db-path", str(store),
    ], expected=2)
    assert result["status"] == "MISSING" and result["fail_closed"] is True
    assert "no public/entry" in result["reason"]
    assert not store.exists()


def test_cognitive_effect_is_bound_to_requested_generation(tmp_path: Path):
    """Two generations are checked in a fresh native-Ladybug interpreter."""
    store = tmp_path / "cognitive" / "ladybug_cpg_depth_v1.lbug"
    code = r'''
import json, sys
from edge_memory.ladybug_graph_engine import LadybugGraphEngine
store = sys.argv[1]
revision_one = "a" * 64
revision_two = "b" * 64
generation_one = "cognitive-bridge-" + revision_one[:24]
generation_two = "cognitive-bridge-" + revision_two[:24]
engine = LadybugGraphEngine(store, max_num_threads=2)
try:
    engine.ingest_cognitive_bridge_facts(
        domain_patterns=[{"pattern_id": "DOM-000-GENERATION-ONE", "title": "first", "is_stale": False}],
        provenance="test-cognitive-generation-one", source_generation=generation_one,
        source_revision=revision_one, scope="generation-binding-test",
    )
    engine.ingest_cognitive_bridge_facts(
        domain_patterns=[{"pattern_id": "DOM-999-GENERATION-TWO", "title": "second", "is_stale": False}],
        provenance="test-cognitive-generation-two", source_generation=generation_two,
        source_revision=revision_two, scope="generation-binding-test",
    )
    assert engine.derive_knowledge_next_decision()["target_id"] == "DOM-000-GENERATION-ONE"
    selected = engine.derive_knowledge_next_decision(source_generation=generation_two)
    assert selected["target_id"] == "DOM-999-GENERATION-TWO"
    assert selected["source_digest"] == generation_two
    missing = engine.derive_knowledge_next_decision(source_generation="cognitive-bridge-" + "f" * 24)
    assert missing["decision"] == "NO_KNOWLEDGE_AVAILABLE"
    assert missing["target_id"] == "" and missing["source_digest"] == ""
finally:
    engine.close()
reader = LadybugGraphEngine(store, read_only=True, ensure_schema=False, max_num_threads=1)
try:
    state_two = reader.read_cognitive_bridge_state(
        source_generation=generation_two, source_revision=revision_two, scope="generation-binding-test")
    assert state_two["generation_counts"]["domain_patterns"] == 1
    assert state_two["revision_mismatches"]["domain_patterns"] == 0
    assert state_two["effect"]["target_id"] == "DOM-999-GENERATION-TWO"
    assert state_two["effect"]["source_digest"] == generation_two
    assert len(state_two["receipts"]) == 1
    state_one = reader.read_cognitive_bridge_state(
        source_generation=generation_one, source_revision=revision_one, scope="generation-binding-test")
    assert state_one["effect"]["source_digest"] == generation_one
    state_missing = reader.read_cognitive_bridge_state(
        source_generation="cognitive-bridge-" + "f" * 24,
        source_revision="f" * 64, scope="generation-binding-test")
    assert state_missing["generation_counts"]["domain_patterns"] == 0
    assert state_missing["effect"]["decision"] == "NO_KNOWLEDGE_AVAILABLE"
    assert state_missing["effect"]["source_digest"] == ""
    assert state_missing["receipts"] == []
finally:
    reader.close()
print(json.dumps({"generation_one": state_one["effect"]["source_digest"],
                  "generation_two": state_two["effect"]["source_digest"],
                  "missing": state_missing["effect"]["decision"], "subprocess": True}))
'''
    result = _python(code, [str(store)])
    assert result["subprocess"] is True
    assert result["generation_one"] != result["generation_two"]
    assert result["missing"] == "NO_KNOWLEDGE_AVAILABLE"


def test_multi_row_long_evidence_and_complete_id_digest_readback(move_package: Path, tmp_path: Path):
    long_name = "f" + "x" * 1050
    (move_package / "sources" / "pool.move").write_text(
        "module 0xCAFE::pool;\n"
        "public entry fun swap(amount: u64): bool { amount > 0 }\n"
        f"public fun {long_name}(amount: u64): bool {{ amount > 0 }}\n"
        "fun helper(amount: u64): bool { amount > 0 }\n",
        encoding="utf-8",
    )
    source = _extract(
        move_package, tmp_path, expected_functions=3, expected_candidates=2
    )
    envelope = source["envelope"]
    store = tmp_path / "multi" / "ladybug_cpg_depth_v1.lbug"
    written = _cli([
        "write", "--source", str(source["path"]), "--db-path", str(store),
        "--lock-root", str(tmp_path / "multi-ipc"),
    ])
    assert written["status"] == "LIVE"
    assert written["writer"]["rows_written"] == 2
    assert len(set(written["writer"]["row_ids"])) == 2
    assert len(set(written["writer"]["row_digests"])) == 2
    verification = written["readback_verification"]
    assert verification["full_expected_row_set_verified"] is True
    assert verification["actual_row_ids"] == verification["expected_row_ids"]
    assert verification["actual_row_digests"] == verification["expected_row_digests"]
    assert written["readback"]["row_count"] == 2
    assert any(len(row["evidence"]) > 1000 for row in written["readback"]["rows"])
    for row in written["readback"]["rows"]:
        assert row["predicate_version"] == "W11-v1" and row["status"] == "SOURCED"
        assert row["content_digest_valid"] is True and row["w11_id_valid"] is True
        evidence = json.loads(row["evidence"])
        assert len(evidence["source_sha256"]) == 64
        assert evidence["source_path"] == row["source_path"]
        assert evidence["source_line"] == row["source_line"]

    fresh = _cli([
        "read", "--db-path", str(store),
        "--expect-source-generation", envelope["source_generation"],
        "--expect-package-digest", envelope["package"]["package_digest_sha256"],
        "--expect-checkpoint-seq", str(envelope["package"]["checkpoint_seq"]),
        "--expect-source-revision", envelope["source_revision"],
    ])
    assert fresh["status"] == "LIVE" and fresh["row_count"] == 2
    assert fresh["row_ids"] == verification["expected_row_ids"]
    assert fresh["row_digests"] == verification["expected_row_digests"]

    tamper_code = """
import sys
from edge_memory.ladybug_graph_engine import LadybugGraphEngine
eng = LadybugGraphEngine(sys.argv[1], max_num_threads=2)
try:
    eng._exec(\"MATCH (w:W11PredicateNode) SET w.content_digest = $bad, w.evidence = '{}'\", {\"bad\": \"0\" * 64})
finally:
    eng.close()
print('{\"tampered\": true}')
"""
    _python(tamper_code, [str(store)])
    tampered = _cli([
        "read", "--db-path", str(store),
        "--expect-source-generation", envelope["source_generation"],
        "--expect-package-digest", envelope["package"]["package_digest_sha256"],
        "--expect-checkpoint-seq", str(envelope["package"]["checkpoint_seq"]),
        "--expect-source-revision", envelope["source_revision"],
    ], expected=4)
    assert tampered["status"] == "PARTIAL"
    assert tampered["all_row_digests_verified"] is False
    assert "content_digest recompute mismatch" in tampered["reason"]
    assert "evidence.source_sha256 is missing or invalid" in tampered["reason"]


def test_second_row_fault_rolls_back_entire_w11_transaction(tmp_path: Path):
    store = tmp_path / "fault" / "ladybug_cpg_depth_v1.lbug"
    code = r'''
import json, sys
from edge_memory.ladybug_graph_engine import LadybugGraphEngine

def row(name, line):
    evidence = json.dumps({
        "function_id": "0xCAFE::pool::" + name,
        "source_path": "sources/pool.move", "source_line": line,
        "source_sha256": "c" * 64, "visibility": "public entry fun",
        "evidence_class": "static_structural_hint",
    }, sort_keys=True, separators=(",", ":"))
    return {"w_key": "W11_PUBLIC_PACKAGE_ENTRY", "module": "pool", "function": name,
            "evidence": evidence, "package_digest": "d" * 64,
            "checkpoint_seq": 341905794, "source_path": "sources/pool.move",
            "source_line": line, "visibility": "public entry fun"}

engine = LadybugGraphEngine(sys.argv[1], max_num_threads=2)
original = engine._exec
writes = 0
def injected(query, params=None):
    global writes
    if "MERGE (w:W11PredicateNode" in query:
        writes += 1
        if writes == 2:
            raise RuntimeError("injected second-row failure")
    return original(query, params)
engine._exec = injected
try:
    engine.ingest_w11_predicate_state(
        rows=[row("swap", 2), row("liquidate", 3)], provenance="move-ast-parser",
        source_generation="w11-move-ast-v1:" + "f" * 64,
        source_revision="e" * 64, scope="0xCAFE", require_canonical_public_entry=True,
    )
    raise AssertionError("fault was not injected")
except RuntimeError as exc:
    assert "injected second-row failure" in str(exc)
finally:
    engine._exec = original
assert writes == 2
count_before_close = engine._exec("MATCH (w:W11PredicateNode) RETURN count(w)")[0][0]
assert count_before_close == 0
engine.close()
reader = LadybugGraphEngine(sys.argv[1], read_only=True, ensure_schema=False, max_num_threads=1)
try:
    state = reader.read_w11_predicate_state()
    persisted = reader._exec("MATCH (w:W11PredicateNode) RETURN count(w)")[0][0]
finally:
    reader.close()
assert persisted == 0 and state["status"] == "MISSING" and state["rows"] == []
print(json.dumps({"injected_writes": writes, "rows_before_close": count_before_close,
                  "rows_after_reopen": persisted, "status": state["status"]}))
'''
    result = _python(code, [str(store)])
    assert result == {
        "injected_writes": 2,
        "rows_before_close": 0,
        "rows_after_reopen": 0,
        "status": "MISSING",
    }
