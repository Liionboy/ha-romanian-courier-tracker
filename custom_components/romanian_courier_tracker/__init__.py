"""Romanian Courier Tracker."""
import asyncio
from datetime import timedelta
import logging
import probatio as vol
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from . import dpd, tracking
from time import time
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from .model import CARRIERS, DOMAIN, extract, mail_status, normalize, public, put

_LOGGER = logging.getLogger(__name__)


class Registry(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.store = Store(hass, 1, f'{DOMAIN}.{entry.entry_id}', private=True)
        self.settings = entry.options or entry.data
        self.lock = asyncio.Lock()
        self.current = {}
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
                    self.current.pop(normalize(awb), None)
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

    async def sync(self, now=None, awb=None):
        async with self.lock:
            if self.closed or not self.settings.get('dpd_user') or not self.settings.get('dpd_password'):
                raise HomeAssistantError('Configure DPD Romania API credentials first')
            rows = self.data.copy()
            if awb is not None:
                try:
                    put(rows, awb, 'DPD', 'dpd')
                except ValueError as err:
                    raise HomeAssistantError(str(err)) from None
            numbers = [key for key, row in rows.items() if row.get('direct') and row['carrier'] == 'DPD']
            if len(numbers) > 10:
                raise HomeAssistantError('Remove a tracked parcel first (limit 10)')
            if not numbers:
                return
            if awb is not None:
                await self.commit(rows)
            if self.closed:
                return
            try:
                self.current = await dpd.fetch(async_get_clientsession(self.hass), self.settings, numbers)
            except Exception:
                self.current = {}
            if not self.closed:
                self.async_set_updated_data(rows)
            if len(self.current) != len(numbers):
                if now is None:
                    raise HomeAssistantError('DPD did not confirm every parcel. Check credentials and AWBs. Tracking remains enabled until removal.')
                _LOGGER.warning('Incomplete DPD update; missing parcels marked unknown')

    async def web(self, now=None, *, awb=None, carrier=None, name=None):
        async with self.lock:
            if self.closed:
                return
            if awb is not None:
                rows = self.data.copy()
                try:
                    key = normalize(awb)
                    put(rows, key, carrier, 'public')
                except ValueError as err:
                    raise HomeAssistantError(str(err)) from None
                row = rows[key]
                if not row.get('web') and sum(bool(r.get('web')) for r in rows.values()) >= 10:
                    raise HomeAssistantError('Limit: 10 public AWBs')
                row.update(web=True, direct=True)
                if name:
                    row['name'] = name[:64]
                await self.commit(rows)
                keys = [key]
            else:
                keys = [key for key, row in self.data.items() if row.get('web')]
        failures = set()
        for key in keys:
            async with self.lock:
                row = self.data.get(key)
                if self.closed or not row or not row.get('web') or row.get('status') in tracking.FINAL:
                    continue
                if row.get('error') in ('browser_required','invalid_format','rate_limited') and now is not None:
                    continue
                if time() - row.get('checked', 0) < (1800 if row.get('error') == 'rate_limited' else 60):
                    if row.get('error'):
                        failures.add(row['error'])
                    continue
                error = None
                try:
                    state = await tracking.fetch(async_get_clientsession(self.hass), row['carrier'], key)
                    if state == 'unknown':
                        error = 'unmapped_status'
                except tracking.PublicError as exc:
                    state, error = 'unknown', str(exc)
                except Exception:
                    state, error = 'unknown', 'unavailable'
                checked = int(time())
                item = dict(row, status=state, checked=checked, error=error)
                if error:
                    failures.add(error)
                else:
                    history = row.get('history', [])
                    if not history or history[-1]['status'] != state:
                        item['history'] = (history + [{'status':state, 'at':checked}])[-8:]
                await self.commit({**self.data, key:item})
        if failures and now is None:
            raise HomeAssistantError('Public tracking: ' + ', '.join(sorted(failures)))

    def packages(self):
        return public(self.data, self.current)


async def async_setup_entry(hass, entry):
    reg = entry.runtime_data = Registry(hass, entry)
    reg.data = await reg.store.async_load() or {}
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])

    async def handle(call):
        if call.service == 'refresh':
            await reg.web()
            if reg.settings.get('dpd_user'):
                await reg.sync()
        elif call.service == 'track_package':
            await reg.web(**call.data)
        elif call.service == 'track_dpd':
            await reg.sync(awb=call.data['awb'])
        else:
            await reg.modify(call.data['awb'], call.data.get('carrier'))

    for action in ('add_package', 'remove_package', 'track_dpd', 'track_package', 'refresh'):
        schema = {vol.Required('awb'): str}
        if action == 'refresh':
            schema = {}
        elif action == 'track_package':
            schema[vol.Required('carrier')] = vol.In(list(tracking.URLS))
            schema[vol.Optional('name')] = str
        elif action == 'add_package':
            schema[vol.Required('carrier')] = vol.In(CARRIERS)
        hass.services.async_register(DOMAIN, action, handle, schema=vol.Schema(schema))
    entry.async_on_unload(async_track_time_interval(hass, reg.web, timedelta(minutes=30)))
    if any(row.get('web') for row in reg.data.values()):
        entry.async_create_background_task(hass, reg.web(now=True), 'public courier sync')
    if reg.settings.get('imap_id') and reg.settings.get('senders'):
        entry.async_on_unload(hass.bus.async_listen('imap_content', reg.mail))
    if reg.settings.get('dpd_user') and reg.settings.get('dpd_password'):
        entry.async_on_unload(async_track_time_interval(hass, reg.sync, timedelta(minutes=30)))
        entry.async_create_background_task(hass, reg.sync(now=True), 'initial courier sync')
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR]):
        return False
    entry.runtime_data.closed = True
    for action in ('add_package', 'remove_package', 'track_dpd', 'track_package', 'refresh'):
        hass.services.async_remove(DOMAIN, action)
    async with entry.runtime_data.lock:
        return True


async def async_remove_entry(hass, entry):
    await Store(hass, 1, f'{DOMAIN}.{entry.entry_id}').async_remove()
