"""Run on an isolated GitHub runner only, without private accounts."""
import asyncio
from pathlib import Path
import shutil
import tempfile
from homeassistant import bootstrap, core, loader

DOMAIN = 'romanian_courier_tracker'


async def test(path):
    shutil.copytree('custom_components', Path(path)/'custom_components')
    hass = core.HomeAssistant(path)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict({'homeassistant': {'time_zone': 'Europe/Bucharest'}}, hass)
    await hass.async_start()
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={'source': 'user'})
    assert result['type'] == 'form', result
    result = await flow.async_configure(result['flow_id'], {})
    assert result['type'] == 'create_entry', result
    entry = result['result']
    await hass.async_block_till_done()
    assert entry.state.value == 'loaded', entry.state
    async def call(name, **kwargs):
        await hass.services.async_call(DOMAIN, name, kwargs, blocking=True)
        await hass.async_block_till_done()
    def total():
        return hass.states.get('sensor.courier_total')
    assert total().state == '0'
    data = {'awb':'00123456789', 'carrier':'SAMEDAY'}
    await call('add_package', **data)
    await call('add_package', **data)
    assert total().state == '1' and data['awb'] not in str(total().attributes)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert total().state == '1'
    await call('remove_package', awb=data['awb'])
    assert total().state == '0'
    from unittest.mock import patch
    calls = []
    payload = {'parcels':[{'parcelId':'00223344','operations':[{'operationCode':12}]}]}
    class Response:
        status = 200
        content_type = 'application/json'
        async def __aenter__(self):
            self.content = self
            return self
        async def __aexit__(self, *exc):
            pass
        async def iter_chunked(self, size):
            import json
            yield json.dumps(payload).encode()
    class Session:
        def post(self, url, json, allow_redirects):
            assert url == 'https://api.dpd.ro/v1/track' and allow_redirects is False
            assert json == {'parcels':[{'parcelId':'00223344'}],'language':'RO',
                            'lastOperationOnly':True,'userName':'fixture','password':'synthetic'}
            calls.append(url)
            return Response()
    with patch('custom_components.romanian_courier_tracker.async_get_clientsession',return_value=Session()):
        options = hass.config_entries.options
        form = await options.async_init(entry.entry_id)
        result = await options.async_configure(form['flow_id'], {'dpd_user':'fixture',
            'dpd_password':'synthetic','imap_id':'mail','senders':'shop@example.org'})
        assert result['type'] == 'create_entry', result['type']
        await hass.async_block_till_done()
        hass.bus.async_fire('imap_content', {'entry_id':'mail','sender':'shop@example.org',
            'subject':'SAMEDAY AWB: 00123456789','text':'Status: În curs de livrare'})
        await hass.async_block_till_done()
        assert not calls and total().attributes['packages'][0]['status'] == 'out_for_delivery'
        await call('track_dpd', awb='00223344')
        assert len(calls) == 1 and hass.states.get('sensor.courier_out_for_delivery').state == '2'
        payload['parcels'][0]['operations'][0]['operationCode'] = -14
        await call('refresh')
        assert hass.states.get('sensor.courier_delivered').state == '1'
        payload['parcels'] = []
        from homeassistant.exceptions import HomeAssistantError
        try:
            await call('refresh')
        except HomeAssistantError:
            pass
        else:
            raise AssertionError('missing parcel not detected')
        assert hass.states.get('sensor.courier_delivered').state == '0'
        await call('remove_package', awb='00223344')
        await call('refresh')
        assert len(calls) == 3
    await hass.config_entries.async_remove(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, 'add_package')
    await hass.async_stop()
    print('Core lifecycle verified')


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(test(folder))
