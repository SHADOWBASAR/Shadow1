#!/usr/bin/env bash
set -euo pipefail

echo "=== 0. CURRENT DISK ==="
df -h / /dev/shm

BK="/mnt/disks/shadow-data/backups/eval_and_precleanup_20261117_ok"
sudo mkdir -p "$BK"
sudo chown "$(id -u):$(id -g)" "$BK"

echo "=== 1. BACKUP ALL eval.json / eval.jsonl / live_state.json ==="
EVAL_COUNT=0
while IFS= read -r -d '' f; do
  rel="${f#/mnt/disks/shadow-data/}"
  dest="$BK/$rel"
  mkdir -p "$(dirname "$dest")"
  cp -p "$f" "$dest"
  EVAL_COUNT=$((EVAL_COUNT + 1))
done < <(find /mnt/disks/shadow-data/movy_runs /mnt/disks/shadow-data/movy_engine -maxdepth 4 \( -name "eval.json" -o -name "eval.jsonl" -o -name "live_state.json" \) -print0 2>/dev/null || true)
echo "EVAL_BACKUP_DIR=$BK"
echo "EVAL_BACKUP_COUNT=$EVAL_COUNT"

echo "=== 2. BACKUP & REMOVE 3 ACCIDENTAL 12:07 TEST ROWS FROM SQLITE ==="
cp -p /mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db "$BK/asi_arch_memory.db.pre_testrow_clean"
sudo python3 - <<'PY'
import sqlite3
db = "/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db"
conn = sqlite3.connect(db, timeout=30)
cur = conn.cursor()
before_s = cur.execute("SELECT COUNT(*) FROM sophia_episodes").fetchone()[0]
before_c = cur.execute("SELECT COUNT(*) FROM cognee_telemetry_events").fetchone()[0]
del_s = cur.execute("DELETE FROM sophia_episodes WHERE episode_id='EP-MCP-1794917241823-69026639' OR (target_descriptor='Suilend::E1_F2_F1' AND created_at='2026-11-17T12:07:21Z')").rowcount
del_c = cur.execute("DELETE FROM cognee_telemetry_events WHERE pattern_code='Suilend::E1_F2_F1' AND created_at LIKE '2026-11-17T12:07:21%'").rowcount
conn.commit()
after_s = cur.execute("SELECT COUNT(*) FROM sophia_episodes").fetchone()[0]
after_c = cur.execute("SELECT COUNT(*) FROM cognee_telemetry_events").fetchone()[0]
conn.close()
print(f"SQLITE_TEST_ROW_CLEAN: sophia {before_s}->{after_s} (deleted={del_s}), cognee {before_c}->{after_c} (deleted={del_c})")
PY

echo "=== 3. COPYTRUNCATE 5.3G navi_prime.log SAFELY ==="
if [ -f /mnt/disks/shadow-data/movy_runs/navi_prime.log ]; then
  ls -lh /mnt/disks/shadow-data/movy_runs/navi_prime.log
  sz=$(stat -c %s /mnt/disks/shadow-data/movy_runs/navi_prime.log)
  if [ "$sz" -gt 104857600 ]; then
    tail -c 4194304 /mnt/disks/shadow-data/movy_runs/navi_prime.log > "$BK/navi_prime.log.tail4M"
    sudo sh -c 'cat "$1" > /mnt/disks/shadow-data/movy_runs/navi_prime.log' _ "$BK/navi_prime.log.tail4M"
    echo "TRUNCATED_NAVI_PRIME_LOG=OK"
  fi
  ls -lh /mnt/disks/shadow-data/movy_runs/navi_prime.log
fi

echo "=== 4. REMOVE STALE DUPLICATE rust_controller (1.4G) & 0-BYTE ORPHAN DB & OLD STALE logs/movy_* IF STILL PRESENT ==="
if [ -d /mnt/disks/shadow-data/rust_controller ] && ! grep -rn "/mnt/disks/shadow-data/rust_controller" /etc/systemd/ /usr/local/bin/ >/dev/null 2>&1; then
  du -sh /mnt/disks/shadow-data/rust_controller
  find /mnt/disks/shadow-data/rust_controller/src -maxdepth 2 -type f -exec sha256sum {} + > "$BK/removed_dup_rust_controller_src.sha256" 2>/dev/null || true
  sudo rm -rf /mnt/disks/shadow-data/rust_controller
  echo "REMOVED_DUP_RUST_CONTROLLER=OK"
fi

if [ -f /mnt/disks/shadow-data/Shadow1/asi_arch_memory.db ] && [ ! -s /mnt/disks/shadow-data/Shadow1/asi_arch_memory.db ]; then
  sudo rm -f /mnt/disks/shadow-data/Shadow1/asi_arch_memory.db
  echo "REMOVED_ZERO_BYTE_ORPHAN_DB=OK"
fi

if [ -d /mnt/disks/shadow-data/logs/movy_8_workers ]; then
  echo "STILL_EXISTS: movy_8_workers"
fi

echo "=== 5. AFTER DISK & SMT_QUEUE COUNT ==="
df -h / /dev/shm
echo "SMT_QUEUE_COUNT=$(ls -1 /mnt/disks/shadow-data/movy_runs/smt_queue 2>/dev/null | wc -l)"

echo "=== 6. ALL PACKAGES IN move_targets & BOOT JOURNAL STATS (SINCE 11:05 UTC) ==="
for d in /mnt/disks/shadow-data/move_targets/*; do
  [ -d "$d" ] && echo "TARGET_DIR: $(basename "$d") has_Move_toml=$([ -f "$d/Move.toml" ] && echo yes || echo no)"
done

journalctl -u shadow-rust-controller --since "2026-11-17 11:00:00" --no-pager -o cat > /tmp/ctrl_boot.log 2>/dev/null || sudo journalctl -u shadow-rust-controller --since "2026-11-17 11:00:00" --no-pager -o cat > /tmp/ctrl_boot.log
python3 - <<'PY'
from collections import Counter
arms = Counter()
verdicts = Counter()
rejects = Counter()
witness_true = 0
steps = 0
events = 0
missions = []
with open("/tmp/ctrl_boot.log", "r", errors="ignore") as f:
    for line in f:
        if "[MissionSelection]" in line:
            steps += 1
            if "mission_target=" in line:
                mt = line.split("mission_target=", 1)[1].split()[0]
                missions.append(mt)
        elif "[ExecutionEvent] Recorded:" in line:
            events += 1
            for part in line.split(","):
                kv = part.strip().split("=", 1)
                if len(kv) == 2:
                    k, v = kv[0], kv[1]
                    if k.endswith("arm"):
                        arms[v] += 1
                    elif k == "verdict":
                        verdicts[v] += 1
                    elif k == "witness" and v == "true":
                        witness_true += 1
        elif "[Anti-FP Gate Blocked]" in line:
            reason = line.split(":", 2)[-1].strip()
            rejects[reason[:85]] += 1
print("TODAY_BOOT_STEPS:", steps, "EVENTS:", events, "WITNESS_TRUE:", witness_true)
print("TODAY_ARMS:", dict(arms))
print("TODAY_VERDICTS:", dict(verdicts))
print("TODAY_REJECTS:", rejects.most_common(10))
print("SAMPLE_MISSIONS_LAST_10:", missions[-10:])
PY
rm -f /tmp/ctrl_boot.log
