# Sidonia for Limine — v1 Design

Date: 2026-12-31
Status: proposed

## Intent

Build an open-source Limine theme project inspired by the science-fiction visual
language of Sidonia: dark surfaces, high-contrast selection text, restrained
red/white accents, technical typography, and a carefully composed background.
The product is a theme package and manager, not a fork of Limine and not a port
of Sidonia's GRUB layout engine.

Target users are Linux multi-boot users who already use Limine, especially
Omarchy users. They should be able to preview, install, switch, roll back, and
remove the theme without understanding Limine's configuration internals.

## Why this scope

Limine supports wallpapers, palette/transparency, branding, margins, resolution,
and limited bitmap fonts. It does not provide GRUB-style absolute placement for
individual menu entries or custom selection widgets. Recreating T5 cards or
selector motion would require modifying Limine's C menu renderer and maintaining
an EFI binary fork. The requested outcome is the science-fiction visual style,
so v1 uses native rendering and keeps boot behavior untouched.

## Goals

- One polished original visual theme with three display profiles.
- Preserve all boot entries, submenus, entry order, kernel command lines,
  timeout, default selection, and other non-appearance settings.
- Install theme assets on the EFI system partition and merge appearance options
  into the active `limine.conf`.
- Survive normal Omarchy kernel/UKI updates and `limine-entry-tool` regeneration.
- Provide backup, one-step rollback, complete uninstall, and diagnostics.
- Fail closed on ambiguous configuration or unsafe paths, and write changes
  atomically enough that a failure does not leave a half-written config.
- Make the non-interactive behavior suitable for package hooks and CI tests.
- Include automated tests and a QEMU/OVMF boot-menu test path.

## Non-goals

- No card layout, absolute positioning, selector glide, or other custom menu
  rendering; these require a Limine source fork.
- No changes to kernels, initramfs/UKI contents, kernel parameters, BLS records,
  UEFI boot order, partitions, encryption, or Secure Boot keys.
- No automatic installation of Limine or conversion from GRUB/systemd-boot.
- No promise that every distribution's config generator is supported in v1.
- No direct use of GRUB `theme.txt`, PF2 fonts, or Sidonia T5 dynamic assets.
- No support for a config whose hash is enrolled until its re-enrollment path is
  explicitly configured. v1 must detect and refuse unsafe Secure Boot setups
  rather than cause a boot panic.

## Constraints and findings

- The development machine uses UEFI x64, Limine 12.11.3, Omarchy 4.5.0, and a
  FAT32 ESP mounted at `/boot`; Windows Boot Manager is present.
- Limine global options must occur before the first `/` menu entry. Appearance
  options placed inside an entry are interpreted as local options and ignored
  for the intended global effect.
- Limine supports PNG/JPEG/BMP/QOI wallpapers, centered/stretched/tiled styles,
  backdrop color, branding, help colors, terminal palette, transparency,
  foreground/background colors, margins, and interface resolution.
- `term_font` accepts a raw CP437 bitmap font with 256 consecutive glyphs and a
  fixed width of 8 pixels. PF2 and ordinary TTF/OTF files are not compatible.
- Omarchy's `limine-entry-tool` generates `$ESP_PATH/limine.conf`. Its wrapper
  runs executable `/etc/boot/hooks/post.d/*` hooks after generation and before
  the existing `90-limine-enroll-config` hook. A theme hook therefore belongs
  before hook 90, provisionally as `85-limine-sidonia`.
- Limine has no config include directive. The generated file itself must be
  merged with the managed appearance block.
- If config hash enrollment is active, editing `limine.conf` without enrolling
  the new hash can stop Limine from booting. Omarchy's existing post-hook order
  supports re-enrollment after the theme merge; generic systems need an explicit
  supported command or must decline automatic modification.

## Approaches considered

1. **Static theme snippets only.** Ship wallpaper and documented config lines.
   Simple and broadly applicable, but updates overwrite the settings and
   uninstall/rollback are manual. Rejected for the requested installable open
   source project.
