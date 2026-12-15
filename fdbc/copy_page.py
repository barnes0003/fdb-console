"""The copy-and-paste version's page, until the desktop icon replaces it: the template with the logo and the rows put in. One file that asks nothing of the internet."""

import base64
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / 'copy_page.html'
LOGO = HERE.parent / 'assets' / 'logo.png'

# Characters that could end the data block early, or that JavaScript and HTML read differently from JSON.
ESCAPES = {ord(mark): '\\u%04x' % ord(mark) for mark in '<>&  '}


def as_json(value):
    return json.dumps(value, ensure_ascii=False).translate(ESCAPES)


def render(rows, totals, cmds, built_at):
    """The whole page as text. `built_at` is a datetime."""
    data = {
        'rows': rows,
        'totals': totals,
        'built': built_at.timestamp(),
        'note_prefix': cmds.note_prefix,
        'next': [
            {'count': totals['by_letter'], 'text': 'not written to yet', 'label': 'Write the next letters', 'command': cmds.tool('letters')},
            {'count': totals['by_form'], 'text': 'reachable only by form', 'label': 'Get the next forms', 'command': cmds.tool('forms')},
        ],
    }
    logo = 'data:image/png;base64,' + base64.b64encode(LOGO.read_bytes()).decode('ascii')
    page = TEMPLATE.read_text(encoding='utf-8').replace('{{LOGO}}', logo)
    return page.replace('{{DATA}}', as_json(data))  # last, so nothing inside the data is taken for a placeholder
