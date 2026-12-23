//! PKG-147 regression suite: PARALLAX `LedgerService/GetServiceInfo` client resilience.
//!
//! Proven Primary symptom (report `docs/reports/2026-12-23-pkg147-primary-runtime-and-todo.md`,
//! blocker "PARALLAX GetServiceInfo timeout on :9002"): every replay issued its own
//! `GetServiceInfo` request through `VmExecutionBridge::get_service_info_grpc` (fresh
//! Tonic endpoint + HTTP/2 connection per call, fixed 5s budget), so concurrent replays
//! (`max_parallel_dry_runs = 100`, `parallax_fut` raced against `co_verifier_fut` in
//! main.rs) produced connection storms against `http://127.0.0.1:9002` and surfaced
//! `grpc_status=Cancelled / grpc_message=Timeout expired`.
//!
//! These tests verify the client-side root-cause fix in `parallax_fork.rs`
//! (single-flight, bounded exponential backoff + jitter, endpoint fallback, failure
//! cooldown, cancellation safety) WITHOUT mainnet traffic: loopback-only tonic mocks
//! (repo pattern from `tests/v13_package_cd_regressions.rs`) plus injected fetch
//! closures for deterministic unit-level behavior. `vm_execution_bridge.rs` is
//! intentionally untouched (separate writer claim); no VM/DB/service is mutated.

use shadow_rust_controller::parallax_fork::{
    resolve_service_info_over_chain, service_info_backoff_delay_ms, service_info_endpoint_chain,
    service_info_error_is_transient, ParallaxForkConfig, ParallaxForkRunner, ResolvedServiceInfo,
    ServiceInfoFlightState, ServiceInfoRetryPolicy,
};
use shadow_rust_controller::vm_execution_bridge::{
    proto, GrpcServiceInfoResponse, VmExecutionBridge,
};
use std::io::ErrorKind;
use std::pin::Pin;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tokio::net::TcpListener;

type MockFetch = Pin<
    Box<dyn std::future::Future<Output = Result<GrpcServiceInfoResponse, std::io::Error>> + Send>,
>;

fn service_info_fixture(endpoint: &str) -> GrpcServiceInfoResponse {
    GrpcServiceInfoResponse {
        chain_id: "35834a8a".to_string(),
        chain: "mainnet".to_string(),
        epoch: 1302,
        checkpoint_height: 341_905_794,
        server: format!("sui-fork/1.85.2-pkg147-fixture@{}", endpoint),
        duration_ms: 0,
    }
}

/// The exact Primary-observed transport error class (PKG-147): tonic channel-level
/// timeout surfacing as `grpc_status=Cancelled / grpc_message=Timeout expired`.
fn primary_cancelled_timeout_error() -> std::io::Error {
    std::io::Error::new(
        ErrorKind::Other,
        "gRPC GetServiceInfo failed: grpc_status=Cancelled (1); grpc_message=Timeout expired",
    )
}

fn pkg147_test_policy() -> ServiceInfoRetryPolicy {
    ServiceInfoRetryPolicy {
        max_attempts: 2,
        success_ttl_ms: 60_000,
        failure_cooldown_ms: 2_000,
        backoff_base_ms: 40,
        backoff_max_ms: 1_000,
        jitter_fraction: 0.0,
    }
}

fn counting_fetch(calls: Arc<AtomicUsize>) -> impl Fn(String) -> MockFetch {
    move |endpoint: String| {
        let calls = calls.clone();
        Box::pin(async move {
            calls.fetch_add(1, Ordering::SeqCst);
            Ok(service_info_fixture(&endpoint))
        })
    }
}

fn failing_fetch(
    calls: Arc<AtomicUsize>,
    kind: ErrorKind,
    message: &'static str,
) -> impl Fn(String) -> MockFetch {
    move |_endpoint: String| {
        let calls = calls.clone();
        Box::pin(async move {
            calls.fetch_add(1, Ordering::SeqCst);
            Err(std::io::Error::new(kind, message))
        })
    }
}

