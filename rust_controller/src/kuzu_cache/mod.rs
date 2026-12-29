//! Lock-Free LadybugDB 0.24.0 / Kùzu L2 W1..W10 Hint Cache (PKG-139 Strangler-Fig).
//!
//! Prefers `lbug_l2_w1_w10.arrow` (`source=shm_arrow_lbug:...`) whenever present
//! (even if `arrow_path` was explicitly pointed at sibling `kuzu_l2_w1_w10.arrow`,
//! unless `SHADOW_FORCE_LEGACY_KUZU_ARROW=1`), falls back cleanly to
//! `kuzu_l2_w1_w10.arrow`, then JSON index, then live structural fallback.

mod arrow_ipc;
#[cfg(test)]
mod tests;

pub use arrow_ipc::{encode_arrow_ipc_utf8_stream, parse_arrow_ipc_string_table, ArrowStringTable};

use arrow_ipc::{build_arrow_hint_entries, extract_hints_from_arrow, ArrowHintEntry};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use crate::storage_router::StorageRouter;

/// Resolves the active SHADOW IPC root directory:
/// `SHADOW_IPC_DIR` -> `SHADOW_IPC_ROOT` -> `/srv/shadow/prod/ipc` (if dir exists) -> `/dev/shm/shadow_ipc`.
pub fn resolve_shadow_ipc_root() -> PathBuf {
    for var in ["SHADOW_IPC_DIR", "SHADOW_IPC_ROOT"] {
        if let Ok(val) = std::env::var(var) {
            let trimmed = val.trim();
            if !trimmed.is_empty() {
                return PathBuf::from(trimmed);
            }
        }
    }
    let prod_ipc = Path::new("/srv/shadow/prod/ipc");
    if prod_ipc.is_dir() {
        return prod_ipc.to_path_buf();
    }
    PathBuf::from("/dev/shm/shadow_ipc")
}

/// Canonical shared-memory index path atomically published by the L2 indexer.
pub const DEFAULT_KUZU_SHM_INDEX_PATH: &str = "/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json";
/// Primary shared-memory Arrow IPC stream path atomically published by LadybugDB 0.24.0 L2 indexer.
pub const DEFAULT_LADYBUG_SHM_ARROW_PATH: &str = "/dev/shm/shadow_ipc/lbug_l2_w1_w10.arrow";
/// Legacy shared-memory Arrow IPC stream path (fallback when `lbug_l2_w1_w10.arrow` is absent).
pub const DEFAULT_KUZU_SHM_ARROW_PATH: &str = "/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow";
/// Optional Dual-Graph Arrow IPC stream path in SHM.
pub const DEFAULT_DUAL_GRAPH_PROJECTION_ARROW_PATH: &str =
    "/dev/shm/shadow_ipc/dual_graph_projection_stream.arrow";

/// Explicit outcome classifying where L2 W1..W10 hints came from.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum KuzuReadOutcome {
    FreshIndex,
    CachedL2,
    LiveSubprocessL2,
    StructuralFallbackIncomplete,
    LockedDegraded,
    IndexUnavailableFailClosed,
}

impl KuzuReadOutcome {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::FreshIndex => "FreshIndex",
            Self::CachedL2 => "CachedL2",
            Self::LiveSubprocessL2 => "LiveSubprocessL2",
            Self::StructuralFallbackIncomplete => "StructuralFallbackIncomplete",
            Self::LockedDegraded => "LockedDegraded",
            Self::IndexUnavailableFailClosed => "IndexUnavailableFailClosed",
        }
    }

    pub fn is_complete_index(&self) -> bool {
        matches!(self, Self::FreshIndex | Self::CachedL2)
    }
}

/// Structured result returned by `KuzuHintCache::lookup_w1_w10_hints`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct KuzuHintLookupResult {
    pub hints: Vec<String>,
    pub outcome: KuzuReadOutcome,
    pub source_detail: String,
}

