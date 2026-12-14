#!/usr/bin/env bash
set -euo pipefail

profile=dev
mode=--dry-run
while (( $# )); do
    case "$1" in
        dev|staging|prod|prod-ro) profile="$1" ;;
        --dry-run|--render|--apply) mode="$1" ;;
        -h|--help)
            printf 'Usage: %s [dev|staging|prod] [--dry-run|--render|--apply]\n' "$0"
            exit 0 ;;
        *) printf 'Unsupported argument: %s\n' "$1" >&2; exit 2 ;;
    esac
    shift
done
if [[ "$profile" == prod ]]; then
    profile=prod-ro
fi

package_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON:-python3}" - "$package_dir" "$profile" "$mode" <<'PY'
import json
import os
from pathlib import Path
import re
import sys
from subprocess import CalledProcessError, check_output
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

package_dir, profile, mode = sys.argv[1:]
manifest = Path(package_dir, f"toolbox.{profile}.yaml")
template = manifest.read_text(encoding="utf-8")
payload = json.loads(template)
tools = payload["tools"]
names = [tool.get("name", tool.get("server_label", tool["type"])) for tool in tools]
if len(names) != len(set(names)) or sum(t["type"] == "toolbox_search" for t in tools) != 1:
    sys.exit("Tool names must be distinct and Tool Search must be enabled once.")
if profile == "prod-ro":
    tool_types = {t["type"] for t in tools}
    if tool_types != {"toolbox_search", "azure_ai_search", "mcp"}:
        sys.exit("Production only permits Tool Search, Foundry IQ and reviewed Elastic search.")
    for tool in tools:
        if tool["type"] == "mcp" and (
            tool.get("allowed_tools") != ["shadow_code_search"]
            or tool.get("require_approval") != "always"
        ):
            sys.exit("Production requires the exact Elastic read-only allowlist and approval.")

suffix = profile.upper().replace("-", "_")
project_env = f"FOUNDRY_{suffix}_PROJECT_ENDPOINT"
subscription_env = f"FOUNDRY_{suffix}_SUBSCRIPTION_ID"
toolbox = f"foundry-toolbox-{profile}"
variables = set(re.findall(r"\$\{([A-Z0-9_]+)\}", template))
if mode in {"--render", "--apply"}:
    required = variables | ({project_env, subscription_env} if mode == "--apply" else set())
    missing = sorted(name for name in required if not os.environ.get(name, "").strip())
    if missing:
        sys.exit("Missing environment variables: " + ", ".join(missing))
    for name in sorted(variables):
        if name.endswith(("_KIBANA_URL", "_A2A_ORIGIN")):
            value = os.environ[name]
            url = urlsplit(value)
            if (
                url.scheme != "https" or not url.hostname or url.username
                or url.password or url.query or url.fragment or value.endswith("/")
            ):
                sys.exit(f"{name} must be an HTTPS base without credentials or trailing slash.")
    template = re.sub(r"\$\{([A-Z0-9_]+)\}", lambda match: json.dumps(os.environ[match[1]])[1:-1], template)
    payload = json.loads(template)

if mode == "--render":
    print(json.dumps(payload, indent=2))
    sys.exit(0)

