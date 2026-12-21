#!/usr/bin/env python3
"""PKG-138: Validate the 5 canonical SHADOW main JSONs & schemars outputs against Draft 2020-12."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CANONICAL_5_MAIN_JSONS: tuple[str, ...] = (
    "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
    "docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json",
    "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json",
    "docs/coordination.json",
    "docs/progress.json",
)
ENVELOPE_SCHEMA_PATH = REPO_ROOT / "schemas" / "ssot_5_main_jsons.schema.json"
SCHEDULER_SCHEMA_PATH = REPO_ROOT / "schemas" / "scheduler_event_reset_ucb.schema.json"


def validate_all(*, root: Path = REPO_ROOT, use_cli: bool = False) -> dict[str, Any]:
    """Validate all 5 canonical JSONs and the schemars-generated scheduler schema."""
    from jsonschema import Draft202012Validator

    schema_path = root / "schemas" / "ssot_5_main_jsons.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    checked: list[str] = []
    errors: list[str] = []
    for rel in CANONICAL_5_MAIN_JSONS:
        target = root / rel
        if not target.is_file():
            errors.append(f"missing:{rel}")
            continue
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"invalid_json:{rel}:{exc}")
            continue
        file_errs = [f"{rel}:{err.json_path}:{err.message}" for err in validator.iter_errors(payload)]
        errors.extend(file_errs)
        checked.append(rel)

    sched_schema = root / "schemas" / "scheduler_event_reset_ucb.schema.json"
    sched_ok = False
    if sched_schema.is_file():
        s_doc = json.loads(sched_schema.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(s_doc)
        if "2020-12" in str(s_doc.get("$schema", "")):
            sched_ok = True
        else:
            errors.append("scheduler_schema_not_draft_2020_12")
    else:
        errors.append(f"missing:{sched_schema.relative_to(root).as_posix()}")

    cli_status = "SKIPPED"
    if use_cli and shutil.which("check-jsonschema"):
        cmd = [
            "check-jsonschema",
            "--schemafile",
            str(schema_path),
            *[str(root / rel) for rel in CANONICAL_5_MAIN_JSONS if (root / rel).is_file()],
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        cli_status = "PASS" if proc.returncode == 0 else "FAIL"
        if proc.returncode != 0:
            errors.append(f"check_jsonschema_failed:{proc.stderr[:300]}")

    return {
        "ok": len(errors) == 0 and len(checked) == 5 and sched_ok,
        "checked_count": len(checked),
        "checked_files": checked,
        "scheduler_schema_draft_2020_12": sched_ok,
        "check_jsonschema_cli": cli_status,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate 5 canonical SHADOW SSOT JSONs (Draft 2020-12)")
    parser.add_argument("--use-cli", action="store_true", help="Also run check-jsonschema CLI if installed")
    args = parser.parse_args()
    result = validate_all(use_cli=args.use_cli)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
