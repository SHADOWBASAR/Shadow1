//! PARALLAX sui-fork Checkpoint Replay & Multi-Protocol Superposition Module.
//!
//! Orchestrates isolated local forks on VM 2 (Google Cloud Run / Azure Compute Engine)
//! for multi-step dependent state replays across all 9 major Sui Move protocols:
//! - NAVI Prime (Isolated & Prime lending markets, Reserve accounting)
//! - Cetus (CLMM concentrated liquidity pools, Q64.64 tick math, checked_shlw)
//! - Suilend (Lending vaults, decimal normalization, dynamic field obligations)
//! - DeepBook v3 (Central limit order book, flash liquidity, matching locks)
//! - Scallop (Prime money market, spools, collateral isolation)
//! - Aftermath (Multi-asset AMM pools, afSUI liquid staking)
//! - Turbos (Concentrated liquidity routing, fee-on-transfer bridges)
//! - Kriya (Perpetuals & options vaults, upgrade version checks)
//! - Bucket Protocol (CDP, BUCK stablecoin, tank liquidation dust bypass)
//!
//! Strictly enforces Zero-Mock discipline:
//! - Real TCP connectivity probes (`TcpStream::connect_timeout` to :9002 / :9005).
//! - Returns explicit offline typed errors when endpoints are unreachable in live mode.
//! - Allows deterministic replay ONLY when explicit test fixtures or test_fixture_mode is active.

use chrono::Utc;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::net::ToSocketAddrs;

/// Standard Sui Mainnet gRPC Endpoint.
pub const SUI_GRPC_MAINNET_ENDPOINT: &str = "https://fullnode.mainnet.sui.io:443";

/// Standard Sui Testnet gRPC Endpoint.
pub const SUI_GRPC_TESTNET_ENDPOINT: &str = "https://fullnode.testnet.sui.io:443";

/// Internal VM 2 PARALLAX Dedicated gRPC Fork Replay Endpoint (`F-45`: live HTTP/2 Tonic `:9002` / `cp=341905794`).
pub const PARALLAX_VM2_GRPC_ENDPOINT: &str = "http://127.0.0.1:9002";

// ============================================================================
// 1. Sui gRPC Architecture Types (sui.rpc.v2.SubscriptionService)
// ============================================================================

/// Request payload for `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SubscribeCheckpointsRequest {
    pub start_checkpoint_seq: Option<u64>,
    pub end_checkpoint_seq: Option<u64>,
    pub read_mask: Option<String>,
    pub include_transactions: bool,
    pub include_events: bool,
}

/// End-of-Epoch commitment metadata streamed via Sui gRPC.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcEndOfEpochData {
    pub next_epoch: u64,
    pub next_protocol_version: u64,
    pub epoch_commitments: Vec<String>,
}

/// Checkpoint payload received from `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcCheckpointData {
    pub sequence_number: u64,
    pub epoch: u64,
    pub checkpoint_digest: String,
    pub timestamp_ms: u64,
    pub network_total_transactions: u64,
    pub transaction_digests: Vec<String>,
    pub end_of_epoch_data: Option<GrpcEndOfEpochData>,
}

/// gRPC Subscription client configuration for streaming checkpoints into PARALLAX.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SuiGrpcSubscriptionConfig {
    pub grpc_endpoint: String,
    pub channel_buffer_capacity: usize,
    pub connect_timeout_ms: u64,
    pub request_timeout_ms: u64,
    pub auth_token: Option<String>,
    pub use_tls: bool,
}

impl Default for SuiGrpcSubscriptionConfig {
    fn default() -> Self {
        Self {
            grpc_endpoint: PARALLAX_VM2_GRPC_ENDPOINT.to_string(),
            channel_buffer_capacity: 10_000,
            connect_timeout_ms: 150,
            request_timeout_ms: 30_000,
            auth_token: None,
            use_tls: false,
        }
    }
}

// ============================================================================
// 2. PARALLAX Fork Replay State & Configuration
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OracleProviderState {
    pub provider: String, // "Pyth", "Switchboard", "Supra", "xOracle"
    pub price_usd: f64,
    pub confidence_usd: f64,
    pub staleness_ms: u64,
    pub is_stale: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DynamicFieldIsolationState {
    pub parent_object_id: String,
    pub dynamic_field_count: usize,
    pub has_orphaned_keys: bool,
    pub has_type_collision: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParallaxForkConfig {
    pub vm_endpoint: String,
    pub grpc_endpoint: String,
    pub use_grpc_streaming: bool,
    pub checkpoint_start: u64,
    pub checkpoint_end: u64,
    pub simulated_oracle_lag_ms: u64,
    pub protocols: Vec<String>,
    pub oracles: Vec<String>,
    pub max_parallel_dry_runs: usize,
    pub test_fixture_mode: bool,
    pub recorded_checkpoint_fixtures: Option<Vec<GrpcCheckpointData>>,
    #[serde(default)]
    pub candidate_ptb_b64: Option<String>,
    #[serde(default)]
    pub candidate_sender: Option<String>,
}

impl Default for ParallaxForkConfig {
    fn default() -> Self {
        let default_grpc = std::env::var("SHADOW_PARALLAX_GRPC_URL")
            .ok()
            .or_else(|| std::env::var("SHADOW_PARALLAX_GRPC_ENDPOINT").ok())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| PARALLAX_VM2_GRPC_ENDPOINT.to_string());
        Self {
            vm_endpoint: "http://vm2-parallax-forks.shadow.internal:8080".to_string(),
            grpc_endpoint: default_grpc,
            use_grpc_streaming: true,
            checkpoint_start: 341_905_794,
            checkpoint_end: 341_905_804,
            simulated_oracle_lag_ms: 15_000,
            protocols: vec![
                "NAVI_Prime".to_string(),
                "Cetus_CLMM".to_string(),
                "Suilend".to_string(),
                "DeepBook_v3".to_string(),
                "Scallop".to_string(),
                "Aftermath".to_string(),
                "Turbos".to_string(),
                "Kriya".to_string(),
                "Bucket".to_string(),
            ],
            oracles: vec![
                "Pyth".to_string(),
                "Switchboard".to_string(),
                "Supra".to_string(),
                "xOracle".to_string(),
            ],
            max_parallel_dry_runs: 100,
            test_fixture_mode: false,
            recorded_checkpoint_fixtures: None,
            candidate_ptb_b64: None,
            candidate_sender: None,
        }
    }
}

// ============================================================================
// 2b. PKG-147: GetServiceInfo client resilience (single-flight / backoff / endpoint fallback)
// ============================================================================
//
// Proven root cause on Primary (PKG-147 report 2026-12-23, blocker
// "PARALLAX GetServiceInfo timeout on :9002"): every `replay_checkpoints_with_candidate_ptb`
// call issued its own `sui.rpc.v2.LedgerService/GetServiceInfo` request through
// `VmExecutionBridge::get_service_info_grpc`, which builds a FRESH Tonic endpoint + HTTP/2
// connection per call with a fixed 5s channel timeout racing a 5s outer deadline. Under
// concurrent replays (`max_parallel_dry_runs = 100`, `parallax_fut` raced against
// `co_verifier_fut` in main.rs) this produced concurrent connection storms against
// `http://127.0.0.1:9002` and the observed `grpc_status=Cancelled /
// grpc_message=Timeout expired`. The fix below is purely client-side
// (`vm_execution_bridge.rs` transport stays untouched; the deadline is NOT merely raised):
//
// 1. Single-flight: exactly ONE in-flight GetServiceInfo resolution process-wide (tokio
//    mutex gate + double-checked cache) so N concurrent replays share one request.
// 2. Bounded retry: exponential backoff with jitter, hard attempt cap, no zero-delay loops.
// 3. Endpoint fallback across the canonical local fork pair (:9002 <-> :9006) ONLY for
//    transient timeout/cancellation-class errors; the answering endpoint is recorded.
// 4. Failure cooldown: a transient total failure is replayed verbatim from cache for a
//    short cooldown instead of immediately hammering the fork again.
// 5. Cancel-safety: dropping a caller (cancelled `parallax_fut`) releases the gate
//    cleanly; the next caller resumes without deadlock or stampede.

/// Patched-control local fork endpoint (:9006), the canonical GetServiceInfo sibling
/// fallback for the default PARALLAX :9002 endpoint (mirrors the `fetch_fork_object`
/// local-fork pair; both listeners are proven active on Primary per the PKG-147 readback).
pub const PARALLAX_SERVICE_INFO_FALLBACK_9006: &str = "http://127.0.0.1:9006";

/// A resolved `LedgerService/GetServiceInfo` result plus the endpoint that actually
/// answered, so fallback resolutions stay transparent in `ParallaxReplayReport`.
#[derive(Debug, Clone)]
pub struct ResolvedServiceInfo {
    pub info: crate::vm_execution_bridge::GrpcServiceInfoResponse,
    pub endpoint: String,
    /// True only when this metadata came from the local TTL cache, not from a
    /// freshly confirmed fork response. Cached metadata is useful for planning,
    /// but is not evidence of current fork access or a replayed checkpoint.
    pub served_from_cache: bool,
}

/// Client-side retry/backoff/cache policy for one GetServiceInfo resolution.
#[derive(Debug, Clone, Copy)]
pub struct ServiceInfoRetryPolicy {
    /// Maximum total underlying fetch attempts (across all endpoints) per resolution.
    pub max_attempts: u32,
    /// How long a successful resolution stays fresh in the single-flight cache.
    pub success_ttl_ms: u64,
    /// How long a transient total failure is replayed from cache before refetching.
    pub failure_cooldown_ms: u64,
    /// Base exponential backoff delay before the second attempt.
    pub backoff_base_ms: u64,
    /// Upper bound for a single backoff delay.
    pub backoff_max_ms: u64,
    /// Bounded jitter fraction in [0.0, 1.0] applied to each backoff delay.
    pub jitter_fraction: f64,
}

impl Default for ServiceInfoRetryPolicy {
    /// Production defaults: one primary attempt plus one sibling-fallback attempt,
    /// 30s success TTL, 2s failure cooldown, 150ms->1s exponential backoff, 25% jitter.
    fn default() -> Self {
        Self {
            max_attempts: 2,
            success_ttl_ms: 30_000,
            failure_cooldown_ms: 2_000,
            backoff_base_ms: 150,
            backoff_max_ms: 1_000,
            jitter_fraction: 0.25,
        }
    }
}

/// Monotonic tick feeding the bounded backoff jitter so concurrent callers de-synchronize.
static SERVICE_INFO_JITTER_TICK: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);

/// Deterministic bounded jitter multiplier in [-fraction, +fraction] (xorshift over a
/// monotonic tick); 0.0 for non-positive fractions so tests stay fully deterministic.
fn service_info_jitter_multiplier(fraction: f64) -> f64 {
    if !(fraction > 0.0) || !fraction.is_finite() {
        return 0.0;
    }
    let tick = SERVICE_INFO_JITTER_TICK.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let mut x = tick
        .wrapping_mul(0x9E37_79B9_7F4A_7C15)
        .wrapping_add(0x2545_F491_4F6C_DD1D)
        | 1;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    let unit = ((x >> 11) as f64) / ((1u64 << 53) as f64); // [0, 1)
    (unit * 2.0 - 1.0) * fraction.min(1.0)
}

/// Exponential backoff delay before attempt `attempt` (0-based; attempt 0 never delays):
/// `base * 2^(attempt-1)` capped at `backoff_max_ms`, scaled by bounded jitter, floor 1ms.
pub fn service_info_backoff_delay_ms(attempt: u32, policy: &ServiceInfoRetryPolicy) -> u64 {
    if attempt == 0 {
        return 0;
    }
    let shift = (attempt - 1).min(6);
    let exponential = policy.backoff_base_ms.saturating_mul(1u64 << shift);
    let cap = policy.backoff_max_ms.max(1);
    let capped = exponential.min(cap).max(1);
    let jitter = service_info_jitter_multiplier(policy.jitter_fraction);
    let scaled = (capped as f64 * (1.0 + jitter)).clamp(1.0, cap as f64);
    scaled.max(1.0) as u64
}

/// Canonical GetServiceInfo endpoint chain for a configured PARALLAX endpoint:
/// - :9002 (default primary fork) additionally tries the patched-control sibling :9006;
/// - :9006 additionally tries :9002;
/// - an empty configuration mirrors `fetch_fork_object` and tries the :9002/:9006 pair;
/// - any other explicit endpoint (custom fork/tunnel) is used EXCLUSIVELY (no silent rerouting).
pub fn service_info_endpoint_chain(configured_endpoint: &str) -> Vec<String> {
    let trimmed = configured_endpoint.trim();
    let primary_9002 = PARALLAX_VM2_GRPC_ENDPOINT;
    if trimmed.is_empty() {
        return vec![
            primary_9002.to_string(),
            PARALLAX_SERVICE_INFO_FALLBACK_9006.to_string(),
        ];
    }
    if trimmed == primary_9002 {
        return vec![
            trimmed.to_string(),
            PARALLAX_SERVICE_INFO_FALLBACK_9006.to_string(),
        ];
    }
    if trimmed == PARALLAX_SERVICE_INFO_FALLBACK_9006 {
        return vec![trimmed.to_string(), primary_9002.to_string()];
    }
    vec![trimmed.to_string()]
}

/// Classifies a `get_service_info_grpc` I/O error as transient (timeout / cancellation /
/// connection class: retry with backoff and sibling fallback) or permanent (invalid
/// endpoint, permission, unsupported, ...). The Primary-observed
/// `grpc_status=Cancelled / grpc_message=Timeout expired` is transient.
pub fn service_info_error_is_transient(err: &std::io::Error) -> bool {
    match err.kind() {
        std::io::ErrorKind::InvalidInput
        | std::io::ErrorKind::InvalidData
        | std::io::ErrorKind::NotFound
        | std::io::ErrorKind::PermissionDenied
        | std::io::ErrorKind::Unsupported => false,
        std::io::ErrorKind::TimedOut
        | std::io::ErrorKind::ConnectionRefused
        | std::io::ErrorKind::ConnectionAborted
        | std::io::ErrorKind::ConnectionReset
        | std::io::ErrorKind::Interrupted
        | std::io::ErrorKind::BrokenPipe => true,
        _ => matches!(
            ParallaxForkRunner::parse_grpc_error_details(err).0.as_str(),
            "Cancelled" | "DeadlineExceeded" | "Unavailable" | "TimedOut"
        ),
    }
}

#[derive(Debug, Clone)]
enum ServiceInfoCacheEntry {
    Success {
        fetched_at: std::time::Instant,
        resolved: ResolvedServiceInfo,
    },
    TransientFailure {
        failed_at: std::time::Instant,
        kind: std::io::ErrorKind,
        message: String,
    },
}

/// Process-wide single-flight state for `LedgerService/GetServiceInfo`: exactly one
/// in-flight resolution (tokio mutex gate) plus a per-endpoint success-TTL /
/// transient-failure-cooldown cache. Lock poisoning is treated as a cache miss so a
/// panicked fetcher can never wedge later replays.
pub struct ServiceInfoFlightState {
    gate: tokio::sync::Mutex<()>,
    cache: std::sync::Mutex<std::collections::HashMap<String, ServiceInfoCacheEntry>>,
}

impl ServiceInfoFlightState {
    pub fn new() -> Self {
        Self {
            gate: tokio::sync::Mutex::new(()),
            cache: std::sync::Mutex::new(std::collections::HashMap::new()),
        }
    }

    fn cached_success(&self, key: &str, ttl: std::time::Duration) -> Option<ResolvedServiceInfo> {
        let cache = self.cache.lock().ok()?;
        match cache.get(key) {
            Some(ServiceInfoCacheEntry::Success {
                fetched_at,
                resolved,
            }) if fetched_at.elapsed() <= ttl => {
                let mut hit = resolved.clone();
                hit.served_from_cache = true;
                Some(hit)
            }
            _ => None,
        }
    }

    fn cached_failure(&self, key: &str, cooldown: std::time::Duration) -> Option<std::io::Error> {
        let cache = self.cache.lock().ok()?;
        match cache.get(key) {
            Some(ServiceInfoCacheEntry::TransientFailure {
                failed_at,
                kind,
                message,
            }) if failed_at.elapsed() <= cooldown => {
                Some(std::io::Error::new(*kind, message.clone()))
            }
            _ => None,
        }
    }

    fn store_success(&self, key: &str, resolved: ResolvedServiceInfo) {
        if let Ok(mut cache) = self.cache.lock() {
            cache.insert(
                key.to_string(),
                ServiceInfoCacheEntry::Success {
                    fetched_at: std::time::Instant::now(),
                    resolved,
                },
            );
        }
    }

    fn store_transient_failure(&self, key: &str, err: &std::io::Error) {
        if let Ok(mut cache) = self.cache.lock() {
            cache.insert(
                key.to_string(),
                ServiceInfoCacheEntry::TransientFailure {
                    failed_at: std::time::Instant::now(),
                    kind: err.kind(),
                    message: err.to_string(),
                },
            );
        }
    }
}

impl Default for ServiceInfoFlightState {
    fn default() -> Self {
        Self::new()
    }
}

static SERVICE_INFO_GLOBAL_FLIGHT: std::sync::OnceLock<ServiceInfoFlightState> =
    std::sync::OnceLock::new();

/// Process-wide single-flight state shared by all PARALLAX replays (PKG-147 concurrency fix).
pub fn service_info_global_flight() -> &'static ServiceInfoFlightState {
    SERVICE_INFO_GLOBAL_FLIGHT.get_or_init(ServiceInfoFlightState::new)
}

/// Resolves `LedgerService/GetServiceInfo` over `chain` (tried in order, cycled if
/// `max_attempts` exceeds the chain length) under the single-flight gate with bounded
/// exponential backoff + jitter, success-TTL caching and transient-failure cooldown.
/// `fetch` performs ONE underlying gRPC attempt per endpoint (production:
/// `VmExecutionBridge::get_service_info_grpc`; tests: injected closures).
///
/// The LAST underlying error is returned VERBATIM, so `parse_grpc_error_details` keeps
/// recording the exact `grpc_status`/`grpc_message` (e.g. the Primary-observed
/// `grpc_status=Cancelled / grpc_message=Timeout expired`) in `ParallaxReplayReport`.
/// Permanent errors never retry and never populate the failure cooldown.
pub async fn resolve_service_info_over_chain<F, Fut>(
    chain: &[String],
    policy: &ServiceInfoRetryPolicy,
    flight: &ServiceInfoFlightState,
    fetch: F,
) -> Result<ResolvedServiceInfo, std::io::Error>
where
    F: FnMut(String) -> Fut,
    F: Send,
    Fut: std::future::Future<
        Output = Result<crate::vm_execution_bridge::GrpcServiceInfoResponse, std::io::Error>,
    >,
    Fut: Send,
{
    let Some(primary) = chain.first() else {
        return Err(std::io::Error::new(
            std::io::ErrorKind::InvalidInput,
            "gRPC GetServiceInfo failed: grpc_status=InvalidArgument (3); grpc_message=empty endpoint chain",
        ));
    };
    let key = primary.trim().to_string();
    let success_ttl = std::time::Duration::from_millis(policy.success_ttl_ms);
    let failure_cooldown = std::time::Duration::from_millis(policy.failure_cooldown_ms);

    // Fast path: fresh success or cooldown-cached transient failure (no connection churn).
    if let Some(hit) = flight.cached_success(&key, success_ttl) {
        return Ok(hit);
    }
    if let Some(err) = flight.cached_failure(&key, failure_cooldown) {
        return Err(err);
    }

    // Single-flight gate: exactly one caller resolves while concurrent replays wait here.
    // Dropping a caller (cancelled `parallax_fut`) releases the gate without stampede.
    let _gate = flight.gate.lock().await;

    // Double-check after acquiring the gate: a concurrent leader may have just resolved.
    if let Some(hit) = flight.cached_success(&key, success_ttl) {
        return Ok(hit);
    }
    if let Some(err) = flight.cached_failure(&key, failure_cooldown) {
        return Err(err);
    }

    let mut fetch = fetch;
    let mut last_err: Option<std::io::Error> = None;
    let mut last_err_transient = false;
    let attempts = policy.max_attempts.max(1);
    for attempt in 0..attempts {
        let endpoint = chain[(attempt as usize) % chain.len()].clone();
        if attempt > 0 {
            let delay_ms = service_info_backoff_delay_ms(attempt, policy);
            tokio::time::sleep(std::time::Duration::from_millis(delay_ms)).await;
        }
        match fetch(endpoint.clone()).await {
            Ok(info) => {
                let resolved = ResolvedServiceInfo {
                    info,
                    endpoint,
                    served_from_cache: false,
                };
                flight.store_success(&key, resolved.clone());
                return Ok(resolved);
            }
            Err(e) => {
                last_err_transient = service_info_error_is_transient(&e);
                last_err = Some(e);
                if !last_err_transient {
                    // Permanent error: retrying or cooldown would only mask it.
                    break;
                }
            }
        }
    }
    let err = last_err.unwrap_or_else(|| {
        std::io::Error::new(
            std::io::ErrorKind::Other,
            "gRPC GetServiceInfo failed: grpc_status=Unknown (2); grpc_message=no attempt completed",
        )
    });
    if last_err_transient {
        flight.store_transient_failure(&key, &err);
    }
    Err(err)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProtocolReplayObservation {
    pub protocol: String,
    pub checkpoint_seq: u64,
    pub oracle_price_usd: f64,
    pub spot_price_usd: f64,
    pub price_divergence_pct: f64,
    pub share_ratio_delta: f64,
    pub anomalous_dust_extracted: f64,
    pub dynamic_field_check: DynamicFieldIsolationState,
    pub oracle_states: Vec<OracleProviderState>,
    pub invariant_passed: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParallaxReplayReport {
    pub mission_id: String,
    pub fork_snapshot_sha256: String,
    pub checkpoints_replayed: u64,
    pub protocols_evaluated: Vec<String>,
    pub oracles_evaluated: Vec<String>,
    pub simulated_oracle_lag_ms: u64,
    pub total_anomalous_extraction_usd: f64,
    pub observations: Vec<ProtocolReplayObservation>,
    pub reproduced_on_fork: bool,
    pub temporal_window: String,
    pub status: String,
    pub grpc_streaming_active: bool,
    pub grpc_endpoint_used: String,
    pub timestamp: String,
}

// ============================================================================
// 3. PARALLAX Fork Runner & Checkpoint Driver Implementation
// ============================================================================

/// Realistic Mainnet gas budget ceiling (`<= 50_000_000_000` MIST = 50 SUI), replacing Movy's `10^16` MIST test budget.
pub const MAX_MAINNET_GAS_BUDGET_MIST: u64 = 50_000_000_000;

/// Realistic minimum Mainnet gas fee deduction in MIST when `SUI_PROTOCOL_CONFIG_OVERRIDE_* = 0` zeroes byte/storage costs.
pub const DEFAULT_MAINNET_GAS_FEE_MIST: u64 = 5_000_000;

/// Non-zero funded local-fork sender address used whenever no explicit sender or `SHADOW_PARALLAX_SENDER`
/// is supplied (never falls back to `0x0000...0000`).
pub const DEFAULT_LOCAL_FORK_FUNDED_SENDER: &str =
    "0x000000000000000000000000000000000000000000000000000000000000cafe";

pub type ParallaxCheckpointDriver = ParallaxForkRunner;

/// Explicit encoding classification for candidate PTB payloads so raw Movy JSON seeds,
/// ASCII trace dumps, or malformed raw scalars are NEVER sent as binary BCS `TransactionData`
/// to Tonic gRPC `SimulateTransaction` (`:9002` / `:9005`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CandidatePtbEncoding {
    EmptyOrNoop,
    ValidBcsTransaction,
    MovyJsonSeed,
    MovyTraceText,
    RawScalarOrMalformedBcs,
}

/// Structured evaluation of a `MovyJsonSeed` payload (`F-40b`), capturing referenced
/// `SharedObject` IDs, `MoveCall` targets, coin/event extraction USD, and hard anti-FP rejections.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct MovyJsonSeedEvaluation {
    pub shared_object_ids: Vec<String>,
    pub move_call_targets: Vec<String>,
    pub extracted_usd: f64,
    pub rejected_reason: Option<String>,
}

/// Move function visibility parsed from `.move` sources (`PKG-61`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum MoveFunctionVisibility {
    Public,
    PublicEntry,
    Entry,
    PublicPackage,
    PublicFriend,
    Private,
}

impl MoveFunctionVisibility {
    pub fn is_callable_from_ptb(self) -> bool {
        matches!(
            self,
            MoveFunctionVisibility::Public
                | MoveFunctionVisibility::PublicEntry
                | MoveFunctionVisibility::Entry
        )
    }
}

/// Parsed Move function parameter (`PKG-61`).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct MoveParamAbi {
    pub name: String,
    pub type_str: String,
    pub is_mut_ref: bool,
    pub is_tx_context: bool,
}

/// Parsed Move function ABI signature (`PKG-61`), separating all declared Move parameters
/// from `explicit_ptb_params` (which always strips Move-VM-injected `&TxContext`/`&mut TxContext`).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct MoveFunctionAbi {
    pub module_name: String,
    pub function_name: String,
    pub visibility: MoveFunctionVisibility,
    pub type_params: Vec<String>,
    pub params: Vec<MoveParamAbi>,
    pub explicit_ptb_params: Vec<MoveParamAbi>,
    pub return_types: Vec<String>,
}

/// Typed multi-step PTB MoveCall step for ABI-guided BCS construction (`PKG-61`).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AbiPtbMoveCallStep {
    pub package_id: String,
    pub module: String,
    pub function: String,
    pub type_arguments: Vec<String>,
    /// Declared Move parameter types; any `&TxContext` / `&mut TxContext` entry is automatically stripped.
    pub param_types: Vec<String>,
    /// JSON-style PTB argument descriptors (`{"Input": 0}`, `{"Result": 0}`, `{"NestedResult": [0, 2]}`, `"GasCoin"`).
    pub arguments: Vec<serde_json::Value>,
}

impl CandidatePtbEncoding {
    pub fn as_str(&self) -> &'static str {
        match self {
            CandidatePtbEncoding::EmptyOrNoop => "empty_or_noop",
            CandidatePtbEncoding::ValidBcsTransaction => "valid_bcs_transaction",
            CandidatePtbEncoding::MovyJsonSeed => "movy_json_seed_delegated_not_raw_bcs",
            CandidatePtbEncoding::MovyTraceText => "movy_trace_text_delegated_not_raw_bcs",
            CandidatePtbEncoding::RawScalarOrMalformedBcs => "raw_scalar_or_malformed_bcs_rejected",
        }
    }
}

/// Capability and signature guard preventing struct-as-function confusion and `InvalidUsageOfPureArg` aborts.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct CapabilityGuard;

impl CapabilityGuard {
    /// Determines whether an identifier represents a Move struct, type tag, or primitive type rather than a callable function.
    pub fn is_struct_or_type_identifier(ident: &str) -> bool {
        let trimmed = ident.trim();
        if trimmed.is_empty() {
            return false;
        }
        // If it contains type parameter markers '<' or '>', it's a type expression
        if trimmed.contains('<') || trimmed.contains('>') {
            return true;
        }
        // If it starts with an uppercase ASCII char, it's a Move Struct or Type name (e.g., SUI, Pool, GlobalConfig, AdminCap)
        if trimmed
            .chars()
            .next()
            .map_or(false, |c| c.is_ascii_uppercase())
        {
            return true;
        }
        // Check for common primitive or reserved type names
        matches!(
            trimmed,
            "u8" | "u16"
                | "u32"
                | "u64"
                | "u128"
                | "u256"
                | "bool"
                | "address"
                | "signer"
                | "vector"
                | "string"
                | "ascii"
        )
    }

    /// Determines whether a string is a valid callable Move function name.
    /// In Move, function identifiers start with a lowercase letter [a-z] or underscore [_],
    /// and contain only alphanumeric chars and underscores.
    pub fn is_valid_callable_function_name(name: &str) -> bool {
        let trimmed = name.trim();
        if trimmed.is_empty() {
            return false;
        }
        if Self::is_struct_or_type_identifier(trimmed) {
            return false;
        }
        let mut chars = trimmed.chars();
        let first = chars.next().unwrap();
        if !first.is_ascii_lowercase() && first != '_' {
            return false;
        }
        chars.all(|c| c.is_ascii_alphanumeric() || c == '_')
    }

    /// Checks if a Move type string represents an administrative capability.
    pub fn is_capability_type(type_str: &str) -> bool {
        let lower = type_str.to_ascii_lowercase();
        lower.contains("cap")
            || lower.contains("capability")
            || lower.contains("admin")
            || lower.contains("owner")
            || lower.contains("authority")
    }

    /// Checks if a Move type string represents a non-primitive object or reference that cannot accept pure BCS arguments.
    pub fn is_non_primitive_ref_type(type_str: &str) -> bool {
        let trimmed = type_str.trim();
        // &TxContext is handled separately
        if trimmed.contains("TxContext") {
            return false;
        }
        // Reference to non-primitive (struct / object)
        if trimmed.starts_with('&') {
            let inner = trimmed
                .trim_start_matches('&')
                .trim_start_matches("mut")
                .trim();
            // If inner is not a primitive scalar, it's an object reference
            !matches!(
                inner,
                "u8" | "u16" | "u32" | "u64" | "u128" | "u256" | "bool" | "address"
            )
        } else {
            false
        }
    }

    /// Validates whether an input argument type can accept a `CallArg::Pure` argument.
    /// Returns Err if a pure argument is used where an object reference or capability is required.
    pub fn validate_argument_pure_compatibility(
        param_type: &str,
        is_pure_arg: bool,
    ) -> Result<(), &'static str> {
        if !is_pure_arg {
            return Ok(());
        }
        if Self::is_capability_type(param_type) {
            return Err(
                "Capability parameter requires CallArg::Object, cannot accept CallArg::Pure",
            );
        }
        if Self::is_non_primitive_ref_type(param_type) {
            return Err("Non-primitive object reference requires CallArg::Object, cannot accept CallArg::Pure");
        }
        Ok(())
    }

    /// Identifies known capability-gated functions that cannot be invoked without protocol administrative privileges.
    pub fn is_known_capability_gated_function(module: &str, function: &str) -> bool {
        let m = module.to_ascii_lowercase();
        let f = function.to_ascii_lowercase();
        f.starts_with("set_")
            || f.starts_with("update_")
            || f.starts_with("init_")
            || f.contains("admin")
            || f.contains("upgrade")
            || f.contains("pause")
            || f.contains("unpause")
            || f.contains("blacklist")
            || f.contains("whitelist")
            || f.contains("emergency")
            || (m == "app" && f == "update_borrow_fee_recipient")
            || (m == "price" && f == "get_conf")
    }
}

pub struct ParallaxForkRunner {
    config: ParallaxForkConfig,
}

impl ParallaxReplayReport {
    fn status_kv(&self, key: &str) -> Option<&str> {
        let prefix = format!("{}=", key);
        self.status
            .split(';')
            .find_map(|part| part.trim().strip_prefix(&prefix))
            .filter(|v| !v.is_empty())
    }

    /// Returns whether this replay executed a concrete non-empty candidate PTB (`has_concrete_candidate_ptb`).
    pub fn has_concrete_candidate_ptb(&self) -> bool {
        if self.status.contains("has_concrete_candidate_ptb=false") {
            return false;
        }
        self.status.contains("has_concrete_candidate_ptb=true")
            || self.status.contains("replayed_candidate_ptb")
    }

    /// Returns whether this replay evaluated a multi-protocol cross-PTB (`has_concrete_candidate_ptb() && protocols_evaluated.len() >= 2`).
    pub fn executed_cross_protocol_ptb(&self) -> bool {
        if self.status.contains("exec_cross_ptb=false") {
            return false;
        }
        self.status.contains("exec_cross_ptb=true")
            || (self.has_concrete_candidate_ptb() && self.protocols_evaluated.len() >= 2)
    }

    /// Returns the explicit BCS encoding classification recorded for the candidate PTB.
    pub fn bcs_encoding_status(&self) -> Option<&str> {
        self.status_kv("bcs_encoding_status")
    }

    /// Returns the exact gRPC status recorded during live fork interaction (never silently swallowed).
    pub fn grpc_status(&self) -> Option<&str> {
        self.status_kv("grpc_status")
    }

    /// Returns the exact gRPC error/diagnostic message recorded during live fork interaction.
    pub fn grpc_message(&self) -> Option<&str> {
        self.status_kv("grpc_message")
    }

    /// Returns the net-of-gas extracted USD value recorded by the PARALLAX fork simulation.
    pub fn net_extracted_value_usd(&self) -> f64 {
        self.total_anomalous_extraction_usd
    }

    /// Returns whether a technical E2 DoS/Abort divergence was observed on the fork without requiring `SUCCESS`.
    pub fn technical_dos_abort_observed(&self) -> bool {
        self.status.contains("technical_e2_dos_abort_observed=true")
    }

    /// Returns the exact SHA-256 (lowercase hex) over the concrete binary BCS
    /// `TransactionData` bytes this replay actually submitted to a fork
    /// execution/simulation/inspection call, when recorded via the
    /// `;candidate_ptb_sha256=<hex>` status key (`None` for delegated
    /// seed/trace encodings, rejected payloads, fixtures or malformed digest
    /// claims). This is a cryptographic binding to the exact verified PTB
    /// bytes, NOT a semantic status label: coupled-live validation compares it
    /// against the digest of the supplied PTB bytes (PKG163-PARALLAX-REVIEW-FIX).
    pub fn candidate_ptb_sha256(&self) -> Option<&str> {
        self.status_kv("candidate_ptb_sha256").filter(|v| {
            v.len() == 64
                && v.chars()
                    .all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c))
        })
    }
}

impl ParallaxForkRunner {
    pub fn new(config: ParallaxForkConfig) -> Self {
        Self { config }
    }

