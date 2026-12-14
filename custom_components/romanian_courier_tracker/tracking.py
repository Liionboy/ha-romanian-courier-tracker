"""Experimental public parcel forms. Never follow redirects or fetch private details."""
import asyncio
from html.parser import HTMLParser
import json
import time

URLS = {
    'Cargus': 'https://www.cargus.ro/en/personal/track-your-parcel/',
    'FAN Courier': 'https://www.fancourier.ro/limit-tracking.php',
    'GLS': 'https://gls-group.com/app/service/open/rest/RO/ro/rstt029',
}
FINAL = {'delivered', 'returned', 'cancelled'}
FAN = {'H0':'in_transit', 'H10':'in_transit', 'H3':'in_transit', 'H4':'in_transit',
       'C1':'out_for_delivery', 'S1':'out_for_delivery', 'S2':'delivered',
       'S43':'returned', 'S56':'ready_to_be_picked_up'}
GLS = {'PREADVICE':'created', 'INTRANSIT':'in_transit', 'INWAREHOUSE':'in_transit',
       'INDELIVERY':'out_for_delivery', 'DELIVERED':'delivered', 'NOTDELIVERED':'undelivered',
       'CANCELLED':'cancelled'}
CARGUS = {'in transit':'in_transit', 'out for delivery':'out_for_delivery',
          'in delivery':'out_for_delivery', 'delivered':'delivered', 'parcel delivered':'delivered',
          'returned to sender':'returned', 'ready for pickup':'ready_to_be_picked_up',
          'delivery failed':'undelivered', 'not delivered':'undelivered', 'cancelled':'cancelled'}


class PublicError(ValueError):
    """Safe error category only, never raw provider data."""


class CargusHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag in ('img','input','br','hr','link','meta','source','path','use','wbr'):
            return
        classes = (dict(attrs).get('class') or '').split()
        field = next((c for c in ('not-found-response','trk-status-container','trk-title') if c in classes), None)
        if field:
            self.parts.append([field, []])
        self.stack.append((tag, self.parts[-1] if field else (self.stack[-1][1] if self.stack else None)))

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if self.stack and self.stack[-1][1] and self.stack[-1][0] not in ('script','style'):
            self.stack[-1][1][1].append(data)


def cargus(text, number):
    parser = CargusHTML()
    parser.feed(text)
    parser.close()
    parts = [(key, ' '.join(' '.join(bits).split()).casefold()) for key, bits in parser.parts]
    if parts == [('not-found-response', 'parcel not found')]:
        return 'not_found'
    values = [v for k,v in parts if k == 'trk-status-container']
    titles = [v for k,v in parts if k == 'trk-title']
    if len(values) != 1 or len(titles) != 1 or len(parts) != 2:
        raise PublicError('unrecognized_response')
    if number.casefold() not in titles[0].replace(':',' ').replace('#',' ').split():
        raise PublicError('unmatched_number')
    return CARGUS.get(values[0].removeprefix('status:').strip(), 'unknown')


def parse(carrier, number, status, text):
    if status in (401,403,429):
        raise PublicError('rate_limited' if status == 429 else 'browser_required')
    if carrier == 'Cargus' and status == 200:
        return cargus(text, number)
    if status not in (200,404,422):
        raise PublicError('unavailable')
    try:
        body = json.loads(text)
        if carrier == 'FAN Courier':
            if status == 422 and body.get('message'):
                raise PublicError('invalid_format')
            if status != 200 or str(body['awbNumber']).upper() != number:
                raise PublicError('unmatched_number')
            if not isinstance(body['events'], list) or not body['events']:
                raise PublicError('missing_events')
            codes = [event['id'] for event in body['events']]
            return FAN.get(codes[-1], 'unknown')
        if carrier == 'GLS':
            if status == 404 and body.get('lastError') == 'E000':
                return 'not_found'
            parcels = body['tuStatus']
            if status != 200 or not isinstance(parcels,list) or len(parcels) != 1 or str(parcels[0]['tuNo']).upper() != number:
                raise PublicError('unmatched_number')
            current = [v['status'] for v in parcels[0]['progressBar']['statusBar'] if v['imageStatus'] == 'CURRENT']
            if len(current) == 1:
                return GLS.get(current[0].upper(), 'unknown')
    except (KeyError, AttributeError, IndexError, TypeError, json.JSONDecodeError):
        pass
    raise PublicError('unrecognized_response')


async def fetch(session, carrier, number):
    url = URLS[carrier]
    async with asyncio.timeout(15):
        if carrier == 'FAN Courier':
            from aiohttp import FormData
            data = FormData(default_to_multipart=True)
            for k,v in [('action','get_awb'), ('awb',number), ('lang','ro-RO')]:
                data.add_field(k,v)
            request = session.post(url, data=data, allow_redirects=False)
        else:
            params = {'tracking_number':number} if carrier == 'Cargus' else {
                'match':number, 'type':'', 'caller':'witt002', 'millis':str(int(time.time()*1000))}
            request = session.get(url, params=params, allow_redirects=False)
        async with request as response:
            data = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                data.extend(chunk)
                if len(data) > 1500000:
                    raise PublicError('oversize')
            return parse(carrier, number, response.status, data.decode('utf-8'))
