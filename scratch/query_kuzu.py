import paramiko

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect('192.168.178.36', username='or', password='Sila2018')

script = """
import kuzu
import time

db = kuzu.Database('/home/or/shadow1/data/memory/kuzu_db')
conn = kuzu.Connection(db)

# 1. Warm-up
conn.execute("MATCH (m:MissionTripletNode) RETURN count(m);")

# 2. Query 1: Top-Ranked Mission by ID (< 5 ms target)
t0 = time.perf_counter()
res1 = conn.execute("MATCH (m:MissionTripletNode) WHERE m.id = 'MISSION-T2-CAUSAL-001' RETURN m.id, m.producer, m.propagator, m.monetizer, m.bounty_score;")
row1 = res1.get_next()
ms1 = (time.perf_counter() - t0) * 1000.0
print(f"Query 1 (ByID): {ms1:.3f} ms -> {row1}")

# 3. Query 2: Defect Classes by Channel (< 5 ms target)
t0 = time.perf_counter()
res2 = conn.execute("MATCH (d:DefectClassNode) WHERE d.primary_channel = 'Betrag' RETURN d.class_id, d.name;")
rows2 = []
while res2.has_next():
    rows2.append(res2.get_next())
ms2 = (time.perf_counter() - t0) * 1000.0
print(f"Query 2 (ByChannel): {ms2:.3f} ms -> {len(rows2)} rows")

# 4. Query 3: CausalChainEdge (< 5 ms target)
t0 = time.perf_counter()
res3 = conn.execute("MATCH (d1:DefectClassNode)-[e:CausalChainEdge]->(d2:DefectClassNode) RETURN d1.class_id, e.causal_type, d2.class_id;")
rows3 = []
while res3.has_next():
    rows3.append(res3.get_next())
ms3 = (time.perf_counter() - t0) * 1000.0
print(f"Query 3 (CausalEdges): {ms3:.3f} ms -> {rows3}")

# 5. Query 4: Producer-Propagator-Monetizer Rank #1
t0 = time.perf_counter()
res4 = conn.execute("MATCH (m:MissionTripletNode) WHERE m.tier = 'Tier_2_CausalChain' AND m.bounty_score > 0.90 RETURN m.id, m.producer, m.propagator, m.monetizer, m.bounty_score;")
rows4 = []
while res4.has_next():
    rows4.append(res4.get_next())
ms4 = (time.perf_counter() - t0) * 1000.0
print(f"Query 4 (Tier2 High Bounty): {ms4:.3f} ms -> {rows4}")
"""

sftp = client.open_sftp()
with sftp.file('/home/or/shadow1/query_kuzu.py', 'w') as f:
    f.write(script)
sftp.close()

stdin, stdout, stderr = client.exec_command("/home/or/shadow1/.venv/bin/python /home/or/shadow1/query_kuzu.py")
print("STDOUT:\n", stdout.read().decode())
err = stderr.read().decode()
if err:
    print("STDERR:\n", err)
client.close()
