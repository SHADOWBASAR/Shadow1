"""Run identical documentation-graph atlas queries in one bounded invocation.

No persistence or cross-invocation cache. Source atlas.py remains unchanged.
"""

import argparse
import json
from pathlib import Path
import sys


def run(input_path, about=None, as_of=None, repeat=1):
    if repeat < 1:
        raise ValueError("repeat must be positive")
    # Deliberately import the already-installed adjacent v1; do not copy or alter it.
    import sys
    source = Path(__file__).resolve().parent.parent / "quality_atlas_20261123_v1"
    if not (source / "atlas.py").is_file():
        source = source.parent / "quality_atlas"
    if not (source / "atlas.py").is_file():
        raise ValueError(f"v1 atlas not found adjacent to {Path(__file__).resolve().parent}")
    sys.path.insert(0, str(source))
    import atlas

    import os
    import tempfile
    if ".." in Path(input_path).parts:
        raise ValueError("parent traversal rejected")
    real_input = os.path.realpath(os.fspath(input_path))
    cwd_root = os.path.realpath(os.getcwd())
    repo_root = os.path.realpath(str(Path(__file__).resolve().parents[2]))
    tmp_root = os.path.realpath(tempfile.gettempdir())
    if not (
        real_input.startswith(cwd_root + os.sep)
        or real_input.startswith(repo_root + os.sep)
        or real_input.startswith(tmp_root + os.sep)
    ):
        raise ValueError("input path outside allowed local roots")
    with open(real_input, encoding="utf-8") as stream:
        data = json.load(stream)
    # First selection still validates the entire graph. Retain only this result for
    # identical parameters and unchanged in-memory input; no filesystem cache.
    result = atlas.select(data, about=about, as_of=as_of)
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    return [encoded] * repeat


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--about")
    parser.add_argument("--as-of")
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        for line in run(args.input, args.about, args.as_of, args.repeat):
            print(line)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(2, f"atlas-batch: {exc}\n")


if __name__ == "__main__":
    main()
