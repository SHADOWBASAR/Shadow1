import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
import urllib.request
import json

oauth_creds = json.load(open(r"C:\Users\User\.gemini\oauth_creds.json"))
token = oauth_creds["access_token"]

url = "https://discoveryengine.googleapis.com/v1/projects/303598591671/locations/global/collections/default_collection/dataStores/shadow-sui-knowledge-store/branches/0/documents:import"

payload = {
    "gcsSource": {
        "inputUris": [
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_01.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_02.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_03.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_04.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_05.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_06.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_07.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_08.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_09.pdf",
            "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_10.pdf"
        ]
    },
    "reconciliationMode": "INCREMENTAL"
}

req = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Goog-User-Project": "shadow-511912"
    }
)
try:
    with urllib.request.urlopen(req, timeout=15) as resp:
        print("Discovery Engine Import Started:", resp.read().decode("utf-8"))
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read().decode("utf-8"))
except Exception as e:
    print("Error:", e)
