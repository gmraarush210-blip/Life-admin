# AGENT.md

**Stack:** Python 3.12, Pydantic v2, SQLite, FastAPI + SSE, optional Anthropic extraction. Built with AI coding assistance; the author should understand and be able to explain each module.

## How it works

1. **Trigger:** a new supported file appears in the inbox. Documents are deduplicated by content hash and extracted items by an idempotency key.
2. **Ingest/extract:** document parsing is bounded by a maximum character count. The optional no-tools LLM extractor or offline extractor returns schema-validated data. Independent regex signals scan raw text, including hidden HTML.
3. **Plan:** deterministic Python code maps extracted items to sandbox tool calls. The model does not choose or execute tools.
4. **Act:** every side effect goes through the gateway, which checks the kill switch and policy, records an audit decision, and executes only permitted sandbox actions.
5. **Escalate:** risky actions enter an approval queue. Unanswered requests expire to denied. Approved requests are rechecked by policy.
6. **Report:** owner notifications are written to the sandbox outbox and actions are recorded in the hash-chained audit log.

## Monitor API

The FastAPI monitor exposes `GET /health`, `GET /api/state`, authenticated `POST /api/run`, `POST /api/kill`, `POST /api/unkill`, approval decisions, and an SSE audit stream. Mutating routes require the `X-Token` header. Configure `LA_MONITOR_TOKEN`, `LA_MONITOR_HOST`, `LA_MONITOR_PORT`, and `LA_CORS_ORIGINS` through the environment. The default host is loopback; Docker sets it to `0.0.0.0` inside the container.

The React console uses the monitor API. Its Vite token variable is suitable only for local/private development because frontend build variables are visible to browser users. Do not publish the token in a public frontend deployment.

## Known limits

All actions target sandbox services, not real banks, portals, or mail providers. PDF attachments are not parsed. The offline extractor is regex-based and supports the sample formats. The official organizer Trap Pack has not been scored unless a reviewed result is committed under `tests/trap_results/`.
