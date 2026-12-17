# Coordinator Tool Surface — scoped activation and live MCP readback, 18.12.2026

This report corrects the earlier configuration-only view in `2026-12-17-openclaw-toolchain-readback.md`. Owner authorized a scoped Coordinator tool-surface repair. No VM, database, cloud credential, Elastic upload, Azure DevOps login, Gateway restart, MCP-server definition, plugin bulk activation, ACL broadening, or Antigravity board write was made.

## Narrow applied change

Using the Gateway config schema for `agents.entries.shadow-coordinator.tools.alsoAllow`, the following additive tools were set and read back exactly:

```text
message
workboard_list, workboard_read, workboard_comment
wiki_get, wiki_search
github_read, github_search
```

The Gateway hot-applied the change without a restart. This is deliberately narrower than changing the `coding` profile to `full` or allowing all plugin tools. It does not grant secrets, credential management, config writes, VM deployment, or any external cloud write.

## Effective surface readback

`session_status(capabilities=true)` after the change shows Workboard, Wiki, GitHub read/search and the previously configured MCP tools are now available in this Coordinator session:

- `shadow1-development-search__shadow1_{elastic_search,code_lookup,foundry_lookup,cosmos_sources}`
- `shadow1-devops-status__shadow1_{ci_overview,build_status,git_context,model_router_ci}`
- existing `neo4j-openclaw-ro` read-only tools
- Memory search/get remained available; `wiki_status` says vault ready, isolated/global scope.

This proves the earlier immediate operational gap was **tool-profile filtering**, not absence of all project plugins. It is not a proof that every cloud service returns useful current data.

## Targeted MCP readbacks

| Capability | Actual result | Honest boundary |
|---|---|---|
| Elastic development search | `shadow1_elastic_search(ContinuousFalsificationLoop, code)` returned index `shadow-development-pilot`, total 0 cloud hits, with local-git fallback at commit `1993239…` locating `crates/validators/src/continuous_falsification_loop.rs:175`. | Search tool is admitted; cloud pilot does not contain this requested symbol/current source. Local fallback revision differs from current project revision. Do not call it fresh cloud knowledge or rebuild/upload without claimed index writer, reviewed allowlist and schema/readback. |
| DevOps overview | GitHub section gave **main** commit/run information only; GitLab feature pipelines for `1993239…`, `f80f100…`, `94f0…` are failed; SonarQube main is OK; CodeRabbit latest review is historical `COMMENTED` for PR3; Azure DevOps `Read unavailable`. | These are not current feature-branch quality acceptance. Azure DevOps still needs its separately authenticated/readable project target; script/project mismatch must be reconciled. |
| GitHub workflow read tool | A requested non-public/unavailable job URL returned HTTP404. | GitHub CLI remained the revision-bound source for private workflow runs; one inaccessible URL is not a GitHub outage. |
| Wiki/Memory | Wiki vault ready; `memory_search(corpus=all)` earlier returned memory/wiki results. | Search works, but historical/stale entries require Git/guest readback validation. |

## Remaining named blockers, not plugin failures

1. **AST index freshness:** local index query works (6,175 symbols), but source revision was `632133f6`; do not run the writing rebuild into a dirty shared worktree while SSOT/index writer claims and foreign edits exist.
2. **Elastic knowledge:** current pilot search has zero result for the requested code symbol and its protected Windows read credential/schema were not independently exercised. Cloud ingest requires an approved non-secret metadata schema and a reader receipt.
3. **Azure DevOps:** `az devops project show` previously exited 1 because no Azure DevOps login was configured; live defaults say `shadowfuck/shadow`, while the private MCP script is hardcoded to `shadowbug/shadow`, pipeline2. Owner/operator must establish the intended project/pipeline and scoped login; do not store tokens in repo/config.
4. **GitLab/Foundry:** GitLab MCP requests OAuth; Foundry is separately blocked by its documented prompt-agent `tool_user_error`. Neither is solved by the scoped Coordinator tools.
5. **VM work remains independent:** GCP disks are full and #354–#356 have no observed writer handoff; tool activation does not permit unsafe VM starts, DB writes or capacity bypass.

## Current evidence posture

The project has a working Coordinator communication/card/search surface after the scoped change, but no automatic synchronization of all chats, no current cloud Elastic code index, and no validated VM full-loop. Continue with revision-bound reports and Workboard comments; use a confirmed per-VM writer handoff and capacity/backup gate before deployment. `E2=0`, `E3=0`, `full_loop_accepted=false`.
