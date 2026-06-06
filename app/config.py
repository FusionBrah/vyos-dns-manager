import logging
import os

logger = logging.getLogger("dns-webgui.config")


class Settings:
    def __init__(self):
        self.dev_mode = os.environ.get("DEV_MODE", "false").lower() in ("true", "1", "yes")
        self.vyos_api_url = self._require("VYOS_API_URL")
        self.vyos_api_key = self._require("VYOS_API_KEY")
        self.secret_key = self._require("SECRET_KEY")
        if len(self.secret_key) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters")
        self.session_timeout_minutes = self._parse_int("SESSION_TIMEOUT_MINUTES", "30")
        self.syslog_host = os.environ.get("SYSLOG_HOST", "")
        self.syslog_port = self._parse_int("SYSLOG_PORT", "514")
        self.syslog_protocol = os.environ.get("SYSLOG_PROTOCOL", "udp")
        self.cookie_secure = os.environ.get("COOKIE_SECURE", "true").lower() in ("true", "1", "yes")
        self.vyos_tls_verify = os.environ.get("VYOS_TLS_VERIFY", "true").lower() in ("true", "1", "yes")
        if not self.vyos_tls_verify:
            logger.warning("VYOS_TLS_VERIFY is disabled — VyOS API connections will not verify TLS certificates")
        # Azure Entra ID (not required in dev mode)
        if self.dev_mode:
            self.entra_tenant_id = ""
            self.entra_client_id = ""
            self.entra_client_secret = ""
            self.entra_redirect_uri = ""
            self.entra_admin_group_id = ""
        else:
            self.entra_tenant_id = self._require("ENTRA_TENANT_ID")
            self.entra_client_id = self._require("ENTRA_CLIENT_ID")
            self.entra_client_secret = self._require("ENTRA_CLIENT_SECRET")
            self.entra_redirect_uri = self._require("ENTRA_REDIRECT_URI")
            self.entra_admin_group_id = self._require("ENTRA_ADMIN_GROUP_ID")

    def _require(self, key: str) -> str:
        value = os.environ.get(key)
        if not value:
            raise ValueError(f"Required environment variable {key} is not set")
        return value

    @staticmethod
    def _parse_int(key: str, default: str) -> int:
        raw = os.environ.get(key, default)
        try:
            return int(raw)
        except ValueError:
            raise ValueError(f"Environment variable {key} must be an integer, got: {raw!r}") from None
