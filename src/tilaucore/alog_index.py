# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025-2026 Tilau
# This file is part of TilauScope.

"""The index of a roast folder, shared by both apps: each .alog read partially
(head and tail windows, never a whole parse) into an AlogMetadata, the burner
held per phase, the folder scan and the index file. The roast plan, the roast
lists and the roast memory read these records.
"""

from __future__ import annotations

import ast as _ast
import dataclasses
import json as _json
import logging
import os as _os
import re as _re
import threading as _threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from tilaucore.artisan_compat import (convertWeight, decodeLocalStrict, events_internal_to_external_value,
                                      weight_units)
from tilaucore.roast_style import recorded_style

_log: Final[logging.Logger] = logging.getLogger(__name__)

# Bump on any change to the fields extracted below: a mismatch forces a full
# rebuild rather than serving entries that lack the new data.
INDEX_SCHEMA: Final[int] = 12

# Read windows. The head must cover every scalar key, the event lists AND the
# whole 'timex' array — the burner readings below turn event indices into times
# through it. The tail must cover the 'computed' block and 'pidSource'. Both are
# sized well past the observed extents (timex ends by 44 KB and pidSource sits
# within 4 KB of EOF on the reference corpus) so a long roast cannot silently
# truncate an entry; a value that does not fit is reported absent, never partial.
_HEAD_BYTES: Final[int] = 98304
_TAIL_BYTES: Final[int] = 65536

# etypes = [Air, Drum, Damper, Burner] — the burner is 3.
BURNER_ETYPE: Final[int] = 3

_UUID_RE: Final = _re.compile(r'uuid:\s*([a-fA-F0-9-]{36})')

# key -> whether a missing value is tolerable (all are: defaults apply)
_SCALAR_KEYS: Final[tuple[str, ...]] = (
    'roastisodate', 'roastepoch', 'roastUUID', 'title', 'beans', 'mode',
    'roastbatchprefix', 'roastbatchnr', 'ground_color', 'whole_color', 'color_system',
    'roastertype', 'machinesetup', 'pidSource',
    'ambientTemp', 'ambient_humidity', 'ambient_pressure',
    'tilau_exclude_learning', 'tilau_simulated', 'tilau_roast_destination', 'tilau_roast_style',
)
_BLOCK_KEYS: Final[tuple[str, ...]] = ('weight', 'computed', 'tilau_roast_plan_snapshot', 'tilau_shared',
                                       'tilau_name_map')
# Read only to derive the burner readings; never stored (timex alone is 20 KB).
_SERIES_KEYS: Final[tuple[str, ...]] = (
    'timex', 'timeindex', 'specialevents', 'specialeventstype', 'specialeventsvalue',
)

_OPENERS: Final[dict[bytes, bytes]] = {b'{': b'}', b'[': b']', b'(': b')'}


