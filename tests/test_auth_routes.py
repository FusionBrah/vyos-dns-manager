import os
from unittest.mock import MagicMock, patch

from itsdangerous import URLSafeTimedSerializer


def _flow_cookie():
    """Create a signed auth_flow cookie for tests."""
    s = URLSafeTimedSerializer(os.environ["SECRET_KEY"])
    return s.dumps({"state": "test-state", "code_verifier": "test-verifier"})


def _mock_callback(client, mock_result):
    """Set up auth_flow cookie and mock MSAL for callback tests."""
    client.cookies.set("auth_flow", _flow_cookie())
    return patch("app.routes.auth._build_msal_app", return_value=_msal_app(mock_result))


def _msal_app(result):
    mock_app = MagicMock()
    mock_app.acquire_token_by_auth_code_flow.return_value = result
    return mock_app


async def test_sign_in_page_returns_200(client):
    response = await client.get("/sign-in")
    assert response.status_code == 200
    assert "Sign in with Microsoft" in response.text


async def test_unauthenticated_redirects_to_sign_in(client):
    response = await client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/sign-in"


async def test_login_redirects_to_entra(client):
    mock_flow = {
        "auth_uri": "https://login.microsoftonline.com/test-tenant-id/oauth2/v2.0/authorize?client_id=test",
        "state": "test-state",
        "code_verifier": "test-verifier",
    }
    with patch("app.routes.auth._build_msal_app") as mock_build:
        mock_app = MagicMock()
        mock_app.initiate_auth_code_flow.return_value = mock_flow
        mock_build.return_value = mock_app
        response = await client.get("/login", follow_redirects=False)
    assert response.status_code == 302
    assert "login.microsoftonline.com" in response.headers["location"]
    assert "auth_flow" in response.cookies


async def test_login_msal_init_error_returns_503(client):
    with patch("app.routes.auth._build_msal_app", side_effect=Exception("connection refused")):
        response = await client.get("/login", follow_redirects=False)
    assert response.status_code == 503
    assert "unavailable" in response.text.lower()


async def test_login_msal_flow_error_returns_500(client):
    mock_flow = {"error": "invalid_client", "error_description": "Client ID is invalid"}
    with patch("app.routes.auth._build_msal_app") as mock_build:
        mock_app = MagicMock()
        mock_app.initiate_auth_code_flow.return_value = mock_flow
        mock_build.return_value = mock_app
        response = await client.get("/login", follow_redirects=False)
    assert response.status_code == 500
    assert "Client ID is invalid" in response.text


async def test_callback_without_flow_cookie_shows_error(client):
    response = await client.get("/callback?code=test", follow_redirects=False)
    assert response.status_code == 401
    assert "Login session not found" in response.text


async def test_callback_with_tampered_flow_cookie(client):
    client.cookies.set("auth_flow", "tampered-garbage-value")
    response = await client.get("/callback?code=test", follow_redirects=False)
    assert response.status_code == 401
    assert "Invalid login session" in response.text


async def test_callback_with_expired_flow_cookie(client):
    import time

    client.cookies.set("auth_flow", _flow_cookie())
    # The auth_flow cookie has a 600s max_age; we can't wait that long,
    # so we test the tampered path instead (see test above).
    # This test verifies the SignatureExpired path by creating a cookie with 0s max_age.
    s = URLSafeTimedSerializer(os.environ["SECRET_KEY"])
    flow_cookie = s.dumps({"state": "test-state"})
    time.sleep(1.1)
    client.cookies.set("auth_flow", flow_cookie)

    # Temporarily patch the max_age check to 0 is not feasible here,
    # so we verify by patching s.loads to raise SignatureExpired
    from itsdangerous import SignatureExpired
    with patch("app.routes.auth.URLSafeTimedSerializer.loads", side_effect=SignatureExpired("expired")):
        response = await client.get("/callback?code=test", follow_redirects=False)
    assert response.status_code == 401
    assert "expired" in response.text.lower()


async def test_callback_with_valid_code(client):
    mock_result = {
        "id_token_claims": {
            "preferred_username": "testuser@contoso.com",
            "email": "testuser@contoso.com",
            "groups": [],
        }
    }
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert "session" in response.cookies


