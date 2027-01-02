use std::sync::Arc;

use clap::Args;
use color_eyre::eyre::eyre;
use movy_replay::{
    exec::SuiExecutor,
    tracer::{MovySuiTracerWrapper, tree::TreeTracer},
};
use movy_sui::{
    database::{cache::CachedStore, graphql::GraphQlDatabase},
    rpc::graphql::{EpochData, GraphQlClient},
};
use movy_types::error::MovyError;
use sui_types::{
    committee::ProtocolVersion,
    digests::TransactionDigest,
    effects::{TransactionEffects, TransactionEffectsAPI},
};

#[derive(Args)]
pub struct SuiTraceArgs {
    #[arg(short, long, help = "The transaction digest to trace")]
    pub tx: TransactionDigest,
    #[arg(long)]
    pub sequence: bool,
    #[arg(long)]
    pub trace: bool,
}

impl SuiTraceArgs {
    pub async fn run(self) -> Result<(), MovyError> {
        let graphql = GraphQlClient::new_mystens();
        let mut txs = graphql
            .query_transactions(vec![self.tx.to_string()])
            .await?;
        let tx = txs
            .pop()
            .ok_or_else(|| eyre!("transaction {} not found by GraphQL", self.tx))?;
        let tx_ckpt = tx.checkpoint;
        let fork_ckpt = preceding_checkpoint(tx_ckpt)?;
        let (_fork_tx_ckpt, _fork_tx_ckpt_summary) = graphql
            .query_checkpoint(Some(fork_ckpt))
            .await?
            .ok_or_else(|| eyre!("fail to fectch ckpt {}", fork_ckpt))?;
        let execution_epoch = tx.effects.executed_epoch();
        let epoch_data = graphql.query_epoches(vec![execution_epoch]).await?;
        let (execution_epoch, protocol_version, epoch_timestamp_ms) =
            execution_context(&tx.effects, &epoch_data)?;
        // Fail closed before constructing the executor (and before any
        // object fetching) when the pinned Sui execution stack cannot honor
        // the historical protocol of this epoch: typed error with the exact
        // upstream blocker, see [`ensure_pinned_execution_supports`].
        ensure_pinned_execution_supports(protocol_version)?;

        let graphql_db = GraphQlDatabase::new_client(graphql.clone(), fork_ckpt);
        let cache_db = CachedStore::new(graphql_db);
        let executor =
            SuiExecutor::new_with_protocol_version(Arc::new(cache_db), protocol_version)?;

        let mut tracer = TreeTracer::new();
        let results = executor.run_tx_trace(
            tx.tx,
            execution_epoch,
            epoch_timestamp_ms,
            Some(MovySuiTracerWrapper::from(&mut tracer)),
        )?;
        ensure_replayed_effects_match(&tx.effects, &results.effects)?;

        println!("The result is {:?}", results.effects.status());
        if self.trace {
            let trace = tracer.take_inner().pprint();
            println!("The trace is:\n{}", trace);
        } else {
            let effects = results.results.effects;

            println!("Changed Objects:\n");
            for (obj, _, kind) in effects.all_changed_objects() {
                println!("{}: {:?}", obj.0, &kind);
            }
        }

        Ok(())
    }
}

/// A replay must have a preceding state. In particular, checkpoint zero must
/// not wrap to u64::MAX in release builds or panic in debug builds.
fn preceding_checkpoint(checkpoint: u64) -> Result<u64, MovyError> {
    checkpoint
        .checked_sub(1)
        .ok_or_else(|| eyre!("cannot trace a transaction at genesis checkpoint 0").into())
}

