"""Archive migration proofs and requested Spanner metadata to private target GCS."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/cutover-2026-11-13"
BUCKET = "project-6edb9a2f-24f9-4dec-a8c-import-513712-disk-and-vm-backups"
spec = importlib.util.spec_from_file_location("gcs", Path(__file__).with_name("gcs_reverse_20261113.py"))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def upload(token, path, prefix):
    payload = path.read_bytes()
    sha256 = hashlib.sha256(payload).hexdigest()
    name = prefix + "/" + sha256[:16] + "/" + path.name
    url = ("https://storage.googleapis.com/upload/storage/v1/b/" + BUCKET + "/o?"
           + urllib.parse.urlencode({"uploadType": "media", "name": name, "ifGenerationMatch": "0"}))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=payload, method="POST",
                headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}), timeout=120) as response:
            obj = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code != 412:
            raise
        obj = api.request(token, "b/" + BUCKET + "/o/" + urllib.parse.quote(name, safe=""))
    if int(obj["size"]) != len(payload) or obj["md5Hash"] != base64.b64encode(hashlib.md5(payload).digest()).decode():
        raise RuntimeError("Cloud metadata differs from uploaded proof")
    read_url = ("https://storage.googleapis.com/download/storage/v1/b/" + BUCKET + "/o/"
                + urllib.parse.quote(name, safe="") + "?"
                + urllib.parse.urlencode({"alt": "media", "generation": obj["generation"]}))
    with urllib.request.urlopen(urllib.request.Request(read_url, headers={"Authorization": "Bearer " + token}), timeout=120) as response:
        actual = hashlib.sha256(response.read()).hexdigest()
    if actual != sha256:
        raise RuntimeError("Cloud proof readback SHA256 mismatch")
    return {"local_file": str(path.relative_to(ROOT)), "uri": "gs://" + BUCKET + "/" + name,
            "generation": obj["generation"], "size": len(payload), "sha256": sha256,
            "readback_sha256": actual, "status": "uploaded_and_readback_verified"}


def main():
    token = api.token("silaeren2018@protonmail.com")
    files = ["gcs-source-inventory.json", "gcs-copy-plan.json", "gcs-copy-results.json",
             "gcs-destination-verification.json", "gcs-destination-buckets.json", "gcs-summary.json",
             "gcs-soft-deleted-inventory.json", "gcs-soft-deleted-recovery-probe.json",
             "gcs-soft-deleted-preserved.json", "gcs-source-stability-recheck.json"]
    results = [upload(token, OUT / name, "cutover/gcs/20261113") for name in files]
    validation = OUT / "spanner-export-validation.json"
    if validation.exists():
        results.append(upload(token, validation, "cutover/spanner"))
    index = {"target_project": "project-6edb9a2f-24f9-4dec-a8c", "bucket": BUCKET, "proofs": results,
             "all_cloud_readbacks_verified": True}
    index_path = OUT / "gcs-metadata-archive-index.json"
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    receipt = upload(token, index_path, "cutover/gcs/20261113")
    (OUT / "gcs-metadata-archive-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verified_proof_files": len(results), "verified_proof_bytes": sum(r["size"] for r in results),
                      "cloud_index_uri": receipt["uri"], "cloud_index_generation": receipt["generation"]}))


if __name__ == "__main__":
    main()
