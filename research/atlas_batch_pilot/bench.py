"""End-to-end same-process comparison, alternating baseline and bounded batch.

Invoke from the isolated Linux directory adjacent to quality_atlas_20261123_v1.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter_ns
from contextlib import redirect_stdout

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
_ATLAS_DIR = HERE.parent / "quality_atlas_20261123_v1"
if not (_ATLAS_DIR / "atlas.py").is_file():
    _ATLAS_DIR = HERE.parent / "quality_atlas"
if not (_ATLAS_DIR / "atlas.py").is_file():
    raise FileNotFoundError(f"v1 atlas not found adjacent to {HERE}")
if str(_ATLAS_DIR) not in sys.path:
    sys.path.insert(0, str(_ATLAS_DIR))
import atlas
import batch


def baseline(path, about, as_of, repeat):
    # Exactly the v1 CLI main in the same Python process, including parse, read,
    # validation, selection, encoding and print for each independent invocation.
    argv = [str(path)]
    if about is not None:
        argv += ["--about", about]
    if as_of is not None:
        argv += ["--as-of", as_of]
    output = io.StringIO()
    with redirect_stdout(output):
        for _ in range(repeat):
            atlas.main(argv)
    return output.getvalue()


def optimized(path, about, as_of, repeat):
    argv = [str(path), "--repeat", str(repeat)]
    if about is not None:
        argv += ["--about", about]
    if as_of is not None:
        argv += ["--as-of", as_of]
    output = io.StringIO()
    with redirect_stdout(output):
        batch.main(argv)
    return output.getvalue()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--about", default="sui-pr-27375")
    parser.add_argument("--as-of", default="2026-11-23")
    parser.add_argument("--repeat", type=int, default=1000)
    parser.add_argument("--pairs", type=int, default=5)
    args = parser.parse_args()
    if args.repeat < 1 or args.pairs < 3:
        parser.error("repeat >= 1 and pairs >= 3 required")
    path = args.input.resolve()
    file_digest_before = hashlib.sha256(path.read_bytes()).hexdigest()
    # Warm interpreter/import and both paths before the timed alternating pairs.
    cold = {}
    for label, method in (("baseline", baseline), ("batch", optimized)):
        start = perf_counter_ns()
        result = method(path, args.about, args.as_of, args.repeat)
        cold[label] = {"ns": perf_counter_ns() - start, "output_sha256": digest(result)}
    if cold["baseline"]["output_sha256"] != cold["batch"]["output_sha256"]:
        raise AssertionError("cold output differs")
    pairs = []
    for pair in range(args.pairs):
        times = {}
        hashes = {}
        order = ("baseline", "batch") if pair % 2 == 0 else ("batch", "baseline")
        for label in order:
            method = baseline if label == "baseline" else optimized
            start = perf_counter_ns()
            result = method(path, args.about, args.as_of, args.repeat)
            times[label] = perf_counter_ns() - start
            hashes[label] = digest(result)
        if len(set(hashes.values())) != 1 or hashes["baseline"] != cold["baseline"]["output_sha256"]:
            raise AssertionError(f"output differs in pair {pair}")
        pairs.append({"order": list(order), "ns": times, "output_sha256": hashes["baseline"]})
    file_digest_after = hashlib.sha256(path.read_bytes()).hexdigest()
    if file_digest_before != file_digest_after:
        raise AssertionError("input file changed")
    baseline_ms = [p["ns"]["baseline"] / 1e6 for p in pairs]
    batch_ms = [p["ns"]["batch"] / 1e6 for p in pairs]
    record = {
        "input": str(path), "input_sha256": file_digest_before,
        "about": args.about, "as_of": args.as_of, "repeat": args.repeat,
        "pairs": pairs, "cold": cold,
        "median_warm_ms": {"baseline": statistics.median(baseline_ms), "batch": statistics.median(batch_ms)},
        "warm_speedup_ratio": statistics.median(baseline_ms) / statistics.median(batch_ms),
        "python": sys.version.split()[0], "output_bytes": len(result.encode("utf-8")),
    }
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
