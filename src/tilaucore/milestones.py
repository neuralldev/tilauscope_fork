# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""Milestones found during a roast (android/AUTOMATION-SPEC.md D1, android/LICENSING-SPEC.md L4-L5).

CHARGE from BT's plunge when the beans go in; the turning point at BT's low before Dry End;
DROP from BT's fall once the beans have left; First Crack and Dry End
as TilauScope's detectors find them (tilau_intelligence). Pure: the caller gives the readings,
the target and the clock; reading the devices and marking the milestone stay with the app.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import deque
from collections.abc import Sequence
from statistics import median
from typing import Final, NamedTuple

from tilaucore.roast_analysis import marked

# ── CHARGE: BT plunges when the beans go in ──────────────────────────────────
CHARGE_MIN_BT: Final[dict[str, float]] = {"C": 77.0, "F": 170.0}  # a hotter drum than this before the plunge
CHARGE_FALL_C: Final[float] = 4.0       # BT lost at least this much…
CHARGE_WINDOW_S: Final[float] = 8.0     # …within this time
CHARGE_STEEP_C_S: Final[float] = 0.4    # the beans' fall; a gentler slope before it is the PID easing off


def charge_index(bt: Sequence[float], unit: str = "C", delay_ms: int = 1000) -> int | None:
    """The sample CHARGE goes on, found at this sample (CHARGE not marked yet), else None.

    Found when BT has lost CHARGE_FALL_C within CHARGE_WINDOW_S from above CHARGE_MIN_BT and the
    last two readings both stay low (one glitch is not a plunge). CHARGE is the last reading
    before the steep fall: walking back from now, while BT fell CHARGE_STEEP_C_S or faster.
    `delay_ms` is the sampling interval.
    """
    i = len(bt) - 1
    if i < 2 or not (bt[i] > 0 and bt[i - 1] > 0):
        return None
    scale = 1.8 if unit == "F" else 1.0
    dt = max(delay_ms, 1) / 1000.0
    window = [k for k in range(max(0, i - int(CHARGE_WINDOW_S / dt)), i) if bt[k] > 0]
    if not window:
        return None
    top = max(window, key=lambda k: bt[k])
    fall = CHARGE_FALL_C * scale
    if not (bt[top] > CHARGE_MIN_BT[unit] and top < i - 1 and bt[top] - bt[i] >= fall and bt[top] - bt[i - 1] >= fall / 2):
        return None
    span = max(1, round(1.0 / dt))  # over a second at least: a fast sampling shows the probe's steps
    k = i
    while k >= span and bt[k - span] > 0 and bt[k - span] - bt[k] >= CHARGE_STEEP_C_S * scale * dt * span:
        k -= 1
    return k


# ── Turning point: BT's low after CHARGE, before Dry End ─────────────────────
TP_FROM_S: Final[float] = 15.0    # the probe's own fall right after CHARGE is not the TP
TP_UNTIL_S: Final[float] = 240.0  # nor anything past this, nor past Dry End (a crash is no TP)
TP_FLAT_C: Final[float] = 0.2     # a flat bottom: the TP is its middle
TP_RISE_C: Final[float] = 1.0     # known once BT stands this far above the low


