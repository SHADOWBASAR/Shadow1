"""Read-only integrity contract for the pending verifikationswissen store."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data/knowledge_stores/verifikationswissen"


def verify_manifest(store: Path) -> int:
    manifest = json.loads((store / "STORE_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["store_name"] == "verifikationswissen"
    records = manifest["files"]
    assert type(manifest["file_count"]) is int
    assert manifest["file_count"] == len(records) == 12
    assert [row["filename"] for row in records] == sorted(row["filename"] for row in records)
    assert len({row["filename"] for row in records}) == len(records)
    for row in records:
        name = row["filename"]
        assert isinstance(name, str) and name.endswith(".json") and name != "STORE_MANIFEST.json"
        assert Path(name).name == name
        path = store / name
        assert path.is_file() and not path.is_symlink()
        raw = path.read_bytes()
        assert type(row["size_bytes"]) is int and row["size_bytes"] == len(raw)
        assert row["sha256"] == hashlib.sha256(raw).hexdigest()
        record = json.loads(raw)
        assert record["review"]["status"] == "pending"
    return len(records)


def test_all_pending_records_are_hash_bound():
    assert verify_manifest(STORE) == 12


def test_tamper_does_not_claim_verified_copy(tmp_path):
    clone = tmp_path / "verifikationswissen"
    clone.mkdir()
    for file in STORE.glob("*.json"):
        (clone / file.name).write_bytes(file.read_bytes())
    (clone / "accounting-arithmetic.json").write_bytes(b"{}")
    try:
        verify_manifest(clone)
    except (AssertionError, KeyError):
        pass
    else:
        raise AssertionError("tampered store accepted")
