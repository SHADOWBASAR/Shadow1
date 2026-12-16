#!/usr/bin/env bash
set -euo pipefail

profile=dev
mode=--dry-run
register=false
while (( $# )); do
    case "$1" in
        dev|staging|prod|prod-ro) profile="$1" ;;
        --dry-run|--render|--readback|--registration-plan|--apply) mode="$1" ;;
        --register-missing-identity-connections) register=true ;;
        -h|--help)
            printf 'Usage: %s [dev|staging|prod-ro|prod] [--dry-run|--render|--readback|--registration-plan|--apply] [--register-missing-identity-connections]\n' "$0"
            exit 0 ;;
        *) printf 'Unsupported argument: %s\n' "$1" >&2; exit 2 ;;
    esac
    shift
done
if [[ "$profile" == prod ]]; then
    profile=prod-ro
fi

if [[ "$register" == true && "$mode" != --apply ]]; then
    printf '%s\n' '--register-missing-identity-connections requires --apply' >&2
    exit 2
fi

package_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON:-python3}" - "$package_dir" "$profile" "$mode" "$register" <<'PY'
import json
import os
from pathlib import Path
import re
import sys
from shutil import which
from subprocess import CalledProcessError, check_output, DEVNULL
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

package_dir, profile, mode, register = sys.argv[1:]
manifest = Path(package_dir, f"toolbox.{profile}.yaml")
template = manifest.read_text(encoding="utf-8")
payload = json.loads(template)
# Treat these names as an explicit policy, independent of manifest edits.
read_tools = {
    "cosmos_memory": ["cosmos_memory_health", "cosmos_list_memory", "cosmos_read_memory"],
    "foundry_iq_wiki": ["knowledge_base_retrieve"],
    "foundry_iq_adrs": ["knowledge_base_retrieve"],
    "foundry_iq_mermaid_specs": ["knowledge_base_retrieve"],
    "azure_devops": ["wit_work_item", "search_workitem", "repo_repository", "repo_file",
                     "pipelines_build", "pipelines_run", "wiki", "search_wiki"],
    "github": ["issue_read", "search_issues", "pull_request_read", "search_pull_requests",
               "actions_list", "actions_get", "search_code", "get_file_contents"],
    "kusto_adx": ["kusto_query"],
    "elastic-code-index": ["shadow_code_search"],
}
mcp_fields = {"type", "server_label", "server_description", "server_url",
              "project_connection_id", "allowed_tools", "require_approval", "defer_loading"}
a2a_fields = {"type", "name", "a2a_version", "project_connection_id", "base_url"}

native_tools = {
    "code_interpreter": {"type", "name", "description", "container", "defer_loading"},
    "web_search": {"type", "name", "description", "defer_loading"},
}

def validate_manifest():
    tools = payload["tools"]
    if tools.count({"type": "toolbox_search"}) != 1:
        sys.exit("Enable exactly one toolbox_search directive.")
    mcp = [tool for tool in tools if tool["type"] == "mcp"]
    a2a = [tool for tool in tools if tool["type"] == "a2a"]
    native = [tool for tool in tools if tool["type"] in native_tools]
    approval = "always" if profile == "prod-ro" else "never"
    if (
        len(tools) != 1 + len(mcp) + len(a2a) + len(native)
        or len(native) != (0 if profile == "prod-ro" else len(native_tools))
        or (native and {tool["type"] for tool in native} != native_tools.keys())
        or len(mcp) != len(read_tools)
        or {tool.get("server_label") for tool in mcp} != read_tools.keys()
        or len(a2a) != (0 if profile == "prod-ro" else 1)
    ):
        sys.exit("Unexpected tools for this profile.")
    for tool in mcp:
        if (
            set(tool) != mcp_fields
            or tool["allowed_tools"] != read_tools[tool["server_label"]]
            or tool["require_approval"] != approval
            or tool["defer_loading"] is not True
            or not tool["server_description"].strip()
        ):
            sys.exit(f"Invalid tool policy for {tool.get('server_label')}.")
    for tool in native:
        if (
            set(tool) != native_tools[tool["type"]]
            or tool["name"] != tool["type"]
            or tool["defer_loading"] is not True
            or not tool["description"].strip()
            or (tool["type"] == "code_interpreter" and tool["container"] != {"type": "auto"})
        ):
            sys.exit("Unexpected native toolbox definition.")
    for tool in a2a:
        if set(tool) != a2a_fields or tool["name"] != "openclaw_coordinator" or tool["a2a_version"] != "1.0":
            sys.exit("Unexpected A2A binding.")

