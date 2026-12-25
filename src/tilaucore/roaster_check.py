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
"""The roaster check: what was measured, what it means, and the report kept of it.

No Qt and no widget here. The desktop's runner (tilauscope/roaster_check.py) and the
tablet's (tilauscope_mobile/roaster_check.py) fill a ``CheckRecord`` while they drive the roaster; ``judge`` turns it into findings,
each a code the screen puts into words; ``write_report`` keeps the lot beside
the other logs, where Export Logs picks it up. Temperatures are in °C.

The limits come from 104 roasts recorded from a cold start: the two probes begin
within 3 °C of each other, and 60-80 % burner raises both by more than 2 °C in 90 s.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Final

OK: Final[str] = 'ok'
WARN: Final[str] = 'warn'
BAD: Final[str] = 'bad'
SKIPPED: Final[str] = 'skipped'

WARM_ABOVE_C: Final[float] = 45.0      # a probe above this: used recently, offsets say nothing
PROBES_APART_C: Final[float] = 3.0     # cold, bean and drum probes agree within this
ROOM_APART_C: Final[float] = 5.0       # cold, a probe against a measured room temperature
RISE_OK_C: Final[float] = 2.0          # both probes rise by at least this during the heat step
LOST_WARN: Final[float] = 0.10         # share of readings missing
LOST_BAD: Final[float] = 0.50
TWIN_MIN_RISE_C: Final[float] = 2.0    # identical probes mean something only once they moved

# How a check runs, the same on the desktop and the tablet
READINGS_S: Final[float] = 20.0
BASE_HOLD_S: Final[float] = 3.0        # at the starting level before the raise
REPORT_WAIT_S: Final[float] = 6.0      # for the roaster to report the new level
HEAT_S: Final[float] = 60.0
SETTLE_S: Final[float] = 30.0          # burner off, the probes still climbing
SILENT_ABORT_S: Final[float] = 8.0     # no bean reading for this long while heating
TOO_HOT_START_C: Final[float] = 100.0  # already hot: a heat step proves nothing more
TOO_HOT_C: Final[float] = 150.0        # the heat step stops there, whatever the time left
HEAT_PCT: Final[int] = 60
LEVELS: Final[dict[str, tuple[int, int]]] = {'air': (30, 60), 'drum': (60, 80)}   # starting %, raised %

_KEPT_REPORTS: Final[int] = 10
_PREFIX: Final[str] = 'roaster_check_'
_DATA: Final[str] = 'DATA '


@dataclass
class Sample:
    t: float                    # seconds since the check started
    step: str
    bt: float | None            # as read, before Artisan's filters; None: no reading
    et: float | None
    bt_shown: float | None = None   # after Artisan's filters
    et_shown: float | None = None
    burner: float | None = None     # what the roaster reports, None when it does not
    air: float | None = None
    drum: float | None = None


@dataclass
class LeverResult:
    name: str                   # 'air' | 'drum' | 'burner'
    start: int
    target: int
    reported: float | None = None      # last value the roaster reported, None: it reports none
    took_s: float | None = None        # order → report
    answer: str = ''                   # 'yes' | 'no' | ''


@dataclass
class CheckRecord:
    roaster: str = ''
    link: str = ''
    has_et: bool = True
    read_only: bool = False
    config: dict[str, Any] = field(default_factory=dict)
    started: str = ''
    connect_s: float | None = None     # None: never linked
    link_problem: str = ''             # why, when it never linked
    drops: int = 0
    box: str = ''                      # the version of the roaster's box, when it can be read
    box_needed: str = ''               # the version it should have; '' when nothing is asked
    burner_off_confirmed: bool | None = None   # None: the roaster does not report it
    room_c: float | None = None        # TilauAmbient, when connected
    samples: list[Sample] = field(default_factory=list)
    expected_readings: int = 0         # over the reading step
    levers: dict[str, LeverResult] = field(default_factory=dict)
    heat: str = ''                     # '' | 'done' | 'skipped' | 'stopped' | 'too_hot'
    heat_pct: int = 0
    bean_lost: bool = False            # the bean probe went silent during the heat step
    stopped: bool = False              # by the operator
    actions: list[str] = field(default_factory=list)   # what the check did, timed
    errors: list[str] = field(default_factory=list)
    frames: list[str] = field(default_factory=list)


@dataclass
class Finding:
    part: str                   # 'link' | 'bt' | 'et' | 'air' | 'drum' | 'heat'
    level: str
    code: str
    values: dict[str, Any] = field(default_factory=dict)


def valid(value: Any) -> bool:
    """-1 is Artisan's missing reading; zero is a temperature."""
    return isinstance(value, (int, float)) and math.isfinite(value) and value != -1


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def _channel(record: CheckRecord, step: str, name: str) -> list[float]:
    return [v for s in record.samples if s.step == step and valid(v := getattr(s, name))]


