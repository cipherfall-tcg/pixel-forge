"""Per-window recovery archives, protected from other running instances."""

import uuid
from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths


def recovery_directory():
    return (
        Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation))
        / "cipherfall"
        / "pixel-forge"
        / "recovery"
    )


class RecoveryStore:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = QLockFile(str(self.path) + ".lock")
        # A long-running app is never stale. QLockFile still detects dead processes.
        self.lock.setStaleLockTime(0)

    @classmethod
    def create(cls):
        folder = recovery_directory()
        folder.mkdir(parents=True, exist_ok=True)
        store = cls(folder / (uuid.uuid4().hex + ".pixelforge"))
        if not store.lock.tryLock(0):
            raise OSError("Could not lock the recovery archive")
        return store

    def clear(self):
        self.path.unlink(missing_ok=True)

    def close(self):
        self.lock.unlock()


def candidates():
    folder = recovery_directory()
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.pixelforge"), key=lambda p: p.stat().st_mtime, reverse=True)
