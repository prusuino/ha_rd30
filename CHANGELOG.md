# Changelog

## 1.1.0 — 2026-12-27

- **New: Reconfigure.** The menu of the entry changes host and port of the serial device server without deleting the entry. Entity ids, input names and history stay.
- **New: a repair notice** when the module has been silent for more than a minute. It disappears on its own as soon as the module answers again.
- **Changed: when the module cannot be reached while Home Assistant starts**, the entry now shows *Retrying setup* with the reason, and Home Assistant repeats the setup by itself. Until then all entities are unavailable, the *Connection* entity too; before, it was *off* in this case. A link that drops later behaves as before: *Connection* turns *off* and the integration reconnects by itself. An automation that watches *Connection* should also react to `unavailable`, see the example in the README.
- **Fixed: the log repeated the same warning at every attempt to reconnect.** Now there is one line when the link drops and one when it is back.
- **Fixed: `last_error` was empty** when the device server did not answer at all; it now says so.
- **Fixed: a host name that cannot be valid** ended the setup dialog with an unknown error instead of *Connection failed*.
- Inputs without a device class show a contact as their icon, open or closed. An icon you have chosen yourself stays.
- README: use cases, automation examples and known limitations.
- **Quality scale: Platinum** (from Bronze), self-assessed; the per-rule status is in `quality_scale.yaml`. Tests cover 98 % of the code, and mypy checks the types in strict mode on every push.

## 1.0.4 — 2026-12-22

- **Fixed: an input that changed exactly during the regular check shifted the states of other inputs**, which could show false alarms or hide real ones for up to a minute.

## 1.0.3 — 2026-12-15

- **README rewritten.** Short highlights at the top, the features as chapters of their own before the installation, then automations and troubleshooting. All links are full links, so they also work where the README is shown outside GitHub.
- Nothing changes in how the integration works.

## 1.0.2 — 2026-11-19

- The Home Assistant Marketplace lists the integration under *Hubs & protocols → Building automation* and *Sensors → Door & window*. Nothing changes in how the integration works.

## 1.0.1 — 2026-11-06

- **Fixed: the diagnostics download contained private values.** Host, port and the names given to the inputs are now redacted, and an address in the last error text is masked. An input name can tell what a building's alarm system watches. If you have shared a diagnostics file from 1.0.0, consider these values exposed.

## 1.0.0 — 2026-10-24

First public release.

- **Options flow for the inputs:** name any of the 30 inputs and give it a device class (door, moisture, running, …) under *Configure*. Named inputs are enabled automatically; unnamed ones stay disabled and are called *Input n*. Previously the names of the wired inputs were compiled into the code.
- Entity names and the connectivity entity's attributes are now English (`connected_since`, `last_disconnected`, `connect_count`, `last_event`, `unknown_bytes`, `last_error`); the entity names are translated (English, German, French, Italian). Existing entity ids are kept — Home Assistant keeps the registry ids once created.
- Each input entity carries its input number as the attribute `input`.
- Diagnostics download includes the configured input names.
- Config flow uses selectors; the port field is validated (1–65535).
- Repository prepared for HACS as a custom repository (`hacs.json`, validation workflow, MIT license, security policy).

Earlier versions (0.1 – 0.5) were private and are summarised here for reference:

- 0.5.x — resync race fixed, backoff reset after a healthy connection, state writes only for inputs that changed.
- 0.4.0 — inputs 26 and 27 wired.
- 0.3.x — identity anchor (command 1 → 30) to realign the byte stream before every query sequence.
- 0.2.x — connectivity diagnostic entity with link history and unknown-byte counter, downloadable diagnostics.
- 0.1.0 — first working version: 30 inputs as binary sensors, event-driven, periodic resync, reconnect with backoff.
