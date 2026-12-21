#!/usr/bin/env bash
# SHADOW v26.0 / PKG-132 (WP-7): Bidirectional VM1 <-> VM2 IPC Bridge Sync
# Enforces 1-writer-per-file:
#   - NEVER rsync-overwrites shadow_ipc_bus.sqlite3 (-wal/-shm), kuzu_l2_w1_w10.arrow,
#     or static_kuzu_facts.jsonl in either direction.
#   - Performs bidirectional SQLite `.backup` snapshot + ATTACH `INSERT OR IGNORE`
#     row-level union merge for `ipc_validation_queue` (by UNIQUE job_id, excluding queue_id)
#     and `ipc_smt_witnesses` (by PRIMARY KEY witness_id).
#   - Copies VM2 static_kuzu_facts.jsonl -> VM1 /srv/shadow/prod/ipc/peer/static_kuzu_facts.vm2.jsonl
#     (never overwriting local static_kuzu_facts.jsonl).
set -u
exec 9>/tmp/shadow-vm-bridge-sync.lock
flock -n 9 || exit 0

REMOTE="${SHADOW_BRIDGE_REMOTE:-azureuser@48.217.232.252}"
CTRL="/tmp/ssh-shadow-bridge-%C"
SSH_OPTS="-o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=10 -o ControlMaster=auto -o ControlPath=$CTRL -o ControlPersist=60"
IPC_DIR="${SHADOW_IPC_DIR:-/srv/shadow/prod/ipc}"
PEER_DIR="${IPC_DIR}/peer"
BUS_LOCAL="${IPC_DIR}/shadow_ipc_bus.sqlite3"
BUS_REMOTE="/srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3"
PYTHON_BIN="${SHADOW_PYTHON_BIN:-/srv/shadow/venvs/shadow/bin/python3}"
[ -x "$PYTHON_BIN" ] || PYTHON_BIN="python3"

# Files excluded from blind rsync overwrite (1-writer-per-file invariant)
RSYNC_EXCLUDES=(
  "--exclude=*.bak*"
  "--exclude=*.json_bak"
  "--exclude=shadow_ipc_bus.sqlite3"
  "--exclude=shadow_ipc_bus.sqlite3-wal"
  "--exclude=shadow_ipc_bus.sqlite3-shm"
  "--exclude=shadow_ipc_bus.sqlite3*"
  "--exclude=kuzu_l2_w1_w10.arrow"
  "--exclude=kuzu_l2_w1_w10.arrow*"
  "--exclude=static_kuzu_facts.jsonl"
  "--exclude=static_kuzu_facts.jsonl*"
  "--exclude=peer/"
)

mkdir -p "$IPC_DIR" "$PEER_DIR" "${IPC_DIR}/smt_feedback_seeds" \
  /srv/shadow/prod/data/memory /srv/shadow/prod/data/knowledge_stores \
  /dev/shm/shadow_ipc/grounded_smt_queue /dev/shm/shadow_ipc/tree_traces

