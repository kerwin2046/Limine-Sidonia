# Compatibility and testing

## Verified scope

- Limine 12.11.3 x86-64 UEFI, QEMU/OVMF, standard VGA: native graphical menu at 720p, 1080p and 1440p. The test toggles a Recovery directory and moves the selection to Windows. Entries are illustrative; no guest operating system is loaded.
- Linux staging tests: installation, upgrade, generated Omarchy-style configuration replacement, hook reapplication, manual apply, rollback and uninstall. These are not a real kernel update or physical dual-boot certification.
- No BIOS, PXE, text-only, SMBIOS configuration, other generator-specific integrations or signed boot chains have been certified. Test your firmware and both OS entries before relying on the setup.

## Discovery

The manager considers `ESP_PATH` in `/etc/default/limine` and mounted FAT candidates `/boot/efi`, `/efi`, `/boot`. For nonstandard mounts pass both absolute paths, e.g. `sudo ./install.sh --esp /efi --config /efi/limine.conf`. Confirm which configuration your EFI application actually loads. Alternative copies can shadow the one you edited. Avoid duplicate configurations. Accepted paths relative to the ESP are `limine.conf`, `boot/limine.conf`, `boot/limine/limine.conf`, `limine/limine.conf`, `EFI/limine/limine.conf`, and `EFI/BOOT/limine.conf`. Use canonical paths, LF endings, no symlink aliases and at least one entry. Only global appearance directives before the first entry are managed.

Resources live at `boot():/limine-sidonia/red-sector/` on the configuration volume. The installer checks bundled SHA-256 digests and includes a BLAKE2b wallpaper digest in the config. This detects accidental corruption, not an untrusted checkout. Only the current profile needs to be copied; previously used profiles may remain until removal.

## Updates and enrollment

The supported generator is `/usr/bin/limine-entry-tool` with executable post hooks under `/etc/boot/hooks/post.d` and a root-level ESP `limine.conf`. Hook `85-limine-sidonia` runs before `90-limine-enroll-config`. Errors are warnings so a failed theme refresh does not abort kernel maintenance. Diagnose them before reboot. Generic setups run `sudo limine-sidonia apply` manually. The package does not install Limine, change EFI boot order, manage keys or modify UKIs.

An enrollment hook's existence alone does **not** mean manual writes are covered. With a protected configuration use `--reenroll-command /absolute/path/to/trusted-adapter` only after testing that executable independently. It receives `SIDONIA_CONFIG` and `SIDONIA_ESP`, no arguments, runs as root after a changed configuration is published and must verify the new digest and return zero only on success. The path is saved. It must be safe to call again on restoration and must not re-enter the generator or manager. On Omarchy the distribution may also run its normal enrollment hook. Never use a no-op adapter. If in doubt, leave the system unchanged. Known protected configurations are refused without an adapter; detection cannot cover arbitrary EFI binaries or shell expressions.

An executable enrollment post-hook also requires the explicit adapter unless it is the standard distribution helper and the Limine EFI image matches the unmodified package file. The manager rechecks configuration candidates on each change and refuses a potentially higher-priority copy even when an old path was saved. `--no-apply` cannot save a new theme selection or adapter; pass them when you run `set`.

## Reproduce the VM test

Use a QEMU supporting `monitor-qmp`, `q35`, TCG and virtual FAT. The default paths are `/usr/share/limine/BOOTX64.EFI`, `/usr/share/edk2/x64/OVMF_CODE.4m.fd` and `/usr/share/edk2/x64/OVMF_VARS.4m.fd`. Override with `LIMINE_EFI`, `OVMF_CODE`, `OVMF_VARS` respectively. Use matching non-Secure-Boot firmware and VARS templates. Run `python3 tests/e2e/qemu_menu.py --profile 1080p` for one capture. QEMU gets a private writable VARS copy; each temporary ESP is discarded after the test.

For local tests `SIDONIA_ROOT` points to a canonical temporary root. `SIDONIA_ESP`, `SIDONIA_CONFIG`, `SIDONIA_STATE_ROOT`, `SIDONIA_ASSET_ROOT`, `SIDONIA_COMMAND_PATH`, `SIDONIA_DEFAULT_LIMINE`, `SIDONIA_HOOK_DIR` and `SIDONIA_REENROLL_COMMAND` are internal harness controls, not administrator configuration. Never use test overrides with sudo.
