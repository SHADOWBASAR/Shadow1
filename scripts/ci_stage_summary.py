"""Write a local CI artifact containing the results of prerequisite stages."""

import json
import os
from pathlib import Path

STAGE_RESULTS = frozenset(
    {"Succeeded", "SucceededWithIssues", "Failed", "Canceled", "Skipped"}
)


def build_summary(environment: dict[str, str]) -> dict[str, object]:
    required = ("BUILD_ID", "BUILD_COMMIT", "RUST_RESULT", "PYTHON_RESULT", "INFRA_RESULT")
    missing = [key for key in required if not environment.get(key, "").strip()]
    if missing:
        raise ValueError(f"Missing required CI values: {', '.join(missing)}")
    stages = {
        "rust": environment["RUST_RESULT"],
        "python": environment["PYTHON_RESULT"],
        "infra": environment["INFRA_RESULT"],
    }
    for stage, result in stages.items():
        if result not in STAGE_RESULTS:
            raise ValueError(f"Invalid result for {stage}: {result!r}")
    return {
        "build_id": environment["BUILD_ID"],
        "commit": environment["BUILD_COMMIT"],
        "stages": stages,
    }


def main() -> None:
    output = os.environ.get("SUMMARY_PATH", "").strip()
    if not output:
        raise ValueError("Missing required CI value: SUMMARY_PATH")
    summary = build_summary(dict(os.environ))
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Stage summary written to {path}")


if __name__ == "__main__":
    main()
