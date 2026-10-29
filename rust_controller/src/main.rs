//! Project SHADOW: Distributed Rust Controller CLI & Daemon.
//!
//! Orchestrates heavy-compute verification on dedicated cloud instances:
//! - Belobog (VM 1): Type-and-Ability concolic fuzzing.
//! - PARALLAX (VM 2): Fork replay across NAVI Prime, Cetus, Suilend, and DeepBook v3.
//! - Move Prover / SMT: Boogie, Z3, cvc5 formal proof verification.
//! - Multi-Strategy Audit & Anti-FP Filter ($\Phi_{\text{filter}}$): Dual-tool confirmation,
//!   Anti-Loop Circuit Breaker, Multi-Bug combinations (A1 x D1 x E1 x F2 x F1), and BigQuery streaming.

use clap::{Parser, Subcommand};
use shadow_rust_controller::belobog_runner::{BelobogRunner, BelobogRunnerConfig};
use shadow_rust_controller::cloud_sync::{CloudSyncClient, CloudSyncConfig};
use shadow_rust_controller::multi_protocol_aggregator::{MultiProtocolAggregator, RawFrameworkInputs};
use shadow_rust_controller::parallax_fork::{ParallaxForkConfig, ParallaxForkRunner};
use shadow_rust_controller::prover_smt::{ProverSmtConfig, ProverSmtRunner};

