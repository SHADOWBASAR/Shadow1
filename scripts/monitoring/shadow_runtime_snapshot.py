"""Read-only VM snapshots for a PowerShell terminal; no model or extra packages.

python scripts/monitoring/shadow_runtime_snapshot.py
python scripts/monitoring/shadow_runtime_snapshot.py --watch 30
"""
import argparse
import datetime
import base64
import json
from pathlib import Path
import shutil
import subprocess
import time
import zlib

REMOTE = r"""
import datetime,json,subprocess,urllib.request,os,hashlib
from pathlib import Path
out={"observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"services":{}}
for unit in ["shadow-movy-orchestrator","shadow-movy-engine","shadow-rust-controller","shadow-prometheus-exporter","google-cloud-ops-agent"]:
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
print(json.dumps(out))
"""


def snapshot():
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
        return {"observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "target": {key: runtime[key] for key in required}, "vm_status": vm_status,
                "services": {}, "movy_workers": None, "process_probe_errors": None,
                "metrics_error": "Guest not queried; VM is " + vm_status,
                "binary_sha256": {}}
    payload = base64.b64encode(zlib.compress(REMOTE.encode())).decode()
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
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", type=int, metavar="SECONDS", default=0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.watch and args.watch < 15:
        parser.error("Use at least 15 seconds between snapshots")
    try:
        while True:
            try:
                data = snapshot()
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
                    print("Metrics:", "; ".join(data.get("metrics", [])) or data.get("metrics_error", "unknown"))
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
