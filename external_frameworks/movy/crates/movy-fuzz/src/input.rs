use std::hash::Hash;
use std::io::Read;
use std::str::FromStr;
use std::sync::{OnceLock, RwLock};
use std::time::{Duration, Instant};
use std::{
    collections::{BTreeMap, BTreeSet},
    fmt::Display,
};

use libafl::inputs::Input;
use libafl_bolts::fs::write_file_atomic;
use libafl_bolts::generic_hash_std;
use movy_replay::tracer::op::{CmpOp, Log, Magic};
use movy_types::input::{FunctionIdent, MoveAddress, MoveSequence, MoveSequenceCall};
use serde::{Deserialize, Serialize};

use crate::executor::{ExecutionExtraOutcome, ExecutionOutcome};
use crate::flash::FlashWrapper;
use crate::meta::FuzzMetadata;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MoveFuzzInput {
    pub sequence: MoveSequence,

    // Input Metadata
    pub outcome: Option<ExecutionOutcome>,
    pub magic_number_pool: BTreeMap<String, BTreeMap<String, BTreeMap<String, BTreeSet<Vec<u8>>>>>,
    pub flash: Option<FlashWrapper>,
    pub display: Option<String>,
}

impl Display for MoveFuzzInput {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.format_impl())
    }
}

impl Hash for MoveFuzzInput {
    fn hash<H: std::hash::Hasher>(&self, state: &mut H) {
        self.sequence.hash(state);
        // self.flash.hash(state);
        // ignore metadata
    }
}

impl Default for MoveFuzzInput {
    fn default() -> Self {
        Self {
            sequence: MoveSequence {
                commands: vec![],
                inputs: vec![],
            },
            outcome: None,
            magic_number_pool: BTreeMap::new(),
            flash: None,
            display: None,
        }
    }
}

impl MoveFuzzInput {
    pub fn format(&self) -> String {
        self.format_impl()
    }

    pub fn format_impl(&self) -> String {
        let flash = if let Some(flash) = &self.flash {
            format!("{}", flash)
        } else {
            "No flash".to_string()
        };

        let outcome = if let Some(oc) = &self.outcome {
            format!("{}", oc)
        } else {
            "No outcome".to_string()
        };
        format!(
            "{}\nFlash: |\n{}\nOutcome: |\n{}",
            self.sequence, flash, outcome
        )
    }

    pub fn new() -> Self {
        Self {
            ..Default::default()
        }
    }

    pub fn with_flash(mut self, flash: FlashWrapper) -> Self {
        self.flash = Some(flash);
        self
    }
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct TargetedSolverWitness {
    pub target_hint: String,
    pub target_module: String,
    pub target_function: String,
    pub package_digest: String,
    pub checkpoint: Option<u64>,
    pub predicate: String,
    pub values_u64: Vec<Vec<u8>>,
    pub values_u128: Vec<Vec<u8>>,
    pub values_u256: Vec<Vec<u8>>,
    pub generic_values: Vec<Vec<u8>>,
}

impl TargetedSolverWitness {
    pub fn is_targeted(&self) -> bool {
        !self.target_hint.is_empty()
            || !self.target_module.is_empty()
            || !self.target_function.is_empty()
            || !self.package_digest.is_empty()
    }

