"""Fixture only: Python peer -> Rust arithmetic receipt -> SQLite readback."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import unittest
from tempfile import TemporaryDirectory


class ReceiptRoundTrip(unittest.TestCase):
    def test_python_peer_rust_client_and_persisted_disposition(self):
        rustc = shutil.which('rustc')
        if not rustc:
            self.skipTest('rustc required for the cross-process reference')
        src = Path(__file__).parent / 'fixtures/defref_20261122/receipt.rs'
        cases = [(b'OK 5\n', 0, 'accepted:5'), (b'REJECT policy\n', 1, 'rejected'),
                 (b'', 2, 'transport_error'), (b'OK 4\n', 3, 'invalid'),
                 (b'REJECT partial', 2, 'transport_error')]
        with TemporaryDirectory() as tmp:
            exe = Path(tmp) / ('client.exe' if sys.platform == 'win32' else 'client')
            subprocess.run([rustc, '--edition=2021', str(src), '-o', str(exe)], check=True, timeout=90)
            db = Path(tmp) / 'receipts.sqlite'
            with closing(sqlite3.connect(db)) as writer, writer:
                writer.execute('CREATE TABLE receipts (id INTEGER PRIMARY KEY, code INTEGER, disposition TEXT)')
                for i, (reply, code, disposition) in enumerate(cases):
                    with self.subTest(case=i), socket.socket() as listener:
                        listener.bind(('127.0.0.1', 0)); listener.listen(1); listener.settimeout(5)

                        def serve():
                            peer, _ = listener.accept()
                            with peer, peer.makefile('rb') as stream:
                                peer.settimeout(5)
                                request = stream.readline(64)
                                peer.sendall(reply)
                                return request

                        with ThreadPoolExecutor(max_workers=1) as pool:
                            observed = pool.submit(serve)
                            run = subprocess.run([str(exe), str(listener.getsockname()[1])], capture_output=True,
                                                 text=True, timeout=10)
                            self.assertEqual(observed.result(timeout=5), b'ADD 2 3\n')
                        self.assertEqual((run.returncode, run.stdout.strip()), (code, disposition))
                        writer.execute('INSERT INTO receipts VALUES (?,?,?)', (i, run.returncode, run.stdout.strip()))
            with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as reader:
                rows = reader.execute('SELECT id, code, disposition FROM receipts ORDER BY id').fetchall()
                self.assertEqual(rows, [(i, code, label) for i, (_, code, label) in enumerate(cases)])
