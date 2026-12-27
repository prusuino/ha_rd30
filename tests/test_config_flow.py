"""The setup dialog, Reconfigure and the options dialog."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.config_entries import SOURCE_USER, ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rd30 import config_flow, hub as hub_module
from custom_components.rd30.const import DOMAIN

from .conftest import HOST, RD30Server, wait_for
from .test_integration import entity_id, new_entry, setup

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


OTHER_NAME = "device-server.invalid"


@pytest.fixture
def names(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve OTHER_NAME to the stand-in; the test harness blocks name lookups."""
    real = asyncio.open_connection

    async def open_connection(host: str, port: int) -> Any:
        host.encode("idna")  # like the name lookup: a UnicodeError for a bad name
        return await real(HOST if host == OTHER_NAME else host, port)

    monkeypatch.setattr(hub_module.asyncio, "open_connection", open_connection)


async def user_flow(hass: HomeAssistant, host: str, port: int) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: host, CONF_PORT: port}
    )
    await hass.async_block_till_done()
    return result


async def reconfigure(hass: HomeAssistant, entry: MockConfigEntry, host: str, port: int) -> dict[str, Any]:
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: host, CONF_PORT: port}
    )
    await hass.async_block_till_done()
    return result


# --- setup ----------------------------------------------------------------


async def test_the_dialog_creates_the_entry(hass: HomeAssistant, rd30: RD30Server) -> None:
    result = await user_flow(hass, f" {HOST} ", rd30.port)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"RD30 ({HOST})"
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: rd30.port}
    entry = result["result"]
    assert entry.unique_id == f"rd30_{HOST}_{rd30.port}"
    assert entry.state is ConfigEntryState.LOADED
    await hass.config_entries.async_unload(entry.entry_id)


async def test_an_error_can_be_corrected_in_the_dialog(
    hass: HomeAssistant, rd30: RD30Server, names: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    good = {CONF_HOST: HOST, CONF_PORT: rd30.port}

    # nothing listens
    await rd30.stop()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], good)
    assert result["errors"] == {"base": "cannot_connect"}
    await rd30.start()

    # a host name that cannot be one
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**good, CONF_HOST: "x" * 70 + ".invalid"}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    # something answers, but it is no RD30
    async def no_rd30(host: str, port: int) -> bool:
        return False

    with monkeypatch.context() as patch:
        patch.setattr(config_flow, "async_probe", no_rd30)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], good)
    assert result["errors"] == {"base": "no_identify"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], good)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(result["result"].entry_id)


async def test_the_same_address_is_refused(hass: HomeAssistant, rd30: RD30Server) -> None:
    new_entry(hass, rd30.port)
    result = await user_flow(hass, HOST, rd30.port)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert rd30.connections == 0


# --- reconfigure ----------------------------------------------------------


async def test_reconfigure_keeps_the_ids(
    hass: HomeAssistant, rd30: RD30Server, other_rd30: RD30Server
) -> None:
    other_rd30.inputs = {26}
    options = {"inputs": {"26": {"name": "Water leak", "device_class": "moisture"}}}
    entry = await setup(hass, rd30.port, options)
    registry = er.async_get(hass)

    def ids() -> set[tuple[str, str]]:
        items = er.async_entries_for_config_entry(registry, entry.entry_id)
        return {(item.entity_id, item.unique_id) for item in items}

    before = ids()
    device = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0]
    leak = entity_id(hass, entry, "input_26")

    result = await reconfigure(hass, entry, HOST, other_rd30.port)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_HOST: HOST, CONF_PORT: other_rd30.port}
    assert entry.options == options
    assert entry.unique_id == f"rd30_{HOST}_{rd30.port}"
    assert entry.state is ConfigEntryState.LOADED
    assert ids() == before and len(before) == 31
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert [item.id for item in devices] == [device.id]
    assert hass.states.get(leak).state == STATE_ON
    await wait_for(lambda: not rd30.has_client)
    # the check and the reload, nothing more
    assert other_rd30.connections == 2 and other_rd30.refused == 0

    # The old address is free for another module, with ids of its own.
    result = await user_flow(hass, HOST, rd30.port)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    second = result["result"]
    assert second.unique_id == f"rd30_{HOST}_{rd30.port}_2"
    assert len(er.async_entries_for_config_entry(registry, second.entry_id)) == 31
    assert ids() == before
    await hass.config_entries.async_unload(second.entry_id)
    await hass.config_entries.async_unload(entry.entry_id)


async def test_reconfigure_to_another_name_of_the_same_device_server(
    hass: HomeAssistant, rd30: RD30Server, names: None
) -> None:
    """It accepts one client, and that is the running integration."""
    entry = await setup(hass, rd30.port)
    hass.config_entries.async_update_entry(entry, title=f"RD30 ({HOST})")
    await hass.async_block_till_done()
    result = await reconfigure(hass, entry, OTHER_NAME, rd30.port)
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == OTHER_NAME
    assert entry.title == f"RD30 ({OTHER_NAME})"
    assert entry.state is ConfigEntryState.LOADED
    assert rd30.refused == 0
    await hass.config_entries.async_unload(entry.entry_id)


