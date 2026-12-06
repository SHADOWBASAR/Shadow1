import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.indexing.check_index_source_parity import run


class IndexParity(unittest.TestCase):
    def test_revisions_dirty_and_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git', '-C', tmp, *args]).decode().strip()
            git('init', '-q')
            src = r / 'module.py'
            src.write_text('v=1')
            git('add', 'module.py')
            def commit():
                git('-c','user.name=Test','-c','user.email=test@example.invalid','-c','commit.gpgsign=false','commit','-qm','fixture')
            commit()
            doc = {'source_revision': {'commit': git('rev-parse','HEAD'), 'worktree_dirty': False},
                   'symbols_catalog': [{'path': 'module.py'}]}
            idx = r / 'idx.json'
            idx.write_text(json.dumps(doc))
            self.assertTrue(run(r,idx)['revision_check_passed'])
            src.write_text('v=2'); self.assertEqual(run(r,idx)['dirty_now'], ['module.py'])
            git('add','module.py'); commit()
            self.assertEqual(run(r,idx)['changed_since_anchor'], ['module.py'])
            src.unlink(); self.assertEqual(run(r,idx)['missing'], ['module.py'])
            doc['symbols_catalog']=[]; idx.write_text(json.dumps(doc))
            with self.assertRaises(ValueError): run(r,idx)
