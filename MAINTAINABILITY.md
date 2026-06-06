# Maintainability Assessment

**Date:** 2026-02-20
**Codebase:** DNS-webgui (VyOS DNS Management Interface)
**App size:** ~800 LOC across 8 source files and 4 templates

---

## Summary

This is a lightweight, stateless codebase in good health. No database, no persistent storage — authentication is via Azure Entra ID SSO and audit logging goes to syslog. The code is clean, well-tested, fully linted, and type-checked. Architecture follows clear separation of concerns with consistent patterns throughout.

### Scorecard

| Dimension | Rating | Detail |
|---|---|---|
| Test coverage | Good | pytest suite with coverage threshold enforced |
| Linting | Excellent | Zero ruff issues (E, F, W, I, UP rules) |
| Type safety | Excellent | Zero mypy issues with strict settings |
| Architecture | Strong | Clean separation, app factory pattern, async throughout |
| Security | Strong | Entra ID SSO, CSRF, strict CSP, signed cookies |
| Docker/Deployment | Good | Stateless container, non-root, TLS termination, health check |
| Dev tooling | Adequate | ruff + mypy + pytest-cov configured; GitHub Actions for image builds |
| Technical debt | Low | No dead code, no unused imports, no known issues |

---

## Architecture

### Structure

```
Routes (app/routes/)          HTTP handling, CSRF, template rendering
Services (app/services/)      VyOS API calls, syslog audit logging
Validation (app/schemas.py)   Pydantic models with field validators
```

### Key patterns

- **App factory** (`create_app()`) with async context manager lifespan.
- **Dependency injection** via `app.state` — settings, DNS client, and audit service are initialised at startup and accessed through `request.app.state`. No global mutable state.
- **Async throughout** — `httpx` for VyOS API, `pytest-asyncio` for tests.
- **Server-rendered HTML** via Jinja2 — no frontend framework, no API-only endpoints.
- **Stateless** — no database, no persistent storage. Sessions are signed cookies. Audit goes to syslog.

### Request flow

1. Security headers middleware adds CSP, X-Frame-Options, etc.
2. Auth middleware decodes signed session cookie → `request.state.user` (or redirects to `/sign-in`).
3. Route handler processes the request, validates input via Pydantic, calls services.
4. Template renders the response.

---

## Security

### Authentication & sessions

- Azure Entra ID SSO via MSAL (authorization code flow).
- Admin role determined by Entra ID security group membership (`groups` claim in ID token).
- Signed cookie sessions using `itsdangerous.URLSafeTimedSerializer`.
- Cookies: `httponly=True`, `samesite="lax"` (required for cross-site redirect from Microsoft), configurable `secure` flag.
- Configurable session timeout (default: 30 minutes).

### CSRF protection

- `itsdangerous.URLSafeTimedSerializer` with 1-hour token expiry.
- All POST endpoints validate CSRF tokens.

### Input validation

- RFC 952 hostname validation via regex.
- IPv4 validation using `ipaddress.IPv4Address` with rejection of reserved addresses (loopback, link-local, multicast, broadcast).

### HTTP headers

```
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
Content-Security-Policy: default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self' https://login.microsoftonline.com; frame-ancestors 'none'
Cache-Control: no-store (non-static responses)
Strict-Transport-Security: max-age=63072000; includeSubDomains (via nginx)
```

---

## Testing

### Test patterns

- `httpx.AsyncClient` with ASGI transport for route tests.
- VyOS API calls mocked via `unittest.mock.patch` on `dns_client` methods.
- MSAL calls mocked for auth flow tests.
- Session cookies injected via `admin_session_cookie` / `user_session_cookie` fixtures.
- CSRF tokens extracted from rendered forms for POST tests.

---

## Docker & Deployment

### App container

- `python:3.12-slim` base image.
- Non-root `appuser` for runtime.
- Health check on `/sign-in` endpoint (30s interval, 3s timeout).
- Stateless — no volumes needed for the app container.
- No dev dependencies in production image.

### Nginx reverse proxy

- TLS 1.2/1.3 only with strong cipher suites (ECDHE-ECDSA/RSA with AES-GCM).
- HSTS with 2-year max-age.
- Self-signed cert auto-generated on first start.
- Proxy timeouts configured (connect 10s, read 30s).
- HTTP-to-HTTPS redirect on port 80.

### Resource limits

- App: 512MB memory limit.
- Nginx: 256MB memory limit.

---

## Dev Tooling

### Configured

| Tool | Purpose | Config |
|---|---|---|
| ruff | Linting + import sorting | `pyproject.toml` — E, F, W, I, UP rules, line-length 120 |
| mypy | Type checking | `pyproject.toml` — Python 3.12, `check_untyped_defs`, `warn_return_any` |
| pytest | Testing | `pyproject.toml` — `asyncio_mode = "auto"` |
| pytest-cov | Coverage | `pyproject.toml` — `fail_under = 70`, source = `app/` |

### Running quality checks

```bash
# All tests
pytest tests/ -q

# Tests with coverage
pytest tests/ --cov=app --cov-report=term-missing

# Linting
ruff check app/ tests/

# Type checking
mypy app/
```

---

## Known Limitations

These are architectural trade-offs, not defects:

1. **No quality-gate CI in repo** — quality gates (ruff, mypy, pytest) are configured but must be run manually; the GitHub Actions workflow only handles Docker image builds on tag push.

2. **Syslog integration untested** — the local and remote syslog forwarding paths are not covered by automated tests since they require a running syslog daemon. The syslog message formatting and log levels are tested via mocks. Local syslog gracefully skips if `/dev/log` is unavailable.

3. **Session state in cookies** — no server-side session revocation. Sessions expire based on the signed cookie's max_age. To force-revoke all sessions, rotate the `SECRET_KEY`.
