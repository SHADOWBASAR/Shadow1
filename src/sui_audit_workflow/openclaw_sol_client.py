"""OpenClaw Client for Project SHADOW (model-router & GPT-6.2-Astra Primary Profiles).

Provides structured access to OpenClaw Gateway (:18790) and Azure Foundry models:
- Primary Active Profiles in OpenClaw:
  - `shadow-foundry` -> `shadow-foundry/model-router` (`model-router`)
  - `shadow-foundry-astra` -> `shadow-foundry/gpt-6.2-astra` (`gpt62astra/gpt-6.2-astra`, `gpt-6.2-astra`, `gpt-6-astra`)
- Secondary / Specialist Profile:
  - `shadow-foundry-sol` -> `shadow-foundry/gpt-6.1-sol` (`gpt-6.1-sol`)
- Note: Gemini models are NOT active in OpenClaw.

Supported interfaces:
- Probing ports 18790 (Active Gateway), 18789 (Legacy Port), 18766 (Foundry Bridge)
- Sanctioned JSON-RPC 2.0 stdio caller to C:\\Users\\User\\.codex\\cloud-tools\\setup\\Start-OpenClawMcp.ps1
  - codex_run_agent with profile="shadow-foundry" for shadow-foundry/model-router
  - codex_run_agent with profile="shadow-foundry-astra" for shadow-foundry/gpt-6.2-astra
  - codex_run_agent with profile="shadow-foundry-sol" for gpt-6.1-sol
  - openclaw_run_agent with timeout_seconds >= 120
- HTTP fallback to local gateway (127.0.0.1:18790/v1/chat/completions) or Azure Foundry endpoint
  when OPENCLAW_GATEWAY_TOKEN or SHADOW_FOUNDRY_KEY environment variables are populated.
- Zero-Mock & Security compliance: Never logs secrets, never reads .dpapi files directly,
  returns explicit typed statuses (Offline, ToolUnavailable, SkippedNoCredentials).
"""

from __future__ import annotations

import json
import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("openclaw_sol_client")

OPENCLAW_ACTIVE_PORT = 18790
OPENCLAW_LEGACY_PORT = 18789
OPENCLAW_BRIDGE_PORT = 18766

PROFILE_SHADOW_FOUNDRY = "shadow-foundry"  # shadow-foundry/model-router
PROFILE_SHADOW_FOUNDRY_ASTRA = "shadow-foundry-astra"  # shadow-foundry/gpt-6.2-astra
PROFILE_SHADOW_FOUNDRY_SOL = "shadow-foundry-sol"  # shadow-foundry/gpt-6.1-sol

MODEL_ROUTER_ID = "shadow-foundry/model-router"
MODEL_GPT62_ASTRA_ID = "shadow-foundry/gpt-6.2-astra"
MODEL_GPT62_ASTRA_PROVIDER_ALIAS = "gpt62astra/gpt-6.2-astra"
MODEL_GPT61_SOL_ID = "shadow-foundry/gpt-6.1-sol"

PRIMARY_ACTIVE_OPENCLAW_PROFILES: Dict[str, Dict[str, Any]] = {
    PROFILE_SHADOW_FOUNDRY: {
        "profile": PROFILE_SHADOW_FOUNDRY,
        "model": "model-router",
        "openclaw_model_id": MODEL_ROUTER_ID,
        "aliases": [
            "shadow-foundry",
            "model-router",
            "shadow-foundry/model-router",
        ],
        "primary": True,
    },
    PROFILE_SHADOW_FOUNDRY_ASTRA: {
        "profile": PROFILE_SHADOW_FOUNDRY_ASTRA,
        "model": "gpt-6.2-astra",
        "openclaw_model_id": MODEL_GPT62_ASTRA_ID,
        "aliases": [
            "shadow-foundry-astra",
            "gpt-6.2-astra",
            "shadow-foundry/gpt-6.2-astra",
            "gpt62astra/gpt-6.2-astra",
            "gpt-6-astra",
        ],
        "primary": True,
    },
    PROFILE_SHADOW_FOUNDRY_SOL: {
        "profile": PROFILE_SHADOW_FOUNDRY_SOL,
        "model": "gpt-6.1-sol",
        "openclaw_model_id": MODEL_GPT61_SOL_ID,
        "aliases": [
            "shadow-foundry-sol",
            "gpt-6.1-sol",
            "shadow-foundry/gpt-6.1-sol",
        ],
        "primary": False,
    },
}

