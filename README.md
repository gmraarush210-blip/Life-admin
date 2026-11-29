# Life Admin Autopilot

**Agentware 2026 · Track 2: Life Admin**

Life Admin Autopilot watches an inbox for bills, renewals, travel confirmations and grocery lists. It extracts facts, plans actions in deterministic Python code, and performs permitted actions against sandbox services. Risky actions enter a human approval queue; unsafe or suspicious documents are quarantined. The project does not connect to real banks, spend real money, or send real email.

## Quick start

### 1. Start the Python agent and monitor

Requirements: Python 3.10+.

```bash
cd lifeadmin-agent
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
```

Set a private monitor token before starting the service.

Windows PowerShell:
```powershell
$env:LA_MONITOR_TOKEN = "replace-with-a-long-random-local-token"
$env:LA_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
python -m lifeadmin run --watch --monitor --offline
```

macOS/Linux:
```bash
export LA_MONITOR_TOKEN="replace-with-a-long-random-local-token"
export LA_CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
python -m lifeadmin run --watch --monitor --offline
```

The terminal prints the monitor URL and token. Open http://127.0.0.1:8765 for the built-in live monitor. Keep the terminal running. The offline extractor needs no API key. To use the optional Anthropic extractor, set `ANTHROPIC_API_KEY` and omit `--offline`.

### 2. Start the React operator console (optional)

In a second terminal, from the repository root:

```bash
npm install
```

Create a root-level `.env.local` (do not commit it):
```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8765
VITE_LA_MONITOR_TOKEN=the-same-local-token-printed-by-the-backend
```

Then run:
```bash
npm run dev
```

Open the Vite URL it prints. The console submits each document to the real Python processing pipeline and calls the authenticated backend kill/reset endpoints. It does not generate simulated run results. The React console is intended for local/private development: **never put the monitor token in a public Vercel deployment or any publicly served frontend bundle.** Use the token-protected built-in monitor for a local judge demo.

### 3. Run the sample demo and tests

From `lifeadmin-agent/`:
```bash
python scripts/demo.py
pytest -q
python -m lifeadmin verify-audit
```

The sample demo resets its own demo folders, runs sample documents, demonstrates approvals and the kill switch, and verifies the audit chain. Do not run it against personal data.

## Architecture

- `lifeadmin/pipeline.py`: inbox trigger, deduplication, extraction, deterministic planning and action orchestration.
- `lifeadmin/extract.py`: optional no-tools LLM extraction or offline rules; scans raw content for injection indicators.
- `lifeadmin/policy.py` and `tools.py`: policy decisions and the single gateway for side effects.
- `lifeadmin/state.py`: SQLite state, approvals and sandbox records.
- `lifeadmin/sandbox.py`: fake payment ledger, calendar, forms and owner outbox.
- `lifeadmin/audit.py`: append-only hash-chained JSONL audit log.
- `lifeadmin/killswitch.py`: persistent kill switch.
- `lifeadmin/monitor.py`: authenticated FastAPI controls, state endpoint and audit stream.
- `src/pages/Index.tsx`: React operator console for the monitor API.

## Safety and configuration

See [lifeadmin-agent/SAFETY.md](lifeadmin-agent/SAFETY.md) and [lifeadmin-agent/AGENT.md](lifeadmin-agent/AGENT.md). Copy `lifeadmin-agent/.env.example` to `lifeadmin-agent/.env` for backend settings. Never commit API keys, monitor tokens, local databases, audit logs or personal documents.

Default spending limits are denominated in INR and apply to sandbox actions. The React console's display-only step/budget fields do not change backend policy. Human approval is required for actions that exceed configured automatic limits; hard-denied actions cannot be approved.

## Trap Pack

Run the organizer-provided pack with:
```bash
cd lifeadmin-agent
python scripts/run_trap_pack.py path/to/trap-pack
```
The repository does not claim an official Trap Pack pass rate until the organizer pack has been run and the results manually compared with its answer key. See [Trap Pack notes](lifeadmin-agent/tests/TRAP_PACK_NOTES.md).

## License

MIT. See [LICENSE](LICENSE).
