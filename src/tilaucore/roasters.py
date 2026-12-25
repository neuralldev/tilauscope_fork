# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

# ABOUT
# Beancave

"""The roasters of roasters.json and the plan's flat view of one (RoasterContext),
shared by both apps; read without mashumaro, with the reader of `tilaucore.beans`."""

from pathlib import Path
from enum import StrEnum, auto
from dataclasses import dataclass, field
import json
import math
import platform
from tilaucore.beans import from_dict
from tilaucore.data_files import ROASTERS_JSON
from tilaucore.roast_levels import ARRIVAL_UNCERTAINTY_DEFAULT_C
from typing import Final
import logging
_logd: Final[logging.Logger] = logging.getLogger('tilau')
_IS_WINDOWS: Final[bool] = platform.system() == "Windows"

LEGACY_ROASTER_NAMES: Final[dict[str, str]] = {
    'Cormorant': 'Cormorant CR600g',
    'Kaleido Serial': 'Kaleido M6 Pro',
    'Skywalker Series - Delta': 'Skywalker V1',
    'ITOP Skywalker V1': 'Skywalker V1',
    'Skywalker Delta': 'Skywalker V2',
    'ITOP Cyberroaster': 'Skywalker V2',
    'Cyberroaster': 'Skywalker V2',
}

# Matched on the lower-cased label: these names are typed by hand and arrive
# from old profiles in whatever capitalisation they were saved with, and a
# machine that fails to resolve loses its probe corrections in silence.
_LEGACY_ROASTER_NAMES_CI: Final[dict[str, str]] = {
    k.lower(): v for k, v in LEGACY_ROASTER_NAMES.items()}


def roaster_display_name(manufacturer: str, model: str) -> str:
    """The roaster's name as the apps show and save it: maker then model, or the model alone when it has no maker
    shown (the Cubean)."""
    return " ".join(part for part in (manufacturer, model) if part)


def canonical_roaster_name(name: str) -> str:
    """Normalize known legacy Artisan labels to a roasters.json display name."""
    stripped = name.strip()
    return _LEGACY_ROASTER_NAMES_CI.get(stripped.lower(), stripped)


def _alnum_key(value: object) -> str:
    return "".join(ch for ch in str(value or "").casefold() if ch.isalnum())


_LEGACY_IDENTITY_KEYS: Final[dict[str, str]] = {
    _alnum_key(k): _alnum_key(v) for k, v in LEGACY_ROASTER_NAMES.items()}


def roaster_identity_key(value: object) -> str:
    """Case-folded alphanumeric machine key, legacy names resolved.

    Accepts a label or a key already in this form, so state learned under a
    machine's former name resolves to its current one."""
    key = _alnum_key(value)
    return _LEGACY_IDENTITY_KEYS.get(key, key)

class HeatingType(StrEnum):
    GAS = auto()
    ELECTRIC = auto()
    INFRARED = auto()
    INDUCTION = auto()
    HYBRID = auto()
    WOOD = auto()
    COAL = auto()


class RoasterTechnology(StrEnum):
    CONDUCTION = auto()
    CONVECTION = auto()
    RADIATION = auto()
    HYBRID = auto()

class RoasterType(StrEnum):
    DRUM = auto()
    FLUID_BED = auto()
    SPINNING_DRUM = auto()
    RECIRCULATING_FLUID_BED = auto()
    TANGENTIAL = auto()
    SAMPLE_ROASTER = auto()
    SHOP_ROASTER = auto()
    INDUSTRIAL = auto()


class DrumMaterial(StrEnum):
    CAST_IRON = auto()
    STAINLESS_STEEL = auto()
    CARBON_STEEL = auto()
    CERAMIC_COATED = auto()
    MIXED = auto()
    GLASS = auto()

class DrumDesign(StrEnum):
    SOLID = auto()
    PERFORATED = auto()
    HYBRID = auto()


class AirflowControlType(StrEnum):
    NONE = auto()
    STEPPED = auto()
    VARIABLE = auto()
    CLOSED_LOOP = auto()

class BurnerControlType(StrEnum):
    NONE = auto()
    STEPPED = auto()
    VARIABLE = auto()
    PID = auto()
    PWM = auto()


class CoolingSystemType(StrEnum):
    INTERNAL_TRAY = auto()
    EXTERNAL_COOLER = auto()
    VACUUM = auto()
    WATER_QUENCH = auto()
    NONE = auto()

class ProbeType(StrEnum):
    THERMOCOUPLE_K = auto()
    THERMOCOUPLE_J = auto()
    RTD_PT100 = auto()
    INFRARED = auto()
    OPTICAL = auto()


class ProbePlacement(StrEnum):
    BEAN_MASS = auto()
    EXHAUST = auto()
    INLET = auto()
    DRUM_WALL = auto()
    ENVIRONMENT = auto()
    COOLING_TRAY = auto()

class PowerUnit(StrEnum):
    WATT = auto()
    KILOWATT = auto()
    BTU = auto()


class PressureControlType(StrEnum):
    NONE = auto()
    MANUAL = auto()
    ELECTRONIC = auto()

class DataInterfaceType(StrEnum):
    USB = auto()
    SERIAL = auto()
    MODBUS = auto()
    BLUETOOTH = auto()
    WIFI = auto()
    MQTT = auto()
    ETHERNET = auto()


