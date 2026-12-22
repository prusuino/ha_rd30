# Changelog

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
