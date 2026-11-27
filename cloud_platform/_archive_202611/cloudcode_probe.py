import json
import urllib.request
import urllib.error

with open(r"C:\Users\User\.gemini\oauth_creds.json", "r") as f:
    token = json.load(f)["access_token"]

url = "https://cloudcode-pa.googleapis.com/v1internal:generateContent"
req = urllib.request.Request(
    url,
    data=b"{}",
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
)
try:
    with urllib.request.urlopen(req) as resp:
        print(f"Status: {resp.status}, Body: {resp.read().decode('utf-8')}")
except urllib.error.HTTPError as e:
    print(f"Status: {e.code}, Body: {e.read().decode('utf-8')}")