/// Scripted per-call outcomes that also assert the endpoint order; an exhausted
/// script panics so unexpected extra fetches can never pass silently.
fn scripted_fetch(
    script: Arc<Mutex<Vec<(String, Result<GrpcServiceInfoResponse, (ErrorKind, String)>)>>>,
    calls: Arc<AtomicUsize>,
) -> impl Fn(String) -> MockFetch {
    move |endpoint: String| {
        let script = script.clone();
        let calls = calls.clone();
        Box::pin(async move {
            calls.fetch_add(1, Ordering::SeqCst);
            let mut script = script.lock().expect("script lock");
            let (expected, outcome) = if script.is_empty() {
                panic!("unexpected extra fetch for {}", endpoint)
            } else {
                script.remove(0)
            };
            assert_eq!(
                endpoint, expected,
                "fetch order must follow the endpoint chain"
            );
            match outcome {
                Ok(info) => Ok(info),
                Err((kind, message)) => Err(std::io::Error::new(kind, message)),
            }
        })
    }
}

fn pb_str(s: &str) -> prost_types::Value {
    prost_types::Value {
        kind: Some(prost_types::value::Kind::StringValue(s.to_string())),
    }
}

fn pb_struct(entries: Vec<(&str, prost_types::Value)>) -> prost_types::Value {
    let mut fields = std::collections::BTreeMap::new();
    for (k, v) in entries {
        fields.insert(k.to_string(), v);
    }
    prost_types::Value {
        kind: Some(prost_types::value::Kind::StructValue(prost_types::Struct {
            fields,
        })),
    }
}

/// Loopback-only tonic mock of `sui.rpc.v2.LedgerService`. `delay_ms > 0` reproduces the
/// proven Primary :9002 condition: the listener ACCEPTS GetServiceInfo but answers only
/// after the bridge's fixed 5s client budget has expired.
#[derive(Clone)]
struct Pkg147LedgerMock {
    info_calls: Arc<AtomicUsize>,
    get_obj_calls: Arc<AtomicUsize>,
    delay_ms: u64,
}

impl tonic::server::NamedService for Pkg147LedgerMock {
    const NAME: &'static str = "sui.rpc.v2.LedgerService";
}

