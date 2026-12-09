import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name('presence.py')


class PresenceCLI(unittest.TestCase):
    def run_cli(self, path, *fields):
        return subprocess.run([sys.executable, str(SCRIPT), str(path), *fields],
                              capture_output=True, text=True, timeout=10)

    def test_classification_and_redaction(self):
        data = {'none': None, 'zero': 0, 'events': 42, 'flag': False, 'yes': True,
                'text': 'PRIVATE', 'float': 1.0, 'negative': -7, 'list': [],
                'object': {'payload': 'PRIVATE'}, 'unselected': 'PRIVATE'}
        fields = [key for key in data if key != 'unselected'] + ['absent']
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'status.json')
            path.write_text(json.dumps(data), encoding='utf-8')
            run = self.run_cli(path, *fields)
        expected = {key: {'state': 'wrong_type'} for key in fields}
        expected.update(none={'state': 'null'}, absent={'state': 'missing'},
                        zero={'state': 'measured_zero', 'count': 0},
                        events={'state': 'measured_positive', 'count': 42})
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout), expected)
        self.assertEqual(run.stderr, '')

    def test_invalid_input_never_echoed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'PRIVATE.json')
            for raw in (None, b'{PRIVATE', b'["PRIVATE"]', b'{"x": NaN}',
                        b'{"x": Infinity}', b'{"x": -Infinity}',
                        b'{"x": 1,"x": 2}', b'{"unselected":[{"a":1,"a":2}]}',
                        br'{"unselected":{"a":1,"\u0061":2}}', b'\xff'):
                with self.subTest(raw=raw):
                    if raw is not None:
                        path.write_bytes(raw)
                    run = self.run_cli(path, 'x')
                    self.assertEqual(run.returncode, 2)
                    self.assertEqual(run.stdout, '')
                    self.assertEqual(run.stderr.strip(),
                                     'Cannot read an unambiguous local JSON status object.')

    def test_typed_only_parent_and_leaf_states(self):
        data = {'s': {'yes': True, 'no': False, 'nil': None, 'count': 9,
                      'zero': 0, 'bad': 'PRIVATE', 'list': [], 'neg': -1,
                      'decimal': 1.0}, 'bq_corpus_vectors_persisted': 0}
        common = {'absent.x': 'parent_missing', 's.absent.x': 'parent_missing',
                  's.nil.x': 'parent_null', 's.list.x': 'parent_wrong_type',
                  's.no.x': 'parent_wrong_type', 's.absent': 'missing',
                  's.nil': 'null', 's.bad': 'wrong_type'}
        flags = dict(common, **{'s.yes': 'true', 's.no': 'false',
                                's.zero': 'wrong_type', 's.count': 'wrong_type'})
        counts = dict(common, **{'s.no': 'wrong_type', 's.yes': 'wrong_type',
                                 's.neg': 'wrong_type', 's.decimal': 'wrong_type'})
        args = []
        expected = {'fields': {}, 'count_paths': {}, 'flag_paths': {}}
        for kind, cases in [('flag', flags), ('count', counts)]:
            for key, state in cases.items():
                args.extend(['--' + kind + '-path', key])
                expected[kind + '_paths'][key] = {'state': state}
        for key, count in [('bq_corpus_vectors_persisted', 0), ('s.count', 9)]:
            args.extend(['--count-path', key])
            expected['count_paths'][key] = {'state': 'measured_positive' if count else 'measured_zero', 'count': count}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'status.json')
            path.write_text(json.dumps(data), encoding='utf-8')
            run = self.run_cli(path, *args)
        self.assertEqual((run.returncode, run.stderr), (0, ''))
        self.assertEqual(json.loads(run.stdout), expected)

    def test_mixed_literal_and_typed_collisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'status.json')
            path.write_text('{"a.b":5,"a":{"b":false},"fields":0}', encoding='utf-8-sig')
            legacy = self.run_cli(path, 'a.b', 'fields')
            mixed = self.run_cli(path, 'a.b', 'fields', '--flag-path', 'a.b', '--count-path', 'a.b')
        literals = {'a.b': {'state': 'measured_positive', 'count': 5},
                    'fields': {'state': 'measured_zero', 'count': 0}}
        self.assertEqual((legacy.returncode, mixed.returncode), (0, 0))
        self.assertEqual(json.loads(legacy.stdout), literals)
        self.assertEqual(json.loads(mixed.stdout), {'fields': literals,
                         'flag_paths': {'a.b': {'state': 'false'}},
                         'count_paths': {'a.b': {'state': 'wrong_type'}}})

    def test_invalid_queries_fail_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'PRIVATE.json')
            path.write_text('{}', encoding='utf-8')
            for args in [(), ('--flag-path', ''), ('--count-path', 'PRIVATE..x')]:
                with self.subTest(args=args):
                    run = self.run_cli(path, *args)
                    self.assertEqual((run.returncode, run.stdout), (2, ''))
                    self.assertNotIn('PRIVATE', run.stderr)


if __name__ == '__main__':
    unittest.main()
