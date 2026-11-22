"""Persistent edge recall and feedback, independent of GPU/Neo4j availability.

This selects work; it does not claim to execute a framework. A replacement node
must use the same authoritative memory directory, not a divergent local copy.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .sophia_episodic_memory import SophiaEpisodicMemory
from .cognee_ecl_feedback import CogneeEclFeedbackEngine
from .graphnosis_engine import GraphnosisEngine


@dataclass(frozen=True)
class RoleBinding:
    logical_role: str
    node_id: str
    authoritative_writer: str
    replacement_for: str | None = None


@dataclass(frozen=True)
class RecoveryMission:
    mission_id: str
    topology: str
    invariant_id: str
    package_digest: str
    strategy_arm: str
    policy_version: str
    tool_version: str
    checkpoint: int

    def cache_key(self) -> str:
        # Changes in package, policy, tool or pinned state invalidate recall.
        identity = json.dumps(asdict(self), sort_keys=True)
        return SophiaEpisodicMemory.compute_topology_hash(identity, self.invariant_id, self.package_digest)

    def arm_key(self) -> str:
        return json.dumps([self.strategy_arm, self.package_digest, self.policy_version,
                           self.tool_version, self.checkpoint], separators=(",", ":"))


class EdgeRecoveryLoop:
    """One writer holds the directory lock for its entire lifetime.

    A crashed writer leaves a lock that requires explicit operator recovery.
    This is intentional: a remote outage must not create a second writer.
    """

    def __init__(self, memory_dir: str | Path, binding: RoleBinding):
        if not binding.node_id or binding.node_id != binding.authoritative_writer:
            raise ValueError("node is not the configured authoritative writer")
        self.binding = binding
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.memory_dir / "edge_recovery.writer.lock"
        self.lock_fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        self.closed = False
        try:
            os.write(self.lock_fd, json.dumps(asdict(binding)).encode())
            self.sophia = SophiaEpisodicMemory(str(self.memory_dir / "asi_arch_memory.db"))
            self.cognee = CogneeEclFeedbackEngine(str(self.memory_dir / "cognee_feedback.json"))
            self.graphnosis = GraphnosisEngine(str(self.memory_dir / "graphnosis.gai"))
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.closed:
            return
        if hasattr(self, "sophia"):
            self.sophia.close()
        os.close(self.lock_fd)
        self.lock_path.unlink()
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def select(self, missions: list[RecoveryMission]) -> dict[str, Any]:
        if self.closed:
            raise RuntimeError("recovery loop is closed")
        decisions = []
        for mission in missions:
            skip, episode, _ = self.sophia.should_skip_mission(mission.cache_key(), mission.invariant_id)
            decisions.append({"mission_id": mission.mission_id, "skip": skip,
                              "episode_id": episode.episode_id if episode else None,
                              "penalty": max(-0.4, min(0.0, self.cognee.get_penalty_for_arm(mission.arm_key())))})
        eligible = [d for d in decisions if not d["skip"]]
        selected = max(eligible, key=lambda d: d["penalty"])["mission_id"] if eligible else None
        return {"binding": asdict(self.binding), "selected_mission_id": selected,
                "execution_status": "not_executed", "decisions": decisions}

    def record(self, mission: RecoveryMission, result: dict[str, Any]) -> dict[str, Any]:
        if self.closed:
            raise RuntimeError("recovery loop is closed")
        # A timeout, crash, or malformed result is never negative semantic evidence.
        if (result.get("execution_status") not in ("SUCCESS", "Completed")
                or result.get("property_status") not in ("CONTRADICTED", "FALSIFIED_FALSE_POSITIVE")
                or not result.get("evidence_uri")):
            return {"recorded": False, "reason": "completed refutation with evidence required"}
        episode = self.sophia.record_episode(
            mission.cache_key(), mission.invariant_id, mission.mission_id,
            "dead_end_refuted", 0.0,
            json.dumps({"evidence_uri": result["evidence_uri"], "binding": asdict(self.binding)}),
            tokens_saved_estimate=0,
            package_digest=mission.package_digest,
            tool_version=mission.tool_version,
            source_ref="edge_recovery_loop",
        )
        feedback = self.cognee.process_result(result, mission.arm_key())
        # Existing Cognee owns the data format. Bound its consumed policy value;
        # historical cumulative values remain available for forensic comparison.
        return {"recorded": True, "episode_id": episode.episode_id, "feedback": feedback}

    def invalidate_upgrade(self, old_digest: str, new_digest: str) -> dict[str, Any]:
        if self.closed:
            raise RuntimeError("recovery loop is closed")
        if not old_digest or not new_digest or old_digest == new_digest:
            raise ValueError("distinct package digests required")
        self.graphnosis.add_node(old_digest, "Package", old_digest, package_version=old_digest)
        self.graphnosis.add_node(new_digest, "Package", new_digest, package_version=new_digest)
        stale = self.graphnosis.trigger_upgrade_cascade(old_digest, new_digest)
        sophia_stale = self.sophia.invalidate_upgrade(old_digest, new_digest)
        if not self.graphnosis.save_engram():
            raise OSError("graph upgrade persistence failed")
        return {"old_digest": old_digest, "new_digest": new_digest, "stale_assertions": stale,
                "sophia_stale_episodes": sophia_stale,
                "recall_invalidation": "package_digest changes cache and arm keys; old episodes retained"}
