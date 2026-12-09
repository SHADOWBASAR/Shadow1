# STAGE-17: Witness Toolchain Manifest — MoveScanner & Skry (`PKG-74` / `c-witness-bins`)

> [!NOTE]
> **Status:** `READ/PLAN ONLY` — Binaries are pinned in manifest; no binaries were downloaded, installed, or executed. No VM or SSH state was modified. Real installation is an owner-approved later step.

---

## 1. Toolchain Manifest Table

| Field | MoveScanner (`move-scanner`) | Skry Datalog Analyzer (`skry`) |
| :--- | :--- | :--- |
| **Tool ID** | `movescanner` | `skry` |
| **Tool Name** | MoveScanner 12 Security Templates (`CAP-01..TIME-12`) | Skry Hybrid Datalog CPG Fact Analyzer |
| **Upstream Repo / Specification URL** | [https://arxiv.org/abs/2508.17964](https://arxiv.org/abs/2508.17964)<br>Precursor: [https://github.com/mirjoker/NewMoveScan](https://github.com/mirjoker/NewMoveScan) | [https://github.com/nowarp/skry](https://github.com/nowarp/skry)<br>Docs: [https://nowarp.io/blog/skry/](https://nowarp.io/blog/skry/) |
| **Pinned Tag / Commit** | **unresolved** – paper only (`arXiv:2508.17964`); candidate precursor `NewMoveScan` `v1.0.0 = 4e40b4976134b0633beb88a1105a7ff8c59b19dd` (verified `git ls-remote` 2026-12-06), equivalence to the 12-template MoveScanner **not proven** | `382f9cf226c036fa617aca98be579e334b8dcff2` (= `master` HEAD, verified `git ls-remote` 2026-12-06) |
| **License** | **NONE** (GitHub API `license=null`) → blocks installation until owner clarifies | Apache-2.0 (verified GitHub API 2026-12-06) |
| **SHA256** | `TBD-verify-on-download` | `TBD-verify-on-download` |
| **Install Target (Azure VM `40.90.237.97`)** | `/opt/shadow/tools/bin/move-scanner`<br>`/opt/shadow/tools/movescanner/run_fast_movescanner.py`<br>(symlinked to `/usr/local/bin/move-scanner`) | `/opt/shadow/tools/skry`<br>`/opt/shadow/tools/bin/skry`<br>(symlinked to `/usr/local/bin/skry`) |
| **Install Target (Jetson Orin `192.168.178.36`)** | `/opt/shadow/tools/bin/move-scanner`<br>`/opt/shadow/tools/movescanner/run_fast_movescanner.py` | `/opt/shadow/tools/skry`<br>`/opt/shadow/tools/bin/skry` |
| **Status** | `unresolved_license_blocked` | `pinned_not_installed` |
| **E2 Witness Family Role** | Independent Static Structural Hint / Heuristic AST Template family (`ToolArm::MoveScanner`) | Independent Static Datalog / Capability-Graph / Taint Relation family (`ToolArm::SkryDatalog`) |

---

## 2. Invocation Sites in `rust_controller/src`

### 2.1 MoveScanner Invocation Sites
- **Primary Execution Function:** `rust_controller/src/vm_execution_bridge.rs:6714-6835` (`run_movescanner_cli`)
  - **Binary Resolution Order (`lines 6723-6750`):**
    1. `dynamic_bin = Self::join_shadow_root(&Self::resolve_shadow_bin_root(), "move-scanner")` (env `SHADOW_BIN_DIR`)
    2. `resolved_bin = storage_router::resolve_bin_dir().join("move-scanner")`
    3. `/usr/local/bin/move-scanner`
    4. Fallback in PATH via `move-scanner --help`
    5. Python Script Fallback: `run_fast_movescanner.py` under `SHADOW_DATA_ROOT` / parent
    6. System command fallback: `move-scanner`
  - **Arguments (`lines 6754-6812`):**
    `--scan --package <package_dir> --templates <template_id or "CAP-01..TIME-12">`
  - **Environment Variables:** Inherits process env, uses `resolve_sqlite_python_bin()` if script invoked.
  - **Timeout:** 60s (`line 6814`). On timeout: `exit_code: 124`, `stderr: "Timeout: move-scanner exceeded 60s"`.
  - **Caller Invocations:**
    - `rust_controller/src/main.rs:3577` (under `ToolArm::MoveScanner | ToolArm::SuiEdssSensor`)
    - `rust_controller/src/main.rs:3825` (co-verifier fallback when SMT theorem contains ungrounded free variables)
    - `rust_controller/src/main.rs:4434` (corroboration check for dynamic/formal verification arms)
    - `rust_controller/src/main.rs:6364` (static warning collector in verification context)
    - `rust_controller/src/search_space_4d.rs:1023` (4D search space candidate evaluation)
  - **Unavailability Masking & Reward:**
    - Missing binary / spawn error (`vm_execution_bridge.rs:6821-6826`): returns `exit_code: 127`, `stderr: "ToolUnavailable: move-scanner could not run: <error>"`.
    - `main.rs:3587-3592`: maps exit 127 to `execution_status = "ToolUnavailable"`, `exec_status_enum = ExecutionStatus::Unsupported`.
    - `bandit_policy.rs:651-675`: `is_technical_error` evaluates to `true` on `exit_code == 127 || exit_code == 124 || execution_status != "Completed"`.
    - Returns `BanditOutcomeDecision { outcome_class: BanditOutcomeClass::TechnicalErrorOrTimeout, reward: 0.0, should_record_pull: false, counts_as_witness: false }`. Reward is strictly `0.0` and no pull is recorded.
    - Heuristic findings (`main.rs:3581-3585`): exit 0 pattern matches are flagged as `static_structural_hint = true` only (`[MoveScannerStructuralHint]`, non-witness).

### 2.2 Skry Invocation Sites
- **Primary Execution Function:** `rust_controller/src/vm_execution_bridge.rs:6840-7040` (`run_skry_datalog_cpg`)
  - **Binary & Source Root Resolution (`lines 5905-5950`, `6893-6900`):**
    - Native wrapper binary: `resolve_skry_binary()` checks `SHADOW_SKRY_BIN` env var -> `SHADOW_BIN_DIR/skry` -> `/usr/local/bin/skry` -> `/opt/shadow/bin/skry` -> `/srv/shadow/prod/bin/skry` -> PATH (`skry`, `skry.exe`).
    - Source root fallback: `resolve_skry_src_root()` checks `SHADOW_SKRY_SRC` env var -> `SHADOW_UPSTREAM_ROOT/skry` -> `/srv/shadow/ref/upstream_frameworks/skry` -> `/srv/shadow/prod/upstream_frameworks/skry` -> `/opt/shadow/upstream_frameworks/skry` -> `/opt/shadow/current/external_frameworks/skry` -> `/mnt/disks/shadow-data/upstream_frameworks/skry` -> `/opt/skry` (inspecting `src/main.py`).
  - **Arguments (`lines 6905-6945`):**
    - Via wrapper binary:
      `analyze <abs_target> -o json -O <run_dir> --skip-tests --dump-facts <facts_dir> --dump-cap-graph <cap_dir> [--rule <edge_filter>]`
      (Retry fallback if dump-facts rejected: `analyze <abs_target> -o json`)
    - Via Python source root:
      `<py_bin> <skry_root>/src/main.py -r <rules_dir> --skip-tests --dump-facts <facts_dir> --dump-cap-graph <cap_dir> -o json -O <run_dir> <abs_target>`
  - **Environment Variables (`lines 6959-6962`):**
    `SKRY_NO_LLM=1`, `SKRY_SKIP_LLM=1`, removes `SKRY_LLM_MODE`, sets `PYTHONPATH=<skry_root>/src`.
  - **Output Isolation:** Isolated directory in `/dev/shm/shadow_skry_<pid>_<seq>_<ts>` (`lines 7044-7078`).
  - **Timeout:** 45s (`line 6965`). On timeout: `exit_code: 124`, `stderr: "Timeout parsing ... with skry"`.
  - **Caller Invocations:**
    - `rust_controller/src/main.rs:3603` (under `ToolArm::SkryDatalog | ToolArm::SkryTreeSitter`)
    - `rust_controller/src/search_space_4d.rs:1059` (4D search space candidate evaluation)
  - **Unavailability Masking & Reward:**
    - Missing binary and source root (`vm_execution_bridge.rs:6948-6956`): returns `exit_code: 127`, `stderr: "ToolUnavailable: skry binary/source not found ..."`.
    - Spawn failure (`line 7023`): returns `exit_code: 127`, `stderr: "ToolUnavailable: skry datalog could not run: <e>"`.
    - Native exit 1 handling (F-53 / `bandit_policy.rs:645-650`, `vm_execution_bridge.rs:7162-7240`): Native Skry exits with code 1 when reporting rule violations. If facts are generated and rule hits detected, exit 1 is classified as `Completed + StructuralHintOnly`.
    - When missing (exit 127 / 124 / crash): `bandit_policy.rs:651-675` evaluates `is_technical_error = true`, returning `reward: 0.0`, `should_record_pull: false`, `counts_as_witness: false`.

---

## 3. Role in E2 Orthogonal Witness Gating

Per Project SHADOW architecture (`F-27`/`F-28`, `E1/E2/E3`, and `Rule 9` in `result_schema.rs:227, 432`):
- **E1:** Candidate hypothesis from heuristic / single detector.
- **E2:** Requires $\ge 2$ independent, orthogonal witness families + coupled patched-negative control (`ZERO_LOSS_PASS`).
- **Orthogonal Witness Families:**
  1. `FormalSmtFamily`: `Z3_cvc5_SMT` / `Sui_Move_Prover` (QF_BV256 SMT-LIB2 / Boogie).
  2. `DynamicFuzzFamily`: `Movy_Fuzzer` / `Movy_Concolic` (native Move-VM replay & concolic execution).
  3. `StaticDatalogFamily`: `Skry_Datalog_CPG` (cross-module capability graph & Datalog relations).
  4. `StaticTemplateFamily`: `MoveScanner_Templates` (12 canonical AST vulnerability templates `CAP-01..TIME-12`).
  5. `SemanticGraphFamily`: `Knowdit_Semantics` (Sui Move CPG knowledge graph facts).
- **Rule 9 Enforcement:** `Belobog` never counts as a witness under any circumstances (`counts_as_witness: false`).

---

## 4. Proposed Install Commands for Later Owner Approval (NOT EXECUTED)

The following commands are proposed for execution during a scheduled maintenance window after owner approval.

### 4.1 Skry Installation (Azure VM / Jetson)
```bash
# 1. Clone pinned upstream repository (requires git & python3-venv)
export SHADOW_TOOLS_DIR=/opt/shadow/tools
sudo mkdir -p "$SHADOW_TOOLS_DIR/skry" "$SHADOW_TOOLS_DIR/bin"
sudo chown -R $(id -u):$(id -g) "$SHADOW_TOOLS_DIR"

git clone https://github.com/nowarp/skry "$SHADOW_TOOLS_DIR/skry"
cd "$SHADOW_TOOLS_DIR/skry"
git checkout 382f9cf226c036fa617aca98be579e334b8dcff2

# 2. Set up isolated virtual environment
python3 -m venv "$SHADOW_TOOLS_DIR/skry/.venv"
"$SHADOW_TOOLS_DIR/skry/.venv/bin/pip" install --upgrade pip
"$SHADOW_TOOLS_DIR/skry/.venv/bin/pip" install -r requirements.txt

# 3. Create deterministic offline CLI wrapper (suppresses LLM, binds rules dir)
cat << 'EOF' | sudo tee /opt/shadow/tools/bin/skry > /dev/null
#!/usr/bin/env bash
export SKRY_NO_LLM=1
export SKRY_SKIP_LLM=1
unset SKRY_LLM_MODE
SKRY_ROOT="/opt/shadow/tools/skry"
export PYTHONPATH="$SKRY_ROOT/src:${PYTHONPATH:-}"
exec "$SKRY_ROOT/.venv/bin/python3" "$SKRY_ROOT/src/main.py" -r "$SKRY_ROOT/rules" "$@"
EOF

sudo chmod 0755 /opt/shadow/tools/bin/skry
sudo ln -sf /opt/shadow/tools/bin/skry /usr/local/bin/skry

# 4. Verify offline help probe
skry --help
```

### 4.2 MoveScanner Installation (Azure VM / Jetson)
```bash
# 1. Prepare MoveScanner destination
export SHADOW_TOOLS_DIR=/opt/shadow/tools
sudo mkdir -p "$SHADOW_TOOLS_DIR/movescanner" "$SHADOW_TOOLS_DIR/bin"

# 2. Stage canonical CAP-01..TIME-12 scanner script (from verified VM artifacts)
# Destination: /opt/shadow/tools/movescanner/run_fast_movescanner.py

# 3. Create CLI wrapper
cat << 'EOF' | sudo tee /opt/shadow/tools/bin/move-scanner > /dev/null
#!/usr/bin/env bash
PYTHON_BIN="/opt/shadow/current/.venv/bin/python3"
if [ ! -x "$PYTHON_BIN" ]; then
    PYTHON_BIN="$(which python3)"
fi
exec "$PYTHON_BIN" /opt/shadow/tools/movescanner/run_fast_movescanner.py "$@"
EOF

sudo chmod 0755 /opt/shadow/tools/bin/move-scanner
sudo ln -sf /opt/shadow/tools/bin/move-scanner /usr/local/bin/move-scanner

# 4. Verify offline help probe
move-scanner --help
```
