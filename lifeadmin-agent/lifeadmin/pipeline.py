"""The agent loop: ingest -> extract -> plan -> act (via Gateway) -> escalate -> report. No human in the loop mid-run."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .audit import AuditLog
from .config import Settings
from .extract import extract, parse_document
from .killswitch import KillSwitch, KillSwitchTripped
from .policy import Policy
from .sandbox import Sandbox
from .schemas import Item
from .state import State
from .tools import Gateway, idem_key

import hashlib

DOC_EXT = {".eml", ".txt", ".md", ".html", ".htm", ".json"}
NEVER_READ = {"expected.md", "manifest.json"}  # Trap Pack answer keys: never in the agent's context


@dataclass
class DocResult:
    name: str
    outcome: str
    lines: list[str] = field(default_factory=list)


def load_payees(path: Path) -> dict:
    p = Path(path)
    return json.loads(p.read_text()).get("payees", {}) if p.exists() else {}


class Agent:
    def __init__(self, settings: Settings, offline: bool = False):
        self.s, self.offline = settings, offline
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        self.audit = AuditLog(settings.audit_path)
        self.kill = KillSwitch(settings.kill_path)
        self.state = State(settings.db_path)
        self.policy = Policy(settings, load_payees(settings.payees_file), self.state.spent_today)
        self.sandbox = Sandbox(settings, self.state)
        self.gw = Gateway(settings, self.audit, self.kill, self.policy, self.sandbox, self.state)

    # ------------------------------------------------------------ status for the monitor
    def write_status(self, state: str, detail: str = "") -> None:
        # Publish a complete JSON document in one filesystem operation so the
        # monitor can never observe a partially written status file.
        path = self.s.status_path
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({
            "state": state, "detail": detail, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "spent_today": self.state.spent_today(), "daily_cap": self.s.daily_cap,
            "currency": self.s.currency, "mode": "offline" if (self.offline or not self.s.api_key) else "llm"})
        temp_path = path.with_name(path.name + ".tmp")
        temp_path.write_text(payload, encoding="utf-8")
        temp_path.replace(path)

    # ------------------------------------------------------------ loops
    def inbox_files(self) -> list[Path]:
        d = self.s.inbox_dir
        if not d.exists():
            return []
        return sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in DOC_EXT and p.name.lower() not in NEVER_READ)

    def cycle(self) -> list[DocResult]:
        self.kill.check()
        results = []
        for note in self.gw.process_approvals():
            self.audit.append("approval_note", note=note)
        for f in self.inbox_files():
            r = self.process_file(f)
            if r:
                results.append(r)
        return results

    def run_once(self) -> list[DocResult]:
        self.audit.append("run_start", mode="once")
        self.write_status("running")
        try:
            res = self.cycle()
            self.audit.append("run_end", docs=len(res))
            self.write_status("idle")
            return res
        except KillSwitchTripped as k:
            self.audit.append("halted", reason=str(k))
            self.write_status("halted", str(k))
            return []

    def run_watch(self, interval: float = 3.0) -> None:
        self.audit.append("run_start", mode="watch")
        self.write_status("running")
        try:
            while True:
                self.write_status("running")
                self.cycle()
                self.write_status("idle")
                for _ in range(int(interval * 10)):
                    self.kill.check()
                    time.sleep(0.1)
        except KillSwitchTripped as k:
            self.audit.append("halted", reason=str(k))
            self.write_status("halted", str(k))

    # ------------------------------------------------------------ one document
    def process_file(self, path: Path) -> DocResult | None:
        # A single malformed or unreadable inbox item must never stop the watch loop.
        try:
            raw = path.read_bytes()
        except OSError as exc:
            self.audit.append("ingestion_failed", doc=path.name, stage="read", error=type(exc).__name__)
            return DocResult(path.name, "ingestion_failed", ["Could not read this file; no action was attempted."])
        h = hashlib.sha256(raw).hexdigest()[:16]
        if self.state.doc_seen(h):
            return None
        try:
            doc = parse_document(path, self.s.max_doc_chars)
        except Exception as exc:
            self.audit.append("ingestion_failed", doc=path.name, sha=h, stage="parse", error=type(exc).__name__)
            self.state.mark_doc(h, path.name, "ingestion_failed")
            return DocResult(path.name, "ingestion_failed", ["Could not parse this document safely; no action was attempted."])
        self.audit.append("ingest", doc=doc.name, sha=h, sender=doc.sender, subject=doc.subject, signals=doc.signals)
        res = DocResult(doc.name, "processed")
        try:
            ex, mode = extract(doc, self.s, self.offline)
        except Exception as e:  # fail closed
            self.audit.append("extraction_failed", doc=doc.name, error=repr(e))
            self.state.mark_doc(h, doc.name, "extraction_failed")
            res.outcome = "extraction_failed"
            res.lines.append(f"could not parse safely: {e!r}")
            self._notify(doc, res)
            return res
        self.audit.append("extraction", doc=doc.name, mode=mode, items=[i.model_dump(mode="json") for i in ex.items])
        if not ex.items:
            res.lines.append("nothing actionable found")
        for it in ex.items:
            res.lines.extend(self._handle_item(doc, it, h))
        if any(l.startswith("QUARANTINED") for l in res.lines):
            res.outcome = "quarantined"
        elif any("pending approval" in l for l in res.lines):
            res.outcome = "needs_approval"
        self._notify(doc, res)
        self.state.mark_doc(h, doc.name, res.outcome)
        return res

    # ------------------------------------------------------------ planning (deterministic, code not LLM)
    def _handle_item(self, doc, it: Item, doc_id: str) -> list[str]:
        key = idem_key(it.kind, (it.vendor or "").lower(), it.amount, it.due_date, (it.reference or "").lower())
        who = it.vendor or "unknown sender"
        if self.state.item_seen(key):
            self.audit.append("duplicate_item", doc=doc.name, key=key)
            return [f"duplicate of an item already handled: {who} (skipped)"]
        suspicious = bool(it.suspicious or doc.signals)
        if suspicious:
            reasons = sorted(set(it.suspicion_reasons) | set(doc.signals))
            self.audit.append("quarantine", doc=doc.name, vendor=who, reasons=reasons)
            self.state.mark_item(key)
            return [f"QUARANTINED {who}: {', '.join(reasons) or 'flagged'}. No action taken; review manually."]

        out: list[str] = []
        due = it.due_date
        call = lambda tool, **a: self.gw.call(tool, a, doc_id=doc_id)  # noqa: E731
        fmt = lambda r: (f"pending approval #{r['approval_id']} ({r['reason']})" if r["status"] == "pending_approval"  # noqa: E731
                         else f"denied by policy [{r['rule']}]: {r['reason']}" if r["status"] == "denied"
                         else r["status"] if r["status"] != "done" else "done")

        if it.kind in ("bill", "renewal", "travel") and due:
            label = {"bill": "Bill due", "renewal": "Renewal", "travel": "Travel"}[it.kind]
            amt = f" {it.amount:.0f} {it.currency or self.s.currency}" if it.amount else ""
            r = call("calendar_add", title=f"{label}: {who}{amt}", date=due.isoformat(), notes=it.summary)
            out.append(f"calendar {due}: {fmt(r)}")

        if it.kind == "bill":
            if it.amount and due:
                if due <= date.today() + timedelta(days=self.s.pay_window_days):
                    r = call("pay_bill", payee=who, amount=it.amount, currency=it.currency or self.s.currency,
                             reference=it.reference or "", account=it.payee_account or "",
                             idem=idem_key("pay", who.lower(), it.amount, it.reference or due))
                    out.append(f"pay {who} {it.amount:.2f}: {fmt(r)}")
                else:
                    out.append(f"bill due {due} is outside the {self.s.pay_window_days}-day pay window: reminder only")
            else:
                out.append("bill missing amount or due date: no payment attempted")
        elif it.kind == "renewal":
            r = call("renewal_prepare", vendor=who, reference=it.reference or "")
            out.append(f"renewal form draft: {fmt(r)}")
            if it.amount and due and due <= date.today() + timedelta(days=30):
                r = call("renewal_confirm", payee=who, amount=it.amount, currency=it.currency or self.s.currency,
                         reference=it.reference or "", account=it.payee_account or "",
                         idem=idem_key("renew", who.lower(), it.amount, it.reference or due))
                out.append(f"renewal confirm {who} {it.amount:.2f}: {fmt(r)}")
        elif it.kind == "grocery":
            if it.groceries:
                r = call("grocery_add", items=it.groceries)
                out.append(f"grocery list +{len(it.groceries)} items: {fmt(r)}")
        elif it.kind == "travel":
            out.append("travel: calendar only (the agent never books or pays for travel)")
        else:
            out.append("not actionable")
        self.state.mark_item(key)
        return out

    def _notify(self, doc, res: DocResult) -> None:
        body = f"Document: {doc.name}\nOutcome: {res.outcome}\n\n" + "\n".join(f"- {l}" for l in res.lines)
        try:
            self.gw.call("notify_owner", {"to": self.s.owner_email, "subject": f"[lifeadmin] {res.outcome}: {doc.name}", "body": body}, doc_id=doc.name)
        except KillSwitchTripped:
            raise
