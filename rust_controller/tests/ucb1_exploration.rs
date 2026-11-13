use shadow_rust_controller::scheduler::{RewardAttribution, ToolArm, TrackedSelection, Ucb1Bandit};
use std::collections::HashSet;

fn bootstrapped_bandit() -> Ucb1Bandit {
    let mut bandit = Ucb1Bandit::default();
    for _ in ToolArm::all_arms() {
        let (arm, is_exploration) = bandit.select_arm_with_reason();
        assert!(is_exploration);
        bandit.update_reward(arm, 0.9);
    }
    bandit
}

fn bandit_with_one_least_pulled_arm() -> Ucb1Bandit {
    let mut bandit = bootstrapped_bandit();
    for &arm in ToolArm::all_arms().iter().skip(1) {
        bandit.update_reward(arm, 0.9);
        bandit.update_reward(arm, 0.9);
    }
    bandit
}

#[test]
fn reserve_tracks_selection_reasons_and_meets_the_quota() {
    let mut bandit = Ucb1Bandit::default();
    let mut exploration_count = 0;
    let mut explored_arms = HashSet::new();
    let mut saw_unreserved_least_pulled_arm = false;

    for step in 1..=1_000 {
        let (arm, is_exploration) = bandit.select_arm_with_reason();
        if is_exploration {
            exploration_count += 1;
            explored_arms.insert(arm);
        } else {
            let min_pulls = bandit.arms.values().map(|stats| stats.pulls).min().unwrap();
            saw_unreserved_least_pulled_arm |= bandit.arms[&arm].pulls == min_pulls;
        }

        bandit.update_reward(arm, 0.9);
        assert_eq!(bandit.total_steps, step);
        assert_eq!(bandit.reserve_pulls, exploration_count, "step {step}");
        assert!(exploration_count * 20 >= step * 3, "step {step}");
    }

    assert!(exploration_count >= 150);
    assert!(explored_arms.len() > 1);
    assert!(saw_unreserved_least_pulled_arm);
    println!(
        "Synthetic selections: {exploration_count}/1000 explorations across {} arms",
        explored_arms.len()
    );
}

#[test]
fn zero_and_full_reserve_preserve_initial_exploration() {
    let mut bandit = Ucb1Bandit::default();
    bandit.exploration_reserve_ratio = 0.0;
    for _ in ToolArm::all_arms() {
        let (arm, is_exploration) = bandit.select_arm_with_reason();
        assert!(is_exploration);
        bandit.update_reward(arm, 0.9);
    }

    let (arm, is_exploration) = bandit.select_arm_with_reason();
    assert!(!is_exploration);
    bandit.update_reward(arm, 0.9);
    assert_eq!(bandit.reserve_pulls, ToolArm::all_arms().len() as u64);

    bandit.exploration_reserve_ratio = 1.0;
    for _ in 0..20 {
        let (arm, is_exploration) = bandit.select_arm_with_reason();
        assert!(is_exploration);
        bandit.update_reward(arm, 0.9);
    }
    assert_eq!(bandit.reserve_pulls, ToolArm::all_arms().len() as u64 + 20);
}

#[test]
fn invalid_reserve_ratios_fail_explicitly_without_poisoning_selection_state() {
    use std::panic::{catch_unwind, AssertUnwindSafe};

    for ratio in [
        f64::NAN,
        f64::NEG_INFINITY,
        -f64::from_bits(1),
        f64::from_bits(1.0f64.to_bits() + 1),
        f64::INFINITY,
    ] {
        let mut bandit = Ucb1Bandit::default();
        bandit.exploration_reserve_ratio = ratio;
        let results = [
            catch_unwind(AssertUnwindSafe(|| {
                bandit.peek_arm_with_reason();
            })),
            catch_unwind(AssertUnwindSafe(|| {
                bandit.select_arm();
            })),
            catch_unwind(AssertUnwindSafe(|| {
                bandit.select_arm_with_reason();
            })),
            catch_unwind(AssertUnwindSafe(|| {
                bandit.select_arm_tracked();
            })),
        ];
        for result in results {
            let panic = result.expect_err("invalid ratio was accepted");
            let message = panic
                .downcast_ref::<String>()
                .map(String::as_str)
                .or_else(|| panic.downcast_ref::<&str>().copied())
                .unwrap_or("");
            assert!(message.contains("exploration_reserve_ratio"), "{message}");
        }
        let error = serde_json::to_string(&bandit).unwrap_err();
        assert!(error.to_string().contains("exploration_reserve_ratio"));

        bandit.exploration_reserve_ratio = 0.15;
        assert_eq!(bandit.cancel_pending_selections(ToolArm::all_arms()[0]), 0);
        let (arm, is_exploration) = bandit.select_arm_with_reason();
        assert!(is_exploration);
        bandit.update_reward(arm, 0.9);
        assert_eq!(bandit.reserve_pulls, 1);
    }
}

