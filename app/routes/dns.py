import logging

import httpx
from fastapi import APIRouter, Form, Request
from pydantic import ValidationError
from starlette.responses import HTMLResponse, RedirectResponse

from app.dependencies import generate_csrf_token, validate_csrf_token
from app.schemas import DNSRecordCreate, DNSRecordDelete

logger = logging.getLogger("dns-webgui.dns")

router = APIRouter()

VYOS_UNREACHABLE = "Cannot connect to VyOS router. Check connectivity and API configuration."
CSRF_INVALID = "Form token expired or invalid. Please try again."
ADMIN_REQUIRED = "Admin access required to modify DNS records."


def _validation_error_message(exc: ValidationError) -> str:
    return "; ".join(err["msg"] for err in exc.errors())


async def _check_admin_and_csrf(request: Request, domain: str,
                                csrf_token: str) -> HTMLResponse | None:
    """Return an error response if the user is not admin or CSRF is invalid, else None."""
    user = request.state.user
    if not user.get("is_admin"):
        return await _render_dns_page(request, domain, error=ADMIN_REQUIRED, status_code=403)
    if not validate_csrf_token(csrf_token, request.app.state.settings.secret_key):
        logger.warning("CSRF validation failed user=%s domain=%s", user["username"], domain)
        return await _render_dns_page(request, domain, error=CSRF_INVALID)
    return None


async def _log_audit(request: Request, **kwargs) -> None:
    try:
        await request.app.state.audit_service.log_dns_change(**kwargs)
    except OSError:
        logger.exception(
            "Audit logging failed for %s domain=%s hostname=%s",
            kwargs.get("action"), kwargs.get("domain"), kwargs.get("hostname"),
        )


@router.get("/", response_class=HTMLResponse)
async def dns_records_page(request: Request, domain: str | None = None):
    return await _render_dns_page(request, domain)


@router.post("/records/add", response_class=HTMLResponse)
async def add_record(request: Request,
                     domain: str = Form(...),
                     hostname: str = Form(...),
                     ip_address: str = Form(...),
                     csrf_token: str = Form(...)):
    if err := await _check_admin_and_csrf(request, domain, csrf_token):
        return err

    try:
        record = DNSRecordCreate(domain=domain, hostname=hostname, ip_address=ip_address)
    except ValidationError as e:
        return await _render_dns_page(request, domain, error=_validation_error_message(e))

    try:
        success = await request.app.state.dns_client.add_record(
            record.domain, record.hostname, record.ip_address
        )
    except httpx.HTTPError:
        logger.exception("VyOS unreachable during add_record domain=%s", domain)
        return await _render_dns_page(request, domain, error=VYOS_UNREACHABLE)

    await _log_audit(
        request,
        username=request.state.user["username"],
        action="create",
        domain=record.domain,
        hostname=record.hostname,
        ip_address=record.ip_address,
        success=success,
    )

    if success:
        return RedirectResponse(url=f"/?domain={domain}", status_code=303)
    return await _render_dns_page(request, domain, error="Failed to add record. Check VyOS connectivity.")


@router.post("/records/delete", response_class=HTMLResponse)
async def delete_record(request: Request,
                        domain: str = Form(...),
                        hostname: str = Form(...),
                        csrf_token: str = Form(...)):
    if err := await _check_admin_and_csrf(request, domain, csrf_token):
        return err

    try:
        record = DNSRecordDelete(domain=domain, hostname=hostname)
    except ValidationError as e:
        return await _render_dns_page(request, domain, error=_validation_error_message(e))

    try:
        records = await request.app.state.dns_client.get_records(domain)
        ip_address = next(
            (r["ip_address"] for r in records if r["hostname"] == hostname), "unknown"
        )
        success = await request.app.state.dns_client.delete_record(record.domain, record.hostname)
    except httpx.HTTPError:
        logger.exception("VyOS unreachable during delete_record domain=%s", domain)
        return await _render_dns_page(request, domain, error=VYOS_UNREACHABLE)

    await _log_audit(
        request,
        username=request.state.user["username"],
        action="delete",
        domain=record.domain,
        hostname=record.hostname,
        ip_address=ip_address,
        success=success,
    )

    if success:
        return RedirectResponse(url=f"/?domain={domain}", status_code=303)
    return await _render_dns_page(request, domain, error="Failed to delete record.")


async def _render_dns_page(request: Request, domain: str | None,
                           error: str | None = None, success: str | None = None,
                           status_code: int = 200):
    settings = request.app.state.settings
    dns_client = request.app.state.dns_client
    try:
        domains = await dns_client.get_domains()
        selected_domain = domain if domain in domains else (domains[0] if domains else None)
        records = await dns_client.get_records(selected_domain) if selected_domain else []
    except httpx.HTTPError:
        logger.exception("VyOS unreachable during _render_dns_page")
        domains, records, selected_domain = [], [], None
        if error is None:
            error = VYOS_UNREACHABLE

    csrf_token = generate_csrf_token(settings.secret_key)

    return request.app.state.templates.TemplateResponse("dns_records.html", {
        "request": request,
        "user": request.state.user,
        "domains": domains,
        "selected_domain": selected_domain,
        "records": records,
        "csrf_token": csrf_token,
        "error": error,
        "success": success,
        "active_page": "dns",
    }, status_code=status_code)
