import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/romanian_courier_tracker'
sys.path.insert(0, str(ROOT))
from model import extract, normalize, put, public, CARRIERS


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.mail = dict(entry_id='a', sender='Shop <notify@example.org>', subject='SAMEDAY', text='AWB: <b>00123456789</b>')
        self.rows = {}
        put(self.rows, '00123456789', 'SAMEDAY', 'manual')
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
        put(self.rows, *self.parse(), 'imap')
        self.assertEqual(len(self.rows), 1)
        self.assertNotIn('00123456789', str(public(self.rows, {})))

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
        self.assertEqual(public(self.rows, {})[0]['status'], 'delivered')

    def test_direct_is_explicit(self):
        rows = {}
        put(rows, '00223344', 'DPD', 'imap', 'in_transit')
        self.assertFalse(public(rows, {})[0]['direct'])
        put(rows, '00223344', 'DPD', 'dpd')
        self.assertEqual(public(rows, {'00223344':'delivered'})[0]['status'], 'delivered')
        self.assertEqual(public(rows, {})[0]['status'], 'unknown')

    def test_codes(self):
        from dpd import parse_response
        for code, expected in [(12,'out_for_delivery'),(-14,'delivered'),(44,'undelivered'),(134,'ready_to_be_picked_up'),(124,'returned'),(1,'in_transit'),(999,'unknown')]:
            parcel = {'parcelId':'123456', 'operations':[{'operationCode':code}]}
            self.assertEqual(parse_response({'parcels':[parcel]}, ['123456']), {'123456':expected})

    def test_incomplete(self):
        from dpd import parse_response
        good = {'parcelId':'123456', 'operations':[{'operationCode':12}]}
        for bad in [{'error':{}}, {'operations':[]}, {'operations':[{'operationCode':True}]}]:
            self.assertEqual(parse_response({'parcels':[good,dict(bad,parcelId='654321')]}, ['123456','654321']), {'123456':'out_for_delivery'})
        for payload in [None, {}, {'error':{}, 'parcels':[]}, {'parcels':[good,good]}, {'parcels':[{'parcelId':'654321'}]}]:
            with self.assertRaises(ValueError):
                parse_response(payload, ['123456'])

    def test_no_intermediary(self):
        for path in ROOT.rglob('*'):
            if path.suffix in ('.py','.yaml','.json'):
                for name in ('17track','seventeentrack'):
                    self.assertNotIn(name, path.read_text().lower())
