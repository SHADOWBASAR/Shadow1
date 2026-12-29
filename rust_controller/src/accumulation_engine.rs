//! Temporal Accumulation Engine for Multi-Step & Hidden DeFi Exploit Detection.
//!
//! Tracks:
//! - 6 Hidden Attack Patterns: Micro-Drain, State Priming, Split Execution, Cross-Protocol Feedback, Upgrade Regression, Insider-Like
//! - 5 Temporal Zoom Levels: Intra-PTB (1024 commands), Short-Term (1-10 checkpoints), Medium-Term (Epochs), Cross-Version Upgrade
//! - Net Extraction Formula: Δaccum = Σ(ΔValue_k - GasCost_k - LegitimateFee_k)

use serde::{Deserialize, Serialize};

/// Exact deterministic signed 256-bit integer for multi-window accumulation.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
pub struct SignedU256 {
    pub negative: bool,
    pub limbs: [u64; 4],
}

impl SignedU256 {
    pub fn from_u256_limbs(limbs: [u64; 4]) -> Self {
        Self {
            negative: false,
            limbs,
        }
    }

    pub fn from_i128(v: i128) -> Self {
        if v == 0 {
            Self::zero()
        } else if v < 0 {
            let mag = (v as i128).unsigned_abs();
            Self {
                negative: true,
                limbs: [mag as u64, (mag >> 64) as u64, 0, 0],
            }
        } else {
            let mag = v as u128;
            Self {
                negative: false,
                limbs: [mag as u64, (mag >> 64) as u64, 0, 0],
            }
        }
    }

    pub fn zero() -> Self {
        Self {
            negative: false,
            limbs: [0; 4],
        }
    }

    pub fn is_zero(&self) -> bool {
        self.limbs == [0; 4]
    }

    fn cmp_magnitude(&self, other: &Self) -> std::cmp::Ordering {
        for i in (0..4).rev() {
            match self.limbs[i].cmp(&other.limbs[i]) {
                std::cmp::Ordering::Equal => continue,
                other_ord => return other_ord,
            }
        }
        std::cmp::Ordering::Equal
    }

    pub fn checked_add(&self, rhs: &Self) -> Option<Self> {
        if self.is_zero() {
            return Some(*rhs);
        }
        if rhs.is_zero() {
            return Some(*self);
        }

        if self.negative == rhs.negative {
            let mut out = [0u64; 4];
            let mut carry = 0u64;
            for i in 0..4 {
                let (s1, c1) = self.limbs[i].overflowing_add(rhs.limbs[i]);
                let (s2, c2) = s1.overflowing_add(carry);
                out[i] = s2;
                carry = (c1 as u64) + (c2 as u64);
            }
            if carry > 0 {
                return None;
            }
            Some(Self {
                negative: self.negative,
                limbs: out,
            })
        } else {
            match self.cmp_magnitude(rhs) {
                std::cmp::Ordering::Equal => Some(Self::zero()),
                std::cmp::Ordering::Greater => {
                    let mut out = [0u64; 4];
                    let mut borrow = 0u64;
                    for i in 0..4 {
                        let (d1, b1) = self.limbs[i].overflowing_sub(rhs.limbs[i]);
                        let (d2, b2) = d1.overflowing_sub(borrow);
                        out[i] = d2;
                        borrow = (b1 as u64) + (b2 as u64);
                    }
                    Some(Self {
                        negative: self.negative,
                        limbs: out,
                    })
                }
                std::cmp::Ordering::Less => {
                    let mut out = [0u64; 4];
                    let mut borrow = 0u64;
                    for i in 0..4 {
                        let (d1, b1) = rhs.limbs[i].overflowing_sub(self.limbs[i]);
                        let (d2, b2) = d1.overflowing_sub(borrow);
                        out[i] = d2;
                        borrow = (b1 as u64) + (b2 as u64);
                    }
                    Some(Self {
                        negative: rhs.negative,
                        limbs: out,
                    })
                }
            }
        }
    }

    pub fn checked_sub(&self, rhs: &Self) -> Option<Self> {
        let neg_rhs = Self {
            negative: if rhs.is_zero() { false } else { !rhs.negative },
            limbs: rhs.limbs,
        };
        self.checked_add(&neg_rhs)
    }

