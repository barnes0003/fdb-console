import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fdbc import shortcut
from fdbc.source import Problem


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)

    def pretend_windows(self, *programs):
        for name in programs:
            (self.top / name).write_text('', encoding='utf-8')
        for patch in (mock.patch('sys.platform', 'win32'), mock.patch('sys.executable', str(self.top / 'python.exe'))):
            patch.start()
            self.addCleanup(patch.stop)

    def test_only_on_windows(self):
        with mock.patch('sys.platform', 'linux'), self.assertRaisesRegex(Problem, 'Windows'):
            shortcut.make('x.py')

    def test_runs_without_a_window(self):
        self.pretend_windows('python.exe', 'pythonw.exe')
        script = "C:\\it's $here\\fdb_console.py"
        with mock.patch('subprocess.run', return_value=mock.Mock(returncode=0, stdout=b'C:\\Desk\\fdb-console.lnk\r\n')) as run:
            self.assertEqual(shortcut.make(script), 'C:\\Desk\\fdb-console.lnk')
        command, env = run.call_args[0][0], run.call_args[1]['env']
        self.assertEqual((env['FDBC_TARGET'], env['FDBC_SCRIPT']), (str(self.top / 'pythonw.exe'), script))
        self.assertNotIn(script, ' '.join(command))  # paths travel beside the command, never inside it

    def test_python_without_pythonw(self):
        self.pretend_windows('python.exe')
        with mock.patch('subprocess.run') as run, self.assertRaisesRegex(Problem, 'pythonw'):
            shortcut.make('x.py')
        run.assert_not_called()

    def test_powershell_that_fails(self):
        self.pretend_windows('python.exe', 'pythonw.exe')
        for trouble in (dict(return_value=mock.Mock(returncode=1, stdout=b'Access denied')), dict(side_effect=OSError('gone')),
                        dict(side_effect=subprocess.TimeoutExpired('x', 1))):
            with self.subTest(trouble=trouble), mock.patch('subprocess.run', **trouble), self.assertRaisesRegex(Problem, 'could not be put'):
                shortcut.make('x.py')

    def test_the_icon_file(self):
        """A Windows icon with a picture for every size the desktop and taskbar ask for."""
        data = shortcut.ICON.read_bytes()
        reserved, kind, count = struct.unpack('<HHH', data[:6])
        sizes = {data[6 + 16 * at] or 256 for at in range(count)}
        self.assertEqual((reserved, kind), (0, 1))
        self.assertLessEqual({16, 32, 48, 256}, sizes)

    @unittest.skipUnless(sys.platform == 'win32', 'needs Windows')
    def test_a_real_shortcut(self):
        """In a temporary folder, with a name that PowerShell could trip over."""
        folder = self.top / "it's $here"
        folder.mkdir()
        made = shortcut.make(folder / 'fdb_console.py', folder)
        self.assertEqual(os.path.normcase(made), os.path.normcase(str(folder / 'fdb-console.lnk')))
        self.assertTrue(os.path.isfile(made))
        show = "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:FDBC_MADE); $l.TargetPath; $l.Arguments; $l.IconLocation"
        said = subprocess.run(['powershell', '-NoProfile', '-Command', show], env=dict(os.environ, FDBC_MADE=made), stdout=subprocess.PIPE, timeout=60).stdout.decode('utf-8', 'replace')
        self.assertIn('pythonw.exe', said.lower())
        self.assertIn('fdb_console.py"', said)
        self.assertIn('logo.ico', said)


if __name__ == '__main__':
    unittest.main()
