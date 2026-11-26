"""Synthetic CLI regression: numeric digest metadata must fail closed without traceback."""

import json
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reports" / "check_bq_export_subset.py"


def test_numeric_64_digit_sha256_is_rejected_by_cli(tmp_path: Path) -> None:
    folder = tmp_path / "bigquery"
    folder.mkdir()
    payload = b"[]"
    (folder / "fixture.json").write_bytes(payload)
    # JSON number, not string: exactly 64 valid hexadecimal digits if coerced to str.
    numeric_digest = int("1" * 64)
    assert len(str(numeric_digest)) == 64
    manifest = {"bigquery": {"fixture.table": {
        "file": "fixture.json", "bytes": len(payload), "rows_exported": 0,
        "sha256": numeric_digest,
    }}}
    (tmp_path / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path), "--receipt", "--check-rows"],
        capture_output=True, text=True, timeout=15, check=False,
    )
    assert result.returncode == 2, result.stderr
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
