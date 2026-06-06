import os

import pytest


@pytest.fixture(autouse=True)
def set_env(monkeypatch):
    monkeypatch.setenv("VYOS_API_URL", "https://10.0.0.1")
    monkeypatch.setenv("VYOS_API_KEY", "test-key")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-testing-minimum-32-chars")
    monkeypatch.setenv("SYSLOG_HOST", "")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("VYOS_TLS_VERIFY", "false")
    monkeypatch.setenv("ENTRA_TENANT_ID", "test-tenant-id")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("ENTRA_REDIRECT_URI", "http://testserver/callback")
    monkeypatch.setenv("ENTRA_ADMIN_GROUP_ID", "test-admin-group-id")


@pytest.fixture
async def client(set_env):
    from httpx import ASGITransport, AsyncClient

    from app.main import create_app
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as c:
        yield c


@pytest.fixture
def admin_session_cookie():
    from app.dependencies import create_session_cookie
    return create_session_cookie(
        secret_key=os.environ["SECRET_KEY"],
        username="admin@contoso.com",
        email="admin@contoso.com",
        is_admin=True,
    )


@pytest.fixture
def user_session_cookie():
    from app.dependencies import create_session_cookie
    return create_session_cookie(
        secret_key=os.environ["SECRET_KEY"],
        username="user@contoso.com",
        email="user@contoso.com",
        is_admin=False,
    )