    /// Standard RFC-4648 base64 decoder (zero external crate dependency) for BCS transaction payloads.
    pub fn decode_base64_bcs(input: &str) -> Option<Vec<u8>> {
        let cleaned: Vec<u8> = input.bytes().filter(|b| !b.is_ascii_whitespace()).collect();
        if cleaned.is_empty() || cleaned.len() % 4 != 0 {
            return None;
        }
        fn val(b: u8) -> Option<u8> {
            match b {
                b'A'..=b'Z' => Some(b - b'A'),
                b'a'..=b'z' => Some(b - b'a' + 26),
                b'0'..=b'9' => Some(b - b'0' + 52),
                b'+' | b'-' => Some(62),
                b'/' | b'_' => Some(63),
                _ => None,
            }
        }
        let mut out = Vec::with_capacity((cleaned.len() / 4) * 3);
        for chunk in cleaned.chunks_exact(4) {
            let a = val(chunk[0])?;
            let b = val(chunk[1])?;
            out.push((a << 2) | (b >> 4));
            if chunk[2] != b'=' {
                let c = val(chunk[2])?;
                out.push((b << 4) | (c >> 2));
                if chunk[3] != b'=' {
                    let d = val(chunk[3])?;
                    out.push((c << 6) | d);
                }
            } else if chunk[3] != b'=' {
                return None;
            }
        }
        if out.is_empty() {
            None
        } else {
            Some(out)
        }
    }

    /// Hex decoder for explicit `tx_bcs_hex` / `raw_tx_bcs` payloads.
    pub fn decode_hex_bytes(input: &str) -> Option<Vec<u8>> {
        let trimmed = input
            .trim()
            .strip_prefix("0x")
            .or_else(|| input.trim().strip_prefix("0X"))
            .unwrap_or(input.trim());
        if trimmed.is_empty() || trimmed.len() % 2 != 0 {
            return None;
        }
        let mut out = Vec::with_capacity(trimmed.len() / 2);
        let bytes = trimmed.as_bytes();
        for pair in bytes.chunks_exact(2) {
            let hi = (pair[0] as char).to_digit(16)?;
            let lo = (pair[1] as char).to_digit(16)?;
            out.push(((hi << 4) | lo) as u8);
        }
        Some(out)
    }

    fn extract_explicit_bcs_from_json(val: &serde_json::Value) -> Option<Vec<u8>> {
        for key in ["tx_bcs_base64", "bcs_tx_base64", "transaction_bcs_base64"] {
            if let Some(s) = val.get(key).and_then(|v| v.as_str()) {
                if let Some(bytes) = Self::decode_base64_bcs(s) {
                    if !bytes.is_empty()
                        && !crate::vm_execution_bridge::VmExecutionBridge::is_raw_json_payload(
                            &bytes,
                        )
                    {
                        return Some(bytes);
                    }
                }
            }
        }
        for key in ["tx_bcs_hex", "bcs_tx_hex", "transaction_bcs_hex"] {
            if let Some(s) = val.get(key).and_then(|v| v.as_str()) {
                if let Some(bytes) = Self::decode_hex_bytes(s) {
                    if !bytes.is_empty()
                        && !crate::vm_execution_bridge::VmExecutionBridge::is_raw_json_payload(
                            &bytes,
                        )
                    {
                        return Some(bytes);
                    }
                }
            }
        }
        for key in ["bcs_tx_bytes", "raw_tx_bcs", "transaction_bcs"] {
            if let Some(arr) = val.get(key).and_then(|v| v.as_array()) {
                let bytes: Option<Vec<u8>> = arr
                    .iter()
                    .map(|n| n.as_u64().and_then(|u| u8::try_from(u).ok()))
                    .collect();
                if let Some(b) = bytes {
                    if !b.is_empty()
                        && !crate::vm_execution_bridge::VmExecutionBridge::is_raw_json_payload(&b)
                    {
                        return Some(b);
                    }
                }
            } else if let Some(s) = val.get(key).and_then(|v| v.as_str()) {
                if let Some(bytes) =
                    Self::decode_hex_bytes(s).or_else(|| Self::decode_base64_bcs(s))
                {
                    if !bytes.is_empty()
                        && !crate::vm_execution_bridge::VmExecutionBridge::is_raw_json_payload(
                            &bytes,
                        )
                    {
                        return Some(bytes);
                    }
                }
            }
        }
        None
    }

    /// Parses exact `(grpc_status, grpc_message)` from `VmExecutionBridge` I/O errors so gRPC failures
    /// are always preserved verbatim in logs and `ParallaxReplayReport`.
    pub fn parse_grpc_error_details(err: &std::io::Error) -> (String, String) {
        let raw = err.to_string().replace(['\r', '\n', ';'], " ");
        let status = if let Some(idx) = raw.find("grpc_status=") {
            let rest = &raw[idx + "grpc_status=".len()..];
            rest.split_whitespace()
                .next()
                .unwrap_or("Unknown")
                .trim_matches(|c: char| c == ',' || c == ':')
                .to_string()
        } else {
            format!("{:?}", err.kind())
        };
        let message = if let Some(idx) = raw.find("grpc_message=") {
            let msg = raw[idx + "grpc_message=".len()..].trim();
            if msg.is_empty() {
                raw.trim().to_string()
            } else {
                msg.to_string()
            }
        } else {
            raw.trim().to_string()
        };
        (status, message.chars().take(240).collect())
    }

    /// Enforces a realistic Mainnet gas budget ceiling (`<= 50_000_000_000` MIST = 50 SUI).
    pub fn enforce_mainnet_gas_budget_ceiling(requested_gas_budget_mist: u64) -> u64 {
        if requested_gas_budget_mist == 0 {
            50_000_000
        } else {
            requested_gas_budget_mist.min(MAX_MAINNET_GAS_BUDGET_MIST)
        }
    }

    /// Computes `net_extracted_value_usd` after deducting realistic Mainnet gas fees in MIST,
    /// compensating for `movy-sui` (`SUI_PROTOCOL_CONFIG_OVERRIDE_* = 0`) zeroed byte/storage gas costs
    /// and `ProceedsOracle` skipping `GasCoin` on `Success` (`G09`, `F10`).
    pub fn compute_net_extracted_value_usd(
        gross_extracted_usd: f64,
        gas_computation_cost_mist: u64,
        gas_storage_cost_mist: u64,
        gas_storage_rebate_mist: u64,
        sui_price_usd: f64,
    ) -> f64 {
        if !gross_extracted_usd.is_finite() || gross_extracted_usd <= 0.0 {
            return 0.0;
        }
        let observed_net_gas_mist = gas_computation_cost_mist
            .saturating_add(gas_storage_cost_mist)
            .saturating_sub(gas_storage_rebate_mist);
        let realistic_gas_mist = observed_net_gas_mist.max(DEFAULT_MAINNET_GAS_FEE_MIST);
        let eff_sui_price = if sui_price_usd.is_finite() && sui_price_usd > 0.0 {
            sui_price_usd
        } else {
            2.15
        };
        let gas_fee_usd = (realistic_gas_mist as f64 / 1_000_000_000.0) * eff_sui_price;
        (gross_extracted_usd - gas_fee_usd).max(0.0)
    }

    /// Detects whether candidate PTB bytes are absent or represent an empty no-op PTB (`commands: []`).
    pub fn is_noop_or_empty_candidate_ptb(candidate_ptb_bcs: Option<&[u8]>) -> bool {
        let Some(bytes) = candidate_ptb_bcs else {
            return true;
        };
        if bytes.is_empty() || bytes.iter().all(|b| *b == 0) {
            return true;
        }
        if let Ok(text) = std::str::from_utf8(bytes) {
            let trimmed = text.trim();
            if trimmed.is_empty() || trimmed == "{}" || trimmed == "[]" {
                return true;
            }
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(trimmed) {
                let cmds_opt = val
                    .get("commands")
                    .or_else(|| val.pointer("/sequence/commands"))
                    .and_then(|v| v.as_array());
                if let Some(cmds) = cmds_opt {
                    if cmds.is_empty() {
                        return true;
                    }
                }
            }
            let compact: String = trimmed.chars().filter(|c| !c.is_whitespace()).collect();
            if compact.contains("\"commands\":[]") {
                return true;
            }
        }
        false
    }

    /// Returns `true` when `bytes` consists exclusively of printable ASCII / UTF-8 text (e.g.,
    /// Movy human-readable `Inputs:`/`Commands:` trace dumps or `"candidate_ptb_..."` labels)
    /// rather than binary BCS bytes.
    pub fn is_printable_ascii_text(bytes: &[u8]) -> bool {
        if bytes.is_empty() {
            return false;
        }
        std::str::from_utf8(bytes).is_ok()
            && bytes
                .iter()
                .all(|&b| matches!(b, b'\n' | b'\r' | b'\t' | 0x20..=0x7E))
    }

    /// Strict structural check for BCS-serialized Sui `TransactionData::V1`
    /// (`ProgrammableTransaction`): variant `0x00` (`TransactionData::V1`), kind `0x00`
    /// (`TransactionKind::ProgrammableTransaction`), length `>= 50` bytes (sender 32B + gas ref
    /// + gas price + gas budget + inputs/commands ULEB128), and non-ASCII binary content.
    pub fn is_structural_transaction_data_v1(bytes: &[u8]) -> bool {
        bytes.len() >= 50
            && bytes[0] == 0x00
            && bytes[1] == 0x00
            && !Self::is_printable_ascii_text(bytes)
    }

    /// Classifies candidate PTB bytes strictly into `EmptyOrNoop`, `ValidBcsTransaction`,
    /// `MovyJsonSeed`, `MovyTraceText`, or `RawScalarOrMalformedBcs` so raw JSON crash text,
    /// human-readable Movy traces (`Inputs:`/`Commands:`), `"candidate_ptb_*"` labels, and
    /// 16B/32B raw SMT scalar witnesses are NEVER sent as binary BCS to Tonic gRPC `:9002`/`:9005`.
    pub fn classify_candidate_ptb(
        candidate_ptb_bcs: Option<&[u8]>,
    ) -> (Vec<u8>, CandidatePtbEncoding) {
        if Self::is_noop_or_empty_candidate_ptb(candidate_ptb_bcs) {
            return (Vec::new(), CandidatePtbEncoding::EmptyOrNoop);
        }
        let bytes = candidate_ptb_bcs.unwrap_or_default();
        if crate::vm_execution_bridge::VmExecutionBridge::is_raw_json_payload(bytes) {
            if let Ok(val) = serde_json::from_slice::<serde_json::Value>(bytes) {
                if let Some(explicit_bcs) = Self::extract_explicit_bcs_from_json(&val) {
                    if !explicit_bcs.is_empty() && !Self::is_printable_ascii_text(&explicit_bcs) {
                        return (explicit_bcs, CandidatePtbEncoding::ValidBcsTransaction);
                    }
                }
            }
            return (bytes.to_vec(), CandidatePtbEncoding::MovyJsonSeed);
        }
        if Self::is_printable_ascii_text(bytes) {
            return (bytes.to_vec(), CandidatePtbEncoding::MovyTraceText);
        }
        // Reject raw SMT scalar dumps (e.g. 32-byte u256 or 16-byte u128), tiny fragments (< 4 bytes),
        // or full-size (>= 50 byte) binary blobs that lack the TransactionData::V1 [0x00, 0x00] header.
        if bytes.len() < 4
            || bytes.len() == 16
            || bytes.len() == 32
            || (bytes.len() >= 50 && !(bytes[0] == 0x00 && bytes[1] == 0x00))
        {
            return (
                bytes.to_vec(),
                CandidatePtbEncoding::RawScalarOrMalformedBcs,
            );
        }
        (bytes.to_vec(), CandidatePtbEncoding::ValidBcsTransaction)
    }

    /// Strict production variant of `classify_candidate_ptb` that additionally enforces
    /// `is_structural_transaction_data_v1` (`>= 50` bytes starting with `[0x00, 0x00]`).
    pub fn classify_candidate_ptb_strict(
        candidate_ptb_bcs: Option<&[u8]>,
    ) -> (Vec<u8>, CandidatePtbEncoding) {
        let (bytes, kind) = Self::classify_candidate_ptb(candidate_ptb_bcs);
        if kind == CandidatePtbEncoding::ValidBcsTransaction
            && !Self::is_structural_transaction_data_v1(&bytes)
        {
            return (bytes, CandidatePtbEncoding::RawScalarOrMalformedBcs);
        }
        (bytes, kind)
    }

    /// Builds candidate PTB bytes and explicitly records `has_concrete_candidate_ptb: bool` (`G10`, `F10`).
    /// Never fabricates a no-op empty PTB (`commands: []`) or accepts raw SMT scalars as a concrete PTB.
    /// Note: callers invoking Tonic gRPC MUST check `classify_candidate_ptb` so raw Movy JSON seeds
    /// and Movy trace text are delegated away from binary BCS `SimulateTransaction`.
    pub fn build_candidate_ptb_bcs(candidate_ptb_bcs: Option<&[u8]>) -> (Vec<u8>, bool) {
        let (bytes, kind) = Self::classify_candidate_ptb(candidate_ptb_bcs);
        match kind {
            CandidatePtbEncoding::EmptyOrNoop | CandidatePtbEncoding::RawScalarOrMalformedBcs => {
                (Vec::new(), false)
            }
            CandidatePtbEncoding::ValidBcsTransaction
            | CandidatePtbEncoding::MovyJsonSeed
            | CandidatePtbEncoding::MovyTraceText => (bytes, true),
        }
    }

    /// Extracts concrete candidate payload bytes from a Movy crash JSON (`crashes/*.json`)
    /// or `TreeTraceSnapshot` (`/dev/shm/shadow_ipc/tree_traces/*.tree.json`) when non-empty commands exist (`G10`).
    /// Prefers embedded binary BCS fields (`tx_bcs_base64` / `tx_bcs_hex` / `bcs_tx_bytes`) when present;
    /// otherwise returns the Movy JSON seed which `classify_candidate_ptb` routes away from raw BCS gRPC.
    pub fn extract_movy_crash_ptb_bcs(seed_or_trace_json: &str) -> Option<Vec<u8>> {
        let val: serde_json::Value = serde_json::from_str(seed_or_trace_json).ok()?;
        if let Some(bcs_bytes) = Self::extract_explicit_bcs_from_json(&val) {
            return Some(bcs_bytes);
        }
        if let Some(cmds) = val
            .pointer("/sequence/commands")
            .or_else(|| val.get("commands"))
            .and_then(|v| v.as_array())
        {
            if !cmds.is_empty() {
                return serde_json::to_vec(&val).ok();
            }
        }
        if let Some(seq_str) = val.get("sequence").and_then(|v| v.as_str()) {
            let trimmed = seq_str.trim();
            if !trimmed.is_empty() && !trimmed.contains("commands: []") {
                return Some(trimmed.as_bytes().to_vec());
            }
        }
        None
    }

    /// Probes TCP socket reachability with a 150ms timeout.
    pub fn probe_endpoint_reachability(endpoint: &str, timeout_ms: u64) -> bool {
        let clean = endpoint
            .trim_start_matches("http://")
            .trim_start_matches("https://");
        let host_port = clean.split('/').next().unwrap_or(clean);

        if let Ok(mut addrs) = host_port.to_socket_addrs() {
            if let Some(addr) = addrs.next() {
                return std::net::TcpStream::connect_timeout(
                    &addr,
                    std::time::Duration::from_millis(timeout_ms),
                )
                .is_ok();
            }
        }
        false
    }

    /// Extracts oracle pull states from observation set.
    pub fn extract_oracle_pull_states(
        observations: &[ProtocolReplayObservation],
    ) -> Vec<OracleProviderState> {
        let mut states = Vec::new();
        for obs in observations {
            states.extend(obs.oracle_states.clone());
        }
        states
    }

    /// Connects to `sui.rpc.v2.SubscriptionService` via native Tonic HTTP/2 gRPC and streams checkpoints.
    /// If endpoint is unreachable and no recorded fixtures exist, returns an explicit offline error.
    pub async fn subscribe_checkpoints_grpc(
        &self,
        request: SubscribeCheckpointsRequest,
    ) -> Result<Vec<GrpcCheckpointData>, String> {
        if let Some(ref fixtures) = self.config.recorded_checkpoint_fixtures {
            return Ok(fixtures.clone());
        }

        let start_seq = request
            .start_checkpoint_seq
            .unwrap_or(self.config.checkpoint_start);
        let end_seq = request.end_checkpoint_seq.unwrap_or(start_seq + 10);
        let count = (end_seq.saturating_sub(start_seq) + 1) as usize;

        // Native Tonic HTTP/2 streaming call against PARALLAX :9002 / :9005
        let events =
            crate::vm_execution_bridge::VmExecutionBridge::subscribe_checkpoints_grpc_stream(
                &self.config.grpc_endpoint,
                start_seq,
                count,
            )
            .await
            .map_err(|e| {
                format!(
                    "Offline: PARALLAX gRPC endpoint {} failed: {}",
                    self.config.grpc_endpoint, e
                )
            })?;

        let streamed_checkpoints = events
            .into_iter()
            .map(|evt| GrpcCheckpointData {
                sequence_number: evt.sequence_number,
                epoch: evt.epoch,
                checkpoint_digest: evt.checkpoint_digest,
                timestamp_ms: evt.timestamp_ms,
                network_total_transactions: evt.transaction_count as u64,
                transaction_digests: Vec::new(),
                end_of_epoch_data: None,
            })
            .collect();

        Ok(streamed_checkpoints)
    }

    /// Maps a protocol or oracle identifier to matching verified Mainnet shared objects from
    /// `UnifiedFrameworkController::verified_mainnet_shared_objects()`, falling back to Clock `0x6`.
    pub fn resolve_protocol_shared_objects(protocol: &str) -> Vec<(&'static str, &'static str)> {
        const CLOCK_ID: &str = "0x0000000000000000000000000000000000000000000000000000000000000006";
        let norm = protocol.trim().to_ascii_lowercase();
        let catalog =
            crate::framework_adapters::UnifiedFrameworkController::verified_mainnet_shared_objects(
            );
        let prefix = if norm.contains("cetus") {
            Some("cetus_")
        } else if norm.contains("deepbook") {
            Some("deepbook_")
        } else if norm.contains("scallop") {
            Some("scallop_")
        } else if norm.contains("suilend") {
            Some("suilend_")
        } else if norm.contains("navi") {
            Some("navi_")
        } else if norm.contains("pyth") {
            Some("pyth_")
        } else if norm.contains("wormhole") {
            Some("wormhole_")
        } else if norm.contains("xoracle") || norm.contains("x_oracle") {
            Some("x_oracle_")
        } else {
            None
        };

        let mut matched: Vec<(&'static str, &'static str)> = prefix
            .map(|pfx| {
                catalog
                    .iter()
                    .copied()
                    .filter(|(label, _)| label.starts_with(pfx))
                    .collect()
            })
            .unwrap_or_default();

        if matched.is_empty() {
            matched.push(("sui_clock", CLOCK_ID));
        }
        matched
    }

    fn parse_u64_json(val: &serde_json::Value) -> Option<u64> {
        val.as_u64()
            .or_else(|| val.as_str().and_then(|s| s.trim().parse::<u64>().ok()))
    }

    fn parse_f64_json(val: &serde_json::Value) -> Option<f64> {
        val.as_f64()
            .or_else(|| val.as_u64().map(|u| u as f64))
            .or_else(|| val.as_str().and_then(|s| s.trim().parse::<f64>().ok()))
    }

    /// Extracts `(version_or_lamport, dynamic_field_count)` from either GraphQL `checkpoint_full`
    /// object JSON or `sui_getObject` JSON-RPC response payloads.
    pub fn extract_fork_object_telemetry(obj_json: &serde_json::Value) -> (Option<u64>, usize) {
        let version = [
            "/version",
            "/result/data/version",
            "/asMoveObject/version",
            "/lamport_version",
            "/result/data/lamport_version",
        ]
        .iter()
        .find_map(|ptr| obj_json.pointer(ptr).and_then(Self::parse_u64_json));

        let df_count = if let Some(nodes) = obj_json
            .pointer("/dynamicFields/nodes")
            .and_then(|v| v.as_array())
        {
            nodes.len()
        } else if let Some(dfs) = obj_json
            .pointer("/dynamic_fields")
            .and_then(|v| v.as_array())
        {
            dfs.len()
        } else if let Some(sz) = obj_json
            .pointer("/result/data/content/fields/size")
            .or_else(|| obj_json.pointer("/asMoveObject/contents/json/size"))
            .and_then(Self::parse_u64_json)
        {
            sz as usize
        } else if let Some(fields) = obj_json
            .pointer("/result/data/content/fields")
            .and_then(|v| v.as_object())
        {
            fields
                .values()
                .filter_map(|v| v.pointer("/fields/size").and_then(Self::parse_u64_json))
                .map(|n| n as usize)
                .sum()
        } else {
            0
        };

        (version, df_count)
    }

    fn extract_clock_timestamp_ms_from_json(obj_json: &serde_json::Value) -> Option<u64> {
        [
            "/result/data/content/fields/timestamp_ms",
            "/asMoveObject/contents/json/timestamp_ms",
            "/content/fields/timestamp_ms",
            "/json/timestamp_ms",
            "/fields/timestamp_ms",
        ]
        .iter()
        .find_map(|ptr| obj_json.pointer(ptr).and_then(Self::parse_u64_json))
    }

    /// Parses a raw 149-byte BCS `PriceInfoObject` buffer into `(price_usd, conf_usd, Some(publish_time_ms))`.
    pub fn extract_oracle_fields_from_bcs_149(raw: &[u8]) -> Option<(f64, f64, u64)> {
        if raw.len() != 149 || raw[48] != 32 {
            return None;
        }
        let arrival = u64::from_le_bytes(raw[32..40].try_into().ok()?);
        let attestation = u64::from_le_bytes(raw[40..48].try_into().ok()?);
        let price_negative = raw[81];
        let magnitude = u64::from_le_bytes(raw[82..90].try_into().ok()?);
        let conf_mag = u64::from_le_bytes(raw[90..98].try_into().ok()?);
        let expo_negative = raw[98];
        let exponent = u64::from_le_bytes(raw[99..107].try_into().ok()?);
        let timestamp = u64::from_le_bytes(raw[107..115].try_into().ok()?);
        if price_negative != 0
            || (expo_negative != 0 && expo_negative != 1)
            || exponent > 24
            || magnitude == 0
            || timestamp == 0
            || arrival < timestamp
            || attestation < timestamp
        {
            return None;
        }
        let exp_i32 = exponent as i32;
        let scale = 10_f64.powi(if expo_negative == 1 {
            -exp_i32
        } else {
            exp_i32
        });
        let price = (magnitude as f64) * scale;
        let conf = (conf_mag as f64) * scale;
        if !price.is_finite() || price <= 0.0 {
            return None;
        }
        Some((price, conf.max(0.0), timestamp.saturating_mul(1000)))
    }

    fn extract_oracle_fields_from_json(obj_json: &serde_json::Value) -> (f64, f64, Option<u64>) {
        if let Some(hex_bcs) = obj_json
            .pointer("/bcs_hex")
            .or_else(|| obj_json.pointer("/contents_bcs_hex"))
            .and_then(|v| v.as_str())
        {
            let clean = hex_bcs.trim_start_matches("0x");
            if clean.len() == 298 {
                let mut buf = Vec::with_capacity(149);
                for idx in (0..298).step_by(2) {
                    if let Ok(b) = u8::from_str_radix(&clean[idx..idx + 2], 16) {
                        buf.push(b);
                    }
                }
                if let Some((p, c, ts_ms)) = Self::extract_oracle_fields_from_bcs_149(&buf) {
                    return (p, c, Some(ts_ms));
                }
            }
        }
        let fields = obj_json
            .pointer("/result/data/content/fields")
            .or_else(|| obj_json.pointer("/asMoveObject/contents/json"))
            .or_else(|| obj_json.pointer("/content/fields"))
            .or_else(|| obj_json.pointer("/json"));
        let Some(f) = fields else {
            return (0.0, 0.0, None);
        };
        // Support nested Sui Mainnet Pyth PriceInfoObject JSON structure:
        // price_info.price_feed.price.{price.{magnitude,negative}, conf, expo.{magnitude,negative}, timestamp}
        if let Some(pyth_price) = f.pointer("/price_info/price_feed/price") {
            let mag = pyth_price
                .pointer("/price/magnitude")
                .and_then(Self::parse_f64_json)
                .unwrap_or(0.0);
            let expo_mag = pyth_price
                .pointer("/expo/magnitude")
                .and_then(Self::parse_u64_json)
                .unwrap_or(0) as i32;
            let expo_neg = pyth_price
                .pointer("/expo/negative")
                .and_then(|v| v.as_bool())
                .unwrap_or(true);
            let scale = 10_f64.powi(if expo_neg { -expo_mag } else { expo_mag });
            let price = if mag.is_finite() && mag > 0.0 {
                mag * scale
            } else {
                0.0
            };
            let conf_raw = pyth_price
                .get("conf")
                .and_then(Self::parse_f64_json)
                .unwrap_or(0.0);
            let conf = if conf_raw.is_finite() && conf_raw >= 0.0 {
                conf_raw * scale
            } else {
                0.0
            };
            let pub_ms = pyth_price
                .get("timestamp")
                .and_then(Self::parse_u64_json)
                .map(|t| {
                    if t < 10_000_000_000 {
                        t.saturating_mul(1000)
                    } else {
                        t
                    }
                });
            if price > 0.0 || pub_ms.is_some() {
                return (price, conf, pub_ms);
            }
        }
        let price = f
            .get("price_usd")
            .or_else(|| f.get("price"))
            .and_then(Self::parse_f64_json)
            .filter(|v| v.is_finite() && *v > 0.0)
            .unwrap_or(0.0);
        let conf = f
            .get("confidence_usd")
            .or_else(|| f.get("conf"))
            .and_then(Self::parse_f64_json)
            .filter(|v| v.is_finite() && *v >= 0.0)
            .unwrap_or(0.0);
        let pub_ms = f
            .get("publish_time_ms")
            .or_else(|| f.get("timestamp_ms"))
            .or_else(|| f.get("publish_time"))
            .and_then(Self::parse_u64_json)
            .map(|t| {
                if t < 10_000_000_000 {
                    t.saturating_mul(1000)
                } else {
                    t
                }
            });
        (price, conf, pub_ms)
    }

    /// Returns `true` if `addr` is empty or decodes to the all-zero Sui address (`0x0`).
    pub fn is_zero_sui_address(addr: &str) -> bool {
        match Self::decode_sui_address_32(addr) {
            Some(bytes) => bytes.iter().all(|&b| b == 0),
            None => true,
        }
    }

    /// Resolves a non-zero funded local-fork sender address:
    /// 1. Explicit non-zero sender argument/config/seed field.
    /// 2. `SHADOW_PARALLAX_SENDER` environment variable (if valid and non-zero).
    /// 3. `DEFAULT_LOCAL_FORK_FUNDED_SENDER` (never `0x0000...0000`).
    pub fn resolve_funded_fork_sender(explicit: Option<&str>) -> String {
        if let Some(s) = explicit.map(str::trim).filter(|s| !s.is_empty()) {
            if !Self::is_zero_sui_address(s) {
                return s.to_string();
            }
        }
        if let Ok(env_sender) = std::env::var("SHADOW_PARALLAX_SENDER") {
            let trimmed = env_sender.trim();
            if !trimmed.is_empty() && !Self::is_zero_sui_address(trimmed) {
                return trimmed.to_string();
            }
        }
        DEFAULT_LOCAL_FORK_FUNDED_SENDER.to_string()
    }

    /// Classifies whether a non-`SUCCESS` execution outcome represents a genuine technical E2
    /// DoS / arithmetic / abort divergence (without requiring `execution_status == "SUCCESS"`),
    /// rejecting benign admin/version/pause guards and coupled patched-control echoes.
    pub fn classify_dos_or_abort_divergence(
        unpatched_status: &str,
        unpatched_error: Option<&str>,
        patched_status: Option<&str>,
        patched_error: Option<&str>,
    ) -> bool {
        let u_status = unpatched_status.trim().to_ascii_uppercase();
        if u_status.is_empty() || u_status == "SUCCESS" || u_status == "UNKNOWN" {
            return false;
        }
        let u_err = unpatched_error.unwrap_or("").trim().to_ascii_lowercase();
        const BENIGN_GUARD_MARKERS: &[&str] = &[
            "checked_package_version",
            "e_not_admin",
            "enotadmin",
            "e_unauthorized",
            "unauthorized",
            "e_paused",
            "epaused",
            "e_wrong_version",
            "invalid_owner",
            "invalid_sender",
        ];
        if BENIGN_GUARD_MARKERS.iter().any(|m| u_err.contains(m)) {
            return false;
        }
        const TECHNICAL_ABORT_MARKERS: &[&str] = &[
            "failure",
            "abort",
            "arithmetic",
            "overflow",
            "underflow",
            "divide",
            "div_by_zero",
            "out_of_gas",
            "insufficient_gas",
            "vm_error",
            "invariant",
            "panic",
            "dos",
            "freeze",
            "execution_failure",
            "move_abort",
        ];
        let is_technical_abort = TECHNICAL_ABORT_MARKERS
            .iter()
            .any(|m| u_status.to_ascii_lowercase().contains(m) || u_err.contains(m));
        if !is_technical_abort {
            return false;
        }
        if let Some(p_status_raw) = patched_status {
            let p_status = p_status_raw.trim().to_ascii_uppercase();
            if p_status == "SUCCESS" {
                return true;
            }
            let p_err = patched_error.unwrap_or("").trim().to_ascii_lowercase();
            // Coupled patched-negative control reproduces the exact same failure -> FALSIFIED
            if p_status == u_status && p_err == u_err {
                return false;
            }
        }
        true
    }

    /// Maps canonical Sui Mainnet coin types to `(decimals, unit_price_usd)` for real
    /// `SimulateTransaction` `balance_changes` valuation. Unknown tokens return `None` (fail-closed).
    pub fn price_coin_type_usd(coin_type: &str, sui_price_usd: f64) -> Option<(u32, f64)> {
        let sui_px = if sui_price_usd.is_finite() && sui_price_usd > 0.0 {
            sui_price_usd
        } else {
            2.15
        };
        let norm = coin_type.trim().to_ascii_lowercase();
        let leaf = norm.rsplit("::").next().unwrap_or(norm.as_str());
        match leaf {
            "sui" => Some((9, sui_px)),
            "afsui" | "hasui" | "vsui" | "stsui" => Some((9, sui_px)),
            "usdc" | "usdt" | "wusdc" | "wusdt" | "ausd" | "fdusd" => Some((6, 1.0)),
            "buck" => Some((9, 1.0)),
            "eth" | "weth" => Some((8, 2_500.0)),
            "btc" | "wbtc" | "lbtc" => Some((8, 65_000.0)),
            "deep" => Some((6, 0.10)),
            "cetus" => Some((9, 0.15)),
            "navx" => Some((9, 0.10)),
            "sca" => Some((9, 0.25)),
            _ => None,
        }
    }

    fn parse_i128_json(val: &serde_json::Value) -> Option<i128> {
        val.as_i64()
            .map(|n| n as i128)
            .or_else(|| val.as_u64().map(|n| n as i128))
            .or_else(|| val.as_str().and_then(|s| s.trim().parse::<i128>().ok()))
    }

    /// Computes genuine net USD extraction from `SimulateTransaction` `balance_changes` entries
    /// (summing signed coin deltas across the sender's portfolio priced in USD so equal-value swaps
    /// yield `$0.0`). Falls back to `extract_real_extraction_usd_from_events` ONLY when no real
    /// `balance_change` records are present, preserving unit-test backward compatibility.
    pub fn extract_net_balance_change_usd_from_events(
        events: &[serde_json::Value],
        sender: Option<&str>,
        sui_price_usd: f64,
    ) -> f64 {
        let target_sender = sender.and_then(Self::decode_sui_address_32);
        let mut saw_balance_changes = false;
        let mut net_portfolio_usd = 0.0_f64;

        for evt in events {
            let is_bc = evt.get("kind").and_then(|v| v.as_str()) == Some("balance_change")
                || (evt.get("coin_type").is_some() && evt.get("amount").is_some());
            if !is_bc {
                continue;
            }
            saw_balance_changes = true;
            if let Some(want_addr) = target_sender {
                let evt_addr = evt
                    .get("address")
                    .or_else(|| evt.get("owner"))
                    .and_then(|v| v.as_str())
                    .and_then(Self::decode_sui_address_32);
                if evt_addr != Some(want_addr) {
                    continue;
                }
            }
            let Some(coin_type) = evt
                .get("coin_type")
                .or_else(|| evt.get("coinType"))
                .and_then(|v| v.as_str())
            else {
                continue;
            };
            let Some(amount_raw) = evt.get("amount").and_then(Self::parse_i128_json) else {
                continue;
            };
            if let Some((decimals, unit_px)) = Self::price_coin_type_usd(coin_type, sui_price_usd) {
                let scale = 10_f64.powi(decimals as i32);
                let delta_usd = (amount_raw as f64 / scale) * unit_px;
                if delta_usd.is_finite() {
                    net_portfolio_usd += delta_usd;
                }
            }
        }

        if saw_balance_changes {
            return if net_portfolio_usd.is_finite() && net_portfolio_usd > 0.0 {
                net_portfolio_usd
            } else {
                0.0
            };
        }

        Self::extract_real_extraction_usd_from_events(events)
    }

    pub fn extract_real_extraction_usd_from_events(events: &[serde_json::Value]) -> f64 {
        let mut total = 0.0;
        let mut saw_balance_change = false;
        let mut bc_portfolio_usd = 0.0_f64;
        for evt in events {
            let is_bc = evt.get("kind").and_then(|v| v.as_str()) == Some("balance_change")
                || (evt.get("coin_type").is_some() && evt.get("amount").is_some());
            if is_bc {
                saw_balance_change = true;
                if let (Some(ct), Some(amt)) = (
                    evt.get("coin_type")
                        .or_else(|| evt.get("coinType"))
                        .and_then(|v| v.as_str()),
                    evt.get("amount").and_then(Self::parse_i128_json),
                ) {
                    if let Some((decimals, unit_px)) = Self::price_coin_type_usd(ct, 2.15) {
                        let delta = (amt as f64 / 10_f64.powi(decimals as i32)) * unit_px;
                        if delta.is_finite() {
                            bc_portfolio_usd += delta;
                        }
                    }
                }
                continue;
            }
            for key in [
                "anomalous_extraction_usd",
                "net_profit_usd",
                "extracted_usd",
            ] {
                if let Some(val) = evt.get(key).and_then(Self::parse_f64_json) {
                    if val.is_finite() && val > 0.0 {
                        total += val;
                    }
                }
            }
        }
        if saw_balance_change {
            return if bc_portfolio_usd.is_finite() && bc_portfolio_usd > 0.0 {
                bc_portfolio_usd
            } else {
                0.0
            };
        }
        total
    }