# Helper: atomic row-level union merge of peer SQLite snapshot into target SQLite DB
merge_sqlite_bus() {
  local target_db="$1"
  local peer_db="$2"
  local label="$3"
  "$PYTHON_BIN" - "$target_db" "$peer_db" "$label" <<'PYEOF'
import sqlite3, sys
from pathlib import Path

target_path, peer_path, label = sys.argv[1], sys.argv[2], sys.argv[3]
if not Path(target_path).is_file() or not Path(peer_path).is_file():
    sys.exit(0)

# Tables to union-merge; exclude autoincrement surrogate PKs so UNIQUE business keys merge cleanly
TABLES = {
    "ipc_validation_queue": {"queue_id"},
    "ipc_smt_witnesses": set(),
}

con = sqlite3.connect(target_path, timeout=30.0)
try:
    con.execute("PRAGMA busy_timeout=15000;")
    con.execute("ATTACH DATABASE ? AS peer", (peer_path,))
    results = []
    for tbl, exclude_cols in TABLES.items():
        main_cols = [r[1] for r in con.execute(f"PRAGMA main.table_info({tbl})").fetchall()]
        peer_cols = [r[1] for r in con.execute(f"PRAGMA peer.table_info({tbl})").fetchall()]
        if not main_cols or not peer_cols:
            continue
        shared = [c for c in main_cols if c in peer_cols and c not in exclude_cols]
        if not shared:
            continue
        cols_sql = ", ".join(f'"{c}"' for c in shared)
        before = con.execute(f"SELECT count(*) FROM main.{tbl}").fetchone()[0]
        con.execute(
            f"INSERT OR IGNORE INTO main.{tbl} ({cols_sql}) SELECT {cols_sql} FROM peer.{tbl}"
        )
        after = con.execute(f"SELECT count(*) FROM main.{tbl}").fetchone()[0]
        results.append(f"{tbl}=+{after - before}({after})")
    con.commit()
    con.execute("DETACH DATABASE peer")
    print(f"[bridge-merge] {label} " + " ".join(results))
finally:
    con.close()
PYEOF
}

# Support test/standalone invocation: --merge-only <target_db> <peer_db> [label]
if [ "${1:-}" = "--merge-only" ]; then
  merge_sqlite_bus "$2" "$3" "${4:-local}"
  exit $?
fi

# 1. Push VM1 -> VM2 (additive, NO --delete, strictly excluding multi-writer DB/Arrow/JSONL)
for sub in grounded_smt_queue tree_traces; do
  if [ -d "/dev/shm/shadow_ipc/$sub" ]; then
    rsync -az --ignore-errors --timeout=10 -e "ssh $SSH_OPTS" \
      "/dev/shm/shadow_ipc/$sub/" "$REMOTE:/srv/shadow/prod/ipc/$sub/" 2>/dev/null || true
  fi
done
rsync -az --ignore-errors --timeout=10 "${RSYNC_EXCLUDES[@]}" -e "ssh $SSH_OPTS" \
  "$IPC_DIR/" "$REMOTE:/srv/shadow/prod/ipc/" 2>/dev/null || true

# 2. Pull VM2 -> VM1 (strictly excluding shadow_ipc_bus.sqlite3*, kuzu_l2_w1_w10.arrow*, static_kuzu_facts.jsonl*)
EXISTING=$(ssh $SSH_OPTS "$REMOTE" 'for f in solver_witnesses.json leontief_atlas_priors.arrow smt_feedback_seeds extra_sources_oracles shared_objects_catalog.json w2_version_skew_report.json; do [ -e "/srv/shadow/prod/ipc/$f" ] && echo "$f"; done' 2>/dev/null || true)
for item in $EXISTING; do
  rsync -az --ignore-errors --timeout=10 "${RSYNC_EXCLUDES[@]}" -e "ssh $SSH_OPTS" \
    "$REMOTE:/srv/shadow/prod/ipc/$item" "$IPC_DIR/" 2>/dev/null || true
  rsync -az --ignore-errors --timeout=10 "${RSYNC_EXCLUDES[@]}" -e "ssh $SSH_OPTS" \
    "$REMOTE:/srv/shadow/prod/ipc/$item" /dev/shm/shadow_ipc/ 2>/dev/null || true
done

# 3. Sync VM2 static_kuzu_facts.jsonl -> VM1 peer/static_kuzu_facts.vm2.jsonl (never overwrite local file)
if ssh $SSH_OPTS "$REMOTE" "[ -f /srv/shadow/prod/ipc/static_kuzu_facts.jsonl ]" 2>/dev/null; then
  TMP_FACTS="${PEER_DIR}/.static_kuzu_facts.vm2.$$.tmp"
  if rsync -az --timeout=10 -e "ssh $SSH_OPTS" \
    "$REMOTE:/srv/shadow/prod/ipc/static_kuzu_facts.jsonl" "$TMP_FACTS" 2>/dev/null; then
    chmod 644 "$TMP_FACTS" && mv -f "$TMP_FACTS" "${PEER_DIR}/static_kuzu_facts.vm2.jsonl"
  else
    rm -f "$TMP_FACTS"
  fi
