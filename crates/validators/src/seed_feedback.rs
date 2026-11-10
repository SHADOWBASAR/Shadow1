//! Z3 Counterexample Seed Feedback Loop & Multi-Defect Triplet Synthesizer.
//!
//! Transforms formal Z3 / sui-prover SMT counterexample models into high-priority
//! concolic seeds for Concolic and live mutation inputs for Movy, enabling automated
//! exploration of boundary conditions across multi-protocol cascades.

use serde::{Deserialize, Serialize};

/// Strategy used to mutate a Z3 boundary witness into complementary fuzzing seeds.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum MutationStrategy {
    /// Exact BitVector value extracted from Z3 SAT model (e.g. n = 2^192).
    ExactBoundary,
    /// Edge case boundary + 1 (tests upper fencepost).
    BoundaryPlusOne,
    /// Edge case boundary - 1 (tests lower fencepost).
    BoundaryMinusOne,
    /// Inverted bitmask over high-order bits (e.g. bits 192..255).
    BitFlipHighBits,
    /// Sub-satoshi dust epsilon (e.g. 1 MIST dust residual).
    DustEpsilon,
}

/// BitVector counterexample witness from Z3.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Z3BitVectorWitness {
    pub variable_name: String,
    pub bitwidth: u32,
    pub raw_hex: String,
    pub high_u128: u128,
    pub low_u128: u128,
    pub interpretation: String,
}

impl Z3BitVectorWitness {
    /// Parses a 256-bit hexadecimal string (e.g. "0x00000000000000010000000000000000") into high and low u128s.
    pub fn new_u256(var_name: &str, hex_str: &str, interpretation: &str) -> Self {
        let clean = hex_str.trim().trim_start_matches("0x").trim_start_matches("#x");
        let padded = format!("{:0>64}", clean);
        let high_str = &padded[0..32];
        let low_str = &padded[32..64];

        let high_u128 = u128::from_str_radix(high_str, 16).unwrap_or(0);
        let low_u128 = u128::from_str_radix(low_str, 16).unwrap_or(0);

        Self {
            variable_name: var_name.to_string(),
            bitwidth: 256,
            raw_hex: format!("0x{}", padded),
            high_u128,
            low_u128,
            interpretation: interpretation.to_string(),
        }
    }

    /// Converts the 256-bit value into a 32-byte big-endian vector.
    pub fn to_bytes_be(&self) -> Vec<u8> {
        let mut bytes = Vec::with_capacity(32);
        bytes.extend_from_slice(&self.high_u128.to_be_bytes());
        bytes.extend_from_slice(&self.low_u128.to_be_bytes());
        bytes
    }

    /// Converts the 256-bit value into a 32-byte little-endian vector (standard Move BCS format).
    pub fn to_bytes_le(&self) -> Vec<u8> {
        let mut bytes = Vec::with_capacity(32);
        bytes.extend_from_slice(&self.low_u128.to_le_bytes());
        bytes.extend_from_slice(&self.high_u128.to_le_bytes());
        bytes
    }
}

/// A mutated seed variant ready for ingestion by Concolic or Movy.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FuzzingSeedVariant {
    pub seed_id: String,
    pub target_framework: String,
    pub target_variable: String,
    pub strategy: MutationStrategy,
    pub bcs_bytes_hex: String,
    pub decimal_representation: String,
    pub is_high_priority_queue: bool,
}

/// Composed Multi-Defect Triplet combining Producer, Propagator, and Monetizer.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MultiDefectTriplet {
    pub triplet_id: String,
    pub producer_defect: String,
    pub propagator_defect: String,
    pub monetizer_defect: String,
    pub target_protocols: Vec<String>,
    pub injected_z3_seeds: Vec<FuzzingSeedVariant>,
    pub expected_attack_vector: String,
}

/// Seed Transmuter that converts formal SMT counterexamples into operational fuzzer inputs.
pub struct Z3SeedFeedbackTransmuter;

