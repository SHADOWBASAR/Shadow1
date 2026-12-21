//! Lock-Free Kùzu L2 W1..W10 Hint Cache.
//!
//! Reads atomically published `/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json` first
//! (zero POSIX file locks), caches lookups per `(index_digest, module, fn)`
//! with a 120-second TTL, and falls back to a SINGLE batched Cypher query with a
//! 30-second lock-backoff circuit breaker instead of `12x` per-iteration subprocess fan-out.
//! The live query returns structural edges only, never a complete W predicate result.
//!
//! Always returns an explicit `KuzuReadOutcome` (`FreshIndex`, `CachedL2`,
//! `StructuralFallbackIncomplete`, `LockedDegraded`) with zero silent heuristic masking.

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

/// Canonical shared-memory index path atomically published by the Kùzu L2 indexer.
pub const DEFAULT_KUZU_SHM_INDEX_PATH: &str = "/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json";
/// Primary shared-memory Arrow IPC stream path atomically published by LadybugDB 0.24.0 L2 indexer.
pub const DEFAULT_LADYBUG_SHM_ARROW_PATH: &str = "/dev/shm/shadow_ipc/lbug_l2_w1_w10.arrow";
/// Legacy shared-memory Arrow IPC stream path (fallback when `lbug_l2_w1_w10.arrow` is absent).
pub const DEFAULT_KUZU_SHM_ARROW_PATH: &str = "/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow";
/// Optional Dual-Graph Arrow IPC stream path in SHM.
pub const DEFAULT_DUAL_GRAPH_PROJECTION_ARROW_PATH: &str =
    "/dev/shm/shadow_ipc/dual_graph_projection_stream.arrow";

#[derive(Debug, Clone)]
struct ArrowFieldSpec {
    name: String,
    type_type: u8,
}

/// Decoded UTF-8 / string-view table parsed from an Apache Arrow IPC v2 Stream or File.
#[derive(Debug, Clone, Default)]
pub struct ArrowStringTable {
    pub columns: Vec<String>,
    pub rows: Vec<Vec<String>>,
}

impl ArrowStringTable {
    pub fn column_index(&self, name: &str) -> Option<usize> {
        let needle = name.trim().to_ascii_lowercase();
        self.columns
            .iter()
            .position(|c| c.trim().to_ascii_lowercase() == needle)
    }
}

struct FlatBufferSlice<'a>(&'a [u8]);

