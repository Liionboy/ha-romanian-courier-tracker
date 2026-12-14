"""Romanian Courier Tracker."""
import asyncio
from datetime import timedelta
import logging
import probatio as vol
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from .model import CARRIERS, DOMAIN, extract, merge, normalize, public, put

_LOGGER = logging.getLogger(__name__)


class Registry(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.store = Store(hass, 1, f'{DOMAIN}.{entry.entry_id}', private=True)
        self.settings = entry.options or entry.data
        self.lock = asyncio.Lock()
        self.healthy = False
        self.closed = False
        self.data = {}

    async def commit(self, rows):
        if self.closed:
            return
        if rows != self.data:
            await self.store.async_save(rows)
        self.async_set_updated_data(rows)

    async def modify(self, awb, carrier=None, source='manual'):
        async with self.lock:
            rows = self.data.copy()
            try:
                if carrier is None:
                    rows.pop(normalize(awb), None)
                else:
                    put(rows, awb, carrier, source)
            except ValueError as err:
                raise HomeAssistantError(str(err)) from None
            await self.commit(rows)

    async def mail(self, event):
        senders = {s.strip().casefold() for s in self.settings['senders'].split(',')}
        parsed = extract(event.data, self.settings['imap_id'], senders)
        if parsed:
            try:
                await self.modify(*parsed, source='imap')
            except HomeAssistantError:
                _LOGGER.warning('Skipped conflicting message or full registry')

    async def sync(self, now=None):
        async with self.lock:
            if self.closed:
                return
            try:
                async with asyncio.timeout(30):
                    response = await self.hass.services.async_call(
                        'seventeentrack', 'get_packages',
                        {'config_entry_id': self.settings['track_id']},
                        blocking=True, return_response=True)
                rows = merge(self.data, response)
                self.healthy = True
                await self.commit(rows)
            except Exception:
                self.healthy = False
                if not self.closed:
                    self.async_set_updated_data(self.data)
                    _LOGGER.warning('17TRACK unavailable or invalid response; status unknown')

    def packages(self):
        return public(self.data, self.healthy)


async def async_setup_entry(hass, entry):
    reg = entry.runtime_data = Registry(hass, entry)
    reg.data = await reg.store.async_load() or {}
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])

    async def handle(call):
        await reg.modify(call.data['awb'], call.data.get('carrier'))

    for action in ('add_package', 'remove_package'):
        schema = {vol.Required('awb'): str}
        if action == 'add_package':
            schema[vol.Required('carrier')] = vol.In(CARRIERS)
        hass.services.async_register(DOMAIN, action, handle, schema=vol.Schema(schema))
    if reg.settings.get('imap_id') and reg.settings.get('senders'):
        entry.async_on_unload(hass.bus.async_listen('imap_content', reg.mail))
    if reg.settings.get('track_id'):
        entry.async_on_unload(async_track_time_interval(hass, reg.sync, timedelta(minutes=30)))
        entry.async_create_background_task(hass, reg.sync(), 'initial courier sync')
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR]):
        return False
    entry.runtime_data.closed = True
    for action in ('add_package', 'remove_package'):
        hass.services.async_remove(DOMAIN, action)
    async with entry.runtime_data.lock:
        return True


async def async_remove_entry(hass, entry):
    await Store(hass, 1, f'{DOMAIN}.{entry.entry_id}').async_remove()