validate_manifest()
suffix = profile.upper().replace("-", "_")
project_env = f"FOUNDRY_{suffix}_PROJECT_ENDPOINT"
subscription_env = f"FOUNDRY_{suffix}_SUBSCRIPTION_ID"
resource_env = f"FOUNDRY_{suffix}_PROJECT_RESOURCE_ID"
audience_env = f"FOUNDRY_{suffix}_COSMOS_MCP_AUDIENCE"
toolbox = f"foundry-toolbox-{profile}"
variables = set(re.findall(r"\$\{([A-Z0-9_]+)\}", template))
connection_vars = {project_env, subscription_env, resource_env, audience_env}
cloud_mode = mode in {"--readback", "--apply"}

def https(name, value, *, origin=False):
    try:
        url = urlsplit(value)
        valid = (
            url.scheme == "https" and url.hostname and not url.username
            and not url.password and not url.query and not url.fragment
            and not re.search(r"[\s\\?#]", value)
        )
        if valid and (not origin or not url.path):
            return
    except ValueError:
        pass
    sys.exit(f"{name} must be a public HTTPS URL with no credentials, query or fragment.")

if mode != "--dry-run":
    required = variables | (connection_vars if cloud_mode else set())
    missing = sorted(name for name in required if not os.environ.get(name, "").strip())
    if missing:
        sys.exit("Missing environment variables: " + ", ".join(missing))
    for name in sorted(variables):
        value = os.environ[name]
        if name.endswith(("_KIBANA_URL", "_A2A_ORIGIN", "_MCP_URL", "_IQ_SEARCH_ENDPOINT")):
            https(name, value, origin=name.endswith(("_A2A_ORIGIN", "_IQ_SEARCH_ENDPOINT")))
            if name.endswith("_KIBANA_URL") and value.endswith("/"):
                sys.exit(f"{name} must omit its trailing slash.")
        if name.endswith("_IQ_SEARCH_ENDPOINT") and not re.fullmatch(r"https://[a-z0-9-]+\.search\.windows\.net", value):
            sys.exit(f"{name} must be an Azure AI Search service endpoint.")
        if name.endswith("_CONNECTION_ID") and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,32}", value):
            sys.exit(f"{name} must be a Foundry project connection name.")
    if mode in {"--registration-plan", "--readback", "--apply"} and os.getenv(audience_env):
        if not re.fullmatch(
            r"(?:api://[A-Za-z0-9._/-]+|https://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._/-]*)?)",
            os.environ[audience_env],
        ):
            sys.exit(f"{audience_env} must be the Entra application ID URI of the existing Cosmos MCP.")
    template = re.sub(r"\$\{([A-Z0-9_]+)\}", lambda match: json.dumps(os.environ[match[1]])[1:-1], template)
    payload = json.loads(template)
    validate_manifest()

bindings = []
for tool in payload["tools"]:
    if tool["type"] == "mcp":
        label = tool["server_label"]
        bindings.append({
            "tool": label, "name": tool["project_connection_id"], "target": tool["server_url"],
            "kind": "remote-tool", "category": "RemoteTool",
            "auth": "project-managed-identity" if label == "cosmos_memory" or label.startswith("foundry_iq_") else None,
            "audience": (
                os.getenv(audience_env, "${" + audience_env + "}") if label == "cosmos_memory"
                else "https://search.azure.com/" if label.startswith("foundry_iq_") else None
            ),
        })
    elif tool["type"] == "a2a":
        bindings.append({
            "tool": tool["name"], "name": tool["project_connection_id"], "target": tool["base_url"],
            "kind": "remote-a2a", "category": "RemoteA2A", "auth": None, "audience": None,
        })
    # Toolbox search implements deferred discovery. defer_loading is a Responses API field.
    tool.pop("defer_loading", None)

