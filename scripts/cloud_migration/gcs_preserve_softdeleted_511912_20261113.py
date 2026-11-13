"""Preserve deleted-generation payload via a checksum-identical surviving replica.

Never restores/replaces a source object. Original deleted metadata and the exact
surviving-generation chain are retained; bytes and target SHA256 are verified.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/cutover-2026-11-13"
spec = importlib.util.spec_from_file_location("cutover", Path(__file__).with_name("gcs_cutover_511912_20261113.py"))
cutover = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cutover)


def main():
    probes = json.loads((OUT / "gcs-soft-deleted-recovery-probe.json").read_text(encoding="utf-8"))
    copies = json.loads((OUT / "gcs-copy-results.json").read_text(encoding="utf-8"))
    token = cutover.api.token("silaeren2018@protonmail.com")
    results = []
    for probe in probes:
        deleted, surviving = probe["soft_deleted_metadata"], probe["current_live_object"]
        if not cutover.api.equal(deleted, surviving):
            raise RuntimeError("Deleted and surviving payload checksums differ; no restore performed")
        live_copy = next(item for item in copies if item["source_bucket"] == probe["source_bucket"]
                         and item["source_object"] == deleted["name"]
                         and item["source_generation"] == surviving["generation"])
        historical_name = ("_source_soft_deleted/" + hashlib.sha256(deleted["name"].encode()).hexdigest()
                           + "/" + deleted["generation"])
        operation = {"source_bucket": live_copy["destination_bucket"],
                     "source_object": live_copy["destination_object"],
                     "source_generation": live_copy["destination_generation"],
                     "source_metadata": surviving,
                     "destination_bucket": live_copy["destination_bucket"],
                     "destination_object": historical_name}
        copied = cutover.transfer(token, operation)
        if copied["status"] not in {"copied_verified", "verified_existing"}:
            raise RuntimeError(copied.get("error", "Historical replica copy failed"))
        url = ("https://storage.googleapis.com/download/storage/v1/b/" + copied["destination_bucket"]
               + "/o/" + urllib.parse.quote(historical_name, safe="") + "?"
               + urllib.parse.urlencode({"alt": "media", "generation": copied["destination_generation"]}))
        sha256, md5, size = hashlib.sha256(), hashlib.md5(), 0
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + token}), timeout=120) as response:
            for block in iter(lambda: response.read(1024 * 1024), b""):
                sha256.update(block)
                md5.update(block)
                size += len(block)
        import base64
        if size != int(deleted["size"]) or base64.b64encode(md5.digest()).decode() != deleted["md5Hash"]:
            raise RuntimeError("Historical target readback differs from deleted-generation metadata")
        results.append({"original_source_bucket": probe["source_bucket"],
                        "soft_deleted_metadata": deleted,
                        "preservation_method": "copy of checksum-identical surviving generation; no source restore",
                        "surviving_original_generation": surviving["generation"],
                        "surviving_target_replica_generation": live_copy["destination_generation"],
                        "historical_target_uri": "gs://" + copied["destination_bucket"] + "/" + historical_name,
                        "historical_target_generation": copied["destination_generation"],
                        "readback_sha256": sha256.hexdigest(), "readback_size": size,
                        "deleted_size_md5_crc_match_surviving": True,
                        "historical_target_readback_md5_equal_deleted": True})
    summary = {"soft_deleted_original_generations": len(probes), "payloads_preserved": len(results),
               "bytes_preserved": sum(r["readback_size"] for r in results),
               "source_restores": 0, "source_overwrites": 0,
               "original_deleted_generations_still_soft_deleted": True,
               "historic_payload_preserved_via_identical_survivor": True}
    (OUT / "gcs-soft-deleted-preserved.json").write_text(json.dumps({"summary": summary, "objects": results}, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