    /// Evaluates a `MovyJsonSeed` payload (`sequence.inputs`, `sequence.commands`, `outcome.findings`),
    /// filtering out synthetic mocks (`0x89201948...`, `complex_reentrancy_mock`, `isolated_markets`)
    /// and benign Sui stdlib `InfiniteLoopOracle` false positives (`0x1`/`0x2`, `vec_map::get_idx_opt`,
    /// `vec_set::insert`, `fixed_point32::create_from_rational`) (`F-40b`).
    pub fn evaluate_movy_json_seed_payload(raw_bytes: &[u8]) -> MovyJsonSeedEvaluation {
        let mut eval = MovyJsonSeedEvaluation::default();
        let Ok(raw_str) = std::str::from_utf8(raw_bytes) else {
            eval.rejected_reason = Some("INVALID_UTF8_MOVY_JSON_SEED".to_string());
            return eval;
        };
        let lower_raw = raw_str.to_ascii_lowercase();
        const MOCK_MARKERS: &[&str] = &[
            "0x89201948",
            "89201948d9ef1d6d4916da05a0f500d6224b0492f0ec441ec53c3048779c84d6",
            "complex_reentrancy_mock",
            "isolated_markets",
            "shadow_canary",
            "defensive_audit",
        ];
        if MOCK_MARKERS.iter().any(|m| lower_raw.contains(m)) {
            eval.rejected_reason = Some("MOCK_OR_CALIBRATION_SEED".to_string());
            return eval;
        }
        let Ok(doc) = serde_json::from_str::<serde_json::Value>(raw_str) else {
            eval.rejected_reason = Some("MALFORMED_MOVY_JSON_SEED".to_string());
            return eval;
        };

        let push_hex_obj = |out: &mut Vec<String>, s: &str| {
            let trimmed = s.trim();
            if trimmed.starts_with("0x")
                && trimmed.len() >= 3
                && trimmed[2..].chars().all(|c| c.is_ascii_hexdigit())
                && !out.iter().any(|x| x.eq_ignore_ascii_case(trimmed))
            {
                out.push(trimmed.to_string());
            }
        };

        if let Some(inputs) = doc.pointer("/sequence/inputs").and_then(|v| v.as_array()) {
            for inp in inputs {
                if let Some((variant, payload)) = Self::extract_object_input_variant(inp) {
                    match variant {
                        "SharedObject" => {
                            if let Some(id_s) = payload.get("id").and_then(|v| v.as_str()) {
                                push_hex_obj(&mut eval.shared_object_ids, id_s);
                            }
                        }
                        "ImmOrOwnedObject" | "Receiving" => {
                            if let Some(id_s) = payload
                                .as_array()
                                .and_then(|arr| arr.first())
                                .and_then(|v| v.as_str())
                                .or_else(|| {
                                    payload
                                        .get("objectId")
                                        .or_else(|| payload.get("id"))
                                        .and_then(|v| v.as_str())
                                })
                            {
                                push_hex_obj(&mut eval.shared_object_ids, id_s);
                            }
                        }
                        _ => {}
                    }
                }
                for ptr in [
                    "/SharedObject/id",
                    "/Object/SharedObject/id",
                    "/Object/ImmOrOwnedObject/0",
                    "/shared_object/id",
                    "/object_id",
                    "/id",
                ] {
                    if let Some(id_s) = inp.pointer(ptr).and_then(|v| v.as_str()) {
                        push_hex_obj(&mut eval.shared_object_ids, id_s);
                    }
                }
            }
        }

        if let Some(cmds) = doc
            .pointer("/sequence/commands")
            .or_else(|| doc.get("commands"))
            .and_then(|v| v.as_array())
        {
            for cmd in cmds {
                // F-41: Support both Sui JSON `{"MoveCall": {package, module, function}}`
                // and Movy/AutoCombo `{"Call": {module_id, module_name, function}}` schemas.
                let mc = cmd
                    .get("MoveCall")
                    .or_else(|| cmd.get("Call"))
                    .or_else(|| cmd.get("call"))
                    .unwrap_or(cmd);
                let (pkg, module_from_id) = match mc.get("package").or_else(|| mc.get("module_id"))
                {
                    Some(serde_json::Value::String(s)) => {
                        let trimmed = s.trim();
                        if let Some((addr, mod_part)) = trimmed.split_once("::") {
                            (addr.trim().to_string(), mod_part.trim().to_string())
                        } else {
                            (trimmed.to_string(), String::new())
                        }
                    }
                    Some(serde_json::Value::Object(mobj)) => {
                        let addr = mobj
                            .get("address")
                            .or_else(|| mobj.get("package"))
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .trim()
                            .to_string();
                        let name = mobj
                            .get("name")
                            .or_else(|| mobj.get("module_name"))
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .trim()
                            .to_string();
                        (addr, name)
                    }
                    _ => (String::new(), String::new()),
                };
                let module = mc
                    .get("module")
                    .or_else(|| mc.get("module_name"))
                    .and_then(|v| v.as_str())
                    .map(|s| s.trim().to_string())
                    .filter(|s| !s.is_empty())
                    .unwrap_or(module_from_id);
                let func = mc
                    .get("function")
                    .or_else(|| mc.get("function_name"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .trim();
                if !module.is_empty() || !func.is_empty() {
                    let target = if !pkg.is_empty() {
                        format!("{}::{}::{}", pkg, module, func)
                    } else {
                        format!("{}::{}", module, func)
                    };
                    eval.move_call_targets.push(target);
                }
            }
        }

        let is_benign_stdlib_target = |s: &str| -> bool {
            let l = s.to_ascii_lowercase();
            l.contains("vec_map::get_idx_opt")
                || l.contains("vec_set::insert")
                || l.contains("fixed_point32::create_from_rational")
                || l.contains("wit_table")
                || l.starts_with("0x1::")
                || l.starts_with("0x2::")
                || l.contains(
                    "0x0000000000000000000000000000000000000000000000000000000000000001::",
                )
                || l.contains(
                    "0x0000000000000000000000000000000000000000000000000000000000000002::",
                )
        };

        let mut events: Vec<serde_json::Value> = Vec::new();
        if let Some(top_ev) = doc.pointer("/outcome/events").and_then(|v| v.as_array()) {
            events.extend(top_ev.iter().cloned());
        }
        let mut positive_mist: i128 = 0;
        let mut negative_mist: i128 = 0;
        let mut total_findings = 0usize;
        let mut stdlib_inf_loop_findings = 0usize;

        if let Some(findings) = doc.pointer("/outcome/findings").and_then(|v| v.as_array()) {
            for f in findings {
                total_findings += 1;
                let f_str = f.to_string();
                let f_lc = f_str.to_ascii_lowercase();
                let is_inf_loop =
                    f_lc.contains("infinitelooporacle") || f_lc.contains("infinite_loop");
                let hits_stdlib = is_benign_stdlib_target(&f_lc)
                    || (!eval.move_call_targets.is_empty()
                        && eval
                            .move_call_targets
                            .iter()
                            .all(|t| is_benign_stdlib_target(t)));
                if is_inf_loop && hits_stdlib {
                    stdlib_inf_loop_findings += 1;
                    continue;
                }
                if let Some(ev_arr) = f.pointer("/extra/events").and_then(|v| v.as_array()) {
                    events.extend(ev_arr.iter().cloned());
                }
                if let Some(bcs) = f
                    .pointer("/extra/balance_changes")
                    .and_then(|v| v.as_array())
                {
                    for bc in bcs {
                        let amt = bc
                            .get("amount")
                            .and_then(|v| {
                                v.as_i64()
                                    .map(|n| n as i128)
                                    .or_else(|| v.as_str().and_then(|s| s.parse::<i128>().ok()))
                            })
                            .unwrap_or(0);
                        if amt > 0 {
                            positive_mist = positive_mist.saturating_add(amt);
                        } else if amt < 0 {
                            negative_mist = negative_mist.saturating_add(amt.saturating_abs());
                        }
                    }
                }
            }
        }

        if total_findings > 0 && stdlib_inf_loop_findings == total_findings {
            eval.rejected_reason = Some("STDLIB_INFINITE_LOOP_FP".to_string());
            return eval;
        }
        if eval
            .move_call_targets
            .iter()
            .all(|t| is_benign_stdlib_target(t))
            && !eval.move_call_targets.is_empty()
            && lower_raw.contains("infiniteloop")
        {
            eval.rejected_reason = Some("STDLIB_INFINITE_LOOP_FP".to_string());
            return eval;
        }

        let event_usd = Self::extract_real_extraction_usd_from_events(&events);
        let net_mist = positive_mist.saturating_sub(negative_mist);
        let mist_usd = if net_mist > 0 {
            (net_mist as f64 / 1_000_000_000.0) * 2.15
        } else {
            0.0
        };
        eval.extracted_usd = event_usd.max(mist_usd);
        eval
    }

    fn encode_bcs_uleb128(mut value: u64, out: &mut Vec<u8>) {
        loop {
            let mut byte = (value & 0x7f) as u8;
            value >>= 7;
            if value != 0 {
                byte |= 0x80;
            }
            out.push(byte);
            if value == 0 {
                break;
            }
        }
    }

    fn decode_sui_address_32(raw: &str) -> Option<[u8; 32]> {
        let trimmed = raw
            .trim()
            .strip_prefix("0x")
            .or_else(|| raw.trim().strip_prefix("0X"))
            .unwrap_or(raw.trim());
        if trimmed.is_empty()
            || trimmed.len() > 64
            || !trimmed.chars().all(|c| c.is_ascii_hexdigit())
        {
            return None;
        }
        let padded = format!("{:0>64}", trimmed);
        let decoded = Self::decode_hex_bytes(&padded)?;
        if decoded.len() != 32 {
            return None;
        }
        let mut arr = [0u8; 32];
        arr.copy_from_slice(&decoded);
        Some(arr)
    }

    fn split_top_level_type_args(raw: &str) -> Vec<&str> {
        let mut out = Vec::new();
        let mut depth = 0usize;
        let mut start = 0usize;
        for (idx, ch) in raw.char_indices() {
            match ch {
                '<' => depth += 1,
                '>' => depth = depth.saturating_sub(1),
                ',' if depth == 0 => {
                    let seg = raw[start..idx].trim();
                    if !seg.is_empty() {
                        out.push(seg);
                    }
                    start = idx + 1;
                }
                _ => {}
            }
        }
        let tail = raw[start..].trim();
        if !tail.is_empty() {
            out.push(tail);
        }
        out
    }

    fn encode_type_tag_str_into(spec: &str, out: &mut Vec<u8>) -> Option<()> {
        let s = spec.trim();
        if s.is_empty() {
            return None;
        }
        match s.to_ascii_lowercase().as_str() {
            "bool" => {
                out.push(0x00);
                return Some(());
            }
            "u8" => {
                out.push(0x01);
                return Some(());
            }
            "u64" => {
                out.push(0x02);
                return Some(());
            }
            "u128" => {
                out.push(0x03);
                return Some(());
            }
            "address" => {
                out.push(0x04);
                return Some(());
            }
            "signer" => {
                out.push(0x05);
                return Some(());
            }
            "u16" => {
                out.push(0x08);
                return Some(());
            }
            "u32" => {
                out.push(0x09);
                return Some(());
            }
            "u256" => {
                out.push(0x0a);
                return Some(());
            }
            _ => {}
        }
        if s.len() > 8 && s[..7].eq_ignore_ascii_case("vector<") && s.ends_with('>') {
            let inner = &s[7..s.len() - 1];
            out.push(0x06); // TypeTag::Vector
            return Self::encode_type_tag_str_into(inner, out);
        }
        // StructTag: `address::module::Name` or `address::module::Name<T1, T2, ...>`
        let (head, type_args_str) = if let Some(lt) = s.find('<') {
            if !s.ends_with('>') {
                return None;
            }
            (&s[..lt], Some(&s[lt + 1..s.len() - 1]))
        } else {
            (s, None)
        };
        let mut parts = head.split("::");
        let addr_str = parts.next()?.trim();
        let mod_name = parts.next()?.trim();
        let struct_name = parts.next()?.trim();
        if parts.next().is_some() || mod_name.is_empty() || struct_name.is_empty() {
            return None;
        }
        let addr_bytes = Self::decode_sui_address_32(addr_str)?;
        out.push(0x07); // TypeTag::Struct
        out.extend_from_slice(&addr_bytes);
        Self::encode_bcs_uleb128(mod_name.len() as u64, out);
        out.extend_from_slice(mod_name.as_bytes());
        Self::encode_bcs_uleb128(struct_name.len() as u64, out);
        out.extend_from_slice(struct_name.as_bytes());
        let type_args = type_args_str
            .map(Self::split_top_level_type_args)
            .unwrap_or_default();
        Self::encode_bcs_uleb128(type_args.len() as u64, out);
        for arg in type_args {
            Self::encode_type_tag_str_into(arg, out)?;
        }
        Some(())
    }

    /// Parses and recursively BCS-encodes a Sui Move `TypeTag` string (e.g. `0x2::coin::Coin<0x2::sui::SUI>`).
    pub fn parse_type_tag_str_to_bcs(spec: &str) -> Option<Vec<u8>> {
        let mut out = Vec::new();
        Self::encode_type_tag_str_into(spec, &mut out)?;
        Some(out)
    }

    fn encode_type_tag_json_into(val: &serde_json::Value, out: &mut Vec<u8>) -> Option<()> {
        match val {
            serde_json::Value::String(s) => Self::encode_type_tag_str_into(s, out),
            serde_json::Value::Object(map) => {
                if let Some(inner) = map.get("Vector").or_else(|| map.get("vector")) {
                    out.push(0x06);
                    return Self::encode_type_tag_json_into(inner, out);
                }
                let st = map
                    .get("Struct")
                    .or_else(|| map.get("struct"))
                    .or_else(|| {
                        if map.contains_key("address")
                            && map.contains_key("module")
                            && map.contains_key("name")
                        {
                            Some(val)
                        } else {
                            None
                        }
                    })?;
                let addr_str = st.get("address").and_then(|v| v.as_str())?;
                let mod_name = st.get("module").and_then(|v| v.as_str())?.trim();
                let struct_name = st.get("name").and_then(|v| v.as_str())?.trim();
                if mod_name.is_empty() || struct_name.is_empty() {
                    return None;
                }
                let addr_bytes = Self::decode_sui_address_32(addr_str)?;
                out.push(0x07); // TypeTag::Struct
                out.extend_from_slice(&addr_bytes);
                Self::encode_bcs_uleb128(mod_name.len() as u64, out);
                out.extend_from_slice(mod_name.as_bytes());
                Self::encode_bcs_uleb128(struct_name.len() as u64, out);
                out.extend_from_slice(struct_name.as_bytes());
                let params = st
                    .get("type_params")
                    .or_else(|| st.get("type_args"))
                    .or_else(|| st.get("type_arguments"))
                    .or_else(|| st.get("type_parameters"))
                    .or_else(|| st.get("tys"))
                    .and_then(|v| v.as_array())
                    .map(|a| a.as_slice())
                    .unwrap_or(&[]);
                Self::encode_bcs_uleb128(params.len() as u64, out);
                for p in params {
                    Self::encode_type_tag_json_into(p, out)?;
                }
                Some(())
            }
            _ => None,
        }
    }

    /// Recursively BCS-encodes a Sui Move `TypeTag` from either canonical string syntax or JSON struct form.
    pub fn parse_and_encode_type_tag_bcs(val: &serde_json::Value) -> Option<Vec<u8>> {
        let mut out = Vec::new();
        Self::encode_type_tag_json_into(val, &mut out)?;
        Some(out)
    }

    /// Strictly BCS-encodes a MoveCall `type_arguments` array in order.
    /// Fail-closed: if ANY element fails `TypeTag` parsing, returns `None` rather than
    /// silently dropping the invalid argument and shifting subsequent type parameters.
    pub fn encode_type_arguments_strict_bcs(targs: &[serde_json::Value]) -> Option<Vec<Vec<u8>>> {
        let mut encoded = Vec::with_capacity(targs.len());
        for ta in targs {
            let b = Self::parse_and_encode_type_tag_bcs(ta)?;
            encoded.push(b);
        }
        Some(encoded)
    }

    /// Returns `true` if a PTB command invokes a synthetic Movy fuzzing hook (`0xdeadbeef::*`).
    pub fn is_movy_hook_command(cmd: &serde_json::Value) -> bool {
        let mc = cmd
            .get("MoveCall")
            .or_else(|| cmd.get("Call"))
            .or_else(|| cmd.get("call"))
            .unwrap_or(cmd);
        let pkg_str = match mc.get("package").or_else(|| mc.get("module_id")) {
            Some(serde_json::Value::String(s)) => {
                s.split("::").next().unwrap_or(s).trim().to_string()
            }
            Some(serde_json::Value::Object(mobj)) => mobj
                .get("address")
                .or_else(|| mobj.get("package"))
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim()
                .to_string(),
            _ => String::new(),
        };
        if let Some(bytes) = Self::decode_sui_address_32(&pkg_str) {
            if bytes[..28].iter().all(|&b| b == 0) && bytes[28..] == [0xde, 0xad, 0xbe, 0xef] {
                return true;
            }
        }
        pkg_str.to_ascii_lowercase().contains("deadbeef")
    }

    /// Returns `true` if a PTB command is Movy's synthetic `0xdeadbeef::context::create_context`
    /// (or `new_tx_context`) hook that synthesizes a Move `&mut TxContext` value in-process.
    /// On real Sui forks (`:9002`/`:9005`), `&mut TxContext` is auto-injected by the Move VM and
    /// MUST be omitted from explicit `MoveCall.arguments` rather than aborting the whole PTB.
    pub fn is_movy_tx_context_hook_command(cmd: &serde_json::Value) -> bool {
        if !Self::is_movy_hook_command(cmd) {
            return false;
        }
        let mc = cmd
            .get("MoveCall")
            .or_else(|| cmd.get("Call"))
            .or_else(|| cmd.get("call"))
            .unwrap_or(cmd);
        let mod_name = mc
            .get("module_name")
            .or_else(|| mc.get("module"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_ascii_lowercase();
        let fn_name = mc
            .get("function")
            .or_else(|| mc.get("func"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_ascii_lowercase();
        mod_name == "context"
            && matches!(
                fn_name.as_str(),
                "create_context" | "new_tx_context" | "new_context" | "tx_context"
            )
    }

    /// Fail-closed variant of `strip_hooks_only`: removes synthetic `0xdeadbeef::*` Movy hook
    /// commands, remaps surviving `Argument::Result` / `Argument::NestedResult` command indices,
    /// strips explicit `MoveCall.arguments` referencing `0xdeadbeef::context::create_context`
    /// (because Sui Move VM auto-injects `&mut TxContext`), and returns `Err(...)` if ANY
    /// surviving command argument references any other stripped hook or out-of-range index.
    pub fn strip_hooks_only_checked(
        commands: &[serde_json::Value],
    ) -> Result<Vec<serde_json::Value>, String> {
        let mut index_map: Vec<Option<u16>> = Vec::with_capacity(commands.len());
        let mut tx_ctx_hook_indices: std::collections::HashSet<usize> =
            std::collections::HashSet::new();
        let mut kept: Vec<serde_json::Value> = Vec::new();
        for (old_idx, cmd) in commands.iter().enumerate() {
            if Self::is_movy_hook_command(cmd) {
                if Self::is_movy_tx_context_hook_command(cmd) {
                    tx_ctx_hook_indices.insert(old_idx);
                }
                index_map.push(None);
            } else {
                let new_idx = kept.len() as u16;
                index_map.push(Some(new_idx));
                kept.push(cmd.clone());
            }
        }

        let arg_references_tx_ctx_hook = |arg: &serde_json::Value| -> bool {
            if tx_ctx_hook_indices.is_empty() {
                return false;
            }
            if let Some(old_idx) = arg
                .get("Result")
                .or_else(|| arg.get("result"))
                .and_then(|v| v.as_u64())
                .map(|n| n as usize)
            {
                return tx_ctx_hook_indices.contains(&old_idx);
            }
            if let Some(nr) = arg.get("NestedResult").or_else(|| arg.get("nested_result")) {
                let old_cmd = if let Some(arr) = nr.as_array() {
                    arr.first().and_then(|v| v.as_u64()).map(|n| n as usize)
                } else if let Some(obj) = nr.as_object() {
                    obj.get("cmd")
                        .or_else(|| obj.get("command"))
                        .and_then(|v| v.as_u64())
                        .map(|n| n as usize)
                } else {
                    None
                };
                if let Some(idx) = old_cmd {
                    return tx_ctx_hook_indices.contains(&idx);
                }
            }
            false
        };

        let remap_arg = |arg: &serde_json::Value| -> Option<serde_json::Value> {
            if let Some(old_idx) = arg
                .get("Result")
                .or_else(|| arg.get("result"))
                .and_then(|v| v.as_u64())
                .map(|n| n as usize)
            {
                let new_idx = (*index_map.get(old_idx)?)?;
                return Some(serde_json::json!({ "Result": new_idx }));
            }
            if let Some(nr) = arg.get("NestedResult").or_else(|| arg.get("nested_result")) {
                let (old_cmd, sub_idx) = if let Some(arr) = nr.as_array() {
                    if arr.len() >= 2 {
                        (arr[0].as_u64()? as usize, arr[1].as_u64()? as u16)
                    } else {
                        return None;
                    }
                } else if let Some(obj) = nr.as_object() {
                    (
                        obj.get("cmd")
                            .or_else(|| obj.get("command"))
                            .and_then(|v| v.as_u64())? as usize,
                        obj.get("result")
                            .or_else(|| obj.get("index"))
                            .and_then(|v| v.as_u64())? as u16,
                    )
                } else {
                    return None;
                };
                let new_cmd = (*index_map.get(old_cmd)?)?;
                return Some(serde_json::json!({ "NestedResult": [new_cmd, sub_idx] }));
            }
            Some(arg.clone())
        };

        let remap_vec = |items: &[serde_json::Value],
                         cmd_idx: usize,
                         field: &str|
         -> Result<Vec<serde_json::Value>, String> {
            let mut out = Vec::with_capacity(items.len());
            for item in items {
                match remap_arg(item) {
                    Some(v) => out.push(v),
                    None => {
                        return Err(format!(
                            "PTB command {cmd_idx} ({field}) references stripped 0xdeadbeef hook or invalid Result index"
                        ));
                    }
                }
            }
            Ok(out)
        };

        for (cmd_idx, cmd) in kept.iter_mut().enumerate() {
            let sc_opt = if cmd.get("SplitCoins").is_some() {
                cmd.get_mut("SplitCoins")
            } else {
                cmd.get_mut("split_coins")
            };
            if let Some(sc) = sc_opt {
                if let Some(arr) = sc.as_array_mut() {
                    if let Some(first) = arr.first_mut() {
                        *first = remap_arg(first).ok_or_else(|| {
                            format!("PTB command {cmd_idx} (SplitCoins.coin) references stripped 0xdeadbeef hook or invalid Result index")
                        })?;
                    }
                    if let Some(amts) = arr.get_mut(1).and_then(|v| v.as_array_mut()) {
                        *amts = remap_vec(amts, cmd_idx, "SplitCoins.amounts")?;
                    }
                } else if let Some(obj) = sc.as_object_mut() {
                    if let Some(coin_val) = obj.get_mut("coin") {
                        *coin_val = remap_arg(coin_val).ok_or_else(|| {
                            format!("PTB command {cmd_idx} (SplitCoins.coin) references stripped 0xdeadbeef hook or invalid Result index")
                        })?;
                    }
                    if let Some(amts) = obj.get_mut("amounts").and_then(|v| v.as_array_mut()) {
                        *amts = remap_vec(amts, cmd_idx, "SplitCoins.amounts")?;
                    }
                }
                continue;
            }
            let mc_opt = if cmd.get("MergeCoins").is_some() {
                cmd.get_mut("MergeCoins")
            } else {
                cmd.get_mut("merge_coins")
            };
            if let Some(mc_obj) = mc_opt {
                if let Some(arr) = mc_obj.as_array_mut() {
                    if let Some(first) = arr.first_mut() {
                        *first = remap_arg(first).ok_or_else(|| {
                            format!("PTB command {cmd_idx} (MergeCoins.destination) references stripped 0xdeadbeef hook or invalid Result index")
                        })?;
                    }
                    if let Some(srcs) = arr.get_mut(1).and_then(|v| v.as_array_mut()) {
                        *srcs = remap_vec(srcs, cmd_idx, "MergeCoins.sources")?;
                    }
                } else if let Some(obj) = mc_obj.as_object_mut() {
                    let dst_opt = if obj.contains_key("destination") {
                        obj.get_mut("destination")
                    } else {
                        obj.get_mut("coin")
                    };
                    if let Some(dst) = dst_opt {
                        *dst = remap_arg(dst).ok_or_else(|| {
                            format!("PTB command {cmd_idx} (MergeCoins.destination) references stripped 0xdeadbeef hook or invalid Result index")
                        })?;
                    }
                    if let Some(srcs) = obj.get_mut("sources").and_then(|v| v.as_array_mut()) {
                        *srcs = remap_vec(srcs, cmd_idx, "MergeCoins.sources")?;
                    }
                }
                continue;
            }
            let tr_opt = if cmd.get("TransferObjects").is_some() {
                cmd.get_mut("TransferObjects")
            } else {
                cmd.get_mut("transfer_objects")
            };
            if let Some(tr) = tr_opt {
                if let Some(arr) = tr.as_array_mut() {
                    if let Some(objs) = arr.first_mut().and_then(|v| v.as_array_mut()) {
                        *objs = remap_vec(objs, cmd_idx, "TransferObjects.objects")?;
                    }
                    if let Some(addr) = arr.get_mut(1) {
                        *addr = remap_arg(addr).ok_or_else(|| {
                            format!("PTB command {cmd_idx} (TransferObjects.address) references stripped 0xdeadbeef hook or invalid Result index")
                        })?;
                    }
                } else if let Some(obj) = tr.as_object_mut() {
                    if let Some(objs) = obj.get_mut("objects").and_then(|v| v.as_array_mut()) {
                        *objs = remap_vec(objs, cmd_idx, "TransferObjects.objects")?;
                    }
                    if let Some(addr) = obj.get_mut("address") {
                        *addr = remap_arg(addr).ok_or_else(|| {
                            format!("PTB command {cmd_idx} (TransferObjects.address) references stripped 0xdeadbeef hook or invalid Result index")
                        })?;
                    }
                }
                continue;
            }
            let target_obj = if cmd.get("MoveCall").is_some() {
                cmd.get_mut("MoveCall")
            } else if cmd.get("Call").is_some() {
                cmd.get_mut("Call")
            } else if cmd.get("call").is_some() {
                cmd.get_mut("call")
            } else {
                Some(cmd)
            };
            if let Some(mc) = target_obj.and_then(|v| v.as_object_mut()) {
                if let Some(args_val) = mc.get_mut("arguments") {
                    if let Some(arr) = args_val.as_array() {
                        let filtered_args: Vec<serde_json::Value> = arr
                            .iter()
                            .filter(|arg| !arg_references_tx_ctx_hook(arg))
                            .cloned()
                            .collect();
                        let remapped = remap_vec(&filtered_args, cmd_idx, "MoveCall.arguments")?;
                        *args_val = serde_json::Value::Array(remapped);
                    }
                }
            }
        }
        Ok(kept)
    }

    /// Removes synthetic `0xdeadbeef::*` Movy fuzzing hook commands prior to BCS serialization
    /// and remaps surviving `Argument::Result` / `Argument::NestedResult` command indices.
    /// Fails closed (returns empty vec) if any surviving command references a stripped hook.
    pub fn strip_hooks_only(commands: &[serde_json::Value]) -> Vec<serde_json::Value> {
        Self::strip_hooks_only_checked(commands).unwrap_or_default()
    }

    /// Returns `true` if a Move parameter type denotes Sui's Move-VM-injected `TxContext`
    /// (`&TxContext`, `&mut TxContext`, `tx_context::TxContext`, `sui::tx_context::TxContext`,
    /// or `0x2::tx_context::TxContext`), which MUST NOT be passed as an explicit PTB `CallArg`.
    pub fn is_tx_context_param_type(type_str: &str) -> bool {
        let mut s = type_str.trim();
        while let Some(rest) = s.strip_prefix('&') {
            s = rest.trim_start();
        }
        if let Some(rest) = s.strip_prefix("mut") {
            if rest.is_empty() || rest.starts_with(char::is_whitespace) {
                s = rest.trim_start();
            }
        }
        let base = s.split('<').next().unwrap_or(s).trim();
        if base.is_empty() {
            return false;
        }
        let segs: Vec<&str> = base
            .split("::")
            .map(str::trim)
            .filter(|p| !p.is_empty())
            .collect();
        if segs.last().copied() != Some("TxContext") {
            return false;
        }
        match segs.as_slice() {
            ["TxContext"] => true,
            ["tx_context", "TxContext"] => true,
            [pkg, "tx_context", "TxContext"] => {
                pkg.eq_ignore_ascii_case("sui")
                    || pkg.eq_ignore_ascii_case("0x2")
                    || Self::decode_sui_address_32(pkg) == Self::decode_sui_address_32("0x2")
            }
            _ => false,
        }
    }

    /// Strips Move-VM-injected `&TxContext` / `&mut TxContext` entries from Move parameter types.
    pub fn strip_tx_context_param_types<'a>(param_types: &'a [&'a str]) -> Vec<&'a str> {
        param_types
            .iter()
            .copied()
            .filter(|t| !Self::is_tx_context_param_type(t))
            .collect()
    }

    /// Returns `true` if a JSON PTB argument explicitly represents an injected `TxContext`.
    pub fn is_tx_context_json_arg(arg: &serde_json::Value) -> bool {
        if let Some(s) = arg.as_str() {
            return Self::is_tx_context_param_type(s);
        }
        if let Some(obj) = arg.as_object() {
            if obj.contains_key("TxContext") || obj.contains_key("tx_context") {
                return true;
            }
            for k in ["type", "param_type", "move_type"] {
                if let Some(ts) = obj.get(k).and_then(|v| v.as_str()) {
                    if Self::is_tx_context_param_type(ts) {
                        return true;
                    }
                }
            }
        }
        false
    }

    /// Removes `&TxContext` / `&mut TxContext` arguments from a MoveCall's explicit PTB argument
    /// list (both by explicit JSON marker and by aligned Move `param_types`), preventing
    /// `ArityMismatch in command 0` on local PARALLAX `:9005`.
    pub fn strip_tx_context_call_args(
        args: &[serde_json::Value],
        param_types: Option<&[String]>,
    ) -> Vec<serde_json::Value> {
        args.iter()
            .enumerate()
            .filter(|(idx, arg)| {
                if Self::is_tx_context_json_arg(arg) {
                    return false;
                }
                if let Some(ptypes) = param_types {
                    if let Some(ts) = ptypes.get(*idx) {
                        if Self::is_tx_context_param_type(ts) {
                            return false;
                        }
                    }
                }
                true
            })
            .map(|(_, arg)| arg.clone())
            .collect()
    }

    fn find_matching_delim_bytes(
        bytes: &[u8],
        open_idx: usize,
        open_b: u8,
        close_b: u8,
    ) -> Option<usize> {
        let mut depth = 0usize;
        for (idx, &b) in bytes.iter().enumerate().skip(open_idx) {
            if b == open_b {
                depth += 1;
            } else if b == close_b {
                depth = depth.saturating_sub(1);
                if depth == 0 {
                    return Some(idx);
                }
            }
        }
        None
    }

    fn strip_move_comments_linear(src: &str) -> String {
        let bytes = src.as_bytes();
        let n = bytes.len();
        let mut out = String::with_capacity(n);
        let mut i = 0usize;
        while i < n {
            if bytes[i] == b'/' && i + 1 < n && bytes[i + 1] == b'/' {
                i += 2;
                while i < n && bytes[i] != b'\n' {
                    i += 1;
                }
                out.push(' ');
            } else if bytes[i] == b'/' && i + 1 < n && bytes[i + 1] == b'*' {
                let mut depth = 1usize;
                i += 2;
                while i < n && depth > 0 {
                    if bytes[i] == b'/' && i + 1 < n && bytes[i + 1] == b'*' {
                        depth += 1;
                        i += 2;
                    } else if bytes[i] == b'*' && i + 1 < n && bytes[i + 1] == b'/' {
                        depth -= 1;
                        i += 2;
                    } else {
                        i += 1;
                    }
                }
                out.push(' ');
            } else if bytes[i] == b'"' {
                out.push(' ');
                i += 1;
                while i < n {
                    if bytes[i] == b'\\' && i + 1 < n {
                        i += 2;
                    } else if bytes[i] == b'"' {
                        i += 1;
                        break;
                    } else {
                        i += 1;
                    }
                }
            } else {
                out.push(bytes[i] as char);
                i += 1;
            }
        }
        out
    }

    /// Linear O(n) Move source ABI parser extracting function visibility, parameter types,
    /// TxContext-stripped PTB parameters, and return types (zero backtracking regexes).
    pub fn parse_move_module_abi(source: &str) -> Vec<MoveFunctionAbi> {
        let clean = Self::strip_move_comments_linear(source);
        let bytes = clean.as_bytes();
        let n = bytes.len();
        let mut out = Vec::new();
        let mut current_module = String::new();
        let mut i = 0usize;
        let mut pending_public = false;
        let mut pending_entry = false;
        let mut pending_pkg = false;
        let mut pending_friend = false;

        let is_ident = |b: u8| b.is_ascii_alphanumeric() || b == b'_';

        while i < n {
            if bytes[i].is_ascii_whitespace() {
                i += 1;
                continue;
            }
            if is_ident(bytes[i]) {
                let start = i;
                while i < n && is_ident(bytes[i]) {
                    i += 1;
                }
                let word = &clean[start..i];
                match word {
                    "module" => {
                        while i < n && bytes[i].is_ascii_whitespace() {
                            i += 1;
                        }
                        let mstart = i;
                        while i < n && (is_ident(bytes[i]) || bytes[i] == b':') {
                            i += 1;
                        }
                        let full = &clean[mstart..i];
                        current_module =
                            full.rsplit("::").next().unwrap_or(full).trim().to_string();
                        pending_public = false;
                        pending_entry = false;
                        pending_pkg = false;
                        pending_friend = false;
                    }
                    "public" => {
                        let mut k = i;
                        while k < n && bytes[k].is_ascii_whitespace() {
                            k += 1;
                        }
                        if k < n && bytes[k] == b'(' {
                            if let Some(end_p) =
                                Self::find_matching_delim_bytes(bytes, k, b'(', b')')
                            {
                                let scope = clean[k + 1..end_p].trim();
                                if scope == "package" {
                                    pending_pkg = true;
                                } else if scope == "friend" {
                                    pending_friend = true;
                                } else {
                                    pending_public = true;
                                }
                                i = end_p + 1;
                                continue;
                            }
                        }
                        pending_public = true;
                    }
                    "entry" => {
                        pending_entry = true;
                    }
                    "fun" => {
                        while i < n && bytes[i].is_ascii_whitespace() {
                            i += 1;
                        }
                        let fstart = i;
                        while i < n && is_ident(bytes[i]) {
                            i += 1;
                        }
                        let fn_name = clean[fstart..i].to_string();
                        if fn_name.is_empty() {
                            continue;
                        }
                        while i < n && bytes[i].is_ascii_whitespace() {
                            i += 1;
                        }
                        let mut type_params = Vec::new();
                        if i < n && bytes[i] == b'<' {
                            if let Some(end_tp) =
                                Self::find_matching_delim_bytes(bytes, i, b'<', b'>')
                            {
                                for tp in Self::split_top_level_type_args(&clean[i + 1..end_tp]) {
                                    let name = tp.split(':').next().unwrap_or(tp).trim();
                                    if !name.is_empty() {
                                        type_params.push(name.to_string());
                                    }
                                }
                                i = end_tp + 1;
                                while i < n && bytes[i].is_ascii_whitespace() {
                                    i += 1;
                                }
                            }
                        }
                        let mut params = Vec::new();
                        if i < n && bytes[i] == b'(' {
                            if let Some(end_p) =
                                Self::find_matching_delim_bytes(bytes, i, b'(', b')')
                            {
                                for item in Self::split_top_level_type_args(&clean[i + 1..end_p]) {
                                    if let Some((raw_n, raw_t)) = item.split_once(':') {
                                        let pname = raw_n
                                            .trim()
                                            .trim_start_matches("mut ")
                                            .trim()
                                            .to_string();
                                        let ptype =
                                            raw_t.split_whitespace().collect::<Vec<_>>().join(" ");
                                        let is_mut =
                                            ptype.starts_with("&mut") || ptype.starts_with("& mut");
                                        let is_tx = Self::is_tx_context_param_type(&ptype);
                                        if !pname.is_empty() && !ptype.is_empty() {
                                            params.push(MoveParamAbi {
                                                name: pname,
                                                type_str: ptype,
                                                is_mut_ref: is_mut,
                                                is_tx_context: is_tx,
                                            });
                                        }
                                    }
                                }
                                i = end_p + 1;
                                while i < n && bytes[i].is_ascii_whitespace() {
                                    i += 1;
                                }
                            }
                        }
                        let mut return_types = Vec::new();
                        if i < n && bytes[i] == b':' {
                            let rstart = i + 1;
                            let mut depth_p = 0usize;
                            let mut depth_a = 0usize;
                            let mut scan = rstart;
                            while scan < n {
                                match bytes[scan] {
                                    b'(' => depth_p += 1,
                                    b')' => depth_p = depth_p.saturating_sub(1),
                                    b'<' => depth_a += 1,
                                    b'>' => depth_a = depth_a.saturating_sub(1),
                                    b'{' | b';' if depth_p == 0 && depth_a == 0 => break,
                                    _ => {}
                                }
                                scan += 1;
                            }
                            let raw_ret = clean[rstart..scan]
                                .split_whitespace()
                                .collect::<Vec<_>>()
                                .join(" ");
                            if raw_ret.starts_with('(') && raw_ret.ends_with(')') {
                                for r in
                                    Self::split_top_level_type_args(&raw_ret[1..raw_ret.len() - 1])
                                {
                                    if !r.is_empty() {
                                        return_types.push(r.to_string());
                                    }
                                }
                            } else if !raw_ret.is_empty() {
                                return_types.push(raw_ret);
                            }
                            i = scan;
                        }
                        if i < n && bytes[i] == b'{' {
                            if let Some(end_b) =
                                Self::find_matching_delim_bytes(bytes, i, b'{', b'}')
                            {
                                i = end_b + 1;
                            }
                        }

                        let visibility = if pending_pkg {
                            MoveFunctionVisibility::PublicPackage
                        } else if pending_friend {
                            MoveFunctionVisibility::PublicFriend
                        } else if pending_public && pending_entry {
                            MoveFunctionVisibility::PublicEntry
                        } else if pending_public {
                            MoveFunctionVisibility::Public
                        } else if pending_entry {
                            MoveFunctionVisibility::Entry
                        } else {
                            MoveFunctionVisibility::Private
                        };
                        let explicit_ptb_params: Vec<MoveParamAbi> = params
                            .iter()
                            .filter(|p| !p.is_tx_context)
                            .cloned()
                            .collect();
                        out.push(MoveFunctionAbi {
                            module_name: current_module.clone(),
                            function_name: fn_name,
                            visibility,
                            type_params,
                            params,
                            explicit_ptb_params,
                            return_types,
                        });
                        pending_public = false;
                        pending_entry = false;
                        pending_pkg = false;
                        pending_friend = false;
                    }
                    "native" | "macro" => {}
                    _ => {
                        pending_public = false;
                        pending_entry = false;
                        pending_pkg = false;
                        pending_friend = false;
                    }
                }
            } else {
                if matches!(bytes[i], b';' | b'{' | b'}') {
                    pending_public = false;
                    pending_entry = false;
                    pending_pkg = false;
                    pending_friend = false;
                }
                i += 1;
            }
        }
        out
    }

    /// Builds unsigned BCS `TransactionData::V1` for a typed 1- or multi-step ABI-guided PTB
    /// (e.g., `cmd[0]` Producer -> `Result(0)` / `NestedResult(0, k)` -> `cmd[1]` Consumer),
    /// automatically stripping any `&TxContext` / `&mut TxContext` arguments.
    pub fn build_abi_multistep_ptb_bcs(
        inputs: &[serde_json::Value],
        steps: &[AbiPtbMoveCallStep],
        sender: Option<&str>,
    ) -> Option<Vec<u8>> {
        if steps.is_empty() {
            return None;
        }
        for step in steps {
            if CapabilityGuard::is_struct_or_type_identifier(&step.function)
                || !CapabilityGuard::is_valid_callable_function_name(&step.function)
            {
                return None;
            }
            for (arg_desc, param_type) in step.arguments.iter().zip(step.param_types.iter()) {
                if let Some(idx) = arg_desc
                    .get("Input")
                    .and_then(|v| v.as_u64())
                    .map(|n| n as usize)
                {
                    if let Some(inp) = inputs.get(idx) {
                        let is_pure = inp.get("Pure").is_some()
                            || Self::extract_object_input_variant(inp).is_none();
                        if is_pure
                            && CapabilityGuard::validate_argument_pure_compatibility(
                                param_type, true,
                            )
                            .is_err()
                        {
                            return None;
                        }
                    }
                }
            }
        }
        let commands: Vec<serde_json::Value> = steps
            .iter()
            .map(|step| {
                serde_json::json!({
                    "MoveCall": {
                        "package": step.package_id,
                        "module": step.module,
                        "function": step.function,
                        "type_arguments": step.type_arguments,
                        "param_types": step.param_types,
                        "arguments": step.arguments,
                    }
                })
            })
            .collect();
        let doc = serde_json::json!({
            "sender": Self::resolve_funded_fork_sender(sender),
            "sequence": {
                "inputs": inputs,
                "commands": commands,
            }
        });
        let raw = serde_json::to_vec(&doc).ok()?;
        Self::build_unsigned_bcs_transaction_data_v1_from_seed_json(&raw)
    }

    /// Decodes a Bitcoin/Sui Base58 string into an exact 32-byte digest (pure Rust, zero deps).
    fn decode_base58_32(s: &str) -> Option<[u8; 32]> {
        const ALPHABET: &[u8; 58] = b"123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
        let trimmed = s.trim();
        if trimmed.is_empty() {
            return None;
        }
        let mut bytes: Vec<u8> = vec![0u8];
        for ch in trimmed.bytes() {
            let val = ALPHABET.iter().position(|&b| b == ch)? as u32;
            let mut carry = val;
            for b in bytes.iter_mut().rev() {
                let x = (*b as u32) * 58 + carry;
                *b = (x & 0xff) as u8;
                carry = x >> 8;
            }
            while carry > 0 {
                bytes.insert(0, (carry & 0xff) as u8);
                carry >>= 8;
            }
        }
        let leading_zeros = trimmed.bytes().take_while(|&b| b == b'1').count();
        let first_nz = bytes.iter().position(|&b| b != 0).unwrap_or(bytes.len());
        let mut decoded = vec![0u8; leading_zeros];
        decoded.extend_from_slice(&bytes[first_nz..]);
        if decoded.len() != 32 {
            return None;
        }
        let mut out = [0u8; 32];
        out.copy_from_slice(&decoded);
        Some(out)
    }

    /// Parses a 32-byte Sui `ObjectDigest` from hex, Base58, or a 32-element JSON byte array.
    fn decode_object_digest_32(val: &serde_json::Value) -> [u8; 32] {
        if let Some(s) = val.as_str() {
            if let Some(hex_bytes) = Self::decode_sui_address_32(s) {
                return hex_bytes;
            }
            if let Some(b58_bytes) = Self::decode_base58_32(s) {
                return b58_bytes;
            }
        } else if let Some(arr) = val.as_array() {
            if arr.len() == 32 {
                let mut out = [0u8; 32];
                if arr.iter().enumerate().all(|(i, v)| {
                    match v.as_u64().and_then(|n| u8::try_from(n).ok()) {
                        Some(b) => {
                            out[i] = b;
                            true
                        }
                        None => false,
                    }
                }) {
                    return out;
                }
            }
        }
        [0u8; 32]
    }

    /// Parses a Movy `U128` JSON value (u64, decimal string, or `0x...` hex string).
    fn decode_u128_json(val: &serde_json::Value) -> Option<u128> {
        if let Some(n) = val.as_u64() {
            return Some(n as u128);
        }
        let s = val.as_str()?.trim();
        if let Some(hex) = s.strip_prefix("0x").or_else(|| s.strip_prefix("0X")) {
            u128::from_str_radix(hex, 16).ok()
        } else {
            s.parse::<u128>().ok()
        }
    }

    /// Parses a Movy `U256` JSON value (u64, `0x...` hex string, or decimal string) into 32 LE bytes.
    fn decode_u256_le_bytes(val: &serde_json::Value) -> Option<[u8; 32]> {
        if let Some(n) = val.as_u64() {
            let mut out = [0u8; 32];
            out[..8].copy_from_slice(&n.to_le_bytes());
            return Some(out);
        }
        let s = val.as_str()?.trim();
        if let Some(hex) = s.strip_prefix("0x").or_else(|| s.strip_prefix("0X")) {
            if hex.is_empty() || hex.len() > 64 || !hex.chars().all(|c| c.is_ascii_hexdigit()) {
                return None;
            }
            let padded = format!("{:0>64}", hex);
            let mut be = [0u8; 32];
            for i in 0..32 {
                be[i] = u8::from_str_radix(&padded[2 * i..2 * i + 2], 16).ok()?;
            }
            be.reverse();
            return Some(be);
        }
        if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        let mut limbs = [0u8; 32]; // little-endian base-256
        for b in s.bytes() {
            let mut carry = (b - b'0') as u16;
            for slot in &mut limbs {
                let prod = (*slot as u16) * 10 + carry;
                *slot = (prod & 0xff) as u8;
                carry = prod >> 8;
            }
            if carry != 0 {
                return None;
            }
        }
        Some(limbs)
    }

    /// Extracts `(variant_name, payload)` from either legacy object-map inputs
    /// (`{"SharedObject": ...}`, `{"Object": {"SharedObject": ...}}`,
    /// `{"Object": {"ImmOrOwnedObject": ...}}`, `{"Object": {"Receiving": ...}}`)
    /// OR Movy's `serde` array-tuple `InputArgument::Object(MoveTypeTag, SuiObjectInputArgument)`
    /// (`{"Object": [{"Struct": ...}, {"SharedObject": ...}]}`,
    /// `{"Object": [{"Struct": ...}, {"ImmOrOwnedObject": ...}]}`,
    /// `{"Object": [{"Receiving": ...}]}`).
    pub fn extract_object_input_variant<'a>(
        inp: &'a serde_json::Value,
    ) -> Option<(&'static str, &'a serde_json::Value)> {
        let match_obj_map =
            |v: &'a serde_json::Value| -> Option<(&'static str, &'a serde_json::Value)> {
                if let Some(shared) = v.get("SharedObject").or_else(|| v.get("shared_object")) {
                    return Some(("SharedObject", shared));
                }
                if let Some(owned) = v.get("ImmOrOwnedObject") {
                    return Some(("ImmOrOwnedObject", owned));
                }
                if let Some(recv) = v.get("Receiving") {
                    return Some(("Receiving", recv));
                }
                None
            };
        if let Some(found) = match_obj_map(inp) {
            return Some(found);
        }
        if let Some(obj_val) = inp.get("Object") {
            match obj_val {
                serde_json::Value::Object(_) => return match_obj_map(obj_val),
                serde_json::Value::Array(arr) => {
                    if arr.len() == 2 {
                        if let Some(variant_name) = arr[0].as_str() {
                            match variant_name {
                                "SharedObject" => return Some(("SharedObject", &arr[1])),
                                "ImmOrOwnedObject" => return Some(("ImmOrOwnedObject", &arr[1])),
                                "Receiving" => return Some(("Receiving", &arr[1])),
                                _ => {}
                            }
                        }
                    }
                    for elem in arr {
                        if let Some(found) = match_obj_map(elem) {
                            return Some(found);
                        }
                    }
                }
                _ => {}
            }
        }
        None
    }

    /// Recursively BCS-encodes a Movy pure/primitive `InputArgument` (`Bool`, `U8`..`U256`,
    /// `Address`, `Signer`, or a pure/empty `Vector(MoveTypeTag, Vec<InputArgument>)`) into raw
    /// BCS bytes suitable for wrapping in `CallArg::Pure`. Fails closed (`None`) on non-pure
    /// variants (e.g., `Vector` of `Object`).
    fn encode_movy_pure_value_bcs(val: &serde_json::Value, out: &mut Vec<u8>) -> Option<()> {
        let map = val.as_object()?;
        if let Some(b) = map.get("Bool").and_then(|v| v.as_bool()) {
            out.push(u8::from(b));
            return Some(());
        }
        if let Some(n) = map
            .get("U8")
            .and_then(|v| v.as_u64())
            .and_then(|n| u8::try_from(n).ok())
        {
            out.push(n);
            return Some(());
        }
        if let Some(n) = map
            .get("U16")
            .and_then(|v| v.as_u64())
            .and_then(|n| u16::try_from(n).ok())
        {
            out.extend_from_slice(&n.to_le_bytes());
            return Some(());
        }
        if let Some(n) = map
            .get("U32")
            .and_then(|v| v.as_u64())
            .and_then(|n| u32::try_from(n).ok())
        {
            out.extend_from_slice(&n.to_le_bytes());
            return Some(());
        }
        if let Some(v) = map.get("U64") {
            let n = v
                .as_u64()
                .or_else(|| v.as_str().and_then(|s| s.trim().parse::<u64>().ok()))?;
            out.extend_from_slice(&n.to_le_bytes());
            return Some(());
        }
        if let Some(v) = map.get("U128") {
            let n = Self::decode_u128_json(v)?;
            out.extend_from_slice(&n.to_le_bytes());
            return Some(());
        }
        if let Some(v) = map.get("U256") {
            let le = Self::decode_u256_le_bytes(v)?;
            out.extend_from_slice(&le);
            return Some(());
        }
        if let Some(addr_str) = map
            .get("Address")
            .or_else(|| map.get("Signer"))
            .and_then(|v| v.as_str())
        {
            let bytes = Self::decode_sui_address_32(addr_str)?;
            out.extend_from_slice(&bytes);
            return Some(());
        }
        if let Some(vec_val) = map.get("Vector") {
            let elems: &[serde_json::Value] = if let Some(arr) = vec_val.as_array() {
                if arr.len() == 2 && arr[1].is_array() {
                    arr[1].as_array()?.as_slice()
                } else {
                    return None;
                }
            } else {
                return None;
            };
            let mut body = Vec::new();
            Self::encode_bcs_uleb128(elems.len() as u64, &mut body);
            for elem in elems {
                Self::encode_movy_pure_value_bcs(elem, &mut body)?;
            }
            out.extend_from_slice(&body);
            return Some(());
        }
        None
    }

    /// Encodes a single `sequence.inputs[i]` entry into a Sui BCS `CallArg`.
    fn encode_seed_input_call_arg(inp: &serde_json::Value) -> Option<Vec<u8>> {
        if let Some((variant, payload)) = Self::extract_object_input_variant(inp) {
            match variant {
                "SharedObject" => {
                    let id_bytes = payload
                        .get("id")
                        .and_then(|v| v.as_str())
                        .and_then(Self::decode_sui_address_32)?;
                    let ver = payload
                        .get("initial_shared_version")
                        .and_then(|v| {
                            v.as_u64()
                                .or_else(|| v.as_str().and_then(|s| s.parse::<u64>().ok()))
                        })
                        .unwrap_or(1);
                    let mut mutable = payload
                        .get("mutable")
                        .and_then(|v| v.as_bool())
                        .or_else(|| {
                            payload
                                .get("mutability")
                                .and_then(|v| v.as_str())
                                .map(|s| !s.eq_ignore_ascii_case("Immutable"))
                        })
                        // Missing mutability is not proof that a shared object is writable.
                        // Fail closed: immutable is the safe encoding for system/read-only inputs;
                        // callers must provide `mutable: true` explicitly for writes.
                        .unwrap_or(false);
                    // Force immutable for Clock (0x6) to avoid Parallax 'Mutable parameter provided, immutable parameter expected'
                    if id_bytes.iter().take(31).all(|&b| b == 0) && id_bytes[31] == 6 {
                        mutable = false;
                    }
                    let mut arg = Vec::with_capacity(43);
                    arg.push(0x01); // CallArg::Object
                    arg.push(0x01); // ObjectArg::SharedObject
                    arg.extend_from_slice(&id_bytes);
                    arg.extend_from_slice(&ver.to_le_bytes());
                    arg.push(u8::from(mutable));
                    return Some(arg);
                }
                "ImmOrOwnedObject" | "Receiving" => {
                    let (id_bytes, ver, digest_bytes) = if let Some(arr) = payload.as_array() {
                        if arr.len() < 3 {
                            return None;
                        }
                        let id_bytes = arr[0].as_str().and_then(Self::decode_sui_address_32)?;
                        let ver = arr[1]
                            .as_u64()
                            .or_else(|| arr[1].as_str().and_then(|s| s.parse::<u64>().ok()))?;
                        let digest_bytes = Self::decode_object_digest_32(&arr[2]);
                        (id_bytes, ver, digest_bytes)
                    } else if let Some(obj) = payload.as_object() {
                        let id_bytes = obj
                            .get("objectId")
                            .or_else(|| obj.get("id"))
                            .and_then(|v| v.as_str())
                            .and_then(Self::decode_sui_address_32)?;
                        let ver = obj.get("version").and_then(|v| {
                            v.as_u64()
                                .or_else(|| v.as_str().and_then(|s| s.parse::<u64>().ok()))
                        })?;
                        let digest_bytes = obj
                            .get("digest")
                            .map(Self::decode_object_digest_32)
                            .unwrap_or([0u8; 32]);
                        (id_bytes, ver, digest_bytes)
                    } else {
                        return None;
                    };
                    let mut arg = Vec::with_capacity(75);
                    arg.push(0x01); // CallArg::Object
                    arg.push(if variant == "Receiving" { 0x02 } else { 0x00 });
                    arg.extend_from_slice(&id_bytes);
                    arg.extend_from_slice(&ver.to_le_bytes());
                    Self::encode_bcs_uleb128(32, &mut arg);
                    arg.extend_from_slice(&digest_bytes);
                    return Some(arg);
                }
                _ => return None,
            }
        }
        if let Some(pure_arr) = inp.get("Pure").and_then(|v| v.as_array()) {
            let bytes: Option<Vec<u8>> = pure_arr
                .iter()
                .map(|n| n.as_u64().and_then(|u| u8::try_from(u).ok()))
                .collect();
            let b = bytes?;
            let mut arg = Vec::with_capacity(2 + b.len());
            arg.push(0x00); // CallArg::Pure
            Self::encode_bcs_uleb128(b.len() as u64, &mut arg);
            arg.extend_from_slice(&b);
            return Some(arg);
        }
        let mut pure_bcs = Vec::new();
        if Self::encode_movy_pure_value_bcs(inp, &mut pure_bcs).is_some() {
            let mut arg = Vec::with_capacity(2 + pure_bcs.len());
            arg.push(0x00); // CallArg::Pure
            Self::encode_bcs_uleb128(pure_bcs.len() as u64, &mut arg);
            arg.extend_from_slice(&pure_bcs);
            return Some(arg);
        }
        None
    }

    /// Resolves either a 32-byte `0x...` hex Sui package ID OR a canonical symbolic protocol slug
    /// (from SMT `sat_*.movy_input.json` seeds) into its verified Mainnet 32-byte package address.
    pub fn resolve_symbolic_or_hex_package_32(pkg_or_slug: &str) -> Option<[u8; 32]> {
        if let Some(bytes) = Self::decode_sui_address_32(pkg_or_slug) {
            return Some(bytes);
        }
        let norm = pkg_or_slug.trim().to_ascii_lowercase();
        let canonical_hex = match norm.as_str() {
            "cetus" | "cetus_clmm" | "cetusclmm" => {
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            }
            "deepbook" | "deepbook_v3" | "deepbookv3" => {
                "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"
            }
            "scallop" | "scallop_protocol" | "scallop_lending" => {
                "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"
            }
            "navi" | "navi_prime" | "lending_core" => {
                "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca"
            }
            "suilend" => "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
            "aftermath" => "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
            "turbos" => "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
            "kriya" | "kriya_dex" => {
                "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66"
            }
            "flowx" => "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",
            "flowx_clmm" => "0x25929e7f29e0a30eb4e692952ba1b5b65a3a4d65ab5f2a32e1ba3edcb587f26d",
            "bluefin" | "bluefin_spot" => {
                "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267"
            }
            "bucket" | "bucket_protocol" => {
                "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2"
            }
            "pyth" | "pyth_oracle" => {
                "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302"
            }
            "wormhole" | "wormhole_bridge" => {
                "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a"
            }
            "haedal" | "haedal_staking" => {
                "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d"
            }
            "volo" | "volo_lst" => {
                "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55"
            }
            "typus" | "typus_finance" => {
                "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a"
            }
            "nemo" => "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
            "nemo_protocol" => "0x0f286ad0042c7e13457249a3a5724831b1a02c78c8b63a35208a0b222019c70e",
            "x_oracle" => "0xca9b2f66c5ab734939e048d0732e2a09f486402bb009d88f95c27abe8a4872ee",
            "sui_x_oracle" | "sui_x_oracle_rules" | "x_oracle_rules" => {
                "0xdfb4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3"
            }
            _ => return None,
        };
        Self::decode_sui_address_32(canonical_hex)
    }

    /// Sanitized diagnostic classifier for why a Movy/AutoCombo seed JSON would yield `bcs_len=0`
    /// (`CAP38 §38.5`). Returns ONLY compile-time static category tags — NEVER raw seed payloads,
    /// object IDs, keys, or serialized transaction bytes.
    pub fn classify_seed_bcs_rejection_reason(doc: &serde_json::Value) -> &'static str {
        if let Some(explicit) = Self::extract_explicit_bcs_from_json(doc) {
            if Self::is_structural_transaction_data_v1(&explicit) {
                return "ok";
            }
        }

        if let Ok(raw_bytes) = serde_json::to_vec(doc) {
            let eval = Self::evaluate_movy_json_seed_payload(&raw_bytes);
            if let Some(ref reason) = eval.rejected_reason {
                return match reason.as_str() {
                    "MOCK_OR_CALIBRATION_SEED" => "rejected_mock_or_calibration",
                    "STDLIB_INFINITE_LOOP_FP" => "rejected_stdlib_fp",
                    _ => "rejected_seed_eval",
                };
            }
        }

        let Some(raw_cmds) = doc
            .pointer("/sequence/commands")
            .or_else(|| doc.get("commands"))
            .and_then(|v| v.as_array())
        else {
            return "missing_sequence";
        };
        if raw_cmds.is_empty() {
            return "empty_commands";
        }

        let Ok(cleaned_cmds) = Self::strip_hooks_only_checked(raw_cmds) else {
            return "hook_result_dangling";
        };
        if cleaned_cmds.is_empty() {
            return "hook_filtered_empty";
        }

        let mut recognized_cmds = 0usize;
        for cmd in &cleaned_cmds {
            if cmd.get("SplitCoins").is_some()
                || cmd.get("split_coins").is_some()
                || cmd.get("MergeCoins").is_some()
                || cmd.get("merge_coins").is_some()
                || cmd.get("TransferObjects").is_some()
                || cmd.get("transfer_objects").is_some()
            {
                recognized_cmds += 1;
                continue;
            }
            if cmd.get("Publish").is_some()
                || cmd.get("Upgrade").is_some()
                || cmd.get("MakeMoveVec").is_some()
            {
                return "unsupported_command_variant";
            }
            let mc = if let Some(m) = cmd
                .get("MoveCall")
                .or_else(|| cmd.get("Call"))
                .or_else(|| cmd.get("call"))
            {
                m
            } else if cmd.get("package").is_some()
                || cmd.get("module").is_some()
                || cmd.get("module_id").is_some()
            {
                cmd
            } else {
                return "unsupported_command_variant";
            };
            let (pkg_str, mod_from_id) = match mc.get("package").or_else(|| mc.get("module_id")) {
                Some(serde_json::Value::String(s)) => {
                    if let Some((a, m)) = s.trim().split_once("::") {
                        (a.trim().to_string(), m.trim().to_string())
                    } else {
                        (s.trim().to_string(), String::new())
                    }
                }
                Some(serde_json::Value::Object(mobj)) => (
                    mobj.get("address")
                        .or_else(|| mobj.get("package"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string(),
                    mobj.get("name")
                        .or_else(|| mobj.get("module_name"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string(),
                ),
                _ => (String::new(), String::new()),
            };
            let module = mc
                .get("module")
                .or_else(|| mc.get("module_name"))
                .and_then(|v| v.as_str())
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .unwrap_or(mod_from_id);
            let func = mc
                .get("function")
                .or_else(|| mc.get("function_name"))
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim();
            if Self::resolve_symbolic_or_hex_package_32(&pkg_str).is_none()
                || module.is_empty()
                || func.is_empty()
                || CapabilityGuard::is_struct_or_type_identifier(func)
                || !CapabilityGuard::is_valid_callable_function_name(func)
            {
                return "unsupported_command_variant";
            }
            if let Some(targs_val) = mc
                .get("type_arguments")
                .or_else(|| mc.get("type_args"))
                .or_else(|| mc.get("ty_args"))
                .or_else(|| mc.get("type_parameters"))
            {
                if !targs_val.is_null() {
                    let Some(targs) = targs_val.as_array() else {
                        return "unsupported_type_argument";
                    };
                    if Self::encode_type_arguments_strict_bcs(targs).is_none() {
                        return "unsupported_type_argument";
                    }
                }
            }
            recognized_cmds += 1;
        }
        if recognized_cmds == 0 {
            return "unsupported_command_variant";
        }

        if let Some(inputs) = doc.pointer("/sequence/inputs").and_then(|v| v.as_array()) {
            for inp in inputs {
                if Self::encode_seed_input_call_arg(inp).is_none() {
                    return "unsupported_input_variant";
                }
            }
        }

        if let Ok(raw_bytes) = serde_json::to_vec(doc) {
            if Self::build_unsigned_bcs_transaction_data_v1_from_seed_json(&raw_bytes).is_some() {
                return "ok";
            }
        }
        "malformed_command_args"
    }

    /// Attempts to return validated unsigned Sui `TransactionData::V1` BCS bytes from raw candidate
    /// seed bytes (either pre-serialized BCS or Movy/AutoCombo JSON) paired with a static
    /// rejection reason tag (`"ok"`, `"no_candidate_seed_file"`, `"invalid_seed_json"`, or
    /// `classify_seed_bcs_rejection_reason`). Never emits raw PTB payloads, keys, or object IDs.
    pub fn classify_candidate_bcs_or_reason(
        raw_opt: Option<&[u8]>,
    ) -> (Option<Vec<u8>>, &'static str) {
        let Some(raw) = raw_opt else {
            return (None, "no_candidate_seed_file");
        };
        if Self::is_structural_transaction_data_v1(raw) {
            return (Some(raw.to_vec()), "ok");
        }
        if let Some(bcs) = Self::build_unsigned_bcs_transaction_data_v1_from_seed_json(raw) {
            return (Some(bcs), "ok");
        }
        match serde_json::from_slice::<serde_json::Value>(raw) {
            Ok(doc) => (None, Self::classify_seed_bcs_rejection_reason(&doc)),
            Err(_) => (None, "invalid_seed_json"),
        }
    }

    /// Builds genuine unsigned Sui BCS `TransactionData::V1` (`ProgrammableTransaction`) bytes
    /// from a valid Movy/AutoCombo JSON seed (preferring explicit embedded `tx_bcs_base64` /
    /// `tx_bcs_hex` / `bcs_tx_bytes` when present) (`F-42`, `PKG-33`).
    /// Applies `strip_hooks_only` (`0xdeadbeef::*`), recursively encodes `TypeTag`/`StructTag`
    /// `type_arguments`, preserves `Argument::GasCoin`/`Input`/`Result`/`NestedResult`, and uses
    /// a funded local-fork sender (never `0x0`).
    pub fn build_unsigned_bcs_transaction_data_v1_from_seed_json(
        raw_bytes: &[u8],
    ) -> Option<Vec<u8>> {
        let doc: serde_json::Value = serde_json::from_slice(raw_bytes).ok()?;
        if let Some(explicit) = Self::extract_explicit_bcs_from_json(&doc) {
            if Self::is_structural_transaction_data_v1(&explicit) {
                return Some(explicit);
            }
        }

        let eval = Self::evaluate_movy_json_seed_payload(raw_bytes);
        if eval.rejected_reason.is_some() {
            return None;
        }

        #[derive(Clone, Copy)]
        enum PtbArg {
            GasCoin,
            Input(u16),
            Result(u16),
            NestedResult(u16, u16),
        }

        enum PtbCmd {
            MoveCall {
                package: [u8; 32],
                module: String,
                function: String,
                type_args: Vec<Vec<u8>>,
                args: Vec<PtbArg>,
            },
            TransferObjects {
                objects: Vec<PtbArg>,
                address: PtbArg,
            },
            SplitCoins {
                coin: PtbArg,
                amounts: Vec<PtbArg>,
            },
            MergeCoins {
                destination: PtbArg,
                sources: Vec<PtbArg>,
            },
        }

        let parse_ptb_arg = |a: &serde_json::Value| -> Option<PtbArg> {
            if a.as_str()
                .is_some_and(|s| s.eq_ignore_ascii_case("GasCoin"))
                || a.get("GasCoin").is_some()
            {
                return Some(PtbArg::GasCoin);
            }
            if let Some(idx) = a
                .get("Input")
                .or_else(|| a.get("input"))
                .and_then(|v| v.as_u64())
                .and_then(|n| u16::try_from(n).ok())
            {
                return Some(PtbArg::Input(idx));
            }
            if let Some(cmd_idx) = a
                .get("Result")
                .or_else(|| a.get("result"))
                .and_then(|v| v.as_u64())
                .and_then(|n| u16::try_from(n).ok())
            {
                return Some(PtbArg::Result(cmd_idx));
            }
            if let Some(nr) = a.get("NestedResult").or_else(|| a.get("nested_result")) {
                if let Some(arr) = nr.as_array() {
                    if arr.len() >= 2 {
                        if let (Some(c), Some(r)) = (
                            arr[0].as_u64().and_then(|n| u16::try_from(n).ok()),
                            arr[1].as_u64().and_then(|n| u16::try_from(n).ok()),
                        ) {
                            return Some(PtbArg::NestedResult(c, r));
                        }
                    }
                } else if let Some(obj) = nr.as_object() {
                    if let (Some(c), Some(r)) = (
                        obj.get("cmd")
                            .or_else(|| obj.get("command"))
                            .and_then(|v| v.as_u64())
                            .and_then(|n| u16::try_from(n).ok()),
                        obj.get("result")
                            .or_else(|| obj.get("index"))
                            .and_then(|v| v.as_u64())
                            .and_then(|n| u16::try_from(n).ok()),
                    ) {
                        return Some(PtbArg::NestedResult(c, r));
                    }
                }
            }
            None
        };

        let raw_cmds = doc
            .pointer("/sequence/commands")
            .or_else(|| doc.get("commands"))
            .and_then(|v| v.as_array())?;
        let cleaned_cmds = Self::strip_hooks_only_checked(raw_cmds).ok()?;

        let mut parsed_cmds: Vec<PtbCmd> = Vec::new();
        for cmd in &cleaned_cmds {
            if let Some(sc) = cmd.get("SplitCoins").or_else(|| cmd.get("split_coins")) {
                let (coin_val, amts_arr) = if let Some(arr) = sc.as_array() {
                    if arr.len() < 2 {
                        return None;
                    }
                    (&arr[0], arr[1].as_array()?)
                } else if let Some(obj) = sc.as_object() {
                    (obj.get("coin")?, obj.get("amounts")?.as_array()?)
                } else {
                    return None;
                };
                let coin = parse_ptb_arg(coin_val)?;
                let mut amounts = Vec::with_capacity(amts_arr.len());
                for av in amts_arr {
                    amounts.push(parse_ptb_arg(av)?);
                }
                if amounts.is_empty() {
                    return None;
                }
                parsed_cmds.push(PtbCmd::SplitCoins { coin, amounts });
                continue;
            }
            if let Some(mc_obj) = cmd.get("MergeCoins").or_else(|| cmd.get("merge_coins")) {
                let (dst_val, srcs_arr) = if let Some(arr) = mc_obj.as_array() {
                    if arr.len() < 2 {
                        return None;
                    }
                    (&arr[0], arr[1].as_array()?)
                } else if let Some(obj) = mc_obj.as_object() {
                    (
                        obj.get("destination").or_else(|| obj.get("coin"))?,
                        obj.get("sources")?.as_array()?,
                    )
                } else {
                    return None;
                };
                let destination = parse_ptb_arg(dst_val)?;
                let mut sources = Vec::with_capacity(srcs_arr.len());
                for sv in srcs_arr {
                    sources.push(parse_ptb_arg(sv)?);
                }
                if sources.is_empty() {
                    return None;
                }
                parsed_cmds.push(PtbCmd::MergeCoins {
                    destination,
                    sources,
                });
                continue;
            }
            if let Some(tr) = cmd
                .get("TransferObjects")
                .or_else(|| cmd.get("transfer_objects"))
            {
                let (objs_arr, addr_val) = if let Some(arr) = tr.as_array() {
                    if arr.len() < 2 {
                        return None;
                    }
                    (arr[0].as_array()?, &arr[1])
                } else if let Some(obj) = tr.as_object() {
                    (obj.get("objects")?.as_array()?, obj.get("address")?)
                } else {
                    return None;
                };
                let mut objects = Vec::with_capacity(objs_arr.len());
                for ov in objs_arr {
                    objects.push(parse_ptb_arg(ov)?);
                }
                let address = parse_ptb_arg(addr_val)?;
                if objects.is_empty() {
                    return None;
                }
                parsed_cmds.push(PtbCmd::TransferObjects { objects, address });
                continue;
            }

            let mc = if let Some(m) = cmd
                .get("MoveCall")
                .or_else(|| cmd.get("Call"))
                .or_else(|| cmd.get("call"))
            {
                m
            } else if cmd.get("package").is_some()
                || cmd.get("module").is_some()
                || cmd.get("module_id").is_some()
            {
                cmd
            } else {
                return None;
            };
            let (pkg_str, mod_from_id) = match mc.get("package").or_else(|| mc.get("module_id")) {
                Some(serde_json::Value::String(s)) => {
                    if let Some((a, m)) = s.trim().split_once("::") {
                        (a.trim().to_string(), m.trim().to_string())
                    } else {
                        (s.trim().to_string(), String::new())
                    }
                }
                Some(serde_json::Value::Object(mobj)) => (
                    mobj.get("address")
                        .or_else(|| mobj.get("package"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string(),
                    mobj.get("name")
                        .or_else(|| mobj.get("module_name"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string(),
                ),
                _ => (String::new(), String::new()),
            };
            let module = mc
                .get("module")
                .or_else(|| mc.get("module_name"))
                .and_then(|v| v.as_str())
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .unwrap_or(mod_from_id);
            let func = mc
                .get("function")
                .or_else(|| mc.get("function_name"))
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .trim()
                .to_string();
            let Some(pkg_bytes) = Self::resolve_symbolic_or_hex_package_32(&pkg_str) else {
                return None;
            };
            if module.is_empty()
                || func.is_empty()
                || CapabilityGuard::is_struct_or_type_identifier(&func)
                || !CapabilityGuard::is_valid_callable_function_name(&func)
            {
                return None;
            }

            let encoded_type_args: Vec<Vec<u8>> = if let Some(targs_val) = mc
                .get("type_arguments")
                .or_else(|| mc.get("type_args"))
                .or_else(|| mc.get("ty_args"))
                .or_else(|| mc.get("type_parameters"))
            {
                if targs_val.is_null() {
                    Vec::new()
                } else {
                    let targs = targs_val.as_array()?;
                    Self::encode_type_arguments_strict_bcs(targs)?
                }
            } else {
                Vec::new()
            };

            let param_types: Option<Vec<String>> = mc
                .get("param_types")
                .or_else(|| mc.get("parameter_types"))
                .and_then(|v| v.as_array())
                .map(|arr| {
                    arr.iter()
                        .filter_map(|v| v.as_str().map(str::to_string))
                        .collect()
                });

            let mut call_args: Vec<PtbArg> = Vec::new();
            if let Some(raw_args) = mc.get("arguments").and_then(|v| v.as_array()) {
                let sanitized_args =
                    Self::strip_tx_context_call_args(raw_args, param_types.as_deref());
                for (arg_idx, a) in sanitized_args.iter().enumerate() {
                    let pa = parse_ptb_arg(a)?;
                    if let PtbArg::Input(in_idx) = pa {
                        if let Some(pts) = &param_types {
                            if let Some(pt) = pts.get(arg_idx) {
                                if let Some(seq_inputs) =
                                    doc.pointer("/sequence/inputs").and_then(|v| v.as_array())
                                {
                                    if let Some(inp) = seq_inputs.get(in_idx as usize) {
                                        let is_pure = inp.get("Pure").is_some()
                                            || Self::extract_object_input_variant(inp).is_none();
                                        if is_pure && CapabilityGuard::validate_argument_pure_compatibility(pt, true).is_err() {
                                            return None;
                                        }
                                    }
                                }
                            }
                        }
                    }
                    call_args.push(pa);
                }
            }
            parsed_cmds.push(PtbCmd::MoveCall {
                package: pkg_bytes,
                module,
                function: func,
                type_args: encoded_type_args,
                args: call_args,
            });
        }

        if parsed_cmds.is_empty() {
            return None;
        }

        // Encode `inputs: Vec<CallArg>` (preserving 1-to-1 `Input(idx)` alignment; fail-closed on unsupported input variants)
        let mut encoded_inputs: Vec<Vec<u8>> = Vec::new();
        if let Some(inputs) = doc.pointer("/sequence/inputs").and_then(|v| v.as_array()) {
            for inp in inputs {
                let encoded = Self::encode_seed_input_call_arg(inp)?;
                encoded_inputs.push(encoded);
            }
        }

        let encode_ptb_arg = |arg: PtbArg, out: &mut Vec<u8>| match arg {
            PtbArg::GasCoin => out.push(0x00),
            PtbArg::Input(idx) => {
                out.push(0x01); // Argument::Input(u16)
                out.extend_from_slice(&idx.to_le_bytes());
            }
            PtbArg::Result(c) => {
                out.push(0x02); // Argument::Result(u16)
                out.extend_from_slice(&c.to_le_bytes());
            }
            PtbArg::NestedResult(c, r) => {
                out.push(0x03); // Argument::NestedResult(u16, u16)
                out.extend_from_slice(&c.to_le_bytes());
                out.extend_from_slice(&r.to_le_bytes());
            }
        };
        let is_arg_in_bounds = |arg: PtbArg, cmd_idx: usize, inputs_len: usize| -> bool {
            match arg {
                PtbArg::GasCoin => true,
                PtbArg::Input(idx) => (idx as usize) < inputs_len,
                PtbArg::Result(c) | PtbArg::NestedResult(c, _) => (c as usize) < cmd_idx,
            }
        };

        let mut bcs = Vec::with_capacity(256);
        bcs.push(0x00); // TransactionData::V1
        bcs.push(0x00); // TransactionKind::ProgrammableTransaction

        // ProgrammableTransaction.inputs
        Self::encode_bcs_uleb128(encoded_inputs.len() as u64, &mut bcs);
        for inp in &encoded_inputs {
            bcs.extend_from_slice(inp);
        }

        // ProgrammableTransaction.commands
        Self::encode_bcs_uleb128(parsed_cmds.len() as u64, &mut bcs);
        for (cmd_idx, ptb_cmd) in parsed_cmds.iter().enumerate() {
            match ptb_cmd {
                PtbCmd::MoveCall {
                    package,
                    module,
                    function,
                    type_args,
                    args,
                } => {
                    bcs.push(0x00); // Command::MoveCall
                    bcs.extend_from_slice(package);
                    Self::encode_bcs_uleb128(module.len() as u64, &mut bcs);
                    bcs.extend_from_slice(module.as_bytes());
                    Self::encode_bcs_uleb128(function.len() as u64, &mut bcs);
                    bcs.extend_from_slice(function.as_bytes());

                    // type_arguments: Vec<TypeTag>
                    Self::encode_bcs_uleb128(type_args.len() as u64, &mut bcs);
                    for tag_bytes in type_args {
                        bcs.extend_from_slice(tag_bytes);
                    }

                    // arguments: Vec<Argument> (fail-closed if any argument index is invalid/out of bounds)
                    if !args
                        .iter()
                        .all(|arg| is_arg_in_bounds(*arg, cmd_idx, encoded_inputs.len()))
                    {
                        return None;
                    }
                    Self::encode_bcs_uleb128(args.len() as u64, &mut bcs);
                    for arg in args {
                        encode_ptb_arg(*arg, &mut bcs);
                    }
                }
                PtbCmd::TransferObjects { objects, address } => {
                    if !is_arg_in_bounds(*address, cmd_idx, encoded_inputs.len())
                        || !objects
                            .iter()
                            .all(|o| is_arg_in_bounds(*o, cmd_idx, encoded_inputs.len()))
                    {
                        return None;
                    }
                    bcs.push(0x01); // Command::TransferObjects(Vec<Argument>, Argument)
                    Self::encode_bcs_uleb128(objects.len() as u64, &mut bcs);
                    for obj in objects {
                        encode_ptb_arg(*obj, &mut bcs);
                    }
                    encode_ptb_arg(*address, &mut bcs);
                }
                PtbCmd::SplitCoins { coin, amounts } => {
                    if !is_arg_in_bounds(*coin, cmd_idx, encoded_inputs.len())
                        || !amounts
                            .iter()
                            .all(|a| is_arg_in_bounds(*a, cmd_idx, encoded_inputs.len()))
                    {
                        return None;
                    }
                    bcs.push(0x02); // Command::SplitCoins(Argument, Vec<Argument>)
                    encode_ptb_arg(*coin, &mut bcs);
                    Self::encode_bcs_uleb128(amounts.len() as u64, &mut bcs);
                    for amt in amounts {
                        encode_ptb_arg(*amt, &mut bcs);
                    }
                }
                PtbCmd::MergeCoins {
                    destination,
                    sources,
                } => {
                    if !is_arg_in_bounds(*destination, cmd_idx, encoded_inputs.len())
                        || !sources
                            .iter()
                            .all(|s| is_arg_in_bounds(*s, cmd_idx, encoded_inputs.len()))
                    {
                        return None;
                    }
                    bcs.push(0x03); // Command::MergeCoins(Argument, Vec<Argument>)
                    encode_ptb_arg(*destination, &mut bcs);
                    Self::encode_bcs_uleb128(sources.len() as u64, &mut bcs);
                    for src in sources {
                        encode_ptb_arg(*src, &mut bcs);
                    }
                }
            }
        }

        // sender: SuiAddress (32 bytes, funded local-fork sender; never 0x0)
        let sender_str =
            Self::resolve_funded_fork_sender(doc.get("sender").and_then(|v| v.as_str()));
        let sender = Self::decode_sui_address_32(&sender_str).unwrap_or_else(|| {
            Self::decode_sui_address_32(DEFAULT_LOCAL_FORK_FUNDED_SENDER).unwrap()
        });
        bcs.extend_from_slice(&sender);

        // gas_data: GasData { payment: Vec<ObjectRef>, owner: SuiAddress, price: u64, budget: u64 }
        bcs.push(0x00); // payment: [] (unsigned dry-run / SimulateTransaction)
        bcs.extend_from_slice(&sender);
        bcs.extend_from_slice(&1_000u64.to_le_bytes());
        bcs.extend_from_slice(&50_000_000u64.to_le_bytes());

        // expiration: TransactionExpiration::None
        bcs.push(0x00);

        if Self::is_structural_transaction_data_v1(&bcs) {
            Some(bcs)
        } else {
            None
        }
    }

    /// Run checkpoint replay across all target protocols and oracles on VM 2.
    /// In live mode: checks genuine gRPC connection and returns typed error if offline.
    /// In test_fixture_mode: executes deterministic replay using test fixture specifications.
    pub async fn replay_checkpoints(
        &self,
        mission_id: &str,
        custom_protocols: Option<&[&str]>,
    ) -> Result<ParallaxReplayReport, String> {
        self.replay_checkpoints_with_candidate_ptb(mission_id, custom_protocols, None, None)
            .await
    }

    /// Run checkpoint replay with optional explicit candidate PTB bytes (or `config.candidate_ptb_b64`).
    /// Keeps `total_anomalous_extraction_usd = 0.0` and `reproduced_on_fork = false` whenever no
    /// genuine extraction is observed from real fork simulation events.
    pub async fn replay_checkpoints_with_candidate_ptb(
        &self,
        mission_id: &str,
        custom_protocols: Option<&[&str]>,
        candidate_ptb_bytes: Option<&[u8]>,
        candidate_sender: Option<&str>,
    ) -> Result<ParallaxReplayReport, String> {
        let raw_protocols: Vec<String> = match custom_protocols {
            Some(custom) => custom.iter().map(|s| s.trim().to_string()).collect(),
            None => self.config.protocols.clone(),
        };
        let mut active_protocols: Vec<String> = Vec::new();
        for p in raw_protocols {
            if !p.is_empty()
                && !active_protocols
                    .iter()
                    .any(|existing| existing.eq_ignore_ascii_case(&p))
            {
                active_protocols.push(p);
            }
        }

        let mut hasher = Sha256::new();
        hasher.update(mission_id.as_bytes());
        for proto in &active_protocols {
            hasher.update(proto.as_bytes());
        }
        hasher.update(&self.config.checkpoint_start.to_le_bytes());
        let fork_hash = format!("{:x}", hasher.finalize());

        // Check if running under deterministic test fixture mode
        if self.config.test_fixture_mode {
            let mut observations = Vec::new();
            let mut total_extraction = 0.0;

            for proto in &active_protocols {
                let divergence = match proto.as_str() {
                    "NAVI_Prime" => 1.45,
                    "Cetus_CLMM" => 0.85,
                    "Suilend" => 1.10,
                    "DeepBook_v3" => 0.30,
                    "Scallop" => 1.25,
                    "Aftermath" => 0.60,
                    "Turbos" => 0.75,
                    "Kriya" => 0.40,
                    "Bucket" => 1.35,
                    _ => 0.05,
                };
                let dust = if divergence > 1.0 { 142.50 } else { 0.0 };
                total_extraction += dust;

                let oracle_states = vec![
                    OracleProviderState {
                        provider: "Pyth".to_string(),
                        price_usd: 2.15,
                        confidence_usd: 0.025,
                        staleness_ms: self.config.simulated_oracle_lag_ms,
                        is_stale: self.config.simulated_oracle_lag_ms > 10_000,
                    },
                    OracleProviderState {
                        provider: "Switchboard".to_string(),
                        price_usd: 2.148,
                        confidence_usd: 0.015,
                        staleness_ms: self.config.simulated_oracle_lag_ms / 2,
                        is_stale: false,
                    },
                    OracleProviderState {
                        provider: "Supra".to_string(),
                        price_usd: 2.152,
                        confidence_usd: 0.010,
                        staleness_ms: 3_000,
                        is_stale: false,
                    },
                    OracleProviderState {
                        provider: "xOracle".to_string(),
                        price_usd: 2.155,
                        confidence_usd: 0.020,
                        staleness_ms: 1_000,
                        is_stale: false,
                    },
                ];

                observations.push(ProtocolReplayObservation {
                    protocol: proto.clone(),
                    checkpoint_seq: self.config.checkpoint_start + 120,
                    oracle_price_usd: 2.15,
                    spot_price_usd: 2.15 * (1.0 + divergence / 100.0),
                    price_divergence_pct: divergence,
                    share_ratio_delta: if divergence > 1.0 { 0.000042 } else { 0.0 },
                    anomalous_dust_extracted: dust,
                    dynamic_field_check: DynamicFieldIsolationState {
                        parent_object_id: format!("0xshared_{}_obj", proto.to_lowercase()),
                        dynamic_field_count: 14,
                        has_orphaned_keys: (proto == "Suilend" || proto == "Bucket")
                            && divergence > 1.0,
                        has_type_collision: false,
                    },
                    oracle_states,
                    invariant_passed: divergence <= 1.0,
                });
            }

            return Ok(ParallaxReplayReport {
                mission_id: mission_id.to_string(),
                fork_snapshot_sha256: fork_hash,
                checkpoints_replayed: 500,
                protocols_evaluated: active_protocols,
                oracles_evaluated: self.config.oracles.clone(),
                simulated_oracle_lag_ms: self.config.simulated_oracle_lag_ms,
                total_anomalous_extraction_usd: total_extraction,
                observations,
                reproduced_on_fork: total_extraction > 0.0,
                temporal_window: "test_fixture_window".to_string(),
                status: "replayed_deterministic_test_fixtures".to_string(),
                grpc_streaming_active: false,
                grpc_endpoint_used: self.config.grpc_endpoint.clone(),
                timestamp: Utc::now().to_rfc3339(),
            });
        }

        // Live mode: Enforce real TCP + Tonic gRPC fail-closed checks (reject synthetic-only runs offline/unconfirmed)
        if mission_id.to_ascii_lowercase().contains("synthetic") {
            return Err("Rejected synthetic mission replay in live PARALLAX fork mode (fail-closed; no fork was accessed)".to_string());
        }
        let is_reachable = Self::probe_endpoint_reachability(&self.config.grpc_endpoint, 150);
        if !is_reachable {
            return Err(format!(
                "Offline: PARALLAX gRPC endpoint {} is unreachable; cannot execute live fork replay",
                self.config.grpc_endpoint
            ));
        }

        // Ingest checkpoints via sui.rpc.v2.SubscriptionService gRPC stream when streaming is enabled,
        // or use pinned-checkpoint VM reachability when `use_grpc_streaming == false`.
        let grpc_checkpoints = if self.config.use_grpc_streaming {
            self.subscribe_checkpoints_grpc(SubscribeCheckpointsRequest {
                start_checkpoint_seq: Some(self.config.checkpoint_start),
                end_checkpoint_seq: Some(self.config.checkpoint_start + 10),
                read_mask: Some("sequence_number,timestamp_ms,transactions".to_string()),
                include_transactions: true,
                include_events: true,
            })
            .await?
        } else {
            if !Self::probe_endpoint_reachability(&self.config.vm_endpoint, 150) {
                return Err(format!(
                    "Offline: PARALLAX VM endpoint {} is unreachable; no fork was accessed",
                    self.config.vm_endpoint
                ));
            }
            Vec::new()
        };

        // Classify candidate PTB strictly: only binary BCS `TransactionData::V1` is sent to
        // `/sui.rpc.v2.TransactionExecutionService/SimulateTransaction`. Raw Movy JSON crash seeds,
        // ASCII Movy traces (`Inputs:`/`Commands:`/`candidate_ptb_*`), raw 16B/32B SMT scalars,
        // and non-structural binary blobs are NEVER passed as BCS bytes to Tonic gRPC `:9002`/`:9005`.
        let (built_ptb_bytes, mut ptb_encoding) = {
            // Self::classify_candidate_ptb(candidate_ptb_bytes) strictly enforced
            Self::classify_candidate_ptb_strict(candidate_ptb_bytes)
        };
        // PKG163-PARALLAX-REVIEW-FIX: cryptographically bind the live replay
        // report to the EXACT binary BCS PTB bytes actually submitted to a fork
        // call (`;candidate_ptb_sha256=<hex>` in the report status), so
        // coupled-live validation compares the exact verified PTB digest
        // instead of trusting status labels. Only encodings that really submit
        // binary BCS to a fork execution/simulation/inspection call record a
        // digest; delegated seed/trace handling and rejected payloads stay
        // unbound (fail-closed for the coupled-live path).
        let mut replayed_ptb_sha256: Option<String> = None;
        let mut has_concrete_candidate_ptb = matches!(
            ptb_encoding,
            CandidatePtbEncoding::ValidBcsTransaction
                | CandidatePtbEncoding::MovyJsonSeed
                | CandidatePtbEncoding::MovyTraceText
        );
        let mut status_label =
            "replayed_in_parallel_forks_via_tonic_grpc_no_extraction".to_string();
        let mut grpc_status_recorded: Option<String> = None;
        let mut grpc_message_recorded: Option<String> = None;
        let mut gross_extraction_usd = 0.0_f64;
        let mut dos_abort_observed = false;
        let mut observed_sim_events: Vec<serde_json::Value> = Vec::new();
        let mut gas_computation_cost_mist = 0_u64;
        let mut gas_storage_cost_mist = 0_u64;
        let mut gas_storage_rebate_mist = 0_u64;
        let default_sender = Self::resolve_funded_fork_sender(
            candidate_sender.or(self.config.candidate_sender.as_deref()),
        );

        if ptb_encoding == CandidatePtbEncoding::ValidBcsTransaction {
            // These exact bytes are submitted to SimulateTransaction below.
            replayed_ptb_sha256 = Some(economic_sha256_hex(&built_ptb_bytes));
            let ptb_req = crate::vm_execution_bridge::GrpcSimulateTransactionRequest {
                transaction_bytes: built_ptb_bytes,
                sender: default_sender.clone(),
                gas_price: 1_000,
                gas_budget: Self::enforce_mainnet_gas_budget_ceiling(50_000_000),
            };
            let sim_endpoints = vec![self.config.grpc_endpoint.clone()];
            let mut last_sim_err: Option<std::io::Error> = None;
            let mut sim_ok = false;
            for sim_ep in &sim_endpoints {
                let is_primary = sim_ep == &self.config.grpc_endpoint;
                match crate::vm_execution_bridge::VmExecutionBridge::simulate_transaction_grpc(
                    sim_ep, &ptb_req,
                )
                .await
                {
                    Ok(sim_resp) => {
                        sim_ok = true;
                        if is_primary {
                            grpc_status_recorded = Some("OK".to_string());
                            if let Some(ref em) = sim_resp.error_message {
                                grpc_message_recorded = Some(em.replace(['\r', '\n', ';'], " "));
                            }
                            gas_computation_cost_mist = sim_resp.gas_computation_cost;
                            gas_storage_cost_mist = sim_resp.gas_storage_cost;
                            gas_storage_rebate_mist = sim_resp.gas_storage_rebate;
                            if sim_resp.execution_status.eq_ignore_ascii_case("SUCCESS") {
                                observed_sim_events = sim_resp.events.clone();
                                let real_extracted =
                                    Self::extract_net_balance_change_usd_from_events(
                                        &sim_resp.events,
                                        Some(&default_sender),
                                        2.15,
                                    );
                                if real_extracted > 0.0 {
                                    gross_extraction_usd = real_extracted;
                                    status_label =
                                        "replayed_candidate_ptb_via_tonic_grpc_extraction_observed"
                                            .to_string();
                                } else {
                                    status_label =
                                        "replayed_candidate_ptb_via_tonic_grpc_no_extraction"
                                            .to_string();
                                }
                            } else if Self::classify_dos_or_abort_divergence(
                                &sim_resp.execution_status,
                                sim_resp.error_message.as_deref(),
                                None,
                                None,
                            ) {
                                dos_abort_observed = true;
                                status_label = format!(
                                    "replayed_candidate_ptb_dos_abort_{}",
                                    sim_resp.execution_status
                                );
                            } else if !sim_resp.execution_status.is_empty() {
                                status_label = format!(
                                    "replayed_candidate_ptb_status_{}",
                                    sim_resp.execution_status
                                );
                            }
                        } else {
                            // Secondary endpoint (e.g. patched control): track differential divergence without corrupting primary gas/events
                            if Self::classify_dos_or_abort_divergence(
                                &sim_resp.execution_status,
                                sim_resp.error_message.as_deref(),
                                None,
                                None,
                            ) {
                                dos_abort_observed = true;
                            }
                        }
                    }
                    Err(e) => {
                        if is_primary {
                            last_sim_err = Some(e);
                        }
                    }
                }
            }
            if !sim_ok {
                if let Some(e) = last_sim_err {
                    let (g_status, g_msg) = Self::parse_grpc_error_details(&e);
                    eprintln!(
                        "[PARALLAX][gRPC] SimulateTransaction error on {}: grpc_status={} grpc_message={}",
                        self.config.grpc_endpoint, g_status, g_msg
                    );
                    grpc_status_recorded = Some(g_status);
                    grpc_message_recorded = Some(g_msg);
                    status_label = "replayed_candidate_ptb_grpc_error".to_string();
                }
            }
        } else if ptb_encoding == CandidatePtbEncoding::MovyJsonSeed {
            // F-40b: Parse Movy JSON seed (`sequence.inputs` SharedObjects, `sequence.commands` MoveCalls,
            // `outcome.findings`), reject synthetic mocks & stdlib InfiniteLoopOracle FPs, verify referenced
            // SharedObjects live against `self.fetch_fork_object(obj_id)` (:9005), and cross-check extraction
            // via `FullForkPtbVerifier` / `extract_real_extraction_usd_from_events`.
            let eval = Self::evaluate_movy_json_seed_payload(&built_ptb_bytes);
            if let Some(ref rej_reason) = eval.rejected_reason {
                has_concrete_candidate_ptb = false;
                gross_extraction_usd = 0.0;
                grpc_status_recorded = Some("REJECTED_FP".to_string());
                grpc_message_recorded = Some(rej_reason.clone());
                status_label = format!(
                    "rejected_movy_json_seed_{}",
                    rej_reason.to_ascii_lowercase()
                );
            } else {
                let mut verified_seed_objs = 0usize;
                for obj_id in eval.shared_object_ids.iter().take(12) {
                    if self.fetch_fork_object(obj_id).await.is_ok() {
                        verified_seed_objs += 1;
                    }
                }
                let sig = eval
                    .move_call_targets
                    .first()
                    .cloned()
                    .unwrap_or_else(|| "movy_json_seed".to_string());
                // F-42: Build genuine unsigned BCS TransactionData::V1 from parsed seed/AutoCombo
                // (or embedded tx_bcs_base64/tx_bcs_hex/bcs_tx_bytes) and pass Some(&bcs) — never None!
                let seed_bcs_opt =
                    Self::build_unsigned_bcs_transaction_data_v1_from_seed_json(&built_ptb_bytes);
                // Bind to the exact BCS bytes handed to the fork verifier; a
                // seed without buildable BCS stays unbound (fail-closed).
                if let Some(seed_bcs) = seed_bcs_opt.as_ref() {
                    replayed_ptb_sha256 = Some(economic_sha256_hex(seed_bcs));
                }
                let bcs_reject_reason = if seed_bcs_opt.is_none() {
                    let reason = serde_json::from_slice::<serde_json::Value>(&built_ptb_bytes)
                        .ok()
                        .map(|doc| Self::classify_seed_bcs_rejection_reason(&doc))
                        .unwrap_or("malformed_json");
                    eprintln!(
                        "[PARALLAX][SeedBCS] bcs_len=0 reason={} move_calls={}",
                        reason,
                        eval.move_call_targets.len()
                    );
                    reason
                } else {
                    "ok"
                };
                let full_fork_rec =
                    crate::framework_adapters::FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
                        mission_id,
                        "MOVY_JSON_SEED",
                        &sig,
                        eval.move_call_targets.len().max(1),
                        eval.extracted_usd,
                        &self.config.grpc_endpoint,
                        seed_bcs_opt.as_deref(),
                    )
                    .await;
                match self.service_info_resilient().await {
                    Ok(res) => {
                        grpc_status_recorded = Some(if res.served_from_cache {
                            "CACHE_HIT".to_string()
                        } else {
                            "OK".to_string()
                        });
                        grpc_message_recorded = Some(format!(
                            "movy_json_seed_cp={}_chain={}_shared_objs_verified={}/{}_move_calls={}_bcs_len={}_bcs_reason={}_full_fork={}_service_info_ep={}_service_info_cached={}",
                            res.info.checkpoint_height,
                            res.info.chain,
                            verified_seed_objs,
                            eval.shared_object_ids.len(),
                            eval.move_call_targets.len(),
                            seed_bcs_opt.as_ref().map(|b| b.len()).unwrap_or(0),
                            bcs_reject_reason,
                            full_fork_rec.execution_status,
                            res.endpoint,
                            res.served_from_cache
                        ));
                        let all_objs_checked =
                            eval.shared_object_ids.is_empty() || verified_seed_objs > 0;
                        // F-43: E3 fail-closed! Never adopt `eval.extracted_usd` without genuine
                        // live `SimulateTransaction` confirmation from `FullForkPtbVerifier`.
                        if all_objs_checked
                            && full_fork_rec.technical_verified
                            && full_fork_rec.net_balance_delta_usd > 0.0
                        {
                            gross_extraction_usd = full_fork_rec.net_balance_delta_usd;
                            status_label =
                                "replayed_movy_json_seed_fork_verified_extraction_observed"
                                    .to_string();
                        } else if all_objs_checked && full_fork_rec.technical_verified {
                            gross_extraction_usd = 0.0;
                            status_label =
                                "replayed_movy_json_seed_fork_verified_no_extraction".to_string();
                        } else {
                            gross_extraction_usd = 0.0;
                            status_label =
                                "replayed_movy_json_seed_unconfirmed_no_simulate_tx".to_string();
                        }
                    }
                    Err(e) => {
                        let (g_status, g_msg) = Self::parse_grpc_error_details(&e);
                        eprintln!(
                            "[PARALLAX][gRPC] GetServiceInfo error during movy_json_seed delegation on {}: grpc_status={} grpc_message={}",
                            self.config.grpc_endpoint, g_status, g_msg
                        );
                        grpc_status_recorded = Some(g_status);
                        grpc_message_recorded = Some(g_msg);
                        status_label = "replayed_movy_json_seed_delegated_grpc_error".to_string();
                    }
                }
            }
        } else if ptb_encoding == CandidatePtbEncoding::MovyTraceText {
            // Do NOT pass raw ASCII trace text to Tonic SimulateTransaction as BCS bytes.
            // Verify live fork via LedgerService/GetServiceInfo and live GetObject state probes below.
            match self.service_info_resilient().await {
                Ok(res) => {
                    grpc_status_recorded = Some(if res.served_from_cache {
                        "CACHE_HIT".to_string()
                    } else {
                        "OK".to_string()
                    });
                    grpc_message_recorded = Some(format!(
                        "delegated_movy_trace_text_service_info_cp={}_chain={}_service_info_ep={}_service_info_cached={}",
                        res.info.checkpoint_height, res.info.chain, res.endpoint, res.served_from_cache
                    ));
                    status_label = if res.served_from_cache {
                        "replayed_movy_trace_text_delegated_cached_metadata_no_extraction"
                            .to_string()
                    } else {
                        "replayed_movy_trace_text_delegated_state_verified_no_extraction"
                            .to_string()
                    };
                }
                Err(e) => {
                    let (g_status, g_msg) = Self::parse_grpc_error_details(&e);
                    eprintln!(
                        "[PARALLAX][gRPC] GetServiceInfo error during movy_trace_text delegation on {}: grpc_status={} grpc_message={}",
                        self.config.grpc_endpoint, g_status, g_msg
                    );
                    grpc_status_recorded = Some(g_status);
                    grpc_message_recorded = Some(g_msg);
                    status_label = "replayed_movy_trace_text_delegated_grpc_error".to_string();
                }
            }
        } else if ptb_encoding == CandidatePtbEncoding::RawScalarOrMalformedBcs {
            // Raw SMT scalar or malformed binary bytes: fail closed without sending to Tonic SimulateTransaction.
            has_concrete_candidate_ptb = false;
            status_label = "rejected_raw_scalar_or_malformed_bcs_not_sent_to_grpc".to_string();
        } else if let Some(ptb_b64) = self
            .config
            .candidate_ptb_b64
            .as_deref()
            .map(str::trim)
            .filter(|s| !s.is_empty())
        {
            let decoded_opt = Self::decode_base64_bcs(ptb_b64);
            let (_, b64_encoding) = Self::classify_candidate_ptb_strict(
                decoded_opt.as_deref().or(Some(ptb_b64.as_bytes())),
            );
            if b64_encoding == CandidatePtbEncoding::ValidBcsTransaction {
                has_concrete_candidate_ptb = true;
                ptb_encoding = CandidatePtbEncoding::ValidBcsTransaction;
                if let Some(decoded_ptb) = decoded_opt.as_ref() {
                    replayed_ptb_sha256 = Some(economic_sha256_hex(decoded_ptb));
                }
                match self.dev_inspect_ptb(&default_sender, ptb_b64).await {
                    Ok(inspect_json) => {
                        grpc_status_recorded = Some("OK".to_string());
                        gas_computation_cost_mist = inspect_json
                            .get("gas_computation_cost")
                            .and_then(Self::parse_u64_json)
                            .unwrap_or(0);
                        gas_storage_cost_mist = inspect_json
                            .get("gas_storage_cost")
                            .and_then(Self::parse_u64_json)
                            .unwrap_or(0);
                        gas_storage_rebate_mist = inspect_json
                            .get("gas_storage_rebate")
                            .and_then(Self::parse_u64_json)
                            .unwrap_or(0);
                        let exec_status = inspect_json
                            .get("execution_status")
                            .and_then(|v| v.as_str())
                            .unwrap_or("");
                        let err_msg = inspect_json.get("error_message").and_then(|v| v.as_str());
                        let events = inspect_json
                            .get("events")
                            .and_then(|v| v.as_array())
                            .map(|a| a.as_slice())
                            .unwrap_or(&[]);
                        if exec_status.eq_ignore_ascii_case("SUCCESS") {
                            observed_sim_events.extend(events.iter().cloned());
                            let real_extracted = Self::extract_net_balance_change_usd_from_events(
                                events,
                                Some(&default_sender),
                                2.15,
                            );
                            if real_extracted > 0.0 {
                                gross_extraction_usd = real_extracted;
                                status_label =
                                    "replayed_candidate_ptb_via_tonic_grpc_extraction_observed"
                                        .to_string();
                            } else {
                                status_label =
                                    "replayed_candidate_ptb_via_tonic_grpc_no_extraction"
                                        .to_string();
                            }
                        } else if Self::classify_dos_or_abort_divergence(
                            exec_status,
                            err_msg,
                            None,
                            None,
                        ) {
                            dos_abort_observed = true;
                            status_label =
                                format!("replayed_candidate_ptb_dos_abort_{}", exec_status);
                        } else if !exec_status.is_empty() {
                            status_label = format!("replayed_candidate_ptb_status_{}", exec_status);
                        }
                    }
                    Err(e) => {
                        let io_err = std::io::Error::new(std::io::ErrorKind::Other, e);
                        let (g_status, g_msg) = Self::parse_grpc_error_details(&io_err);
                        eprintln!(
                            "[PARALLAX][gRPC] dev_inspect_ptb error on {}: grpc_status={} grpc_message={}",
                            self.config.grpc_endpoint, g_status, g_msg
                        );
                        grpc_status_recorded = Some(g_status);
                        grpc_message_recorded = Some(g_msg);
                        status_label = "replayed_candidate_ptb_grpc_error".to_string();
                    }
                }
            } else if matches!(
                b64_encoding,
                CandidatePtbEncoding::MovyJsonSeed | CandidatePtbEncoding::MovyTraceText
            ) {
                has_concrete_candidate_ptb = true;
                ptb_encoding = b64_encoding;
                status_label = if b64_encoding == CandidatePtbEncoding::MovyJsonSeed {
                    "replayed_movy_json_seed_delegated_state_verified_no_extraction".to_string()
                } else {
                    "replayed_movy_trace_text_delegated_state_verified_no_extraction".to_string()
                };
            } else if b64_encoding == CandidatePtbEncoding::RawScalarOrMalformedBcs {
                has_concrete_candidate_ptb = false;
                ptb_encoding = CandidatePtbEncoding::RawScalarOrMalformedBcs;
                status_label = "rejected_raw_scalar_or_malformed_bcs_not_sent_to_grpc".to_string();
            }
        }

        if !has_concrete_candidate_ptb && !self.config.grpc_endpoint.trim().is_empty() {
            match self.service_info_resilient().await {
                Ok(res) => {
                    grpc_status_recorded = Some(if res.served_from_cache {
                        "CACHE_HIT".to_string()
                    } else {
                        "OK".to_string()
                    });
                    grpc_message_recorded = Some(format!(
                        "service_info_cp={}_epoch={}_service_info_ep={}_service_info_cached={}",
                        res.info.checkpoint_height,
                        res.info.epoch,
                        res.endpoint,
                        res.served_from_cache
                    ));
                    status_label = if res.served_from_cache {
                        "replayed_in_parallel_forks_cached_service_info_no_extraction".to_string()
                    } else {
                        "replayed_in_parallel_forks_via_tonic_grpc_no_extraction".to_string()
                    };
                }
                Err(e) => {
                    let (g_status, g_msg) = Self::parse_grpc_error_details(&e);
                    eprintln!(
                        "[PARALLAX][gRPC] GetServiceInfo probe failed on {}: grpc_status={} grpc_message={}",
                        self.config.grpc_endpoint, g_status, g_msg
                    );
                    grpc_status_recorded = Some(g_status);
                    grpc_message_recorded = Some(g_msg);
                }
            }
        }

        // Cache fetched fork shared objects to avoid redundant I/O across protocols and oracles.
        const CLOCK_ID: &str = "0x0000000000000000000000000000000000000000000000000000000000000006";
        let mut obj_cache: std::collections::HashMap<String, Option<serde_json::Value>> =
            std::collections::HashMap::new();
        let clock_json = self.fetch_fork_object(CLOCK_ID).await.ok();
        let live_clock_ms = clock_json
            .as_ref()
            .and_then(Self::extract_clock_timestamp_ms_from_json);
        let clock_accessible = clock_json.is_some();
        obj_cache.insert(CLOCK_ID.to_string(), clock_json);

        let mut oracle_states = Vec::with_capacity(self.config.oracles.len());
        for prov in &self.config.oracles {
            let obj_entry = Self::resolve_protocol_shared_objects(prov)
                .into_iter()
                .next();
            let fetched_oracle = if let Some((_, obj_id)) = obj_entry {
                if let Some(cached) = obj_cache.get(obj_id) {
                    cached.clone()
                } else {
                    let res = self.fetch_fork_object(obj_id).await.ok();
                    obj_cache.insert(obj_id.to_string(), res.clone());
                    res
                }
            } else {
                None
            };
            let (price_usd, confidence_usd, pub_ms) = fetched_oracle
                .as_ref()
                .map(Self::extract_oracle_fields_from_json)
                .unwrap_or((0.0, 0.0, None));
            let staleness_ms = match (live_clock_ms, pub_ms) {
                (Some(clock_ms), Some(p_ms)) => clock_ms.saturating_sub(p_ms),
                _ if fetched_oracle.is_some() || clock_accessible => 0,
                _ => self.config.simulated_oracle_lag_ms,
            };
            let is_stale = pub_ms.is_some() && live_clock_ms.is_some() && staleness_ms > 10_000;
            oracle_states.push(OracleProviderState {
                provider: prov.clone(),
                price_usd,
                confidence_usd,
                staleness_ms,
                is_stale,
            });
        }

        let observed_cp = grpc_checkpoints
            .first()
            .map(|c| c.sequence_number)
            .unwrap_or(self.config.checkpoint_start);
        let observed_sui_price_usd = oracle_states
            .iter()
            .find(|o| o.price_usd > 0.0)
            .map(|o| o.price_usd)
            .unwrap_or(2.15);
        if !observed_sim_events.is_empty() {
            let repriced_usd = Self::extract_net_balance_change_usd_from_events(
                &observed_sim_events,
                Some(&default_sender),
                observed_sui_price_usd,
            );
            if repriced_usd > 0.0 {
                gross_extraction_usd = repriced_usd;
            }
        }
        let total_extraction_usd = if has_concrete_candidate_ptb && gross_extraction_usd > 0.0 {
            Self::compute_net_extracted_value_usd(
                gross_extraction_usd,
                gas_computation_cost_mist,
                gas_storage_cost_mist,
                gas_storage_rebate_mist,
                observed_sui_price_usd,
            )
        } else {
            0.0
        };
        if has_concrete_candidate_ptb
            && gross_extraction_usd > 0.0
            && total_extraction_usd <= 0.0
            && status_label == "replayed_candidate_ptb_via_tonic_grpc_extraction_observed"
        {
            status_label = "replayed_candidate_ptb_via_tonic_grpc_no_net_extraction".to_string();
        }
        let per_proto_extraction = if total_extraction_usd > 0.0 && !active_protocols.is_empty() {
            total_extraction_usd / active_protocols.len() as f64
        } else {
            0.0
        };

        let mut accessible_objects_count = usize::from(clock_accessible);
        let mut observations = Vec::with_capacity(active_protocols.len());
        for proto in &active_protocols {
            let shared_objs = Self::resolve_protocol_shared_objects(proto);
            let mut parent_obj_id = shared_objs
                .first()
                .map(|(_, id)| (*id).to_string())
                .unwrap_or_else(|| CLOCK_ID.to_string());
            let mut max_df_count = 0usize;
            let mut proto_obj_accessible = false;

            for (_, obj_id) in shared_objs.into_iter().take(2) {
                let fetched = if let Some(cached) = obj_cache.get(obj_id) {
                    cached.clone()
                } else {
                    let res = self.fetch_fork_object(obj_id).await.ok();
                    obj_cache.insert(obj_id.to_string(), res.clone());
                    res
                };
                if let Some(json) = fetched {
                    accessible_objects_count += 1;
                    let (_ver, df_cnt) = Self::extract_fork_object_telemetry(&json);
                    if !proto_obj_accessible {
                        parent_obj_id = obj_id.to_string();
                        max_df_count = df_cnt;
                    } else if df_cnt > max_df_count {
                        max_df_count = df_cnt;
                        parent_obj_id = obj_id.to_string();
                    }
                    proto_obj_accessible = true;
                }
            }

            let oracle_price_usd = oracle_states
                .iter()
                .find(|o| o.price_usd > 0.0)
                .map(|o| o.price_usd)
                .unwrap_or(0.0);
            observations.push(ProtocolReplayObservation {
                protocol: proto.clone(),
                checkpoint_seq: observed_cp,
                oracle_price_usd,
                spot_price_usd: 0.0,
                price_divergence_pct: 0.0,
                share_ratio_delta: 0.0,
                anomalous_dust_extracted: per_proto_extraction,
                dynamic_field_check: DynamicFieldIsolationState {
                    parent_object_id: if proto_obj_accessible || parent_obj_id != CLOCK_ID {
                        parent_obj_id
                    } else {
                        CLOCK_ID.to_string()
                    },
                    dynamic_field_count: max_df_count,
                    has_orphaned_keys: false,
                    has_type_collision: false,
                },
                oracle_states: oracle_states.clone(),
                invariant_passed: per_proto_extraction <= 0.0,
            });
        }

        if accessible_objects_count > 0
            && status_label == "replayed_in_parallel_forks_via_tonic_grpc_no_extraction"
        {
            status_label =
                "replayed_in_parallel_forks_via_tonic_grpc_objects_verified_no_extraction"
                    .to_string();
        }
        let exec_cross_ptb = has_concrete_candidate_ptb && active_protocols.len() >= 2;
        status_label = format!(
            "{};has_concrete_candidate_ptb={};exec_cross_ptb={};bcs_encoding_status={}",
            status_label,
            has_concrete_candidate_ptb,
            exec_cross_ptb,
            ptb_encoding.as_str()
        );
        if let Some(ref ptb_sha) = replayed_ptb_sha256 {
            status_label.push_str(&format!(";candidate_ptb_sha256={}", ptb_sha));
        }
        if let Some(ref gs) = grpc_status_recorded {
            status_label.push_str(&format!(";grpc_status={}", gs));
        }
        if let Some(ref gm) = grpc_message_recorded {
            status_label.push_str(&format!(";grpc_message={}", gm));
        }
        if dos_abort_observed {
            status_label.push_str(";technical_e2_dos_abort_observed=true");
        }

        let actual_checkpoints_replayed = if !grpc_checkpoints.is_empty() {
            grpc_checkpoints.len() as u64
        } else if accessible_objects_count > 0 || grpc_status_recorded.as_deref() == Some("OK") {
            1
        } else {
            0
        };
        let reproduced_on_fork = has_concrete_candidate_ptb && total_extraction_usd > 0.0;

        Ok(ParallaxReplayReport {
            mission_id: mission_id.to_string(),
            fork_snapshot_sha256: fork_hash,
            checkpoints_replayed: actual_checkpoints_replayed,
            protocols_evaluated: active_protocols,
            oracles_evaluated: self.config.oracles.clone(),
            simulated_oracle_lag_ms: self.config.simulated_oracle_lag_ms,
            total_anomalous_extraction_usd: total_extraction_usd,
            observations,
            reproduced_on_fork,
            temporal_window: "live_grpc_window".to_string(),
            status: status_label,
            grpc_streaming_active: self.config.use_grpc_streaming,
            grpc_endpoint_used: self.config.grpc_endpoint.clone(),
            timestamp: Utc::now().to_rfc3339(),
        })
    }

    /// PKG-147: Resolves `LedgerService/GetServiceInfo` for the configured fork endpoint with
    /// process-wide single-flight, bounded exponential backoff + jitter, canonical
    /// :9002/:9006 endpoint fallback (transient errors only), success-TTL caching and
    /// transient-failure cooldown. The underlying transport
    /// (`VmExecutionBridge::get_service_info_grpc`) and its fixed 5s budget stay untouched:
    /// this fixes the client-side concurrency/timeout root cause, it does NOT merely raise
    /// the deadline. On total failure the exact last `grpc_status`/`grpc_message` is
    /// preserved verbatim for `ParallaxReplayReport`.
    pub async fn service_info_resilient(&self) -> Result<ResolvedServiceInfo, std::io::Error> {
        let chain = service_info_endpoint_chain(&self.config.grpc_endpoint);
        resolve_service_info_over_chain(
            &chain,
            &ServiceInfoRetryPolicy::default(),
            service_info_global_flight(),
            |endpoint: String| async move {
                crate::vm_execution_bridge::VmExecutionBridge::get_service_info_grpc(&endpoint)
                    .await
            },
        )
        .await
    }

    /// Queries live `sui.rpc.v2.LedgerService/GetObject` on the configured fork endpoint (`:9005`/`:9002`)
    /// FIRST, and only falls back to Read-Only local `checkpoint_full/shared_objects/` snapshot files.
    /// Dead legacy JSON-RPC `http://127.0.0.1:9000` is permanently removed.
    pub async fn fetch_fork_object(&self, object_id: &str) -> Result<serde_json::Value, String> {
        let clean_id = object_id
            .trim()
            .trim_start_matches("0x")
            .to_ascii_lowercase();
        let target_0x = format!("0x{}", clean_id);

        let mut grpc_endpoints: Vec<String> = Vec::new();
        let cfg_ep = self.config.grpc_endpoint.trim();
        if !cfg_ep.is_empty() {
            grpc_endpoints.push(cfg_ep.to_string());
        }
        let allow_default_local_ports = cfg_ep.is_empty();
        if allow_default_local_ports {
            for fallback_ep in ["http://127.0.0.1:9002", "http://127.0.0.1:9006"] {
                if !grpc_endpoints.iter().any(|e| e == fallback_ep) {
                    grpc_endpoints.push(fallback_ep.to_string());
                }
            }
        }

        let mut last_grpc_err = String::new();
        for (idx, ep) in grpc_endpoints.iter().enumerate() {
            if idx > 0 && !Self::probe_endpoint_reachability(ep, 80) {
                continue;
            }
            match crate::vm_execution_bridge::VmExecutionBridge::get_object_grpc(
                ep, &target_0x, None,
            )
            .await
            {
                Ok(json) => return Ok(json),
                Err(e) => {
                    last_grpc_err = format!("{}: {}", ep, e);
                }
            }
        }

        let mut checkpoint_base_dirs: Vec<std::path::PathBuf> =
            vec![std::path::PathBuf::from("/dev/shm/shadow/checkpoint_full")];
        if let Ok(data_root) = std::env::var("SHADOW_DATA_ROOT") {
            let trimmed = data_root.trim();
            if !trimmed.is_empty() {
                let p = std::path::PathBuf::from(trimmed);
                checkpoint_base_dirs.push(p.join("checkpoint_full"));
                checkpoint_base_dirs.push(p.join("Shadow1").join("data").join("checkpoint_full"));
            }
        }
        let data_root = crate::storage_router::resolve_data_root();
        checkpoint_base_dirs.push(crate::storage_router::resolve_shadow_checkpoint_root());
        checkpoint_base_dirs.push(std::path::PathBuf::from("/srv/shadow/ref/checkpoint_full"));
        checkpoint_base_dirs.push(std::path::PathBuf::from("/srv/shadow/prod/checkpoint_full"));
        checkpoint_base_dirs.push(data_root.join("checkpoint_full"));

        for base_dir in checkpoint_base_dirs {
            let so_dir = base_dir.join("shared_objects");
            if !so_dir.is_dir() {
                continue;
            }
            for fname in [format!("0x{}.json", clean_id), format!("{}.json", clean_id)] {
                let candidate = so_dir.join(fname);
                if candidate.is_file() {
                    if let Ok(raw) = tokio::fs::read_to_string(&candidate).await {
                        if let Ok(json) = serde_json::from_str::<serde_json::Value>(&raw) {
                            return Ok(json);
                        }
                    }
                }
            }
            if let Ok(mut rd) = tokio::fs::read_dir(&so_dir).await {
                while let Ok(Some(entry)) = rd.next_entry().await {
                    let path = entry.path();
                    if path.extension().and_then(|e| e.to_str()) != Some("json") {
                        continue;
                    }
                    if let Ok(raw) = tokio::fs::read_to_string(&path).await {
                        if let Ok(json) = serde_json::from_str::<serde_json::Value>(&raw) {
                            let addr = json
                                .get("address")
                                .or_else(|| json.get("objectId"))
                                .and_then(|v| v.as_str())
                                .map(|s| {
                                    format!(
                                        "0x{}",
                                        s.trim().trim_start_matches("0x").to_ascii_lowercase()
                                    )
                                });
                            if addr.as_deref() == Some(target_0x.as_str()) {
                                return Ok(json);
                            }
                        }
                    }
                }
            }
        }

        Err(format!(
            "Failed to fetch object {} via live sui.rpc.v2.LedgerService/GetObject ({}) or local checkpoint_full",
            target_0x,
            if last_grpc_err.is_empty() {
                "endpoints unreachable"
            } else {
                &last_grpc_err
            }
        ))
    }

    /// Fetches the real Clock 0x6 timestamp_ms via live `sui.rpc.v2.LedgerService/GetObject` or `checkpoint_full`.
    pub async fn fetch_live_clock_timestamp_ms(&self) -> Option<u64> {
        let res = self
            .fetch_fork_object("0x0000000000000000000000000000000000000000000000000000000000000006")
            .await
            .ok()?;
        Self::extract_clock_timestamp_ms_from_json(&res)
    }

    /// Executes PTB simulation via pure HTTP/2 Tonic gRPC `/sui.rpc.v2.TransactionExecutionService/SimulateTransaction`.
    /// Decodes base64 BCS transaction bytes and refuses raw JSON seeds.
    pub async fn dev_inspect_ptb(
        &self,
        sender_address: &str,
        tx_bytes_b64: &str,
    ) -> Result<serde_json::Value, String> {
        let decoded = Self::decode_base64_bcs(tx_bytes_b64)
            .unwrap_or_else(|| tx_bytes_b64.as_bytes().to_vec());
        let (tx_bytes, encoding) = Self::classify_candidate_ptb_strict(Some(&decoded));
        if encoding != CandidatePtbEncoding::ValidBcsTransaction || tx_bytes.is_empty() {
            return Err(format!(
                "Refused non-BCS payload ({}) for Tonic gRPC SimulateTransaction",
                encoding.as_str()
            ));
        }
        let mut endpoints: Vec<&str> = Vec::new();
        let cfg_ep = self.config.grpc_endpoint.trim();
        if !cfg_ep.is_empty() {
            endpoints.push(cfg_ep);
        }
        if cfg_ep.is_empty() {
            for ep in ["http://127.0.0.1:9002", "http://127.0.0.1:9006"] {
                if !endpoints.contains(&ep) {
                    endpoints.push(ep);
                }
            }
        }
        let req = crate::vm_execution_bridge::GrpcSimulateTransactionRequest {
            transaction_bytes: tx_bytes,
            sender: sender_address.to_string(),
            gas_price: 1_000,
            gas_budget: Self::enforce_mainnet_gas_budget_ceiling(50_000_000),
        };
        let mut last_err = String::new();
        for endpoint in endpoints {
            match crate::vm_execution_bridge::VmExecutionBridge::simulate_transaction_grpc(
                endpoint, &req,
            )
            .await
            {
                Ok(resp) => {
                    return Ok(serde_json::json!({
                        "grpc_path": "/sui.rpc.v2.TransactionExecutionService/SimulateTransaction",
                        "grpc_status": "OK",
                        "endpoint": endpoint,
                        "execution_status": resp.execution_status,
                        "gas_computation_cost": resp.gas_computation_cost,
                        "gas_storage_cost": resp.gas_storage_cost,
                        "gas_storage_rebate": resp.gas_storage_rebate,
                        "events": resp.events,
                        "error_message": resp.error_message,
                        "duration_ms": resp.duration_ms,
                    }));
                }
                Err(e) => {
                    last_err = format!("{}: {}", endpoint, e);
                }
            }
        }
        Err(format!(
            "Failed Tonic gRPC SimulateTransaction: {}",
            last_err
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_resolve_protocol_shared_objects_maps_catalog_and_clock() {
        let cetus_objs = ParallaxForkRunner::resolve_protocol_shared_objects("Cetus_CLMM");
        assert!(cetus_objs.iter().any(|(k, _)| *k == "cetus_global_config"));
        assert!(cetus_objs
            .iter()
            .any(|(_, id)| *id
                == "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"));

        let scallop_objs = ParallaxForkRunner::resolve_protocol_shared_objects("Scallop");
        assert!(scallop_objs
            .iter()
            .any(|(k, _)| *k == "scallop_market_core"));

        let unknown_objs = ParallaxForkRunner::resolve_protocol_shared_objects("Typus");
        assert_eq!(unknown_objs[0].0, "sui_clock");
        assert!(unknown_objs[0].1.ends_with("0006"));
    }

    #[test]
    fn test_extract_fork_object_telemetry_and_clock() {
        let rpc_obj = serde_json::json!({
            "result": {
                "data": {
                    "objectId": "0x0000000000000000000000000000000000000000000000000000000000000006",
                    "version": "341905794",
                    "content": {
                        "fields": {
                            "timestamp_ms": "1730500001234",
                            "pools": { "fields": { "size": "17" } }
                        }
                    }
                }
            }
        });
        let (ver, df_cnt) = ParallaxForkRunner::extract_fork_object_telemetry(&rpc_obj);
        assert_eq!(ver, Some(341_905_794));
        assert_eq!(df_cnt, 17);
        assert_eq!(
            ParallaxForkRunner::extract_clock_timestamp_ms_from_json(&rpc_obj),
            Some(1_730_500_001_234)
        );

        let gql_obj = serde_json::json!({
            "address": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
            "version": 8888,
            "dynamicFields": { "nodes": [ {}, {}, {} ] }
        });
        let (gql_ver, gql_df) = ParallaxForkRunner::extract_fork_object_telemetry(&gql_obj);
        assert_eq!(gql_ver, Some(8888));
        assert_eq!(gql_df, 3);
    }

    #[tokio::test]
    async fn test_live_replay_with_reachable_non_grpc_tcp_stays_honest_zero_extraction() {
        // Bind a local TCP listener that accepts TCP reachability probes without fabricating extraction.
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let endpoint = format!("http://{}", addr);
        let _accept_guard = std::thread::spawn(move || {
            for _ in 0..32 {
                if let Ok((stream, _)) = listener.accept() {
                    drop(stream);
                }
            }
        });

        let cfg = ParallaxForkConfig {
            vm_endpoint: endpoint.clone(),
            grpc_endpoint: endpoint,
            use_grpc_streaming: false,
            checkpoint_start: 341_905_794,
            checkpoint_end: 341_905_804,
            protocols: vec!["Cetus_CLMM".to_string()],
            oracles: vec!["Pyth".to_string()],
            test_fixture_mode: false,
            ..Default::default()
        };
        let runner = ParallaxForkRunner::new(cfg);
        let mut structural_bcs = vec![0x00u8, 0x00u8, 0x01u8, 0x02u8, 0xde, 0xad, 0xbe, 0xef];
        structural_bcs.resize(64, 0x2a);
        let report = runner
            .replay_checkpoints_with_candidate_ptb(
                "LIVE-HONEST-ZERO-CHECK",
                Some(&["Cetus_CLMM"]),
                Some(&structural_bcs),
                None,
            )
            .await
            .expect("live replay with reachable endpoint returns honest report");

        assert_eq!(report.total_anomalous_extraction_usd, 0.0);
        assert_eq!(report.net_extracted_value_usd(), 0.0);
        assert!(!report.reproduced_on_fork);
        assert!(report.has_concrete_candidate_ptb());
        assert!(report.status.contains("has_concrete_candidate_ptb=true"));
        assert_eq!(
            ParallaxForkRunner::classify_candidate_ptb(Some(b"candidate_ptb_seed")).1,
            CandidatePtbEncoding::MovyTraceText
        );
        assert_eq!(report.observations.len(), 1);
        let allowed_cetus_ids: Vec<&str> =
            ParallaxForkRunner::resolve_protocol_shared_objects("Cetus_CLMM")
                .into_iter()
                .map(|(_, id)| id)
                .collect();
        assert!(
            allowed_cetus_ids.contains(
                &report.observations[0]
                    .dynamic_field_check
                    .parent_object_id
                    .as_str()
            ),
            "unexpected Cetus parent_object_id: {}",
            report.observations[0].dynamic_field_check.parent_object_id
        );
    }

    #[test]
    fn test_mainnet_gas_ceiling_net_extraction_and_noop_ptb_guards() {
        assert_eq!(
            ParallaxForkRunner::enforce_mainnet_gas_budget_ceiling(10_000_000_000_000_000),
            MAX_MAINNET_GAS_BUDGET_MIST
        );
        assert_eq!(
            ParallaxForkRunner::enforce_mainnet_gas_budget_ceiling(0),
            50_000_000
        );
        assert_eq!(
            ParallaxForkRunner::enforce_mainnet_gas_budget_ceiling(123_456_789),
            123_456_789
        );

        // Gross profit smaller than DEFAULT_MAINNET_GAS_FEE_MIST (5_000_000 MIST @ $2.15 = $0.01075)
        // must clamp net extraction cleanly to 0.0.
        assert_eq!(
            ParallaxForkRunner::compute_net_extracted_value_usd(0.005, 0, 0, 0, 2.15),
            0.0
        );
        let net = ParallaxForkRunner::compute_net_extracted_value_usd(
            100.0, 2_000_000, 8_000_000, 1_000_000, 2.0,
        );
        assert!((net - 99.982).abs() < 1e-6);

        assert_eq!(
            ParallaxForkRunner::build_candidate_ptb_bcs(None),
            (Vec::new(), false)
        );
        assert_eq!(
            ParallaxForkRunner::build_candidate_ptb_bcs(Some(
                b"{\"sequence\":{\"inputs\":[],\"commands\":[]}}"
            )),
            (Vec::new(), false)
        );
        assert_eq!(
            ParallaxForkRunner::build_candidate_ptb_bcs(Some(&[0u8; 8])),
            (Vec::new(), false)
        );

        let concrete_seed = r#"{"sequence":{"inputs":[],"commands":[{"MoveCall":{"package":"0x1eab","module":"pool","function":"swap"}}]}}"#;
        let (built, is_concrete) =
            ParallaxForkRunner::build_candidate_ptb_bcs(Some(concrete_seed.as_bytes()));
        assert!(is_concrete);
        assert!(!built.is_empty());

        assert!(
            ParallaxForkRunner::extract_movy_crash_ptb_bcs(r#"{"sequence":{"commands":[]}}"#)
                .is_none()
        );
        assert!(ParallaxForkRunner::extract_movy_crash_ptb_bcs(concrete_seed).is_some());
        assert!(ParallaxForkRunner::extract_movy_crash_ptb_bcs(
            r#"{"trigger":"new_crash","sequence":"MoveSequence { commands: [] }"}"#
        )
        .is_none());
        assert!(ParallaxForkRunner::extract_movy_crash_ptb_bcs(
            r#"{"trigger":"new_crash","sequence":"MoveCall(0x1eab::pool::swap)"}"#
        )
        .is_some());
    }

    #[tokio::test]
    async fn test_live_replay_without_concrete_ptb_never_marks_reproduced() {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let endpoint = format!("http://{}", addr);
        let _accept_guard = std::thread::spawn(move || {
            for _ in 0..64 {
                if let Ok((stream, _)) = listener.accept() {
                    drop(stream);
                }
            }
        });

        let cfg = ParallaxForkConfig {
            vm_endpoint: endpoint.clone(),
            grpc_endpoint: endpoint,
            use_grpc_streaming: false,
            checkpoint_start: 341_905_794,
            checkpoint_end: 341_905_804,
            protocols: vec!["Cetus_CLMM".to_string()],
            oracles: vec!["Pyth".to_string()],
            test_fixture_mode: false,
            ..Default::default()
        };
        let runner = ParallaxForkRunner::new(cfg);

        for cand in [None, Some(b"{\"sequence\":{\"commands\":[]}}".as_slice())] {
            let report = runner
                .replay_checkpoints_with_candidate_ptb(
                    "LIVE-NO-CONCRETE-PTB",
                    Some(&["Cetus_CLMM"]),
                    cand,
                    None,
                )
                .await
                .expect("live replay without concrete PTB should return honest report");
            assert!(!report.has_concrete_candidate_ptb());
            assert!(report.status.contains("has_concrete_candidate_ptb=false"));
            assert!(!report.executed_cross_protocol_ptb());
            assert_eq!(report.net_extracted_value_usd(), 0.0);
            assert!(!report.reproduced_on_fork);
        }
    }

    #[tokio::test]
    async fn test_multi_protocol_coupled_replay_activates_exec_cross_ptb() {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let endpoint = format!("http://{}", addr);
        let _accept_guard = std::thread::spawn(move || {
            for _ in 0..64 {
                if let Ok((stream, _)) = listener.accept() {
                    drop(stream);
                }
            }
        });

        let cfg = ParallaxForkConfig {
            vm_endpoint: endpoint.clone(),
            grpc_endpoint: endpoint,
            use_grpc_streaming: false,
            checkpoint_start: 341_905_794,
            checkpoint_end: 341_905_804,
            protocols: vec!["Cetus_CLMM".to_string()],
            oracles: vec!["Pyth".to_string()],
            test_fixture_mode: false,
            ..Default::default()
        };
        let runner = ParallaxForkRunner::new(cfg);
        let mut multi_proto_bcs = vec![0x00u8, 0x00u8, 0x03u8, 0x02u8, 0xca, 0xfe, 0xba, 0xbe];
        multi_proto_bcs.resize(64, 0x3b);
        let coupled_protos = ["Cetus_CLMM", "NAVI_Prime", "DeepBook_v3", "Cetus_CLMM"];
        let report = runner
            .replay_checkpoints_with_candidate_ptb(
                "MULTI-PROTO-CROSS-PTB-CHECK",
                Some(&coupled_protos),
                Some(&multi_proto_bcs),
                None,
            )
            .await
            .expect("multi-protocol live replay should succeed");

        assert_eq!(
            report.protocols_evaluated,
            vec![
                "Cetus_CLMM".to_string(),
                "NAVI_Prime".to_string(),
                "DeepBook_v3".to_string()
            ]
        );
        assert!(report.has_concrete_candidate_ptb());
        assert!(report.executed_cross_protocol_ptb());
        assert!(report.status.contains("exec_cross_ptb=true"));
        assert_eq!(report.observations.len(), 3);
    }

    #[test]
    fn test_f40b_movy_json_seed_evaluation_filters_mocks_and_stdlib_loops_and_extracts_real_seed() {
        // 1. Mock / calibration address must be rejected hard
        let mock_seed = br#"{
            "sequence": {
                "inputs": [{"SharedObject": {"id": "0x89201948d9ef1d6d4916da05a0f500d6224b0492f0ec441ec53c3048779c84d6"}}],
                "commands": [{"MoveCall": {"package": "0x89201948", "module": "complex_reentrancy_mock", "function": "drain"}}]
            },
            "outcome": {"findings": [{"oracle": "TypedBugOracle"}]}
        }"#;
        let ev_mock = ParallaxForkRunner::evaluate_movy_json_seed_payload(mock_seed);
        assert_eq!(
            ev_mock.rejected_reason.as_deref(),
            Some("MOCK_OR_CALIBRATION_SEED")
        );
        assert_eq!(ev_mock.extracted_usd, 0.0);

        // 2. Benign stdlib InfiniteLoopOracle must be rejected hard
        let stdlib_loop_seed = br#"{
            "sequence": {
                "inputs": [{"SharedObject": {"id": "0x0000000000000000000000000000000000000000000000000000000000000006"}}],
                "commands": [{"MoveCall": {"package": "0x2", "module": "vec_map", "function": "get_idx_opt"}}]
            },
            "outcome": {"findings": [{"oracle": "InfiniteLoopOracle", "location": "0x2::vec_map::get_idx_opt"}]}
        }"#;
        let ev_loop = ParallaxForkRunner::evaluate_movy_json_seed_payload(stdlib_loop_seed);
        assert_eq!(
            ev_loop.rejected_reason.as_deref(),
            Some("STDLIB_INFINITE_LOOP_FP")
        );

        // 3. Real Mainnet Cetus/NAVI MovyJsonSeed extracts SharedObjects, MoveCalls, and event/balance USD
        let real_seed = br#"{
            "sequence": {
                "inputs": [
                    {"SharedObject": {"id": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"}},
                    {"Object": {"SharedObject": {"id": "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab"}}}
                ],
                "commands": [
                    {"MoveCall": {"package": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb", "module": "pool", "function": "flash_swap"}}
                ]
            },
            "outcome": {
                "findings": [
                    {
                        "oracle": "ProceedsOracle",
                        "extra": {
                            "events": [{"net_profit_usd": 312.5}],
                            "balance_changes": [{"amount": 100000000000}]
                        }
                    }
                ]
            }
        }"#;
        let ev_real = ParallaxForkRunner::evaluate_movy_json_seed_payload(real_seed);
        assert!(ev_real.rejected_reason.is_none());
        assert_eq!(ev_real.shared_object_ids.len(), 2);
        assert_eq!(ev_real.move_call_targets.len(), 1);
        assert!(ev_real.move_call_targets[0].contains("pool::flash_swap"));
        assert!((ev_real.extracted_usd - 312.5).abs() < 1e-6);
    }

    #[test]
    fn test_resolve_symbolic_or_hex_package_32_aliases() {
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("flowx").is_some());
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("flowx_clmm").is_some());
        assert_ne!(
            ParallaxForkRunner::resolve_symbolic_or_hex_package_32("flowx").unwrap(),
            ParallaxForkRunner::resolve_symbolic_or_hex_package_32("flowx_clmm").unwrap()
        );
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("kriya_dex").is_some());
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("nemo_protocol").is_some());
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("x_oracle").is_some());
        assert!(
            ParallaxForkRunner::resolve_symbolic_or_hex_package_32("sui_x_oracle_rules").is_some()
        );
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("bluefin_spot").is_some());
        assert!(
            ParallaxForkRunner::resolve_symbolic_or_hex_package_32("bucket_protocol").is_some()
        );
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("haedal_staking").is_some());
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("volo_lst").is_some());
        assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("typus_finance").is_some());
    }

    #[test]
    fn test_capability_guard_filters_structs_and_prevents_pure_arg_misuse() {
        // 1. Struct/Type identification vs function identification
        assert!(CapabilityGuard::is_struct_or_type_identifier("SUI"));
        assert!(CapabilityGuard::is_struct_or_type_identifier("Pool"));
        assert!(CapabilityGuard::is_struct_or_type_identifier(
            "GlobalConfig"
        ));
        assert!(CapabilityGuard::is_struct_or_type_identifier("AdminCap"));
        assert!(CapabilityGuard::is_struct_or_type_identifier(
            "Balance<0x2::sui::SUI>"
        ));
        assert!(CapabilityGuard::is_struct_or_type_identifier("u64"));
        assert!(CapabilityGuard::is_struct_or_type_identifier("address"));

        assert!(!CapabilityGuard::is_struct_or_type_identifier("flash_swap"));
        assert!(!CapabilityGuard::is_struct_or_type_identifier("deposit"));
        assert!(!CapabilityGuard::is_struct_or_type_identifier("borrow"));
        assert!(!CapabilityGuard::is_struct_or_type_identifier(
            "_internal_mint"
        ));

        assert!(CapabilityGuard::is_valid_callable_function_name(
            "flash_swap"
        ));
        assert!(CapabilityGuard::is_valid_callable_function_name(
            "deposit_entry"
        ));
        assert!(!CapabilityGuard::is_valid_callable_function_name("SUI"));
        assert!(!CapabilityGuard::is_valid_callable_function_name("Pool"));
        assert!(!CapabilityGuard::is_valid_callable_function_name(
            "GlobalConfig"
        ));

        // 2. Capability & non-primitive ref checks
        assert!(CapabilityGuard::is_capability_type("&AdminCap"));
        assert!(CapabilityGuard::is_capability_type("&mut ProtocolFeeCap"));
        assert!(!CapabilityGuard::is_capability_type("u64"));
        assert!(!CapabilityGuard::is_capability_type("&u64"));

        assert!(CapabilityGuard::is_non_primitive_ref_type("&mut Pool"));
        assert!(CapabilityGuard::is_non_primitive_ref_type("&Market"));
        assert!(!CapabilityGuard::is_non_primitive_ref_type("u64"));
        assert!(!CapabilityGuard::is_non_primitive_ref_type("&u64"));
        assert!(!CapabilityGuard::is_non_primitive_ref_type("&TxContext"));

        // 3. Pure argument validation: Pure arg into capability or struct ref is rejected
        assert!(CapabilityGuard::validate_argument_pure_compatibility("&AdminCap", true).is_err());
        assert!(
            CapabilityGuard::validate_argument_pure_compatibility("&mut Market", true).is_err()
        );
        assert!(CapabilityGuard::validate_argument_pure_compatibility("u64", true).is_ok());
        assert!(CapabilityGuard::validate_argument_pure_compatibility("&AdminCap", false).is_ok());

        // 4. Test PTB seed with struct MoveCall is rejected fail-closed
        let struct_call_seed = br#"{
            "sequence": {
                "inputs": [{"Pure": [1, 0, 0, 0, 0, 0, 0, 0]}],
                "commands": [{"MoveCall": {"package": "cetus", "module": "sui", "function": "SUI"}}]
            }
        }"#;
        assert!(
            ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
                struct_call_seed
            )
            .is_none()
        );

        // 5. Test PTB seed passing Pure arg to capability parameter is rejected fail-closed
        let capability_pure_seed = br#"{
            "sequence": {
                "inputs": [{"Pure": [1, 2, 3, 4]}],
                "commands": [{
                    "MoveCall": {
                        "package": "scallop",
                        "module": "app",
                        "function": "update_borrow_fee_recipient",
                        "param_types": ["&AdminCap", "address"],
                        "arguments": [{"Input": 0}, {"Input": 0}]
                    }
                }]
            }
        }"#;
        assert!(
            ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
                capability_pure_seed
            )
            .is_none()
        );
    }
}

// ============================================================================
// PKG-162 ALGEBRA-D: Universal Metamorphic Economic Conservation Oracle
// ============================================================================
//
// Mirrors the Python contract in `src/sui_audit_workflow/scheduler.py` 1:1:
// - Explicit Caller/Reservoir accounting: every reservoir referenced by the
//   'after' state must have been explicitly declared in the 'before' state
//   (the oracle NEVER fabricates reservoirs).
// - P-invariant y^T C <= 0: the flow matrix C holds one row per priced
//   economic component and one column per transaction; every priced column
//   (net value change per component) must be non-positive, so value may move
//   between components but is never created.
// - Reservoir accounting: the caller's extracted_usd must be covered by the
//   reservoir drawdown (sum(before) - sum(after)) and no reservoir balance may
//   increase without a declared inflow.
// - Metamorphic control: the UNPATCHED PARALLAX local fork (:9002) is compared
//   against the PATCHED control fork (:9006). Zero mainnet: only the two
//   local-fork endpoints are ever accepted; mainnet/testnet endpoints are
//   rejected outright.
// - Fail-closed activation: without explicit test fixtures, verification is
//   refused while production activation is OFF before Gate-B
//   (`SHADOW_ENABLE_ECONOMIC_ORACLE_GATE_B`, default unset = OFF).

/// Environment flag that activates the economic conservation oracle in
/// production AFTER Gate-B (default unset = OFF before Gate-B).
pub const ECONOMIC_ORACLE_ACTIVATION_ENV: &str = "SHADOW_ENABLE_ECONOMIC_ORACLE_GATE_B";

/// Conservation tolerance for the P-invariant y^T C <= 0 (matches Python).
pub const ECONOMIC_ORACLE_CONSERVATION_TOLERANCE: f64 = 1e-9;

/// Environment variable pointing at the Gate-B receipt file that binds
/// production activation (PKG162-NOGO-HARDENING: the env flag alone is no
/// longer sufficient; default is OFF without a valid receipt).
pub const ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV: &str = "SHADOW_ECONOMIC_ORACLE_GATE_B_RECEIPT";

/// Default Gate-B receipt path (relative to the controller working directory).
pub const DEFAULT_GATE_B_RECEIPT_PATH: &str = "state/gate_b_economic_oracle.json";

/// Gate-B receipt schema version (v2: full binding + provenance required).
pub const GATE_B_RECEIPT_SCHEMA_VERSION: &str = "gate_b_v2";

/// The exact control pair a Gate-B receipt must bind (PKG162-NACHREVIEW-D).
pub const GATE_B_CONTROL_BINDING: &str = "unpatched_9002_vs_patched_control_9006";

/// Real provenance digest: SHA-256 over the canonical binding content
/// (identical canonicalization in scheduler.py and parallax_fork.rs).
pub fn gate_b_receipt_provenance_sha256(
    package_id: &str,
    generation: &str,
    revision: &str,
    witness: &str,
    issuer: &str,
    issued_at: &str,
) -> String {
    let canonical = format!(
        "{}|B|{}|{}|{}|{}|{}|{}|{}",
        GATE_B_RECEIPT_SCHEMA_VERSION,
        package_id,
        generation,
        revision,
        witness,
        GATE_B_CONTROL_BINDING,
        issuer,
        issued_at
    );
    let digest = Sha256::digest(canonical.as_bytes());
    digest.iter().map(|b| format!("{:02x}", b)).collect()
}

/// The only endpoints the economic conservation oracle may ever touch
/// (unpatched PARALLAX fork :9002 and patched control fork :9006; 0 mainnet).
pub fn economic_oracle_allowed_endpoints() -> Vec<String> {
    vec![
        PARALLAX_VM2_GRPC_ENDPOINT.to_string(),
        PARALLAX_SERVICE_INFO_FALLBACK_9006.to_string(),
    ]
}

/// Which local-fork control a conservation verdict was computed against.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum EconomicControlKind {
    Unpatched9002,
    PatchedControl9006,
}

impl EconomicControlKind {
    pub fn as_str(self) -> &'static str {
        match self {
            EconomicControlKind::Unpatched9002 => "unpatched_9002",
            EconomicControlKind::PatchedControl9006 => "patched_control_9006",
        }
    }

    fn required_endpoint(self) -> &'static str {
        match self {
            EconomicControlKind::Unpatched9002 => PARALLAX_VM2_GRPC_ENDPOINT,
            EconomicControlKind::PatchedControl9006 => PARALLAX_SERVICE_INFO_FALLBACK_9006,
        }
    }
}

