"""The loaded integration: entities, connection loss, notice, diagnostics, texts."""
from __future__ import annotations

import importlib
import json
import logging
from pathlib import Path
import re
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rd30.const import DOMAIN, NUM_INPUTS
from custom_components.rd30.diagnostics import async_get_config_entry_diagnostics

from .conftest import HOST, RD30Server, wait_for

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

COMPONENT = Path(__file__).parent.parent / "custom_components" / DOMAIN
OPTIONS = {
    "inputs": {
        "26": {"name": "Water leak", "device_class": "moisture"},
        "2": {"name": "Contact", "device_class": "none"},
    }
}


def new_entry(hass: HomeAssistant, port: int, options: dict[str, Any] | None = None) -> MockConfigEntry:
    """An entry as the setup dialog has stored it since 1.0.0."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="RD30",
        unique_id=f"rd30_{HOST}_{port}",
        data={CONF_HOST: HOST, CONF_PORT: port},
        options=options or {},
    )
    entry.add_to_hass(hass)
    return entry


async def setup(hass: HomeAssistant, port: int, options: dict[str, Any] | None = None) -> MockConfigEntry:
    entry = new_entry(hass, port, options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def entity_id(hass: HomeAssistant, entry: MockConfigEntry, suffix: str) -> str:
    found = er.async_get(hass).async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.unique_id}_{suffix}"
    )
    assert found is not None
    return found


# --- entities -------------------------------------------------------------


async def test_the_entities_of_an_entry(hass: HomeAssistant, rd30: RD30Server) -> None:
    rd30.inputs = {2}
    entry = await setup(hass, rd30.port, OPTIONS)
    registry = er.async_get(hass)
    items = {item.entity_id: item for item in er.async_entries_for_config_entry(registry, entry.entry_id)}
    prefix = "binary_sensor.rd30_digital_interface"
    unnamed = [n for n in range(1, NUM_INPUTS + 1) if n not in (2, 26)]
    assert {key: item.unique_id for key, item in items.items()} == {
        f"{prefix}_connection": f"{entry.unique_id}_connection",
        f"{prefix}_contact": f"{entry.unique_id}_input_2",
        f"{prefix}_water_leak": f"{entry.unique_id}_input_26",
    } | {f"{prefix}_input_{n}": f"{entry.unique_id}_input_{n}" for n in unnamed}
    assert {key for key, item in items.items() if item.disabled_by} == {
        f"{prefix}_input_{n}" for n in unnamed
    }

    contact = hass.states.get(f"{prefix}_contact")
    assert contact.state == STATE_ON
    assert contact.attributes == {"input": 2, "friendly_name": "RD30 Digital Interface Contact"}
    leak = hass.states.get(f"{prefix}_water_leak")
    assert leak.state == STATE_OFF
    assert leak.attributes == {
        "input": 26,
        "device_class": "moisture",
        "friendly_name": "RD30 Digital Interface Water leak",
    }
    # the contact icon only where no device class brings an icon of its own
    assert items[f"{prefix}_contact"].translation_key == "input"
    assert items[f"{prefix}_water_leak"].translation_key is None
    connection = hass.states.get(f"{prefix}_connection")
    assert connection.state == STATE_ON
    assert set(connection.attributes) == {
        "host", "port", "connected_since", "last_disconnected", "connect_count",
        "last_event", "unknown_bytes", "last_error", "device_class", "friendly_name",
    }
    device = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0]
    assert device.identifiers == {(DOMAIN, entry.unique_id)}
    assert device.name == "RD30 Digital Interface"
    await hass.config_entries.async_unload(entry.entry_id)
    await wait_for(lambda: not rd30.has_client)


async def test_existing_registry_entries_are_left_as_they_are(hass: HomeAssistant, rd30: RD30Server) -> None:
    """Ids, a name and an enabled state from before the update."""
    entry = new_entry(hass, rd30.port, OPTIONS)
    registry = er.async_get(hass)
    for number in (26, 9):
        registry.async_get_or_create(
            "binary_sensor", DOMAIN, f"{entry.unique_id}_input_{number}",
            suggested_object_id=f"my_input_{number}", config_entry=entry, has_entity_name=True,
            original_name="Water leak" if number == 26 else "Input 9",
        )
    registry.async_update_entity("binary_sensor.my_input_26", name="My leak")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entity_id(hass, entry, "input_26") == "binary_sensor.my_input_26"
    assert registry.async_get("binary_sensor.my_input_26").name == "My leak"
    # input 9 has no name but was enabled: it stays enabled
    assert hass.states.get("binary_sensor.my_input_9").state == STATE_OFF
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_pushed_change_is_shown_at_once(hass: HomeAssistant, rd30: RD30Server) -> None:
    entry = await setup(hass, rd30.port, OPTIONS)
    leak, contact = entity_id(hass, entry, "input_26"), entity_id(hass, entry, "input_2")
    synced = entry.runtime_data.last_sync
    rd30.set_input(26, True)
    await wait_for(lambda: hass.states.get(leak).state == STATE_ON)
    rd30.set_input(2, True)
    rd30.set_input(26, False)
    await wait_for(lambda: hass.states.get(leak).state == STATE_OFF)
    assert hass.states.get(contact).state == STATE_ON
    assert hass.states.get(entity_id(hass, entry, "connection")).attributes["last_event"]
    # by the event byte, not by the regular check
    assert entry.runtime_data.last_sync == synced
    await hass.config_entries.async_unload(entry.entry_id)


# --- setup and connection loss --------------------------------------------


async def test_setup_is_retried_while_the_module_does_not_answer(
    hass: HomeAssistant, rd30: RD30Server
) -> None:
    await rd30.stop()
    entry = new_entry(hass, rd30.port, OPTIONS)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.error_reason_translation_key == "cannot_connect"
    assert entry.error_reason_translation_placeholders["error"]
    await rd30.start()
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_failed_setup_releases_the_connection(hass: HomeAssistant, rd30: RD30Server) -> None:
    """Something else than an RD30 answers; the port must not stay taken."""
    rd30.identity = 77
    entry = new_entry(hass, rd30.port)
    setup_task = hass.async_create_task(hass.config_entries.async_setup(entry.entry_id))
    await wait_for(lambda: rd30.connections)
    assert not await setup_task
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason == "device did not answer identify (30)"
    await wait_for(lambda: not rd30.has_client)


async def test_a_lost_link_comes_back_without_a_reload(
    hass: HomeAssistant, rd30: RD30Server, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.rd30")
    entry = await setup(hass, rd30.port, OPTIONS)
    hub = entry.runtime_data
    leak, connection = entity_id(hass, entry, "input_26"), entity_id(hass, entry, "connection")
    issues = ir.async_get(hass)
    issue_id = f"unreachable_{entry.entry_id}"

    await rd30.stop()
    await wait_for(lambda: hub.failed_attempts >= 2)
    assert hass.states.get(leak).state == STATE_UNAVAILABLE
    assert hass.states.get(connection).state == STATE_OFF
    assert hass.states.get(connection).attributes["last_error"]
    assert hass.states.get(connection).attributes["last_disconnected"]

    # the notice comes once the module has been silent for a while
    await wait_for(lambda: hub.failed_attempts >= 8)
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue.translation_key == "unreachable"
    assert issue.translation_placeholders == {"name": "RD30"}

    # one line for the outage, however many attempts it takes
    warnings = [r for r in caplog.records if r.name.startswith("custom_components.rd30") and r.levelno >= logging.WARNING]
    assert len(warnings) == 1 and "connection lost" in warnings[0].getMessage()

    rd30.inputs = {26}  # changed while nobody listened
    caplog.clear()
    await rd30.start()
    await wait_for(lambda: hass.states.get(leak).state == STATE_ON)
    assert hass.states.get(connection).state == STATE_ON
    assert hass.states.get(connection).attributes["connect_count"] == 2
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    assert entry.runtime_data is hub and entry.state is ConfigEntryState.LOADED
    assert [r.levelno for r in caplog.records if "inputs synced" in r.getMessage()] == [logging.INFO]
    rd30.set_input(26, False)
    await wait_for(lambda: hass.states.get(leak).state == STATE_OFF)
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_short_outage_gives_no_notice(hass: HomeAssistant, rd30: RD30Server) -> None:
    entry = await setup(hass, rd30.port)
    hub = entry.runtime_data
    hub.failed_attempts = 3
    hub.available = False
    hub._notify()
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"unreachable_{entry.entry_id}") is None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_unloading_withdraws_the_notice(hass: HomeAssistant, rd30: RD30Server) -> None:
    entry = await setup(hass, rd30.port)
    await rd30.stop()
    issues = ir.async_get(hass)
    await wait_for(lambda: issues.async_get_issue(DOMAIN, f"unreachable_{entry.entry_id}"))
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert issues.async_get_issue(DOMAIN, f"unreachable_{entry.entry_id}") is None


# --- diagnostics ----------------------------------------------------------


async def test_diagnostics_hold_the_states_but_nothing_private(hass: HomeAssistant, rd30: RD30Server) -> None:
    rd30.inputs = {2, 30}
    entry = await setup(hass, rd30.port, OPTIONS)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["connection"]["available"] is True and result["connection"]["last_error"] is None
    assert {number for number, state in result["inputs"].items() if state} == {"2", "30"}
    assert result["options"]["inputs"]["26"] == {"name": "**REDACTED**", "device_class": "moisture"}

    entry.runtime_data.last_error = f"Connect call failed ('{HOST}', 1) via 192.0.2.1"
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry), default=str)
    assert "Connect call failed" in text
    for private in (HOST, "192.0.2.1", str(rd30.port), "Water leak", "Contact"):
        assert private not in text
    await hass.config_entries.async_unload(entry.entry_id)


# --- parallel updates, icons, texts ---------------------------------------


def test_the_platform_declares_parallel_updates() -> None:
    assert importlib.import_module(f"custom_components.{DOMAIN}.binary_sensor").PARALLEL_UPDATES == 0


def test_icons_and_texts_match_the_code() -> None:
    icons = json.loads((COMPONENT / "icons.json").read_text(encoding="utf-8"))
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    assert set(icons["entity"]["binary_sensor"]) <= set(strings["entity"]["binary_sensor"])
    known = set(strings["entity"]["binary_sensor"]) | set(strings["exceptions"]) | set(strings["issues"])
    known |= set(strings["selector"])
    used: set[str] = set()
    for source in COMPONENT.glob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert "_attr_icon" not in text, source.name
        used |= set(re.findall(r'translation_key ?= ?"([a-z_]+)"', text))
    assert used and used <= known, used - known