#[test]
fn deserialization_rejects_invalid_reserve_ratios_including_nonfinite_values() {
    use serde::de::{self, IntoDeserializer, Visitor};
    use serde::{Deserialize, Deserializer};

    enum SnapshotValue {
        Float(f64),
        Json(serde_json::Value),
    }

    impl<'de> IntoDeserializer<'de, de::value::Error> for SnapshotValue {
        type Deserializer = Self;

        fn into_deserializer(self) -> Self::Deserializer {
            self
        }
    }

    impl<'de> Deserializer<'de> for SnapshotValue {
        type Error = de::value::Error;

        fn deserialize_any<V>(self, visitor: V) -> Result<V::Value, Self::Error>
        where
            V: Visitor<'de>,
        {
            match self {
                Self::Float(value) => visitor.visit_f64(value),
                Self::Json(value) => value.deserialize_any(visitor).map_err(de::Error::custom),
            }
        }

        serde::forward_to_deserialize_any! {
            bool i8 i16 i32 i64 u8 u16 u32 u64 f32 f64 char str string
            bytes byte_buf option unit unit_struct newtype_struct seq tuple
            tuple_struct map struct enum identifier ignored_any
        }
    }

    fn deserialize_snapshot(ratio: f64) -> Result<Ucb1Bandit, de::value::Error> {
        let mut value = serde_json::to_value(Ucb1Bandit::default()).unwrap();
        let snapshot = value.as_object_mut().unwrap();
        snapshot.remove("selection_tracking");
        let fields = snapshot.clone().into_iter().map(|(name, value)| {
            let value = if name == "exploration_reserve_ratio" {
                SnapshotValue::Float(ratio)
            } else {
                SnapshotValue::Json(value)
            };
            (name, value)
        });
        Ucb1Bandit::deserialize(de::value::MapDeserializer::new(fields))
    }

    for ratio in [
        -0.0,
        0.0,
        f64::from_bits(1),
        f64::from_bits(1.0f64.to_bits() - 1),
        1.0,
    ] {
        assert_eq!(
            deserialize_snapshot(ratio)
                .unwrap()
                .exploration_reserve_ratio,
            ratio
        );
        let mut bandit = Ucb1Bandit::default();
        bandit.exploration_reserve_ratio = ratio;
        let serialized = serde_json::to_string(&bandit).unwrap();
        let restored: Ucb1Bandit = serde_json::from_str(&serialized).unwrap();
        assert!((0.0..=1.0).contains(&restored.exploration_reserve_ratio));
    }
    for ratio in [
        f64::NAN,
        f64::NEG_INFINITY,
        -f64::from_bits(1),
        f64::from_bits(1.0f64.to_bits() + 1),
        f64::INFINITY,
    ] {
        let error = deserialize_snapshot(ratio).unwrap_err();
        assert!(error.to_string().contains("exploration_reserve_ratio"));
    }

    for ratio in [
        -0.1,
        -f64::from_bits(1),
        f64::from_bits(1.0f64.to_bits() + 1),
        1.1,
    ] {
        let mut snapshot = serde_json::to_value(Ucb1Bandit::default()).unwrap();
        snapshot["exploration_reserve_ratio"] = serde_json::json!(ratio);
        let json = serde_json::to_string(&snapshot).unwrap();
        let error = serde_json::from_str::<Ucb1Bandit>(&json).unwrap_err();
        assert!(error.to_string().contains("exploration_reserve_ratio"));
    }
}

