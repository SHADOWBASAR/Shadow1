---
name: shadow-openclaw-devops
description: OpenClaw runtime, Workboard, session, skill, MCP, wiki and plugin diagnostic workflow for SHADOW without unsafe gateway or ACL changes.
---

# SHADOW OpenClaw DevOps

Use this skill for OpenClaw control-plane diagnostics, Workboard coordination, session routing, plugin/MCP checks, skill registration, and operational readback.

## Guardrails
- Do not change Gateway config, ACLs, approvals, credentials, plugin registrations, model routing or global defaults without explicit owner authorization and rollback.
- `openclaw mcp status` is configuration-only; use `openclaw mcp probe <name>` for live checks and `doctor` for OAuth diagnosis.
- Workboard is the shared task surface. Private memory and side chats are not project truth.
- Do not kill agents. Do not reset memory, wiki, graph or corpora.

## Workflow
1. Read relevant Workboard cards and session status before starting work.
2. Use existing task chats/session keys; avoid duplicate spawns.
3. Diagnose capabilities with native tools and docs before claiming impossibility.
4. For plugin performance or lifecycle issues, collect p95/p99 timings, process counts, logs and exact plugin names.
5. Propose narrow config fixes only after readback and owner approval.

## Acceptance
- Evidence shows before/after or a named blocker.
- No hidden config changes.
- No credentials in transcript or files.
- Coordination updates go through the designated status writer.
