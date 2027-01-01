# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""Govee room sensors: they broadcast temperature, humidity and battery, and are never connected to.

Govee publishes no format: the layouts are the ones the govee-ble library (Bluetooth-Devices, used by
Home Assistant) reads, checked on the frames it recorded. Only room sensors are listed: a meat
thermometer is never offered as the room.
"""

import re
import struct

_NAME = re.compile(r"(?:Govee_|GV)H?(5\d{3})(?:_(\w+))?", re.IGNORECASE)
# Apple's beacon, sent beside the reading and sometimes glued to its end.
_APPLE = b"\x4c\x00"
_BEACON = b"\x4c\x00\x02\x15INTELLI_ROCKS"

# (model, payload length): where the reading starts. Packed: three bytes hold the sign, the temperature
# and the humidity, the fourth the battery and an error flag. Plain: two little-endian hundredths, the battery.
_PACKED = {**{(m, 6): 1 for m in ("5072", "5075")},
           **{(m, n): 2 for m in ("5100", "5101", "5102", "5103", "5104", "5105", "5108", "5110", "5174", "5177", "5179")
              for n in (6, 8)}}
_PLAIN = {("5074", 7): 1, ("5051", 9): 1, ("5052", 9): 1, ("5071", 9): 1, ("5179", 9): 4}
_MODELS = {model for model, _length in (*_PACKED, *_PLAIN)}


def identify(name: str | None) -> tuple[str, str] | None:
    """(model, the end of its name) of a room sensor, from its advertised name; None for anything else."""
    match = _NAME.match(name or "")
    if match is None or match[1] not in _MODELS:
        return None
    return f"Govee H{match[1]}", match[2] or ""


def read(name: str | None, manufacturer: list[str]) -> dict | None:
    """The room in an advertisement: its manufacturer fields in hex, company identifier included."""
    if identify(name) is None:
        return None
    model = _NAME.match(name)[1]
    for field in manufacturer:
        data = bytes.fromhex(field)
        if data.startswith(_APPLE):
            continue
        payload = data[2:].split(_BEACON)[0]
        key = (model, len(payload))
        if key in _PACKED:
            at = _PACKED[key]
            packed = int.from_bytes(payload[at:at + 3], "big")
            if payload[at + 3] & 0x80: # the sensor reports an error
                continue
            magnitude = packed & 0x7FFFFF
            temperature, humidity = magnitude // 1000 / 10, magnitude % 1000 / 10
            if packed & 0x800000:
                temperature = -temperature
        elif key in _PLAIN:
            temperature, humidity = (v / 100 for v in struct.unpack_from("<hH", payload, _PLAIN[key]))
        else:
            continue
        if -10 <= temperature <= 50 and 0 <= humidity <= 100: # the room band, as TilauAmbient's
            return {"temperature_c": round(temperature, 1), "humidity_pct": round(humidity, 1)}
    return None
