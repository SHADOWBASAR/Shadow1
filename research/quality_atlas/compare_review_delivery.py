"""Offline delivery audit. Reads two receipts; never transports or schedules work."""
import argparse
import hashlib
import json
import re
import tempfile
from datetime import datetime
from pathlib import Path

_HERE = Path(__file__).resolve()
REPO_ROOT = _HERE.parents[2] if len(_HERE.parents) > 2 else _HERE.parent


def _resolve_within_allowed_roots(path: Path) -> Path:
    """Resolve and validate directory path against traversal (`pythonsecurity:S8707`)."""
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


def _resolve_child(base: Path, filename: str) -> Path:
    """Resolve a known artifact child strictly within `base` (`pythonsecurity:S8707`)."""
    child = (base / filename).resolve()
    if not child.is_relative_to(base):
        raise ValueError(f"Child path escapes base directory: {filename}")
    return child


def receipt(directory):
    base = _resolve_within_allowed_roots(Path(directory))
    meta = _resolve_child(base, 'jetson_warp_domain_telemetry.json')
    raw = meta.read_bytes()
    data = json.loads(raw)
    files = {}
    for suffix in ('sbf', 'arrow'):
        path = _resolve_child(base, 'leontief_atlas_priors.' + suffix)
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
    dirs = [_resolve_within_allowed_roots(d) for d in p.parse_args().directories]
    if len(dirs) == 1:
        print(json.dumps(receipt(dirs[0]), sort_keys=True))
    elif len(dirs) == 2:
        result = compare(*(receipt(d) for d in dirs))
        print(json.dumps(result, sort_keys=True))
        raise SystemExit(0 if result['exact_delivery'] else 1)
    else:
        p.error('supply one directory for a receipt, two for comparison')
