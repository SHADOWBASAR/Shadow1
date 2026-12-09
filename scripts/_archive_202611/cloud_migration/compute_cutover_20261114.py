"""Preserve source Compute disks and historical backups in Protonmail's project.

No source shutdown/deletion, no VM creation, no destination overwrite.
Historical snapshots are preserved as custom images with immutable source IDs.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import pathlib
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

SOURCE = "project-6edb9a2f-24f9-4dec-a8c-513712"
TARGET = "project-6edb9a2f-24f9-4dec-a8c"
ZONE = "europe-west3-a"
ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/cutover-2026-11-14/compute"
TOKENS = {}


def request(project, method, path, body=None):
    url = "https://compute.googleapis.com/compute/v1/" + path
    req = urllib.request.Request(url, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + TOKENS[project], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"HTTP {error.code}: {error.read().decode()[:1200]}") from None


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def listing(project, path):
    rows = []
    while True:
        result = request(project, "GET", path)
        rows.extend(result.get("items", []))
        if not result.get("nextPageToken"):
            return rows
        path = path.split("?")[0] + "?pageToken=" + urllib.parse.quote(result["nextPageToken"])


def name(prefix, source_name):
    value = prefix + source_name
    return value if len(value) <= 63 else value[:54] + "-" + hashlib.sha256(value.encode()).hexdigest()[:8]


def main():
    cli = shutil.which("gcloud.cmd") or shutil.which("gcloud")
    for project, account in [(SOURCE, "fatmabasar001@gmail.com"), (TARGET, "silaeren2018@protonmail.com")]:
        TOKENS[project] = subprocess.run([cli, "auth", "print-access-token", "--account=" + account],
            check=True, capture_output=True, text=True).stdout.strip()
    disks = listing(SOURCE, f"projects/{SOURCE}/zones/{ZONE}/disks")
    images = listing(SOURCE, f"projects/{SOURCE}/global/images")
    snapshots = listing(SOURCE, f"projects/{SOURCE}/global/snapshots")
    vm = request(SOURCE, "GET", f"projects/{SOURCE}/zones/{ZONE}/instances/instance-20261104-130247")
    save("compute-source-inventory.json", {"source_project": SOURCE, "vm": vm,
        "disks": disks, "images": images, "snapshots": snapshots})
    existing = {}
    for collection in ["snapshots", "images"]:
        existing[collection] = {r["name"]: r for r in listing(TARGET, f"projects/{TARGET}/global/{collection}")}
    tasks = []
    for disk in disks:
        dest = "cutover-513712-control-boot-20261114" if disk["name"] == vm["name"] else name("cutover-513712-", disk["name"] + "-20261114")
        tasks.append({"kind": "current_disk", "collection": "snapshots", "source": disk["selfLink"],
            "source_id": disk["id"], "source_field": "sourceDisk", "source_id_field": "sourceDiskId",
            "target_name": dest, "diskSizeGb": disk["sizeGb"]})
    for collection, source_field, id_field, kind, prefix, sources in [
        ("images", "sourceImage", "sourceImageId", "historical_image", "archive-img-513712-", images),
        ("images", "sourceSnapshot", "sourceSnapshotId", "historical_snapshot_as_image", "archive-snap-513712-", snapshots),
    ]:
        for item in sources:
            tasks.append({"kind": kind, "collection": collection, "source": item["selfLink"],
                "source_id": item["id"], "source_field": source_field, "source_id_field": id_field,
                "target_name": name(prefix, item["name"]), "diskSizeGb": item["diskSizeGb"]})
    save("compute-copy-plan.json", tasks)

    def submit(task):
        prior = existing[task["collection"]].get(task["target_name"])
        if prior:
            if str(prior.get(task["source_id_field"])) != str(task["source_id"]):
                return {**task, "error": "existing target refers to different immutable source ID"}
            return {**task, "submitted": False, "target_status": prior.get("status")}
        body = {"name": task["target_name"], task["source_field"]: task["source"],
            "storageLocations": ["europe-west3"],
            "description": "SHADOW preservation; source " + task["source"] + " immutable ID " + task["source_id"],
            "labels": {"shadow_migration": "from-513712-20261114", "shadow_backup_kind": task["kind"]}}
        try:
            op = request(TARGET, "POST", f"projects/{TARGET}/global/{task['collection']}?requestId={uuid.uuid4()}", body)
            return {**task, "submitted": True, "operation": op["name"], "operation_status": op["status"]}
        except Exception as exc:
            return {**task, "error": str(exc)}

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        submitted = list(pool.map(submit, tasks))
    save("compute-copy-results.json", submitted)
    print(json.dumps({"submitted_tasks": len(submitted), "submission_errors": sum("error" in r for r in submitted)}), flush=True)
    deadline = time.monotonic() + 3000
    while time.monotonic() < deadline:
        pending = []
        for row in submitted:
            if row.get("error") or row.get("verified"):
                continue
            try:
                resource = request(TARGET, "GET", f"projects/{TARGET}/global/{row['collection']}/{row['target_name']}")
                row["target_status"] = resource.get("status")
                row["target_uri"] = resource.get("selfLink")
                row["target_id"] = resource.get("id")
                row["target_source_id"] = resource.get(row["source_id_field"])
                row["verified"] = (resource.get("status") == "READY"
                    and str(row["target_source_id"]) == str(row["source_id"])
                    and str(resource.get("diskSizeGb")) == str(row["diskSizeGb"]))
                if not row["verified"]:
                    if resource.get("status") == "FAILED":
                        row["error"] = "target resource failed"
                    else:
                        pending.append(row)
            except Exception as exc:
                row["last_poll_error"] = str(exc)
                pending.append(row)
        save("compute-copy-results.json", submitted)
        if not pending:
            break
        time.sleep(20)
    summary = {"source": SOURCE, "target": TARGET, "tasks": len(submitted),
        "verified_ready_immutable_source_id": sum(bool(r.get("verified")) for r in submitted),
        "errors": [r for r in submitted if r.get("error")],
        "pending": [r["target_name"] for r in submitted if not r.get("verified") and not r.get("error")],
        "shutdown_performed": False, "source_deleted": False,
        "verification_limit": "Compute READY, immutable source ID and logical disk size; no full block checksum or guest restore test yet"}
    save("compute-copy-summary.json", summary)
    print(json.dumps(summary), flush=True)
    return 0 if summary["verified_ready_immutable_source_id"] == len(submitted) else 2


if __name__ == "__main__":
    raise SystemExit(main())
