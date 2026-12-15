#!/usr/bin/env python3
"""fdb-console: one page showing where every f-ck_data_brokers request stands.

    python fdb_console.py                   build the dashboard and open it
    python fdb_console.py note REF "text"   add a note to a request, then rebuild
    python fdb_console.py --no-open         build without opening (for schedules)

It only reads the tool's data. Its own files are in the .fdb-console folder in your user folder."""

import argparse
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from fdbc import copy_page, rows, source, store
from fdbc.commands import Commands, with_commands
from fdbc.source import Problem


def has_terminal():
    """True when someone is there to answer a question."""
    return bool(sys.stdin and sys.stdin.isatty())


def find_launcher(own):
    """Where the tool is: asked once, then remembered. Asked again if the tool has moved."""
    launcher = store.load_launcher(own)
    if launcher:
        return launcher
    if not has_terminal():
        raise Problem('fdb-console does not know where the f-ck_data_brokers tool is. Run it once in PowerShell and it will ask.')
    print('Where is the f-ck_data_brokers tool? The copy buttons need its full path.')
    while True:
        answer = input('Path to fuck_data_brokers.py, or the folder it is in: ')
        try:
            return store.save_launcher(own, answer)
        except Problem as problem:
            print(problem)


def build(own, home, state, show):
    cmds = Commands(find_launcher(own), Path(__file__).resolve(), home)
    found = with_commands(rows.build_rows(state, store.load_notes(own), time.time()), cmds)
    file = own / 'dashboard.html'
    store.write_file(file, copy_page.render(found, rows.totals(state, found), cmds, datetime.now()))
    print('Dashboard built: ' + str(file))
    if show and not webbrowser.open(file.as_uri()):
        print('No browser opened. Open that file yourself.')


def read_arguments(argv):
    parser = argparse.ArgumentParser(prog='fdb_console.py', description='One page showing where every f-ck_data_brokers request stands.')
    parser.add_argument('--no-open', action='store_true', help='build the page without opening it')
    commands = parser.add_subparsers(dest='command', metavar='note')
    note = commands.add_parser('note', help='add a note to a request, then rebuild the page')
    note.add_argument('ref', help='the req-... reference')
    note.add_argument('text', nargs='*', help='the note, in quotes')
    note.add_argument('--enc', metavar='TEXT', help='the note as the page\'s copy button writes it, with some characters as %%XX codes')
    # SUPPRESS: without it, this would undo a --no-open given before the word "note".
    note.add_argument('--no-open', action='store_true', default=argparse.SUPPRESS, help='rebuild the page without opening it')
    return parser.parse_args(argv)


def main(argv=None):
    args = read_arguments(argv)
    own, home = store.own_home(), source.tool_home()
    try:
        state = source.read_state(home)
        if args.command == 'note':
            if args.text and args.enc is not None:
                raise Problem('Give the note one way: as text, or with --enc. It was not saved.')
            text = ' '.join(args.text) if args.enc is None else unquote(args.enc)
            store.add_note(own, state, args.ref, text, datetime.now())
            print('Note saved.')
        build(own, home, state, not args.no_open)
    except Problem as problem:
        print(problem)
        return 1
    except (EOFError, KeyboardInterrupt):
        print('\nStopped. The page was not rebuilt.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
