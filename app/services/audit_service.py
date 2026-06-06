import logging
import logging.handlers
import socket
import sys


class AuditService:
    """Audit logger: forwards all events to local syslog and optionally to a remote syslog host."""

    def __init__(self, syslog_host: str | None, syslog_port: int = 514,
                 syslog_protocol: str = "udp"):
        self.syslog_logger = self._setup_syslog(syslog_host, syslog_port, syslog_protocol)
        if not self.syslog_logger.handlers:
            print(
                "WARNING: AuditService has no syslog handlers. "
                "Audit events will be written to stderr only. "
                "Configure SYSLOG_HOST for remote syslog or ensure /dev/log is available.",
                file=sys.stderr,
            )
            fallback = logging.StreamHandler(sys.stderr)
            fallback.setFormatter(logging.Formatter("dns-webgui: %(message)s"))
            self.syslog_logger.addHandler(fallback)

    def _setup_syslog(self, host: str | None, port: int,
                      protocol: str) -> logging.Logger:
        logger = logging.getLogger("dns-webgui.audit")
        logger.setLevel(logging.DEBUG)
        if not logger.handlers:
            formatter = logging.Formatter("dns-webgui: %(message)s")

            # Always log to local syslog (/dev/log) if available
            try:
                local_handler = logging.handlers.SysLogHandler(
                    address="/dev/log",
                    facility=logging.handlers.SysLogHandler.LOG_LOCAL0,
                )
                local_handler.setFormatter(formatter)
                logger.addHandler(local_handler)
            except (OSError, ConnectionError):
                print(
                    "WARNING: Local syslog (/dev/log) is not available. "
                    "Audit events will not be logged locally.",
                    file=sys.stderr,
                )

            # Optionally also forward to a remote syslog host
            if host:
                socktype = socket.SOCK_DGRAM if protocol == "udp" else socket.SOCK_STREAM
                try:
                    remote_handler = logging.handlers.SysLogHandler(
                        address=(host, port),
                        facility=logging.handlers.SysLogHandler.LOG_LOCAL0,
                        socktype=socktype,
                    )
                    remote_handler.setFormatter(formatter)
                    logger.addHandler(remote_handler)
                except (OSError, ConnectionError) as e:
                    print(
                        f"WARNING: Could not connect to remote syslog {host}:{port} ({protocol}): {e}. "
                        f"Remote syslog forwarding is disabled.",
                        file=sys.stderr,
                    )
        return logger

    async def log_dns_change(self, username: str, action: str, domain: str,
                             hostname: str, ip_address: str, success: bool) -> None:
        """Record a DNS change to syslog."""
        msg = (
            f'action="{action}" user="{username}" domain="{domain}" '
            f'hostname="{hostname}" ip="{ip_address}" success={str(success).lower()}'
        )
        level = logging.INFO if success else logging.WARNING
        self.syslog_logger.log(level, msg)

    async def log_auth_event(self, username: str, event: str, success: bool) -> None:
        """Forward an authentication event to syslog (local + optional remote)."""
        msg = f'auth_event="{event}" user="{username}" success={str(success).lower()}'
        level = logging.INFO if success else logging.WARNING
        self.syslog_logger.log(level, msg)
