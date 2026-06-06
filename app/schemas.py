import ipaddress
import re

from pydantic import BaseModel, field_validator

HOSTNAME_PATTERN = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$")
DOMAIN_PATTERN = re.compile(
    r"^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?"
    r"(\.[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*$"
)


class _DNSRecordBase(BaseModel):
    domain: str
    hostname: str

    @field_validator("hostname")
    @classmethod
    def validate_hostname(cls, v: str) -> str:
        if not HOSTNAME_PATTERN.match(v):
            raise ValueError(
                "Hostname must be alphanumeric with hyphens, 1-63 characters, "
                "cannot start or end with hyphen"
            )
        return v

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, v: str) -> str:
        if not DOMAIN_PATTERN.match(v) or len(v) > 253:
            raise ValueError("Invalid domain name")
        return v


class DNSRecordCreate(_DNSRecordBase):
    ip_address: str

    @field_validator("ip_address")
    @classmethod
    def validate_ip(cls, v: str) -> str:
        try:
            addr = ipaddress.IPv4Address(v)
        except ipaddress.AddressValueError:
            raise ValueError("Invalid IPv4 address")
        if addr.is_unspecified or addr.is_loopback or addr.is_link_local or addr.is_multicast:
            raise ValueError("IP address must not be unspecified, loopback, link-local, or multicast")
        if v == "255.255.255.255":
            raise ValueError("IP address must not be a broadcast address")
        return v


class DNSRecordDelete(_DNSRecordBase):
    pass
