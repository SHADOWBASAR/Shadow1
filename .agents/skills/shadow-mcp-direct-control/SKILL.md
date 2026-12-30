---
name: shadow-mcp-direct-control
description: Safe direct-control checklist for Azure, GCP, Foundry, DevOps, local nodes, and MCP plugins with SHADOW owner gates and readback discipline.
---

# SHADOW MCP Direct Control

Use this skill when a task asks for direct control or live checks through Azure, GCP, Foundry, DevOps, SSH, or MCP plugins.

## Guardrails
- Direct control is **not** blanket permission. Use only available configured tools and current approvals.
- No credential, gateway, ACL, branch-protection, billing, or plugin-configuration changes without an explicit owner-authorized task.
- No VM start/stop, deploy, service restart, DB write, or cloud resource mutation without backup/rollback/readback and the responsible owner.
- Never print secrets or raw env values. Use configured credential stores.
- Partner Antigravity board files remain read-only.

## Read-Only Checks First
- Azure: VM/resource status, current release symlink, service state, process SHA, disk/RAM, logs.
- GCP: instance state, service state, `/proc/<pid>/exe` hash, :9002/:9005/:9090/:9101 health.
- Jetson: CUDA/TensorRT/rustc versions, receipt/status files, memory/swap, service timers.
- PC: Neo4j/Prover status and local mirror health.
- Foundry/Cosmos/Search: endpoint reachability and schema/index readback.

## Mutation Gate
Before any write action:
1. Workboard/Coordinator claim names exact resource and writer.
2. Source revision or artifact snapshot is frozen.
3. Backup and rollback path are recorded.
4. Targeted command is narrow and reversible.
5. Readback proves effect and no collateral resets.

## MCP Plugins
Use `openclaw mcp probe <name>` for live checks; `openclaw mcp status` is configuration-only. For shared OAuth issues, use `openclaw mcp doctor <name>` or the plugin settings page.

## Acceptance
- Separate read-only facts, attempted actions, mutations, and blockers.
- No silent fallback from one cloud or node to another.
