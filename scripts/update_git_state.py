"""Refresh the Git snapshot in all three state manifests from committed HEAD."""

import argparse
from collections import Counter
import json
from pathlib import Path, PurePosixPath
import subprocess
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = ("dev-matrix.json", "deploy-matrix.json", "prod-health-digest.json")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def collect_git_snapshot():
    commit_sha = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    tracked_paths = git("ls-tree", "-r", "-z", "--name-only", commit_sha)
    paths = [PurePosixPath(path.decode("utf-8", errors="surrogateescape"))
             for path in tracked_paths.split(b"\0") if path]
    extensions = Counter(path.suffix for path in paths)
    names = Counter(path.name for path in paths)
    return {
        "commit_sha": commit_sha,
        "tracked_paths": len(paths),
        "rust_source_files": extensions[".rs"],
        "python_source_files": extensions[".py"],
        "move_source_files": extensions[".move"],
        "cargo_manifests": names["Cargo.toml"],
        "move_manifests": names["Move.toml"],
    }


def render_manifest(path, snapshot):
    data = json.loads(path.read_text(encoding="utf-8"))
    data["git_snapshot"] = snapshot
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def atomic_write(path, content):
    with NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", newline="\n", delete=False
    ) as output:
        temporary = Path(output.name)
        try:
            output.write(content)
        except Exception:
            output.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Exit 1 if any Git snapshot is stale.")
    args = parser.parse_args()
    snapshot = collect_git_snapshot()
    manifests = [ROOT / "state" / name for name in MANIFESTS]
    # Read all inputs before the first write.
    rendered = {path: render_manifest(path, snapshot) for path in manifests}
    changed = [
        path for path in manifests
        if json.loads(path.read_text(encoding="utf-8")) != json.loads(rendered[path])
    ]
    for path in changed:
        if args.check:
            print(f"Stale Git snapshot in {path.relative_to(ROOT)}")
        else:
            atomic_write(path, rendered[path])
    return int(args.check and bool(changed))


if __name__ == "__main__":
    raise SystemExit(main())
