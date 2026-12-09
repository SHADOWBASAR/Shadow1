"""Preserve the complete 513712 BigQuery source in Proton's project-6edb9a2f-24f9-4dec-a8c.

Replica datasets only; no source mutation or existing destination replacement.
Run without --apply to inventory. Credentials never leave process memory.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import importlib.util
import json
import pathlib
import re
import subprocess
import time
import uuid

SPEC = importlib.util.spec_from_file_location("bq_base", pathlib.Path(__file__).with_name("bq_reverse_20261114.py"))
bq = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bq)
bq.DEST = "project-6edb9a2f-24f9-4dec-a8c"
bq.OUT = pathlib.Path(__file__).resolve().parents[2] / "artifacts/cutover-2026-11-14"
bq.ACCOUNTS = {bq.SOURCE: "fatmabasar001@gmail.com", bq.DEST: "silaeren2018@protonmail.com"}
REPLICAS = {ds: ds + "_from_513712_20261114" for ds in bq.DATASETS}


def rewrite(text):
    for source_ds, replica in REPLICAS.items():
        text = text.replace(bq.SOURCE + "." + source_ds + ".", bq.DEST + "." + replica + ".")
    return text


def exists(path):
    try: return bq.request(bq.DEST, "GET", path)
    except bq.ApiError as exc:
        if exc.code != 404: raise
        return None


def query(sql):
    job_id = "shadow_bqcutover_" + uuid.uuid4().hex
    job = bq.request(bq.DEST, "POST", f"projects/{bq.DEST}/jobs", {
        "jobReference": {"projectId": bq.DEST, "location": bq.REGION, "jobId": job_id},
        "configuration": {"query": {"query": sql, "useLegacySql": False, "maximumBytesBilled": "10000000"},
            "labels": {"migration": "from-513712-20261114"}}})
    for _ in range(90):
        if job.get("status", {}).get("state") == "DONE": return job
        time.sleep(2)
        job = bq.request(bq.DEST, "GET", f"projects/{bq.DEST}/jobs/{job_id}?location={bq.REGION}")
    return job


def copy_one(item):
    ds, table = item
    name = table["tableReference"]["tableId"]
    result = bq.copy_table(ds, name, REPLICAS[ds], operation="COPY")
    if result.get("failed_job") or result.get("pending_job"):
        return {"dataset": ds, "table": name, "result": result, "verified": False}
    target_path = f"projects/{bq.DEST}/datasets/{REPLICAS[ds]}/tables/{name}"
    target = bq.request(bq.DEST, "GET", target_path)
    current = bq.request(bq.SOURCE, "GET", f"projects/{bq.SOURCE}/datasets/{ds}/tables/{name}")
    # Labels and descriptions are table metadata, not guaranteed by copy jobs.
    patch = {k: table[k] for k in ("labels", "description", "friendlyName") if k in table and target.get(k) != table[k]}
    if patch:
        target = bq.request(bq.DEST, "PATCH", target_path, patch)
    keys = ("schema", "numRows", "numBytes", "timePartitioning", "rangePartitioning", "clustering", "labels", "description")
    diffs = [k for k in keys if target.get(k) != table.get(k)]
    stable = current.get("lastModifiedTime") == table.get("lastModifiedTime")
    return {"dataset": ds, "table": name, "result": result, "verified": not diffs and stable,
        "differences": diffs, "source_modified_before": table.get("lastModifiedTime"),
        "source_modified_after": current.get("lastModifiedTime"),
        "source_stable_during_copy": stable,
        "source_rows": table.get("numRows"), "destination_rows": target.get("numRows"),
        "source_bytes": table.get("numBytes"), "destination_bytes": target.get("numBytes")}


def create_view(ds, view):
    name = view["tableReference"]["tableId"]
    base = f"projects/{bq.DEST}/datasets/{REPLICAS[ds]}"
    body = {"tableReference": {"projectId": bq.DEST, "datasetId": REPLICAS[ds], "tableId": name},
        "view": dict(view["view"])}
    body["view"]["query"] = rewrite(body["view"]["query"])
    for field in ("description", "labels", "friendlyName"):
        if field in view: body[field] = view[field]
    prior = exists(base + "/tables/" + name)
    if prior is None: created = bq.request(bq.DEST, "POST", base + "/tables", body)
    else: created = prior
    return {"dataset": ds, "view": name, "verified": created.get("view") == body["view"],
        "remaining_source_reference": bq.SOURCE in created.get("view", {}).get("query", "")}


def create_routine(ds, routine):
    name = routine["routineReference"]["routineId"]
    base = f"projects/{bq.DEST}/datasets/{REPLICAS[ds]}"
    fields = ("routineType", "language", "arguments", "returnType", "returnTableType", "definitionBody",
        "importedLibraries", "description", "determinismLevel", "strictMode", "securityMode")
    body = {k: routine[k] for k in fields if k in routine}
    body["definitionBody"] = rewrite(body["definitionBody"])
    body["routineReference"] = {"projectId": bq.DEST, "datasetId": REPLICAS[ds], "routineId": name}
    prior = exists(base + "/routines/" + name)
    created = prior if prior else bq.request(bq.DEST, "POST", base + "/routines", body)
    return {"dataset": ds, "routine": name,
        "verified": all(created.get(k) == v for k, v in body.items()),
        "remaining_source_reference": bq.SOURCE in created.get("definitionBody", "")}


def remote_models(inventory):
    rows = []
    for ds, data in inventory["datasets"].items():
        for model in data["models"]:
            name = model["modelReference"]["modelId"]
            info = model.get("remoteModelInfo", {})
            if not info:
                rows.append({"model": name, "blocker": "Non-remote model needs model copy job"}); continue
            original_conn = info.get("connection", "").split(".")[-1]
            conn_id = "shadow_513712_" + original_conn + "_20261114"
            conn_parent = f"projects/{bq.DEST}/locations/{bq.REGION}"
            try:
                try:
                    connection = bq.request(bq.DEST, "GET", conn_parent + "/connections/" + conn_id, service="connection")
                except bq.ApiError as exc:
                    if exc.code != 404: raise
                    connection = bq.request(bq.DEST, "POST", conn_parent + "/connections?connectionId=" + conn_id,
                        {"friendlyName": "SHADOW imported Vertex AI connection", "cloudResource": {}}, service="connection")
                sa = connection.get("cloudResource", {}).get("serviceAccountId")
                # Explicit minimum workload permission for this new target-project connection.
                role = subprocess.run(["gcloud.cmd", "projects", "add-iam-policy-binding", bq.DEST,
                    "--account=silaeren2018@protonmail.com", "--member=serviceAccount:" + sa,
                    "--role=roles/aiplatform.user", "--condition=None", "--quiet", "--format=none"], capture_output=True, text=True)
                if role.returncode:
                    rows.append({"model": name, "connection": connection, "blocker": "Connection SA Vertex AI role assignment failed", "detail": role.stderr[-1200:]}); continue
                endpoint = info["endpoint"].split("/")[-1]
                if not re.fullmatch(r"[A-Za-z0-9_.-]+", endpoint): raise ValueError("Unexpected remote endpoint")
                target = f"{bq.DEST}.{REPLICAS[ds]}.{name}"
                sql = f"CREATE MODEL `{target}` REMOTE WITH CONNECTION `{bq.DEST}.{bq.REGION}.{conn_id}` OPTIONS(ENDPOINT='{endpoint}')"
                prior = exists(f"projects/{bq.DEST}/datasets/{REPLICAS[ds]}/models/{name}")
                job = None if prior else query(sql)
                result = exists(f"projects/{bq.DEST}/datasets/{REPLICAS[ds]}/models/{name}")
                rows.append({"model": name, "destination": target, "connection": connection,
                    "ddl": sql, "job": job, "metadata": result,
                    "verified": bool(result and bq.SOURCE not in json.dumps(result.get("remoteModelInfo", {})))})
            except (bq.ApiError, ValueError) as exc:
                rows.append({"model": name, "blocker": str(exc)})
    return rows


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    for project, account in bq.ACCOUNTS.items():
        bq.TOKENS[project] = subprocess.check_output(["gcloud.cmd", "auth", "print-access-token", "--account=" + account], text=True).strip()
    inv = bq.inventory(bq.SOURCE)
    bq.save("bq-source-inventory.json", inv)
    report = {"source": bq.SOURCE, "destination": bq.DEST, "replica_datasets": REPLICAS,
        "tables": [], "views": [], "routines": [], "models": [], "blockers": []}
    if not args.apply: return 0
    for ds in REPLICAS.values():
        try:
            existing = bq.request(bq.DEST, "GET", f"projects/{bq.DEST}/datasets/{ds}")
        except bq.ApiError as exc:
            if exc.code != 404: raise
            existing = None
        if existing is None:
            bq.ensure_dataset(ds)
        elif existing.get("labels", {}).get("migration") != "from-513712-20261114":
            raise RuntimeError(f"Refusing pre-existing destination dataset without Nov 14 ownership label: {ds}")
    tables = [(ds, t) for ds, data in inv["datasets"].items() for t in data["tables"] if t["type"] == "TABLE"]
    first = copy_one(tables[0]); report["tables"].append(first); bq.save("bq-cutover.json", report)
    print(json.dumps({"first_copy": first}), flush=True)
    if not first["verified"]: return 2
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(copy_one, item): item for item in tables[1:]}
        for future in concurrent.futures.as_completed(futures):
            ds, table = futures[future]
            try: report["tables"].append(future.result())
            except Exception as exc: report["blockers"].append({"table": table["tableReference"]["tableId"], "dataset": ds, "error": str(exc)})
            bq.save("bq-cutover.json", report)
    for ds, data in inv["datasets"].items():
        for view in data["tables"]:
            if view["type"] != "VIEW": continue
            try: report["views"].append(create_view(ds, view))
            except bq.ApiError as exc: report["blockers"].append({"view": view["tableReference"], "error": str(exc)})
        # The TVFs depend on the views above; create in dependency order.
        for routine in data["routines"]:
            try: report["routines"].append(create_routine(ds, routine))
            except bq.ApiError as exc: report["blockers"].append({"routine": routine["routineReference"], "error": str(exc)})
    report["models"] = remote_models(inv)
    def key_binding(item):
        ds, table = item
        name = table["tableReference"]["tableId"]
        metadata = bq.request(bq.DEST, "GET", f"projects/{bq.DEST}/datasets/{REPLICAS[ds]}/tables/{name}")
        return {"table": f"{REPLICAS[ds]}.{name}", "encryptionConfiguration": metadata.get("encryptionConfiguration"),
                "streamingBuffer": metadata.get("streamingBuffer")}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        bindings = list(pool.map(key_binding, tables))
    report["encryption_binding_audit"] = {"tables_checked": len(bindings),
        "customer_managed_keys": [r for r in bindings if r["encryptionConfiguration"]],
        "source_kms_dependencies": [r for r in bindings if bq.SOURCE in json.dumps(r.get("encryptionConfiguration"))],
        "streaming_buffers": [r for r in bindings if r["streamingBuffer"]]}
    report["source_rows"] = sum(int(t.get("numRows", "0")) for _, t in tables)
    report["source_bytes"] = sum(int(t.get("numBytes", "0")) for _, t in tables)
    report["verified_tables"] = sum(t.get("verified", False) for t in report["tables"])
    report["stable_tables"] = sum(t.get("source_stable_during_copy", False) for t in report["tables"])
    report["ready_table_replica"] = report["verified_tables"] == len(tables) and report["stable_tables"] == len(tables) and not report["encryption_binding_audit"]["source_kms_dependencies"]
    report["ready_data_and_definitions"] = (report["ready_table_replica"] and not report["blockers"]
        and all(r.get("verified", False) for group in ("views", "routines", "models") for r in report[group]))
    bq.save("bq-cutover.json", report)
    print(json.dumps({"tables": len(tables), "verified_tables": report["verified_tables"],
        "stable_tables": report["stable_tables"], "views": report["views"], "routines": report["routines"],
        "models": [{"model": m.get("model"), "verified": m.get("verified"), "blocker": m.get("blocker")} for m in report["models"]],
        "blockers": report["blockers"], "source_rows": report["source_rows"], "source_bytes": report["source_bytes"]}), flush=True)
    return 0 if report["ready_data_and_definitions"] else 2


if __name__ == "__main__": raise SystemExit(main())
