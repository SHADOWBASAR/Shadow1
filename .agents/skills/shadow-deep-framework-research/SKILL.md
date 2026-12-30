---
name: shadow-deep-framework-research
description: Source-verified capability lookup for Movy v0.0.4, Revela, MoveScanner, Knowdit, Skry, sui-prover + Boogie, Z3/cvc5, and PARALLAX via schemas/framework_capabilities_catalog.json.
---

# SHADOW Deep Framework Research

Use this skill before changing any framework CLI invocation, adapter flag, or formal/static verification workflow.

## Canonical Workflow
1. **Catalog First:** Call `query_framework_capabilities_and_schemas(framework=..., schema_name=...)` to inspect verified binaries, valid flags, forbidden/obsolete flags (e.g., `sui 1.85.2` has no `--offline`, `MoveScanner 1.1.3` uses `--skip-build` + `detector`/`printer -i cfg|du|cg|fs|sb|cm`, `Skry` suppresses 8 `[LLM]` rules via `--suppress-rule`), and schema contracts.
2. **Sui-Prover Specs:** Consult `external_frameworks/sui-prover/skills/sui-prover/spec-reference.md` for Move-2024 `#[mode(spec), ext(spec(prove, target=...))]` syntax and `--backend boogie --split-paths 4 --explain`.
3. **Verify Against Source:** Cross-check with `query_worktree_ast_and_crate_index` before authoring new adapter code so existing functions in `adapters/`, `crates/`, and `scripts/` are reused 1:1.
