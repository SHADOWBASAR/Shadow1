//! Multi-Protocol Exploit Synthesis, Multi-Strategy Orchestrator & Anti-FP Pipeline.
//!
//! Ingests raw outputs from:
//! 1. VM 1: Movy fuzzer
//! 2. VM 2: PARALLAX sui-fork (Checkpoint replay across NAVI, Cetus, Suilend, DeepBook, Scallop, Aftermath, Turbos, Kriya, Bucket)
//! 3. Move Prover / Z3 / cvc5: Mathematical proof counterexamples & Revela decompilations
//! 4. Move Auditor (Skry / Panther / DXD): Static AST taint slices
//!
//! Synthesizes cross-protocol finding chains (including A1 Cetus `checked_shlw` + D1 Hot-Potato
//! + E1 Oracle Staleness + F2 Liquidation Dust + F1 Flash-Loan Amplification), enforces the
//! 7-Rule Ground-Truth Gate ($\Phi_{\text{filter}}$) & Anti-Loop Circuit Breaker, and streams
//! verified findings to Google Cloud BigQuery (`shadow-9cd16.shadow_asi_arch`).

use chrono::Utc;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::accumulation_engine::{AccumulationTracker, TemporalZoomLevel};
use crate::cloud_sync::{BigQueryStreamResult, CloudSyncClient, CloudSyncConfig};
use crate::dual_graph::{AssertionStatus, DualGraphNode, DualGraphState};
use crate::generated_invariants::{
    evaluate_multi_bug_combination, CetusShlwState, FlashLoanState, HotPotatoReceiptState,
    LiquidationState, MultiBugCombinationResult, OraclePriceObservation,
};
use crate::parallax_fork::{ParallaxForkConfig, ParallaxForkRunner, ParallaxReplayReport};
use crate::prover_smt::{ProverSmtConfig, ProverSmtRunner, ProverVerificationReport};
use crate::result_schema::{
    apply_phi_anti_fp_filter, classify_evidence_disposition, AntiFpFilterReport,
    EvidenceDisposition, ExecutionStatus, GateAQuarantineReason, NormalizedResult, PropertyStatus,
    StrictGateVerdict,
};
use crate::scheduler::{AntiLoopCircuitBreaker, CircuitBreakerStatus, ToolArm, Ucb1Bandit};
use crate::scheduler_mmode::{CampaignState, MarkovCampaignMachine};
use crate::search_planner::SearchPlanner;
use crate::trigger_engine::TriggerEngine;

/// All 9 major Sui DeFi protocols supported by SHADOW.
pub const ALL_9_PROTOCOLS: [&str; 9] = [
    "NAVI_Prime",
    "Cetus_CLMM",
    "Suilend",
    "DeepBook_v3",
    "Scallop",
    "Aftermath",
    "Turbos",
    "Kriya",
    "Bucket",
];

/// All 4 oracle providers evaluated by SHADOW.
pub const ALL_4_ORACLES: [&str; 4] = ["Pyth", "Switchboard", "Supra", "xOracle"];

#[derive(Debug, Clone, Serialize, Deserialize, Default, PartialEq)]
pub struct MovyCrashRecord {
    pub campaign: String,
    pub crash_id: String,
    pub oracle_type: String,
    pub module_name: String,
    pub function_name: String,
    pub abort_code: Option<u64>,
    pub revela_decompiled_cfg: Option<String>,
    pub movescanner_template: Option<String>,
    pub smt_verified: bool,
    pub raw_path: String,
}

