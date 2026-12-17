# Foundry `hungry-agent-3n1mdx30fn` integration readback — 2026-12-17

**Scope:** Owner-provided Microsoft Foundry Python sample for endpoint `https://ersinb-8655-resource.services.ai.azure.com/api/projects/ersinb-8655`. This report records exact read-only discovery and bounded smoke outcomes; it does not alter OpenClaw/Gateway, Azure credentials, agent definition, MCP, knowledge store, VM, or production code. No SHADOW payloads/secrets were sent to the agent.

## Local source and SDK

- SHADOW Desktop HEAD on `feat/movy-01-06-integration`: `95fb36428a517a4719eb1255582b81a797c24d55`; checkout has unrelated dirty files preserved.
- `config/foundry-targets.json` is a **2026-11-27 snapshot for a different Foundry project** (`shadow1-resource/.../shadow1`); it does not declare this newly supplied agent. It was not changed.
- `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe`: Python 3.12.15, `azure-ai-projects 2.6.1`, `azure-identity 1.26.0`, `openai 3.36.0`; packages already installed, no pip action. System Python 3.13 lacks Azure SDK.
- Microsoft Foundry skill dependency precheck `check-and-setup-dependencies.ps1` returned exit0: azd and microsoft.foundry extension ready. Skill `foundry-agent/invoke/invoke.md` read; prompt agents invoke through Responses API, hosted-agent sessions are separate.
- `az account show` exit0: authenticated account present; account metadata was not written into repo. This is not agent API authorization by itself.

## Actual remote discovery and failures

1. `AIProjectClient(endpoint=<owner endpoint>, DefaultAzureCredential(exclude_interactive_browser_credential=True), allow_preview=True).agents.get(agent_name="hungry-agent-3n1mdx30fn")` returned live metadata: agent id/name `hungry-agent-3n1mdx30fn`, latest **version `3`**, `kind=prompt`, `status=active`, model `model-router-1`. Tools declared: `web_search`, `code_interpreter`, MCP `kb-shadow-plan-pilot-k-tkjw4`, and `file_search`. Tool declaration is not proof those tools currently execute or can access SHADOW VMs.
2. First attempt used owner's sample `project_client.beta.agents.create_session(...)`. Installed SDK raised `AttributeError: 'BetaAgentsOperations' object has no attribute 'create_session'` **before any session creation**. Do not copy the sample verbatim into production.
3. Installed SDK exposes `project_client.agents.create_session(...)`, but remote API returned HTTP 400 `bad_request`: **"Sessions are only supported for hosted agents. Agent ... version '3' is of kind 'prompt'. Invoke this agent through the Responses API instead."** No session was created. A read-only `agents.list_sessions(agent_name=...)` returned `[]`.
4. One harmless direct Responses smoke (`input='Antworte nur mit: SHADOW-FOUNDRY-SMOKE-OK'`, `store=False`, `max_output_tokens=50`, no session ID, no SHADOW content) reached the agent endpoint but returned HTTP 400 `tool_user_error` with request id `e035221c7a8c7646d381fdfa517e3716`. There was **no successful response**, no agent task result, no knowledge retrieval or VM effect. Do not bypass by changing agent tool approvals or credentials.

## Correct integration contract, pending unblock

- Treat this target as a **Prompt Agent**. Use a bounded Responses request through `project_client.get_openai_client(agent_name=...)`, with no `agent_session_id` and no `VersionRefIndicator` session; version metadata is read before invocation. A future implementation should accept an explicit allowlisted endpoint and agent name at call time, not silently replace `config/foundry-targets.json` or change OpenClaw models.
- Before any SHADOW knowledge payload is sent, the owner/Foundry operator must resolve the `tool_user_error` using the request id above and verify the agent's existing MCP/File-Search connection and permissions through official Foundry diagnostics. Scope input to an approved, non-sensitive minimal question and cite returned source/version. Do not auto-ingest secrets, corpora, exploit artifacts, or session data.
- A successful agent response would be **knowledge assistance only**; it would not validate native Movy, Rust, graph counts, readers, a VM deployment, or E2/E3.
- The separate Azure VM bug discovered in `scripts/movy_dual_solver_sync_orchestrator.py` and `external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs` must be fixed under its own file/VM writers. Foundry availability cannot substitute for the missing `contract/function/function_call/move_struct/contract_functions` data or an accepted Writer→Reader→UCB receipt.

**Result:** Foundry agent exists/version3, but invocation **BLOCKED by HTTP 400 tool_user_error**. No production integration or commit. `E2=0`, `E3=0`, `full_loop_accepted=false` unchanged.
