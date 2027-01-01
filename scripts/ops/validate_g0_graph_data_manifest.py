#!/usr/bin/env python3
"""Read-only validator for the G0 graph-data manifest.

Checks a live target host (run ON the VM, or via SSH) strictly READ-ONLY against
docs/reports/2026-12-30-g0-graph-data-manifest.json:

  * expected files exist (canonical paths)
  * sha256 match
  * corpus JSONL line count == 373740
  * Arrow reader (pyarrow) row counts + W-predicate labels
  * Ladybug write-generation match
  * Jetson/Basis generation presence

The manifest's own nested contract is validated before any host check runs,
using the project's Draft 2020-12 jsonschema convention (jsonschema is an
existing project dependency, not a new one).

SSH targets are strictly validated (pythonsecurity:S8701): --host, --user
and --key are canonically validated before any Runner exists and re-verified
at every command assembly site; the remote python bootstrap stays a static
constant, with interpreter, argv and script travelling as JSON over stdin.

Semantics (missing != measured_zero):
  PASS            value matches the manifest
  FAIL            present but mismatched
  MISSING         entity absent on the host (file/table not found)
  MEASURED_ZERO   entity present but count == 0 (NOT missing)
  EXPECTED_ABSENT present-checked entity that is documented as absent (e.g. W11)
  SKIPPED         not applicable / reader unavailable on this host

No DB/service mutation. No writes on the VM. Read-only opens only
(pyarrow open_stream/open_file, ladybug read_only=True, sqlite ?mode=ro).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_MANIFEST = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                 "docs", "reports", "2026-12-30-g0-graph-data-manifest.json")
)
DEFAULT_VENV_PY = "/srv/shadow/venvs/shadow/bin/python3"
MANIFEST_SCHEMA_ID = "shadow.g0.graph-data-manifest.v1"

# --- Remote-python bootstrap (Sonar PR7 S8701: no interpolated shell command)
#
# run_python() must never again place the interpreter, CLI arguments or the
# script into a remote shell command string.  The ONLY command it may send is
# the fixed bootstrap constant below, assembled exclusively from module-level
# string literals and positively re-verified before every use (see
# _assert_static_remote_bootstrap).  Interpreter, argv and script travel as
# one JSON document over stdin; the bootstrap turns them back into a real
# argv array on the remote side and exec's the target interpreter directly
# (subprocess list form -- no shell anywhere).  The bootstrap itself needs a
# system python3 on the remote PATH; if that is missing the probe fails
# visibly instead of silently passing.
_REMOTE_PYTHON_BOOTSTRAP_SRC = (
    "import json,subprocess,sys;"
    "p=json.loads(sys.stdin.read());"
    "r=subprocess.run([p[\"python\"],\"-\"]+[str(a) for a in p.get(\"args\",[])],"
    "input=p[\"script\"],capture_output=True,text=True);"
    "sys.stdout.write(r.stdout);sys.stderr.write(r.stderr);sys.exit(r.returncode)"
)
_REMOTE_PYTHON_BOOTSTRAP_CMD = "python3 -c " + shlex.quote(_REMOTE_PYTHON_BOOTSTRAP_SRC)
_REMOTE_PYTHON_BOOTSTRAP_FORM = re.compile(r"\Apython3 -c '[^']*'\Z")
# Positive control for remote interpreters: fixed bare names, or absolute POSIX
# paths whose charset cannot carry shell metacharacters or Windows drives.
_ALLOWED_PYTHON_NAMES = ("python", "python3", "python3.12", "python.exe")
_REMOTE_PYTHON_PATH_RE = re.compile(r"\A/[A-Za-z0-9._+/-]+\Z")

# --- Strict SSH target validation (Sonar PR7 S8701, final round) ---
#
# --host, --user and --key are CLI-supplied values that become elements of
# the ssh argv (the "user@host" destination and the "-i" identity file).
# They are validated against the fixed canonical contracts below before any
# Runner stores them, and positively re-verified at every command assembly
# site, so no unchecked CLI value can reach subprocess.run().  The contracts
# admit exactly the shapes this validator legitimately needs (POSIX login
# names, RFC 1123 hostnames, IPv4 targets, POSIX/Windows identity-file
# paths) and structurally exclude leading dashes (ssh option injection),
# shell metacharacters, whitespace padding and control characters.
_SSH_USER_RE = re.compile(r"\A[A-Za-z_][A-Za-z0-9._-]{0,63}\Z")
_SSH_HOSTNAME_LABEL_RE = re.compile(
    r"\A[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z"
)
_SSH_IPV4_RE = re.compile(r"\A(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\Z")
_SSH_KEY_RE = re.compile(r"\A[A-Za-z0-9_~./\\][A-Za-z0-9 ._~/\\:+-]{0,4095}\Z")

# arrow file name -> key in manifest["arrow_readers"]
ARROW_MAP = {
    "lbug_l2_w1_w10.arrow": "lbug_l2_w1_w10_arrow",
    "kuzu_l2_w1_w10.arrow": "lbug_l2_w1_w10_arrow",
    "dual_graph_projection_stream.arrow": "dual_graph_projection_stream_arrow",
    "puma_rules.arrow": "puma_rules_arrow",
    "leontief_atlas_priors.arrow": "leontief_atlas_priors_arrow",
    "streaming_telemetry.arrow": "streaming_telemetry_arrow",
}
ARROW_REMOTE_PROBE = r'''
import json, os, sys
try:
    import pyarrow as pa, pyarrow.ipc as ipc
except Exception as e:
    print(json.dumps({"error": "pyarrow_missing: %r" % e})); sys.exit(0)
out = {}
for path in sys.argv[1:]:
    d = {}
    try:
        with pa.memory_map(path, "r") as src:
            try:
                t = ipc.open_file(src).read_all(); d["format"] = "file"
            except Exception:
                src.seek(0); t = ipc.open_stream(src).read_all(); d["format"] = "stream"
        d["rows"] = t.num_rows
        d["columns"] = list(t.schema.names)
        if "w_predicate" in t.schema.names:
            from collections import Counter
            d["w_predicate"] = dict(Counter(t.column("w_predicate").to_pylist()))
        out[path] = d
    except Exception as e:
        out[path] = {"error": repr(e)}
print(json.dumps(out))
'''

# Nested contract consumed by this validator, expressed with the project's
# Draft 2020-12 convention (see scripts/ci/validate_5_main_jsons.py).
# jsonschema is an existing project dependency (pyproject.toml), not a new
# one.  Every section this validator consumes must exist and be well typed so
# no host check crashes or is silently skipped on a malformed manifest.
_VM_FILE_SPEC = {
    "type": "object",
    "properties": {
        "sha256": {"type": "string", "minLength": 1},
        "size_bytes": {"type": "integer", "minimum": 0},
        "volatile": {"type": "boolean"},
        "present": {"type": "boolean"},
    },
}
_ARROW_READER_SPEC = {
    "type": "object",
    "properties": {
        "rows": {"type": "integer", "minimum": 0},
        "cols": {"type": "integer", "minimum": 0},
        "schema": {"type": "array", "items": {"type": "string"}},
    },
}
MANIFEST_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "G0 graph-data manifest nested contract",
    "type": "object",
    "required": [
        "schema", "canonical_paths", "corpus_373740", "graph_ring_files",
        "arrow_readers", "generations", "leontief_ucb",
    ],
    "properties": {
        "schema": {"const": MANIFEST_SCHEMA_ID},
        "canonical_paths": {
            "type": "object",
            "required": ["graph_ring_dir", "repo_memory_dir", "corpus_dir"],
            "properties": {
                "graph_ring_dir": {"type": "string", "minLength": 1},
                "repo_memory_dir": {"type": "string", "minLength": 1},
                "corpus_dir": {"type": "string", "minLength": 1},
            },
        },
        "corpus_373740": {
            "type": "object",
            "required": ["canonical_path", "sha256", "jsonl_line_count"],
            "properties": {
                "canonical_path": {"type": "string", "minLength": 1},
                "sha256": {"type": "string", "minLength": 1},
                "jsonl_line_count": {"type": "integer", "minimum": 0},
            },
        },
        "graph_ring_files": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "required": ["canonical"],
                "properties": {
                    "canonical": {"type": "string", "minLength": 1},
                    "ersin5": _VM_FILE_SPEC,
                    "eb": _VM_FILE_SPEC,
                },
            },
        },
        "arrow_readers": {
            "type": "object",
            "properties": {
                key: _ARROW_READER_SPEC for key in sorted(set(ARROW_MAP.values()))
            },
        },
        "generations": {
            "type": "object",
            "required": ["ladybug_write_generation"],
            "properties": {
                "ladybug_write_generation": {
                    "type": "object",
                    "required": ["committed_generation"],
                    "properties": {
                        "committed_generation": {"type": "integer"},
                    },
                },
            },
        },
        "leontief_ucb": {
            "type": "object",
            "required": ["jetson_receipt"],
            "properties": {
                "jetson_receipt": {
                    "type": "object",
                    "required": ["ersin5", "eb"],
                    "properties": {
                        vm: {
                            "type": "object",
                            "required": ["generation"],
                            "properties": {
                                "generation": {"type": "integer"},
                                "generation_id": {"type": "string"},
                            },
                        }
                        for vm in ("ersin5", "eb")
                    },
                },
            },
        },
    },
}


class Runner:
    """Read-only command/file accessor (local or over SSH).

    SSH targets are strictly validated (pythonsecurity:S8701): --host,
    --user and --key are CLI-supplied values that become ssh argv elements,
    so they are validated here -- before any process can exist -- and
    re-verified at every command assembly site (_ssh_base() and
    _ssh_destination()).
    """

    def __init__(self, host=None, user="azureuser", key=None, timeout=60):
        # S8701: store only canonically validated CLI values; a rejected
        # SSH target fails here, before any subprocess can be created.
        self.host = _validated_ssh_host(host)
        self.user = _validated_ssh_user(user)
        self.key = _validated_ssh_key(key)
        self.timeout = timeout

    @property
    def remote(self):
        return bool(self.host)

    def _ssh_base(self):
        # Host keys must already be provisioned in the user's trusted
        # known_hosts.  Never auto-accept an unknown or changed host key.
        # The option prefix is fully static; the only variable element is
        # the identity file, and it is positively re-validated here (S8701)
        # so no unchecked CLI value can enter the command.
        ssh = [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "IdentitiesOnly=yes",
            "-o", "StrictHostKeyChecking=yes",
            "-o", "ConnectTimeout=15",
        ]
        key = _validated_ssh_key(self.key)
        if key:
            ssh += ["-i", key]
        return ssh

    def _ssh_destination(self):
        # S8701: the destination argv element is assembled exclusively from
        # re-validated user and host values, never from raw CLI strings.
        host = _validated_ssh_host(self.host)
        user = _validated_ssh_user(self.user)
        if not host:
            raise ValueError("SSH destination requires a validated target host")
        return "%s@%s" % (user, host)

    def run(self, cmd):
        if self.remote:
            full = self._ssh_base() + [self._ssh_destination(), cmd]
            p = subprocess.run(full, capture_output=True, text=True,
                               timeout=self.timeout, shell=False)
            return p.returncode, p.stdout, p.stderr
        p = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True, text=True,
                           timeout=self.timeout, shell=False)
        return p.returncode, p.stdout, p.stderr

    def run_python(self, python, script, args=()):
        python, args = _validate_python_invocation(python, args, remote=self.remote)
        if self.remote:
            # S8701 (Sonar PR7): the remote interpreter, its CLI arguments and
            # the script are no longer interpolated into a shell command.  The
            # single static bootstrap constant is the only command sent; all
            # variable data travels as JSON over stdin and is reassembled into
            # a real argv array (no shell) on the remote side.  The ssh argv
            # itself carries only the static option prefix, the re-validated
            # destination and identity file, and the verified bootstrap
            # constant, and is executed with an explicit shell=False.
            _assert_static_remote_bootstrap(_REMOTE_PYTHON_BOOTSTRAP_CMD)
            payload = json.dumps(
                {"python": python, "script": str(script), "args": list(args)},
                ensure_ascii=True,
            )
            full = self._ssh_base() + [self._ssh_destination(),
                                       _REMOTE_PYTHON_BOOTSTRAP_CMD]
            p = subprocess.run(full, input=payload, capture_output=True, text=True,
                               timeout=self.timeout, shell=False)
            return p.returncode, p.stdout, p.stderr
        # Never pass the CLI-supplied interpreter through to a local process
        # sink.  Bare names use the already-running interpreter; the two
        # deployment venv paths are fixed, trusted constants.  Arbitrary
        # absolute executables are rejected by _trusted_local_python().
        trusted_python = _trusted_local_python(python)
        p = subprocess.run([trusted_python, "-", *args], input=str(script), capture_output=True,
                           text=True, timeout=self.timeout, shell=False)
        return p.returncode, p.stdout, p.stderr

    def exists(self, path):
        if self.remote:
            rc, out, _ = self.run("test -e %s && echo Y || echo N" % shlex.quote(path))
            if rc != 0:
                return None
            answer = out.strip()
            if answer == "Y":
                return True
            if answer == "N":
                return False
            return None
        return os.path.exists(path)

    def size(self, path):
        if self.remote:
            rc, out, _ = self.run("stat -c %%s %s 2>/dev/null" % shlex.quote(path))
            try:
                return int(out.strip())
            except ValueError:
                return None
        try:
            return os.path.getsize(path)
        except OSError:
            return None

    def sha256(self, path):
        if self.remote:
            rc, out, _ = self.run("sha256sum %s 2>/dev/null" % shlex.quote(path))
            parts = out.split()
            return parts[0] if parts else None
        h = hashlib.sha256()
        try:
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
        except OSError:
            return None
        return h.hexdigest()

    def read_text(self, path):
        if self.remote:
            rc, out, _ = self.run("cat %s 2>/dev/null" % shlex.quote(path))
            return out if rc == 0 else None
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return None

    def corpus_lines(self, path):
        # pipefail is essential: without it an invalid gzip stream can make
        # `wc -l` print a plausible-looking zero and hide the gzip failure.
        pipeline = "gzip -dc -- %s | wc -l" % shlex.quote(path)
        cmd = "bash -o pipefail -c %s" % shlex.quote(pipeline)
        try:
            rc, out, _ = self.run(cmd)
        except (OSError, subprocess.SubprocessError):
            return None
        if rc != 0:
            return None
        try:
            return int(out.strip())
        except (TypeError, ValueError):
            return None


def _sanitize_local_write_path(path, root=None):
    """Resolve *path* and require it to name a file below *root*.

    The default root is the invocation directory.  Resolving both paths before
    comparison rejects absolute/relative escapes and existing symlink escapes.
    No directory is created and no file is opened by this validation helper.
    """
    if path is None or not str(path).strip() or "\0" in str(path):
        raise ValueError("local output path must be non-empty and NUL-free")
    root_real = os.path.realpath(os.fspath(root) if root is not None else os.getcwd())
    if not os.path.isdir(root_real):
        raise ValueError("local output root is not a directory: %s" % root_real)
    raw_path = os.fspath(path)
    candidate = os.path.realpath(
        raw_path if os.path.isabs(raw_path) else os.path.join(root_real, raw_path)
    )
    root_cmp = os.path.normcase(root_real)
    candidate_cmp = os.path.normcase(candidate)
    try:
        common = os.path.normcase(os.path.commonpath([root_real, candidate]))
    except ValueError as exc:
        raise ValueError("local output path is outside the allowed root") from exc
    if common != root_cmp or candidate_cmp == root_cmp:
        raise ValueError(
            "local output path must name a file below %s" % root_real
        )
    if os.path.isdir(candidate):
        raise ValueError("local output path names a directory: %s" % candidate)
    return candidate


def _validate_python_invocation(python, args, *, remote=False):
    """Validate interpreter and arguments before any process is created."""
    executable = str(python or "")
    if not executable or any(char in executable for char in ("\x00", "\r", "\n")):
        raise ValueError("python executable must be non-empty and control-character-free")
    if executable not in _ALLOWED_PYTHON_NAMES:
        if remote:
            # Remote interpreters are POSIX paths by contract.  Do not use the
            # host's os.path.isabs(): on Windows it rejects a valid /srv/...
            # path (and Python 3.13 changed that behaviour).  The strict
            # POSIX allowlist below is the actual boundary and admits no
            # shell metacharacters, drives, whitespace or relative paths.
            if not executable.startswith("/"):
                raise ValueError("python executable is not an allowed bare name or regular absolute file")
            if not _REMOTE_PYTHON_PATH_RE.fullmatch(executable):
                raise ValueError(
                    "remote python executable must be an absolute POSIX path without "
                    "shell metacharacters"
                )
        elif not os.path.isabs(executable) or not os.path.isfile(os.path.realpath(executable)):
            raise ValueError("python executable is not an allowed bare name or regular absolute file")
    safe_args = []
    for argument in args:
        text = str(argument)
        if any(char in text for char in ("\x00", "\r", "\n")):
            raise ValueError("python arguments contain control characters")
        safe_args.append(text)
    return executable, safe_args


def _trusted_local_python(python):
    """Map a validated local request to a fixed trusted interpreter.

    ``--venv-python`` is also accepted for local probes, but it may name only
    the running interpreter or one of the two deployment venv constants.  In
    particular, an arbitrary existing executable is not a valid substitute:
    this keeps the local subprocess sink independent of CLI-controlled paths.
    """
    if python in _ALLOWED_PYTHON_NAMES or python == sys.executable:
        return sys.executable
    if python == DEFAULT_VENV_PY:
        return DEFAULT_VENV_PY
    if python == "/srv/shadow/prod/venv/bin/python3":
        return "/srv/shadow/prod/venv/bin/python3"
    raise ValueError(
        "local python executable must be the running interpreter or a canonical Shadow venv"
    )


def _assert_static_remote_bootstrap(cmd):
    """Positive control over the only remote shell command run_python sends.

    The command must be byte-for-byte the approved module constant and match
    its approved literal form; it never carries interpreter, argument or
    script data.  Anything else is refused before a process is created.
    """
    if not isinstance(cmd, str) or cmd != _REMOTE_PYTHON_BOOTSTRAP_CMD:
        raise ValueError("remote bootstrap command must be the approved constant")
    if not _REMOTE_PYTHON_BOOTSTRAP_FORM.match(cmd):
        raise ValueError("remote bootstrap command does not match the approved form")


def _validated_ssh_host(host):
    """Validate the --host CLI value into a canonical ssh target element.

    Accepts exactly an RFC 1123 hostname (alphanumeric labels of 1-63
    characters, hyphens only inside labels, at most 253 characters in
    total) or a dotted-quad IPv4 address whose octets are 0-255.  Leading
    dashes (ssh option injection), '@', ':', '/', whitespace, shell
    metacharacters and control characters are structurally impossible.
    Returns the validated text, or None for local mode (no host given).
    """
    if host is None:
        return None
    if not isinstance(host, str):
        raise ValueError("SSH target host must be a hostname or IPv4 address string")
    if not host or len(host) > 253:
        raise ValueError(
            "SSH target host must be a hostname or IPv4 address of 1-253 characters"
        )
    ipv4 = _SSH_IPV4_RE.fullmatch(host)
    if ipv4:
        if any(int(octet) > 255 for octet in ipv4.groups()):
            raise ValueError(
                "SSH target host is not a valid IPv4 address: octets must be 0-255"
            )
        return host
    if not all(_SSH_HOSTNAME_LABEL_RE.fullmatch(label) for label in host.split(".")):
        raise ValueError(
            "SSH target host must be a canonical RFC 1123 hostname or IPv4 "
            "address (no leading dash, metacharacter, whitespace or padding)"
        )
    return host


def _validated_ssh_user(user):
    """Validate the --user CLI value into a canonical ssh login element.

    POSIX login names only: a letter or '_' first, then letters, digits,
    '.', '_' or '-', at most 64 characters in total.  A leading dash (ssh
    option injection), '@', ':', whitespace, shell metacharacters and
    control characters are structurally impossible.
    """
    if not isinstance(user, str):
        raise ValueError("SSH user must be a POSIX login name string")
    if not _SSH_USER_RE.fullmatch(user):
        raise ValueError(
            "SSH user must be a canonical POSIX login name starting with a "
            "letter or '_' (no leading dash, metacharacter, whitespace or "
            "padding)"
        )
    return user


def _validated_ssh_key(key):
    """Validate the --key CLI value into a canonical ssh identity-file path.

    Accepts POSIX paths (absolute, relative or '~'-based) and Windows drive
    paths built from path characters only, at most 4096 characters.  A
    leading dash (ssh option injection), shell metacharacters, control
    characters and surrounding whitespace are refused.  Returns the
    validated text, or None when no identity file is requested.
    """
    if key is None:
        return None
    if not isinstance(key, str):
        raise ValueError("SSH identity file must be a path string")
    if not _SSH_KEY_RE.fullmatch(key) or key != key.strip():
        raise ValueError(
            "SSH identity file must be a canonical POSIX or Windows path "
            "without a leading dash, shell metacharacters, control "
            "characters or surrounding whitespace"
        )
    return key


def _allowed_read_roots():
    """Canonical allowed manifest read roots (pythonsecurity:S8707).

    Unchanged root set: the invocation directory, the canonical report
    directory of the default manifest, and the canonical temp directory --
    produced in the pathlib Path.resolve() form that Sonar's taint model
    accepts (same form as scripts/indexing/index_worktree_to_openclaw_neo4j.py
    and scripts/ops/v7_source_binding_ir.py).
    """
    return [
        Path.cwd().resolve(),
        Path(os.path.dirname(DEFAULT_MANIFEST)).resolve(),
        Path(tempfile.gettempdir()).resolve(),
    ]


def _contained_in_roots(path, roots):
    """True when *path* is at or below one of the canonical *roots*.

    Sonar-accepted containment idiom (pathlib is_relative_to), shared with
    scripts/indexing/index_worktree_to_openclaw_neo4j.py: comparing resolved
    Paths lexically is the canonical containment proof for S8707.
    """
    return any(path == root or path.is_relative_to(root) for root in roots)


def _sanitize_local_read_path(path):
    """Confine manifest reads to invocation, canonical report or temp roots.

    Fail-closed pipeline enforced before any open():
      1. reject empty paths and NUL or control characters;
      2. build the lexical absolute path (normalisation only, no symlink
         resolution) and refuse symlinked final components (no-follow) and
         anything that is not an existing regular file;
      3. canonicalise with pathlib Path.resolve() (this resolves intermediate
         directories) and require strict containment below an allowed root --
         the invocation directory, the canonical report directory or the
         canonical temp directory -- via the Sonar-accepted is_relative_to()
         form (_contained_in_roots); the previous commonpath() loop was not
         recognised by Sonar's taint model;
      4. re-verify the canonical path itself is a regular file, not a symlink
         and not a directory.
    """
    if path is None:
        raise ValueError("manifest path must be a non-empty text path")
    raw = os.fspath(path)
    if not isinstance(raw, str):
        raise ValueError("manifest path must be a non-empty text path")
    if not raw.strip() or any(char in raw for char in ("\x00", "\r", "\n")):
        raise ValueError("manifest path must be non-empty and free of NUL and control characters")
    lexical = os.path.abspath(raw)
    if os.path.islink(lexical):
        raise ValueError("manifest path must not be a symlink (no-follow)")
    try:
        lexical_mode = os.lstat(lexical).st_mode
    except OSError as exc:
        raise ValueError("manifest path is not an existing regular file") from exc
    if not stat.S_ISREG(lexical_mode):
        raise ValueError("manifest path is not a regular file")
    candidate = Path(lexical).expanduser().resolve()
    roots = _allowed_read_roots()
    if not _contained_in_roots(candidate, roots):
        raise ValueError("manifest path is outside the allowed read roots")
    if any(candidate == root for root in roots):
        # A manifest is a file: it must sit strictly BELOW an allowed root,
        # never BE one (preserves the exact pre-pathlib acceptance set).
        raise ValueError("manifest path is outside the allowed read roots")
    if os.path.islink(candidate) or os.path.isdir(candidate) or not os.path.isfile(candidate):
        raise ValueError("manifest path is not a regular readable file")
    return str(candidate)


def _open_manifest_no_follow(path):
    """Open the sanitized manifest read-only without following final symlinks.

    Only ever called with the canonical path returned by
    _sanitize_local_read_path().  As defense in depth for S8707 the opener
    also confines the exact value handed to os.open() itself, in the
    Sonar-accepted pathlib form: the parent directory is canonically resolved
    with Path.resolve() while the final component stays unresolved, so
    O_NOFOLLOW (where the platform provides it) still refuses a last-instant
    symlink swap, and the fstat on the opened descriptor positively confirms
    a regular file before json parsing; every other outcome fails closed.
    """
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    supplied = Path(os.fspath(path))
    leaf = supplied.name
    if leaf in ("", ".", ".."):
        raise ValueError("manifest path must end in a plain file name")
    canonical_dir = supplied.parent.expanduser().resolve()
    target = canonical_dir / leaf
    if not _contained_in_roots(target, _allowed_read_roots()):
        raise ValueError("manifest path is outside the allowed read roots")
    fd = os.open(target, flags)
    try:
        mode = os.fstat(fd).st_mode
    except OSError:
        os.close(fd)
        raise
    if not stat.S_ISREG(mode):
        os.close(fd)
        raise ValueError("manifest descriptor is not a regular file")
    return os.fdopen(fd, "r", encoding="utf-8")


def validate_manifest_contract(manifest):
    """Validate the manifest's nested contract before any host check runs.

    Uses the project's existing Draft 2020-12 jsonschema convention;
    jsonschema is an existing project dependency (pyproject.toml), not a new
    one.  Raises ValueError with bounded, precise errors, or returns None
    when the manifest satisfies the contract.
    """
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        # Fail closed: host checks never run against an unvalidated manifest.
        raise ValueError(
            "jsonschema (existing project dependency) is required to validate "
            "the manifest contract before host checks: %r" % (exc,)
        ) from exc
    Draft202012Validator.check_schema(MANIFEST_SCHEMA)
    validator = Draft202012Validator(MANIFEST_SCHEMA)
    errors = sorted(validator.iter_errors(manifest),
                    key=lambda error: list(error.absolute_path))
    problems = ["%s: %s" % (error.json_path, error.message) for error in errors[:12]]
    if len(errors) > 12:
        problems.append("(%d more schema errors)" % (len(errors) - 12))
    files = manifest.get("graph_ring_files") if isinstance(manifest, dict) else None
    ladybug = files.get("ladybug_cpg_v27.lbug") if isinstance(files, dict) else None
    if (not isinstance(ladybug, dict)
            or not isinstance(ladybug.get("canonical"), str)
            or not ladybug.get("canonical")):
        problems.append(
            "$.graph_ring_files['ladybug_cpg_v27.lbug'].canonical: must be declared "
            "because the write-generation and Jetson receipt checks are derived "
            "from this path"
        )
    if problems:
        raise ValueError("; ".join(problems))


def res(check_id, kind, status, expected=None, actual=None, detail=None):
    return {"id": check_id, "kind": kind, "status": status,
            "expected": expected, "actual": actual, "detail": detail}


def check_files(manifest, runner, vm, results):
    files = manifest.get("graph_ring_files", {})
    for name, meta in files.items():
        path = meta.get("canonical")
        per_vm = meta.get(vm, {})
        if per_vm.get("present") is False:
            presence = runner.exists(path)
            if presence is True:
                results.append(res("file:" + name, "file", "FAIL",
                                   expected="present=false (%s)" % vm, actual="present",
                                   detail=path))
            elif presence is False:
                results.append(res("file:" + name, "file", "EXPECTED_ABSENT",
                                   expected="present=false (%s)" % vm, actual="absent",
                                   detail=meta.get("role")))
            else:
                results.append(res("file:" + name, "file", "FAIL",
                                   expected="present=false (%s)" % vm, actual="unknown",
                                   detail="existence check failed for %s" % path))
            continue
        presence = runner.exists(path)
        if presence is None:
            results.append(res("file:" + name, "file", "FAIL", expected="exists", actual="unknown",
                               detail="existence probe failed (unknown, not absent): %s" % path))
            continue
        if presence is False:
            results.append(res("file:" + name, "file", "MISSING", expected="exists", actual="absent", detail=path))
            continue
        volatile = bool(per_vm.get("volatile"))
        drift_or_fail = "DRIFT" if volatile else "FAIL"
        exp_sha = per_vm.get("sha256")
        exp_size = per_vm.get("size_bytes")
        act_size = runner.size(path)
        if exp_size is not None:
            if act_size is None:
                # A declared size that cannot be measured is a verification
                # gap: never a silent pass, never mere drift.
                results.append(res("file:" + name, "file", "FAIL",
                                   expected={"size": exp_size}, actual={"size": None},
                                   detail="declared size could not be measured (stat unavailable): " + path))
                continue
            if act_size != exp_size:
                results.append(res("file:" + name, "file", drift_or_fail, expected={"size": exp_size}, actual={"size": act_size},
                                   detail=path + (" (volatile live artifact)" if volatile else "")))
                continue
        if exp_sha:
            act_sha = runner.sha256(path)
            if act_sha is None:
                results.append(res("file:" + name, "file", "FAIL", expected={"sha256": exp_sha}, actual=None,
                                   detail="sha256 unreadable (probe failed; unknown measurement)"))
            elif act_sha != exp_sha:
                results.append(res("file:" + name, "file", drift_or_fail, expected={"sha256": exp_sha}, actual={"sha256": act_sha},
                                   detail=path + (" (volatile live artifact)" if volatile else "")))
            else:
                results.append(res("file:" + name, "file", "PASS", expected={"sha256": exp_sha, "size": exp_size}, actual={"sha256": act_sha, "size": act_size}, detail=path))
        else:
            results.append(res("file:" + name, "file", "PASS", expected={"size": exp_size}, actual={"size": act_size}, detail="sha256 not declared"))


def check_corpus(manifest, runner, results):
    c = manifest.get("corpus_373740", {})
    path = c.get("canonical_path")
    presence = runner.exists(path)
    if presence is None:
        results.append(res("corpus:373740", "corpus", "FAIL", expected="exists", actual="unknown",
                           detail="existence probe failed (unknown, not absent): %s" % path))
        return
    if presence is False:
        results.append(res("corpus:373740", "corpus", "MISSING", expected="exists", actual="absent", detail=path))
        return
    act_sha = runner.sha256(path)
    if act_sha != c.get("sha256"):
        results.append(res("corpus:sha", "corpus", "FAIL", expected=c.get("sha256"), actual=act_sha, detail=path))
    else:
        results.append(res("corpus:sha", "corpus", "PASS", expected=c.get("sha256"), actual=act_sha, detail=path))
    lines = runner.corpus_lines(path)
    exp_lines = c.get("jsonl_line_count")
    if lines is None:
        results.append(res("corpus:lines", "corpus", "FAIL", expected=exp_lines, actual=None, detail="gzip -dc | wc -l failed"))
    elif lines == 0:
        results.append(res("corpus:lines", "corpus", "MEASURED_ZERO", expected=exp_lines, actual=0, detail="file present but 0 lines"))
    elif lines != exp_lines:
        results.append(res("corpus:lines", "corpus", "FAIL", expected=exp_lines, actual=lines, detail=path))
    else:
        results.append(res("corpus:lines", "corpus", "PASS", expected=exp_lines, actual=lines, detail=path))


def check_paths(manifest, runner, results):
    cp = manifest.get("canonical_paths", {})
    candidates = []
    for key in ("graph_ring_dir", "repo_memory_dir", "corpus_dir"):
        if cp.get(key):
            candidates.append(cp[key])
    for cand in candidates:
        presence = runner.exists(cand)
        if presence is None:
            results.append(res("path:" + cand, "path", "FAIL", expected="exists", actual="unknown",
                               detail="existence probe failed (unknown, not absent): %s" % cand))
        elif presence:
            results.append(res("path:" + cand, "path", "PASS", expected="exists", actual="present", detail=cand))
        else:
            results.append(res("path:" + cand, "path", "MISSING", expected="exists", actual="absent", detail=cand))


def check_arrow(manifest, runner, venv_py, results, vm="ersin5"):
    files = manifest.get("graph_ring_files", {})
    readers = manifest.get("arrow_readers", {})
    paths = []
    expected_absent = []
    for name in ARROW_MAP:
        meta = files.get(name, {})
        if not meta.get("canonical"):
            continue
        if meta.get(vm, {}).get("present") is False:
            expected_absent.append((name, meta["canonical"]))
            continue
        paths.append(meta["canonical"])
    for name, path in expected_absent:
        results.append(res("arrow:" + name, "arrow", "EXPECTED_ABSENT",
                           expected="present=false (%s)" % vm, actual="absent", detail=path))
    if not paths:
        if not expected_absent:
            results.append(res("arrow:*", "arrow", "SKIPPED", detail="no arrow files declared"))
        return
    rc, out, err = runner.run_python(venv_py, ARROW_REMOTE_PROBE, paths)
    data = {}
    try:
        data = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
    except Exception:
        data = {}
    if rc != 0:
        results.append(res("arrow:reader", "arrow", "FAIL", expected="probe exit 0",
                           actual=rc, detail="Arrow probe failed: %s" % (err.strip()[:200])))
        return
    if isinstance(data, dict) and data.get("error"):
        probe_error = str(data["error"])
        status = "SKIPPED" if probe_error.startswith("pyarrow_missing:") else "FAIL"
        results.append(res("arrow:reader", "arrow", status,
                           expected="usable Arrow reader", actual=None, detail=probe_error))
        return
    if not isinstance(data, dict) or not data:
        results.append(res("arrow:reader", "arrow", "FAIL", expected="probe JSON results",
                           actual=None, detail="empty or invalid Arrow probe output: %s" % (err.strip()[:200])))
        return
    for name, key in ARROW_MAP.items():
        meta = files.get(name, {})
        path = meta.get("canonical")
        if not path or meta.get(vm, {}).get("present") is False:
            continue
        d = data.get(path)
        reader = readers.get(key, {})
        exp_rows = reader.get("rows")
        if not isinstance(d, dict):
            results.append(res("arrow:" + name, "arrow", "FAIL", expected=exp_rows,
                               actual=None, detail="Arrow probe returned no file result for " + path))
            continue
        if "error" in d:
            results.append(res("arrow:" + name, "arrow", "FAIL", expected=exp_rows, actual=None, detail=d["error"]))
            continue
        declared_schema = reader.get("schema")
        actual_columns = d.get("columns") if "columns" in d else d.get("schema")
        if declared_schema is not None:
            missing_columns = []
            if not isinstance(actual_columns, list):
                missing_columns = list(declared_schema)
            else:
                missing_columns = [c for c in declared_schema if c not in actual_columns]
            if missing_columns:
                results.append(res("arrow:" + name + ":schema", "arrow", "FAIL",
                                   expected=declared_schema, actual=actual_columns,
                                   detail="missing declared columns: " + ",".join(missing_columns)))
            else:
                results.append(res("arrow:" + name + ":schema", "arrow", "PASS",
                                   expected=declared_schema, actual=actual_columns, detail=path))
        if exp_rows is None:
            results.append(res("arrow:" + name, "arrow", "FAIL",
                               expected="rows in manifest arrow_readers[%s]" % key, actual=None,
                               detail="manifest arrow_readers missing expected rows (fail-closed)"))
            continue
        act_rows = d.get("rows")
        if isinstance(act_rows, bool) or not isinstance(act_rows, int):
            results.append(res("arrow:" + name, "arrow", "FAIL", expected=exp_rows,
                               actual=act_rows, detail="Arrow row count unavailable for " + path))
        elif act_rows == 0:
            results.append(res("arrow:" + name, "arrow", "MEASURED_ZERO", expected=exp_rows, actual=0, detail=path))
        elif act_rows != exp_rows:
            results.append(res("arrow:" + name, "arrow", "FAIL", expected=exp_rows, actual=act_rows, detail=path))
        else:
            results.append(res("arrow:" + name, "arrow", "PASS", expected=exp_rows, actual=act_rows, detail=path))
    # W11 documented as a separate predicate -> must be absent from the Arrow
    lbug_path = files.get("lbug_l2_w1_w10.arrow", {}).get("canonical")
    if lbug_path:
        d = data.get(lbug_path)
        labels = d.get("w_predicate") if isinstance(d, dict) else None
        columns = None
        if isinstance(d, dict):
            columns = d.get("columns") if "columns" in d else d.get("schema")
        problem = None
        if not isinstance(d, dict):
            problem = "W11 absence is not measurable: no lbug Arrow probe result"
        elif d.get("error"):
            problem = "W11 absence is not measurable: %s" % d["error"]
        elif not isinstance(columns, list) or "w_predicate" not in columns:
            problem = "W11 absence is not measurable: required w_predicate column is missing"
        elif not isinstance(labels, dict):
            problem = "W11 absence is not measurable: w_predicate labels are unavailable"
        if problem:
            results.append(res("arrow:W11_separate_predicate", "arrow", "FAIL",
                               expected="W11 absent with readable w_predicate",
                               actual=columns if labels is None else labels, detail=problem))
        else:
            label_names = [str(label) for label in labels]
            if any(label.startswith("W11") for label in label_names):
                results.append(res("arrow:W11_separate_predicate", "arrow", "FAIL", expected="W11 absent", actual=sorted(label_names), detail="W11 must NOT be in Arrow"))
            else:
                results.append(res("arrow:W11_separate_predicate", "arrow", "EXPECTED_ABSENT", expected="W11 absent", actual="absent", detail="labels=" + ",".join(sorted(label_names))))


def check_generation(manifest, runner, results, vm="ersin5"):
    gen = manifest.get("generations", {})
    exp_committed = gen.get("ladybug_write_generation", {}).get("committed_generation")
    path = manifest.get("graph_ring_files", {}).get("ladybug_cpg_v27.lbug", {}).get("canonical")
    gen_path = None
    if path:
        gen_path = os.path.dirname(path) + "/ladybug_cpg_v27.write.generation"
    if gen_path:
        txt = runner.read_text(gen_path)
        if txt is None:
            results.append(res("generation:write", "generation", "MISSING", expected=exp_committed, actual="absent", detail=gen_path))
        else:
            try:
                committed = json.loads(txt).get("committed_generation")
            except Exception:
                committed = None
            if committed is None:
                results.append(res("generation:write", "generation", "FAIL", expected=exp_committed, actual=txt.strip()[:120], detail=gen_path))
            elif isinstance(committed, bool) != isinstance(exp_committed, bool):
                results.append(res("generation:write", "generation", "FAIL", expected=exp_committed, actual=committed,
                                   detail=gen_path + " (bool/int type confusion rejected)"))
            elif committed == exp_committed:
                results.append(res("generation:write", "generation", "PASS", expected=exp_committed, actual=committed, detail=gen_path))
            else:
                results.append(res("generation:write", "generation", "FAIL", expected=exp_committed, actual=committed, detail=gen_path))
    jr = manifest.get("leontief_ucb", {}).get("jetson_receipt", {})
    expected_jr = jr.get(vm, {})
    expected_receipt = {
        "generation": expected_jr.get("generation"),
        "generation_id": expected_jr.get("generation_id"),
    }
    receipt = os.path.dirname(path) + "/jetson_latest/jetson_delivery_receipt.json" if path else None
    if receipt:
        receipt_presence = runner.exists(receipt)
        if receipt_presence is False:
            results.append(res("generation:jetson_receipt", "generation", "MISSING",
                               expected=expected_receipt, actual="absent", detail=receipt))
        elif receipt_presence is not True:
            results.append(res("generation:jetson_receipt", "generation", "FAIL",
                               expected=expected_receipt, actual="unknown",
                               detail="receipt existence check failed; " + receipt))
        else:
            txt = runner.read_text(receipt)
            payload = None
            parse_error = None
            if txt is None:
                parse_error = "receipt is unreadable"
            else:
                try:
                    payload = json.loads(txt)
                except (TypeError, ValueError) as exc:
                    parse_error = "receipt is empty or invalid JSON: %s" % exc
            if not isinstance(payload, dict):
                if parse_error is None:
                    parse_error = "receipt JSON must be an object"
                results.append(res("generation:jetson_receipt", "generation", "FAIL",
                                   expected=expected_receipt,
                                   actual=(txt.strip()[:120] if isinstance(txt, str) else None),
                                   detail=parse_error + "; " + receipt))
            else:
                actual_receipt = {
                    "generation": payload.get("generation"),
                    "generation_id": payload.get("generation_id"),
                }
                problems = []
                actual_generation = payload.get("generation")
                expected_generation = expected_receipt["generation"]
                if isinstance(actual_generation, bool) or not isinstance(actual_generation, int):
                    problems.append("receipt generation is missing or not an integer")
                if isinstance(expected_generation, bool) or not isinstance(expected_generation, int):
                    problems.append("manifest generation is missing or not an integer")
                elif actual_generation != expected_generation:
                    problems.append("receipt generation does not match the selected VM manifest generation")
                expected_generation_id = expected_receipt["generation_id"]
                if expected_generation_id is not None and payload.get("generation_id") != expected_generation_id:
                    problems.append("receipt generation_id does not match the selected VM manifest generation_id")
                results.append(res("generation:jetson_receipt", "generation",
                                   "FAIL" if problems else "PASS",
                                   expected=expected_receipt, actual=actual_receipt,
                                   detail=("; ".join(problems) + "; " if problems else "") + receipt))


def summarize(results):
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    ok = not any(
        r["status"] in ("FAIL", "MISSING")
        or (
            r["status"] == "MEASURED_ZERO"
            and isinstance(r.get("expected"), (int, float))
            and not isinstance(r.get("expected"), bool)
            and r["expected"] > 0
            and r.get("actual") == 0
        )
        for r in results
    )
    return {"total": len(results), "counts": counts, "all_ok": ok}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only G0 graph-data manifest validator")
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST)
    ap.add_argument("--vm", choices=["ersin5", "eb"], default="ersin5",
                    help="which VM column of the manifest to validate against")
    ap.add_argument("--host", default=None, help="SSH target (omit to run locally on the VM)")
    ap.add_argument("--user", default="azureuser")
    ap.add_argument("--key", default=None, help="SSH private key path")
    ap.add_argument("--venv-python", default=DEFAULT_VENV_PY, help="python with pyarrow on the target")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args(argv)

    json_out = None
    if args.json_out:
        try:
            json_out = _sanitize_local_write_path(args.json_out)
        except ValueError as exc:
            ap.error(str(exc))

    try:
        manifest_path = _sanitize_local_read_path(args.manifest)
        with _open_manifest_no_follow(manifest_path) as fh:
            manifest = json.load(fh)
    except (OSError, ValueError) as exc:
        ap.error("cannot read manifest %s: %s" % (args.manifest, exc))

    try:
        validate_manifest_contract(manifest)
    except ValueError as exc:
        ap.error("manifest contract invalid: %s" % exc)

    try:
        runner = Runner(host=args.host, user=args.user, key=args.key)
    except ValueError as exc:
        ap.error("invalid SSH target: %s" % exc)
    results = []
    check_paths(manifest, runner, results)
    check_files(manifest, runner, args.vm, results)
    check_corpus(manifest, runner, results)
    check_arrow(manifest, runner, args.venv_python, results, args.vm)
    check_generation(manifest, runner, results, args.vm)

    report = {
        "schema": "shadow.g0.graph-data-manifest.validation.v1",
        "manifest": args.manifest,
        "vm": args.vm,
        "target": (args.host or "local"),
        "read_only": True,
        "summary": summarize(results),
        "results": results,
    }
    out = json.dumps(report, indent=2)
    if json_out:
        with open(json_out, "w", encoding="utf-8") as fh:
            fh.write(out + "\n")
    print(out)
    return 0 if report["summary"]["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
