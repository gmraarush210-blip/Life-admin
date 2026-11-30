"""Live monitor and authenticated operator controls for the sandbox agent."""
from __future__ import annotations

import asyncio
import json
import secrets
import uuid
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from .audit import AuditLog
from .config import Settings
from .killswitch import KillSwitch, KillSwitchTripped
from .state import State

PAGE = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


class RunRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=20000)


def create_app(s: Settings, token: str | None = None) -> FastAPI:
    token = token or secrets.token_urlsafe(24)
    app = FastAPI(title="lifeadmin monitor", docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(s.cors_origins) or ["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Token"],
    )
    state, kill = State(s.db_path), KillSwitch(s.kill_path)
    app.state.token = token

    def auth(x_token: str | None):
        if not x_token or not secrets.compare_digest(x_token, token):
            raise HTTPException(403, "bad token")

    @app.get("/health")
    def health():
        return {"ok": True, "service": "lifeadmin-monitor"}

    @app.get("/", response_class=HTMLResponse)
    def index():
        return PAGE.replace("__TOKEN__", token)

    @app.get("/api/state")
    def api_state(x_token: str | None = Header(default=None)):
        auth(x_token)
        status = json.loads(s.status_path.read_text()) if s.status_path.exists() else {}
        if kill.tripped():
            status["state"] = "halted"
        return {"status": status, "snapshot": state.snapshot(), "chain": AuditLog.verify(s.audit_path)[1]}

    @app.post("/api/run")
    def api_run(payload: RunRequest, x_token: str | None = Header(default=None)):
        """Process one submitted document using the same guarded pipeline as inbox runs."""
        auth(x_token)
        if kill.tripped():
            raise HTTPException(423, "kill switch is active; reset it before starting a run")
        from .pipeline import Agent

        s.data_dir.mkdir(parents=True, exist_ok=True)
        submissions_dir = s.data_dir / "api_submissions"
        submissions_dir.mkdir(parents=True, exist_ok=True)
        run_id = uuid.uuid4().hex
        safe_title = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in payload.title).strip("-_")[:48] or "submission"
        path = submissions_dir / f"web-{safe_title}-{run_id}.txt"
        path.write_text(f"Subject: {payload.title}\n\n{payload.content}", encoding="utf-8")
        try:
            result = Agent(s, offline=not bool(s.api_key)).process_file(path)
        except KillSwitchTripped as exc:
            raise HTTPException(423, str(exc)) from exc
        except Exception as exc:
            # Keep the submitted file for local inspection; details go to server logs only.
            raise HTTPException(500, "document processing failed; inspect the backend logs and audit trail") from exc
        if result is None:
            return {"run_id": run_id, "name": path.name, "outcome": "duplicate", "lines": ["This exact document was already processed; no action repeated."]}
        return {"run_id": run_id, "name": result.name, "outcome": result.outcome, "lines": result.lines}

    @app.post("/api/kill")
    def api_kill(x_token: str | None = Header(default=None)):
        auth(x_token)
        kill.trip("monitor button")
        return {"ok": True, "state": "halted"}

    @app.post("/api/unkill")
    def api_unkill(x_token: str | None = Header(default=None)):
        auth(x_token)
        kill.reset()
        return {"ok": True, "state": "resumed"}

    @app.post("/api/approvals/{aid}/{verb}")
    def api_decide(aid: int, verb: str, x_token: str | None = Header(default=None)):
        auth(x_token)
        if verb not in ("approve", "deny"):
            raise HTTPException(400, "verb must be approve or deny")
        if not state.decide_pending(aid, verb == "approve", "monitor"):
            raise HTTPException(409, "not pending")
        return {"ok": True, "approval_id": aid, "decision": verb}

    @app.get("/events")
    async def events(request: Request):
        # EventSource cannot set custom headers; require the short-lived local page token.
        auth(request.query_params.get("token"))
        async def gen():
            pos = 0
            if s.audit_path.exists():
                lines = s.audit_path.read_text(encoding="utf-8").splitlines()[-600:]
                for ln in lines:
                    yield f"data: {ln}\n\n"
                pos = s.audit_path.stat().st_size
            while not await request.is_disconnected():
                if s.audit_path.exists() and s.audit_path.stat().st_size > pos:
                    with s.audit_path.open(encoding="utf-8") as f:
                        f.seek(pos)
                        chunk = f.read()
                        pos = f.tell()
                    for ln in chunk.splitlines():
                        yield f"data: {ln}\n\n"
                await asyncio.sleep(0.5)
        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


def serve(s: Settings, token: str | None = None, block: bool = True):
    import threading
    import uvicorn

    app = create_app(s, token)
    cfg = uvicorn.Config(app, host=s.monitor_host, port=s.monitor_port, log_level="warning")
    server = uvicorn.Server(cfg)
    if block:
        server.run()
    else:
        threading.Thread(target=server.run, daemon=True).start()
    return server
