# Contributing

What you need to know to maintain this codebase.

## Getting started

```bash
# Install dependencies
pip install -r requirements-dev.txt

# Copy and configure environment
cp .env.example .env
# Edit .env with your values (DEV_MODE=true for local development)

# Run locally
uvicorn app.main:create_app --factory --reload --port 8000

# Run with Docker
docker compose up -d    # App at https://localhost:443

# Run tests
pytest tests/ -q
```

## Project structure

```
app/
  main.py              # App factory, middleware, public path whitelist
  config.py            # Settings class, all env vars loaded here
  dependencies.py      # Session cookies, CSRF token helpers
  schemas.py           # Pydantic input validation (hostnames, IPs)
  routes/
    auth.py            # Sign-in, OAuth callback, logout
    dns.py             # DNS record listing, add, delete
  services/
    dns_service.py     # VyOS API client (async httpx)
    audit_service.py   # Syslog logging (local + optional remote)
  templates/
    base.html          # Base layout with nav
    login.html         # Sign-in page
    dns_records.html   # Main DNS management page
    about.html         # Version info page
static/
  style.css            # Grafana-inspired dark theme
  dns.js               # Domain selector, form spinner
tests/
  conftest.py          # Fixtures: client, session cookies, env vars
  test_*.py            # One file per module
```

## Environment variables

All env vars are loaded in `app/config.py`. If you add or remove one, update `.env.example` too.

| Variable | Required | Default | Notes |
|----------|----------|---------|-------|
| `VYOS_API_URL` | Always | | Router API endpoint |
| `VYOS_API_KEY` | Always | | API authentication key |
| `SECRET_KEY` | Always | | Min 32 characters. Signs sessions and CSRF tokens |
| `SESSION_TIMEOUT_MINUTES` | No | `30` | Session cookie expiry |
| `COOKIE_SECURE` | No | `true` | Set `false` for local HTTP dev |
| `VYOS_TLS_VERIFY` | No | `true` | Set `false` if VyOS uses self-signed cert |
| `SYSLOG_HOST` | No | | Remote syslog server (omit for local-only) |
| `SYSLOG_PORT` | No | `514` | |
| `SYSLOG_PROTOCOL` | No | `udp` | `udp` or `tcp` |
| `ENTRA_TENANT_ID` | Prod | | Azure Entra ID tenant |
| `ENTRA_CLIENT_ID` | Prod | | Azure app registration |
| `ENTRA_CLIENT_SECRET` | Prod | | OAuth client secret |
| `ENTRA_REDIRECT_URI` | Prod | | e.g. `https://your-domain/callback` |
| `ENTRA_ADMIN_GROUP_ID` | Prod | | Object ID of the admin security group |
| `DEV_MODE` | No | `false` | Bypasses SSO with hardcoded `admin/admin`. Do not enable in production. |

## Adding features

### New routes

1. Create or edit a file in `app/routes/`
2. Register the router in `app/main.py` (`app.include_router(...)`)
3. If the route should work without login, add it to `_PUBLIC_PATHS` in `app/main.py:42`
4. POST endpoints need CSRF validation (see `validate_csrf_token` in `dependencies.py`)

### Validation

All user input goes through Pydantic models in `app/schemas.py`. Put validators there, not in route handlers.

### Audit logging

Log every DNS change and auth event through `request.app.state.audit_service`. Follow the existing format:

```
action="create" user="jsmith" domain="example.com" hostname="web" ip="10.0.0.5" success=true
```

### Templates

Jinja2 with HTML autoescape enabled. Don't use the `|safe` filter. Context variables available in authenticated templates: `request`, `user`, `csrf_token`, `active_page`, `dev_mode`.

## Testing

```bash
pytest tests/ -q                            # All tests
pytest tests/test_dns_routes.py -v          # Single file
pytest tests/test_dns_routes.py::test_name -v  # Single test
pytest tests/ --cov=app --cov-report=html   # Coverage report (70% threshold)
```

Tests use `httpx.AsyncClient` with ASGI transport. VyOS API calls are mocked with `unittest.mock.patch` on `dns_client` methods.

Fixtures in `conftest.py`:
- `client` -- async test client
- `admin_session_cookie` -- pre-signed admin session
- `user_session_cookie` -- pre-signed regular user session

For new route tests, follow the same pattern: mock the VyOS client, use session cookie fixtures for auth, extract CSRF tokens from rendered forms for POST requests.

## Version bumps

The version lives in four places. Update all of them:

| File | What to change |
|------|---------------|
| `pyproject.toml:3` | `version = "x.y.z"` |
| `app/templates/about.html` | Display string |
| `CHANGELOG.md` | New release section |

## Commit conventions

Use conventional commit prefixes:

```
feat: add AAAA record support
fix: handle VyOS timeout on large zones
docs: update env var table in CONTRIBUTING.md
chore: bump httpx to 0.29.0
security: rotate default cipher suites
```

Do not include `Co-Authored-By` lines.

## Pull requests

This repo is on GitHub. Push a branch and open a pull request:

```bash
git push -u origin branch-name
gh pr create --title "feat: description here"
```

## Dependency updates

All dependencies in `requirements.txt` are pinned to exact versions. Check quarterly for security patches:

1. Bump the version in `requirements.txt` (or `requirements-dev.txt` for dev tooling)
2. Run `pytest tests/ -q` to check nothing breaks
3. Run `ruff check app/` and `mypy app/` to catch regressions

## Linting and type checking

```bash
ruff check app/        # Lint (rules: E, F, W, I, UP)
ruff format app/       # Auto-format
mypy app/              # Type check (strict mode, Python 3.12)
```

Both are configured in `pyproject.toml`. Line length is 120.

## Hardcoded values

These are baked into the code and may need changing for new deployments:

| Value | Location | Notes |
|-------|----------|-------|
| TLS cert CN `localhost` | `nginx/generate-cert.sh:16` | Change for your domain |
| "DNS Manager" branding | `base.html`, `login.html`, `about.html` | Page titles |
| CSP `form-action` allows `login.microsoftonline.com` | `app/main.py:35` | Required for Azure OAuth |
| CSRF token max age (3600s) | `app/dependencies.py:20` | |
| VyOS API timeout (10s) | `app/services/dns_service.py` | |

## CI/CD

`.github/workflows/docker-publish.yml` only runs on `v*` git tags. It builds a Docker image tagged with the semver version, then pushes to the GitHub Container Registry (ghcr.io).

To release: tag a commit, push the tag. The pipeline does the rest.

## Periodic maintenance

| Task | Frequency |
|------|-----------|
| Update pinned dependencies, check for CVEs | Quarterly |
| Rotate `SECRET_KEY` in production | Annually or on compromise (forces all sessions to expire) |
| Renew TLS certificate | Annually (self-signed, 365-day validity) |
| Review syslog audit logs | Weekly |
| Verify `DEV_MODE=false` in production `.env` | Each deployment |

## Security checklist

Before deploying to production:

- [ ] `DEV_MODE` is not set or is `false`
- [ ] `SECRET_KEY` is a unique, random string (>= 32 chars)
- [ ] `COOKIE_SECURE=true`
- [ ] `VYOS_TLS_VERIFY=true` (or using trusted certs)
- [ ] All Entra ID variables are set
- [ ] TLS certificate is valid for your domain
- [ ] Syslog is configured and receiving events
