"""Read-only SQLite schema/count inventory; does not seed or reset graph data."""
import argparse
import json
import sqlite3
from pathlib import Path


def inspect(path):
    uri = path.resolve().as_uri() + '?mode=ro'
    with sqlite3.connect(uri, uri=True) as connection:
        connection.execute('PRAGMA query_only=ON')
        tables = []
        for name, ddl in connection.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            identifier = '"' + name.replace('"', '""') + '"'
            columns = connection.execute(f'PRAGMA table_info({identifier})').fetchall()
            count = connection.execute(f'SELECT count(*) FROM {identifier}').fetchone()[0]
            tables.append({'name': name, 'rows': count, 'columns': columns, 'ddl': ddl})
    return {'database': str(path), 'mode': 'read_only', 'bytes': path.stat().st_size, 'tables': tables}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = inspect(args.database)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({t['name']: t['rows'] for t in report['tables']}))
