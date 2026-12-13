"""Tests for scripts/indexing/index_shadow_to_elasticsearch.py."""

from __future__ import annotations

import base64
import json
import math
from pathlib import Path
from typing import Any

import pytest

from scripts.indexing import index_shadow_to_elasticsearch as idx_es


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def test_compute_dense_vector_unit_norm_and_similarity() -> None:
    v_empty = idx_es.compute_dense_vector("", dims=64)
    assert len(v_empty) == 64
    assert math.isclose(math.sqrt(_dot(v_empty, v_empty)), 1.0, rel_tol=1e-4)

    v1 = idx_es.compute_dense_vector("Leontief atlas priors for DeepBook Sui Move", dims=128)
    v2 = idx_es.compute_dense_vector("DeepBook Sui Move Leontief priors coboundary", dims=128)
    v3 = idx_es.compute_dense_vector("completely unrelated culinary recipe bananas", dims=128)

    assert len(v1) == 128
    assert math.isclose(math.sqrt(_dot(v1, v1)), 1.0, rel_tol=1e-4)
    assert _dot(v1, v2) > _dot(v1, v3)


def test_chunk_markdown_ignores_fenced_hashes_and_dedupes_anchors() -> None:
    md = (
        "# Title\nIntro text\n\n"
        "## Overview\n"
        "```python\n"
        "# not a heading\n"
        "x = 1\n"
        "```\n"
        "## Overview\nSecond overview section\n"
    )
    chunks = idx_es.chunk_markdown(md, "docs/sample.md", "abc1234", dims=32)
    assert len(chunks) == 3
    assert [c["anchor"] for c in chunks] == ["#title", "#overview", "#overview-1"]
    assert all(c["commit"] == "abc1234" and c["path"] == "docs/sample.md" for c in chunks)
    assert "# not a heading" in chunks[1]["text"]
    assert all(len(c["embedding"]) == 32 for c in chunks)


def test_collect_rust_documents_skips_target_and_extracts_symbols(tmp_path: Path) -> None:
    crate_dir = tmp_path / "crates" / "demo_crate"
    (crate_dir / "src").mkdir(parents=True)
    (crate_dir / "target" / "debug").mkdir(parents=True)
    (crate_dir / "Cargo.toml").write_text(
        '[package]\nname = "demo_crate"\nversion = "0.2.0"\n\n[dependencies]\nserde = "1.0"\n',
        encoding="utf-8",
    )
    (crate_dir / "src" / "lib.rs").write_text(
        "/// Demo struct\n"
        "pub struct DemoEngine {\n    pub count: u64,\n}\n\n"
        "impl DemoEngine {\n"
        "    pub fn run_check(&self) -> bool { true }\n"
        "}\n",
        encoding="utf-8",
    )
    (crate_dir / "target" / "debug" / "ignored.rs").write_text(
        "pub fn should_not_index() {}\n", encoding="utf-8"
    )

    docs = idx_es.collect_rust_documents(tmp_path, "deadbeef", dims=32)
    by_type = {d["doc_type"] for d in docs}
    assert {"rust_crate", "rust_module", "rust_symbol"} <= by_type

    sym_names = {d["symbol_name"] for d in docs if d["doc_type"] == "rust_symbol"}
    assert "DemoEngine" in sym_names
    assert "run_check" in sym_names
    assert "should_not_index" not in sym_names


def test_collect_domain_knowledge_documents(tmp_path: Path) -> None:
    (tmp_path / "data" / "knowledge").mkdir(parents=True)
    (tmp_path / "data" / "memory").mkdir(parents=True)
    (tmp_path / "data" / "findings").mkdir(parents=True)
    (tmp_path / "artifacts" / "inventory_checks").mkdir(parents=True)

    (tmp_path / "data" / "knowledge" / "tax.json").write_text('{"k": "v"}', encoding="utf-8")
    (tmp_path / "data" / "memory" / "domain_gap_hypotheses.json").write_text(
        json.dumps({"evidence_tier": "SCENARIO_ONLY", "hypotheses": [{"protocol": "bluefin", "module_fn": "liq"}]}),
        encoding="utf-8",
    )
    (tmp_path / "data" / "findings" / "ALL_1_FINDINGS.json").write_text(
        json.dumps({"count": 1, "findings": [{"protocol": "scallop", "evidence_tier": "E2"}]}),
        encoding="utf-8",
    )
    (tmp_path / "data" / "memory" / "leontief_atlas_priors.json").write_text(
        json.dumps({"schema_version": "1.0", "priors": [{"doc_package_key": "NAVI", "module_fn": "borrow"}]}),
        encoding="utf-8",
    )
    (tmp_path / "artifacts" / "inventory_checks" / "100PLUS_FINDINGS_BATCH_VERIFICATION_RECEIPT.json").write_text(
        json.dumps(
            {
                "summary": {"total_evaluated": 2},
                "verified_findings": [{"protocol": "cetus", "evidence_tier": "E2_TECHNICAL"}],
                "rejected_findings": [{"protocol": "deepbook", "evidence_tier": "REJECTED"}],
            }
        ),
        encoding="utf-8",
    )

    docs = idx_es.collect_domain_knowledge_documents(tmp_path, "commit1", dims=32)
    types = {d["doc_type"] for d in docs}
    assert {
        "domain_knowledge",
        "domain_gap_summary",
        "domain_gap_hypothesis",
        "findings_bundle",
        "domain_finding",
        "leontief_priors_summary",
        "leontief_atlas_prior",
        "verification_receipt_summary",
        "verified_finding_receipt",
        "rejected_finding_receipt",
    } <= types


