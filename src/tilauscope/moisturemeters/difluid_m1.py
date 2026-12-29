# LICENSE
# This file is part of TilauScope, a fork of Artisan Roaster Scope.
# TilauScope is free software: you can redistribute it and/or modify it under
# the terms of the GNU Affero General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option) any
# later version. It is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License
# for more details. You should have received a copy of the GNU Affero General
# Public License along with this program. If not, see
# <https://www.gnu.org/licenses/>.

# AUTHOR
# TiLau 2026


"""DiFluid CoffMeter M1 Bluetooth driver — green-bean moisture, density, temperature.

DiFluid publishes no SDK for the M1, and the M1 encrypts its link. TilauScope
therefore ships only the protocol (clear text), and the owner of an M1 supplies
the AES key — read from the DiFluid app, pasted in Config › Sensors. The key is
never in this code: this module builds the commands in clear, encrypts them with
the user's key, and decrypts the result with it. Nothing device-specific or
secret is stored here.

Protocol (established from an M1 the owner holds, 2026-12-29):

- Frame on characteristic FF01 (service 00E0): ``DA DA | escaped payload | T0 T1 | 0A 0A``.
  ``FA`` escapes a ``FA``/``DA``/``0A`` byte inside the payload. ``T0 T1`` is a
  two-byte command trailer the device validates; its value is stateful and not
  reproducible, so each fixed command carries the constant the device accepts
  (a checksum, not a secret, not the key).
- Payload (unescaped) = AES-128-CBC ciphertext of the command, 16-byte blocks,
  fixed IV. The command in clear is
  ``01 | group | cmd | 00 | len(u16 LE) | data | CRC16/MODBUS(u16 LE)`` zero-padded to 16.
- A reply swaps the leading ``01`` for ``00``. The green-bean result is group 03
  command 0A: ``ts(u32) | 00000000 | moisture(f32) | density(f32) | temperature(f32) | type(u16) | …``.
- Waking the meter and starting a measurement: INFO, then set the sample type to
  green, then START. The meter then pushes the result on FF01 on its own.

- M1Protocol: pure codec (no Qt, no BLE), testable with any key.
- M1BLE: ClientBLE transport.
- DifluidM1: the MoistureMeter facade registered in tilauscope.moisturemeters.
"""

import logging
import struct
import time
from typing import Final, override, TYPE_CHECKING

from PyQt6.QtCore import pyqtSignal, pyqtSlot

from artisanlib.ble_port import ClientBLE

if TYPE_CHECKING:
    from bleak.backends.characteristic import BleakGATTCharacteristic  # pylint: disable=unused-import

from tilauscope.moisturemeters import MoistureReading
from tilauscope.moisturemeters.base import MoistureMeter
from tilauscope.scales.base import FrameDiagnostics

_log: Final[logging.Logger] = logging.getLogger(__name__)
_logd: Final[logging.Logger] = logging.getLogger("tilau")

SERVICE_UUID: Final[str] = "000000e0-0000-1000-8000-00805f9b34fb"   # the M1 shares the Omni's service
DATA_UUID: Final[str] = "0000ff01-0000-1000-8000-00805f9b34fb"      # notify + write

PREAMBLE: Final[bytes] = b"\xda\xda"
TERMINATOR: Final[bytes] = b"\x0a\x0a"
ESCAPE: Final[int] = 0xFA
IV: Final[bytes] = bytes.fromhex("534d08da42cc63ee2687c9f8a7e7819b")   # fixed init vector, not secret

SAMPLE_GREEN: Final[int] = 2    # the sample type: green beans (the roaster's use)

GROUP_INFO: Final[int] = 5
GROUP_SETTINGS: Final[int] = 4
GROUP_MEASURE: Final[int] = 3
CMD_INFO: Final[int] = 2       # group 5: read device info
CMD_SET_TYPE: Final[int] = 2   # group 4: set the sample type
CMD_START: Final[int] = 0x0e
CMD_RESULT: Final[int] = 0x0a

