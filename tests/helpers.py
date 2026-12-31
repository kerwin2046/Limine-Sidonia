import hashlib
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Sandbox:
    def __init__(self, temp_dir: str):
        self.root = Path(temp_dir)
        self.esp = self.root / "esp"
        self.state = self.root / "state"
        self.assets = self.root / "assets"
        self.hooks = self.root / "hooks"
        self.prefix = self.root / "prefix"
        for directory in (self.esp, self.state, self.assets / "red-sector", self.hooks):
            directory.mkdir(parents=True)
        self.config = self.esp / "limine.conf"
        self.config.write_text((ROOT / "tests/fixtures/omarchy.conf").read_text())
        for profile in ("720p", "1080p", "1440p"):
            (self.assets / "red-sector" / f"{profile}.png").write_bytes(
                f"fake-{profile}-png".encode()
            )
        (self.assets / "red-sector" / "theme.conf").write_text(
            (ROOT / "tests/fixtures/theme.conf").read_text()
        )
        (self.assets / "red-sector" / "SHA256SUMS").write_text(
            "".join(
                hashlib.sha256((self.assets / "red-sector" / f"{p}.png").read_bytes()).hexdigest()
                + f"  {p}.png\n"
                for p in ("720p", "1080p", "1440p")
            )
        )

    def env(self, **overrides):
        env = {k: v for k, v in os.environ.items() if not k.startswith("SIDONIA_")}
        env.update({
            "SIDONIA_ROOT": str(self.root),
            "SIDONIA_DEFAULT_LIMINE": str(self.root / "limine-default"),
            "SIDONIA_STATE_ROOT": str(self.state),
            "SIDONIA_ASSET_ROOT": str(self.assets),
            "SIDONIA_ESP": str(self.esp),
            "SIDONIA_CONFIG": str(self.config),
            "SIDONIA_HOOK_DIR": str(self.hooks),
            "SIDONIA_COMMAND_PATH": str(self.prefix / "bin/limine-sidonia"),
        })
        env.update({key: str(value) for key, value in overrides.items()})
        return env

    def run(self, *args, check=True, env=None):
        result = subprocess.run(
            ["bash", str(ROOT / "bin/limine-sidonia"), *map(str, args)],
            text=True,
            check=False,
            capture_output=True,
            env=self.env(**(env or {})),
        )
        if check and result.returncode:
            raise AssertionError(f"command failed: {args}\n{result.stdout}\n{result.stderr}")
        return result

    def state_values(self):
        values = {}
        path = self.state / "config"
        if path.exists():
            for line in path.read_text().splitlines():
                if "=" in line:
                    key, value = line.split("=", 1)
                    values[key] = value
        return values

    def entries(self):
        text = self.config.read_text()
        index = text.find("\n/")
        return text[index + 1:] if index >= 0 else ""
