"""Check literal counters and explicit typed paths in one local JSON object."""

import argparse
import json
from pathlib import Path
import sys


def classify(value, kind):
    if value is None:
        return {'state': 'null'}
    if kind == 'flag' and type(value) is bool:
        return {'state': 'true' if value else 'false'}
    if kind == 'count' and type(value) is int and value >= 0:
        return {'state': 'measured_zero' if value == 0 else 'measured_positive',
                'count': value}
    return {'state': 'wrong_type'}


def query(status, parts, kind):
    current = status
    for index, part in enumerate(parts):
        parent = index < len(parts) - 1
        if part not in current:
            return {'state': 'parent_missing' if parent else 'missing'}
        current = current[part]
        if parent and not isinstance(current, dict):
            return {'state': 'parent_null' if current is None else 'parent_wrong_type'}
    return classify(current, kind)


def report(status, fields, flag_paths=(), count_paths=()):
    if not isinstance(status, dict):
        raise ValueError('object required')
    literals = {key: query(status, [key], 'count') for key in fields}
    if not (flag_paths or count_paths):
        return literals
    result = {'fields': literals, 'flag_paths': {}, 'count_paths': {}}
    for kind, paths in [('flag', flag_paths), ('count', count_paths)]:
        for path in paths:
            parts = path.split('.')
            if not all(parts):
                raise ValueError('empty path segment')
            result[kind + '_paths'][path] = query(status, parts, kind)
    return result


def reject_constant(_):
    raise ValueError('non-JSON number')


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('ambiguous object')
        obj[key] = value
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('file', help='local UTF-8 JSON file')
    parser.add_argument('fields', nargs='*', help='literal top-level counter names')
    parser.add_argument('--flag-path', action='append', default=[], help='dot-separated boolean path (repeatable)')
    parser.add_argument('--count-path', action='append', default=[], help='dot-separated counter path (repeatable)')
    args = parser.parse_args(argv)
    if not (args.fields or args.flag_path or args.count_path):
        parser.error('at least one literal field or typed path is required')
    try:
        if args.file.replace('\\', '/').startswith('//') or '://' in args.file or '..' in Path(args.file).parts:
            raise ValueError('local path required')
        import os
        import tempfile
        raw_path = Path(args.file)
        if raw_path.is_symlink():
            raise ValueError('regular file required')
        real_file = os.path.realpath(os.fspath(raw_path))
        cwd_root = os.path.realpath(os.getcwd())
        repo_root = os.path.realpath(str(Path(__file__).resolve().parents[2]))
        tmp_root = os.path.realpath(tempfile.gettempdir())
        if not (
            real_file.startswith(cwd_root + os.sep)
            or real_file.startswith(repo_root + os.sep)
            or real_file.startswith(tmp_root + os.sep)
        ):
            raise ValueError('local path required')
        if not os.path.isfile(real_file):
            raise ValueError('regular file required')
        with open(real_file, encoding='utf-8-sig') as source:
            status = json.load(source, parse_constant=reject_constant,
                               object_pairs_hook=unique_object)
        output = report(status, args.fields, args.flag_path, args.count_path)
    except (OSError, ValueError, RecursionError):
        print('Cannot read an unambiguous local JSON status object.', file=sys.stderr)
        return 2
    print(json.dumps(output))
    return 0


if __name__ == '__main__':
    sys.exit(main())