def _rise(record: CheckRecord, name: str) -> float | None:
    """How far a probe climbed over the heat step, from its first readings to its highest."""
    values = _channel(record, 'heat', name)
    return max(values) - _median(values[:3]) if len(values) >= 5 else None


def _first_move_s(record: CheckRecord, name: str) -> float | None:
    points = [(s.t, v) for s in record.samples if s.step == 'heat' and valid(v := getattr(s, name))]
    if len(points) < 5:
        return None
    base = _median([v for _, v in points[:3]])
    return next((round(t - points[0][0], 1) for t, v in points if v - base >= 1.0), None)


def only_zeros(record: CheckRecord) -> bool:
    """A box with no roaster behind it answers, with every temperature at 0.0."""
    values = _channel(record, 'readings', 'bt') + (_channel(record, 'readings', 'et') if record.has_et else [])
    return len(values) >= 3 and all(abs(v) < 0.05 for v in values)


def twin_probes(record: CheckRecord) -> bool:
    """Bean and drum always equal while they climb: one probe read twice."""
    pairs = [(s.bt, s.et) for s in record.samples if s.step == 'heat' and valid(s.bt) and valid(s.et)]
    rise = _rise(record, 'bt')
    return (len(pairs) >= 10 and rise is not None and rise >= TWIN_MIN_RISE_C
            and all(b == e for b, e in pairs))


def _judge_probe(record: CheckRecord, name: str) -> Finding:
    if name == 'bt' and record.bean_lost:
        heated = sum(1 for s in record.samples if s.step == 'heat')
        came = len(_channel(record, 'heat', 'bt'))
        return Finding('bt', BAD, 'lost', {'got': came, 'expected': max(heated, came + 1)})
    values = _channel(record, 'readings', name)
    expected = max(record.expected_readings, len(values))
    got: dict[str, Any] = {'got': len(values), 'expected': expected}
    if not values:
        # the roaster roasts on the bean probe: silent, it stops everything; the drum probe does not
        return Finding(name, BAD if name == 'bt' else WARN, 'silent', got)
    if only_zeros(record):
        return Finding(name, BAD, 'zeros', got)
    middle = _median(values)
    got['value'] = round(middle, 1)
    lost = 1 - len(values) / expected
    if lost > LOST_BAD:
        return Finding(name, BAD, 'lost', got)
    if record.has_et and twin_probes(record):
        return Finding(name, WARN, 'twin', got)
    rise = _rise(record, name)
    # judged against the other probe: with neither moving, or no other, it is the burner
    if (record.heat == 'done' and record.has_et and (rise is None or rise < RISE_OK_C)
            and (_rise(record, 'et' if name == 'bt' else 'bt') or 0) >= RISE_OK_C):
        got['rise'] = round(rise or 0.0, 1)
        return Finding(name, BAD if name == 'bt' else WARN, 'no_rise', got)
    other = _channel(record, 'readings', 'et' if name == 'bt' else 'bt') if record.has_et else []
    warm = max(values + other) > WARM_ABOVE_C
    if not warm:
        if record.room_c is not None and abs(middle - record.room_c) > ROOM_APART_C:
            return Finding(name, WARN, 'off_room', {**got, 'off': round(middle - record.room_c, 1)})
        if name == 'bt' and other and abs(middle - _median(other)) > PROBES_APART_C:
            return Finding(name, WARN, 'apart', {**got, 'off': round(middle - _median(other), 1)})
    if lost > LOST_WARN:
        return Finding(name, WARN, 'some_lost', got)
    return Finding(name, OK, 'warm' if warm else 'ok', got)


