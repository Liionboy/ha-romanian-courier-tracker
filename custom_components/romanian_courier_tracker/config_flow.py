"""Select existing Home Assistant accounts. No credentials stored here."""
from email.utils import parseaddr
import probatio as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from .model import DOMAIN


def schema():
    return vol.Schema({
        vol.Optional('imap_id'): selector.ConfigEntrySelector({'integration': 'imap'}),
        vol.Optional('senders'): str,
        vol.Optional('track_id'): selector.ConfigEntrySelector({'integration': 'seventeentrack'}),
    })


def valid(data):
    senders = data.get('senders', '').strip()
    if not data.get('imap_id'):
        return not senders
    return all('@' in addr and parseaddr(addr.strip())[1] == addr.strip()
               for addr in senders.split(','))


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None and valid(user_input):
            return self.async_create_entry(title='Romanian Courier Tracker', data={}, options=user_input)
        return self.async_show_form(step_id='user', data_schema=schema(),
                                    errors={} if user_input is None else {'base': 'senders'})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()


class Options(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        if user_input is not None and valid(user_input):
            return self.async_create_entry(data=user_input)
        return self.async_show_form(step_id='init', data_schema=self.add_suggested_values_to_schema(
            schema(), self.config_entry.options if user_input is None else user_input),
            errors={} if user_input is None else {'base': 'senders'})
