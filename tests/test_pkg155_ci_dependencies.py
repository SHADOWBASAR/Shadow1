"""PKG-155 CI dependency contracts for isolated Ladybug and legacy Kuzu."""

from __future__ import annotations

from pathlib import Path
import re


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_native_graph_dependencies_are_explicit_and_ladybug_is_locked() -> None:
    requirements = (REPO_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    lines = [line.strip() for line in requirements.splitlines() if line.strip()]
    assert "-e .[graph,mcp,test]" in lines
    assert "ladybug>=0.24.0,<1" in lines
    assert "kuzu==0.11.3" in lines

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert pyproject.count('"ladybug>=0.24.0,<1"') >= 2
    uv_lock = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8")
    assert re.search(r'\[\[package\]\]\s+name = "ladybug"\s+version = "0\.24\.0"', uv_lock)


def test_ci_isolates_ladybug_tests_without_changing_test_exclusions() -> None:
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert 'python -c "import ladybug; assert ladybug.__version__.startswith(\'0.24.\')"' in workflow
    assert 'python -c "import kuzu; assert kuzu.__version__ == \'0.11.3\'"' in workflow
    assert "tests/test_pkg155_ci_dependencies.py" in workflow

    ladybug_step = workflow.split("- name: Run Ladybug tests in an isolated process", 1)[1].split(
        "- name: Run offline Python, graph, scheduler, and MCP tests", 1
    )[0]
    main_tests = workflow.split("- name: Run offline Python, graph, scheduler, and MCP tests", 1)[1].split(
        "- name: Publish source index and test evidence", 1
    )[0]
    ladybug_files = (
        "tests/test_pkg136_ladybug_and_event_reset_ucb.py",
        "tests/test_pkg137_cross_framework_and_zero_overwrite_sync.py",
        "tests/test_pkg150_ladybug_ast_bq.py",
    )
    for test_file in ladybug_files:
        assert test_file in ladybug_step
        assert test_file not in main_tests
    assert workflow.count('-k "') == 1
    assert (
        '-k "not test_neo4j_live_bolt_bridge and not '
        "test_sophia_episodic_memory_preservation and not "
        "test_kuzu_w1_to_w10_multihop_and_373k_production_priority_index and not "
        "test_phase4_373740_corpus_and_5_memory_ring_loaders and not "
        'test_phase4_sync_all_stores_populates_8_skry_edges_and_no_detach_delete"'
    ) in workflow
    for rust_job in ("rust-workspace:", "rust-controller:", "rust-movy-adapters:"):
        assert rust_job in workflow


def test_ci_lists_cover_pkg162_python_and_native_contracts() -> None:
    """PKG-162 CI follow-up (2026-12-29): the four new pkg162/neo4j Python test
    files run in BOTH GitHub Actions and Azure Pipelines; native pkg162
    controller tests are wired into both CI files as soon as their source files
    exist (no placeholder tests, existing CI contracts stay untouched)."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pipelines = (REPO_ROOT / "azure-pipelines.yml").read_text(encoding="utf-8")
    python_files = (
        "tests/test_pkg162_math_probability_regressions.py",
        "tests/test_pkg162_sparse_sheaf_laplacian.py",
        "tests/test_pkg162_linucb_economic_oracle.py",
        "tests/test_worktree_to_openclaw_neo4j.py",
    )
    for ci_text, ci_name in ((workflow, "ci.yml"), (pipelines, "azure-pipelines.yml")):
        for test_file in python_files:
            assert test_file in ci_text, f"{test_file} missing from {ci_name}"
    for rust_test in ("pkg162_ring_resonance", "pkg162_economic_conservation"):
        source = REPO_ROOT / "rust_controller" / "tests" / f"{rust_test}.rs"
        wired = (
            f"--test {rust_test}" in workflow
            and f"--test {rust_test}" in pipelines
        )
        if source.is_file():
            assert wired, (
                f"rust_controller/tests/{rust_test}.rs exists but is not wired "
                "into both CI controller-test lists"
            )


def test_azure_python_job_checks_out_the_exact_source_before_pytest() -> None:
    """ADO47 regression: the Python stage must not reuse a stale agent tree."""
    pipelines = (REPO_ROOT / "azure-pipelines.yml").read_text(encoding="utf-8")
    python_stage = pipelines.split("  - stage: Python", 1)[1].split("  - stage: Infra", 1)[0]
    checkout = python_stage.find("          - checkout: self")
    pytest = python_stage.find("python -m pytest")
    assert 0 <= checkout < pytest, "Python stage needs checkout: self before pytest"
    assert "fetchDepth: 0" in python_stage[checkout:pytest]
    assert "Verify exact source and exporter import" in python_stage


def test_repository_scripts_package_cannot_be_shadowed_by_site_packages() -> None:
    """A third-party regular ``scripts`` package must not hide repo modules."""
    assert (REPO_ROOT / "scripts" / "__init__.py").is_file()
    assert (REPO_ROOT / "scripts" / "monitoring" / "__init__.py").is_file()


def test_ci_lists_cover_pkg163_python_and_native_contracts() -> None:
    """PKG-163 CI coverage fix (2026-12-29): every existing PKG163 Python test
    file and every existing rust_controller/tests/pkg163_*.rs integration test
    must be wired into GitHub Actions, Azure Pipelines and GitLab CI.  Only
    existing files are asserted (no placeholder tests); the PKG162 and legacy
    CI contracts above stay untouched."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pipelines = (REPO_ROOT / "azure-pipelines.yml").read_text(encoding="utf-8")
    gitlab = (REPO_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    ci_files = (
        (workflow, "ci.yml"),
        (pipelines, "azure-pipelines.yml"),
        (gitlab, ".gitlab-ci.yml"),
    )

    python_files = (
        "tests/test_pkg163_algebra_ac_live_wiring.py",
        "tests/test_pkg163_algebra_d_live_wiring.py",
        "tests/test_pkg163_ci_security.py",
        "tests/test_pkg163_coderabbit_crosscut.py",
        "tests/test_pkg163_daemon_durable_state.py",
        "tests/test_pkg163_daemon_realignment_fix.py",
        "tests/test_pkg163_edge_review_fixes.py",
        "tests/test_pkg163_neo4j_l3_readiness.py",
        "tests/test_pkg163_outbox_coderabbit.py",
        "tests/test_pkg163_r2_edge_math_hardening.py",
        "tests/test_pkg163_registry_repair.py",
        "tests/test_pkg163_scheduler_nonfinite.py",
        "tests/test_pkg163_scheduler_state_review_fixes.py",
        "tests/test_pkg163_scripts_config_review_fixes.py",
        "tests/test_pkg163_single_ssd_paths.py",
        "tests/test_pkg163_tree_sitter_batch.py",
    )
    for test_file in python_files:
        assert (REPO_ROOT / test_file).is_file(), f"{test_file} does not exist"
        for ci_text, ci_name in ci_files:
            assert test_file in ci_text, f"{test_file} missing from {ci_name}"

    rust_tests = (
        "pkg163_algebra_b_live_wiring",
        "pkg163_coderabbit_crosscut",
        "pkg163_cognee_persisted_parity",
        "pkg163_main_helix_closure",
        "pkg163_parallax_review_fixes",
        "pkg163_r2_rust_hardening",
        "pkg163_rust_controller_review_fixes",
    )
    for rust_test in rust_tests:
        source = REPO_ROOT / "rust_controller" / "tests" / f"{rust_test}.rs"
        assert source.is_file(), f"rust_controller/tests/{rust_test}.rs does not exist"
        for ci_text, ci_name in ci_files:
            assert f"--test {rust_test}" in ci_text, f"--test {rust_test} missing from {ci_name}"


def test_ci_lists_cover_ersin5_cross_node_full_chain_contracts() -> None:
    """ERSIN5 CI registration (2026-12-31): the cross-node / Jetson full-chain
    and fixture tests exist and are wired into GitHub Actions, Azure Pipelines
    and GitLab CI; the native pkg105 38-col Arrow IPC regression and the
    explicit mission_filter 38-col real-file contract run in the EXISTING Rust
    controller jobs (no new jobs or platforms).  Only existing files are
    asserted (no placeholder tests); the W11 depth-store and cognitive IPC
    evidence suites are covered by the same three-pipeline contract.  The
    PKG-155/162/163 contracts above stay untouched.  GitHub Actions is
    billing-blocked, so its ci.yml registration
    is contract-only (no execution or green-gate claim).  Both native tests
    self-skip fail-closed while the canonical fixture
    data/memory/leontief_atlas_priors.arrow is not committed."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pipelines = (REPO_ROOT / "azure-pipelines.yml").read_text(encoding="utf-8")
    gitlab = (REPO_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    ci_files = (
        (workflow, "ci.yml"),
        (pipelines, "azure-pipelines.yml"),
        (gitlab, ".gitlab-ci.yml"),
    )

    python_files = (
        "tests/test_ersin5_production_wiring.py",
        "tests/test_ersin5_cross_node_review_fixes.py",
        "tests/test_w11_depth_store.py",
        "tests/test_cognitive_ipc_effect_r1.py",
        "tests/test_pkg85_jetson_cross_node_receipt.py",
        "tests/test_cross_node_jetson_effect.py",
        "tests/test_g0_cross_node_contracts.py",
        "tests/test_pkg157_control_channel.py",
        "tests/test_pkg157_jetson_generation.py",
    )
    for test_file in python_files:
        assert (REPO_ROOT / test_file).is_file(), f"{test_file} does not exist"
        for ci_text, ci_name in ci_files:
            assert test_file in ci_text, f"{test_file} missing from {ci_name}"

    pkg105_target = "pkg105_jetson_38col_arrow_ipc_regression"
    pkg105_source = REPO_ROOT / "rust_controller" / "tests" / f"{pkg105_target}.rs"
    assert pkg105_source.is_file(), f"rust_controller/tests/{pkg105_target}.rs does not exist"
    for ci_text, ci_name in ci_files:
        assert f"--test {pkg105_target}" in ci_text, (
            f"--test {pkg105_target} missing from {ci_name}"
        )

    mission_filter_test = "test_parse_leontief_atlas_priors_arrow_ipc_38_col_real_file"
    mission_filter_mod = (
        REPO_ROOT / "rust_controller" / "src" / "mission_filter" / "mod.rs"
    ).read_text(encoding="utf-8")
    assert f"fn {mission_filter_test}" in mission_filter_mod, (
        f"{mission_filter_test} is missing from "
        "rust_controller/src/mission_filter/mod.rs"
    )
    for ci_text, ci_name in ci_files:
        assert mission_filter_test in ci_text, (
            f"{mission_filter_test} missing from {ci_name}"
        )


def test_rust_jobs_provision_pyarrow_and_pkg105_python_gate_fails_closed() -> None:
    """CodeRabbit round 3 (2026-12-31): every EXISTING Rust controller job
    (GitLab, Azure, GitHub) provisions a pyarrow-capable Python, sets
    SHADOW_PYTHON_BIN explicitly, and hard-gates `import pyarrow` BEFORE the
    first cargo command; the pkg105 synthetic 38-col test fails closed when
    the Python invocation is missing or failing (no silent skip).  Existing
    gates and the CONTRACT-ONLY GitHub note stay untouched."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pipelines = (REPO_ROOT / "azure-pipelines.yml").read_text(encoding="utf-8")
    gitlab = (REPO_ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    ci_files = (
        (workflow, "ci.yml"),
        (pipelines, "azure-pipelines.yml"),
        (gitlab, ".gitlab-ci.yml"),
    )

    for ci_text, ci_name in ci_files:
        assert "import pyarrow" in ci_text, f"pyarrow import gate missing from {ci_name}"
        assert "SHADOW_PYTHON_BIN" in ci_text, f"SHADOW_PYTHON_BIN missing from {ci_name}"

    pkg105_rust = (
        REPO_ROOT / "rust_controller" / "tests" / "pkg105_jetson_38col_arrow_ipc_regression.rs"
    ).read_text(encoding="utf-8")
    assert "pyarrow must be importable for this test" in pkg105_rust, (
        "pkg105 synthetic test lost its fail-closed pyarrow assertion"
    )
    assert "failed to spawn python" in pkg105_rust, (
        "pkg105 synthetic test lost its fail-closed spawn handling"
    )
    assert "let out = match res" in pkg105_rust, (
        "pkg105 synthetic test lost its fail-closed spawn match"
    )
    assert "SHADOW_PYTHON_BIN is set to" in pkg105_rust, (
        "pkg105 resolve_test_python lost its explicit SHADOW_PYTHON_BIN guard"
    )
    assert "if let Ok(out) = res {" not in pkg105_rust, (
        "pkg105 synthetic test must not silently skip on Python failures anymore"
    )


def test_kuzu_cpg_engine_opens_real_connection_and_executes_query(tmp_path: Path, monkeypatch) -> None:
    """PKG-162 CI/graph dependency isolation (2026-12-29): keep the REAL
    connection + REAL query contract on every platform the suite runs on.

    Root cause proven on VM2 (isolated repo + /srv/shadow/venvs/shadow): that
    interpreter has NO kuzu (ModuleNotFoundError; ladybug 0.24.0 IS installed,
    so this is NOT a pybind11/native collision) and the engine's helper
    discovery found no kuzu-capable candidate either, so module-level
    kuzu=None silently left engine.conn=None behind a bare assert. The
    correction keeps every existing assert and makes the dependency resolution
    explicit instead:

    1. kuzu importable in-process (CI ubuntu-latest and dev venvs following
       requirements-dev.txt): the version must equal the requirements-dev.txt
       pin (legacy kuzu==0.11.3).
    2. Otherwise the engine's own process-isolated helper mechanism runs the
       REAL contract in a child process: a verified kuzu-capable interpreter
       (SHADOW_KUZU_PYTHON, the repo .venv, the documented isolated VM2 test
       venv /srv/shadow/venvs/test-kuzu0113, /opt/shadow/current/.venv) is
       passed via SHADOW_KUZU_PYTHON to a FRESH engine module instance, so
       database open, init_schema, catalog detection, and RETURN 42 all
       execute against the real Kuzu in the helper process (the production
       venv stays pip-untouched).
    3. If no kuzu-capable interpreter exists at all, the test FAILS with the
       exact provisioning instruction — no skip, no xfail, no conn=None
       hardcoding, never a fake success.
    """
    import importlib.util
    import os
    import subprocess

    # Single source of truth: the pinned legacy Kuzu version.
    requirements = (REPO_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    pin = re.search(r"^kuzu==(\S+)$", requirements, re.MULTILINE)
    assert pin, "requirements-dev.txt must keep the explicit kuzu==<version> pin"
    pinned_version = pin.group(1)

    def _kuzu_version_of(python: str) -> "str | None":
        proc = subprocess.run(
            [python, "-c", "import kuzu; print(kuzu.__version__)"],
            capture_output=True,
            text=True,
            timeout=20.0,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        return proc.stdout.strip().splitlines()[-1].strip()

    # 1) in-process kuzu (the CI path: ubuntu-latest installs requirements-dev.txt)
    inproc_version = None
    try:
        import kuzu  # noqa: F401

        inproc_version = str(kuzu.__version__)
    except ImportError:
        inproc_version = None

    # 2) helper fallback: the engine's own process isolation (child process)
    helper_python = None
    helper_version = None
    if inproc_version is None:
        candidates = [
            os.environ.get("SHADOW_KUZU_PYTHON", "").strip(),
            str(REPO_ROOT / ".venv" / "Scripts" / "python.exe"),
            str(REPO_ROOT / ".venv" / "bin" / "python3"),
            "/srv/shadow/venvs/test-kuzu0113/bin/python3",
            "/opt/shadow/current/.venv/bin/python3",
        ]
        for candidate in candidates:
            if not candidate or not Path(candidate).is_file():
                continue
            helper_version = _kuzu_version_of(candidate)
            if helper_version is not None:
                helper_python = candidate
                break

    if inproc_version is not None:
        assert inproc_version == pinned_version, (
            f"in-process kuzu {inproc_version} does not match the "
            f"requirements-dev.txt pin kuzu=={pinned_version}"
        )
    elif helper_python is not None:
        assert helper_version == pinned_version, (
            f"helper {helper_python} provides kuzu {helper_version}, not the "
            f"requirements-dev.txt pin kuzu=={pinned_version}"
        )
        monkeypatch.setenv("SHADOW_KUZU_PYTHON", helper_python)
    else:
        import pytest

        pytest.fail(
            "No kuzu-capable interpreter: this interpreter cannot import kuzu "
            "and none of SHADOW_KUZU_PYTHON, the repo .venv, the isolated VM2 "
            "test venv (/srv/shadow/venvs/test-kuzu0113) or "
            f"/opt/shadow/current/.venv provides the pinned kuzu=={pinned_version}. "
            "Provision an ISOLATED test venv (e.g. python3 -m venv "
            "/srv/shadow/venvs/test-kuzu0113 && /srv/shadow/venvs/test-kuzu0113"
            f"/bin/pip install kuzu=={pinned_version}); never pip-mutate the "
            "production venv.",
            pytrace=False,
        )

    # Fresh engine module instance (the pkg162 importlib pattern): the
    # module-level kuzu import / helper discovery runs HERE under the resolved
    # environment, independent of any earlier import in the same pytest process.
    engine_path = REPO_ROOT / "edge_memory" / "kuzu_cpg_engine.py"
    spec = importlib.util.spec_from_file_location(
        "pkg155_kuzu_cpg_engine_under_test", engine_path
    )
    assert spec is not None and spec.loader is not None
    engine_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine_module)

    with engine_module.KuzuCpgEngine(
        db_path=str(tmp_path / "pkg155_ci.db"), max_db_size_mb=64
    ) as engine:
        assert engine.conn is not None, (
            "KuzuCpgEngine opened without a real connection: module "
            f"kuzu={engine_module.kuzu!r}, helper={engine_module._KUZU_HELPER_PYTHON!r} "
            f"(in-process kuzu={inproc_version!r}, resolved helper={helper_python!r} "
            f"with kuzu={helper_version!r}); expected the pinned "
            f"kuzu=={pinned_version} to open a real connection"
        )
        assert engine_module.detect_kuzu_schema_tag(engine.conn) == "l1_cpg"
        rows, _ = engine.query("RETURN 42 AS answer")
        assert rows == [[42]]
