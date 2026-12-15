"""Shared by the tests: the made-up state file and the moment it is written for."""

import json
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'state-every-stage.json'

NOW = 1797336000  # 2026-12-15 12:00 UTC; every time in the fixture is set around it


def fixture():
    """A fresh copy of the made-up state, safe for a test to change."""
    return json.loads(FIXTURE.read_text(encoding='utf-8'))
