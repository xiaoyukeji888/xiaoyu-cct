"""Run against HA and its pinned matter-python-client."""

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from custom_components.xiaoyu_cct.config_flow import CctConfigFlow
from custom_components.xiaoyu_cct.const import CONF_FABRIC, CONF_MATTER_ENTRY, CONF_NODE, CONF_SERIAL, PATHS
from custom_components.xiaoyu_cct.coordinator import CctCoordinator, node_settings
from custom_components.xiaoyu_cct.number import FadeNumber


async def main():
    serial = "XY-CCT-TEST"
    values = dict(zip(PATHS, (800, 800, 500, 1000), strict=True))
    attributes = {"0/40/2": 0x115F, "0/40/4": 0x0802, "0/40/15": serial, **values}
    node = SimpleNamespace(node_id=255, available=True, node_data=SimpleNamespace(attributes=attributes))
    assert node_settings(node) == (serial, values)
    client = SimpleNamespace(
        server_info=SimpleNamespace(compressed_fabric_id=15), connection=SimpleNamespace(connected=True),
        get_node=Mock(return_value=node), write_attribute=AsyncMock(return_value=[{"Status": 0}]),
        read_attribute=AsyncMock(return_value={**values, PATHS[0]: 1200}),
    )
    matter_entry = SimpleNamespace(domain="matter", state=ConfigEntryState.LOADED,
                                  runtime_data=SimpleNamespace(adapter=SimpleNamespace(matter_client=client)))
    hass = SimpleNamespace(config_entries=SimpleNamespace(async_get_entry=Mock(return_value=matter_entry)))
    entry = SimpleNamespace(data={CONF_MATTER_ENTRY: "matter", CONF_NODE: 255, CONF_FABRIC: 15, CONF_SERIAL: serial})
    with patch.object(DataUpdateCoordinator, "__init__", return_value=None) as init:
        coordinator = CctCoordinator(hass, entry)
    init.assert_called_once()
    assert init.call_args.args[0] is hass
    assert isinstance(init.call_args.args[1], logging.Logger)
    assert init.call_args.kwargs["config_entry"] is entry
    coordinator.hass = hass
    coordinator.async_set_updated_data = Mock()
    number = FadeNumber(coordinator, PATHS[0], "fade_on")
    await number.async_set_native_value(1.2)
    client.write_attribute.assert_awaited_once_with(255, PATHS[0], 1200)
    coordinator.async_set_updated_data.assert_called_once_with({**values, PATHS[0]: 1200})
    # The Matter subscription is still behind. Refresh must read the device.
    assert attributes[PATHS[0]] == 800
    assert (await coordinator._async_update_data())[PATHS[0]] == 1200
    client.read_attribute.assert_awaited_with(255, list(PATHS))

    # Re-pairing under the same fabric and serial must reuse the entry.
    flow = object.__new__(CctConfigFlow)
    flow.hass = coordinator.hass
    flow.hass.config_entries.async_entries = Mock(return_value=[SimpleNamespace(entry_id="matter")])
    client.get_nodes = Mock(return_value=[node])
    flow.async_set_unique_id = AsyncMock(return_value=SimpleNamespace(data={**coordinator.settings, CONF_NODE: 253}))
    flow._abort_if_unique_id_configured = Mock(side_effect=RuntimeError("test abort"))
    try:
        await flow.async_step_user({CONF_NODE: "15:255"})
    except RuntimeError as err:
        assert str(err) == "test abort"
    else:
        raise AssertionError("The duplicate flow continued")
    flow.async_set_unique_id.assert_awaited_once_with(f"15:{serial}")
    flow._abort_if_unique_id_configured.assert_called_once_with(
        updates=coordinator.settings, error="controller_relinked"
    )
    for unsupported in (-0.1, 5.1, 0.01, float("nan")):
        try:
            await number.async_set_native_value(unsupported)
        except HomeAssistantError:
            pass
        else:
            raise AssertionError("Invalid duration accepted")
    attributes["0/40/15"] = "WRONG-BOARD"
    try:
        await number.async_set_native_value(2)
    except HomeAssistantError:
        pass
    else:
        raise AssertionError("A different board accepted the write")
    client.write_attribute.assert_awaited_once()
    attributes["0/40/15"] = serial
    client.read_attribute.return_value = values
    try:
        await number.async_set_native_value(1.4)
    except HomeAssistantError:
        pass
    else:
        raise AssertionError("A failed readback was treated as success")
    coordinator.async_set_updated_data.assert_called_once()
    print("Xiaoyu CCT HA controls, target guard and readback passed")


if __name__ == "__main__":
    asyncio.run(main())
