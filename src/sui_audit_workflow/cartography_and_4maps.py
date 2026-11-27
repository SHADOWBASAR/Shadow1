"""4-Map Mathematical Cartography, NAVI Prime Graph & Multi-Window Accumulation Tracker.

Synthesizes the architectural specifications from `ARCHITWEKTURIDEEN` (doc_01 - doc_10):
1. Map 1 — Program Map: Packages, PackageVersion, Modules, EntryFunctions, Abilities,
   Capabilities, Read/Write sets, and Decompiler/AST hooks (tree-sitter-move / Revela).
2. Map 2 — State Map: Sui SharedObject vs. OwnedObject, Object Versions, Dynamic Fields,
   and Upgrade Compatibility (`OldObjectState x NewPackageLogic`).
3. Map 3 — Economic Map: NAVI Prime & Multi-Protocol DeFi topology (`NaviMarket`, `Reserve`,
   `CollateralAsset`, `DebtAsset`, `OracleFeed`, `PriceEpoch`, `Pool`, `Vault`, `Router`)
   with explicit conservation, solvency, share-accounting, and rounding invariants.
4. Map 4 — Causal & Accumulation Map:
   - Multi-step causal chains (`Action changes X -> X influences Y -> Y enables Z`).
   - 6 formal causal edge types (`PRODUCES_MISPRICING`, `PROPAGATES_ACCOUNTING_DRIFT`,
     `ENABLES_CAPITAL_AMPLIFICATION`, `MONETIZES_VIA_LIQUIDATION`,
     `MONETIZES_VIA_FLASH_LOAN`, `MASKS_WITH_DUST`).
   - Multi-Window Accumulation Tracker (`intra_ptb`, `short_checkpoint`, `medium_drift`,
     `cross_version`, `cross_integration`) for detecting Micro-drain, State priming,
     Split execution, Cross-protocol feedback, and Upgrade regression (doc_07).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from .defensive_math_and_antifp_guard import compute_artifact_digest_sha256
from .memory_graph import CogneePropertyGraph, ExtractedModuleGraph, SophiaEpisodicMemory

DOC_PACKAGE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9-]{0,63}\Z")
MOVE_PACKAGE_DIGEST_PATTERN = re.compile(r"^(?:0x)?[0-9a-fA-F]{64}\Z")
HEX_RECEIPT_DIGEST_PATTERN = re.compile(r"^(?:0[xX])?[0-9a-fA-F]{32,}\Z")


def parse_version_tuple(value: str) -> tuple[int, ...]:
    """Parse dotted unsigned integer version components (matches version_map_pilot)."""
    if not isinstance(value, str) or not value or any(
        not piece.isascii() or not piece.isdecimal() for piece in value.split(".")
    ):
        raise ValueError(f"invalid package version: {value!r}")
    return tuple(int(piece) for piece in value.split("."))


def is_version_in_affected_interval(version: str, first_affected: str, first_fixed: str) -> bool:
    """Evaluate half-open interval semantics: first_affected <= version < first_fixed."""
    v = parse_version_tuple(version)
    return parse_version_tuple(first_affected) <= v < parse_version_tuple(first_fixed)


def validate_atlas_identity_separation(
    doc_package_key: str,
    move_package_digest: str,
    *,
    documents_edges: list[dict[str, Any]] | None = None,
    require_documents_edge: bool = True,
) -> dict[str, Any]:
    """Enforce strict Quality Atlas identity law: doc_package_key != move_package_digest via DOCUMENTS."""
    if not isinstance(doc_package_key, str) or not DOC_PACKAGE_KEY_PATTERN.fullmatch(doc_package_key):
        raise ValueError(f"invalid doc_package_key: {doc_package_key!r}")
    if not isinstance(move_package_digest, str) or not MOVE_PACKAGE_DIGEST_PATTERN.fullmatch(move_package_digest):
        raise ValueError(f"invalid move_package_digest: {move_package_digest!r}")
    if doc_package_key.lower() == move_package_digest.lower():
        raise ValueError("Identity law violation: doc_package_key must never equal move_package_digest")

    matching_edges = [
        edge
        for edge in (documents_edges or [])
        if str(edge.get("edge_type", "")).upper() == "DOCUMENTS"
        and str(edge.get("doc_package_key", "")) == doc_package_key
        and str(edge.get("move_package_digest", "")).lower() == move_package_digest.lower()
    ]
    if require_documents_edge and not matching_edges:
        raise ValueError(
            f"Missing explicit DOCUMENTS edge linking doc_package_key={doc_package_key!r} "
            f"to move_package_digest={move_package_digest!r}"
        )
    return {
        "doc_package_key": doc_package_key,
        "move_package_digest": move_package_digest.lower(),
        "documents_edge_verified": bool(matching_edges),
        "documents_edge_count": len(matching_edges),
    }


def verify_parallax_replay_receipt(
    replay_receipt: dict[str, Any] | None,
    *,
    expected_artifact_digest: str | None = None,
) -> tuple[bool, str]:
    """Validate a local PARALLAX (:9002/:9005) replay receipt before setting reproduced_on_fork=True."""
    if not isinstance(replay_receipt, dict) or not replay_receipt:
        return False, "missing_replay_receipt"
    digest = str(
        replay_receipt.get("receipt_sha256")
        or replay_receipt.get("tx_digest")
        or replay_receipt.get("digest")
        or ""
    ).strip()
    if not HEX_RECEIPT_DIGEST_PATTERN.fullmatch(digest):
        return False, "missing_or_invalid_receipt_hex_digest"
    digest_norm = digest[2:].lower() if digest.lower().startswith("0x") else digest.lower()

    checkpoint = replay_receipt.get("checkpoint", replay_receipt.get("checkpoint_seq", 0))
    if not isinstance(checkpoint, int) or isinstance(checkpoint, bool) or checkpoint <= 0:
        return False, "missing_positive_checkpoint"
    patched_control = replay_receipt.get("patched_control_passed")
    if patched_control is False:
        return False, "patched_control_failed"
    if patched_control is not True:
        return False, "patched_control_not_verified"

    exp_digest_raw = (
        expected_artifact_digest
        if expected_artifact_digest is not None
        else replay_receipt.get("expected_artifact_digest")
    )
    if exp_digest_raw is None and "artifact_digest_sha256" in replay_receipt:
        exp_digest_raw = replay_receipt.get("artifact_digest_sha256")
    exp_digest_norm: str | None = None
    if exp_digest_raw is not None:
        exp_str = str(exp_digest_raw).strip()
        if not HEX_RECEIPT_DIGEST_PATTERN.fullmatch(exp_str):
            return False, "invalid_expected_artifact_digest"
        exp_digest_norm = exp_str[2:].lower() if exp_str.lower().startswith("0x") else exp_str.lower()

    if "artifact_bytes_hex" in replay_receipt and replay_receipt.get("artifact_bytes_hex") is not None:
        raw_hex = replay_receipt.get("artifact_bytes_hex")
        if not isinstance(raw_hex, str):
            return False, "invalid_artifact_bytes_hex"
        raw_hex_clean = raw_hex.strip()
        if raw_hex_clean.lower().startswith("0x"):
            raw_hex_clean = raw_hex_clean[2:]
        try:
            raw_bytes = bytes.fromhex(raw_hex_clean)
        except ValueError:
            return False, "invalid_artifact_bytes_hex"
        computed_digest = compute_artifact_digest_sha256(raw_bytes)
        target_digest = exp_digest_norm if exp_digest_norm is not None else digest_norm
        if computed_digest != target_digest:
            return False, "artifact_digest_mismatch"
    elif exp_digest_norm is not None:
        recorded_artifact_digest = replay_receipt.get("artifact_digest_sha256")
        if recorded_artifact_digest is not None:
            rec_str = str(recorded_artifact_digest).strip()
            rec_norm = rec_str[2:].lower() if rec_str.lower().startswith("0x") else rec_str.lower()
            if rec_norm != exp_digest_norm:
                return False, "artifact_digest_mismatch"
        elif digest_norm != exp_digest_norm:
            return False, "artifact_digest_mismatch"

    status = str(replay_receipt.get("status", "")).upper()
    reproduced_flag = (
        replay_receipt.get("verified") is True
        or replay_receipt.get("diverged") is True
        or status in {"SUCCESS", "VERIFIED", "REPRODUCED"}
        or (isinstance(replay_receipt.get("unpatched_profit_usd"), (int, float))
            and float(replay_receipt["unpatched_profit_usd"]) > 0.0)
    )
    if not reproduced_flag:
        return False, "receipt_not_marked_verified_or_reproduced"
    return True, "verified_parallax_replay_receipt"


def _split_move_identifier_tokens(name: str, type_tag: str | None = None) -> set[str]:
    """Split CamelCase/snake_case Move identifiers & optional TypeTags into word-boundary tokens."""
    tokens: set[str] = set()
    segments = [name]
    if type_tag:
        segments.extend(part for part in str(type_tag).split("::") if part)
    for seg in segments:
        raw_parts = [p for p in re.split(r"[^A-Za-z0-9]+", seg) if p]
        for part in raw_parts:
            camel = re.findall(r"[A-Z]+(?=[A-Z][a-z0-9]|\b)|[A-Z]?[a-z0-9]+", part)
            lower_camel = [c.lower() for c in camel if c]
            tokens.update(lower_camel)
            for idx in range(len(lower_camel) - 1):
                tokens.add(lower_camel[idx] + lower_camel[idx + 1])
    return tokens


CAUSAL_EDGE_TYPES: tuple[str, ...] = (
    "PRODUCES_MISPRICING",
    "PROPAGATES_ACCOUNTING_DRIFT",
    "ENABLES_CAPITAL_AMPLIFICATION",
    "MONETIZES_VIA_LIQUIDATION",
    "MONETIZES_VIA_FLASH_LOAN",
    "MASKS_WITH_DUST",
)

NAVI_PRIME_NODE_LABELS: tuple[str, ...] = (
    "Protocol",
    "PackageVersion",
    "Module",
    "EntryFunction",
    "SharedObject",
    "Capability",
    "Asset",
    "CollateralAsset",
    "DebtAsset",
    "Reserve",
    "NaviMarket",
    "OracleFeed",
    "PriceEpoch",
    "Pool",
    "Vault",
    "Router",
    "Invariant",
    "Integration",
    "ScallopSpool",
    "BucketBottle",
    "SuilendObligation",
    "CetusClmmPool",
    "DeepBookOrderBook",
    "BucketTank",
)

NAVI_PRIME_EDGE_TYPES: tuple[str, ...] = (
    "ACCEPTS_COLLATERAL",
    "ISSUES_DEBT",
    "PRICED_BY",
    "READS",
    "WRITES",
    "USES",
    "UPGRADES_TO",
    "PINS",
    "DEPENDS_ON",
    "HAS_DECIMALS",
    "HAS_WRAPPING",
    "HAS_RISK_PROFILE",
)

TEMPORAL_WINDOWS: tuple[str, ...] = (
    "intra_ptb",
    "short_checkpoint",
    "medium_drift",
    "cross_version",
    "cross_integration",
)


@dataclass(frozen=True)
class AccumulationSequenceMetrics:
    """10 local sequence-family accumulation metrics from doc_07."""

    sequence_family: str
    temporal_window: str
    runs: int
    state_versions: tuple[str, ...]
    cumulative_value_delta: float
    cumulative_reserve_delta: float
    cumulative_share_drift: float
    cumulative_debt_drift: float
    oracle_age_and_deviation: float
    rounding_remainder_sum: int
    unique_state_transitions: int
    version_mix: tuple[str, ...]
    cross_protocol_path_count: int
    reproducibility_score: float
    legitimate_fees: float = 0.0
    market_movement_baseline: float = 0.0
    gas_costs: float = 0.0
    relevant_changes: tuple[str, ...] = ()

    @property
    def net_anomalous_extraction(self) -> float:
        """Compute net unexplained extraction above fees, baseline, and gas (doc_07)."""
        return round(
            self.cumulative_value_delta
            - self.legitimate_fees
            - self.market_movement_baseline
            - self.gas_costs,
            6,
        )

    def should_escalate_to_argon(self, threshold: float = 1e-6) -> bool:
        """Escalate to deep causal analysis only when anomalous drift or invariant drift occurs."""
        return (
            abs(self.net_anomalous_extraction) > threshold
            or abs(self.cumulative_share_drift) > threshold
            or abs(self.cumulative_debt_drift) > threshold
            or self.rounding_remainder_sum > 0
        ) and self.reproducibility_score >= 0.7

    def to_argon_evidence_packet(
        self,
        trigger: str,
        reproduced_on_fork: bool = False,
        *,
        replay_receipt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Produce the compressed Argon evidence packet specified in doc_07 Page 3.

        Fail-closed invariant: ``reproduced_on_fork`` may only be ``True`` when
        accompanied by a verified PARALLAX replay receipt.
        """
        receipt_ok, receipt_reason = verify_parallax_replay_receipt(replay_receipt)
        verified_reproduced = bool(reproduced_on_fork) and receipt_ok
        return {
            "sequence_family": self.sequence_family,
            "temporal_window": self.temporal_window,
            "runs": self.runs,
            "state_versions": list(self.state_versions),
            "per_run_expected_delta": 0,
            "observed_cumulative_delta": (
                "nonzero" if self.should_escalate_to_argon() else "baseline_within_bounds"
            ),
            "net_anomalous_extraction": self.net_anomalous_extraction,
            "cumulative_share_drift": self.cumulative_share_drift,
            "cumulative_debt_drift": self.cumulative_debt_drift,
            "rounding_remainder_sum": self.rounding_remainder_sum,
            "trigger": trigger,
            "reproduced_on_fork": verified_reproduced,
            "replay_receipt_verified": receipt_ok,
            "replay_receipt_reason": receipt_reason,
            "relevant_changes": list(self.relevant_changes),
        }


