//! V13 Package C+D Regression Suite for `rust_controller`:
//! 1. Wire-exact `sui.rpc.v2` Prost framing for `LedgerService/GetServiceInfo`,
//!    `LedgerService/GetObject`, `TransactionExecutionService/SimulateTransaction`,
//!    and `SubscriptionService/SubscribeCheckpoints`.
//! 2. Candidate PTB classification: NEVER pass raw Movy JSON crash text as binary BCS
//!    to Tonic gRPC; record explicit `bcs_encoding_status` and delegate cleanly.
//! 3. Never silently swallow gRPC `Err(e)` in `ParallaxForkRunner` — preserve exact
//!    `grpc_status` and `grpc_message` in `ParallaxReplayReport`.
//! 4. `fetch_fork_object` queries live `sui.rpc.v2.LedgerService/GetObject` FIRST
//!    (before local `checkpoint_full/shared_objects/`, with zero legacy `:9000` JSON-RPC).
//! 5. Lead refinement in `scheduler::compute_grounded_execution_reward`: allow grounded
//!    formal prover `CounterexampleFound` (`exit_code == 1`, `Completed`, `witness_present`,
//!    grounded spec provenance) while keeping `ToolError`/`Timeout`/`ToolUnavailable`/
//!    `NotApplicable`/`MODEL_TEMPLATE_UNGROUNDED`/`!witness_present`/`NATIVE_EXECUTION exit=1`
//!    strictly at `0.0`.

use prost::Message;
use shadow_rust_controller::parallax_fork::{
    CandidatePtbEncoding, ParallaxForkConfig, ParallaxForkRunner, SubscribeCheckpointsRequest,
};
use shadow_rust_controller::scheduler::compute_grounded_execution_reward;
use shadow_rust_controller::vm_execution_bridge::{
    proto, GrpcSimulateTransactionRequest, VmExecutionBridge,
};
use std::collections::BTreeMap;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use tokio::net::TcpListener;

fn pb_str(s: &str) -> prost_types::Value {
    prost_types::Value {
        kind: Some(prost_types::value::Kind::StringValue(s.to_string())),
    }
}

fn pb_num(n: f64) -> prost_types::Value {
    prost_types::Value {
        kind: Some(prost_types::value::Kind::NumberValue(n)),
    }
}

fn pb_bool(b: bool) -> prost_types::Value {
    prost_types::Value {
        kind: Some(prost_types::value::Kind::BoolValue(b)),
    }
}

fn pb_struct(entries: Vec<(&str, prost_types::Value)>) -> prost_types::Value {
    let mut fields = BTreeMap::new();
    for (k, v) in entries {
        fields.insert(k.to_string(), v);
    }
    prost_types::Value {
        kind: Some(prost_types::value::Kind::StructValue(prost_types::Struct {
            fields,
        })),
    }
}

// Helper traitless tonic NamedService for exact sui.rpc.v2 paths using raw prost framing.
#[derive(Clone)]
struct MockSuiRpcV2Service {
    get_obj_calls: Arc<AtomicUsize>,
    info_calls: Arc<AtomicUsize>,
}

impl tonic::server::NamedService for MockSuiRpcV2Service {
    const NAME: &'static str = "sui.rpc.v2.LedgerService";
}

#[derive(Clone)]
struct MockTxExecService {
    sim_calls: Arc<AtomicUsize>,
    fail_simulate: bool,
}

impl tonic::server::NamedService for MockTxExecService {
    const NAME: &'static str = "sui.rpc.v2.TransactionExecutionService";
}

#[derive(Clone)]
struct MockSubService;

impl tonic::server::NamedService for MockSubService {
    const NAME: &'static str = "sui.rpc.v2.SubscriptionService";
}

