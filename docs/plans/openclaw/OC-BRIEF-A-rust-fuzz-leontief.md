# OpenClaw Brief A — Rust: fuzz.rs + mission_filter SBF-Fallback + doc_key-Normierung
**Modell:** `shadow-foundry/model-router` (kein Gemini in OpenClaw!)  
**Workspace:** `C:/Users/User/Desktop/Shadow1` (Git-Branch: `feat/movy-01-06-integration`, HEAD: `9453a422`)  
**Claim (exklusiv, kein anderer Writer):**
- `external_frameworks/movy/crates/movy/src/sui/fuzz.rs`
- `rust_controller/src/mission_filter.rs`

---

## 🔴 FESTE REGELN — NIEMALS VERLETZEN

1. **Keine neuen Rust-Crates** hinzufügen (kein `Cargo.toml`-Edit, kein `[dependencies]`)
2. **`bound_local_crates_count() == 28` und `pub mod monitor;` niemals brechen**
3. **0 DB-Resets**: `kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, ArcadeDB, `asi_arch_memory.db` niemals löschen/reset
4. **Kein `swarm(action="kill")`**
5. **Keine Änderungen an**: `main.rs`, `storage_router.rs`, `monitor.rs`, `search_planner.rs`, `Cargo.toml`
6. **Nach jedem Edit**: `cargo check --manifest-path rust_controller/Cargo.toml --tests --locked` und `cargo check --manifest-path external_frameworks/movy/Cargo.toml --locked` lokal verifizieren (oder Fehler dokumentieren wenn Linux-only)
7. **Kein autonomes Leontief-Prior-Update**: Die Funktion `load_leontief_atlas_priors` darf KEINE Prior-Werte selbst schreiben/ändern — nur lesen!
8. **SonarQube-Regeln einhalten**: `0o640` (nicht `0o644`), `np.isclose()` statt `== 0.0`, keine path-traversal, kein XSS

---

## Fix A1 — `external_frameworks/movy/crates/movy/src/sui/fuzz.rs` L327

**Problem:** Linux-Build FAILED: `error[E0425]: cannot find function 'may_save_json_value' in this scope` (Zeile 327)

**Root Cause:** `may_save_json_value` ist in `external_frameworks/movy/crates/movy/src/sui/utils.rs:36` definiert aber kein `use crate::sui::utils::may_save_json_value;` in `fuzz.rs`.

**Fix (minimal, 1 Zeile):**
Füge nach dem letzten `use serde::{...};`-Statement in der Import-Sektion (Zeile ~18) folgendes ein:
```rust
use crate::sui::utils::{may_save_bytes, may_save_json_value};
```

**Prüfen:** `Select-String -Path "external_frameworks/movy/crates/movy/src/sui/fuzz.rs" -Pattern "use.*may_save"` → muss 1 Treffer liefern.

---

## Fix A2 — `rust_controller/src/mission_filter.rs` SBF-Fallback aus SHADOW_DATA_ROOT

**Problem:** Auf Azure VM löscht der Controller beim Start `/dev/shm/shadow_ipc/leontief_atlas_priors.*` bevor der Leontief-Sync die Datei zurückschreibt. Ergebnis: `load_leontief_atlas_priors` findet keine SBF-Datei → `atlas_eff_prior` bleibt auf `0.1000`.

**Fix in `load_leontief_atlas_priors_with_generation` (nach Zeile 1277, VOR dem abschließenden `Vec::new()`):**

Ergänze einen dritten Fallback-Pfad aus `SHADOW_DATA_ROOT/memory/leontief_atlas_priors.sbf` und `SHADOW_DATA_ROOT/memory/leontief_atlas_priors.arrow`:

```rust
    // 3. Persistent Fallback: SHADOW_DATA_ROOT/memory/ (survives controller restart SHM wipe)
    let data_root = std::env::var("SHADOW_DATA_ROOT")
        .unwrap_or_else(|_| "/opt/shadow/current".to_string());
    let fallback_sbf = std::path::Path::new(&data_root).join("memory").join("leontief_atlas_priors.sbf");
    let fallback_arrow = std::path::Path::new(&data_root).join("memory").join("leontief_atlas_priors.arrow");
    if fallback_sbf.is_file() {
        // Re-use same SBF parse path (copy-free, logging only)
        eprintln!("[Atlas Prior] SHM missing, using SHADOW_DATA_ROOT fallback: {}", fallback_sbf.display());
        return load_leontief_atlas_priors_with_generation(&std::path::Path::new(&data_root).join("memory"), expected_checkpoint_seq, expected_snapshot_sha);
    } else if fallback_arrow.is_file() {
        eprintln!("[Atlas Prior] SHM missing, using SHADOW_DATA_ROOT arrow fallback: {}", fallback_arrow.display());
        return load_leontief_atlas_priors_with_generation(&std::path::Path::new(&data_root).join("memory"), expected_checkpoint_seq, expected_snapshot_sha);
    }
    Vec::new()
