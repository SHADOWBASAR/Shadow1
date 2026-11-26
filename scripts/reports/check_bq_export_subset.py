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


def _comparison(root: Path, check_rows=False) -> tuple[dict, str, dict]:
    import os
    import tempfile
    root = Path(root)
    if '..' in root.parts:
        raise ValueError('expected a local export directory and regular manifest')
    directory, manifest = root / 'bigquery', root / 'MANIFEST.json'
    if any(_linked(p) for p in (root, directory, manifest)) or not directory.is_dir() or not manifest.is_file():
        raise ValueError('expected a local export directory and regular manifest')
    real_manifest = os.path.realpath(os.fspath(manifest))
    cwd_root = os.path.realpath(os.getcwd())
    repo_root = os.path.realpath(str(Path(__file__).resolve().parents[2]))
    tmp_root = os.path.realpath(tempfile.gettempdir())
    if not (
        real_manifest.startswith(cwd_root + os.sep)
        or real_manifest.startswith(repo_root + os.sep)
        or real_manifest.startswith(tmp_root + os.sep)
    ):
        raise ValueError('expected a local export directory and regular manifest')
    with open(real_manifest, 'rb') as mf:
        raw = mf.read()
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
        digest = rec.get('sha256')
        if (name.casefold() in expected or type(rec.get('bytes')) is not int or rec['bytes'] < 0
                or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', digest)):
            raise ValueError('duplicate filename or invalid export metadata')
        expected[name.casefold()] = name, rec['bytes'], digest.lower(), rec.get('rows_exported')
    files = {}
    for path in directory.iterdir():
        if path.suffix.lower() != '.json':
            continue
        if path.name.casefold() in files or _linked(path) or not path.is_file():
            raise ValueError('ambiguous or non-regular export')
        files[path.name.casefold()] = path
    result = {k: [] for k in ('matched', 'missing', 'changed', 'extra')}
    rows = dict(verified=0, mismatched=0, unavailable=len(export_errors))
    for key, (name, size, digest, declared_rows) in expected.items():
        row_state = 'unavailable'
        path = files.pop(key, None)
        if path is None:
            state = 'missing'
        elif path.name != name or path.stat().st_size != size:
            state = 'changed'
        else:
            with path.open('rb') as stream:
                if check_rows and size <= 64 * 1024 * 1024:
                    # Count exactly the bytes authenticated below; never reopen a changing path.
                    blob = stream.read(size + 1)
                    state = 'matched' if len(blob) == size and hashlib.sha256(blob).hexdigest() == digest else 'changed'
                    if state == 'matched' and type(declared_rows) is int and declared_rows >= 0:
                        try:
                            items = json.loads(blob, object_pairs_hook=_unique, parse_constant=_invalid_number)
                            if isinstance(items, list):
                                row_state = 'verified' if len(items) == declared_rows else 'mismatched'
                            del items
                        except (ValueError, RecursionError):
                            pass
                else:
                    state = 'matched' if hashlib.file_digest(stream, 'sha256').hexdigest() == digest else 'changed'
        rows[row_state] += 1
        result[state].append(name)
    result['extra'] = [p.name for p in files.values()]
    result['export_errors'] = export_errors
    for names in result.values():
        names.sort()
    return result, hashlib.sha256(raw).hexdigest(), rows


def _invalid_number(_):
    raise ValueError('non-standard JSON number')


def compare(root: Path) -> dict:
    """Preserve the filename-level API used by local inventory callers."""
    return _comparison(root)[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--receipt', action='store_true',
                        help='bind counts to the exact local manifest bytes; not a cloud receipt')
    parser.add_argument('--check-rows', action='store_true', help='with --receipt: compare array lengths of matched exports up to 64 MiB')
    args = parser.parse_args()
    if args.check_rows and not args.receipt:
        parser.error('--check-rows requires --receipt')
    try:
        report, manifest_sha, rows = _comparison(args.root, args.check_rows)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'Cannot verify local backup: {type(exc).__name__}\n')
    counts = {k: len(v) for k, v in report.items()}
    payload = ({'schema_version': 1, 'scope': 'local_backup_files',
                'manifest_sha256': manifest_sha, 'counts': counts} if args.receipt else counts)
    if args.check_rows:
        payload['row_counts'] = rows
    print(json.dumps(payload, sort_keys=True))
    raise SystemExit(int(bool(report['missing'] or report['changed'] or report['export_errors']
                              or (args.check_rows and (rows['unavailable'] or rows['mismatched'])))))
