# Foundry IQ Target State

Status: 2026-09-30

## Desired end state

- One curated defensive corpus.
- Azure AI Search index with stable IDs, citations, and filter fields.
- Foundry IQ knowledge base over approved sources.
- Foundry Agent Service using `knowledge_base_retrieve` only.
- Synthetic evaluation proving retrieval, citation, and permission behavior.

## Current state

- Search index / KB objects already exist in the active gmx subscription.
- The Foundry project has Search Index Data Reader.
- The missing RemoteTool connection is not yet approved.
- No model deployment is listed for the project.
- Cross-region retrieval remains blocked on approval.

## Required next implementation artifacts

- Source registry with immutable provenance.
- Synthetic query set with expected citations.
- Evaluation report for local retrieval tests.
- Approved cloud-change plan for only the missing connections.
