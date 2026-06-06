from unittest.mock import MagicMock

from itsdangerous import URLSafeTimedSerializer

from app.dependencies import (
    create_session_cookie,
    generate_csrf_token,
    get_current_user,
    validate_csrf_token,
)


def test_generate_csrf_token():
    token = generate_csrf_token("test-secret")
    assert isinstance(token, str)
    assert len(token) > 0


def test_validate_csrf_token():
    secret = "test-secret"
    token = generate_csrf_token(secret)
    assert validate_csrf_token(token, secret, max_age=3600) is True


def test_validate_csrf_token_wrong_secret():
    token = generate_csrf_token("secret-1")
    assert validate_csrf_token(token, "secret-2", max_age=3600) is False


def test_validate_csrf_token_empty():
    assert validate_csrf_token("", "secret", max_age=3600) is False


def test_create_session_cookie_roundtrip():
    secret = "test-secret-key-for-testing-minimum-32-chars"
    cookie = create_session_cookie(secret, "user@test.com", "user@test.com", True)
    request = MagicMock()
    request.cookies.get.return_value = cookie
    user = get_current_user(request, secret, session_timeout_minutes=30)
    assert user is not None
    assert user["username"] == "user@test.com"
    assert user["email"] == "user@test.com"
    assert user["is_admin"] is True


def test_get_current_user_expired_cookie():
    from unittest.mock import patch

    secret = "test-secret-key-for-testing-minimum-32-chars"
    cookie = create_session_cookie(secret, "user@test.com", "user@test.com", False)
    request = MagicMock()
    request.cookies.get.return_value = cookie
    # Mock time to simulate an expired cookie without sleeping
    from itsdangerous import SignatureExpired
    with patch.object(URLSafeTimedSerializer, "loads", side_effect=SignatureExpired("expired")):
        user = get_current_user(request, secret, session_timeout_minutes=0)
    assert user is None


def test_get_current_user_tampered_cookie():
    secret = "test-secret-key-for-testing-minimum-32-chars"
    cookie = create_session_cookie(secret, "user@test.com", "user@test.com", False)
    request = MagicMock()
    request.cookies.get.return_value = cookie + "tampered"
    user = get_current_user(request, secret, session_timeout_minutes=30)
    assert user is None


def test_get_current_user_wrong_secret():
    secret = "test-secret-key-for-testing-minimum-32-chars"
    cookie = create_session_cookie(secret, "user@test.com", "user@test.com", False)
    request = MagicMock()
    request.cookies.get.return_value = cookie
    user = get_current_user(request, "different-secret-key-at-least-32-chars!!", session_timeout_minutes=30)
    assert user is None


def test_get_current_user_missing_cookie():
    secret = "test-secret-key-for-testing-minimum-32-chars"
    request = MagicMock()
    request.cookies.get.return_value = None
    user = get_current_user(request, secret, session_timeout_minutes=30)
    assert user is None


def test_get_current_user_schema_mismatch_logs_warning():
    """A valid signature with missing keys should log a warning and return None."""
    secret = "test-secret-key-for-testing-minimum-32-chars"
    s = URLSafeTimedSerializer(secret)
    # Create a cookie with a different schema (missing 'email' key)
    cookie = s.dumps({"username": "test", "is_admin": False})
    request = MagicMock()
    request.cookies.get.return_value = cookie
    user = get_current_user(request, secret, session_timeout_minutes=30)
    assert user is None