impl tonic::codegen::Service<tonic::codegen::http::Request<tonic::body::BoxBody>>
    for Pkg147LedgerMock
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
        let delay_ms = self.delay_ms;
        Box::pin(async move {
            let path = req.uri().path().to_string();
            match path.as_str() {
                "/sui.rpc.v2.LedgerService/GetServiceInfo" => {
                    info_calls.fetch_add(1, Ordering::SeqCst);
                    if delay_ms > 0 {
                        tokio::time::sleep(Duration::from_millis(delay_ms)).await;
                    }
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
                                    server: Some("sui-fork/1.85.2-pkg147-mock".to_string()),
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
                                Ok(tonic::Response::new(proto::GetObjectResponse {
                                    object: Some(proto::Object {
                                        bcs: None,
                                        object_id: Some(oid),
                                        version: Some(341_905_794),
                                        digest: Some("pkg147_obj_digest".to_string()),
                                        object_type: Some("0x2::clock::Clock".to_string()),
                                        has_public_transfer: Some(false),
                                        contents: None,
                                        previous_transaction: None,
                                        storage_rebate: Some(1_000),
                                        json: Some(Box::new(pb_struct(vec![(
                                            "timestamp_ms",
                                            pb_str("1793923544619"),
                                        )]))),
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

async fn spawn_pkg147_ledger_mock(delay_ms: u64) -> (String, Arc<AtomicUsize>, Arc<AtomicUsize>) {
    let listener = TcpListener::bind("127.0.0.1:0")
        .await
        .expect("bind ephemeral loopback port");
    let addr = listener.local_addr().expect("ephemeral local_addr");
    let endpoint = format!("http://{}", addr);
    let info_calls = Arc::new(AtomicUsize::new(0));
    let get_obj_calls = Arc::new(AtomicUsize::new(0));
    let svc = Pkg147LedgerMock {
        info_calls: info_calls.clone(),
        get_obj_calls: get_obj_calls.clone(),
        delay_ms,
    };
    let incoming = tonic::transport::server::TcpIncoming::from_listener(listener, true, None)
        .expect("TcpIncoming from bound TcpListener");
    tokio::spawn(async move {
        let _ = tonic::transport::Server::builder()
            .add_service(svc)
            .serve_with_incoming(incoming)
            .await;
    });
    tokio::time::sleep(Duration::from_millis(30)).await;
    (endpoint, info_calls, get_obj_calls)
}

// ---------------------------------------------------------------------------
// Pure unit coverage: endpoint chain, transient classification, backoff shape
// ---------------------------------------------------------------------------

#[test]
fn pkg147_endpoint_chain_pairs_local_forks_and_never_reroutes_custom_endpoints() {
    // Default primary fork falls back to the patched-control sibling (both listeners are
    // proven active on Primary in the PKG-147 readback):
    assert_eq!(
        service_info_endpoint_chain("http://127.0.0.1:9002"),
        vec![
            "http://127.0.0.1:9002".to_string(),
            "http://127.0.0.1:9006".to_string()
        ]
    );
    assert_eq!(
        service_info_endpoint_chain("http://127.0.0.1:9006"),
        vec![
            "http://127.0.0.1:9006".to_string(),
            "http://127.0.0.1:9002".to_string()
        ]
    );
    // Empty configuration mirrors the fetch_fork_object default local pair:
    assert_eq!(
        service_info_endpoint_chain("   "),
        vec![
            "http://127.0.0.1:9002".to_string(),
            "http://127.0.0.1:9006".to_string()
        ]
    );
    // Trimmed canonical endpoint still resolves to the local pair:
    assert_eq!(
        service_info_endpoint_chain(" http://127.0.0.1:9002 "),
        vec![
            "http://127.0.0.1:9002".to_string(),
            "http://127.0.0.1:9006".to_string()
        ]
    );
    // Custom / non-default endpoints must NEVER be silently rerouted:
    for custom in [
        "http://127.0.0.1:9005",
        "http://10.0.0.9:9999",
        "https://fork.example:443",
    ] {
        assert_eq!(
            service_info_endpoint_chain(custom),
            vec![custom.to_string()]
        );
    }
}

#[test]
fn pkg147_transient_classification_matches_primary_symptom_and_permanent_errors() {
    // The exact Primary-observed symptom is transient (retry + fallback eligible):
    assert!(service_info_error_is_transient(
        &primary_cancelled_timeout_error()
    ));
    // Bridge outer-deadline variant of the same symptom class:
    assert!(service_info_error_is_transient(&std::io::Error::new(
        ErrorKind::TimedOut,
        "gRPC GetServiceInfo failed: grpc_status=DeadlineExceeded (4); grpc_message=timeout on http://127.0.0.1:9002"
    )));
    // Connection-class failures are transient:
    for kind in [
        ErrorKind::ConnectionRefused,
        ErrorKind::ConnectionAborted,
        ErrorKind::ConnectionReset,
        ErrorKind::TimedOut,
    ] {
        assert!(service_info_error_is_transient(&std::io::Error::new(
            kind,
            "Offline: Sui gRPC LedgerService endpoint http://127.0.0.1:9002 is unreachable"
        )));
    }
    // Unavailable surfaces with ErrorKind::Other and must stay transient:
    assert!(service_info_error_is_transient(&std::io::Error::new(
        ErrorKind::Other,
        "gRPC GetServiceInfo failed: grpc_status=Unavailable (14); grpc_message=transport error"
    )));
    // Permanent errors never retry:
    for err in [
        std::io::Error::new(ErrorKind::InvalidInput, "Invalid endpoint :: not a uri"),
        std::io::Error::new(
            ErrorKind::PermissionDenied,
            "gRPC GetServiceInfo failed: grpc_status=PermissionDenied (7); grpc_message=denied",
        ),
        std::io::Error::new(
            ErrorKind::Unsupported,
            "gRPC GetServiceInfo failed: grpc_status=Unimplemented (12); grpc_message=nope",
        ),
    ] {
        assert!(
            !service_info_error_is_transient(&err),
            "must be permanent: {}",
            err
        );
    }
}

#[test]
fn pkg147_backoff_delay_is_exponential_bounded_and_jittered() {
    let policy = ServiceInfoRetryPolicy {
        max_attempts: 8,
        success_ttl_ms: 60_000,
        failure_cooldown_ms: 1_000,
        backoff_base_ms: 150,
        backoff_max_ms: 1_000,
        jitter_fraction: 0.0,
    };
    assert_eq!(service_info_backoff_delay_ms(0, &policy), 0);
    assert_eq!(service_info_backoff_delay_ms(1, &policy), 150);
    assert_eq!(service_info_backoff_delay_ms(2, &policy), 300);
    assert_eq!(service_info_backoff_delay_ms(3, &policy), 600);
    assert_eq!(service_info_backoff_delay_ms(4, &policy), 1_000); // 1200 capped
    assert_eq!(service_info_backoff_delay_ms(9, &policy), 1_000); // cap holds

    let jittered = ServiceInfoRetryPolicy {
        jitter_fraction: 0.25,
        ..policy
    };
    for attempt in 1..=6u32 {
        for _ in 0..16 {
            let delay = service_info_backoff_delay_ms(attempt, &jittered);
            let nominal = (150u64.saturating_mul(1u64 << (attempt - 1).min(6))).min(1_000);
            let lower = ((nominal as f64) * 0.75).floor() as u64;
            let upper = ((nominal as f64) * 1.25).ceil() as u64;
            assert!(
                delay >= lower.max(1) && delay <= upper.max(1),
                "jittered delay {} outside [{}, {}] for attempt {}",
                delay,
                lower,
                upper,
                attempt
            );
        }
    }
}

// ---------------------------------------------------------------------------
// Single-flight / TTL / cooldown / fallback / cancellation (injected fetches)
// ---------------------------------------------------------------------------

#[tokio::test]
async fn pkg147_concurrent_replays_single_flight_into_one_underlying_getserviceinfo() {
    let flight = Arc::new(ServiceInfoFlightState::new());
    let policy = pkg147_test_policy();
    let chain = vec!["http://127.0.0.1:63147".to_string()];
    let fetch_calls = Arc::new(AtomicUsize::new(0));
    let in_flight = Arc::new(AtomicUsize::new(0));
    let peak_in_flight = Arc::new(AtomicUsize::new(0));

    let mut handles = Vec::new();
    for _ in 0..12 {
        let flight = flight.clone();
        let chain = chain.clone();
        let fetch_calls = fetch_calls.clone();
        let in_flight = in_flight.clone();
        let peak_in_flight = peak_in_flight.clone();
        handles.push(tokio::spawn(async move {
            resolve_service_info_over_chain(&chain, &policy, &flight, |endpoint: String| {
                let fetch_calls = fetch_calls.clone();
                let in_flight = in_flight.clone();
                let peak_in_flight = peak_in_flight.clone();
                async move {
                    let now = in_flight.fetch_add(1, Ordering::SeqCst) + 1;
                    peak_in_flight.fetch_max(now, Ordering::SeqCst);
                    fetch_calls.fetch_add(1, Ordering::SeqCst);
                    tokio::time::sleep(Duration::from_millis(120)).await;
                    in_flight.fetch_sub(1, Ordering::SeqCst);
                    Ok(service_info_fixture(&endpoint))
                }
            })
            .await
        }));
    }

    let mut succeeded = 0usize;
    for handle in handles {
        let resolved: ResolvedServiceInfo = handle
            .await
            .expect("task must not panic")
            .expect("single-flight resolution must succeed");
        assert_eq!(resolved.info.checkpoint_height, 341_905_794);
        assert_eq!(resolved.endpoint, "http://127.0.0.1:63147");
        succeeded += 1;
    }
    assert_eq!(succeeded, 12);
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        1,
        "PKG-147 root cause: 12 concurrent replays must collapse into exactly ONE underlying GetServiceInfo fetch"
    );
    assert_eq!(
        peak_in_flight.load(Ordering::SeqCst),
        1,
        "never more than one in-flight fetch"
    );
}

#[tokio::test]
async fn pkg147_success_ttl_cache_dedupes_sequential_calls_and_expires() {
    let flight = ServiceInfoFlightState::new();
    let policy = ServiceInfoRetryPolicy {
        max_attempts: 2,
        success_ttl_ms: 80,
        failure_cooldown_ms: 2_000,
        backoff_base_ms: 5,
        backoff_max_ms: 1_000,
        jitter_fraction: 0.0,
    };
    let chain = vec!["http://127.0.0.1:63148".to_string()];
    let fetch_calls = Arc::new(AtomicUsize::new(0));

    let first = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        counting_fetch(fetch_calls.clone()),
    )
    .await
    .expect("first resolution must succeed");
    assert_eq!(fetch_calls.load(Ordering::SeqCst), 1);

    let second = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        counting_fetch(fetch_calls.clone()),
    )
    .await
    .expect("second resolution must succeed from the TTL cache");
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        1,
        "within the TTL the cached resolution must be reused (no new connection)"
    );
    assert_eq!(
        second.info.checkpoint_height, first.info.checkpoint_height,
        "cached resolution must be identical"
    );

    tokio::time::sleep(Duration::from_millis(140)).await;
    let _third = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        counting_fetch(fetch_calls.clone()),
    )
    .await
    .expect("resolution after TTL expiry must succeed");
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        2,
        "after TTL expiry a fresh bounded fetch must happen"
    );
}

#[tokio::test]
async fn pkg147_failure_cooldown_replays_verbatim_primary_error_then_expires() {
    let flight = ServiceInfoFlightState::new();
    let policy = ServiceInfoRetryPolicy {
        max_attempts: 2,
        success_ttl_ms: 60_000,
        failure_cooldown_ms: 120,
        backoff_base_ms: 5,
        backoff_max_ms: 1_000,
        jitter_fraction: 0.0,
    };
    let chain = vec!["http://127.0.0.1:9002".to_string()];
    let fetch_calls = Arc::new(AtomicUsize::new(0));

    let err = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        failing_fetch(
            fetch_calls.clone(),
            ErrorKind::Other,
            "gRPC GetServiceInfo failed: grpc_status=Cancelled (1); grpc_message=Timeout expired",
        ),
    )
    .await
    .unwrap_err();
    let (status, message) = ParallaxForkRunner::parse_grpc_error_details(&err);
    assert_eq!(status, "Cancelled");
    assert_eq!(message, "Timeout expired");
    assert_eq!(err.kind(), ErrorKind::Other);
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        2,
        "exactly two bounded attempts (attempt 1 + backoff + attempt 2)"
    );

    // Cooldown: an immediate follow-up fails fast WITHOUT new connections and preserves
    // the exact Primary grpc_status/grpc_message verbatim:
    let err2 = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        failing_fetch(
            fetch_calls.clone(),
            ErrorKind::Other,
            "gRPC GetServiceInfo failed: grpc_status=Cancelled (1); grpc_message=Timeout expired",
        ),
    )
    .await
    .unwrap_err();
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        2,
        "cooldown must short-circuit refetching (no connection storm after Cancelled)"
    );
    let (status2, message2) = ParallaxForkRunner::parse_grpc_error_details(&err2);
    assert_eq!(
        (status2.as_str(), message2.as_str()),
        ("Cancelled", "Timeout expired"),
        "cooldown error must preserve the exact Primary grpc_status/grpc_message"
    );

    tokio::time::sleep(Duration::from_millis(180)).await;
    let _ = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        failing_fetch(
            fetch_calls.clone(),
            ErrorKind::Other,
            "gRPC GetServiceInfo failed: grpc_status=Cancelled (1); grpc_message=Timeout expired",
        ),
    )
    .await
    .unwrap_err();
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        4,
        "after cooldown expiry a bounded refetch must happen"
    );
}