impl Z3SeedFeedbackTransmuter {
    /// Transmutes a set of Z3 BitVector witnesses into Concolic concolic input seeds.
    pub fn transmute_to_concolic_seeds(witnesses: &[Z3BitVectorWitness]) -> Vec<FuzzingSeedVariant> {
        let mut seeds = Vec::new();

        for (i, w) in witnesses.iter().enumerate() {
            // 1. Exact boundary seed
            seeds.push(FuzzingSeedVariant {
                seed_id: format!("SEED-Concolic-{}-EXACT", i + 1),
                target_framework: "Concolic Concolic Engine".to_string(),
                target_variable: w.variable_name.clone(),
                strategy: MutationStrategy::ExactBoundary,
                bcs_bytes_hex: format!("0x{}", hex::encode_hex(&w.to_bytes_le())),
                decimal_representation: format!("high={}, low={}", w.high_u128, w.low_u128),
                is_high_priority_queue: true,
            });

            // 2. Boundary Plus One
            let (mut high_plus, mut low_plus) = (w.high_u128, w.low_u128);
            let (new_low, overflow) = low_plus.overflowing_add(1);
            low_plus = new_low;
            if overflow {
                high_plus = high_plus.saturating_add(1);
            }
            let plus_w = Z3BitVectorWitness {
                variable_name: w.variable_name.clone(),
                bitwidth: w.bitwidth,
                raw_hex: format!("0x{:032x}{:032x}", high_plus, low_plus),
                high_u128: high_plus,
                low_u128: low_plus,
                interpretation: "Boundary + 1".to_string(),
            };
            seeds.push(FuzzingSeedVariant {
                seed_id: format!("SEED-Concolic-{}-PLUS1", i + 1),
                target_framework: "Concolic Concolic Engine".to_string(),
                target_variable: w.variable_name.clone(),
                strategy: MutationStrategy::BoundaryPlusOne,
                bcs_bytes_hex: format!("0x{}", hex::encode_hex(&plus_w.to_bytes_le())),
                decimal_representation: format!("high={}, low={}", high_plus, low_plus),
                is_high_priority_queue: true,
            });

            // 3. Boundary Minus One
            let (mut high_minus, mut low_minus) = (w.high_u128, w.low_u128);
            let (new_low_m, underflow) = low_minus.overflowing_sub(1);
            low_minus = new_low_m;
            if underflow && high_minus > 0 {
                high_minus -= 1;
            }
            let minus_w = Z3BitVectorWitness {
                variable_name: w.variable_name.clone(),
                bitwidth: w.bitwidth,
                raw_hex: format!("0x{:032x}{:032x}", high_minus, low_minus),
                high_u128: high_minus,
                low_u128: low_minus,
                interpretation: "Boundary - 1".to_string(),
            };
            seeds.push(FuzzingSeedVariant {
                seed_id: format!("SEED-Concolic-{}-MINUS1", i + 1),
                target_framework: "Concolic Concolic Engine".to_string(),
                target_variable: w.variable_name.clone(),
                strategy: MutationStrategy::BoundaryMinusOne,
                bcs_bytes_hex: format!("0x{}", hex::encode_hex(&minus_w.to_bytes_le())),
                decimal_representation: format!("high={}, low={}", high_minus, low_minus),
                is_high_priority_queue: true,
            });
        }

        seeds
    }

    /// Transmutes witnesses into Movy production fuzzing corpus inputs with live object mutation tags.
    pub fn transmute_to_movy_corpus(witnesses: &[Z3BitVectorWitness]) -> Vec<FuzzingSeedVariant> {
        let mut seeds = Vec::new();

        for (i, w) in witnesses.iter().enumerate() {
            // Movy uses high-priority PTB parameter mutators
            seeds.push(FuzzingSeedVariant {
                seed_id: format!("SEED-MOVY-{}-BITFLIP", i + 1),
                target_framework: "Movy Production Fuzzer".to_string(),
                target_variable: w.variable_name.clone(),
                strategy: MutationStrategy::BitFlipHighBits,
                bcs_bytes_hex: format!("0x{}", hex::encode_hex(&w.to_bytes_le())),
                decimal_representation: format!("high={}, low={}", w.high_u128, w.low_u128),
                is_high_priority_queue: true,
            });

            seeds.push(FuzzingSeedVariant {
                seed_id: format!("SEED-MOVY-{}-DUST", i + 1),
                target_framework: "Movy Production Fuzzer".to_string(),
                target_variable: "dust_delta_coin".to_string(),
                strategy: MutationStrategy::DustEpsilon,
                bcs_bytes_hex: "0x0100000000000000".to_string(), // 1 MIST in u64 LE
                decimal_representation: "1 MIST".to_string(),
                is_high_priority_queue: true,
            });
        }

        seeds
    }

    /// Synthesizes an end-to-end Multi-Defect Triplet (e.g. A1 x D1 x F1) by combining the Z3
    /// witness (e.g. checked_shlw bitmask overflow) with downstream protocol targets.
    pub fn synthesize_multi_defect_triplet(
        triplet_id: &str,
        witnesses: &[Z3BitVectorWitness],
        target_protocols: &[String],
    ) -> MultiDefectTriplet {
        let mut injected_seeds = Self::transmute_to_concolic_seeds(witnesses);
        injected_seeds.extend(Self::transmute_to_movy_corpus(witnesses));

        MultiDefectTriplet {
            triplet_id: triplet_id.to_string(),
            producer_defect: "A1_BitmaskShiftOverflow".to_string(),
            propagator_defect: "D1_HotPotatoPoolSubstitution".to_string(),
            monetizer_defect: "F1_FlashLoanAmplification".to_string(),
            target_protocols: target_protocols.to_vec(),
            injected_z3_seeds: injected_seeds,
            expected_attack_vector: "Z3 bitmask overflow (n >= 2^192) truncates tick range -> Cetus pool ratio skews -> NAVI flash-loan extracts collateral dust".to_string(),
        }
    }
}

mod hex {
    pub fn encode_hex(bytes: &[u8]) -> String {
        bytes.iter().map(|b| format!("{:02x}", b)).collect()
    }
}
