#!/usr/bin/env python3
"""Non-failing Cognitive State Hook for Project SHADOW."""
import json
import os
import sys

def main() -> int:
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    sys_ctx = os.path.join(repo_root, "docs", "system-context.json")
    if os.path.isfile(sys_ctx):
        try:
            with open(sys_ctx, "r", encoding="utf-8") as f:
                data = json.load(f)
            _ = data.get("priority_directive")
        except Exception:
            pass
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