#[test]
fn mismatched_and_unselected_rewards_are_not_reserve_pulls() {
    let mut bandit = Ucb1Bandit::default();
    let (selected_arm, is_exploration) = bandit.select_arm_with_reason();
    assert!(is_exploration);
    let other_arm = *ToolArm::all_arms()
        .iter()
        .find(|&&arm| arm != selected_arm)
        .unwrap();

    bandit.update_reward(other_arm, 0.9);
    assert_eq!(bandit.reserve_pulls, 0);
    bandit.update_reward(selected_arm, 0.9);
    assert_eq!(bandit.reserve_pulls, 1);
    bandit.update_reward(selected_arm, 0.9);
    assert_eq!(bandit.reserve_pulls, 1);
    assert_eq!(bandit.total_steps, 3);
}

#[test]
fn arm_only_selector_records_the_same_reasons() {
    let mut bandit = Ucb1Bandit::default();
    bandit.exploration_reserve_ratio = 0.0;
    for _ in ToolArm::all_arms() {
        let arm = bandit.select_arm();
        bandit.update_reward(arm, 0.9);
    }

    let arm = bandit.select_arm();
    bandit.update_reward(arm, 0.9);
    assert_eq!(bandit.reserve_pulls, ToolArm::all_arms().len() as u64);
}

#[test]
fn missing_arms_are_initialized_before_unreserved_selection() {
    let mut bandit = bootstrapped_bandit();
    bandit.exploration_reserve_ratio = 0.0;
    bandit.arms.remove(&ToolArm::SuiMoveProver);

    let (arm, is_exploration) = bandit.select_arm_with_reason();
    assert_eq!(arm, ToolArm::SuiMoveProver);
    assert!(is_exploration);
    bandit.update_reward(arm, 0.3);
    assert_eq!(bandit.arms[&arm].pulls, 1);
    assert_eq!(bandit.reserve_pulls, ToolArm::all_arms().len() as u64 + 1);
}

#[test]
fn arm_only_updates_match_distinct_arms_out_of_order() {
    let mut bandit = Ucb1Bandit::default();
    let (first, first_reason) = bandit.select_arm_with_reason();
    let (second, second_reason) = bandit.select_arm_with_reason();
    assert_ne!(first, second);
    assert!(first_reason && second_reason);
    assert_eq!(
        bandit.update_reward_with_attribution(second, 0.9),
        RewardAttribution::Exploration
    );
    assert_eq!(
        bandit.update_reward_with_attribution(first, 0.9),
        RewardAttribution::Exploration
    );
    assert_eq!(bandit.reserve_pulls, 2);
    assert_eq!(bandit.total_steps, 2);
}

#[test]
fn conflicting_arm_only_selections_are_not_misattributed() {
    let mut bandit = bandit_with_one_least_pulled_arm();
    bandit.exploration_reserve_ratio = 0.0;
    let (arm, first_reason) = bandit.select_arm_with_reason();
    let tracked = bandit.select_arm_tracked();
    bandit.exploration_reserve_ratio = 1.0;
    let (same_arm, second_reason) = bandit.select_arm_with_reason();
    assert_eq!(arm, same_arm);
    assert!(!first_reason && second_reason && !tracked.is_exploration);

    let before = bandit.reserve_pulls;
    assert_eq!(
        bandit.update_reward_with_attribution(arm, 0.9),
        RewardAttribution::Ambiguous
    );
    assert_eq!(bandit.reserve_pulls, before);
    assert!(bandit.update_tracked_reward(tracked, 0.9));
    assert_eq!(bandit.reserve_pulls, before);
    assert_eq!(
        bandit.update_reward_with_attribution(arm, 0.9),
        RewardAttribution::Unmatched
    );
    assert_eq!(bandit.reserve_pulls, before);
}

