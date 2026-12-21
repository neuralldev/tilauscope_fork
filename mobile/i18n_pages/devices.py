# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The roaster link check (check.js), in the first setup and Settings: the pages' words for the desktop's extractor (mobile/I18N-SPEC.md §3.1).

Never imported: pylupdate6 reads the marks, tools/l10n/mobile_export.py exports their translations for the
pages, and mobile/tests/test_i18n_guard.py keeps them in step with the pages.
"""


def QT_TRANSLATE_NOOP(context: str, text: str) -> tuple[str, str]:  # noqa: N802  (the name the tools look for)
    return context, text


WORDS = (
    QT_TRANSLATE_NOOP("tilauscope_devices", "The burner could not be confirmed off"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "The roaster did not answer in time, so TilauScope let go of it and sent nothing else. Switch the roaster off and on again, keep it close by, then try again."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "The roaster could not be reached"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "The roaster stopped answering"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "TilauScope let go of it. Keep it close by, then try again."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Roaster stopped"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "The test is over: burner, air and drum are off, the link is closed."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Cooling the last roast"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Burner off. The roaster cools the beans, then stops by itself."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Burner off"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Confirmed by the roaster. It stays off during the check."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Making sure the burner is off…"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Nothing else is sent before the burner is confirmed off."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Live from the roaster"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Last reading before the stop"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "TilauScope raises the air from {0} % to {1} % for {2} seconds, then stops the roaster."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "TilauScope raises the air to {0} % for {1} seconds, then stops the roaster."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Received by the roaster, heard by you."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Not heard. Check that the roaster is switched on, then test again."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "does not report the air"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "received"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Do you hear the fan speed up?"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Did you hear the fan speed up?"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "The roaster is still cooling the last roast"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "To roast back to back, start the next roast from the roast screen: the preheat starts from where the roaster is. Otherwise the check starts by itself once the roaster has stopped."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "The roaster answers"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Check the link"),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Temperatures arrive and the commands reach the machine. The roaster is stopped."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "TilauScope reads the temperatures, moves the air for {0} seconds, then stops the roaster."),
    QT_TRANSLATE_NOOP("tilauscope_devices", "Change"),
)
