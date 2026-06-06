import pytest
from pydantic import ValidationError

from app.schemas import DNSRecordCreate


def test_valid_dns_record():
    record = DNSRecordCreate(
        domain="EXAMPLE.internal",
        hostname="WEB-SRV-EXAMPLE-01",
        ip_address="10.255.1.2"
    )
    assert record.hostname == "WEB-SRV-EXAMPLE-01"


def test_invalid_ip_address():
    with pytest.raises(ValidationError):
        DNSRecordCreate(
            domain="EXAMPLE.internal",
            hostname="myhost",
            ip_address="999.999.999.999"
        )


def test_invalid_hostname_special_chars():
    with pytest.raises(ValidationError):
        DNSRecordCreate(
            domain="EXAMPLE.internal",
            hostname="host; rm -rf /",
            ip_address="10.0.0.1"
        )


def test_invalid_domain():
    with pytest.raises(ValidationError):
        DNSRecordCreate(
            domain="bad domain!",
            hostname="myhost",
            ip_address="10.0.0.1"
        )


def test_hostname_max_length():
    with pytest.raises(ValidationError):
        DNSRecordCreate(
            domain="EXAMPLE.internal",
            hostname="a" * 64,
            ip_address="10.0.0.1"
        )
