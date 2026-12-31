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
        ensure_replayed_effects_match, execution_context, historical_protocol_version,
        preceding_checkpoint,
    };
    use movy_sui::rpc::graphql::EpochData;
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
}