/// Loads and strictly validates the Gate-B receipt (PKG162-NACHREVIEW-D,
/// fail-closed). The receipt must carry EXACTLY the required keys with full
/// binding: schema 'gate_b_v2', gate 'B', strict bool passed=true, a parseable
/// RFC-3339 issued_at, non-empty package_id/generation/revision/witness/
/// issuer, the exact control binding, and a provenance_sha256 (64 lowercase
/// hex) matching the SHA-256 over the canonical binding content. A bare
/// four-field JSON is explicitly rejected; anything invalid keeps production
/// activation OFF.
pub fn load_gate_b_receipt(path: &str) -> Result<serde_json::Value, String> {
    let raw = std::fs::read_to_string(path)
        .map_err(|e| format!("unreadable Gate-B receipt {path:?}: {e}"))?;
    let payload: serde_json::Value = serde_json::from_str(&raw)
        .map_err(|e| format!("malformed Gate-B receipt {path:?}: {e}"))?;
    let obj = payload
        .as_object()
        .ok_or_else(|| "Gate-B receipt must be a JSON object".to_string())?;
    const REQUIRED: &[&str] = &[
        "schema_version",
        "gate",
        "passed",
        "issued_at",
        "package_id",
        "generation",
        "revision",
        "witness",
        "control",
        "issuer",
        "provenance_sha256",
    ];
    for key in obj.keys() {
        if !REQUIRED.contains(&key.as_str()) {
            return Err(format!("unknown Gate-B receipt key: {key}"));
        }
    }
    let missing: Vec<&str> = REQUIRED
        .iter()
        .copied()
        .filter(|k| !obj.contains_key(*k))
        .collect();
    if !missing.is_empty() {
        return Err(format!(
            "Gate-B receipt is missing mandatory binding keys (a bare four-field JSON is not acceptable): {missing:?}"
        ));
    }
    if obj.get("schema_version").and_then(|v| v.as_str()) != Some(GATE_B_RECEIPT_SCHEMA_VERSION) {
        return Err("unsupported Gate-B receipt schema_version".to_string());
    }
    if obj.get("gate").and_then(|v| v.as_str()) != Some("B") {
        return Err("Gate-B receipt must carry gate 'B'".to_string());
    }
    if obj.get("passed") != Some(&serde_json::Value::Bool(true)) {
        return Err("Gate-B receipt must carry the strict bool passed=true".to_string());
    }
    let issued_at = obj
        .get("issued_at")
        .and_then(|v| v.as_str())
        .ok_or_else(|| "Gate-B receipt must carry a string issued_at".to_string())?;
    if issued_at.trim().is_empty() {
        return Err("Gate-B receipt must carry a non-empty issued_at timestamp".to_string());
    }
    chrono::DateTime::parse_from_rfc3339(issued_at)
        .map_err(|e| format!("Gate-B receipt issued_at must be a valid RFC-3339 timestamp: {e}"))?;
    for key in ["package_id", "generation", "revision", "witness", "issuer"] {
        let value = obj
            .get(key)
            .and_then(|v| v.as_str())
            .ok_or_else(|| format!("Gate-B receipt binding key {key} must be a string"))?;
        if value.trim().is_empty() {
            return Err(format!(
                "Gate-B receipt binding key {key} must be a non-empty string"
            ));
        }
    }
    if obj.get("control").and_then(|v| v.as_str()) != Some(GATE_B_CONTROL_BINDING) {
        return Err(format!(
            "Gate-B receipt must bind the exact control pair {GATE_B_CONTROL_BINDING:?}"
        ));
    }
    let provenance = obj
        .get("provenance_sha256")
        .and_then(|v| v.as_str())
        .ok_or_else(|| "Gate-B receipt provenance_sha256 must be a string".to_string())?;
    if provenance.len() != 64
        || !provenance
            .chars()
            .all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c))
    {
        return Err(
            "Gate-B receipt provenance_sha256 must be a 64-char lowercase hex digest".to_string(),
        );
    }
    let expected = gate_b_receipt_provenance_sha256(
        obj.get("package_id").and_then(|v| v.as_str()).unwrap_or(""),
        obj.get("generation").and_then(|v| v.as_str()).unwrap_or(""),
        obj.get("revision").and_then(|v| v.as_str()).unwrap_or(""),
        obj.get("witness").and_then(|v| v.as_str()).unwrap_or(""),
        obj.get("issuer").and_then(|v| v.as_str()).unwrap_or(""),
        issued_at,
    );
    if provenance != expected {
        return Err(
            "Gate-B receipt provenance_sha256 mismatch: the receipt content does not match its provenance digest"
                .to_string(),
        );
    }
    Ok(payload)
}