if len({entry["name"].casefold() for entry in bindings}) != len(bindings):
    sys.exit("Each endpoint requires a distinct project connection.")

if mode == "--render":
    print(json.dumps(payload, indent=2))
    sys.exit(0)

if mode == "--registration-plan":
    for entry in bindings:
        args = ["azd", "ai", "connection", "create", entry["name"],
                "--kind", entry["kind"], "--target", entry["target"]]
        if entry["auth"]:
            args += ["--auth-type", entry["auth"], "--audience", entry["audience"]]
        else:
            args += ["--auth-type", "<approved-auth-type>"]
        entry["registration_template_argv"] = args
    project_selector = ["azd", "ai", "project", "set", "${" + project_env + "}"]
    print(json.dumps({"profile": profile, "project_selector_argv": project_selector,
                      "connections": bindings}, indent=2))
    sys.exit(0)

if cloud_mode:
    project = os.environ[project_env]
    project_match = re.fullmatch(
        r"https://([A-Za-z0-9-]+)\.services\.ai\.azure\.com/api/projects/([A-Za-z0-9_.-]+)", project
    )
    if not project_match:
        sys.exit(f"{project_env} must be a public Azure Foundry project HTTPS endpoint.")
    subscription = os.environ[subscription_env]
    if not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", subscription):
        sys.exit(f"{subscription_env} must be the Azure subscription UUID.")
    arm = os.environ[resource_env]
    arm_match = re.fullmatch(
        r"/subscriptions/([^/]+)/resourceGroups/[A-Za-z0-9_.()-]+"
        r"/providers/Microsoft\.CognitiveServices/accounts/([A-Za-z0-9-]+)/projects/([A-Za-z0-9_.-]+)",
        arm, flags=re.IGNORECASE,
    )
    expected = (subscription, *project_match.groups())
    if not arm_match or tuple(s.casefold() for s in arm_match.groups()) != tuple(s.casefold() for s in expected):
        sys.exit(f"{resource_env}, {project_env} and {subscription_env} must identify the same project.")

    if (
        os.getenv("COSMOS_DATABASE") != "enterprise_memory"
        or os.getenv("COSMOS_CONTAINER") != "shadow_shared_memory"
        or not re.fullmatch(r"https://[A-Za-z0-9-]+\.documents\.azure\.com/?", os.getenv("COSMOS_ENDPOINT", ""))
    ):
        sys.exit("Point COSMOS_ENDPOINT, COSMOS_DATABASE and COSMOS_CONTAINER to the existing shared NoSQL store.")

    cli = which("az")
    if not cli:
        sys.exit("Azure CLI (az) is required for cloud readback.")
    connections_url = f"https://management.azure.com{arm}/connections"
    arm_version = "2026-11-01"

    def arm_get(url, select):
        return json.loads(check_output(
            [cli, "rest", "--method", "get", "--url", url, "--subscription", subscription,
             "--query", select, "--output", "json", "--only-show-errors"], text=True, stderr=DEVNULL
        ))

    def verify_connection(entry):
        # Project connection resource GET excludes credentials; project id and target are compared.
        connection_id = f"{arm}/connections/{entry['name']}"
        url = f"{connections_url}/{entry['name']}?api-version={arm_version}"
        select = "{id:id,target:properties.target,category:properties.category,auth:properties.authType,audience:properties.audience}"
        try:
            actual = arm_get(url, select)
        except (CalledProcessError, ValueError):
            sys.exit(f"Connection readback failed for {entry['tool']} in {profile}.")
        if (
            not isinstance(actual, dict)
            or (actual.get("id") or "").casefold() != connection_id.casefold()
            or actual.get("target") != entry["target"]
            or actual.get("category") != entry["category"]
            or (entry["auth"] and (
                actual.get("auth") != "ProjectManagedIdentity" or actual.get("audience") != entry["audience"]
            ))
        ):
            sys.exit(f"Connection target, category or identity mismatches for {entry['tool']} in {profile}.")
    if register == "true":
        azd = which("azd")
        if not azd:
            sys.exit("Azure Developer CLI (azd) with microsoft.foundry is required for registration.")
        try:
            inventory = arm_get(
                f"{connections_url}?api-version={arm_version}", "{ids:value[].id,next:nextLink}"
            )
        except (CalledProcessError, ValueError):
            sys.exit("Could not verify the project connection inventory. No registration attempted.")
        if (
            not isinstance(inventory, dict) or inventory.get("next")
            or not isinstance(inventory.get("ids"), list)
            or not all(isinstance(item, str) for item in inventory["ids"])
        ):
            sys.exit("Complete project connection inventory required. No registration attempted.")
        existing_ids = {item.casefold() for item in inventory["ids"]}
        missing_bindings = []
        for entry in bindings:
            if f"{arm}/connections/{entry['name']}".casefold() in existing_ids:
                verify_connection(entry)
            elif entry["auth"] == "project-managed-identity":
                missing_bindings.append(entry)
            else:
                sys.exit(f"Existing connection required for {entry['tool']}. No registration attempted.")

        for entry in missing_bindings:
            # azd create is create-only without --force. Always reconcile the ARM result,
            # including a concurrent matching creation or a lost create response.
            try:
                check_output(
                    [azd, "ai", "connection", "create", entry["name"],
                     "--project-endpoint", project, "--kind", entry["kind"],
                     "--target", entry["target"], "--auth-type", entry["auth"],
                     "--audience", entry["audience"], "--no-prompt"],
                    text=True, stderr=DEVNULL,
                )
            except CalledProcessError:
                print(f"azd create did not report success for {entry['tool']}; checking ARM.", file=sys.stderr)
            verify_connection(entry)
    else:
        for entry in bindings:
            verify_connection(entry)
    print(f"Verified {len(bindings)} existing project connections | {profile} | {project}", file=sys.stderr)
    if mode == "--readback":
        sys.exit(0)

