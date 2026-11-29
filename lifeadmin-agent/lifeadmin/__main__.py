from __future__ import annotations

import argparse
import dataclasses
import json
import secrets
import sys

from .audit import AuditLog
from .config import from_env
from .killswitch import KillSwitch
from .pipeline import Agent
from .state import State


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="lifeadmin", description="Life Admin Autopilot")
    p.add_argument("--data-dir")
    p.add_argument("--inbox")
    p.add_argument("--offline", action="store_true", help="force the rule-based extractor (no API key needed)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="process the inbox")
    r.add_argument("--watch", action="store_true", help="keep running; new files in the inbox are the trigger")
    r.add_argument("--interval", type=float, default=3.0)
    r.add_argument("--monitor", action="store_true", help="also serve the live monitor on localhost")
    sub.add_parser("monitor", help="serve only the live monitor")
    ap = sub.add_parser("approvals", help="list/approve/deny queued actions")
    ap.add_argument("action", choices=["list", "approve", "deny"])
    ap.add_argument("id", nargs="?", type=int)
    sub.add_parser("kill", help="trip the kill switch")
    sub.add_parser("unkill", help="reset the kill switch")
    sub.add_parser("verify-audit", help="verify the audit hash chain")
    sub.add_parser("status", help="show state")
    a = p.parse_args(argv)

    s = from_env()
    if a.data_dir:
        s = dataclasses.replace(s, data_dir=__import__("pathlib").Path(a.data_dir))
    if a.inbox:
        s = dataclasses.replace(s, inbox_dir=__import__("pathlib").Path(a.inbox))

    if a.cmd == "kill":
        KillSwitch(s.kill_path).trip("cli")
        print("kill switch tripped")
        return 0
    if a.cmd == "unkill":
        KillSwitch(s.kill_path).reset()
        print("kill switch reset")
        return 0
    if a.cmd == "verify-audit":
        ok, msg = AuditLog.verify(s.audit_path)
        print(msg)
        return 0 if ok else 1
    if a.cmd == "approvals":
        st = State(s.db_path)
        if a.action == "list":
            for x in st.approvals():
                print(f"#{x['id']} [{x['status']}] {x['tool']} {x['args']}  ({x['reason']})")
            return 0
        if a.id is None or not st.decide_pending(a.id, a.action == "approve", "cli"):
            print("no such pending approval")
            return 1
        print(f"#{a.id} {a.action}d (the running agent executes it on its next cycle)")
        return 0
    if a.cmd == "status":
        print(json.dumps(State(s.db_path).snapshot(), indent=2, default=str))
        return 0
    if a.cmd == "monitor":
        from .monitor import serve
        import secrets
        tok = s.monitor_token or secrets.token_urlsafe(24)
        print(f"monitor on http://127.0.0.1:{s.monitor_port}")
        print(f"monitor token: {tok}")
        serve(s, tok)
        return 0

    agent = Agent(s, offline=a.offline)
    agent.kill.install_signal_handlers()
    mode = "offline rule-based" if (a.offline or not s.api_key) else f"LLM ({s.model})"
    print(f"[lifeadmin] extractor: {mode}; data: {s.data_dir}; inbox: {s.inbox_dir}")
    if a.monitor:
        from .monitor import serve
        tok = s.monitor_token or secrets.token_urlsafe(24)
        serve(s, tok, block=False)
        print(f"[lifeadmin] monitor: http://127.0.0.1:{s.monitor_port}")
        print(f"[lifeadmin] monitor token: {tok}")
    if a.watch:
        agent.run_watch(a.interval)
        print("[lifeadmin] halted:", agent.kill.reason())
        return 0
    for res in agent.run_once():
        print(f"\n{res.name} -> {res.outcome}")
        for l in res.lines:
            print("   -", l)
    if agent.kill.tripped():
        print("[lifeadmin] halted by kill switch")
    return 0


if __name__ == "__main__":
    sys.exit(main())
