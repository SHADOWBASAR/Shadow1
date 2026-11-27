"""Inspect timestamp provenance in one archived worker snapshot; no live inputs."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def _instant(value):
    if not isinstance(value, str):
        raise ValueError('timestamp_utc must be a timestamp with a timezone')
    instant = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if instant.utcoffset() is None:
        raise ValueError('timestamp_utc has no timezone')
    return instant.astimezone(timezone.utc)


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def audit(raw):
    data = json.loads(raw, object_pairs_hook=_unique_keys)
    if not isinstance(data, dict) or not isinstance(data.get('runs'), dict):
        raise ValueError('expected a snapshot with a runs object')
    snapshot = _instant(data.get('timestamp_utc'))
    instants = set()
    missing = 0
    for row in data['runs'].values():
        if not isinstance(row, dict):
            raise ValueError('expected a run object')
        if 'timestamp_utc' not in row:
            missing += 1
        else:
            instants.add(_instant(row['timestamp_utc']))
    return {
        'source_sha256': hashlib.sha256(raw).hexdigest(),
        'snapshot_utc': snapshot.isoformat(),
        'run_records': len(data['runs']),
        'runs_without_explicit_timestamp': missing,
        'distinct_run_instants': len(instants),
        'multiple_run_instants_observed': len(instants) >= 2,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    args = parser.parse_args()
    try:
        import os
        import tempfile
        if '..' in args.snapshot.parts or args.snapshot.is_symlink():
            raise ValueError('unsafe snapshot path')
        real_snap = os.path.realpath(os.fspath(args.snapshot))
        cwd_root = os.path.realpath(os.getcwd())
        repo_root = os.path.realpath(str(Path(__file__).resolve().parents[2]))
        tmp_root = os.path.realpath(tempfile.gettempdir())
        if not (
            real_snap.startswith(cwd_root + os.sep)
            or real_snap.startswith(repo_root + os.sep)
            or real_snap.startswith(tmp_root + os.sep)
        ):
            raise ValueError('snapshot outside allowed roots')
        with open(real_snap, 'rb') as sf:
            snap_bytes = sf.read()
        print(json.dumps(audit(snap_bytes), indent=2))
    except (OSError, ValueError, OverflowError) as exc:
        parser.exit(2, f'invalid snapshot: {exc}\n')