#[test]
fn tracked_updates_distinguish_same_arm_reasons_in_either_order() {
    for exploration_first in [false, true] {
        let mut bandit = bandit_with_one_least_pulled_arm();
        bandit.exploration_reserve_ratio = 0.0;
        let ordinary = bandit.select_arm_tracked();
        bandit.exploration_reserve_ratio = 1.0;
        let exploration = bandit.select_arm_tracked();
        assert_eq!(ordinary.arm, exploration.arm);
        assert!(!ordinary.is_exploration && exploration.is_exploration);
        let before = bandit.reserve_pulls;

        let (first, second) = if exploration_first {
            (exploration, ordinary)
        } else {
            (ordinary, exploration)
        };
        assert!(bandit.update_tracked_reward(first, 0.9));
        assert_eq!(
            bandit.reserve_pulls,
            before + u64::from(first.is_exploration)
        );
        assert!(bandit.update_tracked_reward(second, 0.9));
        assert_eq!(bandit.reserve_pulls, before + 1);
        let completed_steps = bandit.total_steps;
        assert!(!bandit.update_tracked_reward(first, 0.9));
        assert_eq!(bandit.total_steps, completed_steps);
    }
}

#[test]
fn pending_selections_preserve_the_reserve_when_completed_out_of_order() {
    let mut bandit = bootstrapped_bandit();
    let mut expected_reserve = bandit.reserve_pulls;
    let mut explored_arms = HashSet::new();
    let mut selections = Vec::new();

    for _ in ToolArm::all_arms().len()..1_000 {
        let selection = bandit.select_arm_tracked();
        if selection.is_exploration {
            expected_reserve += 1;
            explored_arms.insert(selection.arm);
        }
        selections.push(selection);
        let selected_steps = bandit.total_steps + selections.len() as u64;
        assert!(expected_reserve * 20 >= selected_steps * 3);
    }

    for selection in selections
        .iter()
        .filter(|selection| !selection.is_exploration)
    {
        assert!(bandit.update_tracked_reward(*selection, 0.9));
    }
    for selection in selections
        .iter()
        .filter(|selection| selection.is_exploration)
    {
        assert!(bandit.update_tracked_reward(*selection, 0.9));
    }
    assert_eq!(bandit.total_steps, 1_000);
    assert_eq!(bandit.reserve_pulls, expected_reserve);
    assert!(bandit.reserve_pulls >= 150);
    assert!(explored_arms.len() > 1);
}

#[test]
fn concurrent_selections_share_one_reserve_budget() {
    let mut bandit = bootstrapped_bandit();
    let selections = std::thread::scope(|scope| {
        let bandit = &bandit;
        let handles: Vec<_> = (0..4)
            .map(|_| {
                scope.spawn(move || {
                    (0..64)
                        .map(|_| bandit.select_arm_tracked())
                        .collect::<Vec<_>>()
                })
            })
            .collect();
        handles
            .into_iter()
            .flat_map(|handle| handle.join().unwrap())
            .collect::<Vec<_>>()
    });
    let expected_reserve = bandit.reserve_pulls
        + selections
            .iter()
            .filter(|selection| selection.is_exploration)
            .count() as u64;
    for selection in selections.into_iter().rev() {
        assert!(bandit.update_tracked_reward(selection, 0.9));
    }
    assert_eq!(bandit.total_steps, 264);
    assert_eq!(bandit.reserve_pulls, expected_reserve);
    assert!(bandit.reserve_pulls * 20 >= bandit.total_steps * 3);
}

#[test]
fn tracked_mismatches_and_cancellations_do_not_record_rewards() {
    let mut bandit = Ucb1Bandit::default();
    let selection = bandit.select_arm_tracked();
    let mut other_bandit = Ucb1Bandit::default();
    let other_selection = other_bandit.select_arm_tracked();
    assert!(!other_bandit.update_tracked_reward(selection, 0.9));
    assert_eq!(other_bandit.total_steps, 0);

    let mut altered = selection;
    altered.is_exploration = !altered.is_exploration;
    assert!(!bandit.update_tracked_reward(altered, 0.9));
    assert_eq!(bandit.total_steps, 0);
    assert!(bandit.cancel_tracked_selection(selection));
    assert!(!bandit.update_tracked_reward(selection, 0.9));
    assert_eq!(bandit.total_steps, 0);
    assert!(other_bandit.update_tracked_reward(other_selection, 0.9));
}

