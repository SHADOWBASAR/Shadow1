# Movy public vs local-fork gRPC separation (PKG-173)

Clean separation of the two gRPC endpoints Movy talks to, so a single shared
environment (systemd + `/srv/shadow/prod/shadow-env`) can define both and each
invocation picks the correct one by operation class.

## Endpoint contract

| Endpoint | Env var | Used by | Default |
|---|---|---|---|
| Public Sui mainnet gRPC | `MOVY_PUBLIC_SUI_RPC_URL` | public hydration, reads, `sui static-analysis`, `analysis export-repo-info`, `analysis call-graph`, `analysis type-graph`, `sui trace-tx`, `sui test` | `https://fullnode.mainnet.sui.io` |
| Local fork gRPC | `MOVY_SUI_RPC_URL` | `sui fuzz`, `sui fuzz-one`, `sui replay-seed` (local fork execution / replay / patched control) | `http://127.0.0.1:9002` |

## Priority (per invocation)

1. **Explicit CLI flag** — `--rpc` / `-r` (and `--public-rpc` in the Python
   pipeline) always wins.
2. **Environment variable** — `MOVY_PUBLIC_SUI_RPC_URL` or `MOVY_SUI_RPC_URL`.
3. **Built-in default** — the value shown in the table above.

The existing `--rpc`/`-r` parameter is preserved unchanged; the environment
variables only supply the default when the flag is absent.

## Rules

- The local fork endpoint is **loopback-only** and must never be exposed publicly.
- **No PARALLAX unit on VM1.** The fork is used only for local execution/replay/
  patched control; VM1 public operations read the public gRPC.
- **No mainnet transaction** is ever submitted; the public endpoint is read-only.
- `sui test` and `sui static-analysis` hydrate from the public gRPC.

## Implementation

- `external_frameworks/movy/crates/movy/src/sui/{test,static_analysis}.rs` — the
  `--rpc` arg binds `MOVY_PUBLIC_SUI_RPC_URL`.
- `external_frameworks/movy/crates/movy/src/sui/{fuzz,fuzz_one}.rs` — the `--rpc`
  arg binds `MOVY_SUI_RPC_URL`.
- `scripts/ops/movy_full_subcommand_pipeline.py` — `--public-rpc` / `--rpc` plus
  `resolve_subcommand_rpc(subcommand, public_rpc, fork_rpc)`.
- `scripts/ops/bootstrap_azure_vm_observability_and_openclaw_node.sh` — systemd
  `Environment=` lines for both variables (rust-controller + orchestrator units).
- `config/shadow_telemetry_env.example` — documented template for
  `/srv/shadow/prod/shadow-env`.

> The Rust env binding only takes effect after the next `movy` rebuild; the
> built-in default is unchanged, so an unset environment never silently targets a
> local fork. The pipeline/op-runner split is effective immediately.
