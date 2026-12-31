import tempfile
import unittest
from pathlib import Path

from tests.helpers import Sandbox


class ManagerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = Sandbox(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_set_copies_assets_and_persists_explicit_resolution(self):
        before = self.s.entries()
        result = self.s.run("set", "red-sector", "--profile", "1080p", "--resolution", "2560x1600")
        self.assertIn("red-sector", result.stdout + result.stderr)
        state = self.s.state_values()
        self.assertEqual(state["THEME"], "red-sector")
        self.assertEqual(state["PROFILE"], "1080p")
        self.assertEqual(state["RESOLUTION"], "2560x1600")
        asset = self.s.esp / "limine-sidonia/red-sector/1080p.png"
        self.assertTrue(asset.is_file())
        self.assertEqual(asset.read_bytes(), b"fake-1080p-png")
        config = self.s.config.read_text()
        self.assertIn("interface_resolution: 2560x1600", config)
        self.assertEqual(before, self.s.entries())

    def test_apply_after_regeneration_is_idempotent(self):
        self.s.run("set", "red-sector", "--profile", "1080p")
        regenerated = (Path(__file__).parent / "fixtures/omarchy.conf").read_text()
        self.s.config.write_text(regenerated)
        self.s.run("apply")
        self.s.run("apply")
        config = self.s.config.read_text()
        self.assertEqual(config.count("# >>> limine-sidonia managed block >>>"), 1)
        self.assertNotIn("interface_branding: Omarchy Bootloader", config)
        self.assertIn("/Omarchy", self.s.entries())
        self.assertIn("/Windows Boot Manager", self.s.entries())

    def test_default_profile_resolution_is_saved(self):
        self.s.run("set", "red-sector", "--profile", "720p")
        self.assertEqual(self.s.state_values()["RESOLUTION"], "1280x720")
        self.assertIn("interface_resolution: 1280x720", self.s.config.read_text())

    def test_invalid_arguments_do_not_change_config(self):
        before = self.s.config.read_bytes()
        cases = [
            ("set", "missing", "--profile", "1080p"),
            ("set", "red-sector", "--profile", "4k"),
            ("set", "red-sector", "--profile", "1080p", "--resolution", "1920"),
        ]
        for args in cases:
            with self.subTest(args=args):
                result = self.s.run(*args, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(before, self.s.config.read_bytes())

    def test_missing_asset_checksum_aborts_before_config_change(self):
        (self.s.assets / "red-sector/1080p.png").write_bytes(b"corrupt")
        before = self.s.config.read_bytes()
        result = self.s.run("set", "red-sector", "--profile", "1080p", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum", result.stderr.lower())
        self.assertEqual(before, self.s.config.read_bytes())
        self.assertFalse((self.s.esp / "limine-sidonia").exists())

    def test_config_outside_esp_is_rejected(self):
        outside = self.s.root / "outside.conf"
        outside.write_text("timeout: 1\n/Entry\n")
        result = self.s.run("set", "red-sector", "--profile", "1080p", env={"SIDONIA_CONFIG": outside}, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ESP", result.stderr)

    def test_ambiguous_unconfigured_layout_is_rejected(self):
        result = self.s.run(
            "apply", env={"SIDONIA_ESP": "", "SIDONIA_CONFIG": ""}, check=False
        )
        self.assertNotEqual(result.returncode, 0)

    def test_failed_atomic_write_keeps_original_config(self):
        before = self.s.config.read_bytes()
        result = self.s.run(
            "set", "red-sector", "--profile", "1080p",
            env={"SIDONIA_TEST_FAIL": "rename"}, check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(before, self.s.config.read_bytes())
        self.assertFalse((self.s.state / "config").exists())

    def test_status_without_state_reports_inactive(self):
        result = self.s.run("status")
        self.assertIn("inactive", result.stdout.lower())


if __name__ == "__main__":
    unittest.main()
