import json
from pathlib import Path

p = Path("artifacts/inventory_checks/run_local_8op.json")
raw = p.read_bytes()
print("bytes", len(raw), "first", raw[:40])
for enc in ("utf-8", "utf-16", "utf-16-le"):
    try:
        d = json.loads(raw.decode(enc))
        print("decoded with", enc)
        break
    except Exception as e:
        last = e
else:
    print("json error", last)
    raise SystemExit(1)
print("keys:", list(d.keys()))
print("backend", d.get("backend"), "nodes", d.get("node_count"), "nnz", d.get("nnz"))
g = d.get("guards", {})
print("all_guards_passed", g.get("all_guards_passed"))
print("total_8op_ms", d.get("total_8op_ms"))
bc = d.get("baseline_comparison") or d.get("baselines")
print("baseline_comparison:", json.dumps(bc, indent=1)[:1200] if bc else None)
for k in ("combined_8op_mrr", "mrr", "ranking"):
    if k in d:
        print(k, d[k])
