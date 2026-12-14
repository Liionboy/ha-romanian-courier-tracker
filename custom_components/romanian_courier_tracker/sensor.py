from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .model import STATES


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Counter(entry, state) for state in ('total', *STATES))


class Counter(CoordinatorEntity, SensorEntity):
    _attr_icon = 'mdi:package-variant-closed'

    def __init__(self, entry, state):
        super().__init__(entry.runtime_data)
        self.key = state
        self._attr_unique_id = f'{entry.entry_id}_{state}'
        self._attr_name = 'Courier ' + state.replace('_', ' ')

    @property
    def native_value(self):
        if self.key == 'total':
            return len(self.coordinator.data)
        return sum(p['status'] == self.key for p in self.coordinator.packages())

    @property
    def extra_state_attributes(self):
        if self.key == 'total':
            return {'packages': self.coordinator.packages()}
        return None