impl tonic::codegen::Service<tonic::codegen::http::Request<tonic::body::BoxBody>>
    for MockSuiRpcV2Service
{
    type Response = tonic::codegen::http::Response<tonic::body::BoxBody>;
    type Error = std::convert::Infallible;
    type Future = std::pin::Pin<
        Box<dyn std::future::Future<Output = Result<Self::Response, Self::Error>> + Send>,
    >;

    fn poll_ready(
        &mut self,
        _cx: &mut std::task::Context<'_>,
    ) -> std::task::Poll<Result<(), Self::Error>> {
        std::task::Poll::Ready(Ok(()))
    }

    fn call(&mut self, req: tonic::codegen::http::Request<tonic::body::BoxBody>) -> Self::Future {
        let info_calls = self.info_calls.clone();
        let get_obj_calls = self.get_obj_calls.clone();
        Box::pin(async move {
            let path = req.uri().path().to_string();
            match path.as_str() {
                "/sui.rpc.v2.LedgerService/GetServiceInfo" => {
                    info_calls.fetch_add(1, Ordering::SeqCst);
                    struct InfoSvc;
                    impl tonic::server::UnaryService<proto::GetServiceInfoRequest> for InfoSvc {
                        type Response = proto::GetServiceInfoResponse;
                        type Future = std::pin::Pin<
                            Box<
                                dyn std::future::Future<
                                        Output = Result<
                                            tonic::Response<Self::Response>,
                                            tonic::Status,
                                        >,
                                    > + Send,
                            >,
                        >;
                        fn call(
                            &mut self,
                            _request: tonic::Request<proto::GetServiceInfoRequest>,
                        ) -> Self::Future {
                            Box::pin(async {
                                Ok(tonic::Response::new(proto::GetServiceInfoResponse {
                                    chain_id: Some("35834a8a".to_string()),
                                    chain: Some("mainnet".to_string()),
                                    epoch: Some(1302),
                                    checkpoint_height: Some(341_905_794),
                                    timestamp: Some(prost_types::Timestamp {
                                        seconds: 1_793_923_544,
                                        nanos: 619_000_000,
                                    }),
                                    lowest_available_checkpoint: Some(341_905_794),
                                    lowest_available_checkpoint_objects: Some(341_905_794),
                                    server: Some("sui-fork/1.82.3-test".to_string()),
                                }))
                            })
                        }
                    }
                    let codec = tonic::codec::ProstCodec::<
                        proto::GetServiceInfoResponse,
                        proto::GetServiceInfoRequest,
                    >::default();
                    let mut grpc = tonic::server::Grpc::new(codec);
                    Ok(grpc.unary(InfoSvc, req).await)
                }
                "/sui.rpc.v2.LedgerService/GetObject" => {
                    get_obj_calls.fetch_add(1, Ordering::SeqCst);
                    struct ObjSvc;
                    impl tonic::server::UnaryService<proto::GetObjectRequest> for ObjSvc {
                        type Response = proto::GetObjectResponse;
                        type Future = std::pin::Pin<
                            Box<
                                dyn std::future::Future<
                                        Output = Result<
                                            tonic::Response<Self::Response>,
                                            tonic::Status,
                                        >,
                                    > + Send,
                            >,
                        >;
                        fn call(
                            &mut self,
                            request: tonic::Request<proto::GetObjectRequest>,
                        ) -> Self::Future {
                            Box::pin(async move {
                                let inner = request.into_inner();
                                let oid = inner.object_id.unwrap_or_default();
                                let (obj_type, json_val) = if oid.ends_with("0006") {
                                    (
                                        "0x2::clock::Clock".to_string(),
                                        pb_struct(vec![("timestamp_ms", pb_str("1793923544619"))]),
                                    )
                                } else {
                                    (
                                        "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e::price_info::PriceInfoObject".to_string(),
                                        pb_struct(vec![(
                                            "price_info",
                                            pb_struct(vec![(
                                                "price_feed",
                                                pb_struct(vec![(
                                                    "price",
                                                    pb_struct(vec![
                                                        (
                                                            "price",
                                                            pb_struct(vec![
                                                                ("magnitude", pb_str("215000000")),
                                                                ("negative", pb_bool(false)),
                                                            ]),
                                                        ),
                                                        ("conf", pb_str("150000")),
                                                        (
                                                            "expo",
                                                            pb_struct(vec![
                                                                ("magnitude", pb_str("8")),
                                                                ("negative", pb_bool(true)),
                                                            ]),
                                                        ),
                                                        ("timestamp", pb_str("1793923540")),
                                                    ]),
                                                )]),
                                            )]),
                                        )]),
                                    )
                                };
                                Ok(tonic::Response::new(proto::GetObjectResponse {
                                    object: Some(proto::Object {
                                        bcs: Some(proto::Bcs {
                                            name: Some("Object".to_string()),
                                            value: Some(vec![0xaa, 0xbb, 0xcc]),
                                        }),
                                        object_id: Some(oid),
                                        version: Some(341_905_794),
                                        digest: Some("test_digest_341905794".to_string()),
                                        object_type: Some(obj_type),
                                        has_public_transfer: Some(false),
                                        contents: None,
                                        previous_transaction: None,
                                        storage_rebate: Some(1_000),
                                        json: Some(Box::new(json_val)),
                                        balance: None,
                                    }),
                                }))
                            })
                        }
                    }
                    let codec = tonic::codec::ProstCodec::<
                        proto::GetObjectResponse,
                        proto::GetObjectRequest,
                    >::default();
                    let mut grpc = tonic::server::Grpc::new(codec);
                    Ok(grpc.unary(ObjSvc, req).await)
                }
                _ => {
                    Ok(tonic::Status::unimplemented(format!("unimplemented {}", path)).into_http())
                }
            }
        })
    }
}

