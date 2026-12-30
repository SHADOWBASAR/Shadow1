from neo4j import GraphDatabase
import os

def _shadow_required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value

def main():
    driver = GraphDatabase.driver('bolt://192.168.178.41:7687', auth=('neo4j', _shadow_required_env('SHADOW_LAN_PASSWORD')))
    with driver.session() as s:
        s.run('''
            MATCH (n:FindingCandidateNode)
            WHERE n.finding_id IS NOT NULL AND n.job_id IS NULL
            SET n.job_id = n.finding_id
        ''')
        s.run('''
            MATCH (n:FindingCandidateNode)
            WHERE n.job_id IS NOT NULL AND n.finding_id IS NULL
            SET n.finding_id = n.job_id
        ''')
        res = s.run('''
            MATCH (n:FindingCandidateNode)
            WHERE n.finding_id IS NOT NULL
            RETURN n.finding_id AS id, n.status AS status, n.delta_accum_usd AS usd, n.primary_protocol AS p1
            ORDER BY n.delta_accum_usd DESC
        ''').data()
    driver.close()
    print(f"Total findings in Neo4j: {len(res)}")
    total_tvl = sum(r['usd'] or 0.0 for r in res)
    print(f"Total TVL Risk: ${total_tvl:,.2f} USD")
    for r in res:
        usd_str = f"${r['usd']:,.2f}" if r['usd'] is not None else "$0.00"
        print(f"  {r['id']}: {usd_str} ({r['status']})")

if __name__ == '__main__':
    main()
