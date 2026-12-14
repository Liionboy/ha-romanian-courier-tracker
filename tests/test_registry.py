import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/romanian_courier_tracker'
sys.path.insert(0, str(ROOT))
from model import extract, normalize, put, merge, public, CARRIERS


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.mail = dict(entry_id='a', sender='Shop <notify@example.org>', subject='SAMEDAY', text='AWB: <b>00123456789</b>')
        self.rows = {}
        put(self.rows, '00123456789', 'SAMEDAY', 'manual')
        self.p = {'tracking_number': '00123456789', 'status': 'In Transit'}

    def parse(self):
        return extract(self.mail, 'a', {'notify@example.org'})

    def test_extract(self):
        self.assertEqual(self.parse(), ('00123456789', 'SAMEDAY'))

    def test_carriers(self):
        for c in CARRIERS[:-1]:
            self.mail['subject'] = c
            self.assertEqual(self.parse()[1], c)

    def test_sender(self):
        self.mail['sender'] = 'notify@example.org <other@example.org>'
        self.assertIsNone(self.parse())

    def test_mailbox(self):
        self.mail['entry_id'] = 'b'
        self.assertIsNone(self.parse())

    def test_multiple(self):
        self.mail['subject'] += ' AWB: 9876543210'
        self.assertIsNone(self.parse())

    def test_ambiguous_brand(self):
        self.mail['subject'] += ' GLS'
        self.assertEqual(self.parse()[1], 'Other')

    def test_no_order(self):
        self.mail['text'] = 'Comanda: 1234567890, PIN: 111111'
        self.assertIsNone(self.parse())

    def test_invalid(self):
        for value in (None, '', '12', '123456789&', 'abcdef', 'https://x/123456', '1'*41):
            with self.assertRaises(ValueError):
                normalize(value)

    def test_manual(self):
        self.assertEqual(normalize('  xx123456ro '), 'XX123456RO')

    def test_conflict(self):
        with self.assertRaises(ValueError):
            put(self.rows, '00123456789', 'GLS', 'imap')

    def test_dedup(self):
        rows = merge(self.rows, {'packages': [self.p]})
        put(rows, *self.parse(), 'imap')
        self.assertEqual(len(rows), 1)
        self.assertEqual(public(rows, True)[0], dict(carrier='SAMEDAY', ending='6789', pending=False, source='manual', status='in_transit', status_source='17track'))

    def test_failure(self):
        rows = merge(self.rows, {'packages': [self.p]})
        self.assertEqual(public(rows, False)[0]['status'], 'unknown')
        self.assertEqual(public(merge(rows, {'packages': []}), True)[0]['status'], 'unknown')

    def test_partial(self):
        for payload in (None, {}, {'packages': [self.p, {}]}, {'packages': [self.p]*2}):
            with self.assertRaises(ValueError):
                merge(self.rows, payload)
            self.assertNotIn('synced', next(iter(self.rows.values())))

    def test_new(self):
        self.p['status'] = 'Ready to be picked up'
        rows = merge({}, {'packages': [self.p]})
        self.assertEqual(public(rows, True)[0]['status'], 'ready_to_be_picked_up')
        self.assertNotIn('00123456789', str(public(rows, True)))

    def test_unknown(self):
        self.p['status'] = 'unrecognized'
        self.assertEqual(public(merge({}, {'packages': [self.p]}), True)[0]['status'], 'unknown')

    def test_metadata(self):
        for path in ROOT.rglob('*.json'):
            json.loads(path.read_text())
        services = json.loads((ROOT/'services.yaml').read_text())
        self.assertEqual(services['add_package']['fields']['carrier']['selector']['select']['options'], list(CARRIERS))

    def test_mail_status(self):
        from model import mail_status
        for text, expected in [('Status: Livrat', 'delivered'), ('Status colet: În curs de livrare', 'out_for_delivery'), ('Status: Nelivrat', 'undelivered'), ('Stare: În tranzit', 'in_transit')]:
            self.assertEqual(mail_status({'text':text}), expected)

    def test_mail_ambiguous(self):
        from model import mail_status
        for text in ['Status: nu a fost livrat', 'Livrat?', 'Status: Livrat\nStare: În tranzit', 'Status: Livrat mâine']:
            self.assertEqual(mail_status({'text':text}), 'unknown')

    def test_terminal_mail(self):
        for state in ['delivered', 'in_transit']:
            put(self.rows, '00123456789', 'SAMEDAY', 'imap', state)
        self.assertEqual(public(self.rows, False)[0]['status'], 'delivered')

    def test_account_priority(self):
        put(self.rows, '00123456789', 'SAMEDAY', 'imap', 'out_for_delivery')
        rows = merge(self.rows, {'packages':[self.p]})
        self.assertEqual(public(rows, True)[0]['status_source'], '17track')
        self.assertEqual(public(rows, False)[0]['status_source'], 'imap')
