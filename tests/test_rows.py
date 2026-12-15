import unittest

from fdbc.actions import NAMES, waiting_to_go
from fdbc.rows import build_rows, totals

from . import support

DAY = 86400
SEND, FORMS, CHASE = ('open', {'page': 'send'}), ('open', {'page': 'forms'}), ('chase', {})


def ref(number):
    return 'req-%08x' % number


def sent(number, label=''):
    return 'sent', {'items': [ref(number) + label]}


class RowCase(unittest.TestCase):
    def setUp(self):
        self.state = support.fixture()

    def rows(self, notes=None):
        return {row['ref']: row for row in build_rows(self.state, notes or {}, support.NOW)}

    def row(self, number):
        return self.rows()[ref(number)]

    def action(self, number):
        action = self.row(number)['action']
        return action and (action['why'], [(button['do'], button['params']) for button in action['buttons']])


class StageTests(RowCase):
    def test_every_stage(self):
        expected = {1: 'letter written, not sent', 2: 'form ready to fill in', 3: 'sent, waiting', 8: 'they said "received"',
                    9: 'you answered their excuse', 10: 'answer written, not sent', 11: 'they want their form filled in',
                    12: 'their form demands ID', 13: 'their address is dead', 14: 'refused twice', 17: 'they say deleted', 18: 'they hold nothing'}
        rows = self.rows()
        for number, stage in expected.items():
            with self.subTest(stage=stage):
                self.assertEqual(rows[ref(number)]['stage'], stage)
                self.assertFalse(rows[ref(number)]['new_stage'])

    def test_unknown_stage_shows_raw_name_and_counts(self):
        row = self.row(19)
        self.assertEqual((row['stage'], row['new_stage'], row['action']), ('paused', True, None))
        self.assertEqual(totals(self.state, list(self.rows().values()))['made'], 22)

    def test_a_waiting_reminder_is_not_a_waiting_answer(self):
        self.assertEqual(self.row(7)['stage'], 'sent, waiting')


class ActionTests(RowCase):
    def test_letter_written(self):
        self.assertEqual(self.action(1), ('letter written, not sent', [SEND, sent(1)]))

    def test_forms(self):
        for number in (2, 11):
            with self.subTest(number=number):
                self.assertEqual(self.action(number), ('their form needs filling in', [
                    ('checkform', {'ref': ref(number)}), FORMS, sent(number), ('noid', {'ref': ref(number)})]))

    def test_mail_written_not_sent(self):
        for number, what in ((7, 'reminder'), (10, 'answer'), (16, 'final notice')):
            with self.subTest(what=what):
                self.assertEqual(self.action(number), (what + ' written, not sent', [SEND, sent(number)]))

    def test_several_mails_are_named_one_by_one(self):
        self.assertEqual(self.action(20), ('answer and reminder written, not sent', [
            SEND, sent(20, ':answer-wants_id'), sent(20, ':reminder')]))

    def test_overdue_gets_a_reminder(self):
        self.assertEqual(self.action(4), ('overdue: write a reminder', [CHASE]))

    def test_silent_after_a_reminder(self):
        self.assertEqual(self.action(6), ('silent after a reminder: complain', [CHASE]))

    def test_form_demands_id(self):
        self.assertEqual(self.action(12), ('their only form demands ID: complain', [CHASE]))

    def test_dead_address_has_no_button(self):
        self.assertEqual(self.action(13), ('their address is dead: look on their site for a new one', []))

    def test_final_notice_ignored(self):
        self.assertEqual(self.action(14), ('ignored the final notice: complain', [CHASE]))

    def test_reminded_last_week_needs_nothing(self):
        self.assertIsNone(self.action(5))
        self.assertTrue(self.row(5)['overdue'])

    def test_final_notice_still_running_needs_nothing(self):
        self.assertIsNone(self.action(15))

    def test_skipped_broker_is_not_chased(self):
        self.assertTrue(self.row(21)['overdue'])
        self.assertIsNone(self.action(21))

    def test_nothing_to_do(self):
        for number in (3, 8, 9, 17, 18, 22):
            with self.subTest(number=number):
                self.assertIsNone(self.action(number))

    def buttons(self):
        return [button for row in self.rows().values() for button in (row['action'] or {'buttons': []})['buttons']]

    def test_every_button_has_a_label_and_an_action_that_exists(self):
        for button in self.buttons():
            with self.subTest(button=button):
                self.assertTrue(button['label'])
                self.assertIn(button['do'], NAMES)

    def test_every_sent_button_is_one_the_program_accepts(self):
        offered = {item for button in self.buttons() if button['do'] == 'sent' for item in button['params']['items']}
        self.assertEqual(len(offered), 8)
        self.assertLessEqual(offered, waiting_to_go(self.state))