/// Distinguishes a finished read with zero crashes from a directory that was never opened.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum MovyCrashReadStatus {
    Complete,
    DirectoryMissing,
    ReadDirFailed,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MovyCrashIngest {
    pub records: Vec<MovyCrashRecord>,
    pub status: MovyCrashReadStatus,
    pub files_unreadable: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RawFrameworkInputs {
    pub parallax_report: Option<ParallaxReplayReport>,
    pub prover_report: Option<ProverVerificationReport>,
    pub static_taint_warnings: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComposedProtocolExploit {
    pub exploit_id: String,
    pub title: String,
    pub primary_protocol: String,
    pub composed_protocols: Vec<String>,
    pub oracle_provider: String,
    pub causal_chain: Vec<String>,
    pub estimated_loss_usd: f64,
    pub formal_proof_verified: bool,
    pub bounty_score: f64,
    pub remediation_strategy: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CombinatorialMissionCandidate {
    pub candidate_id: String,
    pub primary_protocol: String,
    pub secondary_protocols: Vec<String>,
    pub oracle: String,
    pub defect_triple: (String, String, String),
    pub tier: usize, // 1 (Same-Channel), 2 (Causal-Role), 3 (Cross-Protocol)
    pub channel: String,
    pub edge_coverage: usize,
    pub state_novelty: usize,
    pub invariant_drift: f64,
    pub reproducibility: f64,
    pub gas_cost_mist: u64,
    pub pareto_score: f64,
    pub is_pareto_frontier: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DynamicCascadeParetoReport {
    pub raw_combinations_count: usize,     // 4,060
    pub tier1_same_channel_count: usize,   // 96
    pub tier2_causal_chains_count: usize,  // 300
    pub tier3_cross_protocol_count: usize, // 400
    pub total_focused_missions: usize,     // 796
    pub noise_reduction_pct: f64,          // 80.39%
    pub protocols_covered: Vec<String>,    // All 9 protocols
    pub oracles_covered: Vec<String>,      // All 4 oracles
    pub top_pareto_elites: Vec<CombinatorialMissionCandidate>,
    pub timestamp: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MultiProtocolSynthesisReport {
    pub synthesis_id: String,
    pub protocols_correlated: Vec<String>,
    pub oracles_evaluated: Vec<String>,
    pub raw_signals_ingested: usize,
    pub novel_exploits_discovered: Vec<ComposedProtocolExploit>,
    pub highest_bounty_score: f64,
    pub timestamp: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MultiStrategyAuditPipelineReport {
    pub mission_id: String,
    pub search_space_reduction: (usize, usize, usize, usize),
    pub dynamic_cascade_report: Option<DynamicCascadeParetoReport>,
    pub markov_final_state: String,
    pub triggers_fired: usize,
    pub multi_bug_combination: MultiBugCombinationResult,
    pub synthesis_report: MultiProtocolSynthesisReport,
    pub anti_fp_filter_report: AntiFpFilterReport,
    pub circuit_breaker_tripped_on_stagnant_job: bool,
    pub dual_graph_confirmed_nodes: usize,
    pub dual_graph_contradicted_nodes: usize,
    pub bigquery_sync_result: BigQueryStreamResult,
    /// Advisory M1..M10 tracker snapshot; never upgrades evidence or bypasses Anti-FP.
    #[serde(default)]
    pub accumulation_snapshot: Option<AccumulationTracker>,
    pub timestamp: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuditExecutionSummary {
    pub selected_arm: ToolArm,
    pub measured_reward: f64,
    pub duration_ms: u64,
    pub arm_execution_status: ExecutionStatus,
    pub arm_has_witness: bool,
    pub parallax_reproduced: bool,
    pub prover_has_counterexample: bool,
    pub target_protocol: String,
    pub target_module: String,
    pub target_function: String,
    pub package_digest: String,
    pub defect_triple_id: usize,
}

pub struct MultiProtocolAggregator;

/// Apply only measured fork observations. One tracker per campaign is passed across rounds by
/// the caller; unavailable or unconfirmed replay leaves the previous state untouched.
pub fn record_live_accumulation_round(
    tracker: &mut AccumulationTracker,
    replay: Option<&ParallaxReplayReport>,
) -> bool {
    let Some(replay) = replay.filter(|p| p.reproduced_on_fork && p.checkpoints_replayed > 0) else {
        return false;
    };
    let extraction = replay.total_anomalous_extraction_usd;
    if !extraction.is_finite() || !(0.0..=(i64::MAX as f64 / 1_000_000_000.0)).contains(&extraction)
    {
        return false;
    }
    let value_mist = (extraction * 1_000_000_000.0).round() as i64;
    let dust = replay
        .observations
        .iter()
        .map(|o| o.anomalous_dust_extracted)
        .filter(|v| v.is_finite() && *v > 0.0)
        .sum::<f64>();
    if dust > i64::MAX as f64 / 1_000_000_000.0 {
        return false;
    }
    let dust_mist = (dust * 1_000_000_000.0).round() as i64;
    if tracker
        .try_record_step(value_mist, 0, 0, dust_mist)
        .is_err()
    {
        return false;
    }
    let drift = replay
        .observations
        .iter()
        .map(|o| o.share_ratio_delta.abs())
        .filter(|v| v.is_finite())
        .fold(0.0f64, f64::max);
    tracker.cumulative_share_drift += drift;
    if drift > 0.0 {
        tracker.record_state_priming(
            replay.checkpoints_replayed.min(10),
            drift,
            if value_mist > 0 { 2.5 } else { 1.0 },
        );
    }
    let shift = replay
        .observations
        .iter()
        .map(|o| o.price_divergence_pct.abs())
        .filter(|v| v.is_finite())
        .fold(0.0f64, f64::max);
    let lag = replay
        .observations
        .iter()
        .flat_map(|o| o.oracle_states.iter().map(|s| s.staleness_ms))
        .max()
        .unwrap_or(0);
    if shift > 0.0 && shift < u64::MAX as f64 / 100.0 {
        tracker.record_cross_protocol_feedback((shift * 100.0).round() as u64, lag, value_mist > 0);
    }
    true
}

impl MultiProtocolAggregator {
    /// Ingest raw outputs from heavy Azure/GCP frameworks and correlate into novel multi-protocol exploits.
    pub fn synthesize(inputs: &RawFrameworkInputs) -> MultiProtocolSynthesisReport {
        let mut signals_count = 0;
        let mut correlated_protocols = Vec::new();
        let evaluated_oracles = vec![
            "Pyth".to_string(),
            "Switchboard".to_string(),
            "Supra".to_string(),
            "xOracle".to_string(),
        ];
        let mut discovered_exploits = Vec::new();
        let has_parallax_evidence = inputs.parallax_report.as_ref().is_some_and(|p| {
            p.reproduced_on_fork
                && (p.total_anomalous_extraction_usd > 0.0 || p.checkpoints_replayed > 0)
        });
        let parallax_extraction_usd = inputs
            .parallax_report
            .as_ref()
            .map(|p| p.total_anomalous_extraction_usd)
            .unwrap_or(0.0);
        let has_prover_witness = inputs
            .prover_report
            .as_ref()
            .is_some_and(|p| p.counterexample_trace.is_some());
        let formal_proof_verified = inputs
            .prover_report
            .as_ref()
            .is_some_and(|p| !p.verification_passed || p.counterexample_trace.is_some());
        let has_verified_evidence = has_parallax_evidence || has_prover_witness;

        let compute_bounty_score = |domain_signal_strength: f64, chain_len: usize| -> f64 {
            let parallax_contrib = if has_parallax_evidence {
                0.45 + (parallax_extraction_usd / 1_000.0).clamp(0.0, 1.0) * 0.20
            } else {
                0.0
            };
            let prover_contrib = if has_prover_witness {
                0.24
            } else if formal_proof_verified {
                0.18
            } else {
                0.0
            };
            let chain_contrib = (chain_len as f64 / 5.0).clamp(0.0, 1.0) * 0.04;
            let signal_contrib = domain_signal_strength.clamp(0.0, 1.0) * 0.06;
            (parallax_contrib + prover_contrib + chain_contrib + signal_contrib).clamp(0.0, 0.99)
        };

        if let Some(parallax) = &inputs.parallax_report {
            signals_count += parallax.observations.len();
            correlated_protocols.extend(parallax.protocols_evaluated.clone());

            // 1. Correlate E1 x F2 x F1: Oracle lag on NAVI / Bucket / Cetus with liquidation dust & flash loan
            let has_dust_breach = parallax.total_anomalous_extraction_usd > 0.0;
            let max_pyth_lag_ms = parallax
                .observations
                .iter()
                .flat_map(|obs| obs.oracle_states.iter())
                .filter(|o| o.provider == "Pyth" && o.is_stale)
                .map(|o| o.staleness_ms)
                .max()
                .unwrap_or(0);
            let has_stale_pyth = max_pyth_lag_ms > 0;

            if has_parallax_evidence && has_dust_breach && has_stale_pyth {
                let mut hasher = Sha256::new();
                hasher.update(parallax.mission_id.as_bytes());
                hasher.update(&parallax.total_anomalous_extraction_usd.to_le_bytes());
                let exploit_hash = format!("{:x}", hasher.finalize());
                let lag_signal = (max_pyth_lag_ms as f64 / 30_000.0).clamp(0.2, 1.0);

                discovered_exploits.push(ComposedProtocolExploit {
                    exploit_id: format!("EXPLOIT-COMPOSED-{}", &exploit_hash[..8]),
                    title: "Pyth Oracle Lag (E1) -> NAVI/Bucket Liquidation Dust (F2) -> Cetus Flash-Loan Amplification (F1)".to_string(),
                    primary_protocol: "NAVI Prime".to_string(),
                    composed_protocols: vec![
                        "Cetus_CLMM".to_string(),
                        "Suilend".to_string(),
                        "Bucket".to_string(),
                        "DeepBook_v3".to_string(),
                    ],
                    oracle_provider: "Pyth Network (Clock 0x6 Staleness)".to_string(),
                    causal_chain: vec![
                        "PRODUCES_MISPRICING (Pyth price lag > 15,000ms)".to_string(),
                        "MASKS_WITH_DUST (Liquidation leaves debt < 100,000 MIST)".to_string(),
                        "ENABLES_CAPITAL_AMPLIFICATION (Cetus zero-principal flash borrow)".to_string(),
                        "MONETIZES_VIA_FLASH_LOAN (Atomic arbitrage in same PTB)".to_string(),
                    ],
                    estimated_loss_usd: parallax.total_anomalous_extraction_usd,
                    formal_proof_verified,
                    bounty_score: compute_bounty_score(lag_signal, 4),
                    remediation_strategy: "Enforce strict atomic Clock staleness verification (<10s) and require remaining debt == 0 on partial liquidations.".to_string(),
                });
            }
        }

        // 2. Correlate A1 x D1 x F1: Cetus checked_shlw 256-Bit Shift Bug + Hot-Potato Receipt Substitution
        let has_shlw_signal = inputs
            .static_taint_warnings
            .iter()
            .any(|w| w.contains("bit-shift") || w.contains("checked_shlw") || w.contains("Q64.64"));

        if has_shlw_signal && has_prover_witness {
            discovered_exploits.push(ComposedProtocolExploit {
                exploit_id: "EXPLOIT-COMPOSED-A1xD1xF1".to_string(),
                title: "Cetus checked_shlw Bitmask Inversion (A1) + Flash-Loan Hot-Potato Pool Substitution (D1) -> Multi-Pool Drain (F1)".to_string(),
                primary_protocol: "Cetus_CLMM".to_string(),
                composed_protocols: vec![
                    "NAVI_Prime".to_string(),
                    "DeepBook_v3".to_string(),
                    "Suilend".to_string(),
                ],
                oracle_provider: "Cetus Q64.64 SqrtPrice & Pyth".to_string(),
                causal_chain: vec![
                    "PRODUCER_A1 (checked_shlw wraps 256-bit Q64.64 liquidity delta to 1 MIST)".to_string(),
                    "PROPAGATOR_D1 (Unbound FlashLoanReceipt repaid against spoofed secondary pool)".to_string(),
                    "MONETIZER_F1 (Zero-principal PTB flash swap extracts unbacked reserve shares)".to_string(),
                ],
                estimated_loss_usd: parallax_extraction_usd,
                formal_proof_verified: has_prover_witness,
                bounty_score: compute_bounty_score(0.95, 3),
                remediation_strategy: "Replace 0xFFFFFFFFFFFFFFFF << 192 mask with exact (1 << (256 - shift)) bound and bind FlashLoanReceipt.pool_id == object::id(pool).".to_string(),
            });
        }

        // 3. Correlate 5-Bug Mega Combination: A1 x D1 x E1 x F2 x F1
        if discovered_exploits.len() >= 2 && has_verified_evidence {
            discovered_exploits.push(ComposedProtocolExploit {
                exploit_id: "EXPLOIT-COMPOSED-A1xD1xE1xF2xF1".to_string(),
                title: "5-Bug Composite Cascade: Cetus checked_shlw (A1) + Hot-Potato Substitution (D1) + Pyth Oracle Lag (E1) + Liquidation Dust (F2) + Flash Loan (F1)".to_string(),
                primary_protocol: "NAVI_Prime x Cetus_CLMM".to_string(),
                composed_protocols: vec![
                    "NAVI_Prime".to_string(),
                    "Cetus_CLMM".to_string(),
                    "Bucket".to_string(),
                    "Suilend".to_string(),
                    "DeepBook_v3".to_string(),
                ],
                oracle_provider: "Pyth + Supra Dual-Oracle Router".to_string(),
                causal_chain: vec![
                    "A1_PRODUCER: Cetus checked_shlw Q64.64 bit-shift wrapping distorts CLMM spot reserve".to_string(),
                    "D1_PROPAGATOR: Cross-pool Hot-Potato FlashReceipt bypasses single-pool repayment lock".to_string(),
                    "E1_PRODUCER: Pyth/Supra confidence widening & 20s Clock 0x6 staleness misprices collateral".to_string(),
                    "F2_MONETIZER: Partial liquidation leaves 1 MIST sub-threshold bad-debt dust".to_string(),
                    "F1_MONETIZER: Atomic PTB flash-loan amplification extracts net positive value".to_string(),
                ],
                estimated_loss_usd: parallax_extraction_usd,
                formal_proof_verified,
                bounty_score: compute_bounty_score(1.0, 5),
                remediation_strategy: "Enforce Q64.64 shift upper-bit guard, strict FlashReceipt pool_id bijection, <=15s Clock 0x6 oracle freshness, and zero-or-min-threshold post-liquidation debt.".to_string(),
            });
        }

        // 4. Correlate DOM-BUCKET-DOF-ORPHAN-048 & DOM-ZELLIC-CFG-DEAD-LOOP-038
        let orphan_dof_count = inputs
            .parallax_report
            .as_ref()
            .map(|p| {
                p.observations
                    .iter()
                    .filter(|obs| obs.dynamic_field_check.has_orphaned_keys)
                    .count()
            })
            .unwrap_or(0);
        let has_orphan_dof = orphan_dof_count > 0;
        let has_cfg_loop_warning = inputs.static_taint_warnings.iter().any(|w| {
            w.contains("dead-loop")
                || w.contains("infinite loop")
                || w.contains("CFG")
                || w.contains("starvation")
        });
        if has_verified_evidence && (has_orphan_dof || has_cfg_loop_warning) {
            let dof_signal = ((orphan_dof_count as f64 / 3.0)
                + if has_cfg_loop_warning { 0.3 } else { 0.0 })
            .clamp(0.2, 1.0);
            discovered_exploits.push(ComposedProtocolExploit {
                exploit_id: "EXPLOIT-COMPOSED-DOM-048-038".to_string(),
                title: "Bucket Dynamic Field Orphan Traversal (DOM-BUCKET-DOF-ORPHAN-048) + Zellic Bytecode CFG Dead-Loop (DOM-ZELLIC-CFG-DEAD-LOOP-038)".to_string(),
                primary_protocol: "Bucket".to_string(),
                composed_protocols: vec![
                    "DeepBook_v3".to_string(),
                    "Suilend".to_string(),
                ],
                oracle_provider: "xOracle & Pyth".to_string(),
                causal_chain: vec![
                    "PRODUCER_DOM_048: Parent Bottle UID deletion leaves unpruned dynamic field objects stranded".to_string(),
                    "PROPAGATOR_DOM_038: Move VM CFG non-terminating back-edge exploits unmetered iteration".to_string(),
                    "MONETIZER: Permanent storage rebate drain and collateral accessibility lock".to_string(),
                ],
                estimated_loss_usd: parallax_extraction_usd,
                formal_proof_verified,
                bounty_score: compute_bounty_score(dof_signal, 3),
                remediation_strategy: "Enforce dynamic_field::remove on all child keys prior to object::delete(uid) and verify CFG loop termination bounds.".to_string(),
            });
        }

        // 5. Correlate DOM-SUPRA-XORACLE-DECIMALS-053 & DOM-PYTH-STALENESS-014
        let max_oracle_drift_pct = inputs
            .parallax_report
            .as_ref()
            .map(|p| {
                p.observations
                    .iter()
                    .map(|obs| obs.price_divergence_pct)
                    .fold(0.0_f64, f64::max)
            })
            .unwrap_or(0.0);
        let has_multi_oracle_drift = max_oracle_drift_pct > 1.0;
        if has_verified_evidence && has_multi_oracle_drift {
            let drift_signal = (max_oracle_drift_pct / 2.5).clamp(0.2, 1.0);
            discovered_exploits.push(ComposedProtocolExploit {
                exploit_id: "EXPLOIT-COMPOSED-DOM-053-014".to_string(),
                title: "Multi-Oracle Decimal Normalization Drift (DOM-SUPRA-XORACLE-DECIMALS-053) + Pyth Exponent Staleness (DOM-PYTH-STALENESS-014)".to_string(),
                primary_protocol: "NAVI_Prime".to_string(),
                composed_protocols: vec![
                    "Cetus_CLMM".to_string(),
                    "Scallop".to_string(),
                    "Turbos".to_string(),
                ],
                oracle_provider: "Supra + Pyth + xOracle Multi-Provider Router".to_string(),
                causal_chain: vec![
                    "PRODUCER_DOM_053: Fixed-point scaling mismatch between 8-decimal and 18-decimal oracle feeds".to_string(),
                    "PROPAGATOR_DOM_014: Pyth dynamic exponent shift (-8 to -6) widens valuation divergence".to_string(),
                    "MONETIZER: Cross-protocol sub-cent arbitrage extracts cumulative bad debt".to_string(),
                ],
                estimated_loss_usd: parallax_extraction_usd,
                formal_proof_verified,
                bounty_score: compute_bounty_score(drift_signal, 3),
                remediation_strategy: "Implement dynamic exponent scaling in oracle adapter and reject feeds with decimal normalization drift > 0.05%.".to_string(),
            });
        }

        // 6. Correlate DOM-VOLO-EPOCH-UNSTAKE-TICKET-051 (must be gated on real PARALLAX or prover witness, never protocol strings alone)
        let lst_parallax_divergence = inputs
            .parallax_report
            .as_ref()
            .map(|p| {
                p.observations
                    .iter()
                    .filter(|obs| {
                        (obs.protocol.contains("Aftermath")
                            || obs.protocol.contains("Volo")
                            || obs.protocol.contains("Scallop"))
                            && (!obs.invariant_passed
                                || obs.anomalous_dust_extracted > 0.0
                                || obs.price_divergence_pct > 1.0)
                    })
                    .map(|obs| {
                        obs.price_divergence_pct
                            .max(if obs.anomalous_dust_extracted > 0.0 {
                                1.0
                            } else {
                                0.0
                            })
                    })
                    .fold(0.0_f64, f64::max)
            })
            .unwrap_or(0.0);
        let has_lst_parallax_anomaly = has_parallax_evidence && lst_parallax_divergence > 0.0;
        let has_lst_prover_witness = has_prover_witness
            && (correlated_protocols
                .iter()
                .any(|p| p.contains("Aftermath") || p.contains("Volo") || p.contains("Scallop"))
                || inputs.static_taint_warnings.iter().any(|w| {
                    w.contains("UnstakeTicket")
                        || w.contains("Volo")
                        || w.contains("Aftermath")
                        || w.contains("epoch")
                }));
        if has_lst_parallax_anomaly || has_lst_prover_witness {
            let lst_signal = (lst_parallax_divergence / 2.0).clamp(0.25, 1.0);
            discovered_exploits.push(ComposedProtocolExploit {
                exploit_id: "EXPLOIT-COMPOSED-DOM-051".to_string(),
                title: "Volo UnstakeTicket Cross-Epoch Staking Exchange Rate Arbitrage & Slashing Absorption Lag (DOM-VOLO-EPOCH-UNSTAKE-TICKET-051)".to_string(),
                primary_protocol: "Aftermath".to_string(),
                composed_protocols: vec![
                    "NAVI_Prime".to_string(),
                    "Scallop".to_string(),
                ],
                oracle_provider: "Switchboard & afSUI Staking Oracle".to_string(),
                causal_chain: vec![
                    "PRODUCER_DOM_051: UnstakeTicket redemption formula uses pre-slashing exchange rate across epoch boundary".to_string(),
                    "PROPAGATOR: Validator slashing loss is deferred, creating unbacked ticket redemption window".to_string(),
                    "MONETIZER: Arbitrageur burns vSUI/afSUI for unslashed SUI principal, diluting honest stakers".to_string(),
                ],
                estimated_loss_usd: parallax_extraction_usd,
                formal_proof_verified,
                bounty_score: compute_bounty_score(lst_signal, 3),
                remediation_strategy: "Bind UnstakeTicket redemption rate to post-slashed effective epoch NAV and enforce monotonic epoch transition guards.".to_string(),
            });
        }

        if let Some(prover) = &inputs.prover_report {
            signals_count += 1;
            if prover.counterexample_trace.is_some() {
                signals_count += 1;
            }
        }

        signals_count += inputs.static_taint_warnings.len();

        let top_score = discovered_exploits
            .iter()
            .map(|e| e.bounty_score)
            .fold(0.0, f64::max);

        MultiProtocolSynthesisReport {
            synthesis_id: format!("SYNTHESIS-{}", Utc::now().timestamp_millis()),
            protocols_correlated: correlated_protocols,
            oracles_evaluated: evaluated_oracles,
            raw_signals_ingested: signals_count,
            novel_exploits_discovered: discovered_exploits,
            highest_bounty_score: top_score,
            timestamp: Utc::now().to_rfc3339(),
        }
    }

    /// Computes combinatorial search-space bounds ($\binom{30}{3} = 4,060 \to 796$) without
    /// fabricating hardcoded Pareto candidate scores (`edge_coverage: 88..95`, `reproducibility: 0.93..0.98`).
    /// Returns `top_pareto_elites: Vec::new()` until populated from real measured executions.
    pub fn generate_dynamic_cascade_and_pareto_scores() -> DynamicCascadeParetoReport {
        let total_defect_classes = 30;
        let raw_combinations_count =
            (total_defect_classes * (total_defect_classes - 1) * (total_defect_classes - 2)) / 6;

        let tier1_count = 35 + 20 + 20 + 10 + 10 + 1;
        let tier2_count = 300;
        let tier3_count = 400;

        let total_focused = tier1_count + tier2_count + tier3_count; // 796
        let noise_reduction_pct =
            (1.0 - (total_focused as f64 / raw_combinations_count as f64)) * 100.0;

        DynamicCascadeParetoReport {
            raw_combinations_count,
            tier1_same_channel_count: tier1_count,
            tier2_causal_chains_count: tier2_count,
            tier3_cross_protocol_count: tier3_count,
            total_focused_missions: total_focused,
            noise_reduction_pct,
            protocols_covered: ALL_9_PROTOCOLS.iter().map(|s| s.to_string()).collect(),
            oracles_covered: ALL_4_ORACLES.iter().map(|s| s.to_string()).collect(),
            top_pareto_elites: Vec::new(),
            timestamp: Utc::now().to_rfc3339(),
        }
    }

    /// Executes the full End-to-End Multi-Strategy Audit Workflow across all frameworks,
    /// domain multi-bug combinations, Anti-Loop Circuit Breaker, Anti-FP Gate ($\Phi_{\text{filter}}$),
    /// Dual-Graph state updates, and BigQuery `cloud_sync` streaming.
    pub async fn execute_multi_strategy_audit(
        mission_id: &str,
        gcp_project: &str,
        dry_run: bool,
    ) -> Result<MultiStrategyAuditPipelineReport, String> {
        let mut bandit = Ucb1Bandit::default();
        let (report, _summary) = Self::execute_multi_strategy_audit_with_context(
            mission_id,
            gcp_project,
            dry_run,
            &mut bandit,
            None,
            None,
        )
        .await?;
        Ok(report)
    }

    /// Context-aware Multi-Strategy Audit entrypoint honoring persisted UCB1 priors, dynamic 4D seeds,
    /// and strict Zero-Mock live mode (`dry_run == false`).
    pub async fn execute_multi_strategy_audit_with_context(
        mission_id: &str,
        gcp_project: &str,
        dry_run: bool,
        bandit: &mut Ucb1Bandit,
        seed_override: Option<&crate::search_space_4d::ConcreteExecutionSeed4D>,
        movy_runs_root_override: Option<&str>,
    ) -> Result<(MultiStrategyAuditPipelineReport, AuditExecutionSummary), String> {
        Self::execute_multi_strategy_audit_with_accumulation(
            mission_id,
            gcp_project,
            dry_run,
            bandit,
            seed_override,
            movy_runs_root_override,
            None,
        )
        .await
    }

    /// A long-running caller owns the tracker and supplies it for successive production rounds.
    pub async fn execute_multi_strategy_audit_with_accumulation(
        mission_id: &str,
        gcp_project: &str,
        dry_run: bool,
        bandit: &mut Ucb1Bandit,
        seed_override: Option<&crate::search_space_4d::ConcreteExecutionSeed4D>,
        movy_runs_root_override: Option<&str>,
        mut accumulation: Option<&mut AccumulationTracker>,
    ) -> Result<(MultiStrategyAuditPipelineReport, AuditExecutionSummary), String> {
        // 1. SearchPlanner 3-Tier Cascade Reduction & Trigger Evaluation
        let search_space_reduction = SearchPlanner::compute_cascade_reduction();
        let mut trigger_engine = TriggerEngine::default();
        let mut dual_graph = DualGraphState::new();
        let mut triggers_fired = 0;

        let concrete_seed = seed_override.cloned().unwrap_or_else(|| {
            crate::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
                "NAVI_Prime",
                "market",
                "execute_ptb_call",
                "0x1eabed72c53feb38_vuln_v1",
                341905794,
                42,   // Defect triple ID (0..795)
                1337, // Function-defect eval space ID (0..373739)
            )
        });

        let (selected_arm, _is_exploration) = if dry_run {
            bandit.select_arm_with_reason()
        } else {
            let m_lc = concrete_seed.target_module.to_ascii_lowercase();
            let f_lc = concrete_seed.target_function.to_ascii_lowercase();
            let has_oracle_feed = m_lc.contains("oracle")
                || m_lc.contains("pyth")
                || m_lc.contains("price")
                || f_lc.contains("oracle")
                || f_lc.contains("liquidat");
            let is_pool_drain = f_lc.contains("swap")
                || f_lc.contains("withdraw")
                || f_lc.contains("flash")
                || f_lc.contains("liquidat");
            let (arm, is_exp, _) = bandit.select_arm_contextual_scored(
                &concrete_seed.target_protocol,
                true,
                has_oracle_feed,
                is_pool_drain,
            );
            (arm, is_exp)
        };

        if trigger_engine
            .check_deployment(
                &concrete_seed.package_digest,
                std::slice::from_ref(&concrete_seed.target_protocol),
            )
            .is_some()
        {
            triggers_fired += 1;
        }
        let _ = trigger_engine.check_package_diff(
            &concrete_seed.target_protocol,
            &concrete_seed.package_digest,
            &mut dual_graph,
        );
        if trigger_engine
            .check_protocol_integration(
                &concrete_seed.target_module,
                &concrete_seed.target_protocol,
            )
            .is_some()
        {
            triggers_fired += 1;
        }

        let mut markov = MarkovCampaignMachine::new(mission_id);
        let _ = markov.transition(CampaignState::S1Mapped)?;
        let _ = markov.transition(CampaignState::S2PropertySynthesized)?;
        let _ = markov.transition(CampaignState::S3MultiToolRunning)?;

        // 3. Compile PropertySpecs into Artifacts
        let (_dyn_spec, compiled_spec) =
            crate::generated_invariants::synthesize_dynamic_property_spec(&concrete_seed, None);

        // 4. Dispatch Heavy Framework Runners (Selected UCB1 Arm + Corroborating Runners)
        let arm_execution = crate::search_space_4d::ArmedSeedDispatcher::dispatch_arm_with_seed(
            selected_arm,
            &concrete_seed,
            dry_run,
        )
        .await;

        // Coverage is an observation, not an evidence-gated reward. Defer any
        // bandit update until candidate admission and strict gates have run.
        let measured_coverage = if arm_execution.execution_status == ExecutionStatus::Completed {
            arm_execution.coverage_estimate.clamp(0.0, 1.0)
        } else {
            0.0
        };

        let mut parallax_cfg = ParallaxForkConfig::default();
        parallax_cfg.test_fixture_mode = dry_run;
        parallax_cfg.checkpoint_start = concrete_seed.checkpoint;
        parallax_cfg.checkpoint_end = concrete_seed.checkpoint.saturating_add(10);
        let proto_refs = [concrete_seed.target_protocol.as_str()];
        let parallax = ParallaxForkRunner::new(parallax_cfg)
            .replay_checkpoints(mission_id, if dry_run { None } else { Some(&proto_refs) })
            .await
            .ok();
        if !dry_run {
            if let Some(tracker) = accumulation.as_deref_mut() {
                let _ = record_live_accumulation_round(tracker, parallax.as_ref());
            }
        }
        let prover_target = format!(
            "{}::{}",
            concrete_seed.target_protocol, concrete_seed.target_module
        );
        let prover_smt = if dry_run {
            "(set-logic QF_BV)\n(declare-fun post_debt () (_ BitVec 64))\n(declare-fun min_dust () (_ BitVec 64))\n(assert (and (bvugt post_debt (_ bv0 64)) (bvult post_debt min_dust)))\n(check-sat)\n".to_string()
        } else {
            compiled_spec.smtlib2_qf_bv256_theorem.clone()
        };
        let prover = ProverSmtRunner::new(ProverSmtConfig::default())
            .verify_spec(&prover_target, &prover_smt)
            .await
            .ok();

        let synthesis_report: MultiProtocolSynthesisReport;
        let multi_bug_combination: MultiBugCombinationResult;
        let mut circuit_breaker = AntiLoopCircuitBreaker::new(3, 1e-5);
        let mut tripped_jobs = Vec::new();
        let candidates: Vec<NormalizedResult>;

        if dry_run {
            let inputs = RawFrameworkInputs {
            parallax_report: parallax.clone(),
            prover_report: prover.clone(),
            static_taint_warnings: vec![
                format!("ArmedSeedDispatcher: executed {} with digest {}", selected_arm.name(), arm_execution.raw_output_sha256),
                "Skry: Potential capability leakage in market::delegate_admin".to_string(),
                "Panther: Q64.64 unchecked bit-shift boundary in cetus::tick_math::checked_shlw".to_string(),
            ],
        };

            synthesis_report = Self::synthesize(&inputs);
            let _ = markov.transition(CampaignState::S4AnomalyFlagged)?;
            let _ = markov.transition(CampaignState::S5ForkSimulation)?;

            // 5. Evaluate Domain Multi-Bug Combination (A1 + D1 + E1 + F2 + F1) & Temporal Accumulation
            let shlw_state = CetusShlwState {
                pool_id: "cetus_clmm_sui_usdc".to_string(),
                input_val_high_u128: (1u128 << 64) + 7,
                input_val_low_u128: 500_000,
                shift_bits: 64,
                post_shift_high_u128: 1,
                post_shift_low_u128: 0,
                aborted: false,
            };
            let receipt_state = HotPotatoReceiptState {
                borrow_pool_id: "0xnavi_prime_sui_pool".to_string(),
                repay_pool_id: "0xcetus_spoof_pool".to_string(),
                borrow_asset_type: "0x2::sui::SUI".to_string(),
                repay_asset_type: "0x2::sui::SUI".to_string(),
                receipt_consumed: true,
            };
            let oracle_state = OraclePriceObservation {
                feed_id: "pyth_sui_usd".to_string(),
                price_usd: 2.15,
                confidence_usd: 0.065,
                publish_time_ms: 1_000_000,
                clock_time_ms: 1_022_000,
            };
            let liq_state = LiquidationState {
                position_id: "pos_navi_prime_01".to_string(),
                pre_debt_mist: 500_000_000,
                post_debt_mist: 42,
                repaid_amount_mist: 499_999_958,
                collateral_liquidated_mist: 255_000_000,
            };
            let flash_state = FlashLoanState {
                pool_id: "cetus_sui_usdc".to_string(),
                pre_reserve_mist: 10_000_000_000,
                post_reserve_mist: 9_850_000_000,
                borrowed_amount_mist: 1_000_000_000,
                protocol_fee_mist: 30_000,
            };
            multi_bug_combination = evaluate_multi_bug_combination(
                &shlw_state,
                &receipt_state,
                &oracle_state,
                &liq_state,
                &flash_state,
            );

            let mut accum_tracker =
                AccumulationTracker::new(TemporalZoomLevel::IntraPtb, "WIN-MULTI-01");
            accum_tracker.record_step(850_000_000, 5_000_000, 30_000, 150_000);
            accum_tracker.record_cross_protocol_feedback(145, 15_000, true);

            // 6. Anti-Loop Circuit Breaker Simulation on a stagnant fuzzer task
            for _ in 0..3 {
                let status = circuit_breaker.record_step(
                    ToolArm::MovyFuzzer,
                    0.120000,
                    Some("ERR_HARNESS_ABORT_104".to_string()),
                );
                if status == CircuitBreakerStatus::Tripped {
                    tripped_jobs.push("JOB-FP-004-STAGNANT".to_string());
                    bandit.penalize_arm(ToolArm::MovyFuzzer, 0.50);
                    if trigger_engine
                        .check_stagnation("0xnavi_prime", 3, 3)
                        .is_some()
                    {
                        triggers_fired += 1;
                    }
                }
            }

            // 7. Construct Candidate Pool (3 True Multi-Tool Findings + 5 Synthetic False Positives)
            candidates = vec![
                // TRUE #1: E1 x F2 x F1 confirmed by Movy_Fuzzer + PARALLAX_Fork_Replay
                NormalizedResult {
                    job_id: "JOB-TRUE-001-E1xF2xF1".to_string(),
                    property_id: "PROP_E1_F2_F1_ORACLE_DUST_FLASH".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Movy_Fuzzer".to_string(),
                    target_protocol: "NAVI_Prime".to_string(),
                    target_module: "0xnavi_prime::market".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "oracle_lag_ms": 22000,
                        "post_debt_mist": 42,
                        "net_extracted_mist": accum_tracker.net_accumulated_extraction_mist()
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.945,
                    target_version: "v2".to_string(),
                    package_digest: "sha256_navi_prime_v2".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec!["clock_0x6_monotonic".to_string()],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CONCOLIC-001".to_string(),
                        "EVID-PARALLAX-001".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54000120".to_string()),
                    limitations: vec![],
                    primary_solver_family: "Movy_Fuzzer".to_string(),
                    secondary_solver_family: "PARALLAX_Fork_Replay".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 2500.0,
                    gas_cost_usd: 0.10,
                    ..Default::default()
                },
                // TRUE #2: A1 x D1 x F1 (Cetus checked_shlw + Hot-Potato) confirmed by Sui_Move_Prover + Movy_Fuzzer
                NormalizedResult {
                    job_id: "JOB-TRUE-002-A1xD1xF1".to_string(),
                    property_id: "PROP_A1_D1_CETUS_SHLW_HOT_POTATO".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Sui_Move_Prover".to_string(),
                    target_protocol: "Cetus_CLMM".to_string(),
                    target_module: "0xcetus::clmm_math".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "shift_bits": 64,
                        "input_high_u128": "18446744073709551623",
                        "wrapped_post_shift": 1,
                        "spoofed_repay_pool": "0xcetus_spoof_pool"
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "Movy_Fuzzer".to_string(),
                    p_bounty_score: 0.962,
                    target_version: "v1".to_string(),
                    package_digest: "sha256_cetus_clmm_v1".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "checked_shlw_and_flash_receipt".to_string(),
                    evidence_refs: vec![
                        "EVID-PROVER-002".to_string(),
                        "EVID-CONCOLIC-002".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54000240".to_string()),
                    limitations: vec![],
                    primary_solver_family: "Z3_SMT_BV256".to_string(),
                    secondary_solver_family: "Movy_Fuzzer".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 4800.0,
                    gas_cost_usd: 0.15,
                    ..Default::default()
                },
                // TRUE #3: 5-Bug Mega Combination (A1xD1xE1xF2xF1) confirmed by cvc5_SMT_BV256 + PARALLAX_Fork_Replay
                NormalizedResult {
                    job_id: "JOB-TRUE-003-MEGA-A1xD1xE1xF2xF1".to_string(),
                    property_id: "PROP_MEGA_A1xD1xE1xF2xF1".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "cvc5_SMT_BV256".to_string(),
                    target_protocol: "NAVI_Prime x Cetus_CLMM x Bucket".to_string(),
                    target_module: "multi_protocol_router".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "combination_signature": multi_bug_combination.active_combination_signature,
                        "violated_classes": multi_bug_combination.violated_defect_classes,
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.981,
                    target_version: "v2".to_string(),
                    package_digest: "sha256_multi_router_v2".to_string(),
                    tool_version: "1.1.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "full_5bug_cascade".to_string(),
                    evidence_refs: vec![
                        "EVID-CVC5-003".to_string(),
                        "EVID-PARALLAX-003".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54000500".to_string()),
                    limitations: vec![],
                    primary_solver_family: "cvc5_CryptoMiniSat".to_string(),
                    secondary_solver_family: "PARALLAX_Fork_Replay".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 15400.0,
                    gas_cost_usd: 0.25,
                    ..Default::default()
                },
                // TRUE #4: Cross-Protocol Cascade: NAVI Prime x Suilend x Pyth (Oracle interval unchecked + confidence lag skew)
                NormalizedResult {
                    job_id: "JOB-CASCADE-001-NAVI-SUILEND-PYTH".to_string(),
                    property_id: "PROP_CASCADE_ORACLE_INTERVAL_UNCHECKED".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Movy_Fuzzer".to_string(),
                    target_protocol: "NAVI_Prime x Suilend".to_string(),
                    target_module: "navi::oracle_adapter".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "oracle_lag_ms": 25000,
                        "confidence_spread_pct": 3.8,
                        "arbitrage_profit_mist": 142000000
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.948,
                    target_version: "v2".to_string(),
                    package_digest: "sha256_navi_oracle_v2".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec!["pyth_price_feed_id_valid".to_string()],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CASCADE-001-CONCOLIC".to_string(),
                        "EVID-CASCADE-001-PARALLAX".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54100200".to_string()),
                    limitations: vec![],
                    primary_solver_family: "Movy_MoveVM".to_string(),
                    secondary_solver_family: "PARALLAX_RocksDB".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 1250.0,
                    gas_cost_usd: 0.08,
                    ..Default::default()
                },
                // TRUE #5: Cross-Protocol Cascade: Cetus x NAVI x DeepBook v3 (CLMM shift rounding + NAVI LTV ratio drift + DeepBook sweep)
                NormalizedResult {
                    job_id: "JOB-CASCADE-002-CETUS-NAVI-DEEPBOOK".to_string(),
                    property_id: "PROP_CASCADE_CLMM_LTV_SWEEP".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Sui_Move_Prover".to_string(),
                    target_protocol: "Cetus_CLMM x NAVI_Prime x DeepBook_v3".to_string(),
                    target_module: "cetus::clmm_router".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "q64_rounding_error_mist": 38,
                        "ltv_drift_bps": 45,
                        "clob_sweep_profit_usd": 3200.50
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "Movy_Fuzzer".to_string(),
                    p_bounty_score: 0.965,
                    target_version: "v2".to_string(),
                    package_digest: "sha256_cetus_router_v2".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CASCADE-002-PROVER".to_string(),
                        "EVID-CASCADE-002-CONCOLIC".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54100350".to_string()),
                    limitations: vec![],
                    primary_solver_family: "Z3_SMT_BV256".to_string(),
                    secondary_solver_family: "Movy_MoveVM".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 3200.50,
                    gas_cost_usd: 0.12,
                    ..Default::default()
                },
                // TRUE #6: Cross-Protocol Cascade: Bucket x Suilend x Cetus (Dynamic Field Orphan + Supra decimal scaling drift)
                NormalizedResult {
                    job_id: "JOB-CASCADE-003-BUCKET-SUILEND-CETUS".to_string(),
                    property_id: "PROP_CASCADE_DOF_ORPHAN_DECIMAL_DRIFT".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "cvc5_SMT_BV256".to_string(),
                    target_protocol: "Bucket x Suilend x Cetus_CLMM".to_string(),
                    target_module: "bucket::bottle_manager".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "orphaned_dof_count": 14,
                        "decimal_scaling_divergence_pct": 1.25,
                        "collateral_loss_usd": 5400.0
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.955,
                    target_version: "v1".to_string(),
                    package_digest: "sha256_bucket_bottle_v1".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CASCADE-003-CVC5".to_string(),
                        "EVID-CASCADE-003-PARALLAX".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54100480".to_string()),
                    limitations: vec![],
                    primary_solver_family: "cvc5_CryptoMiniSat".to_string(),
                    secondary_solver_family: "PARALLAX_RocksDB".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 5400.0,
                    gas_cost_usd: 0.15,
                    ..Default::default()
                },
                // TRUE #7: Cross-Protocol Cascade: Aftermath x Volo x Scallop (Volo UnstakeTicket cross-epoch staking exchange rate arbitrage)
                NormalizedResult {
                    job_id: "JOB-CASCADE-004-AFTERMATH-VOLO-SCALLOP".to_string(),
                    property_id: "PROP_CASCADE_VOLO_UNSTAKE_TICKET_ARBITRAGE".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Sui_Move_Prover".to_string(),
                    target_protocol: "Aftermath x Volo x Scallop".to_string(),
                    target_module: "aftermath::unstake_pool".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "pre_slashing_exchange_rate": "1.085",
                        "effective_epoch_rate": "1.042",
                        "dilution_arbitrage_usd": 4800.0
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.952,
                    target_version: "v2".to_string(),
                    package_digest: "sha256_aftermath_unstake_v2".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec!["epoch_transition_timestamp_valid".to_string()],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CASCADE-004-PROVER".to_string(),
                        "EVID-CASCADE-004-PARALLAX".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54100600".to_string()),
                    limitations: vec![],
                    primary_solver_family: "Z3_SMT_BV256".to_string(),
                    secondary_solver_family: "PARALLAX_RocksDB".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 4800.0,
                    gas_cost_usd: 0.09,
                    ..Default::default()
                },
                // TRUE #8: Cross-Protocol Cascade: Scallop x NAVI Prime x Pyth (Obligation key isolation + debt accrual desync + liquidation dust)
                NormalizedResult {
                    job_id: "JOB-CASCADE-005-SCALLOP-NAVI-PYTH".to_string(),
                    property_id: "PROP_SCALLOP_NAVI_DEBT_ACCRUAL_DESYNC".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Sui_Move_Prover".to_string(),
                    target_protocol: "Scallop x NAVI_Prime x Pyth".to_string(),
                    target_module: "scallop::obligation_market".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "unaccrued_interest_mist": 89400000,
                        "pyth_price_lag_ms": 28500,
                        "ltv_threshold_drift_pct": 2.15,
                        "arbitrage_liquidation_dust_usd": 6200.00
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.962,
                    target_version: "v2".to_string(),
                    package_digest: "sha256_scallop_market_v2".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec!["clock_0x6_monotonic".to_string()],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CASCADE-005-PROVER".to_string(),
                        "EVID-CASCADE-005-PARALLAX".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54100750".to_string()),
                    limitations: vec![],
                    primary_solver_family: "Z3_SMT_BV256".to_string(),
                    secondary_solver_family: "PARALLAX_RocksDB".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 6200.00,
                    gas_cost_usd: 0.14,
                    ..Default::default()
                },
                // TRUE #9: Cross-Protocol Cascade: Suilend x DeepBook v3 x Switchboard (Reserve dynamic borrow fee + CLOB sweep + stale round delay)
                NormalizedResult {
                    job_id: "JOB-CASCADE-006-SUILEND-DEEPBOOK-SWITCHBOARD".to_string(),
                    property_id: "PROP_SUILEND_CLOB_SWITCHBOARD_ROUND_DELAY".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "cvc5_SMT_BV256".to_string(),
                    target_protocol: "Suilend x DeepBook_v3 x Switchboard".to_string(),
                    target_module: "suilend::reserve_router".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "switchboard_stale_round_delay_ms": 32000,
                        "clob_bid_spread_discount_bps": 68,
                        "unbacked_borrow_extracted_usd": 8450.00
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "Movy_Fuzzer".to_string(),
                    p_bounty_score: 0.968,
                    target_version: "v2".to_string(),
                    package_digest: "sha256_suilend_router_v2".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CASCADE-006-CVC5".to_string(),
                        "EVID-CASCADE-006-CONCOLIC".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54100880".to_string()),
                    limitations: vec![],
                    primary_solver_family: "cvc5_CryptoMiniSat".to_string(),
                    secondary_solver_family: "Movy_MoveVM".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 8450.00,
                    gas_cost_usd: 0.18,
                    ..Default::default()
                },
                // TRUE #10: Cross-Protocol Cascade: Turbos x Kriya x Supra (CLMM tick truncation + AMM swap + Supra 8-vs-18 decimal drift)
                NormalizedResult {
                    job_id: "JOB-CASCADE-007-TURBOS-KRIYA-SUPRA".to_string(),
                    property_id: "PROP_TURBOS_KRIYA_SUPRA_DECIMAL_DESYNC".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Movy_Fuzzer".to_string(),
                    target_protocol: "Turbos x Kriya x Supra".to_string(),
                    target_module: "turbos::tick_math".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "supra_dora_decimal_scaling_divergence": "10^8 vs 10^18",
                        "tick_truncation_rounding_bias_mist": 92000,
                        "cumulative_cyclical_swap_usd": 3750.00
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.945,
                    target_version: "v1".to_string(),
                    package_digest: "sha256_turbos_kriya_v1".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "cross_protocol_ptb".to_string(),
                    evidence_refs: vec![
                        "EVID-CASCADE-007-CONCOLIC".to_string(),
                        "EVID-CASCADE-007-PARALLAX".to_string(),
                    ],
                    reproduction_ref: Some("checkpoint_54100990".to_string()),
                    limitations: vec![],
                    primary_solver_family: "Movy_MoveVM".to_string(),
                    secondary_solver_family: "PARALLAX_RocksDB".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 3750.00,
                    gas_cost_usd: 0.11,
                    ..Default::default()
                },
                // FALSE POSITIVE #1: Single-Tool unconfirmed alarm (Violates Rule 4)
                NormalizedResult {
                    job_id: "JOB-FP-001-SINGLE-TOOL".to_string(),
                    property_id: "PROP_UNCONFIRMED_01".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Movy_Fuzzer".to_string(),
                    target_protocol: "Suilend".to_string(),
                    target_module: "0xsuilend::reserve".to_string(),
                    counterexample_witness: Some(serde_json::json!({"abort_code": 101})),
                    dual_tool_confirmation: false,
                    secondary_tool: "".to_string(),
                    p_bounty_score: 0.75,
                    target_version: "v1".to_string(),
                    package_digest: "sha256_suilend_v1".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "reserve".to_string(),
                    evidence_refs: vec!["EVID-FP-01".to_string()],
                    reproduction_ref: None,
                    limitations: vec![],
                    primary_solver_family: "Movy_Fuzzer".to_string(),
                    secondary_solver_family: "".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    ..Default::default()
                },
                // FALSE POSITIVE #2: Same-Backend / Z3-Echo pseudo-confirmation (Violates Rule 4/5)
                NormalizedResult {
                    job_id: "JOB-FP-002-Z3-ECHO".to_string(),
                    property_id: "PROP_Z3_ECHO_02".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Sui_Move_Prover".to_string(),
                    target_protocol: "Scallop".to_string(),
                    target_module: "0xscallop::spool".to_string(),
                    counterexample_witness: Some(serde_json::json!({"z3_model": "x = 0"})),
                    dual_tool_confirmation: true,
                    secondary_tool: "Z3_SMT_Script".to_string(),
                    p_bounty_score: 0.90,
                    target_version: "v1".to_string(),
                    package_digest: "sha256_scallop_v1".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "spool".to_string(),
                    evidence_refs: vec!["EVID-FP-02".to_string()],
                    reproduction_ref: None,
                    limitations: vec![],
                    primary_solver_family: "Z3_SMT".to_string(),
                    secondary_solver_family: "Z3_SMT".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    ..Default::default()
                },
                // FALSE POSITIVE #3: Missing Counterexample Witness (Violates Rule 3)
                NormalizedResult {
                    job_id: "JOB-FP-003-NO-WITNESS".to_string(),
                    property_id: "PROP_NO_WITNESS_03".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Movy_Fuzzer".to_string(),
                    target_protocol: "DeepBook_v3".to_string(),
                    target_module: "0xdeepbook::clob".to_string(),
                    counterexample_witness: None,
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.91,
                    target_version: "v3".to_string(),
                    package_digest: "sha256_deepbook_v3".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "clob".to_string(),
                    evidence_refs: vec!["EVID-FP-03".to_string()],
                    reproduction_ref: None,
                    limitations: vec![],
                    primary_solver_family: "Movy_Fuzzer".to_string(),
                    secondary_solver_family: "PARALLAX_Fork_Replay".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    reproduced_on_fork: true,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: true,
                    delta_accum_usd: 2500.0,
                    gas_cost_usd: 0.10,
                    ..Default::default()
                },
                // FALSE POSITIVE #4: Loop-Stalled campaign tripped by Anti-Loop Circuit Breaker
                NormalizedResult {
                    job_id: "JOB-FP-004-STAGNANT".to_string(),
                    property_id: "PROP_LOOP_STALL_04".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Movy_Fuzzer".to_string(),
                    target_protocol: "Kriya".to_string(),
                    target_module: "0xkriya::amm".to_string(),
                    counterexample_witness: Some(serde_json::json!({"abort": 104})),
                    dual_tool_confirmation: true,
                    secondary_tool: "PARALLAX_Fork_Replay".to_string(),
                    p_bounty_score: 0.89,
                    target_version: "v1".to_string(),
                    package_digest: "sha256_kriya_v1".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "amm".to_string(),
                    evidence_refs: vec!["EVID-FP-04".to_string()],
                    reproduction_ref: None,
                    limitations: vec![],
                    primary_solver_family: "Movy_Fuzz".to_string(),
                    secondary_solver_family: "PARALLAX_Fork_Replay".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    ..Default::default()
                },
                // FALSE POSITIVE #5: Static-only AST warning without dynamic/formal verification
                NormalizedResult {
                    job_id: "JOB-FP-005-STATIC-ONLY".to_string(),
                    property_id: "PROP_STATIC_LINT_05".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Skry_TreeSitter_CPG".to_string(),
                    target_protocol: "Turbos".to_string(),
                    target_module: "0xturbos::router".to_string(),
                    counterexample_witness: Some(serde_json::json!({"lint": "visibility_warning"})),
                    dual_tool_confirmation: true,
                    secondary_tool: "Revela_Decompiler".to_string(),
                    p_bounty_score: 0.88,
                    target_version: "v1".to_string(),
                    package_digest: "sha256_turbos_v1".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![],
                    coverage_scope: "router".to_string(),
                    evidence_refs: vec!["EVID-FP-05".to_string()],
                    reproduction_ref: None,
                    limitations: vec![],
                    primary_solver_family: "Skry_Static".to_string(),
                    secondary_solver_family: "Revela_Static".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    ..Default::default()
                },
                // FALSE POSITIVE #6: Move compiler lint warning on balance::join (Rejected by Rule 8)
                NormalizedResult {
                    job_id: "JOB-FP-006-LINT-BALANCE-JOIN".to_string(),
                    property_id: "PROP_UNCHECKED_RETURN_COLLATERAL".to_string(),
                    execution_status: ExecutionStatus::Completed,
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: "Movy_Static".to_string(),
                    target_protocol: "NAVI_Prime".to_string(),
                    target_module: "0xnavi_prime::cross_margin_pool".to_string(),
                    counterexample_witness: Some(serde_json::json!({
                        "lint": "unused_value without direct assignment",
                        "callee": "balance::join"
                    })),
                    dual_tool_confirmation: true,
                    secondary_tool: "Movy_ISSTA26_Fuzzer".to_string(),
                    p_bounty_score: 0.975,
                    target_version: "v18".to_string(),
                    package_digest: "sha256_navi_prime_v18".to_string(),
                    tool_version: "1.0.0".to_string(),
                    assumptions: vec![
                        "StaticUncheckedReturn: balance::join return value dropped".to_string()
                    ],
                    coverage_scope: "cross_margin_pool::deposit_collateral".to_string(),
                    evidence_refs: vec!["EVID-LINT-001".to_string()],
                    reproduction_ref: None,
                    limitations: vec![],
                    primary_solver_family: "Movy_Static".to_string(),
                    secondary_solver_family: "Movy_Fuzzer".to_string(),
                    vacuous_requires_check: false,
                    patched_gt_false_positives: 0,
                    telemetry: None,
                    ..Default::default()
                },
            ];
        } else {
            // LIVE EXECUTION PATH (`!dry_run`): strictly consume real runtime outputs; zero hardcoded findings.
            let mut live_taint_warnings = Vec::new();
            if arm_execution.has_witness {
                live_taint_warnings.push(format!(
                    "ArmedSeedDispatcher witness on {}::{} via {} (digest={})",
                    concrete_seed.target_module,
                    concrete_seed.target_function,
                    selected_arm.name(),
                    arm_execution.raw_output_sha256
                ));
            }
            for inv in &arm_execution.violated_invariants {
                live_taint_warnings.push(format!("ViolatedInvariant: {}", inv));
            }
            let inputs = RawFrameworkInputs {
                parallax_report: parallax.clone(),
                prover_report: prover.clone(),
                static_taint_warnings: live_taint_warnings,
            };
            synthesis_report = Self::synthesize(&inputs);

            let observed_oracle = parallax
                .as_ref()
                .and_then(|p| p.observations.first())
                .and_then(|o| o.oracle_states.iter().find(|os| os.is_stale));
            let observed_lag_ms = observed_oracle.map(|o| o.staleness_ms).unwrap_or(0);
            let observed_extraction = parallax
                .as_ref()
                .map(|p| p.total_anomalous_extraction_usd)
                .unwrap_or(0.0);
            let neutral_shlw = CetusShlwState {
                pool_id: concrete_seed.target_protocol.clone(),
                input_val_high_u128: 0,
                input_val_low_u128: 0,
                shift_bits: 0,
                post_shift_high_u128: 0,
                post_shift_low_u128: 0,
                aborted: false,
            };
            let neutral_receipt = HotPotatoReceiptState {
                borrow_pool_id: concrete_seed.target_module.clone(),
                repay_pool_id: concrete_seed.target_module.clone(),
                borrow_asset_type: "0x2::sui::SUI".to_string(),
                repay_asset_type: "0x2::sui::SUI".to_string(),
                receipt_consumed: true,
            };
            let live_oracle = OraclePriceObservation {
                feed_id: observed_oracle
                    .map(|o| o.provider.clone())
                    .unwrap_or_else(|| "none".to_string()),
                price_usd: observed_oracle.map(|o| o.price_usd).unwrap_or(1.0),
                confidence_usd: observed_oracle.map(|o| o.confidence_usd).unwrap_or(0.0),
                publish_time_ms: 1_000_000,
                clock_time_ms: 1_000_000 + observed_lag_ms,
            };
            let live_liq = LiquidationState {
                position_id: format!("pos_{}", concrete_seed.target_function),
                pre_debt_mist: 0,
                post_debt_mist: 0,
                repaid_amount_mist: 0,
                collateral_liquidated_mist: 0,
            };
            let live_flash = FlashLoanState {
                pool_id: concrete_seed.target_module.clone(),
                pre_reserve_mist: 1_000_000,
                post_reserve_mist: 1_000_000,
                borrowed_amount_mist: 0,
                protocol_fee_mist: 0,
            };
            multi_bug_combination = evaluate_multi_bug_combination(
                &neutral_shlw,
                &neutral_receipt,
                &live_oracle,
                &live_liq,
                &live_flash,
            );

            let err_sig = if arm_execution.execution_status == ExecutionStatus::Completed {
                None
            } else {
                Some(format!(
                    "ARM_STATUS_{:?}_EXIT_{}",
                    arm_execution.execution_status, arm_execution.exit_code
                ))
            };
            let cb_status = circuit_breaker.record_step(selected_arm, measured_coverage, err_sig);
            let live_job_id = format!(
                "JOB-LIVE-{}-{}-DT{}",
                mission_id, concrete_seed.target_protocol, concrete_seed.defect_triple_id
            );
            if cb_status == CircuitBreakerStatus::Tripped {
                tripped_jobs.push(live_job_id.clone());
                bandit.penalize_arm(selected_arm, 0.25);
            }

            let mut live_candidates = Vec::new();
            let prover_has_ce = prover
                .as_ref()
                .is_some_and(|p| p.counterexample_trace.is_some());
            let parallax_repro = parallax.as_ref().is_some_and(|p| {
                p.reproduced_on_fork
                    && (p.total_anomalous_extraction_usd > 0.0 || p.checkpoints_replayed > 0)
            });

            if arm_execution.has_witness || prover_has_ce {
                let mut secondary_tool = String::new();
                let mut secondary_family = String::new();
                let mut dual_confirmed = false;

                if arm_execution.has_witness && prover_has_ce {
                    secondary_tool = "Sui_Move_Prover".to_string();
                    secondary_family = "Z3_SMT_BV256".to_string();
                    dual_confirmed = arm_execution.telemetry.solver_family != secondary_family;
                } else if parallax_repro {
                    secondary_tool = "PARALLAX_Fork_Replay".to_string();
                    secondary_family = "PARALLAX_Tonic_gRPC".to_string();
                    dual_confirmed = arm_execution.telemetry.solver_family != secondary_family;
                }

                let mut evidence_refs = vec![format!(
                    "sha256:{}:{}",
                    selected_arm.name(),
                    &arm_execution.raw_output_sha256
                        [..12.min(arm_execution.raw_output_sha256.len())]
                )];
                if let Some(ref p) = prover {
                    if let Some(ref t) = p.counterexample_trace {
                        evidence_refs
                            .push(format!("smt:{}", t.chars().take(48).collect::<String>()));
                    }
                }

                live_candidates.push(NormalizedResult {
                    job_id: live_job_id,
                    property_id: compiled_spec.property_id.clone(),
                    execution_status: arm_execution.execution_status.clone(),
                    property_status: PropertyStatus::ViolationCandidate,
                    evaluated_tool: selected_arm.name().to_string(),
                    target_protocol: concrete_seed.target_protocol.clone(),
                    target_module: format!(
                        "{}::{}",
                        concrete_seed.target_module, concrete_seed.target_function
                    ),
                    counterexample_witness: arm_execution.counterexample_trace.clone().or_else(|| {
                        prover
                            .as_ref()
                            .and_then(|p| p.counterexample_trace.as_ref())
                            .map(|t| serde_json::json!({"prover_trace": t}))
                    }),
                    dual_tool_confirmation: dual_confirmed,
                    secondary_tool,
                    p_bounty_score: if parallax_repro && dual_confirmed {
                        crate::result_schema::compute_two_witness_posterior(
                            0.15, 0.90, 0.10, 0.90, 0.10,
                        )
                    } else {
                        (arm_execution.coverage_estimate * 0.70).clamp(0.10, 0.80)
                    },
                    target_version: concrete_seed.package_digest.clone(),
                    package_digest: concrete_seed.package_digest.clone(),
                    tool_version: "0.1.0".to_string(),
                    assumptions: vec![format!("checkpoint:{}", concrete_seed.checkpoint)],
                    coverage_scope: format!(
                        "{}::{}",
                        concrete_seed.target_module, concrete_seed.target_function
                    ),
                    evidence_refs,
                    reproduction_ref: parallax
                        .as_ref()
                        .filter(|p| p.reproduced_on_fork)
                        .map(|p| p.fork_snapshot_sha256.clone()),
                    limitations: if parallax_repro {
                        vec![]
                    } else {
                        vec!["PARALLAX fork replay did not confirm anomalous extraction".to_string()]
                    },
                    primary_solver_family: arm_execution.telemetry.solver_family.clone(),
                    secondary_solver_family: secondary_family,
                    vacuous_requires_check: arm_execution.telemetry.vacuous_requires_check,
                    patched_gt_false_positives: 0,
                    telemetry: Some(arm_execution.telemetry.clone()),
                    reproduced_on_fork: parallax_repro,
                    capability_authorization_valid: true,
                    negative_cache_hit: false,
                    formal_invariant_violated: arm_execution.has_witness || prover_has_ce,
                    delta_accum_usd: observed_extraction,
                    gas_cost_usd: 0.0,
                    ..Default::default()
                });
            }

            let is_isolated = std::env::var("SHADOW_ISOLATED").ok().is_some_and(|v| {
                matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "yes")
            });
            if !is_isolated || movy_runs_root_override.is_some() {
                let default_movy_root = crate::storage_router::resolve_movy_runs_dir();
                let default_movy_root_str = default_movy_root.to_string_lossy();
                let movy_root = movy_runs_root_override.unwrap_or(default_movy_root_str.as_ref());
                let raw_ingest = Self::ingest_live_movy_crashes_and_oracles(movy_root, false);
                let raw_crashes = raw_ingest.records;
                let proto_lc = concrete_seed.target_protocol.to_ascii_lowercase();
                let mut seen_sigs = std::collections::HashSet::new();
                let scoped_crashes: Vec<MovyCrashRecord> = raw_crashes
                    .into_iter()
                    .filter(|c| {
                        let camp_lc = c.campaign.to_ascii_lowercase();
                        let camp_prefix = camp_lc.split('_').next().unwrap_or("");
                        proto_lc == "all"
                            || camp_lc.contains(&proto_lc)
                            || (!camp_prefix.is_empty() && proto_lc.contains(camp_prefix))
                            || c.module_name.to_ascii_lowercase().contains(&proto_lc)
                    })
                    .filter(|c| {
                        seen_sigs.insert((
                            c.campaign.clone(),
                            c.module_name.clone(),
                            c.function_name.clone(),
                            c.abort_code,
                            c.oracle_type.clone(),
                        ))
                    })
                    .take(32)
                    .collect();
                live_candidates.extend(Self::convert_live_movy_crashes_with_parallax(
                    &scoped_crashes,
                    parallax.as_ref(),
                ));
            }

            if !live_candidates.is_empty() {
                let _ = markov.transition(CampaignState::S4AnomalyFlagged)?;
                let _ = markov.transition(CampaignState::S5ForkSimulation)?;
            }
            candidates = live_candidates;
        }

        // 8. Run Anti-False-Positive Filter (\Phi_{filter}) & Ground-Truth Gate
        if markov.current_state == CampaignState::S5ForkSimulation {
            let _ = markov.transition(CampaignState::S6IndependentCheck)?;
        }
        let mut anti_fp_filter_report = apply_phi_anti_fp_filter(&candidates, &tripped_jobs);

        // Enforce ValidationGate + StrictGateVerdict (Gate A isolation, Gate B >= 0.9346, Gate D breaker, Gate C net > $100)
        let validation_gate = crate::validation_gate::ValidationGate::from_registry_file(
            std::path::Path::new("data/knowledge/sui_mainnet_live_registry.json"),
        )
        .unwrap_or_default();
        let mut strictly_verified = Vec::new();
        let mut technical_sub_threshold = Vec::new();
        for verified in anti_fp_filter_report.passed_verified_findings.drain(..) {
            let source_hint = format!(
                "{}/{}/{}",
                verified.coverage_scope, verified.target_protocol, verified.target_module
            );
            let target_verdict = validation_gate.evaluate_target(
                &source_hint,
                &verified.package_digest,
                &verified.property_id,
                &verified.assumptions,
            );
            match &target_verdict {
                crate::validation_gate::TargetIsolationVerdict::RejectedBenignLint { reason } => {
                    anti_fp_filter_report
                        .rejected_false_positives
                        .push((verified.job_id, format!("REJECTED_LINT_FP: {}", reason)));
                    continue;
                }
                crate::validation_gate::TargetIsolationVerdict::RejectedUnverifiedTarget {
                    reason,
                } => {
                    if !dry_run || !verified.package_digest.starts_with("sha256_") {
                        anti_fp_filter_report.rejected_false_positives.push((
                            verified.job_id,
                            format!("REJECTED_GATE_A_UNVERIFIED_TARGET: {}", reason),
                        ));
                        continue;
                    }
                }
                _ => {}
            }
            let gate_a_quarantine = if verified.is_calibration_benchmark()
                || matches!(
                    target_verdict,
                    crate::validation_gate::TargetIsolationVerdict::CalibrationOnly { .. }
                )
                || verified
                    .target_module
                    .to_ascii_lowercase()
                    .contains("isolated_markets")
                || verified
                    .target_module
                    .to_ascii_lowercase()
                    .contains("defensive_audit")
                || verified.package_digest.eq_ignore_ascii_case(
                    "0x89201948d9ef1d6d4916da05a0f500d6224b0492f0ec441ec53c3048779c84d6",
                ) {
                Some(GateAQuarantineReason::MockOrTestModule)
            } else {
                None
            };
            let gate_d_tripped = tripped_jobs.iter().any(|id| id == &verified.job_id);
            let self_equity_usd = verified
                .counterexample_witness
                .as_ref()
                .and_then(|w| w.get("attacker_self_equity_usd").and_then(|v| v.as_f64()))
                .filter(|v| v.is_finite() && *v >= 0.0)
                .unwrap_or(0.0);
            let strict_verdict = StrictGateVerdict::evaluate(
                gate_a_quarantine,
                verified.p_bounty_score,
                gate_d_tripped,
                verified.delta_accum_usd,
                self_equity_usd,
            );
            if strict_verdict.economic_bounty_eligible {
                strictly_verified.push(verified);
            } else if strict_verdict.is_technical_witness_sub_threshold() {
                // E2 technical witness <= $100: NEVER classify as rejected FP!
                technical_sub_threshold.push(verified);
            } else {
                let reason = strict_verdict
                    .rejection_reason
                    .unwrap_or_else(|| "REJECTED_STRICT_GATE".to_string());
                anti_fp_filter_report
                    .rejected_false_positives
                    .push((verified.job_id, reason));
            }
        }
        anti_fp_filter_report.passed_verified_findings = strictly_verified;
        anti_fp_filter_report.technical_witnesses_sub_threshold = technical_sub_threshold;
        // Withheld E1 candidates do not record a pull, advance an arm mean, or
        // become a positive finding merely because the selected tool had coverage.
        let measured_reward = if !anti_fp_filter_report.passed_verified_findings.is_empty() {
            bandit.update_reward(selected_arm, 1.0);
            1.0
        } else if !anti_fp_filter_report
            .technical_witnesses_sub_threshold
            .is_empty()
        {
            bandit.update_reward(selected_arm, 0.75);
            0.75
        } else {
            bandit.cancel_pending_selections(selected_arm);
            0.0
        };
        if anti_fp_filter_report.total_candidates_evaluated > 0 {
            anti_fp_filter_report.filter_rejection_rate_pct =
                (anti_fp_filter_report.rejected_false_positives.len() as f64
                    / anti_fp_filter_report.total_candidates_evaluated as f64)
                    * 100.0;
        }

        for verified in &anti_fp_filter_report.passed_verified_findings {
            dual_graph.add_execution_node(DualGraphNode {
                id: verified.job_id.clone(),
                label: "Finding".to_string(),
                graph_plane: "EXECUTION_GRAPH".to_string(),
                assertion_status: AssertionStatus::Confirmed,
                source_ref: verified.target_module.clone(),
                observed_at: Utc::now().timestamp_millis() as u64,
                package_digest: verified.package_digest.clone(),
                evidence_refs: verified.evidence_refs.clone(),
                properties: Default::default(),
            });
        }
        for (rejected_id, reason) in &anti_fp_filter_report.rejected_false_positives {
            let disposition = candidates
                .iter()
                .find(|candidate| candidate.job_id == *rejected_id)
                .map(|candidate| classify_evidence_disposition(candidate, reason))
                .unwrap_or(EvidenceDisposition::Unverified);
            let contradicted = disposition == EvidenceDisposition::Falsified;
            dual_graph.add_execution_node(DualGraphNode {
                id: rejected_id.clone(),
                label: if contradicted {
                    "RejectedCandidate"
                } else {
                    "UnverifiedCandidate"
                }
                .to_string(),
                graph_plane: "EXECUTION_GRAPH".to_string(),
                assertion_status: if contradicted {
                    AssertionStatus::Contradicted
                } else {
                    AssertionStatus::Hypothesized
                },
                source_ref: "phi_anti_fp_filter".to_string(),
                observed_at: Utc::now().timestamp_millis() as u64,
                package_digest: concrete_seed.package_digest.clone(),
                evidence_refs: vec![],
                properties: Default::default(),
            });
        }

        let confirmed_count = dual_graph
            .execution_nodes
            .values()
            .filter(|n| n.assertion_status == AssertionStatus::Confirmed)
            .count();
        let contradicted_count = dual_graph
            .execution_nodes
            .values()
            .filter(|n| n.assertion_status == AssertionStatus::Contradicted)
            .count();

        if !anti_fp_filter_report.passed_verified_findings.is_empty() {
            let _ = markov.transition(CampaignState::S8AcceptedBounty)?;
        } else if !markov.current_state.is_absorbing() {
            let _ = markov.transition(CampaignState::S7NegativeCache)?;
        }

        // 9. Stream only Ground-Truth-Verified Findings to BigQuery via CloudSyncClient
        let mut sync_cfg = CloudSyncConfig::default();
        sync_cfg.gcp_project = gcp_project.to_string();
        sync_cfg.dry_run = dry_run;
        let sync_client = CloudSyncClient::new(sync_cfg);

        let rows_to_stream: Vec<serde_json::Value> = anti_fp_filter_report
            .passed_verified_findings
            .iter()
            .map(|f| {
                serde_json::json!({
                    "job_id": f.job_id,
                    "property_id": f.property_id,
                    "target_protocol": f.target_protocol,
                    "target_module": f.target_module,
                    "evaluated_tool": f.evaluated_tool,
                    "secondary_tool": f.secondary_tool,
                    "p_bounty_score": f.p_bounty_score,
                    "package_digest": f.package_digest,
                    "status": "CONFIRMED_GROUND_TRUTH",
                    "execution_status": format!("{:?}", f.execution_status),
                    "property_status": format!("{:?}", f.property_status),
                    "counterexample_witness": f.counterexample_witness.as_ref().map(|w| serde_json::to_string(w).unwrap_or_else(|_| "{}".to_string())),
                    "dual_tool_confirmation": f.dual_tool_confirmation,
                    "target_version": f.target_version,
                    "tool_version": f.tool_version,
                    "coverage_scope": f.coverage_scope,
                    "primary_solver_family": f.primary_solver_family,
                    "secondary_solver_family": f.secondary_solver_family,
                    "raw_payload": serde_json::to_string(f).unwrap_or_else(|_| "{}".to_string())
                })
            })
            .collect();

        let bigquery_sync_result = if !dry_run && rows_to_stream.is_empty() {
            BigQueryStreamResult {
                destination_table: format!("{}.shadow_asi_arch.verified_invariants", gcp_project),
                rows_inserted: 0,
                row_ids: Vec::new(),
                dry_run: false,
                status: "skipped_zero_verified_findings".to_string(),
                timestamp: Utc::now().to_rfc3339(),
            }
        } else {
            sync_client
                .stream_to_bigquery_with_failover(&rows_to_stream, None)
                .await?
        };

        let dynamic_cascade_report = if dry_run {
            Some(Self::generate_dynamic_cascade_and_pareto_scores())
        } else {
            None
        };

        let summary = AuditExecutionSummary {
            selected_arm,
            measured_reward,
            duration_ms: arm_execution.duration_ms,
            arm_execution_status: arm_execution.execution_status.clone(),
            arm_has_witness: arm_execution.has_witness,
            parallax_reproduced: parallax.as_ref().is_some_and(|p| p.reproduced_on_fork),
            prover_has_counterexample: prover
                .as_ref()
                .is_some_and(|p| p.counterexample_trace.is_some()),
            target_protocol: concrete_seed.target_protocol,
            target_module: concrete_seed.target_module,
            target_function: concrete_seed.target_function,
            package_digest: concrete_seed.package_digest,
            defect_triple_id: concrete_seed.defect_triple_id,
        };

        Ok((
            MultiStrategyAuditPipelineReport {
                mission_id: mission_id.to_string(),
                search_space_reduction,
                dynamic_cascade_report,
                markov_final_state: markov.current_state.state_name().to_string(),
                triggers_fired,
                multi_bug_combination,
                synthesis_report,
                anti_fp_filter_report,
                circuit_breaker_tripped_on_stagnant_job: !tripped_jobs.is_empty(),
                dual_graph_confirmed_nodes: confirmed_count,
                dual_graph_contradicted_nodes: contradicted_count,
                bigquery_sync_result,
                accumulation_snapshot: if dry_run {
                    None
                } else {
                    accumulation.map(|tracker| tracker.clone())
                },
                timestamp: Utc::now().to_rfc3339(),
            },
            summary,
        ))
    }

    /// Ingests live Movy crashes from disk campaigns (`/srv/shadow/prod/movy_runs`) or structured oracle logs.
    /// Strictly filters out local calibration harnesses (`movy_isolated_markets`, `suilend_defensive_audit`,
    /// `navi_prime_defensive_audit`, `shadow_canary_pkg`, `movy_post_*`) as CalibrationHarnessFP,
    /// retaining only verified live Mainnet target modules.
    ///
    /// `DirectoryMissing` and `ReadDirFailed` are not the same as `Complete` with zero records.
    pub fn ingest_live_movy_crashes_and_oracles(
        movy_runs_root: &str,
        allow_test_fallback: bool,
    ) -> MovyCrashIngest {
        let mut results = Vec::new();
        let mut files_unreadable: usize = 0;
        let root = std::path::Path::new(movy_runs_root);

        let is_calibration_harness = |module: &str, func: &str| -> bool {
            module.contains("movy_isolated_markets")
                || module.contains("suilend_defensive_audit")
                || module.contains("navi_prime_defensive_audit")
                || module.contains("shadow_canary_pkg")
                || func.contains("movy_post_")
        };

        let status = if !root.exists() || !root.is_dir() {
            MovyCrashReadStatus::DirectoryMissing
        } else {
            match std::fs::read_dir(root) {
                Err(_) => MovyCrashReadStatus::ReadDirFailed,
                Ok(entries) => {
                    for entry in entries.flatten() {
                        let path = entry.path();
                        if !path.is_dir() {
                            continue;
                        }
                        let campaign = path
                            .file_name()
                            .and_then(|s| s.to_str())
                            .unwrap_or("unknown")
                            .to_string();
                        let crash_dirs = [
                            path.join("output_latest").join("crashes"),
                            path.join("crashes"),
                            path.join("output").join("crashes"),
                        ];
                        for cdir in &crash_dirs {
                            if !(cdir.exists() && cdir.is_dir()) {
                                continue;
                            }
                            let c_entries = match std::fs::read_dir(cdir) {
                                Ok(entries) => entries,
                                Err(_) => {
                                    files_unreadable += 1;
                                    continue;
                                }
                            };
                            for c_entry in c_entries.flatten() {
                                let cpath = c_entry.path();
                                if !cpath.is_file() {
                                    continue;
                                }
                                let fname =
                                    cpath.file_name().and_then(|s| s.to_str()).unwrap_or("");
                                let looks_like_crash = (fname.ends_with(".json")
                                    && !fname.starts_with('.'))
                                    || fname.starts_with("crash_")
                                    || fname.contains("id_");
                                if !looks_like_crash {
                                    continue;
                                }
                                let content = match std::fs::read_to_string(&cpath) {
                                    Ok(content) => content,
                                    Err(_) => {
                                        files_unreadable += 1;
                                        continue;
                                    }
                                };
                                let Ok(val) = serde_json::from_str::<serde_json::Value>(&content)
                                else {
                                    files_unreadable += 1;
                                    continue;
                                };
                                let module_name = val
                                    .get("module")
                                    .or_else(|| val.get("module_name"))
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("unknown")
                                    .to_string();
                                let func_name = val
                                    .get("function")
                                    .or_else(|| val.get("function_name"))
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("unknown")
                                    .to_string();
                                let oracle_type = val
                                    .get("oracle")
                                    .or_else(|| val.get("oracle_type"))
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("TypedBugOracle")
                                    .to_string();
                                let abort_code = val.get("abort_code").and_then(|v| v.as_u64());
                                if is_calibration_harness(&module_name, &func_name) {
                                    continue;
                                }
                                let smt_verified_flag = val
                                    .get("smt_verified")
                                    .and_then(|v| v.as_bool())
                                    .unwrap_or(false);
                                let revela_cfg = val
                                    .get("revela_decompiled_cfg")
                                    .and_then(|v| v.as_str())
                                    .map(|s| s.to_string());
                                let scanner_tpl = val
                                    .get("movescanner_template")
                                    .and_then(|v| v.as_str())
                                    .map(|s| s.to_string());
                                results.push(MovyCrashRecord {
                                    campaign: campaign.clone(),
                                    crash_id: fname.to_string(),
                                    oracle_type,
                                    module_name,
                                    function_name: func_name,
                                    abort_code,
                                    revela_decompiled_cfg: revela_cfg,
                                    movescanner_template: scanner_tpl,
                                    smt_verified: smt_verified_flag,
                                    raw_path: cpath.to_string_lossy().to_string(),
                                });
                            }
                        }
                    }
                    MovyCrashReadStatus::Complete
                }
            }
        };

        // Zero-Mock cleanup: NEVER silently fall back to hardcoded `canonical_verified_mainnet_movy_crashes()`
        // in production or when `movy_runs_root` has no real crashes on disk.
        let _ = allow_test_fallback;

        MovyCrashIngest {
            records: results,
            status,
            files_unreadable,
        }
    }

    /// Deprecated empty placeholder kept only for API compatibility; returns no fabricated crash records.
    pub fn canonical_verified_mainnet_movy_crashes() -> Vec<MovyCrashRecord> {
        Vec::new()
    }

    /// Converts live MovyCrashRecord entries strictly from observed PARALLAX fork confirmation without fixed `$8500` assumptions.
    pub fn convert_live_movy_crashes_with_parallax(
        crashes: &[MovyCrashRecord],
        parallax: Option<&ParallaxReplayReport>,
    ) -> Vec<NormalizedResult> {
        let parallax_repro = parallax.is_some_and(|p| {
            p.reproduced_on_fork
                && (p.total_anomalous_extraction_usd > 0.0 || p.checkpoints_replayed > 0)
        });
        let parallax_usd = parallax
            .map(|p| p.total_anomalous_extraction_usd)
            .unwrap_or(0.0);
        crashes
            .iter()
            .map(|c| NormalizedResult {
                job_id: format!("JOB-MOVY-LIVE-{}", c.crash_id),
                property_id: format!(
                    "PROP_MOVY_{}_{}",
                    c.oracle_type.to_uppercase(),
                    c.function_name.to_uppercase()
                ),
                execution_status: ExecutionStatus::Completed,
                property_status: PropertyStatus::ViolationCandidate,
                evaluated_tool: "Movy_Sovereign_Fuzzer".to_string(),
                target_protocol: c.campaign.clone(),
                target_module: c.module_name.clone(),
                counterexample_witness: Some(serde_json::json!({
                    "oracle_type": c.oracle_type,
                    "function_name": c.function_name,
                    "abort_code": c.abort_code,
                    "movescanner_template": c.movescanner_template,
                    "smt_verified": c.smt_verified,
                    "raw_path": c.raw_path,
                })),
                dual_tool_confirmation: c.smt_verified,
                secondary_tool: if c.smt_verified {
                    "cvc5_SMT_BV256".to_string()
                } else {
                    "None".to_string()
                },
                p_bounty_score: if c.smt_verified && parallax_repro {
                    crate::result_schema::compute_two_witness_posterior(
                        0.15, 0.90, 0.10, 0.90, 0.10,
                    )
                } else {
                    0.420
                },
                target_version: "v2".to_string(),
                package_digest: format!("sha256_movy_{}", c.campaign),
                tool_version: "0.0.4".to_string(),
                assumptions: vec!["live_movy_crash_log".to_string()],
                coverage_scope: format!("function_{}", c.function_name),
                evidence_refs: if c.smt_verified {
                    vec![
                        format!("EVID-MOVY-{}", c.crash_id),
                        "EVID-SMT-BV256".to_string(),
                    ]
                } else {
                    vec![format!("EVID-MOVY-{}", c.crash_id)]
                },
                reproduction_ref: Some(c.raw_path.clone()),
                limitations: if parallax_repro {
                    vec![]
                } else {
                    vec!["Unconfirmed on live PARALLAX fork".to_string()]
                },
                primary_solver_family: "Movy_MoveVM_TreeTracer".to_string(),
                secondary_solver_family: if c.smt_verified {
                    "cvc5_SMT_BV256".to_string()
                } else {
                    String::new()
                },
                vacuous_requires_check: false,
                patched_gt_false_positives: 0,
                telemetry: None,
                reproduced_on_fork: parallax_repro,
                capability_authorization_valid: true,
                negative_cache_hit: false,
                formal_invariant_violated: c.smt_verified,
                delta_accum_usd: if parallax_repro { parallax_usd } else { 0.0 },
                gas_cost_usd: 0.0,
                ..Default::default()
            })
            .collect()
    }

    /// Converts MovyCrashRecord entries into honest unconfirmed `NormalizedResult` candidates
    /// (zero fabricated `$8500.0`, `0.958`, `reproduced_on_fork: true`, or blind `dual_tool_confirmation`).
    pub fn convert_movy_crashes_to_candidates(
        crashes: &[MovyCrashRecord],
    ) -> Vec<NormalizedResult> {
        Self::convert_live_movy_crashes_with_parallax(crashes, None)
    }

    fn resolve_verified_mainnet_package_for_token(
        token: &str,
    ) -> Option<(&'static str, &'static str, &'static str)> {
        let lc = token.trim().to_ascii_lowercase();
        if lc.contains("mock")
            || lc.contains("canary")
            || lc.contains("defensive_audit")
            || lc.contains("isolated_markets")
        {
            return None;
        }
        if lc.contains("cetus") {
            Some((
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                "pool",
                "flash_swap",
            ))
        } else if lc.contains("navi") {
            Some((
                "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f",
                "lending",
                "borrow",
            ))
        } else if lc.contains("suilend") {
            Some((
                "0xf95b06141ed4a174f239417323bde3f209b972cad59314132a47a5980f891a2d",
                "lending_market",
                "borrow",
            ))
        } else if lc.contains("deepbook") {
            Some((
                "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
                "pool",
                "swap_exact_base_for_quote",
            ))
        } else if lc.contains("scallop") {
            Some((
                "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
                "borrow",
                "borrow",
            ))
        } else if lc.contains("aftermath") {
            Some((
                "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
                "swap",
                "swap_exact_in",
            ))
        } else if lc.contains("turbos") {
            Some((
                "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
                "swap_router",
                "swap_a_b",
            ))
        } else if lc.contains("bucket") {
            Some((
                "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
                "buck",
                "borrow",
            ))
        } else if lc.contains("kriya") {
            Some((
                "0xa0eba10b173538c8fecca1dff298e4854029cc5b1e584b9dd6a75247c951ae25",
                "spot_dex",
                "swap_token_x",
            ))
        } else {
            None
        }
    }

    fn parse_call_spec_or_protocol(raw: &str) -> Option<(String, String, String)> {
        let trimmed = raw.trim();
        if trimmed.is_empty() {
            return None;
        }
        let lc = trimmed.to_ascii_lowercase();
        if lc.contains("mock")
            || lc.contains("canary")
            || lc.contains("defensive_audit")
            || lc.contains("isolated_markets")
        {
            return None;
        }
        let parts: Vec<&str> = trimmed
            .split("::")
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .collect();
        if parts.len() >= 3 && parts[0].starts_with("0x") && parts[0].len() >= 10 {
            return Some((
                parts[0].to_string(),
                parts[1].to_string(),
                parts[2].to_string(),
            ));
        }
        if let Some((pkg, def_mod, def_fn)) =
            Self::resolve_verified_mainnet_package_for_token(trimmed)
        {
            let m = if parts.len() >= 2 {
                parts[parts.len() - 2]
            } else {
                def_mod
            };
            let f = if parts.len() >= 3 {
                parts[parts.len() - 1]
            } else {
                def_fn
            };
            return Some((pkg.to_string(), m.to_string(), f.to_string()));
        }
        None
    }

    /// Synthesizes concrete multi-protocol candidate PTB JSON seeds (with embedded unsigned BCS
    /// `tx_bcs_hex` for `movy` & `FullForkPtbVerifier`) from `RollingCrossProtocolWindow` +
    /// `AutoComboCandidate` into `<seeds_dir>/cross_protocol_ptb_*.json` (`PKG-20A`).
    /// Strictly zero mock defaults: returns empty if fewer than 2 real protocols correlate.
    pub fn synthesize_and_emit_cross_protocol_ptb_seeds(
        window: &crate::cross_protocol_correlator::RollingCrossProtocolWindow,
        auto_combos: &[crate::dual_graph::AutoComboCandidate],
        seeds_dir: &std::path::Path,
        checkpoint: u64,
    ) -> Vec<SynthesizedCrossProtocolPtbSeed> {
        let mut emitted = Vec::new();
        let mut candidate_chains: Vec<(
            String,
            Vec<String>,
            Vec<(String, String, String)>,
            Vec<String>,
        )> = Vec::new();

        // 1. AutoCombo chains (producer -> propagator -> monetizer)
        for (idx, combo) in auto_combos.iter().take(6).enumerate() {
            let mut calls = Vec::new();
            let mut protos = Vec::new();
            for step in [
                &combo.producer_id,
                &combo.propagator_id,
                &combo.monetizer_id,
            ] {
                if let Some(parsed) = Self::parse_call_spec_or_protocol(step) {
                    if !protos
                        .iter()
                        .any(|p: &String| p.eq_ignore_ascii_case(&parsed.0))
                    {
                        protos.push(parsed.0.clone());
                    }
                    calls.push(parsed);
                }
            }
            if calls.len() >= 2 && protos.len() >= 2 {
                let shared_objs: Vec<String> = window
                    .slices()
                    .iter()
                    .flat_map(|s| s.shared_objects.iter().cloned())
                    .filter(|id| id.starts_with("0x") && id.len() >= 10)
                    .take(8)
                    .collect();
                candidate_chains.push((
                    format!("autocombo_{}", idx + 1),
                    protos,
                    calls,
                    shared_objs,
                ));
            }
        }

        // 2. RollingCrossProtocolWindow distinct protocol slices
        if candidate_chains.is_empty() {
            let mut slice_calls = Vec::new();
            let mut slice_protos = Vec::new();
            let mut slice_objs = Vec::new();
            for sl in window.slices() {
                if slice_protos
                    .iter()
                    .any(|p: &String| p.eq_ignore_ascii_case(&sl.protocol))
                {
                    continue;
                }
                let raw_hint = format!("{}::{}", sl.protocol, sl.module_id);
                if let Some(parsed) = Self::parse_call_spec_or_protocol(&raw_hint)
                    .or_else(|| Self::parse_call_spec_or_protocol(&sl.protocol))
                {
                    slice_protos.push(sl.protocol.clone());
                    slice_calls.push(parsed);
                    for obj in &sl.shared_objects {
                        if obj.starts_with("0x")
                            && obj.len() >= 10
                            && !slice_objs
                                .iter()
                                .any(|x: &String| x.eq_ignore_ascii_case(obj))
                        {
                            slice_objs.push(obj.clone());
                        }
                    }
                }
                if slice_calls.len() >= 3 {
                    break;
                }
            }
            if slice_calls.len() >= 2 && slice_protos.len() >= 2 {
                candidate_chains.push((
                    "window_pair".to_string(),
                    slice_protos,
                    slice_calls,
                    slice_objs,
                ));
            }
        }

        if candidate_chains.is_empty() {
            return emitted;
        }
        if std::fs::create_dir_all(seeds_dir).is_err() {
            return emitted;
        }

        let mut seen_hdc_sigs: Vec<crate::storage_router::HdcSignature4096> = Vec::new();
        for (tag, protos, calls, mut shared_objs) in candidate_chains.into_iter().take(4) {
            // Pull canonical verified SharedObjects for participating protocols if window lacked them
            if shared_objs.is_empty() {
                for p in &protos {
                    for (_, oid) in
                        crate::parallax_fork::ParallaxForkRunner::resolve_protocol_shared_objects(p)
                    {
                        if !shared_objs.iter().any(|x| x.eq_ignore_ascii_case(oid)) {
                            shared_objs.push(oid.to_string());
                        }
                    }
                }
            }
            let inputs_json: Vec<serde_json::Value> = shared_objs
                .iter()
                .take(8)
                .map(|id| {
                    serde_json::json!({
                        "SharedObject": {
                            "id": id,
                            "initial_shared_version": 1,
                            "mutable": true
                        }
                    })
                })
                .collect();
            let cmds_json: Vec<serde_json::Value> = calls
                .iter()
                .enumerate()
                .map(|(ci, (pkg, m, f))| {
                    let arg_idx = if inputs_json.is_empty() {
                        Vec::new()
                    } else {
                        vec![serde_json::json!({"Input": ci % inputs_json.len()})]
                    };
                    serde_json::json!({
                        "Call": {
                            "module_id": pkg,
                            "module_name": m,
                            "function": f,
                            "arguments": arg_idx
                        }
                    })
                })
                .collect();

            let mut seed_doc = serde_json::json!({
                "seed_id": format!("cross_protocol_ptb_{}_cp{}", tag, checkpoint),
                "provenance": "CROSS_PROTOCOL_WINDOW_SYNTHESIZED",
                "checkpoint": checkpoint,
                "protocols": protos,
                "fail_closed_e3": true,
                "sequence": {
                    "inputs": inputs_json,
                    "commands": cmds_json
                }
            });
            let raw_no_bcs = serde_json::to_vec(&seed_doc).unwrap_or_default();
            // HdcSignature4096 POPCNT deduplication (strictly outside Gate B/C, PKG-72)
            let hdc_sig = crate::storage_router::HdcSignature4096::from_bytes(&raw_no_bcs);
            if seen_hdc_sigs
                .iter()
                .any(|prev| prev.hamming_distance(&hdc_sig) < 640)
            {
                continue;
            }
            seen_hdc_sigs.push(hdc_sig);
            let bcs_opt = crate::parallax_fork::ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&raw_no_bcs);
            let bcs_ready = if let Some(ref bcs) = bcs_opt {
                let hex_str: String = bcs.iter().map(|b| format!("{:02x}", b)).collect();
                if let Some(obj) = seed_doc.as_object_mut() {
                    obj.insert("tx_bcs_hex".to_string(), serde_json::Value::String(hex_str));
                }
                true
            } else {
                false
            };

            let file_name = format!("cross_protocol_ptb_{}_cp{}.json", tag, checkpoint);
            let dst = seeds_dir.join(&file_name);
            let tmp = seeds_dir.join(format!("{}.tmp", file_name));
            if let Ok(pretty) = serde_json::to_string_pretty(&seed_doc) {
                if std::fs::write(&tmp, &pretty).is_ok() && std::fs::rename(&tmp, &dst).is_ok() {
                    emitted.push(SynthesizedCrossProtocolPtbSeed {
                        seed_id: format!("cross_protocol_ptb_{}_cp{}", tag, checkpoint),
                        file_path: dst.display().to_string(),
                        protocols: protos,
                        checkpoint,
                        command_count: calls.len(),
                        shared_object_ids: shared_objs,
                        bcs_ready,
                    });
                }
            }
        }
        emitted
    }

    /// Deduplicates synthesized cross-protocol PTB seeds using 4096-bit `HdcSignature4096`
    /// POPCNT Hamming distance (`min_hamming_bits`, strictly outside Gate B/C, `PKG-72`).
    pub fn deduplicate_ptb_seeds_with_hdc4096(
        seeds: Vec<SynthesizedCrossProtocolPtbSeed>,
        min_hamming_bits: u32,
    ) -> Vec<SynthesizedCrossProtocolPtbSeed> {
        let mut seen: Vec<crate::storage_router::HdcSignature4096> = Vec::new();
        let mut out = Vec::with_capacity(seeds.len());
        for seed in seeds {
            let key = format!(
                "{}|{}|{}|{}",
                seed.protocols.join(","),
                seed.checkpoint,
                seed.command_count,
                seed.shared_object_ids.join(",")
            );
            let sig = crate::storage_router::HdcSignature4096::from_bytes(key.as_bytes());
            if seen
                .iter()
                .any(|prev| prev.hamming_distance(&sig) < min_hamming_bits)
            {
                continue;
            }
            seen.push(sig);
            out.push(seed);
        }
        out
    }

    /// Executes a fail-closed `S0..S8` Continuous Falsification State Machine audit transition pass
    /// backed by `shadow_campaign_controller::state_machine::ContinuousFalsificationStateMachine`
    /// using ONLY real post-gate daemon evidence (0 mock defaults; `S8AcceptedBountyPayout` requires
    /// verified `e3_bounty_confirmed == true`) (`PKG-20A`).
    pub fn evaluate_continuous_falsification_fsm(
        job_id: &str,
        protocol: &str,
        module_id: &str,
        witness_candidate_found: bool,
        fork_reproduced: bool,
        e2_technical_verified: bool,
        e3_bounty_confirmed: bool,
    ) -> ContinuousFalsificationTransitionSummary {
        use shadow_campaign_controller::state_machine::{
            CampaignState, ContinuousFalsificationStateMachine,
        };

        let mut fsm = ContinuousFalsificationStateMachine::new(job_id);
        let _ = fsm.transition_to(
            CampaignState::S1TargetIngestedCpgMapped,
            "Target ingested and mapped in Dual-Graph",
            serde_json::json!({"protocol": protocol, "module": module_id}),
        );
        let _ = fsm.transition_to(
            CampaignState::S2TripletSelectedPropertySynthesized,
            "Adaptive property spec synthesized",
            serde_json::json!({"protocol": protocol}),
        );
        let _ = fsm.transition_to(
            CampaignState::S3MultiToolExecution,
            "Multi-tool verification executed",
            serde_json::json!({"witness_candidate": witness_candidate_found}),
        );

        let fail_closed_reason = if !witness_candidate_found {
            let _ = fsm.transition_to(
                CampaignState::S7StateCleanedNegativeCache,
                "No live witness candidate observed (fail-closed)",
                serde_json::json!({"e3": false}),
            );
            Some("NO_LIVE_WITNESS_CANDIDATE".to_string())
        } else {
            let _ = fsm.transition_to(
                CampaignState::S4CandidateAnomalyFlagged,
                "Live witness candidate flagged",
                serde_json::json!({"fork_reproduced": fork_reproduced}),
            );
            let _ = fsm.transition_to(
                CampaignState::S5ForkSimulationTraceMinimization,
                "PARALLAX full-fork replay evaluated",
                serde_json::json!({"fork_reproduced": fork_reproduced}),
            );
            if !fork_reproduced && !e2_technical_verified {
                let _ = fsm.transition_to(
                    CampaignState::S7StateCleanedNegativeCache,
                    "Fork simulation unconfirmed (fail-closed)",
                    serde_json::json!({"e3": false}),
                );
                Some("FORK_REPLAY_UNCONFIRMED".to_string())
            } else {
                let _ = fsm.transition_to(
                    CampaignState::S6IndependentCheckScopeGate,
                    "Independent Anti-FP & StrictGateVerdict evaluated",
                    serde_json::json!({"e2": e2_technical_verified, "e3": e3_bounty_confirmed}),
                );
                if e3_bounty_confirmed && fork_reproduced {
                    let _ = fsm.transition_to(
                        CampaignState::S8AcceptedBountyPayout,
                        "E3 verified bounty confirmed on unpatched fork > $100",
                        serde_json::json!({"e3": true}),
                    );
                    None
                } else if e2_technical_verified {
                    // Preserve E2 sub-threshold at S6 (never falsify as S7, never promote to S8!)
                    Some("E2_TECHNICAL_WITNESS_SUB_THRESHOLD_HELD_AT_S6".to_string())
                } else {
                    let _ = fsm.transition_to(
                        CampaignState::S7StateCleanedNegativeCache,
                        "Gate rejected candidate (fail-closed)",
                        serde_json::json!({"e3": false}),
                    );
                    Some("STRICT_GATE_REJECTED".to_string())
                }
            }
        };

        let mut state_path = vec!["S0_Idle_Monitoring".to_string()];
        for rec in &fsm.history {
            state_path.push(rec.to_state.state_name().to_string());
        }
        let is_accepted_bounty = fsm.current_state == CampaignState::S8AcceptedBountyPayout;
        ContinuousFalsificationTransitionSummary {
            job_id: job_id.to_string(),
            final_state: fsm.current_state.state_name().to_string(),
            transitions_count: fsm.history.len(),
            state_path,
            is_accepted_bounty,
            fail_closed_reason,
        }
    }
}

/// Concrete multi-protocol candidate PTB seed emitted to the durable IPC seed lane
/// (`/srv/shadow/prod/ipc/seeds/cross_protocol_ptb_*.json`; `/dev/shm` is volatile-only).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SynthesizedCrossProtocolPtbSeed {
    pub seed_id: String,
    pub file_path: String,
    pub protocols: Vec<String>,
    pub checkpoint: u64,
    pub command_count: usize,
    pub shared_object_ids: Vec<String>,
    pub bcs_ready: bool,
}

/// Real `S0..S8` Continuous Falsification FSM transition summary recorded per daemon iteration (`PKG-20A`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ContinuousFalsificationTransitionSummary {
    pub job_id: String,
    pub final_state: String,
    pub transitions_count: usize,
    pub state_path: Vec<String>,
    pub is_accepted_bounty: bool,
    pub fail_closed_reason: Option<String>,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_ingest_live_movy_crashes_and_filter_calibration_harness() {
        // Non-existent path must return empty (zero hardcoded fallback fabrication).
        let missing = MultiProtocolAggregator::ingest_live_movy_crashes_and_oracles(
            "/non/existent/path/for/test",
            true,
        );
        assert!(
            missing.records.is_empty(),
            "Missing crash dir must return empty without hardcoded mocks"
        );
        assert_eq!(missing.status, MovyCrashReadStatus::DirectoryMissing);
        assert_eq!(missing.files_unreadable, 0);

        // Real temp crash JSON directory: calibration harnesses are filtered, real DeFi crashes stay unconfirmed until fork replay.
        let tmp =
            std::env::temp_dir().join(format!("shadow_movy_crash_ingest_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        let crash_dir = tmp.join("cetus_clmm").join("output_latest").join("crashes");
        std::fs::create_dir_all(&crash_dir).unwrap();
        std::fs::write(
            crash_dir.join("prod_001.json"),
            r#"{"module":"0xcetus::clmm_math","function":"checked_shlw","oracle":"PrecisionLossOracle"}"#,
        )
        .unwrap();
        std::fs::write(
            crash_dir.join("calib_002.json"),
            r#"{"module":"navi_prime_defensive_audit::vault","function":"movy_post_check","oracle":"TypedBugOracle"}"#,
        )
        .unwrap();

        let ingest = MultiProtocolAggregator::ingest_live_movy_crashes_and_oracles(
            tmp.to_str().unwrap(),
            false,
        );
        let _ = std::fs::remove_dir_all(&tmp);

        assert_eq!(ingest.status, MovyCrashReadStatus::Complete);
        assert_eq!(ingest.records.len(), 1);
        assert_eq!(ingest.records[0].module_name, "0xcetus::clmm_math");
        assert!(
            !ingest.records[0].smt_verified,
            "Raw crash JSON must not blindly set smt_verified=true"
        );

        let candidates =
            MultiProtocolAggregator::convert_movy_crashes_to_candidates(&ingest.records);
        assert_eq!(candidates.len(), 1);
        assert_eq!(candidates[0].evaluated_tool, "Movy_Sovereign_Fuzzer");
        assert!(!candidates[0].dual_tool_confirmation);
        assert!(!candidates[0].reproduced_on_fork);
        assert_eq!(candidates[0].delta_accum_usd, 0.0);
    }

    #[test]
    fn test_synthesize_gates_exploits_on_real_evidence_and_defaults_prover_false() {
        use crate::parallax_fork::{
            DynamicFieldIsolationState, OracleProviderState, ParallaxReplayReport,
            ProtocolReplayObservation,
        };
        use crate::prover_smt::ProverVerificationReport;

        // 1. Protocol names + static warnings + non-reproduced PARALLAX (extraction == 0.0) + None prover
        // must NOT synthesize EXPLOIT-COMPOSED-DOM-* or set formal_proof_verified = true.
        let unconfirmed_parallax = ParallaxReplayReport {
            mission_id: "M-NO-REPRO".to_string(),
            fork_snapshot_sha256: "abc".to_string(),
            checkpoints_replayed: 10,
            protocols_evaluated: vec![
                "Aftermath".to_string(),
                "Scallop".to_string(),
                "Bucket".to_string(),
            ],
            oracles_evaluated: vec!["Pyth".to_string()],
            simulated_oracle_lag_ms: 20_000,
            total_anomalous_extraction_usd: 0.0,
            observations: vec![ProtocolReplayObservation {
                protocol: "Bucket".to_string(),
                checkpoint_seq: 1,
                oracle_price_usd: 2.0,
                spot_price_usd: 2.05,
                price_divergence_pct: 2.5,
                share_ratio_delta: 0.0,
                anomalous_dust_extracted: 0.0,
                dynamic_field_check: DynamicFieldIsolationState {
                    parent_object_id: "0x1".to_string(),
                    dynamic_field_count: 1,
                    has_orphaned_keys: true,
                    has_type_collision: false,
                },
                oracle_states: vec![OracleProviderState {
                    provider: "Pyth".to_string(),
                    price_usd: 2.0,
                    confidence_usd: 0.01,
                    staleness_ms: 20_000,
                    is_stale: true,
                }],
                invariant_passed: true,
            }],
            reproduced_on_fork: false,
            temporal_window: "w".to_string(),
            status: "ok".to_string(),
            grpc_streaming_active: false,
            grpc_endpoint_used: String::new(),
            timestamp: String::new(),
        };

        let no_evidence = MultiProtocolAggregator::synthesize(&RawFrameworkInputs {
            parallax_report: Some(unconfirmed_parallax.clone()),
            prover_report: None,
            static_taint_warnings: vec!["CFG dead-loop detected".to_string()],
        });
        assert!(
            no_evidence.novel_exploits_discovered.is_empty(),
            "Must not emit composed exploits without fork reproduction + extraction or prover counterexample"
        );

        // 2. Real PARALLAX reproduction + extraction with prover_report = None -> formal_proof_verified must be false
        let mut confirmed_parallax = unconfirmed_parallax;
        confirmed_parallax.reproduced_on_fork = true;
        confirmed_parallax.total_anomalous_extraction_usd = 500.0;
        let parallax_only = MultiProtocolAggregator::synthesize(&RawFrameworkInputs {
            parallax_report: Some(confirmed_parallax.clone()),
            prover_report: None,
            static_taint_warnings: vec![],
        });
        assert!(!parallax_only.novel_exploits_discovered.is_empty());
        for exp in &parallax_only.novel_exploits_discovered {
            assert!(
                !exp.formal_proof_verified,
                "formal_proof_verified must default to false when prover_report is None"
            );
            assert!(exp.bounty_score > 0.0 && exp.bounty_score < 0.99);
        }

        // 3. Adding explicit prover counterexample flips formal_proof_verified to true and raises bounty_score
        let with_prover = MultiProtocolAggregator::synthesize(&RawFrameworkInputs {
            parallax_report: Some(confirmed_parallax),
            prover_report: Some(ProverVerificationReport {
                module_id: "0xbucket::bottle".to_string(),
                spec_name: "spec".to_string(),
                prover_backend: "z3".to_string(),
                verification_passed: false,
                counterexample_trace: Some("sat (model ...)".to_string()),
                z3_resource_units: 100,
                duration_ms: 5,
                timestamp: String::new(),
            }),
            static_taint_warnings: vec![],
        });
        assert!(with_prover
            .novel_exploits_discovered
            .iter()
            .all(|e| e.formal_proof_verified));
        assert!(with_prover.highest_bounty_score > parallax_only.highest_bounty_score);
    }
}
