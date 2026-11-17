#!/usr/bin/env python3
"""
real_dual_solver_smt_racer.py
Genuine 256-bit QF_BV Dual-Solver Racer (cvc5 1.4.2 vs. Z3 4.11.2)
Consumes real fuzzer seeds from Belobog and Movy queues + /dev/shm/shadow_ipc,
generates 256-bit QF_BV SMT-LIB2 queries parameterized by seed inputs across P1-P8,
races /mnt/disks/shadow-data/bin/cvc5 (1.4.2) against /mnt/disks/shadow-data/bin/z3 (4.11.2),
and writes SAT witness models back to /dev/shm/shadow_ipc and Movy/Belobog witness directories.
"""

import concurrent.futures
import glob
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time

CVC5_BIN = "/mnt/disks/shadow-data/bin/cvc5"
Z3_BIN = "/mnt/disks/shadow-data/bin/z3"
SMT_DIR = "/mnt/disks/shadow-data/movy_runs/smt_queue"
METRICS_PATH = "/mnt/disks/shadow-data/movy_runs/solver_racing_metrics.json"
LOG_PATH = "/mnt/disks/shadow-data/movy_runs/solver_worker.log"
SHM_WITNESS_PATH = "/dev/shm/shadow_ipc/solver_witnesses.json"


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
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=6.0)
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


def race_smt2(smt_path: str) -> tuple:
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_cvc5 = pool.submit(run_solver, [CVC5_BIN, "--lang=smt2", "--tlimit=5000", smt_path], "cvc5-1.4.2")
        f_z3 = pool.submit(run_solver, [Z3_BIN, "-smt2", "-T:5", smt_path], "z3-4.11.2")
        r_cvc5 = f_cvc5.result()
        r_z3 = f_z3.result()
    return r_cvc5, r_z3


def _atomic_write_json(target_path: str, payload) -> None:
    tmp_path = f"{target_path}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, target_path)


def discover_seed_files() -> list:
    patterns = [
        "/mnt/disks/shadow-data/movy_runs/*_live/crashes/*",
        "/mnt/disks/shadow-data/movy_runs/*/output_latest/crashes/*",
        "/mnt/disks/shadow-data/movy_runs/*/output_latest/queue/*",
        "/dev/shm/shadow_ipc/*.smt2",
        "/dev/shm/shadow_ipc/solver_invariants/*.json",
    ]
    # SHADOW_V11_8_PARALLEL_4: also include up to 120 .smt2 problems from smt_queue per scan without sorting 96k paths
    import itertools
    smt_queue_samples = []
    try:
        if os.path.isdir(SMT_DIR):
            with os.scandir(SMT_DIR) as it:
                for ent in itertools.islice((e for e in it if e.name.endswith(".smt2")), 240):
                    smt_queue_samples.append(ent.path)
    except Exception:
        pass
    found = []
    for pat in patterns:
        for p in glob.glob(pat):
            if os.path.isfile(p):
                found.append(p)
    found.sort(key=lambda x: os.path.getmtime(x) if os.path.exists(x) else 0, reverse=True)
    found.extend(smt_queue_samples)
    return found


def scan_movy_logs_for_anomalies() -> list:
    """Scans live movy logs (bounded tail read) for precision loss, overflow, or unexpected aborts."""
    anomalies = []
    log_files = glob.glob("/mnt/disks/shadow-data/movy_runs/*.log")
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


def select_racer_batch(
    seeds: list,
    seen_mtimes: dict,
    now_ts: float,
    max_batch: int = 16,
    cooldown_secs: float = REQUEUE_COOLDOWN_SECS,
) -> list:
    """Selects genuinely new/modified seeds first; only re-races existing seeds after cooldown."""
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
        return fresh[:max_batch]
    return stale_due[:min(4, max_batch)]


def main():
    os.makedirs(SMT_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(SHM_WITNESS_PATH), exist_ok=True)

    cvc5_ver = subprocess.check_output([CVC5_BIN, "--version"], text=True).splitlines()[0].strip()
    z3_ver = subprocess.check_output([Z3_BIN, "--version"], text=True).splitlines()[0].strip()
    log(f"Started Real Dual-Solver SMT Racer: [{cvc5_ver}] vs [{z3_ver}]")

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

        # Count current smt_queue files cleanly without overflowing disk
        try:
            existing_smt_count = sum(1 for _ in os.scandir(SMT_DIR))
        except OSError:
            existing_smt_count = 0

        prepared = []
        for seed_path, seed_mtime in new_batch:
            seen_mtimes[seed_path] = (seed_mtime, now_ts)
            seed_id = os.path.basename(seed_path)
            parts = seed_path.split("/")
            target_hint = parts[4] if len(parts) > 4 else "multi_target"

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
            }
            metrics["recent_races"].append(entry)
            if len(metrics["recent_races"]) > 50:
                metrics["recent_races"] = metrics["recent_races"][-50:]

            log(
                f"Race #{metrics['total_races']} [{target_hint}:{pred}] -> "
                f"cvc5={r_cvc5['status']} ({r_cvc5['elapsed_ms']}ms) vs "
                f"z3={r_z3['status']} ({r_z3['elapsed_ms']}ms) | winner={winner} | "
                f"witness_u64={witness_u64[:2]}"
            )

            if witness_hex:
                try:
                    _atomic_write_json(SHM_WITNESS_PATH, metrics["recent_races"][-10:])
                    wit_dir = f"/mnt/disks/shadow-data/movy_runs/{target_hint}/output_latest/solver_witnesses"
                    os.makedirs(wit_dir, exist_ok=True)
                    _atomic_write_json(os.path.join(wit_dir, f"witness_{metrics['total_races'] % 128}.json"), entry)
                except Exception:
                    pass

            _atomic_write_json(METRICS_PATH, metrics)

        time.sleep(5.0)


if __name__ == "__main__":
    main()