class FieldTests(RowCase):
    def test_plain_fields(self):
        row = self.row(8)
        self.assertEqual((row['company'], row['their_ref'], row['days_left'], row['overdue'], row['log']),
                         ('Hazel Insights', 'CASE-1001', 33, False, ['2026-12-01  Letter written.']))

    def test_days_left_only_while_waiting(self):
        self.assertEqual(self.row(4)['days_left'], -5)
        for number in (1, 17, 22):
            with self.subTest(number=number):
                self.assertIsNone(self.row(number)['days_left'])

    def test_only_requests_that_went_out_can_have_a_reply(self):
        for number, went_out in ((1, False), (2, False), (12, False), (3, True), (11, True), (14, True), (17, True), (22, True)):
            with self.subTest(number=number):
                self.assertEqual(self.row(number)['went_out'], went_out)

    def test_due_later_today_is_not_overdue(self):
        self.state['requests'][ref(3)]['due_at'] = support.NOW + 60
        self.assertEqual((self.row(3)['days_left'], self.row(3)['overdue']), (0, False))

    def test_notes_newest_first(self):
        notes = {ref(3): [{'at': '2026-12-14 23:02', 'text': 'old'}, {'at': '2026-12-15 09:00', 'text': 'new'}, {'at': '2026-12-15 09:00', 'text': 'newest'}]}
        self.assertEqual([note['text'] for note in self.rows(notes)[ref(3)]['notes']], ['newest', 'new', 'old'])

    def test_wrong_types_still_show(self):
        bad = {'ref': None, 'state': None, 'broker': ['x'], 'sent_at': '2026', 'due_at': 'soon', 'reminded': {}, 'log': None, 'answers': None, 'their_ref': 7}
        self.state['requests'] = {'req-bad': bad, 'req-none': None, 'req-nan': {'state': 'sent', 'due_at': float('nan')},
                                  'req-huge': {'state': 'sent', 'due_at': 10 ** 30, 'broker': 'gone'}}
        self.state['mail'] = [None, {'ref': ['x']}, 'x']
        self.state['skip'] = None
        rows = self.rows()
        self.assertEqual(len(rows), 4)
        self.assertEqual((rows['req-bad']['due_at'], rows['req-bad']['log'], rows['req-bad']['their_ref']), (0, [], '7'))
        self.assertEqual(rows['req-huge']['company'], 'gone')
        self.assertIsNone(rows['req-huge']['days_left'])

    def test_letters_and_profile_stay_out(self):
        text = repr(self.rows())
        for private in ('MADE-UP LETTER BODY', 'Avery', 'avery@example.com', 'Sampleville'):
            self.assertNotIn(private, text)


class TotalTests(RowCase):
    def totals(self):
        return totals(self.state, list(self.rows().values()))

    def test_totals(self):
        self.assertEqual(self.totals(), {'made': 22, 'unsent': 2, 'waiting': 11, 'overdue': 6, 'done': 2, 'refused': 4, 'by_letter': 3, 'by_form': 1})  # Viburnum Data counts: its request names no broker

    def test_uncontacted_leaves_out_what_the_tool_passes_over(self):
        self.state['requests'] = {}
        plain = {'name': 'X', 'email': 'a@example.com', 'website': 'https://x.example.com'}
        self.state['skip'] = ['skipped']
        for key, extra in (('app-x', {}), ('copy', {'same_as': 'other'}), ('skipped', {}), ('seller', {'business': True}),
                           ('abroad', {'only': ['eu']}), ('silent', {'email': '', 'website': ''})):
            with self.subTest(key=key):
                self.state['brokers'] = {key: dict(plain, **extra)}
                self.assertEqual((self.totals()['by_letter'], self.totals()['by_form']), (0, 0))

    def test_business_switch_counts_work_contact_sellers(self):
        self.state['business'] = True
        self.assertEqual(self.totals()['by_letter'], 4)

    def test_empty_state(self):
        self.state = {'requests': {}, 'brokers': {}, 'mail': []}
        self.assertEqual(set(self.totals().values()), {0})


if __name__ == '__main__':
    unittest.main()
