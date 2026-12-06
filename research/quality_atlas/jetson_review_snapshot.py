"""Freeze local Quality Atlas Python import dependencies from an immutable Git tree.

Review coverage only. Edges are static imports, not observed regressions.
No scanner targets, network input, scheduler or external knowledge store.
"""
import argparse
import ast
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path


_HERE = Path(__file__).resolve()
REPO_ROOT = _HERE.parents[2] if len(_HERE.parents) > 2 else _HERE.parent
ROOT = 'research/quality_atlas/'
MODULES = ('atlas', 'effort_leontief', 'evidence_cube', 'release_learning',
           'test_effort_leontief', 'test_evidence_cube', 'test_release_learning')
_ALLOWED_GIT_SUBCOMMANDS = frozenset({'rev-parse', 'show'})
_ALLOWED_GIT_FLAGS = frozenset({'--verify', '--end-of-options', '-s', '--format=%cI'})
_SAFE_REV_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$')
_SAFE_GIT_ARG_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/^{}-]{0,255}$')
_SHA_RE = re.compile(r'^[0-9a-f]{40,64}$')


def _resolve_within_allowed_roots(path: Path) -> Path:
    """Resolve and validate a path against directory traversal (`pythonsecurity:S8707`)."""
    candidate = Path(path)
    if "\x00" in str(candidate) or ".." in candidate.parts:
        raise ValueError(f"Unsafe path traversal rejected: {path}")
    resolved = candidate.resolve()
    allowed_roots = (
        REPO_ROOT.resolve(),
        Path("/home/or").resolve(),
        Path(tempfile.gettempdir()).resolve(),
    )
    for root in allowed_roots:
        if resolved.is_relative_to(root):
            return resolved
    raise ValueError(f"Path outside allowed roots rejected: {path}")


def _validate_revision_arg(revision: str) -> str:
    """Validate git revision argument against option/command injection (`pythonsecurity:S8705`)."""
    text = str(revision).strip()
    if not text or text.startswith('-') or '..' in text or '\x00' in text:
        raise ValueError(f'Unsafe git revision rejected: {revision!r}')
    match = _SAFE_REV_RE.fullmatch(text)
    if not match:
        raise ValueError(f'Invalid git revision syntax rejected: {revision!r}')
    return match.group(0)


def _validate_repo_dir(repo: Path | None) -> Path:
    """Validate repository directory passed to `git -C` (`pythonsecurity:S8705`)."""
    target = REPO_ROOT if repo is None else Path(repo)
    resolved = _resolve_within_allowed_roots(target)
    if str(resolved).startswith('-'):
        raise ValueError(f'Unsafe repository path rejected: {repo!r}')
    return resolved


def snapshot(revision, repo=None):
    safe_repo = _validate_repo_dir(repo)
    safe_revision = _validate_revision_arg(revision)

    def git(subcommand, *args):
        if subcommand not in _ALLOWED_GIT_SUBCOMMANDS:
            raise ValueError(f'Disallowed git subcommand: {subcommand!r}')
        validated_args = []
        for arg in args:
            text = str(arg)
            if text in _ALLOWED_GIT_FLAGS:
                validated_args.append(text)
                continue
            if text.startswith('-') or '..' in text or '\x00' in text or not _SAFE_GIT_ARG_RE.fullmatch(text):
                raise ValueError(f'Disallowed git argument: {arg!r}')
            validated_args.append(text)
        return subprocess.check_output(['git', '-C', str(safe_repo), subcommand, *validated_args])

    rev = git('rev-parse', '--verify', '--end-of-options', safe_revision + '^{commit}').decode().strip()
    if not _SHA_RE.fullmatch(rev):
        raise ValueError(f'Unexpected git commit hash: {rev!r}')
    edges, sources = [], {}
    for dst in MODULES:
        raw = git('show', f'{rev}:{ROOT}{dst}.py')
        sources[dst] = hashlib.sha256(raw).hexdigest()
        for stmt in ast.walk(ast.parse(raw)):
            if isinstance(stmt, ast.ImportFrom) and stmt.module in MODULES:
                edges.append((stmt.module, dst))
            elif isinstance(stmt, ast.Import):
                edges.extend((n.name, dst) for n in stmt.names if n.name in MODULES)
    return dict(schema='atlas-review-imports/v1', revision=rev,
                committed_at=git('show', '-s', '--format=%cI', rev).decode().strip(),
                nodes=list(MODULES), source_sha256=sources, edges=sorted(set(edges)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--revision', default='HEAD')
    args = p.parse_args()
    safe_output = _resolve_within_allowed_roots(args.output)
    with safe_output.open('x', encoding='utf8') as f:
        json.dump(snapshot(args.revision), f, sort_keys=True)
