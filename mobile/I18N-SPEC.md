# Tablet apps in several languages (Android, iPad, phones) — spec, 2026-12-21 (D1-D7 decided by Tilau 2026-12-21 as recommended; Language row mockup pending)

The tablet apps are English only. This spec makes them follow the desktop's languages through
**the desktop's single translation circuit** (Tilau 2026-10-16: one catalogue, one tool, no
separate Android `strings.xml` or iOS `.strings` catalogue maintained by hand). Nothing is coded
before D1-D7 are decided and the Language row mockup (§5) is approved.

## 1. What exists (read in the code)

**Where the tablet's words are** (counts are estimates from a scan, not an inventory):

| Where | What | Count | Translated today |
|---|---|---|---|
| `mobile/web/*.html` and `*.js` | English inline: HTML text, `innerHTML` templates, `textContent`, toasts, bubbles | ~650 | no, invisible to `pylupdate6` |
| `mobile/python/tilauscope_mobile/*.py` | English returned to the pages: guided bubbles (`guided.py`), alarm and session messages, validation errors (`config.py`, `cave.py`) | ~200 (demo data excluded) | no, plain literals |
| `src/tilaucore/*.py` | `QT_TRANSLATE_NOOP` marks (label, plan view, roast summary, tasting log, bean text, qualifiers) | ~175 | desktop yes; the tablet passes the English `_english` translate |
| `android/.../res/values/strings.xml` | notification channel and text, two "coffee file" toasts | 4 (+ app name) | no |
| `ios/Info.plist` | Bluetooth and local network permission texts | 2 | no |

About 170 of the ~650 page strings already exist word for word in the desktop catalogue
(110 of them translated in French): reuse helps, but most of the work is new strings.

**The circuit that exists:**

- `src/artisan.pro` `SOURCES` gives `pylupdate6pro.py` whole directories (`tilaucore`,
  `tilauscope`, …). `pylupdate6` recognises a bare `translate("ctx", "literal")` call and
  `QT_TRANSLATE_NOOP("ctx", "literal")` (checked in `PyQt6/lupdate/python_source.py`): the
  tablet's Python needs no Qt to be extracted.
- `src/build-tilauscope-derived-macos.sh` runs `pylupdate6pro.py`, then `lrelease` into
  `src/translations/artisan_<lang>.ts|.qm`, at a validated release.
- `tools/l10n/` (context map, `pool_common.py`, `retarget_contexts.py`, MT export/pack for
  Haiku) walks `src/` only; `context_map.json` paths are relative to `src/`.
- The phone remote-control client already solves "pages without Qt": English inline in the
  HTML, every string listed as a literal `QApplication.translate` in `webclient.client_i18n()`,
  the table injected as JSON, `tr(k) = T[k] ?? k` and `applyI18n()` filling `[data-i18n]`.

**The hosts:**

- Both apps load `mobile/web` from local files and expose `TilauBridge`. Android has
  synchronous `@JavascriptInterface` methods (`update()`, `currency()`); the iPad rewrites a
  `WKUserScript` before each page load, whose synchronous methods return values written into
  the script (`currency`, `about`, `firstPage`). A synchronous `i18n()` therefore fits both,
  and a page can show its own language from the first frame.
- `mobile/python/tilauscope_mobile` and `src/tilaucore` ship as Python packages on both apps
  (Chaquopy `include("tilauscope_mobile/**", "tilaucore/**")`, iPad rsync into `app/`).
