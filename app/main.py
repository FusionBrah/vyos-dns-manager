from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.responses import HTMLResponse, RedirectResponse

from app.config import Settings
from app.dependencies import get_current_user
from app.services.audit_service import AuditService
from app.services.dns_service import VyOSClient


class TemplateRenderer:
    def __init__(self, template_dir: str):
        self.env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(["html"]),
        )

    def TemplateResponse(self, name: str, context: dict, status_code: int = 200):
        template = self.env.get_template(name)
        html = template.render(**context)
        return HTMLResponse(content=html, status_code=status_code)


async def _security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "form-action 'self' https://login.microsoftonline.com; frame-ancestors 'none'"
    )
    if not request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    return response


_PUBLIC_PATHS = {"/sign-in", "/login", "/dev-login", "/callback", "/about"}


async def _auth_middleware(request: Request, call_next):
    path = request.url.path
    if path in _PUBLIC_PATHS or path.startswith("/static/"):
        return await call_next(request)

    settings = request.app.state.settings
    user = get_current_user(request, settings.secret_key, settings.session_timeout_minutes)
    if not user:
        return RedirectResponse(url="/sign-in", status_code=303)

    request.state.user = user
    return await call_next(request)


def create_app() -> FastAPI:
    settings = Settings()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings

    _app_dir = Path(__file__).parent
    app.state.templates = TemplateRenderer(str(_app_dir / "templates"))

    app.state.audit_service = AuditService(
        syslog_host=settings.syslog_host or None,
        syslog_port=settings.syslog_port,
        syslog_protocol=settings.syslog_protocol,
    )
    app.state.dns_client = VyOSClient(
        base_url=settings.vyos_api_url,
        api_key=settings.vyos_api_key,
        tls_verify=settings.vyos_tls_verify,
    )

    static_dir = _app_dir.parent / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    from app.routes.auth import router as auth_router
    from app.routes.dns import router as dns_router

    app.include_router(auth_router)
    app.include_router(dns_router)

    app.middleware("http")(_security_headers_middleware)
    app.middleware("http")(_auth_middleware)

    return app