ACTIVE_OPENCLAW_MODELS: List[str] = [
    MODEL_ROUTER_ID,
    MODEL_GPT62_ASTRA_ID,
    MODEL_GPT62_ASTRA_PROVIDER_ALIAS,
    "model-router",
    "gpt-6.2-astra",
    "gpt-6-astra",
    "gpt-6.1-sol",
    MODEL_GPT61_SOL_ID,
]

MCP_SCRIPT_PATH = Path(r"C:\Users\User\.codex\cloud-tools\setup\Start-OpenClawMcp.ps1")
DEFAULT_WORKSPACE = Path(__file__).resolve().parent.parent.parent


def resolve_openclaw_profile(profile_or_model: Optional[str] = None) -> Dict[str, Any]:
    """Resolve a profile or model identifier into canonical OpenClaw profile + model metadata.

    Defaults to the primary `shadow-foundry` (`shadow-foundry/model-router`) profile.
    """
    raw = str(profile_or_model or PROFILE_SHADOW_FOUNDRY).strip().lower()
    for prof_key, meta in PRIMARY_ACTIVE_OPENCLAW_PROFILES.items():
        if raw == prof_key.lower() or raw in [a.lower() for a in meta["aliases"]]:
            return dict(meta)
    if "astra" in raw or "6.2" in raw:
        return dict(PRIMARY_ACTIVE_OPENCLAW_PROFILES[PROFILE_SHADOW_FOUNDRY_ASTRA])
    if "router" in raw:
        return dict(PRIMARY_ACTIVE_OPENCLAW_PROFILES[PROFILE_SHADOW_FOUNDRY])
    if "sol" in raw or "6.1" in raw:
        return dict(PRIMARY_ACTIVE_OPENCLAW_PROFILES[PROFILE_SHADOW_FOUNDRY_SOL])
    return dict(PRIMARY_ACTIVE_OPENCLAW_PROFILES[PROFILE_SHADOW_FOUNDRY])


def is_active_openclaw_model(model_or_profile: str) -> bool:
    """Return True only for active Foundry/OpenClaw models (`model-router`, `gpt-6.2-astra`, `gpt-6.1-sol`).
    Gemini models are NOT active in OpenClaw.
    """
    clean = str(model_or_profile or "").strip().lower()
    if not clean or "gemini" in clean:
        return False
    if clean in [m.lower() for m in ACTIVE_OPENCLAW_MODELS]:
        return True
    for meta in PRIMARY_ACTIVE_OPENCLAW_PROFILES.values():
        if clean in [a.lower() for a in meta["aliases"]]:
            return True
    return False


