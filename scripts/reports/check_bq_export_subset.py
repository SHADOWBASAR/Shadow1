"""Compare a local BigQuery backup directory against its dated MANIFEST.json.

This reads regular files in an operator-controlled local backup, not cloud tables.
Extra exports are reported separately; they do not invalidate the historical subset.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate manifest key')
        result[key] = value
    return result


def _linked(path):
    return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def _comparison(root: Path) -> tuple[dict, str]:
    root = Path(root)
    directory, manifest = root / 'bigquery', root / 'MANIFEST.json'
    if any(_linked(p) for p in (root, directory, manifest)) or not directory.is_dir() or not manifest.is_file():
        raise ValueError('expected a local export directory and regular manifest')
    raw = manifest.read_bytes()
    data = json.loads(raw, object_pairs_hook=_unique)
    records = data.get('bigquery') if isinstance(data, dict) else None
    if not isinstance(records, dict) or not records:
        raise ValueError('missing BigQuery export records')
    expected, export_errors = {}, []
    for table, rec in records.items():
        if isinstance(rec, dict) and 'error' in rec:
            if ('file' in rec or not isinstance(rec['error'], str) or not rec['error'].strip()
                    or type(rec.get('rows_exported')) is not int or rec['rows_exported'] != 0):
                raise ValueError('ambiguous export error record')
            export_errors.append(table)
            continue
        name = rec.get('file') if isinstance(rec, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*\.json', name):
            raise ValueError('invalid export basename')
        if name.casefold() in expected or type(rec.get('bytes')) is not int or rec['bytes'] < 0 or not re.fullmatch(r'[0-9a-fA-F]{64}', str(rec.get('sha256', ''))):
            raise ValueError('duplicate filename or invalid export metadata')
        expected[name.casefold()] = name, rec['bytes'], rec['sha256'].lower()
    files = {}
    for path in directory.iterdir():
        if path.suffix.lower() != '.json':
            continue
        if path.name.casefold() in files or _linked(path) or not path.is_file():
            raise ValueError('ambiguous or non-regular export')
        files[path.name.casefold()] = path
    result = {k: [] for k in ('matched', 'missing', 'changed', 'extra')}
    for key, (name, size, digest) in expected.items():
        path = files.pop(key, None)
        if path is None:
            state = 'missing'
        elif path.name != name or path.stat().st_size != size:
            state = 'changed'
        else:
            with path.open('rb') as stream:
                state = 'matched' if hashlib.file_digest(stream, 'sha256').hexdigest() == digest else 'changed'
        result[state].append(name)
    result['extra'] = [p.name for p in files.values()]
    result['export_errors'] = export_errors
    for names in result.values():
        names.sort()
    return result, hashlib.sha256(raw).hexdigest()


def compare(root: Path) -> dict:
    """Preserve the filename-level API used by local inventory callers."""
    return _comparison(root)[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--receipt', action='store_true',
                        help='bind counts to the exact local manifest bytes; not a cloud receipt')
    args = parser.parse_args()
    try:
        report, manifest_sha = _comparison(args.root)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'Cannot verify local backup: {type(exc).__name__}\n')
    counts = {k: len(v) for k, v in report.items()}
    payload = ({'schema_version': 1, 'scope': 'local_backup_files',
                'manifest_sha256': manifest_sha, 'counts': counts} if args.receipt else counts)
    print(json.dumps(payload, sort_keys=True))
    raise SystemExit(int(bool(report['missing'] or report['changed'] or report['export_errors'])))
