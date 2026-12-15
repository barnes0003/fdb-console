import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fdbc import source, store
from fdbc.actions import Actions
from fdbc.source import Problem

from . import support

LETTER, SHEET, SENT, TWO_MAILS = 'req-00000001', 'req-00000002', 'req-00000003', 'req-00000014'
REAL_TOOL = Path(__file__).resolve().parents[3] / 'f-ck_data_brokers' / 'fuck_data_brokers.py'

# Stands in for the tool: notes what it was asked, then does what the test put in plan.json.
STAND_IN = '''
import json, os, sys, time
from pathlib import Path
here = Path(__file__).resolve().parent
plan = json.loads((here / 'plan.json').read_text(encoding='utf-8'))
asked = {'args': sys.argv[1:], 'stdin': sys.stdin.read()}
if sys.argv[1] == 'reply':
    asked['reply'] = Path(sys.argv[3]).read_bytes().decode('utf-8')
with open(str(here / 'asked.jsonl'), 'a', encoding='utf-8') as file:
    file.write(json.dumps(asked) + '\\n')
time.sleep(plan.get('sleep', 0))
if plan.get('change'):
    path = Path(os.environ['FDB_HOME']) / 'state.json'
    state = json.loads(path.read_text(encoding='utf-8'))
    for ref, change in plan['change'].items():
        state['requests'][ref].update(change)
    path.write_text(json.dumps(state), encoding='utf-8')
print(plan.get('say', ''))
sys.exit(plan.get('exit', 0))
'''


class ActionCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.home, self.own = self.top / 'tool data', self.top / 'own'
        self.home.mkdir()
        state = support.fixture()
        for ref in ('req-00000013', 'req-00000016'):  # an unknown stage and a half-empty request: the real tool would crash
            del state['requests'][ref]
        (self.home / 'state.json').write_text(json.dumps(state), encoding='utf-8')
        for patch in (mock.patch.dict(os.environ, {'FDB_HOME': str(self.home)}), mock.patch('webbrowser.open', return_value=True)):
            started = patch.start()
            self.addCleanup(patch.stop)
        self.browser = started

    def request(self, ref):
        return source.read_state(self.home)['requests'][ref]