def turning_point(times: Sequence[float], bt: Sequence[float], charge: int, end: int | None = None) -> int | None:
    """The TP, °C: the lowest BT (median of 5 readings) between CHARGE + TP_FROM_S and the first of
    `end` (the next milestone marked: Dry End, FC, DROP) and CHARGE + TP_UNTIL_S, in the middle of its
    flat bottom. None while BT has not yet risen TP_RISE_C above it."""
    if charge < 0 or charge >= len(bt) or len(times) < len(bt):
        return None
    stop = len(bt) if end is None or end <= charge else min(end, len(bt))
    smooth: dict[int, float] = {}
    for i in range(charge, stop):
        if TP_FROM_S <= times[i] - times[charge] <= TP_UNTIL_S:
            near = sorted(v for v in bt[max(0, i - 2):min(stop, i + 3)] if v > 0)
            if near:
                smooth[i] = near[len(near) // 2]
    if not smooth:
        return None
    low = min(smooth.values())
    first = min(i for i, v in smooth.items() if v == low)
    last = first
    while last + 1 in smooth and smooth[last + 1] - low <= TP_FLAT_C:
        last += 1
    if not any(v >= low + TP_RISE_C for i, v in smooth.items() if i > last):
        return None
    start = first
    while start - 1 in smooth and smooth[start - 1] - low <= TP_FLAT_C:
        start -= 1
    return (start + last) // 2


# ── DROP: BT falls once the beans have left ──────────────────────────────────
# At DROP the machine is opened to ventilate it: BT falls hard and keeps falling (89 roasts, 2026-12-25:
# 12 °C lost 15 s after its peak, 26 °C after 30 s, medians). From FC to DROP it never lost more than 1 °C,
# so a wrong reading, a dip or a burner cut with the beans in is told apart by its depth and its duration.
DROP_MIN_BT: Final[dict[str, float]] = {"C": 160.0, "F": 320.0}  # a peak under it is no roast's end
DROP_MIN_S: Final[float] = 7 * 60.0
# Defaults for a roaster that declares none (roasters.json drop_fall_c, drop_probe_lag_s).
DROP_FALL_C: Final[float] = 8.0       # BT this far under its peak since First Crack…
DROP_STEEP_C_S: Final[float] = 20.0 / 60.0  # …and falling this fast…
DROP_STEP_S: Final[float] = 4.0       # …over each of the last steps of this length…
DROP_STEPS: Final[int] = 3            # …this many of them
DROP_MEDIAN_S: Final[float] = 5.0     # every BT compared is the median of this long (3 readings at least)
DROP_GAP_S: Final[float] = 12.0       # no reading for longer: what came before it is forgotten
DROP_PROBE_LAG_S: Final[float] = 2.0  # BT peaks this long after the beans left (22 roasts of 8 other roasters; the Skywalker V2 declares 6)
_drop_roaster: tuple[float, float] = (DROP_FALL_C, DROP_PROBE_LAG_S)


def set_drop_roaster(fall_c: float | None, probe_lag_s: float | None) -> None:
    """The selected roaster's DROP values, for the desktop's BTbreak (called by its roaster resolver)."""
    global _drop_roaster  # noqa: PLW0603  # one roaster selected per process
    _drop_roaster = (DROP_FALL_C if fall_c is None else float(fall_c),
                     DROP_PROBE_LAG_S if probe_lag_s is None else float(probe_lag_s))


def drop_index(times: Sequence[float], bt: Sequence[float], first_crack: int, unit: str = "C",
               fall_c: float | None = None, probe_lag_s: float | None = None) -> int | None:
    """The sample DROP goes on, found at the last sample (after First Crack, DROP not marked), else None.

    Found when BT is `fall_c` under its peak since `first_crack` (its sample) and still falls at
    DROP_STEEP_C_S or faster over each of the last DROP_STEPS steps. DROP is placed `probe_lag_s`
    before the peak. Both default to the selected roaster's (set_drop_roaster). Known about 24 s
    after the beans left; marked then, in its place.
    """
    fall_c = _drop_roaster[0] if fall_c is None else fall_c
    probe_lag_s = _drop_roaster[1] if probe_lag_s is None else probe_lag_s
    scale = 1.8 if unit == "F" else 1.0
    end = len(bt) - 1
    # the readings since First Crack, or since the last time the probe was silent
    kept: list[int] = []
    later = times[end]
    for k in range(end, first_crack - 1, -1):
        if bt[k] > 0:
            if later - times[k] > DROP_GAP_S:
                break
            kept.append(k)
            later = times[k]
    if len(kept) < 3:
        return None
    kept.reverse()
    at = [times[k] for k in kept]

    def level(when: float) -> tuple[float, int] | None:
        """BT at `when` (the median) and the sample in the middle of its readings; None without three."""
        stop = bisect_left(at, when + 1e-3)
        start = min(bisect_left(at, when - DROP_MEDIAN_S + 1e-3), stop - 3)
        return None if start < 0 else (median([bt[k] for k in kept[start:stop]]), kept[(start + stop - 1) // 2])

    step = max(DROP_STEP_S, at[-1] - at[-2])  # a slow sampling: from one reading to the next
    now = lower = level(times[end])
    if now is None or lower is None:
        return None
    for n in range(1, DROP_STEPS + 1):
        higher = level(times[end] - n * step)
        if higher is None or higher[0] - lower[0] < DROP_STEEP_C_S * step * scale:
            return None  # nearly every sample stops here
        lower = higher
    peak = max((v for v in map(level, at) if v is not None), key=lambda v: (v[0], v[1]))  # the last one at the peak
    if peak[0] <= DROP_MIN_BT[unit] or peak[0] - now[0] < fall_c * scale:
        return None
    return max(first_crack, bisect_left(times, times[peak[1]] - probe_lag_s - 1e-3))


def drop_looked_for(marks: Sequence[int], elapsed_s: float) -> bool:
    """Whether the auto DROP is looked for at this sample: First Crack marked, DROP_MIN_S after CHARGE.
    `marks` is the roast's timeindex."""
    return marked(marks, 2) and elapsed_s > DROP_MIN_S


def check_top(d: float, offset: float, dpre_dpost_diff: float, p0: float, p1: float, p2: float,  # noqa: ARG001
              p3: float, p4: float, p5: float, unit: str = "C", twice: bool = False) -> bool:  # noqa: ARG001
    """The desktop's checkTop, which nothing reads any more: CHARGE and DROP come from bt_break."""
    return False


def bt_break(bt: Sequence[float], i: int, event: str, delay_ms: int = 1000, charge_mode: int = 0,  # noqa: ARG001
             drop_mode: int = 0, unit: str = "C", times: Sequence[float] = (), first_crack: int = 0) -> int:  # noqa: ARG001
    """The desktop's BTbreak: how many samples back from `i` the event goes, counting `i` as 1; 0 when none.

    CHARGE is charge_index, DROP drop_index (which reads `times` and `first_crack`, the sample it is
    marked on); the desktop's CHARGE and DROP modes are not read.
    """
    if not 0 <= i < len(bt):
        return 0
    if i < len(bt) - 1:  # the desktop's last sample: BT read in place
        bt, times = bt[:i + 1], times[:i + 1]
    k = drop_index(times, bt, first_crack, unit) if event == "DROP" else charge_index(bt, unit, delay_ms)
    return 0 if k is None else i - k + 1


# ── Milestone windows (tilauscope_types) ─────────────────────────────────────
# Profession bands in the true bean frame, before the roaster's sensor offset.
PROFESSION_DE_TRUE_C: Final[tuple[float, float]] = (158.0, 163.0)
PROFESSION_FC_TRUE_C: Final[tuple[float, float]] = (195.0, 200.0)
MILESTONE_HALF_C: Final[float] = 5.0


def resolve_milestone_window(plan_target_c: float, true_band_c: tuple[float, float],
                             sensor_offset_c: float = 0.0,
                             half_c: float = MILESTONE_HALF_C) -> tuple[float, float, float, float]:
    """(gate_lo, gate_hi, band_lo, band_hi) in the displayed BT frame: the plan's point, else the band."""
    if plan_target_c and plan_target_c > 0.0:
        band_lo = band_hi = float(plan_target_c)
    else:
        band_lo = float(true_band_c[0]) + float(sensor_offset_c)
        band_hi = float(true_band_c[1]) + float(sensor_offset_c)
    return band_lo - half_c, band_hi + half_c, band_lo, band_hi


def resolve_de_window(plan_target_c: float, bt_dry_offset_c: float = 0.0,
                      half_c: float = MILESTONE_HALF_C) -> tuple[float, float, float, float]:
    return resolve_milestone_window(plan_target_c, PROFESSION_DE_TRUE_C, bt_dry_offset_c, half_c)


def resolve_fc_window(plan_target_c: float, bt_fc_offset_c: float = 0.0,
                      half_c: float = MILESTONE_HALF_C) -> tuple[float, float, float, float]:
    return resolve_milestone_window(plan_target_c, PROFESSION_FC_TRUE_C, bt_fc_offset_c, half_c)


# ── First Crack (FirstCrackDetector) ─────────────────────────────────────────

class FirstCrack:
    """BT reaching the FC window is the base; a burst of cracks at or above the target calls
    it sooner. `cracks` is the crack counter's cumulative count (FC and SC channels fused)."""

    CONFIRM_S: Final[float] = 4.0

    def __init__(self, window_s: float = 35.0, threshold: int = 4, half_band_c: float = MILESTONE_HALF_C) -> None:
        self.window_s, self.threshold, self.half_band_c = window_s, threshold, half_band_c
        self.crack_times: deque[float] = deque()
        self.fired = False
        self._armed = False
        self._pos_since: float | None = None
        self._banked: int | None = None

    def check(self, bt: float, target: float, t: float, cracks: int | None, unit: str = "C") -> float | None:
        """The FC time when it fires at this sample (the first crack of a burst, else now), else None."""
        if self.fired:
            return None
        half = self.half_band_c * (1.8 if unit == "F" else 1.0)
        if target and target > 0.0:
            band_lo = band_hi = float(target)
            fc_lo, fc_hi = band_lo - half, band_hi + half
        else:
            fc_lo, fc_hi, band_lo, band_hi = resolve_fc_window(0.0, 0.0, self.half_band_c)
            if unit == "F":
                fc_lo, fc_hi, band_lo, band_hi = (v * 9.0 / 5.0 + 32.0 for v in (fc_lo, fc_hi, band_lo, band_hi))
        if bt < fc_lo: # below the window: armed from below, no pop banked (pre-FC noise)
            self._armed = True
            return None
        if not self._armed:
            return None
        if bt >= fc_hi: # FC cannot be later
            self.fired = True
            return t
        if cracks is not None:
            if self._banked is None:
                self._banked = cracks # pops before the window do not count
            elif cracks > self._banked:
                self.crack_times.extend([t] * (cracks - self._banked))
                self._banked = cracks
        while self.crack_times and t - self.crack_times[0] > self.window_s:
            self.crack_times.popleft()
        if len(self.crack_times) >= self.threshold and bt >= band_lo:
            self.fired = True
            return self.crack_times[0]
        if bt >= band_hi:
            if self._pos_since is None:
                self._pos_since = t
            if t - self._pos_since >= self.CONFIRM_S:
                self.fired = True
                return t
        else:
            self._pos_since = None
        return None


# ── Dry End (DryEndDetector) ─────────────────────────────────────────────────

class DryEndResult(NamedTuple):
    confidence: float
    fired: bool
    score_pos: float
    score_color: float
    score_morph: float
    reason: str


class DryEnd:
    """The physical window around the target, where BT's position, the knee of the post-TP RoR
    bell and, with a live colour meter, the turn of the colour decide; forced at the window's top."""

    BUFFER_SIZE: Final[int] = 240
    ROR_WINDOW_S: Final[float] = 30.0
    FIRE_THRESHOLD: Final[float] = 0.75
    CONFIRM_S: Final[float] = 4.0
    COLOR_SLOPE_WINDOW_S: Final[float] = 30.0
    COLOR_SLOPE_NEG: Final[float] = -0.8
    COLOR_ONSET_S: Final[float] = 6.0
    COLOR_MIN_SAMPLES: Final[int] = 5
    COLOR_VALID_MIN: Final[float] = 0.0
    AG_PEAK_DROP_MIN: Final[float] = 1.0
    MORPH_SLOPE_WINDOW_S: Final[float] = 30.0
    MORPH_DROP_FULL: Final[float] = 0.45
    MORPH_FLAT_SCALE: Final[float] = 4.0
    ROR_PEAK_MIN: Final[float] = 3.0
    POS_W: Final[float] = 0.75
    MORPH_W: Final[float] = 0.25
    COLOR_W: Final[float] = 0.90
    COLOR_POS_W: Final[float] = 0.10

    def __init__(self, colour_meter: bool = False) -> None:
        self.colour_meter = colour_meter # a colour channel among the devices
        self._bt: deque[float] = deque([0.0] * self.BUFFER_SIZE, maxlen=self.BUFFER_SIZE)
        self._t: deque[float] = deque([0.0] * self.BUFFER_SIZE, maxlen=self.BUFFER_SIZE)
        self._ror: deque[float] = deque(maxlen=self.BUFFER_SIZE)
        self._ror_t: deque[float] = deque(maxlen=self.BUFFER_SIZE)
        self._ag: deque[float] = deque(maxlen=self.BUFFER_SIZE)
        self._ag_t: deque[float] = deque(maxlen=self.BUFFER_SIZE)
        self.bt_tp = 0.0
        self.tp_confirmed = False
        self._de_lo = self._de_hi = self._band_lo = self._band_hi = 0.0
        self._unit_scale = 1.0
        self._ror_peak = 0.0
        self._ag_peak = -1.0
        self._color_neg_since: float | None = None
        self.fired = False
        self._armed = False
        self._confirm_since: float | None = None

    def set_context(self, target: float, dry_offset: float = 0.0, unit: str = "C") -> None:
        """The window: the plan's target (native unit) +/- half, else the profession band + offset."""
        self._unit_scale = 1.8 if unit == "F" else 1.0
        half = 9.0 if unit == "F" else 5.0
        if target and target > 0.0:
            de_lo, de_hi, band_lo, band_hi = resolve_de_window(target, dry_offset, half_c=half)
        else:
            de_lo, de_hi, band_lo, band_hi = resolve_de_window(0.0, dry_offset)
            if unit == "F":
                de_lo, de_hi, band_lo, band_hi = (v * 9.0 / 5.0 + 32.0 for v in (de_lo, de_hi, band_lo, band_hi))
        self._de_lo, self._de_hi, self._band_lo, self._band_hi = de_lo, de_hi, band_lo, band_hi

    def set_tp(self, bt_tp: float) -> None:
        """The turning point's BT, once found; nothing is detected before it."""
        if not self.tp_confirmed:
            self.bt_tp, self.tp_confirmed = float(bt_tp), True

    def check(self, bt: float, t: float, ror: float | None = None, colour: float | None = None) -> DryEndResult:
        """Each sample after CHARGE: `ror` the BT RoR (None: computed over 30 s), `colour` the meter's value."""
        self._bt.append(bt)
        self._t.append(t)
        if not self.fired and self.tp_confirmed:
            r = ror if ror is not None else self._computed_ror()
            self._ror.append(r)
            self._ror_t.append(t)
            self._ror_peak = max(self._ror_peak, r)
        if not self.fired and self.colour_meter and colour is not None and not colour < self.COLOR_VALID_MIN:
            self._ag.append(colour)
            self._ag_t.append(t)
        if not self.tp_confirmed or self._de_hi <= 0.0:
            return DryEndResult(0.0, False, 0.0, 0.0, 0.0, "")
        if self.fired:
            return DryEndResult(1.0, False, 0.0, 0.0, 0.0, "")
        if bt < self._de_lo:
            self._armed = True
            return DryEndResult(0.0, False, 0.0, 0.0, 0.0, "")
        if not self._armed:
            return DryEndResult(0.0, False, 0.0, 0.0, 0.0, "")
        if bt >= self._de_hi:
            self.fired = True
            return DryEndResult(1.0, True, 1.0, 0.0, 0.0, f"force@DE_hi (BT={bt:.1f}>={self._de_hi:.1f})")
        s_pos = self._score_pos(bt)
        s_morph = self._score_morph(ror)
        base = self.POS_W * s_pos + self.MORPH_W * s_morph
        color_live, s_color = self._score_color(t)
        confidence = max(base, self.COLOR_W * s_color + self.COLOR_POS_W * s_pos) if color_live and s_color > 0.0 else base
        confidence = max(0.0, min(1.0, confidence))
        if confidence >= self.FIRE_THRESHOLD:
            if self._confirm_since is None:
                self._confirm_since = t
        else:
            self._confirm_since = None
        if self._confirm_since is not None and t - self._confirm_since >= self.CONFIRM_S:
            self.fired = True
            return DryEndResult(confidence, True, s_pos, s_color, s_morph, self._reason(s_pos, s_color, s_morph, color_live))
        return DryEndResult(confidence, False, s_pos, s_color, s_morph, "")

    def _score_pos(self, bt: float) -> float:
        if bt <= self._de_lo:
            return 0.0
        if bt >= self._band_hi:
            return 1.0
        return (bt - self._de_lo) / (self._band_hi - self._de_lo)

    def _score_color(self, t: float) -> tuple[bool, float]:
        if not self.colour_meter or not self._ag:
            return False, 0.0
        ag_now = self._ag[-1]
        self._ag_peak = max(self._ag_peak, ag_now)
        slope = self._slope(self._ag, self._ag_t, self.COLOR_SLOPE_WINDOW_S, self.COLOR_MIN_SAMPLES)
        if slope is None:
            return False, 0.0
        if (self._ag_peak - ag_now) >= self.AG_PEAK_DROP_MIN and slope * 60.0 <= self.COLOR_SLOPE_NEG:
            if self._color_neg_since is None:
                self._color_neg_since = t
            return True, max(0.0, min(1.0, (t - self._color_neg_since) / self.COLOR_ONSET_S))
        self._color_neg_since = None
        return True, 0.0

    def _score_morph(self, ror: float | None) -> float:
        if self._ror_peak < self.ROR_PEAK_MIN * self._unit_scale:
            return 0.0
        r_now = ror if ror is not None else self._computed_ror()
        drop_score = max(0.0, min(1.0, (self._ror_peak - r_now) / self._ror_peak / self.MORPH_DROP_FULL))
        slope = self._slope(self._ror, self._ror_t, self.MORPH_SLOPE_WINDOW_S, 5)
        if slope is None:
            return 0.0
        slope_min2 = slope * 60.0
        flat_score = 1.0 if slope_min2 >= 0.0 else max(0.0, 1.0 - (-slope_min2) / (self.MORPH_FLAT_SCALE * self._unit_scale))
        return max(0.0, min(1.0, drop_score, flat_score))

    def _computed_ror(self) -> float:
        """BT RoR over the last 30 s, from this detector's own buffer (when the app gives none)."""
        n = len(self._t)
        if n < 2:
            return 0.0
        target = self._t[-1] - self.ROR_WINDOW_S
        for back in range(1, n):
            if self._t[-1 - back] <= target:
                idx = n - 1 - back
                dt = self._t[-1] - self._t[idx]
                return 0.0 if dt <= 0 else (self._bt[-1] - self._bt[idx]) / dt * 60.0
        return 0.0

    @staticmethod
    def _slope(vals: deque[float], ts: deque[float], window_s: float, min_n: int) -> float | None:
        """Least-squares slope (unit per second) over the last `window_s`; None under `min_n` points."""
        n = len(ts)
        if n < min_n:
            return None
        cutoff = ts[-1] - window_s
        xs: list[float] = []
        ys: list[float] = []
        for i in range(n - 1, -1, -1):
            if ts[i] < cutoff:
                break
            xs.append(ts[i])
            ys.append(vals[i])
        m = len(xs)
        if m < min_n:
            return None
        sx, sy = sum(xs), sum(ys)
        sxx, sxy = sum(x * x for x in xs), sum(x * y for x, y in zip(xs, ys, strict=True))
        den = m * sxx - sx * sx
        return None if den == 0 else (m * sxy - sx * sy) / den

    @staticmethod
    def _reason(pos: float, color: float, morph: float, color_live: bool) -> str:
        parts = []
        if color_live and color >= 0.5:
            parts.append(f"Agtron_peak_descent({color:.2f})")
        if morph >= 0.5:
            parts.append(f"RoR_knee({morph:.2f})")
        if pos >= 0.5:
            parts.append(f"BT_in_band({pos:.2f})")
        return " + ".join(parts) if parts else "composite"
