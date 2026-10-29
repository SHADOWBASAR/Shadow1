import sys
sys.path.insert(0, r"C:\Users\User\Desktop\Shadow1\.venv\Lib\site-packages")
import urllib.request
import json

oauth_creds = json.load(open(r"C:\Users\User\.gemini\oauth_creds.json"))
token = oauth_creds["access_token"]

# Test Vertex AI multimodal generateContent with GCS PDF URI
test_models = [
    ("europe-west3", "gemini-1.5-pro"),
    ("europe-west3", "gemini-1.5-flash"),
    ("europe-west3", "gemini-2.5-pro"),
    ("europe-west3", "gemini-2.5-flash"),
    ("us-central1", "gemini-1.5-pro"),
    ("us-central1", "gemini-2.5-flash")
]

payload = {
    "contents": [
        {
            "role": "user",
            "parts": [
                {
                    "fileData": {
                        "mimeType": "application/pdf",
                        "fileUri": "gs://shadow-511912-asi-arch-artifacts/architecture_pdfs/doc_01.pdf"
                    }
                },
                {
                    "text": "Summarize the architectural tables, core formulas, and key frameworks in this document in 2 concise sentences."
                }
            ]
        }
    ],
    "generationConfig": {
        "maxOutputTokens": 300,
        "temperature": 0.2
    }
}
body_bytes = json.dumps(payload).encode("utf-8")

for loc, model in test_models:
    url = f"https://{loc}-aiplatform.googleapis.com/v1/projects/shadow-511912/locations/{loc}/publishers/google/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=body_bytes,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            candidate = data.get("candidates", [{}])[0]
            text = candidate.get("content", {}).get("parts", [{}])[0].get("text", "")
            print(f"[SUCCESS] Vertex AI ({loc}/{model}) responded:")
            print(text.strip())
            break
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        print(f"[{loc}/{model}] HTTP {e.code}: {err[:150]}")
    except Exception as e:
        print(f"[{loc}/{model}] Error: {e}")
