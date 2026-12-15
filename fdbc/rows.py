"""Each request as one plain row: where it stands, when it is due, and what it needs next.

The tool's stage names and its 14-day wait after a reminder are copied here, because fdb-console does not use the
tool's code. If the tool changes one of them, this is the file to update. What the buttons do is in actions.py."""

import math
from datetime import datetime

DAY = 86400
SILENCE_DAYS = 14  # how long the tool waits after a reminder before it offers the complaint route

WAITING = ('sent', 'acknowledged', 'answered')

STAGES = {
    'draft': 'letter written, not sent',
    'form_ready': 'form ready to fill in',  # ours: the tool keeps a form sheet as a draft with via "form"
    'sent': 'sent, waiting',
    'acknowledged': 'they said "received"',
    'answered': 'you answered their excuse',
    'answer_waiting': 'answer written, not sent',  # the tool works this one out too, in its "status"
    'form': 'they want their form filled in',
    'id_wall': 'their form demands ID',
    'refused': 'refused twice',
    'bounced': 'their address is dead',
    'done': 'they say deleted',
    'no_record': 'they hold nothing',
}


# state.json belongs to another program: these turn anything unexpected into something harmless.

def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else []


def as_text(value):
    return '' if value is None else str(value)


def as_time(value):
    """Unix seconds, or 0 for "never"."""
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return int(value) if good else 0


def days_between(now, then):
    """Local calendar days from `now` to `then`, or None for a time no calendar has."""
    try:
        return (datetime.fromtimestamp(then).date() - datetime.fromtimestamp(now).date()).days
    except (OverflowError, OSError, ValueError):
        return None


def waiting_mail(state):
    """Follow-ups written and not sent: {reference: [label, ...]}."""
    found = {}
    for item in as_list(state.get('mail')):
        item = as_dict(item)
        found.setdefault(as_text(item.get('ref')), []).append(as_text(item.get('label')))
    return found


def stage_key(request, labels):
    key = as_text(request.get('state'))
    if key == 'draft' and request.get('via') == 'form':
        return 'form_ready'
    if key == 'answered' and any(label.startswith('answer-') for label in labels):
        return 'answer_waiting'
    return key


def mail_name(label):
    return 'answer' if label.startswith('answer-') else label.replace('-', ' ').replace('_', ' ')


def button(label, do, **params):
    """A button on the page: its words, and the action it asks for."""
    return {'label': label, 'do': do, 'params': params}


def next_action(ref, request, labels, skipped, now):
    """What this request needs from the person, or None. The first rule that fits wins."""
    key = as_text(request.get('state'))

    def act(why, *buttons):
        return {'why': why, 'buttons': list(buttons)}

    def chase(why, label):  # the tool's "chase" passes over brokers the person skips
        return None if skipped else act(why, button(label, 'chase'))

    send_page = button('Open send page', 'open', page='send')
    sent = button('Mark as sent', 'sent', items=[ref])

    if labels:
        names = ' and '.join(dict.fromkeys(mail_name(label) for label in labels))
        # With several waiting, the tool wants to know which one went.
        marks = [sent] if len(labels) == 1 else [button('Mark ' + mail_name(label) + ' as sent', 'sent', items=[ref + ':' + label]) for label in labels]
        return act(names + ' written, not sent', send_page, *marks)
    if key == 'form' or key == 'draft' and request.get('via') == 'form':
        return act('their form needs filling in', button('Check the form', 'checkform', ref=ref), button('Open forms page', 'open', page='forms'),
                   sent, button('It demands ID', 'noid', ref=ref))
    if key == 'draft':
        return act('letter written, not sent', send_page, sent)
    if key == 'id_wall':
        return chase('their only form demands ID: complain', 'See where to complain')
    if key == 'bounced':
        return act('their address is dead: look on their site for a new one')
    if key == 'refused':
        ended = 'final_notice' in as_list(request.get('answers')) and as_time(request.get('notice_due')) < now
        return chase('ignored the final notice: complain', 'See where to complain') if ended else None
    if key in WAITING:
        due, reminded = as_time(request.get('due_at')), as_time(request.get('reminded'))
        if reminded:
            return chase('silent after a reminder: complain', 'See where to complain') if reminded + SILENCE_DAYS * DAY < now else None
        if due and due < now:
            return chase('overdue: write a reminder', 'Write the reminders')
    return None


def newest_first(notes):
    # Reversed before the sort, which keeps order among equals: of two in the same minute, the later one leads.
    kept = [note for note in as_list(notes) if isinstance(note, dict)]
    return sorted(reversed(kept), key=lambda note: as_text(note.get('at')), reverse=True)


def build_rows(state, notes, now):
    """One row for every request. Only what is named here reaches the page: never a letter or the person's details."""
    brokers, mail = as_dict(state.get('brokers')), waiting_mail(state)
    skip = {as_text(key) for key in as_list(state.get('skip'))}
    rows = []
    for ref, request in as_dict(state.get('requests')).items():
        request, labels, broker = as_dict(request), mail.get(ref, []), as_text(as_dict(request).get('broker'))
        key, due = stage_key(request, labels), as_time(request.get('due_at'))
        waiting = request.get('state') in WAITING
        rows.append({
            'ref': ref,
            'company': as_text(as_dict(brokers.get(broker)).get('name')) or broker or 'unknown company',
            'stage': STAGES.get(key, key or 'no stage'),
            'stage_key': key,
            'new_stage': key not in STAGES,
            'sent_at': as_time(request.get('sent_at')),
            'due_at': due,
            'days_left': days_between(now, due) if waiting and due else None,
            'overdue': bool(waiting and due and due < now),
            'went_out': bool(as_time(request.get('sent_at'))) or waiting,  # so they can have replied
            'their_ref': as_text(request.get('their_ref')),
            'log': [as_text(line) for line in as_list(request.get('log'))],
            'notes': newest_first(notes.get(ref)),
            'action': next_action(ref, request, labels, broker in skip, now),
        })
    return rows


def uncontacted(state):
    """How many brokers the tool would still write to: (by letter, by form). It passes over the ones left out here."""
    brokers = as_dict(state.get('brokers'))
    asked = {as_text(as_dict(request).get('broker')) for request in as_dict(state.get('requests')).values()}
    asked |= {as_text(as_dict(brokers.get(key)).get('same_as')) for key in asked}  # a letter to one copy of a company asks the company
    skip = {as_text(key) for key in as_list(state.get('skip'))}
    place = as_dict(state.get('profile')).get('place')
    letters = forms = 0
    for key, broker in brokers.items():
        broker = as_dict(broker)
        if key in asked or key in skip or key.startswith('app-') or broker.get('same_as') or broker.get('business') and not state.get('business'):
            continue
        if place and 'only' in broker and place not in as_list(broker['only']):
            continue
        if broker.get('email'):
            letters += 1
        elif broker.get('rights_url') or broker.get('website'):
            forms += 1
    return letters, forms


def totals(state, rows):
    count = lambda *keys: sum(1 for row in rows if row['stage_key'] in keys)
    by_letter, by_form = uncontacted(state)
    return {'made': len(rows), 'unsent': count('draft', 'form_ready'), 'waiting': count('answer_waiting', *WAITING), 'overdue': sum(1 for row in rows if row['overdue']),
            'done': count('done', 'no_record'), 'refused': count('refused', 'bounced'), 'by_letter': by_letter, 'by_form': by_form}