if mode == "--apply":
    try:
        token = check_output(
            [cli, "account", "get-access-token", "--subscription", subscription,
             "--scope", "https://ai.azure.com/.default", "--query", "accessToken",
             "--output", "tsv", "--only-show-errors"], text=True, stderr=DEVNULL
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
                    print(f"Reused {toolbox} version {version}", file=sys.stderr)
                    print(version_url(version).replace("?api-version", "/mcp?api-version"))
                    sys.exit(0)
            continuation = page.get("nextLink") or page.get("next_link")
            next_url = urljoin(next_url, continuation) if continuation else None
        created = request("POST", versions_url, payload)
        version = created.get("version")
        readback = request("GET", version_url(version))
        if not equivalent(readback, payload):
            sys.exit("Toolbox version was created but failed definition readback.")
        print(f"Created and verified {toolbox} version {version}", file=sys.stderr)
        print(version_url(version).replace("?api-version", "/mcp?api-version"))
    except HTTPError as error:
        sys.exit(f"Foundry toolbox API returned HTTP {error.code}. Reconcile before retrying.")
    except (URLError, TimeoutError, ValueError):
        sys.exit("Foundry toolbox API did not return a usable response. Reconcile before retrying.")
    sys.exit(0)

project = "${" + project_env + "}"
print(f"Dry run | {profile} | {manifest.name}")
print("Payload variables:", ", ".join(sorted(variables)))
print("Project binding inputs:", ", ".join(sorted(connection_vars)))
print("Read-only verification: use --readback to compare the existing connection targets and auth.")
print("Offline registration templates: use --registration-plan after supplying profile inputs.")
print(f'Version readback: az rest --method get --url "{project}/toolboxes/{toolbox}/versions?api-version=v1" --resource https://ai.azure.com')
print("Connection discovery (active azd project): azd ai connection list --kind remote-tool --output json")
if profile != "prod-ro":
    print("A2A discovery: azd ai connection list --kind remote-a2a --output json")
print("Existing Cosmos memory: enterprise_memory/shadow_shared_memory, partition /agent_env.")
print(f"Version API target after approval: POST {project}/toolboxes/{toolbox}/versions?api-version=v1")
print("Hosted Agent hand-off: set TOOLBOX_ENDPOINT to the verified, versioned MCP URL.")
PY