class StandInTests(ActionCase):
    def setUp(self):
        super().setUp()
        folder = self.top / 'the tool'
        folder.mkdir()
        self.launcher = folder / 'fuck_data_brokers.py'
        self.launcher.write_text(STAND_IN, encoding='utf-8')
        self.plan()
        self.actions = Actions(str(self.launcher), self.home, self.own)

    def plan(self, **plan):
        (self.launcher.parent / 'plan.json').write_text(json.dumps(plan), encoding='utf-8')

    def asked(self):
        file = self.launcher.parent / 'asked.jsonl'
        return [json.loads(line) for line in file.read_text(encoding='utf-8').splitlines()] if file.exists() else []

    def refused(self, why, name, **params):
        with self.assertRaisesRegex(Problem, why):
            self.actions.perform(name, params)
        self.assertEqual(self.asked(), [])

    def test_only_listed_actions_run(self):
        for name in ('send', 'auto', 'setup', '', None, ['sent'], 'perform', '__init__'):
            with self.subTest(name=name):
                self.refused('no such button', name)

    def test_params_of_the_wrong_kind_are_refused(self):
        for params in (None, [], 'x'):
            with self.subTest(params=params):
                with self.assertRaises(Problem):
                    self.actions.perform('chase', params)
        self.refused('No request', 'noid', ref=['x'])
        self.refused('No request', 'reply', ref=SENT + '; del', text='x')
        self.refused('which', 'sent', items='req-00000001')
        self.refused('which', 'sent', items=[])
        self.refused('which', 'sent', items=[5])

    def test_sent_runs_one_command_for_several(self):
        self.plan(change={LETTER: {'state': 'sent'}, SHEET: {'state': 'sent'}})
        result = self.actions.perform('sent', {'items': [LETTER, SHEET, LETTER]})
        self.assertEqual(self.asked(), [{'args': ['sent', LETTER, SHEET], 'stdin': ''}])
        self.assertTrue(result['ok'])
        self.assertIn('Alder Data, Birch Lists', result['said'])

    def test_sent_that_recorded_nothing_is_reported(self):
        self.plan(say='Marked as sent: nothing')
        result = self.actions.perform('sent', {'items': [LETTER]})
        self.assertFalse(result['ok'])
        self.assertIn('not recorded', result['said'])

    def test_already_sent_is_refused(self):
        self.refused('Already', 'sent', items=[SENT])
        self.refused('Already', 'sent', items=[LETTER, SENT])

    def test_several_mails_need_their_label(self):
        self.refused('Already', 'sent', items=[TWO_MAILS])
        self.refused('Already', 'sent', items=[TWO_MAILS + ':nope'])
        self.plan(say='ok')
        self.actions.perform('sent', {'items': [TWO_MAILS + ':reminder']})
        self.assertEqual(self.asked()[0]['args'], ['sent', TWO_MAILS + ':reminder'])

    def test_form_actions_need_a_waiting_form(self):
        for name in ('noid', 'checkform'):
            with self.subTest(name=name):
                self.refused('not waiting on a form', name, ref=SENT)

    def test_noid_that_changed_nothing_is_reported(self):
        self.assertFalse(self.actions.perform('noid', {'ref': SHEET})['ok'])

    def test_the_tools_words_are_passed_on(self):
        self.plan(say='It asks for ‘your’ name')
        self.assertEqual(self.actions.perform('checkform', {'ref': SHEET}), {'ok': True, 'said': 'It asks for ‘your’ name'})

    def test_failure_is_a_failure(self):
        self.plan(say='Another run of this tool is still working.', exit=1)
        self.assertEqual(self.actions.perform('chase', {}), {'ok': False, 'said': 'Another run of this tool is still working.'})

    def test_silence_still_says_something(self):
        self.assertTrue(self.actions.perform('chase', {})['said'])
        self.plan(exit=3)
        self.assertTrue(self.actions.perform('chase', {})['said'])

    def test_a_hanging_tool_is_stopped_and_the_next_works(self):
        self.plan(sleep=30)
        self.actions.patience = 1
        result = self.actions.perform('chase', {})
        self.assertFalse(result['ok'])
        self.assertIn('too long', result['said'])
        self.plan(say='fine')
        self.actions.patience = 60
        self.assertTrue(self.actions.perform('chase', {})['ok'])

    def test_a_missing_tool_is_explained(self):
        self.launcher.unlink()
        with self.assertRaisesRegex(Problem, 'not there any more'):
            self.actions.perform('chase', {})

    def test_limits(self):
        for limit in (0, 51, '5', None, True, 2.5):
            with self.subTest(limit=limit):
                self.refused('1 to 50', 'letters', limit=limit)
        self.actions.perform('forms', {'limit': 5})
        self.assertEqual(self.asked()[0]['args'], ['forms', '--limit', '5'])

    def test_reply_goes_through_a_file_that_is_removed(self):
        self.plan(change={SENT: {'state': 'done'}}, say='They say it is done.')
        text = 'It’s "deleted"\n--\n$x `y`'
        self.assertTrue(self.actions.perform('reply', {'ref': SENT, 'text': text})['ok'])
        self.assertEqual((self.asked()[0]['args'][:2], self.asked()[0]['reply']), (['reply', SENT], text))
        self.assertEqual(os.listdir(str(self.own)), [])
        self.plan(sleep=30)
        self.actions.patience = 1
        self.actions.perform('reply', {'ref': SENT, 'text': text})
        self.assertEqual(os.listdir(str(self.own)), [])

    def test_empty_reply_is_refused(self):
        self.refused('empty', 'reply', ref=SENT, text=' \n')
        self.refused('empty', 'reply', ref=SENT)

    def test_number(self):
        for number in ('', ' ', 'x' * 61, None):
            with self.subTest(number=number):
                self.refused('up to 60', 'number', ref=SENT, number=number)
        self.refused('dash', 'number', ref=SENT, number='--page')
        self.plan(change={SENT: {'their_ref': 'ABC 12'}})
        self.assertTrue(self.actions.perform('number', {'ref': SENT, 'number': ' ABC 12 '})['ok'])
        self.assertEqual(self.asked()[0]['args'], ['list', '--theirs', SENT, 'ABC 12'])

    def test_open(self):
        self.refused('no such page', 'open', page='../state.json')
        self.refused('no send page', 'open', page='send')
        (self.home / 'outbox').mkdir()
        page = self.home / 'outbox' / 'send.html'
        page.write_text('', encoding='utf-8')
        self.assertTrue(self.actions.perform('open', {'page': 'send'})['ok'])
        self.browser.assert_called_once_with(page.resolve().as_uri())

    def test_notes(self):
        self.actions.perform('note_add', {'ref': SENT, 'text': 'hello'})
        note = store.load_notes(self.own)[SENT][0]
        self.assertEqual(note['text'], 'hello')
        self.assertTrue(self.actions.perform('note_delete', dict(note, ref=SENT))['ok'])
        self.assertEqual(store.load_notes(self.own), {})
        with self.assertRaisesRegex(Problem, 'empty'):
            self.actions.perform('note_add', {'ref': SENT})


@unittest.skipUnless(REAL_TOOL.is_file(), 'the f-ck_data_brokers clone is not beside this project')
class RealToolTests(ActionCase):
    """The tool itself, working on a temporary copy of the made-up data."""

    def setUp(self):
        super().setUp()
        self.actions = Actions(str(REAL_TOOL), self.home, self.own)

    def do(self, name, **params):
        result = self.actions.perform(name, params)
        self.assertTrue(result['ok'], result['said'])
        return result['said']

    def test_mark_as_sent(self):
        self.do('sent', items=[LETTER, SHEET])
        self.assertEqual([self.request(ref)['state'] for ref in (LETTER, SHEET)], ['sent', 'sent'])
        self.do('sent', items=[TWO_MAILS + ':reminder'])
        self.assertEqual([item['label'] for item in source.read_state(self.home)['mail'] if item['ref'] == TWO_MAILS], ['answer-wants_id'])

    def test_it_demands_id(self):
        self.do('noid', ref=SHEET)
        self.assertEqual(self.request(SHEET)['state'], 'id_wall')

    def test_reply(self):
        self.do('reply', ref=SENT, text='We have deleted your personal information.')
        self.assertEqual(self.request(SENT)['state'], 'done')

    def test_number(self):
        self.do('number', ref=SENT, number='ABC 12')
        self.assertEqual(self.request(SENT)['their_ref'], 'ABC 12')

    def test_chase(self):
        self.assertIn('Dogwood Leads', self.do('chase'))

    def test_letters_then_the_send_page(self):
        before = len(source.read_state(self.home)['requests'])
        self.do('letters', limit=1)
        self.assertEqual(len(source.read_state(self.home)['requests']), before + 1)
        self.do('open', page='send')

    def test_forms_page_is_made_when_missing_without_new_forms(self):
        before = len(source.read_state(self.home)['requests'])
        self.do('open', page='forms')
        self.assertEqual(len(source.read_state(self.home)['requests']), before)
        self.browser.assert_called_once_with((self.home / 'outbox' / 'forms.html').resolve().as_uri())


if __name__ == '__main__':
    unittest.main()
