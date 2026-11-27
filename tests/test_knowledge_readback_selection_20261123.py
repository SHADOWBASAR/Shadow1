"""An object-scoped Sophia invalidation must not discard a sibling's cache entry."""

from dataclasses import replace

from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory, SophiaMissionKey


def test_object_scoped_invalidation_changes_only_one_persisted_skip_decision(tmp_path):
    db = str(tmp_path / "episodes.sqlite")
    key = SophiaMissionKey(
        package_digest="fixture-rev-1",
        checkpoint_or_state_hash="fixture-checkpoint",
        property_id="fixture-property",
        object_type_binding_hash="object-a",
        seed_corpus_digest="fixture-corpus",
        tool_policy_version="fixture-policy",
    )
    sibling = replace(key, object_type_binding_hash="object-b")
    with SophiaEpisodicMemory(db) as writer:
        for binding in (key, sibling):
            writer.record_episode_for_mission_key(
                binding, target_descriptor="fixture", verdict="contradicted",
                confidence=1.0, notes="synthetic cache entry",
            )

    with SophiaEpisodicMemory(db) as reader:
        assert reader.should_skip_mission_key(key)[0] is True
        assert reader.should_skip_mission_key(sibling)[0] is True
        reader.invalidate_upgrade(key.package_digest, "fixture-rev-2", object_id=key.object_type_binding_hash)

    with SophiaEpisodicMemory(db) as reopened:
        skip, current, _ = reopened.should_skip_mission_key(key)
        assert skip is False and current is None
        assert reopened.should_skip_mission_key(sibling)[0] is True
        historical, _ = reopened.lookup(key.compute_hash(), key.property_id, include_stale=True)
        assert historical is not None and historical.verdict == "contradicted"
