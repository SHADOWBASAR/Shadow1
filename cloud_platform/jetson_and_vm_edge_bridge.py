"""================================================================================
SHADOW ASI-ARCH — 4-Tier Edge, Desktop, Azure VM & GCP Swarm Bridge
File: cloud_platform/jetson_and_vm_edge_bridge.py
Target Project: shadow-511912 | Dataset: shadow_asi_arch | Location: europe-west3

Orchestrates the 4-Tier Hardware & Cloud Compute Topology:
  - Tier 1 (Edge Sensor & Tensor Screener): NVIDIA Jetson Orin Nano (`or@192.168.178.36`, USB fallback `10.42.0.61`, 8 GB LPDDR5, 1024 CUDA Cores)
    * Automatic TCP/SSH probe on LAN `192.168.178.36:22` (primary) and `10.42.0.61:22` (USB fallback).
    * When connected, dispatches lightweight edge screening, Sui checkpoint delta filtering,
      and Sophia III episodic cache sync over SSH.
    * When unplugged/offline, seamlessly falls back to Tier 2 (Local PC) + Tier 4 (GCP Cloud Run Swarm)
      with zero interruption.
  - Tier 2 (Local Control Cockpit & Ubuntu Graph Host):
    * Windows PC (16 GB RAM, Intel Core i5-6600): Antigravity IDE, FastMCP, AST parser, fast Z3 prover.
    * Ubuntu PC Neo4j Graph Server (`192.168.178.41:7687` Bolt / `:7474` HTTP, Neo4j 2026).
  - Tier 3 (Heavy Verification Cluster & VM Control):
    * Azure Linux VMs (`Standard_D8s_v5`, 32 GB RAM, `germanywestcentral`): Movy v0.0.4 Sovereign Core,
      Asymptotic Sui Move Prover, Boogie, cvc5/Z3 SMT, and PARALLAX `sui-fork`.
    * GCP Compute VM `shadow-control` (`europe-west3-a`).
  - Tier 4 (Cloud Knowledge & Serverless Swarm): Google Cloud (`shadow-511912`, `europe-west3`)
    * Cloud Run `shadow-adk-swarm`, BigQuery 12-Node Context Graph (`shadow_asi_arch`),
      Apigee API Hub (`europe-central2`), Dataplex Knowledge Catalog, and Cloud Asset Inventory.

Also ingests live Google Cloud Asset Inventory (`gcp_platform_and_asset_inventory`) and
4-Tier hardware telemetry into BigQuery (`kb3_laufzeitwissen`).
================================================================================
"""

from __future__ import annotations

import ctypes
import errno
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from google.cloud import bigquery

os.environ["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"

PROJECT_ID = "shadow-511912"
DATASET_ID = "shadow_asi_arch"
CLOUD_RUN_SWARM_URL = os.getenv(
    "CLOUD_RUN_SWARM_URL",
    "https://shadow-adk-swarm-303598591671.europe-west3.run.app",
)
JETSON_LAN_HOST = "192.168.178.36"
JETSON_USB_FALLBACK = "10.42.0.61"
JETSON_HOST = os.getenv("SHADOW_JETSON_HOST", JETSON_LAN_HOST)
JETSON_USER = os.getenv("SHADOW_JETSON_USER", "or")
JETSON_PORT = int(os.getenv("SHADOW_JETSON_PORT", "22"))

UBUNTU_NEO4J_HOST = os.getenv("SHADOW_UBUNTU_NEO4J_HOST", "192.168.178.41")
UBUNTU_NEO4J_BOLT_PORT = 7687
UBUNTU_NEO4J_HTTP_PORT = 7474

SHADOW_ROOT = Path(os.getenv("SHADOW_ROOT", str(Path(__file__).resolve().parents[1])))
ASSET_JSON_PATH = SHADOW_ROOT / "data" / "corpus" / "gcp_asset_inventory_live.json"

_CONNECTION_REFUSED_ERRNOS = {
    errno.ECONNREFUSED,
    getattr(errno, "WSAECONNREFUSED", 10061),
    111,
    10061,
}
_TIMEOUT_ERRNOS = {
    errno.ETIMEDOUT,
    getattr(errno, "WSAETIMEDOUT", 10060),
    110,
    10060,
}


def _is_timeout_exception(exc: BaseException) -> bool:
    """Return True when an exception represents a probe or RPC timeout."""
    if isinstance(exc, (TimeoutError, socket.timeout, subprocess.TimeoutExpired)):
        return True
    reason = getattr(exc, "reason", None)
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return True
    msg = str(exc).lower()
    return "timed out" in msg or "timeout" in msg


def _measure_system_ram_bytes() -> Optional[int]:
    """Measure physical host RAM in bytes using OS APIs without placeholder defaults."""
    try:
        sys_name = platform.system()
        if sys_name == "Windows":
            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemoryStatusEx()
            stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            if kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)) and stat.ullTotalPhys > 0:
                return int(stat.ullTotalPhys)
            return None

        meminfo = Path("/proc/meminfo")
        if meminfo.exists():
            text = meminfo.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"^MemTotal:\s+(\d+)\s+kB", text, flags=re.MULTILINE)
            if m:
                return int(m.group(1)) * 1024

        if hasattr(os, "sysconf"):
            page_size = os.sysconf("SC_PAGE_SIZE")
            phys_pages = os.sysconf("SC_PHYS_PAGES")
            if page_size > 0 and phys_pages > 0:
                return int(page_size) * int(phys_pages)
    except Exception:
        return None
    return None


