from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from hosted_toolbox import hosted_toolbox


PACKAGE = Path(__file__).resolve().parent
SCRIPT = (PACKAGE / "deploy-foundry-stack.sh").read_text()
PROGRAM = compile(SCRIPT.split("<<'PY'\n", 1)[1].rsplit("\nPY\n", 1)[0], str(PACKAGE), "exec")
SUBSCRIPTION = "00000000-1111-2222-3333-444444444444"
PROFILES = ("dev", "staging", "prod-ro")


def profile_environment(profile):
    prefix = f"FOUNDRY_{profile.upper().replace('-', '_')}"
    project_name = f"shadow-{profile}"
    manifest = (PACKAGE / f"toolbox.{profile}.yaml").read_text()
    env = {}
    for key in re.findall(r"\$\{([A-Z0-9_]+)\}", manifest):
        if key.endswith("_CONNECTION_ID"):
            env[key] = key.removeprefix(prefix + "_").removesuffix("_CONNECTION_ID").lower()
        elif key.endswith("_IQ_SEARCH_ENDPOINT"):
            env[key] = "https://shadow-test.search.windows.net"
        elif key.endswith("_MCP_URL"):
            env[key] = f"https://{key.removeprefix(prefix + '_').split('_')[0].lower()}.example.test/mcp"
        else:
            env[key] = "https://remote.example.test"
    env.update({
        f"{prefix}_PROJECT_ENDPOINT": f"https://test.services.ai.azure.com/api/projects/{project_name}",
        f"{prefix}_SUBSCRIPTION_ID": SUBSCRIPTION,
        f"{prefix}_PROJECT_RESOURCE_ID": (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-test"
            f"/providers/Microsoft.CognitiveServices/accounts/test/projects/{project_name}"
        ),
        f"{prefix}_COSMOS_MCP_AUDIENCE": "api://cosmos-mcp-test",
        "COSMOS_ENDPOINT": "https://shadow-test.documents.azure.com",
        "COSMOS_DATABASE": "enterprise_memory",
        "COSMOS_CONTAINER": "shadow_shared_memory",
    })
    return env


def run_toolbox(profile, mode, env, package=PACKAGE, register=False):
    output = StringIO()
    diagnostics = StringIO()
    # Windows TLS initialization needs the OS location, not ambient credentials.
    isolated_env = {key: value for key, value in os.environ.items()
                    if key.upper() in {"SYSTEMROOT", "WINDIR"}}
    isolated_env.update(env)
    with (
        patch.dict("os.environ", isolated_env, clear=True),
        patch.object(sys, "argv", ["python", str(package), profile, mode, str(register).lower()]),
        redirect_stdout(output),
        redirect_stderr(diagnostics),
    ):
        result = 0
        try:
            exec(PROGRAM, {})
        except SystemExit as error:
            result = error.code
    return result, output.getvalue(), diagnostics.getvalue()


