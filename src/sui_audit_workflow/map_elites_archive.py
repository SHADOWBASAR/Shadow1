#!/usr/bin/env python3
"""PKG165-T5: Python 4D MAP-Elites archive, 10D M-Mode Pareto front and
novelty ranking priors (parity module for the math/bandit stack, link L7).

Mirrors the Rust contract in 'rust_controller/src/scheduler_mmode.rs':
'MapElitesGrid4D' (true 4D-indexed behavioral grid), 'ParetoTrace' (5D
fitness F(pi)), 'ParetoTrace10D' / 'MapElitesFitness10D' (full 10D
M-Mode Pareto front) and the archive-level evaluation counter.

Strict honesty rules (identical to the scheduler/bandit contracts):
- This archive NEVER fabricates rewards, pulls or evidence. It stores
  observed fitness dimensions only; every unmeasured dimension stays 0.0 and
  is listed in 'measured_dimensions' so a reader can never mistake a
  missing measurement for a measured zero.
- Injection into any bandit is strictly a bounded E1 prior
  ('<= 0.20 / (1 + visits)'), exactly like
  scheduler.compute_defensive_leontief_prior; it never counts as a pull
  and never updates a posterior.
- The novelty term follows implementation_plan33 section 13:
  'S_novel + eps_explore = 0.15'; it is a RANKING prior, never a reward.

No database, graph store, network endpoint or chain transaction is opened.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

GRID_CELL_DIMS: int = 4
PARETO_FRONT_DIMS: int = 10
# implementation_plan33 section 13: S_novel + eps_explore = 0.15.
NOVELTY_EPSILON_EXPLORE: float = 0.15
# Bounded E1 prior cap, identical to the Leontief/UCB1 prior contract.
E1_PRIOR_CAP: float = 0.20

_FITNESS_5D_FIELDS: Tuple[str, ...] = (
    "edge_coverage", "novel_states", "invariant_drift",
    "reproducibility_rate", "gas_cost_inverted",
)
_FITNESS_10D_FIELDS: Tuple[str, ...] = (
    "d1_edge_coverage", "d2_novel_states", "d3_invariant_drift",
    "d4_reproducibility_rate", "d5_gas_efficiency_inverted",
    "d6_causal_graph_reach", "d7_cross_protocol_hops",
    "d8_oracle_lag_deviation", "d9_rounding_remainder_bias",
    "d10_anti_fp_independence_score",
)


def _finite_float(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite float")
    fv = float(value)
    if not math.isfinite(fv):
        raise ValueError(f"{name} must be a finite float")
    return fv


def _nonnegative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be an int >= 0")
    return int(value)


@dataclass
class MapElitesFitness:
    """5D fitness vector F(pi) = [C_edge, S_novel, I_drift, R_repro, -K_cost]."""

    edge_coverage: int = 0
    novel_states: int = 0
    invariant_drift: float = 0.0
    reproducibility_rate: float = 0.0
    gas_cost_inverted: float = 0.0
    measured_dimensions: Tuple[str, ...] = ()

    def as_array(self) -> List[float]:
        return [
            float(self.edge_coverage), float(self.novel_states),
            float(self.invariant_drift), float(self.reproducibility_rate),
            float(self.gas_cost_inverted),
        ]

    def dominates_5d(self, other: "MapElitesFitness") -> bool:
        a, b = self.as_array(), other.as_array()
        all_ge = all(x >= y for x, y in zip(a, b))
        any_gt = any(x > y for x, y in zip(a, b))
        return all_ge and any_gt

    def to_json(self) -> Dict[str, Any]:
        return {
            "edge_coverage": int(self.edge_coverage),
            "novel_states": int(self.novel_states),
            "invariant_drift": float(self.invariant_drift),
            "reproducibility_rate": float(self.reproducibility_rate),
            "gas_cost_inverted": float(self.gas_cost_inverted),
            "measured_dimensions": list(self.measured_dimensions),
        }

    @staticmethod
    def from_json(payload: Any) -> "MapElitesFitness":
        if not isinstance(payload, dict):
            raise ValueError("fitness payload must be an object")
        unknown = set(payload) - set(_FITNESS_5D_FIELDS) - {"measured_dimensions"}
        if unknown:
            raise ValueError(f"unknown fitness keys: {sorted(unknown)}")
        measured = payload.get("measured_dimensions", [])
        if not isinstance(measured, list) or any(not isinstance(m, str) for m in measured):
            raise ValueError("measured_dimensions must be a list of strings")
        return MapElitesFitness(
            edge_coverage=_nonnegative_int(payload.get("edge_coverage", 0), "edge_coverage"),
            novel_states=_nonnegative_int(payload.get("novel_states", 0), "novel_states"),
            invariant_drift=_finite_float(payload.get("invariant_drift", 0.0), "invariant_drift"),
            reproducibility_rate=_finite_float(payload.get("reproducibility_rate", 0.0), "reproducibility_rate"),
            gas_cost_inverted=_finite_float(payload.get("gas_cost_inverted", 0.0), "gas_cost_inverted"),
            measured_dimensions=tuple(measured),
        )


@dataclass
class ParetoTrace:
    """A candidate execution trace stored per 4D behavioral grid cell."""

    trace_id: str
    ptb_commands: List[str] = field(default_factory=list)
    fitness: MapElitesFitness = field(default_factory=MapElitesFitness)
    scalar_score: float = 0.0
    mission_id: str = ""

    def to_json(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "ptb_commands": list(self.ptb_commands),
            "fitness": self.fitness.to_json(),
            "scalar_score": float(self.scalar_score),
            "mission_id": self.mission_id,
        }

    @staticmethod
    def from_json(payload: Any) -> "ParetoTrace":
        if not isinstance(payload, dict):
            raise ValueError("trace payload must be an object")
        if not isinstance(payload.get("trace_id"), str) or not payload.get("trace_id"):
            raise ValueError("bad_trace_id")
        commands = payload.get("ptb_commands", [])
        if not isinstance(commands, list) or any(not isinstance(c, str) for c in commands):
            raise ValueError("bad_ptb_commands")
        return ParetoTrace(
            trace_id=str(payload["trace_id"]),
            ptb_commands=list(commands),
            fitness=MapElitesFitness.from_json(payload.get("fitness", {})),
            scalar_score=_finite_float(payload.get("scalar_score", 0.0), "scalar_score"),
            mission_id=str(payload.get("mission_id", "")),
        )


@dataclass
class MapElitesFitness10D:
    """Full 10D M-Mode Pareto fitness vector (doc_06 & doc_07 parity)."""

    d1_edge_coverage: float = 0.0
    d2_novel_states: float = 0.0
    d3_invariant_drift: float = 0.0
    d4_reproducibility_rate: float = 0.0
    d5_gas_efficiency_inverted: float = 0.0
    d6_causal_graph_reach: float = 0.0
    d7_cross_protocol_hops: float = 0.0
    d8_oracle_lag_deviation: float = 0.0
    d9_rounding_remainder_bias: float = 0.0
    d10_anti_fp_independence_score: float = 0.0
    measured_dimensions: Tuple[str, ...] = ()

    def as_array(self) -> List[float]:
        return [
            self.d1_edge_coverage, self.d2_novel_states, self.d3_invariant_drift,
            self.d4_reproducibility_rate, self.d5_gas_efficiency_inverted,
            self.d6_causal_graph_reach, self.d7_cross_protocol_hops,
            self.d8_oracle_lag_deviation, self.d9_rounding_remainder_bias,
            self.d10_anti_fp_independence_score,
        ]

    def dominates_10d(self, other: "MapElitesFitness10D") -> bool:
        a, b = self.as_array(), other.as_array()
        all_ge = all(x >= y for x, y in zip(a, b))
        any_gt = any(x > y for x, y in zip(a, b))
        return all_ge and any_gt

    def to_json(self) -> Dict[str, Any]:
        out = {name: float(getattr(self, name)) for name in _FITNESS_10D_FIELDS}
        out["measured_dimensions"] = list(self.measured_dimensions)
        return out

    @staticmethod
    def from_json(payload: Any) -> "MapElitesFitness10D":
        if not isinstance(payload, dict):
            raise ValueError("fitness10d payload must be an object")
        unknown = set(payload) - set(_FITNESS_10D_FIELDS) - {"measured_dimensions"}
        if unknown:
            raise ValueError(f"unknown fitness10d keys: {sorted(unknown)}")
        measured = payload.get("measured_dimensions", [])
        if not isinstance(measured, list) or any(not isinstance(m, str) for m in measured):
            raise ValueError("measured_dimensions must be a list of strings")
        values = {name: _finite_float(payload.get(name, 0.0), name) for name in _FITNESS_10D_FIELDS}
        return MapElitesFitness10D(measured_dimensions=tuple(measured), **values)


@dataclass
class ParetoTrace10D:
    """Candidate trace stored in the 10D M-Mode Pareto front."""

    trace_id: str
    mission_id: str
    cross_protocol_chain: str
    ptb_commands: List[str] = field(default_factory=list)
    fitness_10d: MapElitesFitness10D = field(default_factory=MapElitesFitness10D)
    hypervolume_score: float = 0.0

    def to_json(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "mission_id": self.mission_id,
            "cross_protocol_chain": self.cross_protocol_chain,
            "ptb_commands": list(self.ptb_commands),
            "fitness_10d": self.fitness_10d.to_json(),
            "hypervolume_score": float(self.hypervolume_score),
        }

    @staticmethod
    def from_json(payload: Any) -> "ParetoTrace10D":
        if not isinstance(payload, dict):
            raise ValueError("trace10d payload must be an object")
        for key in ("trace_id", "mission_id", "cross_protocol_chain"):
            if not isinstance(payload.get(key), str) or not payload.get(key):
                raise ValueError(f"bad_{key}")
        commands = payload.get("ptb_commands", [])
        if not isinstance(commands, list) or any(not isinstance(c, str) for c in commands):
            raise ValueError("bad_ptb_commands")
        return ParetoTrace10D(
            trace_id=str(payload["trace_id"]),
            mission_id=str(payload["mission_id"]),
            cross_protocol_chain=str(payload["cross_protocol_chain"]),
            ptb_commands=list(commands),
            fitness_10d=MapElitesFitness10D.from_json(payload.get("fitness_10d", {})),
            hypervolume_score=_finite_float(payload.get("hypervolume_score", 0.0), "hypervolume_score"),
        )


def _clamp_bin(value: float, bins: int, *, upper_exclusive: float = 1.0) -> int:
    """Discretize a bounded [0, upper_exclusive) signal into 'bins' bins."""
    if bins < 1:
        raise ValueError("bins must be >= 1")
    scaled = value / upper_exclusive if upper_exclusive > 0.0 else 0.0
    b = int(math.floor(scaled * bins))
    return max(0, min(bins - 1, b))


def cell_counts_key(cell: Tuple[int, int, int, int]) -> str:
    """Stable persistence key of a 4D cell for the visit counters."""
    return ",".join(str(index) for index in _validated_cell(cell))


def _validated_cell(cell: Any) -> Tuple[int, int, int, int]:
    if isinstance(cell, (str, bytes)) or not isinstance(cell, Sequence) or len(cell) != GRID_CELL_DIMS:
        raise ValueError("grid cell must be a 4-tuple of ints >= 0")
    return tuple(_nonnegative_int(value, "cell") for value in cell)


class MapElitesGrid4D:
    """True 4D-indexed MAP-Elites grid (parity: scheduler_mmode.rs MapElitesGrid4D)."""

    def __init__(self) -> None:
        self._cells: Dict[Tuple[int, int, int, int], ParetoTrace] = {}

    def get(self, cell: Tuple[int, int, int, int]) -> Optional[ParetoTrace]:
        return self._cells.get(_validated_cell(cell))

    def insert(self, cell: Tuple[int, int, int, int], trace: ParetoTrace) -> Optional[ParetoTrace]:
        return self._cells.setdefault(_validated_cell(cell), trace)

    def values(self) -> Iterator[ParetoTrace]:
        return iter(self._cells.values())

    def keys(self):
        return self._cells.keys()

    def items(self):
        return self._cells.items()

    def __len__(self) -> int:
        return len(self._cells)

    def to_json(self) -> List[Dict[str, Any]]:
        return [
            {"cell": list(cell), "trace": trace.to_json()}
            for cell, trace in sorted(self._cells.items())
        ]

    @staticmethod
    def from_json(payload: Any) -> "MapElitesGrid4D":
        if not isinstance(payload, list):
            raise ValueError("grid payload must be a list")
        grid = MapElitesGrid4D()
        for entry in payload:
            if not isinstance(entry, dict) or not isinstance(entry.get("cell"), list):
                raise ValueError("bad grid entry")
            grid.insert(tuple(entry["cell"]), ParetoTrace.from_json(entry.get("trace")))
        return grid


class MapElitesArchive:
    """4D MAP-Elites grid + 10D Pareto front + novelty priors (L7 math stack).

    insert_candidate_4d keeps the fittest trace per behavioral cell
    (replace only on a strictly better scalar score or 5D dominance, exactly
    like the Rust archive); insert_front_10d maintains the non-dominated
    10D front. e1_prior_for_cell is the ONLY bandit-facing output and is
    strictly bounded ('<= 0.20 / (1 + visits)', zero pulls).
    """

    def __init__(self) -> None:
        self.grid = MapElitesGrid4D()
        self.pareto_front_10d: List[ParetoTrace10D] = []
        self.total_evaluations: int = 0
        self.missions_4d: Dict[str, List[ParetoTrace]] = {}
        # Per-cell evaluation counter: the visit denominator of the bounded
        # E1 prior (<= 0.20 / (1 + cell visits)); persisted with the archive.
        self.cell_eval_counts: Dict[str, int] = {}

    # -- 4D grid -----------------------------------------------------------
    def insert_candidate_4d(self, cell: Tuple[int, int, int, int], trace: ParetoTrace) -> bool:
        self.total_evaluations += 1
        cell_key = cell_counts_key(cell)
        self.cell_eval_counts[cell_key] = self.cell_eval_counts.get(cell_key, 0) + 1
        existing = self.grid.get(cell)
        if existing is None:
            self.grid.insert(cell, trace)
            return True
        if trace.scalar_score > existing.scalar_score or trace.fitness.dominates_5d(existing.fitness):
            self.grid._cells[_validated_cell(cell)] = trace
            return True
        return False

    def insert_candidate(self, trace: ParetoTrace, *, descriptor: Optional[Sequence[float]] = None) -> bool:
        """Discretize into the behavioral cell (drift, coverage, gas, novelty).

        'descriptor' optionally supplies the four bounded [0, 1) behavioral
        signals directly; otherwise they are derived from the measured 5D
        fitness (unmeasured dimensions fall into bin 0 and are provenance
        marked, never mistaken for measured zeros).
        """
        if descriptor is None:
            descriptor = (
                min(trace.fitness.invariant_drift, 0.999999),
                min(trace.fitness.edge_coverage / 10.0, 0.999999),
                min(trace.fitness.gas_cost_inverted, 0.999999),
                min(trace.fitness.novel_states / 10.0, 0.999999),
            )
        if isinstance(descriptor, (str, bytes)) or not isinstance(descriptor, Sequence) or len(descriptor) != GRID_CELL_DIMS:
            raise ValueError("descriptor must be a 4-sequence of bounded floats")
        cell = tuple(_clamp_bin(_finite_float(v, "descriptor"), 10) for v in descriptor)
        return self.insert_candidate_4d(cell, trace)

    # -- 10D Pareto front --------------------------------------------------
    def insert_front_10d(self, trace: ParetoTrace10D) -> bool:
        """Add to the front and remove every dominated member (true front)."""
        self.total_evaluations += 1
        if any(existing.trace_id == trace.trace_id for existing in self.pareto_front_10d):
            return False
        if any(existing.fitness_10d.dominates_10d(trace.fitness_10d) for existing in self.pareto_front_10d):
            return False
        self.pareto_front_10d = [
            existing for existing in self.pareto_front_10d
            if not trace.fitness_10d.dominates_10d(existing.fitness_10d)
        ]
        self.pareto_front_10d.append(trace)
        return True

    # -- Bandit-facing output (bounded E1 prior, ZERO pulls) ---------------
    def e1_prior_for_cell(self, cell: Tuple[int, int, int, int], visits: int = 0) -> float:
        """Bounded E1 prior from the cell elite (<= 0.20/(1+visits), 0 pulls)."""
        elite = self.grid.get(cell)
        if elite is None:
            return 0.0
        val = min(max(float(elite.scalar_score), 0.0), 1.0)
        cap = E1_PRIOR_CAP / (1.0 + max(0, int(visits)))
        return min(E1_PRIOR_CAP, val, cap)

    def novelty_rank_prior(self, novel_states: int, reference_states: int) -> float:
        """S_novel + eps_explore = 0.15 (implementation_plan33 section 13).

        Bounded ranking prior in [0, 1]; NEVER a reward and NEVER a pull.
        """
        novel = _nonnegative_int(novel_states, "novel_states")
        reference = _nonnegative_int(reference_states, "reference_states")
        if reference > 0:
            s_novel = min(novel / reference, 1.0)
        else:
            s_novel = 1.0 if novel > 0 else 0.0
        return min(1.0, s_novel + NOVELTY_EPSILON_EXPLORE)

    # -- Persistence --------------------------------------------------------
    def to_json(self) -> Dict[str, Any]:
        return {
            "schema_version": "pkg165-map-elites-archive-v1",
            "grid": self.grid.to_json(),
            "pareto_front_10d": [t.to_json() for t in self.pareto_front_10d],
            "total_evaluations": int(self.total_evaluations),
            "cell_eval_counts": dict(self.cell_eval_counts),
            "missions_4d": {
                mission: [t.to_json() for t in traces]
                for mission, traces in self.missions_4d.items()
            },
        }

    @staticmethod
    def from_json(payload: Any) -> "MapElitesArchive":
        if not isinstance(payload, dict):
            raise ValueError("archive payload must be an object")
        if payload.get("schema_version") != "pkg165-map-elites-archive-v1":
            raise ValueError("unsupported archive schema_version")
        archive = MapElitesArchive()
        archive.grid = MapElitesGrid4D.from_json(payload.get("grid", []))
        front = payload.get("pareto_front_10d", [])
        if not isinstance(front, list):
            raise ValueError("pareto_front_10d must be a list")
        archive.pareto_front_10d = [ParetoTrace10D.from_json(item) for item in front]
        archive.total_evaluations = _nonnegative_int(payload.get("total_evaluations", 0), "total_evaluations")
        counts = payload.get("cell_eval_counts", {})
        if not isinstance(counts, dict):
            raise ValueError("cell_eval_counts must be an object")
        for cell_key, count in counts.items():
            if not isinstance(cell_key, str) or not cell_key:
                raise ValueError("bad cell_eval_counts key")
            archive.cell_eval_counts[cell_key] = _nonnegative_int(count, "cell_eval_count")
        missions = payload.get("missions_4d", {})
        if not isinstance(missions, dict):
            raise ValueError("missions_4d must be an object")
        for mission, traces in missions.items():
            if not isinstance(mission, str) or not isinstance(traces, list):
                raise ValueError("bad missions_4d entry")
            archive.missions_4d[mission] = [ParetoTrace.from_json(t) for t in traces]
        return archive

    def summary(self) -> Dict[str, Any]:
        return {
            "grid_cells_occupied": len(self.grid),
            "pareto_front_10d_size": len(self.pareto_front_10d),
            "total_evaluations": int(self.total_evaluations),
            "novelty_epsilon_explore": NOVELTY_EPSILON_EXPLORE,
            "e1_prior_cap": E1_PRIOR_CAP,
        }


def load_archive(path) -> MapElitesArchive:
    """Load a persisted archive (fail-closed on a corrupt/unknown schema)."""
    source = Path(path)
    if not source.is_file():
        return MapElitesArchive()
    with source.open("r", encoding="utf-8") as handle:
        return MapElitesArchive.from_json(json.load(handle))


def save_archive(archive: MapElitesArchive, path) -> None:
    """Atomically persist the archive (tmp file + os.replace, no partial state)."""
    import os
    import tempfile

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="." + target.name + ".", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(archive.to_json(), handle, indent=2, sort_keys=True, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(target))
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