/// Production activation is OFF before Gate-B (default OFF). Requires BOTH the
/// explicit env flag AND a valid Gate-B receipt (path from
/// SHADOW_ECONOMIC_ORACLE_GATE_B_RECEIPT, default state/gate_b_economic_oracle.json).
pub fn economic_oracle_production_active() -> bool {
    let flag = std::env::var(ECONOMIC_ORACLE_ACTIVATION_ENV)
        .map(|v| {
            matches!(
                v.trim().to_ascii_lowercase().as_str(),
                "1" | "true" | "yes" | "on"
            )
        })
        .unwrap_or(false);
    if !flag {
        return false;
    }
    let receipt_path = std::env::var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV)
        .ok()
        .filter(|p| !p.trim().is_empty())
        .unwrap_or_else(|| DEFAULT_GATE_B_RECEIPT_PATH.to_string());
    load_gate_b_receipt(&receipt_path).is_ok()
}

/// One explicit Caller/Reservoir economic conservation case (fixture or replay).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EconomicConservationCase {
    pub case_id: String,
    pub caller_id: String,
    /// Explicitly declared reservoir ids (the 'before' state).
    pub declared_reservoir_ids: Vec<String>,
    /// Reservoir ids observed in the 'after' state; must be exactly the
    /// declared set (the oracle never fabricates reservoirs).
    pub after_reservoir_ids: Vec<String>,
    /// Balances aligned with `declared_reservoir_ids` (finite, >= 0).
    pub reservoir_balances_before: Vec<f64>,
    /// Balances aligned with `after_reservoir_ids` (finite, >= 0).
    pub reservoir_balances_after: Vec<f64>,
    /// Price vector y: one entry per priced economic component.
    pub price_vector: Vec<f64>,
    /// Flow matrix C: one row per priced component, one column per transaction;
    /// C[k][t] is the net change of component k in transaction t.
    pub flow_matrix: Vec<Vec<f64>>,
    /// Gross USD value the caller extracted (must be covered by the drawdown).
    pub extracted_usd: f64,
    /// PKG162-NOGO-HARDENING (4): full observation binding identity. Two
    /// verdicts are only comparable control-vs-control when caller, audited
    /// package, checkpoint, PTB input digest AND the patched-control digest
    /// all match.
    #[serde(default)]
    pub package_id: String,
    #[serde(default)]
    pub checkpoint_seq: u64,
    #[serde(default)]
    pub ptb_input_digest: String,
    #[serde(default)]
    pub patch_control_digest: String,
}

