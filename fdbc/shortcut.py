"""Puts the fdb-console icon on the desktop."""

import os
import subprocess
import sys
from pathlib import Path

from .source import Problem

ICON = Path(__file__).resolve().parent.parent / 'assets' / 'logo.ico'

# Windows makes shortcuts through its own object, and PowerShell is the way to reach it without installing anything.
# The paths come in beside the command, as environment variables, so nothing in them can be read as part of it.
COMMAND = '''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$folder = $env:FDBC_FOLDER
if (-not $folder) { $folder = [Environment]::GetFolderPath('Desktop') }
$file = Join-Path $folder 'fdb-console.lnk'
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
$link.TargetPath = $env:FDBC_TARGET
$link.Arguments = '"' + $env:FDBC_SCRIPT + '"'
$link.WorkingDirectory = Split-Path -LiteralPath $env:FDBC_SCRIPT
$link.IconLocation = $env:FDBC_ICON + ',0'
$link.Description = 'Open the fdb-console dashboard'
$link.Save()
Write-Output $file
'''


def make(script, folder=''):
    """Make the shortcut, or replace the one that is there. Returns where it is. `folder` is the desktop unless given."""
    if sys.platform != 'win32':
        raise Problem('The desktop icon is for Windows. Here, start the dashboard with: python fdb_console.py')
    target = Path(sys.executable).with_name('pythonw.exe')  # the Python that opens no black window
    if not target.is_file():
        raise Problem('The icon needs pythonw.exe, and it is not beside ' + sys.executable + '. Start the dashboard with: python fdb_console.py')
    env = dict(os.environ, FDBC_TARGET=str(target), FDBC_SCRIPT=str(script), FDBC_ICON=str(ICON), FDBC_FOLDER=str(folder))
    try:
        done = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', COMMAND], env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        worked, said = done.returncode == 0, done.stdout.decode('utf-8', 'replace').strip()
    except (OSError, subprocess.TimeoutExpired) as problem:
        worked, said = False, str(problem)
    if not worked:
        raise Problem('The icon could not be put on the desktop.\n' + said)
    return said
