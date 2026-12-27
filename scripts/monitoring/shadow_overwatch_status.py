#!/usr/bin/env python3
"""Monitoring entrypoint for SHADOW Overwatch live probes.

Offline checks and output validation remain owned by the established ops
implementation. This entrypoint keeps the same read-only probe contract while
binding the Azure SSH probe to the active primary from config/environments.json
instead of the previous heavy-verifier address.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from scripts.ops import shadow_overwatch_status as _ops


ACTIVE_AZURE_PRIMARY_HOST = "172.191.172.47"

# Module-level aliases preserve the existing synthetic monkeypatch boundary;
# tests never open sockets or invoke cloud/SSH commands.
_probe_tcp = _ops._probe_tcp
_probe_gcp_live_telemetry = _ops._probe_gcp_live_telemetry
_probe_ssh_readonly = _ops._probe_ssh_readonly
_validate_output_path = _ops._validate_output_path


def collect_live_probes(
    *,
    gcp_spot_host: str = "20.91.202.61",
    gcp_heavy_host: str = "20.83.33.78",
    azure_host: str = ACTIVE_AZURE_PRIMARY_HOST,
    jetson_host: str = "192.168.178.36",
    pc_host: str = "192.168.178.61",
    probe_timeout_s: float = 1.5,
    enable_ssh: bool = False,
    skip_gcp_telemetry: bool = True,
    azure_ssh_target: str | None = None,
    gcp_heavy_ssh_target: str | None = None,
    jetson_ssh_target: str = "or@192.168.178.36",
    pc_ssh_target: str = "ff@192.168.178.61",
) -> dict[str, Any]:
    """Run bounded read-only probes with the active Azure primary as SSH target."""
    tcp_probes = {
        "gcp_spot_ssh_22": _probe_tcp(gcp_spot_host, 22, timeout_s=probe_timeout_s),
        "gcp_spot_prometheus_9101": _probe_tcp(gcp_spot_host, 9101, timeout_s=probe_timeout_s),
        "gcp_spot_parallax_9002": _probe_tcp(gcp_spot_host, 9002, timeout_s=probe_timeout_s),
        "gcp_heavy_ssh_22": _probe_tcp(gcp_heavy_host, 22, timeout_s=probe_timeout_s),
        "gcp_heavy_prometheus_9101": _probe_tcp(gcp_heavy_host, 9101, timeout_s=probe_timeout_s),
        "gcp_heavy_fork_9006": _probe_tcp(gcp_heavy_host, 9006, timeout_s=probe_timeout_s),
        "azure_ssh_22": _probe_tcp(azure_host, 22, timeout_s=probe_timeout_s),
        "jetson_ssh_22": _probe_tcp(jetson_host, 22, timeout_s=probe_timeout_s),
        "pc_ssh_22": _probe_tcp(pc_host, 22, timeout_s=probe_timeout_s),
        "pc_neo4j_http_7474": _probe_tcp(pc_host, 7474, timeout_s=probe_timeout_s),
        "pc_neo4j_bolt_7687": _probe_tcp(pc_host, 7687, timeout_s=probe_timeout_s),
    }
    ssh_probes: dict[str, Any] = {}
    if enable_ssh:
        az_target = azure_ssh_target or os.environ.get(
            "SHADOW_AZURE_SSH_TARGET", f"azureuser@{azure_host}"
        )
        if tcp_probes["azure_ssh_22"]["reachable"]:
            ssh_probes["azure"] = _probe_ssh_readonly(
                az_target, timeout_s=max(2.0, probe_timeout_s)
            )
        else:
            ssh_probes["azure"] = {
                "target": az_target,
                "ok": False,
                "status": "SKIPPED_TCP_22_UNREACHABLE",
            }
        if tcp_probes["jetson_ssh_22"]["reachable"]:
            ssh_probes["jetson"] = _probe_ssh_readonly(
                jetson_ssh_target, timeout_s=max(2.0, probe_timeout_s)
            )
        else:
            ssh_probes["jetson"] = {
                "target": jetson_ssh_target,
                "ok": False,
                "status": "SKIPPED_TCP_22_UNREACHABLE",
            }
        if tcp_probes["pc_ssh_22"]["reachable"]:
            ssh_probes["pc"] = _probe_ssh_readonly(
                pc_ssh_target, timeout_s=max(2.0, probe_timeout_s)
            )
        else:
            ssh_probes["pc"] = {
                "target": pc_ssh_target,
                "ok": False,
                "status": "SKIPPED_TCP_22_UNREACHABLE",
            }

    gcp_telemetry: dict[str, Any] = {}
    if not skip_gcp_telemetry:
        for role, instance, zone, project in (
            ("node1_spot", "shadow-spot-recovery", "europe-west3-a", "cs-poc-ztew0bop6s0tpsplajemt7d"),
            ("node2_heavy", "shadow-gcp-worker", "europe-west3-b", "groovy-camera-517513-i1"),
        ):
            probe = _probe_gcp_live_telemetry(
                instance=instance,
                zone=zone,
                project=project,
                timeout_s=max(10.0, probe_timeout_s * 5),
            )
            gcp_telemetry[role] = {
                **probe,
                "instance": instance,
                "zone": zone,
                "project": project,
            }

    return {
        "probed_at": datetime.now(timezone.utc).isoformat(),
        "probe_timeout_s": probe_timeout_s,
        "ssh_enabled": enable_ssh,
        "tcp": tcp_probes,
        "ssh": ssh_probes,
        "gcp_telemetry": gcp_telemetry,
    }


def main(argv: list[str] | None = None) -> int:
    """Reuse offline checks and writers, replacing only live probe collection."""
    args = _ops.build_arg_parser().parse_args(argv)
    report = _ops.collect_offline_ci_report(Path(args.repo_root))
    if args.live:
        report["mode"] = "live"
        live_res = collect_live_probes(
            probe_timeout_s=max(0.2, float(args.probe_timeout)),
            enable_ssh=bool(args.ssh),
            skip_gcp_telemetry=bool(args.skip_gcp_telemetry),
        )
        report["live_probes"] = live_res
        report["network_calls_executed"] = (
            len(live_res.get("tcp") or {})
            + len(live_res.get("ssh") or {})
            + len(live_res.get("gcp_telemetry") or {})
        )

    if args.json_out:
        out_json = _validate_output_path(args.json_out)
        _ops._atomic_write_text(out_json, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    if args.md_out:
        out_md = _validate_output_path(args.md_out)
        _ops._atomic_write_text(out_md, _ops.render_markdown_summary(report))

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("overall_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
