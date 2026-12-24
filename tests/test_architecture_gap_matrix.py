from scripts.indexing import build_architecture_gap_matrix as matrix


def test_complete_document_coverage_and_source_revision() -> None:
    report = matrix.build_report()
    assert report["source_revision"]["commit"]
    by_path = {row["path"]: row for row in report["document_coverage"]}
    assert by_path["implementation_plan.md"]["bytes"] == (matrix.ROOT / "implementation_plan.md").stat().st_size
    assert by_path["docs/00-MASTER-ARCHITECTURE-PLAN.md"]["bytes"] == (matrix.ROOT / "docs/00-MASTER-ARCHITECTURE-PLAN.md").stat().st_size
    for row in report["document_coverage"]:
        assert row["complete_read"] is True
        assert row["lines"] > 1000
        assert len(row["sha256"]) == 64


def test_required_architecture_categories_and_counts() -> None:
    report = matrix.build_report()
    rows = report["capabilities"]
    assert report["capability_count"] == len(rows) >= 100
    assert sum(row["category"] == "framework" for row in rows) == 14
    assert sum(row["category"] == "movy_subcommand" for row in rows) == 10
    assert sum(row["category"] == "rust_crate" for row in rows) == 28
    assert sum(row["category"] == "graph" for row in rows) >= 9
    assert sum(row["category"] == "python_module" for row in rows) >= 20
    assert sum(row["category"] == "edge_memory_module" for row in rows) >= 10
    assert sum(row["category"] == "knowledge_store" for row in rows) == 5
    assert sum(row["category"] == "bigquery_dataset" for row in rows) == 6
    assert report["historical_source_gap"]["current_dataset_critical_missing_tables"] == [
        "function_defect_eval_space", "verified_bounties"
    ]
    assert report["historical_source_gap"]["live_import_accepted"] is False
    assert {row["name"] for row in rows if row["category"] == "movy_subcommand"} == {
        "sui fuzz", "sui static-analysis", "sui replay-seed", "sui fuzz-one", "sui trace-tx",
        "sui test", "sui build-deploy", "analysis export-repo-info", "analysis call-graph", "analysis type-graph",
    }


def test_every_source_ref_is_resolved_to_real_line() -> None:
    report = matrix.build_report()
    for item in report["capabilities"]:
        assert item["source_refs"], item["id"]
        for ref in item["source_refs"]:
            assert ref["line"] >= 1, item["id"]
            assert (matrix.ROOT / ref["path"]).is_file(), ref


def test_markdown_contains_full_matrix_and_boundary() -> None:
    report = matrix.build_report()
    text = matrix.markdown(report)
    assert "Vollständige Dokumentabdeckung" in text
    assert "E3=0" in text
    assert "full_loop_accepted=false" in text
    assert "PARTIAL" in text
    assert "BLOCKED" in text
    assert "function_defect_eval_space" in text
    assert "shadow_docs_chunks_embedded" in text


def test_markov_scheduler_cites_the_actual_fundamental_matrix_implementation() -> None:
    """PKG148-CR4: the markov_scheduler row cites the real N=(I-Q)^-1 solver.

    The scheduler source reference must point at the actual fundamental
    matrix implementation (DirichletMarkovPolicy::fundamental_matrix_n in
    rust_controller/src/scheduler_mmode.rs) instead of the Leontief UCB
    queue.
    """
    rows = matrix.static_capabilities()
    row = next(item for item in rows if item["id"] == "math:markov_scheduler")
    anchors = {(ref["path"], ref["anchor"]) for ref in row["source_refs"]}
    assert ("rust_controller/src/scheduler_mmode.rs", "fundamental_matrix_n") in anchors
    assert all("LeontiefSparseUcb1Queue" not in anchor for _path, anchor in anchors)


def test_markov_scheduler_source_ref_resolves_to_the_n_inverse_solver_line() -> None:
    """PKG148-CR4: the resolved markov_scheduler ref is the N=(I-Q)^(-1) code."""
    report = matrix.build_report()
    row = next(item for item in report["capabilities"] if item["id"] == "math:markov_scheduler")
    ref = next(
        item for item in row["source_refs"] if item["path"] == "rust_controller/src/scheduler_mmode.rs"
    )
    lines = (matrix.ROOT / ref["path"]).read_text(encoding="utf-8", errors="ignore").splitlines()
    cited = lines[ref["line"] - 1]
    assert "fundamental_matrix_n" in cited
    # The cited line is the actual N = (I - Q)^(-1) implementation; its own
    # doc comment on the line above documents the fundamental matrix.
    assert "(I - Q)^(-1)" in lines[ref["line"] - 2]
    assert "LeontiefSparseUcb1Queue" not in cited
