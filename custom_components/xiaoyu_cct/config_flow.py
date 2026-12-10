"""Select an interviewed controller from the active Matter integration."""

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig

from .const import (
    CONF_CONTROLLER_TYPE,
    CONF_FABRIC,
    CONF_MATTER_ENTRY,
    CONF_NODE,
    CONF_SERIAL,
    DOMAIN,
    RP2040_ETH,
)
from .coordinator import matter_client, node_settings


class CctConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one CCT controller without commissioning it again."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Find supported controllers on the active Matter fabrics."""
        devices = {}
        for entry in self.hass.config_entries.async_entries("matter"):
            if (client := matter_client(self.hass, entry.entry_id)) is None:
                continue
            fabric = client.server_info.compressed_fabric_id
            for node in client.get_nodes():
                if node.available and (settings := node_settings(node)) is not None:
                    serial, controller_type = settings
                    key = f"{fabric}:{node.node_id}"
                    devices[key] = {
                        CONF_FABRIC: fabric,
                        CONF_MATTER_ENTRY: entry.entry_id,
                        CONF_NODE: node.node_id,
                        CONF_SERIAL: serial,
                    }
                    if controller_type == RP2040_ETH:
                        devices[key][CONF_CONTROLLER_TYPE] = controller_type
        if not devices:
            return self.async_abort(reason="no_controllers")
        if user_input is not None and (data := devices.get(user_input[CONF_NODE])) is not None:
            existing = await self.async_set_unique_id(f"{data[CONF_FABRIC]}:{data[CONF_SERIAL]}")
            changed = existing is not None and any(existing.data.get(key) != value for key, value in data.items())
            self._abort_if_unique_id_configured(
                updates=data, error="controller_relinked" if changed else "already_configured"
            )
            return self.async_create_entry(title=f"Xiaoyu CCT ({data[CONF_SERIAL]})", data=data)
        options = [{"value": key, "label": f"{data[CONF_SERIAL]} · Node {data[CONF_NODE]}"}
                   for key, data in devices.items()]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_NODE): SelectSelector(SelectSelectorConfig(options=options))}),
        )
