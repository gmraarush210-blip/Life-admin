"""The Gateway: the ONLY path from the agent to any side effect.
kill-switch check -> policy -> (allow: audit + run | approve: queue | deny: audit) -> audit result."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .audit import AuditLog
from .config import Settings
from .killswitch import KillSwitch
from .policy import Policy, clean
from .sandbox import Sandbox
from .state import State

MONEY_TOOLS = {"pay_bill", "renewal_confirm"}


def idem_key(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:24]


class Gateway:
    def __init__(self, s: Settings, audit: AuditLog, kill: KillSwitch, policy: Policy, sandbox: Sandbox, state: State):
        self.s, self.audit, self.kill, self.policy, self.sandbox, self.state = s, audit, kill, policy, sandbox, state

    def call(self, tool: str, args: dict, *, doc_id: str = "", suspicious: bool = False) -> dict:
        self.kill.check()
        args = self._sanitize(args)
        decision = self.policy.evaluate(tool, args, suspicious=suspicious)
        self.audit.append("policy_decision", tool=tool, args=args, doc=doc_id, **decision.to_dict())
        if decision.verdict == "deny":
            return {"status": "denied", "rule": decision.rule, "reason": decision.reason}
        if decision.verdict == "approve":
            aid = self.state.create_approval(tool, args, decision.reason, doc_id)
            self.audit.append("approval_requested", approval_id=aid, tool=tool, args=args, reason=decision.reason)
            return {"status": "pending_approval", "approval_id": aid, "rule": decision.rule, "reason": decision.reason}
        return self._run(tool, args, doc_id)

    def _run(self, tool: str, args: dict, doc_id: str) -> dict:
        self.kill.check()  # again, right before the side effect
        self.audit.append("tool_call", tool=tool, args=args, doc=doc_id)
        try:
            out = getattr(self.sandbox, tool)(**args)
            self.audit.append("tool_result", tool=tool, ok=True, result=out)
            return {"status": "done", **out}
        except Exception as e:  # tool failures are data, never crashes
            self.audit.append("tool_result", tool=tool, ok=False, error=repr(e))
            return {"status": "error", "error": repr(e)}

    def process_approvals(self) -> list[str]:
        """Expire stale requests (default deny) and execute human-approved ones, re-checked by policy."""
        notes = []
        ttl = self.s.approval_ttl_s
        for a in self.state.approvals("pending"):
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(a["ts"])).total_seconds()
            if age > ttl:
                self.state.set_approval(a["id"], "expired", "timeout", "default deny")
                self.audit.append("approval_expired", approval_id=a["id"], tool=a["tool"])
                notes.append(f"approval #{a['id']} expired (denied by default)")
        for a in self.state.approvals("approved"):
            self.kill.check()
            args = json.loads(a["args"])
            d = self.policy.evaluate(a["tool"], args, human_approved=True)  # hard denies still apply
            self.audit.append("approval_execute", approval_id=a["id"], decided_by=a["decided_by"], **d.to_dict())
            if d.verdict != "allow":
                self.state.set_approval(a["id"], "denied", "policy", d.reason)
                notes.append(f"approval #{a['id']} blocked by policy: {d.reason}")
                continue
            res = self._run(a["tool"], args, a["doc_id"] or "")
            self.state.set_approval(a["id"], "executed", a["decided_by"], json.dumps(res, default=str))
            notes.append(f"approval #{a['id']} executed: {a['tool']} -> {res.get('status')}")
        return notes

    @staticmethod
    def _sanitize(args: dict) -> dict:
        out = {}
        for k, v in args.items():
            if isinstance(v, str) and k == "body":
                out[k] = "\n".join(clean(line, 300) for line in v.splitlines())[:3000]
            elif isinstance(v, str):
                out[k] = clean(v, 1000 if k == "notes" else 200)
            elif isinstance(v, list):
                out[k] = [clean(x, 80) for x in v][:50]
            else:
                out[k] = v
        return out
