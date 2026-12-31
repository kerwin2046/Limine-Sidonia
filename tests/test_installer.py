import fcntl
import subprocess
import tempfile
import unittest

from tests.helpers import ROOT, Sandbox


class InstallerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Sandbox(tmp.name)
        self.cli = self.s.prefix / 'bin/limine-sidonia'
        self.hook = self.s.hooks / '85-limine-sidonia'
        self.generator = self.s.root / 'usr/bin/limine-entry-tool'
        self.generator.parent.mkdir(parents=True)
        self.generator.touch(mode=0o755)
        self.install = ROOT / 'install.sh'

    def call(self, program, *args, ok=True):
        env = self.s.env()
        env.pop('SIDONIA_ASSET_ROOT')
        p = subprocess.run([program, *args], cwd=self.s.root, env=env, check=False,
                           stdin=subprocess.DEVNULL, text=True, capture_output=True)
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return p

    def test_no_apply_and_uninstall_preserve_unmanaged_files(self):
        before = self.s.config.read_bytes()
        self.call(self.install, '--no-apply')
        self.assertIn('red-sector', self.call(self.cli, 'list').stdout)
        self.call(self.hook)
        self.assertEqual(self.s.config.read_bytes(), before)
        user = self.s.root / 'usr/local/share/limine-sidonia/local.txt'
        user.write_text('keep')
        self.call(self.cli, 'uninstall', '--yes')
        self.assertFalse(self.cli.exists())
        self.assertFalse(self.hook.exists())
        self.assertEqual(user.read_text(), 'keep')
        self.assertEqual(self.s.config.read_bytes(), before)

    def test_hook_preserves_new_entry_and_rollback_across_upgrade(self):
        before = self.s.config.read_text()
        self.call(self.install, 'red-sector', '--profile', '720p')
        self.call(self.cli, 'set', 'red-sector', '--profile', '1440p')
        pointer = (self.s.state / 'last-backup').read_bytes()
        self.call(self.install)
        self.assertEqual((self.s.state / 'last-backup').read_bytes(), pointer)
        self.s.config.write_text(before.replace('fixture.efi', 'updated.efi'))
        self.call(self.hook)
        self.assertIn('1440p.png', self.s.config.read_text())
        self.assertIn('updated.efi', self.s.entries())
        self.call(self.cli, 'rollback')
        self.assertIn('720p.png', self.s.config.read_text())
        self.call(self.cli, 'uninstall', '--yes')
        self.assertIn('updated.efi', self.s.entries())
        self.assertNotIn('managed block', self.s.config.read_text())
        self.assertFalse(self.hook.exists())

    def test_uninstall_can_be_undone_from_checkout_without_stale_entries(self):
        self.call(self.install, '--profile', '720p')
        self.call(self.cli, 'uninstall', '--yes')
        self.s.config.write_text(self.s.config.read_text().replace('fixture.efi', 'latest.efi'))
        self.call(ROOT / 'bin/limine-sidonia', 'rollback')
        self.assertIn('latest.efi', self.s.entries())
        self.assertIn('720p.png', self.s.config.read_text())
        self.assertTrue(self.hook.is_file())
        self.assertIn('720p', self.call(self.cli, 'status').stdout)
        self.call(self.cli, 'rollback', ok=False)

    def test_installed_upgrade_restores_missing_hook(self):
        self.call(self.install)
        self.hook.unlink()
        self.call(self.cli, 'install')
        self.s.config.write_text('/New kernel\n')
        self.call(self.hook)
        self.assertIn('1080p.png', self.s.config.read_text())
        self.assertTrue(self.s.config.read_text().endswith('/New kernel\n'))

    def test_no_apply_cannot_silently_forget_adapter(self):
        self.call(self.install, '--no-apply', '--reenroll-command', '/not-saved', ok=False)
        self.assertFalse(self.cli.exists())

    def test_enrollment_failure_never_leaves_executable_hook_backups(self):
        import hashlib

        self.call(self.install)
        manifest = self.s.root / 'usr/local/share/limine-sidonia/install-manifest'
        current = hashlib.sha256(self.hook.read_bytes()).hexdigest()
        self.hook.write_bytes(self.hook.read_bytes() + b'\n# prior release\n')
        previous = hashlib.sha256(self.hook.read_bytes()).hexdigest()
        manifest.write_text(manifest.read_text().replace(f'{current}  hook\n', f'{previous}  hook\n'))
        adapter = self.s.root / 'refuse'
        adapter.write_text('''#!/bin/bash
for hook in "$SIDONIA_HOOK_DIR"/*; do
    if [[ -x $hook && $hook != *.disabled ]]; then echo "$hook" >> "$SIDONIA_ROOT/runnable"; fi
done
exit 5
''')
        adapter.chmod(0o755)
        self.call(self.install, '--profile', '720p', '--reenroll-command', str(adapter), ok=False)
        self.assertEqual((self.s.root / 'runnable').read_text().splitlines(), [str(self.hook)] * 2)

    def test_hook_failure_and_busy_lock_are_nonfatal(self):
        self.call(self.install)
        with (self.s.state / 'lock').open('r') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn('warning', self.call(self.hook).stderr.lower())
        damaged = '# >>> limine-sidonia managed block >>>\n/Windows\n'
        self.s.config.write_text(damaged)
        self.assertIn('warning', self.call(self.hook).stderr.lower())
        self.assertEqual(self.s.config.read_text(), damaged)

    def test_fail_closed_on_foreign_hook_or_invalid_config(self):
        self.hook.write_text('third party')
        self.call(self.install, ok=False)
        self.assertEqual(self.hook.read_text(), 'third party')
        self.assertFalse(self.cli.exists())
        self.hook.unlink()
        self.s.config.write_text('timeout: 1\n')
        self.call(self.install, ok=False)
        self.assertFalse(self.cli.exists())
        self.assertFalse(self.hook.exists())

    def test_generic_manual_apply_does_not_claim_hook(self):
        self.generator.unlink()
        self.call(self.install, '--esp', str(self.s.esp), '--config', str(self.s.config))
        self.assertFalse(self.hook.exists())
        self.assertIn('1080p.png', self.s.config.read_text())
        self.call(self.cli, 'uninstall', '--yes')
        self.assertFalse(self.cli.exists())

    def test_unprivileged_host_write_is_refused(self):
        import os
        if os.getuid() != 0:
            p = self.s.run('set', 'red-sector', '--profile', '1080p', env={'SIDONIA_ROOT': ''}, check=False)
            self.assertIn('sudo', p.stderr)


class AssetsTest(unittest.TestCase):
    def test_wallpapers_are_limines_rgb8_sizes(self):
        folder = ROOT / 'themes/red-sector'
        subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd=folder, check=True)
        from PIL import Image
        for name, size in [('720p', (1280, 720)), ('1080p', (1920, 1080)), ('1440p', (2560, 1440))]:
            path = folder / f'{name}.png'
            self.assertLess(path.stat().st_size, 4 * 1024 * 1024)
            with Image.open(path) as image:
                self.assertEqual((image.size, image.mode), (size, 'RGB'))
                image.verify()
