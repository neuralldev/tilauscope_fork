# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""Machines and Bluetooth devices the tablet can recognise.

Copied, not imported, from the desktop sources: roasters.json (machines, links,
ble_prefix), devices.py _resolve_prefixes, scales/colormeters registries and
onboarding._KNOWN_BLE_SIGNATURES. Keep them in step by hand.
"""

from tilaucore import display_colours
from tilaucore.currency import CURRENCIES
from tilaucore import storage_advisor
from tilaucore.bean_qualifiers import QT_TRANSLATE_NOOP

from . import govee
from .i18n import translate

# Machines reachable over Bluetooth, with the levers they expose.
MACHINES = {
    "skywalker-v2": {"manufacturer": "Skywalker", "model": "V2", "link": "Bluetooth",
                     "prefixes": ["TD5325A"], "levers": ["burner", "air", "drum"],
                     "start": [], # its drum is a lever, sent at connection with the air
                     "stop": ["OFF"], # stops burner, air and drum (link test 2026-10-13)
                     # Cooled first: the .aset's cooling button, then its levers as roasters.json sets them.
                     "cool": ["CLDN,ON"], "lever_commands": {"burner": "OT1", "air": "OT2", "drum": "OT3"}},
    "skywalker-v1": {"manufacturer": "Skywalker", "model": "V1", "link": "Bluetooth · Skycommand",
                     "prefixes": ["ESP32_Skycommand_BLE", "Skywalker-Trident"], "levers": ["burner", "air"],
                     # The drum only runs or stops: the box boots with it stopped, and stops it after 10 s silent.
                     "start": ["DRUM,100"],
                     # SkyCommand firmware (SkiBean): OFF zeroes heat, air, drum and cooling; COOL runs the cooling.
                     "stop": ["OFF"], "cool": ["COOL,100"], "lever_commands": {"burner": "OT1", "air": "OT2"}},
    # Same ESP32 box protocol as the V1 (Cubean firmware): drum on or off only, one temperature.
    "skywalker-cubean": {"manufacturer": "", "model": "Cubean", "link": "Bluetooth · Cubean",
                         "prefixes": ["CUBEAN_ESP32"], "levers": ["burner", "air"], "start": ["DRUM,100"],
                         "stop": ["OFF"], "cool": ["COOL,100"], "lever_commands": {"burner": "OT1", "air": "OT2"}},
}

# Boxes that keep heat, air and drum on when the link drops (docs/hardware.md): never said to have cut the burner.
KEEPS_HEAT = ["Skywalker-Trident", "CUBEAN_ESP32"]

# Shown greyed in the machine step, with the reason.
_NAME_UNKNOWN = QT_TRANSLATE_NOOP("tilauscope_devices", "Bluetooth name not known yet")
_NETWORK_LATER = QT_TRANSLATE_NOOP("tilauscope_devices", "network · later")
_USB_ONLY = QT_TRANSLATE_NOOP("tilauscope_devices", "USB only")
_NOT_YET = QT_TRANSLATE_NOOP("tilauscope_devices", "not supported yet")
UNAVAILABLE = [
    ("Santoker X3", _NAME_UNKNOWN),
    ("Kaleido M1 Pro", _NETWORK_LATER), ("Kaleido M2 Pro", _NETWORK_LATER),
    ("Kaleido M6 Pro", _NETWORK_LATER), ("Kaleido M10 Pro", _NETWORK_LATER),
    ("Aillio Bullet R1 V2", _USB_ONLY), ("Cormorant CR600e", _USB_ONLY),
    ("Cormorant CR600g", _USB_ONLY), ("Cormorant CR1200e", _USB_ONLY),
    ("Hottop KN-8828B-2K+", _USB_ONLY), ("Skywalker V1 Beast", _USB_ONLY),
    ("IKAWA Pro V3", _NOT_YET), ("Smola BC150", _NOT_YET),
    ("Smola BC300 Pro", _NOT_YET),
]

# Accessories, matched by advertised name prefix or by service UUID.
DEVICES = {
    "extractor": {"label": QT_TRANSLATE_NOOP("tilauscope_devices", "AirWave extractor"), "prefixes": ["AirWave "],
                  "uuids": ["000000e3-0000-1000-8000-00805f9b34fb"]}, # difluid.AirwaveUUID
    # TilauAmbient, or a Govee room sensor (govee.identify): one of them is the room probe
    "ambient": {"label": QT_TRANSLATE_NOOP("tilauscope_devices", "Room probe"), "prefixes": ["TLSCAM"], "uuids": []},
    "scale": {"label": QT_TRANSLATE_NOOP("tilauscope_devices", "Scale"), "uuids": ["00000ffe-0000-1000-8000-00805f9b34fb"],
              "prefixes": ["ACAIAS-P", "ACAIA", "LUNAR-", "PROCHBT", "PEARLS", "PEARL-", "CINCO",
                           "PYXIS", "UMBRA", "COSMO-10", "COSMO-100", "Decent Scale", "BOOKOO_SC"]},
    "colour": {"label": QT_TRANSLATE_NOOP("tilauscope_devices", "Colour meter"), "prefixes": ["RoastSee C1"],
               "uuids": ["000000e0-0000-1000-8000-00805f9b34fb"]},
    "water": {"label": QT_TRANSLATE_NOOP("tilauscope_devices", "Water activity meter"), "prefixes": ["RoastSee AquaGauge"], "uuids": []},
    # DiFluid CoffMeter M1: named as in DiFluid's app; its service is not published (moisturemeters, desktop)
    "moisture": {"label": QT_TRANSLATE_NOOP("tilauscope_devices", "Moisture & density meter"), "prefixes": ["CoffMeter M1"], "uuids": []},
    # Niimbot: B21 / B21S ("B21…"), B1 ("B1-…"), as the desktop's niimprint
    "printer": {"label": QT_TRANSLATE_NOOP("tilauscope_devices", "Label printer"), "prefixes": ["B21", "B1-"], "uuids": []},
}

# Recognised by name only, never used: "also nearby".
OTHERS = [
    ("Santoker (Cube)", "SANTOKER", "6e400001-b5a3-f393-e0a9-e50e24dcca9e"),
    ("Santoker R", "Santoker", "0000fff0-0000-1000-8000-00805f9b34fb"),
    ("IKAWA", "IKAWA", "c92a6046-6c8d-4116-9d1d-d20a8f6a245f"),
    ("ColorTrack", "ColorTrack", "713d0000-503e-4c75-ba94-3148f18d941e"),
    ("BlueDOT", "BlueDOT", None),
    ("Lebrew RoastSeeNEXT", "RoastSeeNEXT", "000000bb-0000-1000-8000-00805f9b34fb"),
]


def _hit(name: str, uuids: list[str], prefixes: list[str], wanted: list[str]) -> bool:
    folded = name.casefold()
    return (any(folded.startswith(p.casefold()) for p in prefixes)
            or any(u.casefold() in wanted for u in uuids))


def classify(name: str | None, uuids: list[str] | None = None) -> tuple[str, str] | None:
    """('machine'|'device'|'other', key) for an advertisement, or None."""
    name, uuids = name or "", [u.casefold() for u in (uuids or [])]
    for key, machine in MACHINES.items():
        if _hit(name, [], machine["prefixes"], []):
            return "machine", key
    if govee.identify(name):
        return "device", "ambient"
    # Names first, services after: DiFluid shares one service between products (the Omni's 00E0 is
    # the CoffMeter M1's too), so a device that names itself is never taken for another by its service.
    for key, device in DEVICES.items():
        if _hit(name, [], device["prefixes"], []):
            return "device", key
    for key, device in DEVICES.items():
        if _hit("", uuids, [], [u.casefold() for u in device["uuids"]]):
            return "device", key
    for label, prefix, uuid in OTHERS:
        if _hit(name, uuids, [prefix], [uuid.casefold()] if uuid else []):
            return "other", label
    return None


def keeps_heat(name: str) -> bool:
    """Whether the roaster linked under this advertised name goes on heating while the link is down."""
    return _hit(name, [], KEEPS_HEAT, [])


def export() -> dict:
    from .machine import burner_step # noqa: PLC0415 - machine.py reads this catalogue
    aw = storage_advisor.DEFAULT_THRESHOLDS # the desktop's storage zones, from the shared library
    return {"machines": {key: {**entry, "burner_step": burner_step(key)} for key, entry in MACHINES.items()},
            "unavailable": [[name, translate(*why)] for name, why in UNAVAILABLE],
            "devices": {k: {"label": translate(*d["label"])} for k, d in DEVICES.items()},
            "aw_zones": {"dry": aw.dry, "warn": aw.warn, "risk": aw.risk},
            "currencies": CURRENCIES,
            "colours": {"grain": display_colours.COLOR_GRAIN, "air": display_colours.COLOR_AIR,
                        "grain_rise": display_colours.COLOR_GRAIN_RISE, "air_rise": display_colours.COLOR_AIR_RISE,
                        "levers": display_colours.LEVER_COLOURS}}