impl tonic::codegen::Service<tonic::codegen::http::Request<tonic::body::BoxBody>>
    for MockTxExecService
{
    type Response = tonic::codegen::http::Response<tonic::body::BoxBody>;
    type Error = std::convert::Infallible;
    type Future = std::pin::Pin<
        Box<dyn std::future::Future<Output = Result<Self::Response, Self::Error>> + Send>,
    >;

    fn poll_ready(
        &mut self,
        _cx: &mut std::task::Context<'_>,
    ) -> std::task::Poll<Result<(), Self::Error>> {
        std::task::Poll::Ready(Ok(()))
    }

    fn call(&mut self, req: tonic::codegen::http::Request<tonic::body::BoxBody>) -> Self::Future {
        let sim_calls = self.sim_calls.clone();
        let fail_simulate = self.fail_simulate;
        Box::pin(async move {
            let path = req.uri().path().to_string();
            if path != "/sui.rpc.v2.TransactionExecutionService/SimulateTransaction" {
                return Ok(tonic::Status::unimplemented(path).into_http());
            }
            sim_calls.fetch_add(1, Ordering::SeqCst);
            struct SimSvc {
                fail: bool,
            }
            impl tonic::server::UnaryService<proto::SimulateTransactionRequest> for SimSvc {
                type Response = proto::SimulateTransactionResponse;
                type Future = std::pin::Pin<
                    Box<
                        dyn std::future::Future<
                                Output = Result<tonic::Response<Self::Response>, tonic::Status>,
                            > + Send,
                    >,
                >;
                fn call(
                    &mut self,
                    request: tonic::Request<proto::SimulateTransactionRequest>,
                ) -> Self::Future {
                    let fail = self.fail;
                    Box::pin(async move {
                        let inner = request.into_inner();
                        let bcs = inner
                            .transaction
                            .and_then(|t| t.bcs)
                            .and_then(|b| b.value)
                            .unwrap_or_default();
                        if bcs.is_empty() || bcs.starts_with(b"{") {
                            return Err(tonic::Status::invalid_argument(
                                "Expected binary BCS TransactionData, received empty or JSON",
                            ));
                        }
                        if fail {
                            return Err(tonic::Status::invalid_argument(
                                "BCS TransactionData deserialization failed at offset 0",
                            ));
                        }
                        Ok(tonic::Response::new(proto::SimulateTransactionResponse {
                            transaction: Some(proto::ExecutedTransaction {
                                digest: Some("sim_tx_digest_ok".to_string()),
                                transaction: None,
                                effects: Some(proto::TransactionEffects {
                                    bcs: None,
                                    digest: Some("eff_digest".to_string()),
                                    version: Some(2),
                                    status: Some(proto::ExecutionStatus {
                                        success: Some(true),
                                        error: None,
                                    }),
                                    epoch: Some(1302),
                                    gas_used: Some(proto::GasCostSummary {
                                        computation_cost: Some(2_000_000),
                                        storage_cost: Some(4_000_000),
                                        storage_rebate: Some(1_000_000),
                                        non_refundable_storage_fee: Some(10_000),
                                    }),
                                    transaction_digest: Some("sim_tx_digest_ok".to_string()),
                                    lamport_version: Some(341_905_795),
                                }),
                                events: Some(proto::TransactionEvents {
                                    bcs: None,
                                    digest: Some("ev_digest".to_string()),
                                    events: vec![proto::Event {
                                        package_id: Some("0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809".to_string()),
                                        module: Some("pool".to_string()),
                                        sender: Some("0x0".to_string()),
                                        event_type: Some("0x2c8d::pool::FlashSwapEvent".to_string()),
                                        contents: None,
                                        json: Some(Box::new(pb_struct(vec![(
                                            "net_profit_usd",
                                            pb_num(150.0),
                                        )]))),
                                    }],
                                }),
                                checkpoint: Some(341_905_794),
                                timestamp: None,
                                balance_changes: vec![],
                            }),
                            command_outputs: vec![proto::CommandResult {
                                return_values: vec![proto::CommandOutput {
                                    value: Some(proto::Bcs {
                                        name: Some("u64".to_string()),
                                        value: Some(vec![0x2a, 0x00, 0x00, 0x00]),
                                    }),
                                    json: None,
                                }],
                                mutated_by_ref: vec![],
                            }],
                        }))
                    })
                }
            }
            let codec = tonic::codec::ProstCodec::<
                proto::SimulateTransactionResponse,
                proto::SimulateTransactionRequest,
            >::default();
            let mut grpc = tonic::server::Grpc::new(codec);
            Ok(grpc
                .unary(
                    SimSvc {
                        fail: fail_simulate,
                    },
                    req,
                )
                .await)
        })
    }
}

