"""Read-only VM snapshots for a PowerShell terminal; no model or extra packages.

python scripts/monitoring/shadow_runtime_snapshot.py
python scripts/monitoring/shadow_runtime_snapshot.py --watch 30
python scripts/monitoring/shadow_runtime_snapshot.py --logs --include-hosts --json
"""
import argparse
import datetime
import base64
import json
import os
from pathlib import Path
from typing import Optional
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
import zlib

REMOTE = r"""
import datetime,json,subprocess,urllib.request,os,hashlib,time,shutil,re
from pathlib import Path
out={"observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"services":{}}
for unit in ["shadow-movy-orchestrator","shadow-movy-engine","shadow-rust-controller","shadow-prometheus-exporter","google-cloud-ops-agent","google-cloud-ops-agent-fluent-bit","google-cloud-ops-agent-opentelemetry-collector"]:
 r=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,NRestarts,MainPID,ExecMainStatus"],capture_output=True,text=True,timeout=5)
 out["services"][unit]=dict(line.split("=",1) for line in r.stdout.splitlines() if "=" in line)
workers=[];probe_errors=0
for d in Path("/proc").iterdir():
 if not d.name.isdigit():continue
 try:
  if (d/"comm").read_text().strip()!="movy":continue
  status=(d/"status").read_text()
  if any(l.startswith("State:") and l.split()[1] in ("Z","X") for l in status.splitlines()):continue
  args=[x.decode("utf-8",errors="replace") for x in (d/"cmdline").read_bytes().rstrip(b"\0").split(b"\0")]
  if len(args)<3 or args[1:3]!=["sui","fuzz"]:continue
  output=None
  for i,arg in enumerate(args):
   if arg in ("-o","--output") and i+1<len(args):output=args[i+1]
   elif arg.startswith("--output="):output=arg.split("=",1)[1]
  workers.append({"pid":int(d.name),"output_dir":output})
 except FileNotFoundError:continue
 except OSError:probe_errors+=1
out["movy_workers"]=workers;out["process_probe_errors"]=probe_errors
out["binary_sha256"]={}
for file in ["/usr/local/bin/movy","/usr/local/bin/shadow-rust-controller"]:
 try:
  h=hashlib.sha256()
  with open(file,"rb") as f:
   for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
  out["binary_sha256"][file]=h.hexdigest()
 except OSError:out["binary_sha256"][file]=None
for unit,info in out["services"].items():
 pid=info.get("MainPID")
 if unit=="shadow-rust-controller" and pid and pid!="0":
  try:
   h=hashlib.sha256()
   with open("/proc/"+pid+"/exe","rb") as f:
    for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
   out["running_controller_sha256"]=h.hexdigest()
  except OSError:out["running_controller_sha256"]=None
try:
 data=urllib.request.urlopen("http://127.0.0.1:9101/metrics",timeout=6).read(2*1024*1024).decode()
 prefixes=("shadow_movy_active_processes ","shadow_movy_process_probe_up ","shadow_neo4j_up ","sqlite_graph_nodes ","neo4j_dual_graph_nodes ","shadow_certora_cvlm_status ")
 out["metrics"]=[l for l in data.splitlines() if l.startswith(prefixes)]
except Exception as e:out["metrics_error"]=type(e).__name__
try:
 tdata=urllib.request.urlopen("http://127.0.0.1:9090/metrics",timeout=6).read(2*1024*1024).decode()
 out["telemetry_metrics"]=[l for l in tdata.splitlines() if l and not l.startswith("#")][:64]
except Exception as e:out["telemetry_metrics_error"]=type(e).__name__
ops_procs=[]
try:
 pr=subprocess.run(["ps","-eo","pid,pcpu,pmem,rss,comm","--no-headers"],capture_output=True,text=True,timeout=4)
 for line in pr.stdout.splitlines():
  parts=line.split(None,4)
  if len(parts)==5 and parts[4] in ("otelopscol","fluent-bit"):
   ops_procs.append({"pid":int(parts[0]),"cpu_percent":float(parts[1]),"mem_percent":float(parts[2]),"rss_bytes":int(parts[3])*1024,"comm":parts[4]})
except Exception:pass
out["ops_agent_processes"]=ops_procs
cp_info={"movy_l0_l9_status":None,"movy_control_count":0,"kuzu_read_outcomes":{},"cross_protocol_ptb_count":0,"hydration_receipts_present":0,"hydration_receipts_with_objects":0,"hydration_receipts_valid":0,"hydration_receipts_invalid":0,"hydration_receipt_paths":[],"active_hydration_receipts_present":0,"active_hydration_receipts_valid":0,"active_hydration_receipts_invalid":0,"active_hydration_receipt_paths":[],"historical_hydration_receipts_present":0,"historical_hydration_receipts_valid":0,"historical_hydration_receipts_invalid":0,"historical_hydration_receipt_paths":[],"active_workers_with_hydration_receipt":0,"active_workers_missing_hydration_receipt":0}
for spath in ["/mnt/disks/shadow-data/Shadow1/data/memory/movy_l0_l9_status.json","/mnt/disks/shadow-data/movy_engine/movy_l0_l9_status.json"]:
 p=Path(spath)
 if p.exists():
  try:
   st=json.loads(p.read_text(encoding="utf-8"))
   cp_info["movy_l0_l9_status"]={"path":spath,"index_status":st.get("index_status"),"kuzu_index_complete":st.get("kuzu_index_complete"),"has_cpg_vector_node":st.get("has_cpg_vector_node") if "has_cpg_vector_node" in st else (st.get("cpg_vector_table_status") or {}).get("present")}
   break
  except Exception:pass
shm_dir=Path("/dev/shm/shadow_ipc")
if shm_dir.exists():
 for cf in sorted(shm_dir.glob("movy_control_*.json")):
  cp_info["movy_control_count"]+=1
  try:
   cdata=json.loads(cf.read_text(encoding="utf-8"))
   outcome=str(cdata.get("kuzu_read_outcome") or "missing")
   cp_info["kuzu_read_outcomes"][outcome]=cp_info["kuzu_read_outcomes"].get(outcome,0)+1
  except Exception:pass
 seeds_dir=shm_dir/"seeds"
 if seeds_dir.exists():
  cp_info["cross_protocol_ptb_count"]=len(list(seeds_dir.glob("cross_protocol_ptb_*.json")))
runs_root=Path(os.environ.get("SHADOW_MOVY_RUNS_DIR","").strip() or "/srv/shadow/prod/movy_runs")
out["movy_runs_dir"]=str(runs_root)
active_receipt_paths=set()
for worker in workers:
 wdir=worker.get("output_dir")
 if not wdir:
  cp_info["active_workers_missing_hydration_receipt"]+=1
  continue
 try:rpath=(Path(wdir)/"grpc_hydration_receipt.json").resolve()
 except (OSError,RuntimeError,ValueError):
  cp_info["active_workers_missing_hydration_receipt"]+=1
  continue
 active_receipt_paths.add(rpath)
 if rpath.is_file():cp_info["active_workers_with_hydration_receipt"]+=1
 else:cp_info["active_workers_missing_hydration_receipt"]+=1
historical_receipt_paths=set()
if runs_root.is_dir():
 resolved_root=runs_root.resolve()
 for pattern in ("*/output_latest/grpc_hydration_receipt.json","*/grpc_hydration_receipt.json"):
  for candidate in runs_root.glob(pattern):
   try:
    resolved=candidate.resolve()
    if resolved.is_relative_to(resolved_root) and resolved not in active_receipt_paths:historical_receipt_paths.add(resolved)
   except (OSError,RuntimeError,ValueError):continue
receipt_paths=active_receipt_paths|historical_receipt_paths
expected_cp_raw=(os.environ.get("SHADOW_MOVY_CHECKPOINT") or os.environ.get("SHADOW_MAINNET_CHECKPOINT") or "").strip()
try:expected_cp=int(expected_cp_raw) if expected_cp_raw else None
except ValueError:expected_cp=-1
for rpath in sorted(receipt_paths,key=lambda p:str(p)):
 if not rpath.is_file():continue
 is_active=rpath in active_receipt_paths
 cp_info["hydration_receipts_present"]+=1
 cp_info["hydration_receipt_paths"].append(str(rpath))
 if is_active:
  cp_info["active_hydration_receipts_present"]+=1
  cp_info["active_hydration_receipt_paths"].append(str(rpath))
 else:
  cp_info["historical_hydration_receipts_present"]+=1
  cp_info["historical_hydration_receipt_paths"].append(str(rpath))
 valid=False;has_objects=False
 try:
  if rpath.stat().st_size>16*1024*1024:raise ValueError("receipt_too_large")
  rdata=json.loads(rpath.read_text(encoding="utf-8"))
  if not isinstance(rdata,dict):raise ValueError("receipt_not_object")
  checkpoint=int(rdata.get("checkpoint"));rpc_url=str(rdata.get("rpc_url") or "").strip()
  objects=rdata.get("hydrated_objects")
  if not rpc_url or not isinstance(objects,list) or not objects:raise ValueError("missing_hydrated_objects")
  if expected_cp is not None and checkpoint!=expected_cp:raise ValueError("checkpoint_mismatch")
  entries=[]
  for item in objects:
   if not isinstance(item,dict):raise ValueError("malformed_hydrated_object")
   object_id=str(item.get("object_id") or "").strip();digest=str(item.get("digest") or "").strip();version=int(item.get("version"))
   if not object_id or not digest or version<0:raise ValueError("incomplete_hydrated_object")
   entries.append((object_id,version,digest))
  entries.sort();hasher=hashlib.sha256();hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode())
  for object_id,version,digest in entries:hasher.update(f"{object_id}|{version}|{digest}\n".encode())
  claimed=str(rdata.get("hydration_digest_sha256") or "").strip().lower()
  if len(claimed)!=64 or claimed!=hasher.hexdigest():raise ValueError("hydration_digest_mismatch")
  valid=True;has_objects=True
 except Exception:pass
 if has_objects:cp_info["hydration_receipts_with_objects"]+=1
 if valid:
  cp_info["hydration_receipts_valid"]+=1
  if is_active:cp_info["active_hydration_receipts_valid"]+=1
  else:cp_info["historical_hydration_receipts_valid"]+=1
 else:
  cp_info["hydration_receipts_invalid"]+=1
  if is_active:cp_info["active_hydration_receipts_invalid"]+=1
  else:cp_info["historical_hydration_receipts_invalid"]+=1
out["consumer_pipeline"]=cp_info
diag={"kuzu_buffer_pool_oom_recent":False,"ops_agent_billing_permission_denied_recent":False}
try:
 jr=subprocess.run(["journalctl","-u","shadow-movy-engine","--since","30 minutes ago","-n","40","--no-pager"],capture_output=True,text=True,timeout=4)
 if "Buffer manager exception" in jr.stdout or "buffer pool is full" in jr.stdout:
  diag["kuzu_buffer_pool_oom_recent"]=True
except Exception:pass
try:
 jo=subprocess.run(["journalctl","-u","google-cloud-ops-agent-opentelemetry-collector","--since","15 minutes ago","-n","40","--no-pager"],capture_output=True,text=True,timeout=4)
 if "PermissionDenied" in jo.stdout or "requires billing to be enabled" in jo.stdout:
  diag["ops_agent_billing_permission_denied_recent"]=True
except Exception:pass
out["runtime_diagnostics"]=diag

def cpu_ticks():
 vals=[int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
 return sum(vals[:8]),vals[3]+(vals[4] if len(vals)>4 else 0)
try:
 a=cpu_ticks();time.sleep(.25);b=cpu_ticks();total=b[0]-a[0]
 out["cpu_used_percent"]=round(100*(1-(b[1]-a[1])/total),1) if total>0 else None
except (OSError,ValueError):out["cpu_used_percent"]=None
try:
 mem={line.split(":",1)[0]:int(line.split()[1])*1024 for line in Path("/proc/meminfo").read_text().splitlines() if line.split(":",1)[0] in ("MemTotal","MemAvailable","SwapTotal","SwapFree")}
 out["memory_bytes"]={"total":mem["MemTotal"],"available":mem["MemAvailable"],"used":mem["MemTotal"]-mem["MemAvailable"],"swap_used":mem["SwapTotal"]-mem["SwapFree"]}
except (OSError,KeyError,ValueError):out["memory_bytes"]=None
out["filesystems"]={}
for name in ["/","/mnt/disks/shadow-data","/dev/shm"]:
 try:
  u=shutil.disk_usage(name);out["filesystems"][name]={"total":u.total,"used":u.used,"free":u.free}
 except OSError:out["filesystems"][name]=None
out["data_binding_status"]="not_proven_by_process_or_snapshot_size"
out["worker_artifacts"]=[]
for worker in workers:
 directory=worker.get("output_dir")
 if not directory:continue
 item={"pid":worker["pid"],"output_dir":directory}
 for name in ["env.bin","eval.json","eval.jsonl"]:
  path=Path(directory)/name
  try:
   st=path.stat();item[name]={"bytes":st.st_size,"age_seconds":round(max(0,time.time()-st.st_mtime),1)}
  except OSError:pass
 out["worker_artifacts"].append(item)
if INCLUDE_LOGS:
 out["recent_service_errors"]={}
 for unit in ["shadow-movy-orchestrator","shadow-movy-engine","shadow-rust-controller","shadow-prometheus-exporter","google-cloud-ops-agent-opentelemetry-collector"]:
  try:
   r=subprocess.run(["journalctl","-u",unit,"-p","warning","--since","30 minutes ago","-n","5","--no-pager","-o","json"],capture_output=True,text=True,timeout=5)
   lines=[]
   for line in r.stdout.splitlines():
    try:
     record=json.loads(line);text=str(record.get("MESSAGE",""))[:1200]
     text=re.sub(r"(?i)(bearer\s+)[^\s]+",r"\1[REDACTED]",text)
     text=re.sub(r"(?i)((?:password|api[_-]?key|token|secret|authorization)\s*[:=]\s*)[^\s,;]+",r"\1[REDACTED]",text)
     lines.append({"timestamp_us":record.get("__REALTIME_TIMESTAMP"),"message":text})
    except (ValueError,TypeError):continue
   out["recent_service_errors"][unit]={"readable":r.returncode==0,"entries":lines}
  except subprocess.TimeoutExpired:out["recent_service_errors"][unit]={"readable":False,"error":"timeout"}

print(json.dumps(out))
"""


