#
# ABOUT
# Skywalker V1 support for Artisan through Skycommand dongle
#

# LICENSE
# This program or module is free software: you can redistribute it and/or
# modify it under the terms of the GNU General Public License as published
# by the Free Software Foundation, either version 2 of the License, or
# version 3 of the License, or (at your option) any later version. It is
# provided for educational purposes and is distributed in the hope that
# it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
# the GNU General Public License for more details.

# programming by Tilau

import logging
import threading
from typing import Final, TYPE_CHECKING

from artisanlib.ble_port import ClientBLE

if TYPE_CHECKING:
    from bleak.backends.characteristic import BleakGATTCharacteristic  # pylint: disable=unused-import
    from collections.abc import Callable  # pylint: disable=unused-import

_log: Final[logging.Logger] = logging.getLogger(__name__)
_LINK: Final[str] = 'skycommand'   ## TILAU ## lifecycle lines in the exported log (tilaucore.linklog)


class SkyCommand(ClientBLE):

    # Skywalker V1 Skycommand ESP32 S3 custom service and characteristics
    # download esp32 S3 4Mb flash here https://github.com/ThankGod886/SkywalkerRoasterLab/tree/main/CONTROLLER

    SKYCOMMAND_NAME:Final[str]    = 'ESP32_Skycommand_BLE'                  # advertised name prefix
    CUBEAN_NAME:Final[str]        = 'CUBEAN_ESP32'                          # the Cubean's box: same protocol
    TRIDENT_NAME:Final[str]       = 'Skywalker-Trident'                     ## TILAU ## a V1 box with another firmware: same protocol
    SKYCOMMAND_SERVICE:Final[str] = '6e400001-b5a3-f393-e0a9-e50e24dcca9e'  # advertised service UUID
    SKYCOMMAND_NOTIFY:Final[str]  = '6e400003-b5a3-f393-e0a9-e50e24dcca9e'  # TC4 telemetry (RX)
    SKYCOMMAND_WRITE:Final[str]   = '6e400002-b5a3-f393-e0a9-e50e24dcca9e'  # TC4 commands (TX)

    # TC4 protocol
    POLL_S:Final[float]  = 1.0          # READ poll cadence (keep <= sample interval / 2)
    CMD_TERM:Final[str]  = '\n'         # commands are LF-terminated
    LINE_TERM:Final[bytes] = b'\n'      # telemetry lines end in LF (SkiBean) or CRLF; the CR is stripped
    CHAN_INIT:Final[str] = 'CHAN;1200'  # logical->physical channel map (Artisan default)
    VERSION_TIMEOUT_S:Final[float] = 2.0
    READ_CMD:Final[str]  = 'READ'       # request one CSV telemetry line
    UNITS_C:Final[str]   = 'UNITS;C'    # readings in °C, whatever unit the box was left in
    DRUM_ON:Final[str]   = 'DRUM;100'   # the drum only runs or stops: the box boots with it stopped

    # output channels
    OT_BURNER:Final[int]  = 1
    OT_AIRFLOW:Final[int] = 2
    OT_DRUM:Final[int]    = 3
    OT_EXHAUST:Final[int] = 4
    CLAMP:Final[dict[int,tuple[int,int]]] = {
        OT_BURNER:  (0, 100),
        OT_AIRFLOW: (0, 100),
        OT_DRUM:    (60, 100),
        OT_EXHAUST: (1, 4),
    }

    # CSV field order (physical probe swap: field[2] = bean (BT), field[1] = drum (ET))
    IDX_AMBIENT:Final[int] = 0
    IDX_ET:Final[float]      = 1
    IDX_BT:Final[float]      = 2
    IDX_BURNER:Final[int]  = 3   # OT1 duty echo
    IDX_AIRFLOW:Final[int] = 4   # OT2 duty echo

    def __init__(self,
                    connected_handler:'Callable[[], None]|None' = None,
                    disconnected_handler:'Callable[[], None]|None' = None,
                    echo_handler:'Callable[[int, int], None]|None' = None,
                    version_handler:'Callable[[str], None]|None' = None) -> None:
        super().__init__()

        # handlers
        self._connected_handler = connected_handler
        self._disconnected_handler = disconnected_handler
        # given the first (burner, airflow) echo after each (re)connection: the box may
        # have changed its outputs while the link was down (the V1's stops after 10 s)
        self._echo_handler = echo_handler
        self._echo_pending:bool = False
        # given the version the box says it runs, after each (re)connection that can read it
        self._version_handler = version_handler
        self.box_version:str = ''
        ## TILAU ## only the V1's own box is known to stop by itself on a lost link; False until connected
        self.keeps_heat:bool = False
        from tilaucore.linklog import LinkLog  ## TILAU ##
        from tilaucore.box_version import VERSION_UUID  ## TILAU ##
        self._link = LinkLog(_LINK)  ## TILAU ##

        # latest telemetry (Celsius / %), guarded by _lock as the sampling thread reads it
        self._lock = threading.Lock()
        self._buf = bytearray()
        self._ambient:int = -1
        self._bt:float = -1.0
        self._et:float = -1.0
        self._burner:int = -1
        self._airflow:int = -1

        self.add_device_description(self.SKYCOMMAND_SERVICE, self.SKYCOMMAND_NAME)
        self.add_device_description(self.SKYCOMMAND_SERVICE, self.CUBEAN_NAME)
        self.add_device_description(self.SKYCOMMAND_SERVICE, self.TRIDENT_NAME)  ## TILAU ##
        self.add_notify(self.SKYCOMMAND_NOTIFY, self.notify_callback)
        self.add_write(self.SKYCOMMAND_SERVICE, self.SKYCOMMAND_WRITE)
        self._version_uuid:str = VERSION_UUID
        self.add_read(self.SKYCOMMAND_SERVICE, VERSION_UUID)
        # poll READ on the ClientBLE heartbeat (no-op while disconnected)
        self.set_heartbeat(self.POLL_S)
        _log.debug("Skycommand BLE initialized, poll %.1fs", self.POLL_S)

    # ── command TX ────────────────────────────────────────────────────────────
    # expected syntax is "command,value"
    @classmethod
    def _normalize(cls, cmd:str) -> str:
        _log.debug("Skycommand received command: %s", cmd)
        head, sep, val = cmd.strip().partition(',')
        if sep and head.upper().startswith('OT'):
            try:
                channel = int(head[2:])
                duty = int(float(val))
            except ValueError:
                return cmd.strip()
            lo, hi = cls.CLAMP.get(channel, (0, 100))
            return f'{head};{max(lo, min(hi, duty))}'
        return cmd.strip()

    # send a raw TC4 command, e.g. "OT1,50" (burner), "OT2,80" (airflow)
    def send_command(self, cmd:str) -> None: # type:ignore[override]
        _log.debug("Skycommand sending command: %s", cmd)
        if not cmd:
            return
        msg = self._normalize(cmd)
        _log.debug('Skycommand TX: %s', msg)
        super().send((msg + self.CMD_TERM).encode())

    # ── telemetry RX ──────────────────────────────────────────────────────────
    # runs in the ClientBLE async loop thread
    def notify_callback(self, _sender:'BleakGATTCharacteristic', data:bytearray) -> None:
        # the bridge may fragment or coalesce frames, so accumulate then split on LF
        _log.debug("Skycommand received notification")
        self._buf.extend(data)
        while self.LINE_TERM in self._buf:
            line, _, rest = self._buf.partition(self.LINE_TERM)
            self._buf = bytearray(rest)
            frame = bytes(line).rstrip(b'\r')
            self._link.rx(frame)  ## TILAU ##
            self._parse(frame)

    # received telemetry is a CSV line: "ambient,et,bt[,burner,airflow]"
    # avoid to erase current value if there is a parsing error, use previous value instead
    def _parse(self, line:bytes) -> None:
        with self._lock:
            et:float = self._et
            bt:float = self._bt
            ambient:int = self._ambient
            burner:int = self._burner
            airflow:int = self._airflow
        try:
            parts = line.decode('ascii', 'ignore').split(',')
            ambient = int(float(parts[self.IDX_AMBIENT]))
            et = float(parts[self.IDX_ET])
            bt = float(parts[self.IDX_BT])
            _log.debug('Skycommand parsed line: ambient=%d, et=%.1f, bt=%.1f', ambient, et, bt)
        except (ValueError, IndexError, OverflowError):
            _log.debug('Skycommand unparsable line: %r', line)
            return
        # actuator duty echoes (optional fields)
        try:
            burner = int(float(parts[self.IDX_BURNER]))
        except (ValueError, IndexError, OverflowError):
            pass
        try:
            airflow = int(float(parts[self.IDX_AIRFLOW]))
        except (ValueError, IndexError, OverflowError):
            pass
        with self._lock:
            self._ambient = ambient
            self._et = et
            self._bt = bt
            self._burner = burner
            self._airflow = airflow
            hand_over = self._echo_pending and burner >= 0 and airflow >= 0
            if hand_over:
                self._echo_pending = False
        if hand_over and self._echo_handler is not None:
            self._echo_handler(burner, airflow)

    # ── device contract (Celsius / % accessors, like the other BLE devices) ───
    def getBTET(self) -> tuple[float,float]:
        with self._lock:
            return self._bt, self._et

    def getBT(self) -> float:
        with self._lock:
            return self._bt

    def getET(self) -> float:
        with self._lock:
            return self._et

    def getAmbient(self) -> float:
        with self._lock:
            return float(self._ambient)

    # burner (OT1) and airflow (OT2) duty echoes (%) for the extra device channel
    def getPF(self) -> tuple[float,float]:
        with self._lock:
            return float(self._burner), float(self._airflow)

    # ── ClientBLE hooks ───────────────────────────────────────────────────────
    def on_connect(self) -> None:
        # init the TC4 channel map, then start the drum: the box boots, and stops everything after
        # 10 s without a command, with the drum stopped; a reconnection mid-roast restarts it too
        with self._lock:
            self._echo_pending = True
        name = (self._connected_device_name or '').casefold()  ## TILAU ##
        self.keeps_heat = not name.startswith(self.SKYCOMMAND_NAME.casefold())  ## TILAU ##
        client = self._ble_client  ## TILAU ##
        self._link.connected(getattr(client, 'address', None), name=self._connected_device_name)  ## TILAU ##
        self.send_command(self.CHAN_INIT)
        self.send_command(self.UNITS_C)
        self.send_command(self.DRUM_ON)
        # asserting the burner OFF here is not needed on the V1: the box boots with the heat at 0
