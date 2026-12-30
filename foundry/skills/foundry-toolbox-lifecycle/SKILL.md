---
name: foundry-toolbox-lifecycle
description: Preview, verify and promote versioned Microsoft Foundry toolboxes across environments.
---

1. Resolve the environment in the calling task. Open the matching toolbox under `foundry/` and run the offline dry run.
2. Confirm project, connection IDs, target domains and the production tool allowlist. Resolve secrets only through the matching project connection or runtime secret injection.
3. Render the payload, compare it with the current version and reuse equivalent versions. Creation, attachment and promotion require explicit Cloud authorization.
4. Verify the version-specific MCP endpoint before promotion. Preserve the previous version ID for rollback. Use the public version API contracts linked in `foundry/README.md`.
