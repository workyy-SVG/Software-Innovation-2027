import hashlib
import tempfile
import unittest
from pathlib import Path

from inkmind_data import verify_file


class VerifyFileTest(unittest.TestCase):
    def test_accept_known_versions_and_reject_corruption(self):
        def metadata(data):
            return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())

        original = metadata(b'old')
        rebuilt = metadata(b'rebuilt')
        original['variants'] = [rebuilt]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bundle.zip'
            for data, expected in [(b'old', original), (b'rebuilt', rebuilt)]:
                path.write_bytes(data)
                self.assertIs(verify_file(path, original), expected)
            for data in (b'', b'bad', b'rebuilX'):
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    verify_file(path, original)
