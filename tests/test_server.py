import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from fdbc import server
from fdbc.source import Problem


class FakeActions:
    def __init__(self):
        self.done, self.hold = [], None

    def perform(self, name, params):
        if self.hold:
            self.hold.wait(20)
        if name == 'refuse':
            raise Problem('No such thing.')
        if name == 'crash':
            raise RuntimeError('secret detail')
        self.done.append((name, params))
        return {'ok': True, 'said': 'It’s done'}


class ServerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.own = Path(folder.name) / 'own'
        self.actions = FakeActions()
        self.data = mock.Mock(return_value={'rows': ['é']})
        self.server = self.start()

    def start(self, **options):
        made = server.start(self.actions, self.data, lambda: '<!doctype html>the page', self.own, **options)
        self.addCleanup(made.stop)
        self.key = parse_qs(urlsplit(made.url).query)['key'][0]
        self.port = urlsplit(made.url).port
        return made

    def ask(self, method, path, body=None, **headers):
        """Returns (status, text, headers). A header given as None is left out."""
        sent = {'X-Key': self.key, 'Host': '127.0.0.1:%d' % self.port}
        sent.update({name.replace('_', '-'): value for name, value in headers.items()})
        link = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        self.addCleanup(link.close)
        link.putrequest(method, path, skip_host=True)
        body = body.encode('utf-8') if isinstance(body, str) else body
        if body is not None and 'Content-Length' not in sent:
            sent['Content-Length'] = str(len(body))
        for name, value in sent.items():
            if value is not None:
                link.putheader(name, value)
        link.endheaders(body)
        answer = link.getresponse()
        return answer.status, answer.read().decode('utf-8'), answer.headers

    def do(self, name='x', params=None, **headers):
        return self.ask('POST', '/do', json.dumps({'name': name, 'params': params or {}}), **headers)

    # What it does

    def test_page(self):
        status, text, headers = self.ask('GET', '/?key=' + self.key, X_Key=None)
        self.assertEqual((status, text), (200, '<!doctype html>the page'))
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(headers['X-Frame-Options'], 'DENY')
        self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
        self.assertIn("connect-src 'self'", headers['Content-Security-Policy'])

    def test_data(self):
        status, text, _ = self.ask('GET', '/data')
        self.assertEqual((status, json.loads(text)), (200, {'rows': ['é']}))

    def test_data_that_cannot_be_read(self):
        self.data.side_effect = Problem('Try again.')
        self.assertEqual(json.loads(self.ask('GET', '/data')[1]), {'problem': 'Try again.'})

    def test_do(self):
        status, text, _ = self.do('sent', {'items': ['req-1']})
        self.assertEqual((status, json.loads(text)), (200, {'ok': True, 'said': 'It’s done'}))
        self.assertEqual(self.actions.done, [('sent', {'items': ['req-1']})])

    def test_refused_and_crashed_actions_answer_and_the_next_works(self):
        self.assertEqual(json.loads(self.do('refuse')[1]), {'ok': False, 'said': 'No such thing.'})
        status, text, _ = self.do('crash')
        self.assertEqual((status, json.loads(text)['ok']), (200, False))
        self.assertIn('went wrong', text)
        self.assertEqual(self.do()[0], 200)

    def test_unknown_addresses(self):
        for method, path in (('GET', '/state.json'), ('GET', '/../x'), ('POST', '/data'), ('GET', '/do')):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.ask(method, path, '{}' if method == 'POST' else None)[0], 404)

    # Who it answers

    def test_only_this_computer(self):
        self.assertEqual(self.server.address[0], '127.0.0.1')

    def test_the_key_is_needed(self):
        for key in (None, '', 'wrong', self.key + 'x', 'café'.encode('latin-1')):
            with self.subTest(key=key):
                self.assertEqual(self.ask('GET', '/data', X_Key=key)[0], 403)
                self.assertEqual(self.ask('GET', '/alive', X_Key=key)[0], 403)
                self.assertEqual(self.do(X_Key=key)[0], 403)
        for path in ('/', '/?key=', '/?key=wrong'):
            with self.subTest(path=path):
                self.assertEqual(self.ask('GET', path)[0], 403)  # the page itself takes it from the address only
        self.assertEqual(self.actions.done, [])
        self.data.assert_not_called()

    def test_every_run_has_its_own_key(self):
        first = self.key
        self.start()
        self.assertNotEqual(first, self.key)
        self.assertGreaterEqual(len(self.key), 32)

    def test_another_name_for_this_address_is_refused(self):
        for host in ('evil.example.com', 'localhost:%d' % self.port, '127.0.0.1', '127.0.0.1:1', None):
            with self.subTest(host=host):
                self.assertEqual(self.do(Host=host)[0], 403)
                self.assertEqual(self.ask('GET', '/?key=' + self.key, Host=host)[0], 403)
        self.assertEqual(self.actions.done, [])

    def test_other_websites_are_refused(self):
        for origin in ('https://evil.example.com', 'null', 'http://127.0.0.1:1', 'http://localhost:%d' % self.port):
            with self.subTest(origin=origin):
                self.assertEqual(self.do(Origin=origin)[0], 403)
        self.assertEqual(self.do(Sec_Fetch_Site='cross-site')[0], 403)
        self.assertEqual(self.actions.done, [])
        self.assertEqual(self.do(Origin='http://127.0.0.1:%d' % self.port, Sec_Fetch_Site='same-origin')[0], 200)

    def test_no_website_is_given_permission(self):
        status, _, headers = self.ask('OPTIONS', '/do', Origin='https://evil.example.com')
        self.assertGreaterEqual(status, 400)
        self.assertIsNone(headers['Access-Control-Allow-Origin'])

    def test_bad_bodies(self):
        for body in ('', 'x', '[]', '"x"', b'\xff'):
            with self.subTest(body=body):
                self.assertEqual(self.ask('POST', '/do', body)[0], 400)
        for length in ('x', '-1', None):
            with self.subTest(length=length):
                self.assertEqual(self.ask('POST', '/do', b'', Content_Length=length)[0], 400)
        self.assertEqual(self.ask('POST', '/do', b'', Content_Length=str(server.LARGEST + 1))[0], 413)
        self.assertEqual(self.actions.done, [])

    # When it stops

    def alive(self):
        link = socket.create_connection(('127.0.0.1', self.port), timeout=10)
        self.addCleanup(link.close)
        link.sendall(('GET /alive HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nX-Key: %s\r\n\r\n' % (self.port, self.key)).encode('ascii'))
        self.assertIn(b' 200 ', link.recv(1000))
        return link

    def test_stops_after_the_last_tab_closes(self):
        made = self.start(grace=1)
        first, second = self.alive(), self.alive()
        first.close()
        self.assertFalse(made.wait(2.5))
        second.close()
        self.assertTrue(made.wait(8))

    def test_a_refresh_keeps_it_running(self):
        made = self.start(grace=2)
        self.alive().close()
        time.sleep(.5)
        tab = self.alive()
        self.assertFalse(made.wait(3.5))
        tab.close()
        self.assertTrue(made.wait(8))

    def test_stops_when_no_tab_ever_opens(self):
        self.assertTrue(self.start(grace=1, first_wait=1).wait(8))

    def test_never_stops_in_the_middle_of_an_action(self):
        made = self.start(grace=1, first_wait=1)
        self.actions.hold = threading.Event()
        worker = threading.Thread(target=self.do)
        worker.start()
        self.assertFalse(made.wait(3))
        self.actions.hold.set()
        worker.join(10)
        self.assertEqual(len(self.actions.done), 1)
        self.assertTrue(made.wait(8))

    # Starting twice

    def test_a_second_start_finds_the_first(self):
        self.assertEqual(server.find_running(self.own), self.server.url)

    def test_stopped_is_not_found(self):
        self.server.stop()
        self.assertEqual(server.find_running(self.own), '')
        self.assertEqual(list(self.own.iterdir()), [])

    def test_leftovers_are_not_trusted(self):
        file = self.own / 'running.json'
        self.server.stop()
        for content in ('', '[]', '{"url": 5}', '{"url": "http://evil.example.com/?key=x"}', '{"url": "%s"}' % self.server.url, '{"url": "http://127.0.0.1:99999/?key=x"}'):
            with self.subTest(content=content):
                file.write_text(content, encoding='utf-8')
                self.assertEqual(server.find_running(self.own), '')

    def test_stopping_leaves_a_newer_one_alone(self):
        newer = self.start()
        self.server.stop()
        self.assertEqual(server.find_running(self.own), newer.url)

    def test_works_without_a_console(self):
        with mock.patch('sys.stderr', None), mock.patch('sys.stdout', None):  # as under pythonw
            self.assertEqual(self.ask('GET', '/nothing')[0], 404)
            self.assertEqual(self.do('crash')[0], 200)


if __name__ == '__main__':
    unittest.main()