/// In-memory TTL + lock-free SHM Arrow IPC / JSON index cache for L2 W1..W10 structural hints.
#[derive(Debug)]
pub struct KuzuHintCache {
    index_path: PathBuf,
    arrow_path: PathBuf,
    ttl: Duration,
    lock_backoff: Duration,
    cache: HashMap<(String, String, String), (Instant, Vec<String>)>,
    parsed_index: Option<(String, serde_json::Value)>,
    parsed_arrow: Option<(String, Vec<ArrowHintEntry>)>,
    lock_backoff_until: Option<Instant>,
}

impl Default for KuzuHintCache {
    fn default() -> Self {
        let ipc_root = resolve_shadow_ipc_root();
        let index_path = std::env::var("SHADOW_KUZU_SHM_INDEX_PATH")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| ipc_root.join("kuzu_l2_w1_w10_index.json"));
        let arrow_path = std::env::var("SHADOW_LBUG_SHM_ARROW_PATH")
            .or_else(|_| std::env::var("SHADOW_KUZU_SHM_ARROW_PATH"))
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                let lbug = ipc_root.join("lbug_l2_w1_w10.arrow");
                if lbug.is_file() {
                    lbug
                } else {
                    ipc_root.join("kuzu_l2_w1_w10.arrow")
                }
            });
        Self::new(index_path).with_arrow_path(arrow_path)
    }
}

impl KuzuHintCache {
    pub fn new(index_path: PathBuf) -> Self {
        Self::with_durations(
            index_path,
            Duration::from_secs(120),
            Duration::from_secs(30),
        )
    }

    pub fn with_durations(index_path: PathBuf, ttl: Duration, lock_backoff: Duration) -> Self {
        let arrow_path = index_path
            .parent()
            .map(|p| {
                let lbug = p.join("lbug_l2_w1_w10.arrow");
                if lbug.is_file() {
                    lbug
                } else {
                    p.join("kuzu_l2_w1_w10.arrow")
                }
            })
            .unwrap_or_else(|| resolve_shadow_ipc_root().join("kuzu_l2_w1_w10.arrow"));
        Self {
            index_path,
            arrow_path,
            ttl,
            lock_backoff,
            cache: HashMap::new(),
            parsed_index: None,
            parsed_arrow: None,
            lock_backoff_until: None,
        }
    }

    pub fn with_arrow_path(mut self, arrow_path: PathBuf) -> Self {
        self.arrow_path = arrow_path;
        self
    }

    pub fn index_path(&self) -> &Path {
        &self.index_path
    }

    pub fn arrow_path(&self) -> &Path {
        &self.arrow_path
    }

    pub fn is_lock_backoff_active(&self) -> bool {
        self.lock_backoff_until
            .is_some_and(|until| Instant::now() < until)
    }

    pub fn clear_cache(&mut self) {
        self.cache.clear();
        self.parsed_index = None;
        self.parsed_arrow = None;
        self.lock_backoff_until = None;
    }

    fn resolve_effective_arrow_path(&self) -> PathBuf {
        let force_legacy = std::env::var("SHADOW_FORCE_LEGACY_KUZU_ARROW")
            .map(|v| v.trim() == "1")
            .unwrap_or(false);
        if !force_legacy {
            if let Some(parent) = self.arrow_path.parent() {
                let lbug_sibling = parent.join("lbug_l2_w1_w10.arrow");
                if lbug_sibling.is_file()
                    && std::fs::metadata(&lbug_sibling)
                        .map(|m| m.len() > 0)
                        .unwrap_or(false)
                {
                    return lbug_sibling;
                }
            }
        }
        self.arrow_path.clone()
    }