class FoundryBindingTest(unittest.TestCase):
    def test_isolation_preserves_os_location_but_not_ambient_credentials(self):
        program = compile(
            "import os\n"
            "assert os.environ['SystemRoot'] == 'test-os-root'\n"
            "assert os.environ['WINDIR'] == 'test-windir'\n"
            "assert 'FOUNDRY_API_KEY' not in os.environ\n"
            "assert os.environ['EXPLICIT_TEST_VALUE'] == 'allowed'\n",
            '<environment-isolation>', 'exec')
        with (
            patch.dict(os.environ, {'SystemRoot': 'test-os-root',
                                    'WINDIR': 'test-windir',
                                    'FOUNDRY_API_KEY': 'ambient-secret'}, clear=True),
            patch.object(sys.modules[__name__], 'PROGRAM', program),
        ):
            status, _, _ = run_toolbox('staging', '--apply', {'EXPLICIT_TEST_VALUE': 'allowed'})
        self.assertEqual(status, 0)

    def test_dry_runs_are_offline_and_do_not_echo_environment(self):
        for profile in PROFILES:
            with self.subTest(profile=profile), patch("subprocess.check_output") as az:
                status, output, _ = run_toolbox(profile, "--dry-run", {"COSMOS_ENDPOINT": "secret-sentinel"})
                self.assertEqual(status, 0)
                self.assertIn(f"Dry run | {profile}", output)
                self.assertNotIn("secret-sentinel", output)
                az.assert_not_called()

    def test_renders_and_registration_plans(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                env = profile_environment(profile)
                status, output, _ = run_toolbox(profile, "--render", env)
                self.assertEqual(status, 0)
                tools = json.loads(output)["tools"]
                self.assertEqual(tools[0], {"type": "toolbox_search"})
                self.assertNotIn("defer_loading", output)
                self.assertNotIn("${", output)
                mcp = {tool["server_label"]: tool for tool in tools if tool["type"] == "mcp"}
                self.assertEqual(len(mcp), 8)
                for label in ("foundry_iq_wiki", "foundry_iq_adrs", "foundry_iq_mermaid_specs"):
                    self.assertIn(f"/knowledgebases/{label}/mcp", mcp[label]["server_url"])
                    self.assertEqual(mcp[label]["allowed_tools"], ["knowledge_base_retrieve"])
                self.assertEqual(mcp["kusto_adx"]["allowed_tools"], ["kusto_query"])
                self.assertEqual(mcp["elastic-code-index"]["allowed_tools"], ["shadow_code_search"])
                self.assertEqual(sum(tool["type"] == "a2a" for tool in tools), int(profile != "prod-ro"))
                native = {tool["type"] for tool in tools if tool["type"] in {"code_interpreter", "web_search"}}
                self.assertEqual(native, set() if profile == "prod-ro" else {"code_interpreter", "web_search"})
                self.assertTrue(all(tool["allowed_tools"] for tool in mcp.values()))
                if profile == "prod-ro":
                    self.assertTrue(all(tool["require_approval"] == "always" for tool in mcp.values()))

                status, output, _ = run_toolbox(profile, "--registration-plan", env)
                self.assertEqual(status, 0)
                plan = json.loads(output)
                self.assertEqual(len(plan["connections"]), 8 + int(profile != "prod-ro"))
                cosmos = plan["connections"][0]["registration_template_argv"]
                self.assertEqual(cosmos[-4:], ["--auth-type", "project-managed-identity", "--audience",
                                               "api://cosmos-mcp-test"])

    def test_missing_bad_or_duplicate_inputs_are_rejected(self):
        env = profile_environment("prod-ro")
        key = "FOUNDRY_PROD_RO_GITHUB_MCP_URL"
        original_url = env.pop(key)
        status, _, _ = run_toolbox("prod-ro", "--render", env)
        self.assertIn(key, status)
        env[key] = "https://a@b.example.test/mcp"
        status, _, _ = run_toolbox("prod-ro", "--render", env)
        self.assertIn("no credentials", status)
        env[key] = original_url
        env["FOUNDRY_PROD_RO_GITHUB_CONNECTION_ID"] = env["FOUNDRY_PROD_RO_COSMOS_CONNECTION_ID"].upper()
        status, _, _ = run_toolbox("prod-ro", "--render", env)
        self.assertIn("distinct project connection", status)

    def test_readback_verifies_targets_project_and_identity_without_cloud_writes(self):
        env = profile_environment("prod-ro")
        _, output, _ = run_toolbox("prod-ro", "--registration-plan", env)
        connections = {entry["name"]: entry for entry in json.loads(output)["connections"]}
        mismatch = None

        def fake_az(argv, **kwargs):
            self.assertEqual(argv[1:4], ["rest", "--method", "get"])
            connection_id = argv[5].split("?", 1)[0].removeprefix("https://management.azure.com")
            entry = connections[connection_id.rsplit("/", 1)[1]]
            auth = "ProjectManagedIdentity" if entry["auth"] and entry["tool"] != mismatch else "CustomKeys"
            return json.dumps({"id": connection_id, "target": entry["target"], "category": entry["category"],
                               "auth": auth, "audience": entry["audience"]})

        with patch("shutil.which", return_value="az"), patch("subprocess.check_output", side_effect=fake_az) as az:
            status, stdout, stderr = run_toolbox("prod-ro", "--readback", env)
            self.assertEqual(status, 0)
            self.assertEqual(stdout, "")
            self.assertIn("Verified 8 existing project connections", stderr)
            self.assertEqual(az.call_count, 8)
            mismatch = "cosmos_memory"
            status, _, _ = run_toolbox("prod-ro", "--apply", env)
            self.assertIn("identity mismatches", status)
            env["COSMOS_CONTAINER"] = "project_container"
            status, _, _ = run_toolbox("prod-ro", "--readback", env)
            self.assertIn("existing shared NoSQL store", status)
            self.assertEqual(az.call_count, 9)


    def test_apply_reuses_identical_version_after_project_readback(self):
        env = profile_environment("staging")
        _, output, _ = run_toolbox("staging", "--registration-plan", env)
        rows = {entry["name"]: entry for entry in json.loads(output)["connections"]}
        _, output, _ = run_toolbox("staging", "--render", env)
        manifest = json.loads(output)

        def fake_az(argv, **kwargs):
            if argv[1:3] == ["account", "get-access-token"]:
                return "mock-token"
            self.assertEqual(argv[1:4], ["rest", "--method", "get"])
            connection_id = argv[5].split("?", 1)[0].removeprefix("https://management.azure.com")
            entry = rows[connection_id.rsplit("/", 1)[1]]
            return json.dumps({"id": connection_id, "target": entry["target"], "category": entry["category"],
                               "auth": "ProjectManagedIdentity", "audience": entry["audience"]})

        def fake_request(request, timeout):
            self.assertEqual(request.method, "GET")
            self.assertTrue(request.full_url.endswith("/versions?api-version=v1"))
            return BytesIO(json.dumps({"data": [{"version": "7", **manifest}]}).encode())

        with (
            patch("shutil.which", return_value="az"),
            patch("subprocess.check_output", side_effect=fake_az),
            patch("urllib.request.OpenerDirector.open", side_effect=fake_request) as rest,
        ):
            status, stdout, stderr = run_toolbox("staging", "--apply", env)
            self.assertEqual(status, 0)
            self.assertTrue(stdout.endswith("/versions/7/mcp?api-version=v1\n"))
            self.assertIn("Reused foundry-toolbox-staging version 7", stderr)
            self.assertNotIn("mock-token", stdout + stderr)
            rest.assert_called_once()


    def test_registration_creates_only_missing_identity_connections(self):
        env = profile_environment("staging")
        _, output, _ = run_toolbox("staging", "--registration-plan", env)
        rows = {entry["name"]: entry for entry in json.loads(output)["connections"]}
        _, output, _ = run_toolbox("staging", "--render", env)
        manifest = json.loads(output)
        arm = env["FOUNDRY_STAGING_PROJECT_RESOURCE_ID"]
        existing = rows.keys() - {"cosmos", "iq_wiki"}
        created = []

        def fake_cli(argv, **kwargs):
            if argv[0] == "azd":
                name = argv[4]
                entry = rows[name]
                self.assertEqual(argv[1:4], ["ai", "connection", "create"])
                self.assertEqual(argv[5:],
                                 ["--project-endpoint", env["FOUNDRY_STAGING_PROJECT_ENDPOINT"],
                                  "--kind", "remote-tool", "--target", entry["target"],
                                  "--auth-type", "project-managed-identity", "--audience",
                                  entry["audience"], "--no-prompt"])
                self.assertNotIn(name, existing)
                existing.add(name)
                created.append(name)
                return ""
            if argv[1:3] == ["account", "get-access-token"]:
                return "mock-token"
            self.assertEqual(argv[1:4], ["rest", "--method", "get"])
            connection_id = argv[5].split("?", 1)[0].removeprefix("https://management.azure.com")
            if connection_id == f"{arm}/connections":
                return json.dumps({"ids": [f"{arm}/connections/{name}" for name in existing], "next": None})
            name = connection_id.rsplit("/", 1)[1]
            self.assertIn(name, existing)
            entry = rows[name]
            return json.dumps({"id": connection_id, "target": entry["target"], "category": entry["category"],
                               "auth": "ProjectManagedIdentity", "audience": entry["audience"]})

        def fake_toolbox(request, timeout):
            self.assertEqual(request.method, "GET")
            return BytesIO(json.dumps({"data": [{"version": "7", **manifest}]}).encode())

        with (
            patch("shutil.which", side_effect=lambda command: command),
            patch("subprocess.check_output", side_effect=fake_cli),
            patch("urllib.request.OpenerDirector.open", side_effect=fake_toolbox) as api,
        ):
            status, _, _ = run_toolbox("staging", "--apply", env, register=True)
            self.assertEqual(status, 0)
            self.assertEqual(created, ["cosmos", "iq_wiki"])
            status, _, _ = run_toolbox("staging", "--apply", env, register=True)
            self.assertEqual(status, 0)
            self.assertEqual(created, ["cosmos", "iq_wiki"])

            existing.remove("github")
            existing.remove("cosmos")
            status, _, _ = run_toolbox("staging", "--apply", env, register=True)
            self.assertIn("Existing connection required for github", status)
            self.assertEqual(created, ["cosmos", "iq_wiki"])
            self.assertEqual(api.call_count, 2)

    def test_hosted_toolbox_requires_matching_profile_project_and_pinned_version(self):
        project = "https://test.services.ai.azure.com/api/projects/shadow-prod-ro"
        endpoint = project + "/toolboxes/foundry-toolbox-prod-ro/versions/7/mcp?api-version=v1"
        env = {
            "SHADOW_FOUNDRY_PROFILE": "prod-ro",
            "FOUNDRY_PROJECT_ENDPOINT": project,
            "TOOLBOX_ENDPOINT": endpoint,
        }
        framework = ModuleType("agent_framework")
        foundry = ModuleType("agent_framework.foundry")
        foundry.FoundryToolbox = Mock()
        credential = object()

        with patch.dict(sys.modules, {"agent_framework": framework, "agent_framework.foundry": foundry}):
            with patch.dict("os.environ", env, clear=True):
                self.assertIs(hosted_toolbox(credential), foundry.FoundryToolbox.return_value)
                foundry.FoundryToolbox.assert_called_once_with(credential, url=endpoint)
            for bad in (endpoint.replace("prod-ro/versions", "dev/versions"),
                        endpoint.replace("versions/7/", ""),
                        endpoint.replace("https://test.", "https://other.")):
                with patch.dict("os.environ", env | {"TOOLBOX_ENDPOINT": bad}, clear=True):
                    with self.assertRaisesRegex(ValueError, "must pin"):
                        hosted_toolbox(credential)
            foundry.FoundryToolbox.assert_called_once()


if __name__ == "__main__":
    unittest.main()