@dataclass
class AlogMetadata:
    filename: str
    filepath_str: str
    mtime: float
    batch_prefix: str = ""
    batch_nr: int = 0
    title: str = ""
    bean_field: str = ""
    uuid: str = ""
    roastepoch: int = 0  # seconds since epoch from roastepoch field in .alog; 0 = unknown
    roast_uuid: str = ""  # Artisan roastUUID (hex-32) — QR scan lookup key
    # ── schema 2 ────────────────────────────────────────────────────────────
    size: int = 0
    roastisodate: str = ""
    mode: str = "C"            # unit the log was recorded in ('C' or 'F')
    roastertype: str = ""
    weight_in_g: float = 0.0   # green mass, unit honoured, always grams
    weight_out_g: float = 0.0  # roasted mass, idem
    ground_color: float = 0.0
    whole_color: float = 0.0
    exclude_learning: bool = False   # the operator's veto, or a roast made with a style
    simulated: bool = False
    # Artisan's whole 'computed' block, verbatim. Kept whole rather than
    # cherry-picked so a new domain need does not cost a schema bump.
    computed: dict[str, Any] = field(default_factory=dict)
    # ── schema 3 ────────────────────────────────────────────────────────────
    machinesetup: str = ""
    pid_source: int = 1        # Artisan pidSource: 0/1 = BT, else ET
    # Top-level ambient readings as recorded (ambientTemp carries the log's own
    # unit — see `mode`). Distinct from computed.ambient_*, which the roast plan
    # reads; the preheat PID reads these, and the two are not interchangeable.
    ambient_temp: float = 20.0
    ambient_humidity: float = 50.0
    ambient_pressure: float = 1013.25
    # Burner percentage actually held at each milestone, read from the operator's
    # own events: mid-drying, mid-Maillard, mid-development, at FC, at DRY END.
    # None per slot when the phase is unmarked or no burner event covers it.
    heater_dry: "float | None" = None
    heater_maillard: "float | None" = None
    heater_dev: "float | None" = None
    heater_fc: "float | None" = None
    heater_de: "float | None" = None
    # False when the profile is incomplete (no CHARGE/DROP) or its series did not
    # fit the head window — the heater slots above are then not authoritative and
    # a caller that needs them must fall back on a full parse.
    heater_read: bool = False
    # ── schema 6 ────────────────────────────────────────────────────────────
    # roastUUID of the reference roast the pre-roast plan stood on; '' when the
    # roast was not planned, or planned from anything else.
    plan_reference_uuid: str = ""
    # ── schema 7 ────────────────────────────────────────────────────────────
    # A roast another roaster shared (``tilau_shared``): never this operator's
    # last roast, never the source of a "Next time", and outside learning until
    # it is adopted (its ``exclude_learning`` cleared).
    shared: bool = False
    # ── schema 8 ────────────────────────────────────────────────────────────
    # The change a tasting made to the plan this roast followed, None when it
    # made none or the roast has no plan on record.
    tasting_change: "dict[str, Any] | None" = None
    # ── schema 9 ────────────────────────────────────────────────────────────
    # Saved by TilauScope (it writes ``tilau_name_map`` in every roast; Artisan never
    # does): TilauScope took its stock when it started, BeanCave alone does not again.
    recorded_by_tilauscope: bool = False
    # ── schema 10 ───────────────────────────────────────────────────────────
    # What the roast was for ('filter' | 'omni' | 'espresso'), as written when it was
    # roasted: the desktop's plan snapshot, or the tablet's ``tilau_roast_destination``.
    # '' = not recorded (a roast without a plan, or older than the field).
    destination: str = ""
    # ── schema 11 ───────────────────────────────────────────────────────────
    # The meter the colours were read on (Artisan's ``color_system``): a Tonino 110 is
    # not an Agtron 110. '' = not recorded, read as Agtron.
    color_system: str = ""


# ════════════════════════════════════════════════════════════════════════════
# Partial reading
# ════════════════════════════════════════════════════════════════════════════

def _slice_value(buf: bytes, key: str) -> "bytes | None":
    """Return the repr bytes of ``buf["<key>"]``, or None when absent.

    Walks the value with bracket matching and string awareness instead of a
    value regex, so a bean field containing braces or quotes cannot end the
    slice early.
    """
    m = _re.search(b"'" + _re.escape(key.encode()) + b"'\\s*:\\s*", buf)
    if m is None:
        return None
    i = m.end()
    if i >= len(buf):
        return None
    opener = buf[i:i + 1]
    closer = _OPENERS.get(opener)
    j = i
    depth = 0
    in_str = False
    quote = b""
    while j < len(buf):
        ch = buf[j:j + 1]
        if in_str:
            if ch == b"\\":
                j += 2
                continue
            if ch == quote:
                in_str = False
        elif ch in (b"'", b'"'):
            in_str = True
            quote = ch
        elif closer is not None:
            if ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    return buf[i:j + 1]
        elif ch in (b",", b"}"):
            return buf[i:j]
        j += 1
    return None  # truncated by the read window — treat as absent


def _literal(raw: "bytes | None") -> Any:
    if raw is None:
        return None
    try:
        return _ast.literal_eval(raw.decode('utf-8', 'replace').strip())
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None


def _to_grams(raw_weight: object, position: int) -> float:
    """Convert ``weight`` = [in, out, unit] to grams, honouring the unit.

    A roast recorded in Kg is otherwise read as if it were grams.
    """
    if not isinstance(raw_weight, (list, tuple)) or len(raw_weight) <= position:
        return 0.0
    try:
        value = float(raw_weight[position])
    except (TypeError, ValueError):
        return 0.0
    unit = decodeLocalStrict(raw_weight[2], 'g') if len(raw_weight) >= 3 else 'g'
    try:
        unit_idx = weight_units.index(unit)
    except ValueError:
        unit_idx = 0  # unknown unit → assume grams
    return float(convertWeight(value, unit_idx, 0))  # index 0 = grams


