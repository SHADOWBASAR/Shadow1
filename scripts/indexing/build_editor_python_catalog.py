"""Complete Python definition inventory for tracked, allowlisted working-tree sources."""
import argparse
import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from .render_ai_ignores import iter_indexable_files, load_allowlist


def entry(raw):
    row = {'sha256': hashlib.sha256(raw).hexdigest(), 'definitions': []}
    try:
        root = ast.parse(raw)
    except (SyntaxError, ValueError, UnicodeError) as exc:
        row['error'] = str(exc)
        return row

    def visit(node, scope):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            scope = (*scope, node.name)
            row['definitions'].append(['.'.join(scope), node.lineno, type(node).__name__])
        for child in ast.iter_child_nodes(node):
            visit(child, scope)
    visit(root, ())
    return row


def build(repo):
    allow = load_allowlist(repo / 'config/index_allowlist.json')
    tracked = {s.decode() for s in subprocess.check_output(['git', '-C', str(repo), 'ls-files', '-z', '--', '*.py']).split(b'\0') if s}
    paths = sorted(tracked.intersection(iter_indexable_files(repo, allow)))
    files = {p: entry((repo / p).read_bytes()) for p in paths}
    return {'scope': 'tracked, present, allowlisted working-tree Python bytes',
            'head': subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(),
            'allowlist_sha256': allow.sha256, 'parser': sys.version.split()[0], 'files': files,
            'missing_tracked_python': sorted(p for p in tracked if not (repo / p).exists())}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    doc = build(Path(__file__).resolve().parents[2]); files = doc['files']
    errors = [p for p,v in files.items() if 'error' in v]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc,ensure_ascii=True,separators=(',',':'))+'\n',encoding='utf8')
    print(f'{len(files)} files; {sum(len(v["definitions"]) for v in files.values())} definitions; parse errors: {errors}; missing tracked: {len(doc["missing_tracked_python"])}')
    raise SystemExit(int(not files or bool(errors) or bool(doc['missing_tracked_python'])))