- Preferences live in the tablet config (`config.py`): `unit` (`C`/`F`), `currency`
  (`""` = the system's, given by the host).
- Dates use `toLocaleDateString(undefined, …)` in `library.js`, `planning.js`, `storage.js`,
  `roasts.js`, `roast-card.js`: they follow the **system** language, not the app's.
- Label fonts on the tablet: DejaVu Sans and JetBrains Mono only (no CJK font, unlike the
  desktop's PDF labels).

## 2. Decisions to take

- **D1 — Which language.** Default = the system language when the app has it, else English;
  a **Language** row in Settings › General overrides it (`"language": ""` = system, as
  `currency`). *Decided.*
- **D2 — Which languages are offered.** The desktop's list (`tools/l10n/build_index.py`
  `LANGUAGES`), each offered once ≥ 95 % of the tablet's strings are translated in it; a missing
  string falls back to English. *Decided.*
- **D3 — Right-to-left (Arabic, Persian, Hebrew).** Not offered in v1: mirroring the roast
  screen, the curve and the lever capsules is a layout project of its own. *Decided.*
- **D4 — Native strings** (notification, permission texts). Generated from the same `.ts` into
  `values-<lang>/strings.xml` and `<lang>.lproj/InfoPlist.strings` at export. They follow the
  **system** language whatever D1 says: Android and iOS read them before the app runs.
  *Decided.*
- **D5 — Machine translation.** The tablet strings go through the same Haiku batches as the
  desktop's (`tools/l10n/mt_export.py`), reviewed the same way. *Decided.*
- **D6 — Contexts.** A tablet screen that is the desktop's section uses the desktop context
  (BeanCave pages → `tilauscope_beancave`, alarms → `tilauscope_alarms`, labels →
  `tilauscope_label`…); what exists only on the tablet goes to a new `tilauscope_tablet`
  ("Tablet app"). A string the desktop already has is then translated for free, and
  `pool_common.py` keeps working. *Decided.*
- **D7 — Labels in Chinese, Japanese, Korean.** The tablet has no CJK font: in those languages
  the printed label stays in English (the screens are translated). Bundling a CJK font
  (~10-20 MB per app) is the alternative. *Decided: English labels in v1.*

## 3. How it works

### 3.1 Marking the words

- **Tablet Python**: `tilauscope_mobile/i18n.py` defines `translate(context, text)`; every
  user-facing literal becomes `translate("tilauscope_tablet", "The roast is losing speed")`,
  literal arguments only, one call per string (the extractor misses anything else). Values go
  in numbered holes: `translate("tilauscope_tablet", "Drop at {0}°").format(f"{drop:.0f}")`,
  never assembled from pieces.
- **tilaucore**: nothing to mark, the marks exist. The tablet passes `i18n.translate` where it
  passes `_english` today (`beans_text`, label rendering, plan view, roast summary…).
- **Pages**: English stays inline (the fallback if anything fails), as in the phone client.
  - static text: an element marked `data-i18n` holds its English text only, replaced by
    `applyI18n()` in `common.js` as the page loads (attributes get their own marks when a lot
    needs them);
  - text built in JS: `tr("English")` (plain text: `textContent`, attributes), `trh("English")`
    (escaped for HTML) and `trf("Ready in {0}", value)` (HTML, values in its holes, escaped by
    the caller). A translation is full of apostrophes: escaping twice would show `&#39;`;
  - one **catalogue file per context** under `mobile/i18n_pages/` (outside the Python package:
    never shipped), each a list of `QT_TRANSLATE_NOOP("tilauscope_beancave", "English")`: what
    `pylupdate6` reads for the pages. This keeps the desktop rule *one file = one context*;
    `artisan.py` holds the words Artisan's catalogue already has, in Artisan's contexts.
- **Native**: the 6 strings are listed in `mobile/i18n_native.py` (Android name or Info.plist key → word), so they
  reach the `.ts`; `test_i18n_guard.py` keeps them equal to `strings.xml`, `Info.plist` and the Swift
  `NSLocalizedString` calls. (Not in `i18n_pages`: no page shows them.)
- **Plurals**: no `%n` plural forms; the wording goes around the number ("Roasts: 3", not
  "3 roasts").

### 3.2 Extraction

- `src/artisan.pro` `SOURCES` gains `../mobile/python/tilauscope_mobile/*.py` and
  `../mobile/i18n_pages/*.py`: the tablet strings land in the same `artisan_<lang>.ts` as the
  desktop's.
- `tools/l10n/context_map.json` gets the tablet files (paths relative to `src/`, so
  `../mobile/...`) and the `tilauscope_tablet` label; `retarget_contexts.py` and
  `pool_common.py` walk `mobile/python` and `mobile/i18n_pages` as well as `src/`
  (`audit_untranslated.py` stays on `src/tilauscope`: its checks are Qt's).

### 3.3 What the apps carry

- `tools/l10n/mobile_export.py` reads every `artisan_<lang>.ts` and writes
  `mobile/python/tilauscope_mobile/i18n/<lang>.json`: `{context: {english: translation}}`,
  finished translations only, limited to the strings the tablet uses. A language whose share
  of tablet words is under 95 % gets no file (D2): a language is offered when its file exists.
  The native files of D4 follow the same languages: `android/app/src/main/res/values-<lang>/strings.xml`,
  `ios/TilauScope/<lang>.lproj/InfoPlist.strings` and `Localizable.strings` (`zh_CN` → `zh-rCN` / `zh-Hans`,
  `pt` → `pt-PT` on iOS); a word without its translation is left out, and the system shows its English.
- It runs inside `build-tilauscope-derived-macos.sh`, after `lrelease`, at a validated release;
  the JSON files are committed like the `.qm`, so neither app build needs Qt tools.
- Language codes are the desktop's (`fr`, `de`, `pt_BR`, `zh_CN`, `zh_TW`…); `i18n.py` maps the
  system locale the host gives (`zh-Hant-TW` → `zh_TW`, `pt-BR` → `pt_BR`, `pt-PT` → `pt`).

### 3.4 At run time

- `i18n.py` loads the chosen language's JSON once (and again when Settings changes it);
  `translate()` looks `context` then `tilauscope_common`, else returns the English. It never
  raises: a missing or broken file means English.
- `TilauBridge.i18n()` (Android `@JavascriptInterface`, iPad value written into the user
  script) returns the **pages' table**, `{english: translation}`, which the host gets from
  `tilauscope_mobile.i18n.start(config, system locale)` and keeps until Settings are saved.
  Android asks on the WebView's thread; the iPad on the main queue as it writes the script (the
  first page waits for the interpreter's start, which the session needs a second later anyway). Flattening is safe because the guard test (§4) forbids one English text in two tablet
  contexts with different meanings.
- `common.js` reads `T` before anything else, sets `<html lang>`, runs `applyI18n()`, and
  replaces `toLocale*String(undefined, …)` with the app's language (`LANG`), so dates follow D1.
- Changing the language in Settings › General: saved, the core reloads its table, the host
  drops its cache, the page reloads in the new language. Python messages already on screen
  (an open bubble) change at their next update.

## 4. Tests

- **Guard** (pytest, `mobile/tests`): every `data-i18n*` value and `tr(`/`trf(` literal in
  `mobile/web` is in an `i18n_pages` catalogue, and every catalogue entry is used somewhere
  (no orphan); every `translate(` in `tilauscope_mobile` has two literal arguments; one English
  text has one context on the tablet.
- **Fallback**: `translate()` with no file, a broken file, an unknown language → English.
- **Export**: a small `.ts` fixture → expected JSON (unfinished entries left out, contexts kept).
- **Layout, by simulation** (the page bench, `mobile/tests/pages`): every screen captured in
  German (longest Latin), Japanese, and a **pseudo-language** that lengthens every string by
  40 % and wraps it in `[…]`. It finds overflowing buttons and any word left out of the
  circuit (shown without brackets). The captures are described in the report, not handed over.

## 5. Interface

One new row in Settings › General, under Temperature unit: **Language**, value = the language's
own name ("Français", "System (Deutsch)"). A tap opens a list sheet (≈ 30 entries: no wheel,
PHONE rule on long lists), the current one ticked. Mockup to approve before code
(a visual mockup); same row on tablet and phone.

## 6. Lots

| Lot | Content | Done when |
|---|---|---|
| L0 | `i18n.py`, `mobile_export.py`, `artisan.pro` + context map, `TilauBridge.i18n()` on both hosts, `applyI18n`/`tr`/`trf`/`LANG` in `common.js`, guard test; **`setup.html` converted end to end** | the first-run wizard shows in French on both apps from a real `.ts` |
| L1 | Language row (after mockup); roast screen + `guided.py`, alarm, session messages | a full simulated roast reads in French and German |
| L2 | BeanCave, coffee sheet, library, planning, storage, labels (D7) | captures in the three languages pass |
| L3 | Settings, check screens, roast setup, roasts list, about | idem |
| L4 | Native strings (D4); MT batches for the tablet strings; `languages.json` threshold (D2) | each offered language ≥ 95 % |

Each lot ships its strings English-inline first; the `.ts` and JSON are regenerated at the
validated release (`build-tilauscope-derived-macos.sh`).

## 7. Outside this spec

- Right-to-left layouts (D3).
- Number formats: decimals stay with a point, as on the desktop.
- Demo-mode data (sample coffees, notes in `demo.py`) stays English; demo-mode *interface*
  text is translated like the rest.
- Roast files: `.alog` content is unchanged (event names, `tilau_*` keys), whatever the language.
- The phone remote-control client keeps its own `client_i18n()` table (a desktop page).

## 8. Documentation impact (written after validation)

- `docs/`: the tablet chapter gains the Language setting; the glossary needs nothing new.
- `wiki/ReleaseHistory.md`: one `feat(tablet)` line per lot delivered.