def test_resolve_elastic_endpoint_and_mapping() -> None:
    assert idx_es.resolve_elastic_endpoint("my-es.es.europe-west3.gcp.cloud.es.io/", None) == (
        "https://my-es.es.europe-west3.gcp.cloud.es.io"
    )
    encoded = base64.b64encode(b"shadow-es.es.europe-west3.gcp.cloud.es.io$shadow-kb.kb.io").decode("ascii")
    assert idx_es.resolve_elastic_endpoint(None, f"shadow:{encoded}") == (
        "https://shadow-es.es.europe-west3.gcp.cloud.es.io"
    )
    with pytest.raises(ValueError):
        idx_es.resolve_elastic_endpoint(None, None)

    mapping = idx_es.build_index_mapping(dims=384)
    emb = mapping["mappings"]["properties"]["embedding"]
    assert emb == {"type": "dense_vector", "dims": 384, "index": True, "similarity": "cosine"}


def test_write_ndjson_bulk_and_mocked_push(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = [
        {"_id": "id1", "doc_type": "markdown_chunk", "text": "hello", "embedding": [1.0, 0.0]},
        {"_id": "id2", "doc_type": "rust_symbol", "text": "world", "embedding": [0.0, 1.0]},
    ]
    out_file = tmp_path / "bulk.ndjson"
    written = idx_es.write_ndjson_bulk(docs, "shadow-test", out_file)
    assert written == 2
    lines = out_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 4
    assert json.loads(lines[0]) == {"index": {"_index": "shadow-test", "_id": "id1"}}
    assert json.loads(lines[1])["text"] == "hello"

    calls: list[tuple[str, str]] = []

    class _Resp:
        def __init__(self, status_code: int, body: dict[str, Any] | None = None) -> None:
            self.status_code = status_code
            self._body = body or {}
            self.ok = 200 <= status_code < 300

        def raise_for_status(self) -> None:
            if not self.ok:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self) -> dict[str, Any]:
            return self._body

    def fake_head(url: str, headers: dict[str, str], timeout: float) -> _Resp:
        calls.append(("HEAD", url))
        return _Resp(404)

    def fake_put(url: str, headers: dict[str, str], json: dict[str, Any], timeout: float) -> _Resp:
        calls.append(("PUT", url))
        return _Resp(200, {"acknowledged": True})

    def fake_post(url: str, headers: dict[str, str], data: bytes, timeout: float) -> _Resp:
        calls.append(("POST", url))
        assert headers["Authorization"] == "ApiKey test-secret-key"
        return _Resp(200, {"errors": False, "items": [{"index": {"status": 201}}, {"index": {"status": 201}}]})

    monkeypatch.setattr(idx_es.requests, "head", fake_head)
    monkeypatch.setattr(idx_es.requests, "put", fake_put)
    monkeypatch.setattr(idx_es.requests, "post", fake_post)

    stats = idx_es.push_to_elasticsearch(
        docs=docs,
        index_name="shadow-test",
        endpoint="https://example.es.io",
        api_key="test-secret-key",
        dims=2,
        batch_size=10,
    )
    assert stats == {"indexed": 2, "failed": 0, "batches": 1}
    assert calls == [
        ("HEAD", "https://example.es.io/shadow-test"),
        ("PUT", "https://example.es.io/shadow-test"),
        ("POST", "https://example.es.io/shadow-test/_bulk"),
    ]