@dataclass(frozen=True)
class FourMapSnapshot:
    """Synchronized 4-Map Mathematical Cartography snapshot (doc_01, doc_03, doc_06)."""

    program_map: dict[str, Any]
    state_map: dict[str, Any]
    economic_map: dict[str, Any]
    causal_map: dict[str, Any]
    snapshot_sha256: str


class MathematicalCartographer:
    """Builds the 4 Synchronized Maps + Dual Graph (Protocol Graph + Execution Graph)."""

    def __init__(self, memory: SophiaEpisodicMemory, graph: CogneePropertyGraph) -> None:
        self.memory = memory
        self.graph = graph

    def build_four_maps(
        self,
        modules: list[ExtractedModuleGraph],
        package_versions: list[str] | None = None,
        *,
        doc_package_key: str | None = None,
        move_package_digest: str | None = None,
        documents_edges: list[dict[str, Any]] | None = None,
        package_version: str | None = None,
        version_records: list[dict[str, Any]] | None = None,
    ) -> FourMapSnapshot:
        """Extract Program, State, Economic (NAVI Prime + DeFi), and Causal maps from Move modules."""
        pkg_versions = package_versions or ["pkg:v1", "pkg:v2"]
        identity_spine: dict[str, Any] | None = None
        if doc_package_key is not None or move_package_digest is not None:
            if doc_package_key is None or move_package_digest is None:
                raise ValueError("Both doc_package_key and move_package_digest are required for identity spine binding")
            identity_spine = validate_atlas_identity_separation(
                doc_package_key,
                move_package_digest,
                documents_edges=documents_edges,
                require_documents_edge=True,
            )

        version_affected = False
        matched_version_records: list[dict[str, Any]] = []
        if package_version is not None and version_records:
            for rec in version_records:
                if is_version_in_affected_interval(
                    package_version,
                    str(rec["first_affected"]),
                    str(rec["first_fixed"]),
                ):
                    version_affected = True
                    matched_version_records.append(dict(rec))

        # 1. Program Map: Modules, Functions, Capabilities, Read/Write Sets
        program_functions: list[dict[str, Any]] = []
        capabilities: list[str] = []
        hot_potatoes: list[str] = []

        # 2. State Map: Shared Objects, Version Guards, Upgrade Compatibility
        shared_objects: list[dict[str, Any]] = []
        unversioned_shared_mutations: list[str] = []

        # 3. Economic Map: Reserves, Pools, Oracles, Rounding & Share Accounting
        oracle_consumers: list[dict[str, Any]] = []
        rounding_paths: list[dict[str, Any]] = []
        economic_entities: list[dict[str, Any]] = []

        # 4. Causal Map: State-variable touch edges & multi-step causal transitions
        causal_edges: list[dict[str, str]] = []

        for mod in modules:
            for st in mod.structs:
                fq_struct = f"{mod.module_id}::{st.name}"
                if st.classification == "capability":
                    capabilities.append(fq_struct)
                elif st.classification == "hot_potato":
                    hot_potatoes.append(fq_struct)
                elif st.classification == "shared_or_owned_object":
                    has_ver = any(fname == "version" for fname, _ in st.fields)
                    shared_objects.append(
                        {
                            "struct_id": fq_struct,
                            "fields": [f[0] for f in st.fields],
                            "has_version_field": has_ver,
                            "abilities": list(st.abilities),
                        }
                    )
                    # Classify economic entity using word-boundary tokens & optional TypeTag
                    # so e.g. ScallopSpool never collides with substring "pool".
                    ident_tokens = _split_move_identifier_tokens(
                        st.name,
                        getattr(st, "type_tag", None),
                    )
                    for entity_kind, label in (
                        ("reserve", "Reserve"),
                        ("market", "NaviMarket"),
                        ("pool", "Pool"),
                        ("vault", "Vault"),
                        ("oracle", "OracleFeed"),
                        ("spool", "ScallopSpool"),
                        ("bottle", "BucketBottle"),
                        ("obligation", "SuilendObligation"),
                        ("clmm", "CetusClmmPool"),
                        ("orderbook", "DeepBookOrderBook"),
                        ("tank", "BucketTank"),
                    ):
                        if entity_kind in ident_tokens:
                            economic_entities.append(
                                {
                                    "node_id": fq_struct,
                                    "label": label,
                                    "has_version_field": has_ver,
                                    "fields": [f[0] for f in st.fields],
                                }
                            )

            for fn in mod.functions:
                fq_fn = f"{mod.module_id}::{fn.name}"
                program_functions.append(
                    {
                        "function_id": fq_fn,
                        "visibility": fn.visibility,
                        "mutates_shared": fn.mutates_shared,
                        "issues_hot_potato": list(fn.issues_hot_potato),
                        "consumes_hot_potato": list(fn.consumes_hot_potato),
                    }
                )
                if fn.mutates_shared and not fn.checks_version:
                    unversioned_shared_mutations.append(fq_fn)

                if fn.uses_clock_or_oracle:
                    oracle_consumers.append(
                        {
                            "function_id": fq_fn,
                            "checks_staleness": fn.checks_staleness,
                        }
                    )
                    if not fn.checks_staleness:
                        causal_edges.append(
                            {
                                "source": fq_fn,
                                "edge_type": "PRODUCES_MISPRICING",
                                "target": f"{mod.module_id}::valuation_state",
                                "channel": "Zeit",
                            }
                        )

                if fn.has_div_before_mul:
                    rounding_paths.append(
                        {
                            "function_id": fq_fn,
                            "defect": "division_before_multiplication_truncation",
                        }
                    )
                    causal_edges.append(
                        {
                            "source": fq_fn,
                            "edge_type": "PROPAGATES_ACCOUNTING_DRIFT",
                            "target": f"{mod.module_id}::share_or_reserve_accounting",
                            "channel": "Betrag",
                        }
                    )

                if fn.issues_hot_potato:
                    for hp in fn.issues_hot_potato:
                        causal_edges.append(
                            {
                                "source": fq_fn,
                                "edge_type": "ENABLES_CAPITAL_AMPLIFICATION",
                                "target": hp,
                                "channel": "Objekt",
                            }
                        )
                if fn.consumes_hot_potato:
                    for hp in fn.consumes_hot_potato:
                        causal_edges.append(
                            {
                                "source": hp,
                                "edge_type": "MONETIZES_VIA_FLASH_LOAN",
                                "target": fq_fn,
                                "channel": "Objekt",
                            }
                        )

        program_map = {
            "package_versions": pkg_versions,
            "module_count": len(modules),
            "entry_and_public_functions": program_functions,
            "capabilities": capabilities,
            "hot_potato_receipts": hot_potatoes,
            "identity_spine": identity_spine,
            "version_interval_match": {
                "package_version": package_version,
                "version_affected": version_affected,
                "matched_records": matched_version_records,
            } if package_version is not None else None,
        }
        state_map = {
            "shared_and_owned_objects": shared_objects,
            "unversioned_shared_mutations": unversioned_shared_mutations,
            "upgrade_compatibility_risk_count": len(unversioned_shared_mutations),
        }
        economic_map = {
            "navi_and_defi_entities": economic_entities,
            "oracle_consumers": oracle_consumers,
            "rounding_drift_paths": rounding_paths,
            "supported_node_labels": list(NAVI_PRIME_NODE_LABELS),
            "supported_edge_types": list(NAVI_PRIME_EDGE_TYPES),
        }
        causal_map = {
            "causal_edges": causal_edges,
            "supported_causal_edge_types": list(CAUSAL_EDGE_TYPES),
            "supported_temporal_windows": list(TEMPORAL_WINDOWS),
        }

        payload = json.dumps(
            {
                "program_map": program_map,
                "state_map": state_map,
                "economic_map": economic_map,
                "causal_map": causal_map,
            },
            sort_keys=True,
        )
        snap_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return FourMapSnapshot(
            program_map=program_map,
            state_map=state_map,
            economic_map=economic_map,
            causal_map=causal_map,
            snapshot_sha256=snap_hash,
        )