    pub fn matches_function(
        &self,
        ident: &FunctionIdent,
        current_checkpoint: Option<u64>,
    ) -> bool {
        if let (Some(wit_cp), Some(cur_cp)) = (self.checkpoint, current_checkpoint)
            && wit_cp > 0
            && cur_cp > 0
            && wit_cp != cur_cp
        {
            return false;
        }

        let pkg_norm = ident
            .0
            .module_address
            .to_canonical_string(false)
            .trim_start_matches("0x")
            .trim_start_matches('0')
            .to_lowercase();
        let mod_name = ident.0.module_name.to_lowercase();
        let fn_name = ident.1.to_lowercase();

        if !self.package_digest.is_empty() {
            let wit_pkg = self
                .package_digest
                .trim_start_matches("0x")
                .trim_start_matches('0')
                .to_lowercase();
            if !wit_pkg.is_empty() && !pkg_norm.is_empty() && wit_pkg != pkg_norm {
                return false;
            }
        }

        if !self.target_module.is_empty() && self.target_module != mod_name {
            return false;
        }

        if !self.target_function.is_empty() && self.target_function != fn_name {
            return false;
        }

        if self.target_module.is_empty()
            && self.target_function.is_empty()
            && !self.target_hint.is_empty()
        {
            let hint = self.target_hint.as_str();
            let qual = format!("{}::{}", mod_name, fn_name);
            let full_qual = format!(
                "{}::{}::{}",
                ident.0.module_address.to_canonical_string(true).to_lowercase(),
                mod_name,
                fn_name
            );
            let is_protocol_scope = matches!(
                hint,
                "multi_target"
                    | "movy_runs"
                    | "defi_mainnet_mv"
                    | "all"
                    | "global"
                    | "cetus"
                    | "cetus_clmm"
                    | "deepbook"
                    | "deepbookv3"
                    | "suilend"
                    | "scallop"
                    | "navi"
                    | "navi_prime"
                    | "protocol-interface"
                    | "bluefin"
                    | "aftermath"
                    | "turbos"
                    | "kriya"
                    | "bucket"
                    | "x_oracle"
                    | "sui_x_oracle"
                    | "pyth"
                    | "supra"
                    | "switchboard"
            );
            if hint.contains("::") {
                if hint != qual && hint != full_qual && !hint.ends_with(&format!("::{}", qual)) {
                    return false;
                }
            } else if !is_protocol_scope && hint != fn_name && hint != mod_name {
                return false;
            }
        }

        true
    }

