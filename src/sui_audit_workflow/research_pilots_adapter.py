"""PKG-138: Thin production adapter exposing existing tested ``research/*`` pilots.

Avoids duplicating already-verified logic in:
- ``research/version_map_pilot/pilot.py`` (half-open ``[first_affected, first_fixed)``)
- ``research/telemetry_presence_check/presence.py`` (``missing`` vs ``measured_zero``)
- ``research/quality_atlas/release_learning.py`` (causal Fixed-Share Hedge ``label_time < t``)
- ``edge_memory/offline_timeseries_parity.py`` (offline time-series parity status)
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence


def evaluate_version_interval_records(
    cases: list[dict[str, Any]],
    records: list[dict[str, Any]],
    *,
    aware: bool = True,
) -> dict[str, Any]:
    """Delegate version-interval evaluation to ``research/version_map_pilot/pilot.py``."""
    from research.version_map_pilot.pilot import evaluate

    return evaluate(cases, records, aware=aware)


def parse_dotted_version(value: str) -> tuple[int, ...]:
    """Parse strictly dotted unsigned integer version components."""
    from research.version_map_pilot.pilot import parse_version

    return parse_version(value)


def classify_telemetry_presence(
    status: Mapping[str, Any],
    fields: Sequence[str],
    *,
    flag_paths: Sequence[str] = (),
    count_paths: Sequence[str] = (),
) -> dict[str, Any]:
    """Strictly distinguish ``missing``, ``measured_zero``, ``measured_positive``, and ``null``."""
    from research.telemetry_presence_check.presence import report

    return report(dict(status), list(fields), flag_paths=tuple(flag_paths), count_paths=tuple(count_paths))


def evaluate_prequential_hedge(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Run causal prequential Hedge evaluation (``label_time < t``)."""
    from research.quality_atlas.release_learning import evaluate

    return evaluate(cases)


def inspect_offline_timeseries_parity_available() -> dict[str, Any]:
    """Report availability of ``edge_memory/offline_timeseries_parity.py`` without side effects."""
    import importlib.util

    spec = importlib.util.find_spec("edge_memory.offline_timeseries_parity")
    return {
        "module": "edge_memory.offline_timeseries_parity",
        "available": spec is not None,
    }