if mode == "--apply":
    project = os.environ[project_env]
    subscription = os.environ[subscription_env]
    if not re.fullmatch(r"https://[a-zA-Z0-9-]+\.(?:services\.)?ai\.azure\.com/api/projects/[a-zA-Z0-9_-]+", project):
        sys.exit(f"{project_env} must be a public Azure Foundry project HTTPS endpoint.")
    if not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", subscription):
        sys.exit(f"{subscription_env} must be the Azure subscription UUID.")

    try:
        from shutil import which
        cli = which("az")
        if not cli:
            sys.exit("Azure CLI (az) is required for --apply.")
        token = check_output(
            [cli, "account", "get-access-token", "--subscription", subscription,
             "--scope", "https://ai.azure.com/.default", "--query", "accessToken",
             "--output", "tsv", "--only-show-errors"], text=True
        ).strip()
    except CalledProcessError:
        sys.exit("Azure CLI could not obtain a Foundry access token.")
    if not token:
        sys.exit("Azure CLI did not return a Foundry access token.")

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = build_opener(NoRedirect())
    versions_root = f"{project}/toolboxes/{toolbox}/versions"
    versions_url = versions_root + "?api-version=v1"

    def request(method, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        with opener.open(Request(url, data=data, headers=headers, method=method), timeout=30) as reply:
            return json.load(reply)

    def equivalent(actual, expected):
        if isinstance(expected, dict):
            return isinstance(actual, dict) and all(
                key in actual and equivalent(actual[key], value) for key, value in expected.items()
            )
        if isinstance(expected, list):
            return isinstance(actual, list) and len(actual) == len(expected) and all(
                equivalent(a, e) for a, e in zip(actual, expected)
            )
        return actual == expected

    def version_url(version):
        if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", version):
            sys.exit("Azure returned an invalid toolbox version identifier.")
        return f"{versions_root}/{quote(version, safe='')}?api-version=v1"

    try:
        next_url = versions_url
        visited = set()
        while next_url:
            if next_url in visited or next_url.split("?", 1)[0] != versions_root:
                sys.exit("Azure returned an unexpected toolbox continuation URL.")
            visited.add(next_url)
            try:
                page = request("GET", next_url)
            except HTTPError as error:
                if error.code == 404 and next_url == versions_url:
                    break
                raise
            entries = page.get("value", page.get("data"))
            if not isinstance(entries, list):
                sys.exit("Azure returned an unrecognized toolbox version list.")
            for entry in entries:
                version = entry.get("version")
                existing = entry if "tools" in entry and "description" in entry else request("GET", version_url(version))
                if equivalent(existing, payload):
                    print(f"Reused {toolbox} version {version}")
                    print(version_url(version).replace("?api-version", "/mcp?api-version"))
                    sys.exit(0)
            continuation = page.get("nextLink") or page.get("next_link")
            next_url = urljoin(next_url, continuation) if continuation else None
        created = request("POST", versions_url, payload)
        version = created.get("version")
        readback = request("GET", version_url(version))
        if not equivalent(readback, payload):
            sys.exit("Toolbox version was created but failed definition readback.")
        print(f"Created and verified {toolbox} version {version}")
        print(version_url(version).replace("?api-version", "/mcp?api-version"))
    except HTTPError as error:
        sys.exit(f"Foundry toolbox API returned HTTP {error.code}. Reconcile before retrying.")
    except (URLError, TimeoutError, ValueError):
        sys.exit("Foundry toolbox API did not return a usable response. Reconcile before retrying.")
    sys.exit(0)

project = "${" + project_env + "}"
print(f"Dry run | {profile} | {manifest.name}")
print("Payload variables:", ", ".join(sorted(variables)))
print("Project and existing connections (operator readback in the matching azd environment):")
print(f'  az rest --method get --url "{project}/toolboxes/{toolbox}/versions?api-version=v1" --resource https://ai.azure.com')
print("  azd ai connection list --kind cognitive-search --output json")
print("  azd ai connection list --kind remote-tool --output json")
if profile != "prod-ro":
    print("  azd ai connection list --kind remote-a2a --output json")
print("Shared Cosmos memory is separate from toolbox deployment; use the existing NoSQL container only.")
print("  Local presence check: python scripts/cosmos_memory_mcp.py health")
print("  Required names: COSMOS_ENDPOINT, COSMOS_DATABASE, COSMOS_CONTAINER; expected partition: /agent_env.")
print(f"Version API target after approval: POST {project}/toolboxes/{toolbox}/versions?api-version=v1")
print("Azure commands and version publication were not executed.")
PY
