import pytest

from app.config import Settings


def _base_env(monkeypatch):
    monkeypatch.setenv("VYOS_API_URL", "https://10.0.0.1")
    monkeypatch.setenv("VYOS_API_KEY", "test-key")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-testing-minimum-32-chars")
    monkeypatch.setenv("SYSLOG_HOST", "10.0.0.2")
    monkeypatch.setenv("ENTRA_TENANT_ID", "test-tenant-id")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("ENTRA_REDIRECT_URI", "http://localhost/callback")
    monkeypatch.setenv("ENTRA_ADMIN_GROUP_ID", "test-admin-group-id")


def test_settings_loads_from_env(monkeypatch):
    _base_env(monkeypatch)

    s = Settings()
    assert s.vyos_api_url == "https://10.0.0.1"
    assert s.vyos_api_key == "test-key"
    assert s.session_timeout_minutes == 30
    assert s.syslog_port == 514
    assert s.syslog_protocol == "udp"
    assert s.entra_tenant_id == "test-tenant-id"
    assert s.entra_client_id == "test-client-id"
    assert s.entra_admin_group_id == "test-admin-group-id"


def test_settings_requires_vyos_api_url(monkeypatch):
    _base_env(monkeypatch)
    monkeypatch.delenv("VYOS_API_URL", raising=False)

    with pytest.raises(Exception):
        Settings()


def test_settings_requires_entra_tenant_id(monkeypatch):
    _base_env(monkeypatch)
    monkeypatch.delenv("ENTRA_TENANT_ID", raising=False)

    with pytest.raises(ValueError, match="ENTRA_TENANT_ID"):
        Settings()


def test_secret_key_too_short(monkeypatch):
    _base_env(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", "tooshort")

    with pytest.raises(ValueError, match="at least 32 characters"):
        Settings()


def test_session_timeout_default(monkeypatch):
    _base_env(monkeypatch)
    monkeypatch.delenv("SESSION_TIMEOUT_MINUTES", raising=False)

    s = Settings()
    assert s.session_timeout_minutes == 30


def test_cookie_secure_parsing(monkeypatch):
    _base_env(monkeypatch)

    for val in ("true", "1", "yes"):
        monkeypatch.setenv("COOKIE_SECURE", val)
        s = Settings()
        assert s.cookie_secure is True, f"COOKIE_SECURE={val!r} should be True"

    monkeypatch.setenv("COOKIE_SECURE", "false")
    s = Settings()
    assert s.cookie_secure is False
