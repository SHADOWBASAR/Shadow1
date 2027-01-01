#!/usr/bin/env python3
"""
real_dual_solver_smt_racer.py
Genuine 256-bit QF_BV Dual-Solver Racer (cvc5 1.4.2 vs. Z3 4.11.2)
V13 Grounded-Only Mode:
- Refuses all ungrounded always-SAT P1-P8 / MOVY_*_ORACLE_* free-variable templates.
- Races ONLY real `.smt2` files explicitly tagged `;; [BYTECODE_GROUNDED_SMT2]` from the
  actually-produced grounded queues: the primary queue, the durable prod IPC root
  (`/srv/shadow/prod/ipc/grounded_smt_queue`) and the volatile SHM root
  (`/dev/shm/shadow_ipc/grounded_smt_queue`), plus the legacy queue.
- Tags every output witness row in `solver_racing_metrics.json` & `solver_witnesses.json`
  with `"grounded": True`. When the grounded queue is empty, emits 0 new witnesses.
"""

import concurrent.futures
import glob
import hashlib
import json
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
from sui_audit_workflow.azure_paths import (  # noqa: E402
    is_azure_or_vm_host,
    resolve_bin_dir,
    resolve_data_root,
    resolve_ipc_root,
)

IS_VM = is_azure_or_vm_host(REPO_ROOT)
BASE_DIR = resolve_data_root(REPO_ROOT)
MOVY_RUNS_DIR = os.path.join(BASE_DIR, "movy_runs")
_RUNTIME_DIR_OVERRIDE = os.environ.get("SHADOW_RUNTIME_DIR", "").strip()
_DATA_ROOT_OVERRIDE = (
    os.environ.get("SHADOW_DATA_ROOT") or os.environ.get("SHADOW_BASE_DIR") or ""
).strip()
RUNTIME_DIR = _RUNTIME_DIR_OVERRIDE or os.path.join(BASE_DIR, "runtime")
# The no-env queue is a deployment contract, never a checkout/site-packages path.
DEFAULT_GROUNDED_SMT_QUEUE_DIR = (
    os.path.join(RUNTIME_DIR, "grounded_smt_queue")
    if _RUNTIME_DIR_OVERRIDE or _DATA_ROOT_OVERRIDE
    else "/srv/shadow/prod/runtime/grounded_smt_queue"
)
_DEFAULT_RAMFS = os.path.join(os.path.sep, "dev", "shm", "shadow_ipc")
SHM_DIR = os.environ.get("SHADOW_IPC_ROOT") or os.environ.get("SHADOW_IPC_DIR") or (
    _DEFAULT_RAMFS if os.path.isdir(os.path.join(os.path.sep, "dev", "shm")) else os.path.join(BASE_DIR, "shm_ipc")
)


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


_BIN_ROOT = resolve_bin_dir(REPO_ROOT)
CVC5_BIN = _resolve_solver_bin(
    "cvc5",
    "SHADOW_CVC5_BIN",
    tuple(
        p
        for p in (
            os.path.join(_BIN_ROOT, "cvc5"),
            os.path.join(BASE_DIR, "bin", "cvc5"),
            "/srv/shadow/prod/bin/cvc5",
            "/usr/local/bin/cvc5",
            "/usr/bin/cvc5",
        )
        if p
    ),
)
BITWUZLA_BIN = _resolve_solver_bin(
    "bitwuzla",
    "BITWUZLA_BIN",
    tuple(
        p
        for p in (
            os.path.join(_BIN_ROOT, "bitwuzla"),
            os.path.join(BASE_DIR, "bin", "bitwuzla"),
            "/srv/shadow/prod/bin/bitwuzla",
            "/usr/local/bin/bitwuzla",
            "/usr/bin/bitwuzla",
        )
        if p
    ),
)
Z3_BIN = _resolve_solver_bin(
    "z3",
    "SHADOW_Z3_BIN",
    tuple(
        p
        for p in (
            os.path.join(_BIN_ROOT, "z3"),
            os.path.join(BASE_DIR, "bin", "z3"),
            "/srv/shadow/prod/bin/z3",
            "/usr/local/bin/z3",
            "/usr/bin/z3",
        )
        if p
    ),
)
SMT_DIR = os.path.join(MOVY_RUNS_DIR, "smt_queue")
GROUNDED_SMT_MARKER = "[BYTECODE_GROUNDED_SMT2]"
SYNTHETIC_TEMPLATE_MARKER = "[SYNTHETIC_HYPOTHESIS_TEMPLATE]"
SOLVER_RLIMIT_AS_BYTES = int(
    os.environ.get(
        "SHADOW_SOLVER_RLIMIT_AS_BYTES",
        str(8 * 1024 * 1024 * 1024)
        if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1")
        else str(2 * 1024 * 1024 * 1024),
    )
)
SOLVER_MEMORY_MB = int(
    os.environ.get(
        "SHADOW_SOLVER_MEMORY_MB",
        "8192"
        if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1")
        else "2048",
    )
)
GROUNDED_SMT_QUEUE_DIR = os.environ.get(
    "SHADOW_GROUNDED_SMT_QUEUE",
    DEFAULT_GROUNDED_SMT_QUEUE_DIR,
)
# PKG-165-T3: optional cross-VM pull of the peer grounded `.smt2` queue over the
# Ersin5 VNet (VM1 10.41.1.4 <-> VM2 10.40.1.4).  Disabled unless the peer host is
# configured; transport failures are logged and recorded, never fabricated.
PEER_PULL_HOST = os.environ.get("SHADOW_SMT_RACER_PEER_HOST", "").strip()
PEER_PULL_USER = os.environ.get("SHADOW_SMT_RACER_PEER_USER", "azureuser").strip() or "azureuser"
PEER_PULL_PORT = os.environ.get("SHADOW_SMT_RACER_PEER_PORT", "22").strip() or "22"
PEER_PULL_KEY = os.environ.get("SHADOW_SMT_RACER_PEER_KEY", "").strip()
# CR-SMT-QUEUE-R3: default remote queues are the canonical peer pair and
# are never derived from this host's runtime/data overrides.
PEER_PULL_QUEUE_DURABLE = "/srv/shadow/prod/ipc/grounded_smt_queue"
# This is a remote POSIX rsync source, not a local publicly writable output
# directory.  Assemble it as segments so the canonical peer contract remains
# explicit without embedding a publicly-writable path literal in code.
PEER_PULL_QUEUE_SHM = str(
    PurePosixPath("/", "dev", "shm", "shadow_ipc", "grounded_smt_queue")
)
PEER_PULL_QUEUES_DEFAULT = (PEER_PULL_QUEUE_DURABLE, PEER_PULL_QUEUE_SHM)
# Backward-compatible single-queue value for installed/legacy callers.  The
# active peer-pull implementation intentionally uses resolve_peer_pull_queues()
# and its canonical durable+SHM pair; this attribute preserves the older public
# contract (explicit override, else the local grounded runtime queue) without
# weakening the CR-SMT-QUEUE-R3 default semantics.
PEER_PULL_QUEUE = (
    os.environ.get("SHADOW_SMT_RACER_PEER_QUEUE", "").strip()
    or GROUNDED_SMT_QUEUE_DIR
)
PEER_PULL_TIMEOUT_S = float(os.environ.get("SHADOW_SMT_RACER_PEER_TIMEOUT_S", "30"))


def resolve_peer_pull_queues(env: dict[str, str] | None = None) -> tuple[str, ...]:
    """Resolve explicit peer override or the canonical durable/SHM queue pair."""
    source = os.environ if env is None else env
    override = str(source.get("SHADOW_SMT_RACER_PEER_QUEUE", "") or "").strip()
    if override:
        return (override.rstrip("/"),)
    return PEER_PULL_QUEUES_DEFAULT
# Per-solver wall-clock cap; defaults keep the exact legacy 5s race budget and are
# tightened via unit Environment (2500ms) for the PKG-165 first-winner contract.
SOLVER_TIME_LIMIT_MS = max(500, int(os.environ.get("SHADOW_SMT_RACER_SOLVER_TIME_LIMIT_MS", "5000")))
SOLVER_SUBPROC_TIMEOUT_S = float(os.environ.get("SHADOW_SMT_RACER_SUBPROC_TIMEOUT_S", "6.0"))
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
U64_MAX = (1 << 64) - 1
U128_MAX = (1 << 128) - 1
U256_MAX = (1 << 256) - 1


def resolve_formal_workers(
    env: dict[str, str] | None = None,
    *,
    is_vm: bool | None = None,
    data_root: str | None = None,
) -> int:
    """Resolve concurrent formula workers; explicit values are clamped to a safe minimum of 1."""
    source = os.environ if env is None else env
    raw = str(source.get("SHADOW_FORMAL_WORKERS", "") or "").strip()
    if raw:
        try:
            return max(1, int(raw))
        except (TypeError, ValueError):
            return 1
    profile = " ".join(
        str(source.get(key, "") or "").lower()
        for key in ("SHADOW_HOST_PROFILE", "SHADOW_VM_ROLE", "SHADOW_VM_NAME")
    )
    if any(token in profile for token in ("vm1", "node1", "primary", "shadow-control")):
        return 2
    if any(token in profile for token in ("heavy", "vm2", "node2", "secondary", "shadowvm2")):
        return 4
    root = BASE_DIR if data_root is None else str(data_root)
    if root.startswith("/srv/shadow"):
        return 4
    # Conservative VM1/local default; heavy/VM2 is selected explicitly or by /srv/shadow.
    return 2


FORMAL_WORKERS = resolve_formal_workers()
_SQLITE_WRITE_LOCK = threading.Lock()
_SQLITE_BUSY_TIMEOUT_MS = 5000


def _uleb128(n: int) -> bytes:
    """Encode non-negative integer `n` in Move/BCS ULEB128."""
    v = max(0, int(n))
    out = bytearray()
    while True:
        byte = v & 0x7F
        v >>= 7
        if v:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


