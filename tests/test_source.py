import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fdbc import source

from . import support


class ToolHomeTests(unittest.TestCase):
    def test_fdb_home_wins(self):
        with mock.patch.dict(os.environ, {'FDB_HOME': 'somewhere-else'}):
            self.assertEqual(source.tool_home(), Path('somewhere-else'))

    def test_default_is_the_user_folder(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('FDB_HOME', None)
            self.assertEqual(source.tool_home(), Path.home() / '.fuck_data_brokers')


class ReadStateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.file = self.home / 'state.json'

    def test_missing_file_says_run_setup(self):
        missing = self.home / 'not-there'
        with self.assertRaisesRegex(source.Problem, 'setup'):
            source.read_state(missing)
        self.assertFalse(missing.exists())

    def test_half_written_file_says_try_again(self):
        for content in (b'{"requests": {', b'', b'[]', b'\xff\xfe\xff'):
            with self.subTest(content=content):
                self.file.write_bytes(content)
                with self.assertRaisesRegex(source.Problem, 'try again'):
                    source.read_state(self.home)

    def test_unreadable_file_says_so(self):
        self.file.write_bytes(b'{}')
        with mock.patch.object(Path, 'read_bytes', side_effect=PermissionError('in use')):
            with self.assertRaisesRegex(source.Problem, 'try again'):
                source.read_state(self.home)

    def test_empty_state(self):
        self.file.write_bytes(b'{}')
        state = source.read_state(self.home)
        self.assertEqual((state['requests'], state['brokers'], state['mail']), ({}, {}, []))

    def test_wrong_types_become_empty(self):
        self.file.write_bytes(b'{"requests": null, "brokers": [], "mail": "x"}')
        state = source.read_state(self.home)
        self.assertEqual((state['requests'], state['brokers'], state['mail']), ({}, {}, []))

    def test_everything_else_is_kept(self):
        self.file.write_bytes(support.FIXTURE.read_bytes())
        self.assertEqual(source.read_state(self.home), support.fixture())

    def test_reading_changes_nothing(self):
        self.file.write_bytes(support.FIXTURE.read_bytes())

        def look():
            return self.file.read_bytes(), self.file.stat().st_mtime_ns, sorted(os.listdir(str(self.home)))

        before = look()
        source.read_state(self.home)
        self.assertEqual(look(), before)


if __name__ == '__main__':
    unittest.main()
