import json
import logging

import httpx

logger = logging.getLogger(__name__)


class VyOSClient:
    """HTTP client for the VyOS configuration API."""

    def __init__(self, base_url: str, api_key: str, tls_verify: bool = True):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.tls_verify = tls_verify

    def _build_domain_path(self) -> list[str]:
        """Return the VyOS config path to the authoritative-domain container."""
        return ["service", "dns", "forwarding", "authoritative-domain"]

    def _build_record_path(self, domain: str, hostname: str, ip_address: str) -> list[str]:
        """Return the VyOS config path for a specific A record address."""
        return [
            "service", "dns", "forwarding", "authoritative-domain",
            domain, "records", "a", hostname, "address", ip_address,
        ]

    def _build_delete_path(self, domain: str, hostname: str) -> list[str]:
        """Return the VyOS config path for deleting all addresses under a hostname."""
        return [
            "service", "dns", "forwarding", "authoritative-domain",
            domain, "records", "a", hostname,
        ]

    async def _post(self, endpoint: str, data: dict) -> httpx.Response:
        """Send a POST request to the VyOS API."""
        async with httpx.AsyncClient(verify=self.tls_verify, timeout=10.0) as client:
            return await client.post(
                f"{self.base_url}/{endpoint}",
                data={"data": json.dumps(data), "key": self.api_key},
            )

    @staticmethod
    def _unwrap(data: dict, key: str) -> dict:
        """Unwrap VyOS API response that nests data under the last path element."""
        if key in data and isinstance(data[key], dict):
            return data[key]
        return data

    async def get_domains(self) -> list[str]:
        """Fetch the list of authoritative domains configured on the router."""
        response = await self._post("retrieve", {
            "op": "showConfig",
            "path": self._build_domain_path(),
        })
        if response.status_code != 200:
            logger.error("VyOS API error fetching domains: %d %s", response.status_code, response.text[:200])
            return []
        data = response.json().get("data", {})
        if isinstance(data, dict):
            data = self._unwrap(data, "authoritative-domain")
            return sorted(data.keys())
        return []

    async def get_records(self, domain: str) -> list[dict]:
        """Fetch all A records for the given domain."""
        response = await self._post("retrieve", {
            "op": "showConfig",
            "path": self._build_domain_path() + [domain],
        })
        if response.status_code != 200:
            logger.error("VyOS API error fetching records: %d %s", response.status_code, response.text[:200])
            return []
        data = response.json().get("data", {})
        data = self._unwrap(data, domain)
        a_records = data.get("records", {}).get("a", {})
        results = []
        for hostname, config in sorted(a_records.items()):
            address = config.get("address", "")
            if isinstance(address, list):
                for ip in address:
                    results.append({"hostname": hostname, "ip_address": ip})
            else:
                results.append({"hostname": hostname, "ip_address": address})
        return results

    async def add_record(self, domain: str, hostname: str, ip_address: str) -> bool:
        """Add an A record and save the configuration. Returns True on success."""
        response = await self._post("configure", {
            "op": "set",
            "path": self._build_record_path(domain, hostname, ip_address),
        })
        if response.status_code != 200:
            logger.error("VyOS API error adding record: %d %s", response.status_code, response.text[:200])
            return False
        await self._post("config-file", {"op": "save"})
        return True

    async def delete_record(self, domain: str, hostname: str) -> bool:
        """Delete an A record and save the configuration. Returns True on success."""
        response = await self._post("configure", {
            "op": "delete",
            "path": self._build_delete_path(domain, hostname),
        })
        if response.status_code != 200:
            logger.error("VyOS API error deleting record: %d %s", response.status_code, response.text[:200])
            return False
        await self._post("config-file", {"op": "save"})
        return True
