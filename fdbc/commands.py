"""The text of every command the copy-and-paste version offers. It goes when the desktop icon replaces that version."""

import re
from pathlib import Path

from .actions import PAGES


def ps_quote(text):
    """Text as one PowerShell argument. PowerShell takes curly single quotes for straight ones, so all are doubled."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r'\1\1', str(text)) + "'"


def argument(text):
    return text if re.fullmatch(r'[A-Za-z0-9_:.-]+', text) else ps_quote(text)


class Commands:
    def __init__(self, launcher, script, home):
        self.launcher, self.home = str(launcher), Path(home)
        self.note_prefix = 'python ' + ps_quote(script) + ' note'

    def tool(self, *args):
        """One of the tool's own commands, with its full path so it works from any folder."""
        return ' '.join(['python', ps_quote(self.launcher)] + [argument(str(arg)) for arg in args])

    def open_page(self, name):
        """Open one of the pages the tool writes: send.html or forms.html."""
        return 'Invoke-Item ' + ps_quote(self.home / 'outbox' / name)


def with_commands(rows, cmds):
    """The same rows with each button as a command to copy."""
    def command(do, params):
        if do == 'open':
            return cmds.open_page(PAGES[params['page']])
        return cmds.tool(do, *params.get('items', [params['ref']] if 'ref' in params else []))

    def action(old):
        return old and {'why': old['why'], 'commands': [{'label': item['label'], 'command': command(item['do'], item['params'])} for item in old['buttons']]}

    return [dict(row, action=action(row['action'])) for row in rows]