2. **Theme package plus configuration manager and update hooks.** Keep the
   upstream bootloader and entry generator; own only appearance settings through
   a marked block and restore them after regeneration. Selected.
3. **Fork `limine-entry-tool` or Limine.** A generator fork gives tighter Omarchy
   integration; a Limine fork could provide cards and animation. Both add
   version-specific maintenance and do not serve the v1 goal better. Rejected.

## Project layout

Create a separate repository at `../limine-sidonia`, not inside the existing
Sidonia Git worktree.

Provisional layout:

```text
limine-sidonia/
  bin/limine-sidonia          # install/apply/status/rollback/uninstall CLI
  bin/limine-sidonia-hook     # non-interactive regeneration hook entry point
  themes/<name>/theme.conf    # appearance values by profile
  themes/<name>/assets/       # wallpapers and compatible bitmap font
  tests/                      # isolated temp-ESP and config fixtures
  packaging/                  # optional PKGBUILD after core behavior works
  docs/                       # usage, recovery, compatibility, licensing
  README.md
  LICENSE
```

The implementation language is Bash for the manager, matching the target system
and avoiding a runtime dependency. Image rendering/conversion is maintainer
tooling only; users do not need Python, Node, or an image library. `sha256sum`
and standard Linux utilities are runtime requirements. QEMU, OVMF, ShellCheck,
and image-generation tools are development/test dependencies only.

## User interface

```text
sudo limine-sidonia install [THEME] [--profile 720p|1080p|1440p] [--resolution WxH]
sudo limine-sidonia list
sudo limine-sidonia status
sudo limine-sidonia set THEME --profile 1080p [--resolution WxH]
sudo limine-sidonia apply
sudo limine-sidonia rollback
sudo limine-sidonia uninstall
```

`install` copies the manager/runtime into `/usr/local` and then applies a theme.
`set` validates and applies a new selection immediately; the saved selection is
changed only after activation succeeds. `apply` reapplies saved state after an
external config regeneration and is safe for hooks. `rollback` restores the
appearance snapshot saved before the last explicit `install`, `set`, or
`uninstall`; automatic `apply` calls and runtime upgrades do not create rollback
points. A successful rollback consumes that pointer and is not an undo/toggle
cycle. `uninstall` removes managed appearance, assets, hooks, and installed
manager files while preserving the current generated boot entries.

The source checkout's `install.sh` is the entry point for a first installation
and upgrades. On upgrade, replacing runtime/assets and reapplying the already
selected theme is not a new theme mutation and does not overwrite the rollback
pointer. Distribution packages, if added later, own `/usr` files instead; that
does not change the state-machine rules.

All path-bearing environment overrides used by tests are documented but are not
presented as stable public API. Interactive terminals get confirmation before
uninstall; non-interactive use requires `--yes`. Commands that modify the ESP
require root unless all root paths are redirected into a test sandbox.

## Configuration model

State lives below `/var/lib/limine-sidonia` on real systems:

- `config`: selected theme/profile, ESP, active config path, resource prefix,
  re-enrollment mode, and last validation information.
- `original/`: the first pre-Sidonia config and original appearance fragment.
- `last-backup`: pointer to the one-step rollback directory.
- `backups/<timestamp>/`: previous config, appearance fragment, state, and hash.
- `lock`: `flock` serialization for manager and hook operations.

The active config contains one fenced block at the beginning of the global
section:

```text
# >>> limine-sidonia managed block >>>
# Generated; do not edit.
wallpaper: boot():/limine-sidonia/<theme>/<profile>/background.png
...
# <<< limine-sidonia managed block <<<
```

Only this block is replaced on ordinary updates. The manager identifies the
first top-level menu-entry line (`/...`) and inserts the block before it. Any
pre-existing supported appearance directives in the global preamble are moved
into a saved appearance snapshot and removed from the active preamble while the
theme is enabled. This prevents duplicate options from producing version-
dependent behavior. Comments, unrelated globals, and the complete entry section
remain byte-for-byte unchanged.