/// Verdict for one case on one control fork.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EconomicConservationVerdict {
    pub case_id: String,
    pub caller_id: String,
    pub endpoint: String,
    pub control_kind: String,
    pub invariant_yt_c_max: f64,
    pub invariant_holds: bool,
    pub reservoir_drawdown: f64,
    pub extracted_usd: f64,
    pub reservoir_violations: Vec<String>,
    pub reservoir_accounting_holds: bool,
    pub conserved: bool,
    pub reason: String,
    pub mainnet_touched: bool,
    pub package_id: String,
    pub checkpoint_seq: u64,
    pub ptb_input_digest: String,
    pub patch_control_digest: String,
}

/// Metamorphic unpatched (:9002) vs patched-control (:9006) comparison.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EconomicControlComparison {
    pub case_id: String,
    pub caller_id: String,
    pub unpatched_conserved: bool,
    pub patched_control_conserved: bool,
    pub divergence_on_unpatched_only: bool,
    pub outcome: String,
    pub mainnet_touched: bool,
}

/// Validates the endpoint for a control kind: 0 mainnet, allowed local-fork
/// endpoints only, and the control kind is hard-bound to its canonical fork.
pub fn economic_oracle_check_endpoint(
    endpoint: &str,
    control_kind: EconomicControlKind,
) -> Result<(), String> {
    let ep = endpoint.trim();
    if ep.contains("mainnet.sui.io") || ep.contains("testnet.sui.io") {
        return Err(format!(
            "0 mainnet: the economic conservation oracle never touches Sui mainnet/testnet endpoints (rejected {ep:?})"
        ));
    }
    let allowed = economic_oracle_allowed_endpoints();
    if !allowed.iter().any(|a| a == ep) {
        return Err(format!(
            "endpoint not allowed for the economic conservation oracle (allowed: {allowed:?}, got {ep:?})"
        ));
    }
    let required = control_kind.required_endpoint();
    if ep != required {
        return Err(format!(
            "control kind {} requires endpoint {required:?}, got {ep:?}",
            control_kind.as_str()
        ));
    }
    Ok(())
}