#[derive(Parser, Debug)]
#[command(
    name = "shadow-rust-controller",
    about = "Project SHADOW: Distributed Rust Controller for Sui Move Multi-Protocol Audit Swarm",
    version = "0.1.0"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    /// Dispatch Belobog concolic fuzzing on VM 1
    Belobog {
        #[arg(short, long, default_value = "MISSION-4D-001")]
        mission_id: String,
        #[arg(short, long, default_value = "0xnavi_prime")]
        package: String,
        #[arg(short, long, default_value = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")]
        commit: String,
    },
    /// Orchestrate PARALLAX sui-fork replay across NAVI Prime, Cetus, Suilend, DeepBook v3 on VM 2
    Parallax {
        #[arg(short, long, default_value = "MISSION-4D-001")]
        mission_id: String,
        #[arg(long, default_value_t = 15000)]
        oracle_lag_ms: u64,
        #[arg(long, num_args = 1..)]
        protocols: Option<Vec<String>>,
    },
    /// Run Move Prover (Boogie / Z3 / cvc5) & Revela decompilation
    Prover {
        #[arg(short, long, default_value = "0xnavi_prime::market")]
        module_id: String,
        #[arg(short, long, default_value = "spec liquidate { ensures post_debt == 0 || post_debt >= min_dust_threshold; }")]
        spec: String,
        #[arg(long)]
        decompile_package: Option<String>,
    },
    /// Stream audit findings to BigQuery and GCS
    Sync {
        #[arg(short, long)]
        finding_file: Option<String>,
        #[arg(long, default_value = "shadow-9cd16")]
        project: String,
        #[arg(long, default_value_t = false)]
        dry_run: bool,
    },
    /// Run continuous supervisor daemon orchestrating all stages
    Daemon {
        #[arg(short, long, default_value_t = 60)]
        poll_interval_secs: u64,
    },
    /// Ingest raw outputs of Belobog, PARALLAX, and Prover across all 9 protocols & oracles
    Synthesize {
        #[arg(short, long, default_value = "MISSION-4D-001")]
        mission_id: String,
    },
    /// Execute End-to-End Multi-Strategy Audit with Anti-FP Filter (\Phi_{filter}), Circuit Breaker & BigQuery Sync
    Audit {
        #[arg(short, long, default_value = "MISSION-4D-001")]
        mission_id: String,
        #[arg(long, default_value = "shadow-9cd16")]
        project: String,
        #[arg(long, default_value_t = true)]
        dry_run: bool,
    },
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let cli = Cli::parse();

    match cli.command {
        Commands::Belobog {
            mission_id,
            package: _,
            commit,
        } => {
            println!("[RUST-CONTROLLER] Dispatching Belobog concolic runner on VM 1 for mission: {}", mission_id);
            let runner = BelobogRunner::new(BelobogRunnerConfig::default());
            let report = runner.run_concolic_campaign(&mission_id, &commit).await?;
            println!("{}", serde_json::to_string_pretty(&report)?);
        }

        Commands::Parallax {
            mission_id,
            oracle_lag_ms,
            protocols,
        } => {
            println!(
                "[RUST-CONTROLLER] Orchestrating PARALLAX sui-fork replay on VM 2 (Oracle lag: {}ms)",
                oracle_lag_ms
            );
            let mut cfg = ParallaxForkConfig::default();
            cfg.simulated_oracle_lag_ms = oracle_lag_ms;
            let runner = ParallaxForkRunner::new(cfg);
            let proto_refs = protocols.as_ref().map(|v| v.iter().map(|s| s.as_str()).collect::<Vec<_>>());
            let report = runner.replay_checkpoints(&mission_id, proto_refs.as_deref()).await?;
            println!("{}", serde_json::to_string_pretty(&report)?);
        }

        Commands::Prover {
            module_id,
            spec,
            decompile_package,
        } => {
            let runner = ProverSmtRunner::new(ProverSmtConfig::default());
            if let Some(pkg) = decompile_package {
                println!("[RUST-CONTROLLER] Running Revela bytecode decompiler for package: {}", pkg);
                let decomp_report = runner.decompile_package(&pkg).await?;
                println!("{}", serde_json::to_string_pretty(&decomp_report)?);
            } else {
                println!("[RUST-CONTROLLER] Running Move Prover / Z3 verification on module: {}", module_id);
                let prover_report = runner.verify_spec(&module_id, &spec).await?;
                println!("{}", serde_json::to_string_pretty(&prover_report)?);
            }
        }

        Commands::Sync {
            finding_file: _,
            project,
            dry_run,
        } => {
            println!("[RUST-CONTROLLER] Syncing results to BigQuery ({}.shadow_asi_arch) and GCS", project);
            let mut cfg = CloudSyncConfig::default();
            cfg.gcp_project = project;
            cfg.dry_run = dry_run;
            let client = CloudSyncClient::new(cfg);

            let sample_row = serde_json::json!({
                "run_id": "RUN-SAMPLE-001",
                "finding_id": "FINDING-E1-F2-F1",
                "defect_class": "Oracle-Lag / Dust Bypass / Flash Loan",
                "status": "verified_on_fork",
                "bounty_score": 0.942
            });

            let bq_res = client.stream_to_bigquery(&[sample_row], None).await?;
            println!("[BigQuery Result]: {}", serde_json::to_string_pretty(&bq_res)?);

            let gcs_res = client.upload_to_gcs("findings/sample.json", b"{\"verified\": true}", None).await?;
            println!("[GCS Result]: {}", serde_json::to_string_pretty(&gcs_res)?);
        }

        Commands::Daemon { poll_interval_secs } => {
            println!(
                "[RUST-CONTROLLER-DAEMON] Starting Project SHADOW Heavy-Compute Supervisor (interval: {}s)",
                poll_interval_secs
            );
            let pipeline_report = MultiProtocolAggregator::execute_multi_strategy_audit(
                "DAEMON-BOOT-MISSION-001",
                "shadow-9cd16",
                true,
            )
            .await?;
            println!(
                "[RUST-CONTROLLER-DAEMON] Initial multi-strategy cycle complete: {} verified findings, {} false positives filtered.",
                pipeline_report.anti_fp_filter_report.passed_verified_findings.len(),
                pipeline_report.anti_fp_filter_report.rejected_false_positives.len()
            );
        }

        Commands::Synthesize { mission_id } => {
            println!("[RUST-CONTROLLER] Running Multi-Protocol Synthesis across all heavy framework outputs for: {}", mission_id);
            let belobog = BelobogRunner::new(BelobogRunnerConfig::default())
                .run_concolic_campaign(&mission_id, "HEAD")
                .await
                .ok();
            let parallax = ParallaxForkRunner::new(ParallaxForkConfig::default())
                .replay_checkpoints(&mission_id, None)
                .await
                .ok();
            let prover = ProverSmtRunner::new(ProverSmtConfig::default())
                .verify_spec("0xnavi_prime::market", "spec liquidate { ensures post_debt == 0 || post_debt >= min_dust_threshold; }")
                .await
                .ok();

            let inputs = RawFrameworkInputs {
                belobog_report: belobog,
                parallax_report: parallax,
                prover_report: prover,
                static_taint_warnings: vec![
                    "Skry: Potential capability leakage in market::delegate_admin".to_string(),
                    "Panther: Q64.64 unchecked bit-shift boundary in cetus::tick_math::checked_shlw".to_string(),
                ],
            };

            let synthesis = MultiProtocolAggregator::synthesize(&inputs);
            println!("{}", serde_json::to_string_pretty(&synthesis)?);
        }

        Commands::Audit {
            mission_id,
            project,
            dry_run,
        } => {
            println!(
                "[RUST-CONTROLLER] Executing End-to-End Multi-Strategy Audit + Anti-FP Gate (mission={}, project={}, dry_run={})",
                mission_id, project, dry_run
            );
            let report = MultiProtocolAggregator::execute_multi_strategy_audit(&mission_id, &project, dry_run).await?;
            println!("{}", serde_json::to_string_pretty(&report)?);
        }
    }

    Ok(())
}
