# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The tablet apps' native words (mobile/I18N-SPEC.md D4): what Android and iOS show before or beside the pages.

Never imported by the apps: pylupdate6 reads the marks, and tools/l10n/mobile_export.py writes their translations
to android/app/src/main/res/values-<lang>/strings.xml and ios/TilauScope/<lang>.lproj. They follow the system
language, not Settings › General › Language: the systems read them before the app runs.
"""


def QT_TRANSLATE_NOOP(context: str, text: str) -> tuple[str, str]:  # noqa: N802  (the name the tools look for)
    return context, text


# Android res/values/strings.xml: name → word (app_name is the product's name, never translated).
ANDROID = {
    "session_channel": QT_TRANSLATE_NOOP("tilauscope_tablet", "Recording session"),
    "session_notification": QT_TRANSLATE_NOOP("tilauscope_tablet", "Session in progress"),
    "coffee_unreadable": QT_TRANSLATE_NOOP("tilauscope_tablet", "This file cannot be opened as a coffee"),
    "coffee_held": QT_TRANSLATE_NOOP("tilauscope_tablet", "The coffee file opens when the roast is over"),
}

# iOS Info.plist key → word, for InfoPlist.strings (the permission requests).
IOS_PLIST = {
    "NSBluetoothAlwaysUsageDescription": QT_TRANSLATE_NOOP(
        "tilauscope_tablet", "TilauScope connects to your roaster and its accessories over Bluetooth."),
    "NSLocalNetworkUsageDescription": QT_TRANSLATE_NOOP(
        "tilauscope_tablet", "TilauScope reads network roasters and your MQTT broker on the local network."),
}

# iOS Localizable.strings, keyed by the English the Swift code passes to NSLocalizedString.
IOS_STRINGS = (ANDROID["coffee_unreadable"], ANDROID["coffee_held"])