def _parse_jetson_ssh_output(ssh_out: str) -> Dict[str, Any]:
    """Parse uname and free -m fields from Jetson SSH probe output when present."""
    parsed: Dict[str, Any] = {}
    lines = [ln.strip() for ln in ssh_out.splitlines() if ln.strip()]
    if lines:
        parsed["host_os"] = lines[0][:200]
    for ln in lines:
        m = re.match(r"^Mem:\s+(\d+)\s+(\d+)\s+(\d+)(?:\s+\d+\s+\d+\s+(\d+))?", ln)
        if m:
            parsed["ram_total_mb"] = int(m.group(1))
            parsed["ram_used_mb"] = int(m.group(2))
            if m.group(4) is not None:
                parsed["ram_available_mb"] = int(m.group(4))
            break
    return parsed


def probe_jetson_orin_nano(
    host: Optional[str] = None, port: int = JETSON_PORT, timeout_sec: float = 1.5
) -> Dict[str, Any]:
    """Probes TCP/SSH reachability to Jetson Orin Nano with primary LAN and USB fallback."""
    candidates = [host or JETSON_HOST, JETSON_USB_FALLBACK] if host != JETSON_USB_FALLBACK else [host]
    seen = set()
    unique_candidates = [c for c in candidates if c and not (c in seen or seen.add(c))]

    configured: Dict[str, Any] = {
        "candidates": unique_candidates,
        "port": port,
        "user": JETSON_USER,
        "lan_host": JETSON_LAN_HOST,
        "usb_fallback": JETSON_USB_FALLBACK,
        "timeout_sec": timeout_sec,
    }
    attempts: List[Dict[str, Any]] = []

    for cand in unique_candidates:
        t0 = time.perf_counter()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout_sec)
        connect_error: Optional[str] = None
        rc: Optional[int] = None
        try:
            rc = sock.connect_ex((cand, port))
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            reachable = (rc == 0)
        except Exception as exc:
            reachable = False
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            connect_error = f"{type(exc).__name__}: {exc}"
        finally:
            sock.close()

        attempts.append({
            "host": cand,
            "port": port,
            "tcp_reachable": reachable,
            "latency_ms": latency_ms,
            "connect_rc": rc,
            "error": connect_error,
        })

        if reachable:
            measured: Dict[str, Any] = {
                "tcp_reachable": True,
                "latency_ms": latency_ms,
                "attempts": attempts,
            }
            unknown: Dict[str, str] = {}
            ssh_bin = shutil.which("ssh") or "ssh"
            ssh_out = ""
            ssh_verified: Any = False
            status = "unknown"

            try:
                proc = subprocess.run(
                    [
                        ssh_bin,
                        "-o",
                        "BatchMode=yes",
                        "-o",
                        "ConnectTimeout=3",
                        "-o",
                        "StrictHostKeyChecking=no",
                        f"{JETSON_USER}@{cand}",
                        "uname -a && free -m",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                measured["ssh_returncode"] = proc.returncode
                ssh_out = (proc.stdout or proc.stderr or "").strip()
                if proc.returncode == 0:
                    ssh_verified = True
                    measured["ssh_verified"] = True
                    parsed = _parse_jetson_ssh_output(ssh_out)
                    measured.update(parsed)
                    if "host_os" not in parsed:
                        unknown["host_os"] = "missing_in_ssh_output"
                    if "ram_total_mb" not in parsed:
                        unknown["ram_total_mb"] = "missing_in_ssh_output"
                    status = "ONLINE_EDGE_WORKER"
                else:
                    ssh_verified = False
                    measured["ssh_verified"] = False
                    status = "TCP_OPEN_SSH_FAILED"
                    unknown["host_os"] = f"ssh_exit_{proc.returncode}"
                    unknown["ram_total_mb"] = f"ssh_exit_{proc.returncode}"
            except FileNotFoundError as exc:
                ssh_verified = "unknown"
                status = "unknown"
                ssh_out = f"Missing ssh client binary: {exc}"
                unknown["ssh_verified"] = "missing_tool:ssh"
                unknown["host_os"] = "missing_tool:ssh"
                unknown["ram_total_mb"] = "missing_tool:ssh"
            except subprocess.TimeoutExpired as exc:
                ssh_verified = "unknown"
                status = "unknown"
                ssh_out = f"SSH probe timed out: {exc}"
                unknown["ssh_verified"] = "timeout"
                unknown["host_os"] = "timeout"
                unknown["ram_total_mb"] = "timeout"
            except Exception as exc:
                ssh_verified = "unknown"
                status = "unknown"
                ssh_out = f"SSH probe error: {exc}"
                unknown["ssh_verified"] = f"error:{type(exc).__name__}"
                unknown["host_os"] = f"error:{type(exc).__name__}"
                unknown["ram_total_mb"] = f"error:{type(exc).__name__}"

            return {
                "node": "Tier-1-Jetson-Orin-Nano",
                "target": f"{JETSON_USER}@{cand}:{port}",
                "reachable": True,
                "ssh_verified": ssh_verified,
                "status": status,
                "latency_ms": latency_ms,
                "fallback_mode": "NONE_DIRECT_EDGE",
                "ssh_probe_output": ssh_out[:400],
                "configured": configured,
                "measured": measured,
                "unknown": unknown,
            }

    all_errored = bool(attempts) and all(a["error"] is not None for a in attempts)
    all_timed_out = bool(attempts) and all(
        (a["connect_rc"] in _TIMEOUT_ERRNOS)
        or (a["error"] is not None and "timeout" in str(a["error"]).lower())
        for a in attempts
    )
    if all_timed_out:
        offline_status = "unknown"
        reason = "timeout"
    elif all_errored:
        offline_status = "unknown"
        reason = "socket_probe_error"
    else:
        offline_status = "STANDBY_UNPLUGGED_FALLBACK_ACTIVE"
        reason = "tcp_unreachable"

    return {
        "node": "Tier-1-Jetson-Orin-Nano",
        "target": f"{JETSON_USER}@{unique_candidates[0]}:{port}" if unique_candidates else "unknown",
        "reachable": False,
        "ssh_verified": False if reason == "tcp_unreachable" else "unknown",
        "status": offline_status,
        "latency_ms": "unknown",
        "fallback_mode": "SEAMLESS_FALLBACK_TO_LOCAL_PC_AND_CLOUD_RUN_SWARM",
        "note": f"LAN ({JETSON_LAN_HOST}) and USB ({JETSON_USB_FALLBACK}) currently unavailable; workloads routed to Local PC + Cloud Run Swarm.",
        "configured": configured,
        "measured": {
            "tcp_reachable": False if reason == "tcp_unreachable" else None,
            "attempts": attempts,
        },
        "unknown": {
            "latency_ms": reason,
            "ssh_verified": reason,
            "host_os": reason,
            "ram_total_mb": reason,
            **({"tcp_reachable": reason, "status": reason} if offline_status == "unknown" else {}),
        },
    }


def probe_ubuntu_neo4j(
    host: str = UBUNTU_NEO4J_HOST,
    bolt_port: int = UBUNTU_NEO4J_BOLT_PORT,
    http_port: int = UBUNTU_NEO4J_HTTP_PORT,
    timeout_sec: float = 1.5,
) -> Dict[str, Any]:
    """Probes TCP reachability to Ubuntu Neo4j Graph Server (Bolt :7687 and HTTP :7474)."""
    bolt_ok = False
    http_ok = False
    configured: Dict[str, Any] = {
        "host": host,
        "bolt_port": bolt_port,
        "http_port": http_port,
        "timeout_sec": timeout_sec,
    }
    measured: Dict[str, Any] = {}
    unknown: Dict[str, str] = {"cypher_service_health": "not_probed_tcp_only"}
    outcomes: Dict[str, str] = {}

    for port, flag_name in [(bolt_port, "bolt"), (http_port, "http")]:
        t0 = time.perf_counter()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout_sec)
        try:
            rc = sock.connect_ex((host, port))
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            if rc == 0:
                if flag_name == "bolt":
                    bolt_ok = True
                else:
                    http_ok = True
                measured[f"{flag_name}_reachable"] = True
                measured[f"{flag_name}_latency_ms"] = latency_ms
                outcomes[flag_name] = "open"
            elif rc in _CONNECTION_REFUSED_ERRNOS:
                measured[f"{flag_name}_reachable"] = False
                measured[f"{flag_name}_latency_ms"] = latency_ms
                outcomes[flag_name] = "refused"
            elif rc in _TIMEOUT_ERRNOS:
                unknown[f"{flag_name}_reachable"] = "timeout"
                outcomes[flag_name] = "timeout"
            else:
                measured[f"{flag_name}_reachable"] = False
                measured[f"{flag_name}_connect_rc"] = rc
                outcomes[flag_name] = f"rc_{rc}"
        except Exception as exc:
            if _is_timeout_exception(exc):
                unknown[f"{flag_name}_reachable"] = "timeout"
                outcomes[flag_name] = "timeout"
            else:
                unknown[f"{flag_name}_reachable"] = f"socket_error:{type(exc).__name__}"
                outcomes[flag_name] = f"error:{type(exc).__name__}"
        finally:
            sock.close()

    if bolt_ok or http_ok:
        status = "TCP_ONLINE"
    elif all(v in ("timeout",) or v.startswith("error:") for v in outcomes.values()):
        status = "unknown"
        unknown["status"] = ",".join(f"{k}:{v}" for k, v in outcomes.items())
    else:
        status = "OFFLINE"

    return {
        "node": "Tier-2-Ubuntu-Neo4j-Graph-Server",
        "host": host,
        "bolt_port": bolt_port,
        "http_port": http_port,
        "bolt_reachable": bolt_ok if "bolt_reachable" in measured else "unknown",
        "http_reachable": http_ok if "http_reachable" in measured else "unknown",
        "status": status,
        "configured": configured,
        "measured": measured,
        "unknown": unknown,
    }


def probe_gcp_vm_shadow_control(
    vm_name: str = "shadow-control",
    zone: str = "europe-west3-a",
) -> Dict[str, Any]:
    """Checks reachability or status of GCP Compute VM shadow-control without default placeholders."""
    configured: Dict[str, Any] = {
        "project": PROJECT_ID,
        "vm_name": vm_name,
        "zone": zone,
    }
    gcloud_bin = (
        shutil.which("gcloud")
        or shutil.which("gcloud.cmd")
        or ("gcloud.cmd" if platform.system() == "Windows" else "gcloud")
    )
    try:
        proc = subprocess.run(
            [
                gcloud_bin,
                "compute",
                "instances",
                "describe",
                vm_name,
                f"--project={PROJECT_ID}",
                f"--zone={zone}",
                "--format=json(status,networkInterfaces[0].networkIP)",
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            reason = f"cli_exit_{proc.returncode}" if proc.returncode != 0 else "empty_cli_output"
            return {
                "node": f"GCP-VM-{vm_name}",
                "zone": zone,
                "status": "unknown",
                "network_ip": "unknown",
                "configured": configured,
                "measured": {"cli_returncode": proc.returncode},
                "unknown": {"status": reason, "network_ip": reason},
                "error": (proc.stderr or "").strip()[:300] or None,
            }

        data = json.loads(proc.stdout)
        if not isinstance(data, dict):
            return {
                "node": f"GCP-VM-{vm_name}",
                "zone": zone,
                "status": "unknown",
                "network_ip": "unknown",
                "configured": configured,
                "measured": {"cli_returncode": 0},
                "unknown": {"status": "malformed_json_root", "network_ip": "malformed_json_root"},
            }

        measured: Dict[str, Any] = {"cli_returncode": 0}
        unknown: Dict[str, str] = {}

        raw_status = data.get("status")
        if isinstance(raw_status, str) and raw_status.strip():
            vm_status = raw_status.strip()
            measured["status"] = vm_status
        else:
            vm_status = "unknown"
            unknown["status"] = "missing_or_invalid_field"

        network_ip = "unknown"
        interfaces = data.get("networkInterfaces")
        if (
            isinstance(interfaces, list)
            and len(interfaces) > 0
            and isinstance(interfaces[0], dict)
        ):
            raw_ip = interfaces[0].get("networkIP")
            if isinstance(raw_ip, str) and raw_ip.strip():
                network_ip = raw_ip.strip()
                measured["network_ip"] = network_ip
            else:
                unknown["network_ip"] = "missing_or_invalid_field"
        else:
            unknown["network_ip"] = "missing_network_interfaces"

        return {
            "node": f"GCP-VM-{vm_name}",
            "zone": zone,
            "status": vm_status,
            "network_ip": network_ip,
            "configured": configured,
            "measured": measured,
            "unknown": unknown,
        }
    except FileNotFoundError as exc:
        return {
            "node": f"GCP-VM-{vm_name}",
            "zone": zone,
            "status": "unknown",
            "network_ip": "unknown",
            "configured": configured,
            "measured": {},
            "unknown": {"status": "missing_tool:gcloud", "network_ip": "missing_tool:gcloud"},
            "error": str(exc),
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "node": f"GCP-VM-{vm_name}",
            "zone": zone,
            "status": "unknown",
            "network_ip": "unknown",
            "configured": configured,
            "measured": {},
            "unknown": {"status": "timeout", "network_ip": "timeout"},
            "error": str(exc),
        }
    except json.JSONDecodeError as exc:
        return {
            "node": f"GCP-VM-{vm_name}",
            "zone": zone,
            "status": "unknown",
            "network_ip": "unknown",
            "configured": configured,
            "measured": {"cli_returncode": 0},
            "unknown": {"status": "malformed_json", "network_ip": "malformed_json"},
            "error": str(exc),
        }
    except Exception as exc:
        return {
            "node": f"GCP-VM-{vm_name}",
            "zone": zone,
            "status": "unknown",
            "network_ip": "unknown",
            "configured": configured,
            "measured": {},
            "unknown": {
                "status": f"probe_error:{type(exc).__name__}",
                "network_ip": f"probe_error:{type(exc).__name__}",
            },
            "error": str(exc),
        }


def inspect_local_pc_cockpit() -> Dict[str, Any]:
    """Inspects Tier 2 Local Control Cockpit host metrics without hardcoded RAM/ONLINE placeholders."""
    os_desc = f"{platform.system()} {platform.release()} ({platform.machine()})"
    py_ver = platform.python_version()
    try:
        z3_pkg_installed: Any = importlib.util.find_spec("z3") is not None
    except Exception:
        z3_pkg_installed = "unknown"
    ram_bytes = _measure_system_ram_bytes()

    configured: Dict[str, Any] = {
        "role": "Control Cockpit, FastMCP Host, Tree-Sitter AST Parser, Fast Z3 Prover",
    }
    measured: Dict[str, Any] = {
        "python_process_active": True,
        "os": os_desc,
        "python_version": py_ver,
    }
    unknown: Dict[str, str] = {
        "status": "cockpit_services_not_probed",
        "fastmcp_host_status": "not_probed",
    }

    if isinstance(z3_pkg_installed, bool):
        measured["z3_installed"] = z3_pkg_installed
    else:
        unknown["z3_installed"] = "probe_error"

    if ram_bytes is not None and ram_bytes > 0:
        ram_gb: Any = round(ram_bytes / (1024 ** 3), 2)
        measured["ram_total_bytes"] = ram_bytes
        measured["ram_gb"] = ram_gb
    else:
        ram_gb = "unknown"
        unknown["ram_gb"] = "measurement_unavailable"

    return {
        "node": "Tier-2-Local-PC-Cockpit",
        "os": os_desc,
        "python_version": py_ver,
        "ram_gb": ram_gb,
        "z3_installed": z3_pkg_installed,
        "role": configured["role"],
        "status": "unknown",
        "configured": configured,
        "measured": measured,
        "unknown": unknown,
    }


def inspect_cloud_run_swarm(
    url: Optional[str] = None,
    timeout_sec: float = 8.0,
) -> Dict[str, Any]:
    """Probes Tier 4 Cloud Run ADK Swarm (`shadow-adk-swarm`) with strict missing/malformed -> unknown handling."""
    target_url = (url or CLOUD_RUN_SWARM_URL).rstrip("/")
    health_url = f"{target_url}/health"
    configured: Dict[str, Any] = {
        "url": target_url,
        "health_endpoint": health_url,
        "timeout_sec": timeout_sec,
    }
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(
            health_url,
            headers={"User-Agent": "shadow-4tier-bridge/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            http_status = getattr(resp, "status", None)
            if http_status is None and hasattr(resp, "getcode"):
                http_status = resp.getcode()
            raw_body = resp.read().decode("utf-8", errors="replace")

        try:
            data = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            return {
                "node": "Tier-4-GCP-Cloud-Run-Swarm",
                "url": target_url,
                "status": "unknown",
                "z3_installed": "unknown",
                "capabilities": "unknown",
                "configured": configured,
                "measured": {
                    "http_reachable": True,
                    "http_status": http_status,
                    "latency_ms": latency_ms,
                    "valid_json_object": False,
                },
                "unknown": {
                    "status": "malformed_json",
                    "z3_installed": "malformed_json",
                    "capabilities": "malformed_json",
                },
                "error": str(exc),
            }

        if not isinstance(data, dict):
            return {
                "node": "Tier-4-GCP-Cloud-Run-Swarm",
                "url": target_url,
                "status": "unknown",
                "z3_installed": "unknown",
                "capabilities": "unknown",
                "configured": configured,
                "measured": {
                    "http_reachable": True,
                    "http_status": http_status,
                    "latency_ms": latency_ms,
                    "valid_json_object": False,
                },
                "unknown": {
                    "status": "non_object_json",
                    "z3_installed": "non_object_json",
                    "capabilities": "non_object_json",
                },
            }

        measured: Dict[str, Any] = {
            "http_reachable": True,
            "http_status": http_status,
            "latency_ms": latency_ms,
            "valid_json_object": True,
        }
        unknown: Dict[str, str] = {}

        raw_status = data.get("status")
        if isinstance(raw_status, str) and raw_status.strip():
            status: str = raw_status.strip()
            measured["status"] = status
        else:
            status = "unknown"
            unknown["status"] = "missing_or_invalid_health_field"

        raw_z3 = data.get("z3_installed")
        if isinstance(raw_z3, bool):
            z3_installed: Any = raw_z3
            measured["z3_installed"] = raw_z3
        else:
            z3_installed = "unknown"
            unknown["z3_installed"] = "missing_or_invalid_health_field"

        raw_caps = data.get("capabilities")
        if isinstance(raw_caps, list):
            capabilities: Any = list(raw_caps)
            measured["capabilities"] = capabilities
        else:
            capabilities = "unknown"
            unknown["capabilities"] = "missing_or_invalid_health_field"

        for opt_key in ("service", "version", "region", "project"):
            opt_val = data.get(opt_key)
            if isinstance(opt_val, str) and opt_val.strip():
                measured[opt_key] = opt_val.strip()
        if isinstance(data.get("gcp_cloud_bridge_loaded"), bool):
            measured["gcp_cloud_bridge_loaded"] = data["gcp_cloud_bridge_loaded"]

        return {
            "node": "Tier-4-GCP-Cloud-Run-Swarm",
            "url": target_url,
            "status": status,
            "z3_installed": z3_installed,
            "capabilities": capabilities,
            "configured": configured,
            "measured": measured,
            "unknown": unknown,
        }
    except urllib.error.HTTPError as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "node": "Tier-4-GCP-Cloud-Run-Swarm",
            "url": target_url,
            "status": "HTTP_ERROR",
            "z3_installed": "unknown",
            "capabilities": "unknown",
            "configured": configured,
            "measured": {
                "http_reachable": True,
                "http_status": exc.code,
                "latency_ms": latency_ms,
            },
            "unknown": {
                "z3_installed": f"http_{exc.code}",
                "capabilities": f"http_{exc.code}",
            },
            "error": str(exc),
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        is_to = _is_timeout_exception(exc)
        reason = "timeout" if is_to else "unreachable"
        return {
            "node": "Tier-4-GCP-Cloud-Run-Swarm",
            "url": target_url,
            "status": "unknown" if is_to else "UNREACHABLE",
            "z3_installed": "unknown",
            "capabilities": "unknown",
            "configured": configured,
            "measured": {
                "http_reachable": False if not is_to else None,
                "timed_out": is_to,
                "latency_ms": latency_ms,
            },
            "unknown": {
                **({"http_reachable": "timeout", "status": "timeout"} if is_to else {}),
                "z3_installed": reason,
                "capabilities": reason,
            },
            "error": str(exc),
        }


def ingest_gcp_asset_inventory_and_topology_to_bigquery() -> Dict[str, Any]:
    """Ingests live Cloud Asset Inventory (`gcp_asset_inventory_live.json`) and 4-Tier topology into BigQuery."""
    bq_client = bigquery.Client(project=PROJECT_ID)
    now_iso = datetime.now(timezone.utc).isoformat()

    assets_raw: List[Dict[str, Any]] = []
    if ASSET_JSON_PATH.exists():
        try:
            raw_text = ASSET_JSON_PATH.read_text(encoding="utf-8-sig", errors="ignore")
            assets_raw = json.loads(raw_text)
        except Exception:
            try:
                raw_text = ASSET_JSON_PATH.read_bytes().decode("utf-16", errors="ignore")
                assets_raw = json.loads(raw_text)
            except Exception as exc:
                print(f"[WARN] Could not parse {ASSET_JSON_PATH}: {exc}")

    asset_rows = []
    for idx, item in enumerate(assets_raw):
        name = item.get("name") or f"asset-{idx}"
        asset_type = item.get("assetType") or "unknown"
        display_name = item.get("displayName") or ""
        location = item.get("location") or "unknown"
        state = item.get("state") or "unknown"
        create_time = item.get("createTime")
        update_time = item.get("updateTime")
        asset_id = f"GCP-ASSET-{hashlib.md5(name.encode('utf-8')).hexdigest()[:12].upper()}"
        asset_rows.append({
            "asset_id": asset_id,
            "resource_name": name,
            "asset_type": asset_type,
            "display_name": display_name,
            "location": location,
            "state": state,
            "create_time_str": str(create_time or ""),
            "update_time_str": str(update_time or ""),
            "project_id": PROJECT_ID,
            "ingested_at": now_iso,
        })

    table_id = f"{PROJECT_ID}.{DATASET_ID}.gcp_platform_and_asset_inventory"
    schema = [
        bigquery.SchemaField("asset_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("resource_name", "STRING"),
        bigquery.SchemaField("asset_type", "STRING"),
        bigquery.SchemaField("display_name", "STRING"),
        bigquery.SchemaField("location", "STRING"),
        bigquery.SchemaField("state", "STRING"),
        bigquery.SchemaField("create_time_str", "STRING"),
        bigquery.SchemaField("update_time_str", "STRING"),
        bigquery.SchemaField("project_id", "STRING"),
        bigquery.SchemaField("ingested_at", "TIMESTAMP"),
    ]

    temp_jsonl = SHADOW_ROOT / "data" / "corpus" / "gcp_platform_and_asset_inventory.jsonl"
    temp_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with temp_jsonl.open("w", encoding="utf-8") as f:
        for r in asset_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    rows_loaded = 0
    bytes_loaded = 0
    if asset_rows:
        job_cfg = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            schema=schema,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            labels={"datacloud": "antigravity"},
        )
        with temp_jsonl.open("rb") as sf:
            job = bq_client.load_table_from_file(sf, table_id, job_config=job_cfg)
        job.result()
        tbl = bq_client.get_table(table_id)
        rows_loaded = int(tbl.num_rows)
        bytes_loaded = int(tbl.num_bytes)

    # Also record 4-tier topology status into kb3_laufzeitwissen
    jetson_info = probe_jetson_orin_nano()
    pc_info = inspect_local_pc_cockpit()
    swarm_info = inspect_cloud_run_swarm()
    ubuntu_neo4j_info = probe_ubuntu_neo4j()
    gcp_vm_info = probe_gcp_vm_shadow_control()

    topology_summary = {
        "telemetry_schema_version": "2.0-honest-measured-configured-unknown",
        "probe_timestamp_ms": int(time.time() * 1000),
        "tier1_jetson_orin_nano": jetson_info,
        "tier2_local_pc": pc_info,
        "tier2_ubuntu_pc_neo4j": ubuntu_neo4j_info,
        "tier3_azure_heavy_vm": {
            "node": "Tier-3-Azure-Heavy-VM-Cluster",
            "status": "unknown",
            "configured": {
                "sku": "Standard_D8s_v5 (8 vCPU / 32 GB RAM)",
                "region": "germanywestcentral",
                "bicep_template": "bicep/azure_heavy_compute_vm.bicep",
                "systemd_unit": "shadow-vm-verifier.service",
            },
            "measured": {},
            "unknown": {
                "status": "not_probed",
                "reachable": "not_probed",
            },
        },
        "tier3_gcp_vm_shadow_control": gcp_vm_info,
        "tier4_gcp_cloud_run_swarm": swarm_info,
        "gcp_assets_discovered": len(asset_rows),
    }

    lz_row = {
        "telemetry_id": f"4TIER-TOPOLOGY-{int(time.time())}",
        "source_endpoint": f"jetson://{JETSON_HOST}:{JETSON_PORT} + {CLOUD_RUN_SWARM_URL}",
        "epoch": None,
        "protocol_version": None,
        "reference_gas_price_mist": None,
        "total_stake_mist": None,
        "active_validators_count": None,
        "clock_timestamp_ms": None,
        "normalized_modules_ingested": None,
        "normalized_functions_ingested": None,
        "raw_system_state_summary_json": json.dumps(topology_summary),
        "recorded_at": now_iso,
    }
    lz_table = f"{PROJECT_ID}.{DATASET_ID}.kb3_laufzeitwissen"
    insert_errors = bq_client.insert_rows_json(lz_table, [lz_row])
    updated_ok = not bool(insert_errors)

    return {
        "status": "SUCCESS" if updated_ok else "PARTIAL_BQ_INSERT_ERROR",
        "topology": topology_summary,
        "bigquery_asset_inventory": {
            "table": table_id,
            "rows": rows_loaded,
            "bytes": bytes_loaded,
        },
        "kb3_laufzeitwissen_updated": updated_ok,
        "kb3_insert_errors": insert_errors or None,
    }


if __name__ == "__main__":
    res = ingest_gcp_asset_inventory_and_topology_to_bigquery()
    print(json.dumps(res, indent=2))
