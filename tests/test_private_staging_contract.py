import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

STAGE = Path(__file__).resolve().parent.parent / "ops/private-staging"
TEST_DSN = "postgresql+psycopg://support_stage_runtime:" + "x" * 40 + "@support-db:5432/support_stage"


class PrivateStageContract(unittest.TestCase):
    def test_only_access_token_contains_api_claims(self):
        realm = json.loads((STAGE / "support-staging-realm.json").read_text())
        (client,) = realm["clients"]
        self.assertNotIn("users", realm)
        self.assertNotIn("secret", client)
        self.assertFalse(client["publicClient"])
        self.assertTrue(client["standardFlowEnabled"])
        for name in ("implicitFlowEnabled", "directAccessGrantsEnabled", "serviceAccountsEnabled"):
            self.assertFalse(client[name])
        self.assertEqual(client["redirectUris"], ["https://localhost:18502/oauth2callback"])
        self.assertEqual(client["attributes"]["pkce.code.challenge.method"], "S256")
        mappers = {m["name"]: m["config"] for m in client["protocolMappers"]}
        self.assertEqual(set(mappers), {"tenant_id", "support_role", "support-api-staging-audience"})
        self.assertEqual(mappers["support-api-staging-audience"]["included.custom.audience"], "support-api-staging")
        for m in mappers.values():
            self.assertEqual(m["access.token.claim"], "true")
            self.assertEqual(m["id.token.claim"], "false")

    def test_renderer_rejects_other_hosts_roles_and_injected_lines(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "runtime.env"
            for supplied in (
                TEST_DSN.replace("@support-db", "@other-db"),
                TEST_DSN.replace("support_stage_runtime", "support_stage_owner"),
                TEST_DSN + "\nUNEXPECTED=1",
                TEST_DSN + "?sslmode=disable",
                TEST_DSN.replace("x" * 40, "short"),
            ):
                with self.subTest(category=supplied == TEST_DSN):
                    res = self.run_renderer(target, supplied)
                    self.assertEqual(res.returncode, 1)
                    self.assertFalse(target.exists())
                    self.assertNotIn(supplied, res.stdout + res.stderr)

    @unittest.skipUnless(os.name == "posix", "staging deployment host is Linux")
    def test_renderer_uses_private_mode_and_refuses_overwrite_and_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "runtime.env"
            self.assertEqual(self.run_renderer(target, TEST_DSN + "\n").returncode, 0)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.run_renderer(target, TEST_DSN).returncode, 1)
            self.assertEqual(target.read_text(), "DATABASE_URL=" + TEST_DSN + "\n")
            target.unlink()
            other = Path(td) / "other"
            other.write_text("unchanged")
            target.symlink_to(other)
            self.assertEqual(self.run_renderer(target, TEST_DSN).returncode, 1)
            self.assertEqual(other.read_text(), "unchanged")

    def run_renderer(self, target, supplied):
        return subprocess.run(
            [sys.executable, str(STAGE / "render-runtime-env.py"), str(target)],
            input=supplied, capture_output=True, text=True, check=False,
        )
