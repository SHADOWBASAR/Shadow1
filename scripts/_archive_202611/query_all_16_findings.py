from neo4j import GraphDatabase
import json

uri = 'bolt://192.168.178.41:7687'
auth = ('neo4j', 'shadow2026!')
driver = GraphDatabase.driver(uri, auth=auth)
with driver.session() as s:
    result = s.run('''
        MATCH (c:FindingCandidateNode)
        RETURN c.finding_id as id,
               c.property_id as prop,
               c.status as status,
               c.primary_protocol as proto1,
               c.secondary_protocol as proto2,
               c.evaluated_tool as tool,
               c.secondary_tool as tool2,
               c.delta_accum_usd as delta,
               c.target_module as target,
               c.p_bounty_score as score,
               c.reproduction_ref as repro,
               c.description as desc,
               c.counterexample_witness as witness
        ORDER BY c.delta_accum_usd DESC
    ''')
    records = [dict(r) for r in result]
    print(f"Total findings in Neo4j: {len(records)}\n")
    for i, r in enumerate(records, 1):
        print(f"--- Finding {i}: {r['id']} ---")
        print(f"  Property: {r['prop']}")
        print(f"  Status: {r['status']}")
        print(f"  Protocols: {r['proto1']} x {r['proto2']}")
        print(f"  Target: {r['target']}")
        print(f"  Tools: {r['tool']} + {r['tool2']}")
        print(f"  Score: {r['score']} | Delta: ${r['delta']}")
        print(f"  Reproduction: {r['repro']}")
        if r.get('desc'):
            print(f"  Description: {r['desc']}")
        if r.get('witness'):
            print(f"  Witness: {str(r['witness'])[:200]}")
        print()
driver.close()

