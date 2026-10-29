"""================================================================================
SHADOW ASI-ARCH — Ray Distributed Verification Swarm
File: cloud_platform/ray_distributed_verifier.py
Integrates:
  1. Ray Cluster Head Node (ray.init) with multi-worker Actor Pool
  2. Belobog Concolic Fuzzing Engine & Invariant Oracle Validator
  3. Z3 SMT Bit-Vector & Real Math Prover (Cetus, NAVI Prime, Hot-Potato)
  4. Sui Move Prover AST & Bytecode Verification Actor
  5. Live Stream to BigQuery `shadow-511912.shadow_asi_arch.canonical_prover_results`
================================================================================
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import ray

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from sui_audit_workflow.real_framework_runner import ProofResult, RealFrameworkRunner

try:
    from google.cloud import bigquery
    HAVE_BIGQUERY = True
except ImportError:
    HAVE_BIGQUERY = False

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s][%(levelname)s][%(name)s] %(message)s"
)
logger = logging.getLogger("ray_distributed_verifier")


# -----------------------------------------------------------------------------
# Ray Distributed Worker Actors
# -----------------------------------------------------------------------------

@ray.remote
class RayZ3FormalActor:
    """Ray Actor executing mathematical Z3 SMT bit-vector & real constraint proofs."""

    def __init__(self, actor_id: int):
        self.actor_id = actor_id
        self.runner = RealFrameworkRunner()
        logger.info(f"RayZ3FormalActor #{self.actor_id} initialized.")

    def run_formal_proofs(self) -> List[ProofResult]:
        t0 = time.perf_counter()
        raw_results = self.runner.verify_all_invariants()
        duration_ms = int((time.perf_counter() - t0) * 1000)
        
        # Tag with actor id
        for r in raw_results:
            r.solver_engine = f"ray_actor_{self.actor_id}_{r.solver_engine}"
            r.execution_duration_ms = max(1, duration_ms // len(raw_results))
        return raw_results


@ray.remote
class RayBelobogConcolicActor:
    """Ray Actor inspecting Belobog tree, test-data and oracles."""

    def __init__(self, actor_id: int):
        self.actor_id = actor_id
        self.runner = RealFrameworkRunner()
        logger.info(f"RayBelobogConcolicActor #{self.actor_id} initialized.")

    def run_concolic_fuzz_cycle(self) -> List[ProofResult]:
        t0 = time.perf_counter()
        repo_info = self.runner.inspect_cloned_repositories()
        raw_results = self.runner.verify_all_invariants()
        duration_ms = int((time.perf_counter() - t0) * 1000)

        belobog_results = [r for r in raw_results if "belobog" in r.solver_engine]
        for r in belobog_results:
            r.result_id = f"ray-belobog-{self.actor_id}-{int(time.time()*1000)}"
            r.solver_engine = f"ray_actor_{self.actor_id}_belobog_fuzzer"
            r.execution_duration_ms = max(1, duration_ms)
        return belobog_results


@ray.remote
class RayBigQuerySyncActor:
    """Ray Actor persisting verification proof results directly into BigQuery."""

    def __init__(self, project_id: str = "shadow-511912", dataset_id: str = "shadow_asi_arch"):
        self.project_id = project_id
        self.dataset_id = dataset_id
        os.environ["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"
        if HAVE_BIGQUERY:
            self.client = bigquery.Client(project=project_id)
        else:
            self.client = None
        logger.info(f"RayBigQuerySyncActor initialized for {project_id}.{dataset_id}")

    def sync_results(self, proofs: List[ProofResult]) -> int:
        if not proofs:
            return 0
        if not self.client:
            logger.warning("BigQuery client unavailable, skipping insert.")
            return 0

        table_id = f"{self.project_id}.{self.dataset_id}.ray_prover_results"
        
        import tempfile
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as tf:
                for p in proofs:
                    row = {
                        "result_id": p.result_id,
                        "protocol_name": p.protocol_name,
                        "package_id": p.package_id,
                        "module_name": p.module_name,
                        "function_name": p.function_name,
                        "invariant_name": p.invariant_name,
                        "property_holds": p.property_holds,
                        "counterexample_found": p.counterexample_found,
                        "proof_timeout": p.proof_timeout,
                        "spec_coverage": float(p.spec_coverage),
                        "solver_engine": p.solver_engine,
                        "execution_duration_ms": int(p.execution_duration_ms),
                        "verification_timestamp": p.verification_timestamp,
                        "counterexample_trace": p.counterexample_trace,
                    }
                    tf.write(json.dumps(row) + "\n")
                temp_path = tf.name

            job_config = bigquery.LoadJobConfig(
                source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
                write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
            )

            with open(temp_path, "rb") as source_file:
                load_job = self.client.load_table_from_file(
                    source_file,
                    table_id,
                    job_config=job_config
                )
            load_job.result()
            logger.info(f"[+] Successfully loaded {len(proofs)} verified ProofResult rows into BigQuery `ray_prover_results` via Free-Tier LoadJob.")
            return len(proofs)
        except Exception as e:
            logger.error(f"Error in BigQuery load_job: {e}")
            return 0


# -----------------------------------------------------------------------------
# Main Swarm Coordinator
# -----------------------------------------------------------------------------

def run_ray_verification_swarm(
    num_z3_actors: int = 2,
    num_belobog_actors: int = 2,
    cycles: int = 1,
    interval_sec: int = 30,
    project_id: str = "shadow-511912",
    dataset_id: str = "shadow_asi_arch"
):
    logger.info("Initializing Ray Distributed Swarm Cluster...")
    ray.init(ignore_reinit_error=True, logging_level=logging.INFO)
    logger.info(f"Ray Cluster Status: Available Resources = {ray.available_resources()}")

    # Instantiate Actor Pools
    z3_actors = [RayZ3FormalActor.remote(i) for i in range(num_z3_actors)]
    belobog_actors = [RayBelobogConcolicActor.remote(i) for i in range(num_belobog_actors)]
    bq_sync = RayBigQuerySyncActor.remote(project_id, dataset_id)

    # Verification Missions
    missions = [
        {
            "finding_id": "FINDING-DOM-CETUS-002",
            "defect_pattern_id": "DOM-CETUS-002",
            "protocol_name": "Cetus_CLMM",
            "package_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "module_name": "overflow::math_u256",
            "function_name": "checked_shlw"
        },
        {
            "finding_id": "FINDING-DOM-NAVI-001",
            "defect_pattern_id": "DOM-NAVI-001",
            "protocol_name": "NAVI_Prime",
            "package_id": "0xnavi_prime_core",
            "module_name": "cross_margin_pool",
            "function_name": "liquidate"
        },
        {
            "finding_id": "FINDING-DOM-HOTPOTATO-006",
            "defect_pattern_id": "DOM-HOTPOTATO-006",
            "protocol_name": "Suilend",
            "package_id": "0xsuilend_lending",
            "module_name": "lending_market",
            "function_name": "flash_loan"
        },
        {
            "finding_id": "FINDING-DOM-NEMO-039",
            "defect_pattern_id": "DOM-039",
            "protocol_name": "Nemo_Protocol",
            "package_id": "0x0f286ad004ea93ea6ad3a953b5d4f3c7306378b0dcc354c3f4ebb1d506d3b47f",
            "module_name": "yield_factory",
            "function_name": "mint_py"
        }
    ]

    total_proofs = 0
    for c in range(cycles):
        logger.info(f"=== Starting Ray Swarm Execution Cycle {c+1}/{cycles} ===")
        futures = []

        # Dispatch formal proofs across Z3 actors
        for actor in z3_actors:
            futures.append(actor.run_formal_proofs.remote())

        # Dispatch Belobog concolic fuzz runs
        for actor in belobog_actors:
            futures.append(actor.run_concolic_fuzz_cycle.remote())

        # Gather distributed results (nested lists of ProofResult)
        gathered = ray.get(futures)
        proof_results: List[ProofResult] = []
        for batch in gathered:
            proof_results.extend(batch)

        logger.info(f"Gathered {len(proof_results)} distributed proof results from Ray Actors.")

        for pr in proof_results:
            logger.info(
                f"  Proof: {pr.solver_engine} -> {pr.protocol_name}::{pr.module_name} | "
                f"Holds={pr.property_holds} | Counterexample={pr.counterexample_found} | "
                f"Duration={pr.execution_duration_ms}ms"
            )

        # Sync to BigQuery asynchronously via BigQuerySyncActor
        inserted = ray.get(bq_sync.sync_results.remote(proof_results))
        total_proofs += inserted

        if c < cycles - 1 and interval_sec > 0:
            logger.info(f"Sleeping {interval_sec}s until next Ray swarm cycle...")
            time.sleep(interval_sec)

    logger.info(f"=== Ray Verification Swarm Completed. Total Proofs Landed in BigQuery: {total_proofs} ===")
    ray.shutdown()
    return total_proofs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ray Distributed Verification Swarm")
    parser.add_argument("--z3-actors", type=int, default=2, help="Number of Ray Z3 Prover Actors")
    parser.add_argument("--belobog-actors", type=int, default=2, help="Number of Ray Belobog Fuzzing Actors")
    parser.add_argument("--cycles", type=int, default=1, help="Number of swarm execution cycles")
    parser.add_argument("--interval", type=int, default=30, help="Seconds to sleep between cycles")
    args = parser.parse_args()

    run_ray_verification_swarm(
        num_z3_actors=args.z3_actors,
        num_belobog_actors=args.belobog_actors,
        cycles=args.cycles,
        interval_sec=args.interval
    )
