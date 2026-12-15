"""What the dashboard shows: the page itself, and the data it asks for. The page holds nobody's data, only the logo."""

import base64
from pathlib import Path

from .rows import build_rows, totals

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / 'page.html'
LOGO = HERE.parent / 'assets' / 'logo.png'


def render():
    logo = 'data:image/png;base64,' + base64.b64encode(LOGO.read_bytes()).decode('ascii')
    return TEMPLATE.read_text(encoding='utf-8').replace('{{LOGO}}', logo)


def data(state, notes, now):
    """Everything on the page, ready to send. `now` is in Unix seconds."""
    rows = build_rows(state, notes, now)
    counts = totals(state, rows)
    return {
        'rows': rows,
        'totals': counts,
        'built': now,
        'next': [
            {'count': counts['by_letter'], 'text': 'not written to yet', 'label': 'Write the next letters', 'do': 'letters'},
            {'count': counts['by_form'], 'text': 'reachable only by form', 'label': 'Get the next forms', 'do': 'forms'},
        ],
    }