#[tokio::test]
async fn pkg147_transient_failure_falls_back_to_sibling_endpoint_and_records_answering_endpoint() {
    let flight = ServiceInfoFlightState::new();
    let policy = pkg147_test_policy();
    let primary = "http://127.0.0.1:9002".to_string();
    let sibling = "http://127.0.0.1:9006".to_string();
    let chain = vec![primary.clone(), sibling.clone()];
    let fetch_calls = Arc::new(AtomicUsize::new(0));
    let script = Arc::new(Mutex::new(vec![
        (
            "http://127.0.0.1:9002".to_string(),
            Err((
                ErrorKind::Other,
                "gRPC GetServiceInfo failed: grpc_status=Cancelled (1); grpc_message=Timeout expired"
                    .to_string(),
            )),
        ),
        (
            "http://127.0.0.1:9006".to_string(),
            Ok(service_info_fixture("http://127.0.0.1:9006")),
        ),
    ]));

    let resolved = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        scripted_fetch(script, fetch_calls.clone()),
    )
    .await
    .expect("sibling endpoint fallback must recover from the delayed primary");
    assert_eq!(
        resolved.endpoint, sibling,
        "answering endpoint must be recorded"
    );
    assert_eq!(resolved.info.checkpoint_height, 341_905_794);
    assert_eq!(resolved.info.chain, "mainnet");
    assert_eq!(fetch_calls.load(Ordering::SeqCst), 2);

    // The cache key stays the PRIMARY endpoint, so the successful fallback is reused:
    let cached = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        scripted_fetch(Arc::new(Mutex::new(Vec::new())), fetch_calls.clone()),
    )
    .await
    .expect("cached fallback resolution must be reused");
    assert_eq!(cached.endpoint, sibling);
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        2,
        "cached fallback must not trigger another fetch"
    );
}