fi

# Helper: atomic SQLite online backup snapshot using Python sqlite3.Connection.backup()
# (does not require the `sqlite3` CLI binary, which is absent on VM2).
backup_sqlite_bus() {
  local src_db="$1"
  local dst_db="$2"
  "$PYTHON_BIN" - "$src_db" "$dst_db" <<'PYEOF'
import sqlite3, sys
from pathlib import Path
src_path, dst_path = sys.argv[1], sys.argv[2]
if not Path(src_path).is_file():
    sys.exit(1)
src = sqlite3.connect(src_path, timeout=30.0)
dst = sqlite3.connect(dst_path, timeout=30.0)
try:
    src.execute("PRAGMA busy_timeout=15000;")
    with dst:
        src.backup(dst)
finally:
    dst.close()
    src.close()
PYEOF
}

# 4. Bidirectional SQLite `.backup` (Python backup API) snapshot + row-level union merge for shadow_ipc_bus.sqlite3
SNAP_VM1="/tmp/peer_bus_vm1_$$.sqlite3"
SNAP_VM2="/tmp/peer_bus_vm2_$$.sqlite3"
trap 'rm -f "$SNAP_VM1" "$SNAP_VM2"' EXIT

# 4a. Pull VM2 -> VM1 merge
if ssh $SSH_OPTS "$REMOTE" "
  [ -f '$BUS_REMOTE' ] && /srv/shadow/venvs/shadow/bin/python3 - '$BUS_REMOTE' '/tmp/peer_bus_vm2_export.sqlite3' <<'PYEOF'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1], timeout=30.0)
dst = sqlite3.connect(sys.argv[2], timeout=30.0)
try:
    src.execute('PRAGMA busy_timeout=15000;')
    with dst:
        src.backup(dst)
finally:
    dst.close()
    src.close()
PYEOF
" 2>/dev/null; then
  if rsync -az --timeout=15 -e "ssh $SSH_OPTS" \
    "$REMOTE:/tmp/peer_bus_vm2_export.sqlite3" "$SNAP_VM2" 2>/dev/null; then
    if [ -f "$BUS_LOCAL" ]; then
      merge_sqlite_bus "$BUS_LOCAL" "$SNAP_VM2" "vm2->vm1" || true
    fi
  fi
  ssh $SSH_OPTS "$REMOTE" "rm -f /tmp/peer_bus_vm2_export.sqlite3" 2>/dev/null || true
fi

# 4b. Push VM1 -> VM2 merge
if [ -f "$BUS_LOCAL" ]; then
  if backup_sqlite_bus "$BUS_LOCAL" "$SNAP_VM1" 2>/dev/null; then
    if rsync -az --timeout=15 -e "ssh $SSH_OPTS" \
      "$SNAP_VM1" "$REMOTE:/tmp/peer_bus_vm1_import.sqlite3" 2>/dev/null; then
      ssh $SSH_OPTS "$REMOTE" "
        if [ -f '$BUS_REMOTE' ]; then
          /srv/shadow/venvs/shadow/bin/python3 - '$BUS_REMOTE' '/tmp/peer_bus_vm1_import.sqlite3' 'vm1->vm2' <<'PYEOF'
import sqlite3, sys
target_path, peer_path, label = sys.argv[1], sys.argv[2], sys.argv[3]
TABLES = {'ipc_validation_queue': {'queue_id'}, 'ipc_smt_witnesses': set()}
con = sqlite3.connect(target_path, timeout=30.0)
try:
    con.execute('PRAGMA busy_timeout=15000;')
    con.execute('ATTACH DATABASE ? AS peer', (peer_path,))
    results = []
    for tbl, excl in TABLES.items():
        mc = [r[1] for r in con.execute(f'PRAGMA main.table_info({tbl})').fetchall()]
        pc = [r[1] for r in con.execute(f'PRAGMA peer.table_info({tbl})').fetchall()]
        if not mc or not pc:
            continue
        shared = [c for c in mc if c in pc and c not in excl]
        if not shared:
            continue
        csql = ', '.join(f'\"{c}\"' for c in shared)
        b = con.execute(f'SELECT count(*) FROM main.{tbl}').fetchone()[0]
        con.execute(f'INSERT OR IGNORE INTO main.{tbl} ({csql}) SELECT {csql} FROM peer.{tbl}')
        a = con.execute(f'SELECT count(*) FROM main.{tbl}').fetchone()[0]
        results.append(f'{tbl}=+{a-b}({a})')
    con.commit()
    con.execute('DETACH DATABASE peer')
    print(f'[bridge-merge] {label} ' + ' '.join(results))
