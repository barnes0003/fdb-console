import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fdb_console

from . import support

REF = 'req-00000003'


class CliTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        top = Path(folder.name)
        self.home, self.own = top / 'tool data', top / 'own'
        self.home.mkdir()
        self.state = self.home / 'state.json'
        self.state.write_bytes(support.FIXTURE.read_bytes())
        self.launcher = top / 'fuck_data_brokers.py'
        self.launcher.write_text('', encoding='utf-8')
        self.page = self.own / 'dashboard.html'
        # Nothing here may reach the real files, the real browser or a real question.
        for patch in (mock.patch.dict(os.environ, {'FDB_HOME': str(self.home)}), mock.patch('fdbc.store.own_home', return_value=self.own)):
            patch.start()
            self.addCleanup(patch.stop)
        self.open = self.patch('webbrowser.open', return_value=True)
        self.input = self.patch('builtins.input', return_value=str(self.launcher))
        self.terminal = self.patch('fdb_console.has_terminal', return_value=True)

    def patch(self, name, **options):
        patch = mock.patch(name, **options)
        self.addCleanup(patch.stop)
        return patch.start()

    def run_it(self, *args):
        """Run one command. Returns (exit code, what it printed)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fdb_console.main(list(args))
        return code, out.getvalue()

    def rows(self):
        found = re.search(r'id="data">(.*?)</script>', self.page.read_text(encoding='utf-8'), re.S)
        return {row['ref']: row for row in json.loads(found.group(1))['rows']}

    def notes(self):
        return [note['text'] for note in self.rows()[REF]['notes']]

    def test_build_writes_the_page_and_opens_it(self):
        code, said = self.run_it()
        self.assertEqual(code, 0)
        self.assertEqual(len(self.rows()), 22)
        self.open.assert_called_once_with(self.page.as_uri())
        self.assertIn(str(self.page), said)

    def test_no_open(self):
        for args in (['--no-open'], ['--no-open', 'note', REF, 'x'], ['note', REF, 'y', '--no-open']):
            with self.subTest(args=args):
                self.assertEqual(self.run_it(*args)[0], 0)
        self.open.assert_not_called()

    def test_asks_for_the_tool_once(self):
        self.run_it()
        self.run_it()
        self.assertEqual(self.input.call_count, 1)

    def test_bad_answer_asks_again(self):
        self.input.side_effect = ['nowhere', str(self.launcher)]
        code, said = self.run_it()
        self.assertEqual((code, self.input.call_count), (0, 2))
        self.assertIn('There is no fuck_data_brokers.py there', said)

    def test_stopping_at_the_question(self):
        for stop in (EOFError, KeyboardInterrupt):
            with self.subTest(stop=stop.__name__):
                self.input.side_effect = stop
                self.assertEqual(self.run_it()[0], 1)
        self.assertFalse(self.page.exists())

    def test_schedule_without_a_saved_tool_stops(self):
        self.terminal.return_value = False
        code, said = self.run_it('--no-open')
        self.assertEqual(code, 1)
        self.assertIn('Run it once', said)
        self.input.assert_not_called()

    def test_schedule_with_a_saved_tool_works(self):
        self.run_it()
        self.terminal.return_value = False
        self.assertEqual(self.run_it('--no-open')[0], 0)

    def test_typed_note_is_kept_as_typed(self):
        code, said = self.run_it('note', REF, 'it%27s 100% done')
        self.assertEqual((code, self.notes()), (0, ['it%27s 100% done']))
        self.assertIn('Note saved', said)

    def test_typed_note_without_quotes(self):
        self.run_it('note', REF, 'form', 'submitted', 'today')
        self.assertEqual(self.notes(), ['form submitted today'])

    def test_copied_note_is_decoded(self):
        self.run_it('note', REF, '--enc', 'He said %22it%27s gone%22 %E2%80%93 100%25 %245 C:%5C%0Asecond')
        self.assertEqual(self.notes(), ['He said "it\'s gone" \u2013 100% $5 C:\\\nsecond'])

    def test_refused_notes(self):
        for args, why in ((['note', 'req-nope', 'x'], 'No request'), (['note', REF], 'empty'), (['note', REF, 'x', '--enc', 'y'], 'one way')):
            with self.subTest(args=args):
                code, said = self.run_it(*args)
                self.assertEqual(code, 1)
                self.assertIn(why, said)
        self.assertFalse((self.own / 'notes.json').exists())

    def test_missing_state_says_run_setup(self):
        self.state.unlink()
        code, said = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn('setup', said)
        self.assertNotIn('Traceback', said)

    def test_the_tools_folder_is_never_changed(self):
        def look():
            return self.state.read_bytes(), self.state.stat().st_mtime_ns, os.listdir(str(self.home))

        before = look()
        self.run_it()
        self.run_it('note', REF, 'hello')
        self.assertEqual(look(), before)


if __name__ == '__main__':
    unittest.main()