COMMAND_SPACING_S: Final[float] = 0.2


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _escape(payload: bytes) -> bytes:
    out = bytearray()
    for byte in payload:
        if byte in (ESCAPE, 0xDA, 0x0A):
            out += bytes([ESCAPE, byte])
        else:
            out.append(byte)
    return bytes(out)


def _unescape(payload: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(payload):
        if payload[i] == ESCAPE and i + 1 < len(payload):
            out.append(payload[i + 1])
            i += 2
        else:
            out.append(payload[i])
            i += 1
    return bytes(out)


class M1Protocol:
    """Pure DiFluid M1 codec. Builds and reads frames with a given 16-byte key.

    No Qt, no BLE: a test drives it with any key. A result frame may span several
    notifications, so feed() keeps the unfinished tail.
    """

    def __init__(self, key: bytes) -> None:
        self._key = key
        self._buf = b""

    def reset(self) -> None:
        self._buf = b""

    def _cipher(self):  # noqa: ANN202
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        return Cipher(algorithms.AES(self._key), modes.CBC(IV))

    def command(self, group: int, cmd: int, data: bytes, trailer: bytes) -> bytes:
        """One wire frame for a command, encrypted with the key."""
        body = bytes([1, group, cmd, 0]) + struct.pack("<H", len(data)) + data
        body += struct.pack("<H", crc16_modbus(body))
        body += b"\x00" * (-len(body) % 16)
        ciphertext = self._cipher().encryptor().update(body)
        return PREAMBLE + _escape(ciphertext) + trailer + TERMINATOR

    def feed(self, chunk: bytes) -> list[tuple[int, int, bytes]]:
        """Add a notification; return the complete decrypted (group, cmd, data) frames."""
        buf = self._buf + chunk
        frames: list[tuple[int, int, bytes]] = []
        while True:
            start = buf.find(PREAMBLE)
            if start < 0:
                buf = buf[-1:] if buf.endswith(PREAMBLE[:1]) else b""   # a lone DA may be half a preamble
                break
            end = buf.find(TERMINATOR, start + 2)
            if end < 0:
                buf = buf[start:]                 # frame incomplete, wait for the rest
                break
            frame = self._decode(buf[start + 2:end])
            if frame is None:                     # a frame cut short before this one: read the last begun
                frame = self._decode(buf[buf.rfind(PREAMBLE, start, end) + 2:end])
            if frame is not None:
                frames.append(frame)
            buf = buf[end + 2:]
        self._buf = buf
        return frames

    def _decode(self, escaped_with_trailer: bytes) -> tuple[int, int, bytes] | None:
        body = _unescape(escaped_with_trailer)
        # Whole blocks, then the 2-byte trailer. The trailer is not escaped: an FA in it is taken for an
        # escape, a last 0A for the terminator, and either leaves one byte of it.
        size = (len(body) - 1) // 16 * 16
        if size < 16 or len(body) - size > 2:
            return None
        ciphertext = body[:size]
        plain = self._cipher().decryptor().update(ciphertext)
        length = struct.unpack_from("<H", plain, 4)[0]
        if 6 + length > len(plain):
            return None
        return plain[1], plain[2], plain[6:6 + length]

    @staticmethod
    def result_reading(data: bytes) -> MoistureReading | None:
        """Decode a group 03 command 0A result into a reading (green-bean fields)."""
        if len(data) < 22:
            return None
        moisture, density, temperature = struct.unpack_from("<fff", data, 8)
        return MoistureReading(round(moisture, 1), round(density), round(temperature, 1))


class M1BLE(ClientBLE):  # pyright: ignore [reportGeneralTypeIssues] # Argument to class must be a base class
    connected_signal = pyqtSignal()
    disconnected_signal = pyqtSignal()
    reading_signal = pyqtSignal(object)   # MoistureReading

    KEY: Final[str] = "difluid_m1"

    # Waking the link: a single INFO is enough for the meter to push its measurements. The
    # measurement itself is started on the meter by the roaster (the Omni works the same way):
    # pressing the meter's button pushes a result on FF01, which this driver decodes. We never
    # send START — that would measure an empty cup the moment the card opens. The trailer is the
    # 2-byte constant the device accepts for INFO (a checksum, not a secret).
    _WAKE: Final[tuple[tuple[int, int, bytes, bytes], ...]] = (
        (GROUP_INFO, CMD_INFO, b"", bytes.fromhex("8d90")),
    )

    def __init__(self, address: str, key: bytes) -> None:
        super().__init__()
        self.diag = FrameDiagnostics(self.KEY)
        self._protocol = M1Protocol(key)
        self._is_stopping = False
        self.add_device_description(SERVICE_UUID, "")
        self.add_notify(DATA_UUID, self.notify_callback)
        self.add_write(SERVICE_UUID, DATA_UUID)
        self.diag.connecting(address)
        self.start(case_sensitive=False, address=address)

    @override
    def on_connect(self) -> None:
        service_uuid, device_name = self.connected()
        self.diag.connected(service_uuid, device_name)
        self._protocol.reset()
        self.connected_signal.emit()

    @override
    def start_notifications(self) -> None:
        # Artisan turns notifications on before on_connect, so a pushed result is
        # heard. The wake sequence then makes the meter measure and push it.
        super().start_notifications()
        for group, cmd, data, trailer in self._WAKE:
            payload = self._protocol.command(group, cmd, data, trailer)
            # one whole frame per write, acknowledged: the meter rejects a frame split across writes
            try:
                ok = self.send(payload, response=True, chunk=len(payload))
            except Exception as exc:  # noqa: BLE001  pylint: disable=broad-except
                # an unanswered write times out; raised from here it would end the reconnect loop
                _log.warning("[%s] wake command not acknowledged: %r", self.KEY, exc)
                ok = False
            self.diag.command(f"g{group:02x}c{cmd:02x}", payload, ok)
            time.sleep(COMMAND_SPACING_S)

    @override
    def on_disconnect(self) -> None:
        self.diag.disconnected()
        if not self._is_stopping:
            self.disconnected_signal.emit()

    @override
    def stop(self) -> None:
        self._is_stopping = True
        super().stop()

    def notify_callback(self, _sender: 'BleakGATTCharacteristic', data: bytearray) -> None:
        raw = bytes(data)
        try:
            self.diag.frame(raw)
            for group, cmd, payload in self._protocol.feed(raw):
                if (group, cmd) == (GROUP_MEASURE, CMD_RESULT):
                    reading = M1Protocol.result_reading(payload)
                    if reading is not None:
                        _logd.debug("[%s] reading %s", self.KEY, reading)
                        self.reading_signal.emit(reading)
                else:
                    self.diag.once(f"frame{group}.{cmd}", "frame group=%d cmd=%d len=%d",
                                   group, cmd, len(payload))
        except Exception:  # pylint: disable=broad-except
            self.diag.reject("exception", raw)


class DifluidM1(MoistureMeter):
    def __init__(self, address: str, key: bytes | None = None) -> None:
        super().__init__()
        self._address = address
        self._key = key          # None → read from the registry at start()
        self.ble: M1BLE | None = None

    @override
    def start(self) -> None:
        key = self._key
        if key is None:
            from tilauscope import moisturemeters
            key = moisturemeters.configured_key()
        if key is None:
            _log.warning("[%s] no key configured: cannot read the meter", M1BLE.KEY)
            return
        self.ble = M1BLE(self._address, key)
        self.ble.connected_signal.connect(self._relay_connected)
        self.ble.disconnected_signal.connect(self._relay_disconnected)
        self.ble.reading_signal.connect(self._relay_reading)

    @pyqtSlot()
    def _relay_connected(self) -> None:
        self.connected_signal.emit()

    @pyqtSlot()
    def _relay_disconnected(self) -> None:
        self.disconnected_signal.emit()

    @pyqtSlot(object)
    def _relay_reading(self, reading: MoistureReading) -> None:
        self.reading_signal.emit(reading)

    @override
    def stop(self) -> None:
        self._drop_subscribers()
        if self.ble is not None:
            self.ble.stop()
            self.ble = None
