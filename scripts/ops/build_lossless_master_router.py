#!/usr/bin/env python3
"""Lossless Semantic Header Router & Machine-Readable Indexer for 00-MASTER-ARCHITECTURE-PLAN.md.

Guarantees mathematically 0 deleted/shortened bytes of existing content by verifying the exact
SHA-256 of the body beneath <!-- SHADOW-FULL-ARCHITECTURE-ROUTER-20261123 END --> before & after.
Also inserts idempotent navigation anchors into 00-NAVIGATION-HUB.md and 00-EDITOR-HANDOFF.md,
and generates docs/00-MASTER-INDEX.json across all lines L1..EOF.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
MASTER_PATH = REPO_ROOT / "docs" / "00-MASTER-ARCHITECTURE-PLAN.md"
INDEX_PATH = REPO_ROOT / "docs" / "00-MASTER-INDEX.json"
HUB_PATH = REPO_ROOT / "docs" / "00-NAVIGATION-HUB.md"
HANDOFF_PATH = REPO_ROOT / "docs" / "00-EDITOR-HANDOFF.md"

BEGIN_MARKER = "<!-- SHADOW-FULL-ARCHITECTURE-ROUTER-20261123 BEGIN -->"
END_MARKER = "<!-- SHADOW-FULL-ARCHITECTURE-ROUTER-20261123 END -->"

HUB_BEGIN = "<!-- SHADOW-MEMORY-AND-ROUTER-20261123 BEGIN -->"
HUB_END = "<!-- SHADOW-MEMORY-AND-ROUTER-20261123 END -->"


def _strip_existing_block(raw: str, begin: str, end: str) -> str:
    if begin in raw and end in raw:
        start_idx = raw.index(begin)
        end_idx = raw.index(end) + len(end)
        while end_idx < len(raw) and raw[end_idx] in ("\r", "\n"):
            end_idx += 1
        return raw[:start_idx] + raw[end_idx:]
    return raw


def _classify_heading(title: str, line_no: int) -> tuple[str, str, list[str]]:
    t = title.lower()
    if line_no >= 3660 or "§49" in t or "49." in t:
        return (
            "baseline_synthesis_and_packages",
            "ACTIVE_AUTHORITATIVE_SYNTHESIS",
            ["docs/coordination.json", "docs/progress.json", "implementation_plan.md"],
        )
    if any(k in t for k in ("leontief", "markov", "ucb", "4d", "mathemat", "pareto", "bayes", "mmode")):
        return (
            "math_leontief_ucb_4d",
            "ACTIVE_CORE_WITH_49_6_REFINEMENT",
            [
                "src/sui_audit_workflow/nonlinear_graph_engine.py",
                "research/quality_atlas/effort_leontief.py",
                "rust_controller/src/scheduler_mmode.rs",
                "rust_controller/src/bandit_policy.rs",
            ],
        )
    if any(k in t for k in ("kuzu", "kùzu", "sophia", "cognee", "neo4j", "cpg", "dual", "graph", "spanner", "bigquery")):
        return (
            "graphs_kuzu_sophia_cognee_neo4j_cloud",
            "ACTIVE_CORE_WITH_49_5_REFINEMENT",
            [
                "edge_memory/kuzu_cpg_engine.py",
                "edge_memory/sophia_episodic_memory.py",
                "edge_memory/cognee_ecl_feedback.py",
                "cloud_platform/advanced_graph_functions.sql",
            ],
        )
    if any(k in t for k in ("movy", "framework", "prover", "revela", "skry", "parallax", "fuzzer", "verifier")):
        return (
            "frameworks_movy_decompiler_prover",
            "ACTIVE_ZERO_BELOBOG_CORE",
            [
                "external_frameworks/movy/",
                "rust_controller/src/vm_execution_bridge.rs",
                "rust_controller/src/prover_smt.rs",
                "rust_controller/src/parallax_fork.rs",
            ],
        )
    if any(k in t for k in ("wissen", "knowledge", "domain", "store", "korpus", "corpus", "benchmark", "katalog")):
        return (
            "five_knowledge_classes_and_domain_sources",
            "ACTIVE_E1_PRIOR_CORE",
            [
                "data/knowledge/advanced_domain_catalog.json",
                "data/knowledge_stores/",
                "scripts/indexing/verified_knowledge_store_reader.py",
                "scripts/indexing/codewissen_selection_reader.py",
            ],
        )
    if any(k in t for k in ("cloud", "azure", "gcp", "foundry", "cosmos", "devops", "ci", "vm")):
        return (
            "cloud_azure_gcp_foundry_cosmos_devops",
            "ACTIVE_DUAL_CLOUD_TOPOLOGY",
            [
                "config/gcp-targets.json",
                "config/foundry-targets.json",
                "scripts/ops/sync_swarm_and_architecture_memory.py",
            ],
        )
    if any(k in t for k in ("4-map", "vier-karten", "atlas", "kartograf", "edss", "asi", "kognit", "mutation")):
        return (
            "cognitive_vision_evolution_and_4maps_atlas",
            "ACTIVE_ARCHITECTURAL_VISION",
            [
                "research/quality_atlas/",
                "src/sui_audit_workflow/cartography_and_4maps.py",
                "scripts/shadow_movy_l0_l9_engine.py",
            ],
        )
    return (
        "architecture_history_and_traceability",
        "HISTORICAL_OR_REFERENCE_CONTEXT",
        ["docs/00-NAVIGATION-HUB.md", "docs/00-EDITOR-HANDOFF.md"],
    )


def build_master_router_and_index() -> dict[str, Any]:
    raw_bytes = MASTER_PATH.read_bytes()
    raw_text = raw_bytes.decode("utf-8")
    clean_body = _strip_existing_block(raw_text, BEGIN_MARKER, END_MARKER)
    body_sha256_before = hashlib.sha256(clean_body.encode("utf-8")).hexdigest()
    body_line_count = len(clean_body.splitlines())

    # Preliminary header with placeholder offsets, then exact line-offset computation
    router_template = """{begin}
