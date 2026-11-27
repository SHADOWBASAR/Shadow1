import importlib
import importlib.metadata as md
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pyarrow as pa

expected = [("a", "b", .5), ("b", "c", .4)]
cypher = "MATCH (a:Component)-[r:Depends]->(b:Component) RETURN a.name AS src, b.name AS dst, r.weight AS weight ORDER BY src, dst"

def check(rows):
    assert rows == expected, rows
    table = pa.table(dict(zip(("src", "dst", "weight"), map(list, zip(*rows)))))
    sink = pa.BufferOutputStream()
    with pa.ipc.new_file(sink, table.schema) as writer:
        writer.write_table(table)
    matrix = np.zeros((3, 3))
    for r in pa.ipc.open_file(sink.getvalue()).read_all().to_pylist():
        matrix[ord(r["dst"])-97, ord(r["src"])-97] = r["weight"]
    rhs = np.array([1., 0., 0.])
    system = np.eye(3)-matrix
    x = np.linalg.solve(system, rhs)
    np.testing.assert_allclose(x, [1., .5, .2])
    return {"rows": rows, "solution": x.tolist(), "residual": float(np.linalg.norm(system@x-rhs,np.inf))}

def embedded_cypher(module, path):
    for create in (True, False):
        db = module.Database(str(path), buffer_pool_size=64*1024*1024, max_num_threads=2)
        conn = module.Connection(db)
        try:
            if create:
                for q in ["CREATE NODE TABLE Component(name STRING, PRIMARY KEY(name))",
                          "CREATE REL TABLE Depends(FROM Component TO Component, weight DOUBLE)",
                          "CREATE (:Component {name:'a'}), (:Component {name:'b'}), (:Component {name:'c'})",
                          "MATCH (a:Component {name:'a'}),(b:Component {name:'b'}),(c:Component {name:'c'}) CREATE (a)-[:Depends {weight:0.5}]->(b),(b)-[:Depends {weight:0.4}]->(c)"]:
                    conn.execute(q).close()
            with conn.execute(cypher) as result:
                out = check([tuple(x) for x in result])
        finally:
            conn.close()
            db.close()
    return out

def arcade(path):
    import arcadedb
    with arcadedb.create_database(str(path)) as db:
        db.command("sql", "CREATE VERTEX TYPE Component")
        db.command("sql", "CREATE EDGE TYPE Depends")
        with db.transaction():
            for name in "abc":
                db.command("sql", "CREATE VERTEX Component SET name = ?", name)
            for src, dst, weight in expected:
                db.command("sql", "CREATE EDGE Depends FROM (SELECT FROM Component WHERE name = ?) TO (SELECT FROM Component WHERE name = ?) SET weight = ?", src, dst, weight)
    with arcadedb.open_database(str(path)) as db:
        return check([(r.get("src"), r.get("dst"), r.get("weight")) for r in db.query("cypher", cypher)])

with tempfile.TemporaryDirectory(prefix="shadow-three-engine-") as tmp:
    name = sys.argv[1]
    if name == "arcadedb":
        result = arcade(Path(tmp)/name)
    else:
        if name == "real-ladybug":
            for candidate in ("real_ladybug", "ladybug"):
                if importlib.util.find_spec(candidate):
                    module = importlib.import_module(candidate)
                    break
            else:
                raise ImportError(name)
        else:
            module = importlib.import_module(name)
        result = embedded_cypher(module, Path(tmp)/name)
    print(json.dumps({"engine":name, "version":md.version(name), "reopened":True, **result}))

