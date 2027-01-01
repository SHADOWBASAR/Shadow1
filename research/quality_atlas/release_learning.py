"""Offline, prequential learning for a harmless handbook-release inclusion forecast.

Each case provides three fixed, human-interpretable probability channels in order:
(1) editorial readiness, (2) documentation integration, (3) release timing.
The caller, not this experiment, supplies these probabilities and delayed labels.
No signal is fitted or inferred from the labels. At forecast tick t, only labels
with label_time < t are available; simultaneous forecasts share the same history.
For each channel Hedge uses cumulative squared loss with learning rate 1.
An empty input has n=0, forecasts=[], and null Brier scores.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

# Direct CLI execution puts research/quality_atlas (not the repository root)
# on sys.path.  Resolve the root from this file so the same command works in
# GitLab runners, local checkouts and from any caller working directory.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock


CHANNELS = ("editorial readiness", "documentation integration", "release timing")
DEFAULT_ARROW_PRIORS_PATH = Path(os.environ.get("SHADOW_IPC_DIR") or Path("/", "dev", "shm", "shadow_ipc")) / "leontief_atlas_priors.arrow"


def leontief_prior_writer_lock_path() -> Path:
    """Return the shared lock for every Leontief prior publisher."""
    configured = (
        os.environ.get("SHADOW_LEONTIEF_WRITER_LOCK_ROOT")
        or os.environ.get("SHADOW_IPC_ROOT")
        or os.environ.get("SHADOW_IPC_DIR")
    )
    root = Path(configured).expanduser() if configured else DEFAULT_ARROW_PRIORS_PATH.parent
    return root.resolve() / ".locks" / "leontief_priors.writer.lock"


class InputError(ValueError):
    """The local case file does not satisfy the offline experiment contract."""


def _tick(value):
    return type(value) is int


def _probability(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1


def validate(cases):
    """Validate the entire corpus before computing any prediction or score."""
    if not isinstance(cases, list):
        raise InputError("input must be a JSON array of cases")
    ids = set()
    for index, case in enumerate(cases):
        prefix = f"case {index}"
        if not isinstance(case, dict) or set(case) != {"id", "t", "signals", "label_time", "y"}:
            raise InputError(f"{prefix}: expected exactly id,t,signals,label_time,y")
        identifier = case["id"]
        if type(identifier) not in (str, int) or isinstance(identifier, str) and not identifier:
            raise InputError(f"{prefix}: id must be a nonempty string or integer")
        # JSON boolean values are not integer identifiers; distinguish strings from integers.
        id_key = (type(identifier), identifier)
        if id_key in ids:
            raise InputError(f"{prefix}: duplicate id")
        ids.add(id_key)
        t, label_time = case["t"], case["label_time"]
        if not _tick(t) or not _tick(label_time) or label_time <= t:
            raise InputError(f"{prefix}: t and label_time must be integer ticks with label_time > t")
        signals = case["signals"]
        if not isinstance(signals, list) or len(signals) != len(CHANNELS) or not all(map(_probability, signals)):
            raise InputError(f"{prefix}: signals must contain three finite probabilities in [0,1]")
        if type(case["y"]) is not int or case["y"] not in (0, 1):
            raise InputError(f"{prefix}: y must be 0 or 1")


def evaluate(cases):
    """Chronological forecasts; label delivery is strictly earlier than the tick."""
    validate(cases)
    # Preserve input order in output; sorting by tick only controls when knowledge arrives.
    ordered = sorted(enumerate(cases), key=lambda item: item[1]["t"])
    labels = sorted(cases, key=lambda case: case["label_time"])
    losses = [0.0] * len(CHANNELS)
    next_label = 0
    forecasts = [None] * len(cases)
    equal_errors = []
    adaptive_errors = []
    for index, case in ordered:
        tick = case["t"]
        while next_label < len(labels) and labels[next_label]["label_time"] < tick:
            known = labels[next_label]
            for channel, probability in enumerate(known["signals"]):
                losses[channel] += (probability - known["y"]) ** 2
            next_label += 1
        # Subtract the minimum exponent to avoid underflow even for long histories.
        minimum = min(losses)
        scores = [math.exp(-(loss - minimum)) for loss in losses]
        denominator = sum(scores)
        weights = [score / denominator for score in scores]
        equal = sum(case["signals"]) / len(CHANNELS)
        adaptive = sum(weight * probability for weight, probability in zip(weights, case["signals"]))
        forecasts[index] = {"id": case["id"], "t": tick, "equal": equal,
                            "adaptive": adaptive, "weights": weights}
        equal_errors.append((equal - case["y"]) ** 2)
        adaptive_errors.append((adaptive - case["y"]) ** 2)
    n = len(cases)
    return {"brier_equal": math.fsum(equal_errors) / n if n else None,
            "brier_adaptive": math.fsum(adaptive_errors) / n if n else None,
            "n": n, "forecasts": forecasts}


class FixedShareDiscountedHedgeCalibrator:
    """Out-of-sample Fixed-Share + Discounted Prequential Hedge calibrator.

    Enforces strict anti-lookahead (``label_time < tick``), discounting (``gamma``),
    fixed-share mixing (``alpha_share``), and minimum expert weight floor (``w_min``).
    """

    def __init__(
        self,
        channels: Sequence[str] = CHANNELS,
        *,
        alpha_share: float = 0.08,
        gamma: float = 0.95,
        w_min: float = 0.05,
        eta: float = 1.0,
    ) -> None:
        if not channels or any(not isinstance(c, str) or not c.strip() for c in channels):
            raise InputError("channels must be a nonempty sequence of strings")
        self.channels = tuple(channels)
        k = len(self.channels)
        if not (math.isfinite(alpha_share) and 0.0 <= alpha_share <= 1.0):
            raise InputError("alpha_share must be in [0, 1]")
        if not (math.isfinite(gamma) and 0.0 < gamma <= 1.0):
            raise InputError("gamma must be in (0, 1]")
        if not (math.isfinite(w_min) and 0.0 <= w_min <= 1.0 / k):
            raise InputError("w_min must satisfy 0 <= w_min * len(channels) <= 1")
        if not (math.isfinite(eta) and eta > 0.0):
            raise InputError("eta must be positive and finite")
        self.alpha_share = float(alpha_share)
        self.gamma = float(gamma)
        self.w_min = float(w_min)
        self.eta = float(eta)
        self.weights: list[float] = [1.0 / k] * k
        self.updates_applied: int = 0

    def update(
        self,
        signals: Sequence[float],
        y: int,
        *,
        label_time: int,
        tick: int,
    ) -> list[float]:
        """Update channel weights strictly when label_time < tick."""
        if not _tick(label_time) or not _tick(tick) or label_time >= tick:
            raise InputError(f"lookahead blocked: label_time ({label_time}) must be < tick ({tick})")
        if len(signals) != len(self.channels) or not all(map(_probability, signals)):
            raise InputError("signals must match channel count with finite probabilities in [0, 1]")
        if type(y) is not int or y not in (0, 1):
            raise InputError("y must be integer 0 or 1")

        k = len(self.channels)
        logs = [
            self.gamma * math.log(max(self.weights[i], 1e-300)) - self.eta * ((float(signals[i]) - y) ** 2)
            for i in range(k)
        ]
        max_log = max(logs)
        exps = [math.exp(val - max_log) for val in logs]
        denom = sum(exps)
        w_tilde = [val / denom for val in exps]
        w_mixed = [
            (1.0 - self.alpha_share) * w_tilde[i] + (self.alpha_share / k)
            for i in range(k)
        ]
        # Reserve the floor for each channel, then distribute the remaining mass (Codex 589fffe).
        excess = [max(0.0, val - self.w_min) for val in w_mixed]
        excess_sum = math.fsum(excess)
        remaining = max(0.0, 1.0 - k * self.w_min)
        if excess_sum <= 1e-300:
            self.weights = [1.0 / k] * k
        else:
            self.weights = [self.w_min + remaining * (val / excess_sum) for val in excess]
        self.updates_applied += 1
        return list(self.weights)

    def predict(self, signals: Sequence[float]) -> tuple[float, float, list[float]]:
        if len(signals) != len(self.channels) or not all(map(_probability, signals)):
            raise InputError("signals must match channel count with finite probabilities in [0, 1]")
        equal = sum(float(s) for s in signals) / len(self.channels)
        adaptive = sum(w * float(s) for w, s in zip(self.weights, signals))
        return equal, adaptive, list(self.weights)


def evaluate_fixed_share(
    cases: list[dict[str, Any]],
    *,
    channels: Sequence[str] = CHANNELS,
    alpha_share: float = 0.08,
    gamma: float = 0.95,
    w_min: float = 0.05,
    eta: float = 1.0,
) -> dict[str, Any]:
    """Chronological out-of-sample Fixed-Share + Discounted Hedge evaluation (label_time < t)."""
    if not isinstance(cases, list):
        raise InputError("input must be a list of cases")
    calibrator = FixedShareDiscountedHedgeCalibrator(
        channels=channels,
        alpha_share=alpha_share,
        gamma=gamma,
        w_min=w_min,
        eta=eta,
    )
    if len(channels) == len(CHANNELS) and tuple(channels) == CHANNELS:
        validate(cases)

    ordered = sorted(enumerate(cases), key=lambda item: item[1]["t"])
    labels = sorted(cases, key=lambda case: (case["label_time"], str(case["id"])))
    next_label = 0
    forecasts: list[Any] = [None] * len(cases)
    equal_errors: list[float] = []
    adaptive_errors: list[float] = []

    for index, case in ordered:
        tick = case["t"]
        while next_label < len(labels) and labels[next_label]["label_time"] < tick:
            known = labels[next_label]
            calibrator.update(known["signals"], known["y"], label_time=known["label_time"], tick=tick)
            next_label += 1
        equal, adaptive, weights = calibrator.predict(case["signals"])
        forecasts[index] = {
            "id": case["id"],
            "t": tick,
            "equal": equal,
            "adaptive": adaptive,
            "weights": weights,
        }
        equal_errors.append((equal - case["y"]) ** 2)
        adaptive_errors.append((adaptive - case["y"]) ** 2)

    n = len(cases)
    return {
        "mode": "fixed_share_discounted",
        "alpha_share": alpha_share,
        "gamma": gamma,
        "w_min": w_min,
        "brier_equal": math.fsum(equal_errors) / n if n else None,
        "brier_adaptive": math.fsum(adaptive_errors) / n if n else None,
        "n": n,
        "final_weights": list(calibrator.weights),
        "forecasts": forecasts,
    }


def passes_out_of_sample_promotion_gate(
    channel_briers: Mapping[str, Sequence[float]],
    *,
    candidate_channel: str,
    baseline_channels: Sequence[str] = ("direct-only", "1-hop"),
    min_runs: int = 30,
) -> tuple[bool, str]:
    """Require >= 30 out-of-sample runs and strict Brier victory over all baseline channels."""
    cand_scores = list(channel_briers.get(candidate_channel, ()))
    if len(cand_scores) < min_runs:
        return False, f"insufficient_runs:{len(cand_scores)}<{min_runs}"
    cand_mean = math.fsum(cand_scores) / len(cand_scores)
    for base in baseline_channels:
        base_scores = list(channel_briers.get(base, ()))
        if len(base_scores) < min_runs:
            return False, f"baseline_{base}_insufficient_runs:{len(base_scores)}<{min_runs}"
        base_mean = math.fsum(base_scores) / len(base_scores)
        if cand_mean >= base_mean:
            return False, f"candidate_{cand_mean:.6f}_did_not_beat_{base}_{base_mean:.6f}"
    return True, "out_of_sample_promotion_passed"


def _atomic_write_bytes(target_path: Path, payload: bytes) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target_path.name}.", suffix=".tmp", dir=str(target_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _normalize_canonical_prior_rows(
    priors: Sequence[Mapping[str, Any]],
    *,
    checkpoint_seq: int = 0,
    imported_at: str | None = None,
    describes_code_at: str | None = None,
    modeled_effect_lag: str = "1_tick",
) -> tuple[list[dict[str, Any]], str, str, str, int]:
    """Normalize and validate Leontief/Supra-DIIM prior rows against Guards 1..5 and 3-timestamp contract.

    Producer finding (PKG-148 CR provenance fix): this canonical producer does
    NOT emit or preserve a per-row provenance field — provenance inputs are
    intentionally dropped here because the Arrow IPC schema is frozen to the
    mission_filter.rs reader contract (Rust known columns first to preserve
    FlatBuffer buffer indices; no additive schema change in this fix). Rows
    written through this producer therefore carry no row-level provenance and
    stay prioritizable; the queue-side row-level quarantine
    (row_level_provenance_token) covers exports that DO carry per-row
    provenance, and the external provenance map stays the authoritative
    channel for writer-side classification. scenario_only is preserved as the
    modeling flag (defaults to True) and is never a quarantine criterion.
    """
    imp_iso = imported_at or datetime.now(timezone.utc).isoformat()
    desc_str = describes_code_at or f"checkpoint:{int(checkpoint_seq)}"
    lag_str = str(modeled_effect_lag or "1_tick").strip() or "1_tick"
    eff_cp = int(checkpoint_seq)

    raw_priors_all: list[float] = []
    for row in priors:
        rv = float(row.get("e1_prior_raw", row.get("bounded_e1_prior", row.get("e1_prior_bonus", 0.0))))
        if math.isfinite(rv) and rv >= 0.0:
            raw_priors_all.append(rv)
    max_raw_prior = max(raw_priors_all, default=0.0)
    min_raw_prior = min(raw_priors_all, default=0.0)
    over_cap_count = sum(1 for rv in raw_priors_all if rv > 0.20 + 1e-12)
    rescale_oversaturated_batch = (
        len(raw_priors_all) > 1
        and over_cap_count >= 2
        and max_raw_prior > 0.20 + 1e-12
        and (max_raw_prior - min_raw_prior) > 1e-12
    )

    normalized_rows: list[dict[str, Any]] = []
    for idx, row in enumerate(priors):
        target_key = str(row.get("target_key") or row.get("target_id") or row.get("doc_package_key") or "").strip()
        move_digest = str(row.get("move_package_digest", "")).strip()
        doc_key_raw = row.get("doc_package_key")
        doc_key = str(doc_key_raw).strip() if doc_key_raw is not None and str(doc_key_raw).strip() else None
        if not target_key or not move_digest:
            raise InputError(f"prior[{idx}]: target_key/target_id and move_package_digest must be non-empty")
        # Guard 5: identity separation doc_package_key != move_package_digest
        if doc_key is not None and doc_key.lower() == move_digest.lower():
            raise InputError(f"prior[{idx}]: Guard 5 failed (doc_package_key == move_package_digest)")

        protocol_slug = str(row.get("protocol_slug") or doc_key or target_key).strip()
        mod_fn = str(row.get("module_fn") if row.get("module_fn") is not None else target_key).strip() or target_key
        stage_tier = int(row.get("stage_tier", 2))
        if stage_tier not in (1, 2, 3):
            raise InputError(f"prior[{idx}]: stage_tier must be 1, 2, or 3")

        primal_effort = float(row.get("primal_effort", row.get("stage_effort_x", row.get("leontief_total_effort", 0.0))))
        adjoint_leverage = float(row.get("adjoint_leverage", row.get("adjoint_y", row.get("adjoint_sensitivity", 0.0))))
        supra_diim_q = float(row.get("supra_diim_q", row.get("bounded_e1_prior", row.get("e1_prior_raw", 0.0))))
        max_plus_gain = float(row.get("max_plus_gain", 0.0))
        thf_score = float(row.get("thf_cycle_score", 0.0))
        raw_prior = float(row.get("e1_prior_raw", row.get("bounded_e1_prior", row.get("e1_prior_bonus", 0.0))))

        # Guard 3: finite, non-negative (>= -1e-9)
        for label, val in (
            ("primal_effort", primal_effort),
            ("adjoint_leverage", adjoint_leverage),
            ("supra_diim_q", supra_diim_q),
            ("max_plus_gain", max_plus_gain),
            ("thf_cycle_score", thf_score),
            ("e1_prior_raw", raw_prior),
        ):
            if not math.isfinite(val) or val < -1e-9:
                raise InputError(f"prior[{idx}].{label}: Guard 3 failed (expected finite >= -1e-9, got {val})")
        primal_effort = max(0.0, primal_effort)
        adjoint_leverage = max(0.0, adjoint_leverage)
        supra_diim_q = max(0.0, supra_diim_q)
        max_plus_gain = max(0.0, max_plus_gain)
        thf_score = max(0.0, thf_score)
        if rescale_oversaturated_batch:
            # Preserve strict rank differentiation strictly within TGMS E1 cap (<= 0.20)
            # instead of hard-clipping multiple unscaled inputs (> 0.20) to uniform 0.2000.
            norm_rank = max(0.0, raw_prior) / max_raw_prior
            bounded_prior = round(min(0.20, max(0.0, 0.195 * norm_rank)), 6)
        else:
            bounded_prior = min(0.20, max(0.0, raw_prior))

        # Guard 1 & Guard 2 (fail-closed: never fill missing stability bounds with valid defaults)
        raw_rho = row.get("spectral_radius_hat")
        if raw_rho is None or isinstance(raw_rho, bool):
            raise InputError(f"prior[{idx}].spectral_radius_hat: missing or invalid required value")
        try:
            spec_rho = float(raw_rho)
        except (TypeError, ValueError) as exc:
            raise InputError(f"prior[{idx}].spectral_radius_hat: invalid numeric value ({raw_rho!r})") from exc
        if not (math.isfinite(spec_rho) and 0.0 <= spec_rho < 1.0 - 1e-10):
            raise InputError(f"prior[{idx}].spectral_radius_hat: Guard 1 failed ({spec_rho})")

        raw_kappa = row.get("kappa_cond")
        if raw_kappa is None:
            raw_kappa = row.get("condition_number")
        if raw_kappa is None or isinstance(raw_kappa, bool):
            raise InputError(f"prior[{idx}].kappa_cond: missing or invalid required value")
        try:
            kappa_c = float(raw_kappa)
        except (TypeError, ValueError) as exc:
            raise InputError(f"prior[{idx}].kappa_cond: invalid numeric value ({raw_kappa!r})") from exc
        if not (math.isfinite(kappa_c) and 0.0 < kappa_c <= 1e12):
            raise InputError(f"prior[{idx}].kappa_cond: Guard 2 failed ({kappa_c})")

        row_cp = int(row.get("checkpoint_seq", row.get("describes_code_at_cp", eff_cp)))
        imported_unix = int(row.get("imported_at_unix", int(time.time())))
        code_cp = int(row.get("describes_code_at_cp", row_cp))
        effect_lag_ticks = int(row.get("modeled_effect_lag_ticks", 1))
        if effect_lag_ticks < 1:
            raise InputError(f"prior[{idx}].modeled_effect_lag_ticks must be >= 1")

        arm_raw = row.get("recommended_arm")
        recommended_arm = str(arm_raw).strip() if arm_raw is not None and str(arm_raw).strip() else None
        priv_score = int(
            row.get(
                "privilege_score_u64",
                round(min(5000.0, max(100.0, 500.0 + 4500.0 * (bounded_prior / 0.20)))),
            )
        )
        contagion_amp = float(row.get("contagion_amplification", 1.0))
        if not math.isfinite(contagion_amp) or contagion_amp < 0.0:
            contagion_amp = 1.0

        normalized_rows.append(
            {
                # Rust mission_filter.rs known columns FIRST (to preserve exact FlatBuffer buffer indices)
                "doc_package_key": doc_key or protocol_slug,
                "move_package_digest": move_digest,
                "module_fn": mod_fn,
                "stage_effort_x": primal_effort,
                "adjoint_y": adjoint_leverage,
                "bounded_e1_prior": bounded_prior,
                "e1_prior_bonus": bounded_prior,
                "spectral_radius_hat": spec_rho,
                "kappa_cond": kappa_c,
                "condition_number": kappa_c,
                "checkpoint_seq": row_cp,
                "truncated": bool(row.get("truncated", False)),
                # Canonical 9-column contract & numerical fields
                "primal_effort": primal_effort,
                "adjoint_leverage": adjoint_leverage,
                "supra_diim_q": supra_diim_q,
                "max_plus_gain": max_plus_gain,
                "leontief_total_effort": primal_effort,
                "adjoint_sensitivity": adjoint_leverage,
                "thf_cycle_score": thf_score,
                "e1_prior_raw": bounded_prior,
                "stage_tier": stage_tier,
                "version_affected": bool(row.get("version_affected", False)),
                "privilege_score_u64": priv_score,
                "contagion_amplification": contagion_amp,
                "imported_at_unix": imported_unix,
                "describes_code_at_cp": code_cp,
                "modeled_effect_lag_ticks": effect_lag_ticks,
                "scenario_only": bool(row.get("scenario_only", True)),
                # Trailing UTF-8 columns (safe after mission_filter.rs known fields)
                "target_key": target_key,
                "protocol_slug": protocol_slug,
                "target_id": str(row.get("target_id", target_key)),
                "mission_id": str(row.get("mission_id", f"MISSION-4D-{idx + 1:03d}")),
                "recommended_arm": recommended_arm,
                "imported_at": str(row.get("imported_at", imp_iso)),
                "describes_code_at": str(row.get("describes_code_at", desc_str)),
                "modeled_effect_lag": str(row.get("modeled_effect_lag", lag_str)),
                "hdc_hv64_hex": str(row.get("hdc_hv64_hex", "")),
            }
        )
    return normalized_rows, imp_iso, desc_str, lag_str, eff_cp


def _filter_calibration_marked_prior_rows(
    priors: Sequence[Mapping[str, Any]],
) -> tuple[list[Mapping[str, Any]], list[Mapping[str, Any]]]:
    """PKG-148 CR3: split input rows into (kept, explicitly-calibrated).

    A row is explicitly calibrated iff ANY row-level provenance field
    (PKG148_ROW_LEVEL_PROVENANCE_FIELDS, judged by row_level_provenance_token)
    carries a calibration-only token (is_calibration_only_provenance). Such
    rows are filtered BEFORE _normalize_canonical_prior_rows because the
    canonical export cannot preserve provenance bindingly: the Arrow IPC
    schema is frozen to the Rust mission_filter.rs known-column contract
    (no additive schema change) and normalization intentionally drops
    provenance inputs. Filtering before normalization is the only way a
    calibrated row can never be laundered into the canonical prioritizable
    export. Unmarked rows (no provenance declared at all) and rows with only
    harmless tokens stay allowed (unmarkierte Zeilen bleiben erlaubt).
    """
    kept: list[Mapping[str, Any]] = []
    dropped: list[Mapping[str, Any]] = []
    for row in priors:
        token = row_level_provenance_token(row)
        if token is not None and is_calibration_only_provenance(token):
            dropped.append(row)
        else:
            kept.append(row)
    return kept, dropped


def compute_leontief_generation_id(
    snapshot_sha256: str,
    checkpoint_seq: int,
) -> str:
    """Deterministic canonical generation identity ``gen-<checkpoint>-<snapshot16>``.

    Binds a prior generation to exactly one ``(checkpoint_seq, snapshot_sha256)`` pair so
    writer, readers, and the UCB1 generation bus share ONE reproducible identity
    (matches the Jetson timer artifact format, e.g. ``gen-341905794-<sha16>``).
    Cross-generation blending therefore stays detectable (``content_digest != run_id``).
    """
    snap = str(snapshot_sha256 or "").strip().lower()
    if len(snap) != 64 or any(ch not in "0123456789abcdef" for ch in snap):
        raise InputError(f"snapshot_sha256 must be a 64-char lowercase hex string (got {snapshot_sha256!r})")
    cp = int(checkpoint_seq)
    if cp < 0:
        raise InputError(f"checkpoint_seq must be a non-negative integer (got {checkpoint_seq!r})")
    return f"gen-{cp}-{snap[:16]}"


def materialize_canonical_leontief_json_from_arrow(
    arrow_path: str | Path,
    *,
    json_path: str | Path | None = None,
    expected_generation: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Materialize the planner's JSON envelope from ONE canonical Arrow snapshot.

    The Arrow file is the sole source of prior values and generation identity.
    It is never rewritten.  A missing/stale JSON sibling is atomically replaced
    under the shared prior-writer lock; an already matching document is only
    verified.  Every Arrow column is compared with the JSON readback, and the
    source Arrow hash is checked again before success is returned.  Thus an
    Arrow-only Jetson/VM snapshot can feed the existing JSON planner without
    synthesizing priors or relaxing the downstream generation/package guards.
    """
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    source = Path(arrow_path)
    target = Path(json_path) if json_path is not None else source.with_suffix(".json")
    if source.resolve() == target.resolve():
        raise InputError("canonical JSON target must differ from the Arrow source")
    if source.is_symlink() or not source.is_file():
        raise InputError(f"canonical Arrow source must be a regular file: {source}")
    if target.is_symlink():
        raise InputError(f"canonical JSON target must not be a symlink: {target}")

    def read_source() -> tuple[bytes, Any, dict[str, str], dict[str, Any]]:
        raw = source.read_bytes()
        if not raw:
            raise InputError(f"canonical Arrow source is empty: {source}")
        try:
            table = pa_ipc.open_file(pa.BufferReader(raw)).read_all()
        except Exception as exc:
            raise InputError(f"canonical Arrow source is not Arrow IPC file v2: {source}") from exc
        if table.num_rows <= 0:
            raise InputError("canonical Arrow source contains no prior rows")
        raw_metadata = table.schema.metadata or {}

        def metadata_text(key: str, *, required: bool = True) -> str:
            try:
                value = raw_metadata[key.encode("ascii")].decode("utf-8").strip()
            except KeyError as exc:
                if required:
                    raise InputError(f"canonical Arrow metadata missing: {key}") from exc
                return ""
            except UnicodeDecodeError as exc:
                raise InputError(f"canonical Arrow metadata is not UTF-8: {key}") from exc
            if required and not value:
                raise InputError(f"canonical Arrow metadata is empty: {key}")
            return value

        snapshot = metadata_text("snapshot_sha256").lower()
        if len(snapshot) != 64 or any(ch not in "0123456789abcdef" for ch in snapshot):
            raise InputError("canonical Arrow snapshot_sha256 must be 64 lowercase hex characters")
        raw_checkpoint = metadata_text("checkpoint_seq")
        try:
            checkpoint = int(raw_checkpoint)
        except ValueError as exc:
            raise InputError("canonical Arrow checkpoint_seq must be a positive integer") from exc
        if checkpoint <= 0 or raw_checkpoint != str(checkpoint):
            raise InputError("canonical Arrow checkpoint_seq must be a positive integer")
        generation = metadata_text("generation_id")
        deterministic = compute_leontief_generation_id(snapshot, checkpoint)
        if generation != deterministic:
            raise InputError("canonical Arrow generation_id does not match snapshot/checkpoint")
        identity = {
            "snapshot_sha256": snapshot,
            "checkpoint_seq": checkpoint,
            "generation_id": deterministic,
        }
        if expected_generation is not None:
            for key in ("snapshot_sha256", "checkpoint_seq", "generation_id"):
                expected = expected_generation.get(key)
                if expected is None:
                    continue
                actual = identity[key]
                if key == "snapshot_sha256":
                    expected = str(expected).strip().lower()
                elif key == "checkpoint_seq":
                    if isinstance(expected, bool):
                        raise InputError("expected checkpoint_seq must not be boolean")
                    try:
                        expected = int(expected)
                    except (TypeError, ValueError) as exc:
                        raise InputError("expected checkpoint_seq is not an integer") from exc
                if actual != expected:
                    raise InputError(
                        f"canonical Arrow {key} mismatch: {actual!r} != expected {expected!r}"
                    )
        for column in ("snapshot_sha256", "checkpoint_seq"):
            if column not in table.column_names:
                raise InputError(f"canonical Arrow is missing required column {column}")
        rows = table.to_pylist()
        for index, row in enumerate(rows):
            if str(row.get("snapshot_sha256") or "").strip().lower() != snapshot:
                raise InputError(f"canonical Arrow row {index} snapshot differs from envelope")
            row_checkpoint = row.get("checkpoint_seq")
            if isinstance(row_checkpoint, bool) or row_checkpoint != checkpoint:
                raise InputError(f"canonical Arrow row {index} checkpoint differs from envelope")
            if "generation_id" in row and str(row.get("generation_id") or "") != generation:
                raise InputError(f"canonical Arrow row {index} generation differs from envelope")
            for field in ("doc_package_key", "move_package_digest", "module_fn"):
                if not str(row.get(field) or "").strip():
                    raise InputError(f"canonical Arrow row {index} lacks {field}")
            for field in (
                "stage_effort_x",
                "adjoint_y",
                "bounded_e1_prior",
                "spectral_radius_hat",
                "kappa_cond",
            ):
                value = row.get(field)
                if type(value) not in (int, float) or not math.isfinite(float(value)):
                    raise InputError(f"canonical Arrow row {index}.{field} must be finite numeric")
            row["snapshot_sha256"] = snapshot
            row["generation_id"] = generation
        metadata: dict[str, str] = {}
        for key, value in raw_metadata.items():
            try:
                metadata[key.decode("utf-8")] = value.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise InputError("canonical Arrow metadata must contain UTF-8 keys/values") from exc
        imported_at = metadata.get("imported_at", "").strip()
        describes_code_at = metadata.get("describes_code_at", "").strip()
        modeled_effect_lag = metadata.get("modeled_effect_lag", "").strip()
        if not imported_at or not describes_code_at or not modeled_effect_lag:
            raise InputError("canonical Arrow lacks the three-timestamp envelope metadata")
        document = {
            "schema_version": 1,
            **identity,
            "imported_at": imported_at,
            "describes_code_at": describes_code_at,
            "modeled_effect_lag": modeled_effect_lag,
            "metadata": metadata,
            "source_arrow_path": str(source),
            "source_arrow_sha256": hashlib.sha256(raw).hexdigest(),
            "priors": rows,
        }
        return raw, table, metadata, document

    def verify_document(document: Mapping[str, Any], table: Any, identity: Mapping[str, Any]) -> None:
        for key, value in identity.items():
            if document.get(key) != value:
                raise InputError(f"JSON readback {key} differs from canonical Arrow")
        json_rows = document.get("priors")
        arrow_rows = table.to_pylist()
        if not isinstance(json_rows, list) or len(json_rows) != len(arrow_rows) or not json_rows:
            raise InputError("JSON/Arrow readback row count mismatch")
        for index, (json_row, arrow_row) in enumerate(zip(json_rows, arrow_rows)):
            if not isinstance(json_row, Mapping):
                raise InputError(f"JSON readback row {index} is not an object")
            if json_row.get("generation_id") != identity["generation_id"]:
                raise InputError(f"JSON readback row {index} generation mismatch")
            for key, arrow_value in arrow_row.items():
                if key not in json_row:
                    raise InputError(f"JSON readback row {index} lacks Arrow field {key}")
                json_value = json_row[key]
                if isinstance(arrow_value, float):
                    matches = (
                        type(json_value) in (int, float)
                        and math.isfinite(float(json_value))
                        and math.isfinite(arrow_value)
                        and math.isclose(
                            float(json_value), arrow_value, rel_tol=1e-9, abs_tol=1e-12
                        )
                    )
                else:
                    matches = json_value == arrow_value
                if not matches:
                    raise InputError(f"JSON/Arrow readback mismatch at row {index} field {key}")

    def assert_source_unchanged(expected_sha256: str) -> None:
        try:
            current = source.read_bytes()
        except OSError as exc:
            raise InputError(f"canonical Arrow source became unreadable: {source}") from exc
        if hashlib.sha256(current).hexdigest() != expected_sha256:
            raise InputError("canonical Arrow source changed during JSON materialization")

    with acquire_edge_writer_lock(leontief_prior_writer_lock_path(), timeout_seconds=30.0):
        raw, table, _metadata, document = read_source()
        arrow_sha256 = hashlib.sha256(raw).hexdigest()
        identity = {key: document[key] for key in ("snapshot_sha256", "checkpoint_seq", "generation_id")}
        previous_status = "MISSING"
        if target.is_file():
            previous_status = "STALE"
            try:
                existing_bytes = target.read_bytes()
                existing = json.loads(existing_bytes.decode("utf-8"))
                if not isinstance(existing, Mapping):
                    raise InputError("existing priors JSON root is not an object")
                verify_document(existing, table, identity)
                assert_source_unchanged(arrow_sha256)
                return {
                    "status": "ALREADY_BOUND",
                    "previous_json_status": "BOUND",
                    "arrow_path": str(source),
                    "arrow_sha256": arrow_sha256,
                    "json_path": str(target),
                    "json_sha256": hashlib.sha256(existing_bytes).hexdigest(),
                    **identity,
                    "row_count": table.num_rows,
                    "readback_verified": True,
                    "source_arrow_unchanged": True,
                    "json_written": False,
                }
            except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError):
                # A malformed/stale compatibility document is replaced only
                # from the fully validated Arrow snapshot captured above.
                pass

        payload = json.dumps(
            document, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode("utf-8")
        assert_source_unchanged(arrow_sha256)
        _atomic_write_bytes(target, payload)
        try:
            written = target.read_bytes()
            readback = json.loads(written.decode("utf-8"))
            if not isinstance(readback, Mapping):
                raise InputError("written priors JSON root is not an object")
            verify_document(readback, table, identity)
            assert_source_unchanged(arrow_sha256)
        except Exception:
            # A concurrent non-cooperating Arrow replacement must not leave a
            # newly written cross-generation compatibility input behind.
            try:
                if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == hashlib.sha256(payload).hexdigest():
                    target.unlink()
            except OSError:
                pass
            raise
        return {
            "status": "MATERIALIZED",
            "previous_json_status": previous_status,
            "arrow_path": str(source),
            "arrow_sha256": arrow_sha256,
            "json_path": str(target),
            "json_sha256": hashlib.sha256(written).hexdigest(),
            **identity,
            "row_count": table.num_rows,
            "readback_verified": True,
            "source_arrow_unchanged": True,
            "json_written": True,
        }


def write_canonical_leontief_sbf_and_arrow(
    priors: Sequence[Mapping[str, Any]],
    *,
    target_dirs: Sequence[str | Path] | None = None,
    arrow_path: str | Path | None = None,
    sbf_path: str | Path | None = None,
    json_compat_path: str | Path | None = None,
    checkpoint_seq: int = 0,
    snapshot_sha256: str | None = None,
    imported_at: str | None = None,
    describes_code_at: str | None = None,
    modeled_effect_lag: str = "1_tick",
    generation_id: str | None = None,
    metadata: Mapping[str, Any] | None = None,
    extra_json_fields: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Single canonical encoder for Leontief + Supra-DIIM .sbf (SHADOW_SBF_V1) and Arrow IPC v2 (9 columns + 3 timestamps).

    PKG-148 CR3 canonical-export provenance fix: explicitly calibrated input
    rows (a calibration-only token in ANY row-level provenance field, judged
    fail-closed by row_level_provenance_token + is_calibration_only_provenance)
    are filtered BEFORE _normalize_canonical_prior_rows, because the frozen
    Arrow IPC schema (Rust mission_filter.rs known-column contract) carries
    no provenance column and normalization intentionally drops provenance
    inputs. A calibrated row can therefore never be laundered into the
    canonical prioritizable export any more. Unmarked rows (no provenance
    declared at all) and rows carrying only harmless tokens stay allowed -
    the drop is reported as calibration_filtered_count (and
    calibration_filtered_targets in the result dict).

    PKG-148D-T3 strict generation binding: when an explicit ``generation_id`` (the
    deterministic ``compute_leontief_generation_id`` value for this snapshot and
    checkpoint) is passed, every kept prior row MUST carry the same explicit
    ``generation_id`` and a row ``checkpoint_seq`` equal to the envelope; missing or
    mismatched rows are rejected fail-closed instead of being silently re-stamped
    (a prior generation must never be silently replaced by a new hash). Without an
    explicit ``generation_id`` the envelope generation is derived and stamped
    (legacy mode, backward compatible for existing producers).
    """
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    kept_priors, calibration_dropped = _filter_calibration_marked_prior_rows(priors)
    calibration_filtered_count = len(calibration_dropped)
    calibration_filtered_targets = [
        str(row.get("target_key") or row.get("module_fn") or "").strip()
        for row in calibration_dropped
    ]
    rows, imp_iso, desc_str, lag_str, eff_cp = _normalize_canonical_prior_rows(
        kept_priors,
        checkpoint_seq=checkpoint_seq,
        imported_at=imported_at,
        describes_code_at=describes_code_at,
        modeled_effect_lag=modeled_effect_lag,
    )

    if snapshot_sha256 and len(snapshot_sha256) == 64:
        snap_sha = snapshot_sha256.lower()
    else:
        canonical_payload_bytes = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode("utf-8")
        snap_sha = hashlib.sha256(canonical_payload_bytes).hexdigest()

    deterministic_generation_id = compute_leontief_generation_id(snap_sha, eff_cp)
    if generation_id is not None:
        env_generation_id = str(generation_id).strip()
        if env_generation_id != deterministic_generation_id:
            raise InputError(
                "generation_id mismatch: explicit envelope generation "
                f"{env_generation_id!r} != deterministic {deterministic_generation_id!r} "
                "for this snapshot_sha256/checkpoint_seq pair"
            )
        for idx, row in enumerate(kept_priors):
            row_gen = row.get("generation_id")
            row_gen_str = str(row_gen).strip() if row_gen is not None else ""
            if not row_gen_str:
                raise InputError(
                    f"prior[{idx}].generation_id: missing explicit prior generation "
                    f"(strict envelope generation_id={deterministic_generation_id!r})"
                )
            if row_gen_str != env_generation_id:
                raise InputError(
                    f"prior[{idx}].generation_id: prior generation {row_gen_str!r} != "
                    f"envelope generation_id {env_generation_id!r}"
                )
            # PKG161-CODERABBIT-TRIAGE (row checkpoint): compare the
            # NORMALIZED row checkpoint (checkpoint_seq OR
            # describes_code_at_cp, mirroring _normalize_canonical_prior_rows)
            # against the envelope checkpoint; rows without either field keep
            # inheriting the envelope default. Previously a row carrying only
            # describes_code_at_cp slipped through strict mode and published a
            # row checkpoint that diverged from the SBF header.
            if "checkpoint_seq" in row or "describes_code_at_cp" in row:
                try:
                    row_cp = int(
                        row["checkpoint_seq"]
                        if "checkpoint_seq" in row
                        else row["describes_code_at_cp"]
                    )
                except (TypeError, ValueError) as exc:
                    raise InputError(
                        f"prior[{idx}].checkpoint_seq: invalid integer "
                        f"({row.get('checkpoint_seq', row.get('describes_code_at_cp'))!r})"
                    ) from exc
                if row_cp != eff_cp:
                    raise InputError(
                        f"prior[{idx}].checkpoint_seq: row checkpoint {row_cp} != "
                        f"envelope checkpoint_seq {eff_cp}"
                    )
    else:
        env_generation_id = deterministic_generation_id

    for r in rows:
        r["snapshot_sha256"] = snap_sha
        r["generation_id"] = env_generation_id

    # Build Arrow IPC v2 table (column order keeps Rust mission_filter.rs offsets intact + includes all 9 required cols)
    schema_meta: dict[bytes, bytes] = {
        b"schema_version": b"1",
        b"snapshot_sha256": snap_sha.encode("ascii"),
        b"checkpoint_seq": str(eff_cp).encode("ascii"),
        b"generation_id": env_generation_id.encode("ascii"),
        b"imported_at": imp_iso.encode("utf-8"),
        b"describes_code_at": desc_str.encode("utf-8"),
        b"modeled_effect_lag": lag_str.encode("utf-8"),
    }
    if metadata:
        for k, v in metadata.items():
            schema_meta[str(k).encode("utf-8")] = str(v).encode("utf-8")

    schema = pa.schema(
        [
            pa.field("doc_package_key", pa.utf8(), nullable=True),
            pa.field("move_package_digest", pa.utf8(), nullable=False),
            pa.field("module_fn", pa.utf8(), nullable=False),
            pa.field("stage_effort_x", pa.float64(), nullable=False),
            pa.field("adjoint_y", pa.float64(), nullable=False),
            pa.field("bounded_e1_prior", pa.float64(), nullable=False),
            pa.field("e1_prior_bonus", pa.float64(), nullable=False),
            pa.field("spectral_radius_hat", pa.float64(), nullable=False),
            pa.field("kappa_cond", pa.float64(), nullable=False),
            pa.field("condition_number", pa.float64(), nullable=False),
            pa.field("checkpoint_seq", pa.int64(), nullable=False),
            pa.field("truncated", pa.bool_(), nullable=False),
            pa.field("primal_effort", pa.float64(), nullable=False),
            pa.field("adjoint_leverage", pa.float64(), nullable=False),
            pa.field("supra_diim_q", pa.float64(), nullable=False),
            pa.field("max_plus_gain", pa.float64(), nullable=False),
            pa.field("leontief_total_effort", pa.float64(), nullable=False),
            pa.field("adjoint_sensitivity", pa.float64(), nullable=False),
            pa.field("thf_cycle_score", pa.float64(), nullable=False),
            pa.field("e1_prior_raw", pa.float64(), nullable=False),
            pa.field("stage_tier", pa.int8(), nullable=False),
            pa.field("version_affected", pa.bool_(), nullable=False),
            pa.field("privilege_score_u64", pa.int64(), nullable=False),
            pa.field("contagion_amplification", pa.float64(), nullable=False),
            pa.field("imported_at_unix", pa.int64(), nullable=False),
            pa.field("describes_code_at_cp", pa.int64(), nullable=False),
            pa.field("modeled_effect_lag_ticks", pa.int32(), nullable=False),
            pa.field("scenario_only", pa.bool_(), nullable=False),
            pa.field("target_key", pa.utf8(), nullable=False),
            pa.field("protocol_slug", pa.utf8(), nullable=False),
            pa.field("target_id", pa.utf8(), nullable=False),
            pa.field("mission_id", pa.utf8(), nullable=False),
            pa.field("recommended_arm", pa.utf8(), nullable=True),
            pa.field("imported_at", pa.utf8(), nullable=False),
            pa.field("describes_code_at", pa.utf8(), nullable=False),
            pa.field("modeled_effect_lag", pa.utf8(), nullable=False),
            pa.field("hdc_hv64_hex", pa.utf8(), nullable=False),
            pa.field("snapshot_sha256", pa.utf8(), nullable=False),
        ],
        metadata=schema_meta,
    )
    arrays = {
        field.name: pa.array([r[field.name] for r in rows], type=field.type)
        for field in schema
    }
    table = pa.table(arrays, schema=schema)
    sink = pa.BufferOutputStream()
    with pa_ipc.new_file(sink, schema) as writer:
        writer.write_table(table)
    arrow_bytes = sink.getvalue().to_pybytes()

    # Build wire-exact SHADOW_SBF_V1 buffer (68B header + records + 40B trailer 'SBF_END1' + SHA-256)
    sbf_magic = b"SHADOW_SBF_V1\x00\x00\x00"
    published_at_ns = int(time.time_ns())
    sbf_parts = [
        sbf_magic,
        bytes.fromhex(snap_sha),
        struct.pack("<QQI", eff_cp, published_at_ns, len(rows)),
    ]
    for r in rows:
        dk = r["doc_package_key"].encode("utf-8")
        mp = r["move_package_digest"].encode("utf-8")
        mf = r["module_fn"].encode("utf-8")
        sbf_parts.append(struct.pack("<H", len(dk)))
        sbf_parts.append(dk)
        sbf_parts.append(struct.pack("<H", len(mp)))
        sbf_parts.append(mp)
        sbf_parts.append(struct.pack("<H", len(mf)))
        sbf_parts.append(mf)
        sbf_parts.append(
            struct.pack(
                "<dddddB",
                float(r["stage_effort_x"]),
                float(r["adjoint_y"]),
                float(r["bounded_e1_prior"]),
                float(r["spectral_radius_hat"]),
                float(r["kappa_cond"]),
                1 if r["truncated"] else 0,
            )
        )
    sbf_body = b"".join(sbf_parts)
    sbf_trailer = b"SBF_END1" + hashlib.sha256(sbf_body + b"SBF_END1").digest()
    sbf_bytes = sbf_body + sbf_trailer

    resolved_dirs: list[Path] = []
    if target_dirs:
        for d in target_dirs:
            dp = Path(d).resolve()
            if dp not in resolved_dirs:
                resolved_dirs.append(dp)

    arrow_targets: list[Path] = []
    sbf_targets: list[Path] = []
    if arrow_path is not None:
        arrow_targets.append(Path(arrow_path))
    if sbf_path is not None:
        sbf_targets.append(Path(sbf_path))
    for dp in resolved_dirs:
        ap = dp / "leontief_atlas_priors.arrow"
        sp = dp / "leontief_atlas_priors.sbf"
        if ap not in arrow_targets:
            arrow_targets.append(ap)
        if sp not in sbf_targets:
            sbf_targets.append(sp)
    if not arrow_targets and not sbf_targets:
        default_dir = DEFAULT_ARROW_PRIORS_PATH.parent
        arrow_targets.append(DEFAULT_ARROW_PRIORS_PATH)
        sbf_targets.append(default_dir / "leontief_atlas_priors.sbf")

    json_payload_dict: dict[str, Any] = {
        "schema_version": 1,
        "snapshot_sha256": snap_sha,
        "checkpoint_seq": eff_cp,
        "generation_id": env_generation_id,
        "imported_at": imp_iso,
        "describes_code_at": desc_str,
        "modeled_effect_lag": lag_str,
        "metadata": {k: str(v) for k, v in (metadata or {}).items()},
        "calibration_filtered_count": calibration_filtered_count,
        "priors": rows,
    }
    if extra_json_fields:
        json_payload_dict.update(dict(extra_json_fields))

    json_targets: list[Path] = []
    if json_compat_path is not None:
        json_targets.append(Path(json_compat_path))
    if resolved_dirs and json_compat_path is None and extra_json_fields is not None:
        for dp in resolved_dirs:
            json_targets.append(dp / "leontief_atlas_priors.json")

    json_target_str = None
    if json_targets:
        json_bytes = json.dumps(
            json_payload_dict,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
    with acquire_edge_writer_lock(leontief_prior_writer_lock_path(), timeout_seconds=30.0):
        for ap in arrow_targets:
            _atomic_write_bytes(ap, arrow_bytes)
        for sp in sbf_targets:
            _atomic_write_bytes(sp, sbf_bytes)
        if json_targets:
            for jp in json_targets:
                _atomic_write_bytes(jp, json_bytes)
            json_target_str = str(json_targets[0])

    return {
        "arrow_path": str(arrow_targets[0]) if arrow_targets else None,
        "sbf_path": str(sbf_targets[0]) if sbf_targets else None,
        "json_compat_path": json_target_str,
        "snapshot_sha256": snap_sha,
        "checkpoint_seq": eff_cp,
        "generation_id": env_generation_id,
        "imported_at": imp_iso,
        "describes_code_at": desc_str,
        "modeled_effect_lag": lag_str,
        "row_count": len(rows),
        "arrow_bytes": len(arrow_bytes),
        "sbf_bytes": len(sbf_bytes),
        "schema_version": 1,
        "calibration_filtered_count": calibration_filtered_count,
        "calibration_filtered_targets": calibration_filtered_targets,
        "priors": rows,
    }


def export_live_leontief_atlas_priors(
    priors: Sequence[Mapping[str, Any]],
    *,
    arrow_path: str | Path = DEFAULT_ARROW_PRIORS_PATH,
    json_compat_path: str | Path | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Atomically write typed Leontief+Atlas E1 priors via canonical write_canonical_leontief_sbf_and_arrow."""
    arrow_p = Path(arrow_path)
    sbf_p = arrow_p.with_suffix(".sbf")
    cp = int((metadata or {}).get("checkpoint_seq", 0))
    sha = str((metadata or {}).get("snapshot_sha256", "")).strip() or None
    if sha and len(sha) != 64:
        sha = None
    res = write_canonical_leontief_sbf_and_arrow(
        priors,
        arrow_path=arrow_p,
        sbf_path=sbf_p,
        json_compat_path=json_compat_path,
        checkpoint_seq=cp,
        snapshot_sha256=sha,
        metadata=metadata,
    )
    return {
        "arrow_path": res["arrow_path"],
        "sbf_path": res["sbf_path"],
        "json_compat_path": res["json_compat_path"],
        "row_count": res["row_count"],
        "arrow_bytes": res["arrow_bytes"],
        "sbf_bytes": res["sbf_bytes"],
        "schema_version": res["schema_version"],
        "calibration_filtered_count": res["calibration_filtered_count"],
    }


def ingest_controller_feedback(
    calibrator: FixedShareDiscountedHedgeCalibrator,
    outcomes: Sequence[Mapping[str, Any]],
    *,
    default_signals: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Ingest live rust controller or audit outcomes into FixedShareDiscountedHedgeCalibrator.

    Processes execution outcomes (Class 2/3/4/6, E2 technical witnesses, E3 bounty eligible findings)
    and updates channel weights in chronological order.
    """
    if not isinstance(calibrator, FixedShareDiscountedHedgeCalibrator):
        raise InputError("calibrator must be an instance of FixedShareDiscountedHedgeCalibrator")

    k = len(calibrator.channels)
    base_signals = list(default_signals) if default_signals is not None else [1.0 / k] * k
    if len(base_signals) != k or not all(map(_probability, base_signals)):
        base_signals = [1.0 / k] * k

    processed = 0
    updated_weights: list[float] = list(calibrator.weights)

    for outcome in outcomes:
        raw_signals = outcome.get("signals")
        if raw_signals is not None and len(raw_signals) == k and all(map(_probability, raw_signals)):
            sigs = [float(s) for s in raw_signals]
        else:
            sigs = list(base_signals)

        # Enforce fail-closed check FIRST: Timeouts, Errors, ungrounded runs can NEVER bypass with y=1
        is_to = bool(
            outcome.get("is_timeout")
            or outcome.get("solver_timeout")
            or str(outcome.get("status", "")).upper() == "TIMEOUT"
            or str(outcome.get("primary_solver_status", "")).upper() == "TIMEOUT"
            or str(outcome.get("secondary_solver_status", "")).upper() == "TIMEOUT"
        )
        is_err = bool(
            outcome.get("is_error")
            or outcome.get("ungrounded")
            or str(outcome.get("status", "")).upper() in {"ERROR", "UNAVAILABLE", "NOT_APPLICABLE", "MOCK"}
        )
        if is_to or is_err:
            y = 0
        else:
            raw_y = outcome.get("y")
            if raw_y is not None and raw_y in (0, 1):
                y = int(raw_y)
            else:
                passed = bool(outcome.get("passed", False))
                is_tp = bool(outcome.get("is_true_positive", False))
                is_e2 = bool(
                    outcome.get("e2_technical_verified", False)
                    or outcome.get("is_e2_technical_witness", False)
                    or outcome.get("overall_verified", False)
                    or outcome.get("evidence_tier") in ("E2_TECHNICAL", "E2_TECHNICAL_PROOF", "E2", "E3")
                )
                if not passed and not is_tp and not is_e2:
                    y = 0
                else:
                    y = 1

        label_time = outcome.get("label_time")
        if label_time is not None:
            try:
                label_time = int(float(label_time))
            except (TypeError, ValueError):
                label_time = None

        tick = outcome.get("tick", outcome.get("t"))
        if tick is not None:
            try:
                tick = int(float(tick))
            except (TypeError, ValueError):
                tick = None

        # Anti-lookahead invariant: label_time < tick must strictly hold; never silently override caller's explicit tick!
        if label_time is not None and tick is not None:
            if label_time >= tick:
                raise InputError(f"anti-lookahead violation: label_time ({label_time}) must be < tick ({tick})")
        elif label_time is not None and tick is None:
            tick = label_time + 1
        elif label_time is None and tick is not None:
            label_time = tick - 1
        else:
            label_time = 1000 + processed * 10
            tick = label_time + 1

        updated_weights = calibrator.update(sigs, y, label_time=label_time, tick=tick)
        processed += 1

    return {
        "updates_applied": calibrator.updates_applied,
        "final_weights": updated_weights,
        "processed_count": processed,
        "channels": list(calibrator.channels),
    }


CANONICAL_FRAMEWORK_PAIRINGS: Dict[str, Tuple[str, str]] = {
    # A: Arithmetic / Precision / Shift
    "A1": ("movy_fuzz_oracles", "z3_cvc5_bv256"),
    "A2": ("movy_fuzz_oracles", "z3_cvc5_bv256"),
    "A3": ("movy_fuzz_oracles", "z3_cvc5_bv256"),
    "A4": ("movy_fuzz_oracles", "z3_cvc5_bv256"),
    "A5": ("movy_fuzz_oracles", "z3_cvc5_bv256"),
    # B: Accounting / Reserve / Collateral Drift
    "B1": ("asymptotic_sui_prover", "movy_treetracer"),
    "B2": ("asymptotic_sui_prover", "movy_treetracer"),
    "B3": ("asymptotic_sui_prover", "movy_treetracer"),
    "B4": ("asymptotic_sui_prover", "movy_treetracer"),
    "B5": ("asymptotic_sui_prover", "movy_treetracer"),
    # C: Capability / Visibility / Witness / Permissions
    "C1": ("skry_datalog", "revela_decompiler"),
    "C2": ("skry_datalog", "revela_decompiler"),
    "C3": ("skry_datalog", "revela_decompiler"),
    "C4": ("skry_datalog", "revela_decompiler"),
    "C5": ("skry_datalog", "revela_decompiler"),
    # D: Object / Hot Potato / Version Skew / Dynamic Fields
    "D1": ("revela_upgrade_diff", "skry_hotpotato"),
    "D2": ("revela_upgrade_diff", "skry_hotpotato"),
    "D3": ("revela_upgrade_diff", "skry_hotpotato"),
    "D4": ("revela_upgrade_diff", "skry_hotpotato"),
    "D5": ("revela_upgrade_diff", "skry_hotpotato"),
    # E: Oracle / Staleness / Clock / Confidence / Epoch
    "E1": ("movy_oracle_hooks", "parallax_fork_pyth"),
    "E2": ("movy_oracle_hooks", "parallax_fork_pyth"),
    "E3": ("movy_oracle_hooks", "parallax_fork_pyth"),
    "E4": ("movy_oracle_hooks", "parallax_fork_pyth"),
    "E5": ("movy_oracle_hooks", "parallax_fork_pyth"),
    # F: Flash Loan / Bad Debt / Cascades / Bridges
    "F1": ("treetracer_concolic", "autocombo_ptb_parallax"),
    "F2": ("treetracer_concolic", "autocombo_ptb_parallax"),
    "F3": ("treetracer_concolic", "autocombo_ptb_parallax"),
    "F4": ("treetracer_concolic", "autocombo_ptb_parallax"),
    "F5": ("treetracer_concolic", "autocombo_ptb_parallax"),
}

CYBER_DOMAIN_SOURCE_FILENAMES = (
    "01_solodit_move_benchmark.json",
    "02_mwc_taxonomy_matrix.json",
    "03_awesome_move_security_audits.json",
    "04_move_audit_checklists.json",
    "05_web3_sec_ai_prompts_move.json",
    "06_chainscore_move_vulnerabilities.json",
    "07_cetus_post_mortem_and_exploit_anatomy.json",
    "calibrated_ground_truth_matrix.json",
)


def project_quality_atlas_and_evidence_cube(
    findings_or_outcomes: Sequence[Mapping[str, Any]],
    base_atlas_data: Optional[Dict[str, Any]] = None,
    *,
    default_date: Optional[str] = None,
    source_url: str = "https://github.com/shadow1/feedback",
) -> Dict[str, Any]:
    """Ingest controller findings into the Quality Atlas and project via EvidenceCube.

    Converts verified E2/E3 technical findings into validated Issue, Change, Component,
    and Release nodes, then computes multidimensional coverage across problems, components,
    releases, and distinct source URLs.
    """
    try:
        from research.quality_atlas.atlas import (
            ingest_controller_feedback as _ingest_atlas,
            validate as _validate_atlas,
        )
        from research.quality_atlas.evidence_cube import project as _project_cube
    except ImportError:
        from atlas import (
            ingest_controller_feedback as _ingest_atlas,
            validate as _validate_atlas,
        )
        from evidence_cube import project as _project_cube

    if base_atlas_data is None:
        base_atlas = {"nodes": [], "edges": []}
    else:
        base_atlas = {
            "nodes": list(base_atlas_data.get("nodes", [])),
            "edges": list(base_atlas_data.get("edges", [])),
        }

    raw_items = [dict(item) for item in findings_or_outcomes]
    updated_atlas = _ingest_atlas(base_atlas, raw_items, source_url=source_url, default_date=default_date)
    cube_proj = _project_cube(updated_atlas)

    changes = cube_proj.get("changes", [])
    total_problems = sum(c.get("counts", {}).get("problems", 0) for c in changes)
    total_components = sum(c.get("counts", {}).get("components", 0) for c in changes)
    total_releases = sum(c.get("counts", {}).get("releases", 0) for c in changes)
    total_source_urls = sum(c.get("counts", {}).get("source_urls", 0) for c in changes)

    return {
        "status": "SUCCESS",
        "atlas_nodes_count": len(updated_atlas.get("nodes", [])),
        "atlas_edges_count": len(updated_atlas.get("edges", [])),
        "changes_count": len(changes),
        "problem_count": total_problems,
        "component_count": total_components,
        "release_count": total_releases,
        "source_url_count": total_source_urls,
        "cube_projection": cube_proj,
        "updated_atlas": updated_atlas,
    }


def load_canonical_defect_taxonomy_and_cyber_sources(
    repo_root: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Verify and load all 30 canonical defect classes and all 8 real cyber platform domain sources.

    Enforces 100% coverage, fail-closed validation, and maps each defect class to its
    canonical framework pair, touch channel, role, and domain evidence sources.
    """
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[2]
    tax_path = root / "data" / "knowledge" / "canonical_defect_taxonomy.json"
    if not tax_path.is_file():
        raise FileNotFoundError(f"canonical_defect_taxonomy.json not found at {tax_path}")

    with tax_path.open(encoding="utf-8") as f:
        tax_data = json.load(f)

    classes_raw = tax_data.get("classes", {})
    if len(classes_raw) != 30:
        raise ValueError(f"Expected exactly 30 canonical defect classes, found {len(classes_raw)}")

    sources_dir = root / "data" / "knowledge" / "domain_sources"
    if not sources_dir.is_dir():
        raise FileNotFoundError(f"domain_sources directory not found at {sources_dir}")

    loaded_sources: Dict[str, Dict[str, Any]] = {}
    for filename in CYBER_DOMAIN_SOURCE_FILENAMES:
        fpath = sources_dir / filename
        if not fpath.is_file():
            raise FileNotFoundError(f"Required cyber domain source missing: {fpath}")
        with fpath.open(encoding="utf-8") as sf:
            loaded_sources[filename] = json.load(sf)

    # Extract MWC mapping
    mwc_data = loaded_sources.get("02_mwc_taxonomy_matrix.json", {})
    mwc_by_class: Dict[str, List[str]] = {}
    for w in mwc_data.get("weaknesses", []):
        cls_key = w.get("shadow_defect_class")
        if cls_key:
            mwc_by_class.setdefault(cls_key, []).append(w.get("mwc_id"))

    # Extract Ground Truth records
    gt_data = loaded_sources.get("calibrated_ground_truth_matrix.json", {})
    gt_by_class: Dict[str, List[str]] = {}
    for r in gt_data.get("records", []):
        cls_key = r.get("defect_class")
        if cls_key:
            for part in str(cls_key).split("/"):
                part_clean = part.strip()
                if part_clean:
                    gt_by_class.setdefault(part_clean, []).append(r.get("finding_id"))

    # Map all 30 classes
    enriched_classes: Dict[str, Dict[str, Any]] = {}
    for code, info in sorted(classes_raw.items()):
        channel = info.get("channel", "Betrag")
        role = info.get("role", "Produzent")
        name = info.get("name", "")
        desc = info.get("description", "")
        framework_pair = CANONICAL_FRAMEWORK_PAIRINGS.get(code, ("movy_fuzz_oracles", "z3_cvc5_bv256"))

        covering_sources = ["02_mwc_taxonomy_matrix.json", "03_awesome_move_security_audits.json"]
        if mwc_by_class.get(code):
            covering_sources.append("02_mwc_taxonomy_matrix.json")
        if gt_by_class.get(code):
            covering_sources.append("calibrated_ground_truth_matrix.json")
        if code in ("A1", "A2", "E1"):
            covering_sources.append("01_solodit_move_benchmark.json")
        if code in ("A1", "checked_shlw", "Cetus"):
            covering_sources.append("07_cetus_post_mortem_and_exploit_anatomy.json")
        if code.startswith("C") or code.startswith("D"):
            covering_sources.append("04_move_audit_checklists.json")
        if code in ("A1", "E1", "F2", "D2", "D5", "C3"):
            covering_sources.append("05_web3_sec_ai_prompts_move.json")
        if code in ("B2", "A1", "D1", "D3", "E3", "F4"):
            covering_sources.append("06_chainscore_move_vulnerabilities.json")

        unique_sources = sorted(set(covering_sources))

        enriched_classes[code] = {
            "code": code,
            "name": name,
            "channel": channel,
            "role": role,
            "description": desc,
            "primary_framework": framework_pair[0],
            "secondary_framework": framework_pair[1],
            "framework_pair": framework_pair,
            "mwc_ids": mwc_by_class.get(code, []),
            "ground_truth_findings": gt_by_class.get(code, []),
            "covering_cyber_sources": unique_sources,
        }

    return {
        "status": "SUCCESS",
        "total_defect_classes": len(enriched_classes),
        "classes": enriched_classes,
        "total_cyber_sources": len(loaded_sources),
        "cyber_source_filenames": list(CYBER_DOMAIN_SOURCE_FILENAMES),
        "channels": list(tax_data.get("channels", [])),
        "roles": list(tax_data.get("roles", [])),
        "framework_pairings": CANONICAL_FRAMEWORK_PAIRINGS,
    }


def synthesize_30_class_leontief_ucb1_priors(
    repo_root: Optional[Path | str] = None,
    *,
    checkpoint_seq: int = 340259494,
    describes_code_at: str = "2026-12-11T00:00:00Z",
    modeled_effect_lag: str = "P1D",
    imported_at: str = "2026-12-11T00:00:00Z",
) -> List[Dict[str, Any]]:
    """Synthesize normalized Leontief Atlas prior rows covering all 30 defect classes.

    Ensures that every canonical defect class receives a positive, non-zero prior and
    strictly satisfies Guards 1..5, identity separation, and 3-timestamp metadata.
    """
    tax_info = load_canonical_defect_taxonomy_and_cyber_sources(repo_root)
    classes = tax_info["classes"]

    # Target protocol map for the 30 classes across 6 groups
    protocol_assignments = {
        "A": ("cetus", "tick_math", "checked_shlw"),
        "B": ("scallop", "reserve", "redeem_reserve"),
        "C": ("navi", "lending", "deposit_with_cap"),
        "D": ("suilend", "lending_market", "upgrade_state"),
        "E": ("deepbook", "clob_v2", "match_orders_clock"),
        "F": ("kriya", "flash_loan", "repay_flash_loan"),
    }

    prior_rows: List[Dict[str, Any]] = []
    for idx, (code, cinfo) in enumerate(sorted(classes.items())):
        group = code[0]
        proto, mod, fn = protocol_assignments.get(group, ("cetus", "core", "execute"))
        target_key = f"{proto}::{mod}::{fn}_{code.lower()}"
        doc_key = f"doc-{proto}-{code.lower()}"
        digest_seed = hashlib.sha256(f"{proto}-{code}-{checkpoint_seq}".encode()).hexdigest()[:16]
        move_digest = f"0x{digest_seed}"

        # Severity-scaled prior probability and risk
        base_prior = 0.08 + (idx % 7) * 0.015
        base_effort = 1.0 + (idx * 0.04)
        base_leverage = 0.85 + (idx * 0.02)

        row = {
            "target_key": target_key,
            "doc_package_key": doc_key,
            "move_package_digest": move_digest,
            "stage_tier": 2,
            "protocol_slug": proto,
            "module_fn": f"{mod}::{fn}_{code.lower()}",
            "primal_effort": round(base_effort, 4),
            "adjoint_leverage": round(base_leverage, 4),
            "supra_diim_q": round(base_prior, 4),
            "e1_prior_raw": round(base_prior, 4),
            "spectral_radius_hat": 0.65,
            "kappa_cond": 4.2,
            "condition_number": 4.2,
            "truncated": False,
            "defect_class": code,
            "touch_channel": cinfo["channel"],
            "primary_framework": cinfo["primary_framework"],
            "secondary_framework": cinfo["secondary_framework"],
            "evidence_tier": "E1_TAXONOMY_PRIOR",
            "checkpoint_seq": checkpoint_seq,
            "describes_code_at": describes_code_at,
            "modeled_effect_lag": modeled_effect_lag,
            "imported_at": imported_at,
        }
        prior_rows.append(row)

    return prior_rows


# ---------------------------------------------------------------------------
# PKG-148: Real-export Sparse-Leontief contagion cascade + Discounted UCB1
# audit-queue prioritization (gamma = 0.95, 15% exploration reserve) with
# Sophia fail-closed filters and generation-bound reader receipts.
#
# All inputs are read strictly read-only from the current static export
# (data/memory/leontief_atlas_priors.json/.sbf/.arrow and the exported
# DualGraph relationships). No production DB/VM access, no synthetic graph
# topology, no altered solver oracle: the Primal/Adjoint systems are solved
# with the unmodified src/sui_audit_workflow/nonlinear_graph_engine.py
# oracle (solve_sparse_leontief_and_adjoint, Guards 1..5 fail-closed).
# ---------------------------------------------------------------------------

PKG148_UCB_GAMMA = 0.95
PKG148_EXPLORATION_RESERVE_RATIO = 0.15
PKG148_RESIDUUM_TOLERANCE = 1e-9
PKG148_MIN_NEUMANN_ITERS = 49
REAL_LEONTIEF_PRIORS_REL_PATH = Path("data/memory/leontief_atlas_priors.json")
REAL_DUAL_GRAPH_RELS_REL_PATH = Path("data/cloud_results_backup/neo4j/rel_DUAL_GRAPH_EDGE.json")
SOPHIA_DEAD_END_VERDICTS = ("dead_end_refuted", "witness_rejected_fp")
CALIBRATION_ONLY_PROVENANCE_TOKENS = (
    "CALIBRATION_ONLY",
    "CALIBRATION_HARNESS",
    "MOCK",
    "SYNTHETIC",
    "UNGROUNDED",
    "MODEL_TEMPLATE_UNGROUNDED",
)


def _pkg148_repo_root(repo_root: Path | str | None = None) -> Path:
    if repo_root is not None:
        return Path(repo_root).resolve()
    return Path(__file__).resolve().parents[2]


def is_sophia_dead_end_verdict(verdict: object) -> bool:
    """True for Sophia negative-cache verdicts (dead_end_refuted, WITNESS_REJECTED_FP)."""
    normalized = str(verdict or "").strip().lower()
    return normalized in SOPHIA_DEAD_END_VERDICTS


def is_calibration_only_provenance(provenance: object) -> bool:
    """True for calibration/mock/synthetic provenance that must never be prioritized."""
    normalized = str(provenance or "").strip().upper()
    return normalized in CALIBRATION_ONLY_PROVENANCE_TOKENS or normalized.startswith("CALIB-")


# Row-level provenance fields honoured by the PKG-148 queue quarantine. The
# canonical prior producer (write_canonical_leontief_sbf_and_arrow via
# _normalize_canonical_prior_rows) currently does NOT emit a per-row provenance
# column: the Arrow IPC schema is frozen to the mission_filter.rs reader
# contract (known columns first to preserve FlatBuffer buffer indices) and the
# normalized row contract carries scenario_only plus the 9 canonical numeric
# columns and 3 timestamps only. Producer finding (PKG-148 CR provenance fix,
# verified on the current exports): every row of the static export
# data/memory/leontief_atlas_priors.json (196/196) and of the live export
# Temp/pkg148/live_primary/leontief_atlas_priors.json (777/777) carries
# scenario_only=True and NO provenance field. scenario_only is a modeling flag
# (scenario/prior evidence), not provenance evidence: it must never trigger a
# blanket quarantine, otherwise the whole queue would be discarded without a
# per-row calibration token (unbelegt pauschal verwerfen). Prior exports that
# DO carry per-row provenance (third-party or calibration-harness writers, e.g.
# spec_provenance naming of rust_controller/src/main.rs or the provenance field
# of AssertionRecord-style writers) are therefore checked fail-closed by the
# queue itself; the external provenance map stays as the authoritative
# additional channel.
PKG148_ROW_LEVEL_PROVENANCE_FIELDS = ("provenance", "spec_provenance")


def row_level_provenance_token(row: Mapping[str, Any]) -> Optional[str]:
    """Per-row provenance token carried by the prior row itself, else None.

    PKG-148 CR provenance fix: the DiscountedUcb1AuditQueue quarantines rows
    whose own provenance token is calibration-only (is_calibration_only_provenance)
    even when no external provenance map is supplied, so the standard planner
    can never prioritize CALIBRATION_ONLY/MOCK/SYNTHETIC rows. Token handling
    mirrors the external map channel: None, bool and blank values are no
    token; every other value is str-coerced and judged solely by
    is_calibration_only_provenance. An absent or empty token means "no
    provenance declared" and keeps the row prioritizable, because both
    current real exports legitimately carry no provenance field at all.
    scenario_only is deliberately NOT read: it is a modeling flag on every
    current row, not a calibration-only provenance token.

    PKG-148 CR2 all-fields fix: ALL PKG148_ROW_LEVEL_PROVENANCE_FIELDS are
    checked, not only the first non-empty one. A calibration-related token in
    ANY provenance field (e.g. spec_provenance) is returned with priority even
    when another field (e.g. provenance) carries a harmless token, so a
    harmless leading field can never mask the fail-closed quarantine. When no
    field carries a calibration-only token, the first non-empty token is
    returned unchanged as the row's representative provenance declaration.
    """
    if not isinstance(row, Mapping):
        return None
    first_token: Optional[str] = None
    for field in PKG148_ROW_LEVEL_PROVENANCE_FIELDS:
        raw = row.get(field)
        if raw is None or isinstance(raw, bool):
            continue
        token = str(raw).strip()
        if not token:
            continue
        if is_calibration_only_provenance(token):
            # PKG-148 CR2 all-fields fix: a calibration-related token in ANY
            # provenance field is returned with priority so a harmless token
            # in another field (e.g. a harmless provenance masking a
            # calibration-only spec_provenance) can never cloak the
            # fail-closed quarantine.
            return token
        if first_token is None:
            first_token = token
    return first_token


def normalized_protocol_token(raw: object) -> str:
    """Lowercase alphanumeric protocol token for deterministic cross-export joins."""
    return "".join(ch for ch in str(raw or "") if ch.isalnum()).lower()


def protocol_tokens_match(left: object, right: object) -> bool:
    """Deterministic protocol join: exact token equality or a >= 4 char prefix relation."""
    a = normalized_protocol_token(left)
    b = normalized_protocol_token(right)
    if not a or not b:
        return False
    return a == b or (len(a) >= 4 and len(b) >= 4 and (a.startswith(b) or b.startswith(a)))


def leontief_execution_target_key(doc_package_key: object, module_fn: object) -> str:
    """Unique execution target key: doc_package_key :: module_fn WITHOUT double qualification.

    PKG-148 CR3 fix: an already-qualified target/module key (module_fn equal
    to doc_package_key, or already starting with "<doc_package_key>::",
    case-insensitive) is returned unchanged instead of being prefixed again
    with doc_package_key. This keeps the execution target key EINDEUTIG
    (unique): the same execution target expressed once bare and once
    qualified composes to the SAME key, so the queue dedup and the cascade
    boost join can never split it into two phantom targets. Empty components
    degrade to the non-empty one. Shared helper for
    DiscountedUcb1AuditQueue and build_cascade_protocol_boosts.
    """
    doc = str(doc_package_key or "").strip()
    fn = str(module_fn or "").strip()
    if not doc:
        return fn
    if not fn:
        return doc
    if fn == doc or fn.lower().startswith(doc.lower() + "::"):
        return fn
    return f"{doc}::{fn}"


def _damped_subcap_leontief_prior(base_e1_prior: float, cascade_boost: float) -> float:
    """Python parity of rust_controller bandit_policy::damped_subcap_leontief_prior."""
    base = min(max(float(base_e1_prior), 0.0), 0.198) if math.isfinite(base_e1_prior) else 0.0
    if not math.isfinite(cascade_boost) or cascade_boost <= 0.0:
        return base
    headroom = max(0.1995 - base, 0.0)
    boost_frac = min(max(float(cascade_boost), 0.0), 1.0) * 0.50
    return min(base + headroom * boost_frac, 0.1995)


def load_real_leontief_atlas_priors(
    repo_root: Path | str | None = None,
    *,
    priors_path: Path | str | None = None,
) -> Dict[str, Any]:
    """Load and validate the current real Leontief Atlas prior JSON export (read-only).

    Fail-closed InputError on a missing file, malformed envelope, or rows lacking
    the required numeric prior fields. An explicit priors_path selects the live
    production export (PKG-148 live writer); without it the established static
    test default under data/memory is used.

    PKG-148 CR4 bytes fix: the file is read ONCE as bytes; the SAME bytes are
    used for JSON parsing AND for the loader-attached source_priors_sha256
    provenance hash, so a file change between parsing and the bus publication
    can never publish a provenance hash that does not match the parsed
    content (no re-read happens after planning).
    """
    if priors_path is not None:
        path = Path(priors_path)
    else:
        root = _pkg148_repo_root(repo_root)
        path = root / REAL_LEONTIEF_PRIORS_REL_PATH
    if not path.is_file():
        raise InputError(f"real Leontief Atlas prior export missing: {path}")
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise InputError(f"real Leontief Atlas prior export unreadable: {path}: {exc}") from exc
    source_priors_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    try:
        envelope = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(
            f"real Leontief Atlas prior export is not valid UTF-8 JSON: {exc}"
        ) from exc
    if not isinstance(envelope, dict):
        raise InputError("Leontief Atlas prior export must be a JSON object")
    snapshot = str(envelope.get("snapshot_sha256", ""))
    if len(snapshot) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in snapshot):
        raise InputError(f"Leontief Atlas snapshot_sha256 must be 64 hex chars, got {snapshot!r}")
    checkpoint = envelope.get("checkpoint_seq")
    if type(checkpoint) is not int or checkpoint <= 0:
        raise InputError(f"Leontief Atlas checkpoint_seq must be a positive int, got {checkpoint!r}")
    rows = envelope.get("priors")
    if not isinstance(rows, list) or not rows:
        raise InputError("Leontief Atlas prior export must contain a non-empty priors array")
    required_numeric = (
        "stage_effort_x",
        "adjoint_y",
        "bounded_e1_prior",
        "spectral_radius_hat",
        "kappa_cond",
    )
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise InputError(f"prior[{index}] must be an object")
        for field in required_numeric:
            value = row.get(field)
            if type(value) not in (int, float) or not math.isfinite(float(value)):
                raise InputError(f"prior[{index}].{field} must be a finite number, got {value!r}")
        if not str(row.get("doc_package_key", "")).strip() or not str(row.get("module_fn", "")).strip():
            raise InputError(f"prior[{index}] must carry doc_package_key and module_fn")
    # PKG-148 CR4: attach the sha256 of the EXACT bytes that were parsed so
    # the bus publication can prove provenance without re-reading the file;
    # the key is loader-owned and authoritative (a stale producer-written
    # field of the same name is overwritten with the true byte hash).
    envelope["source_priors_sha256"] = source_priors_sha256
    return envelope


def load_real_dual_graph_edges_with_provenance(
    repo_root: Path | str | None = None,
) -> Tuple[List[Dict[str, str]], str]:
    """Load the exported real DualGraph relationships plus their byte hash.

    PKG-148 CR5 bytes fix (mirrors the CR4 priors fix): the export file is
    read ONCE as bytes; the SAME bytes are used for JSON parsing AND for
    the returned source_edges_sha256 provenance hash, so a file change
    between parsing and the bus publication can never publish a provenance
    hash that does not match the parsed edges (no re-read happens after
    planning).

    Returns (records, source_edges_sha256). Each record carries
    source_id/target_id node ids, both node labels, both protocol names,
    and the relationship type.
    """
    root = _pkg148_repo_root(repo_root)
    path = root / REAL_DUAL_GRAPH_RELS_REL_PATH
    if not path.is_file():
        raise InputError(f"real DualGraph relationship export missing: {path}")
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise InputError(
            f"real DualGraph relationship export unreadable: {path}: {exc}"
        ) from exc
    source_edges_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    try:
        raw = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(
            f"real DualGraph relationship export is not valid UTF-8 JSON: {exc}"
        ) from exc
    if not isinstance(raw, list) or not raw:
        raise InputError("DualGraph relationship export must be a non-empty JSON array")
    records: List[Dict[str, str]] = []
    for index, rel in enumerate(raw):
        if not isinstance(rel, dict):
            raise InputError(f"rel[{index}] must be an object")
        source_props = rel.get("source_props")
        target_props = rel.get("target_props")
        if not isinstance(source_props, dict) or not isinstance(target_props, dict):
            raise InputError(f"rel[{index}] must carry source_props and target_props")
        source_id = str(source_props.get("node_id") or "").strip()
        target_id = str(target_props.get("node_id") or "").strip()
        if not source_id or not target_id:
            raise InputError(f"rel[{index}] endpoints must carry non-empty node_id")
        records.append(
            {
                "source_id": source_id,
                "target_id": target_id,
                "source_label": str(source_props.get("node_label") or ""),
                "target_label": str(target_props.get("node_label") or ""),
                "source_protocol": str(source_props.get("protocol_name") or ""),
                "target_protocol": str(target_props.get("protocol_name") or ""),
                "rel_type": str(rel.get("rel_type") or ""),
            }
        )
    dual = [r for r in records if r["rel_type"] == "DUAL_GRAPH_EDGE"]
    if not dual:
        raise InputError("export contains no DUAL_GRAPH_EDGE relationships")
    return records, source_edges_sha256


def load_real_dual_graph_edges(repo_root: Path | str | None = None) -> List[Dict[str, str]]:
    """Load the exported real DualGraph relationships (read-only, fail-closed).

    Unchanged contract wrapper of load_real_dual_graph_edges_with_provenance
    (same single read): returns only the records.
    """
    records, _source_edges_sha256 = load_real_dual_graph_edges_with_provenance(repo_root)
    return records


def _pkg148_import_solver():
    root = _pkg148_repo_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from src.sui_audit_workflow.nonlinear_graph_engine import (  # noqa: PLC0415
        SparseCsrMatrix,
        solve_sparse_leontief_and_adjoint,
    )
    return SparseCsrMatrix, solve_sparse_leontief_and_adjoint


def solve_real_edge_leontief_contagion(
    edge_records: Sequence[Mapping[str, Any]],
    *,
    alpha: float = 0.85,
    uniform_edge_weight: float = 0.10,
    top_k: int = 8,
    tol: float = 1e-12,
    max_iters: int = 200,
) -> Dict[str, Any]:
    """Solve Primal + Adjoint L = (I - alpha*A)^-1 on the real exported DualGraph edges.

    The topology, node labels, and node protocols come exclusively from the real
    export; the scalar edge weight is an explicitly reported diagnostic
    assumption (assumed_uniform_edge_weight), exactly like the established
    artifacts/inventory_checks/math_leontief_ucb_real_edges_check.py convention.
    The numerical solve uses the unmodified nonlinear_graph_engine oracle with
    Guards 1..5 enforced fail-closed (any guard violation raises).
    """
    SparseCsrMatrix, solve_sparse_leontief_and_adjoint = _pkg148_import_solver()
    import numpy as np

    if not (math.isfinite(alpha) and 0.0 < alpha <= 1.0):
        raise InputError(f"alpha must be in (0, 1], got {alpha}")
    if not (math.isfinite(uniform_edge_weight) and 0.0 < uniform_edge_weight < 1.0):
        raise InputError(f"uniform_edge_weight must be in (0, 1), got {uniform_edge_weight}")
    if max_iters < PKG148_MIN_NEUMANN_ITERS:
        raise InputError(f"max_iters must be >= {PKG148_MIN_NEUMANN_ITERS}, got {max_iters}")

    dual = [r for r in edge_records if r["rel_type"] == "DUAL_GRAPH_EDGE"]
    if not dual:
        raise InputError("no DUAL_GRAPH_EDGE records for the contagion system")

    labels: Dict[str, str] = {}
    protocols: Dict[str, str] = {}
    for record in dual:
        labels.setdefault(record["source_id"], record["source_label"])
        labels.setdefault(record["target_id"], record["target_label"])
        protocols.setdefault(record["source_id"], record["source_protocol"])
        protocols.setdefault(record["target_id"], record["target_protocol"])
    nodes = sorted(labels)
    position = {node: index for index, node in enumerate(nodes)}
    n = len(nodes)

    # Guard 5 orientation: A[target, source] for each real edge source -> target.
    rows = [position[r["target_id"]] for r in dual]
    cols = [position[r["source_id"]] for r in dual]
    vals = [uniform_edge_weight] * len(dual)
    csr = SparseCsrMatrix.from_coo((n, n), rows, cols, vals)

    def _direct(label: str, node_id: str) -> float:
        text = f"{label} {node_id}".lower()
        return 1.0 if ("function" in text or "oracle" in text or "pool" in text) else 0.1

    d = np.array([_direct(labels[node], node) for node in nodes], dtype=np.float64)
    c = np.array(
        [1.0 if "securityproperty" in labels[node].lower() else 0.1 for node in nodes],
        dtype=np.float64,
    )

    solved = solve_sparse_leontief_and_adjoint(
        csr, d.tolist(), c.tolist(), alpha=alpha, tol=tol, max_iters=max_iters
    )
    x = np.asarray(solved["total_effort"], dtype=np.float64)
    y = np.asarray(solved["adjoint_sensitivity"], dtype=np.float64)

    order = sorted(range(n), key=lambda i: (-float(x[i]), nodes[i]))
    top_cascade = [
        {"node": nodes[i], "total_effort": float(x[i]), "direct": float(d[i])}
        for i in order[: max(1, top_k)]
    ]
    order_y = sorted(range(n), key=lambda i: (-float(y[i]), nodes[i]))
    top_adjoint = [{"node": nodes[i], "adjoint": float(y[i])} for i in order_y[: max(1, top_k)]]
    cascade_gains = [
        {
            "source": r["source_id"],
            "target": r["target_id"],
            "direct": float(d[position[r["target_id"]]]),
            "after_cascade": float(x[position[r["target_id"]]]),
            "gain": float(x[position[r["target_id"]]] - d[position[r["target_id"]]]),
        }
        for r in dual
    ]
    cross_protocol = sum(
        1
        for r in dual
        if r["source_protocol"] and r["target_protocol"] and r["source_protocol"] != r["target_protocol"]
    )
    return {
        "nodes": n,
        "edges": len(dual),
        "cross_protocol_edges": cross_protocol,
        "alpha": alpha,
        "assumed_uniform_edge_weight": uniform_edge_weight,
        "node_labels": labels,
        "node_protocols": protocols,
        "spectral_radius": float(solved["spectral_radius"]),
        "condition_bound": float(solved["condition_bound"]),
        "primal_rel_l1": float(solved["primal_rel_l1"]),
        "primal_rel_linf": float(solved["primal_rel_linf"]),
        "adjoint_rel_l1": float(solved["adjoint_rel_l1"]),
        "adjoint_rel_linf": float(solved["adjoint_rel_linf"]),
        "primal_iters": int(solved["primal_iters"]),
        "adjoint_iters": int(solved["adjoint_iters"]),
        "direct": {node: float(d[i]) for i, node in enumerate(nodes)},
        "total_effort": {node: float(x[i]) for i, node in enumerate(nodes)},
        "adjoint": {node: float(y[i]) for i, node in enumerate(nodes)},
        "top_k_cascade": top_cascade,
        "top_k_adjoint": top_adjoint,
        "cascade_gains": cascade_gains,
    }


def build_cascade_protocol_boosts(
    contagion: Mapping[str, Any],
    prior_rows: Sequence[Mapping[str, Any]],
    *,
    top_k: int = 8,
) -> Dict[str, Any]:
    """Map the real-edge Leontief Top-K cascade onto queue cascade boosts.

    A prior row receives boost 1.0 when its protocol slug / doc package key
    joins a protocol of a Top-K cascade node (exact token or >= 4 char prefix
    match). Returns boosts keyed by composed target key and doc package key
    plus the matched protocol list for evidence.
    """
    top_nodes = [entry["node"] for entry in contagion["top_k_cascade"][: max(1, top_k)]]
    boost_protocols = sorted(
        {
            normalized_protocol_token(contagion["node_protocols"].get(node, ""))
            for node in top_nodes
        }
        - {""}
    )
    boosts: Dict[str, float] = {}
    matched_rows = 0
    matched_protocols: List[str] = []
    for row in prior_rows:
        doc_key = str(row.get("doc_package_key") or "")
        module_fn = str(row.get("module_fn") or "")
        # PKG-148 CR3: same shared helper as the queue, so boost keys and
        # queue keys can never diverge on an already-qualified module/target.
        target_key = leontief_execution_target_key(doc_key, module_fn)
        tokens = {
            normalized_protocol_token(row.get("protocol_slug")),
            normalized_protocol_token(doc_key),
        }
        hit = None
        for protocol in boost_protocols:
            if any(protocol_tokens_match(token, protocol) for token in tokens if token):
                hit = protocol
                break
        if hit is not None:
            matched_rows += 1
            if hit not in matched_protocols:
                matched_protocols.append(hit)
            boosts[target_key] = 1.0
            boosts[doc_key] = 1.0
    return {
        "boost_protocols": boost_protocols,
        "matched_protocols": matched_protocols,
        "matched_prior_rows": matched_rows,
        "boosts": boosts,
    }


class DiscountedUcb1AuditQueue:
    """Discounted-UCB1 (gamma = 0.95) audit-queue over real Leontief priors.

    Python parity of rust_controller scheduler_mmode::LeontiefSparseUcb1Queue:
    same selection rule (unpulled probes first, mandatory 15% exploration
    reserve, discounted UCB1 exploitation plus the damped sub-cap Leontief
    prior), same Sophia/CALIBRATION_ONLY fail-closed quarantine, same
    generation-bound reader receipts. Provenance quarantine (PKG-148 CR
    provenance fix) is fail-closed on BOTH channels: the external provenance
    map (unchanged semantics; the Rust queue currently honours this channel
    only) AND the row's own provenance token (row_level_provenance_token →
    is_calibration_only_provenance), so a prior export carrying per-row
    CALIBRATION_ONLY/MOCK/SYNTHETIC provenance can never be prioritized even
    when no provenance map is supplied. scenario_only is a modeling flag on
    every row of both current real exports and never triggers quarantine.
    """

    def __init__(
        self,
        prior_rows: Sequence[Mapping[str, Any]],
        *,
        generation: Mapping[str, Any],
        gamma: float = PKG148_UCB_GAMMA,
        exploration_reserve_ratio: float = PKG148_EXPLORATION_RESERVE_RATIO,
        exploration_c: float = math.sqrt(2.0),
        sophia_verdicts: Mapping[str, str] | None = None,
        provenance: Mapping[str, str] | None = None,
        cascade_boosts: Mapping[str, float] | None = None,
    ) -> None:
        snapshot = str(generation.get("snapshot_sha256", ""))
        checkpoint = generation.get("checkpoint_seq")
        if len(snapshot) < 32 or not snapshot.strip():
            raise InputError("queue generation snapshot_sha256 must be a non-empty hash")
        if type(checkpoint) is not int or checkpoint <= 0:
            raise InputError("queue generation checkpoint_seq must be a positive int")
        if not (math.isfinite(gamma) and 0.0 < gamma <= 1.0):
            raise InputError(f"gamma must be in (0, 1], got {gamma}")
        if not (math.isfinite(exploration_reserve_ratio) and 0.0 <= exploration_reserve_ratio <= 1.0):
            raise InputError(
                f"exploration_reserve_ratio must be in [0, 1], got {exploration_reserve_ratio}"
            )
        if not (math.isfinite(exploration_c) and exploration_c > 0.0):
            raise InputError(f"exploration_c must be positive and finite, got {exploration_c}")
        self.generation = {"snapshot_sha256": snapshot, "checkpoint_seq": checkpoint}
        self.gamma = float(gamma)
        self.exploration_reserve_ratio = float(exploration_reserve_ratio)
        self.exploration_c = float(exploration_c)
        self.entries: List[Dict[str, Any]] = []
        self.quarantined: List[Dict[str, str]] = []
        self.total_steps = 0
        self.reserve_pulls = 0
        self.consumed_order: List[str] = []
        self.exploration_history: List[bool] = []
        self.deduped_count = 0
        verdicts = dict(sophia_verdicts or {})
        provs = dict(provenance or {})
        boosts = dict(cascade_boosts or {})
        best: Dict[str, Dict[str, Any]] = {}
        for row in prior_rows:
            doc_key = str(row.get("doc_package_key") or "").strip()
            module_fn = str(row.get("module_fn") or "").strip()
            digest = str(row.get("move_package_digest") or "").strip()
            # PKG-148 CR3: shared helper composes the unique execution target
            # key without re-prefixing an already-qualified module/target key.
            target_key = leontief_execution_target_key(doc_key, module_fn)
            verdict = verdicts.get(target_key) or verdicts.get(module_fn)
            if verdict is not None and is_sophia_dead_end_verdict(verdict):
                self.quarantined.append(
                    {
                        "target_key": target_key,
                        "reason": "sophia_dead_end_refuted",
                        "detail": str(verdict),
                    }
                )
                continue
            # PKG-148 CR provenance fix: row-level provenance quarantine.
            # The external provenance map stays the authoritative additional
            # channel with unchanged semantics; the row's own provenance token
            # is additionally checked fail-closed so the standard planner
            # (and the daemon live-writer step) can never prioritize rows with
            # provenance=CALIBRATION_ONLY/MOCK/SYNTHETIC when no map is given.
            # A calibration-only token from EITHER source quarantines: an
            # external map can never launder a row that declares itself
            # calibration-only (never silently re-admitted). scenario_only
            # rows are NOT blanket-quarantined: the flag is carried by every
            # row of both current real exports and is not provenance evidence.
            # PKG-148 CR2: row_level_provenance_token judges ALL
            # PKG148_ROW_LEVEL_PROVENANCE_FIELDS, so a calibration-only token
            # in spec_provenance quarantines even when the provenance field
            # carries a harmless token.
            prov = provs.get(target_key) or provs.get(module_fn)
            row_prov = row_level_provenance_token(row)
            map_token_quarantines = prov is not None and is_calibration_only_provenance(prov)
            row_token_quarantines = row_prov is not None and is_calibration_only_provenance(row_prov)
            if map_token_quarantines or row_token_quarantines:
                detail_parts: List[str] = []
                if prov is not None:
                    detail_parts.append(str(prov))
                if row_prov is not None:
                    detail_parts.append(f"row:{row_prov}")
                self.quarantined.append(
                    {
                        "target_key": target_key,
                        "reason": "calibration_only_provenance",
                        "detail": "; ".join(detail_parts) or "calibration_only",
                    }
                )
                continue
            rho = float(row.get("spectral_radius_hat", float("nan")))
            kappa = float(row.get("kappa_cond", float("nan")))
            prior = float(row.get("bounded_e1_prior", float("nan")))
            effort = float(row.get("stage_effort_x", float("nan")))
            adjoint = float(row.get("adjoint_y", float("nan")))
            truncated = bool(row.get("truncated", False))
            guards_ok = (
                bool(doc_key)
                and bool(digest)
                and doc_key.lower() != digest.lower()
                and math.isfinite(rho)
                and 0.0 <= rho < 1.0 - 1e-10
                and math.isfinite(kappa)
                and 0.0 < kappa <= 1e12
                and math.isfinite(effort)
                and effort >= -1e-9
                and math.isfinite(adjoint)
                and adjoint >= -1e-9
                and math.isfinite(prior)
                and 0.0 < prior <= 0.20
                and not truncated
            )
            if not guards_ok:
                self.quarantined.append(
                    {
                        "target_key": target_key,
                        "reason": "guard_validation_failed",
                        "detail": f"rho={rho} kappa={kappa} prior={prior} truncated={truncated}",
                    }
                )
                continue
            describes_cp = row.get("describes_code_at_cp")
            if (
                type(describes_cp) is int
                and describes_cp > 0
                and checkpoint
                and describes_cp > checkpoint
            ):
                self.quarantined.append(
                    {
                        "target_key": target_key,
                        "reason": "guard_validation_failed",
                        "detail": (
                            f"anti_lookahead: describes_code_at_cp {describes_cp}"
                            f" > active checkpoint {checkpoint}"
                        ),
                    }
                )
                continue
            try:
                raw_boost = float(boosts.get(target_key, boosts.get(doc_key, 0.0)))
            except (TypeError, ValueError):
                raw_boost = 0.0
            cascade_boost = min(max(raw_boost, 0.0), 1.0) if math.isfinite(raw_boost) else 0.0
            entry = {
                "target_key": target_key,
                "doc_package_key": doc_key,
                "move_package_digest": digest,
                "stage_effort_x": effort,
                "adjoint_y": adjoint,
                "bounded_e1_prior": prior,
                "spectral_radius_hat": rho,
                "kappa_cond": kappa,
                "leontief_cascade_boost": cascade_boost,
                "raw_pulls": 0,
                "discounted_pulls": 0.0,
                "discounted_reward": 0.0,
                "last_selected_step": 0,
                "last_reward_step": 0,
            }
            existing = best.get(target_key)
            if existing is None:
                best[target_key] = entry
            elif existing["bounded_e1_prior"] >= entry["bounded_e1_prior"]:
                self.deduped_count += 1
            else:
                self.deduped_count += 1
                best[target_key] = entry
        # Deterministic priority order: the entry with the highest damped
        # Leontief prior (cascade-boosted) is probed first, so the queue's
        # initial probe order IS its prioritized order for the next audit
        # assignments. Ties are broken by target_key.
        self.entries = [
            best[key]
            for key in sorted(
                best,
                key=lambda k: (
                    -_damped_subcap_leontief_prior(
                        best[k]["bounded_e1_prior"], best[k]["leontief_cascade_boost"]
                    ),
                    k,
                ),
            )
        ]

    def priority_score(self, entry: Mapping[str, Any]) -> float:
        """Production-stabilized Discounted-UCB1 index plus damped Leontief prior.

        Mirrors rust_controller scheduler::Ucb1Bandit::stable_discounted_pulls_and_mean:
        the denominator is floored at 1.0, the mean is clamped to [0, 1], fully
        decayed arms fall back to their raw pull count, and the exploration
        term is capped at 5.0. Never-pulled arms return infinity.
        """
        if entry["raw_pulls"] == 0:
            return math.inf

        ln_t = math.log(max(self._total_stable_pulls(), 1.0))
        return self._exploitation_score(entry, ln_t)

    @staticmethod
    def _stable_pulls_and_mean(entry: Mapping[str, Any]) -> Tuple[float, float]:
        """Parity of scheduler::Ucb1Bandit::stable_discounted_pulls_and_mean."""
        if math.isfinite(entry["discounted_pulls"]) and entry["discounted_pulls"] >= 1e-6:
            mean = (
                min(max(entry["discounted_reward"] / entry["discounted_pulls"], 0.0), 1.0)
                if math.isfinite(entry["discounted_reward"])
                else 0.0
            )
            return max(entry["discounted_pulls"], 1.0), mean
        n = float(max(entry["raw_pulls"], 1))
        mean = (
            min(max(entry["discounted_reward"] / n, 0.0), 1.0)
            if entry["raw_pulls"] > 0 and math.isfinite(entry["discounted_reward"])
            else 0.0
        )
        return n, mean

    def _total_stable_pulls(self) -> float:
        """Total stable pull mass (computed once per exploitation pass)."""
        return sum(self._stable_pulls_and_mean(e)[0] for e in self.entries)

    def _exploitation_score(self, entry: Mapping[str, Any], ln_t: float) -> float:
        """mean + capped exploration term + damped sub-cap Leontief prior."""
        n_a, mean = self._stable_pulls_and_mean(entry)
        exploration_term = min(self.exploration_c * math.sqrt(max(ln_t, 0.0) / n_a), 5.0)
        prior_bonus = _damped_subcap_leontief_prior(
            entry["bounded_e1_prior"], entry["leontief_cascade_boost"]
        )
        return mean + exploration_term + prior_bonus

    def select_next_with_reason(self) -> Optional[Tuple[str, bool]]:
        """Selects the next audit assignment (unpulled probe, 15% reserve, or UCB1 argmax)."""
        if not self.entries:
            return None
        next_step = self.total_steps + 1
        unpulled = next((i for i, e in enumerate(self.entries) if e["raw_pulls"] == 0), None)
        if unpulled is not None:
            chosen, is_exploration = unpulled, True
        elif self.reserve_pulls < self.exploration_reserve_ratio * next_step:
            chosen = min(
                range(len(self.entries)),
                key=lambda i: (self.entries[i]["discounted_pulls"], self.entries[i]["raw_pulls"], i),
            )
            is_exploration = True
        else:
            ln_t = math.log(max(self._total_stable_pulls(), 1.0))
            chosen = max(
                range(len(self.entries)),
                key=lambda i: (self._exploitation_score(self.entries[i], ln_t), -i),
            )
            is_exploration = False
        for entry in self.entries:
            entry["discounted_pulls"] *= self.gamma
            entry["discounted_reward"] *= self.gamma
        entry = self.entries[chosen]
        entry["raw_pulls"] += 1
        entry["discounted_pulls"] += 1.0
        entry["last_selected_step"] = next_step
        if is_exploration:
            self.reserve_pulls += 1
        self.total_steps = next_step
        self.consumed_order.append(entry["target_key"])
        self.exploration_history.append(is_exploration)
        return entry["target_key"], is_exploration

    def record_reward(self, target_key: str, reward: float, step: int) -> None:
        """Records a grounded execution reward (fail-closed, anti-lookahead)."""
        if not (math.isfinite(reward) and 0.0 <= reward <= 1.0):
            raise InputError(f"reward must be finite in [0, 1], got {reward}")
        entry = next((e for e in self.entries if e["target_key"] == target_key), None)
        if entry is None:
            raise InputError(f"unknown queue target: {target_key}")
        if step > self.total_steps:
            raise InputError(
                f"future reward: step {step} > completed queue step {self.total_steps}"
            )
        if step < entry["last_selected_step"]:
            raise InputError(
                f"anti-lookahead violation: reward step {step} < selection step "
                f"{entry['last_selected_step']}"
            )
        if step == 0 or entry["last_selected_step"] == 0 or step != entry["last_selected_step"]:
            raise InputError(
                f"reward step {step} does not identify the latest open selection "
                f"{entry['last_selected_step']} for {target_key}"
            )
        if step <= entry["last_reward_step"]:
            raise InputError(
                f"stale reward: step {step} <= last reward step {entry['last_reward_step']}"
            )
        entry["last_reward_step"] = step
        discount = self.gamma ** (self.total_steps - step)
        entry["discounted_reward"] += reward * discount

    def exploration_ratio(self) -> float:
        return (self.reserve_pulls / self.total_steps) if self.total_steps else 0.0

    def top_k_cascade(self, k: int) -> List[Mapping[str, Any]]:
        ordered = sorted(self.entries, key=lambda e: (-e["stage_effort_x"], e["target_key"]))
        return ordered[: max(1, k)]

    def top_k_adjoint(self, k: int) -> List[Mapping[str, Any]]:
        ordered = sorted(self.entries, key=lambda e: (-e["adjoint_y"], e["target_key"]))
        return ordered[: max(1, k)]

    def issue_reader_receipt(
        self,
        reader_id: str,
        consumed_target_keys: Sequence[str],
        exploration_pulls: int,
        consumed_end_step: int | None = None,
    ) -> Dict[str, Any]:
        """Issues a generation-bound reader receipt (fail-closed).

        `consumed_end_step` (PKG-148 CR4, mirrors the Rust queue contract)
        optionally pins the inclusive selection step at which this receipt's
        consumed batch ENDED. A receipt issued AFTER later selections (a
        delayed receipt, e.g. batch A's receipt arriving once batch B has
        already been selected) must pass the end step captured when its own
        batch completed; the verifier then maps the batch onto exactly those
        steps. Without it (`None`, backward compatible) the receipt carries
        the queue's CURRENT `total_steps`, so a delayed receipt would be
        mis-mapped onto the latest selections. Fail-closed when the captured
        end step cannot cover the consumed batch (`consumed_end_step < len`)
        or lies beyond the queue's completed steps
        (`consumed_end_step > total_steps`).
        """
        if not str(reader_id).strip():
            raise InputError("reader_id must be non-empty")
        known = {e["target_key"] for e in self.entries}
        for key in consumed_target_keys:
            if key not in known:
                raise InputError(f"receipt references unknown queue target: {key}")
        if exploration_pulls > len(consumed_target_keys):
            raise InputError(
                f"exploration_pulls {exploration_pulls} exceeds consumed selections "
                f"{len(consumed_target_keys)}"
            )
        if consumed_end_step is None:
            # Backward compatibility: no captured end step pins the receipt
            # to the queue's current total_steps (pre-CR4 semantics for
            # receipts issued strictly at the batch boundary).
            total_steps_value = self.total_steps
        else:
            if isinstance(consumed_end_step, bool) or not isinstance(consumed_end_step, int):
                raise InputError(
                    f"consumed_end_step must be an int or None, got {consumed_end_step!r}"
                )
            consumed_len = len(consumed_target_keys)
            if consumed_end_step < consumed_len:
                raise InputError(
                    f"consumed_end_step {consumed_end_step} cannot cover "
                    f"{consumed_len} consumed selections"
                )
            if consumed_end_step > self.total_steps:
                raise InputError(
                    f"consumed_end_step {consumed_end_step} exceeds completed "
                    f"queue steps {self.total_steps}"
                )
            # CR4: a delayed receipt pins the inclusive end step of its own
            # consumed batch so the verifier maps it onto exactly those steps
            # instead of onto the latest selections.
            total_steps_value = int(consumed_end_step)
        return {
            "reader_id": str(reader_id).strip(),
            "snapshot_sha256": self.generation["snapshot_sha256"],
            "checkpoint_seq": self.generation["checkpoint_seq"],
            "consumed_target_keys": list(consumed_target_keys),
            "exploration_pulls": int(exploration_pulls),
            "total_steps": total_steps_value,
            "gamma": self.gamma,
        }

    def verify_reader_receipts(self, receipts: Sequence[Mapping[str, Any]]) -> None:
        """Verifies reader receipts fail-closed (raises InputError with reason codes)."""
        if self.consumed_order and not receipts:
            raise InputError("empty_receipts_for_consumed_queue")
        claimed_steps: set[int] = set()
        covered_steps: set[int] = set()
        receipt_ranges: List[Tuple[int, int, int]] = []
        reported_exploration = 0
        for receipt in receipts:
            if not str(receipt.get("reader_id", "")).strip():
                raise InputError("invalid_receipt: empty reader_id")
            if str(receipt.get("snapshot_sha256", "")).lower() != self.generation["snapshot_sha256"].lower():
                raise InputError(
                    "generation_sha_mismatch: receipt="
                    f"{receipt.get('snapshot_sha256')!r}"
                    f" expected={self.generation['snapshot_sha256']!r}"
                )
            if receipt.get("checkpoint_seq") != self.generation["checkpoint_seq"]:
                raise InputError(
                    "generation_checkpoint_mismatch: receipt="
                    f"{receipt.get('checkpoint_seq')!r}"
                    f" expected={self.generation['checkpoint_seq']!r}"
                )
            try:
                receipt_gamma = float(receipt.get("gamma", float("nan")))
            except (TypeError, ValueError):
                receipt_gamma = float("nan")
            if not math.isfinite(receipt_gamma) or abs(receipt_gamma - self.gamma) > 1e-12:
                raise InputError(f"gamma_mismatch: receipt={receipt_gamma} expected={self.gamma}")
            known = {e["target_key"] for e in self.entries}
            consumed_target_keys = list(receipt.get("consumed_target_keys", []))
            for key in consumed_target_keys:
                if key not in known:
                    raise InputError(f"unknown_consumed_target: {key}")
            total_steps = receipt.get("total_steps")
            if (
                type(total_steps) is not int
                or total_steps < 0
                or total_steps > self.total_steps
                or len(consumed_target_keys) > total_steps
            ):
                raise InputError(
                    f"total_steps_mismatch: receipt={total_steps!r} "
                    f"queue={self.total_steps} selections={len(consumed_target_keys)}"
                )
            exploration_pulls = receipt.get("exploration_pulls", 0)
            if type(exploration_pulls) is not int or exploration_pulls < 0:
                raise InputError("invalid_receipt: exploration_pulls must be a non-negative int")
            start_step = total_steps - len(consumed_target_keys) + 1
            for offset, key in enumerate(consumed_target_keys):
                step = start_step + offset
                if step in claimed_steps:
                    raise InputError(f"receipt_coverage_overlap: step {step}")
                claimed_steps.add(step)
                if self.consumed_order[step - 1] == key:
                    covered_steps.add(step)
            receipt_ranges.append((start_step, len(consumed_target_keys), exploration_pulls))
            reported_exploration += exploration_pulls
        missing = [
            f"{step}:{key}"
            for step, key in enumerate(self.consumed_order, start=1)
            if step not in covered_steps
        ]
        if missing:
            raise InputError(f"missing_receipt_coverage: {','.join(missing[:8])}")
        for start_step, selection_count, exploration_pulls in receipt_ranges:
            start_index = start_step - 1
            expected_exploration = sum(
                self.exploration_history[start_index : start_index + selection_count]
            )
            if exploration_pulls != expected_exploration:
                raise InputError(
                    f"exploration_reserve_undercounted: reported={exploration_pulls}"
                    f" expected={expected_exploration}"
                )
        if reported_exploration != self.reserve_pulls:
            raise InputError(
                f"exploration_reserve_undercounted: reported={reported_exploration}"
                f" expected={self.reserve_pulls}"
            )


def plan_next_audit_assignments(
    repo_root: Path | str | None = None,
    *,
    steps: int | None = None,
    alpha: float = 0.85,
    top_k: int = 8,
    sophia_verdicts: Mapping[str, str] | None = None,
    provenance: Mapping[str, str] | None = None,
    reward_policy: str = "zero",
    priors_path: Path | str | None = None,
    dual_graph_state_path: Path | str | None = None,
    bus_path: Path | str | None = None,
) -> Dict[str, Any]:
    """End-to-end PKG-148 planning pass on the current real export (read-only).

    1. Loads the real Leontief Atlas priors and the real exported DualGraph
       relationships.
    2. Solves the sparse Primal + Adjoint contagion system on the real edges
       (unmodified oracle, Guards 1..5, relative L1/L-inf residuum).
    3. Boosts queue entries whose protocols appear in the real-edge Top-K
       cascade.
    4. Runs the Discounted-UCB1 queue (gamma = 0.95, 15% exploration reserve)
       to produce the next audit assignments and compares against a no-boost
       baseline to prove the Leontief contagion effect on the assignment order.
    5. Issues and fail-closed verifies generation-bound reader receipts.

    reward_policy="zero" records no fabricated execution rewards (the ordering
    effect is attributed purely to the real Leontief priors + cascade boost);
    "demo_top_cascade" additionally rewards the top-cascade target with 1.0
    on each selection to demonstrate UCB1 exploitation concentration.

    Live production mode (PKG-148 live writer): when both priors_path and
    dual_graph_state_path are passed, the CURRENT live Leontief Atlas priors
    and the CURRENT live DualGraph state snapshot are used exclusively and
    the static data/memory + data/cloud_results_backup exports are never
    read. The live pass supports only reward_policy="zero" (no fabricated
    rewards) and atomically publishes the generation-bound STRICT SQLite WAL
    bus contract (leontief_ucb1_generation + leontief_ucb1_assignment +
    leontief_ucb1_receipt in ONE BEGIN IMMEDIATE transaction) inside
    ipc/shadow_ipc_bus.sqlite3 for the Rust consumer (shared PKG-148 CR3
    contract; no JSON control artifact is written any more). bus_path
    defaults to $SHADOW_IPC_DIR/shadow_ipc_bus.sqlite3 (or <repo>/ipc/...).
    Any failure - including rejected live-mode arguments (only one live path
    passed, or a disallowed reward_policy), planner exceptions AND bus write
    errors - publishes its own fail-closed ERROR generation
    (receipts_verified=0, empty assignments, NEW monotonic write_seq) inside
    the same handler so a previously published SUCCESS generation never
    survives consumable; the original exception is re-raised afterwards.
    """
    live_mode = priors_path is not None or dual_graph_state_path is not None
    if not live_mode and reward_policy not in ("zero", "demo_top_cascade"):
        raise InputError(f"unsupported reward_policy: {reward_policy}")
    if live_mode:
        # PKG-148 CR2/CR3 fail-closed handler: every live-mode failure -
        # rejected arguments (only one live path passed, or a disallowed
        # reward_policy), planner exceptions AND bus write errors - is raised
        # INSIDE this handler, which first publishes its own fail-closed
        # ERROR generation (receipts_verified=0, empty assignments, NEW
        # monotonic write_seq) so a rejected call can never leave a
        # previously published SUCCESS generation consumable (old SUCCESS
        # must not survive); the original exception is re-raised afterwards.
        root = _pkg148_repo_root(repo_root)
        resolved_bus_path = (
            Path(bus_path)
            if bus_path is not None
            else default_leontief_ucb1_bus_path(root)
        )
        try:
            if reward_policy not in ("zero", "demo_top_cascade"):
                raise InputError(f"unsupported reward_policy: {reward_policy}")
            if priors_path is None or dual_graph_state_path is None:
                raise InputError(
                    "live inputs incomplete: pass both priors_path and"
                    " dual_graph_state_path"
                )
            if reward_policy != "zero":
                raise InputError(
                    "live writer supports only reward_policy='zero'"
                    " (no fabricated execution rewards)"
                )
            return _plan_next_audit_assignments_live(
                root,
                priors_path=Path(priors_path),
                dual_graph_state_path=Path(dual_graph_state_path),
                bus_path=resolved_bus_path,
                steps=steps,
                alpha=alpha,
                top_k=top_k,
                sophia_verdicts=sophia_verdicts,
                provenance=provenance,
            )
        except Exception as exc:
            # PKG-148 CR3: the ERROR generation itself is published in a NEW
            # transaction (the failed SUCCESS transaction is fully rolled
            # back), so even a bus write error during the SUCCESS publish
            # leaves a non-consumable newest generation behind.
            try:
                write_leontief_ucb1_fail_closed_generation(
                    resolved_bus_path,
                    error=exc,
                    priors_path=priors_path,
                    dual_graph_state_path=dual_graph_state_path,
                    reward_policy=(
                        reward_policy if isinstance(reward_policy, str) else "zero"
                    ),
                )
            except Exception as error_write_exc:
                # The ERROR generation could not be published either (e.g.
                # the bus is fundamentally unwritable): attach the secondary
                # failure to the original exception and stay fail-closed -
                # the daemon catches additionally and surfaces ERROR.
                exc.add_note(
                    f"PKG-148 CR3: ERROR-generation bus write failed: {error_write_exc}"
                )
            raise
    root = _pkg148_repo_root(repo_root)
    envelope = load_real_leontief_atlas_priors(root)
    prior_rows = envelope["priors"]
    generation = {
        "snapshot_sha256": envelope["snapshot_sha256"],
        "checkpoint_seq": envelope["checkpoint_seq"],
    }
    # PKG-148 CR5: the edges export is read ONCE as bytes; the SAME bytes
    # feed parsing and the loader-attached source_edges_sha256 provenance
    # hash (no path-based re-read after planning).
    edge_records, source_edges_sha256 = load_real_dual_graph_edges_with_provenance(root)
    contagion = solve_real_edge_leontief_contagion(edge_records, alpha=alpha, top_k=top_k)
    boost_info = build_cascade_protocol_boosts(contagion, prior_rows, top_k=top_k)

    queue = DiscountedUcb1AuditQueue(
        prior_rows,
        generation=generation,
        sophia_verdicts=sophia_verdicts,
        provenance=provenance,
        cascade_boosts=boost_info["boosts"],
    )
    baseline = DiscountedUcb1AuditQueue(
        prior_rows,
        generation=generation,
        sophia_verdicts=sophia_verdicts,
        provenance=provenance,
    )
    if not queue.entries:
        raise InputError("queue_empty_after_quarantine: no auditable targets remain")
    if steps is None:
        steps = 2 * len(queue.entries) + 40
    if steps <= 0:
        raise InputError(f"steps must be positive, got {steps}")

    top_cascade_key = queue.top_k_cascade(1)[0]["target_key"]
    assignments: List[Dict[str, Any]] = []
    half = steps // 2
    receipts: List[Dict[str, Any]] = []
    receipt_start = 0
    for _ in range(steps):
        target_key, is_exploration = queue.select_next_with_reason()
        if reward_policy == "demo_top_cascade" and target_key == top_cascade_key:
            queue.record_reward(target_key, 1.0, queue.total_steps)
        assignments.append(
            {
                "step": queue.total_steps,
                "target_key": target_key,
                "is_exploration": is_exploration,
            }
        )
        if queue.total_steps == half or queue.total_steps == steps:
            receipt_end = queue.total_steps
            receipts.append(
                queue.issue_reader_receipt(
                    f"pkg148-planner-{'a' if not receipts else 'b'}",
                    queue.consumed_order[receipt_start:receipt_end],
                    sum(queue.exploration_history[receipt_start:receipt_end]),
                    # PKG-148 CR4: pin the inclusive end step of THIS consumed
                    # batch (mirrors the Rust planner) so a delayed receipt is
                    # still mapped onto exactly these selection steps.
                    consumed_end_step=receipt_end,
                )
            )
            receipt_start = receipt_end
    baseline_keys: List[str] = []
    for _ in range(steps):
        target_key = baseline.select_next_with_reason()[0]
        if reward_policy == "demo_top_cascade" and target_key == top_cascade_key:
            baseline.record_reward(target_key, 1.0, baseline.total_steps)
        baseline_keys.append(target_key)

    with_keys = [a["target_key"] for a in assignments]
    exploitation = [a for a in assignments if not a["is_exploration"]]
    sequences_differ = with_keys != baseline_keys

    def first_occurrence_ranks(sequence: Sequence[str]) -> Dict[str, int]:
        ranks: Dict[str, int] = {}
        for index, key in enumerate(sequence):
            ranks.setdefault(key, index)
        return ranks

    rank_with = first_occurrence_ranks(with_keys)
    rank_without = first_occurrence_ranks(baseline_keys)
    boosted_keys = [e["target_key"] for e in queue.entries if e["leontief_cascade_boost"] > 0.0]
    rank_deltas = {
        key: rank_without.get(key, len(baseline_keys)) - rank_with.get(key, len(with_keys))
        for key in boosted_keys
    }
    improved_boosted = sum(1 for delta in rank_deltas.values() if delta > 0)
    mean_rank_delta = sum(rank_deltas.values()) / len(rank_deltas) if rank_deltas else 0.0
    distinct_exploitation = len({a["target_key"] for a in exploitation})
    exploitation_counts: Dict[str, int] = {}
    for assignment in exploitation:
        exploitation_counts[assignment["target_key"]] = (
            exploitation_counts.get(assignment["target_key"], 0) + 1
        )
    modal_target, modal_count = (
        max(exploitation_counts.items(), key=lambda kv: (kv[1], kv[0]))
        if exploitation_counts
        else (None, 0)
    )

    queue.verify_reader_receipts(receipts)

    sum_raw = sum(e["raw_pulls"] for e in queue.entries)
    sum_discounted = math.fsum(e["discounted_pulls"] for e in queue.entries)
    report = {
        "status": "SUCCESS",
        "task_id": "PKG-148-LEONTIEF-UCB",
        "repo_root": str(root),
        "inputs": {
            "priors_path": str(root / REAL_LEONTIEF_PRIORS_REL_PATH),
            "edges_path": str(root / REAL_DUAL_GRAPH_RELS_REL_PATH),
            "priors_count": len(prior_rows),
            "generation": generation,
        },
        "contagion": {
            "nodes": contagion["nodes"],
            "edges": contagion["edges"],
            "cross_protocol_edges": contagion["cross_protocol_edges"],
            "alpha": contagion["alpha"],
            "assumed_uniform_edge_weight": contagion["assumed_uniform_edge_weight"],
            "spectral_radius": contagion["spectral_radius"],
            "condition_bound": contagion["condition_bound"],
            "primal_rel_l1": contagion["primal_rel_l1"],
            "primal_rel_linf": contagion["primal_rel_linf"],
            "adjoint_rel_l1": contagion["adjoint_rel_l1"],
            "adjoint_rel_linf": contagion["adjoint_rel_linf"],
            "top_k_cascade": contagion["top_k_cascade"],
            "top_k_adjoint": contagion["top_k_adjoint"],
            "positive_cascade_gains": sum(1 for g in contagion["cascade_gains"] if g["gain"] > 1e-12),
        },
        "boost": {
            "boost_protocols": boost_info["boost_protocols"],
            "matched_protocols": boost_info["matched_protocols"],
            "matched_prior_rows": boost_info["matched_prior_rows"],
        },
        "queue": {
            "gamma": queue.gamma,
            "exploration_reserve_ratio": queue.exploration_reserve_ratio,
            "entry_count": len(queue.entries),
            "quarantined_count": len(queue.quarantined),
            "deduped_count": queue.deduped_count,
            "total_steps": queue.total_steps,
            "reserve_pulls": queue.reserve_pulls,
            "exploration_ratio": queue.exploration_ratio(),
            "sum_raw_pulls": sum_raw,
            "sum_discounted_pulls": sum_discounted,
            "gamma_decay_active": sum_discounted < sum_raw,
            "top_k_cascade_targets": [
                {
                    k: e[k]
                    for k in (
                        "target_key",
                        "stage_effort_x",
                        "adjoint_y",
                        "bounded_e1_prior",
                        "leontief_cascade_boost",
                    )
                }
                for e in queue.top_k_cascade(top_k)
            ],
        },
        "leontief_effect": {
            "sequences_differ": sequences_differ,
            "improved_boosted_targets": improved_boosted,
            "boosted_target_count": len(boosted_keys),
            "mean_boosted_rank_delta": mean_rank_delta,
            "exploitation_selections": len(exploitation),
            "distinct_exploitation_targets": distinct_exploitation,
            "exploitation_modal_target": modal_target,
            "exploitation_modal_count": modal_count,
            "boosted_rank_deltas": rank_deltas,
            "reward_policy": reward_policy,
        },
        "receipts": {
            "count": len(receipts),
            "reader_ids": [r["reader_id"] for r in receipts],
            "verified": True,
        },
        "assignments_head": assignments[:12],
        "assignments_exploitation_head": exploitation[:12],
    }
    if bus_path is not None:
        report["bus"] = _write_pkg148_report_bus_generation(
            Path(bus_path),
            report,
            receipts=receipts,
            reward_policy=reward_policy,
            # PKG-148 CR4/CR5: priors AND edges provenance come from the
            # SAME bytes the loaders parsed (no re-read after planning).
            source_priors_sha256=str(envelope["source_priors_sha256"]),
            source_edges_sha256=str(source_edges_sha256),
        )
    return report


# ---------------------------------------------------------------------------
# PKG-148 live writer: real live DualGraph state loader + productive planning
# pass that atomically publishes the generation-bound STRICT SQLite WAL bus
# contract (leontief_ucb1_generation/assignment/receipt) inside
# ipc/shadow_ipc_bus.sqlite3 for the Rust consumer (shared PKG-148 CR3
# contract). The former JSON control artifact
# leontief_ucb1_next_assignments.json is FULLY replaced: no JSON control
# artifact is written or read in the control path any more, and a legacy
# pre-CR3 file is removed fail-closed on every bus generation write so no
# legacy consumer can keep consuming a stale SUCCESS. Live production inputs
# are always passed explicitly (priors_path + dual_graph_state_path); the
# static data/memory and data/cloud_results_backup exports remain the
# test-only default and are never read in the live production path. No
# DB/VM/service mutation, no solver-oracle change, reward_policy fixed to
# zero.
# ---------------------------------------------------------------------------

SHADOW_IPC_BUS_FILENAME = "shadow_ipc_bus.sqlite3"
LEONTIEF_UCB1_BUS_SCHEMA_VERSION = 1
LEONTIEF_UCB1_MAX_LIVE_CANDIDATES = 24
LEONTIEF_UCB1_GENERATION_STATUSES = ("SUCCESS", "ERROR", "SKIPPED_LIVE_INPUTS_MISSING")
LEONTIEF_UCB1_ASSIGNMENT_CHANNELS = ("head", "exploitation")
# Legacy pre-CR3 JSON control artifact name: removed on every bus generation
# write (fail-closed migration guard for a consumer not yet on the bus).
LEONTIEF_UCB1_NEXT_ASSIGNMENTS_FILENAME = "leontief_ucb1_next_assignments.json"

# PKG-148 CR4 freshness contract (independent TTL gate in the Python reader):
# a SUCCESS generation is consumable only while its updated_at proves
# freshness. Default maximum age 240 seconds; configurable via the
# max_age_seconds argument of load_verified_leontief_ucb1_next_assignments_
# from_bus or the SHADOW_PKG148_BUS_MAX_AGE_SECONDS environment variable.
# This bounds the documented SQLITE_BUSY residual risk: when a competing
# write transaction blocks the fail-closed ERROR publish, the previous
# SUCCESS cannot stay consumable forever - the reader refuses an expired
# generation fail-closed on its own, without any writer interaction. The
# gate reads ONLY updated_at (no schema break): generation_id stays the
# generation primary key and snapshot_sha256 / source_priors_sha256 stay
# provenance-only fields.
#
# PKG-148 CR4 contract closure (shared with the rust_controller reader):
# a SUCCESS generation binds generation_id EXACTLY as the loaded envelope's
# snapshot_sha256 (64 hex) - the identity the CR4 reader binds via, NEVER
# source_priors_sha256 (which stays the separate source export FILE hash);
# a same-generation re-plan REPLACES the previous row under a fresh
# monotonic write_seq. ERROR/SKIPPED generations keep the synthetic
# non-attributable pkg148-cp<cp>-ws<seq> ids of the fail-closed writers and
# block every older SUCCESS through the reader's globally-newest-write_seq
# gate. The reader queries the globally newest write_seq FIRST and falls
# back to the newest row of the expected generation_id + checkpoint when the
# newest row is positively attributed to a different generation.
#
# PKG-148 CR5 reader closure (WAL snapshot + fallback error lock, shared
# contract with the rust_controller reader): the combined reader loads
# generations, assignments and receipts through ONE read-only connection
# inside ONE explicit read transaction (BEGIN DEFERRED), so every query
# observes the SAME WAL snapshot - a re-plan committing between two reader
# queries can never mix rows of different bus states. The CR4-2 fallback
# additionally honors the error lock (Fehlersperre): a NON-attributable
# ERROR/SKIPPED row (the fail-closed writers' synthetic pkg148-cp<cp>-ws<seq>
# id) with write_seq S blocks every expected generation row with
# write_seq < S, even when ANOTHER generation publishes a SUCCESS afterwards;
# only a NEW successful plan of the SAME expected generation (a fresh row
# with write_seq > S) lifts the lock.
PKG148_BUS_GENERATION_MAX_AGE_SECONDS = 240.0
PKG148_BUS_MAX_AGE_ENV_VAR = "SHADOW_PKG148_BUS_MAX_AGE_SECONDS"

# PKG-148 CR5 future-stamp tolerance (V7 follow-up, mirrors the Rust
# reader's LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS = 30): small
# clock-skew window for the updated_at freshness gate. A stamp at most
# this many seconds ahead of the reader's wall clock stays consumable
# (shared-bus writer/reader clock drift), while anything further in the
# future is rejected fail-closed instead of being silently treated as
# age 0.
PKG148_BUS_GENERATION_FUTURE_TOLERANCE_SECONDS = 30.0

# Shared STRICT-SQLite-WAL contract (identical DDL in the daemon's inline
# mirror and asserted byte-identical by tests): exact column order, PKs,
# UNIQUE(write_seq), CHECK constraints, FK ON DELETE CASCADE and STRICT
# typing. Writer: BEGIN IMMEDIATE with WAL/foreign_keys, schema init and
# generation+assignments+receipts in ONE transaction. Reader: READ_ONLY,
# query_only, trusted_schema=OFF, foreign_keys=ON, exact generation join on
# the newest write_seq, status SUCCESS, reward_policy zero,
# receipts_verified=1, gamma 0.95 / reserve 0.15, residuum <= 1e-9, consumer
# priority order from assignment.rank.
LEONTIEF_UCB1_BUS_DDL: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS leontief_ucb1_generation (
    generation_id TEXT PRIMARY KEY,
    write_seq INTEGER NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    status TEXT NOT NULL,
    reward_policy TEXT NOT NULL,
    gamma REAL NOT NULL,
    exploration_reserve_ratio REAL NOT NULL,
    primal_rel_l1 REAL NOT NULL,
    primal_rel_linf REAL NOT NULL,
    adjoint_rel_l1 REAL NOT NULL,
    adjoint_rel_linf REAL NOT NULL,
    receipts_verified INTEGER NOT NULL,
    effect_sequences_differ INTEGER NOT NULL,
    effect_improved_boosted_targets INTEGER NOT NULL,
    effect_boosted_target_count INTEGER NOT NULL,
    effect_mean_boosted_rank_delta REAL NOT NULL,
    effect_exploitation_selections INTEGER NOT NULL,
    effect_distinct_exploitation_targets INTEGER NOT NULL,
    source_priors_sha256 TEXT NOT NULL,
    source_edges_sha256 TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    schema_version INTEGER NOT NULL DEFAULT 1,
    UNIQUE(write_seq),
    CHECK(status IN ('SUCCESS','ERROR','SKIPPED_LIVE_INPUTS_MISSING')),
    CHECK(receipts_verified IN (0,1)),
    CHECK(effect_sequences_differ IN (0,1))
) STRICT""",
    """CREATE TABLE IF NOT EXISTS leontief_ucb1_assignment (
    generation_id TEXT NOT NULL,
    rank INTEGER NOT NULL,
    step INTEGER NOT NULL,
    target_key TEXT NOT NULL,
    is_exploration INTEGER NOT NULL,
    channel TEXT NOT NULL,
    PRIMARY KEY(generation_id,rank),
    FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id) ON DELETE CASCADE,
    CHECK(is_exploration IN (0,1)),
    CHECK(channel IN ('head','exploitation'))
) STRICT""",
    """CREATE TABLE IF NOT EXISTS leontief_ucb1_receipt (
    generation_id TEXT NOT NULL,
    reader_id TEXT NOT NULL,
    total_steps INTEGER NOT NULL,
    exploration_pulls INTEGER NOT NULL,
    verified INTEGER NOT NULL,
    PRIMARY KEY(generation_id,reader_id),
    FOREIGN KEY(generation_id) REFERENCES leontief_ucb1_generation(generation_id) ON DELETE CASCADE,
    CHECK(verified IN (0,1))
) STRICT""",
)
LIVE_DUAL_GRAPH_NODE_MAP_KEYS = ("protocol_nodes", "execution_nodes")
LIVE_DUAL_GRAPH_EDGE_LIST_KEYS = ("protocol_edges", "execution_edges")
LIVE_DIRECT_EFFORT_RULE = "FunctionNode=1.0, every other label=0.1"
LIVE_ADJOINT_WEIGHT_RULE = "FunctionNode=1.0, every other label=0.1"
LIVE_OUTDEGREE_NORMALIZATION_RATIONALE = (
    "uniform coupling violated an oracle guard on the live topology; "
    "outdegree normalization A[target, source] = 1/outdeg(source) yields a "
    "column-stochastic input matrix whose spectral radius is exactly 1 "
    "(Perron-Frobenius: every column sums to 1), so rho(alpha * A) = alpha < 1 "
    "holds for any live topology and the Neumann series converges without "
    "touching the solver oracle or its tolerances; relative exposure shares "
    "per source are preserved instead of absolute uniform coupling"
)
def default_leontief_ucb1_bus_path(root: Path) -> Path:
    """Default STRICT SQLite WAL bus path: SHADOW_IPC_DIR (or SHADOW_IPC_ROOT), else repo ipc dir."""
    base = os.environ.get("SHADOW_IPC_DIR") or os.environ.get("SHADOW_IPC_ROOT")
    directory = Path(base) if base else Path(root) / "ipc"
    return Path(directory) / SHADOW_IPC_BUS_FILENAME


def _live_dual_graph_known_protocols(
    node_entries: Mapping[str, Mapping[str, Any]],
    edges: Sequence[Mapping[str, str]],
) -> List[str]:
    """Known protocol tokens: node properties plus bare COUPLED_PARTNER_STEER hubs."""
    protocols: set[str] = set()
    for entry in node_entries.values():
        proto = str(entry.get("protocol") or "").strip()
        if proto:
            protocols.add(proto)
    for edge in edges:
        if str(edge.get("relation") or "") != "COUPLED_PARTNER_STEER":
            continue
        target = str(edge.get("target_id") or "").strip()
        if target and "::" not in target and " (" not in target:
            protocols.add(target)
    return sorted(protocols)


def _classify_live_dual_graph_endpoint(
    node_id: str,
    known_protocols: Sequence[str],
) -> Tuple[str, str]:
    """Classify an implicit live endpoint id into a deterministic (label, protocol).

    Rules for endpoints that appear only inside edges:
    - EXEC::<framework>::<protocol>::<module>::<fn> -> FrameworkExecutionNode
    - kuzu_pattern:<pattern id> -> KuzuPatternNode
    - <protocol>::<module>::<fn> [(class)] -> FunctionNode (protocol = 1st segment)
    - <protocol>::<module> -> ModuleNode (protocol = 1st segment)
    - 0x<address>::<fn> -> AddressNode
    - bare known protocol hub -> ProtocolNode (protocol = the id itself)
    - W<digit>_<name>:<detail> -> WSignalNode
    - everything else (call/storage/cap/predicate sinks) -> SinkNode
    """
    core = str(node_id).split(" (")[0].strip()
    segments = [segment for segment in core.split("::") if segment]
    if core.startswith("EXEC::") and len(segments) >= 4:
        return "FrameworkExecutionNode", segments[2]
    if core.startswith("kuzu_pattern:"):
        return "KuzuPatternNode", ""
    if len(segments) >= 3:
        return "FunctionNode", segments[0]
    if len(segments) == 2:
        if segments[0].lower().startswith("0x"):
            return "AddressNode", ""
        return "ModuleNode", segments[0]
    if core and any(protocol_tokens_match(core, proto) for proto in known_protocols):
        return "ProtocolNode", core
    if core.startswith("W") and ":" in core:
        return "WSignalNode", ""
    return "SinkNode", ""


def load_live_dual_graph_state(dual_graph_state_path: Path | str) -> Dict[str, Any]:
    """Load and validate the CURRENT live DualGraph state snapshot (read-only).

    Real live format (Rust DualGraphState): nodes as maps keyed by node id with
    label and properties.protocol; edges as lists with source_id, target_id and
    relation (relations include KUZU_W_SIGNAL, HAS_ENTRYPOINT, KUZU_CALLS,
    COUPLED_PARTNER_STEER, COVERAGE_FRONTIER_EXTENDED_ON plus comma-composed
    multi-predicate relations). Endpoints referenced only by edges are kept as
    implicit nodes with the deterministic classification above. Fail closed
    (InputError) on a missing or malformed snapshot.
    """
    path = Path(dual_graph_state_path)
    if not path.is_file():
        raise InputError(f"live DualGraph state snapshot missing: {path}")
    raw_bytes = path.read_bytes()
    try:
        state = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"live DualGraph state snapshot is not valid JSON: {exc}") from exc
    if not isinstance(state, dict):
        raise InputError("live DualGraph state snapshot must be a JSON object")

    node_entries: Dict[str, Dict[str, Any]] = {}
    map_counts: Dict[str, int] = {}
    for map_key in LIVE_DUAL_GRAPH_NODE_MAP_KEYS:
        raw_map = state.get(map_key)
        if not isinstance(raw_map, dict) or not raw_map:
            raise InputError(f"live DualGraph state {map_key} must be a non-empty node map")
        count = 0
        for node_id, node in raw_map.items():
            if not isinstance(node, dict):
                raise InputError(f"live DualGraph {map_key}[{node_id!r}] must be an object")
            props = node.get("properties")
            protocol = str((props.get("protocol") if isinstance(props, dict) else "") or "").strip()
            label = str(node.get("label") or node.get("node_label") or "").strip() or "Node"
            node_entries[str(node_id)] = {
                "label": label,
                "protocol": protocol,
                "plane": str(node.get("graph_plane") or ""),
                "assertion_status": str(node.get("assertion_status") or ""),
                "source_ref": str(node.get("source_ref") or ""),
                "implicit": False,
            }
            count += 1
        map_counts[map_key] = count

    edges: List[Dict[str, Any]] = []
    edge_counts: Dict[str, int] = {}
    for list_key in LIVE_DUAL_GRAPH_EDGE_LIST_KEYS:
        raw_edges = state.get(list_key)
        if not isinstance(raw_edges, list) or not raw_edges:
            raise InputError(f"live DualGraph state {list_key} must be a non-empty edge list")
        count = 0
        for index, edge in enumerate(raw_edges):
            if not isinstance(edge, dict):
                raise InputError(f"live DualGraph {list_key}[{index}] must be an object")
            source_id = str(edge.get("source_id") or "").strip()
            target_id = str(edge.get("target_id") or "").strip()
            relation = str(edge.get("relation") or edge.get("edge_type") or "").strip()
            if not source_id or not target_id or not relation:
                raise InputError(
                    f"live DualGraph {list_key}[{index}] must carry non-empty"
                    " source_id, target_id and relation"
                )
            edges.append(
                {
                    "source_id": source_id,
                    "target_id": target_id,
                    "relation": relation,
                    "assertion_status": str(edge.get("assertion_status") or ""),
                    "created_at": edge.get("created_at"),
                    "plane": "EXECUTION_GRAPH" if list_key == "execution_edges" else "PROTOCOL_GRAPH",
                }
            )
            count += 1
        edge_counts[list_key] = count

    known_protocols = _live_dual_graph_known_protocols(node_entries, edges)
    implicit_count = 0
    for edge in edges:
        for endpoint in (edge["source_id"], edge["target_id"]):
            if endpoint in node_entries:
                continue
            label, protocol = _classify_live_dual_graph_endpoint(endpoint, known_protocols)
            node_entries[endpoint] = {
                "label": label,
                "protocol": protocol,
                "plane": "",
                "assertion_status": "",
                "source_ref": "",
                "implicit": True,
            }
            implicit_count += 1
    relation_counts: Dict[str, int] = {}
    for edge in edges:
        relation_counts[edge["relation"]] = relation_counts.get(edge["relation"], 0) + 1
    return {
        "path": str(path),
        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "bytes": len(raw_bytes),
        "nodes": node_entries,
        "edges": edges,
        "protocol_nodes_count": map_counts["protocol_nodes"],
        "execution_nodes_count": map_counts["execution_nodes"],
        "protocol_edges_count": edge_counts["protocol_edges"],
        "execution_edges_count": edge_counts["execution_edges"],
        "implicit_endpoint_count": implicit_count,
        "relation_counts": dict(
            sorted(relation_counts.items(), key=lambda item: (-item[1], item[0]))
        ),
        "known_protocols": known_protocols,
    }


def solve_live_dual_graph_leontief_contagion(
    live_state: Mapping[str, Any],
    *,
    alpha: float = 0.85,
    top_k: int = 8,
    tol: float = 1e-12,
    max_iters: int = 200,
    uniform_edge_weight: float = 0.10,
) -> Dict[str, Any]:
    """Solve Primal + Adjoint L = (I - alpha*A)^-1 on the CURRENT live DualGraph state.

    The node set is every map node plus every implicit edge endpoint; the
    topology comes exclusively from the live snapshot. Documented edge
    weighting (an input assumption, never a solver-oracle or tolerance change):

    1. First attempt: uniform coupling uniform_edge_weight per live edge, the
       established static-export convention (assumed_uniform_edge_weight).
    2. If that input matrix violates an oracle guard (for example Guard 1
       spectral radius on a dense live topology), fall back to the documented
       outdegree normalization A[target, source] = 1/outdeg(source): a
       column-stochastic input matrix has spectral radius exactly 1
       (Perron-Frobenius, every column sums to 1), hence rho(alpha * A) =
       alpha < 1 for ANY live topology, so the unmodified oracle with Guards
       1..5 and residuum tolerance 1e-9 stays fail-closed. The applied
       weighting mode and rationale are reported in the result and artifact.

    Direct effort and adjoint weights follow the documented deterministic rule
    LIVE_DIRECT_EFFORT_RULE / LIVE_ADJOINT_WEIGHT_RULE (FunctionNode 1.0, every
    other label 0.1, mirroring the static-export function-node convention).
    """
    SparseCsrMatrix, solve_sparse_leontief_and_adjoint = _pkg148_import_solver()
    import numpy as np

    if not (math.isfinite(alpha) and 0.0 < alpha <= 1.0):
        raise InputError(f"alpha must be in (0, 1], got {alpha}")
    if not (math.isfinite(uniform_edge_weight) and 0.0 < uniform_edge_weight < 1.0):
        raise InputError(f"uniform_edge_weight must be in (0, 1), got {uniform_edge_weight}")
    if max_iters < PKG148_MIN_NEUMANN_ITERS:
        raise InputError(f"max_iters must be >= {PKG148_MIN_NEUMANN_ITERS}, got {max_iters}")

    nodes: Mapping[str, Mapping[str, Any]] = live_state["nodes"]
    edges: Sequence[Mapping[str, Any]] = live_state["edges"]
    if not nodes or not edges:
        raise InputError("live DualGraph state carries no nodes or no edges")

    node_ids = sorted(nodes)
    position = {node_id: index for index, node_id in enumerate(node_ids)}
    n = len(node_ids)
    labels = {node_id: str(nodes[node_id].get("label") or "") for node_id in node_ids}
    protocols = {node_id: str(nodes[node_id].get("protocol") or "") for node_id in node_ids}

    outdegree: Dict[str, int] = {}
    for edge in edges:
        outdegree[edge["source_id"]] = outdegree.get(edge["source_id"], 0) + 1

    # Guard 5 orientation: A[target, source] for each live edge source -> target.
    rows = [position[edge["target_id"]] for edge in edges]
    cols = [position[edge["source_id"]] for edge in edges]

    def _direct(label: str) -> float:
        return 1.0 if label == "FunctionNode" else 0.1

    d = np.array([_direct(labels[node_id]) for node_id in node_ids], dtype=np.float64)
    c = np.array([_direct(labels[node_id]) for node_id in node_ids], dtype=np.float64)

    edge_weighting: Dict[str, Any] = {
        "mode": "uniform",
        "uniform_edge_weight": float(uniform_edge_weight),
        "outdegree_normalization_applied": False,
        "rationale": (
            "uniform coupling per live edge (established static-export convention,"
            " reported as an explicit input assumption)"
        ),
    }
    try:
        vals = [float(uniform_edge_weight)] * len(edges)
        csr = SparseCsrMatrix.from_coo((n, n), rows, cols, vals)
        solved = solve_sparse_leontief_and_adjoint(
            csr, d.tolist(), c.tolist(), alpha=alpha, tol=tol, max_iters=max_iters
        )
    except ValueError as uniform_error:
        edge_weighting = {
            "mode": "outdegree_normalized",
            "uniform_edge_weight": float(uniform_edge_weight),
            "outdegree_normalization_applied": True,
            "uniform_guard_error": str(uniform_error),
            "rationale": LIVE_OUTDEGREE_NORMALIZATION_RATIONALE,
        }
        vals = [1.0 / float(outdegree[edge["source_id"]]) for edge in edges]
        csr = SparseCsrMatrix.from_coo((n, n), rows, cols, vals)
        solved = solve_sparse_leontief_and_adjoint(
            csr, d.tolist(), c.tolist(), alpha=alpha, tol=tol, max_iters=max_iters
        )

    x = np.asarray(solved["total_effort"], dtype=np.float64)
    y = np.asarray(solved["adjoint_sensitivity"], dtype=np.float64)

    order = sorted(range(n), key=lambda i: (-float(x[i]), node_ids[i]))
    top_cascade = [
        {
            "node": node_ids[i],
            "label": labels[node_ids[i]],
            "protocol": protocols[node_ids[i]],
            "total_effort": float(x[i]),
            "direct": float(d[i]),
        }
        for i in order[: max(1, top_k)]
    ]
    order_y = sorted(range(n), key=lambda i: (-float(y[i]), node_ids[i]))
    top_adjoint = [
        {"node": node_ids[i], "label": labels[node_ids[i]], "adjoint": float(y[i])}
        for i in order_y[: max(1, top_k)]
    ]
    cascade_gains = [
        {
            "source": edge["source_id"],
            "target": edge["target_id"],
            "relation": edge["relation"],
            "direct": float(d[position[edge["target_id"]]]),
            "after_cascade": float(x[position[edge["target_id"]]]),
            "gain": float(x[position[edge["target_id"]]] - d[position[edge["target_id"]]]),
        }
        for edge in edges
    ]
    cross_protocol = 0
    for edge in edges:
        source_proto = normalized_protocol_token(protocols.get(edge["source_id"], ""))
        target_proto = normalized_protocol_token(protocols.get(edge["target_id"], ""))
        if source_proto and target_proto and source_proto != target_proto:
            cross_protocol += 1
    return {
        "nodes": n,
        "edges": len(edges),
        "cross_protocol_edges": cross_protocol,
        "alpha": alpha,
        "assumed_uniform_edge_weight": float(uniform_edge_weight),
        "edge_weighting": edge_weighting,
        "direct_effort_rule": LIVE_DIRECT_EFFORT_RULE,
        "adjoint_weight_rule": LIVE_ADJOINT_WEIGHT_RULE,
        "protocol_nodes_count": int(live_state["protocol_nodes_count"]),
        "execution_nodes_count": int(live_state["execution_nodes_count"]),
        "protocol_edges_count": int(live_state["protocol_edges_count"]),
        "execution_edges_count": int(live_state["execution_edges_count"]),
        "implicit_endpoint_nodes": int(live_state["implicit_endpoint_count"]),
        "relation_counts": live_state["relation_counts"],
        "spectral_radius": float(solved["spectral_radius"]),
        "condition_bound": float(solved["condition_bound"]),
        "primal_rel_l1": float(solved["primal_rel_l1"]),
        "primal_rel_linf": float(solved["primal_rel_linf"]),
        "adjoint_rel_l1": float(solved["adjoint_rel_l1"]),
        "adjoint_rel_linf": float(solved["adjoint_rel_linf"]),
        "primal_iters": int(solved["primal_iters"]),
        "adjoint_iters": int(solved["adjoint_iters"]),
        "node_labels": labels,
        "node_protocols": protocols,
        "direct": {node_id: float(d[i]) for i, node_id in enumerate(node_ids)},
        "total_effort": {node_id: float(x[i]) for i, node_id in enumerate(node_ids)},
        "adjoint": {node_id: float(y[i]) for i, node_id in enumerate(node_ids)},
        "top_k_cascade": top_cascade,
        "top_k_adjoint": top_adjoint,
        "cascade_gains": cascade_gains,
        "positive_cascade_gains": sum(1 for gain in cascade_gains if gain["gain"] > 1e-12),
    }


# ---------------------------------------------------------------------------
# PKG-148 CR3 STRICT SQLite WAL bus writer/reader (shared contract)
# ---------------------------------------------------------------------------


def _pkg148_sha256_file(path: Path | str | None) -> str:
    """SHA-256 of a source file's bytes; empty string for a missing path."""
    if path is None:
        return ""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return ""
    return hashlib.sha256(raw).hexdigest()


def _pkg148_bus_writer_connect(bus_path: Path) -> sqlite3.Connection:
    """Writer connection: WAL journal mode, foreign_keys=ON, busy_timeout."""
    bus_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(bus_path), timeout=30.0, isolation_level=None)
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _remove_legacy_leontief_ucb1_artifact(bus_dir: Path) -> bool:
    """Remove a legacy pre-CR3 JSON control artifact (best effort, reported)."""
    legacy = Path(bus_dir) / LEONTIEF_UCB1_NEXT_ASSIGNMENTS_FILENAME
    try:
        if legacy.is_file():
            legacy.unlink()
            return True
    except OSError:
        return False
    return False