impl<'a> FlatBufferSlice<'a> {
    fn read_u16(&self, off: usize) -> Result<u16, String> {
        self.0
            .get(off..off + 2)
            .map(|s| u16::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading u16 in Arrow FlatBuffer".to_string())
    }

    fn read_u32(&self, off: usize) -> Result<u32, String> {
        self.0
            .get(off..off + 4)
            .map(|s| u32::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading u32 in Arrow FlatBuffer".to_string())
    }

    fn read_i32(&self, off: usize) -> Result<i32, String> {
        self.0
            .get(off..off + 4)
            .map(|s| i32::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading i32 in Arrow FlatBuffer".to_string())
    }

    fn read_i64(&self, off: usize) -> Result<i64, String> {
        self.0
            .get(off..off + 8)
            .map(|s| i64::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading i64 in Arrow FlatBuffer".to_string())
    }

    fn field_off(&self, table_pos: usize, fidx: usize) -> Result<Option<usize>, String> {
        let vtable_off = self.read_i32(table_pos)? as i64;
        let vtable_pos_i64 = table_pos as i64 - vtable_off;
        if vtable_pos_i64 < 0 || vtable_pos_i64 as usize + 4 > self.0.len() {
            return Err("Arrow FlatBuffer vtable position out of bounds".to_string());
        }
        let vtable_pos = vtable_pos_i64 as usize;
        let vtable_len = self.read_u16(vtable_pos)? as usize;
        let entry_off = 4 + fidx * 2;
        if entry_off + 2 > vtable_len {
            return Ok(None);
        }
        let in_table = self.read_u16(vtable_pos + entry_off)? as usize;
        if in_table == 0 {
            Ok(None)
        } else {
            Ok(Some(table_pos + in_table))
        }
    }

    fn subtable_pos(&self, table_pos: usize, fidx: usize) -> Result<Option<usize>, String> {
        if let Some(fpos) = self.field_off(table_pos, fidx)? {
            let rel = self.read_u32(fpos)? as usize;
            Ok(Some(fpos + rel))
        } else {
            Ok(None)
        }
    }

    fn vector_pos(&self, table_pos: usize, fidx: usize) -> Result<Option<(usize, usize)>, String> {
        if let Some(fpos) = self.field_off(table_pos, fidx)? {
            let rel = self.read_u32(fpos)? as usize;
            let vec_start = fpos + rel;
            let count = self.read_u32(vec_start)? as usize;
            Ok(Some((vec_start + 4, count)))
        } else {
            Ok(None)
        }
    }

    fn read_string(&self, str_ref_pos: usize) -> Result<String, String> {
        let rel = self.read_u32(str_ref_pos)? as usize;
        let str_pos = str_ref_pos + rel;
        let len = self.read_u32(str_pos)? as usize;
        let raw = self
            .0
            .get(str_pos + 4..str_pos + 4 + len)
            .ok_or_else(|| "Truncated UTF-8 string in Arrow FlatBuffer".to_string())?;
        Ok(String::from_utf8_lossy(raw).to_string())
    }
}

fn arrow_validity_is_valid(body: &[u8], val_buf: (usize, usize), row_idx: usize) -> bool {
    if val_buf.1 == 0 {
        return true;
    }
    let Some(slice) = body.get(val_buf.0..val_buf.0 + val_buf.1) else {
        return true;
    };
    slice
        .get(row_idx / 8)
        .map(|byte| (byte & (1 << (row_idx % 8))) != 0)
        .unwrap_or(true)
}

fn decode_arrow_utf8_column(
    body: &[u8],
    n_rows: usize,
    val_buf: (usize, usize),
    off_buf: (usize, usize),
    data_buf: (usize, usize),
    large_offsets: bool,
) -> Result<Vec<String>, String> {
    let off_slice = body
        .get(off_buf.0..off_buf.0 + off_buf.1)
        .ok_or_else(|| "Arrow Utf8 offsets buffer out of bounds".to_string())?;
    let data_slice = body
        .get(data_buf.0..data_buf.0 + data_buf.1)
        .ok_or_else(|| "Arrow Utf8 data buffer out of bounds".to_string())?;
    let off_fb = FlatBufferSlice(off_slice);
    let mut vals = Vec::with_capacity(n_rows);
    for r in 0..n_rows {
        if !arrow_validity_is_valid(body, val_buf, r) {
            vals.push(String::new());
            continue;
        }
        let (start, end) = if large_offsets {
            (
                off_fb.read_i64(r * 8)? as usize,
                off_fb.read_i64((r + 1) * 8)? as usize,
            )
        } else {
            (
                off_fb.read_i32(r * 4)? as usize,
                off_fb.read_i32((r + 1) * 4)? as usize,
            )
        };
        let bytes = data_slice
            .get(start..end)
            .ok_or_else(|| format!("Arrow Utf8 slice [{start}..{end}] out of bounds"))?;
        vals.push(String::from_utf8_lossy(bytes).to_string());
    }
    Ok(vals)
}

/// Pure Safe-Rust Apache Arrow IPC v2 Stream + File reader (`pyarrow.ipc.new_stream` and
/// `ARROW1\0\0` IPC file format) for `kuzu_l2_w1_w10.arrow` and `dual_graph_projection_stream.arrow`.
pub fn parse_arrow_ipc_string_table(bytes: &[u8]) -> Result<ArrowStringTable, String> {
    if bytes.len() < 8 {
        return Err("Arrow IPC buffer too small (< 8 bytes)".to_string());
    }
    let (mut pos, end_limit) = if bytes.starts_with(b"ARROW1\0\0") {
        if bytes.len() < 18 || &bytes[bytes.len() - 6..] != b"ARROW1" {
            return Err("Invalid Arrow IPC file footer".to_string());
        }
        (8usize, bytes.len() - 6)
    } else {
        (0usize, bytes.len())
    };

    let mut schema: Vec<ArrowFieldSpec> = Vec::new();
    let mut rows: Vec<Vec<String>> = Vec::new();
    let root_fb = FlatBufferSlice(bytes);

    while pos + 4 <= end_limit {
        let cont = root_fb.read_u32(pos)?;
        let (prefix_len, meta_len_i32) = if cont == 0xFFFF_FFFF {
            if pos + 8 > end_limit {
                break;
            }
            (8usize, root_fb.read_i32(pos + 4)?)
        } else {
            (4usize, cont as i32)
        };
        if meta_len_i32 <= 0 {
            break;
        }
        let meta_start = pos + prefix_len;
        let meta_end = meta_start
            .checked_add(meta_len_i32 as usize)
            .ok_or_else(|| "Arrow metadata length overflow".to_string())?;
        let meta_bytes = bytes
            .get(meta_start..meta_end)
            .ok_or_else(|| "Truncated Arrow IPC message metadata".to_string())?;
        if meta_end > end_limit {
            return Err("Arrow IPC message metadata exceeds buffer bounds".to_string());
        }

        let meta = FlatBufferSlice(meta_bytes);
        let root_pos = meta.read_u32(0)? as usize;
        let header_type = meta
            .field_off(root_pos, 1)?
            .and_then(|p| meta_bytes.get(p).copied())
            .unwrap_or(0);
        let raw_body_len = meta
            .field_off(root_pos, 3)?
            .map(|p| meta.read_i64(p))
            .transpose()?
            .unwrap_or(0);
        if raw_body_len < 0 {
            return Err("Negative Arrow message body length".to_string());
        }
        let body_start = meta_end;
        let body_end = body_start
            .checked_add(raw_body_len as usize)
            .ok_or_else(|| "Arrow body length overflow".to_string())?;
        let body = bytes
            .get(body_start..body_end)
            .ok_or_else(|| "Truncated Arrow IPC message body".to_string())?;

        if header_type == 1 {
            schema.clear();
            if let Some(schema_pos) = meta.subtable_pos(root_pos, 2)? {
                if let Some((fields_start, n_fields)) = meta.vector_pos(schema_pos, 1)? {
                    for i in 0..n_fields {
                        let f_ref = fields_start + i * 4;
                        let rel = meta.read_u32(f_ref)? as usize;
                        let f_pos = f_ref + rel;
                        let name = meta
                            .field_off(f_pos, 0)?
                            .map(|p| meta.read_string(p))
                            .transpose()?
                            .unwrap_or_default();
                        let type_type = meta
                            .field_off(f_pos, 2)?
                            .and_then(|p| meta_bytes.get(p).copied())
                            .unwrap_or(5);
                        schema.push(ArrowFieldSpec { name, type_type });
                    }
                }
            }
        } else if header_type == 3 && !schema.is_empty() {
            if let Some(rb_pos) = meta.subtable_pos(root_pos, 2)? {
                let n_rows = meta
                    .field_off(rb_pos, 0)?
                    .map(|p| meta.read_i64(p))
                    .transpose()?
                    .unwrap_or(0)
                    .max(0) as usize;
                let mut buffers: Vec<(usize, usize)> = Vec::new();
                if let Some((buf_start, n_bufs)) = meta.vector_pos(rb_pos, 2)? {
                    for i in 0..n_bufs {
                        let b_off = buf_start + i * 16;
                        let offset = meta.read_i64(b_off)?.max(0) as usize;
                        let length = meta.read_i64(b_off + 8)?.max(0) as usize;
                        buffers.push((offset, length));
                    }
                }

                let mut col_data: Vec<Vec<String>> = Vec::with_capacity(schema.len());
                let mut buf_idx = 0usize;
                for field in &schema {
                    match field.type_type {
                        5 | 4 => {
                            if buf_idx + 2 >= buffers.len() {
                                return Err(format!(
                                    "Missing Arrow Utf8 buffers for column '{}'",
                                    field.name
                                ));
                            }
                            let vals = decode_arrow_utf8_column(
                                body,
                                n_rows,
                                buffers[buf_idx],
                                buffers[buf_idx + 1],
                                buffers[buf_idx + 2],
                                false,
                            )?;
                            buf_idx += 3;
                            col_data.push(vals);
                        }
                        20 | 19 => {
                            if buf_idx + 2 >= buffers.len() {
                                return Err(format!(
                                    "Missing Arrow LargeUtf8 buffers for column '{}'",
                                    field.name
                                ));
                            }
                            let vals = decode_arrow_utf8_column(
                                body,
                                n_rows,
                                buffers[buf_idx],
                                buffers[buf_idx + 1],
                                buffers[buf_idx + 2],
                                true,
                            )?;
                            buf_idx += 3;
                            col_data.push(vals);
                        }
                        1 => {
                            col_data.push(vec![String::new(); n_rows]);
                        }
                        2 | 3 | 6 | 7 | 8 | 9 | 10 | 11 | 15 | 18 => {
                            buf_idx = buf_idx.saturating_add(2);
                            col_data.push(vec![String::new(); n_rows]);
                        }
                        other => {
                            return Err(format!(
                                "Unsupported Arrow field type {} on column '{}'",
                                other, field.name
                            ));
                        }
                    }
                }

                for r in 0..n_rows {
                    let row = col_data.iter().map(|c| c[r].clone()).collect();
                    rows.push(row);
                }
            }
        }
        pos = body_end;
    }

    Ok(ArrowStringTable {
        columns: schema.into_iter().map(|f| f.name).collect(),
        rows,
    })
}

fn build_arrow_hint_entries(table: &ArrowStringTable) -> Vec<ArrowHintEntry> {
    let col_target = table.column_index("target");
    let col_module = table.column_index("module");
    let col_function = table.column_index("function");
    let col_protocol = table
        .column_index("protocol")
        .or_else(|| table.column_index("protocol_name"));
    let col_defect = table
        .column_index("defect_class")
        .or_else(|| table.column_index("category"));
    let col_w = table
        .column_index("w_predicate")
        .or_else(|| table.column_index("w_predicates"));
    let col_rel = table.column_index("relation_hint");
    let col_pattern = table.column_index("pattern_id");
    let col_title = table.column_index("title");
    let col_hints = table.column_index("hints");

    let field_at = |row: &[String], idx: Option<usize>| -> String {
        idx.and_then(|i| row.get(i))
            .map(|s| s.trim().to_ascii_lowercase())
            .unwrap_or_default()
    };
    let raw_at = |row: &[String], idx: Option<usize>| -> String {
        idx.and_then(|i| row.get(i))
            .map(|s| s.trim().to_string())
            .unwrap_or_default()
    };

    table
        .rows
        .iter()
        .map(|row| {
            let target_raw = field_at(row, col_target);
            let mut mod_lc = field_at(row, col_module);
            let mut fn_lc = field_at(row, col_function);
            if !target_raw.is_empty() {
                let parts: Vec<&str> = target_raw
                    .split("::")
                    .filter(|s| !s.is_empty())
                    .collect();
                if parts.len() >= 2 && fn_lc.is_empty() {
                    fn_lc = parts[parts.len() - 1].to_string();
                    if mod_lc.is_empty() {
                        mod_lc = parts[parts.len() - 2].to_string();
                    }
                } else if parts.len() == 1 && mod_lc.is_empty() {
                    mod_lc = parts[0].to_string();
                }
            }
            let proto_lc = field_at(row, col_protocol);
            let mut hints = Vec::new();
            let w_val = raw_at(row, col_w);
            let defect_val = raw_at(row, col_defect);
            let pat_val = raw_at(row, col_pattern);
            let rel_val = raw_at(row, col_rel);
            let title_val = raw_at(row, col_title);
            let hints_val = raw_at(row, col_hints);
            if !w_val.is_empty() && !defect_val.is_empty() {
                hints.push(format!("{w_val}:{defect_val}"));
            } else if !w_val.is_empty() {
                hints.push(w_val);
            } else if !defect_val.is_empty() {
                hints.push(defect_val);
            }
            if !rel_val.is_empty() {
                hints.push(format!("kuzu_rel:{rel_val}"));
            }
            if !pat_val.is_empty() {
                hints.push(format!("kuzu_pattern:{pat_val}"));
            }
            if !title_val.is_empty() {
                hints.push(title_val);
            }
            for part in hints_val.split([';', '|']) {
                let t = part.trim();
                if !t.is_empty() {
                    hints.push(t.to_string());
                }
            }
            ArrowHintEntry {
                target_lc: target_raw,
                module_lc: mod_lc,
                function_lc: fn_lc,
                protocol_lc: proto_lc,
                hints,
            }
        })
        .collect()
}

#[derive(Debug, Clone)]
struct ArrowHintEntry {
    target_lc: String,
    module_lc: String,
    function_lc: String,
    protocol_lc: String,
    hints: Vec<String>,
}

/// Explicit outcome classifying where Kùzu L2 W1..W10 hints came from.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum KuzuReadOutcome {
    /// Loaded from the lock-free SHM JSON index file after an mtime refresh.
    FreshIndex,
    /// Served directly from the in-memory 120s TTL cache for a complete index generation.
    CachedL2,
    /// Historical outcome (deserialization compatibility). Never emitted for the structural query.
    LiveSubprocessL2,
    /// Structural edges only, not a complete W1..W11 predicate set (even with no matches).
    StructuralFallbackIncomplete,
    /// Kùzu L2 lock contention / timeout triggered the 30s backoff circuit breaker (no silent mock!).
    LockedDegraded,
    /// Fail-closed: `kuzu_l2_w1_w10_index.json` is missing, withdrawn (`WITHDRAWN_FAIL_CLOSED`),
    /// truncated, or `kuzu_index_complete == false` (never conflated with `kuzu_l2_summary.json`!).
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

    /// Returns `true` ONLY when hints came from a verified complete `kuzu_l2_w1_w10_index.json`.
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

/// In-memory TTL + lock-free SHM Arrow IPC / JSON index cache for Kùzu L2 W1..W10 structural hints.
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
        Self::with_durations(index_path, Duration::from_secs(120), Duration::from_secs(30))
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

    fn extract_hints_from_arrow(
        entries: &[ArrowHintEntry],
        mod_lc: &str,
        fn_lc: &str,
    ) -> Vec<String> {
        let mut hints = Vec::new();
        let mod_leaf = mod_lc.rsplit("::").next().unwrap_or(mod_lc);
        let key_exact = format!("{}::{}", mod_lc, fn_lc);
        let key_leaf = format!("{}::{}", mod_leaf, fn_lc);

        for entry in entries {
            let em = entry.module_lc.as_str();
            let ef = entry.function_lc.as_str();
            let et = entry.target_lc.as_str();
            let ep = entry.protocol_lc.as_str();
            let matched = (!et.is_empty()
                && (et == key_exact
                    || et == key_leaf
                    || et.ends_with(&format!("::{}", key_exact))
                    || et.ends_with(&format!("::{}", key_leaf))))
                || (!fn_lc.is_empty()
                    && ef == fn_lc
                    && (mod_lc.is_empty()
                        || em == mod_lc
                        || em == mod_leaf
                        || em.ends_with(&format!("::{}", mod_lc))
                        || em.ends_with(&format!("::{}", mod_leaf))))
                || (!mod_lc.is_empty()
                    && ef.is_empty()
                    && (em == mod_lc
                        || em == mod_leaf
                        || em.ends_with(&format!("::{}", mod_lc))
                        || ep == mod_lc
                        || ep == mod_leaf));
            if matched {
                hints.extend(entry.hints.iter().cloned());
            }
        }
        hints.sort();
        hints.dedup();
        hints
    }

    /// Reads hints primarily from lock-free SHM Apache Arrow IPC v2 (`kuzu_l2_w1_w10.arrow`).
    /// Returns `None` if the `.arrow` file is absent, empty, malformed, or contains 0 rows,
    /// enabling graceful fallback to `kuzu_l2_w1_w10_index.json`.
    pub fn lookup_arrow_only(
        &mut self,
        module: &str,
        function: &str,
    ) -> Option<KuzuHintLookupResult> {
        let effective_path = if self.arrow_path.is_file() {
            self.arrow_path.clone()
        } else if let Some(parent) = self.arrow_path.parent() {
            let lbug_sibling = parent.join("lbug_l2_w1_w10.arrow");
            if lbug_sibling.is_file() {
                lbug_sibling
            } else {
                self.arrow_path.clone()
            }
        } else {
            self.arrow_path.clone()
        };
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
        let cache_prefix = if is_lbug { "shm_arrow_lbug_cache" } else { "shm_arrow_cache" };
        let live_prefix = if is_lbug { "shm_arrow_lbug" } else { "shm_arrow" };
        if let Some((inserted_at, cached_hints)) = self.cache.get(&cache_key) {
            if now.duration_since(*inserted_at) < self.ttl {
                return Some(KuzuHintLookupResult {
                    hints: cached_hints.clone(),
                    outcome: KuzuReadOutcome::CachedL2,
                    source_detail: format!("{}:{}@{}", cache_prefix, effective_path.display(), digest),
                });
            }
        }
        let hints = Self::extract_hints_from_arrow(entries, &mod_lc, &fn_lc);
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

        let mut push_from_val = |val: &serde_json::Value| {
            if let Some(arr) = val.as_array() {
                for item in arr {
                    if let Some(s) = item.as_str() {
                        let t = s.trim();
                        if !t.is_empty() {
                            hints.push(t.to_string());
                        }
                    }
                }
            } else if let Some(obj) = val.as_object() {
                if let Some(arr) = obj.get("hints").and_then(|v| v.as_array()) {
                    for item in arr {
                        if let Some(s) = item.as_str() {
                            let t = s.trim();
                            if !t.is_empty() {
                                hints.push(t.to_string());
                            }
                        }
                    }
                }
                if let Some(arr) = obj.get("relations").and_then(|v| v.as_array()) {
                    for item in arr {
                        if let Some(s) = item.as_str() {
                            let t = s.trim();
                            if !t.is_empty() {
                                hints.push(format!("kuzu_rel:{}", t));
                            }
                        }
                    }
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
                let matched = (!fn_lc.is_empty() && ef == fn_lc && (mod_lc.is_empty() || em == mod_lc || em.ends_with(&format!("::{}", mod_lc))))
                    || (!mod_lc.is_empty() && ef.is_empty() && (em == mod_lc || em.ends_with(&format!("::{}", mod_lc))));
                if matched {
                    push_from_val(entry);
                }
            }
        }
        if let Some(root_map) = index.as_object() {
            for (k, v) in root_map {
                if matches!(k.as_str(), "by_target" | "by_module" | "entries" | "generated_at" | "schema_version" | "stats") {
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

    /// Returns `true` only when the index JSON contains at least one real projection table
    /// (`by_target`, `by_module`, or `entries`), rejecting stripped/empty-shell indexes (`F-A`).
    fn has_valid_projection_section(val: &serde_json::Value) -> bool {
        val.get("by_target").and_then(|v| v.as_object()).is_some()
            || val.get("by_module").and_then(|v| v.as_object()).is_some()
            || val.get("entries").and_then(|v| v.as_array()).is_some()
    }

    /// Enforces `corpus_sha256` coherence between sibling `kuzu_l2_summary.json` and
    /// `kuzu_l2_w1_w10_index.json` BEFORE returning any `FreshIndex` or `CachedL2` hit (`F-B`).
    fn check_summary_corpus_coherence(&self, index_val: &serde_json::Value) -> Result<(), String> {
        let Some(summary_path) = self.index_path.parent().map(|p| p.join("kuzu_l2_summary.json")) else {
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

    /// Reads hints purely from the lock-free SHM JSON index (zero subprocesses, zero locks).
    /// Returns `None` if the index file is absent, unreadable, stripped of projections (`F-A`),
    /// or inconsistent with `kuzu_l2_summary.json`'s `corpus_sha256` (`F-B`).
    pub fn lookup_index_only(
        &mut self,
        module: &str,
        function: &str,
    ) -> Option<KuzuHintLookupResult> {
        // Read every bounded index snapshot before a TTL hit. Metadata, including
        // nanosecond mtime and file length, can be preserved across an atomic
        // replacement; the digest binds the parsed JSON and target lookup instead.
        // Never reuse a previous complete generation when the new read is invalid.
        let raw = match std::fs::read(&self.index_path) {
            Ok(raw) if !raw.is_empty() => raw,
            _ => {
                self.parsed_index = None;
                self.cache.clear();
                return None;
            }
        };
        let digest = format!("{:x}", Sha256::digest(&raw));
        if self.parsed_index.as_ref().map(|(key, _)| key != &digest).unwrap_or(true) {
            self.cache.clear();
            self.parsed_index = serde_json::from_slice(&raw).ok().map(|parsed| (digest.clone(), parsed));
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
        // A truncated query page is not a complete hint set. Use the explicit
        // live-query fallback rather than letting the cache turn omissions into
        // a false no-hint answer. Old schemas lack this field, so reject them.
        if stats.get("query_pages_truncated").and_then(|v| v.as_array()).is_none() {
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
                    source_detail: format!("shm_index_cache:{}@{}", self.index_path.display(), digest),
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

    /// Inspects `self.index_path`, its sibling `movy_l0_l9_status.json`, and `kuzu_l2_summary.json`
    /// (never conflating `kuzu_l2_summary.json` with a complete W1..W10 index!) to produce an explicit
    /// fail-closed diagnostic reason whenever the full index is missing, empty, withdrawn, stripped of
    /// projections (`F-A`), truncated, incomplete, or mismatched on `corpus_sha256` (`F-B`).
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
            return Some(format!("kuzu_full_index_unreadable:{}", self.index_path.display()));
        };
        if raw.is_empty() {
            return Some(format!("kuzu_full_index_empty:{}", self.index_path.display()));
        }
        let Ok(val) = serde_json::from_slice::<serde_json::Value>(&raw) else {
            return Some(format!("kuzu_full_index_malformed_json:{}", self.index_path.display()));
        };
        if val.get("stats").and_then(|s| s.get("index_complete")).and_then(|v| v.as_bool()) != Some(true) {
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

    /// Strict fail-closed index-only lookup (`PKG-20A`/`PKG-22A`):
    /// NEVER returns an empty "OK" (`FreshIndex`/`CachedL2`) result when `kuzu_index_complete == false`,
    /// `kuzu_l2_w1_w10_index.json` is missing/empty/withdrawn/stripped of projections (`F-A`),
    /// or `corpus_sha256` disagrees with `kuzu_l2_summary.json` (`F-B`); explicitly emits `IndexUnavailableFailClosed`.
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

    /// Full lock-free-first lookup:
    /// 1. Primary SHM Arrow IPC v2 stream/file (`/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow`) + 120s TTL cache (`source=shm_arrow:...`).
    /// 2. Explicit `IndexUnavailableFailClosed` on withdrawn status (`WITHDRAWN_FAIL_CLOSED`), split-brain
    ///    missing/empty/malformed JSON index, stripped projections (`F-A`), or `corpus_sha256` mismatch (`F-B`).
    /// 3. Graceful fallback to SHM JSON index (`/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json`) ONLY when `.arrow` is absent/empty.
    /// 4. In-memory TTL cache for structural-only fallback results (`StructuralFallbackIncomplete`).
    /// 5. 30s lock-backoff circuit breaker -> explicit `LockedDegraded` (no silent heuristic mask).
    /// 6. Single batched live structural Cypher subprocess query (incomplete W results).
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
                    source_detail: "structural_subprocess_ttl_cache;w_predicates_incomplete".to_string(),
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
                    source_detail: format!("structural_live_cypher:{};w_predicates_incomplete", router.resolve_kuzu_l2_db_path().display()),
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

/// Serializes a string table into an Apache Arrow IPC v2 Stream (`pyarrow.ipc.new_stream`-compatible)
/// using pure Safe-Rust FlatBuffers encoding (primarily for integration/unit testing).
#[doc(hidden)]
pub fn encode_arrow_ipc_utf8_stream(columns: &[&str], rows: &[Vec<&str>]) -> Vec<u8> {
    fn pad4(v: &mut Vec<u8>) {
        while v.len() % 4 != 0 {
            v.push(0);
        }
    }
    fn pad8(v: &mut Vec<u8>) {
        while v.len() % 8 != 0 {
            v.push(0);
        }
    }
    fn patch_u32(v: &mut [u8], pos: usize, target: usize) {
        let rel = (target - pos) as u32;
        v[pos..pos + 4].copy_from_slice(&rel.to_le_bytes());
    }
    fn emit_message(header_type: u8, fb: Vec<u8>, body: &[u8], out: &mut Vec<u8>) {
        let mut msg = fb;
        pad8(&mut msg);
        out.extend_from_slice(&0xFFFF_FFFFu32.to_le_bytes());
        out.extend_from_slice(&(msg.len() as u32).to_le_bytes());
        out.extend_from_slice(&msg);
        if !body.is_empty() {
            out.extend_from_slice(body);
        }
        let _ = header_type;
    }

    let mut out = Vec::new();

    // 1. Schema message (header_type = 1) with forward uoffset_t pointers
    let mut sb = vec![0u8; 4]; // root offset slot
    let msg_vt = sb.len();
    sb.extend_from_slice(&12u16.to_le_bytes());
    sb.extend_from_slice(&20u16.to_le_bytes());
    sb.extend_from_slice(&0u16.to_le_bytes());
    sb.extend_from_slice(&4u16.to_le_bytes());
    sb.extend_from_slice(&8u16.to_le_bytes());
    sb.extend_from_slice(&12u16.to_le_bytes());
    let msg_tbl = sb.len();
    sb[0..4].copy_from_slice(&(msg_tbl as u32).to_le_bytes());
    sb.extend_from_slice(&((msg_tbl - msg_vt) as i32).to_le_bytes());
    sb.extend_from_slice(&[1u8, 0, 0, 0]);
    let ph_schema = sb.len();
    sb.extend_from_slice(&0u32.to_le_bytes());
    sb.extend_from_slice(&0i64.to_le_bytes());

    pad4(&mut sb);
    let schema_vt = sb.len();
    sb.extend_from_slice(&8u16.to_le_bytes());
    sb.extend_from_slice(&8u16.to_le_bytes());
    sb.extend_from_slice(&0u16.to_le_bytes());
    sb.extend_from_slice(&4u16.to_le_bytes());
    let schema_tbl = sb.len();
    patch_u32(&mut sb, ph_schema, schema_tbl);
    sb.extend_from_slice(&((schema_tbl - schema_vt) as i32).to_le_bytes());
    let ph_fields_vec = sb.len();
    sb.extend_from_slice(&0u32.to_le_bytes());

    pad4(&mut sb);
    let fields_vec = sb.len();
    patch_u32(&mut sb, ph_fields_vec, fields_vec);
    sb.extend_from_slice(&(columns.len() as u32).to_le_bytes());
    let field_slots_start = sb.len();
    sb.resize(field_slots_start + columns.len() * 4, 0);

    for (i, col_name) in columns.iter().enumerate() {
        pad4(&mut sb);
        let f_vt = sb.len();
        sb.extend_from_slice(&10u16.to_le_bytes());
        sb.extend_from_slice(&12u16.to_le_bytes());
        sb.extend_from_slice(&4u16.to_le_bytes());
        sb.extend_from_slice(&0u16.to_le_bytes());
        sb.extend_from_slice(&8u16.to_le_bytes());
        let f_tbl = sb.len();
        patch_u32(&mut sb, field_slots_start + i * 4, f_tbl);
        sb.extend_from_slice(&((f_tbl - f_vt) as i32).to_le_bytes());
        let ph_name = sb.len();
        sb.extend_from_slice(&0u32.to_le_bytes());
        sb.extend_from_slice(&[5u8, 0, 0, 0]); // Utf8 = 5
        pad4(&mut sb);
        let str_pos = sb.len();
        patch_u32(&mut sb, ph_name, str_pos);
        sb.extend_from_slice(&(col_name.len() as u32).to_le_bytes());
        sb.extend_from_slice(col_name.as_bytes());
        sb.push(0);
    }
    emit_message(1, sb, &[], &mut out);

    // 2. RecordBatch body + metadata (header_type = 3)
    let mut body = Vec::new();
    let mut buf_descriptors: Vec<(usize, usize)> = Vec::new();
    for col_idx in 0..columns.len() {
        buf_descriptors.push((body.len(), 0));
        let off_start = body.len();
        let mut cur_off: i32 = 0;
        body.extend_from_slice(&cur_off.to_le_bytes());
        let mut data_bytes = Vec::new();
        for row in rows {
            let s = row.get(col_idx).copied().unwrap_or("");
            data_bytes.extend_from_slice(s.as_bytes());
            cur_off += s.len() as i32;
            body.extend_from_slice(&cur_off.to_le_bytes());
        }
        buf_descriptors.push((off_start, body.len() - off_start));
        pad8(&mut body);
        let data_start = body.len();
        body.extend_from_slice(&data_bytes);
        buf_descriptors.push((data_start, body.len() - data_start));
        pad8(&mut body);
    }

    let mut rb = vec![0u8; 4];
    let m2_vt = rb.len();
    rb.extend_from_slice(&12u16.to_le_bytes());
    rb.extend_from_slice(&20u16.to_le_bytes());
    rb.extend_from_slice(&0u16.to_le_bytes());
    rb.extend_from_slice(&4u16.to_le_bytes());
    rb.extend_from_slice(&8u16.to_le_bytes());
    rb.extend_from_slice(&12u16.to_le_bytes());
    let m2_tbl = rb.len();
    rb[0..4].copy_from_slice(&(m2_tbl as u32).to_le_bytes());
    rb.extend_from_slice(&((m2_tbl - m2_vt) as i32).to_le_bytes());
    rb.extend_from_slice(&[3u8, 0, 0, 0]);
    let ph_rb = rb.len();
    rb.extend_from_slice(&0u32.to_le_bytes());
    rb.extend_from_slice(&(body.len() as i64).to_le_bytes());

    pad4(&mut rb);
    let rb_vt = rb.len();
    rb.extend_from_slice(&10u16.to_le_bytes());
    rb.extend_from_slice(&16u16.to_le_bytes());
    rb.extend_from_slice(&4u16.to_le_bytes());
    rb.extend_from_slice(&0u16.to_le_bytes());
    rb.extend_from_slice(&12u16.to_le_bytes());
    let rb_tbl = rb.len();
    patch_u32(&mut rb, ph_rb, rb_tbl);
    rb.extend_from_slice(&((rb_tbl - rb_vt) as i32).to_le_bytes());
    rb.extend_from_slice(&(rows.len() as i64).to_le_bytes());
    let ph_bufs_vec = rb.len();
    rb.extend_from_slice(&0u32.to_le_bytes());

    pad4(&mut rb);
    let bufs_vec = rb.len();
    patch_u32(&mut rb, ph_bufs_vec, bufs_vec);
    rb.extend_from_slice(&(buf_descriptors.len() as u32).to_le_bytes());
    for (boff, blen) in &buf_descriptors {
        rb.extend_from_slice(&(*boff as i64).to_le_bytes());
        rb.extend_from_slice(&(*blen as i64).to_le_bytes());
    }
    emit_message(3, rb, &body, &mut out);

    // EOS marker
    out.extend_from_slice(&0xFFFF_FFFFu32.to_le_bytes());
    out.extend_from_slice(&0u32.to_le_bytes());
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_kuzu_hint_cache_reads_arrow_ipc_stream_primary_before_json_fallback() {
        let tmp = std::env::temp_dir().join(format!(
            "shadow_kuzu_arrow_unit_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();

        let arrow_path = tmp.join("kuzu_l2_w1_w10.arrow");
        let json_path = tmp.join("kuzu_l2_w1_w10_index.json");
        let stream_bytes = encode_arrow_ipc_utf8_stream(
            &["target", "module", "protocol", "defect_class", "w_predicate"],
            &[
                vec![
                    "pool::flash_swap",
                    "cetus_clmm::pool",
                    "cetus",
                    "unchecked_sqrt_price",
                    "W1:reentrancy_or_flash_callback",
                ],
                vec![
                    "lending::borrow",
                    "navi_prime::lending",
                    "navi",
                    "stale_oracle_borrow",
                    "W4:oracle_staleness_guard",
                ],
            ],
        );
        std::fs::write(&arrow_path, &stream_bytes).unwrap();

        let router = crate::storage_router::StorageRouter::new(
            crate::storage_router::StorageRouterConfig {
                isolated_mode: true,
                ipc_dir: Some(tmp.clone()),
                ..Default::default()
            },
        );
        let mut cache = KuzuHintCache::new(json_path.clone()).with_arrow_path(arrow_path.clone());
        let first = cache.lookup_w1_w10_hints(&router, "pool", "flash_swap");
        assert_eq!(first.outcome, KuzuReadOutcome::FreshIndex);
        assert!(first.source_detail.starts_with("shm_arrow:"));
        assert!(first
            .hints
            .iter()
            .any(|h| h.contains("W1:reentrancy_or_flash_callback")));

        let second = cache.lookup_w1_w10_hints(&router, "pool", "flash_swap");
        assert_eq!(second.outcome, KuzuReadOutcome::CachedL2);
        assert!(second.source_detail.starts_with("shm_arrow_cache:"));

        // Graceful fallback to JSON only when .arrow is removed
        std::fs::remove_file(&arrow_path).unwrap();
        std::fs::write(
            &json_path,
            serde_json::json!({
                "by_target": {
                    "pool::flash_swap": ["W1:json_fallback_hint"]
                },
                "stats": {
                    "index_complete": true,
                    "query_pages_truncated": []
                }
            })
            .to_string(),
        )
        .unwrap();
        cache.clear_cache();
        let fallback = cache.lookup_w1_w10_hints(&router, "pool", "flash_swap");
        assert_eq!(fallback.outcome, KuzuReadOutcome::FreshIndex);
        assert!(fallback.source_detail.starts_with("shm_index:"));
        assert_eq!(fallback.hints, vec!["W1:json_fallback_hint".to_string()]);

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_kuzu_hint_cache_prefers_ladybug_arrow_when_present() {
        let tmp = std::env::temp_dir().join(format!(
            "shadow_lbug_arrow_unit_{}",
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();

        let lbug_arrow = tmp.join("lbug_l2_w1_w10.arrow");
        let kuzu_arrow = tmp.join("kuzu_l2_w1_w10.arrow");
        let json_path = tmp.join("kuzu_l2_w1_w10_index.json");
        let stream_lbug = encode_arrow_ipc_utf8_stream(
            &["target", "module", "protocol", "defect_class", "w_predicate"],
            &[vec![
                "pool::flash_swap",
                "cetus_clmm::pool",
                "cetus",
                "oracle_shared_write_path",
                "W4:reads_feed_writes_shared",
            ]],
        );
        let stream_kuzu = encode_arrow_ipc_utf8_stream(
            &["target", "module", "protocol", "defect_class", "w_predicate"],
            &[vec![
                "pool::flash_swap",
                "cetus_clmm::pool",
                "cetus",
                "legacy_kuzu",
                "W1:legacy_kuzu_hint",
            ]],
        );
        std::fs::write(&lbug_arrow, &stream_lbug).unwrap();
        std::fs::write(&kuzu_arrow, &stream_kuzu).unwrap();

        let mut cache = KuzuHintCache::new(json_path);
        let first = cache.lookup_arrow_only("pool", "flash_swap").unwrap();
        assert_eq!(first.outcome, KuzuReadOutcome::FreshIndex);
        assert!(first.source_detail.starts_with("shm_arrow_lbug:"));
        assert!(first.hints.iter().any(|h| h.contains("W4:reads_feed_writes_shared")));

        let second = cache.lookup_arrow_only("pool", "flash_swap").unwrap();
        assert_eq!(second.outcome, KuzuReadOutcome::CachedL2);
        assert!(second.source_detail.starts_with("shm_arrow_lbug_cache:"));

        let _ = std::fs::remove_dir_all(&tmp);
    }
}
