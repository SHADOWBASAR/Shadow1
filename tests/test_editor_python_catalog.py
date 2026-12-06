import unittest
from scripts.indexing.build_editor_python_catalog import entry


class EditorCatalog(unittest.TestCase):
    def test_nested_async_and_distinct_bytes(self):
        raw = b'class C:\n async def run(self):\n  def inner(): pass\n'
        self.assertEqual([r[0] for r in entry(raw)['definitions']], ['C','C.run','C.run.inner'])
        self.assertNotEqual(entry(raw)['sha256'], entry(raw+b'\n')['sha256'])

    def test_empty_module_is_not_syntax_error(self):
        self.assertNotIn('error', entry(b'# marker'))
        self.assertIn('error', entry(b'def invalid(:'))
