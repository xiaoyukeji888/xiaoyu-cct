"""Xiaoyu CCT settings in Home Assistant."""

from homeassistant.const import Platform

from .coordinator import CctCoordinator

PLATFORMS = (Platform.NUMBER,)


async def async_setup_entry(hass, entry):
    """Load the settings for one commissioned controller."""
    coordinator = CctCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    """Unload the settings entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