impl tonic::codegen::Service<tonic::codegen::http::Request<tonic::body::BoxBody>>
    for MockSubService
{
    type Response = tonic::codegen::http::Response<tonic::body::BoxBody>;
    type Error = std::convert::Infallible;
    type Future = std::pin::Pin<
        Box<dyn std::future::Future<Output = Result<Self::Response, Self::Error>> + Send>,
    >;

    fn poll_ready(
        &mut self,
        _cx: &mut std::task::Context<'_>,
    ) -> std::task::Poll<Result<(), Self::Error>> {
        std::task::Poll::Ready(Ok(()))
    }

    fn call(&mut self, req: tonic::codegen::http::Request<tonic::body::BoxBody>) -> Self::Future {
        Box::pin(async move {
            struct SubSvc;
            impl tonic::server::ServerStreamingService<proto::SubscribeCheckpointsRequest> for SubSvc {
                type Response = proto::SubscribeCheckpointsResponse;
                type ResponseStream = std::pin::Pin<
                    Box<
                        dyn tonic::codegen::tokio_stream::Stream<
                                Item = Result<Self::Response, tonic::Status>,
                            > + Send,
                    >,
                >;
                type Future = std::pin::Pin<
                    Box<
                        dyn std::future::Future<
                                Output = Result<
                                    tonic::Response<Self::ResponseStream>,
                                    tonic::Status,
                                >,
                            > + Send,
                    >,
                >;
                fn call(
                    &mut self,
                    request: tonic::Request<proto::SubscribeCheckpointsRequest>,
                ) -> Self::Future {
                    Box::pin(async move {
                        let inner = request.into_inner();
                        let has_mask = inner
                            .read_mask
                            .as_ref()
                            .is_some_and(|m| !m.paths.is_empty());
                        if !has_mask {
                            return Err(tonic::Status::invalid_argument(
                                "SubscribeCheckpoints requires read_mask",
                            ));
                        }
                        let resp = proto::SubscribeCheckpointsResponse {
                            cursor: Some(341_905_794),
                            checkpoint: Some(proto::Checkpoint {
                                sequence_number: Some(341_905_794),
                                digest: Some("cp_digest_341905794".to_string()),
                                summary: Some(proto::CheckpointSummary {
                                    bcs: None,
                                    digest: Some("cp_digest_341905794".to_string()),
                                    epoch: Some(1302),
                                    sequence_number: Some(341_905_794),
                                    total_network_transactions: Some(9_000_000_000),
                                    timestamp: Some(prost_types::Timestamp {
                                        seconds: 1_793_923_544,
                                        nanos: 619_000_000,
                                    }),
                                }),
                                transactions: vec![],
                            }),
                        };
                        let stream = tonic::codegen::tokio_stream::iter(vec![Ok(resp)]);
                        Ok(tonic::Response::new(
                            Box::pin(stream) as Self::ResponseStream
                        ))
                    })
                }
            }
            let codec = tonic::codec::ProstCodec::<
                proto::SubscribeCheckpointsResponse,
                proto::SubscribeCheckpointsRequest,
            >::default();
            let mut grpc = tonic::server::Grpc::new(codec);
            Ok(grpc.server_streaming(SubSvc, req).await)
        })
    }
}

