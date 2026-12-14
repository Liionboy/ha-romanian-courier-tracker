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
from .model import CARRIERS, DOMAIN, extract, mail_status, merge, normalize, public, put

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

    async def modify(self, awb, carrier=None, source='manual', status='unknown'):
        async with self.lock:
            rows = self.data.copy()
            try:
                if carrier is None:
                    rows.pop(normalize(awb), None)
                else:
                    put(rows, awb, carrier, source, status)
            except ValueError as err:
                raise HomeAssistantError(str(err)) from None
            await self.commit(rows)

    async def mail(self, event):
        senders = {s.strip().casefold() for s in self.settings['senders'].split(',')}
        parsed = extract(event.data, self.settings['imap_id'], senders)
        if parsed:
            try:
                await self.modify(*parsed, source='imap', status=mail_status(event.data))
            except HomeAssistantError:
                _LOGGER.warning('Skipped conflicting message or full registry')

    async def read_account(self):
        account = self.settings.get('track_id')
        if not account:
            raise HomeAssistantError('Select a 17TRACK account in Configure first')
        async with asyncio.timeout(30):
            response = await self.hass.services.async_call(
                'seventeentrack', 'get_packages', {'config_entry_id': account},
                blocking=True, return_response=True)
        return merge(self.data, response)

    async def track(self, awb, carrier):
        # An explicit user action only; IMAP never calls this path.
        async with self.lock:
            if not self.settings.get('track_id') or self.closed:
                raise HomeAssistantError('Select a 17TRACK account in Configure first')
            try:
                number = normalize(awb)
                rows = await self.read_account()
                put(rows, number, carrier, 'manual')
            except Exception:
                raise HomeAssistantError('Cannot validate number, carrier or 17TRACK account; nothing sent') from None
            item = rows[number]
            self.healthy = True
            if item.get('synced'):
                await self.commit(rows)
                return
            if item.get('pending'):
                raise HomeAssistantError('Registration not confirmed. Check 17TRACK before removing and retrying.')
            # Persist the guard first: no auto-retry after an ambiguous timeout or restart.
            item['pending'] = True
            await self.commit(rows)
            if self.closed:
                return
            try:
                async with asyncio.timeout(30):
                    await self.hass.services.async_call('seventeentrack', 'add_package', {
                        'config_entry_id': self.settings['track_id'],
                        'package_tracking_number': number,
                        'package_friendly_name': carrier,
                    }, blocking=True)
            except Exception:
                raise HomeAssistantError('Registration unconfirmed. Check 17TRACK; no automatic retry.') from None
        await self.sync()

    async def sync(self, now=None):
        async with self.lock:
            if self.closed:
                return
            try:
                rows = await self.read_account()
                self.healthy = True
                await self.commit(rows)
            except Exception:
                self.healthy = False
                if not self.closed:
                    self.async_set_updated_data(self.data)
                    _LOGGER.warning('17TRACK unavailable or invalid response')
                return False
            return True

    def packages(self):
        return public(self.data, self.healthy)


async def async_setup_entry(hass, entry):
    reg = entry.runtime_data = Registry(hass, entry)
    reg.data = await reg.store.async_load() or {}
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])

    async def handle(call):
        if call.service == 'refresh':
            if not reg.settings.get('track_id') or not await reg.sync():
                raise HomeAssistantError('Check the selected 17TRACK account')
        elif call.service == 'track_package':
            await reg.track(call.data['awb'], call.data['carrier'])
        else:
            await reg.modify(call.data['awb'], call.data.get('carrier'))

    for action in ('add_package', 'remove_package', 'track_package', 'refresh'):
        schema = {vol.Required('awb'): str}
        if action == 'refresh':
            schema = {}
        elif action in ('add_package', 'track_package'):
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
    for action in ('add_package', 'remove_package', 'track_package', 'refresh'):
        hass.services.async_remove(DOMAIN, action)
    async with entry.runtime_data.lock:
        return True


async def async_remove_entry(hass, entry):
    await Store(hass, 1, f'{DOMAIN}.{entry.entry_id}').async_remove()
