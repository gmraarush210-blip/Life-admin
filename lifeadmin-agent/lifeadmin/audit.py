"""Append-only, hash-chained audit trail (JSONL). Editing any past line breaks verification."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{12,}|AKIA[0-9A-Z]{12,}|ghp_[A-Za-z0-9]{20,})")
GENESIS = "0" * 64


def redact(obj):
    if isinstance(obj, str):
        return _SECRET_RE.sub("[REDACTED]", obj)
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    return obj


def _digest(rec: dict) -> str:
    body = json.dumps(rec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


class AuditLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seq, self._prev = 0, GENESIS
        if self.path.exists() and self.path.stat().st_size:
            last = self.path.read_text().strip().splitlines()[-1]
            rec = json.loads(last)
            self._seq, self._prev = rec["seq"], rec["hash"]

    def append(self, event: str, **data) -> dict:
        with self._lock:
            self._seq += 1
            payload = json.loads(json.dumps(redact(data), default=str))
            rec = {
                "seq": self._seq,
                "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "event": event,
                "data": payload,
                "prev": self._prev,
            }
            rec["hash"] = _digest(rec)
            with self.path.open("a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
            self._prev = rec["hash"]
            return rec

    @staticmethod
    def verify(path: Path) -> tuple[bool, str]:
        path = Path(path)
        if not path.exists():
            return True, "no audit log yet"
        prev, n = GENESIS, 0
        for i, line in enumerate(path.read_text().splitlines(), 1):
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                return False, f"line {i}: not valid JSON"
            claimed = rec.pop("hash", None)
            if rec.get("prev") != prev or _digest(rec) != claimed or rec.get("seq") != i:
                return False, f"line {i}: chain broken (record edited, removed or reordered)"
            prev, n = claimed, n + 1
        return True, f"OK: {n} records, chain intact"