    pub fn q64_64_integer_and_rem(&self) -> (SignedU256, u64) {
        let rem = self.limbs[0];
        let int_limbs = [self.limbs[1], self.limbs[2], self.limbs[3], 0];
        let int_part = Self {
            negative: if int_limbs == [0; 4] {
                false
            } else {
                self.negative
            },
            limbs: int_limbs,
        };
        (int_part, rem)
    }

    /// Encodes a finite `f64` value into signed `Q64.64` fixed-point representation.
    pub fn from_f64_q64_64(v: f64) -> Self {
        if !v.is_finite() || v == 0.0 {
            return Self::zero();
        }
        let negative = v < 0.0;
        let abs_v = v.abs();
        let int_part = abs_v.floor().min(u64::MAX as f64) as u64;
        let frac_part = (abs_v.fract() * ((u64::MAX as f64) + 1.0))
            .round()
            .clamp(0.0, u64::MAX as f64) as u64;
        Self {
            negative: negative && (int_part != 0 || frac_part != 0),
            limbs: [frac_part, int_part, 0, 0],
        }
    }

    /// Decodes a signed `Q64.64` fixed-point number via `q64_64_integer_and_rem`.
    pub fn q64_64_to_f64(&self) -> f64 {
        let (int_part, rem) = self.q64_64_integer_and_rem();
        let sign = if self.negative { -1.0 } else { 1.0 };
        let int_mag = int_part.to_i128_saturating().unsigned_abs() as f64;
        let frac_mag = (rem as f64) / ((u64::MAX as f64) + 1.0);
        sign * (int_mag + frac_mag)
    }

    pub fn exceeds_u192_shift_bound(&self) -> bool {
        self.limbs[3] != 0
    }

    pub fn to_i128_saturating(&self) -> i128 {
        if self.limbs[2] != 0 || self.limbs[3] != 0 || self.limbs[1] > (i64::MAX as u64) {
            if self.negative {
                i128::MIN
            } else {
                i128::MAX
            }
        } else {
            let mag = ((self.limbs[1] as u128) << 64) | (self.limbs[0] as u128);
            if self.negative {
                if mag > (i128::MAX as u128 + 1) {
                    i128::MIN
                } else {
                    -(mag as i128)
                }
            } else {
                if mag > i128::MAX as u128 {
                    i128::MAX
                } else {
                    mag as i128
                }
            }
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Hash)]
pub enum HiddenAttackPattern {
    MicroDrain,
    StatePriming,
    SplitExecution,
    CrossProtocolFeedback,
    UpgradeRegression,
    InsiderLike,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, Hash)]
pub enum TemporalZoomLevel {
    IntraPtb,
    IntraPtbAtomic,
    ShortTermCheckpoints,
    MediumTermEpochs,
    DriftWindow10To1000Checkpoints,
    MacroDrift30Days,
    CrossVersionUpgrade,
    CrossVersionUpgradeV1ToVn,
}

/// 5-window ring buffer accumulator tracking exact 256-bit signed metrics across zoom levels.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FiveWindowAccumulator {
    pub window_totals: std::collections::HashMap<TemporalZoomLevel, SignedU256>,
    pub ring_buffer: std::collections::VecDeque<(TemporalZoomLevel, SignedU256)>,
    pub capacity: usize,
}

impl Default for FiveWindowAccumulator {
    fn default() -> Self {
        Self::new(1024)
    }
}

impl FiveWindowAccumulator {
    pub fn new(capacity: usize) -> Self {
        Self {
            window_totals: std::collections::HashMap::new(),
            ring_buffer: std::collections::VecDeque::with_capacity(capacity.max(5)),
            capacity: capacity.max(5),
        }
    }

    pub fn canonical_window(window: TemporalZoomLevel) -> TemporalZoomLevel {
        match window {
            TemporalZoomLevel::IntraPtbAtomic => TemporalZoomLevel::IntraPtb,
            TemporalZoomLevel::MacroDrift30Days => {
                TemporalZoomLevel::DriftWindow10To1000Checkpoints
            }
            TemporalZoomLevel::CrossVersionUpgradeV1ToVn => TemporalZoomLevel::CrossVersionUpgrade,
            other => other,
        }
    }

