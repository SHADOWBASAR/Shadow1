"""Roundtrip a real native Movy SQLite export into a NEW isolated Kuzu store."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine


def run(source, destination):
    if destination.exists():
        raise FileExistsError('Use a new Kuzu path; existing graphs are never reset')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    with sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True) as sql:
        functions = sql.execute('SELECT id, name FROM function ORDER BY id').fetchall()
        edges = sql.execute('SELECT id, lhs_id, rhs_id FROM function_call ORDER BY id').fetchall()
    ids = {row[0] for row in functions}
    if any(lhs not in ids or rhs not in ids for _, lhs, rhs in edges):
        raise ValueError('Native export contains unresolved call endpoints')
    engine = KuzuCpgEngine(str(destination), max_db_size_mb=128, reset_existing=False)
    if engine.conn is None:
        raise RuntimeError('Real Kuzu backend required')
    try:
        engine.conn.execute('CREATE NODE TABLE NativeFunction(id STRING, native_id INT64, name STRING, source_export_sha256 STRING, PRIMARY KEY(id))')
        engine.conn.execute('CREATE REL TABLE NativeCall(FROM NativeFunction TO NativeFunction, native_id INT64, source_export_sha256 STRING)')
        for native_id, name in functions:
            engine.conn.execute('CREATE (:NativeFunction {id:$id,native_id:$native,name:$name,source_export_sha256:$source})',
                                {'id':f'{digest}:function:{native_id}', 'native':native_id, 'name':name, 'source':digest})
        for edge_id, lhs, rhs in edges:
            engine.conn.execute('MATCH (a:NativeFunction {id:$lhs}), (b:NativeFunction {id:$rhs}) CREATE (a)-[:NativeCall {native_id:$edge,source_export_sha256:$source}]->(b)',
                                {'lhs':f'{digest}:function:{lhs}', 'rhs':f'{digest}:function:{rhs}', 'edge':edge_id, 'source':digest})
        row = engine.query_as('MATCH (n:NativeFunction) RETURN count(n) AS functions')['data'][0][0]
        edge_count = engine.query_as('MATCH ()-[r:NativeCall]->() RETURN count(r) AS calls')['data'][0][0]
        assert row == len(functions) and edge_count == len(edges)
        formats = {}
        for fmt in ('rows', 'pandas', 'arrow', 'networkx', 'pyg'):
            query = 'MATCH (a:NativeFunction)-[r:NativeCall]->(b:NativeFunction) RETURN a,r,b'
            try:
                value = engine.query_as(query, fmt)
                formats[fmt] = {'status':'converted', 'columns':value['columns'], 'column_types':value['column_types']}
            except (ImportError, ModuleNotFoundError) as error:
                formats[fmt] = {'status':'dependency_missing', 'error_type':type(error).__name__}
        return {'source_sqlite':str(source), 'source_export_sha256':digest, 'kuzu_store':str(destination),
                'native_function_nodes':row, 'native_call_edges':edge_count, 'formats':formats,
                'limits':'Real native call graph only. Does not reconstruct CFG/DFG or merge existing production/edge/cloud graphs.'}
    finally:
        engine.conn.close()
        engine.db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--kuzu', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.source, args.kuzu)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))
