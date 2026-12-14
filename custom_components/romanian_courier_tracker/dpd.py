"""DPD Romania /v1/track. See https://api.dpd.ro/api/docs/ §2.3 and §4.1."""
import asyncio
import json

URL = 'https://api.dpd.ro/v1/track'
CODES = {1:'in_transit', 2:'in_transit', 11:'in_transit', 12:'out_for_delivery',
         -14:'delivered', 21:'in_transit', 39:'in_transit', 44:'undelivered',
         124:'returned', 134:'ready_to_be_picked_up', 148:'created',
         181:'delayed', 128:'cancelled'}


def parse_response(payload, numbers):
    if not isinstance(payload, dict) or payload.get('error') is not None or not isinstance(payload.get('parcels'), list):
        raise ValueError('Invalid DPD response')
    result = {}
    seen = set()
    for parcel in payload['parcels']:
        if not isinstance(parcel, dict):
            raise ValueError('Invalid parcel')
        number = parcel.get('parcelId')
        if number not in numbers or number in seen:
            raise ValueError('Ambiguous response')
        seen.add(number)
        ops = parcel.get('operations')
        if parcel.get('error') is not None or not isinstance(ops, list) or len(ops) != 1:
            continue
        op = ops[0]
        if not isinstance(op, dict) or type(op.get('operationCode')) is not int:
            continue
        result[number] = CODES.get(op['operationCode'], 'unknown')
    return result


async def fetch(session, settings, numbers):
    if not 1 <= len(numbers) <= 10:
        raise ValueError('Invalid parcel count')
    body = {'userName': settings['dpd_user'], 'password': settings['dpd_password'],
            'language':'RO', 'lastOperationOnly':True,
            'parcels':[{'parcelId': number} for number in numbers]}
    async with asyncio.timeout(15):
        async with session.post(URL, json=body, allow_redirects=False) as response:
            if response.status != 200 or response.content_type != 'application/json':
                raise ValueError('DPD unavailable')
            data = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                data.extend(chunk)
                if len(data) > 524288:
                    raise ValueError('Response too large')
    return parse_response(json.loads(data), numbers)
