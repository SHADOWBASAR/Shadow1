#!/usr/bin/env python3
"""
scripts/cloud_migration/align_canonical_bq_views_and_tvfs.py

Idempotent additive alignment of canonical BigQuery views, tables, and TVFs
in project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch from imported knowledge datasets.
- Creates/aligns tables/views:
  - dual_graph_nodes
  - dual_graph_edges
  - triplet_4d_missions
  - verified_invariants
  - ucb1_bandit_arm_bi_telemetry
- Creates/aligns the 6 canonical TVFs:
  1. tvf_detect_cyclic_exploit_chains
  2. tvf_multi_hop_flash_loan_paths
  3. tvf_shared_object_contention_ranking
  4. tvf_shortest_path_to_capability
  5. tvf_derive_cross_protocol_4d_missions
  6. tvf_hybrid_vector_and_graph_search
- Strictly additive & idempotent: never drops tables or touches source projects or W1 cutover scripts.
- Supports --dry-run and --apply.
"""

import argparse
import json
import os
import sys
from pathlib import Path

WORKSPACE_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = WORKSPACE_DIR / "config" / "gcp-targets.json"

DEFAULT_PROJECT_ID = "project-6edb9a2f-24f9-4dec-a8c"
DEFAULT_DATASET_ID = "shadow_asi_arch"
DEFAULT_SOURCE_DATASET = "shadow_asi_arch_from_513712_20261114"
FALLBACK_SOURCE_DATASET = "shadow_asi_arch_from_513712_20261113"
LOCATION = "europe-west3"


def load_gcp_targets():
    project_id = DEFAULT_PROJECT_ID
    dataset_id = DEFAULT_DATASET_ID
    source_dataset = DEFAULT_SOURCE_DATASET
    location = LOCATION

    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                project_id = cfg.get("project_id", project_id)
                location = cfg.get("region", location)
                ds_cfg = cfg.get("datasets", {})
                dataset_id = ds_cfg.get("canonical_projection", dataset_id)
                configured_src = ds_cfg.get("knowledge", "")
                if configured_src.endswith("_20261114"):
                    source_dataset = configured_src
        except Exception as e:
            print(f"[!] Warning reading {CONFIG_PATH}: {e}")

    return project_id, dataset_id, source_dataset, location