    pub fn try_record_step_u256(
        &mut self,
        window: TemporalZoomLevel,
        delta: SignedU256,
    ) -> Result<(), String> {
        let canon = Self::canonical_window(window);
        if self.ring_buffer.len() >= self.capacity {
            if let Some((evicted_win, evicted_delta)) = self.ring_buffer.pop_front() {
                let ev_canon = Self::canonical_window(evicted_win);
                let neg_evicted = SignedU256 {
                    negative: !evicted_delta.negative && !evicted_delta.is_zero(),
                    limbs: evicted_delta.limbs,
                };
                if let Some(ev_curr) = self.window_totals.get_mut(&ev_canon) {
                    if let Some(subbed) = ev_curr.checked_add(&neg_evicted) {
                        *ev_curr = subbed;
                    }
                }
            }
        }
        let curr = self
            .window_totals
            .entry(canon)
            .or_insert_with(SignedU256::zero);
        let updated = curr
            .checked_add(&delta)
            .ok_or_else(|| format!("Overflow in 256-bit accumulator for window {:?}", canon))?;
        *curr = updated;
        self.ring_buffer.push_back((window, delta));
        Ok(())
    }

    pub fn get_window_total(&self, window: TemporalZoomLevel) -> SignedU256 {
        let canon = Self::canonical_window(window);
        self.window_totals
            .get(&canon)
            .copied()
            .unwrap_or_else(SignedU256::zero)
    }

    pub fn net_u256_for_window(&self, window: TemporalZoomLevel) -> SignedU256 {
        self.get_window_total(window)
    }

