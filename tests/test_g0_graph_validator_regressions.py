"""Offline regressions for the G0 graph-data manifest validator.

Every target host, SSH process, Arrow probe and receipt is a local fake or a
pytest temporary file.  No production database, VM, service or network is used.
The tests assert fail-closed status, summary.all_ok and CLI exit codes without
turning simulated results into live evidence.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import validate_g0_graph_data_manifest as validator


CORPUS_PATH = "/isolated/corpus.jsonl.gz"
LBUG_DB_PATH = "/isolated/memory/ladybug_cpg_v27.lbug"
WRITE_GENERATION_PATH = "/isolated/memory/ladybug_cpg_v27.write.generation"
RECEIPT_PATH = "/isolated/memory/jetson_latest/jetson_delivery_receipt.json"
ARROW_PATH = "/isolated/memory/lbug_l2_w1_w10.arrow"


class FakeRunner(validator.Runner):
    """Controllable read-only test double; never opens a host connection."""

    def __init__(
        self,
        *,
        present=True,
        texts=None,
        arrow_payload=None,
        arrow_rc=0,
        arrow_err="",
        line_result=(0, "0\n", ""),
        sha_value="corpus-digest",
        size_value=1,
    ):
        self.present = present
        self.texts = dict(texts or {})
        self.arrow_payload = arrow_payload
        self.arrow_rc = arrow_rc
        self.arrow_err = arrow_err
        self.line_result = line_result
        self.sha_value = sha_value
        self.size_value = size_value
        self.exists_calls = []
        self.commands = []
        self.python_calls = []

    def exists(self, path):
        self.exists_calls.append(path)
        if self.present is None or isinstance(self.present, bool):
            return self.present
        return path in self.present

    def read_text(self, path):
        return self.texts.get(path)

    def run_python(self, python, script, args=()):
        self.python_calls.append((python, script, tuple(args)))
        out = "" if self.arrow_payload is None else json.dumps(self.arrow_payload)
        return self.arrow_rc, out, self.arrow_err

    def run(self, cmd):
        self.commands.append(cmd)
        if isinstance(self.line_result, BaseException):
            raise self.line_result
        return self.line_result

    def corpus_lines(self, path):
        # Exercise the production pipefail/rc logic with the fake transport.
        return super().corpus_lines(path)

    def sha256(self, path):
        return self.sha_value

    def size(self, path):
        return self.size_value


def _one(results, check_id):
    matches = [result for result in results if result["id"] == check_id]
    assert len(matches) == 1, (check_id, results)
    return matches[0]


def _corpus_manifest(expected=3):
    return {
        "corpus_373740": {
            "canonical_path": CORPUS_PATH,
            "sha256": "corpus-digest",
            "jsonl_line_count": expected,
        }
    }


def _arrow_manifest():
    return {
        "graph_ring_files": {
            "lbug_l2_w1_w10.arrow": {"canonical": ARROW_PATH},
        },
        "arrow_readers": {
            "lbug_l2_w1_w10_arrow": {
                "rows": 2,
                "cols": 2,
                "schema": ["target", "w_predicate"],
            }
        },
    }


def _generation_manifest():
    return {
        "graph_ring_files": {
            "ladybug_cpg_v27.lbug": {"canonical": LBUG_DB_PATH},
        },
        "generations": {
            "ladybug_write_generation": {"committed_generation": 5},
        },
        "leontief_ucb": {
            "jetson_receipt": {
                "ersin5": {"generation": 101, "generation_id": "gen-a"},
                "eb": {"generation": 202, "generation_id": "gen-b"},
            }
        },
    }


def _generation_runner(receipt_text, *, present=True):
    return FakeRunner(
        present=present,
        texts={
            WRITE_GENERATION_PATH: json.dumps({"committed_generation": 5}),
            RECEIPT_PATH: receipt_text,
        },
    )


def _valid_manifest(expected_lines=1):
    """Minimal manifest satisfying the nested contract (MANIFEST_SCHEMA)."""
    manifest = _corpus_manifest(expected=expected_lines)
    manifest["schema"] = validator.MANIFEST_SCHEMA_ID
    manifest["canonical_paths"] = {
        "graph_ring_dir": "/isolated/memory",
        "repo_memory_dir": "/isolated/repo/docs/memory",
        "corpus_dir": "/isolated/corpus",
    }
    manifest["graph_ring_files"] = {
        "ladybug_cpg_v27.lbug": {"canonical": LBUG_DB_PATH},
    }
    manifest["arrow_readers"] = {}
    manifest["generations"] = {
        "ladybug_write_generation": {"committed_generation": 5},
    }
    manifest["leontief_ucb"] = {
        "jetson_receipt": {
            "ersin5": {"generation": 101, "generation_id": "gen-a"},
            "eb": {"generation": 202, "generation_id": "gen-b"},
        }
    }
    return manifest


def _write_main_manifest(root: Path, expected_lines=1):
    root.mkdir(parents=True, exist_ok=True)
    path = root / "manifest.json"
    path.write_text(json.dumps(_valid_manifest(expected_lines=expected_lines)), encoding="utf-8")
    return path


@pytest.mark.parametrize("method_name", ["run", "run_python"])
def test_ssh_requires_preprovisioned_host_keys_and_noninteractive_identities(
    monkeypatch, method_name
):
    calls = []

    def fake_subprocess_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(validator.subprocess, "run", fake_subprocess_run)
    runner = validator.Runner(host="isolated-vm", user="reader", key="isolated-key")
    if method_name == "run":
        assert runner.run("true")[0] == 0
    else:
        assert runner.run_python("python3", "print('offline')", ("a b",))[0] == 0

    assert len(calls) == 1
    argv = calls[0][0]
    options = [argv[index + 1] for index, value in enumerate(argv[:-1]) if value == "-o"]
    assert "StrictHostKeyChecking=yes" in options
    assert "BatchMode=yes" in options
    assert "IdentitiesOnly=yes" in options
    assert "StrictHostKeyChecking=no" not in options
    assert "StrictHostKeyChecking=accept-new" not in options
    assert not any(option.startswith("UserKnownHostsFile=") for option in options)
    assert argv[argv.index("-i") + 1] == "isolated-key"


def test_expected_absent_requires_real_absence_and_allows_all_ok():
    path = "/isolated/memory/documented-absent.db"
    manifest = {
        "graph_ring_files": {
            "documented-absent.db": {
                "canonical": path,
                "role": "offline fixture",
                "eb": {"present": False},
            }
        }
    }
    runner = FakeRunner(present=False)
    results = []
    validator.check_files(manifest, runner, "eb", results)

    assert _one(results, "file:documented-absent.db")["status"] == "EXPECTED_ABSENT"
    assert runner.exists_calls == [path]
    assert validator.summarize(results)["all_ok"] is True


def test_expected_absent_becomes_fail_when_file_is_present():
    path = "/isolated/memory/documented-absent.db"
    manifest = {
        "graph_ring_files": {
            "documented-absent.db": {
                "canonical": path,
                "eb": {"present": False},
            }
        }
    }
    runner = FakeRunner(present=True)
    results = []
    validator.check_files(manifest, runner, "eb", results)

    result = _one(results, "file:documented-absent.db")
    assert result["status"] == "FAIL"
    assert result["actual"] == "present"
    assert runner.exists_calls == [path]
    assert validator.summarize(results)["all_ok"] is False


def test_expected_absent_rejects_unknown_existence():
    path = "/isolated/memory/documented-absent.db"
    manifest = {
        "graph_ring_files": {
            "documented-absent.db": {
                "canonical": path,
                "eb": {"present": False},
            }
        }
    }
    runner = FakeRunner(present=None)
    results = []
    validator.check_files(manifest, runner, "eb", results)

    result = _one(results, "file:documented-absent.db")
    assert result["status"] == "FAIL"
    assert result["actual"] == "unknown"
    assert result["status"] != "EXPECTED_ABSENT"
    assert validator.summarize(results)["all_ok"] is False


def test_corpus_valid_line_count_is_positive_pass():
    runner = FakeRunner(line_result=(0, "3\n", ""))
    results = []
    validator.check_corpus(_corpus_manifest(expected=3), runner, results)

    assert _one(results, "corpus:lines")["status"] == "PASS"
    assert _one(results, "corpus:lines")["actual"] == 3
    assert validator.summarize(results)["all_ok"] is True
    assert "pipefail" in runner.commands[0]


def test_corpus_real_zero_is_measured_zero_but_not_all_ok():
    runner = FakeRunner(line_result=(0, "0\n", ""))
    results = []
    validator.check_corpus(_corpus_manifest(expected=3), runner, results)

    result = _one(results, "corpus:lines")
    assert result["status"] == "MEASURED_ZERO"
    assert result["actual"] == 0
    assert validator.summarize(results)["all_ok"] is False


@pytest.mark.parametrize(
    "line_result",
    [(1, "0\n", "gzip: invalid compressed data"), OSError("process spawn failed")],
)
def test_gzip_or_wc_failure_is_fail_with_none_never_measured_zero(line_result):
    runner = FakeRunner(line_result=line_result)
    results = []
    validator.check_corpus(_corpus_manifest(expected=3), runner, results)

    result = _one(results, "corpus:lines")
    assert result["status"] == "FAIL"
    assert result["actual"] is None
    assert not any(item["status"] == "MEASURED_ZERO" for item in results)
    assert validator.summarize(results)["all_ok"] is False


def test_expected_zero_can_be_all_ok_but_unexpected_zero_cannot():
    expected_zero = validator.res("zero:expected", "test", "MEASURED_ZERO", 0, 0)
    unexpected_zero = validator.res("zero:unexpected", "test", "MEASURED_ZERO", 1, 0)
    assert validator.summarize([expected_zero])["all_ok"] is True
    assert validator.summarize([unexpected_zero])["all_ok"] is False


def test_arrow_declared_schema_and_w11_absence_pass():
    payload = {
        ARROW_PATH: {
            "rows": 2,
            "columns": ["target", "w_predicate"],
            "w_predicate": {"W1_TEST": 2},
        }
    }
    results = []
    validator.check_arrow(_arrow_manifest(), FakeRunner(arrow_payload=payload), "python3", results)

    assert _one(results, "arrow:lbug_l2_w1_w10.arrow")["status"] == "PASS"
    assert _one(results, "arrow:lbug_l2_w1_w10.arrow:schema")["status"] == "PASS"
    assert _one(results, "arrow:W11_separate_predicate")["status"] == "EXPECTED_ABSENT"
    assert validator.summarize(results)["all_ok"] is True


def test_arrow_missing_w_predicate_fails_schema_and_emits_explicit_w11_failure():
    payload = {ARROW_PATH: {"rows": 2, "columns": ["target"]}}
    results = []
    validator.check_arrow(_arrow_manifest(), FakeRunner(arrow_payload=payload), "python3", results)

    schema = _one(results, "arrow:lbug_l2_w1_w10.arrow:schema")
    w11 = _one(results, "arrow:W11_separate_predicate")
    assert schema["status"] == "FAIL"
    assert "w_predicate" in schema["detail"]
    assert w11["status"] == "FAIL"
    assert "not measurable" in w11["detail"]
    assert validator.summarize(results)["all_ok"] is False


def test_arrow_w11_presence_is_fail_even_with_valid_schema_and_rows():
    payload = {
        ARROW_PATH: {
            "rows": 2,
            "columns": ["target", "w_predicate"],
            "w_predicate": {"W1_TEST": 1, "W11_PUBLIC_PACKAGE_ENTRY": 1},
        }
    }
    results = []
    validator.check_arrow(_arrow_manifest(), FakeRunner(arrow_payload=payload), "python3", results)

    assert _one(results, "arrow:W11_separate_predicate")["status"] == "FAIL"
    assert validator.summarize(results)["all_ok"] is False


@pytest.mark.parametrize(
    ("probe_error", "expected_status", "expected_all_ok"),
    [
        ("pyarrow_missing: ModuleNotFoundError", "SKIPPED", True),
        ("probe_initialization_failed", "FAIL", False),
    ],
)
def test_global_arrow_probe_error_returns_before_file_loop(
    probe_error, expected_status, expected_all_ok
):
    runner = FakeRunner(arrow_payload={"error": probe_error})
    results = []
    validator.check_arrow(_arrow_manifest(), runner, "python3", results)

    assert [result["id"] for result in results] == ["arrow:reader"]
    assert results[0]["status"] == expected_status
    assert probe_error in results[0]["detail"]
    assert validator.summarize(results)["all_ok"] is expected_all_ok


def test_arrow_process_failure_is_not_converted_to_empty_file_results():
    runner = FakeRunner(arrow_payload={"error": "ignored"}, arrow_rc=17, arrow_err="boom")
    results = []
    validator.check_arrow(_arrow_manifest(), runner, "python3", results)

    assert [result["id"] for result in results] == ["arrow:reader"]
    assert results[0]["status"] == "FAIL"
    assert results[0]["actual"] == 17
    assert validator.summarize(results)["all_ok"] is False


@pytest.mark.parametrize(
    ("vm", "generation", "generation_id"),
    [("ersin5", 101, "gen-a"), ("eb", 202, "gen-b")],
)
def test_jetson_receipt_valid_json_and_selected_generation_pass(
    vm, generation, generation_id
):
    receipt = json.dumps({
        "generation": generation,
        "generation_id": generation_id,
        "arrow_rows": 196,
    })
    results = []
    validator.check_generation(_generation_manifest(), _generation_runner(receipt), results, vm)

    result = _one(results, "generation:jetson_receipt")
    assert result["status"] == "PASS"
    assert result["actual"] == {"generation": generation, "generation_id": generation_id}
    assert validator.summarize(results)["all_ok"] is True


@pytest.mark.parametrize(
    "receipt_text",
    [
        "",
        "not-json",
        "{}",
        '{"generation_id": "gen-a"}',
        '{"generation": null, "generation_id": "gen-a"}',
        "[]",
    ],
)
def test_jetson_receipt_empty_invalid_or_missing_generation_fails(receipt_text):
    results = []
    validator.check_generation(
        _generation_manifest(), _generation_runner(receipt_text), results, "ersin5"
    )

    result = _one(results, "generation:jetson_receipt")
    assert result["status"] == "FAIL"
    assert result["actual"] != result["expected"] or not isinstance(result["actual"], dict)
    assert validator.summarize(results)["all_ok"] is False


def test_jetson_receipt_mismatch_reports_receipt_values_not_manifest_substitutes():
    receipt = json.dumps({"generation": 999, "generation_id": "receipt-gen"})
    results = []
    validator.check_generation(
        _generation_manifest(), _generation_runner(receipt), results, "ersin5"
    )

    result = _one(results, "generation:jetson_receipt")
    assert result["status"] == "FAIL"
    assert result["expected"] == {"generation": 101, "generation_id": "gen-a"}
    assert result["actual"] == {"generation": 999, "generation_id": "receipt-gen"}
    assert validator.summarize(results)["all_ok"] is False


def test_jetson_receipt_file_absence_remains_missing():
    results = []
    validator.check_generation(
        _generation_manifest(),
        _generation_runner(None, present=set()),
        results,
        "ersin5",
    )

    assert _one(results, "generation:jetson_receipt")["status"] == "MISSING"
    assert validator.summarize(results)["all_ok"] is False


def test_json_out_inside_real_root_writes_report_and_returns_zero(tmp_path, monkeypatch, capsys):
    root = tmp_path / "allowed"
    manifest = _write_main_manifest(root, expected_lines=1)
    (root / "reports").mkdir()
    runner = FakeRunner(
        line_result=(0, "1\n", ""),
        texts={
            WRITE_GENERATION_PATH: json.dumps({"committed_generation": 5}),
            RECEIPT_PATH: json.dumps({"generation": 101, "generation_id": "gen-a"}),
        },
    )
    monkeypatch.setattr(validator, "Runner", lambda **kwargs: runner)
    monkeypatch.chdir(root)

    exit_code = validator.main([
        "--manifest", str(manifest),
        "--json-out", "reports/validation.json",
    ])

    assert exit_code == 0
    report_path = root / "reports" / "validation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["summary"]["all_ok"] is True
    assert json.loads(capsys.readouterr().out)["summary"]["all_ok"] is True


@pytest.mark.parametrize("relative_escape", [True, False])
def test_json_out_outside_real_root_is_rejected_before_write(
    tmp_path, monkeypatch, relative_escape
):
    root = tmp_path / "allowed"
    manifest = _write_main_manifest(root)
    monkeypatch.chdir(root)
    output = tmp_path / "escape.json"
    output_argument = "../escape.json" if relative_escape else str(output)

    with pytest.raises(SystemExit) as exc_info:
        validator.main(["--manifest", str(manifest), "--json-out", output_argument])

    assert exc_info.value.code == 2
    assert not output.exists()


def test_unexpected_measured_zero_main_exit_code_is_one(tmp_path, monkeypatch, capsys):
    root = tmp_path / "allowed"
    manifest = _write_main_manifest(root, expected_lines=1)
    runner = FakeRunner(
        line_result=(0, "0\n", ""),
        texts={
            WRITE_GENERATION_PATH: json.dumps({"committed_generation": 5}),
            RECEIPT_PATH: json.dumps({"generation": 101, "generation_id": "gen-a"}),
        },
    )
    monkeypatch.setattr(validator, "Runner", lambda **kwargs: runner)
    monkeypatch.chdir(root)

    exit_code = validator.main(["--manifest", str(manifest)])

    assert exit_code == 1
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["all_ok"] is False
    assert _one(report["results"], "corpus:lines")["status"] == "MEASURED_ZERO"


@pytest.mark.parametrize("volatile", [False, True])
def test_declared_size_unmeasurable_fails_instead_of_silent_pass(volatile):
    manifest = {
        "graph_ring_files": {
            "ladybug_cpg_v27.lbug": {
                "canonical": LBUG_DB_PATH,
                "ersin5": {
                    "sha256": "corpus-digest",
                    "size_bytes": 678891520,
                    "volatile": volatile,
                },
            }
        }
    }
    runner = FakeRunner(size_value=None, sha_value="corpus-digest")
    results = []
    validator.check_files(manifest, runner, "ersin5", results)

    result = _one(results, "file:ladybug_cpg_v27.lbug")
    assert result["status"] == "FAIL"
    assert result["expected"] == {"size": 678891520}
    assert result["actual"] == {"size": None}
    assert "size" in result["detail"]
    assert validator.summarize(results)["all_ok"] is False


@pytest.mark.parametrize(
    ("volatile", "expected_status", "expected_all_ok"),
    [(False, "FAIL", False), (True, "DRIFT", True)],
)
def test_declared_size_mismatch_keeps_fail_vs_drift_semantics(
    volatile, expected_status, expected_all_ok
):
    manifest = {
        "graph_ring_files": {
            "ladybug_cpg_v27.lbug": {
                "canonical": LBUG_DB_PATH,
                "ersin5": {"size_bytes": 999, "volatile": volatile},
            }
        }
    }
    runner = FakeRunner(size_value=1)
    results = []
    validator.check_files(manifest, runner, "ersin5", results)

    result = _one(results, "file:ladybug_cpg_v27.lbug")
    assert result["status"] == expected_status
    assert result["actual"] == {"size": 1}
    assert validator.summarize(results)["all_ok"] is expected_all_ok


def test_declared_size_match_is_verified_then_sha_passes():
    manifest = {
        "graph_ring_files": {
            "ladybug_cpg_v27.lbug": {
                "canonical": LBUG_DB_PATH,
                "ersin5": {"sha256": "corpus-digest", "size_bytes": 1},
            }
        }
    }
    runner = FakeRunner(size_value=1, sha_value="corpus-digest")
    results = []
    validator.check_files(manifest, runner, "ersin5", results)

    result = _one(results, "file:ladybug_cpg_v27.lbug")
    assert result["status"] == "PASS"
    assert result["actual"] == {"sha256": "corpus-digest", "size": 1}
    assert validator.summarize(results)["all_ok"] is True


def test_valid_minimal_manifest_passes_the_nested_contract():
    validator.validate_manifest_contract(_valid_manifest())


def test_real_g0_manifest_satisfies_the_nested_contract():
    manifest_path = REPO_ROOT / "docs" / "reports" / "2026-12-30-g0-graph-data-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema"] == validator.MANIFEST_SCHEMA_ID
    validator.validate_manifest_contract(manifest)


def test_missing_jsonschema_dependency_fails_closed_before_host_checks(monkeypatch):
    monkeypatch.setitem(sys.modules, "jsonschema", None)
    with pytest.raises(ValueError) as exc_info:
        validator.validate_manifest_contract({})
    assert "jsonschema" in str(exc_info.value)


def test_unreadable_manifest_exits_before_host_checks(tmp_path, monkeypatch):
    monkeypatch.setattr(
        validator, "Runner", lambda **kwargs: pytest.fail("Runner must not be constructed")
    )
    path = tmp_path / "manifest.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        validator.main(["--manifest", str(path)])

    assert exc_info.value.code == 2


@pytest.mark.parametrize(
    ("breach", "needle"),
    [
        pytest.param(
            lambda m: m.pop("schema"),
            "'schema' is a required property",
            id="schema-missing",
        ),
        pytest.param(
            lambda m: m.__setitem__("schema", "other.manifest.v9"),
            "'shadow.g0.graph-data-manifest.v1' was expected",
            id="schema-identity",
        ),
        pytest.param(
            lambda m: m["corpus_373740"].pop("canonical_path"),
            "'canonical_path' is a required property",
            id="corpus-path-missing",
        ),
        pytest.param(
            lambda m: m["corpus_373740"].__setitem__("jsonl_line_count", "373740"),
            "jsonl_line_count",
            id="corpus-lines-not-integer",
        ),
        pytest.param(
            lambda m: m["graph_ring_files"].__setitem__("extra.bin", {"role": "x"}),
            "'canonical' is a required property",
            id="file-without-canonical",
        ),
        pytest.param(
            lambda m: m["graph_ring_files"]["ladybug_cpg_v27.lbug"].__setitem__(
                "ersin5", {"size_bytes": "678891520"}),
            "size_bytes",
            id="vm-size-not-integer",
        ),
        pytest.param(
            lambda m: m["graph_ring_files"]["ladybug_cpg_v27.lbug"].__setitem__(
                "ersin5", {"size_bytes": True}),
            "size_bytes",
            id="vm-size-bool",
        ),
        pytest.param(
            lambda m: m["graph_ring_files"]["ladybug_cpg_v27.lbug"].__setitem__(
                "ersin5", "unavailable"),
            "ersin5",
            id="vm-entry-not-object",
        ),
        pytest.param(
            lambda m: m["arrow_readers"].__setitem__(
                "lbug_l2_w1_w10_arrow", {"rows": "many"}),
            "rows",
            id="arrow-rows-not-integer",
        ),
        pytest.param(
            lambda m: m.pop("arrow_readers"),
            "'arrow_readers' is a required property",
            id="arrow-readers-missing",
        ),
        pytest.param(
            lambda m: m["canonical_paths"].pop("corpus_dir"),
            "'corpus_dir' is a required property",
            id="corpus-dir-missing",
        ),
        pytest.param(
            lambda m: m["generations"]["ladybug_write_generation"].pop(
                "committed_generation"),
            "'committed_generation' is a required property",
            id="committed-generation-missing",
        ),
        pytest.param(
            lambda m: m["leontief_ucb"]["jetson_receipt"].pop("eb"),
            "'eb' is a required property",
            id="eb-receipt-missing",
        ),
        pytest.param(
            lambda m: m["graph_ring_files"].pop("ladybug_cpg_v27.lbug"),
            "ladybug_cpg_v27.lbug",
            id="ladybug-entry-missing",
        ),
    ],
)
def test_manifest_contract_breaches_exit_before_any_host_check(
    tmp_path, monkeypatch, capsys, breach, needle
):
    constructed = []

    def forbidden_runner(**kwargs):
        constructed.append(kwargs)
        raise AssertionError("Runner must not be constructed before the contract gate")

    monkeypatch.setattr(validator, "Runner", forbidden_runner)
    manifest = _valid_manifest()
    breach(manifest)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        validator.main(["--manifest", str(path)])

    assert exc_info.value.code == 2
    assert constructed == []
    stderr = capsys.readouterr().err
    assert "manifest contract invalid" in stderr
    assert needle in stderr
