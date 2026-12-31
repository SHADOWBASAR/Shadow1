"""TASK SONAR-CLI-PATH-INJECTION-FIXES: focused security regressions (offline).

Live SonarCloud analysis e9cfaee8 on project SHADOWBASAR_Shadow12:
- scripts/knowdit_rex_ityfuzz_graph_engine.py pythonsecurity:S8705 (line 1609):
  CLI argument injection into the CVLM wrapper subprocess (env-sourced
  executable + unvalidated --package value).
- scripts/indexing/index_worktree_to_openclaw_neo4j.py
  pythonsecurity:S8707 (lines 62/581): path traversal into the index read;
  pythonsecurity:S8705 (line 79): git argument injection via untrusted
  repo/commit values.

Every negative test proves that malicious input is rejected BEFORE any
subprocess or filesystem effect; every positive test proves that the
legitimate authorized CLI functionality keeps working.  Offline only:
no Neo4j connection, no --apply, no network, no secrets, dry-run default.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


imp = _load(
    "sonar_cli_path_injection_indexer",
    "scripts/indexing/index_worktree_to_openclaw_neo4j.py",
)
kd = _load(
    "sonar_cli_path_injection_engine",
    "scripts/knowdit_rex_ityfuzz_graph_engine.py",
)
support = _load(
    "sonar_cli_path_injection_support",
    "tests/test_worktree_to_openclaw_neo4j.py",
)

# 40 characters long (passes the previous length-only check) but shaped like a
# git option: the exact argument-injection payload Sonar flagged.
POISON_COMMIT = "--upload-pack=" + "A" * 26
POISON_DB_COMMIT = "--exec=" + "B" * 33


def _patch_engine_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "SHADOW_CVLM_WRAPPER_BIN",
        "SHADOW_ALLOWED_LOCAL_ROOTS",
        "SHADOW_DATA_ROOT",
        "SHADOW_BIN_DIR",
        "SHADOW_BIN_ROOT",
    ):
        monkeypatch.delenv(key, raising=False)


def _patch_indexer_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("SHADOW_INDEX_ALLOWED_ROOTS", "OPENCLAW_MEMORY_NEO4J_PASSWORD"):
        monkeypatch.delenv(key, raising=False)


def _no_subprocess(message: str):
    def unexpected_run(*_args, **_kwargs):
        raise AssertionError(message)

    return unexpected_run


# ------------------------------------------- CVLM wrapper probe (engine S8705)


def test_poison_payloads_are_40_chars_but_not_hex():
    assert len(POISON_COMMIT) == 40 and len(POISON_DB_COMMIT) == 40
    assert imp.COMMIT_SHA_RE.fullmatch(POISON_COMMIT) is None
    assert imp.COMMIT_SHA_RE.fullmatch(POISON_DB_COMMIT) is None


def test_cvlm_probe_rejects_env_wrapper_outside_allowed_roots_before_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_engine_env(monkeypatch)
    evil = tmp_path / "evil_wrapper.py"  # temp dir is not a wrapper root
    evil.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    monkeypatch.setenv("SHADOW_CVLM_WRAPPER_BIN", str(evil))
    package = tmp_path / "package"
    package.mkdir()
    monkeypatch.setattr(
        kd.subprocess, "run", _no_subprocess("wrapper subprocess ran despite rejected executable")
    )
    result = kd._probe_cvlm_wrapper(package)
    assert result["invoked"] is False
    assert result["status"] == "PROBE_INPUT_REJECTED"
    assert "wrapper path" in result["rejection"]


def test_cvlm_probe_rejects_package_outside_allowed_roots_before_subprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine_env(monkeypatch)
    # Home exists as a directory but is outside every canonical allowed root
    # on both Windows and the Ubuntu VM2 staging host.
    forbidden = Path.home()
    monkeypatch.setattr(
        kd.subprocess, "run", _no_subprocess("wrapper subprocess ran despite rejected package path")
    )
    result = kd._probe_cvlm_wrapper(forbidden)
    assert result["invoked"] is False
    assert result["status"] == "PROBE_INPUT_REJECTED"
    assert "package path" in result["rejection"]


def test_cvlm_probe_rejects_option_like_package_before_subprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine_env(monkeypatch)
    monkeypatch.setattr(
        kd.subprocess, "run", _no_subprocess("wrapper subprocess ran despite option-like package")
    )
    result = kd._probe_cvlm_wrapper(Path("--upload-pack=evil"))
    assert result["invoked"] is False
    assert result["status"] == "PROBE_INPUT_REJECTED"
    assert "CLI option" in result["rejection"]


def test_cvlm_probe_authorized_inputs_still_invoke_wrapper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_engine_env(monkeypatch)
    package = tmp_path / "package"
    package.mkdir()
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):
        calls.append([str(part) for part in command])
        out = Path(command[command.index("--output-json") + 1])
        out.write_text(
            json.dumps(
                {
                    "status": "PARSE_ONLY",
                    "parsed_rules_count": 3,
                    "assert_sites_count": 2,
                    "execution_mode": "parse",
                    "prover_backend_installed": False,
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(kd.subprocess, "run", fake_run)
    result = kd._probe_cvlm_wrapper(package)
    assert result["invoked"] is True
    assert result["status"] == "PARSE_ONLY"
    assert result["exit_code"] == 0
    assert result["parsed_rules_count"] == 3
    assert result["assert_sites_count"] == 2
    assert result["prover_backend_installed"] is False
    assert len(calls) == 1
    argv = calls[0]
    assert argv[0] == sys.executable
    assert Path(argv[1]).resolve() == (kd.ROOT_DIR / "scripts" / "cvlm_honest_wrapper.py").resolve()
    assert argv[2:5] == ["verify", "--package", str(package.resolve())]
    assert argv[5] == "--output-json" and argv[6].endswith("cvlm_status.json")


def test_cvlm_probe_env_wrapper_still_works_when_explicitly_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_engine_env(monkeypatch)
    allowed_wrapper = tmp_path / "allowed_wrapper.py"
    allowed_wrapper.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    monkeypatch.setenv("SHADOW_CVLM_WRAPPER_BIN", str(allowed_wrapper))
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    package = tmp_path / "package"
    package.mkdir()
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):
        calls.append([str(part) for part in command])
        return subprocess.CompletedProcess(command, 127, "", "")

    monkeypatch.setattr(kd.subprocess, "run", fake_run)
    result = kd._probe_cvlm_wrapper(package)
    assert result["invoked"] is True
    assert result["exit_code"] == 127  # honest parse-only exit code carried through
    assert calls and Path(calls[0][1]).resolve() == allowed_wrapper.resolve()


def test_masked_frameworks_status_surfaces_probe_rejection_honestly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_engine_env(monkeypatch)
    monkeypatch.setattr(
        kd.subprocess, "run", _no_subprocess("wrapper subprocess ran despite rejected package path")
    )
    status = kd.build_masked_frameworks_status(Path.home())
    cvlm = status["masked"]["cvlm"]
    assert cvlm["masked"] is True
    assert cvlm["reward"] == 0.0
    assert cvlm["probe"]["status"] == "PROBE_INPUT_REJECTED"
    assert cvlm["probe"]["invoked"] is False


# ------------------------------------------- git argument injection (indexer S8705)


@pytest.mark.parametrize(
    "repo,args",
    [
        ("--upload-pack=evil", ("rev-parse", "HEAD")),
        ("", ("rev-parse", "HEAD")),
        ("/tmp/repo", ("merge-base", "--is-ancestor", POISON_COMMIT, "HEAD")),
        ("/tmp/repo", ("merge-base", "--is-ancestor", "a" * 40, POISON_COMMIT)),
        ("/tmp/repo", ("rev-parse", "HEAD", "--exec=evil")),
        ("/tmp/repo", ("log", "--oneline")),
        ("/tmp/repo", ()),
    ],
)
def test_git_rejects_unsafe_vectors_before_subprocess(repo, args, monkeypatch) -> None:
    monkeypatch.setattr(
        imp.subprocess, "run", _no_subprocess("git subprocess ran despite unsafe argument vector")
    )
    with pytest.raises(ValueError):
        imp._git(repo, *args)


def test_git_authorized_vectors_still_run_natively(tmp_path: Path) -> None:
    repo, head_commit = support.make_repo(tmp_path)
    proc = imp._git(str(repo), "rev-parse", "HEAD")
    assert proc.returncode == 0
    assert proc.stdout.strip() == head_commit
    anc = imp._git(
        str(repo), "merge-base", "--is-ancestor", head_commit, "HEAD"
    )
    assert anc.returncode == 0  # HEAD is an ancestor of itself: authorized shape


def test_freshness_rejects_option_shaped_commit_before_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _head = support.make_repo(tmp_path)
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):
        calls.append([str(part) for part in command])
        return subprocess.CompletedProcess(command, 1, "", "")

    monkeypatch.setattr(imp.subprocess, "run", fake_run)
    with pytest.raises(ValueError, match="no valid source_revision.commit"):
        imp.check_index_freshness(
            str(repo), {"source_revision": {"commit": POISON_COMMIT}}
        )
    assert calls == []  # rejected before ANY git subprocess effect


def test_main_rejects_poisoned_index_commit_before_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_indexer_env(monkeypatch)
    repo, _head = support.make_repo(tmp_path)
    idx = repo / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    data = json.loads(idx.read_text(encoding="utf-8"))
    data["source_revision"]["commit"] = POISON_COMMIT
    idx.write_text(json.dumps(data), encoding="utf-8")
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):
        calls.append([str(part) for part in command])
        return subprocess.CompletedProcess(command, 1, "", "")

    monkeypatch.setattr(imp.subprocess, "run", fake_run)
    assert imp.main(["--repo", str(repo)]) == imp.EXIT_VALIDATION
    assert calls == []


def test_rollback_guard_rejects_poisoned_db_commit_before_git(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = support.FakeSession()
    poisoned_plan = imp.build_plan(
        support.synthetic_index(), POISON_DB_COMMIT, support.SHA, "2026-12-31T00:00:00+00:00"
    )
    session.execute_write(imp.apply_plan, poisoned_plan)  # imports the poisoned ImportRun
    plan = imp.build_plan(
        support.synthetic_index(), "c" * 40, support.SHA, "2026-12-31T01:00:00+00:00"
    )
    plan["repo"] = "Z:/some/repo"
    calls: list[tuple] = []

    def fake_git(repo, *args):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(imp, "_git", fake_git)
    with pytest.raises(ValueError, match="not a valid"):
        session.execute_write(imp.apply_plan, plan)
    assert calls == []  # DB-sourced poison never reaches git


# ------------------------------------------- index path traversal (indexer S8707)


def _poisoned_json_load(*_args, **_kwargs):
    raise AssertionError("index file content was read despite path rejection")


def test_main_rejects_index_traversal_outside_repo_before_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_indexer_env(monkeypatch)
    repo, _head = support.make_repo(tmp_path)
    poison = tmp_path / "outside-index.json"  # real file, sibling of the repo
    poison.write_text("{{{NOT-JSON-POISON", encoding="utf-8")
    monkeypatch.setattr(imp.json, "load", _poisoned_json_load)
    assert imp.main(["--repo", str(repo), "--index", "../outside-index.json"]) == imp.EXIT_VALIDATION


def test_main_rejects_absolute_index_escape_before_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_indexer_env(monkeypatch)
    repo, _head = support.make_repo(tmp_path)
    poison = tmp_path / "absolute-index.json"  # real file outside the repo root
    poison.write_text("{{{NOT-JSON-POISON", encoding="utf-8")
    monkeypatch.setattr(imp.json, "load", _poisoned_json_load)
    assert imp.main(["--repo", str(repo), "--index", str(poison)]) == imp.EXIT_VALIDATION


def test_main_rejects_non_git_repo_before_any_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_indexer_env(monkeypatch)
    plain = tmp_path / "plain-dir"
    plain.mkdir()
    monkeypatch.setattr(imp.json, "load", _poisoned_json_load)
    assert imp.main(["--repo", str(plain)]) == imp.EXIT_VALIDATION
    assert imp.main(["--repo", str(tmp_path / "missing")]) == imp.EXIT_VALIDATION


def test_index_symlink_escape_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_indexer_env(monkeypatch)
    repo, _head = support.make_repo(tmp_path)
    secret = tmp_path / "secret-index.json"
    secret.write_text("{}", encoding="utf-8")
    link_dir = repo / "docs" / "memory" / "escape"
    try:
        link_dir.symlink_to(secret.parent, target_is_directory=True)
    except OSError:
        pytest.skip("OS does not grant symlink creation")
    monkeypatch.setattr(imp.json, "load", _poisoned_json_load)
    rc = imp.main(["--repo", str(repo), "--index", "docs/memory/escape/secret-index.json"])
    assert rc == imp.EXIT_VALIDATION


def test_content_sha256_of_enforces_containment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_indexer_env(monkeypatch)
    repo, _head = support.make_repo(tmp_path)
    inside = repo / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"secret-bytes")
    assert len(imp.content_sha256_of(str(inside), allowed_roots=[repo])) == 64
    with pytest.raises(ValueError, match="outside allowed roots"):
        imp.content_sha256_of(str(outside), allowed_roots=[repo])
    # default fallback roots (cwd/temp) keep direct callers working
    assert len(imp.content_sha256_of(str(outside))) == 64


# ------------------------------------------- authorized flow stays intact


def test_authorized_index_flow_dry_run_still_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    _patch_indexer_env(monkeypatch)
    repo, _head = support.make_repo(tmp_path)
    monkeypatch.setattr(imp, "connect", lambda *a, **k: pytest.fail("must not connect in dry-run"))
    rc = imp.main(["--repo", str(repo)])
    assert rc == imp.EXIT_OK
    out = capsys.readouterr().out
    assert "DRY-RUN: no connection opened, nothing written" in out
    assert "planned_nodes" in out


def test_neo4j_apply_stays_opt_in_and_password_gated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_indexer_env(monkeypatch)
    repo, _head = support.make_repo(tmp_path)
    monkeypatch.setattr(
        imp, "connect", lambda *a, **k: pytest.fail("must not connect without password")
    )
    assert imp.main(["--repo", str(repo), "--apply"]) == imp.EXIT_VALIDATION


def test_hardened_sinks_never_use_shell_true() -> None:
    for relative in (
        "scripts/knowdit_rex_ityfuzz_graph_engine.py",
        "scripts/indexing/index_worktree_to_openclaw_neo4j.py",
    ):
        source = (REPO / relative).read_text(encoding="utf-8")
        assert "shell=True" not in source, relative