```

> ⚠️ **WICHTIG**: Die Funktion darf NIEMALS Prior-Werte schreiben — nur lesen! Kein `std::fs::write`, kein `create_dir_all` innerhalb dieses Fallbacks.

---

## Fix A3 — `rust_controller/src/mission_filter.rs` doc_key-Normierung

**Problem:** Der SBF-Record enthält `doc_package_key = "deepbook-v3"`, aber der Controller ruft `evaluate_atlas_leontief_mission_prior(..., "DeepBook_v3", ...)` auf → kein Treffer → `csr_boost=0.0`, `atlas_eff_prior=0.1`.

**Wo:** In `mission_filter.rs` gibt es die Funktion `canonical_protocol_token(raw: &str)` (Zeile 272). Diese normiert bereits zu `"deepbook"` — aber der `doc_package_key`-Vergleich im Prior-Record-Matching verwendet einen anderen Pfad.

**Fix:** Füge eine neue öffentliche Hilfsfunktion `normalize_leontief_doc_key` hinzu (nach `canonical_protocol_token`):

```rust
/// Normalizes a raw doc_package_key (e.g. "DeepBook_v3", "deepbook-v3", "DEEPBOOK V3")
/// to a canonical lowercase-hyphen form for SBF prior lookup matching.
pub fn normalize_leontief_doc_key(raw: &str) -> String {
    raw.trim()
        .to_ascii_lowercase()
        .replace('_', "-")
        .replace(' ', "-")
}
```

Dann ändere in `load_leontief_atlas_priors_with_generation` den Filter `passes_guards` so:
```rust
// AFTER: existing passes_guards closure  — ADD doc_key normalization to any downstream call site
// that compares p.doc_package_key against an external string: use normalize_leontief_doc_key on BOTH sides.
```

> ⚠️ **NICHT** in `main.rs` eingreifen! Nur `mission_filter.rs` editieren.  
> Die Aufruf-Site in `main.rs:1566` (`atlas_prior_cfg.doc_package_key`) wird in Brief B adressiert falls nötig — NICHT in diesem Brief.

---

## Verifikation (beide Dateien)

```powershell
cd C:\Users\User\Desktop\Shadow1
# 1. fuzz.rs import vorhanden?
Select-String -Path "external_frameworks/movy/crates/movy/src/sui/fuzz.rs" -Pattern "use.*may_save_json_value"
# 2. Fallback in mission_filter vorhanden?
Select-String -Path "rust_controller/src/mission_filter.rs" -Pattern "SHADOW_DATA_ROOT.*fallback|fallback_sbf"
# 3. normalize_leontief_doc_key vorhanden?
Select-String -Path "rust_controller/src/mission_filter.rs" -Pattern "fn normalize_leontief_doc_key"
# 4. cargo check Rust-Controller (Windows lokal)
cargo check --manifest-path rust_controller/Cargo.toml --tests --locked 2>&1 | Select-Object -Last 10
# 5. cargo check Movy (Fehler dokumentieren falls Linux-only)
cargo check --manifest-path external_frameworks/movy/Cargo.toml --locked 2>&1 | Select-Object -Last 10
```

---

## Abschluss-Bericht

Poste exakt:
```
@coordinator [OC-A done]
fix-A1: fuzz.rs L18 use-import ergänzt → cargo check movy: [OK/WARN Linux-only]
fix-A2: mission_filter.rs L1277 SHADOW_DATA_ROOT-Fallback ergänzt
fix-A3: mission_filter.rs normalize_leontief_doc_key hinzugefügt
cargo check rust_controller: [OK/ERR + letzte 5 Zeilen]
Geänderte Dateien: fuzz.rs, mission_filter.rs — 0 andere Dateien angefasst
```
