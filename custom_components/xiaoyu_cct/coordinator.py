"""Use the existing Home Assistant Matter client for settings and readback."""

import asyncio
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from matter_server.common.errors import MatterError

from .const import (
    CONF_CONTROLLER_TYPE,
    CONF_FABRIC,
    CONF_MATTER_ENTRY,
    CONF_NODE,
    CONF_SERIAL,
    CONTROLLER_SETTINGS,
    R1_LITE,
    RP2040_ETH,
    RP2040_PRODUCT_NAME,
    valid_duration,
)

_LOGGER = logging.getLogger(__name__)


def matter_client(hass, entry_id):
    """Use the active client, including after a Matter integration reload."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != "matter" or entry.state is not ConfigEntryState.LOADED:
        return None
    client = entry.runtime_data.adapter.matter_client
    if not client.connection.connected or client.server_info is None:
        return None
    return client


def node_settings(node):
    """Identify a controller by its factory identity and interviewed attributes."""
    attrs = node.node_data.attributes
    serial = attrs.get("0/40/15")
    if not isinstance(serial, str) or not serial.strip():
        return None
    if attrs.get("0/40/3") == RP2040_PRODUCT_NAME:
        controller_type = RP2040_ETH
    elif attrs.get("0/40/2") == 0x115F and attrs.get("0/40/4") == 0x0802:
        controller_type = R1_LITE
    else:
        return None
    if not all(valid_duration(attrs.get(setting.path)) for setting in CONTROLLER_SETTINGS[controller_type]):
        return None
    return serial, controller_type


class CctCoordinator(DataUpdateCoordinator):
    """Read and verify the settings directly on the device."""

    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, config_entry=entry, name="Xiaoyu CCT",
                         update_interval=timedelta(seconds=30), always_update=False)
        self.settings = entry.data
        self.controller_type = entry.data.get(CONF_CONTROLLER_TYPE, R1_LITE)
        self.fade_settings = CONTROLLER_SETTINGS[self.controller_type]
        self.paths = tuple(setting.path for setting in self.fade_settings)
        self.write_lock = asyncio.Lock()

    def _target(self):
        client = matter_client(self.hass, self.settings[CONF_MATTER_ENTRY])
        if client is None or client.server_info.compressed_fabric_id != self.settings[CONF_FABRIC]:
            raise UpdateFailed("The configured Matter fabric is unavailable")
        try:
            node = client.get_node(self.settings[CONF_NODE])
        except (MatterError, KeyError) as err:
            raise UpdateFailed("The configured CCT controller is unavailable") from err
        if not node.available or node_settings(node) != (self.settings[CONF_SERIAL], self.controller_type):
            raise UpdateFailed("The selected CCT controller is offline or its identity changed")
        return client, node.node_id

    async def _read_settings(self, client, node_id):
        values = await client.read_attribute(node_id, list(self.paths))
        if not isinstance(values, dict) or not all(valid_duration(values.get(path)) for path in self.paths):
            raise UpdateFailed("The controller returned incomplete CCT settings")
        return {path: values[path] for path in self.paths}

    async def _async_update_data(self):
        # The Matter subscription cache can lag behind a confirmed read/write.
        # Serialize reads with writes so a poll cannot publish a pre-write value.
        async with self.write_lock:
            client, node_id = self._target()
            try:
                async with asyncio.timeout(15):
                    return await self._read_settings(client, node_id)
            except (MatterError, TimeoutError) as err:
                raise UpdateFailed("Could not read the CCT settings") from err

    async def async_write(self, path, value):
        """Serialize writes and confirm the returned value without optimistic updates."""
        if path not in self.paths:
            raise HomeAssistantError("This controller does not expose the selected fade setting")
        if not valid_duration(value):
            raise HomeAssistantError("The fade time must be between 0 and 5 seconds")
        async with self.write_lock:
            try:
                client, node_id = self._target()
                async with asyncio.timeout(15):
                    result = await client.write_attribute(node_id, path, value)
                    if not isinstance(result, list) or len(result) != 1 or not isinstance(result[0], dict):
                        raise HomeAssistantError("Matter Server did not confirm the fade setting")
                    status = result[0].get("Status", result[0].get("status"))
                    if type(status) is not int or status != 0:
                        raise HomeAssistantError("Matter Server rejected the fade setting")
                    values = await self._read_settings(client, node_id)
                if values[path] != value:
                    raise HomeAssistantError("The controller did not confirm the fade setting")
                self.async_set_updated_data(values)
            except (MatterError, UpdateFailed, TimeoutError) as err:
                raise HomeAssistantError("Could not write or confirm the CCT setting") from err
