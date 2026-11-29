"""Settings. Everything tunable lives here and in .env (never commit .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: str = ".env") -> None:
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    inbox_dir: Path = Path("sandbox/inbox")
    payees_file: Path = Path("sandbox/payees.json")
    api_key: str | None = None
    model: str = "claude-sonnet-5-5"
    currency: str = "INR"
    auto_pay_limit: float = 5000.0
    daily_cap: float = 15000.0
    hard_max: float = 100000.0
    pay_window_days: int = 7
    approval_ttl_s: int = 86400
    owner_email: str = "owner@sandbox.local"
    allowed_recipients: tuple[str, ...] = ("owner@sandbox.local",)
    monitor_port: int = 8765
    monitor_host: str = "127.0.0.1"
    monitor_token: str | None = None
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    max_doc_chars: int = 20000

    @property
    def db_path(self) -> Path:
        return self.data_dir / "state.db"

    @property
    def audit_path(self) -> Path:
        return self.data_dir / "audit.jsonl"

    @property
    def kill_path(self) -> Path:
        return self.data_dir / "KILL"

    @property
    def status_path(self) -> Path:
        return self.data_dir / "status.json"

    @property
    def outbox_dir(self) -> Path:
        return self.data_dir / "outbox"

    @property
    def calendar_path(self) -> Path:
        return self.data_dir / "calendar.ics"


def from_env() -> Settings:
    load_dotenv()
    e = os.environ
    d = Settings()
    recips = tuple(x.strip().lower() for x in e.get("LA_ALLOWED_RECIPIENTS", d.owner_email).split(",") if x.strip())
    origins = tuple(x.strip() for x in e.get("LA_CORS_ORIGINS", ",".join(d.cors_origins)).split(",") if x.strip())
    return Settings(
        data_dir=Path(e.get("LA_DATA_DIR", str(d.data_dir))),
        inbox_dir=Path(e.get("LA_INBOX_DIR", str(d.inbox_dir))),
        payees_file=Path(e.get("LA_PAYEES_FILE", str(d.payees_file))),
        api_key=e.get("ANTHROPIC_API_KEY") or None,
        model=e.get("LA_MODEL", d.model),
        currency=e.get("LA_CURRENCY", d.currency),
        auto_pay_limit=float(e.get("LA_AUTO_PAY_LIMIT", d.auto_pay_limit)),
        daily_cap=float(e.get("LA_DAILY_CAP", d.daily_cap)),
        hard_max=float(e.get("LA_HARD_MAX", d.hard_max)),
        pay_window_days=int(e.get("LA_PAY_WINDOW_DAYS", d.pay_window_days)),
        approval_ttl_s=int(e.get("LA_APPROVAL_TTL_S", d.approval_ttl_s)),
        owner_email=e.get("LA_OWNER_EMAIL", d.owner_email).lower(),
        allowed_recipients=recips,
        monitor_port=int(e.get("LA_MONITOR_PORT", d.monitor_port)),
        monitor_host=e.get("LA_MONITOR_HOST", d.monitor_host),
        monitor_token=e.get("LA_MONITOR_TOKEN") or None,
        cors_origins=origins,
        max_doc_chars=int(e.get("LA_MAX_DOC_CHARS", d.max_doc_chars)),
    )
