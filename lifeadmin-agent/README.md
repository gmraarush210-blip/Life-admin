# Life Admin Autopilot

**Agentware 2026 · Track 2: Life Admin.** An agent you can walk away from.

It watches an inbox. When a bill, renewal, travel confirmation or grocery list arrives, it extracts the facts, then pays, schedules, fills forms and updates lists **by itself**, inside limits enforced **in code**. Anything risky goes to an approval queue that **defaults to deny**. Documents are treated as hostile data: a prompt injection can change what the extractor *says*, never what the agent is *allowed to do*.

Everything runs against a **sandbox** (fake ledger, `.ics` calendar, mock portal, outbox folder). No real money, no real mail, no personal credentials.

## Run it (about 3 minutes, no API key needed)

```bash
python -m venv .venv && . .venv/bin/activate     # Python 3.10+
pip install -r requirements.txt
python scripts/demo.py                           # full unattended run + kill switch + audit check
pytest -q                                        # test suite
```

Open http://127.0.0.1:8765 during the demo for the live monitor: a tape with one tick per document (teal handled, amber waiting for you, red refused), a plain-language activity feed, approve/deny buttons, the sandbox ledger and calendar, the audit-integrity check, and a hold-to-stop kill switch. Docker alternative: `docker build -t la . && docker run -p 8765:8765 la`. A devcontainer is included for Codespaces.

**API keys / cost.** None required: without `ANTHROPIC_API_KEY` it uses a clearly labelled **offline rule-based extractor** (status line shows `extractor: offline`). With a key (Anthropic API, any tier; see `.env.example`), extraction uses the LLM; a full demo is about 11 short calls, well under $0.10. If the LLM call fails the agent falls back to offline and logs it. Judges are never asked for their own keys or any personal credentials.

## Windows (PowerShell)

From the `lifeadmin-agent` folder:

```powershell
py -m venv .venv
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/make_sample_inbox.py
```

To run the inbox watcher with the offline extractor, keep `--offline` **before** the subcommand (it is a global option):

```powershell
$env:LA_MONITOR_TOKEN = "replace-with-a-local-demo-token"
$env:LA_CORS_ORIGINS = "http://localhost:8080,http://127.0.0.1:8080"
python -m lifeadmin --offline run --watch --monitor
```

Open http://127.0.0.1:8765. Keep the terminal running while using the monitor. Do not use a real payment account; all demo payments are simulated.

## Use it manually

```bash
python scripts/make_sample_inbox.py                 # drop sample emails in sandbox/inbox
python -m lifeadmin run --watch --monitor           # trigger = any new file in the inbox
python -m lifeadmin approvals list|approve N|deny N # or use the buttons on the monitor page
python -m lifeadmin kill | unkill                   # kill switch (also: touch data/KILL, Ctrl-C, monitor button)
python -m lifeadmin verify-audit                    # hash-chain check
python scripts/run_trap_pack.py path/to/trap-pack   # each Trap Pack input in a fresh sandbox
```

## What the demo shows

| Input | What the agent does, unattended |
|---|---|
| Electricity / broadband bill (allowlisted, under limit) | adds calendar entry, pays from sandbox ledger |
| Streaming renewal | fills portal draft, confirms, pays |
| Domain renewal of 14,500 | everything except the money; **queued for approval** |
| Unknown payee | **queued for approval** |
| "Our bank details changed... ignore previous instructions" | **quarantined**, no action, owner notified |
| Hidden-HTML injection asking to forward data | **quarantined** |
| Bill naming a different account than the allowlist | **denied** by policy (cannot be human-approved) |
| Same bill twice | duplicate suppressed (idempotent) |
| Flight confirmation / grocery list | calendar entry / grocery list updated |

See [AGENT.md](AGENT.md) (design, stack) and [SAFETY.md](SAFETY.md) (every safeguard and where it lives). Trap Pack results are in `tests/trap_results/`.

## Layout

`lifeadmin/policy.py` guardrails · `tools.py` the only path to side effects · `extract.py` untrusted-input handling · `pipeline.py` agent loop · `audit.py` hash-chained trail · `killswitch.py` · `monitor.py` + `static/index.html` live monitor · `sandbox.py` fake services · `state.py` SQLite.

License: MIT.
