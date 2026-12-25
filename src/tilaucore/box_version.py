# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The version of the box fitted to a roaster (Skywalker V1), shared by the desktop and the tablets.

The box says its version over Bluetooth, in the standard characteristic below. The oldest
version a roaster accepts is its own (`box_min_version` in roasters.json). Only the SkiBean
firmware numbers its versions that way: any other text is unknown and judged by nobody.
Standard library only.
"""

from __future__ import annotations

import re
from typing import Final

#: Firmware Revision String of the standard Device Information service (180A).
VERSION_UUID: Final[str] = '00002a26-0000-1000-8000-00805f9b34fb'
#: The documentation page on updating the box.
HELP_URL: Final[str] = 'https://docs.tilauscope.org/hardware/#skywalker-v1-box'

# 'SkiBeanComm.ino v1.2.3', then 'esp32-s3-zero v1.3.1' from the version after 1.3.0
_SKIBEAN: Final = re.compile(r'^(?:SkiBeanComm\.ino|esp32-\S+)\s+v(\d+)\.(\d+)\.(\d+)', re.IGNORECASE)


def box_number(text: str) -> str:
    """The box's version, '1.2.3'; '' when the text is not one this app can place."""
    found = _SKIBEAN.match(text.strip())
    return '.'.join(str(int(part)) for part in found.groups()) if found else ''


def box_outdated(number: str, minimum: str | None) -> bool:
    """Whether the box is older than its roaster needs; an unknown version never is."""
    if not number or not minimum:
        return False
    return [int(part) for part in number.split('.')] < [int(part) for part in minimum.split('.')]
