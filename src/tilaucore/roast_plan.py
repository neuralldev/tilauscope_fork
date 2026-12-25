# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025-2026 Tilau
# This file is part of TilauScope.

"""The roast plan engine, shared by both apps: what the past roasts of a coffee
teach, the plan for its next roast, and the plan re-anchored at a milestone.

Standard library only. Texts are English source with their translation context
(QT_TRANSLATE_NOOP); the desktop sets `translate` so they come out in the
operator's language, the tablet shows the English text.
"""

import ast
import copy
import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PosixPath
from typing import Any, Final

from tilaucore import tasting_log
from tilaucore.alog_index import AlogMetadata, burner_events, phase_heater, scan_directory
from tilaucore.artisan_compat import (convertTemp, convertWeight, events_internal_to_external_value, fromCtoFstrict,
                                      fromFtoCstrict)
from tilaucore.ror import RoRSettings, rate_of_rise
from tilaucore.bean_energy import DENSITY_REF_G_L, FloorProfile, match_variety_family
from tilaucore.coffee_share import adopted
from tilaucore.bean_qualifiers import QT_TRANSLATE_NOOP
from tilaucore.beans import BeanCaveContainer, GreenBean, from_json
from tilaucore.numeric import (Pchip, arange, clip, column_stats, interp, mean, median, moving_average,
                               polyfit_line, round_half_even)
from tilaucore.roast_analysis import (DEV_EVENT_PROMINENCE_C, GREEN_MOISTURE_NEUTRAL_PCT, ProbeDeviation, RoastingPhase, clean_delta_bt,
                                      estimate_ror_dt, find_flicks_crashes, find_turning_point_index,
                                      get_ror_ideal_band, learned_fc_burner, marked, normalize_timeindex, weight_loss_target,
                                      which_roast_phase)
from tilaucore.roast_colour import AgtronScale, agtron_scale_for, in_agtron_scale, to_agtron
from tilaucore.roast_levels import ROASTING_BASIC_BASE, RoasterBasicPlan, RoasterBasicPlanPerPhase
from tilaucore.roast_memory import roast_batch_tag
from tilaucore.roast_plan_snapshot import complete_prediction_snapshot, summarize_prediction_errors
from tilaucore.roast_style import first_crack_only, recorded_style, style_end, style_levers, style_status
from tilaucore.roasters import RoasterContext, machine_value, round_burner

Text = tuple[str, str]  # (context, English source)

#: Turns a text into what the operator reads; the desktop sets QApplication.translate.
translate: Callable[[Text], str] = lambda text: text[1]  # noqa: E731


def _tr(text: Text) -> str:
    return translate(text)


_logd: Final[logging.Logger] = logging.getLogger('tilau')

## Le feu de séchage est TENU jusqu'à ce délai avant le DRY END. Doctrine Tilau :
## le réglage de séchage vient du setup et ne se touche pas avant ~30 s du DE.
_HOLD_LEAD_SEC: Final[float] = 30.0

## La grille porte sa propre bande `drying_time` par catégorie ; le séchage la lit
## directement (total_time = somme des trois bandes de phase).
## La Dev Ramp part du palier pre-FC et ne descend jamais de plus de
## _DEV_BURNER_DROP_CAP sous lui (le feu se TIENT en développement). Lue à la fois
## par le résumé de phase et par la Dev Ramp.
_DEV_BURNER_DROP_CAP: Final[float] = 6.0

## Charge temperature bands, in MEASURED BT (what the probe displays, no offset
## applied). Standard roasting practice: the green-coffee process sets the band;
## bean and ambient constants only modulate a few degrees inside it. The target
## roast level does NOT move the charge — it is expressed in the phase timings
## and the heater ladder instead.
## Le PROCESS encode un risque de SURFACE — les sucres d'un nature brûlent si on
## charge chaud — donc c'est un PLAFOND, pas une bande. La borne basse n'a jamais
## encodé de sécurité : charger plus froid n'est jamais dangereux, c'est seulement
## plus lent. La garder fermée écrasait toute intention de conduite plus lente sur
## un lavé, dont la borne basse valait déjà le neutre (arbitrage Tilau 2026-09-01).
## Les valeurs sont celles de la machine (roasters.json, sinon son bloc "defaults",
## mesuré sur le Skywalker V2 — audit 2026-11-21, P4-44) : charge_neutral_c,
## charge_process_offset_c (décalage de surface depuis le neutre : 185 / 175 / 165),
## charge_ceiling_by_process_c (plafond de surface), charge_floor_c (plancher unique :
## sous ce niveau un lot ne retourne pas proprement sur un radiant) et
## charge_modulation_max_c.

## ── Pression du lieu (WaterActivity-Altitude-Spec §8bis, Tilau 2026-10-29) ──
## Altitude et pression vont de pair : la pression du lieu est le pivot,
## l'altitude n'en est que la lecture standard. K = P0 / P (1 au niveau de la mer).
## Les lois s'appliquent aux valeurs de GRILLE : une valeur apprise sur cette
## machine porte déjà la pression du lieu, la corriger la compterait deux fois.
_P0_HPA: Final[float] = 1013.25
_PRESSURE_PLAUSIBLE_HPA: Final[tuple[float, float]] = (500.0, 1100.0)
_K_CHARGE: Final[float] = 0.10          # T_charge · (1 + 0,10·(K − 1)), en °C
_K_BURNER_EXPONENT: Final[float] = -0.6  # Q_ref · K^−0,6
_K_FC_C: Final[float] = 2.5             # FC − 2,5·(K − 1) °C (grille seulement)


def station_pressure_hpa(altitude_m: float) -> float:
    """International barometric formula: the standard station pressure at altitude_m."""
    return _P0_HPA * (1.0 - 0.0065 * float(altitude_m) / 288.15) ** 5.25588


def pressure_factor(pressure_hpa: "float | None", altitude_m: float) -> float:
    """K = P0 / P — the measured station pressure first, else the altitude's
    standard pressure. An implausible reading falls back to the altitude."""
    if pressure_hpa is not None:
        _lo, _hi = _PRESSURE_PLAUSIBLE_HPA
        if _lo <= float(pressure_hpa) <= _hi:
            return _P0_HPA / float(pressure_hpa)
        _logd.warning(f"RoastPlan: station pressure {float(pressure_hpa):.0f} hPa out of "
                      f"plausible range — the altitude is used instead")
    return _P0_HPA / station_pressure_hpa(_clamp(float(altitude_m or 0.0), -500.0, 6000.0))

## ── Destination : à quoi sert ce café (Hoos 2026, étape 1) ──────────────────
## La chaîne est destination → développement → perte de masse, et elle n'a qu'un
## maillon : la destination n'entre nulle part ailleurs. Un second terme direct
## ferait doublon avec le développement et le contredirait.
## « Omni » = filtre ET espresso, donc développement médian entre les deux.
## Écart tenu petit (arbitrage Tilau) : quelques secondes de développement se
## voient en tasse, et sur les bandes claires radiantes 0:45-1:00 un écart plus
## franc sortirait de la bande.
_DEV_DESTINATION_BONUS_SEC: dict[str, float] = {
    "filter":   0.0,
    "omni":     5.0,
    "espresso": 10.0,
}
_DEV_DESTINATION_DEFAULT: str = "omni"

## Ce que l'interface a besoin de savoir de la destination : où elle est rangée,
## dans quel ordre l'offrir, et ce qu'elle coûte en développement. Exporté ici
## parce que le barème est ici : un écran qui redéclare l'un des trois finit par
## en afficher un que le moteur n'applique pas.
ROAST_DESTINATION_SETTING: str = "tilauscope/roast_destination"
ROAST_DESTINATION_KEYS: tuple[str, ...] = tuple(_DEV_DESTINATION_BONUS_SEC)


def destination_dev_bonus_sec(key: str) -> float:
    """Secondes de développement ajoutées par cette destination (0 si inconnue)."""
    return _DEV_DESTINATION_BONUS_SEC.get(str(key or "").strip().lower(), 0.0)

## ── Les variables du grain vert ──────────────────────────────────────────────
## Arbitrage Tilau 2026-08-13 (spec §2.2). aw et humidité ne sont PAS une paire :
## ce sont deux grandeurs distinctes, aux consommateurs disjoints.
##
##   HUMIDITÉ = masse d'eau = budget d'énergie. Pilote temps de séchage, feu,
##     élan au crack, Maillard, et avec la densité la charge et l'inertie finale.
##   aw = état de cette eau (fraction libre). Pilote l'air. Référence stockage.
##
## ⚠️ Aucune conversion entre les deux (banc 2026-08-13 : pente 0,019 vs 0,05
## supposée, sur deux saisies). L'absence de l'une n'est jamais comblée par l'autre.
## STRUCTURE : densité > altitude reste une paire — la mesure bat son proxy.
## L'humidité de l'AIR agit entre les roasts (dérive de l'aw), pas ici.
_AW_NEUTRAL: Final[float] = 0.60
## Graduation de l'aw sur elle-même, pas une conversion vers l'humidité.
_AW_PER_INDEX: Final[float] = 0.05
_AW_INDEX_MAX: Final[float] = 3.0            # aw 0,45–0,75
## Source unique, partagée avec la cible de perte de masse (coach) : une
## seule valeur déplace les deux.
_MOISTURE_NEUTRAL: Final[float] = GREEN_MOISTURE_NEUTRAL_PCT
_MOISTURE_POINTS_MAX: Final[float] = 3.0     # 7,5–13,5 %
_STRUCTURE_DENSITY_PER_INDEX: Final[float] = 50.0
## Bande morte de la densite, arbitrage Tilau du 2026-09-01. Le terme densite
## etait une droite centree sur 700 g/L valant jusqu'a +-7 C de charge. Compte
## sur le catalogue de reference, pondere par les torrefactions reellement
## faites : la zone que Hoos endosse (densite franchement basse, sous 650) sort
## 1 roast sur 91, et la bande 650-750 qu'il dit de NE PAS surinterpreter en
## sort 80 sur 91 — la loi consacrait donc la quasi-totalite de son autorite a
## departager des cafes qu'on ne sait pas departager, sur une valeur de fiche
## fournisseur et non une mesure par deplacement d'eau (l'ecart-type de densite
## INTRA-famille de cultivar vaut 83 % de l'ecart-type global : le champ n'a
## aucune structure grossiere). Entre les deux bornes le plan ne prononce donc
## plus rien. L'asymetrie que demande Hoos — la branche basse compte, la haute
## beaucoup moins — est portee par la LARGEUR de bande (-20 en bas, +40 en
## haut) et par la demi-pente au-dessus, pas par un plafond separe.
## ⚠️ Non calibre, et non calibrable : la charge est PRESCRITE par le plan, donc
## la relire dans le corpus renverrait la loi qu'on cherche a juger. Ce qui
## s'ameliore ici est l'accord entre ce que la loi pretend savoir et ce qu'elle
## sait, pas une justesse mesuree.
_STRUCTURE_DEAD_BAND_LOW: Final[float] = 680.0
_STRUCTURE_DEAD_BAND_HIGH: Final[float] = 740.0
_STRUCTURE_DENSE_SLOPE_WEIGHT: Final[float] = 0.5
_STRUCTURE_ALT_NEUTRAL: Final[float] = 1400.0
_STRUCTURE_ALT_PER_INDEX: Final[float] = 400.0
_STRUCTURE_INDEX_MAX: Final[float] = 2.0
## Poids du repli altitude, mesure faite le 2026-09-01 sur le catalogue de
## reference : sur les 23 fiches portant les DEUX valeurs, r(altitude, densite)
## = 0,45 — l'altitude explique donc environ 20 % de la variance de densite, et
## contredit son SIGNE 7 fois sur 23 (Raek, 626 g/L a 1800 m : la densite
## demande -5,2 C de charge, l'altitude en reclamait +3,5). Un proxy a ce
## niveau d'accord ne peut pas parler avec la voix d'une mesure : il garde sa
## graduation, il perd son autorite.
_STRUCTURE_PROXY_WEIGHT: Final[float] = 0.20

_SRC_MEASURED: Final[str] = "measured"
_SRC_PROXY: Final[str] = "proxy"
_SRC_ABSENT: Final[str] = "absent"

## Charge : ce qu'il y a à CHAUFFER — masse d'eau et structure, l'aw n'y touche pas.
## L'eau reste DANS la bande (elle module l'énergie autour du risque de surface
## que la bande encode) ; la structure s'applique APRÈS le clamp, comme le heat
## soak, parce qu'elle contredit légitimement la bande : un natural dense encaisse
## ce qu'un natural tendre ne supporte pas. Index +2 (800 g/L) = +7 °C, la
## fourchette métier (+5 à +10 sur grain très dense).
_CHARGE_C_PER_MOISTURE_POINT: Final[float] = 1.5
_CHARGE_C_PER_STRUCTURE_INDEX: Final[float] = 3.5
_CHARGE_STRUCTURE_MAX_C: Final[float] = 7.0
## Garde absolue de la charge, une fois structure et soak hors bande.
_CHARGE_ABSOLUTE_MIN_C: Final[float] = 120.0
_CHARGE_ABSOLUTE_MAX_C: Final[float] = 210.0

## Structure sur la puissance initiale : dense = puissance forte dès le TP.
## Magnitude doctrinale (±3 %) — banc bench_green_structure : non mesurable ici.
_HEATER_DRY_PCT_PER_STRUCTURE_INDEX: Final[float] = 1.5

## Température ambiante = température de DÉPART du grain (spec §7). Sur 400 g,
## 1,7 J/g·K × 10 K = 6,8 kJ de plus à fournir à la charge : la même classe
## d'effet qu'un point d'eau du grain. Minutes par 10 K et masse de référence
## sont celles de la machine (ambient_dry_min_per_10k, ambient_dry_reference_g ;
## roasters.json, P4-44), mises à l'échelle de la masse chargée au point d'usage.
## Ouverture d'air par index d'aw, côté eau libre seulement (chasse la vapeur).
_AIRFLOW_PCT_PER_AW_INDEX: Final[float] = 1.5
## Structure sur la durée de séchage : un grain dense retient sa vapeur plus
## longtemps. Effet volontairement petit (±0,15 min sur toute la plage).
_DRY_MIN_PER_STRUCTURE_INDEX: Final[float] = 0.075
## Écart BT entre deux crans d'air dans l'approche du DRY END.
_AIR_DE_STEP_LEAD_C: Final[float] = 6.0

## Calendar a new crop inherits from its previous harvest: cultivar and process
## set the calendar (FC, phase durations, drop), the lot's moisture and density
## set the energy — already read from the new lot's own measurements. Each group
## is (sample-count key, value keys); the burner profile is never inherited.
_CALENDAR_GROUPS: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("fc_bt_samples", ("fc_bt_learned_c", "fc_regression_slope", "fc_regression_offset",
                       "fc_regression", "fc_bt_mad_c")),
    ("timing_samples", ("timing_dry_min_learned", "timing_fc_min_learned")),
    ("pace_n", ("dry_pace", "maillard_pace")),
    ("drop_bt_samples", ("drop_bt_learned_c", "drop_color_basis", "drop_bt_mad_c")),
)
## Own roasts at the target colour from which a new crop stops inheriting.
_OWN_CROP_MIN_SAMPLES: Final[int] = 2


def previous_crop(bean: GreenBean, beans: list) -> GreenBean | None:
    """The most recent earlier harvest of the same coffee — same name, country and process."""
    crop = int(getattr(bean, 'crop', 0) or 0)
    if crop <= 0 or not bean.name:
        return None
    def _key(b) -> tuple[str, str, str]:
        return ((b.name or '').strip().casefold(), (b.country or '').strip().casefold(),
                (b.process or '').strip().casefold())
    key = _key(bean)
    earlier = [b for b in beans
               if b.uuid != bean.uuid and 0 < int(b.crop or 0) < crop and _key(b) == key]
    return max(earlier, key=lambda b: int(b.crop), default=None)


@dataclass(frozen=True)
class _TechnologyProfile:
    """Everything the plan does differently because of HOW the machine heats.

    One object per heat-transfer technology, replacing the `is_fir_nir` flag
    that was tested at six separate decision sites. A new technology is a new
    instance, not a new branch.
    """
    name: str
    ## RoR au drop : bornes de la table bonnes-pratiques et bande saine.
    ror_at_drop_dark: float
    ror_at_drop_light: float
    ror_drop_floor: float
    ror_drop_ceiling: "float | None" = None
    ## Sous ce niveau la machine chauffe mais ne SOUTIENT plus la réaction : le
    ## RoR s'écroule. Plancher de prescription, pas une limite matérielle.
    burner_floor_pct: float = 0.0
    ## Pic de RoR au séchage : constante, ou suivant le brûleur prescrit.
    dry_ror_peak_c: float = 12.0
    dry_ror_peak_follows_heater: bool = False
    ## Air par phase, quand la technologie le dicte. None = interpolation sur
    ## airflow_dependency_index. Explicite = la pénalité « pull » ne s'applique
    ## pas : sur une machine où l'air SOUTIENT la réaction, ces valeurs sont
    ## déjà la cible.
    airflow_pct: "tuple[float, float, float] | None" = None
    ## Base brûleur par process en light : None = grille agtron habituelle.
    light_heater_base_by_process: "tuple[float, float, float] | None" = None
    ## Enveloppe de RoR (°C/min) : post-TP, entrée Maillard (DRY END),
    ## FC − 1:00, entrée FC. C'est la CONTRAINTE : les durées de séchage et de
    ## Maillard s'en déduisent, au lieu de sortir d'une grille de style.
    ## None = comportement historique (durées de grille, RoR géométriques).
    ror_envelope: "tuple[float, float, float, float] | None" = None
    ## Temps du TP, constante machine. None = loi de masse historique.
    tp_time_min: "float | None" = None
    ## Brûleur de séchage sous lequel le temps de TP ci-dessus n'est plus tenu.
    tp_time_heater_pct: float = 70.0
    ## Réécritures de la table de plan, par nom de catégorie.
    plan_overrides: "dict[str, dict]" = field(default_factory=dict)


## Radiant (FIR/NIR électrique — Skywalker, Kaleido).
_TECH_RADIANT: Final[_TechnologyProfile] = _TechnologyProfile(
    name="radiation",
    ror_at_drop_dark=4.0, ror_at_drop_light=5.5,
    ror_drop_floor=3.5, ror_drop_ceiling=7.0,
    burner_floor_pct=45.0,
    airflow_pct=(35.0, 45.0, 50.0),
    dry_ror_peak_c=12.0, dry_ror_peak_follows_heater=True,
    ror_envelope=(16.0, 12.0, 8.0, 8.0),
    tp_time_min=1.25, tp_time_heater_pct=70.0,
    light_heater_base_by_process=(0.0, -5.0, -10.0),
    plan_overrides={
        ## Corrections propres au rayonnement, 2026/02/18. Le développement est
        ## à 0,45 pour que l'échelle light reste monotone face au Medium Light.
        ## Bandes de développement relevées sur la machine (2026/08/13) : le
        ## radiant finit vite, 0:45-1:00 en light, 1:30 en medium light. Le
        ## dtr suit, il n'est qu'un contrôle de cohérence en aval.
        "Light": {
            "heater_cmfc": (0.65, 0.60, 0.45), "total_time": (8.0, 10.5),
            "drying_time": (3.5, 5.0), "maillard_time": (3.0, 4.0),
            "drop_temp": (201, 203),
            "development_time": (0.75, 1.0), "dtr_pct": (0.08, 0.12),
        },
        "Very Light": {
            "heater_cmfc": (0.65, 0.60, 0.45), "total_time": (8.0, 10.5),
            "drying_time": (3.5, 5.0), "maillard_time": (3.0, 4.0),
            "drop_temp": (201, 203),
            "development_time": (0.75, 1.0), "dtr_pct": (0.08, 0.12),
        },
        ## Le temps en plus d'un niveau plus foncé va au développement : la bande
        ## générale reste, le DTR radiant sort plus haut que la table, pensée
        ## pour 12-14 min. Skywalker Delta communauté à 15-18 % de perte : 19-28 %
        ## (2026-10-30). Raccourcir la bande éclaircit le roast, voir skill
        ## physique-torrefaction §6 ter.
        "Medium Light": {
            "development_time": (1.4, 1.6), "dtr_pct": (0.15, 0.20),
        },
        "Medium": {"dtr_pct": (0.19, 0.30)},
        "Medium Dark": {"dtr_pct": (0.19, 0.30)},
        "Dark": {"dtr_pct": (0.19, 0.30)},
        "Very Dark": {"dtr_pct": (0.19, 0.30)},
        "Extremely Dark": {"dtr_pct": (0.19, 0.30)},
    },
)

## Tambour classique — conduction dominante, et repli sans contexte machine.
_TECH_GENERIC: Final[_TechnologyProfile] = _TechnologyProfile(
    name="conduction",
    ror_at_drop_dark=2.0, ror_at_drop_light=3.5,
    ror_drop_floor=0.5, ror_drop_ceiling=None,
)


def _technology_profile(is_radiant_electric: bool) -> _TechnologyProfile:
    """The profile driving every heat-transfer-specific plan decision."""
    return _TECH_RADIANT if is_radiant_electric else _TECH_GENERIC


@dataclass(frozen=True)
class _GreenPairValue:
    """One resolved exclusive pair: the value, and WHICH input produced it.

    `points`/`index` is 0.0 whenever `source` is `_SRC_ABSENT`, so a caller that
    forgets to check the provenance still applies nothing — absence must never
    read as "neutral by luck".
    """
    value: float = 0.0
    source: str = _SRC_ABSENT
    label: str = ""

    @property
    def known(self) -> bool:
        return self.source != _SRC_ABSENT


def _process_key(process_type_lower: str) -> str:
    """The plan's one reading of a bean's process: "decaf", "natural" or "washed".

    Decaf is tested first: it can co-occur with a process word ("decaf washed").
    Honey, pulped natural, wet hulled and the fermented/anaerobic processes group
    with the naturals: they carry the same surface sugars from extended contact
    with the mucilage/fruit. Anything else, an empty process included, is washed.
    The charge and the burner both read it (Tilau, 2026-11-21, audit P3-03).
    """
    if "decaf" in process_type_lower or "decaffeinated" in process_type_lower:
        return "decaf"
    if any(word in process_type_lower for word in (
            "honey", "pulped natural", "wet hulled", "natural", "dry process", "anaerobic",
            "fermentation", "fermented", "carbonic", "maceration", "yeast")):
        return "natural"
    return "washed"


def _apply_burner_notch(lever: str, delta: float, *, heater_dry: float, heater_maillard: float,
                        heater_pre_fc: float, floor_pct: float, heater_max_pct: float,
                        dev_heater_max_pct: float) -> "tuple[float, float, float, tuple[float, float] | None]":
    """The step a tasting asks of the burner: (dry, Maillard, pre-FC, (before, after) of the lever moved).

    Each setpoint keeps its own ceiling: the pre-FC burner, set for development, stays under
    dev_heater_max_pct as the plan bounds it (audit 2026-11-21, P3-04); dry and Maillard under heater_max.
    """
    lo = min(floor_pct, heater_max_pct)

    def _notch(value: float, ceiling: float = heater_max_pct) -> float:
        return _clamp(value + delta, min(lo, ceiling), ceiling)

    if lever == "burner_start_pct":
        before_after = (heater_dry, _notch(heater_dry))
        return before_after[1], heater_maillard, heater_pre_fc, before_after
    if lever == "burner_before_fc_pct":
        before_after = (heater_pre_fc, _notch(heater_pre_fc, min(heater_max_pct, dev_heater_max_pct)))
        return heater_dry, _notch(heater_maillard), before_after[1], before_after
    return heater_dry, heater_maillard, heater_pre_fc, None


_DENSITY_RANGE_G_L: tuple[float, float] = (250.0, 1000.0)   # a bean density within physical reason


def _density_or_reference(density_g_l: "float | None") -> float:
    """The bean density the plan's formulas read: the measured one, else the reference bean.

    Unmeasured is 0.0 (the bean fields' sentinel); read as 0 g/L it set the drum
    to a fifth of its range and lowered the RoR at drop (audit 2026-11-21, P3-01).
    Tilau: without a measure, an average density, DENSITY_REF_G_L.
    """
    density = _plausible_reading(density_g_l, *_DENSITY_RANGE_G_L, "bean density")
    return DENSITY_REF_G_L if density is None else density


def _plausible_reading(value: "float | None", lo: float, hi: float,
                       label: str) -> "float | None":
    """A reading, or None when it is absent OR outside physical reason.

    `0.0` is the codebase-wide "not measured" sentinel for bean fields — absent,
    not implausible, so it is silent. An out-of-window value is a DATA ERROR and
    is both dropped and logged: the corpus carries entry mistakes (ambientTemp
    526 °C), and clamping such a value into range would quietly turn a typo into
    an extreme-but-legal input, which is worse than ignoring it.
    """
    if value is None or float(value) == 0.0:
        return None
    if not (lo <= float(value) <= hi):
        _logd.warning(f"RoastPlan: {label} {float(value):.2f} out of plausible "
                      f"range [{lo:g}, {hi:g}] — ignored")
        return None
    return float(value)


def _resolve_green_moisture(moisture_pct: "float | None") -> _GreenPairValue:
    """The bean's WATER MASS, in points of moisture, positive = wetter.

    No fallback: aw is not a second reading of it. Not measured, no effect.
    """
    _moisture = _plausible_reading(moisture_pct, 5.0, 20.0, "bean moisture")
    if _moisture is None:
        return _GreenPairValue()
    return _GreenPairValue(
        _clamp(_moisture - _MOISTURE_NEUTRAL, -_MOISTURE_POINTS_MAX, _MOISTURE_POINTS_MAX),
        _SRC_MEASURED, f"moisture {_moisture:.1f}%")


def _resolve_green_aw(water_activity: "float | None") -> _GreenPairValue:
    """The STATE of that water — its free fraction — in index of 0.05 aw.

    Owns airflow and early convection: how readily water leaves, not how much
    there is. Never touches the energy budget, never converts to moisture points.
    """
    _aw = _plausible_reading(water_activity, 0.10, 1.0, "bean water activity")
    if _aw is None:
        return _GreenPairValue()
    return _GreenPairValue(
        _clamp((_aw - _AW_NEUTRAL) / _AW_PER_INDEX, -_AW_INDEX_MAX, _AW_INDEX_MAX),
        _SRC_MEASURED, f"aw {_aw:.2f}")


def _resolve_green_structure(density_g_l: "float | None",
                             culture_altitude_m: "float | None") -> _GreenPairValue:
    """Bean structure as a dimensionless index, positive = denser/harder.

    Density wins when measured; culture altitude is the fallback; neither means
    no effect. The altitude fallback is CENTRED and BOUNDED like the measurement
    it stands in for — the old `max(0, alt-1000)/200` was always positive and
    effectively unbounded, so at 1800 m it alone spent +4.0 °C of the ±5 cap and
    no bean could ever read as "less dense than neutral" through it.

    The fallback is also WEIGHTED DOWN, because altitude causes nothing: the
    tree answers to light, to mean temperature, to the day/night swing and to
    how fast the cherry ripens, and a coffee grown at 200 m in an ocean current
    reaches the density of one grown at 1500 m. Measured against the reference
    catalogue it agrees with density only about a fifth of the way, so it is
    given a fifth of a measurement's voice: enough to lean the plan, never
    enough to invert it. See `_STRUCTURE_PROXY_WEIGHT`.
    """
    _density = _plausible_reading(density_g_l, *_DENSITY_RANGE_G_L, "bean density")
    if _density is not None:
        if _density < _STRUCTURE_DEAD_BAND_LOW:
            _index = ((_density - _STRUCTURE_DEAD_BAND_LOW)
                      / _STRUCTURE_DENSITY_PER_INDEX)
        elif _density > _STRUCTURE_DEAD_BAND_HIGH:
            _index = ((_density - _STRUCTURE_DEAD_BAND_HIGH)
                      / _STRUCTURE_DENSITY_PER_INDEX
                      * _STRUCTURE_DENSE_SLOPE_WEIGHT)
        else:
            _index = 0.0
        return _GreenPairValue(
            _clamp(_index, -_STRUCTURE_INDEX_MAX, _STRUCTURE_INDEX_MAX),
            _SRC_MEASURED, f"density {_density:.0f} g/L")
    _altitude = _plausible_reading(culture_altitude_m, 1.0, 3500.0, "culture altitude")
    if _altitude is not None:
        _index = (_altitude - _STRUCTURE_ALT_NEUTRAL) / _STRUCTURE_ALT_PER_INDEX
        _index = _clamp(_index, -_STRUCTURE_INDEX_MAX, _STRUCTURE_INDEX_MAX)
        return _GreenPairValue(
            _index * _STRUCTURE_PROXY_WEIGHT,
            _SRC_PROXY, f"altitude {_altitude:.0f} m")
    return _GreenPairValue()

## RETIRÉ le 2026-08-11 — il y avait ici un seuil `_BT_TRUSTED_MIN_G = 270 g`
## sous lequel aucun roast n'était appris, au motif que la sonde BT perdait le
## contact avec la masse de grain. Le défaut n'était pas la MASSE mais la
## POSITION du grain : en surélevant légèrement les pieds arrière du Skywalker,
## l'inclinaison tasse le lot vers l'avant et la sonde reste immergée, petit lot
## compris. Un petit lot correctement chargé s'apprend donc comme un autre.
## Ne pas réintroduire de seuil de masse : si l'artefact de sonde doit être
## écarté, il faut le mesurer sur le roast lui-même, pas le présumer du poids.


@dataclass(frozen=True)
class _PlanSource:
    """Where one plan value came from: a KEY for the code, a LABEL for the eye.

    Two roles, two strings: the key is written for the code, never translated
    and never carries a count; the label is written for a human, carries the
    sample count and is free to be reworded at any time.

    Keys, by increasing support — the three tiers `_choose_coherent_history`
    grades plus the two ends:

    ==========  ===========================================================
    grid        nothing usable in the history; reference values
    reference   one real roast, shown to the operator but not adopted
    blend       two roasts, adopted half-way with the grid
    learned     three or more, the cohort's representative adopted as it is
    skeleton    real roasts, but only their thermal geometry (no logged hand)
    coherence   not history: rebuilt from the first-crack anchor
    ==========  ===========================================================
    """
    key:   str
    n:     int = 0
    label: str = ""

    def __str__(self) -> str:
        # Anything that still interpolates a source renders the label, so a
        # missed call site degrades to the old display text, never to a raw
        # repr in front of the operator.
        return self.label or self.key

    @property
    def is_grid(self) -> bool:
        return self.key == _SRC_GRID


_SRC_GRID:      Final[str] = "grid"
_SRC_REFERENCE: Final[str] = "reference"
_SRC_BLEND:     Final[str] = "blend"
_SRC_LEARNED:   Final[str] = "learned"
_SRC_SKELETON:  Final[str] = "skeleton"
#: Not history at all: the drop was rebuilt from the FC anchor because the
#: learned one was geometrically unreachable. Scores as grid on purpose.
_SRC_COHERENCE: Final[str] = "coherence"

#: The one instance every "nothing learned" path returns.
_SOURCE_GRID: Final[_PlanSource] = _PlanSource(_SRC_GRID, 0, "grid")

#: Label prefix of a plan built on the operator's reference roast. Its key is
#: _SRC_LEARNED (it scores and gates as learned); the label is what a roast's
#: snapshot keeps to say it was planned from the reference.
OPERATOR_REFERENCE_LABEL: Final[str] = "operator reference"
#: Count a reference stands for: its values are adopted as-is, never blended.
_REFERENCE_ADOPTION_N: Final[int] = 3


def _clamp(value: float, between_min: float, between_max: float) -> float:
    return max(between_min, min(between_max, value))

def _mean(low:float, high:float) -> float:
    return (low + high) * 0.5

# P0 learning rules kept pure so legacy logs and sensor glitches are
# handled identically by the scanner and by focused regression tests.
def _learning_log_is_eligible(data: dict) -> bool:
    if data.get("tilau_simulated") is True:
        return False
    if data.get("tilau_exclude_learning") is True or recorded_style(data):
        return False
    return _room_is_plausible(data.get("computed") or {}, str(data.get("mode", "C")) == "F")


def _room_is_plausible(computed: dict, log_is_f: bool) -> bool:
    """The roast's room readings are real ones: the temperature judged in °C whatever the
    file's unit (computed values carry the LOG's unit), the humidity in its own range."""
    try:
        temp = float(computed.get("ambient_temperature", 0.0) or 0.0)
        humidity = float(computed.get("ambient_humidity", 0.0) or 0.0)
    except (TypeError, ValueError):
        return False
    if temp == 0.0:
        return False
    temp_c = fromFtoCstrict(temp) if log_is_f else temp
    return -10.0 <= temp_c <= 60.0 and 0.0 < humidity <= 100.0


def _selected_roast_color(data: dict) -> "tuple[float | None, str | None]":
    """Return the selected raw colour and its measurement basis.

    A positive ground reading has priority; whole-bean colour is only a
    fallback. Conversion to Agtron is deliberately left to the single caller.
    """
    for key, basis in (("ground_color", "ground"), ("whole_color", "whole")):
        try:
            value = float(data.get(key, 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if value > 0.0:
            return value, basis
    return None, None


def _fit_fc_charge_regression(charges: "list[float]", fcs: "list[float]",
                              planned_charge_c: "float | None" = None) -> dict:
    """Validate an FC/charge regression against leave-one-out median baseline.

    ⚠️ Every roast takes part, small batches included — the rear-elevation
    loading technique keeps the probe immersed, so batch mass is not a reason
    to distrust a reading (doctrine corrected 2026-08-11).

    Leave-one-out remains the ONLY gate, and it has a known blind spot worth
    remembering: a systematic probe artefact is systematically predictable, so
    validation rewards it instead of refusing it. Should such an artefact ever
    need excluding again, detect it on the roast itself — never presume it from
    the batch weight.

    A roast whose charge BT was not recorded reads 0: it is not a charge, and
    its pair is left out.
    """
    if len(charges) == len(fcs):
        kept = [i for i, charge in enumerate(charges) if float(charge) > 0.0]
        charges, fcs = [charges[i] for i in kept], [fcs[i] for i in kept]
    result = {"n": min(len(charges), len(fcs)), "charge_range_c": 0.0,
              "charge_min_c": None, "charge_max_c": None,
              "regression_mae_c": None, "baseline_mae_c": None,
              "status": "refused", "reason": "insufficient samples",
              "slope": None, "offset": None}
    if len(charges) != len(fcs) or len(charges) < 5:
        return result
    x = [float(v) for v in charges]
    y = [float(v) for v in fcs]
    span = max(x) - min(x)
    result["charge_range_c"] = round(span, 2)
    result["charge_min_c"] = round(min(x), 2)
    result["charge_max_c"] = round(max(x), 2)
    if span < 10.0:
        result["reason"] = "charge range below 10°C"
        return result
    if planned_charge_c is not None and not (min(x) - 2.0 <= planned_charge_c
                                              <= max(x) + 2.0):
        result["reason"] = "planned charge outside observed range"
        return result
    regression_errors: list[float] = []
    baseline_errors: list[float] = []
    for i in range(len(x)):
        train_x = x[:i] + x[i + 1:]
        train_y = y[:i] + y[i + 1:]
        if max(train_x) - min(train_x) <= 0.0:
            result["reason"] = "zero training variance"
            return result
        slope, offset = polyfit_line(train_x, train_y)
        regression_errors.append(abs(slope * x[i] + offset - y[i]))
        baseline_errors.append(abs(median(train_y) - y[i]))
    reg_mae = mean(regression_errors)
    base_mae = mean(baseline_errors)
    result["regression_mae_c"] = round(reg_mae, 3)
    result["baseline_mae_c"] = round(base_mae, 3)
    if base_mae <= 0.0 or reg_mae > base_mae * 0.9:
        result["reason"] = "leave-one-out improvement below 10%"
        return result
    slope, offset = polyfit_line(x, y)
    result.update(status="adopted", reason="validated", slope=round(float(slope), 4),
                  offset=round(float(offset), 2))
    return result


def _heater_authority_notes(pre_fc_values: "list[float]",
                            support_threshold: "float | None",
                            caution_threshold: "float | None",
                            roaster_name: str = "") -> "list[str]":
    """Describe low heater authority before FC without changing a setpoint.

    The thresholds are a MACHINE observation and only exist on machines that
    have been measured — today the Skywalker V2 alone (45 / 50 %). The note is
    therefore worded neutrally and filled from the roaster it is talking about:
    naming one machine inside the sentence made every other roaster that ever
    declares these fields quote the Skywalker at its owner, and it silently
    contradicted the values actually being applied.
    """
    if support_threshold is None or caution_threshold is None or not pre_fc_values:
        return []
    machine = roaster_name or _tr(QT_TRANSLATE_NOOP(
        "tilauscope_roast_plan", "this roaster"))
    low = min(pre_fc_values)
    if low < support_threshold:
        return [_tr(QT_TRANSLATE_NOOP(
            "tilauscope_roast_plan",
            "Below about {0}% on the {1}, the remaining heater power generally no longer sustains the rate of rise. This is a low-authority zone, not an electrical cut-off.")).format(
            f"{support_threshold:.0f}", machine)]
    if low < caution_threshold:
        return [_tr(QT_TRANSLATE_NOOP(
            "tilauscope_roast_plan",
            "The planned pre-first-crack heater enters the {0}–{1}% low-margin zone on the {2}.")).format(
            f"{support_threshold:.0f}", f"{caution_threshold:.0f}", machine)]
    return []


def _cohort_profile_vector(profile: dict) -> dict[str, float]:
    """Flatten the robust dimensions used to compare complete roast profiles."""
    keys = (
        "dry_time_min", "maillard_time_min", "dev_time_min",
        "heater_dry", "heater_maillard", "heater_dev", "heater_fc",
        "airflow_dry", "airflow_maillard", "airflow_dev",
        "fc_bt_c", "drop_bt_c", "drop_ror_c",
    )
    out: dict[str, float] = {}
    for key in keys:
        value = profile.get(key)
        if value is not None and math.isfinite(float(value)):
            out[key] = float(value)
    for etype, per_fraction in (profile.get("dev_trajectory") or {}).items():
        if int(etype) not in (0, 3):  # air and heater define the control shape
            continue
        for fraction, value in per_fraction.items():
            out[f"trajectory_{int(etype)}_{float(fraction):.2f}"] = float(value)
    return out


def _select_cohort_medoid(profiles: "list[dict]") -> "dict | None":
    """Return the real roast minimizing total robust distance to its cohort.

    Every dimension is normalized by its cohort MAD. If MAD collapses to zero
    because most roasts share a value, the largest absolute deviation supplies
    a unit-free fallback scale; fully constant dimensions still add zero.
    Missing optional dimensions are ignored pairwise; the mean shared distance
    prevents sparse rows from being favoured merely because they expose fewer
    values.
    """
    if not profiles:
        return None
    vectors = [_cohort_profile_vector(profile) for profile in profiles]
    dimensions = sorted({key for vector in vectors for key in vector})
    scales: dict[str, float] = {}
    for key in dimensions:
        values = [vector[key] for vector in vectors if key in vector]
        centre = float(median(values))
        deviations = [abs(value - centre) for value in values]
        mad = float(median(deviations))
        scales[key] = mad if mad > 1e-9 else max(max(deviations, default=0.0), 1.0)

    totals: list[float] = []
    for i, vector_i in enumerate(vectors):
        pair_distances: list[float] = []
        for j, vector_j in enumerate(vectors):
            if i == j:
                continue
            shared = vector_i.keys() & vector_j.keys()
            if not shared:
                continue
            pair_distances.append(float(mean([
                abs(vector_i[key] - vector_j[key]) / scales[key] for key in shared
            ])))
        totals.append(sum(pair_distances) if pair_distances else 0.0)
    winner = min(range(len(profiles)), key=lambda i: (totals[i], str(profiles[i].get("id", ""))))
    selected = copy.deepcopy(profiles[winner])
    selected["medoid_distance"] = round(totals[winner], 4)
    return selected


def _select_two_roast_reference(profiles: "list[dict]", planned_mass_g: float,
                                target_agtron: float) -> "dict | None":
    """Choose one real roast for the cautious two-observation grid blend."""
    if not profiles:
        return None
    def score(profile: dict) -> tuple[float, str]:
        mass_scale = max(planned_mass_g, 1.0)
        mass_gap = abs(float(profile.get("batch_g") or planned_mass_g) - planned_mass_g) / mass_scale
        colour_gap = abs(float(profile.get("agtron") or target_agtron) - target_agtron) / 10.0
        return mass_gap + colour_gap, str(profile.get("id", ""))
    return copy.deepcopy(min(profiles, key=score))


def _tasting_under_reference(change: "dict | None", reference_used: bool
                             ) -> "tuple[dict | None, bool]":
    """(change kept, change skipped) once the plan stands on the reference roast.

    A roast that strayed from the reference is corrected by going back to it,
    so its tasting change is dropped. A roast planned from the reference and
    still off says the reference no longer reproduces, and a defect noted on
    the reference itself cannot be corrected by it: either change applies on top.
    """
    if (change is None or not reference_used or change.get("planned_from_reference")
            or change.get("of_reference")):
        return change, False
    return None, True


def _choose_coherent_history(profiles: "list[dict]", planned_mass_g: float,
                             target_agtron: float, reference_roast_uuid: str = ""
                             ) -> "tuple[dict | None, int, _PlanSource, str | None]":
    """Apply the P1 cohort-basis and 0/1/2/3+ fallback policy.

    The third element grades the support: see _PlanSource for why it carries a
    stable key alongside the label the plan prints.

    The operator's reference roast, when it is among the candidates, is chosen
    over the medoid whatever the count: a roast tasted good is the quality
    signal the medoid lacks. Its colour basis decides the cohort.
    """
    if reference_roast_uuid:
        for profile in profiles:
            if profile.get("roast_uuid") == reference_roast_uuid:
                basis = profile.get("color_basis")
                count = sum(1 for p in profiles if p.get("color_basis") == basis)
                return (copy.deepcopy(profile), count,
                        _PlanSource(_SRC_LEARNED, count,
                                    f"{OPERATOR_REFERENCE_LABEL} (n={count})"), basis)
    ground = [profile for profile in profiles if profile.get("color_basis") == "ground"]
    whole = [profile for profile in profiles if profile.get("color_basis") == "whole"]
    if len(ground) >= 2:
        cohort, basis = ground, "ground"
    elif whole:
        cohort, basis = whole, "whole"
    else:
        cohort, basis = ground, ("ground" if ground else None)
    count = len(cohort)
    if count >= 3:
        return (_select_cohort_medoid(cohort), count,
                _PlanSource(_SRC_LEARNED, count, f"medoid (n={count})"), basis)
    if count == 2:
        return (_select_two_roast_reference(cohort, planned_mass_g, target_agtron),
                count, _PlanSource(_SRC_BLEND, count, "grid/profile blend (n=2)"), basis)
    if count == 1:
        return (copy.deepcopy(cohort[0]), count,
                _PlanSource(_SRC_REFERENCE, count, "reference only (n=1)"), basis)
    return None, 0, _SOURCE_GRID, None

def heat_soak_correction(minutes_since_drop: float, thermal_mass: float,
                         heat_retention: float) -> tuple[float, int, float]:
    """
    Correction back-to-back (°C interne) — modèle validé 2026-07-04.

    Au batch 2+, le fût gorgé de chaleur rend la même BT de charge plus
    énergétique : on charge plus bas et on part burner réduit, avec une
    décroissance exponentielle sur le temps d'attente depuis le DROP :

        soak    = exp(−Δt / τ),  τ = 12 + 30 × moy(thermal_mass, heat_retention)  [min]
        Δcharge = −(4 + 6 × moy) × soak   [°C, plancher −10]
        Δheater = −round(5 × soak)        [%]

    Skywalker ≈ (τ 25 min, −6 °C max) ; fût fonte ≈ (τ 40 min, −9 °C max).
    Sous 5 % de soak la correction est nulle (machine considérée neutre).
    Retourne (delta_charge_c ≤ 0, delta_heater_pct ≤ 0, tau_min). Consommé par
    generate_roast_plan et par la reco d'attente de la page cooling.
    """
    mr = max(0.0, min(1.0, (thermal_mass + heat_retention) / 2.0))
    tau = 12.0 + 30.0 * mr
    soak = math.exp(-max(0.0, minutes_since_drop) / tau)
    if soak < 0.05:
        return 0.0, 0, tau
    dcharge = max(-10.0, -(4.0 + 6.0 * mr) * soak)
    dheater = -int(round(5.0 * soak))
    return dcharge, dheater, tau

@dataclass(frozen=True)
class _GreenMoistureEffect:
    """Deltas from the bean's WATER MASS — the energy budget — all zero when
    the moisture was not measured.

    The charge is not here: it is driven from inside the charge modulation, so
    the term cannot collide with the heat soak past the band clamp. Airflow is
    not here either: it belongs to the aw (evaporation, not energy).
    """
    d_dry_time_min:      float = 0.0
    d_heater_dry_pct:    float = 0.0
    ## Élan à travers le crack : le grain tient encore ~4-5 % d'eau au FC, et
    ## c'est cette vapeur sous pression qui le fait éclater. Un lot humide perd
    ## son élan là (Arnephy) — la vapeur a une chaleur massique assez élevée
    ## pour absorber l'énergie qu'on y pousse.
    d_heater_fc_pct:     float = 0.0
    ## Corps : moins d'eau = moins de pression interne = le mur de pression ne
    ## se bâtit pas = tasse plate, indépendamment du développement (Hoos). Son
    ## levier de corps est la durée de Maillard, pas la chaleur.
    d_maillard_time_min: float = 0.0

@dataclass(frozen=True)
class _PhaseDurationCalibration:
    """Result of the cross-roast timing calibration and the physical duration
    floors that follow it (banc 2026-08-05): the final drying/Maillard
    durations, where they came from, the two calibration heater nudges, and
    the operator notes for the caller to append to history["actions"]."""
    dry_time_min:       float
    maillard_time_min:  float
    timing_source:      "_PlanSource"
    cal_heater_dry_pct: float
    cal_heater_mai_pct: float
    notes: "list[str]"


@dataclass(frozen=True)
class _EnvelopeTiming:
    """Durations and slopes deduced from the technology's RoR envelope (lot 4).

    The envelope constrains, the durations follow — see _envelope_timing.
    `dev_delta_c` is the rise development is allowed to make, from which the
    drop temperature is worked out instead of being read off a colour band."""
    dry_time_min:      float
    maillard_time_min: float
    dry_ror_c:         float
    maillard_ror_c:    float
    fc_entry_ror_c:    float
    dev_delta_c:       float
    ## Le séchage a été rallongé pour ne pas passer sous le Maillard (recours).
    drying_stretched:  bool = False
    ## Le Maillard a été resserré sur la durée du séchage (cas normal).
    maillard_compressed: bool = False
    ## Décalage à appliquer au DRY END pour que la courbe reste descendante.
    dry_bt_shift_c:    float = 0.0

@dataclass(frozen=True)
class _ChargeSetup:
    """Charge band by process, bean/ambient modulation (capped), and
    inter-batch heat-soak correction (banc 2026-08-05).

    `nominal_temperature_c` is the pre-modulation band midpoint, BEFORE the
    cultivar-family prior: it is still needed by the caller after this stage
    returns, for the FC regression, which the original code interleaves
    between the band and the modulation — and that regression is learned from
    charges actually practised, so a declared prior has no business shifting
    it. `temperature_c` is the final charge BT, family prior, modulation and
    heat soak included. `band` is the process band the modulation is clamped
    into."""
    band: "tuple[float, float]"
    nominal_temperature_c: float
    temperature_c: float
    soak_dcharge_c: float = 0.0
    soak_dheater_pct: int = 0
    soak_tau_min: float = 0.0
    ## Ce que la famille de cultivar a réellement déplacé, pour que l'opérateur
    ## voie le prior au lieu de le subir. Vide/0 = aucune famille reconnue.
    family_name: str = ""
    family_delta_c: float = 0.0

@dataclass(frozen=True)
class _DropAndDevRor:
    """Learned-drop adoption from measured colours, the FC→DROP coherence
    rebuild, and the development/drop RoR derivation (banc 2026-08-05): the
    final drop BT and its source, the development RoR, the RoR at drop and
    its source, and the operator notes for the caller to append to
    history["actions"]."""
    drop_bt_temperature: float
    drop_source: "_PlanSource"
    dev_ror: float
    drop_ror: float
    drop_ror_source: "_PlanSource"
    notes: "list[str]"

@dataclass(frozen=True)
class _BurnerSetpoints:
    """Grid/learned burner setpoints for dry/Maillard/dev, the Maillard energy
    floor, and the learned pre-FC setpoint (banc 2026-08-05).

    `floor` and `heater_max_pct` are still needed by the caller after this
    stage returns: `floor` for the anticipated heater ramp and the Dev Ramp
    further down, `heater_max_pct` as the clamp ceiling for every later
    burner adjustment (pre-DE gesture, Dev Ramp coherence, heater ramp).
    `dev_free_pct` is the pre-floor development setpoint (the original
    code's `_h_dev_free`), still needed by the caller's Dev Ramp coherence
    recalculation to detect whether that later step raised heater_dev
    further. `heater_tp` is derived here (it only depends on heater_dry and
    is_light_roast) even though the original code computed it inline right
    after the floor — grouping it with the setpoints it derives from is the
    point of this stage."""
    heater_dry: float
    heater_maillard: float
    heater_dev: float
    heater_pre_fc: float
    heater_tp: float
    heater_source: "_PlanSource"
    heater_fc_source: "_PlanSource"
    floor: FloorProfile
    heater_max_pct: float
    dev_free_pct: float
    notes: "list[str]"

@dataclass(frozen=True)
class _HeaterRamp:
    """Anticipated heater ramp geometry (BT-anchored pre-FC anchor, Dev Ramp
    coherence), the learned pre-dry-end anti-flick gesture, and the built
    heater ramp itself (banc 2026-08-05).

    `pre_fc_c` (the original code's `_pre_fc_c`) is still needed by the
    caller after this stage returns: the airflow ramp further down anchors
    its own pre-FC BT waypoint on it. `heater` is the formatted
    [dry%, mai%, dev%] summary list — built AFTER the Dev Ramp coherence
    adjustment raises heater_dev, so it never publishes a development power
    the ramp doesn't hold. `heater_pre_de`, `pre_de_active`, `de_lead_sec`
    and `de_step_pct` are the learned pre-dry-end gesture, still needed by
    the caller's plan summary dict and re-plan context."""
    heater_pre_fc: float
    heater_dev: float
    heater: "list[str]"
    heater_ramp: "list[dict]"
    fc_anticipation_sec: float
    pre_fc_c: float
    heater_pre_de: float
    pre_de_active: bool
    de_lead_sec: float
    de_step_pct: float
    notes: "list[str]"

@dataclass(frozen=True)
class _DrumSpeed:
    """Drum speed — UNE valeur de SETUP (item B, Bench-Integration), banc
    2026-08-05: chosen once at charge from batch weight and density, then
    held for all three phases (never an in-roast drum gesture — see the
    doctrine comment inside the method). Returns the [dry, mai, dev] drum
    percentage list, identical across the three columns, or the "--" skip
    marker on machines without a variable-speed drum."""
    drum_speed_pct: "list[str]"

@dataclass(frozen=True)
class _AirflowExtraction:
    """Airflow/extraction base values (roaster airflow-dependency-scaled),
    the shared learned-trajectory helper, the Maillard Air Ramp and the
    Development Ramp (banc 2026-08-05) — see the method for the doctrine
    comments (airflow supports the thermal reaction on this machine, the
    Maillard ramp opening only ~40% of the total rise, the development
    ramp's burner-hold/air-support coupling).

    `airflow`, `extraction` and `airwave_mode` are the formatted [dry, mai,
    dev] summary lists (extraction/airwave_mode reflect the AirWave
    recommendation when present, overriding the computed extraction
    values). `air_ramp` and `dev_ramp` are the BT-anchored step lists;
    `dev_ramp_source` records whether the Dev Ramp target came from learned
    history or the default column."""
    airflow: "list[str]"
    extraction: "list[str]"
    airwave_mode: "list[str]"
    air_ramp: "list[dict]"
    dev_ramp: "list[dict]"
    dev_ramp_source: "_PlanSource"

@dataclass(frozen=True)
class _PlanConfidence:
    """History support, tolerance factor, and the heat-soak operator note.

    `level` and `tol_factor` feed both the coach's relative RoR bands and
    the EOR adherence bilan further down; `display` is the operator-facing
    string (PDF, tooltips); `soak_note` is appended to history["actions"]
    by the caller, exactly like the other stages' notes."""
    level: str
    tol_factor: float
    display: str
    soak_note: "str | None"

def reference_roast(bean: GreenBean, beancave_directory: str) -> "tuple[str, str]":
    """(roastUUID, status) of the bean's reference roast; ('', '') when it has none.

    A reference counts only while its tasting still reads Yes: a verdict
    changed since, or a tasting lost, leaves the plan on its usual history.
    """
    ref = str(getattr(bean, "reference_roast_uuid", "") or "")
    if not ref:
        return "", ""
    try:
        tasting = tasting_log.load(beancave_directory).entries.get(ref)
    except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
        _logd.warning(f"reference tasting lookup skipped: {e}")
        tasting = None
    if tasting is None:
        return "", "no_tasting"
    if tasting.verdict != "yes":
        return "", "not_tasted_yes"
    return ref, "not_eligible"


class RoastPlanEngine:
    """The roast plan: what past roasts of the coffee teach, and the plan for the next one.

    Everything the host application knows comes in at construction; the desktop
    subclass (tilauscope.roast_plan_model.TilauScopeRoastPlan) reads the same
    things live from Artisan and its settings.
    """

    def __init__(self, roaster_ctx: RoasterContext | None = None, *, alog_directory: str = "",
                 beancave_directory: str = "", mode: str = "C",
                 roast_destination: str = "", ror_settings: RoRSettings | None = None,
                 recording: bool = False):

        self.phases = ["UNKNOWN","DRY","MAILLARD","DEVELOPMENT"]

        self.alog_directory = Path(alog_directory)
        self.beancave_directory = beancave_directory
        self._destination_setting = roast_destination
        self.ror_settings = ror_settings or RoRSettings()
        self.recording = recording
        ## Destination du café. Lue en réglage plutôt que passée en paramètre :
        ## les trois appelants de generate_roast_plan (dont le replan en cours de
        ## roast) restent inchangés. Relue à CHAQUE plan — le moteur est mis en
        ## cache par ses appelants, donc une valeur figée ici resterait celle du
        ## premier plan alors que l'utilisateur peut changer de destination.
        self.roast_destination: str = self._read_roast_destination()
        self.mode = mode

        # ── Roaster context — single source of truth for machine-specific maths ──
        # Loaded via RoasterManager so the plan never hard-codes machine constants.
        self._roaster_ctx = roaster_ctx

        # ── Historical-analysis memoisation ──────────────────────────────────
        # _analyze_historical_roasts scans every .alog (uuid match + full parse)
        # — expensive, and it only depends on (bean, colour target, charge
        # weight), NOT on ambient conditions. Ambient-triggered plan
        # regenerations during PREHEAT/DRY therefore hit this cache instead of
        # re-reading the log directory on the UI thread. Scoped to this
        # instance's lifetime (a roast session): new alogs only appear after
        # DROP, when no regeneration can happen anymore.
        self._history_cache: dict[tuple, dict | None] = {}
        # Previous harvest per bean uuid, resolved once: the catalogue is a file.
        self._previous_crop_cache: dict[str, GreenBean | None] = {}
        # Tasting change per bean uuid, resolved once: tastings.json is a file.
        self._tasting_change_cache: dict[str, dict | None] = {}

        # Corpus index snapshot, resolved lazily and held for this instance's
        # lifetime. It is the pre-filter for every historical scan below.
        self._index_snapshot: "dict[str, AlogMetadata] | None" = None

    # ── What the host supplies; the desktop subclass reads each one live ──────

    def _current_mode(self) -> str:
        """The unit the plan works in, 'C' or 'F'."""
        return self.mode

    def _ror_settings(self) -> RoRSettings:
        """The settings the plan reads past roasts' RoR with."""
        return self.ror_settings

    def _beancave_directory(self) -> str:
        return self.beancave_directory

    def _cave_beans(self) -> list:
        """The coffees of the BeanCave, for the previous crop; none without a readable file."""
        if not self.beancave_directory:
            return []
        try:
            text = (Path(self.beancave_directory).expanduser() / "beancave.json").read_text(encoding="utf-8")
            return from_json(BeanCaveContainer, text.lstrip("\ufeff")).green_beans or []
        except (OSError, ValueError) as e:
            _logd.error(f"RoastPlan: beancave.json unreadable: {e}")
            return []

    def _load_index(self, directory: Path) -> "dict[str, AlogMetadata]":
        """The roast folder's index entries, by file path."""
        return scan_directory(directory)

    def _read_roast_destination(self) -> str:
        """Destination of the coffee, normalised on the table of bonuses."""
        _dest = str(self._destination_setting or "").strip().lower()
        return _dest if _dest in _DEV_DESTINATION_BONUS_SEC else _DEV_DESTINATION_DEFAULT

    def _destination_for(self, bean: GreenBean) -> str:
        """The coffee's own destination, else the last one chosen."""
        _dest = str(getattr(bean, "destination", "") or "").strip().lower()
        return _dest if _dest in _DEV_DESTINATION_BONUS_SEC else self._read_roast_destination()

    def _list_alogs(self):
        if not self.alog_directory or not Path(self.alog_directory).is_dir():
            return []
        return [f for f in Path(self.alog_directory).iterdir() if f.is_file() and f.suffix == '.alog']

    # ── Corpus index ─────────────────────────────────────────────────────────
    # Every quality filter below reads scalars the index already holds (green
    # weight, charge BT, TP temps, ambient, learning flags, bean field). Testing
    # them BEFORE opening the profile is what keeps plan generation off the
    # 240 KB-per-log parse path: only the handful of logs that survive is read.

    def _index_records(self) -> "dict[str, AlogMetadata]":
        """Index snapshot for the current alog directory. Never blocks on disk."""
        if self._index_snapshot is None:
            try:
                self._index_snapshot = self._load_index(Path(self.alog_directory))
            except Exception as exc:  # noqa: BLE001 — no index is not an error
                _logd.debug(f"RoastPlan: corpus index unavailable ({exc})")
                self._index_snapshot = {}
        return self._index_snapshot

    def _index_meta(self, log) -> "AlogMetadata | None":
        return self._index_records().get(str(log))

    @staticmethod
    def _meta_charge_bt_c(meta: "AlogMetadata") -> float:
        """Charge BT normalised to °C — computed values carry the LOG's unit."""
        raw = float(meta.computed.get("CHARGE_BT", 0.0) or 0.0)
        return fromFtoCstrict(raw) if (meta.mode == "F" and raw > 0.0) else raw

    @staticmethod
    def _meta_learning_eligible(meta: "AlogMetadata") -> bool:
        """Index-side mirror of _learning_log_is_eligible()."""
        if meta.simulated or meta.exclude_learning:
            return False
        return _room_is_plausible(meta.computed or {}, meta.mode == "F")

    def _prefilter_logs(self, logs, *, charge_weight_g: float = 0.0,
                        weight_tol_ratio: "float | None" = None,
                        weight_tol_abs: "float | None" = None,
                        require_eligible: bool = True,
                        process_needle: str = "") -> list:
        """Drop the logs the in-loop filters would reject anyway.

        Conservative by construction: a log with no index entry is KEPT, so the
        full path stays authoritative and a stale or missing index can only cost
        time, never change which roasts the plan learns from.
        """
        records = self._index_records()
        if not records:
            return list(logs)
        _is_radiant = (self._roaster_ctx.is_radiant_electric
                       if self._roaster_ctx is not None else None)
        kept = []
        for log in logs:
            meta = records.get(str(log))
            if meta is None:
                kept.append(log)
                continue
            if require_eligible and not self._meta_learning_eligible(meta):
                continue
            charge_bt_c = self._meta_charge_bt_c(meta)
            if 0.0 < charge_bt_c < 150.0:
                continue
            if process_needle and process_needle not in meta.bean_field.lower():
                continue
            if charge_weight_g > 0.0 and (weight_tol_ratio is not None
                                          or weight_tol_abs is not None):
                if meta.weight_in_g <= 0.0:
                    continue
                delta = abs(meta.weight_in_g - charge_weight_g)
                if weight_tol_abs is not None and delta > weight_tol_abs:
                    continue
                if (weight_tol_ratio is not None
                        and delta / charge_weight_g > weight_tol_ratio):
                    continue
            if _is_radiant is not None:
                tp_bt = float(meta.computed.get("TP_BT", 0.0) or 0.0)
                tp_et = float(meta.computed.get("TP_ET", 0.0) or 0.0)
                if tp_bt > 0.0 and tp_et > 0.0:
                    tp_delta = (tp_et - tp_bt) / (1.8 if meta.mode == "F" else 1.0)
                    if _is_radiant and tp_delta < -5.0:
                        continue
                    if not _is_radiant and tp_delta > 5.0:
                        continue
            kept.append(log)
        return kept

    def _load_phase_times(self, file_name):
        """Load a profile and derive its phase_times — no RoR, no smoothing.

        _get_delta_bt() computes the whole smoothed RoR series; callers that
        only need the phase boundaries (the cohort burner scan) paid that for
        nothing. Sets self.lastprofiledata exactly like _get_delta_bt does, so
        _extract_phase_heater() reads the same profile afterwards.
        """
        try:
            with open(file=Path(self.alog_directory) / file_name, encoding="utf-8") as f:
                self.lastprofiledata = (ast.literal_eval(f.read()))
        except (OSError, ValueError, SyntaxError) as exc:
            _logd.debug(f"_load_phase_times: unreadable {file_name} ({exc})")
            return None
        ti = normalize_timeindex(self.lastprofiledata.get("timeindex", []))
        tx = self.lastprofiledata.get("timex", [])
        if (not tx or not marked(ti, RoastingPhase.CHARGE)
                or not marked(ti, RoastingPhase.DROP)):
            return None
        if ti[RoastingPhase.DROP] <= ti[RoastingPhase.CHARGE]:
            return None  # zero-length roast — _get_delta_bt returns empty slices here too
        charge_ts = tx[ti[RoastingPhase.CHARGE]]
        return {
            "dry_end":  tx[ti[RoastingPhase.DRYEND]]  - charge_ts if ti[RoastingPhase.DRYEND]  > 0 else None,
            "fc_start": tx[ti[RoastingPhase.FCSTART]] - charge_ts if ti[RoastingPhase.FCSTART] > 0 else None,
            "drop":     tx[ti[RoastingPhase.DROP]]    - charge_ts,
        }

    # Thin delegators onto the shared tilauscope_types implementations (single
    # source with the BeanCave coach) — kept as methods for the existing test
    # suite and internal call sites.
    def _clean_delta_bt(self, delta_bt: list) -> list:
        return clean_delta_bt(delta_bt)

    def _estimate_dt(self, timex) -> float:
        return estimate_ror_dt(timex)

    def _find_turning_point_index(self, bt_input: list, dt: float = 1.0) -> int:
        return find_turning_point_index(bt_input, dt)

    def _which_phase(self, current_time: float, phase_times: dict) -> int:
        return which_roast_phase(current_time, phase_times)

    def _find_flicks_crashes(self, delta_bt: list, timex: list, phase_times: dict, tp_index: int,
                              prominence: float = 1.0, debounce_sec: float = 20.0, recovery_margin_sec: float = 30.0):
        return find_flicks_crashes(delta_bt, timex, phase_times, tp_index, prominence, debounce_sec, recovery_margin_sec)

    def evaldeltas(self, data: dict, deltaname:str):
        tx = data.get("timex", [])
        timeindex = data.get("timeindex", [])
        rd = timeindex[RoastingPhase.CHARGE] if timeindex and timeindex[RoastingPhase.CHARGE] != -1 else 0
        drop = timeindex[RoastingPhase.DROP] if timeindex  else 0
        # Artisan alogs store their unit under "mode" ("temp_unit" never exists,
        # so the old read silently assumed every log was °C — a °F log was
        # converted twice on a °F install).
        unit = data.get("mode", "C")
        temp = [convertTemp(t,unit,self._current_mode()) for t in data.get(deltaname, [])]

        if len(temp) > 10 and len(tx) > 10:
            # we start RoR computation 10 readings after CHARGE to avoid this initial peak
            RoR_start = min(rd+10,len(tx)-1)
            return rate_of_rise(tx, temp, self._ror_settings(), RoR_start, drop if drop > 0 else None)
        return None

    def _get_delta_bt(self, file_name: str):
        with open(file=Path(self.alog_directory) / file_name, encoding="utf-8") as f:
            content = f.read()
        self.lastprofiledata = (ast.literal_eval(content))
        ti = normalize_timeindex(self.lastprofiledata.get("timeindex", []))
        if not marked(ti, RoastingPhase.CHARGE) or not marked(ti, RoastingPhase.DROP):
            return None, None, None, None, None
        if ti[RoastingPhase.DROP] <= ti[RoastingPhase.CHARGE]:
            return None, None, None, None, None  # zero-length roast: empty slices downstream

        start = ti[RoastingPhase.CHARGE]
        end   = ti[RoastingPhase.DROP]
        tx    = self.lastprofiledata.get("timex", [])

        # Timestamp de référence (charge = t=0)
        charge_ts = tx[start]

        # timex shifté : toutes les valeurs sont relatives à charge, en secondes
        timex_shifted = [(ts - charge_ts) for ts in tx]

        # Timestamps absolus des phases clés (en secondes depuis charge)
        # Utilisés par _which_phase — plus besoin d'indexer tx[ti[x]]
        phase_times = {
            "dry_end":  timex_shifted[ti[RoastingPhase.DRYEND]]  if ti[RoastingPhase.DRYEND]  > 0 else None,
            "fc_start": timex_shifted[ti[RoastingPhase.FCSTART]] if ti[RoastingPhase.FCSTART] > 0 else None,
            "drop":     timex_shifted[ti[RoastingPhase.DROP]],
        }

        _delta_bt = self.evaldeltas(self.lastprofiledata, "temp2")
        if _delta_bt is None:
            return None, None, None, None, None  # ten readings or fewer: no RoR to read
        delta_bt_input = clean_delta_bt(_delta_bt)
        bt_input       = self.lastprofiledata.get("temp2", [])
        # Align the BT series on the CURRENT display unit, like evaldeltas does
        # for the RoR series — otherwise the master curve mixes log units.
        _log_mode = str(self.lastprofiledata.get("mode", "C"))
        _cur_mode = self._current_mode()
        if _log_mode != _cur_mode:
            bt_input = [convertTemp(t, _log_mode, _cur_mode) for t in bt_input]

        # Per-log sampling interval (s) derived from recorded timestamps -- robust to
        # the user's Artisan sampling setting (qmc.delay), which varies per log.
        dt = estimate_ror_dt(timex_shifted[start:end])
        # TP = BT minimum (NOT the RoR minimum). Reverts the earlier mis-"fix" that
        # passed delta_bt; the RoR minimum is the steepest-cooling point, before TP.
        tp_index = find_turning_point_index(bt_input[start:end], dt)

        return (
            delta_bt_input[start:end],
            timex_shifted[start:end],
            bt_input[start:end],
            tp_index,
            phase_times,         # remplace ti_shifted
        )

    def _find_relevant_logs(self, target_bean_name: str, historical_logs: list[PosixPath]) -> list:
        """
        Finds historical logs using a fuzzy/partial match on both filenames
        and internal bean metadata.
        """
        # Normalize the target: lowercase and remove non-alphanumeric (except spaces)
        target_clean = re.sub(r'[^a-zA-Z0-9 ]', '', target_bean_name.lower()).strip()
        target_parts = set(target_clean.split())

        # Empty / punctuation-only bean name → no searchable token. Bail out before
        # the 70% overlap test below, which divides by len(target_parts).
        if not target_parts:
            return []

        matches = []

        for log in historical_logs:
            # 1. Get searchable strings (filename and internal name if available)
            # Note: 'name' attribute exists in GreenBean dataclass
            file_name = log.name.lower()
            combined_clean = re.sub(r'[^a-zA-Z0-9 ]', '', file_name)

            # 2. Check for exact containment
            if target_clean in combined_clean:
                matches.append(log)
                continue

            # 3. Check for partial overlap (e.g., "Ethiopia Yirgacheffe" matches "Ethiopia")
            # Useful if the user just searches for the region or country.
            found_parts = [part for part in target_parts if part in combined_clean]
            if len(found_parts) / len(target_parts) >= 0.7: # 70% match threshold
                matches.append(log)

        return matches

    def _find_logs_by_uuid(self, bean_uuid: str, historical_logs: list[PosixPath]) -> list:
        """
        Match alogs whose 'beans' field carries this BeanCave uuid
        (RoastSetup writes 'uuid: <uuid4>' into qmc.beans, saved in the .alog).

        Raw substring scan — no full parse: a uuid4 string is unique enough
        that a hit anywhere in the file identifies the bean. This is exact
        bean identity, unlike the fuzzy filename matching which confuses
        different lots of the same origin.
        """
        if not bean_uuid:
            return []
        needle = bean_uuid.lower()
        records = self._index_records()
        matches = []
        for log in historical_logs:
            meta = records.get(str(log))
            if meta is not None:
                # The index already carries the uuid parsed out of the bean
                # field; the substring scan below is the fallback for a log the
                # index has not caught up with yet.
                if meta.uuid.lower() == needle or needle in meta.bean_field.lower():
                    matches.append(log)
                continue
            try:
                with open(log, encoding="utf-8") as f:
                    if needle in f.read().lower():
                        matches.append(log)
            except OSError:
                continue
        return matches

    def _crash_flick_feedback(self, crashes_detected: list, flicks_detected: list
                              ) -> list[str]:
        """History notes for the crashes and flicks of past roasts: the fact, no in-roast advice."""
        feedback_notes: list[str] = []
        phase_words = {"DRY": _tr(QT_TRANSLATE_NOOP("Label", "Dry")),
                       "MAILLARD": _tr(QT_TRANSLATE_NOOP("Label", "Maillard")),
                       "DEVELOPMENT": _tr(QT_TRANSLATE_NOOP("Label", "Development"))}
        for crash in crashes_detected:
            phase = crash.get("phase", _tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","OUT OF SCOPE")))
            phase = phase_words.get(phase, phase)
            occurrences = crash.get("occurrence_count", 1)
            time_str = self.format_time((crash["time"])/60.0)

            msg = _tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","CRASH"))+f" ({occurrences}x) "+_tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","at"))+f" {time_str} "+_tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","during"))+f" {phase}. "+_tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","RoR dip"))+f": {crash['severity']:.1f}°/min"
            feedback_notes.append(msg)

        for flick in flicks_detected:
            phase = flick.get("phase", _tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","OUT OF SCOPE")))
            phase = phase_words.get(phase, phase)
            occurrences = flick.get("occurrence_count", 1)
            time_str = self.format_time(flick["time"]/60.0)

            msg = _tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","FLICK"))+f" ({occurrences}x) "+_tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","at"))+f" {time_str} "+_tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","during"))+f" {phase}. "+_tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan","RoR bump"))+f": {flick['severity']:.1f}°/min"
            feedback_notes.append(msg)
        return feedback_notes

    def _average_event_group(self, group):
        """
        Helper to average time and values for a cluster of detections
        and identify the most common roasting phase for the event.
        """
        count = len(group)
        avg_time = sum(item['time'] for item in group) / count
        avg_ror = sum(item['ror_value'] for item in group) / count
        avg_sev = sum(item['severity'] for item in group) / count

        phases= (item['phase'] for item in group)
        counts = {}
        for p in phases:
            if p != 0:
                counts[p] = counts.get(p, 0) + 1

        if counts:
            most_present = max(counts, key=counts.get)
        else:
            return None

        phase_label = self.phases[most_present]

        return {
            "time": round(avg_time, 1),
            "ror_value": round(avg_ror, 2),
            "severity": round(avg_sev, 2),
            "occurrence_count": count,
            "phase": phase_label
        }

    def _average_color_in_agtron(self, color: float, color_system: str) -> float:
        """Convert a color reading to the Agtron scale via the single shared
        converter (tilauscope_types.to_agtron) so every module agrees."""
        return to_agtron(color, color_system)

    _BURNER_ETYPE: Final = 3   # etypes = [Air, Drum, Damper, Burner]

    def _burner_events(self, data: dict, charge_ts: float) -> "list[tuple[float, float]]":
        """(t depuis charge, %) des seuls événements brûleur, triés par temps.

        Délégation vers alogmanager.burner_events : l'index du corpus lit la
        main de l'opérateur avec exactement ce code. Deux lectures séparées,
        c'est se garantir qu'elles divergeront.
        """
        return burner_events(data, charge_ts)

    ## Bruit de charge : les premières secondes portent la montée du réglage
    ## initial (65→90→75 en 2 s), qui n'est pas une conduite de roast.
    _DESCENT_IGNORE_SEC: Final[float] = 15.0
    ## Une baisse plus petite n'est pas un geste : c'est la résolution du curseur.
    _DESCENT_MIN_PCT: Final[float] = 1.0
    ## Largeur de la cohorte autour de la masse cible (lot 5).
    _COHORT_WEIGHT_TOL_G: Final[float] = 50.0

    def _extract_pre_de_descent(self, phase_times: dict
                                ) -> "tuple[float, float] | None":
        """Premier geste de descente EFFECTIVE du brûleur avant le DRY END.

        Renvoie `(lead_sec, step_pct)` : combien de secondes avant le DRY END
        l'opérateur a commencé à descendre, et la taille TYPIQUE de ses crans
        sur cette descente. None quand il n'a rien touché avant le DRY END —
        c'est le cas normal, pas une anomalie : réglage de charge juste, rien
        à corriger.

        Pourquoi ce point-là et pas la valeur tenue au DRY END : cette dernière
        est l'état d'ARRIVÉE de tout ce qui s'est passé pendant le séchage, elle
        confond une conduite normale et une correction de RoR. Le premier geste
        descendant est ce qui distingue les deux.

        Pourquoi la taille du cran : la limite d'observabilité (5 %) est un
        PLAFOND, pas une granularité. Mesurée sur la main de l'opérateur elle
        vaut 1 à 3 % — rejouer sa descente par crans de 5 % lui proposerait des
        gestes deux à cinq fois plus gros que les siens.
        """
        try:
            data = self.lastprofiledata
            ti = data.get("timeindex", []) or []
            tx = data.get("timex", []) or []
            t_dry = phase_times.get("dry_end")
            if not (ti and tx) or ti[RoastingPhase.CHARGE] < 0 or not t_dry or t_dry <= 0:
                return None
            burner = self._burner_events(data, float(tx[ti[RoastingPhase.CHARGE]]))
            # Le réglage de CHARGE est la référence de la descente : il est posé
            # dans le bruit des premières secondes (65→90→75 en 2 s), qu'on
            # écarte — mais sa VALEUR doit rester, sinon le premier vrai geste
            # passe pour la référence et on perd un cran.
            baseline = next((v for t, v in reversed(burner)
                             if t < self._DESCENT_IGNORE_SEC), None)
            window = [(t, v) for t, v in burner
                      if self._DESCENT_IGNORE_SEC <= t <= float(t_dry)]
            if baseline is not None:
                window.insert(0, (self._DESCENT_IGNORE_SEC, baseline))
            if len(window) < 2:
                return None
            drops = [(t, window[i - 1][1] - v)
                     for i, (t, v) in enumerate(window[1:], start=1)
                     if window[i - 1][1] - v >= self._DESCENT_MIN_PCT]
            if not drops:
                return None
            lead_sec = float(t_dry) - drops[0][0]
            step_pct = float(median([d for _, d in drops]))
            return lead_sec, step_pct
        except (KeyError, IndexError, TypeError, ValueError) as e:
            _logd.debug(f"_extract_pre_de_descent failed: {e}")
            return None

    def _ror_lost_after_fc(self, delta_bt: list, timex: list, phase_times: dict) -> "float | None":
        """How far the RoR strayed from first crack over the next minute, in °C/min.

        A fixed window: past it the burner is left alone, and a longer development
        must not read as a worse burner. A RoR that climbs counts as much as one that falls.
        """
        fc, drop = phase_times.get("fc_start"), phase_times.get("drop")
        if not delta_bt or not timex or not fc or not drop or drop <= fc:
            return None
        values = [delta_bt[i] for i in range(min(len(delta_bt), len(timex)))
                  if fc <= timex[i] <= min(fc + 60.0, drop) and delta_bt[i] is not None]
        if len(values) < 2:
            return None
        lost = abs(values[0] - sum(values) / len(values))
        return lost / 1.8 if self.mode == "F" else lost

    def _extract_phase_heater(self, phase_times: dict) -> "tuple[float | None, float | None, float | None, float | None, float | None]":
        """Représentation du heater réellement tenu par phase (dry, maillard,
        dev, fc, de) sur le log courant (self.lastprofiledata) — la valeur du
        brûleur en vigueur au MILIEU de chaque phase, plus la valeur en vigueur
        À L'INSTANT du FC (palier pre-FC appris, item C Bench-Integration) et
        À L'INSTANT du DRY END.

        La valeur au DE sert au geste PRÉVENTIF anti-flick : quand l'opérateur
        baisse systématiquement le feu avant la fin du séchage pour éviter un
        flick au DE, c'est SA valeur qu'on rejoue — pas un pourcentage deviné.
        Comparée à la médiane de séchage, elle dit s'il y a eu baisse et de
        combien.

        Doctrine Artisan : specialevents[k] est un INDEX dans timex (pas des
        secondes) ; specialeventsvalue[k] est la valeur interne (8.0 → 70 %),
        décodée par events_internal_to_external_value ; le brûleur est
        l'etype 3. La valeur au milieu = dernier événement burner posé à ou
        avant le milieu de phase (report du réglage de charge inclus). None par
        phase si aucun événement burner exploitable ou phase absente.
        """
        ## Corps délégué à alogmanager.phase_heater : l'index stocke ces cinq
        ## valeurs par torréfaction, calculées par cette même fonction.
        return phase_heater(self.lastprofiledata, phase_times)

    def _extract_phase_control(self, phase_times: dict, event_type: int
                               ) -> "tuple[float | None, float | None, float | None]":
        """Return one control's held value at each phase midpoint."""
        try:
            data = self.lastprofiledata
            evt_idx = data.get("specialevents", []) or []
            evt_type = data.get("specialeventstype", []) or []
            evt_val = data.get("specialeventsvalue", []) or []
            time_index = data.get("timeindex", []) or []
            timex = data.get("timex", []) or []
            if not (evt_idx and time_index and timex) or time_index[RoastingPhase.CHARGE] < 0:
                return None, None, None
            charge_ts = float(timex[time_index[RoastingPhase.CHARGE]])
            events: list[tuple[float, float]] = []
            for index, kind, value in zip(evt_idx, evt_type, evt_val):
                if int(kind) != event_type or not (0 <= int(index) < len(timex)):
                    continue
                pct = float(events_internal_to_external_value(float(value)))
                if 0.0 <= pct <= 100.0:
                    events.append((float(timex[int(index)]) - charge_ts, pct))
            events.sort()
            def held_at(moment: float) -> "float | None":
                held = None
                for timestamp, value in events:
                    if timestamp <= moment + 1e-6:
                        held = value
                    else:
                        break
                return held
            dry = phase_times.get("dry_end")
            fc = phase_times.get("fc_start")
            drop = phase_times.get("drop")
            return (
                held_at(dry / 2.0) if dry and dry > 0 else None,
                held_at((dry + fc) / 2.0) if dry and fc and fc > dry else None,
                held_at((fc + drop) / 2.0) if fc and drop and drop > fc else None,
            )
        except (KeyError, IndexError, TypeError, ValueError) as error:
            _logd.debug("_extract_phase_control failed: %s", error)
            return None, None, None

    # etypes des leviers dont on apprend la trajectoire de développement
    _DEV_TRAJ_ETYPES: "tuple[int, ...]" = (0, 2, 3)   # air, extraction, burner
    _DEV_TRAJ_FRACS:  "tuple[float, ...]" = (0.25, 0.5, 0.75, 1.0)

    def _extract_dev_trajectory(self, phase_times: dict
                                ) -> "dict[int, dict[float, float]] | None":
        """Trajectoire CONTINUE tenue en développement (FC→DROP) sur
        le log courant, pour air (etype 0), extraction (2) et burner (3).

        Généralise `_extract_phase_heater` : au lieu d'un seul point mi-phase,
        échantillonne la valeur en vigueur (dernier événement du levier ≤ t) à
        plusieurs fractions de la phase DEV. Sert à APPRENDRE la forme réelle
        (l'opérateur baisse le feu et monte l'airflow en continu) plutôt que de
        s'arrêter à un réglage de jalon. Les % de slider sont sans unité : aucune
        conversion °C/°F. None si DEV absente ou aucun événement exploitable."""
        try:
            data = self.lastprofiledata
            evt_idx  = data.get("specialevents", []) or []
            evt_type = data.get("specialeventstype", []) or []
            evt_val  = data.get("specialeventsvalue", []) or []
            ti = data.get("timeindex", []) or []
            tx = data.get("timex", []) or []
            if not (evt_idx and ti and tx) or ti[RoastingPhase.CHARGE] < 0:
                return None
            t_fc   = phase_times.get("fc_start")
            t_drop = phase_times.get("drop")
            if not (t_fc and t_drop and t_drop > t_fc):
                return None
            charge_ts = float(tx[ti[RoastingPhase.CHARGE]])
            n = min(len(evt_idx), len(evt_type), len(evt_val))
            out: "dict[int, dict[float, float]]" = {}
            for etype in self._DEV_TRAJ_ETYPES:
                ev: list[tuple[float, float]] = []
                for k in range(n):
                    if int(evt_type[k]) != etype:
                        continue
                    i = int(evt_idx[k])
                    if not (0 <= i < len(tx)):
                        continue
                    pct = float(events_internal_to_external_value(float(evt_val[k])))
                    if not (0.0 <= pct <= 100.0):
                        continue
                    ev.append((float(tx[i]) - charge_ts, pct))
                if not ev:
                    continue
                ev.sort(key=lambda e: e[0])

                def _held_at(t_abs: float, _ev=ev) -> "float | None":
                    held = None
                    for t_sc, pct in _ev:
                        if t_sc <= t_abs + 1e-6:
                            held = pct
                        else:
                            break
                    return held

                per_frac: dict[float, float] = {}
                for f in self._DEV_TRAJ_FRACS:
                    v = _held_at(t_fc + (t_drop - t_fc) * f)
                    if v is not None:
                        per_frac[f] = v
                if per_frac:
                    out[etype] = per_frac
            return out or None
        except (KeyError, IndexError, TypeError, ValueError) as e:
            _logd.debug(f"_extract_dev_trajectory failed: {e}")
            return None

    def _prepare_historical_graph_data(self, relevant_logs_data: list):
        """
        Prépare une 'Master Curve' (moyenne) et une enveloppe (min/max)
        à partir des logs historiques.
        """
        if not relevant_logs_data:
            return None

        # 1. Créer une grille de temps commune (ex: 0 à 15 min par pas de 1s)
        max_duration = max([max(d['timex']) for d in relevant_logs_data])
        common_time = arange(0.0, max_duration, 1.0) # Grille de 1 seconde

        all_ror = []
        all_bt = []

        for data in relevant_logs_data:
            # Interpolation pour aligner les données sur la grille commune
            ror_interp = interp(common_time, data['timex'], data['delta_bt'], left=0.0, right=math.nan)
            bt_interp = interp(common_time, data['timex'], data['bt'], left=math.nan, right=math.nan)
            all_ror.append(ror_interp)
            all_bt.append(bt_interp)

        # 2. Calculer les statistiques
        # RoR clip is °C-doctrine — scale on °F installs (series is display-unit)
        _s = 1.8 if self.mode == "F" else 1.0
        all_ror = [[clip(v, -2.0 * _s, 35.0 * _s) for v in row] for row in all_ror]
        ror_min, ror_max, ror_mean = column_stats(all_ror)
        if len(relevant_logs_data) == 1:
            ror_min = [v * 0.95 for v in ror_min]
            ror_max = [v * 1.05 for v in ror_max]
        bt_min, bt_max, bt_mean = column_stats(all_bt)
        if len(relevant_logs_data) == 1:
            bt_min = [v * 0.99 for v in bt_min]
            bt_max = [v * 1.01 for v in bt_max]
        master_data = {
            "time_min": [t / 60.0 for t in common_time], # Temps en minutes
            "ror_mean": ror_mean,
            "ror_min": ror_min,
            "ror_max": ror_max,
            "bt_mean": bt_mean,
            "bt_min":  bt_min,    # ← add
            "bt_max":  bt_max,    # ← add
            # Phases moyennes (basées sur le premier log ou la moyenne des phases)
            "phase_times": relevant_logs_data[0].get("phase_times", {})
        }

        return master_data

    def _get_history_cached(self, bean: GreenBean, target_agtron: AgtronScale,
                            charge_weight_g: float):
        """
        Memoised front-end to _analyze_historical_roasts.

        Serves shallow copies (with fresh 'notes'/'actions' lists) so that
        per-plan mutations — e.g. the timing-calibration notes appended by
        generate_roast_plan — never leak back into the cache and duplicate
        on the next regeneration.
        """
        key = (getattr(bean, "uuid", "") or bean.name,
               target_agtron.name, round(charge_weight_g),
               getattr(bean, "reference_roast_uuid", "") or "", self.mode)
        if key not in self._history_cache:
            self._history_cache[key] = self._analyze_historical_roasts(
                bean, target_agtron, charge_weight_g)
        else:
            _logd.debug(f"RoastPlan: history served from cache for {key}")
        cached = self._history_cache[key]
        if cached is None:
            return None
        out = dict(cached)
        out["notes"]   = list(cached.get("notes")   or [])
        out["actions"] = list(cached.get("actions") or [])
        return out

    def _inherit_previous_crop(self, history: dict | None, bean: GreenBean,
                               target_agtron: AgtronScale, charge_weight_g: float) -> dict | None:
        """Fill the calendar groups a new crop has fewer than 2 roasts for from its previous harvest."""
        uuid = getattr(bean, 'uuid', '') or ''
        if not uuid:
            return history
        if uuid not in self._previous_crop_cache:
            try:
                self._previous_crop_cache[uuid] = previous_crop(bean, self._cave_beans())
            except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
                _logd.warning(f"previous crop lookup skipped: {e}")
                self._previous_crop_cache[uuid] = None
        prev = self._previous_crop_cache[uuid]
        if prev is None:
            return history
        prev_history = self._get_history_cached(prev, target_agtron, charge_weight_g)
        if not prev_history:
            return history
        merged = dict(history) if history else {
            "notes": [], "actions": [], "graph": None, "crashes": [], "flicks": []}
        inherited_n = 0
        for n_key, keys in _CALENDAR_GROUPS:
            own_n = int(merged.get(n_key, 0) or 0)
            prev_n = int(prev_history.get(n_key, 0) or 0)
            if own_n < _OWN_CROP_MIN_SAMPLES and prev_n > own_n:
                merged[n_key] = prev_n
                for k in keys:
                    merged[k] = prev_history.get(k)
                if n_key == "fc_bt_samples" and prev_history.get("operator_reference"):
                    # The reference's first crack is kept as roasted, as on its own crop.
                    merged["fc_regression_slope"] = merged["fc_regression_offset"] = None
                inherited_n = max(inherited_n, prev_n)
        if inherited_n:
            if prev_history.get("operator_reference"):
                # A reference counts as several samples, not as several roasts.
                inherited_n = int(prev_history.get("coherent_profile_samples") or 1)
            merged["previous_harvest"] = {"crop": int(prev.crop), "roasts": inherited_n,
                                          "humidity": float(prev.last_humidity or 0.0)}
            if prev_history.get("operator_reference"):
                # The calendar inherited above is the previous crop's reference roast.
                merged["previous_harvest"]["reference_roast"] = prev_history.get("reference_roast")
            _logd.info(f"RoastPlan: '{bean.name}' {bean.crop} inherits the {prev.crop} calendar "
                       f"({inherited_n} roasts)")
        return merged

    def _described_reference(self, reference: "dict | None", charge_weight_g: float) -> "dict | None":
        """The reference roast with its date, batch number and weight, read from the roast index.

        A reference left out before its colour was read is named by the cause the
        index can show: a batch weight outside the ±25 % the history accepts, or
        a roast file the index no longer holds.
        """
        if not reference:
            return reference
        out = dict(reference)
        records = self._index_records()
        meta = next((m for m in records.values()
                     if m.roast_uuid and m.roast_uuid == out.get("roast_uuid")), None)
        if meta is None and records and out.get("reason") == "filtered":
            out["reason"] = "missing"
        if meta is not None and out.get("reason") == "filtered" and (meta.exclude_learning or meta.simulated):
            out["reason"] = "excluded"
        if meta is not None:
            out["epoch"] = int(meta.roastepoch or meta.mtime or 0)
            out["batch"] = roast_batch_tag(meta.batch_prefix, meta.batch_nr)
            out["weight_g"] = float(meta.weight_in_g or 0.0)
            if (out.get("reason") == "filtered" and charge_weight_g > 0 and out["weight_g"] > 0
                    and abs(out["weight_g"] - charge_weight_g) / charge_weight_g > 0.25):
                out["reason"] = "weight"
        return out

    def _reference_roast(self, bean: GreenBean) -> "tuple[str, str]":
        """(roastUUID, status) of the bean's reference roast — see reference_roast."""
        return reference_roast(bean, self._beancave_directory())

    def _plan_reference(self, bean: GreenBean) -> "tuple[str, str]":
        """The reference the plan stands on: tasted Yes, or a shared roast the operator chose to learn from."""
        uuid, status = self._reference_roast(bean)
        ref = str(getattr(bean, "reference_roast_uuid", "") or "")
        if not uuid and ref and any(m.roast_uuid == ref and adopted(m) for m in self._index_records().values()):
            return ref, "not_eligible"
        return uuid, status

    def _tasting_change(self, bean: GreenBean) -> dict | None:
        """The change the tasting of this coffee's most recent roast asks of the next one, or None.

        Only the most recent roast counts: a tasting of an older roast was
        already answered by the roasts that followed it.
        """
        uuid = (getattr(bean, 'uuid', '') or '').lower()
        if not uuid:
            return None
        if uuid not in self._tasting_change_cache:
            change = None
            try:
                # A shared roast's tasting speaks of its sender's cup, never of the next roast here.
                roasts = [m for m in self._index_records().values()
                          if m.uuid.lower() == uuid and not m.simulated and not getattr(m, 'shared', False)]
                last = max(roasts, key=lambda m: m.roastepoch or m.mtime, default=None)
                # An excluded roast still answered the older tastings.
                if last is not None and last.roast_uuid and not last.exclude_learning:
                    tasting = tasting_log.load(self._beancave_directory()).entries.get(last.roast_uuid)
                    found = tasting_log.next_change(tasting)
                    _reference = getattr(bean, "reference_roast_uuid", "") or ""
                    if found is not None:
                        change = {"defect": found[0], "lever": found[1], "delta": found[2],
                                  "roast_epoch": int(last.roastepoch or last.mtime),
                                  # Planned from THIS reference: one replaced since says nothing of it.
                                  "planned_from_reference": bool(_reference) and (
                                      last.plan_reference_uuid == _reference),
                                  "of_reference": last.roast_uuid == _reference}
            except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
                _logd.warning(f"tasting lookup skipped: {e}")
            self._tasting_change_cache[uuid] = change
        return self._tasting_change_cache[uuid]

    def _cohort_charge_burner(self, *, process_type: str, charge_weight_g: float
                              ) -> "tuple[float | None, int]":
        """Brûleur de charge de la COHORTE : même process, masse cible ± 50 g,
        toutes origines confondues (lot 5).

        La famille — les torréfactions du même grain — dit les durées, la
        couleur et les accidents de courbe. Elle ne dit PAS comment la machine
        chauffe : le grain n'a pas d'avis là-dessus, la masse et le process si.
        Le brûleur de charge quitte donc la famille pour la cohorte. Le
        Maillard et le développement restent au grain, eux : leur valeur suit
        la couleur visée.

        Renvoie (médiane du brûleur de séchage, nombre de torréfactions).
        """
        if charge_weight_g <= 0.0 or not process_type:
            return None, 0
        _key = ("cohort", process_type.strip().lower(), round(charge_weight_g))
        if _key in self._history_cache:
            _hit = self._history_cache[_key]
            return (_hit or {}).get("value"), int((_hit or {}).get("n", 0))

        _is_radiant = (self._roaster_ctx.is_radiant_electric
                       if self._roaster_ctx is not None else None)
        _needle = process_type.strip().lower()
        _samples: "list[float]" = []
        ## Le process est écrit en clair dans le champ `beans` du .alog
        ## (« Process: Washed / Wet Process ») — pas besoin de la fiche.
        ## Tous les critères de cohorte (process, masse, brûleur de charge,
        ## empreinte machine, éligibilité) se lisent dans l'index : seuls les
        ## survivants sont ouverts, et sans calculer leur courbe de RoR — le
        ## brûleur de phase ne dépend que des jalons.
        _candidates = self._prefilter_logs(
            self._list_alogs(), charge_weight_g=charge_weight_g,
            weight_tol_abs=self._COHORT_WEIGHT_TOL_G, process_needle=_needle)
        _records = self._index_records()
        for log in _candidates:
            ## Le brûleur de séchage est déjà dans l'index, lu par la même
            ## fonction que le plan (alogmanager.phase_heater). Sur un log
            ## indexé et complet, la cohorte n'ouvre donc aucun fichier ; on ne
            ## retombe sur le profil que si l'index ne peut pas répondre.
            _meta = _records.get(str(log))
            if _meta is not None and _meta.heater_read:
                if _meta.heater_dry is not None:
                    _samples.append(_meta.heater_dry)
                continue
            phase_times = self._load_phase_times(log)
            if phase_times is None or not _learning_log_is_eligible(self.lastprofiledata):
                continue
            _computed = self.lastprofiledata.get("computed", {})
            _log_is_f = str(self.lastprofiledata.get("mode", "C")) == "F"
            _charge_bt = _computed.get("CHARGE_BT", 0.0) or 0.0
            _charge_bt_c = fromFtoCstrict(_charge_bt) if (_log_is_f and _charge_bt > 0.0) else _charge_bt
            if 0.0 < _charge_bt_c < 150.0:
                continue
            if _needle not in str(self.lastprofiledata.get("beans", "")).lower():
                continue
            _w = self.lastprofiledata.get("weight")
            _w_green = 0.0
            if _w:
                try:
                    _w_green = convertWeight(float(_w[0]), ["g", "Kg", "lb", "oz"].index(str(_w[2])), 0)
                except (ValueError, TypeError, IndexError):
                    _w_green = 0.0
            if _w_green <= 0.0 or abs(_w_green - charge_weight_g) > self._COHORT_WEIGHT_TOL_G:
                continue
            if _is_radiant is not None:
                _tp_bt = _computed.get("TP_BT", 0.0) or 0.0
                _tp_et = _computed.get("TP_ET", 0.0) or 0.0
                if _tp_bt > 0.0 and _tp_et > 0.0:
                    _tp_delta = (_tp_et - _tp_bt) / (1.8 if _log_is_f else 1.0)
                    if _is_radiant and _tp_delta < -5.0:
                        continue
                    if not _is_radiant and _tp_delta > 5.0:
                        continue
            _h_dry, _, _, _, _ = self._extract_phase_heater(phase_times)
            if _h_dry is not None:
                _samples.append(_h_dry)

        _value = round(float(median(_samples)), 1) if _samples else None
        self._history_cache[_key] = {"value": _value, "n": len(_samples)}
        _logd.info(f"RoastPlan: cohort '{_needle}' at {charge_weight_g:.0f}g — "
                   f"n={len(_samples)}, charge burner {_value}")
        return _value, len(_samples)

    def _analyze_historical_roasts(self, bean: GreenBean, target_agtron:AgtronScale,
                                   charge_weight_g: float = 0.0):
        """
        Refactored: Analyzes logs filtered by bean identity (uuid first, fuzzy
        name as fallback) and Agtron target.
        Data quality filters applied before building the master curve:
          - Exclude alogs with Ambient Temp=0 or Humidity=0 (sensor not connected)
          - Exclude alogs with Charge BT < 150°C (cold charge / misfired roast)
          - Batch weight similarity: exclude alogs whose green weight differs
            from the planned charge by more than ±25% (a 250 g and a 450 g
            batch of the same bean have incomparable RoR curves)
          - Machine fingerprint: radiant (ET>BT at TP, delta~+26°C) vs drum (ET<BT)
            — only alogs matching the current roaster type are included
        """
        feedback_notes = []
        _reference_uuid, _reference_status = self._plan_reference(bean)

        # Determine expected machine fingerprint from RoasterContext
        # Radiant: TP_ET > TP_BT (positive delta)
        # Drum:    TP_ET < TP_BT (negative delta)
        _is_radiant = (self._roaster_ctx.is_radiant_electric
                       if self._roaster_ctx is not None else None)

        historical_logs = self._list_alogs()
        # 1. Bean identity — uuid is authoritative when the bean has one: zero
        # uuid hits means "no history for THIS bean" (fresh bean → grid plan).
        # Fuzzy filename match applies only to beans without a BeanCave uuid.
        _bean_uuid = getattr(bean, "uuid", "") or ""
        potential_logs = self._find_logs_by_uuid(_bean_uuid, historical_logs)
        if potential_logs:
            _logd.debug(f"_analyze_historical_roasts: {len(potential_logs)} log(s) matched by uuid")
        elif _bean_uuid:
            _logd.info(f"_analyze_historical_roasts: no log carries the uuid of '{bean.name}' "
                       "— fresh bean, grid plan (name fallback disabled for uuid beans)")
            return None
        else:
            potential_logs = self._find_relevant_logs(bean.name, historical_logs)
            if potential_logs:
                _logd.debug(f"_analyze_historical_roasts: {len(potential_logs)} log(s) "
                            "matched by fuzzy name (bean has no uuid)")

        relevant_logs_data = []
        fc_samples_c: list[float] = []   # measured FCs_BT of quality-filtered logs (°C)
        charge_samples_c: list[float] = []   # charge BT of each FC sample (°C) — for FC regression
        dry_time_samples_min: list[float] = []   # realized drying duration (min)
        fc_time_samples_min:  list[float] = []   # realized time-to-FC since charge (min)
        # Never pool whole and ground readings in learned statistics.
        drop_color_samples_c: dict[str, list[float]] = {"ground": [], "whole": []}
        peak_ror_samples: list[float] = []       # RoR peak (~2:41, °C/min) — bean property, drives the setup loop
        # Heater réellement tenu par phase — COULEUR-ASSORTIE (collecté sous le
        # gate Agtron) : le heater de dev dépend fortement de la cible couleur.
        heater_dry_samples:  list[float] = []
        heater_mai_samples:  list[float] = []
        heater_dev_samples:  list[float] = []
        heater_fc_samples:   list[float] = []   # item C : feu tenu AU FC
        fc_burner_trials:    "list[tuple[float, float]]" = []   # (feu au FC, RoR perdu ensuite)
        # Feu tenu AU DRY END : point d'arrivée du séchage.
        heater_de_samples:   list[float] = []
        # Premier geste de descente EFFECTIVE avant le DRY END : son avance sur
        # le jalon, et la taille des crans de l'opérateur sur cette descente.
        pre_de_lead_samples: list[float] = []
        pre_de_step_samples: list[float] = []
        # RoR au drop réellement obtenu — COULEUR-ASSORTI (le RoR de fin de
        # courbe dépend de la cible couleur/DTR). Spec Bench-Integration item A.
        drop_ror_samples_c:  list[float] = []
        # Trajectoire DEV apprise (air/ext/burner × fractions de phase) —
        # samples[etype][frac] = liste de % tenus ; médiane par (levier, frac).
        dev_traj_samples: "dict[int, dict[float, list[float]]]" = {
            et: {f: [] for f in self._DEV_TRAJ_FRACS} for et in self._DEV_TRAJ_ETYPES}
        # P1: complete, colour-matched real-roast candidates.
        coherent_profiles: list[dict] = []
        ## Same roasts minus a usable control hand — see the skeleton/controls
        ## split at the collection site. Kept apart so they can only ever be a
        ## LAST RESORT: they are consulted when fewer than two complete profiles
        ## exist, i.e. exactly where the plan would otherwise be pure grid.
        skeleton_profiles: list[dict] = []
        # P2: predictions are selected by their pre-roast target,
        # never by the actual colour (which would bias errors toward successes).
        prediction_snapshots: list[dict] = []
        # The reference roast's colour, once read: says why it was left out, if it was.
        _reference_agtron: float | None = None
        dry_pace_samples: list[float] = []
        maillard_pace_samples: list[float] = []
        # The reference read from its own file — its name and whether it is
        # excluded — so neither depends on the roast index being there.
        _reference_seen: dict = {}
        # Index pre-pass: quality filters 1-4 below all read scalars the index
        # holds, so the logs they would reject are dropped before being parsed.
        # The in-loop checks stay as the authority — a log the index does not
        # know is kept and judged on the profile itself.
        potential_logs = self._prefilter_logs(
            potential_logs, charge_weight_g=charge_weight_g)
        for log in potential_logs:
            delta_bt, timex, bt, tp_index, phase_times = self._get_delta_bt(log)
            if _reference_uuid and self.lastprofiledata.get("roastUUID") == _reference_uuid:
                _reference_seen = {
                    "epoch": int(self.lastprofiledata.get("roastepoch") or 0),
                    "batch": roast_batch_tag(str(self.lastprofiledata.get("roastbatchprefix") or ""),
                                             int(self.lastprofiledata.get("roastbatchnr") or 0)),
                    "excluded": (self.lastprofiledata.get("tilau_exclude_learning") is True
                                 or bool(recorded_style(self.lastprofiledata))
                                 or self.lastprofiledata.get("tilau_simulated") is True)}

            if not delta_bt:
                continue

            # ── Learning exclusions ─────────────────────────────────────────
            # Simulated roasts (tilau_simulated, stamped at save) are not
            # physical data; tilau_exclude_learning is the operator's explicit
            # veto from the EOR page. Both were already honoured by the
            # adaptive PID — the plan learning must skip them too.
            if not _learning_log_is_eligible(self.lastprofiledata):
                _logd.debug(f"_analyze_historical_roasts: skipping {log.name} — learning flag or ambient data")
                continue

            # ── Data quality filter 2: charge BT plausibility ──────────────
            # computed values live in the LOG's own unit — normalise to °C
            # before applying the °C-doctrine thresholds.
            _log_is_f = str(self.lastprofiledata.get("mode", "C")) == "F"
            _charge_bt = self.lastprofiledata.get("computed", {}).get("CHARGE_BT", 0.0) or 0.0
            _charge_bt_c = fromFtoCstrict(_charge_bt) if (_log_is_f and _charge_bt > 0.0) else _charge_bt
            if _charge_bt_c > 0.0 and _charge_bt_c < 150.0:
                _logd.debug(f"_analyze_historical_roasts: skipping {log.name} — charge BT too low ({_charge_bt_c:.1f}°C)")
                continue

            # ── Data quality filter 3: batch weight similarity ──────────────
            # A log roasted at a very different batch size has an incomparable
            # RoR curve; mixing it into the master curve corrupts the envelope.
            _WEIGHT_TOL = 0.25   # ±25% of the planned charge
            _w_green = 0.0
            _mass_comparable = True
            if charge_weight_g > 0.0:
                _w = self.lastprofiledata.get("weight")
                if _w:
                    try:
                        _units = ["g", "Kg", "lb", "oz"]
                        _w_green = convertWeight(float(_w[0]), _units.index(str(_w[2])), 0)
                    except (ValueError, TypeError, IndexError):
                        _w_green = 0.0
                if _w_green <= 0.0:
                    _logd.debug(f"_analyze_historical_roasts: skipping {log.name} — missing green weight")
                    continue
                _mass_comparable = abs(_w_green - charge_weight_g) / charge_weight_g <= _WEIGHT_TOL

            # ── Data quality filter 4: machine fingerprint via ET/BT at TP ─
            # Only apply when RoasterContext is available and both TP temps exist.
            if _is_radiant is not None:
                _tp_bt = self.lastprofiledata.get("computed", {}).get("TP_BT", 0.0) or 0.0
                _tp_et = self.lastprofiledata.get("computed", {}).get("TP_ET", 0.0) or 0.0
                if _tp_bt > 0.0 and _tp_et > 0.0:
                    _tp_delta = _tp_et - _tp_bt  # positive = ET>BT = radiant
                    if _log_is_f:
                        _tp_delta /= 1.8         # delta °F -> °C for the ±5 °C thresholds
                    _log_is_radiant = _tp_delta > 5.0   # threshold: >+5°C = radiant
                    _log_is_drum    = _tp_delta < -5.0  # threshold: <-5°C = drum
                    if _is_radiant and _log_is_drum:
                        _logd.debug(f"_analyze_historical_roasts: skipping {log.name} — drum fingerprint on radiant roaster (TP delta={_tp_delta:.1f}°C)")
                        continue
                    if not _is_radiant and _log_is_radiant:
                        _logd.debug(f"_analyze_historical_roasts: skipping {log.name} — radiant fingerprint on drum roaster (TP delta={_tp_delta:.1f}°C)")
                        continue

            # ── Pace of the coffee and FC: the bean's own behaviour on this rig,
            # the same at every batch size (Tilau, 2026-10-30) and every level.
            # Everything below stays on comparable batches: its values are
            # absolute, and scale with mass. Charge BT feeds the FC regression.
            _fc_log = self.lastprofiledata.get("computed", {}).get("FCs_BT", 0.0) or 0.0
            if _fc_log > 0.0:
                _log_mode = str(self.lastprofiledata.get("mode", "C"))
                fc_c = fromFtoCstrict(float(_fc_log)) if _log_mode == "F" else float(_fc_log)
                fc_samples_c.append(fc_c)
                charge_samples_c.append(_charge_bt_c)  # parallel list for regression
            _dry_s = self.lastprofiledata.get("computed", {}).get("DRY_time", 0.0) or 0.0
            _fcs_s = self.lastprofiledata.get("computed", {}).get("FCs_time", 0.0) or 0.0
            if _dry_s > 0.0 and _fcs_s > _dry_s:
                _pace = self._pace_sample(float(_dry_s) / 60.0, float(_fcs_s - _dry_s) / 60.0,
                                          _w_green)
                if _pace is not None:
                    dry_pace_samples.append(_pace[0])
                    maillard_pace_samples.append(_pace[1])
            if not _mass_comparable:
                _logd.debug(
                    f"_analyze_historical_roasts: {log.name} — batch weight {_w_green:.0f}g vs "
                    f"plan {charge_weight_g:.0f}g (>±{_WEIGHT_TOL:.0%}): pace and FC only")
                continue

            _snapshot = self.lastprofiledata.get("tilau_roast_plan_snapshot")
            if isinstance(_snapshot, dict):
                try:
                    _snapshot_target = float(
                        (_snapshot.get("predicted") or {}).get("target_color_agtron"))
                    if in_agtron_scale(_snapshot_target, target_agtron):
                        prediction_snapshots.append(complete_prediction_snapshot(
                            _snapshot, self.lastprofiledata))
                except (TypeError, ValueError):
                    pass

            # ── DROP learning: raw DROP BT, same target colour category only.
            # Ground and whole-bean measurements stay in separate cohorts.
            _drop_log  = self.lastprofiledata.get("computed", {}).get("DROP_BT", 0.0) or 0.0
            _color_log, _color_basis = self._learning_agtron(self.lastprofiledata)
            if (_drop_log > 0.0 and _color_basis is not None
                    and in_agtron_scale(_color_log, target_agtron)):
                _drop_c = (fromFtoCstrict(float(_drop_log)) if _log_is_f else float(_drop_log))
                drop_color_samples_c[_color_basis].append(_drop_c)

            # ── Timing calibration samples — same pre-Agtron rationale: the
            # time to dry-end / to FC barely depends on the target colour.
            # Paired samples only (both events marked, in the right order).
            _dry_t = self.lastprofiledata.get("computed", {}).get("DRY_time", 0.0) or 0.0
            _fcs_t = self.lastprofiledata.get("computed", {}).get("FCs_time", 0.0) or 0.0
            if _dry_t > 0.0 and _fcs_t > _dry_t:
                dry_time_samples_min.append(float(_dry_t) / 60.0)
                fc_time_samples_min.append(float(_fcs_t) / 60.0)

            # ── Peak RoR learning sample — PRE-Agtron-gate (bean property, the
            # anchor of the descent, ~2:41). Drives the cross-roast setup loop
            # (charge-temp correction). delta_bt is in the display unit → °C/min.
            if delta_bt and timex:
                _pk = max((delta_bt[i] for i in range(min(len(delta_bt), len(timex)))
                           if 50.0 <= timex[i] <= 240.0), default=None)
                if _pk is not None:
                    _pk_c = _pk / 1.8 if self.mode == "F" else _pk
                    if 8.0 <= _pk_c <= 30.0:   # glitch guard (impossible RoR = sensor jump)
                        peak_ror_samples.append(_pk_c)

            # 2. Filter by Agtron Category
            agtron_plan, _ = self._learning_agtron(self.lastprofiledata)
            if _reference_uuid and self.lastprofiledata.get("roastUUID") == _reference_uuid:
                _reference_agtron = agtron_plan
            if in_agtron_scale(agtron_plan, target_agtron):
                relevant_logs_data.append({
                    "delta_bt": delta_bt,
                    "timex": timex,
                    "bt": bt,
                    "tp_index":    tp_index,    # Bug corrigé : tp_index propre à chaque log
                    "phase_times": phase_times, # Bug corrigé : phase_times propre à chaque log
                })
                # Heater tenu par phase (couleur-assortie) — un échantillon par
                # phase et par roast, valeur en vigueur au milieu de la phase,
                # plus la valeur au FC (palier pre-FC appris, item C).
                _h_dry, _h_mai, _h_dev, _h_fc, _h_de = self._extract_phase_heater(phase_times)
                _a_dry, _a_mai, _a_dev = self._extract_phase_control(phase_times, 0)
                if _h_dry is not None:
                    heater_dry_samples.append(_h_dry)
                if _h_mai is not None:
                    heater_mai_samples.append(_h_mai)
                if _h_dev is not None:
                    heater_dev_samples.append(_h_dev)
                if _h_fc is not None:
                    heater_fc_samples.append(_h_fc)
                    _lost = self._ror_lost_after_fc(delta_bt, timex, phase_times)
                    if _lost is not None:
                        fc_burner_trials.append((_h_fc, _lost))
                if _h_de is not None:
                    heater_de_samples.append(_h_de)
                # Gardes de plausibilité à la COLLECTE, comme pour le RoR de pic
                # et le RoR au drop : un échantillon aberrant doit sortir avant
                # la médiane, pas être filtré après coup côté plan.
                # Avance > 5 min = geste du tout début, pas une entrée de DRY END.
                # Cran > 5 % = au-delà de la limite d'observabilité : le plan ne
                # le proposerait jamais, donc l'apprendre ne sert à rien.
                _descent = self._extract_pre_de_descent(phase_times)
                if (_descent is not None
                        and 15.0 <= _descent[0] <= 300.0
                        and self._DESCENT_MIN_PCT <= _descent[1] <= self._OBSERVABLE_PCT):
                    pre_de_lead_samples.append(_descent[0])
                    pre_de_step_samples.append(_descent[1])
                # Trajectoire DEV continue (même cohorte couleur-assortie)
                _traj = self._extract_dev_trajectory(phase_times)
                if _traj:
                    for _et, _pf in _traj.items():
                        for _f, _v in _pf.items():
                            dev_traj_samples[_et][_f].append(_v)
                # RoR au drop (même cohorte) : médiane du delta_bt sur les
                # 15 s précédant le DROP (robuste au retrait de sonde / spike
                # de fin). delta_bt est en unité d'affichage → °C/min.
                _drop_t = self.lastprofiledata.get("computed", {}).get("DROP_time", 0.0) or 0.0
                _drop_ror_c: "float | None" = None
                if _drop_t > 0.0 and delta_bt and timex:
                    _win = [delta_bt[i] for i in range(min(len(delta_bt), len(timex)))
                            if _drop_t - 15.0 <= timex[i] <= _drop_t
                            and delta_bt[i] is not None]
                    if _win:
                        _dr = float(median(_win))
                        _dr_c = _dr / 1.8 if self.mode == "F" else _dr
                        if 0.5 <= _dr_c <= 12.0:   # glitch guard (sensor jump)
                            drop_ror_samples_c.append(_dr_c)
                            _drop_ror_c = _dr_c

                # Complete P1 candidate. Phase timings, heater, airflow and the
                # development air trajectory must all come from this one roast.
                _dry_sec = float(phase_times.get("dry_end") or 0.0)
                _fc_sec = float(phase_times.get("fc_start") or 0.0)
                _drop_sec = float(phase_times.get("drop") or 0.0)
                _fc_profile_c = (fromFtoCstrict(float(_fc_log)) if _log_is_f else float(_fc_log)) if _fc_log > 0 else None
                _drop_profile_c = (fromFtoCstrict(float(_drop_log)) if _log_is_f else float(_drop_log)) if _drop_log > 0 else None
                # The THERMAL SKELETON: milestones in order, both
                # temperatures, and a readable rate of rise at the drop. This is
                # what a roast has to carry to say anything at all about where
                # this coffee cracks and finishes. A file failing it is
                # incomplete or malformed and stays out entirely — the quality
                # filters exist to catch bad data, not to demand richness.
                _has_skeleton = (_dry_sec > 0.0 and _fc_sec > _dry_sec
                                 and _drop_sec > _fc_sec
                                 and _fc_profile_c is not None
                                 and _drop_profile_c is not None
                                 and _drop_ror_c is not None)
                # The CONTROL HAND on top of it. Absent means the roast was
                # driven without logging the sliders (PID-only, or events never
                # recorded) — sparse, not broken. Measured on the living corpus:
                # 3 roasts of 74, and always both levers missing together.
                _has_controls = (None not in (_h_dry, _h_mai, _h_dev, _h_fc)
                                 and None not in (_a_dry, _a_mai, _a_dev)
                                 and _traj is not None and 0 in _traj)
                if _has_skeleton:
                    (coherent_profiles if _has_controls else skeleton_profiles).append({
                        "id": log.name,
                        "roast_uuid": str(self.lastprofiledata.get("roastUUID") or ""),
                        "batch_g": _w_green,
                        "agtron": agtron_plan,
                        "color_basis": _color_basis,
                        "dry_time_min": _dry_sec / 60.0,
                        "maillard_time_min": (_fc_sec - _dry_sec) / 60.0,
                        "dev_time_min": (_drop_sec - _fc_sec) / 60.0,
                        "fc_bt_c": _fc_profile_c,
                        "drop_bt_c": _drop_profile_c,
                        "drop_ror_c": _drop_ror_c,
                        "heater_dry": _h_dry,
                        "heater_maillard": _h_mai,
                        "heater_dev": _h_dev,
                        "heater_fc": _h_fc,
                        "heater_de": _h_de,
                        "airflow_dry": _a_dry,
                        "airflow_maillard": _a_mai,
                        "airflow_dev": _a_dev,
                        "dev_trajectory": _traj or {},
                        "pre_de_descent": _descent,
                    })

        # ── FC linear regression by charge ────────────────────────────────
        # FC is correlated with initial charge temperature (higher charge → higher FC).
        # Learn FC = a × Charge + b coefficients; will be applied in generate_roast_plan.
        fc_regression_slope: float | None = None
        fc_regression_offset: float | None = None

        _pace_fields: dict = {
            "dry_pace": round(float(median(dry_pace_samples)), 3) if dry_pace_samples else None,
            "maillard_pace": (round(float(median(maillard_pace_samples)), 3)
                              if maillard_pace_samples else None),
            "pace_n": len(dry_pace_samples)}
        fc_regression = _fit_fc_charge_regression(
            charge_samples_c, fc_samples_c)
        fc_regression_slope = fc_regression["slope"]
        fc_regression_offset = fc_regression["offset"]
        _logd.info("RoastPlan: FC regression %s — %s", fc_regression["status"],
                   fc_regression["reason"])

        # Legacy descriptive aggregates are retained for diagnostics below.
        # P1 replaces every value consumed by the plan with one coherent roast.
        fc_bt_learned_c: float | None = (round(float(median(fc_samples_c)), 1)
                                         if fc_samples_c else None)
        timing_dry_learned: float | None = (round(float(median(dry_time_samples_min)), 2)
                                            if dry_time_samples_min else None)
        timing_fc_learned: float | None = (round(float(median(fc_time_samples_min)), 2)
                                           if fc_time_samples_min else None)
        _drop_basis = ("ground" if len(drop_color_samples_c["ground"]) >= 2 else "whole")
        _drop_samples = drop_color_samples_c[_drop_basis]
        drop_bt_learned_c: float | None = (round(float(median(_drop_samples)), 1)
                                           if len(_drop_samples) >= 2 else None)
        # Dispersions robustes (MAD) — mesurent la CONFIANCE de l'historique :
        # un grain régulier resserre les seuils du coach, un historique bruité
        # (jalons mal marqués, lots hétérogènes) les relâche (bloc tolérances).
        def _mad(samples: list[float]) -> "float | None":
            if len(samples) < 2:
                return None
            med = float(median(samples))
            return round(float(median([abs(s - med) for s in samples])), 2)
        fc_bt_mad_c   = _mad(fc_samples_c)
        drop_bt_mad_c = _mad(_drop_samples)
        # Heater appris par phase : médiane du % tenu (couleur-assortie). Le
        # nombre d'échantillons peut différer par phase (un dev non marqué ne
        # fournit pas de sample dev) → compte par phase, min pour l'adoption.
        def _med(samples: list[float]) -> "float | None":
            return round(float(median(samples)), 1) if samples else None
        heater_dry_learned = _med(heater_dry_samples)
        heater_mai_learned = _med(heater_mai_samples)
        heater_dev_learned = _med(heater_dev_samples)
        heater_samples = min(len(heater_dry_samples), len(heater_mai_samples),
                             len(heater_dev_samples))
        heater_fc_learned = _med(heater_fc_samples)   # item C
        heater_de_learned = _med(heater_de_samples)
        pre_de_lead_learned = _med(pre_de_lead_samples)
        pre_de_step_learned = _med(pre_de_step_samples)
        peak_ror_learned = _med(peak_ror_samples)   # setup loop : pic médian du grain (°C/min)
        peak_ror_n = len(peak_ror_samples)
        # Trajectoire DEV apprise : médiane par (levier, fraction) + n min sur
        # les fractions d'un levier (un levier jamais bougé → pas de trajectoire).
        dev_trajectory_learned: "dict[int, dict[float, float]]" = {}
        dev_traj_n = 0
        for _et, _fracs in dev_traj_samples.items():
            _per: dict[float, float] = {}
            _counts: list[int] = []
            for _f, _vals in _fracs.items():
                if _vals:
                    _per[_f] = round(float(median(_vals)), 1)
                    _counts.append(len(_vals))
            if _per:
                dev_trajectory_learned[_et] = _per
                dev_traj_n = max(dev_traj_n, min(_counts))

        # ── P1 coherent historical block ────────────────────────────────────
        # Prefer a ground-colour cohort when it has at least two complete
        # observations; otherwise use whole-bean, never a pooled statistic.
        _target_mid = _mean(target_agtron.agtron_range.min_value,
                            target_agtron.agtron_range.max_value)
        _profile_selected, _profile_n, _profile_source, _profile_basis = (
            _choose_coherent_history(coherent_profiles, charge_weight_g, _target_mid,
                                     _reference_uuid))
        _profile_cohort = [p for p in coherent_profiles
                           if p.get("color_basis") == _profile_basis]
        _operator_ref = bool(_reference_uuid and _profile_selected is not None
                             and _profile_selected.get("roast_uuid") == _reference_uuid)
        if _reference_uuid:
            # Not among the complete roasts of this batch size and level.
            _reference_status = "used" if _operator_ref else "not_eligible"
        # Why a reference tasted Yes was left out: another level, an incomplete
        # record, or a filter before its colour was read (batch weight, exclusion…).
        _reference_reason = ""
        _reference_level = ""
        if _reference_status == "not_eligible":
            if _reference_agtron is None:
                _reference_reason = "excluded" if _reference_seen.get("excluded") else "filtered"
            elif in_agtron_scale(_reference_agtron, target_agtron):
                _reference_reason = "incomplete"
            else:
                _reference_reason = "level"
                _reference_level = self._get_agtron_category(_reference_agtron)

        # ── Graded fallback: the thermal skeleton alone ─────────────────────
        # LAST RESORT ONLY. With two or more complete profiles nothing below
        # runs, so a plan that already learns can never be degraded by a roast
        # that logged no sliders. Under that bar the plan is pure grid today —
        # yet these roasts still know where this coffee cracks and finishes,
        # and throwing that away because the operator's hand went unrecorded
        # discards evidence rather than protecting the plan from bad evidence.
        # The control settings stay on the grid: the skeleton says nothing
        # about them, and inventing a hand from another roast would rebuild the
        # very cross-roast mixing P1 exists to prevent.
        _skeleton_only = False
        if _profile_n < 2 and skeleton_profiles and not _operator_ref:
            _s_selected, _s_n, _s_source, _s_basis = _choose_coherent_history(
                coherent_profiles + skeleton_profiles, charge_weight_g, _target_mid)
            if _s_selected is not None and _s_n >= 2:
                _skeleton_only = True
                _profile_selected, _profile_n, _profile_basis = _s_selected, _s_n, _s_basis
                _profile_source = _PlanSource(_SRC_SKELETON, _s_n, f"skeleton (n={_s_n})")
                _profile_cohort = [p for p in coherent_profiles + skeleton_profiles
                                   if p.get("color_basis") == _profile_basis]
                _logd.info("RoastPlan: no complete profile — thermal skeleton from "
                           "%d roast(s) without logged controls; heater and airflow "
                           "stay on the grid", _s_n)

        _prediction_error_summary = summarize_prediction_errors(
            prediction_snapshots, machine_value(self._roaster_ctx, "plan_model_version"))

        # Count the plan adopts by: a reference is taken as-is, never blended.
        _adopt_n = max(_profile_n, _REFERENCE_ADOPTION_N) if _operator_ref else _profile_n
        def _count(samples: list) -> int:
            return max(len(samples), _adopt_n) if (_operator_ref and samples) else len(samples)

        # At n=2 the normal adoption policy blends this one real roast with the
        # grid. At n>=3 every learned field below comes from the same medoid.
        if _profile_selected is not None and _adopt_n >= 2:
            fc_bt_learned_c = round(float(_profile_selected["fc_bt_c"]), 1)
            fc_samples_c = [float(p["fc_bt_c"]) for p in _profile_cohort]
            timing_dry_learned = round(float(_profile_selected["dry_time_min"]), 2)
            timing_fc_learned = round(
                float(_profile_selected["dry_time_min"])
                + float(_profile_selected["maillard_time_min"]), 2)
            dry_time_samples_min = [float(p["dry_time_min"]) for p in _profile_cohort]
            drop_bt_learned_c = round(float(_profile_selected["drop_bt_c"]), 1)
            _drop_samples = [float(p["drop_bt_c"]) for p in _profile_cohort]
            _drop_basis = str(_profile_basis)
            drop_ror_samples_c = ([float(_profile_selected["drop_ror_c"])] if _operator_ref
                                  else [float(p["drop_ror_c"]) for p in _profile_cohort])
            # The control hand — only when the reference roast actually logged
            # one. On the skeleton tier every field below stays None, so each
            # consumer falls through to its grid base on its own guard and
            # reports "grid" as its source.
            if _skeleton_only:
                heater_dry_learned = heater_mai_learned = heater_dev_learned = None
                heater_fc_learned = heater_de_learned = None
                heater_samples = 0
                heater_fc_samples = []
                heater_de_samples = []
                dev_trajectory_learned = {}
                dev_traj_n = 0
                pre_de_lead_learned = pre_de_step_learned = None
                pre_de_lead_samples = []
            else:
                heater_dry_learned = round(float(_profile_selected["heater_dry"]), 1)
                heater_mai_learned = round(float(_profile_selected["heater_maillard"]), 1)
                heater_dev_learned = round(float(_profile_selected["heater_dev"]), 1)
                heater_fc_learned = round(float(_profile_selected["heater_fc"]), 1)
                heater_de_learned = (_profile_selected.get("heater_de"))
                heater_samples = _adopt_n
                heater_fc_samples = [float(_profile_selected["heater_fc"])] * _adopt_n
                heater_de_samples = ([float(heater_de_learned)] * _adopt_n
                                      if heater_de_learned is not None else [])
                dev_trajectory_learned = copy.deepcopy(_profile_selected.get("dev_trajectory") or {})
                dev_traj_n = _adopt_n if dev_trajectory_learned else 0
                _descent_selected = _profile_selected.get("pre_de_descent")
                if _descent_selected is not None:
                    pre_de_lead_learned = round(float(_descent_selected[0]), 1)
                    pre_de_step_learned = round(float(_descent_selected[1]), 1)
                    pre_de_lead_samples = [float(_descent_selected[0])] * _adopt_n
                else:
                    pre_de_lead_learned = None
                    pre_de_step_learned = None
                    pre_de_lead_samples = []
            fc_bt_mad_c = _mad(fc_samples_c)
            drop_bt_mad_c = _mad(_drop_samples)
            _logd.info("RoastPlan: coherent history %s selected %s (%s colour)",
                       _profile_source, _profile_selected.get("id"), _profile_basis)
        else:
            # P1 fallback: zero or one complete observation cannot assemble a
            # learned plan. Keep the grid; expose the lone roast as reference.
            fc_bt_learned_c = None
            fc_samples_c = []
            timing_dry_learned = None
            timing_fc_learned = None
            dry_time_samples_min = []
            drop_bt_learned_c = None
            _drop_samples = []
            heater_dry_learned = heater_mai_learned = heater_dev_learned = None
            heater_fc_learned = heater_de_learned = None
            heater_samples = 0
            heater_fc_samples = []
            heater_de_samples = []
            dev_trajectory_learned = {}
            dev_traj_n = 0
            drop_ror_samples_c = []
            pre_de_lead_learned = pre_de_step_learned = None
            pre_de_lead_samples = []
            fc_bt_mad_c = drop_bt_mad_c = None

        ## Chaque roast est un essai : le feu au FC se déduit de ce qu'ils ont donné,
        ## pas de ce qui a été fait (Tilau, 2026-11-01).
        _fc_burner_tried = learned_fc_burner(fc_burner_trials)
        if _fc_burner_tried is not None:
            heater_fc_learned = _fc_burner_tried
            heater_fc_samples = [_fc_burner_tried] * max(3, len(fc_burner_trials))

        _reference_out = ({"roast_uuid": str(getattr(bean, "reference_roast_uuid", "") or ""),
                           "reason": _reference_reason, "level": _reference_level,
                           "status": _reference_status,
                           "epoch": _reference_seen.get("epoch", 0), "batch": _reference_seen.get("batch", "")}
                          if _reference_status else None)
        if not relevant_logs_data:
            if (fc_bt_learned_c is None and timing_dry_learned is None
                    and drop_bt_learned_c is None and not _prediction_error_summary
                    and not _pace_fields["pace_n"]):
                if _reference_out is None:
                    return None
                # Nothing learned, but why the reference is left out must reach the setup sheet.
                return {"notes": [], "actions": [], "graph": None, "crashes": [], "flicks": [],
                        "operator_reference": False, "reference_roast": _reference_out}
            # No log matches the target colour (no master curve possible), but
            # FC temperature / phase timings / colour response were still
            # learnable from other roast levels of the same bean.
            return {"notes": [], "actions": [], "graph": None,
                    "crashes": [], "flicks": [],
                    "fc_bt_learned_c": fc_bt_learned_c,
                    **_pace_fields,
                    "fc_bt_samples": _count(fc_samples_c),
                    "fc_regression_slope": fc_regression_slope,   # FC = a × Charge + b
                    "fc_regression_offset": fc_regression_offset,
                    "fc_regression": fc_regression,
                    "timing_dry_min_learned": timing_dry_learned,
                    "timing_fc_min_learned": timing_fc_learned,
                    "timing_samples": _count(dry_time_samples_min),
                    "drop_bt_learned_c": drop_bt_learned_c,
                    "drop_bt_samples": _count(_drop_samples),
                    "drop_color_basis": (_drop_basis if _count(_drop_samples) >= 2 else None),
                    "coherent_profile": _profile_selected,
                    "coherent_profile_samples": _profile_n,
                    "coherent_profile_source": _profile_source.label,
                    "coherent_profile_key": _profile_source.key,
                    "coherent_profile_basis": _profile_basis,
                    "operator_reference": _operator_ref,
                    "reference_roast": _reference_out,
                    "prediction_error_summary": _prediction_error_summary,
                    "fc_bt_mad_c": fc_bt_mad_c,
                    "drop_bt_mad_c": drop_bt_mad_c,
                    "dev_trajectory_learned": dev_trajectory_learned,
                    "dev_traj_samples": dev_traj_n,
                    "peak_ror_learned": peak_ror_learned,   # setup loop
                    "peak_ror_n": peak_ror_n}

        crashes_raw = []
        flicks_raw = []

        for data in relevant_logs_data: # arrays are from charge to drop only
            tx          = data["timex"]
            tp_idx      = data["tp_index"]    # plus de fuite de scope
            phase_times = data["phase_times"] # plus de fuite de scope
            drop_time   = phase_times["drop"]
            f, c = find_flicks_crashes(
                data["delta_bt"], tx, phase_times, tp_idx,
                # delta series is in the display unit: the °C threshold scales on °F installs.
                prominence=DEV_EVENT_PROMINENCE_C * (1.8 if self.mode == "F" else 1.0),
                debounce_sec=20.0 * (1.5 - getattr(self, '_thermal_response_speed_cache', 0.70)),
            )

            # 3. Filter out Post-Drop artifacts immediately
            flicks_raw.append([item for item in f if item["time"] <= drop_time])
            crashes_raw.append([item for item in c if item["time"] <= drop_time])

        # 4. Merge using improved grouping
        crashes_detected = self._merge_events_by_phase(crashes_raw)
        flicks_detected = self._merge_events_by_phase(flicks_raw)
        # compute charge time after information is being loaded bu _get_delta_bt
        #time_index = self.lastprofiledata.get("timeindex",[])
        #charge_in_sec = time_index[0] if len(time_index) > 0 and time_index[0] > -1 else 0

        feedback_notes += self._crash_flick_feedback(crashes_detected, flicks_detected)

        master_graph_data = self._prepare_historical_graph_data(relevant_logs_data)
        return {
            "notes": feedback_notes,
            "actions": [],
            "graph": master_graph_data, # Contient maintenant ror_mean, bt_mean, etc.
            "crashes": crashes_detected,
            "flicks": flicks_detected,
            "fc_bt_learned_c": fc_bt_learned_c,
            **_pace_fields,
            "fc_bt_samples": _count(fc_samples_c),
            "fc_regression_slope": fc_regression_slope,   # FC = a × Charge + b
            "fc_regression_offset": fc_regression_offset,
            "fc_regression": fc_regression,
            "timing_dry_min_learned": timing_dry_learned,
            "timing_fc_min_learned": timing_fc_learned,
            "timing_samples": _count(dry_time_samples_min),
            "drop_bt_learned_c": drop_bt_learned_c,
            "drop_bt_samples": _count(_drop_samples),
            "drop_color_basis": (_drop_basis if _count(_drop_samples) >= 2 else None),
            "coherent_profile": _profile_selected,
            "coherent_profile_samples": _profile_n,
            "coherent_profile_source": _profile_source.label,
            "coherent_profile_key": _profile_source.key,
            "coherent_profile_basis": _profile_basis,
            "operator_reference": _operator_ref,
            "reference_roast": _reference_out,
            "prediction_error_summary": _prediction_error_summary,
            "fc_bt_mad_c": fc_bt_mad_c,
            "drop_bt_mad_c": drop_bt_mad_c,
            "heater_dry_learned": heater_dry_learned,
            "heater_mai_learned": heater_mai_learned,
            "heater_dev_learned": heater_dev_learned,
            "heater_samples": heater_samples,
            "heater_fc_learned": heater_fc_learned,        # item C
            "heater_fc_samples": len(heater_fc_samples),
            "fc_burner_tried": _fc_burner_tried,
            "heater_de_learned": heater_de_learned,
            "heater_de_samples": len(heater_de_samples),
            "pre_de_lead_learned": pre_de_lead_learned,
            "pre_de_step_learned": pre_de_step_learned,
            "pre_de_descent_samples": len(pre_de_lead_samples),
            "dev_trajectory_learned": dev_trajectory_learned,
            "dev_traj_samples": dev_traj_n,
            "peak_ror_learned": peak_ror_learned,   # setup loop
            "peak_ror_n": peak_ror_n,
            "drop_ror_learned_c": _med(drop_ror_samples_c),   # item A (Bench-Integration)
            "drop_ror_samples": _count(drop_ror_samples_c),
            "airflow_dry_learned": (_profile_selected.get("airflow_dry")
                                     if _profile_selected is not None and _adopt_n >= 2 else None),
            "airflow_mai_learned": (_profile_selected.get("airflow_maillard")
                                     if _profile_selected is not None and _adopt_n >= 2 else None),
            "airflow_dev_learned": (_profile_selected.get("airflow_dev")
                                     if _profile_selected is not None and _adopt_n >= 2 else None),
            "airflow_samples": (_adopt_n if _profile_selected is not None else 0),
            }
        #return {"notes": feedback_notes, "actions": adjustments, "graph": self._prepare_historical_graph_data(relevant_logs_data), "crashes": crashes_detected, "flicks": flicks_detected}

    def _merge_events_by_phase(self, events_list, proximity_sec=30):
        """
        Groups events by phase first, then by time.
        """
        flattened = [item for sublist in events_list for item in sublist]
        if not flattened: return []

        # Sort by phase then by time
        flattened.sort(key=lambda x: (x.get('phase', ''), x['time']))

        merged = []
        current_group = []

        for item in flattened:
            if not current_group:
                current_group.append(item)
                continue

            prev = current_group[-1]
            # Check if same phase AND within time window
            if item['phase'] == prev['phase'] and (item['time'] - prev['time']) <= proximity_sec:
                current_group.append(item)
            else:
                merged_item = self._average_event_group(current_group)
                if merged_item: merged.append(merged_item)
                current_group = [item]

        if current_group:
            merged_item = self._average_event_group(current_group)
            if merged_item: merged.append(merged_item)

        return merged

    def _adjust_deviation(self, bt_deviation: ProbeDeviation, roasting_plan: RoasterBasicPlan) -> RoasterBasicPlan:
        # Mean = (start_min + end_min) / 2
        mean_drop_dev = (bt_deviation.bt_at_drop.start_min + bt_deviation.bt_at_drop.end_min) / 2.0

        adjusted_phases = []
        plan_iterator = roasting_plan if isinstance(roasting_plan, list) else roasting_plan.plans

        for phase in plan_iterator:
            # Charge band is already expressed in measured BT (owner ruling
            # 2026-08-04) — it must NOT be shifted by the probe deviation.

            # Adjust Drop Temp: (min + mean, max + mean)
            new_drop_temp = (
                int(phase.drop_temp[0] + mean_drop_dev),
                int(phase.drop_temp[1] + mean_drop_dev)
            )

            adjusted_phase = RoasterBasicPlanPerPhase(
                name=phase.name,
                heater_cmfc=phase.heater_cmfc,
                total_time=phase.total_time,
                drying_time=phase.drying_time,
                maillard_time=phase.maillard_time,
                development_time=phase.development_time,
                dtr_pct=phase.dtr_pct,
                drop_temp=new_drop_temp,
                fc_temp=phase.fc_temp,
                dry_temp=phase.dry_temp,
            )
            adjusted_phases.append(adjusted_phase)

        return RoasterBasicPlan(plans=adjusted_phases)

    def _calculate_rpm_percentage(self, rpm_target: float,
                               min_rpm_percent: float = None,
                               step_rpm_percent: float = None) -> str:
        """
        Convert an RPM target to a percentage string.
        When RoasterContext is available, delegates to ctx.rpm_to_percent()
        which handles clamping and step resolution in RPM space.
        The min_rpm_percent / step_rpm_percent parameters are used only
        in the no-context fallback path (e.g. unit tests, plan preview
        without a loaded roaster).
        """
        if self._roaster_ctx is not None:
            return self._roaster_ctx.rpm_to_percent(rpm_target)

        # ── Generic fallback (no roaster context) ────────────────────────
        _min_pct  = min_rpm_percent  if min_rpm_percent  is not None else 40.0
        _step_pct = step_rpm_percent if step_rpm_percent is not None else 5.0
        FALLBACK_MIN_RPM = 34.0
        FALLBACK_MAX_RPM = 68.0
        rpm = max(FALLBACK_MIN_RPM, min(FALLBACK_MAX_RPM, rpm_target))
        pct = (rpm - FALLBACK_MIN_RPM) / (FALLBACK_MAX_RPM - FALLBACK_MIN_RPM) * 100.0
        pct = round(pct / _step_pct) * _step_pct
        return f"{max(_min_pct, min(100.0, pct)):.0f}%"

    def _clamp_batch_weight(self, charge_weight: float) -> float:
        """
        Clamp charge_weight to the roaster's valid batch range.
        Uses RoasterContext when available, otherwise passes the value through.
        """
        if self._roaster_ctx is not None:
            return self._roaster_ctx.clamp_batch(charge_weight)
        return charge_weight

    def _get_agtron_category(self, agtron_input: int | float | AgtronScale) -> str:
        if hasattr(agtron_input, 'name') and not isinstance(agtron_input, (int, float)):
            return agtron_input.name
        try:
            val = float(agtron_input)
            scale = agtron_scale_for(val)
            if scale is not None:
                return scale.name
        except (ValueError, TypeError):
            pass
        return ""

    def _compute_ror_at_drop(
        self,
        agtron_ratio: float,        # 0.0 = dark (Agtron 30) → 1.0 = light (Agtron 75)
        dev_time_min: float,               # development phase duration in minutes
        ror_dev_avg: float,         # average RoR during development (°C/min)
        fc_bt: float,             # first crack temperature (°C)
        drop_bt_temperature: float,           # drop temperature (°C)
        charge_weight: float,       # batch weight in grams
        density: float,             # bean density in g/L
        moisture_pct: float = 0.0,  # bean moisture % (0.0 = not measured)
        nominal_weight_g: float = 500.0,  # roaster's reference batch weight
        heat_retention: float = 0.65,     # roaster heat_retention_index [0-1]
        tech: "_TechnologyProfile" = _TECH_GENERIC,   # profil technologie
    ) -> float:
        """
        Computes a physiologically coherent RoR at drop point.

        The RoR at drop is NOT simply ror_dev_avg - 1.0. It depends on:

        1. ROAST DEPTH (agtron_ratio):
            Light roasts are dropped while RoR is still relatively high (fast
            moving curve, flavor complexity preserved). Dark roasts need a much
            lower RoR at drop to prevent over-development momentum after drop.

        2. DEVELOPMENT PHASE DURATION (dev_time_min):
            A short dev phase means the curve hasn't decelerated much yet —
            RoR at drop is close to ror_dev_avg.
            A long dev phase allows more deceleration — RoR at drop is lower.

        3. THERMAL DELTA DURING DEVELOPMENT (drop_bt_temperature - fc_bt):
            The actual temperature rise during development constrains how fast
            RoR can decay. A small delta with a long dev_time_min = aggressive decay.
            A large delta = sustained RoR, less decay.

        4. THERMAL MASS (charge_weight, density):
            Heavier and denser loads retain heat longer — the deceleration of
            RoR is slower, meaning RoR at drop stays higher for a given dev_time_min.
            Light loads decelerate faster.

        5. WATER ACTIVITY (optional):
            High WA beans carry more latent moisture into development, which
            absorbs energy and causes a steeper RoR drop toward the end.
            Low WA beans behave more predictably.

        Returns
        -------
        float : RoR at drop in °C/min, clamped to [0.8, ror_dev_avg - 0.3].
        """

        # ── 1. ROAST DEPTH BASELINE — bonnes pratiques par TYPE de machine ──────
        # Sans historique, le plan suit les bonnes pratiques par type de machine.
        # FIR/NIR droppent avec un RoR plus vif que les tambours classiques :
        # light 5,5 / dark 4,0 °C/min vs light 3,5 / dark 2,0.
        ROR_AT_DROP_DARK  = tech.ror_at_drop_dark
        ROR_AT_DROP_LIGHT = tech.ror_at_drop_light
        base_ror_at_drop = ROR_AT_DROP_DARK + (ROR_AT_DROP_LIGHT - ROR_AT_DROP_DARK) * agtron_ratio

        # ── 2. DEVELOPMENT DURATION DECELERATION ────────────────────────────────
        # Compute the mean deceleration rate from FC to drop.
        # If dev_time_min is short, actual deceleration is small (RoR barely drops from avg).
        # If dev_time_min is long, RoR has had time to fall significantly.
        #
        # We model the RoR decay as a fraction of ror_dev_avg based on how long
        # the development phase ran relative to its "natural" deceleration window.
        # Reference: a 2-minute dev phase allows full deceleration to target;
        # anything shorter preserves more of the initial RoR.
        REFERENCE_DEV_TIME = 2.0  # minutes — full deceleration reference
        decel_factor = min(1.0, dev_time_min / REFERENCE_DEV_TIME)  # 0.0 → 1.0

        # The actual deceleration from ror_dev_avg toward base_ror_at_drop
        # is scaled by how much time was available.
        decel_contribution = (ror_dev_avg - base_ror_at_drop) * decel_factor

        # ── 3. THERMAL DELTA CORRECTION ─────────────────────────────────────────
        # delta_T = drop_bt_temperature - fc_bt: the temperature rise during development.
        # A high delta with short dev_time_min means the curve is steep → RoR stays high.
        # A low delta with long dev_time_min means the curve is nearly flat → RoR is low.
        delta_T_dev = max(0.0, drop_bt_temperature - fc_bt)

        # Instantaneous RoR implied by the actual thermal curve shape:
        # ror_implied = delta_T / dev_time_min  (simple average slope of the dev phase)
        # We use this to anchor our estimate — the RoR at drop cannot be much
        # higher than the average slope of the whole development arc.
        ror_implied_avg = delta_T_dev / dev_time_min if dev_time_min > 0 else ror_dev_avg

        # Blend between the depth-based estimate and the curve-implied slope.
        # Weight: 30% implied (physics), 70% depth-based (style intent).
        ror_blended = 0.3 * ror_implied_avg + 0.7 * base_ror_at_drop

        # Apply the deceleration reduction on top of the blended estimate
        drop_ror = ror_blended - (decel_contribution * 0.5)

        # ── 4. THERMAL MASS ADJUSTMENT ──────────────────────────────────────────
        # Point 4: use roaster's nominal batch weight (from optimal_batch_capacity_g)
        # instead of the hardcoded 500 g reference, so the adjustment is zero at
        # the machine's intended operating point.
        # Point 5: scale the per-unit adjustment by heat_retention_index:
        #   high retention (cast-iron drum, e.g. Santoker 0.90) → RoR decelerates
        #   more slowly → higher RoR at drop for a given batch size.
        #   low retention  (fluid bed, e.g. IKAWA 0.20) → faster deceleration.
        NOMINAL_DENSITY = 700.0   # g/L (bean reference, not machine-specific)

        # Base weight adjustment scaled by retention index (higher retention = slower deceleration).
        # Coefficient 0.27 calibrated on 83 real roasts (r=0.46 batch_weight vs delta_temp_dev).
        weight_adj = ((charge_weight - nominal_weight_g) / 500.0) * 0.27 * heat_retention

        # Density adjustment (denser beans have more thermal inertia)
        density_adj = ((_density_or_reference(density) - NOMINAL_DENSITY) / 50.0) * 0.08

        drop_ror += weight_adj + density_adj

        # ── 5. RESIDUAL WATER MASS ──────────────────────────────────────────────
        # Dense AND wet keeps its thermal inertia and holds its RoR to the end;
        # light AND dry loses its energy fast. Stacks with the density term above.
        if moisture_pct > 0.0:
            _moist_delta = moisture_pct - _MOISTURE_NEUTRAL
            moisture_adj = _clamp(_moist_delta, -_MOISTURE_POINTS_MAX,
                                  _MOISTURE_POINTS_MAX) * 0.12
            drop_ror += moisture_adj
            _logd.debug(
                f"Moisture correction: {moisture_pct:.1f}%, delta={_moist_delta:+.2f} pt, "
                f"adj={moisture_adj:+.3f}°C/min")

        # ── 6. FINAL BOUNDS ──────────────────────────────────────────────────────
        # Hard floor: RoR at drop must be positive (bean is still gaining heat
        # until it physically leaves the drum).
        # Hard ceiling: cannot exceed ror_dev_avg - 0.3 (must be decelerating
        # at least slightly — a flat or accelerating RoR at drop indicates
        # under-development, which we flag but still clamp).
        # Bande saine par technologie : rayonnement [3,5 ; 7,0], tambour 0,5.
        ROR_DROP_FLOOR   = tech.ror_drop_floor    # °C/min minimum (preferred)
        ROR_DROP_CEILING = ror_dev_avg - 0.3      # must be below dev average
        if tech.ror_drop_ceiling is not None:
            ROR_DROP_CEILING = min(ROR_DROP_CEILING, tech.ror_drop_ceiling)

        # When ror_dev_avg is very low (< 0.8), the ceiling falls below the floor and
        # the old max(floor, min(ceiling, x)) returned the floor — i.e. a drop RoR
        # ABOVE the ceiling, silently breaking the "must be decelerating" guarantee.
        # Deceleration (staying below dev average) takes priority over the cosmetic
        # floor, so collapse the floor down to the ceiling when they cross.
        effective_floor = min(ROR_DROP_FLOOR, ROR_DROP_CEILING)
        drop_ror = max(effective_floor, min(ROR_DROP_CEILING, drop_ror))

        _logd.debug(
            f"drop_ror={drop_ror:.2f}°C/min "
            f"[base={base_ror_at_drop:.2f}, blended={ror_blended:.2f}, "
            f"decel={decel_contribution:.2f}, "
            f"mass_adj={weight_adj+density_adj:+.2f}]"
        )

        return round(drop_ror, 2)

    @staticmethod
    def _adopt_learned(grid_value: float, learned: float | None,
                       n: int) -> "tuple[float, _PlanSource]":
        """
        Politique d'adoption progressive UNIQUE pour tout paramètre appris de
        l'historique (FC, durées de phase…) : n>=3 → valeur cohérente telle
        quelle ; n==2 → blend 50/50 avec la chaîne grille ; sinon grille.
        Retourne (valeur, source). Le caller reste responsable des bornes de
        plausibilité (passer learned=None si hors bornes).
        """
        if learned is not None:
            if n >= 3:
                return learned, _PlanSource(_SRC_LEARNED, n, f"learned (n={n})")
            if n == 2:
                return ((learned + grid_value) / 2.0,
                        _PlanSource(_SRC_BLEND, n, "learned/grid blend (n=2)"))
        return grid_value, _SOURCE_GRID

    @staticmethod
    def _build_pchip_curve(waypoints: list[dict]) -> dict:
        """
        PCHIP grids (1 s resolution) from explicit °C anchor waypoints.
        Shared by generate_bt_curve_waypoints (initial plan) and
        replan_from_milestone (mid-roast re-anchoring): both must produce
        the exact same curve structure so plan consumers cannot tell a
        re-fitted curve from an original one.
        """
        knot_t  = [float(wp["time_min"]) for wp in waypoints]
        knot_bt = [float(wp["bt"])       for wp in waypoints]

        # Guard: knot times must be strictly increasing.
        # Clamp t_pre_drop if fc_time_min is very close to drop_time_min.
        if knot_t[-2] >= knot_t[-1]:
            knot_t[-2] = knot_t[-1] - 0.25

        pchip = Pchip(knot_t, knot_bt)

        # Evaluate at 1-second resolution
        time_grid = arange(0.0, knot_t[-1] + 1.0 / 60.0, 1.0 / 60.0)  # step = 1 s in minutes
        bt_grid   = [clip(v, 20.0, knot_bt[-1] + 10.0) for v in pchip(time_grid)]

        # ROR = first derivative of the PCHIP (°C/min)
        ror_grid = pchip.derivative(time_grid)
        window_size = 30  # seconds
        if len(ror_grid) > window_size:
            ror_grid = moving_average(ror_grid, window_size)
        ror_grid = [clip(v, -2.0, 28.0) for v in ror_grid]  # smooths numerical noise at endpoints

        return {
            "time_min":  time_grid,
            "bt_plan":   [round_half_even(v, 2) for v in bt_grid],
            "ror_plan":  [round_half_even(v, 2) for v in ror_grid],
            "waypoints": waypoints,
        }

    # Seuils de la vérification RoR du Maillard — voir _maillard_conflict.
    _MAI_ROR_CRASH_C: Final[float] = 3.5    # °C/min : sous ce seuil le RoR s'effondre
    _OBSERVABLE_PCT:  Final[float] = 5.0    # jamais plus de 5 % à la fois…
    _OBSERVABLE_SEC:  Final[float] = 30.0   # …ni plus d'un cran par 30 s

    @classmethod
    def _maillard_conflict(cls, r_de_c: float, r_fc_c: float,
                           heater_drop_pct: float, maillard_time_min: float) -> str:
        """Le Maillard demandé est-il tenable ? "" si oui, sinon lequel des trois.

        Décision extraite en helper PUR parce qu'aucun plan du corpus ne la
        déclenche : laissée en ligne, elle n'aurait aucune couverture, et c'est
        précisément le code qui doit fonctionner le jour où le setup dérape.

        - `acceleration` : le RoR devrait MONTER pendant le Maillard — trop de
          degrés à couvrir dans le temps imparti, flick garanti.
        - `crash` : il s'effondre avant le FC — profil plat, pain grillé.
        - `illegible` : la descente de brûleur exigée dépasse ce qu'on peut
          voir (5 %/30 s) ; contrainte d'APPRENTISSAGE, pas de physique.

        Ordre volontaire : l'accélération et le crash disent que la géométrie
        elle-même est fausse ; l'illisibilité ne dit que l'inverse d'un feu
        initial trop haut. Un plan qui cumule les deux est d'abord un problème
        de géométrie.
        """
        if r_de_c <= 0.0:
            return ""          # pas de pente de référence : on se tait
        if r_fc_c >= r_de_c:
            return "acceleration"
        if r_fc_c < cls._MAI_ROR_CRASH_C:
            return "crash"
        allowed = (max(0.0, maillard_time_min) * 60.0
                   / cls._OBSERVABLE_SEC) * cls._OBSERVABLE_PCT
        if max(0.0, heater_drop_pct) > allowed:
            return "illegible"
        return ""

    @staticmethod
    def _planned_ror_at(curve: dict, t_min: float) -> float:
        """RoR (°C/min) de la courbe planifiée à un instant donné.

        Sert à lire R_DE — la pente RÉELLE à la sortie du séchage — au lieu d'une
        constante ou de la moyenne du séchage : le RoR décroît déjà pendant le
        séchage, sa moyenne surestimerait la valeur d'entrée du Maillard, et la
        vérification du Maillard y est très sensible. Renvoie 0.0 si la courbe
        est absente ou dégénérée (la vérification se tait alors).
        """
        try:
            times = curve["time_min"]
            rors  = curve["ror_plan"]
            if not times or not rors:
                return 0.0
            idx = min(range(len(times)), key=lambda i: abs(times[i] - float(t_min)))
            return max(0.0, float(rors[min(idx, len(rors) - 1)]))
        except (KeyError, TypeError, ValueError, IndexError):
            return 0.0

    @staticmethod
    def format_time(t: float) -> str:
        total_seconds = round(t * 60)
        minutes, seconds = divmod(total_seconds, 60)
        return f"{minutes:02d}:{seconds:02d}"

    def _verify_maillard_ror(self, *, curve: dict, dry_time_min: float,
                              maillard_time_min: float, ma_bt_temperature: float,
                              ror_maillard: float, heater_dry: float,
                              heater_pre_fc: float, ror_scale: float,
                              mode: str, decay_k: float,
                              env_fc_entry_ror_c: "float | None" = None,
                              ) -> "tuple[float, str, str]":
        """Vérification RoR du Maillard (banc 2026-08-05).

        DERNIÈRE étape, strictement informative. `decay_k` is an empirical
        geometric fallback, not a stable machine property. Les durées sont déjà
        fixées (dev → total → séchage → Maillard = reste) : on ne dérive JAMAIS
        une durée d'un RoR, ce serait remettre l'observable aux commandes.
        On lit ici ce que la géométrie retenue EXIGE, et on dit quand c'est
        intenable. Le plan ne résout pas le conflit — il signale que le setup
        était mauvais et limite les dégâts. Une réaction en chaîne ne se
        rattrape pas en cours de route.

          RoR(u) = R_FC + (R_DE − R_FC)·(1−u)^k     u = fraction du Maillard
          moyenne = R_FC + (R_DE − R_FC)/(k+1)
          R_FC    = (moyenne·(k+1) − R_DE)/k

        R_DE vient de la GÉOMÉTRIE RÉELLE du séchage — la pente de la courbe
        planifiée au jalon DRY END, pas une constante ni la moyenne du séchage
        (le RoR décroît déjà pendant le séchage, la moyenne le surestimerait).
        Le modèle y est très sensible.

        Renvoie (ror_fc_c, conflit, note) : `conflit` est "" | "acceleration" |
        "crash" | "illegible", `note` est le texte opérateur déjà formaté pour
        `conflit` ("" si aucun conflit).
        """
        _k: float = decay_k
        _r_de_c: float = self._planned_ror_at(curve, dry_time_min)
        ror_fc_c: float = ror_maillard
        if _r_de_c > 0.0 and _k > 0.0:
            ror_fc_c = (ror_maillard * (_k + 1.0) - _r_de_c) / _k
        _drop_required_pct = max(0.0, heater_dry - heater_pre_fc)
        ## Le diagnostic garde la valeur GÉOMÉTRIQUE : c'est elle qui révèle une
        ## courbe intenable. Seule la valeur PUBLIÉE passe à la prescription.
        _mai_conflict: str = self._maillard_conflict(
            _r_de_c, ror_fc_c, _drop_required_pct, maillard_time_min)
        _ror_fc_geom_c: float = ror_fc_c
        ## Sous enveloppe, la pente d'arrivée au FC est PRESCRITE, pas déduite
        ## d'une décroissance géométrique.
        if env_fc_entry_ror_c is not None:
            if abs(_ror_fc_geom_c - env_fc_entry_ror_c) > 1.0:
                _logd.info(
                    f"RoastPlan: drawn curve arrives at first crack at "
                    f"{_ror_fc_geom_c:.1f}°C/min, envelope prescribes "
                    f"{env_fc_entry_ror_c:.1f}")
            ror_fc_c = min(env_fc_entry_ror_c, ror_maillard)   # le RoR ne remonte pas au FC
        note = ""
        if _mai_conflict:
            _logd.warning(
                f"RoastPlan: Maillard conflict [{_mai_conflict}] — R_DE {_r_de_c:.1f} → "
                f"R_FC {_ror_fc_geom_c:.1f}°C/min to cover {ma_bt_temperature:.1f}°C in "
                f"{maillard_time_min:.2f}min, burner down {_drop_required_pct:.0f}%. "
                f"The setup was wrong; the plan reports it and does not correct it.")
            note = {
                "acceleration": _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Geometry note: covering {0}°{1} in {2} of Maillard makes the reference curve rise: look at the charge setup or the Maillard duration.")),
                "crash": _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Geometry note: the reference curve falls to {3}°{1}/min before first crack to cover {0}°{1} in {2}.")),
                "illegible": _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Geometry note: the planned heater change is {4}% across a {2} Maillard: an unusual reference shape.")),
            }[_mai_conflict].format(
                f"{ma_bt_temperature * ror_scale:.0f}", mode,
                self.format_time(maillard_time_min),
                f"{_ror_fc_geom_c * ror_scale:.1f}", f"{_drop_required_pct:.0f}")
        return ror_fc_c, _mai_conflict, note

    @staticmethod
    def _resolve_plan_confidence(
            *, fc_source: "_PlanSource", timing_source: "_PlanSource",
            drop_source: "_PlanSource",
            fc_bt_mad_c: "float | None",
            soak_dcharge_c: float, soak_dheater_pct: int,
            minutes_since_last_drop: "float | None", ror_scale: float,
    ) -> "_PlanConfidence":
        """Descriptive history support and conservative tolerances.
        back-to-back operator note (design validé 2026-07-04, banc
        2026-08-05).

        Pure: no history, no ctx object — fc_bt_mad_c is read out of
        history at the call site, soak_dcharge_c/soak_dheater_pct out of
        the charge-setup stage's result, exactly like heater_max_pct in
        _resolve_burner_setpoints. Returns the confidence level, its
        tolerance factor, its translated display string, and the heat-soak
        note (None unless the correction is negative and a time since the
        last drop was supplied).
        """
        # ── Confiance du plan & seuils adaptatifs (design validé 2026-07-04) ─
        # Les sources (grid/blend/learned) et la dispersion MAD de l'historique
        # calibrent les seuils consommés par le coach (bandes RoR relatives) et
        # par le bilan d'adhérence EOR : un grain maîtrisé resserre (×0.8), un
        # plan grille relâche (×1.35), un historique fourni mais dispersé
        # (MAD FC > 2.5 °C — jalons mal marqués, lots hétérogènes) est
        # rétrogradé à medium.
        def _src_score(src: "_PlanSource") -> int:
            # Sur la CLÉ, jamais sur le libellé. « skeleton » vaut un demi-point
            # comme le blend : la cible thermique est apprise d'un roast réel, mais
            # le plan ne sait rien de la conduite qui l'a produite.
            if src.key in (_SRC_BLEND, _SRC_SKELETON):
                return 1
            return 2 if src.key == _SRC_LEARNED else 0
        _conf_score = _src_score(fc_source) + _src_score(timing_source) + _src_score(drop_source)
        _conf_level = ("grid only" if _conf_score == 0 else
                       "consistent history" if _conf_score >= 4 else "partial history")
        _fc_mad = fc_bt_mad_c
        if (_conf_level == "consistent history" and _fc_mad is not None
                and _fc_mad > 2.5):
            _conf_level = "partial history"
        # Un niveau, un facteur. Le plan grille relâche parce qu'il ne sait rien
        # de CE grain ; l'historique cohérent resserre parce qu'il en sait
        # quelque chose et que le suivi doit être d'autant plus strict. Le
        # ×0.8 avait disparu lors de la réécriture, laissant l'appris toléré
        # exactement comme le partiel — le niveau haut ne servait plus à rien.
        _tol_factor = {"grid only": 1.35, "partial history": 1.0,
                       "consistent history": 0.8}[_conf_level]
        _conf_display = {
            "grid only": _tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan", "grid only")),
            "partial history": _tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan", "partial history")),
            "consistent history": _tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan", "consistent history")),
        }[_conf_level]
        _logd.info(f"RoastPlan: history support={_conf_level} (score={_conf_score}, "
                   f"fc_mad={_fc_mad}) → tolerance ×{_tol_factor}")

        # Small-batch operator note removed 2026-08-04 along with the charge
        # pull-down it described (see the charge-band block above).

        # ── Heat-soak : note opérateur + clé machine (unités natives) ────────
        _soak_note: 'str | None' = None
        if soak_dcharge_c < 0.0 and minutes_since_last_drop is not None:
            _soak_note = _tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "Back-to-back ({0} min since last drop): charge {1}°, dry heater {2}%")).format(
                f"{minutes_since_last_drop:.0f}",
                f"{soak_dcharge_c * ror_scale:+.1f}", f"{soak_dheater_pct:+d}")

        return _PlanConfidence(level=_conf_level, tol_factor=_tol_factor,
                                display=_conf_display, soak_note=_soak_note)

    ## Loi de l'humidité du grain. Le TEMPS de séchage n'en dépend presque pas :
    ## à grain constant le corpus SW (47 roasts, 9 grains, 350-450 g) donne
    ## -0,20 min/pt, IC95 % [-0,58 ; +0,07]. On retient la borne haute — un effet
    ## marginal, jamais la droite physique de 0,40 min/pt (hors de l'intervalle).
    ## Le calendrier vient du cultivar et du process, l'humidité règle l'énergie.
    _MOISTURE_DRY_TIME_MIN_PER_POINT: Final[float] = 0.07
    _MOISTURE_DRY_HEATER_PCT_PER_POINT: Final[float] = 0.9
    _MOISTURE_FC_HEATER_PCT_PER_POINT: Final[float] = 1.0
    _MOISTURE_MAILLARD_TIME_MIN_PER_POINT: Final[float] = 0.2

    @classmethod
    def _green_moisture_effect(cls, moisture: "_GreenPairValue") -> "_GreenMoistureEffect":
        """Deltas from the bean's water MASS, as a continuous law (spec §5).

        Signs are constant across the range — no lever turns at the neutral. The
        first-crack burner is one-sided upward (a dry bean has no momentum
        problem at the crack) and the Maillard body compensation one-sided
        downward (a wet bean already builds its own pressure).
        """
        if not moisture.known:
            return _GreenMoistureEffect()
        _n: float = moisture.value
        _effect = _GreenMoistureEffect(
            d_dry_time_min=cls._MOISTURE_DRY_TIME_MIN_PER_POINT * _n,
            d_heater_dry_pct=cls._MOISTURE_DRY_HEATER_PCT_PER_POINT * _n,
            d_heater_fc_pct=cls._MOISTURE_FC_HEATER_PCT_PER_POINT * max(0.0, _n),
            d_maillard_time_min=(cls._MOISTURE_MAILLARD_TIME_MIN_PER_POINT
                                 * max(0.0, -_n)),
        )
        _logd.debug(
            f"Green moisture [{moisture.label}]: {_n:+.2f} pt → "
            f"dry {_effect.d_dry_time_min:+.2f} min, dry heater "
            f"{_effect.d_heater_dry_pct:+.1f}%, FC heater "
            f"{_effect.d_heater_fc_pct:+.1f}%, Maillard "
            f"{_effect.d_maillard_time_min:+.2f} min")
        return _effect

    @staticmethod
    def _charge_setup(*, process_type_lower: str, varieties: str = "",
                       family_weight: float = 0.0,
                       moisture: "_GreenPairValue", structure: "_GreenPairValue",
                       ambient_temp_c: "float | None",
                       minutes_since_last_drop: "float | None",
                       thermal_mass_idx: float, heat_retention_idx: float,
                       pressure_k: float = 1.0, ctx: "RoasterContext | None" = None) -> "_ChargeSetup":
        """Charge band by PROCESS, bean/ambient modulation, and inter-batch
        heat-soak correction (banc 2026-08-05) — owner ruling 2026-08-04 on
        the doctrine (process sets the band, batch weight is deliberately
        absent from both the band and the modulation).

        Pure: no history, no ctx object. Returns the band and the
        pre-modulation midpoint alongside the final temperature — see
        _ChargeSetup for why both survive the stage.
        """
        # ── Charge band by PROCESS ───────────────────────────────────────────
        # The process sets the band, in measured BT. Roast level, batch weight and
        # history do not touch the charge; bean/ambient modulation is capped below
        # at ±_CHARGE_MODULATION_MAX_C. Decaf is tested first (can co-occur with a
        # process word, e.g. "decaf washed").
        _process = _process_key(process_type_lower)
        # the roaster's (roasters.json), else the common default (P4-44)
        _charge_band = (float(machine_value(ctx, "charge_floor_c")),
                        float(machine_value(ctx, "charge_ceiling_by_process_c")[_process]))

        ## ── Équation double : process ET famille (Hoos 2026) ────────────────
        ## charge = neutre + Δprocess + w · Δfamille (+ modulations, plus bas)
        ##
        ## Les deux termes ne sont PAS de même nature, et c'est ce qui interdit
        ## une moyenne pondérée : le PROCESS est un risque de surface, donc un
        ## plafond ; la FAMILLE est une intention de rythme, donc une cible. Le
        ## clamp plus bas fait gagner la sécurité sur la préférence — un Typica
        ## nature ne peut pas se charger comme un Typica lavé, ce qui est la
        ## bonne précédence et ce que dit Hoos (le process ajoute une couche
        ## sans effacer la génétique).
        ##
        ## Le poids `w` n'est pas une constante à régler : c'est la confiance
        ## dans l'identité génétique, la réserve que Hoos pose lui-même (20-25 %
        ## de pollinisation croisée, erreurs de pépinière). w = 0 ramène
        ## exactement au comportement antérieur, donc aucun roast dont la variété
        ## est inconnue ne change.
        ##
        ## Transmission MESURÉE (bench_charge_authority.py) : +0,41 °C de TP par
        ## °C de charge, soit ~2 s de séchage par °C — les ±4 °C valent ~15 s.
        ## Sens par famille DÉCLARÉ, pas appris : le corpus n'a ni assez de
        ## cultivars ni de signal qualité pour le valider.
        ## `_charge_nominal` reste le milieu de bande AVANT la famille : c'est
        ## lui qui alimente la régression FC. La famille est un prior DÉCLARÉ ;
        ## la régression est APPRISE sur des charges réellement pratiquées, et la
        ## décaler d'un prior ferait bouger une prédiction apprise au nom d'une
        ## variété saisie à la main.
        _charge_nominal: float = (float(machine_value(ctx, "charge_neutral_c"))
                                  + float(machine_value(ctx, "charge_process_offset_c")[_process]))
        _charge_temperature: float = _charge_nominal
        _family_name: str = ""
        _family_delta: float = 0.0
        _matched = match_variety_family(varieties)
        if _matched is not None and family_weight > 0.0:
            _family_name, _raw_delta = _matched
            _family_delta = family_weight * _raw_delta
            _charge_temperature += _family_delta
            _logd.info(
                f"RoastPlan: charge family {_family_name} {_raw_delta:+.0f}°C "
                f"x weight {family_weight:.2f} = {_family_delta:+.1f}°C")

        # ── Modulation by bean and ambient constants, capped ────────────────
        # Only a few degrees of authority: the band is the doctrine, these
        # constants brush around it. Batch weight is deliberately absent — not
        # because the mass does not matter, it dominates, but because the charge
        # is far too weak a lever to answer it. Measured on the corpus
        # (bench_charge_authority.py, n=56 since 2025-11): the charge moves the
        # turning point by +0.41 °C per degree while 100 g move it by -17 °C, so
        # compensating a 150 g swing would take +63 °C of charge, twice the range
        # the machine offers. Setting the charge from the batch size (Hoos) is a
        # gas-drum rule: there the preheated drum IS the energy store, while a
        # radiant electric feeds the batch from the element in real time. The
        # batch size is answered by the burner and the phase durations instead.
        # Each input is gated on a
        # plausibility window first (out-of-window readings contribute 0).
        # One term per physical quantity: the water MASS to heat and the STRUCTURE
        # to heat it through. The aw is deliberately absent — it says how easily
        # water leaves, not how much energy it costs, so it drives the airflow.
        # Ambient humidity is absent too: it does not act on the roast in
        # progress, it acts BETWEEN roasts by drifting the bean's aw in storage.
        def _plausible(value: "float | None", lo: float, hi: float, label: str) -> "float | None":
            # `None` is the "not measured" sentinel here, not 0.0 (which would make
            # a room genuinely at 0 °C unreadable).
            if value is None:
                return None
            if not (lo <= float(value) <= hi):
                _logd.warning(f"RoastPlan: {label} {float(value):.1f} out of plausible "
                              f"range [{lo:g}, {hi:g}] — ignored for the charge modulation")
                return None
            return float(value)

        _ambient_ok = _plausible(ambient_temp_c, -10.0, 60.0, "ambient temperature")

        # Water mass: the thermal buffer. Its 4.184 J/g·K protects the surface
        # from scorching while heat is pushed to the core, so a wetter bean takes
        # a hotter charge and a drier one a gentler charge, symmetrically.
        _mod_moisture = _CHARGE_C_PER_MOISTURE_POINT * moisture.value if moisture.known else 0.0
        _mod_ambient = (20.0 - _ambient_ok) * 0.2 if _ambient_ok is not None else 0.0
        _modulation_max_c = float(machine_value(ctx, "charge_modulation_max_c"))
        _charge_modulation = _clamp(
            _mod_moisture + _mod_ambient, -_modulation_max_c, _modulation_max_c)
        charge_bt_temperature: float = _clamp(
            _charge_temperature + _charge_modulation, _charge_band[0], _charge_band[1])

        # Structure: a dense bean absorbs and demands more; a light one scorches.
        # Applied AFTER the band clamp, like the heat soak: the band encodes a
        # SURFACE risk (process sugars), the density a STRUCTURE one, and a dense
        # bean legitimately charges past what its process band alone allows.
        # Silent for the many beans inside the density dead band — the override
        # still exists, it simply has nothing to say between 680 and 740 g/L.
        _mod_structure = _clamp(
            _CHARGE_C_PER_STRUCTURE_INDEX * structure.value if structure.known else 0.0,
            -_CHARGE_STRUCTURE_MAX_C, _CHARGE_STRUCTURE_MAX_C)
        charge_bt_temperature = _clamp(charge_bt_temperature + _mod_structure,
                                       _CHARGE_ABSOLUTE_MIN_C, _CHARGE_ABSOLUTE_MAX_C)
        # Pression du lieu : un effet de LIEU, appliqué après la bande comme la structure.
        if pressure_k != 1.0:
            _charge_before_k = charge_bt_temperature
            charge_bt_temperature = _clamp(
                charge_bt_temperature * (1.0 + _K_CHARGE * (pressure_k - 1.0)),
                _CHARGE_ABSOLUTE_MIN_C, _CHARGE_ABSOLUTE_MAX_C)
            _logd.info(f"RoastPlan: charge {_charge_before_k:.1f}→{charge_bt_temperature:.1f}°C "
                       f"for the station pressure (K={pressure_k:.3f})")
        _logd.info(
            f"RoastPlan: charge {charge_bt_temperature:.1f}°C — band {_charge_band} "
            f"({process_type_lower or 'washed default'}), in-band modulation "
            f"{_charge_modulation:+.1f}°C (moisture {_mod_moisture:+.1f} [{moisture.label or 'absent'}], "
            f"ambient {_mod_ambient:+.1f}), structure {_mod_structure:+.1f} "
            f"[{structure.label or 'absent'}] out of band")

        # The charge is doctrine-driven: a small batch charges at the same
        # temperature, which is precisely what lets it reach a higher turning
        # point and dry faster.

        # ── Heat-soak inter-batch (design validé 2026-07-04) ────────────────
        # Batch 2+ : appliqué APRÈS le clamp grille — la correction doit
        # pouvoir passer sous le plancher de la grille (c'est son objet).
        # Le heater dry est corrigé plus bas, au moment de son calcul.
        _soak_dcharge_c: float = 0.0
        _soak_dheater: int = 0
        _soak_tau: float = 0.0
        if minutes_since_last_drop is not None and minutes_since_last_drop >= 0.0:
            _soak_dcharge_c, _soak_dheater, _soak_tau = heat_soak_correction(
                minutes_since_last_drop, thermal_mass_idx, heat_retention_idx)
            if _soak_dcharge_c < 0.0:
                charge_bt_temperature = max(120.0, charge_bt_temperature + _soak_dcharge_c)
                _logd.info(
                    f"RoastPlan: heat soak — charge {_soak_dcharge_c:+.1f}°C, dry heater "
                    f"{_soak_dheater:+d}% ({minutes_since_last_drop:.0f} min since drop, τ={_soak_tau:.0f} min)")

        return _ChargeSetup(
            family_name=_family_name, family_delta_c=_family_delta,
            band=_charge_band, nominal_temperature_c=_charge_nominal,
            temperature_c=charge_bt_temperature, soak_dcharge_c=_soak_dcharge_c,
            soak_dheater_pct=_soak_dheater, soak_tau_min=_soak_tau)

    @staticmethod
    def _base_phase_durations(*, roast_constraints: RoasterBasicPlanPerPhase,
                               structure: "_GreenPairValue") -> "tuple[float, float, float]":
        """Nominal total/drying/development durations, before water-activity
        and cross-roast calibration are applied. Pure — depends only on
        roast_constraints. Returns (total_time_min, dry_time_min, dev_time_min).
        """
        # ── Phase timings anchored on TOTAL ──────────────────────────────────
        # Drying and development both come from their own grid band; Maillard is
        # the remainder of the total (the grid is self-consistent: total_time is
        # exactly the sum of the three phase bands). Drying share falls out of the
        # grid rather than being imposed: ~46% of the roast in Very Light down to
        # ~33% in Extremely Dark.
        total_time_min: float = _mean(roast_constraints.total_time[0], roast_constraints.total_time[1])
        # Water reaches the drying duration once, through _green_moisture_effect.
        dry_time_min: float = _mean(roast_constraints.drying_time[0],
                                    roast_constraints.drying_time[1])
        if structure.known:
            # A dense bean holds its steam longer, so it dries a touch slower.
            dry_time_min += _DRY_MIN_PER_STRUCTURE_INDEX * structure.value

        # Development is an absolute DURATION, taken from the professional band
        # for the target roast level — not derived from a DTR target. The ratio is
        # a consequence of the whole roast, reported below, never the driver
        # (same doctrine as the rate of rise: settings are the cause).
        dev_time_min: float = _mean(roast_constraints.development_time[0], roast_constraints.development_time[1])
        return total_time_min, dry_time_min, dev_time_min

    ## Plancher de séchage : ancre du Skywalker et son coefficient d'inertie.
    ## Le plancher d'une AUTRE machine se déduit de son propre coefficient — pas
    ## d'un champ de plus : `dev_thermal_inertia_factor` est justement là pour ça
    ## (rappel de Tilau, 2026-08-08). Une machine plus inerte met plus longtemps
    ## à chasser l'eau, à charge relative égale.
    _DRY_FLOOR_ANCHOR_MIN: Final[float] = 4.0    # 4:00 à charge optimale…
    _DRY_FLOOR_ANCHOR_INERTIA: Final[float] = 0.45   # …pour l'inertie du Skywalker
    _DRY_FLOOR_FIXED_SHARE: Final[float] = 0.55  # part indépendante de la masse

    ## Part de creux À LA MASSE NOMINALE de la machine, et sensibilité de cette
    ## part à l'écart RELATIF de charge. Mesurés le 2026-08-11 sur les 94 roasts
    ## exploitables du corpus Skywalker : creux = charge × (0,487 + 0,396 ×
    ## (masse − nominale) / nominale), MAE 5,1 °C, LOO 5,2 °C, biais nul.
    ## Le terme de masse est NORMALISÉ par la nominale de la machine, il est donc
    ## neutre en forme : contrôlé sur le Cormorant (nominale 450 g, roasts à
    ## 500 g), il prédit un creux de 0,531 pour 0,544 mesuré — 2,5 °C d'erreur,
    ## contre 18 °C pour la part fixe seule.
    ## ── Point de retournement : TABLE D'ANCRES, pas une formule ─────────────
    ## Une seule formule sur toute la plage extrapole hors du mesuré sans le
    ## dire. Comme pour une déviation de sonde, ce qui décrit la machine est un
    ## JEU DE CONSTANTES PAR PALIER, chacune traçable à sa mesure et à son n.
    ##
    ## ⚠️ Les ancres sont NEUTRES PAR MACHINE : un RATIO de masse (lot / nominal)
    ## vers une PART DE CREUX (1 − TP/charge). Une table en grammes absolus et en
    ## °C ne transférerait à aucun autre torréfacteur — la forme relative est ce
    ## qui laisse une loi mesurée ici servir une machine sur laquelle elle n'a
    ## pas été ajustée (validé sur le corpus Cormorant, nominal 450 g).
    ##
    ## Mesuré sur le corpus RÉCENT seul (depuis nov. 2025) : les cinq roasts de
    ## 300 g du corpus sont tous de l'ancienne méthode et donnaient un TP 12 °C
    ## trop bas — une table bâtie dessus aurait figé l'artefact.
    ##
    ## (ratio de masse, part de creux, n)
    _TP_DIP_ANCHORS: Final[tuple[tuple[float, float, int], ...]] = (
        (0.375, 0.2962,  3),   # 3 points seulement — plateau, pas une pente
        (0.625, 0.3155, 17),   # solide
        (0.875, 0.4386,  7),   # faible — à recharger quand le palier se remplit
        (1.000, 0.5014, 27),   # solide
    )
    ## Sous la première ancre : MAINTIEN PLAT. Le corpus y a trois roasts (100,
    ## 150 et 208 g) qui tombent tous vers la même part — le plateau est ce que
    ## les données disent, pas un renoncement.
    ##
    ## Au-dessus de la dernière : on PROLONGE avec la sensibilité validée plutôt
    ## que de maintenir plat. Deux raisons — au-dessus du nominal il existe une
    ## théorie (plus de masse, creux plus profond) et un point de validation
    ## EXTERNE (Cormorant à 500 g pour 450 nominal, part mesurée 0,544).
    ## ⚠️ Réserve : ce corpus-ci mesure 0,5365 au ratio 1,19 (n=2), soit une pente
    ## plus douce que 0,396. Deux points ne suffisent pas à renverser une loi
    ## validée sur une autre machine — à rouvrir quand le palier se remplit.
    _TP_DIP_MASS_SENSITIVITY: Final[float] = 0.396
    ## Bornes de sécurité : un lot absurde ne doit pas sortir le TP du tambour.
    ## ⚠️ Le minimum doit rester SOUS la plus basse ancre (0,2962), sinon il
    ## écrase le plateau mesuré : à 0,31 toute la plage de ratio ≤ 0,554 sortait
    ## un 0,31 plat et la table n'était jamais honorée en bas de palier.
    _TP_DIP_SHARE_MIN: Final[float] = 0.28
    _TP_DIP_SHARE_MAX: Final[float] = 0.65

    def _nominal_weight_g(self) -> float:
        """Masse nominale de la machine (g), 0.0 si elle n'est pas connue.

        Source unique : le contexte roaster, avec repli sur le cache posé par
        `generate_roast_plan`. Il y avait ici trois façons divergentes d'aller la
        chercher, dont une qui testait la présence du cache SUR LE CONTEXTE alors
        qu'il est posé sur le plan — elle retombait donc toujours sur un 500 g
        codé en dur, y compris pour une machine dont la nominale vaut 400.
        """
        _ctx = getattr(self, "_roaster_ctx", None)
        if _ctx is not None:
            try:
                return float(_ctx.nominal_weight_g)
            except (AttributeError, TypeError, ValueError):
                pass
        return float(getattr(self, "_nominal_weight_g_cache", 0.0) or 0.0)

    def _tp_dip_line(self) -> "tuple[float, float] | None":
        """(base, per_load) of the turning-point dip declared by the roaster, or None."""
        _ctx = getattr(self, "_roaster_ctx", None)
        _base = getattr(_ctx, "tp_dip_share_base", None)
        _per = getattr(_ctx, "tp_dip_share_per_load", None)
        return (float(_base), float(_per)) if _base is not None and _per is not None else None

    def _time_rule(self) -> "tuple[float, float, float, float] | None":
        """(drying base, drying per load, Maillard base, Maillard per drying minute)
        declared by the roaster, or None."""
        _ctx = getattr(self, "_roaster_ctx", None)
        _vals = tuple(getattr(_ctx, key, None) for key in (
            "drying_time_base_min", "drying_time_per_load_min",
            "maillard_time_base_min", "maillard_per_drying"))
        if None in _vals:
            return None
        return tuple(float(v) for v in _vals)  # type: ignore[return-value]

    def _pace_sample(self, dry_min: float, maillard_min: float,
                     weight_g: float) -> "tuple[float, float] | None":
        """(drying, Maillard) of a past roast ÷ the time rule at its own batch
        size: the coffee's pace, comparable across masses. None without a rule
        or on a duration outside the plausibility gates."""
        _rule = self._time_rule()
        _nominal = self._nominal_weight_g()
        if (_rule is None or _nominal <= 0.0 or weight_g <= 0.0
                or not 2.5 <= dry_min <= 8.0 or not 2.0 <= maillard_min <= 7.0):
            return None
        _lo, _hi = self._PACE_BOUNDS
        _dry = dry_min / (_rule[0] + _rule[1] * weight_g / _nominal)
        _mai = maillard_min / (_rule[2] + _rule[3] * dry_min)
        return (_dry, _mai) if _lo <= _dry <= _hi and _lo <= _mai <= _hi else None

    def _adopted_pace(self, history: "dict | None") -> "tuple[float, float]":
        """The coffee's (drying, Maillard) pace, by the usual adoption policy."""
        _n = int((history or {}).get("pace_n", 0) or 0)
        return (self._adopt_learned(1.0, (history or {}).get("dry_pace"), _n)[0],
                self._adopt_learned(1.0, (history or {}).get("maillard_pace"), _n)[0])

    def _learning_agtron(self, data: dict) -> "tuple[float, str | None]":
        """Agtron a past roast is classed at, and its measurement basis.

        Ground colour when measured; otherwise the whole-bean colour moved by the
        roaster's whole→ground offset (roasters.json) — the level is a GROUND
        colour, and most operators only measure the whole bean."""
        _raw, _basis = _selected_roast_color(data)
        if _raw is None:
            return 0.0, None
        _agtron = to_agtron(_raw, data.get("color_system", ""))
        if _basis == "whole":
            _agtron += float(getattr(getattr(self, "_roaster_ctx", None),
                                     "whole_to_ground_agtron_offset", 0.0) or 0.0)
        return _agtron, _basis

    @classmethod
    def _tp_placeholder_c(cls, charge_temperature_c: float,
                          charge_weight_g: float = 0.0,
                          nominal_weight_g: float = 0.0,
                          dip_line: "tuple[float, float] | None" = None) -> float:
        """Où la courbe est TRACÉE au point de retournement (°C). Placeholder :
        `replan_from_milestone(plan, "tp", ...)` le remplace par le vrai TP dès qu'il
        est observé (~1 min après charge), puis re-cale tout ce qui suit.

        Le TP suit la MASSE chargée (r = −0,75), pas la température de charge
        (r = +0,29) : un petit lot retourne beaucoup plus haut qu'un gros à
        température de charge égale.
        """
        _anchors = cls._TP_DIP_ANCHORS
        if dip_line is not None:
            ## Part de creux déclarée par le modèle de torréfacteur (roasters.json),
            ## mesurée sur ses roasts : elle remplace la table intégrée.
            _ratio = (charge_weight_g / nominal_weight_g
                      if charge_weight_g > 0.0 and nominal_weight_g > 0.0 else 1.0)
            _share = _clamp(dip_line[0] + dip_line[1] * _ratio,
                            cls._TP_DIP_SHARE_MIN, cls._TP_DIP_SHARE_MAX)
            return charge_temperature_c * (1.0 - _share)
        if charge_weight_g <= 0.0 or nominal_weight_g <= 0.0:
            ## Lot ou machine inconnus : l'ancre nominale, la mieux échantillonnée.
            ## Ancre la plus proche du nominal — pas une égalité flottante :
            ## une table re-mesurée à 0,999 lèverait StopIteration.
            _share = min(_anchors, key=lambda a: abs(a[0] - 1.0))[1]
        else:
            _ratio = charge_weight_g / nominal_weight_g
            if _ratio <= _anchors[0][0]:
                _share = _anchors[0][1]
            elif _ratio >= _anchors[-1][0]:
                _share = (_anchors[-1][1]
                          + cls._TP_DIP_MASS_SENSITIVITY * (_ratio - _anchors[-1][0]))
            else:
                _share = _anchors[-1][1]
                for (_r0, _s0, _), (_r1, _s1, _) in zip(_anchors, _anchors[1:]):
                    if _r0 <= _ratio <= _r1:
                        _share = _s0 + (_s1 - _s0) * (_ratio - _r0) / (_r1 - _r0)
                        break
        _share = _clamp(_share, cls._TP_DIP_SHARE_MIN, cls._TP_DIP_SHARE_MAX)
        return charge_temperature_c * (1.0 - _share)

    @classmethod
    def _dry_floor_min(cls, charge_weight_g: float, batch_optimal_g: float,
                       thermal_inertia: float = _DRY_FLOOR_ANCHOR_INERTIA) -> float:
        """Shortest drying the machine can physically reach, in minutes.

        ⚠️ Plancher d'ABSURDITÉ, PAS un style. Il borne ce que la machine peut
        faire BRÛLEUR À FOND ; la durée VISÉE appartient à la grille théorique
        (`drying_time`), qui doit tenir seule au démarrage à vide. Un garde-fou
        qui interdit une conduite réelle est un bug — c'est exactement le défaut
        corrigé ici : à 4:30 fixe, il bloquait un roast de référence de Tilau
        séché en 3:37 à 244 g.

        ⚠️ DEUX SITES D'APPEL, DEUX POUVOIRS DIFFÉRENTS — se lire ensemble,
        sinon chacun donne une fausse impression de l'autre :

        - `_envelope_timing` le reçoit BORNÉ à la durée que l'enveloppe vient
          de déduire. Il n'y rallonge donc jamais : il n'y sert qu'à empêcher
          une correction d'eau négative de descendre sous le réalisable, au
          moment même où le Maillard est calé sur le séchage.
        - `_calibrate_and_floor_phase_durations` l'applique ENSUITE, en plancher
          plein, sur la durée finale — enveloppe et apprentissage compris. C'est
          là que le garde-fou d'absurdité vit, et il RALLONGE : une durée sous
          le plancher est remontée et le total s'étend.

        Deux variables, aucune régression sur le corpus :

        1. **La charge relative** `charge / optimal_batch`. L'énergie à fournir
           suit la masse de grain, la puissance disponible non — un petit lot
           sèche donc plus vite. La part fixe (55 %) est le coût de chauffe du
           tambour lui-même, qui ne disparaît pas quand il est presque vide.
        2. **L'inertie de la machine** `dev_thermal_inertia_factor`, en linéaire
           sur l'ancre. Skywalker 0.45 → 4:00 à charge optimale ; une machine
           deux fois plus inerte met deux fois plus longtemps.

        ANCRES TILAU (2026-08-08) sur Skywalker, brûleur à 100 % :
          - 150-200 g : « ça peut très bien sécher en 3:00 »
          - 400 g : « la puissance de la lampe est incapable de sécher en 3:30 »
        Les deux IMPOSENT cette pente : une loi plus plate ne peut pas les
        relier. Donne 175 g → 2:59, 250 g → 3:20, 400 g → 4:00, 450 g → 4:14.

        ⚠️ Le 3:00 est donné à 100 % alors que le Skywalker est bridé à
        `heater_max_pct` = 80 % (au-delà l'élément s'use prématurément). Le
        plancher est donc DÉLIBÉRÉMENT sous ce que le plan prescrira jamais.
        """
        _anchor = (cls._DRY_FLOOR_ANCHOR_MIN
                   * _clamp(thermal_inertia, 0.05, 1.0) / cls._DRY_FLOOR_ANCHOR_INERTIA)
        if batch_optimal_g <= 0.0:
            return _anchor
        _load = _clamp(charge_weight_g / batch_optimal_g, 0.0, 2.0)
        return _anchor * (cls._DRY_FLOOR_FIXED_SHARE
                          + (1.0 - cls._DRY_FLOOR_FIXED_SHARE) * _load)

    ## Le grain ne déplace le pic que de ±6 % (médianes par grain 15,3-17,3 sur
    ## une machine à 16,2) quand la machine le déplace de 30 % (16,2 vs 21,1).
    ## Bande SYMÉTRIQUE : un grain peut légitimement dépasser la médiane machine.
    _BEAN_CEILING_BAND: Final[float] = 0.10
    ## Sur les 6 scénarios golden, la moyenne du RoR planifié entre TP et DRY END
    ## vaut 0,74 à 0,77 de son pic — régularité de forme de la courbe, mesurée.
    _PEAK_TO_MEAN_RATIO: Final[float] = 0.75

    def _resolve_peak_ror_ceiling(self, machine_ceiling_c: float,
                                  peak_ror_learned: "float | None", peak_ror_n: int,
                                  charge_weight_g: float) -> "tuple[float, str]":
        """Peak RoR the planned curve may not exceed (°C/min), and its source.

        The MACHINE sets the level, the bean only modulates it — measured, not
        assumed (see _BEAN_CEILING_BAND). The learned peak is therefore adopted
        with the usual policy but clamped into a ±10 % band around the machine
        value, so a bean that merely happens to have been roasted gently can
        never be mistaken for a physical limit.

        Small batches are learned from like any other; the ±10 % band is the
        only guard needed.
        """
        if peak_ror_learned is None or peak_ror_n < 2:
            return machine_ceiling_c, "machine"
        _adopted, _src = self._adopt_learned(machine_ceiling_c, float(peak_ror_learned),
                                             peak_ror_n)
        _lo = machine_ceiling_c * (1.0 - self._BEAN_CEILING_BAND)
        _hi = machine_ceiling_c * (1.0 + self._BEAN_CEILING_BAND)
        return _clamp(_adopted, _lo, _hi), _src.label

    @classmethod
    def _dry_floor_from_ceiling(cls, tp_time_min: float, bt_dry_end_c: float,
                                bt_tp_c: float, ceiling_c: float) -> float:
        """Shortest drying the ceiling allows, in minutes.

        The machine cannot climb from the turning point to the dry end faster
        than its peak allows, and the planned curve's MEAN over that stretch is
        a stable fraction of its peak (_PEAK_TO_MEAN_RATIO). Inverting that gives
        the floor analytically — no need to build the curve and iterate.

        Validated against the living corpus: at >= 375 g the formula predicts
        5:35 where 60 real Skywalker roasts dry in 5:42 (median).
        """
        _rise = bt_dry_end_c - bt_tp_c
        _mean_ok = cls._PEAK_TO_MEAN_RATIO * ceiling_c
        if _rise <= 0.0 or _mean_ok <= 0.0:
            return 0.0
        return tp_time_min + _rise / _mean_ok

    ## Part maximale du séchage que le Maillard peut occuper. Ancres Tilau :
    ## 4/3/1 → 0,75 et 5/4/1 → 0,80 sont réalistes, 3/3/1 ne l'est pas. Le corpus
    ## (92 roasts SW) mesure 0,69 en médiane, quartile haut 0,77 : 0,80 est donc
    ## le bord haut du réel, un PLAFOND et non une cible — l'enveloppe passe
    ## sous lui d'elle-même dès que le lot est gros.
    _MAILLARD_TO_DRYING_MAX: Final[float] = 0.80

    ## Décalage maximal du DRY END quand la courbe ne peut pas rester descendante
    ## autrement. Borné par le relevé : DRY END médian 149,2 °C en clair, quartile
    ## haut 151, contre 147 de grille — au-delà de 4 °C on quitterait le mesuré.
    _DRY_END_SHIFT_MAX_C: Final[float] = 4.0

    ## La descente doit être franche, pas juste non-croissante : viser l'égalité
    ## laisse les deux pentes au même chiffre une fois arrondies sur le plan.
    _DESCENT_MARGIN: Final[float] = 0.95

    ## ── Pente moyenne du séchage : loi de MONTÉE, pas constante ──────────────
    ## L'enveloppe prêtait à toute fournée la moyenne de ses deux premiers
    ## points, (16+12)/2 = 14 °C/min. La machine ne fait pas ça : mesuré par
    ## bande de masse, 13,5 au-dessus de 380 g mais 10,3 entre 200 et 260 g.
    ## Physiquement, une petite fournée retourne HAUT (TP 119 °C contre 93) donc
    ## elle démarre déjà dans la partie décroissante de la courbe — elle ne voit
    ## jamais le pic post-TP que l'enveloppe lui prête. Ce pic est une géométrie
    ## de GROSSE fournée.
    ##
    ## La grandeur qui la décrit est la MONTÉE à couvrir, que le plan connaît
    ## déjà : plus le trajet est long, plus la moyenne est haute, parce qu'un
    ## long trajet part d'un TP bas où le pic est réellement disponible.
    ## Ajusté sur le corpus récent (n=56, depuis nov. 2025) : R² 0,53, r +0,73.
    ##
    ## ⚠️ La boucle n'est PAS fermée ici, et c'est l'écart qui le prouve : le plan
    ## PRESCRIT la durée de séchage, donc si elle était tenue la pente réalisée
    ## vaudrait 14. Elle vaut 10,3 à 250 g. Le plan n'est pas atteint, et l'écart
    ## croît de façon monotone quand la fournée diminue — un écho ne ferait pas ça.
    ##
    ## Ne porte QUE sur le séchage : c'est ce qui a été mesuré. Mettre toute
    ## l'enveloppe à cette échelle a été essayé et donne 15:31 sur 250 g.
    _DRY_ROR_RISE_INTERCEPT: Final[float] = 6.79
    _DRY_ROR_PER_RISE_C: Final[float] = 0.110
    ## Garde-fou bas : sous ce niveau la pente ne décrit plus un séchage.
    _DRY_ROR_MIN_C: Final[float] = 6.0

    @classmethod
    def _envelope_timing(cls, *, envelope: "tuple[float, float, float, float]",
                         tp_time_min: float, tp_bt_c: float, dry_bt_c: float,
                         fc_bt_c: float, dev_time_min: float,
                         drop_ror_c: float,
                         dry_correction_min: float = 0.0,
                         dry_floor_min: float = 0.0) -> "_EnvelopeTiming":
        """Phase durations DEDUCED from the RoR envelope (lot 4).

        The envelope is the constraint and the durations are its consequence,
        the reverse of the style grid: a curve that must leave the turning
        point at 16 °C/min and reach the dry end at 12 takes exactly as long
        as the climb it has to make. Nothing here is fitted — it is the
        arithmetic of a slope and a temperature rise.

        Maillard is integrated in two segments because the envelope bends
        inside it: the last minute before first crack is the 8 → entry stretch,
        the rest is 12 → 8. The roast reaches first crack at about 8 and falls
        after it: the 5 of the old envelope was the drop, not the entry.
        """
        _post_tp, _de, _pre_fc, _at_fc = envelope
        _dry_rise: float = dry_bt_c - tp_bt_c
        ## Pente moyenne du séchage : loi de montée, plafonnée par la moyenne de
        ## l'enveloppe. Le plafond ne mord pas sur les montées observées (60 °C
        ## donne 13,4 contre 14) — c'est un filet, pour que la loi ne puisse
        ## jamais demander à la machine plus que ce que l'enveloppe promet.
        ## Le plafond gagne sur le plancher : `_clamp` rend `lo` quand lo > hi,
        ## donc un plancher figé à 6 sortirait au-dessus du plafond sur une
        ## machine dont l'enveloppe moyenne descend sous 6 °C/min — le garde-fou
        ## demanderait alors plus que ce que l'enveloppe promet, l'inverse de
        ## son rôle.
        _dry_ror_cap: float = (_post_tp + _de) / 2.0
        _dry_ror: float = _clamp(
            cls._DRY_ROR_RISE_INTERCEPT + cls._DRY_ROR_PER_RISE_C * max(0.0, _dry_rise),
            min(cls._DRY_ROR_MIN_C, _dry_ror_cap), _dry_ror_cap)
        _dry_time: float = (tp_time_min + _dry_rise / _dry_ror
                            if _dry_rise > 0.0 and _dry_ror > 0.0 else tp_time_min)
        ## Corrections eau/ambiante ET plancher machine entrent ICI, pas après :
        ## appliqués en aval, ils déplaçaient le séchage sur lequel on venait
        ## justement de caler le Maillard.
        ## Le plancher ne peut pas dépasser l'attente : c'est un MINIMUM, et un
        ## minimum au-dessus de ce que la machine fait en moyenne est une
        ## contradiction. Il est calibré sur 0,75 × plafond (12 °C/min) quand la
        ## loi de montée en donne 13,9 sur une grosse fournée — il allongeait
        ## alors le séchage de 45 s au lieu de le garder. Borné ICI, il retrouve
        ## son rôle : rattraper une correction d'eau trop courte, jamais rallonger.
        ##
        ## ⚠️ Ce bornage vaut pour CE site seulement. Le garde-fou d'absurdité
        ## n'est pas perdu : `_calibrate_and_floor_phase_durations` réapplique le
        ## MÊME plancher, non borné, sur la durée finale, après l'enveloppe et
        ## après l'apprentissage. Une durée physiquement hors d'atteinte y est
        ## toujours remontée.
        _dry_floor_min = min(dry_floor_min, _dry_time)
        _dry_time = max(tp_time_min, _dry_time + dry_correction_min, _dry_floor_min)
        if _dry_rise > 0.0 and _dry_time > tp_time_min:
            _dry_ror = _dry_rise / (_dry_time - tp_time_min)

        _mai_rise: float = fc_bt_c - dry_bt_c
        _last_min_c: float = (_pre_fc + _at_fc) / 2.0    # °C covered in the last minute
        if _mai_rise <= 0.0:
            _mai_time: float = 0.0
        elif _mai_rise <= _last_min_c:
            _mai_time = _mai_rise / _last_min_c
        else:
            _mai_time = 1.0 + (_mai_rise - _last_min_c) / ((_de + _pre_fc) / 2.0)
        ## LOI MACHINE (Tilau) : le Maillard est TOUJOURS PLUS COURT que le
        ## séchage, pas seulement « pas plus long » — 4/3/1, 5/4/1 ; 3/3/1 est
        ## impossible, le RoR n'a pas le temps de descendre. C'est un RAPPORT,
        ## d'où _MAILLARD_TO_DRYING_MAX, et non une simple comparaison.
        ## C'est le MAILLARD qui cède. Le séchage a une ancre de DURÉE tenue par
        ## la masse (3:00 à 150 g, 4:00 à 400 g, `_dry_floor_min`, tenue en aval
        ## par `_calibrate_and_floor_phase_durations` et non ici) ; le Maillard
        ## n'en a pas — il n'a qu'une enveloppe, et une enveloppe se resserre.
        ## Rallonger le séchage pour couvrir un Maillard trop long donnait 4:50 de
        ## séchage sur 150 g, deux fois le roast réel.
        ## Dernier recours seulement : si le Maillard resserré exigeait une pente
        ## MOYENNE au-dessus du pic post-TP, la machine ne sait pas le faire et
        ## c'est le séchage qui s'allonge, juste assez pour rétablir le rapport.
        ## Une courbe de RoR DESCEND : la pente moyenne du Maillard ne peut pas
        ## dépasser celle du séchage. Quand le plancher machine allonge le
        ## séchage sans lui donner de °C en plus, sa moyenne s'effondre et le
        ## Maillard resserré passe au-dessus — physiquement impossible.
        ## La seule variable libre est alors le DRY END : sécher plus longtemps
        ## à la même pente, c'est arriver plus haut. On le décale du strict
        ## nécessaire pour que les deux lois tiennent ensemble.
        ## Vérification indépendante : à 250 g le calcul demande 148,4 °C, et les
        ## 91 roasts SW marquent le DRY END à 149,2 en médiane sur les torréfactions
        ## claires (IQR 147-151). Physique et corpus tombent sur le même chiffre.
        _dry_shift: float = 0.0
        _cap_raw: float = _dry_time * cls._MAILLARD_TO_DRYING_MAX
        _k: float = cls._DESCENT_MARGIN
        _mai_floor: float = (_mai_rise / (_dry_ror * _k) if _dry_ror > 0.0 else 0.0)
        if _mai_floor > _cap_raw > 0.0 and _dry_time > tp_time_min:
            ## (fc − de − d) / cap = k · (de + d − tp) / t_actif  →  linéaire en d
            _active: float = _dry_time - tp_time_min
            _denom: float = _k * _cap_raw + _active
            if _denom > 0.0:
                _dry_shift = _clamp(
                    (_mai_rise * _active - _k * _dry_rise * _cap_raw) / _denom,
                    0.0, cls._DRY_END_SHIFT_MAX_C)
                _dry_rise += _dry_shift
                _mai_rise -= _dry_shift
                _dry_ror = _dry_rise / _active
                _mai_time = (1.0 + (_mai_rise - _last_min_c) / ((_de + _pre_fc) / 2.0)
                             if _mai_rise > _last_min_c
                             else max(0.0, _mai_rise) / _last_min_c)

        _dry_stretched: bool = False
        _mai_compressed: bool = False
        _mai_cap: float = _dry_time * cls._MAILLARD_TO_DRYING_MAX
        if _mai_time > _mai_cap > 0.0:
            ## Resserrer le Maillard remonte TOUTE l'enveloppe, dernière minute
            ## comprise : la pente à comparer au pic est donc la moyenne obtenue.
            if _mai_rise / _mai_cap <= _post_tp:
                _mai_compressed = True
                _mai_time = _mai_cap
            else:
                _dry_stretched = True
                _dry_time = _mai_time / cls._MAILLARD_TO_DRYING_MAX
                if _dry_rise > 0.0 and _dry_time > tp_time_min:
                    _dry_ror = _dry_rise / (_dry_time - tp_time_min)
        _mai_ror: float = _mai_rise / _mai_time if _mai_time > 0.0 else _de

        ## Le développement garde sa DURÉE (bande de niveau, lot 3) ; c'est son
        ## ΔT qui se déduit, en descendant de l'entrée FC vers le RoR de drop.
        _dev_delta: float = max(0.0, (_at_fc + max(0.0, drop_ror_c)) / 2.0
                                * max(0.0, dev_time_min))
        return _EnvelopeTiming(
            dry_time_min=_dry_time, maillard_time_min=_mai_time,
            dry_ror_c=_dry_ror, maillard_ror_c=_mai_ror,
            fc_entry_ror_c=_at_fc, dev_delta_c=_dev_delta,
            drying_stretched=_dry_stretched,
            maillard_compressed=_mai_compressed,
            dry_bt_shift_c=_dry_shift)

    ## L'allure d'un café se lit à toutes les masses (Tilau, 2026-10-30) : réel
    ## ÷ modèle, séchage et Maillard. Bornes : au-delà, c'est une mesure fausse.
    _PACE_BOUNDS: Final[tuple[float, float]] = (0.75, 1.25)

    ## Sous ce Maillard, la règle de temps ne décrit plus un roast : il ne resterait
    ## même pas le dernier segment de l'enveloppe (la minute qui précède le FC).
    _TIME_RULE_MIN_MAILLARD_MIN: Final[float] = 1.0

    @classmethod
    def _time_rule_timing(cls, *, rule: "tuple[float, float, float, float]",
                          envelope: "tuple[float, float, float, float]",
                          load: float, tp_time_min: float, tp_bt_c: float,
                          dry_bt_c: float, fc_bt_c: float, dev_time_min: float,
                          drop_ror_c: float, dry_correction_min: float = 0.0,
                          dry_floor_min: float = 0.0,
                          pace: "tuple[float, float]" = (1.0, 1.0)) -> "_EnvelopeTiming | None":
        """Phase durations from the roaster model's TIME RULE
        (RoastPlan-Timing-Review-2026-10-29, Tilau).

        Time drives the roast: drying is held by the load (base + per_load ×
        charge / optimal batch); Maillard carries the drying's momentum (base +
        per_drying × drying — same time constant, same environment, fixed
        temperature bounds; the development does not enter it, skill
        physique-torrefaction §7); development is the target level's band, so
        a darker level spends its extra time there. `pace` is this coffee's own
        (drying, Maillard) pace against the model, learned at every batch size. The
        rates of rise are the consequence — temperature to cover over the
        duration — and the envelope only gives the first-crack entry and the
        development descent. None when the rule leaves less than a Maillard:
        the envelope then decides, as before.
        """
        _base, _per_load, _mai_base, _mai_per_dry = rule
        _dry_time: float = max(tp_time_min + 0.5,
                               (_base + _per_load * max(0.0, load)) * pace[0]
                               + dry_correction_min,
                               dry_floor_min)
        _mai_time: float = (_mai_base + _mai_per_dry * _dry_time) * pace[1]
        if _mai_time < cls._TIME_RULE_MIN_MAILLARD_MIN:
            return None
        _mai_time = min(_mai_time, _dry_time * cls._MAILLARD_TO_DRYING_MAX)
        _dry_ror: float = max(0.0, dry_bt_c - tp_bt_c) / (_dry_time - tp_time_min)
        _mai_ror: float = max(0.0, fc_bt_c - dry_bt_c) / _mai_time
        _at_fc: float = envelope[3]
        _dev_delta: float = max(0.0, (_at_fc + max(0.0, drop_ror_c)) / 2.0
                                * max(0.0, dev_time_min))
        return _EnvelopeTiming(
            dry_time_min=_dry_time, maillard_time_min=_mai_time,
            dry_ror_c=_dry_ror, maillard_ror_c=_mai_ror,
            fc_entry_ror_c=_at_fc, dev_delta_c=_dev_delta)

    def _calibrate_and_floor_phase_durations(
            self, *, dry_time_min: float, total_time_min: float, dev_time_min: float,
            drying_time_band: "tuple[float, float]", maillard_time_band: "tuple[float, float]",
            t_dry_raw: "float | None", t_fc_raw: "float | None", t_n: int,
            coherent_source: "_PlanSource | None" = None,
            charge_weight_g: float = 0.0, batch_optimal_g: float = 0.0,
            thermal_inertia: float = _DRY_FLOOR_ANCHOR_INERTIA,
    ) -> "_PhaseDurationCalibration":
        """Cross-roast timing calibration, then the physical duration floors
        (banc 2026-08-05).

        ORDER IS THE POINT: the floors run AFTER the learned calibration —
        see the comment on the floors block below for why an inversion would
        let an unreachable value through. Pure: takes the water-activity-
        adjusted dry_time_min and the raw learned samples, returns the final
        durations plus what the calibration produced (source label, the two
        heater nudges, and the operator notes — the caller appends those to
        history["actions"], exactly like _verify_maillard_ror's note).
        """
        # ── Cross-roast timing calibration (per bean × machine) ─────────────
        # Realized phase timings from the coherent historical reference roast.
        # Descriptive part: the planned durations follow the machine's real
        # behaviour, clamped to the grid style window ±0.5 min so the plan
        # stays within professional canons (adoption policy identical to the
        # learned FC: n>=3 medoid profile, n==2 blend 50/50 with the adjusted grid).
        # Prescriptive part: when the RAW learned duration sits outside the
        # strict style window, nudge the phase heater (bounded ±5%, 3%/min,
        # n>=3 only) to close the physical gap — and tell the user why.
        maillard_time_min: float = max(2.0, total_time_min - dry_time_min - dev_time_min)
        timing_source: "_PlanSource" = _SOURCE_GRID
        _cal_heater_dry: float = 0.0
        _cal_heater_mai: float = 0.0
        _notes: list[str] = []
        if (t_dry_raw is not None and t_fc_raw is not None and t_n >= 2
                and 2.5 <= t_dry_raw <= 8.0
                and 2.0 <= (t_fc_raw - t_dry_raw) <= 7.0):
            _mai_raw = t_fc_raw - t_dry_raw
            _WINDOW_MARGIN = 0.5   # legacy independent-history personalization
            _dry_cal = (t_dry_raw if coherent_source else
                        _clamp(t_dry_raw, drying_time_band[0] - _WINDOW_MARGIN,
                               drying_time_band[1] + _WINDOW_MARGIN))
            _mai_cal = (_mai_raw if coherent_source else
                        _clamp(_mai_raw, maillard_time_band[0] - _WINDOW_MARGIN,
                               maillard_time_band[1] + _WINDOW_MARGIN))
            # Shared progressive-adoption policy (same as the learned FC).
            dry_time_min, timing_source = self._adopt_learned(dry_time_min, _dry_cal, t_n)
            maillard_time_min, _        = self._adopt_learned(maillard_time_min, _mai_cal, t_n)
            if coherent_source:
                timing_source = coherent_source
            _logd.info(
                f"RoastPlan: phase timing from history dry={dry_time_min:.2f}min "
                f"maillard={maillard_time_min:.2f}min [{timing_source}]")
            if t_n >= 3 and not coherent_source:
                _HEATER_PER_MIN = 3.0   # % per minute outside the style window
                _HEATER_CAP     = 5.0   # % absolute cap
                _dry_gap = t_dry_raw - _clamp(t_dry_raw, drying_time_band[0], drying_time_band[1])
                if abs(_dry_gap) > 0.3:
                    _cal_heater_dry = _clamp(_dry_gap * _HEATER_PER_MIN, -_HEATER_CAP, _HEATER_CAP)
                    _notes.append(_tr(QT_TRANSLATE_NOOP(
                        "tilauscope_roast_plan",
                        "Calibration: this bean's drying runs {0} min on this machine (plan window {1}-{2}) — dry heater adjusted {3}%")).format(
                        f"{t_dry_raw:.1f}", f"{drying_time_band[0]:.2g}",
                        f"{drying_time_band[1]:.2g}", f"{_cal_heater_dry:+.0f}"))
                _mai_gap = _mai_raw - _clamp(_mai_raw, maillard_time_band[0], maillard_time_band[1])
                if abs(_mai_gap) > 0.3:
                    _cal_heater_mai = _clamp(_mai_gap * _HEATER_PER_MIN, -_HEATER_CAP, _HEATER_CAP)
                    _notes.append(_tr(QT_TRANSLATE_NOOP(
                        "tilauscope_roast_plan",
                        "Calibration: this bean's Maillard runs {0} min on this machine (plan window {1}-{2}) — Maillard heater adjusted {3}%")).format(
                        f"{_mai_raw:.1f}", f"{maillard_time_band[0]:.2g}",
                        f"{maillard_time_band[1]:.2g}", f"{_cal_heater_mai:+.0f}"))

        # ── Contrôles techniques de plausibilité des durées ──────────────────
        # Ils viennent de la MACHINE, pas de la grille de style, donc ils passent
        # APRÈS la calibration apprise : sa fenêtre d'adoption laisse entrer un
        # séchage de 2,5 min, physiquement hors d'atteinte sur un tambour de cette
        # taille (c'est le domaine des torréfacteurs d'échantillon).
        # Chaque phase est bornée SÉPARÉMENT, jamais l'une aux dépens de l'autre :
        # le total est la somme des trois (calculé plus bas), donc c'est LUI qui
        # s'allonge quand un garde-fou mord. Recalculer le Maillard par
        # soustraction ici écraserait la durée apprise de l'historique.
        # ⚠️ C'EST ICI que le plancher de séchage rallonge — `_envelope_timing`
        # reçoit le même chiffre mais borné à la durée déduite, donc il n'y peut
        # que retenir, jamais étendre. Ce bloc-ci est le garde-fou d'absurdité.
        # ⚠️ Le plancher de séchage DÉPEND DU POIDS depuis le 2026-08-08 : voir
        # _dry_floor_min. Il valait 4,5 min en dur, ce qui le rendait faux aux
        # deux bouts — trop contraignant sur un petit lot (il écrasait jusqu'à la
        # durée APPRISE de l'historique sur les niveaux clairs, dont la fenêtre
        # d'adoption plafonne elle aussi à 4,5), et trop permissif nulle part
        # puisque la durée des phases ne lisait pas le poids du tout.
        _DRY_MIN_MIN: float = self._dry_floor_min(charge_weight_g, batch_optimal_g,
                                                  thermal_inertia)
        _MAI_MIN_MIN: float = 2.0    # data-quality guard, not a roasting law
        if dry_time_min < _DRY_MIN_MIN:
            _logd.warning(
                f"RoastPlan: planned drying {dry_time_min:.2f}min is below the "
                f"machine floor {_DRY_MIN_MIN:.2f}min — raised; the total extends")
            dry_time_min = _DRY_MIN_MIN
        if maillard_time_min < _MAI_MIN_MIN:
            _logd.warning(
                f"RoastPlan: planned Maillard {maillard_time_min:.2f}min is below "
                f"the data plausibility limit {_MAI_MIN_MIN:.2f}min — raised")
            maillard_time_min = _MAI_MIN_MIN

        return _PhaseDurationCalibration(
            dry_time_min=dry_time_min, maillard_time_min=maillard_time_min,
            timing_source=timing_source, cal_heater_dry_pct=_cal_heater_dry,
            cal_heater_mai_pct=_cal_heater_mai, notes=_notes)

    def _resolve_drop_and_dev_ror(
            self, *, drop_bt_temperature: float, drop_min: float, drop_max: float,
            drop_learned_c: "float | None", drop_samples: int,
            drop_ror_learned_c: "float | None", drop_ror_samples: int,
            fc_bt: float, dev_time_min: float,
            dev_ror_expected: float, agtron_ratio: float, charge_weight: float,
            density: float, moisture_pct: float, nominal_weight_g: float,
            heat_retention: float, tech: "_TechnologyProfile",
            coherent_source: "_PlanSource | None" = None,
            env_dev_delta_c: "float | None" = None,
            env_fc_entry_ror_c: "float | None" = None,
    ) -> "_DropAndDevRor":
        """Learned-drop adoption from measured colours, the FC→DROP coherence
        rebuild, and the development/drop RoR derivation (banc 2026-08-05).

        Pure: takes the grid+inertia drop estimate and the style band, returns
        the final drop BT and its source, the development RoR, the RoR at
        drop, and the operator notes for the caller to append to
        history["actions"] — exactly like _verify_maillard_ror's note.
        """
        # ── Learned drop from measured colours (design validé 2026-07-04) ───
        # When the bean's history carries measured colours, the coherent
        # reference roast's drop BT, corrected to the current target colour,
        # REPLACES the grid+inertia
        # estimate (same progressive-adoption policy as the learned FC).
        # Clamped to the style band ±3 °C: a biased history (moved probe,
        # atypical lot) can never pull the plan out of the target style.
        drop_source: "_PlanSource" = _SOURCE_GRID
        _notes: "list[str]" = []
        _is_fahrenheit = self.mode == "F"
        _ror_scale = 1.8 if _is_fahrenheit else 1.0
        def _note_temp(value_c: float) -> str:
            return f"{(fromCtoFstrict(value_c) if _is_fahrenheit else value_c):.1f}"
        ## Lot 4 — sous enveloppe, la température de drop se DÉDUIT : on entre
        ## le FC à la pente prescrite, elle continue de descendre vers le RoR de
        ## drop, et le ΔT qui en résulte donne la cible. La bande de style ne la
        ## fixe plus (aucune pente drop/Agtron universelle n'est validée) ; les
        ## couleurs MESURÉES de l'historique, elles, la corrigent toujours.
        if env_dev_delta_c is not None:
            _env_drop = round(fc_bt + env_dev_delta_c, 1)
            if abs(_env_drop - drop_bt_temperature) > 0.05:
                _logd.info(
                    f"RoastPlan: drop from envelope {_env_drop:.1f}°C "
                    f"(grid {drop_bt_temperature:.1f}°C) — FC {fc_bt:.1f}°C plus "
                    f"{env_dev_delta_c:.1f}°C over {dev_time_min:.2f} min")
            drop_bt_temperature = _env_drop
        _colour_note: "str | None" = None
        _colour_drop_c: "float | None" = None
        _drop_raw = drop_learned_c
        _drop_n   = int(drop_samples or 0)
        if _drop_raw is not None and (drop_min - 8.0) <= float(_drop_raw) <= (drop_max + 8.0):
            _drop_cal  = _clamp(float(_drop_raw), drop_min - 3.0, drop_max + 3.0)
            _drop_grid = drop_bt_temperature
            drop_bt_temperature, drop_source = self._adopt_learned(
                drop_bt_temperature, _drop_cal, _drop_n)
            if not drop_source.is_grid and coherent_source:
                drop_source = coherent_source
            if not drop_source.is_grid:
                # Held back, not appended: the FC→DROP coherence rebuild below
                # can still overrule this target. Emitting here left the
                # operator reading "the colour history moved the drop to X"
                # under a printed target several degrees the other way — the
                # sentence that carries the reasoning contradicting the figure
                # it is supposed to explain.
                _colour_note = _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Colour feedback ({0} measured roast(s)): drop target adjusted {1}° vs grid ({2}°)")).format(
                    _drop_n, f"{(drop_bt_temperature - _drop_grid) * _ror_scale:+.1f}", _note_temp(_drop_grid))
                _colour_drop_c = drop_bt_temperature
                _logd.info(
                    f"RoastPlan: drop from colour history {drop_bt_temperature:.1f}°C "
                    f"[{drop_source}] (grid {_drop_grid:.1f}°C, n={_drop_n})")

        # ── Cohérence FC → DROP (fix 2026-08-04) ─────────────────────────────
        # L'ancre FC peut être APPRISE (BT mesuré brut) pendant que la bande de
        # drop vient de la grille corrigée de la déviation sonde : les deux
        # référentiels peuvent se croiser et produire drop_bt < fc_bt, une
        # géométrie physiquement impossible qui écrasait dev_ror sur son plancher
        # et sortait un RoR au drop de 0,2 °C/min. Dès que le drop passe sous la
        # pente de développement minimale, c'est la pente qui fait autorité :
        # on reconstruit le drop depuis l'ancre FC.
        _dev_ror_floor = dev_ror_expected * 0.8       # pente dev minimale théorique
        _drop_coherent = fc_bt + _dev_ror_floor * dev_time_min
        if drop_bt_temperature < _drop_coherent:
            _logd.warning(
                f"RoastPlan: drop {drop_bt_temperature:.1f}°C incohérent avec FC "
                f"{fc_bt:.1f}°C sur {dev_time_min:.2f} min — reconstruit à "
                f"{_drop_coherent:.1f}°C (pente dev min {_dev_ror_floor:.1f}°C/min)")
            # The reconstruction may never leave the style band (fix 2026-08-05):
            # unbounded, it pushed a Medium Light plan to 203.2 °C when the band
            # tops out at 200.5. If the ceiling binds, the learned first crack sits
            # too high for the target level — say so rather than drift the colour.
            if _drop_coherent > drop_max:
                _logd.warning(
                    f"RoastPlan: drop coherence {_drop_coherent:.1f}°C above the "
                    f"style ceiling {drop_max:.1f}°C — capped; learned FC "
                    f"{fc_bt:.1f}°C is high for this roast level")
                _drop_coherent = drop_max
            drop_bt_temperature = round(_drop_coherent, 1)
            drop_source = _PlanSource(_SRC_COHERENCE, 0, "coherence")
            # The colour target did not survive: say what actually decided — the
            # learned first crack sits high for this roast level, so the drop
            # follows it, not the colour target.
            if _colour_note is not None and _colour_drop_c is not None:
                _colour_note = _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "The measured colours of your last {0} roast(s) put the drop at {1}°, but the learned first crack ({2}°) is high for this roast level: reaching it over the planned development lifts the target to {3}°.")).format(
                    _drop_n, _note_temp(_colour_drop_c), _note_temp(fc_bt),
                    _note_temp(drop_bt_temperature))

        if _colour_note is not None:
            _notes.append(_colour_note)

        # GEOMETRY-DERIVED development average RoR: the real slope between the FC
        # and drop anchors over the development duration. Single value used both
        # for display and to place the pre-drop waypoint, so the dev segment is
        # self-consistent (no kink, no displayed/actual mismatch). °C/min.
        dev_ror:float = (drop_bt_temperature - fc_bt) / dev_time_min if dev_time_min > 0 else dev_ror_expected
        # Floor at the theoretical minimum development slope.
        dev_ror = max(_dev_ror_floor, dev_ror)
        ## Le développement DESCEND. Une moyenne au-dessus de la pente d'entrée
        ## FC décrit une courbe qui remonte après le crack — c'est l'incohérence
        ## que le lot 4 refuse de laisser passer silencieusement.
        if env_fc_entry_ror_c is not None and dev_ror > env_fc_entry_ror_c + 0.1:
            _logd.warning(
                f"RoastPlan: development average {dev_ror:.1f}°C/min exceeds the "
                f"first-crack entry slope {env_fc_entry_ror_c:.1f} — the curve would "
                f"accelerate after the crack (drop {drop_bt_temperature:.1f}°C, "
                f"FC {fc_bt:.1f}°C over {dev_time_min:.2f} min)")
            _notes.append(_tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "The planned drop temperature asks development to speed up after first crack ({0} against {1}°/min entering the crack).")).format(
                f"{dev_ror * _ror_scale:.1f}", f"{env_fc_entry_ror_c * _ror_scale:.1f}"))

        drop_ror = self._compute_ror_at_drop(
            agtron_ratio    = agtron_ratio,
            dev_time_min           = dev_time_min,
            ror_dev_avg     = dev_ror,
            fc_bt         = fc_bt,
            drop_bt_temperature       = drop_bt_temperature,
            charge_weight   = charge_weight,
            density         = density,
            moisture_pct    = moisture_pct,
            nominal_weight_g= nominal_weight_g,        # Point 2+4: roaster-aware nominal
            heat_retention   = heat_retention,          # Point 4: thermal index
            tech            = tech,
        )
        # ── RoR au drop APPRIS de l'historique du grain (item A, Bench-Integration)
        # Cohorte couleur-assortie, profil cohérent, politique _adopt_learned habituelle
        # (n>=3 tel quel, n=2 blend, sinon table bonnes-pratiques ci-dessus).
        # Plausibilité [1,0 ; 9,0] °C/min ; le plafond de décélération
        # dev_ror − 0.3 PRIME sur l'appris (garantie « courbe encore
        # décélérante » — un appris au-dessus se fait clipper, c'est voulu).
        _dror_lrn = drop_ror_learned_c
        _dror_n = int(drop_ror_samples or 0)
        if _dror_lrn is not None and not (1.0 <= float(_dror_lrn) <= 9.0):
            _logd.debug(f"RoastPlan: drop RoR learned {_dror_lrn} out of plausibility [1,9] — ignored")
            _dror_lrn = None
        drop_ror, drop_ror_source = self._adopt_learned(
            drop_ror, float(_dror_lrn) if _dror_lrn is not None else None, _dror_n)
        drop_ror = round(min(drop_ror, dev_ror - 0.3), 2)
        if not drop_ror_source.is_grid:
            if coherent_source:
                drop_ror_source = coherent_source
            _logd.info(f"RoastPlan: drop RoR from history {drop_ror:.2f}°C/min "
                       f"[{drop_ror_source}] (n={_dror_n})")

        return _DropAndDevRor(
            drop_bt_temperature=drop_bt_temperature, drop_source=drop_source,
            dev_ror=dev_ror, drop_ror=drop_ror, drop_ror_source=drop_ror_source,
            notes=_notes)

    def _resolve_burner_setpoints(
            self, *, moisture: "_GreenPairValue", structure: "_GreenPairValue",
            moisture_fc_heater_pct: float,
            is_light_roast: bool, tech: "_TechnologyProfile", agtron_mean: float,
            process_type_lower: str, process_type: str,
            bean_varieties: str, bean_country: str,
            ambient_temp_c: "float | None",
            roast_constraints: RoasterBasicPlanPerPhase,
            cal_heater_dry_pct: float, cal_heater_mai_pct: float,
            soak_dheater_pct: int, heater_max_pct: float,
            heater_samples: int, heater_dry_learned: "float | None",
            heater_mai_learned: "float | None", heater_dev_learned: "float | None",
            heater_fc_learned: "float | None", heater_fc_samples: int,
            coherent_source: "_PlanSource | None" = None,
            cohort_dry_learned: "float | None" = None, cohort_samples: int = 0,
            pressure_k: float = 1.0,
            dev_heater_max_pct: float = 100.0,
            heater_resolution_pct: float = 1.0) -> "_BurnerSetpoints":
        """Grid base by process/humidity, learned heater profile adoption, the
        Maillard energy floor, and the learned pre-FC setpoint (banc
        2026-08-05).

        Pure: no history, no ctx object. Returns the final dry/Maillard/dev/
        pre-FC setpoints, their sources, the floor profile and the machine
        ceiling (both still needed by the caller further down), the
        pre-floor development setpoint (for the caller's later Dev Ramp
        coherence recalculation), and the operator notes for the caller to
        append to history["actions"] — exactly like _resolve_drop_and_dev_ror.
        """
        # Dynamic Machine Controls (Heater) => % compensation.
        # Same coefficient as the drying-energy term in _green_moisture_effect, on
        # purpose: heater_dry_base drives the published RoR peak while this drives
        # the published setpoint; different water laws would print a peak the
        # plan's own burner value cannot produce.
        heater_compensation: float = (
            self._MOISTURE_DRY_HEATER_PCT_PER_POINT * moisture.value if moisture.known else 0.0)

        # Structure on the initial power: a dense bean takes the energy to the
        # core without marking, a soft one scorches at the same setting. Drying
        # and Maillard only — development is held by its own floor.
        structure_compensation: float = (
            _HEATER_DRY_PCT_PER_STRUCTURE_INDEX * structure.value if structure.known else 0.0)

        if is_light_roast and tech.light_heater_base_by_process is not None:
            # La correction technologie est déjà portée par heater_cmfc plus
            # haut : ce bloc reste petit pour ne pas la compter deux fois.
            HDB_WASHED, HDB_NATURAL, HDB_DECAF = tech.light_heater_base_by_process
        elif agtron_mean > 70.0:
            HDB_WASHED = 0.0
            HDB_NATURAL = -5.0
            HDB_DECAF = -5.0
        else:
            HDB_WASHED = -5.0
            HDB_NATURAL = -10.0
            HDB_DECAF = -15.0

        # The charge's classification (_process_key): one reading of the process for the whole plan.
        heater_dry_process = {"washed": HDB_WASHED, "natural": HDB_NATURAL,
                              "decaf": HDB_DECAF}[_process_key(process_type_lower)]

        # Use roast_constraints to cap power usage based on category
        HEATER_C, HEATER_M, HEATER_FC = roast_constraints.heater_cmfc[0], roast_constraints.heater_cmfc[1], roast_constraints.heater_cmfc[2]

        # Grid base (fallback) — process/humidity/timing-calibration corrections.
        _grid_dry:float = (HEATER_C * 100.0) + heater_dry_process + heater_compensation + structure_compensation + cal_heater_dry_pct
        _grid_mai:float = (HEATER_M * 100.0) + heater_dry_process + heater_compensation + structure_compensation + cal_heater_mai_pct
        _grid_dev:float = (HEATER_FC * 100.0) + heater_dry_process + heater_compensation
        # Pression du lieu : la grille est un réglage du niveau de la mer (spec §8bis).
        if pressure_k != 1.0:
            _k_burner = pressure_k ** _K_BURNER_EXPONENT
            _grid_dry, _grid_mai, _grid_dev = (_grid_dry * _k_burner, _grid_mai * _k_burner,
                                               _grid_dev * _k_burner)

        # ── Learned heater profile (design validé 2026-07-04, #5) ────────────
        # Burner % actually held by the coherent colour-matched reference roast
        # REPLACES the grid base (same progressive-adoption policy as FC/drop).
        # The learned value already embodies the operator's process/humidity/
        # altitude compensation on THIS machine — re-adding the grid corrections
        # would double-count, so at n≥3 the corrections are dropped (n=2 keeps
        # half via the blend). Heat-soak stays on top (batch-specific, absent
        # from the mostly-batch-1 history).
        heater_source: "_PlanSource" = _SOURCE_GRID
        _h_n = int(heater_samples or 0)
        _hl_dry = heater_dry_learned
        _hl_mai = heater_mai_learned
        _hl_dev = heater_dev_learned
        _notes: "list[str]" = []
        _heater_learned_n: int = 0
        if None not in (_hl_dry, _hl_mai, _hl_dev) and _h_n >= 2:
            heater_dry, heater_source = self._adopt_learned(_grid_dry, float(_hl_dry), _h_n)
            heater_maillard, _        = self._adopt_learned(_grid_mai, float(_hl_mai), _h_n)
            heater_dev, _             = self._adopt_learned(_grid_dev, float(_hl_dev), _h_n)
            if not heater_source.is_grid:
                if coherent_source:
                    heater_source = coherent_source
                ## Note émise APRÈS les clamps : elle annonce ce que le plan
                ## tient, pas ce que l'historique proposait.
                _heater_learned_n = _h_n
        else:
            heater_dry, heater_maillard, heater_dev = _grid_dry, _grid_mai, _grid_dev

        ## Lot 5 — le brûleur de CHARGE vient de la cohorte (même process, masse
        ## ± 50 g, toutes origines), pas de la famille : le grain ne dit pas
        ## comment la machine chauffe. Il passe APRÈS le profil de famille et le
        ## remplace sur cette seule phase ; le Maillard et le développement
        ## restent au grain, leur valeur suit la couleur visée.
        _cohort_n: int = int(cohort_samples or 0)
        _cohort_applied_n: int = 0
        if cohort_dry_learned is not None and _cohort_n >= 2:
            _dry_before = heater_dry
            heater_dry, _cohort_src = self._adopt_learned(
                _grid_dry, float(cohort_dry_learned), _cohort_n)
            if not _cohort_src.is_grid:
                ## Note émise APRÈS les clamps, comme celle du profil de famille :
                ## elle annonce ce que le plan TIENT, pas ce que la cohorte
                ## proposait — la correction inter-lot passe encore après.
                _cohort_applied_n = _cohort_n
                _logd.info(
                    f"RoastPlan: charge burner from cohort {heater_dry:.0f}% "
                    f"(was {_dry_before:.0f}%, n={_cohort_n})")

        # Heater ceiling: hardware limit, not a style choice — some elements
        # (e.g. the Skywalker V2's FIR/NIR emitter) degrade above a
        # machine-specific power fraction, so the upper clamp bound is read
        # from the roaster context instead of a fixed 100.0.
        _heater_max_pct: float = heater_max_pct

        # Heat-soak (batch-specific) applied on top of either base, then clamped
        # between the technology's support floor and the machine ceiling. Sous le
        # plancher la machine tient la température sans nourrir la réaction : un
        # réglage prescrit là est un RoR qui s'écroule, appris ou non.
        _floor_pct: float = min(tech.burner_floor_pct, _heater_max_pct)
        heater_dry      = _clamp(heater_dry + soak_dheater_pct, _floor_pct, _heater_max_pct)
        heater_maillard = _clamp(heater_maillard, _floor_pct, _heater_max_pct)
        heater_dev      = _clamp(heater_dev, _floor_pct, _heater_max_pct)
        # On the steps the roaster takes: what the plan announces is what it holds.
        heater_dry, heater_maillard, heater_dev = (
            round_burner(pct, heater_resolution_pct, _heater_max_pct)
            for pct in (heater_dry, heater_maillard, heater_dev))

        if _cohort_applied_n:
            _notes.append(_tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "Charge burner from {0} roast(s) of the same process at this batch size, whatever the coffee: {1}% through drying.")).format(
                _cohort_applied_n, f"{heater_dry:.0f}"))
        if _heater_learned_n:
            _notes.append(_tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "Heater profile learned from {0} matched roast(s): {1}/{2}/{3}% (dry/Maillard/dev)")).format(
                _heater_learned_n, f"{heater_dry:.0f}", f"{heater_maillard:.0f}",
                f"{heater_dev:.0f}"))
            _logd.info(f"RoastPlan: heater from history {heater_dry:.0f}/{heater_maillard:.0f}/"
                       f"{heater_dev:.0f}% [{heater_source}] (n={_heater_learned_n})")

        # bean_energy remains import-compatible but is experimental
        # and non-constraining. No bean label or ambient value raises heater.
        _floor = FloorProfile(level_pct=0.0, release_fraction=0.0)
        _h_mai_free, _h_dev_free = heater_maillard, heater_dev

        heater_tp:float          = round_burner(
            max(_floor_pct, heater_dry - (5.0 if not is_light_roast else 8.0)),
            heater_resolution_pct, _heater_max_pct)

        # ── Feu au FC appris — palier pre-FC de la rampe (item C, décision ──────
        # Tilau : FC appris de l'historique, backup = calcul actuel du plan,
        # c'est-à-dire la colonne dev comme avant). Cohorte couleur-assortie,
        # politique _adopt_learned habituelle, plausibilité [0,100].
        _hl_fc = heater_fc_learned
        _h_fc_n = int(heater_fc_samples or 0)
        if _hl_fc is not None and not (0.0 <= float(_hl_fc) <= 100.0):
            _hl_fc = None
        heater_pre_fc, heater_fc_source = self._adopt_learned(
            float(heater_dev), float(_hl_fc) if _hl_fc is not None else None, _h_fc_n)
        # Momentum through the crack, for a wet bean only. The seed still holds
        # ~4-5 % water at first crack and that steam under pressure is what
        # cracks it; a moist lot loses momentum right there. Arnephy is explicit
        # that energy can be pushed through the crack because steam's specific
        # heat is still high enough to absorb it.
        # Applied BEFORE the machine ceiling on purpose: on this roaster the
        # pre-FC setpoint is often already near heater_max_pct, and the hardware
        # limit must win over the correction, never the other way round.
        if moisture_fc_heater_pct:
            heater_pre_fc += moisture_fc_heater_pct
        _dev_ceiling = min(_heater_max_pct, dev_heater_max_pct)
        heater_pre_fc = round_burner(_clamp(heater_pre_fc, _floor_pct, _dev_ceiling),
                                     heater_resolution_pct, _dev_ceiling)
        heater_dev = round_burner(min(heater_dev, dev_heater_max_pct), heater_resolution_pct, _dev_ceiling)
        if not heater_fc_source.is_grid:
            if coherent_source:
                heater_fc_source = coherent_source
            _logd.info(f"RoastPlan: pre-FC heater from history {heater_pre_fc:.0f}% "
                       f"[{heater_fc_source}] (n={_h_fc_n})")

        return _BurnerSetpoints(
            heater_dry=heater_dry, heater_maillard=heater_maillard, heater_dev=heater_dev,
            heater_pre_fc=heater_pre_fc, heater_tp=heater_tp,
            heater_source=heater_source, heater_fc_source=heater_fc_source,
            floor=_floor, heater_max_pct=_heater_max_pct, dev_free_pct=_h_dev_free,
            notes=_notes)

    def _resolve_heater_ramp(
            self, *, dry_bt_temperature: float, fc_bt: float,
            maillard_time_min: float, dev_inertia: float,
            tp_bt_c: float, dry_ror_average: float, to_native,
            heater_dry: float, heater_maillard: float, heater_dev: float,
            heater_pre_fc: float, dev_free_pct: float,
            floor: "FloorProfile | None", heater_max_pct: float,
            burner_floor_pct: float,
            heater_resolution_pct: float, has_heater_control: bool,
            heater_de_learned: "float | None", heater_de_samples: int,
            pre_de_descent_samples: int,
            pre_de_lead_learned: "float | None",
            pre_de_step_learned: "float | None",
    ) -> "_HeaterRamp":
        """Anticipated heater ramp geometry (BT-anchored pre-FC anchor, Dev
        Ramp coherence), the learned pre-dry-end anti-flick gesture, and the
        built heater ramp itself (banc 2026-08-05).

        Pure: no history, no ctx object. heater_resolution_pct and
        has_heater_control are read out of ctx at the call site — exactly
        like heater_max_pct in _resolve_burner_setpoints; the learned
        pre-dry-end values are read out of history at the call site. Returns
        the raised pre-FC/dev setpoints, the formatted heater summary, the
        built ramp, the pre-FC BT anchor (still needed by the caller's
        airflow ramp further down), the learned pre-dry-end gesture, and the
        operator notes for the caller to append to history["actions"] —
        exactly like _resolve_burner_setpoints.
        """
        _heater_res: float = heater_resolution_pct
        _has_heater: bool  = has_heater_control
        _floor = floor
        _heater_max_pct: float = heater_max_pct
        _burner_floor: float = min(burner_floor_pct, _heater_max_pct)
        _h_dev_free: float = dev_free_pct

        # ── Anticipated heater ramp (Maillard → Development) ─────────────────
        # The heat reduction that shapes development must land BEFORE first
        # crack, earlier on high-inertia machines. Steps are anchored on BT
        # thresholds (not the clock) so they track the actual roast: one
        # mid-Maillard decrement, then the dev setting applied fc_anticipation
        # seconds ahead of the planned FC. The FC event itself only keeps a
        # guarded fallback (see TilauscopeAlarmFactory).
        fc_anticipation_sec: float = _clamp(20.0 + 70.0 * dev_inertia, 15.0, 90.0)
        # Thresholds computed in °C (fc_bt and dry_bt_temperature are both
        # internal °C now that the plan is °C-internal end to end).
        _dry_c: float = dry_bt_temperature
        _ror_maillard_c: float = ((fc_bt - _dry_c) / maillard_time_min
                                  if maillard_time_min > 0 else 8.0)
        _bt_lead_c: float = max(0.0, _ror_maillard_c) * fc_anticipation_sec / 60.0
        # pre-FC anchor (~1 min avant FC) — défini HORS du bloc heater car l'Air
        # Ramp l'utilise aussi ; sinon NameError quand un torréfacteur a l'airflow
        # mais pas le contrôle burner (_has_heater False).
        _pre_fc_c: float = max(_dry_c + 1.0, fc_bt - _bt_lead_c)

        # Pre-FC remains a learned/grid setpoint; it is not raised
        # by a bean-derived physical floor.
        # A non-neutral explicit FloorProfile is still honoured for compatibility
        # with experimental callers; plan generation always supplies neutral.
        if _floor is not None:
            heater_pre_fc = _clamp(max(heater_pre_fc, _floor.at(1.0)),
                                   _burner_floor, _heater_max_pct)
        # Le palier pre-FC ne peut jamais dépasser le palier mi-Maillard : le feu
        # ne remonte pas en Maillard (doctrine Tilau — un geste cumulé descend ou
        # tient, jamais l'inverse avant le FC). Sans ce plafond, un feu pre-FC
        # appris (heater_fc_learned, cohorte séparée du mi-Maillard) plus chaud
        # que le mi-Maillard fait basculer _build_heater_ramp_c dans son repli
        # non monotone, qui redessine fidèlement le creux-puis-remontée — un
        # geste que personne ne peut exécuter sur la machine.
        if heater_pre_fc > heater_maillard:
            _logd.info(f"RoastPlan: pre-FC heater {heater_pre_fc:.0f}% capped to "
                       f"the Maillard level {heater_maillard:.0f}% — fire never "
                       f"climbs back up before first crack")
            heater_pre_fc = heater_maillard

        # ── Cohérence du résumé de phase avec la Dev Ramp ──────────────────────
        # La Dev Ramp part du palier pre-FC et ne descend jamais de plus de
        # _DEV_BURNER_DROP_CAP (le feu se TIENT en développement). Sans ce
        # recalage, le résumé annonçait un feu dev que la rampe ne suit pas —
        # d'autant plus visible depuis que le plancher relève le palier pre-FC.
        heater_dev = round_burner(
            _clamp(max(heater_dev, heater_pre_fc - _DEV_BURNER_DROP_CAP), _burner_floor, _heater_max_pct),
            _heater_res, _heater_max_pct)
        if heater_dev > _h_dev_free + 0.5:
            _logd.info(f"RoastPlan: development heater raised {_h_dev_free:.0f}→"
                       f"{heater_dev:.0f}% to match the held Dev Ramp")

        heater:str               = [f"{heater_dry:.0f}%", f"{heater_maillard:.0f}%", f"{heater_dev:.0f}%"]

        # ── Geste PRÉVENTIF anti-flick au DRY END — APPRIS, jamais deviné ─────
        # Un flick au DE est un défaut de SETUP propre au grain : réglage de
        # charge un peu trop chaud pour lui. L'opérateur qui l'a déjà vu baisse
        # le feu AVANT la fin du séchage plutôt que de subir la remontée. Ce
        # geste n'appartient donc pas au plan de base — il n'existe que s'il est
        # dans l'historique, et le POURCENTAGE est celui qu'il applique
        # réellement (feu tenu à l'instant du DE, `heater_de_learned`), pas une
        # valeur inventée. Deviner le % ferait apprendre le plan sur lui-même.
        # Même politique d'adoption que partout ailleurs : repli = pas de geste
        # (heater_dry), n=2 blend 50/50, n>=3 le profil cohérent tel quel. Donc sans
        # historique, aucun geste : le réglage de charge traverse le séchage.
        _hl_de = heater_de_learned
        _h_de_n = int(heater_de_samples or 0)
        if _hl_de is not None and not (0.0 <= float(_hl_de) <= 100.0):
            _hl_de = None
        heater_pre_de, heater_de_source = self._adopt_learned(
            float(heater_dry), float(_hl_de) if _hl_de is not None else None, _h_de_n)
        heater_pre_de = round_burner(_clamp(heater_pre_de, _burner_floor, _heater_max_pct),
                                     _heater_res, _heater_max_pct)
        # Une baisse plus fine que la résolution machine n'est pas un geste.
        _pre_de_active: bool = heater_pre_de < heater_dry - _heater_res / 2.0
        # Avance et granularité APPRISES du premier geste descendant. La doctrine
        # (30 s) reste le repli quand rien n'est appris : sur la main mesurée le
        # premier geste tombe 90-120 s avant le DRY END, par crans de 1 à 3 %.
        _de_lead_sec: float = _HOLD_LEAD_SEC
        _de_step_pct: float = self._OBSERVABLE_PCT
        _dsc_n = int(pre_de_descent_samples or 0)
        _notes: "list[str]" = []
        if _pre_de_active and _dsc_n >= 2:
            _lead_l = pre_de_lead_learned
            _step_l = pre_de_step_learned
            if _lead_l is not None and 15.0 <= float(_lead_l) <= 300.0:
                _de_lead_sec = float(_lead_l)
            if _step_l is not None and 1.0 <= float(_step_l) <= self._OBSERVABLE_PCT:
                _de_step_pct = float(_step_l)
            _logd.info(f"RoastPlan: learned pre-DRY END descent — starts "
                       f"{_de_lead_sec:.0f}s ahead, steps of {_de_step_pct:.0f}% "
                       f"(n={_dsc_n})")
        if _pre_de_active:
            _logd.info(f"RoastPlan: learned pre-DRY END burner cut "
                       f"{heater_dry:.0f}→{heater_pre_de:.0f}% "
                       f"[{heater_de_source}] (n={_h_de_n})")
            _notes.append(_tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "On your last roasts of this coffee you brought the burner down to {0}% before dry end rather than waiting — the plan schedules that same reduction {1}s ahead of dry end. It heads off the rate-of-rise bump this bean shows there.")).format(
                f"{heater_pre_de:.0f}", f"{_de_lead_sec:.0f}"))

        # ── Rampe heater — ESCALIER PROGRESSIF DÈS LE TP (fondamental Tilau) ────
        # Les valeurs de jalon sont des CIBLES atteintes PROGRESSIVEMENT, À PARTIR
        # DU TP : jamais un saut brutal. Construit par _build_heater_ramp_c —
        # helper PARTAGÉ avec le replan pour que le plan vivant garde la forme
        # progressive (le replan TP écrasait l'escalier → « le feu ne bouge plus »).
        heater_ramp: list[dict] = (
            self._build_heater_ramp_c(
                tp_bt_c, _dry_c, fc_bt, _ror_maillard_c,
                fc_anticipation_sec, _heater_res,
                heater_dry, heater_maillard, heater_pre_fc, to_native,
                heater_max_pct=_heater_max_pct, floor=_floor,
                dry_end_ror_c=dry_ror_average,
                pre_de_pct=(heater_pre_de if _pre_de_active else 0.0),
                pre_de_lead_sec=_de_lead_sec, pre_de_step_pct=_de_step_pct)
            if _has_heater else [])

        return _HeaterRamp(
            heater_pre_fc=heater_pre_fc, heater_dev=heater_dev, heater=heater,
            heater_ramp=heater_ramp, fc_anticipation_sec=fc_anticipation_sec,
            pre_fc_c=_pre_fc_c, heater_pre_de=heater_pre_de,
            pre_de_active=_pre_de_active, de_lead_sec=_de_lead_sec,
            de_step_pct=_de_step_pct, notes=_notes)

    def _resolve_drum_speed(
            self, *, charge_weight: float, density: float,
            batch_optimal_g: float, drum_variable_speed: bool,
            drum_min_setting: float, drum_step_rpm: float,
            drum_min_rpm: float, drum_max_rpm: float,
    ) -> "_DrumSpeed":
        """Drum Speed — UNE valeur de SETUP (item B, Bench-Integration), banc
        2026-08-05.

        Pure: no ctx object — batch_optimal_g/drum_variable_speed/
        drum_min_setting/drum_step_rpm/drum_min_rpm/drum_max_rpm are read
        out of ctx at the call site, exactly like heater_max_pct in
        _resolve_burner_setpoints. Returns the [dry, mai, dev] drum
        percentage list.
        """
        # ── Drum Speed — UNE valeur de SETUP ────────────────────────────────
        # Doctrine Tilau : le tambour se choisit à la charge selon le poids
        # (dominant) et la densité, puis ne bouge plus — un geste in-roast
        # réorganise le lit de grains et aveugle le RoR mesuré 30-45 s.
        # La fraction de la plage RPM machine suit le ratio charge/charge-nominale
        # (400 g → 85 %, 250 g → 70 %) plus un petit terme densité ; chaque machine
        # applique sa propre plage min/max via rpm_to_percent.
        nominal_charge:float = batch_optimal_g
        _drum_variable:bool = drum_variable_speed

        if _drum_variable:
            _dmin  = drum_min_setting
            _dstep = drum_step_rpm
            _dmin_rpm = drum_min_rpm
            _dmax_rpm = drum_max_rpm
            _w_ratio = charge_weight / max(1.0, nominal_charge)
            _frac = 0.625 + (_w_ratio - 1.0) + ((_density_or_reference(density) - DENSITY_REF_G_L) / 100.0) * 0.06
            _frac = _clamp(_frac, 0.10, 0.95)
            rpm_setup:float = _dmin_rpm + _frac * max(1.0, _dmax_rpm - _dmin_rpm)
            _drum_pct = self._calculate_rpm_percentage(rpm_setup, _dmin, _dstep)
            # trois colonnes IDENTIQUES : le format de la clé de sortie est
            # conservé (zéro cassure aval — PDF, assistant, factory).
            drum_speed_pct: list[str] = [_drum_pct, _drum_pct, _drum_pct]
        else:
            # Fixed-speed drum: emit a single "N/A" marker so downstream
            # consumers (alarm factory, PDF) know drum events should be skipped.
            drum_speed_pct = ["--", "--", "--"]
            _logd.debug("RoastPlan: drum speed events suppressed — roaster has no variable-speed drum")

        return _DrumSpeed(drum_speed_pct=drum_speed_pct)

    def _resolve_airflow_extraction(
            self, *, airwave_present: bool, extractor_by_phase: dict,
            airflow_dependency_index: float, aw: "_GreenPairValue",
            tech: "_TechnologyProfile", inlet_air_mode: str,
            airflow_resolution_pct: float,
            dry_bt_temperature: float, fc_bt: float, pre_fc_c: float,
            drop_bt_temperature: float, to_native,
            heater_pre_fc: float, heater_dev: float,
            has_heater_control: bool, heater_resolution_pct: float,
            heater_max_pct: float,
            dev_trajectory_learned: "dict | None", dev_traj_samples: int,
            airflow_dry_learned: "float | None" = None,
            airflow_mai_learned: "float | None" = None,
            airflow_dev_learned: "float | None" = None,
            airflow_samples: int = 0,
            coherent_source: "_PlanSource | None" = None,
            pressure_k: float = 1.0,
            dev_time_min: float = 0.0,
    ) -> "_AirflowExtraction":
        """Airflow/extraction base values, the shared learned-trajectory
        helper, the Maillard Air Ramp and the Development Ramp (banc
        2026-08-05).

        Pure: no history, no ctx object — inlet_air_mode/
        airflow_resolution_pct are read out of ctx at the call site, exactly
        like heater_max_pct in _resolve_burner_setpoints; dev_trajectory_learned/
        dev_traj_samples are read out of history at the call site. `self` is
        kept only for shared helpers; the AirWave presence is a PARAMETER, not
        instance state: an attribute assigned per call is exactly the ambient
        dependency this refactor removes — the signature must say what the
        stage reads.
        constants already at module level. Returns the formatted airflow/
        extraction/AirWave-mode summaries and the built Air Ramp / Dev Ramp.
        """
        # derive airflow base from roaster's airflow_dependency_index
        # instead of a binary technology toggle.
        # Index = 1.0 (fluid bed, pure convection) → minimum air movement,
        # everything is heat-transfer-via-air → low absolute numbers but high priority.
        # Index = 0.45 (cast iron drum, conduction-dominant) → can tolerate more air.
        # We interpolate between two anchor sets:
        #   low-dep  (0.45) : [28, 42, 60] / [35, 52, 70]
        #   high-dep (1.00) : [15, 22, 32] / [22, 32, 42]
        _adi = airflow_dependency_index  # shorthand

        def _interp_base(low_val: float, high_val: float) -> float:
            # _adi=0.45 → low_val, _adi=1.0 → high_val
            t = _clamp((_adi - 0.45) / (1.00 - 0.45), 0.0, 1.0)
            return low_val + (high_val - low_val) * t

        airflow_base = ([round(v) for v in tech.airflow_pct]
                        if tech.airflow_pct is not None else
                        [round(_interp_base(28, 15)),
                         round(_interp_base(42, 22)),
                         round(_interp_base(60, 32))])
        extraction_base = [
            round(_interp_base(35, 22)),
            round(_interp_base(52, 32)),
            round(_interp_base(70, 42)),
        ]

        # Airflow clears the steam, so it follows the aw — the free fraction is
        # what evaporates. One-sided upward, the baseline being set by smoke.
        #
        # What was here: `3.0 if humidity > 11.0 or humidity < 9.0`. Two defects.
        # It opened the air by the same 3 % for a WET bean and for a DRY one —
        # opposite physics, identical response. And 0.0 is the "not measured"
        # sentinel, so `0.0 < 9.0` was true: a bean with no moisture reading was
        # treated as very dry and had its airflow opened on no evidence at all.
        #
        # The extraction compensation that lived here (moisture, and +3 % for
        # ambient humidity over 70 %) is gone: it never reached an output on any
        # machine — the AirWave programme overwrites the extraction list when the
        # device is present, and empties it when it is absent.
        airflow_compensation_percentage: float = (
            _AIRFLOW_PCT_PER_AW_INDEX * max(0.0, aw.value) if aw.known else 0.0)
        extraction_compensation_percentage: float = 0.0

        AIRFLOW_MIN = 20.0
        ## Pas de plancher d'air au séchage : 20 % n'est pas une limite machine,
        ## et il plaquait toute la colonne à 20 sur une machine pull.
        AIRFLOW_MIN_DRY = 0.0
        EXTRACTION_MIN = 30.0
        _airflow_step: float = airflow_resolution_pct # use roaster adjustement steps else set to 5% per default
        airflow_targets = [
            airflow_base[0] + airflow_compensation_percentage,
            airflow_base[1] + airflow_compensation_percentage,
            airflow_base[2] + airflow_compensation_percentage,
        ]
        # Pull machines (rear suction near the exhaust) strip heat as airflow rises;
        # bias the heat-critical DRY phase lower, scaled by airflow dependency.
        # Sauté quand la technologie pose ses propres valeurs : ce qui refroidit
        # le tambour est l'EXTRACTION, pas le ventilateur d'admission.
        if inlet_air_mode == "pull" and tech.airflow_pct is None:
            airflow_targets[0] -= round(_adi * 6.0)
        # Pression du lieu : l'air moins dense transporte moins, la grille ouvre
        # l'airflow d'autant (spec §8bis) ; l'extraction n'est pas corrigée.
        if pressure_k != 1.0:
            airflow_targets = [v * pressure_k for v in airflow_targets]
        _airflow_n = int(airflow_samples or 0)
        for index, learned in enumerate((airflow_dry_learned, airflow_mai_learned,
                                         airflow_dev_learned)):
            if learned is not None and _airflow_n >= 2:
                airflow_targets[index], _ = self._adopt_learned(
                    airflow_targets[index], float(learned), _airflow_n)
        extraction_targets_base = [
            extraction_base[0],
            extraction_base[1],
            extraction_base[2],
        ]

        def finalize_value(val: float, minimum: float) -> float:
            # Clamp to hardware limits and round to resolution step
            clamped = _clamp(val, minimum, 100.0)
            return round(round(clamped / _airflow_step) * _airflow_step)

        # We define the minimum required extraction to maintain the pressure delta
        # DRY: ~1.42x Airflow (Ratio 0.7)
        # MAI: ~1.25x Airflow (Ratio 0.8)
        # DEV: ~1.17x Airflow (Ratio 0.85)
        ratios = [0.70, 0.80, 0.85]

        extraction_targets = []
        for i, air_val in enumerate(airflow_targets):
            ratio_min_extraction = air_val / ratios[i]
            target = max(extraction_targets_base[i], ratio_min_extraction) + extraction_compensation_percentage
            extraction_targets.append(target)

        # Final Processing (Clamping, Rounding, and Formatting)
        airflow = []
        extraction = []
        for i in range(3):
            # Apply final hardware constraints
            air = finalize_value(airflow_targets[i], AIRFLOW_MIN_DRY if i == 0 else AIRFLOW_MIN)
            ext = finalize_value(extraction_targets[i], EXTRACTION_MIN)
            # Final safety check: extraction must always be >= airflow
            if ext < air:
                ext = finalize_value(air + _airflow_step, EXTRACTION_MIN)
            airflow.append(f"{air:.0f}%")
            extraction.append(f"{ext:.0f}%")

        # AirWave (extraction) recommendation — kept OUT of the thermal calculation.
        # Detected -> the machine's constant low fan and MODE per phase (roasters.json).
        # Absent   -> no extraction recommendation at all.
        if airwave_present:
            extraction   = [f"{pct}%" for pct in extractor_by_phase["speed_pct"]]
            airwave_mode = list(extractor_by_phase["modes"])
        else:
            extraction   = []
            airwave_mode = []

        # ── Trajectoire apprise partagée + helper (Air Ramp & Dev Ramp) ────────
        _dev_traj = dev_trajectory_learned or {}
        _dev_traj_n = int(dev_traj_samples or 0)
        _dev_use_learned = _dev_traj_n >= 2
        def _mai_pct(lst: "list", i: int) -> "float | None":
            try: return float(str(lst[i]).rstrip('%'))
            except (IndexError, ValueError, TypeError): return None

        # ── Rampe AIRFLOW de MAILLARD — montée PROGRESSIVE dès mi-Maillard ──────
        # L'airflow chasse les fumées qui arrivent avec le BRUNISSEMENT (mi-
        # Maillard) : on l'ouvre doucement de mi-Maillard au FC (~40 % de la montée
        # totale, pas de 5 %), puis PLUS INTENSÉMENT en DEV (le reste, via la Dev
        # Ramp) pour soutenir la réaction en baissant le feu. « De jalon en jalon,
        # progressivement » (fondamental Tilau). Clé séparée → impact nul alarmes.
        _air_mai = _mai_pct(airflow, 1)
        _air_lrn = _dev_traj.get(0, {}).get(0.75) if _dev_use_learned else None
        _air_dev = _air_lrn if _air_lrn is not None else _mai_pct(airflow, 2)
        _air_fc = _air_mai
        air_ramp: list[dict] = []

        # ── Franchissement du DRY END — escalier, pas un à-coup ────────────────
        # L'air de séchage était TENU puis posé d'un bloc sur la valeur Maillard
        # au jalon : un saut de plus d'un cran, que personne n'exécute d'un geste.
        # Il monte maintenant par cran machine dans l'approche du DRY END, pour y
        # arriver déjà à la bonne valeur — même géométrie que le feu, qui atteint
        # son palier avant le jalon plutôt qu'au jalon.
        _air_dry = _mai_pct(airflow, 0)
        if (_air_dry is not None and _air_mai is not None
                and _air_mai > _air_dry + _airflow_step * 1.5):
            _d0 = round(_air_dry / _airflow_step) * _airflow_step
            _de_levels = int(round((_air_mai - _d0) / _airflow_step))
            for _k in range(1, _de_levels + 1):
                _ade = (_de_levels - _k + 1) * _AIR_DE_STEP_LEAD_C
                air_ramp.append({
                    "bt": round(to_native(dry_bt_temperature - _ade), 1),
                    "_ade": round(_ade, 2),
                    "airflow": int(_clamp(_d0 + _airflow_step * _k, AIRFLOW_MIN, 100.0))})

        if (_air_mai is not None and _air_dev is not None
                and _air_dev > _air_mai + _airflow_step / 2.0):
            _air_fc = round((_air_mai + (_air_dev - _air_mai) * 0.4) / _airflow_step) * _airflow_step
            _mid_mai_c = _mean(dry_bt_temperature, fc_bt)   # mi-Maillard : arrivée du brunissement
            _a0 = round(_air_mai / _airflow_step) * _airflow_step
            _levels = int(round(max(0.0, _air_fc - _a0) / _airflow_step))
            _rise = max(1e-6, _air_fc - _a0)
            for _k in range(1, _levels + 1):
                _v = _a0 + _airflow_step * _k
                # BT où la montée linéaire atteint le seuil d'arrondi (v − pas/2) :
                # place le palier à SA place réelle (dès mi-Maillard), pas en fin.
                _frac = _clamp((_v - _airflow_step / 2.0 - _a0) / _rise, 0.0, 1.0)
                _bt_a = _mid_mai_c + (pre_fc_c - _mid_mai_c) * _frac
                # _af = fraction mi-Maillard→pre-FC de CE palier, conservée pour
                # que le replan re-cale les seuils à LEUR place réelle (comme le
                # Dev Ramp avec _f), pas en répartition uniforme.
                air_ramp.append({"bt": round(to_native(_bt_a), 1),
                                 "_af": round(_frac, 4),
                                 "airflow": int(_clamp(_v, AIRFLOW_MIN, 100.0))})

        # ── Rampe de DÉVELOPPEMENT (Dev Ramp) — ESCALIER FIN, feu ↓ / air ↑ ─────
        # Prolonge les rampes Maillard EN CONTINUITÉ : heater part de sa valeur
        # PRE-FC (heater_dev, sinon remontée brutale au FC), airflow part de sa
        # valeur AU FC (_air_fc, la Maillard Air Ramp s'y arrête) et monte plus
        # intensément vers la cible dev. Pas d'UNE résolution, seuils rapprochés,
        # cible apprise (f=0.75) si historique ≥ 2 sinon colonne DEV.
        # item C : le dev part de la valeur pre-FC RÉELLE de la rampe
        # (feu au FC appris) — continuité au FC préservée quand h_fc ≠ h_dev.
        # L'extraction ne suit pas : posée au FC, elle ne sert qu'à chasser les fumées.
        _dev_start = {3: (float(heater_pre_fc) if has_heater_control else None),
                      0: _air_fc}
        _dev_end: dict = {}
        for _et, _col in ((3, float(heater_dev) if has_heater_control else None),
                          (0, _mai_pct(airflow, 2))):
            if _dev_start[_et] is None or _col is None:
                continue
            _lrn = _dev_traj.get(_et, {}).get(0.75) if _dev_use_learned else None
            _dev_end[_et] = _lrn if _lrn is not None else _col
        # ── TENIR LE FEU en dev (spec AutoPilot §3sexies, banc 2026-07-11) ──────
        # Les roasts SMOOTH tiennent le brûleur (~48→42, −6 sur tout le dev) ; la
        # descente profonde (~20-25) est RÉFUTÉE au banc (elle crashe PLUS :
        # 3→6/7 V-crashes en contrefactuel). Plafond de profondeur : la cible
        # apprise (médiane smooth+crashy confondus, souvent −10) se fait clipper
        # — c'est voulu. Le RYTHME (≤5 %/min en fenêtre exotherme) est tenu à
        # l'exécution (_ap_dev_heater_dispense, roast_asssistant).
        # _DEV_BURNER_DROP_CAP est défini plus haut : le résumé de phase s'y cale
        # aussi, pour ne pas annoncer un feu dev que cette rampe ne suivra pas.
        if 3 in _dev_end:
            _dev_end[3] = max(_dev_end[3], _dev_start[3] - _DEV_BURNER_DROP_CAP)
            _dev_end[3] = min(_dev_end[3], heater_max_pct)   # machine ceiling, learned or not
            # burner floor, learned or not — never above the ramp's own start
            _dev_end[3] = max(_dev_end[3], min(tech.burner_floor_pct, heater_max_pct, _dev_start[3]))
            _dev_end[3] = min(_dev_end[3], _dev_start[3])   # the burner never rises after FC
        # ── Airflow SOUTIENT la réaction pendant que le FEU DESCEND en dev ──────
        # (doctrine Tilau). Une cible statique `air_dev` — souvent basse ou apprise
        # à plat — laissait le dev quasi plat alors que le brûleur chute franchement.
        # PLANCHER compensatoire : plus le feu perd de %, plus l'air s'ouvre pour
        # soutenir. Non destructif (max) : si l'appris/base ouvre déjà davantage on
        # garde le plus grand. Borné (montée douce, plafonnée) — l'air soutient, le
        # seul frein reste l'AirWave > 30 %. K/plafond deviendront per-roaster (v2).
        _AIR_DEV_SUPPORT_K = 0.6        # +0,6 % d'air par % de feu perdu en dev
        _AIR_DEV_SUPPORT_CAP = 4.0 * _airflow_step   # ≤ +20 % vs la valeur au FC
        if 3 in _dev_end and 0 in _dev_end:
            _burner_drop = max(0.0, _dev_start[3] - _dev_end[3])   # % de feu perdu en dev
            _air_support = _air_fc + min(_AIR_DEV_SUPPORT_K * _burner_drop, _AIR_DEV_SUPPORT_CAP)
            _dev_end[0] = _clamp(_air_support, _dev_end[0], 100.0)
        # L'air monte quoi qu'il arrive : il chasse les fumées et renouvelle l'air du tambour.
        if 0 in _dev_end:
            _dev_end[0] = min(max(_dev_end[0], _air_fc + _airflow_step), 100.0)
        _dev_res = {3: max(1.0, heater_resolution_pct), 0: _airflow_step}
        _dev_lohi = {3: (0.0, heater_max_pct), 0: (AIRFLOW_MIN, 100.0)}
        _dev_keys = {3: "heater", 0: "airflow"}
        # nb de paliers = plus grand mouvement / résolution (borné 3..8) → ~5 % / pas
        _max_move = max((abs(_dev_end[e] - _dev_start[e]) / _dev_res[e]
                         for e in _dev_end), default=0.0)
        _dev_n = int(_clamp(round(_max_move), 3, 8))
        _dev_ramp = []
        _dev_prev = {e: _dev_start[e] for e in _dev_end}
        # Le brûleur se règle dans la première minute après le FC, puis on n'y touche plus.
        _burner_span = min(1.0, 1.0 / dev_time_min) if dev_time_min > 0.0 else 1.0
        for _f in sorted({_i / _dev_n * _span for _i in range(1, _dev_n + 1)
                          for _span in (1.0, _burner_span)}):
            # seuils répartis de FC jusqu'à ~3° sous le drop (dernier pas avant cooling)
            _bt_f_c = fc_bt + (drop_bt_temperature - 3.0 - fc_bt) * _f
            _entry = {"bt": round(to_native(_bt_f_c), 1), "_f": round(_f, 4)}
            for _et in _dev_end:
                _lo, _hi = _dev_lohi[_et]; _step = _dev_res[_et]
                _progress = min(1.0, _f / _burner_span) if _et == 3 else _f
                _desired = _dev_start[_et] + (_dev_end[_et] - _dev_start[_et]) * _progress
                _q = _clamp(round(_desired / _step) * _step, _lo, _hi)
                if abs(_q - _dev_prev[_et]) >= _step - 1e-6:   # a bougé d'au moins 1 pas
                    _entry[_dev_keys[_et]] = int(_q)
                    _dev_prev[_et] = _q
            if len(_entry) > 2:   # bt + _f + au moins un levier
                _dev_ramp.append(_entry)
        _dev_ramp_source = (
            (coherent_source or _PlanSource(_SRC_LEARNED, _dev_traj_n,
                                            f"learned (n={_dev_traj_n})"))
            if _dev_use_learned
            # "default" rather than "grid": the development ramp has no grid
            # row of its own, it falls back to the phase columns.
            else _PlanSource(_SRC_GRID, 0, "default"))

        # ── La colonne DEV d'airflow dit ce que la Dev Ramp fait ───────────────
        # Symétrique du brûleur (_DEV_BURNER_DROP_CAP plus haut). La colonne
        # sortait de la grille de base : ni la cible APPRISE (f=0.75), ni le
        # plancher de soutien qui ouvre l'air à mesure que le feu descend, ne la
        # touchaient. Elle annonçait donc « Air 40 % » pendant que le plan monte
        # à 50 % — et cette colonne n'est pas décorative : l'AutoPilot en fait sa
        # cible DEV et la recommandation lue par l'opérateur sur machine
        # read-only en sort mot pour mot.
        # Reprise de la DERNIÈRE valeur RÉELLEMENT posée par la rampe plutôt que
        # de `_dev_end[0]` : la rampe quantifie au pas machine, et recopier la
        # formule laisserait les deux diverger d'un pas au prochain changement de
        # résolution. Ici l'accord est structurel.
        if 0 in _dev_end and len(airflow) > 2:
            _air_posted = [e["airflow"] for e in _dev_ramp if "airflow" in e]
            if _air_posted:
                airflow[2] = f"{_air_posted[-1]:.0f}%"

        return _AirflowExtraction(
            airflow=airflow, extraction=extraction, airwave_mode=airwave_mode,
            air_ramp=air_ramp, dev_ramp=_dev_ramp, dev_ramp_source=_dev_ramp_source)

    def generate_bt_curve_waypoints(
            self,
            charge_temperature: float,
            dry_temperature:    float,
            fc_temperature:     float,
            drop_temperature:   float,
            dry_time_min:    float,   # minutes
            fc_time_min:     float,   # minutes (= dry_time_min + maillard_time_min)
            drop_time_min:   float,   # minutes
            charge_weight: float,
            ror_maillard:  float,
            ror_dev_avg:   float,
            drop_ror:   float,
            tp_time_min: float | None = None,
        ) -> dict:
            """
            Generates a smooth planned BT curve using piecewise Monotone Cubic (PCHIP)
            interpolation anchored on 6 physiologically meaningful control points:

                0. Charge      (t=0,       BT=charge_temperature)
                1. TP          (t≈1.0 min, BT estimated from charge weight + charge temp)
                2. Dry End     (t=dry_time_min,   BT=dry_temperature)
                3. First Crack (t=fc_time_min,    BT=fc_temperature)
                4. Pre-Drop    (t=drop_time_min - 0.5 min, BT interpolated from ROR deceleration)
                5. Drop        (t=drop_time_min,  BT=drop_temperature)

            PCHIP is used instead of cubic spline because it preserves monotonicity
            between anchors — it will never overshoot or produce phantom dips
            between the Dry End and First Crack inflection (a known problem with
            natural cubic splines on roast data).

            Returns a dict with:
                "time_min"       : list[float]  – time in minutes at 1-second resolution
                "bt_plan"        : list[float]  – planned BT in °C at each time step
                "ror_plan"       : list[float]  – derivative (ROR °C/min) at each time step
                "waypoints"      : list[dict]   – the 6 named anchor points for annotation
            """
            # --- 1. Where the curve is DRAWN through the turning point ---
            # ⚠️ Pas une prévision : voir _tp_placeholder_c, qui porte la loi
            # masse→creux (et ses bornes) pour tout le module.
            # °C-PURE: this function works entirely in °C. generate_roast_plan
            # converts the returned grids/waypoints to °F at its output boundary.
            tp_temperature = self._tp_placeholder_c(
                charge_temperature, charge_weight, self._nominal_weight_g(),
                self._tp_dip_line())
            # TP time: heavier loads take longer to recover; light roast charge temps
            # are lower so thermal exchange is slower → TP arrives later.
            # Model: tp_temperature ≈ 0.9 + charge_weight / 1500  (minutes), bounded [0.75, 1.5]
            # — unless the plan passes the TP time its drying starts from.
            tp_time = (tp_time_min if tp_time_min is not None
                       else _clamp(0.9 + charge_weight / 1500.0, 0.75, 1.5))

            # --- 2. Pre-Drop anchor ---
            # ROR during development decelerates from ror_dev_avg to drop_ror.
            # Place a pre-drop anchor 0.5 min before drop to capture the deceleration
            # slope — without this, PCHIP draws a straight line into the drop
            # (no deceleration curve visible in the PDF graph).
            t_pre_drop = drop_time_min - 0.5
            # BT at pre-drop: work backward from drop_time_min using the mean of the
            # decelerating ROR segment (average of ror_dev_avg and drop_ror).
            ror_pre_drop_mean = _mean(ror_dev_avg, drop_ror)
            T_pre_drop = drop_temperature - ror_pre_drop_mean * 0.5  # 0.5 min × avg ROR

            # --- 3. Named waypoints (used for annotation in the PDF) ---
            # "key" is the STABLE machine identifier (labels are translated,
            # positions can shift if a waypoint is ever inserted) — consumers
            # must look waypoints up by key, not by index or label.
            waypoints = [
                {"key": "charge",   "label": _tr(QT_TRANSLATE_NOOP("Button", "CHARGE")),      "time_min": 0.0,          "bt": round(charge_temperature,    1)},
                {"key": "tp",       "label": _tr(QT_TRANSLATE_NOOP("Label", "TP")),          "time_min": round(tp_time,2), "bt": round(tp_temperature,        1)},
                {"key": "dry_end",  "label": _tr(QT_TRANSLATE_NOOP("Button", "DRY END")),     "time_min": round(dry_time_min,2),"bt": round(dry_temperature,       1)},
                {"key": "fc_start", "label": _tr(QT_TRANSLATE_NOOP("Button", "FC START")),          "time_min": round(fc_time_min, 2),"bt": round(fc_temperature,        1)},
                {"key": "pre_drop", "label": _tr(QT_TRANSLATE_NOOP("Label", "Pre-Drop")),    "time_min": round(t_pre_drop, 2), "bt": round(T_pre_drop, 1)},
                {"key": "drop",     "label": _tr(QT_TRANSLATE_NOOP("Button", "DROP")),        "time_min": round(drop_time_min,2),"bt": round(drop_temperature,     1)},
            ]

            # --- 4. Build the PCHIP grids from the anchors (shared builder) ---
            return self._build_pchip_curve(waypoints)

    def generate_roast_plan(self, bean:GreenBean, agtron_target:AgtronScale, ambient_temp:float, ambient_humidity:float, charge_weight:float, roast_altitude:float, bt_deviation:ProbeDeviation|None, airwave_present:bool=False, minutes_since_last_drop:'float | None'=None, station_pressure:'float | None'=None, style:str=""):

        # ── UNIT NORMALISATION ───────────────────────────────────────────────────
        # All internal physics maths are in °C.
        # If Artisan is running in °F the caller passes °F values; convert them
        # to °C here so every formula below is unit-safe.
        # We convert back to the native unit only in the final output dict.
        from tilaucore.artisan_compat import fromFtoCstrict, fromCtoFstrict

        # La destination appartient au café, et peut avoir changé depuis la
        # construction du moteur (mis en cache par ses appelants) : on la relit ici.
        self.roast_destination = self._destination_for(bean)
        # The unit too: the operator can switch °C/°F during the session.
        self.mode = self._current_mode()

        _is_fahrenheit = (self.mode == "F")

        def _to_c(val: float) -> float:
            """Convert a value from the current Artisan unit to °C."""
            return fromFtoCstrict(val) if _is_fahrenheit else val

        def _to_native(val_c: float) -> float:
            """Convert an internal °C value back to the Artisan display unit."""
            return fromCtoFstrict(val_c) if _is_fahrenheit else val_c

        # Normalise the two incoming temperature arguments that are unit-dependent.
        # ambient_temp is only echoed in the output; normalise it for consistency.
        ambient_temp_c = _to_c(ambient_temp)   # used for output echo only
        # `None` is the "not measured" sentinel INSIDE the model (spec §7), so a
        # room genuinely at 0 °C stays a measurement. The UI spin boxes still send
        # 0.0 for "empty" and cannot express None, so the wire sentinel is
        # normalised once, here, rather than being re-interpreted at each use.
        # Making a real 0 °C readable end to end means teaching the callers to
        # send None — a UI change, not a physics one.
        _ambient_measured_c: "float | None" = (
            ambient_temp_c if float(ambient_temp or 0.0) != 0.0 else None)
        # (charge_weight, roast_altitude are unit-independent; ambient humidity no
        #  longer takes part in the roast at all — see the pair doctrine)
        # ── END UNIT NORMALISATION ───────────────────────────────────────────────

        # AirWave detected at plan time? Gates the AirWave (extraction) reco; the
        # AirWave stays OUT of the thermal calculation either way.
        self._airwave_present: bool = bool(airwave_present)

        # --- 0. Variable Extraction & General Constants ---
        density = bean.density
        humidity = bean.last_humidity
        process_type = bean.process or ""
        culture_altitude = bean.altitude
        process_type_lower = process_type.lower()

        # ── Green-coffee variables, resolved ONCE ──────────────────────────────
        # Every downstream consumer reads these, never the raw fields. Moisture
        # and aw are independent (energy vs evaporation); structure is still a
        # pair, so a bean cannot be counted twice through density AND altitude.
        # See the doctrine at the top of the module and spec §2.2.
        _moisture: _GreenPairValue = _resolve_green_moisture(humidity)
        _aw: _GreenPairValue = _resolve_green_aw(bean.water_activity)
        _structure: _GreenPairValue = _resolve_green_structure(density, culture_altitude)
        _logd.info(
            f"RoastPlan: moisture {_moisture.value:+.2f} pt [{_moisture.label or 'absent'}], "
            f"aw {_aw.value:+.2f} idx [{_aw.label or 'absent'}], "
            f"structure {_structure.value:+.2f} [{_structure.label or 'absent'}]")

        # ── Roaster context shortcuts ──────────────────────────────────────────
        # All machine-specific constants come from RoasterContext when available.
        ctx = self._roaster_ctx  # may be None → use generic defaults below

        # Tout ce que le plan fait différemment SELON LA FAÇON DE CHAUFFER passe
        # par ce profil — plus de drapeau testé en six endroits.
        _tech: _TechnologyProfile = _technology_profile(
            ctx.is_radiant_electric if ctx is not None else False)

        # A roast style replays another hand (wiki/RoastStyle-Spec.md); outside its conditions
        # the plan is the usual one and says why.
        _style, _style_status = (style_status(style, ctx, charge_weight, agtron_target.name)
                                 if style else (None, ""))
        _style_end = style_end(_style, agtron_target.name)

        # Point 2: clamp charge weight to roaster's valid batch range
        charge_weight = self._clamp_batch_weight(charge_weight)

        # Point 4 & 5: thermal indices from roaster profile
        # Defaults are mid-range typical drum values when no context is loaded.
        _thermal_mass_idx       = ctx.thermal_mass_index       if ctx else 0.65
        _heat_retention_idx     = ctx.heat_retention_index     if ctx else 0.65
        _airflow_dep_idx        = ctx.airflow_dependency_index if ctx else 0.65
        _thermal_response_speed = ctx.thermal_response_speed   if ctx else 0.70

        # Dev thermal inertia: scales drop_temp within [min, max] range.
        # Scale: 0.0 = ideal instant-cut machine, 1.0 = multi-kg shop cast-iron
        # drum (headroom — the current fleet tops out at 0.7, Santoker/Hottop).
        # Blends stored-mass momentum AND actuator lag (see roasters.json notes).
        # Default 0.8 = conventional shop gas drum (no-context fallback only).
        _dev_inertia: float = (
            ctx.dev_thermal_inertia_factor if ctx is not None else 0.8
        )


        # Nominal batch weight for thermal-mass maths
        # Point 2: use roaster's optimal capacity instead of hardcoded 500 g
        _nominal_weight_g: float = ctx.nominal_weight_g if ctx else 500.0
        _optimal_batch_g: float = ctx.batch_optimal_g if ctx else 500.0

        # Build a default bt_deviation whenever the caller passed none — works
        # with OR without a RoasterContext (ctx can be None when the roaster
        # name does not resolve in the registry; we must not crash downstream
        # in _adjust_deviation, which dereferences bt_deviation.bt_at_charge).
        if bt_deviation is None:
            from tilaucore.roast_analysis import ProbeDeviationInterval
            off = getattr(ctx, "bt_offsets", None) if ctx is not None else None
            if off and len(off) >= 4:
                bt_deviation = ProbeDeviation(
                    probe_id        = "",
                    bt_at_charge    = ProbeDeviationInterval(off[0], off[0]),
                    bt_at_de        = ProbeDeviationInterval(off[1], off[1]),
                    bt_at_fc        = ProbeDeviationInterval(off[2], off[2]),
                    bt_at_drop      = ProbeDeviationInterval(off[3], off[3]),
                )
                _logd.debug(f"RoastPlan: using roaster stored BT offsets {off}")
            else:
                bt_deviation = ProbeDeviation(
                    probe_id        = "",
                    bt_at_charge    = ProbeDeviationInterval(0.0, 0.0),
                    bt_at_de        = ProbeDeviationInterval(0.0, 0.0),
                    bt_at_fc        = ProbeDeviationInterval(0.0, 0.0),
                    bt_at_drop      = ProbeDeviationInterval(0.0, 0.0),
                )
                _logd.warning(
                    "RoastPlan: no roaster context/offsets — zero BT deviation"
                )
        # Cache thermal_response_speed so _analyze_historical_roasts can
        # use it for debounce scaling without re-importing ctx there.
        self._thermal_response_speed_cache = _thermal_response_speed

        # ── Historical analysis — run EARLY so the learned FC temperature can
        # feed the whole plan (Maillard delta, heater ramp, PCHIP curve, dev
        # slope). Also provides the master curve / crash / flick data consumed
        # in the output section below. Memoised: ambient-triggered plan
        # regenerations reuse the cached analysis (same bean/target/weight).
        history = self._get_history_cached(bean, agtron_target, charge_weight)
        history = self._inherit_previous_crop(history, bean, agtron_target, charge_weight)
        _tasting, _tasting_skipped = _tasting_under_reference(
            self._tasting_change(bean), bool(history and history.get("operator_reference")))
        if _style is not None:
            history, _tasting = first_crack_only(history), None
        _tasting_lever = _tasting["lever"] if _tasting else ""
        _tasting_before_after: tuple[float, float] | None = None

        # DETERMINE TARGET ROAST CATEGORY
        target_roast_category = agtron_target.name

        # Deep-copy the shared base table (tilauscope_types.ROASTING_BASIC_BASE):
        # the FIR/NIR correction below mutates entries in place, and the same
        # constant is read as-is by the BeanCave coach.
        roasting_basic_base: RoasterBasicPlan = copy.deepcopy(ROASTING_BASIC_BASE)
        target_roast_category = agtron_target.name
        is_light_roast = target_roast_category in ["Light", "Very Light"]
        # La technologie de chauffe réécrit la ligne de sa catégorie : charge
        # exclue, la bande de charge process/BT en reste propriétaire.
        _override = _tech.plan_overrides.get(target_roast_category)
        if _override:
            _row = next((p for p in roasting_basic_base.plans
                         if p.name == target_roast_category), None)
            if _row is not None:
                for _key, _value in _override.items():
                    setattr(_row, _key, _value)
        # first adjust the roasting basic plan based on probe deviations
        roasting_basic:RoasterBasicPlan = self._adjust_deviation(bt_deviation, roasting_basic_base)
        roast_constraints:RoasterBasicPlanPerPhase = next((p for p in roasting_basic.plans if p.name == target_roast_category), None)
        if roast_constraints is None:
            _logd.warning(f"Category {target_roast_category} not found, falling back to Medium.")
            # Fallback to Medium, or the first available plan
            roast_constraints = next((p for p in roasting_basic.plans if p.name == "Medium"), roasting_basic.plans[0])

        # we consider that we sant to acheive regular roasts between 30-80 Ag
        AGTRON_MIN = 30.0
        AGTRON_MAX = 80.0
        # dry end is taken from the plan grid (not hardcoded) — offsets applied below.
        # °C-INTERNAL: like charge/fc/drop, this stays in °C; the single °F
        # conversion happens at the output boundary. (The old early conversion
        # here made every dry-end-derived value mixed-unit in °F mode.)
        dry_end_bt:float = float(roast_constraints.dry_temp)

        # add deviation due to roaster
        dry_bt_temperature:float =  dry_end_bt + _mean(bt_deviation.bt_at_de.start_min , bt_deviation.bt_at_de.end_min)
        fc_bt_temperature:float  = roast_constraints.fc_temp + _mean(bt_deviation.bt_at_fc.start_min , bt_deviation.bt_at_fc.end_min)

        # average color target of the plan
        agtron_mean = _mean(agtron_target.agtron_range.max_value,agtron_target.agtron_range.min_value)
        agtron_norm = _clamp(agtron_mean, AGTRON_MIN, AGTRON_MAX)
        # agtron_ratio: 0.0 = Dark (30), 1.0 = Light (75)
        agtron_ratio = (agtron_norm - AGTRON_MIN) / (AGTRON_MAX - AGTRON_MIN)

        # Cache for use in generate_bt_curve_waypoints
        self._nominal_weight_g_cache = _nominal_weight_g

        # calculate fc temperature — grid chain: grid value + probe deviation
        # (already in fc_bt_temperature) + roast-altitude correction.
        # Station pressure first, else the roast altitude's standard pressure
        # (spec §8bis). The internal steam pressure is what cracks the bean, so
        # a lower ambient advances the FC only by ΔP over the vapour-pressure
        # slope — not by the boiling-point lapse at ambient pressure.
        _pressure_k: float = pressure_factor(station_pressure, roast_altitude)
        _fc_grid:float = fc_bt_temperature - _K_FC_C * (_pressure_k - 1.0)

        # Learned FC (per bean × machine) from the coherent historical roast.
        # Adoption policy (progressive): n>=3 → medoid value adopted as-is;
        # n==2 → 50/50 blend with the grid chain (robust to one mis-marked FC);
        # n<2 or implausible → grid chain.
        # The learned value REPLACES the probe-deviation and altitude
        # corrections: both are already embedded in measurements from this rig.
        _fc_learned = history.get("fc_bt_learned_c") if history else None
        _fc_n:int = int(history.get("fc_bt_samples", 0) or 0) if history else 0

        # Plausibility gate, then the shared progressive-adoption policy.
        if _fc_learned is not None and not (175.0 <= _fc_learned <= 212.0):
            _fc_learned = None
        fc_bt, fc_source = self._adopt_learned(_fc_grid, _fc_learned, _fc_n)
        # The history dict crosses a JSON boundary (it is frozen into the golden
        # snapshot), so it carries the key and the label as two plain strings
        # and the source object is rebuilt here.
        _coherent_n = int(history.get("coherent_profile_samples", 0) or 0) if history else 0
        # A reference roast stands on its own: one tasted Yes is enough.
        _coherent_ok = _coherent_n >= 2 or bool(history and history.get("operator_reference"))
        _coherent_source: "_PlanSource | None" = None
        if history and history.get("coherent_profile_source"):
            _coherent_source = _PlanSource(
                str(history.get("coherent_profile_key") or _SRC_GRID), _coherent_n,
                str(history["coherent_profile_source"]))
        if not fc_source.is_grid and _coherent_source and _coherent_ok:
            fc_source = _coherent_source

        # ── Charge setup: band by PROCESS, bean/ambient modulation, and
        # inter-batch heat soak — extracted to _charge_setup (banc 2026-08-05),
        # see that method for the doctrine comments. Called here, ahead of the
        # FC regression below, so its pre-modulation band midpoint
        # (nominal_temperature_c) is available for that adjustment, exactly as
        # in the original interleaved order — the regression does not depend
        # on the modulation/soak outcome, and the modulation/soak does not
        # depend on fc_bt, so pulling the whole stage ahead of the regression
        # does not change the result.
        ## Poids du terme de famille = confiance dans l'identité génétique.
        ## Hoos la pose lui-même : 20-25 % de pollinisation croisée, erreurs de
        ## pépinière, identifications à l'œil. Un mélange dilue la génétique du
        ## composant nommé, d'où la demi-confiance ; une variété absente ou non
        ## reconnue annule le terme et ramène au comportement antérieur.
        _family_weight: float = 0.0
        if getattr(bean, "varieties", ""):
            _family_weight = 0.5 if getattr(bean, "is_blend", False) else 1.0
        _charge = self._charge_setup(
            process_type_lower=process_type_lower,
            varieties=getattr(bean, "varieties", "") or "",
            family_weight=_family_weight,
            moisture=_moisture, structure=_structure,
            ambient_temp_c=_ambient_measured_c, minutes_since_last_drop=minutes_since_last_drop,
            thermal_mass_idx=_thermal_mass_idx, heat_retention_idx=_heat_retention_idx,
            pressure_k=_pressure_k, ctx=ctx)
        _charge_temperature = _charge.nominal_temperature_c

        # FC regression adjustment by charge temperature
        # If learned FC has regression coefficients, adjust it based on planned charge.
        _fc_regression_slope = history.get("fc_regression_slope") if history else None
        _fc_regression_offset = history.get("fc_regression_offset") if history else None
        _fc_regression_meta = history.get("fc_regression", {}) if history else {}
        _charge_in_regression_range = (
            _fc_regression_meta.get("charge_min_c") is not None
            and float(_fc_regression_meta["charge_min_c"]) - 2.0 <= _charge_temperature
            <= float(_fc_regression_meta["charge_max_c"]) + 2.0)
        # Gated on the KEY, not on the label. This line read
        # `fc_source == "learned"` while the label has always been
        # "learned (n=3)" (and "medoid (n=3)" once the coherent profile takes
        # over), so the condition was never true and the whole validated
        # regression above it was dead. Only a fully learned first crack earns
        # the adjustment: at n=2 the value is already half grid, and shifting a
        # blend by a slope fitted on the same roasts would count them twice.
        # The operator's reference keeps its own first crack: a slope fitted on
        # the cohort would replace it with the cohort's.
        if (fc_source.key == _SRC_LEARNED and not (history and history.get("operator_reference"))
                and _fc_regression_slope is not None
                and _fc_regression_offset is not None and _charge_in_regression_range):
            fc_bt_adjusted = round(_fc_regression_slope * _charge_temperature + _fc_regression_offset, 1)
            if 175.0 <= fc_bt_adjusted <= 212.0:
                _logd.info(f"RoastPlan: FC regression adjustment: charge {_charge_temperature:.1f}°C "
                           f"→ FC {fc_bt:.1f}°C → {fc_bt_adjusted}°C (slope={_fc_regression_slope:.4f})")
                fc_bt = fc_bt_adjusted
        elif not fc_source.is_grid:
            _logd.info(
                f"RoastPlan: FC from history {fc_bt:.1f}°C [{fc_source}] "
                f"(grid chain was {_fc_grid:.1f}°C)")

        # calculate delta temp (e.g. maillard) diff between adjusted FC and DRY END
        ma_bt_temperature = fc_bt - dry_bt_temperature

        charge_bt_temperature: float = _charge.temperature_c
        if _tasting_lever == "charge_c":
            _before = charge_bt_temperature
            charge_bt_temperature += _tasting["delta"]
            _tasting_before_after = (_to_native(_before), _to_native(charge_bt_temperature))
        _soak_dcharge_c: float = _charge.soak_dcharge_c
        _soak_dheater: int = _charge.soak_dheater_pct

        # RoR scale for the OUTPUT BOUNDARY only — all internal RoR maths stay
        # in °C/min; displayed/exported RoR values are scaled once at the end.
        _ror_scale:float = 1.8 if _is_fahrenheit else 1.0  # °F/min = °C/min × 1.8

        # Expected RoR bands (industry reference, °C/min). These are NOT displayed
        # and do NOT shape the curve — they only serve as validation/fallback bounds.
        # The geometry (grid temps/times) is the single source of truth; the
        # actual maillard/dev RoR are derived from it below.
        ror_maillard_expected = 8.0 + (16.0 - 8.0) * agtron_ratio
        dev_ror_expected      = 4.0 + (6.0 - 4.0) * agtron_ratio

        # DTR is not a target here: development duration is set below from the
        # professional absolute-time band, and the ratio is only ever reported as
        # a consequence — see dtr_achieved further down. roast_constraints.dtr_pct
        # is kept as a reference window for that sanity check only, never a driver.

        # ── Phase timings anchored on TOTAL ──────────────────────────────────
        # Base durations extracted to _base_phase_durations — see that method
        # for the doctrine comments on the split.
        total_time_min, dry_time_min, dev_time_min = self._base_phase_durations(
            roast_constraints=roast_constraints, structure=_structure)
        ## Destination : le seul endroit où elle agit. `dev_time_min` est un
        ## INTRANT de l'enveloppe (arbitrage 2026-08-04 : le développement garde
        ## sa durée, c'est son ΔT qui se déduit), donc le décalage se propage
        ## seul jusqu'à la température de largage et à la cible de perte de masse.
        _dest_bonus_min: float = (_DEV_DESTINATION_BONUS_SEC[self.roast_destination] / 60.0)
        if _dest_bonus_min > 0.0:
            dev_time_min += _dest_bonus_min
            total_time_min += _dest_bonus_min
            _logd.info(f"RoastPlan: destination {self.roast_destination} "
                       f"+{_dest_bonus_min * 60.0:.0f}s of development")
        if _tasting_lever == "development_s":
            _before = dev_time_min * 60.0
            dev_time_min += _tasting["delta"] / 60.0
            total_time_min += _tasting["delta"] / 60.0
            _tasting_before_after = (_before, dev_time_min * 60.0)
        if _style_end is not None:
            total_time_min += _style_end["development_s"] / 60.0 - dev_time_min
            dev_time_min = _style_end["development_s"] / 60.0
        _grid_dry_time_min: float = dry_time_min

        heater_dry_base:float = roast_constraints.heater_cmfc[0]*100

        # ── Bean water: drying energy, first-crack momentum, Maillard body ──
        # The charge is not modulated here: it is driven from inside the charge
        # modulation, where bean properties belong.
        effect = self._green_moisture_effect(_moisture)
        dry_time_min += effect.d_dry_time_min
        heater_dry_base += effect.d_heater_dry_pct
        # d_airflow_pct is consumed by _resolve_airflow_extraction, which reads the
        # resolved water pair directly — see the call further down.

        # ── Ambient temperature: the beans start at ROOM temperature ────────
        # Applied here (not only as a charge nudge): 400 g × 1.7 J/g·K × 10 K
        # = 6.8 kJ ≈ 19 s of drying at the ~350 W this machine delivers to the
        # charge — a winter and a summer roast of the same coffee differ.
        if _ambient_measured_c is not None:
            _ambient_dry_min: float = (
                float(machine_value(ctx, "ambient_dry_min_per_10k")) * (20.0 - _ambient_measured_c) / 10.0
                * (charge_weight / float(machine_value(ctx, "ambient_dry_reference_g"))))
            dry_time_min += _ambient_dry_min
            _logd.debug(
                f"Ambient {_ambient_measured_c:.1f}°C on {charge_weight:.0f} g → "
                f"drying {_ambient_dry_min:+.2f} min")

        ## Notes qui appartiennent au PLAN, pas à l'historique : elles doivent
        ## sortir même sur un plan de grille pure, où `history` est None.
        _plan_notes: "list[str]" = []

        # ── Lot 4 : l'enveloppe de RoR contraint, les durées suivent ────────
        # Le TP est calculé ici (et non plus plus bas) parce que la durée de
        # séchage part de lui. Temps du TP : constante machine quand la
        # technologie en pose une, sinon la loi de masse historique.
        _tp_time_min: float = (_tech.tp_time_min if _tech.tp_time_min is not None
                               else max(0.75, min(1.5, 0.9 + charge_weight / 1500.0)))
        # ⚠️ Placeholder de tracé, pas une prévision (voir _tp_placeholder_c).
        # Même appel que la courbe, masse comprise : sans le terme de masse, le
        # séchage d'un petit lot partait 25 °C trop bas et gonflait le RoR
        # calculé — erreur qu'un écrêtage dans la bande idéale masquait ensuite
        # au lieu de la corriger.
        _tp_bt_c: float = self._tp_placeholder_c(
            charge_bt_temperature, charge_weight, _nominal_weight_g, self._tp_dip_line())

        _env_timing: "_EnvelopeTiming | None" = None
        _time_rule_used: bool = False
        _env_dev_delta_c: float = 0.0
        if _tech.ror_envelope is not None:
            ## Cible de RoR au drop de la technologie, interpolée sur le niveau —
            ## c'est vers elle que la pente descend pendant le développement.
            _env_drop_ror: float = (_tech.ror_at_drop_dark
                                    + (_tech.ror_at_drop_light - _tech.ror_at_drop_dark)
                                    * agtron_ratio)
            _rule = self._time_rule()
            if _rule is not None and _nominal_weight_g > 0.0:
                ## Le TEMPS drive le roast sur ce modèle de torréfacteur : la
                ## règle déclarée dans roasters.json fixe les durées, le RoR suit.
                _env_timing = self._time_rule_timing(
                    rule=_rule, envelope=_tech.ror_envelope,
                    load=charge_weight / _nominal_weight_g, tp_time_min=_tp_time_min,
                    tp_bt_c=_tp_bt_c, dry_bt_c=dry_bt_temperature, fc_bt_c=fc_bt,
                    dev_time_min=dev_time_min, drop_ror_c=_env_drop_ror,
                    # L'ancre est ajustée sur des roasts réels : l'eau du grain y
                    # est déjà ; seule l'ambiante (référence 20 °C) s'ajoute.
                    dry_correction_min=(dry_time_min - _grid_dry_time_min
                                        - effect.d_dry_time_min),
                    dry_floor_min=self._dry_floor_min(
                        charge_weight, _nominal_weight_g, _dev_inertia),
                    pace=self._adopted_pace(history))
                _time_rule_used = _env_timing is not None
                if not _time_rule_used:
                    _logd.info("RoastPlan: time rule leaves no Maillard — "
                               "durations from the RoR envelope")
            if _env_timing is None:
                _env_timing = self._envelope_timing(
                    envelope=_tech.ror_envelope, tp_time_min=_tp_time_min,
                    tp_bt_c=_tp_bt_c, dry_bt_c=dry_bt_temperature, fc_bt_c=fc_bt,
                    dev_time_min=dev_time_min, drop_ror_c=_env_drop_ror,
                    # Les corrections eau/ambiante restent : elles sont physiques et
                    # s'ajoutent à la durée déduite, elles ne la remplacent pas.
                    dry_correction_min=dry_time_min - _grid_dry_time_min,
                    dry_floor_min=self._dry_floor_min(
                        charge_weight, _nominal_weight_g, _dev_inertia))
            _env_dev_delta_c = _env_timing.dev_delta_c
            if _env_timing.dry_bt_shift_c > 0.0:
                ## Sécher plus longtemps à la même pente, c'est arriver plus haut :
                ## le DRY END suit la durée, et le span Maillard s'en déduit.
                dry_bt_temperature += _env_timing.dry_bt_shift_c
                ma_bt_temperature = fc_bt - dry_bt_temperature
                _logd.info(
                    f"RoastPlan: dry end raised {_env_timing.dry_bt_shift_c:.1f}°C to "
                    f"{dry_bt_temperature:.1f}°C — a floored drying arrives higher, "
                    f"and the rate of rise has to keep falling into Maillard")
            dry_time_min = _env_timing.dry_time_min
            total_time_min = dry_time_min + _env_timing.maillard_time_min + dev_time_min
            _logd.info(
                f"RoastPlan: envelope timing dry={dry_time_min:.2f}min "
                f"maillard={_env_timing.maillard_time_min:.2f}min "
                f"(RoR {_env_timing.dry_ror_c:.1f} → {_env_timing.maillard_ror_c:.1f} °C/min)")
            if _env_timing.maillard_compressed:
                ## Le mouvement de RoR exigé est LUI-MÊME la preuve : à cette
                ## masse le séchage est court, le Maillard doit donc être mené
                ## plus vif que l'enveloppe nominale pour ne pas le dépasser.
                _logd.info(
                    f"RoastPlan: maillard compressed to {_env_timing.maillard_time_min:.2f}min "
                    f"({_env_timing.maillard_ror_c:.1f}°C/min) — drying runs "
                    f"{_env_timing.dry_ror_c:.1f}°C/min at this batch size")
                _plan_notes.append(_tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Small batch: drying is short here, so Maillard is led at {0}°/min rather than the usual easing. Any slower and it would outlast drying, which this machine does not do.")).format(
                    f"{_env_timing.maillard_ror_c * (1.8 if _is_fahrenheit else 1.0):.0f}"))
            if _env_timing.drying_stretched:
                ## Le mouvement de RoR exigé est LUI-MÊME la preuve : sécher
                ## plus vite que le Maillard demanderait de tenir la pente haute
                ## puis de la casser. On rallonge le séchage et on le dit.
                _logd.warning(
                    f"RoastPlan: drying stretched to {dry_time_min:.2f}min — a "
                    f"shorter one would put Maillard above it; drying now runs at "
                    f"{_env_timing.dry_ror_c:.1f}°C/min against "
                    f"{_env_timing.maillard_ror_c:.1f} in Maillard")
                _plan_notes.append(_tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Drying is planned at {0}°/min rather than faster: any shorter and Maillard would outlast it, which this machine does not do. From the dry end the curve keeps easing, to {1}°/min across Maillard.")).format(
                    f"{_env_timing.dry_ror_c * (1.8 if _is_fahrenheit else 1.0):.0f}",
                    f"{_env_timing.maillard_ror_c * (1.8 if _is_fahrenheit else 1.0):.0f}"))
        elif dry_time_min < float(roast_constraints.drying_time[0]):
            # Floored on the BOTTOM of the style window, not on its middle:
            # flooring on the nominal duration would cancel the very shortening
            # a dry bean or a warm room earns. They may dry as fast as the style
            # allows, never faster.
            dry_time_min = float(roast_constraints.drying_time[0])

        # Fenêtres d'adoption de l'historique : autour de la valeur déduite de
        # l'enveloppe quand elle gouverne, autour de la grille de style sinon.
        # L'historique personnalise, il ne ramène pas la grille par la fenêtre.
        _ENV_WINDOW: float = 0.75
        _drying_band: "tuple[float, float]" = roast_constraints.drying_time
        _maillard_band: "tuple[float, float]" = roast_constraints.maillard_time
        if _env_timing is not None:
            _drying_band = (dry_time_min - _ENV_WINDOW, dry_time_min + _ENV_WINDOW)
            _maillard_band = (_env_timing.maillard_time_min - _ENV_WINDOW,
                              _env_timing.maillard_time_min + _ENV_WINDOW)

        # ── Cross-roast timing calibration + physical duration floors ───────
        # Extracted to _calibrate_and_floor_phase_durations (banc 2026-08-05) —
        # see that method for the calibration and floor doctrine comments, and
        # for why the floors must run after the calibration.
        _timing = self._calibrate_and_floor_phase_durations(
            dry_time_min=dry_time_min, total_time_min=total_time_min, dev_time_min=dev_time_min,
            drying_time_band=_drying_band,
            maillard_time_band=_maillard_band,
            t_dry_raw=history.get("timing_dry_min_learned") if history else None,
            t_fc_raw=history.get("timing_fc_min_learned") if history else None,
            t_n=int(history.get("timing_samples", 0) or 0) if history else 0,
            coherent_source=(_coherent_source if _coherent_ok else None),
            charge_weight_g=charge_weight, batch_optimal_g=_nominal_weight_g,
            thermal_inertia=_dev_inertia)
        dry_time_min      = _timing.dry_time_min
        maillard_time_min = _timing.maillard_time_min
        timing_source      = _timing.timing_source
        _cal_heater_dry    = _timing.cal_heater_dry_pct
        _cal_heater_mai    = _timing.cal_heater_mai_pct
        if _timing.notes and history is not None:
            history["actions"] = (history.get("actions") or []) + _timing.notes

        # ── Maillard body compensation for an over-dried bean ───────────────
        # Applied AFTER the calibration and its floors, because it is not a
        # duration correction — it is a FLAVOUR one, and it must not be eaten by
        # a floor that was computed for other reasons.
        # Less water means less steam, so the internal pressure that expands the
        # cell walls never builds; Hoos calls the result a flat, thin cup, and it
        # happens whatever the development is. His body lever is MAI duration —
        # longer Maillard makes the melanoidins that carry viscosity — so a dry
        # bean buys back with time what it cannot build with pressure.
        # One-sided: a wet bean already has the pressure and needs no help here.
        if effect.d_maillard_time_min:
            maillard_time_min += effect.d_maillard_time_min
            _logd.info(
                f"RoastPlan: Maillard {effect.d_maillard_time_min:+.2f} min — dry green "
                f"[{_moisture.label}] builds less internal pressure, body compensated by time")

        # determine DRY RoR peak (°C/min — scaled at the output boundary)
        ## Sous enveloppe, le pic post-TP est la première ancre — plus la loi
        ## « % brûleur ÷ 75 × 12 », qui sortait un pic SOUS la moyenne du
        ## séchage, ce qu'aucune courbe ne peut faire.
        _peak_ratio = getattr(ctx, "dry_ror_mean_to_peak", None) if ctx is not None else None
        dry_ror_peak:float = (_tech.ror_envelope[0] if _tech.ror_envelope is not None
                              else (heater_dry_base / 75.0 * _tech.dry_ror_peak_c
                                    if _tech.dry_ror_peak_follows_heater
                                    else _tech.dry_ror_peak_c))
        # Real post-TP dry-phase RoR: rise from the turning point to dry-end over
        # the active drying time. The old (charge - dry_end)/dry_time ignored the
        # post-charge dip and was not the drying RoR at all. Uses the machine TP
        # (placeholder de tracé) and the planned TP time (same model as the curve).
        # _tp_time_min et _tp_bt_c sont posés plus haut, avec l'enveloppe.

        # Typical post-TP reference only. The placeholder TP cannot
        # support an attainability calculation; live replanning uses the real TP.
        _peak_ror_reference_c = (ctx.peak_ror_reference_c if ctx is not None else 21.0)
        _peak_ror_note = ""  # temporary output compatibility; no ceiling warning

        _dry_active_min: float = max(0.5, dry_time_min - _tp_time_min)
        dry_ror_average: float = (dry_bt_temperature - _tp_bt_c) / _dry_active_min
        # Sous la règle de temps, le pic est une CONSÉQUENCE du séchage planifié
        # (rapport moyenne/pic mesuré sur ce modèle) ; l'enveloppe n'en est que le bas.
        if _time_rule_used and _peak_ratio:
            dry_ror_peak = max(dry_ror_peak, dry_ror_average / float(_peak_ratio))
        if _env_timing is None:
            # Align the dry RoR target to the CHARGE->DRY band so the plan target stays
            # consistent with the live phase classifier (no "on plan" reading as warn).
            # Band requested in °C — the internal frame; scaled at the output boundary.
            _dry_band_lo, _dry_band_hi = get_ror_ideal_band("drying", "C")
            dry_ror_average = max(_dry_band_lo, min(_dry_band_hi, dry_ror_average))
        # Sous enveloppe, le RoR imprimé reste celui qu'IMPLIQUE la durée
        # retenue : si un plancher ou l'historique a déplacé la durée, c'est la
        # durée qui gagne et le plan le dit — il n'écrête pas le chiffre pour
        # sauver les apparences.
        elif abs(dry_ror_average - _env_timing.dry_ror_c) > 2.0:
            _logd.warning(
                f"RoastPlan: retained drying {dry_time_min:.2f}min implies "
                f"{dry_ror_average:.1f}°C/min, envelope asks "
                f"{_env_timing.dry_ror_c:.1f} — the duration was moved after the envelope")

        # maillard_time_min set in the timing-calibration block above
        # (total - dry - dev by deduction, or learned from history when the
        # cohort allows it).
        # GEOMETRY-DERIVED maillard RoR: the real average slope the BT curve will
        # follow between the dry-end and FC anchors (internal °C; scaled at the
        # output boundary).
        ror_maillard:float = (ma_bt_temperature / maillard_time_min
                              if maillard_time_min > 0 else ror_maillard_expected)

        # dev_time_min set from the professional development-time band above
        # (absolute duration, not DTR-derived).

        # Calculate Final Total Time (drop_time_min) and FC Time (before constraints)
        drop_time_min:float = dry_time_min + maillard_time_min + dev_time_min
        # deduct first crack from other values
        fc_time_min:float = dry_time_min + maillard_time_min

        # phase share (%) for display — development share is a byproduct of the
        # retained durations, not a target.
        if drop_time_min > 0:
            dry_phase_percent:float = round((dry_time_min / drop_time_min) * 100.0,0)
            maillard_phase_percent:float = round((maillard_time_min / drop_time_min) * 100.0,0)
            dev_phase_percent:float = 100.0 - dry_phase_percent - maillard_phase_percent
        else:
            dry_phase_percent = 0.0
            maillard_phase_percent = 0.0
            dev_phase_percent = 0.0

        # DTR is the RESULT of the durations above, never their driver (owner
        # ruling 2026-08-04 — same doctrine as the rate of rise: settings are
        # the cause, observables are the consequence). roast_constraints.dtr_pct
        # is a reference window only, used here for a sanity note on the front
        # of the roast (drying + Maillard), not to steer development.
        dtr_achieved: float = (dev_time_min / drop_time_min) if drop_time_min > 0 else 0.0
        # A style's short finish is meant: its ratio says nothing of when first crack comes.
        if _style_end is None and not (roast_constraints.dtr_pct[0] <= dtr_achieved <= roast_constraints.dtr_pct[1]):
            _logd.warning(
                f"RoastPlan: development ratio {dtr_achieved*100:.1f}% falls outside "
                f"the usual window {roast_constraints.dtr_pct[0]*100:.0f}-"
                f"{roast_constraints.dtr_pct[1]*100:.0f}% for this roast level "
                f"(dev={dev_time_min:.2f}min, total={drop_time_min:.2f}min)."
            )
            if history is not None:
                _dtr_note = (_tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "The planned development ratio ({0}%) lands outside the usual window for this roast level ({1}-{2}%) — the roast reaches first crack later than the style expects."))
                    if dtr_achieved < roast_constraints.dtr_pct[0] else _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "The planned development ratio ({0}%) lands outside the usual window for this roast level ({1}-{2}%) — the roast reaches first crack earlier than the style expects.")))
                history["actions"] = (history.get("actions") or []) + [_dtr_note.format(
                    f"{dtr_achieved*100:.1f}", f"{roast_constraints.dtr_pct[0]*100:.0f}",
                    f"{roast_constraints.dtr_pct[1]*100:.0f}")]

        # drop_bt_temperature: scale within [drop_min, drop_max] using dev_thermal_inertia_factor.
        # High inertia (shop cast-iron drum, _dev_inertia→1.0) → upper range (keeps climbing);
        # fleet maximum is currently 0.7 (Santoker X3 / Hottop).
        # Fast response (radiant IR / fluid bed, _dev_inertia→0.0) → lower range (can plateau near FC).
        # Additional corrections: agtron offset (darker = higher drop) and thermal mass.
        # Bounded to ±6 °C: the raw term uses the band MIDPOINT, which for the off-scale
        # "Very Light" band (mid 115.5) reached -20 °C — unphysical, and only ever masked
        # by the grid clamp below. Keep this bounded grid geometry independent
        # from measured colour; no universal DROP/Agtron response is assumed.
        agtron_offset: float = _clamp(
            (_mean(agtron_target.agtron_range.min_value, agtron_target.agtron_range.max_value) - 65) * -0.4,
            -6.0, 6.0,
        )
        thermal_offset: float = (ctx.thermal_mass_index - 0.5) * -2.0 if ctx and ctx.thermal_mass_index > 0.5 else 0.0
        _drop_min = float(roast_constraints.drop_temp[0])
        _drop_max = float(roast_constraints.drop_temp[1])
        drop_bt_temperature = (
            _drop_min + (_drop_max - _drop_min) * _dev_inertia
            + agtron_offset + thermal_offset
        )
        # clamp to grid bounds after all adjustments
        drop_bt_temperature = _clamp(drop_bt_temperature, _drop_min, _drop_max)

        # ── Learned drop, FC→DROP coherence, and drop/dev RoR — extracted to
        # _resolve_drop_and_dev_ror (banc 2026-08-05), see that method for the
        # doctrine comments (learned-colour adoption, the coherence rebuild,
        # and the RoR floors).
        _drop = self._resolve_drop_and_dev_ror(
            drop_bt_temperature=drop_bt_temperature, drop_min=_drop_min, drop_max=_drop_max,
            drop_learned_c=(history.get("drop_bt_learned_c") if history else None),
            drop_samples=(int(history.get("drop_bt_samples", 0) or 0) if history else 0),
            coherent_source=(_coherent_source if _coherent_ok else None),
            drop_ror_learned_c=(history.get("drop_ror_learned_c") if history else None),
            drop_ror_samples=(int(history.get("drop_ror_samples", 0) or 0) if history else 0),
            fc_bt=fc_bt, dev_time_min=dev_time_min,
            dev_ror_expected=dev_ror_expected, agtron_ratio=agtron_ratio,
            charge_weight=charge_weight, density=density, moisture_pct=humidity or 0.0,
            nominal_weight_g=_nominal_weight_g, heat_retention=_heat_retention_idx,
            tech=_tech,
            env_dev_delta_c=(_env_dev_delta_c if _env_timing is not None else None),
            env_fc_entry_ror_c=(_env_timing.fc_entry_ror_c if _env_timing is not None else None))
        drop_bt_temperature = _drop.drop_bt_temperature
        drop_source = _drop.drop_source
        dev_ror = _drop.dev_ror
        if _tasting_lever == "drop_c":
            _before = drop_bt_temperature
            drop_bt_temperature += _tasting["delta"]
            if dev_time_min > 0:
                dev_ror += _tasting["delta"] / dev_time_min
            _tasting_before_after = (_to_native(_before), _to_native(drop_bt_temperature))
        drop_ror = _drop.drop_ror
        drop_ror_source = _drop.drop_ror_source
        if _drop.notes:
            _plan_notes += _drop.notes
        if _style_end is not None:
            drop_bt_temperature = fc_bt + float(_style_end["drop_above_fc_c"])
            dev_ror = float(_style_end["drop_above_fc_c"]) / dev_time_min
            drop_ror = min(drop_ror, max(0.3, dev_ror - 0.3))

        # Le TP annoncé est celui que la courbe DESSINE — un seul modèle.
        # Il y avait ici un second calcul indépendant, `charge − 30 × (1,5 −
        # inertie) − masse/50`, qui publiait « Estimated TP » : mesuré sur les
        # 94 roasts du corpus le 2026-08-11, il se trompait de **+43 °C en
        # moyenne** (annonçait ~147 °C là où la machine descend à 96) et
        # contredisait de ~50 °C la courbe imprimée juste à côté.
        tp_temperature: float = _tp_bt_c

        # ── Drum Speed — extracted to _resolve_drum_speed (banc 2026-08-05),
        # see that method for the doctrine comments (SETUP-only value, held
        # for all three phases, per-machine RPM range and step rounding).
        _drum_variable:bool = ctx.drum_variable_speed if ctx is not None else True
        _drum = self._resolve_drum_speed(
            charge_weight=charge_weight, density=density,
            batch_optimal_g=(ctx.batch_optimal_g if ctx else 375.0),
            drum_variable_speed=_drum_variable,
            drum_min_setting=(ctx.drum_min_setting if ctx is not None else 0.0),
            drum_step_rpm=(ctx.drum_step_rpm if ctx is not None else 1.0),
            drum_min_rpm=(ctx.drum_min_rpm if ctx is not None else 34.0),
            drum_max_rpm=(ctx.drum_max_rpm if ctx is not None else 68.0))
        drum_speed_pct: list[str] = _drum.drum_speed_pct

        # Heater ceiling: hardware limit, not a style choice — some elements
        # (e.g. the Skywalker V2's FIR/NIR emitter) degrade above a
        # machine-specific power fraction, so the upper clamp bound is read
        # from the roaster context instead of a fixed 100.0.
        _heater_max_pct: float = ctx.heater_max_pct if ctx is not None else 100.0

        # ── Burner setpoints (grid/learned dry/Maillard/dev/pre-FC, Maillard
        # energy floor) — extracted to _resolve_burner_setpoints (banc
        # 2026-08-05), see that method for the doctrine comments (process/
        # humidity grid base, learned heater profile adoption policy, the
        # Maillard energy floor, and the learned pre-FC setpoint).
        ## Cohorte : même process, même gabarit de lot, toutes origines (lot 5).
        _cohort_dry, _cohort_n = (None, 0) if _style is not None else self._cohort_charge_burner(
            process_type=process_type, charge_weight_g=charge_weight)
        _burner = self._resolve_burner_setpoints(
            moisture=_moisture, structure=_structure,
            moisture_fc_heater_pct=effect.d_heater_fc_pct,
            is_light_roast=is_light_roast, tech=_tech,
            agtron_mean=agtron_mean, process_type_lower=process_type_lower,
            process_type=process_type,
            bean_varieties=bean.varieties or "", bean_country=bean.country or "",
            ambient_temp_c=_ambient_measured_c,
            roast_constraints=roast_constraints,
            cal_heater_dry_pct=_cal_heater_dry, cal_heater_mai_pct=_cal_heater_mai,
            soak_dheater_pct=_soak_dheater, heater_max_pct=_heater_max_pct,
            dev_heater_max_pct=(ctx.dev_heater_max_pct if ctx is not None else 100.0),
            heater_resolution_pct=(ctx.heater_resolution_pct if ctx is not None else 1.0),
            heater_samples=(int(history.get("heater_samples", 0) or 0) if history else 0),
            heater_dry_learned=(history.get("heater_dry_learned") if history else None),
            heater_mai_learned=(history.get("heater_mai_learned") if history else None),
            heater_dev_learned=(history.get("heater_dev_learned") if history else None),
            heater_fc_learned=(history.get("heater_fc_learned") if history else None),
            heater_fc_samples=(int(history.get("heater_fc_samples", 0) or 0) if history else 0),
            coherent_source=(_coherent_source if _coherent_ok else None),
            cohort_dry_learned=_cohort_dry, cohort_samples=_cohort_n,
            pressure_k=_pressure_k)
        heater_dry = _burner.heater_dry
        heater_maillard = _burner.heater_maillard
        heater_dev = _burner.heater_dev
        heater_pre_fc = _burner.heater_pre_fc
        if _tasting_lever.startswith("burner_"):
            heater_dry, heater_maillard, heater_pre_fc, _tasting_before_after = _apply_burner_notch(
                _tasting_lever, _tasting["delta"], heater_dry=heater_dry, heater_maillard=heater_maillard,
                heater_pre_fc=heater_pre_fc, floor_pct=_tech.burner_floor_pct,
                heater_max_pct=_burner.heater_max_pct,
                dev_heater_max_pct=(ctx.dev_heater_max_pct if ctx is not None else 100.0))
        heater_tp = _burner.heater_tp
        heater_source = _burner.heater_source
        heater_fc_source = _burner.heater_fc_source
        _floor = _burner.floor
        _heater_max_pct = _burner.heater_max_pct
        _h_dev_free = _burner.dev_free_pct
        if _style is not None:
            heater_dry = heater_tp = float(_style["start"]["burner"])
            _soak_dheater = 0   # the style's start is set: a hot drum lowers the charge only, and the plan says so
        elif _burner.notes:
            _plan_notes += _burner.notes
        if history and history.get("fc_burner_tried") is not None:
            _plan_notes.append(_tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "Burner before first crack {0}%: learned from the RoR fall of past roasts of this coffee"
            )).format(f"{_burner.heater_pre_fc:.0f}"))

        ## Garde-fou du temps de TP : la constante machine vaut à 70-80 % de
        ## brûleur de charge (vérifiée sur 91 roasts, tous dans cette fenêtre).
        ## Sous ce feu la machine repart moins vite, le TP recule, et toutes les
        ## durées qui en découlent avec lui. On le dit — on ne l'extrapole pas.
        if (_tech.tp_time_min is not None
                and heater_dry < _tech.tp_time_heater_pct - 0.5):
            _logd.warning(
                f"RoastPlan: drying burner {heater_dry:.0f}% is below the "
                f"{_tech.tp_time_heater_pct:.0f}% the {_tp_time_min:.2f}min turning "
                f"point was verified at — the real TP will come later")
            _plan_notes.append(_tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "The plan holds {0}% through drying, under the {1}% its turning-point timing was measured at: expect the turning point, and everything after it, a little later than printed.")).format(
                f"{heater_dry:.0f}", f"{_tech.tp_time_heater_pct:.0f}"))

        # ── Anticipated heater ramp (BT-anchored pre-FC anchor, Dev Ramp
        # coherence), learned pre-dry-end anti-flick gesture, and the built
        # heater ramp — extracted to _resolve_heater_ramp (banc 2026-08-05),
        # see that method for the doctrine comments (why the pre-FC anchor
        # is defined outside the heater-only block, the Maillard-floor
        # coherence with the Dev Ramp, and the learned pre-dry-end descent
        # policy).
        _heater_res: float = ctx.heater_resolution_pct if ctx is not None else 1.0
        _has_heater: bool  = bool(ctx.has_heater_control) if ctx is not None else True
        _ramp = self._resolve_heater_ramp(
            dry_bt_temperature=dry_bt_temperature, fc_bt=fc_bt,
            maillard_time_min=maillard_time_min, dev_inertia=_dev_inertia,
            tp_bt_c=_tp_bt_c, dry_ror_average=dry_ror_average,
            to_native=_to_native,
            heater_dry=heater_dry, heater_maillard=heater_maillard, heater_dev=heater_dev,
            heater_pre_fc=heater_pre_fc, dev_free_pct=_h_dev_free,
            floor=None, heater_max_pct=_heater_max_pct,
            burner_floor_pct=_tech.burner_floor_pct,
            heater_resolution_pct=_heater_res, has_heater_control=_has_heater,
            heater_de_learned=(history.get("heater_de_learned") if history else None),
            heater_de_samples=(int(history.get("heater_de_samples", 0) or 0) if history else 0),
            pre_de_descent_samples=(int(history.get("pre_de_descent_samples", 0) or 0) if history else 0),
            pre_de_lead_learned=(history.get("pre_de_lead_learned") if history else None),
            pre_de_step_learned=(history.get("pre_de_step_learned") if history else None))
        heater_pre_fc = _ramp.heater_pre_fc
        heater_dev = _ramp.heater_dev
        heater = _ramp.heater
        heater_ramp = _ramp.heater_ramp
        fc_anticipation_sec = _ramp.fc_anticipation_sec
        _pre_fc_c = _ramp.pre_fc_c
        heater_pre_de = _ramp.heater_pre_de
        _pre_de_active = _ramp.pre_de_active
        _de_lead_sec = _ramp.de_lead_sec
        _de_step_pct = _ramp.de_step_pct
        if _ramp.notes and history is not None:
            history["actions"] = (history.get("actions") or []) + _ramp.notes
        # Informational machine guidance only; development is excluded.
        _heater_authority = _heater_authority_notes(
            [heater_dry, heater_maillard, heater_pre_fc]
            + [float(step["heater"]) for step in heater_ramp if step.get("heater") is not None],
            (ctx.heater_support_threshold_pct if ctx is not None else None),
            (ctx.heater_caution_pct if ctx is not None else None),
            (ctx.display_name if ctx is not None else ""))

        # ── Airflow, extraction and their two ramps — extracted to
        # _resolve_airflow_extraction (banc 2026-08-05), see that method for
        # the doctrine comments (airflow-dependency-scaled base, the
        # Maillard Air Ramp opening ~40% of the total rise, and the
        # Development Ramp's burner-hold/air-support coupling).
        _airflow_ext = self._resolve_airflow_extraction(
            airwave_present=self._airwave_present,
            extractor_by_phase=machine_value(ctx, "extractor_by_phase"),
            airflow_dependency_index=_airflow_dep_idx, aw=_aw, tech=_tech,
            inlet_air_mode=(getattr(ctx, "inlet_air_mode", "push") if ctx is not None else "push"),
            airflow_resolution_pct=(ctx.airflow_resolution_pct if ctx else 5.0),
            dry_bt_temperature=dry_bt_temperature, fc_bt=fc_bt, pre_fc_c=_pre_fc_c,
            drop_bt_temperature=drop_bt_temperature, to_native=_to_native,
            heater_pre_fc=heater_pre_fc, heater_dev=heater_dev,
            has_heater_control=_has_heater, heater_resolution_pct=_heater_res,
            heater_max_pct=_heater_max_pct, dev_time_min=dev_time_min,
            dev_trajectory_learned=(history.get("dev_trajectory_learned") if history else None),
            dev_traj_samples=(int(history.get("dev_traj_samples", 0) or 0) if history else 0),
            airflow_dry_learned=(history.get("airflow_dry_learned") if history else None),
            airflow_mai_learned=(history.get("airflow_mai_learned") if history else None),
            airflow_dev_learned=(history.get("airflow_dev_learned") if history else None),
            airflow_samples=(int(history.get("airflow_samples", 0) or 0) if history else 0),
            coherent_source=(_coherent_source if _coherent_ok else None),
            pressure_k=_pressure_k)
        airflow = _airflow_ext.airflow
        extraction = _airflow_ext.extraction
        airwave_mode = _airflow_ext.airwave_mode
        air_ramp = _airflow_ext.air_ramp
        _dev_ramp = _airflow_ext.dev_ramp
        _dev_ramp_source = _airflow_ext.dev_ramp_source
        # The phase-entry summary must match the last development
        # heater target, including a learned development trajectory.
        _dev_heater_steps = [step["heater"] for step in _dev_ramp if "heater" in step]
        if _dev_heater_steps:
            heater_dev = float(_dev_heater_steps[-1])
            heater[2] = f"{heater_dev:.0f}%"

        _style_levers: dict[str, Any] = {}
        if _style is not None:
            _style_levers = style_levers(
                _style, tp_c=_tp_bt_c, dry_c=dry_bt_temperature, fc_c=fc_bt, drop_c=drop_bt_temperature,
                extractor=self._airwave_present, to_native=_to_native)
            heater_pre_fc = float(_style_levers["Heater Ramp"][-1]["heater"])
            _heater_authority = []   # worded for the plan's own burner, which the style replaced

        # Generate planned BT curve waypoints (PCHIP interpolation) ---
        # All anchors are °C (internal frame); the curve comes back °C-pure.
        bt_plan_curve = self.generate_bt_curve_waypoints(
            charge_temperature      = charge_bt_temperature,
            dry_temperature         =   dry_bt_temperature,
            fc_temperature          = fc_bt,
            drop_temperature        = drop_bt_temperature,
            dry_time_min         = dry_time_min,
            fc_time_min          = fc_time_min,
            drop_time_min        = drop_time_min,
            charge_weight           = charge_weight,
            ror_maillard            = ror_maillard,
            ror_dev_avg             = dev_ror,
            drop_ror                = drop_ror,
            tp_time_min             = _tp_time_min,
        )

        # ── Vérification RoR du Maillard (banc 2026-08-05) ────────────────────
        # Étape strictement DIAGNOSTIQUE, extraite en méthode pure — voir
        # _verify_maillard_ror pour la doctrine complète (aucune durée n'est
        # jamais dérivée d'un RoR).
        # A style has already lowered the burner during drying: Maillard starts from its own first step.
        _mai_heater_from = (heater_dry if _style is None else
                            float(next(step["heater"] for step in _style["steps"]["mai"] if "heater" in step)))
        ror_fc_c, _mai_conflict, _mai_note = self._verify_maillard_ror(
            curve=bt_plan_curve, dry_time_min=dry_time_min,
            maillard_time_min=maillard_time_min, ma_bt_temperature=ma_bt_temperature,
            ror_maillard=ror_maillard, heater_dry=_mai_heater_from, heater_pre_fc=heater_pre_fc,
            ror_scale=_ror_scale, mode=self.mode,
            decay_k=(float(ctx.maillard_ror_decay) if ctx is not None else 2.0),
            env_fc_entry_ror_c=(_env_timing.fc_entry_ror_c if _env_timing is not None else None))
        if _mai_note and history is not None:
            history["actions"] = (history.get("actions") or []) + [_mai_note]

        # ── Confiance du plan & seuils adaptatifs, note heat-soak — extracted
        # to _resolve_plan_confidence (banc 2026-08-05), see that method for
        # the doctrine comments (design validé 2026-07-04).
        _plan_conf = self._resolve_plan_confidence(
            fc_source=fc_source, timing_source=timing_source, drop_source=drop_source,
            fc_bt_mad_c=(history.get("fc_bt_mad_c") if history else None),
            soak_dcharge_c=_soak_dcharge_c, soak_dheater_pct=_soak_dheater,
            minutes_since_last_drop=minutes_since_last_drop, ror_scale=_ror_scale)
        _conf_level = _plan_conf.level
        _tol_factor = _plan_conf.tol_factor
        _conf_display = _plan_conf.display
        _soak_note = _plan_conf.soak_note

        # ── Replan context (°C machine state) ────────────────────────────────
        # Everything replan_from_milestone needs to re-anchor the remaining
        # curve mid-roast without re-running the history/grid analysis.
        # Captured BEFORE the output boundary so the anchors stay °C-pure
        # (doctrine: °C internal everywhere, single conversion at the edge).
        _replan_ctx: dict[str, Any] = {
            "unit_f":          _is_fahrenheit,
            "anchors_c":       [dict(_wp) for _wp in bt_plan_curve["waypoints"]],
            "ror_maillard_c":  ror_maillard,
            # pente du séchage — convertit les 30 s de tenue du feu en BT au replan
            "dry_ror_c":       dry_ror_average,
            "dev_ror_c":       dev_ror,
            "drop_ror_c":      drop_ror,
            "dev_window_min":  (float(roast_constraints.development_time[0]),
                                float(roast_constraints.development_time[1])),
            "dev_time_min":    float(dev_time_min),   # post-FC duration held by the re-fit (owner ruling 2026-08-04)
            # the Maillard window the plan itself was drawn with: the envelope's under the roaster's
            # time rule, the style grid's otherwise (audit 2026-11-21, P3-05)
            "mai_window_min":  (float(_maillard_band[0]), float(_maillard_band[1])),
            "fc_anticipation_sec": fc_anticipation_sec,
            "has_heater":      _has_heater,
            "heater_res":      _heater_res,
            "heater_max_pct":  _heater_max_pct,      # hardware ceiling — see Roaster.heater_max_pct
            "heater_dry_pct":  heater_dry,          # requis par l'escalier progressif au replan
            "heater_maillard_pct": heater_maillard,
            "heater_dev_pct":  heater_dev,
            "heater_pre_fc_pct": heater_pre_fc,     # item C : palier pre-FC (FC appris)
            # geste préventif anti-flick au DE — appris ; 0.0 = pas de geste
            "heater_pre_de_pct": (heater_pre_de if _pre_de_active else 0.0),
            "pre_de_lead_sec":  _de_lead_sec,
            "pre_de_step_pct":  _de_step_pct,
            "replans":         [],
        }
        if _style is not None:
            _replan_ctx |= {"style": _style, "style_end": _style_end, "extractor": self._airwave_present}

        # ── OUTPUT BOUNDARY (°F) ─────────────────────────────────────────────
        # Single conversion point: temperatures via _to_native, RoR ×1.8.
        # Consumers (assistant plan tracking, alarm factory, PDF, alog inject)
        # all read the plan in the Artisan display unit.
        if _is_fahrenheit:
            bt_plan_curve["bt_plan"]  = [round(fromCtoFstrict(v), 2) for v in bt_plan_curve["bt_plan"]]
            bt_plan_curve["ror_plan"] = [round(v * 1.8, 2) for v in bt_plan_curve["ror_plan"]]
            for _wp in bt_plan_curve["waypoints"]:
                _wp["bt"] = round(fromCtoFstrict(_wp["bt"]), 1)

        # history (uuid + quality + colour filtered) was computed early — see above.

        # Summary Output ---
        return  {
            "Bean Name": bean.name,
            "Weight": charge_weight,
            "Process Type": process_type,
            "Density": f"{density:.1f}",
            # Also the numeric input the weight-loss target reads back
            # (weight_loss_target_from_plan) — `or 0.0` because an unmeasured
            # lot carries None here and a format would raise.
            "Bean Humidity": f"{(humidity or 0.0):.1f}",
            "Water Activity Used": f"{bean.water_activity:.3f}" if bean.water_activity > 0.0 else "Not measured",
            "Ambient Temp": f"{_to_native(ambient_temp_c):.1f}",
            "Ambient Humidity": f"{ambient_humidity:.1f}",
            "Charge Temp":    f"{_to_native(charge_bt_temperature):.0f}",
            "End of Dry Temp": f"{_to_native(  dry_bt_temperature):.0f}",
            "First Crack Temp": f"{_to_native(fc_bt):.0f}",
            # ── Provenance ───────────────────────────────────────────────────
            # Two forms of the same fact, and the distinction is load-bearing.
            # The "... Source" entries are LABELS: operator-facing text, carrying
            # the sample count, printed by the PDF and free to be reworded.
            # "Source Keys" holds the stable machine tokens every piece of logic
            # must branch on. Matching display text is how the FC/charge
            # regression came to be gated on a condition that could never be
            # true — see _PlanSource.
            "FC Temp Source": fc_source.label,
            "Phase Timing Source": timing_source.label,
            "Drop Temp Source": drop_source.label,       # colour feedback
            "Heater Source": heater_source.label,        # per-phase burner
            "Heater FC Source": heater_fc_source.label,  # item C — palier pre-FC appris
            "Drop ROR Source": drop_ror_source.label,    # item A
            "Source Keys": {
                "fc":       fc_source.key,
                "timing":   timing_source.key,
                "drop":     drop_source.key,
                "drop_ror": drop_ror_source.key,
                "heater":   heater_source.key,
                "heater_fc": heater_fc_source.key,
                "dev_profile": _dev_ramp_source.key,
                "history_profile": (_coherent_source.key if _coherent_source else _SRC_GRID),
                "confidence": _conf_level,
            },
            "History Support": (_tr(QT_TRANSLATE_NOOP("tilauscope_roast_plan", "{0} harvest ({1} roasts) · {2}")).format(
                history["previous_harvest"]["crop"], history["previous_harvest"]["roasts"], _conf_display)
                if history and history.get("previous_harvest") else _conf_display),
            # The change the last roast's tasting made to this plan, or None.
            "Tasting Change": (dict(_tasting, before=_tasting_before_after[0], after=_tasting_before_after[1])
                               if _tasting and _tasting_before_after else None),
            # {crop, roasts, humidity} of the harvest whose calendar this plan inherits, or None.
            "Previous Harvest": (dict(history["previous_harvest"], reference_roast=self._described_reference(
                                     history["previous_harvest"].get("reference_roast"), 0.0))
                                 if history and history.get("previous_harvest") else None),
            # The coffee's reference roast and what the plan did with it, or None.
            "Reference Roast": (dict(self._described_reference(history["reference_roast"], charge_weight),
                                     tasting_change_skipped=_tasting_skipped,
                                     tasting_change_applied=bool(_tasting and history.get("operator_reference")))
                                if history and history.get("reference_roast") else None),
            "History Profile Source": (_coherent_source.label if _coherent_source else "grid"),
            # How many roasts of this coffee the representative profile rests on — 0 when none.
            "History Roasts": _coherent_n if _coherent_source else 0,
            "History Reference Roast": ((history.get("coherent_profile") or {}).get("id")
                                         if history else None),
            "Prediction Error Summary": (history.get("prediction_error_summary") or {}
                                         if history else {}),  # P2 out-of-sample MAE
            "Plan Confidence": _conf_level,  # temporary internal compatibility
            # Seuils adaptatifs : bandes RoR relatives (sans unité) pour le
            # coach, deltas BT (unité native) pour l'adhérence EOR.
            "Plan Tolerances": {
                "level":        _conf_level,
                "ror_rel_ok":   round(0.15 * _tol_factor, 3),
                "ror_rel_warn": round(0.30 * _tol_factor, 3),
                "adher_ok":     round(3.0 * _tol_factor * _ror_scale, 1),
                "adher_warn":   round(7.0 * _tol_factor * _ror_scale, 1),
            },
            "Drop Temp":      f"{_to_native(drop_bt_temperature):.0f}",
            "Dry Phase":self.format_time(dry_time_min),
            "Dry Phase %": f"{dry_phase_percent:.1f}",
            "Maillard Phase":self.format_time(maillard_time_min),
            "Maillard Phase %": f"{maillard_phase_percent:.1f}",
            "FC Time":self.format_time(fc_time_min),
            "Development Phase":self.format_time(dev_time_min),
            "Development Phase %": f"{dev_phase_percent:.1f}",
            # Numeric twin of "Development Phase", which is a M:SS string and
            # unparseable downstream. With "Bean Humidity" it is what the
            # weight-loss target is read back from.
            "Development Phase (min)": f"{dev_time_min:.2f}",
            # What the cultivar family moved on the charge, so the operator sees
            # the prior instead of being quietly steered by it. Empty = none read.
            "Charge Family": _charge.family_name,
            "Charge Family Delta": f"{_charge.family_delta_c:+.0f}",
            "Roast Destination": self.roast_destination,
            "Total Time":self.format_time(drop_time_min),
            "Drum Speed (%) (Dry|Mai|Dev)": f"{' | '.join(drum_speed_pct)}",
            "Heater (%) (Dry|Mai|Dev)": f"{' | '.join(heater)}",
            "Airflow (%) (Dry|Mai|Dev)": f"{' | '.join(airflow)}",
            "Extraction (%) (Dry|Mai|Dev)": f"{' | '.join(extraction)}",
            "AirWave Mode (Dry|Mai|Dev)": f"{' | '.join(airwave_mode)}",
            "Target DTR": f"{dtr_achieved * 100.0:.1f}", # Resulting DTR — consequence of the retained durations, not a target (owner ruling 2026-08-04)
            "ROR Dry End":         f"{dry_ror_average * _ror_scale:.0f}",
            "ROR Dry Peak":        f"{dry_ror_peak * _ror_scale:.0f}",
            "Target ROR Maillard": f"{ror_maillard * _ror_scale:.1f}",
            # Valeur d'ARRIVÉE du Maillard, déduite de la décroissance en
            # puissance k de la machine — la moyenne seule ne dit pas où on
            # atterrit, et c'est l'atterrissage qui décide du FC.
            "Target ROR at FC": f"{ror_fc_c * _ror_scale:.1f}",
            "Maillard Conflict": _mai_conflict,   # "" | acceleration | crash | illegible
            ## Diagnostic seul : la courbe planifiée demande une pente que la
            ## machine ne tient pas. "" = rien à signaler. N'allonge PAS le
            ## séchage — voir le bloc _peak_ror_note pour pourquoi.
            "Peak ROR Warning": _peak_ror_note,
            "Target ROR Dev (Avg)": f"{dev_ror * _ror_scale:.1f}",
            "Target ROR at Drop":  f"{drop_ror * _ror_scale:.1f}",
            "Estimated TP":         f"{_to_native(tp_temperature):.0f}",
            "Heater at TP": f"{heater_tp:.0f}",
            # Anticipated Maillard→Dev heater steps, BT-triggered (native unit).
            # Consumed by TilauscopeAlarmFactory; empty when no heater control.
            "Heater Ramp": heater_ramp,
            "Dev Ramp": _dev_ramp,                     # trajectoire dev continue
            "Air Ramp": air_ramp,                      # montée airflow Maillard (mi-Mai→FC)
            "Dev Profile Source": _dev_ramp_source.label,  # learned (n=N) | default
            "FC Anticipation (s)": f"{fc_anticipation_sec:.0f}",
            "Target Agtron": target_roast_category, # Use the determined category
            # What the plan promises on the scale, so the roast can be validated
            # after the fact: the lot's water plus the dry matter the colour and
            # the development burn off.
            "Target Weight Loss": (
                f"{_wl_target.target:.1f}" if (_wl_target := weight_loss_target(
                    target_roast_category, moisture_pct=(humidity or 0.0),
                    dev_time_min=dev_time_min)) else "N/A"),
            # Point 8: surface roaster capability flags so the UI/alarm factory
            # can adapt their behaviour without importing roasters.py.
            "Roaster": ctx.display_name if ctx else "Unknown",
            "Preheat Profile Available": ctx.supports_preheat_profiles if ctx else False,
            "Profile Replay Available":  ctx.supports_profile_replay  if ctx else False,
            "Drum Variable Speed":        _drum_variable,
            "notes": history["notes"] if history else None,
            "actions": ((((history["actions"] or []) if history else [])
                         + _plan_notes
                         + _heater_authority
                         + ([_soak_note] if _soak_note else [])) or None),
            # Correction back-to-back appliquée (deltas en unité native) — None
            # au batch 1 / attente longue. Affichée par la page preheat.
            "Heat Soak": ({"dcharge": round(_soak_dcharge_c * _ror_scale, 1),
                           "dheater": _soak_dheater,
                           "mins": round(float(minutes_since_last_drop), 1)}
                          if (_soak_dcharge_c < 0.0 and minutes_since_last_drop is not None) else None),
            "bt_plan_curve": bt_plan_curve,          # PCHIP planned BT curve + waypoints
            "_replan_ctx": _replan_ctx,              # °C state consumed by replan_from_milestone
            "_airwave_present": "yes" if self._airwave_present else "no",   # Whether AirWave extraction control is available (for UI and alarm logic)
            # The style asked for: "used", or why the plan is the usual one ('machine' | 'levers' | 'weight' | 'level').
            **({"Roast Style": {"key": style, "status": _style_status}} if style else {}),
            **_style_levers,
        }, history["graph"] if history else None, history["crashes"] if history else None, history["flicks"] if history else None

    # ── Mid-roast re-anchoring (« plan vivant ») ─────────────────────────────
    #
    # Invariant: TEMPERATURES are targets (preserved), TIMES are predictions
    # (re-fitted). A real milestone replaces its planned anchor and the
    # remaining anchors are re-projected — the delay is ABSORBED (RoR targets
    # kept), never chased by compressing the remaining phases. Artisan alarms
    # injected at start are BT-keyed, so they stay valid without mutation;
    # only the guidance-side plan dict is rebuilt.

    _REPLAN_MILESTONES: Final = ("tp", "dry_end", "fc_start")

    @staticmethod
    def _fmt_signed_sec(delta_min: float) -> str:
        """+1.5 min → '+1:30' ; −0.4 → '−0:24' (shift vs the planned anchor)."""
        sign = "+" if delta_min >= 0 else "−"
        m, s = divmod(int(round(abs(delta_min) * 60.0)), 60)
        return f"{sign}{m}:{s:02d}"

    def _refit_development(self, ctx: dict, t_fc_min: float, fc_bt_c: float) -> "str | None":
        """
        Re-project the development segment from a (possibly re-anchored) FC.

        Owner ruling (2026-08-04): the post-FC DURATION is HELD — it is the
        one the plan was built with, not renegotiated to steer the DTR back
        inside a style band. First crack landing early or late shifts the
        whole tail in absolute time; the development rate of rise is the
        derived quantity, free to come out high or low. Mutates ctx
        anchors/RoRs in place (°C frame). Returns an operator-facing warning
        when the resulting dev RoR signals the front of the roast is off,
        never based on the DTR.
        """
        by_key = {a.get("key"): a for a in ctx["anchors_c"]}
        a_pre, a_drop = by_key["pre_drop"], by_key["drop"]
        drop_bt = float(a_drop["bt"])
        rise = drop_bt - fc_bt_c            # °C left to gain in development
        dev_ror_cur  = max(0.5, float(ctx["dev_ror_c"]))

        # Post-FC duration is HELD (owner ruling 2026-08-04). First crack landing
        # early or late shifts the whole tail in absolute time — that is accepted.
        # The development rate of rise is what gives, not the duration: steering the
        # duration to land the DTR inside a band was targeting a consequence.
        # repli mi-fenêtre pour les vieux dicts de plan sans la clé
        ## (mêmes vieux plans que le repli heater_max_pct ci-dessous).
        _w_lo, _w_hi = ctx["dev_window_min"]
        t_dev = float(ctx.get("dev_time_min", (_w_lo + _w_hi) * 0.5))
        dev_ror_new = rise / t_dev if t_dev > 0 else dev_ror_cur

        ctx["dev_ror_c"] = dev_ror_new
        # Drop RoR doctrine: capped at dev RoR − 0.3, collapsible floor.
        ctx["drop_ror_c"] = min(float(ctx["drop_ror_c"]), max(0.3, dev_ror_new - 0.3))

        t_drop = t_fc_min + t_dev
        a_drop["time_min"] = round(t_drop, 2)
        # Pre-drop anchor: same deceleration model as the initial curve.
        t_pre = t_drop - 0.5
        if t_pre <= t_fc_min + 0.1:
            t_pre = (t_fc_min + t_drop) / 2.0
        ror_pre_drop_mean = (dev_ror_new + float(ctx["drop_ror_c"])) * 0.5
        a_pre["time_min"] = round(t_pre, 2)
        a_pre["bt"]       = round(drop_bt - ror_pre_drop_mean * (t_drop - t_pre), 1)

        dtr_final = t_dev / t_drop * 100.0 if t_drop > 0 else 0.0
        if dev_ror_new < 0.5:
            return _tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "First crack landed hot relative to the drop target — only {0}°/min of rise "
                "left over the planned {1} of development (projected DTR {2}%). Watch for a flat "
                "or falling curve into drop.")).format(
                f"{dev_ror_new:.1f}", self.format_time(t_dev), f"{dtr_final:.1f}")
        if dev_ror_new > dev_ror_cur * 1.5:
            return _tr(QT_TRANSLATE_NOOP(
                "tilauscope_roast_plan",
                "First crack landed cold relative to the drop target — reaching it in the "
                "planned {0} of development now needs a steep {1}°/min climb (projected DTR "
                "{2}%). Watch for a rushed development.")).format(
                self.format_time(t_dev), f"{dev_ror_new:.1f}", f"{dtr_final:.1f}")
        return None

    def _build_heater_ramp_c(self, tp_bt_c: float, de_bt_c: float, fc_bt_c: float,
                             ror_maillard_c: float, fc_anticipation_sec: float,
                             heater_res: float, h_dry: float, h_mai: float,
                             h_pre_fc: float, to_native,
                             heater_max_pct: float = 100.0,
                             floor: "FloorProfile | None" = None,
                             dry_end_ror_c: float = 0.0,
                             pre_de_pct: float = 0.0,
                             pre_de_lead_sec: float = _HOLD_LEAD_SEC,
                             pre_de_step_pct: float = 5.0) -> "list[dict]":
        """Escalier heater PROGRESSIF ancré MI-PHASE (item C,
        Bench-Integration, décision Tilau 2026-07-12). Les valeurs apprises
        (h_dry, h_mai) sont échantillonnées au MILIEU de leur phase — l'ancien
        escalier les ancrait en DÉBUT de phase (h_mai dès le DRY END), soit une
        demi-phase trop bas trop tôt (défaut §10 confirmé par l'étude 2).
        Nouvelle géométrie, validée sur le gabarit mesuré (75 mi-DRY · 70 DRYe ·
        65 mi-MAI · 50 FC · 45 dev) :
          - h_dry TENU de la charge à ~75 % du séchage ;
          - descente en marches d'une résolution atteignant h_mai à MI-Maillard ;
          - puis vers h_pre_fc (feu au FC appris de l'historique, backup calcul
            du plan) atteint ~fc_anticipation s avant le FC.
        PARTAGÉ par la génération ET le replan (le plan vivant garde la forme).
        Toutes les entrées BT en montant → sécurité franchissement.

        `floor` (plancher de Maillard, tilauscope/bean_energy.py) borne chaque
        marche par le BAS entre le DRY END et le FC : les ancres sont déjà
        relevées par l'appelant, mais l'interpolation qui les relie peut encore
        passer sous la partie plate du plancher. Absent = aucune contrainte.

        `pre_de_pct` : geste PRÉVENTIF anti-flick au DRY END, quand l'historique
        montre que l'opérateur baisse le feu avant la fin du séchage. C'est SA
        valeur apprise, pas un pourcentage deviné — un flick au DE est un défaut
        de setup connu du grain, et le % qui le corrige lui appartient. Posé à
        `_HOLD_LEAD_SEC` du DE ; la descente repart de là. 0 = pas de geste."""
        ramp: list[dict] = []
        _step = max(1.0, float(heater_res))
        _tp_c = float(tp_bt_c)
        _de_c = float(de_bt_c)
        _lead_c = max(0.0, float(ror_maillard_c)) * float(fc_anticipation_sec) / 60.0
        _pre_fc_c = max(_de_c + 1.0, float(fc_bt_c) - _lead_c)
        # mi-Maillard en BT, gardé sous le palier pre-FC (ordre strict des ancres)
        _mid_mai_c = min((_de_c + float(fc_bt_c)) / 2.0, _pre_fc_c - 0.5)
        _h_tp  = round(float(h_dry) / _step) * _step
        _h_mid = round(float(h_mai) / _step) * _step
        _h_pfc = round(float(h_pre_fc) / _step) * _step
        # Feu de séchage TENU jusqu'à ~30 s du DRY END (doctrine Tilau : le feu au DE
        # vient du réglage initial, on n'y touche pas avant). Les 30 s sont converties
        # en BT par la pente MOYENNE du séchage (pas une constante), légèrement
        # surestimée donc on lâche ~1 °C trop tôt — dans le sens de l'anticipation.
        # Valeur apprise AU DRY END : point d'arrivée du séchage, pas un geste unique
        # — 4e point d'ancrage de l'escalier, entre la médiane de séchage et le mi-Maillard.
        _h_pre_de = round(float(pre_de_pct) / _step) * _step
        _pre_de_on = (pre_de_pct > 0.0 and _h_pre_de < _h_tp - 1e-6
                      and _h_pre_de >= _h_mid - 1e-6)
        _h_head = _h_pre_de if _pre_de_on else _h_tp
        # Rejeté quand la valeur apprise passe SOUS le plancher de Maillard : le
        # plancher ne peut que relever, donc il n'y a pas de creux à jouer.

        # L'avance apprise n'a de sens QUE si l'ancre apprise est retenue : sans
        # geste à jouer, reculer la tenue du feu la ferait descendre plus tôt
        # pour rien.
        _lead_sec = float(pre_de_lead_sec) if _pre_de_on else _HOLD_LEAD_SEC
        _dry_lead_c = max(0.0, float(dry_end_ror_c)) * _lead_sec / 60.0
        # Nombre de crans nécessaires pour rejoindre la valeur apprise au DE
        # sans dépasser la limite d'observabilité (un cran de 5 % par 30 s) :
        # la tenue démarre d'autant plus tôt que la baisse apprise est franche.
        # L'avance apprise EST la durée de la descente : plus besoin de la
        # déduire du nombre de crans. Repli doctrine quand rien n'est appris.
        _hold_c = (_de_c - _dry_lead_c if _dry_lead_c > 0.0
                   else _tp_c + 0.75 * max(0.0, _de_c - _tp_c))
        _hold_c = min(max(_hold_c, _tp_c + 0.1), _mid_mai_c - 0.5)

        def _floor_at(bt_c: float) -> float:
            # Le domaine du plancher court du DRY END au palier PRE-FC (pas au
            # FC) : sa fin de courbe, relâchée d'un cran, EST la baisse
            # anti-rebond qui se pose sur ce palier. Au-delà, la transition
            # exothermique n'est plus sous l'autorité du plancher.
            # AVANT le DRY END il vaut son niveau plat (at() borne la fraction) :
            # le couper à 0 ferait remonter la courbe effective d'un cran au DRY
            # END, et tout le placement des marches suppose une descente
            # monotone. Physiquement c'est le même énoncé — le feu ne descend pas
            # sous la demande du grain juste avant d'entrer en Maillard.
            if floor is None:
                return 0.0
            _mai_span = _pre_fc_c - _de_c
            if _mai_span <= 0.0:
                return floor.at(1.0)
            return floor.at((bt_c - _de_c) / _mai_span)

        def _pw(bt_c: float) -> float:
            if bt_c <= _hold_c:
                return _h_tp
            if _pre_de_on and bt_c <= _de_c:
                # segment de SÉCHAGE : rejoint la valeur apprise au DRY END
                f = (bt_c - _hold_c) / (_de_c - _hold_c) if _de_c > _hold_c else 1.0
                return _h_tp + (_h_head - _h_tp) * max(0.0, min(1.0, f))
            _from_c = _de_c if _pre_de_on else _hold_c
            if bt_c <= _mid_mai_c:
                f = (bt_c - _from_c) / (_mid_mai_c - _from_c) if _mid_mai_c > _from_c else 1.0
                return _h_head + (_h_mid - _h_head) * max(0.0, min(1.0, f))
            f = (bt_c - _mid_mai_c) / (_pre_fc_c - _mid_mai_c) if _pre_fc_c > _mid_mai_c else 1.0
            return _h_mid + (_h_pfc - _h_mid) * max(0.0, min(1.0, f))

        _span = _pre_fc_c - _tp_c
        _move = abs(_h_head - _h_tp) + abs(_h_mid - _h_head) + abs(_h_pfc - _h_mid)
        if _span <= 1.0 or _move < _step - 1e-6:
            return ramp
        if _h_tp >= _h_head >= _h_mid >= _h_pfc:
            # ── Émission PAR VALEUR (marches ≤ 5 %, étude 3) ──────────────────
            # L'ancien échantillonnage uniforme en BT plafonné à 12 entrées
            # produisait des marches de 6-10 % dans le segment raide de fin de
            # Maillard — le saut brutal que la rampe existe pour éviter. Chaque
            # palier est placé au BT où la descente linéaire atteint son seuil
            # d'arrondi (v + pas/2), comme l'Air Ramp : dense où c'est raide.
            #  Les marches sont placées sur la courbe EFFECTIVE
            # max(échelle, plancher) : chercher leur BT sur la seule échelle
            # linéaire puis relever la valeur au plancher les posait au mauvais
            # endroit — le dernier palier n'atteignait jamais h_pre_fc et laissait
            # un saut invisible au FC, là où la Dev Ramp reprend. Recherche
            # numérique : la courbe effective est monotone mais pas inversible.
            def _eff(bt_c: float) -> float:
                return max(_pw(bt_c), _floor_at(bt_c))
            _SCAN = 240
            def _first_bt(fn, target: float) -> float:
                # premier BT où fn passe sous target (fn décroissante)
                for _i in range(_SCAN + 1):
                    _b = _hold_c + (_pre_fc_c - _hold_c) * _i / _SCAN
                    if fn(_b) <= target:
                        return _b
                return _pre_fc_c
            _step_val = max(_step, min(5.0, _move))
            # Sur la descente APPRISE avant le DRY END, la granularité est celle
            # de la main de l'opérateur (1-3 %), pas le plafond d'observabilité.
            _step_head = max(_step, min(float(pre_de_step_pct), _step_val))
            _h_start = round(_eff(_hold_c) / _step) * _step
            _h_end   = max(_h_pfc, math.ceil(_floor_at(_pre_fc_c) / _step - 1e-9) * _step)
            _levels: list[float] = []
            _v = _h_start - (_step_head if _pre_de_on else _step_val)
            while _v > _h_end + 1e-6:
                _levels.append(_v)
                _v -= (_step_head if _pre_de_on and _v > _h_head - 1e-6 else _step_val)
            _levels.append(_h_end)
            _prev_h = _h_start   # le feu de séchage tient déjà cette valeur
            for _lv in _levels:
                # Seuil d'arrondi = MOITIÉ DE L'ÉCART RÉEL au palier précédent.
                # Le dernier palier (h_pre_fc / fin de plancher) n'est pas sur la
                # grille des _step_val : lui appliquer un demi-pas plein le posait
                # avant que la courbe n'ait commencé à y descendre — jusqu'à
                # l'annoncer pendant le SÉCHAGE.
                _gap = max(_step, _prev_h - _lv)
                _bt_i = _first_bt(_eff, _lv + _gap / 2.0)
                # L'anticipation est un confort (le brûleur a 25-45 s de lag),
                # PAS une licence pour passer sous le plancher : quand c'est le
                # plancher qui borne, la baisse tombe là où il la libère.
                if _floor_at(_bt_i) > _lv + 1e-9:
                    _bt_i = _first_bt(_floor_at, _lv)
                _bt_i = min(_pre_fc_c, max(_hold_c + 0.1, _bt_i))
                _h_i = max(0.0, min(heater_max_pct, round(_lv / _step) * _step))
                if _h_i >= _prev_h - 1e-6:
                    continue   # marche absorbée par le plancher : rien à annoncer
                if ramp and _bt_i <= ramp[-1]["bt_c"] + 1e-6:
                    _bt_i = ramp[-1]["bt_c"] + 0.5   # BT strictement croissants
                ramp.append({"bt_c": _bt_i, "heater": int(_h_i)})
                _prev_h = _h_i
            for _e in ramp:
                _e["bt"] = round(to_native(_e.pop("bt_c")), 1)
            return ramp
        # forme non monotone (dégénérée) : repli sur l'échantillonnage uniforme
        _n = int(max(1, min(12, round(_move / _step))))
        _prev_h = _h_tp
        for _i in range(1, _n + 1):
            _bt_i = _tp_c + _span * (_i / _n)
            _h_i = max(0.0, min(heater_max_pct, round(_pw(_bt_i) / _step) * _step))
            _h_i = min(heater_max_pct,
                       max(_h_i, math.ceil(_floor_at(_bt_i) / _step - 1e-9) * _step))
            if abs(_h_i - _prev_h) >= _step - 1e-6:   # a bougé d'≥ 1 pas
                ramp.append({"bt": round(to_native(_bt_i), 1), "heater": int(_h_i)})
                _prev_h = _h_i
        return ramp

    def replan_from_milestone(self, plan: dict, milestone: str,
                              t_actual_min: float, bt_actual_native: float) -> dict:
        """
        Re-anchor the planned BT curve on a real milestone (t, BT) and return
        a NEW plan dict — the input plan and its nested structures are never
        mutated (the assistant keeps the initial plan for the EOR report).

        milestone        : "tp" | "dry_end" | "fc_start"
        t_actual_min     : minutes since CHARGE
        bt_actual_native : BT at the milestone, in the plan's native unit

        Returns the input plan unchanged when the milestone is implausible
        (mis-marked event) or the replan context is missing (old plan dict).
        """
        try:
            src_ctx = plan.get("_replan_ctx") if plan else None
            if not src_ctx or milestone not in self._REPLAN_MILESTONES:
                return plan
            ctx    = copy.deepcopy(src_ctx)
            unit_f = bool(ctx.get("unit_f"))
            bt_c   = float(fromFtoCstrict(bt_actual_native)) if unit_f else float(bt_actual_native)
            t_min  = float(t_actual_min)
            _scale = 1.8 if unit_f else 1.0

            def _nat(v_c: float) -> float:
                return fromCtoFstrict(v_c) if unit_f else v_c

            anchors = ctx["anchors_c"]
            by_key  = {a.get("key"): a for a in anchors}
            a_charge, a_tp, a_dry = by_key.get("charge"), by_key.get("tp"), by_key.get("dry_end")
            a_fc, a_pre, a_drop   = by_key.get("fc_start"), by_key.get("pre_drop"), by_key.get("drop")
            if None in (a_charge, a_tp, a_dry, a_fc, a_pre, a_drop):
                return plan

            _old_dry_t, _old_fc_t = float(a_dry["time_min"]), float(a_fc["time_min"])
            warning: "str | None" = None

            if milestone == "tp":
                # Plausibility: inside a generous dip window, well before dry end.
                if not (0.4 <= t_min <= 2.5
                        and a_charge["bt"] * 0.35 <= bt_c <= a_charge["bt"] * 0.80
                        and t_min < float(a_dry["time_min"]) - 0.5):
                    _logd.info(f"replan[tp]: implausible anchor t={t_min:.2f}min bt={bt_c:.1f}°C — skipped")
                    return plan
                # Anchor swap only, no downstream propagation: the modeled TP
                # is replaced by the measured one so the live plan reference
                # (_plan_curve_ref) is valid from the first minute.
                a_tp["time_min"], a_tp["bt"] = round(t_min, 2), round(bt_c, 1)

            elif milestone == "dry_end":
                # Same plausibility gates as the history timing calibration.
                if not (2.5 <= t_min <= 8.0
                        and abs(bt_c - float(a_dry["bt"])) <= 20.0
                        and t_min > float(a_tp["time_min"]) + 0.25
                        and float(a_fc["bt"]) - bt_c >= 5.0):
                    _logd.info(f"replan[dry_end]: implausible anchor t={t_min:.2f}min bt={bt_c:.1f}°C — skipped")
                    return plan
                a_dry["time_min"], a_dry["bt"] = round(t_min, 2), round(bt_c, 1)
                # Absorb the shift: keep the Maillard RoR target and re-project
                # t_fc from it (never compress the remaining phases to chase
                # the original clock), clamped to the style window ± margin.
                ror_m = max(0.5, float(ctx["ror_maillard_c"]))
                t_mai = (float(a_fc["bt"]) - bt_c) / ror_m
                w_lo, w_hi = ctx["mai_window_min"]
                t_mai = min(max(t_mai, w_lo - 0.5), w_hi + 0.5)
                a_fc["time_min"] = round(t_min + t_mai, 2)
                ctx["ror_maillard_c"] = (float(a_fc["bt"]) - bt_c) / t_mai
                warning = self._refit_development(ctx, float(a_fc["time_min"]), float(a_fc["bt"]))

            else:  # fc_start
                # Plausibility: same 175–212 °C window as the FC learning gate,
                # and the drop target must still be meaningfully above.
                drop_c = float(a_drop["bt"])
                if ctx.get("style_end"):
                    # A style's short finish drops a set rise above first crack: a late crack takes the drop up with
                    # it. Never down: a crack marked too early must not bring AUTO's drop forward.
                    drop_c = max(drop_c, round(bt_c + float(ctx["style_end"]["drop_above_fc_c"]), 1))
                if not (175.0 <= bt_c <= 212.0
                        and float(a_dry["time_min"]) + 0.25 < t_min <= 25.0
                        and bt_c <= drop_c - 2.0):
                    _logd.info(f"replan[fc_start]: implausible anchor t={t_min:.2f}min bt={bt_c:.1f}°C — skipped")
                    return plan
                a_drop["bt"] = drop_c
                a_fc["time_min"], a_fc["bt"] = round(t_min, 2), round(bt_c, 1)
                warning = self._refit_development(ctx, t_min, bt_c)

            # Post-fit sanity: anchor times strictly increasing, and BT rising
            # monotonically after the TP (the assistant's inverse lookup in
            # _plan_curve_ref relies on it — PCHIP preserves anchor monotony).
            times = [float(a["time_min"]) for a in anchors]
            bts   = [float(a["bt"]) for a in anchors[1:]]   # tp .. drop
            if (any(t2 - t1 < 0.05 for t1, t2 in zip(times, times[1:]))
                    or any(b2 - b1 < 0.5 for b1, b2 in zip(bts, bts[1:]))):
                _logd.warning(f"replan[{milestone}]: non-monotonic anchors after re-fit — keeping current plan")
                return plan

            curve = self._build_pchip_curve([dict(a) for a in anchors])

            # Re-anchored phase durations (°C frame, minutes).
            t_dry, t_fc, t_drop = float(a_dry["time_min"]), float(a_fc["time_min"]), float(a_drop["time_min"])
            t_mai, t_dev = t_fc - t_dry, t_drop - t_fc
            dry_pct = round(t_dry / t_drop * 100.0, 0) if t_drop > 0 else 0.0
            mai_pct = round(t_mai / t_drop * 100.0, 0) if t_drop > 0 else 0.0
            dev_pct = 100.0 - dry_pct - mai_pct
            dtr_calc = (t_dev / t_drop * 100.0) if t_drop > 0 else 0.0

            # Heater ramp rebuilt avec le même escalier progressif TP→pre-FC que la
            # génération (helper partagé). Au replan « tp » (swap d'ancre seul) on n'y
            # touche pas : l'escalier initial est déjà correct.
            heater_ramp: list[dict] = []
            if milestone != "tp" and ctx.get("has_heater"):
                heater_ramp = self._build_heater_ramp_c(
                    float(a_tp["bt"]), float(a_dry["bt"]), float(a_fc["bt"]),
                    float(ctx["ror_maillard_c"]), float(ctx["fc_anticipation_sec"]),
                    float(ctx.get("heater_res", 1.0)),
                    float(ctx.get("heater_dry_pct", 0.0)),
                    float(ctx.get("heater_maillard_pct", 0.0)),
                    # item C : palier pre-FC (FC appris) ; repli dev
                    # pour les vieux dicts de plan sans la clé.
                    float(ctx.get("heater_pre_fc_pct",
                                  ctx.get("heater_dev_pct", 0.0))), _nat,
                    # hardware ceiling ; repli 100.0 pour les vieux
                    ## dicts de plan sans la clé (pas de ceiling connu).
                    heater_max_pct=float(ctx.get("heater_max_pct", 100.0)),
                    # pente de séchage : convertit les 30 s de tenue en BT ;
                    # absente des vieux dicts de plan → repli sur la fraction
                    dry_end_ror_c=float(ctx.get("dry_ror_c", 0.0) or 0.0),
                    # geste préventif appris ; absent des vieux plans → aucun
                    pre_de_pct=float(ctx.get("heater_pre_de_pct", 0.0) or 0.0),
                    pre_de_lead_sec=float(ctx.get("pre_de_lead_sec", _HOLD_LEAD_SEC)),
                    pre_de_step_pct=float(ctx.get("pre_de_step_pct", 5.0)),
                    # plancher de Maillard reconstruit depuis le ctx ;
                    ## absent des vieux dicts de plan → aucune contrainte.
                    floor=(FloorProfile(
                        level_pct=float(ctx["maillard_floor_pct"]),
                        release_fraction=float(ctx["maillard_floor_release"]))
                        if ctx.get("maillard_floor_pct") is not None else None))

            # Operator-facing note (shown once by the assistant coach line).
            if milestone == "tp":
                note = _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Plan re-anchored at TP ({0}° @ {1})")).format(
                    f"{_nat(bt_c):.0f}", self.format_time(t_min))
            elif milestone == "dry_end":
                note = _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Plan re-anchored at DRY END ({0} vs plan) — FC forecast {1}, projected DTR {2}%")).format(
                    self._fmt_signed_sec(t_min - _old_dry_t), self.format_time(t_fc), f"{dtr_calc:.1f}")
            else:
                note = _tr(QT_TRANSLATE_NOOP(
                    "tilauscope_roast_plan",
                    "Plan re-anchored at FC ({0} vs plan) — DROP forecast {1}, projected DTR {2}%")).format(
                    self._fmt_signed_sec(t_min - _old_fc_t), self.format_time(t_drop), f"{dtr_calc:.1f}")

            # ── OUTPUT BOUNDARY (°F) — same single conversion point as the
            # initial plan: the °F re-fitted plan is the exact conversion of
            # the °C one (test_f_mode invariant extends to replans).
            if unit_f:
                curve["bt_plan"]  = [round(fromCtoFstrict(v), 2) for v in curve["bt_plan"]]
                curve["ror_plan"] = [round(v * 1.8, 2) for v in curve["ror_plan"]]
                for _wp in curve["waypoints"]:
                    _wp["bt"] = round(fromCtoFstrict(_wp["bt"]), 1)

            ctx["replans"].append({"milestone": milestone,
                                   "t_min": round(t_min, 3),
                                   "bt_native": round(float(bt_actual_native), 2)})

            new_plan = dict(plan)   # shallow copy; every changed key is rebound to a fresh object
            new_plan["_replan_ctx"]          = ctx
            new_plan["bt_plan_curve"]        = curve
            new_plan["End of Dry Temp"]      = f"{_nat(float(a_dry['bt'])):.0f}"
            new_plan["First Crack Temp"]     = f"{_nat(float(a_fc['bt'])):.0f}"
            new_plan["Estimated TP"]         = f"{_nat(float(a_tp['bt'])):.0f}"
            new_plan["Dry Phase"]            = self.format_time(t_dry)
            new_plan["Dry Phase %"]          = f"{dry_pct:.1f}"
            new_plan["Maillard Phase"]       = self.format_time(t_mai)
            new_plan["Maillard Phase %"]     = f"{mai_pct:.1f}"
            new_plan["FC Time"]              = self.format_time(t_fc)
            new_plan["Development Phase"]    = self.format_time(t_dev)
            new_plan["Development Phase %"]  = f"{dev_pct:.1f}"
            new_plan["Total Time"]           = self.format_time(t_drop)
            new_plan["Target DTR"] = f"{dtr_calc:.1f}"  # resulting DTR, re-fitted at replan
            new_plan["Target ROR Maillard"]  = f"{float(ctx['ror_maillard_c']) * _scale:.1f}"
            new_plan["Target ROR Dev (Avg)"] = f"{float(ctx['dev_ror_c']) * _scale:.1f}"
            new_plan["Target ROR at Drop"]   = f"{float(ctx['drop_ror_c']) * _scale:.1f}"
            if milestone != "tp" and ctx.get("has_heater"):
                new_plan["Heater Ramp"] = heater_ramp   # préserve l'escalier au replan TP
            # Dev Ramp : les consignes de leviers apprises ne bougent
            # pas, mais leurs seuils BT suivent les ancres FC/DROP re-fittées
            # (chaque étage garde sa fraction "_f" ; même géométrie qu'à la
            # génération : fc → drop−3°).
            if plan.get("Dev Ramp"):
                _fc_c, _drop_c = float(a_fc["bt"]), float(a_drop["bt"])
                new_plan["Dev Ramp"] = [
                    {**_e, "bt": round(_nat(_fc_c + (_drop_c - 3.0 - _fc_c)
                                            * float(_e.get("_f", 0.5))), 1)}
                    for _e in plan["Dev Ramp"]]
            # Air Ramp (Maillard) : chaque palier garde sa fraction "_af"
            # (mi-Maillard→pre-FC) et son seuil BT suit les ancres re-fittées —
            # même traitement que le Dev Ramp, plus de re-répartition uniforme
            # qui déplaçait les paliers hors de leur place réelle.
            if plan.get("Air Ramp"):
                _mid_c = (float(a_dry["bt"]) + float(a_fc["bt"])) / 2.0
                _lead_c = max(0.0, float(ctx["ror_maillard_c"])) * float(ctx["fc_anticipation_sec"]) / 60.0
                _pfc_c = max(_mid_c + 1.0, float(a_fc["bt"]) - _lead_c)
                # Les crans d'approche du DRY END ("_ade", en °C sous le jalon)
                # suivent l'ancre DRY END, pas le cadre mi-Maillard→pre-FC.
                new_plan["Air Ramp"] = [
                    ({**_e, "bt": round(_nat(float(a_dry["bt"]) - float(_e["_ade"])), 1)}
                     if "_ade" in _e else
                     {**_e, "bt": round(_nat(_mid_c + (_pfc_c - _mid_c) * float(_e.get("_af", 0.5))), 1)})
                    for _e in plan["Air Ramp"]]
            if ctx.get("style"):
                new_plan["Drop Temp"] = f"{_nat(float(a_drop['bt'])):.0f}"
                new_plan.update(style_levers(
                    ctx["style"], tp_c=float(a_tp["bt"]), dry_c=float(a_dry["bt"]), fc_c=float(a_fc["bt"]),
                    drop_c=float(a_drop["bt"]), extractor=bool(ctx["extractor"]), to_native=_nat))
            new_plan["Replan Source"]  = f"{milestone}@{self.format_time(t_min)}"
            new_plan["Replan Note"]    = note
            new_plan["Replan Warning"] = warning

            _logd.info(f"replan[{milestone}]: t={t_min:.2f}min bt={bt_c:.1f}°C → "
                       f"fc={t_fc:.2f}min drop={t_drop:.2f}min dtr={dtr_calc:.1f}%"
                       + (f" [{warning}]" if warning else ""))
            return new_plan
        except Exception as e:  # pylint: disable=broad-except
            _logd.warning(f"replan[{milestone}] failed ({e}) — keeping current plan")
            return plan
