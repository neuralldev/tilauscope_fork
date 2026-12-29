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


"""Bluetooth green-bean moisture & density meter registry.

Each supported meter family is described once here. The Devices window detects
meters through this registry, and every screen that captures a moisture or a
density builds its driver through create_moisture_meter(). Adding a brand = one
driver module + one entry. Spec: wiki/Moisture-Meter-Manager-Spec.md.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, TYPE_CHECKING

if TYPE_CHECKING:
    from tilauscope.moisturemeters.base import MoistureMeter

_log: Final[logging.Logger] = logging.getLogger(__name__)
_logd: Final[logging.Logger] = logging.getLogger("tilau")

MODEL_SETTINGS_KEY: Final[str] = "tilauscope/moisture_meter_model"
ADDRESS_SETTINGS_KEY: Final[str] = "tilauscope/moisture_meter_address"
# The CoffMeter M1 encrypts its link; DiFluid publishes no SDK, so the key is not in TilauScope.
# The owner of an M1 reads it from the DiFluid app and pastes it here (32 hex chars). It is held in the
# keychain (tilau_secrets), never in the settings: those travel with an exported .aset and a backup.

# Name the M1 shows in DiFluid's CoffeeOS app (user manual); its Bluetooth
# advertisement is not documented yet, the candidate log catches another name.
M1_NAME_PREFIX: Final[str] = "CoffMeter M1"

# Name fragments that flag a nearby device as a possible moisture meter the
# registry does not recognise (diagnostic log only).
_CANDIDATE_HINTS: Final[tuple[str, ...]] = ("coffmeter", "difluid")


@dataclass(frozen=True)
class MoistureReading:
    moisture_pct: float | None    # % of the wet mass
    density_gl: float | None      # g/L
    temperature_c: float | None   # bean temperature, °C


@dataclass(frozen=True)
class MoistureMeterModel:
    key: str                        # stable, persisted under MODEL_SETTINGS_KEY
    name_prefixes: tuple[str, ...]  # advertised BLE name prefixes
    detect_uuid: str | None         # detection fallback when the name is missing or unknown
    factory: "Callable[[str], MoistureMeter]"   # address -> idle driver, connects on start()
    reads: bool = False             # the driver decodes a result; until then the scale's density stays offered


def _m1(address: str) -> "MoistureMeter":
    from tilauscope.moisturemeters.difluid_m1 import DifluidM1
    return DifluidM1(address)


MOISTURE_METER_MODELS: Final[tuple[MoistureMeterModel, ...]] = (
    MoistureMeterModel("difluid_m1", (M1_NAME_PREFIX,), None, _m1, reads=True),
)


def model_for_advertisement(name: str | None, service_uuids: list[str] | None) -> MoistureMeterModel | None:
    """The registered model matching an advertisement: name prefix first, then service UUID."""
    if name:
        for m in MOISTURE_METER_MODELS:
            if any(name.startswith(p) for p in m.name_prefixes):
                return m
    uuids = {u.casefold() for u in (service_uuids or [])}
    for m in MOISTURE_METER_MODELS:
        if m.detect_uuid is not None and m.detect_uuid.casefold() in uuids:
            return m
    return None


def match_rule(model: MoistureMeterModel, name: str | None) -> str:
    """Which rule matched, for the detection log: 'prefix' or 'service'."""
    if name and any(name.startswith(p) for p in model.name_prefixes):
        return "prefix"
    return "service"


def is_moisture_meter_candidate(name: str | None) -> bool:
    """True for a device whose name hints at a moisture meter (unrecognised-candidate log)."""
    low = (name or "").casefold()
    return any(h in low for h in _CANDIDATE_HINTS)


def model_by_key(key: str | None) -> MoistureMeterModel | None:
    return next((m for m in MOISTURE_METER_MODELS if m.key == key), None)


def all_prefixes() -> tuple[str, ...]:
    return tuple(p for m in MOISTURE_METER_MODELS for p in m.name_prefixes)


def configured_model_key() -> str | None:
    """The model of the configured meter; None when no meter was ever configured."""
    from PyQt6.QtCore import QSettings
    return QSettings().value(MODEL_SETTINGS_KEY, "", type=str) or None


def configured_address() -> str | None:
    from PyQt6.QtCore import QSettings
    return QSettings().value(ADDRESS_SETTINGS_KEY, "", type=str) or None


def store(key: str | None, address: str | None) -> None:
    """Persist the configured meter; None for either forgets it."""
    from PyQt6.QtCore import QSettings
    s = QSettings()
    if key and address:
        s.setValue(MODEL_SETTINGS_KEY, key)
        s.setValue(ADDRESS_SETTINGS_KEY, address)
    else:
        s.remove(MODEL_SETTINGS_KEY)
        s.remove(ADDRESS_SETTINGS_KEY)


def is_configured() -> bool:
    """A registered model and an address are stored: screens show the meter, else the scale."""
    return model_by_key(configured_model_key()) is not None and configured_address() is not None


def key_format_ok(hex_text: str | None) -> bool:
    """A paste is a usable key only as 32 hex characters (AES-128), spaces ignored."""
    cleaned = "".join((hex_text or "").split())
    if len(cleaned) != 32:
        return False
    try:
        bytes.fromhex(cleaned)
    except ValueError:
        return False
    return True


def configured_key() -> bytes | None:
    """The 16-byte key for the configured meter, or None when none was pasted or it is malformed."""
    hex_text = key_hex()
    return bytes.fromhex("".join(hex_text.split())) if key_format_ok(hex_text) else None


def key_hex() -> str:
    """The stored key text as the user pasted it (for the settings field)."""
    from tilauscope.tilau_secrets import get_secret, moisture_account
    return get_secret(moisture_account())


def store_key(hex_text: str | None) -> None:
    from tilauscope.tilau_secrets import moisture_account, set_secret
    cleaned = "".join((hex_text or "").split())
    if cleaned != key_hex():
        set_secret(moisture_account(), cleaned)   # an empty key is deleted


def can_read() -> bool:
    """The configured meter can decode a measurement: detected, saved, and its key is set.
    The capture screens offer it in place of the scale only then; otherwise the scale stands in."""
    m = model_by_key(configured_model_key())
    return (m is not None and m.reads and configured_address() is not None
            and configured_key() is not None)


def create_moisture_meter(key: str | None, address: str) -> "MoistureMeter | None":
    """Build the idle driver of a moisture meter model (start() connects it); None for an unknown key."""
    m = model_by_key(key)
    if m is None:
        _log.warning("moisturemeters: no driver for model key %s", key)
        return None
    _logd.debug("[%s] create_moisture_meter address=%s", m.key, address)
    return m.factory(address)