    /// Reads hints primarily from lock-free SHM Apache Arrow IPC v2 (preferring sibling
    /// `lbug_l2_w1_w10.arrow` over `kuzu_l2_w1_w10.arrow` unless `SHADOW_FORCE_LEGACY_KUZU_ARROW=1`).
    pub fn lookup_arrow_only(
        &mut self,
        module: &str,
        function: &str,
    ) -> Option<KuzuHintLookupResult> {
        let effective_path = self.resolve_effective_arrow_path();
        let is_lbug = effective_path
            .file_name()
            .and_then(|n| n.to_str())
            .map(|n| n.starts_with("lbug_"))
            .unwrap_or(false);
        let raw = match std::fs::read(&effective_path) {
            Ok(raw) if !raw.is_empty() => raw,
            _ => {
                self.parsed_arrow = None;
                return None;
            }
        };
        let digest = format!("{:x}", Sha256::digest(&raw));
        if self
            .parsed_arrow
            .as_ref()
            .map(|(k, _)| k != &digest)
            .unwrap_or(true)
        {
            match parse_arrow_ipc_string_table(&raw) {
                Ok(table) if !table.rows.is_empty() => {
                    let entries = build_arrow_hint_entries(&table);
                    self.cache.clear();
                    self.parsed_arrow = Some((digest.clone(), entries));
                }
                _ => {
                    self.parsed_arrow = None;
                    return None;
                }
            }
        }
        let entries = self.parsed_arrow.as_ref().map(|(_, e)| e)?;
        let mod_lc = module.trim().to_ascii_lowercase();
        let fn_lc = function.trim().to_ascii_lowercase();
        let cache_key = (format!("arrow:{}", digest), mod_lc.clone(), fn_lc.clone());
        let now = Instant::now();
        let cache_prefix = if is_lbug {
            "shm_arrow_lbug_cache"
        } else {
            "shm_arrow_cache"
        };
        let live_prefix = if is_lbug {
            "shm_arrow_lbug"
        } else {
            "shm_arrow"
        };
        if let Some((inserted_at, cached_hints)) = self.cache.get(&cache_key) {
            if now.duration_since(*inserted_at) < self.ttl {
                return Some(KuzuHintLookupResult {
                    hints: cached_hints.clone(),
                    outcome: KuzuReadOutcome::CachedL2,
                    source_detail: format!(
                        "{}:{}@{}",
                        cache_prefix,
                        effective_path.display(),
                        digest
                    ),
                });
            }
        }
        let hints = extract_hints_from_arrow(entries, &mod_lc, &fn_lc);
        self.cache.insert(cache_key, (now, hints.clone()));
        Some(KuzuHintLookupResult {
            hints,
            outcome: KuzuReadOutcome::FreshIndex,
            source_detail: format!("{}:{}@{}", live_prefix, effective_path.display(), digest),
        })
    }

    fn extract_hints_from_index(
        index: &serde_json::Value,
        mod_lc: &str,
        fn_lc: &str,
    ) -> Vec<String> {
        let mut hints = Vec::new();
        let key_exact = format!("{}::{}", mod_lc, fn_lc);

        let push_arr = |arr: &[serde_json::Value], prefix: &str, out: &mut Vec<String>| {
            for t in arr
                .iter()
                .filter_map(|v| v.as_str())
                .map(str::trim)
                .filter(|s| !s.is_empty())
            {
                out.push(if prefix.is_empty() {
                    t.to_string()
                } else {
                    format!("{prefix}{t}")
                });
            }
        };
        let mut push_from_val = |val: &serde_json::Value| {
            if let Some(arr) = val.as_array() {
                push_arr(arr, "", &mut hints);
            } else if let Some(obj) = val.as_object() {
                if let Some(arr) = obj.get("hints").and_then(|v| v.as_array()) {
                    push_arr(arr, "", &mut hints);
                }
                if let Some(arr) = obj.get("relations").and_then(|v| v.as_array()) {
                    push_arr(arr, "kuzu_rel:", &mut hints);
                }
            }
        };

        if let Some(by_target) = index.get("by_target").and_then(|v| v.as_object()) {
            for (k, v) in by_target {
                let kl = k.to_ascii_lowercase();
                if kl == key_exact
                    || kl.ends_with(&format!("::{}", key_exact))
                    || (!fn_lc.is_empty() && kl == fn_lc)
                {
                    push_from_val(v);
                }
            }
        }
        if let Some(by_module) = index.get("by_module").and_then(|v| v.as_object()) {
            for (k, v) in by_module {
                let kl = k.to_ascii_lowercase();
                if !mod_lc.is_empty() && (kl == mod_lc || kl.ends_with(&format!("::{}", mod_lc))) {
                    push_from_val(v);
                }
            }
        }
        if let Some(entries) = index.get("entries").and_then(|v| v.as_array()) {
            for entry in entries {
                let em = entry
                    .get("module")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_ascii_lowercase();
                let ef = entry
                    .get("function")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_ascii_lowercase();
                let matched = (!fn_lc.is_empty()
                    && ef == fn_lc
                    && (mod_lc.is_empty()
                        || em == mod_lc
                        || em.ends_with(&format!("::{}", mod_lc))))
                    || (!mod_lc.is_empty()
                        && ef.is_empty()
                        && (em == mod_lc || em.ends_with(&format!("::{}", mod_lc))));
                if matched {
                    push_from_val(entry);
                }
            }
        }
        if let Some(root_map) = index.as_object() {
            for (k, v) in root_map {
                if matches!(
                    k.as_str(),
                    "by_target"
                        | "by_module"
                        | "entries"
                        | "generated_at"
                        | "schema_version"
                        | "stats"
                ) {
                    continue;
                }
                let kl = k.to_ascii_lowercase();
                if kl == key_exact || (!mod_lc.is_empty() && kl == mod_lc) {
                    push_from_val(v);
                }
            }
        }

        hints.sort();
        hints.dedup();
        hints
    }

