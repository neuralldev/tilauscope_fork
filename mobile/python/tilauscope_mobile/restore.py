# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""A backup made on the computer (.tilaubackup), brought into the tablet.

TilauScope's backup and BeanCave's own are both read. The cave and its files replace the tablet's, the
roasts are added to those held; the computer's settings and learning stay in the file.
"""
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
import hashlib
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import zipfile
import zlib

from tilaucore import backup

from . import cave
from .roasts import Roasts

APPS = (backup.APP, "BeanCave")
EMPTY = "empty" # beside BackupError's kinds: a backup without a cave or a roast


def _manifest(path: str) -> backup.Manifest:
    """The manifest of either program's backup. The computer's version is not compared: `format` alone
    says whether the file can be read here."""
    try:
        return backup.read_manifest(Path(path), version="9999", build=0, app=APPS[0])
    except backup.BackupError as refused:
        if refused.kind != backup.BackupError.OTHER_APP:
            raise
    return backup.read_manifest(Path(path), version="9999", build=0, app=APPS[1])


def _prefix(manifest: backup.Manifest, key: str) -> str | None:
    """Where a root's files sit in the archive; a root inside another one is in its host's folder."""
    parts: list[str] = []
    for _ in manifest.roots:
        info = manifest.roots.get(key)
        if info is None:
            return None
        if info["inside"] is None:
            return "/".join(["roots", key, *parts]) + "/"
        key, relative = info["inside"]
        parts = [*(p for p in PurePosixPath(relative).parts if p != "."), *parts]
    return None


@contextmanager
def _unpacked(path: str) -> Iterator[tuple[backup.Manifest, Path, list[str]]]:
    """(manifest, a folder with the cave's files, the roast files), each file checked against the manifest."""
    manifest = _manifest(path)
    roasts, cave_folder = _prefix(manifest, backup.ROAST), _prefix(manifest, backup.CAVE)
    home = cave_folder or roasts # without a folder of its own, the BeanCave is in the roast folder
    with tempfile.TemporaryDirectory(dir=Path(path).parent) as staging:
        stage, files = Path(staging) / "cave", []
        stage.mkdir()
        try:
            with zipfile.ZipFile(path) as archive:
                for number, (name, info) in enumerate(manifest.files.items()):
                    if home and name.startswith(home) and name[len(home):] in cave.FILES:
                        target = stage / name[len(home):]
                    elif roasts and name.startswith(roasts) and name.lower().endswith(".alog"):
                        # a folder each: two roasts of the same name in two subfolders are two files
                        target = Path(staging) / str(number) / PurePosixPath(name).name
                        target.parent.mkdir()
                        files.append(str(target))
                    else:
                        continue
                    with archive.open(name) as source, target.open("wb") as sink:
                        shutil.copyfileobj(source, sink)
                    with target.open("rb") as copy:
                        if hashlib.file_digest(copy, "sha256").hexdigest() != info["sha256"]:
                            raise backup.BackupError(backup.BackupError.DAMAGED, name)
        except (KeyError, zipfile.BadZipFile, zlib.error) as error:
            raise backup.BackupError(backup.BackupError.DAMAGED, str(error)) from error
        if not files and not (stage / cave.FILE).is_file():
            raise backup.BackupError(EMPTY)
        yield manifest, stage, files


def _made(manifest: backup.Manifest) -> float:
    return datetime.fromisoformat(manifest.created).timestamp()


def preview(path: str, roasts: Roasts) -> dict:
    """What the backup holds and would add, every file read, before anything changes; or why it is refused."""
    try:
        with _unpacked(path) as (manifest, stage, files):
            held = cave.Cave.preview(str(stage)) if (stage / cave.FILE).is_file() else None
            return {"valid": True, "app": manifest.app, "host": manifest.host, "made": _made(manifest),
                    "cave": held, "roasts": roasts.preview(files)}
    except backup.BackupError as refused:
        return {"valid": False, "reason": refused.kind}
    except ValueError: # a file of the cave is not what it should be
        return {"valid": False, "reason": backup.BackupError.DAMAGED}


def apply(path: str, held: cave.Cave, roasts: Roasts) -> dict:
    """The roasts added, then the cave replaced (in one go, or not at all); a backup without a cave leaves the tablet's.
    In that order, a restore that fails half-way (tablet full) has replaced nothing, and can be made again."""
    with _unpacked(path) as (manifest, stage, files):
        added = roasts.import_files(files)
        if (stage / cave.FILE).is_file():
            held.replace_folder(str(stage), manifest.host, _made(manifest))
        return {"cave": held.state(), "roasts": added, "made": _made(manifest)}
