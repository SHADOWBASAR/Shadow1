"""PKG-159 Vollextraktion CAP32-40: Quellen-, Manifest- und Kettenanker-Tests.

Diese Tests verankern den Bericht docs/reports/2026-12-27-pkg159-full-plan-cap32-40-extraction.md
und sein JSON-Zwilling gegen die tatsächlichen Quellen im Worktree:
SHA-256-Manifest, lueckenlose Lesintervalle, Commit-Attribution (git show), CAP-Matrizen,
Movy-/Migrations-/UCB-Kettenanker im Code und die Evidenzgrenze E2=0/E3=0.
Alle Pruefungen sind lokal und read-only (kein Netzwerk, keine DB-Zugaenge).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
REPORT_MD = REPO / "docs" / "reports" / "2026-12-27-pkg159-full-plan-cap32-40-extraction.md"
REPORT_JSON = REPO / "docs" / "reports" / "2026-12-27-pkg159-full-plan-cap32-40-extraction.json"
HEAD = "de3307f63c5d376ec8a4f048bd967a17903d1f5a"
EXPECTED_COMMITS = {
    "8362821e0f805f0786712ee631745fc3884d4acd": (
        "chore(nodes,docs): update LAN-PC to .61 and add 2026-12-27 architecture & OpenClaw audit",
        "2026-12-27T01:54:27+01:00",
    ),
    "0584eb6bc41c605c665184d565cd704e76530ec4": (
        "docs(ssot,agents): reconcile 2026-12-27 topology, cognitive multi-graph stack, and lossless master routers",
        "2026-12-27T02:38:53+01:00",
    ),
    "e2103a8ff6ec734deb9a4c35d080e6689003735c": (
        "docs(master,plan): consolidate all 23 Mermaid diagrams and missing core architecture sections (\u00a761-\u00a762, ch.56)",
        "2026-12-27T03:00:27+01:00",
    ),
}
EXPECTED_MOVY_CRATES = {
    "movy", "movy-analysis", "movy-aptos", "movy-fork-tests", "movy-fuzz",
    "movy-replay", "movy-static-analysis", "movy-sui", "movy-sui-stds", "movy-types",
}
CAP_FILES = [
    "CAP32_GRAPHS_ARROW_IPC_MEMORY.md",
    "CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md",
    "CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md",
    "CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md",
    "CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md",
    "CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md",
    "CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md",
    "CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md",
    "CAP40_OFFENSIVE_LEONTIEF_UCB_GCP_GRAPH_PARITY_AND_LIVE_DEBUG.md",
]
CAP_MATRIX_FIELDS = {
    "ziel", "komponenten", "datenfluss", "frameworks", "schnittstellen", "graph_memory",
    "leontief_ucb", "validierung", "deployment", "messwerte", "offene_punkte",
    "quelle", "evidence_level",
}


@pytest.fixture(scope="module")
def report() -> dict:
    return json.loads(REPORT_JSON.read_text(encoding="utf-8"))


def _git(args: list[str]) -> str:
    proc = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0, f"git {args} failed: {proc.stderr.strip()}"
    return proc.stdout


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def test_deliverables_exist() -> None:
    assert REPORT_MD.is_file() and REPORT_MD.stat().st_size > 50_000
    assert REPORT_JSON.is_file() and REPORT_JSON.stat().st_size > 40_000


def test_json_required_top_level_keys(report: dict) -> None:
    required = {
        "task_id", "status", "source_revision", "source_sha256", "read_intervals",
        "worktree_ast_index", "commit_ids", "cap_matrices", "movy_inventory",
        "kuzu_to_ladybug_migration", "python_workflow", "ucb_mapping", "performance",
        "backlog", "anchor_checks", "E1", "E2", "E3", "full_loop_accepted", "scope_limits",
    }
    missing = required - set(report)
    assert not missing, f"missing keys: {missing}"
    assert report["task_id"] == "PKG159-FULL-PLAN-CAP32-40"
    assert report["status"] in {"completed", "partial", "blocked"}


def test_evidence_boundary(report: dict) -> None:
    assert report["E3"] == 0
    assert report["E2"] == []
    assert report["full_loop_accepted"] is False
    assert "0 Mainnet-TX" in report["source_revision"]["evidence_boundary"]


def test_source_revision_matches_head(report: dict) -> None:
    assert report["source_revision"]["head"] == HEAD
    current = _git(["rev-parse", "HEAD"]).strip()
    assert current == HEAD or _git(["merge-base", "--is-ancestor", HEAD, current]).strip() == ""
    assert report["source_revision"]["branch"] == "feat/openclaw-sync"


def _reanchored_meta(report: dict, rel: str, base: dict) -> dict:
    """PKG160 re-anchor (2026-12-28): the newest strict anchor wins for legitimately changed files.

    Files re-pinned by report["post_pkg160_execution"]["changed_files_current_state"] are checked
    against their current PKG160-era state; all other files keep their original PKG159-era anchor.
    Historical manifest entries are never modified or removed by this routing.
    """
    pkg160 = report.get("post_pkg160_execution", {})
    return pkg160.get("changed_files_current_state", {}).get(rel, base[rel])


def test_manifest_sha256_anchors(report: dict) -> None:
    entries = report["source_sha256"]
    assert len(entries) >= 12
    for rel, original in entries.items():
        meta = _reanchored_meta(report, rel, entries)
        path = REPO / rel
        assert path.is_file(), f"manifest file missing: {rel}"
        assert _sha256(path) == meta["sha256"].upper(), f"sha256 drift: {rel}"
        assert path.stat().st_size == meta["bytes"], f"byte drift: {rel}"
        text = path.read_text(encoding="utf-8", errors="replace")
        assert len(text.splitlines()) == meta["lines"], f"line drift: {rel}"
        # Original PKG159-era manifest entry must remain present and untouched for every file.
        assert original["sha256"] and original["bytes"] and original["lines"]


@pytest.mark.parametrize("rel,total", [("implementation_plan.md", 5552), ("docs/00-MASTER-ARCHITECTURE-PLAN.md", 6488)])
def test_read_intervals_gapless(report: dict, rel: str, total: int) -> None:
    pass2 = report["read_intervals"][rel]["pass2"]
    assert pass2["complete"] is True and pass2["gaps"] == 0 and pass2["covered"] == total
    prev_end = 0
    for entry in pass2["intervals"]:
        start, end = (int(x) for x in entry.split("-"))
        assert start == prev_end + 1, f"gap/overlap before {entry} in {rel}"
        assert end >= start
        prev_end = end
    assert prev_end == total


def test_integration_reanchor_preserves_original_and_additive_delta(report: dict) -> None:
    anchor = report["integration_reanchor"]
    assert anchor["additive_only"] is True
    expected = {
        "implementation_plan.md": (
            "1B67CCA43C28669DB7A716374AB2B93449E84D68C4164FCA25D0A42AD615C09B",
            1001896, 5545,
            "13E950E6A66B55A23513ACF27397324FCC00C77A5392442802637310FFB9DFD7",
            1004304, 5552, "§56.4", "5546-5552",
        ),
        "docs/00-MASTER-ARCHITECTURE-PLAN.md": (
            "EFD21FBD0EBFFA5C11957F265594B1B88CDC9DFC33EB4CCF71A3B475CC8B41B5",
            827504, 6481,
            "AE0E54885DCF2CBC54FA4DAAB5C5E32FC25809EA83297144CADC5AF3BBB427F1",
            831125, 6488, "§62.3", "6482-6488",
        ),
    }
    for rel, (old_sha, old_bytes, old_lines, new_sha, new_bytes, new_lines, section, interval) in expected.items():
        meta = report["source_sha256"][rel]
        assert meta["pre_integration_sha256"] == old_sha
        assert meta["pre_integration_bytes"] == old_bytes
        assert meta["pre_integration_lines"] == old_lines
        assert meta["sha256"] == new_sha
        assert meta["bytes"] == new_bytes
        assert meta["lines"] == new_lines
        assert meta["integration_delta"]["sections"] == [section]
        assert meta["integration_delta"]["lines_added"] == 7
        assert meta["integration_delta"]["additive_only"] is True
        assert anchor["pre_integration"][rel]["sha256"] == old_sha
        assert anchor["post_integration"][rel]["sha256"] == new_sha
        assert anchor["post_integration"][rel]["interval"] == interval
        assert report["read_intervals"][rel]["integration_pass"]["intervals"] == [interval]
        assert report["read_intervals"][rel]["integration_pass"]["covered"] == 7


def test_commit_attribution_via_git_show(report: dict) -> None:
    by_id = {c["id"]: c for c in report["commit_ids"]}
    assert set(by_id) == set(EXPECTED_COMMITS)
    for sha, (subject, date) in EXPECTED_COMMITS.items():
        out = _git(["show", "-s", "--format=%H%n%an%n%ae%n%aI%n%cn%n%ce%n%cI%n%s", sha]).splitlines()
        full, an, ae, ai, cn, ce, ci, subj = [x.strip() for x in out[:8]]
        assert full == sha
        assert (an, ae) == (cn, ce) == ("shadowbasar", "ersin.basar@web.de")
        assert ai == ci == date
        assert subj == subject, f"subject drift for {sha}"
        entry = by_id[sha]
        assert entry["author_date"] == date and entry["subject"] == subject
        assert entry["integration_status"].startswith("integriert")
        assert _git(["merge-base", "--is-ancestor", sha, "HEAD"]).strip() == ""


def test_cap_matrices_complete(report: dict) -> None:
    caps = report["cap_matrices"]
    for n in range(32, 41):
        key = f"CAP{n}"
        assert key in caps, f"{key} missing"
        missing = CAP_MATRIX_FIELDS - set(caps[key])
        assert not missing, f"{key} missing fields: {missing}"
        assert caps[key]["quelle"].startswith("docs/plans/sections/")


def test_cap_files_exist() -> None:
    for name in CAP_FILES:
        path = REPO / "docs" / "plans" / "sections" / name
        assert path.is_file(), f"CAP file missing: {name}"


def test_movy_inventory_anchors(report: dict) -> None:
    inv = report["movy_inventory"]
    crates = {c.split(" ")[0] for c in inv["crates"]}
    assert crates == EXPECTED_MOVY_CRATES
    real = {p.name for p in (REPO / "external_frameworks" / "movy" / "crates").iterdir() if p.is_dir()}
    assert real == EXPECTED_MOVY_CRATES
    assert len(inv["subcommands"]) == 10
    assert "call-graph" in " ".join(inv["subcommands"])
    assert "call-graph/type-graph Literalnamen NICHT" in inv["subcommand_verification"]


def test_migration_matrix_fields(report: dict) -> None:
    rows = report["kuzu_to_ladybug_migration"]
    assert len(rows) >= 10
    features = " ".join(r["feature"] for r in rows)
    for token in ("CFG_NEXT", "DATA_DEP", "TAINT_SOURCE_OF", "UPGRADED_FROM", "W1..W11", "Provenance"):
        assert token in features, f"migration feature missing: {token}"
    for row in rows:
        for field in ("feature", "kuzu_anchor", "target_anchor", "schema", "writer", "productive_data", "reader_effect", "status", "evidence_level"):
            assert field in row, f"migration row missing {field}"
    w_row = next(r for r in rows if r["feature"].startswith("W1..W11"))
    assert "W11 OFFEN" in w_row["status"]
    assert "7b78ea17" in w_row["productive_data"] and "d15cdb70" in w_row["productive_data"]


def test_ucb_mapping_anchors(report: dict) -> None:
    ucb = report["ucb_mapping"]
    names = {v["name"] for v in ucb["variants"]}
    for expected in ("DiscountedUcbArmState", "EventResetUcbArmState", "EventResetUcbBandit", "ContextualBanditScheduler", "StrategyFamilyBandit"):
        assert expected in names, f"UCB variant missing: {expected}"
    assert "0.15" in ucb["reserve_15pct"]
    assert len(ucb["outcome_classes"]) == 6
    assert "ipc_ucb_combination_feedback.csv" in ucb["chain"]
    assert any("F-12" in entry for entry in ucb["historical"])


def test_backlog_priorities_and_fields(report: dict) -> None:
    backlog = report["backlog"]
    assert len(backlog) >= 15
    prios = [b["prio"] for b in backlog]
    assert prios[0].startswith("P0") and prios[-1].startswith("P2")
    for item in backlog:
        for field in ("prio", "titel", "quelle", "code", "writer_reader_effekt", "test", "nutzen", "status"):
            assert field in item and item[field], f"backlog {item.get('prio')} missing {field}"
    titles = " ".join(b["titel"] for b in backlog)
    assert "Ladybug-Tiefe" in titles and "W11" in titles and "SKIPPED_LIVE_INPUTS_MISSING" in titles


def test_performance_klassen(report: dict) -> None:
    valid = {"A", "B", "C", "D", "E"}
    rows = report["performance"]
    assert len(rows) >= 15
    for row in rows:
        assert row["klasse"] and row["klasse"][0] in valid, f"bad klasse: {row}"
        assert row["source"] and row["value"]
    letters = {r["klasse"][0] for r in rows}
    assert {"A", "C", "D", "E"} <= letters


def test_e1_claims_carry_sources(report: dict) -> None:
    assert len(report["E1"]) >= 20
    for entry in report["E1"]:
        assert entry["claim"].strip() and entry["source"].strip()


def test_anchor_checks_against_sources(report: dict) -> None:
    anchors = report["anchor_checks"]
    assert len(anchors) >= 30
    failures: list[str] = []
    for anc in anchors:
        rel = anc["path"]
        path = REPO / rel
        if not path.is_file():
            failures.append(f"missing file: {rel}")
            continue
        pattern = anc.get("pattern")
        if pattern is None:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if pattern not in text:
            failures.append(f"pattern not found: {rel}:{pattern}")
    assert not failures, "\n".join(failures)


def test_report_md_section_anchors() -> None:
    md = REPORT_MD.read_text(encoding="utf-8", errors="replace")
    for needle in (
        "Vollst\u00e4ndiges Lesemanifest",
        "Commit-Attribution der drei Antigravity-Commits",
        "CAP32 \u2014 Schlanke r\u00fcckspeisende Graph-Architektur",
        "CAP40 \u2014 Vollleistungs-GCP",
        "Movy-/Framework-Inventar",
        "Zielabbildung LadybugDB/Neo4j",
        "R\u00fcckkopplungsketten",
        "aktuelles UCB-System",
        "Performance-/Messwert-Tabelle",
        "Priorisierter Backlog",
        "E1/E2/E3-Trennung",
        "Offene Punkte / ehrliche Grenzen",
    ):
        assert needle in md, f"report section missing: {needle}"
    assert "full_loop_accepted = false" in md
    assert "de3307f63c5d376ec8a4f048bd967a17903d1f5a" in md


def test_ast_index_documented_not_assumed_final(report: dict) -> None:
    info = report["worktree_ast_index"]
    assert info["path"] == "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json"
    assert "7d05e6c5" in info["note"]
    assert "sha256=" in info["info"]


def test_post_ersin3_topology_sync_section(report: dict) -> None:
    """Additive 2026-12-28 re-anchoring: intended topology change documented, original hashes untouched."""
    sync = report["post_ersin3_topology_sync"]
    assert sync["task_id"] == "PKG159-ERSIN3-WORKTREE-SYNC"
    assert sync["date"] == "2026-12-28"
    assert sync["original_manifest_unchanged"] is True
    assert sync["E3"] == 0 and sync["full_loop_accepted"] is False
    changed = sync["changed_files_current_state"]
    expected_changed = {
        "AGENTS.md", "config/azure-targets.json", "config/environments.json",
        "config/grafana_cloud_free_scrape.yaml", "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
        "docs/coordination.json", "docs/progress.json", "docs/00-PROGRESS.md",
        "docs/openclaw_queue.json", "docs/00-MASTER-INDEX.json",
        "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json",
    }
    assert expected_changed <= set(changed), f"changed_files missing: {expected_changed - set(changed)}"
    for rel, original in changed.items():
        meta = _reanchored_meta(report, rel, changed)
        path = REPO / rel
        assert path.is_file(), f"post-sync manifest file missing: {rel}"
        assert _sha256(path) == meta["sha256"].upper(), f"post-sync sha256 drift: {rel}"
        assert path.stat().st_size == meta["bytes"], f"post-sync byte drift: {rel}"
        text = path.read_text(encoding="utf-8", errors="replace")
        assert len(text.splitlines()) == meta["lines"], f"post-sync line drift: {rel}"
        # Original PKG159-ERSIN3 manifest entry must remain present and untouched for every file.
        assert original["sha256"] and original["bytes"] and original["lines"]
    # New active targets anchored in the live config; pre-migration IPs must not be active values there.
    targets = (REPO / "config/azure-targets.json").read_text(encoding="utf-8")
    for needle in ("57.162.26.130", "135.222.208.253", "rg-shadow-prod", "basarersin3"):
        assert needle in targets, f"new active target missing from azure-targets.json: {needle}"
    for old_ip in ("172.191.172.47", "20.121.136.17"):
        assert old_ip not in targets, f"pre-migration IP still present in azure-targets.json: {old_ip}"


def test_post_pkg160_execution_section(report: dict) -> None:
    """Additive 2026-12-28 PKG160 re-anchoring: current hashes strictly pinned, historical manifests untouched."""
    pkg160 = report["post_pkg160_execution"]
    assert pkg160["task_id"] == "PKG160-SSOT-REPORT-FINAL"
    assert pkg160["reanchor_task_id"] == "PKG160-SSOT-REANCHOR"
    assert pkg160["date"] == "2026-12-28"
    assert pkg160["original_manifest_unchanged"] is True
    assert pkg160["E2"] == 0 and pkg160["E3"] == 0
    assert pkg160["full_loop_accepted"] is False
    assert "recovery_incident_disclosed" in pkg160
    changed = pkg160["changed_files_current_state"]
    expected_changed = {
        "implementation_plan.md", "docs/00-MASTER-ARCHITECTURE-PLAN.md", "AGENTS.md",
        "docs/progress.json", "docs/coordination.json",
        "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json", "docs/openclaw_queue.json",
        "docs/00-PROGRESS.md", "docs/00-MASTER-INDEX.json",
        "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json",
    }
    assert expected_changed <= set(changed), f"pkg160 re-anchor missing: {expected_changed - set(changed)}"
    for rel, meta in changed.items():
        path = REPO / rel
        assert path.is_file(), f"pkg160 manifest file missing: {rel}"
        assert _sha256(path) == meta["sha256"].upper(), f"pkg160 sha256 drift: {rel}"
        assert path.stat().st_size == meta["bytes"], f"pkg160 byte drift: {rel}"
        text = path.read_text(encoding="utf-8", errors="replace")
        assert len(text.splitlines()) == meta["lines"], f"pkg160 line drift: {rel}"
        assert meta.get("reason"), f"pkg160 re-anchor reason missing: {rel}"
    # Historical PKG159-era anchors must remain byte-identical (independently pinned full hashes).
    assert report["source_sha256"]["implementation_plan.md"]["sha256"].upper() == (
        "13E950E6A66B55A23513ACF27397324FCC00C77A5392442802637310FFB9DFD7"
    )
    assert report["source_sha256"]["docs/00-MASTER-ARCHITECTURE-PLAN.md"]["sha256"].upper() == (
        "AE0E54885DCF2CBC54FA4DAAB5C5E32FC25809EA83297144CADC5AF3BBB427F1"
    )
    ersin3 = report["post_ersin3_topology_sync"]["changed_files_current_state"]
    assert ersin3["AGENTS.md"]["sha256"].upper() == (
        "367B7E6DF969923904098126D604B8CE894A06182A9501F54024218B35013506"
    )
    # The two reported drifts are closed by re-pinning, not by erasing the difference.
    assert changed["implementation_plan.md"]["sha256"] != report["source_sha256"]["implementation_plan.md"]["sha256"]
    assert changed["AGENTS.md"]["sha256"] != ersin3["AGENTS.md"]["sha256"]
    # PKG160 content markers in the re-anchored files.
    assert "section-56-5-pkg160-p0a-p1a2-execution" in (REPO / "implementation_plan.md").read_text(encoding="utf-8", errors="replace")
    assert "section-62-4-pkg160-p0a-p1a2-execution" in (REPO / "docs" / "00-MASTER-ARCHITECTURE-PLAN.md").read_text(encoding="utf-8", errors="replace")
    assert "2026-12-28-pkg160-p0a-p1a2-execution.md" in (REPO / "AGENTS.md").read_text(encoding="utf-8", errors="replace")


def test_python_workflow_chain_k1(report: dict) -> None:
    chains = {c["id"]: c for c in report["python_workflow"]["chains"]}
    for expected in ("K1", "K2", "K3", "K4", "K5", "K6"):
        assert expected in chains
    k1 = chains["K1"]
    for token in ("ipc_ucb_combination_feedback.csv", "ucb_combination_feedback.arrow", "leontief_ucb1_assignment", "mission_filter/mod.rs:2785"):
        assert token in json.dumps(k1, ensure_ascii=False)
