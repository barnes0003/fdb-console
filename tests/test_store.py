import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from fdbc import store
from fdbc.commands import Commands
from fdbc.rows import build_rows
from fdbc.source import Problem

from . import support

REF = 'req-00000003'
WHEN = datetime(2026, 12, 14, 23, 2)


class StoreCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.home = self.top / 'own'  # not there yet, as on a first run
        self.state = support.fixture()


class NoteTests(StoreCase):
    def add(self, text, when=WHEN, ref=REF):
        store.add_note(self.home, self.state, ref, text, when)

    def test_own_home_is_in_the_user_folder(self):
        self.assertEqual(store.own_home(), Path.home() / '.fdb-console')

    def test_no_notes_yet(self):
        self.assertEqual(store.load_notes(self.home), {})
        self.assertFalse(self.home.exists())

    def test_add_then_load(self):
        self.add('  moved to their form\n')
        self.assertEqual(store.load_notes(self.home), {REF: [{'at': '2026-12-14 23:02', 'text': 'moved to their form'}]})

    def test_awkward_text_survives(self):
        text = 'He said "it\'s \u2019gone\u2019" \u2013 100% $5 C:\\ `x`\nsecond line'
        self.add(text)
        self.assertEqual(store.load_notes(self.home)[REF][0]['text'], text)

    def test_rows_show_them_newest_first(self):
        self.add('first')
        self.add('same minute')
        self.add('next day', datetime(2026, 12, 15, 8, 0))
        rows = build_rows(self.state, store.load_notes(self.home), Commands('t', 's', self.top), support.NOW)
        notes = next(row['notes'] for row in rows if row['ref'] == REF)
        self.assertEqual([note['text'] for note in notes], ['next day', 'same minute', 'first'])

    def test_unknown_reference_is_refused(self):
        with self.assertRaisesRegex(Problem, 'req-nope'):
            self.add('hello', ref='req-nope')
        self.assertFalse(self.home.exists())

    def test_blank_note_is_refused(self):
        with self.assertRaisesRegex(Problem, 'empty'):
            self.add(' \n ')
        self.assertFalse(self.home.exists())

    def test_delete_takes_one_note(self):
        for text in ('keep', 'twice', 'twice'):
            self.add(text)
        store.delete_note(self.home, REF, '2026-12-14 23:02', 'twice')
        self.assertEqual([note['text'] for note in store.load_notes(self.home)[REF]], ['keep', 'twice'])

    def test_deleting_the_last_note_drops_the_request(self):
        self.add('only')
        store.delete_note(self.home, REF, '2026-12-14 23:02', 'only')
        self.assertEqual(store.load_notes(self.home), {})

    def test_deleting_a_note_that_is_gone(self):
        self.add('here')
        for ref, at, text in ((REF, '2026-12-14 23:02', 'other'), (REF, None, 'here'), ('req-nope', '2026-12-14 23:02', 'here')):
            with self.subTest(ref=ref, at=at, text=text):
                with self.assertRaisesRegex(Problem, 'not there'):
                    store.delete_note(self.home, ref, at, text)
        self.assertEqual(len(store.load_notes(self.home)[REF]), 1)

    def test_damaged_notes_are_left_alone(self):
        self.home.mkdir()
        file = self.home / 'notes.json'
        for content in (b'{"req-00000003": [', b'', b'[]', b'{"req-00000003": "x"}', b'\xff\xfe'):
            with self.subTest(content=content):
                file.write_bytes(content)
                with self.assertRaisesRegex(Problem, 'notes.json'):
                    store.load_notes(self.home)
                with self.assertRaises(Problem):
                    self.add('new')
                self.assertEqual(file.read_bytes(), content)

    def test_failed_save_keeps_the_old_notes(self):
        self.add('old')
        before = (self.home / 'notes.json').read_bytes()
        with mock.patch.object(os, 'replace', side_effect=PermissionError('in use')):
            with self.assertRaisesRegex(Problem, 'not saved'):
                self.add('new')
        self.assertEqual((self.home / 'notes.json').read_bytes(), before)
        self.assertEqual(os.listdir(str(self.home)), ['notes.json'])


class LauncherTests(StoreCase):
    def setUp(self):
        super().setUp()
        self.folder = self.top / 'the tool'
        self.folder.mkdir()
        self.file = self.folder / 'fuck_data_brokers.py'
        self.file.write_text('', encoding='utf-8')

    def test_nothing_saved(self):
        self.assertEqual(store.load_launcher(self.home), '')
        self.assertFalse(self.home.exists())

    def test_file_quoted_file_and_folder_are_accepted(self):
        for answer in (str(self.file), '  "' + str(self.file) + '" ', "'" + str(self.file) + "'", str(self.folder)):
            with self.subTest(answer=answer):
                self.assertEqual(store.save_launcher(self.home, answer), str(self.file))
                self.assertEqual(store.load_launcher(self.home), str(self.file))

    def test_wrong_answers_are_refused(self):
        other = self.folder / 'other.py'
        other.write_text('', encoding='utf-8')
        for answer in ('', '""', str(self.top), str(self.top / 'nope.py'), str(other)):
            with self.subTest(answer=answer):
                with self.assertRaisesRegex(Problem, 'fuck_data_brokers.py'):
                    store.save_launcher(self.home, answer)
        self.assertFalse(self.home.exists())

    def test_tool_that_moved_counts_as_not_saved(self):
        store.save_launcher(self.home, str(self.file))
        self.file.unlink()
        self.assertEqual(store.load_launcher(self.home), '')

    def test_damaged_settings_count_as_not_saved(self):
        self.home.mkdir()
        for content in (b'{', b'[]', b'{"launcher": 5}'):
            with self.subTest(content=content):
                (self.home / 'settings.json').write_bytes(content)
                self.assertEqual(store.load_launcher(self.home), '')


if __name__ == '__main__':
    unittest.main()
