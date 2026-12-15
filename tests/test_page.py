import http.client
import json
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fdbc import page, server
from fdbc.actions import NAMES

from . import support

REF = 'req-00000003'


class DataTests(unittest.TestCase):
    def test_every_request_is_there(self):
        data = page.data(support.fixture(), {}, support.NOW)
        self.assertEqual(len(data['rows']), 22)
        self.assertEqual((data['totals']['overdue'], data['built']), (6, support.NOW))

    def test_next_letters_and_forms(self):
        following = page.data(support.fixture(), {}, support.NOW)['next']
        self.assertEqual([(item['count'], item['do']) for item in following], [(3, 'letters'), (1, 'forms')])

    def test_letters_and_profile_stay_out(self):
        text = json.dumps(page.data(support.fixture(), {}, support.NOW))
        for private in ('MADE-UP LETTER BODY', 'Avery', 'avery@example.com', 'Sampleville'):
            self.assertNotIn(private, text)

    def test_empty_state(self):
        self.assertEqual(page.data({'requests': {}, 'brokers': {}, 'mail': []}, {}, support.NOW)['rows'], [])


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.template = page.TEMPLATE.read_text(encoding='utf-8')

    def test_nothing_from_outside(self):
        self.assertNotRegex(self.template, r'https?:')

    def test_text_is_never_read_as_html(self):
        self.assertNotRegex(self.template, r'innerHTML|outerHTML|insertAdjacentHTML|document\.write')

    def test_no_policy_of_its_own(self):
        """The program sends one. A second one here without connect-src would block every button."""
        self.assertNotIn('Content-Security-Policy', self.template)

    def test_it_asks_only_for_actions_that_exist(self):
        asked = set(re.findall(r"\bdo: '(\w+)'", self.template))
        self.assertLessEqual({'reply', 'number', 'note_add', 'note_delete'}, asked)
        self.assertLessEqual(asked, set(NAMES))

    def test_logo_is_inside(self):
        text = page.render()
        self.assertEqual(text.count('data:image/png;base64,'), 1)
        self.assertNotIn('{{', text)


class ServedTests(unittest.TestCase):
    """The page and its data, through the program that serves them."""

    def test_page_and_data(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        nasty = '</script><script>alert(1)</script>   {{LOGO}}'
        state = support.fixture()
        state['brokers']['broker-03']['name'] = nasty
        running = server.start(None, lambda: page.data(state, {REF: [{'at': '2026-12-14 23:02', 'text': nasty}]}, support.NOW), page.render, Path(folder.name))
        self.addCleanup(running.stop)
        address = urlsplit(running.url)
        link = http.client.HTTPConnection('127.0.0.1', address.port, timeout=10)
        self.addCleanup(link.close)
        link.request('GET', address.path + '?' + address.query)
        text = link.getresponse().read().decode('utf-8')
        self.assertIn('<title>fdb-console</title>', text)
        self.assertNotIn('Alder Data', text)  # the page itself holds nobody's data: it asks for it with the key
        link = http.client.HTTPConnection('127.0.0.1', address.port, timeout=10)
        self.addCleanup(link.close)
        link.request('GET', '/data', headers={'X-Key': parse_qs(address.query)['key'][0]})
        row = next(row for row in json.loads(link.getresponse().read().decode('utf-8'))['rows'] if row['ref'] == REF)
        self.assertEqual((row['company'], row['notes'][0]['text']), (nasty, nasty))


if __name__ == '__main__':
    unittest.main()
