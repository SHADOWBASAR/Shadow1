import os
import json
import urllib.request
import urllib.parse
import urllib.error

API_KEY = os.environ.get("GEMINI_API_KEY", "REDACTED_GEMINI_API_KEY")
OAUTH_PATH = r"C:\Users\User\.gemini\oauth_creds.json"
PROJECT_ID = "shadow-511912"

CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "681255809395-oo8ft2oprdrnp9e3aqf6av3hmdib135j.apps.googleusercontent.com")
CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "GOCSPX-REDACTED_CLIENT_SECRET")
REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "REDACTED_REFRESH_TOKEN")

print("=" * 80)
print("[TEST 1] List Available Models for GEMINI_API_KEY")
print("=" * 80)

list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={API_KEY}"
available_models = []
try:
    with urllib.request.urlopen(list_url, timeout=15) as r:
        data = json.loads(r.read().decode('utf-8'))
        for m in data.get('models', []):
            methods = m.get('supportedGenerationMethods', [])
            if 'generateContent' in methods:
                available_models.append(m['name'])
        print(f"Found {len(available_models)} models supporting generateContent:")
        for m in available_models[:10]:
            print(f"  - {m}")
except Exception as e:
    print(f"Error listing models: {e}")

print("\n" + "=" * 80)
print("[TEST 1b] Call generateContent with GEMINI_API_KEY")
print("=" * 80)

# Try models: user specifically requested gemini-2.5-pro or latest
test_models = ["models/gemini-2.5-pro", "models/gemini-3.1-pro-preview", "models/gemini-3.8-flash"] + available_models[:3]
prompt_payload = {
    "contents": [{
        "parts": [{"text": "You are Gemini assisting Shadow ASI-Arch. Confirm in 1 sentence that GEMINI_API_KEY is live and active."}]
    }]
}
body_bytes = json.dumps(prompt_payload).encode("utf-8")

for m_name in test_models:
    clean_name = m_name.replace("models/", "")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{clean_name}:generateContent?key={API_KEY}"
    req = urllib.request.Request(url, data=body_bytes, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            res_data = json.loads(resp.read().decode("utf-8"))
            answer = res_data["candidates"][0]["content"]["parts"][0]["text"]
            print(f"\n[SUCCESS] Model '{clean_name}' responded:\n{answer.strip()}")
            break
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        print(f"Model '{clean_name}' returned HTTP {e.code}: {err[:150]}")
    except Exception as e:
        print(f"Model '{clean_name}' error: {e}")

print("\n" + "=" * 80)
print("[TEST 2] Refresh OAuth Token for silaeren2018@protonmail.com")
print("=" * 80)

token_req_data = {
    'client_id': CLIENT_ID,
    'client_secret': CLIENT_SECRET,
    'refresh_token': REFRESH_TOKEN,
    'grant_type': 'refresh_token'
}
token_req = urllib.request.Request(
    'https://oauth2.googleapis.com/token',
    data=urllib.parse.urlencode(token_req_data).encode('utf-8'),
    headers={'Content-Type': 'application/x-www-form-urlencoded'}
)
with urllib.request.urlopen(token_req) as resp:
    token_resp = json.loads(resp.read().decode('utf-8'))

access_token = token_resp['access_token']
print(f"Successfully refreshed access token: {access_token[:20]}...")

# Update oauth_creds.json with full fields
oauth_creds = {
    "access_token": access_token,
    "client_id": CLIENT_ID,
    "client_secret": CLIENT_SECRET,
    "refresh_token": REFRESH_TOKEN,
    "token_type": "Bearer",
    "scope": token_resp.get("scope", "")
}
with open(OAUTH_PATH, "w", encoding="utf-8") as f:
    json.dump(oauth_creds, f, indent=2)

print("\n" + "=" * 80)
print("[TEST 3] Calling cloudcode-pa.googleapis.com")
print("=" * 80)

load_url = "https://cloudcode-pa.googleapis.com/v1internal:loadCodeAssist"
load_payload = json.dumps({
    "cloudaicompanionProject": PROJECT_ID,
    "metadata": {
        "ideType": "VSCODE",
        "platform": "PLATFORM_UNSPECIFIED",
        "pluginType": "GEMINI",
        "duetProject": PROJECT_ID
    }
}).encode("utf-8")

load_req = urllib.request.Request(
    load_url,
    data=load_payload,
    headers={
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
)
try:
    with urllib.request.urlopen(load_req, timeout=15) as resp:
        load_data = json.loads(resp.read().decode("utf-8"))
        print(f"[SUCCESS] loadCodeAssist responded: currentTier = {load_data.get('currentTier')}")
except Exception as e:
    print(f"[ERROR] loadCodeAssist: {e}")

candidate_cloudcode_calls = [
    (
        "https://cloudcode-pa.googleapis.com/v1internal:generateContent",
        {
            "cloudaicompanionProject": PROJECT_ID,
            "contents": [{"parts": [{"text": "State in one sentence that Cloud Code Assist is active."}]}],
            "metadata": {
                "ideType": "VSCODE",
                "platform": "PLATFORM_UNSPECIFIED",
                "pluginType": "GEMINI",
                "duetProject": PROJECT_ID
            }
        }
    ),
    (
        "https://cloudcode-pa.googleapis.com/v1internal:generateContent",
        {
            "project": f"projects/{PROJECT_ID}",
            "prompt": "State in one sentence that Cloud Code Assist is active.",
            "metadata": {
                "ideType": "VSCODE",
                "platform": "PLATFORM_UNSPECIFIED",
                "pluginType": "GEMINI",
                "duetProject": PROJECT_ID
            }
        }
    ),
    (
        f"https://cloudcode-pa.googleapis.com/v1internal/projects/{PROJECT_ID}:generateContent",
        {
            "contents": [{"parts": [{"text": "State in one sentence that Cloud Code Assist is active."}]}],
            "metadata": {
                "ideType": "VSCODE",
                "platform": "PLATFORM_UNSPECIFIED",
                "pluginType": "GEMINI",
                "duetProject": PROJECT_ID
            }
        }
    ),
    (
        f"https://cloudaicompanion.googleapis.com/v1/projects/{PROJECT_ID}:completeCode",
        {
            "query": "function verify_invariant() {"
        }
    )
]

for url, payload in candidate_cloudcode_calls:
    print(f"\nTesting endpoint: {url}")
    p_bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=p_bytes,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            print(f"[SUCCESS HTTP {resp.status}]:")
            print(json.dumps(data, indent=2)[:500])
            break
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        print(f"HTTP {e.code}: {err[:300]}")
    except Exception as e:
        print(f"Error: {e}")