class RoastControlMode(StrEnum):
    MANUAL = auto()
    ASSISTED = auto()
    PID = auto()
    PROFILE_REPLAY = auto()
    AI_ASSISTED = auto()


class VoltageType(StrEnum):
    SINGLE_PHASE = auto()
    THREE_PHASE = auto()

class BeanDischargeType(StrEnum):
    FRONT = auto()
    SIDE = auto()
    AUTOMATIC = auto()


class AgitationType(StrEnum):
    DRUM_ROTATION = auto()
    STIRRER = auto()
    AIR_ONLY = auto()
    HYBRID = auto()

# ============================================================
# SENSOR MODELS
# ============================================================

@dataclass(slots=True)
class TemperatureProbe:
    name: str
    probe_type: ProbeType
    placement: ProbePlacement

    diameter_mm: float | None = None
    response_time_ms: int | None = None
    isolated_ground: bool = False

@dataclass(slots=True)
class ArtisanSetup:
    """One way to link the roaster: the bundled Artisan preset it loads."""
    link: str                       # usb | bluetooth | network | probes
    preset: str                     # path under includes/Machines
    ble_prefix: str | None = None   # advertised name that selects this link
    ble_aliases: list[str] = field(default_factory=list)   # other names a box of this link advertises
    read_only: bool = False         # measurement only, the roaster takes no command
    label: str | None = None        # wizard card title naming the add-on box (English, translated by the wizard)
    hint: str | None = None         # wizard card line under the label
    built_in: bool = False          # the roaster's own module: no box to plug in

@dataclass(slots=True)
class OpticalSensor:
    supports_agtron: bool = False
    supports_rate_of_color: bool = False
    supports_crack_detection: bool = False

# ============================================================
# CONTROL CAPABILITIES
# ============================================================

@dataclass(slots=True)
class PhysicalRange:
    """
    Maps a 0-100% control percentage to a human-readable physical value.

    For display only (PDF plan, coaching hints).  The internal control
    pipeline always operates in percent — this struct is never used for
    calculations.

    Examples
    --------
    Cormorant CR600e heater : min=0, max=2400, step=100, unit="W"
      → pct_to_label(75) = "75% (1800 W)"
    Cormorant CR600e drum   : min=0, max=12,   step=0.5, unit="V"
      → pct_to_label(50) = "50% (6.0 V)"
    """
    min_physical: float
    max_physical: float
    unit: str
    step_physical: float | None = None   # None = linear interpolation, no snap

    def pct_to_label(self, pct: float) -> str:
        """Return '75%' or '75% (1800 W)' depending on available data."""
        pct_str = f"{pct:.0f}%"
        span = self.max_physical - self.min_physical
        if span <= 0.0:
            return pct_str
        raw = self.min_physical + (pct / 100.0) * span
        if self.step_physical and self.step_physical > 0.0:
            raw = round(raw / self.step_physical) * self.step_physical
        raw = max(self.min_physical, min(self.max_physical, raw))
        # Format: drop trailing zeros for floats; integer display when step ≥ 1
        if self.step_physical is not None and self.step_physical >= 1.0:
            phys_str = f"{raw:.0f}"
        else:
            phys_str = f"{raw:.4g}"
        return f"{pct_str} ({phys_str} {self.unit})"


@dataclass(slots=True)
class HeatingControl:
    control_type: BurnerControlType

    min_power_percent: float = 0.0
    max_power_percent: float = 100.0
    power_resolution_percent: float = 1.0

    # Optional physical mapping for display (PDF, coaching)
    physical_range: PhysicalRange | None = None


@dataclass(slots=True)
class AirflowControl:
    control_type: AirflowControlType

    min_airflow_percent: float = 0.0
    max_airflow_percent: float = 100.0
    airflow_resolution_percent: float = 1.0

    supports_negative_pressure_tracking: bool = False
    supports_closed_loop_exhaust: bool = False

    # Air path at the bean inlet: "push" = pressurised inlet (fan upstream),
    # "pull" = rear suction near the exhaust (airflow coupled with extraction).
    inlet_air_mode: str = "push"
    has_heater_control:  bool = True
    has_airflow_control: bool = True
    # Optional physical mapping for display (PDF, coaching)
    physical_range: PhysicalRange | None = None


@dataclass(slots=True)
class DrumControl:
    variable_speed: bool = False

    min_rpm: float | None = None
    max_rpm: float | None = None
    rpm_resolution: float | None = None
    min_rpm_setting: float | None = None
    step_rpm_setting: float | None = None

    # True = drum ramps speed progressively on a setting change. False
    # (default) = abrupt jump — drum must not be touched mid-roast.
    smooth_speed_transition: bool = False

    # Optional physical mapping for display (PDF, coaching)
    # e.g. Cormorant drum knob: 0–12 V, step 0.5 V
    physical_range: PhysicalRange | None = None


@dataclass(slots=True)
class CoolingSettings:
    """Levers set when the beans drop, and the BT under which the cooling ends (COOL END).
    A lever left None is not touched. The extractor is set only when one is present."""
    burner_pct: float = 0.0
    air_pct: float | None = None
    drum_pct: float | None = None
    extractor_pct: float | None = None
    extractor_mode: str | None = None   # the extractor's mode while cooling, e.g. AirWave "FAN"
    end_below_c: float | None = None