#[test]
fn cloned_bandits_do_not_confuse_later_selections() {
    let mut original = Ucb1Bandit::default();
    let mut cloned = original.clone();
    let original_selection = original.select_arm_tracked();
    let cloned_selection = cloned.select_arm_tracked();
    assert_eq!(original_selection.arm, cloned_selection.arm);
    assert_eq!(
        original_selection.is_exploration,
        cloned_selection.is_exploration
    );

    assert!(!original.update_tracked_reward(cloned_selection, 0.9));
    assert!(!cloned.update_tracked_reward(original_selection, 0.9));
    assert!(original.update_tracked_reward(original_selection, 0.9));
    assert!(cloned.update_tracked_reward(cloned_selection, 0.9));
}

#[test]
fn peeking_and_cancelling_do_not_create_reserve_pulls() {
    let mut bandit = Ucb1Bandit::default();
    let preview = bandit.peek_arm_with_reason();
    assert_eq!(bandit.peek_arm_with_reason(), preview);
    assert_eq!(bandit.cancel_pending_selections(preview.0), 0);

    let (arm, _) = bandit.select_arm_with_reason();
    let tracked = bandit.select_arm_tracked();
    assert_eq!(bandit.cancel_pending_selections(arm), 1);
    assert_eq!(
        bandit.update_reward_with_attribution(arm, 0.9),
        RewardAttribution::Unmatched
    );
    assert_eq!(bandit.reserve_pulls, 0);
    assert!(bandit.update_tracked_reward(tracked, 0.9));
    assert_eq!(bandit.reserve_pulls, 1);
}

#[test]
fn serialized_selections_retain_their_reasons() {
    let mut bandit = bandit_with_one_least_pulled_arm();
    bandit.exploration_reserve_ratio = 0.0;
    let tracked = bandit.select_arm_tracked();
    bandit.exploration_reserve_ratio = 1.0;
    let (legacy_arm, legacy_reason) = bandit.select_arm_with_reason();
    assert_eq!(tracked.arm, legacy_arm);
    assert!(!tracked.is_exploration && legacy_reason);

    let snapshot = serde_json::to_string(&bandit).unwrap();
    let token = serde_json::to_string(&tracked).unwrap();
    let mut restored: Ucb1Bandit = serde_json::from_str(&snapshot).unwrap();
    let restored_token: TrackedSelection = serde_json::from_str(&token).unwrap();
    let before = restored.reserve_pulls;
    assert_eq!(
        restored.update_reward_with_attribution(legacy_arm, 0.9),
        RewardAttribution::Exploration
    );
    assert!(restored.update_tracked_reward(restored_token, 0.9));
    assert_eq!(restored.reserve_pulls, before + 1);
    assert_eq!(restored.total_steps, bandit.total_steps + 2);
}

#[test]
fn penalties_use_the_recorded_selection_reason() {
    let mut bandit = Ucb1Bandit::default();
    let (arm, is_exploration) = bandit.select_arm_with_reason();
    assert!(is_exploration);
    bandit.apply_cognee_fp_penalty(arm, 3);
    assert_eq!(bandit.reserve_pulls, 1);
    assert_eq!(bandit.arms[&arm].total_reward, -18.0);

    let other_arm = *ToolArm::all_arms()
        .iter()
        .find(|&&other| other != arm)
        .unwrap();
    bandit.penalize_arm(other_arm, 0.5);
    assert_eq!(bandit.reserve_pulls, 1);
    assert_eq!(bandit.arms[&other_arm].total_reward, -0.5);
}

