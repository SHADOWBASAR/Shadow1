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


def _cli(args: list[str], *, expected: int = 0) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env.pop("SHADOW_LADYBUG_CPG_DB_PATH", None)
    env.pop("SHADOW_LADYBUG_DEPTH_DB_PATH", None)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    assert proc.returncode == expected, (
        f"exit={proc.returncode}, expected={expected}\nSTDOUT={proc.stdout}\nSTDERR={proc.stderr}"
    )
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:  # pragma: no cover - diagnostic path
        raise AssertionError(f"invalid JSON output: {proc.stdout}; stderr={proc.stderr}") from exc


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
        "--db-path", str(store), "--lock-root", str(locks),
    ]
    written = _cli(write_args)
    assert written["status"] == "LIVE"
    assert written["writer"]["rows_written"] == 1
    assert written["committed_generation"] >= 1
    assert written["ipc_effect"] == "NOT_APPLIED"
    assert written["e2"] == written["e3"] == 0
    assert written["full_loop_accepted"] is False
    readback = written["readback"]
    assert readback["status"] == "LIVE"
    assert readback["read_only"] is True
    assert readback["row_count"] == 1
    assert readback["l2_w11_target_count"] == 0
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
    ])
    assert fresh["status"] == "LIVE" and fresh["row_count"] == 1
    assert fresh["store_sha256"] == before_hash

    # MERGE is idempotent even though the fair-writer commit sequence advances.
    second = _cli(write_args)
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
    result = _cli(["read", "--db-path", str(store)], expected=3)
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
    """Two real generations must never leak their DomainPattern effect."""
    from edge_memory.ladybug_graph_engine import LadybugGraphEngine

    store = tmp_path / "cognitive" / "ladybug_cpg_depth_v1.lbug"
    revision_one = "a" * 64
    revision_two = "b" * 64
    generation_one = "cognitive-bridge-" + revision_one[:24]
    generation_two = "cognitive-bridge-" + revision_two[:24]
    engine = LadybugGraphEngine(store, max_num_threads=2)
    try:
        engine.ingest_cognitive_bridge_facts(
            domain_patterns=[{
                "pattern_id": "DOM-000-GENERATION-ONE",
                "title": "first generation",
                "is_stale": False,
            }],
            provenance="test-cognitive-generation-one",
            source_generation=generation_one,
            source_revision=revision_one,
            scope="generation-binding-test",
        )
        engine.ingest_cognitive_bridge_facts(
            domain_patterns=[{
                "pattern_id": "DOM-999-GENERATION-TWO",
                "title": "second generation",
                "is_stale": False,
            }],
            provenance="test-cognitive-generation-two",
            source_generation=generation_two,
            source_revision=revision_two,
            scope="generation-binding-test",
        )
        # No filter preserves the historical global-first behaviour.
        assert engine.derive_knowledge_next_decision()["target_id"] == "DOM-000-GENERATION-ONE"
        selected = engine.derive_knowledge_next_decision(source_generation=generation_two)
        assert selected["decision"] == "REVIEW_DOMAIN_PATTERN"
        assert selected["target_id"] == "DOM-999-GENERATION-TWO"
        assert selected["source_digest"] == generation_two
        missing = engine.derive_knowledge_next_decision(
            source_generation="cognitive-bridge-" + "f" * 24
        )
        assert missing["decision"] == "NO_KNOWLEDGE_AVAILABLE"
        assert missing["target_id"] == "" and missing["source_digest"] == ""
    finally:
        engine.close()

    reader = LadybugGraphEngine(
        store, read_only=True, ensure_schema=False, max_num_threads=1
    )
    try:
        state_two = reader.read_cognitive_bridge_state(
            source_generation=generation_two,
            source_revision=revision_two,
            scope="generation-binding-test",
        )
        assert state_two["generation_counts"]["domain_patterns"] == 1
        assert state_two["revision_mismatches"]["domain_patterns"] == 0
        assert state_two["effect"]["target_id"] == "DOM-999-GENERATION-TWO"
        assert state_two["effect"]["source_digest"] == generation_two
        assert len(state_two["receipts"]) == 1
        assert state_two["receipts"][0]["source_generation"] == generation_two

        state_one = reader.read_cognitive_bridge_state(
            source_generation=generation_one,
            source_revision=revision_one,
            scope="generation-binding-test",
        )
        assert state_one["effect"]["target_id"] == "DOM-000-GENERATION-ONE"
        assert state_one["effect"]["source_digest"] == generation_one

        state_missing = reader.read_cognitive_bridge_state(
            source_generation="cognitive-bridge-" + "f" * 24,
            source_revision="f" * 64,
            scope="generation-binding-test",
        )
        assert state_missing["generation_counts"]["domain_patterns"] == 0
        assert state_missing["effect"]["decision"] == "NO_KNOWLEDGE_AVAILABLE"
        assert state_missing["effect"]["source_digest"] == ""
        assert state_missing["receipts"] == []
    finally:
        reader.close()