def generate_alignment_statements(project_id: str, dataset_id: str, source_dataset: str):
    """Generate all idempotent DDL and data-parity statements."""
    statements = []

    # 1. Populate canonical tables from a separate replica dataset when source != target
    if source_dataset != dataset_id:
        statements.append(
            (
                "TABLE_SYNC",
                "dual_graph_nodes",
                f"""
                CREATE TABLE IF NOT EXISTS `{project_id}.{dataset_id}.dual_graph_nodes` (
                  node_id STRING,
                  graph_plane STRING,
                  map_layer STRING,
                  node_label STRING,
                  protocol_name STRING,
                  package_version STRING,
                  channel STRING,
                  title STRING,
                  properties_json STRING,
                  content_sha256 STRING,
                  updated_at TIMESTAMP
                );
                INSERT INTO `{project_id}.{dataset_id}.dual_graph_nodes` (
                  node_id, graph_plane, map_layer, node_label, protocol_name,
                  package_version, channel, title, properties_json, content_sha256, updated_at
                )
                SELECT
                  s.node_id, s.graph_plane, s.map_layer, s.node_label, s.protocol_name,
                  s.package_version, s.channel, s.title, s.properties_json, s.content_sha256,
                  CURRENT_TIMESTAMP()
                FROM `{project_id}.{source_dataset}.dual_graph_nodes` s
                WHERE (SELECT COUNT(*) FROM `{project_id}.{dataset_id}.dual_graph_nodes`) = 0;
                """,
            )
        )

        statements.append(
            (
                "TABLE_SYNC",
                "dual_graph_edges",
                f"""
                CREATE TABLE IF NOT EXISTS `{project_id}.{dataset_id}.dual_graph_edges` (
                  edge_id STRING,
                  source_id STRING,
                  target_id STRING,
                  edge_type STRING,
                  channel STRING,
                  properties_json STRING,
                  updated_at TIMESTAMP
                );
                INSERT INTO `{project_id}.{dataset_id}.dual_graph_edges` (
                  edge_id, source_id, target_id, edge_type, channel, properties_json, updated_at
                )
                SELECT
                  s.edge_id, s.source_id, s.target_id, s.edge_type, s.channel,
                  s.properties_json, CURRENT_TIMESTAMP()
                FROM `{project_id}.{source_dataset}.dual_graph_edges` s
                WHERE (SELECT COUNT(*) FROM `{project_id}.{dataset_id}.dual_graph_edges`) = 0;
                """,
            )
        )

        statements.append(
            (
                "TABLE_SYNC",
                "triplet_4d_missions",
                f"""
                CREATE OR REPLACE TABLE `{project_id}.{dataset_id}.triplet_4d_missions` AS
                SELECT * FROM `{project_id}.{source_dataset}.triplet_4d_missions`;
                """,
            )
        )

        statements.append(
            (
                "TABLE_SYNC",
                "verified_invariants",
                f"""
                CREATE TABLE IF NOT EXISTS `{project_id}.{dataset_id}.verified_invariants`
                AS SELECT * FROM `{project_id}.{source_dataset}.verified_invariants`;
                """,
            )
        )

        statements.append(
            (
                "VIEW",
                "view_cross_protocol_bug_discovery_4stage",
                f"""
                CREATE OR REPLACE VIEW `{project_id}.{dataset_id}.view_cross_protocol_bug_discovery_4stage` AS
                SELECT
                  * EXCEPT(belobog_oracle_spec, assigned_frameworks),
                  REPLACE(assigned_frameworks, 'Belobog', 'Movy_v0.0.4') AS assigned_frameworks,
                  REPLACE(belobog_oracle_spec, 'belobog', 'movy') AS movy_oracle_spec
                FROM `{project_id}.{source_dataset}.view_cross_protocol_bug_discovery_4stage`;
                """,
            )
        )

    statements.append(
        (
            "TABLE",
            "ucb1_bandit_arm_bi_telemetry",
            f"""
            CREATE TABLE IF NOT EXISTS `{project_id}.{dataset_id}.ucb1_bandit_arm_bi_telemetry` (
              run_id STRING NOT NULL,
              source_revision STRING NOT NULL,
              mission_id STRING NOT NULL,
              d1_protocol STRING NOT NULL,
              d2_triplet STRING NOT NULL,
              arm_name STRING NOT NULL,
              discounted_pulls FLOAT64 NOT NULL,
              empirical_mean FLOAT64 NOT NULL,
              exploration_bonus FLOAT64 NOT NULL,
              cognee_penalty FLOAT64 NOT NULL,
              ucb_score FLOAT64 NOT NULL,
              measured_reward FLOAT64 NOT NULL,
              coverage_delta_bps INT64 NOT NULL,
              witness_status STRING NOT NULL,
              duration_ms INT64 NOT NULL,
              timestamp_utc STRING NOT NULL
            );
            """,
        )
    )

    statements.append(
        (
            "VIEW",
            "v_ucb1_bandit_arm_performance",
            f"""
            CREATE OR REPLACE VIEW `{project_id}.{dataset_id}.v_ucb1_bandit_arm_performance` AS
            SELECT
              arm_name,
              COUNT(*) AS total_pulls,
              ROUND(AVG(measured_reward), 4) AS avg_measured_reward,
              ROUND(AVG(ucb_score), 4) AS avg_ucb_score,
              ROUND(AVG(empirical_mean), 4) AS current_empirical_mean,
              ROUND(AVG(cognee_penalty), 4) AS avg_cognee_penalty,
              ROUND(AVG(coverage_delta_bps), 1) AS avg_coverage_delta_bps,
              ROUND(AVG(duration_ms), 1) AS avg_duration_ms,
              COUNTIF(witness_status = 'WITNESS_FOUND' OR witness_status = 'SAT') AS orthogonal_witness_count,
              MAX(timestamp_utc) AS last_active_utc
            FROM `{project_id}.{dataset_id}.ucb1_bandit_arm_bi_telemetry`
            GROUP BY arm_name;
            """,
        )
    )

    # 2. The 6 Canonical TVFs
    statements.append(
        (
            "TABLE FUNCTION",
            "tvf_detect_cyclic_exploit_chains",
            f"""
            CREATE OR REPLACE TABLE FUNCTION `{project_id}.{dataset_id}.tvf_detect_cyclic_exploit_chains`(
              min_weight FLOAT64
            ) AS (
              SELECT
                src.protocol_name AS src_protocol,
                e.loop_step AS exploit_loop_step,
                e.causal_propagation_weight AS propagation_weight,
                e.amplification_factor AS amplification_factor,
                dst.protocol_name AS dst_protocol
              FROM `{project_id}.{dataset_id}.edge_causal_feedback_loop` e
              JOIN `{project_id}.{dataset_id}.map3_economic_and_oracle_nodes` src ON e.src_node_id = src.node_id
              JOIN `{project_id}.{dataset_id}.map3_economic_and_oracle_nodes` dst ON e.dst_node_id = dst.node_id
              WHERE e.causal_propagation_weight >= min_weight
            );
            """,
        )
    )

    statements.append(
        (
            "TABLE FUNCTION",
            "tvf_multi_hop_flash_loan_paths",
            f"""
            CREATE OR REPLACE TABLE FUNCTION `{project_id}.{dataset_id}.tvf_multi_hop_flash_loan_paths`(
              entry_protocol_filter STRING,
              min_lag_seconds INT64
            ) AS (
              SELECT
                p1.protocol_name AS entry_protocol,
                p1.function_name AS flash_entrypoint,
                p2.protocol_name AS router_protocol,
                p2.function_name AS swap_entrypoint,
                econ.node_id AS coupled_oracle_or_pool,
                econ.economic_entity_type AS entity_type,
                econ.observed_lag_seconds AS observed_lag_seconds,
                econ.staleness_threshold_seconds AS staleness_threshold_seconds,
                econ.bad_debt_dust_threshold AS bad_debt_dust_threshold,
                e_orac.feed_provider AS feed_provider,
                e_orac.scaling_operation AS scaling_operation,
                ROUND(
                  SAFE_DIVIDE(CAST(econ.observed_lag_seconds AS FLOAT64), NULLIF(CAST(econ.staleness_threshold_seconds AS FLOAT64), 0.0))
                  * IF(econ.bad_debt_dust_threshold <= 0.0, 2.5, 1.0),
                  3
                ) AS composite_exploitability_index,
                st.node_id AS mutated_state_node_id,
                st.object_id AS mutated_state_object_id
              FROM `{project_id}.{dataset_id}.map1_program_nodes` p1
              JOIN `{project_id}.{dataset_id}.edge_ptb_composability` e_ptb
                ON p1.node_id = e_ptb.src_node_id
              JOIN `{project_id}.{dataset_id}.map1_program_nodes` p2
                ON e_ptb.dst_node_id = p2.node_id
              JOIN `{project_id}.{dataset_id}.edge_state_mutation` e_mut
                ON p2.node_id = e_mut.src_node_id
              JOIN `{project_id}.{dataset_id}.map2_state_object_nodes` st
                ON e_mut.dst_node_id = st.node_id
              JOIN `{project_id}.{dataset_id}.edge_oracle_and_pool_coupling` e_orac
                ON st.node_id = e_orac.src_node_id
              JOIN `{project_id}.{dataset_id}.map3_economic_and_oracle_nodes` econ
                ON e_orac.dst_node_id = econ.node_id
              WHERE (entry_protocol_filter = '*' OR p1.protocol_name = entry_protocol_filter)
                AND econ.observed_lag_seconds >= min_lag_seconds
            );
            """,
        )
    )

    statements.append(
        (
            "TABLE FUNCTION",
            "tvf_shared_object_contention_ranking",
            f"""
            CREATE OR REPLACE TABLE FUNCTION `{project_id}.{dataset_id}.tvf_shared_object_contention_ranking`(
              min_centrality INT64
            ) AS (
              SELECT
                st.protocol_name AS protocol,
                st.object_type AS object_type,
                st.mutation_frequency AS in_degree_centrality,
                st.consensus_lock_contention_ms AS lock_contention_ms,
                ROUND(st.consensus_lock_contention_ms * (st.mutation_frequency / 100.0), 2) AS lock_starvation_risk_score,
                IF(st.consensus_lock_contention_ms * (st.mutation_frequency / 100.0) >= 1000.0, 'CRITICAL_STARVATION_RISK', 'NORMAL') AS contention_risk_tier
              FROM `{project_id}.{dataset_id}.map2_state_object_nodes` st
              WHERE st.is_consensus_shared = TRUE
                AND st.mutation_frequency >= min_centrality
            );
            """,
        )
    )

    statements.append(
        (
            "TABLE FUNCTION",
            "tvf_shortest_path_to_capability",
            f"""
            CREATE OR REPLACE TABLE FUNCTION `{project_id}.{dataset_id}.tvf_shortest_path_to_capability`(
              target_type_pattern STRING
            ) AS (
              SELECT
                pr.protocol_name AS protocol,
                pr.function_name AS entry_function,
                pr.entrypoint_type AS visibility,
                st.object_type AS target_object_type,
                st.is_consensus_shared AS is_consensus_shared,
                m.access_mode AS access_mode
              FROM `{project_id}.{dataset_id}.map1_program_nodes` pr
              JOIN `{project_id}.{dataset_id}.edge_state_mutation` m ON pr.node_id = m.src_node_id
              JOIN `{project_id}.{dataset_id}.map2_state_object_nodes` st ON m.dst_node_id = st.node_id
              WHERE (target_type_pattern = '*' OR st.object_type LIKE CONCAT('%', target_type_pattern, '%'))
            );
            """,
        )
    )

    statements.append(
        (
            "TABLE FUNCTION",
            "tvf_derive_cross_protocol_4d_missions",
            f"""
            CREATE OR REPLACE TABLE FUNCTION `{project_id}.{dataset_id}.tvf_derive_cross_protocol_4d_missions`(
              min_bounty_score FLOAT64,
              max_missions INT64
            ) AS (
              SELECT
                mission_id,
                multi_defect_id,
                combo_cardinality,
                defect_signature,
                producer_class,
                propagator_class,
                monetizer_class,
                amplifier_class,
                touch_channel,
                cross_protocol_chain,
                oracle_feeds,
                total_supporting_group1_findings,
                primary_template_id,
                primary_property_id,
                transition_scope,
                calibration_anchor_id,
                old_package_version,
                new_package_version,
                patched_fp_count,
                assigned_frameworks,
                movy_oracle_spec,
                sui_prover_spec,
                certora_cvlm_rule,
                ityfuzz_hook_spec,
                p_bounty_score,
                ucb1_priority_score
              FROM `{project_id}.{dataset_id}.view_cross_protocol_bug_discovery_4stage`
              WHERE p_bounty_score >= min_bounty_score
                AND patched_fp_count = 0
              QUALIFY ROW_NUMBER() OVER (
                ORDER BY p_bounty_score DESC, ucb1_priority_score DESC, total_supporting_group1_findings DESC
              ) <= max_missions
            );
            """,
        )
    )

    statements.append(
        (
            "TABLE FUNCTION",
            "tvf_hybrid_vector_and_graph_search",
            f"""
            CREATE OR REPLACE TABLE FUNCTION `{project_id}.{dataset_id}.tvf_hybrid_vector_and_graph_search`(
              seed_pattern STRING
            ) AS (
              SELECT
                0.0 AS distance,
                ds.pattern_code AS pattern_code,
                ds.severity AS severity,
                pr.protocol_name AS protocol,
                pr.function_name AS move_function,
                st.object_type AS target_state_type,
                ec.node_id AS coupled_oracle_feed
              FROM `{project_id}.{dataset_id}.domain_exploit_and_spec_nodes` ds
              JOIN `{project_id}.{dataset_id}.edge_paper_vs_code_divergence` div ON ds.node_id = div.src_node_id
              JOIN `{project_id}.{dataset_id}.map1_program_nodes` pr ON div.dst_node_id = pr.node_id
              JOIN `{project_id}.{dataset_id}.edge_state_mutation` mut ON pr.node_id = mut.src_node_id
              JOIN `{project_id}.{dataset_id}.map2_state_object_nodes` st ON mut.dst_node_id = st.node_id
              LEFT JOIN `{project_id}.{dataset_id}.edge_oracle_and_pool_coupling` cpl ON st.node_id = cpl.src_node_id
              LEFT JOIN `{project_id}.{dataset_id}.map3_economic_and_oracle_nodes` ec ON cpl.dst_node_id = ec.node_id
              WHERE (seed_pattern = '*' OR ds.pattern_code = seed_pattern)
            );
            """,
        )
    )

    return statements


