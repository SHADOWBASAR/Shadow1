"""Sophia III: SQLite Episodic Memory Engine for Jetson Orin Nano.

Provides sub-millisecond (< 0.2 ms) episodic recall:
- Key: SHA-256(ast_topology + invariant_id + package_digest)
- Negative-Cache (dead_end_refuted): skips 80-90% redundant explorations without calling LLM.
- Positive-Cache (verified_pattern): delivers verified proof trajectories for injection.
- Tracks tokens saved and cumulative verification statistics.
"""

from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .kuzu_cpg_engine import acquire_edge_writer_lock
except (ImportError, ValueError):
    try:
        from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
    except (ImportError, ValueError):
        from kuzu_cpg_engine import acquire_edge_writer_lock


@dataclass(frozen=True)
class SophiaMissionKey:
    """Canonical 6-tuple MissionKey matching Rust `storage_router.rs::SophiaMissionKey` (V13).

    Changing ANY of the 6 components produces a distinct cache key and forces re-evaluation
    while preserving historical episodic knowledge.
    """

    package_digest: str
    checkpoint_or_state_hash: str
    property_id: str
    object_type_binding_hash: str
    seed_corpus_digest: str
    tool_policy_version: str

    def canonical_string(self) -> str:
        return (
            f"v13_6tuple|pkg={self.package_digest.strip()}"
            f"|cp={self.checkpoint_or_state_hash.strip()}"
            f"|prop={self.property_id.strip()}"
            f"|obj={self.object_type_binding_hash.strip()}"
            f"|seed={self.seed_corpus_digest.strip()}"
            f"|policy={self.tool_policy_version.strip()}"
        )

    def compute_hash(self) -> str:
        return hashlib.sha256(self.canonical_string().encode("utf-8")).hexdigest()


@dataclass
class SophiaEpisode:
    episode_id: str
    topology_hash: str
    invariant_id: str
    target_descriptor: str
    verdict: str  # "candidate_flagged", "verified_pattern", "dead_end_refuted", "contradicted"
    confidence: float
    tokens_saved_estimate: int
    hit_count: int
    created_at: str
    notes: str
    cot_trajectory: Optional[str] = None
    negative_cache: int = 0


def _default_sophia_db_path() -> str:
    env_path = os.environ.get("SHADOW_SOPHIA_DB_PATH", "").strip()
    if env_path:
        return env_path
    return str(Path(__file__).resolve().parents[1] / "data" / "memory" / "asi_arch_memory.db")


