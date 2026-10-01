# Synthetic Evaluation Protocol

Status: 2026-09-30

This protocol defines how the local evaluation set should be used.

## Goal

Verify that the defensive corpus can answer bounded, citation-grounded questions without depending on Azure services.

## Inputs

- `data/eval/queries.json`
- `data/eval/expected_citations.json`
- Local seed records under `data/knowledge/seed/`

## Procedure

1. Read each synthetic query.
2. Match against the local seed records only.
3. Confirm the expected record IDs and domains.
4. Record whether any query lacks a matching local record.
5. Keep results local and do not send them to cloud services.

## Expected outcome

- Queries 1 through 8 should map to the seed records listed in `expected_citations.json`.
- Any unresolved query becomes a provenance or corpus-coverage gap, not a cloud task.

## Output

Write a small local report describing:
- matched record IDs
- missing coverage
- suggested follow-up seed additions
- any provenance gaps still blocking cloud use
