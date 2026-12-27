"""Config flow (host/port + identity check) and options flow (input names)."""
from __future__ import annotations

from typing import Any

try:  # Home Assistant 2026.10 and newer validate with probatio
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]

from homeassistant.components.binary_sensor import DOMAIN as BINARY_SENSOR_DOMAIN
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_DEVICE_CLASS,
    CONF_INPUT,
    CONF_INPUTS,
    CONF_NAME,
    CONF_RESET,
    CONNECT_ERRORS,
    DEFAULT_PORT,
    DEVICE_CLASS_NONE,
    DOMAIN,
    INPUT_DEVICE_CLASSES,
    NUM_INPUTS,
    input_options,
)
from .hub import RD30Hub, async_probe

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): TextSelector(),
        vol.Required(CONF_PORT, default=DEFAULT_PORT): NumberSelector(
            NumberSelectorConfig(min=1, max=65535, mode=NumberSelectorMode.BOX)
        ),
    }
)


def _address(user_input: dict[str, Any]) -> tuple[str, int]:
    return user_input[CONF_HOST].strip(), int(user_input[CONF_PORT])


async def _async_check(host: str, port: int) -> str | None:
    """Ask the module for its identity; returns the error key or None."""
    try:
        return None if await async_probe(host, port) else "no_identify"
    except CONNECT_ERRORS:
        return "cannot_connect"


class RD30ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for host/port and verify the device identity (1 -> 30)."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RD30OptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host, port = _address(user_input)
            self._async_abort_entries_match({CONF_HOST: host, CONF_PORT: port})
            # An entry keeps its unique id when its address is changed, so the
            # id of this address can belong to a module that has moved away.
            unique_id = f"rd30_{host}_{port}"
            while self.hass.config_entries.async_entry_for_domain_unique_id(
                DOMAIN, unique_id
            ):
                unique_id += "_2"
            await self.async_set_unique_id(unique_id)
            error = await _async_check(host, port)
            if error is None:
                return self.async_create_entry(
                    title=f"RD30 ({host})",
                    data={CONF_HOST: host, CONF_PORT: port},
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="user", data_schema=DATA_SCHEMA, errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of the serial device server.

        The unique id stays, because the ids of the entities and of the device
        are made from it.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host, port = _address(user_input)
            old_host = entry.data[CONF_HOST]
            if (host, port) == (old_host, entry.data[CONF_PORT]):
                return self.async_abort(reason="reconfigure_successful")
            self._async_abort_entries_match({CONF_HOST: host, CONF_PORT: port})
            error = await self._async_check_released(entry, host, port)
            if error is None:
                loaded = entry.state is ConfigEntryState.LOADED
                self.hass.config_entries.async_update_entry(
                    entry,
                    title=f"RD30 ({host})"
                    if entry.title == f"RD30 ({old_host})"
                    else entry.title,
                    data={**entry.data, CONF_HOST: host, CONF_PORT: port},
                )
                # A loaded entry is reloaded by its update listener.
                if not loaded:
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_abort(reason="reconfigure_successful")
            errors["base"] = error

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                DATA_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    async def _async_check_released(
        self, entry: ConfigEntry[RD30Hub], host: str, port: int
    ) -> str | None:
        """Check the new address while the running hub lets go of its link.

        The new address can be another name of the same device server, which
        accepts one client. The hub takes the link again when the check fails.
        """
        if entry.state is not ConfigEntryState.LOADED:
            return await _async_check(host, port)
        hub = entry.runtime_data
        await hub.async_stop()
        error: str | None = "cannot_connect"
        try:
            error = await _async_check(host, port)
        finally:
            if (
                error is not None
                and entry.state is ConfigEntryState.LOADED
                and entry.runtime_data is hub
            ):
                await hub.async_start()
        return error


class RD30OptionsFlow(OptionsFlow):
    """Name the wired inputs and give them a device class.

    Two steps: pick an input, then set its name and device class.  Naming an
    input also enables its entity if the integration had created it disabled
    (unwired inputs start disabled).  Resetting an input removes its settings;
    the entity keeps whatever enabled state it has.
    """

    def __init__(self) -> None:
        self._number: int | None = None

    def _current(self) -> dict[str, Any]:
        return dict(self.config_entry.options.get(CONF_INPUTS) or {})

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._number = int(user_input[CONF_INPUT])
            return await self.async_step_input()

        inputs = self._current()
        choices = [
            SelectOptionDict(
                value=str(n),
                label=f"{n}: {inputs[str(n)][CONF_NAME]}"
                if inputs.get(str(n), {}).get(CONF_NAME)
                else f"{n}: –",
            )
            for n in range(1, NUM_INPUTS + 1)
        ]
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_INPUT): SelectSelector(
                        SelectSelectorConfig(
                            options=choices, mode=SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
        )

    async def async_step_input(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._number is not None
        number = self._number
        inputs = self._current()
        settings = input_options(self.config_entry.options, number)

        if user_input is not None:
            name = (user_input.get(CONF_NAME) or "").strip()
            device_class = user_input.get(CONF_DEVICE_CLASS) or DEVICE_CLASS_NONE
            if user_input.get(CONF_RESET) or not name:
                inputs.pop(str(number), None)
            else:
                inputs[str(number)] = {
                    CONF_NAME: name,
                    CONF_DEVICE_CLASS: device_class,
                }
                self._enable_entity(number)
            return self.async_create_entry(data={CONF_INPUTS: inputs})

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_NAME,
                    description={"suggested_value": settings.get(CONF_NAME, "")},
                ): TextSelector(),
                vol.Required(
                    CONF_DEVICE_CLASS,
                    default=settings.get(CONF_DEVICE_CLASS) or DEVICE_CLASS_NONE,
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=INPUT_DEVICE_CLASSES,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="device_class",
                    )
                ),
                vol.Optional(CONF_RESET, default=False): BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="input",
            data_schema=schema,
            description_placeholders={"number": str(number)},
        )

    @callback
    def _enable_entity(self, number: int) -> None:
        """Enable the input's entity if the integration had disabled it."""
        registry = er.async_get(self.hass)
        entity_id = registry.async_get_entity_id(
            BINARY_SENSOR_DOMAIN,
            DOMAIN,
            f"{self.config_entry.unique_id}_input_{number}",
        )
        if entity_id is None:
            return
        entry = registry.async_get(entity_id)
        if entry and entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION:
            registry.async_update_entity(entity_id, disabled_by=None)