def burner_events(data: dict, charge_ts: float) -> "list[tuple[float, float]]":
    """(seconds since charge, %) of the burner events only, sorted by time.

    Artisan doctrine: specialevents[k] is an INDEX into timex (not seconds);
    specialeventsvalue[k] is the internal value (8.0 -> 70 %), decoded by
    events_internal_to_external_value; the burner is etype 3.

    Single source: the corpus index and the roast plan both read the operator's
    hand from here. Reading it twice is how the two readings drift apart.
    """
    evt_idx = data.get("specialevents", []) or []
    evt_type = data.get("specialeventstype", []) or []
    evt_val = data.get("specialeventsvalue", []) or []
    tx = data.get("timex", []) or []
    out: list[tuple[float, float]] = []
    for k in range(min(len(evt_idx), len(evt_type), len(evt_val))):
        if int(evt_type[k]) != BURNER_ETYPE:
            continue
        i = int(evt_idx[k])
        if not (0 <= i < len(tx)):
            continue
        pct = float(events_internal_to_external_value(float(evt_val[k])))
        if not (0.0 <= pct <= 100.0):   # reject raw encodings / aberrations
            continue
        out.append((float(tx[i]) - charge_ts, pct))
    out.sort(key=lambda e: e[0])
    return out


def phase_heater(data: dict, phase_times: dict
                 ) -> "tuple[float | None, float | None, float | None, float | None, float | None]":
    """Burner % held at (mid-dry, mid-Maillard, mid-dev, FC, DRY END).

    "Held" = the last burner setting posted at or before the instant, so the
    charge setting carries forward until the operator moves it.
    """
    try:
        evt_idx = data.get("specialevents", []) or []
        ti = data.get("timeindex", []) or []
        tx = data.get("timex", []) or []
        if not (evt_idx and ti and tx) or ti[0] < 0:
            return None, None, None, None, None
        charge_ts = float(tx[ti[0]])
        burner = burner_events(data, charge_ts)
        if not burner:
            return None, None, None, None, None

        def _held_at(t_mid: float) -> "float | None":
            held = None
            for t_sc, pct in burner:
                if t_sc <= t_mid + 1e-6:
                    held = pct
                else:
                    break
            return held

        t_dry = phase_times.get("dry_end")
        t_fc = phase_times.get("fc_start")
        t_drop = phase_times.get("drop")
        dry = _held_at(t_dry / 2.0) if (t_dry and t_dry > 0) else None
        mai = (_held_at((t_dry + t_fc) / 2.0)
               if (t_dry and t_fc and t_fc > t_dry) else None)
        dev = (_held_at((t_fc + t_drop) / 2.0)
               if (t_fc and t_drop and t_drop > t_fc) else None)
        fc_h = _held_at(t_fc) if (t_fc and t_fc > 0) else None
        de_h = _held_at(t_dry) if (t_dry and t_dry > 0) else None
        return dry, mai, dev, fc_h, de_h
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        _log.debug("phase_heater failed: %s", exc)
        return None, None, None, None, None


def phase_times_from_profile(data: dict) -> "dict | None":
    """Milestones in seconds since CHARGE, or None when the roast is unusable."""
    ti = data.get("timeindex", []) or []
    tx = data.get("timex", []) or []
    # CHARGE=0, DRYEND=1, FCSTART=2, DROP=6
    if len(ti) < 7 or not tx or ti[0] == -1 or ti[6] == -1 or ti[6] <= ti[0]:
        return None
    try:
        charge_ts = tx[ti[0]]
        return {
            "dry_end":  tx[ti[1]] - charge_ts if ti[1] > 0 else None,
            "fc_start": tx[ti[2]] - charge_ts if ti[2] > 0 else None,
            "drop":     tx[ti[6]] - charge_ts,
        }
    except IndexError:
        return None