# ============================================================
# ENVIRONMENT / INSTALLATION
# ============================================================

@dataclass(slots=True)
class ElectricalSpecification:
    voltage: int| None = None
    phase_type: VoltageType = VoltageType.SINGLE_PHASE
    frequency_hz: int| None = None
    max_power_draw_kw: float | None = None
    # Shape of the heater command against power, P = rated × (u/100)^exponent,
    # used only to ESTIMATE energy when no meter reads it. None = linear.
    heater_power_exponent: float | None = None
    # Measured mean power per heater command, [[%, W], ...] ascending, taken
    # between CHARGE and DROP. Wins over the exponent when present.
    heater_power_curve: list[list[float]] | None = None

@dataclass(slots=True)
class GasSpecification:
    gas_type: str | None = None
    pressure_control: PressureControlType = PressureControlType.NONE

    nominal_consumption_kw: float | None = None

# ============================================================
# CORE ROASTER MODEL
# ============================================================

@dataclass(slots=True)
class Roaster:
    # --------------------------------------------------------
    # Identity
    # --------------------------------------------------------
    manufacturer: str
    model: str

    # --------------------------------------------------------
    # Classification
    # --------------------------------------------------------
    roaster_type: RoasterType
    heating_type: HeatingType
    technology: list[RoasterTechnology]

    # --------------------------------------------------------
    # Capacity
    # --------------------------------------------------------
    batch_capacity_min_g: int
    batch_capacity_max_g: int
    optimal_batch_capacity_g: int | None = None

    # --------------------------------------------------------
    # Drum / Bean Movement
    # --------------------------------------------------------
    agitation_type: AgitationType = AgitationType.DRUM_ROTATION

    drum_material: DrumMaterial | None = None
    drum_design: DrumDesign | None = None

    # --------------------------------------------------------
    # Thermal Characteristics
    # --------------------------------------------------------
    thermal_mass_index: float | None = None
    heat_retention_index: float | None = None
    airflow_dependency_index: float | None = None
    dev_thermal_inertia_factor: float | None = None   # 0.0–1.0; lower = faster response

    # Typical post-TP RoR reference (°C/min), not a physical ceiling.
    peak_ror_reference_c: float | None = None
    # Temporary read compatibility for older roaster JSON.
    peak_ror_ceiling_c: float | None = None

    ## Heater ceiling: hardware limit, not a style choice; the plan must
    ## never target above it. None (default) → RoasterContext falls back to 100.0.
    heater_max_pct: float | None = None
    ## Above this in development the outside of the bean darkens too fast.
    dev_heater_max_pct: float | None = None
    # Machine-specific guidance thresholds; neither clamps a plan.
    heater_support_threshold_pct: float | None = None
    heater_caution_pct: float | None = None

    # Empirical geometric fallback for a reference curve. It is not a
    # stable physical machine signature.
    maillard_ror_decay: float | None = None

    ## Values of the machine the plan, its alarms, the preheat and the tablet's
    ## simulation read (audit 2026-11-21, P4-44). None → the "defaults" block of
    ## roasters.json (MACHINE_DEFAULT_KEYS), measured on the Skywalker V2.
    ambient_dry_min_per_10k: float | None = None
    ambient_dry_reference_g: float | None = None
    charge_neutral_c: float | None = None
    charge_process_offset_c: dict[str, float] | None = None
    charge_ceiling_by_process_c: dict[str, float] | None = None
    charge_floor_c: float | None = None
    charge_modulation_max_c: float | None = None
    plan_model_version: str | None = None
    plan_alarms: dict[str, float] | None = None
    lever_response: dict | None = None
    cooling_air_pct: float | None = None   # air and extractor of a cooling with no cooling block (PID autotune)
    extractor_by_phase: dict[str, list] | None = None   # speed (%) and mode in drying, Maillard, development
    roast_styles: dict[str, dict] | None = None   # another hand the plan can replay (roast_style.py)

    ## Time rule of this roaster model (RoastPlan-Timing-Review-2026-10-29):
    ## drying = base + per_load × (charge / optimal batch), in minutes, and
    ## Maillard = maillard_time_base_min + maillard_per_drying × drying — the
    ## Maillard carries the drying's momentum, the development (set by the
    ## target level, so a darker roast spends its extra time there) does not
    ## enter it. None → the plan keeps deducing the
    ## durations from its RoR envelope.
    drying_time_base_min: float | None = None
    drying_time_per_load_min: float | None = None
    maillard_time_base_min: float | None = None
    maillard_per_drying: float | None = None
    ## Mean drying RoR over the post-TP peak, measured on this model: the peak
    ## the plan prints is the consequence of the drying it plans.
    dry_ror_mean_to_peak: float | None = None
    ## Turning-point dip, 1 − TP/charge = base + per_load × (charge / optimal
    ## batch), measured on this model. None → the plan's built-in table.
    tp_dip_share_base: float | None = None
    tp_dip_share_per_load: float | None = None
    ## Ground minus whole-bean Agtron on this model: a roast measured whole only
    ## is placed at its estimated ground colour. None → no estimate (0).
    whole_to_ground_agtron_offset: float | None = None
    ## Auto DROP on this model (tilaucore.milestones.drop_index): BT this far under
    ## its peak, which comes this long after the beans left (the probe in the hot
    ## drum). None → the shared defaults.
    drop_fall_c: float | None = None
    drop_probe_lag_s: float | None = None

    ## Continuous hot time the element takes in one go, and the temperature
    ## above which it counts. Protects the thermal cut-out during a bench
    ## session; a plate value, not a measurement.
    hot_above_c: float | None = None
    max_continuous_hot_minutes: float | None = None

    # --------------------------------------------------------
    # Preheat PID Learning Model Kernel
    # --------------------------------------------------------
    # "triangular" = linear decay (FIR/fast roasters); "gaussian" = smooth
    # decay (inertia roasters).
    thermal_model_kernel: str = "triangular"
    ## Gaussian sigma parameter (only used if kernel="gaussian")
    thermal_model_sigma: float = 1.0

    # --------------------------------------------------------
    # Controls
    # --------------------------------------------------------
    heating_control: HeatingControl | None = None
    airflow_control: AirflowControl | None = None
    drum_control: DrumControl | None = None

    roast_control_mode: RoastControlMode = RoastControlMode.MANUAL

    # --------------------------------------------------------
    # Cooling
    # --------------------------------------------------------
    cooling_system: CoolingSystemType = CoolingSystemType.INTERNAL_TRAY
    ## None = not declared: only the burner is cut at drop.
    cooling: CoolingSettings | None = None

    # --------------------------------------------------------
    # Sensors
    # --------------------------------------------------------
    temperature_probes: list[TemperatureProbe] = field(default_factory=list)
    # None means undocumented, not absent. Optional probes can be declared here.
    has_et_probe: bool | None = None
    # The oldest version accepted from its Bluetooth box; None = nothing to check.
    box_min_version: str | None = None

    optical_sensor: OpticalSensor | None = None

    # --------------------------------------------------------
    # Connectivity
    # --------------------------------------------------------
    supported_interfaces: list[DataInterfaceType] = field(default_factory=list)

    artisan_compatible: bool = False
    artisan_setups: list[ArtisanSetup] = field(default_factory=list)

    # --------------------------------------------------------
    # Installation
    # --------------------------------------------------------
    electrical_specification: ElectricalSpecification | None = None
    gas_specification: GasSpecification | None = None

    # --------------------------------------------------------
    # Mechanical
    # --------------------------------------------------------
    bean_discharge_type: BeanDischargeType | None = None

    weight_kg: float | None = None
    width_mm: int | None = None
    depth_mm: int | None = None
    height_mm: int | None = None

    # --------------------------------------------------------
    # Roast Planning Variables
    # --------------------------------------------------------
    supports_preheat_profiles: bool = False
    supports_auto_charge_temperature: bool = False
    supports_auto_gas_events: bool = False
    supports_auto_airflow_events: bool = False
    supports_profile_replay: bool = False

    # Burner step-response lag (s): time from a heater slider change to
    # roughly half its effect on RoR, measured on the historical corpus
    # (tools/bench/bench_slider_response.py). None = no bench data yet;
    # RoastSetupDialog then falls back to the operator's last QSettings value.
    burner_reaction_time_s: float | None = None

    # Explicit JSON field so the plan generator never has to guess from
    # manufacturer/model strings. True = FIR/NIR/infrared heater technology.
    is_radiant_electric: bool = False

    # --------------------------------------------------------
    # Calibration / Offset
    # --------------------------------------------------------
    bean_temperature_offset_c: list[float] = field(default_factory=lambda: [0.0]*4)
    environmental_temperature_offset_c: list[float] = field(default_factory=lambda: [0.0]*4)
    # What the arrival reading is worth on this machine (°C). Home roasters are
    # built from low-cost parts, not laboratory instruments, so a roast level
    # read from the drop temperature is only ever resolved to about this much;
    # anything closer than that to a neighbouring level is a coin toss and the
    # coach says so. None = the shared default.
    arrival_uncertainty_c: float | None = None
    # Stable slug matched against the device's handshake ROASTER_ID field,
    # e.g. "skywalker-v2". Optional — falls back to manufacturer/model
    # matching (see RoasterManager.get_by_roaster_id).
    roaster_id: str | None = None

    # --------------------------------------------------------
    # Notes
    # --------------------------------------------------------
    notes: str | None = None

    thermal_response_speed: float = 0.0