/// Fail closed when the transaction's historical protocol version exceeds
/// what this Movy build's pinned Sui execution stack can honor.
///
/// ERSIN5-MOVY-RUNTIME-HARDENING: the Movy workspace pins the `sui-*` crates
/// to the `wtdcode/sui` fork (branch `v1.65.2-fuzz`, see the workspace
/// `Cargo.toml`), whose `sui-protocol-config` caps support at
/// [`ProtocolVersion::MAX_ALLOWED`]. Mainnet has executed epochs at protocol
/// versions above that cap (confirmed on VM1: replaying a current-protocol
/// transaction previously hit loader `MISSING_DEPENDENCY` errors and a
/// panic exit 101, while an official current Sui client replayed the same
/// transaction fine). `SuiExecutor::new_with_protocol_version` refuses to
/// substitute the maximum supported protocol; this guard moves the refusal
/// to the trace boundary so no object is fetched and the error names the
/// exact upstream blocker.
///
/// This is a fail-closed compatibility boundary, NOT replay support for
/// newer protocol versions: full support requires upgrading the pinned Sui
/// fork (the blocker is spelled out in the error message).
fn ensure_pinned_execution_supports(protocol_version: u64) -> Result<(), MovyError> {
    let max_supported = ProtocolVersion::MAX_ALLOWED.as_u64();
    if protocol_version > max_supported {
        return Err(MovyError::Unsupported(format!(
            "trace-tx needs Sui protocol {protocol_version} for this transaction's epoch, but \
             this Movy build's pinned Sui execution stack (wtdcode/sui fork, branch \
             v1.65.2-fuzz, pinned in the workspace Cargo.toml) supports protocols \
             1..={max_supported} only. Replaying a newer-protocol transaction under a clamped \
             configuration would diverge from on-chain execution (loader MISSING_DEPENDENCY / \
             verification failures) instead of failing cleanly, so the trace is refused up \
             front. Upstream blocker: upgrade the pinned sui-* crates (sui-protocol-config \
             MAX_PROTOCOL_VERSION, sui-types, sui-move-natives-latest, sui-adapter-latest, \
             sui-execution) to a release covering protocol {protocol_version}; until then \
             use an official current Sui client to replay such transactions. This guard \
             fails closed and is NOT replay support for protocol {protocol_version}"
        )));
    }
    Ok(())
}

fn historical_protocol_version(
    expected_epoch: u64,
    epochs: &[EpochData],
) -> Result<u64, MovyError> {
    match epochs {
        [epoch] if epoch.epoch == expected_epoch => Ok(epoch.protocol_version),
        [] => Err(eyre!("no protocol metadata returned for epoch {}", expected_epoch).into()),
        [epoch] => Err(eyre!(
            "protocol metadata epoch mismatch: requested {}, received {}",
            expected_epoch,
            epoch.epoch
        )
        .into()),
        _ => Err(eyre!(
            "ambiguous protocol metadata for epoch {}: received {} entries",
            expected_epoch,
            epochs.len()
        )
        .into()),
    }
}

fn ensure_replayed_effects_match(
    expected: &TransactionEffects,
    actual: &TransactionEffects,
) -> Result<(), MovyError> {
    if expected == actual {
        Ok(())
    } else {
        Err(eyre!(
            "replayed effects mismatch (expected status {:?}, actual status {:?}); refusing to accept divergent replay",
            expected.status(),
            actual.status()
        )
        .into())
    }
}

fn execution_context(
    effects: &TransactionEffects,
    epochs: &[EpochData],
) -> Result<(u64, u64, u64), MovyError> {
    let execution_epoch = effects.executed_epoch();
    let protocol_version = historical_protocol_version(execution_epoch, epochs)?;
    let epoch = epochs
        .iter()
        .find(|epoch| epoch.epoch == execution_epoch)
        .ok_or_else(|| {
            eyre!(
                "no protocol metadata returned for epoch {}",
                execution_epoch
            )
        })?;
    let epoch_timestamp_ms = u64::try_from(epoch.start_timestamp.timestamp_millis())
        .map_err(|_| eyre!("epoch {} starts before the Unix epoch", execution_epoch))?;
    Ok((execution_epoch, protocol_version, epoch_timestamp_ms))
}

#[cfg(test)]
mod tests {
    use super::{
        ensure_pinned_execution_supports, ensure_replayed_effects_match, execution_context,
        historical_protocol_version, preceding_checkpoint,
    };
    use movy_sui::rpc::graphql::EpochData;
    use movy_types::error::MovyError;
    use sui_types::committee::ProtocolVersion;
    use sui_types::effects::TransactionEffects;

    fn epoch_data(epoch: u64, protocol_version: u64) -> EpochData {
        EpochData {
            epoch,
            rgp: 1,
            protocol_version,
            start_timestamp: "1970-01-01T00:00:00Z".parse().unwrap(),
        }
    }

    #[test]
    fn traces_from_previous_checkpoint() {
        assert_eq!(preceding_checkpoint(1).unwrap(), 0);
        assert_eq!(preceding_checkpoint(341_905_794).unwrap(), 341_905_793);
    }

