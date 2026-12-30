---
name: github-worktree-sync
description: Trace SHADOW GitHub issues, pull requests, Actions, and code search to the linked Shadow1 worktree and exact revision.
---

# GitHub and Shadow1 worktrees

OpenClaw role: `shadow-lead-dev`. Start in the linked checkout. Use `git worktree list --porcelain`, `git status --short --branch`, and `git rev-parse HEAD` to identify its path, branch, revision and local edits. Resolve the expected GitHub repository from its remotes and the project navigation hub.

- Link issue acceptance criteria to the PR, then read the PR head/base and determine the exact head SHA. Inspect Actions runs for that SHA, with job and artifact links or IDs.
- Use GitHub Code Search for navigation, then verify the hit at the requested SHA in the linked checkout, for example with `git show <sha>:<path>`. Inspect targeted local diffs when the caller needs uncommitted changes.
- If the required commit is absent, use a scoped fetch in a development worktree when authorized and re-check the ref. Preserve existing edits, branch ownership and other linked worktrees. Never reset, force-push, or clean the checkout.
- Report issue/PR/run IDs, remote repo, checked-out SHA and any drift. Only perform specifically authorized remote mutations or Actions dispatches outside production. Production is read-only.
