# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""BeanCave's words the desktop shows too (the coffees on the world map, tilauscope/beancave_map.py; the button that opens a tasting; the saved blends): the pages' words for the desktop's extractor (mobile/I18N-SPEC.md §3.1).

Never imported: pylupdate6 reads the marks, tools/l10n/mobile_export.py exports their translations for the
pages, and mobile/tests/test_i18n_guard.py keeps them in step with the pages.
"""


def QT_TRANSLATE_NOOP(context: str, text: str) -> tuple[str, str]:  # noqa: N802  (the name the tools look for)
    return context, text


WORDS = (
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Curve"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Turning point"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "My coffees on the world map"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "World"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "empty"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "All my coffees"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Where does your first coffee come from?"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "country"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "countries"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "in the cave"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "out of stock"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "No coffee from {0} yet"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Taste…"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Blends"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Blend 2 or 3 roasts"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Delete the blend"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "No blend matches"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "no colour"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "No blend yet"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Pick 2 or 3 roasts"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Make it again"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Rename the blend"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "How did it taste?"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Made once"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Made {0} times"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "The roasts could not be read"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "This blend could not be saved"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Delete this blend?"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Its tastings go with it. The roasts stay."),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "This blend could not be deleted"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Name of the blend"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Would you make it again?"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "What did you taste?"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Flavour wheel"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Notes"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "No roast left. Choose another one."),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "No roast on this device"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "The blends could not be read"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Search a blend, a coffee…"),
    QT_TRANSLATE_NOOP("tilauscope_beancave", "Name your blend"),
)
