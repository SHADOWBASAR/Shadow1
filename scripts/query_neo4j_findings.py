from neo4j import GraphDatabase

def main():
    driver = GraphDatabase.driver("bolt://192.168.178.41:7687", auth=("neo4j", "shadow2026!"))
    with driver.session() as s:
        nodes = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
        edges = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        findings = s.run("MATCH (f:FindingCandidateNode) RETURN f.job_id AS id, f.status AS status, f.p_bounty_score AS score, f.delta_accum_usd AS usd").data()
    driver.close()

    print(f"Total Nodes in Ubuntu PC Neo4j: {nodes}")
    print(f"Total Relationships in Ubuntu PC Neo4j: {edges}")
    print("Verified Cascade Findings in Neo4j:")
    for f in findings:
        print(f"  - {f['id']}: status={f['status']}, bounty_score={f['score']}, net_usd=${f['usd']}")

if __name__ == "__main__":
    main()