/// Validates and verifies one economic conservation case against one control
/// fork. `test_fixture_mode` permits offline verification of explicitly
/// recorded fixtures; otherwise the Gate-B activation gate applies.
pub fn verify_economic_conservation(
    case: &EconomicConservationCase,
    endpoint: &str,
    control_kind: EconomicControlKind,
    test_fixture_mode: bool,
) -> Result<EconomicConservationVerdict, String> {
    economic_oracle_check_endpoint(endpoint, control_kind)?;
    if !test_fixture_mode && !economic_oracle_production_active() {
        return Err(format!(
            "economic conservation oracle production activation is OFF before Gate-B (set {}=1 only after Gate-B; use explicit recorded fixtures for offline verification)",
            ECONOMIC_ORACLE_ACTIVATION_ENV
        ));
    }

    // --- Explicit Caller/Reservoir validation (fail-closed) ---
    if case.case_id.trim().is_empty() {
        return Err("case_id must be a non-empty string".to_string());
    }
    if case.caller_id.trim().is_empty() {
        return Err("caller_id must be a non-empty string".to_string());
    }
    // PKG162-NOGO-HARDENING (4): full observation binding identity.
    if case.package_id.trim().is_empty() {
        return Err(
            "package_id must be a non-empty string (full observation identity)".to_string(),
        );
    }
    if case.checkpoint_seq == 0 {
        return Err("checkpoint_seq must be >= 1 (full observation identity)".to_string());
    }
    if case.ptb_input_digest.trim().is_empty() {
        return Err(
            "ptb_input_digest must be a non-empty string (full observation identity)".to_string(),
        );
    }
    if case.patch_control_digest.trim().is_empty() {
        return Err(
            "patch_control_digest must be a non-empty string (full observation identity)"
                .to_string(),
        );
    }
    if case.declared_reservoir_ids.is_empty() {
        return Err(
            "declared_reservoir_ids must be non-empty (explicit reservoirs only)".to_string(),
        );
    }
    if case
        .declared_reservoir_ids
        .iter()
        .any(|id| id.trim().is_empty())
        || case
            .after_reservoir_ids
            .iter()
            .any(|id| id.trim().is_empty())
    {
        return Err("reservoir ids must be non-empty strings".to_string());
    }
    if case.reservoir_balances_before.len() != case.declared_reservoir_ids.len()
        || case.reservoir_balances_after.len() != case.after_reservoir_ids.len()
    {
        return Err("reservoir balances must align with their reservoir id vectors".to_string());
    }
    for (label, balances) in [
        ("before", &case.reservoir_balances_before),
        ("after", &case.reservoir_balances_after),
    ] {
        for (idx, bal) in balances.iter().enumerate() {
            if !bal.is_finite() || *bal < 0.0 {
                return Err(format!(
                    "reservoir balance [{label}][{idx}] must be finite and >= 0"
                ));
            }
        }
    }
    // PKG162-NOGO-HARDENING (3): duplicate reservoir ids are rejected (they
    // would alias balances and let value vanish or double-count).
    {
        let mut declared_set = case.declared_reservoir_ids.clone();
        declared_set.sort();
        declared_set.dedup();
        if declared_set.len() != case.declared_reservoir_ids.len() {
            return Err("duplicate declared reservoir ids are rejected".to_string());
        }
        let mut after_set = case.after_reservoir_ids.clone();
        after_set.sort();
        after_set.dedup();
        if after_set.len() != case.after_reservoir_ids.len() {
            return Err("duplicate 'after' reservoir ids are rejected".to_string());
        }
    }
    // Exact before/after ID-set parity: a fabricated reservoir AND a vanished
    // reservoir are BOTH rejected (a vanished reservoir would silently inflate
    // the drawdown: before A100 B100 / after A100 must NOT count drawdown 100).
    let mut declared_sorted = case.declared_reservoir_ids.clone();
    declared_sorted.sort();
    let mut after_sorted = case.after_reservoir_ids.clone();
    after_sorted.sort();
    if declared_sorted != after_sorted {
        let undeclared: Vec<String> = case
            .after_reservoir_ids
            .iter()
            .filter(|id| !case.declared_reservoir_ids.contains(id))
            .cloned()
            .collect();
        if !undeclared.is_empty() {
            return Err(format!(
                "reservoir creation forbidden: the oracle never fabricates reservoirs; undeclared reservoir(s) appeared only in 'after': {undeclared:?}"
            ));
        }
        let missing: Vec<String> = case
            .declared_reservoir_ids
            .iter()
            .filter(|id| !case.after_reservoir_ids.contains(id))
            .cloned()
            .collect();
        return Err(format!(
            "reservoir parity violated: reservoir(s) declared in 'before' are missing from 'after' (a vanished reservoir would silently inflate the drawdown): {missing:?}"
        ));
    }

    // --- Price vector / flow matrix validation ---
    if case.price_vector.is_empty() {
        return Err("price_vector must be non-empty".to_string());
    }
    for (idx, p) in case.price_vector.iter().enumerate() {
        if !p.is_finite() {
            return Err(format!("price_vector[{idx}] must be finite"));
        }
    }
    let dim = case.price_vector.len();
    if case.flow_matrix.len() != dim {
        return Err(format!(
            "flow_matrix must have one row per price_vector component ({dim}), got {}",
            case.flow_matrix.len()
        ));
    }
    let row_len = case.flow_matrix.first().map(|r| r.len()).unwrap_or(0);
    if row_len == 0 || case.flow_matrix.iter().any(|r| r.len() != row_len) {
        return Err(
            "flow_matrix rows must be non-empty lists of identical length (columns = transactions)"
                .to_string(),
        );
    }
    for (i, row) in case.flow_matrix.iter().enumerate() {
        for (j, v) in row.iter().enumerate() {
            if !v.is_finite() {
                return Err(format!("flow_matrix[{i}][{j}] must be finite"));
            }
        }
    }
    if !case.extracted_usd.is_finite() || case.extracted_usd < 0.0 {
        return Err("extracted_usd must be finite and >= 0".to_string());
    }

    // --- P-invariant y^T C <= 0 (per transaction column) ---
    let num_transactions = row_len;
    let mut invariant_yt_c_max = f64::NEG_INFINITY;
    for t in 0..num_transactions {
        let mut column_value = 0.0_f64;
        for k in 0..dim {
            column_value += case.price_vector[k] * case.flow_matrix[k][t];
        }
        // PKG163-PARALLAX-REVIEW-FIX: reject non-finite y^T C column aggregates
        // BEFORE the invariant max. Every entry is finite, but products/sums
        // can still overflow to +/-inf or cancel to NaN, and f64::max silently
        // ignores NaN, which would hide a non-conserved column behind the
        // tolerance (a NaN column must never be skipped).
        if !column_value.is_finite() {
            return Err(format!(
                "P-invariant column {t} value must be finite before the invariant max (non-finite y^T C aggregate: {column_value})"
            ));
        }
        invariant_yt_c_max = invariant_yt_c_max.max(column_value);
    }
    let invariant_holds = invariant_yt_c_max <= ECONOMIC_ORACLE_CONSERVATION_TOLERANCE;

    // --- Reservoir accounting (aggregate; PKG162-D8) ---
    // Legitimate internal transfers BETWEEN declared reservoirs are
    // conservation-neutral and MUST be accepted. Only unauthorized value
    // CREATION (the declared reservoirs grow beyond covering the caller's
    // extraction) and unauthorized value LOSS (value vanishes outside the
    // declared reservoirs and the caller's extraction) are violations.
    let mut total_before = 0.0_f64;
    let mut total_after = 0.0_f64;
    for (idx, rid) in case.declared_reservoir_ids.iter().enumerate() {
        total_before += case.reservoir_balances_before[idx];
        let after_pos = case
            .after_reservoir_ids
            .iter()
            .position(|id| id == rid)
            .expect("after ids are exactly the declared set (validated above)");
        total_after += case.reservoir_balances_after[after_pos];
    }
    // PKG163-PARALLAX-REVIEW-FIX: reject non-finite reservoir totals BEFORE the
    // accounting comparisons. Individually finite balances can overflow their
    // sums to +inf, making drawdown = inf - inf = NaN; every NaN comparison is
    // false, which would silently mark unauthorized value creation as
    // conserved. The drawdown itself is re-checked for the same reason
    // (defense-in-depth before the comparisons below).
    if !total_before.is_finite() || !total_after.is_finite() {
        return Err(format!(
            "reservoir totals must be finite before the drawdown comparison (before={total_before}, after={total_after})"
        ));
    }
    let drawdown = total_before - total_after;
    if !drawdown.is_finite() {
        return Err(format!(
            "reservoir drawdown must be finite before the accounting comparisons (drawdown={drawdown})"
        ));
    }
    let mut reservoir_violations: Vec<String> = Vec::new();
    if case.extracted_usd > drawdown + ECONOMIC_ORACLE_CONSERVATION_TOLERANCE {
        reservoir_violations.push("unauthorized_reservoir_value_creation".to_string());
    }
    if drawdown > case.extracted_usd + ECONOMIC_ORACLE_CONSERVATION_TOLERANCE {
        reservoir_violations.push("unauthorized_reservoir_value_loss".to_string());
    }
    let reservoir_accounting_holds = reservoir_violations.is_empty();
    let conserved = invariant_holds && reservoir_accounting_holds;
    let reason = if conserved {
        "conserved".to_string()
    } else if !invariant_holds {
        "p_invariant_violated_yt_c_positive".to_string()
    } else {
        "reservoir_accounting_violated".to_string()
    };

    Ok(EconomicConservationVerdict {
        case_id: case.case_id.clone(),
        caller_id: case.caller_id.clone(),
        endpoint: endpoint.trim().to_string(),
        control_kind: control_kind.as_str().to_string(),
        invariant_yt_c_max,
        invariant_holds,
        reservoir_drawdown: drawdown,
        extracted_usd: case.extracted_usd,
        reservoir_violations,
        reservoir_accounting_holds,
        conserved,
        reason,
        mainnet_touched: false,
        package_id: case.package_id.clone(),
        checkpoint_seq: case.checkpoint_seq,
        ptb_input_digest: case.ptb_input_digest.clone(),
        patch_control_digest: case.patch_control_digest.clone(),
    })
}

/// Metamorphic control comparison: unpatched :9002 vs patched control :9006.
pub fn compare_economic_control(
    unpatched: &EconomicConservationVerdict,
    patched: &EconomicConservationVerdict,
) -> Result<EconomicControlComparison, String> {
    if unpatched.control_kind != EconomicControlKind::Unpatched9002.as_str() {
        return Err(
            "compare_economic_control requires an unpatched_9002 verdict first".to_string(),
        );
    }
    if patched.control_kind != EconomicControlKind::PatchedControl9006.as_str() {
        return Err(
            "compare_economic_control requires a patched_control_9006 verdict second".to_string(),
        );
    }
    if unpatched.case_id != patched.case_id {
        return Err("compare_economic_control requires verdicts for the same case_id".to_string());
    }
    // PKG162-NOGO-HARDENING (4): bind the metamorphic comparison to the FULL
    // observation identity so an alice-vs-bob pair sharing a case_id can never
    // be compared.
    if unpatched.caller_id != patched.caller_id
        || unpatched.package_id != patched.package_id
        || unpatched.checkpoint_seq != patched.checkpoint_seq
        || unpatched.ptb_input_digest != patched.ptb_input_digest
        || unpatched.patch_control_digest != patched.patch_control_digest
    {
        return Err(format!(
            "compare_economic_control requires identical observation binding (caller/package/checkpoint/ptb_input_digest/patch_control_digest): {} vs {}",
            unpatched.caller_id, patched.caller_id
        ));
    }
    let u = unpatched.conserved;
    let p = patched.conserved;
    let outcome = if !p {
        "systemic_violation_control_not_conserved"
    } else if !u {
        "anomaly_reproduced_on_unpatched_only"
    } else {
        "conserved_on_both_forks"
    };
    Ok(EconomicControlComparison {
        case_id: unpatched.case_id.clone(),
        caller_id: unpatched.caller_id.clone(),
        unpatched_conserved: u,
        patched_control_conserved: p,
        divergence_on_unpatched_only: !u && p,
        outcome: outcome.to_string(),
        mainnet_touched: false,
    })
}

// ============================================================================
// PKG-163 ALGEBRA-D: source/bytecode/checkpoint-bound coupled live activation
// ============================================================================
//
// The PKG162 functions above remain a pure offline/fixture calculator. This
// separate path is the ONLY coupled-live entry point. It consumes real artifact
// bytes and successful live PARALLAX reports, then requires a Gate-B v3 receipt
// bound to the hash of that complete observation identity. No reward is emitted
// here: reward/UCB commits belong to the Python single-writer integration and
// require their own verified execution outcome.
//
// PKG163-PARALLAX-REVIEW-FIX hardening of this path:
// - Replay reports bind to the EXACT verified PTB bytes/digest
//   (`candidate_ptb_sha256`), never to status labels alone.
// - Both controls' economic observations (reservoir ids/balances, price
//   vector, flow matrix, extracted USD) are hashed into the binding and
//   thereby into the v3 receipt identity.
// - Non-finite y^T C column aggregates and reservoir totals/drawdown are
//   rejected before the invariant max / accounting comparisons.

pub const ECONOMIC_LIVE_GATE_B_RECEIPT_SCHEMA_VERSION: &str = "gate_b_economic_live_v3";

/// Complete coupled-live identity. Every digest is SHA-256 over real bytes or
/// serialized gRPC/replay observations; no package/checkpoint aliases are used.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct EconomicLiveBinding {
    pub package_id: String,
    pub target_module: String,
    pub target_function: String,
    pub source_sha256: String,
    pub bytecode_sha256: String,
    pub checkpoint_seq: u64,
    pub unpatched_checkpoint_sha256: String,
    pub patched_checkpoint_sha256: String,
    pub ptb_input_digest: String,
    pub patch_control_digest: String,
    pub unpatched_replay_sha256: String,
    pub patched_replay_sha256: String,
    /// PKG163-PARALLAX-REVIEW-FIX: SHA-256 over the EXACT economic observation
    /// content (caller, reservoir ids + before/after balances, price vector,
    /// flow matrix, extracted USD) of the unpatched-control case. Locks the
    /// observations themselves into the receipt-bound identity: identity
    /// fields alone (package/checkpoint/PTB/control digests) are NOT
    /// sufficient, because they do not determine the conservation verdict.
    pub unpatched_observation_sha256: String,
    /// Same receipt-bound observation digest for the patched-control case.
    pub patched_observation_sha256: String,
}

/// Successful coupled verification plus the exact activation provenance.
/// Deliberately contains no reward/observed_delta field.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CoupledEconomicConservationOutcome {
    pub comparison: EconomicControlComparison,
    pub binding: EconomicLiveBinding,
    pub activation_provenance_sha256: String,
}

pub fn economic_sha256_hex(bytes: &[u8]) -> String {
    let digest = Sha256::digest(bytes);
    digest.iter().map(|b| format!("{:02x}", b)).collect()
}

fn economic_json_sha256<T: Serialize>(value: &T, label: &str) -> Result<String, String> {
    let bytes = serde_json::to_vec(value)
        .map_err(|error| format!("serialize {label} for live binding: {error}"))?;
    Ok(economic_sha256_hex(&bytes))
}

fn economic_is_lower_hex64(value: &str) -> bool {
    value.len() == 64
        && value
            .chars()
            .all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c))
}

/// Canonical SHA-256 over the EXACT economic observation content of a case
/// (caller, reservoir ids + before/after balances, price vector, flow matrix,
/// extracted USD and the full observation identity). Non-finite numbers are
/// rejected BEFORE hashing because serde_json aliases NaN/Infinity to `null`,
/// which would let two different non-finite cases share one digest
/// (PKG163-PARALLAX-REVIEW-FIX: economic observations are bound to the live
/// receipt identity through this digest).
pub fn economic_observation_sha256(case: &EconomicConservationCase) -> Result<String, String> {
    for (label, balances) in [
        ("reservoir_balances_before", &case.reservoir_balances_before),
        ("reservoir_balances_after", &case.reservoir_balances_after),
    ] {
        for (idx, balance) in balances.iter().enumerate() {
            if !balance.is_finite() {
                return Err(format!(
                    "{label}[{idx}] must be finite for the observation digest"
                ));
            }
        }
    }
    for (idx, price) in case.price_vector.iter().enumerate() {
        if !price.is_finite() {
            return Err(format!(
                "price_vector[{idx}] must be finite for the observation digest"
            ));
        }
    }
    for (i, row) in case.flow_matrix.iter().enumerate() {
        for (j, value) in row.iter().enumerate() {
            if !value.is_finite() {
                return Err(format!(
                    "flow_matrix[{i}][{j}] must be finite for the observation digest"
                ));
            }
        }
    }
    if !case.extracted_usd.is_finite() {
        return Err("extracted_usd must be finite for the observation digest".to_string());
    }
    economic_json_sha256(case, "economic observation")
}

impl EconomicLiveBinding {
    pub fn validate(&self) -> Result<(), String> {
        for (name, value) in [
            ("package_id", &self.package_id),
            ("target_module", &self.target_module),
            ("target_function", &self.target_function),
        ] {
            if value.trim().is_empty() {
                return Err(format!("economic live binding {name} must be non-empty"));
            }
        }
        if self.checkpoint_seq == 0 {
            return Err("economic live binding checkpoint_seq must be >= 1".to_string());
        }
        for (name, value) in [
            ("source_sha256", &self.source_sha256),
            ("bytecode_sha256", &self.bytecode_sha256),
            (
                "unpatched_checkpoint_sha256",
                &self.unpatched_checkpoint_sha256,
            ),
            ("patched_checkpoint_sha256", &self.patched_checkpoint_sha256),
            ("ptb_input_digest", &self.ptb_input_digest),
            ("patch_control_digest", &self.patch_control_digest),
            ("unpatched_replay_sha256", &self.unpatched_replay_sha256),
            ("patched_replay_sha256", &self.patched_replay_sha256),
            (
                "unpatched_observation_sha256",
                &self.unpatched_observation_sha256,
            ),
            (
                "patched_observation_sha256",
                &self.patched_observation_sha256,
            ),
        ] {
            if !economic_is_lower_hex64(value) {
                return Err(format!(
                    "economic live binding {name} must be a lowercase SHA-256 hex digest"
                ));
            }
        }
        Ok(())
    }

