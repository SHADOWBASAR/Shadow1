---
name: shadow-framework-regression
description: Route defensive Sui Move regression tests, framework contract checks, and graph readback in the SHADOW worktree.
---

# SHADOW framework regression

Determine the current Git root and revision. Open the topic through the project's navigation hub. Use the implementation plan and its framework, graph and validation sections for the expected contract. Use a dated test report for observed behavior.

| Question | Tool or data source | Evidence to record |
|---|---|---|
| Did behavior change in an owned Move package? | Native Sui Move unit tests and test scenarios | Package revision, fixture ID, expected behavior, observed result and any abort location |
| Did the runner or trace format change? | Movy on local regression fixtures | Installed version, fixture revision, trace schema and expected test outcome |
| Does reconstructed source retain the metadata required by the reader? | Revela on local fixtures and tree-sitter Move | Source and output hashes, parser diagnostics and independently checked symbols |
| Are static analysis outputs still compatible with their consumer? | Skry, Knowdit and MoveScanner on known clean and flagged fixtures | Rule revision, structured output validation and expected classifications |
| Does a formal obligation hold on the reference model? | Sui Prover, Boogie, Z3 and cvc5 on controlled fixtures | Property ID, model assumptions, verdict and elapsed time. Record unknown, timeout and disagreement separately |
| Does a stored graph round-trip? | Kùzu, Neo4j or PGQ with Arrow comparison | Stable IDs, directed edge types, row counts, source revision and successful reader result |
| Can a historical run be compared with the current one? | Existing logs, build receipts and local read-only snapshots | Match revision, fixture, runner version and evidence ID before comparing metrics |

Collect launch status, semantic test outcome and persisted readback as separate facts. Use the installed tool's help or pinned local documentation to resolve version differences. Keep expected fixture results in version control.

References for supported capabilities are the [Movy project](https://github.com/BitsLabSec/movy) and [Sui Move testing guide](https://docs.sui.io/develop/testing-debugging/testing).
