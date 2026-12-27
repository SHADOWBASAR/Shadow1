"""Offline unit tests for scripts/indexing/index_shadow_to_foundry_iq_and_cosmos.py."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.indexing import index_shadow_to_foundry_iq_and_cosmos as idx_mod


def test_collect_corpus_extracts_docs_rust_python_and_stays_under_budget(tmp_path: Path):
    (tmp_path / "AGENTS.md").write_text("# SHADOW Governance\nF-27 F-28\n", encoding="utf-8")
    (tmp_path / "docs" / "architecture").mkdir(parents=True)
    (tmp_path / "docs" / "architecture" / "arch.md").write_text(
        "# Architecture\nLadybugDB + Leontief + Movy + PARALLAX\n", encoding="utf-8"
    )
    (tmp_path / "rust_controller" / "src").mkdir(parents=True)
    (tmp_path / "rust_controller" / "src" / "demo.rs").write_text(
        "//! Demo Rust module\npub struct DemoState {}\npub fn run_dispatch() {}\n", encoding="utf-8"
    )
    (tmp_path / "src" / "sui_audit_workflow").mkdir(parents=True)
    (tmp_path / "src" / "sui_audit_workflow" / "demo_py.py").write_text(
        '"""Demo module docstring."""\nclass DemoBandit:\n    def select_arm(self): pass\ndef rank_targets(x): return x\n',
        encoding="utf-8",
    )
    (tmp_path / "data" / "knowledge").mkdir(parents=True)
    (tmp_path / "data" / "knowledge" / "advanced_domain_catalog.json").write_text(
        json.dumps({"patterns": [{"pattern_code": "DOM-001", "title": "Oracle Lag"}]}), encoding="utf-8"
    )

    docs, stats = idx_mod.collect_corpus(tmp_path, max_total_bytes=1024 * 1024)
    assert stats["total_documents"] == 5
    assert stats["total_content_bytes"] < 1024 * 1024
    kinds = {d["kind"] for d in docs}
    assert {"doc", "architecture", "rust_module", "python_module", "domain_pattern"} <= kinds
    rust_doc = next(d for d in docs if d["kind"] == "rust_module")
    assert "struct DemoState" in rust_doc["content"]
    assert "fn run_dispatch" in rust_doc["content"]
    py_doc = next(d for d in docs if d["kind"] == "python_module")
    assert "class DemoBandit(select_arm)" in py_doc["content"]
    assert "def rank_targets(x)" in py_doc["content"]
    # Azure AI Search key constraint: only [A-Za-z0-9_=-]
    for d in docs:
        assert all(c.isalnum() or c in "_-=" for c in d["id"])


def test_dry_run_cli_writes_receipt(tmp_path: Path):
    (tmp_path / "AGENTS.md").write_text("# Root\n", encoding="utf-8")
    receipt = tmp_path / "out" / "receipt.json"
    rc = idx_mod.main(["--repo-root", str(tmp_path), "--dry-run", "--receipt-out", str(receipt)])
    assert rc == 0
    payload = json.loads(receipt.read_text(encoding="utf-8"))
    assert payload["dry_run"] is True
    assert payload["corpus_stats"]["total_documents"] == 1