    pub fn window_steps(&self, window: TemporalZoomLevel) -> usize {
        let canon = Self::canonical_window(window);
        self.ring_buffer
            .iter()
            .filter(|(w, _)| Self::canonical_window(*w) == canon)
            .count()
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AccumulationTracker {
    pub zoom_level: TemporalZoomLevel,
    pub window_id: String,
    pub delta_value_mist: i64,
    pub gas_cost_mist: i64,
    pub legitimate_fee_mist: i64,
    pub rounding_remainder_sum: i64,
    pub cumulative_share_drift: f64,
    pub detected_patterns: Vec<HiddenAttackPattern>,
}

impl AccumulationTracker {
    pub fn new(zoom_level: TemporalZoomLevel, window_id: impl Into<String>) -> Self {
        Self {
            zoom_level,
            window_id: window_id.into(),
            delta_value_mist: 0,
            gas_cost_mist: 0,
            legitimate_fee_mist: 0,
            rounding_remainder_sum: 0,
            cumulative_share_drift: 0.0,
            detected_patterns: Vec::new(),
        }
    }

    /// Net anomalous value extraction: Δaccum = Σ(ΔValue_k - GasCost_k - LegitimateFee_k).
    pub fn net_accumulated_extraction_mist(&self) -> i64 {
        i64::try_from(self.net_accumulated_extraction_exact_mist())
            .expect("net extraction exceeds legacy i64; use exact accessor")
    }

    /// Exact signed net for the legacy i64 input domain (three terms fit in i128).
    pub fn net_accumulated_extraction_exact_mist(&self) -> i128 {
        self.delta_value_mist as i128
            - self.gas_cost_mist as i128
            - self.legitimate_fee_mist as i128
    }

    /// Check every register before committing, so overflow cannot partially update state.
    pub fn try_record_step(
        &mut self,
        delta_v: i64,
        gas: i64,
        fee: i64,
        rounding_dust: i64,
    ) -> Result<(), &'static str> {
        let value = self
            .delta_value_mist
            .checked_add(delta_v)
            .ok_or("value accumulation overflow")?;
        let gas_sum = self
            .gas_cost_mist
            .checked_add(gas)
            .ok_or("gas accumulation overflow")?;
        let fees = self
            .legitimate_fee_mist
            .checked_add(fee)
            .ok_or("fee accumulation overflow")?;
        let dust = self
            .rounding_remainder_sum
            .checked_add(rounding_dust)
            .ok_or("dust accumulation overflow")?;
        self.delta_value_mist = value;
        self.gas_cost_mist = gas_sum;
        self.legitimate_fee_mist = fees;
        self.rounding_remainder_sum = dust;
        self.detect_micro_drain();
        Ok(())
    }

    pub fn record_step(&mut self, delta_v: i64, gas: i64, fee: i64, rounding_dust: i64) {
        self.try_record_step(delta_v, gas, fee, rounding_dust)
            .expect("accumulation overflow; no step committed");
    }

    fn detect_micro_drain(&mut self) {
        if self.rounding_remainder_sum > 100_000 && self.net_accumulated_extraction_exact_mist() > 0
        {
            if !self
                .detected_patterns
                .contains(&HiddenAttackPattern::MicroDrain)
            {
                self.detected_patterns.push(HiddenAttackPattern::MicroDrain);
            }
        }
    }

    /// Muster 2: StatePriming - Biases pool reserve before real exploit within 1-10 checkpoints.
    pub fn record_state_priming(
        &mut self,
        checkpoint_delta: u64,
        ratio_shift: f64,
        subsequent_leverage: f64,
    ) {
        if checkpoint_delta >= 1
            && checkpoint_delta <= 10
            && ratio_shift.abs() < 0.05
            && subsequent_leverage > 2.0
        {
            if !self
                .detected_patterns
                .contains(&HiddenAttackPattern::StatePriming)
            {
                self.detected_patterns
                    .push(HiddenAttackPattern::StatePriming);
            }
        }
    }

    /// Muster 3: SplitExecution - Multiple wallets depositing/withdrawing on same SharedObject within same epoch.
    pub fn record_split_execution(
        &mut self,
        distinct_wallets_count: usize,
        _shared_object_id: &str,
    ) {
        if distinct_wallets_count >= 2 && self.net_accumulated_extraction_exact_mist() > 0 {
            if !self
                .detected_patterns
                .contains(&HiddenAttackPattern::SplitExecution)
            {
                self.detected_patterns
                    .push(HiddenAttackPattern::SplitExecution);
            }
        }
    }

    /// Muster 4: CrossProtocolFeedback - Price shift in DEX triggers delayed liquidation in Lending pool.
    pub fn record_cross_protocol_feedback(
        &mut self,
        dex_price_shift_bps: u64,
        oracle_lag_ms: u64,
        liquidation_triggered: bool,
    ) {
        if dex_price_shift_bps > 50 && oracle_lag_ms >= 5000 && liquidation_triggered {
            if !self
                .detected_patterns
                .contains(&HiddenAttackPattern::CrossProtocolFeedback)
            {
                self.detected_patterns
                    .push(HiddenAttackPattern::CrossProtocolFeedback);
            }
        }
    }

    /// Muster 5: UpgradeRegression - Object with v_old struct layout passed into v_new function.
    pub fn record_upgrade_regression(&mut self, struct_version: &str, function_version: &str) {
        if struct_version != function_version
            && !struct_version.is_empty()
            && !function_version.is_empty()
        {
            if !self
                .detected_patterns
                .contains(&HiddenAttackPattern::UpgradeRegression)
            {
                self.detected_patterns
                    .push(HiddenAttackPattern::UpgradeRegression);
            }
        }
    }

    /// Muster 6: InsiderLike - Statistical extraction anomaly vs normal arbitrage null-hypothesis.
    pub fn record_insider_like(
        &mut self,
        expected_arb_yield_mist: i64,
        actual_extracted_mist: i64,
    ) {
        if actual_extracted_mist as i128 > expected_arb_yield_mist as i128 * 3
            && actual_extracted_mist > 500_000_000
        {
            if !self
                .detected_patterns
                .contains(&HiddenAttackPattern::InsiderLike)
            {
                self.detected_patterns
                    .push(HiddenAttackPattern::InsiderLike);
            }
        }
    }
}

/// All 10 Canonical Accumulation Metrics (`doc_07` Section 5.4).
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct TenAccumulationMetrics {
    pub cumulative_value_delta: i64,
    pub cumulative_reserve_delta: i64,
    pub cumulative_share_drift: f64,
    pub cumulative_debt_drift: f64,
    pub oracle_age_and_deviation: f64,
    pub rounding_remainder_sum: i64,
    pub unique_state_transitions: u32,
    pub version_mix: u32,
    pub cross_protocol_path_count: u32,
    pub reproducibility_score: f64,
}

impl TenAccumulationMetrics {
    /// Projects all 10 accumulation metrics (`M1..M10`) into deterministic exact `SignedU256`
    /// coordinates (`i128` for discrete MIST/counts, `Q64.64` for fractional share/debt/oracle/repro)
    /// so `invariant_synthesizer.rs` and `prover_smt.rs` can bind concrete 256-bit micro-drain bounds.
    pub fn to_signed_u256_vector(&self) -> [SignedU256; 10] {
        [
            SignedU256::from_i128(self.cumulative_value_delta as i128),
            SignedU256::from_i128(self.cumulative_reserve_delta as i128),
            SignedU256::from_f64_q64_64(self.cumulative_share_drift),
            SignedU256::from_f64_q64_64(self.cumulative_debt_drift),
            SignedU256::from_f64_q64_64(self.oracle_age_and_deviation),
            SignedU256::from_i128(self.rounding_remainder_sum as i128),
            SignedU256::from_i128(self.unique_state_transitions as i128),
            SignedU256::from_i128(self.version_mix as i128),
            SignedU256::from_i128(self.cross_protocol_path_count as i128),
            SignedU256::from_f64_q64_64(self.reproducibility_score),
        ]
    }

