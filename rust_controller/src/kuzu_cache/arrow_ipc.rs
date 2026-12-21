//! Pure Safe-Rust Apache Arrow IPC v2 Stream + File parser/encoder
//! extracted from monolithic `kuzu_cache.rs` (PKG-139 Strangler-Fig).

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

#[derive(Debug, Clone)]
struct ArrowFieldSpec {
    name: String,
    type_type: u8,
}

#[derive(Debug, Clone)]
pub(crate) struct ArrowHintEntry {
    pub(crate) target_lc: String,
    pub(crate) module_lc: String,
    pub(crate) function_lc: String,
    pub(crate) protocol_lc: String,
    pub(crate) hints: Vec<String>,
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
/// `ARROW1\0\0` IPC file format) for `lbug_l2_w1_w10.arrow`, `kuzu_l2_w1_w10.arrow`, and
/// `dual_graph_projection_stream.arrow`.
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

pub(crate) fn build_arrow_hint_entries(table: &ArrowStringTable) -> Vec<ArrowHintEntry> {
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
    let mut sb = vec![0u8; 4];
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
        sb.extend_from_slice(&[5u8, 0, 0, 0]);
        pad4(&mut sb);
        let str_pos = sb.len();
        patch_u32(&mut sb, ph_name, str_pos);
        sb.extend_from_slice(&(col_name.len() as u32).to_le_bytes());
        sb.extend_from_slice(col_name.as_bytes());
        sb.push(0);
    }
    emit_message(1, sb, &[], &mut out);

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

    out.extend_from_slice(&0xFFFF_FFFFu32.to_le_bytes());
    out.extend_from_slice(&0u32.to_le_bytes());
    out
}

pub(super) fn extract_hints_from_arrow(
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
