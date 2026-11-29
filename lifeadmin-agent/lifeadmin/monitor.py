"""Live monitoring page + control endpoints (kill switch, approvals). Binds to localhost only."""
from __future__ import annotations

import asyncio
import json
import secrets
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse

from .audit import AuditLog
from .config import Settings
from .killswitch import KillSwitch
from .state import State

PAGE = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


def create_app(s: Settings, token: str | None = None) -> FastAPI:
    token = token or secrets.token_urlsafe(16)
    app = FastAPI(title="lifeadmin monitor", docs_url=None, redoc_url=None)
    state, kill = State(s.db_path), KillSwitch(s.kill_path)
    app.state.token = token

    def auth(x_token: str | None):
        if not x_token or not secrets.compare_digest(x_token, token):
            raise HTTPException(403, "bad token")

    @app.get("/", response_class=HTMLResponse)
    def index():
        return PAGE.replace("__TOKEN__", token)

    @app.get("/api/state")
    def api_state():
        status = json.loads(s.status_path.read_text()) if s.status_path.exists() else {}
        if kill.tripped():
            status["state"] = "halted"
        return {"status": status, "snapshot": state.snapshot(), "chain": AuditLog.verify(s.audit_path)[1]}

    @app.post("/api/kill")
    def api_kill(x_token: str | None = Header(default=None)):
        auth(x_token)
        kill.trip("monitor button")
        return {"ok": True}

    @app.post("/api/unkill")
    def api_unkill(x_token: str | None = Header(default=None)):
        auth(x_token)
        kill.reset()
        return {"ok": True}

    @app.post("/api/approvals/{aid}/{verb}")
    def api_decide(aid: int, verb: str, x_token: str | None = Header(default=None)):
        auth(x_token)
        if verb not in ("approve", "deny"):
            raise HTTPException(400, "verb must be approve or deny")
        if not state.decide_pending(aid, verb == "approve", "monitor"):
            raise HTTPException(409, "not pending")
        return {"ok": True}

    @app.get("/events")
    async def events(request: Request):
        async def gen():
            pos = 0
            if s.audit_path.exists():
                lines = s.audit_path.read_text().splitlines()[-600:]
                for ln in lines:
                    yield f"data: {ln}\n\n"
                pos = s.audit_path.stat().st_size
            while not await request.is_disconnected():
                if s.audit_path.exists() and s.audit_path.stat().st_size > pos:
                    with s.audit_path.open() as f:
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
    cfg = uvicorn.Config(app, host="127.0.0.1", port=s.monitor_port, log_level="warning")
    server = uvicorn.Server(cfg)
    if block:
        server.run()
    else:
        threading.Thread(target=server.run, daemon=True).start()
    return server