    /// Identifies the dominant non-zero micro-drain / drift channel across the 10 `SignedU256` metrics
    /// for targeted invariant & stateful harness synthesis.
    pub fn dominant_micro_drain_signal(&self) -> Option<(&'static str, SignedU256)> {
        let vec = self.to_signed_u256_vector();
        if self.rounding_remainder_sum.abs() > 0 {
            Some(("M6_ROUNDING_REMAINDER_MICRO_DRAIN", vec[5]))
        } else if self.cumulative_share_drift.is_finite()
            && self.cumulative_share_drift.abs() > 1e-9
        {
            Some(("M3_SHARE_DRIFT_Q64", vec[2]))
        } else if self.cumulative_debt_drift.is_finite() && self.cumulative_debt_drift.abs() > 1e-9
        {
            Some(("M4_DEBT_DRIFT_Q64", vec[3]))
        } else if self.oracle_age_and_deviation.is_finite() && self.oracle_age_and_deviation > 0.0 {
            Some(("M5_ORACLE_AGE_DEVIATION", vec[4]))
        } else if self.version_mix > 1 {
            Some(("M8_VERSION_MIX_UPGRADE", vec[7]))
        } else if self.cross_protocol_path_count > 1 {
            Some(("M9_CROSS_PROTOCOL_CASCADE", vec[8]))
        } else if self.cumulative_value_delta != 0 {
            Some(("M1_VALUE_DELTA_DRAIN", vec[0]))
        } else {
            None
        }
    }
}

/// The 6 Dedicated Temporal Accumulation Stores (`doc_06` & `doc_07`):
/// 1. `intra_ptb_store` (Atomic PTB command sequences up to 1,024 commands)
/// 2. `short_checkpoint_store` (1–10 checkpoints: Oracle lag & TWAP priming)
/// 3. `medium_drift_store` (Multi-checkpoint micro-drain rounding & dust accumulation)
/// 4. `cross_version_store` (Package upgrade `v_old` vs `v_new` object migration drift)
/// 5. `cross_integration_store` (Multi-protocol feedback loop Cetus <-> NAVI <-> DeepBook)
/// 6. `epoch_boundary_store` (Epoch transition staking/rebate/liquidation cascades)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TemporalAccumulationStoreCluster {
    pub intra_ptb_store: AccumulationTracker,
    pub short_checkpoint_store: AccumulationTracker,
    pub medium_drift_store: AccumulationTracker,
    pub cross_version_store: AccumulationTracker,
    pub cross_integration_store: AccumulationTracker,
    pub epoch_boundary_store: AccumulationTracker,
    pub metrics_10d: TenAccumulationMetrics,
}

