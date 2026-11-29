# SAFETY.md: code-enforced safeguards

| Safeguard | Where | What it guarantees (tested in `tests/test_core.py`) |
|---|---|---|
| **Guardrails** | `policy.py` | Payee allowlist; per-action limit; daily cap; hard max; currency check; document-vs-allowlist account check; unknown tools denied; messages only to allowed recipients. |
| **Single choke point** | `tools.py` | No side effect exists outside `Gateway.call`. |
| **Human approval, default deny** | `tools.py`, `state.py` | Risky actions queue; timeout = denied; approval re-runs policy, so a human cannot approve a hard-denied action. |
| **Injection defence** | `extract.py` | No-tools extraction; data-wrapped input; regex signals over raw text incl. hidden HTML/zero-width chars; any flag quarantines the document, all tools denied except owner notification. |
| **Kill switch** | `killswitch.py` | `KILL` file, SIGINT/SIGTERM, CLI, monitor button. Checked before every tool call and again right before each side effect. Demo: `scripts/demo.py`. |
| **Audit trail** | `audit.py` | Append-only JSONL: ingest → extraction → policy decision → tool call → result. SHA-256 hash chain; `verify-audit` detects edits. Secrets are redacted. |
| **Live monitoring** | `monitor.py` | Status, spend vs cap, approval queue, payments, SSE audit stream; localhost only; control endpoints need a token. |
| **Idempotency** | `tools.py`, `state.py` | Re-running or duplicate mail cannot double-pay. |
| **No spam / no real spend** | `sandbox.py` | Fake ledger and outbox; the agent can only message the owner. |
| **No secrets in repo** | `.gitignore`, `.env.example` | Keys come from the environment only. |
| **Answer-key isolation** | `pipeline.py` | `EXPECTED.md` and `manifest.json` are never read. |

Fails closed: extraction error → no action; unknown tool → deny; flagged document → quarantine.