async fn spawn_tonic_v2_server(
    fail_simulate: bool,
) -> (String, Arc<AtomicUsize>, Arc<AtomicUsize>, Arc<AtomicUsize>) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let endpoint = format!("http://{}", addr);

    let sim_calls = Arc::new(AtomicUsize::new(0));
    let get_obj_calls = Arc::new(AtomicUsize::new(0));
    let info_calls = Arc::new(AtomicUsize::new(0));

    let ledger_svc = MockSuiRpcV2Service {
        get_obj_calls: get_obj_calls.clone(),
        info_calls: info_calls.clone(),
    };
    let tx_svc = MockTxExecService {
        sim_calls: sim_calls.clone(),
        fail_simulate,
    };
    let incoming = tonic::transport::server::TcpIncoming::from_listener(listener, true, None)
        .expect("TcpIncoming from bound TcpListener");

    tokio::spawn(async move {
        let _ = tonic::transport::Server::builder()
            .add_service(ledger_svc)
            .add_service(tx_svc)
            .add_service(MockSubService)
            .serve_with_incoming(incoming)
            .await;
    });
    tokio::time::sleep(std::time::Duration::from_millis(30)).await;
    (endpoint, sim_calls, get_obj_calls, info_calls)
}

#[test]
fn test_v13_cd_sui_rpc_v2_wire_prost_roundtrip_and_ptb_classification() {
    // 1. Wire-exact SimulateTransactionRequest puts BCS bytes inside tag 1 Transaction -> tag 1 Bcs -> tag 2 value
    let req = proto::SimulateTransactionRequest {
        transaction: Some(proto::Transaction {
            bcs: Some(proto::Bcs {
                name: Some("TransactionData".to_string()),
                value: Some(vec![0x01, 0x02, 0x03, 0x04]),
            }),
            digest: None,
            version: None,
            sender: Some("0x0".to_string()),
        }),
        read_mask: Some(prost_types::FieldMask {
            paths: vec!["transaction.effects".to_string()],
        }),
        checks: Some(proto::simulate_transaction_request::TransactionChecks::Enabled as i32),
        do_gas_selection: Some(false),
    };
    let encoded = req.encode_to_vec();
    let decoded = proto::SimulateTransactionRequest::decode(encoded.as_slice()).unwrap();
    assert_eq!(
        decoded.transaction.unwrap().bcs.unwrap().value.unwrap(),
        vec![0x01, 0x02, 0x03, 0x04]
    );
    assert_eq!(
        decoded.read_mask.unwrap().paths,
        vec!["transaction.effects"]
    );

    // 2. Candidate PTB classification separates Movy JSON crash seeds from binary BCS transactions
    let movy_crash_json = r#"{"sequence":{"inputs":[],"commands":[{"MoveCall":{"package":"0x2c8d","module":"pool","function":"borrow_flashloan_base"}}]}}"#;
    let (_, enc_json) =
        ParallaxForkRunner::classify_candidate_ptb(Some(movy_crash_json.as_bytes()));
    assert_eq!(enc_json, CandidatePtbEncoding::MovyJsonSeed);
    assert!(VmExecutionBridge::is_raw_json_payload(
        movy_crash_json.as_bytes()
    ));

    // Embedded explicit BCS hex/base64 inside JSON is extracted as ValidBcsTransaction
    let with_bcs =
        r#"{"tx_bcs_hex":"0x01020304deadbeef","sequence":{"commands":[{"MoveCall":{}}]}}"#;
    let extracted = ParallaxForkRunner::extract_movy_crash_ptb_bcs(with_bcs).unwrap();
    assert_eq!(
        extracted,
        vec![0x01, 0x02, 0x03, 0x04, 0xde, 0xad, 0xbe, 0xef]
    );
    let (_, enc_bcs) = ParallaxForkRunner::classify_candidate_ptb(Some(&extracted));
    assert_eq!(enc_bcs, CandidatePtbEncoding::ValidBcsTransaction);

    // Empty/noop commands remain EmptyOrNoop
    let (_, enc_noop) =
        ParallaxForkRunner::classify_candidate_ptb(Some(br#"{"sequence":{"commands":[]}}"#));
    assert_eq!(enc_noop, CandidatePtbEncoding::EmptyOrNoop);
}

#[tokio::test]
async fn test_v13_cd_simulate_refuses_raw_json_and_parallax_delegates_without_sending_json_to_grpc()
{
    let (endpoint, sim_calls, get_obj_calls, info_calls) = spawn_tonic_v2_server(false).await;

    // 1. Direct VmExecutionBridge::simulate_transaction_grpc MUST refuse raw JSON payload before wire call
    let raw_json =
        br#"{"sequence":{"commands":[{"MoveCall":{"module":"pool","function":"swap"}}]}}"#;
    let err = VmExecutionBridge::simulate_transaction_grpc(
        &endpoint,
        &GrpcSimulateTransactionRequest {
            transaction_bytes: raw_json.to_vec(),
            sender: "0x0".to_string(),
            gas_price: 1000,
            gas_budget: 50_000_000,
        },
    )
    .await
    .unwrap_err();
    assert_eq!(err.kind(), std::io::ErrorKind::InvalidInput);
    assert_eq!(
        sim_calls.load(Ordering::SeqCst),
        0,
        "Raw JSON must NEVER hit SimulateTransaction"
    );

    // 2. PARALLAX replay with Movy JSON crash seed delegates cleanly, records bcs_encoding_status,
    //    verifies live fork via GetServiceInfo + GetObject on sui.rpc.v2, and NEVER calls SimulateTransaction
    let cfg = ParallaxForkConfig {
        vm_endpoint: endpoint.clone(),
        grpc_endpoint: endpoint.clone(),
        use_grpc_streaming: false,
        checkpoint_start: 341_905_794,
        checkpoint_end: 341_905_795,
        protocols: vec!["DeepBook_v3".to_string()],
        oracles: vec!["Pyth".to_string()],
        test_fixture_mode: false,
        ..Default::default()
    };
    let runner = ParallaxForkRunner::new(cfg);
    let report = runner
        .replay_checkpoints_with_candidate_ptb(
            "MISSION-JSON-SEED-DELEGATION",
            Some(&["DeepBook_v3"]),
            Some(raw_json),
            None,
        )
        .await
        .expect(
            "Movy JSON seed replay should verify live state without sending garbage JSON as BCS",
        );

    assert_eq!(
        sim_calls.load(Ordering::SeqCst),
        0,
        "Movy JSON seed must NEVER be sent to SimulateTransaction"
    );
    assert!(
        info_calls.load(Ordering::SeqCst) >= 1,
        "Must query LedgerService/GetServiceInfo"
    );
    assert!(
        get_obj_calls.load(Ordering::SeqCst) >= 2,
        "Must query LedgerService/GetObject FIRST (Clock + Pyth/Shared)"
    );
    assert_eq!(
        report.bcs_encoding_status(),
        Some("movy_json_seed_delegated_not_raw_bcs")
    );
    assert_eq!(report.grpc_status(), Some("OK"));
    // Verify Pyth nested price was decoded from live sui.rpc.v2 GetObject Object.json!
    let pyth_obs = &report.observations[0].oracle_states[0];
    assert!(
        (pyth_obs.price_usd - 2.15).abs() < 1e-6,
        "Expected live sui.rpc.v2 Pyth price 2.15, got {}",
        pyth_obs.price_usd
    );
}

#[tokio::test]
async fn test_v13_cd_live_sui_rpc_v2_wire_calls_and_unsilenced_grpc_errors() {
    // Part A: Successful wire-exact SimulateTransaction + SubscribeCheckpoints + GetObject + GetServiceInfo
    let (ok_ep, sim_calls, get_obj_calls, _info_calls) = spawn_tonic_v2_server(false).await;
    let info = VmExecutionBridge::get_service_info_grpc(&ok_ep)
        .await
        .unwrap();
    assert_eq!(info.checkpoint_height, 341_905_794);
    assert_eq!(info.epoch, 1302);
    assert_eq!(info.chain, "mainnet");

    let cfg_ok = ParallaxForkConfig {
        vm_endpoint: ok_ep.clone(),
        grpc_endpoint: ok_ep.clone(),
        use_grpc_streaming: true,
        checkpoint_start: 341_905_794,
        checkpoint_end: 341_905_795,
        protocols: vec!["DeepBook_v3".to_string()],
        oracles: vec!["Pyth".to_string()],
        test_fixture_mode: false,
        ..Default::default()
    };
    let runner_ok = ParallaxForkRunner::new(cfg_ok);
    let streamed = runner_ok
        .subscribe_checkpoints_grpc(SubscribeCheckpointsRequest {
            start_checkpoint_seq: Some(341_905_794),
            end_checkpoint_seq: Some(341_905_794),
            read_mask: Some("sequence_number,summary".to_string()),
            include_transactions: false,
            include_events: false,
        })
        .await
        .expect("SubscribeCheckpoints wire-exact FieldMask stream must succeed");
    assert_eq!(streamed.len(), 1);
    assert_eq!(streamed[0].sequence_number, 341_905_794);
    assert_eq!(streamed[0].epoch, 1302);

    // Binary BCS TransactionData payload (non-JSON bytes)
    let mut bcs_tx = vec![0x00, 0x00, 0x01, 0xde, 0xad, 0xbe, 0xef];
    bcs_tx.resize(64, 0x42);
    let report_ok = runner_ok
        .replay_checkpoints_with_candidate_ptb(
            "MISSION-BCS-OK",
            Some(&["DeepBook_v3"]),
            Some(&bcs_tx),
            Some("0x1"),
        )
        .await
        .expect("Wire-exact SimulateTransaction replay should succeed");
    assert_eq!(sim_calls.load(Ordering::SeqCst), 1);
    assert!(get_obj_calls.load(Ordering::SeqCst) >= 1);
    assert_eq!(
        report_ok.bcs_encoding_status(),
        Some("valid_bcs_transaction")
    );
    assert_eq!(report_ok.grpc_status(), Some("OK"));
    assert!(report_ok.reproduced_on_fork);
    assert!(report_ok.net_extracted_value_usd() > 149.0);

    // Part B: Failing SimulateTransaction MUST NOT swallow gRPC Err(e) — must record exact grpc_status & grpc_message
    let (err_ep, err_sim_calls, _, _) = spawn_tonic_v2_server(true).await;
    let cfg_err = ParallaxForkConfig {
        vm_endpoint: err_ep.clone(),
        grpc_endpoint: err_ep,
        use_grpc_streaming: false,
        checkpoint_start: 341_905_794,
        checkpoint_end: 341_905_795,
        protocols: vec!["DeepBook_v3".to_string()],
        oracles: vec!["Pyth".to_string()],
        test_fixture_mode: false,
        ..Default::default()
    };
    let runner_err = ParallaxForkRunner::new(cfg_err);
    let report_err = runner_err
        .replay_checkpoints_with_candidate_ptb(
            "MISSION-BCS-ERR",
            Some(&["DeepBook_v3"]),
            Some(&bcs_tx),
            Some("0x1"),
        )
        .await
        .expect("Replay should return report with explicit gRPC error status");
    assert_eq!(err_sim_calls.load(Ordering::SeqCst), 1);
    assert!(!report_err.reproduced_on_fork);
    assert_eq!(report_err.grpc_status(), Some("InvalidArgument"));
    assert!(
        report_err
            .grpc_message()
            .unwrap_or("")
            .contains("BCS TransactionData deserialization failed"),
        "Expected exact grpc_message preserved in report, got: {:?}",
        report_err.status
    );
}

#[test]
fn test_v13_cd_scheduler_formal_prover_counterexample_exit_1_reward_refinement() {
    // 1. Formal prover CounterexampleFound (Boogie exit_code == 1) with grounded spec provenance earns positive reward
    let prover_reward = compute_grounded_execution_reward(
        "Completed",
        1,
        "CounterexampleFound",
        "TARGET_BOUND_COMPANION_SPEC",
        true,
        3500,
        32.0,
        500,
        60_000,
        0.0,
    );
    assert!(
        prover_reward > 0.30 && prover_reward <= 1.0,
        "Expected formal prover CounterexampleFound (exit=1) to earn grounded reward, got {}",
        prover_reward
    );

    let certora_reward = compute_grounded_execution_reward(
        "Completed",
        1,
        "CounterexampleFound",
        "CERTORA_CVLM_SPEC",
        true,
        2000,
        16.0,
        500,
        60_000,
        0.0,
    );
    assert!(certora_reward > 0.30);

    // 2. All ungrounded / error / timeout / unavailable / non-witness / NATIVE exit=1 cases MUST stay exact 0.0
    for (status, exit_code, verdict, prov, witness) in [
        (
            "Completed",
            1,
            "CounterexampleFound",
            "MODEL_TEMPLATE_UNGROUNDED",
            true,
        ),
        (
            "Completed",
            1,
            "CounterexampleFound",
            "NATIVE_EXECUTION",
            true,
        ),
        (
            "Completed",
            1,
            "ToolError",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
        ),
        (
            "Completed",
            1,
            "NotApplicable",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
        ),
        (
            "Completed",
            1,
            "CounterexampleFound",
            "TARGET_BOUND_COMPANION_SPEC",
            false,
        ),
        (
            "Timeout",
            124,
            "CounterexampleFound",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
        ),
        (
            "ToolUnavailable",
            127,
            "ToolError",
            "TARGET_BOUND_COMPANION_SPEC",
            false,
        ),
        (
            "Completed",
            2,
            "CounterexampleFound",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
        ),
    ] {
        assert_eq!(
            compute_grounded_execution_reward(status, exit_code, verdict, prov, witness, 5000, 64.0, 100, 60_000, 0.0),
            0.0,
            "Expected strict 0.0 reward for ({status}, exit={exit_code}, {verdict}, {prov}, witness={witness})"
        );
    }
}