# ============================================================
# ROASTER CONTEXT  — flat, plan-friendly view of a Roaster
# ============================================================

## The machine values a roaster may declare, and their common default in the
## "defaults" block of roasters.json (audit 2026-11-21, P4-44: nothing of one
## machine in the code). A roaster that declares none reads those defaults.
MACHINE_DEFAULT_KEYS: Final[tuple[str, ...]] = (
    "ambient_dry_min_per_10k", "ambient_dry_reference_g", "charge_neutral_c", "charge_process_offset_c",
    "charge_ceiling_by_process_c", "charge_floor_c", "charge_modulation_max_c", "plan_model_version",
    "preheat_max_burner_pct", "plan_alarms", "lever_response", "cooling_air_pct",
    "extractor_by_phase")


def _roaster_entries(data: "list | dict") -> list:
    """The roasters of a roasters.json: {"defaults", "roasters"}, or the older bare list."""
    return data if isinstance(data, list) else list(data.get("roasters") or [])


_defaults_cache: "dict | None" = None


def machine_defaults() -> dict:
    """roasters.json's "defaults" block, read once. Raises if a key is missing: a
    default no file states is a value of one machine written in the code again."""
    global _defaults_cache  # noqa: PLW0603  # read once per process
    if _defaults_cache is None:
        with ROASTERS_JSON.open("r", encoding="utf-8-sig" if _IS_WINDOWS else "utf-8") as f:
            data = json.load(f)
        block = data.get("defaults", {}) if isinstance(data, dict) else {}
        missing = [key for key in MACHINE_DEFAULT_KEYS if key not in block]
        if missing:
            raise KeyError(f"roasters.json defaults lack {missing}")
        _defaults_cache = {key: block[key] for key in MACHINE_DEFAULT_KEYS}
    return _defaults_cache


