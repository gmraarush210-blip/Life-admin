# AGENT.md

**Stack:** Python 3.12, Pydantic v2 (schemas), SQLite (state), FastAPI + SSE (monitor), Anthropic API (optional extractor, default `claude-sonnet-5-5`, configurable via `LA_MODEL`). Built with AI coding assistance (Claude); the author understands and can explain every module.

## How it works
1. **Trigger:** a new file (`.eml`, `.txt`, `.html`, ...) appears in the inbox folder. Docs are deduplicated by content hash and items by (kind, vendor, amount, date, reference).
2. **Ingest/extract:** the document is parsed; a no-tools LLM call (or the offline extractor) returns JSON validated by a schema. Independent regex "injection signals" scan the raw text, including hidden HTML.
3. **Plan:** *deterministic code*, not the LLM, maps each item to tool calls (bill → calendar + pay if due within the pay window; renewal → calendar + draft + confirm; travel → calendar only; grocery → list).
4. **Act:** every call goes through `Gateway.call`: kill-switch check, policy verdict (`allow` / `approve` / `deny`), audit, run, audit result.
5. **Escalate:** `approve` verdicts enter an approval queue (CLI or monitor button). Unanswered requests expire to **denied**. Approved requests are re-checked by policy before they run.
6. **Report:** a summary goes to the owner (only allowed recipient) and everything is in the audit trail.

**Why the LLM does not choose actions:** the model reads hostile text, so it is confined to a typed extraction step. Autonomy comes from the loop running unattended end to end, with failures handled as data (fallback, fail-closed, quarantine), not from letting untrusted text steer tools.

## Known limits (honest)
Sandbox services stand in for real banks/portals (the Gateway is the seam where real clients plug in). PDF attachments are not parsed yet. The offline extractor is regex-based and handles the sample formats; the LLM extractor is more flexible.
