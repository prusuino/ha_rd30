"""The hub against an RD30 in memory: no socket is opened, no device contacted."""
from __future__ import annotations

import asyncio

import pytest

from custom_components.rd30 import hub as hub_module
from custom_components.rd30.const import EVENT_OFF_BASE, EVENT_ON_BASE, NUM_INPUTS
from custom_components.rd30.hub import RD30Hub


def on(number: int) -> int:
    return EVENT_ON_BASE + number


def off(number: int) -> int:
    return EVENT_OFF_BASE + number


class FakeRD30:
    """Answers the commands like the device; stands in for the stream writer."""

    def __init__(self, *inputs_on: int) -> None:
        self.reader = asyncio.StreamReader()
        self.inputs = set(inputs_on)
        self.commands: list[int] = []
        # position in the command sequence -> events pushed before that answer
        self.events: dict[int, list[int]] = {}
        self.silent = False
        self.closed = False

    def push(self, event: int) -> None:
        """An input changes: the device sends the event byte by itself."""
        if event > EVENT_ON_BASE:
            self.inputs.add(event - EVENT_ON_BASE)
        else:
            self.inputs.discard(event - EVENT_OFF_BASE)
        self.reader.feed_data(bytes([event]))

    def write(self, data: bytes) -> None:
        for command in data:
            self.commands.append(command)
            if self.silent:
                continue
            for event in self.events.pop(len(self.commands), []):
                self.push(event)
            if command == 1:
                answer = 30
            else:
                first = (command - 32) * 8 + 1
                answer = sum(1 << bit for bit in range(8) if first + bit in self.inputs)
            self.reader.feed_data(bytes([answer]))

    async def drain(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        return None


@pytest.fixture(autouse=True)
def short_silence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hub_module, "SYNC_QUIET", 0.01)


def connected(device: FakeRD30) -> RD30Hub:
    hub = RD30Hub("rd30.invalid", 4001)
    hub._reader, hub._writer = device.reader, device  # type: ignore[assignment]
    return hub


def inputs_on(hub: RD30Hub) -> set[int]:
    assert None not in hub.states[1:]
    return {number for number in range(1, NUM_INPUTS + 1) if hub.states[number]}


async def test_a_sync_reads_all_inputs() -> None:
    device = FakeRD30(1, 8, 9, 17, 30)
    hub = connected(device)
    assert await hub._full_sync() == set(range(1, NUM_INPUTS + 1))
    assert inputs_on(hub) == {1, 8, 9, 17, 30}
    assert device.commands == [1, 32, 33, 34, 35, 1]
    # nothing has changed since
    assert await hub._full_sync() == set()


@pytest.mark.parametrize("position", range(1, 7))
@pytest.mark.parametrize(
    "inputs",
    [
        set(),
        {1, 10, 19, 28},
        {26, 27, 28, 29},  # the last state byte is 30, like the identify reply
        {2, 3, 4, 5, 10, 11, 12, 13, 18, 19, 20, 21, 26, 27, 28, 29},  # all four are 30
        {1, 7},  # a state byte that could be an event
    ],
)
@pytest.mark.parametrize("events", [[on(23)], [off(28)], [on(30), off(30)], [on(6), on(14), off(10)]])
async def test_an_event_during_the_sync_shifts_nothing(position: int, inputs: set[int], events: list[int]) -> None:
    device = FakeRD30(*inputs)
    hub = connected(device)
    device.events[position] = list(events)
    await hub._full_sync()
    assert inputs_on(hub) == device.inputs
    # and nothing is left over that would be taken for an event later
    assert not device.reader._buffer


async def test_an_event_right_after_the_sync_is_applied() -> None:
    device = FakeRD30(1, 7)  # state byte 65, so the hub waits a moment
    hub = connected(device)
    sync = asyncio.create_task(hub._full_sync())
    while len(device.commands) < 6:
        await asyncio.sleep(0)
    device.push(on(26))
    assert 26 in await sync
    assert inputs_on(hub) == {1, 7, 26}


async def test_a_contact_that_never_rests_ends_the_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    """No states rather than wrong ones."""
    device = FakeRD30()
    hub = connected(device)
    device.events = {position: [on(5), off(5)] for position in range(1, 100)}
    with pytest.raises(ConnectionError, match="event in between"):
        await hub._full_sync()
    assert hub.states[1:] .count(None) >= NUM_INPUTS - 1


async def test_a_closed_connection_ends_the_sync() -> None:
    device = FakeRD30()
    device.silent = True
    device.reader.feed_data(bytes([30]))
    device.reader.feed_eof()
    with pytest.raises(ConnectionError, match="closed during sync"):
        await connected(device)._full_sync()
    with pytest.raises(ConnectionError, match="closed during sync"):
        await connected(device)._read_until_quiet()


async def test_events_are_applied_and_unknown_bytes_counted() -> None:
    hub = connected(FakeRD30())
    assert hub._apply_events(bytes([on(1), off(30), on(1)])) == {1, 30}
    assert (hub.states[1], hub.states[30]) == (True, False)
    assert hub.last_event is not None and hub.unknown_bytes == 0
    assert hub._apply_events(bytes([0, 200])) == set()
    assert hub.unknown_bytes == 2


async def test_connect_events_and_connection_loss(monkeypatch: pytest.MonkeyPatch) -> None:
    device = FakeRD30(3)

    async def open_connection(host: str, port: int):
        return device.reader, device

    monkeypatch.setattr(hub_module.asyncio, "open_connection", open_connection)
    hub = RD30Hub("rd30.invalid", 4001)
    calls: list[int | None] = []
    hub.add_listener(lambda: calls.append(26), 26)
    hub.add_listener(lambda: calls.append(None))
    await hub.async_start()
    try:
        while not hub.available:
            await asyncio.sleep(0)
        assert inputs_on(hub) == {3} and hub.connect_count == 1
        calls.clear()
        device.push(on(26))
        while hub.states[26] is not True:
            await asyncio.sleep(0)
        assert calls == [26, None]
        device.reader.feed_eof()
        while hub.available:
            await asyncio.sleep(0)
        assert hub.last_error == "connection closed by peer"
        assert hub.last_disconnected is not None
    finally:
        await hub.async_stop()
    assert device.closed
