"""Independent M-24 documentation and merge contract checks."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _m24_section(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    assert "M-24" in text, f"M-24 missing in {path}"
    # PKG171 reanchor: bound the extraction to the actual M-24 subsection
    # (first heading mentioning M-24 up to the next heading of the same or a
    # higher level). The previous first-index-to-EOF span silently swallowed
    # every later additive chapter; the T8 SSOT appendices legitimately carry
    # dated historical IPs that are not part of the current M-24 view.
    lines = text.splitlines()
    start = next(
        i for i, line in enumerate(lines)
        if "M-24" in line and line.lstrip().startswith("#")
    )
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    end = len(lines)
    for j in range(start + 1, len(lines)):
        stripped = lines[j].lstrip()
        if stripped.startswith("#"):
            if len(stripped) - len(stripped.lstrip("#")) <= level:
                end = j
                break
    return "\n".join(lines[start:end])


def test_master_and_plan_have_current_m24_and_no_merge_markers():
    for relative, marker in (
        ("docs/00-MASTER-ARCHITECTURE-PLAN.md", "62.1"),
        ("implementation_plan.md", "56.2"),
    ):
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert marker in text
        assert "M-24" in text
        assert not re.search(r"^<{7}\s*$", text, flags=re.MULTILINE)
        assert not re.search(r"^={7}\s*$", text, flags=re.MULTILINE)
        assert not re.search(r"^>{7}\s*$", text, flags=re.MULTILINE)
        section = _m24_section(ROOT / relative)
        for token in (
            "CFG_NEXT",
            "DATA_DEP",
            "TAINT",
            "UPGRADED_FROM",
            "W1..W10",
            "W11 OFFEN",
            "Certora-CVLM",
            "Python writer -> Rust reader",
            "Rust writer -> Python reader",
            ">99% nur Szenario/OFFEN",
            "Sophia",
            "Cognee",
            "Helix",
            "PUMA",
            "Graphnosis",
            "Neo4j",
            "CUDA 13.2",
            "ipc_movy_control",
            "leontief_ucb1_assignment",
            "ipc_framework_observations",
            "PARALLAX",
            "9002",
            "9006",
            "Copula",
            "HackenProof",
            "Testnet",
        ):
            assert token in section, f"{token} missing in {relative} M-24"
        assert "OFFEN" in section.upper(), f"open evidence must be explicit in {relative}"
        for legacy_ip in ("192.168.178.41", "20.91.202.61", "48.217.232.252"):
            assert legacy_ip not in section, f"legacy IP in current M-24: {legacy_ip}"


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        assert key not in result, f"duplicate JSON key: {key}"
        result[key] = value
    return result


def test_merge_json_documents_are_valid_and_pkg157_preserved():
    for relative in (
        "docs/00-MASTER-INDEX.json",
        "docs/coordination.json",
        "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
        "docs/progress.json",
    ):
        payload = json.loads(
            (ROOT / relative).read_text(encoding="utf-8"), object_pairs_hook=_unique_object
        )
        assert payload
        assert "pkg157" in json.dumps(payload, ensure_ascii=False).lower()
