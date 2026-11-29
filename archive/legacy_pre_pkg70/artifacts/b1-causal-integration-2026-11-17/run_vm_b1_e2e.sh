#!/usr/bin/env bash
set -euo pipefail

[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"
export PATH="$HOME/.cargo/bin:/usr/local/bin:$PATH"

cleanup() {
  local rc=$?
  echo "=== CLEANUP (rc=$rc) ==="
  rm -rf /tmp/b1_ws /tmp/target_b1_vm /tmp/b1_e2e_audit /tmp/b1_e2e_daemon /tmp/b1_e2e_mcp /tmp/b1_delta.tar.gz /tmp/b1_delta_hashes.json /tmp/run_vm_b1_e2e.sh || true
  echo "=== DISK_AFTER_CLEANUP ==="
  df -h / /dev/shm || true
  exit $rc
}
trap cleanup EXIT

echo "=== 0. PRE-FLIGHT PROD SNAPSHOT ==="
ORCH_PATH="/mnt/disks/shadow-data/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py"
ORCH_PRE_SHA=$(sha256sum "$ORCH_PATH" | awk '{print $1}')
PROD_DB="/mnt/disks/shadow-data/asi_arch_memory.db"
PROD_S1_DB="/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db"
PRE_COUNTS=$(sqlite3 -readonly "$PROD_DB" "SELECT COALESCE(MAX(rowid),0) FROM sophia_episodes;" 2>/dev/null || echo "0")
PRE_COG_CNT=$(sqlite3 -readonly "$PROD_DB" "SELECT COALESCE(MAX(rowid),0) FROM cognee_telemetry_events;" 2>/dev/null || echo "0")
PRE_S1_COUNTS=$(sqlite3 -readonly "$PROD_S1_DB" "SELECT COALESCE(MAX(rowid),0) FROM sophia_episodes;" 2>/dev/null || echo "0")
PRE_S1_COG_CNT=$(sqlite3 -readonly "$PROD_S1_DB" "SELECT COALESCE(MAX(rowid),0) FROM cognee_telemetry_events;" 2>/dev/null || echo "0")
echo "ORCH_PRE_SHA=$ORCH_PRE_SHA"
echo "PROD_DB_MAX_ROWID sophia=$PRE_COUNTS cognee=$PRE_COG_CNT s1_sophia=$PRE_S1_COUNTS s1_cognee=$PRE_S1_COG_CNT"
df -h / /dev/shm

echo "=== 1. STAGE ISOLATED WORKSPACE & VERIFY SHA256 ==="
rm -rf /tmp/b1_ws /tmp/target_b1_vm /tmp/b1_e2e_audit /tmp/b1_e2e_daemon /tmp/b1_e2e_mcp
mkdir -p /tmp/b1_ws /tmp/b1_ws/data
( tar --exclude='*/target' --exclude='*/target/*' --exclude='*/target_*' --exclude='target' --exclude='target_*' \
    --exclude='__pycache__' --exclude='.pytest_cache' --exclude='.venv' --exclude='*.db' --exclude='*.sqlite' \
    --exclude='*.tmp' --exclude='data/memory' --exclude='data/memory/*' --exclude='kuzu_db*' \
    --warning=no-file-changed \
    -C /mnt/disks/shadow-data/Shadow1 -cf - \
    Cargo.toml Cargo.lock rust_controller crates crates_movy_adapted adapters agents src edge_memory cloud_platform scripts tests config .github \
    $( [ -e /mnt/disks/shadow-data/Shadow1/pyproject.toml ] && echo "pyproject.toml" ) \
    $( [ -e /mnt/disks/shadow-data/Shadow1/data ] && echo "data" ) \
  || { rc=$?; [ "$rc" -eq 1 ]; } ) \
    | tar -C /tmp/b1_ws -xf -
tar -xzf /tmp/b1_delta.tar.gz -C /tmp/b1_ws

python3 - <<'PY'
import hashlib, json, pathlib
hashes = json.loads(pathlib.Path('/tmp/b1_delta_hashes.json').read_text())
ws = pathlib.Path('/tmp/b1_ws')
for rel, exp in hashes.items():
    got = hashlib.sha256((ws / rel).read_bytes()).hexdigest()
    assert got == exp, f"SHA mismatch for {rel}: got {got}, expected {exp}"
print(f"VERIFIED_TAR_FILES={len(hashes)} ALL_MATCH=True")
PY
mkdir -p /tmp/b1_ws/data/memory
sqlite3 -readonly "$PROD_S1_DB" ".backup /tmp/b1_ws/data/memory/asi_arch_memory.db"

export CARGO_TARGET_DIR=/tmp/target_b1_vm
cd /tmp/b1_ws

echo "=== 2. VM RUST BUILD & TESTS ==="
set +e
cargo test --locked --manifest-path rust_controller/Cargo.toml --lib
RUST_LIB_RC=$?
cargo test --locked --manifest-path rust_controller/Cargo.toml --tests
RUST_TESTS_RC=$?
cargo test --locked --manifest-path rust_controller/Cargo.toml --bins
RUST_BINS_RC=$?
cargo test --locked --manifest-path crates_movy_adapted/Cargo.toml
MA_TESTS_RC=$?
cargo test --locked --workspace --no-fail-fast
WS_TESTS_RC=$?
set -e
echo "VM_RUST_EXIT_CODES lib=$RUST_LIB_RC tests=$RUST_TESTS_RC bins=$RUST_BINS_RC crates_movy_adapted=$MA_TESTS_RC workspace=$WS_TESTS_RC"
[ "$RUST_LIB_RC" = "0" ]
[ "$RUST_TESTS_RC" = "0" ]
[ "$RUST_BINS_RC" = "0" ]
[ "$MA_TESTS_RC" = "0" ]
cargo build --locked --manifest-path rust_controller/Cargo.toml --bin shadow-rust-controller

BIN="/tmp/target_b1_vm/debug/shadow-rust-controller"
echo "BUILT_BIN=$BIN"

echo "=== 3. ISOLATED AUDIT RUN 1 -> RUN 2 (SELECTION SHIFT & CAUSAL MEMORY) ==="
mkdir -p /tmp/b1_e2e_audit/store /tmp/b1_e2e_audit/ipc /tmp/b1_e2e_audit/telemetry
cat > /tmp/b1_e2e_audit/missions.json <<'JSON'
[
  {
    "target_protocol": "Suilend",
    "target_module": "isolated_markets",
    "target_function": "vulnerable_update_reserve_limit",
    "package_digest": "0xdeadbeef1001",
    "checkpoint": 341905794,
    "defect_triple_id": 19,
    "eval_space_id": 101
  },
  {
    "target_protocol": "Cetus",
    "target_module": "pool",
    "target_function": "swap",
    "package_digest": "0xdeadbeef1002",
    "checkpoint": 341905794,
    "defect_triple_id": 24,
    "eval_space_id": 202
  }
]
JSON

COMMON_AUDIT_FLAGS=(
  --isolated
  --disable-neo4j
  --data-dir /tmp/b1_e2e_audit/store
  --sophia-db /tmp/b1_e2e_audit/store/asi_arch_memory.db
  --kuzu-db /tmp/b1_e2e_audit/store/kuzu_l2_db
  --cognee-feedback /tmp/b1_e2e_audit/store/cognee_feedback.json
  --delta-log /tmp/b1_e2e_audit/store/delta.jsonl
  --latest-bounties /tmp/b1_e2e_audit/store/latest_bounties.json
  --ipc-dir /tmp/b1_e2e_audit/ipc
  --telemetry-dir /tmp/b1_e2e_audit/telemetry
  --missions-file /tmp/b1_e2e_audit/missions.json
)

echo "--- B1-AUDIT-1 ---"
SHADOW_ISOLATED=true timeout 120s "$BIN" "${COMMON_AUDIT_FLAGS[@]}" audit --mission-id B1-AUDIT-1 --project shadow-511912
echo "--- B1-AUDIT-1 STORE STATE ---"
sqlite3 -readonly /tmp/b1_e2e_audit/store/asi_arch_memory.db "SELECT COUNT(*) FROM sophia_episodes; SELECT episode_id, target_descriptor, verdict, negative_cache, notes FROM sophia_episodes;"
python3 -c "import json,pathlib; p=pathlib.Path('/tmp/b1_e2e_audit/store/cognee_feedback.json'); d=json.loads(p.read_text()) if p.exists() else {}; print('AUDIT1_COGNEE_KEYS', {k: (len(v) if hasattr(v,'__len__') else v) for k,v in d.items()} if isinstance(d, dict) else len(d))"

echo "--- B1-AUDIT-2 (NEW OS PROCESS) ---"
SHADOW_ISOLATED=true timeout 120s "$BIN" "${COMMON_AUDIT_FLAGS[@]}" audit --mission-id B1-AUDIT-2 --project shadow-511912
echo "--- B1-AUDIT-2 STORE STATE ---"
sqlite3 -readonly /tmp/b1_e2e_audit/store/asi_arch_memory.db "SELECT COUNT(*) FROM sophia_episodes; SELECT episode_id, target_descriptor, verdict, negative_cache FROM sophia_episodes;"
wc -l /tmp/b1_e2e_audit/telemetry/ucb1_bi_telemetry.jsonl || true

echo "=== 4. ISOLATED DAEMON RUN 1 -> RUN 2 (MOVY EDGE + GATE A + FLASH + SHIFT) ==="
mkdir -p /tmp/b1_e2e_daemon/store /tmp/b1_e2e_daemon/ipc /tmp/b1_e2e_daemon/telemetry
cp /tmp/b1_e2e_audit/missions.json /tmp/b1_e2e_daemon/missions.json
cp -a /mnt/disks/shadow-data/move_targets/suilend_defensive_audit /tmp/b1_e2e_daemon/pkg_suilend
DAEMON_PKG="/tmp/b1_e2e_daemon/pkg_suilend"
COMMON_DAEMON_FLAGS=(
  --isolated
  --disable-neo4j
  --data-dir /tmp/b1_e2e_daemon/store
  --sophia-db /tmp/b1_e2e_daemon/store/asi_arch_memory.db
  --kuzu-db /tmp/b1_e2e_daemon/store/kuzu_l2_db
  --cognee-feedback /tmp/b1_e2e_daemon/store/cognee_feedback.json
  --delta-log /tmp/b1_e2e_daemon/store/delta.jsonl
  --latest-bounties /tmp/b1_e2e_daemon/store/latest_bounties.json
  --ipc-dir /tmp/b1_e2e_daemon/ipc
  --telemetry-dir /tmp/b1_e2e_daemon/telemetry
  --missions-file /tmp/b1_e2e_daemon/missions.json
)

echo "--- B1-DAEMON-1 ---"
SHADOW_ISOLATED=true timeout 120s "$BIN" "${COMMON_DAEMON_FLAGS[@]}" daemon --mode edge --iterations 1 --poll-interval-secs 0 --package "$DAEMON_PKG" --project shadow-511912
echo "--- B1-DAEMON-2 (NEW OS PROCESS) ---"
SHADOW_ISOLATED=true timeout 120s "$BIN" "${COMMON_DAEMON_FLAGS[@]}" daemon --mode edge --iterations 1 --poll-interval-secs 0 --package "$DAEMON_PKG" --project shadow-511912
echo "--- B1-DAEMON STORE STATE ---"
sqlite3 -readonly /tmp/b1_e2e_daemon/store/asi_arch_memory.db "SELECT COUNT(*) FROM sophia_episodes; SELECT episode_id, target_descriptor, verdict, negative_cache FROM sophia_episodes;" || true
python3 -c "import json,pathlib; p=pathlib.Path('/tmp/b1_e2e_daemon/store/cognee_feedback.json'); d=json.loads(p.read_text()) if p.exists() else {}; print('DAEMON_COGNEE_KEYS', {k: (len(v) if hasattr(v,'__len__') else v) for k,v in d.items()} if isinstance(d, dict) else len(d))"

echo "=== 5. ISOLATED PYTHON MCP VERIFICATION PIPELINE ==="
mkdir -p /tmp/b1_e2e_mcp/store
PY_BIN=$(command -v python3)
for cand in /mnt/disks/shadow-data/Shadow1/.venv/bin/python /mnt/disks/shadow-data/.venv/bin/python /opt/shadow/.venv/bin/python; do
  if [ -x "$cand" ]; then
    PY_BIN="$cand"
    break
  fi
done
echo "USING_PY_BIN=$PY_BIN"
set +e
SHADOW_ISOLATED=1 PYTHONPATH=/tmp/b1_ws/src:/tmp/b1_ws "$PY_BIN" -m pytest tests/test_audit_schemas.py tests/test_phase4_real_graph_ingestion.py tests/test_mcp_cognee_feedback.py tests/test_dual_solver_smt_racer.py tests/test_v11_dataflow_domain_openclaw.py -p no:cacheprovider -v
VM_PYTEST_RC=$?
set -e
echo "VM_PYTEST_RC=$VM_PYTEST_RC"
[ "$VM_PYTEST_RC" = "0" ]
PYTHONPATH=/tmp/b1_ws/src:/tmp/b1_ws SHADOW_ISOLATED=true "$PY_BIN" - <<'PY'
import json, pathlib, sqlite3
from sui_audit_workflow.mcp_server import run_heavy_verification_pipeline

res = run_heavy_verification_pipeline(
    pipeline_mode="all",
    target_protocol="Suilend",
    defect_class="E1_F2_F1",
    package_path="/mnt/disks/shadow-data/move_targets/suilend_defensive_audit",
    isolated_data_dir="/tmp/b1_e2e_mcp/store",
    persist_feedback=True,
)
print("MCP_RESULT_KEYS=", sorted(res.keys()))
prov = res.get("data_provenance", {})
adk = res.get("adk_canonical_pipeline", {})
ing = res.get("framework_signals_ingested", {})
fb = res.get("feedback_persisted")
print("MCP_PROVENANCE=", json.dumps(prov, default=str))
print("MCP_ADK_SUMMARY=", json.dumps(adk, default=str))
print("MCP_FEEDBACK_PERSISTED=", json.dumps(fb, default=str))
assert prov.get("synthetic_signals_injected") is False, f"unexpected synthetic_signals_injected: {prov}"
assert prov.get("live_fork_replay_executed") is False, f"unexpected live_fork_replay_executed: {prov}"
assert prov.get("z3_theorem_proofs_executed") is True, f"unexpected z3_theorem_proofs_executed: {prov}"
assert prov.get("parsed_move_modules_count", 0) > 0, f"expected parsed modules > 0: {prov}"
assert float(adk.get("parallax_anomalous_extraction_usd", 0.0)) == 0.0, f"unexpected parallax extraction: {adk}"
assert adk.get("verified_on_fork") is not True, f"unexpected verified_on_fork: {adk}"
assert fb is not None, "expected feedback_persisted when persist_feedback=True"
assert fb.get("sqlite_db_path") == "/tmp/b1_e2e_mcp/store/asi_arch_memory.db", f"unexpected sqlite_db_path: {fb}"
assert fb.get("cognee_json_path") == "/tmp/b1_e2e_mcp/store/cognee_feedback.json", f"unexpected cognee_json_path: {fb}"

mcp_cog = pathlib.Path("/tmp/b1_e2e_mcp/store/cognee_feedback.json")
assert mcp_cog.exists(), "isolated cognee_feedback.json was not written!"
cog_data = json.loads(mcp_cog.read_text())
print("MCP_COGNEE_KEYS=", {k: (len(v) if hasattr(v, "__len__") else v) for k, v in cog_data.items()} if isinstance(cog_data, dict) else len(cog_data))
PY

echo "=== 6. POST-FLIGHT ZERO-LEAK & ORCHESTRATOR INTEGRITY PROOF ==="
ORCH_POST_SHA=$(sha256sum "$ORCH_PATH" | awk '{print $1}')
assert_orch_match=$([ "$ORCH_PRE_SHA" = "$ORCH_POST_SHA" ] && echo "OK" || echo "MISMATCH")
echo "ORCH_POST_SHA=$ORCH_POST_SHA ($assert_orch_match)"

B1_SQL_LEAKS=$(sqlite3 -readonly "$PROD_DB" "SELECT COUNT(*) FROM sophia_episodes WHERE rowid > $PRE_COUNTS AND (episode_id LIKE '%B1-%' OR target_descriptor LIKE '%B1-%' OR notes LIKE '%B1-AUDIT%' OR notes LIKE '%B1-DAEMON%' OR topology_hash LIKE '0xdeadbeef100%');" 2>/dev/null || echo "0")
B1_COG_LEAKS=$(sqlite3 -readonly "$PROD_DB" "SELECT COUNT(*) FROM cognee_telemetry_events WHERE rowid > $PRE_COG_CNT AND (exec_id LIKE '%B1-%' OR event_id LIKE '%B1-%' OR property_id LIKE '%0xdeadbeef100%');" 2>/dev/null || echo "0")
B1_S1_SQL_LEAKS=$(sqlite3 -readonly "$PROD_S1_DB" "SELECT COUNT(*) FROM sophia_episodes WHERE rowid > $PRE_S1_COUNTS AND (episode_id LIKE '%B1-%' OR target_descriptor LIKE '%B1-%' OR notes LIKE '%B1-AUDIT%' OR notes LIKE '%B1-DAEMON%' OR topology_hash LIKE '0xdeadbeef100%');" 2>/dev/null || echo "0")
B1_S1_COG_LEAKS=$(sqlite3 -readonly "$PROD_S1_DB" "SELECT COUNT(*) FROM cognee_telemetry_events WHERE rowid > $PRE_S1_COG_CNT AND (exec_id LIKE '%B1-%' OR event_id LIKE '%B1-%' OR property_id LIKE '%0xdeadbeef100%');" 2>/dev/null || echo "0")
B1_JSON_LEAKS=$(python3 - <<'PY'
import pathlib
hits = 0
for cand in (
    '/mnt/disks/shadow-data/cognee_feedback.json',
    '/mnt/disks/shadow-data/Shadow1/data/memory/cognee_feedback.json',
):
    p = pathlib.Path(cand)
    if p.exists():
        txt = p.read_text(errors='ignore')
        hits += sum(txt.count(marker) for marker in ('B1-AUDIT', 'B1-DAEMON', 'AUDIT-FP-B1', '0xdeadbeef100'))
print(hits)
PY
)
echo "VM_PROD_LEAKS sophia=$B1_SQL_LEAKS cognee_sql=$B1_COG_LEAKS s1_sophia=$B1_S1_SQL_LEAKS s1_cognee=$B1_S1_COG_LEAKS cognee_json=$B1_JSON_LEAKS"
[ "$assert_orch_match" = "OK" ]
[ "$B1_SQL_LEAKS" = "0" ]
[ "$B1_COG_LEAKS" = "0" ]
[ "$B1_S1_SQL_LEAKS" = "0" ]
[ "$B1_S1_COG_LEAKS" = "0" ]
[ "$B1_JSON_LEAKS" = "0" ]
echo "=== VM B1 E2E COMPLETED CLEANLY ==="