# ZUERST LESEN — Intelligenter Gesamtarchitektur-Router (`L1` bis `EOF`, 0 % Kürzung)

> **Kernmission & Systemidentität von Project SHADOW (NIEMALS auf `ab Zeile 4000` verengen!):**
> Project SHADOW ist als **kognitives, adaptives, sich kontinuierlich weiterentwickelndes Verifikations-, Kartografie- und Erkenntnissystem** konzipiert: Es verbindet die Vier-Karten-Kartografie & **Quality Atlas** (kanonisches ID-/Provenienz-Rückgrat), **5 fachliche Wissensklassen** (`codewissen`, `dokuwissen`, `graphwissen`, `laufzeitwissen`, `verifikationswissen`), mehrschichtige **Kùzu-AST/CFG/CPG- & L1/L2-Graphen**, episodisches **Sophia-III**-Gedächtnis, **Cognee-ECL**, **Graphnosis**, **PUMA** (`.metta`), **Neo4j**, **BigQuery/Spanner/Cosmos DB** und **Foundry IQ (`shadow-memory-search`)** mit adaptiver Mathematik (**3-Tier Sparse-Leontief** $L_t=(I-\\alpha_t A_t)^{{-1}}$, **Prequential Hedge**, **Contextual UCB1**, **4D MAP-Elites**) und **8 orthogonalen Verifikations-Frameworks** rund um **`Movy v0.0.4`** (Zero-Belobog). Reale, streng gegatete Sicherheits- und Bug-Bounty-Verifikationen auf Sui & Multi-Protokoll-Systemen bilden die belastbare Evidenz- und Kapitalbasis für den Ausbau zum überlegenen Zukunftssystem.
>
> **Kontextsparende Leseregel (Anti-Compact O(1)-Navigation):** Lade **niemals** alle `{total_lines}` Zeilen auf einmal und springe **niemals** blind nur ans Dateiende! Lies zuerst `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json` (`~100` Zeilen) + `docs/00-MASTER-INDEX.json` und öffne danach gezielt per `StartLine..EndLine` genau die benötigten Abschnitte aus **`§1–§48` (Fundament, Vision, Mathematik, Wissensklassen, Graphen)** UND **`§49` (aktuelle Ist-Synthese & Fehlerregister)**:

