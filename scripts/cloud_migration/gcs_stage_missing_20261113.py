"""Read only the generation-pinned missing GCS objects into ignored local staging.

Payload names are source-identity hashes. No cloud writes, target overwrites,
credentials on disk, or source object names used as filesystem paths.
"""
from __future__ import annotations

import base64
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/reverse-migration-2026-11-13"
PAYLOADS = OUT / "gcs-payloads"
SOURCE_ACCOUNT = "fatmabasar001@gmail.com"
LIMIT = 1_000_000_000


def crc32c_table():
    table = []
    for value in range(256):
        for _ in range(8):
            value = (value >> 1) ^ (0x82F63B78 if value & 1 else 0)
        table.append(value)
    return table


CRC_TABLE = crc32c_table()


def checksums(path):
    md5, sha256, crc, size = hashlib.md5(), hashlib.sha256(), 0xFFFFFFFF, 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            md5.update(chunk)
            sha256.update(chunk)
            for value in chunk:
                crc = CRC_TABLE[(crc ^ value) & 0xFF] ^ (crc >> 8)
    return {"size": size, "md5Hash": base64.b64encode(md5.digest()).decode(),
            "sha256": sha256.hexdigest(),
            "crc32c": base64.b64encode((crc ^ 0xFFFFFFFF).to_bytes(4, "big")).decode()}


def matches(actual, source):
    return (actual["size"] == int(source["size"])
            and (not source.get("md5Hash") or actual["md5Hash"] == source["md5Hash"])
            and (not source.get("crc32c") or actual["crc32c"] == source["crc32c"]))


def stage(operation, access_token):
    identity = "\0".join(operation[key] for key in ["source_bucket", "source_object", "source_generation"])
    name = hashlib.sha256(identity.encode()).hexdigest() + ".payload"
    destination = PAYLOADS / name
    result = {**operation, "local_path": str(destination.relative_to(ROOT))}
    temporary = None
    try:
        if destination.exists():
            actual = checksums(destination)
            if not matches(actual, operation["source_metadata"]):
                raise RuntimeError("Existing payload does not match pinned source; refusing overwrite")
            return {**result, "status": "verified_existing", "local_checksums": actual}
        url = ("https://storage.googleapis.com/download/storage/v1/b/"
               + urllib.parse.quote(operation["source_bucket"], safe="") + "/o/"
               + urllib.parse.quote(operation["source_object"], safe="") + "?"
               + urllib.parse.urlencode({"alt": "media", "generation": operation["source_generation"]}))
        request = urllib.request.Request(url, headers={"Authorization": "Bearer " + access_token})
        with urllib.request.urlopen(request, timeout=60) as response:
            with tempfile.NamedTemporaryFile(dir=PAYLOADS, prefix=".stage-", delete=False) as output:
                temporary = Path(output.name)
                shutil.copyfileobj(response, output, length=1024 * 1024)
        actual = checksums(temporary)
        if not matches(actual, operation["source_metadata"]):
            raise RuntimeError("Downloaded payload size or checksum differs from pinned source")
        if destination.exists():
            raise RuntimeError("Destination appeared during staging; refusing overwrite")
        os.rename(temporary, destination)  # Windows rename refuses replacing an existing file.
        temporary = None
        return {**result, "status": "downloaded_verified", "local_checksums": actual}
    except urllib.error.HTTPError as error:
        return {**result, "status": "failed", "http_code": error.code,
                "error": error.read().decode()[:600]}
    except Exception as error:
        return {**result, "status": "failed", "error_type": type(error).__name__, "error": str(error)[:600]}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    plan = json.loads((OUT / "gcs-plan.json").read_text(encoding="utf-8"))
    operations = plan["copy_operations"]
    total = sum(int(op["source_metadata"]["size"]) for op in operations)
    if total > LIMIT:
        raise SystemExit("Staging exceeds the authorized 1 GB automatic threshold")
    PAYLOADS.mkdir(exist_ok=True)
    cli = shutil.which("gcloud.cmd") or shutil.which("gcloud")
    access_token = subprocess.run([cli, "auth", "print-access-token", "--account=" + SOURCE_ACCOUNT],
                                  text=True, capture_output=True, check=True).stdout.strip()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda op: stage(op, access_token), operations))
    successful = [r for r in results if r["status"] in {"downloaded_verified", "verified_existing"}]
    summary = {"source_project": plan["direction"]["source"], "target_project": plan["direction"]["target"],
               "mode": "read-only local staging; target cloud import remains pending",
               "expected_objects": len(operations), "expected_bytes": total,
               "verified_objects": len(successful),
               "verified_bytes": sum(r["local_checksums"]["size"] for r in successful),
               "failed_objects": len(results) - len(successful),
               "cloud_target_writes": 0, "source_deletes": 0,
               "baseline_identical_objects_not_downloaded": 1351}
    (OUT / "gcs-stage-manifest.json").write_text(json.dumps({"summary": summary, "objects": results},
                                                         ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "gcs-stage-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return 1 if summary["failed_objects"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
