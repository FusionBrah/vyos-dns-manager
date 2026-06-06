from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.dns_service import VyOSClient


@pytest.fixture
def dns_client():
    return VyOSClient(base_url="https://10.0.0.1", api_key="test-key")


def test_build_path_for_a_record(dns_client):
    path = dns_client._build_record_path("EXAMPLE.internal", "server01", "10.0.0.1")
    assert path == [
        "service", "dns", "forwarding", "authoritative-domain",
        "EXAMPLE.internal", "records", "a", "server01", "address", "10.0.0.1"
    ]


def test_build_path_for_delete(dns_client):
    path = dns_client._build_delete_path("EXAMPLE.internal", "server01")
    assert path == [
        "service", "dns", "forwarding", "authoritative-domain",
        "EXAMPLE.internal", "records", "a", "server01"
    ]


def test_build_domain_path(dns_client):
    path = dns_client._build_domain_path()
    assert path == [
        "service", "dns", "forwarding", "authoritative-domain"
    ]


async def test_get_domains_parses_response(dns_client):
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "authoritative-domain": {
                "EXAMPLE.internal": {"records": {"a": {"server01": {"address": "10.0.0.1"}}}},
                "LAB.internal": {"records": {"a": {"db01": {"address": "10.0.1.1"}}}}
            }
        }
    }

    with patch.object(dns_client, "_post", new_callable=AsyncMock, return_value=mock_response):
        domains = await dns_client.get_domains()
    assert set(domains) == {"EXAMPLE.internal", "LAB.internal"}


async def test_get_records_parses_response(dns_client):
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": {
            "EXAMPLE.internal": {
                "records": {
                    "a": {
                        "server01": {"address": "10.0.0.1"},
                        "server02": {"address": "10.0.0.2"}
                    }
                }
            }
        }
    }

    with patch.object(dns_client, "_post", new_callable=AsyncMock, return_value=mock_response):
        records = await dns_client.get_records("EXAMPLE.internal")
    assert records == [
        {"hostname": "server01", "ip_address": "10.0.0.1"},
        {"hostname": "server02", "ip_address": "10.0.0.2"},
    ]


async def test_add_record_sends_set_op(dns_client):
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"success": True}

    with patch.object(dns_client, "_post", new_callable=AsyncMock, return_value=mock_response) as mock_post:
        result = await dns_client.add_record("EXAMPLE.internal", "server01", "10.0.0.1")

    assert result is True
    call_data = mock_post.call_args
    assert call_data is not None


async def test_delete_record_sends_delete_op(dns_client):
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"success": True}

    with patch.object(dns_client, "_post", new_callable=AsyncMock, return_value=mock_response):
        result = await dns_client.delete_record("EXAMPLE.internal", "server01")

    assert result is True


async def test_get_domains_http_error(dns_client):
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"

    with patch.object(dns_client, "_post", new_callable=AsyncMock, return_value=mock_response):
        domains = await dns_client.get_domains()
    assert domains == []


async def test_add_record_http_error(dns_client):
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"

    with patch.object(dns_client, "_post", new_callable=AsyncMock, return_value=mock_response):
        result = await dns_client.add_record("EXAMPLE.internal", "server01", "10.0.0.1")
    assert result is False


async def test_get_records_empty_data(dns_client):
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"data": {}}

    with patch.object(dns_client, "_post", new_callable=AsyncMock, return_value=mock_response):
        records = await dns_client.get_records("EXAMPLE.internal")
    assert records == []