#[tokio::test]
async fn pkg147_permanent_endpoint_error_never_retries_and_never_cooldowns() {
    let flight = ServiceInfoFlightState::new();
    let policy = pkg147_test_policy();
    let chain = vec!["http://127.0.0.1:63150".to_string()];
    let fetch_calls = Arc::new(AtomicUsize::new(0));

    let err = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        failing_fetch(
            fetch_calls.clone(),
            ErrorKind::InvalidInput,
            "Invalid endpoint : bad uri",
        ),
    )
    .await
    .unwrap_err();
    assert_eq!(err.kind(), ErrorKind::InvalidInput);
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        1,
        "permanent errors must not be retried"
    );

    // No cooldown for permanent errors: the next caller refetches immediately.
    let _ = resolve_service_info_over_chain(
        &chain,
        &policy,
        &flight,
        failing_fetch(
            fetch_calls.clone(),
            ErrorKind::InvalidInput,
            "Invalid endpoint : bad uri",
        ),
    )
    .await
    .unwrap_err();
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        2,
        "permanent errors must not populate the failure cooldown"
    );
}

#[tokio::test]
async fn pkg147_retry_backoff_paces_second_attempt_after_transient_failure() {
    let flight = ServiceInfoFlightState::new();
    let policy = ServiceInfoRetryPolicy {
        max_attempts: 3,
        success_ttl_ms: 60_000,
        failure_cooldown_ms: 2_000,
        backoff_base_ms: 40,
        backoff_max_ms: 1_000,
        jitter_fraction: 0.0,
    };
    let chain = vec!["http://127.0.0.1:9002".to_string()];
    let calls = Arc::new(AtomicUsize::new(0));
    let stamps = Arc::new(Mutex::new(Vec::<Instant>::new()));

    let resolved = resolve_service_info_over_chain(&chain, &policy, &flight, |endpoint: String| {
        let calls = calls.clone();
        let stamps = stamps.clone();
        async move {
            calls.fetch_add(1, Ordering::SeqCst);
            stamps.lock().expect("stamps lock").push(Instant::now());
            if calls.load(Ordering::SeqCst) == 1 {
                Err(primary_cancelled_timeout_error())
            } else {
                Ok(service_info_fixture(&endpoint))
            }
        }
    })
    .await
    .expect("retry after one transient failure must succeed");

    assert_eq!(calls.load(Ordering::SeqCst), 2, "exactly one retry");
    assert_eq!(resolved.endpoint, "http://127.0.0.1:9002");
    let stamps = stamps.lock().expect("stamps lock").clone();
    assert_eq!(stamps.len(), 2);
    let gap = stamps[1] - stamps[0];
    assert!(
        gap >= Duration::from_millis(40),
        "backoff must pace the retry (gap {:?})",
        gap
    );
    assert!(
        gap < Duration::from_millis(500),
        "backoff must stay bounded (gap {:?})",
        gap
    );
}

