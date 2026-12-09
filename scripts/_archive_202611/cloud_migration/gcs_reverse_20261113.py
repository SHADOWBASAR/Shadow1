"""Additive, generation-pinned GCS copy into the user-corrected Protonmail project.

No deletes, overwrites, IAM changes, billing changes, or bucket-policy cloning.
Credentials stay in memory. Evidence contains metadata only, never payloads/keys.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import pathlib
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request

SOURCE = "project-6edb9a2f-24f9-4dec-a8c-513712"
TARGET = "project-6edb9a2f-24f9-4dec-a8c"
SOURCE_ACCOUNT = "fatmabasar001@gmail.com"
TARGET_ACCOUNT = "silaeren2018@protonmail.com"
ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/reverse-migration-2026-11-13"
KNOWN = {
    "shadow-513712-asi-arch-artifacts": "project-6edb9a2f-24f9-4dec-a8c-asi-arch-artifacts",
    "shadow-513712-asi-knowledge": "project-6edb9a2f-24f9-4dec-a8c-asi-knowledge",
    "shadow-513712-disk-and-vm-backups": "project-6edb9a2f-24f9-4dec-a8c-disk-and-vm-backups",
    "shadow-knowledge-base-513712": "shadow-knowledge-base-9cd16",
}


class ApiError(RuntimeError):
    def __init__(self, code, body):
        super().__init__(f"HTTP {code}: {body[:800]}")
        self.code, self.body = code, body


def token(account):
    cli = shutil.which("gcloud.cmd") or shutil.which("gcloud")
    result = subprocess.run([cli, "auth", "print-access-token", "--account=" + account],
                            capture_output=True, text=True, check=True)
    return result.stdout.strip()


def request(access_token, path, *, params=None, body=None, method="GET"):
    url = "https://storage.googleapis.com/storage/v1/" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Authorization": "Bearer " + access_token}
    payload = None
    if body is not None:
        payload = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=payload, headers=headers,
                                                          method=method), timeout=120) as result:
            return json.load(result)
    except urllib.error.HTTPError as error:
        raise ApiError(error.code, error.read().decode()) from None


def listing(access_token, path, params=None, key="items"):
    params = dict(params or {})
    rows = []
    while True:
        data = request(access_token, path, params=params)
        rows.extend(data.get(key, []))
        if not data.get("nextPageToken"):
            return rows
        params["pageToken"] = data["nextPageToken"]


def objects(access_token, bucket):
    return listing(access_token, "b/" + urllib.parse.quote(bucket, safe="") + "/o",
                   {"maxResults": 1000,
                    "fields": "items(name,generation,size,crc32c,md5Hash,storageClass,updated),nextPageToken"})


def equal(source, destination):
    return (str(source.get("size")) == str(destination.get("size"))
            and source.get("crc32c") == destination.get("crc32c")
            and (not source.get("md5Hash") or source.get("md5Hash") == destination.get("md5Hash")))


def new_bucket_name(source_name):
    suffix = hashlib.sha256(source_name.encode()).hexdigest()[:12]
    return "project-6edb9a2f-24f9-4dec-a8c-import-513712-" + suffix


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    src_token, dst_token = token(SOURCE_ACCOUNT), token(TARGET_ACCOUNT)
    source_buckets = listing(src_token, "b", {"project": SOURCE})
    destination_buckets = listing(dst_token, "b", {"project": TARGET})
    save("gcs-bucket-inventory.json", {"source_project": SOURCE, "destination_project": TARGET,
                                      "source": source_buckets, "destination": destination_buckets})
    entries = [("source", src_token, b) for b in source_buckets] + [("target", dst_token, b) for b in destination_buckets]
    inventories = {"source": {}, "target": {}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(objects, tok, b["name"]): (side, b["name"]) for side, tok, b in entries}
        for future in concurrent.futures.as_completed(futures):
            side, name = futures[future]
            try:
                inventories[side][name] = {"objects": future.result()}
            except ApiError as error:
                inventories[side][name] = {"error": str(error)}
    save("gcs-object-inventories.json", inventories)
    mappings, planned = [], []
    for bucket in source_buckets:
        name = bucket["name"]
        destination = KNOWN.get(name, new_bucket_name(name))
        mapping = {"source_bucket": name, "destination_bucket": destination,
                   "destination_exists": any(b["name"] == destination for b in destination_buckets),
                   "source_location": bucket.get("location"), "source_class": bucket.get("storageClass")}
        mappings.append(mapping)
        source_inventory = inventories["source"].get(name, {})
        target_inventory = inventories["target"].get(destination, {})
        if source_inventory.get("error") or target_inventory.get("error"):
            mapping["inventory_error"] = source_inventory.get("error") or target_inventory.get("error")
            continue
        target_objects = {o["name"]: o for o in target_inventory.get("objects", [])}
        mapping.update(source_objects=len(source_inventory.get("objects", [])), identical=0, copy_needed=0)
        for obj in source_inventory.get("objects", []):
            original_name = obj["name"]
            target_name = original_name
            present = target_objects.get(target_name)
            if present and equal(obj, present):
                mapping["identical"] += 1
                continue
            conflict = bool(present)
            if conflict:
                target_name = "_imports/project-6edb9a2f-24f9-4dec-a8c-513712/20261113/" + original_name
                if target_name in target_objects and equal(obj, target_objects[target_name]):
                    mapping["identical"] += 1
                    continue
            planned.append({"source_bucket": name, "source_object": original_name,
                            "source_generation": obj["generation"], "destination_bucket": destination,
                            "destination_object": target_name, "source_metadata": obj,
                            "original_destination_conflict": conflict})
            mapping["copy_needed"] += 1
    plan = {"direction": {"source": SOURCE, "target": TARGET}, "mappings": mappings,
            "copy_operations": planned, "historical_versions_copied": False,
            "bucket_policies_lifecycle_iam_copied": False, "overwrite_allowed": False}
    save("gcs-plan.json", plan)
    print(json.dumps({"source_buckets": len(source_buckets), "target_buckets": len(destination_buckets),
                      "planned_copies": len(planned), "mappings": mappings}), flush=True)
    if not args.execute:
        return
    results = []
    blocked = None
    for mapping in mappings:
        if blocked:
            break
        destination = mapping["destination_bucket"]
        if mapping.get("inventory_error"):
            continue
        if not mapping["destination_exists"]:
            try:
                # Private dedicated import bucket; no inherited IAM/public policy copied.
                request(dst_token, "b", params={"project": TARGET}, method="POST",
                        body={"name": destination, "location": mapping["source_location"],
                              "storageClass": "STANDARD", "iamConfiguration": {
                                  "uniformBucketLevelAccess": {"enabled": True},
                                  "publicAccessPrevention": "enforced"}})
                mapping["bucket_created"] = True
            except ApiError as error:
                results.append({"destination_bucket": destination, "action": "create_bucket", "error": str(error)})
                if error.code == 403:
                    blocked = str(error)
                continue
        for op in [p for p in planned if p["destination_bucket"] == destination]:
            try:
                path = ("b/" + urllib.parse.quote(op["source_bucket"], safe="") + "/o/"
                        + urllib.parse.quote(op["source_object"], safe="") + "/rewriteTo/b/"
                        + urllib.parse.quote(destination, safe="") + "/o/"
                        + urllib.parse.quote(op["destination_object"], safe=""))
                params = {"sourceGeneration": op["source_generation"], "ifGenerationMatch": "0"}
                while True:
                    rewrite = request(dst_token, path, params=params, body={}, method="POST")
                    if rewrite.get("done"):
                        break
                    params["rewriteToken"] = rewrite["rewriteToken"]
                resource = rewrite["resource"]
                if not equal(op["source_metadata"], resource):
                    raise RuntimeError("Copied object metadata checksum mismatch")
                results.append({**op, "status": "copied_checksum_verified", "destination_generation": resource["generation"]})
            except ApiError as error:
                results.append({**op, "status": "failed", "error": str(error)})
                if error.code == 403:
                    blocked = str(error)
                    break
            save("gcs-copy-results.json", {"mappings": mappings, "results": results, "blocked": blocked})
    summary = {"direction": {"source": SOURCE, "target": TARGET}, "mappings": mappings,
               "already_identical": sum(x.get("identical", 0) for x in mappings),
               "planned": len(planned), "copied_checksum_verified": sum(x.get("status") == "copied_checksum_verified" for x in results),
               "failed": sum(bool(x.get("error")) for x in results), "blocked": blocked,
               "bucket_policies_lifecycle_iam_copied": False, "historical_versions_copied": False,
               "no_source_deleted": True, "no_destination_overwritten": True}
    save("gcs-copy-results.json", {"mappings": mappings, "results": results, "blocked": blocked})
    save("gcs-summary.json", summary)
    print(json.dumps(summary), flush=True)
    return 2 if blocked or summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
