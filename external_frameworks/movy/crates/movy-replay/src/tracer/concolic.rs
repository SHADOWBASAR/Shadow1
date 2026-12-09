use std::{
    cmp::Ordering,
    collections::BTreeMap,
    sync::{OnceLock, atomic::AtomicBool},
};

use crate::tracer::{extra::InstructionExtraInformation, state::TraceState};
use move_binary_format::file_format::Bytecode;
use move_core_types::{language_storage::TypeTag, u256::U256};
use move_trace_format::{
    format::{Effect, Frame, TraceEvent, TraceValue, TypeTagWithRefs},
    value::SerializableMoveValue,
};
use tracing::{trace, warn};
use z3::ast::{Ast, BV, Bool};

pub const CONCOLIC_BV_WIDTH: u32 = 256;

#[derive(Clone, Debug, PartialEq, Eq)]
enum PrimitiveValue {
    Bool(bool),
    U8(u8),
    U16(u16),
    U32(u32),
    U64(u64),
    U128(u128),
    U256(U256),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum SymbolValue {
    Value(BV),
    Unknown,
}

impl PrimitiveValue {
    fn bitwidth(&self) -> u32 {
        match self {
            PrimitiveValue::Bool(_) => 1,
            PrimitiveValue::U8(_) => 8,
            PrimitiveValue::U16(_) => 16,
            PrimitiveValue::U32(_) => 32,
            PrimitiveValue::U64(_) => 64,
            PrimitiveValue::U128(_) => 128,
            PrimitiveValue::U256(_) => 256,
        }
    }

