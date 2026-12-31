# Limine Sidonia — Red Sector

An original, industrial science-fiction theme for **existing Limine installations** on UEFI Linux. Red Sector pairs a near-black field with an orbital dial and a cut-paper sector number. It uses Limine's native menu and built-in font, not a GRUB renderer, custom EFI binary, cards or animations.

![Red Sector, 1080p, captured in QEMU with illustrative boot entries](previews/red-sector.png)

The screenshot is from a virtual machine. The installer does not add Windows, Omarchy, Recovery or any boot entries. It keeps the current entries, command lines, default selection, timeout and quiet mode.

## Before installing

- Read [compatibility](docs/COMPATIBILITY.md) and [recovery](docs/RECOVERY.md). Have live media and an independent copy of your current configuration available. This changes a boot configuration as root. Use a trusted checkout.
- You need a working graphical Limine menu, a mounted, writable FAT EFI system partition (ESP) with free space, Bash 5, GNU coreutils (including `b2sum`), awk, grep, `cmp` and util-linux (`findmnt`, `flock`). You do not need Python to install.
- If a configuration digest is enrolled or your setup uses Secure Boot, **do not proceed** without a working re-enrollment procedure. A wrong digest can prevent boot. Custom policies cannot all be detected. Check recovery keys before changing a measured boot configuration.

## Install from this directory

```sh
./install.sh --help
sudo ./install.sh red-sector --profile 1080p
limine-sidonia status
```

Use `--no-apply` to install the manager and supported update hook without applying a new theme. Re-run `sudo ./install.sh` from a new checkout to upgrade and keep the active selection. A fresh install defaults to 1080p.

| Profile | Requested firmware mode | Font scale |
| --- | --- | --- |
| `720p` | 1280×720 | 1× |
| `1080p` | 1920×1080 | 2× |
| `1440p` | 2560×1440 | 2× |

To change profile or request a different mode, for example on a larger panel:

```sh
limine-sidonia list
sudo limine-sidonia set red-sector --profile 1440p --resolution 2560x1600
```

The image is centered, not stretched. Unsupported modes may fall back or crop the artwork. Desktop monitor modes do not determine firmware support. On systems with `quiet: yes`, press a key during the timeout to reveal the menu. `timeout: 0` skips it; the theme doesn't change that policy.

## Updates and removal

On a supported Omarchy installation a post-generation hook refreshes the appearance before the normal enrollment hook. After running other generators, use `sudo limine-sidonia apply`. Do not edit the managed block. The active theme owns global wallpaper, branding, help colors, terminal colors, font settings, margins and interface resolution while applied.

```sh
sudo limine-sidonia rollback          # undo one explicit appearance change
sudo limine-sidonia uninstall         # restore appearance and remove manager
```

These operations merge with **today's boot entries**. The first rollback deactivates theming if there was no previous theme. Uninstall normally keeps private recovery copies. See [recovery](docs/RECOVERY.md) for noninteractive use and purge.

## Development

Install Python 3 and `tools/requirements.txt` in a development environment. `make test` checks Bash syntax, runs ShellCheck when installed and exercises temporary directories. `make test-e2e` boots temporary ESPs using QEMU x86-64 and OVMF, without host disks or networking; it writes captures under `tests/e2e/work/`. See [test prerequisites](docs/COMPATIBILITY.md). `make render` regenerates RGB PNGs and checksums. Set `SECTOR_FONT` to the absolute path of JetBrains Mono Nerd Font Bold if it is not installed under `/usr/share/fonts/TTF/`.

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).
