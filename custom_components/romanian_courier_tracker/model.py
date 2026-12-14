"""Pure local registry. No access to network or Home Assistant."""
from email.utils import parseaddr
from html import unescape
import re

DOMAIN = 'romanian_courier_tracker'
CARRIERS = ('FAN Courier', 'SAMEDAY', 'Cargus', 'GLS', 'DPD', 'Poșta Română',
            'DHL', 'UPS', 'FedEx', 'Dragon Star Curier', 'Packeta', 'InPost',
            'Cainiao', 'YunExpress', 'Bookurier', 'Other')
STATES = ('unknown', 'not_found', 'in_transit', 'ready_to_be_picked_up',
          'undelivered', 'delivered', 'returned', 'expired', 'alert')
LABEL = re.compile(r'\bAWB\b\s*(?:(?:nr\.?|numărul|number)\s*)?[:#-]?\s*([a-z0-9-]{6,40})(?![\w-])', re.I | re.ASCII)


def normalize(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?=[A-Za-z0-9-]*[0-9])[A-Za-z0-9][A-Za-z0-9-]{4,38}[A-Za-z0-9]', value.strip()):
        raise ValueError('Invalid tracking number')
    return value.strip().upper()


def extract(data, entry_id, senders):
    if not entry_id or data.get('entry_id') != entry_id:
        return None
    sender = parseaddr(str(data.get('sender', '')))[1].casefold()
    if not sender or sender not in senders:
        return None
    text = ' '.join(str(data.get(k) or '')[:30000] for k in ('subject', 'text'))
    text = unescape(re.sub(r'<[^<>]{1,512}>', ' ', text)).replace('\xa0', ' ')
    numbers = {m.upper() for m in LABEL.findall(text)}
    if len(numbers) != 1:
        return None
    try:
        number = normalize(numbers.pop())
    except ValueError:
        return None
    matches = [c for c in CARRIERS[:-1] if re.search(r'\b' + re.escape(c).replace(r'\ ', r'\s*') + r'\b', text, re.I)]
    return number, matches[0] if len(matches) == 1 else 'Other'


def put(rows, number, carrier, source, status='unknown'):
    key = normalize(number)
    if carrier not in CARRIERS or status not in STATES:
        raise ValueError('Invalid package')
    old = rows.get(key)
    if old and old['carrier'] != carrier and 'Other' not in (carrier, old['carrier']):
        raise ValueError('Conflicting carriers')
    if not old and len(rows) >= 300:
        raise ValueError('Package limit reached')
    item = dict(old or {'carrier': carrier, 'source': source, 'status': 'unknown'})
    if carrier != 'Other':
        item['carrier'] = carrier
    if source == '17track':
        item.update(status=status, synced=True)
    rows[key] = item


def merge(rows, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('packages'), list):
        raise ValueError('Invalid response')
    result = {k: dict(v, synced=False) if 'synced' in v else v for k, v in rows.items()}
    seen = set()
    for p in payload['packages']:
        if not isinstance(p, dict) or not isinstance(p.get('status'), str):
            raise ValueError('Invalid package')
        key = normalize(p.get('tracking_number'))
        if key in seen:
            raise ValueError('Ambiguous tracking number')
        seen.add(key)
        status = '_'.join(p['status'].lower().split())
        put(result, key, 'Other', '17track', status if status in STATES else 'unknown')
    return result


def public(rows, healthy):
    return [{'carrier': v['carrier'], 'ending': k[-4:], 'source': v['source'],
             'status': v['status'] if healthy and v.get('synced') else 'unknown'}
            for k, v in rows.items()]
