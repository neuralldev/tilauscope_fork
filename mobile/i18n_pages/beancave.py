# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""BeanCave's words the desktop shows too (the coffees on the world map, tilauscope/beancave_map.py; the button that opens a tasting): the pages' words for the desktop's extractor (mobile/I18N-SPEC.md §3.1).

Never imported: pylupdate6 reads the marks, tools/l10n/mobile_export.py exports their translations for the
pages, and mobile/tests/test_i18n_guard.py keeps them in step with the pages.
"""


def QT_TRANSLATE_NOOP(context: str, text: str) -> tuple[str, str]:  # noqa: N802  (the name the tools look for)
    return context, text


WORDS = (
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
)
