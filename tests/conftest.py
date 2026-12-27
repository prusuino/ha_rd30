"""A stand-in for the RD30 behind a serial device server.

The tests talk to a small TCP server on localhost that answers the commands
of the RD30 and pushes a byte when an input changes. Like a device server in
TCP server mode it accepts one client at a time. No real module and no device
server is contacted.
"""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable

import pytest

from custom_components.rd30 import hub as hub_module
from custom_components.rd30.const import EVENT_OFF_BASE, EVENT_ON_BASE

HOST = "127.0.0.1"


class RD30Server:
    """An RD30 with its device server on a free localhost port."""

    def __init__(self) -> None:
        self.inputs: set[int] = set()
        self.identity = 30
        self.connections = 0
        self.refused = 0  # clients turned away because another one is connected
        self.port = 0
        self._server: asyncio.Server | None = None
        self._writer: asyncio.StreamWriter | None = None

    @property
    def has_client(self) -> bool:
        return self._writer is not None

    async def start(self) -> None:
        """Listen; after a stop on the same port as before."""
        self._server = await asyncio.start_server(self._serve, HOST, self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """The device server loses power."""
        if self._server is None:
            return
        self._server.close()
        if self._writer is not None:
            self._writer.close()
        await self._server.wait_closed()
        self._server = None

    def set_input(self, number: int, state: bool) -> None:
        """A contact changes: the module pushes the event byte by itself."""
        (self.inputs.add if state else self.inputs.discard)(number)
        assert self._writer is not None
        self._writer.write(bytes([(EVENT_ON_BASE if state else EVENT_OFF_BASE) + number]))

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._writer is not None:
            self.refused += 1
            writer.close()
            return
        self._writer = writer
        self.connections += 1
        try:
            while command := await reader.read(1):
                writer.write(bytes([self._answer(command[0])]))
        except ConnectionError:
            pass
        finally:
            self._writer = None
            writer.close()

    def _answer(self, command: int) -> int:
        if command == 1:
            return self.identity
        first = (command - 32) * 8 + 1
        return sum(1 << bit for bit in range(8) if first + bit in self.inputs)


@pytest.fixture(autouse=True)
def short_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not wait seconds for the next attempt to reconnect."""
    monkeypatch.setattr(hub_module, "SYNC_QUIET", 0.01)
    monkeypatch.setattr(hub_module, "RECONNECT_MIN", 0.01)
    monkeypatch.setattr(hub_module, "RECONNECT_MAX", 0.02)


@pytest.fixture
async def rd30(socket_enabled: None) -> AsyncIterator[RD30Server]:
    """A running stand-in.

    The Home Assistant test harness blocks sockets; `socket_enabled` allows
    them for the tests that use this fixture (localhost only).
    """
    server = RD30Server()
    await server.start()
    yield server
    await server.stop()


@pytest.fixture
async def other_rd30(socket_enabled: None) -> AsyncIterator[RD30Server]:
    """A second stand-in on another port."""
    server = RD30Server()
    await server.start()
    yield server
    await server.stop()


async def wait_for(condition: Callable[[], object]) -> None:
    """Let the event loop run until the condition holds."""
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)
