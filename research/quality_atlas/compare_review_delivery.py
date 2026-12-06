"""Offline delivery audit. Reads two receipts; never transports or schedules work."""
import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path


def receipt(directory):
    base = Path(directory)
    meta = base / 'jetson_warp_domain_telemetry.json'
    raw = meta.read_bytes()
    data = json.loads(raw)
    files = {}
    for suffix in ('sbf', 'arrow'):
        path = base / ('leontief_atlas_priors.' + suffix)
        content = path.read_bytes()
        if not content or len(content) != data[suffix + '_bytes']:
            raise ValueError('empty or inconsistent ' + suffix)
        files[suffix] = hashlib.sha256(content).hexdigest()
    timestamp = datetime.fromisoformat(data['updated_at'].replace('Z', '+00:00'))
    if (timestamp.utcoffset() is None or not re.fullmatch(r'[0-9a-f]{64}', data['snapshot_sha256'])
            or meta.read_bytes() != raw):
        raise ValueError('invalid or changing telemetry')
    return dict(snapshot=data['snapshot_sha256'], generated=timestamp.isoformat(), files=files)


def compare(a, b):
    return dict(same_snapshot=a['snapshot'] == b['snapshot'],
                same_generation=a['generated'] == b['generated'],
                same_artifact_bytes=a['files'] == b['files'],
                exact_delivery=a == b)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directories', nargs='+', type=Path)
    dirs = p.parse_args().directories
    if len(dirs) == 1:
        print(json.dumps(receipt(dirs[0]), sort_keys=True))
    elif len(dirs) == 2:
        result = compare(*(receipt(d) for d in dirs))
        print(json.dumps(result, sort_keys=True))
        raise SystemExit(0 if result['exact_delivery'] else 1)
    else:
        p.error('supply one directory for a receipt, two for comparison')
