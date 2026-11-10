"""ASI-Arch swarm orchestrator (defensive research only).

Runs bounded, read-only research roles against the Shadow knowledge layer (AI Search,
Cosmos) using Foundry deployments. Each role emits a *candidate* artifact to
`scratch/swarm_out/` — nothing is promoted. Promotion stays human and must pass the
Gate A -> B(>=93.46%) -> D -> C chain. No exploit generation, no live targets, no secrets.

Auth: Azure CLI credential (Entra ID). No keys in source or logs.
Config: `scripts/swarm_roles.json` (model, source, prompt per role).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests
from azure.cosmos import CosmosClient
from azure.identity import AzureCliCredential

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scratch" / "swarm_out"
ROLES = json.loads((ROOT / "scripts" / "swarm_roles.json").read_text(encoding="utf-8"))

FOUNDRY = "https://shadow1-resource.openai.azure.com"
SEARCH = "https://shadow-memory-search.search.windows.net"
COSMOS = "https://shadow-memory-cosmos.documents.azure.com:443/"
API = "2025-04-01-preview"

cred = AzureCliCredential()


def _tok(scope: str) -> str:
    return cred.get_token(scope).token


def retrieve(source: str, query: str, top: int = 4) -> list[str]:
    """Read-only retrieval from the allowed knowledge sources."""
    if source == "ai_search":
        r = requests.post(
            f"{SEARCH}/indexes/shadow-plan/docs/search?api-version=2024-07-01",
            headers={"Authorization": f"Bearer {_tok('https://search.azure.com/.default')}"},
            json={"search": query[:500], "top": top, "select": "title,content"},
            timeout=30,
        )
        r.raise_for_status()
        return [f"# {d['title']}\n{d['content'][:1500]}" for d in r.json()["value"]]
    if source == "cosmos_decisions":
        c = CosmosClient(COSMOS, credential=cred).get_database_client("agent-memory").get_container_client("decisions")
        items = c.query_items("SELECT TOP 5 * FROM c ORDER BY c._ts DESC", partition_key="shadow")
        return [json.dumps({k: v for k, v in i.items() if not k.startswith("_")})[:1500] for i in items]
    return []


def ask(model: str, system: str, user: str, max_tokens: int = 3000) -> str:
    r = requests.post(
        f"{FOUNDRY}/openai/deployments/{model}/chat/completions?api-version={API}",
        headers={"Authorization": f"Bearer {_tok('https://cognitiveservices.azure.com/.default')}"},
        json={
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_completion_tokens": max_tokens,
        },
        timeout=180,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def run_role(role_id: str) -> dict:
    role = ROLES[role_id]
    context = "\n\n".join(retrieve(role["source"], role["query"]))
    system = (
        "Du bist ein defensiver Sui-Move-Forschungs-Subagent. Nutze nur den gegebenen Kontext. "
        "Kein Exploit-Code, keine Transaktionen. Antworte als JSON passend zum Output-Schema. "
        "Markiere Unsicherheiten und fehlende Evidenz explizit."
    )
    user = f"ROLLE: {role['title']}\nOUTPUT-SCHEMA: {role['output_schema']}\n\nKONTEXT:\n{context}"
    answer = ask(role["model"], system, user)
    artifact = {
        "role": role_id,
        "model": role["model"],
        "source": role["source"],
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "candidate",
        "gate": "A-pending",
        "output": answer,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{role_id}.json").write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
    return artifact


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    targets = sys.argv[1:] or list(ROLES)
    for role_id in targets:
        art = run_role(role_id)
        print(json.dumps({"role": role_id, "model": art["model"], "chars": len(art["output"])}))
    print(f"candidates in {OUT.relative_to(ROOT)} (not promoted; gates A->B->D->C required)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
