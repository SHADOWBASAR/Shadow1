use std::sync::Arc;

use clap::Args;
use color_eyre::eyre::eyre;
use movy_replay::{
    exec::SuiExecutor,
    tracer::{MovySuiTracerWrapper, tree::TreeTracer},
};
use movy_sui::{
    database::{cache::CachedStore, graphql::GraphQlDatabase},
    rpc::graphql::GraphQlClient,
};
use movy_types::error::MovyError;
use sui_types::{digests::TransactionDigest, effects::TransactionEffectsAPI};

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
        let (_fork_tx_ckpt, fork_tx_ckpt_summary) = graphql
            .query_checkpoint(Some(fork_ckpt))
            .await?
            .ok_or_else(|| eyre!("fail to fectch ckpt {}", fork_ckpt))?;

        let graphql_db = GraphQlDatabase::new_client(graphql.clone(), fork_ckpt);
        let cache_db = CachedStore::new(graphql_db);
        let executor = SuiExecutor::new(Arc::new(cache_db))?;

        let mut tracer = TreeTracer::new();
        let results = executor.run_tx_trace(
            tx.tx,
            fork_tx_ckpt_summary.epoch,
            fork_tx_ckpt_summary.timestamp_ms,
            Some(MovySuiTracerWrapper::from(&mut tracer)),
        )?;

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

#[cfg(test)]
mod tests {
    use super::preceding_checkpoint;

    #[test]
    fn traces_from_previous_checkpoint() {
        assert_eq!(preceding_checkpoint(1).unwrap(), 0);
        assert_eq!(preceding_checkpoint(341_905_794).unwrap(), 341_905_793);
    }

    #[test]
    fn genesis_has_no_previous_checkpoint() {
        assert!(preceding_checkpoint(0).is_err());
    }
}
