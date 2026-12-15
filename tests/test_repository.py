"""The repository is public: nothing personal may ever be in it."""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PRIVATE_FILES = {'state.json', 'state.bak', 'notes.json', 'settings.json', 'running.json', 'dashboard.html'}

SHAPES = {
    'an email address that is not made up': r'[A-Za-z0-9._%+-]+@(?!(?:[A-Za-z0-9-]+\.)*example\.com(?!\.?[A-Za-z0-9-]))[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}',
    "a path in someone's user folder": r'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s<%]+',
}


def leaks(text):
    return [what + ': ' + hit.group(0) for what, shape in SHAPES.items() for hit in re.finditer(shape, text, re.I)]


def repository_files():
    """What git has or would add. Files it ignores can never be pushed."""
    command = ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard']
    try:
        listed = subprocess.run(command, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
        if listed.returncode == 0 and listed.stdout:
            files = [ROOT / name for name in listed.stdout.decode('utf-8').split('\0') if name]
            return [file for file in files if file.is_file()]
    except (OSError, subprocess.SubprocessError):
        pass
    return [file for file in ROOT.rglob('*') if file.is_file() and not {'.git', '__pycache__'} & set(file.relative_to(ROOT).parts)]


class RepositoryTests(unittest.TestCase):
    def test_nothing_personal_is_in_the_repository(self):
        files = repository_files()
        self.assertIn(Path(__file__).resolve(), files)
        found = []
        for file in files:
            name = file.relative_to(ROOT).as_posix()
            if file.name.lower() in PRIVATE_FILES:
                found.append(name + ': a private file')
            if file.suffix.lower() not in ('.png', '.ico'):
                found += [name + ': ' + leak for leak in leaks(file.read_text(encoding='utf-8', errors='replace'))]
        self.assertEqual(found, [])

    def test_the_check_catches_a_leak(self):
        # Joined here so that this file does not set off its own check.
        for leak in ('someone' + '@' + 'hotmail.com', 'a' + '@' + 'example.com.evil.net', 'C:' + '\\Users\\' + 'someone', 'C:' + '/Users/' + 'someone'):
            with self.subTest(leak=leak):
                self.assertTrue(leaks('text ' + leak + ' text'))

    def test_the_check_allows_made_up_details(self):
        self.assertEqual(leaks('privacy@broker1.example.com avery@example.com %USERPROFILE%\\.fdb-console'), [])


if __name__ == '__main__':
    unittest.main()
