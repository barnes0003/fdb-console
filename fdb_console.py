#!/usr/bin/env python3
"""fdb-console: one page showing where every f-ck_data_brokers request stands, with buttons that do the work.

    python fdb_console.py        open the dashboard
    python fdb_console.py icon   put an icon on the desktop that does the same, without PowerShell

It stops by itself a little after you close the page. Its own files are in the .fdb-console folder in your user folder."""

import argparse
import sys
import time
import webbrowser
from pathlib import Path

from fdbc import page, server, shortcut, source, store
from fdbc.actions import Actions
from fdbc.source import Problem


def has_terminal():
    """True when someone is there to answer a question. Started from the icon, nobody is."""
    return bool(sys.stdin and sys.stdin.isatty())


def message_box(text):
    if sys.platform != 'win32':
        return
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, text, 'fdb-console', 0x30)  # a warning sign and an OK button


def tell(text):
    """Say something to the person: in PowerShell, or in a small window when there is no PowerShell."""
    if sys.stdout:
        print(text)
    else:
        message_box(text)


def ask_for_launcher(own):
    """Where the tool is: asked once, then remembered. Asked again if the tool has moved."""
    if store.load_launcher(own) or not has_terminal():
        return
    print('Where is the f-ck_data_brokers tool?')
    while True:
        answer = input('Path to fuck_data_brokers.py, or the folder it is in: ')
        try:
            store.save_launcher(own, answer)
            return
        except Problem as problem:
            print(problem)


def show(url):
    if not webbrowser.open(url):
        tell('No browser opened. Open this address yourself:\n' + url)


def dashboard(own, home):
    """Run until the page is closed."""
    running = server.find_running(own)
    if running:
        show(running)
        return
    try:
        (own / 'dashboard.html').unlink()  # the first version saved a page full of real data there
    except OSError:
        pass
    actions = Actions('', home, own)

    def read_data():
        # Looked up every time, so a tool that was moved is found again without a restart.
        actions.launcher = store.load_launcher(own)
        if not actions.launcher:
            raise Problem('fdb-console does not know where the f-ck_data_brokers tool is.\n'
                          'In PowerShell, run "python fdb_console.py" from the fdb-console folder. It will ask. Then come back to this page.')
        return page.data(source.read_state(home), store.load_notes(own), time.time())

    made = server.start(actions, read_data, page.render, own)
    try:
        print('The dashboard is open in your browser. This stops by itself after you close the page.')
        show(made.url)
        while not made.wait(1):  # in short waits, because Windows does not let Ctrl+C into a long one
            pass
    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        made.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fdb_console.py', description='One page showing where every f-ck_data_brokers request stands.')
    parser.add_argument('what', nargs='?', choices=['icon'], help='"icon" puts an icon on the desktop. Leave it out to open the dashboard.')
    args = parser.parse_args(argv)
    own = store.own_home()
    try:
        ask_for_launcher(own)
        if args.what == 'icon':
            tell('The icon is on your desktop: ' + shortcut.make(Path(__file__).resolve()))
        else:
            dashboard(own, source.tool_home())
    except Problem as problem:
        tell(str(problem))
        return 1
    except (EOFError, KeyboardInterrupt):
        print('\nStopped.')
        return 1
    except Exception as problem:
        if sys.stdout:
            raise
        tell('fdb-console could not start (' + type(problem).__name__ + ': ' + str(problem) + ').')  # or the icon would seem to do nothing
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
