# DNS Manager

Web interface for managing DNS A records on a VyOS router. Built for IT ops teams who want to manage DNS zones without touching the CLI.

![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/framework-FastAPI-009688)
![Docker](https://img.shields.io/badge/deploy-Docker-2496ED)

## What it does

- Manage DNS A records across multiple client domains from a web UI
- All changes go through the VyOS HTTP API (no SSH, no CLI commands)
- Audit trail on every DNS change with user attribution
- Logs to local syslog (for VM-level forwarding) and optionally a remote syslog host (for SIEM/Sentinel)
- Azure Entra ID SSO with admin role from group membership

## Stack

| Layer | Technology |
|-------|-----------|
| Backend | FastAPI with Jinja2 server-rendered templates |
| Auth | Azure Entra ID (MSAL), signed cookie sessions (itsdangerous) |
| DNS backend | VyOS HTTP API (authoritative domain config) |
| Audit | Syslog (local + optional remote) |
| Deployment | Docker (stateless, no database) |

## Quick start

### 1. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your values:

| Variable | Description | Required |
|----------|-------------|----------|
| `VYOS_API_URL` | VyOS router API URL (e.g. `https://10.0.0.1`) | Yes |
| `VYOS_API_KEY` | VyOS API key | Yes |
| `SECRET_KEY` | Random string for session signing (32+ chars) | Yes |
| `ENTRA_TENANT_ID` | Azure Entra ID tenant ID | Yes |
| `ENTRA_CLIENT_ID` | Azure Entra ID app registration client ID | Yes |
| `ENTRA_CLIENT_SECRET` | Azure Entra ID client secret | Yes |
| `ENTRA_REDIRECT_URI` | OAuth callback URL (e.g. `https://your-domain/callback`) | Yes |
| `ENTRA_ADMIN_GROUP_ID` | Azure Entra ID security group Object ID for admin role | Yes |
| `SYSLOG_HOST` | Remote syslog server for audit forwarding (in addition to local syslog) | No |
| `SYSLOG_PORT` | Remote syslog port (default: 514) | No |
| `SYSLOG_PROTOCOL` | Remote syslog protocol: `udp` or `tcp` (default: udp) | No |
| `SESSION_TIMEOUT_MINUTES` | Session expiry (default: 30) | No |
| `COOKIE_SECURE` | Set to `false` if not using HTTPS (default: true) | No |
| `VYOS_TLS_VERIFY` | Set to `false` for self-signed VyOS certs (default: true) | No |
| `DEV_MODE` | Enable dev mode login, testing only, do not use in production (default: false) | No |

### 2. Azure Entra ID setup

1. Register an application in the Azure Entra ID portal
2. Set the redirect URI to `https://your-domain/callback`
3. Create a client secret and note its value
4. Under **Token configuration**, add the `groups` optional claim to the **ID token**
5. Create a security group for admins (e.g. "DNS Admins") and note its Object ID for `ENTRA_ADMIN_GROUP_ID`
6. Assign users to the application

#### How admin role works

Admin status is determined by Azure Entra ID group membership, not by any local user database. At login, the app checks the `groups` claim in the user's ID token:

- If the user belongs to the security group matching `ENTRA_ADMIN_GROUP_ID`, they get `is_admin = true` in their session
- All other authenticated users get a standard (non-admin) session
- Admin users see an "Admin" badge in the nav and can perform privileged actions (e.g. adding/deleting DNS records)

To grant or revoke admin access, add or remove users from the security group in Entra ID. No app redeployment is needed — the change takes effect at next login.

> **Groups overage warning:** If a user belongs to more than ~200 groups, Azure returns a URL instead of the group list in the ID token. In this case the user will not receive admin role. This is logged as a warning on the server.

### 3. Run with Docker

```bash
docker compose up -d
```

The app will be available at `https://localhost` (or your server's hostname). A self-signed certificate is generated on first start. Users sign in via Microsoft SSO.

#### Using your own certificate

To replace the self-signed cert with a real one (e.g. the wildcard), drop your files into the `certs/` directory:

```bash
cp your-cert.crt certs/server.crt
cp your-cert.key certs/server.key
docker compose restart nginx
```

### 4. VyOS setup

The app needs the VyOS HTTP API and DNS forwarding configured. On your VyOS router:

```bash
# Enable the HTTPS API
set service https api keys id dns-manager key 'your-api-key-here'
set service https listen-address <router-ip>

# Add authoritative domains (one per client)
set service dns forwarding authoritative-domain example.com records a www address '192.168.1.10'
set service dns forwarding authoritative-domain internal.lab records a dc01 address '10.0.0.10'

# Commit and save
commit
save
```

The app manages records under `service dns forwarding authoritative-domain`. Domains must be created on VyOS first before they show up in the client selector.

For production, restrict API access to the Docker host IP:

```bash
# Only allow the app server to reach the API
set firewall name WAN-LOCAL rule 10 action accept
set firewall name WAN-LOCAL rule 10 source address <docker-host-ip>
set firewall name WAN-LOCAL rule 10 destination port 443
set firewall name WAN-LOCAL rule 10 protocol tcp
```

## Project structure

```
app/
  config.py           # Environment variable loading
  main.py             # FastAPI app factory
  schemas.py          # Pydantic input validation
  dependencies.py     # CSRF tokens, signed cookie sessions
  routes/
    auth.py           # Azure Entra ID SSO (MSAL)
    dns.py            # DNS record CRUD
  services/
    dns_service.py    # VyOS API client
    audit_service.py  # Syslog logger (local + optional remote)
  templates/          # Jinja2 HTML templates
static/
  style.css           # Grafana-style dark theme
tests/                # pytest test suite
```

## Audit logging

DNS changes and authentication events are recorded with:

- Timestamp, username, action type
- Domain, hostname, IP address (for DNS changes)
- Success/failure status

Logs go to:

- Local syslog (`/dev/log`, facility `local0`), automatically picked up if syslog forwarding is already configured on the VM
- Remote syslog (optional, RFC 5424), set `SYSLOG_HOST` to forward directly to a SIEM/Sentinel instance

## Maintainability

See [MAINTAINABILITY.md](MAINTAINABILITY.md) for architecture, test coverage, tooling, and known limitations.

## Security

Users authenticate through Azure Entra ID SSO (MSAL authorization code flow) and get a signed session cookie (`itsdangerous`, httponly, samesite=lax). Admin role is based on Entra ID security group membership. POST forms require a signed CSRF token. User input goes through Pydantic validation (RFC 952 hostnames, `ipaddress.IPv4Address` for IPs). The VyOS API key never leaves the server, and the app only touches DNS A record paths.

### Production hardening

- Set `COOKIE_SECURE=true` and run behind a reverse proxy with TLS
- Generate a strong `SECRET_KEY` (e.g. `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`)
- Firewall the VyOS API to only accept connections from the Docker host
- Use a dedicated VyOS API key for this application
- Configure `SYSLOG_HOST` for remote syslog forwarding, or rely on local syslog if the VM already forwards logs

## Running tests

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
pytest tests/ -q
```

## Development

To run locally without Docker:

```bash
pip install -r requirements.txt
uvicorn app.main:create_app --factory --reload --port 8000
```

### Dev mode (local auth bypass)

> Dev mode is for local testing only and must not be used in production. It bypasses Azure Entra ID SSO entirely and accepts hardcoded credentials.

Set `DEV_MODE=true` to skip all Entra ID configuration and log in with `admin` / `admin`:

```bash
DEV_MODE=true \
VYOS_API_URL=https://10.0.0.1 \
VYOS_API_KEY=your-key \
SECRET_KEY=your-32-char-minimum-secret-key-here \
COOKIE_SECURE=false \
uvicorn app.main:create_app --factory --reload --port 8000
```

The login page will show a username/password form instead of the Microsoft SSO button. The dev user gets admin privileges.

## License

[MIT](LICENSE)

---

Made by **Blake** and **Claude** -- one of us wrote the code, the other mass-produced the git commits. We'll let you guess who did what.