    fn as_u256(&self) -> U256 {
        match self {
            PrimitiveValue::Bool(b) => {
                if *b {
                    U256::one()
                } else {
                    U256::zero()
                }
            }
            PrimitiveValue::U8(u) => U256::from(*u),
            PrimitiveValue::U16(u) => U256::from(*u),
            PrimitiveValue::U32(u) => U256::from(*u),
            PrimitiveValue::U64(u) => U256::from(*u),
            PrimitiveValue::U128(u) => U256::from(*u),
            PrimitiveValue::U256(u) => *u,
        }
    }
}

fn extract_primitive_value(v: &TraceValue) -> PrimitiveValue {
    match v.snapshot() {
        SerializableMoveValue::Bool(b) => PrimitiveValue::Bool(*b),
        SerializableMoveValue::U8(u) => PrimitiveValue::U8(*u),
        SerializableMoveValue::U16(u) => PrimitiveValue::U16(*u),
        SerializableMoveValue::U32(u) => PrimitiveValue::U32(*u),
        SerializableMoveValue::U64(u) => PrimitiveValue::U64(*u),
        SerializableMoveValue::U128(u) => PrimitiveValue::U128(*u),
        SerializableMoveValue::U256(u) => PrimitiveValue::U256(*u),
        SerializableMoveValue::Address(addr) => {
            PrimitiveValue::U256(U256::from_be_bytes(&addr.into_bytes()))
        }
        other => {
            use std::collections::hash_map::DefaultHasher;
            use std::hash::{Hash, Hasher};
            let mut hasher = DefaultHasher::new();
            format!("{:?}", other).hash(&mut hasher);
            PrimitiveValue::U256(U256::from(hasher.finish()))
        }
    }
}

fn compare_value_impl(v1: &PrimitiveValue, v2: &PrimitiveValue) -> Ordering {
    match (v1, v2) {
        (PrimitiveValue::Bool(l), PrimitiveValue::Bool(r)) => l.cmp(r),
        (PrimitiveValue::U8(l), PrimitiveValue::U8(r)) => l.cmp(r),
        (PrimitiveValue::U16(l), PrimitiveValue::U16(r)) => l.cmp(r),
        (PrimitiveValue::U32(l), PrimitiveValue::U32(r)) => l.cmp(r),
        (PrimitiveValue::U64(l), PrimitiveValue::U64(r)) => l.cmp(r),
        (PrimitiveValue::U128(l), PrimitiveValue::U128(r)) => l.cmp(r),
        (PrimitiveValue::U256(l), PrimitiveValue::U256(r)) => l.cmp(r),
        (l, r) => l.as_u256().cmp(&r.as_u256()),
    }
}

pub fn compare_value(v1: &TraceValue, v2: &TraceValue) -> Ordering {
    let s1 = v1.snapshot();
    let s2 = v2.snapshot();
    if s1 == s2 {
        return Ordering::Equal;
    }
    let p1 = extract_primitive_value(v1);
    let p2 = extract_primitive_value(v2);
    let ord = compare_value_impl(&p1, &p2);
    if ord == Ordering::Equal {
        Ordering::Less
    } else {
        ord
    }
}

pub fn value_to_u256(v: &TraceValue) -> U256 {
    extract_primitive_value(v).as_u256()
}

pub fn value_bitwidth(v: &TraceValue) -> u32 {
    extract_primitive_value(v).bitwidth()
}

fn stack_top2(stack: &[TraceValue]) -> (&TraceValue, &TraceValue) {
    let len = stack.len();
    (&stack[len - 2], &stack[len - 1])
}

fn stack_top1(stack: &[TraceValue]) -> &TraceValue {
    &stack[stack.len() - 1]
}

/// Convert a 256-bit unsigned integer to a 256-bit Z3 bitvector via 4x64-bit limb concatenation
/// (zero string parsing overhead, zero shift overflow for bits == 256).
pub fn u256_to_bv256(u: U256) -> BV {
    let bytes = u.to_le_bytes();
    let w0 = u64::from_le_bytes(bytes[0..8].try_into().unwrap());
    let w1 = u64::from_le_bytes(bytes[8..16].try_into().unwrap());
    let w2 = u64::from_le_bytes(bytes[16..24].try_into().unwrap());
    let w3 = u64::from_le_bytes(bytes[24..32].try_into().unwrap());
    let b3 = BV::from_u64(w3, 64);
    let b2 = BV::from_u64(w2, 64);
    let b1 = BV::from_u64(w1, 64);
    let b0 = BV::from_u64(w0, 64);
    b3.concat(&b2).concat(&b1).concat(&b0)
}

/// Alias for `u256_to_bv256` matching the 256-bit QF_BV helper contract.
#[inline]
pub fn bv_from_u256(u: U256) -> BV {
    u256_to_bv256(u)
}

/// Resize an unsigned Z3 bitvector to `target_bits` (zero-extending when widening, extracting low bits when narrowing).
pub fn resize_bv_unsigned(bv: &BV, target_bits: u32) -> BV {
    let target = target_bits.max(1);
    let cur = bv.get_size();
    if cur == target {
        bv.clone()
    } else if cur < target {
        bv.zero_ext(target - cur)
    } else {
        bv.extract(target - 1, 0)
    }
}

/// Convert `U256` directly to a Z3 bitvector of width `bits` (`1..=256`).
pub fn u256_to_bv(u: U256, bits: u32) -> BV {
    let target = bits.max(1);
    if target <= 64 {
        let bytes = u.to_le_bytes();
        let low = u64::from_le_bytes(bytes[0..8].try_into().unwrap());
        BV::from_u64(low, target)
    } else {
        resize_bv_unsigned(&u256_to_bv256(u), target)
    }
}

/// Mask `x` to its lowest `bits` bits while preserving `x.get_size()` (never panics for `bits >= 256`).
pub fn bv_mask_bits(x: &BV, bits: u32) -> BV {
    let cur = x.get_size();
    let keep = bits.max(1);
    if keep >= cur {
        x.clone()
    } else {
        x.extract(keep - 1, 0).zero_ext(cur - keep)
    }
}

/// Maximum unsigned value `2^bits - 1` as a `bits`-wide Z3 bitvector (never shifts `U256::one() << 256`).
pub fn max_bv_bits(bits: u32) -> BV {
    let target = bits.max(1);
    if target < 64 {
        BV::from_u64((1u64 << target) - 1, target)
    } else if target == 64 {
        BV::from_u64(u64::MAX, 64)
    } else if target == 128 {
        let hi = BV::from_u64(u64::MAX, 64);
        let lo = BV::from_u64(u64::MAX, 64);
        hi.concat(&lo)
    } else if target == 256 {
        let ff = BV::from_u64(u64::MAX, 64);
        ff.concat(&ff).concat(&ff).concat(&ff)
    } else {
        BV::from_u64(0, target).bvnot()
    }
}

fn suppress_warning() -> bool {
    static SUPPRESED: OnceLock<AtomicBool> = OnceLock::new();
    SUPPRESED
        .get_or_init(|| AtomicBool::new(false))
        .fetch_or(true, std::sync::atomic::Ordering::SeqCst)
}

#[derive(Clone, Debug, PartialEq, Eq, Default)]
pub struct ConcolicState {
    pub stack: Vec<SymbolValue>,
    pub locals: Vec<Vec<SymbolValue>>,
    pub args: Vec<BTreeMap<usize, BV>>,
    pub disable: bool,
}

impl ConcolicState {
    pub fn new() -> Self {
        Self {
            stack: Vec::new(),
            locals: Vec::new(),
            args: Vec::new(),
            disable: false,
        }
    }

    #[inline]
    fn type_tag_bitwidth(ty: &TypeTag) -> Option<u32> {
        match ty {
            TypeTag::Bool => Some(1),
            TypeTag::U8 => Some(8),
            TypeTag::U16 => Some(16),
            TypeTag::U32 => Some(32),
            TypeTag::U64 => Some(64),
            TypeTag::U128 => Some(128),
            TypeTag::U256 => Some(256),
            _ => None,
        }
    }