    pub fn validate_case(&self, case: &EconomicConservationCase) -> Result<(), String> {
        self.validate()?;
        if case.package_id != self.package_id
            || case.checkpoint_seq != self.checkpoint_seq
            || case.ptb_input_digest != self.ptb_input_digest
            || case.patch_control_digest != self.patch_control_digest
        {
            return Err(
                "economic case identity does not match the real source/bytecode/checkpoint/PTB/control binding"
                    .to_string(),
            );
        }
        Ok(())
    }

    /// PKG163-PARALLAX-REVIEW-FIX: binds one control's economic observations
    /// (reservoir balances, price vector, flow matrix, extracted USD) to the
    /// exact observation digest locked into this live binding (and thereby
    /// into the v3 receipt's binding_sha256). Identity fields alone are NOT
    /// sufficient: swapping the observation content after receipt issuance
    /// must fail closed, because the observations alone determine the
    /// conservation verdict.
    pub fn validate_case_for_control(
        &self,
        case: &EconomicConservationCase,
        control_kind: EconomicControlKind,
    ) -> Result<(), String> {
        self.validate_case(case)?;
        let expected = match control_kind {
            EconomicControlKind::Unpatched9002 => &self.unpatched_observation_sha256,
            EconomicControlKind::PatchedControl9006 => &self.patched_observation_sha256,
        };
        if &economic_observation_sha256(case)? != expected {
            return Err(format!(
                "economic observations for control {} do not match the receipt-bound observation identity (reservoir/price/flow/extracted content changed after receipt issuance)",
                control_kind.as_str()
            ));
        }
        Ok(())
    }
}

pub fn economic_live_binding_sha256(binding: &EconomicLiveBinding) -> Result<String, String> {
    binding.validate()?;
    economic_json_sha256(binding, "economic live binding")
}

fn validate_coupled_live_report(
    report: &ParallaxReplayReport,
    endpoint: &str,
    checkpoint_seq: u64,
    expected_ptb_sha256: &str,
) -> Result<(), String> {
    if report.grpc_endpoint_used.trim() != endpoint {
        return Err(format!(
            "coupled live replay endpoint mismatch: expected {endpoint}, got {}",
            report.grpc_endpoint_used
        ));
    }
    if report.temporal_window != "live_grpc_window"
        || report.checkpoints_replayed == 0
        || report.status.contains("test_fixture")
        || report.status.contains("synthetic")
        || !report.status.contains("has_concrete_candidate_ptb=true")
        || !report.status.starts_with("replayed_")
    {
        return Err(
            "coupled activation requires a successful non-fixture live PTB replay with real checkpoints"
                .to_string(),
        );
    }
    if report.observations.is_empty()
        || report
            .observations
            .iter()
            .any(|observation| observation.checkpoint_seq != checkpoint_seq)
    {
        return Err(format!(
            "coupled live replay is not bound to checkpoint {checkpoint_seq}"
        ));
    }
    // PKG163-PARALLAX-REVIEW-FIX: bind the replay report to the EXACT verified
    // PTB bytes/digest. Status labels ("has_concrete_candidate_ptb=true",
    // "replayed_candidate_ptb_*") are claims, not identity: a report produced
    // by a DIFFERENT PTB on the same endpoint/checkpoint must fail closed
    // here instead of activating a binding for other bytes.
    if report.candidate_ptb_sha256() != Some(expected_ptb_sha256) {
        return Err(format!(
            "coupled live replay report is not bound to the exact verified PTB bytes: candidate_ptb_sha256={:?} does not match the supplied PTB digest {expected_ptb_sha256} (status labels are not PTB identity)",
            report.candidate_ptb_sha256()
        ));
    }
    Ok(())
}

fn validate_coupled_checkpoint(
    checkpoint: &GrpcCheckpointData,
    checkpoint_seq: u64,
) -> Result<(), String> {
    if checkpoint.sequence_number != checkpoint_seq
        || checkpoint.checkpoint_digest.trim().is_empty()
    {
        return Err(format!(
            "coupled gRPC checkpoint identity mismatch at sequence {checkpoint_seq}"
        ));
    }
    Ok(())
}

/// PKG163-R2-REVIEW-FIX (#12): binds one control's economic case to the replay
/// measurement it claims to describe. The v3 receipt binds observation
/// *content* to the receipt identity, but identity binding alone does not prove
/// the case is a measurement-derived observation: a case can carry arbitrary
/// reservoir/price/flow/extraction numbers as long as its digest is locked in.
/// This validates the reservoir/price/flow/extraction chain against the
/// report's measured extraction BEFORE the binding is prepared:
///   1. the report's own total measured extraction equals the sum of its
///      per-observation measured extraction (measurement integrity),
///   2. the case's claimed `extracted_usd` equals the report's measured
///      extraction (extraction consistency),
///   3. the case's priced flow equals its reservoir drawdown, i.e. the price,
///      flow and reservoir views describe the same value movement.
/// A case whose extraction is fabricated relative to the replay (e.g.
/// `extracted_usd = 10` while both reports measured `0`) is rejected.
pub fn validate_economic_case_against_replay_measurement(
    case: &EconomicConservationCase,
    report: &ParallaxReplayReport,
    label: &str,
) -> Result<(), String> {
    if !report.total_anomalous_extraction_usd.is_finite()
        || report.total_anomalous_extraction_usd < 0.0
    {
        return Err(format!(
            "{label} replay total measured extraction must be finite and >= 0 (got {})",
            report.total_anomalous_extraction_usd
        ));
    }
    let mut measured_sum = 0.0_f64;
    for (idx, observation) in report.observations.iter().enumerate() {
        if !observation.anomalous_dust_extracted.is_finite()
            || observation.anomalous_dust_extracted < 0.0
        {
            return Err(format!(
                "{label} replay observation {idx} measured extraction must be finite and >= 0 (got {})",
                observation.anomalous_dust_extracted
            ));
        }
        measured_sum += observation.anomalous_dust_extracted;
    }
    if !measured_sum.is_finite()
        || (measured_sum - report.total_anomalous_extraction_usd).abs()
            > ECONOMIC_ORACLE_CONSERVATION_TOLERANCE
    {
        return Err(format!(
            "{label} replay measurement is internally inconsistent: total {} != sum of per-observation measured extraction {}",
            report.total_anomalous_extraction_usd, measured_sum
        ));
    }
    if !case.extracted_usd.is_finite()
        || (case.extracted_usd - report.total_anomalous_extraction_usd).abs()
            > ECONOMIC_ORACLE_CONSERVATION_TOLERANCE
    {
        return Err(format!(
            "{label} economic case extracted_usd {} does not match the replay-measured extraction {} (a case must be derived from the replay measurement, not merely receipt-hashed)",
            case.extracted_usd, report.total_anomalous_extraction_usd
        ));
    }
    // Price/flow/reservoir consistency. Full shape validation is performed by
    // verify_economic_conservation; when the shape is not yet indexable we defer
    // to that function instead of guessing here.
    if case.declared_reservoir_ids.len() != case.reservoir_balances_before.len()
        || case.after_reservoir_ids.len() != case.reservoir_balances_after.len()
        || case.price_vector.is_empty()
        || case.flow_matrix.len() != case.price_vector.len()
    {
        return Ok(());
    }
    let row_len = case.flow_matrix.first().map(|row| row.len()).unwrap_or(0);
    if row_len == 0 || case.flow_matrix.iter().any(|row| row.len() != row_len) {
        return Ok(());
    }
    let mut total_before = 0.0_f64;
    let mut total_after = 0.0_f64;
    for (idx, reservoir_id) in case.declared_reservoir_ids.iter().enumerate() {
        total_before += case.reservoir_balances_before[idx];
        let after_position = match case
            .after_reservoir_ids
            .iter()
            .position(|id| id == reservoir_id)
        {
            Some(position) => position,
            None => return Ok(()),
        };
        total_after += case.reservoir_balances_after[after_position];
    }
    if !total_before.is_finite() || !total_after.is_finite() {
        return Ok(());
    }
    let drawdown = total_before - total_after;
    let mut priced_flow = 0.0_f64;
    for column in 0..row_len {
        let mut column_value = 0.0_f64;
        for (row, price) in case.price_vector.iter().enumerate() {
            column_value += price * case.flow_matrix[row][column];
        }
        priced_flow += column_value;
    }
    if !drawdown.is_finite() || !priced_flow.is_finite() {
        return Err(format!(
            "{label} economic case flow/reservoir consistency requires finite values (drawdown={drawdown}, priced_flow={priced_flow})"
        ));
    }
    if (-priced_flow - drawdown).abs() > ECONOMIC_ORACLE_CONSERVATION_TOLERANCE {
        return Err(format!(
            "{label} economic case price/flow does not match its reservoir drawdown: -sum(y^T C) = {} vs drawdown {} (price, flow and reservoir views must describe the same extraction)",
            -priced_flow, drawdown
        ));
    }
    Ok(())
}

/// Prepares the complete binding from real source/bytecode/PTB/control bytes,
/// BOTH control cases' economic observations and the two coupled live
/// reports/checkpoints. This function performs no network call and never
/// manufactures a replay or economic observation. PKG163-PARALLAX-REVIEW-FIX:
/// the replay reports must carry the exact verified PTB digest
/// (`candidate_ptb_sha256`), and both controls' economic observations are
/// hashed into the binding so the v3 receipt identity covers the observation
/// content itself, not just the caller/package/checkpoint/PTB identity.
#[allow(clippy::too_many_arguments)]
pub fn prepare_economic_live_binding(
    unpatched_case: &EconomicConservationCase,
    patched_case: &EconomicConservationCase,
    target_module: &str,
    target_function: &str,
    source_bytes: &[u8],
    bytecode_bytes: &[u8],
    ptb_bytes: &[u8],
    patch_control_bytes: &[u8],
    unpatched_report: &ParallaxReplayReport,
    patched_report: &ParallaxReplayReport,
    unpatched_checkpoint: &GrpcCheckpointData,
    patched_checkpoint: &GrpcCheckpointData,
) -> Result<EconomicLiveBinding, String> {
    if target_module.trim().is_empty() || target_function.trim().is_empty() {
        return Err("economic live target module/function must be non-empty".to_string());
    }
    let source_text = std::str::from_utf8(source_bytes)
        .map_err(|error| format!("economic live Move source is not UTF-8: {error}"))?;
    if !source_text.contains("module ")
        || !source_text.contains(target_module)
        || !source_text.contains(&format!("fun {target_function}"))
    {
        return Err("economic live source does not contain the bound module/function".to_string());
    }
    if bytecode_bytes.len() < 8 || bytecode_bytes[..4] != [0xa1, 0x1c, 0xeb, 0x0b] {
        return Err(
            "economic live bytecode must start with real 0xa11ceb0b Move magic and a version"
                .to_string(),
        );
    }
    if ptb_bytes.is_empty() || patch_control_bytes.is_empty() {
        return Err("economic live PTB and patched-control bytes must be non-empty".to_string());
    }
    if unpatched_case.case_id != patched_case.case_id
        || unpatched_case.caller_id != patched_case.caller_id
    {
        return Err("coupled live cases must share case_id and caller_id".to_string());
    }
    let ptb_input_digest = economic_sha256_hex(ptb_bytes);
    let patch_control_digest = economic_sha256_hex(patch_control_bytes);
    for (label, case) in [("unpatched", unpatched_case), ("patched", patched_case)] {
        if case.ptb_input_digest != ptb_input_digest
            || case.patch_control_digest != patch_control_digest
        {
            return Err(format!(
                "economic case ({label}) PTB/control digests do not match the supplied real bytes"
            ));
        }
    }
    validate_coupled_live_report(
        unpatched_report,
        PARALLAX_VM2_GRPC_ENDPOINT,
        unpatched_case.checkpoint_seq,
        &ptb_input_digest,
    )?;
    validate_coupled_live_report(
        patched_report,
        PARALLAX_SERVICE_INFO_FALLBACK_9006,
        patched_case.checkpoint_seq,
        &ptb_input_digest,
    )?;
    validate_coupled_checkpoint(unpatched_checkpoint, unpatched_case.checkpoint_seq)?;
    validate_coupled_checkpoint(patched_checkpoint, patched_case.checkpoint_seq)?;
    // PKG163-R2-REVIEW-FIX (#12): the case must be a measurement-derived
    // observation, not merely receipt-hashed. Reject cases whose reservoir /
    // price / flow / extraction content contradicts the replay measurement.
    validate_economic_case_against_replay_measurement(unpatched_case, unpatched_report, "unpatched")?;
    validate_economic_case_against_replay_measurement(patched_case, patched_report, "patched")?;
    // PKG163-PARALLAX-REVIEW-FIX: lock both controls' exact economic
    // observations into the receipt-bound binding identity.
    let unpatched_observation_sha256 = economic_observation_sha256(unpatched_case)?;
    let patched_observation_sha256 = economic_observation_sha256(patched_case)?;
    let binding = EconomicLiveBinding {
        package_id: unpatched_case.package_id.clone(),
        target_module: target_module.to_string(),
        target_function: target_function.to_string(),
        source_sha256: economic_sha256_hex(source_bytes),
        bytecode_sha256: economic_sha256_hex(bytecode_bytes),
        checkpoint_seq: unpatched_case.checkpoint_seq,
        unpatched_checkpoint_sha256: economic_json_sha256(
            unpatched_checkpoint,
            "unpatched checkpoint",
        )?,
        patched_checkpoint_sha256: economic_json_sha256(patched_checkpoint, "patched checkpoint")?,
        ptb_input_digest,
        patch_control_digest,
        unpatched_replay_sha256: economic_json_sha256(unpatched_report, "unpatched replay")?,
        patched_replay_sha256: economic_json_sha256(patched_report, "patched replay")?,
        unpatched_observation_sha256,
        patched_observation_sha256,
    };
    binding.validate_case(unpatched_case)?;
    binding.validate_case(patched_case)?;
    Ok(binding)
}

pub fn economic_live_gate_b_provenance_sha256(
    binding: &EconomicLiveBinding,
    revision: &str,
    witness: &str,
    issuer: &str,
    issued_at: &str,
) -> Result<String, String> {
    let binding_sha256 = economic_live_binding_sha256(binding)?;
    let canonical = format!(
        "{}|B|{}|{}|{}|{}|{}|{}",
        ECONOMIC_LIVE_GATE_B_RECEIPT_SCHEMA_VERSION,
        binding_sha256,
        GATE_B_CONTROL_BINDING,
        revision,
        witness,
        issuer,
        issued_at
    );
    Ok(economic_sha256_hex(canonical.as_bytes()))
}

/// Strict v3 receipt validation against the freshly computed real binding.
pub fn load_economic_live_gate_b_receipt(
    path: &str,
    binding: &EconomicLiveBinding,
) -> Result<serde_json::Value, String> {
    let raw = std::fs::read_to_string(path)
        .map_err(|error| format!("unreadable economic live Gate-B receipt {path:?}: {error}"))?;
    let payload: serde_json::Value = serde_json::from_str(&raw)
        .map_err(|error| format!("malformed economic live Gate-B receipt: {error}"))?;
    let object = payload
        .as_object()
        .ok_or_else(|| "economic live Gate-B receipt must be an object".to_string())?;
    const REQUIRED: &[&str] = &[
        "schema_version",
        "gate",
        "passed",
        "issued_at",
        "binding_sha256",
        "control",
        "revision",
        "witness",
        "issuer",
        "provenance_sha256",
    ];
    if object.keys().any(|key| !REQUIRED.contains(&key.as_str()))
        || REQUIRED.iter().any(|key| !object.contains_key(*key))
    {
        return Err(
            "economic live Gate-B receipt requires exactly the v3 binding keys".to_string(),
        );
    }
    if object.get("schema_version").and_then(|v| v.as_str())
        != Some(ECONOMIC_LIVE_GATE_B_RECEIPT_SCHEMA_VERSION)
        || object.get("gate").and_then(|v| v.as_str()) != Some("B")
        || object.get("passed") != Some(&serde_json::Value::Bool(true))
        || object.get("control").and_then(|v| v.as_str()) != Some(GATE_B_CONTROL_BINDING)
    {
        return Err("economic live Gate-B receipt schema/gate/passed/control mismatch".to_string());
    }
    let issued_at = object
        .get("issued_at")
        .and_then(|v| v.as_str())
        .ok_or_else(|| "economic live Gate-B issued_at must be a string".to_string())?;
    chrono::DateTime::parse_from_rfc3339(issued_at)
        .map_err(|error| format!("economic live Gate-B issued_at is invalid: {error}"))?;
    for key in ["revision", "witness", "issuer"] {
        if object
            .get(key)
            .and_then(|v| v.as_str())
            .map(str::trim)
            .filter(|value| !value.is_empty())
            .is_none()
        {
            return Err(format!("economic live Gate-B {key} must be non-empty"));
        }
    }
    let expected_binding = economic_live_binding_sha256(binding)?;
    if object.get("binding_sha256").and_then(|v| v.as_str()) != Some(expected_binding.as_str()) {
        return Err(
            "economic live Gate-B binding mismatch: source/bytecode/checkpoint/replay identity changed"
                .to_string(),
        );
    }
    let expected_provenance = economic_live_gate_b_provenance_sha256(
        binding,
        object
            .get("revision")
            .and_then(|v| v.as_str())
            .unwrap_or(""),
        object.get("witness").and_then(|v| v.as_str()).unwrap_or(""),
        object.get("issuer").and_then(|v| v.as_str()).unwrap_or(""),
        issued_at,
    )?;
    if object.get("provenance_sha256").and_then(|v| v.as_str())
        != Some(expected_provenance.as_str())
    {
        return Err("economic live Gate-B provenance_sha256 mismatch".to_string());
    }
    Ok(payload)
}

/// Coupled-live activation requires BOTH the existing explicit env flag and a
/// valid v3 receipt bound to the exact real artifacts and both live controls.
pub fn economic_oracle_coupled_live_activation(
    binding: &EconomicLiveBinding,
) -> Result<String, String> {
    let enabled = std::env::var(ECONOMIC_ORACLE_ACTIVATION_ENV)
        .map(|value| {
            matches!(
                value.trim().to_ascii_lowercase().as_str(),
                "1" | "true" | "yes" | "on"
            )
        })
        .unwrap_or(false);
    if !enabled {
        return Err(
            "economic coupled-live activation is OFF: explicit env flag is unset".to_string(),
        );
    }
    let receipt_path = std::env::var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV)
        .ok()
        .filter(|path| !path.trim().is_empty())
        .unwrap_or_else(|| DEFAULT_GATE_B_RECEIPT_PATH.to_string());
    let receipt = load_economic_live_gate_b_receipt(&receipt_path, binding)?;
    receipt
        .get("provenance_sha256")
        .and_then(|value| value.as_str())
        .map(str::to_string)
        .ok_or_else(|| "economic live activation provenance is missing".to_string())
}

/// The only coupled-live oracle entry point. The pure calculator is invoked
/// in fixture mode ONLY after this stricter live activation has succeeded;
/// no network call or reward emission occurs inside this function.
pub fn verify_coupled_economic_conservation_live(
    unpatched_case: &EconomicConservationCase,
    patched_case: &EconomicConservationCase,
    binding: &EconomicLiveBinding,
) -> Result<CoupledEconomicConservationOutcome, String> {
    binding.validate_case_for_control(unpatched_case, EconomicControlKind::Unpatched9002)?;
    binding.validate_case_for_control(patched_case, EconomicControlKind::PatchedControl9006)?;
    if unpatched_case.case_id != patched_case.case_id
        || unpatched_case.caller_id != patched_case.caller_id
    {
        return Err("coupled live cases must share case_id and caller_id".to_string());
    }
    let activation_provenance_sha256 = economic_oracle_coupled_live_activation(binding)?;
    let unpatched = verify_economic_conservation(
        unpatched_case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )?;
    let patched = verify_economic_conservation(
        patched_case,
        PARALLAX_SERVICE_INFO_FALLBACK_9006,
        EconomicControlKind::PatchedControl9006,
        true,
    )?;
    let comparison = compare_economic_control(&unpatched, &patched)?;
    Ok(CoupledEconomicConservationOutcome {
        comparison,
        binding: binding.clone(),
        activation_provenance_sha256,
    })
}

#[cfg(test)]
mod pkg163_algebra_d_live_tests {
    use super::*;

    const CKPT: u64 = 341_905_794;

    fn checkpoint(endpoint: &str) -> GrpcCheckpointData {
        GrpcCheckpointData {
            sequence_number: CKPT,
            epoch: 99,
            checkpoint_digest: format!("native-checkpoint-digest-{endpoint}"),
            timestamp_ms: 1_767_000_000_000,
            network_total_transactions: 7,
            transaction_digests: vec!["real-transaction-digest".to_string()],
            end_of_epoch_data: None,
        }
    }

    fn report(endpoint: &str, fixture: bool, ptb_sha256: Option<&str>) -> ParallaxReplayReport {
        let mut live_status = "replayed_candidate_ptb_via_tonic_grpc_no_net_extraction;has_concrete_candidate_ptb=true;grpc_status=OK".to_string();
        if let Some(digest) = ptb_sha256 {
            live_status.push_str(&format!(";candidate_ptb_sha256={digest}"));
        }
        ParallaxReplayReport {
            mission_id: "real-coupled-economic-case".to_string(),
            fork_snapshot_sha256: "ab".repeat(32),
            checkpoints_replayed: 1,
            protocols_evaluated: vec!["NAVI_Prime".to_string()],
            oracles_evaluated: vec!["Pyth".to_string()],
            simulated_oracle_lag_ms: 0,
            total_anomalous_extraction_usd: 10.0,
            observations: vec![ProtocolReplayObservation {
                protocol: "NAVI_Prime".to_string(),
                checkpoint_seq: CKPT,
                oracle_price_usd: 1.0,
                spot_price_usd: 1.0,
                price_divergence_pct: 0.0,
                share_ratio_delta: 0.0,
                anomalous_dust_extracted: 10.0,
                dynamic_field_check: DynamicFieldIsolationState {
                    parent_object_id: "0xreal".to_string(),
                    dynamic_field_count: 1,
                    has_orphaned_keys: false,
                    has_type_collision: false,
                },
                oracle_states: Vec::new(),
                invariant_passed: true,
            }],
            reproduced_on_fork: false,
            temporal_window: if fixture {
                "test_fixture_window"
            } else {
                "live_grpc_window"
            }
            .to_string(),
            status: if fixture {
                "replayed_deterministic_test_fixtures;has_concrete_candidate_ptb=true".to_string()
            } else {
                live_status
            },
            grpc_streaming_active: true,
            grpc_endpoint_used: endpoint.to_string(),
            timestamp: "2026-12-29T00:00:00+00:00".to_string(),
        }
    }

    fn case(ptb_digest: String, patch_digest: String, conserved: bool) -> EconomicConservationCase {
        let drawdown = if conserved { 10.0 } else { 4.0 };
        EconomicConservationCase {
            case_id: "PKG163-LIVE-CASE".to_string(),
            caller_id: "0xreal-caller".to_string(),
            declared_reservoir_ids: vec!["reservoir".to_string()],
            after_reservoir_ids: vec!["reservoir".to_string()],
            reservoir_balances_before: vec![100.0],
            reservoir_balances_after: vec![100.0 - drawdown],
            price_vector: vec![1.0],
            flow_matrix: vec![vec![-drawdown]],
            extracted_usd: 10.0,
            package_id: "0xreal-package".to_string(),
            checkpoint_seq: CKPT,
            ptb_input_digest: ptb_digest,
            patch_control_digest: patch_digest,
        }
    }

    fn prepared_binding() -> (
        EconomicLiveBinding,
        EconomicConservationCase,
        EconomicConservationCase,
    ) {
        let source = br#"module 0xreal::pool {
    public fun withdraw(amount: u64): u64 { amount }
}"#;
        let bytecode = [0xa1, 0x1c, 0xeb, 0x0b, 0x06, 0x00, 0x00, 0x00];
        let ptb = b"real-unsigned-transaction-data-v1";
        let patch = b"real-patched-control-artifact";
        let ptb_digest = economic_sha256_hex(ptb);
        let unpatched_case = case(ptb_digest.clone(), economic_sha256_hex(patch), false);
        let patched_case = case(ptb_digest.clone(), economic_sha256_hex(patch), true);
        let binding = prepare_economic_live_binding(
            &unpatched_case,
            &patched_case,
            "pool",
            "withdraw",
            source,
            &bytecode,
            ptb,
            patch,
            &report(PARALLAX_VM2_GRPC_ENDPOINT, false, Some(&ptb_digest)),
            &report(
                PARALLAX_SERVICE_INFO_FALLBACK_9006,
                false,
                Some(&ptb_digest),
            ),
            &checkpoint("9002"),
            &checkpoint("9006"),
        )
        .expect("prepare real coupled binding");
        (binding, unpatched_case, patched_case)
    }

    fn write_receipt(binding: &EconomicLiveBinding, root: &std::path::Path) -> std::path::PathBuf {
        let issued_at = "2026-12-29T00:00:00+00:00";
        let provenance = economic_live_gate_b_provenance_sha256(
            binding,
            "56d5a0b3",
            &"77".repeat(32),
            "shadow-gate-b-issuer",
            issued_at,
        )
        .expect("receipt provenance");
        let receipt = serde_json::json!({
            "schema_version": ECONOMIC_LIVE_GATE_B_RECEIPT_SCHEMA_VERSION,
            "gate": "B",
            "passed": true,
            "issued_at": issued_at,
            "binding_sha256": economic_live_binding_sha256(binding).expect("binding hash"),
            "control": GATE_B_CONTROL_BINDING,
            "revision": "56d5a0b3",
            "witness": "77".repeat(32),
            "issuer": "shadow-gate-b-issuer",
            "provenance_sha256": provenance,
        });
        let path = root.join("gate_b_economic_live_v3.json");
        std::fs::write(
            &path,
            serde_json::to_string_pretty(&receipt).expect("receipt json"),
        )
        .expect("write receipt");
        path
    }

    #[test]
    fn coupled_live_requires_real_binding_and_v3_receipt_without_reward() {
        let root = std::env::temp_dir().join(format!(
            "pkg163_economic_live_{}_{}",
            std::process::id(),
            Utc::now().timestamp_nanos_opt().unwrap_or_default()
        ));
        std::fs::create_dir_all(&root).expect("temp receipt dir");
        let (binding, unpatched, patched) = prepared_binding();
        let receipt = write_receipt(&binding, &root);

        std::env::remove_var(ECONOMIC_ORACLE_ACTIVATION_ENV);
        std::env::set_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, &receipt);
        assert!(economic_oracle_coupled_live_activation(&binding).is_err());
        std::env::set_var(ECONOMIC_ORACLE_ACTIVATION_ENV, "1");
        let outcome = verify_coupled_economic_conservation_live(&unpatched, &patched, &binding)
            .expect("strictly activated coupled verification");
        assert!(outcome.comparison.divergence_on_unpatched_only);
        assert_eq!(outcome.activation_provenance_sha256.len(), 64);
        let serialized = serde_json::to_value(&outcome).expect("serialize outcome");
        assert!(serialized.get("reward").is_none());
        assert!(serialized.get("observed_delta").is_none());

        let mut changed = binding.clone();
        changed.source_sha256 = economic_sha256_hex(b"changed source");
        assert!(economic_oracle_coupled_live_activation(&changed).is_err());
        std::env::remove_var(ECONOMIC_ORACLE_ACTIVATION_ENV);
        std::env::remove_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV);
        let _ = std::fs::remove_dir_all(root);
    }

    #[test]
    fn fixture_report_and_bad_bytecode_cannot_prepare_live_binding() {
        let source = br#"module 0xreal::pool { public fun withdraw(amount: u64): u64 { amount } }"#;
        let ptb = b"real-unsigned-transaction-data-v1";
        let patch = b"real-patched-control-artifact";
        let ptb_digest = economic_sha256_hex(ptb);
        let unpatched = case(ptb_digest.clone(), economic_sha256_hex(patch), false);
        let patched = case(ptb_digest.clone(), economic_sha256_hex(patch), true);
        let good_bytecode = [0xa1, 0x1c, 0xeb, 0x0b, 0x06, 0x00, 0x00, 0x00];
        let error = prepare_economic_live_binding(
            &unpatched,
            &patched,
            "pool",
            "withdraw",
            source,
            &good_bytecode,
            ptb,
            patch,
            &report(PARALLAX_VM2_GRPC_ENDPOINT, true, None),
            &report(
                PARALLAX_SERVICE_INFO_FALLBACK_9006,
                false,
                Some(&ptb_digest),
            ),
            &checkpoint("9002"),
            &checkpoint("9006"),
        )
        .expect_err("fixture report must not activate live path");
        assert!(error.contains("non-fixture live PTB replay"), "{error}");
        let error = prepare_economic_live_binding(
            &unpatched,
            &patched,
            "pool",
            "withdraw",
            source,
            &[0xde, 0xad, 0xc0, 0xde, 0x06, 0x00, 0x00, 0x00],
            ptb,
            patch,
            &report(PARALLAX_VM2_GRPC_ENDPOINT, false, Some(&ptb_digest)),
            &report(
                PARALLAX_SERVICE_INFO_FALLBACK_9006,
                false,
                Some(&ptb_digest),
            ),
            &checkpoint("9002"),
            &checkpoint("9006"),
        )
        .expect_err("bad bytecode magic must fail closed");
        assert!(error.contains("0xa11ceb0b"), "{error}");
        // PKG163-PARALLAX-REVIEW-FIX: a live report replayed with DIFFERENT PTB
        // bytes (or no PTB digest at all) must never prepare the binding.
        let other_ptb_digest = economic_sha256_hex(b"other-unsigned-transaction-data-v1");
        let error = prepare_economic_live_binding(
            &unpatched,
            &patched,
            "pool",
            "withdraw",
            source,
            &good_bytecode,
            ptb,
            patch,
            &report(PARALLAX_VM2_GRPC_ENDPOINT, false, Some(&other_ptb_digest)),
            &report(
                PARALLAX_SERVICE_INFO_FALLBACK_9006,
                false,
                Some(&ptb_digest),
            ),
            &checkpoint("9002"),
            &checkpoint("9006"),
        )
        .expect_err("report bound to different PTB bytes must fail closed");
        assert!(
            error.contains("not bound to the exact verified PTB bytes"),
            "{error}"
        );
        let error = prepare_economic_live_binding(
            &unpatched,
            &patched,
            "pool",
            "withdraw",
            source,
            &good_bytecode,
            ptb,
            patch,
            &report(PARALLAX_VM2_GRPC_ENDPOINT, false, None),
            &report(
                PARALLAX_SERVICE_INFO_FALLBACK_9006,
                false,
                Some(&ptb_digest),
            ),
            &checkpoint("9002"),
            &checkpoint("9006"),
        )
        .expect_err("label-only live report must fail closed");
        assert!(
            error.contains("not bound to the exact verified PTB bytes"),
            "{error}"
        );
    }

    #[test]
    fn non_finite_column_and_reservoir_aggregates_fail_closed() {
        // Individually finite entries whose y^T C column aggregate cancels to
        // NaN (inf - inf): f64::max ignores NaN, so without the review fix the
        // invariant would silently hold at -inf.
        let mut nan_column = case("aa".repeat(32), "bb".repeat(32), true);
        nan_column.price_vector = vec![1e308, 1e308];
        nan_column.flow_matrix = vec![vec![1e308], vec![-1e308]];
        let error = verify_economic_conservation(
            &nan_column,
            PARALLAX_VM2_GRPC_ENDPOINT,
            EconomicControlKind::Unpatched9002,
            true,
        )
        .expect_err("NaN y^T C column aggregate must fail closed");
        assert!(error.contains("P-invariant column 0"), "{error}");
        // Individually finite balances whose totals overflow to +inf make the
        // drawdown inf - inf = NaN; every NaN comparison is false, which would
        // silently accept unauthorized value creation.
        let mut inf_totals = case("aa".repeat(32), "bb".repeat(32), true);
        inf_totals.declared_reservoir_ids = vec!["r1".to_string(), "r2".to_string()];
        inf_totals.after_reservoir_ids = vec!["r1".to_string(), "r2".to_string()];
        inf_totals.reservoir_balances_before = vec![f64::MAX, f64::MAX];
        inf_totals.reservoir_balances_after = vec![f64::MAX, f64::MAX];
        inf_totals.price_vector = vec![1.0];
        inf_totals.flow_matrix = vec![vec![0.0]];
        let error = verify_economic_conservation(
            &inf_totals,
            PARALLAX_VM2_GRPC_ENDPOINT,
            EconomicControlKind::Unpatched9002,
            true,
        )
        .expect_err("non-finite reservoir totals must fail closed");
        assert!(error.contains("reservoir totals must be finite"), "{error}");
    }

    #[test]
    fn swapped_observations_fail_closed_against_the_receipt_bound_binding() {
        let (binding, unpatched, patched) = prepared_binding();
        // Swap ONLY the observation content; every identity field stays equal.
        let mut swapped = unpatched.clone();
        swapped.reservoir_balances_after = vec![50.0];
        swapped.flow_matrix = vec![vec![-50.0]];
        assert_eq!(swapped.ptb_input_digest, unpatched.ptb_input_digest);
        let error = binding
            .validate_case_for_control(&swapped, EconomicControlKind::Unpatched9002)
            .expect_err("swapped observations must not validate");
        assert!(
            error.contains("receipt-bound observation identity"),
            "{error}"
        );
        assert!(binding
            .validate_case_for_control(&unpatched, EconomicControlKind::Unpatched9002)
            .is_ok());
        assert!(binding
            .validate_case_for_control(&patched, EconomicControlKind::PatchedControl9006)
            .is_ok());
        assert_ne!(
            economic_observation_sha256(&unpatched).unwrap(),
            economic_observation_sha256(&swapped).unwrap()
        );
    }
}