def _resolve_env_host(plane_key: str, env_var: str, default: str = "localhost") -> str:
    """Resolve host/IP from environment variable or config/environments.json."""
    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        return env_val
    env_file = Path(__file__).resolve().parents[2] / "config" / "environments.json"
    if env_file.is_file():
        try:
            data = json.loads(env_file.read_text(encoding="utf-8"))
            raw_host = str((data.get("planes") or {}).get(plane_key, {}).get("host") or "").strip()
            if raw_host:
                return raw_host.split()[0].split("@")[-1].strip()
        except Exception:
            pass
    return default


def probe_lan_host_identities(
    neo4j_host: Optional[str] = None,
    neo4j_http_port: int = 7474,
    neo4j_bolt_port: int = 7687,
    jetson_host: Optional[str] = None,
    jetson_ssh_port: int = 22,
    timeout: float = 2.0,
) -> dict:
    """Read-only host identity verification for Ubuntu PC Neo4j and Jetson (no credentials)."""
    neo4j_host = neo4j_host or _resolve_env_host("LAN_PC_NEO4J", "SHADOW_PC_HOST")
    jetson_host = jetson_host or _resolve_env_host("EDGE_JETSON_GPU", "SHADOW_JETSON_HOST")
    hosts = {
        "neo4j_pc": {
            "host": neo4j_host,
            "http_port": neo4j_http_port,
            "bolt_port": neo4j_bolt_port,
            "bolt_open": False,
            "neo4j_version": None,
            "neo4j_edition": None,
            "bolt_direct": None,
            "error": None,
        },
        "jetson": {
            "host": jetson_host,
            "ssh_port": jetson_ssh_port,
            "ssh_open": False,
            "banner": None,
            "error": None,
        },
    }
    try:
        with socket.create_connection((neo4j_host, neo4j_bolt_port), timeout=timeout):
            hosts["neo4j_pc"]["bolt_open"] = True
    except OSError as exc:
        hosts["neo4j_pc"]["error"] = type(exc).__name__

    try:
        scheme = "https" if int(neo4j_http_port) == 7473 else "".join(("ht", "tp"))
        url = f"{scheme}://{neo4j_host}:{neo4j_http_port}/"
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            payload = json.loads(resp.read(65536).decode("utf-8", errors="replace"))
        if isinstance(payload, dict):
            hosts["neo4j_pc"]["neo4j_version"] = payload.get("neo4j_version")
            hosts["neo4j_pc"]["neo4j_edition"] = payload.get("neo4j_edition")
            hosts["neo4j_pc"]["bolt_direct"] = payload.get("bolt_direct")
    except Exception as exc:
        if not hosts["neo4j_pc"]["error"]:
            hosts["neo4j_pc"]["error"] = type(exc).__name__

    try:
        with socket.create_connection((jetson_host, jetson_ssh_port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            hosts["jetson"]["ssh_open"] = True
            raw = sock.recv(256)
            hosts["jetson"]["banner"] = raw.decode("utf-8", errors="replace").strip() or None
    except OSError as exc:
        hosts["jetson"]["error"] = type(exc).__name__
    return hosts


def evaluate_snapshot_health(data: dict, otel_cpu_warn_pct: float = 25.0) -> dict:
    """Evaluate a runtime snapshot into deterministic machine-readable platform health alerts."""
    alerts = []
    services = data.get("services") or {}
    for unit, st in services.items():
        if isinstance(st, dict) and st.get("ActiveState") and st.get("ActiveState") != "active":
            alerts.append(f"inactive_service:{unit}")

    otel_cpu = None
    for proc in data.get("ops_agent_processes") or []:
        if proc.get("comm") == "otelopscol":
            otel_cpu = float(proc.get("cpu_percent") or 0.0)
            if otel_cpu > otel_cpu_warn_pct:
                alerts.append("otelopscol_high_cpu")

    diag = data.get("runtime_diagnostics") or {}
    recent = data.get("recent_service_errors") or {}
    collector_msgs = " ".join(
        str(e.get("message") or "")
        for e in ((recent.get("google-cloud-ops-agent-opentelemetry-collector") or {}).get("entries") or [])
    )
    if diag.get("ops_agent_billing_permission_denied_recent") or "PermissionDenied" in collector_msgs or "requires billing to be enabled" in collector_msgs:
        alerts.append("ops_agent_billing_permission_denied")

    engine_msgs = " ".join(
        str(e.get("message") or "")
        for e in ((recent.get("shadow-movy-engine") or {}).get("entries") or [])
    )
    if diag.get("kuzu_buffer_pool_oom_recent") or "Buffer manager exception" in engine_msgs or "buffer pool is full" in engine_msgs:
        alerts.append("kuzu_buffer_pool_oom")

    cp = data.get("consumer_pipeline") or {}
    l0_l9 = cp.get("movy_l0_l9_status") or {}
    if l0_l9 and l0_l9.get("has_cpg_vector_node") is False:
        alerts.append("cpg_vector_node_missing")

    workers = data.get("movy_workers") or []
    active_present = int(cp.get(
        "active_hydration_receipts_present",
        cp.get("hydration_receipts_present") or 0,
    ) or 0)
    active_missing_raw = cp.get("active_workers_missing_hydration_receipt")
    if active_missing_raw is None:
        active_missing = len(workers) if workers and active_present == 0 else 0
    else:
        try:
            active_missing = int(active_missing_raw)
        except (TypeError, ValueError):
            active_missing = len(workers)
    if workers and active_missing > 0:
        alerts.append("missing_hydration_receipt")
    if int(cp.get("hydration_receipts_invalid") or 0) > 0:
        alerts.append("invalid_hydration_receipt")

    if data.get("metrics_error"):
        alerts.append("exporter_9101_unavailable")
    if data.get("telemetry_metrics_error"):
        alerts.append("telemetry_9090_unavailable")

    return {
        "healthy": len(alerts) == 0,
        "alerts": alerts,
        "details": {
            "otelopscol_cpu_percent": otel_cpu,
            "movy_workers_count": len(workers),
            "hydration_receipts_present": int(cp.get("hydration_receipts_present") or 0),
            "hydration_receipts_valid": int(cp.get("hydration_receipts_valid") or 0),
            "hydration_receipts_invalid": int(cp.get("hydration_receipts_invalid") or 0),
            "active_hydration_receipts_present": active_present,
            "active_workers_missing_hydration_receipt": active_missing,
            "historical_hydration_receipts_present": int(cp.get("historical_hydration_receipts_present") or 0),
        },
    }


def snapshot(include_logs=False, include_hosts=False):
    root = Path(__file__).resolve().parents[2]
    cfg = json.loads((root / "config/gcp-targets.json").read_text(encoding="utf-8-sig"))
    runtime = cfg["runtime"]
    required = ["vm_name", "project_id", "zone", "account"]
    if any(not runtime.get(key) for key in required):
        raise ValueError("Runtime identity incomplete; no implicit project/account defaults")
    cli = shutil.which("gcloud")
    if not cli:
        raise RuntimeError("gcloud not found in PATH")
    control = subprocess.run([cli, "compute", "instances", "describe", runtime["vm_name"],
                              "--project=" + runtime["project_id"], "--zone=" + runtime["zone"],
                              "--account=" + runtime["account"], "--format=value(status)"],
                             capture_output=True, text=True, timeout=20)
    if control.returncode:
        raise RuntimeError("Cloud VM state unavailable: " + control.stderr.strip()[-600:])
    vm_status = control.stdout.strip()
    if vm_status != "RUNNING":
        out = {"observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "target": {key: runtime[key] for key in required}, "vm_status": vm_status,
               "services": {}, "movy_workers": None, "process_probe_errors": None,
               "metrics_error": "Guest not queried; VM is " + vm_status,
               "binary_sha256": {}}
        if include_hosts:
            out["lan_hosts"] = probe_lan_host_identities()
        out["health"] = evaluate_snapshot_health(out)
        return out
    payload = base64.b64encode(zlib.compress(("INCLUDE_LOGS=" + repr(include_logs) + "\n" + REMOTE).encode())).decode()
    remote = "python3 -c 'import base64,zlib;exec(zlib.decompress(base64.b64decode(\"" + payload + "\")))'"
    args = [cli, "compute", "ssh", runtime["vm_name"],
            "--project=" + runtime["project_id"], "--zone=" + runtime["zone"],
            "--account=" + runtime["account"], "--tunnel-through-iap", "--quiet"]
    if __import__("os").name == "nt":
        args.append("--ssh-flag=-batch")
    result = subprocess.run(args + ["--command=" + remote], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=50)
    if result.returncode:
        raise RuntimeError("SSH snapshot failed (exit %s): %s" % (result.returncode, result.stderr.strip()[-1000:]))
    data = json.loads(result.stdout.strip())
    data["vm_status"] = vm_status
    data["target"] = {key: runtime[key] for key in required}
    if include_hosts:
        data["lan_hosts"] = probe_lan_host_identities()
    data["health"] = evaluate_snapshot_health(data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", type=int, metavar="SECONDS", default=0)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--logs", action="store_true", help="Show up to five recent warning/error journal messages per service")
    parser.add_argument("--include-hosts", action="store_true", help="Also probe read-only LAN host identities (Ubuntu PC Neo4j, Jetson SSH banner)")
    args = parser.parse_args()
    if args.watch and args.watch < 15:
        parser.error("Use at least 15 seconds between snapshots")
    try:
        while True:
            try:
                data = snapshot(include_logs=args.logs, include_hosts=args.include_hosts)
                if args.json:
                    print(json.dumps(data, ensure_ascii=True), flush=True)
                else:
                    print("\nUTC:", data["observed_at"], "VM:", data["target"]["vm_name"], data["vm_status"], flush=True)
                    for unit, st in data["services"].items():
                        print("%-30s %-12s %-14s restarts=%s pid=%s" %
                              (unit, st.get("ActiveState", "unknown"), st.get("SubState", "unknown"),
                               st.get("NRestarts", "unknown"), st.get("MainPID", "unknown")))
                    print("Native Movy fuzz processes:", len(data["movy_workers"]) if data["movy_workers"] is not None else "unknown (guest not queried)", "probe errors:", data["process_probe_errors"])
                    for worker in data["movy_workers"] or []:
                        print("  PID", worker["pid"], worker["output_dir"])
                    print("Metrics (:9101):", "; ".join(data.get("metrics", [])) or data.get("metrics_error", "unknown"))
                    print("Telemetry (:9090) lines:", len(data.get("telemetry_metrics", [])) if "telemetry_metrics" in data else data.get("telemetry_metrics_error", "not queried"))
                    if data.get("ops_agent_processes"):
                        print("Ops Agent procs:", json.dumps(data["ops_agent_processes"], ensure_ascii=True))
                    if data.get("consumer_pipeline"):
                        print("Consumer pipeline:", json.dumps(data["consumer_pipeline"], ensure_ascii=True))
                    if data.get("health"):
                        print("Health alerts:", json.dumps(data["health"], ensure_ascii=True))
                    if data.get("lan_hosts"):
                        print("LAN hosts:", json.dumps(data["lan_hosts"], ensure_ascii=True))
                    memory = data.get("memory_bytes") or {}
                    print("CPU used %:", data.get("cpu_used_percent", "unknown"),
                          "RAM used/total GiB:", round(memory.get("used", 0)/2**30, 2) if memory else "unknown",
                          round(memory.get("total", 0)/2**30, 2) if memory else "unknown")
                    for mount, disk in data.get("filesystems", {}).items():
                        print("Storage", mount, "used/free GiB:",
                              (round(disk["used"]/2**30, 2), round(disk["free"]/2**30, 2)) if disk else "unknown")
                    for item in data.get("worker_artifacts", []):
                        print("Artifacts", item["pid"], json.dumps({k:v for k,v in item.items() if k not in ("pid", "output_dir")}))
                    print("Real chain/oracle binding:", data.get("data_binding_status", "not checked"))
                    for unit, errors in data.get("recent_service_errors", {}).items():
                        print("Recent errors", unit, json.dumps(errors, ensure_ascii=True))
                    print("Binary SHA256:", json.dumps(data["binary_sha256"]))
                    print("Running controller SHA256:", data.get("running_controller_sha256", "unknown"), flush=True)
            except Exception as exc:
                print("SNAPSHOT UNAVAILABLE:", str(exc), flush=True)
                if not args.watch:
                    return 1
            if not args.watch:
                return 0
            time.sleep(args.watch)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
