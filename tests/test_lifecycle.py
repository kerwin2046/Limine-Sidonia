import hashlib
import tempfile
import unittest

from tests.helpers import Sandbox


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = Sandbox(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_rollback_restores_appearance_not_stale_entries(self):
        self.s.run("set", "red-sector", "--profile", "720p")
        first_backup = (self.s.state / "last-backup").read_text().strip()
        text = self.s.config.read_text()
        text = text.replace(
            "path: boot():/EFI/Linux/fixture.efi",
            "path: boot():/EFI/Linux/new-kernel.efi",
        )
        self.s.config.write_text(text)
        current_entries = self.s.entries()

        self.s.run("set", "red-sector", "--profile", "1440p")
        self.assertIn("2560x1440", self.s.config.read_text())
        second_backup = (self.s.state / "last-backup").read_text().strip()
        self.assertNotEqual(first_backup, second_backup)
        self.s.run("rollback")
        config = self.s.config.read_text()
        self.assertIn("1280x720", config)
        self.assertNotIn("2560x1440", config)
        self.assertIn("new-kernel.efi", config)
        self.assertEqual(current_entries, self.s.entries())
        result = self.s.run("rollback", check=False)
        self.assertNotEqual(result.returncode, 0)

    def test_uninstall_restores_original_appearance_and_preserves_entries(self):
        original = self.s.config.read_text()
        self.s.run("set", "red-sector", "--profile", "1080p")
        self.s.run("uninstall", "--yes")
        config = self.s.config.read_text()
        self.assertIn("interface_branding: Omarchy Bootloader", config)
        self.assertIn("term_background: 1a1b26", config)
        self.assertNotIn("limine-sidonia managed block", config)
        self.assertIn("/Windows Boot Manager", config)
        self.assertEqual(self.s.entries(), original[original.index("/Omarchy"):])
        self.assertTrue((self.s.state / "original/config.before").exists())
        self.assertFalse((self.s.esp / "limine-sidonia").exists())

    def test_reinstall_keeps_first_rescue_copy_and_restores_latest_base(self):
        before = self.s.config.read_bytes()
        self.s.run('set', 'red-sector', '--profile', '720p')
        self.s.run('uninstall', '--yes')
        self.s.config.write_text('term_background: 010203\n/New Linux\n')
        self.s.run('set', 'red-sector', '--profile', '1080p')
        self.s.run('rollback')
        self.assertEqual(self.s.config.read_text(), 'term_background: 010203\n/New Linux\n')
        self.assertEqual((self.s.state / 'original/config.before').read_bytes(), before)

    def test_uninstall_preserves_unowned_profile_and_rejects_modified_wallpaper(self):
        self.s.run('set', 'red-sector', '--profile', '720p')
        directory = self.s.esp / 'limine-sidonia/red-sector'
        foreign = directory / '1080p.png'
        foreign.write_bytes(b'personal')
        result = self.s.run('set', 'red-sector', '--profile', '1080p', check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(foreign.read_bytes(), b'personal')
        owned = directory / '720p.png'
        original = owned.read_bytes()
        owned.write_bytes(b'edited')
        self.assertNotEqual(self.s.run('uninstall', '--yes', check=False).returncode, 0)
        self.assertEqual(owned.read_bytes(), b'edited')
        owned.write_bytes(original)
        self.s.run('uninstall', '--yes')
        self.assertEqual(foreign.read_bytes(), b'personal')
        self.assertFalse(owned.exists())

    def test_purge_state_requires_explicit_noninteractive_confirmation(self):
        self.s.run("set", "red-sector", "--profile", "1080p")
        result = self.s.run("uninstall", "--purge-state", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.s.state / "original/config.before").exists())
        self.s.run("uninstall", "--yes", "--purge-state")
        self.assertFalse((self.s.state / "original").exists())

    def test_status_reports_hook_and_enrollment(self):
        (self.s.hooks / "90-limine-enroll-config").write_text("#!/bin/sh\n")
        self.s.run("set", "red-sector", "--profile", "1080p")
        result = self.s.run("status")
        self.assertIn("enrollment", result.stdout.lower())
        self.assertIn("hook", result.stdout.lower())

    def test_missing_enrollment_command_blocks_first_mutation(self):
        (self.s.root / "limine-default").write_text("ENABLE_ENROLL_LIMINE_CONFIG=yes\n")
        before = self.s.config.read_bytes()
        result = self.s.run(
            "set", "red-sector", "--profile", "1080p",
            env={"SIDONIA_DEFAULT_LIMINE": self.s.root / "limine-default"},
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("enroll", result.stderr.lower())
        self.assertEqual(before, self.s.config.read_bytes())

    def test_failed_enrollment_restores_previous_config_and_state(self):
        enrollment = self.s.root / "enroll.sh"
        enrollment.write_text('#!/bin/sh\ntest "${ENROLL_FAIL:-0}" = 1 && exit 7\nexit 0\n')
        enrollment.chmod(0o755)
        self.s.run(
            "set", "red-sector", "--profile", "720p",
            env={"SIDONIA_REENROLL_MODE": "command", "SIDONIA_REENROLL_COMMAND": enrollment},
        )
        before = self.s.config.read_bytes()
        result = self.s.run(
            "set", "red-sector", "--profile", "1440p",
            env={"SIDONIA_REENROLL_MODE": "command", "SIDONIA_REENROLL_COMMAND": enrollment, "ENROLL_FAIL": "1"},
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(before, self.s.config.read_bytes())
        self.assertEqual("720p", self.s.state_values()["PROFILE"])

    def test_first_rollback_stays_inactive_on_next_update(self):
        self.s.run("set", "red-sector", "--profile", "720p")
        self.s.run("rollback")
        restored = self.s.config.read_bytes()
        self.assertIn(b"Omarchy Bootloader", restored)
        self.s.run("apply", "--quiet")
        self.assertEqual(restored, self.s.config.read_bytes())
        self.assertIn("inactive", self.s.run("status").stdout)

    def test_failed_restore_does_not_consume_point_or_remove_assets(self):
        adapter = self.s.root / "enroll"
        adapter.write_text('#!/bin/sh\n[ -z "$FAIL" ]\n')
        adapter.chmod(0o755)
        self.s.run("set", "red-sector", "--profile", "720p",
                   env={"SIDONIA_REENROLL_COMMAND": adapter})
        self.s.run("set", "red-sector", "--profile", "1440p")
        before = self.s.config.read_bytes()
        for args in [("rollback",), ("uninstall", "--yes")]:
            result = self.s.run(*args, env={"FAIL": 1}, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("recovery", result.stderr)
            self.assertEqual(before, self.s.config.read_bytes())
            self.assertTrue((self.s.esp / "limine-sidonia/red-sector/1440p.png").exists())
        self.s.run("rollback")
        self.assertEqual(self.s.state_values()["PROFILE"], "720p")

    def test_new_enrollment_requirement_not_ignored_by_saved_state(self):
        self.s.run("set", "red-sector", "--profile", "720p")
        (self.s.root / "limine-default").write_text('ENABLE_ENROLL_LIMINE_CONFIG="yes"\n')
        (self.s.hooks / "90-limine-enroll-config").touch()
        previous = self.s.config.read_bytes()
        self.assertNotEqual(self.s.run("rollback", check=False).returncode, 0)
        self.assertEqual(self.s.config.read_bytes(), previous)

    def test_unknown_enrollment_hook_requires_adapter_even_with_secure_boot_off(self):
        hook = self.s.hooks / '90-limine-enroll-config'
        hook.touch(mode=0o755)
        before = self.s.config.read_bytes()
        result = self.s.run('set', 'red-sector', '--profile', '720p', check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('enroll', result.stderr)
        self.assertEqual(self.s.config.read_bytes(), before)

    def test_rollback_pins_art_and_palette_across_upgrade(self):
        self.s.run('set', 'red-sector', '--profile', '720p')
        original = self.s.config.read_bytes()
        self.s.run('set', 'red-sector', '--profile', '1440p')
        theme = self.s.assets / 'red-sector'
        metadata = theme / 'theme.conf'
        metadata.write_text(metadata.read_text().replace('e8e6df', '123456'))
        artwork = theme / '720p.png'
        artwork.write_bytes(b'new version')
        manifest = theme / 'SHA256SUMS'
        lines = manifest.read_text().splitlines()
        lines[0] = hashlib.sha256(artwork.read_bytes()).hexdigest() + '  720p.png'
        manifest.write_text('\n'.join(lines) + '\n')
        self.s.run('set', 'red-sector', '--profile', '1440p')
        self.s.run('rollback')
        self.assertEqual(self.s.config.read_bytes(), original)
        self.assertEqual((self.s.esp / 'limine-sidonia/red-sector/720p.png').read_bytes(), b'fake-720p-png')
        self.s.run('apply')
        self.assertEqual(self.s.config.read_bytes(), original)

    def test_successful_enrollment_runs_after_final_merge(self):
        marker = self.s.root / "enrolled-config.sha"
        enrollment = self.s.root / "enroll.sh"
        enrollment.write_text('#!/bin/sh\nsha256sum "$SIDONIA_CONFIG" > "$ENROLL_MARKER"\n')
        enrollment.chmod(0o755)
        self.s.run(
            "set", "red-sector", "--profile", "1080p",
            env={
                "SIDONIA_REENROLL_MODE": "command",
                "SIDONIA_REENROLL_COMMAND": enrollment,
                "ENROLL_MARKER": marker,
            },
        )
        self.assertTrue(marker.exists())
        self.assertEqual(
            hashlib.sha256(self.s.config.read_bytes()).hexdigest(),
            marker.read_text().split()[0],
        )


if __name__ == "__main__":
    unittest.main()
