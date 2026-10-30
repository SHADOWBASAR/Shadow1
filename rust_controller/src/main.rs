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
        #[arg(short, long, default_value = "edge")]
        mode: String,
        #[arg(short, long, default_value_t = 60)]
        poll_interval_secs: u64,
        #[arg(short, long, default_value_t = 0)]
        iterations: u64,
        #[arg(long, default_value = "packages/navi_prime_mock_specs")]
        package: String,
        #[arg(long, default_value = "shadow-9cd16")]
        project: String,
        #[arg(long, default_value_t = false)]
        dry_run: bool,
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
        #[arg(long, default_value_t = false)]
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

        Commands::Daemon {
            mode,
            poll_interval_secs,
            iterations,
            package,
            project,
            dry_run,
        } => {
            let max_iters = if dry_run && iterations == 0 { 1 } else { iterations };
            println!(
                "[RUST-CONTROLLER-DAEMON] Starting closed-loop supervisor in mode '{}' on {} (iterations={}, interval={}s, dry_run={})",
                mode, package, max_iters, poll_interval_secs, dry_run
            );

            let mut trigger_engine = shadow_rust_controller::trigger_engine::TriggerEngine::default();
            let mut bandit = shadow_rust_controller::scheduler::Ucb1Bandit::default();
            let mut circuit_breaker = shadow_rust_controller::scheduler::AntiLoopCircuitBreaker::new(3, 1e-5);
            let mut storage_config = shadow_rust_controller::storage_router::StorageRouterConfig {
                bq_project: project.clone(),
                ..Default::default()
            };
            if mode == "edge" {
                storage_config.active_mode = shadow_rust_controller::storage_router::DataPlaneMode::LocalKuzuOffline;
                println!("[RUST-CONTROLLER-DAEMON] Active Data Plane: LocalKuzuOffline (CPG + Graphnosis memory)");
            }
            let mut storage_router = shadow_rust_controller::storage_router::StorageRouter::new(storage_config);
            if let Err(e) = storage_router.ensure_store_directories() {
                eprintln!("[RUST-CONTROLLER-DAEMON] Note initializing store dirs: {}", e);
            }
            if mode == "edge" || storage_router.is_failover_active() {
                println!("[RUST-CONTROLLER-DAEMON] Validating Edge Kùzu CPG & Graphnosis connectivity...");
                match storage_router.query_kuzu_cypher("RETURN 'EDGE_KUZU_ONLINE' AS status") {
                    Ok(val) => println!("[RUST-CONTROLLER-DAEMON] Kùzu CPG Status: OK ({})", val),
                    Err(e) => eprintln!("[RUST-CONTROLLER-DAEMON] Note: Kùzu bridge query: {}", e),
                }
            }
            let cloud_sync = shadow_rust_controller::cloud_sync::CloudSyncClient::new(
                shadow_rust_controller::cloud_sync::CloudSyncConfig {
                    gcp_project: project.clone(),
                    dry_run,
                    ..Default::default()
                }
            );

            let mut iter_count = 0u64;
            loop {
                iter_count += 1;
                println!("\n=======================================================");
                println!("[DAEMON ITERATION {}] Initiating Closed-Loop Verification", iter_count);
                println!("=======================================================");

                // 1. TriggerEngine: evaluate triggers
                let dep_trigger = trigger_engine.check_deployment(&package, &[
                    "cetus_clmm".to_string(), "navi_prime".to_string(), "pyth".to_string()
                ]);
                let near_viol_trigger = trigger_engine.check_near_violation(&package, 0.94);
                let stag_trigger = trigger_engine.check_stagnation(&package, circuit_breaker.consecutive_stagnant_steps, 3);
                println!(
                    "[TriggerEngine] Triggers: Deployment={:?}, NearViolation={:?}, Stagnation={:?}",
                    dep_trigger.is_some(), near_viol_trigger.is_some(), stag_trigger.is_some()
                );

                // 2. SearchPlanner: 3-tier cascade reduction (4,060 -> 796)
                let (tier1, tier2, tier3, total_missions) = shadow_rust_controller::search_planner::SearchPlanner::compute_cascade_reduction();
                println!(
                    "[SearchPlanner] Cascade reduction: 4,060 raw candidates -> {} focused missions (T1: {}, T2: {}, T3: {})",
                    total_missions, tier1, tier2, tier3
                );

                // 3. Sophia III Anti-Loop & Negative Cache check
                let mission_key = format!("MISSION-{}-{}", package.replace('/', "_"), iter_count);
                if circuit_breaker.status == shadow_rust_controller::scheduler::CircuitBreakerStatus::Tripped {
                    println!("[Sophia III] Circuit Breaker tripped; resetting stagnant branch for new target");
                    circuit_breaker.reset_for_new_target();
                }

                // 4. UCB1 Contextual Bandit Tool Selection (enforcing 15% exploration reserve)
                let (selected_arm, is_exploration) = bandit.select_arm_with_reason();
                println!(
                    "[UCB1 Scheduler] Selected arm: {} (15% Exploration Reserve: {}, Reserve share: {:.2}%)",
                    selected_arm.name(),
                    is_exploration,
                    if bandit.total_steps > 0 { (bandit.reserve_pulls as f64 / bandit.total_steps as f64) * 100.0 } else { 0.0 }
                );

                // 5. PropertySpec 4-Artifact Compiler
                let spec = shadow_rust_controller::property_spec::PropertySpec::new(
                    "PROP_CETUS_CHECKED_SHLW_001",
                    "Bit-shift overflow in Q64.64 math must abort before wrapping",
                    "post_val >= pre_val",
                );
                let compiled_artifacts = spec.compile_all();
                println!(
                    "[PropertySpec] Compiled 4 artifacts for {}: compiler_status={:?}",
                    compiled_artifacts.property_id, compiled_artifacts.compiler_status
                );

                // 6. VmExecutionBridge Execution
                println!("[VmExecutionBridge] Executing verification bridge against {}", package);
                let pkg_path = std::path::Path::new(&package);
                let prover_res = shadow_rust_controller::vm_execution_bridge::VmExecutionBridge::run_sui_prover_cli(pkg_path).await;
                let prover_output = match prover_res {
                    Ok(out) => format!("Exit: {}, stdout len: {}, stderr len: {}", out.exit_code, out.stdout.len(), out.stderr.len()),
                    Err(e) => format!("Prover execution note: {}", e),
                };
                println!("[VmExecutionBridge] Result: {}", prover_output);

                // 7. Multi-Strategy 5-Stage / 7-Rule Gate Verification
                let pipeline_report = MultiProtocolAggregator::execute_multi_strategy_audit(
                    &mission_key,
                    &project,
                    dry_run,
                ).await?;

                let verified_findings = &pipeline_report.anti_fp_filter_report.passed_verified_findings;
                let rejected_fps = &pipeline_report.anti_fp_filter_report.rejected_false_positives;
                println!(
                    "[Anti-FP Gate] 7-Rule Verdict: {} passed verified findings, {} rejected false positives (Rejection rate: {:.1}%)",
                    verified_findings.len(), rejected_fps.len(), pipeline_report.anti_fp_filter_report.filter_rejection_rate_pct
                );

                // 8. StorageRouter Writeback & Evidence Packet Dump
                for vf in verified_findings {
                    let write_status = storage_router.write_verified_finding(vf, &cloud_sync, None).await?;
                    println!("[StorageRouter] Writeback {}: {}", vf.job_id, write_status);
                }

                if !verified_findings.is_empty() {
                    let dump_path = storage_router.dump_latest_verified_bounties(verified_findings)?;
                    println!("[StorageRouter] Dumped latest 6-field verified bounties to: {}", dump_path.display());
                    bandit.update_reward(selected_arm, 0.95);
                } else {
                    bandit.apply_cognee_fp_penalty(selected_arm, 3);
                }

                circuit_breaker.record_step(selected_arm, 0.94, None);

                if max_iters > 0 && iter_count >= max_iters {
                    println!("\n[RUST-CONTROLLER-DAEMON] Successfully completed {} requested iterations. Terminating daemon.", iter_count);
                    break;
                }

                let sleep_secs = if max_iters > 0 { poll_interval_secs.min(2) } else { poll_interval_secs };
                tokio::time::sleep(tokio::time::Duration::from_secs(sleep_secs)).await;
            }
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
