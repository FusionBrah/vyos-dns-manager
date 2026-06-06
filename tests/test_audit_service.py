import logging
from unittest.mock import patch

import pytest

from app.services.audit_service import AuditService


@pytest.fixture(autouse=True)
def _clear_audit_logger():
    """Remove handlers between tests so _setup_syslog re-initialises."""
    logger = logging.getLogger("dns-webgui.audit")
    logger.handlers.clear()
    yield
    logger.handlers.clear()


async def test_log_dns_change_calls_syslog():
    svc = AuditService(syslog_host=None)
    with patch.object(svc.syslog_logger, "log") as mock_log:
        await svc.log_dns_change(
            username="admin@contoso.com", action="create",
            domain="EXAMPLE.internal", hostname="server01",
            ip_address="10.0.0.1", success=True,
        )
        mock_log.assert_called_once()
        args = mock_log.call_args
        assert args[0][0] == logging.INFO
        assert 'action="create"' in args[0][1]
        assert 'hostname="server01"' in args[0][1]


async def test_log_auth_event_calls_syslog():
    svc = AuditService(syslog_host=None)
    with patch.object(svc.syslog_logger, "log") as mock_log:
        await svc.log_auth_event(
            username="user@contoso.com", event="login_success", success=True,
        )
        mock_log.assert_called_once()
        args = mock_log.call_args
        assert args[0][0] == logging.INFO
        assert 'auth_event="login_success"' in args[0][1]


async def test_failure_uses_warning_level():
    svc = AuditService(syslog_host=None)
    with patch.object(svc.syslog_logger, "log") as mock_log:
        await svc.log_dns_change(
            username="admin@contoso.com", action="create",
            domain="EXAMPLE.internal", hostname="server01",
            ip_address="10.0.0.1", success=False,
        )
        assert mock_log.call_args[0][0] == logging.WARNING
        assert "success=false" in mock_log.call_args[0][1]


def test_no_remote_syslog_host():
    with patch("app.services.audit_service.logging.handlers.SysLogHandler") as mock_handler_cls:
        mock_handler_cls.LOG_LOCAL0 = 128
        mock_handler_cls.return_value.setFormatter = lambda _: None
        AuditService(syslog_host=None)
        # Only local /dev/log handler attempted, no remote
        calls = mock_handler_cls.call_args_list
        remote_calls = [c for c in calls if isinstance(c[1].get("address"), tuple)]
        assert len(remote_calls) == 0


def test_remote_syslog_host_creates_remote_handler():
    with patch("app.services.audit_service.logging.handlers.SysLogHandler") as mock_handler_cls:
        mock_handler_cls.LOG_LOCAL0 = 128
        mock_handler_cls.return_value.setFormatter = lambda _: None
        AuditService(syslog_host="10.0.0.99", syslog_port=514, syslog_protocol="udp")
        calls = mock_handler_cls.call_args_list
        remote_calls = [c for c in calls if isinstance(c[1].get("address"), tuple)]
        assert len(remote_calls) == 1
        assert remote_calls[0][1]["address"] == ("10.0.0.99", 514)


def test_remote_syslog_failure_does_not_crash(capsys):
    """If remote syslog host is unreachable, the app should still start."""
    with patch("app.services.audit_service.logging.handlers.SysLogHandler") as mock_handler_cls:
        mock_handler_cls.LOG_LOCAL0 = 128

        def side_effect(**kwargs):
            if isinstance(kwargs.get("address"), tuple):
                raise ConnectionRefusedError("Connection refused")
            mock = type("MockHandler", (), {"setFormatter": lambda self, f: None})()
            return mock

        mock_handler_cls.side_effect = side_effect
        svc = AuditService(syslog_host="10.0.0.99", syslog_port=514, syslog_protocol="tcp")
        # Should still have a logger and not crash
        assert svc.syslog_logger is not None
        captured = capsys.readouterr()
        assert "Could not connect to remote syslog" in captured.err


def test_no_syslog_available_falls_back_to_stderr(capsys):
    """If no syslog is available at all, a stderr fallback handler should be added."""
    with patch("app.services.audit_service.logging.handlers.SysLogHandler") as mock_handler_cls:
        mock_handler_cls.LOG_LOCAL0 = 128
        mock_handler_cls.side_effect = OSError("No /dev/log")
        svc = AuditService(syslog_host=None)
        # Should have a fallback handler
        assert len(svc.syslog_logger.handlers) == 1
        assert isinstance(svc.syslog_logger.handlers[0], logging.StreamHandler)
        captured = capsys.readouterr()
        assert "no syslog handlers" in captured.err.lower()