impl Default for TemporalAccumulationStoreCluster {
    fn default() -> Self {
        Self::new()
    }
}

impl TemporalAccumulationStoreCluster {
    pub fn new() -> Self {
        Self {
            intra_ptb_store: AccumulationTracker::new(
                TemporalZoomLevel::IntraPtb,
                "STORE_1_INTRA_PTB",
            ),
            short_checkpoint_store: AccumulationTracker::new(
                TemporalZoomLevel::ShortTermCheckpoints,
                "STORE_2_SHORT_CHECKPOINT",
            ),
            medium_drift_store: AccumulationTracker::new(
                TemporalZoomLevel::DriftWindow10To1000Checkpoints,
                "STORE_3_MEDIUM_DRIFT",
            ),
            cross_version_store: AccumulationTracker::new(
                TemporalZoomLevel::CrossVersionUpgrade,
                "STORE_4_CROSS_VERSION",
            ),
            cross_integration_store: AccumulationTracker::new(
                TemporalZoomLevel::IntraPtb,
                "STORE_5_CROSS_INTEGRATION",
            ),
            epoch_boundary_store: AccumulationTracker::new(
                TemporalZoomLevel::MediumTermEpochs,
                "STORE_6_EPOCH_BOUNDARY",
            ),
            metrics_10d: TenAccumulationMetrics {
                reproducibility_score: 1.0,
                ..Default::default()
            },
        }
    }

    pub fn active_store_count(&self) -> usize {
        6
    }

