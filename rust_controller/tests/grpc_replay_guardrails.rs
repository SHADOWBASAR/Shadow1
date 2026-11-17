use shadow_rust_controller::parallax_fork::{
    ParallaxForkConfig, ParallaxForkRunner, SubscribeCheckpointsRequest,
};
use shadow_rust_controller::vm_execution_bridge::{
    GrpcSimulateTransactionRequest, VmExecutionBridge,
};
use std::io::ErrorKind;
use std::process::Command;

#[tokio::test]
async fn unavailable_bridge_does_not_fabricate_grpc_results() {
    let request = GrpcSimulateTransactionRequest {
        transaction_bytes: vec![0],
        sender: "synthetic-only".to_string(),
        gas_price: 0,
        gas_budget: 0,
    };
    let error = VmExecutionBridge::simulate_transaction_grpc("unused", &request)
        .await
        .unwrap_err();
    assert!(
        matches!(
            error.kind(),
            ErrorKind::Unsupported | ErrorKind::InvalidInput | ErrorKind::ConnectionRefused
        ),
        "expected error indicating unsupported/offline endpoint, got: {:?}",
        error
    );
    assert!(!error.to_string().contains("synthetic-only"));

    let error = VmExecutionBridge::subscribe_checkpoints_grpc_stream("unused", 0, 1)
        .await
        .unwrap_err();
    assert!(
        matches!(
            error.kind(),
            ErrorKind::Unsupported | ErrorKind::InvalidInput | ErrorKind::ConnectionRefused
        ),
        "expected error indicating unsupported/offline endpoint, got: {:?}",
        error
    );
}

#[tokio::test]
async fn unavailable_parallax_rejects_both_replay_modes() {
    for use_grpc_streaming in [true, false] {
        let config = ParallaxForkConfig {
            use_grpc_streaming,
            ..Default::default()
        };
        let runner = ParallaxForkRunner::new(config);
        let request = SubscribeCheckpointsRequest {
            start_checkpoint_seq: Some(0),
            end_checkpoint_seq: Some(1),
            read_mask: None,
            include_transactions: false,
            include_events: false,
        };
        let err_stream = runner
            .subscribe_checkpoints_grpc(request)
            .await
            .unwrap_err();
        assert!(
            err_stream.contains("Offline")
                || err_stream.contains("failed")
                || err_stream.contains("no stream was opened")
        );

        let err_replay = runner
            .replay_checkpoints("synthetic-only", None)
            .await
            .unwrap_err();
        assert!(
            err_replay.contains("Offline")
                || err_replay.contains("unreachable")
                || err_replay.contains("no fork was accessed")
        );
    }
}

#[test]
fn cli_surfaces_unavailable_replay_instead_of_synthesizing_a_report() {
    for subcommand in ["parallax", "synthesize"] {
        let output = Command::new(env!("CARGO_BIN_EXE_shadow-rust-controller"))
            .arg(subcommand)
            .output()
            .unwrap();
        assert!(!output.status.success());
        let stderr = String::from_utf8_lossy(&output.stderr);
        assert!(
            stderr.contains("Offline")
                || stderr.contains("unreachable")
                || stderr.contains("no fork was accessed")
        );
        assert!(!String::from_utf8_lossy(&output.stdout).contains("reproduced_on_fork"));
    }
}
