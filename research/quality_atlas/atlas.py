"""Offline atlas of manually curated, public documentation/UI quality corrections.

Nodes alone have no timestamp. For an --as-of query, a node is known only when
it participates in at least one edge whose provenance date is already known.
No relationship (especially shipment) is inferred from another relationship.
"""

import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


KINDS = frozenset({"issue", "change", "release", "component"})
RELATIONS = {
    "addresses": ("change", "issue"),
    "touches": ("change", "component"),
    "shipped_in": ("change", "release"),
}
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


class AtlasError(ValueError):
    """Invalid curated input or query."""


def require_object(value, keys, context):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise AtlasError(f"{context}: expected exactly {', '.join(keys)}")


def require_text(value, context):
    if not isinstance(value, str) or not value.strip():
        raise AtlasError(f"{context}: expected nonempty string")


def parse_date(value, context):
    if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
        raise AtlasError(f"{context}: expected YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise AtlasError(f"{context}: invalid calendar date") from exc


def validate_source(value, context):
    require_text(value, context)
    if any(char.isspace() or ord(char) < 32 for char in value):
        raise AtlasError(f"{context}: expected absolute HTTPS URL")
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme == "https"
            and bool(parsed.netloc)
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
        # Accessing port detects malformed port syntax.
        if valid:
            _ = parsed.port
    except ValueError as exc:
        raise AtlasError(f"{context}: invalid HTTPS URL") from exc
    if not valid:
        raise AtlasError(f"{context}: expected absolute HTTPS URL")


def validate(data):
    require_object(data, ("nodes", "edges"), "input")
    nodes, edges = data["nodes"], data["edges"]
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise AtlasError("nodes and edges must be arrays")
    by_id = {}
    for index, node in enumerate(nodes):
        context = f"nodes[{index}]"
        require_object(node, ("id", "kind", "label"), context)
        for key in ("id", "kind", "label"):
            require_text(node[key], f"{context}.{key}")
        if node["kind"] not in KINDS:
            raise AtlasError(f"{context}.kind: unsupported kind")
        if node["id"] in by_id:
            raise AtlasError(f"{context}.id: duplicate ID")
        by_id[node["id"]] = node

    for index, edge in enumerate(edges):
        context = f"edges[{index}]"
        require_object(edge, ("src", "rel", "dst", "source", "known_at"), context)
        for key in ("src", "rel", "dst"):
            require_text(edge[key], f"{context}.{key}")
        if edge["rel"] not in RELATIONS:
            raise AtlasError(f"{context}.rel: unsupported relation")
        if edge["src"] not in by_id or edge["dst"] not in by_id:
            raise AtlasError(f"{context}: endpoint does not exist")
        src_kind, dst_kind = RELATIONS[edge["rel"]]
        if (by_id[edge["src"]]["kind"], by_id[edge["dst"]]["kind"]) != (src_kind, dst_kind):
            raise AtlasError(f"{context}: relation endpoint kinds must be {src_kind} -> {dst_kind}")
        validate_source(edge["source"], f"{context}.source")
        parse_date(edge["known_at"], f"{context}.known_at")
    return by_id, edges


def select(data, about=None, as_of=None):
    by_id, edges = validate(data)
    if about is not None and about not in by_id:
        raise AtlasError(f"unknown --about node: {about}")
    if as_of is not None:
        cutoff = parse_date(as_of, "--as-of")
        edges = [edge for edge in edges if parse_date(edge["known_at"], "known_at") <= cutoff]
        # A node carries no independently verified observation date.
        visible = {id_ for edge in edges for id_ in (edge["src"], edge["dst"])}
    else:
        visible = set(by_id)

    if about is not None:
        if about not in visible:
            visible = set()
        else:
            adjacency = {id_: set() for id_ in visible}
            for edge in edges:
                adjacency[edge["src"]].add(edge["dst"])
                adjacency[edge["dst"]].add(edge["src"])
            seen = {about}
            pending = [about]
            while pending:
                current = pending.pop()
                new = adjacency[current] - seen
                seen.update(new)
                pending.extend(sorted(new))
            visible = seen

    return {
        "nodes": sorted((by_id[id_] for id_ in visible), key=lambda node: node["id"]),
        "edges": sorted(
            (edge for edge in edges if edge["src"] in visible and edge["dst"] in visible),
            key=lambda edge: (edge["src"], edge["rel"], edge["dst"], edge["known_at"], edge["source"]),
        ),
    }


def ingest_controller_feedback(
    atlas_data: dict,
    findings_or_outcomes: list[dict],
    *,
    source_url: str = "https://github.com/shadow1/feedback",
    default_date: str | None = None,
) -> dict:
    """Ingest controller findings/outcomes as nodes and edges into the Atlas graph."""
    if not isinstance(atlas_data, dict) or "nodes" not in atlas_data or "edges" not in atlas_data:
        raise AtlasError("atlas_data must contain 'nodes' and 'edges'")

    curr_date = default_date or date.today().isoformat()
    by_id = {node["id"]: node for node in atlas_data.get("nodes", [])}
    edges = list(atlas_data.get("edges", []))

    for idx, item in enumerate(findings_or_outcomes):
        finding_id = str(item.get("finding_id") or f"FINDING-{idx+1:03d}")
        component_id = str(item.get("target_module") or item.get("module") or "unknown_component")
        protocol = str(item.get("protocol") or item.get("protocol_slug") or "unknown_protocol")
        defect_class = item.get("defect_class") or item.get("taxonomy_class") or item.get("shadow_defect_class")

        issue_id = f"issue:{finding_id}"
        change_id = f"change:{finding_id}"
        comp_id = f"comp:{protocol}::{component_id}"

        issue_label = f"Defect: {finding_id} [{defect_class}]" if defect_class else f"Defect: {finding_id}"
        if issue_id not in by_id:
            node = {"id": issue_id, "kind": "issue", "label": issue_label}
            by_id[issue_id] = node
        if change_id not in by_id:
            node = {"id": change_id, "kind": "change", "label": f"Fix/Mitigation: {finding_id}"}
            by_id[change_id] = node
        if comp_id not in by_id:
            node = {"id": comp_id, "kind": "component", "label": f"Module: {protocol}::{component_id}"}
            by_id[comp_id] = node

        # change addresses issue
        edges.append({
            "src": change_id,
            "rel": "addresses",
            "dst": issue_id,
            "source": source_url,
            "known_at": curr_date,
        })
        # change touches component
        edges.append({
            "src": change_id,
            "rel": "touches",
            "dst": comp_id,
            "source": source_url,
            "known_at": curr_date,
        })

        release_tag = item.get("release") or item.get("release_tag") or item.get("target_checkpoint") or item.get("checkpoint_seq")
        if release_tag is not None:
            rel_str = str(release_tag).strip()
            if rel_str:
                release_id = f"release:{rel_str}"
                if release_id not in by_id:
                    by_id[release_id] = {"id": release_id, "kind": "release", "label": f"Release/Checkpoint: {rel_str}"}
                edges.append({
                    "src": change_id,
                    "rel": "shipped_in",
                    "dst": release_id,
                    "source": source_url,
                    "known_at": curr_date,
                })

    updated_data = {
        "nodes": list(by_id.values()),
        "edges": edges,
    }
    validate(updated_data)
    return updated_data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", metavar="INPUT.json", type=Path)
    parser.add_argument("--about", metavar="NODE")
    parser.add_argument("--as-of", metavar="YYYY-MM-DD")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as stream:
            data = json.load(stream)
        output = select(data, args.about, args.as_of)
    except (OSError, UnicodeError, json.JSONDecodeError, AtlasError) as exc:
        parser.exit(2, f"atlas: {exc}\n")
    print(json.dumps(output, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