On `apply`, the manager reparses the current generated config, removes an old
managed block and active owned appearance directives, inserts the current block,
and writes a temporary file in the same directory. It checks:

- exactly one managed block when one is expected;
- block location before the first entry;
- balanced entry structure is not rewritten;
- every original top-level entry and non-appearance global line is preserved;
- referenced assets exist and match their installed checksums;
- no path escapes the selected ESP;
- line endings and FAT-compatible resource names are acceptable.

It then syncs and atomically replaces the config. File mode and ownership follow
the existing config; the ESP's FAT mount options are not changed. A failed apply
leaves the previous config in place and exits nonzero.

Rollback cannot safely restore the complete pre-mutation config after kernel
updates because its boot entries may be stale. Therefore rollback uses the same merge operation with the
previous appearance state, not a wholesale restore of an old `limine.conf`. The
full old config is retained for disaster recovery, but normal rollback preserves
the current entry section. `original/` is for manual rescue, not automatic
replacement after entries have changed.

`uninstall` removes the managed block, restores the saved original appearance
directives, leaves current boot entries and unrelated globals intact, removes
Sidonia assets/hooks, and records that no theme is active. It never restores the
stale first-install config over a newer generated one. By default it retains
`/var/lib/limine-sidonia/original` and backup history for disaster recovery,
printing their location. `--purge-state` additionally deletes them and requires
explicit confirmation; non-interactive purge requires both `--yes` and
`--purge-state`.

An explicit `set`/`install` first saves the old appearance/state and stages the
new config. If config validation or an optional re-enrollment command fails, the
manager restores the previous config, selection, and owned assets, then attempts
to re-enroll the previous config when required. Automatic hook failures leave
the saved selection unchanged. If restoring hash enrollment itself fails, the
command exits nonzero with a prominent recovery warning; it must never report a
successful boot-ready installation.

## ESP and resource handling

Each profile owns `interface_resolution`, wallpaper scaling, and the tested
font-scale default. `--resolution WxH` is an explicit override and is stored in
state. Selecting a profile without an override writes that profile's target
resolution; this is intentionally simpler than trying to infer which existing
modes are safe. The previous resolution is part of the saved appearance snapshot
and is restored by rollback/uninstall.

Detection order:

1. Explicit `--esp` and `--config` for unusual layouts and tests.
2. `ESP_PATH` from `/etc/default/limine` or the distribution generator config.
3. Mounted FAT32 candidates at `/boot`, `/boot/efi`, and `/efi`.
4. The config used by the active Limine installation, when it can be determined
   without ambiguity.

If multiple plausible active configs exist, the manager stops and asks for
`--config`; it must not modify a shadowed copy. Resource paths are relative to
the Limine boot volume and are verified against the actual config location.
Assets use short, lowercase FAT-safe directory/file names. They are copied into
a versioned Sidonia directory and validated after copy.

The manager does not run `limine-install`, `efibootmgr`, partition tools, or a
bootloader binary updater.

## Omarchy integration

Automatic regeneration support in v1 is **Omarchy/limine-entry-tool only**.
Other distributions get the same `install`, `set`, `rollback`, and `uninstall`
operations against a detected or explicit config, plus manual
`limine-sidonia apply` after running their normal config generator. v1 does not
install systemd path units, pacman hooks, or distro-specific hooks beyond the
documented Omarchy integration; additional integrations must be tested before
being enabled.

When `/etc/boot/hooks/post.d` and `limine-entry-tool` are present, installation
adds `85-limine-sidonia` before the existing config-enrollment hook. The hook:

1. does nothing if no active state exists;
2. runs `limine-sidonia apply --quiet` under the same lock;
3. reports a warning but does not delete boot entries or abort a kernel update
   if appearance reapplication fails;
