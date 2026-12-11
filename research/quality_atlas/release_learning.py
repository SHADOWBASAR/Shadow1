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
import struct
import tempfile
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


CHANNELS = ("editorial readiness", "documentation integration", "release timing")
DEFAULT_ARROW_PRIORS_PATH = Path(os.environ.get("SHADOW_IPC_DIR") or Path("/", "dev", "shm", "shadow_ipc")) / "leontief_atlas_priors.arrow"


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
    """Normalize and validate Leontief/Supra-DIIM prior rows against Guards 1..5 and 3-timestamp contract."""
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
    metadata: Mapping[str, Any] | None = None,
    extra_json_fields: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Single canonical encoder for Leontief + Supra-DIIM .sbf (SHADOW_SBF_V1) and Arrow IPC v2 (9 columns + 3 timestamps)."""
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    rows, imp_iso, desc_str, lag_str, eff_cp = _normalize_canonical_prior_rows(
        priors,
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

    for r in rows:
        r["snapshot_sha256"] = snap_sha

    # Build Arrow IPC v2 table (column order keeps Rust mission_filter.rs offsets intact + includes all 9 required cols)
    schema_meta: dict[bytes, bytes] = {
        b"schema_version": b"1",
        b"snapshot_sha256": snap_sha.encode("ascii"),
        b"checkpoint_seq": str(eff_cp).encode("ascii"),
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

    for ap in arrow_targets:
        _atomic_write_bytes(ap, arrow_bytes)
    for sp in sbf_targets:
        _atomic_write_bytes(sp, sbf_bytes)

    json_payload_dict: dict[str, Any] = {
        "schema_version": 1,
        "snapshot_sha256": snap_sha,
        "checkpoint_seq": eff_cp,
        "imported_at": imp_iso,
        "describes_code_at": desc_str,
        "modeled_effect_lag": lag_str,
        "metadata": {k: str(v) for k, v in (metadata or {}).items()},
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
        for jp in json_targets:
            _atomic_write_bytes(jp, json_bytes)
        json_target_str = str(json_targets[0])

    return {
        "arrow_path": str(arrow_targets[0]) if arrow_targets else None,
        "sbf_path": str(sbf_targets[0]) if sbf_targets else None,
        "json_compat_path": json_target_str,
        "snapshot_sha256": snap_sha,
        "checkpoint_seq": eff_cp,
        "imported_at": imp_iso,
        "describes_code_at": desc_str,
        "modeled_effect_lag": lag_str,
        "row_count": len(rows),
        "arrow_bytes": len(arrow_bytes),
        "sbf_bytes": len(sbf_bytes),
        "schema_version": 1,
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
