# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The tablet's language (mobile/I18N-SPEC.md): the desktop's translations, exported from its .ts files
into `i18n/<code>.json` by tools/l10n/mobile_export.py and read here on both apps (pkgutil, as machine.py).

A file holds `pages` (English → translation, the words the pages show) and `contexts` (context → English →
translation, what this core and tilaucore translate). A language with no file, a broken file or a missing
word: the English.
"""

from __future__ import annotations

import json
import pkgutil

# The desktop's languages (tools/l10n/build_index.py) the tablet can show, without the right-to-left ones
# (I18N-SPEC D3). One is offered once the export has written its file (D2).
CODES = ("en", "bg", "cs", "da", "de", "el", "es", "fi", "fr", "gd", "hu", "id", "it", "ja", "ko", "lv", "nl", "no",
         "pl", "pt", "pt_BR", "ru", "sk", "sv", "th", "tr", "uk", "vi", "zh_CN", "zh_TW")
# Each language under its own name, as Settings › General lists it (tools/l10n/build_index.py).
NAMES = {"en": "English", "bg": "Български", "cs": "Čeština", "da": "Dansk", "de": "Deutsch", "el": "Ελληνικά",
         "es": "Español", "fi": "Suomi", "fr": "Français", "gd": "Gàidhlig", "hu": "Magyar", "id": "Bahasa Indonesia",
         "it": "Italiano", "ja": "日本語", "ko": "한국어", "lv": "Latviešu", "nl": "Nederlands", "no": "Norsk",
         "pl": "Polski", "pt": "Português", "pt_BR": "Português (Brasil)", "ru": "Русский", "sk": "Slovenčina",
         "sv": "Svenska", "th": "ไทย", "tr": "Türkçe", "uk": "Українська", "vi": "Tiếng Việt", "zh_CN": "简体中文",
         "zh_TW": "繁體中文"}
NO_LABEL_FONT = ("ja", "ko", "zh_CN", "zh_TW") # the tablet's label fonts have no such script: labels stay English (D7)
COMMON = "tilauscope_common" # the context of a word shared by several sections, as on the desktop

_locale = "" # the system language the app gave (a BCP 47 tag such as fr-FR or zh-Hant-TW)
_code = "en"
_pages: dict[str, str] = {}
_contexts: dict[str, dict[str, str]] = {}


def _file(code: str) -> dict | None:
    """The exported file of a language, None when it has none or it does not read."""
    try:
        data = json.loads(pkgutil.get_data(__package__, f"i18n/{code}.json") or b"")
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _system_code(locale: str) -> str:
    """The language code of a system tag, as the desktop names its .ts files: fr, pt_BR, zh_TW…"""
    parts = [p for p in str(locale).replace("_", "-").split("-") if p]
    if not parts:
        return "en"
    lang, rest = parts[0].lower(), [p.upper() for p in parts[1:]]
    if lang == "zh":
        return "zh_TW" if {"HANT", "TW", "HK", "MO"} & set(rest) else "zh_CN"
    if lang == "pt":
        return "pt_BR" if "BR" in rest else "pt"
    if lang in ("nb", "nn"):
        return "no"
    return lang


def resolve(language: str, locale: str) -> str:
    """The language shown: the one chosen in Settings, else the system's, when the tablet has it; else English."""
    for code in (language, _system_code(locale)):
        if code == "en":
            return "en"
        if code in CODES and _file(code) is not None:
            return code
    return "en"


def use(language: str) -> None:
    """Shows `language` ("" = the system's) from now on."""
    global _code, _pages, _contexts
    code = resolve(language or "", _locale)
    data = _file(code) if code != "en" else None
    pages, contexts = (data or {}).get("pages"), (data or {}).get("contexts")
    _pages = pages if isinstance(pages, dict) else {}
    _contexts = contexts if isinstance(contexts, dict) else {}
    _code = code if data else "en"


def start(config_path: str, locale: str) -> str:
    """The host's call as a page opens (and after Settings are saved): reads the chosen language from the tablet
    configuration, then answers the pages' table, {"lang", "T"}. Never raises: English when anything fails."""
    global _locale
    _locale = str(locale or "")
    try:
        with open(config_path, encoding="utf-8") as f:
            language = json.load(f).get("language") or ""
    except (OSError, ValueError, AttributeError):
        language = "" # no configuration yet: the first setup, in the system's language
    use(language if isinstance(language, str) else "")
    return page_table()


def page_table() -> str:
    return json.dumps({"lang": _code, "T": _pages}, ensure_ascii=False)


def language() -> str:
    return _code


def system() -> str:
    """The system's language as the tablet would show it ("en" when the tablet does not have it)."""
    return resolve("", _locale)


def offered() -> list[dict]:
    """The languages Settings › General lists: English, then each one whose file was exported, by name."""
    def exported(code):
        try:
            return bool(pkgutil.get_data(__package__, f"i18n/{code}.json"))
        except OSError:
            return False
    codes = ["en"] + [code for code in CODES if code != "en" and exported(code)]
    return sorted(({"code": code, "name": NAMES[code]} for code in codes), key=lambda l: l["name"].casefold())


def translate(context: str, text: str) -> str:
    """The translation of an English text, marked for the desktop's extractor: call it with two literals."""
    found = _contexts.get(context, {}).get(text) or _contexts.get(COMMON, {}).get(text)
    return found if isinstance(found, str) and found else text


def QT_TRANSLATE_NOOP(context: str, text: str) -> tuple[str, str]:  # noqa: N802  (the name the tools look for)
    """As tilaucore's: this module imports the standard library only (tools/l10n/mobile_export.py loads it)."""
    return context, text


# The roast levels' names as the desktop's Roast Setup gives them (roast_properties._level_name)
LEVEL_WORDS = {"Extremely Dark": QT_TRANSLATE_NOOP("tilauscope_common", "Extremely Dark"),
               "Very Dark": QT_TRANSLATE_NOOP("tilauscope_common", "Very Dark"),
               "Dark": QT_TRANSLATE_NOOP("tilauscope_common", "Dark"),
               "Medium Dark": QT_TRANSLATE_NOOP("tilauscope_common", "Medium Dark"),
               "Medium": QT_TRANSLATE_NOOP("tilauscope_common", "Medium"),
               "Medium Light": QT_TRANSLATE_NOOP("tilauscope_common", "Medium Light"),
               "Light": QT_TRANSLATE_NOOP("tilauscope_common", "Light"),
               "Very Light": QT_TRANSLATE_NOOP("tilauscope_common", "Very Light")}


def level_name(name: str) -> str:
    """A roast level's name in the app's language (the core keeps the English one)."""
    return translate(*LEVEL_WORDS[name]) if name in LEVEL_WORDS else name
