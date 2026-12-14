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
    sent = []
    packages = []

    async def get_packages(call):
        assert call.data['config_entry_id'] == 'demo'
        return {'packages': packages.copy()}

    async def add_package(call):
        sent.append(dict(call.data))

    hass.services.async_register('seventeentrack', 'get_packages', get_packages,
                                 supports_response=core.SupportsResponse.ONLY)
    hass.services.async_register('seventeentrack', 'add_package', add_package)
    hass.config_entries.async_update_entry(entry, options={
        'track_id': 'demo', 'imap_id':'mail', 'senders':'shop@example.org'})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    hass.bus.async_fire('imap_content', {'entry_id':'mail', 'sender':'shop@example.org',
        'subject':'SAMEDAY AWB: 00123456789', 'text':'Status: În curs de livrare'})
    await hass.async_block_till_done()
    assert not sent and total().attributes['packages'][0]['status'] == 'out_for_delivery'
    await call('track_package', **data)
    assert sent == [{'config_entry_id':'demo','package_tracking_number':data['awb'],
                     'package_friendly_name':'SAMEDAY'}]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    from homeassistant.exceptions import HomeAssistantError
    try:
        await call('track_package', **data)
    except HomeAssistantError as err:
        assert 'not confirmed' in str(err)
    else:
        raise AssertionError('Repeated unconfirmed transmission not blocked')
    packages.append({'tracking_number':data['awb'], 'status':'Delivered'})
    await call('refresh')
    await call('track_package', **data)
    assert len(sent) == 1 and hass.states.get('sensor.courier_delivered').state == '1'
    await hass.config_entries.async_remove(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, 'add_package')
    await hass.async_stop()
    print('Core lifecycle verified')


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(test(folder))