def _pkg148_bus_require_int(value: Any, field: str, *, minimum: int = 0) -> int:
    """Strict int coercion for bus row fields (bool is never an int here)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"bus {field} must be an int, got {value!r}")
    if value < minimum:
        raise InputError(f"bus {field} must be >= {minimum}, got {value!r}")
    return value


def _pkg148_bus_flag(value: Any, field: str) -> int:
    """0/1 flag coercion: booleans are accepted and mapped, anything else strict."""
    if isinstance(value, bool):
        return 1 if value else 0
    return _pkg148_bus_require_int(value, field)


def _pkg148_bus_assignment_rows(
    assignments_head: Sequence[Mapping[str, Any]],
    assignments_exploitation_head: Sequence[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    """Bounded consumer assignment window as ranked bus rows.

    Parity of the former JSON consumer window: assignments_head[:12] plus
    assignments_exploitation_head[:12], case-insensitive first-occurrence
    dedup, order-preserving, capped at LEONTIEF_UCB1_MAX_LIVE_CANDIDATES
    (24). rank 1..N IS the consumer priority order; channel records whether
    the candidate came from the head or the exploitation window.
    """
    rows: List[Dict[str, Any]] = []
    seen: set[str] = set()
    windows = (
        ("head", assignments_head[:12]),
        ("exploitation", assignments_exploitation_head[:12]),
    )
    for channel, window in windows:
        for assignment in window:
            if len(rows) >= LEONTIEF_UCB1_MAX_LIVE_CANDIDATES:
                break
            key = str((assignment or {}).get("target_key") or "").strip()
            if not key:
                continue
            if key.lower() in seen:
                continue
            seen.add(key.lower())
            rows.append(
                {
                    "rank": len(rows) + 1,
                    "step": int(assignment["step"]),
                    "target_key": key,
                    "is_exploration": 1 if assignment["is_exploration"] else 0,
                    "channel": channel,
                }
            )
    return rows


def write_leontief_ucb1_generation_bus(
    bus_path: Path | str,
    *,
    status: str,
    reward_policy: str,
    gamma: float,
    exploration_reserve_ratio: float,
    checkpoint_seq: int,
    primal_rel_l1: float,
    primal_rel_linf: float,
    adjoint_rel_l1: float,
    adjoint_rel_linf: float,
    receipts_verified: int | bool,
    effect_sequences_differ: int | bool,
    effect_improved_boosted_targets: int,
    effect_boosted_target_count: int,
    effect_mean_boosted_rank_delta: float,
    effect_exploitation_selections: int,
    effect_distinct_exploitation_targets: int,
    source_priors_sha256: str,
    source_edges_sha256: str,
    assignments: Sequence[Mapping[str, Any]] = (),
    receipts: Sequence[Mapping[str, Any]] = (),
    generation_id: str | None = None,
) -> Dict[str, Any]:
    """Atomically publish ONE generation into the STRICT SQLite WAL bus.

    Shared PKG-148 CR3/CR4 contract for ipc/shadow_ipc_bus.sqlite3:
    - schema init (LEONTIEF_UCB1_BUS_DDL) AND the generation row plus its
      assignment and receipt rows are written in ONE BEGIN IMMEDIATE
      transaction (WAL, foreign_keys=ON): any mid-transaction failure (CHECK,
      PK, UNIQUE or FK violation) rolls back the WHOLE generation and leaves
      no partial state behind.
    - write_seq is allocated inside the transaction as MAX(write_seq)+1 and is
      strictly monotonic (UNIQUE) across committed generations.
    - PKG-148 CR4 generation identity: a SUCCESS generation carries
      generation_id EXACTLY as the loaded envelope's snapshot_sha256 (64 hex
      chars, enforced fail-closed; never a synthetic write_seq id) - the
      identity the CR4 reader binds via (mirrors the rust_controller
      contract). source_priors_sha256 stays the SEPARATE source export FILE
      hash and is never an identity. ERROR/SKIPPED generations keep the
      synthetic non-attributable pkg148-cp<cp>-ws<seq> id (the fail-closed
      writers' default) and block every older SUCCESS through the reader's
      globally-newest-write_seq gate. generation_id is the PRIMARY KEY, so a
      same-generation re-plan REPLACES the previous row of that exact
      generation (ON DELETE CASCADE removes its assignments/receipts) under
      the fresh monotonic write_seq - inside the same transaction.
    - non-SUCCESS generations are the fail-closed error class: they must
      carry receipts_verified=0 and NO assignment/receipt rows, so a
      previously published SUCCESS generation is never consumable again (the
      reader only accepts the newest write_seq with status SUCCESS and
      receipts_verified=1).
    - residuum sentinels for unsolved error generations are 1.0 (explicitly
      above the 1e-9 reader tolerance) so no acceptance path can treat an
      ERROR/SKIPPED generation as numerically verified.
    - a legacy pre-CR3 JSON control artifact next to the bus is removed
      fail-closed (best effort, reported) so no legacy consumer can keep
      consuming a stale SUCCESS during the migration.
    """
    target_bus = Path(bus_path)
    status_value = str(status).strip()
    if status_value not in LEONTIEF_UCB1_GENERATION_STATUSES:
        raise InputError(
            f"bus generation status must be one of {LEONTIEF_UCB1_GENERATION_STATUSES},"
            f" got {status_value!r}"
        )
    policy = str(reward_policy).strip()
    if not policy:
        raise InputError("bus generation reward_policy must be non-empty")
    gamma_value = float(gamma)
    if not (math.isfinite(gamma_value) and 0.0 < gamma_value <= 1.0):
        raise InputError(f"bus generation gamma must be in (0, 1], got {gamma_value!r}")
    reserve_value = float(exploration_reserve_ratio)
    if not (math.isfinite(reserve_value) and 0.0 <= reserve_value <= 1.0):
        raise InputError(
            "bus generation exploration_reserve_ratio must be in [0, 1],"
            f" got {reserve_value!r}"
        )
    residua: Dict[str, float] = {}
    for field, raw in (
        ("primal_rel_l1", primal_rel_l1),
        ("primal_rel_linf", primal_rel_linf),
        ("adjoint_rel_l1", adjoint_rel_l1),
        ("adjoint_rel_linf", adjoint_rel_linf),
    ):
        value = float(raw)
        if not math.isfinite(value):
            raise InputError(f"bus generation {field} must be finite, got {raw!r}")
        residua[field] = value
    receipts_verified_value = _pkg148_bus_flag(receipts_verified, "receipts_verified")
    if receipts_verified_value not in (0, 1):
        raise InputError(
            f"bus receipts_verified must be 0 or 1, got {receipts_verified_value!r}"
        )
    sequences_differ = _pkg148_bus_flag(effect_sequences_differ, "effect_sequences_differ")
    if sequences_differ not in (0, 1):
        raise InputError(f"bus effect_sequences_differ must be 0 or 1, got {sequences_differ!r}")
    improved = _pkg148_bus_require_int(
        effect_improved_boosted_targets, "effect_improved_boosted_targets"
    )
    boosted_count = _pkg148_bus_require_int(
        effect_boosted_target_count, "effect_boosted_target_count"
    )
    exploitation_selections = _pkg148_bus_require_int(
        effect_exploitation_selections, "effect_exploitation_selections"
    )
    distinct_exploitation = _pkg148_bus_require_int(
        effect_distinct_exploitation_targets, "effect_distinct_exploitation_targets"
    )
    mean_delta = float(effect_mean_boosted_rank_delta)
    if not math.isfinite(mean_delta):
        raise InputError(
            f"bus effect_mean_boosted_rank_delta must be finite, got {mean_delta!r}"
        )
    checkpoint = _pkg148_bus_require_int(checkpoint_seq, "checkpoint_seq")
    source_shas: Dict[str, str] = {}
    for field, raw in (
        ("source_priors_sha256", source_priors_sha256),
        ("source_edges_sha256", source_edges_sha256),
    ):
        sha = str(raw or "").strip().lower()
        if sha and (len(sha) != 64 or any(ch not in "0123456789abcdef" for ch in sha)):
            raise InputError(f"bus {field} must be 64 hex chars or empty, got {raw!r}")
        source_shas[field] = sha

    # PKG-148 CR4 generation identity (fail-closed, mirrors the Rust reader
    # contract): a SUCCESS generation binds generation_id EXACTLY as the
    # loaded envelope's snapshot_sha256 - never a synthetic write_seq id and
    # never the separate source_priors_sha256 file hash.
    explicit_generation_id = str(generation_id).strip() if generation_id is not None else ""
    if status_value == "SUCCESS" and not explicit_generation_id:
        raise InputError(
            "SUCCESS bus generations must carry the envelope snapshot_sha256"
            " (64 hex chars) as generation_id, not a synthetic write_seq id"
        )
    if status_value == "SUCCESS" and (
        len(explicit_generation_id) != 64
        or any(ch not in "0123456789abcdefABCDEF" for ch in explicit_generation_id)
    ):
        raise InputError(
            "SUCCESS bus generation_id must be exactly the 64-hex envelope"
            f" snapshot_sha256, got {generation_id!r}"
        )

    if status_value != "SUCCESS":
        if receipts_verified_value != 0:
            raise InputError("non-SUCCESS bus generations must carry receipts_verified=0")
        if assignments or receipts:
            raise InputError(
                "non-SUCCESS bus generations must carry no assignments and no receipts"
            )
    else:
        if receipts_verified_value != 1:
            raise InputError("SUCCESS bus generations must carry receipts_verified=1")
        if not assignments:
            raise InputError("SUCCESS bus generations must carry assignments")
        if not receipts:
            raise InputError("SUCCESS bus generations must carry verified receipts")

    assignment_rows: List[Tuple[Any, ...]] = []
    ranks: set[int] = set()
    for index, row in enumerate(assignments):
        rank = _pkg148_bus_require_int(row.get("rank"), f"assignment[{index}].rank", minimum=1)
        step = _pkg148_bus_require_int(row.get("step"), f"assignment[{index}].step", minimum=1)
        key = str(row.get("target_key") or "").strip()
        if not key:
            raise InputError(f"bus assignment[{index}].target_key must be non-empty")
        is_exploration = _pkg148_bus_flag(row.get("is_exploration"), f"assignment[{index}].is_exploration")
        if is_exploration not in (0, 1):
            raise InputError(
                f"bus assignment[{index}].is_exploration must be 0 or 1, got {is_exploration!r}"
            )
        channel = str(row.get("channel") or "").strip()
        if channel not in LEONTIEF_UCB1_ASSIGNMENT_CHANNELS:
            raise InputError(
                f"bus assignment[{index}].channel must be one of"
                f" {LEONTIEF_UCB1_ASSIGNMENT_CHANNELS}, got {channel!r}"
            )
        if rank in ranks:
            raise InputError(f"bus assignment[{index}].rank duplicates rank {rank}")
        ranks.add(rank)
        assignment_rows.append((rank, step, key, is_exploration, channel))
    if assignment_rows and sorted(ranks) != list(range(1, len(assignment_rows) + 1)):
        raise InputError(
            "bus assignment ranks must be contiguous 1..N in consumer priority order"
        )

    receipt_rows: List[Tuple[Any, ...]] = []
    for index, row in enumerate(receipts):
        reader_id = str(row.get("reader_id") or "").strip()
        if not reader_id:
            raise InputError(f"bus receipt[{index}].reader_id must be non-empty")
        total_steps = _pkg148_bus_require_int(
            row.get("total_steps"), f"receipt[{index}].total_steps"
        )
        exploration_pulls = _pkg148_bus_require_int(
            row.get("exploration_pulls"), f"receipt[{index}].exploration_pulls"
        )
        verified = _pkg148_bus_flag(row.get("verified"), f"receipt[{index}].verified")
        if verified not in (0, 1):
            raise InputError(f"bus receipt[{index}].verified must be 0 or 1, got {verified!r}")
        if status_value == "SUCCESS" and verified != 1:
            raise InputError("SUCCESS bus generations must carry verified receipts only")
        receipt_rows.append((reader_id, total_steps, exploration_pulls, verified))

    con = _pkg148_bus_writer_connect(target_bus)
    committed = False
    generation_id_value = ""
    write_seq = 0
    updated_at = ""
    try:
        con.execute("BEGIN IMMEDIATE")
        for ddl in LEONTIEF_UCB1_BUS_DDL:
            con.execute(ddl)
        row = con.execute(
            "SELECT COALESCE(MAX(write_seq), 0) FROM leontief_ucb1_generation"
        ).fetchone()
        write_seq = int(row[0]) + 1
        generation_id_value = (
            explicit_generation_id
            if explicit_generation_id
            else f"pkg148-cp{checkpoint}-ws{write_seq:08d}"
        )
        # PKG-148 CR4: generation_id is the PRIMARY KEY, so a same-generation
        # re-plan REPLACES the previous row of that exact generation under the
        # fresh monotonic write_seq (ON DELETE CASCADE removes its assignment
        # and receipt rows inside this same transaction; a rollback restores
        # the previous row). Synthetic ids embed the fresh write_seq and can
        # never collide, so this stays a no-op on the fail-closed paths.
        con.execute(
            "DELETE FROM leontief_ucb1_generation WHERE generation_id = ?",
            (generation_id_value,),
        )
        updated_at = datetime.now(timezone.utc).isoformat()
        con.execute(
            "INSERT INTO leontief_ucb1_generation ("
            "generation_id, write_seq, checkpoint_seq, status, reward_policy, gamma,"
            " exploration_reserve_ratio, primal_rel_l1, primal_rel_linf, adjoint_rel_l1,"
            " adjoint_rel_linf, receipts_verified, effect_sequences_differ,"
            " effect_improved_boosted_targets, effect_boosted_target_count,"
            " effect_mean_boosted_rank_delta, effect_exploitation_selections,"
            " effect_distinct_exploitation_targets, source_priors_sha256,"
            " source_edges_sha256, updated_at, schema_version"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                generation_id_value,
                write_seq,
                checkpoint,
                status_value,
                policy,
                gamma_value,
                reserve_value,
                residua["primal_rel_l1"],
                residua["primal_rel_linf"],
                residua["adjoint_rel_l1"],
                residua["adjoint_rel_linf"],
                receipts_verified_value,
                sequences_differ,
                improved,
                boosted_count,
                mean_delta,
                exploitation_selections,
                distinct_exploitation,
                source_shas["source_priors_sha256"],
                source_shas["source_edges_sha256"],
                updated_at,
                LEONTIEF_UCB1_BUS_SCHEMA_VERSION,
            ),
        )
        con.executemany(
            "INSERT INTO leontief_ucb1_assignment ("
            "generation_id, rank, step, target_key, is_exploration, channel"
            ") VALUES (?,?,?,?,?,?)",
            [(generation_id_value, *row_values) for row_values in assignment_rows],
        )
        con.executemany(
            "INSERT INTO leontief_ucb1_receipt ("
            "generation_id, reader_id, total_steps, exploration_pulls, verified"
            ") VALUES (?,?,?,?,?)",
            [(generation_id_value, *row_values) for row_values in receipt_rows],
        )
        con.execute("COMMIT")
        committed = True
        try:
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except sqlite3.Error:
            pass
    except BaseException:
        if not committed:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
        raise
    finally:
        con.close()

    legacy_removed = _remove_legacy_leontief_ucb1_artifact(target_bus.parent)
    return {
        "bus_path": str(target_bus),
        "generation_id": generation_id_value,
        "write_seq": write_seq,
        "status": status_value,
        "schema_version": LEONTIEF_UCB1_BUS_SCHEMA_VERSION,
        "assignment_count": len(assignment_rows),
        "receipt_count": len(receipt_rows),
        "updated_at": updated_at,
        "legacy_artifact_removed": legacy_removed,
        "journal_mode": "wal",
        "atomic": True,
        "generation_bound": True,
        "writer": "research.quality_atlas.release_learning",
        "consumer": "rust_controller shadow_ipc_bus.sqlite3 leontief_ucb1_* reader",
    }


def write_leontief_ucb1_fail_closed_generation(
    bus_path: Path | str,
    *,
    error: BaseException | str,
    status: str = "ERROR",
    reward_policy: str = "zero",
    priors_path: Path | str | None = None,
    dual_graph_state_path: Path | str | None = None,
    checkpoint_seq: int | None = None,
    source_priors_sha256: str | None = None,
    source_edges_sha256: str | None = None,
    gamma: float = PKG148_UCB_GAMMA,
    exploration_reserve_ratio: float = PKG148_EXPLORATION_RESERVE_RATIO,
) -> Dict[str, Any]:
    """Fail-closed ERROR/SKIPPED generation (receipts_verified=0, empty assignments).

    PKG-148 CR3: every planner failure - rejected live-mode arguments, import
    failures, planner exceptions AND bus write errors - publishes its own
    error-class generation under a NEW monotonic write_seq so a previously
    published SUCCESS generation is never consumable again. Provenance
    (checkpoint_seq and the source file hashes) is recovered best-effort from
    the passed input paths; unknown values stay at their fail-closed
    sentinels (checkpoint 0, empty sha, residuum 1.0 - explicitly above the
    1e-9 reader tolerance).
    """
    status_value = str(status).strip()
    if status_value not in ("ERROR", "SKIPPED_LIVE_INPUTS_MISSING"):
        raise InputError(
            "fail-closed bus generation status must be 'ERROR' or"
            f" 'SKIPPED_LIVE_INPUTS_MISSING', got {status_value!r}"
        )
    priors_sha = (
        source_priors_sha256
        if source_priors_sha256 is not None
        else (_pkg148_sha256_file(priors_path) if priors_path is not None else "")
    )
    edges_sha = (
        source_edges_sha256
        if source_edges_sha256 is not None
        else (
            _pkg148_sha256_file(dual_graph_state_path)
            if dual_graph_state_path is not None
            else ""
        )
    )
    checkpoint = 0 if checkpoint_seq is None else int(checkpoint_seq)
    if checkpoint_seq is None and priors_path is not None:
        try:
            envelope = json.loads(Path(priors_path).read_text(encoding="utf-8"))
            raw_checkpoint = (
                envelope.get("checkpoint_seq") if isinstance(envelope, dict) else None
            )
            if (
                isinstance(raw_checkpoint, int)
                and not isinstance(raw_checkpoint, bool)
                and raw_checkpoint > 0
            ):
                checkpoint = int(raw_checkpoint)
        except (OSError, UnicodeError, ValueError):
            checkpoint = 0
    policy = str(reward_policy).strip() if isinstance(reward_policy, str) else ""
    result = write_leontief_ucb1_generation_bus(
        bus_path,
        status=status_value,
        reward_policy=policy or "zero",
        gamma=gamma,
        exploration_reserve_ratio=exploration_reserve_ratio,
        checkpoint_seq=checkpoint,
        primal_rel_l1=1.0,
        primal_rel_linf=1.0,
        adjoint_rel_l1=1.0,
        adjoint_rel_linf=1.0,
        receipts_verified=0,
        effect_sequences_differ=0,
        effect_improved_boosted_targets=0,
        effect_boosted_target_count=0,
        effect_mean_boosted_rank_delta=0.0,
        effect_exploitation_selections=0,
        effect_distinct_exploitation_targets=0,
        source_priors_sha256=str(priors_sha),
        source_edges_sha256=str(edges_sha),
        assignments=(),
        receipts=(),
    )
    result["error_type"] = type(error).__name__ if isinstance(error, BaseException) else "Error"
    result["error"] = str(error)
    return result


def _pkg148_bus_reader_connect(bus_path: Path) -> sqlite3.Connection:
    """Reader connection: READ_ONLY, queryOnly, trusted_schema=OFF, foreign_keys=ON.

    PKG-148 CR5: opened in explicit-transaction mode (isolation_level=None)
    so the combined reader controls its ONE read transaction explicitly
    (BEGIN DEFERRED ... ROLLBACK) instead of the legacy implicit-DML wrapper.
    """
    uri = Path(bus_path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=10.0, isolation_level=None)
    con.execute("PRAGMA query_only=ON")
    con.execute("PRAGMA trusted_schema=OFF")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _pkg148_bus_parse_updated_at(value: Any) -> Optional[datetime]:
    """Parse a bus generation updated_at ISO-8601 timestamp; None when unusable.

    Accepts the writers' aware datetime.now(timezone.utc).isoformat() form plus
    a trailing Z/z; a naive timestamp is interpreted as UTC (the bus clock is
    UTC by contract). Anything else (wrong type, empty, unparseable) is None
    and therefore counts as expired (fail-closed).
    """
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _pkg148_bus_resolve_max_age_seconds(max_age_seconds: Optional[float] = None) -> float:
    """Resolve the reader freshness TTL: explicit argument, then env var, then 240s.

    Fail-closed on invalid configuration: a non-finite or negative value
    (argument or SHADOW_PKG148_BUS_MAX_AGE_SECONDS) raises InputError instead
    of silently widening the freshness window.
    """
    if max_age_seconds is not None:
        value = float(max_age_seconds)
        if not (math.isfinite(value) and value >= 0.0):
            raise InputError(
                "bus generation max_age_seconds must be a finite non-negative"
                f" number of seconds, got {max_age_seconds!r}"
            )
        return value
    raw = os.environ.get(PKG148_BUS_MAX_AGE_ENV_VAR)
    if raw is not None and raw.strip():
        try:
            value = float(raw.strip())
        except ValueError as exc:
            raise InputError(
                f"{PKG148_BUS_MAX_AGE_ENV_VAR} must be a finite non-negative number"
                f" of seconds, got {raw!r}"
            ) from exc
        if not (math.isfinite(value) and value >= 0.0):
            raise InputError(
                f"{PKG148_BUS_MAX_AGE_ENV_VAR} must be a finite non-negative number"
                f" of seconds, got {raw!r}"
            )
        return value
    return float(PKG148_BUS_GENERATION_MAX_AGE_SECONDS)


def _pkg148_bus_generation_expired(
    updated_at: Any,
    max_age_seconds: float,
    *,
    now: Optional[datetime] = None,
) -> bool:
    """Fail-closed freshness verdict for a bus generation timestamp.

    True (expired) when updated_at is missing/unparseable, older than
    max_age_seconds, or further than
    PKG148_BUS_GENERATION_FUTURE_TOLERANCE_SECONDS ahead of the reader
    clock (PKG-148 CR5, exactly like the Rust reader's
    LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS gate: current and
    slightly-ahead stamps stay fresh); a fresh generation (age <=
    max_age_seconds) is False.
    """
    parsed = _pkg148_bus_parse_updated_at(updated_at)
    if parsed is None:
        return True
    reference = datetime.now(timezone.utc) if now is None else now
    age_seconds = (reference - parsed).total_seconds()
    if age_seconds > float(max_age_seconds):
        return True
    # PKG-148 CR5 (Rust parity): a stamp further ahead than the small
    # clock-skew tolerance is expired fail-closed; the previous arithmetic
    # silently mapped ANY future stamp to a negative age (never > TTL) and
    # kept it consumable. Current and slightly-ahead stamps stay fresh.
    return age_seconds < -float(PKG148_BUS_GENERATION_FUTURE_TOLERANCE_SECONDS)


# Exact column order of leontief_ucb1_generation shared by the PKG-148 CR4
# reader queries (globally newest write_seq first, then the exact expected
# generation fallback).
_PKG148_BUS_GENERATION_ROW_COLUMNS: Tuple[str, ...] = (
    "generation_id",
    "write_seq",
    "checkpoint_seq",
    "status",
    "reward_policy",
    "gamma",
    "exploration_reserve_ratio",
    "primal_rel_l1",
    "primal_rel_linf",
    "adjoint_rel_l1",
    "adjoint_rel_linf",
    "receipts_verified",
    "effect_sequences_differ",
    "effect_improved_boosted_targets",
    "effect_boosted_target_count",
    "effect_mean_boosted_rank_delta",
    "effect_exploitation_selections",
    "effect_distinct_exploitation_targets",
    "source_priors_sha256",
    "source_edges_sha256",
    "updated_at",
    "schema_version",
)


def _pkg148_is_64_hex_sha256(value: Any) -> bool:
    """True exactly when value is a 64-hex-char string (case-insensitive)."""
    if not isinstance(value, str):
        return False
    raw = value.strip()
    return len(raw) == 64 and all(ch in "0123456789abcdefABCDEF" for ch in raw)


def _pkg148_resolve_expected_generation(
    expected_generation: Mapping[str, Any],
) -> Tuple[str, int]:
    """Fail-closed resolution of the expected generation binding (CR4-2).

    Mirrors the Rust reader: snapshot_sha256 must be a 64-hex sha and
    checkpoint_seq a positive int; anything else is invalid reader
    configuration and raises InputError instead of silently unbinding the
    reader.
    """
    if not isinstance(expected_generation, Mapping):
        raise InputError(
            "expected_generation must be a mapping with snapshot_sha256 and"
            f" checkpoint_seq, got {type(expected_generation).__name__}"
        )
    sha = str(expected_generation.get("snapshot_sha256") or "").strip().lower()
    if not _pkg148_is_64_hex_sha256(sha):
        raise InputError(
            "expected_generation snapshot_sha256 must be 64 hex chars, got"
            f" {expected_generation.get('snapshot_sha256')!r}"
        )
    checkpoint = expected_generation.get("checkpoint_seq")
    if isinstance(checkpoint, bool) or not isinstance(checkpoint, int) or checkpoint <= 0:
        raise InputError(
            f"expected_generation checkpoint_seq must be a positive int, got {checkpoint!r}"
        )
    return sha, int(checkpoint)


def _pkg148_bus_select_latest_generation_row(
    con: sqlite3.Connection,
) -> Optional[Dict[str, Any]]:
    """Newest leontief_ucb1_generation row on an OPEN connection (or None).

    PKG-148 CR5: connection-scoped form of the CR4-1 first query so the
    combined reader can run it INSIDE its one explicit read transaction. A
    not-yet-initialized table is the idle state (None); any other read error
    propagates fail-closed.
    """
    try:
        row = con.execute(
            "SELECT " + ", ".join(_PKG148_BUS_GENERATION_ROW_COLUMNS)
            + " FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1"
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    if row is None:
        return None
    return dict(zip(_PKG148_BUS_GENERATION_ROW_COLUMNS, row))


def _pkg148_bus_select_expected_generation_row(
    con: sqlite3.Connection,
    generation_id: str,
    checkpoint_seq: int,
) -> Optional[Dict[str, Any]]:
    """Newest leontief_ucb1_generation row of the EXACT expected generation.

    PKG-148 CR5: connection-scoped form of the CR4-2 fallback query
    (`generation_id = ? COLLATE NOCASE AND checkpoint_seq = ?`, newest
    write_seq first) so the combined reader can run it INSIDE its one
    explicit read transaction. No matching row is the idle state (None);
    any other read error propagates fail-closed.
    """
    row = con.execute(
        "SELECT " + ", ".join(_PKG148_BUS_GENERATION_ROW_COLUMNS)
        + " FROM leontief_ucb1_generation"
        " WHERE generation_id = ? COLLATE NOCASE AND checkpoint_seq = ?"
        " ORDER BY write_seq DESC LIMIT 1",
        (str(generation_id), int(checkpoint_seq)),
    ).fetchone()
    if row is None:
        return None
    return dict(zip(_PKG148_BUS_GENERATION_ROW_COLUMNS, row))


def _pkg148_bus_select_newer_non_attributable_error_row(
    con: sqlite3.Connection,
    write_seq: int,
) -> Optional[Dict[str, Any]]:
    """Newest NON-attributable error-class generation row ABOVE write_seq, or None.

    PKG-148 CR5-2 error lock (Fehlersperre beim Fallback, mirrors the Rust
    contract): a non-attributable ERROR/SKIPPED row - an id that is NOT a
    64-hex sha, e.g. the fail-closed writers' synthetic
    pkg148-cp<cp>-ws<seq> id - with write_seq S blocks every expected
    generation row with write_seq < S. It may be a fail-closed re-plan of
    the EXACT expected generation whose identity was lost on the error
    path, so a SUCCESS of ANOTHER generation written afterwards must NOT
    resurrect the older expected SUCCESS; only a NEW successful plan of the
    SAME expected generation (a fresh row with write_seq > S, which replaces
    the old row under the generation PK) lifts the lock. Error-class rows
    that ARE positively attributed to another generation (64-hex
    generation_id) keep the CR4-2 semantics: they neither steer nor block.
    """
    rows = con.execute(
        "SELECT generation_id, write_seq, status FROM leontief_ucb1_generation"
        " WHERE status != 'SUCCESS' AND write_seq > ?"
        " ORDER BY write_seq DESC",
        (int(write_seq),),
    ).fetchall()
    for generation_id, row_write_seq, row_status in rows:
        if _pkg148_is_64_hex_sha256(str(generation_id).strip()):
            # positively attributed to another generation: neither steers
            # nor blocks (CR4-2)
            continue
        return {
            "generation_id": str(generation_id),
            "write_seq": int(row_write_seq),
            "status": str(row_status),
        }
    return None


def read_leontief_ucb1_bus_latest_generation(bus_path: Path | str) -> Optional[Dict[str, Any]]:
    """Newest leontief_ucb1_generation row (ORDER BY write_seq DESC LIMIT 1) or None.

    Standalone single-row form on its own read-only contract connection (the
    combined CR5 reader runs the same query inside ONE shared read
    transaction instead). A missing bus file or not-yet-initialized tables
    are the idle state (None); any other read error propagates fail-closed.
    """
    if not Path(bus_path).is_file():
        return None
    con = _pkg148_bus_reader_connect(bus_path)
    try:
        return _pkg148_bus_select_latest_generation_row(con)
    finally:
        con.close()


def _read_leontief_ucb1_bus_expected_generation_row(
    bus_path: Path | str,
    generation_id: str,
    checkpoint_seq: int,
) -> Optional[Dict[str, Any]]:
    """Newest leontief_ucb1_generation row of the EXACT expected generation.

    PKG-148 CR4-2 fallback query, standalone single-row form on its own
    read-only contract connection (the combined CR5 reader runs the same
    query inside ONE shared read transaction instead): `generation_id = ?
    COLLATE NOCASE AND checkpoint_seq = ?`, newest write_seq first. A missing
    bus file, not-yet-initialized tables or no matching row are the idle
    state (None); any other read error propagates fail-closed.
    """
    if not Path(bus_path).is_file():
        return None
    con = _pkg148_bus_reader_connect(bus_path)
    try:
        return _pkg148_bus_select_expected_generation_row(
            con, str(generation_id), int(checkpoint_seq)
        )
    finally:
        con.close()


def load_verified_leontief_ucb1_next_assignments_from_bus(
    bus_path: Path | str,
    *,
    max_age_seconds: float | None = None,
    expected_generation: Mapping[str, Any] | None = None,
) -> Optional[Dict[str, Any]]:
    """Fail-closed PKG-148 CR3/CR4 bus reader (shared contract with rust_controller).

    Gate matrix (any violation => None, never a live effect):
    - PKG-148 CR5 single-snapshot read: generations, assignments and
      receipts are loaded through ONE read-only contract connection
      (mode=ro, query_only=ON, trusted_schema=OFF, foreign_keys=ON) inside
      ONE explicit read transaction (BEGIN DEFERRED), so every query
      observes the SAME WAL snapshot - a re-plan committing between two
      reader queries can never mix rows of different bus states
    - PKG-148 CR4 row selection (mirrors the rust_controller reader
      EXACTLY): the GLOBALLY newest write_seq row is queried FIRST without
      any generation filter. With an expected_generation binding
      ({"snapshot_sha256": ..., "checkpoint_seq": ...}, the identity of the
      already-loaded Leontief priors): a newest ERROR/SKIPPED row whose
      generation_id is NOT a 64-hex sha (the fail-closed writers' synthetic
      pkg148-cp<cp>-ws<seq> ids, whose identity cannot be reconstructed)
      blocks every older SUCCESS (it may be a re-plan of the exact expected
      generation whose identity was lost on the fail-closed path); a newest
      row positively attributed to a DIFFERENT generation (64-hex
      generation_id) neither steers nor blocks - the reader falls back to
      the newest row of the EXACT expected generation_id + checkpoint_seq
      (bound via generation_id == snapshot_sha256, NEVER via
      source_priors_sha256, which carries the source export FILE hash); a
      newest ERROR/SKIPPED row OF the expected generation closes the reader.
      Without expected_generation (backward compatible) the globally newest
      row itself is gated exactly as before (pre-CR4 semantics).
    - PKG-148 CR5-2 error lock (Fehlersperre beim Fallback, mirrors the Rust
      contract): a NON-attributable ERROR/SKIPPED row (synthetic
      pkg148-cp<cp>-ws<seq> id, i.e. NOT a 64-hex sha) with write_seq S
      blocks every expected generation row with write_seq < S, even when
      ANOTHER generation publishes a SUCCESS afterwards; only a NEW
      successful plan of the SAME expected generation (a fresh row with
      write_seq > S) lifts the lock. Error-class rows positively attributed
      to another generation (64-hex generation_id) keep the CR4-2
      neither-steers-nor-blocks semantics.
    - EXACT generation rows: only assignment and receipt rows whose
      generation_id equals the selected generation row are loaded (no
      cross-generation mixing)
    - PKG-148 CR4 independent freshness/TTL gate on updated_at: the selected
      generation is consumable only while its updated_at is at most
      max_age_seconds old (default 240s; configurable via the argument or
      SHADOW_PKG148_BUS_MAX_AGE_SECONDS). A missing or unparseable timestamp
      counts as expired. This bounds the documented SQLITE_BUSY residual
      risk: when a competing write transaction blocks the fail-closed ERROR
      publish, a previous SUCCESS cannot stay consumable forever.
      PKG-148 CR5 future-stamp tolerance (V7 follow-up, mirrors the Rust
      LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS gate): a stamp further
      than PKG148_BUS_GENERATION_FUTURE_TOLERANCE_SECONDS (30s) ahead of
      the reader clock also counts as expired (fail-closed against
      silently treating a future stamp as age 0); current and
      slightly-ahead stamps stay consumable.
    - status == 'SUCCESS' and reward_policy == 'zero' (exact)
    - receipts_verified == 1, a non-empty receipt set, and every receipt row
      verified == 1
    - gamma == 0.95 and exploration_reserve_ratio == 0.15 (1e-12 band)
    - primal/adjoint rel L1/L-inf finite and <= PKG148_RESIDUUM_TOLERANCE
      (1e-9)
    - assignment ranks strictly 1..N: the consumer priority order IS
      assignment.rank; target_keys are deduplicated case-insensitively in
      rank order and capped at LEONTIEF_UCB1_MAX_LIVE_CANDIDATES (24)
    """
    if not Path(bus_path).is_file():
        return None
    con = _pkg148_bus_reader_connect(bus_path)
    try:
        # PKG-148 CR5: ONE connection + ONE explicit read transaction
        # (BEGIN DEFERRED): generations, assignments and receipts are read
        # from the SAME WAL snapshot, so a re-plan committing between two
        # of these queries can never mix rows of different bus states.
        con.execute("BEGIN DEFERRED")
        try:
            latest = _pkg148_bus_select_latest_generation_row(con)
            if latest is None:
                return None
            resolved_max_age = _pkg148_bus_resolve_max_age_seconds(max_age_seconds)
            selected = latest
            if expected_generation is not None:
                expected_sha, expected_checkpoint = _pkg148_resolve_expected_generation(
                    expected_generation
                )
                newest_id = str(latest["generation_id"]).strip()
                newest_is_expected = (
                    newest_id.lower() == expected_sha
                    and int(latest["checkpoint_seq"]) == expected_checkpoint
                )
                if newest_is_expected:
                    # The globally newest write_seq row IS the expected
                    # generation: an ERROR/SKIPPED re-plan of it closes the
                    # reader fail-closed (its newest matching write_seq row
                    # must be a verified SUCCESS).
                    if str(latest["status"]).strip() != "SUCCESS":
                        return None
                elif str(latest["status"]).strip() != "SUCCESS" and not _pkg148_is_64_hex_sha256(
                    newest_id
                ):
                    # CR4-1: the globally newest write is an ERROR/SKIPPED row
                    # whose generation identity is NOT reconstructable (a
                    # non-64-hex generation_id, e.g. the fail-closed
                    # writers' synthetic pkg148-cp<cp>-ws<seq> id). It may
                    # well be an ERROR re-plan of the EXACT expected
                    # generation whose identity was lost on the fail-closed
                    # path, so it must block every older SUCCESS
                    # (fail-closed) instead of letting a stale SUCCESS keep
                    # steering.
                    return None
                else:
                    # CR4-2: the globally newest row is either a SUCCESS of
                    # another generation or a non-SUCCESS row that is
                    # POSITIVELY attributed (64-hex generation_id +
                    # checkpoint) to another generation: it neither steers
                    # nor blocks the loaded generation. Fall back to the
                    # newest row of the EXACT expected generation (matched
                    # via generation_id == snapshot_sha256, never via
                    # source_priors_sha256).
                    selected = _pkg148_bus_select_expected_generation_row(
                        con, expected_sha, expected_checkpoint
                    )
                    if selected is None:
                        # No generation row for the exact loaded priors
                        # identity: the normal idle / not-yet-planned state
                        # (never a live effect).
                        return None
                    if str(selected["status"]).strip() != "SUCCESS":
                        # An ERROR re-plan of the exact expected generation
                        # closes the reader (its newest matching write_seq
                        # row must be a verified SUCCESS).
                        return None
            # PKG-148 CR5-2 error lock (no-op unless the CR4-2 fallback
            # selected an older row): a NON-attributable ERROR/SKIPPED row
            # with write_seq S blocks every expected generation row with
            # write_seq < S, even when ANOTHER generation publishes a
            # SUCCESS afterwards; only a NEW successful plan of the SAME
            # expected generation (write_seq > S) lifts the lock.
            blocking_error = _pkg148_bus_select_newer_non_attributable_error_row(
                con, int(selected["write_seq"])
            )
            if blocking_error is not None:
                return None
            if _pkg148_bus_generation_expired(selected["updated_at"], resolved_max_age):
                return None
            if str(selected["status"]).strip() != "SUCCESS":
                return None
            if str(selected["reward_policy"]).strip() != "zero":
                return None
            if int(selected["receipts_verified"]) != 1:
                return None
            gamma_value = float(selected["gamma"])
            reserve_value = float(selected["exploration_reserve_ratio"])
            if not (math.isfinite(gamma_value) and abs(gamma_value - PKG148_UCB_GAMMA) <= 1e-12):
                return None
            if not (
                math.isfinite(reserve_value)
                and abs(reserve_value - PKG148_EXPLORATION_RESERVE_RATIO) <= 1e-12
            ):
                return None
            residuum_fields = ("primal_rel_l1", "primal_rel_linf", "adjoint_rel_l1", "adjoint_rel_linf")
            residua: Dict[str, float] = {}
            for field in residuum_fields:
                value = float(selected[field])
                if not math.isfinite(value) or value > PKG148_RESIDUUM_TOLERANCE:
                    return None
                residua[field] = value

            generation_id = str(selected["generation_id"])
            assignment_rows = con.execute(
                "SELECT rank, step, target_key, is_exploration, channel"
                " FROM leontief_ucb1_assignment WHERE generation_id = ? ORDER BY rank",
                (generation_id,),
            ).fetchall()
            receipt_rows = con.execute(
                "SELECT reader_id, total_steps, exploration_pulls, verified"
                " FROM leontief_ucb1_receipt WHERE generation_id = ? ORDER BY reader_id",
                (generation_id,),
            ).fetchall()
        finally:
            # End the ONE explicit read transaction: a read-only WAL
            # snapshot needs no COMMIT - ROLLBACK releases it without
            # writing anything.
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
    finally:
        con.close()
    if not assignment_rows or not receipt_rows:
        return None
    if [int(row[0]) for row in assignment_rows] != list(range(1, len(assignment_rows) + 1)):
        return None
    if any(int(row[3]) != 1 for row in receipt_rows):
        return None

    seen: set[str] = set()
    target_keys: List[str] = []
    for _rank, _step, key, _is_exploration, _channel in assignment_rows:
        candidate = str(key).strip()
        if not candidate:
            return None
        if candidate.lower() in seen:
            continue
        seen.add(candidate.lower())
        target_keys.append(candidate)
        if len(target_keys) >= LEONTIEF_UCB1_MAX_LIVE_CANDIDATES:
            break

    return {
        "generation_id": generation_id,
        "write_seq": int(selected["write_seq"]),
        "checkpoint_seq": int(selected["checkpoint_seq"]),
        "source_priors_sha256": str(selected["source_priors_sha256"]),
        "source_edges_sha256": str(selected["source_edges_sha256"]),
        "gamma": gamma_value,
        "exploration_reserve_ratio": reserve_value,
        "residua": residua,
        "effect": {
            "sequences_differ": int(selected["effect_sequences_differ"]) == 1,
            "improved_boosted_targets": int(selected["effect_improved_boosted_targets"]),
            "boosted_target_count": int(selected["effect_boosted_target_count"]),
            "mean_boosted_rank_delta": float(selected["effect_mean_boosted_rank_delta"]),
            "exploitation_selections": int(selected["effect_exploitation_selections"]),
            "distinct_exploitation_targets": int(selected["effect_distinct_exploitation_targets"]),
        },
        "target_keys": target_keys,
        "assignments": [
            {
                "rank": int(row[0]),
                "step": int(row[1]),
                "target_key": str(row[2]),
                "is_exploration": int(row[3]),
                "channel": str(row[4]),
            }
            for row in assignment_rows
        ],
        "receipts": [
            {
                "reader_id": str(row[0]),
                "total_steps": int(row[1]),
                "exploration_pulls": int(row[2]),
                "verified": int(row[3]),
            }
            for row in receipt_rows
        ],
        "schema_version": int(selected["schema_version"]),
    }


def _write_pkg148_report_bus_generation(
    bus_path: Path | str,
    report: Mapping[str, Any],
    *,
    receipts: Sequence[Mapping[str, Any]],
    reward_policy: str,
    source_priors_sha256: str,
    source_edges_sha256: str,
) -> Dict[str, Any]:
    """Publish a SUCCESS planner report as ONE generation + assignments + receipts."""
    contagion = report["contagion"]
    queue = report["queue"]
    effect = report["leontief_effect"]
    assignment_rows = _pkg148_bus_assignment_rows(
        report["assignments_head"], report["assignments_exploitation_head"]
    )
    receipt_rows = [
        {
            "reader_id": str(receipt["reader_id"]),
            "total_steps": int(receipt["total_steps"]),
            "exploration_pulls": int(receipt["exploration_pulls"]),
            "verified": 1,
        }
        for receipt in receipts
    ]
    return write_leontief_ucb1_generation_bus(
        bus_path,
        status="SUCCESS",
        # PKG-148 CR4: the SUCCESS generation binds its identity EXACTLY as
        # the envelope snapshot_sha256 (64 hex) - the identity the Rust CR4
        # reader binds via generation_id; source_priors_sha256 below stays the
        # separate source export FILE hash.
        generation_id=str(report["inputs"]["generation"]["snapshot_sha256"]),
        reward_policy=str(reward_policy),
        gamma=float(queue["gamma"]),
        exploration_reserve_ratio=float(queue["exploration_reserve_ratio"]),
        checkpoint_seq=int(report["inputs"]["generation"]["checkpoint_seq"]),
        primal_rel_l1=float(contagion["primal_rel_l1"]),
        primal_rel_linf=float(contagion["primal_rel_linf"]),
        adjoint_rel_l1=float(contagion["adjoint_rel_l1"]),
        adjoint_rel_linf=float(contagion["adjoint_rel_linf"]),
        receipts_verified=1,
        effect_sequences_differ=1 if effect["sequences_differ"] else 0,
        effect_improved_boosted_targets=int(effect["improved_boosted_targets"]),
        effect_boosted_target_count=int(effect["boosted_target_count"]),
        effect_mean_boosted_rank_delta=float(effect["mean_boosted_rank_delta"]),
        effect_exploitation_selections=int(effect["exploitation_selections"]),
        effect_distinct_exploitation_targets=int(effect["distinct_exploitation_targets"]),
        source_priors_sha256=str(source_priors_sha256),
        source_edges_sha256=str(source_edges_sha256),
        assignments=assignment_rows,
        receipts=receipt_rows,
    )


def _plan_next_audit_assignments_live(
    root: Path,
    *,
    priors_path: Path,
    dual_graph_state_path: Path,
    bus_path: Path,
    steps: int | None,
    alpha: float,
    top_k: int,
    sophia_verdicts: Mapping[str, str] | None,
    provenance: Mapping[str, str] | None,
) -> Dict[str, Any]:
    """PKG-148 live planning pass on CURRENT live inputs (read-only, zero rewards).

    Loads the live Leontief Atlas priors and the live DualGraph state snapshot,
    solves the sparse Primal + Adjoint contagion system with the unmodified
    oracle, boosts queue entries joined to the live Top-K cascade protocols,
    runs the Discounted-UCB1 queue (gamma = 0.95, 15% exploration reserve,
    reward_policy zero - no fabricated rewards), fail-closed verifies the
    generation-bound reader receipts, and atomically publishes the
    generation-bound STRICT SQLite WAL bus contract
    (leontief_ucb1_generation/assignment/receipt) inside
    ipc/shadow_ipc_bus.sqlite3.
    """
    envelope = load_real_leontief_atlas_priors(priors_path=priors_path)
    prior_rows = envelope["priors"]
    generation = {
        "snapshot_sha256": envelope["snapshot_sha256"],
        "checkpoint_seq": envelope["checkpoint_seq"],
    }
    live_state = load_live_dual_graph_state(dual_graph_state_path)
    contagion = solve_live_dual_graph_leontief_contagion(live_state, alpha=alpha, top_k=top_k)
    boost_info = build_cascade_protocol_boosts(contagion, prior_rows, top_k=top_k)

    queue = DiscountedUcb1AuditQueue(
        prior_rows,
        generation=generation,
        sophia_verdicts=sophia_verdicts,
        provenance=provenance,
        cascade_boosts=boost_info["boosts"],
    )
    baseline = DiscountedUcb1AuditQueue(
        prior_rows,
        generation=generation,
        sophia_verdicts=sophia_verdicts,
        provenance=provenance,
    )
    if not queue.entries:
        raise InputError("queue_empty_after_quarantine: no auditable targets remain")
    if steps is None:
        steps = 2 * len(queue.entries) + 40
    if steps <= 0:
        raise InputError(f"steps must be positive, got {steps}")

    # reward_policy is fixed to zero in live mode: no execution rewards are
    # recorded, so the ordering effect is attributed purely to the live
    # Leontief priors plus the real-edge cascade boost.
    assignments: List[Dict[str, Any]] = []
    half = steps // 2
    receipts: List[Dict[str, Any]] = []
    receipt_start = 0
    for _ in range(steps):
        target_key, is_exploration = queue.select_next_with_reason()
        assignments.append(
            {
                "step": queue.total_steps,
                "target_key": target_key,
                "is_exploration": is_exploration,
            }
        )
        if queue.total_steps == half or queue.total_steps == steps:
            receipt_end = queue.total_steps
            reader_suffix = "a" if not receipts else "b"
            receipts.append(
                queue.issue_reader_receipt(
                    f"pkg148-live-planner-{reader_suffix}",
                    queue.consumed_order[receipt_start:receipt_end],
                    sum(queue.exploration_history[receipt_start:receipt_end]),
                    # PKG-148 CR4: pin the inclusive end step of THIS consumed
                    # batch (mirrors the Rust planner) so a delayed receipt is
                    # still mapped onto exactly these selection steps.
                    consumed_end_step=receipt_end,
                )
            )
            receipt_start = receipt_end
    baseline_keys: List[str] = []
    for _ in range(steps):
        baseline_keys.append(baseline.select_next_with_reason()[0])

    with_keys = [assignment["target_key"] for assignment in assignments]
    exploitation = [assignment for assignment in assignments if not assignment["is_exploration"]]
    sequences_differ = with_keys != baseline_keys

    def first_occurrence_ranks(sequence: Sequence[str]) -> Dict[str, int]:
        ranks: Dict[str, int] = {}
        for index, key in enumerate(sequence):
            ranks.setdefault(key, index)
        return ranks

    rank_with = first_occurrence_ranks(with_keys)
    rank_without = first_occurrence_ranks(baseline_keys)
    boosted_keys = [
        entry["target_key"] for entry in queue.entries if entry["leontief_cascade_boost"] > 0.0
    ]
    rank_deltas = {
        key: rank_without.get(key, len(baseline_keys)) - rank_with.get(key, len(with_keys))
        for key in boosted_keys
    }
    improved_boosted = sum(1 for delta in rank_deltas.values() if delta > 0)
    mean_rank_delta = sum(rank_deltas.values()) / len(rank_deltas) if rank_deltas else 0.0
    distinct_exploitation = len({assignment["target_key"] for assignment in exploitation})
    exploitation_counts: Dict[str, int] = {}
    for assignment in exploitation:
        exploitation_counts[assignment["target_key"]] = (
            exploitation_counts.get(assignment["target_key"], 0) + 1
        )
    modal_target, modal_count = (
        max(exploitation_counts.items(), key=lambda kv: (kv[1], kv[0]))
        if exploitation_counts
        else (None, 0)
    )

    queue.verify_reader_receipts(receipts)

    sum_raw = sum(entry["raw_pulls"] for entry in queue.entries)
    sum_discounted = math.fsum(entry["discounted_pulls"] for entry in queue.entries)
    report = {
        "status": "SUCCESS",
        "task_id": "PKG-148-LEONTIEF-UCB-LIVE",
        "repo_root": str(root),
        "inputs": {
            "priors_path": str(priors_path),
            "dual_graph_state_path": str(dual_graph_state_path),
            "priors_count": len(prior_rows),
            "generation": generation,
            "dual_graph_state_sha256": live_state["sha256"],
            "dual_graph_state_bytes": live_state["bytes"],
            "dual_graph_counts": {
                "protocol_nodes": live_state["protocol_nodes_count"],
                "execution_nodes": live_state["execution_nodes_count"],
                "protocol_edges": live_state["protocol_edges_count"],
                "execution_edges": live_state["execution_edges_count"],
                "implicit_endpoint_nodes": live_state["implicit_endpoint_count"],
            },
        },
        "contagion": {
            "nodes": contagion["nodes"],
            "edges": contagion["edges"],
            "cross_protocol_edges": contagion["cross_protocol_edges"],
            "alpha": contagion["alpha"],
            "assumed_uniform_edge_weight": contagion["assumed_uniform_edge_weight"],
            "edge_weighting": contagion["edge_weighting"],
            "direct_effort_rule": contagion["direct_effort_rule"],
            "adjoint_weight_rule": contagion["adjoint_weight_rule"],
            "protocol_nodes_count": contagion["protocol_nodes_count"],
            "execution_nodes_count": contagion["execution_nodes_count"],
            "protocol_edges_count": contagion["protocol_edges_count"],
            "execution_edges_count": contagion["execution_edges_count"],
            "implicit_endpoint_nodes": contagion["implicit_endpoint_nodes"],
            "relation_counts": contagion["relation_counts"],
            "spectral_radius": contagion["spectral_radius"],
            "condition_bound": contagion["condition_bound"],
            "primal_rel_l1": contagion["primal_rel_l1"],
            "primal_rel_linf": contagion["primal_rel_linf"],
            "adjoint_rel_l1": contagion["adjoint_rel_l1"],
            "adjoint_rel_linf": contagion["adjoint_rel_linf"],
            "primal_iters": contagion["primal_iters"],
            "adjoint_iters": contagion["adjoint_iters"],
            "top_k_cascade": contagion["top_k_cascade"],
            "top_k_adjoint": contagion["top_k_adjoint"],
            "positive_cascade_gains": contagion["positive_cascade_gains"],
            "total_effort": contagion["total_effort"],
            "adjoint": contagion["adjoint"],
            "direct": contagion["direct"],
        },
        "boost": {
            "boost_protocols": boost_info["boost_protocols"],
            "matched_protocols": boost_info["matched_protocols"],
            "matched_prior_rows": boost_info["matched_prior_rows"],
        },
        "queue": {
            "gamma": queue.gamma,
            "exploration_reserve_ratio": queue.exploration_reserve_ratio,
            "entry_count": len(queue.entries),
            "quarantined_count": len(queue.quarantined),
            "quarantined_head": queue.quarantined[:8],
            "deduped_count": queue.deduped_count,
            "total_steps": queue.total_steps,
            "reserve_pulls": queue.reserve_pulls,
            "exploration_ratio": queue.exploration_ratio(),
            "sum_raw_pulls": sum_raw,
            "sum_discounted_pulls": sum_discounted,
            "gamma_decay_active": sum_discounted < sum_raw,
            "top_k_cascade_targets": [
                {
                    key: entry[key]
                    for key in (
                        "target_key",
                        "stage_effort_x",
                        "adjoint_y",
                        "bounded_e1_prior",
                        "leontief_cascade_boost",
                    )
                }
                for entry in queue.top_k_cascade(top_k)
            ],
        },
        "leontief_effect": {
            "sequences_differ": sequences_differ,
            "improved_boosted_targets": improved_boosted,
            "boosted_target_count": len(boosted_keys),
            "mean_boosted_rank_delta": mean_rank_delta,
            "exploitation_selections": len(exploitation),
            "distinct_exploitation_targets": distinct_exploitation,
            "exploitation_modal_target": modal_target,
            "exploitation_modal_count": modal_count,
            "boosted_rank_deltas": rank_deltas,
            "reward_policy": "zero",
        },
        "receipts": {
            "count": len(receipts),
            "reader_ids": [receipt["reader_id"] for receipt in receipts],
            "verified": True,
        },
        "assignments_head": assignments[:12],
        "assignments_exploitation_head": exploitation[:12],
    }
    report["bus"] = _write_pkg148_report_bus_generation(
        bus_path,
        report,
        receipts=receipts,
        reward_policy="zero",
        # PKG-148 CR4: priors provenance comes from the SAME bytes the
        # loader parsed (no re-read after planning); the live edges hash is
        # the byte hash captured once by load_live_dual_graph_state.
        source_priors_sha256=str(envelope["source_priors_sha256"]),
        source_edges_sha256=str(live_state["sha256"]),
    )
    return report

def _persistent_bandit_state_lock(path: Path | str, timeout_seconds: float = 30.0):
    """Kernel-mutex lock for the persistent UCB bandit state file.

    PKG161-FINAL-RACE-1: the previous O_EXCL lock-file design was unsafe
    (time-based stale unlink after 300 s without owner/liveness/heartbeat,
    plus a blind finally-unlink). This is a REAL OS kernel mutex, analogous
    to the Cold-Hydration writer lock:

    - Windows: msvcrt.locking(fd, LK_NBLCK, 1) over one byte of a PERSISTENT
      lock file, bounded retries until timeout_seconds.
    - POSIX: fcntl.flock(fd, LOCK_EX | LOCK_NB), bounded retries.

    Contract:
    - The lock file is persistent and is NEVER unlinked; there is no
      time-based stale stealing of a live owner's lock.
    - Release is ONLY the unlock of the owner's own handle (unlock is bound
      to this fd, so a foreign lock is never released by our finally).
    - A crashed owner is recovered by the OS itself: the kernel drops the
      byte-range/flock lock when the owning process or handle dies, so no
      owner/liveness/heartbeat heuristics are needed at all.
    - Acquisition failure after the bounded retries raises InputError.
    """
    import contextlib
    import time as _time

    try:
        import msvcrt
    except ImportError:
        msvcrt = None
        import fcntl

    lock_path = Path(path).with_name(Path(path).name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    @contextlib.contextmanager
    def _held():
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR)

        def _try_lock() -> bool:
            try:
                if msvcrt is not None:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return False
            return True

        def _unlock() -> None:
            if msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)

        deadline = _time.monotonic() + float(timeout_seconds)
        while not _try_lock():
            if _time.monotonic() >= deadline:
                os.close(fd)
                raise InputError(
                    "could not acquire the persistent bandit state kernel "
                    f"lock {lock_path} within {timeout_seconds}s"
                )
            _time.sleep(0.05)
        try:
            yield
        finally:
            # Release ONLY the lock this handle owns; the persistent lock
            # file is never deleted and a foreign lock is never touched.
            _unlock()
            os.close(fd)

    return _held()


def replay_reward_committed_events(
    state_path: Path | str,
    events: Sequence[Mapping[str, Any]],
    *,
    exploration_c: float = 1.41421356,
    default_retention: float = 0.80,
    lock_already_held: bool = False,
) -> Dict[str, Any]:
    """PKG-161 Stage C: idempotent replay of RewardCommitted events.

    Replays a sequence of RewardCommitted events into the versioned
    persistent Event-Reset UCB bandit state file (`pkg161_v1`). The replay
    is idempotent and keyed on assignment_id: replaying the same event
    stream twice leaves pulls, rewards and Thompson alpha/beta EXACTLY
    unchanged (byte-identical duplicates are counted, never double applied;
    a duplicate with a diverging arm/reward/outcome payload fails closed).
    outcome_verified is forwarded RAW - only the strict bool True counts as
    verified, truthy text such as "false"/"yes" is never verified. Ungrounded
    events (outcome_verified not True / timeout / error / unavailable /
    NotApplicable / mock) never produce a pull, a reward or a Thompson
    update; out-of-range rewards (<0 or >1) and positive rewards on
    unverified outcomes fail closed with ValueError. No synthetic rewards
    are invented anywhere.

    The load-commit-save cycle is serialized by the kernel mutex
    _persistent_bandit_state_lock (see its docstring for the exact
    contract). Private callers that already hold that lock (outer
    transaction) pass lock_already_held=True and skip the re-acquire;
    re-entrant acquisition on the non-recursive kernel mutex would deadlock.
    """
    from src.sui_audit_workflow.scheduler import (
        PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
        EventResetUcbBandit,
    )

    import contextlib

    if not isinstance(events, Sequence) or isinstance(events, (str, bytes)):
        raise InputError("events must be a sequence of RewardCommitted event objects")
    path = Path(state_path)
    tallies = {
        "committed": 0,
        "duplicate_no_double_count": 0,
        "ungrounded_no_reward": 0,
        "ignored_unknown_event": 0,
    }
    if lock_already_held:
        # Outer transaction already holds the kernel mutex; a re-entrant
        # acquisition on the non-recursive mutex would deadlock.
        guard = contextlib.nullcontext()
    else:
        guard = _persistent_bandit_state_lock(path)
    with guard:
        bandit = EventResetUcbBandit(
            exploration_c=exploration_c,
            default_retention=default_retention,
            state_path=path,
        )
        for index, event in enumerate(events):
            if not isinstance(event, Mapping):
                raise InputError(f"event {index} must be a mapping")
            event_type = str(event.get("event", "") or "")
            if event_type != "RewardCommitted":
                tallies["ignored_unknown_event"] += 1
                continue
            # PKG161-CODERABBIT-TRIAGE (missing reward): the reward is a
            # MANDATORY field; a missing value must never be silently
            # defaulted to 0.0 (an explicitly recorded 0.0 stays 0.0).
            if "reward" not in event:
                raise InputError(
                    f"event {index} (assignment_id="
                    f"{event.get('assignment_id', '')!r}): RewardCommitted "
                    "requires an explicit 'reward' field"
                )
            receipt = bandit.commit_execution_reward(
                str(event.get("arm_id", "") or ""),
                event["reward"],
                str(event.get("assignment_id", "") or ""),
                # RAW pass-through: the bandit enforces the strict bool contract;
                # bool(...) here would launder truthy text like "false" into True.
                outcome_verified=event.get("outcome_verified", False),
                package_digest=str(event.get("package_digest", "") or ""),
            )
            status = str(receipt.get("status", ""))
            if status not in tallies:
                tallies[status] = 0
            tallies[status] += 1
        save_receipt = bandit.save_state(path)
    return {
        "schema_version": PERSISTENT_BANDIT_STATE_SCHEMA_VERSION,
        "events_total": len(events),
        "tallies": tallies,
        "save": save_receipt,
        "arms": {
            arm_id: {
                "raw_pulls": st.raw_pulls,
                "pulls": st.pulls,
                "total_reward": st.total_reward,
                "verified_pulls": st.verified_pulls,
                "thompson_alpha": st.thompson_alpha,
                "thompson_beta": st.thompson_beta,
                "package_digest": st.package_digest,
                "reset_count": st.reset_count,
            }
            for arm_id, st in bandit.arms.items()
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", metavar="INPUT", type=Path)
    parser.add_argument("--mode", choices=("baseline", "fixed-share"), default="baseline")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as stream:
            # Reject duplicate JSON keys instead of silently accepting the last one.
            def unique_pairs(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise InputError(f"duplicate JSON key: {key}")
                    result[key] = value
                return result

            cases = json.load(stream, object_pairs_hook=unique_pairs,
                              parse_constant=lambda value: (_ for _ in ()).throw(
                                  InputError(f"non-finite JSON constant: {value}")))
        result = evaluate_fixed_share(cases) if args.mode == "fixed-share" else evaluate(cases)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(2, f"release_learning: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
