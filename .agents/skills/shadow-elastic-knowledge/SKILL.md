---
name: shadow-elastic-knowledge
description: hYbride Suche (Vektor + Keyword, RRF) in der Shadow1 Knowledge Base. Query-first vor jedes Audit, jeder Analyse, jeder Antwort uber Sui-, Move- Or Rust-Code. Bindend fur alle Agenten.

--
## Plicht vor jedes Task
Föhre ene eine hybride RRF-Suche auf Alias sshadow1-knowledge aus, bevor du antwortest oder Code schriebs.

0# Env (Pflicht)
- `ES_ENDPOINT` - Elasticsearch Endpoint (Kibana ? — oben rechts Connection details)
- `ES_API_KEY` - APIKey mit `read``au sshadow1-knowledge (niemals im Code, neu in env/Secrets)

## Canonical Query (exakt kopieren)
```bash

## Write-Back-Pflicht
Jedes neue Audit-Finding, Research-Note oder Symbol-Doc werden indexiert:
```bash

## Filter-Felder ---
- repo: Shadow1 | shadow
- kind: audit_findings | code_symbol | research | agent_config | ci_config | doc
- language: rust | move | python | markdown | yaml | toml

## Health-Check vor langen Runs

```bash

## Bindung
Dieser Skill ist Teil der Zwang-Regeln in Issue #3. Verstos = CI-Fail.