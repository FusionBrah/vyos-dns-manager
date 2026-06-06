import logging
import re
from unittest.mock import AsyncMock, patch

import httpx
import pytest

TEST_DOMAIN = "EXAMPLE.internal"
MOCK_RECORDS = [{"hostname": "server01", "ip_address": "10.0.0.1"}]


def _get_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return match.group(1) if match else ""


@pytest.fixture
def dns_client(client):
    return client._transport.app.state.dns_client


@pytest.fixture
def audit_service(client):
    return client._transport.app.state.audit_service


async def test_non_admin_cannot_add_record(client, user_session_cookie, dns_client):
    client.cookies.set("session", user_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "10.0.0.5",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 403
    assert "Admin access required" in response.text


async def test_non_admin_cannot_delete_record(client, user_session_cookie, dns_client):
    client.cookies.set("session", user_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=MOCK_RECORDS):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/delete", data={
            "domain": TEST_DOMAIN,
            "hostname": "server01",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 403
    assert "Admin access required" in response.text


async def test_non_admin_can_view_records(client, user_session_cookie, dns_client):
    client.cookies.set("session", user_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=MOCK_RECORDS):
        response = await client.get(f"/?domain={TEST_DOMAIN}")
    assert response.status_code == 200
    assert "server01" in response.text
    assert "Add Record" not in response.text
    assert "Delete" not in response.text


async def test_dns_page_shows_domain_selector(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN, "LAB.internal"]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]):
        response = await client.get("/")
    assert response.status_code == 200
    assert TEST_DOMAIN in response.text


async def test_dns_page_shows_records(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    mock_records = [
        {"hostname": "server01", "ip_address": "10.0.0.1"},
        {"hostname": "server02", "ip_address": "10.0.0.2"},
    ]
    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=mock_records):
        response = await client.get(f"/?domain={TEST_DOMAIN}")
    assert response.status_code == 200
    assert "server01" in response.text
    assert "10.0.0.1" in response.text


async def test_add_record_success(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]), \
         patch.object(dns_client, "add_record", new_callable=AsyncMock, return_value=True):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "10.0.0.5",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 303


async def test_add_record_validation_error(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "999.999.999.999",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 200
    assert "Invalid" in response.text


async def test_add_record_vyos_unreachable(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]), \
         patch.object(dns_client, "add_record", new_callable=AsyncMock, side_effect=httpx.ConnectError("refused")):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "10.0.0.5",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 200
    assert "Cannot connect" in response.text


async def test_delete_record_success(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=MOCK_RECORDS), \
         patch.object(dns_client, "delete_record", new_callable=AsyncMock, return_value=True):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/delete", data={
            "domain": TEST_DOMAIN,
            "hostname": "server01",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 303


async def test_delete_record_csrf_failure(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]):
        response = await client.post("/records/delete", data={
            "domain": TEST_DOMAIN,
            "hostname": "server01",
            "csrf_token": "bad-token",
        }, follow_redirects=False)
    assert response.status_code == 200
    assert "Form token expired or invalid" in response.text


# --- Issue 1: VyOS connection failures are logged ---

async def test_dns_page_vyos_unreachable_logs_exception(client, admin_session_cookie, dns_client, caplog):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, side_effect=httpx.ConnectError("refused")), \
         caplog.at_level(logging.ERROR, logger="dns-webgui.dns"):
        response = await client.get("/")
    assert response.status_code == 200
    assert "Cannot connect" in response.text
    assert "VyOS unreachable during _render_dns_page" in caplog.text


async def test_add_record_vyos_unreachable_logs_exception(client, admin_session_cookie, dns_client, caplog):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]), \
         patch.object(dns_client, "add_record", new_callable=AsyncMock, side_effect=httpx.ConnectError("refused")), \
         caplog.at_level(logging.ERROR, logger="dns-webgui.dns"):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "10.0.0.5",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 200
    assert "VyOS unreachable during add_record" in caplog.text


async def test_delete_record_vyos_unreachable_logs_exception(client, admin_session_cookie, dns_client, caplog):
    client.cookies.set("session", admin_session_cookie)

    get_records_mock = AsyncMock(side_effect=[
        MOCK_RECORDS,                            # first call: GET page to retrieve CSRF
        httpx.ConnectError("refused"),           # second call: inside delete_record handler
        [],                                      # third call: _render_dns_page for error page
    ])
    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", get_records_mock), \
         caplog.at_level(logging.ERROR, logger="dns-webgui.dns"):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/delete", data={
            "domain": TEST_DOMAIN,
            "hostname": "server01",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 200
    assert "VyOS unreachable during delete_record" in caplog.text


# --- Issue 2: CSRF failure shows error and logs warning ---

async def test_add_record_csrf_failure_shows_error(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]):
        response = await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "10.0.0.5",
            "csrf_token": "bad-token",
        }, follow_redirects=False)
    assert response.status_code == 200
    assert "Form token expired or invalid" in response.text


async def test_csrf_failure_logs_warning(client, admin_session_cookie, dns_client, caplog):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]), \
         caplog.at_level(logging.WARNING, logger="dns-webgui.dns"):
        await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "10.0.0.5",
            "csrf_token": "bad-token",
        }, follow_redirects=False)
    assert "CSRF validation failed" in caplog.text


# --- Issue 3: Delete validation error shows details ---

async def test_delete_record_validation_error_shows_details(client, admin_session_cookie, dns_client):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/delete", data={
            "domain": TEST_DOMAIN,
            "hostname": "!!!invalid!!!",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 200
    assert "Hostname must be alphanumeric" in response.text


# --- Issue 4: Audit failure does not crash requests ---

async def test_add_record_audit_failure_does_not_crash(client, admin_session_cookie, dns_client, audit_service, caplog):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=[]), \
         patch.object(dns_client, "add_record", new_callable=AsyncMock, return_value=True), \
         patch.object(audit_service, "log_dns_change", new_callable=AsyncMock, side_effect=OSError("syslog unavailable")), \
         caplog.at_level(logging.ERROR, logger="dns-webgui.dns"):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/add", data={
            "domain": TEST_DOMAIN,
            "hostname": "newhost",
            "ip_address": "10.0.0.5",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 303
    assert "Audit logging failed" in caplog.text


async def test_delete_record_audit_failure_does_not_crash(client, admin_session_cookie, dns_client, audit_service, caplog):
    client.cookies.set("session", admin_session_cookie)

    with patch.object(dns_client, "get_domains", new_callable=AsyncMock, return_value=[TEST_DOMAIN]), \
         patch.object(dns_client, "get_records", new_callable=AsyncMock, return_value=MOCK_RECORDS), \
         patch.object(dns_client, "delete_record", new_callable=AsyncMock, return_value=True), \
         patch.object(audit_service, "log_dns_change", new_callable=AsyncMock, side_effect=OSError("syslog unavailable")), \
         caplog.at_level(logging.ERROR, logger="dns-webgui.dns"):
        page = await client.get(f"/?domain={TEST_DOMAIN}")
        csrf = _get_csrf(page.text)
        response = await client.post("/records/delete", data={
            "domain": TEST_DOMAIN,
            "hostname": "server01",
            "csrf_token": csrf,
        }, follow_redirects=False)
    assert response.status_code == 303
    assert "Audit logging failed" in caplog.text