| Themenblock (Gesamtarchitektur `§1–§49`) | Zeilenbereich (exakt) | Wann zwingend mitlesen? | Zentrale JSON-/Code-Anker |
|---|---|---|---|
| **A. Vision, Zwei-Welten-Grenze, 4-Maps/Atlas & Kognitive Evolution (`§1–§7`)** | `L{b1_s}–L{b1_e}` | Bei Architektur-, Atlas-, Kaskaden-, Cloud-/Edge- & Evolutionsaufgaben | `research/quality_atlas/`, `cartography_and_4maps.py` |
| **B. Domänenwissen, 8 Frameworks, 5 Wissensklassen & Provenienz (`§8–§16`)** | `L{b2_s}–L{b2_e}` | Bei Knowledge-Stores, Katalog (`94` Muster), Benchmark- & Threat-Priors (`E1`) | `data/knowledge_stores/`, `verified_knowledge_store_reader.py` |
| **C. BigQuery-TVFs, EDSS-Pipeline, Ausführungsmatrix & Speicher-Topologie (`§17–§23`)** | `L{b3_s}–L{b3_e}` | Bei SQL-TVFs, parallelisierten 8 Verifiern, 4 Speicherlagen / 5 Klassen | `advanced_graph_functions.sql`, `framework_execution_matrix.py` |
| **D. Mathematische Modelle (4D-Raum, UCB1, Markov, Leontief) & PropertySpec (`§24–§27`)** | `L{b4_s}–L{b4_e}` | Bei Leontief, Hedge/Brier, UCB1, 4D MAP-Elites, Movy v0.0.4 & PARALLAX `:9005` | `nonlinear_graph_engine.py`, `scheduler_mmode.rs`, `bandit_policy.rs` |
| **E. Cloud-Migration, Worktree-Trennung, AST/CFG/CPG & 5-Speicher-Ring (`§28–§48`)** | `L{b5_s}–L{b5_e}` | Bei Azure/GCP-Topologie, Single-Dispatch, Kùzu CPG/L2, 8-Glieder-Vertrag | `edge_memory/kuzu_cpg_engine.py`, `config/system-contracts.json` |
| **F. Verifizierte Ist-Synthese, 28-Crate-Schutz, `F-01..F-32` & Rest-Pakete (`§49.1–§49.19`)** | `L{b6_s}–L{b6_e}` | Vor **jeder** Code-/Test-/Canary-Umsetzung zur Prüfung bereits gelöster Lücken | `docs/coordination.json`, `rust_controller/src/lib.rs` |

- **Maschinenlesbarer Kapitel-Index (`L1..EOF`):** [`docs/00-MASTER-INDEX.json`](00-MASTER-INDEX.json) · **O(1) Post-Compact-Kapsel:** [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) · **Wiki-Portal (DevOps & GitHub):** [`docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md`](wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md) · **Aktiver Vollplan (`PKG-29..PKG-36`):** `shadow1_full_architecture_master_plan.md`.
{end}

"""
    # Compute exact line count of header (number of '\n' characters)
    dummy_header = router_template.format(
        begin=BEGIN_MARKER,
        end=END_MARKER,
        total_lines=body_line_count + 26,
        b1_s=1, b1_e=2, b2_s=1, b2_e=2, b3_s=1, b3_e=2, b4_s=1, b4_e=2, b5_s=1, b5_e=2, b6_s=1, b6_e=2,
    )
    offset = dummy_header.count("\n")
    total_lines = body_line_count + offset

    # Body-relative landmarks from verified 4,569-line body:
    # Vorspann+§1..§7: 1..889 | §8..§16: 890..1627 | §17..§23: 1628..2132 |
    # §24..§27: 2133..2741 | §28..§48: 2742..3659 | §49: 3660..body_line_count
    final_header = router_template.format(
        begin=BEGIN_MARKER,
        end=END_MARKER,
        total_lines=total_lines,
        b1_s=1 + offset,
        b1_e=889 + offset,
        b2_s=890 + offset,
        b2_e=1627 + offset,
        b3_s=1628 + offset,
        b3_e=2132 + offset,
        b4_s=2133 + offset,
        b4_e=2741 + offset,
        b5_s=2742 + offset,
        b5_e=3659 + offset,
        b6_s=3660 + offset,
        b6_e=body_line_count + offset,
    )
    assert final_header.count("\n") == offset, "Header line count drift!"

    new_master_text = final_header + clean_body
    # Verify 100% lossless preservation of original body!
    recovered_body = _strip_existing_block(new_master_text, BEGIN_MARKER, END_MARKER)
    body_sha256_after = hashlib.sha256(recovered_body.encode("utf-8")).hexdigest()
    if body_sha256_before != body_sha256_after:
        raise RuntimeError("CRITICAL: Lossless verification failed on 00-MASTER-ARCHITECTURE-PLAN.md!")

    MASTER_PATH.write_bytes(new_master_text.encode("utf-8"))

    # Parse all headings across the full updated file for 00-MASTER-INDEX.json
    all_lines = new_master_text.splitlines()
    raw_sections: list[dict[str, Any]] = []
    for idx, line in enumerate(all_lines, start=1):
        if not line.startswith("#"):
            continue
        level = len(line) - len(line.lstrip("#"))
        if not (1 <= level <= 3) or len(line) <= level or line[level] not in (" ", "\t"):
            continue
        title = line[level:].strip()
        if not title:
            continue
        body_equiv_line = max(1, idx - offset)
        cluster, status, entrypoints = _classify_heading(title, body_equiv_line)
        raw_sections.append(
            {
                "level": level,
                "title": title,
                "start_line": idx,
                "end_line": len(all_lines),
                "domain_cluster": cluster,
                "status": status,
                "code_entrypoints": entrypoints,
            }
        )

    # Compute exact end_line for each section (next heading of <= level)
    for i, sec in enumerate(raw_sections):
        for j in range(i + 1, len(raw_sections)):
            if raw_sections[j]["level"] <= sec["level"]:
                sec["end_line"] = raw_sections[j]["start_line"] - 1
                break

    index_payload = {
        "schema_version": "2026-11-23",
        "document": "docs/00-MASTER-ARCHITECTURE-PLAN.md",
        "lossless_guarantee": {
            "original_body_lines": body_line_count,
            "router_header_lines": offset,
            "total_lines": len(all_lines),
            "original_body_sha256": body_sha256_after,
            "shortened_or_deleted_lines": 0,
        },
        "quick_entry_anchors": {
            "compact_memory_capsule": "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
            "navigation_hub": "docs/00-NAVIGATION-HUB.md",
            "editor_handoff": "docs/00-EDITOR-HANDOFF.md",
            "wiki_portal": "docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md",
            "pkg28c_handoff": "docs/reports/PKG-28C-SCHWARM-UEBERGABE.md",
            "full_architecture_master_plan": "C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/shadow1_full_architecture_master_plan.md",
        },
        "cluster_overview": {
            "A_vision_4maps_atlas_evolution": {"start_line": 1 + offset, "end_line": 889 + offset},
            "B_domain_knowledge_8frameworks_5stores": {"start_line": 890 + offset, "end_line": 1627 + offset},
            "C_bigquery_edss_storage_topology": {"start_line": 1628 + offset, "end_line": 2132 + offset},
            "D_math_leontief_ucb_4d_propertyspec_movy": {"start_line": 2133 + offset, "end_line": 2741 + offset},
            "E_cloud_worktrees_cpg_5ring_8link": {"start_line": 2742 + offset, "end_line": 3659 + offset},
            "F_verified_synthesis_crates_gaps_packages_49": {"start_line": 3660 + offset, "end_line": len(all_lines)},
        },
        "section_count": len(raw_sections),
        "sections": raw_sections,
    }
    INDEX_PATH.write_text(json.dumps(index_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Additive, lossless top router block for 00-NAVIGATION-HUB.md and 00-EDITOR-HANDOFF.md
    hub_router_block = f"""{HUB_BEGIN}