class OpenClawSolClient:
    """Client for OpenClaw Gateway (:18790) with primary support for `model-router` and `gpt-6.2-astra`."""

    PRIMARY_PROFILES = (PROFILE_SHADOW_FOUNDRY, PROFILE_SHADOW_FOUNDRY_ASTRA)
    ACTIVE_MODELS = tuple(ACTIVE_OPENCLAW_MODELS)

    def __init__(
        self,
        mcp_script_path: Optional[Path] = None,
        workspace_dir: Optional[Path] = None,
        default_agent: str = "shadow-framework-engineer",
        default_profile: str = PROFILE_SHADOW_FOUNDRY,
    ) -> None:
        self.mcp_script_path = mcp_script_path or MCP_SCRIPT_PATH
        self.workspace_dir = workspace_dir or DEFAULT_WORKSPACE
        self.default_agent = default_agent
        resolved = resolve_openclaw_profile(default_profile)
        self.default_profile = str(resolved["profile"])
        self.default_model = str(resolved["openclaw_model_id"])

    @staticmethod
    def resolve_profile(profile_or_model: Optional[str] = None) -> Dict[str, Any]:
        """Resolve profile or model alias to canonical OpenClaw profile metadata."""
        return resolve_openclaw_profile(profile_or_model)

    @staticmethod
    def is_model_active(model_or_profile: str) -> bool:
        """Check whether a model/profile is active in OpenClaw (Geminis are not active)."""
        return is_active_openclaw_model(model_or_profile)

    def probe_ports(self, timeout: float = 0.5) -> Dict[int, bool]:
        """Probe local OpenClaw ports to check gateway and bridge availability."""
        results: Dict[int, bool] = {}
        for port in (OPENCLAW_ACTIVE_PORT, OPENCLAW_LEGACY_PORT, OPENCLAW_BRIDGE_PORT):
            results[port] = self._check_socket("127.0.0.1", port, timeout=timeout)
        return results

    @staticmethod
    def _check_socket(host: str, port: int, timeout: float = 0.5) -> bool:
        """Check if TCP port is open locally."""
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except (socket.timeout, ConnectionRefusedError, OSError):
            return False

    def is_gateway_alive(self) -> bool:
        """Return True if active port 18790 or bridge 18766 is accepting TCP connections."""
        ports = self.probe_ports(timeout=0.3)
        return ports.get(OPENCLAW_ACTIVE_PORT, False) or ports.get(OPENCLAW_BRIDGE_PORT, False)

    def execute_mcp_jsonrpc_call(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Execute a sanctioned JSON-RPC 2.0 tool call via Start-OpenClawMcp.ps1 stdio."""
        if not self.mcp_script_path.exists():
            return {
                "status": "ToolUnavailable",
                "error": f"MCP launcher script not found at {self.mcp_script_path}",
                "result": None,
            }

        init_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "shadow-openclaw-sol-client", "version": "1.0.0"},
            },
        }
        tool_request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments,
            },
        }

        payload = f"{json.dumps(init_request)}\n{json.dumps(tool_request)}\n"

        cmd = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(self.mcp_script_path),
        ]

        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            stdout_data, stderr_data = proc.communicate(
                input=payload,
                timeout=timeout_seconds + 15,
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            return {
                "status": "Timeout",
                "error": f"MCP execution timed out after {timeout_seconds}s",
                "result": None,
            }
        except Exception as e:
            return {
                "status": "ExecutionError",
                "error": str(e),
                "result": None,
            }

        parsed_responses: List[Dict[str, Any]] = []
        for line in stdout_data.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
                parsed_responses.append(parsed)
            except json.JSONDecodeError:
                continue

        tool_resp = next((r for r in parsed_responses if r.get("id") == 2), None)
        if not tool_resp:
            err_msg = stderr_data.strip() or "No JSON-RPC response with id 2 received."
            return {
                "status": "Failed",
                "error": err_msg,
                "raw_stdout": stdout_data[:2000],
                "result": None,
            }

        if "error" in tool_resp:
            return {
                "status": "RpcError",
                "error": tool_resp["error"],
                "result": None,
            }

        content = tool_resp.get("result", {}).get("content", [])
        text_out = ""
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_out += item.get("text", "")

        return {
            "status": "SUCCESS",
            "error": None,
            "raw_text": text_out,
            "result": tool_resp.get("result"),
        }

    def run_codex_agent(
        self,
        task: str,
        agent: Optional[str] = None,
        profile: Optional[str] = None,
        workspace: Optional[str] = None,
        allow_write: bool = False,
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Delegate formal verification or Move analysis task to Codex CLI via OpenClaw/Foundry profiles
        (`shadow-foundry` -> `shadow-foundry/model-router`, `shadow-foundry-astra` -> `shadow-foundry/gpt-6.2-astra`,
        or `shadow-foundry-sol` -> `shadow-foundry/gpt-6.1-sol`).
        """
        target_agent = agent or self.default_agent
        target_workspace = str(Path(workspace or self.workspace_dir).resolve())
        resolved_meta = resolve_openclaw_profile(profile or self.default_profile)
        canonical_profile = str(resolved_meta["profile"])

        args = {
            "agent": target_agent,
            "task": task,
            "workspace": target_workspace,
            "profile": canonical_profile,
            "allow_write": allow_write,
            "timeout_seconds": max(timeout_seconds, 30),
        }

        mcp_res = self.execute_mcp_jsonrpc_call(
            tool_name="codex_run_agent",
            arguments=args,
            timeout_seconds=timeout_seconds,
        )

        if mcp_res["status"] != "SUCCESS":
            mcp_res["profile"] = canonical_profile
            mcp_res["model"] = resolved_meta["model"]
            mcp_res["openclaw_model_id"] = resolved_meta["openclaw_model_id"]
            return mcp_res

        raw_text = mcp_res.get("raw_text", "")
        parsed_result = {}
        if raw_text:
            try:
                parsed_result = json.loads(raw_text)
            except json.JSONDecodeError:
                parsed_result = {"reply": raw_text}

        return {
            "status": "SUCCESS",
            "backend": "codex_cli_stdio",
            "profile": canonical_profile,
            "model": resolved_meta["model"],
            "openclaw_model_id": resolved_meta["openclaw_model_id"],
            "agent": target_agent,
            "reply": parsed_result.get("reply", raw_text),
            "usage": parsed_result.get("usage"),
            "thread_id": parsed_result.get("thread_id"),
            "exit_code": parsed_result.get("exit_code", 0),
        }

    def run_openclaw_agent(
        self,
        task: str,
        agent: Optional[str] = None,
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Delegate task to local OpenClaw gateway agent."""
        target_agent = agent or self.default_agent
        args = {
            "agent": target_agent,
            "task": task,
            "timeout_seconds": max(timeout_seconds, 30),
        }
        mcp_res = self.execute_mcp_jsonrpc_call(
            tool_name="openclaw_run_agent",
            arguments=args,
            timeout_seconds=timeout_seconds,
        )
        if mcp_res["status"] != "SUCCESS":
            return mcp_res

        raw_text = mcp_res.get("raw_text", "")
        parsed_result = {}
        if raw_text:
            try:
                parsed_result = json.loads(raw_text)
            except json.JSONDecodeError:
                parsed_result = {"reply": raw_text}

        return {
            "status": "SUCCESS",
            "backend": "openclaw_gateway_stdio",
            "agent": target_agent,
            "reply": parsed_result.get("reply", raw_text),
            "response_id": parsed_result.get("response_id"),
        }

    def query_openclaw_profile(
        self,
        prompt: str,
        profile_or_model: str = PROFILE_SHADOW_FOUNDRY,
        system_prompt: Optional[str] = None,
        max_tokens: int = 2048,
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Unified query method for any active OpenClaw/Foundry profile (`model-router`, `gpt-6.2-astra`, `gpt-6.1-sol`)."""
        resolved = resolve_openclaw_profile(profile_or_model)
        full_task = prompt
        if system_prompt:
            full_task = f"{system_prompt}\n\nTask:\n{prompt}"

        # 1. Try sanctioned MCP Codex execution
        codex_res = self.run_codex_agent(
            task=full_task,
            profile=resolved["profile"],
            timeout_seconds=timeout_seconds,
        )
        if codex_res.get("status") == "SUCCESS":
            return codex_res

        # 2. HTTP Fallback if environment variables exist
        http_fallback = self._try_http_fallback(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            timeout_seconds=timeout_seconds,
            model=resolved["openclaw_model_id"],
            profile=resolved["profile"],
        )
        if http_fallback.get("status") == "SUCCESS":
            return http_fallback

        return {
            "status": "ToolUnavailable",
            "profile": resolved["profile"],
            "model": resolved["model"],
            "openclaw_model_id": resolved["openclaw_model_id"],
            "error": f"Codex execution failed: {codex_res.get('error')}; HTTP fallback: {http_fallback.get('error')}",
            "reply": "",
        }

    def query_model_router(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 2048,
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Query the primary OpenClaw `model-router` profile (`shadow-foundry/model-router`)."""
        return self.query_openclaw_profile(
            prompt=prompt,
            profile_or_model=PROFILE_SHADOW_FOUNDRY,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            timeout_seconds=timeout_seconds,
        )

    def query_gpt62_astra(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 2048,
        timeout_seconds: int = 120,
    ) -> Dict[str, Any]:
        """Query the primary OpenClaw `gpt-6.2-astra` profile (`shadow-foundry/gpt-6.2-astra`)."""
        return self.query_openclaw_profile(
            prompt=prompt,
            profile_or_model=PROFILE_SHADOW_FOUNDRY_ASTRA,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            timeout_seconds=timeout_seconds,
        )

    def query_sol_gpt61(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 2048,
        timeout_seconds: int = 120,
        profile: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Query method supporting `shadow-foundry` (`model-router`), `shadow-foundry-astra` (`gpt-6.2-astra`),
        and `shadow-foundry-sol` (`gpt-6.1-sol`).
        """
        return self.query_openclaw_profile(
            prompt=prompt,
            profile_or_model=profile or PROFILE_SHADOW_FOUNDRY_SOL,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            timeout_seconds=timeout_seconds,
        )

    def query_gpt61_sol(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 2048,
        timeout_seconds: int = 120,
        timeout_sec: Optional[int] = None,
        profile: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Alias for query_sol_gpt61 supporting both timeout_sec and timeout_seconds."""
        eff_timeout = timeout_sec if timeout_sec is not None else timeout_seconds
        return self.query_sol_gpt61(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            timeout_seconds=eff_timeout,
            profile=profile,
        )

    def _try_http_fallback(
        self,
        prompt: str,
        system_prompt: Optional[str],
        max_tokens: int,
        timeout_seconds: int,
        model: str = MODEL_ROUTER_ID,
        profile: str = PROFILE_SHADOW_FOUNDRY,
    ) -> Dict[str, Any]:
        """Fallback via direct HTTP when tokens are set in environment variables."""
        token = os.environ.get("OPENCLAW_GATEWAY_TOKEN") or os.environ.get("SHADOW_FOUNDRY_KEY")
        if not token:
            return {
                "status": "SkippedNoCredentials",
                "profile": profile,
                "model": model,
                "error": "Neither OPENCLAW_GATEWAY_TOKEN nor SHADOW_FOUNDRY_KEY found in environment",
            }

        endpoint = "http://127.0.0.1:18790/v1/chat/completions"
        if not self._check_socket("127.0.0.1", OPENCLAW_ACTIVE_PORT, timeout=0.5):
            return {
                "status": "Offline",
                "profile": profile,
                "model": model,
                "error": f"OpenClaw port {OPENCLAW_ACTIVE_PORT} unreachable for HTTP fallback",
            }

        import urllib.request

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        body_bytes = json.dumps({
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
        }).encode("utf-8")

        req = urllib.request.Request(
            endpoint,
            data=body_bytes,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                reply = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                return {
                    "status": "SUCCESS",
                    "backend": "http_fallback",
                    "profile": profile,
                    "model": model,
                    "reply": reply,
                    "usage": data.get("usage"),
                }
        except Exception as e:
            return {
                "status": "Failed",
                "profile": profile,
                "model": model,
                "error": f"HTTP fallback request failed: {e}",
            }
