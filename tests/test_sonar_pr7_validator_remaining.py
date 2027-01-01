"""Remaining Sonar PR7 security regressions for the G0 manifest validator.

Scope: the findings still open after the earlier PR7 rounds (R2 on
2da65f82; final S8701 round on 3ff7ff07).

* S8701 -- Runner.run_python remote command injection.  The remote
  interpreter, its CLI arguments and the script must never be interpolated
  into a shell command.  A single static bootstrap constant is the only
  command ever sent; interpreter, argv and script travel as one JSON document
  over stdin and become a real argv array (no shell) on the remote side.
  Rejected interpreters must fail before any process exists.  The final
  round additionally hardens the ssh argv itself: --host/--user/--key are
  canonically validated before any Runner exists and re-verified at every
  command assembly site, every subprocess.run call passes an explicit
  shell=False, and the JSON stdin payload stays byte-identical.
* S8707 -- main() manifest path traversal.  The manifest path is canonically
  resolved and confined to the invocation directory, the canonical report
  directory or the temp directory, must be an existing regular file and must
  not be a symlink (no-follow), all before open(); the open itself uses
  O_NOFOLLOW where available and re-verifies a regular file on the opened
  descriptor.  The final remediation (follow-up to baf5b029) performs the
  canonical containment in the Sonar-accepted pathlib form
  (Path.resolve() + is_relative_to, as already accepted in
  scripts/indexing/index_worktree_to_openclaw_neo4j.py and
  scripts/ops/v7_source_binding_ir.py), and the no-follow opener confines the
  exact value handed to os.open() itself; the sink regressions below record
  the os.open() argument and prove it is canonical and strictly contained.

Every SSH process, host and filesystem object is a pytest temporary fake or
the local interpreter itself; no VM, network, DB or production service is
touched (E2=0, E3=0).  Negative tests additionally prove that no process and
no Runner is created for rejected inputs.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import validate_g0_graph_data_manifest as validator


# ---------------------------------------------------------------------------
# shared fakes
# ---------------------------------------------------------------------------


def _forbid_processes(monkeypatch):
    """Make any process creation fail the test immediately."""

    def forbidden(*call_args, **call_kwargs):
        raise AssertionError("no process must be created for a rejected input")

    monkeypatch.setattr(validator.subprocess, "run", forbidden)
    monkeypatch.setattr(validator.subprocess, "Popen", forbidden)
    monkeypatch.setattr(os, "system", forbidden)


def _forbid_runner(monkeypatch):
    monkeypatch.setattr(
        validator, "Runner",
        lambda **kwargs: pytest.fail("Runner must not be constructed"),
    )


def _capture_subprocess_run(calls):
    def fake_run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    return fake_run


def _write_manifest(path: Path) -> Path:
    """Minimal manifest satisfying MANIFEST_SCHEMA and the ladybug pin."""
    manifest = {
        "schema": validator.MANIFEST_SCHEMA_ID,
        "canonical_paths": {
            "graph_ring_dir": "/isolated/memory",
            "repo_memory_dir": "/isolated/repo/docs/memory",
            "corpus_dir": "/isolated/corpus",
        },
        "corpus_373740": {
            "canonical_path": "/isolated/corpus/corpus.jsonl.gz",
            "sha256": "offline-digest",
            "jsonl_line_count": 1,
        },
        "graph_ring_files": {
            "ladybug_cpg_v27.lbug": {"canonical": "/isolated/memory/ladybug_cpg_v27.lbug"},
        },
        "arrow_readers": {},
        "generations": {"ladybug_write_generation": {"committed_generation": 5}},
        "leontief_ucb": {
            "jetson_receipt": {
                "ersin5": {"generation": 101, "generation_id": "gen-a"},
                "eb": {"generation": 202, "generation_id": "gen-b"},
            }
        },
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def _symlink_or_skip(target: Path, link: Path, *, directory: bool = False) -> Path:
    try:
        os.symlink(str(target), str(link), target_is_directory=directory)
    except (OSError, NotImplementedError) as exc:
        pytest.skip("symlinks unavailable on this host: %s" % exc)
    return link


class _OfflineRunner:
    """Read-only double: no host, no SSH, no subprocess, everything absent."""

    def exists(self, path):
        return False

    def size(self, path):
        return None

    def sha256(self, path):
        return None

    def read_text(self, path):
        return None

    def corpus_lines(self, path):
        return None

    def run(self, cmd):
        raise AssertionError("offline double must not run shell commands")

    def run_python(self, python, script, args=()):
        raise AssertionError("offline double must not run python probes")


# ---------------------------------------------------------------------------
# S8701: Runner.run_python remote command injection
# ---------------------------------------------------------------------------


def test_remote_run_python_sends_only_the_static_bootstrap_command(monkeypatch):
    calls = []
    monkeypatch.setattr(validator.subprocess, "run", _capture_subprocess_run(calls))
    runner = validator.Runner(host="vm", user="reader")
    script = "print('probe output')"
    args = ("/data/lbug_l2_w1_w10.arrow", "/data/with space.arrow", "--flag;rm -rf /")

    rc, out, err = runner.run_python(
        "/srv/shadow/venvs/shadow/bin/python3", script, args
    )

    assert (rc, out, err) == (0, "", "")
    assert len(calls) == 1
    argv, kwargs = calls[0]
    command = argv[-1]
    # the ONLY remote shell command is the approved constant, byte for byte
    assert command == validator._REMOTE_PYTHON_BOOTSTRAP_CMD
    assert validator._REMOTE_PYTHON_BOOTSTRAP_FORM.match(command)
    # no caller data is interpolated into the command
    for forbidden in ("/srv/shadow", "venvs", "lbug_l2", "with space",
                      "rm -rf", "probe output"):
        assert forbidden not in command
    # interpreter, argv and script travel as one JSON document over stdin
    payload = json.loads(kwargs["input"])
    assert payload["python"] == "/srv/shadow/venvs/shadow/bin/python3"
    assert payload["script"] == script
    assert payload["args"] == list(args)
    # the ssh destination stays a separate, non-command argv element
    assert argv[-2] == "reader@vm"
    assert "StrictHostKeyChecking=yes" in argv


def test_remote_run_python_keeps_script_payload_out_of_the_command(monkeypatch):
    calls = []
    monkeypatch.setattr(validator.subprocess, "run", _capture_subprocess_run(calls))
    runner = validator.Runner(host="vm", user="reader")
    malicious_script = "import os\nos.system('touch /tmp/pwned')"

    rc, _, _ = runner.run_python("python3", malicious_script, ())

    assert rc == 0
    command = calls[0][0][-1]
    assert command == validator._REMOTE_PYTHON_BOOTSTRAP_CMD
    assert "os.system" not in command
    assert "pwned" not in command
    assert json.loads(calls[0][1]["input"])["script"] == malicious_script


@pytest.mark.parametrize(
    "python",
    [
        "/tmp/evil;touch /tmp/pwned",
        "/tmp/evil $(id)",
        "/tmp/e`id`v",
        "/tmp/evil&cmd",
        "/tmp/ev il",
        "/tmp/evil|cmd",
        "/tmp/evil>out",
        "C:\\Windows\\evil.exe",
        "relative/bin/python3",
        "/tmp/evil\n-rm",
        "/tmp/evil\x00",
    ],
)
def test_remote_run_python_rejects_injection_interpreters_before_any_process(
    monkeypatch, python
):
    runner = validator.Runner(host="vm", user="reader")
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError):
        runner.run_python(python, "print('offline')", ("/data/a.arrow",))


def test_remote_run_python_rejection_messages_are_explicit(monkeypatch):
    runner = validator.Runner(host="vm", user="reader")
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError, match="POSIX path"):
        runner.run_python("/tmp/ev il", "print('offline')", ())
    with pytest.raises(ValueError, match="control-character-free"):
        runner.run_python("/tmp/evil\nrm", "print('offline')", ())
    with pytest.raises(ValueError, match="allowed bare name"):
        runner.run_python("definitely-not-a-real-python", "print('offline')", ())


def test_assert_static_remote_bootstrap_positive_control():
    validator._assert_static_remote_bootstrap(validator._REMOTE_PYTHON_BOOTSTRAP_CMD)

    mutated_commands = [
        "",
        "python3 -c 'import os'",
        validator._REMOTE_PYTHON_BOOTSTRAP_CMD + " ",
        " " + validator._REMOTE_PYTHON_BOOTSTRAP_CMD,
        "python3 -c '" + validator._REMOTE_PYTHON_BOOTSTRAP_SRC.replace("json", "os") + "'",
        "/srv/shadow/venvs/shadow/bin/python3 -",
    ]
    for mutated in mutated_commands:
        with pytest.raises(ValueError):
            validator._assert_static_remote_bootstrap(mutated)


def test_remote_bootstrap_source_compiles_and_form_is_pinned():
    compile(validator._REMOTE_PYTHON_BOOTSTRAP_SRC, "<remote-bootstrap>", "exec")
    command = validator._REMOTE_PYTHON_BOOTSTRAP_CMD
    assert validator._REMOTE_PYTHON_BOOTSTRAP_FORM.match(command)
    assert command.startswith("python3 -c '")
    assert command.endswith("'")
    assert command.count("'") == 2  # exactly the two shell-quote delimiters
    assert "\n" not in command  # single-line command, no multiline quoting


def test_remote_bootstrap_exec_contract_works_end_to_end_locally():
    """Runs the exact bootstrap source the way the remote shell would.

    python3 -c <bootstrap> receives the JSON document on stdin and must
    exec the requested interpreter with a real argv array, feed it the
    script over stdin and propagate stdout and the exit code.
    """
    payload = json.dumps({
        "python": sys.executable,
        "script": "import json,sys\nprint(json.dumps(sys.argv[1:]))\n",
        "args": ["--flag", "a b", "c;d"],
    })
    proc = subprocess.run(
        [sys.executable, "-c", validator._REMOTE_PYTHON_BOOTSTRAP_SRC],
        input=payload, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == ["--flag", "a b", "c;d"]


def test_local_run_python_passes_script_via_stdin_and_args_via_argv():
    runner = validator.Runner(host=None)
    script = "import json,sys\nprint(json.dumps(sys.argv[1:]))\n"
    rc, out, err = runner.run_python(sys.executable, script, ("--flag", "a b", "c;d"))
    assert rc == 0, err
    assert json.loads(out.strip()) == ["--flag", "a b", "c;d"]


# ---------------------------------------------------------------------------
# S8707: main() manifest path traversal
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("bad_path", "needle"),
    [
        ("", "non-empty"),
        ("   ", "non-empty"),
        (b"manifest.json", "text"),
        ("man\x00ifest.json", "NUL"),
        ("bad\nmanifest.json", "control"),
        ("bad\rmanifest.json", "control"),
    ],
)
def test_manifest_path_validation_rejects_malformed_paths(
    tmp_path, monkeypatch, bad_path, needle
):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError, match=needle):
        validator._sanitize_local_read_path(bad_path)


@pytest.mark.parametrize("bad_target", ["directory", "missing"])
def test_manifest_non_regular_or_missing_paths_fail_closed(
    tmp_path, monkeypatch, bad_target
):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    _forbid_processes(monkeypatch)
    target = str(work) if bad_target == "directory" else str(work / "missing.json")
    with pytest.raises(ValueError, match="regular file"):
        validator._sanitize_local_read_path(target)


def test_manifest_outside_all_roots_is_rejected_by_containment(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    real_file = _write_manifest(outside / "manifest.json")
    monkeypatch.chdir(work)
    # move the temp root away from tmp_path so outside/ is genuinely outside
    monkeypatch.setattr(
        validator.tempfile, "gettempdir", lambda: str(tmp_path / "not-a-temp-root")
    )
    _forbid_processes(monkeypatch)
    _forbid_runner(monkeypatch)

    for argument in (str(real_file), "../outside/manifest.json"):
        with pytest.raises(ValueError, match="outside the allowed read roots"):
            validator._sanitize_local_read_path(argument)


def test_main_rejects_traversal_manifests_without_process_or_open(
    tmp_path, monkeypatch
):
    work = tmp_path / "work"
    work.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    real_file = _write_manifest(outside / "manifest.json")
    nonexistent_outside = (
        Path(os.path.abspath(os.sep)) / "definitely-not-a-shadow-manifest.json"
    )
    monkeypatch.chdir(work)
    monkeypatch.setattr(
        validator.tempfile, "gettempdir", lambda: str(tmp_path / "not-a-temp-root")
    )
    _forbid_processes(monkeypatch)
    _forbid_runner(monkeypatch)

    opened = []

    def forbidden_open(*call_args, **call_kwargs):
        opened.append(call_args)
        raise AssertionError("manifest must not be opened for a rejected path")

    monkeypatch.setattr(validator.os, "open", forbidden_open)
    monkeypatch.setattr("builtins.open", forbidden_open)

    for argument in (
        str(real_file),                # containment breach (absolute)
        "../outside/manifest.json",    # relative traversal
        str(nonexistent_outside),      # outside and nonexistent
    ):
        with pytest.raises(SystemExit) as exc_info:
            validator.main(["--manifest", argument])
        assert exc_info.value.code == 2

    assert opened == []


def test_manifest_symlink_final_component_is_rejected_no_follow(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    real = _write_manifest(work / "real.json")
    link = _symlink_or_skip(real, work / "link.json")
    monkeypatch.chdir(work)
    _forbid_processes(monkeypatch)

    # even though the symlink TARGET is an allowed regular file inside an
    # allowed root, the manifest itself may not be a symlink
    for argument in (str(link), "link.json"):
        with pytest.raises(ValueError, match="symlink"):
            validator._sanitize_local_read_path(argument)


def test_manifest_symlink_escaping_allowed_roots_is_rejected(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    target = _write_manifest(outside / "secret.json")
    link = _symlink_or_skip(target, work / "escape.json")
    monkeypatch.chdir(work)
    monkeypatch.setattr(
        validator.tempfile, "gettempdir", lambda: str(tmp_path / "not-a-temp-root")
    )
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError, match="symlink"):
        validator._sanitize_local_read_path(str(link))


def test_manifest_via_symlinked_directory_escape_is_rejected_by_containment(
    tmp_path, monkeypatch
):
    work = tmp_path / "work"
    work.mkdir()
    nested = tmp_path / "outside" / "nested"
    nested.mkdir(parents=True)
    _write_manifest(nested / "manifest.json")
    alias = _symlink_or_skip(tmp_path / "outside", work / "alias", directory=True)
    monkeypatch.chdir(work)
    monkeypatch.setattr(
        validator.tempfile, "gettempdir", lambda: str(tmp_path / "not-a-temp-root")
    )
    _forbid_processes(monkeypatch)

    # the final component is a regular file, but the canonical path escapes
    with pytest.raises(ValueError, match="outside the allowed read roots"):
        validator._sanitize_local_read_path(str(alias / "nested" / "manifest.json"))


def test_no_follow_check_is_enforced_even_without_filesystem_symlinks(
    tmp_path, monkeypatch
):
    work = tmp_path / "work"
    work.mkdir()
    real = _write_manifest(work / "real.json")
    monkeypatch.chdir(work)
    # deterministic on hosts whose filesystem refuses to create symlinks
    monkeypatch.setattr(validator.os.path, "islink", lambda path: True)
    with pytest.raises(ValueError, match="symlink"):
        validator._sanitize_local_read_path(str(real))


def test_open_manifest_no_follow_reads_regular_file(tmp_path):
    manifest = _write_manifest(tmp_path / "manifest.json")
    with validator._open_manifest_no_follow(str(manifest)) as fh:
        payload = json.load(fh)
    assert payload["schema"] == validator.MANIFEST_SCHEMA_ID


def test_open_manifest_no_follow_refuses_directory(tmp_path):
    with pytest.raises((OSError, ValueError)):
        validator._open_manifest_no_follow(str(tmp_path))


@pytest.mark.skipif(
    not hasattr(os, "O_NOFOLLOW"), reason="O_NOFOLLOW unavailable on this platform"
)
def test_open_manifest_no_follow_refuses_symlink(tmp_path):
    real = _write_manifest(tmp_path / "real.json")
    link = _symlink_or_skip(real, tmp_path / "link.json")
    with pytest.raises(OSError):
        validator._open_manifest_no_follow(str(link))


def test_main_manifest_cli_value_reaches_os_open_only_canonical_and_contained(
    tmp_path, monkeypatch, capsys
):
    """S8707 final regression: the raw --manifest CLI spelling never reaches
    os.open(); the sink receives exactly the canonical, strictly-contained
    path with the no-follow flags (full CLI -> sanitize -> open dataflow)."""
    work = tmp_path / "work"
    work.mkdir()
    manifest = _write_manifest(work / "manifest.json")
    monkeypatch.chdir(work)
    monkeypatch.setattr(validator, "Runner", lambda **kwargs: _OfflineRunner())
    _forbid_processes(monkeypatch)

    opened = []
    real_open = os.open

    def recording_open(path_arg, flags, *call_args, **call_kwargs):
        opened.append((os.fspath(path_arg), int(flags)))
        return real_open(path_arg, flags, *call_args, **call_kwargs)

    monkeypatch.setattr(validator.os, "open", recording_open)

    exit_code = validator.main(["--manifest", "manifest.json"])

    assert exit_code == 1  # the offline double reports real absence, no fake pass
    assert len(opened) == 1
    sink_path, sink_flags = opened[0]
    canonical = os.path.realpath(str(manifest))
    # canonicalisation: the raw CLI spelling never reaches the sink
    assert sink_path == canonical
    # containment is provable AT the sink: strictly below an allowed root
    roots = [
        os.path.realpath(os.getcwd()),
        os.path.realpath(os.path.dirname(validator.DEFAULT_MANIFEST)),
        os.path.realpath(validator.tempfile.gettempdir()),
    ]

    def strictly_below(path_arg, root):
        child = os.path.normcase(path_arg)
        base = os.path.normcase(root)
        if child == base:
            return False
        try:
            return os.path.commonpath([base, child]) == base
        except ValueError:
            return False

    assert any(strictly_below(sink_path, root) for root in roots)
    # no-follow semantics travel with the open itself
    if hasattr(os, "O_NOFOLLOW"):
        assert sink_flags & os.O_NOFOLLOW
    if hasattr(os, "O_CLOEXEC"):
        assert sink_flags & os.O_CLOEXEC
    # the guarded descriptor really delivered this manifest to main()
    report = json.loads(capsys.readouterr().out)
    assert report["manifest"] == "manifest.json"
    assert "path:/isolated/memory" in [item["id"] for item in report["results"]]


def test_open_manifest_no_follow_reverifies_containment_before_os_open(
    tmp_path, monkeypatch
):
    """Defense in depth for S8707: even a caller that bypasses
    _sanitize_local_read_path() cannot make os.open() receive a path outside
    the allowed read roots -- the opener confines every path itself."""
    work = tmp_path / "work"
    work.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    real_file = _write_manifest(outside / "manifest.json")
    monkeypatch.chdir(work)
    monkeypatch.setattr(
        validator.tempfile, "gettempdir", lambda: str(tmp_path / "not-a-temp-root")
    )
    _forbid_processes(monkeypatch)

    opened = []

    def forbidden_open(*call_args, **call_kwargs):
        opened.append(call_args)
        raise AssertionError("os.open must not run for an uncontained path")

    monkeypatch.setattr(validator.os, "open", forbidden_open)

    for argument in (str(real_file), "../outside/manifest.json"):
        with pytest.raises(ValueError, match="outside the allowed read roots"):
            validator._open_manifest_no_follow(argument)
    assert opened == []


@pytest.mark.parametrize("bad_path", ["", ".", "..", "manifest/..", "a/b/.."])
def test_open_manifest_no_follow_rejects_non_plain_final_components(
    tmp_path, monkeypatch, bad_path
):
    """A path whose final component is not a plain file name (a filesystem
    root, the invocation directory, a parent hop or a ..-escape) never
    reaches os.open()."""
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    _forbid_processes(monkeypatch)

    opened = []

    def forbidden_open(*call_args, **call_kwargs):
        opened.append(call_args)
        raise AssertionError("os.open must not run for a non-plain final component")

    monkeypatch.setattr(validator.os, "open", forbidden_open)

    with pytest.raises(ValueError, match="plain file name"):
        validator._open_manifest_no_follow(bad_path)
    assert opened == []


def test_sanitize_allows_temp_report_and_cwd_roots(tmp_path, monkeypatch):
    manifest = _write_manifest(tmp_path / "manifest.json")
    canonical = os.path.realpath(str(manifest))
    # temp root: cwd is the repository root, only the temp root can allow this
    assert validator._sanitize_local_read_path(str(manifest)) == canonical
    # canonical report root: the committed project manifest stays readable
    assert validator._sanitize_local_read_path(str(validator.DEFAULT_MANIFEST)) == (
        os.path.realpath(str(validator.DEFAULT_MANIFEST))
    )
    # cwd root: relative resolution below the invocation directory
    work = tmp_path / "work"
    work.mkdir()
    inside = _write_manifest(work / "manifest.json")
    monkeypatch.chdir(work)
    assert validator._sanitize_local_read_path("manifest.json") == os.path.realpath(
        str(inside)
    )


def test_main_reads_allowed_manifest_and_reports(tmp_path, monkeypatch, capsys):
    work = tmp_path / "work"
    work.mkdir()
    manifest = _write_manifest(work / "manifest.json")
    monkeypatch.chdir(work)
    monkeypatch.setattr(validator, "Runner", lambda **kwargs: _OfflineRunner())

    opened = []
    real_open = validator._open_manifest_no_follow

    def recording_open(path):
        opened.append(path)
        return real_open(path)

    monkeypatch.setattr(validator, "_open_manifest_no_follow", recording_open)

    exit_code = validator.main(["--manifest", "manifest.json"])

    assert exit_code == 1  # the offline double reports real absence, no fake pass
    assert opened == [os.path.realpath(str(manifest))]
    report = json.loads(capsys.readouterr().out)
    assert report["manifest"] == "manifest.json"
    assert report["read_only"] is True
    ids = [item["id"] for item in report["results"]]
    assert "path:/isolated/memory" in ids  # proves this manifest was really read
    assert "file:ladybug_cpg_v27.lbug" in ids
    assert "arrow:*" in ids
    assert report["summary"]["all_ok"] is False
    assert all(
        item["status"] in ("MISSING", "FAIL", "SKIPPED")
        for item in report["results"]
    )


# ---------------------------------------------------------------------------
# S8701 final round: strict --host/--user/--key SSH target validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("host", "user", "key"),
    [
        ("vm", "reader", None),
        ("isolated-vm", "reader", "isolated-key"),
        ("vm.internal", "azureuser", "~/.ssh/id_rsa"),
        ("20.7.147.218", "azureuser", "C:/Users/User/Downloads/vm2_key.pem"),
        ("10.40.1.4", "azureuser", "/home/azureuser/.ssh/id_ed25519"),
        ("shadow-vm1.eastus2.cloudapp.azure.com", "azureuser", "C:\\Users\\User\\key.pem"),
    ],
)
def test_runner_accepts_canonical_ssh_targets(host, user, key):
    runner = validator.Runner(host=host, user=user, key=key)
    assert (runner.host, runner.user, runner.key) == (host, user, key)
    assert runner.remote is True


@pytest.mark.parametrize(
    "host",
    [
        "vm; rm -rf /",
        "vm && touch /tmp/pwned",
        "-oProxyCommand=evil",
        "-oProxyCommand=evil vm",
        "--host-option=evil",
        "vm\nrm -rf /",
        "vm rm",
        "vm\t",
        "vm|cmd",
        "vm`id`",
        "vm$(id)",
        "a@b",
        "vm:22",
        "/vm",
        "./vm",
        "vm/../other",
        "-vm",
        "vm-",
        "vm..host",
        ".vm",
        "vm.",
        "999.1.1.1",
        "",
        "   ",
        "vm " + "x" * 300,
    ],
)
def test_runner_rejects_injection_hosts_before_any_process(monkeypatch, host):
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError):
        validator.Runner(host=host, user="reader", key="isolated-key")


@pytest.mark.parametrize(
    "user",
    [
        "reader; rm -rf /",
        "reader&&cmd",
        "-oProxyCommand=evil",
        "-X",
        "rea der",
        "reader\n",
        "reader@vm",
        "reader:vm",
        "reader/vm",
        "rea`id`der",
        "reader$(id)",
        "",
        "  ",
        "reader " + "x" * 100,
    ],
)
def test_runner_rejects_injection_users_before_any_process(monkeypatch, user):
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError):
        validator.Runner(host="vm", user=user)


@pytest.mark.parametrize(
    "key",
    [
        "-oProxyCommand=evil",
        "-i",
        "--identity-file=evil",
        "key; rm -rf /",
        "key&&cmd",
        "key|cmd",
        "key>out",
        "key`id`",
        "key$(id)",
        "key;touch /tmp/pwned",
        "key\nrm",
        "key\x00",
        " key",
        "key ",
        "key\t",
        "",
        "   ",
    ],
)
def test_runner_rejects_injection_keys_before_any_process(monkeypatch, key):
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError):
        validator.Runner(host="vm", user="reader", key=key)


def test_ssh_validation_helpers_accept_canonical_values():
    assert validator._validated_ssh_host(None) is None
    assert validator._validated_ssh_host("vm") == "vm"
    assert validator._validated_ssh_host("isolated-vm") == "isolated-vm"
    assert validator._validated_ssh_host("0.0.0.0") == "0.0.0.0"
    assert validator._validated_ssh_host("20.7.147.218") == "20.7.147.218"
    assert validator._validated_ssh_host(
        "shadow-vm1.eastus2.cloudapp.azure.com"
    ) == "shadow-vm1.eastus2.cloudapp.azure.com"
    assert validator._validated_ssh_user("azureuser") == "azureuser"
    assert validator._validated_ssh_user("reader") == "reader"
    assert validator._validated_ssh_user("_svc_reader") == "_svc_reader"
    assert validator._validated_ssh_key(None) is None
    assert validator._validated_ssh_key("isolated-key") == "isolated-key"
    assert validator._validated_ssh_key(
        "/home/azureuser/.ssh/id_ed25519"
    ) == "/home/azureuser/.ssh/id_ed25519"
    assert validator._validated_ssh_key("~/.ssh/id_rsa") == "~/.ssh/id_rsa"
    assert validator._validated_ssh_key(
        "C:/Users/User/Downloads/vm2_key.pem"
    ) == "C:/Users/User/Downloads/vm2_key.pem"
    assert validator._validated_ssh_key(
        "C:\\Users\\User\\key.pem"
    ) == "C:\\Users\\User\\key.pem"


@pytest.mark.parametrize(
    ("value", "needle"),
    [
        ("", "1-253"),
        ("x" * 254, "1-253"),
        ("999.1.1.1", "IPv4"),
        ("256.0.0.1", "IPv4"),
        ("-vm", "RFC 1123"),
        ("vm-", "RFC 1123"),
        ("vm..host", "RFC 1123"),
        (".vm", "RFC 1123"),
        ("vm;cmd", "RFC 1123"),
    ],
)
def test_ssh_host_helper_rejects_non_canonical_values(value, needle):
    with pytest.raises(ValueError, match=needle):
        validator._validated_ssh_host(value)


@pytest.mark.parametrize("bad", [123, b"vm", ["vm"], True])
def test_ssh_validation_helpers_fail_closed_for_non_string_values(bad):
    with pytest.raises(ValueError):
        validator._validated_ssh_host(bad)
    with pytest.raises(ValueError):
        validator._validated_ssh_user(bad)
    with pytest.raises(ValueError):
        validator._validated_ssh_key(bad)


def test_ssh_destination_requires_a_validated_host():
    runner = validator.Runner(host=None)
    with pytest.raises(ValueError, match="validated target host"):
        runner._ssh_destination()


def test_remote_run_uses_validated_destination_and_explicit_shell_false(monkeypatch):
    calls = []
    monkeypatch.setattr(validator.subprocess, "run", _capture_subprocess_run(calls))
    runner = validator.Runner(host="isolated-vm", user="reader", key="isolated-key")

    assert runner.run("true")[0] == 0

    argv, kwargs = calls[0]
    assert argv[0] == "ssh"
    assert argv[argv.index("-i") + 1] == "isolated-key"
    assert argv[-2] == "reader@isolated-vm"
    assert argv[-1] == "true"
    assert kwargs.get("shell") is False
    options = [argv[i + 1] for i, value in enumerate(argv[:-1]) if value == "-o"]
    assert sorted(options) == sorted(
        ["BatchMode=yes", "ConnectTimeout=15", "IdentitiesOnly=yes",
         "StrictHostKeyChecking=yes"]
    )


def test_remote_run_python_ssh_argv_is_static_validated_and_shell_false(monkeypatch):
    calls = []
    monkeypatch.setattr(validator.subprocess, "run", _capture_subprocess_run(calls))
    runner = validator.Runner(host="isolated-vm", user="reader", key="isolated-key")

    rc, out, err = runner.run_python("python3", "print('offline')", ("a b",))

    assert (rc, out, err) == (0, "", "")
    assert len(calls) == 1
    argv, kwargs = calls[0]
    assert argv[0] == "ssh"
    assert argv[-1] == validator._REMOTE_PYTHON_BOOTSTRAP_CMD
    assert argv[-2] == "reader@isolated-vm"
    assert argv[argv.index("-i") + 1] == "isolated-key"
    assert kwargs.get("shell") is False
    # the JSON stdin payload stays byte-identical and carries no ssh data
    assert kwargs["input"] == json.dumps(
        {"python": "python3", "script": "print('offline')", "args": ["a b"]},
        ensure_ascii=True,
    )
    for forbidden in ("ssh", "reader@isolated-vm", "isolated-key"):
        assert forbidden not in kwargs["input"]


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("host", "vm; rm -rf /"),
        ("host", "-oProxyCommand=evil"),
        ("user", "reader; rm -rf /"),
        ("user", "-oProxyCommand=evil"),
        ("key", "-oProxyCommand=evil"),
        ("key", "key;cmd"),
    ],
)
def test_command_assembly_reverifies_runner_state(monkeypatch, attribute, value):
    runner = validator.Runner(host="isolated-vm", user="reader", key="isolated-key")
    setattr(runner, attribute, value)
    _forbid_processes(monkeypatch)
    with pytest.raises(ValueError):
        runner.run("true")
    with pytest.raises(ValueError):
        runner.run_python("python3", "print('offline')", ())


@pytest.mark.parametrize(
    "cli",
    [
        ["--host", "vm; rm -rf /"],
        ["--host", "vm\nrm -rf /"],
        ["--host", "vm rm"],
        ["--host", "vm", "--user", "reader; rm -rf /"],
        ["--host", "vm", "--user", "rea der"],
        ["--host", "vm", "--key", "key;touch /tmp/pwned"],
        ["--host", "vm", "--key", "key`id`"],
    ],
)
def test_main_rejects_injected_ssh_cli_values_without_any_process(
    tmp_path, monkeypatch, capsys, cli
):
    work = tmp_path / "work"
    work.mkdir()
    _write_manifest(work / "manifest.json")
    monkeypatch.chdir(work)
    _forbid_processes(monkeypatch)

    with pytest.raises(SystemExit) as exc_info:
        validator.main(["--manifest", "manifest.json"] + cli)

    assert exc_info.value.code == 2
    assert "invalid SSH target" in capsys.readouterr().err


def test_main_passes_canonical_ssh_cli_values_to_the_runner(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    _write_manifest(work / "manifest.json")
    monkeypatch.chdir(work)
    constructed = {}

    def recording_runner(**kwargs):
        constructed.update(kwargs)
        return _OfflineRunner()

    monkeypatch.setattr(validator, "Runner", recording_runner)
    _forbid_processes(monkeypatch)

    exit_code = validator.main(
        ["--manifest", "manifest.json", "--host", "vm",
         "--user", "reader", "--key", "isolated-key"]
    )

    assert constructed == {"host": "vm", "user": "reader", "key": "isolated-key"}
    assert exit_code == 1  # the offline double reports real absence, no fake pass


# ---------------------------------------------------------------------------
# R3: measurement truth and Arrow/generation contract regressions
# ---------------------------------------------------------------------------


class _R3Runner:
    def __init__(self, *, presence=True, sha=None, arrow_payload=None, generation_text=None):
        self.presence = presence
        self.sha = sha
        self.arrow_payload = arrow_payload or {}
        self.generation_text = generation_text
        self.python_calls = []

    def exists(self, _path):
        return self.presence

    def size(self, _path):
        return 1

    def sha256(self, _path):
        return self.sha

    def read_text(self, _path):
        return self.generation_text

    def corpus_lines(self, _path):
        return 1

    def run_python(self, _python, _script, args=()):
        self.python_calls.append(tuple(args))
        return 0, json.dumps(self.arrow_payload), ""


def test_r3_existence_probe_unknown_is_fail_not_absent():
    runner = _R3Runner(presence=None)
    results = []
    validator.check_files({"graph_ring_files": {"x": {"canonical": "/x", "ersin5": {}}}}, runner, "ersin5", results)
    validator.check_corpus({"corpus_373740": {"canonical_path": "/c", "sha256": "s", "jsonl_line_count": 1}}, runner, results)
    validator.check_paths({"canonical_paths": {"graph_ring_dir": "/g"}}, runner, results)
    assert [r["status"] for r in results] == ["FAIL", "FAIL", "FAIL"]
    assert all(r["actual"] == "unknown" for r in results)


def test_r3_unreadable_sha_is_fail_even_for_volatile_file():
    runner = _R3Runner(presence=True, sha=None)
    results = []
    validator.check_files({"graph_ring_files": {"x": {"canonical": "/x", "ersin5": {"volatile": True, "sha256": "expected", "size_bytes": 1}}}}, runner, "ersin5", results)
    assert results[0]["status"] == "FAIL"
    assert results[0]["actual"] is None
    assert validator.summarize(results)["all_ok"] is False


def test_r3_arrow_missing_expected_rows_never_passes_vacuously():
    path = "/isolated/lbug_l2_w1_w10.arrow"
    runner = _R3Runner(arrow_payload={path: {"rows": 3, "columns": []}})
    results = []
    validator.check_arrow({"graph_ring_files": {"lbug_l2_w1_w10.arrow": {"canonical": path}}, "arrow_readers": {}}, runner, "python3", results, "ersin5")
    assert results[0]["status"] == "FAIL"
    assert "expected rows" in results[0]["detail"]


def test_r3_arrow_expected_absent_skips_probe_and_preserves_positive_path():
    path = "/isolated/lbug_l2_w1_w10.arrow"
    runner = _R3Runner(arrow_payload={path: {"rows": 3, "columns": []}})
    manifest = {"graph_ring_files": {"lbug_l2_w1_w10.arrow": {"canonical": path, "eb": {"present": False}}}, "arrow_readers": {}}
    results = []
    validator.check_arrow(manifest, runner, "python3", results, "eb")
    assert results[0]["status"] == "EXPECTED_ABSENT"
    assert runner.python_calls == []

    runner = _R3Runner(arrow_payload={path: {"rows": 3, "columns": []}})
    results = []
    validator.check_arrow({"graph_ring_files": {"lbug_l2_w1_w10.arrow": {"canonical": path}}, "arrow_readers": {"lbug_l2_w1_w10_arrow": {"rows": 3}}}, runner, "python3", results, "ersin5")
    assert results[0]["status"] == "PASS"
    assert len(runner.python_calls) == 1


def test_r3_generation_rejects_bool_instead_of_integer():
    runner = _R3Runner(presence=False, generation_text='{"committed_generation": true}')
    manifest = {
        "graph_ring_files": {"ladybug_cpg_v27.lbug": {"canonical": "/memory/ladybug_cpg_v27.lbug"}},
        "generations": {"ladybug_write_generation": {"committed_generation": 1}},
        "leontief_ucb": {"jetson_receipt": {"ersin5": {}}},
    }
    results = []
    validator.check_generation(manifest, runner, results, "ersin5")
    write = next(r for r in results if r["id"] == "generation:write")
    assert write["status"] == "FAIL"
    assert "bool/int" in write["detail"]
