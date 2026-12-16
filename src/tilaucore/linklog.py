#
# ABOUT
# Peripheral link lifecycle in the exported log, and a guard against log floods.

# LICENSE
# This program or module is free software: you can redistribute it and/or
# modify it under the terms of the GNU General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# version 3 of the License, or (at your option) any later version. It is
# provided for educational purposes and is distributed in the hope that
# it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
# the GNU General Public License for more details.

"""One line per link event, written to artisan.log, so one exported log says
what was configured, whether a connection was tried, how it ended and why.

Lines read ``LINK <transport> <event> key=value …`` and come from the
``tilau.link.<transport>`` loggers, which logging.json sends to the log file
(INFO always, DEBUG when debug logging is on) as well as to the TilauScope
Debug stream. Addresses go through ``short_id`` first: the raw log is sent as
it is by some paths, and the last two bytes are enough to tell boxes apart.

``RepeatSuppressFilter`` sits on the log file handler: an error repeated from
the same place (a traceback per sample when a device stops answering) is
written once per window with a count, instead of rotating the whole log away.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Any, Final

_MAC: Final = re.compile(r"(?i)^(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}$")
_UUID: Final = re.compile(r"(?i)^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
_HEXISH: Final = re.compile(r"(?i)^[0-9a-f:\-]{8,}$")   # another way of writing an address

_FAILURES_IN_FULL: Final[int] = 3     # failed attempts logged one by one, the first with its traceback
_FAILURE_EVERY_S: Final[float] = 30.0  # then one line per this many seconds
_ALIVE_EVERY_S: Final[float] = 60.0    # link summary while connected
_SAMPLE_CHARS: Final[int] = 80         # first frame shown up to this length


def short_id(address: Any) -> str:
    """The last two bytes of a MAC (``…4E:5F``), the last four digits of a
    CoreBluetooth UUID, the last five characters of anything else written in
    hex digits; a port name (COM4, /dev/cu.usbserial-1420) is kept as it is."""
    if address is None:
        return "none"
    text = str(address).strip()
    if not text or text == "none":
        return "none"
    if _MAC.match(text):
        return "…" + text[-5:].upper()
    if _UUID.match(text):
        return "…" + text[-4:].upper()
    if _HEXISH.match(text):
        return "…" + text[-5:].upper()
    return text


def _value(value: Any) -> str:
    text = str(value)
    return repr(text) if (not text or " " in text) else text


class LinkLog:
    """The lifecycle of one link: connecting, connected, first frame, alive,
    failed attempts, lost, closed. Ints, floats and one clock read: safe from
    any thread, no I/O beyond the logging call."""

    def __init__(self, transport: str, clock: Callable[[], float] = time.monotonic) -> None:
        self.transport = transport
        self.log = logging.getLogger(f"tilau.link.{transport}")
        self._clock = clock
        self._connected_at: float | None = None
        self._rx = 0
        self._last_rx = 0.0
        self._next_alive = 0.0
        self._failures = 0
        self._next_failure_line = 0.0

    def event(self, kind: str, /, level: int = logging.INFO, exc_info: Any = None, **fields: Any) -> None:
        line = " ".join([f"LINK {self.transport} {kind}", *(f"{k}={_value(v)}" for k, v in fields.items())])
        self.log.log(level, "%s", line, exc_info=exc_info)

    def connecting(self, target: Any, **fields: Any) -> None:
        self.event("connecting", target=short_id(target), attempt=self._failures + 1, **fields)

    def connected(self, target: Any, took_s: float | None = None, **fields: Any) -> None:
        now = self._clock()
        if took_s is not None:
            fields["took"] = f"{took_s:.1f}s"
        if self._failures:
            fields["after_failures"] = self._failures
        self.event("connected", target=short_id(target), **fields)
        self._connected_at = now
        self._rx = 0
        self._next_alive = now + _ALIVE_EVERY_S
        self._failures = 0

    def failed(self, error: BaseException) -> None:
        """A connection attempt that did not succeed: the first with its
        traceback, the next ones on one line, then one line per 30 s."""
        self._failures += 1
        self._connected_at = None
        now = self._clock()
        err = f"{type(error).__name__}: {error}"
        if self._failures == 1:
            self.event("failed", logging.WARNING, exc_info=error, attempt=1, err=err)
        elif self._failures <= _FAILURES_IN_FULL or now >= self._next_failure_line:
            self.event("failed", attempt=self._failures, err=err)
        else:
            return
        if self._failures >= _FAILURES_IN_FULL:
            self._next_failure_line = now + _FAILURE_EVERY_S

    def rx(self, sample: bytes | str) -> None:
        """A frame received: the first one is shown, then one summary a minute."""
        now = self._clock()
        self._rx += 1
        self._last_rx = now
        if self._connected_at is None:
            return
        if self._rx == 1:
            self.event("first_rx", after=f"{now - self._connected_at:.1f}s",
                       sample=repr(sample)[:_SAMPLE_CHARS])
        elif now >= self._next_alive:
            self._next_alive = now + _ALIVE_EVERY_S
            self.event("alive", up=f"{now - self._connected_at:.0f}s", rx=self._rx)

    def lost(self, reason: str, level: int = logging.WARNING) -> None:
        self.event("lost", level, reason=reason, **self._session())
        self._connected_at = None

    def closed(self) -> None:
        self.event("closed", **self._session())
        self._connected_at = None

    def _session(self) -> dict[str, Any]:
        if self._connected_at is None:
            return {"connected": "no"}
        now = self._clock()
        age = f"{now - self._last_rx:.1f}s" if self._rx else "never"
        return {"up": f"{now - self._connected_at:.0f}s", "rx": self._rx, "last_rx": age}


class RepeatSuppressFilter(logging.Filter):
    """Write a warning or an error repeated from the same place once per window.

    The place is the logger, file and line, plus the exception type, or the
    message when there is no exception. INFO and DEBUG always pass: they are
    lifecycle lines and traces, each worth reading. The next one written after
    the window carries the count of those left out.
    """

    def __init__(self, window_s: float = 30.0, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self._window_s = window_s
        self._clock = clock
        self._lock = threading.Lock()
        self._seen: dict[tuple, list] = {}   # place -> [written at, left out since, first left out (wall clock)]

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno < logging.WARNING:
            return True
        try:
            exc_type = record.exc_info[0] if record.exc_info else None
            what = exc_type.__name__ if exc_type is not None else record.getMessage()
        except Exception:  # noqa: BLE001 - a malformed record is written as it is
            return True
        place = (record.name, record.pathname, record.lineno, what)
        now = self._clock()
        with self._lock:
            seen = self._seen.get(place)
            if seen is not None and now - seen[0] < self._window_s:
                if seen[1] == 0:
                    seen[2] = record.created
                seen[1] += 1
                return False
            left_out, since = (seen[1], seen[2]) if seen is not None else (0, 0.0)
            if len(self._seen) > 500:
                self._seen.clear()
            self._seen[place] = [now, 0, 0.0]
        if left_out:
            record.msg = (f"{record.getMessage()} (+{left_out} identical left out since "
                          f"{time.strftime('%H:%M:%S', time.localtime(since))})")
            record.args = None
        return True


def install_repeat_filter(handler_name: str = "file") -> None:
    """Put the filter on the log file handler, once."""
    handler = logging.getHandlerByName(handler_name)
    if handler is not None and not any(isinstance(f, RepeatSuppressFilter) for f in handler.filters):
        handler.addFilter(RepeatSuppressFilter())