    fn resolve_arg(cmd_index: usize, param_index: usize, ty: &TypeTagWithRefs) -> SymbolValue {
        if ty.ref_type.is_some() {
            return SymbolValue::Unknown;
        }
        match Self::type_tag_bitwidth(&ty.type_) {
            Some(bits) => {
                let bv = BV::new_const(format!("{}.{}", cmd_index, param_index), bits);
                SymbolValue::Value(bv)
            }
            None => SymbolValue::Unknown,
        }
    }

    fn resolve_value(value: &TraceValue) -> BV {
        let p = extract_primitive_value(value);
        u256_to_bv(p.as_u256(), p.bitwidth())
    }

    #[inline]
    fn align_pair(lhs: BV, rhs: BV, min_bits: u32) -> (BV, BV) {
        let w = min_bits.max(lhs.get_size()).max(rhs.get_size()).max(1);
        (resize_bv_unsigned(&lhs, w), resize_bv_unsigned(&rhs, w))
    }

    #[inline]
    fn process_binary_op(&mut self, stack: &[TraceValue]) -> Option<(BV, BV)> {
        let (rhs, lhs) = (self.stack.pop().unwrap(), self.stack.pop().unwrap());
        let stack_len = stack.len();
        let true_lhs = &stack[stack_len - 2];
        let true_rhs = &stack[stack_len - 1];
        let target_w = value_bitwidth(true_lhs).max(value_bitwidth(true_rhs));
        match (lhs, rhs) {
            (SymbolValue::Value(l), SymbolValue::Value(r)) => Some(Self::align_pair(l, r, target_w)),
            (SymbolValue::Value(l), SymbolValue::Unknown) => {
                let new_r = Self::resolve_value(true_rhs);
                Some(Self::align_pair(l, new_r, target_w))
            }
            (SymbolValue::Unknown, SymbolValue::Value(r)) => {
                let new_l = Self::resolve_value(true_lhs);
                Some(Self::align_pair(new_l, r, target_w))
            }
            (SymbolValue::Unknown, SymbolValue::Unknown) => None,
        }
    }

    #[inline]
    fn apply_cast(&mut self, target_bits: u32, pc: u16) -> Option<Bool> {
        let Some(v) = self.stack.pop() else {
            warn!("Stack underflow at pc {}", pc);
            return None;
        };
        match v {
            SymbolValue::Value(bv) => {
                let cur_bits = bv.get_size();
                let resized = resize_bv_unsigned(&bv, target_bits);
                self.stack.push(SymbolValue::Value(resized));
                if cur_bits > target_bits {
                    let max_target = resize_bv_unsigned(&max_bv_bits(target_bits), cur_bits);
                    Some(bv.bvule(&max_target))
                } else {
                    None
                }
            }
            SymbolValue::Unknown => {
                self.stack.push(SymbolValue::Unknown);
                None
            }
        }
    }

    pub fn on_move_call_inner(&mut self) {
        self.locals.clear();
        self.stack.clear();
    }

    pub fn on_raw_event_inner(&mut self, ev: &TraceEvent, trace_state: &TraceState) -> bool {
        if self.disable {
            return false;
        }
        let stack = &trace_state.operand_stack;

        match ev {
            TraceEvent::Instruction { .. } => {
                if self.stack.len() != stack.len() {
                    if !suppress_warning() {
                        tracing::warn!(
                            "stack: {:?}, stack from trace: {:?}, event: {:?}, disabling concolic execution and suppress further messages",
                            self.stack,
                            stack,
                            ev
                        );
                    }
                    tracing::debug!(
                        "stack: {:?}, stack from trace: {:?}, event: {:?}, disabling concolic execution",
                        self.stack,
                        stack,
                        ev
                    );
                    self.disable = true;
                    return false;
                }
            }
            TraceEvent::Effect(effect) => {
                if let Effect::ExecutionError(_) = effect.as_ref() {
                    self.stack.pop();
                }
            }
            _ => {}
        }

        true
    }

