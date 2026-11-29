"""SQLite state: dedupe, sandbox ledger/calendar/portal/grocery, approval queue."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs(hash TEXT PRIMARY KEY, name TEXT, ts TEXT, outcome TEXT);
CREATE TABLE IF NOT EXISTS items(key TEXT PRIMARY KEY, ts TEXT);
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, payee TEXT,
  amount REAL, currency TEXT, reference TEXT, idem TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, date TEXT,
  notes TEXT, UNIQUE(title, date));
CREATE TABLE IF NOT EXISTS forms(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, vendor TEXT,
  reference TEXT, status TEXT, UNIQUE(vendor, reference));
CREATE TABLE IF NOT EXISTS groceries(id INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT UNIQUE, ts TEXT);
CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, tool TEXT,
  args TEXT, reason TEXT, doc_id TEXT, status TEXT, decided_by TEXT, decided_ts TEXT, result TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class State:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    # --- dedupe
    def doc_seen(self, h: str) -> bool:
        with self.conn() as c:
            return c.execute("SELECT 1 FROM docs WHERE hash=?", (h,)).fetchone() is not None

    def mark_doc(self, h: str, name: str, outcome: str) -> None:
        with self.conn() as c:
            c.execute("INSERT OR REPLACE INTO docs VALUES(?,?,?,?)", (h, name, now(), outcome))

    def item_seen(self, key: str) -> bool:
        with self.conn() as c:
            return c.execute("SELECT 1 FROM items WHERE key=?", (key,)).fetchone() is not None

    def mark_item(self, key: str) -> None:
        with self.conn() as c:
            c.execute("INSERT OR IGNORE INTO items VALUES(?,?)", (key, now()))

    # --- sandbox services
    def record_payment(self, payee, amount, currency, reference, idem):
        with self.conn() as c:
            cur = c.execute("INSERT OR IGNORE INTO payments(ts,payee,amount,currency,reference,idem) VALUES(?,?,?,?,?,?)",
                            (now(), payee, amount, currency, reference, idem))
            if cur.rowcount:
                return cur.lastrowid, True
            row = c.execute("SELECT id FROM payments WHERE idem=?", (idem,)).fetchone()
            return row["id"], False

    def spent_today(self) -> float:
        today = datetime.now(timezone.utc).date().isoformat()
        with self.conn() as c:
            r = c.execute("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE substr(ts,1,10)=?", (today,)).fetchone()
            return float(r["s"])

    def add_event(self, title, date, notes) -> bool:
        with self.conn() as c:
            return bool(c.execute("INSERT OR IGNORE INTO events(title,date,notes) VALUES(?,?,?)", (title, date, notes)).rowcount)

    def all_events(self):
        with self.conn() as c:
            return [dict(r) for r in c.execute("SELECT title,date,notes FROM events ORDER BY date")]

    def upsert_form(self, vendor, reference, status):
        with self.conn() as c:
            c.execute("INSERT INTO forms(ts,vendor,reference,status) VALUES(?,?,?,?) "
                      "ON CONFLICT(vendor,reference) DO UPDATE SET status=excluded.status, ts=excluded.ts",
                      (now(), vendor, reference, status))

    def add_groceries(self, items) -> int:
        n = 0
        with self.conn() as c:
            for it in items:
                n += c.execute("INSERT OR IGNORE INTO groceries(item,ts) VALUES(?,?)", (it, now())).rowcount
        return n

    # --- approvals
    def create_approval(self, tool, args, reason, doc_id) -> int:
        with self.conn() as c:
            return c.execute("INSERT INTO approvals(ts,tool,args,reason,doc_id,status) VALUES(?,?,?,?,?,'pending')",
                             (now(), tool, json.dumps(args), reason, doc_id)).lastrowid

    def get_approval(self, aid: int):
        with self.conn() as c:
            r = c.execute("SELECT * FROM approvals WHERE id=?", (aid,)).fetchone()
            return dict(r) if r else None

    def approvals(self, status: str | None = None):
        with self.conn() as c:
            q, a = "SELECT * FROM approvals", ()
            if status:
                q, a = q + " WHERE status=?", (status,)
            return [dict(r) for r in c.execute(q + " ORDER BY id", a)]

    def set_approval(self, aid: int, status: str, by: str = "", result: str = "") -> bool:
        with self.conn() as c:
            return bool(c.execute("UPDATE approvals SET status=?, decided_by=?, decided_ts=?, result=? WHERE id=?",
                                  (status, by, now(), result, aid)).rowcount)

    def decide_pending(self, aid: int, approve: bool, by: str) -> bool:
        """Only a still-pending request can be approved or denied."""
        with self.conn() as c:
            return bool(c.execute(
                "UPDATE approvals SET status=?, decided_by=?, decided_ts=? WHERE id=? AND status='pending'",
                ("approved" if approve else "denied", by, now(), aid)).rowcount)

    # --- read models for the monitor
    def snapshot(self) -> dict:
        with self.conn() as c:
            rows = lambda q: [dict(r) for r in c.execute(q)]  # noqa: E731
            return {
                "payments": rows("SELECT ts,payee,amount,currency,reference FROM payments ORDER BY id DESC LIMIT 20"),
                "events": rows("SELECT title,date FROM events ORDER BY date LIMIT 30"),
                "forms": rows("SELECT vendor,reference,status FROM forms ORDER BY id DESC LIMIT 20"),
                "groceries": [r["item"] for r in c.execute("SELECT item FROM groceries ORDER BY id")],
                "approvals": rows("SELECT id,tool,args,reason,status FROM approvals ORDER BY id DESC LIMIT 20"),
                "docs": rows("SELECT name,outcome,ts FROM docs ORDER BY ts DESC LIMIT 20"),
            }