class SophiaEpisodicMemory:
    """SQLite-backed episodic memory for Project SHADOW."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = str(db_path) if db_path else _default_sophia_db_path()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = Path(self.db_path).parent / "sophia_sqlite.writer.lock"
        self.init_db()
        self.conn = self._get_connection()

    def close(self) -> None:
        conn = getattr(self, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self.conn = None

    def __enter__(self) -> "SophiaEpisodicMemory":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # Enable WAL mode with NORMAL sync, 5s busy timeout, and manual/async checkpointing
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA wal_autocheckpoint=0;")
        return conn

    def init_db(self) -> None:
        """Create tables and performance indices."""
        with closing(self._get_connection()) as conn, conn:
            cur = conn.execute("PRAGMA table_info(sophia_episodes);")
            cols = {row[1] for row in cur.fetchall()}
            if cols and ("negative_cache" not in cols or "topology_hash" not in cols):
                raise ValueError(
                    "Existing Sophia schema requires an explicit migration; "
                    "episodic data was preserved"
                )
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sophia_episodes (
                    episode_id TEXT PRIMARY KEY,
                    topology_hash TEXT NOT NULL,
                    invariant_id TEXT NOT NULL,
                    target_descriptor TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    tokens_saved_estimate INTEGER NOT NULL DEFAULT 0,
                    hit_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    cot_trajectory TEXT,
                    negative_cache INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(topology_hash, invariant_id)
                );
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_sophia_lookup
                ON sophia_episodes (topology_hash, invariant_id);
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_sophia_verdict
                ON sophia_episodes (verdict, negative_cache);
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sophia_episode_provenance (
                    episode_id TEXT PRIMARY KEY,
                    package_digest TEXT NOT NULL DEFAULT '',
                    package_version TEXT NOT NULL DEFAULT '',
                    object_id TEXT NOT NULL DEFAULT '',
                    source_ref TEXT NOT NULL DEFAULT '',
                    tool_version TEXT NOT NULL DEFAULT '',
                    assertion_status TEXT NOT NULL DEFAULT 'CONFIRMED',
                    superseded_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
            """)

    @staticmethod
    def compute_topology_hash(ast_topology: str, invariant_id: str, package_digest: str = "mainnet") -> str:
        """Compute SHA-256(ast_topology + invariant_id + package_digest)."""
        hasher = hashlib.sha256()
        hasher.update(ast_topology.encode("utf-8"))
        hasher.update(b"::")
        hasher.update(invariant_id.encode("utf-8"))
        hasher.update(b"::")
        hasher.update(package_digest.encode("utf-8"))
        return hasher.hexdigest()

    @staticmethod
    def compute_mission_key_hash(mission_key: SophiaMissionKey) -> str:
        """Compute canonical SHA-256 hash of a V13 6-tuple SophiaMissionKey."""
        return mission_key.compute_hash()

    def lookup(
        self,
        topology_hash: str,
        invariant_id: str,
        *,
        include_stale: bool = False,
    ) -> Tuple[Optional[SophiaEpisode], float]:
        """Look up episode in sub-millisecond (< 0.2 ms), honoring STALE provenance invalidation."""
        t0 = time.perf_counter()
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                """
                SELECT e.*, COALESCE(p.assertion_status, '') AS prov_assertion_status
                FROM sophia_episodes e
                LEFT JOIN sophia_episode_provenance p ON e.episode_id = p.episode_id
                WHERE e.topology_hash = ? AND e.invariant_id = ?
                LIMIT 1;
                """,
                (topology_hash, invariant_id),
            )
        except sqlite3.OperationalError:
            cursor.execute(
                """
                SELECT *, '' AS prov_assertion_status FROM sophia_episodes
                WHERE topology_hash = ? AND invariant_id = ?
                LIMIT 1;
                """,
                (topology_hash, invariant_id),
            )
        row = cursor.fetchone()
        if row:
            prov_status = row["prov_assertion_status"] if "prov_assertion_status" in row.keys() else ""
            if prov_status == "STALE" and not include_stale:
                latency_ms = (time.perf_counter() - t0) * 1000.0
                return None, latency_ms
            # Increment hit count
            self.conn.execute(
                "UPDATE sophia_episodes SET hit_count = hit_count + 1 WHERE episode_id = ?;",
                (row["episode_id"],),
            )
            self.conn.commit()
            ep = SophiaEpisode(
                episode_id=row["episode_id"],
                topology_hash=row["topology_hash"],
                invariant_id=row["invariant_id"],
                target_descriptor=row["target_descriptor"],
                verdict=row["verdict"],
                confidence=row["confidence"],
                tokens_saved_estimate=row["tokens_saved_estimate"],
                hit_count=row["hit_count"] + 1,
                created_at=row["created_at"],
                notes=row["notes"],
                cot_trajectory=row["cot_trajectory"] if "cot_trajectory" in row.keys() else None,
                negative_cache=row["negative_cache"] if "negative_cache" in row.keys() else 0,
            )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return ep, latency_ms

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return None, latency_ms

    def lookup_by_mission_key(
        self,
        mission_key: SophiaMissionKey,
    ) -> Tuple[Optional[SophiaEpisode], float]:
        """Look up episode keyed by the full 6-tuple V13 SophiaMissionKey."""
        return self.lookup(mission_key.compute_hash(), mission_key.property_id)

    def record_episode(
        self,
        topology_hash: str,
        invariant_id: str,
        target_descriptor: str,
        verdict: str,
        confidence: float,
        notes: str,
        cot_trajectory: Optional[str] = None,
        tokens_saved_estimate: int = 0,
        *,
        package_digest: str = "",
        package_version: str = "",
        object_id: str = "",
        source_ref: str = "",
        tool_version: str = "",
        assertion_status: Optional[str] = None,
    ) -> SophiaEpisode:
        """Record or update an episode and its provenance under dedicated SQLite writer lock (decoupled from Kùzu L1)."""
        is_neg = 1 if verdict in ("dead_end_refuted", "contradicted") else 0
        ep_id = f"EP-{hashlib.sha256(f'{topology_hash}:{invariant_id}'.encode()).hexdigest()[:16].upper()}"
        created_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if assertion_status is None:
            if is_neg:
                prov_status = "CONTRADICTED"
            elif verdict == "verified_pattern":
                prov_status = "CONFIRMED"
            else:
                prov_status = "TESTED"
        else:
            prov_status = str(assertion_status)

        lock_path = Path(self.db_path).parent / "sophia_sqlite.writer.lock"
        with acquire_edge_writer_lock(lock_path):
            with closing(self._get_connection()) as conn, conn:
                conn.execute(
                    """
                    INSERT INTO sophia_episodes (
                        episode_id, topology_hash, invariant_id, target_descriptor,
                        verdict, confidence, tokens_saved_estimate, hit_count,
                        created_at, notes, cot_trajectory, negative_cache
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                    ON CONFLICT(topology_hash, invariant_id) DO UPDATE SET
                        verdict = excluded.verdict,
                        confidence = excluded.confidence,
                        notes = excluded.notes,
                        cot_trajectory = excluded.cot_trajectory,
                        negative_cache = excluded.negative_cache,
                        hit_count = hit_count + 1;
                    """,
                    (
                        ep_id, topology_hash, invariant_id, target_descriptor,
                        verdict, confidence, tokens_saved_estimate,
                        created_at, notes, cot_trajectory, is_neg,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO sophia_episode_provenance (
                        episode_id, package_digest, package_version, object_id,
                        source_ref, tool_version, assertion_status, superseded_by, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, '', ?)
                    ON CONFLICT(episode_id) DO UPDATE SET
                        package_digest = CASE WHEN excluded.package_digest != '' THEN excluded.package_digest ELSE sophia_episode_provenance.package_digest END,
                        package_version = CASE WHEN excluded.package_version != '' THEN excluded.package_version ELSE sophia_episode_provenance.package_version END,
                        object_id = CASE WHEN excluded.object_id != '' THEN excluded.object_id ELSE sophia_episode_provenance.object_id END,
                        source_ref = CASE WHEN excluded.source_ref != '' THEN excluded.source_ref ELSE sophia_episode_provenance.source_ref END,
                        tool_version = CASE WHEN excluded.tool_version != '' THEN excluded.tool_version ELSE sophia_episode_provenance.tool_version END,
                        assertion_status = excluded.assertion_status,
                        superseded_by = '',
                        updated_at = excluded.updated_at;
                    """,
                    (
                        ep_id,
                        str(package_digest or ""),
                        str(package_version or ""),
                        str(object_id or ""),
                        str(source_ref or "sophia_episodic_memory"),
                        str(tool_version or ""),
                        prov_status,
                        created_at,
                    ),
                )
                conn.commit()

        return SophiaEpisode(
            episode_id=ep_id,
            topology_hash=topology_hash,
            invariant_id=invariant_id,
            target_descriptor=target_descriptor,
            verdict=verdict,
            confidence=confidence,
            tokens_saved_estimate=tokens_saved_estimate,
            hit_count=1,
            created_at=created_at,
            notes=notes,
            cot_trajectory=cot_trajectory,
            negative_cache=is_neg,
        )

    def record_episode_for_mission_key(
        self,
        mission_key: SophiaMissionKey,
        target_descriptor: str,
        verdict: str,
        confidence: float,
        notes: str,
        cot_trajectory: Optional[str] = None,
        tokens_saved_estimate: int = 0,
        *,
        package_version: str = "",
        source_ref: str = "sophia_mission_key_v13",
        assertion_status: Optional[str] = None,
    ) -> SophiaEpisode:
        """Record an episode bound to the full 6-tuple V13 SophiaMissionKey."""
        return self.record_episode(
            topology_hash=mission_key.compute_hash(),
            invariant_id=mission_key.property_id,
            target_descriptor=target_descriptor,
            verdict=verdict,
            confidence=confidence,
            notes=notes,
            cot_trajectory=cot_trajectory,
            tokens_saved_estimate=tokens_saved_estimate,
            package_digest=mission_key.package_digest,
            package_version=package_version,
            object_id=mission_key.object_type_binding_hash,
            source_ref=source_ref,
            tool_version=mission_key.tool_policy_version,
            assertion_status=assertion_status,
        )

    def backfill_episode_provenance(self, db_path: Optional[str] = None) -> Dict[str, Any]:
        """Idempotently backfill missing `sophia_episode_provenance` rows for legacy episodes without overwriting existing data."""
        target_db = str(db_path) if db_path else self.db_path
        lock_path = Path(target_db).parent / "sophia_sqlite.writer.lock"
        now_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        with acquire_edge_writer_lock(lock_path):
            conn = sqlite3.connect(target_db, timeout=10.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
                conn.execute("PRAGMA busy_timeout=5000;")
                conn.execute("PRAGMA wal_autocheckpoint=0;")
                with conn:
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS sophia_episode_provenance (
                            episode_id TEXT PRIMARY KEY,
                            package_digest TEXT NOT NULL DEFAULT '',
                            package_version TEXT NOT NULL DEFAULT '',
                            object_id TEXT NOT NULL DEFAULT '',
                            source_ref TEXT NOT NULL DEFAULT '',
                            tool_version TEXT NOT NULL DEFAULT '',
                            assertion_status TEXT NOT NULL DEFAULT 'CONFIRMED',
                            superseded_by TEXT NOT NULL DEFAULT '',
                            updated_at TEXT NOT NULL
                        );
                        """
                    )
                    cols = [
                        row[1]
                        for row in conn.execute("PRAGMA table_info(sophia_episode_provenance);").fetchall()
                    ]
                    episodes_total = conn.execute("SELECT COUNT(*) FROM sophia_episodes;").fetchone()[0]
                    provenance_before = conn.execute("SELECT COUNT(*) FROM sophia_episode_provenance;").fetchone()[0]

                    col_exprs = {
                        "episode_id": "e.episode_id",
                        "package_digest": "'historical_unverified_digest'",
                        "package_version": "''",
                        "object_id": "''",
                        "source_ref": "'historical_unverified_digest'",
                        "tool_version": "'sophia_provenance_backfill_v1'",
                        "assertion_status": "'HYPOTHESIZED'",
                        "superseded_by": "''",
                        "updated_at": "COALESCE(NULLIF(e.created_at, ''), ?)",
                        "provenance_status": "'historical_unverified_digest'",
                        "source_kind": "'historical_unverified_digest'",
                    }
                    insert_cols = [c for c in cols if c in col_exprs]
                    select_parts = [col_exprs[c] for c in insert_cols]
                    params: Tuple[Any, ...] = (now_utc,) if "updated_at" in insert_cols else ()

                    conn.execute(
                        f"""
                        INSERT OR IGNORE INTO sophia_episode_provenance ({", ".join(insert_cols)})
                        SELECT {", ".join(select_parts)}
                        FROM sophia_episodes e
                        LEFT JOIN sophia_episode_provenance p ON p.episode_id = e.episode_id
                        WHERE p.episode_id IS NULL;
                        """,
                        params,
                    )
                    provenance_after = conn.execute("SELECT COUNT(*) FROM sophia_episode_provenance;").fetchone()[0]
            finally:
                conn.close()

        return {
            "db_path": target_db,
            "episodes_total": int(episodes_total),
            "provenance_before": int(provenance_before),
            "inserted_count": int(provenance_after - provenance_before),
            "provenance_after": int(provenance_after),
        }

    def should_skip_mission(self, topology_hash: str, invariant_id: str) -> Tuple[bool, Optional[SophiaEpisode], float]:
        """Check if mission is cached as dead_end_refuted or contradicted."""
        ep, ms = self.lookup(topology_hash, invariant_id)
        if ep and (ep.verdict == "dead_end_refuted" or ep.negative_cache == 1):
            return True, ep, ms
        return False, ep, ms

    def should_skip_mission_key(self, mission_key: SophiaMissionKey) -> Tuple[bool, Optional[SophiaEpisode], float]:
        """Check negative-cache skip using the full 6-tuple V13 SophiaMissionKey."""
        return self.should_skip_mission(mission_key.compute_hash(), mission_key.property_id)

    def invalidate_upgrade(
        self,
        old_package_digest: str,
        new_package_digest: str = "",
        *,
        object_id: Optional[str] = None,
    ) -> List[str]:
        """Mark provenance rows for `old_package_digest` as STALE without deleting episodic history."""
        old_dig = str(old_package_digest or "").strip()
        if not old_dig:
            return []
        new_dig = str(new_package_digest or "").strip()
        now_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        lock_path = Path(self.db_path).parent / "sophia_sqlite.writer.lock"

        with acquire_edge_writer_lock(lock_path):
            with closing(self._get_connection()) as conn, conn:
                if object_id:
                    rows = conn.execute(
                        """
                        SELECT episode_id FROM sophia_episode_provenance
                        WHERE package_digest = ? AND object_id = ? AND assertion_status != 'STALE';
                        """,
                        (old_dig, str(object_id)),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT episode_id FROM sophia_episode_provenance
                        WHERE package_digest = ? AND assertion_status != 'STALE';
                        """,
                        (old_dig,),
                    ).fetchall()
                stale_ids = [str(r[0]) for r in rows]
                for ep_id in stale_ids:
                    conn.execute(
                        """
                        UPDATE sophia_episode_provenance
                        SET assertion_status = 'STALE', superseded_by = ?, updated_at = ?
                        WHERE episode_id = ?;
                        """,
                        (new_dig, now_utc, ep_id),
                    )
                conn.commit()
        return stale_ids

    def get_statistics(self) -> Dict[str, Any]:
        """Return memory and provenance statistics."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM sophia_episodes;")
            total_episodes = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM sophia_episodes WHERE negative_cache = 1;")
            negative_cache_count = cursor.fetchone()[0]

            cursor.execute("SELECT SUM(tokens_saved_estimate * hit_count) FROM sophia_episodes;")
            total_tokens_saved = cursor.fetchone()[0] or 0

            cursor.execute("SELECT verdict, COUNT(*) FROM sophia_episodes GROUP BY verdict;")
            breakdown = dict(cursor.fetchall())

            try:
                provenance_count = cursor.execute(
                    "SELECT COUNT(*) FROM sophia_episode_provenance;"
                ).fetchone()[0]
                stale_count = cursor.execute(
                    "SELECT COUNT(*) FROM sophia_episode_provenance WHERE assertion_status = 'STALE';"
                ).fetchone()[0]
                historical_unverified_count = cursor.execute(
                    "SELECT COUNT(*) FROM sophia_episode_provenance WHERE package_digest = 'historical_unverified_digest';"
                ).fetchone()[0]
            except sqlite3.OperationalError:
                provenance_count = 0
                stale_count = 0
                historical_unverified_count = 0

        return {
            "total_episodes": total_episodes,
            "negative_cache_count": negative_cache_count,
            "total_tokens_saved": total_tokens_saved,
            "verdict_breakdown": breakdown,
            "provenance_count": provenance_count,
            "stale_count": stale_count,
            "historical_unverified_count": historical_unverified_count,
        }


def backfill_episode_provenance(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Convenience wrapper to idempotently backfill `sophia_episode_provenance` for a Sophia SQLite DB."""
    with SophiaEpisodicMemory(db_path=db_path) as memory:
        return memory.backfill_episode_provenance(db_path=db_path)


if __name__ == "__main__":
    memory = SophiaEpisodicMemory()
    print("Sophia III Episodic Memory initialized:", memory.get_statistics())