    pub fn on_open_frame_inner(&mut self, frame: &Box<Frame>, _trace_state: &TraceState) {
        let param_count = frame.parameters.len();
        if self.locals.is_empty() {
            let mut locals = if frame.locals_types.is_empty() {
                vec![SymbolValue::Unknown; param_count]
            } else {
                frame
                    .locals_types
                    .iter()
                    .enumerate()
                    .map(|(i, ty)| Self::resolve_arg(self.args.len(), i, ty))
                    .collect::<Vec<_>>()
            };
            if locals.len() < param_count {
                locals.resize(param_count, SymbolValue::Unknown);
            }
            self.args.push(
                locals
                    .iter()
                    .take(param_count)
                    .enumerate()
                    .filter_map(|(i, v)| match v {
                        SymbolValue::Value(bv) => Some((i, bv.clone())),
                        SymbolValue::Unknown => None,
                    })
                    .collect(),
            );
            self.locals.push(locals);
            trace!("args: {:?}", self.args);
        } else {
            // TODO: need input_unresolved_tys and return_unresolved_tys
            let arg_len = param_count.min(self.stack.len());
            let skip_idx = self.stack.len() - arg_len;
            let mut locals: Vec<_> = self.stack.drain(skip_idx..).collect();
            self.stack.truncate(skip_idx);
            if frame.locals_types.len() > locals.len() {
                locals.extend(std::iter::repeat_n(
                    SymbolValue::Unknown,
                    frame.locals_types.len() - locals.len(),
                ));
            }
            self.locals.push(locals);
            if frame.is_native {
                for _ in 0..frame.return_types.len() {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
        }
    }

    pub fn on_close_frame_inner(&mut self, _state: &TraceState) {
        self.locals.pop();
    }

    pub fn on_before_instruction_inner(
        &mut self,
        pc: u16,
        instruction: &Bytecode,
        trace_state: &TraceState,
        extra: Option<InstructionExtraInformation>,
    ) -> Option<Bool> {
        let stack = &trace_state.operand_stack;
        if self.stack.len() != stack.len() || self.disable {
            if !suppress_warning() {
                warn!(
                    "stack: {:?}, stack from trace: {:?}, disabling concolic execution and further warnings",
                    self.stack, stack
                );
            }
            tracing::debug!(
                "stack: {:?}, stack from trace: {:?}, disabling concolic execution and further warnings",
                self.stack,
                stack
            );
            self.disable = true;
            return None;
        }
        trace!(
            "Before instruction at pc {}: {:?}, extra: {:?}. Current stack: {:?}",
            pc, instruction, extra, &trace_state.operand_stack
        );
        match instruction {
            Bytecode::Pop
            | Bytecode::BrTrue(_)
            | Bytecode::BrFalse(_)
            | Bytecode::Abort
            | Bytecode::VecImmBorrow(_)
            | Bytecode::VecMutBorrow(_) => {
                self.stack.pop();
            }
            Bytecode::LdU8(_)
            | Bytecode::LdU16(_)
            | Bytecode::LdU32(_)
            | Bytecode::LdU64(_)
            | Bytecode::LdU128(_)
            | Bytecode::LdU256(_)
            | Bytecode::LdConst(_) => {
                self.stack.push(SymbolValue::Unknown);
            }
            Bytecode::LdFalse => {
                self.stack.push(SymbolValue::Value(BV::from_u64(0, 1)));
            }
            Bytecode::LdTrue => {
                self.stack.push(SymbolValue::Value(BV::from_u64(1, 1)));
            }
            Bytecode::CastU8 => {
                return self.apply_cast(8, pc);
            }
            Bytecode::CastU16 => {
                return self.apply_cast(16, pc);
            }
            Bytecode::CastU32 => {
                return self.apply_cast(32, pc);
            }
            Bytecode::CastU64 => {
                return self.apply_cast(64, pc);
            }
            Bytecode::CastU128 => {
                return self.apply_cast(128, pc);
            }
            Bytecode::CastU256 => {
                return self.apply_cast(256, pc);
            }
            Bytecode::Add => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let sum = bv_mask_bits(&l.bvadd(&r), bit_width);
                    self.stack.push(SymbolValue::Value(sum));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Sub => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let diff = bv_mask_bits(&l.bvsub(&r), bit_width);
                    self.stack.push(SymbolValue::Value(diff));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Mul => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let prod = bv_mask_bits(&l.bvmul(&r), bit_width);
                    self.stack.push(SymbolValue::Value(prod));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Div => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let quot = bv_mask_bits(&l.bvudiv(&r), bit_width);
                    self.stack.push(SymbolValue::Value(quot));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Mod => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let rem = bv_mask_bits(&l.bvurem(&r), bit_width);
                    self.stack.push(SymbolValue::Value(rem));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::And | Bytecode::BitAnd => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let and = bv_mask_bits(&l.bvand(&r), bit_width);
                    self.stack.push(SymbolValue::Value(and));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Or | Bytecode::BitOr => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let or = bv_mask_bits(&l.bvor(&r), bit_width);
                    self.stack.push(SymbolValue::Value(or));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Xor => {
                let bit_width = value_bitwidth(stack_top2(stack).0);
                if let Some((l, r)) = self.process_binary_op(stack) {
                    let xor = bv_mask_bits(&l.bvxor(&r), bit_width);
                    self.stack.push(SymbolValue::Value(xor));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Shl => {
                let (rhs, lhs) = (self.stack.pop().unwrap(), self.stack.pop().unwrap());
                let (true_lhs, true_rhs) = stack_top2(stack);
                let bit_width = value_bitwidth(true_lhs).max(1);
                let pair = match (lhs, rhs) {
                    (SymbolValue::Value(l), SymbolValue::Value(r)) => Some((l, r)),
                    (SymbolValue::Value(l), SymbolValue::Unknown) => {
                        Some((l, Self::resolve_value(true_rhs)))
                    }
                    (SymbolValue::Unknown, SymbolValue::Value(r)) => {
                        Some((Self::resolve_value(true_lhs), r))
                    }
                    (SymbolValue::Unknown, SymbolValue::Unknown) => None,
                };
                if let Some((l_raw, r_raw)) = pair {
                    let w = bit_width.max(l_raw.get_size());
                    let l_w = resize_bv_unsigned(&l_raw, w);
                    // Move shift count is u8 (8-bit); resize to match LHS bitwidth before bvshl.
                    let sh = resize_bv_unsigned(&r_raw, w);
                    let shl_val = bv_mask_bits(&l_w.bvshl(&sh), bit_width);
                    self.stack.push(SymbolValue::Value(shl_val));

                    // Valid Move VM Shl condition without U256::one() << 256 panic:
                    // shift succeeds iff r < bit_width.
                    let w_chk = w.max(r_raw.get_size()).max(16);
                    let r_chk = resize_bv_unsigned(&r_raw, w_chk);
                    let shift_lt_width =
                        r_chk.bvult(&u256_to_bv(U256::from(bit_width as u64), w_chk));
                    return Some(shift_lt_width);
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Shr => {
                let (rhs, lhs) = (self.stack.pop().unwrap(), self.stack.pop().unwrap());
                let (true_lhs, true_rhs) = stack_top2(stack);
                let bit_width = value_bitwidth(true_lhs).max(1);
                let pair = match (lhs, rhs) {
                    (SymbolValue::Value(l), SymbolValue::Value(r)) => Some((l, r)),
                    (SymbolValue::Value(l), SymbolValue::Unknown) => {
                        Some((l, Self::resolve_value(true_rhs)))
                    }
                    (SymbolValue::Unknown, SymbolValue::Value(r)) => {
                        Some((Self::resolve_value(true_lhs), r))
                    }
                    (SymbolValue::Unknown, SymbolValue::Unknown) => None,
                };
                if let Some((l_raw, r_raw)) = pair {
                    let w = bit_width.max(l_raw.get_size());
                    let l_w = resize_bv_unsigned(&l_raw, w);
                    // Move shift count is u8 (8-bit); resize to match LHS bitwidth before bvlshr.
                    let sh = resize_bv_unsigned(&r_raw, w);
                    let shr_val = bv_mask_bits(&l_w.bvlshr(&sh), bit_width);
                    self.stack.push(SymbolValue::Value(shr_val));
                } else {
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::Not => {
                if let Some(v) = self.stack.pop() {
                    match v {
                        SymbolValue::Value(n) => {
                            let bit_width = value_bitwidth(stack_top1(stack)).max(1);
                            let n_w = resize_bv_unsigned(&n, bit_width);
                            let not_n = bv_mask_bits(&n_w.bvnot(), bit_width);
                            self.stack.push(SymbolValue::Value(not_n));
                        }
                        SymbolValue::Unknown => {
                            self.stack.push(SymbolValue::Unknown);
                        }
                    }
                } else {
                    warn!("Stack underflow at pc {}", pc);
                }
            }
            Bytecode::CopyLoc(idx) | Bytecode::MutBorrowLoc(idx) | Bytecode::ImmBorrowLoc(idx) => {
                if let Some(locals) = self.locals.last() {
                    if let Some(v) = locals.get(*idx as usize) {
                        self.stack.push(v.clone());
                    } else {
                        warn!("Local index out of bounds at pc {}", pc);
                        self.stack.push(SymbolValue::Unknown);
                    }
                } else {
                    warn!("No locals available at pc {}", pc);
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::MoveLoc(idx) => {
                if let Some(locals) = self.locals.last_mut() {
                    if let Some(v) = locals.get(*idx as usize) {
                        self.stack.push(v.clone());
                        locals[*idx as usize] = SymbolValue::Unknown; // moved-from
                    } else {
                        warn!("Local index out of bounds at pc {}", pc);
                        self.stack.push(SymbolValue::Unknown);
                    }
                } else {
                    warn!("No locals available at pc {}", pc);
                    self.stack.push(SymbolValue::Unknown);
                }
            }
            Bytecode::StLoc(idx) => {
                if let Some(v) = self.stack.pop() {
                    if let Some(locals) = self.locals.last_mut() {
                        if let Some(slot) = locals.get_mut(*idx as usize) {
                            *slot = v;
                        } else {
                            for _ in locals.len()..=*idx as usize {
                                locals.push(SymbolValue::Unknown);
                            }
                            locals[*idx as usize] = v;
                        }
                    } else {
                        warn!("No locals available at pc {}", pc);
                    }
                } else {
                    warn!("Stack underflow at pc {}", pc);
                }
            }
            Bytecode::WriteRef | Bytecode::VecPushBack(_) => {
                self.stack.pop();
                self.stack.pop();
            }
            Bytecode::Eq => {
                let (true_lhs, true_rhs) = stack_top2(stack);
                let Some((new_l, new_r)) = self.process_binary_op(stack) else {
                    self.stack.push(SymbolValue::Unknown);
                    return None;
                };
                if matches!(compare_value(true_lhs, true_rhs), Ordering::Equal) {
                    let eq = new_l._eq(&new_r);
                    let bv = eq.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(eq);
                } else {
                    let neq = new_l._eq(&new_r).not();
                    let bv = neq.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(neq);
                }
            }
            Bytecode::Neq => {
                let (true_lhs, true_rhs) = stack_top2(stack);
                let Some((new_l, new_r)) = self.process_binary_op(stack) else {
                    self.stack.push(SymbolValue::Unknown);
                    return None;
                };
                if !matches!(compare_value(true_lhs, true_rhs), Ordering::Equal) {
                    let neq = new_l._eq(&new_r).not();
                    let bv = neq.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(neq);
                } else {
                    let eq = new_l._eq(&new_r);
                    let bv = eq.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(eq.not());
                }
            }
            Bytecode::Lt => {
                let (true_lhs, true_rhs) = stack_top2(stack);
                let Some((new_l, new_r)) = self.process_binary_op(stack) else {
                    self.stack.push(SymbolValue::Unknown);
                    return None;
                };
                if matches!(compare_value(true_lhs, true_rhs), Ordering::Less) {
                    let lt = new_l.bvult(&new_r);
                    let bv = lt.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(lt);
                } else {
                    let nlt = new_l.bvult(&new_r).not();
                    let bv = nlt.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(nlt);
                }
            }
            Bytecode::Le => {
                let (true_lhs, true_rhs) = stack_top2(stack);
                let Some((new_l, new_r)) = self.process_binary_op(stack) else {
                    self.stack.push(SymbolValue::Unknown);
                    return None;
                };
                if !matches!(compare_value(true_lhs, true_rhs), Ordering::Greater) {
                    let le = new_l.bvule(&new_r);
                    let bv = le.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(le);
                } else {
                    let nle = new_l.bvule(&new_r).not();
                    let bv = nle.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(nle);
                }
            }
            Bytecode::Gt => {
                let (true_lhs, true_rhs) = stack_top2(stack);
                let Some((new_l, new_r)) = self.process_binary_op(stack) else {
                    self.stack.push(SymbolValue::Unknown);
                    return None;
                };
                if matches!(compare_value(true_lhs, true_rhs), Ordering::Greater) {
                    let gt = new_l.bvugt(&new_r);
                    let bv = gt.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(gt);
                } else {
                    let ngt = new_l.bvugt(&new_r).not();
                    let bv = ngt.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(ngt);
                }
            }
            Bytecode::Ge => {
                let (true_lhs, true_rhs) = stack_top2(stack);
                let Some((new_l, new_r)) = self.process_binary_op(stack) else {
                    self.stack.push(SymbolValue::Unknown);
                    return None;
                };
                if !matches!(compare_value(true_lhs, true_rhs), Ordering::Less) {
                    let ge = new_l.bvuge(&new_r);
                    let bv = ge.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(ge);
                } else {
                    let nge = new_l.bvuge(&new_r).not();
                    let bv = nge.ite(&BV::from_u64(1, 1), &BV::from_u64(0, 1));
                    self.stack.push(SymbolValue::Value(bv));
                    return Some(nge);
                }
            }
            Bytecode::VecPack(_, len) => {
                for _ in 0..*len {
                    self.stack.pop();
                }
                self.stack.push(SymbolValue::Unknown); // represent the vector as unknown
            }
            Bytecode::VecUnpack(_, len) => {
                self.stack.pop();
                for _ in 0..*len {
                    self.stack.push(SymbolValue::Unknown); // represent each element as unknown
                }
            }
            Bytecode::VecSwap(_) => {
                self.stack.pop();
                self.stack.pop();
                self.stack.pop();
            }
            Bytecode::Pack(_) | Bytecode::PackGeneric(_) => {
                match extra.as_ref().unwrap() {
                    InstructionExtraInformation::Pack(count)
                    | InstructionExtraInformation::PackGeneric(count) => {
                        for _ in 0..*count {
                            self.stack.pop();
                        }
                        self.stack.push(SymbolValue::Unknown); // represent the struct as unknown
                    }
                    _ => unreachable!(),
                }
            }
            Bytecode::Unpack(_) | Bytecode::UnpackGeneric(_) => {
                self.stack.pop();
                match extra.as_ref().unwrap() {
                    InstructionExtraInformation::Unpack(count)
                    | InstructionExtraInformation::UnpackGeneric(count) => {
                        for _ in 0..*count {
                            self.stack.push(SymbolValue::Unknown); // represent each field as unknown
                        }
                    }
                    _ => unreachable!(),
                }
            }
            Bytecode::PackVariant(_) | Bytecode::PackVariantGeneric(_) => {
                match extra.as_ref().unwrap() {
                    InstructionExtraInformation::PackVariant(count)
                    | InstructionExtraInformation::PackVariantGeneric(count) => {
                        for _ in 0..*count {
                            self.stack.pop();
                        }
                        self.stack.push(SymbolValue::Unknown); // represent the enum as unknown
                    }
                    _ => unreachable!(),
                }
            }
            Bytecode::UnpackVariant(_)
            | Bytecode::UnpackVariantImmRef(_)
            | Bytecode::UnpackVariantMutRef(_)
            | Bytecode::UnpackVariantGeneric(_)
            | Bytecode::UnpackVariantGenericImmRef(_)
            | Bytecode::UnpackVariantGenericMutRef(_) => {
                self.stack.pop();
                if extra.is_none() {
                    warn!("Missing extra info for unpack variant at pc {}", pc);
                    self.disable = true;
                    return None;
                }
                match extra.as_ref().unwrap() {
                    InstructionExtraInformation::UnpackVariant(count)
                    | InstructionExtraInformation::UnpackVariantGeneric(count) => {
                        for _ in 0..*count {
                            self.stack.push(SymbolValue::Unknown); // represent each field as unknown
                        }
                    }
                    _ => unreachable!(),
                }
            }
            Bytecode::VariantSwitch(_) => {
                self.stack.pop();
            }
            _ => {}
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use z3::{SatResult, Solver};

    fn empty_trace_state() -> TraceState {
        TraceState {
            loaded_state: BTreeMap::new(),
            operand_stack: Vec::new(),
            call_stack: BTreeMap::new(),
        }
    }

    #[test]
    fn test_u256_bv_helpers_no_shift_panic_at_256_bits() {
        let u256_max = U256::from_be_bytes(&[0xffu8; 32]);
        let samples = [
            U256::zero(),
            U256::one(),
            U256::from(u64::MAX),
            U256::one() << 64u8,
            U256::one() << 192u8,
            u256_max,
        ];
        for s in samples {
            let bv = u256_to_bv256(s);
            assert_eq!(bv.get_size(), 256);
            let masked = bv_mask_bits(&bv, 256);
            assert_eq!(masked.get_size(), 256);
        }
        assert_eq!(max_bv_bits(1).get_size(), 1);
        assert_eq!(max_bv_bits(8).get_size(), 8);
        assert_eq!(max_bv_bits(64).get_size(), 64);
        assert_eq!(max_bv_bits(128).get_size(), 128);
        assert_eq!(max_bv_bits(256).get_size(), 256);
    }

    #[test]
    fn test_concolic_cetus_shlw_u256_overflow_and_cast_resize() {
        let mut concolic = ConcolicState::new();
        let mut trace_state = empty_trace_state();

        // Start with symbolic u64, widen via CastU256 -> must pop and push 256-bit BV.
        let sym_u64 = BV::new_const("n_u64", 64);
        concolic.stack.push(SymbolValue::Value(sym_u64));
        trace_state
            .operand_stack
            .push(TraceValue::RuntimeValue {
                value: SerializableMoveValue::U64(42),
            });
        let cast_up = concolic.on_before_instruction_inner(0, &Bytecode::CastU256, &trace_state, None);
        assert!(cast_up.is_none());
        match concolic.stack.last() {
            Some(SymbolValue::Value(bv)) => assert_eq!(bv.get_size(), 256),
            other => panic!("expected 256-bit BV after CastU256, got {other:?}"),
        }

        // Narrow back via CastU64 -> must pop, push 64-bit BV, and emit bvule constraint.
        trace_state.operand_stack[0] = TraceValue::RuntimeValue {
            value: SerializableMoveValue::U256(U256::from(42u64)),
        };
        let cast_down = concolic.on_before_instruction_inner(1, &Bytecode::CastU64, &trace_state, None);
        assert!(cast_down.is_some());
        match concolic.stack.last() {
            Some(SymbolValue::Value(bv)) => assert_eq!(bv.get_size(), 64),
            other => panic!("expected 64-bit BV after CastU64, got {other:?}"),
        }

        // Now test Cetus shlw: (n: u256) << (64: u8) with both symbolic operands!
        concolic.stack.clear();
        trace_state.operand_stack.clear();
        let sym_n = BV::new_const("cetus_n", 256);
        let sym_sh = BV::new_const("cetus_sh", 8);
        concolic.stack.push(SymbolValue::Value(sym_n.clone()));
        concolic.stack.push(SymbolValue::Value(sym_sh.clone()));
        trace_state.operand_stack.push(TraceValue::RuntimeValue {
            value: SerializableMoveValue::U256(U256::one() << 100u8),
        });
        trace_state.operand_stack.push(TraceValue::RuntimeValue {
            value: SerializableMoveValue::U8(64),
        });

        let valid_shift_256 = concolic
            .on_before_instruction_inner(2, &Bytecode::Shl, &trace_state, None)
            .expect("Shl must return valid shift constraint without panicking at bits=256");
        assert!(matches!(concolic.stack.last(), Some(SymbolValue::Value(bv)) if bv.get_size() == 256));

        // Verify Z3 checks valid shift condition (shift < 256 for u256; and shift < 64 for u64)
        let solver = Solver::new();
        solver.assert(sym_sh._eq(&BV::from_u64(64, 8)));
        solver.assert(&valid_shift_256);
        assert_eq!(
            solver.check(),
            SatResult::Sat,
            "shift=64 must satisfy valid shift < 256 constraint for u256"
        );

        // Also verify u64 Shl returns shift < 64 (shift=64 is UNSAT, shift=63 is SAT)
        concolic.stack.clear();
        trace_state.operand_stack.clear();
        let sym_u64 = BV::new_const("u64_lhs", 64);
        let sym_sh64 = BV::new_const("u64_sh", 8);
        concolic.stack.push(SymbolValue::Value(sym_u64));
        concolic.stack.push(SymbolValue::Value(sym_sh64.clone()));
        trace_state.operand_stack.push(TraceValue::RuntimeValue {
            value: SerializableMoveValue::U64(1),
        });
        trace_state.operand_stack.push(TraceValue::RuntimeValue {
            value: SerializableMoveValue::U8(1),
        });
        let valid_shift_64 = concolic
            .on_before_instruction_inner(3, &Bytecode::Shl, &trace_state, None)
            .expect("u64 Shl must return shift < 64 constraint");
        let s64_bad = Solver::new();
        s64_bad.assert(sym_sh64._eq(&BV::from_u64(64, 8)));
        s64_bad.assert(&valid_shift_64);
        assert_eq!(
            s64_bad.check(),
            SatResult::Unsat,
            "shift=64 must violate valid shift < 64 constraint for u64"
        );
        let s64_ok = Solver::new();
        s64_ok.assert(sym_sh64._eq(&BV::from_u64(63, 8)));
        s64_ok.assert(&valid_shift_64);
        assert_eq!(
            s64_ok.check(),
            SatResult::Sat,
            "shift=63 must satisfy valid shift < 64 constraint for u64"
        );
    }

    #[test]
    fn test_concolic_symbolic_bitwise_ops_preserve_both_operands() {
        let mut concolic = ConcolicState::new();
        let mut trace_state = empty_trace_state();
        let u256_max = U256::from_be_bytes(&[0xffu8; 32]);
        for op in [Bytecode::BitAnd, Bytecode::BitOr, Bytecode::Xor, Bytecode::Shr] {
            concolic.stack.clear();
            trace_state.operand_stack.clear();
            let lhs = BV::new_const("lhs_256", 256);
            let rhs = if matches!(op, Bytecode::Shr) {
                BV::new_const("rhs_u8", 8)
            } else {
                BV::new_const("rhs_256", 256)
            };
            concolic.stack.push(SymbolValue::Value(lhs));
            concolic.stack.push(SymbolValue::Value(rhs));
            trace_state.operand_stack.push(TraceValue::RuntimeValue {
                value: SerializableMoveValue::U256(u256_max),
            });
            trace_state.operand_stack.push(TraceValue::RuntimeValue {
                value: if matches!(op, Bytecode::Shr) {
                    SerializableMoveValue::U8(64)
                } else {
                    SerializableMoveValue::U256(U256::one() << 192u8)
                },
            });
            let _ = concolic.on_before_instruction_inner(10, &op, &trace_state, None);
            assert!(
                matches!(concolic.stack.last(), Some(SymbolValue::Value(bv)) if bv.get_size() == 256),
                "{op:?} with two symbolic operands must produce 256-bit BV, not Unknown"
            );
        }
    }

    #[test]
    fn test_concolic_qf_bv_256_div_mod_width_preservation() {
        assert_eq!(CONCOLIC_BV_WIDTH, 256);
        let mut concolic = ConcolicState::new();
        let mut trace_state = empty_trace_state();
        for op in [Bytecode::Add, Bytecode::Sub, Bytecode::Mul, Bytecode::Div, Bytecode::Mod] {
            concolic.stack.clear();
            trace_state.operand_stack.clear();
            let lhs = BV::new_const("lhs_u256", 256);
            let rhs = BV::new_const("rhs_u256", 256);
            concolic.stack.push(SymbolValue::Value(lhs));
            concolic.stack.push(SymbolValue::Value(rhs));
            trace_state.operand_stack.push(TraceValue::RuntimeValue {
                value: SerializableMoveValue::U256(U256::from(100_000u64)),
            });
            trace_state.operand_stack.push(TraceValue::RuntimeValue {
                value: SerializableMoveValue::U256(U256::from(7u64)),
            });
            let _ = concolic.on_before_instruction_inner(12, &op, &trace_state, None);
            assert!(
                matches!(concolic.stack.last(), Some(SymbolValue::Value(bv)) if bv.get_size() == 256),
                "{op:?} must preserve 256-bit QF_BV width"
            );
        }
    }
}
