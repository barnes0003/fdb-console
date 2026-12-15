import unittest
from pathlib import Path

from fdbc.commands import Commands, ps_quote, with_commands


class QuoteTests(unittest.TestCase):
    def test_plain_text_is_wrapped(self):
        self.assertEqual(ps_quote('C:\\my tools\\$x `y'), "'C:\\my tools\\$x `y'")

    def test_every_quote_powershell_accepts_is_doubled(self):
        for mark in "'\u2018\u2019\u201a\u201b":
            with self.subTest(mark=mark):
                self.assertEqual(ps_quote('a' + mark + 'b'), "'a" + mark * 2 + "b'")


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.cmds = Commands("C:\\it's $here\\fuck_data_brokers.py", 'C:\\my apps\\fdb_console.py', Path('tool-home'))

    def test_tool_command_has_the_full_path(self):
        self.assertEqual(self.cmds.tool('chase'), "python 'C:\\it''s $here\\fuck_data_brokers.py' chase")

    def test_references_stay_unquoted(self):
        self.assertTrue(self.cmds.tool('sent', 'req-1a2b3c4d:answer-wants_id').endswith(' sent req-1a2b3c4d:answer-wants_id'))

    def test_anything_odd_is_quoted(self):
        self.assertTrue(self.cmds.tool('sent', 'x; del y').endswith(" sent 'x; del y'"))

    def test_open_page(self):
        self.assertEqual(self.cmds.open_page('send.html'), "Invoke-Item '" + str(Path('tool-home') / 'outbox' / 'send.html') + "'")

    def test_note_prefix(self):
        self.assertEqual(self.cmds.note_prefix, "python 'C:\\my apps\\fdb_console.py' note")

    def test_buttons_become_commands(self):
        asked = [('open', {'page': 'send'}, self.cmds.open_page('send.html')), ('chase', {}, self.cmds.tool('chase')),
                 ('sent', {'items': ['req-1:reminder']}, self.cmds.tool('sent', 'req-1:reminder')), ('noid', {'ref': 'req-1'}, self.cmds.tool('noid', 'req-1'))]
        rows = [{'ref': 'req-1', 'action': {'why': 'x', 'buttons': [{'label': 'Go', 'do': do, 'params': params} for do, params, _ in asked]}}, {'ref': 'req-2', 'action': None}]
        made = with_commands(rows, self.cmds)
        self.assertEqual(made[0]['action'], {'why': 'x', 'commands': [{'label': 'Go', 'command': command} for _, _, command in asked]})
        self.assertIsNone(made[1]['action'])


if __name__ == '__main__':
    unittest.main()
