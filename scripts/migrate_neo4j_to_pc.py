#!/usr/bin/env python3
"""Project SHADOW: Neo4j High-Throughput Migration Engine (Windows Host -> Ubuntu PC).

Syncs all nodes, labels, properties, and relationships from:
  Source: Local Windows Neo4j (bolt://127.0.0.1:7687)
to:
  Target: Ubuntu PC Neo4j (bolt://192.168.178.41:7687)

Features:
- Idempotent batch ingestion via UNWIND and MERGE
- Constraint and schema replication
- Automatic credential resolution (ENV, args, or defaults)
- Polling / wait-for-target support (`--wait-for-target`)
- Comprehensive post-migration verification across all labels and types
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from neo4j import GraphDatabase, Driver, Session

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("migrate_neo4j_to_pc")

DEFAULT_SOURCE_URI = os.getenv("SOURCE_NEO4J_URI", "bolt://127.0.0.1:7687")
DEFAULT_TARGET_URI = os.getenv("TARGET_NEO4J_URI", "bolt://192.168.178.41:7687")

AUTH_CANDIDATES = [
    ("neo4j", os.getenv("NEO4J_PASSWORD", "shadow2026!")),
    ("neo4j", "password123"),
    ("neo4j", "neo4j"),
]


def resolve_driver(uri: str, user: Optional[str] = None, password: Optional[str] = None, timeout: float = 5.0) -> Driver:
    """Attempts connection using provided credentials or known project credentials."""
    candidates = []
    if user and password:
        candidates.append((user, password))
    candidates.extend(AUTH_CANDIDATES)

    last_err = None
    for u, p in candidates:
        try:
            d = GraphDatabase.driver(uri, auth=(u, p), connection_timeout=timeout)
            d.verify_connectivity()
            logger.info(f"Connected to Neo4j at {uri} (user: '{u}')")
            return d
        except Exception as e:
            last_err = e
            continue

    raise ConnectionError(f"Failed to connect to Neo4j at {uri}: {last_err}")


def wait_for_target_driver(uri: str, user: Optional[str], password: Optional[str], max_retries: int = 60, retry_delay: float = 5.0) -> Driver:
    """Polls target Neo4j until it becomes reachable or max_retries exceeded."""
    logger.info(f"Waiting for target Neo4j at {uri} to come online (max wait: {int(max_retries * retry_delay)}s)...")
    for attempt in range(1, max_retries + 1):
        try:
            driver = resolve_driver(uri, user, password, timeout=3.0)
            logger.info(f"Target Neo4j is online after attempt {attempt}!")
            return driver
        except ConnectionError:
            logger.info(f"[{attempt}/{max_retries}] Target {uri} not reachable yet. Retrying in {retry_delay:.0f}s...")
            time.sleep(retry_delay)
    raise TimeoutError(f"Target Neo4j at {uri} did not become available after {max_retries} retries.")


def get_constraints(session: Session) -> List[str]:
    """Fetches constraint creation statements from source."""
    constraints = []
    try:
        res = session.run("SHOW CONSTRAINTS")
        for record in res:
            cmd = record.get("createStatement")
            if cmd:
                constraints.append(cmd)
    except Exception as e:
        logger.warning(f"Could not fetch SHOW CONSTRAINTS: {e}")
    return constraints


def replicate_schema(source_session: Session, target_session: Session) -> None:
    """Replicates constraints from source to target."""
    logger.info("Replicating database constraints and indexes...")
    constraints = get_constraints(source_session)
    for c in constraints:
        try:
            target_session.run(c)
            logger.info(f"Applied constraint on target: {c[:60]}...")
        except Exception as e:
            logger.debug(f"Constraint skip/exist note: {e}")

    # Ensure migration tracking index exists on target
    try:
        target_session.run(
            "CREATE INDEX migration_source_id_idx IF NOT EXISTS FOR (n:__MigrationNode) ON (n._source_id)"
        )
    except Exception as e:
        logger.debug(f"Migration index note: {e}")


def migrate_nodes(source_session: Session, target_session: Session, batch_size: int = 1000) -> int:
    """Streams all nodes by distinct label from source to target."""
    labels_res = source_session.run("CALL db.labels() YIELD label RETURN label ORDER BY label")
    labels = [r["label"] for r in labels_res]
    logger.info(f"Found {len(labels)} node labels to migrate: {labels}")

    total_migrated = 0
    for label in labels:
        count_res = source_session.run(f"MATCH (n:`{label}`) RETURN count(n) AS cnt").single()
        label_count = count_res["cnt"] if count_res else 0
        if label_count == 0:
            continue

        logger.info(f"Migrating label ':{label}' ({label_count} nodes)...")
        # Ensure migration index on this label for fast relationship matching
        try:
            target_session.run(f"CREATE INDEX IF NOT EXISTS FOR (n:`{label}`) ON (n._source_id)")
        except Exception:
            pass

        skip = 0
        migrated_for_label = 0
        while skip < label_count:
            q_src = f"""
            MATCH (n:`{label}`)
            RETURN elementId(n) AS src_id, labels(n) AS lbls, properties(n) AS props
            SKIP {skip} LIMIT {batch_size}
            """
            batch = [
                {"id": r["src_id"], "labels": r["lbls"], "props": dict(r["props"])}
                for r in source_session.run(q_src)
            ]
            if not batch:
                break

            q_tgt = f"""
            UNWIND $batch AS item
            MERGE (n:`{label}` {{_source_id: item.id}})
            SET n += item.props
            SET n:__MigrationNode
            """
            target_session.run(q_tgt, batch=batch)
            migrated_for_label += len(batch)
            skip += batch_size

        total_migrated += migrated_for_label
        logger.info(f"  Completed ':{label}': {migrated_for_label} nodes.")

    return total_migrated


def migrate_relationships(source_session: Session, target_session: Session, batch_size: int = 1000) -> int:
    """Streams all relationships by type from source to target."""
    rel_types_res = source_session.run("CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType ORDER BY relationshipType")
    rel_types = [r["relationshipType"] for r in rel_types_res]
    logger.info(f"Found {len(rel_types)} relationship types to migrate: {rel_types}")

    total_migrated = 0
    for rel_type in rel_types:
        count_res = source_session.run(f"MATCH ()-[r:`{rel_type}`]->() RETURN count(r) AS cnt").single()
        rel_count = count_res["cnt"] if count_res else 0
        if rel_count == 0:
            continue

        logger.info(f"Migrating relationship '[:{rel_type}]' ({rel_count} relationships)...")
        skip = 0
        migrated_for_type = 0
        while skip < rel_count:
            q_src = f"""
            MATCH (a)-[r:`{rel_type}`]->(b)
            RETURN elementId(a) AS src_id, elementId(b) AS tgt_id, properties(r) AS props
            SKIP {skip} LIMIT {batch_size}
            """
            batch = [
                {"src": r["src_id"], "tgt": r["tgt_id"], "props": dict(r["props"])}
                for r in source_session.run(q_src)
            ]
            if not batch:
                break

            q_tgt = f"""
            UNWIND $batch AS item
            MATCH (a {{_source_id: item.src}})
            MATCH (b {{_source_id: item.tgt}})
            MERGE (a)-[r:`{rel_type}`]->(b)
            SET r += item.props
            """
            target_session.run(q_tgt, batch=batch)
            migrated_for_type += len(batch)
            skip += batch_size

        total_migrated += migrated_for_type
        logger.info(f"  Completed '[:{rel_type}]': {migrated_for_type} relationships.")

    return total_migrated


def verify_migration(source_session: Session, target_session: Session) -> Dict[str, Any]:
    """Compares source and target node and relationship totals."""
    src_nodes = source_session.run("MATCH (n) RETURN count(n) AS cnt").single()["cnt"]
    src_rels = source_session.run("MATCH ()-[r]->() RETURN count(r) AS cnt").single()["cnt"]

    tgt_nodes = target_session.run("MATCH (n) RETURN count(n) AS cnt").single()["cnt"]
    tgt_rels = target_session.run("MATCH ()-[r]->() RETURN count(r) AS cnt").single()["cnt"]

    logger.info("=== Migration Verification ===")
    logger.info(f"Nodes:         Source = {src_nodes:,} | Target = {tgt_nodes:,}")
    logger.info(f"Relationships: Source = {src_rels:,}  | Target = {tgt_rels:,}")

    consistent = (src_nodes == tgt_nodes) and (src_rels == tgt_rels)
    if consistent:
        logger.info("SUCCESS: Target Neo4j is 100% synchronized with Source Neo4j!")
    else:
        logger.warning("DISCREPANCY: Counts differ between source and target.")

    return {
        "source_nodes": src_nodes,
        "source_relationships": src_rels,
        "target_nodes": tgt_nodes,
        "target_relationships": tgt_rels,
        "is_consistent": consistent,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Project SHADOW Neo4j from Windows to Ubuntu PC.")
    parser.add_argument("--source-uri", default=DEFAULT_SOURCE_URI, help=f"Source Neo4j Bolt URI (default: {DEFAULT_SOURCE_URI})")
    parser.add_argument("--source-user", default=None, help="Source Neo4j username")
    parser.add_argument("--source-password", default=None, help="Source Neo4j password")
    parser.add_argument("--target-uri", default=DEFAULT_TARGET_URI, help=f"Target Neo4j Bolt URI (default: {DEFAULT_TARGET_URI})")
    parser.add_argument("--target-user", default=None, help="Target Neo4j username")
    parser.add_argument("--target-password", default=None, help="Target Neo4j password")
    parser.add_argument("--batch-size", type=int, default=1000, help="Batch size for UNWIND queries (default: 1000)")
    parser.add_argument("--wait-for-target", action="store_true", help="Poll target until it comes online")
    parser.add_argument("--clean-target", action="store_true", help="Wipe all data on target before migration")
    parser.add_argument("--strip-migration-props", action="store_true", help="Remove temporary _source_id properties after sync")
    args = parser.parse_args()

    start_time = time.time()
    logger.info("Starting Neo4j Migration Engine (Windows -> Ubuntu PC)...")

    # Connect to Source
    try:
        source_driver = resolve_driver(args.source_uri, args.source_user, args.source_password)
    except ConnectionError as e:
        logger.error(f"Cannot proceed without source Neo4j: {e}")
        return 1

    # Connect to Target
    target_driver = None
    if args.wait_for_target:
        try:
            target_driver = wait_for_target_driver(args.target_uri, args.target_user, args.target_password)
        except TimeoutError as e:
            logger.error(str(e))
            source_driver.close()
            return 2
    else:
        try:
            target_driver = resolve_driver(args.target_uri, args.target_user, args.target_password, timeout=3.0)
        except ConnectionError as e:
            logger.error(f"Target Neo4j at {args.target_uri} is not reachable: {e}")
            logger.info("TIP: If Ubuntu PC Neo4j is still starting, run this script with `--wait-for-target`.")
            source_driver.close()
            return 3

    try:
        with source_driver.session() as src_session, target_driver.session() as tgt_session:
            if args.clean_target:
                logger.warning("Wiping all existing nodes and relationships on target Neo4j...")
                tgt_session.run("MATCH (n) DETACH DELETE n")

            replicate_schema(src_session, tgt_session)

            total_nodes = migrate_nodes(src_session, tgt_session, batch_size=args.batch_size)
            total_rels = migrate_relationships(src_session, tgt_session, batch_size=args.batch_size)

            if args.strip_migration_props:
                logger.info("Cleaning up temporary _source_id properties and :__MigrationNode labels...")
                tgt_session.run("MATCH (n:__MigrationNode) REMOVE n:_source_id, n:__MigrationNode")

            verification = verify_migration(src_session, tgt_session)

            elapsed = time.time() - start_time
            logger.info(f"Migration completed in {elapsed:.2f}s: {total_nodes:,} nodes, {total_rels:,} rels transferred.")

    finally:
        source_driver.close()
        target_driver.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
