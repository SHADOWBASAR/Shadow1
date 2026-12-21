from pathlib import Path
import re

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "ops" / "lanpc_graph_mirror_sync.sh"

EXPECTED_FILES = [
    "verified_findings_ledger.jsonl",
    "leontief_atlas_priors.json",
    "dual_graph_state.json",
    "asi_arch_memory.db",
    "helix_graph_vector.sqlite3",
    "graphnosis.gai",
    "move_rules.metta",
    "static_decompile_status.json",
]


def test_script_exists_and_has_shebang() -> None:
    assert SCRIPT_PATH.is_file(), f"Missing script: {SCRIPT_PATH}"
    text = SCRIPT_PATH.read_text(encoding="utf-8")
    assert text.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in text


def test_script_safety_primitives() -> None:
    text = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "flock -n /tmp/shadow_lanpc_sync.lock" in text or (
        'LOCK_FILE="/tmp/shadow_lanpc_sync.lock"' in text and "flock -n" in text
    )
    assert "BatchMode=yes" in text
    assert "ConnectTimeout=" in text
    assert "rsync -az" in text
    assert "20.91.202.61" in text
    assert "48.217.232.252" in text
    assert "MERGE" in text


def test_script_includes_all_mirror_files() -> None:
    text = SCRIPT_PATH.read_text(encoding="utf-8")
    for fname in EXPECTED_FILES:
        assert fname in text, f"Missing expected mirror file in script: {fname}"


def test_script_no_hardcoded_secrets() -> None:
    text = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "BEGIN OPENSSH PRIVATE KEY" not in text
    assert "BEGIN RSA PRIVATE KEY" not in text
    assert not re.search(r'(?i)(password|passwd|secret|api_key)\s*=\s*["\'][^"\']+["\']', text)
