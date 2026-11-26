"""Fail-closed, local-only BigQuery export -> consumer readback contract.

Do not promote this receipt to cloud parity or evidence beyond an offline E1 prior.
The source export manifest is intentionally not rewritten or used to update stores.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

from scripts.reports.check_bq_export_subset import _comparison, _linked, _unique, _invalid_number

_TABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\Z")
_DIGEST = re.compile(r"[0-9a-fA-F]{64}\Z")


def readback(root: Path, seed: Path, table: str) -> dict:
    """Bind exactly one declared source table to a seed row; reject partial receipts."""
    if not _TABLE.fullmatch(table):
        raise ValueError("invalid table identity")
    import os
    import tempfile
    root, seed = Path(root), Path(seed)
    if '..' in root.parts or '..' in seed.parts:
        raise ValueError("parent traversal rejected")
    if _linked(seed) or not seed.is_file() or seed.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("seed must be a bounded regular file")
    cwd_root = os.path.realpath(os.getcwd())
    repo_root = os.path.realpath(str(Path(__file__).resolve().parents[2]))
    tmp_root = os.path.realpath(tempfile.gettempdir())
    real_root = os.path.realpath(os.fspath(root))
    real_seed = os.path.realpath(os.fspath(seed))
    if not (
        real_root.startswith(cwd_root + os.sep)
        or real_root.startswith(repo_root + os.sep)
        or real_root.startswith(tmp_root + os.sep)
    ) or not (
        real_seed.startswith(cwd_root + os.sep)
        or real_seed.startswith(repo_root + os.sep)
        or real_seed.startswith(tmp_root + os.sep)
    ):
        raise ValueError("paths must stay inside workspace or temp roots")
    report, source_digest, rows = _comparison(root, check_rows=True)
    if (report['missing'] or report['changed'] or report['export_errors'] or
            rows['mismatched'] or rows['unavailable']):
        raise ValueError("source export incomplete or unverified")
    real_manifest = os.path.realpath(os.path.join(real_root, 'MANIFEST.json'))
    if not real_manifest.startswith(real_root + os.sep):
        raise ValueError("invalid manifest path")
    with open(real_manifest, 'rb') as mf:
        raw_manifest = mf.read()
    if hashlib.sha256(raw_manifest).hexdigest() != source_digest:
        raise ValueError("source manifest changed during readback")
    manifest = json.loads(raw_manifest, object_pairs_hook=_unique, parse_constant=_invalid_number)
    record = manifest['bigquery'].get(table)
    if not isinstance(record, dict) or record.get('file') not in report['matched']:
        raise ValueError("requested table absent from verified source")
    name = record['file']
    # A matching filename alone does not bind a dataset.table to its export.
    # The exporter names every table as dataset__table.json.
    if name != table.replace('.', '__', 1) + '.json':
        raise ValueError("export filename does not match table identity")
    path = root / 'bigquery' / name
    with path.open('rb') as stream:
        raw = stream.read(64 * 1024 * 1024 + 1)
    if len(raw) != record['bytes'] or hashlib.sha256(raw).hexdigest() != record['sha256'].lower():
        raise ValueError("source table changed during readback")
    source_rows = json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_number)
    if not isinstance(source_rows, list) or not all(isinstance(row, dict) for row in source_rows):
        raise ValueError("source is not an array of row objects")
    if type(record['rows_exported']) is not int or len(source_rows) != record['rows_exported']:
        raise ValueError("source row count changed")

    with open(real_seed, 'rb') as sf:
        raw_seed = sf.read()
    seed_data = json.loads(raw_seed, object_pairs_hook=_unique, parse_constant=_invalid_number)
    if (not isinstance(seed_data, dict) or seed_data.get('schema_version') != 1 or
            seed_data.get('evidence_tier') != 'E1_OFFLINE_BQ_PRIOR' or
            seed_data.get('ingestion_performed') is not False or
            seed_data.get('consumer') != 'edge_memory/kuzu_cpg_engine.py::ingest_bigquery_and_corpus_vectors' or
            not isinstance(seed_data.get('files'), list)):
        raise ValueError("invalid offline consumer seed")
    matches = [row for row in seed_data['files'] if isinstance(row, dict) and row.get('table') == table]
    if len(matches) != 1:
        raise ValueError("consumer seed lacks unique table")
    row = matches[0]
    provenance = row.get('provenance')
    if (row.get('classification') != 'canonical' or row.get('file') != name or
            row.get('manifest_match') is not True or
            type(row.get('row_count')) is not int or row['row_count'] != len(source_rows) or
            type(row.get('manifest_rows_exported')) is not int or
            row['manifest_rows_exported'] != len(source_rows) or
            not isinstance(row.get('sha256'), str) or not _DIGEST.fullmatch(row['sha256']) or
            row['sha256'].lower() != hashlib.sha256(raw).hexdigest() or
            provenance != {'source': 'data/cloud_results_backup/bigquery',
                           'evidence_tier': 'E1_OFFLINE_BQ_PRIOR'}):
        raise ValueError("consumer seed does not match source")
    return {'schema_version': 1, 'scope': 'offline_source_to_seed', 'table': table,
            'source_manifest_sha256': source_digest,
            'export_sha256': hashlib.sha256(raw).hexdigest(),
            'seed_sha256': hashlib.sha256(raw_seed).hexdigest(),
            'rows_verified': len(source_rows), 'evidence_tier': 'E1_OFFLINE_BQ_PRIOR',
            'ingestion_verified': False, 'cloud_parity_verified': False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='local backup root')
    parser.add_argument('seed', type=Path, help='local offline seed manifest')
    parser.add_argument('table', help='exact dataset.table identity')
    args = parser.parse_args()
    try:
        print(json.dumps(readback(args.root, args.seed, args.table), sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f'Offline readback unavailable: {type(exc).__name__}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