async def test_reconfigure_to_a_wrong_address_keeps_the_running_connection(
    hass: HomeAssistant, rd30: RD30Server, other_rd30: RD30Server
) -> None:
    rd30.inputs = {7}
    entry = await setup(hass, rd30.port, {"inputs": {"7": {"name": "Door", "device_class": "door"}}})
    door = entity_id(hass, entry, "input_7")
    await other_rd30.stop()
    result = await reconfigure(hass, entry, HOST, other_rd30.port)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert entry.data[CONF_PORT] == rd30.port
    await wait_for(lambda: hass.states.get(door).state == STATE_ON)
    rd30.set_input(7, False)
    await wait_for(lambda: hass.states.get(door).state == "off")
    # and the dialog can be finished with the right address
    await other_rd30.start()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: other_rd30.port}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.title == "RD30"  # a title of the user's own stays
    await hass.config_entries.async_unload(entry.entry_id)


async def test_reconfigure_without_a_change_does_nothing(hass: HomeAssistant, rd30: RD30Server) -> None:
    entry = await setup(hass, rd30.port)
    result = await reconfigure(hass, entry, HOST, rd30.port)
    assert result["reason"] == "reconfigure_successful"
    assert rd30.connections == 1 and rd30.has_client
    await hass.config_entries.async_unload(entry.entry_id)


async def test_reconfigure_refuses_the_address_of_another_entry(
    hass: HomeAssistant, rd30: RD30Server, other_rd30: RD30Server
) -> None:
    entry = await setup(hass, rd30.port)
    new_entry(hass, other_rd30.port)
    result = await reconfigure(hass, entry, HOST, other_rd30.port)
    assert result["reason"] == "already_configured"
    assert rd30.connections == 1 and other_rd30.connections == 0
    await hass.config_entries.async_unload(entry.entry_id)


async def test_reconfigure_loads_an_entry_that_waits_for_the_module(
    hass: HomeAssistant, rd30: RD30Server, other_rd30: RD30Server
) -> None:
    await rd30.stop()
    entry = new_entry(hass, rd30.port)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    result = await reconfigure(hass, entry, HOST, other_rd30.port)
    assert result["reason"] == "reconfigure_successful"
    assert entry.state is ConfigEntryState.LOADED
    await hass.config_entries.async_unload(entry.entry_id)


# --- options --------------------------------------------------------------


async def configure_input(hass: HomeAssistant, entry: MockConfigEntry, number: int, **values: Any) -> dict[str, Any]:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"input": str(number)})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "input"
    assert result["description_placeholders"] == {"number": str(number)}
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    return result


async def test_naming_and_resetting_an_input(hass: HomeAssistant, rd30: RD30Server) -> None:
    rd30.inputs = {26}
    entry = await setup(hass, rd30.port)
    registry = er.async_get(hass)
    leak = entity_id(hass, entry, "input_26")
    assert registry.async_get(leak).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(leak) is None

    await configure_input(hass, entry, 26, name=" Water leak ", device_class="moisture")
    assert entry.options == {"inputs": {"26": {"name": "Water leak", "device_class": "moisture"}}}
    assert registry.async_get(leak).disabled_by is None
    state = hass.states.get(leak)
    assert state.state == STATE_ON
    assert state.attributes["friendly_name"] == "RD30 Digital Interface Water leak"
    assert state.attributes["device_class"] == "moisture"

    # an entity the user has disabled stays disabled
    door = entity_id(hass, entry, "input_3")
    registry.async_update_entity(door, disabled_by=er.RegistryEntryDisabler.USER)
    await configure_input(hass, entry, 3, name="Door", device_class="door")
    assert registry.async_get(door).disabled_by is er.RegistryEntryDisabler.USER

    await configure_input(hass, entry, 26, name="Water leak", device_class="moisture", reset=True)
    assert entry.options == {"inputs": {"3": {"name": "Door", "device_class": "door"}}}
    # the entity keeps its id and its enabled state and falls back to its number
    assert registry.async_get(leak).disabled_by is None
    assert hass.states.get(leak).attributes["friendly_name"] == "RD30 Digital Interface Input 26"
    await hass.config_entries.async_unload(entry.entry_id)
    assert hass.states.get(leak).state == STATE_UNAVAILABLE


async def test_an_input_can_be_named_before_its_entity_exists(hass: HomeAssistant, rd30: RD30Server) -> None:
    await rd30.stop()
    entry = new_entry(hass, rd30.port)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await configure_input(hass, entry, 5, name="Window", device_class="window")
    await rd30.start()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id(hass, entry, "input_5")).state == "off"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_disabled_entry_can_be_reconfigured_without_starting_it(
    hass: HomeAssistant, rd30: RD30Server, other_rd30: RD30Server
) -> None:
    entry = await setup(hass, rd30.port)
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await reconfigure(hass, entry, HOST, other_rd30.port)
    assert entry.data[CONF_PORT] == other_rd30.port
    assert entry.state is ConfigEntryState.NOT_LOADED
