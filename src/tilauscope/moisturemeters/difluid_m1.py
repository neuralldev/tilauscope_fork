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


"""DiFluid CoffMeter M1 Bluetooth driver — waiting for its protocol.

DiFluid has not published the M1 protocol (github.com/DiFluid/difluid-sdk-demo
documents R2, Microbalance and Omni only). Every documented DiFluid device
advertises its own 16-bit service (Omni 00E0, Microbalance 00EE, Ti 00DD) and
talks on characteristic AA01 with the DF DF frame, so the driver assumes the
same and:

- connects to the configured address whatever its service, then adopts the
  service that holds AA01;
- logs the whole GATT table once, and every frame it cannot decode, in full:
  measuring on the meter with the debug log on records what the decoder needs;
- emits no reading until route() knows the result frame (spec L5).

- route(): pure frame dispatcher (no Qt, no BLE).
- M1BLE: ClientBLE transport.
- DifluidM1: the MoistureMeter facade registered in tilauscope.moisturemeters.
"""

import logging
import time
from collections.abc import Iterable
from typing import Final, override, TYPE_CHECKING

from PyQt6.QtCore import pyqtSignal, pyqtSlot

from artisanlib.ble_port import ClientBLE

if TYPE_CHECKING:
    from collections.abc import Callable
    from bleak import BleakClient  # pylint: disable=unused-import
    from bleak.backends.characteristic import BleakGATTCharacteristic  # pylint: disable=unused-import

from tilauscope.colormeters.difluid_omni import (
    CMD_INFO_FIRMWARE, CMD_INFO_MODEL, COMMAND_SPACING_S, FUNC_INFO, GET_FIRMWARE, GET_MODEL,
    OMNI_DIALOG_UUID, OmniProtocol,
)
from tilauscope.moisturemeters import MoistureReading
from tilauscope.moisturemeters.base import MoistureMeter
from tilauscope.scales.base import FrameDiagnostics

_log: Final[logging.Logger] = logging.getLogger(__name__)
_logd: Final[logging.Logger] = logging.getLogger("tilau")

DIALOG_UUID: Final[str] = OMNI_DIALOG_UUID   # AA01, the clear-text channel of every documented DiFluid device

GattTable = Iterable[tuple[str, Iterable[tuple[str, Iterable[str]]]]]   # (service, [(characteristic, properties)])


def dialog_service(table: GattTable) -> str | None:
    """The service that holds the AA01 characteristic, or None."""
    for service, characteristics in table:
        if any(c.casefold() == DIALOG_UUID for c, _ in characteristics):
            return service
    return None


def describe_gatt(table: GattTable) -> list[str]:
    """One log line per service and characteristic, with the characteristic properties."""
    lines: list[str] = []
    for service, characteristics in table:
        lines.append(f"service {service}")
        lines.extend(f"  characteristic {c} [{','.join(props)}]" for c, props in characteristics)
    return lines


def route(function: int, command: int, data: bytes) -> tuple[str, MoistureReading | str | None]:
    """Dispatch one decoded frame: ("info", text), ("reading", MoistureReading) or ("unknown", None).

    No M1 result frame is known yet: everything but the device info is "unknown".
    """
    if function == FUNC_INFO and command in (CMD_INFO_MODEL, CMD_INFO_FIRMWARE):
        label = "model" if command == CMD_INFO_MODEL else "firmware"
        text = data.rstrip(b"\x00").decode("ascii", "replace")
        return "info", f"{label} {text}"
    return "unknown", None


def _gatt_table(client: "BleakClient") -> list[tuple[str, list[tuple[str, list[str]]]]]:
    return [(s.uuid, [(c.uuid, list(c.properties)) for c in s.characteristics]) for s in client.services]