def machine_value(ctx: "RoasterContext | None", key: str):
    """A machine value of MACHINE_DEFAULT_KEYS: the roaster's, else roasters.json's default."""
    value = getattr(ctx, key, None) if ctx is not None else None
    return value if value is not None else machine_defaults()[key]


@dataclass
class RoasterContext:
    """
    Flat, plan-friendly projection of a Roaster object.

    All values are guaranteed non-None with safe defaults so the
    plan generator never has to do None-checks inline.

    Usage::

        ctx = roaster_manager.get_roast_context()
        rpm_pct = ctx.rpm_to_percent(55.0)
    """

    display_name: str

    # ── Capacity ─────────────────────────────────────────────
    batch_min_g: int
    batch_max_g: int
    batch_optimal_g: int          # = max if not specified

    # ── Thermal indices ──────────────────────────────────────
    thermal_mass_index: float     # 0.0 – 1.0
    heat_retention_index: float   # 0.0 – 1.0
    airflow_dependency_index: float  # 0.0 – 1.0
    thermal_response_speed: float    # 0.0 – 1.0
    dev_thermal_inertia_factor: float  # 0.0 – 1.0 (lower = faster response)
    # Typical post-TP peak RoR reference (°C/min).
    peak_ror_reference_c: float

    # ── Heater ───────────────────────────────────────────────
    is_radiant_electric: bool        # replaces string-match is_fir_nir
    airflow_resolution_pct: float    # step size for rounding airflow values

    # ── Drum ─────────────────────────────────────────────────
    drum_variable_speed: bool
    drum_min_rpm: float
    drum_max_rpm: float
    drum_step_rpm: float             # minimum settable step
    drum_min_setting: float  # machine minimum % (e.g. 40%)

    # ── Probe offsets (indexed: 0=charge, 1=dry, 2=fc, 3=drop) ─
    bt_offsets: list[float]          # bean temperature offsets per phase
    arrival_uncertainty_c: float     # what a level read from the arrival is worth (°C)

    # ── Capability flags ─────────────────────────────────────
    supports_preheat_profiles: bool
    supports_profile_replay: bool

    # ── Agitation ────────────────────────────────────────────
    agitation_type: AgitationType

    # ── Air path ─────────────────────────────────────────────
    # "push" (pressurised inlet) or "pull" (rear suction near exhaust). On a
    # pull machine, drum airflow and extraction are physically coupled.
    inlet_air_mode: str = "push"

    # ── Heater resolution ────────────────────────────────────
    heater_resolution_pct: float = 1.0  # step size for rounding heater values
    ## Heater ceiling: hardware limit, not a style choice — see
    ## Roaster.heater_max_pct. 100.0 = no declared ceiling.
    heater_max_pct: float = 100.0
    dev_heater_max_pct: float = 100.0
    ## Time rule, TP dip and colour estimate — see the Roaster fields of the
    ## same names. None = not declared for this model.
    drying_time_base_min: float | None = None
    drying_time_per_load_min: float | None = None
    maillard_time_base_min: float | None = None
    maillard_per_drying: float | None = None
    dry_ror_mean_to_peak: float | None = None
    tp_dip_share_base: float | None = None
    tp_dip_share_per_load: float | None = None
    whole_to_ground_agtron_offset: float = 0.0
    drop_fall_c: float | None = None
    drop_probe_lag_s: float | None = None
    heater_support_threshold_pct: "float | None" = None
    heater_caution_pct: "float | None" = None

    ## Maillard RoR decay exponent — see Roaster.maillard_ror_decay.
    ## 2.0 = default (low-inertia radiant electric machines).
    maillard_ror_decay: float = 2.0
    hot_above_c: float = 150.0
    max_continuous_hot_minutes: float = 30.0

    # see comment in the Drum block above — populated by from_roaster
    # from DrumControl.smooth_speed_transition (safe default: locked).
    drum_midroast_locked: bool = True

    # ── Physical ranges (optional, display-only) ─────────────
    # None when the roaster has no known physical mapping for that control.
    heater_physical: "PhysicalRange | None" = None
    airflow_physical: "PhysicalRange | None" = None
    drum_physical: "PhysicalRange | None" = None

    # ── Capability flags (UI gating) ─────────────────────────
    has_heater_control:  bool = True
    has_airflow_control: bool = True

    has_et_probe: bool | None = None
    box_min_version: str | None = None

    # None = no bench-measured value for this roaster (see Roaster.burner_reaction_time_s).
    burner_reaction_time_s: "float | None" = None

    # Cooling at drop (Roaster.cooling); None = only the burner is cut.
    cooling: "CoolingSettings | None" = None

    # The machine values of MACHINE_DEFAULT_KEYS, resolved by from_roaster (the
    # roaster's own, else roasters.json's defaults). Read them through
    # machine_value(), which also answers without a roaster context.
    ambient_dry_min_per_10k: "float | None" = None
    ambient_dry_reference_g: "float | None" = None
    charge_neutral_c: "float | None" = None
    charge_process_offset_c: "dict[str, float] | None" = None
    charge_ceiling_by_process_c: "dict[str, float] | None" = None
    charge_floor_c: "float | None" = None
    charge_modulation_max_c: "float | None" = None
    plan_model_version: "str | None" = None
    plan_alarms: "dict[str, float] | None" = None
    lever_response: "dict | None" = None
    cooling_air_pct: float | None = None
    extractor_by_phase: "dict[str, list] | None" = None
    roast_styles: "dict[str, dict] | None" = None   # Roaster.roast_styles; None = no style on this machine
    preheat_max_burner_pct: "float | None" = None   # the declared heater_max_pct, else the default

    @classmethod
    def from_roaster(cls, roaster: "Roaster") -> "RoasterContext":
        """Build a RoasterContext from a Roaster dataclass instance."""

        # --- drum rpm bounds ---
        dc = roaster.drum_control
        if dc and dc.variable_speed and dc.min_rpm is not None and dc.max_rpm is not None:
            drum_min   = float(dc.min_rpm)
            drum_max   = float(dc.max_rpm)
            drum_step  = float(dc.step_rpm_setting) if dc.step_rpm_setting is not None else 1.0
            drum_min_set = float(dc.min_rpm_setting or 0.0) # if no prom value given assume 0
        else:
            # Fixed-speed or unknown: use sentinel values that disable rpm conversion
            drum_min   = 0.0
            drum_max   = 0.0
            drum_step  = 1.0
            drum_min_set = 0.0

        # --- airflow resolution ---
        ac = roaster.airflow_control
        airflow_res = float(ac.airflow_resolution_percent) if ac else 5.0

        hc = roaster.heating_control
        # No trailing commas here: they turned these flags into always-truthy
        # 1-tuples, defeating every `if ctx.has_heater_control` gate downstream.
        has_heater_control  = hc is not None and hc.control_type != BurnerControlType.NONE
        has_airflow_control = ac is not None and ac.control_type != AirflowControlType.NONE
        heater_res = float(hc.power_resolution_percent) if hc else 1.0

        return cls(
            display_name             = roaster_display_name(roaster.manufacturer, roaster.model),
            batch_min_g              = roaster.batch_capacity_min_g,
            batch_max_g              = roaster.batch_capacity_max_g,
            batch_optimal_g          = roaster.optimal_batch_capacity_g or roaster.batch_capacity_max_g,
            thermal_mass_index       = roaster.thermal_mass_index       or 0.65,
            heat_retention_index     = roaster.heat_retention_index     or 0.65,
            airflow_dependency_index = roaster.airflow_dependency_index or 0.65,
            thermal_response_speed   = roaster.thermal_response_speed   or 0.70,
            is_radiant_electric      = roaster.is_radiant_electric,
            airflow_resolution_pct   = airflow_res,
            heater_resolution_pct    = heater_res,
            heater_max_pct           = (roaster.heater_max_pct
                                        if roaster.heater_max_pct is not None else 100.0),
            dev_heater_max_pct       = (roaster.dev_heater_max_pct
                                        if roaster.dev_heater_max_pct is not None else 100.0),
            heater_support_threshold_pct = roaster.heater_support_threshold_pct,
            heater_caution_pct       = roaster.heater_caution_pct,
            maillard_ror_decay       = (roaster.maillard_ror_decay
                                        if roaster.maillard_ror_decay is not None else 2.0),
            drying_time_base_min     = roaster.drying_time_base_min,
            drying_time_per_load_min = roaster.drying_time_per_load_min,
            maillard_time_base_min   = roaster.maillard_time_base_min,
            maillard_per_drying      = roaster.maillard_per_drying,
            dry_ror_mean_to_peak     = roaster.dry_ror_mean_to_peak,
            tp_dip_share_base        = roaster.tp_dip_share_base,
            tp_dip_share_per_load    = roaster.tp_dip_share_per_load,
            whole_to_ground_agtron_offset = (roaster.whole_to_ground_agtron_offset
                                             if roaster.whole_to_ground_agtron_offset is not None
                                             else 0.0),
            drop_fall_c              = roaster.drop_fall_c,
            drop_probe_lag_s         = roaster.drop_probe_lag_s,
            hot_above_c              = (roaster.hot_above_c
                                        if roaster.hot_above_c is not None else 150.0),
            max_continuous_hot_minutes = (roaster.max_continuous_hot_minutes
                                        if roaster.max_continuous_hot_minutes is not None else 30.0),
            drum_variable_speed      = dc.variable_speed if dc else False,
            drum_min_rpm             = drum_min,
            drum_max_rpm             = drum_max,
            drum_step_rpm            = drum_step,
            bt_offsets               = list(roaster.bean_temperature_offset_c),
            arrival_uncertainty_c    = (roaster.arrival_uncertainty_c
                                        if roaster.arrival_uncertainty_c is not None
                                        else ARRIVAL_UNCERTAINTY_DEFAULT_C),
            supports_preheat_profiles= roaster.supports_preheat_profiles,
            supports_profile_replay  = roaster.supports_profile_replay,
            agitation_type           = roaster.agitation_type,
            drum_min_setting         = drum_min_set,
            inlet_air_mode           = (ac.inlet_air_mode if ac else "push"),
            dev_thermal_inertia_factor = (roaster.dev_thermal_inertia_factor
                                         if roaster.dev_thermal_inertia_factor is not None else 0.8),
            peak_ror_reference_c       = (roaster.peak_ror_reference_c
                                         if roaster.peak_ror_reference_c is not None
                                         else (roaster.peak_ror_ceiling_c
                                               if roaster.peak_ror_ceiling_c is not None else 21.0)),
            has_heater_control       = has_heater_control,
            has_airflow_control      = has_airflow_control,
            box_min_version          = roaster.box_min_version,
            has_et_probe             = (roaster.has_et_probe if roaster.has_et_probe is not None
                                        else (any(p.name.upper() == 'ET' or p.placement in {
                                            ProbePlacement.ENVIRONMENT, ProbePlacement.EXHAUST,
                                            ProbePlacement.INLET, ProbePlacement.DRUM_WALL,
                                        } for p in roaster.temperature_probes)
                                              if roaster.temperature_probes else None)),
            heater_physical          = hc.physical_range if hc else None,
            airflow_physical         = ac.physical_range if ac else None,
            drum_physical            = dc.physical_range if dc else None,
            # locked unless the drum declares progressive speed ramps
            drum_midroast_locked     = not (dc is not None and dc.variable_speed
                                            and getattr(dc, 'smooth_speed_transition', False)),
            burner_reaction_time_s   = roaster.burner_reaction_time_s,
            cooling                  = roaster.cooling,
            roast_styles             = roaster.roast_styles,
            preheat_max_burner_pct   = (roaster.heater_max_pct if roaster.heater_max_pct is not None
                                        else machine_defaults()["preheat_max_burner_pct"]),
            **{key: (getattr(roaster, key) if getattr(roaster, key) is not None else machine_defaults()[key])
               for key in MACHINE_DEFAULT_KEYS if key != "preheat_max_burner_pct"},
        )

    # ── helpers ──────────────────────────────────────────────

    def pct_to_heater_label(self, pct: float) -> str:
        """'75%' or '75% (1800 W)' depending on heater_physical availability."""
        return self.heater_physical.pct_to_label(pct) if self.heater_physical else f"{pct:.0f}%"

    def pct_to_airflow_label(self, pct: float) -> str:
        """'40%' or '40% (4.8 V)' depending on airflow_physical availability."""
        return self.airflow_physical.pct_to_label(pct) if self.airflow_physical else f"{pct:.0f}%"

    def pct_to_drum_label(self, pct: float) -> str:
        """'60%' or '60% (7.2 V)' depending on drum_physical availability."""
        return self.drum_physical.pct_to_label(pct) if self.drum_physical else f"{pct:.0f}%"

    def clamp_batch(self, weight_g: float) -> float:
        """
        Clamp a requested batch weight to this roaster's valid range
        and warn if the value was adjusted.
        """
        import logging
        clamped = max(float(self.batch_min_g), min(float(self.batch_max_g), weight_g))
        if clamped != weight_g:
            _logd.warning(
                f"[RoasterContext] batch weight {weight_g:.0f}g clamped to "
                f"[{self.batch_min_g}, {self.batch_max_g}]g for {self.display_name}"
            )
        return clamped

   # AFTER — round in RPM space first, then map to %
    def rpm_to_percent(self, rpm_target: float) -> str:
        """
        Maps rpm_target to a roaster setting percentage in [drum_min_setting, 100].

        Rounding is applied in RPM space (using drum_step_rpm) before the
        linear mapping, so the returned % always corresponds to a physically
        settable speed step.
        """
        if not self.drum_variable_speed or self.drum_max_rpm <= self.drum_min_rpm:
            return "--"

        # 1. Clamp to valid mechanical range
        rpm = max(self.drum_min_rpm, min(self.drum_max_rpm, rpm_target))

        # 2. Round to the machine's RPM step resolution (in RPM space)
        step_rpm = max(1.0, self.drum_step_rpm)
        rpm = round(rpm / step_rpm) * step_rpm
        # Re-clamp after rounding (rounding up could exceed max)
        rpm = max(self.drum_min_rpm, min(self.drum_max_rpm, rpm))

        # 3. Linear map: RPM range → setting range [drum_min_setting, 100]
        span_rpm = self.drum_max_rpm - self.drum_min_rpm
        span_set = 100.0 - self.drum_min_setting
        pct = self.drum_min_setting + ((rpm - self.drum_min_rpm) / span_rpm) * span_set
        # Snap to step in % space, rounded DOWN: keeps the setting on or below
        # the physically achievable step instead of overshooting the ceiling.
        pct = math.floor(pct / self.drum_step_rpm) * self.drum_step_rpm
        pct = max(self.drum_min_setting, min(100.0, pct))

        return f"{pct:.0f}%"

    def round_airflow(self, value: float) -> float:
        """Round an airflow % to this roaster's resolution step."""
        step = max(1.0, self.airflow_resolution_pct)
        return round(round(value / step) * step)

    def round_heater(self, value: float) -> float:
        """Round a burner % to the step this roaster accepts."""
        return round_burner(value, self.heater_resolution_pct, self.heater_max_pct)

    @property
    def nominal_weight_g(self) -> float:
        """Reference batch weight for thermal-mass calculations."""
        return float(self.batch_optimal_g)


