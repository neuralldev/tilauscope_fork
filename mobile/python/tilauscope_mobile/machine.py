# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The machine's Artisan setup on the tablet (MACHINE-SPEC step A): its RoR settings and the
commands its milestones and buttons send, read from the .aset that roasters.json names for
its Bluetooth link.

The .aset files are packaged into `machine_setups` at build time from src/includes/Machines
(app/build.gradle.kts); a development checkout reads them from there.
"""

import pkgutil
from functools import lru_cache
from pathlib import Path

from tilaucore.artisan_setup import MachineSetup, read_setup
from tilaucore.box_version import box_number, box_outdated
from tilaucore.roasters import CoolingSettings, RoasterManager, roaster_display_name

from .catalogue import MACHINES

_CHECKOUT = Path(__file__).resolve().parents[3] / "src" / "includes" / "Machines"


def _text(preset: str) -> str:
    try:
        data = pkgutil.get_data("machine_setups", preset)
    except (ImportError, OSError):
        data = None
    return data.decode("utf-8") if data is not None else (_CHECKOUT / preset).read_text(encoding="utf-8")


@lru_cache(maxsize=4)
def setup(machine: str) -> MachineSetup:
    """The Artisan setup of a catalogue machine, as its Bluetooth link loads it on the desktop."""
    entry = MACHINES[machine]
    roaster = RoasterManager().get_by_name(entry["manufacturer"], entry["model"])
    preset = next(s.preset for s in roaster.artisan_setups if s.link == "bluetooth")
    return read_setup(_text(preset))


def lever_response(machine: str | None) -> dict | None:
    """How the roaster's BT answers its levers in a simulation (roasters.json); None: the common default."""
    if machine not in MACHINES:
        return None
    entry = MACHINES[machine]
    roaster = RoasterManager().get_by_name(entry["manufacturer"], entry["model"])
    return roaster.lever_response if roaster is not None else None


@lru_cache(maxsize=4)
def bt_offsets(machine: str) -> tuple[float, ...]:
    """The roaster's bean probe deviation at Charge, Dry end, First crack and Drop (roasters.json), °C."""
    entry = MACHINES[machine]
    return tuple(RoasterManager().get_by_name(entry["manufacturer"], entry["model"]).bean_temperature_offset_c)


@lru_cache(maxsize=4)
def has_et(machine: str | None) -> bool:
    """Whether the roaster has an environment probe (roasters.json has_et_probe); none declared: it has one.

    A roaster without one (the Skywalker V1) sends its bean temperature in the ET field too: it is not an ET.
    """
    if machine not in MACHINES:
        return True
    entry = MACHINES[machine]
    roaster = RoasterManager().get_by_name(entry["manufacturer"], entry["model"])
    return roaster is None or roaster.has_et_probe is not False


@lru_cache(maxsize=4)
def drop_detection(machine: str) -> tuple[float | None, float | None]:
    """The roaster's auto DROP values (roasters.json drop_fall_c, drop_probe_lag_s); None: the shared default."""
    entry = MACHINES[machine]
    roaster = RoasterManager().get_by_name(entry["manufacturer"], entry["model"])
    return roaster.drop_fall_c, roaster.drop_probe_lag_s


@lru_cache(maxsize=4)
def _context(machine: str):
    entry = MACHINES[machine]
    return RoasterManager().get_roast_context(roaster_display_name(entry["manufacturer"], entry["model"]))


def burner_step(machine: str | None) -> int:
    """The step the roaster's burner takes (roasters.json), 1 % when it takes them all."""
    return max(1, round(_context(machine).heater_resolution_pct)) if machine in MACHINES else 1


def burner_value(machine: str | None, value: int) -> int:
    """A burner % as the roaster takes it."""
    return round(_context(machine).round_heater(value)) if machine in MACHINES else value


def box_state(machine: str | None, text: str, kept: str = "") -> tuple[str, str]:
    """(the box's version, the version it needs); the second is "" when there is nothing to say.
    kept: the version the operator keeps as it is."""
    number = box_number(text)
    minimum = _context(machine).box_min_version if machine in MACHINES else None
    return number, minimum if minimum and number != kept and box_outdated(number, minimum) else ""


def start(machine: str | None) -> list[str]:
    """What the roaster is sent once the link is up, and again after a dropout (its drum when it only runs or stops)."""
    return list(MACHINES[machine].get("start", [])) if machine in MACHINES else []


COOL_UNTIL = "UNTIL_BT_BELOW" # pseudo-command for the link: wait for the bean probe under the value (°C)


def cooling(machine: str) -> CoolingSettings | None:
    """The roaster's cooling (roasters.json): its levers at the end of the roast and where it ends."""
    entry = MACHINES[machine]
    return RoasterManager().get_by_name(entry["manufacturer"], entry["model"]).cooling


def end_roast(machine: str) -> list[str]:
    """End roast: burner off and the roaster cooled first, then its stop (operator, 2026-10-16).

    The burner as the roaster's cooling sets it, its cooling button, then its air and drum, until
    the bean probe is under the cooling's end (roasters.json); then the setup's COOL END (the
    tablet has no such milestone: its end roast is the desktop's Cool end, operator 2026-10-24),
    its OFF button and the roaster's own stop. The link runs the wait on the real readings, and
    never stops on a guess: no reading, no stop. A roaster with no cooling declared is stopped at once.
    """
    entry, machine_setup, settings = MACHINES[machine], setup(machine), cooling(machine)
    heads, cool = entry["lever_commands"], []
    if settings is not None and settings.end_below_c is not None and "burner" in heads:
        levers = [f"{heads[lever]},{pct:g}" for lever, pct in (("air", settings.air_pct), ("drum", settings.drum_pct))
                  if pct is not None and lever in heads]
        cool = [f"{heads['burner']},{settings.burner_pct:g}", *entry["cool"], *levers,
                f"{COOL_UNTIL},{settings.end_below_c:g}"]
    return cool + machine_setup.on_milestone.get("cool_end", []) + machine_setup.on_button.get("off", []) + entry["stop"]
