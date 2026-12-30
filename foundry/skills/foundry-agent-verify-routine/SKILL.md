---
name: foundry-agent-verify-routine
description: Verify Microsoft Foundry agent connectivity, citations, production tool scope and A2A discovery.
---

1. Compare environment and pinned toolbox version with the agent configuration. Initialize each MCP session, send its initialized notification and enumerate tools.
2. Confirm `tool_search` and `call_tool` are returned. Retrieve one known wiki fact and one ADR, verify citations and test one read-only Elastic search.
3. Confirm production search results can route only to the two IQ tools and the reviewed Elastic tool. Verify write operations are outside the configured tool allowlist and upstream identity scope.
4. For authorized Dev or Staging checks, fetch the OpenClaw Agent Card and verify A2A 1.0, authenticated calling, coordinator-only exposure and a minimal routed response. Report local, discovery and live execution checks separately.