    /// Populates all 5 temporal windows (`W1..W5`) and all 10 metrics (`M1..M10`)
    /// using exact `SignedU256` and `Q64.64` share/debt drift decoding.
    #[allow(clippy::too_many_arguments)]
    pub fn evaluate_five_windows_and_10d(
        &mut self,
        five_win: &mut FiveWindowAccumulator,
        trace_deltas_mist: &[i64],
        checkpoints_replayed: u64,
        reserve_delta_mist: i64,
        share_drift_raw: f64,
        debt_drift_raw: f64,
        oracle_age_and_deviation: f64,
        rounding_dust_mist: i64,
        version_mix_count: u32,
        cross_protocol_hops: u32,
        reproduced_on_fork: bool,
    ) {
        let mut net_mist_sum: i128 = 0;
        let mut recorded_any_nonzero_delta = false;
        for &delta_mist in trace_deltas_mist {
            if delta_mist == 0 {
                continue;
            }
            recorded_any_nonzero_delta = true;
            let _ = self
                .intra_ptb_store
                .try_record_step(delta_mist, 5_000_000, 0, 0);
            let _ = self.short_checkpoint_store.try_record_step(
                delta_mist,
                5_000_000,
                0,
                rounding_dust_mist,
            );
            let _ =
                self.medium_drift_store
                    .try_record_step(delta_mist / 10, 0, 0, rounding_dust_mist);
            let version_delta = if version_mix_count > 1 { delta_mist } else { 0 };
            let _ = self
                .cross_version_store
                .try_record_step(version_delta, 0, 0, 0);
            if cross_protocol_hops > 1 {
                let _ = self
                    .cross_integration_store
                    .try_record_step(delta_mist, 0, 0, 0);
            }

            let u256_delta = SignedU256::from_i128(delta_mist as i128);
            let _ = five_win.try_record_step_u256(TemporalZoomLevel::IntraPtb, u256_delta);
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::ShortTermCheckpoints,
                SignedU256::from_i128(
                    (delta_mist as i128).saturating_mul(checkpoints_replayed.max(1) as i128),
                ),
            );
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::DriftWindow10To1000Checkpoints,
                SignedU256::from_i128(rounding_dust_mist as i128),
            );
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::CrossVersionUpgrade,
                SignedU256::from_i128(version_delta as i128),
            );
            net_mist_sum = net_mist_sum.saturating_add(delta_mist as i128);
        }

        // Record round-level reserve delta ONCE per round (never multiplied by trace_deltas.len())
        if recorded_any_nonzero_delta && reserve_delta_mist != 0 {
            let _ = self
                .epoch_boundary_store
                .try_record_step(reserve_delta_mist, 0, 0, 0);
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::MediumTermEpochs,
                SignedU256::from_i128(reserve_delta_mist as i128),
            );
        }

        // Also record non-zero observation windows even when no inline trace_deltas_mist were present
        if trace_deltas_mist.iter().all(|&d| d == 0)
            && (reserve_delta_mist != 0 || rounding_dust_mist != 0 || checkpoints_replayed > 0)
        {
            let _ = self.short_checkpoint_store.try_record_step(
                reserve_delta_mist,
                0,
                0,
                rounding_dust_mist,
            );
            let _ = self
                .medium_drift_store
                .try_record_step(0, 0, 0, rounding_dust_mist);
            let _ = self
                .epoch_boundary_store
                .try_record_step(reserve_delta_mist, 0, 0, 0);
            let _ = five_win.try_record_step_u256(TemporalZoomLevel::IntraPtb, SignedU256::zero());
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::ShortTermCheckpoints,
                SignedU256::from_i128(reserve_delta_mist as i128),
            );
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::DriftWindow10To1000Checkpoints,
                SignedU256::from_i128(rounding_dust_mist as i128),
            );
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::MediumTermEpochs,
                SignedU256::from_i128(reserve_delta_mist as i128),
            );
            let _ = five_win.try_record_step_u256(
                TemporalZoomLevel::CrossVersionUpgrade,
                SignedU256::from_i128(if version_mix_count > 1 {
                    reserve_delta_mist as i128
                } else {
                    0
                }),
            );
        }

        let share_q64 = SignedU256::from_f64_q64_64(share_drift_raw);
        let (share_int, share_rem) = share_q64.q64_64_integer_and_rem();
        let share_q64_decoded = (if share_q64.negative { -1.0 } else { 1.0 })
            * ((share_int.to_i128_saturating().unsigned_abs() as f64)
                + (share_rem as f64) / ((u64::MAX as f64) + 1.0));

        let debt_q64 = SignedU256::from_f64_q64_64(debt_drift_raw);
        let (debt_int, debt_rem) = debt_q64.q64_64_integer_and_rem();
        let debt_q64_decoded = (if debt_q64.negative { -1.0 } else { 1.0 })
            * ((debt_int.to_i128_saturating().unsigned_abs() as f64)
                + (debt_rem as f64) / ((u64::MAX as f64) + 1.0));

        let w1_u256 = five_win.net_u256_for_window(TemporalZoomLevel::IntraPtb);
        let w2_u256 = five_win.net_u256_for_window(TemporalZoomLevel::ShortTermCheckpoints);
        let w4_u256 = five_win.net_u256_for_window(TemporalZoomLevel::MediumTermEpochs);
        let reserve_sum = w2_u256
            .checked_add(&w4_u256)
            .map(|v| v.to_i128_saturating())
            .unwrap_or(reserve_delta_mist as i128);

        let unique_steps = five_win.window_steps(TemporalZoomLevel::IntraPtb)
            + five_win.window_steps(TemporalZoomLevel::ShortTermCheckpoints)
            + five_win.window_steps(TemporalZoomLevel::DriftWindow10To1000Checkpoints)
            + five_win.window_steps(TemporalZoomLevel::MediumTermEpochs)
            + five_win.window_steps(TemporalZoomLevel::CrossVersionUpgrade);

        self.intra_ptb_store.cumulative_share_drift = share_q64_decoded;
        self.metrics_10d = TenAccumulationMetrics {
            cumulative_value_delta: w1_u256
                .to_i128_saturating()
                .clamp(i64::MIN as i128, i64::MAX as i128)
                as i64,
            cumulative_reserve_delta: reserve_sum.clamp(i64::MIN as i128, i64::MAX as i128) as i64,
            cumulative_share_drift: share_q64_decoded,
            cumulative_debt_drift: debt_q64_decoded,
            oracle_age_and_deviation,
            rounding_remainder_sum: self.medium_drift_store.rounding_remainder_sum,
            unique_state_transitions: unique_steps as u32,
            version_mix: version_mix_count.max(1),
            cross_protocol_path_count: cross_protocol_hops,
            reproducibility_score: if reproduced_on_fork { 1.0 } else { 0.0 },
        };
    }
}