def project_4maps_to_kuzu_l1(
    snapshot: FourMapSnapshot,
    kuzu_engine: Any,
    protocol_name: str = "Sui_DeFi",
) -> dict[str, Any]:
    """Hash-gated projection of Map 3 (`economic_map`) and Map 4 (`CAUSAL_EDGE_TYPES`) into Kùzu L1.

    Uses strictly existing `DualGraphNode` and `DualGraphEdge` tables (0 DDL collision).
    When `snapshot.snapshot_sha256` matches the persisted sentinel node `DG_4MAPS_SNAPSHOT_STATE`,
    returns immediately with `status="SKIPPED_UNCHANGED"` and 0 writes.
    """
    conn = getattr(kuzu_engine, "conn", None)
    if conn is None:
        return {
            "status": "KUZU_NOT_CONNECTED",
            "snapshot_sha256": snapshot.snapshot_sha256,
            "nodes_projected": 0,
            "edges_projected": 0,
        }

    sentinel_id = "DG_4MAPS_SNAPSHOT_STATE"
    try:
        rows, _ = kuzu_engine.query(
            "MATCH (n:DualGraphNode {node_id: $nid}) RETURN n.content_sha256",
            {"nid": sentinel_id},
        )
        if rows and str(rows[0][0]) == snapshot.snapshot_sha256:
            return {
                "status": "SKIPPED_UNCHANGED",
                "snapshot_sha256": snapshot.snapshot_sha256,
                "nodes_projected": 0,
                "edges_projected": 0,
            }
    except Exception:
        pass

    lock_cm = None
    lock_path = getattr(kuzu_engine, "lock_path", None)
    if lock_path is not None:
        try:
            from edge_memory.kuzu_cpg_engine import acquire_edge_writer_lock
            lock_cm = acquire_edge_writer_lock(lock_path)
            lock_cm.__enter__()
        except Exception:
            lock_cm = None

    nodes_projected = 0
    edges_projected = 0
    causal_types_seen: set[str] = set()
    allowed_causal = set(CAUSAL_EDGE_TYPES)

    def _merge_node(
        node_id: str,
        map_layer: str,
        node_label: str,
        channel: str,
        title: str,
        props: dict[str, Any],
    ) -> None:
        nonlocal nodes_projected
        props_str = json.dumps(props, sort_keys=True)
        sha = hashlib.sha256(f"{node_id}|{props_str}".encode("utf-8")).hexdigest()
        conn.execute(
            "MERGE (d:DualGraphNode {node_id: $nid}) "
            "SET d.graph_plane = 'PROTOCOL_GRAPH', d.map_layer = $layer, d.node_label = $lbl, "
            "d.protocol_name = $proto, d.package_version = $ver, d.channel = $ch, "
            "d.title = $title, d.properties_json = $props, d.content_sha256 = $sha",
            {
                "nid": node_id,
                "layer": map_layer,
                "lbl": node_label,
                "proto": protocol_name,
                "ver": ",".join(snapshot.program_map.get("package_versions", []) or ["v1"]),
                "ch": channel,
                "title": title[:160],
                "props": props_str,
                "sha": sha,
            },
        )
        nodes_projected += 1

    try:
        # 1. Project Map 3 Economic Map entities, oracle consumers, and rounding paths
        econ = snapshot.economic_map or {}
        for entity in econ.get("navi_and_defi_entities", []) or []:
            raw_id = str(entity.get("node_id") or "")
            if not raw_id:
                continue
            nid = f"DG_MAP3_ECON_{raw_id}"
            _merge_node(
                node_id=nid,
                map_layer="Map3_EconomicMap",
                node_label=str(entity.get("label") or "EconomicEntity"),
                channel="Betrag",
                title=raw_id,
                props={
                    "source": "cartography_and_4maps",
                    "has_version_field": bool(entity.get("has_version_field", False)),
                    "fields": list(entity.get("fields", [])),
                    "snapshot_sha256": snapshot.snapshot_sha256,
                },
            )

        for oc in econ.get("oracle_consumers", []) or []:
            fn_id = str(oc.get("function_id") or "")
            if not fn_id:
                continue
            nid = f"DG_MAP3_ORACLE_CONSUMER_{fn_id}"
            _merge_node(
                node_id=nid,
                map_layer="Map3_EconomicMap",
                node_label="OracleConsumer",
                channel="Zeit",
                title=fn_id,
                props={
                    "source": "cartography_and_4maps",
                    "checks_staleness": bool(oc.get("checks_staleness", False)),
                    "snapshot_sha256": snapshot.snapshot_sha256,
                },
            )

        for rp in econ.get("rounding_drift_paths", []) or []:
            fn_id = str(rp.get("function_id") or "")
            if not fn_id:
                continue
            nid = f"DG_MAP3_ROUNDING_{fn_id}"
            _merge_node(
                node_id=nid,
                map_layer="Map3_EconomicMap",
                node_label="RoundingPath",
                channel="Betrag",
                title=fn_id,
                props={
                    "source": "cartography_and_4maps",
                    "defect": str(rp.get("defect") or "rounding_drift"),
                    "snapshot_sha256": snapshot.snapshot_sha256,
                },
            )

        # 2. Project Map 4 Causal Edges across all 6 canonical CAUSAL_EDGE_TYPES
        causal = snapshot.causal_map or {}
        for edge in causal.get("causal_edges", []) or []:
            src = str(edge.get("source") or "").strip()
            dst = str(edge.get("target") or "").strip()
            etype = str(edge.get("edge_type") or "").strip()
            ch = str(edge.get("channel") or "Betrag").strip()
            if not src or not dst or etype not in allowed_causal:
                continue
            src_nid = f"DG_MAP4_{src}"
            dst_nid = f"DG_MAP4_{dst}"
            _merge_node(
                node_id=src_nid,
                map_layer="Map4_CausalMap",
                node_label="CausalEndpoint",
                channel=ch,
                title=src,
                props={"source": "cartography_and_4maps", "snapshot_sha256": snapshot.snapshot_sha256},
            )
            _merge_node(
                node_id=dst_nid,
                map_layer="Map4_CausalMap",
                node_label="CausalEndpoint",
                channel=ch,
                title=dst,
                props={"source": "cartography_and_4maps", "snapshot_sha256": snapshot.snapshot_sha256},
            )
            edge_id = f"DGE_4MAP_{hashlib.sha256(f'{src_nid}|{etype}|{dst_nid}'.encode('utf-8')).hexdigest()[:16]}"
            eprops = json.dumps(
                {
                    "source": "cartography_and_4maps",
                    "causal_edge_type": etype,
                    "snapshot_sha256": snapshot.snapshot_sha256,
                },
                sort_keys=True,
            )
            conn.execute(
                "MATCH (a:DualGraphNode {node_id: $src}), (b:DualGraphNode {node_id: $dst}) "
                "MERGE (a)-[r:DualGraphEdge {edge_id: $eid}]->(b) "
                "ON CREATE SET r.edge_type = $etype, r.channel = $ch, r.properties_json = $props",
                {
                    "src": src_nid,
                    "dst": dst_nid,
                    "eid": edge_id,
                    "etype": etype,
                    "ch": ch,
                    "props": eprops,
                },
            )
            edges_projected += 1
            causal_types_seen.add(etype)

        # 3. Persist hash-gate sentinel node
        conn.execute(
            "MERGE (s:DualGraphNode {node_id: $nid}) "
            "SET s.graph_plane = 'PROTOCOL_GRAPH', s.map_layer = 'Map4_SnapshotSentinel', "
            "s.node_label = 'FourMapSnapshot', s.protocol_name = $proto, s.package_version = 'v13', "
            "s.channel = 'Meta', s.title = '4-Maps Kuzu L1 Projection State', "
            "s.properties_json = $props, s.content_sha256 = $sha",
            {
                "nid": sentinel_id,
                "proto": protocol_name,
                "props": json.dumps(
                    {
                        "nodes_projected": nodes_projected,
                        "edges_projected": edges_projected,
                        "causal_edge_types": sorted(causal_types_seen),
                    },
                    sort_keys=True,
                ),
                "sha": snapshot.snapshot_sha256,
            },
        )
    finally:
        if lock_cm is not None:
            try:
                lock_cm.__exit__(None, None, None)
            except Exception:
                pass

    return {
        "status": "PROJECTED",
        "snapshot_sha256": snapshot.snapshot_sha256,
        "nodes_projected": nodes_projected,
        "edges_projected": edges_projected,
        "causal_edge_types_projected": sorted(causal_types_seen),
    }
