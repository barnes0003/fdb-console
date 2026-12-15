import contextlib
import http.client
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import fdb_console
from fdbc import server, store
from fdbc.source import Problem

from . import support


def read_data(url):
    """What the page at this address would get."""
    parts = urlsplit(url)
    link = http.client.HTTPConnection('127.0.0.1', parts.port, timeout=10)
    try:
        link.request('GET', '/data', headers={'X-Key': parse_qs(parts.query)['key'][0]})
        return json.loads(link.getresponse().read().decode('utf-8'))
    finally:
        link.close()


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
        # Nothing here may reach the real files, the real browser, the real desktop or a real question.
        for patch in (mock.patch.dict(os.environ, {'FDB_HOME': str(self.home)}), mock.patch('fdbc.store.own_home', return_value=self.own)):
            patch.start()
            self.addCleanup(patch.stop)
        self.open = self.patch('webbrowser.open', side_effect=self.visit)
        self.input = self.patch('builtins.input', return_value=str(self.launcher))
        self.terminal = self.patch('fdb_console.has_terminal', return_value=True)
        self.make = self.patch('fdbc.shortcut.make', return_value='the desktop')
        self.started, start = [], server.start
        self.patch('fdbc.server.start', side_effect=lambda *args, **options: self.started.append(start(*args, **options)) or self.started[-1])
        self.seen = []

    def patch(self, name, **options):
        patch = mock.patch(name, **options)
        self.addCleanup(patch.stop)
        return patch.start()

    def visit(self, url):
        """Stands in for the browser: looks at the page's data once, then closes the dashboard."""
        self.seen.append(read_data(url))
        self.started[-1].stop()
        return True

    def run_it(self, *args):
        """Run one command. Returns (exit code, what it printed)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fdb_console.main(list(args))
        return code, out.getvalue()

    def test_opens_the_dashboard_until_it_stops(self):
        code, said = self.run_it()
        self.assertEqual((code, len(self.seen[0]['rows'])), (0, 22))
        self.open.assert_called_once_with(self.started[0].url)
        self.assertIn('open in your browser', said)

    def test_notes_are_shown(self):
        store.write_file(self.own / 'notes.json', json.dumps({'req-00000003': [{'at': '2026-12-14 23:02', 'text': 'hello'}]}))
        self.run_it()
        self.assertEqual([row['notes'][0]['text'] for row in self.seen[0]['rows'] if row['notes']], ['hello'])

    def test_a_second_start_opens_the_first(self):
        store.save_launcher(self.own, str(self.launcher))
        first = server.start(None, lambda: {'first': True}, lambda: '', self.own)
        self.addCleanup(first.stop)
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.seen, [{'first': True}])
        self.assertEqual(len(self.started), 1)

    def test_ctrl_c_stops_it(self):
        self.open.side_effect = KeyboardInterrupt
        self.assertEqual(self.run_it()[0], 0)
        self.assertTrue(self.started[0].wait(0))

    def test_no_browser(self):
        def none(url):
            self.started[-1].stop()
            return False
        self.open.side_effect = none
        said = self.run_it()[1]
        self.assertIn(self.started[0].url, said)

    def test_the_old_saved_page_is_removed(self):
        self.own.mkdir()
        old = self.own / 'dashboard.html'
        old.write_text('real data', encoding='utf-8')
        self.run_it()
        self.assertFalse(old.exists())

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
        self.assertEqual(self.started, [])

    def test_from_the_icon_the_page_says_the_tool_is_missing_and_finds_it_later(self):
        self.terminal.return_value = False

        def visit(url):
            self.seen.append(read_data(url))
            store.save_launcher(self.own, str(self.launcher))
            return self.visit(url)
        self.open.side_effect = visit
        self.assertEqual(self.run_it()[0], 0)
        self.input.assert_not_called()
        self.assertIn('where the f-ck_data_brokers tool is', self.seen[0]['problem'])
        self.assertEqual(len(self.seen[1]['rows']), 22)

    def test_missing_state_is_said_on_the_page(self):
        self.state.unlink()
        self.run_it()
        self.assertIn('setup', self.seen[0]['problem'])

    def test_icon(self):
        code, said = self.run_it('icon')
        self.assertEqual(code, 0)
        self.assertIn('the desktop', said)
        self.assertEqual(self.make.call_args[0][0], Path(fdb_console.__file__).resolve())
        self.assertEqual(self.input.call_count, 1)  # asked here, because the icon has nowhere to ask
        self.assertEqual(self.started, [])

    def test_icon_that_fails(self):
        self.make.side_effect = Problem('No desktop.')
        self.assertEqual(self.run_it('icon'), (1, 'Where is the f-ck_data_brokers tool?\nNo desktop.\n'))

    def test_without_a_console_problems_get_a_window(self):
        box = self.patch('fdb_console.message_box')
        self.terminal.return_value = False
        for trouble, words in ((Problem('Not today.'), 'Not today.'), (RuntimeError('odd'), 'RuntimeError')):
            with self.subTest(trouble=trouble), mock.patch('fdbc.server.start', side_effect=trouble), mock.patch('sys.stdout', None):
                self.assertEqual(fdb_console.main([]), 1)
                self.assertIn(words, box.call_args[0][0])

    def test_the_tools_folder_is_never_changed(self):
        def look():
            return self.state.read_bytes(), self.state.stat().st_mtime_ns, os.listdir(str(self.home))

        before = look()
        self.run_it()
        self.assertEqual(look(), before)


if __name__ == '__main__':
    unittest.main()
