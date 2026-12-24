#!/usr/bin/env python3
"""Build a source-anchored SHADOW architecture and live-gap matrix.

The two large canonical plans are read completely for coverage verification. Every
capability reference is resolved to a real file and, when supplied, an exact anchor
line. Runtime labels are evidence labels, not an E2/E3 promotion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CAP33 = "docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md"
CAP34 = "docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md"
CAP36 = "docs/plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md"
BIG_DOCS = ("implementation_plan.md", "docs/00-MASTER-ARCHITECTURE-PLAN.md")
HISTORICAL_SOURCE_GAP = {
    "inventory_scope": "User-supplied historical GCS/BigQuery listings from 2026-11; no cloud import or live row-count claim",
    "current_dataset": "shadow_asi_arch",
    "current_dataset_tables_in_supplied_inventory": 72,
    "full_historical_dataset": "shadow_asi_arch_from_513712_20261114",
    "full_historical_tables_in_supplied_inventory": 103,
    "current_dataset_critical_missing_tables": ["function_defect_eval_space", "verified_bounties"],
    "current_dataset_row_count_discrepancy": {
        "autonomous_bqai_discovery_findings": {"current": 6, "full_historical": 405312, "evidence": "docs/LOCAL_STRATEGY_20261114.md:119-127"}
    },
    "only_historical_or_unwired_tables": [
        "autonomous_threat_hypotheses_live",
        "shadow_docs_chunks_embedded",
        "shadow_docs_edges",
        "shadow_docs_entities",
        "shadow_docs_entity_edges",
        "verified_defensive_findings_stage",
    ],
    "artifact_filename_gaps": [
        "20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md (JSON equivalent exists: data/findings/ALL_16_VERIFIED_FINDINGS.json)",
        "02_ANTI_FP_AND_VERIFICATION_RULES.md (no exact local filename; current governance/anti-FP documents are not byte-equivalence claims)",
        "33_EXHAUSTIVE_286_AUTONOMOUS_FINDINGS_CATALOG.md (no exact local catalog; historical 286-row references are not a current finding acceptance)",
    ],
    "raw_transcripts": "Not imported; transcript paths in the inventory are not a approved corpus export",
    "live_import_accepted": False,
}


def ref(path: str, anchor: str = "") -> dict[str, Any]:
    return {"path": path, "anchor": anchor}


def cap(category: str, name: str, declared: str, built: str, live: str, status: str, refs: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": f"{category}:{name}",
        "category": category,
        "name": name,
        "declared": declared,
        "built": built,
        "live_evidence": live,
        "status": status,
        "source_refs": refs,
    }


def static_capabilities() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    framework_rows = [
        ("revela", "Decompiler and V1->V2 upgrade diffs", "Revela 1.0.0 and decompiled pipeline evidence", "LIVE", "revela"),
        ("sui-move-lint", "Move 2024 compiler/lint gate", "Lint evidence block and non-benign diagnostics tests", "LIVE", "sui-move-lint"),
        ("skry", "Datalog W1..W11 structural facts", "45 rules and productive E1 scans on Azure", "LIVE", "skry"),
        ("movescanner", "Bytecode/source pattern scanner", "MoveScanner 1.1.3 installed and static loops active", "LIVE", "movescanner"),
        ("knowdit", "Semantic DeFi knowledge graph", "Semantic/SMT E2 rows; full graph effect remains partial", "PARTIAL", "knowdit"),
        ("movy", "Sovereign execution, fuzz, trace, analysis", "Primary 7 workers/0 defunct; VM2 non-fuzz activation open", "PARTIAL", "movy"),
        ("sui-prover", "Formal Move 2024 verification", "Discovery and async tests; verified_specs remains 0", "PARTIAL", "sui-prover"),
        ("boogie", "Sui-prover backend", "Boogie backend available for prover", "LIVE", "boogie"),
        ("z3", "256-bit QF_BV solver", "Z3 4.13.4 installed and solver tests", "LIVE", "z3"),
        ("cvc5", "Second 256-bit solver", "cvc5 1.4.2 installed and E2 semantic/SMT rows", "LIVE", "cvc5"),
        ("parallax", "Fork replay and patched control", "gRPC 200 on :9002/:9006; full protocol replay open", "PARTIAL", "parallax"),
        ("certora-cvlm", "Certora Move verification", "Honest BLOCKED_BY_MISSING_CERTORA_PROVER, no fake proofs", "BLOCKED", "certora-cvlm"),
        ("rex", "Hybrid analysis framework", "Unresolved/fail-closed, no runtime acceptance", "BLOCKED", "rex"),
        ("ityfuzz", "EVM/Move hybrid fuzzing", "Move version incompatibility remains fail-closed", "BLOCKED", "ityfuzz"),
    ]
    for name, declared, live, status, anchor in framework_rows:
        out.append(cap("framework", name, declared, "Framework adapter/CLI is present in the current source tree", live, status,
                       [ref(CAP33, anchor), ref("config/frameworks.json", f'"id": "{anchor}"')]))
    subcommands = [
        "sui fuzz", "sui static-analysis", "sui replay-seed", "sui fuzz-one", "sui trace-tx",
        "sui test", "sui build-deploy", "analysis export-repo-info", "analysis call-graph", "analysis type-graph",
    ]
    for name in subcommands:
        out.append(cap("movy_subcommand", name, "One of the ten canonical Movy v0.0.4 subcommands",
                       "CLI builder and function-map entry are present", "CLI presence and contract tests; production effect is accepted separately per subcommand", "PARTIAL",
                       [ref(CAP33, "### § 33.2"), ref("tests/test_framework_function_map.py", f'"{name}"')]))
    crate_names = [
        "shadow_domain", "shadow_campaign_controller", "shadow_capability_registry", "shadow_scheduler",
        "shadow_graph_model", "shadow_graph_store", "shadow_graph_projection", "shadow_property_model",
        "shadow_property_backends", "shadow_search_planner", "shadow_context_builder", "shadow_model_router",
        "shadow_evidence_store", "shadow_validators", "shadow_replay", "shadow_observability",
        "movy_adapter_dof", "movy_adapter_flash", "movy_adapter_graph", "movy_adapter_oracles",
        "movy_adapter_orchestrator", "movy_adapter_sequence", "movy_adapter_smt",
        "shadow_adapter_decompiler", "shadow_adapter_rust_fuzz", "shadow_adapter_sui_compiler",
        "shadow_adapter_sui_prover", "shadow_adapter_sui_simulation",
    ]
    for name in crate_names:
        out.append(cap("rust_crate", name, "One of the 28 protected local workspace/adapter crates",
                       "Explicitly bound in rust_controller/src/lib.rs", "gitops_guard check-protection ok=true; bound_local_crates_count=28", "BOUND",
                       [ref(CAP33, "### § 33.3"), ref("rust_controller/src/lib.rs", f"pub use {name} as _;")]))
    graph_rows = [
        ("ladybug_cpg_v27.lbug", "Ladybug standard writer", "Additive W1-W10 migration and isolated tests; full production parity open", "PARTIAL"),
        ("kuzu_cpg.db", "Historical CPG store", "Read-only/historical; no deletion or reset", "HISTORICAL"),
        ("graphnosis.gai", "Graphnosis projection", "450-node live export evidence", "LIVE"),
        ("neo4j", "Neo4j projection and reader", "Loopback 5.26.35 active; projection/reader effect remains partial", "PARTIAL"),
        ("dual_graph_projection_stream.arrow", "Dual graph Arrow stream", "446/3009 live dual-graph evidence", "LIVE"),
        ("leontief_atlas_priors.arrow", "Sparse Leontief prior stream", "196 Jetson priors with generation and guards verified", "LIVE"),
        ("kuzu_l2_w1_w10.arrow", "Historical L2 W1-W10 export", "Read-only migration source; not an active writer", "HISTORICAL"),
        ("lbug_l2_w1_w10.arrow", "Ladybug L2 W1-W10 export", "Ladybug reader/preferred Arrow path and migration tests", "LIVE"),
        ("helix_graph_vector.sqlite3", "Helix graph/vector store", "551-node evidence; full reader effect open", "PARTIAL"),
        ("shadow_pgq.duckdb", "DuckPGQ analytical sink", "Read-only feedback written evidence", "LIVE"),
        ("ucb_combination_feedback.arrow", "UCB combination feedback", "Real UCB/Leontief queue and receipt tests", "LIVE"),
    ]
    for name, declared, live, status in graph_rows:
        out.append(cap("graph", name, declared, "Graph store/projection is present in the function map", live, status,
                       [ref("scripts/indexing/build_framework_function_map.py", f'"{name}"'), ref(CAP34, "### § 34.1")]))
    knowledge_rows = [
        ("dokuwissen", "3 manifest files: domain catalogs, multimodal synthesis and framework capabilities"),
        ("codewissen", "3 manifest files: canonical function/module bulk nodes and type dependency graph"),
        ("laufzeitwissen", "4 manifest files: live registry, normalized modules, runtime telemetry and replay evidence"),
        ("verifikationswissen", "12 manifest files: verification and defect-knowledge seeds"),
        ("graphwissen", "2 manifest files: BigQuery property graph and dual-graph/373k metadata"),
    ]
    for name, evidence in knowledge_rows:
        manifest = f"data/knowledge_stores/{name}/STORE_MANIFEST.json"
        out.append(cap("knowledge_store", name, "One of the five canonical domain-knowledge stores",
                       "STORE_MANIFEST.json and referenced local knowledge files are present",
                       evidence + "; manifest presence is not a writer-reader-effect acceptance", "INDEXED",
                       [ref(manifest, '"store_name"'), ref("data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json")]))
    bigquery_rows = [
        ("shadow_asi_arch", "Current BigQuery projection", "72 tables in supplied inventory; incomplete against the full historical copy; no current cloud import accepted", "PARTIAL", "data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json", "shadow_asi_arch.kb3_laufzeitwissen"),
        ("shadow_asi_arch_9cd16_from_fatma_20261114", "Historical Fatma BigQuery copy", "81 tables in supplied inventory; historical/read-only source", "HISTORICAL", "data/findings/synthesized_cross_protocol_defect_missions.json", "shadow-9cd16.shadow_asi_arch.function_defect_eval_space"),
        ("shadow_asi_arch_from_513712_20261113", "Historical 513712 BigQuery copy from 2026-11-13", "103 tables in supplied inventory; historical/read-only source", "HISTORICAL", "docs/recovery-evidence/cutover-2026-11-13/bq-cutover.json", "shadow_asi_arch_from_513712_20261113"),
        ("shadow_asi_arch_from_513712_20261114", "Full historical 513712 BigQuery copy from 2026-11-14", "103 tables in supplied inventory; documented as the fuller historical source, not a live Azure import", "HISTORICAL", "docs/LOCAL_STRATEGY_20261114.md", "shadow_asi_arch_from_513712_20261114"),
        ("sui_security_graph_from_513712_20261113", "Historical Sui security graph from 2026-11-13", "graph_nodes/graph_edges tables in supplied inventory; historical/read-only source", "HISTORICAL", "docs/recovery-evidence/cutover-2026-11-13/bq-cutover.json", "sui_security_graph_from_513712_20261113"),
        ("sui_security_graph_from_513712_20261114", "Historical Sui security graph from 2026-11-14", "graph_nodes/graph_edges tables in supplied inventory; historical/read-only source", "HISTORICAL", "docs/LOCAL_STRATEGY_20261114.md", "sui_security_graph"),
    ]
    for name, declared, live, status, source_path, anchor in bigquery_rows:
        out.append(cap("bigquery_dataset", name, declared, "Dataset/table inventory and local export manifests are present",
                       live, status, [ref(source_path, anchor), ref("docs/LOCAL_STRATEGY_20261114.md", "shadow_asi_arch")]))
    math_rows = [
        ("leontief_primal_adjoint", "Sparse primal/adjoint L=(I-A)^-1 contagion", "Real-edge 7/7 tests with residual and cascade assignment", "LIVE", "solve_sparse_leontief_contagion"),
        ("discounted_ucb1", "Discounted UCB1 gamma=0.95 with 15% exploration", "Queue priority, decay and reserve tests on real priors", "LIVE", "LeontiefSparseUcb1Queue"),
        ("markov_scheduler", "Markov N=(I-Q)^-1 scheduler", "Scheduler source and contracts are indexed; no separate live acceptance in this package", "INDEXED", "fundamental_matrix_n"),
        ("eight_operator_backend", "Eight-operator Leontief backend", "all_8_operators_executed=true on Jetson", "LIVE", "def main"),
        ("domain_taxonomy_373740x4096", "373740-domain x 4096 HDC defect space", "Canonical taxonomy and HDC schemas are indexed; not a finding count", "INDEXED", ""),
        ("jetson_sparse_gpu", "Jetson CUDA sparse Leontief worker", "196 priors, 29196 nodes/112182 NNZ, dual-Azure SHA delivery", "LIVE", "def main"),
    ]
    for name, declared, live, status, anchor in math_rows:
        code_ref = "rust_controller/src/scheduler_mmode.rs"
        if name == "domain_taxonomy_373740x4096":
            code_ref = "data/knowledge/canonical_defect_taxonomy.json"
        elif name in {"eight_operator_backend", "jetson_sparse_gpu"}:
            code_ref = "scripts/ops/run_jetson_cuda_leontief_worker.py"
        out.append(cap("math", name, declared, "Math/scheduler implementation is present", live, status,
                       [ref(CAP34, "### § 34.1"), ref(code_ref, anchor)]))
    service_rows = [
        "shadow-rust-controller", "shadow-movy-orchestrator", "shadow-prometheus-exporter",
        "shadow-leontief-ucb-loop", "shadow-formal-worker", "shadow-static-decompile-loop",
        "sui-fork-9002", "sui-fork-9006", "neo4j",
    ]
    for name in service_rows:
        out.append(cap("service", name, "Productive systemd service on both Azure VMs", "Unit is active/running with ExecMainStatus=0", "Live process evidence only; not a complete writer-reader-effect acceptance", "LIVE",
                       [ref("config/azure-targets.json", f'"{name}.service"')]))
    out.append(cap("service", "openclaw-node", "OpenClaw node integration", "CLI installed", "No authenticated node pairing", "BLOCKED", [ref("scripts/ops/bootstrap_azure_vm_observability_and_openclaw_node.sh", "openclaw-node.service")]))
    out.append(cap("service", "tailscale", "Tailscale connectivity", "Package installed", "No tailscale up or valid pairing", "BLOCKED", [ref("scripts/ops/bootstrap_azure_vm_observability_and_openclaw_node.sh", "openclaw")]))
    validation_rows = [
        ("E1_candidates", "Framework/static candidates", "85 Primary and 109 VM2 fresh-live findings are candidates, not accepted bugs", "LIVE", "shadow_fresh_live_findings_total"),
        ("E2_technical_witness", "Technical witness with patched control", "1 Primary and 7 VM2 distinct property IDs; verifier_signoff=0", "PARTIAL", "VERIFIED_E2"),
        ("E3_bounty", "Economic bounty acceptance", "No E3 rows and no economic extraction accepted", "BLOCKED", "VERIFIED_E3"),
        ("patched_control", "Patched negative control", "ZERO_LOSS_PASS on current E2 queue rows", "LIVE", "ZERO_LOSS_PASS"),
        ("full_loop_accepted", "Complete independent loop acceptance", "full_loop_accepted=false", "BLOCKED", "full_loop_accepted"),
        ("pyth_oracle", "Real Pyth Hermes/on-chain telemetry", "HERMES_VERIFIED_VAA on both VMs with real publish_time", "LIVE", "HERMES_VERIFIED_VAA"),
    ]
    validation_sources = {
        "E1_candidates": ("scripts/monitoring/shadow_prometheus_exporter.py", "shadow_fresh_live_findings_total"),
        "E2_technical_witness": ("rust_controller/src/storage_router.rs", "VERIFIED_E2"),
        "E3_bounty": ("rust_controller/src/main.rs", "VERIFIED_E3"),
        "patched_control": ("rust_controller/src/storage_router.rs", "ZERO_LOSS_PASS"),
        "full_loop_accepted": ("docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md", "full_loop_accepted"),
        "pyth_oracle": ("rust_controller/src/storage_router.rs", "HERMES_VERIFIED_VAA"),
    }
    for name, declared, live, status, anchor in validation_rows:
        source_path, source_anchor = validation_sources[name]
        out.append(cap("validation", name, declared, "Validation/anti-FP contract is present", live, status,
                       [ref(CAP36, "### § 36.1"), ref(source_path, source_anchor)]))
    index_rows = [
        ("tree_sitter_move", "Real tree-sitter Move AST", "1525 nodes, 10 functions, 22 calls, has_error=false on real Move sources", "LIVE", "move_tree_sitter_probe"),
        ("elasticsearch", "Vector/search indexing", "Historical/dry-run indexing only; no current full import accepted", "PARTIAL", "index_shadow_to_elasticsearch"),
        ("github_ci", "GitHub CI gates", "Runs 51449000184 and 51448999843 completed/success", "LIVE", "SHADOW Clean Index Gate"),
        ("gitlab_ci", "GitLab CI gates", "Final pipelines blocked only by ci_quota_exceeded", "BLOCKED", "ci_quota_exceeded"),
        ("sonarqube", "SonarQube static quality", "Local CLI available; current PKG-148 scan not yet accepted", "PARTIAL", "sonar"),
    ]
    for name, declared, live, status, anchor in index_rows:
        if name == "tree_sitter_move":
            refs = [ref("scripts/indexing/move_tree_sitter_probe.py", "def main"), ref("tests/test_move_tree_sitter_probe.py")]
        elif name == "elasticsearch":
            refs = [ref("scripts/indexing/index_shadow_to_elasticsearch.py", "def push_to_elasticsearch"), ref("scripts/indexing/elastic_development_search.py"), ref("docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md", "Elastic")]
        elif name == "github_ci":
            refs = [ref(".github/workflows/shadow-clean-index.yml"), ref("docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md", "GitHub-CI")]
        elif name == "gitlab_ci":
            refs = [ref(".gitlab-ci.yml"), ref("docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md", "ci_quota_exceeded")]
        elif name == "sonarqube":
            refs = [ref("sonar-project.properties"), ref("docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md", "SonarQube")]
        else:
            refs = [ref("scripts/indexing/build_framework_function_map.py"), ref("docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md")]
        out.append(cap("index", name, declared, "Index/CI integration is present", live, status,
                       refs))
    return out


def python_capabilities() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for directory, category in ((ROOT / "src" / "sui_audit_workflow", "python_module"), (ROOT / "edge_memory", "edge_memory_module")):
        for path in sorted(directory.glob("*.py")):
            out.append(cap(category, path.stem, "Python source module in the canonical architecture",
                           f"Present at {path.relative_to(ROOT).as_posix()}", "Indexed source; no individual runtime acceptance inferred", "INDEXED",
                           [ref(path.relative_to(ROOT).as_posix())]))
    return out


def resolve_ref(item: dict[str, Any]) -> dict[str, Any]:
    path = ROOT / item["path"]
    if not path.is_file():
        raise ValueError(f"missing source ref: {item['path']}")
    anchor = item.get("anchor") or ""
    if not anchor:
        return {"path": item["path"], "line": 1}
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        if anchor in line:
            return {"path": item["path"], "line": number}
    raise ValueError(f"anchor not found: {item['path']}: {anchor!r}")


def build_report() -> dict[str, Any]:
    coverage = []
    for rel in BIG_DOCS:
        raw = (ROOT / rel).read_bytes()
        coverage.append({
            "path": rel,
            "bytes": len(raw),
            "lines": len(raw.decode("utf-8", errors="ignore").splitlines()),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "complete_read": True,
        })
    capabilities = static_capabilities() + python_capabilities()
    for item in capabilities:
        item["source_refs"] = [resolve_ref(ref_item) for ref_item in item["source_refs"]]
    head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    worktree_status = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"], text=True)
    return {
        "schema_version": "pkg148-architecture-gap-matrix-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_revision": {"commit": head, "worktree_dirty": bool(worktree_status.strip())},
        "active_topology": {"primary": "172.191.172.47", "heavy_verifier": "20.83.33.78", "gcp": "HISTORICAL_NO_ACTIVE_RUNTIME"},
        "evidence_boundary": {"E1": "candidate", "E2": "technical witness; independent signoff open", "E3": 0, "full_loop_accepted": False},
        "historical_source_gap": HISTORICAL_SOURCE_GAP,
        "document_coverage": coverage,
        "capabilities": capabilities,
        "capability_count": len(capabilities),
    }


def markdown(report: dict[str, Any]) -> str:
    lines = [
        "# PKG-148 — Vollständige Architektur- und Gap-Matrix",
        "",
        f"**Source-HEAD:** {report['source_revision']['commit']}",
        "**Aktive Topologie:** Primary 172.191.172.47, Heavy Verifier 20.83.33.78; GCP nur historisch.",
        "**Evidenzgrenze:** E1=Kandidat, E2=technischer Zeuge mit offenem Signoff, E3=0, full_loop_accepted=false.",
        "",
        "## Vollständige Dokumentabdeckung",
        "",
        "| Dokument | Bytes | Zeilen | SHA-256 | Vollständig gelesen |",
        "|---|---:|---:|---|---|",
    ]
    for row in report["document_coverage"]:
        lines.append(f"| {row['path']} | {row['bytes']} | {row['lines']} | {row['sha256']} | {str(row['complete_read']).lower()} |")
    lines.extend([
        "",
        f"## Fähigkeiten ({report['capability_count']})",
        "",
        "| Kategorie | Fähigkeit | Deklariert | Gebaut | Live-Evidenz | Status | Quellen |",
        "|---|---|---|---|---|---|---|",
    ])
    for item in report["capabilities"]:
        refs = "; ".join(f"{r['path']}:{r['line']}" for r in item["source_refs"])
        values = [item["category"], item["name"], item["declared"], item["built"], item["live_evidence"], item["status"], refs]
        lines.append("| " + " | ".join(str(v).replace("|", "\\|") for v in values) + " |")
    lines.extend([
        "",
        "## Abnahmegrenze",
        "",
        "Diese Matrix trennt Deklaration, vorhandenen Code und Live-Evidenz. INDEXED und BOUND sind keine Runtime-Abnahme. PARTIAL bedeutet fehlende Writer→Reader→Effect- oder unabhängige Signoff-Wirkung. BLOCKED ist kein Fund und keine Hochstufung.",
        "",
        "## Historische Quellen und fehlende Übernahme",
        "",
        f"- Aktuelles `{report['historical_source_gap']['current_dataset']}`: {report['historical_source_gap']['current_dataset_tables_in_supplied_inventory']} Tabellen im gelieferten Inventar; vollständige historische Kopie `{report['historical_source_gap']['full_historical_dataset']}`: {report['historical_source_gap']['full_historical_tables_in_supplied_inventory']}.",
        "- Kritische fehlende Tabellen im aktuellen Dataset: `function_defect_eval_space`, `verified_bounties`; `autonomous_bqai_discovery_findings` ist in der historischen Dokumentation mit 6 statt 405.312 Zeilen belegt. Das ist eine Quellen-/Migrationslücke, kein aktueller Live-Zählwert.",
        "- Nur historisch oder nicht verdrahtet: `autonomous_threat_hypotheses_live`, `shadow_docs_chunks_embedded`, `shadow_docs_edges`, `shadow_docs_entities`, `shadow_docs_entity_edges`, `verified_defensive_findings_stage`.",
        "- Fehlende exakte Artefaktnamen: `20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md` (JSON-Äquivalent vorhanden), `02_ANTI_FP_AND_VERIFICATION_RULES.md`, `33_EXHAUSTIVE_286_AUTONOMOUS_FINDINGS_CATALOG.md`. Keine automatische Cloud-Übernahme und keine Hochstufung historischer Funde.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--md-out", required=True)
    args = parser.parse_args()
    report = build_report()
    json_path = Path(args.json_out)
    md_path = Path(args.md_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(markdown(report), encoding="utf-8")
    print(json.dumps({"capabilities": report["capability_count"], "documents": len(report["document_coverage"])}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
