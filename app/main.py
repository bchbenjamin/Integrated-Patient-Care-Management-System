from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import ASGIApp, Scope, Receive, Send, Message
import uvicorn
import os
import secrets
import logging

from app.routers import auth, dashboard, ai, prescriptions, calendar_schedule, integrations, pharmacy, voice

logger = logging.getLogger(__name__)
app = FastAPI(title="Ease Health IPCMS", version="2.0.0")


class RoleBasedSessionMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                session = scope.get("session", {})
                user = session.get("user")
                max_age = None
                if user and isinstance(user, dict) and user.get("role") == "patient":
                    max_age = 2592000

                if max_age is not None:
                    headers = message.get("headers", [])
                    new_headers = []
                    for k, v in headers:
                        if k.lower() == b"set-cookie":
                            cookie_str = v.decode("latin-1")
                            if cookie_str.startswith("session="):
                                parts = cookie_str.split("; ")
                                new_parts = [
                                    p
                                    for p in parts
                                    if not (
                                        p.lower().startswith("max-age=") or p.lower().startswith("expires=")
                                    )
                                ]
                                new_parts.append(f"Max-Age={max_age}")
                                v = "; ".join(new_parts).encode("latin-1")
                        new_headers.append((k, v))
                    message["headers"] = new_headers

            await send(message)

        await self.app(scope, receive, send_wrapper)


app.add_middleware(RoleBasedSessionMiddleware)
APP_ENV = os.getenv("APP_ENV", "development").lower()
_session_secret = os.getenv("SESSION_SECRET")
if not _session_secret:
    if APP_ENV == "production":
        raise RuntimeError("SESSION_SECRET must be set in production.")
    _session_secret = secrets.token_urlsafe(48)
    logger.warning("SESSION_SECRET not set; using an ephemeral development-only key.")
if APP_ENV == "production" and (
    len(_session_secret.encode("utf-8")) < 32
    or _session_secret.lower().startswith(("replace-with", "change-me", "dev-secret"))
):
    raise RuntimeError("Production SESSION_SECRET must be at least 32 bytes and must not be a placeholder.")
SESSION_HTTPS_ONLY = os.getenv("SESSION_HTTPS_ONLY", str(APP_ENV == "production")).lower() in {
    "1",
    "true",
    "yes",
}
app.add_middleware(
    SessionMiddleware,
    secret_key=_session_secret,
    max_age=int(os.getenv("SESSION_MAX_AGE_SECONDS", "1209600")),
    same_site="lax",
    https_only=SESSION_HTTPS_ONLY,
)


@app.middleware("http")
async def add_cache_headers(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
    )
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    if APP_ENV == "production" and SESSION_HTTPS_ONLY:
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
    return response


app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(ai.router)
app.include_router(voice.router)
app.include_router(prescriptions.router)
app.include_router(calendar_schedule.router)
app.include_router(integrations.router)
app.include_router(pharmacy.router)


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok", "service": "ease-health"}


@app.get("/readyz", include_in_schema=False)
async def readyz():
    from app.core.db import get_connection

    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
        finally:
            conn.close()
        result = {"status": "ready", "database": "ok"}
        if os.getenv("LOCAL_LLM_REQUIRED", "false").lower() in {"1", "true", "yes"}:
            import urllib.request

            base = os.getenv("LOCAL_LLM_BASE_URL", "http://127.0.0.1:8080/v1").rstrip("/")
            urllib.request.urlopen(base + "/models", timeout=2).read()
            result["llm"] = "ok"
        return result
    except Exception:
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=503, content={"status": "not_ready", "database": "unavailable"})


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    user = request.session.get("user")
    if user:
        return RedirectResponse(f"/{user['role']}_dashboard")
    from fastapi.templating import Jinja2Templates

    templates = Jinja2Templates(directory="templates")
    return templates.TemplateResponse(request=request, name="index.html", context={"request": request})


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
