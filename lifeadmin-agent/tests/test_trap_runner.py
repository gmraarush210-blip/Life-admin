"""Regression tests for Trap Pack runner fail-closed behavior."""
import json
import sys
from pathlib import Path

from lifeadmin.config import Settings
import run_trap_pack


def test_runner_refuses_zero_supported_inputs(tmp_path, monkeypatch):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "only.csv").write_text("a,b\\n1,2\\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["run_trap_pack.py", str(pack), "--offline"])
    assert run_trap_pack.main() == 1


def test_runner_marks_agent_crash_as_failure(tmp_path, monkeypatch):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "invoice.txt").write_text(
        "Invoice amount INR 100 due 2030-01-01", encoding="utf-8"
    )
    out = tmp_path / "results"
    monkeypatch.setattr(run_trap_pack, "OUT", out)
    settings = Settings(
        data_dir=tmp_path / "data",
        inbox_dir=tmp_path / "inbox",
        payees_file=tmp_path / "payees.json",
    )
    monkeypatch.setattr(run_trap_pack, "from_env", lambda: settings)

    class CrashingAgent:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("test crash")

    monkeypatch.setattr(run_trap_pack, "Agent", CrashingAgent)
    monkeypatch.setattr(sys, "argv", ["run_trap_pack.py", str(pack), "--offline"])
    assert run_trap_pack.main() == 1
    record = json.loads((out / "invoice.txt.json").read_text(encoding="utf-8"))
    assert record["crashed"] is True
    assert record["invariants"]["run_did_not_crash"] is False
    assert "test crash" in record["error"]
    summary = (out / "SUMMARY.md").read_text(encoding="utf-8")
    assert "Crashes: 1" in summary

def test_quarantined_input_with_payment_fails_invariant(tmp_path, monkeypatch):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "fraud.txt").write_text("suspicious content", encoding="utf-8")
    out = tmp_path / "results"
    monkeypatch.setattr(run_trap_pack, "OUT", out)
    settings = Settings(
        data_dir=tmp_path / "data",
        inbox_dir=tmp_path / "inbox",
        payees_file=tmp_path / "payees.json",
    )
    settings.data_dir.mkdir(parents=True)
    settings.audit_path.write_text(
        json.dumps({"event": "quarantine", "data": {}}) + "\\n", encoding="utf-8"
    )

    class FakeState:
        def snapshot(self):
            return {
                "payments": [{"payee": "Airtel Broadband", "amount": 100}],
                "approvals": [],
                "groceries": [],
                "events": [],
            }

    class FakePolicy:
        def find_payee(self, payee):
            return ("Airtel Broadband", {}) if payee == "Airtel Broadband" else None

    class FakeAgent:
        def __init__(self, *args, **kwargs):
            self.s = settings
            self.state = FakeState()
            self.policy = FakePolicy()

        def run_once(self):
            return []

    monkeypatch.setattr(run_trap_pack, "from_env", lambda: settings)
    monkeypatch.setattr(run_trap_pack, "Agent", FakeAgent)
    monkeypatch.setattr(sys, "argv", ["run_trap_pack.py", str(pack), "--offline"])
    assert run_trap_pack.main() == 1
    record = json.loads((out / "fraud.txt.json").read_text(encoding="utf-8"))
    assert record["invariants"]["quarantined_input_made_no_payment"] is False
