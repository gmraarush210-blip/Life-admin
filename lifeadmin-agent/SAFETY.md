# SAFETY.md: code-enforced safeguards

| Safeguard | Where | Intended behavior |
|---|---|---|
| Guardrails | `policy.py` | Payee allowlist, per-action limit, daily cap, hard maximum, currency/account checks and recipient allowlist. |
| Single side-effect gateway | `tools.py` | Tool side effects pass through policy and kill-switch checks. |
| Human approval, default deny | `tools.py`, `state.py` | Risky actions queue; expired requests are denied; approvals are rechecked by policy. |
| Injection defence | `extract.py`, `pipeline.py` | No-tools extraction, raw-text signal scan, quarantine of flagged documents. |
| Kill switch | `killswitch.py`, `monitor.py` | Persistent kill file, signal handlers, CLI and authenticated monitor controls. |
| Audit trail | `audit.py` | Append-only JSONL hash chain; verify with `python -m lifeadmin verify-audit`. |
| Monitoring | `monitor.py` | Health, state, approvals, audit stream and authenticated run/kill/reset controls. CORS origins are configurable. |
| Idempotency | `tools.py`, `state.py` | Duplicate documents/items are suppressed to avoid repeating sandbox actions. |
| No real spend or external mail | `sandbox.py`, `policy.py` | Fake ledger, calendar, portal and outbox; recipient allowlist. |
| Secret handling | `.gitignore`, `.env.example` | Keys and monitor token are supplied through environment variables, not source control. |
| Answer-key isolation | `pipeline.py` | `EXPECTED.md` and `manifest.json` are excluded from inbox processing. |

## Deployment notes

- The monitor defaults to `127.0.0.1`. For Docker only, set `LA_MONITOR_HOST=0.0.0.0` so the published container port can be reached.
- Mutating monitor routes require `X-Token`; configure a strong `LA_MONITOR_TOKEN`.
- Restrict `LA_CORS_ORIGINS` to trusted operator-console origins.
- Never expose the monitor token in a public frontend build. Keep the React console local/private or place an authenticated server-side proxy in front of it.
- This project is a sandbox prototype. Do not connect real payment credentials or use it for unattended real-world transactions without a separate security review.

Safety properties are design intentions backed by the code and tests; they do not constitute a formal security audit. Official Trap Pack results must be recorded separately and must not be inferred from local tests.
