import unittest
from pathlib import Path


class StagingPanelDynamicHomeTests(unittest.TestCase):
    def test_dynamic_user_has_a_private_runtime_home(self):
        unit = (
            Path(__file__).resolve().parents[1]
            / "ops/private-staging/recovery/jadel-support-staging-panel.service"
        ).read_text().splitlines()
        self.assertIn("DynamicUser=yes", unit)
        self.assertIn("RuntimeDirectory=jadel-support-staging-panel", unit)
        self.assertIn("RuntimeDirectoryMode=0700", unit)
        self.assertIn("Environment=HOME=/run/jadel-support-staging-panel", unit)
        self.assertIn("ProtectHome=yes", unit)
        self.assertIn("ProtectSystem=strict", unit)
        self.assertIn("IPAddressDeny=any", unit)
        self.assertIn("IPAddressAllow=localhost", unit)
        self.assertTrue(any("--server.address=127.0.0.1" in line for line in unit))
