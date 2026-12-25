# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The guided roaster check on the tablet: link, temperatures, air, drum, then heat if the operator agrees.

The app's link connects and reports; each of its states comes here (`state`), about once a second once the
roaster answers, and paces the whole check: no timer. What is to be sent leaves through `take`, in order.
The limits and the judgement are the desktop's (tilaucore.roaster_check).

The burner never depends on this module alone: the link cuts it by itself when it lets go, when the roaster
goes silent and when it has heated for longer than a check ever asks (Tc4Link.CHECK_HEAT_MAX_MS). Leaving the
page or "Stop heating" lets the link go directly, and is read here as the operator's stop.
"""

import time
from pathlib import Path

from tilaucore import roaster_check as core
from tilaucore.linklog import short_id
from tilaucore.roasters import RoasterManager

from . import machine
from .catalogue import MACHINES

CLOSE = "CLOSE" # pseudo-command for the app: burner off, roaster stopped, link let go
FOLDER = "roaster_checks" # beside the configuration; the apps share the reports from there
READINGS = int(core.READINGS_S) # the link reads the roaster once a second
_READ_EVERY_S = 1.0


class RoasterCheck:
    """One check, from the link's first state to the report."""

    def __init__(self, key: str, name: str, clock, room=lambda: None, folder: Path | None = None, unit: str = "C",
                 box_kept: str = "") -> None:
        entry = MACHINES[key]
        roaster = RoasterManager().get_by_name(entry["manufacturer"], entry["model"])
        self._key = key
        self._box_kept = box_kept
        self._clock = clock
        self._room = room
        self._folder = folder
        self._setup = machine.setup(key).levers
        self.record = core.CheckRecord(roaster=" ".join(filter(None, (entry["manufacturer"], entry["model"]))),
                                       link=entry["link"], has_et=machine.has_et(key), started=time.strftime("%Y-%m-%d %H:%M:%S"),
                                       config={"app": "tablet", "machine": key, "box": short_id(name), "unit": unit,
                                               "sampling_s": _READ_EVERY_S})
        for lever, (start, raised) in core.LEVELS.items():
            if lever in entry["levers"]:
                self.record.levers[lever] = core.LeverResult(lever, self._value(lever, start), self._value(lever, raised))
        ceiling = getattr(roaster, "heater_max_pct", None) or 100
        self._heat_pct = self._value("burner", min(core.HEAT_PCT, ceiling))
        self.previous = core.last_good(folder, self.record.roaster, self.record.link) if folder else None
        self.findings: list[core.Finding] = []
        self.report = ""
        self.step = "link"
        self._t0: float | None = None # None until the link starts
        self._step_at = self._last_bt_at = clock()
        self._raised_at: float | None = None
        self._burner_on = False
        self._burner_stays_on = False
        self._answered = False
        self._out: list[str] = []

    # ── orders ───────────────────────────────────────────────────────────
    def _command(self, lever: str, value: float) -> str:
        return self._setup[lever].command_for(value)

    def _value(self, lever: str, pct: float) -> int:
        """What the roaster is really sent for *pct*, within its lever's range."""
        return int(self._command(lever, pct).split(",")[1])

    def _send(self, *commands: str) -> None:
        for command in commands:
            self._note(f"sent {command}")
        self._out += commands

    def take(self) -> list[str]:
        out, self._out = self._out, []
        return out

    # ── the clock ────────────────────────────────────────────────────────
    def _elapsed(self) -> float:
        return self._clock() - self._step_at

    def _go(self, step: str) -> None:
        self.step, self._step_at, self._raised_at = step, self._clock(), None
        self._note(f"step {step}")

    def _note(self, text: str) -> None:
        self.record.actions.append(f"{self._clock() - (self._t0 or self._clock()):.1f} {text}")

    # ── what the link says ───────────────────────────────────────────────
    def state(self, link: dict) -> None:
        name = link.get("state")
        if link.get("box"):
            self.record.box, self.record.box_needed = machine.box_state(self._key, link["box"], self._box_kept)
        if self.step == "end" or name == "cooling":
            return
        if name in ("connecting", "verifying"):
            if self._t0 is None:
                self._t0 = self._clock()
                self._note("connecting")
            if name == "verifying":
                self._answered = True
                self._burner_stays_on = (link.get("burner") or 0) > 0
        elif name == "connected":
            if self.step != "closing":
                self._reading(link)
        elif name != "idle" or self._t0 is not None: # an idle before our own connection is the link of before
            self._let_go(name)

    def _let_go(self, name: str) -> None:
        """The link is gone: asked by the check, by the operator, or lost."""
        record = self.record
        self._note(f"link {name}")
        if self.step != "closing":
            if name == "idle":
                record.stopped = True
            elif record.connect_s is not None:
                record.drops += 1
            elif name == "burner_unconfirmed":
                record.link_problem = "burner_not_off" if self._burner_stays_on else "no_answer"
            else:
                record.link_problem = name if name in ("bluetooth_off", "denied") else "not_found"
            if self.step == "heat":
                record.heat = "stopped"
        self._burner_on = False
        self._finish()

    def _reading(self, link: dict) -> None:
        now, record = self._clock(), self.record
        if record.connect_s is None:
            record.connect_s = now - (self._t0 if self._t0 is not None else now)
            record.burner_off_confirmed = True # the link opens only on a burner read back at 0
            self._go("readings")
            self._send(*machine.start(self._key)) # a drum that only runs or stops
        bt = link.get("bt")
        et = link.get("et") if record.has_et else None # without a drum probe the box repeats the beans there
        bt, et = (float(v) if core.valid(v) else None for v in (bt, et))
        record.samples.append(core.Sample(now - (self._t0 or now), self.step, bt, et, burner=link.get("burner"), air=link.get("air")))
        if bt is not None:
            self._last_bt_at = now
        record.room_c = self._room() if self.step == "readings" else record.room_c
        getattr(self, f"_on_{self.step}")()

    # ── the steps ────────────────────────────────────────────────────────
    def _on_readings(self) -> None:
        self.record.expected_readings += 1
        if self.record.expected_readings < READINGS and self._elapsed() < 3 * core.READINGS_S:
            return
        if self._got("bt") == 0 or core.only_zeros(self.record):
            self._close() # nothing to learn from the controls: the readings come first
        else:
            self._next_lever()

    def _got(self, probe: str) -> int:
        return sum(1 for s in self.record.samples if s.step == "readings" and getattr(s, probe) is not None)

    def _next_lever(self) -> None:
        levers = list(self.record.levers)
        done = levers.index(self.step) + 1 if self.step in levers else 0
        if done < len(levers):
            self._go(levers[done])
            self._send(self._command(self.step, self.record.levers[self.step].start))
        elif core.levers_passed(self.record):
            self._go("heat_ask")
        else:
            self._close()

    def _on_lever(self) -> None:
        lever = self.record.levers[self.step]
        if self._raised_at is None:
            if self._elapsed() >= core.BASE_HOLD_S:
                self._raised_at = self._clock()
                self._send(self._command(self.step, lever.target))
            return
        since = self._clock() - self._raised_at
        now = getattr(self.record.samples[-1], self.step)
        if now is not None:
            lever.reported = now
            if lever.took_s is None and abs(now - lever.target) <= 1:
                lever.took_s = round(since, 1)
                self._note(f"{self.step} reported at {now:g} after {lever.took_s} s")
        self._leave_lever()

    _on_air = _on_drum = _on_lever

    def _leave_lever(self) -> None:
        """Once answered, and the roaster has said what it does or had the time to."""
        lever = self.record.levers[self.step]
        reports = self.step != "drum" # the drum's level is not in the roaster's frames: nothing to wait for
        if lever.answer and (lever.took_s is not None or not reports or self._clock() - self._raised_at >= core.REPORT_WAIT_S):
            self._send(self._command(self.step, lever.start))
            self._next_lever()

    def answer(self, noticed: bool) -> None:
        """The operator heard or saw the change, or did not."""
        lever = self.record.levers.get(self.step)
        if lever is not None and self._raised_at is not None and not lever.answer:
            lever.answer = "yes" if noticed else "no"
            self._note(f"{self.step}: operator answers {lever.answer}")
            self._leave_lever()

    def _hottest(self) -> float:
        latest = self.record.samples[-1]
        return max(latest.bt or 0, latest.et or 0)

    def _on_heat_ask(self) -> None:
        if self._hottest() > core.TOO_HOT_START_C:
            self.record.heat = "too_hot"
            self._close()

    def skip_heat(self) -> None:
        if self.step == "heat_ask":
            self.record.heat = "skipped"
            self._close()

    def warm_up(self) -> None:
        """The operator agreed to heat: air and drum first, then the burner."""
        if self.step != "heat_ask":
            return
        self._go("heat")
        self.record.heat_pct = self._heat_pct
        self._burner_on = True
        self._last_bt_at = self._clock()
        self._send(*(self._command(name, lever.start) for name, lever in self.record.levers.items()),
                   *machine.start(self._key), self._command("burner", self._heat_pct))

    def _on_heat(self) -> None:
        if self._clock() - self._last_bt_at > core.SILENT_ABORT_S + 2 * _READ_EVERY_S:
            self.record.bean_lost = True
            self._note("heat stopped: no bean reading")
        elif self._hottest() > core.TOO_HOT_C:
            self._note("heat stopped: too hot")
        else:
            if self._burner_on and self._elapsed() >= core.HEAT_S:
                self._burner_on = False
                self._send(self._command("burner", 0))
            elif self._elapsed() >= core.HEAT_S + core.SETTLE_S:
                self.record.heat = "done"
                self._close()
            return
        self.record.heat = "stopped"
        self._close()

    # ── the way out ──────────────────────────────────────────────────────
    def fail(self, error: Exception) -> None:
        """The check itself broke: nothing is left heating."""
        self.record.errors.append(f"the check itself failed at step {self.step}: {error!r}")
        self.record.stopped = True
        if self.step not in ("closing", "end"):
            self._close()

    def _close(self) -> None:
        self._burner_on = False
        self._go("closing")
        self._send(CLOSE)

    def _finish(self) -> None:
        self.findings = core.judge(self.record)
        self._go("end")
        if self._folder and not (self.record.stopped and self.record.connect_s is None): # left before anything was seen
            try:
                self.report = core.write_report(self._folder, self.record, self.findings, self.previous).name
            except OSError as error:
                print(f"TilauScope: the roaster check's report was not written: {error}")
        print(f"TilauScope: roaster check {core.outcome(self.findings)}: " + ", ".join(f"{f.part}={f.code}" for f in self.findings))

    # ── the screen ───────────────────────────────────────────────────────
    def view(self) -> dict:
        record = self.record
        latest = record.samples[-1] if record.samples else None
        heat = [s for s in record.samples if s.step == "heat"]
        elapsed = self._elapsed() if self.step == "heat" else 0.0
        main = core.main_finding(self.findings)
        lever = record.levers.get(self.step)
        return {
            "step": self.step, "answered": self._answered, "connect_s": record.connect_s, "has_et": record.has_et,
            "bt": latest.bt if latest else None, "et": latest.et if latest else None,
            "got": self._got("bt"), "expected": READINGS,
            "levers": {name: {"start": v.start, "target": v.target, "took": v.took_s, "answer": v.answer} for name, v in record.levers.items()},
            "raised": lever is not None and self._raised_at is not None, "answered_lever": bool(lever and lever.answer),
            "heat_pct": self._heat_pct, "burner_on": self._burner_on,
            "burner_left": max(0, round(core.HEAT_S - elapsed)) if self._burner_on else 0,
            "heat_s": core.HEAT_S + core.SETTLE_S, "burner_s": core.HEAT_S, "heat_at": elapsed,
            "curve": [[round(s.t - heat[0].t, 1), s.bt, s.et] for s in heat] if self.step == "heat" else [],
            "stopped": record.stopped, "findings": [vars(f) for f in self.findings], "main": vars(main) if main else None,
            "outcome": core.outcome(self.findings) if self.findings else "", "measures": core.measures(record) if self.step == "end" else {},
            "previous": {k: self.previous.get(k) for k in ("started", "measures")} if self.previous else None, "report": self.report,
        }