    fn extract_corpus_sha256(val: &serde_json::Value) -> Option<String> {
        val.get("corpus_sha256")
            .or_else(|| val.pointer("/stats/corpus_sha256"))
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_ascii_lowercase())
            .filter(|s| !s.is_empty())
    }

    fn has_valid_projection_section(val: &serde_json::Value) -> bool {
        val.get("by_target").and_then(|v| v.as_object()).is_some()
            || val.get("by_module").and_then(|v| v.as_object()).is_some()
            || val.get("entries").and_then(|v| v.as_array()).is_some()
    }

    fn check_summary_corpus_coherence(&self, index_val: &serde_json::Value) -> Result<(), String> {
        let Some(summary_path) = self
            .index_path
            .parent()
            .map(|p| p.join("kuzu_l2_summary.json"))
        else {
            return Ok(());
        };
        if !summary_path.is_file() {
            return Ok(());
        }
        let Ok(raw_summary) = std::fs::read_to_string(&summary_path) else {
            return Ok(());
        };
        let Ok(summary_val) = serde_json::from_str::<serde_json::Value>(&raw_summary) else {
            return Ok(());
        };
        let summary_sha = Self::extract_corpus_sha256(&summary_val);
        let index_sha = Self::extract_corpus_sha256(index_val);
        if let Some(ref s_sha) = summary_sha {
            match index_sha.as_deref() {
                Some(i_sha) if i_sha == s_sha => Ok(()),
                other => Err(format!(
                    "kuzu_summary_index_corpus_sha256_mismatch:summary={} index={:?}",
                    s_sha, other
                )),
            }
        } else {
            Ok(())
        }
    }

    pub fn lookup_index_only(
        &mut self,
        module: &str,
        function: &str,
    ) -> Option<KuzuHintLookupResult> {
        let raw = match std::fs::read(&self.index_path) {
            Ok(raw) if !raw.is_empty() => raw,
            _ => {
                self.parsed_index = None;
                self.cache.clear();
                return None;
            }
        };
        let digest = format!("{:x}", Sha256::digest(&raw));
        if self
            .parsed_index
            .as_ref()
            .map(|(key, _)| key != &digest)
            .unwrap_or(true)
        {
            self.cache.clear();
            self.parsed_index = serde_json::from_slice(&raw)
                .ok()
                .map(|parsed| (digest.clone(), parsed));
        }
        let mod_lc = module.trim().to_ascii_lowercase();
        let fn_lc = function.trim().to_ascii_lowercase();
        let cache_key = (digest.clone(), mod_lc.clone(), fn_lc.clone());
        let now = Instant::now();

        let index_val = match self.parsed_index.as_ref() {
            Some((_, v)) => v,
            None => {
                self.cache.clear();
                return None;
            }
        };
        if !Self::has_valid_projection_section(index_val) {
            self.parsed_index = None;
            self.cache.clear();
            return None;
        }
        if self.check_summary_corpus_coherence(index_val).is_err() {
            self.parsed_index = None;
            self.cache.clear();
            return None;
        }
        let stats = index_val.get("stats")?;
        if stats.get("index_complete").and_then(|v| v.as_bool()) != Some(true) {
            self.parsed_index = None;
            self.cache.clear();
            return None;
        }
        if stats
            .get("query_pages_truncated")
            .and_then(|v| v.as_array())
            .is_none()
        {
            self.parsed_index = None;
            self.cache.clear();
            return None;
        }
        if !stats
            .get("query_pages_truncated")
            .and_then(|v| v.as_array())
            .is_some_and(|pages| pages.is_empty())
        {
            self.parsed_index = None;
            self.cache.clear();
            return None;
        }
        if let Some((inserted_at, cached_hints)) = self.cache.get(&cache_key) {
            if now.duration_since(*inserted_at) < self.ttl {
                return Some(KuzuHintLookupResult {
                    hints: cached_hints.clone(),
                    outcome: KuzuReadOutcome::CachedL2,
                    source_detail: format!(
                        "shm_index_cache:{}@{}",
                        self.index_path.display(),
                        digest
                    ),
                });
            }
        }
        let hints = Self::extract_hints_from_index(index_val, &mod_lc, &fn_lc);
        self.cache.insert(cache_key, (now, hints.clone()));
        Some(KuzuHintLookupResult {
            hints,
            outcome: KuzuReadOutcome::FreshIndex,
            source_detail: format!("shm_index:{}@{}", self.index_path.display(), digest),
        })
    }

    pub fn detect_index_unavailable_reason(&self) -> Option<String> {
        let mut status_claims_complete = false;
        let sibling_status_path = self
            .index_path
            .parent()
            .map(|p| p.join("movy_l0_l9_status.json"));
        if let Some(ref sp) = sibling_status_path {
            if let Ok(raw) = std::fs::read_to_string(sp) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                    let idx_status = val
                        .get("index_status")
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    let kuzu_complete = val.get("kuzu_index_complete").and_then(|v| v.as_bool());
                    if idx_status.eq_ignore_ascii_case("WITHDRAWN_FAIL_CLOSED")
                        || kuzu_complete == Some(false)
                    {
                        return Some(format!(
                            "kuzu_index_withdrawn_fail_closed:index_status={} kuzu_index_complete={:?} status_file={}",
                            idx_status,
                            kuzu_complete,
                            sp.display()
                        ));
                    }
                    if kuzu_complete == Some(true) || idx_status.eq_ignore_ascii_case("COMPLETE") {
                        status_claims_complete = true;
                    }
                }
            }
        }
        if !self.index_path.is_file() {
            if status_claims_complete {
                return Some(format!(
                    "kuzu_index_status_split_brain_missing:{} (status_claims_complete_but_index_missing)",
                    self.index_path.display()
                ));
            }
            return Some(format!(
                "kuzu_full_index_missing:{} (summary_not_substituted)",
                self.index_path.display()
            ));
        }
        let Ok(raw) = std::fs::read(&self.index_path) else {
            return Some(format!(
                "kuzu_full_index_unreadable:{}",
                self.index_path.display()
            ));
        };
        if raw.is_empty() {
            return Some(format!(
                "kuzu_full_index_empty:{}",
                self.index_path.display()
            ));
        }
        let Ok(val) = serde_json::from_slice::<serde_json::Value>(&raw) else {
            return Some(format!(
                "kuzu_full_index_malformed_json:{}",
                self.index_path.display()
            ));
        };
        if val
            .get("stats")
            .and_then(|s| s.get("index_complete"))
            .and_then(|v| v.as_bool())
            != Some(true)
        {
            return Some(format!(
                "kuzu_index_complete_false:{}",
                self.index_path.display()
            ));
        }
        if !val
            .get("stats")
            .and_then(|s| s.get("query_pages_truncated"))
            .and_then(|v| v.as_array())
            .is_some_and(|arr| arr.is_empty())
        {
            return Some(format!(
                "kuzu_index_query_pages_truncated:{}",
                self.index_path.display()
            ));
        }
        if !Self::has_valid_projection_section(&val) {
            return Some(format!(
                "kuzu_index_projection_missing:{}",
                self.index_path.display()
            ));
        }
        if let Err(mismatch) = self.check_summary_corpus_coherence(&val) {
            return Some(mismatch);
        }
        None
    }

    pub fn lookup_index_strict_fail_closed(
        &mut self,
        module: &str,
        function: &str,
    ) -> KuzuHintLookupResult {
        if let Some(reason) = self.detect_index_unavailable_reason() {
            self.parsed_index = None;
            self.cache.clear();
            return KuzuHintLookupResult {
                hints: Vec::new(),
                outcome: KuzuReadOutcome::IndexUnavailableFailClosed,
                source_detail: reason,
            };
        }
        match self.lookup_index_only(module, function) {
            Some(res) => res,
            None => KuzuHintLookupResult {
                hints: Vec::new(),
                outcome: KuzuReadOutcome::IndexUnavailableFailClosed,
                source_detail: format!(
                    "kuzu_index_unavailable_fail_closed:{}",
                    self.index_path.display()
                ),
            },
        }
    }

    pub fn lookup_w1_w10_hints(
        &mut self,
        router: &StorageRouter,
        module: &str,
        function: &str,
    ) -> KuzuHintLookupResult {
        if let Some(reason) = self.detect_index_unavailable_reason() {
            if reason.starts_with("kuzu_index_withdrawn_fail_closed:")
                || reason.starts_with("kuzu_index_complete_false:")
                || reason.starts_with("kuzu_index_projection_missing:")
                || reason.starts_with("kuzu_summary_index_corpus_sha256_mismatch:")
                || reason.starts_with("kuzu_index_status_split_brain_missing:")
                || reason.starts_with("kuzu_full_index_empty:")
                || reason.starts_with("kuzu_full_index_malformed_json:")
                || reason.starts_with("kuzu_index_query_pages_truncated:")
            {
                self.parsed_index = None;
                self.parsed_arrow = None;
                self.cache.clear();
                return KuzuHintLookupResult {
                    hints: Vec::new(),
                    outcome: KuzuReadOutcome::IndexUnavailableFailClosed,
                    source_detail: reason,
                };
            }
        }
        if let Some(res) = self.lookup_arrow_only(module, function) {
            return res;
        }
        if let Some(res) = self.lookup_index_only(module, function) {
            return res;
        }

        let mod_lc = module.trim().to_ascii_lowercase();
        let fn_lc = function.trim().to_ascii_lowercase();
        let cache_key = ("structural_fallback".to_string(), mod_lc, fn_lc);
        let now = Instant::now();

        if let Some((inserted_at, cached_hints)) = self.cache.get(&cache_key) {
            if now.duration_since(*inserted_at) < self.ttl {
                return KuzuHintLookupResult {
                    hints: cached_hints.clone(),
                    outcome: KuzuReadOutcome::StructuralFallbackIncomplete,
                    source_detail: "structural_subprocess_ttl_cache;w_predicates_incomplete"
                        .to_string(),
                };
            }
        }

        if let Some(until) = self.lock_backoff_until {
            if now < until {
                return KuzuHintLookupResult {
                    hints: Vec::new(),
                    outcome: KuzuReadOutcome::LockedDegraded,
                    source_detail: format!(
                        "kuzu_lock_backoff_remaining_secs={}",
                        until.saturating_duration_since(now).as_secs()
                    ),
                };
            }
            self.lock_backoff_until = None;
        }

        match router.query_kuzu_w1_w10_live_subprocess_only(module, function) {
            Ok(hints) => {
                self.cache.insert(cache_key, (now, hints.clone()));
                KuzuHintLookupResult {
                    hints,
                    outcome: KuzuReadOutcome::StructuralFallbackIncomplete,
                    source_detail: format!(
                        "structural_live_cypher:{};w_predicates_incomplete",
                        router.resolve_kuzu_l2_db_path().display()
                    ),
                }
            }
            Err(err) => {
                self.lock_backoff_until = Some(now + self.lock_backoff);
                KuzuHintLookupResult {
                    hints: Vec::new(),
                    outcome: KuzuReadOutcome::LockedDegraded,
                    source_detail: err,
                }
            }
        }
    }
}
