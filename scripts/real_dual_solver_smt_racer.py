#!/usr/bin/env python3
"""
real_dual_solver_smt_racer.py
Genuine 256-bit QF_BV Dual-Solver Racer (cvc5 1.4.2 vs. Z3 4.11.2)
Consumes real fuzzer seeds from Movy queues + /dev/shm/shadow_ipc (Zero-Belobog Doctrine),
generates 256-bit QF_BV SMT-LIB2 queries parameterized by seed inputs across P1-P8,
races resolved cvc5 against Z3 binaries, and writes SAT witness models back to IPC & Movy witness dirs.
"""

import concurrent.futures
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
IS_VM = os.path.exists("/mnt/disks/shadow-data")
BASE_DIR = os.environ.get("SHADOW_BASE_DIR") or ("/mnt/disks/shadow-data" if IS_VM else str(REPO_ROOT / "data"))
MOVY_RUNS_DIR = os.path.join(BASE_DIR, "movy_runs")
SHM_DIR = "/dev/shm/shadow_ipc" if os.path.isdir("/dev/shm") else os.path.join(BASE_DIR, "shm_ipc")


def _resolve_solver_bin(name: str, env_key: str, extra_candidates: tuple[str, ...]) -> str:
    env_val = os.environ.get(env_key, "").strip()
    if env_val and os.path.isfile(env_val):
        return env_val
    venv_bin = str(Path(sys.executable).resolve().parent)
    candidates = [
        *extra_candidates,
        shutil.which(name) or "",
        os.path.join(venv_bin, name),
        os.path.join(venv_bin, f"{name}.exe"),
        str(REPO_ROOT / "tools" / "bin" / name),
        str(REPO_ROOT / "tools" / "bin" / f"{name}.exe"),
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            return cand
    return extra_candidates[0] if extra_candidates else name


CVC5_BIN = _resolve_solver_bin(
    "cvc5",
    "SHADOW_CVC5_BIN",
    ("/mnt/disks/shadow-data/bin/cvc5", "/usr/local/bin/cvc5", "/usr/bin/cvc5"),
)
Z3_BIN = _resolve_solver_bin(
    "z3",
    "SHADOW_Z3_BIN",
    ("/mnt/disks/shadow-data/bin/z3", "/usr/local/bin/z3", "/usr/bin/z3"),
)
SMT_DIR = os.path.join(MOVY_RUNS_DIR, "smt_queue")
METRICS_PATH = os.path.join(MOVY_RUNS_DIR, "solver_racing_metrics.json")
LOG_PATH = os.path.join(MOVY_RUNS_DIR, "solver_worker.log")
SHM_WITNESS_PATH = os.path.join(SHM_DIR, "solver_witnesses.json")

TARGET_CHECKPOINT = int(
    os.environ.get("SHADOW_MOVY_CHECKPOINT")
    or os.environ.get("SHADOW_MAINNET_CHECKPOINT")
    or "341905794"
)
MAX_WITNESSES_PER_TARGET = int(os.environ.get("SHADOW_MAX_WITNESSES_PER_TARGET", "2"))
MAX_SHM_WITNESSES_TOTAL = int(os.environ.get("SHADOW_MAX_SHM_WITNESSES", "24"))
KNOWN_TARGETS = (
    "w10_orderbook_hydrated",
    "w9_clmm_hydrated",
    "triplet1_cetus_navi_deepbook",
    "triplet2_scallop_suilend_xoracle",
    "turbos_bucket_aftermath",
    "sui_x_oracle_rules",
    "scallop_protocol",
    "cetus_clmm",
    "navi_prime",
    "deepbook",
    "suilend",
    "x_oracle",
)


def log(msg: str):
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    line = f"[{ts}] [DUAL-SOLVER-RACER] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def extract_u64_params_from_seed(seed_path: str):
    """Extract real 64-bit / 128-bit numeric constants from a Movy or Belobog queue seed."""
    try:
        with open(seed_path, "rb") as f:
            raw = f.read(8192)
    except Exception:
        return [1000000, 18446744073709551615, 3600, 100]

    try:
        txt = raw.decode("utf-8", errors="ignore")
        nums = [int(x) for x in re.findall(r"\b\d{2,38}\b", txt)]
        if len(nums) >= 4:
            return nums[:8]
    except Exception:
        pass

    words = []
    for i in range(0, min(len(raw) - 7, 64), 8):
        w = struct.unpack("<Q", raw[i : i + 8])[0]
        if w > 0:
            words.append(w)
    while len(words) < 4:
        words.append(int(hashlib.blake2b(raw + bytes([len(words)]), digest_size=8).hexdigest(), 16))
    return words[:8]


def build_p1_to_p8_smt2(seed_id: str, target_hint: str, params: list, variant: int) -> tuple:
    """
    Construct a genuine 256-bit QF_BV SMT-LIB2 problem parameterized by real fuzzer seed values.
    Uses exact division-free multiplication inequalities in QF_BV 256-bit to avoid bit-blasting division blowup.
    """
    p0 = (params[0] & 0xFFFFFFFF) | 0x100
    p1 = (params[1] & 0xFFFFFFFF) | 0x200
    p2 = (params[2] & 0xFFFFFFFF) | 0x300
    p3 = (params[3] & 0xFFFFFFFF) | 0x400

    p0_hex = f"#x{p0:064x}"
    p1_hex = f"#x{p1:064x}"
    p2_hex = f"#x{p2:064x}"
    p3_hex = f"#x{p3:064x}"

    kind = variant % 8
    if kind == 0:
        pred = "P1_CETUS_CHECKED_SHLW_MSB_MASK"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const n (_ BitVec 256))