#        self.send_command(f'OT{self.OT_BURNER},0')
        ## TILAU ## dropped meanwhile: on_disconnect ran on the other BLE thread and has the last word
        if client is not None and not client.is_connected:
            return
        if self._connected_handler is not None:
            self._connected_handler()
        self._read_version()

    # last, once the drum turns: a box that does not answer only delays the first reading
    def _read_version(self) -> None:
        text = ''
        try:
            client = self._ble_client
            if client is not None and client.services.get_characteristic(self._version_uuid) is not None:
                text = (self.read(self._version_uuid, self.VERSION_TIMEOUT_S) or b'').decode('utf-8', 'ignore').strip('\0 \r\n')
        except Exception as e:  # pylint: disable=broad-except
            _log.warning('Skycommand: box version not read: %s', e)
        self.box_version = text
        self._link.event('box', fw=text or 'unknown')  ## TILAU ##
        if text and self._version_handler is not None:
            self._version_handler(text)

    def stop(self) -> None:
        # burner off then the whole box off before the link is let go: the Cubean's box and
        # Trident keep heat, drum and air when the link drops (SkiBean stops by itself)
        for cmd in (f'OT{self.OT_BURNER},0', 'OFF'):
            try:
                self.send_command(cmd)   # written before returning (ble.write waits for it)
            except Exception:  # pylint: disable=broad-except
                _log.exception('Skycommand: %s not sent before disconnecting', cmd)
        super().stop()

    def on_disconnect(self) -> None:
        self._link.lost('disconnected', logging.INFO)  ## TILAU ## also an intended stop
        with self._lock:
            self._buf = bytearray()
            self._bt = self._et = self._ambient = -1
            self._burner = self._airflow = -1
        if self._disconnected_handler is not None:
            self._disconnected_handler()

    def heartbeat(self) -> None:
        # poll one telemetry line (nothing streams unsolicited)
        self.send_command(self.READ_CMD)
