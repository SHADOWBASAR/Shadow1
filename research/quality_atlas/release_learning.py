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
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence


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


def export_live_leontief_atlas_priors(
    priors: Sequence[Mapping[str, Any]],
    *,
    arrow_path: str | Path = DEFAULT_ARROW_PRIORS_PATH,
    json_compat_path: str | Path | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Atomically write typed Leontief+Atlas E1 priors to Arrow IPC v2 (+ optional JSON compat).

    Enforces Quality Atlas identity separation (doc_package_key != move_package_digest),
    bounded E1 prior [0.0, 0.20], finite values, and 3-timestamp fields.
    """
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    normalized_rows: list[dict[str, Any]] = []
    for idx, row in enumerate(priors):
        target_id = str(row.get("target_id", "")).strip()
        move_digest = str(row.get("move_package_digest", "")).strip()
        doc_key_raw = row.get("doc_package_key")
        doc_key = str(doc_key_raw).strip() if doc_key_raw is not None and str(doc_key_raw).strip() else None
        if not target_id or not move_digest:
            raise InputError(f"prior[{idx}]: target_id and move_package_digest must be non-empty")
        if doc_key is not None and doc_key.lower() == move_digest.lower():
            raise InputError(f"prior[{idx}]: doc_package_key must not equal move_package_digest")

        stage_tier = int(row.get("stage_tier", 1))
        if stage_tier not in (1, 2, 3):
            raise InputError(f"prior[{idx}]: stage_tier must be 1, 2, or 3")

        effort = float(row.get("leontief_total_effort", 0.0))
        adjoint = float(row.get("adjoint_sensitivity", 0.0))
        thf_score = float(row.get("thf_cycle_score", 0.0))
        raw_prior = float(row.get("e1_prior_raw", 0.0))
        for label, val in (
            ("leontief_total_effort", effort),
            ("adjoint_sensitivity", adjoint),
            ("thf_cycle_score", thf_score),
            ("e1_prior_raw", raw_prior),
        ):
            if not math.isfinite(val) or val < 0.0:
                raise InputError(f"prior[{idx}].{label}: expected finite non-negative float, got {val}")
        bounded_prior = min(0.20, max(0.0, raw_prior))

        imported_at = int(row.get("imported_at_unix", 0))
        code_cp = int(row.get("describes_code_at_cp", 0))
        effect_lag = int(row.get("modeled_effect_lag_ticks", 1))
        if effect_lag < 1:
            raise InputError(f"prior[{idx}].modeled_effect_lag_ticks must be >= 1")

        arm_raw = row.get("recommended_arm")
        recommended_arm = str(arm_raw).strip() if arm_raw is not None and str(arm_raw).strip() else None
        spec_rho = float(row.get("spectral_radius_hat", 0.68))
        kappa_c = float(row.get("kappa_cond", row.get("condition_number", 4.5)))
        if not (math.isfinite(spec_rho) and 0.0 <= spec_rho < 1.0 - 1e-10):
            spec_rho = 0.68
        if not (math.isfinite(kappa_c) and 0.0 < kappa_c <= 1e12):
            kappa_c = 4.5
        mod_fn = str(row.get("module_fn", target_id))
        normalized_rows.append(
            {
                "target_id": target_id,
                "move_package_digest": move_digest,
                "doc_package_key": doc_key,
                "module_fn": mod_fn,
                "version_affected": bool(row.get("version_affected", False)),
                "stage_tier": stage_tier,
                "leontief_total_effort": effort,
                "stage_effort_x": effort,
                "adjoint_sensitivity": adjoint,
                "adjoint_y": adjoint,
                "thf_cycle_score": thf_score,
                "e1_prior_raw": bounded_prior,
                "bounded_e1_prior": bounded_prior,
                "spectral_radius_hat": spec_rho,
                "kappa_cond": kappa_c,
                "truncated": bool(row.get("truncated", False)),
                "recommended_arm": recommended_arm,
                "imported_at_unix": imported_at,
                "describes_code_at_cp": code_cp,
                "modeled_effect_lag_ticks": effect_lag,
                "scenario_only": bool(row.get("scenario_only", True)),
            }
        )

    schema_meta = {
        b"schema_version": b"1",
        **{
            str(k).encode("utf-8"): str(v).encode("utf-8")
            for k, v in (metadata or {}).items()
        },
    }
    schema = pa.schema(
        [
            pa.field("target_id", pa.utf8(), nullable=False),
            pa.field("move_package_digest", pa.utf8(), nullable=False),
            pa.field("doc_package_key", pa.utf8(), nullable=True),
            pa.field("module_fn", pa.utf8(), nullable=False),
            pa.field("version_affected", pa.bool_(), nullable=False),
            pa.field("stage_tier", pa.int8(), nullable=False),
            pa.field("leontief_total_effort", pa.float64(), nullable=False),
            pa.field("stage_effort_x", pa.float64(), nullable=False),
            pa.field("adjoint_sensitivity", pa.float64(), nullable=False),
            pa.field("adjoint_y", pa.float64(), nullable=False),
            pa.field("thf_cycle_score", pa.float64(), nullable=False),
            pa.field("e1_prior_raw", pa.float64(), nullable=False),
            pa.field("bounded_e1_prior", pa.float64(), nullable=False),
            pa.field("spectral_radius_hat", pa.float64(), nullable=False),
            pa.field("kappa_cond", pa.float64(), nullable=False),
            pa.field("truncated", pa.bool_(), nullable=False),
            pa.field("recommended_arm", pa.utf8(), nullable=True),
            pa.field("imported_at_unix", pa.int64(), nullable=False),
            pa.field("describes_code_at_cp", pa.int64(), nullable=False),
            pa.field("modeled_effect_lag_ticks", pa.int32(), nullable=False),
            pa.field("scenario_only", pa.bool_(), nullable=False),
        ],
        metadata=schema_meta,
    )
    arrays = {
        "target_id": pa.array([r["target_id"] for r in normalized_rows], type=pa.utf8()),
        "move_package_digest": pa.array([r["move_package_digest"] for r in normalized_rows], type=pa.utf8()),
        "doc_package_key": pa.array([r["doc_package_key"] for r in normalized_rows], type=pa.utf8()),
        "module_fn": pa.array([r["module_fn"] for r in normalized_rows], type=pa.utf8()),
        "version_affected": pa.array([r["version_affected"] for r in normalized_rows], type=pa.bool_()),
        "stage_tier": pa.array([r["stage_tier"] for r in normalized_rows], type=pa.int8()),
        "leontief_total_effort": pa.array([r["leontief_total_effort"] for r in normalized_rows], type=pa.float64()),
        "stage_effort_x": pa.array([r["stage_effort_x"] for r in normalized_rows], type=pa.float64()),
        "adjoint_sensitivity": pa.array([r["adjoint_sensitivity"] for r in normalized_rows], type=pa.float64()),
        "adjoint_y": pa.array([r["adjoint_y"] for r in normalized_rows], type=pa.float64()),
        "thf_cycle_score": pa.array([r["thf_cycle_score"] for r in normalized_rows], type=pa.float64()),
        "e1_prior_raw": pa.array([r["e1_prior_raw"] for r in normalized_rows], type=pa.float64()),
        "bounded_e1_prior": pa.array([r["bounded_e1_prior"] for r in normalized_rows], type=pa.float64()),
        "spectral_radius_hat": pa.array([r["spectral_radius_hat"] for r in normalized_rows], type=pa.float64()),
        "kappa_cond": pa.array([r["kappa_cond"] for r in normalized_rows], type=pa.float64()),
        "truncated": pa.array([r["truncated"] for r in normalized_rows], type=pa.bool_()),
        "recommended_arm": pa.array([r["recommended_arm"] for r in normalized_rows], type=pa.utf8()),
        "imported_at_unix": pa.array([r["imported_at_unix"] for r in normalized_rows], type=pa.int64()),
        "describes_code_at_cp": pa.array([r["describes_code_at_cp"] for r in normalized_rows], type=pa.int64()),
        "modeled_effect_lag_ticks": pa.array([r["modeled_effect_lag_ticks"] for r in normalized_rows], type=pa.int32()),
        "scenario_only": pa.array([r["scenario_only"] for r in normalized_rows], type=pa.bool_()),
    }
    table = pa.table(arrays, schema=schema)
    sink = pa.BufferOutputStream()
    with pa_ipc.new_file(sink, schema) as writer:
        writer.write_table(table)
    arrow_bytes = sink.getvalue().to_pybytes()

    arrow_target = Path(arrow_path)
    _atomic_write_bytes(arrow_target, arrow_bytes)

    json_target_str = None
    if json_compat_path is not None:
        json_target = Path(json_compat_path)
        json_payload = json.dumps(
            {
                "schema_version": 1,
                "metadata": {k: str(v) for k, v in (metadata or {}).items()},
                "priors": normalized_rows,
            },
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
        _atomic_write_bytes(json_target, json_payload)
        json_target_str = str(json_target)

    return {
        "arrow_path": str(arrow_target),
        "json_compat_path": json_target_str,
        "row_count": len(normalized_rows),
        "arrow_bytes": len(arrow_bytes),
        "schema_version": 1,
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
