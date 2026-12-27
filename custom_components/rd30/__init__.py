"""RD30 digital interface (AK MODUL-BUS) behind a serial device server."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir

from .const import CONNECT_ERRORS, DOMAIN, UNREACHABLE_ISSUE_AFTER
from .hub import RD30Hub

PLATFORMS = [Platform.BINARY_SENSOR]

type RD30ConfigEntry = ConfigEntry[RD30Hub]


async def async_setup_entry(hass: HomeAssistant, entry: RD30ConfigEntry) -> bool:
    """Connect to the module, start the TCP client and set up the platforms.

    Home Assistant repeats the setup while the module does not answer. Once
    it has, the hub reconnects by itself and the entry stays loaded.
    """
    hub = RD30Hub(entry.data[CONF_HOST], entry.data[CONF_PORT])
    try:
        await hub.async_connect()
    except CONNECT_ERRORS as err:
        raise ConfigEntryNotReady(
            str(err),
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err

    @callback
    def update_unreachable_notice() -> None:
        """Tell the user under Settings → Repairs when the module stays silent."""
        if hub.available:
            ir.async_delete_issue(hass, DOMAIN, _unreachable_issue_id(entry))
        elif hub.failed_attempts == UNREACHABLE_ISSUE_AFTER:
            ir.async_create_issue(
                hass,
                DOMAIN,
                _unreachable_issue_id(entry),
                is_fixable=False,
                is_persistent=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="unreachable",
                translation_placeholders={"name": entry.title},
            )

    hub.add_listener(update_unreachable_notice)
    await hub.async_start()
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Names and device classes live in the options; a reload applies them.
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RD30ConfigEntry) -> bool:
    """Stop the TCP client when the entry is unloaded."""
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await entry.runtime_data.async_stop()
        ir.async_delete_issue(hass, DOMAIN, _unreachable_issue_id(entry))
    return ok


def _unreachable_issue_id(entry: RD30ConfigEntry) -> str:
    return f"unreachable_{entry.entry_id}"


async def _async_options_updated(hass: HomeAssistant, entry: RD30ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
