import logging

import msal  # type: ignore[import-untyped]
from fastapi import APIRouter, Form
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse

from app.dependencies import create_session_cookie, validate_csrf_token

router = APIRouter()
logger = logging.getLogger("dns-webgui.auth")


def _build_msal_app(settings) -> msal.ConfidentialClientApplication:
    """Construct an MSAL ConfidentialClientApplication for the configured Entra ID tenant."""
    authority = f"https://login.microsoftonline.com/{settings.entra_tenant_id}"
    return msal.ConfidentialClientApplication(
        client_id=settings.entra_client_id,
        client_credential=settings.entra_client_secret,
        authority=authority,
    )


def _login_error(request: Request, error: str, status_code: int = 401):
    """Render the login page with an error message and clear the auth_flow cookie."""
    response = request.app.state.templates.TemplateResponse(
        "login.html",
        {"request": request, "error": error, "dev_mode": request.app.state.settings.dev_mode},
        status_code=status_code,
    )
    response.delete_cookie("auth_flow")
    return response


@router.get("/sign-in", response_class=HTMLResponse)
async def sign_in_page(request: Request):
    return request.app.state.templates.TemplateResponse(
        "login.html", {
            "request": request,
            "error": None,
            "dev_mode": request.app.state.settings.dev_mode,
        }
    )


@router.post("/dev-login")
async def dev_login(request: Request):
    """Handle username/password login in dev mode (admin/admin only)."""
    settings = request.app.state.settings
    if not settings.dev_mode:
        return RedirectResponse(url="/sign-in", status_code=303)

    form = await request.form()
    username = form.get("username", "")
    password = form.get("password", "")

    if username == "admin" and password == "admin":
        await request.app.state.audit_service.log_auth_event(username, "dev_login", True)
        session_value = create_session_cookie(
            settings.secret_key, username, email="admin@dev.local", is_admin=True
        )
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie(
            key="session",
            value=session_value,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            max_age=settings.session_timeout_minutes * 60,
        )
        return response

    return request.app.state.templates.TemplateResponse(
        "login.html", {
            "request": request,
            "error": "Invalid username or password",
            "dev_mode": True,
        },
        status_code=401,
    )


@router.get("/login")
async def login(request: Request):
    settings = request.app.state.settings
    try:
        msal_app = _build_msal_app(settings)
        flow = msal_app.initiate_auth_code_flow(
            scopes=[],
            redirect_uri=settings.entra_redirect_uri,
        )
    except Exception:
        logger.exception("Failed to initiate MSAL auth flow")
        return _login_error(
            request, "Authentication service is unavailable. Please try again later.", 503
        )

    if "error" in flow:
        return _login_error(
            request, flow.get("error_description", "Authentication error"), 500
        )

    # Store the auth flow in a signed cookie for /callback
    s = URLSafeTimedSerializer(settings.secret_key)
    flow_cookie = s.dumps(flow)
    response = RedirectResponse(url=flow["auth_uri"], status_code=302)
    response.set_cookie(
        key="auth_flow",
        value=flow_cookie,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=600,
    )
    return response


def _recover_auth_flow(request: Request, settings):
    """Deserialize the auth flow from the signed cookie, or return an error response."""
    flow_cookie = request.cookies.get("auth_flow")
    if not flow_cookie:
        return None, _login_error(request, "Login session not found. Please try again.")

    s = URLSafeTimedSerializer(settings.secret_key)
    try:
        return s.loads(flow_cookie, max_age=600), None
    except SignatureExpired:
        return None, _login_error(request, "Login session expired. Please try again.")
    except BadSignature:
        return None, _login_error(request, "Invalid login session. Please try again.")


def _exchange_auth_code(request: Request, settings, flow, query_params):
    """Exchange the authorization code for tokens via MSAL, or return an error response."""
    try:
        msal_app = _build_msal_app(settings)
        result = msal_app.acquire_token_by_auth_code_flow(flow, query_params)
    except Exception:
        logger.exception("Failed to exchange auth code for tokens")
        return None, _login_error(
            request, "Authentication service is unavailable. Please try again later.", 503
        )

    if "error" in result:
        return None, _login_error(request, result.get("error_description", "Login failed"))

    return result, None


def _extract_user_claims(request: Request, settings, result):
    """Extract username, email, and admin status from the ID token claims."""
    claims = result.get("id_token_claims")
    if not claims:
        logger.error("MSAL result missing id_token_claims despite no error key")
        return None, _login_error(request, "Authentication failed: no identity claims received.")

    username = claims.get("preferred_username") or claims.get("name")
    if not username:
        logger.warning("ID token missing preferred_username and name claims")
        return None, _login_error(request, "Authentication failed: identity claims incomplete.")

    email = claims.get("email", claims.get("preferred_username", ""))
    groups = claims.get("groups", [])

    if not isinstance(groups, list):
        logger.warning(
            "ID token 'groups' claim is not a list (possible groups overage). "
            "User %s will not receive admin role.", username
        )
        groups = []

    is_admin = settings.entra_admin_group_id in groups
    return {"username": username, "email": email, "is_admin": is_admin}, None


@router.get("/callback")
async def callback(request: Request):
    settings = request.app.state.settings

    flow, err = _recover_auth_flow(request, settings)
    if err:
        return err

    result, err = _exchange_auth_code(request, settings, flow, dict(request.query_params))
    if err:
        return err

    user_info, err = _extract_user_claims(request, settings, result)
    if err:
        return err

    await request.app.state.audit_service.log_auth_event(
        user_info["username"], "login_success", True
    )

    session_value = create_session_cookie(
        settings.secret_key, user_info["username"], user_info["email"], user_info["is_admin"]
    )
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(
        key="session",
        value=session_value,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_timeout_minutes * 60,
    )
    response.delete_cookie("auth_flow")
    return response


@router.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    return request.app.state.templates.TemplateResponse("about.html", {"request": request})


@router.post("/logout")
async def logout(request: Request, csrf_token: str = Form(...)):
    if not validate_csrf_token(csrf_token, request.app.state.settings.secret_key):
        return RedirectResponse(url="/sign-in", status_code=303)
    await request.app.state.audit_service.log_auth_event(
        request.state.user["username"], "logout", True
    )
    response = RedirectResponse(url="/sign-in", status_code=303)
    response.delete_cookie("session")
    return response
