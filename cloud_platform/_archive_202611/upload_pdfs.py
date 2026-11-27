import os
import sys
import re
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
sys.stdout.reconfigure(encoding="utf-8")

from google.cloud import storage

BUCKET_NAME = "shadow-511912-asi-arch-artifacts"
SRC_DIR = r"C:\Users\User\Desktop\Shadow1\ARCHITWEKTURIDEEN"

client = storage.Client(project="shadow-511912")
bucket = client.bucket(BUCKET_NAME)

pdf_files = [f for f in os.listdir(SRC_DIR) if f.endswith(".pdf")]
pdf_files.sort()

print(f"Found {len(pdf_files)} PDF files in {SRC_DIR}:")
uploaded = []
for idx, fname in enumerate(pdf_files, 1):
    local_path = os.path.join(SRC_DIR, fname)
    clean_target = f"architecture_pdfs/doc_{idx:02d}.pdf"
    blob = bucket.blob(clean_target)
    blob.upload_from_filename(local_path, content_type="application/pdf")
    gcs_uri = f"gs://{BUCKET_NAME}/{clean_target}"
    uploaded.append({"idx": idx, "original_name": fname.encode("ascii", "replace").decode("ascii"), "gcs_uri": gcs_uri, "size_bytes": os.path.getsize(local_path)})
    print(f"  [+] Uploaded doc_{idx:02d}.pdf -> {gcs_uri} ({os.path.getsize(local_path)} bytes)")

print(f"\nAll {len(uploaded)} PDFs successfully uploaded to GCS!")