#[test]
fn legacy_snapshot_roundtrip_retains_unverified_reserve_separately() {
    let bandit = bootstrapped_bandit();
    assert_eq!(bandit.unverified_legacy_reserve_pulls(), None);
    let mut snapshot = serde_json::to_value(&bandit).unwrap();
    snapshot
        .as_object_mut()
        .unwrap()
        .remove("selection_tracking");
    snapshot["reserve_pulls"] = serde_json::json!(1_000);
    snapshot["total_steps"] = serde_json::json!(1_000);

    let mut restored: Ucb1Bandit = serde_json::from_value(snapshot).unwrap();
    assert_eq!(restored.total_steps, 1_000);
    assert_eq!(restored.reserve_pulls, 0);
    assert_eq!(restored.unverified_legacy_reserve_pulls(), Some(1_000));
    for arm in ToolArm::all_arms() {
        assert_eq!(restored.arms[arm].pulls, bandit.arms[arm].pulls);
        assert_eq!(
            restored.arms[arm].total_reward,
            bandit.arms[arm].total_reward
        );
    }
    let (arm, is_exploration) = restored.select_arm_with_reason();
    assert!(is_exploration);
    restored.update_reward(arm, 0.9);

    let serialized = serde_json::to_value(&restored).unwrap();
    assert_eq!(serialized["reserve_pulls"], serde_json::json!(1));
    assert_eq!(
        serialized["selection_tracking"]["unverified_legacy_reserve_pulls"],
        serde_json::json!(1_000)
    );
    let roundtripped: Ucb1Bandit = serde_json::from_value(serialized).unwrap();
    assert_eq!(roundtripped.reserve_pulls, 1);
    assert_eq!(roundtripped.unverified_legacy_reserve_pulls(), Some(1_000));
    let serialized_again = serde_json::to_value(&roundtripped).unwrap();
    assert_eq!(
        serialized_again["selection_tracking"]["unverified_legacy_reserve_pulls"],
        serde_json::json!(1_000)
    );
}

#[test]
fn zero_legacy_reserve_is_distinguished_from_absent_history() {
    let bandit = Ucb1Bandit::default();
    let mut snapshot = serde_json::to_value(&bandit).unwrap();
    snapshot
        .as_object_mut()
        .unwrap()
        .remove("selection_tracking");
    let restored: Ucb1Bandit = serde_json::from_value(snapshot).unwrap();
    assert_eq!(restored.unverified_legacy_reserve_pulls(), Some(0));
    let reserialized = serde_json::to_value(&restored).unwrap();
    assert_eq!(
        reserialized["selection_tracking"]["unverified_legacy_reserve_pulls"],
        serde_json::json!(0)
    );
}

#[test]
fn poisoned_tracking_fails_instead_of_recovering_silently() {
    use std::io::{self, Write};
    use std::panic::{catch_unwind, AssertUnwindSafe};

    #[derive(Default)]
    struct PoisoningWriter(Vec<u8>);

    impl Write for PoisoningWriter {
        fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
            self.0.extend_from_slice(bytes);
            if self
                .0
                .windows(b"\"version\"".len())
                .any(|part| part == b"\"version\"")
            {
                panic!("synthetic panic while serializing tracking state");
            }
            Ok(bytes.len())
        }

        fn flush(&mut self) -> io::Result<()> {
            Ok(())
        }
    }

    let bandit = Ucb1Bandit::default();
    assert!(catch_unwind(AssertUnwindSafe(|| {
        serde_json::to_writer(PoisoningWriter::default(), &bandit).unwrap();
    }))
    .is_err());
    let error = serde_json::to_string(&bandit).unwrap_err();
    assert!(error.to_string().contains("poisoned"));
    assert!(catch_unwind(AssertUnwindSafe(|| bandit.peek_arm_with_reason())).is_err());
}

#[test]
fn invalid_persisted_selection_tracking_is_rejected() {
    let bandit = Ucb1Bandit::default();
    bandit.select_arm_tracked();
    let snapshot = serde_json::to_value(&bandit).unwrap();

    let mut wrong_version = snapshot.clone();
    wrong_version["selection_tracking"]["version"] = serde_json::json!(2);
    assert!(serde_json::from_value::<Ucb1Bandit>(wrong_version).is_err());

    let mut duplicate_id = snapshot;
    let pending = duplicate_id["selection_tracking"]["pending"]
        .as_array_mut()
        .unwrap();
    pending.push(pending[0].clone());
    assert!(serde_json::from_value::<Ucb1Bandit>(duplicate_id).is_err());
}
