"""Everything the page's buttons can do. The page names one of these; it never sends a command.

Only the tool changes the tool's data: each of its commands runs as a separate program, with no shell in between.
"send" and "auto" are left out on purpose: the person reads and sends their own letters."""

import os
import subprocess
import sys
import tempfile
import threading
import webbrowser
from datetime import datetime
from pathlib import Path

from . import source, store
from .rows import as_dict, as_text, waiting_mail
from .source import Problem

NAMES = ('sent', 'noid', 'checkform', 'chase', 'letters', 'forms', 'reply', 'number', 'open', 'note_add', 'note_delete')
PAGES = {'send': 'send.html', 'forms': 'forms.html'}


def python():
    """The Python to run the tool with. Started from the desktop icon this is pythonw, which has nowhere to print to."""
    here = Path(sys.executable)
    plain = here.with_name('python.exe')
    return str(plain if here.name.lower() == 'pythonw.exe' and plain.is_file() else here)


def form_waiting(request):
    return request.get('state') == 'form' or request.get('state') == 'draft' and request.get('via') == 'form'


def waiting_to_go(state):
    """What can be marked as sent, spelled the way the tool takes it: REF, or REF:LABEL when several emails wait."""
    mail, found = waiting_mail(state), set()
    for ref, request in state['requests'].items():
        labels = mail.get(ref, [])
        if as_dict(request).get('state') in ('draft', 'form') or len(labels) == 1:
            found.add(ref)
        found.update(ref + ':' + label for label in labels)
    return found


