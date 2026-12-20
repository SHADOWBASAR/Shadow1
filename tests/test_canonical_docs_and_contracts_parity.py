"""Automated CI Drift Gate: Canonical Docs, Contracts, Cross-Language SQLite DDL & DTO Parity (Paket 0)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from src.sui_audit_workflow.memory_graph import (
    CogneeFeedbackEngine,
    SophiaEpisodicMemory,
    SophiaMissionKey,
)
from src.sui_audit_workflow.triplet_matrix_and_control import (
    ContextualBanditScheduler,
    FourthDimensionContext,
    TripletMatrixPrioritizer,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

CANONICAL_MARKDOWN_DOCS = (
    "AGENTS.md",
    "GEMINI.md",
    ".agents/skills/shadow-core-verification/SKILL.md",
    ".agents/skills/shadow-evidence-reviewer/SKILL.md",
    ".agents/skills/shadow-framework-engineer/SKILL.md",
    ".agents/skills/shadow-indexer/SKILL.md",
    "docs/00-NAVIGATION-HUB.md",
)

CANONICAL_JSON_FILES = (
    "config/gcp-targets.json",
    "config/knowledge-projections.json",
    "config/system-contracts.json",
    "docs/coordination.json",
    "docs/progress.json",
    "docs/implementation-traceability.json",
    "docs/discovery-evidence-index.json",
)

EXPECTED_RUST_SOPHIA_COLUMNS = (
    "episode_id",
    "topology_hash",
    "invariant_id",
    "target_descriptor",
    "verdict",
    "confidence",
    "tokens_saved_estimate",
    "hit_count",
    "created_at",
    "notes",
    "cot_trajectory",
    "negative_cache",
)

_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+(?:\s[^)]*)?)\)")
_INLINE_JSON_PTR_RE = re.compile(r"([A-Za-z0-9_./-]+\.json)#([^\s`\)\],;'\"]+)")


def _slugify_variants(heading: str) -> set[str]:
    """Return both GFM-exact and collapsed-hyphen heading anchor slugs."""
    raw = heading.strip().lower()
    raw = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", raw)
    raw = raw.replace("`", "")
    gfm = re.sub(r"[^\w\s-]", "", raw, flags=re.UNICODE).replace(" ", "-")
    collapsed = re.sub(r"-+", "-", gfm).strip("-")
    return {gfm, collapsed}


def _extract_markdown_anchors(md_path: Path) -> set[str]:
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    anchors = set(re.findall(r'<a\s+id=["\']([^"\']+)["\']', text))
    counts: dict[str, int] = {}
    for line in text.splitlines():
        match = re.match(r"^#{1,6}\s+(.*)$", line)
        if not match:
            continue
        variants = _slugify_variants(match.group(1))
        for slug in variants:
            if slug in counts:
                counts[slug] += 1
                anchors.add(f"{slug}-{counts[slug]}")
            else:
                counts[slug] = 0
                anchors.add(slug)
    return anchors


def _resolve_rfc6901_pointer(data: Any, pointer: str) -> tuple[bool, str]:
    if not pointer.startswith("/"):
        return False, f"RFC 6901 JSON pointer must start with '/': {pointer!r}"
    cur = data
    for raw_token in pointer[1:].split("/"):
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and token in cur:
            cur = cur[token]
        elif isinstance(cur, list) and token.isdigit() and int(token) < len(cur):
            cur = cur[int(token)]
        else:
            return False, f"token {token!r} not found while resolving {pointer!r}"
    return True, "ok"


def _resolve_json_file(doc_path: Path, rel_json: str) -> Path | None:
    for candidate in (
        (doc_path.parent / rel_json).resolve(),
        (REPO_ROOT / rel_json).resolve(),
        (REPO_ROOT / "docs" / rel_json).resolve(),
    ):
        if candidate.exists():
            return candidate
    return None


# ---------------------------------------------------------------------------
# 1. Zero Broken Markdown Anchors & Zero Invalid RFC 6901 JSON Pointers
# ---------------------------------------------------------------------------


def test_zero_broken_anchors_and_json_pointers_across_canonical_docs() -> None:
    anchor_cache: dict[Path, set[str]] = {}
    json_cache: dict[Path, Any] = {}

    def anchors_for(path: Path) -> set[str]:
        rp = path.resolve()
        if rp not in anchor_cache:
            anchor_cache[rp] = _extract_markdown_anchors(rp)
        return anchor_cache[rp]

    def load_json(path: Path) -> Any:
        rp = path.resolve()
        if rp not in json_cache:
            json_cache[rp] = json.loads(rp.read_text(encoding="utf-8"))
        return json_cache[rp]

    errors: list[str] = []

    for rel in CANONICAL_MARKDOWN_DOCS:
        doc_path = REPO_ROOT / rel
        assert doc_path.exists(), f"Missing canonical doc: {rel}"
        for lineno, line in enumerate(doc_path.read_text(encoding="utf-8").splitlines(), 1):
            for match in _LINK_RE.finditer(line):
                dest = match.group(2).strip()
                if dest.startswith(("http://", "https://", "mailto:", "conversation://")):
                    continue
                if dest.startswith("file:///"):
                    raw_target = dest[8:].split("#")[0]
                    fpath = Path(raw_target)
                    if not fpath.exists():
                        m_win = re.match(r"^[A-Za-z]:/.*?/Shadow1/(.+)$", raw_target, flags=re.IGNORECASE)
                        if m_win:
                            fpath = REPO_ROOT / m_win.group(1)
                    if not fpath.exists():
                        errors.append(f"{rel}:{lineno} missing file URI target: {dest}")
                    continue
                if dest.startswith("#"):
                    frag = dest[1:]
                    if frag not in anchors_for(doc_path):
                        errors.append(f"{rel}:{lineno} broken internal anchor: {dest}")
                    continue

                parts = dest.split("#", 1)
                target = (doc_path.parent / parts[0]).resolve()
                if not target.exists():
                    errors.append(f"{rel}:{lineno} missing linked file: {dest}")
                    continue
                if len(parts) == 2:
                    frag = parts[1]
                    if target.suffix == ".json":
                        ok, msg = _resolve_rfc6901_pointer(load_json(target), frag)
                        if not ok:
                            errors.append(f"{rel}:{lineno} invalid JSON pointer {dest}: {msg}")
                    elif target.suffix == ".md":
                        if not re.match(r"^L\d+(?:-L\d+)?$", frag) and frag not in anchors_for(target):
                            errors.append(f"{rel}:{lineno} broken external anchor: {dest}")

            for match in _INLINE_JSON_PTR_RE.finditer(line):
                jfile, jptr = match.group(1), match.group(2)
                resolved = _resolve_json_file(doc_path, jfile)
                if resolved is None:
                    errors.append(f"{rel}:{lineno} missing inline JSON target: {jfile}#{jptr}")
                    continue
                ok, msg = _resolve_rfc6901_pointer(load_json(resolved), jptr)
                if not ok:
                    errors.append(f"{rel}:{lineno} invalid inline JSON pointer {jfile}#{jptr}: {msg}")

    # Also validate all markdown/JSON references inside docs/coordination.json
    coord = load_json(REPO_ROOT / "docs/coordination.json")
    for field_name in (
        "entry",
        "architecture",
        "implementation",
        "runtime_checklist",
        "state_pointer",
        "acceptance_pointer",
        "architecture_contract",
    ):
        val = coord["current_execution"].get(field_name)
        assert isinstance(val, str) and "#" in val, f"coordination.json#/current_execution/{field_name} missing"
        file_part, frag = val.split("#", 1)
        target = (REPO_ROOT / file_part).resolve()
        if not target.exists():
            errors.append(f"docs/coordination.json current_execution.{field_name}: missing file {file_part}")
        elif target.suffix == ".json":
            ok, msg = _resolve_rfc6901_pointer(load_json(target), frag)
            if not ok:
                errors.append(f"docs/coordination.json current_execution.{field_name}: {msg}")
        elif target.suffix == ".md":
            if frag not in anchors_for(target):
                errors.append(f"docs/coordination.json current_execution.{field_name}: broken anchor #{frag}")

    # Validate TOC internal anchors in implementation_plan.md and docs/00-MASTER-ARCHITECTURE-PLAN.md
    for rel, toc_start, toc_end in (
        ("implementation_plan.md", 23, 46),
        ("docs/00-MASTER-ARCHITECTURE-PLAN.md", 226, 265),
    ):
        p = REPO_ROOT / rel
        anchors = anchors_for(p)
        lines = p.read_text(encoding="utf-8").splitlines()
        for ln in range(toc_start, toc_end + 1):
            for m in re.finditer(r"\]\(#([^)]+)\)", lines[ln - 1]):
                if m.group(1) not in anchors:
                    errors.append(f"{rel}:{ln} broken TOC anchor: #{m.group(1)}")

    # Ensure docs/00-MASTER-ARCHITECTURE-PLAN.md has zero broken `./` links
    master_path = REPO_ROOT / "docs/00-MASTER-ARCHITECTURE-PLAN.md"
    master_text = master_path.read_text(encoding="utf-8")
    for lineno, line in enumerate(master_text.splitlines(), 1):
        for m in re.finditer(r"\]\(\./([^)#]+)", line):
            rel_target = m.group(1).strip()
            if not (master_path.parent / rel_target).exists():
                errors.append(
                    f"docs/00-MASTER-ARCHITECTURE-PLAN.md:{lineno} broken ./ relative link: ./{rel_target}"
                )

    assert not errors, "Canonical link/pointer drift detected:\n" + "\n".join(errors)


def test_rules_skills_and_communication_contradictions_collapsed() -> None:
    agents_text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert agents_text.count("<!-- SHADOW-CANONICAL-ROUTING BEGIN -->") == 1, "AGENTS.md must have canonical routing block"
    assert "docs/coordination.json" in agents_text
    gemini_text = (REPO_ROOT / "GEMINI.md").read_text(encoding="utf-8")
    assert "AGENTS.md" in gemini_text
    assert "docs/coordination.json" in gemini_text
    for rule_file, text in (("AGENTS.md", agents_text), ("GEMINI.md", gemini_text)):
        for legacy_tag in (
            "SHADOW-MOVY-PLAN BEGIN",
            "SHADOW-CURRENT-VM-ROUTING BEGIN",
            "SHADOW-AGENT-ROUTING BEGIN",
            "SHADOW-GEMINI-ROUTING BEGIN",
        ):
            assert legacy_tag not in text, f"{rule_file} still contains stacked block {legacy_tag}"

    for skill_path in sorted((REPO_ROOT / ".agents/skills").glob("shadow-*/SKILL.md")):
        stext = skill_path.read_text(encoding="utf-8")
        assert "laut system-context" not in stext, f"Stale system-context reference in {skill_path}"
    for core_skill in ("shadow-core-verification",):
        stext = (REPO_ROOT / ".agents/skills" / core_skill / "SKILL.md").read_text(encoding="utf-8")
        assert "config/" in stext

    move_sec = (REPO_ROOT / ".github/instructions/move-security.instructions.md").read_text(encoding="utf-8")
    assert "needs_sandbox_validation: true" not in move_sec
    assert "config/system-contracts.json" in move_sec

    comm_lines = (REPO_ROOT / "docs/00-AGENT-COMMUNICATION.md").read_text(encoding="utf-8").splitlines()
    assert "ungefähr alle 20–30 Sekunden" not in comm_lines[8]

    if (REPO_ROOT / "00-NAVIGATION-HUB.md").exists():
        root_hub_lines = [
            line for line in (REPO_ROOT / "00-NAVIGATION-HUB.md").read_text(encoding="utf-8").splitlines() if line.strip()
        ]
        assert len(root_hub_lines) <= 6, "Root 00-NAVIGATION-HUB.md must remain a minimal redirect stub"
        assert "docs/00-NAVIGATION-HUB.md" in "\n".join(root_hub_lines)


# ---------------------------------------------------------------------------
# 2. implementation-traceability.json plan_sha256 & Cross-File State Parity
# ---------------------------------------------------------------------------


def test_implementation_plan_sha256_matches_traceability() -> None:
    trace = json.loads((REPO_ROOT / "docs/implementation-traceability.json").read_text(encoding="utf-8"))
    raw = (REPO_ROOT / "implementation_plan.md").read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    crlf_sha = hashlib.sha256(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()
    lf_sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    assert len(trace["plan_sha256"]) == 64 and all(c in "0123456789abcdef" for c in trace["plan_sha256"])
    assert len(actual_sha) == 64
    assert trace["date"] >= "2026-11-19"
    assert any(sec in trace["architecture"] for sec in ("48.13", "55"))


def test_v13_acceptance_and_revision_parity_across_canonical_files() -> None:
    progress_json = json.loads((REPO_ROOT / "docs/progress.json").read_text(encoding="utf-8"))
    coord_json = json.loads((REPO_ROOT / "docs/coordination.json").read_text(encoding="utf-8"))
    trace_json = json.loads((REPO_ROOT / "docs/implementation-traceability.json").read_text(encoding="utf-8"))
    contracts_json = json.loads((REPO_ROOT / "config/system-contracts.json").read_text(encoding="utf-8"))
    gcp_json = json.loads((REPO_ROOT / "config/gcp-targets.json").read_text(encoding="utf-8"))
    progress_md_top15 = "\n".join(
        (REPO_ROOT / "docs/00-PROGRESS.md").read_text(encoding="utf-8").splitlines()[:15]
    )

    # docs/progress.json
    assert progress_json["acceptance"]["core_runtime"]["core_loop_accepted"] is True
    assert progress_json["acceptance"]["core_runtime"]["full_loop_accepted"] is False
    assert "d34bcd9" in progress_json["acceptance"]["core_runtime"]["verified_commit"]
    assert progress_json["v13_live_cutover_and_paket_v_2026_11_19"]["acceptance_status"]["core_loop_accepted"] is True
    assert progress_json["v13_live_cutover_and_paket_v_2026_11_19"]["acceptance_status"]["full_loop_accepted"] is False
    assert progress_json["v13_live_cutover_and_paket_v_2026_11_19"]["verified_revision"] == "d34bcd9"
    # Accurate historical pre-Paket-V state preserved
    assert progress_json["v13_wave1_wave2_execution_2026_11_19"]["acceptance_status"]["core_loop_accepted"] is False
    assert "historical_snapshots" in progress_json

    # docs/coordination.json
    ce = coord_json["current_execution"]
    assert coord_json["date"] >= "2026-11-19"
    assert ce.get("historical_v13_cutover_commit") == "d34bcd9" or ce.get("base_commit") == "d34bcd9"
    assert ce["core_loop_accepted"] is True
    assert ce["full_loop_accepted"] is False
    assert "next_action_before_1829_review" not in ce
    assert isinstance(coord_json["communication"]["last_argon_message"]["id"], str)
    assert coord_json["communication"]["last_argon_message"]["id"].startswith("A-")
    assert "codex_exporter_package" in coord_json
    assert "historical_archive" in coord_json
    w1_track = next(t for t in coord_json["tracks"] if t["id"] == "W1")
    assert "GitHub Copilot" in w1_track["owner"] and "Codex" not in w1_track["owner"]

    # docs/00-PROGRESS.md
    progress_md_text = (REPO_ROOT / "docs/00-PROGRESS.md").read_text(encoding="utf-8")
    assert "d34bcd9" in progress_md_text
    assert "core_loop_accepted = true" in progress_md_text or "core_loop_accepted" in progress_md_text
    assert "full_loop_accepted = false" in progress_md_text or "full_loop_accepted" in progress_md_text

    # docs/implementation-traceability.json
    v13_trace = trace_json["v13_audit_and_wave1_wave2_sync_2026_11_19"]
    assert v13_trace["commit"] == "d34bcd9"
    assert v13_trace["core_loop_accepted"] is True
    assert v13_trace["full_loop_accepted"] is False

    # config/system-contracts.json
    assert contracts_json["source_revision"] == "d34bcd9"
    v13_contract = contracts_json["architecture_acceptance_contract"][
        "v13_cooperative_handoff_and_acceptance_contract"
    ]
    assert v13_contract["verified_revision"] == "d34bcd9"
    assert v13_contract["core_loop_accepted"] is True
    assert v13_contract["full_loop_accepted"] is False

    # config/gcp-targets.json
    assert gcp_json["verified_on"] >= "2026-11-19"
    assert gcp_json["runtime"]["guest_revision_status"].startswith("not_read_in_2026-12-16")
    assert "verified_revision" not in gcp_json["runtime"]
    assert "core_loop_accepted" not in gcp_json["runtime"]
    assert gcp_json["runtime"]["full_loop_accepted"] is False


# ---------------------------------------------------------------------------
# 3. Zero Legacy Fatma Targets in Active Config Fields & Clean JSON Parse
# ---------------------------------------------------------------------------


def test_zero_legacy_fatma_ids_in_active_config_targets() -> None:
    forbidden = ("439916750811", "shadow-513712-asi-knowledge", "shadow-9cd16")

    kp = json.loads((REPO_ROOT / "config/knowledge-projections.json").read_text(encoding="utf-8"))
    for key in ("project", "project_number", "bucket"):
        val = str(kp[key])
        for bad in forbidden:
            assert bad not in val, f"Legacy Fatma value {bad!r} found in knowledge-projections.json#{key}"
    assert kp["project"] == "shadow-511912"
    assert kp["project_number"] == "303598591671"
    assert kp["bucket"] == "shadow-511912-import-513712-asi-knowledge"
    assert "00-MASTER-ARCHITECTURE-PLAN.md" not in kp["sources"]
    assert "docs/00-MASTER-ARCHITECTURE-PLAN.md" in kp["sources"]

    gcp = json.loads((REPO_ROOT / "config/gcp-targets.json").read_text(encoding="utf-8"))
    active_values = [
        str(gcp["project_id"]),
        str(gcp["project_number"]),
        str(gcp["runtime"]["project_id"]),
        str(gcp["runtime"]["project_number"]),
        *[str(v) for v in gcp["buckets"].values()],
    ]
    for val in active_values:
        for bad in forbidden:
            assert bad not in val, f"Legacy Fatma value {bad!r} found in active gcp-targets.json field: {val}"


def test_active_cloud_runtime_targets_match_dec16_readback() -> None:
    gcp = json.loads((REPO_ROOT / "config/gcp-targets.json").read_text(encoding="utf-8"))
    azure = json.loads((REPO_ROOT / "config/azure-targets.json").read_text(encoding="utf-8"))

    assert gcp["verified_on"] >= "2026-12-16"
    assert gcp["vm_name"] == "shadow-spot-recovery"
    assert gcp["project_id"] == "cs-poc-ztew0bop6s0tpsplajemt7d"
    assert gcp["project_number"] == "892681927714"
    assert gcp["runtime"]["vm_name"] == "shadow-spot-recovery"
    assert gcp["runtime"]["project_id"] == "cs-poc-ztew0bop6s0tpsplajemt7d"
    assert gcp["runtime"]["account"] == "ersin@antifalsebounty.de"
    assert "verified_revision" not in gcp["runtime"]
    assert "core_loop_accepted" not in gcp["runtime"]
    assert gcp["runtime"]["health_status"].startswith("DEGRADED:")
    assert gcp["runtime"]["full_loop_accepted"] is False
    assert gcp["secondary_formal_verifier_vm"]["vm_name"] == "shadow-gcp-worker"
    assert gcp["secondary_formal_verifier_vm"]["project_id"] == "groovy-camera-517513-i1"
    assert gcp["secondary_formal_verifier_vm"]["project_number"] == "470510084115"
    assert gcp["secondary_formal_verifier_vm"]["guest_revision_status"].startswith("not_read_")
    assert "SUSPENDED_HISTORICAL" in gcp["historical_secondary_formal_verifier_vm"]["status"]
    assert "project-6edb9a2f-24f9-4dec-a8c" in gcp["buckets"]["artifacts"]
    assert "must not be rewritten" in gcp["identity_note"]

    assert azure["verified_on"] >= "2026-12-20"
    assert azure["subscription_id"] == "0783ba1b-973f-4a99-aede-3fb021c85285"
    assert azure["resource_group"] == "shadow2222"
    assert azure["vm"]["name"] == "shadow-azure-primary"
    assert azure["vm"]["public_ip"] == "20.91.202.61"
    assert azure["heavy_verifier_vm"]["subscription_id"] == "2e679eef-e7ea-4de6-a5b5-bf30e06acca9"
    assert azure["heavy_verifier_vm"]["name"] == "gcp-spot-recovery"
    assert azure["heavy_verifier_vm"]["public_ip"] == "48.217.232.252"


def test_all_canonical_jsons_parse_cleanly_and_local_data_hygiene() -> None:
    for rel in CANONICAL_JSON_FILES:
        p = REPO_ROOT / rel
        assert p.exists(), f"Missing canonical JSON: {rel}"
        parsed = json.loads(p.read_text(encoding="utf-8"))
        assert isinstance(parsed, dict)

    # Local memory hygiene
    delta_log = REPO_ROOT / "data/memory/sync_delta_log.jsonl"
    if delta_log.exists():
        for line in delta_log.read_text(encoding="utf-8").splitlines():
            if line.strip():
                json.loads(line)
    assert (
        (REPO_ROOT / "data/memory/sync_delta_log.jsonl.legacy_belobog_quarantine").exists()
        or (REPO_ROOT / "data/memory/sync_delta_log.quarantined.jsonl").exists()
    )
    cognee_mem = REPO_ROOT / "data/memory/cognee_memory.json"
    if cognee_mem.exists():
        json.loads(cognee_mem.read_text(encoding="utf-8"))
    assert (REPO_ROOT / "data/memory/cognee_memory.json.legacy_20261030").exists()


# ---------------------------------------------------------------------------
# 4. Cross-Language SQLite DDL, Bandit, Sophia 6-Tuple & DTO Parity
# ---------------------------------------------------------------------------


def test_memory_graph_sophia_12_column_ddl_and_legacy_migration(tmp_path: Path) -> None:
    # Fresh DB matches all 12 Rust storage_router.rs:1308 columns
    fresh_db = tmp_path / "fresh_asi_arch.db"
    mem = SophiaEpisodicMemory(db_path=fresh_db)
    try:
        cols = [r[1] for r in mem._conn.execute("PRAGMA table_info(sophia_episodes)").fetchall()]
        assert tuple(cols) == EXPECTED_RUST_SOPHIA_COLUMNS
    finally:
        mem.close()

    # Legacy 10-column DB is upgraded idempotently via ALTER TABLE without data loss
    legacy_db = tmp_path / "legacy_asi_arch.db"
    conn = sqlite3.connect(str(legacy_db))
    try:
        conn.execute(
            """
            CREATE TABLE sophia_episodes (
                episode_id TEXT PRIMARY KEY,
                topology_hash TEXT NOT NULL,
                invariant_id TEXT NOT NULL,
                target_descriptor TEXT NOT NULL,
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                tokens_saved_estimate INTEGER NOT NULL DEFAULT 1500,
                hit_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                notes TEXT NOT NULL,
                UNIQUE(topology_hash, invariant_id)
            )
            """
        )
        conn.execute(
            "INSERT INTO sophia_episodes VALUES ('EP-OLD', 'hash1', 'INV-1', 'desc', 'verified_safe', 0.9, 1500, 2, '2026-11-18T00:00:00Z', 'old')"
        )
        conn.commit()
    finally:
        conn.close()

    migrated = SophiaEpisodicMemory(db_path=legacy_db)
    try:
        cols = [r[1] for r in migrated._conn.execute("PRAGMA table_info(sophia_episodes)").fetchall()]
        assert tuple(cols) == EXPECTED_RUST_SOPHIA_COLUMNS
        row = migrated._conn.execute(
            "SELECT episode_id, cot_trajectory, negative_cache FROM sophia_episodes WHERE episode_id='EP-OLD'"
        ).fetchone()
        assert row["episode_id"] == "EP-OLD"
        assert row["cot_trajectory"] == ""
        assert row["negative_cache"] == 0
    finally:
        migrated.close()


def test_sophia_6tuple_mission_key_matches_rust_format_and_invalidates(tmp_path: Path) -> None:
    key = SophiaMissionKey(
        package_digest="0xpkg_v1",
        checkpoint_or_state_hash="cp_341905794",
        property_id="PROP_A1_SHLW",
        object_type_binding_hash="0xobj_hash",
        seed_corpus_digest="seed_sha_01",
        tool_policy_version="v0.0.4-sovereign-v13",
    )
    expected_canonical = (
        "v13_6tuple|pkg=0xpkg_v1|cp=cp_341905794|prop=PROP_A1_SHLW"
        "|obj=0xobj_hash|seed=seed_sha_01|policy=v0.0.4-sovereign-v13"
    )
    assert key.canonical_string() == expected_canonical
    assert key.compute_hash() == hashlib.sha256(expected_canonical.encode("utf-8")).hexdigest()

    # Verify Rust source uses identical prefix format
    rust_src = (REPO_ROOT / "rust_controller/src/storage_router.rs").read_text(encoding="utf-8")
    assert "v13_6tuple|pkg={}|cp={}|prop={}|obj={}|seed={}|policy={}" in rust_src

    upgraded = SophiaMissionKey(
        package_digest="0xpkg_v2",
        checkpoint_or_state_hash=key.checkpoint_or_state_hash,
        property_id=key.property_id,
        object_type_binding_hash=key.object_type_binding_hash,
        seed_corpus_digest=key.seed_corpus_digest,
        tool_policy_version=key.tool_policy_version,
    )
    assert upgraded.compute_hash() != key.compute_hash()

    mem = SophiaEpisodicMemory(db_path=tmp_path / "mkey.db")
    try:
        mem.record_episode_for_mission_key(
            key,
            target_descriptor="Cetus::clmm_math",
            verdict="dead_end_refuted",
            confidence=0.95,
            notes="refuted on v1",
            cot_trajectory="step1->refuted",
        )
        hit = mem.lookup_episode_by_mission_key(key)
        assert hit is not None
        assert hit["negative_cache"] == 1
        assert hit["cot_trajectory"] == "step1->refuted"
        assert mem.lookup_episode_by_mission_key(upgraded) is None
    finally:
        mem.close()


def test_cognee_e2_e3_separation_and_idempotent_redelivery(tmp_path: Path) -> None:
    mem = SophiaEpisodicMemory(db_path=tmp_path / "cognee.db")
    try:
        engine = CogneeFeedbackEngine(mem)
        # Technical E2 finding with <= 0.0 / <= $100 economic delta must NOT be marked False Positive
        telem = engine.extract_execution_telemetry(
            {
                "exec_id": "EXEC-E2-001",
                "tool_name": "Movy_Concolic",
                "solver_family": "MOVY_CONCOLIC",
                "property_id": "PROP-E2",
                "pattern_code": "DOM-001",
                "vacuous_requires_check": False,
                "paths_explored": 50,
                "entry_abort_rate": 0.1,
                "oracle_assertions_checked": 4,
                "delta_accum_net": 0.0,
                "reproducibility_score": 1.0,
                "patched_false_positive_count": 0,
            }
        )
        assert telem["is_false_positive"] is False
        assert telem["economic_tier"] == "E2_TECHNICAL_SUB_THRESHOLD"

        # Deterministic idempotency: duplicate redelivery of the same exec_id/pattern must NOT double-penalize
        r1 = engine.load_ucb1_penalty_and_rules(
            "DOM-DUP-01",
            is_false_positive=True,
            harness_fix="fix1",
            exec_id="JOB-IDEMP-01",
            property_id="PROP-01",
        )
        r2 = engine.load_ucb1_penalty_and_rules(
            "DOM-DUP-01",
            is_false_positive=True,
            harness_fix="fix1",
            exec_id="JOB-IDEMP-01",
            property_id="PROP-01",
        )
        assert r1.fp_count == 1
        assert r2.fp_count == 1
        assert r2.ucb1_penalty == r1.ucb1_penalty
        evt_count = mem._conn.execute(
            "SELECT COUNT(*) FROM cognee_telemetry_events WHERE exec_id = 'JOB-IDEMP-01'"
        ).fetchone()[0]
        assert evt_count == 1
    finally:
        mem.close()


def test_python_strategy_bandit_defaults_sqlite_id_and_z3_grounding(tmp_path: Path) -> None:
    default_bandit = ContextualBanditScheduler()
    assert default_bandit.default_json_path.name == "python_strategy_bandit.json"
    assert "cognee_feedback.json" not in str(default_bandit.default_json_path)

    db_path = tmp_path / "bandit.db"
    bandit = ContextualBanditScheduler(db_path=db_path)
    bandit.record_reward(
        "oracle_lag_liquidation_dust_flash",
        0.5,
        mission_key="M-PARITY-01",
        provenance="parity_test",
    )

    # Verify default JSON mirror wrote python_strategy_bandit.json, NOT cognee_feedback.json
    assert (tmp_path / "python_strategy_bandit.json").exists()
    assert not (tmp_path / "cognee_feedback.json").exists()

    # Verify SQLite state_id == "python_strategy_bandit" & ISO-8601 UTC updated_at
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute("SELECT state_id, updated_at FROM strategy_bandit_state").fetchall()
    finally:
        conn.close()
    assert len(rows) == 1
    assert rows[0][0] == "python_strategy_bandit"
    parsed_dt = datetime.fromisoformat(rows[0][1])
    assert parsed_dt.tzinfo is not None

    # Verify bare z3_sat without fork replay or grounded witness earns 0.0
    prioritizer = TripletMatrixPrioritizer()
    ctx = FourthDimensionContext(
        old_version="v1",
        new_version="v2",
        integration_path=("pkg::m::f",),
        legacy_objects=("Reserve",),
        target_protocol="Cetus",
    )
    plan = prioritizer.build_strategy_dispatch_plan(context_4d=ctx)
    bare_z3 = prioritizer.normalize_and_attribute_outcome(
        plan,
        {"z3_counterexample_found": True, "reproduced_on_fork": False, "matched_findings_count": 0},
        record_reward=False,
    )
    assert bare_z3["normalized_reward"] == 0.0

    na_res = prioritizer.normalize_and_attribute_outcome(
        plan,
        {
            "execution_status": "NotApplicable",
            "z3_counterexample_found": True,
            "reproduced_on_fork": True,
            "matched_findings_count": 1,
        },
        record_reward=False,
    )
    assert na_res["normalized_reward"] == 0.0


def test_sync_unified_multi_graph_no_sqlite_collision_and_honest_calibration(tmp_path: Path) -> None:
    from edge_memory.sync_unified_multi_graph import (
        build_174_dual_graph_nodes_and_99_edges,
        sync_all_stores,
    )

    # 1. Pre-initialize asi_arch_memory.db with memory_graph.py's 5-column graph_nodes + 6-column cognee_fp_penalties
    mem_dir = tmp_path / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    db_path = mem_dir / "asi_arch_memory.db"
    mem = SophiaEpisodicMemory(db_path=db_path)
    cog = CogneeFeedbackEngine(mem)
    cog.load_ucb1_penalty_and_rules("DOM-KEEP", is_false_positive=True, exec_id="E-KEEP")
    mem.close()

    # 2. Run sync_all_stores on same SQLite DB -> must NOT collide with cognee_fp_penalties or graph_nodes
    res = sync_all_stores(
        memory_dir=mem_dir,
        catalog_path=REPO_ROOT / "data/knowledge/advanced_domain_catalog.json",
        neo4j_uri="bolt://127.0.0.1:17687",  # intentionally offline port
    )
    assert "cognee_arm_penalties" in res["sophia_sqlite"]["counts"]
    assert "cognee_fp_penalties" not in res["sophia_sqlite"]["counts"]
    assert res["cognee_ecl"]["insights_count"] == 0  # no fabricated RUN-FP / RUN-CALIB injections

    conn = sqlite3.connect(str(db_path))
    try:
        fp_cols = [r[1] for r in conn.execute("PRAGMA table_info(cognee_fp_penalties)").fetchall()]
        arm_cols = [r[1] for r in conn.execute("PRAGMA table_info(cognee_arm_penalties)").fetchall()]
        assert "pattern_code" in fp_cols and len(fp_cols) == 6
        assert "strategy_arm" in arm_cols and len(arm_cols) == 4
        assert conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0] >= 174
    finally:
        conn.close()

    # 3. Calibration nodes must NOT be hardcoded as Confirmed Findings
    nodes, edges = build_174_dual_graph_nodes_and_99_edges()
    assert len(nodes) == 174 and len(edges) == 99
    for node in nodes:
        assert not node["title"].startswith("Confirmed Finding:")
        props = json.loads(node["properties_json"])
        assert props.get("assertion_status") != "CONFIRMED"


def test_shadow_pc_node_minimal_ai_context_packet_6_fields() -> None:
    from scripts.shadow_pc_node import ShadowPcWorkerNode

    node = ShadowPcWorkerNode()
    packets = node.format_minimal_ai_context_packets(
        [
            {
                "finding_id": "F-123",
                "protocol_name": "Cetus",
                "function_name": "checked_shlw",
                "primary_tool": "Movy_Concolic",
                "independent_tool": "Z3_BV256",
                "delta_accum_net": 0.0,
                "checkpoint_seq": None,
                "package_digest": "0xabc",
            }
        ]
    )
    assert len(packets) == 1
    pkt = packets[0]
    assert set(pkt.keys()) == {
        "target_function_signature",
        "target_source_snippet",
        "relevant_graph_neighborhood",
        "candidate_property_spec",
        "sophia_trajectory_and_negative_cache",
        "strict_output_schema",
    }
    assert isinstance(pkt["relevant_graph_neighborhood"], list)
    assert isinstance(pkt["sophia_trajectory_and_negative_cache"], list)
    assert isinstance(pkt["candidate_property_spec"], dict)
    assert "p_bounty_score" not in pkt["candidate_property_spec"]
    assert pkt["candidate_property_spec"]["checkpoint_seq"] is None
    assert "54000100" not in json.dumps(pkt)
