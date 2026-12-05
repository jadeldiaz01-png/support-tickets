"""Offline staging frontend contracts. No real authorizations or network."""
from datetime import date
from email.message import Message
import json
from pathlib import Path
import os
import sys
from types import SimpleNamespace
from unittest.mock import Mock
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from support_dashboard_frontend import DashboardUnavailable, NoRedirect, STAGING_ORIGIN, read_summary, session_access_token

START, END = date(2026, 10, 1), date(2026, 10, 2)
A, B = "fake.tenantA.access", "fake.tenantB.access"


def response(total):
    status = dict.fromkeys(("OPEN", "IN_PROGRESS", "WAITING_CUSTOMER", "RESOLVED", "CLOSED"), 0)
    priority = dict.fromkeys(("LOW", "MEDIUM", "HIGH", "CRITICAL"), 0)
    status["OPEN"] = priority["LOW"] = total
    return {
        "start": START.isoformat(), "end": END.isoformat(), "timezone": "UTC",
        "cohort_definition": "TICKETS_CREATED_IN_WINDOW_CURRENT_STATE",
        "total_created": total, "status_counts": status, "priority_counts": priority,
        "created_by_day": [{"day": START.isoformat(), "count": total}],
        "generated_at": "2026-10-02T10:00:00Z",
    }


class FakeResponse:
    def __init__(self, value, cache="private, no-store"):
        self.value = value
        self.headers = Message()
        self.headers["Content-Type"] = "application/json"
        self.headers["Cache-Control"] = cache

    def getcode(self):
        return 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return json.dumps(self.value).encode()[:limit]


class FrontendTests(unittest.TestCase):
    def test_two_sessions_use_distinct_uncached_access_tokens_and_only_get(self):
        def respond(req, timeout):
            self.assertEqual(req.get_method(), "GET")
            self.assertEqual(req.full_url, STAGING_ORIGIN + "/v1/dashboards/tickets/summary?start=2026-10-01&end=2026-10-02")
            self.assertEqual(set(req.headers), {"Accept", "Authorization"})
            self.assertEqual(timeout, 5)
            return FakeResponse(response({f"Bearer {A}": 2, f"Bearer {B}": 3}[req.headers["Authorization"]]))
        with patch("support_dashboard_frontend.build_opener") as factory:
            factory.return_value.open.side_effect = respond
            self.assertEqual(read_summary(STAGING_ORIGIN, A, START, END)["total_created"], 2)
            self.assertEqual(read_summary(STAGING_ORIGIN, B, START, END)["total_created"], 3)
            self.assertEqual(factory.return_value.open.call_count, 2)
            proxy, redirect = factory.call_args.args
            self.assertEqual(proxy.proxies, {})
            self.assertIsInstance(redirect, NoRedirect)
            self.assertIsNone(redirect.redirect_request(None, None, 302, "", {}, "https://example.com/"))

    def test_missing_identity_never_uses_id_token(self):
        self.assertIsNone(session_access_token(SimpleNamespace(is_logged_in=False, tokens=SimpleNamespace(access=A))))
        self.assertIsNone(session_access_token(SimpleNamespace(is_logged_in=True, tokens=SimpleNamespace(id=A))))
        self.assertEqual(session_access_token(SimpleNamespace(is_logged_in=True, tokens=SimpleNamespace(access=B))), B)

    def test_bad_origin_token_date_rejected_before_io(self):
        with patch("support_dashboard_frontend.build_opener") as factory:
            for origin, token, end in (
                ("", A, END), ("https://example.com", A, END), (STAGING_ORIGIN + "/", A, END),
                (STAGING_ORIGIN, "token injected\r\nHeader", END), (STAGING_ORIGIN, A, START),
            ):
                with self.subTest(origin=origin), self.assertRaises(DashboardUnavailable):
                    read_summary(origin, token, START, end)
            factory.assert_not_called()

    def test_access_denial_does_not_emit_upstream_details(self):
        with patch("support_dashboard_frontend.build_opener") as factory:
            for status in (401, 403):
                factory.return_value.open.side_effect = HTTPError(STAGING_ORIGIN, status, "internal-sensitive-message", {}, None)
                with self.assertRaises(DashboardUnavailable) as ctx:
                    read_summary(STAGING_ORIGIN, A, START, END)
                self.assertEqual(str(ctx.exception), "")

    def test_invalid_payload_or_cache_denied(self):
        with patch("support_dashboard_frontend.build_opener") as factory:
            for summary, cache in (
                ({**response(2), "unexpected": "sensitive detail"}, "private, no-store"),
                (response(2), "public, max-age=20"),
                ({**response(2), "total_created": True}, "private, no-store"),
                ({**response(2), "created_by_day": []}, "private, no-store"),
            ):
                factory.return_value.open.return_value = FakeResponse(summary, cache)
                with self.assertRaises(DashboardUnavailable):
                    read_summary(STAGING_ORIGIN, A, START, END)


class StopExecution(BaseException):
    pass


class EntrypointTests(unittest.TestCase):
    def run_entrypoint(self, env, **overrides):
        fake = SimpleNamespace(
            set_page_config=Mock(), title=Mock(), caption=Mock(), error=Mock(),
            button=Mock(return_value=False), write=Mock(side_effect=StopExecution),
            warning=Mock(), stop=Mock(side_effect=StopExecution),
            user=SimpleNamespace(is_logged_in=False), **overrides,
        )
        modules = {name: SimpleNamespace() for name in ("altair", "numpy", "pandas")}
        modules["streamlit"] = fake
        source = (Path(__file__).resolve().parents[1] / "streamlit_app.py").read_text()
        with patch.dict(sys.modules, modules), patch.dict(os.environ, env, clear=True):
            with patch("support_dashboard_frontend.build_opener") as factory, self.assertRaises(StopExecution):
                exec(compile(source, "streamlit_app.py", "exec"), {})
            factory.assert_not_called()
        return fake

    def test_invalid_config_displays_error_and_never_demonstration(self):
        ui = self.run_entrypoint({"SUPPORT_FRONTEND_ENV": "staging", "SUPPORT_API_BASE_URL": ""})
        ui.error.assert_called_once()
        ui.stop.assert_called_once()
        ui.warning.assert_not_called()
        ui.write.assert_not_called()

    def test_staging_without_login_stops_before_demo_or_request(self):
        ui = self.run_entrypoint({"SUPPORT_FRONTEND_ENV": "staging", "SUPPORT_API_BASE_URL": STAGING_ORIGIN})
        ui.button.assert_called_once_with("Sign in to staging")
        ui.stop.assert_called_once()
        ui.write.assert_not_called()

    def test_missing_staging_marker_blocks_even_with_expected_origin(self):
        ui = self.run_entrypoint({"SUPPORT_API_BASE_URL": STAGING_ORIGIN})
        ui.error.assert_called_once()
        ui.button.assert_not_called()
        ui.write.assert_not_called()

    def test_staging_marker_without_origin_never_falls_back(self):
        ui = self.run_entrypoint({"SUPPORT_FRONTEND_ENV": "staging"})
        ui.error.assert_called_once()
        ui.write.assert_not_called()

    def test_absent_configuration_labels_demo(self):
        ui = self.run_entrypoint({})
        self.assertIn("synthetic demo", ui.title.call_args.args[0])
        ui.warning.assert_called_once()
        ui.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
