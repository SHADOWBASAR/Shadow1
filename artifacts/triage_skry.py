import json

def main():
    with open('artifacts/skry_movescanner_gate_status_node1.json') as f:
        d = json.load(f)

    target_rules = [
        'tainted-amount-drain',
        'admin-bypasses-pause',
        'tainted-state-modification',
        'pause-check-missing',
        'single-step-ownership',
        'generic-type-mismatch'
    ]

    by_rule = {r: [] for r in target_rules}
    for v in d['violations']:
        r = v.get('rule_id')
        if r in by_rule:
            by_rule[r].append(v)

    for r in target_rules:
        items = by_rule[r]
        print(f"=== Rule: {r} (Total: {len(items)}) ===")
        for it in items:
            print(f"  [{it.get('severity')}] {it.get('protocol')} -> {it.get('module_key')} (fact_id: {it.get('fact_id')})")

if __name__ == '__main__':
    main()
