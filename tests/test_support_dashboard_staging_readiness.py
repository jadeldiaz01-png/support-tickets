"""Acceptance-client tests. No external services or actual JWTs are used."""

from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPException
import importlib.util
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("checker", ROOT / "scripts/support_dashboard_staging_readiness.py")
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)
FIXTURE = ROOT / "examples/support-dashboard-staging-fixture.json"
TOKENS = ("a.sample.placeholder", "b.sample.placeholder", "c.sample.placeholder")


class SupportDashboardStagingReadinessTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(FIXTURE.read_text())
        self.a, self.b = checker.load_expectations(self.fixture)
        self.expected_dashboard_calls = [None, TOKENS[2], TOKENS[0], TOKENS[1]]
        self.calls = []

    def read(self, path, token):
        if path == "/health/ready":
            self.calls.append("ready")
            return 200, "", {"status": "database-ready", "production_authorized": "false"}
        self.assertEqual(path, "/v1/dashboards/tickets/summary?start=2026-10-01&end=2026-10-03")
        self.calls.append(token)
        if token is None:
            return 401, "", {"detail": "BEARER_TOKEN_REQUIRED"}
        if token == TOKENS[2]:
            return 403, "", {"detail": "POLICY_DENY"}
        side = self.a if token == TOKENS[0] else self.b
        return 200, "private, no-store", {**side, "generated_at": "2026-10-03T09:00:00Z"}

    def check_rejected(self, predicate, alter, code):
        def read(path, token):
            result = self.read(path, token)
            return alter(result) if predicate(path, token) else result

        with self.assertRaisesRegex(checker.Rejected, code):
            checker.accept(self.fixture, TOKENS, read=read)

    def test_five_read_checks_and_redacted_output(self):
        evidence = checker.accept(self.fixture, TOKENS, read=self.read)
        self.assertEqual(self.calls, ["ready", *self.expected_dashboard_calls])
        self.assertEqual(evidence["checks"], list(checker.CODES))
        self.assertEqual(evidence["runtime_provenance"], "OPERATOR_EVIDENCE_REQUIRED")
        self.assertIs(evidence["production_authorized"], False)
        self.assertNotIn("placeholder", json.dumps(evidence))
        self.assertNotIn("generated_at", json.dumps(evidence))

    def test_shapes_use_known_counts_and_utc_days(self):
        self.assertEqual(self.a["total_created"], 2)
        self.assertEqual(self.b["total_created"], 3)
        self.assertEqual(self.a["created_by_day"], [{"day": "2026-10-01", "count": 1}, {"day": "2026-10-02", "count": 1}])
        self.assertEqual(self.b["status_counts"]["RESOLVED"], 2)
        self.assertEqual(self.b["priority_counts"]["CRITICAL"], 1)

    def test_same_counts_fail_before_any_request(self):
        self.fixture["tenant_b"] = self.fixture["tenant_a"]
        with self.assertRaisesRegex(checker.Rejected, "SYNTHETIC_COUNTS_MUST_DIFFER"):
            checker.accept(self.fixture, TOKENS, read=self.read)
        self.assertEqual(self.calls, [])

    def test_wrong_tenant_summaries_are_rejected(self):
        self.check_rejected(lambda _p, t: t == TOKENS[0], lambda x: (200, x[1], {**self.b, "generated_at": x[2]["generated_at"]}), "TENANT_A_EXACT")

    def test_confidential_response_fields_and_boolean_counts_rejected(self):
        for field, value in (("customer_email", "sensitive"), ("total_created", True)):
            with self.subTest(field=field):
                self.check_rejected(lambda _p, t: t == TOKENS[1], lambda x: (x[0], x[1], {**x[2], field: value}), "TENANT_B_EXACT")

    def test_public_cache_and_wrong_auth_status_rejected(self):
        self.check_rejected(lambda _p, t: t == TOKENS[0], lambda x: (x[0], "public", x[2]), "TENANT_A_EXACT")
        self.check_rejected(lambda _p, t: t == TOKENS[2], lambda x: (200, x[1], x[2]), "SUPPORT_AGENT_DENIED")

    def test_no_redirects_and_allowlist_lock(self):
        with patch.object(checker, "build_opener") as opener:
            with self.assertRaisesRegex(checker.Rejected, "REQUEST_NOT_ALLOWLISTED"):
                checker.get("/v1/tickets")
            opener.assert_not_called()
        self.assertIsNone(checker.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org"))

    def test_private_directory_rejects_other_users_and_symlinks(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name, token in zip(checker.TOKEN_FILES, TOKENS):
                file = directory / name
                file.write_text(token)
                file.chmod(0o600)
            self.assertEqual(checker.secure_read_tokens(directory), TOKENS)
            directory.chmod(0o755)
            with self.assertRaisesRegex(checker.Rejected, "TOKEN_DIRECTORY_NOT_PRIVATE"):
                checker.secure_read_tokens(directory)
            directory.chmod(0o700)
            file = directory / checker.TOKEN_FILES[0]
            file.unlink()
            file.symlink_to(directory / checker.TOKEN_FILES[1])
            with self.assertRaisesRegex(checker.Rejected, "TOKEN_INPUT_UNAVAILABLE"):
                checker.secure_read_tokens(directory)


    def test_http_protocol_error_emits_static_cli_evidence(self):
        output, error = StringIO(), StringIO()
        with (
            patch.object(checker, "secure_read_tokens", return_value=TOKENS),
            patch.object(checker, "build_opener") as opener,
            redirect_stdout(output),
            redirect_stderr(error),
        ):
            opener.return_value.open.side_effect = HTTPException("synthetic diagnostics")
            result = checker.main(["--fixture", str(FIXTURE), "--token-dir", "unused"])
        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(json.loads(error.getvalue()), {
            "status": "FAIL", "check": "RESPONSE_UNAVAILABLE", "production_authorized": False,
        })
        self.assertNotIn("synthetic diagnostics", error.getvalue())