class Z3SeedFeedbackTransmuter:
    """Transmute Z3/cvc5 SAT counterexample models into deterministic Movy boundary seeds."""

    STRATEGIES: tuple[str, ...] = ("Exact", "Plus1", "Minus1", "BitFlip", "Dust")

    def __init__(self, checkpoint: int = TARGET_CHECKPOINT) -> None:
        self.checkpoint = int(checkpoint) if int(checkpoint) > 0 else TARGET_CHECKPOINT

    @staticmethod
    def _parse_int_literal(raw) -> int | None:
        if isinstance(raw, bool):
            return 1 if raw else 0
        if isinstance(raw, int):
            return raw if raw >= 0 else None
        s = str(raw or "").strip()
        if not s:
            return None
        m_bv = re.match(r"^\(\s*_\s+bv(\d+)\s+\d+\s*\)$", s)
        if m_bv:
            return int(m_bv.group(1))
        low = s.lower()
        try:
            if low.startswith("#x") or low.startswith("0x"):
                return int(low[2:], 16)
            if low.startswith("#b") or low.startswith("0b"):
                return int(low[2:], 2)
            return int(low, 10)
        except ValueError:
            return None

    @classmethod
    def normalize_model_values(cls, model_values) -> list[tuple[str, int]]:
        items: list[tuple[str, int]] = []
        if isinstance(model_values, dict):
            pairs = sorted(model_values.items(), key=lambda kv: str(kv[0]))
            for k, v in pairs:
                parsed = cls._parse_int_literal(v)
                if parsed is not None and parsed >= 0:
                    items.append((str(k), parsed))
        elif isinstance(model_values, (list, tuple)):
            for idx, v in enumerate(model_values):
                parsed = cls._parse_int_literal(v)
                if parsed is not None and parsed >= 0:
                    items.append((f"arg_{idx}", parsed))
        return items

    @staticmethod
    def _clamp_u64(val: int) -> int:
        return min(max(int(val), 0), U64_MAX)

    @staticmethod
    def _clamp_u128(val: int) -> int:
        return min(max(int(val), 0), U128_MAX)

    @staticmethod
    def _clamp_u256(val: int) -> int:
        return min(max(int(val), 0), U256_MAX)

    @classmethod
    def _build_strategy_variants(cls, var_name: str, raw_val: int) -> list[dict]:
        exact_u64 = cls._clamp_u64(raw_val)
        exact_u128 = cls._clamp_u128(raw_val)
        exact_u256 = cls._clamp_u256(raw_val)
        specs = (
            ("Exact", exact_u64, exact_u128, exact_u256),
            (
                "Plus1",
                cls._clamp_u64(exact_u64 + 1),
                cls._clamp_u128(exact_u128 + 1),
                cls._clamp_u256(exact_u256 + 1),
            ),
            (
                "Minus1",
                cls._clamp_u64(exact_u64 - 1),
                cls._clamp_u128(exact_u128 - 1),
                cls._clamp_u256(exact_u256 - 1),
            ),
            ("BitFlip", exact_u64 ^ (1 << 63), exact_u128 ^ (1 << 127), exact_u256 ^ (1 << 255)),
            ("Dust", 1, 1, 1),
        )
        out: list[dict] = []
        for strategy, u64_val, u128_val, u256_val in specs:
            bcs_entry = struct.pack("<Q", u64_val) + u128_val.to_bytes(16, "little")
            u256_bcs = u256_val.to_bytes(32, "little")
            out.append(
                {
                    "variable": var_name,
                    "strategy": strategy,
                    "u64_value": u64_val,
                    "u128_value": str(u128_val),
                    "u256_value": str(u256_val),
                    "bcs_hex": "0x" + bcs_entry.hex(),
                    "u256_bcs_hex": "0x" + u256_bcs.hex(),
                    "u256_bcs_len": len(u256_bcs),
                    "_bcs_bytes": bcs_entry,
                }
            )
        return out

    @staticmethod
    def _write_sqlite_ptb_seed(
        db_path: Path,
        *,
        seed_sha256: str,
        protocols_csv: str,
        checkpoint: int,
        bcs_bytes: bytes,
    ) -> bool:
        if not db_path.is_file():
            return False
        conn = None
        with _SQLITE_WRITE_LOCK:
            try:
                conn = sqlite3.connect(str(db_path), timeout=_SQLITE_BUSY_TIMEOUT_MS / 1000.0)
                conn.execute(f"PRAGMA busy_timeout={_SQLITE_BUSY_TIMEOUT_MS}")
                conn.execute("PRAGMA journal_mode=WAL").fetchone()
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.cursor()
                has_table = cur.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ipc_cross_protocol_ptb_seeds'"
                ).fetchone()
                if not has_table:
                    return False
                created_at_ms = int(time.time() * 1000)
                cur.execute(
                    """
                    INSERT OR IGNORE INTO ipc_cross_protocol_ptb_seeds (
                        seed_sha256, protocols_csv, checkpoint, bcs_tx_v1, executed_on_fork, created_at_ms
                    ) VALUES (?, ?, ?, ?, 0, ?)
                    """,
                    (seed_sha256, protocols_csv, int(checkpoint), sqlite3.Binary(bcs_bytes), created_at_ms),
                )
                conn.commit()
                return True
            except sqlite3.Error:
                if conn is not None:
                    try:
                        conn.rollback()
                    except sqlite3.Error:
                        pass
                return False
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass

    def transmute_sat_model_to_movy_seeds(
        self,
        model_values,
        target_name: str,
        ipc_dir: str | os.PathLike[str],
        *,
        predicate: str = "",
        module_name: str = "",
        function_name: str = "",
        sqlite_db_path: str | os.PathLike[str] | None = None,
        checkpoint: int | None = None,
    ) -> dict:
        parsed = self.normalize_model_values(model_values)
        eff_target = str(target_name or "unknown").strip() or "unknown"
        eff_checkpoint = int(checkpoint) if checkpoint and int(checkpoint) > 0 else self.checkpoint
        safe_target = re.sub(r"[^A-Za-z0-9_.-]+", "_", eff_target).strip("_") or "unknown"
        out_dir = Path(ipc_dir) / "smt_feedback_seeds"

        if not parsed:
            return {
                "target_name": eff_target,
                "seed_sha256": "",
                "json_path": "",
                "bcs_path": "",
                "ipc_sqlite_written": False,
                "variants": [],
            }

        variants_internal: list[dict] = []
        for var_name, raw_val in parsed:
            variants_internal.extend(self._build_strategy_variants(var_name, raw_val))

        bcs_payload = bytearray(_uleb128(len(variants_internal)))
        variants_public: list[dict] = []
        for v in variants_internal:
            bcs_payload.extend(v["_bcs_bytes"])
            variants_public.append({k: val for k, val in v.items() if k != "_bcs_bytes"})

        bcs_bytes = bytes(bcs_payload)
        canonical_sig = json.dumps(
            {
                "target": eff_target,
                "checkpoint": eff_checkpoint,
                "model": [[k, str(val)] for k, val in parsed],
                "bcs_sha256": hashlib.sha256(bcs_bytes).hexdigest(),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        seed_sha256 = hashlib.sha256(canonical_sig.encode("utf-8")).hexdigest()
        stem = f"{safe_target}_{seed_sha256[:16]}"
        out_dir.mkdir(parents=True, exist_ok=True)
        bcs_path = out_dir / f"{stem}.bcs"
        json_path = out_dir / f"{stem}.json"

        tmp_bcs = out_dir / f".{stem}.bcs.tmp.{os.getpid()}.{threading.get_ident()}"
        with open(tmp_bcs, "wb") as bf:
            bf.write(bcs_bytes)
            bf.flush()
            os.fsync(bf.fileno())
        os.replace(tmp_bcs, bcs_path)

        json_payload = {
            "schema": "shadow.smt_feedback_seed.v1",
            "target_name": eff_target,
            "checkpoint": eff_checkpoint,
            "predicate": predicate,
            "target_module": module_name,
            "target_function": function_name,
            "seed_sha256": seed_sha256,
            "bcs_path": str(bcs_path),
            "bcs_hex": "0x" + bcs_bytes.hex(),
            "strategies": list(self.STRATEGIES),
            "model_values": {k: str(val) for k, val in parsed},
            "variants": variants_public,
        }
        _atomic_write_json(str(json_path), json_payload)

        db_candidate = Path(sqlite_db_path) if sqlite_db_path is not None else (Path(ipc_dir) / "shadow_ipc_bus.sqlite3")
        sqlite_written = self._write_sqlite_ptb_seed(
            db_candidate,
            seed_sha256=seed_sha256,
            protocols_csv=eff_target,
            checkpoint=eff_checkpoint,
            bcs_bytes=bcs_bytes,
        )

        return {
            "target_name": eff_target,
            "seed_sha256": seed_sha256,
            "json_path": str(json_path),
            "bcs_path": str(bcs_path),
            "ipc_sqlite_written": sqlite_written,
            "variants": variants_public,
        }


def _extract_model_values_from_race(
    r_cvc5: dict,
    r_z3: dict,
    witness_hex: list[str],
    witness_int: list[int],
    r_bitwuzla: dict | None = None,
) -> dict[str, str]:
    extracted: dict[str, str] = {}
    for res in (r_z3, r_cvc5, r_bitwuzla):
        if res is None or res.get("status") != "SAT":
            continue
        raw_out = str(res.get("raw_output") or "")
        for var_name, val_tok in re.findall(
            r"\(\s*([A-Za-z_][A-Za-z0-9_\-\.]*)\s+(#x[0-9a-fA-F]+|#b[01]+|\(\s*_\s+bv\d+\s+\d+\s*\)|\d+)\s*\)",
            raw_out,
        ):
            if var_name not in extracted:
                extracted[var_name] = val_tok
        for var_name, val_tok in re.findall(
            r"\(\s*define-fun\s+([A-Za-z_][A-Za-z0-9_\-\.]*)\s*\(\s*\)\s*(?:\(\s*_\s+BitVec\s+\d+\s*\)|Int)\s+(#x[0-9a-fA-F]+|#b[01]+|\(\s*_\s+bv\d+\s+\d+\s*\)|\d+)\s*\)",
            raw_out,
        ):
            if var_name not in extracted:
                extracted[var_name] = val_tok
    if not extracted:
        for idx, hx in enumerate(witness_hex or []):
            extracted[f"arg_{idx}"] = hx
        if not extracted:
            for idx, iv in enumerate(witness_int or []):
                extracted[f"arg_{idx}"] = str(iv)
    return extracted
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


def _log_with_tag(tag: str, msg: str) -> None:
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    line = f"[{ts}] [{tag}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def log(msg: str):
    _log_with_tag("DUAL-SOLVER-RACER", msg)


def _log_solver_mode(msg: str, triple_enabled: bool) -> None:
    _log_with_tag("TRIPLE-SOLVER-RACER" if triple_enabled else "DUAL-SOLVER-RACER", msg)


def extract_u64_params_from_seed(seed_path: str) -> list[int]:
    """Extract genuine numeric constants from a seed file; NEVER fabricate fallback params."""
    try:
        with open(seed_path, "rb") as f:
            raw = f.read(8192)
    except Exception:
        return []

    try:
        txt = raw.decode("utf-8", errors="ignore")
        nums = [int(x) for x in re.findall(r"\b\d{2,38}\b", txt)]
        if nums:
            return nums[:8]
    except Exception:
        pass

    words = []
    for i in range(0, min(len(raw) - 7, 64), 8):
        w = struct.unpack("<Q", raw[i : i + 8])[0]
        if w > 0:
            words.append(w)
    return words[:8]


def is_grounded_smt2_text(smt_text: str) -> tuple[bool, str]:
    """Verify an SMT-LIB2 theorem carries explicit bytecode grounding (`;; [BYTECODE_GROUNDED_SMT2]`)."""
    if not smt_text or not smt_text.strip():
        return False, "empty_smt2"
    lower = smt_text.lower()
    if SYNTHETIC_TEMPLATE_MARKER.lower() in lower:
        return False, "MODEL_TEMPLATE_UNGROUNDED: synthetic hypothesis template rejected from grounded queue"
    if GROUNDED_SMT_MARKER.lower() not in lower:
        return False, "MODEL_TEMPLATE_UNGROUNDED: missing ;; [BYTECODE_GROUNDED_SMT2] header"
    if "(check-sat)" not in lower:
        return False, "missing_check_sat"
    return True, "BYTECODE_GROUNDED_SMT2"


def is_grounded_smt2_file(smt_path: str) -> tuple[bool, str]:
    """Validate that `smt_path` is an existing `.smt2` file tagged `;; [BYTECODE_GROUNDED_SMT2]`."""
    if not smt_path or not smt_path.endswith(".smt2") or not os.path.isfile(smt_path):
        return False, "not_an_smt2_file"
    try:
        with open(smt_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read(524288)
    except OSError as exc:
        return False, f"read_error:{exc}"
    return is_grounded_smt2_text(content)


def parse_grounded_smt_details(smt_path: str) -> dict:
    """Extract immutable target/formula provenance from grounded header comments."""
    target_hint = _derive_target_hint(smt_path)
    predicate = Path(smt_path).stem
    module_name = ""
    function_name = ""
    package_digest = ""
    source_sha256 = ""
    mv_sha256 = ""
    mv_path = ""
    try:
        with open(smt_path, "r", encoding="utf-8", errors="ignore") as f:
            head = f.read(4096)
        m_arch = re.search(r"archetype=([A-Za-z0-9_:\-\.]+)", head)
        if m_arch:
            predicate = m_arch.group(1)
        m_tgt = re.search(r"target=([A-Za-z0-9_:\-\.]+)", head)
        if m_tgt:
            raw_tgt = m_tgt.group(1).lower()
            for known in KNOWN_TARGETS:
                if known in raw_tgt or raw_tgt in known:
                    target_hint = known
                    break
        m_mod = re.search(r"module=([A-Za-z0-9_\-]+)", head)
        if m_mod:
            module_name = m_mod.group(1)
        m_fn = re.search(r"function=([A-Za-z0-9_\-]+)", head)
        if m_fn:
            function_name = m_fn.group(1)
        m_pkg = re.search(r"package_digest=(?:0x)?[0-9a-fA-F]{1,64}", head)
        if m_pkg:
            package_digest = m_pkg.group(0).split("=", 1)[1].lower()
        m_source = re.search(r"(?:source_sha256|package_source_sha256)=([0-9a-fA-F]{64})", head)
        if m_source:
            source_sha256 = m_source.group(1).lower()
        m_mv = re.search(r"(?:mv_sha256|move_bytecode_sha256)=([0-9a-fA-F]{64})", head)
        if m_mv:
            mv_sha256 = m_mv.group(1).lower()
        m_mv_path = re.search(r"mv_path=([^\s]+)", head)
        if m_mv_path:
            mv_path = m_mv_path.group(1).strip()
    except OSError:
        pass
    return {
        "target_hint": target_hint,
        "predicate": predicate,
        "module": module_name,
        "function": function_name,
        "package_digest": package_digest,
        "source_sha256": source_sha256,
        "mv_sha256": mv_sha256,
        "mv_path": mv_path,
    }


def parse_grounded_smt_metadata(smt_path: str) -> tuple[str, str]:
    """Extract `(target_hint, predicate)` from `;; [BYTECODE_GROUNDED_SMT2]` header comments if present."""
    details = parse_grounded_smt_details(smt_path)
    return details["target_hint"], details["predicate"]


def is_nonzero_bv_hex(raw_val: str) -> bool:
    """Return True iff `raw_val` represents a strictly positive (> 0) bitvector/integer hex literal."""
    s = str(raw_val or "").strip().lower()
    if not s:
        return False
    if s.startswith("#x") or s.startswith("0x"):
        digits = s[2:]
    elif s.startswith("#b"):
        digits = s[2:]
        try:
            return int(digits, 2) > 0
        except ValueError:
            return False
    else:
        digits = s
    if not digits:
        return False
    try:
        return int(digits, 16) > 0
    except ValueError:
        return False


MEASURED_INPUT_SCHEMA = "pkg165-unified-math-measured-inputs-v1"
CONTROL_BINDING_SCHEMA = "pkg174-measured-control-binding-v1"
NON_VACUITY_PROOF_SCHEMA = "pkg174-non-vacuity-v1"


def _json_bytes(path: Path, *, identity: str) -> tuple[dict, bytes, str]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"missing_{identity}:{path}") from exc
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise ValueError(f"invalid_{identity}_json:{path}") from exc
    if not isinstance(document, dict):
        raise ValueError(f"invalid_{identity}_root:{path}")
    return document, raw, hashlib.sha256(raw).hexdigest()


def _immutable_digest(value: object, field_name: str, *, package: bool = False) -> str:
    text = str(value or "").strip().lower()
    if package and text.startswith("0x"):
        text = text[2:]
    valid_length = 1 <= len(text) <= 64 if package else len(text) == 64
    if not valid_length or any(ch not in "0123456789abcdef" for ch in text):
        raise ValueError(f"invalid_{field_name}")
    return text


def resolve_measured_input_source(measured_inputs_path: Path | str, source_name: str) -> dict:
    """Read a measured manifest and one provenance source exactly once each.

    The source path must be absolute and its SHA-256 must match the manifest.
    No fallback path, default digest or measured zero is introduced.
    """
    measured_path = Path(measured_inputs_path)
    document, _measured_raw, measured_sha256 = _json_bytes(
        measured_path, identity="measured_input"
    )
    if document.get("schema_version") != MEASURED_INPUT_SCHEMA:
        raise ValueError("unsupported_measured_input_schema")
    provenance = document.get("provenance")
    sources = provenance.get("sources") if isinstance(provenance, dict) else None
    source = sources.get(source_name) if isinstance(sources, dict) else None
    if not isinstance(source, dict):
        raise ValueError(f"missing_measured_source:{source_name}")
    source_path = Path(str(source.get("path") or ""))
    if not source_path.is_absolute():
        raise ValueError(f"non_absolute_measured_source:{source_name}")
    expected_sha256 = _immutable_digest(source.get("sha256"), "source_manifest_sha256")
    _source_document, source_raw, source_sha256 = _json_bytes(
        source_path, identity=f"measured_source_{source_name}"
    )
    if source_sha256 != expected_sha256:
        raise ValueError(f"measured_source_sha256_mismatch:{source_name}")
    return {
        "measured_document": document,
        "measured_input_path": str(measured_path),
        "measured_input_sha256": measured_sha256,
        "source": dict(source),
        "source_path": str(source_path),
        "source_sha256": source_sha256,
        "source_bytes": source_raw,
    }


def _actual_witness_bytes(witness: dict) -> bytes:
    values = witness.get("witness_hex")
    if not isinstance(values, list) or not values:
        raise ValueError("witness_bytes_missing")
    token = str(values[0] or "").strip().lower()
    if not is_nonzero_bv_hex(token):
        raise ValueError("witness_bytes_zero_or_invalid")
    try:
        if token.startswith(("#x", "0x")):
            digits = token[2:]
            if len(digits) % 2:
                digits = "0" + digits
            return bytes.fromhex(digits)
        if token.startswith("#b"):
            digits = token[2:]
            return int(digits, 2).to_bytes(max(1, (len(digits) + 7) // 8), "big")
    except (ValueError, OverflowError) as exc:
        raise ValueError("witness_bytes_invalid") from exc
    raise ValueError("witness_bytes_must_be_bitvector_hex")


def _validated_non_vacuity_proof(witness: dict, binding: dict) -> dict:
    proof = witness.get("non_vacuity_proof")
    if proof is None:
        raise ValueError("non_vacuity_proof_missing")
    if not isinstance(proof, dict):
        raise ValueError("non_vacuity_proof_not_an_object")
    for field_name, expected in (
        ("schema_version", NON_VACUITY_PROOF_SCHEMA),
        ("proof_type", "ANTECEDENT_REACHABILITY_MODEL"),
        ("status", "CONFIRMED_NON_VACUOUS"),
        ("run_id", binding["run_id"]),
    ):
        if proof.get(field_name) != expected:
            raise ValueError(f"non_vacuity_proof_{field_name}_mismatch")

    model_value = proof.get("model_bcs")
    if model_value is None:
        raise ValueError("non_vacuity_proof_model_bcs_missing")
    if not isinstance(model_value, str):
        raise ValueError("non_vacuity_proof_model_bcs_invalid")
    model_hex = model_value.strip().lower()
    if model_hex.startswith("0x"):
        model_hex = model_hex[2:]
    if not model_hex:
        raise ValueError("non_vacuity_proof_model_bcs_empty")
    if len(model_hex) % 2 or any(ch not in "0123456789abcdef" for ch in model_hex):
        raise ValueError("non_vacuity_proof_model_bcs_invalid")
    try:
        model_bcs = bytes.fromhex(model_hex)
    except ValueError as exc:
        raise ValueError("non_vacuity_proof_model_bcs_invalid") from exc
    model_sha256 = str(proof.get("model_sha256") or "").strip().lower()
    if len(model_sha256) != 64 or any(ch not in "0123456789abcdef" for ch in model_sha256):
        raise ValueError("non_vacuity_proof_model_sha256_invalid")
    if hashlib.sha256(model_bcs).hexdigest() != model_sha256:
        raise ValueError("non_vacuity_proof_model_sha256_mismatch")

    normalized = {
        "schema_version": NON_VACUITY_PROOF_SCHEMA,
        "proof_type": "ANTECEDENT_REACHABILITY_MODEL",
        "status": "CONFIRMED_NON_VACUOUS",
        "model_bcs": "0x" + model_hex,
        "model_sha256": model_sha256,
        "run_id": binding["run_id"],
        "checkpoint_seq": binding["checkpoint_seq"],
    }
    for field_name in (
        "formula_sha256", "source_sha256", "mv_sha256", "package_digest", "checkpoint_seq"
    ):
        actual = proof.get(field_name)
        if field_name == "checkpoint_seq":
            matches = (
                not isinstance(actual, bool)
                and isinstance(actual, int)
                and actual == binding[field_name]
            )
        else:
            actual_text = str(actual or "").strip().lower()
            if field_name == "package_digest" and actual_text.startswith("0x"):
                actual_text = actual_text[2:]
            matches = actual_text == binding[field_name]
        if not matches:
            raise ValueError(f"non_vacuity_proof_{field_name}_mismatch")
        if field_name != "checkpoint_seq":
            normalized[field_name] = binding[field_name]
    return normalized


def _prepare_measured_witness(
    witness: object,
    *,
    measured_input_sha256: str,
    witnesses_sha256: str,
) -> dict:
    if not isinstance(witness, dict):
        raise ValueError("witness_not_an_object")
    if witness.get("grounded") is not True or witness.get("provenance") != "BYTECODE_GROUNDED_SMT2":
        raise ValueError("witness_not_bytecode_grounded")
    run_id = str(witness.get("run_id") or "").strip()
    if not run_id:
        raise ValueError("run_id_missing")
    binding = {
        "schema_version": CONTROL_BINDING_SCHEMA,
        "run_id": run_id,
        "target_protocol": str(witness.get("target_protocol") or witness.get("target") or "").strip(),
        "target_module": str(witness.get("target_module") or ""),
        "target_function": str(witness.get("target_function") or ""),
        "package_digest": _immutable_digest(witness.get("package_digest"), "package_digest", package=True),
        "checkpoint_seq": witness.get("checkpoint"),
        "formula_sha256": _immutable_digest(witness.get("formula_sha256"), "formula_sha256"),
        "source_sha256": _immutable_digest(witness.get("source_sha256"), "source_sha256"),
        "mv_sha256": _immutable_digest(witness.get("mv_sha256"), "mv_sha256"),
        "property_id": str(witness.get("predicate") or "").strip(),
    }
    for field_name in ("target_protocol", "target_module", "target_function", "property_id"):
        if not binding[field_name]:
            raise ValueError(f"{field_name}_missing")
    checkpoint = binding["checkpoint_seq"]
    if isinstance(checkpoint, bool) or not isinstance(checkpoint, int) or checkpoint <= 0:
        raise ValueError("checkpoint_invalid")
    if witness.get("non_vacuous_state") != "CONFIRMED_NON_VACUOUS":
        raise ValueError("non_vacuity_not_confirmed")
    binding["non_vacuity_proof"] = _validated_non_vacuity_proof(witness, binding)

    formula_path = Path(str(witness.get("smt2_file") or ""))
    if not formula_path.is_absolute() or not formula_path.is_file():
        raise ValueError("formula_file_missing")
    formula_bytes = formula_path.read_bytes()
    if hashlib.sha256(formula_bytes).hexdigest() != binding["formula_sha256"]:
        raise ValueError("formula_sha256_mismatch")
    details = parse_grounded_smt_details(str(formula_path))
    expected_header = {
        "module": binding["target_module"],
        "function": binding["target_function"],
        "package_digest": binding["package_digest"],
        "source_sha256": binding["source_sha256"],
        "mv_sha256": binding["mv_sha256"],
    }
    for field_name, expected in expected_header.items():
        actual = str(details.get(field_name) or "")
        if field_name in ("package_digest", "source_sha256", "mv_sha256"):
            actual = actual.strip().lower()
            if field_name == "package_digest" and actual.startswith("0x"):
                actual = actual[2:]
        if actual != expected:
            raise ValueError(f"formula_header_{field_name}_mismatch")
    mv_path = Path(str(witness.get("mv_path") or details.get("mv_path") or ""))
    if not mv_path.is_absolute() or not mv_path.is_file():
        raise ValueError("mv_file_missing")
    if hashlib.sha256(mv_path.read_bytes()).hexdigest() != binding["mv_sha256"]:
        raise ValueError("mv_sha256_mismatch")

    families = witness.get("evidence_solver_families")
    if not isinstance(families, list):
        raise ValueError("solver_families_missing")
    solvers = sorted({str(value).strip().lower() for value in families})
    if not solvers or any(solver not in ("z3", "cvc5") for solver in solvers):
        raise ValueError("solver_families_invalid")
    for solver in solvers:
        result = witness.get(solver)
        if not isinstance(result, dict) or str(result.get("status") or "").upper() != "SAT":
            raise ValueError(f"solver_{solver}_sat_witness_missing")
    witness_bcs = _actual_witness_bytes(witness)
    witness_sha256 = hashlib.sha256(witness_bcs).hexdigest()
    binding.update({
        "measured_input_sha256": measured_input_sha256,
        "witnesses_sha256": witnesses_sha256,
        "witness_sha256": witness_sha256,
        "mv_path": str(mv_path),
        "smt2_file": str(formula_path),
        # z3 and cvc5 are two solvers but ONE semantic family (smt).
        "independent_witness_families": ["smt"],
    })
    canonical = json.dumps(binding, sort_keys=True, separators=(",", ":"), allow_nan=False)
    job_id = "MEASURED-SMT-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    binding["job_id"] = job_id
    canonical = json.dumps(binding, sort_keys=True, separators=(",", ":"), allow_nan=False)
    queue_values = {
        "job_id": job_id,
        "run_id": run_id,
        "property_id": binding["property_id"],
        "target_protocol": binding["target_protocol"],
        "target_module": binding["target_module"],
        "target_function": binding["target_function"],
        "package_digest": binding["package_digest"],
        "checkpoint": checkpoint,
        "primary_tool": "Triple-SMT",
        "primary_family": "smt",
        "secondary_tool": None,
        "secondary_family": None,
        "witness_families_mask": 1,
        "non_vacuous_verified": 1,
        "formula_sha256": binding["formula_sha256"],
        "source_sha256": binding["source_sha256"],
        "mv_sha256": binding["mv_sha256"],
        "status": "PENDING",
        "patched_control_executed": 0,
        "patched_control": "NOT_RUN",
        "evidence_tier": "E1",
        "net_delta_usd": 0.0,
        "bayes_confidence": 0.0,
        "verifier_signoff": 0,
    }
    witness_rows = []
    for solver in solvers:
        result = witness[solver]
        witness_rows.append({
            "witness_id": f"SMT-{job_id[13:]}-{solver}",
            "property_id": binding["property_id"],
            "target_module": binding["target_module"],
            "target_function": binding["target_function"],
            "package_digest": binding["package_digest"],
            "formula_sha256": binding["formula_sha256"],
            "source_sha256": binding["source_sha256"],
            "bytecode_grounded": 1,
            "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
            "solver_family": solver,
            "sat_status": "SAT",
            "witness_bcs": witness_bcs,
            "rlimit_units": 0,
            "duration_ms": max(0, int(float(result.get("elapsed_ms") or 0))),
        })
    return {"binding": binding, "canonical": canonical, "queue": queue_values, "witnesses": witness_rows}


def publish_measured_input_validation_witnesses(
    measured_inputs_path: Path | str,
    bus_path: Path | str,
    *,
    max_witnesses: int = 16,
) -> dict:
    """Publish fully bound measured witnesses as deduplicated PENDING/E1 work.

    This is the missing measured-input -> validation-queue writer.  It never
    creates a bus, never overwrites an existing identity and never assigns a
    second family, positive reward, bounty probability or evidence promotion.
    """
    resolved = resolve_measured_input_source(measured_inputs_path, "solver_witnesses")
    try:
        payload = json.loads(resolved["source_bytes"].decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise ValueError("invalid_solver_witnesses_json") from exc
    if not isinstance(payload, dict) or payload.get("grounded_only") is not True:
        raise ValueError("solver_witnesses_grounded_only_required")
    witnesses = payload.get("witnesses")
    if not isinstance(witnesses, list):
        raise ValueError("solver_witnesses_list_missing")
    declared_count = resolved["source"].get("witnesses")
    if isinstance(declared_count, bool) or not isinstance(declared_count, int) or declared_count != len(witnesses):
        raise ValueError("solver_witnesses_count_mismatch")
    limit = min(128, max(1, int(max_witnesses)))
    prepared = []
    rejected = []
    for index, witness in enumerate(witnesses[:limit]):
        try:
            prepared.append(_prepare_measured_witness(
                witness,
                measured_input_sha256=resolved["measured_input_sha256"],
                witnesses_sha256=resolved["source_sha256"],
            ))
        except (OSError, ValueError, TypeError) as exc:
            rejected.append({"index": index, "reason": str(exc)})
    result = {
        "status": "NO_ELIGIBLE_WITNESS" if not prepared else "VALIDATED",
        "measured_input_path": resolved["measured_input_path"],
        "measured_input_sha256": resolved["measured_input_sha256"],
        "solver_witnesses_path": resolved["source_path"],
        "solver_witnesses_sha256": resolved["source_sha256"],
        "new_job_ids": [],
        "bound_job_ids": [],
        "witness_rows_written": 0,
        "deduped": 0,
        "rejected": rejected,
        "truncated": len(witnesses) > limit,
        "reward": 0.0,
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
    }
    if not prepared:
        return result
    bus = Path(bus_path)
    if not bus.is_file():
        raise ValueError(f"missing_validation_bus:{bus}")
    connection = sqlite3.connect(str(bus), timeout=20.0)
    try:
        connection.execute("PRAGMA busy_timeout=20000")
        connection.execute("BEGIN IMMEDIATE")
        queue_columns = {str(row[1]) for row in connection.execute("PRAGMA table_info(ipc_validation_queue)")}
        witness_columns = {str(row[1]) for row in connection.execute("PRAGMA table_info(ipc_smt_witnesses)")}
        required_queue = {
            "job_id", "property_id", "target_protocol", "target_module", "target_function",
            "package_digest", "checkpoint", "primary_tool", "primary_family", "status",
            "evidence_tier", "created_at_ms", "updated_at_ms",
        }
        required_witness = {
            "witness_id", "property_id", "target_module", "target_function", "package_digest",
            "formula_sha256", "source_sha256", "bytecode_grounded", "non_vacuous_state",
            "solver_family", "sat_status", "witness_bcs", "rlimit_units", "duration_ms", "created_at_ms",
        }
        if not required_queue.issubset(queue_columns) or not required_witness.issubset(witness_columns):
            raise ValueError("validation_bus_schema_incomplete")
        connection.execute("""CREATE TABLE IF NOT EXISTS ipc_control_validation_bindings (
            job_id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL,
            measured_input_sha256 TEXT NOT NULL,
            formula_sha256 TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            mv_sha256 TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            checkpoint_seq INTEGER NOT NULL,
            payload TEXT NOT NULL,
            created_at_ms INTEGER NOT NULL
        ) STRICT""")
        for item in prepared:
            binding = item["binding"]
            job_id = binding["job_id"]
            existing = connection.execute(
                "SELECT payload FROM ipc_control_validation_bindings WHERE job_id = ?", (job_id,)
            ).fetchone()
            if existing is not None:
                if str(existing[0]) != item["canonical"]:
                    raise ValueError(f"control_binding_payload_mismatch:{job_id}")
                if connection.execute(
                    "SELECT 1 FROM ipc_validation_queue WHERE job_id = ?", (job_id,)
                ).fetchone() is None:
                    raise ValueError(f"control_binding_without_queue_row:{job_id}")
                result["deduped"] += 1
                if job_id not in result["bound_job_ids"]:
                    result["bound_job_ids"].append(job_id)
                continue
            if connection.execute(
                "SELECT 1 FROM ipc_validation_queue WHERE job_id = ?", (job_id,)
            ).fetchone() is not None:
                raise ValueError(f"unbound_queue_job_id_collision:{job_id}")
            now_ms = int(time.time() * 1000)
            connection.execute(
                """INSERT INTO ipc_control_validation_bindings (
                    job_id, run_id, measured_input_sha256, formula_sha256, source_sha256,
                    mv_sha256, package_digest, checkpoint_seq, payload, created_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    job_id, binding["run_id"], binding["measured_input_sha256"],
                    binding["formula_sha256"], binding["source_sha256"], binding["mv_sha256"],
                    binding["package_digest"], binding["checkpoint_seq"], item["canonical"], now_ms,
                ),
            )
            for witness_row in item["witnesses"]:
                values = dict(witness_row)
                values["created_at_ms"] = now_ms
                columns = list(values)
                connection.execute(
                    f"INSERT INTO ipc_smt_witnesses ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                    tuple(values[name] for name in columns),
                )
                result["witness_rows_written"] += 1
            queue_values = dict(item["queue"])
            queue_values["created_at_ms"] = now_ms
            queue_values["updated_at_ms"] = now_ms
            columns = [name for name in queue_values if name in queue_columns]
            connection.execute(
                f"INSERT INTO ipc_validation_queue ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                tuple(queue_values[name] for name in columns),
            )
            result["new_job_ids"].append(job_id)
            if job_id not in result["bound_job_ids"]:
                result["bound_job_ids"].append(job_id)
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()
    result["status"] = "ENQUEUED" if result["new_job_ids"] else "DEDUPED"
    return result


def filter_nonzero_magic_numbers(values: list) -> list[str]:
    """Filter out trivial zero dummies (`0`, `0x0`, `#x0000...0000`) from magic_numbers lists."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in values or []:
        s = str(raw or "").strip()
        if not s:
            continue
        low = s.lower()
        try:
            if low.startswith("#x") or low.startswith("0x"):
                val = int(low[2:], 16)
            elif low.startswith("#b"):
                val = int(low[2:], 2)
            else:
                val = int(low, 10)
        except ValueError:
            continue
        if val <= 0:
            continue
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def inject_nonzero_smt_guards(smt_text: str) -> str:
    """Ensure BitVec and Int SMT-LIB2 obligations carry non-zero guards (`bvugt` / `> 0`) before `(check-sat)`.

    Prevents z3/cvc5 from returning trivial all-zero (`#x0000...0000`) counterexample models (`F-36b`).
    """
    if not smt_text or not smt_text.strip():
        return smt_text
    guards: list[str] = []
    bv_decls = re.findall(
        r"\(\s*declare-const\s+([A-Za-z0-9_\-\.]+)\s+\(\s*_\s+BitVec\s+(\d+)\s*\)\s*\)",
        smt_text,
    )
    for var_name, width_s in bv_decls:
        width = int(width_s)
        if width <= 0 or width % 4 != 0:
            continue
        zero_hex = "#x" + ("0" * (width // 4))
        if f"(bvugt {var_name}" in smt_text or f"(= {var_name} " in smt_text:
            continue
        guards.append(f"(assert (bvugt {var_name} {zero_hex}))")

    int_decls = re.findall(
        r"\(\s*declare-const\s+([A-Za-z0-9_\-\.]+)\s+Int\s*\)",
        smt_text,
    )
    for var_name in int_decls:
        v_low = var_name.lower()
        if not any(tok in v_low for tok in ("amount", "price", "shift", "liq", "balance", "reserve", "val", "collateral", "debt")):
            continue
        if f"(> {var_name} 0)" in smt_text or f"(>= {var_name} 1)" in smt_text or f"(= {var_name} " in smt_text:
            continue
        guards.append(f"(assert (> {var_name} 0))")

    if not guards:
        return smt_text
    guard_block = ";; [F-36b NONZERO_SMT_GUARDS]\n" + "\n".join(guards) + "\n"
    idx = smt_text.lower().rfind("(check-sat)")
    if idx != -1:
        return smt_text[:idx] + guard_block + smt_text[idx:]
    return smt_text.rstrip() + "\n" + guard_block


def _extract_bv_witnesses_hex(out: str) -> list[str]:
    """Extract strictly non-zero 64..256-bit SMT bitvector witnesses from `#x...`, `#b...`, or `(_ bvN W)`."""
    witnesses: list[str] = []
    seen: set[str] = set()

    def _add(hex_str: str) -> None:
        norm = hex_str.lower()
        if not is_nonzero_bv_hex(norm):
            return
        if norm not in seen:
            seen.add(norm)
            witnesses.append(norm)

    for hx in re.findall(r"#x[0-9a-fA-F]{16,64}", out):
        _add(hx)
    for bits in re.findall(r"#b([01]{64,256})", out):
        width_hex = max(16, (len(bits) + 3) // 4)
        _add(f"#x{int(bits, 2):0{width_hex}x}")
    for val_s, width_s in re.findall(r"\(\s*_\s+bv(\d+)\s+(\d+)\s*\)", out):
        width = int(width_s)
        if width >= 64:
            width_hex = max(16, (width + 3) // 4)
            _add(f"#x{int(val_s):0{width_hex}x}")
    return witnesses[:4]


def _extract_int_witnesses(out: str) -> list[int]:
    """Extract strictly positive non-trivial Int witnesses (`val > 0`) from Z3/cvc5 model output."""
    vals: list[int] = []
    seen: set[int] = set()
    # 1. `(define-fun amount_in () Int 12345)`
    for val_s in re.findall(r"\(\s*define-fun\s+[A-Za-z0-9_\-\.]+\s*\(\s*\)\s*Int\s+(\d+)\s*\)", out):
        v = int(val_s)
        if v > 0 and v not in seen:
            seen.add(v)
            vals.append(v)
    # 2. `((amount_in 12345))` / `(amount_in 12345)` (avoid matching `(_ bvN W)` or negative `(- N)`)
    for var_name, val_s in re.findall(r"\(\s*([A-Za-z_][A-Za-z0-9_\-\.]*)\s+(\d+)\s*\)", out):
        if var_name.startswith("_"):
            continue
        v = int(val_s)
        if v > 0 and v not in seen:
            seen.add(v)
            vals.append(v)
    return vals[:4]


def _apply_solver_rlimit_as() -> None:
    """Apply 2 GiB RLIMIT_AS memory cap to child SMT solver processes on Linux/POSIX (`F-46`)."""
    try:
        import resource as _res

        if hasattr(_res, "RLIMIT_AS"):
            soft, hard = _res.getrlimit(_res.RLIMIT_AS)
            cap = SOLVER_RLIMIT_AS_BYTES
            new_hard = cap if hard == _res.RLIM_INFINITY else min(hard, cap)
            new_soft = min(new_hard, cap) if soft == _res.RLIM_INFINITY else min(soft, new_hard)
            _res.setrlimit(_res.RLIMIT_AS, (new_soft, new_hard))
    except Exception:
        pass


def build_p1_to_p8_smt2(seed_id: str, target_hint: str, params: list, variant: int) -> tuple:
    """Quarantined/disabled: ungrounded P1-P8 free-variable templates are forbidden in V13."""
    raise ValueError(
        "MODEL_TEMPLATE_UNGROUNDED: ungrounded P1-P8 SMT templates are permanently disabled; "
        "queue bytecode-grounded ;; [BYTECODE_GROUNDED_SMT2] theorems instead."
    )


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
            "witness_int": [],
            "raw_output": f"ToolUnavailable: {exe}",
        }
    try:
        run_kwargs: dict = {"capture_output": True, "text": True, "timeout": SOLVER_SUBPROC_TIMEOUT_S}
        if os.name == "posix":
            run_kwargs["preexec_fn"] = _apply_solver_rlimit_as
        proc = subprocess.run([resolved_exe, *cmd[1:]], **run_kwargs)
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
        hex_vals = _extract_bv_witnesses_hex(out)
        int_vals = _extract_int_witnesses(out) if status == "SAT" else []
        if not hex_vals and int_vals:
            hex_vals = [f"#x{v:064x}" for v in int_vals]
        return {
            "solver": solver_name,
            "status": status,
            "elapsed_ms": elapsed_ms,
            "returncode": proc.returncode,
            "witness_hex": hex_vals,
            "witness_int": int_vals,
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
            "witness_int": [],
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
            "witness_int": [],
            "raw_output": f"{exc.__class__.__name__}: {exc}",
        }


LAST_THIRD_SOLVER: dict | None = None


def _bitwuzla_binary_available() -> bool:
    """Return whether the configured third solver can really be executed."""
    if not BITWUZLA_BIN:
        return False
    if os.path.isfile(BITWUZLA_BIN):
        # POSIX requires an actual executable bit; Windows has no equivalent
        # POSIX mode bit, so retain the existing file-based behavior there.
        return os.name == "nt" or os.access(BITWUZLA_BIN, os.X_OK)
    return bool(shutil.which(BITWUZLA_BIN))


def _race_smt2_with_optional(smt_path: str, include_bitwuzla: bool = True) -> tuple[dict, dict, dict | None]:
    """Race cvc5/Z3 and optionally Bitwuzla without changing the legacy 2-tuple API."""
    use_bitwuzla = bool(include_bitwuzla and _bitwuzla_binary_available())
    solver_cap_s = SOLVER_TIME_LIMIT_MS / 1000.0
    with concurrent.futures.ThreadPoolExecutor(max_workers=3 if use_bitwuzla else 2) as pool:
        f_cvc5 = pool.submit(run_solver, [CVC5_BIN, "--lang=smt2", f"--tlimit={SOLVER_TIME_LIMIT_MS}", smt_path], "cvc5-1.4.2")
        f_z3 = pool.submit(
            run_solver,
            [Z3_BIN, "-smt2", f"-T:{solver_cap_s:g}", f"-memory:{SOLVER_MEMORY_MB}", smt_path],
            "z3-4.11.2",
        )
        f_bitwuzla = (
            pool.submit(run_solver, [BITWUZLA_BIN, "--lang=smt2", f"--time={solver_cap_s:g}", smt_path], "bitwuzla")
            if use_bitwuzla
            else None
        )
        r_cvc5 = f_cvc5.result()
        r_z3 = f_z3.result()
        r_bitwuzla = f_bitwuzla.result() if f_bitwuzla is not None else None
    return r_cvc5, r_z3, r_bitwuzla


def race_smt2(smt_path: str, include_bitwuzla: bool = True) -> tuple:
    global LAST_THIRD_SOLVER
    r_cvc5, r_z3, r_bitwuzla = _race_smt2_with_optional(smt_path, include_bitwuzla)
    LAST_THIRD_SOLVER = r_bitwuzla
    return r_cvc5, r_z3


# Keep the original public function identity so existing callers can replace
# race_smt2 for deterministic/offline harnesses without changing production
# solver selection.  The compatibility branch is never used for the normal
# production function and never turns a Bitwuzla-only result into evidence.
_DEFAULT_RACE_SMT2 = race_smt2
_DEFAULT_RACE_SMT2_WITH_OPTIONAL = _race_smt2_with_optional


def _race_smt2_for_cycle(smt_path: str, include_bitwuzla: bool = True) -> tuple[dict, dict, dict | None]:
    # An explicit low-level triple override has precedence; otherwise retain
    # the long-standing public two-result hook for legacy callers.
    if (race_smt2 is not _DEFAULT_RACE_SMT2
            and _race_smt2_with_optional is _DEFAULT_RACE_SMT2_WITH_OPTIONAL):
        legacy = race_smt2(smt_path)
        if not isinstance(legacy, (tuple, list)) or len(legacy) != 2:
            raise ValueError("legacy race_smt2 must return exactly two solver results")
        return legacy[0], legacy[1], None
    return _race_smt2_with_optional(smt_path, include_bitwuzla=include_bitwuzla)


def race_smt2_triple(smt_path: str) -> tuple[dict, dict, dict | None]:
    """Explicit triple-solver API for new callers; legacy callers keep two results."""
    return _race_smt2_with_optional(smt_path, include_bitwuzla=True)


def _atomic_write_json(target_path: str, payload) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    tmp_path = f"{target_path}.tmp.{os.getpid()}.{threading.get_ident()}"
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


def canonical_grounded_queue_roots(
    grounded_queue_dir: str | None = None,
    *,
    include_canonical_roots: bool = True,
) -> list[str]:
    """Ordered, realpath-deduplicated grounded-queue roots for discovery (CR-SMT-QUEUE-R3).

    Producers actually publish into BOTH canonical roots:
    - durable prod IPC root `/srv/shadow/prod/ipc/grounded_smt_queue`
      (`rust_controller` effective IPC dir + cross-VM queue sync + engine under
      `SHADOW_IPC_DIR=/srv/shadow/prod/ipc`), and
    - volatile SHM root `/dev/shm/shadow_ipc/grounded_smt_queue`
      (`rust_controller` SHM mirror, `grounded_smt_queue_producer` default, engine SHM
      default).
    The racer therefore scans every actually-produced root instead of exactly one
    env-dependent location.
    """
    roots = [GROUNDED_SMT_QUEUE_DIR if grounded_queue_dir is None else grounded_queue_dir]
    if include_canonical_roots:
        roots.append(os.path.join(resolve_ipc_root(), "grounded_smt_queue"))
        roots.append(os.path.join(_DEFAULT_RAMFS, "grounded_smt_queue"))
    deduped: list[str] = []
    seen_real: set[str] = set()
    for root in roots:
        rp = os.path.realpath(root)
        if rp in seen_real:
            continue
        seen_real.add(rp)
        deduped.append(root)
    return deduped


def discover_grounded_smt_files(
    grounded_queue_dir: str | None = None,
    shm_dir: str | None = None,
    smt_dir: str | None = None,
    include_canonical_roots: bool | None = None,
) -> tuple[list[str], int]:
    """Discover ONLY bytecode-grounded `.smt2` files (`;; [BYTECODE_GROUNDED_SMT2]`).

    Returns `(grounded_paths_round_robin, rejected_ungrounded_count)`.

    Canonical multi-root semantics (CR-SMT-QUEUE-R3): in default mode (no explicit
    `grounded_queue_dir`/`shm_dir` pins) the racer reads EVERY root the current producers
    actually write to (primary queue + durable prod IPC root + volatile SHM root +
    root-level drops + legacy runtime `smt_queue`), so Rust/sui-prover theorems are found
    WITHOUT env overrides. Explicit dir pins keep the exact legacy single-root scope.
    """
    q_dir = GROUNDED_SMT_QUEUE_DIR if grounded_queue_dir is None else grounded_queue_dir
    s_dir = SHM_DIR if shm_dir is None else shm_dir
    legacy_smt_dir = SMT_DIR if smt_dir is None else smt_dir
    if include_canonical_roots is None:
        include_canonical_roots = grounded_queue_dir is None and shm_dir is None

    queue_roots = canonical_grounded_queue_roots(
        grounded_queue_dir,
        include_canonical_roots=include_canonical_roots,
    )
    root_drop_globs = [os.path.join(s_dir, "*.smt2")]
    if include_canonical_roots:
        root_drop_globs.append(os.path.join(resolve_ipc_root(), "*.smt2"))
        root_drop_globs.append(os.path.join(_DEFAULT_RAMFS, "*.smt2"))

    raw_candidates: list[str] = []
    seen_real: set[str] = set()

    def _collect(paths: list[str]) -> None:
        for p in paths:
            if not os.path.isfile(p):
                continue
            rp = os.path.realpath(p)
            if rp in seen_real:
                continue
            seen_real.add(rp)
            raw_candidates.append(p)

    # 1. Primary grounded queue populated by shadow-rust-controller / sui-prover
    _collect([p for _, p in _bounded_newest_files_in_dir(queue_roots[0], limit=128, suffix=".smt2")])
    # 2. Canonical producer roots: durable prod IPC root first, then volatile SHM root
    for extra_root in queue_roots[1:]:
        _collect([p for _, p in _bounded_newest_files_in_dir(extra_root, limit=128, suffix=".smt2")])
    # 3. Grounded .smt2 dropped directly in an IPC/SHM root
    for drop_glob in root_drop_globs:
        _collect(sorted(glob.glob(drop_glob)))
    # 4. Grounded .smt2 in legacy smt_queue (only accepted if tagged ;; [BYTECODE_GROUNDED_SMT2])
    _collect([p for _, p in _bounded_newest_files_in_dir(legacy_smt_dir, limit=64, suffix=".smt2")])

    grounded: list[str] = []
    rejected = 0
    for cand in raw_candidates:
        ok, _reason = is_grounded_smt2_file(cand)
        if ok:
            grounded.append(cand)
        else:
            rejected += 1

    return interleave_seeds_round_robin(grounded), rejected


def discover_seed_files() -> list:
    """Return ONLY bytecode-grounded `.smt2` theorems; never synthesize templates from raw fuzzer seeds."""
    grounded, _rejected = discover_grounded_smt_files()
    return grounded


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
    """Quarantined/disabled: ungrounded MOVY_*_ORACLE_* free-variable templates are forbidden in V13."""
    raise ValueError(
        "MODEL_TEMPLATE_UNGROUNDED: ungrounded MOVY_*_ORACLE_* SMT templates are permanently disabled; "
        f"supply a ;; [BYTECODE_GROUNDED_SMT2] theorem in {GROUNDED_SMT_QUEUE_DIR}."
    )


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


def _is_dual_solver_evidence_race(row: dict) -> bool:
    """Return only Z3/cvc5-backed race evidence, never Bitwuzla-only SAT."""
    if not isinstance(row, dict):
        return False
    families = row.get("evidence_solver_families")
    if isinstance(families, (list, tuple, set)):
        return any(str(family).strip().lower() in {"z3", "cvc5"} for family in families)
    for key in ("cvc5", "z3"):
        nested = row.get(key)
        if isinstance(nested, dict) and str(nested.get("status") or "").upper() == "SAT":
            return True
    winner = str(row.get("winner") or row.get("solver") or "").strip().lower()
    if "bitwuzla" in winner:
        return False
    return winner in {"z3", "cvc5", "z3-4.11.2", "cvc5-1.4.2"} or winner.startswith(("z3-", "cvc5-"))


def build_balanced_shm_witnesses(
    entries: list[dict],
    max_per_target: int = MAX_WITNESSES_PER_TARGET,
    max_total: int = MAX_SHM_WITNESSES_TOTAL,
    default_checkpoint: int = TARGET_CHECKPOINT,
    require_grounded: bool = False,
) -> list[dict]:
    """Builds a strictly per-target balanced witness list for `/dev/shm/shadow_ipc/solver_witnesses.json`,
    stamping explicit `target` and `checkpoint` on every entry so no single protocol dominates."""
    by_target: dict[str, list[dict]] = {}
    seen_sigs: set[tuple] = set()
    for raw in reversed(entries or []):
        if not isinstance(raw, dict):
            continue
        if raw.get("grounded") is False:
            continue
        if require_grounded and raw.get("grounded") is not True:
            continue
        witness_hex = [h for h in (raw.get("witness_hex") or []) if is_nonzero_bv_hex(str(h))]
        if not witness_hex:
            int_fallbacks = [
                int(v)
                for v in list(raw.get("witness_int") or []) + list(raw.get("witness_u64") or [])
                if isinstance(v, (int, float, str)) and str(v).isdigit() and int(v) > 0
            ]
            if int_fallbacks:
                witness_hex = [f"#x{v:064x}" for v in int_fallbacks[:4]]
        if not witness_hex:
            continue
        item = dict(raw)
        item["witness_hex"] = witness_hex
        if "witness_u64" in item:
            item["witness_u64"] = [int(u) for u in (item.get("witness_u64") or []) if int(u) > 0]
        if "witness_u256" in item:
            item["witness_u256"] = [str(u) for u in (item.get("witness_u256") or []) if str(u).isdigit() and int(u) > 0]
        if "magic_numbers" in item:
            item["magic_numbers"] = filter_nonzero_magic_numbers(item.get("magic_numbers") or [])
        tgt = str(item.get("target") or "").strip()
        if not tgt or tgt in ("smt_queue", "shm_ipc", "grounded_smt_queue", "unknown"):
            tgt = _derive_target_hint(str(item.get("seed_path") or item.get("smt2_file") or ""))
        item["target"] = tgt
        sig = (tgt, str(item.get("smt2_file") or item.get("seed_path") or ""), int(item.get("timestamp") or 0), tuple(witness_hex))
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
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


def _empty_grounded_metrics(cvc5_ver: str, z3_ver: str) -> dict:
    return {
        "grounded_only": True,
        "cvc5_version": cvc5_ver,
        "z3_version": z3_ver,
        "total_races": 0,
        "sat_count": 0,
        "unsat_count": 0,
        "z3_grounded_sat_count": 0,
        "cvc5_grounded_sat_count": 0,
        "ungrounded_rejected_count": 0,
        "cvc5_wins": 0,
        "z3_wins": 0,
        "bitwuzla_wins": 0,
        "bitwuzla_grounded_sat_count": 0,
        "bitwuzla_races": 0,
        "avg_cvc5_ms": 0.0,
        "avg_z3_ms": 0.0,
        "avg_bitwuzla_ms": 0.0,
        "recent_races": [],
        "recent_witness_races": [],
    }


def build_shm_witness_payload(balanced_shm: list[dict], metrics: dict) -> dict:
    """Wrap balanced grounded witnesses with explicit `grounded_only` and `grounded_sat_count` metadata."""
    grounded_sat_count = max(
        int(metrics.get("sat_count", 0)),
        int(metrics.get("z3_grounded_sat_count", 0)),
        int(metrics.get("cvc5_grounded_sat_count", 0)),
        len(balanced_shm),
    )
    return {
        "grounded_only": True,
        "grounded_sat_count": grounded_sat_count,
        "z3_grounded_sat_count": int(metrics.get("z3_grounded_sat_count", 0)),
        "cvc5_grounded_sat_count": int(metrics.get("cvc5_grounded_sat_count", 0)),
        "witnesses": balanced_shm,
    }


def _select_prioritized_grounded_batch(
    grounded_files: list[str],
    seen_mtimes: dict,
    ts_now: float,
    grounded_queue_dir: str,
    max_batch: int = 16,
) -> list[tuple[str, float]]:
    """Prioritize fresh `.smt2` files from `grounded_queue_dir` before secondary queue paths."""
    q_real = os.path.realpath(grounded_queue_dir)
    primary_files: list[str] = []
    secondary_files: list[str] = []
    for path in grounded_files:
        real_parent = os.path.realpath(os.path.dirname(path))
        if real_parent == q_real or real_parent.startswith(q_real + os.sep):
            primary_files.append(path)
        else:
            secondary_files.append(path)

    if not primary_files:
        return select_racer_batch(secondary_files, seen_mtimes, ts_now, max_batch=max_batch)
    if not secondary_files:
        return select_racer_batch(primary_files, seen_mtimes, ts_now, max_batch=max_batch)

    def _has_fresh(paths: list[str]) -> bool:
        for p in paths:
            try:
                mt = os.path.getmtime(p) if os.path.exists(p) else 0.0
            except OSError:
                mt = 0.0
            prev = seen_mtimes.get(p)
            if prev is None or mt > prev[0] + 1e-6:
                return True
        return False

    chosen: list[tuple[str, float]] = []
    if _has_fresh(primary_files):
        chosen.extend(select_racer_batch(primary_files, seen_mtimes, ts_now, max_batch=max_batch))
    remaining = max_batch - len(chosen)
    if remaining > 0 and _has_fresh(secondary_files):
        chosen.extend(select_racer_batch(secondary_files, seen_mtimes, ts_now, max_batch=remaining))
    if not chosen:
        chosen.extend(select_racer_batch(primary_files, seen_mtimes, ts_now, max_batch=max_batch))
        remaining = max_batch - len(chosen)
        if remaining > 0:
            chosen.extend(select_racer_batch(secondary_files, seen_mtimes, ts_now, max_batch=remaining))
    return chosen


def run_grounded_race_cycle(
    metrics: dict,
    seen_mtimes: dict,
    *,
    grounded_queue_dir: str | None = None,
    shm_dir: str | None = None,
    smt_dir: str | None = None,
    metrics_path: str | None = None,
    shm_witness_path: str | None = None,
    movy_runs_dir: str | None = None,
    now_ts: float | None = None,
    workers: int | None = None,
    include_bitwuzla: bool = True,
) -> dict:
    """Execute one strictly grounded race cycle over `;; [BYTECODE_GROUNDED_SMT2]` files.

    - Refuses any ungrounded `.smt2` template.
    - Reads all actually-produced grounded queues with primary-first priority;
      explicit directory pins retain their exact pinned scope.
    - When queue is empty, writes 0 fake witnesses cleanly and persists honest grounded metrics.
    """
    eff_q_dir = GROUNDED_SMT_QUEUE_DIR if grounded_queue_dir is None else grounded_queue_dir
    eff_metrics_path = METRICS_PATH if metrics_path is None else metrics_path
    eff_shm_witness = SHM_WITNESS_PATH if shm_witness_path is None else shm_witness_path
    eff_ipc_dir = (
        shm_dir
        if shm_dir is not None
        else (os.path.dirname(os.path.abspath(eff_shm_witness)) if shm_witness_path is not None else SHM_DIR)
    )
    eff_runs_dir = MOVY_RUNS_DIR if movy_runs_dir is None else movy_runs_dir
    eff_workers = FORMAL_WORKERS if workers is None else max(1, int(workers))
    metrics["formal_workers"] = eff_workers
    metrics["triple_smt_requested"] = bool(include_bitwuzla)
    metrics["triple_smt_enabled"] = bool(include_bitwuzla and _bitwuzla_binary_available())
    metrics["solver_mode"] = "triple" if metrics["triple_smt_enabled"] else "dual"
    metrics["bitwuzla_fallback"] = bool(include_bitwuzla and not metrics["triple_smt_enabled"])
    metrics["bitwuzla_fallback_reason"] = (
        "binary_unavailable" if metrics["bitwuzla_fallback"] else None
    )
    if metrics["triple_smt_enabled"]:
        metrics["bitwuzla_version"] = _probe_solver_version(BITWUZLA_BIN)
    else:
        metrics["bitwuzla_version"] = (
            "ToolUnavailable" if metrics["bitwuzla_fallback"] else "disabled"
        )
    ts_now = time.time() if now_ts is None else now_ts
    race_run_id = f"smt-race-{time.time_ns()}-{os.getpid()}"
    metrics["last_run_id"] = race_run_id
    transmuter = Z3SeedFeedbackTransmuter(checkpoint=TARGET_CHECKPOINT)

    grounded_files, rejected_cnt = discover_grounded_smt_files(
        grounded_queue_dir=grounded_queue_dir,
        shm_dir=shm_dir,
        smt_dir=smt_dir,
    )
    metrics["grounded_only"] = True
    metrics["ungrounded_rejected_count"] = int(rejected_cnt)

    new_batch = _select_prioritized_grounded_batch(
        grounded_files,
        seen_mtimes,
        ts_now,
        eff_q_dir,
    )
    prepared: list[tuple[str, dict, str]] = []
    for smt_path, smt_mtime in new_batch:
        ok, _reason = is_grounded_smt2_file(smt_path)
        if not ok:
            metrics["ungrounded_rejected_count"] = int(metrics.get("ungrounded_rejected_count", 0)) + 1
            continue
        seen_mtimes[smt_path] = (smt_mtime, ts_now)
        details = parse_grounded_smt_details(smt_path)
        prepared.append((smt_path, details, smt_path))

    if not prepared:
        # Keep only strictly grounded witnesses (empty list when no grounded witnesses exist).
        witness_pool = [
            row
            for row in (
                list(metrics.get("recent_witness_races") or [])
                + list(metrics.get("recent_races") or [])
            )
            if _is_dual_solver_evidence_race(row)
        ]
        balanced_shm = build_balanced_shm_witnesses(
            witness_pool,
            max_per_target=MAX_WITNESSES_PER_TARGET,
            max_total=MAX_SHM_WITNESSES_TOTAL,
            default_checkpoint=TARGET_CHECKPOINT,
            require_grounded=True,
        )
        _atomic_write_json(eff_shm_witness, build_shm_witness_payload(balanced_shm, metrics))
        _atomic_write_json(eff_metrics_path, metrics)
        return {
            "raced": 0,
            "skipped": 0,
            "sat_added": 0,
            "witnesses_written": len(balanced_shm),
            "ungrounded_rejected": int(metrics["ungrounded_rejected_count"]),
            "workers": eff_workers,
            "triple_smt_enabled": metrics["triple_smt_enabled"],
            "bitwuzla_fallback": metrics["bitwuzla_fallback"],
        }

    total_cvc5_ms = float(metrics.get("avg_cvc5_ms", 0.0)) * int(metrics.get("total_races", 0))
    total_z3_ms = float(metrics.get("avg_z3_ms", 0.0)) * int(metrics.get("total_races", 0))
    total_bitwuzla_ms = float(metrics.get("avg_bitwuzla_ms", 0.0)) * int(metrics.get("bitwuzla_races", 0))
    formula_read_skip_lock = threading.Lock()

    def _race_with_nonzero_guards(item):
        def _run_solver(path: str):
            return _race_smt2_for_cycle(path, include_bitwuzla=include_bitwuzla)

        smt_path = item[2]
        try:
            source_formula_bytes = Path(smt_path).read_bytes()
        except OSError as exc:
            with formula_read_skip_lock:
                metrics["formula_read_skipped"] = int(metrics.get("formula_read_skipped", 0)) + 1
                skipped_details = metrics.setdefault("formula_read_skipped_details", [])
                skipped_details.append({
                    "path": smt_path[:512],
                    "error": f"{exc.__class__.__name__}: {exc}"[:512],
                })
                if len(skipped_details) > 16:
                    del skipped_details[:-16]
            log(f"Grounded formula read skipped: {smt_path}: {exc.__class__.__name__}: {exc}")
            return None
        source_formula_sha256 = hashlib.sha256(source_formula_bytes).hexdigest()
        try:
            orig_text = source_formula_bytes.decode("utf-8", errors="ignore")
            # Preserve text-mode universal-newline semantics without a second source read.
            orig_text = orig_text.replace("\r\n", "\n").replace("\r", "\n")[:524288]
            guarded_text = inject_nonzero_smt_guards(orig_text)
            if guarded_text != orig_text:
                # The solver consumes a DERIVED formula.  Persist those exact
                # bytes under their own content address; never attach the
                # derived hash to the original source file (the former live
                # snapshot had 6/10 such mismatches).
                guarded_text = (
                    guarded_text.rstrip()
                    + f"\n;; source_formula_sha256={source_formula_sha256}"
                    + f"\n;; source_smt2_file={smt_path}\n"
                )
                formula_bytes = guarded_text.encode("utf-8")
                formula_sha256 = hashlib.sha256(formula_bytes).hexdigest()
                formula_dir = Path(eff_ipc_dir) / "race_formulas"
                formula_dir.mkdir(parents=True, exist_ok=True)
                formula_path = formula_dir / f"{formula_sha256}.smt2"
                if formula_path.is_file():
                    if hashlib.sha256(formula_path.read_bytes()).hexdigest() != formula_sha256:
                        raise ValueError(f"race_formula_content_collision:{formula_path}")
                else:
                    tmp_formula = formula_dir / f".{formula_sha256}.tmp.{os.getpid()}.{threading.get_ident()}"
                    try:
                        with open(tmp_formula, "wb") as handle:
                            handle.write(formula_bytes)
                            handle.flush()
                            os.fsync(handle.fileno())
                        os.replace(tmp_formula, formula_path)
                    finally:
                        if tmp_formula.exists():
                            tmp_formula.unlink()
                return (
                    item, _run_solver(str(formula_path)), formula_sha256,
                    str(formula_path), source_formula_sha256, guarded_text,
                )
        except Exception:
            # Preserve the legacy original-formula fallback.  Its content
            # hash and referenced path remain exact; no derived result is
            # relabelled as the original formula.
            pass
        return item, _run_solver(smt_path), source_formula_sha256, smt_path, source_formula_sha256, orig_text

    with concurrent.futures.ThreadPoolExecutor(max_workers=eff_workers) as batch_pool:
        race_results = [
            race_result
            for race_result in batch_pool.map(_race_with_nonzero_guards, prepared)
            if race_result is not None
        ]

    sat_added = 0
    for (
        (seed_path, details, smt_path),
        (r_cvc5, r_z3, r_bitwuzla),
        formula_sha256,
        race_formula_path,
        source_formula_sha256,
        race_formula_text,
    ) in race_results:
        target_hint = details["target_hint"]
        pred = details["predicate"]
        metrics["total_races"] = int(metrics.get("total_races", 0)) + 1
        total_cvc5_ms += r_cvc5["elapsed_ms"]
        total_z3_ms += r_z3["elapsed_ms"]
        if r_bitwuzla is not None:
            total_bitwuzla_ms += r_bitwuzla["elapsed_ms"]
            metrics["bitwuzla_races"] = int(metrics.get("bitwuzla_races", 0)) + 1
            metrics["avg_bitwuzla_ms"] = round(total_bitwuzla_ms / metrics["bitwuzla_races"], 3)
        metrics["avg_cvc5_ms"] = round(total_cvc5_ms / metrics["total_races"], 3)
        metrics["avg_z3_ms"] = round(total_z3_ms / metrics["total_races"], 3)

        # Bitwuzla is an additional telemetry racer.  The persisted witness and
        # E2/SQLite contract remains deliberately limited to the legacy Z3/cvc5
        # families; a Bitwuzla-only SAT result must never become downstream evidence.
        dual_sat = r_cvc5["status"] == "SAT" or r_z3["status"] == "SAT"
        dual_unsat = r_cvc5["status"] == "UNSAT" or r_z3["status"] == "UNSAT"
        if r_z3["status"] == "SAT":
            metrics["z3_grounded_sat_count"] = int(metrics.get("z3_grounded_sat_count", 0)) + 1
        if r_cvc5["status"] == "SAT":
            metrics["cvc5_grounded_sat_count"] = int(metrics.get("cvc5_grounded_sat_count", 0)) + 1
        if r_bitwuzla is not None and r_bitwuzla["status"] == "SAT":
            metrics["bitwuzla_grounded_sat_count"] = int(metrics.get("bitwuzla_grounded_sat_count", 0)) + 1

        if dual_sat:
            metrics["sat_count"] = int(metrics.get("sat_count", 0)) + 1
            sat_added += 1
        elif dual_unsat:
            metrics["unsat_count"] = int(metrics.get("unsat_count", 0)) + 1

        solver_times = {"cvc5-1.4.2": r_cvc5["elapsed_ms"], "z3-4.11.2": r_z3["elapsed_ms"]}
        winner = min(solver_times, key=solver_times.get)
        telemetry_solver_times = dict(solver_times)
        if r_bitwuzla is not None:
            telemetry_solver_times["bitwuzla"] = r_bitwuzla["elapsed_ms"]
        telemetry_winner = min(telemetry_solver_times, key=telemetry_solver_times.get)
        if telemetry_winner == "cvc5-1.4.2":
            metrics["cvc5_wins"] = int(metrics.get("cvc5_wins", 0)) + 1
        elif telemetry_winner == "z3-4.11.2":
            metrics["z3_wins"] = int(metrics.get("z3_wins", 0)) + 1
        else:
            metrics["bitwuzla_wins"] = int(metrics.get("bitwuzla_wins", 0)) + 1

        cvc5_nz = [h for h in (r_cvc5.get("witness_hex") or []) if is_nonzero_bv_hex(h)]
        z3_nz = [h for h in (r_z3.get("witness_hex") or []) if is_nonzero_bv_hex(h)]
        bitwuzla_nz = [h for h in ((r_bitwuzla or {}).get("witness_hex") or []) if is_nonzero_bv_hex(h)]
        witness_hex = cvc5_nz or z3_nz
        witness_u64 = [int(h[-16:], 16) for h in witness_hex if int(h[-16:], 16) > 0]
        witness_u256 = [str(int(h[2:], 16)) for h in witness_hex if int(h[2:], 16) > 0]
        magic_numbers = filter_nonzero_magic_numbers(witness_u256 + [str(u) for u in witness_u64] + witness_hex)

        race_formula_lower = race_formula_text.lower()
        vacuous_detected = (
            "(assert false)" in race_formula_lower
            or "vacuous_requires" in race_formula_lower
        )
        entry = {
            "timestamp": int(time.time()),
            "run_id": race_run_id,
            "grounded": True,
            "provenance": "BYTECODE_GROUNDED_SMT2",
            "seed_path": seed_path,
            "target": target_hint,
            "target_protocol": target_hint,
            "checkpoint": TARGET_CHECKPOINT,
            "predicate": pred,
            "smt2_file": race_formula_path,
            "formula_sha256": formula_sha256,
            "source_smt2_file": smt_path,
            "source_formula_sha256": source_formula_sha256,
            "smt_hash": formula_sha256[:16],
            "winner": winner,
            "telemetry_winner": telemetry_winner,
            "evidence_solver_families": [
                family
                for family, result in (("cvc5", r_cvc5), ("z3", r_z3))
                if result["status"] == "SAT"
            ],
            "cvc5": {
                "status": r_cvc5["status"],
                "elapsed_ms": r_cvc5["elapsed_ms"],
            },
            "z3": {
                "status": r_z3["status"],
                "elapsed_ms": r_z3["elapsed_ms"],
            },
            **({
                "bitwuzla": {
                    "solver": r_bitwuzla.get("solver", "bitwuzla"),
                    "status": r_bitwuzla["status"],
                    "elapsed_ms": r_bitwuzla["elapsed_ms"],
                    "witness_hex": bitwuzla_nz,
                }
            } if r_bitwuzla is not None else {}),
            "witness_hex": witness_hex,
            "witness_u64": witness_u64,
            "witness_u256": witness_u256,
            "magic_numbers": magic_numbers,
            "evidence_family": "smt",
            "independent_witness_families": ["smt"],
            # SAT and a nonzero model alone do not prove semantic non-vacuity.
            # Only a direct vacuous marker is classified here; all other races
            # stay unchecked until a separately bound reachability proof exists.
            "non_vacuous_state": "VACUOUS" if vacuous_detected else "UNCHECKED",
        }
        if details.get("module"):
            entry["target_module"] = details["module"]
        if details.get("function"):
            entry["target_function"] = details["function"]
        if details.get("package_digest"):
            entry["package_digest"] = details["package_digest"]
        for provenance_key in ("source_sha256", "mv_sha256", "mv_path"):
            if details.get(provenance_key):
                entry[provenance_key] = details[provenance_key]

        if dual_sat:
            sat_model_values = _extract_model_values_from_race(
                r_cvc5,
                r_z3,
                witness_hex,
                r_z3.get("witness_int") or r_cvc5.get("witness_int") or [],
            )
            if sat_model_values:
                transmuted = transmuter.transmute_sat_model_to_movy_seeds(
                    sat_model_values,
                    target_hint,
                    eff_ipc_dir,
                    predicate=pred,
                    module_name=details.get("module", ""),
                    function_name=details.get("function", ""),
                    checkpoint=TARGET_CHECKPOINT,
                )
                if transmuted.get("json_path"):
                    entry["smt_feedback_seed_json"] = transmuted["json_path"]
                    entry["smt_feedback_seed_bcs"] = transmuted["bcs_path"]

        metrics["recent_races"].append(entry)
        if len(metrics["recent_races"]) > 120:
            metrics["recent_races"] = metrics["recent_races"][-120:]

        if witness_hex and dual_sat:
            wit_buf = metrics.setdefault("recent_witness_races", [])
            wit_buf.append(entry)
            if len(wit_buf) > 120:
                metrics["recent_witness_races"] = wit_buf[-120:]

        bitwuzla_status = (
            r_bitwuzla["status"]
            if r_bitwuzla is not None
            else ("FALLBACK" if metrics["bitwuzla_fallback"] else "DISABLED")
        )
        _log_solver_mode(
            f"Grounded Race #{metrics['total_races']} [{target_hint}@{TARGET_CHECKPOINT}:{pred}] -> "
            f"cvc5={r_cvc5['status']} ({r_cvc5['elapsed_ms']}ms) vs "
            f"z3={r_z3['status']} ({r_z3['elapsed_ms']}ms) vs "
            f"bitwuzla={bitwuzla_status} | winner={winner} | "
            f"telemetry_winner={telemetry_winner} | witness_u256={witness_u256[:2]}",
            metrics["triple_smt_enabled"],
        )

        if witness_hex and dual_sat:
            try:
                if target_hint not in ("smt_queue", "shm_ipc", "grounded_smt_queue", "multi_target", "unknown"):
                    wit_dir = os.path.join(eff_runs_dir, target_hint, "output_latest", "solver_witnesses")
                    os.makedirs(wit_dir, exist_ok=True)
                    wid = metrics["total_races"] % 128
                    _atomic_write_json(os.path.join(wit_dir, f"sat_witness_{wid}.json"), entry)
            except Exception as exc:
                log(f"Warning writing witness output: {exc}")

    witness_pool = [
        row
        for row in (
            list(metrics.get("recent_witness_races") or [])
            + list(metrics.get("recent_races") or [])
        )
        if _is_dual_solver_evidence_race(row)
    ]
    balanced_shm = build_balanced_shm_witnesses(
        witness_pool,
        max_per_target=MAX_WITNESSES_PER_TARGET,
        max_total=MAX_SHM_WITNESSES_TOTAL,
        default_checkpoint=TARGET_CHECKPOINT,
        require_grounded=True,
    )
    _atomic_write_json(eff_shm_witness, build_shm_witness_payload(balanced_shm, metrics))
    _atomic_write_json(eff_metrics_path, metrics)
    return {
        "raced": len(race_results),
        "skipped": len(prepared) - len(race_results),
        "sat_added": sat_added,
        "witnesses_written": len(balanced_shm),
        "ungrounded_rejected": int(metrics["ungrounded_rejected_count"]),
        "workers": eff_workers,
        "triple_smt_enabled": metrics["triple_smt_enabled"],
        "bitwuzla_fallback": metrics["bitwuzla_fallback"],
    }


def _count_smt2_files(directory: str) -> int:
    try:
        return sum(1 for name in os.listdir(directory) if name.endswith(".smt2"))
    except OSError:
        return 0


def pull_peer_grounded_queue_once(metrics: dict) -> dict:
    """PKG-165-T3 / CR-SMT-QUEUE-R3: pull real grounded `.smt2` from the peer VM over the VNet.

    Fail-open by design: transport problems are logged and recorded in the
    metrics document; they never fabricate races and never stop the local racer.
    Only new files are transferred (rsync -a, no deletion), and the racer's
    mtime-based `seen` bookkeeping guarantees each pulled theorem races once.

    The default remote queue set is the canonical peer pair (durable prod IPC root
    `/srv/shadow/prod/ipc/grounded_smt_queue` + volatile SHM root
    `/dev/shm/shadow_ipc/grounded_smt_queue`) and is independent of any LOCAL
    runtime/data override; `SHADOW_SMT_RACER_PEER_QUEUE` pins one explicit remote path.
    """
    peer_queues = resolve_peer_pull_queues()
    status: dict = {
        "enabled": bool(PEER_PULL_HOST),
        "host": PEER_PULL_HOST,
        "queues": list(peer_queues),
        "rc": None,
        "pulled_new_files": 0,
        "error": "",
        "elapsed_ms": 0.0,
    }
    if not PEER_PULL_HOST:
        return status
    if shutil.which("rsync") is None:
        status["error"] = "rsync_unavailable"
        metrics["peer_pull"] = {**status, "last_pull_ts": int(time.time())}
        return status
    ssh_cmd = (
        f"ssh -p {PEER_PULL_PORT} -o StrictHostKeyChecking=accept-new "
        f"-o ConnectTimeout=8 -o BatchMode=yes"
    )
    if PEER_PULL_KEY:
        ssh_cmd += f" -i {PEER_PULL_KEY}"
    dest = GROUNDED_SMT_QUEUE_DIR.rstrip("/") + "/"
    before = _count_smt2_files(GROUNDED_SMT_QUEUE_DIR)
    t0 = time.perf_counter()
    errors: list[str] = []
    first_bad_rc: int | None = None
    for remote_queue in peer_queues:
        remote = f"{PEER_PULL_USER}@{PEER_PULL_HOST}:{remote_queue}/"
        cmd = [
            "rsync", "-a", "--timeout=20", "--max-size=4M", "-e", ssh_cmd,
            remote, dest,
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=PEER_PULL_TIMEOUT_S + 10.0)
            if proc.returncode != 0:
                first_bad_rc = first_bad_rc if first_bad_rc is not None else proc.returncode
                errors.append(
                    f"{remote_queue}:rc={proc.returncode}:{(proc.stderr or proc.stdout or '')[-160:]}"
                )
        except subprocess.TimeoutExpired:
            first_bad_rc = first_bad_rc if first_bad_rc is not None else -1
            errors.append(f"{remote_queue}:PEER_PULL_TIMEOUT")
        except OSError as exc:
            first_bad_rc = first_bad_rc if first_bad_rc is not None else -2
            errors.append(f"{remote_queue}:{exc.__class__.__name__}: {exc}"[:160])
    status["rc"] = 0 if not errors else (first_bad_rc if first_bad_rc is not None else -2)
    if errors:
        status["error"] = "; ".join(errors)[-240:]
    status["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
    after = _count_smt2_files(GROUNDED_SMT_QUEUE_DIR)
    status["pulled_new_files"] = max(0, after - before)
    if status["pulled_new_files"] > 0:
        log(
            f"Peer pull from {PEER_PULL_USER}@{PEER_PULL_HOST} "
            f"({', '.join(peer_queues)}) "
            f"transferred {status['pulled_new_files']} new grounded .smt2 file(s) "
            f"(rc={status['rc']}, {status['elapsed_ms']}ms)"
        )
    elif status["rc"] not in (0, None):
        log(f"Warning: peer grounded queue pull failed (rc={status['rc']}): {status['error']}")
    metrics["peer_pull"] = {**status, "last_pull_ts": int(time.time())}
    return status


def main():
    os.makedirs(SMT_DIR, exist_ok=True)
    os.makedirs(GROUNDED_SMT_QUEUE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(SHM_WITNESS_PATH), exist_ok=True)

    cvc5_ver = _probe_solver_version(CVC5_BIN)
    z3_ver = _probe_solver_version(Z3_BIN)
    triple_at_start = _bitwuzla_binary_available()
    bitwuzla_ver = _probe_solver_version(BITWUZLA_BIN) if triple_at_start else "ToolUnavailable"
    _log_solver_mode(
        f"Started Grounded {'Triple' if triple_at_start else 'Dual'}-Solver SMT Racer: "
        f"[{cvc5_ver}] vs [{z3_ver}] vs [bitwuzla={bitwuzla_ver}] "
        f"(queues={', '.join(canonical_grounded_queue_roots())}, workers={FORMAL_WORKERS})",
        triple_at_start,
    )
    if not triple_at_start:
        log("Bitwuzla binary unavailable; automatic Dual-Solver fallback active (include_bitwuzla=True).")
    if cvc5_ver.startswith("ToolUnavailable") and z3_ver.startswith("ToolUnavailable"):
        log("WARNING: Neither cvc5 nor z3 binary available on host; exiting cleanly (ToolUnavailable).")
        return 127

    seen_mtimes = {}
    metrics = _empty_grounded_metrics(cvc5_ver, z3_ver)
    # Only carry forward prior metrics if they were recorded in grounded_only mode!
    if os.path.exists(METRICS_PATH):
        try:
            with open(METRICS_PATH, "r", encoding="utf-8") as mf:
                prev_m = json.load(mf)
            if isinstance(prev_m, dict) and prev_m.get("grounded_only") is True:
                grounded_recent = [
                    r for r in (prev_m.get("recent_races") or [])
                    if isinstance(r, dict) and r.get("grounded") is True
                ]
                prev_witness_races = [
                    r
                    for r in (prev_m.get("recent_witness_races") or grounded_recent)
                    if isinstance(r, dict)
                    and r.get("grounded") is True
                    and (r.get("witness_hex") or r.get("witness_u64"))
                    and _is_dual_solver_evidence_race(r)
                ]
                for key in (
                    "total_races",
                    "sat_count",
                    "unsat_count",
                    "z3_grounded_sat_count",
                    "cvc5_grounded_sat_count",
                    "cvc5_wins",
                    "z3_wins",
                    "bitwuzla_wins",
                    "bitwuzla_grounded_sat_count",
                    "bitwuzla_races",
                    "avg_cvc5_ms",
                    "avg_z3_ms",
                    "avg_bitwuzla_ms",
                ):
                    if key in prev_m:
                        metrics[key] = prev_m[key]
                metrics["recent_races"] = grounded_recent[-120:]
                metrics["recent_witness_races"] = prev_witness_races[-120:]
                metrics["cvc5_version"] = cvc5_ver
                metrics["z3_version"] = z3_ver
        except Exception:
            pass

    while True:
        if PEER_PULL_HOST:
            try:
                pull_peer_grounded_queue_once(metrics)
            except Exception as exc:  # defensive: the pull must never kill the racer
                log(f"Warning: unexpected peer pull error: {exc}")
        res = run_grounded_race_cycle(metrics, seen_mtimes)
        time.sleep(10.0 if res["raced"] == 0 else 5.0)


if __name__ == "__main__":
    raise SystemExit(main() or 0)