def read_alog_metadata(path: Path) -> "AlogMetadata | None":
    """Index one .alog from its head and tail windows. Never parses the series."""
    try:
        stat = path.stat()
    except OSError:
        return None
    size = stat.st_size
    if size == 0:
        return None
    try:
        with open(path, 'rb') as fh:
            head = fh.read(_HEAD_BYTES)
            tail = b""
            if size > _HEAD_BYTES:
                fh.seek(max(_HEAD_BYTES, size - _TAIL_BYTES))
                tail = fh.read()
    except OSError as exc:
        _log.debug("alog index: unreadable %s: %s", path.name, exc)
        return None

    def _get(key: str) -> Any:
        val = _literal(_slice_value(head, key))
        if val is None and tail:
            val = _literal(_slice_value(tail, key))
        return val

    values = {k: _get(k) for k in _SCALAR_KEYS + _BLOCK_KEYS}

    # A file with no roast date is not a profile we can place on a timeline.
    bean_field = str(values.get('beans') or "")
    uuid_match = _UUID_RE.search(bean_field)

    try:
        epoch_val = int(values.get('roastepoch') or 0)
    except (TypeError, ValueError):
        epoch_val = 0
    if epoch_val <= 0:
        epoch_val = int(stat.st_mtime)
    try:   # a file edited by hand must not stop the indexing of the whole folder
        batch_nr = int(values.get('roastbatchnr') or 0)
    except (TypeError, ValueError, OverflowError):
        batch_nr = 0

    def _num(key: str) -> float:
        try:
            return float(values.get(key) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def _num_default(key: str, default: float) -> float:
        # Artisan's own default when the key is absent — mirrors data.get(k, d)
        raw = values.get(key)
        if raw is None:
            return default
        try:
            return float(raw)
        except (TypeError, ValueError):
            return default

    raw_weight = values.get('weight')
    computed = values.get('computed')

    # Burner readings: needs the event lists AND timex, all of which live in the
    # head window. A profile whose series overflowed it yields heater_read=False
    # rather than a half-read answer.
    series = {k: _literal(_slice_value(head, k)) for k in _SERIES_KEYS}
    heater = (None, None, None, None, None)
    heater_read = False
    if all(series.get(k) is not None for k in _SERIES_KEYS):
        phase_times = phase_times_from_profile(series)
        if phase_times is not None:
            heater = phase_heater(series, phase_times)
            heater_read = True

    try:
        pid_source = int(values.get('pidSource') or 1)
    except (TypeError, ValueError):
        pid_source = 1

    snapshot = values.get('tilau_roast_plan_snapshot')
    plan_reference_uuid = (str(snapshot.get('reference_roast_uuid') or "")
                           if isinstance(snapshot, dict) else "")
    tasting_change = snapshot.get('tasting_change') if isinstance(snapshot, dict) else None
    destination = ((snapshot.get('destination') if isinstance(snapshot, dict) else None)
                   or values.get('tilau_roast_destination') or "")

    return AlogMetadata(
        filename=path.name,
        filepath_str=str(path),
        mtime=stat.st_mtime,
        batch_prefix=str(values.get('roastbatchprefix') or ""),
        batch_nr=batch_nr,
        title=str(values.get('title') or ""),
        bean_field=bean_field,
        uuid=uuid_match.group(1) if uuid_match else "",
        roastepoch=epoch_val,
        roast_uuid=str(values.get('roastUUID') or ""),
        size=size,
        roastisodate=str(values.get('roastisodate') or ""),
        mode=str(values.get('mode') or "C"),
        roastertype=str(values.get('roastertype') or ""),
        weight_in_g=_to_grams(raw_weight, 0),
        weight_out_g=_to_grams(raw_weight, 1),
        ground_color=_num('ground_color'),
        whole_color=_num('whole_color'),
        exclude_learning=values.get('tilau_exclude_learning') is True or bool(recorded_style(values)),
        simulated=bool(values.get('tilau_simulated') is True),
        shared=bool(values.get('tilau_shared')),
        recorded_by_tilauscope=values.get('tilau_name_map') is not None,
        computed=computed if isinstance(computed, dict) else {},
        machinesetup=str(values.get('machinesetup') or ""),
        pid_source=pid_source,
        ambient_temp=_num_default('ambientTemp', 20.0),
        ambient_humidity=_num_default('ambient_humidity', 50.0),
        ambient_pressure=_num_default('ambient_pressure', 1013.25),
        heater_dry=heater[0],
        heater_maillard=heater[1],
        heater_dev=heater[2],
        heater_fc=heater[3],
        heater_de=heater[4],
        heater_read=heater_read,
        plan_reference_uuid=plan_reference_uuid,
        tasting_change=tasting_change if isinstance(tasting_change, dict) else None,
        destination=str(destination).strip().lower(),
        color_system=str(values.get('color_system') or ""),
    )


# ════════════════════════════════════════════════════════════════════════════
# Directory scanning
# ════════════════════════════════════════════════════════════════════════════

def is_roast_file(path: Path) -> bool:
    """A .alog of the folder. macOS leaves a "._" twin beside each file it copies to a
    foreign disk or archive (its extended attributes): never a roast."""
    return path.suffix.lower() == '.alog' and not path.name.startswith('._')


def directory_signature(directory: Path) -> "tuple[int, int]":
    """(file count, total bytes) over the directory's .alog files.

    The cheap gate: unchanged signature means the index can be served without
    stat-ing anything else. It is a fast path, not the invalidation rule —
    per-file (mtime, size) still decides, so an in-place rewrite that keeps the
    same size is caught by the mtime pass below.
    """
    count = 0
    total = 0
    try:
        for f in directory.iterdir():
            if is_roast_file(f):
                try:
                    total += f.stat().st_size
                except OSError:
                    continue
                count += 1
    except OSError:
        return (0, 0)
    return (count, total)


def scan_directory(directory: Path,
                   existing: "dict[str, AlogMetadata] | None" = None,
                   should_stop=None) -> "dict[str, AlogMetadata]":
    """Bring ``existing`` up to date against the directory. Pure, no Qt."""
    records: dict[str, AlogMetadata] = dict(existing or {})
    if not directory.is_dir():
        return records
    seen: set[str] = set()
    try:
        listing = list(directory.iterdir())
    except OSError as exc:
        _log.warning("alog index: cannot list %s: %s", directory, exc)
        return records
    for f in listing:
        if should_stop is not None and should_stop():
            return records  # partial but coherent: no pruning below
        if not is_roast_file(f):
            continue
        f_str = str(f)
        seen.add(f_str)
        try:
            stat = f.stat()
        except OSError:
            continue
        hit = records.get(f_str)
        if hit is not None and hit.mtime == stat.st_mtime and hit.size == stat.st_size:
            continue
        meta = read_alog_metadata(f)
        if meta is not None:
            records[f_str] = meta
        elif hit is not None:
            del records[f_str]
    for gone in [p for p in records if p not in seen]:
        del records[gone]
    return records


# ════════════════════════════════════════════════════════════════════════════
# Persistence
# ════════════════════════════════════════════════════════════════════════════

_FIELDS: Final[frozenset[str]] = frozenset(f.name for f in dataclasses.fields(AlogMetadata))


def load_index(path: Path, directory: Path) -> "dict[str, AlogMetadata]":
    """Load the index file at ``path`` built for ``directory``. Any problem yields {}."""
    try:
        if not path.is_file():
            return {}
        payload = _json.loads(path.read_text(encoding='utf-8'))
        schema, built_for, raw = payload.get('schema'), payload.get('directory'), payload.get('records') or {}
        if schema != INDEX_SCHEMA:
            _log.info("alog index: schema %s != %s, rebuilding", schema, INDEX_SCHEMA)
            return {}
        if built_for != str(directory):
            _log.info("alog index: built for another directory, rebuilding")
            return {}
        return {key: AlogMetadata(**{k: v for k, v in rec.items() if k in _FIELDS}) for key, rec in raw.items()}
    except Exception as exc:  # noqa: BLE001 — a broken index must never block startup
        _log.warning("alog index: unreadable, rebuilding (%s)", exc)
        return {}


def save_index(path: Path, directory: Path, records: "dict[str, AlogMetadata]") -> None:
    """Write the index file atomically (tmp + replace) so a crash cannot truncate it."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Two threads may save concurrently: each has its own tmp, only the replace races.
        tmp = path.with_suffix(f'.{_os.getpid()}.{_threading.get_ident()}.tmp')
        payload = {'schema': INDEX_SCHEMA, 'directory': str(directory),
                   'records': {key: dataclasses.asdict(meta) for key, meta in records.items()}}
        tmp.write_text(_json.dumps(payload), encoding='utf-8')
        _os.replace(tmp, path)
    except Exception as exc:  # noqa: BLE001 — the index is a cache, never fatal
        _log.warning("alog index: cannot save (%s)", exc)