def judge_lever(lever: LeverResult) -> Finding:
    values = {'start': lever.start, 'target': lever.target, 'reported': lever.reported, 'took': lever.took_s}
    followed = lever.took_s is not None
    if lever.answer == 'no':
        return Finding(lever.name, BAD, 'not_noticed' if followed else 'no_effect', values)
    if lever.answer != 'yes':
        return Finding(lever.name, SKIPPED, 'not_tested')
    if followed:
        return Finding(lever.name, OK, 'ok', values)
    if lever.reported is None:
        return Finding(lever.name, OK, 'noticed', values)    # this roaster reports nothing to compare
    return Finding(lever.name, WARN, 'not_reported', values)


def levers_passed(record: CheckRecord) -> bool:
    """Heat needs air and drum that move: no lever the operator saw nothing from."""
    return all(judge_lever(lever).level in (OK, WARN)
               for name, lever in record.levers.items() if name != 'burner')


def judge(record: CheckRecord) -> list[Finding]:
    """One finding per part of the roaster, in the order the check went through them."""
    if record.connect_s is None:
        # stopped before the roaster had its time to answer: that says nothing of the link
        found = [Finding('link', SKIPPED, 'not_tested') if record.stopped and not record.link_problem
                 else Finding('link', BAD, record.link_problem or 'no_answer')]
        parts = ['bt', *(['et'] if record.has_et else []), *(n for n in record.levers if n != 'burner'),
                 *([] if record.read_only else ['heat'])]
        return found + [Finding(part, SKIPPED, 'not_tested') for part in parts]
    link = {'took': round(record.connect_s, 1), 'drops': record.drops, 'box': record.box}
    if record.drops:
        found = [Finding('link', BAD, 'dropped', link)]
    elif record.burner_off_confirmed is False:
        found = [Finding('link', BAD, 'burner_not_off', link)]
    elif record.box_needed:
        found = [Finding('link', WARN, 'old_box', {**link, 'needed': record.box_needed})]
    else:
        found = [Finding('link', OK, 'ok' if record.burner_off_confirmed else 'ok_unconfirmed', link)]
    if any(s.step == 'readings' for s in record.samples) or record.expected_readings:
        found.append(_judge_probe(record, 'bt'))
        if record.has_et:
            found.append(_judge_probe(record, 'et'))
    else:
        found += [Finding(p, SKIPPED, 'not_tested') for p in ('bt', *(['et'] if record.has_et else []))]
    found += [judge_lever(lever) for name, lever in record.levers.items() if name != 'burner']
    if not record.read_only:
        found.append(_judge_heat(record))
    return found


def _judge_heat(record: CheckRecord) -> Finding:
    if record.heat != 'done':
        return Finding('heat', SKIPPED, record.heat or 'not_tested')
    values: dict[str, Any] = {'bt': _rise(record, 'bt'), 'et': _rise(record, 'et') if record.has_et else None,
                              'pct': record.heat_pct, 'after': _first_move_s(record, 'bt')}
    values = {k: round(v, 1) if isinstance(v, float) else v for k, v in values.items()}
    if (values['bt'] or 0) < RISE_OK_C and (values['et'] or 0) < RISE_OK_C:
        return Finding('heat', BAD, 'no_heat', values)   # nothing moved: the burner, not a probe
    return Finding('heat', OK, 'ok', values)


def outcome(findings: list[Finding]) -> str:
    """'bad', 'warn', 'partial' (nothing wrong, heat not proven) or 'ok'."""
    levels = {f.level for f in findings}
    if BAD in levels:
        return BAD
    if WARN in levels:
        return WARN
    return 'partial' if SKIPPED in levels else OK


def main_finding(findings: list[Finding]) -> Finding | None:
    """The one the operator acts on: the first failure, else the first doubt.

    A burner that heats nothing makes both probes look stuck: it goes first.
    """
    for level in (BAD, WARN):
        found = [f for f in findings if f.level == level]
        if found:
            return next((f for f in found if f.code == 'no_heat'), found[0])
    return None