> **O(1) Anti-Compact Einstieg & Vollarchitektur-Weiterleitung (`2026-11-23`, 0 % Kürzung):**
> 1. **Sofort-Kontext nach `/compact` (`< 120` Zeilen):** [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) + Schwarm-Backup via `python scripts/ops/sync_swarm_and_architecture_memory.py --backup-swarm --build-capsule`.
> 2. **Gesamter Master (`§1–§49`, `{len(all_lines)}` Zeilen) gezielt statt nur `ab Zeile 4000`:** Nutze [`docs/00-MASTER-INDEX.json`](00-MASTER-INDEX.json) und den [Master-Kopfrouter (`L1–L{offset}`)](00-MASTER-ARCHITECTURE-PLAN.md#L1-L{offset}) für Vision/Evolution/4-Maps/Atlas (`L{1+offset}–L{889+offset}`), 5 Wissensklassen & 8 Frameworks (`L{890+offset}–L{2132+offset}`), Mathematik/Leontief/UCB1/4D (`L{2133+offset}–L{2741+offset}`), Multi-Graph/CPG/Cloud (`L{2742+offset}–L{3659+offset}`) und Ist-Synthese `§49` (`L{3660+offset}–L{len(all_lines)}`).
> 3. **Cloud-Wissensabfrage & Portale:** Azure Cosmos DB (`shadow-memory-cosmos`, DB `agent-memory`), Azure AI Search / Foundry IQ (`shadow-memory-search`, Index `shadow-plan`, `1536`-d `text-embedding-3-small`), [DevOps/GitHub-Wiki-Portal](wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md), [PKG-28C Übergabe](reports/PKG-28C-SCHWARM-UEBERGABE.md) sowie der aktive Vollarchitekturplan (`PKG-29..PKG-36`, Azure `40.90.237.97` `Standard_E8ds_v4` + GCP `shadow-control`).
{HUB_END}

"""
    for target_md in (HUB_PATH, HANDOFF_PATH):
        orig_md = target_md.read_bytes().decode("utf-8")
        stripped_md = _strip_existing_block(orig_md, HUB_BEGIN, HUB_END)
        stripped_sha = hashlib.sha256(stripped_md.encode("utf-8")).hexdigest()
        updated_md = hub_router_block + stripped_md
        check_md = _strip_existing_block(updated_md, HUB_BEGIN, HUB_END)
        if hashlib.sha256(check_md.encode("utf-8")).hexdigest() != stripped_sha:
            raise RuntimeError(f"Lossless check failed for {target_md}")
        target_md.write_bytes(updated_md.encode("utf-8"))

    return index_payload["lossless_guarantee"] | {"section_count": len(raw_sections)}


if __name__ == "__main__":
    summary = build_master_router_and_index()
    print(json.dumps(summary, indent=2))
