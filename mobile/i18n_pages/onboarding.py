# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The first setup (setup.html): the pages' words for the desktop's extractor (mobile/I18N-SPEC.md §3.1).

Never imported: pylupdate6 reads the marks, tools/l10n/mobile_export.py exports their translations for the
pages, and mobile/tests/test_i18n_guard.py keeps them in step with the pages.
"""


def QT_TRANSLATE_NOOP(context: str, text: str) -> tuple[str, str]:  # noqa: N802  (the name the tools look for)
    return context, text


WORDS = (
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "First setup"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Check"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Signal"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "strong signal"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "medium signal"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "weak signal"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Which roaster do you use?"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "TilauScope talks to it over Bluetooth."),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "NOT AVAILABLE HERE YET"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Nothing is changed before the last step."),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Next ›"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Switch on your {0}"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Keep it close by. It appears here as soon as it is found."),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "FOUND NEARBY"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Still looking…"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Next connects to the roaster. Before anything else, TilauScope makes sure the burner is off."),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "‹ Back"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "You can link it later in Settings."),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Skip the check"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Your other devices"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Switch on the ones you use. Each one found nearby can be added."),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Found · {0}"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "Not found · switch it on to add it"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "ALSO NEARBY · RECOGNISED, NOT USED BY TILAUSCOPE"),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "You can add the others later in Settings."),
    QT_TRANSLATE_NOOP("tilauscope_onboarding", "✓ Finish"),
)