def measures(record: CheckRecord) -> dict[str, float | None]:
    """The figures worth comparing from one check to the next."""
    def middle(name: str) -> float | None:
        values = _channel(record, 'readings', name)
        return round(_median(values), 1) if values else None

    bt, et = middle('bt'), middle('et') if record.has_et else None
    got = len(_channel(record, 'readings', 'bt'))
    air = record.levers.get('air')

    def rounded(value: float | None) -> float | None:
        return round(value, 1) if value is not None else None

    return {
        'connect_s': rounded(record.connect_s),
        'lost': max(0, record.expected_readings - got) if record.expected_readings else None,
        'bt_minus_et': rounded(bt - et) if bt is not None and et is not None else None,
        'bt_minus_room': rounded(bt - record.room_c) if bt is not None and record.room_c is not None else None,
        'et_minus_room': rounded(et - record.room_c) if et is not None and record.room_c is not None else None,
        'air_s': air.took_s if air is not None else None,
        'bt_rise': rounded(_rise(record, 'bt')),
        'et_rise': rounded(_rise(record, 'et')) if record.has_et else None,
        'first_move_s': _first_move_s(record, 'bt'),
    }


# ── the report ────────────────────────────────────────────────────────────────

def _cell(value: float | None) -> str:
    return '-' if value is None else f'{value:g}'


def report_text(record: CheckRecord, findings: list[Finding], previous: dict[str, Any] | None) -> str:
    now = measures(record)
    before = (previous or {}).get('measures', {})
    lines = [f'ROASTER CHECK {record.started}', f'result: {outcome(findings)}'
             + (' (stopped by the operator)' if record.stopped else ''), '', '== Findings']
    lines += [f'{f.part:<6} {f.level:<8} {f.code:<14} '
              + ' '.join(f'{k}={v}' for k, v in f.values.items()) for f in findings]
    lines += ['', f"== Measures (last good check: {(previous or {}).get('started', 'none')})"]
    lines += [f'{k:<14} {_cell(v):>8} {_cell(before.get(k)):>8}' for k, v in now.items()]
    lines += ['', '== Limits', f'cold below {WARM_ABOVE_C} C, probes within {PROBES_APART_C} C, '
              f'room within {ROOM_APART_C} C, rise {RISE_OK_C} C, readings lost {LOST_WARN:.0%}/{LOST_BAD:.0%}']
    lines += ['', '== Setup', f'roaster={record.roaster}', f'link={record.link}', f'has_et={record.has_et}',
              f'read_only={record.read_only}', f'room_c={record.room_c}',
              f"box={record.box or 'unknown'} needed={record.box_needed or '-'}"]
    lines += [f'{k}={v}' for k, v in record.config.items()]
    lines += ['', '== What the check did', *record.actions]
    lines += ['', '== Readings (C; read = before the filters, shown = after)',
              't step bt_read et_read bt_shown et_shown burner air drum']
    lines += [f'{s.t:.1f} {s.step} ' + ' '.join(_cell(v) for v in (
        s.bt, s.et, s.bt_shown, s.et_shown, s.burner, s.air, s.drum)) for s in record.samples]
    lines += ['', '== Errors', *(record.errors or ['none'])]
    lines += ['', '== Frames exchanged', *(record.frames or ['not available on this link'])]
    data = {'started': record.started, 'roaster': record.roaster, 'link': record.link,
            'outcome': outcome(findings), 'stopped': record.stopped, 'measures': now,
            'findings': [asdict(f) for f in findings]}
    lines += ['', _DATA + json.dumps(data)]
    return '\n'.join(lines) + '\n'


def last_good(directory: Path, roaster: str, link: str) -> dict[str, Any] | None:
    """The latest check that went to its end with nothing wrong on this roaster and this link."""
    for path in sorted(directory.glob(f'{_PREFIX}*.log'), reverse=True):
        try:
            last = path.read_text(encoding='utf-8').rstrip().rsplit('\n', 1)[-1]
            data = json.loads(last.removeprefix(_DATA)) if last.startswith(_DATA) else {}
        except (OSError, ValueError):
            continue
        if ((data.get('roaster'), data.get('link')) == (roaster, link)
                and data.get('outcome') in (OK, 'partial') and not data.get('stopped')):
            return data
    return None


def write_report(directory: Path, record: CheckRecord, findings: list[Finding],
                 previous: dict[str, Any] | None) -> Path:
    """Write the report and drop the oldest ones; the last good check is always kept."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{_PREFIX}{time.strftime('%Y%m%d_%H%M%S')}.log"
    path.write_text(report_text(record, findings, previous), encoding='utf-8')
    for old in sorted(directory.glob(f'{_PREFIX}*.log'), reverse=True)[_KEPT_REPORTS:]:
        if previous is None or previous.get('started', '') not in old.read_text(encoding='utf-8', errors='replace'):
            old.unlink(missing_ok=True)
    return path
