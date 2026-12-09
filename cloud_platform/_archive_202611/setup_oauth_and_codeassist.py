import urllib.request
import urllib.parse
import json
import time
import os
import sqlite3

CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "681255809395-oo8ft2oprdrnp9e3aqf6av3hmdib135j.apps.googleusercontent.com")
CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "GOCSPX-REDACTED_CLIENT_SECRET")
REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "REDACTED_REFRESH_TOKEN")
EMAIL = os.environ.get("GOOGLE_ACCOUNT_EMAIL", "silaeren2018@protonmail.com")

# 1. Refresh OAuth Token
token_req_data = {
    'client_id': CLIENT_ID,
    'client_secret': CLIENT_SECRET,
    'refresh_token': REFRESH_TOKEN,
    'grant_type': 'refresh_token'
}
req = urllib.request.Request(
    'https://oauth2.googleapis.com/token',
    data=urllib.parse.urlencode(token_req_data).encode('utf-8'),
    headers={'Content-Type': 'application/x-www-form-urlencoded'}
)

with urllib.request.urlopen(req) as resp:
    token_resp = json.loads(resp.read().decode('utf-8'))

access_token = token_resp['access_token']
id_token = token_resp.get('id_token', '')
expires_in = token_resp.get('expires_in', 3600)
expiry_date = int((time.time() + expires_in) * 1000)

oauth_creds_path = r"C:\Users\User\.gemini\oauth_creds.json"
new_oauth_creds = {
    "access_token": access_token,
    "scope": token_resp.get("scope", "https://www.googleapis.com/auth/cloud-platform https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/userinfo.profile openid"),
    "token_type": "Bearer",
    "id_token": id_token,
    "expiry_date": expiry_date,
    "refresh_token": REFRESH_TOKEN
}
with open(oauth_creds_path, "w", encoding="utf-8") as f:
    json.dump(new_oauth_creds, f, indent=2)
print(f"Updated {oauth_creds_path}")

# 2. Update gcloud application_default_credentials.json
adc_path = r"C:\Users\User\AppData\Roaming\gcloud\application_default_credentials.json"
adc_data = {
    "client_id": CLIENT_ID,
    "client_secret": CLIENT_SECRET,
    "refresh_token": REFRESH_TOKEN,
    "type": "authorized_user"
}
with open(adc_path, "w", encoding="utf-8") as f:
    json.dump(adc_data, f, indent=2)
print(f"Updated {adc_path}")

# 3. Update SQLite credentials.db
db_path = r"C:\Users\User\AppData\Roaming\gcloud\credentials.db"
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [r[0] for r in cur.fetchall()]
    if "credentials" in tables:
        cred_blob = json.dumps({
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "refresh_token": REFRESH_TOKEN,
            "type": "authorized_user",
            "token_uri": "https://oauth2.googleapis.com/token"
        })
        cur.execute("INSERT OR REPLACE INTO credentials (account_id, value) VALUES (?, ?)", (EMAIL, cred_blob))
        conn.commit()
        print(f"Updated {EMAIL} in credentials.db")
    conn.close()

# 4. Check loadCodeAssist across all 11 projects
projects = [
    "shadow-511912",
    "manifest-emblem-511722-p8",
    "project-2e44ace6-ebfc-4c4e-bdf",
    "project-cc2bf62b-ad49-40c5-a2c",
    "project-83fb99e1-2f8f-40ba-888",
    "project-5e3f501c-9030-4ef2-bd5",
    "project-c04049b8-60ff-4cb1-8c4",
    "project-d4922e70-c7de-4486-840",
    "project-da4cd88a-b3bf-44ef-844",
    "project-b1db26e2-b174-4ec7-847",
    "project-76757694-70df-4dc2-a23"
]

print("\n--- Testing loadCodeAssist across projects ---")
tier_info = {}
for p in projects:
    url = "https://cloudcode-pa.googleapis.com/v1internal:loadCodeAssist"
    payload = json.dumps({
        "cloudaicompanionProject": p,
        "metadata": {
            "ideType": "VSCODE",
            "platform": "PLATFORM_UNSPECIFIED",
            "pluginType": "GEMINI",
            "duetProject": p
        }
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
    )
    try:
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            print(f"\n==========================================")
            print(f"Project {p} SUCCESS:")
            print(json.dumps(body, indent=2))
            tier_info[p] = body
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode('utf-8')
        print(f"Project {p} HTTPError {e.code}: {err_msg}")
    except Exception as e:
        print(f"Project {p} Exception: {e}")

print("\n--- Summary of Project Tiers ---")
for p, res in tier_info.items():
    cur_tier = res.get("currentTier", {})
    paid_tier = res.get("paidTier", {})
    allowed = res.get("allowedTiers", [])
    print(f"Project: {p} | currentTier: {cur_tier.get('id')} / {cur_tier.get('name')} | paidTier: {paid_tier.get('id')} / {paid_tier.get('name')}")

# If onboardUser needed
for p, res in tier_info.items():
    allowed_tiers = res.get("allowedTiers", [])
    current_tier = res.get("currentTier", {})
    if not current_tier.get("id") and allowed_tiers:
        print(f"\nAttempting onboardUser on project {p}...")
        tier_to_onboard = allowed_tiers[0]
        t_id = tier_to_onboard.get("id") if isinstance(tier_to_onboard, dict) else str(tier_to_onboard)
        onboard_url = "https://cloudcode-pa.googleapis.com/v1internal:onboardUser"
        onboard_payload = json.dumps({
            "cloudaicompanionProject": p,
            "tier": t_id,
            "metadata": {
                "ideType": "VSCODE",
                "platform": "PLATFORM_UNSPECIFIED",
                "pluginType": "GEMINI",
                "duetProject": p
            }
        }).encode("utf-8")
        onboard_req = urllib.request.Request(
            onboard_url,
            data=onboard_payload,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            }
        )
        try:
            with urllib.request.urlopen(onboard_req) as resp:
                print(f"onboardUser {p} SUCCESS: {resp.read().decode('utf-8')}")
        except Exception as e:
            print(f"onboardUser {p} error: {e}")

# 6. Create .env files
target_proj = "shadow-511912"
env_content = f"""GOOGLE_CLOUD_PROJECT={target_proj}
GCLOUD_PROJECT={target_proj}
GOOGLE_CLOUD_QUOTA_PROJECT={target_proj}
GEMINI_FOLDER_TRUST=true
GEMINI_YOLO_MODE=true
"""
for env_path in [r"C:\Users\User\.gemini\.env", r"C:\Users\User\Desktop\Shadow1\.env"]:
    with open(env_path, "w", encoding="utf-8") as f:
        f.write(env_content)
    print(f"Wrote {env_path}")

# 7. Check/update settings.json
settings_path = r"C:\Users\User\.gemini\settings.json"
settings_data = {}
if os.path.exists(settings_path):
    try:
        with open(settings_path, "r", encoding="utf-8") as f:
            settings_data = json.load(f)
    except Exception:
        settings_data = {}
settings_data["folderTrust"] = True
if "telemetry" not in settings_data or not isinstance(settings_data["telemetry"], dict):
    settings_data["telemetry"] = {}
settings_data["telemetry"]["enabled"] = True
with open(settings_path, "w", encoding="utf-8") as f:
    json.dump(settings_data, f, indent=2)
print(f"Updated {settings_path}")
