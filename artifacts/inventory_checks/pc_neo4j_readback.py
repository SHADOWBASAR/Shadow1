"""Read-only verification of the PC Neo4j dual-graph node/relationship counts."""
from neo4j import GraphDatabase

URI = "bolt://192.168.178.41:7687"
AUTH = ("neo4j", "shadow2026!")

out = {}
with GraphDatabase.driver(URI, auth=AUTH, connection_timeout=8) as drv:
    drv.verify_connectivity()
    with drv.session() as s:
        v = s.run("CALL dbms.components() YIELD name, versions RETURN name, versions").data()
        out["components"] = v
        labels = s.run(
            "MATCH (n) UNWIND labels(n) AS l RETURN l AS label, count(*) AS c ORDER BY c DESC"
        ).data()
        out["node_labels"] = labels
        rels = s.run(
            "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c ORDER BY c DESC"
        ).data()
        out["rel_types"] = rels
        out["total_nodes"] = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
        out["total_rels"] = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]

import json
print(json.dumps(out, indent=2, default=str))