finally:
    con.close()
PYEOF
        fi
        rm -f /tmp/peer_bus_vm1_import.sqlite3
      " 2>/dev/null || true
    fi
  fi
fi

# 5. Explicit VM2 -> VM1 .bcs SAT seed sync + atomic corpus injection (prefix smt_vm2_)
rsync -az --ignore-errors --timeout=10 --include='*.bcs' --exclude='*' -e "ssh $SSH_OPTS" \
  "$REMOTE:/srv/shadow/prod/ipc/smt_feedback_seeds/" "${IPC_DIR}/smt_feedback_seeds/" 2>/dev/null || true

for seed in "${IPC_DIR}/smt_feedback_seeds/"*.bcs; do
  [ -f "$seed" ] || continue
  base=$(basename "$seed")
  for corpus in /srv/shadow/prod/movy_runs/*/output_latest/corpus; do
    [ -d "$corpus" ] || continue
    dst="$corpus/smt_vm2_${base}"
    if [ ! -f "$dst" ] || [ "$seed" -nt "$dst" ]; then
      tmp="${dst}.$$.tmp"
      cp -f "$seed" "$tmp" && chmod 644 "$tmp" && mv -f "$tmp" "$dst"
    fi
  done
done

# 6. Bidirectional memory/graph sync (--update: newer wins; excluding kuzu_l2_w1_w10.arrow)
for memf in dual_graph_state.json cognee_feedback.json; do
  if [ -f "/srv/shadow/prod/data/memory/$memf" ]; then
    rsync -az --update --timeout=10 -e "ssh $SSH_OPTS" \
      "/srv/shadow/prod/data/memory/$memf" "$REMOTE:/srv/shadow/prod/data/memory/$memf" 2>/dev/null || true
  fi
done
MEM_EXISTING=$(ssh $SSH_OPTS "$REMOTE" 'for f in dual_graph_state.json cognee_feedback.json; do [ -f "/srv/shadow/prod/data/memory/$f" ] && echo "$f"; done' 2>/dev/null || true)
for memf in $MEM_EXISTING; do
  rsync -az --update --timeout=10 -e "ssh $SSH_OPTS" \
    "$REMOTE:/srv/shadow/prod/data/memory/$memf" "/srv/shadow/prod/data/memory/$memf" 2>/dev/null || true
done

# 7. Bidirectional 5 knowledge_stores summary sync (excluding kuzu_l2_w1_w10.arrow*)
if [ -d "/srv/shadow/prod/data/knowledge_stores" ]; then
  rsync -az --update --ignore-errors --timeout=10 --exclude='kuzu_l2_w1_w10.arrow*' --include="*/" --include="*.json" --include="*.arrow" --exclude="*" -e "ssh $SSH_OPTS" \
    /srv/shadow/prod/data/knowledge_stores/ "$REMOTE:/srv/shadow/prod/data/knowledge_stores/" 2>/dev/null || true
  rsync -az --update --ignore-errors --timeout=10 --exclude='kuzu_l2_w1_w10.arrow*' --include="*/" --include="*.json" --include="*.arrow" --exclude="*" -e "ssh $SSH_OPTS" \
    "$REMOTE:/srv/shadow/prod/data/knowledge_stores/" /srv/shadow/prod/data/knowledge_stores/ 2>/dev/null || true
fi
exit 0
