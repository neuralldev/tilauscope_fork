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
"""Drives the roaster check through the very path a roast uses.

The check turns monitoring on, reads what Artisan reads, moves the sliders
Artisan moves, then turns monitoring off: what passes here works in a roast, on
any roaster TilauScope can drive. Everything runs on the GUI thread from one
timer. The burner goes to 0 on every way out.
"""

from __future__ import annotations

import logging
import platform
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from PyQt6.QtCore import QObject, QStandardPaths, QTimer, pyqtSignal, pyqtSlot

from tilaucore import roaster_check as core
from tilaucore.roaster_check import HEAT_PCT, HEAT_S, READINGS_S, SETTLE_S
from tilaucore.linklog import short_id

if TYPE_CHECKING:
    from artisanlib.main import ApplicationWindow  # noqa: F401

_log: Final[logging.Logger] = logging.getLogger(__name__)

_TICK_MS: Final[int] = 200
_LINK_TIMEOUT_S: Final[float] = 40.0       # a Bluetooth box may need several attempts
_BURNER_OFF_WAIT_S: Final[float] = 5.0
_MIN_READINGS: Final[int] = 8              # a slow sampling rate lengthens the reading step
_CLOSE_WAIT_S: Final[float] = 1.5          # the last orders leave before the link closes
_OFF_TIMEOUT_S: Final[float] = 15.0

AIR, DRUM, BURNER = 0, 1, 3                # Artisan slider numbers
_LEVELS: Final[dict[str, tuple[int, int, int]]] = {   # name -> slider, starting %, raised %
    'air': (AIR, *core.LEVELS['air']),
    'drum': (DRUM, *core.LEVELS['drum']),
}

_FRAME_LOGGERS: Final[tuple[str, ...]] = (
    'tilau.link', 'artisanlib.skycommand', 'artisanlib.kaleido', 'artisanlib.santoker',
    'artisanlib.hottop', 'artisanlib.aillio_r1', 'artisanlib.modbusport', 'artisanlib.async_comm')
_MAX_FRAMES: Final[int] = 5000


class _FrameTap(logging.Handler):
    """Keeps what the link modules log at DEBUG for the length of the check.

    Their records reach artisan.log no more than before: its handler keeps its level.
    """

    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []
        self._levels: dict[str, int] = {}

    def emit(self, record: logging.LogRecord) -> None:
        if len(self.lines) < _MAX_FRAMES:
            try:
                stamp = time.strftime('%H:%M:%S', time.localtime(record.created))
                self.lines.append(f'{stamp}.{int(record.msecs):03d} {record.name}: {record.getMessage()}')
            except Exception:  # noqa: BLE001 - a malformed record must not reach the link thread
                pass

    def install(self) -> None:
        for name in _FRAME_LOGGERS:
            logger = logging.getLogger(name)
            self._levels[name] = logger.level
            logger.setLevel(logging.DEBUG)
            logger.addHandler(self)

    def remove(self) -> None:
        for name, level in self._levels.items():
            logger = logging.getLogger(name)
            logger.removeHandler(self)
            logger.setLevel(level)
        self._levels = {}


def report_dir() -> Path:
    """Where Export Logs looks for TilauScope's own logs."""
    return Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation)) / 'tilauscope'


def refusal(aw: Any) -> str:
    """Why the check cannot start now, '' when it can."""
    if aw.qmc.flagon or aw.qmc.flagstart:
        return 'monitoring'
    if aw.simulator is not None:
        return 'simulator'
    if aw.qmc.device == 18:   # Artisan's NONE: nothing reads the roaster
        return 'no_meter'
    return ''


