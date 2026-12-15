"""The text of every command the page offers to copy. Nothing here runs anything."""

import re
from pathlib import Path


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
