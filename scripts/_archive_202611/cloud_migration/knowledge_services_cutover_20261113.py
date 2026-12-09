"""Read-only portable exports of source Vertex/Discovery knowledge services.

No credentials are written; source services are never changed. Bounded exports
fail explicitly rather than silently truncating. Source content URIs stay in the
manifest so copied GCS objects can be resolved through the GCS migration map.
"""
from __future__ import annotations
import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import urllib.error
import urllib.parse
import urllib.request

SOURCE = "project-6edb9a2f-24f9-4dec-a8c-513712"
TARGET = "project-6edb9a2f-24f9-4dec-a8c"
NUMBER = "439916750811"
REGION = "europe-west3"
OUT = pathlib.Path(__file__).resolve().parents[2] / "artifacts/cutover-2026-11-13"
TOKEN = ""
LIMIT = 20000
MAX_BYTES = 100 * 1024 * 1024


def get(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES: return {"export_incomplete": "single API response exceeds100MiB"}
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        try:
            detail = json.load(exc).get("error")
        except (ValueError, UnicodeError):
            detail = {"message": "Non-JSON API error response", "status": str(exc.reason)}
        return {"http_status": exc.code, "error": detail}


def all_pages(url, field):
    rows, pages, total = [], 0, 0
    while True:
        result = get(url); pages += 1
        if "error" in result or "export_incomplete" in result: return {"items": rows, "pages": pages, **result}
        rows.extend(result.get(field, [])); total += len(json.dumps(result).encode())
        token = result.get("nextPageToken")
        if not token: return {"items": rows, "pages": pages, "complete": True, "response_bytes": total}
        if len(rows) > LIMIT or total > MAX_BYTES:
            return {"items": rows, "pages": pages, "complete": False, "export_incomplete": "preflight bound reached", "nextPageToken": token}
        url = url.split("&pageToken=")[0] + "&pageToken=" + urllib.parse.quote(token)


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data = path.read_bytes()
    return {"file": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def vertex_export():
    prefix = f"https://{REGION}-aiplatform.googleapis.com/v1/projects/{SOURCE}/locations/{REGION}"
    datasets = all_pages(prefix + "/datasets?pageSize=100", "datasets")
    exported = []
    for dataset in datasets.get("items", []):
        name = dataset["name"]; base = f"https://{REGION}-aiplatform.googleapis.com/v1/{name}"
        item = {"metadata": get(base), "dataItems": all_pages(base + "/dataItems?pageSize=100", "dataItems"),
            "savedQueries": all_pages(base + "/savedQueries?pageSize=100", "savedQueries"),
            "versions": all_pages(base + "/datasetVersions?pageSize=100", "datasetVersions")}
        annotations = []
        for data_item in item["dataItems"].get("items", []):
            annotations.append({"dataItem": data_item["name"], "annotations": all_pages(f"https://{REGION}-aiplatform.googleapis.com/v1/" + data_item["name"] + "/annotations?pageSize=100", "annotations")})
        item["annotations"] = annotations; exported.append(item)
    stores = all_pages(prefix + "/metadataStores?pageSize=100", "metadataStores")
    metadata = []
    for store in stores.get("items", []):
        base = f"https://{REGION}-aiplatform.googleapis.com/v1/" + store["name"]
        entry = {"metadata": get(base)}
        for field in ("artifacts", "executions", "contexts", "metadataSchemas"):
            entry[field] = all_pages(base + "/" + field + "?pageSize=100", field)
        # Context subgraphs retain associations/events that entity lists omit.
        entry["lineage"] = [get(f"https://{REGION}-aiplatform.googleapis.com/v1/" + context["name"] + ":queryContextLineageSubgraph") for context in entry["contexts"].get("items", [])]
        metadata.append(entry)
    return {"source_project": SOURCE, "target_project": TARGET, "region": REGION,
        "dataset_list": datasets, "datasets": exported, "metadata_store_list": stores, "metadata_stores": metadata}


def discovery_location(location):
    host = "discoveryengine.googleapis.com" if location == "global" else f"{location}-discoveryengine.googleapis.com"
    prefix = f"https://{host}/v1/projects/{SOURCE}/locations/{location}"
    collections = all_pages(prefix + "/collections?pageSize=100", "collections")
    names = {c["name"] for c in collections.get("items", [])}
    names.add(f"projects/{SOURCE}/locations/{location}/collections/default_collection")
    result = {"location": location, "host": host, "collections": collections, "dataStores": [], "engines": []}
    for collection in sorted(names):
        base = f"https://{host}/v1/" + collection
        stores = all_pages(base + "/dataStores?pageSize=100", "dataStores")
        engines = all_pages(base + "/engines?pageSize=100", "engines")
        result.setdefault("listing_results", []).append({"collection": collection, "stores": {k: v for k, v in stores.items() if k != "items"}, "engines": {k: v for k, v in engines.items() if k != "items"}})
        for store in stores.get("items", []):
            name = store["name"]; storebase = f"https://{host}/v1/" + name
            schemas = all_pages(storebase + "/schemas?pageSize=100", "schemas")
            branches = []
            # Discovery Engine branches are the three fixed IDs0,1,2.
            for branch in ("0", "1", "2"):
                docs = all_pages(storebase + f"/branches/{branch}/documents?pageSize=100", "documents")
                branches.append({"branch": branch, "documents": docs})
            result["dataStores"].append({"metadata": get(storebase), "schemas": schemas, "branches": branches})
        for engine in engines.get("items", []):
            enginebase = f"https://{host}/v1/" + engine["name"]
            result["engines"].append({"metadata": get(enginebase),
                "servingConfigs": all_pages(enginebase + "/servingConfigs?pageSize=100", "servingConfigs"),
                "controls": all_pages(enginebase + "/controls?pageSize=100", "controls")})
    return result


def main():
    global TOKEN
    TOKEN = subprocess.check_output(["gcloud.cmd", "auth", "print-access-token", "--account=fatmabasar001@gmail.com"], text=True).strip()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        vf = pool.submit(vertex_export)
        discovery = list(pool.map(discovery_location, ("global", "eu", "us")))
        vertex = vf.result()
    files = [save("knowledge-vertex-export.json", vertex), save("knowledge-discovery-export.json", discovery)]
    summary = {"source": SOURCE, "target": TARGET, "files": files,
        "vertex_datasets": [{"name": x["metadata"].get("name"), "data_items": len(x["dataItems"].get("items", [])), "complete": x["dataItems"].get("complete")} for x in vertex["datasets"]],
        "metadata_stores": [{"name": x["metadata"].get("name"), **{field: len(x[field].get("items", [])) for field in ("artifacts", "executions", "contexts", "metadataSchemas")}} for x in vertex["metadata_stores"]],
        "discovery": [{"location": loc["location"], "stores": [{"name": s["metadata"].get("name"), "branches": [{"branch": b["branch"], "documents": len(b["documents"].get("items", [])), "complete": b["documents"].get("complete"), "error": b["documents"].get("error")} for b in s["branches"]]} for s in loc["dataStores"]], "engines": [e["metadata"].get("name") for e in loc["engines"]]} for loc in discovery]}
    save("knowledge-export-summary.json", summary)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__": main()
