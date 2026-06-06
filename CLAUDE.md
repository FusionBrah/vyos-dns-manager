# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Run locally (no Docker)
pip install -r requirements.txt
uvicorn app.main:create_app --factory --reload --port 8000

# Run with Docker
docker compose up -d          # App at https://localhost:443

# Run all tests
pytest tests/ -q

# Run a single test file
pytest tests/test_dns_routes.py -v

# Run a single test
pytest tests/test_dns_routes.py::test_dns_page_shows_records -v

# Install dev dependencies (adds pytest, pytest-asyncio)
pip install -r requirements-dev.txt
```

## Architecture

FastAPI app using the **app factory pattern** (`app/main.py:create_app`). Server-rendered HTML via Jinja2 — no frontend framework, no API-only endpoints. Stateless — no database, no persistent storage.

### Structure

- **Routes** (`app/routes/`) — HTTP handling, CSRF validation, template rendering
- **Services** (`app/services/`) — VyOS API calls, audit logging (syslog)
- **Validation** (`app/schemas.py`) — Pydantic models with field validators

### Request flow

All services are initialized in the app factory and stored on `request.app.state`:
- `request.app.state.settings` — config from env vars
- `request.app.state.dns_client` — `VyOSClient` for DNS operations
- `request.app.state.audit_service` — syslog logger (local + optional remote)

Auth middleware decodes a signed session cookie (itsdangerous) and sets `request.state.user`. Authentication is via Azure Entra ID SSO (MSAL). CSRF tokens use `itsdangerous.URLSafeTimedSerializer`.

### Key patterns

- **Async throughout** — httpx for VyOS API, pytest-asyncio with `asyncio_mode = "auto"`
- **Audit logging** — every DNS change and auth event writes to local syslog (`/dev/log`) and optionally a remote syslog host (RFC 5424)
- **Input validation** — all user input goes through Pydantic models in `app/schemas.py` with RFC 952 hostname validation and `ipaddress.IPv4Address` for IPs
- **Signed cookie sessions** — `itsdangerous.URLSafeTimedSerializer` for session and CSRF tokens

### Testing pattern

Tests use `httpx.AsyncClient` with ASGI transport. VyOS API calls are mocked via `unittest.mock.patch` on `dns_client` methods. The `conftest.py` provides `admin_session_cookie` and `user_session_cookie` fixtures for authenticated requests.

## Commit conventions

- Do not include `Co-Authored-By` lines in commits for this repo
- Use conventional commit prefixes: `feat:`, `fix:`, `docs:`, `chore:`, `security:`

## Git remote

This repo is hosted on GitHub. Use the `gh` CLI for pull requests.

## Gotchas

- When adding or removing environment variables in `app/config.py`, always update `.env.example` to match
