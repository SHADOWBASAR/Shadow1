import paramiko
import json
import os

def _shadow_required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect('192.168.178.36', port=22, username='or', password=_shadow_required_env('SHADOW_JETSON_PASSWORD'), timeout=10)

stdin, stdout, stderr = ssh.exec_command('tail -n 10 /home/or/shadow1/data/memory/sync_delta_log.jsonl')
lines = stdout.read().decode().strip().split('\n')
print(f"=== Sync Delta Log on Jetson (last {len(lines)} entries) ===")
for l in lines:
    try:
        obj = json.loads(l)
        evt = obj.get('event_type') or obj.get('action') or obj.get('type') or list(obj.keys())[:3]
        ts = obj.get('timestamp') or obj.get('ts') or obj.get('time')
        print(f" - Event: {evt} | Timestamp: {ts} | Keys: {list(obj.keys())}")
    except Exception as e:
        print(" - RAW:", l[:120])

stdin, stdout, stderr = ssh.exec_command('cat /home/or/shadow1/data/memory/latest_verified_bounties.json')
bounties_raw = stdout.read().decode()
try:
    bounties = json.loads(bounties_raw)
    items = bounties.get('bounties', [])
    print(f"\n=== Latest Verified Bounties on Jetson ({len(items)} bounties) ===")
    for b in items:
        fid = b.get('finding_id')
        spec = b.get('candidate_property_spec', {})
        print(f" - Finding ID: {fid}")
        print(f"   Primary Tool: {spec.get('primary_tool')} | Secondary Tool: {spec.get('secondary_tool')}")
        print(f"   Target AST: {b.get('target_slice_ast')} | p_bounty: {spec.get('p_bounty_score')}")
        print(f"   Witness: {json.dumps(b.get('witness'))}")
except Exception as e:
    print(f"Error parsing bounties JSON: {e}")

# Check tables in asi_arch_memory.db on Jetson
stdin, stdout, stderr = ssh.exec_command("sqlite3 /home/or/shadow1/data/memory/asi_arch_memory.db '.tables'")
tables_out = stdout.read().decode().strip()
print(f"\n=== SQLite Tables in asi_arch_memory.db on Jetson ===")
print("Tables:", tables_out)

for tbl in tables_out.split():
    stdin, stdout, stderr = ssh.exec_command(f"sqlite3 /home/or/shadow1/data/memory/asi_arch_memory.db 'SELECT count(*) FROM {tbl};'")
    cnt = stdout.read().decode().strip()
    print(f" - Table {tbl}: {cnt} rows")

# Sample row from graph_nodes or sophia_episodes
stdin, stdout, stderr = ssh.exec_command("sqlite3 /home/or/shadow1/data/memory/asi_arch_memory.db 'SELECT * FROM sophia_episodes LIMIT 2;'")
ep_out = stdout.read().decode().strip()
print(f"\nSample sophia_episodes from Jetson SQLite:")
print(ep_out)

ssh.close()

