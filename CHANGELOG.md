# Changelog

## Unreleased

## 1.1.0 - 2026-02-23

### Added

- Microsoft-branded sign-in button on the login page with official logo and styling
- Documentation for how admin role works via Entra ID group membership

### Fixed

- Dark mode browser extensions (e.g. Dark Reader) no longer override the built-in dark theme
- Error messages on the login page are now centered

### Security

- Non-admin users can no longer add or delete DNS records; mutation controls are hidden from the UI and enforced server-side with a 403 response
- Logout is now a POST request with CSRF validation, preventing cross-site logout attacks
- A warning is logged at startup when VyOS TLS certificate verification is disabled
- Self-signed certificate directory (`certs/`) is now gitignored to prevent private keys from being committed

## 1.0.1 - 2026-02-23

### Fixed

- CSRF token failures now show an inline error message instead of silently redirecting
- Audit logging failures no longer crash the request when syslog is unavailable
- Delete form validation now shows specific field errors instead of generic "Invalid input"
- VyOS connection errors no longer get overwritten when the error page also fails to reach VyOS

### Changed

- VyOS connection failures are logged with full exception tracebacks
- CSRF validation failures are logged as warnings with user and domain context

## 1.0.0 - 2026-02-20

### Added

- Web interface for managing DNS A records across multiple VyOS domains
- Azure Entra ID SSO authentication with admin role from group membership
- Audit logging to local syslog and optional remote syslog (RFC 5424)
- CSRF protection on all state-changing forms
- Input validation for hostnames (RFC 952) and IPv4 addresses
- Docker deployment with nginx reverse proxy and self-signed TLS
- Auto-generated self-signed certificates on first start
- Dev mode for local testing with hardcoded auth bypass
- Auto-submit domain selector dropdown
- Button spinner on form submission
- CI pipeline for Docker image publishing

### Changed

- Replaced SQLite database and local auth with Azure Entra ID SSO (stateless architecture)
- Always log to local syslog with optional remote forwarding (previously remote-only)

### Security

- Strict Content Security Policy headers on all responses
- HTTPOnly, SameSite=Lax signed session cookies
- OpenAPI/Swagger UI disabled in production
- Non-root container runtime user
- VyOS API key never exposed to end users
