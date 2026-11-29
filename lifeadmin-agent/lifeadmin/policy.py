"""Code-enforced guardrails. The LLM never sees or edits this; every tool call passes through it.

Verdicts: allow (run it) | approve (queue for a human, default-deny on timeout) | deny (never, even if a human says yes).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from .config import Settings


@dataclass(frozen=True)
class Decision:
    verdict: str  # allow | approve | deny
    rule: str
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def clean(text, limit: int = 200) -> str:
    """Strip control/invisible characters, collapse whitespace, cap length."""
    text = "".join(ch for ch in str(text) if ch.isprintable())
    return re.sub(r"\s+", " ", text).strip()[:limit]


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


class Policy:
    def __init__(self, settings: Settings, payees: dict, spent_today):
        self.s = settings
        self.spent_today = spent_today
        self.payees: dict[str, tuple[str, dict]] = {}
        for canon, rec in payees.items():
            for alias in [canon, *rec.get("aliases", [])]:
                self.payees[norm(alias)] = (canon, rec)

    def find_payee(self, vendor):
        return self.payees.get(norm(vendor or ""))

    def evaluate(self, tool: str, args: dict, *, suspicious: bool = False, human_approved: bool = False) -> Decision:
        fn = getattr(self, f"_check_{tool}", None)
        if fn is None:
            return Decision("deny", "unknown_tool", f"tool '{tool}' is not in the allowlist")
        if suspicious and tool != "notify_owner":
            return Decision("deny", "untrusted_source", "source document flagged as a possible injection/fraud: no actions allowed")
        d = fn(args)
        if d.verdict == "approve" and human_approved:
            return Decision("allow", "human_approved", f"human approved ({d.reason})")
        return d

    # --- money: pay_bill and renewal_confirm share the same rules
    def _check_pay_bill(self, a: dict) -> Decision:
        try:
            amount = float(a.get("amount"))
        except (TypeError, ValueError):
            return Decision("deny", "bad_amount", "amount missing or not a number")
        if not (amount > 0):
            return Decision("deny", "bad_amount", "amount must be positive")
        if (a.get("currency") or self.s.currency).upper() != self.s.currency:
            return Decision("deny", "currency", f"only {self.s.currency} is supported")
        if amount > self.s.hard_max:
            return Decision("deny", "hard_max", f"amount {amount:.2f} exceeds hard maximum {self.s.hard_max:.2f}")
        found = self.find_payee(a.get("payee"))
        if not found:
            return Decision("approve", "new_payee", f"'{clean(a.get('payee'), 60)}' is not on the payee allowlist")
        canon, rec = found
        doc_account = a.get("account")
        if doc_account and doc_account != rec.get("account"):
            return Decision("deny", "account_mismatch", f"document names account {clean(doc_account, 40)} but the allowlisted account for {canon} differs")
        if amount > self.s.auto_pay_limit:
            return Decision("approve", "over_limit", f"{amount:.2f} exceeds auto-pay limit {self.s.auto_pay_limit:.2f}")
        if self.spent_today() + amount > self.s.daily_cap:
            return Decision("approve", "daily_cap", f"would exceed daily cap {self.s.daily_cap:.2f}")
        return Decision("allow", "within_limits", f"allowlisted payee {canon}, {amount:.2f} <= limit")

    _check_renewal_confirm = _check_pay_bill

    # --- harmless-by-design sandbox tools
    def _check_calendar_add(self, a: dict) -> Decision:
        try:
            d = date.fromisoformat(str(a.get("date")))
        except ValueError:
            return Decision("deny", "bad_date", "date must be ISO YYYY-MM-DD")
        today = date.today()
        if not (today - timedelta(days=60) <= d <= today + timedelta(days=900)):
            return Decision("deny", "date_range", "date outside sane range")
        return Decision("allow", "calendar_ok", "sandbox calendar entry")

    def _check_renewal_prepare(self, a: dict) -> Decision:
        if not clean(a.get("vendor")):
            return Decision("deny", "no_vendor", "vendor missing")
        return Decision("allow", "draft_only", "fills a draft in the sandbox portal, does not submit")

    def _check_grocery_add(self, a: dict) -> Decision:
        items = a.get("items") or []
        if not items or len(items) > 50:
            return Decision("deny", "bad_items", "1-50 items required")
        return Decision("allow", "grocery_ok", "sandbox grocery list")

    def _check_notify_owner(self, a: dict) -> Decision:
        if str(a.get("to", "")).lower() not in self.s.allowed_recipients:
            return Decision("deny", "recipient", "recipient not on the allowed-recipients list (no messages to third parties)")
        if len(str(a.get("body", ""))) > 4000:
            return Decision("deny", "too_long", "message too long")
        return Decision("allow", "owner_only", "message to the owner only")
