"""Read-only lookup of a specific editor handoff in its originating swarm board."""
import argparse
import json
import re
import subprocess
from pathlib import Path
from uuid import UUID


def lookup(root, brain, board_id, run_id, revision):
    board_id = str(UUID(board_id))
    if not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
        raise ValueError("Expected the full Git commit from the handoff")
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if head != revision.lower():
        raise ValueError("Handoff revision differs from this checkout")
    board = brain / board_id / ".system_generated" / "swarm" / "board.jsonl"
    matches = []
    with board.open(encoding="utf-8-sig") as stream:
        for line in stream:
            entry = json.loads(line)
            if str(entry.get("request_id") or "") != run_id or not run_id:
                continue
            if re.search(r"(?<![0-9a-f])" + head + r"(?![0-9a-f])", entry.get("text", "").lower()):
                matches.append({"seq": entry["seq"], "agent": entry.get("agent")})
    if not matches:
        raise ValueError("No entry matches this board, request and commit")
    return {"board": board_id, "request_id": run_id, "commit": head, "messages": matches}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--brain", type=Path, default=Path.home()/".gemini"/"antigravity"/"brain")
    parser.add_argument("--board", required=True)
    parser.add_argument("--request", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(lookup(args.root, args.brain, args.board, args.request, args.commit)))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + "\n")