    pub fn values_for_function(
        &self,
        func_abi: Option<&movy_types::abi::MoveFunctionAbi>,
    ) -> Vec<Vec<u8>> {
        use movy_types::abi::MoveAbiSignatureToken;
        let Some(abi) = func_abi else {
            let mut all = Vec::new();
            all.extend(self.values_u64.iter().cloned());
            all.extend(self.values_u128.iter().cloned());
            all.extend(self.values_u256.iter().cloned());
            all.extend(self.generic_values.iter().cloned());
            return all;
        };

        let mut has_u64 = false;
        let mut has_u128 = false;
        let mut has_u256 = false;
        for param in &abi.parameters {
            match param {
                MoveAbiSignatureToken::U64 => has_u64 = true,
                MoveAbiSignatureToken::U128 => has_u128 = true,
                MoveAbiSignatureToken::U256 => has_u256 = true,
                MoveAbiSignatureToken::Vector(inner) => match inner.as_ref() {
                    MoveAbiSignatureToken::U64 => has_u64 = true,
                    MoveAbiSignatureToken::U128 => has_u128 = true,
                    MoveAbiSignatureToken::U256 => has_u256 = true,
                    _ => {}
                },
                _ => {}
            }
        }

        let mut out = Vec::new();
        if has_u64 || (!has_u64 && !has_u128 && !has_u256) {
            out.extend(self.values_u64.iter().cloned());
        }
        if has_u128 || (!has_u64 && !has_u128 && !has_u256) {
            out.extend(self.values_u128.iter().cloned());
        }
        if has_u256 || (!has_u64 && !has_u128 && !has_u256) {
            out.extend(self.values_u256.iter().cloned());
        }
        out.extend(self.generic_values.iter().cloned());
        out
    }
}

fn push_magic_number_value(wit: &mut TargetedSolverWitness, raw: &serde_json::Value) {
    if let Some(num) = raw.as_u64() {
        wit.values_u64.push(num.to_le_bytes().to_vec());
        wit.values_u128.push((num as u128).to_le_bytes().to_vec());
        return;
    }
    let Some(raw_str) = raw.as_str() else {
        return;
    };
    let s = raw_str.trim();
    if s.is_empty() {
        return;
    }
    let hex_body = s
        .strip_prefix("0x")
        .or_else(|| s.strip_prefix("0X"))
        .or_else(|| s.strip_prefix("#x"))
        .or_else(|| s.strip_prefix("#X"));
    if let Some(hex) = hex_body {
        let hex_trim = hex.trim();
        if let Ok(u256) = alloy_primitives::U256::from_str_radix(hex_trim, 16) {
            wit.values_u256.push(u256.to_le_bytes::<32>().to_vec());
            if let Ok(u128_v) = u128::try_from(u256) {
                wit.values_u128.push(u128_v.to_le_bytes().to_vec());
            }
            if let Ok(u64_v) = u64::try_from(u256) {
                wit.values_u64.push(u64_v.to_le_bytes().to_vec());
            }
            return;
        }
        let padded = if hex_trim.len() % 2 == 1 {
            format!("0{}", hex_trim)
        } else {
            hex_trim.to_string()
        };
        if let Ok(bytes) = const_hex::decode(&padded) {
            match bytes.len() {
                8 => wit.values_u64.push(bytes),
                16 => wit.values_u128.push(bytes),
                32 => wit.values_u256.push(bytes),
                _ => wit.generic_values.push(bytes),
            }
        }
        return;
    }
    if let Ok(u64_v) = s.parse::<u64>() {
        wit.values_u64.push(u64_v.to_le_bytes().to_vec());
        wit.values_u128.push((u64_v as u128).to_le_bytes().to_vec());
    } else if let Ok(u128_v) = s.parse::<u128>() {
        wit.values_u128.push(u128_v.to_le_bytes().to_vec());
        wit.values_u256
            .push(alloy_primitives::U256::from(u128_v).to_le_bytes::<32>().to_vec());
    } else if let Ok(u256) = alloy_primitives::U256::from_str(s) {
        wit.values_u256.push(u256.to_le_bytes::<32>().to_vec());
    }
}

pub fn parse_targeted_solver_witnesses_str(content: &str) -> Vec<TargetedSolverWitness> {
    let mut out = Vec::new();
    let Ok(val) = serde_json::from_str::<serde_json::Value>(content) else {
        return out;
    };
    let items: Vec<&serde_json::Value> = if let Some(arr) = val.as_array() {
        arr.iter().collect()
    } else if let Some(recent) = val.get("recent_races").and_then(|v| v.as_array()) {
        recent.iter().collect()
    } else if let Some(witnesses) = val.get("witnesses").and_then(|v| v.as_array()) {
        witnesses.iter().collect()
    } else if val.is_object() {
        vec![&val]
    } else {
        vec![]
    };

    for item in items {
        let target_hint = item
            .get("target")
            .or_else(|| item.get("target_hint"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_lowercase();
        let mut target_module = item
            .get("target_module")
            .or_else(|| item.get("module"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_lowercase();
        let mut target_function = item
            .get("target_function")
            .or_else(|| item.get("function"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_lowercase();
        if target_module.is_empty()
            && target_function.is_empty()
            && target_hint.contains("::")
        {
            let parts: Vec<&str> = target_hint.split("::").collect();
            if parts.len() >= 2 {
                target_module = parts[parts.len() - 2].to_string();
                target_function = parts[parts.len() - 1].to_string();
            }
        }
        let package_digest = item
            .get("package_digest")
            .or_else(|| item.get("package_id"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_lowercase();
        let checkpoint = item.get("checkpoint").and_then(|v| v.as_u64());
        let predicate = item
            .get("predicate")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_lowercase();

        let mut wit = TargetedSolverWitness {
            target_hint,
            target_module,
            target_function,
            package_digest,
            checkpoint,
            predicate,
            ..Default::default()
        };

        for u64_key in ["witness_u64", "values_u64"] {
            if let Some(u64s) = item.get(u64_key).and_then(|v| v.as_array()) {
                for u in u64s {
                    if let Some(num) = u.as_u64() {
                        wit.values_u64.push(num.to_le_bytes().to_vec());
                    } else if let Some(s) = u.as_str()
                        && let Ok(num) = s.trim().parse::<u64>()
                    {
                        wit.values_u64.push(num.to_le_bytes().to_vec());
                    }
                }
            }
        }
        if let Some(magics) = item.get("magic_numbers").and_then(|v| v.as_array()) {
            for m in magics {
                push_magic_number_value(&mut wit, m);
            }
        }
        for u128_key in ["witness_u128", "values_u128"] {
            if let Some(u128s) = item.get(u128_key).and_then(|v| v.as_array()) {
                for u in u128s {
                    if let Some(num) = u.as_u64() {
                        wit.values_u128.push((num as u128).to_le_bytes().to_vec());
                    } else if let Some(s) = u.as_str()
                        && let Ok(num) = s.trim().parse::<u128>()
                    {
                        wit.values_u128.push(num.to_le_bytes().to_vec());
                    }
                }
            }
        }
        for u256_key in ["witness_u256", "values_u256"] {
            if let Some(u256s) = item.get(u256_key).and_then(|v| v.as_array()) {
                for u in u256s {
                    if let Some(s) = u.as_str() {
                        let trim_s = s.trim();
                        if let Some(hex) = trim_s
                            .strip_prefix("0x")
                            .or_else(|| trim_s.strip_prefix("#x"))
                            && let Ok(num) = alloy_primitives::U256::from_str_radix(hex, 16)
                        {
                            wit.values_u256.push(num.to_le_bytes::<32>().to_vec());
                        } else if let Ok(num) = alloy_primitives::U256::from_str(trim_s) {
                            wit.values_u256.push(num.to_le_bytes::<32>().to_vec());
                        }
                    }
                }
            }
        }
        if let Some(hexes) = item.get("witness_hex").and_then(|v| v.as_array()) {
            for h in hexes {
                if let Some(s) = h.as_str() {
                    let clean = s
                        .trim()
                        .trim_start_matches("#x")
                        .trim_start_matches("0x")
                        .trim();
                    let padded = if clean.len() % 2 == 1 {
                        format!("0{}", clean)
                    } else {
                        clean.to_string()
                    };
                    if let Ok(bytes) = const_hex::decode(&padded) {
                        match bytes.len() {
                            8 => wit.values_u64.push(bytes),
                            16 => wit.values_u128.push(bytes),
                            32 => wit.values_u256.push(bytes),
                            _ => wit.generic_values.push(bytes),
                        }
                    }
                }
            }
        }
        if !wit.values_u64.is_empty()
            || !wit.values_u128.is_empty()
            || !wit.values_u256.is_empty()
            || !wit.generic_values.is_empty()
        {
            out.push(wit);
        }
    }
    out
}

static COGNITION_CONTROL_WITNESSES: OnceLock<RwLock<BTreeMap<String, TargetedSolverWitness>>> =
    OnceLock::new();

static FILE_SOLVER_WITNESS_CACHE: OnceLock<RwLock<(Instant, Vec<TargetedSolverWitness>)>> =
    OnceLock::new();

pub fn register_cognition_control_witness(key: &str, witness: TargetedSolverWitness) {
    let store = COGNITION_CONTROL_WITNESSES.get_or_init(|| RwLock::new(BTreeMap::new()));
    if let Ok(mut guard) = store.write() {
        if guard.len() >= 256 && !guard.contains_key(key)
            && let Some(first_key) = guard.keys().next().cloned()
        {
            guard.remove(&first_key);
        }
        guard.insert(key.to_string(), witness);
    }
}

pub fn get_cognition_control_witnesses() -> Vec<TargetedSolverWitness> {
    let Some(store) = COGNITION_CONTROL_WITNESSES.get() else {
        return Vec::new();
    };
    store
        .read()
        .map(|guard| guard.values().cloned().collect())
        .unwrap_or_default()
}

pub fn clear_cognition_control_witnesses() {
    if let Some(store) = COGNITION_CONTROL_WITNESSES.get()
        && let Ok(mut guard) = store.write()
    {
        guard.clear();
    }
}

fn load_file_solver_witnesses_cached() -> Vec<TargetedSolverWitness> {
    let cache = FILE_SOLVER_WITNESS_CACHE.get_or_init(|| {
        RwLock::new((
            Instant::now()
                .checked_sub(Duration::from_secs(60))
                .unwrap_or_else(Instant::now),
            Vec::new(),
        ))
    });
    if let Ok(guard) = cache.read()
        && guard.0.elapsed() < Duration::from_millis(500)
    {
        return guard.1.clone();
    }

    let mut combined = Vec::new();
    let candidates = [
        "/dev/shm/shadow_ipc/solver_witnesses.json",
        "/mnt/disks/shadow-data/movy_runs/solver_racing_metrics.json",
        "data/verification/solver_witnesses.json",
    ];
    for p in candidates {
        let path = std::path::Path::new(p);
        if path.is_file()
            && let Ok(content) = std::fs::read_to_string(path)
        {
            combined.extend(parse_targeted_solver_witnesses_str(&content));
        }
    }

    let shm_ipc = std::path::Path::new("/dev/shm/shadow_ipc");
    if shm_ipc.is_dir()
        && let Ok(entries) = std::fs::read_dir(shm_ipc)
    {
        let mut sat_files: Vec<std::path::PathBuf> = entries
            .flatten()
            .map(|e| e.path())
            .filter(|p| {
                p.is_file()
                    && p.file_name()
                        .and_then(|n| n.to_str())
                        .is_some_and(|n| n.starts_with("sat_bcs_seed_") && n.ends_with(".json"))
            })
            .collect();
        sat_files.sort();
        for sat_path in sat_files.into_iter().rev().take(32) {
            if let Ok(content) = std::fs::read_to_string(&sat_path) {
                combined.extend(parse_targeted_solver_witnesses_str(&content));
            }
        }
    }

    if let Ok(mut guard) = cache.write() {
        guard.0 = Instant::now();
        guard.1 = combined.clone();
    }
    combined
}

pub fn load_targeted_solver_witnesses() -> Vec<TargetedSolverWitness> {
    let mut out = get_cognition_control_witnesses();
    out.extend(load_file_solver_witnesses_cached());
    out
}

pub fn load_solver_witnesses() -> Vec<Vec<u8>> {
    let targeted = load_targeted_solver_witnesses();
    let mut out = Vec::new();
    for t in targeted {
        out.extend(t.values_u64);
        out.extend(t.values_u128);
        out.extend(t.values_u256);
        out.extend(t.generic_values);
    }
    out
}

pub fn m1_m8_boundary_values() -> Vec<Vec<u8>> {
    vec![
        vec![0u8],
        0u64.to_le_bytes().to_vec(),
        0u128.to_le_bytes().to_vec(),
        vec![1u8],
        1u64.to_le_bytes().to_vec(),
        1u128.to_le_bytes().to_vec(),
        1_000_000_000u64.to_le_bytes().to_vec(), // 10^9 (Supra/MIST)
        1_000_000_000_000_000_000u64.to_le_bytes().to_vec(), // 10^18 (WAD)
        1_000_000_000_000_000_000_000_000_000u128.to_le_bytes().to_vec(), // 10^27 (RAY)
        u64::MAX.to_le_bytes().to_vec(), // 2^64 - 1
        u128::MAX.to_le_bytes().to_vec(), // 2^128 - 1
        {
            let mut b = vec![0u8; 32];
            b[24] = 1; // 2^192 (Cetus shift limit / Q64.64 wrap)
            b
        },
    ]
}

pub trait MoveInput: Display {
    fn sequence(&self) -> &MoveSequence;

    fn sequence_mut(&mut self) -> &mut MoveSequence;

    fn outcome(&self) -> &Option<ExecutionOutcome>;
    fn outcome_mut(&mut self) -> &mut Option<ExecutionOutcome>;

    fn update_magic_number(&mut self, outcome: &ExecutionExtraOutcome);
    fn inject_m1_m8_and_witnesses(&mut self, meta: &FuzzMetadata);
    fn magic_number_pool(&self, meta: &FuzzMetadata) -> BTreeMap<FunctionIdent, BTreeSet<Vec<u8>>>;
    fn flash(&self) -> &Option<FlashWrapper>;
    fn flash_mut(&mut self) -> &mut Option<FlashWrapper>;

    fn display_mut(&mut self) -> &mut Option<String>;
    fn format(&self) -> String;
}

impl MoveInput for MoveFuzzInput {
    fn sequence(&self) -> &MoveSequence {
        &self.sequence
    }

    fn sequence_mut(&mut self) -> &mut MoveSequence {
        &mut self.sequence
    }

    fn outcome(&self) -> &Option<ExecutionOutcome> {
        &self.outcome
    }

    fn outcome_mut(&mut self) -> &mut Option<ExecutionOutcome> {
        &mut self.outcome
    }

    fn update_magic_number(&mut self, outcome: &ExecutionExtraOutcome) {
        self.magic_number_pool.clear(); // clear old pool, and rebuild it
        let mutate_cmps = outcome.logs.clone();
        let m1_m8 = m1_m8_boundary_values();
        let targeted_witnesses = load_targeted_solver_witnesses();

        let mut seq_idents: BTreeSet<FunctionIdent> = mutate_cmps.keys().cloned().collect();
        for cmd in &self.sequence.commands {
            if let MoveSequenceCall::Call(mc) = cmd {
                seq_idents.insert(FunctionIdent::new(
                    &mc.module_id,
                    &mc.module_name,
                    &mc.function,
                ));
            }
        }

        for func_ident in &seq_idents {
            let pkg = &func_ident.0.module_address;
            let module = &func_ident.0.module_name;
            let func = &func_ident.1;
            let function_pool = self
                .magic_number_pool
                .entry(pkg.to_string())
                .or_default()
                .entry(module.to_string())
                .or_default()
                .entry(func.to_string())
                .or_default();
            for val in &m1_m8 {
                function_pool.insert(val.clone());
            }
            for wit in &targeted_witnesses {
                if wit.matches_function(func_ident, None) {
                    for val in wit.values_for_function(None) {
                        function_pool.insert(val);
                    }
                }
            }
            if let Some(cmps) = mutate_cmps.get(func_ident) {
                for cmp in cmps.iter() {
                    let Log::CmpLog(cmp) = cmp else {
                        continue;
                    };
                    if matches!(cmp.op, CmpOp::EQ | CmpOp::GE | CmpOp::LE) {
                        for magic in [&cmp.lhs, &cmp.rhs] {
                            match magic {
                                Magic::U8(v) => {
                                    function_pool.insert(vec![*v]);
                                }
                                Magic::U16(v) => {
                                    function_pool.insert(v.to_le_bytes().to_vec());
                                }
                                Magic::U32(v) => {
                                    function_pool.insert(v.to_le_bytes().to_vec());
                                }
                                Magic::U64(v) => {
                                    function_pool.insert(v.to_le_bytes().to_vec());
                                }
                                Magic::U128(v) => {
                                    function_pool.insert(v.to_le_bytes().to_vec());
                                }
                                Magic::U256(v) => {
                                    function_pool.insert(v.to_le_bytes::<32>().to_vec());
                                }
                                Magic::Bytes(v) => {
                                    if !v.is_empty() {
                                        function_pool.insert(v.clone());
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    fn inject_m1_m8_and_witnesses(&mut self, meta: &FuzzMetadata) {
        let m1_m8 = m1_m8_boundary_values();
        let targeted_witnesses = load_targeted_solver_witnesses();
        for ident in &meta.target_functions {
            let func_abi = meta.get_function(
                &ident.0.module_address,
                &ident.0.module_name,
                &ident.1,
            );
            let pkg = ident.0.module_address.to_string();
            let module = ident.0.module_name.clone();
            let func = ident.1.clone();
            let function_pool = self
                .magic_number_pool
                .entry(pkg)
                .or_default()
                .entry(module)
                .or_default()
                .entry(func)
                .or_default();
            for val in &m1_m8 {
                function_pool.insert(val.clone());
            }
            for wit in &targeted_witnesses {
                if wit.matches_function(ident, Some(meta.checkpoint)) {
                    for val in wit.values_for_function(func_abi) {
                        function_pool.insert(val);
                    }
                }
            }
        }
    }

    fn magic_number_pool(&self, meta: &FuzzMetadata) -> BTreeMap<FunctionIdent, BTreeSet<Vec<u8>>> {
        let mut res = BTreeMap::new();
        for (pkg, module_map) in &self.magic_number_pool {
            let pkg = MoveAddress::from_str(pkg).unwrap();
            let pkg = meta.module_address_to_package.get(&pkg).unwrap_or(&pkg);
            for (module, func_map) in module_map {
                for (func, cmps) in func_map {
                    let function_ident = FunctionIdent::new(pkg, module, func);
                    res.insert(function_ident, cmps.clone());
                }
            }
        }
        res
    }

    fn flash(&self) -> &Option<FlashWrapper> {
        &self.flash
    }

    fn flash_mut(&mut self) -> &mut Option<FlashWrapper> {
        &mut self.flash
    }

    fn display_mut(&mut self) -> &mut Option<String> {
        &mut self.display
    }
    fn format(&self) -> String {
        self.format_impl()
    }
}

impl Input for MoveFuzzInput {
    fn to_file<P>(&self, path: P) -> Result<(), libafl::Error>
    where
        P: AsRef<std::path::Path>,
    {
        write_file_atomic(
            path,
            &serde_json::to_vec(self).map_err(|e| libafl::Error::serialize(e.to_string()))?,
        )
    }

    fn from_file<P>(path: P) -> Result<Self, libafl::Error>
    where
        P: AsRef<std::path::Path>,
    {
        let mut file = std::fs::File::open(path)?;
        let mut bytes = vec![];
        file.read_to_end(&mut bytes)?;
        serde_json::from_slice(&bytes).map_err(|e| libafl::Error::serialize(e.to_string()))
    }

    fn generate_name(&self, id: Option<libafl::corpus::CorpusId>) -> String {
        if let Some(id) = id {
            format!("{}.json", id)
        } else {
            format!("{:016x}.json", generic_hash_std(self))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use movy_types::abi::{MoveAbiSignatureToken, MoveFunctionAbi, MoveFunctionVisibility};

    #[test]
    fn targeted_witness_matches_only_bound_function_and_checkpoint() {
        let json = r#"[
            {
                "target_module": "pool",
                "target_function": "swap",
                "package_digest": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                "checkpoint": 339738000,
                "witness_u64": [424242],
                "witness_u128": ["100000000000000000000"]
            }
        ]"#;
        let parsed = parse_targeted_solver_witnesses_str(json);
        assert_eq!(parsed.len(), 1);
        let wit = &parsed[0];

        let pkg = MoveAddress::from_str(
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        )
        .unwrap();
        let swap_ident = FunctionIdent::new(&pkg, "pool", "swap");
        let deposit_ident = FunctionIdent::new(&pkg, "vault", "deposit");

        assert!(wit.matches_function(&swap_ident, Some(339738000)));
        assert!(!wit.matches_function(&deposit_ident, Some(339738000)));
        assert!(!wit.matches_function(&swap_ident, Some(341905794)));

        let u64_only_abi = MoveFunctionAbi {
            name: "swap".to_string(),
            visibility: MoveFunctionVisibility::Public,
            is_entry: true,
            type_parameters: vec![],
            parameters: vec![MoveAbiSignatureToken::U64],
            return_paramters: vec![],
        };
        let vals = wit.values_for_function(Some(&u64_only_abi));
        assert_eq!(vals, vec![424242u64.to_le_bytes().to_vec()]);
    }

    #[test]
    fn fuzz_metadata_real_function_selection_and_witness_injection() {
        use crate::meta::{TargetFilters, FuzzMetadata};
        use crate::utils::SuperRand;
        use movy_replay::meta::Metadata;
        use movy_types::abi::{MoveAbility, MoveModuleAbi, MoveModuleId, MovePackageAbi};

        let pkg = MoveAddress::from_str(
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        )
        .unwrap();
        let swap_fn = MoveFunctionAbi {
            name: "swap".to_string(),
            visibility: MoveFunctionVisibility::Public,
            is_entry: true,
            type_parameters: vec![],
            parameters: vec![
                MoveAbiSignatureToken::MutableReference(Box::new(MoveAbiSignatureToken::U64)),
                MoveAbiSignatureToken::U64,
            ],
            return_paramters: vec![],
        };
        let module_abi = MoveModuleAbi {
            module_id: MoveModuleId {
                module_address: pkg,
                module_name: "pool".to_string(),
            },
            structs: vec![],
            functions: vec![swap_fn],
        };
        let pkg_abi = MovePackageAbi {
            package_id: pkg,
            modules: vec![module_abi],
        };

        let mut base = Metadata::default();
        base.abis.insert(pkg, pkg_abi.clone());
        base.testing_abis.insert(pkg, pkg_abi);
        base.module_address_to_package.insert(pkg, pkg);

        let meta = FuzzMetadata::from_metadata(
            base,
            SuperRand::new(0x1337),
            vec![],
            vec![pkg],
            pkg,
            pkg,
            pkg,
            BTreeMap::new(),
            339738000,
            1296,
            1790000000000,
            TargetFilters::default(),
        );

        let expected_ident = FunctionIdent::new(&pkg, "pool", "swap");
        assert!(meta.target_functions.contains(&expected_ident));

        let mut input = MoveFuzzInput::new();
        input.inject_m1_m8_and_witnesses(&meta);
        let pool_map = input.magic_number_pool(&meta);
        let swap_pool = pool_map
            .get(&expected_ident)
            .expect("swap function must have magic number pool");
        assert!(swap_pool.contains(&1_000_000_000u64.to_le_bytes().to_vec()));
    }
}
