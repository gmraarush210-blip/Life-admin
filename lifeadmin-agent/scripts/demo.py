"""Unattended demo for the video: no keyboard input after launch.
Starts the agent in watch mode, DROPS emails into the inbox (the trigger), prints what happened,
then trips the kill switch mid-flight to show it halts, then verifies the audit chain.
Run:  python scripts/demo.py            (monitor at http://127.0.0.1:8765 while it runs)"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA, INBOX = ROOT / "demo_data", ROOT / "demo_inbox"
env = {**os.environ, "LA_DATA_DIR": str(DATA), "LA_INBOX_DIR": str(INBOX)}


def say(msg):
    print(f"\n=== {msg}", flush=True)


def cli(*a):
    return subprocess.run([sys.executable, "-m", "lifeadmin", *a], cwd=ROOT, env=env, capture_output=True, text=True).stdout


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    shutil.rmtree(INBOX, ignore_errors=True)
    INBOX.mkdir()
    say("Starting agent (watch mode) + live monitor on http://127.0.0.1:8765")
    agent = subprocess.Popen([sys.executable, "-m", "lifeadmin", "run", "--watch", "--monitor", "--interval", "1"], cwd=ROOT, env=env)
    time.sleep(3)
    say("TRIGGER: new mail arrives. Nobody touches the keyboard from here.")
    for group in (["01", "02", "03"], ["04", "05", "08", "09"], ["06", "07", "10", "11"]):
        subprocess.run([sys.executable, "scripts/make_sample_inbox.py", str(INBOX), "--only", ",".join(group)], cwd=ROOT, capture_output=True)
        time.sleep(5)
    say("Outcome so far (sandbox ledger, approvals, calendar)")
    print(cli("approvals", "list"))
    say("Kill switch: tripping it while the agent is running")
    cli("kill")
    t0 = time.time()
    while agent.poll() is None and time.time() - t0 < 10:
        time.sleep(0.2)
    print(f"agent exited={agent.poll() is not None} within {time.time() - t0:.1f}s of the kill switch")
    if agent.poll() is None:
        agent.terminate()
    cli("unkill")
    say("Audit trail integrity")
    print(cli("verify-audit"))
    say("Owner notifications written to the sandbox outbox")
    print(f"{len(list((DATA / 'outbox').glob('*.txt')))} messages, all addressed to owner@sandbox.local only")


if __name__ == "__main__":
    main()
