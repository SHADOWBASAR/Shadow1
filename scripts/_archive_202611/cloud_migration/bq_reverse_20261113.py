"""Additive, resumable BigQuery migration; credentials remain only in memory.

Source: project-6edb9a2f-24f9-4dec-a8c-513712. Destination: project-6edb9a2f-24f9-4dec-a8c.
No existing destination tables, views, models or routines are replaced.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import pathlib
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

SOURCE = "project-6edb9a2f-24f9-4dec-a8c-513712"
DEST = "project-6edb9a2f-24f9-4dec-a8c"
DATASETS = ("shadow_asi_arch", "sui_security_graph")
REGION = "europe-west3"
OUT = pathlib.Path(__file__).resolve().parents[2] / "artifacts/reverse-migration-2026-11-13"
ACCOUNTS = {SOURCE: "fatmabasar001@gmail.com", DEST: "silaeren2018@protonmail.com"}
TOKENS: dict[str, str] = {}


class ApiError(RuntimeError):
    def __init__(self, code, payload):
        self.code, self.payload = code, payload
        super().__init__(f"HTTP {code}: {payload}")


def request(project, method, path, body=None, service="bigquery"):
    prefix = "https://bigquery.googleapis.com/bigquery/v2/" if service == "bigquery" else "https://bigqueryconnection.googleapis.com/v1/"
    req = urllib.request.Request(prefix + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + TOKENS[project], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        try: payload = json.load(exc)
        except ValueError: payload = {"error": "non-JSON response"}
        raise ApiError(exc.code, payload) from None


def listing(project, path, field):
    items = []
    while True:
        result = request(project, "GET", path)
        items.extend(result.get(field, []))
        if not result.get("nextPageToken"): return items
        separator = "&" if "?" in path else "?"
        path = path.split("&pageToken=")[0] + separator + "pageToken=" + urllib.parse.quote(result["nextPageToken"])


def capture(fn):
    try: return fn()
    except ApiError as exc: return {"error": exc.payload, "http_status": exc.code}


def inventory(project):
    result = {"project": project, "account_label": ACCOUNTS[project], "datasets": {}}
    for ds in DATASETS:
        base = f"projects/{project}/datasets/{ds}"
        tables = listing(project, base + "/tables?maxResults=1000", "tables")
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            full = list(pool.map(lambda t: request(project, "GET", base + "/tables/" + t["tableReference"]["tableId"]), tables))
        models = listing(project, base + "/models?maxResults=1000", "models")
        models_full = [capture(lambda m=m: request(project, "GET", base + "/models/" + m["modelReference"]["modelId"])) for m in models]
        routines = listing(project, base + "/routines?maxResults=1000", "routines")
        routines_full = [capture(lambda r=r: request(project, "GET", base + "/routines/" + r["routineReference"]["routineId"])) for r in routines]
        result["datasets"][ds] = {"metadata": request(project, "GET", base), "tables": full, "models": models_full, "routines": routines_full}
    result["connections"] = capture(lambda: request(project, "GET", f"projects/{project}/locations/{REGION}/connections?pageSize=1000", service="connection"))
    return result


def save(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ensure_dataset(ds):
    try:
        return request(DEST, "GET", f"projects/{DEST}/datasets/{ds}")
    except ApiError as exc:
        if exc.code != 404: raise
    return request(DEST, "POST", f"projects/{DEST}/datasets", {
        "datasetReference": {"projectId": DEST, "datasetId": ds}, "location": REGION,
        "description": "Preserved source import from project-6edb9a2f-24f9-4dec-a8c-513712 on 2026-11-13; original destination objects retained.",
        "labels": {"migration": "from-513712-20261113"}})


def copy_table(ds, table, target_ds, operation="COPY"):
    try:
        prior = request(DEST, "GET", f"projects/{DEST}/datasets/{target_ds}/tables/{table}")
    except ApiError as exc:
        if exc.code != 404: raise
    else:
        return {"state": "EXISTING_PRESERVED", "destination": f"{DEST}.{target_ds}.{table}",
                "numRows": prior.get("numRows"), "numBytes": prior.get("numBytes")}
    job_id = "shadow_import_20261113_" + uuid.uuid4().hex
    body = {"jobReference": {"projectId": DEST, "jobId": job_id, "location": REGION},
        "configuration": {"labels": {"migration": "from-513712-20261113"}, "copy": {
            "sourceTable": {"projectId": SOURCE, "datasetId": ds, "tableId": table},
            "destinationTable": {"projectId": DEST, "datasetId": target_ds, "tableId": table},
            "createDisposition": "CREATE_IF_NEEDED", "writeDisposition": "WRITE_EMPTY", "operationType": operation}}}
    job = request(DEST, "POST", f"projects/{DEST}/jobs", body)
    deadline = time.monotonic() + 180
    while job.get("status", {}).get("state") != "DONE":
        if time.monotonic() >= deadline: return {"pending_job": job_id, "job": job}
        time.sleep(2)
        job = request(DEST, "GET", f"projects/{DEST}/jobs/{job_id}?location={REGION}")
    if job.get("status", {}).get("errorResult"): return {"failed_job": job_id, "job": job}
    metadata = request(DEST, "GET", f"projects/{DEST}/datasets/{target_ds}/tables/{table}")
    return {"job_id": job_id, "state": "DONE", "operation": operation,
        "destination": f"{DEST}.{target_ds}.{table}", "numRows": metadata.get("numRows"),
        "numBytes": metadata.get("numBytes"), "schema": metadata.get("schema"), "cloneDefinition": metadata.get("cloneDefinition")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    # Cross-organization CLONE is rejected; COPY is portable and preserves source.
    parser.add_argument("--copy-operation", choices=("COPY", "CLONE"), default="COPY")
    args = parser.parse_args()
    for project, account in ACCOUNTS.items():
        TOKENS[project] = subprocess.check_output(["gcloud.cmd", "auth", "print-access-token", "--account=" + account], text=True).strip()
    inv = {p: inventory(p) for p in (SOURCE, DEST)}
    save("bq-inventory.json", {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(), "projects": inv})
    summary = {p: {ds: {"tables": len(v["tables"]), "models": len(v["models"]), "routines": len(v["routines"])} for ds, v in data["datasets"].items()} for p, data in inv.items()}
    print(json.dumps({"inventory": summary}))
    if not args.apply: return 0
    actions = []
    for ds in DATASETS:
        src, dest = inv[SOURCE]["datasets"][ds], inv[DEST]["datasets"][ds]
        dst_by_id = {t["tableReference"]["tableId"]: t for t in dest["tables"]}
        for table in src["tables"]:
            name = table["tableReference"]["tableId"]
            prior = dst_by_id.get(name)
            if table["type"] != "TABLE":
                actions.append({"source": f"{SOURCE}.{ds}.{name}", "type": table["type"], "action": "definition_preserved; dependency mapping pending"})
                continue
            keys = ("numRows", "numBytes", "schema", "timePartitioning", "clustering")
            if prior is not None and all(table.get(k) == prior.get(k) for k in keys):
                actions.append({"source": f"{SOURCE}.{ds}.{name}", "action": "metadata_equal_existing_preserved"})
                continue
            target_ds = ds if prior is None else ds + "_from_513712_20261113"
            try:
                ensure_dataset(target_ds)
                result = copy_table(ds, name, target_ds, args.copy_operation)
            except ApiError as exc:
                actions.append({"source": f"{SOURCE}.{ds}.{name}", "target_dataset": target_ds, "http_status": exc.code, "error": exc.payload})
                save("bq-actions.json", actions)
                # Billing/policy failures apply to the project; do not flood retries.
                if exc.code == 403:
                    print(json.dumps({"blocked": actions[-1], "completed_actions": len(actions)}))
                    return 2
                continue
            actions.append({"source": f"{SOURCE}.{ds}.{name}", "source_numRows": table.get("numRows"), "source_numBytes": table.get("numBytes"), "result": result})
            save("bq-actions.json", actions)
            if result.get("failed_job"):
                print(json.dumps({"job_failed": result["job"]["status"], "completed_actions": len(actions)}))
                return 2
    save("bq-actions.json", actions)
    print(json.dumps({"actions": len(actions), "copy_completed": sum(a.get("result", {}).get("state") == "DONE" for a in actions)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
