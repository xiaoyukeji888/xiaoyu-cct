"""Run against HA and its pinned matter-python-client."""

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from custom_components.xiaoyu_cct.config_flow import CctConfigFlow
from custom_components.xiaoyu_cct.const import (
    CLUSTER_ID,
    CONF_CONTROLLER_TYPE,
    CONF_FABRIC,
    CONF_MATTER_ENTRY,
    CONF_NODE,
    CONF_SERIAL,
    CONTROLLER_SETTINGS,
    R1_LITE,
    RP2040_ETH,
    RP2040_PRODUCT_NAME,
)
from custom_components.xiaoyu_cct.coordinator import CctCoordinator, node_settings
from custom_components.xiaoyu_cct.number import FadeNumber, async_setup_entry as setup_numbers


async def main():
    serial = "XY-CCT-TEST"
    r1_settings = CONTROLLER_SETTINGS[R1_LITE]
    paths = tuple(setting.path for setting in r1_settings)
    values = dict(zip(paths, (800, 800, 500, 1000), strict=True))
    attributes = {"0/40/2": 0x115F, "0/40/4": 0x0802, "0/40/15": serial, **values}
    node = SimpleNamespace(node_id=255, available=True, node_data=SimpleNamespace(attributes=attributes))
    assert node_settings(node) == (serial, R1_LITE)
    client = SimpleNamespace(
        server_info=SimpleNamespace(compressed_fabric_id=15), connection=SimpleNamespace(connected=True),
        get_node=Mock(return_value=node), write_attribute=AsyncMock(return_value=[{"Status": 0}]),
        read_attribute=AsyncMock(return_value={**values, paths[0]: 1200}),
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
    number = FadeNumber(coordinator, r1_settings[0])
    assert number.unique_id == f"15:{serial}:fade_on"
    assert number.device_info["model"] == "C6-R1 Lite"
    await number.async_set_native_value(1.2)
    client.write_attribute.assert_awaited_once_with(255, paths[0], 1200)
    coordinator.async_set_updated_data.assert_called_once_with({**values, paths[0]: 1200})
    # The Matter subscription is still behind. Refresh must read the device.
    assert attributes[paths[0]] == 800
    assert (await coordinator._async_update_data())[paths[0]] == 1200
    client.read_attribute.assert_awaited_with(255, list(paths))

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
    await check_rp2040(hass, client)
    print("Xiaoyu CCT HA controls, target guard and readback passed")


async def check_rp2040(hass, client):
    serial = "YD-RP2040-TEST"
    last_path = f"8/{CLUSTER_ID}/3"
    paths = [f"{endpoint}/{CLUSTER_ID}/{attribute}" for endpoint in range(1, 9) for attribute in (2, 3)]
    values = dict.fromkeys(paths, 500)
    attributes = {"0/40/2": 0xFFF1, "0/40/4": 0x8000, "0/40/3": RP2040_PRODUCT_NAME, "0/40/15": serial, **values}
    node = SimpleNamespace(node_id=256, available=True, node_data=SimpleNamespace(attributes=attributes))
    assert node_settings(node) == (serial, RP2040_ETH)
    # A recognized certificate and an incomplete interview must not become R1 Lite.
    attributes.update({"0/40/2": 0x115F, "0/40/4": 0x0802, f"1/{CLUSTER_ID}/0": 100, f"1/{CLUSTER_ID}/1": 100})
    del attributes[last_path]
    assert node_settings(node) is None
    attributes[last_path] = True
    assert node_settings(node) is None
    attributes[last_path] = 500
    attributes["0/40/15"] = ""
    assert node_settings(node) is None
    attributes["0/40/15"] = serial

    client.get_nodes.return_value = [node]
    client.get_node.return_value = node
    client.read_attribute.return_value = attributes
    client.write_attribute.reset_mock()
    flow = object.__new__(CctConfigFlow)
    flow.hass = hass
    flow.async_set_unique_id = AsyncMock(return_value=None)
    flow._abort_if_unique_id_configured = Mock()
    flow.async_create_entry = Mock()
    await flow.async_step_user({CONF_NODE: "15:256"})
    entry_data = flow.async_create_entry.call_args.kwargs["data"]
    assert entry_data[CONF_CONTROLLER_TYPE] == RP2040_ETH
    flow.async_set_unique_id.assert_awaited_once_with(f"15:{serial}")
    entry = SimpleNamespace(data=entry_data)
    with patch.object(DataUpdateCoordinator, "__init__", return_value=None):
        coordinator = CctCoordinator(hass, entry)
    coordinator.hass = hass
    coordinator.async_set_updated_data = Mock()
    coordinator.data = await coordinator._async_update_data()
    client.read_attribute.assert_awaited_with(256, paths)
    assert coordinator.data == values

    entities = []
    await setup_numbers(hass, SimpleNamespace(runtime_data=coordinator), entities.extend)
    assert len(entities) == 16
    assert len({entity.unique_id for entity in entities}) == 16
    assert {entity.device_info["model"] for entity in entities} == {"RP2040 Matter ETH"}
    number = next(entity for entity in entities if entity.path == last_path)
    assert number.translation_placeholders == {"light": "08"}
    assert number.native_value == 0.5
    client.read_attribute.return_value = {**values, last_path: 1400}
    await number.async_set_native_value(1.4)
    client.write_attribute.assert_awaited_once_with(256, last_path, 1400)
    coordinator.async_set_updated_data.assert_called_once_with({**values, last_path: 1400})
    for invalid_path in (f"1/{CLUSTER_ID}/0", f"9/{CLUSTER_ID}/2"):
        try:
            await coordinator.async_write(invalid_path, 200)
        except HomeAssistantError:
            pass
        else:
            raise AssertionError(f"Unsupported attribute accepted: {invalid_path}")
    client.write_attribute.assert_awaited_once()


if __name__ == "__main__":
    asyncio.run(main())
