"""Versioned pre-roast prediction snapshots: they live in the library shared with the tablet."""

import copy
import logging
import uuid
from typing import Any

from tilaucore.roast_plan_snapshot import *  # noqa: F403  pylint: disable=wildcard-import,unused-wildcard-import
from tilaucore.roast_plan_snapshot import from_setup

_log: logging.Logger = logging.getLogger(__name__)


def record_setup_forecast(aw: Any) -> None:
    """Give the roast that starts the forecast Roast Setup made for it, unless the assistant gave its own.

    Nothing after CHARGE, nor for another coffee than the one the plan was made for. Never raises.
    """
    try:
        qmc = aw.qmc
        forecast = getattr(aw, "_tilau_setup_forecast", None)
        recorded = getattr(qmc, "tilau_roast_plan_snapshot", None)
        if (forecast is None and recorded is None) or qmc.timeindex[0] >= 0 or (
                recorded is not None and not from_setup(recorded)):
            return
        from tilauscope.roast_coach import bean_uuid  # noqa: PLC0415
        # A START after a preheat stopped before CHARGE empties qmc.beans: the setup's own copy holds.
        coffee = bean_uuid(getattr(qmc, "beans", "") or getattr(aw, "_tilau_live_beans", ""))
        if not forecast or not coffee or coffee.lower() != forecast["bean_uuid"].lower():
            qmc.tilau_roast_plan_snapshot = None
            return
        if qmc.roastUUID is None:
            qmc.roastUUID = uuid.uuid4().hex
        qmc.tilau_roast_plan_snapshot = {**copy.deepcopy(forecast), "plan_id": qmc.roastUUID}
    except Exception:  # noqa: BLE001  pylint: disable=broad-except
        _log.exception("Roast Setup's forecast not recorded")