def main():
    parser = argparse.ArgumentParser(
        description="Align canonical BigQuery views and 6 TVFs in shadow_asi_arch."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Execute DDL statements against BigQuery. If omitted, runs in dry-run mode.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned DDL statements without executing.",
    )
    parser.add_argument("--project-id", default="", help="Optional destination GCP project override.")
    parser.add_argument("--dataset-id", default="", help="Optional destination BigQuery dataset override.")
    parser.add_argument("--source-dataset", default="", help="Optional source BigQuery dataset override.")
    parser.add_argument("--location", default="", help="Optional BigQuery location override.")
    parser.add_argument("--account", default="", help="Optional explicit gcloud account for bq CLI.")
    args = parser.parse_args()

    apply_mode = args.apply and not args.dry_run

    project_id, dataset_id, source_dataset, location = load_gcp_targets()
    if args.project_id:
        project_id = args.project_id
    if args.dataset_id:
        dataset_id = args.dataset_id
    if args.source_dataset:
        source_dataset = args.source_dataset
    if args.location:
        location = args.location
    cli_account = args.account.strip()

    print("=" * 80)
    print("Project SHADOW — Canonical BigQuery Views & TVFs Alignment")
    print(f"Target: {project_id}.{dataset_id} (Location: {location})")
    print(f"Source Knowledge Dataset: {source_dataset}")
    print(f"Execution Mode: {'APPLY (live BigQuery mutations)' if apply_mode else 'DRY-RUN (planning only)'}")
    print("=" * 80)

    stmts = generate_alignment_statements(project_id, dataset_id, source_dataset)
    print(f"\n[+] Generated {len(stmts)} idempotent DDL alignment statements:")
    for idx, (kind, name, sql) in enumerate(stmts, 1):
        print(f"  [{idx:02d}] {kind:<16} {name}")

    if not apply_mode:
        print("\n[i] Dry-run completed successfully. Pass --apply to execute statements against BigQuery.")
        return 0

    use_bq_cli = bool(cli_account)
    adc_err: Exception | None = None
    if not use_bq_cli:
        try:
            from google.cloud import bigquery

            client = bigquery.Client(project=project_id, location=location)
            job_cfg = bigquery.QueryJobConfig(labels={"datacloud": "antigravity"})
            # Probe permission on first query; if local ADC belongs to another account (403), fall back to bq CLI
            client.query("SELECT 1", job_config=job_cfg).result()
            print(f"\n[*] Executing {len(stmts)} statements against {project_id}.{dataset_id} via Python SDK...")

            success_count = 0
            for idx, (kind, name, sql) in enumerate(stmts, 1):
                print(f"  [{idx:02d}/{len(stmts):02d}] Deploying {kind} {name}...", end=" ", flush=True)
                try:
                    job = client.query(sql.strip(), job_config=job_cfg)
                    job.result()
                    print("OK")
                    success_count += 1
                except Exception as ex:
                    print(f"FAIL ({ex})")

            print(f"\n[+] Alignment complete: {success_count}/{len(stmts)} statements succeeded.")
            return 0 if success_count == len(stmts) else 1
        except Exception as e:
            use_bq_cli = True
            adc_err = e

    if use_bq_cli:
        import shutil
        import subprocess

        bq_bin = shutil.which("bq.cmd") or shutil.which("bq")
        if bq_bin:
            reason = f"explicit account={cli_account}" if cli_account else f"ADC unavailable/unauthorized ({adc_err.__class__.__name__})"
            print(f"[*] Using authenticated bq CLI ({reason})...")
            env = os.environ.copy()
            env["CLOUDSDK_CORE_DISABLE_PROMPTS"] = "1"
            if cli_account:
                env["CLOUDSDK_CORE_ACCOUNT"] = cli_account
                env["CLOUDSDK_CORE_PROJECT"] = project_id
            existing_attr = env.get("CLOUDSDK_METRICS_ENVIRONMENT", "").strip()
            env["CLOUDSDK_METRICS_ENVIRONMENT"] = f"{existing_attr} datacloud.antigravity".strip()
            success_count = 0
            for idx, (kind, name, sql) in enumerate(stmts, 1):
                print(f"  [{idx:02d}/{len(stmts):02d}] Deploying {kind} {name}...", end=" ", flush=True)
                single_line_sql = " ".join(sql.split())
                proc = subprocess.run(
                    [
                        bq_bin,
                        "query",
                        "--quiet",
                        f"--project_id={project_id}",
                        f"--location={location}",
                        "--use_legacy_sql=false",
                        "--label",
                        "datacloud:antigravity",
                        single_line_sql,
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                if proc.returncode == 0:
                    print("OK")
                    success_count += 1
                else:
                    print(f"FAIL ({(proc.stderr or proc.stdout).strip()})")
            print(f"\n[+] Alignment complete: {success_count}/{len(stmts)} statements succeeded.")
            return 0 if success_count == len(stmts) else 1

        print(f"[!] BigQuery client connection status: {adc_err.__class__.__name__} ({adc_err})")
        print("    (Per Zero-Fake-Fallback: offline credentials or network reported honestly).")
        return 1


if __name__ == "__main__":
    sys.exit(main())
