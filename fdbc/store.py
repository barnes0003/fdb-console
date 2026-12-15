"""fdb-console's own files, in the user's .fdb-console folder: the notes, and where the tool is."""

import json
import os
from pathlib import Path

from .source import Problem

LAUNCHER = 'fuck_data_brokers.py'


def own_home():
    return Path.home() / '.fdb-console'


def write_file(file, text):
    """All of it or none of it: written beside the old file, then put in its place."""
    temp = file.with_name(file.name + '.tmp')
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(text.encode('utf-8'))
        os.replace(str(temp), str(file))
    except OSError as problem:
        try:
            temp.unlink()
        except OSError:
            pass
        raise Problem(str(file) + ' was not saved (' + str(problem) + '). The old one, if there was one, is unchanged.') from None


def load_notes(home):
    """{reference: [{"at": "2026-12-14 23:02", "text": "..."}]}, oldest first. A damaged file stops everything, so that
    it is never replaced by an empty one."""
    file = Path(home) / 'notes.json'
    try:
        notes = json.loads(file.read_bytes().decode('utf-8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        notes = None
    if not isinstance(notes, dict) or not all(isinstance(kept, list) for kept in notes.values()):
        raise Problem('Your notes cannot be read: ' + str(file) + '\nNothing was changed. Fix that file, or move it somewhere else to start with no notes.')
    return notes


def add_note(home, state, ref, text, when):
    text = text.strip()
    if ref not in state['requests']:
        raise Problem('No request with reference ' + ref + '. The note was not saved.')
    if not text:
        raise Problem('The note is empty, so it was not saved.')
    notes = load_notes(home)
    notes.setdefault(ref, []).append({'at': when.strftime('%Y-%m-%d %H:%M'), 'text': text})
    save_notes(home, notes)


def delete_note(home, ref, at, text):
    """Take away one note, named by its time and its exact text."""
    notes, gone = load_notes(home), {'at': at, 'text': text}
    if gone not in notes.get(ref, []):
        raise Problem('That note is not there any more.')
    notes[ref].remove(gone)
    if not notes[ref]:
        del notes[ref]
    save_notes(home, notes)


def save_notes(home, notes):
    write_file(Path(home) / 'notes.json', json.dumps(notes, indent=1, ensure_ascii=False))


def load_launcher(home):
    """The saved path to the tool's launcher, or '' when there is none or the tool is no longer there."""
    try:
        saved = json.loads((Path(home) / 'settings.json').read_bytes().decode('utf-8'))
    except (OSError, ValueError):
        return ''
    launcher = saved.get('launcher') if isinstance(saved, dict) else None
    return launcher if isinstance(launcher, str) and os.path.isfile(launcher) else ''


def save_launcher(home, answer):
    """Check and keep what the person gave: the launcher itself, or the folder it is in. Returns the launcher's full path."""
    path = os.path.abspath(answer.strip().strip('"\'').strip() or os.devnull)
    if os.path.isdir(path):
        path = os.path.join(path, LAUNCHER)
    if os.path.basename(path).lower() != LAUNCHER or not os.path.isfile(path):
        raise Problem('There is no ' + LAUNCHER + ' there. Give the path to that file, or to the folder it is in.')
    write_file(Path(home) / 'settings.json', json.dumps({'launcher': path}, indent=1, ensure_ascii=False))
    return path