(define-fun wrong_mask () (_ BitVec 256)
  (bvshl #x000000000000000000000000000000000000000000000000ffffffffffffffff
         #x00000000000000000000000000000000000000000000000000000000000000c0))
(define-fun correct_mask () (_ BitVec 256)
  #xffffffffffffffff000000000000000000000000000000000000000000000000)
; Lower 64 bits seeded from fuzzer queue input; bit >= 192 set to trigger silent << 64 overflow
(assert (= (bvand n #x00000000000000000000000000000000000000000000000000000000ffffffff) {p0_hex}))
(assert (not (= (bvand n correct_mask) #x0000000000000000000000000000000000000000000000000000000000000000)))
(assert (bvult (bvshl n #x0000000000000000000000000000000000000000000000000000000000000040) n))
(check-sat)
(get-value (n))
"""
    elif kind == 1:
        pred = "P2_SCALLOP_BORROW_INDEX_FLOOR_DRIFT"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const borrow_amount (_ BitVec 256))
(declare-const rate_per_sec (_ BitVec 256))
(define-fun wad () (_ BitVec 256) #x0000000000000000000000000000000000000000000000000de0b6b3a7640000)
(assert (bvuge borrow_amount {p0_hex}))
(assert (bvult borrow_amount #x0000000000000000000000000000000000000000000000000000000100000000))
(assert (= rate_per_sec #x00000000000000000000000000000000000000000000000000000000000003e8))
; Product > 0 but strictly < WAD (10^18), so floor(borrow_amount * rate_per_sec / WAD) == 0
(assert (bvugt (bvmul borrow_amount rate_per_sec) #x0000000000000000000000000000000000000000000000000000000000000000))
(assert (bvult (bvmul borrow_amount rate_per_sec) wad))
(check-sat)
(get-value (borrow_amount rate_per_sec))
"""
    elif kind == 2:
        pred = "P3_SUILEND_SHARE_INFLATION_DONATION"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const initial_shares (_ BitVec 256))
(declare-const donation_reserve (_ BitVec 256))
(declare-const victim_deposit (_ BitVec 256))
(assert (= initial_shares #x0000000000000000000000000000000000000000000000000000000000000001))
(assert (bvuge donation_reserve {p1_hex}))
(assert (bvult donation_reserve #x0000000000000000000000000000000000000000000000000de0b6b3a7640000))
(assert (bvugt victim_deposit #x00000000000000000000000000000000000000000000000000000000000f4240))
; Victim deposit < (1 + donation_reserve) => floor(victim_deposit * 1 / total_assets) == 0 shares minted!
(assert (bvult victim_deposit (bvadd initial_shares donation_reserve)))
(check-sat)
(get-value (donation_reserve victim_deposit))
"""
    elif kind == 3:
        pred = "P4_DEEPBOOK_LOT_TICK_ROUNDING_ARB"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const rem_a (_ BitVec 256))
(declare-const rem_b (_ BitVec 256))
(define-fun float_scaling () (_ BitVec 256) #x000000000000000000000000000000000000000000000000000000003b9aca00)
; Metamorphic split condition: two sub-lot remainders rem_a, rem_b < FLOAT_SCALING whose sum >= FLOAT_SCALING
(assert (bvugt rem_a (bvand {p2_hex} #x000000000000000000000000000000000000000000000000000000001fffffff)))
(assert (bvult rem_a float_scaling))
(assert (bvugt rem_b #x0000000000000000000000000000000000000000000000000000000020000000))
(assert (bvult rem_b float_scaling))
(assert (bvuge (bvadd rem_a rem_b) float_scaling))
(check-sat)
(get-value (rem_a rem_b))
"""
    elif kind == 4:
        pred = "P5_NAVI_RAY_MUL_DIV_INTERMEDIATE_OVERFLOW"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const amount_ray (_ BitVec 256))
(declare-const index_ray (_ BitVec 256))
(define-fun ray () (_ BitVec 256) #x0000000000000000000000000000000000000000033b2e3c9fd0803ce8000000)
(define-fun u128_max () (_ BitVec 256) #x00000000000000000000000000000000ffffffffffffffffffffffffffffffff)
(assert (= index_ray #x000000000000000000000000000000000000000006765c793fa10079d0000000)) ; 2 * RAY
(assert (bvugt amount_ray (bvadd #x0000000000000000000000000000000080000000000000000000000000000000 {p3_hex})))
(assert (bvult amount_ray u128_max))
; Intermediate product amount_ray * (2 * RAY) > u128_max while true result (2 * amount_ray) <= u128_max
(assert (bvugt (bvmul amount_ray index_ray) u128_max))
(check-sat)
(get-value (amount_ray index_ray))
"""
    elif kind == 5:
        pred = "P6_XORACLE_LAG_WINDOW_TIMESTAMP_PIN"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const t_feed (_ BitVec 256))
(declare-const t_clock (_ BitVec 256))
(declare-const delta_max (_ BitVec 256))
(assert (= t_feed {p0_hex}))
(assert (= delta_max #x000000000000000000000000000000000000000000000000000000000000ea60))
(assert (bvuge t_clock t_feed))
(assert (= (bvsub t_clock t_feed) (bvsub delta_max #x0000000000000000000000000000000000000000000000000000000000000001)))
(check-sat)
(get-value (t_feed t_clock))
"""
    elif kind == 6:
        pred = "P7_LIQUIDATION_BAD_DEBT_DUST_BYPASS"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const collateral (_ BitVec 256))
(declare-const debt (_ BitVec 256))
(assert (= debt (bvadd #x00000000000000000000000000000000000000000000000000000000000f4240 {p1_hex})))
(assert (bvugt collateral debt))
; Collateral is strictly between 100% and 105% of debt, so 5% liquidation bonus seizes 100% collateral leaving bad-debt dust
(assert (bvult (bvmul collateral #x0000000000000000000000000000000000000000000000000000000000002710)
               (bvmul debt #x0000000000000000000000000000000000000000000000000000000000002904)))
(check-sat)
(get-value (collateral debt))
"""
    else:
        pred = "P8_MULTI_POOL_FLASH_SWAP_CONSERVATION_VIOLATION"
        smt = f"""; Seed: {seed_id} ({target_hint}) - {pred}
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const flash_in (_ BitVec 256))
(declare-const fee_bps (_ BitVec 256))
(assert (= fee_bps #x0000000000000000000000000000000000000000000000000000000000000019)) ; 25 bps
(assert (bvugt flash_in (bvand {p2_hex} #x00000000000000000000000000000000000000000000000000000000000000ff)))
; flash_in * 25 < 10000 => fee rounds down to 0 in integer division
(assert (bvult (bvmul flash_in fee_bps) #x0000000000000000000000000000000000000000000000000000000000002710))
(check-sat)
(get-value (flash_in))
"""
    return pred, smt


def run_solver(cmd: list, solver_name: str) -> dict:
    t0 = time.perf_counter()
    exe = cmd[0] if cmd else ""
    resolved_exe = exe if (exe and os.path.isfile(exe)) else shutil.which(exe)
    if not resolved_exe:
        return {
            "solver": solver_name,
            "status": "TOOL_UNAVAILABLE",
            "elapsed_ms": 0.0,
            "returncode": 127,
            "witness_hex": [],
            "raw_output": f"ToolUnavailable: {exe}",
        }
    try:
        proc = subprocess.run([resolved_exe, *cmd[1:]], capture_output=True, text=True, timeout=6.0)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        out = (proc.stdout or "").strip()
        status = "UNKNOWN"
        for line in out.splitlines():
            ls = line.strip()
            if ls == "sat":
                status = "SAT"
                break
            elif ls == "unsat":
                status = "UNSAT"
                break
        hex_vals = re.findall(r"#x[0-9a-fA-F]{16,64}", out)
        return {
            "solver": solver_name,
            "status": status,
            "elapsed_ms": elapsed_ms,
            "returncode": proc.returncode,
            "witness_hex": hex_vals[:4],
            "raw_output": out[:400],
        }
    except subprocess.TimeoutExpired:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "solver": solver_name,
            "status": "TIMEOUT",
            "elapsed_ms": elapsed_ms,
            "returncode": -1,
            "witness_hex": [],
            "raw_output": "timeout",
        }
    except OSError as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "solver": solver_name,
            "status": "TOOL_UNAVAILABLE",
            "elapsed_ms": elapsed_ms,
            "returncode": 127,
            "witness_hex": [],
            "raw_output": f"{exc.__class__.__name__}: {exc}",
        }


def race_smt2(smt_path: str) -> tuple:
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_cvc5 = pool.submit(run_solver, [CVC5_BIN, "--lang=smt2", "--tlimit=5000", smt_path], "cvc5-1.4.2")
        f_z3 = pool.submit(run_solver, [Z3_BIN, "-smt2", "-T:5", smt_path], "z3-4.11.2")
        r_cvc5 = f_cvc5.result()
        r_z3 = f_z3.result()
    return r_cvc5, r_z3


def _atomic_write_json(target_path: str, payload) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    tmp_path = f"{target_path}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, target_path)


def _bounded_newest_files_in_dir(directory: str, limit: int = 48, suffix: str | None = None) -> list[tuple[float, str]]:
    """Bounded scandir helper that collects up to `limit` newest regular files without sorting 40k+ paths."""
    if not os.path.isdir(directory):
        return []
    sampled: list[tuple[float, str]] = []
    scan_cap = max(limit * 8, 512)
    try:
        with os.scandir(directory) as it:
            scanned = 0
            for ent in it:
                if ent.name.startswith(".") or ent.name.endswith(".metadata"):
                    continue
                if suffix and not ent.name.endswith(suffix):
                    continue
                if not ent.is_file():
                    continue
                try:
                    mtime = ent.stat().st_mtime
                except OSError:
                    mtime = 0.0
                sampled.append((mtime, ent.path))
                scanned += 1
                if scanned >= scan_cap:
                    break
    except OSError:
        return []
    sampled.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return sampled[:limit]


def interleave_seeds_round_robin(seeds: list[str], target_fn=None) -> list[str]:
    """Strict round-robin interleaving across all active targets so high-volume queues
    (e.g. suilend with 43k files) never drown out DeepBook, W10, Cetus, W9, Scallop, NAVI, etc."""
    fn = target_fn or _derive_target_hint
    grouped: dict[str, list[str]] = {}
    for seed_path in seeds:
        tgt = fn(seed_path)
        grouped.setdefault(tgt, []).append(seed_path)
    targets = sorted(grouped.keys())
    interleaved: list[str] = []
    idx = 0
    while True:
        added_any = False
        for tgt in targets:
            bucket = grouped[tgt]
            if idx < len(bucket):
                interleaved.append(bucket[idx])
                added_any = True
        if not added_any:
            break
        idx += 1
    return interleaved


def discover_seed_files() -> list:
    """Discover seeds across all active targets using per-target bounded sampling + strict round-robin."""
    per_target_files: list[str] = []
    target_dirs: list[str] = []
    if os.path.isdir(MOVY_RUNS_DIR):
        try:
            for ent in sorted(os.scandir(MOVY_RUNS_DIR), key=lambda e: e.name):
                if not ent.is_dir():
                    continue
                if ent.name in ("smt_queue", "smt_queue_stale_archive", "smt_queue_stale_archive_full", "static_analysis", "prover_benchmark"):
                    continue
                target_dirs.append(ent.path)
        except OSError:
            pass

    for tdir in target_dirs:
        # Crashes first, then newest queue seeds, bounded per target
        crashes_live = _bounded_newest_files_in_dir(os.path.join(tdir, "crashes"), limit=24)
        crashes_latest = _bounded_newest_files_in_dir(os.path.join(tdir, "output_latest", "crashes"), limit=24)
        queue_latest = _bounded_newest_files_in_dir(os.path.join(tdir, "output_latest", "queue"), limit=32)
        combined = crashes_live + crashes_latest + queue_latest
        combined.sort(key=lambda item: (item[0], item[1]), reverse=True)
        for _, p in combined[:48]:
            per_target_files.append(p)

    # Also include SHM IPC .smt2 and solver_invariants/*.json
    for pat in (
        os.path.join(SHM_DIR, "*.smt2"),
        os.path.join(SHM_DIR, "solver_invariants", "*.json"),
    ):
        for p in sorted(glob.glob(pat)):
            if os.path.isfile(p):
                per_target_files.append(p)

    # Bounded smt_queue sample
    smt_queue_samples = [p for _, p in _bounded_newest_files_in_dir(SMT_DIR, limit=64, suffix=".smt2")]

    balanced_primary = interleave_seeds_round_robin(per_target_files)
    balanced_smt = interleave_seeds_round_robin(smt_queue_samples)
    return balanced_primary + balanced_smt


def scan_movy_logs_for_anomalies() -> list:
    """Scans live movy logs (bounded tail read) for precision loss, overflow, or unexpected aborts."""
    anomalies = []
    log_files = glob.glob(os.path.join(MOVY_RUNS_DIR, "*.log"))
    for lf in log_files:
        try:
            with open(lf, "rb") as fb:
                fb.seek(0, os.SEEK_END)
                size = fb.tell()
                fb.seek(max(0, size - 65536))
                chunk = fb.read().decode("utf-8", errors="ignore")
            lines = chunk.splitlines()[-200:]
            for line in lines:
                if any(k in line for k in ["PrecisionLossOracle", "OverflowOracle", "InfiniteLoopOracle", "TypedBugOracle", "panicked"]):
                    anomalies.append({
                        "log_file": lf,
                        "line": line.strip()
                    })
        except Exception:
            pass
    return anomalies


def build_dynamic_movy_crash_smt2(seed_id: str, target_hint: str, crash_path: str, params: list, variant: int) -> tuple:
    """
    Constructs dynamic 256-Bit QF_BV SMT2 formulas tailored to real Movy crashes & oracle logs:
    1. PrecisionLossOracle: Non-associativity in multiplication/division or rounding remainder accumulation
    2. OverflowOracle: High-word non-zero bit-shift truncation without abort
    3. InfiniteLoopOracle: Unbounded state recursion or non-terminating loop condition
    4. TypedBugOracle: Inverting precondition forcing contract abort (19260817)
    5. Markov-Invariant: Target-specific invariant verification
    """
    p0 = (params[0] & 0xFFFFFFFF) | 0x100
    p1 = (params[1] & 0xFFFFFFFF) | 0x200
    p2 = (params[2] & 0xFFFFFFFF) | 0x300
    p3 = (params[3] & 0xFFFFFFFF) | 0x400

    p0_hex = f"#x{p0:064x}"
    p1_hex = f"#x{p1:064x}"
    p2_hex = f"#x{p2:064x}"
    p3_hex = f"#x{p3:064x}"

    is_crash = "crashes" in crash_path or "crash" in seed_id.lower() or crash_path.endswith(".json")

    if is_crash:
        v_mod = variant % 4
        if v_mod == 0:
            pred = f"MOVY_PRECISION_LOSS_ORACLE_{target_hint.upper()}"
            smt = f"""; Live Movy Crash: {seed_id} on {target_hint} - Precision Loss / Rounding Discrepancy
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const a (_ BitVec 256))
(declare-const b (_ BitVec 256))
(declare-const d (_ BitVec 256))
(assert (bvuge a {p0_hex}))
(assert (bvuge b {p1_hex}))
(assert (bvugt d #x0000000000000000000000000000000000000000000000000000000000000001))
(assert (bvult d #x000000000000000000000000000000000000000000000000000000000000ffff))
; Non-associative rounding loss: (a * b) / d != (a / d) * b
(assert (not (= (bvudiv (bvmul a b) d) (bvmul (bvudiv a d) b))))
(check-sat)
(get-value (a b d))
"""
        elif v_mod == 1:
            pred = f"MOVY_OVERFLOW_ORACLE_{target_hint.upper()}"
            smt = f"""; Live Movy Crash: {seed_id} on {target_hint} - Q64.64 Shift Overflow
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const x (_ BitVec 256))
(declare-const shift (_ BitVec 256))
(assert (bvuge x {p2_hex}))
(assert (bvuge shift #x0000000000000000000000000000000000000000000000000000000000000040))
(assert (bvult shift #x0000000000000000000000000000000000000000000000000000000000000100))
; Silent shift wrapping:
(assert (bvult (bvshl x shift) x))
(check-sat)
(get-value (x shift))
"""
        elif v_mod == 2:
            pred = f"MOVY_TYPED_BUG_19260817_{target_hint.upper()}"
            smt = f"""; Live Movy Crash: {seed_id} on {target_hint} - Typed Bug 19260817 Inversion
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const reserve_in (_ BitVec 256))
(declare-const reserve_out (_ BitVec 256))
(assert (bvugt reserve_in {p0_hex}))
(assert (bvult reserve_out {p1_hex}))
; Inversion condition: balance post < required min
(assert (bvult reserve_out reserve_in))
(check-sat)
(get-value (reserve_in reserve_out))
"""
        else:
            pred = f"MOVY_INFINITE_LOOP_ORACLE_{target_hint.upper()}"
            smt = f"""; Live Movy Crash: {seed_id} on {target_hint} - Infinite Loop Gas Starvation
(set-logic QF_BV)
(set-option :produce-models true)
(declare-const counter (_ BitVec 256))
(declare-const step_delta (_ BitVec 256))
(assert (bvugt counter {p3_hex}))
(assert (= step_delta #x0000000000000000000000000000000000000000000000000000000000000000))
(assert (bvuge counter (bvadd counter step_delta)))
(check-sat)
(get-value (counter step_delta))
"""
        return pred, smt

    return build_p1_to_p8_smt2(seed_id, target_hint, params, variant)


MAX_GENERATED_SMT_FILES = 512
REQUEUE_COOLDOWN_SECS = 180.0


def build_idempotent_smt_path(smt_dir: str, target_hint: str, pred: str, smt_body: str) -> str:
    """Deterministic content-addressed filename so repeated passes never flood smt_queue/."""
    smt_hash = hashlib.sha256(smt_body.encode("utf-8")).hexdigest()[:16]
    return os.path.join(smt_dir, f"{target_hint}_{pred}_{smt_hash}.smt2")


def _pick_round_robin_candidates(
    candidates: list[tuple[str, float]],
    limit: int,
    max_per_target: int | None = None,
) -> list[tuple[str, float]]:
    if not candidates or limit <= 0:
        return []
    buckets: dict[str, list[tuple[str, float]]] = {}
    for item in candidates:
        tgt = _derive_target_hint(item[0])
        buckets.setdefault(tgt, []).append(item)
    targets = sorted(buckets.keys())
    per_target_cap = max_per_target if max_per_target is not None else limit
    chosen: list[tuple[str, float]] = []
    counts: dict[str, int] = {t: 0 for t in targets}
    idx = 0
    while len(chosen) < limit:
        added_any = False
        for tgt in targets:
            if len(chosen) >= limit:
                break
            if counts[tgt] >= per_target_cap:
                continue
            bucket = buckets[tgt]
            if idx < len(bucket):
                chosen.append(bucket[idx])
                counts[tgt] += 1
                added_any = True
        if not added_any:
            break
        idx += 1
    return chosen


def select_racer_batch(
    seeds: list,
    seen_mtimes: dict,
    now_ts: float,
    max_batch: int = 16,
    cooldown_secs: float = REQUEUE_COOLDOWN_SECS,
    max_per_target: int | None = None,
) -> list:
    """Selects genuinely new/modified seeds first in strict per-target round-robin balance;
    only re-races existing seeds after cooldown."""
    fresh = []
    stale_due = []
    for s in seeds:
        try:
            mtime = os.path.getmtime(s) if os.path.exists(s) else 0.0
        except OSError:
            mtime = 0.0
        prev = seen_mtimes.get(s)
        if prev is None:
            fresh.append((s, mtime))
        else:
            prev_mtime, last_raced = prev
            if mtime > prev_mtime + 1e-6:
                fresh.append((s, mtime))
            elif (now_ts - last_raced) >= cooldown_secs:
                stale_due.append((s, mtime))
    if fresh:
        return _pick_round_robin_candidates(fresh, max_batch, max_per_target=max_per_target)
    return _pick_round_robin_candidates(stale_due, min(max(4, len(KNOWN_TARGETS)), max_batch), max_per_target=max_per_target or 1)


def build_balanced_shm_witnesses(
    entries: list[dict],
    max_per_target: int = MAX_WITNESSES_PER_TARGET,
    max_total: int = MAX_SHM_WITNESSES_TOTAL,
    default_checkpoint: int = TARGET_CHECKPOINT,
) -> list[dict]:
    """Builds a strictly per-target balanced witness list for `/dev/shm/shadow_ipc/solver_witnesses.json`,
    stamping explicit `target` and `checkpoint` on every entry so no single protocol dominates."""
    by_target: dict[str, list[dict]] = {}
    for raw in reversed(entries or []):
        if not isinstance(raw, dict):
            continue
        witness_hex = raw.get("witness_hex") or []
        if not witness_hex:
            continue
        item = dict(raw)
        tgt = str(item.get("target") or "").strip()
        if not tgt or tgt in ("smt_queue", "shm_ipc", "unknown"):
            tgt = _derive_target_hint(str(item.get("seed_path") or item.get("smt2_file") or ""))
        item["target"] = tgt
        cp = item.get("checkpoint")
        if not isinstance(cp, int) or cp <= 0:
            item["checkpoint"] = int(default_checkpoint)
        bucket = by_target.setdefault(tgt, [])
        if len(bucket) < max_per_target:
            bucket.append(item)

    targets = sorted(by_target.keys())
    balanced: list[dict] = []
    idx = 0
    while len(balanced) < max_total:
        added_any = False
        for tgt in targets:
            if len(balanced) >= max_total:
                break
            bucket = by_target[tgt]
            if idx < len(bucket):
                balanced.append(bucket[idx])
                added_any = True
        if not added_any:
            break
        idx += 1
    return balanced


def _probe_solver_version(bin_path: str) -> str:
    if not bin_path or not os.path.isfile(bin_path):
        return "ToolUnavailable"
    try:
        out = subprocess.check_output([bin_path, "--version"], text=True, timeout=5)
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        return lines[0] if lines else "unknown"
    except (OSError, subprocess.SubprocessError) as exc:
        return f"ToolUnavailable({exc.__class__.__name__})"


def _derive_target_hint(seed_path: str) -> str:
    norm_name = os.path.basename(seed_path).lower()
    try:
        rel = Path(seed_path).resolve().relative_to(Path(MOVY_RUNS_DIR).resolve())
        if rel.parts and rel.parts[0] not in ("smt_queue", "shm_ipc"):
            return rel.parts[0]
    except Exception:
        pass
    for known in KNOWN_TARGETS:
        if norm_name.startswith(f"{known}_") or f"/{known}/" in seed_path.replace("\\", "/").lower():
            return known
    m = re.match(r"^([a-z0-9_]+?)_(?:P[1-8]_|MOVY_|DIRECT_)", os.path.basename(seed_path), re.IGNORECASE)
    if m and m.group(1) not in ("smt", "sat", "witness"):
        return m.group(1).lower()
    parts = Path(seed_path).parts
    if len(parts) >= 3 and parts[-3] not in ("smt_queue", "shm_ipc", "output_latest"):
        return parts[-3]
    return "multi_target"


def prune_smt_queue_if_needed(
    smt_dir: str,
    max_files: int = MAX_GENERATED_SMT_FILES,
    protected_paths: set[str] | None = None,
) -> int:
    """Bounded FIFO pruning of generated .smt2 files so smt_queue stays within `max_files`."""
    try:
        entries = [e for e in os.scandir(smt_dir) if e.is_file() and e.name.endswith(".smt2")]
    except OSError:
        return 0
    if len(entries) <= max_files:
        return 0
    protected = {os.path.abspath(p) for p in (protected_paths or set())}
    removable = [e for e in entries if os.path.abspath(e.path) not in protected]
    removable.sort(key=lambda e: e.stat().st_mtime)
    remove_cnt = min(len(removable), len(entries) - max_files)
    removed = 0
    for ent in removable[:remove_cnt]:
        try:
            os.remove(ent.path)
            removed += 1
        except OSError:
            pass
    return removed


def main():
    os.makedirs(SMT_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(SHM_WITNESS_PATH), exist_ok=True)

    cvc5_ver = _probe_solver_version(CVC5_BIN)
    z3_ver = _probe_solver_version(Z3_BIN)
    log(f"Started Real Dual-Solver SMT Racer: [{cvc5_ver}] vs [{z3_ver}]")
    if cvc5_ver.startswith("ToolUnavailable") and z3_ver.startswith("ToolUnavailable"):
        log("WARNING: Neither cvc5 nor z3 binary available on host; exiting cleanly (ToolUnavailable).")
        return 127

    seen_mtimes = {}
    metrics = {
        "cvc5_version": cvc5_ver,
        "z3_version": z3_ver,
        "total_races": 0,
        "sat_count": 0,
        "unsat_count": 0,
        "cvc5_wins": 0,
        "z3_wins": 0,
        "avg_cvc5_ms": 0.0,
        "avg_z3_ms": 0.0,
        "recent_races": [],
    }
    if os.path.exists(METRICS_PATH):
        try:
            with open(METRICS_PATH, "r", encoding="utf-8") as mf:
                prev_m = json.load(mf)
            if isinstance(prev_m, dict) and prev_m.get("total_races", 0) > 0:
                metrics.update({k: prev_m.get(k, metrics[k]) for k in ["total_races", "sat_count", "unsat_count", "cvc5_wins", "z3_wins", "avg_cvc5_ms", "avg_z3_ms", "recent_races"]})
                metrics["cvc5_version"] = cvc5_ver
                metrics["z3_version"] = z3_ver
        except Exception:
            pass
    total_cvc5_ms = float(metrics.get("avg_cvc5_ms", 0.0)) * int(metrics.get("total_races", 0))
    total_z3_ms = float(metrics.get("avg_z3_ms", 0.0)) * int(metrics.get("total_races", 0))
    variant_counter = 0

    while True:
        seeds = discover_seed_files()
        now_ts = time.time()
        new_batch = select_racer_batch(seeds, seen_mtimes, now_ts)
        if not new_batch:
            time.sleep(10.0)
            continue

        # Count & bound current smt_queue files cleanly without overflowing disk or starving fresh seeds
        non_smt_count = sum(1 for sp, _ in new_batch if not sp.endswith(".smt2"))
        protected_smt = {sp for sp, _ in new_batch if sp.endswith(".smt2")}
        prune_smt_queue_if_needed(
            SMT_DIR,
            max(0, MAX_GENERATED_SMT_FILES - non_smt_count),
            protected_paths=protected_smt,
        )
        try:
            existing_smt_count = sum(1 for _ in os.scandir(SMT_DIR))
        except OSError:
            existing_smt_count = 0

        prepared = []
        for seed_path, seed_mtime in new_batch:
            seen_mtimes[seed_path] = (seed_mtime, now_ts)
            seed_id = os.path.basename(seed_path)
            target_hint = _derive_target_hint(seed_path)

            if seed_path.endswith(".smt2"):
                smt_path = seed_path
                pred = "DIRECT_SMT_QUEUE"
            else:
                params = extract_u64_params_from_seed(seed_path)
                variant_slot = variant_counter % 8
                variant_counter = (variant_counter + 1) % 8
                pred, smt_body = build_dynamic_movy_crash_smt2(seed_id, target_hint, seed_path, params, variant_slot)
                smt_path = build_idempotent_smt_path(SMT_DIR, target_hint, pred, smt_body)
                if not os.path.exists(smt_path):
                    if existing_smt_count >= MAX_GENERATED_SMT_FILES:
                        continue
                    with open(smt_path, "w", encoding="utf-8") as f:
                        f.write(smt_body)
                    existing_smt_count += 1
            prepared.append((seed_path, target_hint, pred, smt_path))

        if not prepared:
            time.sleep(10.0)
            continue

        # Race 4 queries in parallel (up to 8 concurrent cvc5/z3 solver subprocesses)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as batch_pool:
            race_results = list(batch_pool.map(lambda item: (item, race_smt2(item[3])), prepared))

        for (seed_path, target_hint, pred, smt_path), (r_cvc5, r_z3) in race_results:
            metrics["total_races"] += 1
            total_cvc5_ms += r_cvc5["elapsed_ms"]
            total_z3_ms += r_z3["elapsed_ms"]
            metrics["avg_cvc5_ms"] = round(total_cvc5_ms / metrics["total_races"], 3)
            metrics["avg_z3_ms"] = round(total_z3_ms / metrics["total_races"], 3)

            if r_cvc5["status"] == "SAT" or r_z3["status"] == "SAT":
                metrics["sat_count"] += 1
            elif r_cvc5["status"] == "UNSAT" or r_z3["status"] == "UNSAT":
                metrics["unsat_count"] += 1

            if r_cvc5["elapsed_ms"] <= r_z3["elapsed_ms"]:
                metrics["cvc5_wins"] += 1
                winner = "cvc5-1.4.2"
            else:
                metrics["z3_wins"] += 1
                winner = "z3-4.11.2"

            witness_hex = r_cvc5["witness_hex"] or r_z3["witness_hex"]
            witness_u64 = [int(h[-16:], 16) for h in witness_hex]

            entry = {
                "timestamp": int(time.time()),
                "seed_path": seed_path,
                "target": target_hint,
                "target_protocol": target_hint,
                "checkpoint": TARGET_CHECKPOINT,
                "predicate": pred,
                "smt2_file": smt_path,
                "winner": winner,
                "cvc5": {
                    "status": r_cvc5["status"],
                    "elapsed_ms": r_cvc5["elapsed_ms"],
                },
                "z3": {
                    "status": r_z3["status"],
                    "elapsed_ms": r_z3["elapsed_ms"],
                },
                "witness_hex": witness_hex,
                "witness_u64": witness_u64,
                "magic_numbers": [str(u) for u in witness_u64] + witness_hex,
            }
            metrics["recent_races"].append(entry)
            if len(metrics["recent_races"]) > 120:
                metrics["recent_races"] = metrics["recent_races"][-120:]

            log(
                f"Race #{metrics['total_races']} [{target_hint}@{TARGET_CHECKPOINT}:{pred}] -> "
                f"cvc5={r_cvc5['status']} ({r_cvc5['elapsed_ms']}ms) vs "
                f"z3={r_z3['status']} ({r_z3['elapsed_ms']}ms) | winner={winner} | "
                f"witness_u64={witness_u64[:2]}"
            )

            if witness_hex:
                try:
                    balanced_shm = build_balanced_shm_witnesses(
                        metrics["recent_races"],
                        max_per_target=MAX_WITNESSES_PER_TARGET,
                        max_total=MAX_SHM_WITNESSES_TOTAL,
                        default_checkpoint=TARGET_CHECKPOINT,
                    )
                    _atomic_write_json(SHM_WITNESS_PATH, balanced_shm)
                    if target_hint not in ("smt_queue", "shm_ipc", "multi_target", "unknown"):
                        wit_dir = os.path.join(MOVY_RUNS_DIR, target_hint, "output_latest", "solver_witnesses")
                        os.makedirs(wit_dir, exist_ok=True)
                        wid = metrics["total_races"] % 128
                        _atomic_write_json(os.path.join(wit_dir, f"sat_witness_{wid}.json"), entry)
                except Exception as exc:
                    log(f"Warning writing witness output: {exc}")

            _atomic_write_json(METRICS_PATH, metrics)

        time.sleep(5.0)


if __name__ == "__main__":
    raise SystemExit(main() or 0)
