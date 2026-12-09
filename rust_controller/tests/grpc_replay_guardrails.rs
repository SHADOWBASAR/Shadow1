use shadow_rust_controller::parallax_fork::{
    ParallaxForkConfig, ParallaxForkRunner, SubscribeCheckpointsRequest,
};
use shadow_rust_controller::vm_execution_bridge::{
    GrpcSimulateTransactionRequest, VmExecutionBridge,
};
use std::io::ErrorKind;
use std::net::TcpListener;
use std::process::Command;

/// Allocates a guaranteed-closed loopback HTTP endpoint so offline guardrail tests remain
/// deterministic even on live VMs where `sui-fork-real` is actively listening on `:9002` / `:9005`.
fn closed_loopback_endpoint() -> String {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind ephemeral loopback port");
    let port = listener.local_addr().expect("ephemeral local_addr").port();
    drop(listener);
    format!("http://127.0.0.1:{}", port)
}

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
    let offline_endpoint = closed_loopback_endpoint();
    for use_grpc_streaming in [true, false] {
        let config = ParallaxForkConfig {
            grpc_endpoint: offline_endpoint.clone(),
            vm_endpoint: offline_endpoint.clone(),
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
                || err_stream.contains("no stream was opened"),
            "unexpected offline stream error: {}",
            err_stream
        );

        let err_replay = runner
            .replay_checkpoints("synthetic-only", None)
            .await
            .unwrap_err();
        assert!(
            err_replay.contains("Offline")
                || err_replay.contains("unreachable")
                || err_replay.contains("no fork was accessed"),
            "unexpected offline replay error: {}",
            err_replay
        );
    }
}

#[tokio::test]
async fn stalled_grpc_stream_endpoint_respects_bounded_timeout() {
    // Accept TCP connections but never complete HTTP/2 / never send checkpoints;
    // verify subscribe_checkpoints_grpc_stream terminates promptly instead of hanging indefinitely.
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0")
        .await
        .expect("bind silent listener");
    let addr = listener.local_addr().expect("listener addr");
    let server_task = tokio::spawn(async move {
        if let Ok((_sock, _)) = listener.accept().await {
            tokio::time::sleep(std::time::Duration::from_secs(10)).await;
        }
    });

    let endpoint = format!("http://{}", addr);
    let started = std::time::Instant::now();
    let res = VmExecutionBridge::subscribe_checkpoints_grpc_stream(&endpoint, 339_738_000, 1).await;
    let elapsed = started.elapsed();
    server_task.abort();

    assert!(
        res.is_err(),
        "silent non-gRPC listener must fail closed, got: {:?}",
        res
    );
    assert!(
        elapsed < std::time::Duration::from_secs(6),
        "gRPC subscribe must terminate promptly instead of hanging (took {:?})",
        elapsed
    );
}

#[test]
fn cli_surfaces_unavailable_replay_instead_of_synthesizing_a_report() {
    let offline_endpoint = closed_loopback_endpoint();
    for subcommand in ["parallax", "synthesize"] {
        let output = Command::new(env!("CARGO_BIN_EXE_shadow-rust-controller"))
            .env("SHADOW_PARALLAX_GRPC_ENDPOINT", &offline_endpoint)
            .arg(subcommand)
            .output()
            .unwrap();
        assert!(
            !output.status.success(),
            "subcommand {} unexpectedly succeeded against offline endpoint {}",
            subcommand,
            offline_endpoint
        );
        let stderr = String::from_utf8_lossy(&output.stderr);
        assert!(
            stderr.contains("Offline")
                || stderr.contains("unreachable")
                || stderr.contains("no fork was accessed"),
            "subcommand {} stderr did not report offline fork: {}",
            subcommand,
            stderr
        );
        assert!(!String::from_utf8_lossy(&output.stdout).contains("reproduced_on_fork"));
    }
}
