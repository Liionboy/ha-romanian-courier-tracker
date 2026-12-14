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
    await hass.config_entries.async_remove(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, 'add_package')
    await hass.async_stop()
    print('Core lifecycle verified')


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(test(folder))
