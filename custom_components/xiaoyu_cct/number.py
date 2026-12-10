"""Controller fade durations, shown in seconds."""

import math

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_FABRIC, CONF_SERIAL, CONTROLLER_MODELS, DOMAIN, MAX_MILLISECONDS


class FadeNumber(CoordinatorEntity, NumberEntity):
    """One persisted fade setting."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = MAX_MILLISECONDS / 1000
    _attr_native_step = 0.1
    _attr_has_entity_name = True

    def __init__(self, coordinator, setting):
        super().__init__(coordinator)
        self.path = setting.path
        serial = coordinator.settings[CONF_SERIAL]
        identity = f"{coordinator.settings[CONF_FABRIC]}:{serial}"
        self._attr_translation_key = setting.key
        if setting.per_light:
            self._attr_translation_placeholders = {"light": f"{setting.endpoint:02d}"}
            self._attr_unique_id = f"{identity}:{setting.endpoint}:{setting.key}"
        else:
            self._attr_unique_id = f"{identity}:{setting.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identity)}, name=f"Xiaoyu CCT ({serial})",
            manufacturer="Xiaoyu", model=CONTROLLER_MODELS[coordinator.controller_type],
        )

    @property
    def native_value(self):
        return self.coordinator.data[self.path] / 1000

    async def async_set_native_value(self, value):
        if not math.isfinite(value) or not 0 <= value <= self._attr_native_max_value:
            raise HomeAssistantError("Enter a time between 0 and 5 seconds")
        step = round(value * 10)
        if not math.isclose(value * 10, step, abs_tol=1e-8, rel_tol=0):
            raise HomeAssistantError("Enter a time in steps of 0.1 second")
        await self.coordinator.async_write(self.path, step * 100)


async def async_setup_entry(hass, entry, async_add_entities):
    """Add configuration entities."""
    coordinator = entry.runtime_data
    async_add_entities(FadeNumber(coordinator, setting) for setting in coordinator.fade_settings)
