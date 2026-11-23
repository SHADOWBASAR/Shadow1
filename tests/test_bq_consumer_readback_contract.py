"""Synthetic source->consumer readback; never touches production data or cloud."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.reports.check_bq_consumer_readback import readback

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/reports/check_bq_consumer_readback.py'
TABLE = 'fixture_dataset.fixture_table'


def fixture(tmp_path):
    root = tmp_path / 'backup'
    directory = root / 'bigquery'
    directory.mkdir(parents=True)
    raw = b'[{"id":1},{"id":2}]'
    name = 'fixture_dataset__fixture_table.json'
    (directory / name).write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    record = {'file': name, 'bytes': len(raw), 'sha256': digest, 'rows_exported': 2}
    (root / 'MANIFEST.json').write_text(json.dumps({'bigquery': {TABLE: record}}))
    seed = tmp_path / 'seed.json'
    seed_row = {'table': TABLE, 'classification': 'canonical', 'file': name,
                'manifest_match': True, 'row_count': 2, 'manifest_rows_exported': 2,
                'sha256': digest, 'provenance': {'source': 'data/cloud_results_backup/bigquery',
                'evidence_tier': 'E1_OFFLINE_BQ_PRIOR'}}
    seed.write_text(json.dumps({'schema_version': 1, 'evidence_tier': 'E1_OFFLINE_BQ_PRIOR',
                    'consumer': 'edge_memory/kuzu_cpg_engine.py::ingest_bigquery_and_corpus_vectors',
                    'ingestion_performed': False, 'files': [seed_row]}))
    return root, seed, record, seed_row


def test_positive_receipt_binds_source_and_seed_without_claiming_cloud_or_ingestion(tmp_path):
    root, seed, record, _ = fixture(tmp_path)
    receipt = readback(root, seed, TABLE)
    assert receipt == {'schema_version': 1, 'scope': 'offline_source_to_seed', 'table': TABLE,
        'source_manifest_sha256': hashlib.sha256((root / 'MANIFEST.json').read_bytes()).hexdigest(),
        'export_sha256': record['sha256'], 'seed_sha256': hashlib.sha256(seed.read_bytes()).hexdigest(),
        'rows_verified': 2, 'evidence_tier': 'E1_OFFLINE_BQ_PRIOR',
        'ingestion_verified': False, 'cloud_parity_verified': False}
    assert json.loads(seed.read_bytes())['ingestion_performed'] is False


@pytest.mark.parametrize('change', ['wrong_table', 'missing_source', 'tampered_source', 'wrong_count',
                                      'forged_digest', 'wrong_provenance', 'false_ingestion',
                                      'duplicate_seed', 'manifest_error', 'nonobject_rows', 'nonstandard_json'])
def test_mismatch_fails_closed(tmp_path, change):
    root, seed, record, row = fixture(tmp_path)
    payload = json.loads(seed.read_text())
    manifest = json.loads((root / 'MANIFEST.json').read_text())
    seed_row = payload['files'][0]
    if change == 'wrong_table':
        seed_row['table'] = 'fixture_dataset.other'
    elif change == 'missing_source':
        (root / 'bigquery' / record['file']).unlink()
    elif change == 'tampered_source':
        (root / 'bigquery' / record['file']).write_bytes(b'[{"id":1},{"id":9}]')
    elif change == 'wrong_count':
        seed_row['row_count'] = 3
    elif change == 'forged_digest':
        seed_row['sha256'] = '0' * 64
    elif change == 'wrong_provenance':
        seed_row['provenance']['evidence_tier'] = 'E2'
    elif change == 'false_ingestion':
        payload['ingestion_performed'] = True
    elif change == 'duplicate_seed':
        payload['files'].append(dict(seed_row))
    elif change == 'manifest_error':
        manifest['bigquery']['failed.table'] = {'error': 'unavailable', 'rows_exported': 0}
    elif change == 'nonobject_rows':
        raw = b'[1,2]'
        (root / 'bigquery' / record['file']).write_bytes(raw)
        record.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        seed_row['sha256'] = record['sha256']
    elif change == 'nonstandard_json':
        raw = b'[NaN]'
        (root / 'bigquery' / record['file']).write_bytes(raw)
        record.update(bytes=len(raw), rows_exported=1, sha256=hashlib.sha256(raw).hexdigest())
        seed_row.update(sha256=record['sha256'], row_count=1, manifest_rows_exported=1)
    (root / 'MANIFEST.json').write_text(json.dumps(manifest))
    seed.write_text(json.dumps(payload))
    with pytest.raises((ValueError, TypeError, KeyError)):
        readback(root, seed, TABLE)
    cli = subprocess.run([sys.executable, '-m', 'scripts.reports.check_bq_consumer_readback',
                          str(root), str(seed), TABLE], cwd=SCRIPT.parents[2], capture_output=True,
                          text=True, timeout=15)
    assert cli.returncode == 2 and cli.stdout == ''
    assert str(tmp_path) not in cli.stderr


def test_missing_seed_and_invalid_table_have_no_receipt(tmp_path):
    root, seed, _, _ = fixture(tmp_path)
    seed.unlink()
    for table in (TABLE, '../fixture'):
        with pytest.raises((OSError, ValueError)):
            readback(root, seed, table)


def test_valid_bytes_under_wrong_table_filename_do_not_claim_identity(tmp_path):
    root, seed, record, _ = fixture(tmp_path)
    old_name = record['file']
    other_name = 'another_dataset__another_table.json'
    (root / 'bigquery' / old_name).rename(root / 'bigquery' / other_name)
    manifest = json.loads((root / 'MANIFEST.json').read_text())
    manifest['bigquery'][TABLE]['file'] = other_name
    (root / 'MANIFEST.json').write_text(json.dumps(manifest))
    payload = json.loads(seed.read_text())
    payload['files'][0]['file'] = other_name
    seed.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match='table identity'):
        readback(root, seed, TABLE)
