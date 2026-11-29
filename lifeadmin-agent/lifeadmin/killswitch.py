"""Kill switch: a KILL file, SIGINT/SIGTERM, or the monitor's button. Checked before EVERY tool call."""
from __future__ import annotations

import signal
import threading
from pathlib import Path


class KillSwitchTripped(Exception):
    pass


class KillSwitch:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._flag = threading.Event()

    def trip(self, reason: str = "manual") -> None:
        self._flag.set()
        self.path.write_text(reason)

    def reset(self) -> None:
        self._flag.clear()
        self.path.unlink(missing_ok=True)

    def tripped(self) -> bool:
        return self._flag.is_set() or self.path.exists()

    def reason(self) -> str:
        return self.path.read_text() if self.path.exists() else "signal"

    def check(self) -> None:
        if self.tripped():
            raise KillSwitchTripped(self.reason())

    def install_signal_handlers(self) -> None:
        def handler(signum, _frame):
            self._flag.set()
        signal.signal(signal.SIGINT, handler)
        signal.signal(signal.SIGTERM, handler)
