"""Copy generation-pinned GCS current/history objects to private archival buckets.

User-authorized source 513712 -> working Protonmail project project-6edb9a2f-24f9-4dec-a8c.
No source deletes, target overwrites, public IAM cloning or billing changes.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import importlib.util
import json
from pathlib import Path
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/cutover-2026-11-13"
SOURCE, TARGET = "project-6edb9a2f-24f9-4dec-a8c-513712", "project-6edb9a2f-24f9-4dec-a8c"
TARGET_NUMBER = "303598591671"
spec = importlib.util.spec_from_file_location("gcs_api", Path(__file__).with_name("gcs_reverse_20261113.py"))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
FRIENDLY = {
    "shadow-513712-asi-arch-artifacts": "project-6edb9a2f-24f9-4dec-a8c-import-513712-asi-arch-artifacts",
    "shadow-513712-asi-knowledge": "project-6edb9a2f-24f9-4dec-a8c-import-513712-asi-knowledge",
    "shadow-513712-disk-and-vm-backups": "project-6edb9a2f-24f9-4dec-a8c-import-513712-disk-and-vm-backups",
    "shadow-knowledge-base-513712": "project-6edb9a2f-24f9-4dec-a8c-import-513712-knowledge-base",
    "shadow-513712-legacy-ai-platform": "project-6edb9a2f-24f9-4dec-a8c-import-513712-legacy-ai-platform",
    "shadow-513712-legacy-import-content": "project-6edb9a2f-24f9-4dec-a8c-import-513712-legacy-import-content",
    "shadow-513712-legacy-videos": "project-6edb9a2f-24f9-4dec-a8c-import-513712-legacy-videos",
}


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def all_objects(token, bucket):
    return api.listing(token, "b/" + urllib.parse.quote(bucket, safe="") + "/o",
                       {"maxResults": 1000, "versions": "true",
                        "fields": "items(name,generation,size,crc32c,md5Hash,timeDeleted,storageClass,updated),nextPageToken"})


def target_bucket(source):
    return FRIENDLY.get(source, "project-6edb9a2f-24f9-4dec-a8c-import-513712-" + hashlib.sha256(source.encode()).hexdigest()[:12])


def ensure_bucket(token, source, destination):
    try:
        existing = api.request(token, "b/" + destination)
        if str(existing["projectNumber"]) != TARGET_NUMBER:
            raise RuntimeError("Destination bucket belongs to another project")
        if not existing.get("iamConfiguration", {}).get("uniformBucketLevelAccess", {}).get("enabled"):
            raise RuntimeError("Existing destination is not private uniform bucket; refusing policy mutation")
        return existing
    except api.ApiError as error:
        if error.code != 404:
            raise
    return api.request(token, "b", params={"project": TARGET}, method="POST",
                       body={"name": destination, "location": source.get("location", "EUROPE-WEST3"),
                             "storageClass": "STANDARD", "iamConfiguration": {
                                 "uniformBucketLevelAccess": {"enabled": True},
                                 "publicAccessPrevention": "enforced"}})


def transfer(token, operation):
    destination = operation["destination_bucket"]
    path_name = urllib.parse.quote(operation["destination_object"], safe="")
    try:
        try:
            existing = api.request(token, "b/" + destination + "/o/" + path_name)
            if not api.equal(operation["source_metadata"], existing):
                raise RuntimeError("Existing import object differs; refusing overwrite")
            return {**operation, "status": "verified_existing", "destination_generation": existing["generation"]}
        except api.ApiError as error:
            if error.code != 404:
                raise
        rewrite_path = ("b/" + operation["source_bucket"] + "/o/"
                        + urllib.parse.quote(operation["source_object"], safe="")
                        + "/rewriteTo/b/" + destination + "/o/" + path_name)
        params = {"sourceGeneration": operation["source_generation"], "ifGenerationMatch": "0"}
        while True:
            response = api.request(token, rewrite_path, params=params, body={}, method="POST")
            if response.get("done"):
                resource = response["resource"]
                break
            params["rewriteToken"] = response["rewriteToken"]
        if not api.equal(operation["source_metadata"], resource):
            raise RuntimeError("Destination hash/size differs from source")
        return {**operation, "status": "copied_verified", "destination_generation": resource["generation"]}
    except Exception as error:
        return {**operation, "status": "failed", "error": str(error)[:1000]}


def main():
    source_token = api.token("fatmabasar001@gmail.com")
    destination_token = api.token("silaeren2018@protonmail.com")
    source_buckets = api.listing(source_token, "b", {"project": SOURCE})
    existing_targets = api.listing(destination_token, "b", {"project": TARGET})
    inventory = {"source_project": SOURCE, "target_project": TARGET,
                 "source_buckets": source_buckets, "target_buckets_before": existing_targets,
                 "bucket_policies": [], "mappings": [], "objects": [], "inventory_errors": []}
    operations = []
    for bucket in source_buckets:
        name, destination = bucket["name"], target_bucket(bucket["name"])
        mapping = {"source": name, "destination": destination}
        inventory["mappings"].append(mapping)
        try:
            policy = api.request(source_token, "b/" + name + "/iam", params={"optionsRequestedPolicyVersion": 3})
            inventory["bucket_policies"].append({"bucket": name, "policy": policy})
        except Exception as error:
            inventory["bucket_policies"].append({"bucket": name, "error": str(error)[:1000]})
        try:
            versions = all_objects(source_token, name)
            current = api.objects(source_token, name)
            current_generation = {obj["name"]: obj["generation"] for obj in current}
            mapping.update(current_count=len(current), listed_versions_count=len(versions))
            inventory["objects"].append({"bucket": name, "current": current, "all_listed_versions": versions})
            for obj in versions:
                live = current_generation.get(obj["name"]) == obj["generation"]
                target_name = obj["name"] if live else (
                    "_source_versions/" + hashlib.sha256(obj["name"].encode()).hexdigest() + "/" + obj["generation"])
                operations.append({"source_bucket": name, "source_object": obj["name"],
                                   "source_generation": obj["generation"], "source_metadata": obj,
                                   "is_current_source_generation": live,
                                   "destination_bucket": destination, "destination_object": target_name})
        except Exception as error:
            inventory["inventory_errors"].append({"bucket": name, "error": str(error)[:1000]})
    save("gcs-source-inventory.json", inventory)
    plan = {"source_project": SOURCE, "target_project": TARGET, "mappings": inventory["mappings"], "operations": operations}
    save("gcs-copy-plan.json", plan)
    print(json.dumps({"phase": "inventory", "source_buckets": len(source_buckets),
                      "current_objects": sum(x.get("current_count", 0) for x in inventory["mappings"]),
                      "all_listed_generations": len(operations),
                      "bytes": sum(int(x["source_metadata"]["size"]) for x in operations),
                      "inventory_errors": len(inventory["inventory_errors"])}), flush=True)
    created = []
    for bucket in source_buckets:
        destination = target_bucket(bucket["name"])
        created.append(ensure_bucket(destination_token, bucket, destination))
    save("gcs-destination-buckets.json", created)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(transfer, destination_token, operation) for operation in operations]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
            if len(results) % 100 == 0 or len(results) == len(operations):
                save("gcs-copy-results.json", results)
                print(json.dumps({"phase": "copy", "processed": len(results), "total": len(operations),
                                  "failed": sum(x["status"] == "failed" for x in results)}), flush=True)
    # Independent post-copy metadata inventory verifies all mapped source generations.
    destination_objects = {}
    for mapping in inventory["mappings"]:
        destination_objects[mapping["destination"]] = {o["name"]: o for o in api.objects(destination_token, mapping["destination"])}
    verification = []
    for operation in operations:
        found = destination_objects[operation["destination_bucket"]].get(operation["destination_object"])
        verification.append({"source_bucket": operation["source_bucket"], "source_object": operation["source_object"],
                             "source_generation": operation["source_generation"],
                             "destination_bucket": operation["destination_bucket"], "destination_object": operation["destination_object"],
                             "destination_generation": found.get("generation") if found else None,
                             "hash_size_equal": bool(found and api.equal(operation["source_metadata"], found))})
    save("gcs-destination-verification.json", verification)
    summary = {"source_project": SOURCE, "target_project": TARGET, "source_buckets": len(source_buckets),
               "current_objects": sum(x.get("current_count", 0) for x in inventory["mappings"]),
               "all_listed_generations": len(operations),
               "noncurrent_generations": sum(not x["is_current_source_generation"] for x in operations),
               "copied_verified": sum(x["status"] == "copied_verified" for x in results),
               "already_verified": sum(x["status"] == "verified_existing" for x in results),
               "failed": sum(x["status"] == "failed" for x in results),
               "independent_hash_size_matches": sum(x["hash_size_equal"] for x in verification),
               "total_source_bytes": sum(int(x["source_metadata"]["size"]) for x in operations),
               "inventory_errors": inventory["inventory_errors"], "mappings": inventory["mappings"],
               "source_bucket_configuration_and_iam_archived": True,
               "source_iam_or_lifecycle_applied_to_target": False,
               "historical_generation_numbers_preserved_as_provenance_not_target_generation": True,
               "soft_deleted_objects": "not listed by versions=true; recoverable soft-deleted history is outside this copy",
               "source_deletes": 0, "target_overwrites": 0}
    save("gcs-summary.json", summary)
    print(json.dumps(summary), flush=True)
    return 1 if summary["failed"] or summary["inventory_errors"] or summary["independent_hash_size_matches"] != len(operations) else 0


if __name__ == "__main__":
    raise SystemExit(main())
