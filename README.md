<img src="https://raw.githubusercontent.com/prusuino/ha_rd30/main/assets/rd30_readme_header_1280x320.png" alt="AK Modul-Bus RD30 — Home Assistant Integration" width="100%">

# RD30 Digital Interface for Home Assistant

[![marketplace_badge](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg)](https://hacs.xyz/docs/marketplace/)
[![Validate](https://github.com/prusuino/ha_rd30/actions/workflows/validate.yml/badge.svg)](https://github.com/prusuino/ha_rd30/actions/workflows/validate.yml)
[![Tests](https://github.com/prusuino/ha_rd30/actions/workflows/tests.yml/badge.svg)](https://github.com/prusuino/ha_rd30/actions/workflows/tests.yml)
[![Quality scale](https://img.shields.io/badge/Quality%20Scale-Platinum-e5e4e2.svg)](https://developers.home-assistant.io/docs/core/integration-quality-scale/)

Reads the 30 digital contact inputs of an **AK MODUL-BUS RD30** module into
Home Assistant as binary sensors.

> [!IMPORTANT]
> **The RD30 alone is not enough.** The module only has an RS-232 serial
> port, and this integration speaks TCP/IP. You need a **serial device
> server** (serial-to-Ethernet converter) such as a **Moxa NPort 5110**
> between the RD30 and your network — see [What you need](https://github.com/prusuino/ha_rd30#what-you-need).
> Plugging the RD30 into the Home Assistant host with a USB-to-serial
> adapter is **not** supported.

The RD30 pushes a byte on every input change, so this is a true
`local_push` integration: no polling delay, no cloud, no vendor account.

## Features

- 30 inputs as `binary_sensor` entities; **name them and pick a device class
  in the UI** (*Configure* on the integration) — no YAML, no code changes
- Event-driven updates (the module reports changes by itself)
- Full state query on connect, plus a periodic resync every minute — it
  heals a missed byte and doubles as the watchdog for a half-open TCP session
- Automatic reconnect with backoff (5 → 60 s), reset after every healthy
  connection
- Device identity check (`1` → `30`) during setup, so a wrong host or a
  wrong serial device is caught immediately instead of silently doing nothing
- **Reconfigure** for a new address of the device server; entity ids, names
  and history stay
- Repair notice when the module has been silent for more than a minute
- Diagnostic connectivity entity with connect/disconnect timestamps, a
  reconnect counter, the last error text and a counter for bytes the
  protocol does not know
- Downloadable diagnostics with the link history and all raw input states;
  host, port and input names are redacted
- English, German, French and Italian

## Use cases

- **Water, smoke and technical alarms**: detectors with a potential-free contact report to Home Assistant the moment they switch.
- **Doors, windows and gates** with wired reed contacts, for example from an older alarm system, without batteries or radio.
- **Status contacts of machines and heating**: burner running, pump fault, tariff signal, fill level.
- **Wired push buttons** as triggers for automations.

[![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_rd30&category=integration)

## What you need

```
 AK MODUL-BUS RD30 ──── RS-232 ────► Moxa NPort 5110 ──── Ethernet ────► Home Assistant
 30 contact inputs    crossed cable   (or a comparable      your LAN      this integration
                      9600 8N1        serial device server)               TCP client
```

| Part | Role | Notes |
|---|---|---|
| **RD30 module** | Reads the 30 contacts and reports changes on its serial port | Powered according to its data sheet; inputs 1–24 dry contacts, 25–30 opto-isolated |
| **Serial device server** (required) | Turns the RS-232 port into a TCP socket on your network | Tested with a **Moxa NPort 5110**. Any device server with a raw **TCP Server** mode (no telnet, no RFC 2217) should work, but only the NPort has been verified |
| **Crossed RS-232 cable** | RD30 ↔ device server | Pins 2↔3 crossed, 5 straight through — both ends are wired as DTE |
| **Home Assistant** | Runs this integration | 2025.4 or newer, network access to the device server |

Without the serial device server there is nothing for the integration to
connect to: it opens a TCP connection to the server's IP address and port,
and it has no serial-port mode of its own.

## Entities

| Entity | Type | Notes |
|---|---|---|
| *Input 1* … *Input 30* (or your names) | `binary_sensor` | `on` = contact closed. Attribute `input` holds the input number. Unavailable while the link is down or before the first sync. |
| *Connection* | `binary_sensor`, device class `connectivity`, diagnostic | Turns `off` and stays **available when the connection drops** — a diagnostic entity that goes `unavailable` on connection loss would be silent exactly when it is needed. Only when the module cannot be reached while Home Assistant starts is it `unavailable` like the rest, until the setup succeeds. |

Attributes of the *Connection* entity:

| Attribute | Meaning |
|---|---|
| `host`, `port` | where the integration is connecting to |
| `connected_since` | start of the current connection |
| `last_disconnected` | when the connection last dropped |
| `connect_count` | connect counter — rising means a flapping link |
| `last_event` | last pushed input change |
| `unknown_bytes` | bytes the protocol does not know — rising means wrong baud rate, data packing, or a second client on the port |
| `last_error` | last error text, e.g. `device did not answer identify (30)` |

## Device server settings

Configure the serial device server before you add the integration:

| Setting | Value |
|---|---|
| Operation mode | **TCP Server** (raw socket) |
| TCP port | 4001 (any free port works; enter it in the integration) |
| Serial | **9600 baud, 8 data bits, no parity, 1 stop bit** |
| Flow control | none |
| Data packing (Moxa) | Packing length 0, delimiters disabled, Force transmit 0 |

> [!IMPORTANT]
> On a Moxa NPort, check **Data Packing** before anything else:
> `Packing length 0`, both delimiters **disabled**, `Force transmit 0`.
> With a delimiter enabled, the NPort buffers everything until that byte
> arrives — and the RD30 sends bare single bytes that never include it.
> The symptom is a TCP connection that opens fine and then stays completely
> silent in both directions.

> [!NOTE]
> A serial device server in TCP server mode usually accepts **one** client
> at a time. Close any other tool that is connected to the port before you
> set up the integration, and do not point two Home Assistant instances at
> the same RD30.

## Installation

### Home Assistant Marketplace (custom repository)

The integration is not in the Marketplace default catalog, so add it once as a
custom repository:

1. Click the button — it opens the Marketplace (HACS before Home Assistant 2026.11) on your instance with this repository
   pre-filled — and confirm **Add**:

   [![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_rd30&category=integration)

   Without the button: Settings → Marketplace → three-dot menu → **Custom repositories** →
   `https://github.com/prusuino/ha_rd30`, type **Integration** → **Add**.
2. Open **RD30 Digital Interface** in the Marketplace and click **Download**.
3. Restart Home Assistant.

### Manual

Copy `custom_components/rd30` into your Home Assistant `config/custom_components/`
directory and restart Home Assistant.

## Setup

**Settings → Devices & Services → Add Integration → RD30 Digital Interface.**
Enter the host and TCP port of the serial device server. The integration
sends the identity command and only creates the entry when the module
answers.

### Naming the inputs

All 30 inputs exist from the start, but only the ones you name are enabled —
the unwired rest stays out of your entity list until you need it.

Open the integration, click **Configure**, pick an input, enter a name and
choose a device class (door, window, moisture, running, …). The entity is
enabled and renamed right away. Tick **Reset** to remove the settings again;
the entity then falls back to *Input n*.

### Changing the address

When the device server gets a new address, choose **Reconfigure** in the menu (⋮)
of the entry and enter host and port. The module is asked for its identity at the
new address first; the running connection is released for that moment, because a
device server usually accepts one client. The entity ids, the names of the inputs
and the history stay.

## Automation examples

A water detector on input 26, named *Water leak utility room*. Your entity ids are
shown in the entity list of the device:

```yaml
alias: Water leak
triggers:
  - trigger: state
    entity_id: binary_sensor.rd30_digital_interface_water_leak_utility_room
    from: "off"
    to: "on"
actions:
  - action: notify.notify
    data:
      message: Water in the utility room
```

A message when the module cannot be reached for five minutes, so that a silent
detector is noticed. `unavailable` covers a module that is already missing when
Home Assistant starts:

```yaml
alias: RD30 not reachable
triggers:
  - trigger: state
    entity_id: binary_sensor.rd30_digital_interface_connection
    to:
      - "off"
      - unavailable
    for: "00:05:00"
actions:
  - action: notify.notify
    data:
      message: The RD30 does not answer
```

## Removal

**Settings → Devices & Services → RD30 Digital Interface → ⋮ → Delete.** The device and its 31 entities are
removed with the entry. The integration stores nothing outside Home Assistant, and the serial device server keeps
its settings. To remove the files as well, uninstall the integration in the Marketplace (or delete
`custom_components/rd30`) and restart Home Assistant.

## Troubleshooting

- **The setup says that the device did not answer the identity request.** The TCP connection works, but the module does not reply: check the serial settings (9600 8N1), the crossed cable and the data packing (see [Device server settings](https://github.com/prusuino/ha_rd30#device-server-settings)), and that the serial device behind the server is the RD30.
- **The TCP connection opens and stays silent.** On a Moxa NPort a delimiter is enabled under **Data Packing**: set packing length 0, both delimiters disabled and force transmit 0.
- **The setup says "Connection failed", or the link drops again and again.** Check host and port of the device server. In TCP server mode it usually accepts one client: close any other tool on the port and do not point a second Home Assistant instance at it. A rising `connect_count` on the *Connection* entity means a flapping link.
- **`unknown_bytes` keeps rising.** Wrong baud rate, data packing, or a second client on the port.
- **Most inputs are missing from the entity list.** Only the inputs you have named are enabled; name the others under **Configure** (see [Naming the inputs](https://github.com/prusuino/ha_rd30#naming-the-inputs)).
- **The inputs are unavailable.** The link is down. The *Connection* entity shows the last error in `last_error`, and the integration reconnects by itself after 5 to 60 seconds.
- **The entry says "Retrying setup".** The module could not be reached when Home Assistant started. Home Assistant repeats the setup by itself; the reason is shown at the entry.
- **A repair notice says that the RD30 does not answer.** It has been silent for more than a minute. Check power, network and cable of the device server; if it got a new address, see [Changing the address](https://github.com/prusuino/ha_rd30#changing-the-address). The notice disappears on its own.
- **Inputs 25–30 do not react to a plain contact.** They are opto-isolated for 5–24 V; only inputs 1–24 are dry contacts against GND.
- **Something else.** Download the diagnostics of the entry: they hold the link history and all raw input states, with host, port and input names redacted.

## Known limitations

- The RD30 has inputs only; there is nothing to switch.
- An input that closes and opens again while the link is down is missed; the states are read again on reconnect.
- If an event byte gets lost on the serial line, the input is corrected by the next full query, after a minute at most. A link that dies without closing the connection is noticed in the same time.
- One client per device server, see [Device server settings](https://github.com/prusuino/ha_rd30#device-server-settings). While another program holds the port, the integration has no data.
- There is no debouncing: a bouncing contact shows up as several changes. Use `for:` in the trigger of an automation.
- The module has no serial number to read, so it cannot be found automatically and is recognised by its address.
- Only the Moxa NPort 5110 has been verified as a device server.

## Quality scale

The integration declares **Platinum** on the [Home Assistant integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/). Bronze: a config flow with tests, unique ids for every entity, brand images, installation and removal instructions, a connection check before an entry is created and at every setup, no duplicate entries, runtime data on the config entry. Silver on top of it: the inputs turn unavailable when the module does not answer and that is logged once, entries unload cleanly, every setup and configuration parameter is documented, parallel updates are declared, and the tests cover more than 95 % of the code (the test workflow fails below that). Gold on top of that: a device, a diagnostics download, a repair notice when the module stays silent, a Reconfigure flow for the address of the device server, entity names, icons and error messages from the translation files in English, German, French and Italian, inputs without a name disabled by default, and documentation of the data updates, use cases, examples, known limitations and troubleshooting. Discovery and automatically added devices do not apply, because a serial device server does not announce the module behind it and the module has a fixed set of 30 inputs. Platinum on top of that: there is no dependency, the client is asynchronous, and the whole code is typed and checked by mypy in strict mode on every push. The tier is self-assessed, as it is for every custom integration; the per-rule status is in `custom_components/rd30/quality_scale.yaml`.

## Protocol

Serial: **9600 baud, 8N1, no handshake.**

The module reports changes on its own:

| Direction | Byte | Meaning |
|---|---|---|
| RD30 → host | `128 + n` (129…158) | input *n* closed |
| RD30 → host | `64 + n` (65…94) | input *n* opened |

Queries — one byte out, one byte back:

| Command | Reply |
|---|---|
| `1` | `30` (device identification) |
| `32` | bit field, inputs 1–8 |
| `33` | bit field, inputs 9–16 |
| `34` | bit field, inputs 17–24 |
| `35` | bit field, inputs 25–30 |

Inputs 1–24 are dry contacts against GND; inputs 25–30 are opto-isolated
for 5–24 V.

Event bytes and query replies share the same value space, and the protocol
has no framing — so a query sequence always starts with command `1`. Its
reply `30` is a value no event byte can take, which makes it an anchor the
stream can be realigned on: everything arriving before it is a pushed event
and is applied as one.

Without that anchor a single event byte landing in the query window is
consumed as the reply to command `32`, and every following reply shifts by
one group — inputs 25–30 silently inherit the states of 17–24 and keep them
until the next resync.

An event can also land after the anchor, between the replies. So command `1`
closes the sequence as well, and the four state bytes only count when nothing
else came in between; otherwise they are queried again.

## Branding

`custom_components/rd30/brand/` ships the icon and logo directly with the
integration. Since Home Assistant 2026.3 local brand images take priority
over the brands CDN, so the integration shows its own icon without any
pull request against `home-assistant/brands`.

Source files (SVG/HTML) and additional sizes live in `assets/`;
`brands/custom_integrations/rd30/` holds a ready-to-submit copy should the
integration ever be published through the brands repository.

## Disclaimer

This is an independent project, not affiliated with or endorsed by
AK MODUL-BUS Computer GmbH or Moxa Inc. Use at your own risk.

## Related integrations

More Home Assistant integrations from the same author:

- [Swiss Meteo](https://github.com/prusuino/ha_swiss_meteo) — MeteoSwiss open data: local forecast, live station values, official warnings, pollen, radar, station history and dashboard cards
- [Swiss Public Alerts](https://github.com/prusuino/ha_swiss_public_alerts) — official Alertswiss warnings for your location
- [Swiss Earthquakes](https://github.com/prusuino/ha_swiss_earthquakes) — recent earthquakes from the Swiss Seismological Service on a map
- [Swiss Avalanche Bulletin](https://github.com/prusuino/ha_swiss_avalanche_bulletin) — SLF avalanche danger for your region
- [Swiss Waters](https://github.com/prusuino/ha_swiss_waters) — live water temperature, water level, discharge and flood danger of Swiss rivers and lakes
- [Swiss Hail Protection](https://github.com/prusuino/ha_swiss_hail_protection) — Swiss hail warnings for your blinds: the official VKF hail-protection signal or the MeteoSwiss hail radar around your location
- [Swiss Electricity Price](https://github.com/prusuino/ha_swiss_electricity_price) — official ElCom electricity tariffs for your municipality
- [Swiss Solar Reference Price](https://github.com/prusuino/ha_swiss_solar_reference_price) — Swiss solar feed-in reference market price
- [Swiss Solar Forecast](https://github.com/prusuino/ha_swiss_solar_forecast) — PV production forecast from the MeteoSwiss local forecast and the Sonnendach solar cadastre
- [Marstek Venus Surplus Control](https://github.com/prusuino/ha_venus_surplus_control) — runs a Marstek Venus battery from PV surplus, also next to an inverter battery
- [Swiss Charging Stations](https://github.com/prusuino/ha_swiss_charging_stations) — real-time availability and prices of public EV charging stations in Switzerland
- [Austrian Charging Stations](https://github.com/prusuino/ha_austrian_charging_stations) — real-time availability of public EV charging stations in Austria
- [Swiss Public Transport](https://github.com/prusuino/ha_swiss_transport) — departure boards and connections for Swiss public transport
- [Swiss Parking](https://github.com/prusuino/ha_swiss_parking) — real-time parking availability in Swiss cities
- [Swiss Shared Mobility](https://github.com/prusuino/ha_swiss_shared_mobility) — shared bikes, e-scooters and cars available near you in Switzerland
- [Innoxel Master 3](https://github.com/prusuino/ha_innoxel_master3) — local control for INNOXEL building automation
- [Swiss Lottery](https://github.com/prusuino/ha_swiss_lottery) — the latest Swiss Lotto, EuroMillions and EuroDreams draws from Swisslos, your tickets checked against every draw, with a dashboard card
- [Swiss Webcams](https://github.com/prusuino/ha_swiss_webcams) — the weather cameras of MeteoSwiss and any webcam of your own, with a card for panoramas

---
*If you find this integration useful, you can [buy me a coffee](https://www.buymeacoffee.com/prusuino).*