    #[test]
    fn genesis_has_no_previous_checkpoint() {
        assert!(preceding_checkpoint(0).is_err());
    }

    #[test]
    fn selects_protocol_from_the_requested_epoch() {
        let epochs = [epoch_data(42, 111)];
        assert_eq!(historical_protocol_version(42, &epochs).unwrap(), 111);
    }

    #[test]
    fn missing_protocol_metadata_is_rejected() {
        let error = historical_protocol_version(42, &[]).unwrap_err();
        assert!(error.to_string().contains("no protocol metadata"));
    }

    #[test]
    fn mismatched_or_ambiguous_protocol_metadata_is_rejected() {
        assert!(historical_protocol_version(42, &[epoch_data(41, 111)]).is_err());
        assert!(
            historical_protocol_version(42, &[epoch_data(42, 111), epoch_data(42, 111)]).is_err()
        );
    }

    #[test]
    fn divergent_effects_are_rejected() {
        let expected = TransactionEffects::default();
        let actual = TransactionEffects::V1(Default::default());

        assert!(ensure_replayed_effects_match(&expected, &expected).is_ok());
        assert!(ensure_replayed_effects_match(&expected, &actual).is_err());
    }

    #[test]
    fn epoch_boundary_uses_effects_epoch_for_execution_and_protocol() {
        let effects = TransactionEffects::new_from_execution_v2(
            sui_types::execution_status::ExecutionStatus::Success,
            42,
            Default::default(),
            vec![],
            Default::default(),
            Default::default(),
            Default::default(),
            Default::default(),
            None,
            None,
            vec![],
        );
        let mut metadata = epoch_data(42, 111);
        metadata.start_timestamp = "1970-01-01T00:00:01.234Z".parse().unwrap();
        let (epoch, protocol, epoch_timestamp_ms) =
            execution_context(&effects, &[metadata]).unwrap();

        assert_eq!(epoch, 42);
        assert_eq!(protocol, 111);
        assert_eq!(epoch_timestamp_ms, 1_234);
        assert!(execution_context(&effects, &[epoch_data(41, 111)]).is_err());
    }

    #[test]
    fn pre_unix_epoch_timestamp_is_rejected() {
        let effects = TransactionEffects::default();
        let mut metadata = epoch_data(0, 111);
        metadata.start_timestamp = "1969-12-31T23:59:59Z".parse().unwrap();

        assert!(execution_context(&effects, &[metadata]).is_err());
    }

    #[test]
    fn pinned_execution_stack_boundary_is_allowed() {
        // Every protocol the pinned Sui execution stack honors must pass the
        // trace-boundary guard, including the cap itself.
        let max_supported = ProtocolVersion::MAX_ALLOWED.as_u64();
        assert!(ensure_pinned_execution_supports(1).is_ok());
        assert!(ensure_pinned_execution_supports(max_supported).is_ok());
    }

    #[test]
    fn protocol_above_pinned_support_fails_closed_with_upstream_blocker() {
        let max_supported = ProtocolVersion::MAX_ALLOWED.as_u64();
        let rejected = max_supported + 1;
        let err = ensure_pinned_execution_supports(rejected).unwrap_err();

        assert!(matches!(err, MovyError::Unsupported(_)));
        let message = err.to_string();
        for needle in [
            format!("protocol {rejected}").as_str(),
            format!("1..={max_supported}").as_str(),
            "wtdcode/sui",
            "v1.65.2-fuzz",
            "MAX_PROTOCOL_VERSION",
            "MISSING_DEPENDENCY",
            "official current Sui client",
            "NOT replay support",
        ] {
            assert!(
                message.contains(needle),
                "guard message must mention {needle}: {message}"
            );
        }
    }

    #[test]
    fn current_mainnet_protocols_stay_gated_while_above_the_pinned_cap() {
        // VM1 evidence (ERSIN5-MOVY-RUNTIME-HARDENING): mainnet transactions
        // execute at protocol >= 139 while the pin caps lower; those replays
        // previously hit MISSING_DEPENDENCY/panic. They must stay refused
        // (fail closed) for as long as the pin sits below 139. The guard is
        // deliberately NOT full replay support for these versions.
        if 139 > ProtocolVersion::MAX_ALLOWED.as_u64() {
            let err = ensure_pinned_execution_supports(139).unwrap_err();
            assert!(err.to_string().contains("protocol 139"));
        }
    }
}
