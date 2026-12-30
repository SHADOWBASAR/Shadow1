from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.indexing import move_tree_sitter_probe as mts


def test_probe_contract_is_honest_in_any_environment() -> None:
    result = mts.probe()
    assert result["task_id"] == "PKG-148-TREE-SITTER-MOVE-AST-20261224"
    assert result["fake_parse"] is False
    assert isinstance(result["parse_attempted"], bool)
    assert result["runtime_acceptance"] == "NOT_PERFORMED"


def test_backend_available_means_real_parse_evidence() -> None:
    result = mts.probe()
    if not result["parse_attempted"]:
        assert result["backend"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
        assert result["backend_status"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
        assert result["parsed_sources"] == []
        assert result["totals"] is None
        assert result["has_error"] is None
        assert result["unavailable_reasons"], "unavailable must carry explicit honest reasons"
        return
    assert result["backend"] == "tree_sitter_move"
    assert result["backend_status"] == "TREE_SITTER_MOVE_REAL_PARSE"
    assert result["parser_configured"] is True
    assert result["parsed_sources"], "parse_attempted without parsed sources is a claim without evidence"
    totals = result["totals"]
    assert totals["nodes"] == sum(s["node_count"] for s in result["parsed_sources"])
    assert totals["functions"] == sum(s["function_count"] for s in result["parsed_sources"])
    assert totals["calls"] == sum(s["call_count"] for s in result["parsed_sources"])
    assert totals["nodes"] > 0
    assert totals["functions"] > 0
    assert totals["calls"] > 0
    for source in result["parsed_sources"]:
        assert source["root_type"] == "source_file"
        assert source["node_count"] > 0
        assert source["function_count"] > 0
        assert source["call_count"] > 0
        assert source["has_error"] is False
    assert result["has_error"] is False
    control = result["negative_control"]
    assert control["ok"] is True
    assert control["has_error"] is True
    assert control["error_node_count"] > 0


def test_pypi_binding_is_evidence_only_never_grammar_source() -> None:
    result = mts.probe()
    pypi = result["pypi_tree_sitter_move"]
    assert pypi["attempted"] is True
    grammar = result.get("grammar")
    if grammar:
        assert "site-packages" not in grammar["path"]
        assert grammar["path"].endswith((".so", ".dll"))


def test_worktree_grammar_copy_is_the_primary_skry_object() -> None:
    local_copy = mts.ROOT / ".tree_sitter_cache" / "move.so"
    if not local_copy.is_file():
        pytest.skip("worktree grammar copy not present in this checkout")
    described = mts.describe_binary(local_copy)
    assert described["format"] == "ELF64-x86_64"
    assert described["e_type_name"] == "ET_DYN"
    result = mts.probe()
    grammar = result.get("grammar")
    if grammar:
        assert grammar["sha256"] == mts.sha256_file(local_copy)
        assert grammar["size_bytes"] == local_copy.stat().st_size


@pytest.mark.parametrize("relpath", list(mts.DEFAULT_SOURCE_RELPATHS))
def test_default_sources_are_real_repository_move_modules(relpath: str) -> None:
    path = mts.ROOT / relpath
    assert path.is_file(), relpath
    text = path.read_text(encoding="utf-8", errors="replace")
    assert "module " in text
    assert "fun " in text


def test_extracted_symbols_are_line_bound_when_backend_available() -> None:
    result = mts.probe()
    if not result["parse_attempted"]:
        pytest.skip("Move Tree-sitter backend unavailable here; line-binding cross-check needs a real parse")
    option = next(s for s in result["parsed_sources"] if s["rel_path"].endswith("MoveStdlib/option.move"))
    names = {f["name"] for f in option["functions"]}
    assert {"none", "some", "is_none", "is_some", "contains", "borrow", "extract", "swap"} <= names
    lines = (mts.ROOT / option["rel_path"]).read_text(encoding="utf-8", errors="replace").splitlines()
    for function in option["functions"]:
        row = function["start_row_0based"]
        assert 0 <= row < len(lines)
        assert function["start_line_1based"] == row + 1
        assert "fun" in lines[row] or function["kind"] == "macro_function_definition"
    callees = {c["callee"] for c in option["calls"] if c["callee"]}
    assert "vector::empty" in callees
    assert "vector::singleton" in callees
    assert "is_empty" in callees
    # Macro callees are normalized without the trailing "!" (macro_module_access "assert!").
    assert "assert" in callees


def test_invalid_snippet_is_detected_as_error_when_backend_available() -> None:
    result = mts.probe()
    if not result["parse_attempted"]:
        pytest.skip("Move Tree-sitter backend unavailable here; error detection needs a real parse")
    parser, _info = mts.load_parser()
    control = mts.parse_bytes(parser, mts.INVALID_CONTROL_SOURCE, "invalid-control")
    assert control["has_error"] is True
    assert control["error_node_count"] >= 1
    assert control["node_count"] > 0


def test_missing_explicit_grammar_path_is_reported_not_faked() -> None:
    missing = mts.ROOT / "does" / "not" / "exist.move.so"
    grammar, candidates, errors = mts.resolve_grammar(mts.ROOT, missing)
    assert grammar is None
    assert errors and "exist" in errors[0]
    assert all(item["path"] != str(missing) or item["exists"] is False for item in candidates)
    result = mts.probe(grammar_path=str(missing))
    assert result["parse_attempted"] is False
    assert result["totals"] is None
    assert result["parsed_sources"] == []


def test_implicit_grammar_resolution_collects_load_errors_and_tries_next_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = tmp_path / "broken.so"
    usable = tmp_path / "usable.so"
    broken.write_bytes(b"not an ELF")
    usable.write_bytes(b"fake grammar for mocked loader")
    candidates = [
        {"path": str(broken), "exists": True, "source_hint": "test broken candidate"},
        {"path": str(usable), "exists": True, "source_hint": "test usable candidate"},
    ]
    monkeypatch.setattr(mts, "grammar_candidates", lambda _root: [dict(item) for item in candidates])
    calls = []

    def fake_load(path: Path):
        calls.append(Path(path))
        if Path(path) == broken:
            raise mts.MoveTreeSitterUnavailable("mocked invalid ELF")
        return 0x1234, {"library_path": str(path), "symbol": mts.GRAMMAR_SYMBOL}

    monkeypatch.setattr(mts, "load_grammar_library", fake_load)
    grammar, observed, errors = mts.resolve_grammar(tmp_path)
    assert grammar == usable
    assert calls == [broken, usable]
    assert errors == ["mocked invalid ELF"]
    assert observed[0]["load_error"] == "mocked invalid ELF"
    assert observed[1]["load_verified"] is True


def test_explicit_grammar_load_failure_never_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    explicit = tmp_path / "explicit.so"
    other = tmp_path / "other.so"
    explicit.write_bytes(b"broken")
    other.write_bytes(b"usable")
    monkeypatch.setattr(
        mts,
        "grammar_candidates",
        lambda _root: [{"path": str(other), "exists": True, "source_hint": "fallback"}],
    )
    calls = []

    def fail_explicit(path: Path):
        calls.append(Path(path))
        raise mts.MoveTreeSitterUnavailable("explicit grammar cannot be loaded")

    monkeypatch.setattr(mts, "load_grammar_library", fail_explicit)
    grammar, _candidates, errors = mts.resolve_grammar(tmp_path, explicit)
    assert grammar is None
    assert calls == [explicit]
    assert errors == ["explicit grammar cannot be loaded"]


def test_explicit_relative_grammar_is_resolved_for_check_load_and_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    grammar = tmp_path / "move.so"
    grammar.write_bytes(b"review fixture grammar")
    monkeypatch.chdir(tmp_path)
    calls = []

    def fake_load(path: Path):
        calls.append(Path(path))
        return 0x1234, {"library_path": str(path), "symbol": mts.GRAMMAR_SYMBOL}

    monkeypatch.setattr(mts, "load_grammar_library", fake_load)
    selected, candidates, errors = mts.resolve_grammar(tmp_path, "./move.so")

    assert errors == []
    assert selected == grammar.resolve()
    assert calls == [grammar.resolve()]
    assert candidates[0]["path"] == str(grammar.resolve())
    assert candidates[0]["exists"] is True
    info = mts.grammar_info(Path("./move.so"), source_hint="explicit --grammar path", load_verified=True)
    assert info["path"] == str(grammar.resolve())
    assert str(grammar.resolve()) in info["source_hint"]


def test_ctypes_load_uses_a_private_unique_snapshot_of_the_absolute_grammar_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Contract migration PKG148-CR3: the loader never sees the original path.

    CR1 bound the library load to the resolved absolute grammar path so a
    relative "./move.so" could not be confused with loader search paths.
    CR3 strengthens that contract (documented stronger coverage, no
    weakening): the resolved absolute grammar is captured into a private
    immutable snapshot under a unique path and exactly that snapshot file
    is loaded, hashed and held for the parser lifetime; see the
    parallel-replacement tests below.
    """
    grammar = tmp_path / "move.so"
    payload = b"review fixture grammar"
    grammar.write_bytes(payload)
    monkeypatch.chdir(tmp_path)
    loaded_paths = []

    class FakeLibrary:
        @staticmethod
        def tree_sitter_move():
            return 0x1234

    def fake_load_library(path: str):
        loaded_paths.append(path)
        return FakeLibrary()

    monkeypatch.setattr(mts.ctypes.cdll, "LoadLibrary", fake_load_library)
    pointer, info = mts.load_grammar_library(Path("./move.so"))

    assert pointer == 0x1234
    assert len(loaded_paths) == 1
    snapshot_path = Path(loaded_paths[0])
    original = grammar.resolve()
    # The loader receives one unique private snapshot path, never the original...
    assert str(snapshot_path) != str(original)
    assert snapshot_path.is_absolute()
    assert snapshot_path.is_file()
    # ...and that snapshot is a byte-for-byte copy of the resolved absolute grammar.
    assert snapshot_path.read_bytes() == payload
    assert info["source_grammar_path"] == str(original)
    assert info["library_path"] == str(snapshot_path)
    assert info["snapshot"]["source_path"] == str(original)
    assert info["snapshot"]["snapshot_path"] == str(snapshot_path)
    assert info["snapshot"]["unique_load_path"] is True
    assert info["snapshot"]["sha256"] == hashlib.sha256(payload).hexdigest()
    # The held snapshot stays immutable on disk while the library is in use.
    assert not (snapshot_path.stat().st_mode & 0o222)
    assert any(
        entry.get("snapshot_path") == str(snapshot_path)
        for entry in mts._HELD_GRAMMAR_SNAPSHOTS
    )


def test_grammar_source_hint_binds_selected_explicit_file_and_actual_verification(tmp_path: Path) -> None:
    selected = tmp_path / "custom-move-grammar.so"
    selected.write_bytes(b"custom grammar bytes")
    info = mts.grammar_info(selected, source_hint="explicit --grammar path", load_verified=True)
    hint = info["source_hint"]
    assert "explicit --grammar path" in hint
    assert str(selected) in hint
    assert mts.sha256_file(selected) in hint
    assert "verified in this process" in hint
    assert "SSH-verified" not in hint
    assert info["verification"]["library_load_and_symbol"] == "VERIFIED_IN_THIS_PROCESS"
    assert info["verification"]["remote_ssh"] == "NOT_PERFORMED_BY_THIS_PROBE"


def test_cli_json_output_matches_library_result(tmp_path: Path) -> None:
    script = Path(mts.__file__)
    out_path = tmp_path / "probe.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--json-out", str(out_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode in (0, 3, 4), completed.stderr
    payload = json.loads(out_path.read_text(encoding="utf-8"))
    summary = json.loads(completed.stdout)
    assert summary["parse_attempted"] == payload["parse_attempted"]
    assert payload["fake_parse"] is False
    if payload["parse_attempted"]:
        assert (completed.returncode == 0) == (payload["has_error"] is False and not payload["errors"])
        assert summary["totals"] == payload["totals"]
        assert summary["grammar_sha256"] == payload["grammar"]["sha256"]
        assert summary["negative_control_ok"] is True
    else:
        assert completed.returncode == 3
        assert summary["unavailable_reasons"]


@pytest.mark.parametrize("failure_mode", ["not_ok", "exception"])
def test_negative_control_failure_is_an_error_and_preserves_successful_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], failure_mode: str
) -> None:
    source = tmp_path / "good.move"
    source.write_text("module 0x1::good { fun f() {} }\n", encoding="utf-8")

    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    monkeypatch.setattr(
        mts,
        "load_parser",
        lambda *args, **kwargs: (object(), {
            "grammar": {"path": str(tmp_path / "move.so"), "sha256": "abc123"},
            "language_construction": "review-fixture",
            "language_construction_notes": [],
        }),
    )
    monkeypatch.setattr(mts, "resolve_sources", lambda *args, **kwargs: ([source], []))

    def fake_parse_bytes(_parser, _source, label):
        if label == "invalid-control":
            if failure_mode == "exception":
                raise ValueError("synthetic negative-control exception")
            return {"has_error": False, "error_node_count": 0}
        return {
            "source_bytes": len(_source),
            "has_error": False,
            "node_count": 5,
            "error_node_count": 0,
            "missing_node_count": 0,
            "function_count": 1,
            "call_count": 1,
        }

    monkeypatch.setattr(mts, "parse_bytes", fake_parse_bytes)
    result = mts.probe(tmp_path, pypi_check=False)

    assert result["parse_attempted"] is True
    assert len(result["parsed_sources"]) == 1
    assert result["totals"]["sources"] == 1
    assert result["negative_control"]["ok"] is False
    assert result["status"] == "REAL_PARSE_WITH_ERRORS"
    assert any("negative control" in error for error in result["errors"])
    if failure_mode == "exception":
        assert any("synthetic negative-control exception" in error for error in result["errors"])

    # The CLI must not turn a missing/failed control into exit 0, even if a
    # caller supplies an otherwise successful-looking result.
    cli_result = dict(result)
    cli_result["errors"] = []
    monkeypatch.setattr(mts, "probe", lambda *args, **kwargs: cli_result)
    assert mts.main([]) == 4
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "REAL_PARSE_WITH_ERRORS"
    assert summary["negative_control_ok"] is False


def test_tree_sitter_runtime_version_uses_distribution_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ModuleWithoutVersion:
        pass

    distributions = []

    def fake_version(distribution: str) -> str:
        distributions.append(distribution)
        return "0.25.2"

    monkeypatch.setattr(mts.importlib.metadata, "version", fake_version)
    assert mts.tree_sitter_runtime_version(ModuleWithoutVersion()) == "0.25.2"
    assert distributions == ["tree-sitter"]


def test_resolve_sources_normalizes_absolute_source_paths(tmp_path: Path) -> None:
    source = tmp_path / "module.move"
    source.write_text("module 0x1::m { fun f() {} }\n", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    absolute_with_dotdot = nested / ".." / source.name

    found, missing = mts.resolve_sources(tmp_path, [absolute_with_dotdot])

    assert missing == []
    assert found == [source.resolve()]
    assert found[0].relative_to(tmp_path.resolve()).as_posix() == "module.move"


def test_resolve_sources_normalizes_absolute_path_through_repo_link(tmp_path: Path) -> None:
    real_root = tmp_path / "real-repo"
    real_root.mkdir()
    source = real_root / "module.move"
    source.write_text("module 0x1::m { fun f() {} }\n", encoding="utf-8")
    repo_link = tmp_path / "repo-link"
    try:
        repo_link.symlink_to(real_root, target_is_directory=True)
    except OSError as exc:
        if sys.platform != "win32":
            pytest.skip(f"directory symlinks are unavailable on this host: {exc}")
        # Windows directory junctions provide the same repo-link path
        # semantics without requiring the symlink privilege.
        junction = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(repo_link), str(real_root)],
            check=False,
            capture_output=True,
        )
        if junction.returncode != 0:
            pytest.skip(
                f"neither directory symlink nor junction is available: {exc}; "
                f"mklink exit {junction.returncode}: {junction.stderr.decode(errors='replace').strip()}"
            )

    found, missing = mts.resolve_sources(repo_link, [repo_link / source.name])

    assert missing == []
    assert found == [source.resolve()]
    assert found[0].relative_to(real_root.resolve()).as_posix() == "module.move"


class _FakeLanguage:
    def __init__(self, pointer: int) -> None:
        self.pointer = pointer


def _install_grammar_resolution_fixtures(
    monkeypatch: pytest.MonkeyPatch,
    incompatible: Path,
    compatible: Path,
) -> list[Path]:
    """Install grammar_candidates/load_grammar_library fakes for two candidates."""
    monkeypatch.setattr(
        mts,
        "grammar_candidates",
        lambda _root: [
            {"path": str(incompatible), "exists": True, "source_hint": "test abi-mismatch candidate"},
            {"path": str(compatible), "exists": True, "source_hint": "test compatible candidate"},
        ],
    )
    load_calls: list[Path] = []

    def fake_load(path: Path):
        load_calls.append(Path(path))
        pointer = 0xBAD if Path(path) == incompatible else 0x1234
        return pointer, {"library_path": str(path), "symbol": mts.GRAMMAR_SYMBOL}

    monkeypatch.setattr(mts, "load_grammar_library", fake_load)
    return load_calls


def test_implicit_candidate_is_accepted_only_after_language_and_parser_compatibility_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incompatible = tmp_path / "abi-mismatch.so"
    compatible = tmp_path / "compatible.so"
    incompatible.write_bytes(b"loads but ABI incompatible")
    compatible.write_bytes(b"loads and compatible")
    load_calls = _install_grammar_resolution_fixtures(monkeypatch, incompatible, compatible)

    runtime = object()
    language_calls: list[tuple[object, int]] = []
    parser_calls: list[tuple[object, int]] = []

    def fake_build_language(module, pointer: int):
        language_calls.append((module, pointer))
        return _FakeLanguage(pointer), "review-fixture", []

    def fake_build_parser(module, language: _FakeLanguage):
        parser_calls.append((module, language.pointer))
        if language.pointer == 0xBAD:
            raise mts.MoveTreeSitterUnavailable(
                "tree_sitter 0.24.0 could not attach the Move grammar language; "
                "the grammar ABI may be incompatible: ValueError: Incompatible Language version 15"
            )
        return object()

    monkeypatch.setattr(mts, "build_language", fake_build_language)
    monkeypatch.setattr(mts, "build_parser", fake_build_parser)

    grammar, observed, errors = mts.resolve_grammar(tmp_path, tree_sitter_module=runtime)

    assert grammar == compatible
    assert load_calls == [incompatible, compatible]
    assert language_calls == [(runtime, 0xBAD), (runtime, 0x1234)]
    assert parser_calls == [(runtime, 0xBAD), (runtime, 0x1234)]
    assert len(errors) == 1
    assert str(incompatible) in errors[0]
    assert "compatibility probe" in errors[0]
    assert "Incompatible Language version 15" in errors[0]
    assert observed[0]["load_verified"] is True
    assert observed[0]["compatibility_error"] == errors[0]
    assert "compatibility_verified" not in observed[0]
    assert observed[1]["load_verified"] is True
    assert observed[1]["compatibility_verified"] is True


def test_explicit_grammar_compatibility_failure_never_falls_back_to_other_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    explicit = tmp_path / "explicit-abi.so"
    other = tmp_path / "other.so"
    explicit.write_bytes(b"explicit but ABI incompatible")
    other.write_bytes(b"would be compatible")
    monkeypatch.setattr(
        mts,
        "grammar_candidates",
        lambda _root: [{"path": str(other), "exists": True, "source_hint": "fallback candidate"}],
    )
    load_calls: list[Path] = []

    def fake_load(path: Path):
        load_calls.append(Path(path))
        return 0xBAD, {"library_path": str(path), "symbol": mts.GRAMMAR_SYMBOL}

    monkeypatch.setattr(mts, "load_grammar_library", fake_load)

    class FakeTreeSitter:
        __version__ = "0.24.0"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    language_calls: list[int] = []
    parser_calls: list[int] = []

    def fake_build_language(_module, pointer: int):
        language_calls.append(pointer)
        return _FakeLanguage(pointer), "review-fixture", []

    def fake_build_parser(_module, language: _FakeLanguage):
        parser_calls.append(language.pointer)
        raise mts.MoveTreeSitterUnavailable(
            "tree_sitter 0.24.0 could not attach the Move grammar language; ValueError: Incompatible Language version 15"
        )

    monkeypatch.setattr(mts, "build_language", fake_build_language)
    monkeypatch.setattr(mts, "build_parser", fake_build_parser)

    with pytest.raises(mts.MoveTreeSitterUnavailable) as excinfo:
        mts.load_parser(tmp_path, explicit)

    assert "Incompatible Language version 15" in str(excinfo.value)
    # The explicit --grammar path stays authoritative: exactly one library
    # load and one language/parser construction; no fallback candidate is tried.
    assert load_calls == [explicit]
    assert language_calls == [0xBAD]
    assert parser_calls == [0xBAD]


def test_load_parser_skips_runtime_incompatible_implicit_candidate_and_uses_next(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incompatible = tmp_path / "first-abi-mismatch.so"
    compatible = tmp_path / "second-compatible.so"
    incompatible.write_bytes(b"first candidate loads but is ABI incompatible")
    compatible.write_bytes(b"second candidate loads and is compatible")
    load_calls = _install_grammar_resolution_fixtures(monkeypatch, incompatible, compatible)

    class FakeTreeSitter:
        __version__ = "0.24.0"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    parser_sentinel = object()
    parser_calls: list[int] = []

    def fake_build_language(_module, pointer: int):
        return _FakeLanguage(pointer), "review-fixture", []

    def fake_build_parser(_module, language: _FakeLanguage):
        parser_calls.append(language.pointer)
        if language.pointer == 0xBAD:
            raise mts.MoveTreeSitterUnavailable("ValueError: Incompatible Language version 15")
        return parser_sentinel

    monkeypatch.setattr(mts, "build_language", fake_build_language)
    monkeypatch.setattr(mts, "build_parser", fake_build_parser)

    parser, info = mts.load_parser(tmp_path)

    assert parser is parser_sentinel
    assert load_calls == [incompatible, compatible]
    # 0xBAD is probed and rejected; 0x1234 passes the compatibility probe and
    # is constructed once more by load_parser itself for the returned parser.
    assert parser_calls == [0xBAD, 0x1234, 0x1234]
    assert info["language_construction"] == "review-fixture"
    assert info["library_path"] == str(compatible)
    assert info["grammar"]["path"] == str(compatible.resolve())


def test_grammar_hash_stays_bound_to_the_loaded_copy_when_replaced_after_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CodeRabbit round 2: load and hash must use one immutable grammar copy.

    ``load_grammar_library`` loads content A while ``grammar_info`` used to
    re-read the path afterwards and could therefore hash a parallel
    replacement B.  The probe must hash the same immutable copy it loaded
    and hold that copy for the whole parser lifetime.
    """
    grammar = tmp_path / "move.so"
    payload_a = b"grammar payload A: the bytes really loaded by ctypes"
    payload_b = b"grammar payload B: bytes written by a parallel replacement"
    grammar.write_bytes(payload_a)

    class FakeLibrary:
        @staticmethod
        def tree_sitter_move():
            return 0x1234

    monkeypatch.setattr(mts.ctypes.cdll, "LoadLibrary", lambda _path: FakeLibrary())

    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    monkeypatch.setattr(mts, "build_language", lambda _module, pointer: (_FakeLanguage(pointer), "review-fixture", []))
    monkeypatch.setattr(mts, "build_parser", lambda _module, _language: object())

    parser, info = mts.load_parser(tmp_path, grammar)

    sha_a = hashlib.sha256(payload_a).hexdigest()
    sha_b = hashlib.sha256(payload_b).hexdigest()
    assert parser is not None
    assert info["grammar"]["sha256"] == sha_a
    assert info["grammar"]["size_bytes"] == len(payload_a)
    assert info["grammar"]["sha256_source"] == "load_time_immutable_copy"
    assert info["snapshot"]["sha256"] == sha_a
    assert info["snapshot"]["held_during_parser_use"] is True
    assert "snapshot_bytes" not in info

    # Atomic replacement of the grammar file AFTER the load: os.replace is
    # the atomic swap described by the review finding.
    staged = tmp_path / "move.so.replacement"
    staged.write_bytes(payload_b)
    os.replace(staged, grammar)

    # The already-loaded parser keeps the provenance of the copy that was
    # actually loaded (A) even though the path now serves B.
    assert info["grammar"]["sha256"] == sha_a
    assert mts.sha256_file(grammar) == sha_b
    # Direct grammar_info without a load-bound copy reads the current file
    # (B); only the load-bound snapshot keeps the parser provenance at A.
    assert mts.grammar_info(grammar, load_verified=True)["sha256"] == sha_b
    # A fresh load of the replaced file reports B, proving the binding
    # above is real and not a vacuous constant.
    _second_parser, second_info = mts.load_parser(tmp_path, grammar)
    assert _second_parser is not None
    assert second_info["grammar"]["sha256"] == sha_b

def test_load_grammar_library_loads_a_private_unique_snapshot_not_the_original_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR3 finding 1: LoadLibrary loads a private immutable snapshot.

    The selected grammar file must never be the file the loader maps: the
    bytes are captured once into a private snapshot under a unique
    unguessable path, exactly that snapshot is loaded and hashed, and it
    is held (file, bytes and library handle) for the parser lifetime.
    """
    grammar = tmp_path / "move.so"
    payload = b"grammar payload captured into the private snapshot"
    grammar.write_bytes(payload)
    loaded_paths = []

    class FakeLibrary:
        @staticmethod
        def tree_sitter_move():
            return 0x1234

    def fake_load_library(path: str):
        loaded_paths.append(Path(path))
        return FakeLibrary()

    monkeypatch.setattr(mts.ctypes.cdll, "LoadLibrary", fake_load_library)
    pointer, info = mts.load_grammar_library(grammar)

    assert pointer == 0x1234
    assert len(loaded_paths) == 1
    snapshot_path = loaded_paths[0]
    original = grammar.resolve()
    assert str(snapshot_path) != str(original)
    assert snapshot_path.is_file()
    assert snapshot_path.read_bytes() == payload
    assert info["library_path"] == str(snapshot_path)
    assert info["source_grammar_path"] == str(original)
    assert info["snapshot"]["snapshot_path"] == str(snapshot_path)
    assert info["snapshot"]["source_path"] == str(original)
    assert info["snapshot"]["unique_load_path"] is True
    assert info["snapshot"]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert info["snapshot"]["held_during_parser_use"] is True
    assert not (snapshot_path.stat().st_mode & 0o222)
    assert any(entry["snapshot_path"] == str(snapshot_path) for entry in mts._HELD_GRAMMAR_SNAPSHOTS)


def test_parallel_replacement_at_load_time_keeps_loaded_library_and_hash_on_one_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR3 finding 1: parallel replacement exactly at load time.

    A parallel writer replaces the grammar file while the library load is
    happening.  Loading the original path used to either bind the hash to
    the replacement or refuse the load; loading the private snapshot makes
    loader input and hash input one immutable unit, so the load succeeds
    with a provenance that matches the bytes actually loaded.
    """
    grammar = tmp_path / "move.so"
    payload_a = b"grammar payload A: the bytes captured into the private snapshot"
    payload_b = b"grammar payload B: bytes of a parallel replacement at load time"
    grammar.write_bytes(payload_a)
    loads = []

    class FakeLibrary:
        @staticmethod
        def tree_sitter_move():
            return 0x1234

    def fake_load_library(path: str):
        loads.append(Path(path))
        # Parallel replacement of the ORIGINAL grammar path exactly while
        # the library load happens.
        staged = tmp_path / "move.so.parallel-writer"
        staged.write_bytes(payload_b)
        os.replace(staged, grammar)
        return FakeLibrary()

    monkeypatch.setattr(mts.ctypes.cdll, "LoadLibrary", fake_load_library)
    pointer, info = mts.load_grammar_library(grammar)

    assert pointer == 0x1234
    assert len(loads) == 1
    snapshot_path = loads[0]
    assert str(snapshot_path) != str(grammar.resolve())
    # Hash and loaded file are the same immutable snapshot (A)...
    assert info["snapshot"]["sha256"] == hashlib.sha256(payload_a).hexdigest()
    assert info["snapshot"]["size_bytes"] == len(payload_a)
    assert snapshot_path.read_bytes() == payload_a
    assert snapshot_path.is_file()
    # ...although the original grammar path now serves the replacement (B).
    assert mts.sha256_file(grammar) == hashlib.sha256(payload_b).hexdigest()
    assert info["snapshot"]["source_path"] == str(grammar.resolve())


def test_repeated_loads_use_unique_snapshot_paths_so_a_loader_cache_cannot_serve_stale_libraries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR3 finding 1: unique load paths defeat the glibc dlopen cache.

    glibc caches dlopen results by pathname: after the grammar file at one
    path was replaced, a repeated load of that same path could be served
    from the cache (library A) while the freshly read file hashes as B.
    The probe loads a brand-new unique snapshot path for every load, so a
    path-keyed loader cache is never consulted for a new load.
    """
    grammar = tmp_path / "move.so"
    payload_a = b"first grammar generation"
    payload_b = b"second grammar generation after parallel replacement"
    grammar.write_bytes(payload_a)
    loads = []
    loader_cache = {}
    stale_cache_hits = []

    class FakeLibrary:
        @staticmethod
        def tree_sitter_move():
            return 0x1234

    def fake_load_library(path: str):
        loads.append(Path(path))
        if path in loader_cache:
            # A path-keyed loader cache would now serve the previously
            # mapped (stale) library instead of the current file content.
            stale_cache_hits.append(path)
            return loader_cache[path]
        loader_cache[path] = FakeLibrary()
        return loader_cache[path]

    monkeypatch.setattr(mts.ctypes.cdll, "LoadLibrary", fake_load_library)
    first_pointer, first_info = mts.load_grammar_library(grammar)

    staged = tmp_path / "move.so.replacement"
    staged.write_bytes(payload_b)
    os.replace(staged, grammar)
    second_pointer, second_info = mts.load_grammar_library(grammar)

    assert first_pointer == 0x1234
    assert second_pointer == 0x1234
    assert len(loads) == 2
    # Every load receives its own unique path...
    assert str(loads[0]) != str(loads[1])
    # ...so the path-keyed cache is never consulted for a new load.
    assert stale_cache_hits == []
    # Each load is bound to exactly the generation it captured, and both
    # snapshots stay held for the parser lifetime.
    assert first_info["snapshot"]["sha256"] == hashlib.sha256(payload_a).hexdigest()
    assert second_info["snapshot"]["sha256"] == hashlib.sha256(payload_b).hexdigest()
    assert loads[0].read_bytes() == payload_a
    assert loads[1].read_bytes() == payload_b
    assert loads[0].is_file()
    assert loads[1].is_file()


def test_load_parser_reports_checked_candidates_and_rejection_reasons_for_a_successful_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR3 finding 2: a successful fallback keeps its diagnostics.

    The checked candidate list and the rejection reasons of the earlier,
    rejected candidate are carried into separate diagnostic fields of the
    parser info; they are selection facts, never parse errors.
    """
    incompatible = tmp_path / "first-abi-mismatch.so"
    compatible = tmp_path / "second-compatible.so"
    incompatible.write_bytes(b"first candidate loads but is ABI incompatible")
    compatible.write_bytes(b"second candidate loads and is compatible")
    load_calls = _install_grammar_resolution_fixtures(monkeypatch, incompatible, compatible)

    class FakeTreeSitter:
        __version__ = "0.24.0"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    parser_sentinel = object()

    def fake_build_language(_module, pointer: int):
        return _FakeLanguage(pointer), "review-fixture", []

    def fake_build_parser(_module, language: _FakeLanguage):
        if language.pointer == 0xBAD:
            raise mts.MoveTreeSitterUnavailable("ValueError: Incompatible Language version 15")
        return parser_sentinel

    monkeypatch.setattr(mts, "build_language", fake_build_language)
    monkeypatch.setattr(mts, "build_parser", fake_build_parser)

    parser, info = mts.load_parser(tmp_path)

    assert parser is parser_sentinel
    assert load_calls == [incompatible, compatible]
    checked = info["grammar_candidates_checked"]
    assert [item["path"] for item in checked] == [str(incompatible), str(compatible)]
    reasons = info["grammar_rejection_reasons"]
    assert len(reasons) == 1
    assert str(incompatible) in reasons[0]
    assert "compatibility probe" in reasons[0]
    assert "Incompatible Language version 15" in reasons[0]
    assert checked[0]["compatibility_error"] == reasons[0]
    assert checked[0]["load_verified"] is True
    assert checked[1]["load_verified"] is True
    assert checked[1]["compatibility_verified"] is True
    assert info["grammar_fallback_used"] is True
    # The rejection reasons are selection diagnostics, not parse errors:
    # they must not surface under any error key of the parser info.
    assert "errors" not in info
    assert info["grammar_fallback_policy"]


def test_load_parser_failure_attaches_checked_candidates_and_rejection_reasons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR3 finding 2: a failed search keeps structured diagnostics.

    When no candidate is usable, the raised MoveTreeSitterUnavailable
    carries the checked candidate list and every rejection reason as
    instance attributes so reporters can show them as separate
    diagnostics instead of parsing one long message string.
    """
    broken = tmp_path / "broken.so"
    empty = tmp_path / "empty.so"
    broken.write_bytes(b"broken candidate")
    empty.write_bytes(b"")
    candidates = [
        {"path": str(broken), "exists": True, "source_hint": "test broken candidate"},
        {"path": str(empty), "exists": True, "source_hint": "test empty candidate"},
    ]
    monkeypatch.setattr(mts, "grammar_candidates", lambda _root: [dict(item) for item in candidates])

    def fake_load(path: Path):
        raise mts.MoveTreeSitterUnavailable("mocked invalid ELF for " + str(path))

    monkeypatch.setattr(mts, "load_grammar_library", fake_load)

    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )

    with pytest.raises(mts.MoveTreeSitterUnavailable) as excinfo:
        mts.load_parser(tmp_path)

    error = excinfo.value
    assert "no usable Move grammar candidate" in str(error)
    checked = error.grammar_candidates_checked
    assert [item["path"] for item in checked] == [str(broken), str(empty)]
    reasons = error.grammar_rejection_reasons
    assert len(reasons) == 2
    assert reasons[0] == "mocked invalid ELF for " + str(broken)
    assert "not a non-empty regular file" in reasons[1]
    assert str(empty) in reasons[1]
    assert checked[0]["load_error"] == reasons[0]


def test_probe_carries_fallback_diagnostics_without_turning_them_into_parse_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR3 finding 2: a successful fallback probe stays successful.

    The probe reports the checked candidates and the rejection reasons of
    the rejected earlier candidate in its own diagnostic fields; those
    reasons must not enter errors, unavailable_reasons or the status.
    """
    source = tmp_path / "good.move"
    source.write_text("module 0x1::good { fun f() {} }\n", encoding="utf-8")

    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    incompatible = tmp_path / "first-abi-mismatch.so"
    compatible = tmp_path / "second-compatible.so"
    rejection = (
        str(incompatible) + " loads and exports tree_sitter_move but failed the "
        "build_language+build_parser compatibility probe with the bound py-tree-sitter runtime: "
        "ValueError: Incompatible Language version 15"
    )
    parser_sentinel = object()

    def fake_load_parser(*args: object, **kwargs: object):
        return parser_sentinel, {
            "grammar": {"path": str(compatible), "sha256": "cafe1234"},
            "language_construction": "review-fixture",
            "language_construction_notes": [],
            "grammar_candidates_checked": [
                {"path": str(incompatible), "exists": True, "load_verified": True, "compatibility_error": rejection},
                {"path": str(compatible), "exists": True, "load_verified": True, "compatibility_verified": True},
            ],
            "grammar_rejection_reasons": [rejection],
            "grammar_fallback_used": True,
        }

    monkeypatch.setattr(mts, "load_parser", fake_load_parser)
    monkeypatch.setattr(mts, "resolve_sources", lambda *args, **kwargs: ([source], []))

    def fake_parse_bytes(_parser, source_bytes, label):
        if label == "invalid-control":
            return {
                "source_bytes": len(source_bytes),
                "has_error": True,
                "error_node_count": 2,
                "missing_node_count": 0,
                "node_count": 6,
                "function_count": 0,
                "call_count": 0,
            }
        return {
            "source_bytes": len(source_bytes),
            "has_error": False,
            "error_node_count": 0,
            "missing_node_count": 0,
            "node_count": 8,
            "function_count": 1,
            "call_count": 1,
        }

    monkeypatch.setattr(mts, "parse_bytes", fake_parse_bytes)
    result = mts.probe(tmp_path, pypi_check=False)

    assert result["parse_attempted"] is True
    assert result["parser_configured"] is True
    assert result["grammar_candidates_checked"][0]["compatibility_error"] == rejection
    assert result["grammar_candidates_checked"][1]["compatibility_verified"] is True
    assert result["grammar_rejection_reasons"] == [rejection]
    assert result["grammar_fallback_used"] is True
    # The successful fallback is a diagnostic, never a parse error:
    assert result["errors"] == []
    assert result["unavailable_reasons"] == []
    assert result["status"] == "REAL_PARSE_OK"
    assert result["backend"] == "tree_sitter_move"
    assert result["backend_status"] == "TREE_SITTER_MOVE_REAL_PARSE"


def test_probe_carries_checked_candidates_and_rejection_reasons_when_no_grammar_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR3 finding 2: failed searches keep structured diagnostics too.

    When load_parser raises, the probe takes the checked candidate list
    and the rejection reasons from the exception attributes into its own
    diagnostic fields, next to (not instead of) the explicit error.
    """
    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    checked = [{"path": "C:/nowhere/move.so", "exists": True, "load_error": "mocked invalid ELF"}]
    reasons = ["C:/nowhere/move.so: mocked invalid ELF"]

    def failing_load_parser(*args: object, **kwargs: object):
        error = mts.MoveTreeSitterUnavailable(
            "no usable Move grammar candidate (searched: C:/nowhere/move.so); C:/nowhere/move.so: mocked invalid ELF"
        )
        error.grammar_candidates_checked = checked
        error.grammar_rejection_reasons = reasons
        raise error

    monkeypatch.setattr(mts, "load_parser", failing_load_parser)
    result = mts.probe(tmp_path, pypi_check=False)

    assert result["parse_attempted"] is False
    assert result["status"] == "BACKEND_UNAVAILABLE_HONEST"
    assert result["grammar_candidates_checked"] == checked
    assert result["grammar_rejection_reasons"] == reasons
    assert result["errors"], "the failure itself must stay an explicit error"
    assert any("no usable Move grammar candidate" in error for error in result["errors"])
    assert result["unavailable_reasons"]

def test_probe_no_parse_with_loaded_grammar_is_its_own_success_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR4 finding 1: loadable grammar + parse=False is not unavailable.

    The grammar really loaded in this process, so a no-parse probe reports
    its own success status TREE_SITTER_MOVE_LOADABLE_NO_PARSE instead of
    BACKEND_UNAVAILABLE_HONEST, with parse_attempted=False and no AST
    evidence at all (no parsed_sources, no totals, no has_error claim).
    """
    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )

    def fake_load_parser(*args: object, **kwargs: object):
        return object(), {
            "grammar": {"path": str(tmp_path / "move.so"), "sha256": "cafe1234"},
            "language_construction": "review-fixture",
            "language_construction_notes": [],
            "grammar_candidates_checked": [],
            "grammar_rejection_reasons": [],
            "grammar_fallback_used": False,
        }

    monkeypatch.setattr(mts, "load_parser", fake_load_parser)
    result = mts.probe(tmp_path, pypi_check=False, parse=False)

    assert result["parser_configured"] is True
    assert result["parse_attempted"] is False
    assert result["status"] == "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"
    assert result["backend_status"] == "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"
    # No AST evidence is produced or implied:
    assert result["parsed_sources"] == []
    assert result["totals"] is None
    assert result["has_error"] is None
    assert result["negative_control"] is None
    assert result["fake_parse"] is False
    assert result["runtime_acceptance"] == "NOT_PERFORMED"
    assert any("parse disabled by caller" in reason for reason in result["unavailable_reasons"])
    # main() finalizes the probe result a second time; the dedicated
    # success status must survive that repeated finalization.
    refinalized = mts._finalize_result(dict(result))
    assert refinalized["status"] == "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"
    assert refinalized["parse_attempted"] is False


def test_probe_no_parse_without_loadable_grammar_stays_honestly_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR4 finding 1 guard: the dedicated status needs a real load.

    With no loadable grammar the no-parse probe keeps reporting
    BACKEND_UNAVAILABLE_HONEST; TREE_SITTER_MOVE_LOADABLE_NO_PARSE stays
    reserved for a grammar that really loaded in this process.
    """
    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )

    def failing_load_parser(*args: object, **kwargs: object):
        raise mts.MoveTreeSitterUnavailable("no usable Move grammar candidate (searched: C:/nowhere/move.so)")

    monkeypatch.setattr(mts, "load_parser", failing_load_parser)
    result = mts.probe(tmp_path, pypi_check=False, parse=False)

    assert result["parse_attempted"] is False
    assert result["parser_configured"] is False
    assert result["status"] == "BACKEND_UNAVAILABLE_HONEST"
    assert result["backend_status"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
    assert result["errors"], "the failed load itself must stay an explicit error"


def test_cli_no_parse_reports_loadable_success_without_parse_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """PKG148-CR4 finding 1 CLI: --no-parse claims no parse evidence (exit 3)

    The CLI never turns a disabled parse into parse evidence, but the
    printed summary carries the dedicated loadable success status instead
    of an unavailable claim.
    """
    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )

    def fake_load_parser(*args: object, **kwargs: object):
        return object(), {
            "grammar": {"path": str(tmp_path / "move.so"), "sha256": "cafe1234"},
            "language_construction": "review-fixture",
            "language_construction_notes": [],
            "grammar_candidates_checked": [],
            "grammar_rejection_reasons": [],
            "grammar_fallback_used": False,
        }

    monkeypatch.setattr(mts, "load_parser", fake_load_parser)
    assert mts.main(["--no-parse"]) == 3
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"
    assert summary["parse_attempted"] is False
    assert summary["totals"] is None
    assert summary["backend_status"] == "TREE_SITTER_MOVE_LOADABLE_NO_PARSE"


def test_successful_grammar_snapshots_stay_usable_and_are_released_at_process_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR4 finding 2: held snapshots are cleaned up at process end.

    A successful load keeps the private snapshot on disk and held for the
    whole parser lifetime (nothing is deleted early while a parser built
    from it can still be used); the process-end release then frees every
    loaded library handle first (a Windows loader handle keeps the file
    undeletable) and unlinks the held snapshot files and the private
    snapshot directory.
    """
    grammar = tmp_path / "move.so"
    payload = b"grammar payload held until process end"
    grammar.write_bytes(payload)
    freed: list[object] = []

    class FakeHeldLibrary:
        _handle = 0x1234

        @staticmethod
        def tree_sitter_move():
            return 0x1234

    library_instance = FakeHeldLibrary()
    monkeypatch.setattr(mts.ctypes.cdll, "LoadLibrary", lambda _path: library_instance)
    monkeypatch.setattr(mts, "_free_grammar_library_handle", lambda library: freed.append(library))

    pointer, info = mts.load_grammar_library(grammar)
    snapshot_path = Path(info["snapshot"]["snapshot_path"])

    assert pointer == 0x1234
    assert info["snapshot"]["cleaned_up_at_process_end"] is True
    # While the parser is in use the snapshot stays available on disk...
    assert snapshot_path.is_file()
    assert snapshot_path.read_bytes() == payload
    assert any(entry["snapshot_path"] == str(snapshot_path) for entry in mts._HELD_GRAMMAR_SNAPSHOTS)

    # ...and the process-end release cleans everything up, handles first.
    mts._release_held_grammar_snapshots()

    assert library_instance in freed
    assert not snapshot_path.exists()
    assert not snapshot_path.parent.exists()
    assert mts._HELD_GRAMMAR_SNAPSHOTS == []
    # Idempotent: a repeated run (for example a double registration) stays
    # silent and changes nothing.
    mts._release_held_grammar_snapshots()
    assert mts._HELD_GRAMMAR_SNAPSHOTS == []


def test_process_exit_cleans_up_successful_private_grammar_snapshots(tmp_path: Path) -> None:
    """PKG148-CR4 finding 2: the real process end cleans the snapshots up.

    A child process performs one successful grammar load through the real
    ``load_grammar_library`` (only the loader call is mocked), prints the
    private snapshot path while the snapshot is still held, and exits; the
    parent observes afterwards that the snapshot file and the private
    snapshot directory are gone without any explicit cleanup call, proving
    the registered process-exit hook.
    """
    grammar = tmp_path / "move.so"
    grammar.write_bytes(b"child process grammar payload")
    repo_root = Path(mts.__file__).resolve().parents[2]
    child = tmp_path / "child_successful_load.py"
    child.write_text(
        "\n".join(
            [
                "import json",
                "import sys",
                "from pathlib import Path",
                f"sys.path.insert(0, {str(repo_root)!r})",
                "from scripts.indexing import move_tree_sitter_probe as mts",
                "",
                "class FakeLibrary:",
                "    @staticmethod",
                "    def tree_sitter_move():",
                "        return 0x1234",
                "",
                "mts.ctypes.cdll.LoadLibrary = lambda _path: FakeLibrary()",
                "pointer, info = mts.load_grammar_library(Path(sys.argv[1]))",
                "assert pointer == 0x1234, pointer",
                "snapshot_path = info['snapshot']['snapshot_path']",
                "assert Path(snapshot_path).is_file(), snapshot_path",
                "print(json.dumps({'snapshot_path': snapshot_path}))",
            ]
        ),
        encoding="utf-8",
    )
    completed = subprocess.run(
        [sys.executable, str(child), str(grammar)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    snapshot_path = Path(payload["snapshot_path"])
    assert snapshot_path.is_absolute()
    # The child held the snapshot while it was alive; after the process
    # ended the registered exit hook removed the file and the directory.
    assert not snapshot_path.exists()
    assert not snapshot_path.parent.exists()


@pytest.mark.parametrize(
    "temp_failure",
    [PermissionError(13, "Permission denied"), OSError(28, "No space left on device")],
    ids=["unwritable-temp", "full-temp"],
)
def test_snapshot_directory_failure_is_honest_unavailable_not_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, temp_failure: OSError
) -> None:
    """PKG148-CR5: an unwritable or full system temp directory stays honest.

    ``mkdtemp`` cannot create the private grammar snapshot directory: the
    capture converts that ``OSError`` into ``MoveTreeSitterUnavailable``
    with the honest OS reason (chained as ``__cause__``) instead of
    letting a raw ``OSError`` traceback escape, and no snapshot path is
    left behind.
    """
    grammar = tmp_path / "move.so"
    payload = b"grammar payload that never reaches a snapshot file"
    grammar.write_bytes(payload)
    monkeypatch.setattr(mts, "_GRAMMAR_SNAPSHOT_DIR", None)

    def failing_mkstemp(*args: object, **kwargs: object) -> str:
        raise temp_failure

    monkeypatch.setattr(mts.tempfile, "mkdtemp", failing_mkstemp)

    with pytest.raises(mts.MoveTreeSitterUnavailable) as excinfo:
        mts._write_private_grammar_snapshot(grammar)

    message = str(excinfo.value)
    assert "cannot create the private grammar snapshot directory" in message
    assert type(temp_failure).__name__ in message
    assert str(temp_failure) in message
    assert excinfo.value.__cause__ is temp_failure
    # The failed capture never touched the grammar source file.
    assert grammar.read_bytes() == payload


def test_snapshot_file_creation_failure_is_honest_and_leaves_no_partial_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR5: ``os.open`` failing in the snapshot directory stays honest.

    The private snapshot directory exists, but creating the snapshot file
    fails (unwritable directory): the ``OSError`` is converted into
    ``MoveTreeSitterUnavailable`` with the honest OS reason, and the
    exclusive creation leaves no partial snapshot file behind.
    """
    snapshot_dir = tmp_path / "private-snapshot-dir"
    snapshot_dir.mkdir()
    monkeypatch.setattr(mts, "_GRAMMAR_SNAPSHOT_DIR", snapshot_dir)
    grammar = tmp_path / "move.so"
    payload = b"grammar payload blocked by an unwritable snapshot directory"
    grammar.write_bytes(payload)
    real_open = os.open

    def unwritable_snapshot_open(path: object, flags: int, *args: object, **kwargs: object) -> int:
        if Path(path).parent == snapshot_dir:
            raise PermissionError(13, "Permission denied")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(mts.os, "open", unwritable_snapshot_open)

    with pytest.raises(mts.MoveTreeSitterUnavailable) as excinfo:
        mts._write_private_grammar_snapshot(grammar)

    message = str(excinfo.value)
    assert "cannot create the private grammar snapshot file" in message
    assert str(snapshot_dir) in message
    assert "PermissionError: [Errno 13] Permission denied" in message
    assert isinstance(excinfo.value.__cause__, PermissionError)
    # Exclusive creation failure leaves no partial snapshot file, and the
    # grammar source file is never modified by the failed capture.
    assert list(snapshot_dir.iterdir()) == []
    assert grammar.read_bytes() == payload


def test_snapshot_fsync_failure_discards_the_partial_file_and_stays_honest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR5: a full disk at ``fsync`` discards the partial snapshot.

    The snapshot file was created and its bytes handed to the OS when the
    disk runs full at ``fsync``: the partially written snapshot file is
    discarded and the ``OSError`` is reported as
    ``MoveTreeSitterUnavailable`` with the honest OS reason, never as a
    raw ``OSError`` traceback.
    """
    snapshot_dir = tmp_path / "private-snapshot-dir"
    snapshot_dir.mkdir()
    monkeypatch.setattr(mts, "_GRAMMAR_SNAPSHOT_DIR", snapshot_dir)
    grammar = tmp_path / "move.so"
    payload = b"grammar payload that is only partially written to the snapshot"
    grammar.write_bytes(payload)

    def full_disk_fsync(fd: int) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(mts.os, "fsync", full_disk_fsync)

    with pytest.raises(mts.MoveTreeSitterUnavailable) as excinfo:
        mts._write_private_grammar_snapshot(grammar)

    message = str(excinfo.value)
    assert "cannot write the private grammar snapshot file" in message
    assert "the partial snapshot was discarded" in message
    assert "OSError: [Errno 28] No space left on device" in message
    assert isinstance(excinfo.value.__cause__, OSError)
    # The partially written snapshot file was discarded, so no partial
    # grammar snapshot is left behind, and the grammar source file itself
    # was never modified.
    assert list(snapshot_dir.iterdir()) == []
    assert grammar.read_bytes() == payload


def test_probe_reports_a_full_temp_directory_as_backend_unavailable_honest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PKG148-CR5: a full system temp directory yields the honest status.

    End to end through ``probe``: when the private snapshot directory
    cannot be created because the system temp directory is full, the
    grammar candidate fails honestly, the detailed OS reason stays
    visible in ``errors`` and ``grammar_rejection_reasons``, and the
    probe reports ``BACKEND_UNAVAILABLE_HONEST`` instead of letting a
    raw ``OSError`` traceback escape to the caller.
    """
    grammar = tmp_path / "move.so"
    grammar.write_bytes(b"grammar payload blocked by a full system temp directory")
    candidates = [{"path": str(grammar), "exists": True, "source_hint": "test candidate"}]
    monkeypatch.setattr(mts, "grammar_candidates", lambda _root: [dict(item) for item in candidates])

    class FakeTreeSitter:
        __version__ = "review-fixture"
        __file__ = "review-fixture-tree-sitter"

    monkeypatch.setattr(
        mts.importlib,
        "import_module",
        lambda name: FakeTreeSitter if name == "tree_sitter" else (_ for _ in ()).throw(ModuleNotFoundError(name)),
    )
    monkeypatch.setattr(mts, "_GRAMMAR_SNAPSHOT_DIR", None)

    def full_disk_mkstemp(*args: object, **kwargs: object) -> str:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(mts.tempfile, "mkdtemp", full_disk_mkstemp)

    result = mts.probe(tmp_path, pypi_check=False, parse=False)

    assert result["parse_attempted"] is False
    assert result["parser_configured"] is False
    assert result["status"] == "BACKEND_UNAVAILABLE_HONEST"
    assert result["backend"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
    assert result["fake_parse"] is False
    # The OS-level snapshot failure stays an explicit error with the
    # honest OS reason; it never disappears behind the generic summary.
    assert any("cannot create the private grammar snapshot directory" in error for error in result["errors"])
    rejection = result["grammar_rejection_reasons"][0]
    assert "cannot create the private grammar snapshot directory" in rejection
    assert "No space left on device" in rejection
    assert result["grammar_candidates_checked"][0]["load_error"] == rejection
    assert any("no loadable Move grammar shared object" in reason for reason in result["unavailable_reasons"])