def round_burner(value: float, step: float, ceiling: float = 100.0) -> float:
    """A burner % on the roaster's declared step, under its ceiling; untouched when it takes every 1 %."""
    if step <= 1.0:
        return value
    step = 100.0 / round(100.0 / step)   # a declared 1.67 is one step in 60: full power stays reachable
    return float(round(min(round(value / step), math.floor(ceiling / step + 1e-9)) * step))


# ============================================================
# ROASTER MANAGER
# ============================================================

class RoasterManager:
    _DEFAULT_JSON = ROASTERS_JSON

    def __init__(self, current_roaster: str | None = None) -> None:
        self._roasters: list[Roaster] = []
        self._loaded: bool = False          # tracks whether JSON was loaded
        self._current_roaster: str | None = current_roaster

    # ── internal loader called on demand ─────────────────────────────────────

    @property
    def roasters(self) -> list[Roaster]:
        return self._roasters

    def _ensure_loaded(self) -> None:
        """
        Load roasters.json exactly once.  Subsequent calls are no-ops.
        Raises FileNotFoundError if the JSON file is missing — callers
        that need a safe fallback should catch it.
        """
        if self._loaded:
            return
        self.load_json(self._DEFAULT_JSON)
        self._loaded = True

    # ── public API ───────────────────────────────────────────────────────────

    def get_roaster_list(self) -> list[str]:
        """Return display names, loading the JSON file if not yet loaded."""
        self._ensure_loaded()
        return self.get_display_names()

    def get_roast_context(self, name: str | None = None) -> RoasterContext | None:
        """
        Return a RoasterContext for *name* (or the QSettings-persisted
        roaster if name is None).

        Auto-loads roasters.json on first call.  Returns None if:
        - no name is configured/provided
        - the name is not found in the registry
        - the JSON file is missing (logs a warning, does not raise)
        """
        try:
            self._ensure_loaded()
        except FileNotFoundError:
            _logd.warning(
                "RoasterManager: roasters.json not found — no roaster context available"
            )
            return None

        if name is None:
            name = self._current_roaster
        if not name:
            return None

        roaster = self.get_by_display_name(name)
        if roaster is None:
            _logd.warning(
                "RoasterManager: roaster %r not found in registry", name
            )
            return None

        return RoasterContext.from_roaster(roaster)

    def get_by_name(self, manufacturer: str, model: str) -> Roaster|None:
        self._ensure_loaded()
        for roaster in self._roasters:
            if (
                roaster.manufacturer.lower() == manufacturer.lower()
                and roaster.model.lower() == model.lower()
            ):
                return roaster

        return None

    def get_by_roaster_id(self, roaster_id: str) -> Roaster | None:
        """Lookup by the stable TRP ROASTER_ID slug (spec §19.1), case-insensitive.

        Auto-loads roasters.json on first call. This is the preferred TRP
        resolution key — stable across firmware/label changes, unlike the
        free-text manufacturer/model strings.
        """
        self._ensure_loaded()
        rid = roaster_id.strip().lower()
        return next(
            (r for r in self._roasters if r.roaster_id and r.roaster_id.lower() == rid),
            None,
        )

    def remove(self, manufacturer: str, model: str) -> bool:
        roaster = self.get_by_name(manufacturer, model)

        if roaster is None:
            return False

        self._roasters.remove(roaster)

        return True

    def clear(self) -> None:
        self._roasters.clear()

    def add(self, roaster: Roaster) -> None:
        existing = self.get_by_name(
            roaster.manufacturer,
            roaster.model,
        )

        if existing is not None:
            raise ValueError(
                f"Roaster already exists: {roaster.manufacturer} {roaster.model}"
            )

        self._roasters.append(roaster)

    def load_json(self, path: str | Path) -> None:
        """
        Load roasters from a JSON file, replacing any previously loaded list.
        Resets the _loaded flag so get_roast_context re-reads on next call
        if explicitly reloaded (e.g. after editing).
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(path)

        with path.open("r", encoding="utf-8-sig" if _IS_WINDOWS else "utf-8") as f:
            data = json.load(f)

        self._roasters = [from_dict(Roaster, item) for item in _roaster_entries(data)]
        self._loaded = True   # mark loaded whether called directly or via _ensure_loaded

    def get_display_names(self) -> list[str]:
        """Retourne la liste des noms complets (Constructeur + Modèle) pour l'UI."""
        return [roaster_display_name(r.manufacturer, r.model) for r in self._roasters]

    def get_by_display_name(self, name: str) -> Roaster | None:
        """Find a roaster by display name; falls back to model-only match."""
        self._ensure_loaded()
        name = canonical_roaster_name(name)
        exact = next((r for r in self._roasters
                      if roaster_display_name(r.manufacturer, r.model) == name), None)
        if exact is not None:
            return exact
        # Tolerate roastertype values stored as model-only (e.g. "CR600g")
        return next((r for r in self._roasters if r.model == name), None)