4. lets the normal `90-limine-enroll-config` hook hash the final config.

If the existing enrollment hook is absent but config hash enrollment is
detected, installation stops before changing the active config unless a safe
re-enrollment command is configured. In `reenroll-command` mode, the manager runs
that command after a successful config replacement and verifies its exit status.
A failed enrollment is reported as requiring recovery; the manager does not
claim the new config is boot-ready.

## Visual design

The first theme is named **Red Sector** (working name). It is an original
composition rather than a copied Sidonia asset: near-black field, an asymmetric
off-white technical panel, one signal-red geometric anchor, subtle grid and
registration marks, and a darker central area that leaves menu text readable.
Branding and help text use restrained accent colors; terminal background is
semi-transparent so the wallpaper remains visible without harming contrast.

Profiles:

| Profile | Interface target | Asset canvas / scaling |
| --- | --- | --- |
| 720p | 1280×720 | 1280×720, 1× font scale |
| 1080p | 1920×1080 | 1920×1080, 1× or tested 2× scale according to readability |
| 1440p | 2560×1440 and larger | 2560×1440 centered canvas/backdrop, tested automatic or explicit 2× scale |

The manager accepts any syntactically valid `--resolution`, but warns when it is
smaller than the selected canvas. Limine may choose another available mode when
the requested one is unavailable, so the manager cannot claim from userspace
that the mode was accepted. Actual firmware modes vary; QEMU and hardware boot
verification are required before declaring a profile supported.

Preview images in the repository are rendered simulations using the same
background and palette. They are labelled as previews, not photographs of a
specific machine.

## Verification

Test pyramid:

1. **Fast isolated tests:** argument validation, theme normalization, ambiguous
   ESP detection, safe paths, global-block placement, duplicate owned keys,
   preservation of entries, idempotent reapply, rollback after an entry-section
   change, uninstall, failed-write recovery, and hook no-op behavior.
2. **Static checks:** `bash -n`, ShellCheck, and validation that theme values are
   within Limine's documented syntax.
3. **Integration test:** create a temp FAT ESP with a representative Omarchy and
   Windows config, run the manager through its environment overrides, regenerate
   the entry section with a fixture, reapply, and compare preserved entries.
4. **Boot verification:** launch Limine under QEMU/OVMF with a small test ESP and
   screenshot the menu at each available profile. Verify normal keyboard
   selection, Escape/submenu behavior where applicable, and that the Windows EFI
   entry remains present. Do not boot the host's encrypted installation in tests.
5. **Hardware validation before release:** on the development machine, keep the
   UEFI boot menu available, verify Omarchy and Windows entries, test a kernel
   update or equivalent config regeneration, and retain manual recovery steps.

No host boot config is changed by automated tests. Installing on the development
machine is a separate explicit action after the implementation and QEMU checks.

## Recovery and compatibility

The README must explain:

- `limine-sidonia rollback` for appearance problems;
- `limine-sidonia uninstall` for complete removal;
- how to restore `limine.conf` from `/var/lib/limine-sidonia/original` from a
  live USB if necessary;
- why an old full-config backup should not be copied over a current config after
  kernel updates;
- how to disable the hook manually;
- Secure Boot/config-hash limitations and the need to re-enroll;
- Limine version and distribution compatibility based on actual tests.

## Licensing

Project code and original artwork will use Apache-2.0 unless a contribution
requires another compatible license. Any font must have a redistribute-compatible
license, include its license and conversion notices, and be documented with its
source and build provenance. Sidonia artwork is not copied unless its license and
attribution notices are preserved; visual inspiration alone does not justify
bundling its assets.

## Open implementation details

The builder may choose the exact awk parser structure, backup timestamp format,
preview rendering tooling, theme metadata format, and whether to package an Arch
PKGBUILD in v1, provided the invariants above are preserved. Exact color values,
background composition, and font choice are design decisions to validate visually
in the prototype.