#[tokio::test]
async fn pkg147_cancelled_caller_releases_single_flight_gate_without_stampede() {
    let flight = Arc::new(ServiceInfoFlightState::new());
    let policy = pkg147_test_policy();
    let chain = vec!["http://127.0.0.1:63151".to_string()];
    let fetch_calls = Arc::new(AtomicUsize::new(0));
    let first_fetch_started = Arc::new(AtomicBool::new(false));
    let pend_forever = Arc::new(AtomicBool::new(true));

    let task_flight = flight.clone();
    let task_chain = chain.clone();
    let task_calls = fetch_calls.clone();
    let task_started = first_fetch_started.clone();
    let task_pend = pend_forever.clone();
    let cancelled_caller = tokio::spawn(async move {
        resolve_service_info_over_chain(&task_chain, &policy, &task_flight, |endpoint: String| {
            let task_calls = task_calls.clone();
            let task_started = task_started.clone();
            let task_pend = task_pend.clone();
            let fut: MockFetch = Box::pin(async move {
                task_calls.fetch_add(1, Ordering::SeqCst);
                if task_pend.load(Ordering::SeqCst) {
                    task_started.store(true, Ordering::SeqCst);
                    // Simulate a slow in-flight GetServiceInfo while the caller
                    // (like parallax_fut raced against co_verifier_fut) is dropped.
                    std::future::pending::<()>().await;
                    unreachable!("pending future must never resolve")
                }
                Ok(service_info_fixture(&endpoint))
            });
            fut
        })
        .await
    });

    // Wait (bounded) until the first fetch is actually in flight:
    let deadline = Instant::now() + Duration::from_secs(2);
    while !first_fetch_started.load(Ordering::SeqCst) {
        assert!(Instant::now() < deadline, "first fetch never started");
        tokio::time::sleep(Duration::from_millis(5)).await;
    }
    tokio::time::sleep(Duration::from_millis(20)).await;

    // Cancel the caller exactly like main.rs drops parallax_fut when it loses the race:
    cancelled_caller.abort();
    let _ = cancelled_caller.await;

    pend_forever.store(false, Ordering::SeqCst);
    let recovered = tokio::time::timeout(
        Duration::from_secs(2),
        resolve_service_info_over_chain(&chain, &policy, &flight, |endpoint: String| {
            let fetch_calls = fetch_calls.clone();
            let fut: MockFetch = Box::pin(async move {
                fetch_calls.fetch_add(1, Ordering::SeqCst);
                Ok(service_info_fixture(&endpoint))
            });
            fut
        }),
    )
    .await
    .expect("next caller must not deadlock on the cancelled single-flight gate")
    .expect("next caller must resolve after the cancelled caller released the gate");

    assert_eq!(recovered.info.checkpoint_height, 341_905_794);
    assert_eq!(
        fetch_calls.load(Ordering::SeqCst),
        2,
        "exactly one cancelled fetch + one recovery fetch; no stampede, no bogus cache write"
    );
}

