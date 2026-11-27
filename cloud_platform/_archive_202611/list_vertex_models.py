import urllib.request
import json

oauth_creds = json.load(open(r"C:\Users\User\.gemini\oauth_creds.json"))
at = oauth_creds["access_token"]

for loc in ["europe-west3", "europe-west1", "europe-west4", "us-central1"]:
    url = f"https://{loc}-aiplatform.googleapis.com/v1/publishers/google/models"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {at}"})
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "").split("/")[-1] for m in data.get("publisherModels", [])]
            gemini_models = [m for m in models if "gemini" in m or "embedding" in m]
            print(f"Location {loc} models ({len(models)} total, {len(gemini_models)} gemini/embedding):")
            print("  ", gemini_models[:15])
    except Exception as e:
        print(f"Failed {loc}: {e}")
