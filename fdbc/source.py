"""Finding and reading the tool's state.json. Reading only: nothing here writes, locks, copies or creates anything."""

import json
import os
from pathlib import Path


class Problem(Exception):
    """Something the person can fix. Its text is shown to them as it is."""


def tool_home():
    """The tool's own folder, found the way the tool finds it."""
    return Path(os.environ.get('FDB_HOME') or Path.home() / '.fuck_data_brokers')


def read_state(home):
    """The tool's state, with `requests` and `brokers` always dicts and `mail` always a list."""
    file = Path(home) / 'state.json'
    try:
        # In one go, closed before parsing: on Windows a file held open can block the tool's own save.
        content = file.read_bytes()
    except FileNotFoundError:
        raise Problem('No request data found at ' + str(file) + '.\n'
                      'Run the f-ck_data_brokers tool\'s "setup" command first.') from None
    except OSError as problem:
        raise Problem('Could not read ' + str(file) + ' (' + str(problem) + ').\n'
                      'The tool may be using it. Wait a moment and try again.') from None
    try:
        state = json.loads(content.decode('utf-8'))
    except ValueError:
        state = None
    if not isinstance(state, dict):
        raise Problem(str(file) + ' is not readable right now. Nothing was changed.\n'
                      'The tool may be in the middle of saving it. Wait a moment and try again.')
    for key, kind in (('requests', dict), ('brokers', dict), ('mail', list)):
        if not isinstance(state.get(key), kind):
            state[key] = kind()
    return state