// ---------------------------------------------------------------------------
// End-to-end against REAL loopback tonic mocks through the UNMODIFIED bridge transport
// ---------------------------------------------------------------------------

#[tokio::test]
async fn pkg147_delayed_fork_reproduces_primary_getserviceinfo_timeout_symptom() {
    // Real loopback tonic LedgerService mock that ACCEPTS GetServiceInfo but answers only
    // after 8s -- strictly beyond the bridge's fixed 5s budget. This reproduces the proven
    // Primary :9002 condition (listener active, response slower than the client deadline)
    // and the recorded grpc_status=Cancelled / grpc_message=Timeout expired symptom
    // class through the UNMODIFIED VmExecutionBridge::get_service_info_grpc transport.
    let (delayed_ep, info_calls, _get_obj_calls) = spawn_pkg147_ledger_mock(8_000).await;
    let policy = ServiceInfoRetryPolicy {
        max_attempts: 1,
        success_ttl_ms: 60_000,
        failure_cooldown_ms: 10_000,
        backoff_base_ms: 5,
        backoff_max_ms: 1_000,
        jitter_fraction: 0.0,
    };
    let chain = vec![delayed_ep.clone()];
    let flight = ServiceInfoFlightState::new();
    let started = Instant::now();
    let err =
        resolve_service_info_over_chain(&chain, &policy, &flight, |endpoint: String| async move {
            VmExecutionBridge::get_service_info_grpc(&endpoint).await
        })
        .await
        .unwrap_err();
    let elapsed = started.elapsed();

    assert_eq!(
        info_calls.load(Ordering::SeqCst),
        1,
        "the delayed fork received exactly one request"
    );
    assert!(
        !matches!(err.kind(), ErrorKind::ConnectionRefused),
        "the mock was listening; failure must be timeout-class, not connect-refused: {}",
        err
    );
    let (status, message) = ParallaxForkRunner::parse_grpc_error_details(&err);
    assert!(
        status == "Cancelled" || status == "DeadlineExceeded" || status == "TimedOut",
        "expected the Primary timeout symptom class, got grpc_status={} grpc_message={}",
        status,
        message
    );
    assert!(
        message.contains("Timeout expired") || message.to_ascii_lowercase().contains("timeout"),
        "expected a timeout message, got grpc_status={} grpc_message={}",
        status,
        message
    );
    assert!(
        elapsed >= Duration::from_millis(4_900),
        "the fixed 5s client budget must actually elapse (took {:?})",
        elapsed
    );
    assert!(
        elapsed < Duration::from_secs(9),
        "failure must stay bounded (took {:?})",
        elapsed
    );
}

