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
        # Enable WAL mode for high concurrency and ultra-low latency
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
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
    ) -> Tuple[Optional[SophiaEpisode], float]:
        """Look up episode in sub-millisecond (< 0.2 ms). Returns (episode, latency_ms)."""
        t0 = time.perf_counter()
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT * FROM sophia_episodes
            WHERE topology_hash = ? AND invariant_id = ?
            LIMIT 1;
            """,
            (topology_hash, invariant_id),
        )
        row = cursor.fetchone()
        if row:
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
    ) -> SophiaEpisode:
        """Record or update an episode under dedicated SQLite writer lock (decoupled from Kùzu L1)."""
        is_neg = 1 if verdict in ("dead_end_refuted", "contradicted") else 0
        ep_id = f"EP-{hashlib.sha256(f'{topology_hash}:{invariant_id}'.encode()).hexdigest()[:16].upper()}"
        created_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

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
        )

    def should_skip_mission(self, topology_hash: str, invariant_id: str) -> Tuple[bool, Optional[SophiaEpisode], float]:
        """Check if mission is cached as dead_end_refuted or contradicted."""
        ep, ms = self.lookup(topology_hash, invariant_id)
        if ep and (ep.verdict == "dead_end_refuted" or ep.negative_cache == 1):
            return True, ep, ms
        return False, ep, ms

    def should_skip_mission_key(self, mission_key: SophiaMissionKey) -> Tuple[bool, Optional[SophiaEpisode], float]:
        """Check negative-cache skip using the full 6-tuple V13 SophiaMissionKey."""
        return self.should_skip_mission(mission_key.compute_hash(), mission_key.property_id)

    def get_statistics(self) -> Dict[str, Any]:
        """Return memory statistics."""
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

        return {
            "total_episodes": total_episodes,
            "negative_cache_count": negative_cache_count,
            "total_tokens_saved": total_tokens_saved,
            "verdict_breakdown": breakdown,
        }


if __name__ == "__main__":
    memory = SophiaEpisodicMemory()
    print("Sophia III Episodic Memory initialized:", memory.get_statistics())