class RoasterCheck(QObject):
    """One check, from monitoring on to monitoring off."""

    changed = pyqtSignal()    # something to redraw
    ended = pyqtSignal()      # monitoring is off, the findings and the report are ready

    def __init__(self, aw: ApplicationWindow, parent: QObject | None = None,
                 clock: Callable[[], float] = time.monotonic, directory: Path | None = None) -> None:
        super().__init__(parent)
        self.aw = aw
        self._clock = clock
        self._directory = directory
        self.record = core.CheckRecord()
        self.findings: list[core.Finding] = []
        self.previous: dict[str, Any] | None = None
        self.report: Path | None = None
        self.step = 'prep'
        self._t0 = self._step_at = 0.0
        self._last_tx: float | None = None
        self._last_bt_at = 0.0
        self._last_kaleido: tuple[float, ...] = ()
        self._linked = self._monitoring = False
        self._linked_at = 0.0
        self._raised_at: float | None = None
        self._base_report: float | None = None
        self._burner_on = False
        self._initial: dict[int, int] = {}      # air and drum before the check moved them
        self._burner_stays_on = False
        self._serial_was: bool | None = None
        self._errors_before: list[str] = []
        self._tap = _FrameTap()
        self._timer = QTimer(self)
        self._timer.setInterval(_TICK_MS)
        self._timer.timeout.connect(self._on_tick)

    # ── what this roaster has ────────────────────────────────────────────────

    def _is(self, key: str) -> bool:
        return bool(self.aw.qmc.device == self.aw.qmc.tilau_devices[key]['id'])

    def usable(self, slider: int) -> bool:
        """Whether the slider is shown and sends the roaster something."""
        aw = self.aw
        if self.record.read_only:
            return False
        return bool(aw.eventslidervisibilities[slider]) and bool(aw.eventslideractions[slider])

    def _level(self, slider: int, pct: int) -> int:
        """*pct* itself on a slider in percent, even one that starts at 60 as the Skywalker V2's
        drum; elsewhere *pct* of the slider's own range: a Bullet's fan runs from 10 to 120."""
        low, high = self.aw.eventslidermin[slider], self.aw.eventslidermax[slider]
        if high == 100:
            return int(max(low, pct))
        return int(round(low + (high - low) * pct / 100))

    def unit(self, slider: int) -> str:
        return ' %' if self.aw.eventslidermax[slider] == 100 else ''

    def _celsius(self, value: Any) -> float | None:
        if not core.valid(value):
            return None
        return (float(value) - 32.0) / 1.8 if self.aw.qmc.mode == 'F' else float(value)

    # ── start ────────────────────────────────────────────────────────────────

    def start(self) -> str:
        """Turn monitoring on and begin. Returns why it could not, '' once started."""
        aw, qmc = self.aw, self.aw.qmc
        why = refusal(aw)
        if why:
            return why
        from tilauscope.probe_visibility import et_available_for
        record = self.record
        record.roaster = str(getattr(aw, 'tilau_roaster', '') or '')
        record.link = self._link_name()
        record.has_et = et_available_for(aw)
        # a Hottop obeys the sliders only once Artisan has taken control of it
        record.read_only = (bool(getattr(aw, 'tilau_roaster_readonly', False))
                            or (qmc.device == 53 and not aw.HottopControlActive))
        record.read_only = record.read_only or not any(self.usable(n) for n in (AIR, DRUM, BURNER))
        record.started = time.strftime('%Y-%m-%d %H:%M:%S')
        record.config = self._config()
        self.previous = core.last_good(self._directory or report_dir(), record.roaster, record.link)
        for name, (slider, base, raised) in _LEVELS.items():
            if self.usable(slider):
                record.levers[name] = core.LeverResult(name, self._level(slider, base), self._level(slider, raised))
        self._errors_before = list(qmc.errorlog)
        self._t0 = self._last_bt_at = self._clock()
        self._last_tx = qmc.on_timex[-1] if qmc.on_timex else None

        self._tap.install()
        self._serial_was = bool(aw.seriallogflag)
        aw.seriallogflag = True
        serial_before = len(aw.seriallog)
        self._note(f'monitoring on ({record.roaster or "roaster not named"}, {record.link})')
        try:
            qmc.ToggleMonitor()
        except Exception:  # pylint: disable=broad-except
            _log.exception('roaster check: monitoring did not start')
        if not qmc.flagon:   # the open roast was kept, or the last reading is still ending
            self._release_logs()
            return 'not_started'
        if serial_before:
            aw.seriallog = []   # only this check's exchanges belong to its report
        self._monitoring = True
        self._hold_alarms()
        if self._is('skywalker') and aw.bleSkywalkerDevice is not None:
            aw.bleSkywalkerDevice.safetyAlert.connect(self._on_safety_alert)
        self._go('link')
        self._timer.start()
        return ''

    def _link_name(self) -> str:
        qmc = self.aw.qmc
        if self._is('skywalker'):
            return 'bluetooth tc4ble'
        if self._is('skycommand'):
            return 'bluetooth skycommand'
        from artisanlib.device_registry import get_device_name
        try:
            name = get_device_name(qmc.device).lstrip('+-')
        except IndexError:
            name = ''
        return f'device {qmc.device} {name}'.strip()

    def _config(self) -> dict[str, Any]:
        aw, qmc = self.aw, self.aw.qmc
        from artisanlib import __build__, __version__
        config: dict[str, Any] = {
            'version': f'{__version__} build {__build__}', 'os': f'{platform.system()} {platform.release()}',
            'unit': qmc.mode, 'sampling_s': qmc.delay / 1000,
            'device': qmc.device, 'extra_devices': list(qmc.extradevices),
            'serial': f'{aw.ser.comport} {aw.ser.baudrate}', 'tc4_channels_et_bt': list(aw.ser.arduinoETChannel
                                                                                      + aw.ser.arduinoBTChannel),
            'et_formula': qmc.ETfunction, 'bt_formula': qmc.BTfunction,
            'swap_et_bt': getattr(qmc, 'swapETBT', False),
            'filters': f'minmax={qmc.minmaxLimits} spikes={qmc.dropSpikes} duplicates={qmc.dropDuplicates}',
        }
        if self._is('skywalker'):
            config['box'] = short_id(aw.bleSkywalkerDeviceName)
        for n in (AIR, DRUM, BURNER):
            config[f'slider_{n}'] = (f'shown={aw.eventslidervisibilities[n]} action={aw.eventslideractions[n]} '
                                     f'command={aw.eventslidercommands[n]!r} '
                                     f'range={aw.eventslidermin[n]}-{aw.eventslidermax[n]} '
                                     f'factor={aw.eventsliderfactors[n]} offset={aw.eventslideroffsets[n]}')
        return config

    # ── the clock ────────────────────────────────────────────────────────────

    def elapsed(self) -> float:
        """Seconds spent in the current step."""
        return self._clock() - self._step_at

    def _go(self, step: str) -> None:
        self.step = step
        self._step_at = self._clock()
        self._raised_at = None
        self._note(f'step {step}')
        self.changed.emit()

    def _note(self, text: str) -> None:
        self.record.actions.append(f'{self._clock() - self._t0:.1f} {text}')

    def _hold_alarms(self) -> None:
        self.aw.qmc.silent_alarms = True   # an alarm can move a slider; Artisan clears this at the next ON

    @pyqtSlot()
    def _on_tick(self) -> None:
        try:
            self._advance()
        except Exception:  # pylint: disable=broad-except
            _log.exception('roaster check failed at step %s', self.step)
            self.record.errors.append(f'the check itself failed at step {self.step}')
            if self.step != 'closing':
                self._close()
        self.changed.emit()

    def _advance(self) -> None:
        qmc = self.aw.qmc
        if self.step == 'closing':
            self._advance_closing()
            return
        if not qmc.flagon or qmc.flagstart:   # turned off, or a roast started, from outside the check
            self._note('monitoring changed from outside the check')
            self.record.stopped = True
            self._close()
            return
        self._hold_alarms()
        self._take_sample()
        if self.step != 'link' and self._link_down():
            self.record.drops += 1
            self._note('roaster link lost')
            if self.record.heat == '' and self.step == 'heat':
                self.record.heat = 'stopped'
            self._close()
            return
        getattr(self, f'_advance_{self.step}')()

    # ── reading ──────────────────────────────────────────────────────────────

    def _take_sample(self) -> None:
        qmc = self.aw.qmc
        if not qmc.on_timex or qmc.on_timex[-1] == self._last_tx:
            return
        self._last_tx = qmc.on_timex[-1]
        now = self._clock()
        bt, et = self._celsius(qmc.RTtemp2), self._celsius(qmc.RTtemp1)
        burner, air, drum = self._reports()
        self.record.samples.append(core.Sample(
            now - self._t0, self.step, bt, et,
            self._celsius(qmc.on_temp2[-1]) if qmc.on_temp2 else None,
            self._celsius(qmc.on_temp1[-1]) if qmc.on_temp1 else None, burner, air, drum))
        if bt is not None:
            self._last_bt_at = now
        if self.step == 'readings':
            self.record.expected_readings += 1

    def latest(self) -> core.Sample | None:
        return self.record.samples[-1] if self.record.samples else None

    def readings_target(self) -> int:
        """How many readings the reading step waits for."""
        return max(_MIN_READINGS, int(READINGS_S * 1000 / max(1, self.aw.qmc.delay)))

    def readings_got(self, name: str) -> int:
        return sum(1 for s in self.record.samples if s.step == 'readings' and getattr(s, name) is not None)

    def _reports(self) -> tuple[float | None, float | None, float | None]:
        """Burner, air and drum as the roaster itself reports them; None where it does not."""
        aw = self.aw
        raw: tuple[float, ...] = (-1, -1, -1)
        try:
            if self._is('skywalker') and aw.bleSkywalkerDevice is not None:
                d = aw.bleSkywalkerDevice
                raw = (d.getBurner(), d.getAirflow(), d.getDrumEcho())
            elif self._is('skycommand') and aw.skycommand is not None:
                raw = (*aw.skycommand.getPF(), -1)
            elif aw.qmc.device == 138 and aw.kaleido is not None:
                raw = (*aw.kaleido.getHeaterFan(), aw.kaleido.getDrumAH()[0])
        except Exception:  # pylint: disable=broad-except
            return None, None, None    # nothing reported yet
        return tuple(float(v) if v >= 0 else None for v in raw)  # type: ignore[return-value]

    def _link_up(self) -> bool:
        aw = self.aw
        if self._is('skywalker'):
            return aw.bleSkywalkerDevice is not None and aw.bleSkywalkerDevice.connected
        if self._is('skycommand'):
            return aw.skycommand is not None and aw.skycommand.is_connected()
        return any(s.bt is not None or s.et is not None for s in self.record.samples)

    def _link_down(self) -> bool:
        """Only a link with a state of its own can be seen dropping; elsewhere readings go missing."""
        return (self._is('skywalker') or self._is('skycommand')) and not self._link_up()

    # ── orders ───────────────────────────────────────────────────────────────

    def _send(self, slider: int, value: int) -> None:
        self.aw.applyTilauSliderCommand(slider, value, True, '')
        self._note(f'slider {slider} -> {value}')

    def _burner_off(self) -> None:
        self._burner_on = False
        if self.usable(BURNER):
            self._send(BURNER, self.aw.eventslidermin[BURNER])

    # ── link ─────────────────────────────────────────────────────────────────

    def _advance_link(self) -> None:
        record = self.record
        if not self._linked:
            why = self._cannot_link()
            if why or self.elapsed() > _LINK_TIMEOUT_S:
                record.link_problem = why or self._why_no_link()
                self._note(f'no link: {record.link_problem}')
                self._close()
            elif self._link_up():
                self._linked = True
                self._linked_at = self._clock()
                record.connect_s = self._linked_at - self._t0
                self._note('roaster linked')
                if not self._is('skywalker'):   # that link opens only once its burner reads 0
                    self._burner_off()
            return
        burner = self._reports()[0]
        waited = self._clock() - self._linked_at
        if self._is('skywalker') or (burner is not None and burner == 0 and waited > 1.0):
            record.burner_off_confirmed = True
        elif self.usable(BURNER):   # no order went to a burner TilauScope does not drive
            if waited < _BURNER_OFF_WAIT_S:
                return
            if burner is not None:
                record.burner_off_confirmed = False
                self._close()
                return
        self._read_room()
        self._go('readings')

    @pyqtSlot(str)
    def _on_safety_alert(self, code: str) -> None:
        """The Skywalker V2 link refuses to open while its burner is not confirmed off."""
        device = self.aw.bleSkywalkerDevice
        if code == 'burner_off_unconfirmed' and device is not None:
            self._burner_stays_on = device.getBurner() > 0   # else the box said nothing at all

    def _cannot_link(self) -> str:
        """What rules a link out at once."""
        aw = self.aw
        if self._is('skywalker') or self._is('skycommand'):
            from artisanlib.ble_port import bluetooth_available
            if not bluetooth_available():
                return 'bluetooth_off'
        if self._is('skywalker') and aw.bleSkywalkerDeviceName in (None, '', 'none'):
            return 'not_paired'
        return ''

    def _why_no_link(self) -> str:
        if self._burner_stays_on:
            return 'burner_not_off'
        if self._is('skywalker') or self._is('skycommand'):
            return 'not_found'
        from artisanlib.device_registry import TILAU_DEVICES
        from tilauscope import machine_setup
        qmc, aw = self.aw.qmc, self.aw
        opens_port = (qmc.device in machine_setup._SERIAL_PORT_DEVICES  # noqa: SLF001
                      or any(d['id'] == qmc.device and not d['nonserial'] for d in TILAU_DEVICES.values())
                      or (qmc.device == 138 and aw.kaleidoSerial))
        if opens_port and aw.ser.comport not in {port for port, _ in machine_setup.usb_serial_ports()}:
            return 'port_missing'
        return 'no_answer'

    def link_progress(self) -> tuple[bool, bool]:
        """(the roaster answers, its burner is known to be off)."""
        return self._linked, self.step not in ('link', 'prep') and self._linked

    def _read_room(self) -> None:
        probe = self.aw.bleTilauScopeDevice
        if probe is not None:
            data = probe.get_ambient('AMBIENT')   # its poller's last reading, never a wait
            if data.valid:
                self.record.room_c = float(data.temperature)

    # ── readings ─────────────────────────────────────────────────────────────

    def _advance_readings(self) -> None:
        self._read_room()
        if self.record.expected_readings < self.readings_target() and self.elapsed() < 3 * READINGS_S:
            return
        if self.readings_got('bt') == 0 or core.only_zeros(self.record):
            self._close()     # nothing to learn from the controls: the readings come first
            return
        self._next_lever()

    # ── air and drum ─────────────────────────────────────────────────────────

    def _next_lever(self) -> None:
        levers = [name for name in self.record.levers if name != 'burner']
        done = levers.index(self.step) + 1 if self.step in levers else 0
        if done < len(levers):
            self._go(levers[done])
            lever = self.record.levers[self.step]
            slider = _LEVELS[self.step][0]
            # read now, not at the start: linking sets the sliders to the roaster's own levels
            self._initial[slider] = int(self.aw.eventslidervalues[slider])
            self._send(slider, lever.start)
        elif self.usable(BURNER) and core.levers_passed(self.record):
            self._go('heat_ask')
        else:
            self._close()

    def raised(self) -> bool:
        return self._raised_at is not None

    def _reported(self, name: str) -> float | None:
        return self._reports()[{'burner': 0, 'air': 1, 'drum': 2}[name]]

    def _sent_value(self, name: str) -> float:
        return float(self.aw.calcSliderSendValue(_LEVELS[name][0]))

    def _advance_lever(self) -> None:
        name = self.step
        lever = self.record.levers[name]
        if self._raised_at is None:
            if self.elapsed() < core.BASE_HOLD_S:
                return
            self._base_report = self._reported(name)
            self._send(_LEVELS[name][0], lever.target)
            self._raised_at = self._clock()
            return
        since = self._clock() - self._raised_at
        now = self._reported(name)
        if lever.took_s is None and now is not None:
            if abs(now - self._sent_value(name)) <= 1:
                lever.took_s = round(since, 1)
                self._note(f'{name} reported at {now:g} after {lever.took_s} s')
            # a drum figure that never moves is a field this firmware leaves alone, not a stuck drum
            if name != 'drum' or now != self._base_report:
                lever.reported = now
        if lever.answer and (lever.took_s is not None or since >= core.REPORT_WAIT_S):
            self._send(_LEVELS[name][0], lever.start)
            self._next_lever()

    _advance_air = _advance_drum = _advance_lever

    def answer(self, noticed: bool) -> None:
        """The operator heard or saw the change, or did not."""
        lever = self.record.levers.get(self.step)
        if lever is not None and self._raised_at is not None and not lever.answer:
            lever.answer = 'yes' if noticed else 'no'
            self._note(f'{self.step}: operator answers {lever.answer}')
            self.changed.emit()

    # ── heat ─────────────────────────────────────────────────────────────────

    def heat_level(self) -> int:
        from tilauscope.roasters import roast_context_for
        ceiling = getattr(roast_context_for(self.aw), 'heater_max_pct', None) or 100.0
        return self._level(BURNER, int(min(HEAT_PCT, ceiling)))

    def _advance_heat_ask(self) -> None:
        latest = self.latest()
        if latest is not None and max(latest.bt or 0, latest.et or 0) > core.TOO_HOT_START_C:
            self.record.heat = 'too_hot'
            self._close()

    def skip_heat(self) -> None:
        if self.step == 'heat_ask':
            self.record.heat = 'skipped'
            self._close()

    def warm_up(self) -> None:
        """The operator agreed to heat: air and drum first, then the burner."""
        if self.step != 'heat_ask':
            return
        self._go('heat')
        for name, lever in self.record.levers.items():
            self._send(_LEVELS[name][0], lever.start)
        self.record.heat_pct = self.heat_level()
        self._burner_on = True
        self._last_bt_at = self._clock()
        self._send(BURNER, self.record.heat_pct)

    def heating(self) -> bool:
        return self._burner_on

    def _advance_heat(self) -> None:
        latest = self.latest()
        hottest = max(latest.bt or 0, latest.et or 0) if latest is not None else 0
        if self._clock() - self._last_bt_at > core.SILENT_ABORT_S + 2 * self.aw.qmc.delay / 1000:
            self.record.bean_lost = True
            self._note('heat stopped: no bean reading')
        elif hottest > core.TOO_HOT_C:
            self._note('heat stopped: too hot')
        else:
            if self._burner_on and self.elapsed() >= HEAT_S:
                self._burner_off()
            elif self.elapsed() >= HEAT_S + SETTLE_S:
                self.record.heat = 'done'
                self._close()
            return
        self.record.heat = 'stopped'
        self._close()

    # ── the way out ──────────────────────────────────────────────────────────

    def stop(self) -> None:
        """The operator stops the check: burner off at once, then the link is let go."""
        if self.step in ('prep', 'closing', 'end'):
            return
        if self.step == 'heat':
            self.record.heat = 'stopped'
        self.record.stopped = True
        self._note('stopped by the operator')
        self._close()

    def _close(self) -> None:
        """Burner off, air and drum as they were, then monitoring off."""
        self._go('closing')
        try:
            if self._monitoring and self._linked and not self.aw.qmc.flagstart:
                self._burner_off()
                for slider, value in self._initial.items():
                    self._send(slider, value)
        except Exception:  # pylint: disable=broad-except
            _log.exception('roaster check: the closing orders failed')

    def _advance_closing(self) -> None:
        qmc = self.aw.qmc
        if self._monitoring and self.elapsed() >= _CLOSE_WAIT_S:
            self._monitoring = False
            if self._is('skycommand') and self.aw.skycommand is not None:   # gone once monitoring is off
                from tilauscope.box_version_card import box_state  # noqa: PLC0415
                self.record.box, self.record.box_needed = box_state(self.aw, self.aw.skycommand.box_version)
            if qmc.flagon and not qmc.flagstart:   # a roast started meanwhile keeps its monitoring
                self._note('monitoring off')
                qmc.ToggleMonitor()
        if self._monitoring:
            return
        if (qmc.flagsamplingthreadrunning and not qmc.flagstart) and self.elapsed() < _OFF_TIMEOUT_S:
            return
        self._timer.stop()
        self._finish()

    def _release_logs(self) -> None:
        self._tap.remove()
        if self._serial_was is not None:
            self.aw.seriallogflag = self._serial_was
            self._serial_was = None

    def _finish(self) -> None:
        record = self.record
        record.frames = self._tap.lines + [f'serial {line}' for line in self.aw.seriallog]
        self._release_logs()
        known = set(self._errors_before)
        record.errors += [line for line in self.aw.qmc.errorlog if line not in known]
        self.findings = core.judge(record)
        try:
            self.report = core.write_report(self._directory or report_dir(), record, self.findings, self.previous)
        except OSError:
            _log.exception('roaster check: the report was not written')
        _log.info('roaster check: %s — %s', core.outcome(self.findings),
                  ', '.join(f'{f.part}={f.code}' for f in self.findings))
        self._go('end')
        self.ended.emit()
