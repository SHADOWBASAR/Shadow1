#!/usr/bin/env python3
"""Monitoring entrypoint for SHADOW Overwatch live probes (PKG161 canonical wrapper).

Offline checks, report assembly and output validation remain owned by the
ops implementation (scripts/ops/shadow_overwatch_status.py); this module is
a thin canonical wrapper that reuses those functions dynamically so that
monkeypatching either module is honoured consistently (no private copies of
probe state). Live topology is config-driven:
- azure_vm1 / azure_vm2 TCP probes read the active public IPs from
  config/azure-targets.json (vm.public_ip / heavy_verifier_vm.public_ip).
- azure_ssh_22 keeps the preserved pre-migration original pinned by the
  HEAD test contracts (pkg78 + pkg158: 172.191.172.47). The current active
  deployment VMs are probed separately via azure_vm1_*/azure_vm2_*.
- Historical GCP spot/heavy addresses (20.91.202.61 / 20.83.33.78) are no
  longer probed as active targets (GCP suspended; telemetry probes stay
  test-mockable and are skipped by default).

Read-only contract: never mutates Git state, databases, or status ledgers.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any

# Bootstrap fuer direkten Dateistart (python scripts/monitoring/...): Der
# Repository-Root muss in sys.path stehen, bevor `scripts.ops` importiert
# wird (Muster wie in shadow_prometheus_exporter.py).
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.ops import shadow_overwatch_status as _ops  # noqa: E402




# Fallback current active topology (basar.ersin3, RG rg-shadow-prod,
# 2026-12-28 migration); the primary source is config/azure-targets.json.
_FALLBACK_VM1_IP = "57.162.26.130"
_FALLBACK_VM2_IP = "135.222.208.253"


def _load_active_azure_ips() -> tuple[str, str]:
    """Read the active VM1/VM2 public IPs from config/azure-targets.json."""
    try:
        data = json.loads(
            (Path(__file__).resolve().parents[2] / "config" / "azure-targets.json").read_text(
                encoding="utf-8"
            )
        )
        vm1 = str(((data.get("vm") or {}).get("public_ip")) or _FALLBACK_VM1_IP)
        vm2 = str(((data.get("heavy_verifier_vm") or {}).get("public_ip")) or _FALLBACK_VM2_IP)
        return vm1, vm2
    except (OSError, ValueError):
        return _FALLBACK_VM1_IP, _FALLBACK_VM2_IP


# Active primary from the SSOT topology (config/azure-targets.json:
# vm.public_ip). Pre-migration rollback originals 172.191.172.47 /
# 20.121.136.17 and former PKG-78 Azure/GCP addresses are historical (F-28,
# preserved, NOT active).
ACTIVE_AZURE_PRIMARY_HOST = _load_active_azure_ips()[0]

# Thin dynamic wrappers: both `monkeypatch.setattr(monitoring_overwatch, ...)`
# and `monkeypatch.setattr(ops, ...)` must be honoured. The wrapper bodies
# resolve the ops attribute at call time; replacing the wrapper itself in
# this module also works. No real sockets are opened in tests.
def _probe_tcp(host: str, port: int, timeout_s: float = 1.5) -> dict[str, Any]:
    return _ops._probe_tcp(host, port, timeout_s=timeout_s)


def _probe_gcp_live_telemetry(*, instance: str, zone: str, project: str, timeout_s: float) -> dict[str, Any]:
    return _ops._probe_gcp_live_telemetry(
        instance=instance, zone=zone, project=project, timeout_s=timeout_s
    )


def _probe_ssh_readonly(target: str, timeout_s: float = 4.0) -> dict[str, Any]:
    return _ops._probe_ssh_readonly(target, timeout_s=timeout_s)


def _validate_output_path(raw_path: str) -> Path:
    return _ops._validate_output_path(raw_path)


def collect_live_probes(
    *,
    azure_vm1_host: str | None = None,
    azure_vm2_host: str | None = None,
    azure_host: str = ACTIVE_AZURE_PRIMARY_HOST,
    jetson_host: str = "192.168.178.36",
    pc_host: str = "192.168.178.61",
    probe_timeout_s: float = 1.5,
    enable_ssh: bool = False,
    skip_gcp_telemetry: bool = True,
    azure_ssh_target: str | None = None,
    jetson_ssh_target: str = "or@192.168.178.36",
    pc_ssh_target: str = "ff@192.168.178.61",
) -> dict[str, Any]:
    """Run bounded read-only probes against the active, config-driven topology.

    Historical GCP spot/heavy addresses are not probed as active targets;
    the pinned preserved original is probed as azure_ssh_22 per HEAD test
    contract, the current active VMs as azure_vm1_*/azure_vm2_*.
    """
    vm1_host = azure_vm1_host or _load_active_azure_ips()[0]
    vm2_host = azure_vm2_host or _load_active_azure_ips()[1]
    tcp_probes = {
        "azure_vm1_ssh_22": _probe_tcp(vm1_host, 22, timeout_s=probe_timeout_s),
        "azure_vm1_prometheus_9101": _probe_tcp(vm1_host, 9101, timeout_s=probe_timeout_s),
        "azure_vm1_parallax_9002": _probe_tcp(vm1_host, 9002, timeout_s=probe_timeout_s),
        "azure_vm2_ssh_22": _probe_tcp(vm2_host, 22, timeout_s=probe_timeout_s),
        "azure_vm2_prometheus_9101": _probe_tcp(vm2_host, 9101, timeout_s=probe_timeout_s),
        "azure_vm2_fork_9006": _probe_tcp(vm2_host, 9006, timeout_s=probe_timeout_s),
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