async def test_callback_with_valid_code_logs_audit(client):
    mock_result = {
        "id_token_claims": {
            "preferred_username": "testuser@contoso.com",
            "email": "testuser@contoso.com",
            "groups": [],
        }
    }
    audit_svc = client._transport.app.state.audit_service
    with _mock_callback(client, mock_result), \
         patch.object(audit_svc, "log_auth_event") as mock_audit:
        await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    mock_audit.assert_called_once_with("testuser@contoso.com", "login_success", True)


async def test_callback_with_error(client):
    mock_result = {"error": "invalid_grant", "error_description": "Code expired"}
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    assert response.status_code == 401
    assert "Code expired" in response.text


async def test_callback_msal_exception_returns_503(client):
    client.cookies.set("auth_flow", _flow_cookie())
    with patch("app.routes.auth._build_msal_app", side_effect=Exception("network error")):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    assert response.status_code == 503
    assert "unavailable" in response.text.lower()


async def test_callback_missing_id_token_claims(client):
    mock_result = {"access_token": "some-token"}  # no id_token_claims, no error
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    assert response.status_code == 401
    assert "no identity claims" in response.text.lower()


async def test_callback_missing_username_claims(client):
    mock_result = {
        "id_token_claims": {
            "email": "user@contoso.com",
            # no preferred_username, no name
        }
    }
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    assert response.status_code == 401
    assert "identity claims incomplete" in response.text.lower()


async def test_callback_falls_back_to_name_claim(client):
    mock_result = {
        "id_token_claims": {
            "name": "Test User",
            "email": "testuser@contoso.com",
            "groups": [],
        }
    }
    s = URLSafeTimedSerializer(os.environ["SECRET_KEY"])
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    assert response.status_code == 303
    session_cookie = response.cookies.get("session")
    data = s.loads(session_cookie)
    assert data["username"] == "Test User"


async def test_callback_missing_groups_sets_not_admin(client):
    mock_result = {
        "id_token_claims": {
            "preferred_username": "user@contoso.com",
            "email": "user@contoso.com",
            # no "groups" key at all
        }
    }
    s = URLSafeTimedSerializer(os.environ["SECRET_KEY"])
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    session_cookie = response.cookies.get("session")
    data = s.loads(session_cookie)
    assert data["is_admin"] is False


async def test_logout_clears_session(client, admin_session_cookie):
    from app.dependencies import generate_csrf_token
    client.cookies.set("session", admin_session_cookie)
    csrf = generate_csrf_token(os.environ["SECRET_KEY"])
    response = await client.post("/logout", data={"csrf_token": csrf}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/sign-in"
    # Verify session cookie is deleted (set to empty with max-age=0)
    set_cookie = response.headers.get("set-cookie", "")
    assert "session=" in set_cookie


async def test_logout_get_not_allowed(client, admin_session_cookie):
    client.cookies.set("session", admin_session_cookie)
    response = await client.get("/logout", follow_redirects=False)
    assert response.status_code == 405


async def test_admin_group_sets_is_admin_true(client):
    s = URLSafeTimedSerializer(os.environ["SECRET_KEY"])
    mock_result = {
        "id_token_claims": {
            "preferred_username": "admin@contoso.com",
            "email": "admin@contoso.com",
            "groups": ["test-admin-group-id"],
        }
    }
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    session_cookie = response.cookies.get("session")
    data = s.loads(session_cookie)
    assert data["is_admin"] is True


async def test_non_admin_group_sets_is_admin_false(client):
    s = URLSafeTimedSerializer(os.environ["SECRET_KEY"])
    mock_result = {
        "id_token_claims": {
            "preferred_username": "user@contoso.com",
            "email": "user@contoso.com",
            "groups": ["some-other-group-id"],
        }
    }
    with _mock_callback(client, mock_result):
        response = await client.get("/callback?code=test&state=test-state", follow_redirects=False)
    session_cookie = response.cookies.get("session")
    data = s.loads(session_cookie)
    assert data["is_admin"] is False
