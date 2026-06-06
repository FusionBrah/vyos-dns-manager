import logging
from typing import TypedDict

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from starlette.requests import Request


class UserSession(TypedDict):
    username: str
    email: str
    is_admin: bool


def generate_csrf_token(secret_key: str) -> str:
    """Generate a time-signed CSRF token using the application secret key."""
    s = URLSafeTimedSerializer(secret_key)
    return s.dumps("csrf")


def validate_csrf_token(token: str, secret_key: str, max_age: int = 3600) -> bool:
    """Validate a CSRF token, returning False if missing, expired, or tampered with."""
    if not token:
        return False
    s = URLSafeTimedSerializer(secret_key)
    try:
        s.loads(token, max_age=max_age)
        return True
    except (BadSignature, SignatureExpired):
        return False


def create_session_cookie(secret_key: str, username: str, email: str, is_admin: bool) -> str:
    """Create a signed session cookie containing user claims."""
    s = URLSafeTimedSerializer(secret_key)
    return s.dumps({"username": username, "email": email, "is_admin": is_admin})


def get_current_user(request: Request, secret_key: str,
                     session_timeout_minutes: int) -> UserSession | None:
    """Decode the signed session cookie. Returns None if missing, expired, or tampered."""
    cookie = request.cookies.get("session")
    if not cookie:
        return None
    s = URLSafeTimedSerializer(secret_key)
    try:
        data = s.loads(cookie, max_age=session_timeout_minutes * 60)
    except (BadSignature, SignatureExpired):
        return None
    try:
        return {
            "username": data["username"],
            "email": data["email"],
            "is_admin": data["is_admin"],
        }
    except (KeyError, TypeError) as e:
        logging.getLogger("dns-webgui.auth").warning(
            "Session cookie has valid signature but unexpected payload: %s", e
        )
        return None
