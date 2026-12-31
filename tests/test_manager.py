import os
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
        shadow = self.s.esp / "EFI/limine/limine.conf"
        shadow.parent.mkdir(parents=True)
        shadow.write_bytes(self.s.config.read_bytes())
        result = self.s.run("set", "red-sector", "--profile", "720p",
                            env={"SIDONIA_CONFIG": ""}, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ambiguous", result.stderr)
        self.assertEqual(shadow.read_bytes(), self.s.config.read_bytes())

    def test_foreign_asset_and_unsafe_target_are_not_overwritten(self):
        root = self.s.esp / "limine-sidonia"
        root.mkdir()
        file = root / "notes"
        file.write_text("keep")
        for path in [self.s.config, self.s.esp / "bad #config"]:
            path.write_text("/Linux\n")
            result = self.s.run("set", "red-sector", "--profile", "1080p",
                                env={"SIDONIA_CONFIG": path}, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(file.read_text(), "keep")

    def test_cannot_replace_user_globals_inside_markers(self):
        self.s.run("set", "red-sector", "--profile", "720p")
        bad = self.s.config.read_text().replace("wallpaper:", "timeout: 9\nwallpaper:")
        self.s.config.write_text(bad)
        self.assertNotEqual(self.s.run("apply", check=False).returncode, 0)
        self.assertEqual(self.s.config.read_text(), bad)

    def test_sandbox_rejects_redirected_lock_before_opening_it(self):
        file = self.s.root / 'unrelated'
        file.write_text('keep')
        (self.s.state / 'lock').symlink_to(file)
        result = self.s.run('set', 'red-sector', '--profile', '720p', check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(file.read_text(), 'keep')

    def test_saved_path_cannot_hide_new_higher_priority_config(self):
        self.s.run("set", "red-sector", "--profile", "720p")
        before = self.s.config.read_bytes()
        other = self.s.esp / "limine/limine.conf"
        other.parent.mkdir()
        other.write_text("/Another\n")
        p = self.s.run("set", "red-sector", "--profile", "1440p", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(before, self.s.config.read_bytes())
        self.assertEqual(other.read_text(), "/Another\n")

    def test_usage_errors_keep_exit_status(self):
        for args in [("--profile", "4k"), ("--profile", "720p", "--resolution", "0x500")]:
            self.assertEqual(self.s.run("set", "red-sector", *args, check=False).returncode, 2)

    def test_failed_atomic_write_keeps_original_config(self):
        before = self.s.config.read_bytes()
        wrapper = self.s.root / "mv"
        wrapper.write_text('#!/bin/bash\n[[ ${!#} != "$SIDONIA_CONFIG" ]] || exit 42\nexec /usr/bin/mv "$@"\n')
        wrapper.chmod(0o755)
        result = self.s.run(
            "set", "red-sector", "--profile", "1080p",
            env={"PATH": f"{self.s.root}:{os.environ['PATH']}"}, check=False,
        )
        self.assertFalse((self.s.esp / "limine-sidonia").exists())
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(before, self.s.config.read_bytes())
        self.assertFalse((self.s.state / "config").exists())

    def test_status_without_state_reports_inactive(self):
        result = self.s.run("status")
        self.assertIn("inactive", result.stdout.lower())


if __name__ == "__main__":
    unittest.main()