class M1BLE(ClientBLE):  # pyright: ignore [reportGeneralTypeIssues] # Argument to class must be a base class
    connected_signal = pyqtSignal()
    disconnected_signal = pyqtSignal()
    reading_signal = pyqtSignal(object)   # MoistureReading

    KEY: Final[str] = "difluid_m1"

    def __init__(self, address: str) -> None:
        super().__init__()
        self.diag = FrameDiagnostics(self.KEY)
        self._protocol = OmniProtocol()
        self._is_stopping = False
        self._gatt_logged = False
        self._address = address
        # the service is unknown: any device matches, the address narrows it to the configured meter
        self.add_device_description(None, None)
        self.add_notify(DIALOG_UUID, self.notify_callback)

    def connect_meter(self) -> None:
        self.diag.connecting(self._address)
        self.start(case_sensitive=False, address=self._address)

    def scan_and_connect_override(
            self,
            device_descriptions: tuple[dict, dict],
            blacklist: set,
            case_sensitive: bool,
            disconnected_callback: 'Callable',
            scan_timeout: float,
            connect_timeout: float,
            address: str | None = None,
    ) -> 'tuple[BleakClient | None, str | None, str | None]':
        """Called by ClientBLE._connect() in place of ble.scan_and_connect():
        the service ClientBLE validates is the one found to hold AA01."""
        from artisanlib.ble_port import ble
        client, _, name = ble.scan_and_connect(device_descriptions, blacklist, case_sensitive,
                                               disconnected_callback, scan_timeout, connect_timeout, address)
        if client is None or not client.is_connected:
            return None, None, None
        table = _gatt_table(client)
        if not self._gatt_logged:
            self._gatt_logged = True
            for line in describe_gatt(table):
                _logd.debug("[%s] gatt %s", self.KEY, line)
        service = dialog_service(table)
        if service is None:
            _log.warning("[%s] %s offers no %s characteristic: not a DiFluid clear-text channel",
                         self.KEY, name, DIALOG_UUID)
            ble.disconnect_ble(client)
            return None, None, None
        if service not in self._writers:
            self.add_write(service, DIALOG_UUID)
        return client, service, name

    def send_command(self, label: str, payload: bytes) -> bool:
        ok = self.send(payload)
        self.diag.command(label, payload, ok)
        return ok

    @override
    def on_connect(self) -> None:
        service_uuid, device_name = self.connected()
        self.diag.connected(service_uuid, device_name)
        self._protocol.reset()
        self.connected_signal.emit()

    @override
    def start_notifications(self) -> None:
        # Artisan's BLE layer turns notifications on before on_connect: the
        # commands go out once their replies can be heard. Device info uses the
        # DiFluid info function, the same on every documented device.
        super().start_notifications()
        if self._connected_service_uuid is None:
            return
        for label, payload in (("get model", GET_MODEL), ("get firmware", GET_FIRMWARE)):
            self.send_command(label, payload)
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
            frames, rejected = self._protocol.feed(raw)
            for bad in rejected:
                self.diag.reject("checksum", bad)
            for function, command, payload in frames:
                self._handle(function, command, payload)
        except Exception:  # pylint: disable=broad-except
            self.diag.reject("exception", raw)

    def _handle(self, function: int, command: int, data: bytes) -> None:
        kind, value = route(function, command, data)
        if kind == "reading" and isinstance(value, MoistureReading):
            _logd.debug("[%s] reading %s", self.KEY, value)
            self.reading_signal.emit(value)
        elif kind == "info":
            _logd.debug("[%s] %s (%s)", self.KEY, value, data.hex(" "))
        else:
            # every undecoded frame in full: this log is the source of the decoder
            _logd.debug("[%s] undecoded frame function=%d command=%d len=%d %s",
                        self.KEY, function, command, len(data), data.hex(" "))


class DifluidM1(MoistureMeter):
    def __init__(self, address: str) -> None:
        super().__init__()
        self.ble = M1BLE(address)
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
    def start(self) -> None:
        self.ble.connect_meter()

    @override
    def stop(self) -> None:
        self._drop_subscribers()
        self.ble.stop()
