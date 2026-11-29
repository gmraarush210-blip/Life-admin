"""SANDBOX services the agent acts on. Clearly fake money and mail, but real side effects
(rows in a ledger, an .ics calendar file, files in an outbox). Swap these for real clients in production."""
from __future__ import annotations

from datetime import datetime, timezone

from .config import Settings
from .state import State


def _ics_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


class Sandbox:
    def __init__(self, settings: Settings, state: State):
        self.s, self.state = settings, state
        self.s.outbox_dir.mkdir(parents=True, exist_ok=True)

    def pay_bill(self, payee, amount, currency, reference, idem, **_):
        pid, created = self.state.record_payment(payee, float(amount), currency or self.s.currency, reference, idem)
        return {"payment_id": pid, "created": created, "rail": "SANDBOX-LEDGER",
                "note": "paid" if created else "duplicate suppressed by idempotency key"}

    def calendar_add(self, title, date, notes="", **_):
        created = self.state.add_event(title, date, notes)
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//lifeadmin-agent//EN"]
        for i, e in enumerate(self.state.all_events()):
            lines += ["BEGIN:VEVENT", f"UID:lifeadmin-{i}-{e['date']}@sandbox",
                      f"DTSTART;VALUE=DATE:{e['date'].replace('-', '')}",
                      f"SUMMARY:{_ics_escape(e['title'])}", f"DESCRIPTION:{_ics_escape(e['notes'] or '')}", "END:VEVENT"]
        lines.append("END:VCALENDAR")
        self.s.calendar_path.write_text("\r\n".join(lines) + "\r\n")
        return {"created": created, "file": str(self.s.calendar_path)}

    def renewal_prepare(self, vendor, reference, **_):
        self.state.upsert_form(vendor, reference or "-", "draft")
        return {"status": "draft_filled", "note": "form filled in sandbox portal; NOT submitted"}

    def renewal_confirm(self, payee, amount, currency, reference, idem, **kw):
        res = self.pay_bill(payee, amount, currency, reference, idem)
        self.state.upsert_form(payee, reference or "-", "confirmed")
        return {**res, "status": "renewal_confirmed"}

    def grocery_add(self, items, **_):
        return {"added": self.state.add_groceries(items)}

    def notify_owner(self, to, subject, body, **_):
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        p = self.s.outbox_dir / f"{ts}.txt"
        p.write_text(f"To: {to}\nSubject: {subject}\n\n{body}\n")
        return {"file": str(p)}
