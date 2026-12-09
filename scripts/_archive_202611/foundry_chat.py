"""Call a Foundry chat deployment with Entra auth and print the message content.

Usage: foundry_chat.py <deployment> <system_file> <user_file> [max_tokens]
Auth: Azure CLI credential; no keys in source. Endpoint is the Shadow Foundry account.
"""
import sys

import requests
from azure.identity import AzureCliCredential

ENDPOINT = "https://shadow1-resource.openai.azure.com"
API = "2025-04-01-preview"


def main() -> int:
    deployment, sys_file, user_file = sys.argv[1], sys.argv[2], sys.argv[3]
    max_tokens = int(sys.argv[4]) if len(sys.argv) > 4 else 3000
    token = AzureCliCredential().get_token("https://cognitiveservices.azure.com/.default").token
    body = {
        "messages": [
            {"role": "system", "content": open(sys_file, encoding="utf-8").read()},
            {"role": "user", "content": open(user_file, encoding="utf-8").read()},
        ],
        "max_completion_tokens": max_tokens,
    }
    r = requests.post(
        f"{ENDPOINT}/openai/deployments/{deployment}/chat/completions?api-version={API}",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=body,
        timeout=180,
    )
    r.raise_for_status()
    data = r.json()
    sys.stdout.reconfigure(encoding="utf-8")
    print(data["choices"][0]["message"]["content"])
    print(f"\n<<usage {data['usage']['prompt_tokens']}+{data['usage']['completion_tokens']}>>", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
