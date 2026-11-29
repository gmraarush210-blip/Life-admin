# Life-admin

**Life Admin Autopilot** is a safety-first assistant designed to reduce routine life-admin work. It watches an inbox for bills, renewals, travel details, and grocery information, extracts structured data, and routes proposed actions through deterministic policy checks.

The project has two parts:

- **Web app:** a React + TypeScript frontend built with Vite, Tailwind CSS, and shadcn/ui.
- **Local agent:** a Python 3.12 agent in `lifeadmin-agent/` with an offline rule-based extractor, optional LLM extraction, a local monitor, approval queue, and audit trail.

## Safety-first design

The language model is used for extraction, not to decide which tools to call. Deterministic application code plans actions, and every side effect passes through a gateway and policy checks.

- Risky actions require human approval; expired approvals are denied.
- Unknown or disallowed actions fail closed.
- Suspicious documents can be quarantined.
- The demo uses sandbox services and a fake ledger/outbox. It does **not** make real payments or send real messages.
- A kill switch and hash-chained audit log are included.

See [the agent safety notes](lifeadmin-agent/SAFETY.md) and [agent architecture](lifeadmin-agent/AGENT.md).

## Run the web app

Requirements: Node.js and pnpm.

```powershell
pnpm install
pnpm dev
```

Vite prints the local development URL in the terminal.

Useful checks:

```powershell
pnpm lint
pnpm build
```

## Run the local agent (Windows)

Requirements: Python 3.12.

Open PowerShell in `lifeadmin-agent/` and follow the complete [Windows setup and offline watcher guide](lifeadmin-agent/README.md).

Quick start after setup:

```powershell
python -m lifeadmin --offline run --watch --monitor
```

The monitor runs locally at `http://127.0.0.1:8765`. The offline mode uses the rule-based extractor and does not require an API key.

To create sample inbox files, run this from the `lifeadmin-agent/` directory:

```powershell
python scripts/make_sample_inbox.py
```

## Repository layout

```text
.
├── src/                 # React web app
├── public/              # Static web assets
└── lifeadmin-agent/     # Python agent, tests, scripts, and documentation
```

## Important limitations

- The included bank and portal integrations are sandbox services for demonstration; connect real services only after implementing and reviewing their authentication, permissions, and safety controls.
- PDF attachments are not currently parsed by the agent.
- The offline extractor is rule-based and supports the sample formats; optional LLM extraction is more flexible.

For agent-specific setup, commands, and troubleshooting, start with [lifeadmin-agent/README.md](lifeadmin-agent/README.md).
