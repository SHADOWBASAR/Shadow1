"""Read-only source parity check for the published AST index, not a caller/coverage proof."""
import argparse
import json
import re
import subprocess
from pathlib import Path


def run(root, index):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(root), *args])

    doc = json.loads(index.read_bytes())
    anchor = doc['source_revision']['commit']
    if not re.fullmatch('[0-9a-f]{40}', anchor):
        raise ValueError('expected immutable Git SHA')
    paths = {e['path'] for e in doc['symbols_catalog'] if e.get('path')}
    if not paths:
        raise ValueError('empty symbol file set')
    head = git('rev-parse', 'HEAD').decode().strip()

    def names(*args):
        return {s.decode('utf-8') for s in git(*args).split(b'\0') if s}

    changed = paths & names('diff', '--no-renames', '--name-only', '-z', anchor, head, '--')
    dirty = paths & (names('diff', '--no-renames', '--name-only', '-z', head, '--') |
                     names('ls-files', '--others', '--exclude-standard', '-z'))
    missing = {p for p in paths if not (root / p).is_file()}
    return dict(anchor=anchor, head=head, indexed_symbol_files=len(paths),
                anchor_declared_dirty=doc['source_revision'].get('worktree_dirty'),
                changed_since_anchor=sorted(changed), dirty_now=sorted(dirty), missing=sorted(missing),
                # A dirty build without per-file hashes cannot be authenticated from a commit.
                revision_check_passed=(doc['source_revision'].get('worktree_dirty') is False
                                       and not (changed or dirty or missing)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--index', type=Path, default=Path('docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json'))
    args = parser.parse_args()
    result = run(args.root, args.root / args.index)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['revision_check_passed'] else 1)