#[tokio::test]
async fn pkg147_delayed_primary_falls_back_to_sibling_within_bounded_budget() {
    // Primary symptom reproduction + recovery: the delayed endpoint times out once
    // (5s budget), bounded backoff runs, then the healthy sibling endpoint answers.
    let (delayed_ep, _delayed_calls, _) = spawn_pkg147_ledger_mock(8_000).await;
    let (fast_ep, fast_info_calls, _) = spawn_pkg147_ledger_mock(0).await;
    let policy = ServiceInfoRetryPolicy {
        max_attempts: 2,
        success_ttl_ms: 60_000,
        failure_cooldown_ms: 10_000,
        backoff_base_ms: 120,
        backoff_max_ms: 1_000,
        jitter_fraction: 0.0,
    };
    let chain = vec![delayed_ep.clone(), fast_ep.clone()];
    let flight = ServiceInfoFlightState::new();
    let started = Instant::now();
    let resolved =
        resolve_service_info_over_chain(&chain, &policy, &flight, |endpoint: String| async move {
            VmExecutionBridge::get_service_info_grpc(&endpoint).await
        })
        .await
        .expect("sibling endpoint fallback must recover from the delayed primary");
    let elapsed = started.elapsed();

    assert_eq!(
        resolved.endpoint, fast_ep,
        "the answering endpoint must be recorded"
    );
    assert_eq!(resolved.info.checkpoint_height, 341_905_794);
    assert_eq!(resolved.info.chain, "mainnet");
    assert_eq!(fast_info_calls.load(Ordering::SeqCst), 1);
    assert!(
        elapsed >= Duration::from_millis(4_900) && elapsed < Duration::from_secs(9),
        "one 5s timeout + one backoff + fast fallback must stay bounded (took {:?})",
        elapsed
    );
}

// ---------------------------------------------------------------------------
// Runner-level integration: the production replay path uses the resilient resolver
// ---------------------------------------------------------------------------

#[tokio::test]
async fn pkg147_parallax_runner_delegates_service_info_with_single_flight_cache() {
    let (endpoint, info_calls, _get_obj_calls) = spawn_pkg147_ledger_mock(0).await;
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
    let trace_text: &[u8] = b"Inputs:\n  Pure([1, 2])\nCommands:\n  MoveCall(0x42::pool::swap)";

    let report1 = runner
        .replay_checkpoints_with_candidate_ptb(
            "PKG147-TRACE-TEXT-1",
            Some(&["DeepBook_v3"]),
            Some(trace_text),
            None,
        )
        .await
        .expect("trace-text replay must delegate via the resilient GetServiceInfo path");
    assert!(
        report1.has_concrete_candidate_ptb(),
        "trace text must stay a concrete (delegated) candidate"
    );
    assert_eq!(report1.grpc_status(), Some("OK"));
    let msg1 = report1.grpc_message().unwrap_or_default();
    assert!(
        msg1.contains("service_info_ep="),
        "the answering endpoint must be recorded, got: {}",
        msg1
    );
    assert!(
        msg1.contains("cp=341905794"),
        "checkpoint height must be recorded, got: {}",
        msg1
    );
    assert!(msg1.contains("service_info_cached=false"));
    assert_eq!(info_calls.load(Ordering::SeqCst), 1);

    // PKG-147 core regression: a second replay within the TTL must NOT open another
    // connection -- previously EVERY replay fetched GetServiceInfo independently.
    let report2 = runner
        .replay_checkpoints_with_candidate_ptb(
            "PKG147-TRACE-TEXT-2",
            Some(&["DeepBook_v3"]),
            Some(trace_text),
            None,
        )
        .await
        .expect("second replay must succeed from the single-flight cache");
    assert_eq!(
        report2.grpc_status(),
        Some("CACHE_HIT"),
        "a TTL hit is cached metadata, not fresh fork-access evidence"
    );
    assert!(
        report2
            .grpc_message()
            .unwrap_or_default()
            .contains("service_info_cached=true")
    );
    assert_eq!(
        info_calls.load(Ordering::SeqCst),
        1,
        "second replay within the TTL must reuse the cached GetServiceInfo (no new connection)"
    );
}