class Actions:
    def __init__(self, launcher, home, own):
        self.launcher, self.home, self.own = str(launcher), Path(home), Path(own)
        self.patience = 120  # seconds a command may take; reading a broker's form waits on their website
        self.turn = threading.Lock()

    def perform(self, name, params):
        """Do one thing. Returns {"ok": ..., "said": ...}, or raises Problem when it is refused before anything ran."""
        if not isinstance(name, str) or name not in NAMES:
            raise Problem('There is no such button.')
        if not isinstance(params, dict):
            raise Problem('The page sent something unexpected. Refresh it and try again.')
        with self.turn:  # one at a time: the tool takes turns too, and a second press must see what the first one did
            ok, said = getattr(self, 'do_' + name)(params)
        return {'ok': ok, 'said': said}

    # Helpers

    def state(self):
        return source.read_state(self.home)

    def request(self, params, state):
        ref = params.get('ref')
        if not isinstance(ref, str) or ref not in state['requests']:
            raise Problem('No request with that reference. Refresh the page and try again.')
        return ref, as_dict(state['requests'][ref])

    def run(self, *args):
        """Run one of the tool's commands. Returns (worked, what it printed)."""
        if not os.path.isfile(self.launcher):
            raise Problem('The f-ck_data_brokers tool is not there any more: ' + self.launcher)
        try:
            done = subprocess.run([python(), self.launcher] + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  env=dict(os.environ, PYTHONIOENCODING='utf-8'), timeout=self.patience,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))  # no black window flashing up on Windows
        except subprocess.TimeoutExpired:
            return False, 'The tool took too long and was stopped. Check the request before you try again.'
        except OSError as problem:
            return False, 'The tool could not be started (' + str(problem) + ').'
        said = done.stdout.decode('utf-8', 'replace').replace('\r\n', '\n').strip()
        return done.returncode == 0, said or ('Done.' if done.returncode == 0 else 'The tool stopped without saying why.')

    def run_on(self, ref, before, *args):
        """Run a command that should change one request, and check that it did."""
        ok, said = self.run(*args)
        if ok and self.state()['requests'].get(ref) == before:
            return False, said + '\n\nNothing changed for this request.'
        return ok, said

    # The buttons

    def do_sent(self, params):
        items = params.get('items')
        if not isinstance(items, list) or not items or not all(isinstance(item, str) for item in items):
            raise Problem('Say which requests were sent.')
        state, items = self.state(), list(dict.fromkeys(items))
        if not set(items) <= waiting_to_go(state):
            raise Problem('Already recorded, or no longer waiting to be sent. Nothing was changed.')
        ok, said = self.run('sent', *items)
        if not ok:
            return False, said
        left = set(items) & waiting_to_go(self.state())
        name = lambda item: self.company(state, item.partition(':')[0])
        if left:
            return False, 'The tool has not recorded these as sent: ' + ', '.join(name(item) for item in items if item in left) + '.'
        return True, 'Recorded as sent: ' + ', '.join(name(item) for item in items) + '.'

    @staticmethod
    def company(state, ref):
        broker = as_text(as_dict(state['requests'].get(ref)).get('broker'))
        return as_text(as_dict(state['brokers'].get(broker)).get('name')) or ref

    def waiting_form(self, params):
        ref, request = self.request(params, self.state())
        if not form_waiting(request):
            raise Problem('That request is not waiting on a form any more. Nothing was changed.')
        return ref, request

    def do_noid(self, params):
        ref, request = self.waiting_form(params)
        return self.run_on(ref, request, 'noid', ref)

    def do_checkform(self, params):
        return self.run('checkform', self.waiting_form(params)[0])

    def do_chase(self, params):
        return self.run('chase')

    def do_letters(self, params):
        return self.run('letters', '--limit', self.limit(params))

    def do_forms(self, params):
        return self.run('forms', '--limit', self.limit(params))

    @staticmethod
    def limit(params):
        limit = params.get('limit')
        if type(limit) is not int or not 1 <= limit <= 50:
            raise Problem('Give a whole number from 1 to 50.')
        return str(limit)

    def do_reply(self, params):
        ref, request = self.request(params, self.state())
        text = params.get('text')
        if not isinstance(text, str) or not text.strip():
            raise Problem('The reply is empty. Paste what the broker wrote.')
        # The tool reads a reply from a file. This one holds a broker's email, so it goes as soon as it has been read.
        try:
            self.own.mkdir(parents=True, exist_ok=True)
            handle, file = tempfile.mkstemp(prefix='reply-', suffix='.txt', dir=str(self.own))
        except OSError as problem:
            raise Problem('The reply could not be passed to the tool (' + str(problem) + ').') from None
        try:
            with os.fdopen(handle, 'wb') as out:
                out.write(text.encode('utf-8', 'replace'))
            return self.run_on(ref, request, 'reply', ref, file)
        finally:
            os.unlink(file)

    def do_number(self, params):
        ref, request = self.request(params, self.state())
        number = params.get('number')
        number = number.strip() if isinstance(number, str) else ''
        if not 1 <= len(number) <= 60:
            raise Problem('Give their number as they wrote it, up to 60 characters.')
        if number.startswith('-'):
            raise Problem('The tool does not take a number that starts with a dash. Leave the dash out.')
        return self.run_on(ref, request, 'list', '--theirs', ref, number)

    def do_open(self, params):
        page = params.get('page')
        if not isinstance(page, str) or page not in PAGES:
            raise Problem('There is no such page.')
        file = self.home / 'outbox' / PAGES[page]
        if not file.is_file() and page == 'forms':
            ok, said = self.run('forms', '--limit', '0')  # writes the page for the forms already waiting, and no new ones
            if not ok:
                return False, said
        if not file.is_file():
            raise Problem('There is no ' + page + ' page yet. The tool makes it when something is waiting for it.')
        if webbrowser.open(file.resolve().as_uri()):
            return True, 'Opened in a new tab.'
        return False, 'No browser opened. The page is here: ' + str(file)

    def do_note_add(self, params):
        state = self.state()
        store.add_note(self.own, state, self.request(params, state)[0], as_text(params.get('text')), datetime.now())
        return True, 'Note saved.'

    def do_note_delete(self, params):
        store.delete_note(self.own, as_text(params.get('ref')), params.get('at'), params.get('text'))
        return True, 'Note deleted.'
