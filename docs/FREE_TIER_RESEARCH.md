# Free-Tier / Low-Cost Research Notes

Status: 2026-09-30

This note tracks low-cost options for local research and cloud pilots.

## Current constraints

- Existing Cosmos `ers` is Serverless and therefore not Cosmos free tier.
- Existing Search `12333` is Standard/S1 and already consumes most of the low-end budget.
- Foundry model usage and retrieval costs are quota- and deployment-specific.
- Cross-region transfer between Sweden Central and Central US must be costed explicitly.

## Practical research options

- Use the local seed corpus for offline evaluation.
- Expand the local corpus only with synthetic or defensively paraphrased summaries.
- Build a synthetic query set before any cloud retrieval.
- Measure local recall/citation quality before considering cloud indexing.

## Not yet approved

- No assumption that Azure free-tier services can host the entire corpus.
- No assumption that model quotas are shared or unlimited.
- No assumption that Bing or Fabric sources may be indexed without source-policy review.
