import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "lib" / "config.sh"
FIXTURES = ROOT / "tests" / "fixtures"

THEME = (FIXTURES / "theme.conf").read_text()


def entry_section(data: str) -> str:
    lines = data.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.startswith("/"):
            return "".join(lines[index:])
    return ""


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.theme = self.dir / "theme.conf"
        self.theme.write_text(THEME)
        self.counter = 0

    def tearDown(self):
        self.temp.cleanup()

    def call(self, function, *args, check=True):
        self.counter += 1
        result = subprocess.run(
            ["bash", "-c", f'source "$1"; {function} "${{@:2}}"', "bash", str(LIB), *map(str, args)],
            text=True,
            capture_output=True,
        )
        if check and result.returncode:
            self.fail(f"{function} failed: {result.stderr}\n{result.stdout}")
        return result

    def merge(self, source, profile="1080p", resolution=""):
        output = self.dir / f"merged-{self.counter}.conf"
        self.call(
            "sidonia_merge_config", source, output, self.theme, profile,
            resolution, "boot():/limine-sidonia/red-sector",
        )
        return output

    def test_merge_is_idempotent_and_preserves_entries(self):
        source = FIXTURES / "omarchy.conf"
        original = source.read_text()
        merged = self.merge(source).read_text()
        self.assertIn("wallpaper: boot():/limine-sidonia/red-sector/1080p.png", merged)
        self.assertEqual(merged.count("# >>> limine-sidonia managed block >>>"), 1)
        self.assertEqual(merged.lower().count("interface_branding:"), 1)
        self.assertNotIn("Omarchy Bootloader", merged)
        self.assertIn("timeout: 1", merged)
        self.assertIn("default_entry: 2", merged)
        self.assertEqual(entry_section(original), entry_section(merged))

        second = self.merge(self.merge(source))
        self.assertEqual(merged, second.read_text())
        self.call("sidonia_validate_config", second)
        digest = self.call("sidonia_entry_digest", second).stdout.strip()
        expected = hashlib.sha256(entry_section(merged).encode()).hexdigest()
        self.assertEqual(digest, expected)

    def test_extract_saves_only_global_owned_directives(self):
        source = FIXTURES / "generic.conf"
        output = self.dir / "appearance.conf"
        self.call("sidonia_extract_appearance", source, output)
        saved = output.read_text()
        self.assertIn("interface_branding: Generic Limine", saved)
        self.assertIn("term_margin: 32", saved)
        self.assertNotIn("timeout", saved)
        self.assertNotIn("cmdline", saved)

    def test_local_entry_appearance_is_untouched(self):
        source = self.dir / "local.conf"
        source.write_text('/Omarchy\n  interface_branding: Local label\n  cmdline: quiet\n')
        stripped = self.dir / "stripped.conf"
        self.call("sidonia_strip_appearance", source, stripped)
        self.assertEqual(source.read_text(), stripped.read_text())

    def test_explicit_resolution_overrides_profile(self):
        output = self.merge(FIXTURES / "omarchy.conf", "1440p", "2560x1600").read_text()
        self.assertIn("interface_resolution: 2560x1600", output)
        self.assertIn("term_font_scale: 2x2", output)
        default = self.merge(FIXTURES / "omarchy.conf", "720p").read_text()
        self.assertIn("interface_resolution: 1280x720", default)

    def test_malformed_managed_blocks_fail_closed(self):
        for content in (
            "# >>> limine-sidonia managed block >>>\nwallpaper: x\n/Entry\n",
            "# >>> limine-sidonia managed block >>>\n# <<< limine-sidonia managed block <<<\n"
            "# >>> limine-sidonia managed block >>>\n# <<< limine-sidonia managed block <<<\n/Entry\n",
            "# <<< limine-sidonia managed block <<<\n/Entry\n",
        ):
            with self.subTest(content=content):
                source = self.dir / "bad.conf"
                source.write_text(content)
                result = self.call("sidonia_validate_config", source, check=False)
                self.assertNotEqual(result.returncode, 0)
                merge_result = self.call(
                    "sidonia_merge_config", source, self.dir / "out.conf", self.theme,
                    "1080p", "", "boot():/limine-sidonia/red-sector", check=False,
                )
                self.assertNotEqual(merge_result.returncode, 0)

    def test_preserves_unterminated_last_entry_and_indented_local_keys(self):
        source = self.dir / "input"
        entries = b"/Linux\n  //Recovery\n    term_margin: 5\n    cmdline: quiet"
        source.write_bytes(b"  INTERFACE_HELP_COLOR: ffffff\n" + entries)
        result = self.merge(source).read_bytes()
        self.assertTrue(result.endswith(entries))
        self.assertNotIn(b"INTERFACE_HELP_COLOR", result)

    def test_crlf_is_rejected(self):
        source = self.dir / "crlf.conf"
        source.write_bytes(b"timeout: 1\r\n/Entry\r\n")
        result = self.call("sidonia_validate_config", source, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CRLF", result.stderr)

    def test_config_without_entries_gets_block(self):
        source = self.dir / "globals-only.conf"
        source.write_text("timeout: 5\n")
        merged = self.merge(source).read_text()
        self.assertIn("# >>> limine-sidonia managed block >>>", merged)
        self.assertIn("timeout: 5", merged)


if __name__ == "__main__":
    unittest.main()
