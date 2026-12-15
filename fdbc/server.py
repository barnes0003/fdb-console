"""The small program behind the page. It answers this computer only, and only the page it opened itself.

Three locks, because any website open in the same browser can send requests to this address:
the key, made new for every run; the Host, so no other name can be pointed here; and the Origin, so no other site can post."""

import hmac
import http.client
import json
import re
import secrets
import select
import socket
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import store
from .source import Problem

HOST = '127.0.0.1'
LARGEST = 2 * 1024 * 1024  # bytes in one request: room for any reply a broker writes
RUNNING = 'running.json'

HEADERS = {
    'Cache-Control': 'no-store',
    'Referrer-Policy': 'same-origin',
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Content-Security-Policy': "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                               "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
}


class Refused(Exception):
    """A request that gets a status and nothing else."""


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *args):
        pass  # started from the desktop icon there is no console, and writing to one that is not there is an error

    def answer(self, status, body=b'', kind='text/plain'):
        self.send_response(status)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def answer_json(self, value):
        self.answer(200, json.dumps(value, ensure_ascii=False).encode('utf-8', 'replace'), 'application/json')

    def check(self, key):
        """Let in only the page this run opened."""
        here = '%s:%d' % self.server.server_address
        good_key = hmac.compare_digest(str(key or '').encode('utf-8', 'replace'), self.server.key.encode('ascii'))
        if not good_key or self.headers.get('Host') != here or self.headers.get('Origin') not in (None, 'http://' + here):
            raise Refused(403)
        if self.command == 'POST' and self.headers.get('Sec-Fetch-Site') not in (None, 'same-origin'):
            raise Refused(403)

    def do_GET(self):
        try:
            path = urlsplit(self.path)
            if path.path == '/':
                self.check(parse_qs(path.query).get('key', [''])[0])
                self.answer(200, self.server.page().encode('utf-8', 'replace'), 'text/html')
            elif path.path in ('/data', '/alive', '/here'):
                self.check(self.headers.get('X-Key'))
                {'/data': self.data, '/alive': self.alive, '/here': self.answer_here}[path.path]()
            else:
                raise Refused(404)
        except Refused as refused:
            self.answer(refused.args[0])

    def do_POST(self):
        try:
            # Read before anything is refused: closing on unread bytes can lose the answer on Windows.
            body = self.body()
            if urlsplit(self.path).path != '/do':
                raise Refused(404)
            self.check(self.headers.get('X-Key'))
            try:
                asked = json.loads(body.decode('utf-8'))
            except ValueError:
                asked = None
            if not isinstance(asked, dict):
                raise Refused(400)
            self.answer_json(self.server.do(asked.get('name'), asked.get('params')))
        except Refused as refused:
            self.answer(refused.args[0])

    def body(self):
        length = self.headers.get('Content-Length') or ''
        if not re.fullmatch(r'[0-9]{1,12}', length):
            raise Refused(400)
        if int(length) > LARGEST:
            raise Refused(413)
        return self.rfile.read(int(length))

    def data(self):
        try:
            self.answer_json(self.server.read_data())
        except Problem as problem:
            self.answer_json({'problem': str(problem)})

    def answer_here(self):
        self.answer(200, b'fdb-console')

    def alive(self):
        """Held open for as long as the tab is: how this program knows when it is no longer needed."""
        self.send_response(200)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header('Content-Type', 'text/plain')
        self.end_headers()
        self.wfile.write(b'.')
        self.server.tab(+1)
        try:
            while not self.server.over.is_set():
                # The page sends nothing more, so anything to read here is the connection closing.
                if select.select([self.connection], [], [], .5)[0] and not self.connection.recv(1024):
                    break
        except OSError:
            pass
        finally:
            self.server.tab(-1)
            self.close_connection = True


class Listener(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows "reuse" would let another program take the same port

    def __init__(self, actions, read_data, page, grace, first_wait):
        self.key = secrets.token_urlsafe(32)
        self.actions, self.read_data, self.page = actions, read_data, page
        self.grace, self.tabs, self.busy, self.over, self.lock = grace, 0, 0, threading.Event(), threading.Lock()
        self.until = time.monotonic() + first_wait  # when to stop, unless a tab opens first
        super().__init__((HOST, 0), Handler)

    def handle_error(self, request, client_address):
        pass  # a tab that closed in the middle of an answer; and there may be no console to say it on

    def tab(self, change):
        with self.lock:
            self.tabs += change
            self.until = time.monotonic() + self.grace

    def do(self, name, params):
        with self.lock:
            self.busy += 1
        try:
            return self.actions.perform(name, params)
        except Problem as problem:
            return {'ok': False, 'said': str(problem)}
        except Exception as problem:  # whatever it was, the page gets an answer and the next button works
            return {'ok': False, 'said': 'Something went wrong in fdb-console (' + type(problem).__name__ + '). Refresh the page to see where things stand.'}
        finally:
            with self.lock:
                self.busy -= 1
                self.until = max(self.until, time.monotonic() + self.grace)

    def not_needed(self):
        with self.lock:
            return not self.tabs and not self.busy and time.monotonic() > self.until


class Server:
    """One run of the program. `url` opens its page."""

    def __init__(self, listener, own):
        self.listener, self.file = listener, Path(own) / RUNNING
        self.address = listener.server_address
        self.url = 'http://%s:%d/?key=%s' % (self.address + (listener.key,))
        self.ending = threading.Lock()
        store.write_file(self.file, json.dumps({'url': self.url}))
        threading.Thread(target=listener.serve_forever, kwargs={'poll_interval': .2}, daemon=True).start()
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        while not self.listener.over.wait(.3):
            if self.listener.not_needed():
                self.stop()

    def wait(self, seconds=None):
        """Until it has stopped. Returns False when `seconds` ran out first."""
        return self.listener.over.wait(seconds)

    def stop(self):
        with self.ending:
            if self.listener.over.is_set():
                return
            try:
                if saved_url(self.file) == self.url:  # a newer run may have put its own there
                    self.file.unlink()
            except OSError:
                pass
            self.listener.shutdown()
            self.listener.server_close()
            self.listener.over.set()


def start(actions, read_data, page, own, grace=15, first_wait=60):
    """Start answering. `read_data` returns what the page shows, `page` the page itself. Stops by itself `grace` seconds
    after the last tab closes, or after `first_wait` when none ever opened."""
    try:
        listener = Listener(actions, read_data, page, grace, first_wait)
    except OSError as problem:
        raise Problem('fdb-console could not start (' + str(problem) + ').') from None
    try:
        return Server(listener, own)
    except Problem:
        listener.server_close()
        raise


def saved_url(file):
    try:
        saved = json.loads(file.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ''
    url = saved.get('url') if isinstance(saved, dict) else None
    return url if isinstance(url, str) and re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/\?key=[A-Za-z0-9_-]+', url) else ''


def find_running(own):
    """The address of an fdb-console that is already open, or ''."""
    url = saved_url(Path(own) / RUNNING)
    if not url:
        return ''
    link = None
    try:
        parts = urlsplit(url)
        link = http.client.HTTPConnection(HOST, parts.port, timeout=3)
        link.request('GET', '/here', headers={'X-Key': parse_qs(parts.query)['key'][0]})
        answer = link.getresponse()
        return url if answer.status == 200 and answer.read(100) == b'fdb-console' else ''
    except (OSError, ValueError, http.client.HTTPException):
        return ''
    finally:
        if link:
            link.close()
