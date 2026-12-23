"""HTTP server: dashboard, its JSON API, and the WhatsApp bridge endpoint."""
import logging
import secrets
import time
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent import db, planner, users, vector_store
from agent.gateway import Gateway
from agent.memory import Memory
from channels.telegram_bot import TelegramChannel
from channels.whatsapp_bot import WhatsAppChannel
from config import settings

logger = logging.getLogger(__name__)

STATIC = Path(__file__).parent / "static"
TOKEN_TTL = 7 * 24 * 3600


class Login(BaseModel):
    password: str


class ChatIn(BaseModel):
    text: str


class SessionIn(BaseModel):
    title: str = ""


class FactIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class JobIn(BaseModel):
    kind: str = "reminder"
    text: str
    at: Optional[str] = None
    cron: Optional[str] = None


class EventIn(BaseModel):
    title: str
    start: str
    end: Optional[str] = None
    location: str = ""
    notes: str = ""
    remind_minutes_before: Optional[int] = Field(None, ge=0)


class WhatsAppIn(BaseModel):
    phone: str = Field(pattern=r"^\d{5,20}$")
    text: str
    is_self: bool = False
    name: Optional[str] = None


def create_app(gateway: Gateway, telegram: TelegramChannel, whatsapp: WhatsAppChannel) -> FastAPI:
    app = FastAPI(title=settings.agent_name, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    @app.post("/bridge/whatsapp/incoming")
    async def whatsapp_incoming(body: WhatsAppIn, x_bridge_secret: Optional[str] = Header(None)):
        if not whatsapp.valid_secret(x_bridge_secret):
            raise HTTPException(401, "bad bridge secret")
        return {
            "reply": await whatsapp.on_message(body.phone, body.text, body.is_self, body.name)
        }

    if settings.dashboard_enabled:
        _add_dashboard(app, gateway, telegram, whatsapp)
    return app


def _add_dashboard(
    app: FastAPI, gateway: Gateway, telegram: TelegramChannel, whatsapp: WhatsAppChannel
) -> None:
    password = settings.dashboard_password
    if not password:
        password = secrets.token_urlsafe(12)
        logger.warning("DASHBOARD_PASSWORD is not set. Password for this run: %s", password)

    tokens: Dict[str, float] = {}  # in memory: a restart logs everyone out
    login_limiter = users.RateLimiter()

    async def web_sender(user_id: str, text: str) -> None:
        """Nothing to push: the scheduler stores the text and the page polls."""

    gateway.register_sender("web", web_sender)

    def require_login(authorization: str = Header("")) -> None:
        token = authorization.removeprefix("Bearer ")
        if tokens.get(token, 0) < time.time():
            tokens.pop(token, None)
            raise HTTPException(401, "login required")

    def known_user(user: str = users.WEB_ADMIN) -> str:
        if user != users.WEB_ADMIN and not users.get(user):
            raise HTTPException(404, "no such user")
        return user

    @app.post("/api/login")
    def login(body: Login):
        if not login_limiter.allow("login", limit=10):
            raise HTTPException(429, "too many attempts, wait a minute")
        if not secrets.compare_digest(body.password.encode(), password.encode()):
            raise HTTPException(401, "wrong password")
        token = secrets.token_urlsafe(32)
        tokens[token] = time.time() + TOKEN_TTL
        return {"token": token}

    api = APIRouter(prefix="/api", dependencies=[Depends(require_login)])

    @app.exception_handler(ValueError)
    async def value_error(_, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @api.post("/logout")
    def logout(authorization: str = Header("")):
        tokens.pop(authorization.removeprefix("Bearer "), None)
        return {"ok": True}

    @api.get("/status")
    async def status():
        wa = await whatsapp.status()
        return {
            "agent_name": settings.agent_name,
            "language": settings.default_language,
            "provider": settings.llm_provider,
            "model": settings.model,
            "telegram": telegram.state,
            "whatsapp": wa,
            "shell": settings.shell_enabled,
            "email": settings.email_enabled,
            "access_list": bool(settings.allowed_users),
        }

    @api.get("/users")
    def list_users():
        users.ensure(users.WEB_ADMIN)
        rows = db.query(
            "SELECT id, name, language, timezone, last_seen FROM users ORDER BY last_seen DESC"
        )
        return [
            {
                **dict(r),
                "timezone": r["timezone"] or settings.timezone,
                "allowed": users.is_allowed(r["id"]),
                "admin": users.is_admin(r["id"]),
            }
            for r in rows
        ]

    # Chat. The dashboard writes only as web:admin; other users are read-only.

    @api.get("/chat")
    def chat_history(user: str = Depends(known_user), session: Optional[int] = None):
        memory = Memory(user)
        sessions = memory.sessions()
        if session is not None:
            if session not in {s["id"] for s in sessions}:
                raise HTTPException(404, "no such conversation")
            memory.session_id = session  # view only, does not switch the user
        return {
            "session": memory.session_id,
            "sessions": sessions,
            "messages": memory.transcript(),
        }

    @api.post("/chat")
    async def chat(body: ChatIn):
        return {"reply": await gateway.handle(users.WEB_ADMIN, body.text)}

    @api.post("/sessions")
    def new_session(body: SessionIn):
        return {"id": Memory(users.WEB_ADMIN).new_session(body.title)}

    @api.post("/sessions/{session_id}/switch")
    def switch_session(session_id: int):
        return _found(Memory(users.WEB_ADMIN).switch_session(session_id))

    # Memory, reminders and calendar of any user.

    @api.get("/memories")
    def memories(user: str = Depends(known_user), q: str = ""):
        if q.strip():
            return vector_store.search(user, q, limit=20)
        return vector_store.list_facts(user)

    @api.post("/memories")
    def add_memory(body: FactIn, user: str = Depends(known_user)):
        return {"id": vector_store.add(user, body.text.strip())}

    @api.delete("/memories/{memory_id}")
    def delete_memory(memory_id: int, user: str = Depends(known_user)):
        return _found(vector_store.delete(user, memory_id))

    @api.get("/jobs")
    def jobs(user: str = Depends(known_user)):
        return planner.list_jobs(user) + planner.failed_jobs(user)

    @api.post("/jobs")
    def add_job(body: JobIn, user: str = Depends(known_user)):
        return planner.create_job(user, body.kind, body.text, at=body.at, cron=body.cron)

    @api.delete("/jobs/{job_id}")
    def cancel_job(job_id: int, user: str = Depends(known_user)):
        return _found(planner.cancel_job(user, job_id))

    @api.get("/events")
    def events(user: str = Depends(known_user)):
        return planner.list_events(user)

    @api.post("/events")
    def add_event(body: EventIn, user: str = Depends(known_user)):
        return planner.add_event(user, **body.model_dump())

    @api.delete("/events/{event_id}")
    def delete_event(event_id: int, user: str = Depends(known_user)):
        return _found(planner.delete_event(user, event_id))

    @api.post("/whatsapp/logout")
    async def whatsapp_logout():
        try:
            await whatsapp.logout()
        except Exception as exc:
            raise HTTPException(502, str(exc) or "bridge not reachable") from None
        return {"ok": True}

    app.include_router(api)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def index():
        return FileResponse(
            STATIC / "index.html",
            headers={
                "Cache-Control": "no-cache",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; "
                "object-src 'none'; base-uri 'none'; form-action 'self'",
            },
        )


def _found(ok: bool) -> Dict[str, Any]:
    if not ok:
        raise HTTPException(404, "not found")
    return {"ok": True}
