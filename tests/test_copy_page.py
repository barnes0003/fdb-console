import json
import re
import unittest
from datetime import datetime
from pathlib import Path

from fdbc import copy_page
from fdbc.commands import Commands, with_commands
from fdbc.rows import build_rows, totals

from . import support

CMDS = Commands('C:\\tools\\fuck_data_brokers.py', 'C:\\apps\\fdb_console.py', Path('home'))


def render(state, notes=None):
    rows = with_commands(build_rows(state, notes or {}, support.NOW), CMDS)
    return copy_page.render(rows, totals(state, rows), CMDS, datetime.fromtimestamp(support.NOW))


def data_in(text):
    return json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', text, re.S).group(1))


class CopyPageTests(unittest.TestCase):
    def test_every_request_is_in_the_page(self):
        data = data_in(render(support.fixture()))
        self.assertEqual(len(data['rows']), 22)
        self.assertEqual((data['totals']['overdue'], data['built']), (6, support.NOW))
        self.assertEqual(data['note_prefix'], CMDS.note_prefix)

    def test_next_letters_and_forms(self):
        following = data_in(render(support.fixture()))['next']
        self.assertEqual([(item['count'], item['command']) for item in following], [(3, CMDS.tool('letters')), (1, CMDS.tool('forms'))])

    def test_nothing_from_outside(self):
        template = copy_page.TEMPLATE.read_text(encoding='utf-8')
        self.assertNotRegex(template, r'https?:')
        self.assertNotIn('innerHTML', template)
        self.assertIn("default-src 'none'", template)

    def test_hostile_text_stays_text(self):
        nasty = '</script><script>alert(1)</script><!-- & \u2028 {{DATA}} {{LOGO}}'
        state = support.fixture()
        state['brokers']['broker-03']['name'] = nasty
        state['requests']['req-00000003']['log'] = [nasty]
        text = render(state, {'req-00000003': [{'at': '2026-12-14 23:02', 'text': nasty}]})
        self.assertEqual(text.count('</script>'), copy_page.TEMPLATE.read_text(encoding='utf-8').count('</script>'))
        row = next(row for row in data_in(text)['rows'] if row['ref'] == 'req-00000003')
        self.assertEqual((row['company'], row['log'], row['notes'][0]['text']), (nasty, [nasty], nasty))

    def test_letters_and_profile_stay_out(self):
        text = render(support.fixture())
        for private in ('MADE-UP LETTER BODY', 'Avery', 'avery@example.com', 'Sampleville'):
            self.assertNotIn(private, text)

    def test_logo_is_inside(self):
        text = render(support.fixture())
        self.assertEqual(text.count('data:image/png;base64,'), 1)
        self.assertNotIn('{{', text)

    def test_empty_state(self):
        self.assertEqual(data_in(render({'requests': {}, 'brokers': {}, 'mail': []}))['rows'], [])


if __name__ == '__main__':
    unittest.main()
